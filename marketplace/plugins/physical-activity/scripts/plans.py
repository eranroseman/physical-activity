"""Keep every agreed revision with its original planned activity."""

from pathlib import Path
import re

import adherence
from history import PlanningHistory, validate_week_path
import storage


def _save_proposal(root, document, versions, weeks, activity_path=None) -> str:
    """Check every contributing file against the pre-replacement snapshot."""
    path = document.path
    if not isinstance(versions, dict) or path not in versions:
        raise ValueError
    for key, value in versions.items():
        validate_week_path(key)
        if not isinstance(value, str) or not re.fullmatch("missing|[0-9a-f]{64}", value):
            raise ValueError

    def check_proposal(documents):
        history = PlanningHistory(documents)
        current = {doc.path: doc.version for doc in documents if doc.path == activity_path}
        for week in weeks:
            current.update(history.view(week)["versions"])
        for source in sorted(versions.keys() | current.keys()):
            if current.get(source) != versions.get(source):
                raise storage.RecordError("conflict", source, 1)

    return storage.save(root, document, versions[path], guard=check_proposal)


@storage.write
def plan(root: Path, *, week: str, activities: list[dict], confirmed: bool,
         versions: dict[str, str]) -> dict:
    if confirmed is not True:
        return {"error": "unconfirmed"}
    if not isinstance(activities, list) or not activities:
        raise ValueError
    path = f"weeks/{week}.md"
    validate_week_path(path)
    document = storage.load(root, path)
    if any(item["kind"] == "planned" for item in document.entries):
        return {"error": "plan_exists", "path": path}
    ids = []
    for fields in activities:
        if not isinstance(fields, dict) or not storage.REQUIRED["planned"] <= fields.keys() <= storage.PLAN_FIELDS:
            raise ValueError
        if fields["date"] is not None and storage.week_path(fields["date"]) != path:
            raise ValueError
        item = storage.entry("planned", **fields)
        document.entries.append(item)
        ids.append(item["id"])
    return {"ids": ids, "version": _save_proposal(root, document, versions, {week})}


@storage.write
def revise(root: Path, *, id: str, changes: dict, confirmed: bool,
           versions: dict[str, str]) -> dict:
    if confirmed is not True:
        return {"error": "unconfirmed"}
    storage.validate("change", changes, "planned")
    documents = storage.weeks(root)
    history = PlanningHistory(documents)
    for document in documents:
        for item in document.entries:
            if item["kind"] == "planned" and item["id"] == id:
                weeks = {history.destination(id)}
                if changes.get("date"):
                    weeks.add(Path(storage.week_path(changes["date"])).stem)
                item.setdefault("changes", []).append(changes)
                return {"id": id, "version": _save_proposal(root, document, versions, weeks)}
    return {"error": "not_found"}


def week(root: Path, *, week: str) -> dict:
    return PlanningHistory(storage.weeks(root)).view(week)


def _find(documents, kind, key):
    for document in documents:
        for item in document.entries:
            if item["kind"] == kind and item["id"] == key:
                return document, item
    raise ValueError


@storage.write
def decide(root: Path, *, planned_id: str, decision: str, versions: dict[str, str],
           activity_id: str | None = None, confirmed: bool = False, basis: str | None = None) -> dict:
    if basis is not None and decision != "link":
        raise ValueError
    if decision in {"substitute", "unlink", "unskip"} and confirmed is not True:
        return {"error": "unconfirmed"}
    documents = storage.weeks(root)
    document, planned = _find(documents, "planned", planned_id)
    history = PlanningHistory(documents)
    weeks = {history.destination(planned_id)}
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
    elif decision in {"link", "decline", "substitute"}:
        source, activity = _find(documents, "completed", activity_id)
        activity_path = source.path
        if "planned_id" in activity:
            raise ValueError
        if decision == "link":
            if basis is not None:
                activity["basis"] = basis
            adherence.link_attempt(history, planned_id, activity)
            document = source
        elif decision == "decline":
            declined = planned.setdefault("declined", [])
            if activity_id not in declined:
                declined.append(activity_id)
        else:
            if activity_id in planned.get("declined", []):
                planned["declined"].remove(activity_id)
            planned["activity_id"] = activity_id
            planned["activity_version"] = adherence.activity_version(activity)
    else:
        raise ValueError
    saved = _save_proposal(root, document, versions, weeks, activity_path)
    return {"id": planned_id, "version": saved}


def outcomes(root: Path, *, week: str) -> dict:
    history = PlanningHistory(storage.weeks(root))
    return adherence.outcomes(history, history.view(week))
