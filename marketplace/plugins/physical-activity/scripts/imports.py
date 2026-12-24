"""Review CSV rows against completed activities before writing one week at a time."""

from collections import Counter, defaultdict
import csv
from datetime import datetime
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re

import logs
import record
import workspace


REQUIRED = {"date", "type", "duration"}
OPTIONAL = {"intensity", "start", "notes", "source_id"}


def _header(reader) -> list[str] | None:
    try:
        header = [name.strip() for name in next(reader, [])]
    except (csv.Error, UnicodeDecodeError):
        return None
    if len(set(header)) != len(header) or not REQUIRED <= set(header) <= REQUIRED | OPTIONAL:
        return None
    return header


def managed_import(path: Path) -> bool:
    """Recognize raw imports even when the source omitted the CSV extension."""
    if path.suffix.lower() == ".csv":
        return True
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return _header(csv.reader(stream, strict=True)) is not None


def _parse(data, file, source):
    reader = csv.reader(StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    header = _header(reader)
    if header is None:
        raise record.RecordError("invalid_csv", file, 1)
    occurrences = Counter()
    rows = []
    while True:
        line = reader.line_num + 1
        row = {"line": line, "status": "invalid", "matches": []}
        try:
            cells = next(reader, None)
            if cells is None:
                break
            if not cells:
                continue
            fields = {key: value.strip() for key, value in zip(header, cells) if value.strip()}
            row["path"] = record.week_path(fields.get("date", ""))
            duration = fields.pop("duration", "")
            if len(header) != len(cells) or not re.fullmatch("[0-9]+", duration):
                raise ValueError
            fields["minutes"] = int(duration)
            source_id = fields.pop("source_id", None)
            logs.validate_activity(fields)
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


def _still_active(start, fields, when):
    if "start" not in fields or fields["minutes"] is None:
        return start.date() == when.date()
    return (start.replace(second=0) == when.replace(second=0)
            or (when - start).total_seconds() < fields["minutes"] * 60)


def _find_overlaps(rows, activities):
    # Compare each outing only with those still in progress. A missing time
    # suggests same-day matches, but cannot establish a midnight crossing.
    outings = [(r["fields"], r) for r in rows if r["status"] in {"new", "conflicting"}]
    if not outings:
        return
    outings.extend((entry, None) for _, entry in activities.values())
    # A saved line can still overlap a pending one after a manual correction.
    for row in rows:
        if row["status"] == "repeated" and row["matches"]:
            outings.append((row["fields"] | {"id": row["matches"][0]}, None))
    by_type = defaultdict(list)
    for fields, row in outings:
        start = datetime.fromisoformat(f'{fields["date"]}T{fields.get("start", "00:00")}')
        by_type[fields["type"].casefold()].append((start, fields, row))
    for group in by_type.values():
        active = []
        for when, fields, row in sorted(group, key=lambda event: event[0]):
            active = [event for event in active if _still_active(event[0], event[1], when)]
            for start, other, peer in active:
                if "start" not in fields and start.date() != when.date():
                    continue
                if row and peer:
                    row.setdefault("overlaps", []).append(peer["line"])
                    peer.setdefault("overlaps", []).append(row["line"])
                elif row:
                    row["matches"].append(other["id"])
                elif peer:
                    peer["matches"].append(fields["id"])
            active.append((when, fields, row))


def _read_csv(root, file, source):
    data = workspace.managed_path(root, file).read_bytes()
    return data, sha256(json.dumps([file, source]).encode() + data).hexdigest()


def _review(root, file, source):
    if not isinstance(source, str) or not source.strip() or Path(file).parts[:1] != ("imports",):
        raise ValueError
    workspace.ensure_protected(root)
    data, digest = _read_csv(root, file, source)
    rows = _parse(data, file, source)
    documents = {doc.path: doc for doc in record.weeks(root)}
    activities, history = {}, {}
    by_id = defaultdict(list)
    for doc in documents.values():
        for entry in doc.entries:
            if entry["kind"] != "completed":
                continue
            key = entry["id"]
            activities[key] = (doc.path, entry)
            for origin in entry.get("provenance", []):
                if origin["source"] == source:
                    history[record.import_key(origin)] = key
                    if "source_id" in origin and key not in by_id[origin["source_id"]]:
                        by_id[origin["source_id"]].append(key)

    versions, first = {}, {}
    variants = defaultdict(set)
    for row in rows:
        origin = row.get("provenance", {})
        if "source_id" in origin:
            variants[origin["source_id"]].add(origin["fingerprint"])
    for row in rows:
        if row["status"] == "invalid":
            continue
        origin = row["provenance"]
        identity = record.import_key(origin)
        source_id = origin.get("source_id")
        if identity in history:
            row.update(status="repeated", matches=[history[identity]])
        elif identity in first:
            row.update(status="repeated", same_as=first[identity])
        elif source_id and (source_id in by_id or len(variants[source_id]) > 1):
            row["status"] = "conflicting"
        first.setdefault(identity, row["line"])

    _find_overlaps(rows, activities)
    for row in rows:
        if row["status"] == "invalid":
            continue
        if "overlaps" in row:
            row["overlaps"].sort()
        if row["status"] in {"new", "conflicting"}:
            candidates = [activities[key][1] for key in row["matches"]]
            candidates.sort(key=lambda e: (e["minutes"] != row["fields"]["minutes"], "start" not in e))
            prior = by_id.get(row["provenance"].get("source_id"), [])
            row["matches"] = list(dict.fromkeys(prior + [entry["id"] for entry in candidates]))
            if row["status"] == "new" and (row["matches"] or row.get("overlaps")):
                row["status"] = "ambiguous"
        # Keep the original target even if a later edit removes the match.
        other_weeks = {
            key: activities[key][0] for key in row["matches"] if activities[key][0] != row["path"]
        }
        if other_weeks:
            versions.setdefault("matches", {})[str(row["line"])] = other_weeks
        for path in {row["path"], *other_weeks.values()}:
            versions[path] = documents[path].version if path in documents else "missing"
    return {"digest": digest, "versions": versions, "rows": rows}, documents, activities


def preview(root: Path, *, file: str, source: str) -> dict:
    result, _, _ = _review(root, file, source)
    return result


def apply_import(root: Path, *, file: str, source: str, digest: str, versions: dict, decisions: dict) -> dict:
    with workspace.locked(root), record.week_cache():
        return _apply(root, file, source, digest, versions, decisions)


def _apply(root, file, source, digest, versions, decisions):
    review, documents, activities = _review(root, file, source)
    snapshot = {path: doc.version for path, doc in documents.items()}
    if digest != review["digest"]:
        raise record.RecordError("conflict", file, 1)
    if not isinstance(versions, dict) or not isinstance(decisions, dict):
        raise ValueError
    result = {"saved": {}, "repeated": {}, "unresolved": {}, "failed": {}}
    matches = versions.get("matches", {})
    if not isinstance(matches, dict):
        raise ValueError
    current = review["versions"]
    stale = {path for path in versions.keys() | current.keys() if versions.get(path) != current.get(path)}
    pending, duplicates, resolved = defaultdict(list), defaultdict(list), {}
    for row in review["rows"]:
        line = row["line"]
        path = row.get("path", "unknown")
        week = Path(path).stem
        choice = decisions.get(str(line))
        if row["status"] == "repeated":
            if "same_as" not in row:
                key = row["matches"][0]
                target = activities[key][0]
                result["repeated"].setdefault(Path(target).stem, []).append(key)
                continue
            if row["same_as"] in resolved:
                target, key = resolved[row["same_as"]]
                duplicates[target].append(key)
                continue
        elif row["status"] != "invalid" and choice is not None:
            # A date correction or changed source ID can involve another week's file.
            previous = matches.get(str(line), {})
            if not isinstance(previous, dict) or not all(record.WEEK.fullmatch(p) for p in previous.values()):
                raise ValueError
            now = current.get("matches", {}).get(str(line), {})
            changed = {path, *previous.values(), *now.values()} & stale
            if changed:
                target = previous.get(choice, path)
                result["failed"][Path(target).stem] = {"error": "conflict", "path": min(changed), "line": 1}
                continue
            if choice == "new":
                entry = record.entry("completed", **row["fields"])
                if path not in documents:
                    documents[path] = record.load(root, path)
                documents[path].entries.append(entry)
            elif choice in row["matches"]:
                path, entry = activities[choice]
            else:
                raise ValueError
            entry.setdefault("provenance", []).append(row["provenance"])
            resolved[line] = path, entry["id"]
            if entry["id"] not in pending[path]:
                pending[path].append(entry["id"])
            continue
        result["unresolved"].setdefault(week, []).append(line)

    conflicts = {}

    def check_matches(weeks):
        # An editor can add or remove a candidate in a different week without
        # taking the workspace lock. Re-run matching once per external change.
        actual = {week.path: week.version for week in weeks}
        if snapshot != actual:
            latest, _, _ = _review(root, file, source)
            for row in latest["rows"]:
                line = row["line"]
                if line not in resolved or row["status"] == "invalid":
                    continue
                relevant = {row["path"]}
                for state in (current, latest["versions"]):
                    relevant.update(state.get("matches", {}).get(str(line), {}).values())
                for other in sorted(relevant):
                    if snapshot.get(other) != actual.get(other):
                        conflicts[resolved[line][0]] = other
                        break
            snapshot.clear()
            snapshot.update(actual)
        if _read_csv(root, file, source)[1] != digest:
            raise record.RecordError("conflict", file, 1)
        if path in conflicts:
            raise record.RecordError("conflict", conflicts[path], 1)

    for path, ids in sorted(pending.items()):
        week = Path(path).stem
        if week in result["failed"]:
            continue
        try:
            snapshot[path] = record.save(root, documents[path], versions.get(path), guard=check_matches)
        except record.RecordError as error:
            result["failed"][week] = error.response
        except (workspace.UnsafeWorkspace, OSError):
            result["failed"][week] = {"error": "unsafe_workspace", "path": path}
        else:
            result["saved"][week] = ids
            if path in duplicates:
                result["repeated"].setdefault(week, []).extend(duplicates[path])
    return result
