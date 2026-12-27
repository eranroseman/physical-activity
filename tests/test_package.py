import json
from pathlib import Path
import shutil

from tests import smoke_install


MARKETPLACE = Path(__file__).resolve().parents[1] / "marketplace"


def test_seven_installed_skills(tmp_path):
    plugin = shutil.copytree(MARKETPLACE / "plugins/physical-activity", tmp_path / "plugin")
    names = {skill.parent.name for skill in plugin.rglob("SKILL.md")}
    assert names == {"coach", "onboard", "plan", "log", "check-in", "progress", "import"}
    coach = " ".join((plugin / "skills/coach/SKILL.md").read_text(encoding="utf-8").split())
    for name in names - {"coach"}:
        assert f'Call the Skill tool with "physical-activity:{name}"' in coach

    assert not (plugin / "coaching").exists()
    assert {p.name for p in plugin.iterdir()} == {"plugin.json", "references", "scripts", "skills"}
    for path in plugin.rglob("*"):
        assert path.name not in {"tests", "tools", "examples", "evals", "fixtures", "coaching"}
        assert not path.name.startswith(("test_", "promptfoo"))
        assert path.suffix not in {".csv", ".zip", ".db"}


def test_portable_log_skill():
    catalog = json.loads((MARKETPLACE / ".agents/plugins/marketplace.json").read_text(encoding="utf-8"))
    assert catalog["name"] == "activity-local"
    entry, = catalog["plugins"]
    assert entry["source"] == {"source": "local", "path": "./plugins/physical-activity"}
    assert entry["policy"] == {"installation": "AVAILABLE", "authentication": "ON_INSTALL"}
    assert entry["category"] == "Productivity"

    plugin = MARKETPLACE / entry["source"]["path"]
    manifest = json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "physical-activity"
    assert entry["name"] == manifest["name"]
    assert manifest["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    assert manifest["version"] == "0.1.0"

    skill_dir = plugin / "skills/log"
    skill = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\nname: log\ndescription: ")
    assert "../../scripts/cli.py" in (skill_dir / "../../references/commands.md").read_text(encoding="utf-8")
    assert (skill_dir / "../../scripts/cli.py").resolve() == plugin / "scripts/cli.py"
    assert (plugin / "scripts/cli.py").is_file()
    assert (skill_dir / "../../references/commands.md").is_file()


def test_claude_catalog():
    root = MARKETPLACE.parent
    catalog = json.loads((root / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    entry, = catalog["plugins"]
    assert f"{entry['name']}@{catalog['name']}" == smoke_install.PLUGIN_ID
    plugin = root / entry["source"]
    assert plugin.resolve() == MARKETPLACE / "plugins/physical-activity"
    manifest = json.loads((plugin / "plugin.json").read_text(encoding="utf-8"))
    assert entry["description"] == manifest["description"]
    # The shared manifest is the only place that sets a version.
    assert "version" not in entry


def test_demo_is_reproducible(tmp_path, root, record, call):
    source = MARKETPLACE.parent / "examples/week"
    original = {p: p.read_bytes() for p in source.glob("*.json")}
    onboarding = json.loads(original[source / "onboarding.json"])
    plugin = shutil.copytree(MARKETPLACE / "plugins/physical-activity", tmp_path / "plugin")
    before, after = smoke_install.demo(plugin, root, record)
    assert before["known_minutes"] == after["known_minutes"] == 45
    assert [r["weeks"][0]["counts"]["fulfilled"] for r in (before, after)] == [1, 2]
    assert before["activities"] == after["activities"] == 3
    assert before["active_days"] == after["active_days"] == 3
    assert before["weeks"][0]["counts"]["unknown"] == 1
    assert after["weeks"][0]["counts"]["partial"] == 1
    pair, = before["weeks"][0]["declined"]
    assert after["weeks"][0]["links"][pair["planned_id"]] == pair["activity_id"]
    status = call("status")
    assert status["initialized"] and status["record_id"]
    for section in ("profile", "preferences"):
        assert call("read", section=section)["fields"] == onboarding[section]
    goal = call("read", section="goals")["fields"]
    assert goal["goal"] == "Walk the river loop with friends in January."
    review, = call("read", section="reviews")["entries"]
    assert review["week"] == "2026-W51"
    assert review["complete"]
    assert review["answers"]["barrier"] == "Wednesday lunch was short."
    assert [(a["date"], a["minutes"]) for a in call("week", week="2026-W52")["active"]] == [
        ("2026-12-21", 20), ("2026-12-23", 10),
    ]
    assert {p: p.read_bytes() for p in source.glob("*.json")} == original
