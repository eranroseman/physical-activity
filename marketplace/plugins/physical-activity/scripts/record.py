"""Read and patch editable Markdown without rewriting unrelated lines."""

from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date, datetime, time
from functools import wraps
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from threading import local
from uuid import uuid4

import workspace


WEEK = workspace.WEEK
HEADING = re.compile(r" {0,3}###\s+([A-Za-z]+)\s*(\[.*|[a-z]-.*|)")
PREFIXES = {"completed": "a", "planned": "p", "profile": "u", "preferences": "s",
            "goals": "g", "reflection": "f", "review": "r"}
ACTIVITY_FIELDS = {"date", "type", "minutes", "start", "intensity", "notes"}
PLAN_FIELDS = {"date", "type", "intensity", "minutes", "schedule", "fallback"}
PROFILE_FIELDS = {
    "motivation", "background", "current_activity", "past_experiences", "limitations",
    "health", "constraints", "barriers", "equipment", "surroundings", "available_time", "confidence",
}
SKIPPABLE = PROFILE_FIELDS | {"activities", "goal"}
FIELDS = {
    "completed": ACTIVITY_FIELDS | {"planned_id", "basis", "provenance"},
    "planned": PLAN_FIELDS | {"change", "skipped", "declined", "activity_id", "activity_version"},
    "profile": PROFILE_FIELDS,
    "preferences": {"activities", "check_in_day", "check_in_time", "daily_reminders", "reminder_time",
                    "invitations", "reservations"},
    "goals": {"goal"},
    "reflection": {"date", "text", "activity_id"},
    "review": {"answers", "complete"},
}
REQUIRED = {
    "completed": {"date", "type", "minutes"},
    "planned": PLAN_FIELDS - {"fallback"},
    "profile": set(), "preferences": set(), "goals": {"goal"},
    "reflection": {"date", "text"},
    "review": {"answers", "complete"},
}
LINKS = {"planned_id": "planned", "activity_id": "completed"}
TEXT_FIELDS = (
    (ACTIVITY_FIELDS - {"minutes"}) | LINKS.keys() | SKIPPABLE | {"text", "check_in_time", "reminder_time"}
    | {"schedule", "condition", "basis", "activity_version"}
)


class RecordError(Exception):
    def __init__(self, error: str, path: str, line: int):
        self.response = {"error": error, "path": path, "line": line}
        super().__init__(error)


@dataclass
class Document:
    path: str
    original: bytes
    version: str
    entries: list[dict]
    # One-based heading and field lines keyed by entry ID.
    spans: dict[str, dict[str, int]]


def entry(kind: str, **fields) -> dict:
    return {"kind": kind, "id": f"{PREFIXES[kind]}-{uuid4()}", **fields}


def week_path(day: str) -> str:
    parsed = date.fromisoformat(day)
    if parsed.isoformat() != day:
        raise ValueError
    year, week, _ = parsed.isocalendar()
    return f"weeks/{year:04d}-W{week:02d}.md"


def local_timestamp(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError
    return stamp


def clock_time(value: str) -> time | None:
    """Separate a local clock time from a descriptive schedule."""
    value = value.strip()
    if not re.fullmatch(r"[0-9:]+", value) or ":" not in value:
        return None
    if not re.fullmatch(r"[0-9]{1,2}:[0-9]{2}(:[0-9]{2})?", value):
        raise ValueError
    return time.fromisoformat("0" + value if value[1] == ":" else value)


def _file(root: Path, path: str) -> Path:
    match = WEEK.fullmatch(path)
    if match:
        date.fromisocalendar(int(match[1]), int(match[2]), 1)
    elif path not in workspace.RECORDS and not re.fullmatch(r"reflections/[\w-]+\.md", path):
        raise ValueError
    target = workspace.managed_path(root, path)
    if target.exists() and (not target.is_file() or target.stat().st_nlink != 1):
        raise workspace.UnsafeWorkspace
    return target


def _bytes(target: Path) -> bytes | None:
    try:
        return target.read_bytes()
    except FileNotFoundError:
        return None


def _version(data: bytes | None) -> str:
    return "missing" if data is None else sha256(data).hexdigest()


def activity_version(activity: dict) -> str:
    """Tie a substitution to the approved facts, independent of notes and imports."""
    facts = {key: activity[key] for key in ("id", "date", "minutes", "type", "intensity", "start") if key in activity}
    for key in ("type", "intensity"):
        if key in facts:
            facts[key] = facts[key].casefold()
    if "start" in facts:
        facts["start"] = time.fromisoformat(facts["start"]).isoformat()
    return _version(json.dumps(facts, sort_keys=True).encode())


def substitution_changed(planned, activity):
    return planned.get("activity_version") != activity_version(activity)


def import_key(origin: dict) -> tuple:
    return origin["source"], origin.get("source_id"), origin["fingerprint"], origin["occurrence"]


def validate(name: str, value, kind: str = "") -> None:
    if kind == "planned":
        if name == "date" and value is None:
            return
        if name == "minutes" and (type(value) is not int or value <= 0):
            raise ValueError
        if name in {"change", "fallback"}:
            if not isinstance(value, dict) or not value:
                raise ValueError
            if name == "change" and value.keys() - PLAN_FIELDS:
                raise ValueError
            if name == "fallback" and value.keys() != {"condition", "type", "minutes"}:
                raise ValueError
            for field, detail in value.items():
                validate(field, detail, kind)
            return
    if name in SKIPPABLE and value is None:
        return
    if name == "check_in_day":
        if type(value) is not int or not 1 <= value <= 7:
            raise ValueError
    elif name in {"daily_reminders", "skipped", "complete"}:
        if type(value) is not bool:
            raise ValueError
    elif name == "answers":
        if not isinstance(value, dict) or not all(key.strip() for key in value):
            raise ValueError
    elif name in {"invitations", "reservations"}:
        if not isinstance(value, dict):
            raise ValueError
        for key, until in value.items():
            if re.fullmatch(r"daily/\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d/p-[0-9a-f-]+", key):
                datetime.fromisoformat(key.split("/")[1])
            elif not re.fullmatch(r"review/\d{4}-W\d\d", key):
                raise ValueError
            if until is not None or name == "reservations":
                local_timestamp(until)
    elif name == "declined":
        if not isinstance(value, list) or not all(isinstance(key, str) for key in value):
            raise ValueError
    elif name == "provenance":
        required = {"source", "fingerprint", "occurrence"}
        if not isinstance(value, list) or not value:
            raise ValueError
        for row in value:
            if not isinstance(row, dict) or not required <= row.keys() <= required | {"source_id"}:
                raise ValueError
            for key in ("source", "source_id"):
                if key in row and (not isinstance(row[key], str) or not row[key].strip()):
                    raise ValueError
            if not isinstance(row["fingerprint"], str) or not re.fullmatch("[0-9a-f]{64}", row["fingerprint"]):
                raise ValueError
            if type(row["occurrence"]) is not int or row["occurrence"] < 1:
                raise ValueError
            if "source_id" in row and row["occurrence"] != 1:
                raise ValueError
    elif name == "minutes":
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError
    elif name in TEXT_FIELDS:
        if not isinstance(value, str) or (name != "notes" and not value.strip()):
            raise ValueError
        if name == "date":
            week_path(value)
        if name == "activity_version" and not re.fullmatch("[0-9a-f]{64}", value):
            raise ValueError
        if name in {"schedule", "start", "check_in_time", "reminder_time"}:
            clock = clock_time(value)
            if name != "schedule" and clock is None:
                raise ValueError
            if name == "start" and (value[2:3] != ":" or value != value.strip()):
                raise ValueError


def _encode(name: str, value) -> bytes:
    if name == "minutes" and value is None:
        text = "unknown"
    elif value is None or (name in SKIPPABLE and value == "null"):
        text = json.dumps(value)
    elif name in TEXT_FIELDS and value.isprintable() and value == value.strip() and not value.startswith('"'):
        text = value
    else:
        text = json.dumps(value, allow_nan=False)
    return f"- {name}: {text}".encode()


def _decode(name: str, text: str, kind: str):
    if kind == "planned" and name == "date" and text == "null":
        return None
    if name in SKIPPABLE and text == "null":
        return None
    if name == "minutes":
        if text == "unknown" and kind != "planned":
            return None
        if not re.fullmatch(r"[0-9]+", text):
            raise ValueError
        value = int(text)
    elif text.startswith('"') or name not in TEXT_FIELDS:
        value = json.loads(text)
    else:
        value = text
    validate(name, value, kind)
    return value


def _parse(path: str, data: bytes | None) -> Document:
    document = Document(path, data or b"", _version(data), [], {})
    current = None
    for line, raw in enumerate(document.original.splitlines(), 1):
        try:
            text = raw.decode("utf-8")
            if line == 1:
                text = text.removeprefix("\ufeff")
            heading = HEADING.fullmatch(text.rstrip())
            if heading and (kind := heading[1].lower()) in PREFIXES:
                if path in workspace.RECORDS or f"{kind}.md" in workspace.RECORDS:
                    if path != f"{kind}.md" or document.entries:
                        raise ValueError
                if path.startswith("reflections/") != (kind == "reflection"):
                    raise ValueError
                if kind == "review" and any(item["kind"] == kind for item in document.entries):
                    raise ValueError
                if not heading[2].startswith("[") or not heading[2].endswith("]"):
                    raise ValueError
                key = heading[2][1:-1]
                if key in document.spans or not re.fullmatch(
                    PREFIXES[kind] + r"-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", key
                ):
                    raise ValueError
                current = {"kind": kind, "id": key}
                document.entries.append(current)
                document.spans[key] = {"id": line}
            elif current is not None and text.startswith("- "):
                name, separator, value = text[2:].partition(":")
                if name in FIELDS[current["kind"]]:
                    if not separator or name in current:
                        raise ValueError
                    field = _decode(name, value.strip(), current["kind"])
                    if name == "change":
                        changes = current.setdefault("changes", [])
                        changes.append(field)
                        name = f"change-{len(changes)}"
                    else:
                        if current["kind"] == "planned" and name == "date" and field and week_path(field) != path:
                            raise ValueError
                        if current["kind"] == "reflection" and name == "date" and f"reflections/{field}.md" != path:
                            raise ValueError
                        current[name] = field
                    document.spans[current["id"]][name] = line
            else:
                current = None
        except ValueError:
            raise RecordError("invalid_record", path, line) from None
    for item in document.entries:
        if "activity_version" in item and "activity_id" not in item:
            raise RecordError("invalid_record", path, document.spans[item["id"]]["activity_version"])
        if REQUIRED[item["kind"]] - item.keys():
            raise RecordError("invalid_record", path, document.spans[item["id"]]["id"])
    return document


_validation_cache = ContextVar("validation_cache", default=None)


@contextmanager
def week_cache():
    """Reuse only unchanged, read-only documents during one batch of writes."""
    token = _validation_cache.set({})
    try:
        yield
    finally:
        _validation_cache.reset(token)


def weeks(root: Path, candidate: Document | None = None) -> list[Document]:
    """Resolve identifiers across weeks, including a proposed replacement."""
    directory = workspace.managed_path(root, "weeks")
    paths = set(workspace.week_paths(directory))
    if candidate:
        paths.add(candidate.path)
    documents = []
    entries = {}
    # Callers of weeks(root) edit their results. Never share those mutable entries.
    cache = _validation_cache.get() if candidate else None
    for path in sorted(paths):
        if candidate and path == candidate.path:
            doc = candidate
        else:
            data = _bytes(_file(root, path))
            doc = cache.get(path) if cache is not None else None
            if doc is None or doc.original != data:
                doc = _parse(path, data)
                if cache is not None:
                    cache[path] = doc
        documents.append(doc)
        for item in doc.entries:
            key = item["id"]
            if key in entries:
                raise RecordError("invalid_record", path, doc.spans[key]["id"])
            entries[key] = item
    attempts = set()
    substitutions = set()
    imported = set()
    for doc in documents:
        for item in doc.entries:
            key = item["id"]
            lines = doc.spans[key]
            for row in item.get("provenance", []):
                identity = import_key(row)
                if identity in imported:
                    raise RecordError("invalid_record", doc.path, lines["provenance"])
                imported.add(identity)
            for name in LINKS.keys() & item.keys():
                if entries.get(item[name], {}).get("kind") != LINKS[name]:
                    raise RecordError("invalid_record", doc.path, lines[name])
            if any(entries.get(a, {}).get("kind") != "completed" for a in item.get("declined", [])):
                raise RecordError("invalid_record", doc.path, lines["declined"])
            if "basis" in item and "planned_id" not in item:
                raise RecordError("invalid_record", doc.path, lines["basis"])
            # Check both directions together, including moves and concurrent saves.
            if "planned_id" in item:
                planned = entries[item["planned_id"]]
                if (planned["id"] in attempts or planned.get("skipped") or "activity_id" in planned
                        or key in planned.get("declined", [])):
                    raise RecordError("invalid_record", doc.path, lines["planned_id"])
                attempts.add(planned["id"])
            if item["kind"] == "planned" and "activity_id" in item:
                activity = item["activity_id"]
                if (activity in substitutions or "planned_id" in entries[activity]
                        or item.get("skipped") or activity in item.get("declined", [])):
                    raise RecordError("invalid_record", doc.path, lines["activity_id"])
                substitutions.add(activity)
    return documents


def _check_references(root: Path, document: Document) -> list[Document]:
    if WEEK.fullmatch(document.path) or any(LINKS.keys() & item.keys() for item in document.entries):
        return weeks(root, document)
    return []


def load(root: Path, path: str) -> Document:
    document = _parse(path, _bytes(_file(root, path)))
    _check_references(root, document)
    return document


def read(root: Path, path: str) -> dict:
    document = load(root, path)
    return {"entries": document.entries, "version": document.version}


def _render(doc: Document) -> tuple[bytes, int]:
    lines = doc.original.splitlines(keepends=True)
    newline = b"\r\n" if b"\r\n" in doc.original else b"\n"
    first = len(lines) + 1
    for item in doc.entries:
        spans = doc.spans.get(item["id"], {})
        for name in {"planned_id", "basis", "activity_id", "activity_version", "skipped"} & (spans.keys() - item.keys()):
            line = spans[name]
            first = min(first, line)
            lines[line - 1] = b""
        additions = []
        for name, value in item.items():
            if name in {"kind", "id"}:
                continue
            if name == "changes":
                # Keep each earlier change on its original line, even after manual edits.
                for number, change in enumerate(value, 1):
                    if f"change-{number}" not in spans:
                        validate("change", change, item["kind"])
                        additions.append(_encode("change", change))
                continue
            validate(name, value, item["kind"])
            if name in spans:
                line = spans[name]
                raw = lines[line - 1]
                body = raw.rstrip(b"\r\n")
                if _decode(name, body.partition(b":")[2].decode().strip(), item["kind"]) != value:
                    first = min(line, first)
                    lines[line - 1] = _encode(name, value) + raw[len(body):]
            else:
                additions.append(_encode(name, value))
        if not spans:
            if lines:
                lines.append(newline if lines[-1].endswith(b"\n") else newline * 2)
            lines.append(f'### {item["kind"].capitalize()} [{item["id"]}]'.encode() + newline)
            lines.extend(field + newline for field in additions)
        elif additions:
            line = max(spans.values())
            first = min(first, line)
            last = lines[line - 1]
            ending = last[len(last.rstrip(b"\r\n")):]
            lines[line - 1] = (ending or newline).join([last.rstrip(b"\r\n"), *additions]) + ending
    return b"".join(lines), first


_writer = local()


def write(fn: Callable[..., dict]) -> Callable[..., dict]:
    """Hold the record lock from the first domain read through the last save."""
    @wraps(fn)
    def checked(root: Path, *, record_id: str, **fields) -> dict:
        with workspace.locked_record(root, record_id):
            previous = getattr(_writer, "scope", None)
            _writer.scope = (os.getpid(), root.resolve(), record_id)
            try:
                return fn(root, **fields)
            finally:
                _writer.scope = previous

    return checked


def check_write(root: Path) -> None:
    """Recheck the original record and Git exclusion while holding its lock."""
    scope = getattr(_writer, "scope", None)
    if scope is None or scope[:2] != (os.getpid(), root.resolve()):
        raise workspace.UnsafeWorkspace
    workspace.ensure_protected(root)
    workspace.require_active(root, scope[2])


def save(root: Path, document: Document, expected: str, *, guard: Callable[[list[Document]], None] | None = None,
         fallback_line: int = 1) -> str:
    """Validate and replace one document inside a verified write."""
    check_write(root)
    path = document.path
    data, line = _render(document)
    if data == document.original:
        line = fallback_line
    target = _file(root, path)
    if document.version != expected or _version(_bytes(target)) != expected:
        raise RecordError("conflict", path, line)
    candidate = _parse(path, data)
    if candidate.entries != document.entries:
        raise RecordError("invalid_record", path, line)
    stream = NamedTemporaryFile(dir=target.parent, **workspace.PENDING)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(data)
        validated = _check_references(root, candidate)
        if guard:
            # Check approvals against the same snapshot, before this replacement.
            current = [doc for doc in validated if doc is not candidate]
            if expected != "missing":
                current.append(_parse(path, document.original))
            guard(current)
        check_write(root)
        if _version(_bytes(target)) != expected:
            raise RecordError("conflict", path, line)
        os.replace(temporary, target)
        cache = _validation_cache.get()
        if cache is not None:
            cache[path] = candidate
    finally:
        temporary.unlink(missing_ok=True)
    return candidate.version
