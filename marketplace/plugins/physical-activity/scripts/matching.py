"""Find possible matches for completed activities and interpret CSV rows."""

from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime


def _type_key(activity_type: str) -> str:
    normalized = activity_type.casefold()
    return "dance" if normalized == "dancing" else normalized


def _start(fields: dict) -> datetime:
    return datetime.fromisoformat(f'{fields["date"]}T{fields.get("start", "00:00")}')


def _both_timed_or_same_day(start, fields, when, other):
    return start.date() == when.date() or ("start" in fields and "start" in other)


def _still_active(start, fields, when):
    if "start" not in fields or fields["minutes"] is None:
        return start.date() == when.date()
    return (start.replace(second=0) == when.replace(second=0)
            or (when - start).total_seconds() < fields["minutes"] * 60)


def _rank(entry: dict, fields: dict) -> tuple[bool, bool]:
    return entry["minutes"] != fields["minutes"], "start" not in entry


def possible_matches(fields: dict, activities: Iterable[dict]) -> list[dict]:
    """Return prior outings that could be the same activity."""
    when = _start(fields)
    activity_type = _type_key(fields["type"])
    found = []
    for entry in activities:
        if _type_key(entry["type"]) != activity_type:
            continue
        start = _start(entry)
        if not _both_timed_or_same_day(start, entry, when, fields):
            continue
        if start <= when:
            overlaps = _still_active(start, entry, when)
        else:
            overlaps = _still_active(when, fields, start)
        if overlaps:
            found.append(entry)
    return sorted(found, key=lambda entry: _rank(entry, fields))


def _find_overlaps(rows, activities):
    # Compare each outing only with those still in progress. A missing time
    # suggests same-day matches, but cannot establish a midnight crossing.
    outings = [(r["fields"], r) for r in rows if r["status"] in {"new", "conflicting"}]
    if not outings:
        return
    outings.extend((entry, None) for entry in activities.values())
    # A saved line can still overlap a pending one after a manual correction.
    for row in rows:
        if row["status"] == "repeated" and row["matches"]:
            outings.append((row["fields"] | {"id": row["matches"][0]}, None))
    by_type = defaultdict(list)
    for fields, row in outings:
        by_type[_type_key(fields["type"])].append((_start(fields), fields, row))
    for group in by_type.values():
        active = []
        for when, fields, row in sorted(group, key=lambda event: event[0]):
            active = [event for event in active if _still_active(event[0], event[1], when)]
            for start, other, peer in active:
                if not _both_timed_or_same_day(start, other, when, fields):
                    continue
                if row and peer:
                    row.setdefault("overlaps", []).append(peer["line"])
                    peer.setdefault("overlaps", []).append(row["line"])
                elif row:
                    row["matches"].append(other["id"])
                elif peer:
                    peer["matches"].append(fields["id"])
            active.append((when, fields, row))


def match(rows: list[dict], activities: dict[str, dict], sources) -> list[dict]:
    """Return a fresh offer using saved rows from this source only."""
    rows = [row | {"matches": []} for row in rows]
    valid = [row for row in rows if row["status"] != "invalid"]
    history = {}
    by_id = defaultdict(list)
    for key, source_id, fingerprint, occurrence in sources:
        history[source_id, fingerprint, occurrence] = key
        if source_id and key not in by_id[source_id]:
            by_id[source_id].append(key)

    first = {}
    variants = defaultdict(set)
    for row in valid:
        origin = row["provenance"]
        if "source_id" in origin:
            variants[origin["source_id"]].add(origin["fingerprint"])
    for row in valid:
        origin = row["provenance"]
        source_id = origin.get("source_id")
        identity = source_id, origin["fingerprint"], origin["occurrence"]
        if identity in history:
            row.update(status="repeated", matches=[history[identity]])
        elif identity in first:
            row.update(status="repeated", same_as=first[identity])
        elif source_id and (source_id in by_id or len(variants[source_id]) > 1):
            row["status"] = "conflicting"
        first.setdefault(identity, row["line"])

    _find_overlaps(rows, activities)
    for row in valid:
        if "overlaps" in row:
            row["overlaps"].sort()
        if row["status"] in {"new", "conflicting"}:
            candidates = [activities[key] for key in row["matches"]]
            candidates.sort(key=lambda entry: _rank(entry, row["fields"]))
            prior = by_id.get(row["provenance"].get("source_id"), [])
            row["matches"] = list(dict.fromkeys(prior + [entry["id"] for entry in candidates]))
            if row["status"] == "new" and (row["matches"] or row.get("overlaps")):
                row["status"] = "ambiguous"
    return rows
