"""Preview invitations, reserve them for delivery and save the result."""

from datetime import date, datetime, timedelta
from itertools import chain
from sqlite3 import Connection

import adherence
import entries
from fields import FieldError, clock_time, local_timestamp, parse, week_of
from history import PlanningHistory
import record


DELIVERY_WINDOW = timedelta(minutes=10)


def _ready(key, invitations, now):
    if key not in invitations:
        return True
    until = invitations[key]
    return until is not None and now >= local_timestamp(until)


def _weekly(history, settings, invitations, now):
    # Explicit postponements remain due independently of the latest regular check-in.
    keys = {key for key, until in invitations.items() if key.startswith("review/") and until}
    days = (now.isoweekday() - settings.get("check_in_day", 7)) % 7
    if days == 0 and now.time() < clock_time(settings.get("check_in_time", "18:00")):
        days = 7
    if days >= now.toordinal():
        return
    week = week_of((now.date() - timedelta(days=days)).isoformat())
    if days < now.isoweekday() or history.started_by(week):
        keys.add(f"review/{week}")
    for key in sorted(keys):
        week = key.removeprefix("review/")
        if not history.reviewed(week) and _ready(key, invitations, now):
            yield {"kind": "review", "id": key, "week": week}


def _daily(history, settings, invitations, now, planned_id, scheduled_for):
    if not settings.get("daily_reminders"):
        return
    today = now.date().isoformat()
    dates = {today}
    # An explicit postponement can cross a week boundary without moving the plan.
    for key, until in invitations.items():
        if key.startswith("daily/") and until and _ready(key, invitations, now):
            dates.add(key.split("/")[1][:10])
    for week in sorted({week_of(day) for day in dates}):
        for item in history.view(week)["active"]:
            activity = item["id"]
            if item["date"] not in dates:
                continue
            if not adherence.assess(history, activity).needs_follow_up:
                continue
            schedule = clock_time(item["schedule"])
            if schedule is None:
                schedule = clock_time(settings.get("reminder_time", ""))
            if schedule is None:
                continue
            slot = datetime.combine(date.fromisoformat(item["date"]), schedule)
            key = f"daily/{slot.isoformat()}/{activity}"
            if item["date"] != today and key not in invitations:
                continue
            if now.replace(tzinfo=None) < slot or not _ready(key, invitations, now):
                continue
            if activity == planned_id and scheduled_for and scheduled_for != slot.replace(tzinfo=now.tzinfo) and (
                not invitations.get(key) or scheduled_for != local_timestamp(invitations[key])
            ):
                continue
            yield {"kind": "daily", "id": key, "planned_id": activity}


def _invitations(db, settings, rows, now, planned_id=None, scheduled_for=None):
    history = PlanningHistory(db)
    invitations = {row["id"]: row["until"] for row in rows if row["delivered"] or row["until"]}
    reservations = {row["id"]: row["reserved_until"] for row in rows if row["reserved_until"]}
    weekly = _weekly(history, settings, invitations, now)
    daily = _daily(history, settings, invitations, now, planned_id, scheduled_for)
    return [item for item in chain(weekly, daily) if _ready(item["id"], reservations, now)]


def _check(db, now, planned_id, scheduled_for, *, reserve):
    stamp = parse("now", local_timestamp, now)
    if planned_id is not None and (not isinstance(planned_id, str) or not planned_id):
        raise FieldError("planned_id")
    queued = parse("scheduled_for", local_timestamp, scheduled_for) if scheduled_for is not None else None
    settings = entries.load_topics(db, "preferences")["fields"]
    rows = entries.load_reminders(db)
    invitations = _invitations(db, settings, rows, stamp, planned_id, queued)
    if reserve and invitations:
        expired = [(row["id"],) for row in rows
                   if row["reserved_until"] and local_timestamp(row["reserved_until"]) <= stamp]
        db.executemany("UPDATE reminders SET reserved_until = NULL WHERE id = ?", expired)
        db.execute("DELETE FROM reminders WHERE NOT delivered AND until IS NULL AND reserved_until IS NULL")
        expires = (stamp + DELIVERY_WINDOW).isoformat()
        db.executemany("INSERT INTO reminders (id, planned_id, reserved_until) VALUES (?, ?, ?) "
                       "ON CONFLICT(id) DO UPDATE SET reserved_until = excluded.reserved_until",
                       [(item["id"], item.get("planned_id"), expires) for item in invitations])
        return {"invitations": invitations, "version": f"reserved@{now}", "reserved_until": expires}
    token = record.version([settings, rows])
    return {"invitations": invitations, "version": f"{token}@{now}"}


@record.read
def due(db: Connection, *, now: str, planned_id: str | None = None, scheduled_for: str | None = None) -> dict:
    return _check(db, now, planned_id, scheduled_for, reserve=False)


@record.write
def reserve(db: Connection, *, now: str, planned_id: str | None = None, scheduled_for: str | None = None) -> dict:
    return _check(db, now, planned_id, scheduled_for, reserve=True)


@record.write
def acknowledge(db: Connection, *, ids: list[str], version: str, until: str | None = None) -> dict:
    if not isinstance(version, str):
        raise FieldError("version")
    if not isinstance(ids, list) or not ids or not all(isinstance(key, str) for key in ids):
        raise FieldError("ids")
    expected, _, checked_at = version.partition("@")
    reserved = expected == "reserved"
    now = parse("version", local_timestamp, checked_at)
    if until is not None and parse("until", local_timestamp, until) <= now:
        raise FieldError("until")
    settings = entries.load_topics(db, "preferences")["fields"]
    rows = entries.load_reminders(db)
    if reserved:
        # Other jobs may have reserved other IDs while this delivery was in flight.
        expires = (now + DELIVERY_WINDOW).isoformat()
        eligible = {row["id"]: row for row in rows if row["reserved_until"] == expires}
        if not set(ids) <= eligible.keys():
            raise record.RecordError("conflict")
    else:
        entries.check_version(record.version([settings, rows]), expected)
    # A reservation establishes eligibility at send time, even if the walk
    # was completed during delivery. Postponements still need a fresh check.
    if not reserved or until is not None:
        for row in rows:
            if row["id"] in ids:
                if reserved:
                    row["reserved_until"] = None
                # The person can ask to postpone an invitation they just received.
                if until is not None and row["delivered"]:
                    row["until"] = checked_at
        items = _invitations(db, settings, rows, now)
        eligible = {item["id"]: item for item in items}
        if not set(ids) <= eligible.keys():
            raise FieldError("ids")
    db.executemany("REPLACE INTO reminders (id, planned_id, delivered, until) VALUES (?, ?, ?, ?)",
                   [(key, eligible[key].get("planned_id"), until is None, until) for key in ids])
    saved = record.version([settings, entries.load_reminders(db)])
    return {"version": f"{saved}@{checked_at}"}
