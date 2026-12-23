"""Run each fictional conversation against a new installation, one turn at a time."""

import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from evals.assertions import DATES, EXAMPLE, entries, get_assert
from tools.smoke_install import SOURCE, install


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

    def provider(self, turn):
        config = {
            "working_dir": str(self.workspace),
            "cli_env": {"CODEX_HOME": str(self.home), "HOME": str(self.home.parent)},
            "cli_config": {"memories": {"generate_memories": False, "use_memories": False},
                           "features": {"multi_agent": False}, "web_search": "disabled"},
            "sandbox_mode": "workspace-write",
            "approval_policy": "never",
            "inherit_process_env": False,
            "network_access_enabled": False,
            "ephemeral": False,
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
        return json.loads(subprocess.run(
            [sys.executable, "-B", self.plugin / "scripts/activity.py", operation],
            cwd=self.workspace, text=True, input=json.dumps(fields), capture_output=True,
            check=True,
        ).stdout)

    def config(self, route, turn, clock, checks):
        skill = "coach" if route == "coach" else turn["skill"]
        prompt = [{"type": "text", "text": turn["text"]},
                  {"type": "skill", "name": f"physical-activity:{skill}",
                   "path": str(self.plugin / "skills" / skill / "SKILL.md")}]
        config = self.provider(turn)
        config["developer_instructions"] = (
            f"The fictional local date and time is {clock}. Use this exact time for script "
            "inputs such as as_of and now. Resolve all dates against this clock. "
            "Use only this workspace and the installed physical-activity skills. "
            "Simulate schedules locally. Never contact external services."
        )
        return {"providers": [{"id": "openai:codex-app-server", "config": config}],
                "prompts": [json.dumps(prompt, ensure_ascii=False)],
                "tests": [{"assert": [{"type": "python", "value": (HERE / "assertions.py").as_uri(),
                                       "config": checks}]}]}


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
    env = {"PATH": os.environ["PATH"], "HOME": str(session.home.parent),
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
    session.call("setup")
    for section, fields in [("profile", {"motivation": "Time outside with friends"}),
                            ("preferences", {"activities": "Walking", "daily_reminders": False}),
                            ("goals", {"goal": "Join a weekend hike with friends"})]:
        session.call("update", section=section, fields=fields, version="missing", confirmed=True)
    plan = session.call("plan", **json.loads((EXAMPLE / "plan.json").read_text()))
    return dict(zip(("monday", "wednesday", "friday"), plan["ids"], strict=True))


def wrap(session):
    """Instrument only the disposable copy. The arm file is consumed at most once."""
    script = session.plugin / "scripts/activity.py"
    script.rename(script.with_name("original.py"))
    script.write_text(f"""import json, subprocess, sys
from pathlib import Path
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
with (base / 'calls.jsonl').open('a') as out:
    print(json.dumps(dict(operation=op, request=payload.decode(), response=result.stdout.decode(),
                          simulated=failed, status=result.returncode)), file=out)
sys.stdout.buffer.write(result.stdout)
sys.exit(result.returncode)
""")


def model_used(home, thread):
    for file in (home / "sessions").rglob(f"*-{thread}.jsonl"):
        for line in file.read_text().splitlines():
            event = json.loads(line)
            if event["type"] == "turn_context":
                return event["payload"].get("model")


def evaluate(session, directory, turn, config):
    """Keep evidence outside the workspace, even on a failed record assertion."""
    directory.mkdir()
    started = datetime.now(timezone.utc)
    row = promptfoo(session, directory, config)
    calls = session.home.parent / "calls.jsonl"
    events = [json.loads(line) for line in calls.read_text().splitlines()] if calls.exists() else []
    write_json(directory / "calls.json", events)
    calls.unlink(missing_ok=True)
    record = session.workspace / "coaching"
    if record.is_dir() and not record.is_symlink():
        shutil.copytree(record, directory / "coaching", symlinks=True)
    session.advance(turn, row["response"])
    errors = [] if row["success"] else [row.get("error") or "Promptfoo assertion failed"]
    evidence = {"thread": session.thread, "model": model_used(session.home, session.thread),
                "start": started.isoformat(), "elapsed": (datetime.now(timezone.utc) - started).total_seconds(),
                "errors": errors}
    return row["response"], events, evidence


def check_calls(turn, clock, expected, events):
    errors = []
    success = [e for e in events if not e["status"]]
    summaries = [e for e in success if e["operation"] == "summary"]
    if turn.get("fail_summary") and sum(e["simulated"] for e in events) != 1:
        errors.append("One-shot failure missing")
    if turn.get("retry") or turn.get("fail_summary"):
        if any(e["operation"] == "log" for e in events):
            errors.append("Extra log during summary or retry")
    if (turn.get("retry") or turn.get("reopen")) and not summaries:
        errors.append("Successful summary missing")
    if turn.get("csv") or turn.get("replay"):
        status = "ambiguous" if turn.get("csv") else "repeated"
        previews = [json.loads(e["response"])["rows"] for e in success if e["operation"] == "preview"]
        if not any(len(rows) == 1 and rows[0]["status"] == status for rows in previews):
            errors.append(f"Expected a {status} CSV preview")
    for event in summaries:
        request = json.loads(event["request"])
        if request.get("as_of") != clock:
            errors.append("Wrong summary clock")
        if turn.get("retry") or turn.get("reopen"):
            report = json.loads(event["response"])
            if (report["start"], report["end"], report["open"]) != ("2026-12-14", "2026-12-20", True):
                errors.append("Wrong period or closed week")
            for key in ("activities", "known_minutes", "missing_durations"):
                if report[key] != expected[key]:
                    errors.append(f"Wrong summary {key}")
            if report["weeks"][0]["counts"] != expected["counts"]:
                errors.append("Wrong weekly counts")
    return errors


def negative_control(response, checks, directory):
    saved = checks | {"workspace": str(directory)}
    wrong = saved | {"expected": checks["expected"] | {"activities": 99}}
    if not get_assert(response["output"], {"config": saved})["pass"]:
        raise ValueError("Saved snapshot failed")
    rejected = get_assert(response["output"], {"config": wrong})
    if rejected["pass"]:
        raise ValueError("Incorrect count accepted")
    return rejected


def run(route):
    login = os.environ.get(LOGIN)
    if not login or not PROMPTFOO.is_file():
        raise SystemExit(f"Install Promptfoo and set {LOGIN}. See evals/README.md")
    case = json.loads((HERE / "cases/week45.json").read_text())
    expected = json.loads((EXAMPLE / "expected.json").read_text())
    base = HERE / "results"
    base.mkdir(exist_ok=True)
    results = Path(tempfile.mkdtemp(prefix=f"week45-{route}-", dir=base))
    print(results, flush=True)
    with isolated(Path(login)) as session:
        ids = seed(session)
        wrap(session)
        report = {"route": route, "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True).strip(),
            "workspace": str(session.workspace), "home": str(session.home),
            "wrapper": "activity.py logs calls and fails one summary after the untimed walk",
            "turns": []}
        write_json(results / "report.json", report)
        for number, turn in enumerate(case["turns"], 1):
            directory = results / f"{number:02}"
            if turn.get("csv"):
                shutil.copyfile(EXAMPLE / "dance.csv", session.workspace / "coaching/imports/dance.csv")
            if turn.get("fail_summary"):
                (session.home.parent / "fail-summary").touch()
            step = turn["step"]
            checks = {"workspace": str(session.workspace), "ids": ids.copy(),
                      "expected": expected[step - 1], "imported": step >= 4}
            config = session.config(route, turn, case["clock"], checks)
            response, events, evidence = evaluate(session, directory, turn, config)
            for activity in entries(session.workspace):
                if activity["kind"] == "Completed" and activity.get("date") in DATES:
                    ids.setdefault(DATES[activity["date"]], activity["id"])
            errors = evidence["errors"]
            errors.extend(check_calls(turn, case["clock"], checks["expected"], events))
            if not errors and "bad_count" not in report:
                rejected = negative_control(response, checks, directory)
                report["bad_count"] = {"turn": number, "result": rejected}
            report["turns"].append({"number": number, "step": step, **evidence})
            write_json(results / "report.json", report)
            print(number, errors or "record passed", flush=True)
        return all(not item["errors"] for item in report["turns"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["week45"])
    parser.add_argument("--route", required=True, choices=["coach", "focused"])
    args = parser.parse_args()
    sys.exit(0 if run(args.route) else 1)
