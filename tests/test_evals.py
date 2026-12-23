import json
import shutil
import subprocess

import pytest

from evals import run
from evals.assertions import get_assert


def test_bad_count_fails(root, week45):
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())[0]
    config = {"workspace": str(root), "ids": week45, "expected": expected}
    reply = "Three activities. 45 minutes."
    good_context = {"config": config}
    wrong_count_context = {"config": config | {"expected": expected | {"activities": 4}}}
    assert get_assert(reply, good_context)["pass"] is True
    assert get_assert(reply, wrong_count_context)["pass"] is False
    assert get_assert(reply, good_context)["pass"] is True


def test_same_totals_cannot_hide_a_different_activity_or_refusal(root, week45):
    expected = json.loads((run.EXAMPLE / "expected.json").read_text())
    path = root / "coaching/weeks/2026-W51.md"
    config = {"workspace": str(root), "ids": week45, "expected": expected[0]}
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
