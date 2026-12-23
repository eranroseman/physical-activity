import json
from pathlib import Path
import re
import shutil


PLUGIN = Path(__file__).resolve().parents[1] / "marketplace/plugins/physical-activity"


def test_guidance_resolves(tmp_path):
    installed = shutil.copytree(PLUGIN, tmp_path / "installed plugin")
    names = set()
    for skill in installed.glob("skills/*/SKILL.md"):
        start, header, body = skill.read_text().split("---\n", 2)
        assert not start and body.strip()
        fields = dict(line.split(": ", 1) for line in header.splitlines())
        assert fields["name"] == skill.parent.name
        assert fields["description"].strip()
        assert (skill.parent / "../../scripts/activity.py").is_file()
        names.add(fields["name"])

    missing_references = []
    for document in installed.rglob("*.md"):
        for link in re.findall(r"\]\(([^)]+)\)", document.read_text()):
            path = link.split("#")[0]
            if path and "://" not in path:
                target = (document.parent / path).resolve()
                if not target.is_relative_to(installed) or not target.is_file():
                    missing_references.append((document, link))
    assert {"onboard", "plan", "log"} <= names
    assert missing_references == []


def test_record_command_examples(call):
    commands = (PLUGIN / "references/commands.md").read_text()
    examples = {}
    for op, request in re.findall(r"\| `(\w+)` \| `([^\n`]+)` \|", commands):
        examples.setdefault(op, []).append(json.loads(request))

    def run(op, **returned_values):
        request, = examples[op]
        result = call(op, **(request | returned_values))
        assert "error" not in result, result
        return result

    assert not run("status")["initialized"]
    assert run("setup")["protected"]
    for request in examples["update"]:
        version = call("read", path=request["section"] + ".md")["version"]
        assert call("update", **(request | {"version": version}))["fields"] == request["fields"]

    walk, fallback = examples["log"]
    receipt = call("log", **walk)
    saved = run("read")
    assert saved["entries"][0]["id"] == receipt["id"]
    corrected = run("correct", id=receipt["id"], version=saved["version"])
    assert run("reflect", activity_id=corrected["id"])["fields"]["activity_id"] == receipt["id"]

    before = run("week")
    plan_path = f'weeks/{examples["plan"][0]["week"]}.md'
    plan = run("plan", version=before["versions"][plan_path])
    run("revise", id=plan["ids"][0], version=plan["version"])
    assert run("week")["outgoing"][0]["id"] == plan["ids"][0]

    # The decision examples refer to four commitments in the logged week.
    week = Path(receipt["path"]).stem
    activity, = examples["plan"][0]["activities"]
    planned = call("plan", week=week, activities=[activity | {"date": None}] * 4,
                   version=corrected["version"], confirmed=True)
    indoor, match, swap, skip = planned["ids"]
    logged = call("log", **(fallback | {"planned_id": indoor}))
    dance = call("log", date=walk["date"], type="dance", minutes=25)
    decisions = {request["decision"]: request for request in examples["decide"]}
    version = dance["version"]
    for decision, planned_id in [
        ("link", match), ("decline", swap), ("substitute", swap), ("skip", skip),
    ]:
        request = decisions[decision] | {"planned_id": planned_id, "version": version}
        if "activity_id" in request:
            request["activity_id"] = receipt["id"] if decision == "link" else dance["id"]
        version = call("decide", **request)["version"]
    outcomes = run("outcomes")
    assert outcomes["links"] == {indoor: logged["id"], match: receipt["id"], swap: dance["id"]}
    assert outcomes["by_id"] == {
        indoor: "fulfilled", match: "partial", swap: "fulfilled", skip: "skipped",
    }
