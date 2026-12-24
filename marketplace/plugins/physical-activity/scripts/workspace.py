"""Manage the local coaching workspace."""

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date
import fcntl
import os
from pathlib import Path
import re
import subprocess


DIRECTORIES = ("coaching", "coaching/weeks", "coaching/reflections", "coaching/imports")
RECORDS = ("profile.md", "goals.md", "preferences.md")
WEEK = re.compile(r"weeks/([0-9]{4})-W([0-9]{2})\.md")
RULE = b"/coaching/"
PENDING = {"prefix": ".physical-activity-pending-", "suffix": ".tmp", "delete": False}
_locked_root = ContextVar("locked_root", default=None)


class UnsafeWorkspace(Exception):
    """The record cannot be safely accessed."""


def managed_path(root: Path, relative: str | Path) -> Path:
    relative = Path(relative)
    if relative.is_absolute() or ".." in relative.parts:
        raise UnsafeWorkspace
    path = root
    for part in ("coaching", *relative.parts):
        path = path / part
        if path.is_symlink():
            raise UnsafeWorkspace
    return path


def _check_tree(directory: Path) -> None:
    for entry in directory.iterdir():
        if entry.is_symlink() or entry.name == ".git":
            raise UnsafeWorkspace
        if entry.is_dir():
            _check_tree(entry)
        elif not entry.is_file() or entry.stat().st_nlink > 1:
            raise UnsafeWorkspace


def _git(root: Path, *args: str):
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, env={**os.environ, "LC_ALL": "C"},
    )


def _check_index(root: Path) -> bool:
    """Return False only for a plain folder. A broken index must block saving."""
    redirects = ("GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR")
    if any(name in os.environ for name in redirects):
        raise UnsafeWorkspace
    tracked = _git(root, "ls-files", "--", "coaching")
    if (
        tracked.returncode == 128
        and tracked.stderr.startswith(b"fatal: not a git repository (or any")
        and not (root / ".git").exists()
    ):
        return False
    if tracked.returncode or tracked.stdout:
        raise UnsafeWorkspace
    return True


def _ignore_rule(ignore: Path, install: bool, can_check_directory: bool) -> bool:
    if ignore.is_symlink():
        raise UnsafeWorkspace
    if ignore.exists() and (not ignore.is_file() or ignore.stat().st_nlink > 1):
        raise UnsafeWorkspace
    contents = ignore.read_bytes() if ignore.exists() else b""
    rules = contents.replace(b"\r\n", b"\n").split(b"\n")
    if RULE not in rules:
        if not install:
            return False
        with ignore.open("ab") as stream:
            if contents and not contents.endswith(b"\n"):
                stream.write(b"\n")
            stream.write(RULE + b"\n")
        return True
    if not can_check_directory:
        # A literal for another name cannot reopen the excluded directory.
        # Without Git or a real directory, keep other exceptions conservative.
        for rule in reversed(rules):
            if rule == RULE:
                return True
            if rule.startswith(b"!"):
                literal = re.fullmatch(rb"!/?([a-zA-Z0-9._-]+)/?", rule)
                if not literal or literal[1].lower() == b"coaching":
                    return False
    return True


def _protected(root: Path, *, install: bool = False) -> bool:
    record = managed_path(root, "")
    if record.is_dir():
        _check_tree(record)
    for name in DIRECTORIES:
        path = root / name
        if path.exists() and not path.is_dir():
            raise UnsafeWorkspace

    in_git = _check_index(root)
    if not _ignore_rule(root / ".gitignore", install, in_git and record.exists()):
        return False
    if not in_git:
        return True

    # For an existing directory the trailing slash could match /coaching/*
    # even when Git would allow an exception for a particular week's file.
    probes = [
        "coaching" if record.exists() else "coaching/",
        "coaching/profile.md", "coaching/weeks/week.md",
        "coaching/reflections/note.md", "coaching/imports/activity.csv",
    ]
    ignored = _git(root, "check-ignore", "--", *probes)
    # Git exits successfully if even one path is ignored.
    return ignored.returncode == 0 and ignored.stdout.decode().splitlines() == probes


def ensure_protected(root: Path) -> None:
    if not _protected(root):
        raise UnsafeWorkspace


@contextmanager
def locked(root: Path):
    """Serialize saves, inventory changes and batches on the workspace directory."""
    owner = (os.getpid(), root.resolve())
    if _locked_root.get() == owner:
        # Batch writes already hold the lock. Recheck protection before each save.
        ensure_protected(root)
        yield managed_path(root, "")
        return
    lock = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ensure_protected(root)
        token = _locked_root.set(owner)
        try:
            yield managed_path(root, "")
        finally:
            _locked_root.reset(token)
    finally:
        os.close(lock)


def week_paths(directory: Path):
    for path in directory.glob("*.md"):
        name = f"weeks/{path.name}"
        match = WEEK.fullmatch(name)
        if not match:
            continue
        try:
            date.fromisocalendar(int(match[1]), int(match[2]), 1)
        except ValueError:
            continue
        if path.is_symlink() or not path.is_file():
            raise UnsafeWorkspace
        yield name


def markdown_paths(base: Path):
    """Select only record filenames for first use, export and deletion."""
    for name in RECORDS:
        if (base / name).is_file():
            yield name
    for path in (base / "reflections").glob("*.md"):
        try:
            day = date.fromisoformat(path.stem)
        except ValueError:
            continue
        if day.isoformat() == path.stem and path.is_file():
            yield f"reflections/{path.name}"
    yield from week_paths(base / "weeks")


def status(root: Path) -> dict:
    protected = _protected(root)
    record = root / "coaching"
    initialized = any((record / name).read_text(encoding="utf-8-sig").strip()
                      for name in markdown_paths(record))
    return {"initialized": initialized, "protected": protected}


def setup(root: Path) -> dict:
    if not _protected(root, install=True):
        raise UnsafeWorkspace
    created = []
    for name in DIRECTORIES:
        directory = root / name
        if not directory.exists():
            directory.mkdir()
            created.append(name)
    return {"protected": True, "created": created}
