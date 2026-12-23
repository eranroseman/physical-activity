import json
from pathlib import Path


MARKETPLACE = Path(__file__).resolve().parents[1] / "marketplace"


def test_portable_log_skill():
    catalog = json.loads((MARKETPLACE / ".agents/plugins/marketplace.json").read_text())
    assert catalog["name"] == "activity-local"
    entry, = catalog["plugins"]
    assert entry["source"] == {"source": "local", "path": "./plugins/physical-activity"}
    assert entry["policy"] == {"installation": "AVAILABLE", "authentication": "ON_INSTALL"}
    assert entry["category"] == "Productivity"

    plugin = MARKETPLACE / entry["source"]["path"]
    manifest = json.loads((plugin / "plugin.json").read_text())
    assert manifest["name"] == "physical-activity"
    assert entry["name"] == manifest["name"]
    assert manifest["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    assert manifest["version"] == "0.1.0"

    skill_dir = plugin / "skills/log"
    skill = (skill_dir / "SKILL.md").read_text()
    assert skill.startswith("---\nname: log\ndescription: ")
    assert "../../scripts/activity.py" in skill
    assert (skill_dir / "../../scripts/activity.py").resolve() == plugin / "scripts/activity.py"
    assert (plugin / "scripts/activity.py").is_file()
    assert (skill_dir / "../../references/commands.md").is_file()
