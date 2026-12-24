from concurrent.futures import ThreadPoolExecutor
import multiprocessing
from threading import Event

import pytest


def test_confirmed_deletion_cannot_overtake_log_to_new_week(record, root, call, monkeypatch):
    import archive
    import logs
    import record as storage

    call("log", date="2026-12-14", type="walk", minutes=20)
    record_id = call("status")["record_id"]
    preview = archive.deletion_preview(root)
    save = storage.save
    started, finished = Event(), Event()

    def delete():
        started.set()
        result = archive.delete_record(root, record_id=record_id, version=preview["version"], confirmed=True)
        finished.set()
        return result

    def race(*args, **kwargs):
        nonlocal deleting
        deleting = pool.submit(delete)
        assert started.wait(5)
        finished.wait(0.3)
        return save(*args, **kwargs)

    monkeypatch.setattr(storage, "save", race)
    deleting = None
    with ThreadPoolExecutor(max_workers=1) as pool:
        saved = logs.log(root, record_id=record_id, date="2026-12-21", type="walk", minutes=15)
    assert deleting.result() == {"error": "conflict"}
    assert (record / saved["path"]).is_file()


def test_pending_append_never_recreates_a_deleted_week(record, root, call, monkeypatch):
    import archive
    import logs
    import record as storage
    import workspace

    first = call("log", date="2026-12-14", type="walk", minutes=20)
    record_id = call("status")["record_id"]
    preview = archive.deletion_preview(root)
    save = storage.save

    def delete_before_save(*args, **kwargs):
        monkeypatch.setattr(storage, "save", save)
        archive.delete_record(root, record_id=record_id, version=preview["version"], confirmed=True)
        return save(*args, **kwargs)

    monkeypatch.setattr(storage, "save", delete_before_save)
    with pytest.raises(workspace.RecordStateError) as error:
        logs.log(root, record_id=record_id, date="2026-12-14", type="walk", minutes=30)
    assert error.value.response["error"] == "conflict"
    assert not (record / first["path"]).exists()
    assert not call("status")["initialized"]


def test_reopen_quick_log(record, call):
    r = call("log", date="2026-12-14", type="walk", minutes=20)
    assert r["path"] == "weeks/2026-W51.md"
    reopened = call("read", path=r["path"])
    assert reopened == {"version": r["version"], "entries": [
        {"kind": "completed", "id": r["id"], "date": "2026-12-14", "type": "walk", "minutes": 20}
    ]}
    assert (record / r["path"]).read_text().startswith(f'### Completed [{r["id"]}]')


def test_same_day_walks_with_unknown_duration(record, call):
    first = call("log", date="2027-01-01", type="walk", minutes=None)
    second = call("log", date="2027-01-01", type="walk", minutes=None)
    assert first["path"] == second["path"] == "weeks/2026-W53.md"
    assert first["id"] != second["id"]
    entries = call("read", path=first["path"])["entries"]
    assert [e["id"] for e in entries] == [first["id"], second["id"]]
    assert [e["minutes"] for e in entries] == [None, None]
    assert (record / first["path"]).read_text().count("- minutes: unknown") == 2


def test_concurrent_log(record, call):
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(
            lambda _: call("log", date="2026-12-14", type="walk", minutes=20), range(4)
        ))
    entries = call("read", path="weeks/2026-W51.md")["entries"]
    assert len(entries) == 4
    assert {e["id"] for e in entries} == {r["id"] for r in results}


@pytest.mark.parametrize("invalid", [
    {"minutes": -1}, {"minutes": True}, {"minutes": "20"}, {"type": " "},
    {"date": "2026-02-29"}, {"start": "25:00"}, {"notes": {}}, {"id": "private"},
])
def test_invalid_log(record, call, invalid):
    fields = {"date": "2026-12-14", "type": "walk", "minutes": 20}
    assert call("log", **(fields | invalid))["error"] == "invalid_input"
    assert not list((record / "weeks").iterdir())


def test_log_rechecks_git_protection(root, record, call):
    (root / ".gitignore").write_bytes(b"")
    assert call("log", date="2026-12-14", type="walk", minutes=20)["error"] == "unsafe_workspace"
    assert not list((record / "weeks").iterdir())


def _write_in_process(root, record_id, preview, operation, first, held, waiting, release, results):
    import archive
    import profile
    import workspace

    flock = workspace.fcntl.flock

    def pause(lock, mode):
        if operation != first:
            waiting.set()
        flock(lock, mode)
        if operation == first:
            held.set()
            assert release.wait(10)

    workspace.fcntl.flock = pause
    try:
        if operation == "reflect":
            response = profile.reflect(root, record_id=record_id, date="2026-12-16", text="Enjoyed the walk")
        else:
            response = archive.delete_record(root, record_id=record_id, version=preview["version"], confirmed=True)
    except workspace.RecordStateError as error:
        response = error.response
    results.put((operation, response))


def _compete(root, record_id, preview, first):
    context = multiprocessing.get_context("spawn")
    held, waiting, release = context.Event(), context.Event(), context.Event()
    results = context.Queue()
    second = "delete" if first == "reflect" else "reflect"
    children = [
        context.Process(target=_write_in_process,
                        args=(root, record_id, preview, op, first, held, waiting, release, results))
        for op in (first, second)
    ]
    try:
        children[0].start()
        assert held.wait(10)
        children[1].start()
        assert waiting.wait(10)
        release.set()
        for child in children:
            child.join(10)
            assert child.exitcode == 0
        outcomes = dict(results.get(timeout=5) for _ in children)
        return outcomes["reflect"], outcomes["delete"]
    finally:
        release.set()
        for child in children:
            if child.is_alive():
                child.kill()
                child.join(5)


def test_reflection_wins_before_delete(root, record_id, call):
    saved, deleted = _compete(root, record_id, call("deletion_preview"), "reflect")
    assert deleted["error"] == "conflict"
    assert call("read", path=saved["path"])["entries"][0]["text"] == "Enjoyed the walk"


def test_delete_wins_before_reflection(root, record_id, call):
    saved, deleted = _compete(root, record_id, call("deletion_preview"), "delete")
    assert deleted["remaining"] == []
    assert saved["error"] == "conflict"
    assert call("deletion_preview")["paths"] == []
