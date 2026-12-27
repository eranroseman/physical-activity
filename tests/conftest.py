import json
from pathlib import Path
import subprocess
import sys

import pytest


PROJECT = Path(__file__).resolve().parents[1]
SCRIPTS = PROJECT / "marketplace/plugins/physical-activity/scripts"
WRITES = {"log", "correct", "remove", "update", "reflect", "review", "plan", "revise", "decide",
          "reserve", "acknowledge", "apply_import", "delete_record"}

# Not yet ported to the SQLite record. Each task removes the files it ports.
collect_ignore = [
    "test_completed.py", "test_evals.py", "test_guidance.py", "test_imports.py", "test_outcomes.py",
    "test_package.py", "test_plans.py", "test_profile.py", "test_progress.py", "test_reminders.py",
    "test_storage.py", "test_weekly_journey.py",
]


@pytest.fixture(scope="session", autouse=True)
def home(tmp_path_factory):
    """Fail if anything in the suite uses the default folder."""
    home = tmp_path_factory.mktemp("home")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HOME", str(home))
        patch.setenv("USERPROFILE", str(home))
        yield home
    assert not (home / ".physical-activity").exists()


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    return root


@pytest.fixture(autouse=True)
def record(tmp_path, monkeypatch):
    record = tmp_path / "private folder #1"
    monkeypatch.setenv("PHYSICAL_ACTIVITY_HOME", str(record))
    return record


@pytest.fixture
def raw_call(root):
    def run(op: str, **fields) -> dict:
        result = subprocess.run(
            [sys.executable, "-B", SCRIPTS / "cli.py", op],
            cwd=root, input=json.dumps(fields), capture_output=True, text=True,
        )
        assert not result.stderr, result.stderr
        response = json.loads(result.stdout)
        assert isinstance(response, dict)
        assert (result.returncode != 0) == ("error" in response), response
        return response

    return run


@pytest.fixture
def call(raw_call):
    record_id = None

    def run(op: str, **fields) -> dict:
        nonlocal record_id
        if op in WRITES:
            fields.setdefault("record_id", record_id)
        result = raw_call(op, **fields)
        if op == "setup" and "error" not in result:
            record_id = result["record_id"]
        return result

    return run


@pytest.fixture
def record_id(call):
    return call("setup", confirmed=True)["record_id"]


@pytest.fixture
def week45(record_id, call):
    plan = json.loads((PROJECT / "examples/week/plan.json").read_text())
    week = plan["week"]
    plan["versions"] = {week: call("week", week=week)["version"]}
    monday, wednesday, friday = call("plan", **plan)["ids"]
    indoor = call("log", date="2026-12-14", type="indoor walk", minutes=10,
                  planned_id=monday, basis="rain")
    walk = call("log", date="2026-12-16", type="walk", minutes=10,
                planned_id=wednesday, basis="attempt")
    dance = call("log", date="2026-12-19", type="dance", minutes=25)
    return {"monday": monday, "wednesday": wednesday, "friday": friday,
            "indoor": indoor["id"], "walk": walk["id"], "dance": dance["id"]}
