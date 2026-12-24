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


def _save_proposal(root, document, version, versions, weeks, activity_path=None):
    """Check every contributing file while the writer holds the record lock."""
    path = document.path
    if versions is None:
        versions = {**{source: "missing" for source in weeks}, path: version}
    if not isinstance(versions, dict) or path not in versions:
        raise ValueError
    if any(not record.WEEK.fullmatch(key) or not isinstance(value, str) for key, value in versions.items()):
        raise ValueError
    if version is not None and version != versions[path]:
        raise ValueError

    def check_proposal(documents):
        current = {doc.path: doc.version for doc in documents if doc.path == activity_path}
        for source in weeks:
            current.update(view(documents, Path(source).stem)["versions"])
        for source in sorted(versions.keys() | current.keys()):
            if current.get(source) != versions.get(source):
                raise record.RecordError("conflict", source, 1)

    return record.save(root, document, versions[path], guard=check_proposal)


@record.write
def plan(root: Path, *, week: str, activities: list[dict], confirmed: bool,
         versions: dict | None = None, version: str | None = None) -> dict:
    if confirmed is not True:
        return {"error": "unconfirmed"}
    if not isinstance(activities, list) or not activities:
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
    return {"ids": ids, "version": _save_proposal(root, document, version, versions, {path})}


def _destination(source, item):
    # Opening the day leaves the activity in its most recently agreed week.
    for change in reversed(item.get("changes", [])):
        if change.get("date"):
            return record.week_path(change["date"])
    return source


@record.write
def revise(root: Path, *, id: str, changes: dict, confirmed: bool,
           versions: dict | None = None, version: str | None = None) -> dict:
    if confirmed is not True:
        return {"error": "unconfirmed"}
    record.validate("change", changes, "planned")
    for document in record.weeks(root):
        for item in document.entries:
            if item["kind"] == "planned" and item["id"] == id:
                weeks = {_destination(document.path, item)}
                item.setdefault("changes", []).append(changes)
                weeks.add(_destination(document.path, item))
                return {"id": id, "version": _save_proposal(root, document, version, versions, weeks)}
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
            for change in item.get("changes", []):
                current.update(change)
            if _destination(source, item) == path:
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


def _find(documents, kind, key):
    for document in documents:
        for item in document.entries:
            if item["kind"] == kind and item["id"] == key:
                return document, item
    raise ValueError


def current_plan(documents, planned_id):
    _, original = _find(documents, "planned", planned_id)
    current = original.copy()
    for change in original.get("changes", []):
        current.update(change)
    return current


def link_attempt(documents, planned_id, activity) -> bool:
    """A different activity requires a confirmed substitution."""
    current = current_plan(documents, planned_id)
    if current.get("skipped") or "activity_id" in current:
        return False
    if attempt_outcome(current, activity) is None or activity["id"] in current.get("declined", []):
        raise ValueError
    activity.update(planned_id=planned_id, basis=activity.get("basis", "attempt"))
    return True


@record.write
def decide(root: Path, *, planned_id: str, decision: str, version: str | None = None,
           versions: dict | None = None,
           activity_id: str | None = None, confirmed: bool = False, basis: str | None = None) -> dict:
    if basis is not None and decision != "link":
        raise ValueError
    if decision in {"substitute", "unlink", "unskip"} and confirmed is not True:
        return {"error": "unconfirmed"}
    documents = record.weeks(root)
    document, planned = _find(documents, "planned", planned_id)
    weeks = {_destination(document.path, planned)}
    activity_path = None
    if decision == "unskip" and activity_id is None and planned.get("skipped"):
        del planned["skipped"]
    elif decision == "unlink" and activity_id and planned.get("activity_id") == activity_id:
        activity_path = _find(documents, "completed", activity_id)[0].path
        del planned["activity_id"]
        planned.pop("activity_version", None)
    elif planned.get("skipped") or ("activity_id" in planned and
                                   (decision != "substitute" or planned["activity_id"] != activity_id)):
        raise ValueError
    elif decision == "skip" and activity_id is None:
        planned["skipped"] = True
    elif decision == "unlink":
        document, activity = _find(documents, "completed", activity_id)
        if activity.get("planned_id") != planned_id:
            raise ValueError
        del activity["planned_id"]
        activity.pop("basis", None)
        activity_path = document.path
        # Removing an attempt only needs the exact pair in its completed entry.
        if versions is None:
            weeks.clear()
    elif decision in {"link", "decline", "substitute"}:
        source, activity = _find(documents, "completed", activity_id)
        activity_path = source.path
        if "planned_id" in activity:
            raise ValueError
        if decision == "link":
            if basis is not None:
                activity["basis"] = basis
            link_attempt(documents, planned_id, activity)
            document = source
        elif decision == "decline":
            declined = planned.setdefault("declined", [])
            if activity_id not in declined:
                declined.append(activity_id)
        else:
            if activity_id in planned.get("declined", []):
                planned["declined"].remove(activity_id)
            planned["activity_id"] = activity_id
            planned["activity_version"] = record.activity_version(activity)
    else:
        raise ValueError
    saved = _save_proposal(root, document, version, versions, weeks, activity_path)
    return {"id": planned_id, "version": saved}


def attempt_outcome(plan, activity) -> str | None:
    """None marks an incompatible link. An untimed attempt is still an attempt."""
    kind = activity["type"].casefold()
    ordinary = kind == plan["type"].casefold()
    fallback = plan.get("fallback")
    alternative = fallback and kind == fallback["type"].casefold()
    if not ordinary and not alternative:
        return None
    if activity["minutes"] is None:
        return "unknown"
    if alternative and activity.get("basis") == fallback["condition"]:
        required = fallback["minutes"]
    elif ordinary:
        if "intensity" in activity and activity["intensity"].casefold() != plan["intensity"].casefold():
            return "partial"
        required = plan["minutes"]
    else:
        return "partial"
    return "fulfilled" if activity["minutes"] >= required else "partial"


def derive_outcomes(documents: list[record.Document], plan: dict) -> dict:
    entries = {item["id"]: item for doc in documents for item in doc.entries}
    attempts = {item["planned_id"]: item for item in entries.values() if "planned_id" in item}
    counts = {"fulfilled": 0, "partial": 0, "skipped": 0, "unknown": 0}
    by_id, links, incompatible, declined = {}, {}, {}, []
    for current in plan["active"]:
        key = current["id"]
        original = entries[key]
        for activity in original.get("declined", []):
            declined.append({"planned_id": key, "activity_id": activity})
        if "activity_id" in original:
            activity = entries[original["activity_id"]]
            if record.substitution_changed(original, activity):
                incompatible[key] = activity["id"]
                status = "unknown"
            else:
                links[key] = activity["id"]
                status = "fulfilled"
        elif key in attempts:
            status = attempt_outcome(current, attempts[key])
            if status is None:
                incompatible[key] = attempts[key]["id"]
                status = "unknown"
            else:
                links[key] = attempts[key]["id"]
        else:
            status = "skipped" if original.get("skipped") else "unknown"
        counts[status] += 1
        by_id[key] = status
    moved = {change["id"] for change in plan["changes"] if "date" in change or "schedule" in change}
    rescheduled = [item["id"] for item in plan["original"] if item["id"] in moved]
    return {"by_id": by_id, "counts": counts, "links": links, "incompatible": incompatible,
            "declined": declined, "rescheduled": rescheduled}


def outcomes(root: Path, *, week: str) -> dict:
    documents = record.weeks(root)
    return derive_outcomes(documents, view(documents, week))
