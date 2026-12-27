"""Log completed activities, including those outside a weekly plan."""

from sqlite3 import Connection

import adherence
import entries
from fields import ACTIVITY_FIELDS, FieldError, UnknownField, validate, week_of
from history import PlanningHistory
import matching
import record


def save_attempt(db: Connection, activity: dict) -> None:
    db.execute("INSERT INTO links (planned_id, activity_id, basis) VALUES (?, ?, ?)",
               (activity["planned_id"], activity["id"], activity["basis"]))


@record.write
def log(db: Connection, *, date: str, type: str, minutes: int | None, **optional) -> dict:
    fields = {"date": date, "type": type, "minutes": minutes, **optional}
    if fields.keys() - ACTIVITY_FIELDS - {"planned_id", "basis"}:
        raise UnknownField
    if "basis" in fields and "planned_id" not in fields:
        raise FieldError("basis")
    for name, value in fields.items():
        validate(name, value)

    # Crossing dates takes more than all the intervening full days. Read the
    # text for those candidates only, then check the exact overlap below.
    rows = db.execute("""
        SELECT id, date, type, minutes, start FROM completed
        WHERE date = :day OR (
            start IS NOT NULL AND :start IS NOT NULL
            AND CASE WHEN date < :day THEN minutes ELSE :minutes END
                > (abs(julianday(date) - julianday(:day)) - 1) * 1440
        )
        ORDER BY date, start, rowid
        """, {"day": date, "minutes": minutes, "start": fields.get("start")})
    candidates = (
        {"id": key, "date": day, "type": kind, "minutes": duration}
        | ({"start": start} if start is not None else {})
        for key, day, kind, duration, start in rows
    )
    possible = matching.possible_matches(fields, candidates)
    key = entries.add_activity(db, fields)
    receipt = {"id": key, "week": week_of(date)}
    if possible:
        receipt["possible_matches"] = possible
    if "planned_id" in fields:
        activity = fields | {"id": key}
        if adherence.link_attempt(PlanningHistory(db), fields["planned_id"], activity):
            save_attempt(db, activity)
        else:
            receipt["needs_decision"] = fields["planned_id"]
    return receipt | {"version": entries.load(db, key)["version"]}
