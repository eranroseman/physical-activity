import json
import subprocess

import pytest


def test_record_id_rotates_only_on_lifecycle_changes(raw_call, root):
    run = raw_call
    assert run("status")["record_id"] == "new"
    assert run("setup", record_id="f" * 32)["error"] == "conflict"
    assert not (root / ".gitignore").exists()
    old = run("setup", record_id="new")["record_id"]
    assert run("setup", record_id=old)["record_id"] == old
    (root / "coaching/profile.md").write_text("A note")
    version = run("deletion_preview")["version"]
    assert run("delete_record", record_id=old, version=version, confirmed=True)["remaining"] == []
    closed = run("status")
    assert closed["state"] == "revoked" and not closed["initialized"]
    assert run("setup", record_id=old)["error"] == "conflict"
    assert run("setup", record_id=closed["record_id"])["error"] == "unconfirmed"
    new = run("setup", record_id=closed["record_id"], restart=True)["record_id"]
    assert len({old, closed["record_id"], new}) == 3


def test_first_save_protection(root, call):
    assert call("status") == {
        "initialized": False, "protected": False, "state": "new", "record_id": "new",
    }
    assert not (root / "coaching").exists()
    assert not (root / ".gitignore").exists()
    setup = call("setup")
    assert setup["protected"] is True
    assert call("setup")["created"] == []
    assert call("status") == {
        "initialized": False, "protected": True, "state": "active", "record_id": setup["record_id"],
    }

    record = root / "coaching"
    assert json.loads((record / ".physical-activity-state").read_text()) == {
        "state": "active", "record_id": setup["record_id"],
    }
    assert {p.name for p in record.iterdir() if p.is_dir()} == {
        "weeks", "reflections", "imports",
    }
    (record / "imports/walk.csv").write_text("walk,20")
    (record / "profile.md").touch()
    assert not call("status")["initialized"]
    (record / "profile.md").write_text("\n")
    assert not call("status")["initialized"]
    (record / "weeks/2026-W51.md").write_text("A walk")
    assert call("status")["initialized"]
    assert not subprocess.check_output(
        ["git", "ls-files", "--others", "--exclude-standard", "coaching"], cwd=root
    )


@pytest.mark.parametrize("unsafe", ["tracked", "symlink", "ignore_link", "nested"])
def test_unsafe_workspace(root, call, unsafe):
    record = root / "coaching"
    record.mkdir()
    outside = root.parent / "outside"
    outside.mkdir()
    if unsafe == "tracked":
        (record / "profile.md").write_text("A note")
        subprocess.run(["git", "add", "-f", "coaching/profile.md"], cwd=root, check=True)
    elif unsafe == "symlink":
        (record / "weeks").symlink_to(outside)
    elif unsafe == "ignore_link":
        (root / ".gitignore").symlink_to(outside / "ignore")
    else:
        (record / "imports").mkdir()
        (record / "imports/input.csv").symlink_to(outside / "input.csv")

    assert call("setup")["error"] == "unsafe_workspace"
    assert not (record / "reflections").exists()
    assert not (root / ".gitignore").exists()
    assert not list(outside.iterdir())


def test_preserve_ignore_and_manual_record(root, call):
    ignore = root / ".gitignore"
    ignore.write_bytes(b"# existing\r\n*.log")
    assert call("setup")["protected"]
    original = ignore.read_bytes()
    assert original.startswith(b"# existing\r\n*.log\n")
    profile = root / "coaching/profile.md"
    profile.write_bytes(b"My note\r\n")
    assert call("setup")["created"] == []
    assert ignore.read_bytes() == original
    assert profile.read_bytes() == b"My note\r\n"


def test_unrelated_negation_before_setup(root, call):
    ignore = root / ".gitignore"
    contents = "/coaching/\n!README.md\n"
    ignore.write_text(contents)
    assert call("setup")["protected"] is True
    assert ignore.read_text() == contents
    subprocess.run(["git", "check-ignore", "-q", "coaching/README.md"], cwd=root, check=True)


def test_failed_exclusion(root, call):
    (root / ".gitignore").write_text("/coaching/\n!/coaching/\n/coaching/profile.md\n")
    assert call("setup")["error"] == "unsafe_workspace"
    assert not (root / "coaching").exists()


def test_broken_git_is_unsafe(root, call):
    (root / ".git/index").write_bytes(b"broken")
    assert call("setup")["error"] == "unsafe_workspace"
    assert not (root / "coaching").exists()


@pytest.mark.parametrize("existing", [None, b"# comment\r/coaching/\r", b"/coaching/\r\n"])
def test_plain_folder(root, call, existing):
    (root / ".git").rename(root.parent / "saved-git")
    if existing is not None:
        (root / ".gitignore").write_bytes(existing)
    setup = call("setup")
    assert setup["protected"]
    if existing == b"/coaching/\r\n":
        assert (root / ".gitignore").read_bytes() == existing
    assert not (root / ".git").exists()
    assert call("status") == {
        "initialized": False, "protected": True, "state": "active", "record_id": setup["record_id"],
    }
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for path in ("coaching/profile.md", "coaching/imports/input.csv"):
        subprocess.run(["git", "check-ignore", "-q", path], cwd=root, check=True)


def test_writer_rechecks_protection(root, record, call):
    import workspace

    workspace.ensure_protected(root)
    (root / ".gitignore").write_text("")
    assert not call("status")["protected"]
    with pytest.raises(workspace.UnsafeWorkspace):
        workspace.ensure_protected(root)


@pytest.mark.parametrize("initial_setup", [True, False])
def test_exception_for_a_specific_date(root, call, initial_setup):
    import workspace

    if not initial_setup:
        assert call("setup")["protected"]
    (root / ".gitignore").write_text(
        "/coaching/\n!/coaching/\n/coaching/*\n!/coaching/weeks/\n"
        "/coaching/weeks/*\n!/coaching/weeks/2026-W51.md\n"
    )
    if initial_setup:
        assert call("setup")["error"] == "unsafe_workspace"
    else:
        with pytest.raises(workspace.UnsafeWorkspace):
            workspace.ensure_protected(root)


def test_alternate_git_index_cannot_hide_tracked_record(root, call, monkeypatch):
    (root / "coaching").mkdir()
    (root / "coaching/profile.md").touch()
    subprocess.run(["git", "add", "-f", "coaching/profile.md"], cwd=root, check=True)
    monkeypatch.setenv("GIT_INDEX_FILE", str(root / "empty-index"))
    assert call("setup")["error"] == "unsafe_workspace"


def test_managed_path_stays_under_coaching(root, record):
    import workspace

    assert workspace.managed_path(root, "weeks/2026-W51.md") == record / "weeks/2026-W51.md"
    (record / "link").symlink_to(root.parent)
    for path in ("../outside", root / "outside", "link/other"):
        with pytest.raises(workspace.UnsafeWorkspace):
            workspace.managed_path(root, path)


def test_invalid_command_does_not_echo_fields(root, call):
    for op in ("setup", "unknown"):
        assert call(op, note="A private note") == {"error": "invalid_input"}
    assert not (root / ".gitignore").exists()


def test_lifecycle_rejects_invalid_requests_before_setup(root, raw_call):
    for request in ({}, {"record_id": None}, {"record_id": "bad"}, {"record_id": 1},
                    {"record_id": "new", "restart": 1}, {"record_id": "new", "restart": "yes"}):
        assert raw_call("setup", **request) == {"error": "invalid_input"}
    assert not (root / ".gitignore").exists()
    assert not (root / "coaching").exists()


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "directory", "invalid_json",
                                 "invalid_state", "invalid_id", "extra", "duplicate"])
def test_unsafe_state_is_never_replaced(root, record, call, kind):
    marker = record / ".physical-activity-state"
    outside = root.parent / "outside"
    original = marker.read_bytes()
    state = json.loads(original)
    if kind in {"symlink", "hardlink"}:
        marker.rename(outside)
        if kind == "symlink":
            marker.symlink_to(outside)
        else:
            marker.hardlink_to(outside)
    elif kind == "directory":
        marker.unlink()
        marker.mkdir()
    else:
        corrupt = {
            "invalid_json": b"private",
            "invalid_state": json.dumps(state | {"state": "new"}).encode(),
            "invalid_id": json.dumps(state | {"record_id": "new"}).encode(),
            "extra": json.dumps(state | {"other": "note"}).encode(),
            "duplicate": b'{"state":"revoked",' + original[1:],
        }
        marker.write_bytes(corrupt[kind])
    before = marker.stat().st_ino
    for command in ("status", "setup", "deletion_preview"):
        assert call(command) == {"error": "unsafe_workspace"}
    assert marker.stat().st_ino == before
    if kind in {"symlink", "hardlink"}:
        assert outside.read_bytes() == original
    elif kind != "directory":
        assert marker.read_bytes() == corrupt[kind]


@pytest.mark.parametrize("name", ["profile.md", "imports/walk.csv", "imports/without_extension",
                                  "weeks/.physical-activity-pending-abcd.tmp", "exports/coaching-" + "f" * 32 + ".zip"])
def test_missing_state_cannot_adopt_personal_data(root, call, name):
    path = root / "coaching" / name
    path.parent.mkdir(parents=True)
    content = "date,type,duration\n2026-12-14,walk,20\n"
    path.write_text(content)
    assert call("status") == {"error": "unsafe_workspace"}
    assert call("setup") == {"error": "unsafe_workspace"}
    assert path.read_text() == content
    assert not (root / ".gitignore").exists()
    assert not (root / "coaching/.physical-activity-state").exists()


def test_writer_checks_identity_without_reading_private_contents(root, record, call, monkeypatch):
    from pathlib import Path

    import workspace

    old = call("status")["record_id"]
    note = record / "profile.md"
    source = record / "imports/watch"
    note.write_text("A note")
    source.write_text("date,type,duration\n")
    read = Path.open

    def private(path, *args, **kwargs):
        assert path not in {note, source}
        return read(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", private)
    with workspace.locked_record(root, old) as base:
        assert base == record
    version = call("deletion_preview")["version"]
    assert call("delete_record", version=version, confirmed=True)["remaining"] == []
    closed = call("status")["record_id"]
    for record_id, reason in [(old, "conflict"), (closed, "unconfirmed")]:
        with pytest.raises(workspace.RecordStateError) as error:
            with workspace.locked_record(root, record_id):
                pytest.fail("Unexpected access to the record")
        assert error.value.response == {"error": reason}


def test_copied_context_reacquires_released_lock(root, record_id):
    from contextvars import copy_context
    import fcntl
    import os

    import workspace

    with workspace.locked_record(root, record_id):
        context = copy_context()

    def verify_lock():
        with workspace.locked_record(root, record_id):
            external = os.open(root, os.O_RDONLY)
            try:
                with pytest.raises(BlockingIOError):
                    fcntl.flock(external, fcntl.LOCK_EX | fcntl.LOCK_NB)
            finally:
                os.close(external)

    context.run(verify_lock)
