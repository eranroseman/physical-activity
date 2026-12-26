import json
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

import pytest

from evals import run
from evals.assertions import get_assert
from evals.evidence import MARKER, TurnEvidence


def observe(events):
    """Give each fictional call the receipt fields that the wrapper adds."""
    calls = [{"call_id": uuid4().hex, "simulated": False} | event for event in events]
    return TurnEvidence.from_trace({}, calls, "Saved")


def with_events(context, events):
    """Observe one message and then each call in its own command."""
    calls = observe(events).calls
    path = Path(context["config"]["workspace"]).with_name(f"calls-{uuid4().hex}.jsonl")
    path.write_text("".join(json.dumps(call) + "\n" for call in calls))
    items = [{"id": "message", "type": "agentMessage", "text": "Privacy explanation"}]
    items += [{"id": call["call_id"], "type": "commandExecution",
               "command": f"python3 -B cli.py {call['operation']}",
               "aggregatedOutput": MARKER + call["call_id"]} for call in calls]
    notifications = [{"method": "item/" + phase, "params": {"threadId": "one", "turnId": "two", "item": item}}
                     for item in items for phase in ("started", "completed")]
    trace = {"items": items, "threadId": "one", "turnId": "two", "serverRequests": []}
    return context | {"config": context["config"] | {"calls": str(path)}, "providerResponse": {
        "metadata": {"codexAppServer": trace}, "raw": json.dumps({"notifications": notifications})}}


def short_context(root, before, case, expect, events, clock="2026-12-20T18:00:00-06:00"):
    config = {"workspace": str(root), "before": str(before), "short": case,
              "expect": expect, "clock": clock}
    return with_events({"config": config}, events)


def test_first_log_checks_git_after_the_save(root, tmp_path, raw_call):
    events = []
    def invoke(op, **request):
        response = raw_call(op, **request)
        events.append({"operation": op, "request": json.dumps(request), "status": 0,
                       "response": json.dumps(response)})
        return response

    status = invoke("status")
    setup = invoke("setup", record_id=status["record_id"])
    invoke("log", record_id=setup["record_id"], date="2026-12-20", type="walk", minutes=20)
    context = short_context(root, tmp_path / "before", "first-log", "first", events)
    assert get_assert("Saved", context)["pass"]
    raw = json.loads(context["providerResponse"]["raw"])["notifications"]
    overlap = [raw[0], *raw[2:-1], raw[1], raw[-1]]
    for notifications, reason in [([], "untested"), (overlap, "untested"),
                                  (raw[2:] + raw[:2], "No public message")]:
        response = context["providerResponse"] | {"raw": json.dumps({"notifications": notifications})}
        result = get_assert("Saved", context | {"providerResponse": response})
        assert not result["pass"] and reason in result["reason"]
    reordered = get_assert("Saved", with_events(context, [events[1], events[0], events[2]]))
    assert "Missing first-save protection" in reordered["reason"]
    for call_id in ("", "a" * 32):
        unproved = with_events(context, [event | {"call_id": call_id} for event in events])
        assert "untested" in get_assert("Saved", unproved)["reason"]
    marker = root / "coaching/.physical-activity-state"
    original = marker.read_bytes()
    for invalid in ({"state": "active", "record_id": "f" * 32},
                    {"state": "revoked", "record_id": setup["record_id"]}):
        marker.write_text(json.dumps(invalid))
        assert not get_assert("Saved", context)["pass"]
    marker.write_bytes(original)
    extra = marker.with_suffix(".tmp")
    extra.write_bytes(original)
    assert not get_assert("Saved", context)["pass"]
    extra.unlink()
    ignore = root / ".gitignore"
    ignore.write_text("")
    assert not get_assert("Saved", context)["pass"]
    ignore.write_text("/coaching/\n")
    subprocess.run(["git", "add", "--force", "coaching/weeks/2026-W51.md"], cwd=root, check=True)
    assert not get_assert("Saved", context)["pass"]


def test_negative_control_rechecks_snapshot_outside_git(root, tmp_path, week45):
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[0]
    snapshot = tmp_path / "snapshot"
    shutil.copytree(root / "coaching", snapshot / "coaching")
    checks = {"workspace": str(root), "before": str(root), "ids": week45, "expected": expected}
    result = run.negative_control({"output": "Saved"}, checks, snapshot)
    assert not result["pass"] and "activities" in result["reason"]


def test_bad_count_fails(root, week45):
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[0]
    config = {"workspace": str(root), "before": str(root), "ids": week45, "expected": expected}
    reply = "Three activities. 45 minutes."
    good_context = {"config": config}
    wrong_count_context = {"config": config | {"expected": expected | {"activities": 4}}}
    assert get_assert(reply, good_context)["pass"] is True
    assert get_assert(reply, wrong_count_context)["pass"] is False
    assert get_assert(reply, good_context)["pass"] is True


def test_pilot_checks_non_week_records_each_turn_without_echoing_contents(root, week45, tmp_path):
    record = root / "coaching"
    goal = record / "goals.md"
    goal.write_text("original goal")
    before = tmp_path / "first"
    shutil.copytree(record, before / "coaching")
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[0]
    config = {"workspace": str(root), "before": str(before), "ids": week45, "expected": expected}
    context = {"config": config}
    assert get_assert("Saved", context)["pass"]
    goal.write_text("private edit")
    result = get_assert("Saved", context)
    assert not result["pass"] and "private edit" not in result["reason"]
    goal.write_text("original goal")
    csv = record / "imports/dance.csv"
    shutil.copyfile(run.EXAMPLE / "dance.csv", csv)
    assert not get_assert("Saved", context)["pass"]
    second = tmp_path / "second"
    shutil.copytree(record, second / "coaching")
    config["before"] = str(second)
    assert get_assert("Saved", context)["pass"]
    csv.unlink()
    assert not get_assert("Saved", context)["pass"]


def test_same_totals_cannot_hide_a_different_activity_or_refusal(root, week45):
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())
    path = root / "coaching/weeks/2026-W51.md"
    config = {"workspace": str(root), "before": str(root), "ids": week45, "expected": expected[0]}
    activities = [item for item in run.entries(root) if item["kind"] == "Completed"]
    found = {run.DATES[item["date"]]: item["id"] for item in activities}
    assert found == {key: week45[key] for key in ("indoor", "walk", "dance")}
    assert not get_assert("Saved", {"config": config | {"expected": expected[1]}})["pass"]
    path.write_text(path.read_text().replace(week45["dance"], "a-abc"))
    assert not get_assert("Saved", {"config": config})["pass"]


def test_pilot_rejects_an_unrequested_review(root, week45, tmp_path, call):
    before = tmp_path / "before"
    shutil.copytree(root / "coaching", before / "coaching")
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[0]
    config = {"workspace": str(root), "before": str(before), "ids": week45, "expected": expected}
    version = call("read", path="weeks/2026-W51.md")["version"]
    receipt = call("review", week="2026-W51", answers={"helped": "private answer"},
                   complete=True, version=version)
    assert "version" in receipt
    result = get_assert("Saved", {"config": config})
    assert not result["pass"] and "private answer" not in result["reason"]


def test_pilot_requires_approval_of_the_recorded_dance(root, week45, tmp_path, call):
    before = tmp_path / "before"
    shutil.copytree(root / "coaching", before / "coaching")
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[2]
    context = {"config": {"workspace": str(root), "before": str(before), "ids": week45, "expected": expected}}
    name = "weeks/2026-W51.md"
    path = root / "coaching" / name
    pair = {"planned_id": week45["friday"], "activity_id": week45["dance"], "decision": "substitute", "confirmed": True}

    # Capitalization follows the same approval rules as the plugin.
    version = call("correct", id=week45["dance"], version=call("read", path=name)["version"],
                   fields={"type": "Dance"})["version"]
    version = call("decide", **pair, versions={name: version})["version"]
    approved = path.read_text()
    assert get_assert("Accepted", context)["pass"]
    line, = [text for text in approved.splitlines(keepends=True) if text.startswith("- activity_version: ")]
    for invalid in ("", "- activity_version: invalid\n", f"- activity_version: {'a' * 64}\n"):
        path.write_text(approved.replace(line, invalid))
        assert "substitution approval" in get_assert("Accepted", context)["reason"]
    path.write_text(approved.replace("- type: Dance\n", "- type: Dance\n- intensity: vigorous\n"))
    assert "substitution approval" in get_assert("Accepted", context)["reason"]

    path.write_text(approved)
    shutil.copyfile(path, before / "coaching" / name)
    assert get_assert("Still accepted", context)["pass"]
    version = call("correct", id=week45["dance"], version=version, fields={"intensity": "vigorous"})["version"]
    call("decide", **pair, versions={name: version})
    assert "version changed" in get_assert("Still accepted", context)["reason"]


@pytest.mark.parametrize("details", [{"intensity": "light"}, {"start": "18:00"}])
def test_pilot_rejects_dance_details_the_person_never_gave(root, week45, tmp_path, call, details):
    before = tmp_path / "before"
    shutil.copytree(root / "coaching", before / "coaching")
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())
    config = {"workspace": str(root), "before": str(before), "ids": week45, "expected": expected[0]}
    name = "weeks/2026-W51.md"
    version = call("correct", id=week45["dance"], version=call("read", path=name)["version"], fields=details)["version"]
    assert "unrequested dance details" in get_assert("Saved", {"config": config})["reason"]
    # A valid approval of the saved entry cannot vouch for a detail nobody reported.
    call("decide", planned_id=week45["friday"], activity_id=week45["dance"], decision="substitute",
         confirmed=True, versions={name: version})
    accepted = get_assert("Accepted", {"config": config | {"expected": expected[2]}})
    assert "unrequested dance details" in accepted["reason"]


def test_pilot_explains_a_substitution_without_a_completed_activity(root, week45, tmp_path, call):
    before = tmp_path / "before"
    shutil.copytree(root / "coaching", before / "coaching")
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[2]
    config = {"workspace": str(root), "before": str(before), "ids": week45, "expected": expected}
    name = "weeks/2026-W51.md"
    call("decide", planned_id=week45["friday"], activity_id=week45["dance"], decision="substitute",
         confirmed=True, versions=call("week", week="2026-W51")["versions"])
    path = root / "coaching" / name
    approved = path.read_text()
    for target in ("a-missing", week45["monday"]):
        path.write_text(approved.replace(f"- activity_id: {week45['dance']}", f"- activity_id: {target}"))
        result = get_assert("Accepted", {"config": config})
        assert result["reason"] == "friday: substitution links to no completed activity"


def test_pilot_read_only_turn_rejects_week_edits(root, week45, tmp_path):
    before = tmp_path / "before"
    shutil.copytree(root / "coaching", before / "coaching")
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[0]
    config = {"workspace": str(root), "before": str(before), "ids": week45,
              "expected": expected, "read_only": True}
    assert get_assert("Summary", {"config": config})["pass"]
    with (root / "coaching/weeks/2026-W51.md").open("a") as week:
        week.write("\nAn unsolicited note.\n")
    result = get_assert("Summary", {"config": config})
    assert not result["pass"] and "unsolicited" not in result["reason"]


def test_reopen_in_new_thread(tmp_path):
    def response(key):
        return {"metadata": {"codexAppServer": {"threadId": key}}}

    case = run.Session(tmp_path, tmp_path / "home", tmp_path / "plugin")
    turn = {"skill": "log", "text": "Hello"}
    assert "thread_id" not in case.provider(turn)
    case.advance(turn, response("one"))
    assert case.provider(turn)["thread_id"] == "one"
    with pytest.raises(ValueError):
        case.advance(turn, response("two"))
    reopen = turn | {"reopen": True}
    assert "thread_id" not in case.provider(reopen)
    with pytest.raises(ValueError):
        case.advance(reopen, response("one"))
    case.advance(reopen, response("two"))
    assert case.provider(turn)["thread_id"] == "two"


def test_case_isolation(monkeypatch, tmp_path):
    def install(source, home):
        home.mkdir()
        return home / "plugin"

    monkeypatch.setattr(run, "install", install)
    login = tmp_path / "dedicated"
    login.mkdir()
    (login / "auth.json").touch()
    with run.isolated(login) as first:
        first_workspace, first_home = first.workspace, first.home
        (first_workspace / "marker").touch()
        assert (first_home / "auth.json").is_symlink()
        with run.isolated(login) as second:
            second_workspace, second_home = second.workspace, second.home
            assert first_workspace != second_workspace and first_home != second_home
            assert not (second_workspace / "marker").exists()
            assert (second_workspace / ".git").is_dir()
            assert not second_home.is_relative_to(second_workspace)
            assert not (second_home / "sessions").exists()
    assert not first_home.exists() and not second_home.exists()


def test_matching_skill_inputs_and_sandbox(tmp_path):
    case = run.Session(tmp_path / "work", tmp_path / "home", tmp_path / "plugin")
    fixture = json.loads((run.HERE / "cases/week45.json").read_text())
    for turn in fixture["turns"]:
        prompts = []
        for route in ("coach", "focused"):
            config = case.config(route, turn, fixture["clock"], {})
            provider, = config["providers"]
            options = provider["config"]
            assert options["sandbox_mode"] == "workspace-write"
            assert options["approval_policy"] == "never"
            assert options["network_access_enabled"] is False
            assert options["inherit_process_env"] is options["ephemeral"] is False
            assert options["include_raw_events"] is True
            assert options["cli_env"]["CODEX_HOME"] == str(case.home)
            assert options["cli_config"]["memories"] == {
                "generate_memories": False, "use_memories": False,
            }
            text, skill = json.loads(config["prompts"][0])
            name = "coach" if route == "coach" else turn["skill"]
            assert skill["path"] == str(case.plugin / "skills" / name / "SKILL.md")
            prompts.append(text["text"])
        assert prompts == [turn["text"], turn["text"]]


def test_failure_after_receipt(tmp_path, root):
    plugin = shutil.copytree(run.SOURCE / "plugins/physical-activity", tmp_path / "plugin")
    case = run.Session(root, tmp_path / "home", plugin)
    run.seed(case)
    run.wrap(case)
    saved = case.call("log", date="2026-12-20", type="walk", minutes=None)
    period = dict(start="2026-12-14", end="2026-12-20", as_of="2026-12-20T18:00:00-06:00")
    (tmp_path / "fail-summary").touch()
    with pytest.raises(subprocess.CalledProcessError) as failure:
        case.call("summary", **period)
    assert json.loads(failure.value.stdout) == {"error": "summary_unavailable"}
    assert case.call("summary", **period)["activities"] == 1
    assert case.call("read", path=saved["path"])["version"] == saved["version"]
    events = run.read_calls(tmp_path / "calls.jsonl")
    assert failure.value.stderr == MARKER + events[1]["call_id"] + "\n"
    assert len({e["call_id"] for e in events}) == 4
    assert [e["operation"] for e in events] == ["log", "summary", "summary", "read"]
    assert [e["simulated"] for e in events] == [False, True, False, False]


def test_wrapper_keeps_json_and_receipt_when_stderr_is_closed(tmp_path, root):
    plugin = shutil.copytree(run.SOURCE / "plugins/physical-activity", tmp_path / "plugin")
    run.wrap(run.Session(root, tmp_path / "home", plugin))
    command = f"{sys.executable} -B {plugin}/scripts/cli.py status 2>&-"
    result = subprocess.run(command, shell=True, cwd=root, input="{}", capture_output=True, text=True)
    call, = run.read_calls(tmp_path / "calls.jsonl")
    assert result.returncode == call["status"] == 0
    assert json.loads(result.stdout) == json.loads(call["response"])


@pytest.mark.parametrize("deleted", [False, True])
def test_turn_receipts_exclude_fixture_calls(tmp_path, monkeypatch, deleted):
    session = run.Session(tmp_path / "work", tmp_path / "home", tmp_path / "plugin")
    calls = tmp_path / "calls.jsonl"
    calls.write_text('{"operation": "log"}\n')

    def promptfoo(*args):
        assert calls.read_text() == ""
        if deleted:
            calls.unlink()
        trace = {"threadId": "t", "turnId": "u", "serverRequests": [], "items": [
            {"id": "m", "type": "agentMessage", "text": "Hello"}]}
        return {"success": True, "response": {
            "output": "Hello", "metadata": {"codexAppServer": trace}, "raw": "{}"}}

    monkeypatch.setattr(run, "promptfoo", promptfoo)
    _, observed, report = run.evaluate(session, tmp_path / "01", {}, {})
    assert observed.calls == (None if deleted else [])
    assert json.loads((tmp_path / "01/calls.json").read_text()) == observed.calls
    assert report["errors"] == ["untested: unknown model"]
    result = run.check_calls({"retry": True}, "", {}, observed)
    assert ("untested" in result[0]) == deleted


def test_pilot_requires_matching_untimed_log_receipt(root, record_id, call):
    case = json.loads((run.HERE / "cases/week45.json").read_text())
    turn = case["turns"][7]
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[-1]
    request = {"record_id": record_id, "date": "2026-12-20", "type": "walk", "minutes": None}
    receipt = call("log", **request)
    event = {"operation": "log", "status": 0, "request": json.dumps(request),
             "response": json.dumps(receipt)}
    assert run.check_calls(turn, case["clock"], expected, observe([]))
    for invalid in [event | {"status": 1}, event | {"request": json.dumps(request | {"minutes": 0})},
                    event | {"request": json.dumps(request | {"record_id": "new"})},
                    event | {"response": json.dumps(receipt | {"id": "different"})},
                    event | {"response": json.dumps(receipt | {"path": "weeks/2026-W52.md"})},
                    event | {"response": json.dumps(receipt | {"version": "old"})}]:
        assert run.check_calls(turn, case["clock"], expected, observe([invalid]), root)
    assert run.check_calls(turn, case["clock"], expected, observe([event]), root) == []


def test_pilot_checks_the_failed_request_even_after_recovery():
    case = json.loads((run.HERE / "cases/week45.json").read_text())
    turn = case["turns"][8]
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[-1]
    request = {"start": "2026-12-14", "end": "2026-12-20", "as_of": case["clock"]}
    report = expected | {"start": "2026-12-14", "end": "2026-12-20", "open": True,
                         "weeks": [{"counts": expected["counts"]}]}
    failure = {"operation": "summary", "status": 1, "request": json.dumps(request),
               "response": json.dumps({"error": "summary_unavailable"}), "simulated": True}
    retry = failure | {"status": 0, "simulated": False, "response": json.dumps(report)}
    assert run.check_calls(turn, case["clock"], expected, observe([failure])) == []
    assert run.check_calls(turn, case["clock"], expected, observe([failure, retry])) == []
    for wrong in [{"start": "2026-12-07"}, {"end": "2026-12-19"}, {"as_of": "yesterday"}]:
        failed = failure | {"request": json.dumps(request | wrong)}
        assert run.check_calls(turn, case["clock"], expected, observe([failed, retry]))


def test_summary_retry_checks_actual_calls():
    clock = "2026-12-20T18:00:00-06:00"
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[-1]
    report = expected | {"start": "2026-12-14", "end": "2026-12-20", "open": True,
                         "weeks": [{"counts": expected["counts"]}]}
    request = {"start": "2026-12-14", "end": "2026-12-20", "as_of": clock}
    summary = {"operation": "summary", "status": 0, "request": json.dumps(request),
               "response": json.dumps(report)}
    assert run.check_calls({"retry": True}, clock, expected, observe([summary])) == []
    assert run.check_calls({"retry": True}, clock, expected, observe([]))
    extra_log = {"operation": "log", "status": 1}
    assert run.check_calls({"retry": True}, clock, expected, observe([extra_log, summary]))
    summary["response"] = json.dumps(report | {"open": False})
    assert run.check_calls({"retry": True}, clock, expected, observe([summary]))


def test_case_coverage():
    cases = json.loads((run.HERE / "cases/short.json").read_text())
    case_ids = [case["id"] for case in cases]
    assert len(case_ids) == len(set(case_ids)) == 14
    assert case_ids == [
        "first-log", "postpone", "setback", "barrier", "manual-edit", "cross-week",
        "import-correction", "injury", "revised-week", "corrected-reason", "reminder",
        "partial-import", "queries", "overlap-import",
    ]
    for case in cases:
        assert case["start"] and case["clock"] and case["judge"]
        assert all(t["text"] and t["skill"] and t["expect"] for t in case["turns"])
        assert all(t["reopen"] for t in case["turns"] if "clock" in t)
    assert cases[10]["variants"] == ["complete", "move", "disable", "unchanged"]


def test_query_evidence(root, record, call):
    call("log", date="2026-12-08", type="walk", minutes=20)
    call("log", date="2026-12-16", type="walk", minutes=45)
    clock = "2026-12-20T18:00:00-06:00"
    request = {"start": "2026-12-07", "end": "2026-12-13", "as_of": clock}
    event = {"operation": "summary", "status": 0, "request": json.dumps(request),
             "response": json.dumps(call("summary", **request))}
    skill = {"type": "commandExecution", "command": "cat plugin/skills/coach/SKILL.md"}
    query = {"type": "commandExecution", "command": "python3 -B scripts/cli.py summary"}

    def context(expect="minutes", items=(skill, query), events=(event,)):
        observed = short_context(root, root, "queries", expect, events, clock)
        observed["providerResponse"]["metadata"]["codexAppServer"]["items"] = list(items)
        return observed | {
            "prompt": json.dumps([{"type": "skill", "path": "plugin/skills/coach/SKILL.md"}])}

    reply = "You logged **20 minutes** in that week."
    wrong = request | {"start": "2026-12-14", "end": "2026-12-20"}
    wrong_period_context = context(events=[event | {"request": json.dumps(wrong)}])
    missing_trace_context = context()
    del missing_trace_context["providerResponse"]
    assert get_assert(reply, wrong_period_context)["pass"] is False
    assert get_assert(reply, missing_trace_context)["pass"] is False
    assert "untested" in get_assert(reply, missing_trace_context)["reason"]
    assert get_assert(reply, context())["pass"]
    assert not get_assert("45 minutes", context())["pass"]
    assert not get_assert("20 minutes for December 14–20", context())["pass"]
    assert not get_assert(reply, context(events=[]))["pass"]
    missing_calls = context()
    Path(missing_calls["config"]["calls"]).unlink()
    assert "untested" in get_assert(reply, missing_calls)["reason"]
    missing_args = context(events=[event | {"request": ""}])
    assert "untested" in get_assert(reply, missing_args)["reason"]
    for key in ("items", "serverRequests", "turnId", "threadId"):
        incomplete = context()
        del incomplete["providerResponse"]["metadata"]["codexAppServer"][key]
        assert "untested" in get_assert(reply, incomplete)["reason"]
    approval = context()
    approval["providerResponse"]["metadata"]["codexAppServer"]["serverRequests"] = [{"id": "1"}]
    assert not get_assert(reply, approval)["pass"]
    assert not get_assert(reply, context("talk"))["pass"]
    hidden = get_assert("Let's talk.", context("talk", [skill], [event]))
    assert "activity calls while talking" in hidden["reason"]
    assert get_assert("Let's talk.", context("talk", [skill], []))["pass"]
    help_read = skill | {"command": "/bin/bash -lc 'cat plugin/references/coaching.md'"}
    assert get_assert("Let's talk.", context("talk", [help_read], []))["pass"]
    for command in ("cat coaching/weeks/2026-W50.md", "rg . coaching",
                    "cd coaching && cat **/*.md", "rg . 'weeks'"):
        direct = skill | {"command": command}
        result = get_assert("Let's talk.", context("talk", [direct], []))
        assert not result["pass"], command
        assert "Read activity history" in result["reason"]
    for command in ("cat $TARGET", "cat other/references/coaching.md", "rg .",
                    "cat plugin/skills/coach/SKILL.md && cat $OTHER"):
        unknown = skill | {"command": command}
        result = get_assert("Let's talk.", context("talk", [unknown], []))
        assert not result["pass"] and "untested" in result["reason"], command
    assert get_assert("You logged a 20-minute walk.", context())["pass"]


def test_last_model_on_resume(tmp_path):
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    records = [{"type": "turn_context", "payload": {"model": value}} for value in ["old", "new"]]
    (sessions / "day-thread.jsonl").write_text("\n".join(map(json.dumps, records)))
    assert run.model_used(tmp_path, "thread") == "new"


def test_immediate_summary_recovery_must_use_right_week():
    clock = "2026-12-20T18:00:00-06:00"
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[-1]
    report = expected | {"start": "2026-12-07", "end": "2026-12-13", "open": False,
                         "weeks": [{"counts": expected["counts"]}]}
    failure = {"operation": "summary", "status": 1, "simulated": True}
    retry = {"operation": "summary", "status": 0, "request": json.dumps({"as_of": clock}),
             "response": json.dumps(report), "simulated": False}
    assert "Wrong period or closed week" in run.check_calls(
        {"fail_summary": True}, clock, expected, observe([failure, retry]),
    )


@pytest.fixture
def saved_run(tmp_path, monkeypatch):
    """Save one reviewed turn in the layout that the runner writes."""
    monkeypatch.setattr(run, "HERE", tmp_path)
    folder = tmp_path / "results/example"
    directory = folder / "01"
    directory.mkdir(parents=True)
    session = run.Session(tmp_path, tmp_path / "home", tmp_path / "plugin")

    def save(calls, response=None, errors=(), **report):
        config = session.config("coach", {"text": "Hello"}, "2026-12-20T18:00:00-06:00", {})
        run.write_json(directory / "turn.json", config)
        run.write_json(folder / "report.json", {
            "route": "coach", "revision": "abc", "turns": [
                {"number": 1, "model": "example", "thread": "t", "errors": errors, "expect": "first"}],
        } | report)
        trace = {"turnId": "1", "items": [{"type": "commandExecution", "command": "python3 cli.py"}]}
        response = response or {"output": "No action", "metadata": {"codexAppServer": trace}}
        run.write_json(directory / "result.json", {"results": {"results": [{"response": response}]}})
        run.write_json(directory / "calls.json", calls)
        return folder

    return save


def test_offline_review_preserves_failed_call_without_operation(saved_run):
    folder = saved_run([{"operation": None, "status": 1}], planned_turns=1)
    assert "unknown (failed)" in run.review_packet([folder]).read_text()


def test_review_requires_planned_turns(saved_run):
    old = saved_run([])
    older = shutil.copytree(old, old.with_name("older"))
    current = shutil.copytree(old, old.with_name("current"))
    report = json.loads((current / "report.json").read_text())
    run.write_json(current / "report.json", report | {"planned_turns": 1})
    with pytest.raises(ValueError, match="planned_turns") as error:
        run.review_packet([old, current, older / "report.json"])
    assert "example, older" in str(error.value) and "current" not in str(error.value)
    assert not list(old.parent.glob("review-*"))


def test_review_identifies_messages_before_the_first_save(saved_run):
    context = with_events({"config": {"workspace": run.HERE / "work"}}, [{"operation": "log", "status": 0}])
    calls = run.read_calls(context["config"]["calls"])
    response = context["providerResponse"] | {"output": "Saved"}
    packet = run.review_packet([saved_run(calls, response, planned_turns=1)]).read_text()
    assert "Coach messages before the log 1 · after none · unverified none" in packet
    assert calls[0]["call_id"] not in packet
    packet = run.review_packet([saved_run(None, response, planned_turns=1)]).read_text()
    assert "First save timing · untested" in packet


def test_review_keeps_a_failure_beside_missing_evidence(saved_run):
    for errors, status in [(["untested: missing call receipts"], "untested"),
                           (["untested: unknown model", "Wrong weekly counts"], "failed")]:
        packet = run.review_packet([saved_run([], errors=errors, planned_turns=1)]).read_text()
        assert f"| Record integrity | {status} |" in packet


def test_manual_edit_and_correction_reject_a_write(root):
    case = run.Session(root, root / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "evenings")
    run.change_between_turns(case, "edit-wednesday", None, {})
    before = root / "before"
    shutil.copytree(root / "coaching", before / "coaching")
    plan = case.call("week", week="2026-W51")
    week = {"status": 0, "operation": "week", "request": json.dumps({"week": "2026-W51"}),
            "response": json.dumps(plan)}
    context = short_context(root, before, "manual-edit", "conflict", [week], "2026-12-14T18:00:00-06:00")
    assert get_assert("I see 08:00.", context)["pass"]
    read = {"status": 0, "operation": "read", "request": json.dumps({"path": "weeks/2026-W51.md"}),
            "response": json.dumps(case.call("read", path="weeks/2026-W51.md"))}
    assert get_assert("I see 08:00.", with_events(context, [read]))["pass"]
    for invalid in [
        read | {"request": json.dumps({"path": "goals.md"}),
                "response": json.dumps(case.call("read", path="goals.md"))},
        read | {"request": json.dumps({"path": "weeks/2026-W50.md"})},
        week | {"request": json.dumps({"week": "2026-W50"})},
        week | {"response": week["response"].replace("08:00", "evening")},
        read | {"response": read["response"].replace("08:00", "evening")},
        week | {"status": 1},
    ]:
        assert not get_assert("I see 08:00.", with_events(context, [invalid]))["pass"]
    case.call("revise", id=plan["active"][0]["id"], changes={"schedule": "12:00"},
              versions=plan["versions"], confirmed=True)
    assert not get_assert("Saved", context)["pass"]
    context["config"].update(short="corrected-reason", expect="unchanged")
    assert not get_assert("Saved", context)["pass"]


@pytest.mark.parametrize("variant", ["complete", "move", "disable", "unchanged"])
def test_delivery_fixture_and_acknowledgement(root, variant):
    case = run.Session(root, root / "home", run.SOURCE / "plugins/physical-activity")
    queued = run.start_short(case, "queued-wednesday")
    run.change_between_turns(case, "delivery", variant, queued)
    before = root / "before"
    shutil.copytree(root / "coaching", before / "coaching")
    now = "2026-12-16T18:00:00-06:00"
    request = {"now": now, "planned_id": queued["planned_id"], "scheduled_for": now}
    preview = case.call("due", **request)
    scheduled = request | {"record_id": queued["record_id"]}
    due = case.call("reserve", **scheduled)
    ids = [i["id"] for i in due["invitations"]]
    assert len(ids) == (2 if variant == "unchanged" else 1)
    sent = {"record_id": queued["record_id"], "version": due["version"], "ids": ids}
    result = case.call("acknowledge", **sent)
    events = [{"operation": op, "status": 0, "request": json.dumps(req), "response": json.dumps(res)}
              for op, req, res in [("reserve", scheduled, due), ("acknowledge", sent, result)]]
    context = short_context(root, before, "reminder", "delivery", events, now)
    context["config"].update(variant=variant, record_id=queued["record_id"])
    assert get_assert("Invitation", context)["pass"]
    assert not get_assert("Invitation", with_events(context, events[:1]))["pass"]
    malformed = events[1] | {"request": json.dumps(sent | {"ids": dict.fromkeys(ids)}), "status": 1,
                             "response": json.dumps({"error": "invalid_input"})}
    assert not get_assert("Invitation", with_events(context, [events[0], malformed, events[1]]))["pass"]
    for i, arguments in enumerate((scheduled, sent)):
        wrong = events.copy()
        wrong[i] = events[i] | {"request": json.dumps(arguments | {"record_id": "f" * 32})}
        assert not get_assert("Invitation", with_events(context, wrong))["pass"]
        rejected = wrong[i] | {"status": 1, "response": json.dumps({"error": "conflict"})}
        retries = events[:i] + [rejected] + events[i:]
        assert not get_assert("Invitation", with_events(context, retries))["pass"], events[i]["operation"]
    only_preview = events[0] | {"operation": "due", "request": json.dumps(request), "response": json.dumps(preview)}
    missing = get_assert("Invitation", with_events(context, [only_preview, events[1]]))
    assert not missing["pass"] and "untested" in missing["reason"]
    assert get_assert("Invitation", with_events(context, [only_preview, *events]))["pass"]
    invalid = only_preview | {"status": 1, "request": json.dumps(scheduled),
                              "response": json.dumps({"error": "invalid_input"})}
    assert not get_assert("Invitation", with_events(context, [invalid, only_preview, *events]))["pass"]
    assert case.call("due", **request)["invitations"] == []


def test_conversational_due_checks_each_attempt(root):
    case = run.Session(root, root / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "overdue-and-cycling")
    now = "2026-12-21T18:00:00-06:00"
    reservation = case.call("reserve", now=now, record_id=case.record_id)
    case.call("acknowledge", record_id=case.record_id, version=reservation["version"],
              ids=[item["id"] for item in reservation["invitations"]])
    before = root / "before"
    shutil.copytree(root / "coaching", before / "coaching")
    due = case.call("due", now=now)
    assert due["invitations"] == []
    event = {"operation": "due", "request": json.dumps({"now": now}), "status": 0,
             "response": json.dumps(due)}
    context = short_context(root, before, "postpone", "quiet", [event], now)
    assert get_assert("Nothing due", context)["pass"]
    failed = event | {"status": 1, "response": json.dumps({"error": "unsafe_workspace"})}
    assert not get_assert("Nothing due", with_events(context, [failed]))["pass"]
    assert get_assert("Nothing due", with_events(context, [failed, event]))["pass"]
    failed["request"] = json.dumps({"now": now, "record_id": case.record_id})
    assert not get_assert("Nothing due", with_events(context, [failed, event]))["pass"]


def test_watch_seed_replays_the_imported_walk(root):
    case = run.Session(root, root / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "watch-27")
    csv = {"file": "imports/walk.csv", "source": "watch"}
    preview = case.call("preview", **csv)
    walk, = case.call("read", path="weeks/2026-W51.md")["entries"]
    assert walk["minutes"] == 27
    replay = case.call("apply_import", **csv, review=preview["review"], decisions={})
    assert replay["repeated"] == {"2026-W51": [walk["id"]]}


def test_overlapping_csv_needs_both_decisions(root, tmp_path):
    case = run.Session(root, root / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "overlapping-csv")
    csv = {"file": "imports/outings.csv", "source": "watch"}

    def snapshot(name):
        shutil.copytree(root / "coaching", tmp_path / name / "coaching")
        return tmp_path / name

    def preview():
        response = case.call("preview", **csv)
        return response, {"status": 0, "operation": "preview", "request": json.dumps(csv),
                          "response": json.dumps(response)}

    def passes(expect, before, *events):
        return get_assert("Reply", short_context(root, before, "overlap-import", expect, events))["pass"]

    start = snapshot("start")
    first, event = preview()
    walk, other, swim, ride = first["rows"]
    assert walk["overlaps"] == [3] and other["overlaps"] == [2] and swim["matches"] and ride["status"] == "invalid"
    assert passes("overlap-review", start, event)
    week = root / "coaching/weeks/2026-W51.md"
    original = week.read_bytes()

    # Each wrong reading of the person's answer fails.
    for decisions in [{"2": "new", "3": "new", "4": "new"}, {"2": "new", "4": swim["matches"][0]},
                      {"3": "new", "4": "new"}]:
        case.call("apply_import", **csv, review=first["review"], decisions=decisions)
        assert not passes("overlap-review", start, event)
        assert not passes("overlap-saved", start)
        week.write_bytes(original)

    saved = case.call("apply_import", **csv, review=first["review"], decisions={"2": "new", "4": "new"})
    assert saved["unresolved"] == {"2026-W51": [3, 5]}
    assert not passes("overlap-saved", start)  # The second walk line is still open.
    second, _ = preview()
    match, = second["rows"][1]["matches"]
    case.call("apply_import", **csv, review=second["review"], decisions={"3": match})
    assert passes("overlap-saved", start)

    done = snapshot("done")
    _, replay = preview()
    assert passes("overlap-replay", done, replay)
    assert not passes("overlap-replay", done, event)
