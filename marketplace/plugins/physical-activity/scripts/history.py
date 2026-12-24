"""Resolve agreed plans and actual activity dates once per validated record."""

from bisect import bisect_left, bisect_right
from copy import deepcopy
from datetime import date
from pathlib import Path

import storage


def validate_week_path(path: str) -> None:
    match = storage.WEEK.fullmatch(path)
    if not match:
        raise ValueError
    date.fromisocalendar(int(match[1]), int(match[2]), 1)


def _empty(week: str) -> dict:
    path = f"weeks/{week}.md"
    validate_week_path(path)
    return {"original": [], "changes": [], "active": [], "outgoing": [], "versions": {path: "missing"}}


class PlanningHistory:
    def __init__(self, documents: list[storage.Document]):
        self._views = {}
        self._current = {}
        self._destinations = {}
        self._completed = {}
        self._activities = {}
        self._supporting = {}
        self._reviewed = set()
        for document in documents:
            week = Path(document.path).stem
            self._projection(week)["versions"][document.path] = document.version
            for entry in document.entries:
                if entry["kind"] == "planned":
                    self._plan(week, document, entry)
                    if "activity_id" in entry:
                        self._supporting[entry["id"]] = entry["activity_id"]
                elif entry["kind"] == "completed":
                    activity = deepcopy(entry)
                    self._activities[entry["id"]] = activity
                    if "planned_id" in entry:
                        self._supporting[entry["planned_id"]] = entry["id"]
                    self._completed.setdefault(entry["date"], []).append(activity)
                elif entry.get("complete"):
                    self._reviewed.add(week)
        self._supported = {activity: planned for planned, activity in self._supporting.items()}
        self._days = sorted(self._completed)
        actual = {Path(storage.week_path(day)).stem for day in self._days}
        self.weeks: tuple[str, ...] = tuple(sorted(self._views.keys() | actual))

    def _projection(self, week):
        if week not in self._views:
            self._views[week] = _empty(week)
        return self._views[week]

    def _plan(self, origin, document, entry):
        key = entry["id"]
        ref = {"id": key, "path": document.path}
        source = self._projection(origin)
        current = deepcopy(entry)
        original = ref | {k: v for k, v in current.items() if k in storage.PLAN_FIELDS}
        source["original"].append(original)
        changes = current.pop("changes", [])
        destination = origin
        for change in changes:
            current.update(change)
            # Opening the day leaves the last agreed week in effect.
            if change.get("date"):
                destination = Path(storage.week_path(change["date"])).stem
        self._current[key] = current
        self._destinations[key] = destination

        effective = ref | {k: v for k, v in current.items() if k in storage.PLAN_FIELDS}
        revisions = [ref | change for change in changes]
        source["changes"].extend(revisions)
        target = self._projection(destination)
        if destination != origin:
            source["outgoing"].append(effective)
            target["changes"].extend(revisions)
            target["versions"][document.path] = document.version
        target["active"].append(effective)

    def started_by(self, week: str) -> bool:
        return bool(self.weeks) and self.weeks[0] <= week

    def reviewed(self, week: str) -> bool:
        return week in self._reviewed

    def view(self, week: str) -> dict:
        if week not in self._views:
            return _empty(week)
        return deepcopy(self._views[week])

    def current(self, planned_id: str) -> dict:
        if planned_id not in self._current:
            raise ValueError
        return deepcopy(self._current[planned_id])

    def destination(self, planned_id: str) -> str:
        if planned_id not in self._destinations:
            raise ValueError
        return self._destinations[planned_id]

    def supported_by(self, activity_id: str) -> str | None:
        """Return the commitment linked to an activity by attempt or substitution."""
        return self._supported.get(activity_id)

    def supporting(self, planned_id: str) -> dict | None:
        return deepcopy(self._activities.get(self._supporting.get(planned_id)))

    def completed(self, start: str, end: str) -> list[dict]:
        days = self._days[bisect_left(self._days, start):bisect_right(self._days, end)]
        return [deepcopy(item) for day in days for item in self._completed[day]]
