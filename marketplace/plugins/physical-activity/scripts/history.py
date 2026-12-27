"""Resolve agreed plans and actual activity dates once per snapshot of the record."""

from bisect import bisect_left, bisect_right
from copy import deepcopy
import json
import re
from sqlite3 import Connection

from fields import PLAN_FIELDS, FieldError, parse, week_dates, week_of
import record


def _rows(db: Connection, query: str) -> list[dict]:
    cursor = db.execute(query)
    names = [column[0] for column in cursor.description]
    return [dict(zip(names, row, strict=True)) for row in cursor]


def _empty() -> dict:
    return {"original": [], "added": [], "changes": [], "active": [], "outgoing": []}


def load_changes(db: Connection) -> dict[str, list[dict]]:
    """Map each revised commitment to its agreed changes, oldest first."""
    found = {}
    for key, fields in db.execute("SELECT planned_id, fields FROM changes ORDER BY seq"):
        found.setdefault(key, []).append(json.loads(fields))
    return found


def last_week(origin: str, changes: list[dict]) -> str:
    # Opening the day leaves the last agreed week in effect.
    days = [change["date"] for change in changes if change.get("date")]
    return week_of(days[-1]) if days else origin


class PlanningHistory:
    def __init__(self, db: Connection):
        self._views = {}
        self._current = {}
        self._destinations = {}
        self._completed = {}
        self._activities = {}
        self._commitments = {}  # Everything a week's version covers about each one.
        self._declined = {}
        links = _rows(db, "SELECT * FROM links")
        self._links = {link["planned_id"]: link for link in links}
        self._linked = {link["activity_id"]: link for link in links}
        for row in _rows(db, "SELECT * FROM completed ORDER BY rowid"):
            activity = {name: value for name, value in row.items() if value is not None or name == "minutes"}
            self._activities[row["id"]] = activity
            self._completed.setdefault(row["date"], []).append(activity)
        for planned_id, activity_id in db.execute("SELECT planned_id, activity_id FROM declined ORDER BY rowid"):
            self._declined.setdefault(planned_id, []).append(activity_id)
        changes = load_changes(db)
        for row in _rows(db, "SELECT * FROM planned ORDER BY week, rowid"):
            self._plan(row, changes.get(row["id"], []))
        reviews = db.execute("SELECT week, complete FROM reviews").fetchall()
        self._reviewed = {week for week, complete in reviews if complete}
        self._days = sorted(self._completed)
        recorded = {week for week, _ in reviews} | {week_of(day) for day in self._days}
        self.weeks: tuple[str, ...] = tuple(sorted(self._views.keys() | recorded))

    def _plan(self, row, changes):
        key, origin = row["id"], row["week"]
        self._commitments[key] = [row, changes, self._links.get(key), self._declined.get(key, [])]
        original = {"id": key} | {name: row[name] for name in PLAN_FIELDS if name != "fallback"}
        if row["fallback"] is not None:
            original["fallback"] = json.loads(row["fallback"])
        effective = deepcopy(original)
        for change in changes:
            effective |= change
        destination = last_week(origin, changes)
        self._destinations[key] = destination
        self._current[key] = effective | {"skipped": bool(row["skipped"])}

        source = self._views.setdefault(origin, _empty())
        target = self._views.setdefault(destination, _empty())
        source["added" if row["added"] else "original"].append(original)
        revisions = [{"id": key} | change for change in changes]
        source["changes"].extend(revisions)
        if destination != origin:
            source["outgoing"].append(effective)
            target["changes"].extend(revisions)
        target["active"].append(effective)

    def started_by(self, week: str) -> bool:
        return bool(self.weeks) and self.weeks[0] <= week

    def reviewed(self, week: str) -> bool:
        return week in self._reviewed

    def view(self, week: str) -> dict:
        version = self.version(week)
        return deepcopy(self._views.get(week) or _empty()) | {"version": version}

    def version(self, week: str) -> str:
        """Cover the commitments originating from or active in the week, and the activities completed in it."""
        activities = [[item, self._linked.get(item["id"])] for item in self.completed(*week_dates(week))]
        view = self._views.get(week) or _empty()
        planned = sorted({item["id"] for name in ("original", "added", "active") for item in view[name]})
        return record.version([[self._commitments[key] for key in planned], activities])

    def check(self, versions: dict, required: set[str]) -> None:
        """Reject a proposal that omits an affected week, or whose facts have changed."""
        if not isinstance(versions, dict) or required - versions.keys():
            raise FieldError("versions")
        for week, version in versions.items():
            parse("versions", week_dates, week)
            if not isinstance(version, str) or not re.fullmatch("[0-9a-f]{64}", version):
                raise FieldError("versions")
        if any(self.version(week) != version for week, version in versions.items()):
            raise record.RecordError("conflict")

    def current(self, planned_id: str) -> dict:
        if planned_id not in self._current:
            raise FieldError("planned_id")
        return deepcopy(self._current[planned_id])

    def destination(self, planned_id: str) -> str:
        if planned_id not in self._destinations:
            raise FieldError("planned_id")
        return self._destinations[planned_id]

    def link(self, planned_id: str) -> dict | None:
        """Return the linked activity with the basis of an attempt or the approved facts of a substitution."""
        link = self._links.get(planned_id)
        if link is None:
            return None
        name = "approved" if link["basis"] is None else "basis"
        return {"activity": deepcopy(self._activities[link["activity_id"]]), name: link[name]}

    def linked_to(self, activity_id: str) -> str | None:
        """Return the commitment linked to an activity by attempt or substitution."""
        link = self._linked.get(activity_id)
        return link and link["planned_id"]

    def declined(self, planned_id: str) -> list[str]:
        return list(self._declined.get(planned_id, []))

    def completed(self, start: str, end: str) -> list[dict]:
        days = self._days[bisect_left(self._days, start):bisect_right(self._days, end)]
        return [deepcopy(item) for day in days for item in self._completed[day]]
