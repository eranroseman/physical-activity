"""Keep one private SQLite record and make every change to it all or nothing."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext, suppress
from functools import wraps
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from uuid import uuid4

from fields import FieldError, check_arguments


TIMEOUT = 5.0  # Seconds to wait for another process.
SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE meta (record_id TEXT NOT NULL);
CREATE TABLE topics (section TEXT NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL,  -- JSON. null means skipped
  PRIMARY KEY (section, field));
CREATE TABLE completed (id TEXT PRIMARY KEY, date TEXT NOT NULL, type TEXT NOT NULL,
  minutes INTEGER CHECK (minutes >= 0), start TEXT, intensity TEXT, notes TEXT);
CREATE TABLE planned (id TEXT PRIMARY KEY, week TEXT NOT NULL, added INTEGER NOT NULL DEFAULT 0,
  date TEXT, type TEXT NOT NULL, intensity TEXT NOT NULL, minutes INTEGER NOT NULL CHECK (minutes > 0),
  schedule TEXT NOT NULL, fallback TEXT, skipped INTEGER NOT NULL DEFAULT 0);
CREATE TABLE changes (seq INTEGER PRIMARY KEY, fields TEXT NOT NULL,
  planned_id TEXT NOT NULL REFERENCES planned ON DELETE CASCADE);
CREATE TABLE links (planned_id TEXT PRIMARY KEY REFERENCES planned ON DELETE CASCADE,
  activity_id TEXT NOT NULL UNIQUE REFERENCES completed ON DELETE CASCADE,
  basis TEXT, approved TEXT,  -- an attempt has a basis, a substitution has approved facts
  CHECK ((basis IS NULL) <> (approved IS NULL)));
CREATE TABLE declined (id TEXT PRIMARY KEY, planned_id TEXT NOT NULL REFERENCES planned ON DELETE CASCADE,
  activity_id TEXT NOT NULL REFERENCES completed ON DELETE CASCADE, UNIQUE (planned_id, activity_id));
CREATE TABLE sources (id TEXT PRIMARY KEY, activity_id TEXT NOT NULL REFERENCES completed ON DELETE CASCADE,
  source TEXT NOT NULL, source_id TEXT, fingerprint TEXT NOT NULL, occurrence INTEGER NOT NULL);
CREATE UNIQUE INDEX source_row ON sources (source, ifnull(source_id, ''), fingerprint, occurrence);
CREATE TABLE reflections (id TEXT PRIMARY KEY, date TEXT NOT NULL, text TEXT NOT NULL,
  activity_id TEXT REFERENCES completed ON DELETE SET NULL);
CREATE TABLE reviews (id TEXT PRIMARY KEY, week TEXT NOT NULL UNIQUE, answers TEXT NOT NULL, complete INTEGER NOT NULL);
CREATE TABLE reminders (id TEXT PRIMARY KEY, planned_id TEXT REFERENCES planned ON DELETE CASCADE,
  delivered INTEGER NOT NULL DEFAULT 0, until TEXT, reserved_until TEXT);
"""


class RecordError(Exception):
    def __init__(self, error: str, **details):
        self.response = {"error": error, **details}
        super().__init__(error)


def folder() -> Path:
    return Path(os.environ.get("PHYSICAL_ACTIVITY_HOME") or Path.home() / ".physical-activity").absolute()


def database() -> Path:
    return folder() / "record.db"


def version(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


@contextmanager
def _errors() -> Iterator[None]:
    """Translate failures. Python 3.10 has no SQLite error codes, so go by class and message."""
    try:
        yield
    except sqlite3.IntegrityError:
        raise RecordError("invalid_input") from None
    except (sqlite3.OperationalError, OSError) as error:
        locked = isinstance(error, sqlite3.Error) and "locked" in str(error)
        raise RecordError("busy" if locked else "unavailable") from None
    except sqlite3.DatabaseError as error:
        # SQLite raises exactly this class for a corrupt file. Its other subclasses are our own bugs,
        # and calling those damage could lead someone to delete a healthy record.
        if type(error) is not sqlite3.DatabaseError:
            raise
        raise RecordError("damaged_record") from None


def _decode_text(value: bytes) -> str:
    # SQLite's integrity check can pass even if a TEXT value is not valid UTF-8.
    try:
        return value.decode("utf-8")
    except UnicodeDecodeError:
        raise RecordError("damaged_record") from None


@contextmanager
def _connection(uri: str) -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(uri, uri=True, timeout=TIMEOUT, isolation_level=None)
    try:
        db.text_factory = _decode_text
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA secure_delete = ON")
        db.execute("PRAGMA temp_store = MEMORY")  # Keep VACUUM's copy of the record off the disk.
        yield db
    finally:
        try:
            db.rollback()  # Does nothing after a commit.
        finally:
            db.close()


@contextmanager
def _transaction(uri: str, begin: str) -> Iterator[sqlite3.Connection]:
    with _connection(uri) as db:
        db.execute(begin)
        yield db
        db.commit()


def _sqlite_uri(path: Path) -> str:
    # SQLite rejects a UNC server as the URI authority. Keep it in the path.
    uri = path.as_uri()
    return uri if uri.startswith("file:///") else uri.replace("file://", "file:////", 1)


@contextmanager
def _lifecycle() -> Iterator[None]:
    """Serialize all writes even while record.db is closed or missing."""
    with _connection(_sqlite_uri(folder() / "record.lock")) as lock:
        lock.execute("BEGIN IMMEDIATE")
        yield  # Always roll back, leaving the same empty file for the next writer.


def _file_identity() -> tuple[int, int] | None:
    """Return None only when the file is not there. Path.exists also hides permission errors."""
    try:
        found = database().stat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    return found.st_dev, found.st_ino


def _uri(mode: str) -> str:
    return f"{_sqlite_uri(database())}?mode={mode}"


def _create_schema(db: sqlite3.Connection) -> None:
    # executescript would commit first.
    for statement in SCHEMA.split(";"):
        db.execute(statement)
    db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _schema_version(db: sqlite3.Connection) -> int:
    """Return 0 for an empty file."""
    found = db.execute("PRAGMA user_version").fetchone()[0]
    if found not in (0, SCHEMA_VERSION):
        raise RecordError("unsupported_record")
    tables = {name for name, in db.execute("SELECT name FROM sqlite_master")}
    if (found and "meta" not in tables) or (tables and not found):
        raise RecordError("damaged_record")
    return found


def record_id_for(db: sqlite3.Connection) -> str | None:
    row = db.execute("SELECT record_id FROM meta").fetchone() if _schema_version(db) else None
    return row and row[0]


@contextmanager
def reading() -> Iterator[sqlite3.Connection]:
    """Show one consistent snapshot, or an empty record when there is none. Never create a file."""
    with _errors():
        if _file_identity():
            with _transaction(_uri("rw"), "BEGIN") as db:
                if record_id_for(db):
                    # Opening read-only instead would stop SQLite from recovering an interrupted write.
                    db.execute("PRAGMA query_only = ON")
                    yield db
                    return
        with _transaction("file::memory:", "BEGIN") as db:
            _create_schema(db)
            yield db


@contextmanager
def _current_transaction(identity: tuple[int, int], begin: str, *, guard: bool = False) -> Iterator[sqlite3.Connection]:
    opened = False
    try:
        with _lifecycle() if guard else nullcontext(), _connection(_uri("rw")) as db:
            db.execute(begin)
            opened = True
            if _file_identity() != identity:
                raise RecordError("conflict")
            yield db
    except (sqlite3.Error, OSError):
        if not opened and _file_identity() != identity:
            raise RecordError("conflict") from None
        raise


def _commit(db: sqlite3.Connection) -> bool:
    """Commit the change and report whether the file was rebuilt."""
    db.commit()
    # secure_delete misses copies left behind when SQLite rebalances a table, so rebuild the file.
    # The change is already saved. If this fails, the next write rebuilds it.
    with suppress(sqlite3.Error, MemoryError):
        db.execute("VACUUM")
        return True
    return False


def _validate_id(record_id: str) -> None:
    if not isinstance(record_id, str) or not re.fullmatch("[0-9a-f]{32}", record_id):
        raise FieldError("record_id")


@contextmanager
def writing(record_id: str) -> Iterator[sqlite3.Connection]:
    """Hold the write lock from the first read to the commit. Any exception undoes everything."""
    _validate_id(record_id)
    with _errors():
        identity = _file_identity()
        if not identity:
            raise RecordError("conflict")
        with _current_transaction(identity, "BEGIN IMMEDIATE", guard=True) as db:
            if record_id_for(db) != record_id:
                raise RecordError("conflict")
            yield db
            if db.in_transaction:  # Otherwise the command undid its changes.
                _commit(db)


def read(fn: Callable[..., dict]) -> Callable[..., dict]:
    @wraps(fn)
    def command(**fields) -> dict:
        check_arguments(fn, fields)
        with reading() as db:
            return fn(db, **fields)

    return command


def write(fn: Callable[..., dict]) -> Callable[..., dict]:
    @wraps(fn)
    def command(*, record_id: str, **fields) -> dict:
        with writing(record_id) as db:
            check_arguments(fn, fields)
            result = fn(db, **fields)
            if "error" in result:
                db.rollback()
            return result

    return command


@read
def status(db: sqlite3.Connection) -> dict:
    record_id = record_id_for(db)
    return {"initialized": True, "record_id": record_id} if record_id else {"initialized": False}


def _prepare_folder() -> None:
    private = folder()
    private.mkdir(mode=0o700, parents=True, exist_ok=True)
    mode = private.stat().st_mode
    if os.name == "posix" and mode & 0o077:
        private.chmod(mode & 0o700)
    ignore = private / ".gitignore"
    if not ignore.exists():
        ignore.write_bytes(b"*\n")


def setup(*, confirmed: bool = False) -> dict:
    if type(confirmed) is not bool:
        raise FieldError("confirmed")
    if not confirmed:
        return {"error": "unconfirmed"}
    with _errors():
        _prepare_folder()
    with _errors(), _lifecycle():
        for _ in range(10):
            before = _file_identity()
            with _transaction(_uri("rwc"), "BEGIN IMMEDIATE") as db:
                # Another process may have deleted the file while this one waited for the lock, and a
                # record saved there would be lost. A file created just now is reopened to compare.
                if before is None or _file_identity() != before:
                    continue
                record_id = record_id_for(db)
                if record_id is None:
                    if not _schema_version(db):
                        _create_schema(db)
                    record_id = uuid4().hex
                    db.execute("INSERT INTO meta VALUES (?)", (record_id,))
            return {"record_id": record_id}
        raise RecordError("busy")


# Dependants first, so even orphaned rows are removed.
_TABLES = ("changes", "links", "declined", "sources", "reflections", "reviews", "reminders",
           "planned", "completed", "topics", "meta")


def _snapshot(db: sqlite3.Connection) -> tuple[str, dict]:
    record_id = record_id_for(db)
    if not record_id:
        raise RecordError("conflict")
    tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if not tables.issuperset(_TABLES):
        raise RecordError("damaged_record")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise RecordError("damaged_record")
    facts = {name: db.execute(f"SELECT * FROM {name} ORDER BY rowid").fetchall() for name in _TABLES}
    counts = {
        "completed": len(facts["completed"]),
        "weeks_planned": len({row[1] for row in facts["planned"]}),
        "reflections": len(facts["reflections"]),
        "reviews": len(facts["reviews"]),
        "answers": len(facts["topics"]),
    }
    return record_id, {"counts": counts, "version": version(facts)}


def _deletion_identity() -> tuple[int, int]:
    identity = _file_identity()
    if identity is None:
        raise RecordError("conflict")
    found = database().lstat()
    if not stat.S_ISREG(found.st_mode) or found.st_nlink != 1 or (found.st_dev, found.st_ino) != identity:
        raise RecordError("unavailable")
    return identity


@contextmanager
def _deletion_resource(resource):
    """Closing a handle cannot undo an already committed deletion or truncation."""
    finished = False
    try:
        with resource as handle:
            yield handle
            finished = True
    except (OSError, sqlite3.Error, RecordError):
        if not finished:
            raise


@contextmanager
def _verified_file(identity: tuple[int, int], *, erase: bool):
    """Verify the open handle before allowing any truncation."""
    opened = database().open("r+b" if erase else "rb")
    with _deletion_resource(opened) if erase else opened as file:
        found = os.fstat(file.fileno())
        if (found.st_dev, found.st_ino) != identity or _deletion_identity() != identity:
            raise RecordError("conflict")
        yield file


def _damaged(identity: tuple[int, int], expected: str | None = None) -> dict:
    """Recheck the open file before erasing anything. Never open with implicit truncation."""
    path = database()
    with _verified_file(identity, erase=expected is not None) as file:
        digest = sha256()
        for chunk in iter(lambda: file.read(65536), b""):
            digest.update(chunk)
        if expected is None:
            return {"unreadable": True, "version": digest.hexdigest()}
        if digest.hexdigest() != expected or _deletion_identity() != identity:
            raise RecordError("conflict")
        path.with_name("record.db-journal").unlink(missing_ok=True)
        file.truncate(0)
    return _cleanup(identity, damaged=True)


def _truncate_empty(identity: tuple[int, int]) -> bool:
    """Last resort if neither VACUUM nor unlink worked. The writer lock is still held."""
    with _current_transaction(identity, "BEGIN IMMEDIATE") as db:
        if record_id_for(db):
            return False
    with _verified_file(identity, erase=True) as file:
        file.truncate(0)
    return True


def _cleanup(identity: tuple[int, int], *, damaged: bool = False, rebuilt: bool = True) -> dict:
    """The deletion is committed. Report any remaining file and any failure to erase it."""
    result = {"deleted": True}
    try:
        if _file_identity() != identity:
            return result
        if not damaged:
            with _current_transaction(identity, "BEGIN IMMEDIATE") as db:
                if record_id_for(db):
                    return result
                try:
                    database().unlink()
                    return result
                except PermissionError:
                    pass  # Windows requires a closed file. Setup still waits on record.lock.
        if _deletion_identity() == identity:
            database().unlink()
    except (OSError, sqlite3.Error, RecordError):
        try:
            if _file_identity() != identity or (not rebuilt and not _truncate_empty(identity)):
                return result
        except (OSError, sqlite3.Error, RecordError):
            if not rebuilt:
                result["erasure_incomplete"] = True
        result["remaining"] = str(database())
    return result


def _inspect_record(identity: tuple[int, int], *, expected: str | None = None, record_id: str | None = None) -> dict:
    deleting = expected is not None
    checked = False
    try:
        begin = "BEGIN IMMEDIATE" if deleting else "BEGIN"
        transaction = _current_transaction(identity, begin)
        with _errors(), _deletion_resource(transaction) if deleting else transaction as db:
            current_id, preview = _snapshot(db)
            checked = True
            if not deleting:
                return preview
            _validate_id(record_id)
            if current_id != record_id or preview["version"] != expected or _deletion_identity() != identity:
                raise RecordError("conflict")
            for table in _TABLES:
                db.execute(f"DELETE FROM {table}")
            rebuilt = _commit(db)
    except RecordError as error:
        if checked or error.response["error"] != "damaged_record":
            raise
        return _damaged(identity, expected)
    return _cleanup(identity, rebuilt=rebuilt)


def deletion_preview() -> dict:
    with _errors():
        return _inspect_record(_deletion_identity())


def delete_record(*, version: str, confirmed: bool = False, record_id: str | None = None) -> dict:
    if not isinstance(version, str):
        raise FieldError("version")
    if type(confirmed) is not bool:
        raise FieldError("confirmed")
    if not confirmed:
        return {"error": "unconfirmed"}
    with _errors():
        if not _file_identity():
            raise RecordError("conflict")
        with _deletion_resource(_lifecycle()):
            return _inspect_record(_deletion_identity(), expected=version, record_id=record_id)
