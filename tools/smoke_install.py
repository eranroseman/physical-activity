"""Install into a disposable Codex home and reopen one fictional walk."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


SOURCE = Path(__file__).resolve().parents[1] / "marketplace"
PLUGIN_ID = "physical-activity@activity-local"


def _codex(home: Path, cwd: Path, *args):
    result = subprocess.run(
        ["codex", *args], cwd=cwd, env={**os.environ, "CODEX_HOME": str(home)},
        text=True, capture_output=True,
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


def smoke(home: Path, workspace: Path) -> None:
    plugin = install(SOURCE, home)
    subprocess.run(["git", "init", "-q", workspace], check=True)

    def snapshot():
        return {path: path.read_bytes() for path in plugin.rglob("*") if path.is_file()}

    before = snapshot()
    if any("__pycache__" in p.parts or p.suffix in {".pyc", ".pyo"} for p in before):
        raise RuntimeError("The installed package contains Python bytecode")
    prompt = json.dumps(_codex(home, workspace, "debug", "prompt-input"))
    skills = SOURCE / "plugins/physical-activity/skills"
    for name in {"log"} | {path.parent.name for path in skills.glob("*/SKILL.md")}:
        installed = plugin / "skills" / name / "SKILL.md"
        if not installed.is_file() or f"physical-activity:{name}:" not in prompt:
            raise RuntimeError(f"Codex did not discover the installed {name} skill")
    script = plugin / "skills/log/../../scripts/activity.py"

    def call(operation, **fields):
        result = subprocess.run(
            [sys.executable, "-S", "-B", script, operation], cwd=workspace,
            input=json.dumps(fields), capture_output=True, text=True,
        )
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)
        return json.loads(result.stdout)

    if call("status")["initialized"] or not call("setup")["protected"]:
        raise RuntimeError("Expected a fresh, Git-excluded coaching record")
    walk = {"date": "2026-12-14", "type": "walk", "minutes": 20}
    saved = call("log", **walk)
    if call("status") != {"initialized": True, "protected": True}:
        raise RuntimeError("Saved record missing or unprotected")
    reopened = call("read", path=saved["path"])
    if reopened["entries"] != [{"kind": "completed", "id": saved["id"], **walk}]:
        raise RuntimeError("Expected exactly one saved walk")
    report = call("summary", start="2026-12-14", end="2026-12-20", as_of="2026-12-20T18:00:00-06:00")
    if (report["activities"], report["known_minutes"], report["missing_durations"]) != (1, 20, 0):
        raise RuntimeError("Expected one walk with 20 known minutes")
    if snapshot() != before:
        raise RuntimeError("The installed package changed during use")
    print(f"{PLUGIN_ID} enabled. Reopened and summarized one 20-minute walk. Package unchanged.")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        smoke(Path(temp) / "codex home", Path(temp) / "activity workspace")
