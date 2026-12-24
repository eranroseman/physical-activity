import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import pytest


@pytest.mark.parametrize("operation", ["correct", "export"])
def test_abandoned_private_copies_are_in_confirmed_deletion(root, record, call, operation):
    saved = call("log", date="2026-12-16", type="walk", minutes=20, notes="By the river")
    scripts = Path(__file__).resolve().parents[1] / "marketplace/plugins/physical-activity/scripts"
    fields = {} if operation == "export" else {
        "id": saved["id"], "version": saved["version"], "fields": {"minutes": 25},
    }
    fields["record_id"] = call("status")["record_id"]
    # Terminate just before replacement, without running the writer's cleanup.
    interrupted = subprocess.run([sys.executable, "-B", "-c", """
import os, sys
sys.path.insert(0, sys.argv.pop(1))
import activity
os.replace = lambda *_: os._exit(61)
activity.main()
""", scripts, operation], input=json.dumps(fields), text=True, cwd=root)
    assert interrupted.returncode == 61
    marker = record / ".physical-activity-state"
    assert json.loads(marker.read_text()) == {"record_id": call("status")["record_id"], "state": "active"}
    abandoned, = [p for p in record.rglob("*") if p.is_file() and p not in (record / saved["path"], marker)]
    if operation == "export":
        with ZipFile(abandoned) as z:
            assert b"By the river" in z.read(saved["path"])
    else:
        assert b"By the river" in abandoned.read_bytes()
    unrelated = abandoned.with_name("tmp12345678")
    unrelated.write_text("Keep")
    other = abandoned.with_name(".physical-activity-pending-notebook")
    other.write_text("Free notes")
    preview = call("deletion_preview")
    assert set(preview["paths"]) == {saved["path"], str(abandoned.relative_to(record))}
    assert call("delete_record", version=preview["version"], confirmed=True)["remaining"] == []
    assert not abandoned.exists()
    assert unrelated.read_text() == "Keep"
    assert other.read_text() == "Free notes"


def test_export_move(record, call):
    walk = {"date": "2027-01-03", "schedule": "after lunch", "type": "walk",
            "intensity": "moderate", "minutes": 30}
    plan = call("plan", week="2026-W53", activities=[walk],
                versions={"weeks/2026-W53.md": "missing"}, confirmed=True)
    key, = plan["ids"]
    call("revise", id=key, changes={"date": "2027-01-04"},
         versions={"weeks/2026-W53.md": plan["version"], "weeks/2027-W01.md": "missing"}, confirmed=True)
    source = "weeks/2026-W53.md"
    assert not (record / "weeks/2027-W01.md").exists()
    (record / "imports/watch.csv").write_text("date,type,duration\n")
    (record / "profile.md").write_bytes("Café\r\n".encode())
    note = call("reflect", date="2027-01-03", text="Enjoyed the afternoon.")["path"]
    first = call("export")["path"]
    result = call("export")
    assert result["path"] != first
    assert Path(result["path"]).parent == Path("exports")
    with ZipFile(record / result["path"]) as archive:
        assert archive.namelist() == result["files"]
        assert sorted(result["files"]) == sorted([
            source, "profile.md", note, "derived/2026-W53.json", "derived/2027-W01.json",
        ])
        for path in (source, "profile.md", note):
            assert archive.read(path) == (record / path).read_bytes()
        assert archive.read(source).count(b"### Planned") == 1
        original = json.loads(archive.read("derived/2026-W53.json"))
        destination = json.loads(archive.read("derived/2027-W01.json"))
        assert original["active"] == [] and original["rescheduled"] == [key]
        assert original["outgoing"] == destination["active"]
        incoming, = destination["active"]
        assert (incoming["id"], incoming["path"], incoming["date"]) == (key, source, "2027-01-04")


def test_delete_scope(root, record, call):
    (root / "unrelated.txt").write_text("keep")
    keep = ["notes.md", "imports/notes.txt", "exports/other.zip", "weeks/personal.txt"]
    week = call("log", date="2026-12-14", type="walk", minutes=20)["path"]
    note = call("reflect", date="2026-12-14", text="Enjoyed the walk.")["path"]
    (record / "profile.md").write_text("A note")
    (record / "imports/watch.csv").write_text("date,type,duration\n")
    saved = call("export")["path"]
    for path in keep:
        (record / path).write_text("keep")
    preview = call("deletion_preview")
    managed = sorted([week, note, "profile.md", "imports/watch.csv", saved])
    assert preview["paths"] == managed
    (record / "profile.md").write_text("Edited")
    assert call("delete_record", version=preview["version"], confirmed=False)["error"] == "unconfirmed"
    assert call("delete_record", version=preview["version"], confirmed=True)["error"] == "conflict"
    assert (root / "unrelated.txt").read_text() == "keep"
    fresh = call("deletion_preview")
    assert fresh["paths"] == managed
    for invalid in (1, "yes"):
        assert call("delete_record", version=fresh["version"], confirmed=invalid)["error"] == "unconfirmed"
    assert call("delete_record", version=fresh["version"], confirmed=True) == {
        "deleted": managed, "remaining": [],
    }
    assert all(not (record / path).exists() for path in managed)
    assert all((record / path).read_text() == "keep" for path in keep)
    assert (root / "unrelated.txt").read_text() == "keep"
    status = call("status")
    assert status["protected"] and not status["initialized"] and status["state"] == "revoked"


@pytest.mark.parametrize("filename", ["watch", "watch.txt"])
def test_delete_includes_import_by_header(record, call, filename):
    source = f"imports/{filename}"
    content = '\ufeff"duration", date ,type,notes\r\n20,2026-12-14,walk,Park\r\n'
    (record / source).write_text(content)
    keep = {"imports/readme.txt": b"date,type,duration,duration\n",
            "imports/data.bin": b"\xff", "outside.txt": content.encode()}
    for name, data in keep.items():
        (record / name).write_bytes(data)
    review = call("preview", file=source, source="watch")
    result = call("apply_import", file=source, source="watch", digest=review["digest"],
                  versions=review["versions"], decisions={"2": "new"})
    assert result["saved"]["2026-W51"]
    preview = call("deletion_preview")
    assert preview["paths"] == [source, "weeks/2026-W51.md"]
    assert call("delete_record", version=preview["version"], confirmed=True) == {
        "deleted": preview["paths"], "remaining": [],
    }
    assert not (record / source).exists()
    assert all((record / name).read_bytes() == data for name, data in keep.items())


@pytest.mark.parametrize("retry", [True, False])
def test_delete_interrupted(root, record, call, monkeypatch, retry):
    import archive

    for path in ("goals.md", "profile.md", "preferences.md"):
        (record / path).write_text("A note")
    preview = call("deletion_preview")
    old = call("status")["record_id"]
    unlink = Path.unlink

    def fail_second(path):
        assert json.loads((record / ".physical-activity-state").read_text())["state"] == "revoked"
        if path == record / "preferences.md":
            raise PermissionError
        unlink(path)

    monkeypatch.setattr(Path, "unlink", fail_second)
    result = archive.delete_record(root, record_id=old, version=preview["version"], confirmed=True)
    assert result["error"] == "interrupted"
    assert result["deleted"] == ["goals.md"]
    closed = call("status")
    assert closed["state"] == "revoked" and closed["record_id"] != old
    assert closed["initialized"]
    fresh = call("deletion_preview")
    assert result["remaining"] == fresh["paths"] == ["preferences.md", "profile.md"]
    if retry:
        assert call("delete_record", record_id=closed["record_id"], version=fresh["version"],
                    confirmed=True) == {"deleted": fresh["paths"], "remaining": []}
        retried = call("status")
        assert retried["state"] == "revoked" and retried["record_id"] != closed["record_id"]
    else:
        resumed = call("setup", record_id=closed["record_id"], restart=True)
        assert resumed["record_id"] not in (old, closed["record_id"])
        assert call("status")["state"] == "active"
        assert call("deletion_preview")["paths"] == fresh["paths"]
        assert all((record / name).read_text() == "A note" for name in fresh["paths"])
    assert not (record / "goals.md").exists()


def test_unrelated_markdown_preserved_after_deletion(record, call):
    keep = ["weeks/notes.md", "weeks/2026-W99.md", "reflections/notes.md", "reflections/2026-13-30.md"]
    for name in keep:
        (record / name).write_text("keep")
    (record / "profile.md").write_text("A note")
    result = call("export")
    preview = call("deletion_preview")
    assert call("delete_record", version=preview["version"], confirmed=True)["remaining"] == []
    assert not call("status")["initialized"]
    assert result["files"] == ["profile.md"]
    assert all((record / name).read_text() == "keep" for name in keep)


def test_invalid_week_stops_export_and_weekly_view(record, call):
    path = "weeks/2026-W51.md"
    (record / path).write_bytes(b"\xff")
    assert call("export") == {"error": "invalid_record", "path": path, "line": 1}
    assert not (record / "exports").exists()
    (record / path).rename(record / "bad-input")
    (record / path).symlink_to(record / "missing")
    assert call("week", week="2026-W51") == {"error": "unsafe_workspace"}
    assert call("export") == {"error": "unsafe_workspace"}


@pytest.mark.parametrize("unsafe", ["symlink", "unprotected"])
def test_archive_rechecks_protection(root, record, call, unsafe):
    (record / "profile.md").write_text("A note")
    preview = call("deletion_preview")
    outside = root.parent / "outside"
    outside.mkdir()
    if unsafe == "symlink":
        (record / "exports").symlink_to(outside)
    else:
        (root / ".gitignore").write_text("")
    for op in ("export", "deletion_preview"):
        assert call(op) == {"error": "unsafe_workspace"}
    assert call("delete_record", version=preview["version"], confirmed=True) == {"error": "unsafe_workspace"}
    assert not list(outside.iterdir())
    assert (record / "profile.md").read_text() == "A note"


def test_deletion_consent_expires_when_identical_record_recreated(record, call, raw_call):
    old = call("status")["record_id"]
    path = record / "profile.md"
    path.write_text("A note")
    preview = call("deletion_preview")
    request = {"version": preview["version"], "confirmed": True}
    assert raw_call("delete_record", **request)["error"] == "invalid_input"
    assert call("delete_record", record_id="bad", **request)["error"] == "invalid_input"
    assert call("delete_record", **request)["deleted"] == ["profile.md"]
    closed = call("status")["record_id"]
    assert call("setup", record_id=closed, restart=1) == {"error": "invalid_input"}
    current = call("setup", record_id=closed, restart=True)["record_id"]
    path.write_text("A note")
    assert call("delete_record", **request) == {"error": "conflict"}
    fresh = call("deletion_preview")
    assert call("delete_record", record_id=old, version=fresh["version"], confirmed=True) == {"error": "conflict"}
    assert call("status")["record_id"] == current
    assert path.read_text() == "A note"


def test_failed_revocation_preserves_record(root, record, call, monkeypatch):
    import os
    import archive

    note = record / "profile.md"
    note.write_text("A note")
    before = {p: p.read_bytes() for p in record.iterdir() if p.is_file()}
    version = call("deletion_preview")["version"]
    old = call("status")["record_id"]

    def fail(source, target):
        assert source.parent == target.parent == record
        assert target.name == ".physical-activity-state"
        raise OSError

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError):
        archive.delete_record(root, record_id=old, version=version, confirmed=True)
    assert {p: p.read_bytes() for p in record.iterdir() if p.is_file()} == before
    assert call("status")["state"] == "active"


@pytest.mark.parametrize(("record_id", "error"), [("bad", "invalid_input"), ("f" * 32, "conflict")])
def test_delete_checks_record_id_before_exclusion_on_fresh_workspace(root, raw_call, record_id, error):
    result = raw_call("delete_record", record_id=record_id, version="0" * 64, confirmed=True)
    assert result == {"error": error}
    assert list(root.iterdir()) == [root / ".git"]


def test_old_commands_cannot_write_after_restart(raw_call, root):
    run = raw_call
    old = run("setup", record_id="new")["record_id"]
    day = "2026-12-16"
    assert "id" in run("log", record_id=old, date=day, type="walk", minutes=10)
    preview = run("deletion_preview")
    run("delete_record", record_id=old, version=preview["version"], confirmed=True)
    closed = run("status")["record_id"]
    assert run("reserve", record_id=closed, now="2026-12-20T18:00:00")["error"] == "unconfirmed"
    current = run("setup", record_id=closed, restart=True)["record_id"]
    assert current != old
    for op, fields in [
        ("reflect", dict(date=day, text="Enjoyed the walk")),
        ("reserve", dict(now="2026-12-16T08:00:00")),
        ("acknowledge", dict(ids=["review/2026-W51"], version="reserved@2026-12-20T18:00:00")),
        ("export", {}),
    ]:
        assert run(op, record_id=old, **fields)["error"] == "conflict"
    assert run("reflect", date=day, text="test")["error"] == "invalid_input"
    assert run("deletion_preview")["paths"] == []
    assert not (root / "coaching/exports").exists()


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
    import logs
    import record as storage
    import workspace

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
            logs.correct(root, record_id=record_id, id=walk["id"], version=walk["version"], fields={"minutes": 25})
    assert (record / walk["path"]).read_bytes() == original
    assert not list((record / "exports").glob("*"))
    assert list((record / "weeks").iterdir()) == [record / walk["path"]]
