"""Interpret CSV rows against one in-memory snapshot of the record."""

from collections import defaultdict
from datetime import datetime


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
    outings.extend((entry, None) for entry in activities.values())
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
            candidates.sort(key=lambda e: (e["minutes"] != row["fields"]["minutes"], "start" not in e))
            prior = by_id.get(row["provenance"].get("source_id"), [])
            row["matches"] = list(dict.fromkeys(prior + [entry["id"] for entry in candidates]))
            if row["status"] == "new" and (row["matches"] or row.get("overlaps")):
                row["status"] = "ambiguous"
    return rows
