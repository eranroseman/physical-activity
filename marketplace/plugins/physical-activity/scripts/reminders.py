"""Preview invitations, reserve them for delivery and record the result."""

from datetime import date, datetime, timedelta
from itertools import chain
from pathlib import Path

import plans
import record
import workspace


DELIVERY_WINDOW = timedelta(minutes=10)


def _ready(key, history, now):
    if key not in history:
        return True
    until = history[key]
    return until is not None and now >= record.local_timestamp(until)


def _started_by(documents, path):
    # A correction or an incoming move can make an earlier week relevant
    # without creating a Markdown file for it.
    for document in documents:
        if document.path <= path:
            return True
        for item in document.entries:
            if item["kind"] == "completed" and record.week_path(item["date"]) <= path:
                return True
    return bool(plans.view(documents, Path(path).stem)["active"])


def _weekly(documents, settings, history, now):
    # Explicit postponements remain due independently of the latest regular check-in.
    keys = {key for key, until in history.items() if key.startswith("review/") and until}
    days = (now.isoweekday() - settings.get("check_in_day", 7)) % 7
    if days == 0 and now.time() < record.clock_time(settings.get("check_in_time", "18:00")):
        days = 7
    if days >= now.toordinal():
        return
    path = record.week_path((now.date() - timedelta(days=days)).isoformat())
    if days < now.isoweekday() or _started_by(documents, path):
        keys.add(f"review/{Path(path).stem}")
    completed = {Path(doc.path).stem for doc in documents if any(item.get("complete") for item in doc.entries)}
    for key in sorted(keys):
        week = key.removeprefix("review/")
        if week not in completed and _ready(key, history, now):
            yield {"kind": "review", "id": key, "week": week}


def _daily(documents, settings, history, now, planned_id, scheduled_for):
    if not settings.get("daily_reminders"):
        return
    today = now.date().isoformat()
    dates = {today}
    # An explicit postponement can cross a week boundary without moving the plan.
    for key, until in history.items():
        if key.startswith("daily/") and until and _ready(key, history, now):
            dates.add(key.split("/")[1][:10])
    for week in sorted({Path(record.week_path(day)).stem for day in dates}):
        view = plans.view(documents, week)
        outcomes = plans.derive_outcomes(documents, view)
        for item in view["active"]:
            activity = item["id"]
            if item["date"] not in dates:
                continue
            if activity in outcomes["links"] or outcomes["by_id"][activity] == "skipped":
                continue
            schedule = record.clock_time(item["schedule"])
            if schedule is None:
                schedule = record.clock_time(settings.get("reminder_time", ""))
            if schedule is None:
                continue
            slot = datetime.combine(date.fromisoformat(item["date"]), schedule)
            key = f"daily/{slot.isoformat()}/{activity}"
            if item["date"] != today and key not in history:
                continue
            if now.replace(tzinfo=None) < slot or not _ready(key, history, now):
                continue
            if activity == planned_id and scheduled_for and scheduled_for != slot.replace(tzinfo=now.tzinfo) and (
                not history.get(key) or scheduled_for != record.local_timestamp(history[key])
            ):
                continue
            yield {"kind": "daily", "id": key, "planned_id": activity}


def _invitations(documents, preferences, now, planned_id=None, scheduled_for=None):
    settings = preferences.entries[0] if preferences.entries else {}
    history = settings.get("invitations", {})
    reservations = settings.get("reservations", {})
    weekly = _weekly(documents, settings, history, now)
    daily = _daily(documents, settings, history, now, planned_id, scheduled_for)
    for item in chain(weekly, daily):
        if _ready(item["id"], reservations, now):
            yield item


def _check(root, now, planned_id, scheduled_for, *, reserve):
    stamp = record.local_timestamp(now)
    if planned_id is not None and (not isinstance(planned_id, str) or not planned_id):
        raise ValueError
    queued = record.local_timestamp(scheduled_for) if scheduled_for is not None else None
    preferences = record.load(root, "preferences.md")
    invitations = list(_invitations(record.weeks(root), preferences, stamp, planned_id, queued))
    version = preferences.version
    if reserve and invitations:
        if not preferences.entries:
            preferences.entries.append(record.entry("preferences"))
        settings = preferences.entries[0]
        reservations = settings.get("reservations", {})
        active = {key: until for key, until in reservations.items() if not _ready(key, reservations, stamp)}
        expires = (stamp + DELIVERY_WINDOW).isoformat()
        active.update({item["id"]: expires for item in invitations})
        settings["reservations"] = active
        record.save(root, preferences, version)
        version = "reserved"
    return {"invitations": invitations, "version": f"{version}@{now}"}


def due(root: Path, *, now: str, planned_id: str | None = None, scheduled_for: str | None = None) -> dict:
    return _check(root, now, planned_id, scheduled_for, reserve=False)


def reserve(root: Path, *, now: str, planned_id: str | None = None, scheduled_for: str | None = None) -> dict:
    # Hold the same lock as activity and preference writes through the eligibility check and save.
    with workspace.locked(root):
        return _check(root, now, planned_id, scheduled_for, reserve=True)


def acknowledge(root: Path, *, ids: list[str], version: str, until: str | None = None) -> dict:
    with workspace.locked(root):
        return _acknowledge(root, ids, version, until)


def _acknowledge(root, ids, version, until):
    if not isinstance(version, str) or not isinstance(ids, list) or not ids:
        raise ValueError
    expected, _, checked_at = version.partition("@")
    reserved = expected == "reserved"
    now = record.local_timestamp(checked_at)
    if until is not None and record.local_timestamp(until) <= now:
        raise ValueError
    preferences = record.load(root, "preferences.md")
    if not reserved and preferences.version != expected:
        raise record.RecordError("conflict", preferences.path, 1)
    if not preferences.entries:
        preferences.entries.append(record.entry("preferences"))
    settings = preferences.entries[0]
    history = settings.setdefault("invitations", {})
    reservations = settings.get("reservations", {})
    if reserved:
        # Another job can reserve other IDs before this send finishes.
        # Compare each reservation with its own deadline, not the whole file.
        expires = (now + DELIVERY_WINDOW).isoformat()
        if any(reservations.get(key) != expires for key in ids):
            raise record.RecordError("conflict", preferences.path, 1)
        for key in ids:
            reservations.pop(key, None)
    if until is not None:
        # A person can request a postponement in reply to a delivered invitation.
        for key in ids:
            if key in history and history[key] is None:
                history[key] = checked_at
    # A reservation establishes eligibility at send time. Completing the walk
    # during delivery must not cause a delivered review to be offered again.
    if not reserved or until is not None:
        eligible = {item["id"] for item in _invitations(record.weeks(root), preferences, now)}
        if not set(ids) <= eligible:
            raise ValueError
    history.update(dict.fromkeys(ids, until))
    saved = record.save(root, preferences, preferences.version)
    return {"version": f"{saved}@{checked_at}"}
