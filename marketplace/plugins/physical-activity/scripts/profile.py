"""Save onboarding answers, self-reflections and weekly reviews."""

import json
from sqlite3 import Connection

import entries
from fields import TOPICS, FieldError, UnknownField, new_id, validate, week_dates
import record


@record.write
def update(db: Connection, *, section: str, version: str, fields: dict | None = None,
           clear: list[str] | None = None, confirmed: bool = False) -> dict:
    fields = {} if fields is None else fields
    clear = [] if clear is None else clear
    if not isinstance(section, str) or section not in TOPICS:
        raise FieldError("section")
    if not isinstance(fields, dict):
        raise FieldError("fields")
    if not isinstance(clear, list) or not all(isinstance(name, str) for name in clear):
        raise FieldError("clear")
    if type(confirmed) is not bool:
        raise FieldError("confirmed")
    changed = fields.keys() | set(clear)
    if changed - TOPICS[section]:
        raise UnknownField
    if not changed or fields.keys() & set(clear):
        raise ValueError
    for name, value in fields.items():
        validate(name, value)
    if section == "goals" and not confirmed:
        return {"error": "unconfirmed"}
    current = entries.load_topics(db, section)
    entries.check_version(current["version"], version)
    if "daily_reminders" in changed and not (
        fields.get("daily_reminders") and current["fields"].get("daily_reminders")
    ):
        _cancel_daily_reminders(db)
    db.executemany("DELETE FROM topics WHERE section = ? AND field = ?", [(section, name) for name in changed])
    db.executemany("INSERT INTO topics (section, field, value) VALUES (?, ?, ?)",
                   [(section, name, json.dumps(value)) for name, value in fields.items()])
    return {"section": section, "version": entries.load_topics(db, section)["version"], "fields": fields}


def _cancel_daily_reminders(db: Connection) -> None:
    """Drop postponements and reservations. A delivered reminder stays, so it isn't sent again."""
    db.execute("DELETE FROM reminders WHERE id LIKE 'daily/%' AND (until IS NOT NULL OR NOT delivered)")
    db.execute("UPDATE reminders SET reserved_until = NULL WHERE id LIKE 'daily/%'")


@record.write
def reflect(db: Connection, *, date: str, text: str, activity_id: str | None = None) -> dict:
    fields = {"date": date, "text": text}
    if activity_id is not None:
        fields["activity_id"] = activity_id
    for name, value in fields.items():
        validate(name, value)
    key = new_id("f")
    db.execute("INSERT INTO reflections (id, date, text, activity_id) VALUES (?, ?, ?, ?)",
               (key, date, text, activity_id))
    return {"id": key, "version": entries.load(db, key)["version"], "fields": fields}


@record.write
def review(db: Connection, *, week: str, answers: dict, complete: bool, version: str) -> dict:
    week_dates(week)
    validate("answers", answers)
    validate("complete", complete)
    found = db.execute("SELECT id FROM reviews WHERE week = ?", (week,)).fetchone()
    saved = entries.load(db, found[0]) if found else {"id": new_id("r"), "answers": {}, "version": "new"}
    entries.check_version(saved["version"], version)
    db.execute("REPLACE INTO reviews (id, week, answers, complete) VALUES (?, ?, ?, ?)",
               (saved["id"], week, json.dumps(saved["answers"] | answers), complete))
    return {"id": saved["id"], "version": entries.load(db, saved["id"])["version"]}
