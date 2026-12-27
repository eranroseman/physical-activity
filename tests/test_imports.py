from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


WEEK = "2026-W51"
CSV = {"file": "activity.csv", "source": "watch"}


def apply(call, preview, decisions):
    return call("apply_import", **CSV, version=preview["version"], decisions=decisions)


def replay(call, ids):
    preview = call("preview", **CSV)
    assert [row["status"] for row in preview["rows"]] == ["repeated"] * len(ids)
    assert apply(call, preview, {}) == {
        "saved": {}, "repeated": {WEEK: ids}, "unresolved": {},
    }


def test_partial_walk_replay(week45, root, call):
    walk = week45["walk"]
    version = next(e["version"] for e in call("read", section="completed")["entries"] if e["id"] == walk)
    call("correct", id=walk, fields={"start": "12:00"}, version=version)
    (root / CSV["file"]).write_text(
        "date,type,duration,start,source_id\n2026-12-16,walk,10,12:00,w1\n", encoding="utf-8"
    )
    preview = call("preview", **CSV)
    row, = preview["rows"]
    assert row["status"] == "ambiguous" and row["matches"] == [walk]
    assert apply(call, preview, {})["unresolved"] == {WEEK: [2]}
    assert apply(call, preview, {"2": walk})["saved"] == {WEEK: [walk]}
    before = call("read", section="completed")
    replay(call, [walk])
    assert call("read", section="completed") == before
    assert call("outcomes", week="2026-W51")["counts"]["partial"] == 1
    assert call("outcomes", week=WEEK)["links"][week45["wednesday"]] == walk
    done = call("read", section="completed")["entries"]
    assert len(done) == 3 and sum(e["minutes"] for e in done) == 45


def test_connected_activities_save_only_selected_rows(week45, call):
    walk = week45["walk"]
    feed = {"source": "tracker:watch", "activities": [
        {"date": "2026-12-16", "type": "walk", "minutes": 20, "start": "12:01", "source_id": "x"},
        {"date": "2026-12-17", "type": "cycle", "minutes": 30, "source_id": "y"},
        {"date": "2026-12-18", "type": "swim", "minutes": 15, "source_id": "z"},
    ]}
    before = call("read", section="completed")["entries"]
    offer = call("preview", **feed)
    assert [(row["line"], row["status"], row["matches"]) for row in offer["rows"]] == [
        (1, "ambiguous", [walk]), (2, "new", []), (3, "new", []),
    ]
    assert call("read", section="completed")["entries"] == before

    saved = call("apply_import", **feed, version=offer["version"], decisions={"1": walk, "2": "new"})
    assert saved["unresolved"] == {WEEK: [3]}
    matched, ride = saved["saved"][WEEK]
    assert matched == walk
    entries = {entry["id"]: entry for entry in call("read", section="completed")["entries"]}
    assert len(entries) == 4 and entries[ride]["type"] == "cycle"
    assert entries[walk]["minutes"] == 10
    assert call("outcomes", week=WEEK)["counts"]["partial"] == 1
    assert [row["status"] for row in call("preview", **feed)["rows"]] == ["repeated", "repeated", "new"]


def test_connected_activity_ids_belong_to_their_source(record_id, root, call):
    (root / CSV["file"]).write_text("date,type,duration,source_id\n2026-12-16,walk,10,x\n", encoding="utf-8")
    csv_offer = call("preview", **CSV)
    walk, = apply(call, csv_offer, {"2": "new"})["saved"][WEEK]
    activities = [{"date": "2026-12-16", "type": "walk", "minutes": 10, "source_id": "x"}]
    watch, = call("preview", source="watch", activities=activities)["rows"]
    assert (watch["status"], watch["matches"]) == ("repeated", [walk])

    phone, = call("preview", source="tracker:phone", activities=activities)["rows"]
    assert (phone["status"], phone["matches"]) == ("ambiguous", [walk])


def test_changed_connected_batch_needs_fresh_confirmation(record_id, call):
    feed = {"source": "tracker", "activities": [{"date": "2026-12-16", "type": "walk", "minutes": 20}]}
    offer = call("preview", **feed)
    feed["activities"][0]["minutes"] = 25
    assert call("apply_import", **feed, version=offer["version"], decisions={"1": "new"}) == {"error": "conflict"}
    assert call("read", section="completed")["entries"] == []


def test_connected_import_accepts_only_minimal_activity_fields(record_id, call):
    details = {"date": "2026-12-16", "type": "walk", "minutes": 20}
    assert call("preview", source="tracker", activities=[details | {"coordinates": [1, 2]}]) == {
        "error": "invalid_input", "field": "activities",
    }
    assert call("preview", source="tracker", file="anything.csv", activities=[details]) == {
        "error": "invalid_input", "field": "activities",
    }
    row, = call("preview", source="tracker", activities=[details | {"minutes": True}])["rows"]
    assert row == {"line": 1, "week": WEEK, "matches": [], "status": "invalid"}


@pytest.mark.parametrize("distinct", [False, True])
def test_overlapping_walk_decision_survives_replay(record_id, root, call, distinct):
    walk = call("log", date="2026-12-16", type="walk", minutes=20, start="12:00")["id"]
    (root / CSV["file"]).write_text("date,type,duration,start\n2026-12-16,Walk,20,12:01\n", encoding="utf-8")
    preview = call("preview", **CSV)
    row, = preview["rows"]
    assert (row["status"], row["matches"]) == ("ambiguous", [walk])
    assert apply(call, preview, {})["unresolved"] == {WEEK: [2]}
    saved, = apply(call, preview, {"2": "new" if distinct else walk})["saved"][WEEK]
    assert (saved != walk) == distinct
    before = call("read", section="completed")
    replay(call, [saved])
    assert call("read", section="completed") == before
    assert [e["id"] for e in call("read", section="completed")["entries"]] == ([walk, saved] if distinct else [walk])


@pytest.mark.parametrize("distinct", [False, True])
def test_overlapping_csv_rows_can_be_one_or_two_outings(record_id, root, call, distinct):
    (root / CSV["file"]).write_text(
        "date,type,duration,start,source_id\n2026-12-16,walk,20,12:00,x\n"
        "2026-12-16,Walk,19,12:01,y\n", encoding="utf-8"
    )
    review = call("preview", **CSV)
    assert [row["status"] for row in review["rows"]] == ["ambiguous", "ambiguous"]
    assert [row["overlaps"] for row in review["rows"]] == [[3], [2]]
    assert apply(call, review, {})["unresolved"] == {WEEK: [2, 3]}
    if distinct:
        ids = apply(call, review, {"2": "new", "3": "new"})["saved"][WEEK]
        assert len(set(ids)) == 2
    else:
        first = apply(call, review, {"2": "new"})
        walk, = first["saved"][WEEK]
        assert first["unresolved"] == {WEEK: [3]}
        next_review = call("preview", **CSV)
        assert next_review["rows"][1]["matches"] == [walk]
        assert apply(call, next_review, {"3": walk})["saved"] == {WEEK: [walk]}
        ids = [walk, walk]
    replay(call, ids)
    entries = call("read", section="completed")["entries"]
    assert [e["minutes"] for e in entries] == ([20, 19] if distinct else [20])


@pytest.mark.parametrize("saved_first", [True, False])
def test_match_across_midnight_preserves_original_week(record_id, root, call, saved_first):
    sunday = ("2026-12-20", "23:58", 20)
    monday = ("2026-12-21", "00:01", 17)
    (date, start, minutes), (day, time, duration) = (sunday, monday) if saved_first else (monday, sunday)
    saved = call("log", date=date, start=start, type="walk", minutes=minutes, notes="My notes")
    walk = saved["id"]
    week = saved["week"]
    (root / CSV["file"]).write_text(f"date,type,start,duration\n{day},walk,{time},{duration}\n", encoding="utf-8")
    review = call("preview", **CSV)
    row, = review["rows"]
    assert (row["status"], row["matches"]) == ("ambiguous", [walk])
    assert apply(call, review, {"2": walk})["saved"] == {week: [walk]}
    before = call("read", section="completed")
    assert apply(call, call("preview", **CSV), {})["repeated"] == {week: [walk]}
    assert call("read", section="completed") == before
    entry, = call("read", section="completed")["entries"]
    assert (entry["id"], entry["date"], entry["minutes"], entry["notes"]) == (walk, date, minutes, "My notes")


def test_import_timing_boundaries_and_unknown_duration(record_id, root, call):
    walk = call("log", date="2026-12-16", type="walk", minutes=None, start="12:00")["id"]
    (root / CSV["file"]).write_text(
        "date,type,duration,start\n2026-12-16,walk,20,11:40\n"
        "2026-12-16,walk,20,11:40:01\n2026-12-16,walk,20,12:01\n"
        "2026-12-17,walk,10,00:00\n", encoding="utf-8"
    )
    preview = call("preview", **CSV)
    assert [(r["status"], r["matches"]) for r in preview["rows"]] == [
        ("ambiguous", []), ("ambiguous", [walk]), ("ambiguous", [walk]), ("new", []),
    ]
    assert [r.get("overlaps", []) for r in preview["rows"]] == [[3], [2], [], []]
    assert apply(call, preview, {"4": walk})["saved"] == {WEEK: [walk]}
    assert call("read", section="completed")["entries"][0]["minutes"] is None


def test_two_identical_walks(record_id, root, call):
    (root / CSV["file"]).write_text("date,type,duration\n" + "2026-12-16,walk,10\n" * 2, encoding="utf-8")
    preview = call("preview", **CSV)
    assert [row["status"] for row in preview["rows"]] == ["ambiguous", "ambiguous"]
    ids = apply(call, preview, {"2": "new", "3": "new"})["saved"][WEEK]
    assert len(set(ids)) == 2
    replay(call, ids)
    assert len(call("read", section="completed")["entries"]) == 2


def test_corrected_first_line_is_still_a_candidate_for_the_second(record_id, root, call):
    (root / CSV["file"]).write_text("date,type,duration,start\n" + "2026-12-16,walk,10,12:00\n" * 2, encoding="utf-8")
    walk, = apply(call, call("preview", **CSV), {"2": "new"})["saved"][WEEK]
    version = next(e["version"] for e in call("read", section="completed")["entries"] if e["id"] == walk)
    call("correct", id=walk, fields={"start": "13:00"}, version=version)
    review = call("preview", **CSV)
    second = review["rows"][1]
    assert (second["status"], second["matches"]) == ("ambiguous", [walk])
    assert apply(call, review, {"3": walk})["saved"] == {WEEK: [walk]}
    replay(call, [walk, walk])
    activity, = call("read", section="completed")["entries"]
    assert activity["start"] == "13:00"


def test_dance_substitution(week45, root, call):
    dance = week45["dance"]
    version = call("week", week=WEEK)["version"]
    call("decide", planned_id=week45["friday"], activity_id=dance,
         decision="substitute", confirmed=True, versions={WEEK: version})
    before = call("outcomes", week=WEEK)
    assert before["counts"]["fulfilled"] == 2
    example = Path(__file__).resolve().parents[1] / "examples/week/dance.csv"
    (root / CSV["file"]).write_bytes(example.read_bytes())
    preview = call("preview", **CSV)
    row, = preview["rows"]
    assert row["status"] == "ambiguous" and row["matches"] == [dance]
    assert apply(call, preview, {"2": dance})["saved"] == {WEEK: [dance]}
    replay(call, [dance])
    assert call("outcomes", week=WEEK) == before
    done = call("read", section="completed")["entries"]
    assert len(done) == 3 and sum(e["minutes"] for e in done) == 45


def test_import_matches_dancing_without_renaming_the_activity(record_id, root, call):
    dance = call("log", date="2026-12-19", type="Dancing", minutes=25)["id"]
    (root / CSV["file"]).write_text(
        "date,type,duration,source_id\n2026-12-19,dance,25,dance-19\n", encoding="utf-8"
    )
    preview = call("preview", **CSV)
    row, = preview["rows"]
    assert (row["status"], row["matches"]) == ("ambiguous", [dance])
    assert apply(call, preview, {"2": dance})["saved"] == {WEEK: [dance]}
    replay(call, [dance])
    entry, = call("read", section="completed")["entries"]
    assert (entry["id"], entry["type"], entry["minutes"]) == (dance, "Dancing", 25)


def test_correct_then_replay_and_review_changed_id(record_id, root, call):
    file = root / CSV["file"]
    original = "date,type,duration,source_id\n2026-12-16,walk,27,w2\n"
    file.write_text(original, encoding="utf-8")
    preview = call("preview", **CSV)
    assert preview["rows"][0]["status"] == "new"
    walk, = apply(call, preview, {"2": "new"})["saved"][WEEK]
    version = call("read", section="completed")["entries"][0]["version"]
    call("correct", id=walk, version=version, fields={"minutes": 30})
    call("reflect", date="2026-12-16", activity_id=walk, text="Loved the park.")
    corrected = call("read", section="completed")
    text = call("read", section="reflections")
    assert text["entries"][0]["text"] == "Loved the park."
    replay(call, [walk])
    file.write_text(original.replace(",27,", ",30,"), encoding="utf-8")
    preview = call("preview", **CSV)
    row, = preview["rows"]
    assert row["status"] == "conflicting" and row["matches"] == [walk]
    assert apply(call, preview, {})["unresolved"] == {WEEK: [2]}
    assert (call("read", section="completed"), call("read", section="reflections")) == (corrected, text)
    assert apply(call, preview, {"2": walk})["saved"] == {WEEK: [walk]}
    replay(call, [walk])
    file.write_text(original, encoding="utf-8")
    replay(call, [walk])
    entry, = call("read", section="completed")["entries"]
    assert entry["minutes"] == 30 and len(entry["sources"]) == 2
    assert call("read", section="reflections") == text


def test_invalid_rows_and_normalized_replay(record_id, root, call):
    file = root / CSV["file"]
    file.write_text("date,type,start,intensity,notes,duration\n"
                    '2026-12-16,walk,12:00,easy,"Park, then\nhome",010\n'
                    "2026-12-17,walk,24:60,easy,,20\n"
                    "2026-12-31,walk,12:00,easy,,-3\n"
                    "2026-12-32,walk,12:00,easy,,10\n", encoding="utf-8", newline="")
    preview = call("preview", **CSV)
    assert [(r["line"], r["status"]) for r in preview["rows"]] == [
        (2, "new"), (4, "invalid"), (5, "invalid"), (6, "invalid"),
    ]
    result = apply(call, preview, {"2": "new", "4": "new"})
    assert result["unresolved"] == {WEEK: [4], "2026-W53": [5], "unknown": [6]}
    entry, = call("read", section="completed")["entries"]
    assert entry["notes"] == "Park, then\nhome" and entry["intensity"] == "easy"
    file.write_text('duration,notes,start,date,type,intensity\n'
                    '10,"Park, then\nhome",12:00,2026-12-16, walk ,easy\n', encoding="utf-8", newline="")
    replay(call, [entry["id"]])


def test_reject_changed_file_and_invalid_header(record_id, root, call):
    file = root / CSV["file"]
    file.write_text("date,type,duration\n2026-12-16,walk,10\n", encoding="utf-8")
    preview = call("preview", **CSV)
    file.write_text(file.read_text(encoding="utf-8").replace("10", "15"), encoding="utf-8")
    assert apply(call, preview, {"2": "new"}) == {"error": "conflict"}
    file.write_text("date,type,notes\n2026-12-16,walk,private\n", encoding="utf-8")
    assert call("preview", **CSV) == {"error": "invalid_csv", "line": 1}


def test_replay_first_week_when_importing_second_week(record_id, root, call):
    (root / CSV["file"]).write_text(
        "date,type,duration,source_id\n2026-12-16,walk,10,x\n2026-12-21,swim,20,y\n", encoding="utf-8"
    )
    preview = call("preview", **CSV)
    result = apply(call, preview, {"2": "new"})
    assert result["saved"].keys() == {WEEK}
    retry = call("preview", **CSV)
    assert [r["status"] for r in retry["rows"]] == ["repeated", "new"]
    confirmed = apply(call, retry, {"3": "new"})
    assert confirmed["saved"].keys() == {"2026-W52"}
    assert confirmed["repeated"] == result["saved"]
    assert len(call("read", section="completed", end="2026-12-20")["entries"]) == 1


def test_stale_cross_week_source_id(record_id, root, call):
    file = root / CSV["file"]
    first = "date,type,duration,source_id\n2026-12-16,walk,10,w3\n"
    second = first.replace("12-16", "12-21")
    file.write_text(second, encoding="utf-8")
    preview = call("preview", **CSV)
    file.write_text(first, encoding="utf-8")
    walk, = apply(call, call("preview", **CSV), {"2": "new"})["saved"][WEEK]
    file.write_text(second, encoding="utf-8")
    stale = apply(call, preview, {"2": "new"})
    assert stale == {"error": "conflict"}
    review = call("preview", **CSV)
    assert review["rows"][0]["status"] == "conflicting"
    assert apply(call, review, {"2": walk})["saved"] == {WEEK: [walk]}
    replay(call, [walk])
    assert not call("read", section="completed", start="2026-12-21")["entries"]


def test_duplicate_source_id_in_one_file(record_id, root, call):
    (root / CSV["file"]).write_text("date,type,duration,source_id\n" + "2026-12-16,walk,10,w4\n" * 2, encoding="utf-8")
    preview = call("preview", **CSV)
    assert [r["status"] for r in preview["rows"]] == ["new", "repeated"]
    call("log", date="2026-12-17", type="swim", minutes=15)
    stale = apply(call, preview, {"2": "new"})
    assert stale == {"error": "conflict"}
    result = apply(call, call("preview", **CSV), {"2": "new", "3": "new"})
    walk, = result["saved"][WEEK]
    assert result["repeated"] == {WEEK: [walk]}
    replay(call, [walk, walk])
    assert len(call("read", section="completed", end="2026-12-16")["entries"]) == 1


def test_conflicting_variants_can_both_match_a_manual_activity(record_id, root, call):
    walk = call("log", date="2026-12-16", type="walk", minutes=21, start="12:00")["id"]
    (root / CSV["file"]).write_text(
        "date,type,duration,start,source_id\n2026-12-16,walk,20,12:00,w\n"
        "2026-12-16,walk,19,12:01,w\n", encoding="utf-8"
    )
    review = call("preview", **CSV)
    assert [(r["status"], r["matches"]) for r in review["rows"]] == [("conflicting", [walk])] * 2
    assert apply(call, review, {"2": walk, "3": walk})["saved"] == {WEEK: [walk]}
    replay(call, [walk, walk])
    activity, = call("read", section="completed")["entries"]
    assert activity["minutes"] == 21 and len(activity["sources"]) == 2


def test_matching_keeps_parsed_rows_pristine_and_rebuilds_each_offer(record_id, root, call):
    import imports
    import matching

    walk = call("log", date="2026-12-16", type="walk", minutes=10)["id"]
    data = b"date,type,duration\n2026-12-16,walk,10\n2026-12-16,walk,15\n2026-12-16,walk,-1\n"
    rows = imports._parse(data, "watch")
    activities = {walk: call("read", section="completed")["entries"][0]}
    original = deepcopy((rows, activities))
    review = matching.match(rows, activities, [])
    assert [row["matches"] for row in review] == [[walk], [walk], []]
    assert (rows, activities) == original
    again = matching.match(rows, {}, [])
    assert [row["matches"] for row in again] == [[], [], []]
    assert again[0]["overlaps"] == [3] and review[0]["matches"] == [walk]


def test_malformed_reviews_and_unoffered_decisions_are_rejected_before_saving(record_id, root, call):
    walk = call("log", date="2026-12-16", type="walk", minutes=10)["id"]
    (root / CSV["file"]).write_text("date,type,duration\n2026-12-16,walk,12\n2026-12-28,swim,20\n", encoding="utf-8")
    preview = call("preview", **CSV)
    other = "a-00000000-0000-0000-0000-000000000000"
    for version in [None, {}, []]:
        result = call("apply_import", **CSV, version=version, decisions={"3": "new"})
        assert result == {"error": "invalid_input", "field": "version"}
    for decisions in [{"2": other}, {"3": walk}, {"2": None}, {"4": "new"}]:
        assert apply(call, preview, decisions) == {"error": "invalid_input", "field": "decisions"}
    # A new candidate cannot be selected using the old review.
    swim = call("log", date="2026-12-28", type="swim", minutes=20)["id"]
    assert apply(call, preview, {"3": swim}) == {"error": "conflict"}
    assert len(call("read", section="completed", start="2026-12-28")["entries"]) == 1


def test_changed_date_week_invalidates_cross_week_attachment(record_id, root, call):
    walk = call("log", date="2026-12-20", start="23:57", type="walk", minutes=10)["id"]
    (root / CSV["file"]).write_text("date,type,duration,start\n2026-12-21,walk,10,00:01\n", encoding="utf-8")
    preview = call("preview", **CSV)
    call("log", date="2026-12-21", type="swim", minutes=10)
    assert apply(call, preview, {"2": walk}) == {"error": "conflict"}
    assert not call("read", section="sources")["entries"]


def test_own_save_does_not_invalidate_an_overlapping_row(record_id, root, call):
    (root / CSV["file"]).write_text(
        "date,type,duration,start\n2026-12-20,walk,10,23:57\n2026-12-21,walk,10,00:01\n", encoding="utf-8"
    )
    preview = call("preview", **CSV)
    assert [row["overlaps"] for row in preview["rows"]] == [[3], [2]]
    result = apply(call, preview, {"2": "new", "3": "new"})
    assert result["saved"].keys() == {WEEK, "2026-W52"}


def test_import_saves_all_weeks_or_none(call, record_id, root):
    (root / "walks.csv").write_text("date,type,duration\n2026-12-14,walk,20\n2026-12-21,walk,30\n", encoding="utf-8")
    csv = {"file": "walks.csv", "source": "watch"}
    offer = call("preview", **csv)
    call("log", date="2026-12-22", type="swim", minutes=10)
    stale = call("apply_import", **csv, version=offer["version"], decisions={"2": "new", "3": "new"})
    assert stale["error"] == "conflict"
    assert len(call("read", section="completed")["entries"]) == 1
    offer = call("preview", **csv)
    saved = call("apply_import", **csv, version=offer["version"], decisions={"2": "new", "3": "new"})
    assert set(saved["saved"]) == {"2026-W51", "2026-W52"}
    assert {r["status"] for r in call("preview", **csv)["rows"]} == {"repeated"}


def test_undo_a_wrong_match(call, record_id, root):
    (root / "walk.csv").write_text("date,type,duration\n2026-12-14,walk,20\n", encoding="utf-8")
    csv = {"file": "walk.csv", "source": "watch"}
    walk = call("log", date="2026-12-14", type="walk", minutes=20)
    offer = call("preview", **csv)
    call("apply_import", **csv, version=offer["version"], decisions={"2": walk["id"]})
    source, = call("read", section="sources")["entries"]
    call("remove", id=source["id"], version=source["version"], confirmed=True)
    assert call("preview", **csv)["rows"][0]["status"] == "ambiguous"
    assert len(call("read", section="completed")["entries"]) == 1


@pytest.mark.parametrize("absolute", [False, True])
def test_external_file_untouched_and_removing_activity_allows_reimport(call, record_id, home, absolute):
    file = home / "external.csv"
    data = b"\xef\xbb\xbfdate,type,duration\r\n2026-12-14,walk,20\r\n"
    file.write_bytes(data)
    csv = {"file": str(file) if absolute else "~/external.csv", "source": "watch"}
    offer = call("preview", **csv)
    assert offer["rows"] == [{"line": 2, "week": WEEK, "matches": [], "status": "new",
                              "fields": {"date": "2026-12-14", "type": "walk", "minutes": 20}}]
    call("apply_import", **csv, version=offer["version"], decisions={"2": "new"})
    activity, = call("read", section="completed")["entries"]
    call("remove", id=activity["id"], version=activity["version"], confirmed=True)
    assert call("preview", **csv) == offer
    assert file.read_bytes() == data


@pytest.mark.parametrize("file", ["absent.csv", ".", "~unknown_user_123/absent.csv"])
def test_unreadable_file(call, record_id, file):
    assert call("preview", file=file, source="watch") == {"error": "invalid_csv"}


@pytest.mark.parametrize("invalid", ["walk,9223372036854775808", " ,10"])
def test_oversized_minutes_and_blank_type_do_not_block_valid_rows(record_id, root, call, invalid):
    (root / CSV["file"]).write_text(f"date,type,duration\n2026-12-16,{invalid}\n2026-12-16,run,12\n", encoding="utf-8")
    preview = call("preview", **CSV)
    assert [r["status"] for r in preview["rows"]] == ["invalid", "new"]
    result = apply(call, preview, {"2": "new", "3": "new"})
    assert result["unresolved"] == {WEEK: [2]}
    assert len(result["saved"][WEEK]) == 1


def test_version_covers_bytes_and_source_but_ignores_unrelated_weeks(record_id, root, call):
    file = root / CSV["file"]
    data = b"date,type,duration\n2026-12-16,walk,12\n"
    file.write_bytes(data)
    preview = call("preview", **CSV)
    file.write_bytes(data + b"\n")
    assert apply(call, preview, {"2": "new"}) == {"error": "conflict"}
    file.write_bytes(data)
    assert call("apply_import", file=CSV["file"], source="other", version=preview["version"],
                decisions={"2": "new"}) == {"error": "conflict"}
    call("log", date="2026-12-21", type="swim", minutes=15)
    assert apply(call, preview, {"2": "new"})["saved"].keys() == {WEEK}


def test_changed_candidate_week_invalidates_new_decision(record_id, root, call):
    call("log", date="2026-12-20", start="23:57", type="walk", minutes=10)
    (root / CSV["file"]).write_text("date,type,duration,start\n2026-12-21,walk,10,00:01\n", encoding="utf-8")
    preview = call("preview", **CSV)
    call("log", date="2026-12-20", type="run", minutes=20)
    assert apply(call, preview, {"2": "new"}) == {"error": "conflict"}


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX FIFOs and symbolic links")
def test_apply_rejects_fifo_without_waiting_for_a_writer(record_id, root, call):
    from tests.conftest import SCRIPTS

    file = root / "walk.csv"
    file.write_text("date,type,duration\n2026-12-16,walk,10\n", encoding="utf-8")
    (root / CSV["file"]).symlink_to(file)
    offer = call("preview", **CSV)
    file.unlink()
    os.mkfifo(file)
    request = dict(CSV, record_id=record_id, version=offer["version"], decisions={"2": "new"})
    result = subprocess.run(
        [sys.executable, "-B", SCRIPTS / "cli.py", "apply_import"], cwd=root,
        input=json.dumps(request), encoding="utf-8", capture_output=True, timeout=5,
    )
    assert result.returncode == 1 and not result.stderr
    assert json.loads(result.stdout) == {"error": "invalid_csv"}
    assert call("read", section="completed")["entries"] == []


def test_import_includes_last_representable_day(record_id, root, call):
    (root / CSV["file"]).write_text(
        "date,type,duration\n2026-12-16,walk,10\n9999-12-31,run,15\n9999-12-30,swim,-1\n", encoding="utf-8"
    )
    offer = call("preview", **CSV)
    assert [(r["status"], r["week"]) for r in offer["rows"]] == [
        ("new", WEEK), ("new", "9999-W52"), ("invalid", "9999-W52"),
    ]
    result = apply(call, offer, {"2": "new", "3": "new"})
    assert result["saved"].keys() == {WEEK, "9999-W52"}
    assert result["unresolved"] == {"9999-W52": [4]}
    assert [r["status"] for r in call("preview", **CSV)["rows"]] == ["repeated", "repeated", "invalid"]
