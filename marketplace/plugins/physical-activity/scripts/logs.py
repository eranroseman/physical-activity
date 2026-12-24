"""Record completed activities, including those outside a weekly plan."""

from pathlib import Path

import plans
import record
import workspace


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
    receipt = {"id": activity["id"], "path": path}
    # Serialize the initial read too, including the first log in a new week.
    with workspace.locked(root):
        document = record.load(root, path)
        if "planned_id" in activity and not plans.link_attempt(record.weeks(root), activity["planned_id"], activity):
            receipt["needs_decision"] = activity.pop("planned_id")
            activity.pop("basis", None)
        document.entries.append(activity)
        receipt["version"] = record.save(root, document, document.version)
        return receipt


def correct(root: Path, *, id: str, version: str, fields: dict) -> dict:
    if not isinstance(fields, dict) or not fields or fields.keys() - record.ACTIVITY_FIELDS:
        raise ValueError
    documents = record.weeks(root)
    for document in documents:
        for activity in document.entries:
            if activity["kind"] == "completed" and activity["id"] == id:
                activity.update(fields)
                lines = document.spans[id]
                line = lines.get(next(iter(fields)), lines["id"])
                updated = record.save(root, document, version, fallback_line=line)
                result = {"id": id, "path": document.path, "version": updated}
                if planned_id := activity.get("planned_id"):
                    current = plans.current_plan(documents, planned_id)
                    if plans.attempt_outcome(current, activity) is None:
                        result["incompatible"] = {planned_id: id}
                else:
                    for doc in documents:
                        for item in doc.entries:
                            if item.get("activity_id") == id and record.substitution_changed(item, activity):
                                result["incompatible"] = {item["id"]: id}
                return result
    return {"error": "not_found"}
