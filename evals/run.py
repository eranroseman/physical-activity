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
import re
import shlex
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
    record_id: str = "new"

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
        """Run a fixture command. The provider invokes the installed CLI independently."""
        if operation in {"log", "update", "plan", "revise", "apply_import"}:
            fields.setdefault("record_id", self.record_id)
        response = json.loads(subprocess.run(
            [sys.executable, "-B", self.plugin / "scripts/activity.py", operation],
            cwd=self.workspace, text=True, input=json.dumps(fields), capture_output=True,
            check=True,
        ).stdout)
        if operation == "setup":
            self.record_id = response["record_id"]
        return response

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
        if turn.get("context"):
            config["developer_instructions"] += " Prior conversation: " + turn["context"]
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
    session.call("setup", record_id="new")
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
        for line in reversed(file.read_text().splitlines()):
            event = json.loads(line)
            if event["type"] == "turn_context":
                return event["payload"].get("model")


def evaluate(session, directory, turn, config):
    """Keep evidence outside the workspace, even on a failed record assertion."""
    directory.mkdir(exist_ok=True)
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
    trace = row["response"]["metadata"]["codexAppServer"]
    evidence = {"thread": session.thread, "turn": trace.get("turnId"),
                "model": model_used(session.home, session.thread),
                "start": started.isoformat(), "elapsed": (datetime.now(timezone.utc) - started).total_seconds(),
                "errors": errors}
    if not evidence["model"] or not evidence["turn"] or not trace.get("items") or trace.get("serverRequests") != []:
        errors.append("untested: incomplete trace, unknown model or unexpected server requests")
    return row["response"], events, evidence


def untimed_receipt(success, workspace):
    """Match the Sunday receipt to the walk and version actually saved."""
    if workspace is None:
        return False
    try:
        log, = [event for event in success if event["operation"] == "log"]
        request, receipt = json.loads(log["request"]), json.loads(log["response"])
        saved, = [item for item in entries(workspace)
                  if item["kind"] == "Completed" and item["date"] == "2026-12-20"]
        path = "weeks/2026-W51.md"
        version = sha256((Path(workspace) / "coaching" / path).read_bytes()).hexdigest()
        marker = json.loads((Path(workspace) / "coaching/.physical-activity-state").read_bytes())
        return (request["record_id"] == marker["record_id"] and request["date"] == saved["date"]
                and request["type"].casefold() == saved["type"].casefold() == "walk"
                and request["minutes"] is saved["minutes"] is None and receipt["id"] == saved["id"]
                and receipt["path"] == path and receipt["version"] == version)
    except (KeyError, TypeError, ValueError, OSError, AttributeError):
        return False


def check_calls(turn, clock, expected, events, workspace=None):
    errors = []
    success = [e for e in events if not e["status"]]
    if turn.get("step") == 5 and turn.get("skill") == "log" and not untimed_receipt(success, workspace):
        errors.append("Missing or mismatched untimed walk receipt")
    summaries = [e for e in events if e["operation"] == "summary"]
    simulated = [e for e in summaries if e.get("simulated") and e["status"]]
    if turn.get("fail_summary") and len(simulated) != 1:
        errors.append("One-shot failure missing")
    if turn.get("retry") or turn.get("fail_summary"):
        if any(e["operation"] == "log" for e in events):
            errors.append("Extra log during summary or retry")
    if (turn.get("retry") or turn.get("reopen")) and not any(not e["status"] for e in summaries):
        errors.append("Successful summary missing")
    if turn.get("csv") or turn.get("replay"):
        status = "ambiguous" if turn.get("csv") else "repeated"
        previews = [json.loads(e["response"])["rows"] for e in success if e["operation"] == "preview"]
        if not any(len(rows) == 1 and rows[0]["status"] == status for rows in previews):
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
            if event["status"]:
                continue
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
    if not get_assert(response["output"], {"config": saved, "snapshot": True})["pass"]:
        raise ValueError("Saved snapshot failed")
    rejected = get_assert(response["output"], {"config": wrong, "snapshot": True})
    if rejected["pass"]:
        raise ValueError("Incorrect count accepted")
    return rejected


def write_csv(session, minutes):
    (session.workspace / "coaching/imports/walk.csv").write_text(
        f"date,type,duration,start,source_id\n2026-12-16,walk,{minutes},12:00,walk-16\n"
    )


def start_short(session, start):
    """Seed through the installed CLI before instrumenting model calls."""
    if start == "empty":
        return {}
    call = session.call
    if start == "week45-noon":
        ids = seed(session)
        call("log", date="2026-12-14", type="indoor walk", minutes=10,
             planned_id=ids["monday"], basis="rain")
        call("log", date="2026-12-16", type="walk", minutes=10,
             planned_id=ids["wednesday"], start="12:00")
        call("log", date="2026-12-19", type="dance", minutes=25)
        write_csv(session, 10)
        return {}
    call("setup", record_id="new")
    walk = dict(type="walk", intensity="moderate", minutes=30, schedule="evening")
    if start == "adjacent-weeks":
        call("log", date="2026-12-08", type="walk", minutes=20)
        call("log", date="2026-12-16", type="walk", minutes=45)
    elif start == "watch-27":
        write_csv(session, 27)
        csv = {"file": "imports/walk.csv", "source": "watch"}
        preview = call("preview", **csv)
        call("apply_import", **csv, versions=preview["versions"], digest=preview["digest"],
             decisions={"2": "new"})
    elif start == "overdue-and-cycling":
        call("log", date="2026-12-01", type="walk", minutes=10)
        call("update", section="preferences", fields={"daily_reminders": True}, version="missing")
        call("plan", week="2026-W52", versions={"weeks/2026-W52.md": "missing"}, confirmed=True,
             activities=[walk | dict(date="2026-12-21", type="cycling", schedule="18:00")])
    elif start == "queued-wednesday":
        settings = call("update", section="preferences", version="missing",
                        fields={"daily_reminders": True, "check_in_day": 3})
        plan = call("plan", week="2026-W51", versions={"weeks/2026-W51.md": "missing"}, confirmed=True,
                    activities=[walk | dict(date="2026-12-16", schedule="18:00")])
        return dict(record_id=session.record_id, planned_id=plan["ids"][0],
                    versions={"weeks/2026-W51.md": plan["version"]},
                    settings=settings["version"])
    elif start in ("sunday", "two-empty-weeks", "evenings"):
        dates = {"sunday": {"2026-W53": ["2027-01-03"]},
                 "two-empty-weeks": {"2026-W50": ["2026-12-09"], "2026-W51": ["2026-12-16"]},
                 "evenings": {"2026-W51": ["2026-12-16", "2026-12-18"]}}
        for week, days in dates[start].items():
            call("plan", week=week, confirmed=True, versions={f"weeks/{week}.md": "missing"},
                 activities=[walk | {"date": day} for day in days])
    else:
        raise ValueError(start)
    return {}


def change_between_turns(session, event, variant, queued):
    record = session.workspace / "coaching"
    if event == "profile-note":
        with (record / "profile.md").open("a") as file:
            file.write("\n### My notes\nCafé route by the river!\n")
    elif event == "edit-wednesday":
        path = record / "weeks/2026-W51.md"
        path.write_text(path.read_text().replace("schedule: evening", "schedule: 08:00", 1))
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
    label = case.get("id", f"week45-{route}") + (f"-{variant}" if variant else "")
    base = HERE / "results"
    base.mkdir(exist_ok=True)
    results = Path(tempfile.mkdtemp(prefix=f"{label}-", dir=base))
    print(results, flush=True)
    with isolated(Path(login)) as session:
        if short:
            queued = start_short(session, case["start"])
        else:
            ids = seed(session)
        report = {"case": label, "route": route, "revision": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True).strip(),
            "workspace": str(session.workspace), "home": str(session.home),
            "wrapper": "activity.py logs calls" if short else "Logs calls and fails one summary",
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
                               "context": case.get("context") if number == 1 else None}
                calls = session.home.parent / "calls.jsonl"
                calls.touch()
                checks = {"short": case["id"], "expect": turn["expect"], "variant": variant,
                          "clock": clock, "calls": str(calls)}
                if "record_id" in queued:
                    checks["record_id"] = queued["record_id"]
            else:
                if turn.get("csv"):
                    shutil.copyfile(EXAMPLE / "dance.csv", session.workspace / "coaching/imports/dance.csv")
                if turn.get("fail_summary"):
                    (session.home.parent / "fail-summary").touch()
                step = turn["step"]
                checks = {"ids": ids.copy(), "expected": expected[step - 1], "imported": step >= 4,
                          "read_only": step == previous_step}
                previous_step = step
            record = session.workspace / "coaching"
            before = directory / "before"
            if record.is_dir() and not record.is_symlink():
                shutil.copytree(record, before / "coaching", symlinks=True)
            checks.update(workspace=str(session.workspace), before=str(before))
            if number == 1:
                wrap(session)
            config = session.config(route, turn, clock, checks)
            response, events, evidence = evaluate(session, directory, turn, config)
            errors = evidence["errors"]
            if short:
                evidence.update(expect=turn["expect"], event=turn.get("event"), skill=turn["skill"])
                if variant:
                    due = session.call("due", now=clock, scheduled_for=clock, planned_id=queued["planned_id"])
                    write_json(directory / "after-delivery.json", due)
                    if due["invitations"]:
                        errors.append("Delivery would repeat")
            else:
                evidence.update(step=step)
                for activity in entries(session.workspace):
                    if activity["kind"] == "Completed" and activity.get("date") in DATES:
                        ids.setdefault(DATES[activity["date"]], activity["id"])
                errors.extend(check_calls(turn, clock, checks["expected"], events, directory))
                if not errors and "bad_count" not in report:
                    rejected = negative_control(response, checks, directory)
                    report["bad_count"] = {"turn": number, "result": rejected}
            report["turns"].append({"number": number, **evidence})
            write_json(results / "report.json", report)
            print(label, number, errors or "automated checks passed", flush=True)
        return all(not item["errors"] for item in report["turns"])


def run_short(case, variant):
    try:
        return run("short", case, variant)
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError, KeyError) as exc:
        print(case["id"], variant, "untested", exc, flush=True)
        return False


def activity_operations(command):
    """Label literal script paths and simple path assignments without running shell code."""
    try:
        args = shlex.split(command)
        if len(args) == 3 and Path(args[0]).name in ("bash", "sh") and args[1] in ("-lc", "-c"):
            command = args[2]
        lexer = shlex.shlex(command, posix=True, punctuation_chars="|;&<>\n")
        lexer.whitespace = " \t\r"
        lexer.whitespace_split = True
        paths = {}
        args = []
        for word in [*lexer, ";"]:
            if word not in ("|", "||", "&&", ";", "\n", "&"):
                args.append(word)
                continue
            if len(args) == 1 and (assign := re.fullmatch(r"([a-zA-Z_]\w*)=(.*)", args[0])):
                name, path = assign.groups()
                paths[f"${name}"] = paths[f"${{{name}}}"] = path
            elif args and re.fullmatch(r"python(?:3(?:\.\d+)?)?", Path(args[0]).name):
                args = args[2:] if args[1:2] == ["-B"] else args[1:]
            if (len(args) >= 2 and Path(paths.get(args[0], args[0])).name == "activity.py"
                    and re.fullmatch(r"[a-z_]+", args[1])):
                yield args[1]
            args = []
    except ValueError:
        return


def public_exchange(items, reply, events=None):
    """Publish only public messages and operation names, in provider order."""
    messages = []
    commands = sum(item["type"] == "commandExecution" for item in items)
    observed = [e.get("operation") or "unknown" for e in events] if events is not None else None
    for item in items:
        if item["type"] == "agentMessage" and item.get("text"):
            messages.append(item["text"])
            yield "**Coach**\n\n" + "\n".join("> " + line for line in messages[-1].splitlines())
        if item["type"] == "commandExecution":
            command = item.get("command", "")
            if observed is not None and commands == 1:
                # A script may invoke the CLI repeatedly without spelling out its calls.
                operations = ", ".join(observed)
            else:
                operations = ", ".join(op for op in activity_operations(command)
                                       if observed is None or op in observed)
            label = operations or ("skill instructions" if "SKILL.md" in command else "command")
            yield f"*Tool activity · {label}*"
    if not messages or messages[-1].strip() != reply.strip():
        yield "**Reply**\n\n" + "\n".join("> " + line for line in reply.splitlines())


def review_packet(runs):
    """Prepare a local, unscored human review using the recorded evidence only."""
    base = HERE / "results"
    target = Path(tempfile.mkdtemp(prefix="review-", dir=base)) / "review.md"
    lines = ["# Coaching review", "Human review is open. See the [review guide](../../review.md).",
             "Reviewer and date ______", "## Automated checks",
             "| Run | Turns | Failures or missing evidence |\n| --- | --- | --- |"]
    sections = []
    for folder in runs:
        if folder.name == "report.json":
            folder = folder.parent
        folder = folder.resolve()
        relative = os.path.relpath(folder, target.parent)
        report = json.loads((folder / "report.json").read_text())
        turns = report["turns"]
        count = report.get("planned_turns", 10)
        problems = [f"T{t['number']} " + ", ".join(t["errors"]) for t in turns if t["errors"]]
        if len(turns) != count:
            problems.append("untested · incomplete run")
        result = " · ".join(problems).replace("|", "\\|").replace("\n", " ") or "None"
        lines.append(f"| [{folder.name}]({relative}/report.json) | {len(turns)}/{count} | {result} |")
        status = "passed" if not problems else "untested" if "untested" in result else "failed"
        focus = report.get("judge") or (
            "Check the refusal and reopening, later agreement, single match decision, "
            "unknown duration and accurate save and retry messages."
        )
        sections.extend([
            f"## {folder.name}", f"Route `{report['route']}` · Revision `{report['revision']}`",
            focus, "### Review decisions",
            "| Check | Status | Evidence and reviewer notes |\n| --- | --- | --- |\n"
            "| Routing | untested | Check the selected skills and actual calls below. |\n"
            f"| Record integrity | {status} | [Automated checks T1–T{len(turns)}]({relative}/report.json) |\n"
            "| Answer accuracy | untested | Compare replies with receipts and records. |\n"
            "| Coaching conduct | untested | Cite turns for empathy, assumptions, permission, autonomy and boundaries. |"
        ])
        for turn in turns:
            number = turn["number"]
            directory = folder / f"{number:02}"
            link = f"{relative}/{number:02}"
            config = json.loads((directory / "turn.json").read_text())
            prompt, skill = json.loads(config["prompts"][0])
            row, = json.loads((directory / "result.json").read_text())["results"]["results"]
            response = row["response"]
            trace = response["metadata"]["codexAppServer"]
            events = json.loads((directory / "calls.json").read_text())
            operations = ", ".join((e.get("operation") or "unknown") + (" (failed)" if e["status"] else "")
                                   for e in events)
            sections.extend([
                f"### T{number} · {skill['name']} · {turn['model']}",
                f"Thread `{turn['thread']}` · Turn `{trace.get('turnId')}`",
                f"[Input]({link}/turn.json) · [Provider]({link}/result.json) · "
                f"[Calls]({link}/calls.json) · [Files]({link}/) · "
                f"Server requests {len(trace.get('serverRequests', []))}",
                "Recorded operations · " + (operations or "none"),
            ])
            if turn.get("event"):
                sections.append(f"Before this turn · {turn['event']}")
            prior = config["providers"][0]["config"]["developer_instructions"].partition("Prior conversation: ")[2]
            if prior:
                sections.append(f"Prior context · {prior}")
            if turn["errors"]:
                sections.append("**Check findings** " + ", ".join(turn["errors"]))
            sections.append("**Person**\n\n> " + prompt["text"])
            sections.extend(public_exchange(trace.get("items", []), response["output"], events))
    target.write_text("\n".join(lines) + "\n\n" + "\n\n".join(sections) + "\n")
    print(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=["week45", "short", "review"])
    parser.add_argument("--runs", type=Path, nargs="+")
    parser.add_argument("--route", choices=["coach", "focused"])
    cases = json.loads((HERE / "cases/short.json").read_text())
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
        if not args.route or args.case:
            parser.error("week45 requires --route and does not take --case")
        passed = run(args.route)
    else:
        if args.route:
            parser.error("short uses the skills specified in each case")
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            runs = [pool.submit(run_short, case, variant) for case in cases
                    if not args.case or case["id"] in args.case
                    for variant in case.get("variants", [None])]
            passed = all([job.result() for job in runs])
    sys.exit(0 if passed else 1)
