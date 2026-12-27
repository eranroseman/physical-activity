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
    entries = call("read", section="completed")["entries"]
    assert [e["id"] for e in entries] == [first["id"], second["id"]]
    assert [e["minutes"] for e in entries] == [None, None]


@pytest.mark.parametrize("invalid", [
    {"minutes": -1}, {"minutes": True}, {"minutes": "20"}, {"minutes": 10**30}, {"type": " "},
    {"date": "2026-02-29"}, {"start": "25:00"}, {"notes": {}}, {"id": "private"},
])
def test_invalid_log(record_id, call, invalid):
    fields = {"date": "2026-12-14", "type": "walk", "minutes": 20}
    assert call("log", **(fields | invalid)) == {"error": "invalid_input"}
    assert call("read", section="completed")["entries"] == []
