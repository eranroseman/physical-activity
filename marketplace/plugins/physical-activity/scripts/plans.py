"""Keep every agreed revision with its original planned activity."""

import json
from pathlib import Path
from sqlite3 import Connection

import adherence
from fields import PLAN_FIELDS, REQUIRED, new_id, validate, week_dates, week_of
from history import PlanningHistory
import record


@record.write
def plan(db: Connection, *, week: str, activities: list[dict], versions: dict[str, str], confirmed: bool) -> dict:
    if confirmed is not True:
        return {"error": "unconfirmed"}
    week_dates(week)
    if not isinstance(activities, list) or not activities:
        raise ValueError
    for fields in activities:
        if not isinstance(fields, dict) or not REQUIRED["planned"] <= fields.keys() <= PLAN_FIELDS:
            raise ValueError
        for name, value in fields.items():
            validate(name, value, "planned")
        if fields["date"] is not None and week_of(fields["date"]) != week:
            raise ValueError
    PlanningHistory(db).check(versions, {week})
    added = db.execute("SELECT EXISTS (SELECT 1 FROM planned WHERE week = ?)", (week,)).fetchone()[0]
    ids = []
    for fields in activities:
        ids.append(new_id("p"))
        fallback = json.dumps(fields["fallback"]) if "fallback" in fields else None
        db.execute(
            "INSERT INTO planned (id, week, added, date, type, intensity, minutes, schedule, fallback)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (ids[-1], week, added, *(fields[name] for name in ("date", "type", "intensity", "minutes", "schedule")),
             fallback),
        )
    return {"ids": ids, "versions": {week: PlanningHistory(db).version(week)}}


@record.write
def revise(db: Connection, *, id: str, changes: dict, versions: dict[str, str], confirmed: bool) -> dict:
    if confirmed is not True:
        return {"error": "unconfirmed"}
    validate("change", changes, "planned")
    if not isinstance(id, str):
        raise ValueError
    planned = db.execute("SELECT week FROM planned WHERE id = ?", (id,)).fetchone()
    if planned is None:
        return {"error": "not_found"}
    history = PlanningHistory(db)
    weeks = {planned[0], history.destination(id)}
    if changes.get("date"):
        weeks.add(week_of(changes["date"]))
    history.check(versions, weeks)
    db.execute("INSERT INTO changes (planned_id, fields) VALUES (?, ?)", (id, json.dumps(changes)))
    saved = PlanningHistory(db)
    return {"id": id, "versions": {week: saved.version(week) for week in sorted(weeks)}}


@record.read
def week(db: Connection, *, week: str) -> dict:
    return PlanningHistory(db).view(week)


# Task 4 ports the rest. Until then it is unregistered and still written for weekly files.


def _find(documents, kind, key):
    for document in documents:
        for item in document.entries:
            if item["kind"] == kind and item["id"] == key:
                return document, item
    raise ValueError


def decide(root: Path, *, planned_id: str, decision: str, versions: dict[str, str],
           activity_id: str | None = None, confirmed: bool = False, basis: str | None = None) -> dict:
    if basis is not None and decision != "link":
        raise ValueError
    if decision in {"substitute", "unlink", "unskip"} and confirmed is not True:
        return {"error": "unconfirmed"}
    import storage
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
    history.check(versions, weeks | {activity_path} - {None})
    saved = storage.save(root, document, versions)
    return {"id": planned_id, "version": saved}


def outcomes(root: Path, *, week: str) -> dict:
    import storage
    history = PlanningHistory(storage.weeks(root))
    return adherence.outcomes(history, history.view(week))
