"""Export the local coaching record and delete only a confirmed inventory."""

from contextlib import contextmanager
import fcntl
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

import imports
import progress
import record
import workspace


@contextmanager
def _protected(root: Path):
    # Share record.save's lock so a save cannot land partway through a snapshot.
    lock = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        workspace.ensure_protected(root)
        yield workspace.managed_path(root, "")
    finally:
        os.close(lock)


def _weeks(documents):
    weeks = {Path(doc.path).stem for doc in documents}
    for doc in documents:
        for entry in doc.entries:
            # A corrected completion or an incoming move can have no file of its own.
            # Opening the day again keeps the last agreed destination.
            day = entry.get("date")
            for change in entry.get("changes", []):
                day = change.get("date") or day
            if day:
                weeks.add(Path(record.week_path(day)).stem)
    return sorted(weeks)


def export(root: Path) -> dict:
    with _protected(root) as base:
        documents = record.weeks(root)
        originals = {doc.path: doc.original for doc in documents}
        directory = workspace.managed_path(root, "exports")
        directory.mkdir(exist_ok=True)
        path = f"exports/coaching-{uuid4().hex}.zip"
        stream = NamedTemporaryFile(dir=directory, delete=False)
        temporary = Path(stream.name)
        try:
            with stream, ZipFile(stream, "w", ZIP_DEFLATED) as archive:
                for name in sorted(workspace.markdown_paths(base)):
                    raw = originals[name] if name in originals else workspace.managed_path(root, name).read_bytes()
                    archive.writestr(name, raw)
                for week in _weeks(documents):
                    view = progress.weekly_view(documents, week)
                    archive.writestr(f"derived/{week}.json", json.dumps(view, indent=2, ensure_ascii=False))
                files = archive.namelist()
            os.replace(temporary, workspace.managed_path(root, path))
        finally:
            temporary.unlink(missing_ok=True)
        return {"path": path, "files": files}


def _inventory(root, base):
    paths = list(workspace.markdown_paths(base))
    for path in (base / "imports").rglob("*"):
        name = str(path.relative_to(base))
        target = workspace.managed_path(root, name)
        if target.is_file() and imports.managed_import(target):
            paths.append(name)
    for path in (base / "exports").glob("coaching-*.zip"):
        if re.fullmatch(r"coaching-[0-9a-f]{32}\.zip", path.name) and path.is_file():
            paths.append(f"exports/{path.name}")
    digests = {name: sha256(workspace.managed_path(root, name).read_bytes()).hexdigest()
               for name in sorted(paths)}
    version = sha256(json.dumps(digests).encode()).hexdigest()
    return digests, version


def deletion_preview(root: Path) -> dict:
    with _protected(root) as base:
        digests, version = _inventory(root, base)
        return {"paths": list(digests), "version": version}


def delete_record(root: Path, *, version: str, confirmed: bool) -> dict:
    if confirmed is not True:
        return {"error": "unconfirmed"}
    with _protected(root) as base:
        digests, current = _inventory(root, base)
        if version != current:
            return {"error": "conflict"}
        deleted = []
        for name, digest in digests.items():
            try:
                target = workspace.managed_path(root, name)
                if sha256(target.read_bytes()).hexdigest() != digest:
                    raise OSError
                target.unlink()
            except (workspace.UnsafeWorkspace, OSError, KeyboardInterrupt):
                return {"error": "interrupted", "path": name, "deleted": deleted,
                        "remaining": list(digests)[len(deleted):]}
            deleted.append(name)
        return {"deleted": deleted, "remaining": []}
