"""Review CSV rows against completed activities before writing one week at a time."""

from collections import Counter, defaultdict
from copy import deepcopy
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re

import completed
import matching
import storage
import workspace


def _parse(data, file, source):
    reader = csv.reader(StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    header = workspace.import_header(reader)
    if header is None:
        raise storage.RecordError("invalid_csv", file, 1)
    occurrences = Counter()
    rows = []
    while True:
        line = reader.line_num + 1
        row = {"line": line, "status": "invalid"}
        try:
            cells = next(reader, None)
            if cells is None:
                break
            if not cells:
                continue
            fields = {key: value.strip() for key, value in zip(header, cells, strict=False) if value.strip()}
            row["path"] = storage.week_path(fields.get("date", ""))
            duration = fields.pop("duration", "")
            if len(header) != len(cells) or not re.fullmatch("[0-9]+", duration):
                raise ValueError
            fields["minutes"] = int(duration)
            source_id = fields.pop("source_id", None)
            completed.validate_activity(fields)
        except (csv.Error, ValueError):
            rows.append(row)
            continue
        normalized = json.dumps(fields, sort_keys=True).encode()
        fingerprint = sha256(normalized).hexdigest()
        origin = {"source": source, "fingerprint": fingerprint, "occurrence": 1}
        if source_id:
            origin["source_id"] = source_id
        else:
            occurrences[fingerprint] += 1
            origin["occurrence"] = occurrences[fingerprint]
        row.update(fields=fields, provenance=origin, status="new")
        rows.append(row)
    return rows


def _read_csv(root, file, source):
    data = workspace.managed_path(root, file).read_bytes()
    return data, sha256(json.dumps([file, source]).encode() + data).hexdigest()


def _load(root, file, source):
    if not isinstance(source, str) or not source.strip() or Path(file).parts[:1] != ("imports",):
        raise ValueError
    workspace.ensure_protected(root)
    data, digest = _read_csv(root, file, source)
    return _parse(data, file, source), digest, storage.weeks(root)


def preview(root: Path, *, file: str, source: str) -> dict:
    rows, digest, documents = _load(root, file, source)
    match = matching.MatchReview.build(rows, documents, source)
    return {"rows": match.rows, "review": match.snapshot(digest)}


@storage.write
def apply_import(root: Path, *, file: str, source: str, review: dict, decisions: dict) -> dict:
    with storage.week_cache():
        return _apply(root, file, source, review, decisions)


def _apply(root, file, source, review, decisions):
    if (not isinstance(review, dict) or review.keys() != {"digest", "versions", "lines"}
            or not isinstance(review["digest"], str) or not isinstance(decisions, dict)):
        raise ValueError
    rows, digest, documents = _load(root, file, source)
    if digest != review["digest"]:
        raise storage.RecordError("conflict", file, 1)
    match = matching.MatchReview.build(rows, documents, source)
    match.check(review, decisions)
    # Rows saved since the preview replay without another decision.
    selected = {str(row["line"]): decisions[str(row["line"])] for row in match.rows
                if row["status"] not in {"invalid", "repeated"} and str(row["line"]) in decisions}
    versions = {doc.path: doc.version for doc in documents}
    offered = match.snapshot(digest)
    stale = matching.conflicts(review, offered | {"versions": versions}, selected)

    result = {"saved": {}, "repeated": {}, "unresolved": {}, "failed": {}}
    for target, changed in stale.items():
        result["failed"][Path(target).stem] = {"error": "conflict", "path": changed, "line": 1}
    originals = {doc.path: doc for doc in documents}
    drafts, pending, duplicates, resolved = {}, defaultdict(list), defaultdict(list), {}
    for row in match.rows:
        line = row["line"]
        if row["status"] == "repeated":
            if "same_as" not in row:
                key = row["matches"][0]
                target = match.lines[str(line)]["matches"][key]
                result["repeated"].setdefault(Path(target).stem, []).append(key)
                continue
            if row["same_as"] in resolved:
                target, key = resolved[row["same_as"]]
                duplicates[target].append(key)
                continue
        elif choice := selected.get(str(line)):
            path = review["lines"][str(line)]["matches"].get(choice, row["path"])
            if path in stale:
                continue
            if path not in drafts:
                drafts[path] = deepcopy(originals[path]) if path in originals else storage.load(root, path)
            if choice == "new":
                entry = storage.entry("completed", **row["fields"])
                drafts[path].entries.append(entry)
            else:
                entry = next(item for item in drafts[path].entries if item["id"] == choice)
            entry.setdefault("provenance", []).append(row["provenance"])
            resolved[line] = path, entry["id"]
            if entry["id"] not in pending[path]:
                pending[path].append(entry["id"])
            continue
        result["unresolved"].setdefault(Path(row.get("path", "unknown")).stem, []).append(line)

    def check_matches(weeks):
        # An editor can change a candidate or the CSV without taking the
        # workspace lock. Once a decision is stale it stays so for this batch.
        actual = {doc.path: doc.version for doc in weeks}
        if actual != versions:
            latest = matching.MatchReview.build(rows, weeks, source).snapshot(digest)
            found = matching.conflicts(review | {"versions": versions}, latest | {"versions": actual}, selected)
            stale.update(found | stale)
        if _read_csv(root, file, source)[1] != digest:
            stale.update(dict.fromkeys(drafts, file))
        if path in stale:
            raise storage.RecordError("conflict", stale[path], 1)

    for path, ids in sorted(pending.items()):
        week = Path(path).stem
        try:
            versions[path] = storage.save(root, drafts[path], versions.get(path, "missing"), guard=check_matches)
        except (storage.RecordError, workspace.RecordStateError) as error:
            result["failed"][week] = error.response
            if error.response["error"] == "conflict" and error.response.get("path") == path:
                # The writer rejects a changed destination without showing it to the guard.
                # A week made malformed and then restored mid-batch isn't tracked: it matches the review again.
                edited = offered | {"versions": versions | {path: "changed"}}
                stale.update(matching.conflicts(review | {"versions": versions}, edited, selected) | stale)
        except (workspace.UnsafeWorkspace, OSError):
            result["failed"][week] = {"error": "unsafe_workspace", "path": path}
        else:
            result["saved"][week] = ids
            if path in duplicates:
                result["repeated"].setdefault(week, []).extend(duplicates[path])
    return result
