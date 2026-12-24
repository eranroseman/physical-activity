"""Log and correct completed activities, including those outside a weekly plan."""

from pathlib import Path

import adherence
from history import PlanningHistory
import storage


def validate_activity(fields: dict) -> None:
    allowed = storage.ACTIVITY_FIELDS | {"planned_id", "basis"}
    if not storage.REQUIRED["completed"] <= fields.keys() <= allowed:
        raise ValueError
    if "basis" in fields and "planned_id" not in fields:
        raise ValueError
    for name, value in fields.items():
        storage.validate(name, value, "completed")


@storage.write
def log(root: Path, *, date: str, type: str, minutes: int | None, **optional) -> dict:
    fields = {"date": date, "type": type, "minutes": minutes, **optional}
    validate_activity(fields)
    path = storage.week_path(date)
    activity = storage.entry("completed", **fields)
    receipt = {"id": activity["id"], "path": path}
    document = storage.load(root, path)
    if "planned_id" in activity and not adherence.link_attempt(
        PlanningHistory(storage.weeks(root)), activity["planned_id"], activity
    ):
        receipt["needs_decision"] = activity.pop("planned_id")
        activity.pop("basis", None)
    document.entries.append(activity)
    receipt["version"] = storage.save(root, document, document.version)
    return receipt


@storage.write
def correct(root: Path, *, id: str, version: str, fields: dict) -> dict:
    if not isinstance(fields, dict) or not fields or fields.keys() - storage.ACTIVITY_FIELDS:
        raise ValueError
    documents = storage.weeks(root)
    for document in documents:
        for activity in document.entries:
            if activity["kind"] == "completed" and activity["id"] == id:
                activity.update(fields)
                lines = document.spans[id]
                line = lines.get(next(iter(fields)), lines["id"])
                updated = storage.save(root, document, version, fallback_line=line)
                result = {"id": id, "path": document.path, "version": updated}
                history = PlanningHistory(documents)
                planned_id = history.supported_by(id)
                if planned_id is not None and adherence.assess(history, planned_id).incompatible:
                    result["incompatible"] = {planned_id: id}
                return result
    return {"error": "not_found"}
