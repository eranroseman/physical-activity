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
    # Terminate just before replacement, without running the writer's cleanup.
    interrupted = subprocess.run([sys.executable, "-B", "-c", """
import os, sys
sys.path.insert(0, sys.argv.pop(1))
import activity
os.replace = lambda *_: os._exit(61)
activity.main()
""", scripts, operation], input=json.dumps(fields), text=True, cwd=root)
    assert interrupted.returncode == 61
    abandoned, = [p for p in record.rglob("*") if p.is_file() and p != record / saved["path"]]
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
    plan = call("plan", week="2026-W53", activities=[walk], version="missing", confirmed=True)
    key, = plan["ids"]
    call("revise", id=key, changes={"date": "2027-01-04"}, version=plan["version"], confirmed=True)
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
    assert call("status") == {"protected": True, "initialized": False}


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


def test_delete_interrupted(root, record, call, monkeypatch):
    import archive

    for path in ("goals.md", "profile.md", "preferences.md"):
        (record / path).write_text("A note")
    preview = call("deletion_preview")
    unlink = Path.unlink

    def fail_second(path):
        if path == record / "preferences.md":
            raise PermissionError
        unlink(path)

    monkeypatch.setattr(Path, "unlink", fail_second)
    result = archive.delete_record(root, version=preview["version"], confirmed=True)
    assert result["error"] == "interrupted"
    assert result["deleted"] == ["goals.md"]
    assert result["remaining"] == call("deletion_preview")["paths"] == ["preferences.md", "profile.md"]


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
