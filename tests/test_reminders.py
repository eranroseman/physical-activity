import pytest


WEDNESDAY = "2026-12-16T18:00:00-06:00"
SUNDAY = "2026-12-20T18:00:00-06:00"
MONDAY = "2026-12-21T18:00:00-06:00"
TUESDAY = "2026-12-22T09:00:00-06:00"
WALK = {"date": "2026-12-16", "type": "walk", "intensity": "moderate", "minutes": 30, "schedule": "18:00"}


@pytest.mark.parametrize("change", ["complete", "move", "disable", "unchanged"])
def test_delivery_recheck(record, call, change):
    settings = call("update", section="preferences", version="missing",
                    fields={"daily_reminders": True, "check_in_day": 3})
    plan = call("plan", week="2026-W51", activities=[WALK], confirmed=True, version="missing")
    walk, = plan["ids"]
    queued = {"planned_id": walk, "scheduled_for": WEDNESDAY}
    assert call("due", now="2026-12-16T17:59:00-06:00", **queued)["invitations"] == []
    if change == "complete":
        call("log", date=WALK["date"], type="walk", minutes=30, planned_id=walk)
    elif change == "move":
        call("revise", id=walk, changes={"date": "2026-12-17"}, version=plan["version"], confirmed=True)
    elif change == "disable":
        call("update", section="preferences", fields={"daily_reminders": False}, version=settings["version"])
    due = call("due", now=WEDNESDAY, **queued)
    items = {item["kind"]: item for item in due["invitations"]}
    assert items["review"]["week"] == "2026-W51"
    if change == "unchanged":
        assert items["daily"]["planned_id"] == walk
    else:
        assert list(items) == ["review"]
    ids = [item["id"] for item in due["invitations"]]
    assert "version" in call("acknowledge", ids=ids, version=due["version"])
    assert call("due", now=WEDNESDAY, **queued)["invitations"] == []


@pytest.mark.parametrize("manual", [False, True])
def test_incompatible_attempt_keeps_reminder_due_and_preserves_activity(record, call, manual):
    call("update", section="preferences", version="missing", fields={"daily_reminders": True})
    walk, = call("plan", week="2026-W51", activities=[WALK], confirmed=True, version="missing")["ids"]
    done = call("log", date=WALK["date"], type="walk", minutes=None, planned_id=walk)
    pair = {walk: done["id"]}
    assert call("outcomes", week="2026-W51")["links"] == pair
    assert call("due", now=WEDNESDAY)["invitations"] == []
    if manual:
        path = record / done["path"]
        path.write_text(path.read_text().replace("- type: walk\n- minutes: unknown",
                                                 "- type: cycling\n- minutes: unknown"))
    else:
        result = call("correct", id=done["id"], version=done["version"], fields={"type": "cycling"})
        assert result["incompatible"] == pair
    outcome = call("outcomes", week="2026-W51")
    assert outcome["links"] == {} and outcome["incompatible"] == pair
    assert outcome["by_id"] == {walk: "unknown"}
    daily, = call("due", now=WEDNESDAY)["invitations"]
    assert daily["planned_id"] == walk
    entry = call("read", path=done["path"])["entries"][-1]
    assert (entry["id"], entry["type"], entry["planned_id"]) == (done["id"], "cycling", walk)


def test_sunday_review(record, call):
    assert call("due", now="2026-12-20T17:59:00-06:00")["invitations"] == []
    assert len(call("due", now="2026-12-20T18:00:00-06:00")["invitations"]) == 1
    assert not (record / "preferences.md").exists()
    sunday = WALK | {"date": "2026-12-20"}
    plan = call("plan", week="2026-W51", activities=[sunday], confirmed=True, version="missing")
    assert [i["kind"] for i in call("due", now=SUNDAY)["invitations"]] == ["review"]
    call("update", section="preferences", fields={"daily_reminders": True}, version="missing")
    due = call("due", now=SUNDAY)
    ids = {i["kind"]: i["id"] for i in due["invitations"]}
    assert ids["daily"] != ids["review"]
    saved = call("acknowledge", ids=[ids["review"]], version=due["version"], until=TUESDAY)
    daily, = call("due", now=SUNDAY)["invitations"]
    assert daily["id"] == ids["daily"]
    assert "version" in call("acknowledge", ids=[daily["id"]], version=saved["version"])
    assert call("due", now=MONDAY)["invitations"] == []
    resumed, = call("due", now=TUESDAY)["invitations"]
    assert resumed["id"] == ids["review"]
    assert call("week", week="2026-W51")["versions"]["weeks/2026-W51.md"] == plan["version"]

    partial = call("review", week="2026-W51", answers={"helped": "Company"}, complete=False,
                   version=plan["version"])
    logged = call("log", date="2026-12-20", type="walk", minutes=30, planned_id=plan["ids"][0])
    week = call("read", path=partial["path"])
    assert week["entries"][1]["answers"] == {"helped": "Company"}
    changes = {"week": "2026-W51", "answers": {"barrier": "Rain"}, "complete": True}
    assert call("review", **changes, version=partial["version"])["error"] == "conflict"
    done = call("review", **changes, version=week["version"])
    planned, review, activity = call("read", path=done["path"])["entries"]
    assert review["answers"] == {"helped": "Company", "barrier": "Rain"}
    assert review["complete"] is True
    assert activity["id"] == logged["id"]
    assert planned["id"] == plan["ids"][0]
    assert call("due", now=TUESDAY)["invitations"] == []
    assert call("week", week="2026-W52")["active"] == []


@pytest.mark.parametrize("queued", [False, True])
def test_quick_log_then_combined_invitation_after_gap(record, call, queued):
    call("log", date="2026-12-01", type="walk", minutes=10)
    call("update", section="preferences", version="missing",
         fields={"daily_reminders": True, "reminder_time": "18:00"})
    walk = WALK | {"date": "2026-12-21", "schedule": "evening"}
    ride = walk | {"type": "cycling", "schedule": "17:30" if queued else "evening"}
    plan = call("plan", week="2026-W52", activities=[walk, ride], confirmed=True, version="missing")
    walking, cycling = plan["ids"]
    call("log", date=walk["date"], type="walk", minutes=30, planned_id=walking)
    check = {"planned_id": walking, "scheduled_for": MONDAY} if queued else {}
    due = call("due", now=MONDAY, **check)
    assert len(due["invitations"]) == 2
    items = {i["kind"]: i for i in due["invitations"]}
    assert items["review"]["week"] == "2026-W51"
    assert items["daily"]["planned_id"] == cycling
    call("acknowledge", ids=[items["daily"]["id"]], version=due["version"], until=TUESDAY)
    assert call("due", now=MONDAY)["invitations"] == [items["review"]]
    call("review", week="2026-W51", answers={}, complete=True, version="missing")
    assert call("due", now=TUESDAY)["invitations"] == [items["daily"]]
    call("log", date=walk["date"], type="cycling", minutes=30, planned_id=cycling)
    assert call("due", now=TUESDAY)["invitations"] == []


def test_same_day_change_and_stale_acknowledgement(record, call):
    call("update", section="preferences", fields={"daily_reminders": True}, version="missing")
    plan = call("plan", week="2026-W51", activities=[WALK], confirmed=True, version="missing")
    walk, = plan["ids"]
    due = call("due", now=WEDNESDAY)
    daily, = due["invitations"]
    call("revise", id=walk, changes={"schedule": "19:00"}, version=plan["version"], confirmed=True)
    later = "2026-12-16T19:00:00-06:00"
    assert call("due", now=later, planned_id=walk, scheduled_for=WEDNESDAY)["invitations"] == []
    assert "error" in call("acknowledge", ids=[daily["id"]], version=due["version"])
    assert len(call("due", now=later)["invitations"]) == 1


def test_postpone_delivered_invitation(record, call):
    due = call("due", now=SUNDAY)
    ids = [item["id"] for item in due["invitations"]]
    sent = call("acknowledge", ids=ids, version=due["version"])
    assert call("due", now=SUNDAY)["invitations"] == []
    assert "version" in call("acknowledge", ids=ids, version=sent["version"], until=TUESDAY)
    assert call("due", now=MONDAY)["invitations"] == []
    assert call("due", now=TUESDAY)["invitations"] == due["invitations"]


def test_postpone_past_next_check_in(record, call):
    call("log", date="2026-12-20", type="walk", minutes=30)
    first = call("due", now=SUNDAY)
    older, = first["invitations"]
    until = "2026-12-29T09:00:00-06:00"
    call("acknowledge", ids=[older["id"]], version=first["version"], until=until)
    current, = call("due", now="2026-12-27T18:00:00-06:00")["invitations"]
    assert current["week"] == "2026-W52"
    assert call("due", now="2026-12-29T08:59:00-06:00")["invitations"] == [current]
    combined = call("due", now=until)
    assert combined["invitations"] == [older, current]
    sent = call("acknowledge", ids=[older["id"]], version=combined["version"])
    assert call("due", now=until)["invitations"] == [current]
    later = "2026-12-30T09:00:00-06:00"
    call("acknowledge", ids=[older["id"]], version=sent["version"], until=later)
    assert call("due", now=later)["invitations"] == [older, current]
    call("review", week=older["week"], answers={}, complete=True,
         version=call("read", path="weeks/2026-W51.md")["version"])
    assert call("due", now=later)["invitations"] == [current]


def test_invalid_requests(record, call):
    assert "error" in call("due", now="2026-12-20T18:00")
    due = call("due", now=SUNDAY)
    review, = due["invitations"]
    for fields in ({"ids": []}, {"ids": ["other"]}, {"until": "2026-12-22T09:00"}, {"until": SUNDAY}):
        request = {"ids": [review["id"]], "version": due["version"]} | fields
        assert "error" in call("acknowledge", **request)
    assert "error" in call("update", section="preferences", fields={"invitations": {}}, version="missing")
    for fields in ({"answers": []}, {"complete": 1}, {"week": "../preferences"}):
        request = {"week": "2026-W51", "answers": {}, "complete": True, "version": "missing"} | fields
        assert "error" in call("review", **request)
    assert not list(record.rglob("*.md"))
