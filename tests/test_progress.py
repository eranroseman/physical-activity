import pytest


AS_OF = "2026-12-20T18:00:00-06:00"
WALK = {"type": "walk", "minutes": 30, "intensity": "moderate", "schedule": "evening"}


def test_revised_week(record_id, call):
    days = ["2026-12-16", "2026-12-18"]
    plan = call("plan", week="2026-W51", activities=[WALK | {"date": day} for day in days],
                versions={"2026-W51": call("week", week="2026-W51")["version"]}, confirmed=True)
    wed, fri = plan["ids"]
    moved = call("revise", id=wed, changes={"schedule": "lunch"}, confirmed=True,
                 versions=plan["versions"])
    assert call("revise", id=fri, changes={"schedule": "lunch"}, confirmed=False,
                versions=moved["versions"]) == {"error": "unconfirmed"}
    for key, day, start in zip(plan["ids"], days, ["12:00", "18:00"], strict=True):
        call("log", date=day, type="walk", start=start, minutes=30, planned_id=key)
    revised = call("summary", start="2026-12-14", end="2026-12-20", as_of=AS_OF)
    assert len(revised["weeks"][0]["changes"]) == 1 and revised["known_minutes"] == 60
    week, = revised["weeks"]
    assert [item["schedule"] for item in week["original"]] == ["evening", "evening"]
    assert [item["schedule"] for item in week["active"]] == ["lunch", "evening"]
    assert week["by_id"] == {wed: "fulfilled", fri: "fulfilled"}
    assert week["version"] == call("week", week="2026-W51")["version"]


@pytest.mark.parametrize("start, length", [("2026-11-23", 4), ("2026-09-28", 12)])
def test_return_after_empty_week(week45, call, start, length):
    for day in ("2026-11-23", "2026-12-07"):
        call("log", date=day, type="swim", minutes=20)
    report = call("summary", start=start, end="2026-12-20", as_of=AS_OF)
    assert len(report["weeks"]) == length
    assert (report["active_weeks"], report["active_days"], report["known_minutes"]) == (3, 5, 85)
    assert report["returns"] == [{"week": "2026-W50", "gap_weeks": 1}]
    assert [(w["active_days"], w["known_minutes"], w["open"]) for w in report["weeks"][-4:]] == [
        (1, 20, False), (0, 0, False), (1, 20, False), (3, 45, True),
    ]
    call("log", date="2026-12-19", type="swim", minutes=15)
    extra = call("summary", start="2026-12-14", end="2026-12-20", as_of=AS_OF)
    assert (extra["activities"], extra["active_days"], extra["known_minutes"]) == (4, 3, 60)
    assert extra["weeks"][0]["counts"] == report["weeks"][-1]["counts"]


def test_iso_year_move_and_actual_date(record_id, call):
    plan = call("plan", week="2026-W53", activities=[WALK | {"date": "2027-01-03"}],
                versions={"2026-W53": call("week", week="2026-W53")["version"]}, confirmed=True)
    key, = plan["ids"]
    call("revise", id=key, changes={"date": "2027-01-04"},
         versions=plan["versions"] | {"2027-W01": call("week", week="2027-W01")["version"]}, confirmed=True)
    saved = call("log", date="2027-01-04", type="walk", minutes=30, planned_id=key)
    call("correct", id=saved["id"], fields={"date": "2027-01-03"}, version=saved["version"])
    report = call("summary", start="2026-12-28", end="2027-01-10", as_of="2027-01-11T00:00:00")
    source, destination = report["weeks"]
    assert source["rescheduled"] == [key] and source["by_id"] == {}
    assert destination["by_id"] == {key: "fulfilled"}
    assert (source["known_minutes"], destination["known_minutes"], report["activities"]) == (30, 0, 1)
    assert not report["open"]


def test_calendar_month_and_open_day(record_id, call):
    days = ["2026-11-30", "2026-12-01", None]
    plan = call("plan", week="2026-W49", activities=[WALK | {"date": day} for day in days],
                versions={"2026-W49": call("week", week="2026-W49")["version"]}, confirmed=True)
    before, first, undated = plan["ids"]
    for day in ("2026-11-30", "2026-12-01", "2026-12-31", "2027-01-01"):
        call("log", date=day, type="walk", minutes=20)
    month = call("summary", start="2026-12-01", end="2026-12-31", as_of="2027-01-01T00:00:00")
    weeks = month["weeks"]
    assert (weeks[0]["start"], weeks[-1]["end"]) == (month["start"], month["end"]) == ("2026-12-01", "2026-12-31")
    assert [w["activities"] for w in weeks] == [1, 0, 0, 0, 1]
    assert (month["active_days"], month["known_minutes"]) == (2, 40)
    assert weeks[0]["by_id"] == {first: "unknown"}
    assert [week["reason_by_id"] for week in weeks] == [{first: "no_link"}, {}, {}, {}, {}]
    assert before not in {item["id"] for item in weeks[0]["original"]}
    assert [item["id"] for item in weeks[0]["undated"]] == [undated]
    full = call("summary", start="2026-11-30", end="2026-12-06", as_of=AS_OF)
    assert full["weeks"][0]["counts"]["unknown"] == 3
    assert full["weeks"][0]["reason_by_id"] == {key: "no_link" for key in plan["ids"]}
    assert full["active_days"] == 2


def test_single_day_and_invalid_bounds(week45, call):
    day = call("summary", start="2026-12-16", end="2026-12-16", as_of=AS_OF)
    assert day["weeks"][0]["by_id"] == {week45["wednesday"]: "partial"}
    assert day["activities"] == 1 and day["known_minutes"] == 10
    assert call("summary", start="2026-12-17", end="2026-12-16", as_of=AS_OF) == {"error": "invalid_input"}


def test_move_across_month_in_same_week(record_id, call):
    plan = call("plan", week="2026-W49", activities=[WALK | {"date": "2026-11-30"}],
                versions={"2026-W49": call("week", week="2026-W49")["version"]}, confirmed=True)
    key, = plan["ids"]
    call("revise", id=key, changes={"date": "2026-12-01"},
         versions=plan["versions"], confirmed=True)
    november, = call("summary", start="2026-11-30", end="2026-11-30", as_of=AS_OF)["weeks"]
    december, = call("summary", start="2026-12-01", end="2026-12-06", as_of=AS_OF)["weeks"]
    assert november["active"] == [] and november["rescheduled"] == [key]
    assert november["outgoing"] == december["active"]
    assert december["by_id"] == {key: "unknown"}
    assert november["changes"] == december["changes"]


def test_partial_range_leaves_full_week_intact(record_id, call):
    from history import PlanningHistory
    import progress
    import record

    week = "2026-W51"
    plan = call("plan", week=week, activities=[WALK | {"date": None}],
                versions={week: call("week", week=week)["version"]}, confirmed=True)
    with record.reading() as db:
        history = PlanningHistory(db)
    clipped = progress.weekly_view(history, week, start="2026-12-16")
    assert clipped["active"] == []
    assert [item["id"] for item in clipped["undated"]] == plan["ids"]
    clipped["undated"][0]["date"] = "2026-12-16"
    full = progress.weekly_view(history, week)
    assert full["active"] == full["original"] == [
        WALK | {"date": None, "id": plan["ids"][0]}
    ]
    assert full["by_id"] == {plan["ids"][0]: "unknown"}


def test_total_physical_activity_covers_recorded_domains(record_id, call):
    for kind, minutes in [("lifting at work", 15), ("sweeping", 10),
                          ("cycling to work", 20), ("dancing", None)]:
        call("log", date="2026-12-16", type=kind, minutes=minutes)
    report = call("summary", start="2026-12-14", end="2026-12-20", as_of="2026-12-21T09:00:00")
    assert (report["activities"], report["known_minutes"], report["missing_durations"]) == (4, 45, 1)
    assert report["weeks"][0]["by_id"] == {}


def test_rescheduled_addition_counts_on_its_new_day(week45, call):
    week = "2026-W51"
    swim = WALK | {"date": "2026-12-15", "type": "swim"}
    added = call("plan", week=week, activities=[swim], confirmed=True,
                 versions={week: call("week", week=week)["version"]})
    key, = added["ids"]
    call("revise", id=key, changes={"date": "2026-12-17"}, versions=added["versions"], confirmed=True)
    call("log", type="swim", minutes=30, date="2026-12-17", planned_id=key)
    result = call("outcomes", week=week)
    assert result["rescheduled"] == [key]
    assert result["counts"] == {"fulfilled": 2, "partial": 1, "unknown": 1, "skipped": 0}
    for day in ("2026-12-15", "2026-12-16", "2026-12-17"):
        view, = call("summary", start=day, end=day, as_of=AS_OF)["weeks"]
        assert view["added"] == ([] if day == "2026-12-16" else [swim | {"id": key}])
        if day == "2026-12-15":
            assert view["rescheduled"] == [key] and view["outgoing"][0]["id"] == key
        if day == "2026-12-17":
            assert view["by_id"] == {key: "fulfilled"}


def test_summary_distinguishes_absent_and_empty_record(record, call):
    period = {"start": "2026-12-14", "end": "2026-12-20", "as_of": AS_OF}
    absent = call("summary", **period)
    assert absent["initialized"] is False
    assert absent["activities"] == absent["active_days"] == absent["known_minutes"] == absent["missing_durations"] == 0
    assert not record.exists()
    call("setup", confirmed=True)
    assert call("summary", **period) == absent | {"initialized": True}
