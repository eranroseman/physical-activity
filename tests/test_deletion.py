from contextlib import closing, contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

import pytest

import record as store


LOG = {"date": "2026-12-14", "type": "walk", "minutes": 20}


def test_delete_everything(call, raw_call, record, record_id):
    call("log", **LOG)
    preview = call("deletion_preview")
    assert preview["counts"]["completed"] == 1
    assert call("delete_record", version=preview["version"])["error"] == "unconfirmed"
    assert call("delete_record", version=preview["version"], confirmed=1)["error"] == "invalid_input"
    assert raw_call("delete_record", version=preview["version"], confirmed=True)["error"] == "invalid_input"
    assert call("delete_record", record_id="f" * 32, version=preview["version"], confirmed=True)["error"] == "conflict"
    call("log", **LOG)
    assert call("delete_record", version=preview["version"], confirmed=True)["error"] == "conflict"
    preview = call("deletion_preview")
    assert call("delete_record", version=preview["version"], confirmed=True) == {"deleted": True}
    assert not (record / "record.db").exists()
    assert raw_call("status") == {"initialized": False}
    assert raw_call("log", record_id=record_id, **LOG)["error"] == "conflict"
    assert raw_call("setup", confirmed=True)["record_id"] != record_id


def test_counts_and_content_version(week45, call, record_id):
    with store.writing(record_id) as db:
        for section, key in [("profile", "health"), ("preferences", "activities"), ("goals", "goal")]:
            db.execute("INSERT INTO topics VALUES (?, ?, ?)", (section, key, '"walk"'))
        db.execute("INSERT INTO reviews VALUES ('r', '2026-W51', '{}', 0)")
    call("reflect", date="2026-12-14", text="rest")
    preview = call("deletion_preview")
    assert preview["counts"] == {"completed": 3, "weeks_planned": 1, "reflections": 1, "reviews": 1, "answers": 3}
    with store.writing(record_id) as db:
        db.execute("UPDATE topics SET value = ?", ('"rest"',))
    assert call("delete_record", version=preview["version"], confirmed=True) == {"error": "conflict"}


def test_preserve_other_files_and_csv(record_id, call, record):
    other = record / "other"
    other.write_text("mine", encoding="utf-8")
    csv = record / "activity.csv"
    contents = "date,type,duration\n2026-12-16,walk,10\n"
    csv.write_text(contents, encoding="utf-8")
    source = {"file": str(csv), "source": "watch"}
    preview = call("preview", **source)
    assert call("apply_import", **source, decisions={"2": "new"}, version=preview["version"])["saved"]
    assert call("delete_record", version=call("deletion_preview")["version"], confirmed=True) == {"deleted": True}
    assert csv.read_text(encoding="utf-8") == contents
    assert other.read_text(encoding="utf-8") == "mine"


def test_malformed_text_requires_a_fresh_byte_preview(record_id, call, raw_call):
    call("log", **LOG)
    path = store.database()

    def damage(value):
        with closing(sqlite3.connect(path)) as db:
            db.execute("UPDATE completed SET notes = CAST(? AS TEXT)", (value,))
            db.commit()
            assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        return path.read_bytes()

    first = damage(b"\xff")
    assert call("read", section="completed") == {"error": "damaged_record"}
    preview = raw_call("deletion_preview")
    assert preview == {"unreadable": True, "version": sha256(first).hexdigest()}
    second = damage(b"\xfe")
    assert raw_call("delete_record", version=preview["version"], confirmed=True) == {"error": "conflict"}
    assert path.read_bytes() == second
    fresh = raw_call("deletion_preview")
    assert fresh == {"unreadable": True, "version": sha256(second).hexdigest()}
    assert raw_call("delete_record", version=fresh["version"], confirmed=True) == {"deleted": True}
    assert not path.exists()


def test_delete_a_damaged_file(raw_call, record):
    raw_call("deletion_preview")
    assert not record.exists()
    record.mkdir()
    path = record / "record.db"
    path.write_bytes(b"not a database" * 100)
    preview = raw_call("deletion_preview")
    assert preview["unreadable"] is True
    assert list(record.iterdir()) == [path]
    assert raw_call("delete_record", version="0" * 64, confirmed=True)["error"] == "conflict"
    path.write_bytes(b"new contents" * 100)
    assert raw_call("delete_record", version=preview["version"], confirmed=True)["error"] == "conflict"
    preview = raw_call("deletion_preview")
    journal = record / "record.db-journal"
    journal.write_bytes(b"private")
    assert raw_call("delete_record", version=preview["version"], confirmed=True) == {"deleted": True}
    assert not path.exists() and not journal.exists()
    assert raw_call("setup", confirmed=True)["record_id"]


def test_never_truncate_a_symlink_target(record, tmp_path, raw_call):
    record.mkdir()
    target = tmp_path / "unrelated"
    target.write_bytes(b"damaged" * 100)
    path = store.database()
    path.write_bytes(target.read_bytes())
    preview = raw_call("deletion_preview")
    path.unlink()
    try:
        path.symlink_to(target)
    except OSError:
        pytest.skip("needs symlinks")
    assert raw_call("delete_record", version=preview["version"], confirmed=True).get("error")
    assert target.read_bytes() == b"damaged" * 100


@pytest.fixture
def corrupt_index(record_id):
    with store.writing(record_id) as db:
        db.executemany("INSERT INTO completed (id, date, type) VALUES (?, '2026-12-14', 'walk')",
                       [(str(i),) for i in range(300)])
    with store.reading() as db:
        page = db.execute("SELECT rootpage FROM sqlite_master WHERE name='sqlite_autoindex_completed_1'").fetchone()[0]
        size = db.execute("PRAGMA page_size").fetchone()[0]
    with store.database().open("r+b") as file:
        file.seek((page - 1) * size)
        file.write(bytes(size))


def test_corrupt_index(corrupt_index, call):
    assert call("status")["initialized"]
    preview = call("deletion_preview")
    assert preview["unreadable"]
    assert call("delete_record", version=preview["version"], confirmed=True) == {"deleted": True}
    assert not store.database().exists()


def test_unsupported_record(record_id, call):
    with store.writing(record_id) as db:
        db.execute("PRAGMA user_version = 2")
    before = store.database().read_bytes()
    assert call("deletion_preview") == {"error": "unsupported_record"}
    assert call("delete_record", version="0" * 64, confirmed=True) == {"error": "unsupported_record"}
    assert store.database().read_bytes() == before


@pytest.mark.parametrize("damaged", [False, True])
def test_remaining_is_empty(record_id, damaged, monkeypatch):
    path = store.database()
    if damaged:
        path.write_bytes(b"private" * 100)
    else:
        with store.writing(record_id) as db:
            db.executemany("INSERT INTO completed (id, date, type) VALUES (?, '2026-12-14', 'private')",
                           [(str(i),) for i in range(500)])
    assert b"private" in path.read_bytes()

    def deny(self, **kwargs):
        if self == path:
            raise PermissionError
        unlink(self, **kwargs)

    unlink = Path.unlink
    monkeypatch.setattr(Path, "unlink", deny)
    result = store.delete_record(record_id=record_id, version=store.deletion_preview()["version"], confirmed=True)
    assert result == {"deleted": True, "remaining": str(path)}
    assert b"private" not in path.read_bytes()
    if damaged:
        assert not path.read_bytes()
    assert store.status() == {"initialized": False}


@pytest.mark.parametrize("removed", [False, True])
def test_disappearing_file_at_write_open(removed, record_id, monkeypatch):
    def fail(*args, **kwargs):
        if removed:
            store.database().unlink()
        raise sqlite3.OperationalError("unable to open database file")

    monkeypatch.setattr(sqlite3, "connect", fail)
    with pytest.raises(store.RecordError) as error, store.writing(record_id):
        pytest.fail()
    assert error.value.response == {"error": "conflict" if removed else "unavailable"}


def test_busy_cleanup_after_commit(record_id, monkeypatch):
    version = store.deletion_preview()["version"]
    connect = sqlite3.connect
    with closing(connect(store.database())) as blocker:
        class BlockCleanup(sqlite3.Connection):
            def execute(self, sql, *args):
                result = super().execute(sql, *args)
                if sql == "VACUUM":
                    blocker.execute("BEGIN IMMEDIATE")
                return result

        monkeypatch.setattr(store, "TIMEOUT", 0.05)
        monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: connect(*a, **kw, factory=BlockCleanup))
        result = store.delete_record(record_id=record_id, version=version, confirmed=True)
        assert result == {"deleted": True, "remaining": str(store.database())}
    assert not store.status()["initialized"]


# Signal only once SQLite itself has detected lock contention. Retry on the same handle.
WAITER = """
from hashlib import sha256
import json, sqlite3, sys
from pathlib import Path
import cli
connect = sqlite3.connect
class Signal(sqlite3.Connection):
    def execute(self, sql, *args):
        if sql == 'BEGIN IMMEDIATE':
            super().execute('PRAGMA busy_timeout = 0')
            try:
                return super().execute(sql, *args)
            except sqlite3.OperationalError as exc:
                assert 'locked' in str(exc)
                super().execute('PRAGMA busy_timeout = 5000')
                Path(sys.argv[1]).touch()
        return super().execute(sql, *args)
sqlite3.connect = lambda *a, **kw: connect(*a, **kw, factory=Signal)
try:
    print(json.dumps(cli.dispatch(sys.argv[2], json.loads(sys.argv[3]))))
except cli.record.RecordError as error:
    print(json.dumps(error.response))
"""


@pytest.mark.parametrize("operation,retry", [("log", False), ("reflect", False), ("setup", False), ("setup", True)])
def test_waiting_command(operation, retry, record_id, monkeypatch, tmp_path, request):
    if operation == "reflect":
        request.getfixturevalue("corrupt_index")
    version = store.deletion_preview()["version"]
    marker = tmp_path / "waiting"
    fields = {"confirmed": True} if operation == "setup" else dict(LOG, record_id=record_id)
    if operation == "reflect":
        fields = dict(record_id=record_id, date="2026-12-15", text="new note")
    connect, unlink = sqlite3.connect, Path.unlink
    children, attempts = [], []

    def wait_for_lock():
        children.append(subprocess.Popen(
            [sys.executable, "-B", "-c", WAITER, str(marker), operation, json.dumps(fields)],
            cwd=Path(store.__file__).parent, stdout=subprocess.PIPE, encoding="utf-8",
        ))
        deadline = time.monotonic() + 5
        while not marker.exists():
            assert time.monotonic() < deadline and children[0].poll() is None
            time.sleep(0.01)

    class StartWaiter(sqlite3.Connection):
        def commit(self):
            if self.total_changes and not children:
                wait_for_lock()
            super().commit()

    def remove(self, **kwargs):
        if operation == "reflect" and self.name == "record.db-journal":
            wait_for_lock()
        if self == store.database():
            attempts.append(self)
            if retry and len(attempts) == 1:
                raise PermissionError
        unlink(self, **kwargs)

    monkeypatch.setattr(Path, "unlink", remove)
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: connect(*a, **kw, factory=StartWaiter))
    try:
        result = store.delete_record(record_id=record_id, version=version, confirmed=True)
        output, _ = children[0].communicate(timeout=10)
    finally:
        for child in children:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)
    if operation in {"log", "reflect"}:
        assert json.loads(output) == {"error": "conflict"}
        assert not store.status()["initialized"]
    else:
        assert result == {"deleted": True}
        assert len(attempts) == 1 + int(retry or sys.platform == "win32")
        new_id = json.loads(output)["record_id"]
        assert new_id != record_id
        assert store.status() == {"initialized": True, "record_id": new_id}
    assert (store.folder() / "record.lock").read_bytes() == b""


def test_new_record_before_cleanup_is_preserved(record_id, monkeypatch):
    version = store.deletion_preview()["version"]
    connect = sqlite3.connect

    class ReplaceAfterCommit(sqlite3.Connection):
        def execute(self, sql, *args):
            result = super().execute(sql, *args)
            if sql == "VACUUM":
                with closing(connect(store.database())) as replacement, replacement:
                    replacement.execute("INSERT INTO meta VALUES (?)", ("a" * 32,))
            return result

    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: connect(*a, **kw, factory=ReplaceAfterCommit))
    assert store.delete_record(record_id=record_id, version=version, confirmed=True) == {"deleted": True}
    assert store.status() == {"initialized": True, "record_id": "a" * 32}


def test_journal_failure_stops_damaged_deletion(record, raw_call):
    record.mkdir()
    path = store.database()
    path.write_bytes(b"private" * 100)
    version = raw_call("deletion_preview")["version"]
    (record / "record.db-journal").mkdir()
    assert raw_call("delete_record", version=version, confirmed=True) == {"error": "unavailable"}
    assert path.read_bytes() == b"private" * 100


def test_missing_table(record_id, raw_call):
    with store.writing(record_id) as db:
        db.execute("DROP TABLE reminders")
    preview = raw_call("deletion_preview")
    assert preview["unreadable"]
    assert raw_call("delete_record", confirmed=True, version=preview["version"]) == {"deleted": True}


@pytest.mark.parametrize("target", ["record.db", "record.lock", "damaged"])
def test_close_failure_after_deletion(target, record_id, monkeypatch):
    path = store.database()
    if target == "damaged":
        path.write_bytes(b"private" * 100)
    version = store.deletion_preview()["version"]
    connect, original = sqlite3.connect, Path.open

    class FailClose(sqlite3.Connection):
        def close(self):
            super().close()
            if target in self.uri:
                raise sqlite3.OperationalError("close failed")

    def failing_connect(address, **kwargs):
        db = connect(address, factory=FailClose, **kwargs)
        db.uri = address
        return db

    @contextmanager
    def failing_open(self, mode):
        with original(self, mode) as file:
            yield file
        raise OSError

    monkeypatch.setattr(sqlite3, "connect", failing_connect)
    if target == "damaged":
        monkeypatch.setattr(Path, "open", failing_open)
    result = store.delete_record(record_id=record_id, version=version, confirmed=True)
    assert result["deleted"] is True
    assert not path.exists() or result["remaining"] == str(path)


@pytest.mark.parametrize("blocked", [False, True])
def test_rebuild_and_unlink_fail(record_id, monkeypatch, blocked):
    path = store.database()
    version = store.deletion_preview()["version"]
    connect = sqlite3.connect

    class NoRoom(sqlite3.Connection):
        def execute(self, sql, *args):
            if sql == "VACUUM":
                raise sqlite3.OperationalError("full")
            return super().execute(sql, *args)

    def deny(self, *args, **kwargs):
        raise PermissionError

    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: connect(*a, **kw, factory=NoRoom))
    monkeypatch.setattr(Path, "unlink", deny)
    if blocked:
        monkeypatch.setattr(Path, "open", deny)
    result = store.delete_record(record_id=record_id, version=version, confirmed=True)
    expected = {"deleted": True, "remaining": str(path)}
    if blocked:
        expected["erasure_incomplete"] = True
    else:
        assert path.stat().st_size == 0
    assert result == expected
    assert store.status() == {"initialized": False}
