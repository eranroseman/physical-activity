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
def call(root):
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
def record(root, call):
    assert call("setup")["protected"]
    return root / "coaching"
