"""Manage the local coaching workspace."""

from contextlib import contextmanager
import csv
from datetime import date
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import NamedTemporaryFile
from threading import local
from uuid import uuid4


DIRECTORIES = ("coaching", "coaching/weeks", "coaching/reflections", "coaching/imports")
RECORDS = ("profile.md", "goals.md", "preferences.md")
WEEK = re.compile(r"weeks/([0-9]{4})-W([0-9]{2})\.md")
RULE = b"/coaching/"
STATE_FILE = ".physical-activity-state"
RECORD_ID = re.compile(r"[0-9a-f]{32}")
PENDING = {"prefix": ".physical-activity-pending-", "suffix": ".tmp", "delete": False}
_locks = local()


class UnsafeWorkspace(Exception):
    """The record cannot be safely accessed."""


class RecordStateError(Exception):
    def __init__(self, error: str):
        self.response = {"error": error}
        super().__init__(error)


def managed_path(root: Path, relative: str | Path) -> Path:
    relative = Path(relative)
    if relative.is_absolute() or ".." in relative.parts:
        raise UnsafeWorkspace
    path = root
    for part in ("coaching", *relative.parts):
        path = path / part
        if path.is_symlink():
            raise UnsafeWorkspace
    return path


def _check_tree(directory: Path) -> None:
    for entry in directory.iterdir():
        if entry.is_symlink() or entry.name == ".git":
            raise UnsafeWorkspace
        if entry.is_dir():
            _check_tree(entry)
        elif not entry.is_file() or entry.stat().st_nlink > 1:
            raise UnsafeWorkspace


def _git(root: Path, *args: str):
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, env={**os.environ, "LC_ALL": "C"},
    )


def _check_index(root: Path) -> bool:
    """Return False only for a plain folder. A broken index must block saving."""
    redirects = ("GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR")
    if any(name in os.environ for name in redirects):
        raise UnsafeWorkspace
    tracked = _git(root, "ls-files", "--", "coaching")
    if (
        tracked.returncode == 128
        and tracked.stderr.startswith(b"fatal: not a git repository (or any")
        and not (root / ".git").exists()
    ):
        return False
    if tracked.returncode or tracked.stdout:
        raise UnsafeWorkspace
    return True


def _ignore_rule(ignore: Path, install: bool, can_check_directory: bool) -> bool:
    if ignore.is_symlink():
        raise UnsafeWorkspace
    if ignore.exists() and (not ignore.is_file() or ignore.stat().st_nlink > 1):
        raise UnsafeWorkspace
    contents = ignore.read_bytes() if ignore.exists() else b""
    rules = contents.replace(b"\r\n", b"\n").split(b"\n")
    if RULE not in rules:
        if not install:
            return False
        with ignore.open("ab") as stream:
            if contents and not contents.endswith(b"\n"):
                stream.write(b"\n")
            stream.write(RULE + b"\n")
        return True
    if not can_check_directory:
        # A literal for another name cannot reopen the excluded directory.
        # Without Git or a real directory, keep other exceptions conservative.
        for rule in reversed(rules):
            if rule == RULE:
                return True
            if rule.startswith(b"!"):
                literal = re.fullmatch(rb"!/?([a-zA-Z0-9._-]+)/?", rule)
                if not literal or literal[1].lower() == b"coaching":
                    return False
    return True


def _protected(root: Path, *, install: bool = False) -> bool:
    record = managed_path(root, "")
    if record.is_dir():
        _check_tree(record)
    for name in DIRECTORIES:
        path = root / name
        if path.exists() and not path.is_dir():
            raise UnsafeWorkspace

    in_git = _check_index(root)
    if not _ignore_rule(root / ".gitignore", install, in_git and record.exists()):
        return False
    if not in_git:
        return True

    # For an existing directory the trailing slash could match /coaching/*
    # even when Git would allow an exception for a particular week's file.
    probes = [
        "coaching" if record.exists() else "coaching/",
        f"coaching/{STATE_FILE}", "coaching/profile.md", "coaching/weeks/week.md",
        "coaching/reflections/note.md", "coaching/imports/activity.csv",
    ]
    ignored = _git(root, "check-ignore", "--", *probes)
    # Git exits successfully if even one path is ignored.
    return ignored.returncode == 0 and ignored.stdout.decode().splitlines() == probes


def ensure_protected(root: Path) -> None:
    if not _protected(root):
        raise UnsafeWorkspace


@contextmanager
def _root_lock(root: Path):
    """Serialize saves, inventory changes and batches on the workspace directory."""
    owner = (os.getpid(), root.resolve())
    # A copied execution context must not inherit or outlive a held lock.
    held = getattr(_locks, "held", ())
    if owner in held:
        yield managed_path(root, "")
        return
    lock = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _locks.held = (*held, owner)
        try:
            yield managed_path(root, "")
        finally:
            _locks.held = held
    finally:
        os.close(lock)


@contextmanager
def locked(root: Path):
    """Recheck protection on nested saves as well as on entry."""
    with _root_lock(root) as base:
        ensure_protected(root)
        yield base


def week_paths(directory: Path):
    for path in directory.glob("*.md"):
        name = f"weeks/{path.name}"
        match = WEEK.fullmatch(name)
        if not match:
            continue
        try:
            date.fromisocalendar(int(match[1]), int(match[2]), 1)
        except ValueError:
            continue
        if path.is_symlink() or not path.is_file():
            raise UnsafeWorkspace
        yield name


def markdown_paths(base: Path):
    """Select only record filenames for first use, export and deletion."""
    for name in RECORDS:
        if (base / name).is_file():
            yield name
    for path in (base / "reflections").glob("*.md"):
        try:
            day = date.fromisoformat(path.stem)
        except ValueError:
            continue
        if day.isoformat() == path.stem and path.is_file():
            yield f"reflections/{path.name}"
    yield from week_paths(base / "weeks")


IMPORT_REQUIRED = {"date", "type", "duration"}
IMPORT_OPTIONAL = {"intensity", "start", "notes", "source_id"}


def import_header(reader) -> list[str] | None:
    try:
        header = [name.strip() for name in next(reader, [])]
    except (csv.Error, UnicodeDecodeError):
        return None
    columns = set(header)
    if len(columns) != len(header) or not IMPORT_REQUIRED <= columns <= IMPORT_REQUIRED | IMPORT_OPTIONAL:
        return None
    return header


def _managed_import(path: Path) -> bool:
    """Recognize raw imports even when the source omitted the CSV extension."""
    if path.suffix.lower() == ".csv":
        return True
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return import_header(csv.reader(stream, strict=True)) is not None


def managed_paths(root: Path):
    """Select personal files for deletion and detection of a lost state file."""
    base = managed_path(root, "")
    yield from markdown_paths(base)
    # No cooperating writer can still be using these files under the lock.
    for directory in (base, base / "weeks", base / "reflections", base / "exports"):
        for path in directory.glob(PENDING["prefix"] + "?*" + PENDING["suffix"]):
            if path.is_file():
                yield str(path.relative_to(base))
    for path in (base / "imports").rglob("*"):
        name = str(path.relative_to(base))
        target = managed_path(root, name)
        if target.is_file() and _managed_import(target):
            yield name
    for path in (base / "exports").glob("coaching-*.zip"):
        if re.fullmatch(r"coaching-[0-9a-f]{32}\.zip", path.name) and path.is_file():
            yield f"exports/{path.name}"


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise UnsafeWorkspace
    return fields


def identity(root: Path) -> dict:
    """Read only the marker for an existing record, after checking the tree."""
    marker = managed_path(root, STATE_FILE)
    if not marker.exists():
        if any(managed_paths(root)):
            raise UnsafeWorkspace
        return {"state": "new", "record_id": "new"}
    if not marker.is_file() or marker.stat().st_nlink != 1:
        raise UnsafeWorkspace
    try:
        data = json.loads(marker.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError) as exc:
        raise UnsafeWorkspace from exc
    if (not isinstance(data, dict) or data.keys() != {"state", "record_id"}
            or data["state"] not in ("active", "revoked")
            or not isinstance(data["record_id"], str) or not RECORD_ID.fullmatch(data["record_id"])):
        raise UnsafeWorkspace
    return data


def require_record(root: Path, record_id: str) -> str:
    if not isinstance(record_id, str) or (record_id != "new" and not RECORD_ID.fullmatch(record_id)):
        raise ValueError
    current = identity(root)
    if record_id != current["record_id"]:
        raise RecordStateError("conflict")
    return current["state"]


def require_active(root: Path, record_id: str) -> None:
    if require_record(root, record_id) != "active":
        raise RecordStateError("unconfirmed")


@contextmanager
def locked_record(root: Path, record_id: str, *, allow_revoked: bool = False):
    """Check identity before enforcing Git exclusion, even on a fresh workspace."""
    with _root_lock(root) as base:
        protected = _protected(root)
        if allow_revoked:
            if require_record(root, record_id) == "new":
                raise RecordStateError("unconfirmed")
        else:
            require_active(root, record_id)
        if not protected:
            raise UnsafeWorkspace
        yield base


def _rotate(root: Path, record_id: str, state: str) -> str:
    marker = managed_path(root, STATE_FILE)
    new_id = uuid4().hex
    stream = NamedTemporaryFile(dir=marker.parent, prefix=STATE_FILE + "-", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(json.dumps({"record_id": new_id, "state": state}).encode())
        ensure_protected(root)
        require_record(root, record_id)
        os.replace(temporary, marker)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return new_id


def revoke(root: Path, record_id: str) -> None:
    """Invalidate earlier requests before the first confirmed unlink."""
    _rotate(root, record_id, "revoked")


def _has_content(path: Path) -> bool:
    with path.open(encoding="utf-8-sig") as stream:
        return any(line.strip() for line in stream)


def status(root: Path) -> dict:
    with _root_lock(root) as base:
        protected = _protected(root)
        current = identity(root)
        initialized = any(_has_content(base / name) for name in markdown_paths(base))
        return {"initialized": initialized, "protected": protected, **current}


def setup(root: Path, *, record_id: str, restart: bool = False) -> dict:
    if type(restart) is not bool:
        raise ValueError
    with _root_lock(root):
        protected = _protected(root)
        state = require_record(root, record_id)
        if state == "revoked" and not restart:
            raise RecordStateError("unconfirmed")
        if not protected and not _protected(root, install=True):
            raise UnsafeWorkspace
        created = []
        for name in DIRECTORIES:
            directory = root / name
            if not directory.exists():
                directory.mkdir()
                created.append(name)
        if state != "active":
            record_id = _rotate(root, record_id, "active")
        return {"protected": True, "created": created, "record_id": record_id}
