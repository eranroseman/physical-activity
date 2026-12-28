"""Keep every agreed revision with its original planned activity."""

import json
import re
from sqlite3 import Connection

import adherence
import completed
import entries
from fields import PLAN_FIELDS, REQUIRED, FieldError, UnknownField, new_id, validate, week_dates, week_of
from history import PlanningHistory
import record


@record.write
def plan(db: Connection, *, week: str, activities: list[dict], versions: dict[str, str], confirmed: bool) -> dict:
    validate("confirmed", confirmed)
    if not confirmed:
        return {"error": "unconfirmed"}
    week_dates(week)
    if not isinstance(activities, list) or not activities:
        raise FieldError("activities")
    for fields in activities:
        if not isinstance(fields, dict):
            raise FieldError("activities")
        if fields.keys() - PLAN_FIELDS:
            raise UnknownField
        missing = REQUIRED["planned"] - fields.keys()
        if missing:
            raise FieldError(min(missing))
        for name, value in fields.items():
            validate(name, value, "planned")
        if fields["date"] is not None and week_of(fields["date"]) != week:
            raise FieldError("date")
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


def _versions(history: PlanningHistory, weeks: set[str]) -> dict[str, str]:
    return {week: history.version(week) for week in sorted(weeks)}


def _planned_weeks(db: Connection, history: PlanningHistory, planned_id: str) -> tuple[str, str]:
    planned = db.execute("SELECT week FROM planned WHERE id = ?", (planned_id,)).fetchone()
    if planned is None:
        raise record.RecordError("not_found")
    return planned[0], history.destination(planned_id)


def _revision_weeks(origin: str, destination: str, changes: dict) -> set[str]:
    weeks = {origin, destination}
    if changes.get("date") is not None:
        weeks.add(week_of(changes["date"]))
    return weeks


def _preview(db: Connection, history: PlanningHistory, *, operation: str, planned_id: str,
             change: dict, weeks: set[str]) -> dict:
    facts = {"record_id": record.record_id_for(db), "planned_id": planned_id,
             "change": change, "versions": _versions(history, weeks)}
    return facts | {"preview_version": record.version(["plan_change", operation, facts])}


def _check_preview(offered: dict, preview_version: str | None) -> None:
    if not isinstance(preview_version, str) or not re.fullmatch("[0-9a-f]{64}", preview_version):
        raise FieldError("preview_version")
    if offered["preview_version"] != preview_version:
        raise record.RecordError("conflict")


def _check_activity_id(field: str, value: str | None) -> None:
    if not isinstance(value, str) or not value.startswith("a-"):
        raise FieldError(field)


def _replacement_preview(db: Connection, history: PlanningHistory, planned_id: str,
                         expected_activity_id: str | None, activity_id: str | None, weeks: set[str]) -> dict:
    _check_activity_id("expected_activity_id", expected_activity_id)
    _check_activity_id("activity_id", activity_id)
    link = history.link(planned_id)
    if not link or link["activity"]["id"] != expected_activity_id or history.current(planned_id)["skipped"]:
        raise record.RecordError("conflict")
    can_replace = "basis" in link if expected_activity_id == activity_id else history.linked_to(activity_id) is None
    if not can_replace:
        raise record.RecordError("conflict")
    current = entries.load(db, expected_activity_id)
    replacement = entries.load(db, activity_id)
    weeks = weeks | {week_of(current["date"]), week_of(replacement["date"])}
    change = {"expected_activity_id": expected_activity_id, "activity_id": activity_id}
    return _preview(db, history, operation="replace", planned_id=planned_id, change=change, weeks=weeks) | {
        "current_activity": current, "replacement_activity": replacement,
    }


@record.read
def preview_plan_change(db: Connection, *, operation: str, planned_id: str, changes: dict | None = None,
                        expected_activity_id: str | None = None, activity_id: str | None = None) -> dict:
    validate("planned_id", planned_id)
    if operation not in ("revise", "replace"):
        raise FieldError("operation")
    history = PlanningHistory(db)
    origin, destination = _planned_weeks(db, history, planned_id)
    current = history.current(planned_id) | {"original_week": origin, "week": destination}
    link = history.link(planned_id)
    if link:
        current["activity_id"] = link["activity"]["id"]
    if operation == "revise":
        if expected_activity_id is not None:
            raise FieldError("expected_activity_id")
        if activity_id is not None:
            raise FieldError("activity_id")
        validate("changes", changes, "planned")
        weeks = _revision_weeks(origin, destination, changes)
        preview = _preview(db, history, operation="revise", planned_id=planned_id, change=changes, weeks=weeks)
    else:
        if changes is not None:
            raise FieldError("changes")
        preview = _replacement_preview(db, history, planned_id, expected_activity_id, activity_id,
                                       {origin, destination})
    return preview | {"current": current}


@record.write
def revise(db: Connection, *, id: str, changes: dict, confirmed: bool,
           versions: dict[str, str] | None = None, preview_version: str | None = None) -> dict:
    validate("confirmed", confirmed)
    if not confirmed:
        return {"error": "unconfirmed"}
    validate("changes", changes, "planned")
    if not isinstance(id, str):
        raise FieldError("id")
    history = PlanningHistory(db)
    origin, destination = _planned_weeks(db, history, id)
    weeks = _revision_weeks(origin, destination, changes)
    if preview_version is None:
        history.check(versions, weeks)
    else:
        if versions is not None:
            raise FieldError("versions")
        preview = _preview(db, history, operation="revise", planned_id=id, change=changes, weeks=weeks)
        _check_preview(preview, preview_version)
    db.execute("INSERT INTO changes (planned_id, fields) VALUES (?, ?)", (id, json.dumps(changes)))
    return {"id": id, "versions": _versions(PlanningHistory(db), weeks)}


@record.read
def week(db: Connection, *, week: str) -> dict:
    return PlanningHistory(db).view(week)


def _pair(db: Connection, history: PlanningHistory, planned_id: str, decision: str,
          activity: dict, basis: str | None) -> None:
    pair = (planned_id, activity["id"])
    if decision == "unlink":
        if activity.get("planned_id") != planned_id:
            raise ValueError
        db.execute("DELETE FROM links WHERE planned_id = ? AND activity_id = ?", pair)
        return

    link = history.link(planned_id)
    if history.current(planned_id)["skipped"] or "basis" in activity:
        raise ValueError
    if link and "approved" in link and (decision != "substitute" or link["activity"]["id"] != activity["id"]):
        raise ValueError
    if decision == "link":
        if basis is not None:
            activity["basis"] = basis
        if not adherence.link_attempt(history, planned_id, activity):
            raise ValueError
        completed.save_attempt(db, activity)
    elif decision == "decline":
        if activity["id"] not in history.declined(planned_id):
            db.execute("INSERT INTO declined (id, planned_id, activity_id) VALUES (?, ?, ?)", (new_id("d"), *pair))
    elif decision == "substitute":
        db.execute("DELETE FROM declined WHERE planned_id = ? AND activity_id = ?", pair)
        approved = adherence.approved_facts(activity)
        if link and "approved" in link:
            db.execute("UPDATE links SET approved = ? WHERE planned_id = ? AND activity_id = ?", (approved, *pair))
        else:
            db.execute("INSERT INTO links (planned_id, activity_id, approved) VALUES (?, ?, ?)", (*pair, approved))
    else:
        raise FieldError("decision")


@record.write
def decide(db: Connection, *, planned_id: str, decision: str, versions: dict[str, str] | None = None,
           activity_id: str | None = None, confirmed: bool = False, basis: str | None = None,
           expected_activity_id: str | None = None, preview_version: str | None = None) -> dict:
    validate("confirmed", confirmed)
    validate("planned_id", planned_id)
    if not isinstance(decision, str):
        raise FieldError("decision")
    if basis is not None:
        if decision != "link":
            raise FieldError("basis")
        validate("basis", basis)
    if decision in {"substitute", "unlink", "unskip"} and not confirmed:
        return {"error": "unconfirmed"}
    history = PlanningHistory(db)
    if expected_activity_id is not None or preview_version is not None:
        if decision != "substitute":
            raise FieldError("decision")
        if versions is not None:
            raise FieldError("versions")
        weeks = set(_planned_weeks(db, history, planned_id))
        preview = _replacement_preview(db, history, planned_id, expected_activity_id, activity_id, weeks)
        _check_preview(preview, preview_version)
        approved = adherence.approved_facts(preview["replacement_activity"])
        db.execute("UPDATE links SET activity_id = ?, basis = NULL, approved = ? WHERE planned_id = ?",
                   (activity_id, approved, planned_id))
        db.execute("DELETE FROM declined WHERE planned_id = ? AND activity_id = ?", (planned_id, activity_id))
        return {"id": planned_id, "versions": _versions(PlanningHistory(db), set(preview["versions"]))}

    weeks = {history.destination(planned_id), entries.load(db, planned_id)["week"]}
    if activity_id is None:
        if decision not in {"skip", "unskip"}:
            raise FieldError("activity_id" if decision in {"link", "substitute", "unlink", "decline"} else "decision")
        history.check(versions, weeks)
        skip = decision == "skip"
        if history.link(planned_id) or history.current(planned_id)["skipped"] == skip:
            raise ValueError
        db.execute("UPDATE planned SET skipped = ? WHERE id = ?", (skip, planned_id))
    else:
        _check_activity_id("activity_id", activity_id)
        activity = entries.load(db, activity_id)
        weeks.add(week_of(activity["date"]))
        history.check(versions, weeks)
        _pair(db, history, planned_id, decision, activity, basis)
    return {"id": planned_id, "versions": _versions(PlanningHistory(db), weeks)}


@record.read
def outcomes(db: Connection, *, week: str) -> dict:
    history = PlanningHistory(db)
    return adherence.outcomes(history, history.view(week))
