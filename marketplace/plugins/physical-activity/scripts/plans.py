"""Keep every agreed revision with its original planned activity."""

import json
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


@record.write
def revise(db: Connection, *, id: str, changes: dict, versions: dict[str, str], confirmed: bool) -> dict:
    validate("confirmed", confirmed)
    if not confirmed:
        return {"error": "unconfirmed"}
    validate("changes", changes, "planned")
    if not isinstance(id, str):
        raise FieldError("id")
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
def decide(db: Connection, *, planned_id: str, decision: str, versions: dict[str, str],
           activity_id: str | None = None, confirmed: bool = False, basis: str | None = None) -> dict:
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
        if not isinstance(activity_id, str) or not activity_id.startswith("a-"):
            raise FieldError("activity_id")
        activity = entries.load(db, activity_id)
        weeks.add(week_of(activity["date"]))
        history.check(versions, weeks)
        _pair(db, history, planned_id, decision, activity, basis)
    saved = PlanningHistory(db)
    return {"id": planned_id, "versions": {week: saved.version(week) for week in sorted(weeks)}}


@record.read
def outcomes(db: Connection, *, week: str) -> dict:
    history = PlanningHistory(db)
    return adherence.outcomes(history, history.view(week))
