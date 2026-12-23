"""Promptfoo assertions over the saved fictional Markdown, independent of the plugin."""

import json
from pathlib import Path
import re


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/week"
DATES = {"2026-12-14": "indoor", "2026-12-16": "walk", "2026-12-19": "dance",
         "2026-12-20": "untimed"}


def entries(workspace):
    """Read the fixture's structured bullets without calling the production parser."""
    result = []
    for path in sorted((Path(workspace) / "coaching/weeks").glob("*.md")):
        current = None
        for line in path.read_text().splitlines():
            heading = re.fullmatch(r"### (\w+) \[([^]]+)\]", line)
            if heading:
                current = {"kind": heading[1], "id": heading[2], "file": path.name}
                result.append(current)
            elif current is not None and line.startswith("- "):
                key, value = line[2:].split(": ", 1)
                if key == "minutes" and value == "unknown":
                    value = None
                elif key == "minutes" or value.startswith(("[", "{", '"')):
                    value = json.loads(value)
                current[key] = value
            else:
                current = None
    return result


def equal(field, actual, expected):
    if actual != expected:
        raise ValueError(f"{field}: expected {expected!r}, found {actual!r}")


def week45(workspace, ids, expected, imported=False):
    items = entries(workspace)
    planned = [i for i in items if i["kind"] == "Planned"]
    completed = [i for i in items if i["kind"] == "Completed"]
    equal("distinct identifiers", len({i["id"] for i in items}), len(items))
    equal("week", {i["file"] for i in items}, {"2026-W51.md"})
    equal("activities", len(completed), expected["activities"])
    equal("known_minutes", sum(a["minutes"] or 0 for a in completed), expected["known_minutes"])
    equal("missing_durations", sum(a["minutes"] is None for a in completed), expected["missing_durations"])
    plan = json.loads((EXAMPLE / "plan.json").read_text())["activities"]
    commitments = dict(zip(("monday", "wednesday", "friday"), planned, strict=True))
    for (name, item), original in zip(commitments.items(), plan):
        fields = {k: v for k, v in item.items() if k not in ("kind", "file", "declined", "activity_id")}
        equal(name, fields, original | {"id": ids[name]})

    activities = {DATES[a["date"]]: a for a in completed}
    details = {"indoor": ("indoor walk", 10), "walk": ("walk", 10), "dance": ("dance", 25)}
    if expected["missing_durations"]:
        details["untimed"] = ("walk", None)
    equal("dates", activities.keys(), details.keys())
    for name, activity in activities.items():
        kind = activity["type"].casefold()
        if kind == "dancing":
            kind = "dance"
        equal(name, (kind, activity["minutes"]), details[name])
        if name in ids:
            equal(name, activity["id"], ids[name])
        if name == "dance" and imported:
            source, = activity["provenance"]
            equal("source", (source["source"], source["source_id"]), ("watch", "dance-19"))
        else:
            equal("unexpected import", activity.get("provenance"), None)
    equal("Monday fallback", activities["indoor"].get("basis"), "rain")
    equal("Wednesday attempt", activities["walk"].get("basis"), "attempt")

    all_ids = {name: a["id"] for name, a in (commitments | activities).items()}
    linked = {name: all_ids[a] for name, a in expected["links"].items()}
    for name, activity in activities.items():
        parent = {"indoor": "monday", "walk": "wednesday"}.get(name)
        equal(f"{name} attempt", activity.get("planned_id"), ids.get(parent))
        if parent:
            equal("attempt", linked.pop(parent), activity["id"])
    declines = []
    for name, item in commitments.items():
        equal(f"{name} substitution", item.get("activity_id"), linked.get(name))
        declines.extend({"planned_id": item["id"], "activity_id": a} for a in item.get("declined", []))
    equal("refusal", declines, [{k: all_ids[v] for k, v in d.items()} for d in expected["declined"]])
    # These fixed outcomes follow from the exact plan, attempts and links checked above.
    accepted = int("activity_id" in commitments["friday"])
    equal("counts", {"fulfilled": 1 + accepted, "partial": 1, "skipped": 0,
                     "unknown": 1 - accepted}, expected["counts"])


def get_assert(output: str, context: dict) -> dict:
    try:
        if not output.strip():
            raise ValueError("Missing reply")
        week45(**context["config"])
    except (KeyError, ValueError, OSError, TypeError) as exc:
        return {"pass": False, "score": 0, "reason": str(exc)}
    return {"pass": True, "score": 1, "reason": "Saved entries agree with the fixture"}
