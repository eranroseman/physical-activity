"""Check the current record at delivery. Only acknowledgement writes state."""

from datetime import date, datetime, time, timedelta
from pathlib import Path
import re

import plans
import record


def _ready(key, history, now):
    if key not in history:
        return True
    until = history[key]
    return until is not None and now >= record.local_timestamp(until)


def _weekly(documents, settings, history, now):
    # Explicit postponements remain due independently of the latest regular check-in.
    keys = {key for key, until in history.items() if key.startswith("review/") and until}
    days = (now.isoweekday() - settings.get("check_in_day", 7)) % 7
    if days == 0 and now.time() < time.fromisoformat(settings.get("check_in_time", "18:00")):
        days = 7
    if days >= now.toordinal():
        return
    path = record.week_path((now.date() - timedelta(days=days)).isoformat())
    if days < now.isoweekday() or any(d.path <= path for d in documents):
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
            schedule = item["schedule"]
            if not re.fullmatch(r"[0-9]{2}:[0-9]{2}(:[0-9]{2})?", schedule):
                schedule = settings.get("reminder_time")
            if not schedule:
                continue
            slot = datetime.combine(date.fromisoformat(item["date"]), time.fromisoformat(schedule))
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
    yield from _weekly(documents, settings, history, now)
    yield from _daily(documents, settings, history, now, planned_id, scheduled_for)


def due(root: Path, *, now: str, planned_id: str | None = None, scheduled_for: str | None = None) -> dict:
    stamp = record.local_timestamp(now)
    if planned_id is not None and (not isinstance(planned_id, str) or not planned_id):
        raise ValueError
    queued = record.local_timestamp(scheduled_for) if scheduled_for is not None else None
    preferences = record.load(root, "preferences.md")
    invitations = _invitations(record.weeks(root), preferences, stamp, planned_id, queued)
    return {"invitations": list(invitations), "version": f"{preferences.version}@{now}"}


def acknowledge(root: Path, *, ids: list[str], version: str, until: str | None = None) -> dict:
    if not isinstance(version, str) or not isinstance(ids, list) or not ids:
        raise ValueError
    # Recheck at the same injected time, including changes since the due check.
    expected, _, checked_at = version.partition("@")
    now = record.local_timestamp(checked_at)
    if until is not None and record.local_timestamp(until) <= now:
        raise ValueError
    preferences = record.load(root, "preferences.md")
    if preferences.version != expected:
        raise record.RecordError("conflict", preferences.path, 1)
    if not preferences.entries:
        preferences.entries.append(record.entry("preferences"))
    history = preferences.entries[0].setdefault("invitations", {})
    if until is not None:
        # A person can request a postponement in reply to a delivered invitation.
        for key in ids:
            if key in history and history[key] is None:
                history[key] = checked_at
    eligible = {item["id"] for item in _invitations(record.weeks(root), preferences, now)}
    if not set(ids) <= eligible:
        raise ValueError
    history.update(dict.fromkeys(ids, until))
    saved = record.save(root, preferences, expected)
    return {"version": f"{saved}@{checked_at}"}
