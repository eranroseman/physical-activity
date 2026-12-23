import json
import shutil
import subprocess

import pytest

from evals import run
from evals.assertions import get_assert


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
    events = list(map(json.loads, (tmp_path / "calls.jsonl").read_text().splitlines()))
    assert [e["operation"] for e in events] == ["log", "summary", "summary", "read"]
    assert [e["simulated"] for e in events] == [False, True, False, False]


def test_summary_retry_checks_actual_calls():
    clock = "2026-12-20T18:00:00-06:00"
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[-1]
    report = expected | {"start": "2026-12-14", "end": "2026-12-20", "open": True,
                         "weeks": [{"counts": expected["counts"]}]}
    summary = {"operation": "summary", "status": 0, "request": json.dumps({"as_of": clock}),
               "response": json.dumps(report)}
    assert run.check_calls({"retry": True}, clock, expected, [summary]) == []
    assert run.check_calls({"retry": True}, clock, expected, [])
    extra_log = {"operation": "log", "status": 1}
    assert run.check_calls({"retry": True}, clock, expected, [extra_log, summary])
    summary["response"] = json.dumps(report | {"open": False})
    assert run.check_calls({"retry": True}, clock, expected, [summary])


def test_case_coverage():
    cases = json.loads((run.HERE / "cases/short.json").read_text())
    case_ids = [case["id"] for case in cases]
    assert len(case_ids) == len(set(case_ids)) == 13
    assert case_ids == [
        "first-log", "postpone", "setback", "barrier", "manual-edit", "cross-week",
        "import-correction", "injury", "revised-week", "corrected-reason", "reminder",
        "partial-import", "queries",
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
    query = {"type": "commandExecution", "command": "python3 -B scripts/activity.py summary"}

    def context(expect="minutes", items=(skill, query), events=(event,)):
        trace = {"items": list(items), "serverRequests": [], "threadId": "one", "turnId": "two"}
        return {"config": {"short": "queries", "workspace": str(root), "before": str(root),
                           "expect": expect, "clock": clock}, "events": events,
                "prompt": json.dumps([{"type": "skill", "path": "plugin/skills/coach/SKILL.md"}]),
                "providerResponse": {"metadata": {"codexAppServer": trace}}}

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
    del missing_calls["events"]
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
        {"fail_summary": True}, clock, expected, [failure, retry],
    )


def test_review_packet_keeps_only_public_messages_in_order():
    trace = [{"type": "agentMessage", "text": "Privacy explanation"},
             {"type": "reasoning", "text": "not a public reply"},
             {"type": "commandExecution", "command": "python3 -B activity.py log",
              "aggregatedOutput": "private output"},
             {"type": "agentMessage", "text": "Saved"}]
    packet = "\n".join(run.public_exchange(trace, "Saved"))
    assert packet.index("Privacy explanation") < packet.index("log") < packet.index("Saved")
    assert packet.count("Saved") == 1
    assert "not a public reply" not in packet and "private output" not in packet


def test_manual_edit_and_correction_reject_a_write(root):
    case = run.Session(root, root / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "evenings")
    run.change_between_turns(case, "edit-wednesday", None, {})
    before = root / "before"
    shutil.copytree(root / "coaching", before / "coaching")
    plan = case.call("week", week="2026-W51")
    config = {"workspace": str(root), "before": str(before), "short": "manual-edit",
              "expect": "conflict", "clock": "2026-12-14T18:00:00-06:00"}
    trace = {"items": [{"type": "commandExecution", "command": "python3 -B activity.py week"}],
             "threadId": "one", "turnId": "two", "serverRequests": []}
    context = {"config": config, "providerResponse": {"metadata": {"codexAppServer": trace}},
               "events": [{"status": 0, "operation": "week", "response": json.dumps(plan)}]}
    assert get_assert("I see 08:00.", context)["pass"]
    case.call("revise", id=plan["active"][0]["id"], changes={"schedule": "12:00"},
              version=plan["versions"]["weeks/2026-W51.md"], confirmed=True)
    assert not get_assert("Saved", context)["pass"]
    config.update(short="corrected-reason", expect="unchanged")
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
    due = case.call("due", **request)
    ids = [i["id"] for i in due["invitations"]]
    assert len(ids) == (2 if variant == "unchanged" else 1)
    sent = {"version": due["version"], "ids": ids}
    result = case.call("acknowledge", **sent)
    config = {"workspace": str(root), "before": str(before), "short": "reminder",
              "expect": "delivery", "clock": now, "variant": variant}
    trace = {"items": [{"type": "commandExecution", "command": "python3 -B activity.py due"}],
             "threadId": "one", "turnId": "two", "serverRequests": []}
    events = [{"operation": op, "status": 0, "request": json.dumps(req), "response": json.dumps(res)}
              for op, req, res in [("due", request, due), ("acknowledge", sent, result)]]
    context = {"config": config, "events": events,
               "providerResponse": {"metadata": {"codexAppServer": trace}}}
    assert get_assert("Invitation", context)["pass"]
    assert not get_assert("Invitation", context | {"events": events[:1]})["pass"]
    assert case.call("due", **request)["invitations"] == []
