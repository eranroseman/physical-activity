from concurrent.futures import ThreadPoolExecutor

import pytest


WEDNESDAY = "2026-12-16T18:00:00-06:00"
SUNDAY = "2026-12-20T18:00:00-06:00"
MONDAY = "2026-12-21T18:00:00-06:00"
TUESDAY = "2026-12-22T09:00:00-06:00"
WALK = {"date": "2026-12-16", "type": "walk", "intensity": "moderate", "minutes": 30, "schedule": "18:00"}


def test_single_digit_hour_takes_precedence_over_default(record, call):
    call("update", section="preferences", fields={"daily_reminders": True, "reminder_time": "17:00"},
         version="missing")
    plan = call("plan", week="2026-W51", activities=[WALK | {"schedule": "9:00"}],
                confirmed=True, versions={"weeks/2026-W51.md": "missing"})
    assert call("due", now="2026-12-16T08:59:59-06:00")["invitations"] == []
    due = call("due", now="2026-12-16T09:00:00-06:00")
    assert [item["planned_id"] for item in due["invitations"]] == plan["ids"]


def test_single_digit_hour_in_reminder_preferences(record, call):
    settings = {"daily_reminders": True, "check_in_day": 3, "check_in_time": "8:15", "reminder_time": "8:15"}
    call("update", section="preferences", fields=settings, version="missing")
    call("plan", week="2026-W51", activities=[WALK | {"schedule": "after breakfast"}],
         confirmed=True, versions={"weeks/2026-W51.md": "missing"})
    assert call("due", now="2026-12-16T08:14:59-06:00")["invitations"] == []
    due = call("due", now="2026-12-16T08:15:00-06:00")
    assert [item["kind"] for item in due["invitations"]] == ["review", "daily"]


def test_bad_clock_is_not_a_prose_schedule(record, call):
    result = call("plan", week="2026-W51", activities=[WALK | {"schedule": "9:60"}],
                  confirmed=True, versions={"weeks/2026-W51.md": "missing"})
    assert result == {"error": "invalid_input"}
    assert not list((record / "weeks").iterdir())


@pytest.mark.parametrize("legacy", [False, True])
def test_opt_out_cancels_postponed_daily_reminders_but_keeps_reviews(record, call, legacy):
    call("update", section="preferences", fields={"daily_reminders": True, "check_in_day": 3}, version="missing")
    call("plan", week="2026-W51", activities=[WALK], confirmed=True, versions={"weeks/2026-W51.md": "missing"})
    due = call("due", now=WEDNESDAY)
    review, daily = due["invitations"]
    call("acknowledge", ids=[review["id"], daily["id"]], version=due["version"], until=TUESDAY)
    if legacy:
        # Earlier versions disabled delivery but kept pending postponements.
        path = record / "preferences.md"
        path.write_text(path.read_text().replace("daily_reminders: true", "daily_reminders: false"))
        off = call("read", path="preferences.md")
    else:
        settings = call("read", path="preferences.md")
        off = call("update", section="preferences", fields={"daily_reminders": False}, version=settings["version"])
    assert call("due", now=TUESDAY)["invitations"] == [review]
    call("update", section="preferences", fields={"daily_reminders": True}, version=off["version"])
    later = call("due", now="2027-08-16T18:00:00-05:00")
    assert review in later["invitations"]
    assert all(item["kind"] == "review" for item in later["invitations"])


@pytest.mark.parametrize("source", ["corrected", "incoming"])
def test_missed_review_uses_the_effective_week_even_with_no_local_file(record, call, source):
    if source == "corrected":
        monday = call("log", date="2026-12-21", type="walk", minutes=30)
        assert call("due", now=MONDAY)["invitations"] == []
        call("correct", id=monday["id"], fields={"date": "2026-12-20"}, version=monday["version"])
    else:
        plan = call("plan", week="2026-W52", activities=[WALK | {"date": "2026-12-21"}],
                    confirmed=True, versions={"weeks/2026-W52.md": "missing"})
        assert call("due", now=MONDAY)["invitations"] == []
        call("revise", id=plan["ids"][0], changes={"date": "2026-12-20"},
             versions={"weeks/2026-W52.md": plan["version"], "weeks/2026-W51.md": "missing"}, confirmed=True)
    assert not (record / "weeks/2026-W51.md").exists()
    assert call("due", now=MONDAY)["invitations"] == [
        {"kind": "review", "week": "2026-W51", "id": "review/2026-W51"}
    ]


def test_missed_review_after_an_incoming_move_and_reversal(record, call):
    origin, earlier = "2026-W52", "2026-W50"
    def versions():
        return call("week", week=origin)["versions"] | call("week", week=earlier)["versions"]
    planned, = call("plan", week=origin, activities=[WALK | {"date": "2026-12-23"}],
                    versions=call("week", week=origin)["versions"], confirmed=True)["ids"]
    for day, due in [("2026-12-09", ["review/2026-W51"]), ("2026-12-23", [])]:
        assert "version" in call("revise", id=planned, changes={"date": day},
                                 versions=versions(), confirmed=True)
        assert [i["id"] for i in call("due", now=MONDAY)["invitations"]] == due
        files = call("export")["files"]
        assert "derived/2026-W51.json" not in files
        assert ("derived/2026-W50.json" in files) == bool(due)
    assert [p.name for p in (record / "weeks").glob("*.md")] == ["2026-W52.md"]


def test_reservation_requires_an_expiry(record, call):
    call("update", section="preferences", fields={"daily_reminders": True}, version="missing")
    path = record / "preferences.md"
    path.write_text(path.read_text() + '- reservations: {"review/2026-W51":null}\n')
    assert call("read", path="preferences.md") == {"error": "invalid_record", "path": "preferences.md", "line": 3}


def test_reservations_cannot_be_set_by_preference_updates(record, call):
    result = call("update", section="preferences", fields={"reservations": {"review/2026-W51": TUESDAY}},
                  version="missing")
    assert result == {"error": "invalid_input"}
    assert not (record / "preferences.md").exists()


def test_competing_scheduled_checks_reserve_one_combined_invitation(record, call):
    call("update", section="preferences", fields={"daily_reminders": True, "check_in_day": 3}, version="missing")
    walk, = call("plan", week="2026-W51", activities=[WALK], confirmed=True,
                 versions={"weeks/2026-W51.md": "missing"})["ids"]
    queued = {"planned_id": walk, "scheduled_for": WEDNESDAY}
    preview = call("due", now=WEDNESDAY)
    assert call("due", now=WEDNESDAY, **queued) == preview
    assert [item["kind"] for item in preview["invitations"]] == ["review", "daily"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(call, "reserve", now=WEDNESDAY, **fields) for fields in ({}, queued)]
    results = [job.result() for job in jobs]
    assert all("invitations" in result for result in results)
    assert [result["invitations"] for result in results if result["invitations"]] == [preview["invitations"]]
    assert call("due", now=WEDNESDAY)["invitations"] == []
    delivery, = [result for result in results if result["invitations"]]
    ids = [item["id"] for item in delivery["invitations"]]
    call("log", date=WALK["date"], type="walk", minutes=30, planned_id=walk)
    assert "version" in call("acknowledge", ids=ids, version=delivery["version"])
    assert call("due", now="2026-12-16T19:00:00-06:00")["invitations"] == []


def test_abandoned_delivery_can_retry_then_be_postponed(record, call):
    assert call("reserve", now=WEDNESDAY).get("invitations") == []
    assert not (record / "preferences.md").exists()
    first = call("reserve", now=SUNDAY)
    review, = first["invitations"]
    assert call("reserve", now="2026-12-20T18:09:59-06:00")["invitations"] == []
    retry = call("reserve", now="2026-12-20T18:10:00-06:00")
    assert retry["invitations"] == [review]
    ids = [review["id"]]
    assert call("acknowledge", ids=ids, version=first["version"])["error"] == "conflict"
    sent = call("acknowledge", ids=ids, version=retry["version"])
    assert "version" in call("acknowledge", ids=ids, version=sent["version"], until=TUESDAY)
    assert call("due", now=MONDAY)["invitations"] == []
    assert call("reserve", now=TUESDAY)["invitations"] == [review]


def test_earlier_delivery_can_be_acknowledged_while_next_one_is_reserved(record, call):
    call("update", section="preferences", fields={"daily_reminders": True, "check_in_day": 3}, version="missing")
    call("plan", week="2026-W51", activities=[WALK | {"schedule": "18:05"}], confirmed=True,
         versions={"weeks/2026-W51.md": "missing"})
    first = call("reserve", now=WEDNESDAY)
    second = call("reserve", now="2026-12-16T18:05:00-06:00")
    review, = first["invitations"]
    daily, = second["invitations"]
    assert "error" in call("acknowledge", ids=[daily["id"]], version=first["version"])
    assert "version" in call("acknowledge", ids=[review["id"]], version=first["version"])
    assert "version" in call("acknowledge", ids=[daily["id"]], version=second["version"], until=TUESDAY)
    assert call("due", now="2026-12-16T19:00:00-06:00")["invitations"] == []
    assert call("due", now=TUESDAY)["invitations"] == [daily]


def test_opt_out_keeps_review_reservation_only(record, call):
    call("update", section="preferences", fields={"daily_reminders": True, "check_in_day": 3}, version="missing")
    call("plan", week="2026-W51", activities=[WALK], confirmed=True, versions={"weeks/2026-W51.md": "missing"})
    reserved = call("reserve", now=WEDNESDAY)
    assert "invitations" in reserved
    review, daily = reserved["invitations"]
    settings = call("read", path="preferences.md")
    off = call("update", section="preferences", fields={"daily_reminders": False}, version=settings["version"])
    call("update", section="preferences", fields={"daily_reminders": True}, version=off["version"])
    assert call("due", now=WEDNESDAY)["invitations"] == [daily]
    assert call("due", now="2026-12-16T18:10:00-06:00")["invitations"] == [review, daily]


@pytest.mark.parametrize("change", ["complete", "move", "disable", "unchanged"])
def test_delivery_recheck(record, call, change):
    settings = call("update", section="preferences", version="missing",
                    fields={"daily_reminders": True, "check_in_day": 3})
    plan = call("plan", week="2026-W51", activities=[WALK], confirmed=True,
                versions={"weeks/2026-W51.md": "missing"})
    walk, = plan["ids"]
    queued = {"planned_id": walk, "scheduled_for": WEDNESDAY}
    assert call("due", now="2026-12-16T17:59:00-06:00", **queued)["invitations"] == []
    if change == "complete":
        call("log", date=WALK["date"], type="walk", minutes=30, planned_id=walk)
    elif change == "move":
        call("revise", id=walk, changes={"date": "2026-12-17"},
             versions={"weeks/2026-W51.md": plan["version"]}, confirmed=True)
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
    walk, = call("plan", week="2026-W51", activities=[WALK], confirmed=True,
                 versions={"weeks/2026-W51.md": "missing"})["ids"]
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


@pytest.mark.parametrize("report", ["partial", "untimed", "substitute", "skip"])
def test_settled_outcome_suppresses_daily_follow_up_until_it_changes(record, call, report):
    path = "weeks/2026-W51.md"
    call("update", section="preferences", version="missing", fields={"daily_reminders": True})
    plan = call("plan", week="2026-W51", activities=[WALK], confirmed=True, versions={path: "missing"})
    walk, = plan["ids"]
    if report == "skip":
        call("decide", planned_id=walk, decision="skip", versions={path: plan["version"]})
    elif report == "substitute":
        done = call("log", date=WALK["date"], type="dance", minutes=25)
        daily, = call("due", now=WEDNESDAY)["invitations"]
        assert daily["planned_id"] == walk
        call("decide", planned_id=walk, activity_id=done["id"], decision="substitute",
             versions={path: done["version"]}, confirmed=True)
    else:
        done = call("log", date=WALK["date"], type="walk", planned_id=walk,
                    minutes=10 if report == "partial" else None)
    assert call("due", now=WEDNESDAY)["invitations"] == []
    version = call("read", path=path)["version"]
    if report == "skip":
        call("decide", planned_id=walk, decision="unskip", versions={path: version}, confirmed=True)
    else:
        call("correct", id=done["id"], version=version, fields={"type": "cycling"})
    daily, = call("due", now=WEDNESDAY)["invitations"]
    assert daily["planned_id"] == walk


def test_sunday_review(record, call):
    assert call("due", now="2026-12-20T17:59:00-06:00")["invitations"] == []
    assert len(call("due", now="2026-12-20T18:00:00-06:00")["invitations"]) == 1
    assert not (record / "preferences.md").exists()
    sunday = WALK | {"date": "2026-12-20"}
    plan = call("plan", week="2026-W51", activities=[sunday], confirmed=True,
                versions={"weeks/2026-W51.md": "missing"})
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
    plan = call("plan", week="2026-W52", activities=[walk, ride], confirmed=True,
                versions={"weeks/2026-W52.md": "missing"})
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
    plan = call("plan", week="2026-W51", activities=[WALK], confirmed=True,
                versions={"weeks/2026-W51.md": "missing"})
    walk, = plan["ids"]
    due = call("due", now=WEDNESDAY)
    daily, = due["invitations"]
    call("revise", id=walk, changes={"schedule": "19:00"},
         versions={"weeks/2026-W51.md": plan["version"]}, confirmed=True)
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
