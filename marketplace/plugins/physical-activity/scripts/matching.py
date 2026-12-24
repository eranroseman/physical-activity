"""Interpret CSV rows against one in-memory snapshot of the weekly files."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
import re

import storage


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


@dataclass
class MatchReview:
    """The rows to show and the files each decision depends on."""
    rows: list[dict]
    # Destination and candidate files for each valid line, keyed as in JSON.
    lines: dict[str, dict]
    versions: dict[str, str]

    @classmethod
    def build(cls, rows: list[dict], documents: list[storage.Document], source: str) -> "MatchReview":
        rows = [row | {"matches": []} for row in rows]
        valid = [row for row in rows if row["status"] != "invalid"]
        activities, history = {}, {}
        by_id = defaultdict(list)
        for doc in documents:
            for entry in doc.entries:
                if entry["kind"] != "completed":
                    continue
                key = entry["id"]
                activities[key] = (doc.path, entry)
                for origin in entry.get("provenance", []):
                    if origin["source"] == source:
                        history[storage.import_key(origin)] = key
                        if "source_id" in origin and key not in by_id[origin["source_id"]]:
                            by_id[origin["source_id"]].append(key)

        first = {}
        variants = defaultdict(set)
        for row in valid:
            origin = row["provenance"]
            if "source_id" in origin:
                variants[origin["source_id"]].add(origin["fingerprint"])
        for row in valid:
            origin = row["provenance"]
            identity = storage.import_key(origin)
            source_id = origin.get("source_id")
            if identity in history:
                row.update(status="repeated", matches=[history[identity]])
            elif identity in first:
                row.update(status="repeated", same_as=first[identity])
            elif source_id and (source_id in by_id or len(variants[source_id]) > 1):
                row["status"] = "conflicting"
            first.setdefault(identity, row["line"])

        _find_overlaps(rows, activities)
        lines = {}
        for row in valid:
            if "overlaps" in row:
                row["overlaps"].sort()
            if row["status"] in {"new", "conflicting"}:
                candidates = [activities[key][1] for key in row["matches"]]
                candidates.sort(key=lambda e: (e["minutes"] != row["fields"]["minutes"], "start" not in e))
                prior = by_id.get(row["provenance"].get("source_id"), [])
                row["matches"] = list(dict.fromkeys(prior + [entry["id"] for entry in candidates]))
                if row["status"] == "new" and (row["matches"] or row.get("overlaps")):
                    row["status"] = "ambiguous"
            lines[str(row["line"])] = {
                "path": row["path"], "matches": {key: activities[key][0] for key in row["matches"]},
            }
        return cls(rows, lines, {doc.path: doc.version for doc in documents})

    def snapshot(self, digest: str) -> dict:
        """Return what a later import must still find unchanged."""
        versions = {path: self.versions.get(path, "missing") for path in sorted(_paths(self.lines.values()))}
        return {"digest": digest, "versions": versions, "lines": self.lines}

    def check(self, review: dict, decisions: dict) -> None:
        """Reject a review or choice that a preview of these CSV rows never offered."""
        lines, versions = review["lines"], review["versions"]
        if not isinstance(lines, dict) or not isinstance(versions, dict) or lines.keys() != self.lines.keys():
            raise ValueError
        for number, line in lines.items():
            if (not isinstance(line, dict) or line.keys() != {"path", "matches"}
                    or line["path"] != self.lines[number]["path"] or not isinstance(line["matches"], dict)
                    or not all(storage.WEEK.fullmatch(path) for path in line["matches"].values())):
                raise ValueError
        if versions.keys() != _paths(lines.values()) or not all(
            re.fullmatch("missing|[0-9a-f]{64}", version) for version in versions.values()
        ):
            raise ValueError
        for number, line in lines.items():
            # Candidates can only differ from the preview if one of their files does.
            now = self.lines[number]
            if line["matches"] != now["matches"] and not _changed(line, now, versions, self.versions):
                raise ValueError
        numbers = {str(row["line"]) for row in self.rows}
        for number, choice in decisions.items():
            if number not in numbers or choice != "new" and choice not in lines.get(number, {}).get("matches", {}):
                raise ValueError


def _paths(lines):
    return {path for line in lines for path in (line["path"], *line["matches"].values())}


def _changed(before, now, previous, current):
    return {path for path in _paths([before, now])
            if previous.get(path, "missing") != current.get(path, "missing")}


def conflicts(previous: dict, current: dict, decisions: dict[str, str]) -> dict[str, str]:
    """Map each selected destination to the first changed file it depended on."""
    found = defaultdict(set)
    for number, choice in decisions.items():
        before = previous["lines"][number]
        changed = _changed(before, current["lines"][number], previous["versions"], current["versions"])
        if changed:
            found[before["matches"].get(choice, before["path"])] |= changed
    return {target: min(paths) for target, paths in found.items()}
