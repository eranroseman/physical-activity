"""Record completed activities, including those outside a weekly plan."""

from pathlib import Path

import plans
import record


def validate_activity(fields: dict) -> None:
    allowed = record.ACTIVITY_FIELDS | {"planned_id", "basis"}
    if not record.REQUIRED["completed"] <= fields.keys() <= allowed:
        raise ValueError
    if "basis" in fields and "planned_id" not in fields:
        raise ValueError
    for name, value in fields.items():
        record.validate(name, value, "completed")


def log(root: Path, *, date: str, type: str, minutes: int | None, **optional) -> dict:
    fields = {"date": date, "type": type, "minutes": minutes, **optional}
    validate_activity(fields)
    path = record.week_path(date)
    activity = record.entry("completed", **fields)
    # An append has no prior version from the user. Rebase it if another
    # writer added an activity between our read and save.
    while True:
        document = record.load(root, path)
        if "planned_id" in activity:
            plans.link_attempt(record.weeks(root), activity["planned_id"], activity)
        document.entries.append(activity)
        try:
            version = record.save(root, document, document.version)
        except record.RecordError as error:
            if error.response["error"] == "conflict":
                continue
            raise
        return {"id": activity["id"], "path": path, "version": version}


def correct(root: Path, *, id: str, version: str, fields: dict) -> dict:
    if not isinstance(fields, dict) or not fields or fields.keys() - record.ACTIVITY_FIELDS:
        raise ValueError
    for document in record.weeks(root):
        for activity in document.entries:
            if activity["kind"] == "completed" and activity["id"] == id:
                activity.update(fields)
                updated = record.save(root, document, version)
                return {"id": id, "path": document.path, "version": updated}
    return {"error": "not_found"}
