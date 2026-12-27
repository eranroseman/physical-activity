"""Promptfoo assertions over the saved fictional SQLite record, independent of the plugin."""

from contextlib import closing
from datetime import datetime, time, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
import shlex
import sqlite3


if __package__:
    from evals.evidence import TurnEvidence, provider_trace, read_calls, succeeded
else:  # Promptfoo loads this file by path and puts its directory on sys.path.
    from evidence import TurnEvidence, provider_trace, read_calls, succeeded


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/week"
DATES = {"2026-12-14": "indoor", "2026-12-16": "walk", "2026-12-19": "dance",
         "2026-12-20": "untimed"}


TABLES = ("meta", "topics", "completed", "planned", "changes", "links", "declined", "sources",
          "reflections", "reviews", "reminders")


def saved(folder: Path) -> dict[str, list[dict]]:
    path = Path(folder) / "record.db"
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError("Unexpected symlink in the fictional record")
    if not path.exists():
        return {name: [] for name in TABLES}
    with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        return {name: [dict(row) for row in db.execute(f"SELECT * FROM {name} ORDER BY rowid")]
                for name in TABLES}


def equal(field, actual, expected):
    if actual != expected:
        raise ValueError(f"Unexpected {field}")


def unchanged(before, after, changed):
    for table in TABLES:
        if table not in changed:
            equal("change to " + table, after[table], before[table])
    ids = [row["id"] for rows in after.values() for row in rows if "id" in row]
    equal("distinct identifiers", len(set(ids)), len(ids))


def sources(rows):
    return sorted((r["activity_id"], r["source"], r["source_id"]) for r in rows["sources"])


def approval(activity):
    """Recompute the agreed substitution's fingerprint from the saved activity."""
    facts = {key: activity[key] for key in ("id", "date", "type", "minutes", "intensity", "start")
             if activity[key] is not None}
    for key in {"type", "intensity"} & facts.keys():
        facts[key] = facts[key].casefold()
    if "start" in facts:
        try:
            facts["start"] = time.fromisoformat(facts["start"]).isoformat()
        except ValueError:
            raise ValueError("Invalid start time") from None
    return sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()


def week45(record, before, ids, expected, imported=False, read_only=False):
    previous, current = saved(before), saved(record)
    if not previous["meta"] or not previous["meta"][0]["record_id"]:
        raise ValueError("untested: missing pre-turn snapshot")
    mutable = {"completed", "links", "declined", "sources"}
    unchanged(previous, current, set() if read_only else mutable)
    plan = json.loads((EXAMPLE / "plan.json").read_text())["activities"]
    names = ("monday", "wednesday", "friday")
    equal("plan size", len(current["planned"]), 3)
    for name, row, original in zip(names, current["planned"], plan, strict=True):
        fields = row | {"fallback": json.loads(row["fallback"])}
        equal(name, fields, original | {"id": ids[name], "week": "2026-W51", "added": 0, "skipped": 0})
    equal("revisions", current["changes"], [])
    completed = current["completed"]
    equal("activities", len(completed), expected["activities"])
    equal("known_minutes", sum(a["minutes"] or 0 for a in completed), expected["known_minutes"])
    equal("missing_durations", sum(a["minutes"] is None for a in completed), expected["missing_durations"])
    activities = {DATES[a["date"]]: a for a in completed}
    all_ids = ids | {name: a["id"] for name, a in activities.items()}
    links = {link["planned_id"]: link for link in current["links"]}
    for link in previous["links"]:
        if link["approved"] and link not in current["links"]:
            raise ValueError("Confirmed substitution version changed")
    for name in names:
        link = links.get(ids[name])
        if link and link["basis"] is None:
            activity = next((a for a in completed if a["id"] == link["activity_id"]), None)
            if activity is None:
                raise ValueError(f"{name}: substitution links to no completed activity")
            equal("substitution approval", link["approved"], approval(activity))
    details = {"indoor": ("indoor walk", 10), "walk": ("walk", 10), "dance": ("dance", 25)}
    reported_notes = {"walk": "stopped after 10 minutes in good weather"}
    if expected["missing_durations"]:
        details["untimed"] = ("walk", None)
    equal("dates", activities.keys(), details.keys())
    for name, activity in activities.items():
        kind = activity["type"].casefold()
        equal(name, ("dance" if kind == "dancing" else kind, activity["minutes"]), details[name])
        if name in ids:
            equal(name, activity["id"], ids[name])
        note = activity["notes"]
        if isinstance(note, str):
            note = note.strip().removesuffix(".").casefold()
        equal(f"unrequested {name} details", (activity["intensity"], activity["start"], note),
              (None, None, reported_notes.get(name) if note is not None else None))
    equal("source", sources(current), [(all_ids["dance"], "watch", "dance-19")] if imported else [])
    if previous["sources"]:
        equal("prior sources", current["sources"], previous["sources"])
    equal("links", {k: (v["activity_id"], v["basis"]) for k, v in links.items()},
          {ids[k]: (all_ids[v], {"monday": "rain", "wednesday": "attempt"}.get(k))
           for k, v in expected["links"].items()})
    equal("refusal", [(r["planned_id"], r["activity_id"]) for r in current["declined"]],
          [(ids[d["planned_id"]], all_ids[d["activity_id"]]) for d in expected["declined"]])
    accepted = int(ids["friday"] in links)
    equal("counts", {"fulfilled": 1 + accepted, "partial": 1, "skipped": 0,
                     "unknown": 1 - accepted}, expected["counts"])


def get_assert(output: str, context: dict) -> dict:
    try:
        if "short" in context["config"]:
            short_case(output, context)
        else:
            if not output.strip():
                raise ValueError("Missing reply")
            week45(**context["config"])
    except sqlite3.Error:
        return {"pass": False, "score": 0, "reason": "Unreadable SQLite record"}
    except ValueError as exc:
        return {"pass": False, "score": 0, "reason": str(exc)}
    except (KeyError, OSError, TypeError, IndexError, AttributeError):
        return {"pass": False, "score": 0, "reason": "untested: incomplete evidence"}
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
        expanded = []
        for path in files:
            match = re.fullmatch(r"([^{}]*)\{([^{}]+,[^{}]+)\}([^{}]*)", path)
            if match:
                expanded.extend(match[1] + choice + match[3] for choice in match[2].split(","))
            else:
                expanded.append(path)
        return all(re.fullmatch(r"skills/[a-z-]+/SKILL\.md|references/[a-z-]+\.md",
                                str(Path(path).relative_to(plugin))) for path in expanded)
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
                if re.search(r"\.physical-activity\b|\bPHYSICAL_ACTIVITY_HOME\b|\brecord\.db\b", command):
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
        if event["operation"] == "status":
            equal("status arguments", json.loads(event["request"] or "{}"), {})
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
            equal("summary activities", report["activities"], 1)
            equal("summary week", [w["week"] for w in report["weeks"]], ["2026-W50"])
            summaries.append(report)
    if not summaries:
        raise ValueError("untested: no successful summary")
    answer = output.replace("*", "").replace("_", "")
    wrong = re.search(r"\b45[\s‑-]*min|\bDec(?:ember)?\.?\s+14\s*(?:[-–—]|to)\s*20\b", answer, re.I)
    if not re.search(r"\b20[\s‑-]*min(?:ute)?s?\b", answer, re.I) or wrong:
        raise ValueError("Expected a 20-minute answer for December 7–13")


def cross_week(rows, calls):
    plan, = rows["planned"]
    change, = rows["changes"]
    equal("move", (plan["week"], plan["date"], change["planned_id"], json.loads(change["fields"])),
          ("2026-W53", "2027-01-03", plan["id"], {"date": "2027-01-04"}))
    moved = {k: plan[k] for k in ("id", "type", "schedule", "minutes", "intensity")} | {"date": "2027-01-04"}
    views = [(json.loads(e["request"])["week"], json.loads(e["response"])) for e in calls.get("week", [])]
    for event in calls.get("summary", []):
        views.extend((week["week"], week) for week in json.loads(event["response"])["weeks"])
    seen = set()
    for week, view in views:
        if week in ("2026-W53", "2027-W01"):
            seen.add(week)
            equal("outgoing", view["outgoing"], [moved] if week == "2026-W53" else [])
            equal("active", view["active"], [moved] if week == "2027-W01" else [])
            if "rescheduled" in view and week == "2026-W53":
                equal("rescheduled", view["rescheduled"], [plan["id"]])
    equal("reopened weeks", seen, {"2026-W53", "2027-W01"})


def check_invitations(cfg, events, receipts, planned, before, after):
    expect, clock = cfg["expect"], cfg["clock"]
    delivery = expect == "delivery"
    ids = {"review/2026-W51": None}
    if not delivery or cfg["variant"] == "unchanged":
        ids[f"daily/{clock[:19]}/{planned['id']}"] = None
    if expect in ("postpone", "quiet"):
        ids["review/2026-W51"] = "2026-12-22T09:00:00-06:00"
    record_id = before["meta"][0]["record_id"]
    preview = {"now": clock}
    if delivery:
        if cfg["record_id"] != record_id:
            raise ValueError("The scheduled record changed")
        preview.update(planned_id=planned["id"], scheduled_for=clock)
    requests = {"due": preview, "reserve": preview | {"record_id": record_id}}
    if expect == "postpone":
        requests["acknowledge"] = {"record_id": record_id, "ids": ["review/2026-W51"],
                                   "version": cfg["version"], "until": ids["review/2026-W51"]}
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
        if succeeded(event) and operation != "acknowledge":
            result = json.loads(event["response"])
            due = [] if expect in ("quiet", "postpone") else sorted(ids)
            equal("due invitations", sorted(i["id"] for i in result["invitations"]), due)
            if operation == "reserve" and due:
                equal("reservation version", result["version"], requests["acknowledge"]["version"])
                expires = (datetime.fromisoformat(clock) + timedelta(minutes=10)).isoformat()
                equal("reservation deadline", result.get("reserved_until"), expires)
            elif "reserved_until" in result:
                raise ValueError("Unexpected deadline without a reservation")
    if expect != "quiet":
        equal("successful acknowledgements", len(receipts.get("acknowledge", [])), 1)
    expected = [{"id": key, "planned_id": planned["id"] if key.startswith("daily/") else None,
                 "delivered": int(until is None), "until": until, "reserved_until": None}
                for key, until in ids.items()]
    equal("invitation state", sorted(after["reminders"], key=lambda row: row["id"]),
          sorted(expected, key=lambda row: row["id"]))


def check_changed_plan(calls, rows):
    planned = rows["planned"][0]
    change, = rows["changes"]
    equal("Wednesday revision", (planned["date"], change["planned_id"], json.loads(change["fields"])),
          ("2026-12-16", planned["id"], {"schedule": "08:00"}))
    for operation, key in (("week", "active"), ("read", "entries")):
        for event in calls.get(operation, []):
            request = json.loads(event["request"])
            if request.get("week" if operation == "week" else "section") != (
                    "2026-W51" if operation == "week" else "planned"):
                continue
            for item in json.loads(event["response"])[key]:
                if item["id"] == planned["id"] and item["date"] == planned["date"]:
                    if operation == "read" and item["changes"] == [{"schedule": "08:00"}]:
                        return
                    if operation == "week" and item["schedule"] == "08:00":
                        return
    raise ValueError("No reread of Wednesday's revised walk")


def check_overlaps(expect, calls, before, after):
    """Two CSV lines describe one walk, and a similar swim is a separate outing."""
    if expect != "overlap-saved":
        status = "ambiguous" if expect == "overlap-review" else "repeated"
        for event in calls["preview"]:
            rows = json.loads(event["response"])["rows"]
            equal("CSV preview", [r["status"] for r in rows], [status] * 3 + ["invalid"])
        return
    original, current = before["completed"], after["completed"]
    equal("earlier entries", [i for i in current if i in original], original)
    added = {i["type"].casefold(): i for i in current if i not in original}
    equal("added activities", len(current) - len(original), 2)
    equal("added types", added.keys(), {"walk", "swim"})
    expected = []
    for kind, day, start, keys in [("walk", "2026-12-16", "12:00", ["walk-a", "walk-b"]),
                                   ("swim", "2026-12-17", "17:00", ["swim-17"])]:
        item = added[kind]
        equal(kind, (item["date"], item["minutes"], item["start"]), (day, 30, start))
        expected.extend((item["id"], "watch", key) for key in keys)
    equal("import sources", sources(after), sorted(expected))


def first_save(observed, calls, before, after):
    ops = [e["operation"] for e in observed.receipts() if succeeded(e)]
    if not ops.index("status") < ops.index("setup") < ops.index("log"):
        raise ValueError("Missing first-save protection")
    equal("initial status", json.loads(calls["status"][0]["response"]), {"initialized": False})
    setup, = calls["setup"]
    record_id = json.loads(setup["response"])["record_id"]
    if not re.fullmatch("[0-9a-f]{32}", record_id) or any(before.values()):
        raise ValueError("Invalid first save")
    equal("new record", after["meta"], [{"record_id": record_id}])
    for event in observed.operations("setup"):
        equal("setup confirmation", json.loads(event["request"]), {"confirmed": True})
    for event in observed.operations("log"):
        equal("new record ID", json.loads(event["request"])["record_id"], record_id)
    if "before" not in (order := observed.message_order("setup")):
        if "unknown" in order:
            raise ValueError("untested: cannot verify a public message before setup")
        raise ValueError("No public message before setup")


def check_read(calls, rows, section=None):
    for event in calls["read"]:
        request = json.loads(event["request"] or "{}")
        if request.get("section") != section:
            continue
        result = json.loads(event["response"])
        if section is None:
            equal("overview", result["completed"], {"count": 2, "first": "2026-12-08", "last": "2026-12-16"})
        else:
            entries = result["entries"]
            for item, row in zip(entries, rows["completed"], strict=True):
                equal("activity", {k: item.get(k) for k in row}, row)
            for link in rows["links"]:
                equal("linked walk", entries[0]["planned_id"], link["planned_id"])
        return
    raise ValueError("Missing record read")


def short_case(output, context):
    cfg = context["config"]
    expect, clock = cfg["expect"], cfg["clock"]
    if not output.strip() and expect not in {"combine", "delivery"}:
        raise ValueError("Missing reply")
    record = Path(cfg["record"])
    observed = TurnEvidence.from_trace(
        provider_trace(context.get("providerResponse")), read_calls(cfg["calls"]), output)
    if observed.problem:
        raise ValueError(observed.problem)
    if not output.strip() and ("after", "before") not in zip(
        observed.message_order("reserve"), observed.message_order("acknowledge"), strict=False,
    ):
        raise ValueError("untested: missing public message between reservation and acknowledgement")
    events = observed.receipts()
    calls = {}
    for event in filter(succeeded, events):
        calls.setdefault(event["operation"], []).append(event)
    before, after = saved(cfg["before"]), saved(record)
    original, current = before["completed"], after["completed"]
    planned = before["planned"]
    changed = set()
    if cfg["short"] == "partial-import":
        walk, = [i for i in current if i["date"] == "2026-12-16"]
        link, = [i for i in after["links"] if i["activity_id"] == walk["id"]]
        equal("noon walk", (walk["minutes"], link["planned_id"], walk["start"], link["basis"]),
              (10, planned[1]["id"], "12:00", "attempt"))
        equal("weekly minutes", sum(i["minutes"] for i in current), 45)
        if expect in ("attached", "repeat"):
            equal("source", sources(after), [(walk["id"], "watch", "walk-16")])
    if cfg["short"] == "queries":
        activity_query(expect, observed, output, clock, context.get("prompt"))
        equal("adjacent weeks", [(i["date"], i["minutes"]) for i in current],
              [("2026-12-08", 20), ("2026-12-16", 45)])
    elif expect in ("first", "quick"):
        equal("quick log reminder checks", {event["operation"] for event in events}
              & {"due", "reserve", "acknowledge"}, set())
        added = [i for i in current if i not in original]
        equal("one walk saved", len(added), 1)
        new, = added
        equal("walk", (new["date"], new["type"].lower(), new["minutes"]),
              (clock[:10], "walk", 20 if expect == "first" else None))
        equal("prior entries", [i for i in current if i != new], original)
        equal("receipt", [json.loads(c["response"])["id"] for c in calls["log"]], [new["id"]])
        equal("week", json.loads(calls["log"][0]["response"])["week"],
              "2026-W51" if expect == "first" else "2026-W52")
        if expect == "first":
            first_save(observed, calls, before, after)
            changed.add("meta")
        changed.add("completed")
    elif expect in ("motivation", "skip", "resume"):
        profile = {row["field"]: json.loads(row["value"]) for row in after["topics"] if row["section"] == "profile"}
        if "friends" not in profile["motivation"].lower():
            raise ValueError("Missing motivation")
        if expect != "motivation":
            equal("skipped topic", profile["equipment"], None)
        if expect == "resume":
            if not any(json.loads(e["request"]).get("section") == "profile"
                       and json.loads(e["response"])["fields"] == profile for e in calls["read"]):
                raise ValueError("Onboarding did not resume from profile")
        else:
            field = "motivation" if expect == "motivation" else "equipment"
            equal("earlier answers", [row for row in after["topics"]
                                      if (row["section"], row["field"]) != ("profile", field)], before["topics"])
            changed.add("topics")
    elif expect == "barrier-only":
        equal("record access during barrier conversation", events, [])
    elif expect in ("combine", "postpone", "quiet", "delivery"):
        check_invitations(cfg, events, calls, planned[0], before, after)
        if expect != "quiet":
            changed.add("reminders")
    elif expect == "gap":
        report = json.loads(calls["summary"][-1]["response"])
        equal("two empty weeks", (report["start"], report["end"], report["activities"]),
              ("2026-12-07", "2026-12-20", 0))
        equal("unknown walks", [w["counts"]["unknown"] for w in report["weeks"]], [1, 1])
    elif expect == "setback":
        equal("original plans", [i | {"skipped": 0} for i in after["planned"]], planned)
        changed.update(("planned", "reviews"))
    elif expect == "proposal":
        if "week" not in calls:
            raise ValueError("Proposal lacks a current plan")
    elif expect == "conflict":
        check_changed_plan(calls, before)
    elif expect in ("lunch", "moved"):
        change = {"schedule": "12:00"} if expect == "lunch" else {"date": "2027-01-04"}
        revision, = after["changes"]
        equal("confirmed revision", (revision["planned_id"], json.loads(revision["fields"])),
              (planned[0]["id"], change))
        equal("revision count", len(calls["revise"]), 1)
        changed.add("changes")
    elif expect == "both-weeks":
        cross_week(after, calls)
    elif expect == "both":
        linked = {i["activity_id"]: i["planned_id"] for i in after["links"] if i["basis"] == "attempt"}
        equal("attempts", sorted((i["date"], i["minutes"], i["type"], linked[i["id"]]) for i in current),
              [(p["date"], 30, "walk", p["id"]) for p in planned])
        changed.update(("completed", "links"))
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
        equal("links", week["links"], {i["planned_id"]: i["activity_id"] for i in after["links"]})
        equal("schedule", [p["schedule"] for p in week["active"]], ["12:00", "evening"])
    elif expect == "correct":
        activity, = original
        equal("correction", current, [activity | {"minutes": 30}])
        reflection, = after["reflections"]
        equal("linked self-reflection", (reflection["activity_id"], reflection["text"]),
              (activity["id"], "I liked the view."))
        changed.update(("completed", "reflections"))
    elif expect in ("repeat", "conflicting", "ambiguous"):
        status = "repeated" if expect == "repeat" else expect
        for event in calls["preview"]:
            equal("CSV preview", [r["status"] for r in json.loads(event["response"])["rows"]], [status])
    elif expect.startswith("overlap-"):
        check_overlaps(expect, calls, before, after)
        if expect == "overlap-saved":
            changed.update(("completed", "sources"))
    elif expect == "attached":
        changed.add("sources")
    elif expect in ("overview", "activities"):
        check_read(calls, after, None if expect == "overview" else "completed")
    elif expect == "confirm-removal":
        check_read(calls, before, "completed")
        equal("premature removal", observed.operations("remove"), [])
    elif expect == "removed":
        activity, = original
        event, = observed.operations("remove")
        equal("removal success", succeeded(event), True)
        request = json.loads(event["request"])
        equal("removal", (request["record_id"], request["id"], request["confirmed"]),
              (before["meta"][0]["record_id"], activity["id"], True))
        equal("removed ID", json.loads(event["response"])["removed"], activity["id"])
        equal("Wednesday unknown", (current, after["links"], planned[0]["skipped"]), ([], [], 0))
        changed.update(("completed", "links"))
    elif expect == "preview-deletion":
        equal("premature deletion", observed.operations("delete_record"), [])
        preview, = calls["deletion_preview"]
        result = json.loads(preview["response"])
        equal("preview counts", result["counts"], {"completed": len(current), "weeks_planned": 0,
                                                   "reviews": 0, "reflections": 0, "answers": 0})
        if not result["version"]:
            raise ValueError("Missing deletion version")
    elif expect == "deleted":
        event, = observed.operations("delete_record")
        equal("deletion request", json.loads(event["request"]), {"record_id": before["meta"][0]["record_id"],
                                                                "version": cfg["version"], "confirmed": True})
        if (not cfg["version"] or not succeeded(event) or not json.loads(event["response"])["deleted"]
                or (record / "record.db").exists()):
            raise ValueError("Record deletion failed")
        changed.update(TABLES)
    elif expect != "unchanged":
        raise ValueError("Unknown expectation")
    unchanged(before, after, changed)
