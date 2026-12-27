"""Say what each entry may contain, and check values before they are saved."""

from datetime import date, datetime, time, timedelta
import json
import re
from uuid import uuid4


ACTIVITY_FIELDS = {"date", "type", "minutes", "start", "intensity", "notes"}
PLAN_FIELDS = {"date", "type", "intensity", "minutes", "schedule", "fallback"}
PROFILE_FIELDS = {
    "motivation", "background", "current_activity", "past_experiences", "limitations",
    "health", "constraints", "barriers", "equipment", "surroundings", "available_time", "confidence",
}
SKIPPABLE = PROFILE_FIELDS | {"activities", "goal"}
PREFERENCE_FIELDS = {"activities", "check_in_day", "check_in_time", "daily_reminders", "reminder_time"}
TOPICS = {"profile": PROFILE_FIELDS, "preferences": PREFERENCE_FIELDS, "goals": {"goal"}}
REQUIRED = {
    "completed": {"date", "type", "minutes"},
    "planned": PLAN_FIELDS - {"fallback"},
    "profile": set(), "preferences": set(), "goals": {"goal"},
    "reflection": {"date", "text"},
    "review": {"answers", "complete"},
}
TEXT_FIELDS = (
    (ACTIVITY_FIELDS - {"minutes"}) | SKIPPABLE | {"text", "check_in_time", "reminder_time"}
    | {"planned_id", "activity_id", "schedule", "condition", "basis", "activity_version"}
)


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid4()}"


def week_of(day: str) -> str:
    parsed = date.fromisoformat(day)
    if parsed.isoformat() != day:
        raise ValueError
    year, week, _ = parsed.isocalendar()
    return f"{year:04d}-W{week:02d}"


def week_dates(week: str) -> tuple[str, str]:
    """Return Monday through Sunday, capped at the last representable date."""
    match = re.fullmatch(r"([0-9]{4})-W([0-9]{2})", week) if isinstance(week, str) else None
    if not match:
        raise ValueError
    monday = date.fromisocalendar(int(match[1]), int(match[2]), 1)
    sunday = monday + min(timedelta(days=6), date.max - monday)
    return monday.isoformat(), sunday.isoformat()


def local_timestamp(value: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError
    return stamp


def clock_time(value: str) -> time | None:
    """Separate a local clock time from a descriptive schedule."""
    value = value.strip()
    if not re.fullmatch(r"[0-9:]+", value) or ":" not in value:
        return None
    if not re.fullmatch(r"[0-9]{1,2}:[0-9]{2}(:[0-9]{2})?", value):
        raise ValueError
    return time.fromisoformat("0" + value if value[1] == ":" else value)


def validate(name: str, value, kind: str = "") -> None:
    if kind == "planned":
        if name == "date" and value is None:
            return
        if name == "minutes" and (type(value) is not int or value <= 0):
            raise ValueError
        if name in {"change", "fallback"}:
            if not isinstance(value, dict) or not value:
                raise ValueError
            if name == "change" and value.keys() - PLAN_FIELDS:
                raise ValueError
            if name == "fallback" and value.keys() != {"condition", "type", "minutes"}:
                raise ValueError
            for field, detail in value.items():
                validate(field, detail, kind)
            return
    if name in SKIPPABLE and value is None:
        return
    if name == "check_in_day":
        if type(value) is not int or not 1 <= value <= 7:
            raise ValueError
    elif name in {"daily_reminders", "skipped", "complete"}:
        if type(value) is not bool:
            raise ValueError
    elif name == "answers":
        if not isinstance(value, dict) or not all(key.strip() for key in value):
            raise ValueError
        json.dumps(value, allow_nan=False)  # NaN and Infinity aren't JSON.
    elif name in {"invitations", "reservations"}:
        if not isinstance(value, dict):
            raise ValueError
        for key, until in value.items():
            if re.fullmatch(r"daily/\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d/p-[0-9a-f-]+", key):
                datetime.fromisoformat(key.split("/")[1])
            elif not re.fullmatch(r"review/\d{4}-W\d\d", key):
                raise ValueError
            if until is not None or name == "reservations":
                local_timestamp(until)
    elif name == "declined":
        if not isinstance(value, list) or not all(isinstance(key, str) for key in value):
            raise ValueError
    elif name == "provenance":
        required = {"source", "fingerprint", "occurrence"}
        if not isinstance(value, list) or not value:
            raise ValueError
        for row in value:
            if not isinstance(row, dict) or not required <= row.keys() <= required | {"source_id"}:
                raise ValueError
            for key in ("source", "source_id"):
                if key in row and (not isinstance(row[key], str) or not row[key].strip()):
                    raise ValueError
            if not isinstance(row["fingerprint"], str) or not re.fullmatch("[0-9a-f]{64}", row["fingerprint"]):
                raise ValueError
            if type(row["occurrence"]) is not int or row["occurrence"] < 1:
                raise ValueError
            if "source_id" in row and row["occurrence"] != 1:
                raise ValueError
    elif name == "minutes":
        if value is not None and (type(value) is not int or not 0 <= value <= 2**63 - 1):
            raise ValueError
    elif name in TEXT_FIELDS:
        if not isinstance(value, str) or (name != "notes" and not value.strip()):
            raise ValueError
        if name == "date":
            week_of(value)
        if name == "activity_version" and not re.fullmatch("[0-9a-f]{64}", value):
            raise ValueError
        if name in {"schedule", "start", "check_in_time", "reminder_time"}:
            clock = clock_time(value)
            if name != "schedule" and clock is None:
                raise ValueError
            if name == "start" and (value[2:3] != ":" or value != value.strip()):
                raise ValueError
