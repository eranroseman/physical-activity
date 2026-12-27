import json
from pathlib import Path
import subprocess
import sys

import pytest

import cli
from evals.evidence import MARKER, OPERATIONS, TurnEvidence, provider_trace


A, B, C = "a" * 32, "b" * 32, "c" * 32


def test_skipped_log_is_silent_and_overlapping_message_is_unverified():
    from evals.evidence import TurnEvidence
    key = "a" * 32
    skipped = {"id": "skip", "type": "commandExecution", "command": "false && cli.py log"}
    message = {"id": "m", "type": "agentMessage", "text": "Privacy explanation"}
    saved = {"id": "cmd", "type": "commandExecution", "aggregatedOutput": "ACTIVITY_EVAL_CALL=" + key}
    call = {"call_id": key, "operation": "log", "status": 0, "simulated": False,
            "request": "{}", "response": '{"id":"a-walk"}'}
    def event(phase, item):
        return {"method": "item/" + phase, "params": {"threadId": "t", "turnId": "u", "item": item}}
    trace = {"threadId": "t", "turnId": "u", "serverRequests": [], "items": [skipped, message, saved]}
    start = event("started", {"id": "cmd", "type": "commandExecution"})
    said = event("completed", message)
    for pair, expected in [([said, start], "before"), ([start, said], "unknown")]:
        trace["notifications"] = [event("completed", skipped), *pair, event("completed", saved)]
        turn = TurnEvidence.from_trace(trace, [call], "Saved")
        assert turn.successful("log") == [call]
        assert turn.order("m", key) == expected
        text = "\n".join(turn.public_exchange())
        assert text.count("log") == 1 and key not in text and "false &&" not in text


def message(name, text):
    return {"id": name, "type": "agentMessage", "text": text}


def command(name, *keys):
    return {"id": name, "type": "commandExecution", "command": "private command",
            "aggregatedOutput": "\n".join(["private output", *(MARKER + key for key in keys)])}


def receipt(key, operation="log", status=0, simulated=False):
    return {"call_id": key, "operation": operation, "status": status, "simulated": simulated,
            "request": '{"record_id": "private record"}', "response": "private response"}


def event(phase, item, turn="u"):
    return {"method": "item/" + phase, "params": {"threadId": "t", "turnId": turn, "item": item}}


def in_sequence(*items, turn="u"):
    return [event(phase, item, turn) for item in items for phase in ("started", "completed")]


def interpret(items, calls, notifications=None):
    trace = {"threadId": "t", "turnId": "u", "serverRequests": [], "items": items,
             "notifications": in_sequence(*items) if notifications is None else notifications}
    return TurnEvidence.from_trace(trace, calls, "Saved")


def test_missing_trace_differs_from_no_calls():
    missing = interpret([message("m", "Saved")], None)
    with pytest.raises(ValueError, match="untested"):
        missing.operations("log")
    assert "missing receipts" in "\n".join(missing.public_exchange())
    none = interpret([message("m", "Saved")], [])
    assert none.operations("log") == none.successful("log") == []
    assert "missing" not in "\n".join(none.public_exchange())
    unseen = TurnEvidence.from_trace({}, [receipt(A)], "Saved")
    assert "untested" in unseen.problem
    assert unseen.successful("log") == [receipt(A)]
    assert "timing unverified · log (succeeded)" in "\n".join(unseen.public_exchange())


@pytest.mark.parametrize("calls", [
    [receipt(None)], [{"operation": "log", "status": 0}], [receipt("short")],
    [receipt(A, "status"), receipt(A)], [receipt(B)],
])
def test_absent_or_duplicate_ids_cannot_prove_a_sequence(calls):
    items = [message("m", "Privacy"), command("cmd", A)]
    turn = interpret(items, calls)
    for read in (turn.operations, turn.successful, turn.message_order):
        with pytest.raises(ValueError, match="untested"):
            read("log")
    text = "\n".join(turn.public_exchange())
    assert "timing unverified" in text and text.count("log (") == 1


def test_duplicate_marker_keeps_timing_unknown():
    said = message("m", "Privacy")
    for commands in ([command("cmd", A, A)], [command("one", A), command("two", A)], [command("cmd")]):
        turn = interpret([said, *commands], [receipt(A)])
        assert turn.order("m", A) == "unknown"
        assert turn.successful("log") == [receipt(A)]
        assert "\n".join(turn.public_exchange()).count("log (succeeded)") == 1


def test_missing_repeated_or_foreign_events_keep_timing_unknown():
    said, saved = message("m", "Privacy"), command("cmd", A)
    items = [said, saved]
    complete = in_sequence(*items)
    assert interpret(items, [receipt(A)], complete).order("m", A) == "before"
    for notifications in ([], complete[2:], complete[:2], complete[:3], complete[:2] + complete[3:],
                          complete + complete[2:3], complete + complete[1:2],
                          in_sequence(*items, turn="other"),
                          in_sequence(said) + in_sequence(saved, turn="other")):
        assert interpret(items, [receipt(A)], notifications).order("m", A) == "unknown"
    late = in_sequence(saved) + [event("completed", said)]
    assert interpret(items, [receipt(A)], late).order("m", A) == "unknown"
    turn = interpret(items, [receipt(A)])
    assert turn.order("m", B) == turn.order("other", A) == "unknown"


def test_several_calls_in_one_command():
    calls = [receipt(A, "status"), receipt(B, "setup"), receipt(C)]
    turn = interpret([message("m", "Privacy"), command("cmd", A, B, C), message("n", "Saved")], calls)
    assert [turn.order("m", call["call_id"]) for call in calls] == ["before"] * 3
    assert [turn.order("n", call["call_id"]) for call in calls] == ["after"] * 3
    assert turn.public_exchange()[1] == (
        "*Activity calls · status (succeeded), setup (succeeded), log (succeeded)*")


def test_message_after_save():
    turn = interpret([command("cmd", A), message("m", "Saved")], [receipt(A)])
    assert turn.order("m", A) == "after"
    assert turn.message_order("log") == ["after"]
    calls, said = turn.public_exchange()
    assert "log (succeeded)" in calls and "> Saved" in said


def test_failed_and_simulated_calls_are_not_successes():
    calls = [receipt(A, "summary", status=1, simulated=True), receipt(B, "summary")]
    turn = interpret([command("one", A), command("two", B), message("m", "Saved")], calls)
    assert turn.operations("summary") == calls
    assert turn.successful("summary") == calls[1:]
    assert "summary (simulated failure), summary (succeeded)" in turn.public_exchange()[0]
    for call in (receipt(A, status=1), receipt(A, simulated=True), receipt(A, status=None)):
        assert interpret([], [call]).successful("log") == []


def test_exchange_publishes_only_messages_and_known_labels():
    text = "Privacy  explanation\n\n- kept *verbatim*"
    items = [message("m", text), {"id": "r", "type": "reasoning", "text": "private reasoning"},
             command("cmd", A), message("n", "Saved")]
    exchange = "\n".join(interpret(items, [receipt(A, "private operation")]).public_exchange())
    assert "> Privacy  explanation\n> \n> - kept *verbatim*" in exchange
    assert exchange.count("Saved") == 1 and "unknown (succeeded)" in exchange
    assert "private" not in exchange and A not in exchange


@pytest.mark.skip(reason="cli.py regains its commands one task at a time. Task 9 restores this.")
def test_known_labels_match_the_commands():
    assert OPERATIONS == cli.OPERATIONS.keys()


def test_provider_trace_reads_notifications_from_the_raw_response():
    trace = {"threadId": "t", "turnId": "u", "items": []}
    response = {"metadata": {"codexAppServer": trace}, "raw": json.dumps({"notifications": [1]})}
    assert provider_trace(response) == trace | {"notifications": [1]}
    assert provider_trace(None) == {"notifications": []}


@pytest.mark.parametrize("flags", [[], ["-I"]])
def test_assertions_load_by_absolute_path(tmp_path, flags):
    path = Path(__file__).resolve().parents[1] / "evals/assertions.py"
    script = f"""import importlib.util, sys
sys.path.insert(0, {str(path.parent)!r})
spec = importlib.util.spec_from_file_location("assertions", {str(path)!r})
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
assert callable(module.get_assert)"""
    subprocess.run([sys.executable, *flags, "-c", script], cwd=tmp_path, check=True)
