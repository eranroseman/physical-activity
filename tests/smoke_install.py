"""Check the installed skills, a quick log and the fictional coaching demo."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


SOURCE = Path(__file__).resolve().parents[1] / "marketplace"
EXAMPLES = SOURCE.parent / "examples"
PLUGIN_ID = "physical-activity@activity-local"
SKILLS = {"coach", "onboard", "plan", "log", "check-in", "progress", "import"}


def _codex(home: Path, cwd: Path, *args):
    result = subprocess.run(
        ["codex", *args], cwd=cwd, env={**os.environ, "CODEX_HOME": str(home)},
        encoding="utf-8", capture_output=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    return json.loads(result.stdout)


def install(source: Path, home: Path) -> Path:
    """Install a local marketplace in a fresh home supplied by the caller."""
    home = home.resolve()
    if home == (Path.home() / ".codex").resolve():
        raise ValueError("Use a disposable Codex home")
    # Codex remembers the source path and copies even Git-ignored bytecode.
    staged = shutil.copytree(
        source, home / "marketplace-source",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
    )
    _codex(home, home, "plugin", "marketplace", "add", staged, "--json")
    added = _codex(home, home, "plugin", "add", PLUGIN_ID, "--json")
    plugins = _codex(home, home, "plugin", "list", "--json")
    if not any(
        item["pluginId"] == PLUGIN_ID and item["installed"] and item["enabled"]
        for item in plugins["installed"]
    ):
        raise RuntimeError(f"{PLUGIN_ID} is not installed and enabled")
    plugin = Path(added["installedPath"]).resolve()
    if not plugin.is_relative_to(home) or plugin.is_relative_to(staged):
        raise RuntimeError("Expected a separate installed copy in the disposable home")
    return plugin


def _claude(home: Path, *args) -> str:
    result = subprocess.run(
        ["claude", "plugin", *args], cwd=home, env={**os.environ, "CLAUDE_CONFIG_DIR": str(home)},
        encoding="utf-8", capture_output=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    return result.stdout


def install_claude(home: Path) -> Path:
    """Install the repository's Claude Code catalog in a fresh home."""
    home = home.resolve()
    home.mkdir()
    # Claude Code reads a local marketplace in place, so stage just the package.
    staged = home / "marketplace-source"
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
    for name in (".claude-plugin", "marketplace"):
        shutil.copytree(SOURCE.parent / name, staged / name, ignore=ignore)
    _claude(home, "validate", "--strict", str(staged))
    _claude(home, "marketplace", "add", str(staged))
    _claude(home, "install", PLUGIN_ID)
    item, = json.loads(_claude(home, "list", "--json"))
    if item["id"] != PLUGIN_ID or not item["enabled"]:
        raise RuntimeError(f"{PLUGIN_ID} is not installed and enabled")
    plugin = Path(item.get("readFromFolder") or item["installPath"]).resolve()
    if not plugin.is_relative_to(home):
        raise RuntimeError("Expected Claude Code to load the plugin from the disposable home")
    return plugin


def discovered(host: str, home: Path, workspace: Path) -> set[str]:
    """Ask the host which of the plugin's skills it found."""
    if host == "claude":
        listed = re.search(r"Skills \(\d+\) +(.+)", _claude(home, "details", PLUGIN_ID))
        return set(listed[1].strip().split(", ")) if listed else set()
    prompt = json.dumps(_codex(home, workspace, "debug", "prompt-input"))
    return {name for name in SKILLS if f"physical-activity:{name}:" in prompt}


def anchors(document: Path) -> set[str]:
    headings = re.findall(r"^#+ (.+)$", document.read_text(encoding="utf-8"), re.M)
    return {re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-") for heading in headings}


def check_skills(plugin: Path) -> None:
    skills = {path.relative_to(plugin) for path in plugin.rglob("SKILL.md")}
    if skills != {Path("skills", name, "SKILL.md") for name in SKILLS}:
        raise RuntimeError(f"Unexpected installed skills: {skills}")
    for document in plugin.rglob("*.md"):
        text = document.read_text(encoding="utf-8")
        for link in re.findall(r"\]\(([^)]+)\)", text):
            if "://" in link:
                continue
            path, _, anchor = link.partition("#")
            target = (document.parent / path).resolve() if path else document
            if not target.is_relative_to(plugin) or not target.is_file() or (
                    anchor and anchor not in anchors(target)):
                raise RuntimeError(f"Broken installed link in {document}: {link}")
            if target.name == "SKILL.md" and target != document:
                raise RuntimeError(f"Call the Skill tool instead of linking to a skill in {document}: {link}")
        named = re.findall(r'"physical-activity:([^"]*)"', text)
        called = re.findall(r'[Cc]all\s+(?:the\s+Skill\s+tool|it)\s+with\s+"physical-activity:([^"]*)"', text)
        if named != called or set(called) - SKILLS:
            raise RuntimeError(f"Unknown or uncalled skill in {document}: {named}")


def commands(plugin: Path, workspace: Path, record: Path):
    def call(operation, *, skill="log", cwd=workspace, **fields):
        if operation in {"log", "update", "plan", "decide", "review"}:
            fields["record_id"] = setup["record_id"]
        script = plugin / "skills" / skill / "../../scripts/cli.py"
        result = subprocess.run(
            [sys.executable, "-S", "-B", script, operation], cwd=cwd,
            env={**os.environ, "PHYSICAL_ACTIVITY_HOME": str(record.resolve())},
            input=json.dumps(fields), capture_output=True, encoding="utf-8",
        )
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)
        return json.loads(result.stdout)

    if call("status")["initialized"]:
        raise RuntimeError("The smoke check requires a fresh record")
    setup = call("setup", confirmed=True)
    return call


def demo(plugin: Path, workspace: Path, record: Path) -> tuple[dict, dict]:
    """Replay the agreements in examples/demo.md in a fresh record."""
    call = commands(plugin, workspace, record)
    onboarding = json.loads((EXAMPLES / "week/onboarding.json").read_text(encoding="utf-8"))
    for section, fields in onboarding.items():
        current = call("read", skill="onboard", section=section)
        call("update", skill="onboard", section=section, fields=fields, version=current["version"])
    goal = call("read", skill="onboard", section="goals")
    call("update", skill="onboard", section="goals", version=goal["version"],
         fields={"goal": "Walk the river loop with friends in January."}, confirmed=True)

    plan = json.loads((EXAMPLES / "week/plan.json").read_text(encoding="utf-8"))
    week = plan["week"]
    versions = {week: call("week", skill="plan", week=week)["version"]}
    monday, wednesday, friday = call("plan", skill="plan", versions=versions, **plan)["ids"]
    call("log", date="2026-12-14", type="indoor walk", minutes=10, planned_id=monday, basis="rain")
    call("log", date="2026-12-16", type="walk", minutes=10, planned_id=wednesday)
    dance = call("log", date="2026-12-19", type="dance", minutes=25)

    pair = dict(planned_id=friday, activity_id=dance["id"])
    period = dict(start="2026-12-14", end="2026-12-20", as_of="2026-12-20T18:00:00-06:00")
    call("decide", skill="check-in", **pair, decision="decline", versions={week: call("week", week=week)["version"]})
    before = call("summary", skill="progress", **period)
    call("decide", skill="plan", **pair, decision="substitute", confirmed=True,
         versions={week: before["weeks"][0]["version"]})
    after = call("summary", skill="check-in", **period)

    call("review", skill="check-in", week=week, version="new",
         answers={"helped": "The indoor route was handy.", "barrier": "Wednesday lunch was short."},
         complete=True)
    next_week = call("week", skill="plan", week="2026-W52")
    walk = dict(type="walk", intensity="moderate", schedule="after lunch")
    call("plan", skill="plan", week="2026-W52", versions={"2026-W52": next_week["version"]},
         activities=[dict(walk, date="2026-12-21", minutes=20),
                     dict(walk, date="2026-12-23", minutes=10)], confirmed=True)
    return before, after


def smoke(host: str, home: Path, workspace: Path) -> None:
    plugin = install_claude(home) if host == "claude" else install(SOURCE, home)
    workspace.mkdir()

    def snapshot():
        return {path: path.read_bytes() for path in plugin.rglob("*") if path.is_file()}

    before = snapshot()
    if any("__pycache__" in p.parts or p.suffix in {".pyc", ".pyo"} for p in before):
        raise RuntimeError("The installed package contains Python bytecode")
    check_skills(plugin)
    if missing := SKILLS - discovered(host, home, workspace):
        raise RuntimeError(f"{host} did not discover the installed skills: {sorted(missing)}")

    call = commands(plugin, workspace, workspace.parent / "private record")
    walk = {"date": "2026-12-14", "type": "walk", "minutes": 20}
    saved = call("log", **walk)
    other = workspace.parent / "other folder"
    other.mkdir()
    for name in SKILLS:
        if not call("status", skill=name, cwd=other)["initialized"]:
            raise RuntimeError(f"Saved record missing from {name}")
    reopened = call("read", section="completed", cwd=other)
    if reopened["entries"] != [{"id": saved["id"], "version": saved["version"], **walk}]:
        raise RuntimeError("Expected exactly one saved walk")
    report = call("summary", skill="progress", start="2026-12-14", end="2026-12-20",
                  as_of="2026-12-20T18:00:00-06:00")
    if (report["activities"], report["known_minutes"], report["missing_durations"]) != (1, 20, 0):
        raise RuntimeError("Expected one walk with 20 known minutes")
    reports = demo(plugin, workspace, workspace.parent / "demo record")
    for label, expected, report in zip(("Before", "After"), (1, 2), reports, strict=True):
        fulfilled = report["weeks"][0]["counts"]["fulfilled"]
        if (report["activities"], report["known_minutes"], fulfilled) != (3, 45, expected):
            raise RuntimeError(f"Unexpected demo summary {label.lower()} substitution")
        print(f"{label} substitution, {fulfilled}/3 fulfilled, 3 activities, 45 known minutes.")
    if snapshot() != before:
        raise RuntimeError("The installed package changed during use")
    print(f"{PLUGIN_ID} enabled in {host} with seven skills. "
          "Reopened and summarized one 20-minute walk. Package unchanged.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=["codex", "claude"])
    host = parser.parse_args().host
    with TemporaryDirectory() as temp:
        smoke(host, Path(temp) / f"{host} home", Path(temp) / "activity workspace")
