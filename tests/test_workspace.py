import subprocess

import pytest


def test_first_save_protection(root, call):
    assert not call("status")["initialized"]
    assert not (root / "coaching").exists()
    assert not (root / ".gitignore").exists()
    assert call("setup")["protected"] is True
    assert call("setup")["created"] == []
    assert call("status") == {"initialized": False, "protected": True}

    record = root / "coaching"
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
    assert call("setup")["protected"]
    if existing == b"/coaching/\r\n":
        assert (root / ".gitignore").read_bytes() == existing
    assert not (root / ".git").exists()
    assert call("status") == {"initialized": False, "protected": True}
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
