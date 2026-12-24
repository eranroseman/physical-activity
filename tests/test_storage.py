import multiprocessing
import os

import pytest

import storage
import workspace


@storage.write
def save_document(root, *, document, version):
    return {"version": storage.save(root, document, version)}


def test_save_requires_verified_write(root, record):
    doc = storage.load(root, "profile.md")
    with pytest.raises(workspace.UnsafeWorkspace):
        storage.save(root, doc, "missing")
    assert not (record / "profile.md").exists()


@pytest.mark.parametrize("prefix", ["### Completed [", " ### Completed [", "### Completed["])
def test_heading_spacing_keeps_activity_in_summary(record, call, prefix):
    saved = call("log", date="2026-12-14", type="walk", minutes=20)
    path = record / saved["path"]
    text = path.read_text().replace("]\n", "]  \n").replace("### Completed [", prefix)
    path.write_text(text)
    report = call("summary", start="2026-12-14", end="2026-12-14", as_of="2026-12-14")
    assert (report["activities"], report["known_minutes"]) == (1, 20)
    assert call("read", path=saved["path"])["entries"][0]["id"] == saved["id"]
    assert path.read_text() == text


@pytest.mark.parametrize("heading", [
    "### Completed [a-broken]", "### Completed [a-123", "### Completed []",
    "### Completed a-123]", "### Completed", "  ### Completed [a-123]",
])
def test_broken_entry_heading_stops_silent_omission(record, call, heading):
    path = "weeks/2026-W51.md"
    (record / path).write_text("### My notes\n\n" + heading + "\n- minutes: 20\n")
    assert call("read", path=path) == {"error": "invalid_record", "path": path, "line": 3}


def test_batched_reference_checks_see_edits_and_ignore_unsaved_changes(root, record, record_id, call):
    first = call("log", date="2026-12-14", type="walk", minutes=20)
    other = call("log", date="2026-12-21", type="dance", minutes=25)
    with storage.week_cache():
        current = storage.load(root, first["path"])
        pending = storage.load(root, other["path"])
        pending.entries[0]["id"] = first["id"]
        storage.load(root, first["path"])
        edited = (record / other["path"]).read_text().replace(other["id"], first["id"])
        (record / other["path"]).write_text(edited)
        with pytest.raises(storage.RecordError) as error:
            save_document(root, record_id=record_id, document=current, version=first["version"])
        assert error.value.response == {"error": "invalid_record", "path": other["path"], "line": 1}


def test_preserve_manual_edit(record, call):
    r = call("log", date="2026-12-14", type="walk", minutes=20)
    path = record / r["path"]
    original = path.read_bytes().replace(b"\n", b"\r\n")
    original += "### My notes\r\nCafé: déjà vu!\r\n- minutes: 45".encode()
    path.write_bytes(original)
    change = {"id": r["id"], "fields": {"minutes": 25}}
    assert call("correct", version=r["version"], **change) == {
        "error": "conflict", "path": r["path"], "line": 4,
    }
    assert path.read_bytes() == original
    fresh = call("read", path=r["path"])
    result = call("correct", version=fresh["version"], **change)
    assert path.read_bytes() == original.replace(b"minutes: 20", b"minutes: 25")
    assert call("read", path=r["path"])["version"] == result["version"]


def test_stale_correction_matching_manual_edit_points_to_same_entry(record, call):
    call("log", date="2026-12-14", type="dance", minutes=30)
    walk = call("log", date="2026-12-14", type="walk", minutes=20)
    path = record / walk["path"]
    edited = path.read_text().replace("minutes: 20", "minutes: 25") + "\n### Notes\nNice day.\n"
    path.write_text(edited)
    result = call("correct", id=walk["id"], version=walk["version"], fields={"minutes": 25})
    assert result == {"error": "conflict", "path": walk["path"], "line": 9}
    assert path.read_text() == edited


def test_missing_and_unmanaged_documents(record, call):
    assert call("read", path="profile.md") == {"entries": [], "version": "missing"}
    for path in ("imports/a.csv", "../outside", "weeks/other.md", "/etc/passwd", ""):
        assert "error" in call("read", path=path)


def test_multiline_field_roundtrip(record, call):
    note = 'A "quote" and \\n\r\n### Completed [a-00000000-0000-0000-0000-000000000000]\n- type: jog\u2028'
    r = call("log", date="2026-12-14", type="walk", minutes=20, notes=note)
    assert (record / r["path"]).read_bytes().count(b"\n### Completed") == 0
    result = call("correct", id=r["id"], version=r["version"], fields={"start": "13:20"})
    entries = call("read", path=result["path"])["entries"]
    assert len(entries) == 1
    assert entries[0]["notes"] == note
    assert entries[0]["start"] == "13:20"


@pytest.mark.parametrize(("extra", "line"), [
    (b"- minutes: 25\n", 5), (b"- planned_id: p-missing\n", 5), (b"- start: 12:90\n", 5),
    (b"- notes: \"private\n", 5), (b"duplicate", 5),
])
def test_invalid_record_has_location(record, call, extra, line):
    r = call("log", date="2026-12-14", type="walk", minutes=20)
    path = record / r["path"]
    original = path.read_bytes()
    path.write_bytes(original + (original if extra == b"duplicate" else extra))
    assert call("read", path=r["path"]) == {
        "error": "invalid_record", "path": r["path"], "line": line
    }


def test_interrupted_replacement(root, record, record_id, call, monkeypatch):
    import completed

    r = call("log", date="2026-12-14", type="walk", minutes=20)
    path = record / r["path"]
    original = path.read_bytes()

    def interrupted(source, destination):
        assert source.parent == destination.parent == path.parent
        raise OSError

    monkeypatch.setattr(os, "replace", interrupted)
    with pytest.raises(OSError):
        completed.correct(root, record_id=record_id, id=r["id"], version=r["version"], fields={"minutes": 25})
    assert path.read_bytes() == original
    assert list(path.parent.iterdir()) == [path]


def test_preserve_mixed_endings_when_adding_field(record, call):
    r = call("log", date="2026-12-14", type="walk", minutes=20)
    path = record / r["path"]
    original = path.read_bytes().replace(b"walk\n", b"walk\r\n")
    path.write_bytes(original + b"\nA note\n")
    fresh = call("read", path=r["path"])
    updated = call("correct", id=r["id"], version=fresh["version"], fields={"notes": "Park"})
    assert "error" not in updated
    assert path.read_bytes() == original + b"- notes: Park\n\nA note\n"


def test_editor_changes_before_replace(root, record, record_id, call, monkeypatch):
    import completed

    r = call("log", date="2026-12-14", type="walk", minutes=20)
    path = record / r["path"]
    edited = path.read_bytes() + b"\nEvening walk.\n"
    open_temporary = storage.NamedTemporaryFile

    def edit_during_save(**kwargs):
        path.write_bytes(edited)
        return open_temporary(**kwargs)

    monkeypatch.setattr(storage, "NamedTemporaryFile", edit_during_save)
    with pytest.raises(storage.RecordError) as exc:
        completed.correct(root, record_id=record_id, id=r["id"], version=r["version"], fields={"minutes": 25})
    assert exc.value.response == {"error": "conflict", "path": r["path"], "line": 4}
    assert path.read_bytes() == edited
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("operation", ["read", "log", "correct"])
def test_duplicate_id_across_weeks(record, call, operation):
    r = call("log", date="2026-12-14", type="walk", minutes=20)
    original = (record / r["path"]).read_bytes()
    duplicate = "weeks/2026-W52.md"
    (record / duplicate).write_bytes(original)
    requests = {
        "read": {"path": r["path"]},
        "log": {"date": "2026-12-15", "type": "walk", "minutes": 10},
        "correct": {"id": r["id"], "version": r["version"], "fields": {"minutes": 25}},
    }
    result = call(operation, **requests[operation])
    assert result == {"error": "invalid_record", "path": duplicate, "line": 1}
    assert (record / r["path"]).read_bytes() == original
    assert (record / duplicate).read_bytes() == original


def test_duplicate_id_after_load_stops_replacement(root, record, record_id, call):
    r = call("log", date="2026-12-14", type="walk", minutes=20)
    doc = storage.load(root, r["path"])
    doc.entries[0]["minutes"] = 25
    duplicate = "weeks/2026-W52.md"
    (record / duplicate).write_bytes(doc.original)
    with pytest.raises(storage.RecordError) as exc:
        save_document(root, record_id=record_id, document=doc, version=doc.version)
    assert exc.value.response == {"error": "invalid_record", "path": duplicate, "line": 1}
    assert (record / r["path"]).read_bytes() == doc.original


def test_profile_read_does_not_open_weekly_history(record, call):
    (record / "weeks/2026-W51.md").write_bytes(b"\xff")
    assert call("read", path="profile.md") == {"entries": [], "version": "missing"}


def test_save_scope_is_bound_to_this_workspace_and_call(root, record, record_id):
    from contextvars import copy_context
    import shutil

    copy = root.parent / "copy"
    shutil.copytree(root, copy)
    doc = storage.load(root, "profile.md")

    @storage.write
    def prepare(root):
        with pytest.raises(workspace.UnsafeWorkspace):
            storage.save(copy, doc, "missing")
        return {"context": copy_context()}

    context = prepare(root, record_id=record_id)["context"]
    with pytest.raises(workspace.UnsafeWorkspace):
        context.run(storage.save, root, doc, "missing")
    assert not (record / "profile.md").exists()


def test_every_writer_checks_identity_before_dispatch(record, raw_call):
    for operation in ("log", "correct", "update", "reflect", "review", "plan", "revise",
                      "decide", "reserve", "acknowledge", "apply_import", "export"):
        assert raw_call(operation, record_id="new") == {"error": "conflict"}, operation
        assert raw_call(operation, record_id=None) == {"error": "invalid_input"}, operation
    assert raw_call("deletion_preview")["paths"] == []


@pytest.mark.parametrize("operation", ["export", "correct"])
@pytest.mark.parametrize("invalidate", ["identity", "protection"])
def test_check_after_staging(root, record, record_id, call, monkeypatch, operation, invalidate):
    import archive
    import completed

    walk = call("log", date="2026-12-16", type="walk", minutes=10)
    original = (record / walk["path"]).read_bytes()
    open_file = storage.NamedTemporaryFile

    def staged(**kwargs):
        if invalidate == "identity":
            workspace.revoke(root, record_id)
        else:
            (root / ".gitignore").write_text("")
        return open_file(**kwargs)

    monkeypatch.setattr(archive if operation == "export" else storage, "NamedTemporaryFile", staged)
    error = workspace.RecordStateError if invalidate == "identity" else workspace.UnsafeWorkspace
    with pytest.raises(error):
        if operation == "export":
            archive.export(root, record_id=record_id)
        else:
            completed.correct(root, record_id=record_id, id=walk["id"], version=walk["version"], fields={"minutes": 25})
    assert (record / walk["path"]).read_bytes() == original
    assert not list((record / "exports").glob("*"))
    assert list((record / "weeks").iterdir()) == [record / walk["path"]]


def _write_in_process(root, record_id, preview, operation, first, held, waiting, release, results):
    import archive
    import profile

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
