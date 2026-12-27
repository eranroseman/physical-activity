import json
from pathlib import Path
import re
import shutil

import pytest
import yaml

import storage
from tests.smoke_install import check_skills


PLUGIN = Path(__file__).resolve().parents[1] / "marketplace/plugins/physical-activity"


def test_guidance_resolves(tmp_path):
    installed = shutil.copytree(PLUGIN, tmp_path / "installed plugin")
    check_skills(installed)
    for skill in installed.glob("skills/*/SKILL.md"):
        start, header, body = skill.read_text().split("---\n", 2)
        assert not start and body.strip()
        # Installers skip a skill whose header a strict parser rejects.
        fields = yaml.safe_load(header)
        assert fields["name"] == skill.parent.name
        assert fields["description"].strip()
        assert (skill.parent / "../../scripts/cli.py").is_file()
        picker = yaml.safe_load((skill.parent / "agents/openai.yaml").read_text())
        assert picker["interface"]["display_name"] and picker["interface"]["short_description"]
        assert "](../../references/commands.md)" in body
        if fields["name"] in {"coach", "check-in"}:
            assert "](../../references/reminders.md)" in body
        if fields["name"] != "progress":
            assert "](../../references/commands.md#first-save)" in body


@pytest.mark.parametrize("old, new", [
    ("commands.md#first-save", "commands.md#missing"),
    ('"physical-activity:log"', '"physical-activity:logs"'),
    ('"physical-activity:log"', "[log](../log/SKILL.md)"),
    ('call the Skill tool with\n   "physical-activity:plan"', 'see\n   "physical-activity:plan"'),
])
def test_broken_guidance_is_rejected(tmp_path, old, new):
    installed = shutil.copytree(PLUGIN, tmp_path / "plugin")
    skill = installed / "skills/check-in/SKILL.md"
    text = skill.read_text()
    assert old in text
    skill.write_text(text.replace(old, new))
    with pytest.raises(RuntimeError):
        check_skills(installed)


def test_scheduled_check_example(record, record_id, raw_call):
    guide = (PLUGIN / "references/reminders.md").read_text().split("\n## Reminder commands\n")[0]
    preview, request, acknowledgement = [
        json.loads(text.replace("0123456789abcdef0123456789abcdef", record_id))
        for text in re.findall(r"`(\{.*?\})`", guide)
    ]
    due = raw_call("due", **preview)
    review, = due["invitations"]
    assert review["kind"] == "review" and review["week"] == "2026-W51"
    assert not (record / "preferences.md").exists()
    reserved = raw_call("reserve", **request)
    assert reserved["invitations"] == [review]
    assert raw_call("reserve", **request)["invitations"] == []
    assert "version" in raw_call("acknowledge", **acknowledgement)
    assert raw_call("due", **preview)["invitations"] == []


def test_record_command_examples(call, raw_call):
    commands = (PLUGIN / "references/commands.md").read_text()
    examples = {}
    for op, request in re.findall(r"\| `(\w+)` \| `([^\n`]+)` \|", commands):
        examples.setdefault(op, []).append(json.loads(request))

    def run(op, **returned_values):
        request, = examples[op]
        result = raw_call(op, **(request | returned_values))
        assert "error" not in result, result
        return result

    assert not run("status")["initialized"]
    setup, = examples["setup"]
    receipt = call("setup", **setup)
    assert setup["record_id"] == "new" and receipt["protected"]
    for requests in examples.values():
        for request in requests:
            if request.get("record_id") == "0123456789abcdef0123456789abcdef":
                request["record_id"] = receipt["record_id"]
    for request in examples["update"]:
        version = call("read", path=request["section"] + ".md")["version"]
        assert raw_call("update", **(request | {"version": version}))["fields"] == request["fields"]

    walk, fallback = examples["log"]
    receipt = raw_call("log", **walk)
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
                   versions={receipt["path"]: corrected["version"]}, confirmed=True)
    indoor, match, swap, skip = planned["ids"]
    logged = raw_call("log", **(fallback | {"planned_id": indoor}))
    dance = call("log", date=walk["date"], type="dance", minutes=25)
    decisions = {request["decision"]: request for request in examples["decide"]}
    version = dance["version"]
    for decision, planned_id in [
        ("link", match), ("decline", swap), ("substitute", swap), ("skip", skip),
    ]:
        assert set(decisions[decision]["versions"]) == {receipt["path"]}
        request = decisions[decision] | {"planned_id": planned_id, "versions": {receipt["path"]: version}}
        if "activity_id" in request:
            request["activity_id"] = receipt["id"] if decision == "link" else dance["id"]
        version = raw_call("decide", **request)["version"]
    outcomes = run("outcomes")
    assert outcomes["links"] == {indoor: logged["id"], match: receipt["id"], swap: dance["id"]}
    assert outcomes["by_id"] == {
        indoor: "fulfilled", match: "partial", swap: "fulfilled", skip: "skipped",
    }
    unlink = decisions["unlink"] | {"planned_id": match, "activity_id": receipt["id"],
                                    "versions": {receipt["path"]: version}}
    unlinked = raw_call("decide", **unlink)
    assert unlinked["id"] == match
    assert match not in run("outcomes")["links"]
    undo = decisions["unskip"] | {"planned_id": skip, "versions": {receipt["path"]: unlinked["version"]}}
    assert raw_call("decide", **undo)["id"] == skip
    assert run("outcomes")["by_id"][skip] == "unknown"


def test_restart_examples(raw_call):
    commands = (PLUGIN / "references/lifecycle.md").read_text()
    active = raw_call("setup", record_id="new")["record_id"]
    preview = raw_call("deletion_preview")
    request, = re.findall(r'`(\{"record_id":"[0-9a-f]{32}","version":"v1","confirmed":true\})`', commands)
    deletion = json.loads(request.replace("0123456789abcdef0123456789abcdef", active))
    deletion["version"] = preview["version"]
    assert raw_call("delete_record", **deletion)["remaining"] == []
    closed = raw_call("status")["record_id"]
    request, = re.findall(r'`(\{"record_id":"[0-9a-f]{32}","restart":true\})`', commands)
    restart = json.loads(request.replace("fedcba9876543210fedcba9876543210", closed))
    current = raw_call("setup", **restart)["record_id"]
    assert current not in {active, closed}


def test_csv_match_example(record, record_id, call, raw_call):
    commands = (PLUGIN / "references/imports.md").read_text()
    preview, request, _ = [json.loads(text) for text in re.findall(r"\x60(\{.*?\})\x60", commands)]
    (record / preview["file"]).write_text("date,type,duration\n2026-12-19,dance,25\n")
    dance = call("log", date="2026-12-19", type="dance", minutes=25)
    offered = raw_call("preview", **preview)["review"]
    example = request["review"]
    assert example["lines"] == {"2": {"path": dance["path"], "matches": {"a-789": dance["path"]}}}
    request.update(review=offered, record_id=record_id, decisions={"2": dance["id"]})
    assert raw_call("apply_import", **request)["saved"] == {"2026-W51": [dance["id"]]}


def test_summary_example(call):
    commands = (PLUGIN / "references/commands.md").read_text().split("## Check-in and progress")[1]
    request = json.loads(re.search(r"`(\{\"start\":.*?\})`", commands)[1])
    example = re.search(r"```json\n(.*?)```", commands, re.S)[1]
    planned = json.loads(example)["weeks"][0]["original"][0]
    activity = {key: value for key, value in planned.items() if key not in {"id", "path"}}
    call("setup")
    plan = call("plan", week="2026-W51", activities=[activity], confirmed=True,
                versions={planned["path"]: "missing"})
    logged = call("log", date="2026-12-14", type="walk", minutes=20, planned_id=plan["ids"][0])
    for placeholder, actual in [("p-123", plan["ids"][0]), ("a-123", logged["id"]), ("v2", logged["version"])]:
        example = example.replace(placeholder, actual)
    assert call("summary", **request) == json.loads(example)


@pytest.mark.parametrize("kind, section", [
    ("completed", "Completed activities"), ("goals", "Onboarding"), ("preferences", "Onboarding"),
    ("reflection", "Self-reflections"), ("planned", "Weekly plans"), ("review", "Reminders and weekly answers"),
])
def test_record_field_tables(kind, section):
    text = (PLUGIN / "references/record-format.md").read_text().split(f"\n## {section}\n")[1].split("\n## ")[0]
    tables = [dict(re.findall(r"^\| `(\w+)` \|.*\| (Yes|No) \|[^|]*\|$", table, re.M))
              for table in text.split("| Field |")[1:]]
    expected = {field: "Yes" if field in storage.REQUIRED[kind] else "No" for field in storage.FIELDS[kind]}
    assert expected in tables


def test_profile_fields_are_listed():
    text = (PLUGIN / "references/record-format.md").read_text()
    listed = text.split("`profile.md` supports ")[1].split(". Each is")[0]
    assert set(re.findall(r"`(\w+)`", listed)) == storage.PROFILE_FIELDS
