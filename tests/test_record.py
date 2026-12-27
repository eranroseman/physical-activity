from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import sqlite3
import subprocess
import sys

import pytest

import fields
import record as record_module


CLI = Path(record_module.__file__).with_name("cli.py")
posix = pytest.mark.skipif(os.name != "posix", reason="needs POSIX files")
permissions = pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="needs enforced POSIX permissions")


def topics():
    with record_module.reading() as db:
        return db.execute("SELECT count(*) FROM topics").fetchone()[0]


def add_topic(db, field="motivation"):
    db.execute("INSERT INTO topics VALUES ('profile', ?, '\"x\"')", (field,))


def test_first_save_needs_agreement(record, raw_call):
    assert raw_call("status") == {"initialized": False}
    assert raw_call("setup")["error"] == "unconfirmed"
    assert raw_call("setup", confirmed="yes")["error"] == "invalid_input"
    assert not record.exists()
    created = raw_call("setup", confirmed=True)
    assert re.fullmatch("[0-9a-f]{32}", created["record_id"])
    assert raw_call("status") == {"initialized": True, "record_id": created["record_id"]}
    assert raw_call("setup", confirmed=True) == created
    assert (record / ".gitignore").read_text(encoding="utf-8") == "*\n"
    if os.name == "posix":
        assert record.stat().st_mode & 0o777 == 0o700


@posix
def test_setup_tightens_an_existing_folder(record, raw_call):
    record.mkdir()
    record.chmod(0o755)
    (record / ".gitignore").write_text("mine\n", encoding="utf-8")
    raw_call("setup", confirmed=True)
    assert record.stat().st_mode & 0o777 == 0o700
    assert (record / ".gitignore").read_text(encoding="utf-8") == "mine\n"


def test_default_folder(monkeypatch, tmp_path):
    monkeypatch.delenv("PHYSICAL_ACTIVITY_HOME")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert record_module.database() == tmp_path / ".physical-activity" / "record.db"


def test_relative_folder_becomes_absolute(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PHYSICAL_ACTIVITY_HOME", "private")
    assert record_module.folder() == tmp_path / "private"


@pytest.mark.parametrize("name", ["a b", "a#b", "a%20b", "café", pytest.param("a?b", marks=posix)])
def test_awkward_folder(name, tmp_path, monkeypatch, raw_call):
    monkeypatch.setenv("PHYSICAL_ACTIVITY_HOME", str(tmp_path / name))
    created = raw_call("setup", confirmed=True)
    assert (tmp_path / name / "record.db").is_file()
    assert raw_call("status")["record_id"] == created["record_id"]


# Only the cross-platform fixture uses a pure path. Real files use Path.as_uri().
@pytest.mark.filterwarnings("ignore:pathlib.PurePath.as_uri.*deprecated:DeprecationWarning")
@pytest.mark.parametrize("name", ["record.db", "record.lock"])
def test_network_home_keeps_server_in_sqlite_path(name):
    path = PureWindowsPath("//server/share/private #1") / name
    assert record_module._sqlite_uri(path) == f"file:////server/share/private%20%231/{name}"


def test_concurrent_setup_creates_one_record(raw_call):
    with ThreadPoolExecutor(8) as pool:
        receipts = list(pool.map(lambda _: raw_call("setup", confirmed=True), range(8)))
    assert len({r["record_id"] for r in receipts}) == 1


@posix
def test_setup_reopens_a_file_deleted_before_it_took_the_lock(record_id, monkeypatch):
    with record_module.writing(record_id) as db:
        db.execute("DELETE FROM meta")
    connect, opened = sqlite3.connect, []

    def delete_first(*args, **options):
        db = connect(*args, **options)
        if not opened:
            record_module.database().unlink()
        opened.append(db)
        return db

    monkeypatch.setattr(sqlite3, "connect", delete_first)
    created = record_module.setup(confirmed=True)
    assert len(opened) > 1
    assert record_module.status() == {"initialized": True, **created}


def test_setup_gives_up_when_the_file_keeps_changing(record_id, monkeypatch):
    identities = iter(range(1000))
    monkeypatch.setattr(record_module, "_file_identity", lambda: next(identities))
    with pytest.raises(record_module.RecordError) as error:
        record_module.setup(confirmed=True)
    assert error.value.response == {"error": "busy"}


@pytest.mark.parametrize("leftover", ["empty file", "no record ID"])
def test_record_without_an_id_is_uninitialized(leftover, record, raw_call):
    if leftover == "empty file":
        record.mkdir()
        (record / "record.db").touch()
    else:
        raw_call("setup", confirmed=True)
        with closing(sqlite3.connect(record / "record.db")) as db, db:
            db.execute("DELETE FROM meta")
    assert raw_call("status") == {"initialized": False}
    assert topics() == 0
    with pytest.raises(record_module.RecordError) as error, record_module.writing("f" * 32):
        pass
    assert error.value.response == {"error": "conflict"}
    created = raw_call("setup", confirmed=True)
    assert raw_call("status") == {"initialized": True, **created}


def test_reading_without_a_record_creates_nothing(record):
    assert topics() == 0
    assert not record.exists()


def test_connections_enforce_links_and_erase_deleted_text(record_id):
    with record_module.writing(record_id) as db:
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert db.execute("PRAGMA secure_delete").fetchone()[0] == 1
    with pytest.raises(record_module.RecordError) as error, record_module.writing(record_id) as db:
        db.execute("INSERT INTO reflections VALUES ('f-1', '2026-12-14', 'x', 'a-missing')")
    assert error.value.response == {"error": "invalid_input"}


def test_successful_write_is_saved(record_id):
    with record_module.writing(record_id) as db:
        add_topic(db)
    assert topics() == 1


def test_saved_change_survives_a_failed_rebuild(record_id, monkeypatch):
    connect, refused = sqlite3.connect, []

    class NoRoom(sqlite3.Connection):
        def execute(self, sql, *args):
            if sql == "VACUUM":
                refused.append(self.in_transaction)
                raise sqlite3.OperationalError("database or disk is full")
            return super().execute(sql, *args)

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", lambda *args, **options: connect(*args, factory=NoRoom, **options))
        saved = record_module.write(lambda db: add_topic(db) or {"saved": True})(record_id=record_id)
        assert saved == {"saved": True}
        # A write that was undone leaves nothing to rebuild.
        refusal = record_module.write(lambda db: add_topic(db, "goal") or {"error": "unconfirmed"})
        assert refusal(record_id=record_id) == {"error": "unconfirmed"}
    assert refused == [False]
    assert topics() == 1


def test_failed_write_changes_nothing(record_id):
    with pytest.raises(RuntimeError), record_module.writing(record_id) as db:
        db.execute("INSERT INTO topics VALUES ('profile', 'motivation', '\"x\"')")
        raise RuntimeError
    with record_module.reading() as db:
        assert db.execute("SELECT count(*) FROM topics").fetchone()[0] == 0


def test_programming_mistake_is_not_reported_as_damage(record_id):
    for connect in (record_module.reading, lambda: record_module.writing(record_id)):
        with pytest.raises(sqlite3.ProgrammingError), connect() as db:
            db.execute("SELECT ?", ())


def test_reading_cannot_change_the_record(record_id):
    with pytest.raises(record_module.RecordError) as error, record_module.reading() as db:
        add_topic(db)
    assert error.value.response == {"error": "unavailable"}
    assert topics() == 0


def test_reading_recovers_an_interrupted_write(record, record_id, tmp_path, monkeypatch):
    with closing(sqlite3.connect(record / "record.db", isolation_level=None)) as db:
        db.execute("PRAGMA cache_size = 1")
        db.execute("BEGIN IMMEDIATE")
        for number in range(500):
            add_topic(db, f"{number}" * 100)
        # As a crash would leave it: some pages written, with the journal that undoes them.
        shutil.copytree(record, tmp_path / "crashed")
        db.rollback()
    crashed = tmp_path / "crashed"
    assert (crashed / "record.db").read_bytes() != (record / "record.db").read_bytes()
    monkeypatch.setenv("PHYSICAL_ACTIVITY_HOME", str(crashed))
    assert topics() == 0
    assert record_module.status() == {"initialized": True, "record_id": record_id}
    assert not (crashed / "record.db-journal").exists()


def test_command_decorators(record_id):
    @record_module.write
    def save(db, *, field, fail=False):
        add_topic(db, field)
        return {"error": "conflict"} if fail else {"saved": field}

    @record_module.read
    def show(db, *, section):
        rows = db.execute("SELECT field FROM topics WHERE section = ?", (section,))
        return {"fields": [field for field, in rows]}

    assert save(record_id=record_id, field="health", fail=True) == {"error": "conflict"}
    assert save(record_id=record_id, field="equipment") == {"saved": "equipment"}
    assert show(section="profile") == {"fields": ["equipment"]}
    with pytest.raises(TypeError):
        save(field="health")


def test_wrong_record_id(record, raw_call):
    for exists in (False, True):
        if exists:
            raw_call("setup", confirmed=True)
        with pytest.raises(record_module.RecordError) as error, record_module.writing("f" * 32):
            pass
        assert error.value.response == {"error": "conflict"}
        for malformed in ("bad", None):
            with pytest.raises(ValueError), record_module.writing(malformed):
                pass
        assert record.exists() == exists


def test_lock_timeout(record_id, monkeypatch):
    monkeypatch.setattr(record_module, "TIMEOUT", 0.1)
    with closing(sqlite3.connect(record_module.database(), isolation_level=None)) as other:
        other.execute("BEGIN IMMEDIATE")
        with pytest.raises(record_module.RecordError) as error, record_module.writing(record_id):
            pass
        assert error.value.response == {"error": "busy"}


def test_damaged_file(record, raw_call):
    record.mkdir()
    (record / "record.db").write_bytes(b"not a database" * 100)
    assert raw_call("status") == {"error": "damaged_record"}
    assert raw_call("setup", confirmed=True) == {"error": "damaged_record"}
    assert (record / "record.db").read_bytes() == b"not a database" * 100


@pytest.mark.parametrize("version", [0, 1])
def test_foreign_database_is_damaged(version, record, raw_call):
    record.mkdir()
    with closing(sqlite3.connect(record / "record.db")) as db, db:
        db.execute("CREATE TABLE other (x)")
        db.execute(f"PRAGMA user_version = {version}")
    before = (record / "record.db").read_bytes()
    for result in (raw_call("status"), raw_call("setup", confirmed=True)):
        assert result == {"error": "damaged_record"}
    assert (record / "record.db").read_bytes() == before


def test_newer_schema(record, record_id, raw_call):
    with closing(sqlite3.connect(record / "record.db")) as db:
        db.execute("PRAGMA user_version = 2")
    before = (record / "record.db").read_bytes()
    assert raw_call("status") == {"error": "unsupported_record"}
    assert raw_call("setup", confirmed=True) == {"error": "unsupported_record"}
    assert (record / "record.db").read_bytes() == before


@permissions
def test_unwritable_folder(record, record_id):
    before = (record / "record.db").read_bytes()
    record.chmod(0o500)
    try:
        with pytest.raises(record_module.RecordError) as error, record_module.writing(record_id) as db:
            add_topic(db)
    finally:
        record.chmod(0o700)
    assert error.value.response == {"error": "unavailable"}
    assert (record / "record.db").read_bytes() == before


@permissions
def test_unreadable_folder_is_not_a_missing_record(record, record_id):
    record.chmod(0)
    try:
        for use in (record_module.status, record_module.writing(record_id).__enter__):
            with pytest.raises(record_module.RecordError) as error:
                use()
            assert error.value.response == {"error": "unavailable"}
    finally:
        record.chmod(0o700)


def test_missing_parent_is_unavailable(record, raw_call):
    record.write_text("a file", encoding="utf-8")
    assert raw_call("status") == {"initialized": False}
    assert raw_call("setup", confirmed=True) == {"error": "unavailable"}
    assert record.read_text(encoding="utf-8") == "a file"


@pytest.mark.parametrize("body, code, expected", [
    (b"\xef\xbb\xbf" + "{}".encode(), 0, {"initialized": False}),
    (b'{"x": "\xff"}', 1, {"error": "invalid_input"}),
    ('\ufeff{"note": "Café"}'.encode(), 1, {"error": "invalid_input", "unknown_field": True}),
])
def test_request_encoding(body, code, expected, root):
    result = subprocess.run([sys.executable, "-B", CLI, "status"], cwd=root, input=body, capture_output=True,
                            env={**os.environ, "PYTHONIOENCODING": "cp1252"})
    assert (result.returncode, json.loads(result.stdout), result.stderr) == (code, expected, b"")


@pytest.mark.parametrize("operation", ["status", "setup", "unknown"])
def test_errors_do_not_echo_input(operation, raw_call):
    extra = {} if operation == "unknown" else {"unknown_field": True}
    assert raw_call(operation, unknown="private") == {"error": "invalid_input", **extra}


def test_version_ignores_key_order():
    assert record_module.version({"a": 1, "b": None}) == record_module.version({"b": None, "a": 1})
    assert record_module.version({"a": 1}) != record_module.version({"a": "1"})
    assert re.fullmatch("[0-9a-f]{64}", record_module.version([]))


def test_weeks():
    assert fields.week_of("2026-12-14") == fields.week_of("2026-12-20") == "2026-W51"
    assert fields.week_of("2027-01-03") == "2026-W53"
    assert fields.week_dates("2026-W51") == ("2026-12-14", "2026-12-20")
    assert fields.week_dates("2026-W53") == ("2026-12-28", "2027-01-03")
    assert fields.week_dates("9999-W52") == ("9999-12-27", "9999-12-31")
    for week in ("2026-W54", "2025-W53", "2026-51", "weeks/2026-W51.md", "2026-W51\n", None):
        with pytest.raises(ValueError):
            fields.week_dates(week)
    for day in ("20261214", "2026-W51-1", "2026-12-32"):
        with pytest.raises(ValueError):
            fields.week_of(day)


def test_new_ids_are_unique():
    first, second = fields.new_id("a"), fields.new_id("a")
    assert re.fullmatch(r"a-[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", first)
    assert first != second


def test_every_writer_checks_identity_before_dispatch(record_id, raw_call):
    from tests.conftest import WRITES

    for operation in WRITES - {"delete_record"}:
        assert raw_call(operation, record_id="f" * 32) == {"error": "conflict"}, operation
        assert raw_call(operation, record_id=None) == {"error": "invalid_input", "field": "record_id"}, operation


def test_write_checks_identity_before_rejecting_db_argument(record_id, raw_call):
    fields = {"date": "2026-12-14", "type": "walk", "minutes": 10, "db": "private"}
    assert raw_call("log", **fields) == {"error": "invalid_input", "field": "record_id"}
    assert raw_call("log", record_id="f" * 32, **fields) == {"error": "conflict"}
    assert raw_call("log", record_id=record_id, **fields) == {"error": "invalid_input", "unknown_field": True}
    assert raw_call("read", section="completed")["entries"] == []
