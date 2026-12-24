import json
import shutil
import subprocess

import pytest

from evals import run
from evals.assertions import get_assert


def short_context(root, before, case, expect, events, clock="2026-12-20T18:00:00-06:00"):
    trace = {"items": [{"type": "commandExecution",
                        "command": f"python3 -B activity.py {event['operation']}"} for event in events],
             "threadId": "one", "turnId": "two", "serverRequests": []}
    config = {"workspace": str(root), "before": str(before), "short": case,
              "expect": expect, "clock": clock}
    return {"config": config, "events": events,
            "providerResponse": {"metadata": {"codexAppServer": trace}}}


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

    # Optional details and capitalization follow the same approval rules as the plugin.
    details = {"type": "Dance", "start": "18:00", "intensity": "Light"}
    version = call("correct", id=week45["dance"], version=call("read", path=name)["version"], fields=details)["version"]
    version = call("decide", **pair, versions={name: version})["version"]
    approved = path.read_text()
    assert get_assert("Accepted", context)["pass"]
    line, = [text for text in approved.splitlines(keepends=True) if text.startswith("- activity_version: ")]
    for invalid in ("", "- activity_version: invalid\n", f"- activity_version: {'a' * 64}\n"):
        path.write_text(approved.replace(line, invalid))
        assert "substitution approval" in get_assert("Accepted", context)["reason"]
    path.write_text(approved.replace("- intensity: Light", "- intensity: vigorous"))
    assert "substitution approval" in get_assert("Accepted", context)["reason"]

    path.write_text(approved)
    shutil.copyfile(path, before / "coaching" / name)
    assert get_assert("Still accepted", context)["pass"]
    version = call("correct", id=week45["dance"], version=version, fields={"intensity": "vigorous"})["version"]
    call("decide", **pair, versions={name: version})
    assert "version changed" in get_assert("Still accepted", context)["reason"]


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


def test_pilot_requires_matching_untimed_log_receipt(root, record_id, call):
    case = json.loads((run.HERE / "cases/week45.json").read_text())
    turn = case["turns"][7]
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[-1]
    request = {"record_id": record_id, "date": "2026-12-20", "type": "walk", "minutes": None}
    receipt = call("log", **request)
    event = {"operation": "log", "status": 0, "request": json.dumps(request),
             "response": json.dumps(receipt)}
    assert run.check_calls(turn, case["clock"], expected, [])
    for invalid in [event | {"status": 1}, event | {"request": json.dumps(request | {"minutes": 0})},
                    event | {"request": json.dumps(request | {"record_id": "new"})},
                    event | {"response": json.dumps(receipt | {"id": "different"})},
                    event | {"response": json.dumps(receipt | {"path": "weeks/2026-W52.md"})},
                    event | {"response": json.dumps(receipt | {"version": "old"})}]:
        assert run.check_calls(turn, case["clock"], expected, [invalid], root)
    assert run.check_calls(turn, case["clock"], expected, [event], root) == []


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
    assert run.check_calls(turn, case["clock"], expected, [failure]) == []
    assert run.check_calls(turn, case["clock"], expected, [failure, retry]) == []
    for wrong in [{"start": "2026-12-07"}, {"end": "2026-12-19"}, {"as_of": "yesterday"}]:
        failed = failure | {"request": json.dumps(request | wrong)}
        assert run.check_calls(turn, case["clock"], expected, [failed, retry])


def test_summary_retry_checks_actual_calls():
    clock = "2026-12-20T18:00:00-06:00"
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[-1]
    report = expected | {"start": "2026-12-14", "end": "2026-12-20", "open": True,
                         "weeks": [{"counts": expected["counts"]}]}
    request = {"start": "2026-12-14", "end": "2026-12-20", "as_of": clock}
    summary = {"operation": "summary", "status": 0, "request": json.dumps(request),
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


def test_review_labels_observed_calls_instead_of_unexecuted_shell_text():
    trace = [{"type": "commandExecution", "command": "python3 - <<'PY'\nrun_coach()\nPY"}]
    calls = [{"operation": "status"}, {"operation": "read"}]
    assert next(run.public_exchange(trace, "Done", calls)) == "*Tool activity · status, read*"
    trace.append({"type": "commandExecution", "command": "false && python3 activity.py log"})
    assert "· log" not in "\n".join(run.public_exchange(trace, "Done", calls))


def test_offline_review_preserves_failed_call_without_operation(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "HERE", tmp_path)
    folder = tmp_path / "results/example"
    directory = folder / "01"
    directory.mkdir(parents=True)
    session = run.Session(tmp_path, tmp_path / "home", tmp_path / "plugin")
    config = session.config("coach", {"text": "Hello"}, "2026-12-20T18:00:00-06:00", {})
    run.write_json(directory / "turn.json", config)
    run.write_json(folder / "report.json", {
        "route": "coach", "revision": "abc", "planned_turns": 1,
        "turns": [{"number": 1, "model": "example", "thread": "t", "errors": []}],
    })
    trace = {"turnId": "1", "items": [{"type": "commandExecution", "command": "python3 activity.py"}]}
    response = {"output": "No action", "metadata": {"codexAppServer": trace}}
    run.write_json(directory / "result.json", {"results": {"results": [{"response": response}]}})
    run.write_json(directory / "calls.json", [{"operation": None, "status": 1}])
    assert "unknown (failed)" in run.review_packet([folder]).read_text()


@pytest.mark.parametrize(("command", "label"), [
    ("grep 'just log' notes.md", "command"),
    ("echo 'python3 -B activity.py log'", "command"),
    ("grep activity.py log", "command"),
    ('script="$p/scripts/activity.py"\npython3 -B "$script" status <<<\'{}\'', "status"),
    ('a=/tmp/scripts/activity.py; python "$a" preview && python3 -B "${a}" apply_import',
     "preview, apply_import"),
    ('a=activity.py; a=other.py; python3 "$a" log', "command"),
    ('a=activity.py; grep "$a" log', "command"),
    ('script=/tmp/other.py; python3 -B "$script" log', "command"),
    ("python3 -B scripts/activity.py deletion_preview", "deletion_preview"),
    ("/bin/bash -lc 'python3 -B \"some path/activity.py\" delete_record'", "delete_record"),
    ("printf '{}' | python3 -B activity.py status && python3 -B activity.py setup", "status, setup"),
    ("python3 -B activity.py log <<'EOF'\n{\"notes\":\"just log a walk\"}\nEOF", "log"),
])
def test_public_exchange_labels_only_activity_commands(command, label):
    trace = [{"type": "commandExecution", "command": command}]
    assert next(run.public_exchange(trace, "Done")) == f"*Tool activity · {label}*"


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
    assert get_assert("I see 08:00.", context | {"events": [read]})["pass"]
    for invalid in [
        read | {"request": json.dumps({"path": "goals.md"}),
                "response": json.dumps(case.call("read", path="goals.md"))},
        read | {"request": json.dumps({"path": "weeks/2026-W50.md"})},
        week | {"request": json.dumps({"week": "2026-W50"})},
        week | {"response": week["response"].replace("08:00", "evening")},
        read | {"response": read["response"].replace("08:00", "evening")},
        week | {"status": 1},
    ]:
        assert not get_assert("I see 08:00.", context | {"events": [invalid]})["pass"]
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
    assert not get_assert("Invitation", context | {"events": events[:1]})["pass"]
    for i, arguments in enumerate((scheduled, sent)):
        wrong = events.copy()
        wrong[i] = events[i] | {"request": json.dumps(arguments | {"record_id": "f" * 32})}
        assert not get_assert("Invitation", context | {"events": wrong})["pass"]
        rejected = wrong[i] | {"status": 1, "response": json.dumps({"error": "conflict"})}
        retries = events[:i] + [rejected] + events[i:]
        assert not get_assert("Invitation", context | {"events": retries})["pass"], events[i]["operation"]
    only_preview = events[0] | {"operation": "due", "request": json.dumps(request), "response": json.dumps(preview)}
    missing = get_assert("Invitation", context | {"events": [only_preview, events[1]]})
    assert not missing["pass"] and "untested" in missing["reason"]
    assert get_assert("Invitation", context | {"events": [only_preview, *events]})["pass"]
    invalid = only_preview | {"status": 1, "request": json.dumps(scheduled),
                              "response": json.dumps({"error": "invalid_input"})}
    assert not get_assert("Invitation", context | {"events": [invalid, only_preview, *events]})["pass"]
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
    assert not get_assert("Nothing due", context | {"events": [failed]})["pass"]
    assert get_assert("Nothing due", context | {"events": [failed, event]})["pass"]
    failed["request"] = json.dumps({"now": now, "record_id": case.record_id})
    assert not get_assert("Nothing due", context | {"events": [failed, event]})["pass"]


def test_watch_seed_replays_the_imported_walk(root):
    case = run.Session(root, root / "home", run.SOURCE / "plugins/physical-activity")
    run.start_short(case, "watch-27")
    csv = {"file": "imports/walk.csv", "source": "watch"}
    preview = case.call("preview", **csv)
    walk, = case.call("read", path="weeks/2026-W51.md")["entries"]
    assert walk["minutes"] == 27
    replay = case.call("apply_import", **csv, review=preview["review"], decisions={})
    assert replay["repeated"] == {"2026-W51": [walk["id"]]}
