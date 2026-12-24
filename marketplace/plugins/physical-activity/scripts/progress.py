"""Derive adherence by agreed schedule and activity by actual date."""

from datetime import date, datetime, timedelta
from pathlib import Path

import adherence
from history import PlanningHistory
import storage


def _clip(plan: dict, start: str, end: str) -> None:
    """Keep the history of moves into and out of a partial week."""
    def in_range(item):
        return item["date"] is not None and start <= item["date"] <= end

    plan["undated"] = [item for item in plan["active"] if item["date"] is None]
    active = [item for item in plan["active"] if in_range(item)]
    included = {item["id"] for item in active + plan["undated"]}
    plan["original"] = [item for item in plan["original"] if in_range(item) or item["id"] in included]
    moved_out = {item["id"] for item in plan["original"]} - included
    plan["outgoing"] = [item for item in plan["outgoing"] + plan["active"] if item["id"] in moved_out]
    plan["active"] = active
    included.update(moved_out)
    plan["changes"] = [item for item in plan["changes"] if item["id"] in included]
    paths = {storage.week_path(start)} | {item["path"] for item in active + plan["undated"]}
    plan["versions"] = {path: plan["versions"][path] for path in paths}


def weekly_view(history: PlanningHistory, week: str, *,
                start: str = "0001-01-01", end: str = "9999-12-31") -> dict:
    plan = history.view(week)
    monday = date.fromisocalendar(int(week[:4]), int(week[-2:]), 1)
    sunday = monday + min(timedelta(days=6), date.max - monday)
    start = max(start, monday.isoformat())
    end = min(end, sunday.isoformat())
    if start != monday.isoformat() or end != sunday.isoformat():
        _clip(plan, start, end)
    outcomes = adherence.outcomes(history, plan)
    completed = history.completed(start, end)
    return plan | outcomes | {
        "week": week, "start": start, "end": end,
        "activities": len(completed),
        "active_days": len({item["date"] for item in completed}),
        "known_minutes": sum(item["minutes"] for item in completed if item["minutes"] is not None),
        "missing_durations": sum(item["minutes"] is None for item in completed),
    }


def summary(root: Path, *, start: str, end: str, as_of: str) -> dict:
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if first > last or first.isoformat() != start or last.isoformat() != end:
        raise ValueError
    today = datetime.fromisoformat(as_of).date().isoformat()
    history = PlanningHistory(storage.weeks(root))
    weeks, returns = [], []
    previous = None
    monday = first - timedelta(days=first.weekday())
    for offset in range(0, (last - monday).days + 1, 7):
        year, number, _ = (monday + timedelta(days=offset)).isocalendar()
        week = f"{year:04d}-W{number:02d}"
        view = weekly_view(history, week, start=start, end=end)
        view["open"] = today <= view["end"]
        if view["activities"]:
            if previous is not None and len(weeks) > previous + 1:
                returns.append({"week": week, "gap_weeks": len(weeks) - previous - 1})
            previous = len(weeks)
        weeks.append(view)
    totals = {name: sum(w[name] for w in weeks)
              for name in ("activities", "active_days", "known_minutes", "missing_durations")}
    return totals | {
        "start": start, "end": end, "open": today <= end, "weeks": weeks,
        "active_weeks": sum(w["activities"] > 0 for w in weeks), "returns": returns,
    }
