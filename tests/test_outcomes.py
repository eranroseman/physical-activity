import json
from pathlib import Path

import pytest


WEEK = "2026-W51"
NEXT = "2026-W52"
EXAMPLE = Path(__file__).resolve().parents[1] / "examples/week"
PLAN = json.loads((EXAMPLE / "plan.json").read_text(encoding="utf-8"))
EXPECTED = json.loads((EXAMPLE / "expected.json").read_text(encoding="utf-8"))


pytestmark = pytest.mark.usefixtures("record_id")


def versions(call, *weeks):
    return {week: call("week", week=week)["version"] for week in weeks or (WEEK,)}


def plan_week(call):
    return call("plan", **PLAN, versions=versions(call))


def activity(call, key):
    return next(e for e in call("read", section="completed")["entries"] if e["id"] == key)


def test_week_decisions(week45, call):
    ids = week45
    request = {"planned_id": ids["friday"], "activity_id": ids["dance"]}
    assert call("outcomes", week="2026-W51")["counts"] == {"fulfilled": 1, "partial": 1, "skipped": 0, "unknown": 1}
    current = versions(call)
    for step, decision in enumerate((None, "decline", "substitute")):
        if decision:
            saved = call("decide", **request, decision=decision, confirmed=step == 2, versions=current)
            assert saved["id"] == ids["friday"]
            current = saved["versions"]
        result = call("outcomes", week=WEEK)
        expected = EXPECTED[step]
        summary = call("summary", start="2026-12-14", end="2026-12-20", as_of="2026-12-20T18:00:00-06:00")
        week, = summary["weeks"]
        for name in ("activities", "known_minutes", "missing_durations"):
            assert summary[name] == week[name] == expected[name]
        for name in ("counts", "links", "declined", "reason_by_id"):
            assert week[name] == result[name]
        assert result["counts"] == expected["counts"]
        assert result["links"] == {ids[p]: ids[a] for p, a in expected["links"].items()}
        assert result["declined"] == [
            {name: ids[value] for name, value in pair.items()} for pair in expected["declined"]
        ]
        assert result["by_id"][ids["friday"]] == ("fulfilled" if step == 2 else "unknown")
        assert result["reason_by_id"] == ({} if step == 2 else {ids["friday"]: "no_link"})
        done = call("read", section="completed")["entries"]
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
def test_reported_basis(call, kind, basis, minutes, status):
    planned = plan_week(call)["ids"][0]
    logged = call("log", date="2026-12-14", type=kind, minutes=minutes, planned_id=planned, basis=basis)
    assert "id" in logged
    assert call("outcomes", week=WEEK)["by_id"][planned] == status


def test_clarified_fallback_retains_condition(call):
    monday = plan_week(call)["ids"][0]
    done = call("log", date="2026-12-14", type="indoor walk", minutes=10, intensity="light")
    link = call("decide", decision="link", planned_id=monday, activity_id=done["id"],
                basis="rain", versions=versions(call))
    assert link["id"] == monday
    assert call("read", section="completed")["entries"][-1]["basis"] == "rain"
    assert call("outcomes", week=WEEK)["by_id"][monday] == "fulfilled"


def test_correct_reported_intensity(call):
    monday = plan_week(call)["ids"][0]
    walk = call("log", date="2026-12-14", type="walk", minutes=30, intensity="light", planned_id=monday)
    assert call("outcomes", week=WEEK)["by_id"][monday] == "partial"
    call("correct", id=walk["id"], fields={"intensity": "Moderate"}, version=walk["version"])
    assert call("outcomes", week=WEEK)["by_id"][monday] == "fulfilled"


def test_clarify_skip_and_correct(call):
    monday, wednesday, friday = plan_week(call)["ids"]
    done = call("log", date="2026-12-14", type="walk", minutes=20)
    assert call("outcomes", week=WEEK)["counts"]["unknown"] == 3
    call("decide", decision="link", planned_id=monday, activity_id=done["id"], versions=versions(call))
    assert call("outcomes", week=WEEK)["by_id"][monday] == "partial"
    call("correct", id=done["id"], fields={"minutes": 30}, version=activity(call, done["id"])["version"])
    skip = call("decide", decision="skip", planned_id=wednesday, versions=versions(call))
    outcomes = call("outcomes", week=WEEK)
    assert outcomes["by_id"] == {monday: "fulfilled", wednesday: "skipped", friday: "unknown"}
    assert outcomes["reason_by_id"] == {friday: "no_link"}
    call("revise", id=monday, changes={"minutes": 40}, confirmed=True, versions=skip["versions"])
    assert call("outcomes", week=WEEK)["by_id"][monday] == "partial"


def test_no_implicit_substitution_or_double_credit(week45, call):
    ids = week45
    before = call("read", section="completed")
    current = versions(call)
    pair = {"planned_id": ids["friday"], "activity_id": ids["dance"]}
    for invalid in [
        {"decision": "link"}, {"decision": "substitute"}, {"decision": "substitute", "confirmed": 1},
        {"decision": "substitute", "confirmed": True, "activity_id": ids["walk"]},
        {"decision": "substitute", "confirmed": True, "planned_id": ids["monday"]},
        {"decision": "link", "activity_id": "missing"}, {"decision": "decline", "planned_id": "missing"},
        {"decision": "decline", "activity_id": ids["walk"]}, {"decision": "link", "activity_id": ids["walk"]},
        {"decision": "skip", "planned_id": ids["wednesday"], "activity_id": None},
    ]:
        assert "error" in call("decide", versions=current, **(pair | invalid))
    assert "error" in call("log", type="walk", date="2026-12-14", minutes=30, planned_id="missing")
    assert call("read", section="completed") == before
    declined = call("decide", decision="decline", versions=current, **pair)
    assert call("decide", decision="substitute",
                versions=current, confirmed=True, **pair)["error"] == "conflict"
    assert call("decide", decision="substitute",
                versions=declined["versions"], **pair)["error"] == "unconfirmed"
    assert call("outcomes", week=WEEK)["declined"] == [pair]


def test_second_attempt_is_saved_without_replacing_first(week45, call):
    planned = week45["wednesday"]
    first = activity(call, week45["walk"])
    extra = call("log", type="walk", date="2026-12-16", minutes=30, planned_id=planned)
    assert extra["needs_decision"] == planned
    assert activity(call, extra["id"]) == {
        "id": extra["id"], "date": "2026-12-16", "type": "walk", "minutes": 30, "version": extra["version"],
    }
    assert activity(call, first["id"]) == first
    outcome = call("outcomes", week=WEEK)
    assert outcome["links"][planned] == first["id"]
    assert outcome["by_id"][planned] == "partial"

    choice = {"planned_id": planned, "activity_id": extra["id"], "decision": "link"}
    current = versions(call)
    assert call("decide", **choice, versions=current) == {"error": "invalid_input"}
    unlinked = call("decide", planned_id=planned, activity_id=first["id"], decision="unlink",
                    confirmed=True, versions=current)
    assert call("decide", **choice, versions=unlinked["versions"])["id"] == planned
    assert call("outcomes", week=WEEK)["links"][planned] == extra["id"]


def test_move_and_link_across_weeks(call):
    plan = plan_week(call)
    moved = plan["ids"][0]
    call("revise", id=moved, changes={"date": "2026-12-21"},
         versions=versions(call, WEEK, NEXT), confirmed=True)
    done = call("log", type="walk", date="2026-12-21", minutes=30, planned_id=moved)
    original = call("outcomes", week=WEEK)
    assert original["rescheduled"] == [moved]
    assert moved not in original["by_id"]
    destination = call("outcomes", week="2026-W52")
    assert destination["by_id"] == {moved: "fulfilled"}
    assert destination["links"] == {moved: done["id"]}


def test_substitution_checks_both_versions(call):
    plan = plan_week(call)
    dance = call("log", date="2026-12-21", type="dance", minutes=25)
    pair = dict(planned_id=plan["ids"][2], activity_id=dance["id"], decision="substitute", confirmed=True)
    before = versions(call, WEEK, NEXT)
    call("correct", id=dance["id"], version=dance["version"], fields={"minutes": 1, "type": "stretch"})
    assert call("decide", **pair, versions=plan["versions"])["error"] == "invalid_input"
    assert call("decide", **pair, versions=before)["error"] == "conflict"
    assert call("outcomes", week=WEEK)["links"] == {}
    saved = call("decide", **pair, versions=versions(call, WEEK, NEXT))
    assert saved == {"id": pair["planned_id"], "versions": versions(call, WEEK, NEXT)}


def test_mistaken_skip_keeps_new_report_and_needs_confirmation_to_undo(call):
    plan = plan_week(call)
    monday = plan["ids"][0]
    call("decide", planned_id=monday, decision="skip", versions=plan["versions"])
    saved = call("log", date="2026-12-14", type="walk", minutes=30, planned_id=monday)
    assert saved["needs_decision"] == monday
    assert call("outcomes", week=WEEK)["by_id"][monday] == "skipped"
    undo = dict(planned_id=monday, decision="unskip", versions=versions(call))
    assert call("decide", **undo)["error"] == "unconfirmed"
    assert call("decide", **(undo | {"versions": plan["versions"]}), confirmed=True)["error"] == "conflict"
    undone = call("decide", **undo, confirmed=True)
    assert call("outcomes", week=WEEK)["by_id"][monday] == "unknown"
    call("decide", planned_id=monday, decision="link", activity_id=saved["id"], versions=undone["versions"])
    assert call("outcomes", week=WEEK)["by_id"][monday] == "fulfilled"
    assert len(call("read", section="completed")["entries"]) == 1


def change_substitution(week45, call):
    friday, dance = week45["friday"], week45["dance"]
    pair = dict(planned_id=friday, activity_id=dance)
    call("decide", **pair, decision="substitute", versions=versions(call), confirmed=True)
    assert call("outcomes", week=WEEK)["by_id"][friday] == "fulfilled"
    correction = call("correct", id=dance, version=activity(call, dance)["version"],
                      fields={"minutes": 1})
    assert correction["incompatible"] == {friday: dance}
    return pair


def test_changed_substitution_requires_fresh_agreement_and_can_be_undone(week45, call):
    friday, dance = week45["friday"], week45["dance"]
    pair = change_substitution(week45, call)
    state = call("outcomes", week=WEEK)
    assert state["by_id"][friday] == "unknown"
    assert state["incompatible"] == {friday: dance} and friday not in state["links"]
    current = versions(call)
    assert call("decide", **pair, decision="unlink", versions=current)["error"] == "unconfirmed"
    assert "error" in call("decide", planned_id=friday, activity_id=week45["walk"], decision="unlink",
                           confirmed=True, versions=current)
    undone = call("decide", **pair, decision="unlink", versions=current, confirmed=True)
    assert call("outcomes", week=WEEK)["incompatible"] == {}
    assert "planned_id" not in activity(call, dance)
    assert "substitution" not in activity(call, dance)
    assert call("decide", **pair, decision="substitute",
                versions=undone["versions"])["error"] == "unconfirmed"
    call("decide", **pair, decision="substitute", versions=undone["versions"], confirmed=True)
    assert call("outcomes", week=WEEK)["by_id"][friday] == "fulfilled"


def test_changed_substitution_can_be_reconfirmed_without_relogging(week45, call):
    friday, dance = week45["friday"], week45["dance"]
    pair = change_substitution(week45, call)
    assert call("outcomes", week=WEEK)["incompatible"] == {friday: dance}
    pair.update(decision="substitute", versions=versions(call))
    assert call("decide", **pair)["error"] == "unconfirmed"
    assert call("decide", **pair, confirmed=True)["id"] == friday
    fields = {"notes": "A new note", "type": "Dance"}
    assert call("correct", id=dance, version=activity(call, dance)["version"], fields=fields)["id"] == dance
    assert fields.items() <= activity(call, dance).items()
    assert call("outcomes", week=WEEK)["links"][friday] == dance
    extra = call("log", planned_id=friday, date="2026-12-18", minutes=20, type="walk")
    assert extra["needs_decision"] == friday
    assert call("outcomes", week=WEEK)["links"][friday] == dance
    assert "planned_id" not in activity(call, extra["id"])


def test_unlink_requires_current_activity_version_exact_pair_and_confirmation(call):
    plan = plan_week(call)
    monday, other, _ = plan["ids"]
    call("revise", id=monday, changes={"date": "2026-12-21"},
         versions=versions(call, WEEK, NEXT), confirmed=True)
    walk = call("log", type="walk", date="2026-12-21", minutes=30, planned_id=monday)
    stale = versions(call, WEEK, NEXT)
    receipt = call("correct", id=walk["id"], fields={"type": "cycling", "notes": "Café"}, version=walk["version"])
    assert receipt["incompatible"] == {monday: walk["id"]}
    current = versions(call, WEEK, NEXT)
    edited = activity(call, walk["id"])
    request = {"planned_id": monday, "activity_id": walk["id"], "decision": "unlink",
               "versions": current, "confirmed": True}
    for change, error in [({"confirmed": 1}, "invalid_input"), ({"planned_id": other}, "invalid_input"),
                          ({"versions": stale}, "conflict"), ({"versions": {NEXT: current[NEXT]}}, "invalid_input")]:
        assert call("decide", **(request | change))["error"] == error
        assert activity(call, walk["id"]) == edited
    assert call("decide", **request)["id"] == monday
    after = activity(call, walk["id"])
    del edited["planned_id"], edited["basis"]
    assert after == edited | {"version": after["version"]}
    replacement = call("log", type="walk", date="2026-12-21", minutes=30, planned_id=monday)
    assert call("outcomes", week="2026-W52")["links"] == {monday: replacement["id"]}


def test_reschedule_within_week(call):
    plan = plan_week(call)
    moved = plan["ids"][0]
    call("revise", id=moved, changes={"schedule": "evening"}, versions=plan["versions"], confirmed=True)
    result = call("outcomes", week=WEEK)
    assert result["rescheduled"] == [moved]
    assert result["counts"]["unknown"] == 3


def test_link_and_unlink_check_origin_and_destination_after_both_dates_change(call):
    planned = plan_week(call)["ids"][0]
    call("revise", id=planned, changes={"date": "2026-12-21"}, confirmed=True, versions=versions(call, WEEK, NEXT))
    walk = call("log", date="2026-12-09", type="walk", minutes=30)
    stale = versions(call, WEEK, NEXT)
    call("correct", id=walk["id"], fields={"date": "2026-12-21"}, version=walk["version"])
    pair = {"planned_id": planned, "activity_id": walk["id"]}
    for decision in ("link", "unlink"):
        request = pair | {"decision": decision, "confirmed": True}
        current = versions(call, WEEK, NEXT)
        for key in (WEEK, NEXT):
            assert call("decide", **request, versions={key: current[key]})["error"] == "invalid_input"
        assert call("decide", **request, versions=stale)["error"] == "conflict"
        saved = call("decide", **request, versions=current)
        assert saved == {"id": planned, "versions": versions(call, WEEK, NEXT)}
        links = call("outcomes", week=NEXT)["links"]
        assert links == ({planned: walk["id"]} if decision == "link" else {})


def test_unknown_attempt_and_changed_substitution(week45, call):
    import adherence
    from history import PlanningHistory
    import record
    wed, fri = week45["wednesday"], week45["friday"]
    call("correct", id=week45["walk"], version=activity(call, week45["walk"])["version"],
         fields={"minutes": None})
    call("decide", planned_id=fri, activity_id=week45["dance"], confirmed=True,
         decision="substitute", versions=versions(call))
    receipt = call("correct", id=week45["dance"], version=activity(call, week45["dance"])["version"],
                    fields={"minutes": 1})
    assert receipt["incompatible"] == {fri: week45["dance"]}
    result = call("outcomes", week=WEEK)
    assert result["reason_by_id"] == {wed: "untimed_attempt", fri: "incompatible_link"}
    assert result["links"][wed] == week45["walk"]
    assert result["incompatible"] == {fri: week45["dance"]}
    assert result["counts"] == {"fulfilled": 1, "partial": 0, "skipped": 0, "unknown": 2}
    with record.reading() as db:
        history = PlanningHistory(db)
    walk, dance = [adherence.assess(history, key) for key in (wed, fri)]
    assert walk.status == dance.status == "unknown"
    assert (walk.activity_id, walk.incompatible, walk.needs_follow_up) == (week45["walk"], False, False)
    assert (dance.activity_id, dance.incompatible, dance.needs_follow_up) == (week45["dance"], True, True)


def test_remove_linked_activity(week45, call):
    walk = activity(call, week45["walk"])
    assert call("remove", id=walk["id"], version=walk["version"], confirmed=True) == {"removed": walk["id"]}
    result = call("outcomes", week=WEEK)
    assert result["by_id"][week45["wednesday"]] == "unknown"
    assert week45["wednesday"] not in result["links"]


@pytest.mark.parametrize("decision", ["link", "substitute"])
def test_remove_decline_reopens_pair(call, decision):
    monday = plan_week(call)["ids"][0]
    walk = call("log", date="2026-12-14", type="walk", minutes=30)
    pair = dict(planned_id=monday, activity_id=walk["id"])
    for _ in range(2):
        assert call("decide", **pair, decision="decline", versions=versions(call))["id"] == monday
    assert call("outcomes", week=WEEK)["declined"] == [pair]
    assert call("decide", **pair, decision="link", versions=versions(call))["error"] == "invalid_input"
    refusal, = call("read", section="declined")["entries"]
    assert refusal["id"].startswith("d-")
    call("remove", id=refusal["id"], version=refusal["version"], confirmed=True)
    assert call("outcomes", week=WEEK)["declined"] == []
    assert call("decide", **pair, decision=decision, confirmed=True, versions=versions(call))["id"] == monday
    assert call("outcomes", week=WEEK)["links"] == {monday: walk["id"]}


def test_substitution_can_be_declined_elsewhere_but_never_counted_twice(call):
    monday, wed, _ = plan_week(call)["ids"]
    walk = call("log", date="2026-12-14", type="walk", minutes=30)
    call("decide", decision="substitute", confirmed=True, planned_id=monday, activity_id=walk["id"],
         versions=versions(call))
    pair = dict(planned_id=wed, activity_id=walk["id"])
    for decision in ("substitute", "link"):
        result = call("decide", **pair, decision=decision, confirmed=True, versions=versions(call))
        assert result == {"error": "invalid_input"}
    call("decide", **pair, decision="decline", versions=versions(call))
    result = call("outcomes", week=WEEK)
    assert result["links"] == {monday: walk["id"]}
    assert result["declined"] == [pair]


def test_invalid_basis_leaves_activity_unlinked(call):
    monday = plan_week(call)["ids"][0]
    walk = call("log", date="2026-12-14", type="walk", minutes=30)
    before = versions(call)
    for basis in (" ", 5, {}):
        assert call("decide", planned_id=monday, activity_id=walk["id"], decision="link",
                    basis=basis, versions=before) == {"error": "invalid_input", "field": "basis"}
    assert versions(call) == before


@pytest.mark.parametrize("change", ["skip", "unskip", "link"])
def test_stale_skip_decision_checks_versions_before_current_state(call, change):
    plan = plan_week(call)
    monday = plan["ids"][0]
    before = plan["versions"]
    if change == "unskip":
        before = call("decide", planned_id=monday, decision="skip", versions=before)["versions"]
    request = dict(planned_id=monday, decision="unskip" if change == "unskip" else "skip", confirmed=True)
    if change == "link":
        assert "id" in call("log", date="2026-12-14", type="walk", minutes=30, planned_id=monday)
    else:
        assert call("decide", **request, versions=before)["id"] == monday
    assert call("decide", **request, versions=before) == {"error": "conflict"}
    assert call("decide", **request, versions=versions(call)) == {"error": "invalid_input"}


@pytest.mark.parametrize("decision", ["skip", "link", "decline", "substitute"])
def test_malformed_confirmation_cannot_change_outcomes(call, decision):
    monday = plan_week(call)["ids"][0]
    walk = call("log", date="2026-12-14", type="walk", minutes=30)
    before = versions(call)
    pair = {} if decision == "skip" else {"activity_id": walk["id"]}
    result = call("decide", planned_id=monday, **pair, decision=decision, versions=before, confirmed="private")
    assert versions(call) == before
    assert result == {"error": "invalid_input", "field": "confirmed"}
