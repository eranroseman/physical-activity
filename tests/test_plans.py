import json
from pathlib import Path
import subprocess
import sys

import pytest

import record as record_module


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/week/plan.json"
SCRIPTS = Path(__file__).resolve().parents[1] / "marketplace/plugins/physical-activity/scripts"
WALK = {"type": "walk", "intensity": "moderate", "minutes": 30, "date": None, "schedule": "after lunch"}
UNKNOWN = "p-00000000-0000-0000-0000-000000000000"


def version(call, *weeks):
    return {week: call("week", week=week)["version"] for week in weeks}


def add(call, week, *activities):
    return call("plan", week=week, activities=list(activities) or [WALK], versions=version(call, week), confirmed=True)


def move(call, key, day, *weeks):
    return call("revise", id=key, changes={"date": day}, versions=version(call, *weeks), confirmed=True)


def insert(record_id, statement, *values):
    """Save facts whose commands come later."""
    with record_module.writing(record_id) as db:
        db.execute(statement, values)


def ids(items):
    return [item["id"] for item in items]


def test_add_to_an_existing_week(call, record_id):
    before = version(call, "2026-W51")
    first = call("plan", week="2026-W51", activities=[WALK | {"date": "2026-12-16"}],
                 versions=before, confirmed=True)
    assert call("plan", week="2026-W51", activities=[WALK | {"date": "2026-12-16"}],
                versions=before, confirmed=True)["error"] == "conflict"
    swim = call("plan", week="2026-W51", versions=first["versions"], confirmed=True,
                activities=[WALK | {"type": "swim", "date": "2026-12-17"}])
    view = call("week", week="2026-W51")
    assert ids(view["original"]) == first["ids"]
    assert ids(view["added"]) == swim["ids"]
    assert set(ids(view["active"])) == {*first["ids"], *swim["ids"]}
    assert swim["versions"] == {"2026-W51": view["version"]}


def test_activity_in_another_week_keeps_the_proposal(call, record_id):
    before = version(call, "2026-W51")
    call("log", date="2026-12-07", type="walk", minutes=20)
    assert version(call, "2026-W51") == before
    call("log", date="2026-12-14", type="walk", minutes=20)
    assert version(call, "2026-W51") != before


def test_move_across_weeks_needs_both(call, record_id):
    walk, = add(call, "2026-W51")["ids"]
    for week in ("2026-W51", "2026-W52"):
        assert move(call, walk, "2026-12-21", week) == {"error": "invalid_input", "field": "versions"}
    assert call("week", week="2026-W51")["changes"] == []
    moved = move(call, walk, "2026-12-21", "2026-W51", "2026-W52")
    assert moved == {"id": walk, "versions": version(call, "2026-W51", "2026-W52")}
    origin, destination = (call("week", week=week) for week in ("2026-W51", "2026-W52"))
    assert (ids(origin["original"]), ids(origin["outgoing"]), origin["active"]) == ([walk], [walk], [])
    assert (destination["original"], destination["outgoing"], ids(destination["active"])) == ([], [], [walk])


def test_incoming_move_does_not_make_the_first_plan_added(call, record_id):
    walk, = add(call, "2026-W51")["ids"]
    move(call, walk, "2026-12-21", "2026-W51", "2026-W52")
    first = add(call, "2026-W52")["ids"]
    view = call("week", week="2026-W52")
    assert (ids(view["original"]), view["added"]) == (first, [])
    assert ids(view["active"]) == [walk, *first]
    # A commitment that has left still makes the week planned.
    later = add(call, "2026-W51")["ids"]
    view = call("week", week="2026-W51")
    assert (ids(view["original"]), ids(view["added"])) == ([walk], later)


def test_week_version_covers_every_fact_in_it(call, record_id):
    walk, moved = add(call, "2026-W51", WALK, WALK)["ids"]
    move(call, moved, "2026-12-21", "2026-W51", "2026-W52")
    done = call("log", date="2026-12-14", type="walk", minutes=20)
    late = call("log", date="2026-12-28", type="walk", minutes=20)["id"]
    weeks = ("2026-W51", "2026-W52", "2026-W53")
    before = version(call, *weeks)

    def changed():
        nonlocal before
        previous, before = before, version(call, *weeks)
        return {week for week in weeks if before[week] != previous[week]}

    assert call("reflect", date="2026-12-14", text="Good.", activity_id=done["id"])["id"]
    assert call("review", week="2026-W51", answers={"helped": "Company"}, complete=True, version="new")["id"]
    insert(record_id, "INSERT INTO sources VALUES ('i-1', ?, 'watch', NULL, ?, 1)", done["id"], "f" * 64)
    assert changed() == set()
    current = call("read", section="completed")["entries"][0]
    assert call("correct", id=done["id"], version=current["version"], fields={"notes": "Windy"})["id"] == done["id"]
    assert changed() == {"2026-W51"}
    insert(record_id, "INSERT INTO declined VALUES ('d-1', ?, ?)", moved, done["id"])
    assert changed() == {"2026-W51", "2026-W52"}
    # The activity's week changes too, because it is no longer free to support something else.
    insert(record_id, "INSERT INTO links VALUES (?, ?, 'attempt', NULL)", moved, late)
    assert changed() == set(weeks)
    insert(record_id, "UPDATE links SET basis = NULL, approved = ?", "0" * 64)
    assert changed() == set(weeks)
    insert(record_id, "UPDATE planned SET skipped = 1 WHERE id = ?", walk)
    assert changed() == {"2026-W51"}
    call("revise", id=moved, changes={"minutes": 20}, versions=version(call, "2026-W51", "2026-W52"), confirmed=True)
    assert changed() == {"2026-W51", "2026-W52"}


def test_removing_a_commitment_keeps_the_linked_activity(call, record_id):
    walk, other = add(call, "2026-W51", WALK, WALK)["ids"]
    done = call("log", date="2026-12-14", type="walk", minutes=20)["id"]
    before = call("read", section="planned")["entries"][0]["version"]
    move(call, walk, "2026-12-21", "2026-W51", "2026-W52")
    assert call("remove", id=walk, version=before, confirmed=True) == {"error": "conflict"}
    moved = call("read", section="planned")["entries"][0]["version"]
    insert(record_id, "INSERT INTO links VALUES (?, ?, 'attempt', NULL)", walk, done)
    linked = call("read", section="planned")["entries"][0]["version"]
    insert(record_id, "INSERT INTO declined VALUES ('d-1', ?, ?)", other, done)
    insert(record_id, "INSERT INTO reminders (id, planned_id) VALUES ('daily/x', ?)", walk)
    assert call("remove", id=walk, version=moved, confirmed=True) == {"error": "conflict"}
    assert call("remove", id=walk, version=linked, confirmed=True) == {"removed": walk}
    with record_module.reading() as db:
        for table in ("changes", "links", "reminders"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
    activity, = call("read", section="completed")["entries"]
    assert (activity["id"], activity["declined"]) == (done, ["d-1"])
    assert "planned_id" not in activity
    view = call("week", week="2026-W51")
    assert (ids(view["original"]), view["changes"], view["outgoing"]) == ([other], [], [])
    assert call("week", week="2026-W52")["active"] == []


def test_read_planned(call, record_id):
    fallback = {"condition": "rain", "type": "yoga", "minutes": 10}
    walk, = add(call, "2026-W51", WALK | {"date": "2026-12-16", "fallback": fallback})["ids"]
    swim, = add(call, "2026-W51", WALK | {"type": "swim"})["ids"]
    move(call, walk, "2027-01-05", "2026-W51", "2027-W01")
    move(call, walk, None, "2026-W51", "2027-W01")
    done = call("log", date="2026-12-14", type="walk", minutes=20)["id"]
    insert(record_id, "INSERT INTO links VALUES (?, ?, 'attempt', NULL)", walk, done)
    first, second = call("read", section="planned")["entries"]
    assert first == WALK | {
        "id": walk, "week": "2026-W51", "date": "2026-12-16", "fallback": fallback, "added": False,
        "skipped": False, "changes": [{"date": "2027-01-05"}, {"date": None}],
        "activity_id": done, "basis": "attempt", "version": first["version"],
    }
    assert (second["id"], second["added"], second["changes"]) == (swim, True, [])
    assert not second.keys() & {"activity_id", "basis", "substitution"}
    insert(record_id, "UPDATE links SET basis = NULL, approved = ?", "0" * 64)
    substituted = call("read", section="planned")["entries"][0]
    assert substituted["substitution"] is True and not substituted.keys() & {"basis", "approved"}

    def found(start, end):
        return ids(call("read", section="planned", start=start, end=end)["entries"])

    assert found("2026-12-20", "2026-12-20") == [walk, swim]
    assert found("2027-01-10", None) == found("2027-01-04", "2027-01-04") == [walk]
    # The weeks between the two hold no part of it.
    assert found("2026-12-21", "2027-01-03") == found("2027-01-11", None) == []
    assert call("read")["planned"] == {"count": 2, "first": "2026-12-14", "last": "2027-01-10"}


def test_confirm_current_version(call, record_id):
    request = {"week": "2026-W51", "activities": [WALK], "versions": version(call, "2026-W51")}
    assert call("plan", **request, confirmed=False) == {"error": "unconfirmed"}
    call("log", date="2026-12-14", type="dance", minutes=10)
    assert call("plan", **request, confirmed=True) == {"error": "conflict"}
    assert call("week", week="2026-W51")["original"] == []
    request["versions"] = version(call, "2026-W51")
    plan = call("plan", **request, confirmed=True)
    assert plan["versions"] == version(call, "2026-W51")
    change = {"id": plan["ids"][0], "changes": {"schedule": "evening"}, "versions": plan["versions"]}
    for refusal in (False, "yes", 1):
        assert "error" in call("plan", **request | {"versions": plan["versions"]}, confirmed=refusal)
        assert "error" in call("revise", **change, confirmed=refusal)
    assert version(call, "2026-W51") == plan["versions"]
    assert call("revise", **change, confirmed=True)["id"] == plan["ids"][0]
    assert call("revise", **change, confirmed=True) == {"error": "conflict"}
    assert len(call("week", week="2026-W51")["changes"]) == 1


def test_iso_year_move(call, record_id):
    walk, = add(call, "2026-W53", WALK | {"date": "2027-01-03"})["ids"]
    origin_before_move = version(call, "2026-W53")
    first = move(call, walk, "2027-01-04", "2026-W53", "2027-W01")
    assert ids(call("week", week="2026-W53")["outgoing"]) == [walk]
    incoming = call("week", week="2027-W01")
    assert ids(incoming["active"]) == [walk]
    assert incoming["version"] == first["versions"]["2027-W01"]
    request = dict(id=walk, changes={"date": "2027-01-11", "schedule": "morning"}, confirmed=True)
    destinations = version(call, "2027-W01", "2027-W02")
    assert call("revise", **request, versions=destinations) == {"error": "invalid_input", "field": "versions"}
    assert call("revise", **request, versions=origin_before_move | destinations) == {"error": "conflict"}
    before = first["versions"] | destinations
    second = call("revise", **request, versions=before)
    source = call("week", week="2026-W53")
    assert source["original"][0]["date"] == "2027-01-03"
    assert [c["date"] for c in source["changes"]] == ["2027-01-04", "2027-01-11"]
    assert source["active"] == call("week", week="2027-W01")["active"] == []
    final = call("week", week="2027-W02")
    assert source["outgoing"] == final["active"]
    assert source["changes"] == final["changes"]
    assert final["active"] == [WALK | {"id": walk, "date": "2027-01-11", "schedule": "morning"}]
    assert second["versions"] == version(call, *before)
    assert all(second["versions"][week] != old for week, old in before.items())


def test_open_day_after_move_stays_in_destination(call, record_id):
    walk, = add(call, "2026-W51")["ids"]
    move(call, walk, "2026-12-21", "2026-W51", "2026-W52")
    move(call, walk, None, "2026-W51", "2026-W52")
    assert call("week", week="2026-W51")["active"] == []
    active, = call("week", week="2026-W52")["active"]
    assert (active["id"], active["date"]) == (walk, None)


def test_preview_revision_binds_the_exact_cross_week_change(call, record_id):
    walk, = add(call, "2026-W51")["ids"]
    move(call, walk, "2026-12-21", "2026-W51", "2026-W52")
    changes = {"date": "2027-01-04", "schedule": "evening"}
    preview = call("preview_plan_change", operation="revise", planned_id=walk, changes=changes)
    weeks = ("2026-W51", "2026-W52", "2027-W01")
    assert preview["record_id"] == record_id
    assert preview["planned_id"] == walk
    assert preview["current"] == WALK | {
        "id": walk, "date": "2026-12-21", "week": "2026-W52", "original_week": "2026-W51", "skipped": False,
    }
    assert preview["change"] == changes
    assert preview["versions"] == version(call, *weeks)
    request = {"id": walk, "changes": changes, "preview_version": preview["preview_version"]}
    assert call("revise", **request, confirmed=False) == {"error": "unconfirmed"}
    assert call("revise", **(request | {"changes": changes | {"schedule": "morning"}}),
                confirmed=True) == {"error": "conflict"}
    assert version(call, *weeks) == preview["versions"]
    call("log", date="2027-01-08", type="dance", minutes=20)
    assert call("revise", **request, confirmed=True) == {"error": "conflict"}
    fresh = call("preview_plan_change", operation="revise", planned_id=walk, changes=changes)
    saved = call("revise", **(request | {"preview_version": fresh["preview_version"]}), confirmed=True)
    assert saved == {"id": walk, "versions": version(call, *weeks)}
    assert call("week", week="2027-W01")["active"] == [WALK | changes | {"id": walk}]


def test_preview_version_cannot_cross_record_identity(call, record_id):
    walk, = add(call, "2026-W51")["ids"]
    changes = {"minutes": 20}
    preview = call("preview_plan_change", operation="revise", planned_id=walk, changes=changes)
    replacement_id = "0" * 32
    insert(record_id, "UPDATE meta SET record_id = ?", replacement_id)
    assert version(call, "2026-W51") == preview["versions"]
    request = {"id": walk, "changes": changes, "preview_version": preview["preview_version"], "confirmed": True}
    assert call("revise", **request) == {"error": "conflict"}
    assert call("revise", **request, record_id=replacement_id) == {"error": "conflict"}
    assert call("week", week="2026-W51")["changes"] == []


@pytest.fixture
def linked_commitment(call, record_id):
    walk, = add(call, "2026-W51")["ids"]
    move(call, walk, "2026-12-21", "2026-W51", "2026-W52")
    old = call("log", date="2026-12-09", type="walk", minutes=20, planned_id=walk)["id"]
    new = call("log", date="2026-12-29", type="dance", minutes=30)["id"]
    return {"planned_id": walk, "expected_activity_id": old, "activity_id": new}


@pytest.mark.parametrize("existing_substitution", [False, True])
def test_preview_replacement_applies_in_one_write(call, record_id, linked_commitment, existing_substitution):
    pair = linked_commitment
    walk, old, new = (pair[name] for name in ("planned_id", "expected_activity_id", "activity_id"))
    if existing_substitution:
        weeks = ("2026-W50", "2026-W51", "2026-W52")
        call("decide", planned_id=walk, activity_id=old, decision="unlink", versions=version(call, *weeks),
             confirmed=True)
        call("decide", planned_id=walk, activity_id=old, decision="substitute", versions=version(call, *weeks),
             confirmed=True)
    for occurrence, (activity, day) in enumerate(((old, "2026-12-09"), (new, "2026-12-29")), start=1):
        call("reflect", activity_id=activity, date=day, text="Enjoyed it")
        insert(record_id, "INSERT INTO sources VALUES (?, ?, 'watch', NULL, ?, ?)",
               f"i-{occurrence}", activity, "f" * 64, occurrence)
    before = {section: call("read", section=section)["entries"] for section in ("completed", "reflections", "sources")}
    preview = call("preview_plan_change", operation="replace", **pair)
    weeks = ("2026-W50", "2026-W51", "2026-W52", "2026-W53")
    assert preview["current"]["activity_id"] == old
    assert [preview["current_activity"], preview["replacement_activity"]] == before["completed"]
    assert preview["change"] == {"expected_activity_id": old, "activity_id": new}
    assert preview["versions"] == version(call, *weeks)
    request = pair | {"decision": "substitute", "preview_version": preview["preview_version"]}
    assert call("decide", **request) == {"error": "unconfirmed"}
    assert call("decide", **pair, decision="substitute", confirmed=True) == {
        "error": "invalid_input", "field": "preview_version",
    }
    assert version(call, *weeks) == preview["versions"]
    saved = call("decide", **request, confirmed=True)
    assert saved == {"id": walk, "versions": version(call, *weeks)}
    assert call("decide", **request, confirmed=True) == {"error": "conflict"}
    assert all(saved["versions"][week] != preview["versions"][week] for week in weeks)
    outcome = call("outcomes", week="2026-W52")
    assert outcome["by_id"] == {walk: "fulfilled"}
    assert outcome["links"] == {walk: new}
    after = call("read", section="completed")["entries"]
    link_fields = {"version", "planned_id", "basis", "substitution"}
    assert [{k: v for k, v in item.items() if k not in link_fields} for item in after] == [
        {k: v for k, v in item.items() if k not in link_fields} for item in before["completed"]
    ]
    assert after[1]["planned_id"] == walk and after[1]["substitution"]
    for section in ("reflections", "sources"):
        assert call("read", section=section)["entries"] == before[section]


def test_preview_reclassifies_a_corrected_attempt_in_place(call, record_id, linked_commitment):
    walk, attempt, free = (linked_commitment[key] for key in ("planned_id", "expected_activity_id", "activity_id"))
    activity, other = call("read", section="completed")["entries"]
    corrected = call("correct", id=attempt, version=activity["version"], fields={"type": "cycling"})
    assert corrected["incompatible"] == {walk: attempt}
    call("reflect", activity_id=attempt, date="2026-12-09", text="Enjoyed it")
    insert(record_id, "INSERT INTO sources VALUES ('i-1', ?, 'watch', NULL, ?, 1)", attempt, "f" * 64)
    references = {section: call("read", section=section)["entries"] for section in ("reflections", "sources")}

    pair = {"expected_activity_id": attempt, "activity_id": attempt}
    preview_request = {"operation": "replace", "planned_id": walk}
    preview = call("preview_plan_change", **preview_request, **pair)
    assert "error" not in preview, preview
    weeks = ("2026-W50", "2026-W51", "2026-W52")
    unrelated = version(call, "2026-W53")
    activity = call("read", section="completed")["entries"][0]
    assert preview["change"] == pair
    assert preview["current"]["activity_id"] == attempt
    assert preview["current_activity"] == preview["replacement_activity"] == activity
    assert preview["versions"] == version(call, *weeks)
    assert call("preview_plan_change", **preview_request, expected_activity_id=free, activity_id=free) == {
        "error": "conflict",
    }
    request = pair | {"planned_id": walk, "decision": "substitute", "record_id": preview["record_id"],
                      "preview_version": preview["preview_version"]}
    assert call("decide", **request, confirmed=False) == {"error": "unconfirmed"}
    assert call("read", section="completed")["entries"] == [activity, other]

    call("correct", id=attempt, version=activity["version"], fields={"minutes": 15})
    activity = call("read", section="completed")["entries"][0]
    assert {"id": attempt, "planned_id": walk, "basis": "attempt", "minutes": 15}.items() <= activity.items()
    before = version(call, *weeks)
    assert call("decide", **request, confirmed=True) == {"error": "conflict"}
    assert call("read", section="completed")["entries"] == [activity, other]
    assert version(call, *weeks) == before

    fresh = call("preview_plan_change", **preview_request, **pair)
    request["preview_version"] = fresh["preview_version"]
    saved = call("decide", **request, confirmed=True)
    assert saved == {"id": walk, "versions": version(call, *weeks)}
    assert all(saved["versions"][week] != before[week] for week in weeks)
    assert version(call, "2026-W53") == unrelated
    after, untouched = call("read", section="completed")["entries"]
    del activity["basis"]
    assert after == activity | {"substitution": True, "version": after["version"]}
    assert untouched == other
    assert call("outcomes", week="2026-W52")["by_id"] == {walk: "fulfilled"}
    assert call("outcomes", week="2026-W52")["links"] == {walk: attempt}
    for section, entries in references.items():
        assert call("read", section=section)["entries"] == entries
    assert call("preview_plan_change", **preview_request, **pair) == {"error": "conflict"}
    assert call("decide", **request, confirmed=True) == {"error": "conflict"}


@pytest.mark.parametrize("change", ["old_week", "new_week", "occupied", "current_link", "target_id"])
def test_stale_replacement_preserves_existing_link(call, linked_commitment, change):
    pair = linked_commitment
    walk, old, new = (pair[name] for name in ("planned_id", "expected_activity_id", "activity_id"))
    another = call("log", date="2026-12-30", type="walk", minutes=30)["id"]
    other, = add(call, "2026-W53")["ids"]
    preview = call("preview_plan_change", operation="replace", **pair)
    current = old
    if change in {"old_week", "new_week"}:
        day = "2026-12-10" if change == "old_week" else "2026-12-30"
        call("log", date=day, type="swim", minutes=20)
    elif change == "occupied":
        assert call("decide", planned_id=other, activity_id=new, decision="substitute", confirmed=True,
                    versions=version(call, "2026-W53"))["id"] == other
        assert call("preview_plan_change", operation="replace", **pair) == {"error": "conflict"}
    elif change == "current_link":
        weeks = preview["versions"]
        assert call("decide", planned_id=walk, activity_id=old, decision="unlink", confirmed=True,
                    versions=version(call, *weeks))["id"] == walk
        assert call("decide", planned_id=walk, activity_id=another, decision="link",
                    versions=version(call, *weeks))["id"] == walk
        current = another
    else:
        pair = pair | {"activity_id": another}
    before = version(call, *preview["versions"])
    result = call("decide", **pair, decision="substitute", confirmed=True, preview_version=preview["preview_version"])
    assert result == {"error": "conflict"}
    assert call("outcomes", week="2026-W52")["links"] == {walk: current}
    assert version(call, *before) == before


@pytest.mark.parametrize("change", ["incoming", "edited", "removed"])
def test_confirm_plan_checks_incoming_moves(call, record_id, change):
    walk, = add(call, "2026-W51")["ids"]
    if change != "incoming":
        move(call, walk, "2026-12-21", "2026-W51", "2026-W52")
    request = {"week": "2026-W52", "activities": [WALK], "confirmed": True}
    versions = version(call, "2026-W52")
    if change == "edited":
        call("revise", id=walk, changes={"schedule": "evening"},
             versions=version(call, "2026-W51") | versions, confirmed=True)
    elif change == "incoming":
        move(call, walk, "2026-12-21", "2026-W51", "2026-W52")
    else:
        entry, = call("read", section="planned")["entries"]
        call("remove", id=walk, version=entry["version"], confirmed=True)
    assert call("plan", **request, versions=versions) == {"error": "conflict"}
    assert call("week", week="2026-W52")["original"] == []
    saved = call("plan", **request, versions=version(call, "2026-W52"))
    expected = [] if change == "removed" else [walk]
    assert ids(call("week", week="2026-W52")["active"]) == expected + saved["ids"]


@pytest.mark.parametrize("incoming", [True, False])
def test_revise_rechecks_target_week_including_new_contributors(call, record_id, incoming):
    walk, = add(call, "2026-W51")["ids"]
    request = {"id": walk, "changes": {"date": "2026-12-21"}, "confirmed": True}
    before = version(call, "2026-W51", "2026-W52")
    if incoming:
        other, = add(call, "2026-W50")["ids"]
        move(call, other, "2026-12-21", "2026-W50", "2026-W52")
    else:
        add(call, "2026-W52", WALK | request["changes"])
    assert call("revise", **request, versions=before) == {"error": "conflict"}
    assert call("week", week="2026-W51")["changes"] == []
    assert call("revise", **request, versions=version(call, "2026-W51", "2026-W52"))["id"] == walk
    assert len(call("week", week="2026-W52")["active"]) == 2


def test_open_days(call, record_id):
    first, second = add(call, "2026-W51", WALK, WALK)["ids"]
    assert first != second
    move(call, first, "2026-12-16", "2026-W51")
    active = call("week", week="2026-W51")["active"]
    assert [(a["id"], a["date"]) for a in active] == [(first, "2026-12-16"), (second, None)]


def test_later_changes_keep_earlier_ones(call, record_id):
    walk, = add(call, "2026-W51")["ids"]
    call("revise", id=walk, changes={"schedule": "13:30"}, versions=version(call, "2026-W51"), confirmed=True)
    current = version(call, "2026-W51")
    for changes in ({"date": "2026-12-32"}, {"id": "p-1"}, {"fallback": {}}, {}, {"minutes": 0}):
        assert call("revise", id=walk, changes=changes, versions=current, confirmed=True)["error"] == "invalid_input"
        assert version(call, "2026-W51") == current
    call("revise", id=walk, changes={"minutes": 20}, versions=current, confirmed=True)
    view = call("week", week="2026-W51")
    active, = view["active"]
    assert (active["minutes"], active["schedule"]) == (20, "13:30")
    assert view["original"] == [WALK | {"id": walk}]
    assert view["changes"] == [{"id": walk, "schedule": "13:30"}, {"id": walk, "minutes": 20}]


def test_example(call, record_id):
    request = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    plan = call("plan", **request | {"versions": version(call, "2026-W51")})
    active = call("week", week="2026-W51")["active"]
    assert len(set(plan["ids"])) == 3
    assert ids(active) == plan["ids"]
    assert [a["date"] for a in active] == ["2026-12-14", "2026-12-16", "2026-12-18"]
    for activity in active:
        assert activity["fallback"] == {"condition": "rain", "type": "indoor walk", "minutes": 10}


@pytest.mark.parametrize("fields", [
    {"date": "2026-12-21"}, {"minutes": None}, {"minutes": True}, {"schedule": ""}, {"schedule": "25:00"},
    {"fallback": {"type": "walk", "minutes": 10}}, {"id": "p-1"}, {"changes": []},
])
def test_invalid_plan(call, record_id, fields):
    assert add(call, "2026-W51", WALK, WALK | fields)["error"] == "invalid_input"
    assert call("read")["planned"]["count"] == 0


@pytest.mark.parametrize("activities", [[], {}, None, ["walk"], [{"type": "walk"}]])
def test_plan_needs_complete_activities(call, record_id, activities):
    result = call("plan", week="2026-W51", activities=activities, versions=version(call, "2026-W51"), confirmed=True)
    assert result["error"] == "invalid_input"


def test_plan_rejects_scalar_version(call, record_id):
    result = call("plan", week="2026-W51", activities=[WALK], version="0" * 64, confirmed=True)
    assert result == {"error": "invalid_input", "field": "versions"}


@pytest.mark.parametrize("invalid", [
    {"2026-W51": "bad"}, {"2026-W51": None}, {"2026-W99": "0" * 64}, {"a private note": "0" * 64}, None,
])
def test_plan_rejects_malformed_versions(call, record_id, invalid):
    versions = invalid and version(call, "2026-W51") | invalid
    result = call("plan", week="2026-W51", activities=[WALK], versions=versions, confirmed=True)
    assert result == {"error": "invalid_input", "field": "versions"}
    assert call("read")["planned"]["count"] == 0


def test_every_supplied_version_is_checked(call, record_id):
    request = {"week": "2026-W51", "activities": [WALK], "confirmed": True}
    assert call("plan", **request, versions={}) == {"error": "invalid_input", "field": "versions"}
    result = call("plan", **request, versions=version(call, "2026-W50"))
    assert result == {"error": "invalid_input", "field": "versions"}
    versions = version(call, "2026-W50", "2026-W51")
    call("log", date="2026-12-07", type="walk", minutes=20)
    assert call("plan", **request, versions=versions) == {"error": "conflict"}


def test_revise_unknown_commitment(call, record_id):
    done = call("log", date="2026-12-14", type="walk", minutes=20)["id"]
    request = {"changes": {"minutes": 20}, "versions": version(call, "2026-W51"), "confirmed": True}
    for key in (UNKNOWN, done):
        assert call("revise", id=key, **request) == {"error": "not_found"}
    for key in (["p-1"], None):
        assert call("revise", id=key, **request) == {"error": "invalid_input", "field": "id"}


@pytest.mark.parametrize("week", ["2026-W54", "weeks/2026-W51.md", None])
def test_invalid_week(call, record_id, week):
    assert call("week", week=week) == {"error": "invalid_input", "field": "week"}
    request = {"activities": [WALK], "versions": version(call, "2026-W51"), "confirmed": True}
    assert call("plan", week=week, **request) == {"error": "invalid_input", "field": "week"}


def test_week_without_a_record(call, record):
    view = call("week", week="2026-W51")
    assert view == {"original": [], "added": [], "changes": [], "active": [], "outgoing": [],
                    "version": view["version"]}
    assert not record.exists()


def test_history(call, record_id):
    from history import PlanningHistory

    call("reflect", date="2026-11-01", text="Good.")
    call("review", week="2026-W49", answers={}, complete=False, version="new")
    call("review", week="2026-W50", answers={}, complete=True, version="new")
    walk, other = add(call, "2026-W51", WALK, WALK)["ids"]
    move(call, walk, "2027-01-05", "2026-W51", "2027-W01")
    late, early = (call("log", date=day, type="walk", minutes=None)["id"] for day in ("2026-12-30", "2026-12-28"))
    insert(record_id, "INSERT INTO links VALUES (?, ?, 'rain', NULL)", walk, late)
    insert(record_id, "INSERT INTO links VALUES (?, ?, NULL, ?)", other, early, "0" * 64)
    insert(record_id, "INSERT INTO declined VALUES ('d-1', ?, ?)", walk, early)
    with record_module.reading() as db:
        history = PlanningHistory(db)
    # As before, a review counts as a recorded week and a reflection doesn't.
    assert history.weeks == ("2026-W49", "2026-W50", "2026-W51", "2026-W53", "2027-W01")
    assert history.started_by("2026-W49") and not history.started_by("2026-W48")
    assert history.reviewed("2026-W50") and not history.reviewed("2026-W49")
    assert history.destination(walk) == "2027-W01"
    assert (history.current(walk)["date"], history.current(other)["date"]) == ("2027-01-05", None)
    activity = {"id": late, "date": "2026-12-30", "type": "walk", "minutes": None}
    assert history.link(walk) == {"activity": activity, "basis": "rain"}
    assert history.link(other)["approved"] == "0" * 64 and "basis" not in history.link(other)
    assert (history.linked_to(late), history.linked_to(early)) == (walk, other)
    assert (history.declined(walk), history.declined(other)) == ([early], [])
    assert ids(history.completed("2026-12-28", "2026-12-30")) == [early, late]
    assert ids(history.completed("2026-12-29", "2027-01-05")) == [late]


def test_history_rejects_an_unknown_commitment(record):
    from history import PlanningHistory

    with record_module.reading() as db:
        history = PlanningHistory(db)
    for lookup in (history.current, history.destination):
        with pytest.raises(ValueError):
            lookup(UNKNOWN)
    assert history.link(UNKNOWN) is None and history.linked_to(UNKNOWN) is None
    assert history.weeks == () and not history.started_by("2026-W51")


def test_plans_do_not_load_the_old_storage():
    code = "import cli, plans, sys; assert not {'storage', 'workspace'} & sys.modules.keys()"
    subprocess.run([sys.executable, "-B", "-c", code], cwd=SCRIPTS, check=True)


def test_malformed_confirmation_cannot_add_or_revise_plans(call, record_id):
    plan = add(call, "2026-W51")
    versions = plan["versions"]
    expected = {"error": "invalid_input", "field": "confirmed"}
    assert call("plan", week="2026-W51", activities=[WALK], versions=versions, confirmed=1) == expected
    assert call("revise", id=plan["ids"][0], changes={"minutes": 20}, versions=versions, confirmed=None) == expected
    assert version(call, "2026-W51") == versions
