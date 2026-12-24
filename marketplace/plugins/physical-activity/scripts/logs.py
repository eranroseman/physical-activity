"""Record completed activities, including those outside a weekly plan."""

from pathlib import Path

import adherence
import record
from history import PlanningHistory


def validate_activity(fields: dict) -> None:
    allowed = record.ACTIVITY_FIELDS | {"planned_id", "basis"}
    if not record.REQUIRED["completed"] <= fields.keys() <= allowed:
        raise ValueError
    if "basis" in fields and "planned_id" not in fields:
        raise ValueError
    for name, value in fields.items():
        record.validate(name, value, "completed")


@record.write
def log(root: Path, *, date: str, type: str, minutes: int | None, **optional) -> dict:
    fields = {"date": date, "type": type, "minutes": minutes, **optional}
    validate_activity(fields)
    path = record.week_path(date)
    activity = record.entry("completed", **fields)
    receipt = {"id": activity["id"], "path": path}
    document = record.load(root, path)
    if "planned_id" in activity and not adherence.link_attempt(
        PlanningHistory(record.weeks(root)), activity["planned_id"], activity
    ):
        receipt["needs_decision"] = activity.pop("planned_id")
        activity.pop("basis", None)
    document.entries.append(activity)
    receipt["version"] = record.save(root, document, document.version)
    return receipt


@record.write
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
                history = PlanningHistory(documents)
                planned_id = history.supported_by(id)
                if planned_id is not None and adherence.assess(history, planned_id).incompatible:
                    result["incompatible"] = {planned_id: id}
                return result
    return {"error": "not_found"}
