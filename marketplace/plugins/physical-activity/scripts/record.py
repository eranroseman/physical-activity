"""Keep one private SQLite record and make every change to it all or nothing."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from functools import wraps
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
from uuid import uuid4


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


@contextmanager
def _transaction(uri: str, begin: str) -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(uri, uri=True, timeout=TIMEOUT, isolation_level=None)
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA secure_delete = ON")
        db.execute("PRAGMA temp_store = MEMORY")  # Keep VACUUM's copy of the record off the disk.
        db.execute(begin)
        yield db
        db.commit()
    finally:
        db.rollback()  # Does nothing after a commit.
        db.close()


def _file_identity() -> tuple[int, int] | None:
    """Return None only when the file is not there. Path.exists also hides permission errors."""
    try:
        found = database().stat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    return found.st_dev, found.st_ino


def _uri(mode: str) -> str:
    return f"{database().as_uri()}?mode={mode}"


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


def _record_id(db: sqlite3.Connection) -> str | None:
    row = db.execute("SELECT record_id FROM meta").fetchone() if _schema_version(db) else None
    return row and row[0]


@contextmanager
def reading() -> Iterator[sqlite3.Connection]:
    """Show one consistent snapshot, or an empty record when there is none. Never create a file."""
    with _errors():
        if _file_identity():
            with _transaction(_uri("rw"), "BEGIN") as db:
                if _record_id(db):
                    # Opening read-only instead would stop SQLite from recovering an interrupted write.
                    db.execute("PRAGMA query_only = ON")
                    yield db
                    return
        with _transaction("file::memory:", "BEGIN") as db:
            _create_schema(db)
            yield db


@contextmanager
def writing(record_id: str) -> Iterator[sqlite3.Connection]:
    """Hold the write lock from the first read to the commit. Any exception undoes everything."""
    if not isinstance(record_id, str) or not re.fullmatch("[0-9a-f]{32}", record_id):
        raise ValueError
    with _errors():
        if not _file_identity():
            raise RecordError("conflict")
        with _transaction(_uri("rw"), "BEGIN IMMEDIATE") as db:
            if _record_id(db) != record_id:
                raise RecordError("conflict")
            yield db
            if db.in_transaction:  # Otherwise the command undid its changes.
                db.commit()
                # secure_delete misses copies left behind when SQLite rebalances a table, so rebuild the file.
                # The change is already saved: if this fails, the next write rebuilds it.
                with suppress(sqlite3.Error, MemoryError):
                    db.execute("VACUUM")


def read(fn: Callable[..., dict]) -> Callable[..., dict]:
    @wraps(fn)
    def command(**fields) -> dict:
        with reading() as db:
            return fn(db, **fields)

    return command


def write(fn: Callable[..., dict]) -> Callable[..., dict]:
    @wraps(fn)
    def command(*, record_id: str, **fields) -> dict:
        with writing(record_id) as db:
            result = fn(db, **fields)
            if "error" in result:
                db.rollback()
            return result

    return command


@read
def status(db: sqlite3.Connection) -> dict:
    record_id = _record_id(db)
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
        raise ValueError
    if not confirmed:
        return {"error": "unconfirmed"}
    with _errors():
        _prepare_folder()
        for _ in range(10):
            before = _file_identity()
            with _transaction(_uri("rwc"), "BEGIN IMMEDIATE") as db:
                # Another process may have deleted the file while this one waited for the lock, and a
                # record saved there would be lost. A file created just now is reopened to compare.
                if before is None or _file_identity() != before:
                    continue
                record_id = _record_id(db)
                if record_id is None:
                    if not _schema_version(db):
                        _create_schema(db)
                    record_id = uuid4().hex
                    db.execute("INSERT INTO meta VALUES (?)", (record_id,))
            return {"record_id": record_id}
        raise RecordError("busy")
