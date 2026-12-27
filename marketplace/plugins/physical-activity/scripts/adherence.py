"""Interpret each planned activity's outcome and whether to ask about it."""

from dataclasses import dataclass
from datetime import time
from hashlib import sha256
import json

from history import PlanningHistory


APPROVED_FACTS = {"id", "date", "type", "minutes", "intensity", "start"}


@dataclass(frozen=True)
class Assessment:
    status: str
    activity_id: str | None = None
    incompatible: bool = False
    needs_follow_up: bool = False


def approved_facts(activity: dict) -> str:
    """Tie a substitution to the approved facts, independent of notes and imports."""
    facts = {key: activity[key] for key in APPROVED_FACTS & activity.keys()}
    for key in ("type", "intensity"):
        if key in facts:
            facts[key] = facts[key].casefold()
    if "start" in facts:
        facts["start"] = time.fromisoformat(facts["start"]).isoformat()
    return sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()


def _attempt_status(planned: dict, activity: dict) -> str | None:
    """None marks an incompatible link. An untimed attempt is still an attempt."""
    kind = activity["type"].casefold()
    ordinary = kind == planned["type"].casefold()
    fallback = planned.get("fallback")
    alternative = fallback and kind == fallback["type"].casefold()
    if not ordinary and not alternative:
        return None
    if activity["minutes"] is None:
        return "unknown"
    if alternative and activity.get("basis") == fallback["condition"]:
        required = fallback["minutes"]
    elif ordinary:
        if "intensity" in activity and activity["intensity"].casefold() != planned["intensity"].casefold():
            return "partial"
        required = planned["minutes"]
    else:
        return "partial"
    return "fulfilled" if activity["minutes"] >= required else "partial"


def assess(history: PlanningHistory, planned_id: str) -> Assessment:
    planned = history.current(planned_id)
    if planned.get("skipped"):
        return Assessment("skipped")
    link = history.link(planned_id)
    if link is None:
        return Assessment("unknown", needs_follow_up=True)
    activity = link["activity"]
    if "approved" in link:
        approved = link["approved"] == approved_facts(activity)
        status = "fulfilled" if approved else None
    else:
        status = _attempt_status(planned, activity | {"basis": link["basis"]})
    if status is None:
        return Assessment("unknown", activity["id"], incompatible=True, needs_follow_up=True)
    return Assessment(status, activity["id"])


def link_attempt(history: PlanningHistory, planned_id: str, activity: dict) -> bool:
    """A different activity requires a confirmed substitution."""
    planned = history.current(planned_id)
    link = history.link(planned_id)
    if planned.get("skipped") or (link and "approved" in link):
        return False
    if _attempt_status(planned, activity) is None or activity["id"] in history.declined(planned_id):
        raise ValueError
    activity.update(planned_id=planned_id, basis=activity.get("basis", "attempt"))
    return True


def outcomes(history: PlanningHistory, view: dict) -> dict:
    counts = {"fulfilled": 0, "partial": 0, "skipped": 0, "unknown": 0}
    by_id, links, incompatible, declined = {}, {}, {}, []
    for item in view["active"]:
        key = item["id"]
        assessment = assess(history, key)
        by_id[key] = assessment.status
        counts[assessment.status] += 1
        if assessment.activity_id is not None:
            pairs = incompatible if assessment.incompatible else links
            pairs[key] = assessment.activity_id
        declined.extend({"planned_id": key, "activity_id": activity}
                        for activity in history.declined(key))
    moved = {change["id"] for change in view["changes"] if "date" in change or "schedule" in change}
    rescheduled = [item["id"] for item in view["original"] + view["added"] if item["id"] in moved]
    return {"by_id": by_id, "counts": counts, "links": links, "incompatible": incompatible,
            "declined": declined, "rescheduled": rescheduled}
