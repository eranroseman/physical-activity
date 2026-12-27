"""Log completed activities, including those outside a weekly plan."""

from sqlite3 import Connection

import adherence
import entries
from fields import ACTIVITY_FIELDS, new_id, validate, week_of
from history import PlanningHistory
import record


def save_attempt(db: Connection, activity: dict) -> None:
    db.execute("INSERT INTO links (planned_id, activity_id, basis) VALUES (?, ?, ?)",
               (activity["planned_id"], activity["id"], activity["basis"]))


@record.write
def log(db: Connection, *, date: str, type: str, minutes: int | None, **optional) -> dict:
    fields = {"date": date, "type": type, "minutes": minutes, **optional}
    if fields.keys() - ACTIVITY_FIELDS - {"planned_id", "basis"}:
        raise ValueError
    if "basis" in fields and "planned_id" not in fields:
        raise ValueError
    for name, value in fields.items():
        validate(name, value)
    key = new_id("a")
    db.execute(
        "INSERT INTO completed (id, date, type, minutes, start, intensity, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (key, date, type, minutes, *(fields.get(name) for name in ("start", "intensity", "notes"))),
    )
    receipt = {"id": key, "week": week_of(date)}
    if "planned_id" in fields:
        activity = fields | {"id": key}
        if adherence.link_attempt(PlanningHistory(db), fields["planned_id"], activity):
            save_attempt(db, activity)
        else:
            receipt["needs_decision"] = fields["planned_id"]
    return receipt | {"version": entries.load(db, key)["version"]}
