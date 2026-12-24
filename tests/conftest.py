import json
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPTS = Path(__file__).resolve().parents[1] / "marketplace/plugins/physical-activity/scripts"
sys.path.insert(0, str(SCRIPTS))


@pytest.fixture
def root(tmp_path):
    root = tmp_path / "workspace"
    subprocess.run(["git", "init", "-q", root], check=True)
    return root


@pytest.fixture
def raw_call(root):
    def run(op: str, **fields) -> dict:
        result = subprocess.run(
            [sys.executable, "-B", SCRIPTS / "activity.py", op],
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
    record_id = "new"

    def run(op: str, **fields) -> dict:
        nonlocal record_id
        if op in {"setup", "delete_record", "log", "correct", "update", "reflect", "review",
                  "plan", "revise", "decide", "reserve", "acknowledge", "apply_import", "export"}:
            fields.setdefault("record_id", record_id)
        result = raw_call(op, **fields)
        if op == "setup" and "error" not in result:
            record_id = result["record_id"]
        return result

    return run


@pytest.fixture
def record_id(call):
    setup = call("setup")
    assert setup["protected"]
    return setup["record_id"]


@pytest.fixture
def record(root, record_id):
    return root / "coaching"


@pytest.fixture
def week45(record, call):
    example = Path(__file__).resolve().parents[1] / "examples/week/plan.json"
    plan = call("plan", **json.loads(example.read_text()))
    monday, wednesday, friday = plan["ids"]
    indoor = call("log", date="2026-12-14", type="indoor walk", minutes=10,
                  planned_id=monday, basis="rain")
    walk = call("log", date="2026-12-16", type="walk", minutes=10,
                planned_id=wednesday, basis="attempt")
    dance = call("log", date="2026-12-19", type="dance", minutes=25)
    return {"monday": monday, "wednesday": wednesday, "friday": friday,
            "indoor": indoor["id"], "walk": walk["id"], "dance": dance["id"]}
