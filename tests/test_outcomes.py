import json
from pathlib import Path

import pytest


WEEK = "2026-W51"
PATH = f"weeks/{WEEK}.md"
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/week"
PLAN = json.loads((EXAMPLE / "plan.json").read_text())
EXPECTED = json.loads((EXAMPLE / "expected.json").read_text())


def test_week_decisions(week45, call):
    ids = week45
    request = {"planned_id": ids["friday"], "activity_id": ids["dance"]}
    assert call("outcomes", week="2026-W51")["counts"] == {"fulfilled": 1, "partial": 1, "skipped": 0, "unknown": 1}
    version = call("week", week=WEEK)["versions"][PATH]
    for step, decision in enumerate((None, "decline", "substitute")):
        if decision:
            saved = call("decide", **request, decision=decision, confirmed=step == 2, version=version)
            assert saved["id"] == ids["friday"]
            version = saved["version"]
        result = call("outcomes", week=WEEK)
        expected = EXPECTED[step]
        assert result["counts"] == expected["counts"]
        assert result["links"] == {ids[p]: ids[a] for p, a in expected["links"].items()}
        assert result["declined"] == [
            {name: ids[value] for name, value in pair.items()} for pair in expected["declined"]
        ]
        assert result["by_id"][ids["friday"]] == ("fulfilled" if step == 2 else "unknown")
        entries = call("read", path=PATH)["entries"]
        done = [e for e in entries if e["kind"] == "completed"]
        assert [e["id"] for e in done] == [ids["indoor"], ids["walk"], ids["dance"]]
        assert len(done) == expected["activities"]
        assert sum(e["minutes"] for e in done) == expected["known_minutes"]
    assert call("outcomes", week="2026-W51")["counts"]["fulfilled"] == 2


@pytest.mark.parametrize(("kind", "basis", "minutes", "status"), [
    ("indoor walk", "rain", 10, "fulfilled"),
    ("Indoor Walk", "rain", 10, "fulfilled"),
    ("indoor walk", "rain", 8, "partial"),
    ("indoor walk", "attempt", 10, "partial"),
    ("walk", "attempt", 10, "partial"),
    ("walk", "rain", 10, "partial"),
    ("walk", "attempt", None, "unknown"),
    ("walk", "attempt", 30, "fulfilled"),
    ("Walk", "attempt", 30, "fulfilled"),
])
def test_reported_basis(record, call, kind, basis, minutes, status):
    planned = call("plan", **PLAN)["ids"][0]
    logged = call("log", date="2026-12-14", type=kind, minutes=minutes, planned_id=planned, basis=basis)
    assert "id" in logged
    assert call("outcomes", week=WEEK)["by_id"][planned] == status


def test_clarified_fallback_retains_condition(record, call):
    monday = call("plan", **PLAN)["ids"][0]
    done = call("log", date="2026-12-14", type="indoor walk", minutes=10, intensity="light")
    link = call("decide", decision="link", planned_id=monday, activity_id=done["id"],
                basis="rain", version=done["version"])
    assert link["id"] == monday
    assert call("read", path=PATH)["entries"][-1]["basis"] == "rain"
    assert call("outcomes", week=WEEK)["by_id"][monday] == "fulfilled"


def test_correct_reported_intensity(record, call):
    monday = call("plan", **PLAN)["ids"][0]
    walk = call("log", date="2026-12-14", type="walk", minutes=30, intensity="light", planned_id=monday)
    assert call("outcomes", week=WEEK)["by_id"][monday] == "partial"
    call("correct", id=walk["id"], fields={"intensity": "Moderate"}, version=walk["version"])
    assert call("outcomes", week=WEEK)["by_id"][monday] == "fulfilled"


def test_clarify_skip_and_correct(record, call):
    monday, wednesday, friday = call("plan", **PLAN)["ids"]
    done = call("log", date="2026-12-14", type="walk", minutes=20)
    assert call("outcomes", week=WEEK)["counts"]["unknown"] == 3
    link = call("decide", decision="link", planned_id=monday, activity_id=done["id"], version=done["version"])
    assert call("outcomes", week=WEEK)["by_id"][monday] == "partial"
    correction = call("correct", id=done["id"], fields={"minutes": 30}, version=link["version"])
    skip = call("decide", decision="skip", planned_id=wednesday, version=correction["version"])
    assert call("outcomes", week=WEEK)["by_id"] == {monday: "fulfilled", wednesday: "skipped", friday: "unknown"}
    call("revise", id=monday, changes={"minutes": 40}, confirmed=True, version=skip["version"])
    assert call("outcomes", week=WEEK)["by_id"][monday] == "partial"


def test_no_implicit_substitution_or_double_credit(week45, call, record):
    ids = week45
    before = (record / PATH).read_bytes()
    version = call("read", path=PATH)["version"]
    pair = {"planned_id": ids["friday"], "activity_id": ids["dance"]}
    for invalid in [
        {"decision": "link"}, {"decision": "substitute"}, {"decision": "substitute", "confirmed": 1},
        {"decision": "substitute", "confirmed": True, "activity_id": ids["walk"]},
        {"decision": "substitute", "confirmed": True, "planned_id": ids["monday"]},
        {"decision": "link", "activity_id": "missing"}, {"decision": "decline", "planned_id": "missing"},
        {"decision": "skip", "planned_id": ids["wednesday"], "activity_id": None},
    ]:
        assert "error" in call("decide", version=version, **(pair | invalid))
    for planned in (ids["monday"], "missing"):
        assert "error" in call("log", type="walk", date="2026-12-14", minutes=30, planned_id=planned)
    assert (record / PATH).read_bytes() == before
    declined = call("decide", decision="decline", version=version, **pair)
    assert call("decide", decision="substitute", version=version, confirmed=True, **pair)["error"] == "conflict"
    assert call("decide", decision="substitute", version=declined["version"], **pair)["error"] == "unconfirmed"
    assert call("outcomes", week=WEEK)["declined"] == [pair]


def test_move_and_link_across_weeks(record, call):
    plan = call("plan", **PLAN)
    moved = plan["ids"][0]
    call("revise", id=moved, changes={"date": "2026-12-21"}, version=plan["version"], confirmed=True)
    done = call("log", type="walk", date="2026-12-21", minutes=30, planned_id=moved)
    original = call("outcomes", week=WEEK)
    assert original["rescheduled"] == [moved]
    assert moved not in original["by_id"]
    destination = call("outcomes", week="2026-W52")
    assert destination["by_id"] == {moved: "fulfilled"}
    assert destination["links"] == {moved: done["id"]}


def test_substitution_checks_both_versions_including_changes_during_save(root, record, record_id, call, monkeypatch):
    import plans
    import record as storage

    plan = call("plan", **PLAN)
    dance = call("log", date="2026-12-21", type="dance", minutes=25)
    pair = dict(planned_id=plan["ids"][2], activity_id=dance["id"], decision="substitute", confirmed=True)
    before = {PATH: plan["version"], dance["path"]: dance["version"]}
    correction = call("correct", id=dance["id"], version=dance["version"], fields={"minutes": 1, "type": "stretch"})
    assert call("decide", **pair, version=plan["version"])["error"] == "conflict"
    assert call("decide", **pair, versions=before)["error"] == "conflict"
    current = before | {dance["path"]: correction["version"]}
    target = record / dance["path"]
    open_temp = storage.NamedTemporaryFile

    def edit_activity(**kwargs):
        target.write_text(target.read_text().replace("minutes: 1", "minutes: 5"))
        return open_temp(**kwargs)

    monkeypatch.setattr(storage, "NamedTemporaryFile", edit_activity)
    with pytest.raises(storage.RecordError) as error:
        plans.decide(root, record_id=record_id, **pair, versions=current)
    assert error.value.response == {"error": "conflict", "path": dance["path"], "line": 1}
    assert call("outcomes", week=WEEK)["links"] == {}
    fresh = current | {dance["path"]: call("read", path=dance["path"])["version"]}
    assert call("decide", **pair, versions=fresh)["id"] == pair["planned_id"]


def test_mistaken_skip_keeps_new_report_and_needs_confirmation_to_undo(record, call):
    plan = call("plan", **PLAN)
    monday = plan["ids"][0]
    call("decide", planned_id=monday, decision="skip", version=plan["version"])
    saved = call("log", date="2026-12-14", type="walk", minutes=30, planned_id=monday)
    assert saved["needs_decision"] == monday
    assert call("outcomes", week=WEEK)["by_id"][monday] == "skipped"
    undo = dict(planned_id=monday, decision="unskip", version=saved["version"])
    assert call("decide", **undo)["error"] == "unconfirmed"
    assert call("decide", **(undo | {"version": plan["version"]}), confirmed=True)["error"] == "conflict"
    undone = call("decide", **undo, confirmed=True)
    assert call("outcomes", week=WEEK)["by_id"][monday] == "unknown"
    call("decide", planned_id=monday, decision="link", activity_id=saved["id"], version=undone["version"])
    assert call("outcomes", week=WEEK)["by_id"][monday] == "fulfilled"
    assert sum(e["kind"] == "completed" for e in call("read", path=PATH)["entries"]) == 1


@pytest.mark.parametrize("manual", [False, True])
def test_changed_substitution_requires_fresh_agreement_and_can_be_undone(week45, record, call, manual):
    friday, dance = week45["friday"], week45["dance"]
    pair = dict(planned_id=friday, activity_id=dance)
    version = call("read", path=PATH)["version"]
    accepted = call("decide", **pair, decision="substitute", version=version, confirmed=True)
    assert call("outcomes", week=WEEK)["by_id"][friday] == "fulfilled"
    if manual:
        path = record / PATH
        path.write_text(path.read_text().replace("type: dance", "type: stretch"))
    else:
        correction = call("correct", id=dance, version=accepted["version"], fields={"minutes": 1})
        assert correction["incompatible"] == {friday: dance}
    state = call("outcomes", week=WEEK)
    assert state["by_id"][friday] == "unknown"
    assert state["incompatible"] == {friday: dance} and friday not in state["links"]
    version = call("read", path=PATH)["version"]
    assert call("decide", **pair, decision="unlink", version=version)["error"] == "unconfirmed"
    assert "error" in call("decide", planned_id=friday, activity_id=week45["walk"], decision="unlink",
                           confirmed=True, version=version)
    undone = call("decide", **pair, decision="unlink", version=version, confirmed=True)
    assert call("outcomes", week=WEEK)["incompatible"] == {}
    items = call("read", path=PATH)["entries"]
    assert any(i["id"] == dance for i in items)
    assert not any("activity_version" in i for i in items)
    assert call("decide", **pair, decision="substitute", version=undone["version"])["error"] == "unconfirmed"
    call("decide", **pair, decision="substitute", version=undone["version"], confirmed=True)
    assert call("outcomes", week=WEEK)["by_id"][friday] == "fulfilled"


def test_unversioned_substitution_can_be_reconfirmed_without_relogging(week45, record, call):
    friday, dance = week45["friday"], week45["dance"]
    path = record / PATH
    header = f"### Planned [{friday}]"
    path.write_text(path.read_text().replace(header, f"{header}\n- activity_id: {dance}"))
    assert call("outcomes", week=WEEK)["incompatible"] == {friday: dance}
    pair = dict(planned_id=friday, activity_id=dance, decision="substitute",
                version=call("read", path=PATH)["version"])
    assert call("decide", **pair)["error"] == "unconfirmed"
    accepted = call("decide", **pair, confirmed=True)
    call("correct", id=dance, version=accepted["version"], fields={"notes": "A new note", "type": "Dance"})
    assert call("outcomes", week=WEEK)["links"][friday] == dance
    extra = call("log", planned_id=friday, date="2026-12-18", minutes=20, type="walk")
    assert extra["needs_decision"] == friday
    assert call("outcomes", week=WEEK)["links"][friday] == dance
    assert call("read", path=PATH)["entries"][-1]["id"] == extra["id"]


def test_unlink_requires_current_activity_version_exact_pair_and_confirmation(record, call):
    plan = call("plan", **PLAN)
    monday, other, _ = plan["ids"]
    call("revise", id=monday, changes={"date": "2026-12-21"}, version=plan["version"], confirmed=True)
    walk = call("log", type="walk", date="2026-12-21", minutes=30, planned_id=monday)
    source = record / walk["path"]
    edited = source.read_bytes().replace(b"type: walk", b"type: cycling") + "\n### Café\nGood ride!\n".encode()
    source.write_bytes(edited)
    planned = (record / PATH).read_bytes()
    request = {"planned_id": monday, "activity_id": walk["id"], "decision": "unlink",
               "version": call("read", path=walk["path"])["version"], "confirmed": True}
    for change, error in [({"confirmed": 1}, "unconfirmed"), ({"planned_id": other}, "invalid_input"),
                          ({"version": walk["version"]}, "conflict")]:
        assert call("decide", **(request | change))["error"] == error
        assert source.read_bytes() == edited
    assert call("decide", **request)["id"] == monday
    assert source.read_bytes() == edited.replace(f"- planned_id: {monday}\n- basis: attempt\n".encode(), b"")
    assert (record / PATH).read_bytes() == planned
    replacement = call("log", type="walk", date="2026-12-21", minutes=30, planned_id=monday)
    assert call("outcomes", week="2026-W52")["links"] == {monday: replacement["id"]}


def test_existing_link_and_conflicting_manual_edit(record, call):
    monday, wednesday, _ = call("plan", **PLAN)["ids"]
    walk = call("log", date="2026-12-14", type="walk", minutes=30)
    file = record / PATH
    file.write_text(file.read_text() + f"- planned_id: {monday}\n")
    result = call("outcomes", week=WEEK)
    assert result["by_id"][monday] == "fulfilled"
    assert result["links"] == {monday: walk["id"]}
    heading = f"### Planned [{wednesday}]"
    file.write_text(file.read_text().replace(heading, f"{heading}\n- activity_id: {walk['id']}"))
    assert call("outcomes", week=WEEK)["error"] == "invalid_record"


def test_reschedule_within_week(record, call):
    plan = call("plan", **PLAN)
    moved = plan["ids"][0]
    call("revise", id=moved, changes={"schedule": "evening"}, version=plan["version"], confirmed=True)
    result = call("outcomes", week=WEEK)
    assert result["rescheduled"] == [moved]
    assert result["counts"]["unknown"] == 3
