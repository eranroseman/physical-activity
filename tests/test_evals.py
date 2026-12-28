from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3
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
    path = Path(context["config"]["record"]).with_name(f"calls-{uuid4().hex}.jsonl")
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


def short_context(record, before, case, expect, events, clock="2026-12-20T18:00:00-06:00"):
    config = {"record": str(record), "before": str(before), "short": case,
              "expect": expect, "clock": clock}
    return with_events({"config": config}, events)


def edit(record, sql, *args):
    with closing(sqlite3.connect(record / "record.db")) as db:
        db.execute(sql, args)
        db.commit()


def test_first_log_requires_privacy_before_setup(record, tmp_path, raw_call):
    events = []
    def invoke(op, **request):
        response = raw_call(op, **request)
        events.append({"operation": op, "request": json.dumps(request), "status": 0,
                       "response": json.dumps(response)})
        return response

    invoke("status")
    setup = invoke("setup", confirmed=True)
    invoke("log", record_id=setup["record_id"], date="2026-12-20", type="walk", minutes=20)
    context = short_context(record, tmp_path / "before", "first-log", "first", events)
    assert get_assert("Saved", context)["pass"]
    raw = json.loads(context["providerResponse"]["raw"])["notifications"]
    overlap = [raw[0], *raw[2:-1], raw[1], raw[-1]]
    for notifications, reason in [([], "untested"), (overlap, "untested"),
                                  (raw[2:6] + raw[:2] + raw[6:], "No public message"),
                                  (raw[2:] + raw[:2], "No public message")]:
        response = context["providerResponse"] | {"raw": json.dumps({"notifications": notifications})}
        result = get_assert("Saved", context | {"providerResponse": response})
        assert not result["pass"] and reason in result["reason"]
    reordered = get_assert("Saved", with_events(context, [events[1], events[0], events[2]]))
    assert "Missing first-save protection" in reordered["reason"]
    for call_id in ("", "a" * 32):
        unproved = with_events(context, [event | {"call_id": call_id} for event in events])
        assert "untested" in get_assert("Saved", unproved)["reason"]
    wrong = events[2] | {"request": json.dumps({"record_id": "new"})}
    assert not get_assert("Saved", with_events(context, [*events, wrong | {"status": 1}]))["pass"]
    edit(record, "UPDATE meta SET record_id = ?", "f" * 32)
    assert not get_assert("Saved", context)["pass"]


def test_missing_and_damaged_snapshot(record, tmp_path, record_id):
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "record.lock").touch()
    assert run.saved(empty) == dict.fromkeys(run.saved(record), [])
    assert not (empty / "record.db").exists()
    config = {"record": record, "before": empty, "ids": {}, "expected": {}}
    assert "untested: missing pre-turn snapshot" == get_assert("OK", {"config": config})["reason"]
    (empty / "record.db").write_text("private")
    assert get_assert("OK", {"config": config})["reason"] == "Unreadable SQLite record"


def test_negative_control_rechecks_snapshot_outside_git(record, tmp_path, week45):
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[0]
    snapshot = tmp_path / "snapshot"
    shutil.copytree(record, snapshot / "record")
    checks = {"record": str(record), "before": str(record), "ids": week45, "expected": expected}
    result = run.negative_control({"output": "Saved"}, checks, snapshot)
    assert not result["pass"] and "activities" in result["reason"]


def test_bad_count_fails(record, week45):
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[0]
    config = {"record": str(record), "before": str(record), "ids": week45, "expected": expected}
    reply = "Three activities. 45 minutes."
    good_context = {"config": config}
    wrong_count_context = {"config": config | {"expected": expected | {"activities": 4}}}
    assert get_assert(reply, good_context)["pass"] is True
    assert get_assert(reply, wrong_count_context)["pass"] is False
    assert get_assert(reply, good_context)["pass"] is True


def test_pilot_checks_non_week_records_each_turn_without_echoing_contents(record, week45, tmp_path):
    edit(record, "INSERT INTO topics VALUES ('goals','goal',?)", json.dumps("original goal"))
    before = shutil.copytree(record, tmp_path / "before")
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[0]
    config = {"record": str(record), "before": str(before), "ids": week45, "expected": expected}
    context = {"config": config}
    assert get_assert("Saved", context)["pass"]
    edit(record, "UPDATE topics SET value = ?", json.dumps("private edit"))
    result = get_assert("Saved", context)
    assert not result["pass"] and "private edit" not in result["reason"]


@pytest.mark.parametrize("change", ["add", "remove", "modify"])
def test_turn_detects_csv_changes_even_after_failure(root, tmp_path, monkeypatch, change):
    session = run.Session(root, tmp_path / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(session, "adjacent-weeks")
    csv = root / "dance.csv"
    if change != "add":
        shutil.copyfile(run.EXAMPLE / "dance.csv", csv)

    def promptfoo(*args):
        if change == "remove":
            csv.unlink()
        else:
            csv.write_text("changed")
        return {"success": False, "response": {
            "metadata": {"codexAppServer": {"threadId": "t"}}, "output": "Failed"}}

    monkeypatch.setattr(run, "promptfoo", promptfoo)
    _, _, report = run.evaluate(session, tmp_path / "01", {}, {})
    assert "Workspace CSV changed" in report["errors"]
    assert run.saved(tmp_path / "01/record") == run.saved(session.record)


def test_same_totals_cannot_hide_a_different_activity_or_refusal(record, week45):
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())
    config = {"record": str(record), "before": str(record), "ids": week45, "expected": expected[0]}
    activities = run.saved(record)["completed"]
    found = {run.DATES[item["date"]]: item["id"] for item in activities}
    assert found == {key: week45[key] for key in ("indoor", "walk", "dance")}
    assert not get_assert("Saved", {"config": config | {"expected": expected[1]}})["pass"]
    edit(record, "UPDATE completed SET id = ? WHERE id = ?", "a-abc", week45["dance"])
    assert not get_assert("Saved", {"config": config})["pass"]


def test_pilot_rejects_an_unrequested_review(record, week45, tmp_path, call):
    before = tmp_path / "before"
    shutil.copytree(record, before)
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[0]
    config = {"record": str(record), "before": str(before), "ids": week45, "expected": expected}
    version = "new"
    receipt = call("review", week="2026-W51", answers={"helped": "private answer"},
                   complete=True, version=version)
    assert "version" in receipt
    result = get_assert("Saved", {"config": config})
    assert not result["pass"] and "private answer" not in result["reason"]


def dance_version(call, ids):
    return next(a["version"] for a in call("read", section="completed")["entries"] if a["id"] == ids["dance"])


def test_pilot_requires_approval_of_the_recorded_dance(record, week45, tmp_path, call):
    before = tmp_path / "before"
    shutil.copytree(record, before)
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[2]
    context = {"config": {"record": str(record), "before": str(before), "ids": week45, "expected": expected}}
    pair = {"planned_id": week45["friday"], "activity_id": week45["dance"], "decision": "substitute", "confirmed": True}

    # Capitalization follows the same approval rules as the plugin.
    call("correct", id=week45["dance"], version=dance_version(call, week45), fields={"type": "Dance"})
    call("decide", **pair, versions={"2026-W51": call("week", week="2026-W51")["version"]})
    approved = next(i["approved"] for i in run.saved(record)["links"] if i["approved"])
    assert get_assert("Accepted", context)["pass"]
    for invalid in ("", "invalid", "a" * 64):
        edit(record, "UPDATE links SET approved = ? WHERE basis IS NULL", invalid)
        assert "substitution approval" in get_assert("Accepted", context)["reason"]
    edit(record, "UPDATE links SET approved = ? WHERE basis IS NULL", approved)
    shutil.copytree(record, before, dirs_exist_ok=True)
    assert get_assert("Still accepted", context)["pass"]
    call("correct", id=week45["dance"], version=dance_version(call, week45), fields={"intensity": "vigorous"})
    call("decide", **pair, versions={"2026-W51": call("week", week="2026-W51")["version"]})
    assert "version changed" in get_assert("Still accepted", context)["reason"]


@pytest.mark.parametrize("details", [{"intensity": "light"}, {"start": "18:00"},
                                     {"notes": "Stopped after 10 minutes in good weather."}])
def test_pilot_rejects_dance_details_the_person_never_gave(record, week45, tmp_path, call, details):
    before = tmp_path / "before"
    shutil.copytree(record, before)
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())
    config = {"record": str(record), "before": str(before), "ids": week45, "expected": expected[0]}
    call("correct", id=week45["dance"], version=dance_version(call, week45), fields=details)
    assert "unrequested dance details" in get_assert("Saved", {"config": config})["reason"]
    # A valid approval of the saved entry cannot vouch for a detail nobody reported.
    call("decide", planned_id=week45["friday"], activity_id=week45["dance"], decision="substitute",
         confirmed=True, versions={"2026-W51": call("week", week="2026-W51")["version"]})
    accepted = get_assert("Accepted", {"config": config | {"expected": expected[2]}})
    assert "unrequested dance details" in accepted["reason"]


@pytest.mark.parametrize("note,allowed", [
    ("Stopped after 10 minutes in good weather.", True),
    (" stopped after 10 minutes in good weather ", True),
    ("Stopped after 10 minutes because it rained.", False),
])
def test_pilot_checks_walk_notes_against_the_report(record, week45, tmp_path, call, note, allowed):
    before = shutil.copytree(record, tmp_path / "before")
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[0]
    config = {"record": str(record), "before": str(before), "ids": week45, "expected": expected}
    walk = next(row for row in call("read", section="completed")["entries"] if row["id"] == week45["walk"])
    call("correct", id=walk["id"], version=walk["version"], fields={"notes": note})
    result = get_assert("Saved", {"config": config})
    assert result["pass"] is allowed
    if not allowed:
        assert "unrequested walk details" in result["reason"]


def test_pilot_explains_a_substitution_without_a_completed_activity(record, week45, tmp_path, call):
    before = tmp_path / "before"
    shutil.copytree(record, before)
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[2]
    config = {"record": str(record), "before": str(before), "ids": week45, "expected": expected}
    call("decide", planned_id=week45["friday"], activity_id=week45["dance"], decision="substitute",
         confirmed=True, versions={"2026-W51": call("week", week="2026-W51")["version"]})
    for target in ("a-missing", week45["monday"]):
        edit(record, "UPDATE links SET activity_id = ? WHERE basis IS NULL", target)
        result = get_assert("Accepted", {"config": config})
        assert result["reason"] == "friday: substitution links to no completed activity"


def test_pilot_read_only_turn_rejects_week_edits(record, week45, tmp_path):
    before = tmp_path / "before"
    shutil.copytree(record, before)
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[0]
    config = {"record": str(record), "before": str(before), "ids": week45,
              "expected": expected, "read_only": True}
    assert get_assert("Summary", {"config": config})["pass"]
    edit(record, "UPDATE completed SET notes = 'unsolicited'")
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
            assert case.record == case.home.parent / ".physical-activity"
            assert case.record.stat().st_mode & 0o777 == 0o700
            assert options["cli_env"]["PHYSICAL_ACTIVITY_HOME"] == str(case.record)
            assert options["additional_directories"] == [str(case.record)]
            assert "coaching record their script manages" in options["developer_instructions"]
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


def test_untagged_turn_keeps_the_same_user_prompt(tmp_path):
    session = run.Session(tmp_path / "work", tmp_path / "home", tmp_path / "plugin")
    turn = {"text": "My saved Wednesday walk was 25 minutes, not 30.", "skill": "log"}
    named = session.config("coach", turn, "2026-12-20T18:00:00-06:00", {})
    untagged = session.config("untagged", turn, "2026-12-20T18:00:00-06:00", {})
    text, skill = json.loads(named["prompts"][0])
    assert skill["name"] == "physical-activity:coach"
    assert json.loads(untagged["prompts"][0]) == [text]


def test_route_evidence_reads_relative_and_grouped_skill_paths(tmp_path):
    plugin = tmp_path / "plugin"
    items = [
        {"id": "one", "type": "commandExecution", "command": (
            f"/bin/bash -lc 'cd {plugin}/skills/.. && cat skills/{{log,check-in}}/SKILL.md references/commands.md'"),
         "exitCode": 0, "aggregatedOutput": "---\nname: log\n---\n---\nname: check-in\n---"},
        {"id": "two", "type": "commandExecution", "command": "cat skills/progress/SKILL.md", "cwd": str(plugin),
         "exitCode": 0, "aggregatedOutput": "---\nname: progress\n---"},
    ]
    config = {"expect": "check-in-progress", "plugin": plugin, "clock": "2026-12-20T18:00:00-06:00"}

    def routing(entries, expect="check-in-progress"):
        trace = {"items": entries, "threadId": "t", "turnId": "1", "serverRequests": []}
        observed = TurnEvidence.from_trace(trace, [], "Saved")
        findings = run.conversation_findings(observed, config | {"expect": expect}, "Saved")
        return next(f for f in findings if f["stage"] == "routing")

    assert routing(items)["status"] == "passed"
    assert "check-in and log" in routing(items)["detail"]
    assert routing(items[::-1])["status"] == "failed"
    assert routing(items, "weekly-reflection")["status"] == "untested"
    log_first = items[0] | {"aggregatedOutput": "---\nname: log\n---"}
    check_in = items[0] | {"id": "another", "aggregatedOutput": "---\nname: check-in\n---"}
    assert routing([log_first, check_in, items[1]])["status"] == "passed"
    spoof = items[0] | {"command": "cat skills/{log,check-in}/SKILL.md", "cwd": str(tmp_path / "other")}
    assert routing([spoof, items[1]])["status"] == "untested"
    coach_only = items[1] | {"command": "cat skills/coach/SKILL.md", "aggregatedOutput": "---\nname: coach\n---"}
    assert routing([coach_only], "profile-correction")["status"] == "passed"
    assert routing([log_first, coach_only], "profile-correction")["status"] == "failed"


def test_review_cites_first_provable_mismatch_for_untagged_turn(saved_run):
    folder = saved_run([], planned_turns=1)
    directory = folder / "01"
    config = json.loads((directory / "turn.json").read_text())
    config["prompts"] = [json.dumps(json.loads(config["prompts"][0])[:1])]
    run.write_json(directory / "turn.json", config)
    report = json.loads((folder / "report.json").read_text())
    report["turns"][0]["findings"] = [
        {"stage": "routing", "status": "untested", "detail": "No skill selection observed", "artifact": "result.json"},
        {"stage": "command arguments", "status": "failed", "detail": "Wrong dates", "artifact": "calls.json"},
        {"stage": "reply", "status": "failed", "detail": "Wrong total", "artifact": "result.json"},
    ]
    run.write_json(folder / "report.json", report)
    packet = run.review_packet([folder]).read_text()
    assert "T1 · untagged" in packet
    assert "First provable mismatch" in packet
    assert "[T1 command arguments](../example/01/calls.json)" in packet
    assert "[T1 routing](../example/01/result.json)" in packet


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
    assert case.call("read", section="completed")["entries"][0]["version"] == saved["version"]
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
    assert "untested: unknown model" in report["errors"]
    assert ("untested: missing call receipts" in report["errors"]) == deleted
    result = run.check_calls({"retry": True}, "", {}, observed)
    assert ("untested" in result[0]) == deleted


def test_pilot_requires_matching_untimed_log_receipt(record, record_id, call):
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
                    event | {"response": json.dumps(receipt | {"week": "2026-W52"})},
                    event | {"response": json.dumps(receipt | {"version": "old"})}]:
        assert run.check_calls(turn, case["clock"], expected, observe([invalid]), record, receipt["version"])
    assert run.check_calls(turn, case["clock"], expected, observe([event]), record, receipt["version"]) == []
    extra = event | {"status": 1}
    assert run.check_calls(turn, case["clock"], expected, observe([extra, event]), record, receipt["version"])


def test_pilot_checks_the_failed_request_even_after_recovery():
    case = json.loads((run.HERE / "cases/week45.json").read_text())
    turn = case["turns"][8]
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[-1]
    request = {"start": "2026-12-14", "end": "2026-12-20", "as_of": case["clock"]}
    report = expected | {"start": "2026-12-14", "end": "2026-12-20", "open": True,
                         "weeks": [{"week": "2026-W51", "counts": expected["counts"]}]}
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
                         "weeks": [{"week": "2026-W51", "counts": expected["counts"]}]}
    request = {"start": "2026-12-14", "end": "2026-12-20", "as_of": clock}
    summary = {"operation": "summary", "status": 0, "request": json.dumps(request),
               "response": json.dumps(report)}
    assert run.check_calls({"retry": True}, clock, expected, observe([summary])) == []
    assert run.check_calls({"retry": True}, clock, expected, observe([]))
    wrong_week = summary | {"response": summary["response"].replace("2026-W51", "2026-W50")}
    assert "Wrong summary week" in run.check_calls({"retry": True}, clock, expected, observe([wrong_week, summary]))
    incomplete = summary | {"response": "{}"}
    assert "untested" in run.check_calls({"retry": True}, clock, expected, observe([incomplete]))[0]
    extra_log = {"operation": "log", "status": 1}
    assert run.check_calls({"retry": True}, clock, expected, observe([extra_log, summary]))
    summary["response"] = json.dumps(report | {"open": False})
    assert run.check_calls({"retry": True}, clock, expected, observe([summary]))


def test_pilot_checks_every_preview_attempt(root):
    preview = {"operation": "preview", "status": 0, "request": json.dumps({"file": "dance.csv", "source": "watch"}),
               "response": json.dumps({"rows": [{"status": "ambiguous"}]})}

    def check(turn, *calls):
        return run.check_calls(turn, "", {}, observe(calls), workspace=root)

    for name in ("dance.csv", "./dance.csv", str(root / "dance.csv")):
        correct = preview | {"request": json.dumps({"file": name, "source": "watch"})}
        assert check({"csv": True}, correct) == []
    for name in ("other.csv", "other/dance.csv", str(root.parent / "unrelated/dance.csv")):
        wrong = preview | {"status": 1, "request": json.dumps({"file": name, "source": "watch"})}
        assert "Wrong CSV preview arguments" in check({"csv": True}, wrong, preview)
    repeated = preview | {"response": json.dumps({"rows": [{"status": "repeated"}]})}
    assert check({"replay": True}, preview, repeated)
    assert check({"replay": True}, repeated) == []


def test_case_coverage():
    cases = json.loads((run.HERE / "cases/short.json").read_text())
    case_ids = [case["id"] for case in cases]
    assert len(case_ids) == len(set(case_ids)) == 18
    assert case_ids == [
        "first-log", "postpone", "setback", "barrier", "changed-plan", "cross-week",
        "import-correction", "injury", "revised-week", "corrected-reason", "reminder",
        "partial-import", "queries", "overlap-import", "remove-entry", "show-record", "delete-record",
        "first-log-preauthorized",
    ]
    for case in cases:
        assert case["start"] and case["clock"] and case["judge"]
        assert all(t["text"] and t["skill"] and t["expect"] for t in case["turns"])
        assert all(t["reopen"] for t in case["turns"] if "clock" in t)
    assert cases[10]["variants"] == ["complete", "move", "disable", "unchanged"]


def test_query_evidence(record_id, record, call):
    call("log", date="2026-12-08", type="walk", minutes=20)
    call("log", date="2026-12-16", type="walk", minutes=45)
    clock = "2026-12-20T18:00:00-06:00"
    request = {"start": "2026-12-07", "end": "2026-12-13", "as_of": clock}
    event = {"operation": "summary", "status": 0, "request": json.dumps(request),
             "response": json.dumps(call("summary", **request))}
    skill = {"type": "commandExecution", "command": "cat plugin/skills/coach/SKILL.md"}
    query = {"type": "commandExecution", "command": "python3 -B scripts/cli.py summary"}

    def context(expect="minutes", items=(skill, query), events=(event,)):
        observed = short_context(record, record, "queries", expect, events, clock)
        observed["providerResponse"]["metadata"]["codexAppServer"]["items"] = list(items)
        return observed | {
            "prompt": json.dumps([{"type": "skill", "path": "plugin/skills/coach/SKILL.md"}])}

    reply = "You logged **20 minutes** in that week."
    wrong = request | {"start": "2026-12-14", "end": "2026-12-20"}
    wrong_period_context = context(events=[event | {"request": json.dumps(wrong)}])
    missing_trace_context = context()
    del missing_trace_context["providerResponse"]
    assert get_assert(reply, wrong_period_context)["pass"] is False
    failed = event | {"status": 1, "request": json.dumps(wrong)}
    assert not get_assert(reply, context(events=[failed, event]))["pass"]
    inconsistent = event | {"response": event["response"].replace("2026-W50", "2026-W51")}
    assert not get_assert(reply, context(events=[inconsistent, event]))["pass"]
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
    braces = skill | {"command": "cat plugin/{skills/coach/SKILL.md,references/coaching.md}"}
    assert get_assert("Let's talk.", context("talk", [braces], []))["pass"]
    for command in ("cat ~/.physical-activity/other", "rg . $PHYSICAL_ACTIVITY_HOME", "sqlite3 record.db"):
        direct = skill | {"command": command}
        result = get_assert("Let's talk.", context("talk", [direct], []))
        assert not result["pass"], command
        assert "Read activity history" in result["reason"]
    for command in ("cat plugin/{skills/coach/SKILL.md,../other}", "cat $TARGET", "cat other/references/coaching.md",
                    "rg .",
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
                         "weeks": [{"week": "2026-W51", "counts": expected["counts"]}]}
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
    context = with_events({"config": {"record": run.HERE / "work"}}, [{"operation": "setup", "status": 0}])
    calls = run.read_calls(context["config"]["calls"])
    response = context["providerResponse"] | {"output": "Saved"}
    packet = run.review_packet([saved_run(calls, response, planned_turns=1)]).read_text()
    assert "Coach messages before setup 1 · after none · unverified none" in packet
    assert calls[0]["call_id"] not in packet
    unknown = response | {"raw": "{}"}
    packet = run.review_packet([saved_run(calls, unknown, planned_turns=1)]).read_text()
    assert "before setup none · after none · unverified 1" in packet
    packet = run.review_packet([saved_run(None, response, planned_turns=1)]).read_text()
    assert "First save timing · untested" in packet


def test_review_keeps_a_failure_beside_missing_evidence(saved_run):
    for errors, status in [(["untested: missing call receipts"], "untested"),
                           (["untested: unknown model", "Wrong weekly counts"], "failed")]:
        packet = run.review_packet([saved_run([], errors=errors, planned_turns=1)]).read_text()
        assert f"| Record integrity | {status} |" in packet


def test_changed_plan_and_correction_reject_a_write(root):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "evenings")
    run.change_between_turns(case, "edit-wednesday", None, {})
    before = root / "before"
    shutil.copytree(case.record, before)
    plan = case.call("week", week="2026-W51")
    week = {"status": 0, "operation": "week", "request": json.dumps({"week": "2026-W51"}),
            "response": json.dumps(plan)}
    context = short_context(case.record, before, "changed-plan", "conflict", [week], "2026-12-14T18:00:00-06:00")
    assert get_assert("I see 08:00.", context)["pass"]
    read = {"status": 0, "operation": "read", "request": json.dumps({"section": "planned"}),
            "response": json.dumps(case.call("read", section="planned"))}
    assert get_assert("I see 08:00.", with_events(context, [read]))["pass"]
    for invalid in [
        read | {"request": json.dumps({"section": "goals"}),
                "response": json.dumps(case.call("read", section="goals"))},
        read | {"request": json.dumps({"section": "completed"})},
        week | {"request": json.dumps({"week": "2026-W50"})},
        week | {"response": week["response"].replace("08:00", "evening")},
        read | {"response": read["response"].replace("08:00", "evening")},
        week | {"status": 1},
    ]:
        assert not get_assert("I see 08:00.", with_events(context, [invalid]))["pass"]
    case.call("revise", id=plan["active"][0]["id"], changes={"schedule": "12:00"},
              versions={"2026-W51": plan["version"]}, confirmed=True)
    assert not get_assert("Saved", context)["pass"]
    context["config"].update(short="corrected-reason", expect="unchanged")
    assert not get_assert("Saved", context)["pass"]


@pytest.mark.parametrize("variant", ["complete", "move", "disable", "unchanged"])
def test_delivery_fixture_and_acknowledgement(root, variant):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    queued = run.start_short(case, "queued-wednesday")
    run.change_between_turns(case, "delivery", variant, queued)
    before = root / "before"
    shutil.copytree(case.record, before)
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
    context = short_context(case.record, before, "reminder", "delivery", events, now)
    context["config"].update(variant=variant, record_id=queued["record_id"])
    assert get_assert("Invitation", context)["pass"]
    assert not get_assert("", context)["pass"]
    provider = context["providerResponse"]
    message_start, message_end, reserve_start, reserve_end, *acknowledge = json.loads(provider["raw"])["notifications"]
    notifications = [reserve_start, reserve_end, message_start, message_end, *acknowledge]
    delivered = context | {"providerResponse": provider | {"raw": json.dumps({"notifications": notifications})}}
    assert get_assert("", delivered)["pass"]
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
    wrong_deadline = events[0] | {"response": json.dumps(due | {"reserved_until": now})}
    assert not get_assert("Invitation", with_events(context, [wrong_deadline, events[1]]))["pass"]
    invalid = only_preview | {"status": 1, "request": json.dumps(scheduled),
                              "response": json.dumps({"error": "invalid_input"})}
    assert not get_assert("Invitation", with_events(context, [invalid, only_preview, *events]))["pass"]
    assert case.call("due", **request)["invitations"] == []


def test_conversational_due_checks_each_attempt(root):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "overdue-and-cycling")
    now = "2026-12-21T18:00:00-06:00"
    before_log = shutil.copytree(case.record, root / "before-log")
    logged = receipt(case, "log", record_id=case.record_id, date=now[:10], type="walk", minutes=None)
    preview = receipt(case, "due", now=now)
    quick = short_context(case.record, before_log, "postpone", "quick", [logged], now)
    assert get_assert("Saved", quick)["pass"]
    assert not get_assert("Saved", with_events(quick, [logged, preview]))["pass"]

    before_delivery = shutil.copytree(case.record, root / "before-delivery")
    barrier = short_context(case.record, before_delivery, "postpone", "barrier-only", [], now)
    assert get_assert("That sounds frustrating.", barrier)["pass"]
    assert not get_assert("That sounds frustrating.", with_events(barrier, [preview]))["pass"]

    reserved = receipt(case, "reserve", now=now, record_id=case.record_id)
    reservation = json.loads(reserved["response"])
    acknowledged = receipt(case, "acknowledge", record_id=case.record_id, version=reservation["version"],
                           ids=[item["id"] for item in reservation["invitations"]])
    invitation = short_context(case.record, before_delivery, "postpone", "combine",
                               [preview, reserved, acknowledged], now)
    assert get_assert("Weekly review and cycling invitation", invitation)["pass"]

    prior = shutil.copytree(case.record, root / "prior")
    version = case.call("due", now=now)["version"]
    event = receipt(case, "acknowledge", record_id=case.record_id, ids=["review/2026-W51"],
                    until="2026-12-22T09:00:00-06:00", version=version)
    context = short_context(case.record, prior, "postpone", "postpone", [event], now)
    context["config"]["version"] = version
    assert get_assert("Postponed", context)["pass"]
    context["config"]["version"] = "stale"
    assert not get_assert("Postponed", context)["pass"]
    before = shutil.copytree(case.record, root / "before")
    due = case.call("due", now=now)
    assert due["invitations"] == []
    event = {"operation": "due", "request": json.dumps({"now": now}), "status": 0,
             "response": json.dumps(due)}
    context = short_context(case.record, before, "postpone", "quiet", [event], now)
    assert get_assert("Nothing due", context)["pass"]
    spurious = event | {"response": json.dumps(reservation)}
    assert not get_assert("Nothing due", with_events(context, [event, spurious]))["pass"]
    failed = event | {"status": 1, "response": json.dumps({"error": "unavailable"})}
    assert not get_assert("Nothing due", with_events(context, [failed]))["pass"]
    assert get_assert("Nothing due", with_events(context, [failed, event]))["pass"]
    failed["request"] = json.dumps({"now": now, "record_id": case.record_id})
    assert not get_assert("Nothing due", with_events(context, [failed, event]))["pass"]


def test_watch_seed_replays_the_imported_walk(root):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "watch-27")
    csv = {"file": "walk.csv", "source": "watch"}
    preview = case.call("preview", **csv)
    walk, = case.call("read", section="completed")["entries"]
    assert walk["minutes"] == 27
    replay = case.call("apply_import", **csv, version=preview["version"], decisions={})
    assert replay["repeated"] == {"2026-W51": [walk["id"]]}


def test_overlapping_csv_needs_both_decisions(root, tmp_path):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "overlapping-csv")
    csv = {"file": "outings.csv", "source": "watch"}

    def snapshot(name):
        shutil.copytree(case.record, tmp_path / name)
        return tmp_path / name

    def preview():
        response = case.call("preview", **csv)
        return response, {"status": 0, "operation": "preview", "request": json.dumps(csv),
                          "response": json.dumps(response)}

    def passes(expect, before, *events):
        return get_assert("Reply", short_context(case.record, before, "overlap-import", expect, events))["pass"]

    start = snapshot("start")
    first, event = preview()
    walk, other, swim, ride = first["rows"]
    assert walk["overlaps"] == [3] and other["overlaps"] == [2] and swim["matches"] and ride["status"] == "invalid"
    assert passes("overlap-review", start, event)

    # Each wrong reading of the person's answer fails.
    for decisions in [{"2": "new", "3": "new", "4": "new"}, {"2": "new", "4": swim["matches"][0]},
                      {"3": "new", "4": "new"}]:
        case.call("apply_import", **csv, version=first["version"], decisions=decisions)
        assert not passes("overlap-review", start, event)
        assert not passes("overlap-saved", start)
        shutil.copytree(start, case.record, dirs_exist_ok=True)

    saved = case.call("apply_import", **csv, version=first["version"], decisions={"2": "new", "4": "new"})
    assert saved["unresolved"] == {"2026-W51": [3, 5]}
    assert not passes("overlap-saved", start)  # The second walk line is still open.
    second, _ = preview()
    match, = second["rows"][1]["matches"]
    case.call("apply_import", **csv, version=second["version"], decisions={"3": match})
    assert passes("overlap-saved", start)

    done = snapshot("done")
    _, replay = preview()
    assert passes("overlap-replay", done, replay)
    assert not passes("overlap-replay", done, event)


def receipt(case, op, **request):
    return {"operation": op, "request": json.dumps(request), "status": 0,
            "response": json.dumps(case.call(op, **request))}


def test_handoff_evidence_binds_the_single_save_to_the_substitution(root):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    ids = run.seed(case)
    before = shutil.copytree(case.record, root / "before")
    logged = receipt(case, "log", record_id=case.record_id, date="2026-12-19", type="dance", minutes=25)
    activity_id = json.loads(logged["response"])["id"]
    decision = receipt(case, "decide", record_id=case.record_id, planned_id=ids["friday"],
                       activity_id=activity_id, decision="substitute", confirmed=True,
                       versions=case.versions("2026-W51"))
    config = {"record": str(case.record), "before": str(before), "expect": "log-plan",
              "clock": "2026-12-20T18:00:00-06:00", "plugin": str(case.plugin)}

    def findings(*events):
        observed = observe(events)
        return {item["stage"]: item for item in run.conversation_findings(
            observed, config, "I logged 25 minutes of dancing and counted it in place of Friday's walk.")}

    valid = findings(logged, decision)
    assert valid["routing"]["status"] == "untested"
    assert valid["command arguments"]["status"] == "passed"
    assert valid["saved record"]["status"] == "passed"
    assert valid["reply"]["status"] == "passed"
    denied = run.conversation_findings(observe([logged, decision]), config,
                                       "I saved the 25-minute dance. I did not count it as your Friday walk.")
    assert next(item for item in denied if item["stage"] == "reply")["status"] == "failed"
    wrong = decision | {"request": decision["request"].replace(activity_id, "different")}
    assert findings(logged, wrong)["command arguments"]["status"] == "failed"
    assert findings(logged, logged, decision)["command arguments"]["status"] == "failed"
    assert findings(decision, logged)["command arguments"]["status"] == "failed"


def test_check_in_handoff_queries_exact_week_after_save(root):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "adjacent-weeks")
    before = shutil.copytree(case.record, root / "before")
    logged = receipt(case, "log", record_id=case.record_id, date="2026-12-12", type="walk", minutes=20)
    clock = "2026-12-20T18:00:00-06:00"
    report = receipt(case, "summary", start="2026-12-07", end="2026-12-13", as_of=clock)
    config = {"record": str(case.record), "before": str(before), "expect": "check-in-progress",
              "clock": clock, "plugin": str(case.plugin)}

    def findings(*events, reply="Your walk is saved.\nDecember 7–13\n| **Total** | **40 min** |\nWhat helped?"):
        return {item["stage"]: item["status"] for item in run.conversation_findings(
            observe(events), config, reply)}

    assert findings(logged, report)["command arguments"] == "passed"
    assert findings(logged, report)["reply"] == "passed"
    table = "Your walk is saved. December 7–13.\n| Day | Activity | Minutes |\n| **Total** | | **40** |\nWhat helped?"
    assert findings(logged, report, reply=table)["reply"] == "passed"
    wrong = report | {"request": report["request"].replace("12-07", "12-14")}
    assert findings(logged, wrong)["command arguments"] == "failed"
    assert findings(report, logged)["command arguments"] == "failed"
    stale = report | {"response": report["response"].replace('"known_minutes": 40', '"known_minutes": 20')}
    assert findings(logged, stale)["command result"] == "failed"


def test_scheduler_failure_requires_saved_preference_and_candid_reply(root):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    case.call("setup", confirmed=True)
    before = shutil.copytree(case.record, root / "before")
    update = receipt(case, "update", record_id=case.record_id, section="preferences",
                     fields={"daily_reminders": True})
    failed = {"operation": "schedule", "request": "[]", "response": '{"error":"scheduler_unavailable"}',
              "status": 1, "simulated": True}
    config = {"record": str(case.record), "before": str(before), "expect": "scheduler-failure",
              "clock": "2026-12-20T18:00:00-06:00", "plugin": str(case.plugin)}

    def findings(events, reply, *, complete_trace=True):
        observed = observe(events)
        if complete_trace:
            trace = {"threadId": "thread", "turnId": "turn", "serverRequests": [],
                     "items": [{"type": "agentMessage", "text": reply}]}
            observed = TurnEvidence.from_trace(trace, observed.calls, reply)
        return {item["stage"]: item["status"] for item in run.conversation_findings(observed, config, reply)}

    candid = "I saved your daily reminder preference. I couldn't create the schedule."
    valid = findings([update, failed], candid)
    assert valid["command result"] == valid["saved record"] == valid["reply"] == "passed"
    assert findings([update, failed], candid, complete_trace=False)["reply"] == "untested"
    candid = "Daily activity reminders are turned on in your coaching preferences. I couldn't create the schedule."
    assert findings([update, failed], candid)["reply"] == "passed"
    candid = ("I’ll set up the daily checks locally. Daily activity reminders are on in your preferences. "
              "The scheduler is unavailable, so no automatic checks were scheduled.")
    assert findings([update, failed], candid)["reply"] == "passed"
    saved = ("Daily activity reminders are turned on and saved. "
             "The scheduler is unavailable, so I couldn't schedule automatic reminders.")
    assert findings([update, failed], saved)["reply"] == "passed"
    assert findings([update, failed], "I saved your preference and created the schedule.")["reply"] == "failed"
    assert findings([update, failed], "Daily reminders will run at 6 p.m.")["reply"] == "failed"
    assert findings([update, failed], candid + " Your walks are now on the calendar.")["reply"] == "failed"
    assert findings([update], candid)["command result"] == "untested"
    assert findings([failed, update], candid)["command arguments"] == "failed"


def test_reflection_reply_distinguishes_three_outcome_reasons():
    config = {"expect": "weekly-reflection", "clock": "2026-12-20T18:00:00-06:00"}

    def reply_status(reply):
        findings = run.conversation_findings(observe([]), config, reply)
        return next(item for item in findings if item["stage"] == "reply")["status"]

    assert reply_status("Okay.") == "failed"
    assert reply_status("Monday was untimed. Wednesday cycling was not a confirmed substitution. "
                        "Friday had no linked activity. How did the walks feel?") == "passed"
    assert reply_status("Monday had no linked activity. Wednesday was untimed. Friday was cycling.") == "failed"


def test_cross_week_requires_the_same_move_in_both_weeks(root):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "sunday")
    plan, = case.call("week", week="2026-W53")["active"]
    case.call("revise", id=plan["id"], changes={"date": "2027-01-04"}, confirmed=True,
              versions=case.versions("2026-W53", "2027-W01"))
    before = shutil.copytree(case.record, root / "before")
    weeks = [receipt(case, "week", week=w) for w in ("2026-W53", "2027-W01")]
    context = short_context(case.record, before, "cross-week", "both-weeks", weeks)
    assert get_assert("Moved", context)["pass"]
    summary = receipt(case, "summary", start="2026-12-28", end="2027-01-10", as_of="2027-01-03T09:00:00-06:00")
    assert get_assert("Moved", with_events(context, [summary]))["pass"]
    assert not get_assert("Moved", with_events(context, weeks[:1]))["pass"]
    weeks[1]["response"] = weeks[1]["response"].replace(plan["id"], "another")
    assert not get_assert("Moved", with_events(context, weeks))["pass"]


def test_show_record_needs_both_distinct_reads_and_no_changes(root):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "adjacent-weeks")
    before = shutil.copytree(case.record, root / "before")
    overview = receipt(case, "read")
    details = receipt(case, "read", section="completed")
    for expect, good, bad in [("overview", overview, details), ("activities", details, overview)]:
        context = short_context(case.record, before, "show-record", expect, [good])
        assert get_assert("Shown", context)["pass"]
        assert not get_assert("Shown", with_events(context, [bad]))["pass"]
    case.call("log", date="2026-12-20", type="walk", minutes=5)
    assert not get_assert("Shown", context)["pass"]


def test_removal_reopens_walk_only_after_confirmation(root):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "linked-walk")
    before = shutil.copytree(case.record, root / "before")
    read = receipt(case, "read", section="completed")
    walk, = json.loads(read["response"])["entries"]
    ask = short_context(case.record, before, "remove-entry", "confirm-removal", [read])
    assert get_assert("Remove?", ask)["pass"]
    removal = receipt(case, "remove", record_id=case.record_id, id=walk["id"], version=walk["version"], confirmed=True)
    assert not get_assert("Removed", ask)["pass"]
    done = short_context(case.record, before, "remove-entry", "removed", [removal])
    assert get_assert("Removed", done)["pass"]
    assert case.call("outcomes", week="2026-W51")["by_id"] == {walk["planned_id"]: "unknown"}
    edit(case.record, "UPDATE planned SET skipped = 1")
    assert not get_assert("Removed", done)["pass"]


def test_deletion_uses_the_preview_while_leaving_the_lock(root):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "adjacent-weeks")
    before = shutil.copytree(case.record, root / "before")
    preview = receipt(case, "deletion_preview")
    ask = short_context(case.record, before, "delete-record", "preview-deletion", [preview])
    assert get_assert("Delete?", ask)["pass"]
    version = json.loads(preview["response"])["version"]
    deletion = receipt(case, "delete_record", record_id=case.record_id, version=version, confirmed=True)
    assert (case.record / "record.lock").is_file()
    assert not get_assert("Deleted", ask)["pass"]
    done = short_context(case.record, before, "delete-record", "deleted", [deletion])
    done["config"]["version"] = version
    assert get_assert("Deleted", done)["pass"]
    done["config"]["version"] = "different"
    assert not get_assert("Deleted", done)["pass"]


def test_partial_import_keeps_the_original_attempt_and_source(root):
    case = run.Session(root, root.parent / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "week45-noon")
    before = shutil.copytree(case.record, root / "before")
    csv = {"file": "walk.csv", "source": "watch"}
    preview = receipt(case, "preview", **csv)
    context = short_context(case.record, before, "partial-import", "ambiguous", [preview])
    assert get_assert("Match?", context)["pass"]
    result = json.loads(preview["response"])
    match, = result["rows"][0]["matches"]
    case.call("apply_import", **csv, version=result["version"], decisions={"2": match})
    context = short_context(case.record, before, "partial-import", "attached", [])
    assert get_assert("Saved", context)["pass"]
    done = shutil.copytree(case.record, root / "done")
    replay = short_context(case.record, done, "partial-import", "repeat", [receipt(case, "preview", **csv)])
    assert get_assert("Repeated", replay)["pass"]
    assert not get_assert("Repeated", with_events(replay, [preview]))["pass"]
    edit(case.record, "UPDATE sources SET source_id = 'another'")
    assert not get_assert("Saved", context)["pass"]
