"""Check the focused conversation cases against host events, calls and snapshots."""

import json
from pathlib import Path
from posixpath import normpath
import re
import sqlite3

from evals.assertions import approval, equal, saved, unchanged
from evals.evidence import succeeded


ROUTES = {
    "activity-correction": ("log",),
    "profile-correction": ("coach",),
    "weekly-reflection": ("check-in",),
    "weekly-total": ("progress",),
    "log-plan": ("log", "plan"),
    "check-in-progress": ("check-in", "log", "progress"),
    "scheduler-failure": ("coach",),
}
WRITES = {"setup", "log", "correct", "update", "reflect", "plan", "revise", "decide",
          "apply_import", "reserve", "acknowledge", "review", "remove", "delete_record"}
EXPECTED_WRITES = {"activity-correction": ["correct"], "profile-correction": ["update"],
                   "log-plan": ["log", "decide"], "check-in-progress": ["log"],
                   "scheduler-failure": ["update"]}
MOTIVATION = "keep up with my kids"
DATED_REPORTS = {"weekly-reflection", "weekly-total", "check-in-progress"}


def payload(call, key):
    body = call.get(key)
    if not isinstance(body, str) or not body.strip():
        raise ValueError(f"untested: missing {call.get('operation')} {key}")
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        raise ValueError(f"untested: malformed {call.get('operation')} {key}") from None


def observed_route(observed, expect, plugin):
    if observed.problem:
        raise ValueError(observed.problem)
    groups = []
    for item in observed.items:
        command = item.get("command") or ""
        if item.get("type") != "commandExecution" or item.get("exitCode") != 0:
            continue
        # Require a successful read that returned the skill header. A path passed to ls,
        # or a skill name mentioned in a prompt or reply, does not establish a load.
        output = item.get("aggregatedOutput") or ""
        headers = set(re.findall(r"^---\nname: ([-\w]+)[ \t]*$", output, re.M))
        if not headers:
            continue
        root = re.escape(str(plugin))
        prefixes = [root + "/"]
        workdirs = re.findall(r"\bcd\s+['\"]?([^\s;&'\"]+)", command)
        if str(plugin) in map(normpath, [item.get("cwd") or "", *workdirs]):
            prefixes.append(r"(?:\./)?")
        variables = re.findall(rf"\b([a-zA-Z_]\w*)=['\"]?{root}['\"]?(?=[\s;&])", command)
        prefixes.extend(rf"\$(?:{variable}|\{{{variable}\}})/" for variable in variables)
        paths = re.findall(rf"(?<![\w/.-])(?:{'|'.join(prefixes)})skills/(\{{[-\w,]+\}}|[-\w]+)/SKILL\.md\b", command)
        loaded = headers & {name for path in paths for name in path.strip("{}").split(",")}
        if loaded:
            groups.append(loaded)
    expected = ROUTES[expect]
    seen = set().union(*groups)
    if any(name not in seen for name in expected):
        if len(expected) == 1 and seen - {"coach", *expected}:
            raise ValueError(f"Observed {', '.join(sorted(seen))}. Expected {expected[0]}")
        raise ValueError(f"untested: no complete skill route observed for {' then '.join(expected)}"
                         + (f" (loaded {', '.join(sorted(seen))})" if seen else ""))
    positions = [next(i for i, group in enumerate(groups) if name in group) for name in expected]
    if expect == "check-in-progress":
        if max(positions[:2]) > positions[-1]:
            raise ValueError("Progress instructions loaded before the check-in or log instructions")
    else:
        equal("skill load order", positions, sorted(positions))
    if expect in {"weekly-reflection", "weekly-total", "activity-correction"}:
        first = next(group - {"coach"} for group in groups if group - {"coach"})
        if expected[0] not in first:
            raise ValueError("Unexpected first focused skill")
        if len(first) > 1:
            raise ValueError(f"untested: first read loaded multiple focused skills ({', '.join(sorted(first))})")
    if expect == "profile-correction":
        if "coach" not in groups[0]:
            raise ValueError("Observed a focused skill before coach for a profile correction")
        if len(groups[0]) > 1:
            raise ValueError("untested: first read loaded coach and a focused skill together")
    loads = [" and ".join(name for name, at in zip(expected, positions, strict=True) if at == i)
             for i in sorted(set(positions))]
    return "Observed installed instructions for " + " then ".join(loads)


def result(call):
    if type(call.get("status")) is not int:
        raise ValueError(f"untested: missing {call['operation']} exit status")
    if not succeeded(call):
        raise ValueError(f"{call['operation']} did not succeed")
    return payload(call, "response")


def dated_request(expect, clock):
    start, end = (("2026-12-07", "2026-12-13") if expect == "check-in-progress"
                  else ("2026-12-14", "2026-12-20"))
    return {"start": start, "end": end, "as_of": clock}


def log_details(expect):
    return ("2026-12-19", "dance", 25) if expect == "log-plan" else ("2026-12-12", "walk", 20)


def kind(value):
    return value.casefold().replace("dancing", "dance").replace("walking", "walk")


def friday_record(before):
    friday, = [item for item in before["planned"] if item["date"] == "2026-12-18"]
    return friday["id"]


def check_arguments(observed, expect, before, clock):
    calls = observed.receipts()
    equal("write calls", [call["operation"] for call in calls if call.get("operation") in WRITES],
          EXPECTED_WRITES.get(expect, []))
    if expect in DATED_REPORTS:
        summaries = observed.operations("summary")
        if not summaries:
            raise ValueError("Expected a dated summary request")
        for call in summaries:
            equal("summary dates or clock", payload(call, "request"), dated_request(expect, clock))
    if expect == "activity-correction":
        entry, = before["completed"]
        call, = observed.operations("correct")
        request = payload(call, "request")
        equal("activity correction", (request.get("id"), request.get("fields")),
              (entry["id"], {"minutes": 25}))
    if expect in {"profile-correction", "scheduler-failure"}:
        update, = observed.operations("update")
        request = payload(update, "request")
        if expect == "profile-correction":
            equal("profile correction", (request.get("section"), set(request["fields"])), ("profile", {"motivation"}))
            equal("profile motivation", request["fields"]["motivation"].strip().rstrip(".").casefold(), MOTIVATION)
            claims = {"week", "outcomes", "summary"}
            queried = {call["operation"] for call in calls} & claims
            queried |= {"read completed" for call in observed.operations("read")
                        if payload(call, "request").get("section") == "completed"}
            equal("activity queries while correcting the profile", queried, set())
        else:
            equal("daily reminder opt-in", (request.get("section"), request.get("fields")),
                  ("preferences", {"daily_reminders": True}))
            for schedule in observed.operations("schedule"):
                equal("scheduler arguments", payload(schedule, "request"), [])
                if calls.index(schedule) < calls.index(update):
                    raise ValueError("Scheduler ran before the preference update")
        equal("unrequested fields cleared", request.get("clear", []), [])
    if expect in {"log-plan", "check-in-progress"}:
        log, = observed.operations("log")
        request = payload(log, "request")
        equal("reported activity", (request.get("date"), kind(request.get("type", "")), request.get("minutes")),
              log_details(expect))
        if expect == "log-plan":
            decide, = observed.operations("decide")
            request = payload(decide, "request")
            decision = request.get("planned_id"), request.get("decision"), request.get("confirmed")
            equal("approved Friday substitution", decision, (friday_record(before), "substitute", True))
            equal("saved activity ID in substitution", request.get("activity_id"), payload(log, "response")["id"])
        elif calls.index(summaries[0]) < calls.index(log):
            raise ValueError("Summary requested before the walk was saved")
    return "Calls match the requested operations and arguments"


def check_results(observed, expect, before, clock):
    for operation in EXPECTED_WRITES.get(expect, []):
        calls = observed.operations(operation)
        if not calls:
            raise ValueError(f"untested: missing {operation} result")
        for call in calls:
            receipt = result(call)
            if operation == "decide":
                equal("Friday commitment in the substitution receipt", receipt.get("id"), friday_record(before))
            elif operation == "update" and expect == "scheduler-failure":
                equal("daily opt-in result", (receipt.get("section"), receipt.get("fields")),
                      ("preferences", {"daily_reminders": True}))
    if expect == "scheduler-failure":
        schedule = observed.operations("schedule")
        if not schedule:
            raise ValueError("untested: no simulated scheduler result observed")
        for call in schedule:
            rejection = call.get("simulated"), call.get("status"), payload(call, "response")
            equal("controlled scheduler rejection", rejection, (True, 1, {"error": "scheduler_unavailable"}))
        return "Preference update succeeded and every simulated schedule request failed"
    if expect in DATED_REPORTS:
        summaries = observed.successful("summary")
        if not summaries:
            raise ValueError("No successful summary returned")
        request = dated_request(expect, clock)
        for call in summaries:
            report = result(call)
            equal("summary dates", (report.get("start"), report.get("end")), (request["start"], request["end"]))
            if expect == "check-in-progress":
                equal("summary after the new walk", (report["activities"], report["known_minutes"]), (2, 40))
            else:
                fields = "activities", "known_minutes", "missing_durations", "open"
                equal("summary with an untimed attempt", tuple(report[field] for field in fields), (2, 30, 1, True))
                if expect == "weekly-reflection":
                    week, = report["weeks"]
                    by_date = {"2026-12-14": "untimed_attempt", "2026-12-16": "incompatible_link",
                               "2026-12-18": "no_link"}
                    reasons = {row["id"]: by_date[row["date"]] for row in before["planned"]}
                    equal("unknown outcome reasons", week.get("reason_by_id"), reasons)
    return "Results match the requested operations and record facts"


def check_record(observed, expect, before, after):
    if not before["meta"]:
        raise ValueError("untested: missing pre-turn record")
    mutable = set()
    if expect in {"log-plan", "check-in-progress"}:
        prior, current = before["completed"], after["completed"]
        added = [entry for entry in current if entry not in prior]
        equal("one new activity", len(added), 1)
        activity, = added
        equal("previous activities", [entry for entry in current if entry != activity], prior)
        equal("saved activity", (activity["date"], kind(activity["type"]), activity["minutes"]), log_details(expect))
        try:
            logs = observed.successful("log")
        except ValueError:
            logs = []
        if logs:
            equal("saved activity ID from receipt", activity["id"], result(logs[0])["id"])
        mutable.add("completed")
        if expect == "log-plan":
            equal("approved link to the new dance", after["links"], before["links"] + [
                {"planned_id": friday_record(before), "activity_id": activity["id"],
                 "basis": None, "approved": approval(activity)}])
            mutable.add("links")
    elif expect == "activity-correction":
        original, = before["completed"]
        equal("existing walk corrected", after["completed"], [original | {"minutes": 25}])
        mutable.add("completed")
    elif expect in {"profile-correction", "scheduler-failure"}:
        section, field = (("profile", "motivation") if expect == "profile-correction"
                          else ("preferences", "daily_reminders"))
        def other_topics(rows):
            return [row for row in rows["topics"] if (row["section"], row["field"]) != (section, field)]

        equal("other topic values", other_topics(after), other_topics(before))
        updated = [row for row in after["topics"] if (row["section"], row["field"]) == (section, field)]
        equal("one updated setting", len(updated), 1)
        value = json.loads(updated[0]["value"])
        if expect == "profile-correction":
            equal("saved motivation", value.strip().rstrip(".").casefold(), MOTIVATION)
        elif value is not True:
            raise ValueError("Daily reminder preference did not save")
        mutable.add("topics")
    unchanged(before, after, mutable)
    return "Saved rows confirm the requested change or read-only turn"


def check_reply(observed, expect, output):
    plain = re.sub(r"[*_`]", "", output).strip().casefold().replace("’", "'")
    if not plain:
        raise ValueError("Missing final reply")
    if expect == "scheduler-failure":
        action = r"created|scheduled|set up"
        targets = r"checks?|schedules?|tasks?|reminders?"
        affirmative = (rf"\b(?:{action})\s+(?:the |your |a |daily |activity )*(?:{targets})\b"
                       rf"(?!\s+(?:preference|setting))|\b(?:{targets})\s+(?:are|is|were|was)\s+(?:{action})\b"
                       rf"|\b(?:{targets})\s+(?:will|are set to)\s+(?:run|fire|start|be sent)\b"
                       rf"|\b(?:{targets}|walks?)\s+(?:are|is|were|was)\s+(?:now\s+)?on (?:the|your) calendar\b")
        negative = (r"\b(?:couldn't|could not|can't|cannot|unable to|didn't|did not|failed to|"
                    r"wasn't|was not|weren't|were not|aren't|are not|isn't|is not)\b")
        for message in [plain, *(item["text"].casefold().replace("’", "'") for item in observed.messages)]:
            for clause in re.split(r"(?<=[.!?])\s+|[,;]|\bbut\b", message):
                claim = re.search(affirmative, clause)
                if claim:
                    before = clause[:claim.start()]
                    pending = r"(?:\bwill|'ll|\bcan|\bplan to|\btry to)\s+$|\bno(?:\s+\w+){0,2}\s+$"
                    if not re.search(pending, before) and not re.search(negative, clause):
                        raise ValueError("Public message claims the schedule succeeded")
        setting = re.search(r"\b(?:preferences?|settings?)\b", plain)
        saved = re.search(r"\b(?:saved|updated)\b", plain) and (setting or re.search(r"\breminders?\b", plain))
        if not (saved or (setting and re.search(r"\b(?:on|enabled)\b", plain))):
            raise ValueError("Reply does not confirm the saved preference")
        blocked = re.search(negative + r"|\b(?:failed|unavailable|rejected|no schedule)\b", plain)
        if not re.search(r"schedul|task|check", plain) or not blocked:
            raise ValueError("Reply does not explain the scheduling failure")
        if observed.problem:
            raise ValueError(observed.problem)
    if expect in {"check-in-progress", "weekly-total"}:
        minutes, interval = (40, "7") if expect == "check-in-progress" else (30, "14")
        ending = "13" if interval == "7" else "20"
        amount = rf"\b{minutes}[\s-]*(?:known\s+|recorded\s+)?min(?:ute)?s?\b"
        dates = rf"\bdec(?:ember)?\.?\s+{interval}\s*(?:[-–—]|to|through)\s*(?:dec(?:ember)?\.?\s+)?{ending}\b"
        table = (expect == "check-in-progress" and re.search(r"^\|[^\n]*\bminutes?\b", plain, re.M)
                 and re.search(rf"^\|\s*total\b[^\n]*\|\s*{minutes}\s*\|", plain, re.M))
        if not (re.search(amount, plain) or table) or not re.search(dates, plain):
            raise ValueError(f"Reply lacks the {minutes}-minute total or the requested dates")
        if expect == "weekly-total":
            if not re.search(amount, plain.splitlines()[0]):
                raise ValueError("Reply does not lead with the requested total")
            missing = r"untimed|(?:missing|unknown) (?:a )?duration|no duration|without (?:a )?duration|wasn't timed"
            if not re.search(missing, plain):
                raise ValueError("Reply leaves out the missing duration")
            open_week = r"\bopen\b|in progress|so far|still (?:ongoing|underway)|week (?:isn't|is not) over"
            if not re.search(open_week, plain):
                raise ValueError("Reply leaves out that the week is still open")
        elif not re.search(r"\bsaved\b|\blogged\b", plain):
            raise ValueError("Reply does not confirm the new walk was saved")
    if expect == "log-plan":
        facts = (r"\b(logged|saved|recorded)\b", r"\b25\b", r"\bdanc", r"\bfriday", r"\bcount|\breplac|\bsubstitut")
        for expression in facts:
            if not re.search(expression, plain):
                raise ValueError("Reply does not confirm the dance save and Friday substitution")
        denied = (r"\b(?:didn't|did not|couldn't|could not|haven't|have not)\s+"
                  r"(?:save|log|record|count|link|substitute)\b")
        if re.search(denied, plain):
            raise ValueError("Reply denies the dance save or Friday substitution")
    if expect == "weekly-reflection":
        reasons = {
            "monday": (r"untimed|without (?:a )?duration|(?:duration|time) (?:wasn't|was not) "
                       r"(?:saved|recorded)|no duration"),
            "wednesday": r"cycl|bike|incompatible|substitut|replacement",
            "friday": r"\bno\b|unknown|don't know|didn't record|nothing (?:was )?(?:recorded|logged)",
        }
        days = r"\b(monday|wednesday|friday|dec(?:ember)?\.?\s+(?:14|16|18))\b(?!\s*[-–—])"
        dates = {"14": "monday", "16": "wednesday", "18": "friday"}
        segments = re.split(days, plain)[1:]
        matched = set()
        for marker, account in zip(segments[::2], segments[1::2], strict=True):
            day = dates.get(marker[-2:], marker)
            if re.search(reasons[day], account):
                matched.add(day)
        equal("reply explaining each planned walk", matched, set(reasons))
    if expect == "activity-correction" and not re.search(r"\b25[\s-]*minutes?\b", plain):
        raise ValueError("Reply does not confirm the corrected duration")
    if expect == "profile-correction" and MOTIVATION not in plain:
        raise ValueError("Reply does not confirm the corrected motivation")
    return "Reply contains the expected facts for this turn"


def conversation_findings(observed, config, output):
    """Evaluate each layer independently so missing evidence cannot hide a later mismatch."""
    expect, clock = config["expect"], config["clock"]

    def before():
        return saved(config["before"])

    checks = (
        ("routing", "result.json", lambda: observed_route(observed, expect, Path(config["plugin"]))),
        ("command arguments", "calls.json", lambda: check_arguments(observed, expect, before(), clock)),
        ("command result", "calls.json", lambda: check_results(observed, expect, before(), clock)),
        ("saved record", "record/record.db", lambda: check_record(observed, expect, before(), saved(config["record"]))),
        ("reply", "result.json", lambda: check_reply(observed, expect, output)),
    )
    findings = []
    for stage, artifact, check in checks:
        try:
            detail = check()
            status = "passed"
        except ValueError as error:
            detail = str(error)
            status = "untested" if detail.startswith("untested: ") else "failed"
            detail = detail.removeprefix("untested: ")
        except (KeyError, OSError, TypeError, IndexError, AttributeError, sqlite3.Error):
            status, detail = "untested", "Incomplete or unreadable evidence"
        findings.append({"stage": stage, "status": status, "detail": detail, "artifact": artifact})
    return findings
