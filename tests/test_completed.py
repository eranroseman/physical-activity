from contextlib import closing
import sqlite3

import pytest


def test_reopen_quick_log(record_id, call):
    r = call("log", date="2026-12-14", type="walk", minutes=20)
    assert r["week"] == "2026-W51"
    assert call("read", section="completed") == {"entries": [
        {"id": r["id"], "date": "2026-12-14", "type": "walk", "minutes": 20, "version": r["version"]}
    ]}


def test_every_detail_is_saved(record_id, call):
    details = {"date": "2026-12-14", "type": "walk", "minutes": 0, "start": "09:00", "intensity": "easy", "notes": ""}
    saved = call("log", **details)
    assert call("read", section="completed")["entries"] == [
        {"id": saved["id"], **details, "version": saved["version"]}
    ]


def test_same_day_walks_with_unknown_duration(record_id, call):
    first = call("log", date="2027-01-01", type="walk", minutes=None)
    second = call("log", date="2027-01-01", type="walk", minutes=None)
    assert first["week"] == second["week"] == "2026-W53"
    assert first["id"] != second["id"]
    assert "possible_matches" not in first
    assert second.get("possible_matches") == [
        {"id": first["id"], "date": "2027-01-01", "type": "walk", "minutes": None},
    ]
    entries = call("read", section="completed")["entries"]
    assert [e["id"] for e in entries] == [first["id"], second["id"]]
    assert [e["minutes"] for e in entries] == [None, None]


def test_log_suggests_dance_match_across_activity_labels(record_id, call):
    details = {"date": "2026-12-19", "type": "dance", "minutes": 25}
    first = call("log", **details)
    second = call("log", **(details | {"type": "dancing"}))
    assert second.get("possible_matches") == [{"id": first["id"], **details}]
    entries = call("read", section="completed")["entries"]
    assert [(entry["id"], entry["type"]) for entry in entries] == [
        (first["id"], "dance"), (second["id"], "dancing"),
    ]


@pytest.mark.parametrize("saved_first,later_date,duration", [
    (True, "2026-12-21", 20), (False, "2026-12-21", 20), (True, "2026-12-22", 1470),
])
def test_log_suggests_timed_matches_across_midnight(record_id, call, saved_first, later_date, duration):
    sunday = {"date": "2026-12-20", "type": "Walk", "start": "23:58", "minutes": duration}
    later = {"date": later_date, "type": "walk", "start": "00:01", "minutes": 17}
    previous, incoming = (sunday, later) if saved_first else (later, sunday)
    saved = call("log", **previous)
    call("log", **(previous | {"type": "swim"}))
    call("log", date="2026-12-20", type="walk", start="21:00", minutes=20)
    call("log", date=previous["date"], type="walk", minutes=20)
    current = call("log", **incoming)
    assert current.get("possible_matches") == [{"id": saved["id"], **previous}]
    assert current["id"] != saved["id"]
    assert len(call("read", section="completed")["entries"]) == 5


def test_quick_log_does_not_read_unrelated_damaged_text(record, record_id, call):
    saved = call("log", date="2026-12-14", type="walk", start="09:00", minutes=20)
    with closing(sqlite3.connect(record / "record.db")) as db:
        db.execute("UPDATE completed SET type = CAST(? AS TEXT) WHERE id = ?", (b"\xff", saved["id"]))
        db.commit()
    current = call("log", date="2026-12-21", type="walk", start="09:00", minutes=20)
    assert "id" in current and "possible_matches" not in current
    with closing(sqlite3.connect(record / "record.db")) as db:
        assert db.execute("SELECT id FROM completed WHERE date = '2026-12-21'").fetchall() == [(current["id"],)]


@pytest.mark.parametrize("invalid", [
    {"minutes": -1}, {"minutes": True}, {"minutes": "20"}, {"minutes": 10**30}, {"type": " "},
    {"date": "2026-02-29"}, {"start": "25:00"}, {"notes": {}}, {"id": "private"},
])
def test_invalid_log(record_id, call, invalid):
    fields = {"date": "2026-12-14", "type": "walk", "minutes": 20}
    assert call("log", **(fields | invalid))["error"] == "invalid_input"
    assert call("read", section="completed")["entries"] == []
