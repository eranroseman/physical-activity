"""Show everything saved, and correct or remove one entry by its ID."""

import json
from sqlite3 import Connection

import adherence
from fields import ACTIVITY_FIELDS, TOPICS, FieldError, UnknownField, calendar_day, new_id, validate, week_dates
from history import PlanningHistory, last_week, load_changes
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


def _links(db: Connection, own: str, other: str) -> dict:
    """Map each linked entry to its link, from either side."""
    return {key: {other: linked, "basis": basis, "approved": approved}
            for key, linked, basis, approved in db.execute(f"SELECT {own}, {other}, basis, approved FROM links")}


def _related(db: Connection, parent: str, *sections: str) -> dict:
    """Map each activity to the IDs of the unlinked entries that refer to it."""
    related = {}
    for section in sections:
        for activity, key in db.execute(f"SELECT {parent}, id FROM {section} ORDER BY rowid"):
            related.setdefault(activity, {}).setdefault(section, []).append(key)
    return related


def _entries(db: Connection, section: str, where: str = "1", *values) -> list[tuple[set[str], dict]]:
    """Return each entry with the dates or weeks it belongs to, in order of its original one."""
    cursor = db.execute(f"SELECT {SPANS[section]} AS span, * FROM {section} WHERE {where} ORDER BY span, rowid", values)
    names = [column[0] for column in cursor.description][1:]
    links, related, changes = {}, {}, {}
    if section == "completed":
        links = _links(db, "activity_id", "planned_id")
        related = _related(db, "activity_id", "sources", "declined", "reflections")
    elif section == "planned":
        related = _related(db, "planned_id", "declined")
        links, changes = _links(db, "planned_id", "activity_id"), load_changes(db)
    found = []
    for span, *row in cursor:
        facts = dict(zip(names, row, strict=True))
        facts |= links.get(facts["id"], {})
        spans = {span}
        if section == "planned":
            facts["changes"] = changes.get(facts["id"], [])
            spans.add(last_week(span, facts["changes"]))
        entry = {name: _value(name, value) for name, value in facts.items()
                 if value is not None or name == "minutes"}
        if entry.pop("approved", None):
            entry["substitution"] = True
        references = related.get(entry["id"], {})
        if section == "completed":
            entry.update(references)
        # Removal deletes sources and declined pairs but keeps reflections.
        facts.update({name: ids for name, ids in references.items() if name != "reflections"})
        found.append((spans, entry | {"version": record.version(facts)}))
    return found


def _section(key: str) -> str:
    if not isinstance(key, str):
        raise FieldError("id")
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


def load_reminders(db: Connection) -> list[dict]:
    rows = db.execute("SELECT id, planned_id, delivered, until, reserved_until FROM reminders ORDER BY id")
    return [{"id": key, "planned_id": planned, "delivered": bool(sent), "until": until, "reserved_until": reserved}
            for key, planned, sent, until, reserved in rows]


def _overview(db: Connection) -> dict:
    result = {section: list(load_topics(db, section)["fields"]) for section in TOPICS}
    for section in SPANS:
        found = _entries(db, section)
        dates = [_dates(span) for spans, _ in found for span in spans]
        result[section] = {
            "count": len(found), "first": min((first for first, _ in dates), default=None),
            "last": max((last for _, last in dates), default=None),
        }
    result["reminders"] = {"count": db.execute("SELECT count(*) FROM reminders").fetchone()[0]}
    return result


@record.read
def read(db: Connection, *, section: str | None = None, start: str | None = None, end: str | None = None) -> dict:
    if section is not None and not isinstance(section, str):
        raise FieldError("section")
    for name, day in (("start", start), ("end", end)):
        if day is not None:
            calendar_day(name, day)
    if section in SPANS:
        return {"entries": [
            entry for spans, entry in _entries(db, section)
            if any((start is None or last >= start) and (end is None or first <= end)
                   for first, last in map(_dates, spans))
        ]}
    if start is not None or end is not None:
        raise ValueError
    if section is None:
        return _overview(db)
    if section == "reminders":
        return {"entries": load_reminders(db)}
    if section not in TOPICS:
        raise FieldError("section")
    return load_topics(db, section)


def add_activity(db: Connection, fields: dict) -> str:
    key = new_id("a")
    db.execute(
        "INSERT INTO completed (id, date, type, minutes, start, intensity, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (key, *(fields.get(name) for name in ("date", "type", "minutes", "start", "intensity", "notes"))),
    )
    return key


def check_version(current: str, expected: str) -> None:
    if not isinstance(expected, str):
        raise FieldError("version")
    if current != expected:
        raise record.RecordError("conflict")


@record.write
def correct(db: Connection, *, id: str, version: str, fields: dict) -> dict:
    entry = load(db, id)
    section = _section(id)
    if not isinstance(fields, dict) or not fields:
        raise FieldError("fields")
    if fields.keys() - CORRECTABLE.get(section, set()):
        raise UnknownField
    for name, value in fields.items():
        if value is not None or name not in CLEARABLE:
            validate(name, value)
    check_version(entry["version"], version)
    if section == "reviews":
        if not fields["answers"]:
            raise FieldError("answers")
        answers = entry["answers"] | fields["answers"]
        # Only the named answers go. A null saved by `review` stays.
        removed = {topic for topic, answer in fields["answers"].items() if answer is None}
        fields = {"answers": json.dumps({k: v for k, v in answers.items() if k not in removed})}
    for name, value in fields.items():
        db.execute(f"UPDATE {section} SET {name} = ? WHERE id = ?", (value, id))
    result = {"id": id, "version": load(db, id)["version"]}
    if section == "completed" and "planned_id" in entry:
        planned_id = entry["planned_id"]
        if adherence.assess(PlanningHistory(db), planned_id).incompatible:
            result["incompatible"] = {planned_id: id}
    return result


@record.write
def remove(db: Connection, *, id: str, version: str, confirmed: bool = False) -> dict:
    if type(confirmed) is not bool:
        raise FieldError("confirmed")
    if not confirmed:
        return {"error": "unconfirmed"}
    entry = load(db, id)
    check_version(entry["version"], version)
    if _section(id) == "reviews" and entry["complete"]:
        # A person can finish a review before its invitation, or without one.
        db.execute("REPLACE INTO reminders (id, delivered) VALUES (?, 1)", (f"review/{entry['week']}",))
    # The schema decides what goes with it and which links are cleared.
    db.execute(f"DELETE FROM {_section(id)} WHERE id = ?", (id,))
    return {"removed": id}
