"""Show everything saved, and correct or remove one entry by its ID."""

import json
from sqlite3 import Connection

from fields import ACTIVITY_FIELDS, TOPICS, validate, week_dates
import record


PREFIXES = {"a": "completed", "p": "planned", "f": "reflections", "r": "reviews", "i": "sources", "d": "declined"}
ACTIVITY_DATE = "(SELECT date FROM completed WHERE id = activity_id)"
# The date or week that places each entry in time. Sections are also table names.
SPANS = {
    "completed": "date", "planned": "week", "reflections": "date", "reviews": "week",
    "sources": ACTIVITY_DATE, "declined": ACTIVITY_DATE,
}
CORRECTABLE = {
    "completed": ACTIVITY_FIELDS, "reflections": {"date", "text", "activity_id"}, "reviews": {"answers"},
}
CLEARABLE = {"start", "intensity", "notes", "activity_id"}
JSON_COLUMNS = {"answers", "fallback"}
FLAGS = {"added", "skipped", "complete"}


def _dates(span: str) -> tuple[str, str]:
    return week_dates(span) if "W" in span else (span, span)


def _value(name: str, value):
    if name in JSON_COLUMNS:
        return json.loads(value)
    return bool(value) if name in FLAGS else value


def _activity_details(db: Connection) -> tuple[dict, dict]:
    """Map each activity to its link, and to the IDs of the other entries that refer to it."""
    links = {activity: {"planned_id": planned, "basis": basis, "approved": approved}
             for activity, planned, basis, approved
             in db.execute("SELECT activity_id, planned_id, basis, approved FROM links")}
    related = {}
    for section in ("sources", "declined", "reflections"):
        for activity, key in db.execute(f"SELECT activity_id, id FROM {section} ORDER BY rowid"):
            related.setdefault(activity, {}).setdefault(section, []).append(key)
    return links, related


def _entries(db: Connection, section: str, where: str = "1", *values) -> list[tuple[str, dict]]:
    """Return each entry with its date or week, oldest first."""
    cursor = db.execute(f"SELECT {SPANS[section]} AS span, * FROM {section} WHERE {where} ORDER BY span, rowid", values)
    names = [column[0] for column in cursor.description][1:]
    links, related = _activity_details(db) if section == "completed" else ({}, {})
    found = []
    for span, *row in cursor:
        facts = dict(zip(names, row, strict=True))
        facts |= links.get(facts["id"], {})
        entry = {name: _value(name, value) for name, value in facts.items()
                 if value is not None or name == "minutes"}
        if entry.pop("approved", None):
            entry["substitution"] = True
        # Related entries stay out of the version, so a new self-reflection doesn't make it stale.
        found.append((span, entry | related.get(entry["id"], {}) | {"version": record.version(facts)}))
    return found


def _section(key: str) -> str:
    if not isinstance(key, str):
        raise ValueError
    section = PREFIXES.get(key.partition("-")[0])
    if section is None:
        raise record.RecordError("not_found")
    return section


def load(db: Connection, id: str) -> dict:
    """Return the entry as `read` shows it."""
    found = _entries(db, _section(id), "id = ?", id)
    if not found:
        raise record.RecordError("not_found")
    return found[0][1]


def load_topics(db: Connection, section: str) -> dict:
    """Return the answers in one section as `read` shows them."""
    answers = {field: json.loads(value) for field, value in db.execute(
        "SELECT field, value FROM topics WHERE section = ? ORDER BY field", (section,))}
    return {"fields": answers, "version": record.version(answers)}


def _overview(db: Connection) -> dict:
    result = {section: list(load_topics(db, section)["fields"]) for section in TOPICS}
    for section, span in SPANS.items():
        count, first, last = db.execute(f"SELECT count(*), min({span}), max({span}) FROM {section}").fetchone()
        result[section] = {
            "count": count, "first": first and _dates(first)[0], "last": last and _dates(last)[1],
        }
    result["reminders"] = {"count": db.execute("SELECT count(*) FROM reminders").fetchone()[0]}
    return result


@record.read
def read(db: Connection, *, section: str | None = None, start: str | None = None, end: str | None = None) -> dict:
    for day in (start, end):
        if day is not None:
            validate("date", day)
    if section in SPANS:
        return {"entries": [
            entry for span, entry in _entries(db, section)
            if (start is None or _dates(span)[1] >= start) and (end is None or _dates(span)[0] <= end)
        ]}
    if start is not None or end is not None:
        raise ValueError
    if section is None:
        return _overview(db)
    if section not in TOPICS:
        raise ValueError
    return load_topics(db, section)


def check_version(current: str, expected: str) -> None:
    if not isinstance(expected, str):
        raise ValueError
    if current != expected:
        raise record.RecordError("conflict")


@record.write
def correct(db: Connection, *, id: str, version: str, fields: dict) -> dict:
    entry = load(db, id)
    section = _section(id)
    if not isinstance(fields, dict) or not fields or fields.keys() - CORRECTABLE.get(section, set()):
        raise ValueError
    for name, value in fields.items():
        if value is not None or name not in CLEARABLE:
            validate(name, value)
    check_version(entry["version"], version)
    if section == "reviews":
        if not fields["answers"]:
            raise ValueError
        answers = entry["answers"] | fields["answers"]
        # Only the named answers go. A null saved by `review` stays.
        removed = {topic for topic, answer in fields["answers"].items() if answer is None}
        fields = {"answers": json.dumps({k: v for k, v in answers.items() if k not in removed})}
    for name, value in fields.items():
        db.execute(f"UPDATE {section} SET {name} = ? WHERE id = ?", (value, id))
    return {"id": id, "version": load(db, id)["version"]}


@record.write
def remove(db: Connection, *, id: str, version: str, confirmed: bool = False) -> dict:
    if type(confirmed) is not bool:
        raise ValueError
    if not confirmed:
        return {"error": "unconfirmed"}
    check_version(load(db, id)["version"], version)
    # The schema decides what goes with it and which links are cleared.
    db.execute(f"DELETE FROM {_section(id)} WHERE id = ?", (id,))
    return {"removed": id}
