import json
from pathlib import Path
import re
import shutil

import pytest
import yaml

import fields
from tests.smoke_install import check_skills


PLUGIN = Path(__file__).resolve().parents[1] / "marketplace/plugins/physical-activity"


def test_guidance_resolves(tmp_path):
    installed = shutil.copytree(PLUGIN, tmp_path / "installed plugin")
    check_skills(installed)
    for skill in installed.glob("skills/*/SKILL.md"):
        start, header, body = skill.read_text(encoding="utf-8").split("---\n", 2)
        assert not start and body.strip()
        # Installers skip a skill whose header a strict parser rejects.
        fields = yaml.safe_load(header)
        assert fields["name"] == skill.parent.name
        assert fields["description"].startswith("Use when ")
        assert (skill.parent / "../../scripts/cli.py").is_file()
        picker = yaml.safe_load((skill.parent / "agents/openai.yaml").read_text(encoding="utf-8"))
        assert picker["interface"]["display_name"] and picker["interface"]["short_description"]
        name = fields["name"]
        assert re.search(r"\]\(\.\./\.\./references/commands\.md(?:#[\w-]+)?\)", body)
        if name == "check-in":
            postpone = body.index("reminders.md#postpone)")
            delivery = body.index("reminders.md#check-at-delivery-or-in-conversation)")
            assert postpone < delivery < body.index("references/coaching.md)")
            assert delivery < body.index("commands.md#weekly-review)")
        if name in {"coach", "onboard", "plan"}:
            assert "](../../references/reminders.md#schedule-the-check)" in body
        if name in {"log", "progress"}:
            assert "](../../references/commands.md#outcomes-and-decisions)" in body
        if name == "progress":
            assert "](../../references/commands.md#summary)" in body
        else:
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
    text = skill.read_text(encoding="utf-8")
    assert old in text
    skill.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(RuntimeError):
        check_skills(installed)


def test_scheduled_check_example(record_id, raw_call):
    guide = (PLUGIN / "references/reminders.md").read_text(encoding="utf-8")
    delivery = guide.split("\n## Check at delivery or in conversation\n")[1].split("\n## ")[0]
    preview, request, acknowledgement = [
        json.loads(text.replace("0123456789abcdef0123456789abcdef", record_id))
        for text in re.findall(r"`(\{.*?\})`", delivery)
    ]
    due = raw_call("due", **preview)
    review, = due["invitations"]
    assert review["kind"] == "review" and review["week"] == "2026-W51"
    assert raw_call("read", section="preferences")["fields"] == {}
    reserved = raw_call("reserve", **request)
    assert reserved["invitations"] == [review]
    assert reserved["reserved_until"] == "2026-12-20T18:10:00-06:00"
    assert raw_call("reserve", **request)["invitations"] == []
    assert "version" in raw_call("acknowledge", **acknowledgement)
    assert raw_call("due", **preview)["invitations"] == []


def test_record_command_examples(call, raw_call):
    commands = (PLUGIN / "references/commands.md").read_text(encoding="utf-8")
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
    assert setup == {"confirmed": True} and receipt["record_id"]
    for requests in examples.values():
        for request in requests:
            if request.get("record_id") == "0123456789abcdef0123456789abcdef":
                request["record_id"] = receipt["record_id"]
    for request in examples["update"]:
        version = call("read", section=request["section"])["version"]
        assert raw_call("update", **(request | {"version": version}))["fields"] == request["fields"]

    walk, fallback = examples["log"]
    receipt = raw_call("log", **walk)
    saved = run("read")
    assert saved["entries"][0]["id"] == receipt["id"]
    corrected = run("correct", id=receipt["id"], version=saved["entries"][0]["version"])
    reflection = run("reflect", activity_id=corrected["id"])
    assert reflection["fields"]["activity_id"] == receipt["id"]
    assert run("remove", id=reflection["id"], version=reflection["version"]) == {"removed": reflection["id"]}

    before = run("week")
    plan = run("plan", versions={"2026-W53": before["version"]})
    versions = {w: call("week", week=w)["version"] for w in ("2026-W53", "2027-W01")}
    assert examples["revise"][0]["versions"].keys() == versions.keys()
    run("revise", id=plan["ids"][0], versions=versions)
    assert run("week")["outgoing"][0]["id"] == plan["ids"][0]

    # The decision examples refer to four commitments in the logged week.
    week = receipt["week"]
    activity, = examples["plan"][0]["activities"]
    planned = call("plan", week=week, activities=[activity | {"date": None}] * 4,
                   versions={week: call("week", week=week)["version"]}, confirmed=True)
    indoor, match, swap, skip = planned["ids"]
    logged = raw_call("log", **(fallback | {"planned_id": indoor}))
    dance = call("log", date=walk["date"], type="dance", minutes=25)
    decisions = {request["decision"]: request for request in examples["decide"]}
    version = call("week", week=week)["version"]
    for decision, planned_id in [
        ("link", match), ("decline", swap), ("substitute", swap), ("skip", skip),
    ]:
        assert set(decisions[decision]["versions"]) == {week}
        request = decisions[decision] | {"planned_id": planned_id, "versions": {week: version}}
        if "activity_id" in request:
            request["activity_id"] = receipt["id"] if decision == "link" else dance["id"]
        version = raw_call("decide", **request)["versions"][week]
    outcomes = run("outcomes")
    assert outcomes["links"] == {indoor: logged["id"], match: receipt["id"], swap: dance["id"]}
    assert outcomes["by_id"] == {
        indoor: "fulfilled", match: "partial", swap: "fulfilled", skip: "skipped",
    }
    unlink = decisions["unlink"] | {"planned_id": match, "activity_id": receipt["id"],
                                    "versions": {week: version}}
    unlinked = raw_call("decide", **unlink)
    assert unlinked["id"] == match
    assert match not in run("outcomes")["links"]
    undo = decisions["unskip"] | {"planned_id": skip, "versions": unlinked["versions"]}
    assert raw_call("decide", **undo)["id"] == skip
    assert run("outcomes")["by_id"][skip] == "unknown"


def test_plan_change_preview_examples(record_id, call, raw_call):
    commands = (PLUGIN / "references/commands.md").read_text(encoding="utf-8")
    section = commands.split("\n## Plan change preview\n")[1].split("\n## ")[0]
    revision, revise, replacement, decide, reclassify, substitute = [
        json.loads(example) for example in re.findall(r"`(\{.*?\})`", section)
    ]
    walk_plan = {
        "type": "walk", "minutes": 30, "intensity": "moderate", "date": "2027-01-03", "schedule": "after lunch",
    }
    planned_id, = call("plan", week="2026-W53", activities=[walk_plan],
                       confirmed=True, versions={"2026-W53": call("week", week="2026-W53")["version"]})["ids"]
    revision["planned_id"] = planned_id
    offered = raw_call("preview_plan_change", **revision)
    assert offered["record_id"] == record_id
    assert offered["change"] == revise["changes"]
    revise.update(id=planned_id, record_id=offered["record_id"], preview_version=offered["preview_version"])
    assert raw_call("revise", **revise)["id"] == planned_id

    walk = call("log", date="2027-01-04", type="walk", minutes=20, planned_id=planned_id)["id"]
    dance = call("log", date="2027-01-05", type="dance", minutes=25)["id"]
    replacement.update(planned_id=planned_id, expected_activity_id=walk, activity_id=dance)
    offered = raw_call("preview_plan_change", **replacement)
    assert offered["current_activity"]["id"] == walk
    assert offered["replacement_activity"]["id"] == dance
    decide.update(offered["change"], planned_id=planned_id, record_id=offered["record_id"],
                  preview_version=offered["preview_version"])
    assert raw_call("decide", **decide)["id"] == planned_id
    assert call("outcomes", week="2027-W01")["links"] == {planned_id: dance}

    fallback = {"condition": "rain", "type": "indoor walk", "minutes": 10}
    other, = call("plan", week="2027-W01", confirmed=True,
                  activities=[walk_plan | {"date": "2027-01-06", "fallback": fallback}],
                  versions={"2027-W01": call("week", week="2027-W01")["version"]})["ids"]
    indoor = call("log", date="2027-01-06", type="indoor walk", minutes=5, planned_id=other, basis="rain")["id"]
    for example in (reclassify, substitute):
        assert example["activity_id"] == example["expected_activity_id"]
        example.update(planned_id=other, expected_activity_id=indoor, activity_id=indoor)
    offered = raw_call("preview_plan_change", **reclassify)
    assert offered["current_activity"] == offered["replacement_activity"]
    assert offered["current_activity"]["basis"] == "rain"
    substitute.update(record_id=offered["record_id"], preview_version=offered["preview_version"])
    assert raw_call("decide", **substitute)["id"] == other
    outcomes = call("outcomes", week="2027-W01")
    assert outcomes["links"][other] == indoor and outcomes["by_id"][other] == "fulfilled"


def test_deletion_and_first_save_examples(raw_call, record_id):
    guide = (PLUGIN / "references/deletion.md").read_text(encoding="utf-8")
    preview, deletion, damaged = [json.loads(text) for text in re.findall(r"`(\{.*?\})`", guide)]
    shown = raw_call("deletion_preview", **preview)
    assert deletion.pop("record_id") == "0123456789abcdef0123456789abcdef"
    assert deletion == damaged
    deletion.update(version=shown["version"], record_id=record_id)
    assert raw_call("delete_record", **deletion) == {"deleted": True}
    assert raw_call("status") == {"initialized": False}
    guide = (PLUGIN / "references/commands.md").read_text(encoding="utf-8")
    setup = json.loads(re.search(r"\| `setup` \| `(.*?)`", guide)[1])
    assert raw_call("setup", **setup)["record_id"] != record_id


def test_csv_match_example(root, record_id, call, raw_call):
    commands = (PLUGIN / "references/imports.md").read_text(encoding="utf-8")
    preview, request, _ = [json.loads(text) for text in re.findall(r"`(\{.*?\})`", commands)]
    (root / preview["file"]).write_text("date,type,duration\n2026-12-19,dance,25\n", encoding="utf-8")
    dance = call("log", date="2026-12-19", type="dance", minutes=25)
    offered = raw_call("preview", **preview)
    assert offered["rows"][0]["matches"] == [dance["id"]]
    assert request["decisions"] == {"2": "a-789"}
    request.update(version=offered["version"], record_id=record_id, decisions={"2": dance["id"]})
    assert raw_call("apply_import", **request)["saved"] == {"2026-W51": [dance["id"]]}


def test_summary_example(call):
    commands = (PLUGIN / "references/commands.md").read_text(encoding="utf-8")
    summary = commands.split("\n## Summary\n")[1].split("\n## ")[0]
    request = json.loads(re.search(r"`(\{\"start\":.*?\})`", summary)[1])
    example = re.search(r"```json\n(.*?)```", summary, re.S)[1]
    planned = json.loads(example)["weeks"][0]["original"][0]
    activity = {key: value for key, value in planned.items() if key != "id"}
    call("setup", confirmed=True)
    plan = call("plan", week="2026-W51", activities=[activity], confirmed=True,
                versions={"2026-W51": call("week", week="2026-W51")["version"]})
    logged = call("log", date="2026-12-14", type="walk", minutes=20, planned_id=plan["ids"][0])
    version = call("week", week="2026-W51")["version"]
    for placeholder, actual in [("p-123", plan["ids"][0]), ("a-123", logged["id"]), ("v2", version)]:
        example = example.replace(placeholder, actual)
    assert call("summary", **request) == json.loads(example)


@pytest.mark.parametrize("kind, section", [
    ("completed", "Completed activities"), ("goals", "Onboarding"), ("preferences", "Onboarding"),
    ("reflection", "Self-reflections"), ("planned", "Weekly plans"), ("review", "Weekly review"),
])
def test_record_field_tables(kind, section):
    commands = (PLUGIN / "references/commands.md").read_text(encoding="utf-8")
    text = commands.split(f"\n## {section}\n")[1].split("\n## ")[0]
    tables = [dict(re.findall(r"^\| `(\w+)` \|.*\| (Yes|No) \|[^|]*\|$", table, re.M))
              for table in text.split("| Field |")[1:]]
    allowed = fields.TOPICS | {"completed": fields.ACTIVITY_FIELDS, "planned": fields.PLAN_FIELDS,
                              "reflection": {"date", "text", "activity_id"}, "review": {"answers", "complete"}}
    expected = {field: "Yes" if field in fields.REQUIRED[kind] else "No" for field in allowed[kind]}
    assert expected in tables


def test_profile_fields_are_listed():
    text = (PLUGIN / "references/commands.md").read_text(encoding="utf-8")
    listed = text.split("`profile` supports ")[1].split(". Each is")[0]
    assert set(re.findall(r"`(\w+)`", listed)) == fields.PROFILE_FIELDS


@pytest.mark.parametrize("path", sorted(PLUGIN.rglob("*.md")),
                         ids=lambda p: p.name if p.name != "SKILL.md" else p.parent.name)
def test_guidance_has_no_trace_of_files(path):
    text = path.read_text(encoding="utf-8")
    for old in ("coaching/", '.md"', "revoked", "restart", "protected", "`export`", "editable Markdown", "plan_exists"):
        assert old not in text, old
