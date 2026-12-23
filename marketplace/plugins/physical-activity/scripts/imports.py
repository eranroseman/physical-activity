"""Review CSV rows against completed activities before writing one week at a time."""

from collections import Counter, defaultdict
import csv
from datetime import datetime
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re

import logs
import record
import workspace


REQUIRED = {"date", "type", "duration"}
OPTIONAL = {"intensity", "start", "notes", "source_id"}


def _header(reader) -> list[str] | None:
    try:
        header = [name.strip() for name in next(reader, [])]
    except (csv.Error, UnicodeDecodeError):
        return None
    if len(set(header)) != len(header) or not REQUIRED <= set(header) <= REQUIRED | OPTIONAL:
        return None
    return header


def managed_import(path: Path) -> bool:
    """Recognize raw imports even when the source omitted the CSV extension."""
    if path.suffix.lower() == ".csv":
        return True
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return _header(csv.reader(stream, strict=True)) is not None


def _parse(data, file, source):
    reader = csv.reader(StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    header = _header(reader)
    if header is None:
        raise record.RecordError("invalid_csv", file, 1)
    occurrences = Counter()
    rows = []
    while True:
        line = reader.line_num + 1
        row = {"line": line, "status": "invalid", "matches": []}
        try:
            cells = next(reader, None)
            if cells is None:
                break
            if not cells:
                continue
            fields = {key: value.strip() for key, value in zip(header, cells) if value.strip()}
            row["path"] = record.week_path(fields.get("date", ""))
            duration = fields.pop("duration", "")
            if len(header) != len(cells) or not re.fullmatch("[0-9]+", duration):
                raise ValueError
            fields["minutes"] = int(duration)
            source_id = fields.pop("source_id", None)
            logs.validate_activity(fields)
        except (csv.Error, ValueError):
            rows.append(row)
            continue
        normalized = json.dumps(fields, sort_keys=True).encode()
        fingerprint = sha256(normalized).hexdigest()
        origin = {"source": source, "fingerprint": fingerprint, "occurrence": 1}
        if source_id:
            origin["source_id"] = source_id
        else:
            occurrences[fingerprint] += 1
            origin["occurrence"] = occurrences[fingerprint]
        row.update(fields=fields, provenance=origin, status="new")
        rows.append(row)
    return rows, occurrences


def _could_overlap(left, right):
    if "start" not in left or "start" not in right or left["start"][:5] == right["start"][:5]:
        return True
    earlier, later = sorted((left, right), key=lambda item: item["start"])
    if earlier["minutes"] is None:
        return True
    start, other = (datetime.fromisoformat(f'{item["date"]}T{item["start"]}') for item in (earlier, later))
    return (other - start).total_seconds() < earlier["minutes"] * 60


def _matches(fields, activities):
    candidates = [
        entry for entry in activities
        if fields["type"].casefold() == entry["type"].casefold()
        and _could_overlap(fields, entry)
    ]
    candidates.sort(key=lambda e: (e["minutes"] != fields["minutes"], "start" not in e))
    return [entry["id"] for entry in candidates]


def _review(root, file, source):
    if not isinstance(source, str) or not source.strip() or Path(file).parts[:1] != ("imports",):
        raise ValueError
    workspace.ensure_protected(root)
    data = workspace.managed_path(root, file).read_bytes()
    digest = sha256(json.dumps([file, source]).encode() + data).hexdigest()
    rows, occurrences = _parse(data, file, source)
    documents = {doc.path: doc for doc in record.weeks(root)}
    activities, history = {}, {}
    by_date, by_id = defaultdict(list), defaultdict(list)
    for doc in documents.values():
        for entry in doc.entries:
            if entry["kind"] != "completed":
                continue
            key = entry["id"]
            activities[key] = (doc.path, entry)
            by_date[entry["date"]].append(entry)
            for origin in entry.get("provenance", []):
                if origin["source"] == source:
                    history[record.import_key(origin)] = key
                    if "source_id" in origin and key not in by_id[origin["source_id"]]:
                        by_id[origin["source_id"]].append(key)

    versions, first = {}, {}
    variants = defaultdict(set)
    for row in rows:
        origin = row.get("provenance", {})
        if "source_id" in origin:
            variants[origin["source_id"]].add(origin["fingerprint"])
    for row in rows:
        if row["status"] == "invalid":
            continue
        origin = row["provenance"]
        identity = record.import_key(origin)
        source_id = origin.get("source_id")
        if identity in history:
            row.update(status="repeated", matches=[history[identity]])
        elif identity in first:
            row.update(status="repeated", same_as=first[identity])
        elif source_id and (source_id in by_id or len(variants[source_id]) > 1):
            row.update(status="conflicting", matches=by_id[source_id])
        else:
            fields = row["fields"]
            row["matches"] = _matches(fields, by_date[fields["date"]])
            if row["matches"] or (not source_id and occurrences[origin["fingerprint"]] > 1):
                row["status"] = "ambiguous"
        first.setdefault(identity, row["line"])
        # Keep the original target even if a later edit removes the match.
        other_weeks = {
            key: activities[key][0] for key in row["matches"] if activities[key][0] != row["path"]
        }
        if other_weeks:
            versions.setdefault("matches", {})[str(row["line"])] = other_weeks
        for path in {row["path"], *other_weeks.values()}:
            versions[path] = documents[path].version if path in documents else "missing"
    return {"digest": digest, "versions": versions, "rows": rows}, documents, activities


def preview(root: Path, *, file: str, source: str) -> dict:
    result, _, _ = _review(root, file, source)
    return result


def apply_import(root: Path, *, file: str, source: str, digest: str, versions: dict, decisions: dict) -> dict:
    review, documents, activities = _review(root, file, source)
    if digest != review["digest"]:
        raise record.RecordError("conflict", file, 1)
    if not isinstance(versions, dict) or not isinstance(decisions, dict):
        raise ValueError
    result = {"saved": {}, "repeated": {}, "unresolved": {}, "failed": {}}
    matches = versions.get("matches", {})
    if not isinstance(matches, dict):
        raise ValueError
    current = review["versions"]
    stale = {path for path in versions.keys() | current.keys() if versions.get(path) != current.get(path)}
    pending, duplicates, resolved = defaultdict(list), defaultdict(list), {}
    for row in review["rows"]:
        line = row["line"]
        path = row.get("path", "unknown")
        week = Path(path).stem
        choice = decisions.get(str(line))
        if row["status"] == "repeated":
            if "same_as" not in row:
                key = row["matches"][0]
                target = activities[key][0]
                result["repeated"].setdefault(Path(target).stem, []).append(key)
                continue
            if row["same_as"] in resolved:
                target, key = resolved[row["same_as"]]
                duplicates[target].append(key)
                continue
        elif row["status"] != "invalid" and choice is not None:
            # A date correction or changed source ID can involve another week's file.
            previous = matches.get(str(line), {})
            if not isinstance(previous, dict) or not all(record.WEEK.fullmatch(p) for p in previous.values()):
                raise ValueError
            now = current.get("matches", {}).get(str(line), {})
            changed = {path, *previous.values(), *now.values()} & stale
            if changed:
                target = previous.get(choice, path)
                result["failed"][Path(target).stem] = {"error": "conflict", "path": min(changed), "line": 1}
                continue
            if choice == "new":
                entry = record.entry("completed", **row["fields"])
                if path not in documents:
                    documents[path] = record.load(root, path)
                documents[path].entries.append(entry)
            elif choice in row["matches"]:
                path, entry = activities[choice]
            else:
                raise ValueError
            entry.setdefault("provenance", []).append(row["provenance"])
            resolved[line] = path, entry["id"]
            if entry["id"] not in pending[path]:
                pending[path].append(entry["id"])
            continue
        result["unresolved"].setdefault(week, []).append(line)

    for path, ids in sorted(pending.items()):
        week = Path(path).stem
        if week in result["failed"]:
            continue
        try:
            record.save(root, documents[path], versions.get(path))
        except record.RecordError as error:
            result["failed"][week] = error.response
        except (workspace.UnsafeWorkspace, OSError):
            result["failed"][week] = {"error": "unsafe_workspace", "path": path}
        else:
            result["saved"][week] = ids
            if path in duplicates:
                result["repeated"].setdefault(week, []).extend(duplicates[path])
    return result
