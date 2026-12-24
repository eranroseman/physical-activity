import json
from pathlib import Path

import pytest


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/week/plan.json"
WALK = {"type": "walk", "intensity": "moderate", "minutes": 30, "date": None, "schedule": "after lunch"}


def test_confirm_current_version(record, call):
    path = "weeks/2026-W51.md"
    request = {"week": "2026-W51", "activities": [WALK], "versions": {path: "missing"}}
    assert call("plan", **request, confirmed=False) == {"error": "unconfirmed"}
    assert not (record / path).exists()
    log = call("log", date="2026-12-14", type="dance", minutes=10)
    before = (record / path).read_bytes()
    assert call("plan", **request, confirmed=True)["error"] == "conflict"
    assert (record / path).read_bytes() == before
    request["versions"][path] = log["version"]
    plan = call("plan", **request, confirmed=True)
    request["versions"][path] = plan["version"]
    original = (record / path).read_bytes()
    assert original.startswith(before)
    assert "error" in call("plan", **request, confirmed=True)
    change = {"id": plan["ids"][0], "changes": {"schedule": "evening"}, "versions": {path: plan["version"]}}
    for refusal in (False, "yes", 1):
        assert "error" in call("revise", **change, confirmed=refusal)
    assert (record / path).read_bytes() == original
    edited = original.replace(b"after lunch", b"after breakfast")
    (record / path).write_bytes(edited)
    assert call("revise", **change, confirmed=True)["error"] == "conflict"
    assert (record / path).read_bytes() == edited


def test_iso_year_move(root, record, call):
    path = "weeks/2026-W53.md"
    plan = call("plan", week="2026-W53", activities=[WALK | {"date": "2027-01-03"}],
                versions={"weeks/2026-W53.md": "missing"}, confirmed=True)
    walk_id, = plan["ids"]
    first = call("revise", id=walk_id, changes={"date": "2027-01-04"},
                 versions={path: plan["version"], "weeks/2027-W01.md": "missing"}, confirmed=True)
    assert call("week", week="2026-W53")["outgoing"][0]["id"] == walk_id
    assert [a["id"] for a in call("week", week="2027-W01")["active"]] == [walk_id]
    assert not (root / "coaching/weeks/2027-W01.md").exists()
    incoming = call("week", week="2027-W01")
    assert incoming["active"][0]["path"] == path
    assert incoming["versions"] == {path: first["version"], "weeks/2027-W01.md": "missing"}
    second = call("revise", id=walk_id, changes={"date": "2027-01-11", "schedule": "morning"},
                  versions=incoming["versions"] | {"weeks/2027-W02.md": "missing"}, confirmed=True)
    source = call("week", week="2026-W53")
    assert source["original"][0]["date"] == "2027-01-03"
    assert [c["date"] for c in source["changes"]] == ["2027-01-04", "2027-01-11"]
    assert source["active"] == call("week", week="2027-W01")["active"] == []
    final = call("week", week="2027-W02")
    assert source["outgoing"] == final["active"]
    assert final["active"] == [WALK | {"id": walk_id, "path": path, "date": "2027-01-11", "schedule": "morning"}]
    assert final["versions"][path] == second["version"]
    assert list((record / "weeks").iterdir()) == [record / path]


def test_open_day_after_move_stays_in_destination(record, call):
    first = call("plan", week="2026-W51", activities=[WALK],
                 versions={"weeks/2026-W51.md": "missing"}, confirmed=True)
    walk, = first["ids"]
    call("revise", id=walk, changes={"date": "2026-12-21"},
         versions={"weeks/2026-W51.md": first["version"], "weeks/2026-W52.md": "missing"}, confirmed=True)
    call("revise", id=walk, changes={"date": None},
         versions=call("week", week="2026-W52")["versions"], confirmed=True)
    assert call("week", week="2026-W51")["active"] == []
    active, = call("week", week="2026-W52")["active"]
    assert (active["id"], active["date"]) == (walk, None)


@pytest.mark.parametrize("change", ["incoming", "edited", "removed"])
def test_confirm_plan_checks_incoming_moves(record, call, change):
    plan = call("plan", week="2026-W51", activities=[WALK],
                versions={"weeks/2026-W51.md": "missing"}, confirmed=True)
    original = record / "weeks/2026-W51.md"
    move = '- change: {"date":"2026-12-21"}\n'
    before = original.read_text()
    if change != "incoming":
        original.write_text(before + move)
    request = {"week": "2026-W52", "activities": [WALK], "confirmed": True}
    versions = call("week", week=request["week"])["versions"]
    if change == "edited":
        original.write_text(original.read_text().replace("after lunch", "evening"))
    else:
        original.write_text(before + move if change == "incoming" else before)
    edited = original.read_bytes()
    assert call("plan", **request, versions=versions)["error"] == "conflict"
    assert not (record / "weeks/2026-W52.md").exists()
    fresh = call("week", week=request["week"])["versions"]
    saved = call("plan", **request, versions=fresh)
    expected = [] if change == "removed" else plan["ids"]
    assert [a["id"] for a in call("week", week=request["week"])["active"]] == expected + saved["ids"]
    assert original.read_bytes() == edited


def test_invalid_contributor_does_not_echo_input(record, call):
    versions = {"weeks/2026-W51.md": "missing", "a private note": "unknown"}
    result = call("plan", week="2026-W51", activities=[WALK], versions=versions, confirmed=True)
    assert result == {"error": "invalid_input"}


@pytest.mark.parametrize("incoming", [True, False])
def test_revise_rechecks_target_week_including_new_contributors(record, call, incoming):
    plan = call("plan", week="2026-W51", activities=[WALK],
                versions={"weeks/2026-W51.md": "missing"}, confirmed=True)
    move = {"id": plan["ids"][0], "changes": {"date": "2026-12-21"}, "confirmed": True}
    source = call("week", week="2026-W51")["versions"]
    before = source | call("week", week="2026-W52")["versions"]
    if incoming:
        other = call("plan", week="2026-W50", activities=[WALK],
                     versions={"weeks/2026-W50.md": "missing"}, confirmed=True)
        call("revise", id=other["ids"][0], changes=move["changes"],
             versions={"weeks/2026-W50.md": other["version"], "weeks/2026-W52.md": "missing"}, confirmed=True)
    else:
        call("plan", week="2026-W52", activities=[WALK | move["changes"]],
             versions={"weeks/2026-W52.md": "missing"}, confirmed=True)
    assert call("revise", **move, versions=source)["error"] == "conflict"
    assert call("revise", **move, versions=before)["error"] == "conflict"
    assert call("week", week="2026-W51")["changes"] == []
    fresh = source | call("week", week="2026-W52")["versions"]
    assert call("revise", **move, versions=fresh)["id"] == move["id"]
    assert len(call("week", week="2026-W52")["active"]) == 2


def test_incoming_move_during_first_plan_save(root, record, record_id, call, monkeypatch):
    import plans
    import record as storage

    call("plan", week="2026-W51", activities=[WALK], versions={"weeks/2026-W51.md": "missing"}, confirmed=True)
    original = record / "weeks/2026-W51.md"
    open_temporary = storage.NamedTemporaryFile

    def move_during_save(**kwargs):
        original.write_text(original.read_text() + '- change: {"date":"2026-12-21"}\n')
        return open_temporary(**kwargs)

    monkeypatch.setattr(storage, "NamedTemporaryFile", move_during_save)
    with pytest.raises(storage.RecordError) as exc:
        plans.plan(root, record_id=record_id, week="2026-W52", activities=[WALK],
                   versions={"weeks/2026-W52.md": "missing"}, confirmed=True)
    assert exc.value.response["error"] == "conflict"
    assert exc.value.response["path"] == "weeks/2026-W51.md"
    assert list(original.parent.iterdir()) == [original]


def test_open_days(record, call):
    plan = call("plan", week="2026-W51", activities=[WALK, WALK],
                versions={"weeks/2026-W51.md": "missing"}, confirmed=True)
    first, second = plan["ids"]
    assert first != second
    call("revise", id=first, changes={"date": "2026-12-16"},
         versions={"weeks/2026-W51.md": plan["version"]}, confirmed=True)
    active = call("week", week="2026-W51")["active"]
    assert [(a["id"], a["date"]) for a in active] == [(first, "2026-12-16"), (second, None)]


def test_append_changes_without_rewriting_prior_edits(record, call):
    plan = call("plan", week="2026-W51", activities=[WALK],
                versions={"weeks/2026-W51.md": "missing"}, confirmed=True)
    walk, = plan["ids"]
    call("revise", id=walk, changes={"schedule": "13:30"},
         versions={"weeks/2026-W51.md": plan["version"]}, confirmed=True)
    path = "weeks/2026-W51.md"
    edited = (record / path).read_bytes().replace(b'"schedule": ', b'"schedule" :    ')
    note = "\n### Cafe\nCafé at noon!\n".encode()
    (record / path).write_bytes(edited + note)
    current = call("week", week="2026-W51")
    for changes in ({"date": "2026-12-32"}, {"id": "p-1"}, {"fallback": {}}, {}, {"minutes": 0}):
        result = call("revise", id=walk, changes=changes, versions=current["versions"], confirmed=True)
        assert result["error"] == "invalid_input"
    assert (record / path).read_bytes() == edited + note
    call("revise", id=walk, changes={"minutes": 20}, versions=current["versions"], confirmed=True)
    assert (record / path).read_bytes() == edited + b'- change: {"minutes": 20}\n' + note
    active, = call("week", week="2026-W51")["active"]
    assert (active["minutes"], active["schedule"]) == (20, "13:30")


def test_duplicate_planned_id(record, call):
    plan = call("plan", week="2026-W51", activities=[WALK],
                versions={"weeks/2026-W51.md": "missing"}, confirmed=True)
    original = (record / "weeks/2026-W51.md").read_bytes()
    duplicate = "weeks/2026-W52.md"
    (record / duplicate).write_bytes(original)
    expected = {"error": "invalid_record", "path": duplicate, "line": 1}
    assert call("week", week="2026-W51") == expected
    assert call("revise", id=plan["ids"][0], changes={"date": "2026-12-16"},
                versions={"weeks/2026-W51.md": plan["version"]}, confirmed=True) == expected
    assert (record / "weeks/2026-W51.md").read_bytes() == (record / duplicate).read_bytes() == original


def test_example(record, call):
    request = json.loads(EXAMPLE.read_text())
    plan = call("plan", **request)
    active = call("week", week="2026-W51")["active"]
    assert len(set(plan["ids"])) == 3
    assert [a["id"] for a in active] == plan["ids"]
    assert [a["date"] for a in active] == ["2026-12-14", "2026-12-16", "2026-12-18"]
    for activity in active:
        assert activity["fallback"] == {"condition": "rain", "type": "indoor walk", "minutes": 10}


@pytest.mark.parametrize("fields", [
    {"date": "2026-12-21"}, {"minutes": None}, {"minutes": True}, {"schedule": ""}, {"schedule": "25:00"},
    {"fallback": {"type": "walk", "minutes": 10}}, {"id": "p-1"}, {"changes": []},
])
def test_invalid_plan(record, call, fields):
    result = call("plan", week="2026-W51", activities=[WALK, WALK | fields],
                  versions={"weeks/2026-W51.md": "missing"}, confirmed=True)
    assert result == {"error": "invalid_input"}
    assert not list((record / "weeks").iterdir())


def test_plan_rejects_scalar_version(record, call):
    result = call("plan", week="2026-W51", activities=[WALK], version="missing", confirmed=True)
    assert result == {"error": "invalid_input"}
    assert not list((record / "weeks").iterdir())


@pytest.mark.parametrize("invalid", [
    {"weeks/2026-W51.md": "bad"},
    {"weeks/2026-W51.md": "missing", "weeks/2026-W99.md": "missing"},
    {"weeks/2026-W51.md": None},
    {},
])
def test_plan_rejects_malformed_versions(record, call, invalid):
    result = call("plan", week="2026-W51", activities=[WALK], versions=invalid, confirmed=True)
    assert result == {"error": "invalid_input"}
    assert not list((record / "weeks").iterdir())


def test_history_rejects_an_unknown_commitment(record, root):
    import record as storage
    from history import PlanningHistory

    history = PlanningHistory(storage.weeks(root))
    for lookup in (history.current, history.destination):
        with pytest.raises(ValueError):
            lookup("p-00000000-0000-0000-0000-000000000000")
