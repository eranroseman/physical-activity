import json
from pathlib import Path
import re
import shutil

from tools.smoke_install import check_skills


PLUGIN = Path(__file__).resolve().parents[1] / "marketplace/plugins/physical-activity"


def test_guidance_resolves(tmp_path):
    installed = shutil.copytree(PLUGIN, tmp_path / "installed plugin")
    check_skills(installed)
    for skill in installed.glob("skills/*/SKILL.md"):
        start, header, body = skill.read_text().split("---\n", 2)
        assert not start and body.strip()
        fields = dict(line.split(": ", 1) for line in header.splitlines())
        assert fields["name"] == skill.parent.name
        assert fields["description"].strip()
        assert (skill.parent / "../../scripts/activity.py").is_file()
        assert "](../../references/commands.md)" in body
        if fields["name"] in {"coach", "check-in"}:
            assert "](../../references/reminders.md)" in body


def test_scheduled_check_example(record, call):
    guide = (PLUGIN / "references/reminders.md").read_text()
    request = json.loads(re.search(r"`(\{\"now\":.*?\})`", guide)[1])
    due = call("due", **request)
    review, = due["invitations"]
    assert review["kind"] == "review" and review["week"] == "2026-W51"
    assert not (record / "preferences.md").exists()
    reserved = call("reserve", **request)
    assert reserved["invitations"] == [review]
    assert call("reserve", **request)["invitations"] == []
    assert "version" in call("acknowledge", ids=[review["id"]], version=reserved["version"])
    assert call("due", **request)["invitations"] == []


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
    plan = run("plan", versions=before["versions"])
    versions = run("week")["versions"] | call("week", week="2027-W01")["versions"]
    assert examples["revise"][0]["versions"].keys() == versions.keys()
    run("revise", id=plan["ids"][0], versions=versions)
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
    unlink = decisions["unlink"] | {"planned_id": match, "activity_id": receipt["id"], "version": version}
    unlinked = call("decide", **unlink)
    assert unlinked["id"] == match
    assert match not in run("outcomes")["links"]
    undo = decisions["unskip"] | {"planned_id": skip, "version": unlinked["version"]}
    assert call("decide", **undo)["id"] == skip
    assert run("outcomes")["by_id"][skip] == "unknown"
