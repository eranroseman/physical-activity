from concurrent.futures import ThreadPoolExecutor

import pytest


WEDNESDAY = "2026-12-16T18:00:00-06:00"
SUNDAY = "2026-12-20T18:00:00-06:00"
MONDAY = "2026-12-21T18:00:00-06:00"
TUESDAY = "2026-12-22T09:00:00-06:00"
WALK = {"date": "2026-12-16", "type": "walk", "intensity": "moderate", "minutes": 30, "schedule": "18:00"}


def versions(call, *weeks):
    return {week: call("week", week=week)["version"] for week in weeks}


def preferences(call):
    return call("read", section="preferences")["version"]


def test_single_digit_hour_takes_precedence_over_default(record_id, call):
    call("update", section="preferences", fields={"daily_reminders": True, "reminder_time": "17:00"},
         version=preferences(call))
    plan = call("plan", week="2026-W51", activities=[WALK | {"schedule": "9:00"}],
                confirmed=True, versions=versions(call, "2026-W51"))
    assert call("due", now="2026-12-16T08:59:59-06:00")["invitations"] == []
    due = call("due", now="2026-12-16T09:00:00-06:00")
    assert [item["planned_id"] for item in due["invitations"]] == plan["ids"]


def test_single_digit_hour_in_reminder_preferences(record_id, call):
    settings = {"daily_reminders": True, "check_in_day": 3, "check_in_time": "8:15", "reminder_time": "8:15"}
    call("update", section="preferences", fields=settings, version=preferences(call))
    call("plan", week="2026-W51", activities=[WALK | {"schedule": "after breakfast"}],
         confirmed=True, versions=versions(call, "2026-W51"))
    assert call("due", now="2026-12-16T08:14:59-06:00")["invitations"] == []
    due = call("due", now="2026-12-16T08:15:00-06:00")
    assert [item["kind"] for item in due["invitations"]] == ["review", "daily"]


def test_bad_clock_is_not_a_prose_schedule(record_id, call):
    result = call("plan", week="2026-W51", activities=[WALK | {"schedule": "9:60"}],
                  confirmed=True, versions=versions(call, "2026-W51"))
    assert result == {"error": "invalid_input", "field": "schedule"}
    assert call("read", section="planned")["entries"] == []


def test_opt_out_cancels_postponed_daily_reminders_but_keeps_reviews(record_id, call):
    call("update", section="preferences", fields={"daily_reminders": True, "check_in_day": 3},
         version=preferences(call))
    call("plan", week="2026-W51", activities=[WALK], confirmed=True, versions=versions(call, "2026-W51"))
    due = call("due", now=WEDNESDAY)
    review, daily = due["invitations"]
    call("acknowledge", ids=[review["id"], daily["id"]], version=due["version"], until=TUESDAY)
    settings = call("read", section="preferences")
    off = call("update", section="preferences", fields={"daily_reminders": False}, version=settings["version"])
    assert call("due", now=TUESDAY)["invitations"] == [review]
    call("update", section="preferences", fields={"daily_reminders": True}, version=off["version"])
    later = call("due", now="2027-08-16T18:00:00-05:00")
    assert review in later["invitations"]
    assert all(item["kind"] == "review" for item in later["invitations"])


@pytest.mark.parametrize("source", ["corrected", "incoming"])
def test_missed_review_uses_the_effective_week(record_id, call, source):
    if source == "corrected":
        monday = call("log", date="2026-12-21", type="walk", minutes=30)
        assert call("due", now=MONDAY)["invitations"] == []
        call("correct", id=monday["id"], fields={"date": "2026-12-20"}, version=monday["version"])
    else:
        plan = call("plan", week="2026-W52", activities=[WALK | {"date": "2026-12-21"}],
                    confirmed=True, versions=versions(call, "2026-W52"))
        assert call("due", now=MONDAY)["invitations"] == []
        call("revise", id=plan["ids"][0], changes={"date": "2026-12-20"},
             versions=versions(call, "2026-W52", "2026-W51"), confirmed=True)
    assert call("due", now=MONDAY)["invitations"] == [
        {"kind": "review", "week": "2026-W51", "id": "review/2026-W51"}
    ]


def test_missed_review_after_an_incoming_move_and_reversal(record_id, call):
    origin, earlier = "2026-W52", "2026-W50"
    planned, = call("plan", week=origin, activities=[WALK | {"date": "2026-12-23"}],
                    versions=versions(call, origin), confirmed=True)["ids"]
    for day, due in [("2026-12-09", ["review/2026-W51"]), ("2026-12-23", [])]:
        assert "versions" in call("revise", id=planned, changes={"date": day},
                                 versions=versions(call, origin, earlier), confirmed=True)
        assert [i["id"] for i in call("due", now=MONDAY)["invitations"]] == due


def test_reservations_cannot_be_set_by_preference_updates(record_id, call):
    result = call("update", section="preferences", fields={"reservations": {"review/2026-W51": TUESDAY}},
                  version=preferences(call))
    assert result == {"error": "invalid_input", "unknown_field": True}
    assert call("read", section="preferences")["fields"] == {}


def test_competing_scheduled_checks_reserve_one_combined_invitation(record_id, call):
    call("update", section="preferences", fields={"daily_reminders": True, "check_in_day": 3},
         version=preferences(call))
    walk, = call("plan", week="2026-W51", activities=[WALK], confirmed=True,
                 versions=versions(call, "2026-W51"))["ids"]
    queued = {"planned_id": walk, "scheduled_for": WEDNESDAY}
    preview = call("due", now=WEDNESDAY)
    assert call("due", now=WEDNESDAY, **queued) == preview
    assert set(preview) == {"invitations", "version"}
    assert [item["kind"] for item in preview["invitations"]] == ["review", "daily"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(call, "reserve", now=WEDNESDAY, **fields) for fields in ({}, queued)]
    results = [job.result() for job in jobs]
    assert all("invitations" in result for result in results)
    assert [result["invitations"] for result in results if result["invitations"]] == [preview["invitations"]]
    blocked = call("due", now=WEDNESDAY)
    assert blocked["invitations"] == []
    delivery, = [result for result in results if result["invitations"]]
    assert delivery["reserved_until"] == "2026-12-16T18:10:00-06:00"
    empty, = [result for result in results if not result["invitations"]]
    assert empty == blocked
    ids = [item["id"] for item in delivery["invitations"]]
    call("log", date=WALK["date"], type="walk", minutes=30, planned_id=walk)
    assert "version" in call("acknowledge", ids=ids, version=delivery["version"])
    assert call("due", now="2026-12-16T19:00:00-06:00")["invitations"] == []


def test_abandoned_delivery_can_retry_then_be_postponed(record_id, call):
    empty = call("reserve", now=WEDNESDAY)
    assert empty["invitations"] == [] and set(empty) == {"invitations", "version"}
    assert call("read", section="preferences")["fields"] == {}
    first = call("reserve", now=SUNDAY)
    review, = first["invitations"]
    assert first["reserved_until"] == "2026-12-20T18:10:00-06:00"
    assert call("reserve", now="2026-12-20T18:09:59-06:00")["invitations"] == []
    retry = call("reserve", now=first["reserved_until"])
    assert retry["invitations"] == [review]
    assert retry["reserved_until"] == "2026-12-20T18:20:00-06:00"
    ids = [review["id"]]
    assert call("acknowledge", ids=ids, version=first["version"])["error"] == "conflict"
    sent = call("acknowledge", ids=ids, version=retry["version"])
    assert "version" in call("acknowledge", ids=ids, version=sent["version"], until=TUESDAY)
    assert call("due", now=MONDAY)["invitations"] == []
    assert call("reserve", now=TUESDAY)["invitations"] == [review]


def test_earlier_delivery_can_be_acknowledged_while_next_one_is_reserved(record_id, call):
    call("update", section="preferences", fields={"daily_reminders": True, "check_in_day": 3},
         version=preferences(call))
    call("plan", week="2026-W51", activities=[WALK | {"schedule": "18:05"}], confirmed=True,
         versions=versions(call, "2026-W51"))
    first = call("reserve", now=WEDNESDAY)
    second = call("reserve", now="2026-12-16T18:05:00-06:00")
    review, = first["invitations"]
    daily, = second["invitations"]
    assert "error" in call("acknowledge", ids=[daily["id"]], version=first["version"])
    assert "version" in call("acknowledge", ids=[review["id"]], version=first["version"])
    assert "version" in call("acknowledge", ids=[daily["id"]], version=second["version"], until=TUESDAY)
    assert call("due", now="2026-12-16T19:00:00-06:00")["invitations"] == []
    assert call("due", now=TUESDAY)["invitations"] == [daily]


def test_opt_out_keeps_review_reservation_only(record_id, call):
    call("update", section="preferences", fields={"daily_reminders": True, "check_in_day": 3},
         version=preferences(call))
    call("plan", week="2026-W51", activities=[WALK], confirmed=True, versions=versions(call, "2026-W51"))
    reserved = call("reserve", now=WEDNESDAY)
    assert "invitations" in reserved
    review, daily = reserved["invitations"]
    settings = call("read", section="preferences")
    off = call("update", section="preferences", fields={"daily_reminders": False}, version=settings["version"])
    call("update", section="preferences", fields={"daily_reminders": True}, version=off["version"])
    assert call("due", now=WEDNESDAY)["invitations"] == [daily]
    assert call("due", now="2026-12-16T18:10:00-06:00")["invitations"] == [review, daily]


@pytest.mark.parametrize("change", ["complete", "move", "disable", "unchanged"])
def test_delivery_recheck(record_id, call, change):
    settings = call("update", section="preferences", version=preferences(call),
                    fields={"daily_reminders": True, "check_in_day": 3})
    plan = call("plan", week="2026-W51", activities=[WALK], confirmed=True,
                versions=versions(call, "2026-W51"))
    walk, = plan["ids"]
    queued = {"planned_id": walk, "scheduled_for": WEDNESDAY}
    assert call("due", now="2026-12-16T17:59:00-06:00", **queued)["invitations"] == []
    if change == "complete":
        call("log", date=WALK["date"], type="walk", minutes=30, planned_id=walk)
    elif change == "move":
        call("revise", id=walk, changes={"date": "2026-12-17"},
             versions=plan["versions"], confirmed=True)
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


def test_incompatible_attempt_keeps_reminder_due_and_preserves_activity(record_id, call):
    call("update", section="preferences", version=preferences(call), fields={"daily_reminders": True})
    walk, = call("plan", week="2026-W51", activities=[WALK], confirmed=True,
                 versions=versions(call, "2026-W51"))["ids"]
    done = call("log", date=WALK["date"], type="walk", minutes=None, planned_id=walk)
    pair = {walk: done["id"]}
    assert call("outcomes", week="2026-W51")["links"] == pair
    assert call("due", now=WEDNESDAY)["invitations"] == []
    result = call("correct", id=done["id"], version=done["version"], fields={"type": "cycling"})
    assert result["incompatible"] == pair
    outcome = call("outcomes", week="2026-W51")
    assert outcome["links"] == {} and outcome["incompatible"] == pair
    assert outcome["by_id"] == {walk: "unknown"}
    daily, = call("due", now=WEDNESDAY)["invitations"]
    assert daily["planned_id"] == walk
    entry = call("read", section="completed")["entries"][-1]
    assert (entry["id"], entry["type"], entry["planned_id"]) == (done["id"], "cycling", walk)


@pytest.mark.parametrize("report", ["partial", "untimed", "substitute", "skip"])
def test_settled_outcome_suppresses_daily_follow_up_until_it_changes(record_id, call, report):
    call("update", section="preferences", version=preferences(call), fields={"daily_reminders": True})
    plan = call("plan", week="2026-W51", activities=[WALK], confirmed=True, versions=versions(call, "2026-W51"))
    walk, = plan["ids"]
    if report == "skip":
        call("decide", planned_id=walk, decision="skip", versions=plan["versions"])
    elif report == "substitute":
        done = call("log", date=WALK["date"], type="dance", minutes=25)
        daily, = call("due", now=WEDNESDAY)["invitations"]
        assert daily["planned_id"] == walk
        call("decide", planned_id=walk, activity_id=done["id"], decision="substitute",
             versions=versions(call, "2026-W51"), confirmed=True)
    else:
        done = call("log", date=WALK["date"], type="walk", planned_id=walk,
                    minutes=10 if report == "partial" else None)
    assert call("due", now=WEDNESDAY)["invitations"] == []
    if report == "skip":
        call("decide", planned_id=walk, decision="unskip", versions=versions(call, "2026-W51"), confirmed=True)
    else:
        activity, = call("read", section="completed")["entries"]
        call("correct", id=done["id"], version=activity["version"], fields={"type": "cycling"})
    daily, = call("due", now=WEDNESDAY)["invitations"]
    assert daily["planned_id"] == walk


def test_sunday_review(record_id, call):
    assert call("due", now="2026-12-20T17:59:00-06:00")["invitations"] == []
    assert len(call("due", now="2026-12-20T18:00:00-06:00")["invitations"]) == 1
    assert call("read", section="preferences")["fields"] == {}
    sunday = WALK | {"date": "2026-12-20"}
    plan = call("plan", week="2026-W51", activities=[sunday], confirmed=True,
                versions=versions(call, "2026-W51"))
    assert [i["kind"] for i in call("due", now=SUNDAY)["invitations"]] == ["review"]
    call("update", section="preferences", fields={"daily_reminders": True}, version=preferences(call))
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
    assert versions(call, "2026-W51") == plan["versions"]

    partial = call("review", week="2026-W51", answers={"helped": "Company"}, complete=False, version="new")
    logged = call("log", date="2026-12-20", type="walk", minutes=30, planned_id=plan["ids"][0])
    saved, = call("read", section="reviews")["entries"]
    assert saved["answers"] == {"helped": "Company"}
    assert saved["version"] == partial["version"]
    changes = {"week": "2026-W51", "answers": {"barrier": "Rain"}, "complete": True}
    assert call("review", **changes, version="new")["error"] == "conflict"
    call("review", **changes, version=partial["version"])
    review, = call("read", section="reviews")["entries"]
    activity, = call("read", section="completed")["entries"]
    planned, = call("read", section="planned")["entries"]
    assert review["answers"] == {"helped": "Company", "barrier": "Rain"}
    assert review["complete"] is True
    assert activity["id"] == logged["id"]
    assert planned["id"] == plan["ids"][0]
    assert call("due", now=TUESDAY)["invitations"] == []
    assert call("week", week="2026-W52")["active"] == []


@pytest.mark.parametrize("queued", [False, True])
def test_quick_log_then_combined_invitation_after_gap(record_id, call, queued):
    call("log", date="2026-12-01", type="walk", minutes=10)
    call("update", section="preferences", version=preferences(call),
         fields={"daily_reminders": True, "reminder_time": "18:00"})
    walk = WALK | {"date": "2026-12-21", "schedule": "evening"}
    ride = walk | {"type": "cycling", "schedule": "17:30" if queued else "evening"}
    plan = call("plan", week="2026-W52", activities=[walk, ride], confirmed=True,
                versions=versions(call, "2026-W52"))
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
    call("review", week="2026-W51", answers={}, complete=True, version="new")
    assert call("due", now=TUESDAY)["invitations"] == [items["daily"]]
    call("log", date=walk["date"], type="cycling", minutes=30, planned_id=cycling)
    assert call("due", now=TUESDAY)["invitations"] == []


def test_same_day_change_and_stale_acknowledgement(record_id, call):
    call("update", section="preferences", fields={"daily_reminders": True}, version=preferences(call))
    plan = call("plan", week="2026-W51", activities=[WALK], confirmed=True,
                versions=versions(call, "2026-W51"))
    walk, = plan["ids"]
    due = call("due", now=WEDNESDAY)
    daily, = due["invitations"]
    call("revise", id=walk, changes={"schedule": "19:00"},
         versions=plan["versions"], confirmed=True)
    later = "2026-12-16T19:00:00-06:00"
    assert call("due", now=later, planned_id=walk, scheduled_for=WEDNESDAY)["invitations"] == []
    assert "error" in call("acknowledge", ids=[daily["id"]], version=due["version"])
    assert len(call("due", now=later)["invitations"]) == 1


def test_postpone_delivered_invitation(record_id, call):
    due = call("due", now=SUNDAY)
    ids = [item["id"] for item in due["invitations"]]
    sent = call("acknowledge", ids=ids, version=due["version"])
    assert call("due", now=SUNDAY)["invitations"] == []
    assert "version" in call("acknowledge", ids=ids, version=sent["version"], until=TUESDAY)
    assert call("due", now=MONDAY)["invitations"] == []
    assert call("due", now=TUESDAY)["invitations"] == due["invitations"]


def test_postpone_past_next_check_in(record_id, call):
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
         version="new")
    assert call("due", now=later)["invitations"] == [current]


def test_invalid_requests(record_id, call):
    assert "error" in call("due", now="2026-12-20T18:00")
    due = call("due", now=SUNDAY)
    review, = due["invitations"]
    for fields in ({"ids": []}, {"ids": ["other"]}, {"until": "2026-12-22T09:00"}, {"until": SUNDAY}):
        request = {"ids": [review["id"]], "version": due["version"]} | fields
        assert "error" in call("acknowledge", **request)
    assert "error" in call("update", section="preferences", fields={"invitations": {}}, version=preferences(call))
    for fields in ({"answers": []}, {"complete": 1}, {"week": "../preferences"}):
        request = {"week": "2026-W51", "answers": {}, "complete": True, "version": "new"} | fields
        assert "error" in call("review", **request)
    assert call("read", section="reminders")["entries"] == []
    assert call("read", section="reviews")["entries"] == []


def test_remove_plan_cancels_postponement(record_id, call):
    call("update", section="preferences", fields={"daily_reminders": True}, version=preferences(call))
    call("plan", week="2026-W51", activities=[WALK], confirmed=True, versions=versions(call, "2026-W51"))
    planned, = call("read", section="planned")["entries"]
    daily = f"daily/2026-12-16T18:00:00/{planned['id']}"
    due = call("due", now=WEDNESDAY)
    call("acknowledge", ids=[daily], version=due["version"], until=TUESDAY)
    reminder, = call("read", section="reminders")["entries"]
    assert reminder["planned_id"] == planned["id"] and reminder["until"] == TUESDAY
    assert "removed" in call("remove", id=planned["id"], version=planned["version"], confirmed=True)
    assert call("read", section="reminders")["entries"] == []
    assert call("due", now=TUESDAY)["invitations"] == []


@pytest.mark.parametrize("prior", ["delivered", "none", "postponed", "reserved"])
def test_remove_complete_review_keeps_week_quiet(record_id, call, prior):
    key = "review/2026-W51"
    if prior == "reserved":
        assert call("reserve", now=SUNDAY)["version"] == f"reserved@{SUNDAY}"
    elif prior != "none":
        due = call("due", now=SUNDAY)
        assert "version" in call("acknowledge", ids=[key], version=due["version"],
                                 until=TUESDAY if prior == "postponed" else None)
    review = call("review", week="2026-W51", answers={}, complete=True, version="new")
    assert "removed" in call("remove", **review, confirmed=True)
    reminder, = call("read", section="reminders")["entries"]
    assert reminder["id"] == key and reminder["delivered"] is True
    assert reminder.get("until") is None and reminder.get("reserved_until") is None
    assert call("due", now=SUNDAY)["invitations"] == []
    assert call("due", now=TUESDAY)["invitations"] == []
    assert "id" in call("review", week="2026-W51", answers={}, complete=True, version="new")


def test_remove_incomplete_review_keeps_postponement(record_id, call):
    due = call("due", now=SUNDAY)
    call("acknowledge", ids=["review/2026-W51"], version=due["version"], until=TUESDAY)
    review = call("review", week="2026-W51", answers={}, complete=False, version="new")
    assert "removed" in call("remove", **review, confirmed=True)
    assert call("due", now=SUNDAY)["invitations"] == []
    assert call("due", now=TUESDAY)["invitations"] == due["invitations"]


def test_preview_version_covers_preferences_and_reminder_rows(record_id, call):
    due = call("due", now=SUNDAY)
    call("update", section="preferences", fields={"daily_reminders": True}, version=preferences(call))
    ids = ["review/2026-W51"]
    assert call("acknowledge", ids=ids, version=due["version"]) == {"error": "conflict"}
    refreshed = call("due", now=SUNDAY)
    call("reserve", now=SUNDAY)
    assert call("acknowledge", ids=ids, version=refreshed["version"]) == {"error": "conflict"}


def test_preview_cannot_acknowledge_another_jobs_reservation(record_id, call):
    reserved = call("reserve", now=SUNDAY)
    preview = call("due", now=SUNDAY)
    ids = ["review/2026-W51"]
    assert call("acknowledge", ids=ids, version=preview["version"]) == {"error": "invalid_input", "field": "ids"}
    assert "version" in call("acknowledge", ids=ids, version=reserved["version"])
