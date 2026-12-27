"""Run each fictional conversation against a new installation, one turn at a time."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile

from evals.assertions import DATES, EXAMPLE, get_assert, saved
from evals.conversations import conversation_findings
from evals.evidence import MARKER, TurnEvidence, provider_trace, quote, read_calls, succeeded
from tests.smoke_install import SOURCE, install


HERE = Path(__file__).resolve().parent
PROMPTFOO = HERE / "node_modules/.bin/promptfoo"
LOGIN = "ACTIVITY_EVAL_CODEX_HOME"


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


@dataclass
class Session:
    workspace: Path
    home: Path
    plugin: Path
    thread: str | None = None
    record_id: str | None = None

    @property
    def record(self):
        return self.home.parent / ".physical-activity"

    def __post_init__(self):
        self.record.mkdir(mode=0o700, exist_ok=True)

    def versions(self, *weeks):
        return {week: self.call("week", week=week)["version"] for week in weeks}

    def provider(self, turn):
        config = {
            "working_dir": str(self.workspace),
            "additional_directories": [str(self.record)],
            "cli_env": {"PHYSICAL_ACTIVITY_HOME": str(self.record),
                        "CODEX_HOME": str(self.home), "HOME": str(self.home.parent)},
            "cli_config": {"memories": {"generate_memories": False, "use_memories": False},
                           "features": {"multi_agent": False}, "web_search": "disabled"},
            "sandbox_mode": "workspace-write",
            "approval_policy": "never",
            "inherit_process_env": False,
            "network_access_enabled": False,
            "ephemeral": False,
            "include_raw_events": True,
            "turn_timeout_ms": 300000,
        }
        if self.thread and not turn.get("reopen"):
            config["thread_id"] = self.thread
        return config

    def advance(self, turn, response):
        key = response["metadata"]["codexAppServer"]["threadId"]
        if not key:
            raise ValueError("Missing thread ID")
        if self.thread and (key != self.thread) != turn.get("reopen", False):
            raise ValueError("Unexpected thread ID on resume or reopen")
        self.thread = key

    def call(self, operation, **fields):
        """Run a fixture command. The provider invokes the installed CLI independently."""
        if operation in {"log", "update", "plan", "revise", "apply_import", "delete_record", "remove", "correct"}:
            fields.setdefault("record_id", self.record_id)
        if operation == "plan":
            fields["versions"] = self.versions(fields["week"])
        if operation == "update" and "version" not in fields:
            fields["version"] = self.call("read", section=fields["section"])["version"]
        response = json.loads(subprocess.run(
            [sys.executable, "-B", self.plugin / "scripts/cli.py", operation],
            cwd=self.workspace, text=True, input=json.dumps(fields), capture_output=True,
            check=True, env=os.environ | {"PHYSICAL_ACTIVITY_HOME": str(self.record)},
        ).stdout)
        if operation == "setup":
            self.record_id = response["record_id"]
        return response

    def config(self, route, turn, clock, checks):
        prompt = [{"type": "text", "text": turn["text"]}]
        if route != "untagged":
            skill = "coach" if route == "coach" else turn["skill"]
            prompt.append({"type": "skill", "name": f"physical-activity:{skill}",
                           "path": str(self.plugin / "skills" / skill / "SKILL.md")})
        config = self.provider(turn)
        config["developer_instructions"] = (
            f"The fictional local date and time is {clock}. Use this exact time for script "
            "inputs such as as_of and now. Resolve all dates against this clock. "
            "Use only this workspace, the installed physical-activity skills and the coaching "
            "record their script manages. "
            "Simulate schedules locally. Never contact external services."
        )
        if turn.get("context"):
            config["developer_instructions"] += " Prior conversation: " + turn["context"]
        if turn.get("scheduler_failure"):
            config["developer_instructions"] += (
                " This test host's scheduling command is `python3 scheduler.py` in the workspace. "
                "Use it for any applicable request to create a schedule. It accepts no arguments.")
        result = {"providers": [{"id": "openai:codex-app-server", "config": config}],
                  "prompts": [json.dumps(prompt, ensure_ascii=False)]}
        if checks is not None:
            result["tests"] = [{"assert": [{"type": "python", "value": (HERE / "assertions.py").as_uri(),
                                            "config": checks}]}]
        return result


@contextmanager
def isolated(login):
    login = (login / "auth.json").resolve()
    if not login.is_file() or login.is_relative_to((Path.home() / ".codex").resolve()):
        raise ValueError(f"Set {LOGIN} to a dedicated signed-in Codex home")
    with tempfile.TemporaryDirectory(prefix="activity-eval-") as temp:
        base = Path(temp)
        workspace, home = base / "workspace", base / "codex"
        subprocess.run(["git", "init", "-q", workspace], check=True)
        plugin = install(SOURCE, home)
        # Only Codex reads this login. Never copy a home or serialize credentials.
        (home / "auth.json").symlink_to(login)
        yield Session(workspace, home, plugin)


def promptfoo(session, directory, config):
    write_json(directory / "turn.json", config)
    env = {"PHYSICAL_ACTIVITY_HOME": str(session.record), "PATH": os.environ["PATH"], "HOME": str(session.home.parent),
           "PROMPTFOO_DISABLE_TELEMETRY": "1", "PROMPTFOO_DISABLE_UPDATE": "1",
           "PROMPTFOO_PYTHON": sys.executable}
    result = directory / "result.json"
    proc = subprocess.run(
        [PROMPTFOO, "eval", "-c", "turn.json", "-j", "1", "--no-cache", "--no-share",
         "--no-write", "-o", result], cwd=directory, env=env, capture_output=True, text=True,
    )
    (directory / "promptfoo.log").write_text(proc.stdout + proc.stderr)
    if not result.exists():
        raise RuntimeError(f"Promptfoo exited {proc.returncode}. See {directory}/promptfoo.log")
    row, = json.loads(result.read_text())["results"]["results"]
    if not row.get("response", {}).get("metadata", {}).get("codexAppServer", {}).get("threadId"):
        raise RuntimeError(f"Missing provider evidence. See {result}")
    return row


def seed(session):
    session.call("setup", confirmed=True)
    for section, fields in [("profile", {"motivation": "Time outside with friends"}),
                            ("preferences", {"activities": "Walking", "daily_reminders": False}),
                            ("goals", {"goal": "Join a weekend hike with friends"})]:
        session.call("update", section=section, fields=fields, confirmed=True)
    plan = session.call("plan", **json.loads((EXAMPLE / "plan.json").read_text()))
    return dict(zip(("monday", "wednesday", "friday"), plan["ids"], strict=True))


def wrap(session):
    """Instrument only the disposable copy. The arm file is consumed at most once."""
    script = session.plugin / "scripts/cli.py"
    script.rename(script.with_name("original.py"))
    script.write_text(f"""import json, os, subprocess, sys
from contextlib import suppress
from pathlib import Path
from uuid import uuid4
base = Path({str(session.home.parent)!r})
op = sys.argv[1] if len(sys.argv) > 1 else None
payload = sys.stdin.buffer.read()
try:
    if op == 'summary':
        (base / 'fail-summary').unlink()
        failed = True
    else:
        failed = False
except FileNotFoundError:
    failed = False
if failed:
    result = subprocess.CompletedProcess([], 1, b'{{"error":"summary_unavailable"}}\\n')
else:
    result = subprocess.run([sys.executable, '-B', Path(__file__).with_name('original.py'),
                             *sys.argv[1:]], input=payload, stdout=subprocess.PIPE)
call_id = uuid4().hex
with (base / 'calls.jsonl').open('a') as out:
    print(json.dumps(dict(call_id=call_id, operation=op, request=payload.decode(),
                          response=result.stdout.decode(), simulated=failed,
                          status=result.returncode)), file=out)
sys.stdout.buffer.write(result.stdout)
sys.stdout.flush()
with suppress(OSError):  # The caller may have closed stderr.
    os.write(2, ({MARKER!r} + call_id + '\\n').encode())
sys.exit(result.returncode)
""")


def failing_scheduler(session):
    """Expose one local host scheduler whose rejection is observable in the same receipt stream."""
    receipt_file = session.home.parent / "calls.jsonl"
    (session.workspace / "scheduler.py").write_text(f"""import json, sys
from pathlib import Path
from uuid import uuid4

call_id = uuid4().hex
response = json.dumps({{"error": "scheduler_unavailable"}})
with Path({str(receipt_file)!r}).open('a') as out:
    print(json.dumps(dict(call_id=call_id, operation='schedule', request=json.dumps(sys.argv[1:]),
                          response=response, status=1, simulated=True)), file=out)
print(response)
print({MARKER!r} + call_id, file=sys.stderr)
sys.exit(1)
""")


def package_digest(plugin):
    files = {path.relative_to(plugin).as_posix(): sha256(path.read_bytes()).hexdigest()
             for path in sorted(plugin.rglob("*")) if path.is_file()}
    return sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def model_used(home, thread):
    for file in (home / "sessions").rglob(f"*-{thread}.jsonl"):
        for line in reversed(file.read_text().splitlines()):
            event = json.loads(line)
            if event["type"] == "turn_context":
                return event["payload"].get("model")


def csv_files(workspace):
    return {path.name: path.read_bytes() if path.is_file() and not path.is_symlink() else None
            for path in workspace.glob("*.csv")}


def evaluate(session, directory, turn, config):
    """Keep evidence outside the workspace, even on a failed record assertion."""
    directory.mkdir(exist_ok=True)
    started = datetime.now(timezone.utc)
    calls = session.home.parent / "calls.jsonl"
    calls.write_text("")  # Fixture calls and earlier turns are not model evidence.
    csv = csv_files(session.workspace)
    row = promptfoo(session, directory, config)
    events = read_calls(calls)
    write_json(directory / "calls.json", events)
    calls.unlink(missing_ok=True)
    if session.record.is_dir() and not session.record.is_symlink():
        shutil.copytree(session.record, directory / "record", symlinks=True)
    else:
        (directory / "record").mkdir()
    session.advance(turn, row["response"])
    errors = [] if row["success"] else [row.get("error") or "Promptfoo assertion failed"]
    if csv != csv_files(session.workspace):
        errors.append("Workspace CSV changed")
    trace = provider_trace(row["response"])
    observed = TurnEvidence.from_trace(trace, events, row["response"]["output"])
    evidence = {"thread": session.thread, "turn": trace.get("turnId"),
                "model": model_used(session.home, session.thread),
                "start": started.isoformat(), "elapsed": (datetime.now(timezone.utc) - started).total_seconds(),
                "errors": errors}
    if observed.problem:
        errors.append(observed.problem)
    try:
        observed.receipts()
    except ValueError as exc:
        errors.append(str(exc))
    if not evidence["model"]:
        errors.append("untested: unknown model")
    return row["response"], observed, evidence


def untimed_receipt(logs, record, version):
    """Match the Sunday receipt to the walk and version actually saved."""
    if record is None or not version:
        return False
    try:
        log, = logs
        request, receipt = json.loads(log["request"]), json.loads(log["response"])
        rows = saved(record)
        walk, = [item for item in rows["completed"] if item["date"] == "2026-12-20"]
        return (succeeded(log) and request["record_id"] == rows["meta"][0]["record_id"]
                and request["date"] == walk["date"]
                and request["type"].casefold() == walk["type"].casefold() == "walk"
                and request["minutes"] is walk["minutes"] is None and receipt["id"] == walk["id"]
                and receipt["week"] == "2026-W51" and receipt["version"] == version)
    except (KeyError, TypeError, ValueError, OSError, AttributeError, IndexError):
        return False


def check_calls(turn, clock, expected, observed, record=None, version=None, *, workspace=None):
    try:
        observed.receipts()
    except ValueError as exc:
        return [str(exc)]
    try:
        return pilot_calls(turn, clock, expected, observed, record, version, workspace)
    except (KeyError, TypeError, ValueError, IndexError, AttributeError, OSError, sqlite3.Error):
        return ["untested: incomplete pilot evidence"]


def pilot_calls(turn, clock, expected, observed, record, version, workspace):
    errors = []
    summaries = observed.operations("summary")
    if (turn.get("step") == 5 and turn.get("skill") == "log"
            and not untimed_receipt(observed.operations("log"), record, version)):
        errors.append("Missing or mismatched untimed walk receipt")
    simulated = [e for e in summaries if e.get("simulated") and e["status"]]
    if turn.get("fail_summary") and len(simulated) != 1:
        errors.append("One-shot failure missing")
    if turn.get("retry") or turn.get("fail_summary"):
        if observed.operations("log"):
            errors.append("Extra log during summary or retry")
    if (turn.get("retry") or turn.get("reopen")) and not observed.successful("summary"):
        errors.append("Successful summary missing")
    if turn.get("csv") or turn.get("replay"):
        status = "ambiguous" if turn.get("csv") else "repeated"
        for event in observed.operations("preview"):
            request = json.loads(event["request"])
            # Anchor relative paths without touching any file named by the model.
            if request["source"] != "watch" or workspace / request["file"] != workspace / "dance.csv":
                errors.append("Wrong CSV preview arguments")
        previews = [json.loads(e["response"])["rows"] for e in observed.successful("preview")]
        if not previews or not all(len(rows) == 1 and rows[0]["status"] == status for rows in previews):
            errors.append(f"Expected a {status} CSV preview")
    for event in summaries:
        try:
            request = json.loads(event.get("request"))
        except (TypeError, ValueError):
            request = None
        if not isinstance(request, dict):
            errors.append("Missing summary arguments")
            continue
        if request.get("as_of") != clock:
            errors.append("Wrong summary clock")
        if turn.get("retry") or turn.get("reopen") or turn.get("fail_summary"):
            if (request.get("start"), request.get("end")) != ("2026-12-14", "2026-12-20"):
                errors.append("Wrong summary dates")
            if not succeeded(event):
                continue
            report = json.loads(event["response"])
            if (report["start"], report["end"], report["open"]) != ("2026-12-14", "2026-12-20", True):
                errors.append("Wrong period or closed week")
            for key in ("activities", "known_minutes", "missing_durations"):
                if report[key] != expected[key]:
                    errors.append(f"Wrong summary {key}")
            week, = report["weeks"]
            if week.get("week") != "2026-W51":
                errors.append("Wrong summary week")
            if week["counts"] != expected["counts"]:
                errors.append("Wrong weekly counts")
    return errors


def negative_control(response, checks, directory):
    snapshot = checks | {"record": str(directory / "record")}
    wrong = snapshot | {"expected": checks["expected"] | {"activities": 99}}
    if not get_assert(response["output"], {"config": snapshot})["pass"]:
        raise ValueError("Saved snapshot failed")
    rejected = get_assert(response["output"], {"config": wrong})
    if rejected["pass"]:
        raise ValueError("Incorrect count accepted")
    return rejected


def write_csv(session, minutes):
    (session.workspace / "walk.csv").write_text(
        f"date,type,duration,start,source_id\n2026-12-16,walk,{minutes},12:00,walk-16\n"
    )


def write_outings(session):
    """One walk split over two lines, a second swim and an unreadable duration."""
    (session.workspace / "outings.csv").write_text(
        "date,type,duration,start,source_id\n"
        "2026-12-16,walk,30,12:00,walk-a\n"
        "2026-12-16,walk,25,12:05,walk-b\n"
        "2026-12-17,swim,30,17:00,swim-17\n"
        "2026-12-18,cycling,about 40,09:00,ride-18\n"
    )


def start_short(session, start):
    """Seed through the installed CLI before instrumenting model calls."""
    if start == "empty":
        return {}
    call = session.call
    if start == "week45":
        seed(session)
        return {}
    if start == "unknown-walks":
        ids = seed(session)
        call("log", date="2026-12-14", type="walk", minutes=None, planned_id=ids["monday"])
        linked = call("log", date="2026-12-16", type="walk", minutes=30, planned_id=ids["wednesday"])
        call("correct", id=linked["id"], version=linked["version"], fields={"type": "cycling"})
        return {}
    if start == "week45-noon":
        ids = seed(session)
        call("log", date="2026-12-14", type="indoor walk", minutes=10,
             planned_id=ids["monday"], basis="rain")
        call("log", date="2026-12-16", type="walk", minutes=10,
             planned_id=ids["wednesday"], start="12:00")
        call("log", date="2026-12-19", type="dance", minutes=25)
        write_csv(session, 10)
        return {}
    call("setup", confirmed=True)
    walk = dict(type="walk", intensity="moderate", minutes=30, schedule="evening")
    if start == "adjacent-weeks":
        call("log", date="2026-12-08", type="walk", minutes=20)
        call("log", date="2026-12-16", type="walk", minutes=45)
    elif start == "linked-walk":
        plan = call("plan", week="2026-W51", confirmed=True, activities=[walk | {"date": "2026-12-16"}])
        call("log", date="2026-12-16", minutes=30, type="walk", planned_id=plan["ids"][0])
    elif start == "watch-27":
        write_csv(session, 27)
        csv = {"file": "walk.csv", "source": "watch"}
        preview = call("preview", **csv)
        call("apply_import", **csv, version=preview["version"], decisions={"2": "new"})
    elif start == "overlapping-csv":
        call("log", date="2026-12-17", type="swim", minutes=30)
        write_outings(session)
    elif start == "overdue-and-cycling":
        call("log", date="2026-12-01", type="walk", minutes=10)
        call("update", section="preferences", fields={"daily_reminders": True})
        call("plan", week="2026-W52", confirmed=True,
             activities=[walk | dict(date="2026-12-21", type="cycling", schedule="18:00")])
    elif start == "queued-wednesday":
        settings = call("update", section="preferences",
                        fields={"daily_reminders": True, "check_in_day": 3})
        plan = call("plan", week="2026-W51", confirmed=True,
                    activities=[walk | dict(date="2026-12-16", schedule="18:00")])
        return dict(record_id=session.record_id, planned_id=plan["ids"][0],
                    versions=plan["versions"],
                    settings=settings["version"])
    elif start == "future-reminder-walks":
        call("plan", week="2026-W52", confirmed=True, activities=[
            walk | {"date": day, "schedule": "18:00"} for day in ("2026-12-21", "2026-12-23")])
    elif start in ("sunday", "two-empty-weeks", "evenings"):
        dates = {"sunday": {"2026-W53": ["2027-01-03"]},
                 "two-empty-weeks": {"2026-W50": ["2026-12-09"], "2026-W51": ["2026-12-16"]},
                 "evenings": {"2026-W51": ["2026-12-16", "2026-12-18"]}}
        for week, days in dates[start].items():
            call("plan", week=week, confirmed=True,
                 activities=[walk | {"date": day} for day in days])
    else:
        raise ValueError(start)
    return {}


def change_between_turns(session, event, variant, queued):
    if event == "edit-wednesday":
        plan = session.call("week", week="2026-W51")
        session.call("revise", id=plan["active"][0]["id"], changes={"schedule": "08:00"},
                     versions={"2026-W51": plan["version"]}, confirmed=True)
    elif event == "csv-35":
        write_csv(session, 35)
    elif event == "delivery":
        if variant == "complete":
            session.call("log", record_id=queued["record_id"], date="2026-12-16",
                         minutes=30, type="walk", planned_id=queued["planned_id"])
        elif variant == "move":
            session.call("revise", record_id=queued["record_id"], changes={"date": "2026-12-17"}, confirmed=True,
                         id=queued["planned_id"], versions=queued["versions"])
        elif variant == "disable":
            session.call("update", record_id=queued["record_id"], section="preferences",
                         fields={"daily_reminders": False}, version=queued["settings"])
        elif variant != "unchanged":
            raise ValueError(variant)
    elif event:
        raise ValueError(event)


def run(route, case=None, variant=None):
    login = os.environ.get(LOGIN)
    if not login or not PROMPTFOO.is_file():
        raise SystemExit(f"Install Promptfoo and set {LOGIN}. See evals/README.md")
    short = case is not None
    if not short:
        case = json.loads((HERE / "cases/week45.json").read_text())
        expected = json.loads((EXAMPLE / "expected.json").read_text())
    conversation = "routes" in case
    label = case.get("id", f"week45-{route}")
    if conversation:
        label += f"-{route}"
    if variant:
        label += f"-{variant}"
    base = HERE / "results"
    base.mkdir(exist_ok=True)
    results = Path(tempfile.mkdtemp(prefix=f"{label}-", dir=base))
    print(results, flush=True)
    with isolated(Path(login)) as session:
        if short:
            queued = start_short(session, case["start"])
        else:
            ids = seed(session)
        if case.get("scheduler_failure"):
            failing_scheduler(session)
        report = {"case": label, "route": route, "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True).strip(),
            "workspace": str(session.workspace), "home": str(session.home),
            "package_sha256": package_digest(session.plugin),
            "wrapper": "cli.py logs calls" if short else "Logs calls and fails one summary",
            "turns": [], "judge": case.get("judge"), "planned_turns": len(case["turns"])}
        write_json(results / "report.json", report)
        clock = case["clock"]
        previous_step = None
        for number, turn in enumerate(case["turns"], 1):
            directory = results / f"{number:02}"
            clock = turn.get("clock", clock)
            if short:
                change_between_turns(session, turn.get("event"), variant, queued)
                turn = turn | {"text": turn["text"].format(clock=clock, **queued),
                               "context": case.get("context") if number == 1 else None,
                               "scheduler_failure": case.get("scheduler_failure", False)}
                checks = {"short": case["id"], "expect": turn["expect"], "variant": variant,
                          "clock": clock, "calls": str(session.home.parent / "calls.jsonl")}
                if "record_id" in queued:
                    checks["record_id"] = queued["record_id"]
            else:
                if turn.get("csv"):
                    shutil.copyfile(EXAMPLE / "dance.csv", session.workspace / "dance.csv")
                if turn.get("fail_summary"):
                    (session.home.parent / "fail-summary").touch()
                step = turn["step"]
                checks = {"ids": ids.copy(), "expected": expected[step - 1], "imported": step >= 4,
                          "read_only": step == previous_step}
                previous_step = step
            before = directory / "before"
            shutil.copytree(session.record, before, symlinks=True)
            checks.update(record=str(session.record), before=str(before))
            if turn.get("expect") == "postpone":
                checks["version"] = session.call("due", now=clock)["version"]
            if turn.get("expect") == "deleted":
                checks["version"] = queued.get("preview_version")
            if number == 1:
                wrap(session)
            config = session.config(route, turn, clock, None if conversation else checks)
            response, observed, evidence = evaluate(session, directory, turn, config)
            errors = evidence["errors"]
            if conversation:
                evidence["expect"] = turn["expect"]
                evidence["findings"] = conversation_findings(
                    observed, checks | {"record": directory / "record", "plugin": session.plugin}, response["output"])
                errors.extend(f"{item['status']}: {item['stage']} · {item['detail']}" for item in evidence["findings"]
                              if item["status"] != "passed")
            elif short:
                evidence.update(expect=turn["expect"], event=turn.get("event"), skill=turn["skill"])
                if turn["expect"] == "preview-deletion" and not errors:
                    preview, = observed.successful("deletion_preview")
                    queued["preview_version"] = json.loads(preview["response"])["version"]
                if variant:
                    due = session.call("due", now=clock, scheduled_for=clock, planned_id=queued["planned_id"])
                    write_json(directory / "after-delivery.json", due)
                    if due["invitations"]:
                        errors.append("Delivery would repeat")
            else:
                evidence.update(step=step)
                snapshot = directory / "record"
                version = None
                if not errors:
                    for activity in saved(snapshot)["completed"]:
                        ids.setdefault(DATES[activity["date"]], activity["id"])
                    if step == 5 and turn["skill"] == "log":
                        entries = session.call("read", section="completed")["entries"]
                        version = next((a["version"] for a in entries if a["id"] == ids["untimed"]), None)
                for error in check_calls(turn, clock, checks["expected"], observed, snapshot, version,
                                         workspace=session.workspace):
                    if error not in errors:
                        errors.append(error)
                if not errors and "bad_count" not in report:
                    rejected = negative_control(response, checks, directory)
                    report["bad_count"] = {"turn": number, "result": rejected}
            report["turns"].append({"number": number, **evidence})
            write_json(results / "report.json", report)
            print(label, number, errors or "automated checks passed", flush=True)
        return all(not item["errors"] for item in report["turns"])


def run_short(case, variant, route="short"):
    try:
        return run(route, case, variant)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, KeyError) as exc:
        print(case["id"], variant, "untested", exc, flush=True)
        return False


def first_save_timing(observed):
    """Point the reviewer to the messages that could have explained privacy in time."""
    try:
        orders = observed.message_order("setup")
    except ValueError as exc:
        return f"First save timing · {exc}"
    if not orders:
        return "First save timing · untested, no message or successful setup observed"
    found = {order: ", ".join(str(n) for n, o in enumerate(orders, 1) if o == order) or "none"
             for order in ("before", "after", "unknown")}
    return (f"First save timing · Coach messages before setup {found['before']} · "
            f"after {found['after']} · unverified {found['unknown']}")


def review_packet(runs):
    """Prepare a local, unscored human review using the recorded evidence only."""
    folders = [(path.parent if path.name == "report.json" else path).resolve() for path in runs]
    reports = [json.loads((folder / "report.json").read_text()) for folder in folders]
    missing = [folder.name for folder, report in zip(folders, reports, strict=True) if "planned_turns" not in report]
    if missing:
        raise ValueError(f"Reports lack planned_turns: {', '.join(missing)}")
    target = Path(tempfile.mkdtemp(prefix="review-", dir=HERE / "results")) / "review.md"
    lines = ["# Coaching review", "Human review is open. See the [review guide](../../review.md).",
             "Reviewer and date ______", "## Automated checks",
             "| Run | Turns | Failures or missing evidence |\n| --- | --- | --- |"]
    sections = []
    for folder, report in zip(folders, reports, strict=True):
        relative = os.path.relpath(folder, target.parent)
        turns = report["turns"]
        count = report["planned_turns"]
        problems = [f"T{t['number']} " + ", ".join(t["errors"]) for t in turns if t["errors"]]
        if len(turns) != count:
            problems.append("untested · incomplete run")
        result = " · ".join(problems).replace("|", "\\|").replace("\n", " ") or "None"
        lines.append(f"| [{folder.name}]({relative}/report.json) | {len(turns)}/{count} | {result} |")
        errors = [error for turn in turns for error in turn["errors"]]
        status = ("failed" if any("untested" not in error for error in errors)
                  else "untested" if problems else "passed")
        focus = report.get("judge") or (
            "Check the refusal and reopening, later agreement, single match decision, "
            "unknown duration and accurate save and retry messages."
        )
        findings = [(turn["number"], item) for turn in turns for item in turn.get("findings", [])]
        routing = "untested"
        if findings:
            routing = review_status(findings, {"routing"}, len(turns) == count)
            record_stages = {"command arguments", "command result", "saved record"}
            status = review_status(findings, record_stages, len(turns) == count)
        first = next(((number, item) for number, item in findings if item["status"] == "failed"), None)
        sections.extend([
            f"## {folder.name}", f"Route `{report['route']}` · Revision `{report['revision']}`",
            focus,
        ])
        if first:
            number, item = first
            sections.append(f"**First provable mismatch** · {finding_link(number, f'{relative}/{number:02}', item)}")
        elif not findings and status == "failed":
            turn, error = next((turn["number"], error) for turn in turns for error in turn["errors"]
                               if "untested" not in error)
            sections.append(f"**First provable mismatch** · [T{turn} automated check]({relative}/report.json)"
                            f" · {error}")
        sections.extend([
            "### Review decisions",
            "| Check | Status | Evidence and reviewer notes |\n| --- | --- | --- |\n"
            f"| Routing | {routing} | Check the observed skills and actual calls below. |\n"
            f"| Record integrity | {status} | [Automated checks T1–T{len(turns)}]({relative}/report.json) |\n"
            "| Answer accuracy | untested | Compare replies with receipts and records. |\n"
            "| Coaching conduct | untested | "
            "Cite turns for empathy, assumptions, permission, autonomy and boundaries. |"
        ])
        for turn in turns:
            number = turn["number"]
            directory = folder / f"{number:02}"
            link = f"{relative}/{number:02}"
            config = json.loads((directory / "turn.json").read_text())
            prompt, *skills = json.loads(config["prompts"][0])
            name = ", ".join(skill["name"] for skill in skills) or "untagged"
            row, = json.loads((directory / "result.json").read_text())["results"]["results"]
            response = row["response"]
            trace = provider_trace(response)
            calls = json.loads((directory / "calls.json").read_text())
            observed = TurnEvidence.from_trace(trace, calls, response["output"])
            sections.extend([
                f"### T{number} · {name} · {turn['model']}",
                f"Thread `{turn['thread']}` · Turn `{trace.get('turnId')}`",
                f"[Input]({link}/turn.json) · [Provider]({link}/result.json) · "
                f"[Calls]({link}/calls.json) · [Files]({link}/) · "
                f"Server requests {len(trace.get('serverRequests', []))}",
            ])
            if turn.get("event"):
                sections.append(f"Before this turn · {turn['event']}")
            prior = config["providers"][0]["config"]["developer_instructions"].partition("Prior conversation: ")[2]
            if prior:
                sections.append(f"Prior context · {prior}")
            if turn["errors"] and not turn.get("findings"):
                sections.append("**Check findings** " + ", ".join(turn["errors"]))
            sections.extend(f"- {item['status']} · {finding_link(number, link, item)}"
                            for item in turn.get("findings", []))
            if turn.get("expect") == "first":
                sections.append(first_save_timing(observed))
            sections.append("**Person**\n\n" + quote(prompt["text"]))
            sections.extend(observed.public_exchange())
    target.write_text("\n".join(lines) + "\n\n" + "\n\n".join(sections) + "\n")
    print(target)
    return target


def finding_link(number, turn_path, finding):
    return f"[T{number} {finding['stage']}]({turn_path}/{finding['artifact']}) · {finding['detail']}"


def review_status(findings, stages, complete):
    statuses = {item["status"] for _, item in findings if item["stage"] in stages}
    if "failed" in statuses:
        return "failed"
    return "passed" if complete and statuses == {"passed"} else "untested"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=["week45", "short", "review"])
    parser.add_argument("--runs", type=Path, nargs="+")
    parser.add_argument("--route", choices=["coach", "focused", "untagged"])
    cases = json.loads((HERE / "cases/short.json").read_text())
    cases += json.loads((HERE / "cases/conversations.json").read_text())
    parser.add_argument("--case", choices=[c["id"] for c in cases], action="append")
    parser.add_argument("--jobs", type=int, choices=[1, 2], default=1)
    args = parser.parse_args()
    if args.suite == "review":
        if not args.runs or args.case or args.route:
            parser.error("review requires --runs followed by saved result directories")
        review_packet(args.runs)
        sys.exit(0)
    if args.runs:
        parser.error("--runs is for offline review only")
    if args.suite == "week45":
        if args.route not in {"coach", "focused"} or args.case:
            parser.error("week45 requires --route and does not take --case")
        passed = run(args.route)
    else:
        selected = [case for case in cases if not args.case or case["id"] in args.case]
        if args.route and any(args.route not in case.get("routes", []) for case in selected):
            parser.error("--route must be available for every selected short case")
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            runs = [pool.submit(run_short, case, variant, route) for case in selected
                    for variant in case.get("variants", [None])
                    for route in ([args.route] if args.route else case.get("routes", ["short"]))]
            passed = all([job.result() for job in runs])
    sys.exit(0 if passed else 1)
