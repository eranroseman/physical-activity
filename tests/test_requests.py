import json
import subprocess
import sys

import pytest

from tests.conftest import SCRIPTS


DAY = "2026-12-14"
WALK = {"date": DAY, "type": "walk", "minutes": 10}
PLAN = {"week": "2026-W51", "versions": {}, "confirmed": True}
PLANNED = WALK | {"schedule": "morning", "intensity": "easy"}


@pytest.mark.parametrize("operation, expected", [
    ("status", {"initialized": False}),
    ("summary", {"error": "invalid_input", "field": "start"}),
    ("log", {"error": "invalid_input", "field": "record_id"}),
])
def test_empty_stdin(root, operation, expected):
    result = subprocess.run([sys.executable, "-B", SCRIPTS / "cli.py", operation],
                            cwd=root, input=b"", capture_output=True)
    assert (result.returncode, json.loads(result.stdout), result.stderr) == (int("error" in expected), expected, b"")


@pytest.mark.parametrize("operation, payload, field", [
    ("log", {"date": DAY, "type": "walk"}, "minutes"),
    ("log", WALK | {"minutes": -1}, "minutes"),
    ("plan", PLAN | {"activities": [PLANNED | {"date": "private"}]}, "date"),
    ("revise", {"id": "p-1", "changes": [], "versions": {}, "confirmed": True}, "changes"),
    ("update", {"section": "preferences", "fields": {"check_in_time": "private"}, "version": ""}, "check_in_time"),
    ("reflect", {"date": DAY, "text": {"private": True}}, "text"),
    ("review", {"week": "2026-W51", "answers": {"private": float("nan")}, "complete": True, "version": "new"},
     "answers"),
    ("decide", {"planned_id": "p-1", "decision": "link", "basis": ["private"], "versions": {}}, "basis"),
    ("week", {"week": "private"}, "week"),
    ("summary", {"start": "private", "end": DAY, "as_of": DAY}, "start"),
    ("summary", {"start": DAY, "end": None, "as_of": DAY}, "end"),
    ("read", {"section": "completed", "end": "private"}, "end"),
    ("due", {"now": "private"}, "now"),
    ("reserve", {"now": "2026-12-14T09:00:00+00:00", "scheduled_for": "private"}, "scheduled_for"),
    ("acknowledge", {"ids": ["private"], "version": "private"}, "version"),
    ("preview", {"file": None, "source": "private"}, "file"),
])
def test_invalid_input_names_only_declared_field(record_id, call, operation, payload, field):
    assert call(operation, **payload) == {"error": "invalid_input", "field": field}


@pytest.mark.parametrize("operation, payload", [
    ("status", {"record_id": "private"}),
    ("log", WALK | {"minute": 5}),
    ("log", WALK | {"db": "private"}),
    ("reflect", {"date": DAY, "text": "good", "private": 1}),
    ("update", {"section": "profile", "fields": {"private": 1}, "version": ""}),
    ("plan", PLAN | {"activities": [PLANNED | {"fallback": {"private": 1}}]}),
    ("revise", {"id": "p-1", "changes": {"private": 1}, "versions": {}, "confirmed": True}),
    ("review", {"week": "2026-W51", "answers": {" ": "private"}, "complete": False, "version": "new"}),
])
def test_unknown_names_are_never_echoed(record_id, call, operation, payload):
    assert call(operation, **payload) == {"error": "invalid_input", "unknown_field": True}


def test_review_topics_are_free_form(record_id, call):
    answers = {"private": {"helped": True}}
    assert "id" in call("review", week="2026-W51", answers=answers, complete=False, version="new")
    assert call("read", section="reviews")["entries"][0]["answers"] == answers


def test_correction_names_bad_field(record_id, call):
    saved = call("log", **WALK)
    change = {"id": saved["id"], "version": saved["version"]}
    assert call("correct", **change, fields={"minutes": "private"}) == {"error": "invalid_input", "field": "minutes"}
    assert call("correct", **change, fields={"private": 1}) == {"error": "invalid_input", "unknown_field": True}


def test_deep_json_returns_one_private_error(root):
    body = b"[" * 2000 + b'"private"' + b"]" * 2000
    result = subprocess.run([sys.executable, "-B", SCRIPTS / "cli.py", "status"],
                            cwd=root, input=body, capture_output=True)
    assert (result.returncode, result.stderr) == (1, b"")
    assert json.loads(result.stdout) == {"error": "invalid_input"}
