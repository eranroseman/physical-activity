"""Keep every agreed revision with its original planned activity."""

from datetime import date
from pathlib import Path

import record


def _path(week: str) -> str:
    path = f"weeks/{week}.md"
    match = record.WEEK.fullmatch(path)
    if not match:
        raise ValueError
    date.fromisocalendar(int(match[1]), int(match[2]), 1)
    return path


def plan(root: Path, *, week: str, activities: list[dict], version: str, confirmed: bool) -> dict:
    if confirmed is not True:
        return {"error": "unconfirmed"}
    if not isinstance(activities, list) or not activities or not isinstance(version, str):
        raise ValueError
    path = _path(week)
    document = record.load(root, path)
    if any(item["kind"] == "planned" for item in document.entries):
        return {"error": "plan_exists", "path": path}
    ids = []
    for fields in activities:
        if not isinstance(fields, dict) or not record.REQUIRED["planned"] <= fields.keys() <= record.PLAN_FIELDS:
            raise ValueError
        if fields["date"] is not None and record.week_path(fields["date"]) != path:
            raise ValueError
        item = record.entry("planned", **fields)
        document.entries.append(item)
        ids.append(item["id"])
    return {"ids": ids, "version": record.save(root, document, version)}


def revise(root: Path, *, id: str, changes: dict, version: str, confirmed: bool) -> dict:
    if confirmed is not True:
        return {"error": "unconfirmed"}
    if not isinstance(version, str):
        raise ValueError
    record.validate("change", changes, "planned")
    for document in record.weeks(root):
        for item in document.entries:
            if item["kind"] == "planned" and item["id"] == id:
                item.setdefault("changes", []).append(changes)
                return {"id": id, "version": record.save(root, document, version)}
    return {"error": "not_found"}


def view(documents: list[record.Document], week: str) -> dict:
    """Resolve the final destination before selecting this week's commitments."""
    path = _path(week)
    versions = {path: "missing"}
    result = {"original": [], "changes": [], "active": [], "outgoing": [], "versions": versions}
    for document in documents:
        source = document.path
        if source == path:
            versions[path] = document.version
        for item in document.entries:
            if item["kind"] != "planned":
                continue
            reference = {"id": item["id"], "path": source}
            current = reference | {key: value for key, value in item.items() if key in record.PLAN_FIELDS}
            if source == path:
                result["original"].append(current.copy())
            destination = source
            for change in item.get("changes", []):
                current.update(change)
                # Opening the day leaves the activity in its most recently agreed week.
                if change.get("date"):
                    destination = record.week_path(change["date"])
            if destination == path:
                result["active"].append(current)
            elif source == path:
                result["outgoing"].append(current)
            else:
                continue
            versions[source] = document.version
            result["changes"].extend(reference | change for change in item.get("changes", []))
    return result


def week(root: Path, *, week: str) -> dict:
    return view(record.weeks(root), week)
