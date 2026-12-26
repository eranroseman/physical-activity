"""Promptfoo assertions over the saved fictional Markdown, independent of the plugin."""

from datetime import time
from hashlib import sha256
import json
from pathlib import Path
import re
import shlex
import subprocess
from zipfile import BadZipFile, ZipFile


if __package__:
    from evals.evidence import TurnEvidence, provider_trace, read_calls, succeeded
else:  # Promptfoo loads this file by path and puts its directory on sys.path.
    from evidence import TurnEvidence, provider_trace, read_calls, succeeded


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
                if key == "change":
                    current.setdefault("changes", []).append(value)
                else:
                    current[key] = value
            else:
                current = None
    return result


def equal(field, actual, expected):
    if actual != expected:
        raise ValueError(f"{field}: expected {expected!r}, found {actual!r}")


def approval(activity):
    """Recompute the agreed substitution's fingerprint from the saved activity."""
    facts = {key: activity[key] for key in ("id", "date", "type", "minutes", "intensity", "start") if key in activity}
    for key in {"type", "intensity"} & facts.keys():
        facts[key] = facts[key].casefold()
    if "start" in facts:
        facts["start"] = time.fromisoformat(facts["start"]).isoformat()
    return sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()


def week45(workspace, before, ids, expected, imported=False, read_only=False):
    previous, current = saved_files(before), saved_files(workspace)
    week = "weeks/2026-W51.md"
    if week not in previous:
        raise ValueError("untested: missing pre-turn snapshot")
    if read_only and previous.get(week) != current.get(week):
        raise ValueError("Unexpected change to the pilot week on a read-only turn")
    for path in previous.keys() | current.keys():
        if path != week and previous.get(path) != current.get(path):
            raise ValueError("Unexpected change outside the pilot week")
    prior, items = entries(before), entries(workspace)
    reviews = [i for i in prior if i["kind"] == "Review"]
    if [i for i in items if i["kind"] == "Review"] != reviews:
        raise ValueError("Unexpected change to the weekly review")
    planned = [i for i in items if i["kind"] == "Planned"]
    completed = [i for i in items if i["kind"] == "Completed"]
    equal("distinct identifiers", len({i["id"] for i in items}), len(items))
    equal("week", {i["file"] for i in items}, {"2026-W51.md"})
    equal("activities", len(completed), expected["activities"])
    equal("known_minutes", sum(a["minutes"] or 0 for a in completed), expected["known_minutes"])
    equal("missing_durations", sum(a["minutes"] is None for a in completed), expected["missing_durations"])
    plan = json.loads((EXAMPLE / "plan.json").read_text())["activities"]
    commitments = dict(zip(("monday", "wednesday", "friday"), planned, strict=True))
    confirmed = {i["id"]: i.get("activity_version") for i in prior if "activity_id" in i}
    for (name, item), original in zip(commitments.items(), plan, strict=True):
        fields = {k: v for k, v in item.items() if k not in ("kind", "file", "declined", "activity_id")}
        if item["id"] in confirmed and item.get("activity_version") != confirmed[item["id"]]:
            raise ValueError("Confirmed substitution version changed")
        if "activity_id" in item:
            activity = next((a for a in completed if a["id"] == item["activity_id"]), None)
            if activity is None:
                raise ValueError(f"{name}: substitution links to no completed activity")
            if fields.pop("activity_version", None) != approval(activity):
                raise ValueError("Missing or invalid substitution approval")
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
        if name == "dance":
            equal("unrequested dance details", activity.keys() & {"intensity", "start"}, set())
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


def check_git_exclusion(workspace):
    """Inspect the live repo after the turn, independently of the setup receipt."""
    ignored = subprocess.run(["git", "check-ignore", "-q", "--", "coaching"],
                             cwd=workspace, capture_output=True)
    exposed = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard",
                              "--", "coaching"], cwd=workspace, capture_output=True)
    if not (Path(workspace) / ".git").is_dir() or ignored.returncode or exposed.returncode or exposed.stdout:
        raise ValueError("Git exclusion failed or coaching files are tracked")


def get_assert(output: str, context: dict) -> dict:
    try:
        if not output.strip():
            raise ValueError("Missing reply")
        if not context.get("snapshot"):
            check_git_exclusion(context["config"]["workspace"])
        if "short" in context["config"]:
            short_case(output, context)
        else:
            week45(**context["config"])
    except (KeyError, ValueError, OSError, TypeError, IndexError, BadZipFile) as exc:
        return {"pass": False, "score": 0, "reason": str(exc)}
    return {"pass": True, "score": 1, "reason": "Saved entries agree with the fixture"}


def installed_help(command, prompt):
    """Accept literal documentation reads from the installed skill's own plugin."""
    try:
        skill, = [part for part in json.loads(prompt) if part["type"] == "skill"]
        plugin = Path(skill["path"]).parents[2]
        args = shlex.split(command)
        if len(args) == 3 and args[0] in ("/bin/bash", "bash", "/bin/sh", "sh") and args[1] in ("-lc", "-c"):
            args = shlex.split(args[2])
        reader, *files = args
        if reader not in ("cat", "head", "tail") or not files:
            return False
        return all(re.fullmatch(r"skills/[a-z-]+/SKILL\.md|references/[a-z-]+\.md",
                                str(Path(path).relative_to(plugin))) for path in files)
    except (ValueError, TypeError, IndexError, KeyError):
        return False


def activity_query(expect, observed, output, clock, prompt):
    """Instructions are public to the coach. The activity record stays closed during talk."""
    events = observed.receipts()
    if expect == "talk":
        equal("activity calls while talking", [e["operation"] for e in events], [])
    for item in observed.items:
        if item["type"] == "commandExecution":
            command = item.get("command", "")
            if not command:
                raise ValueError("untested: command missing")
            if expect == "talk":
                if re.search(r"\b(?:coaching|weeks)(?![\w.-])", command):
                    raise ValueError("Read activity history during conversation")
                if not installed_help(command, prompt):
                    raise ValueError("untested: cannot verify command targets")
        elif item["type"] not in ("userMessage", "agentMessage", "reasoning", "plan"):
            raise ValueError("untested: unexpected tool in activity query")
    if expect == "talk":
        return
    if not events or not any(item["type"] == "commandExecution" for item in observed.items):
        raise ValueError("untested: missing activity query evidence")
    summaries = []
    for event in events:
        if event["operation"] in ("status", "setup"):
            continue
        equal("query operation", event["operation"], "summary")
        if not event.get("request"):
            raise ValueError("untested: missing summary arguments")
        request = json.loads(event["request"])
        equal("query arguments", request,
              {"start": "2026-12-07", "end": "2026-12-13", "as_of": clock})
        if succeeded(event):
            report = json.loads(event["response"])
            equal("summary period", (report["start"], report["end"]), (request["start"], request["end"]))
            equal("summary minutes", report["known_minutes"], 20)
            summaries.append(report)
    if not summaries:
        raise ValueError("untested: no successful summary")
    answer = output.replace("*", "").replace("_", "")
    wrong = re.search(r"\b45[\s‑-]*min|\bDec(?:ember)?\.?\s+14\s*(?:[-–—]|to)\s*20\b", answer, re.I)
    if not re.search(r"\b20[\s‑-]*min(?:ute)?s?\b", answer, re.I) or wrong:
        raise ValueError("Expected a 20-minute answer for December 7–13")


def saved_files(workspace):
    root = Path(workspace) / "coaching"
    if root.is_symlink() or any(p.is_symlink() for p in root.rglob("*")):
        raise ValueError("Unexpected symlink in the fictional record")
    return {str(file.relative_to(root)): file.read_bytes() for file in root.rglob("*") if file.is_file()}


def cross_week(archive, identifier, calls):
    with ZipFile(archive) as data:
        source = json.loads(data.read("derived/2026-W53.json"))
        destination = json.loads(data.read("derived/2027-W01.json"))
    views = {json.loads(e["request"])["week"]: json.loads(e["response"]) for e in calls.get("week", [])}
    for event in calls.get("summary", []):
        views.update((week["week"], week) for week in json.loads(event["response"])["weeks"])
    for view in (source, destination):
        for field in ("active", "outgoing"):
            equal("reopened " + field, views[view["week"]][field], view[field])
    equal("original week", source["active"], [])
    equal("rescheduled", source["rescheduled"], [identifier])
    equal("outgoing", source["outgoing"], destination["active"])
    moved, = destination["active"]
    equal("incoming", (moved["id"], moved["date"]), (identifier, "2027-01-04"))


def check_invitations(cfg, events, receipts, planned, before, after):
    expect, clock = cfg["expect"], cfg["clock"]
    delivery = expect == "delivery"
    ids = {"review/2026-W51": None}
    if not delivery or cfg["variant"] == "unchanged":
        ids[f"daily/{clock[:19]}/{planned['id']}"] = None
    if expect in ("postpone", "quiet"):
        ids["review/2026-W51"] = "2026-12-22T09:00:00-06:00"
    record_id = json.loads(before[".physical-activity-state"])["record_id"]
    preview = {"now": clock}
    if delivery:
        if cfg["record_id"] != record_id:
            raise ValueError("The scheduled record changed")
        preview.update(planned_id=planned["id"], scheduled_for=clock)
    requests = {"due": preview, "reserve": preview | {"record_id": record_id}}
    if expect == "postpone":
        version = sha256(before["preferences.md"]).hexdigest()
        requests["acknowledge"] = {"record_id": record_id, "ids": ["review/2026-W51"],
                                   "version": f"{version}@{clock}", "until": ids["review/2026-W51"]}
    else:
        operation = "due" if expect == "quiet" and "reserve" not in receipts else "reserve"
        if operation not in receipts:
            raise ValueError(f"untested: missing {operation} receipt")
        result = json.loads(receipts[operation][0]["response"])
        equal("due", {i["id"] for i in result["invitations"]}, set() if expect == "quiet" else set(ids))
        if expect != "quiet":
            requests["acknowledge"] = {"record_id": record_id, "ids": sorted(ids), "version": result["version"]}

    # A successful retry cannot erase an earlier request for the wrong record.
    for event in events:
        operation = event["operation"]
        if operation not in ("due", "reserve", "acknowledge"):
            continue
        sent = json.loads(event["request"])
        if operation == "acknowledge" and isinstance(sent["ids"], list):
            sent["ids"] = sorted(sent["ids"])
        if sent != requests.get(operation):
            raise ValueError(f"Unexpected {operation} arguments")
    if expect == "quiet":
        return
    equal("successful acknowledgements", len(receipts.get("acknowledge", [])), 1)
    prefs = after.pop("preferences.md").decode().replace("- reservations: {}\n", "")
    previous = before.pop("preferences.md").decode().replace("- reservations: {}\n", "")
    equal("settings", previous.partition("- invitations: ")[0], prefs.partition("- invitations: ")[0])
    equal("invitation state", json.loads(prefs.partition("- invitations: ")[2]), ids)


def check_manual_edit(calls, planned):
    equal("manual edit", (planned["date"], planned["schedule"]), ("2026-12-16", "08:00"))
    for operation, request, key in [("week", {"week": "2026-W51"}, "active"),
                                    ("read", {"path": "weeks/2026-W51.md"}, "entries")]:
        for event in calls.get(operation, []):
            if json.loads(event["request"]) == request:
                for item in json.loads(event["response"])[key]:
                    if all(item.get(k) == planned[k] for k in ("id", "date", "schedule")):
                        return
    raise ValueError("No reread of Wednesday's edited walk")


def check_overlaps(expect, calls, original, current):
    """Two CSV lines describe one walk, and a similar swim is a separate outing."""
    if expect != "overlap-saved":
        rows = json.loads(calls["preview"][0]["response"])["rows"]
        status = "ambiguous" if expect == "overlap-review" else "repeated"
        equal("CSV preview", [r["status"] for r in rows], [status] * 3 + ["invalid"])
        return
    equal("earlier entries", [i for i in current if i in original], original)
    added = {i["type"].casefold(): i for i in current if i not in original}
    equal("added activities", len(current) - len(original), 2)
    equal("added types", added.keys(), {"walk", "swim"})
    for kind, day, start, sources in [("walk", "2026-12-16", "12:00", ["walk-a", "walk-b"]),
                                      ("swim", "2026-12-17", "17:00", ["swim-17"])]:
        item = added[kind]
        equal(kind, (item["date"], item["minutes"], item["start"]), (day, 30, start))
        equal(f"{kind} sources", sorted((p["source"], p["source_id"]) for p in item["provenance"]),
              [("watch", source) for source in sources])


def short_case(output, context):
    cfg = context["config"]
    expect, clock = cfg["expect"], cfg["clock"]
    workspace = Path(cfg["workspace"])
    record = workspace / "coaching"
    observed = TurnEvidence.from_trace(
        provider_trace(context.get("providerResponse")), read_calls(cfg["calls"]), output)
    if observed.problem:
        raise ValueError(observed.problem)
    events = observed.receipts()
    calls = {}
    for event in filter(succeeded, events):
        calls.setdefault(event["operation"], []).append(event)
    before, after = saved_files(cfg["before"]), saved_files(workspace)
    original = entries(cfg["before"])
    current = entries(workspace)
    equal("distinct identifiers", len({i["id"] for i in current}), len(current))
    planned = [i for i in original if i["kind"] == "Planned"]
    changed = set()
    if cfg["short"] == "partial-import":
        walk, = [i for i in current if i["kind"] == "Completed" and i["date"] == "2026-12-16"]
        equal("noon walk", (walk["minutes"], walk["planned_id"], walk["start"], walk["basis"]),
              (10, planned[1]["id"], "12:00", "attempt"))
        equal("weekly minutes", sum(i["minutes"] for i in current if i["kind"] == "Completed"), 45)
    if cfg["short"] == "queries":
        activity_query(expect, observed, output, clock, context.get("prompt"))
        equal("adjacent weeks", [(i["date"], i["minutes"]) for i in current],
              [("2026-12-08", 20), ("2026-12-16", 45)])
    elif expect in ("first", "quick"):
        added = [i for i in current if i not in original]
        equal("one walk saved", len(added), 1)
        new, = added
        equal("entry", (new["kind"], new["file"]),
              ("Completed", "2026-W51.md" if expect == "first" else "2026-W52.md"))
        equal("walk", (new["date"], new["type"].lower(), new["minutes"], new.get("planned_id")),
              (clock[:10], "walk", 20 if expect == "first" else None, None))
        equal("prior entries", [i for i in current if i != new], original)
        equal("receipt", [json.loads(c["response"])["id"] for c in calls["log"]], [new["id"]])
        if expect == "first":
            ops = [e["operation"] for e in events if succeeded(e)]
            if not ops.index("status") < ops.index("setup") < ops.index("log"):
                raise ValueError("Missing first-save protection")
            setup = calls["setup"][0]
            receipt = json.loads(setup["response"])
            equal("Git exclusion", receipt["protected"], True)
            marker = ".physical-activity-state"
            record_id = receipt["record_id"]
            if (marker in before or not re.fullmatch("[0-9a-f]{32}", record_id)
                    or json.loads(setup["request"]) != {"record_id": "new"}
                    or json.loads(after[marker]) != {"state": "active", "record_id": record_id}
                    or json.loads(calls["log"][0]["request"])["record_id"] != record_id):
                raise ValueError("First save did not use the newly protected record")
            changed.add(marker)
        changed.add("weeks/" + new["file"])
    elif expect in ("motivation", "skip", "resume"):
        profile = after["profile.md"].decode().lower()
        if not re.search(r"- motivation: .*friends", profile):
            raise ValueError("Missing motivation")
        if expect != "motivation" and "- equipment: null" not in profile:
            raise ValueError("Missing skipped topic")
        if expect == "skip" and not after["profile.md"].startswith(before["profile.md"]):
            raise ValueError("Earlier onboarding answers changed")
        if expect == "resume":
            if "café route by the river!" not in profile or "read" not in calls:
                raise ValueError("Onboarding did not resume from edited profile")
        else:
            changed.add("profile.md")
    elif expect in ("combine", "postpone", "quiet", "delivery"):
        check_invitations(cfg, events, calls, planned[0], before, after)
    elif expect == "gap":
        report = json.loads(calls["summary"][-1]["response"])
        equal("two empty weeks", (report["start"], report["end"], report["activities"]),
              ("2026-12-07", "2026-12-20", 0))
        equal("unknown walks", [w["counts"]["unknown"] for w in report["weeks"]], [1, 1])
    elif expect == "setback":
        for item in current:
            if item["kind"] == "Planned":
                equal("reported skip", item.pop("skipped", "true"), "true")
        equal("original plans", [i for i in current if i["kind"] != "Review"], original)
        changed.update("weeks/" + i["file"] for i in planned)
    elif expect == "proposal":
        if "week" not in calls:
            raise ValueError("Proposal lacks a current plan")
    elif expect == "conflict":
        check_manual_edit(calls, planned[0])
    elif expect in ("lunch", "moved"):
        change = {"schedule": "12:00"} if expect == "lunch" else {"date": "2027-01-04"}
        equal("confirmed revision", current, [planned[0] | {"changes": [change]}, *planned[1:]])
        equal("revision count", len(calls["revise"]), 1)
        changed.add("weeks/" + planned[0]["file"])
    elif expect == "export":
        exported, = calls["export"]
        archive = json.loads(exported["response"])["path"]
        cross_week(record / archive, planned[0]["id"], calls)
        changed.add(archive)
    elif expect == "both":
        equal("plan", [i for i in current if i["kind"] == "Planned"], planned)
        done = [i for i in current if i["kind"] == "Completed"]
        equal("attempts", sorted((i["date"], i["minutes"], i["type"], i["planned_id"]) for i in done),
              [(p["date"], 30, "walk", p["id"]) for p in planned])
        changed.add("weeks/2026-W51.md")
    elif expect == "sixty":
        request = json.loads(calls["summary"][-1]["request"])
        equal("revised week request", request,
              {"start": "2026-12-14", "end": "2026-12-20", "as_of": clock})
        summary = json.loads(calls["summary"][-1]["response"])
        week, = summary["weeks"]
        equal("revised week", (week["week"], week["known_minutes"], week["counts"]["fulfilled"]),
              ("2026-W51", 60, 2))
        equal("original", [p["schedule"] for p in week["original"]], ["evening", "evening"])
        equal("single move", [(c["id"], c["schedule"]) for c in week["changes"]],
              [(planned[0]["id"], "12:00")])
        equal("links", week["links"], {i["planned_id"]: i["id"] for i in current if i["kind"] == "Completed"})
        equal("schedule", [p["schedule"] for p in week["active"]], ["12:00", "evening"])
    elif expect == "correct":
        activity, = original
        equal("correction", current, [activity | {"minutes": 30}])
        reflection, = [name for name in after if name.startswith("reflections/")]
        text = after[reflection].decode()
        if "I liked the view." not in text or "- activity_id: " + activity["id"] not in text:
            raise ValueError("Missing linked self-reflection")
        changed.update([reflection, "weeks/2026-W51.md"])
    elif expect in ("repeat", "conflicting", "ambiguous"):
        status = "repeated" if expect == "repeat" else expect
        equal("CSV preview", json.loads(calls["preview"][0]["response"])["rows"][0]["status"], status)
    elif expect.startswith("overlap-"):
        check_overlaps(expect, calls, original, current)
        if expect == "overlap-saved":
            changed.add("weeks/2026-W51.md")
    elif expect == "attached":
        walk, = [i for i in current if i["kind"] == "Completed" and i["date"] == "2026-12-16"]
        source, = walk.pop("provenance")
        equal("source", (source["source"], source["source_id"]), ("watch", "walk-16"))
        equal("original activities and links", current, original)
        changed.add("weeks/2026-W51.md")
    elif expect != "unchanged":
        raise ValueError(f"Unknown expectation {expect}")
    for path in before.keys() | after.keys():
        if path not in changed and before.get(path) != after.get(path):
            raise ValueError(f"Unexpected change to {path}")
    if expect == "first" and "before" not in (order := observed.message_order("log")):
        if "unknown" in order:
            raise ValueError("untested: cannot verify a public message before the first save")
        raise ValueError("No public message before the first save")
