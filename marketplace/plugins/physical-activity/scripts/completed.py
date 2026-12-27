"""Log completed activities, including those outside a weekly plan."""

from sqlite3 import Connection

import entries
from fields import ACTIVITY_FIELDS, new_id, validate, week_of
import record


@record.write
def log(db: Connection, *, date: str, type: str, minutes: int | None, **optional) -> dict:
    fields = {"date": date, "type": type, "minutes": minutes, **optional}
    if fields.keys() - ACTIVITY_FIELDS:
        raise ValueError
    for name, value in fields.items():
        validate(name, value)
    key = new_id("a")
    db.execute(
        "INSERT INTO completed (id, date, type, minutes, start, intensity, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (key, date, type, minutes, *(fields.get(name) for name in ("start", "intensity", "notes"))),
    )
    return {"id": key, "week": week_of(date), "version": entries.load(db, key)["version"]}
