from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import random
import subprocess
import sys
from uuid import UUID

import pytest

import entries
import fields as fields_module
import record as record_module


UNKNOWN = "a-00000000-0000-4000-8000-000000000000"
SECTIONS = ("completed", "planned", "reflections", "reviews", "sources", "declined")


def rows(call, section, **dates):
    return call("read", section=section, **dates)["entries"]


@pytest.fixture
def linked(call, record_id):
    """A walk with every kind of linked fact. The commands that save these come later."""
    walk = call("log", date="2026-12-14", type="walk", minutes=20)["id"]
    swim = call("log", date="2026-12-15", type="swim", minutes=30)["id"]
    call("reflect", date="2026-12-20", text="Good.", activity_id=walk)
    with record_module.writing(record_id) as db:
        for key in ("p-1", "p-2"):
            db.execute(
                "INSERT INTO planned (id, week, type, intensity, minutes, schedule, fallback)"
                " VALUES (?, '2026-W51', 'walk', 'easy', 20, 'after lunch', ?)",
                (key, json.dumps({"condition": "rain", "type": "yoga", "minutes": 10})),
            )
        db.execute("INSERT INTO links VALUES ('p-1', ?, 'attempt', NULL)", (walk,))
        db.execute("INSERT INTO links VALUES ('p-2', ?, NULL, ?)", (swim, "0" * 64))
        db.execute("INSERT INTO declined VALUES ('d-1', 'p-2', ?)", (walk,))
        db.execute("INSERT INTO sources VALUES ('i-1', ?, 'watch', NULL, ?, 1)", (walk, "f" * 64))
    return walk, swim


def test_everything_saved_can_be_read(call, record_id):
    walk = call("log", date="2026-12-14", type="walk", minutes=None, notes="Café\nriver")
    call("reflect", date="2026-12-14", text="I liked the view.", activity_id=walk["id"])
    call("update", section="profile", version=call("read", section="profile")["version"],
         fields={"motivation": "Friends", "equipment": None})
    overview = call("read")
    assert overview["completed"] == {"count": 1, "first": "2026-12-14", "last": "2026-12-14"}
    assert overview["profile"] == ["equipment", "motivation"]
    entry, = rows(call, "completed")
    assert entry["notes"] == "Café\nriver" and entry["minutes"] is None
    assert len(entry["reflections"]) == 1
    assert rows(call, "completed", start="2026-12-15") == []


def test_correction_replaces_the_old_value(call, record, record_id):
    walk = call("log", date="2026-12-14", type="walk", minutes=20, notes="SECRETNOTE")
    assert b"SECRETNOTE" in (record / "record.db").read_bytes()
    saved = call("correct", id=walk["id"], version=walk["version"], fields={"minutes": 25, "notes": "ok"})
    assert call("correct", id=walk["id"], version=walk["version"], fields={"minutes": 5})["error"] == "conflict"
    entry, = rows(call, "completed")
    assert (entry["minutes"], entry["version"]) == (25, saved["version"])
    assert b"SECRETNOTE" not in (record / "record.db").read_bytes()


def test_remove_needs_confirmation_and_keeps_the_reflection(call, record_id):
    walk = call("log", date="2026-12-14", type="walk", minutes=20)
    call("reflect", date="2026-12-14", text="Good.", activity_id=walk["id"])
    version = rows(call, "completed")[0]["version"]
    assert version == walk["version"]
    assert call("remove", id=walk["id"], version=version)["error"] == "unconfirmed"
    assert call("remove", id=walk["id"], version=version, confirmed="yes")["error"] == "invalid_input"
    assert call("remove", id=walk["id"], version="0" * 64, confirmed=True)["error"] == "conflict"
    assert len(rows(call, "completed")) == 1
    assert call("remove", id=walk["id"], version=version, confirmed=True) == {"removed": walk["id"]}
    reflection, = rows(call, "reflections")
    assert reflection["text"] == "Good." and "activity_id" not in reflection


def test_correct_and_remove_a_reflection(call, record_id):
    walk = call("log", date="2026-12-14", type="walk", minutes=20)
    saved = call("reflect", date="2026-12-14", text="Goood.", activity_id=walk["id"])
    text = call("correct", id=saved["id"], version=saved["version"], fields={"text": "Good."})
    entry, = rows(call, "reflections")
    assert entry == {"id": saved["id"], "date": "2026-12-14", "text": "Good.",
                     "activity_id": walk["id"], "version": text["version"]}
    stale = call("correct", id=saved["id"], version=saved["version"], fields={"text": "Bad."})
    assert stale["error"] == "conflict"
    for fields in ({"activity_id": UNKNOWN}, {"text": None}, {"text": " "}, {"notes": "x"}):
        result = call("correct", id=saved["id"], version=text["version"], fields=fields)
        assert result["error"] == "invalid_input"
    unlinked = call("correct", id=saved["id"], version=text["version"], fields={"activity_id": None})
    assert "reflections" not in rows(call, "completed")[0]
    moved = call("correct", id=saved["id"], version=unlinked["version"], fields={"date": "2026-12-13"})
    assert rows(call, "reflections") == [
        {"id": saved["id"], "date": "2026-12-13", "text": "Good.", "version": moved["version"]}
    ]
    call("remove", id=saved["id"], version=moved["version"], confirmed=True)
    assert rows(call, "reflections") == []
    assert len(rows(call, "completed")) == 1


def test_correct_and_remove_a_review(call, record_id):
    saved = call("review", week="2026-W51", answers={"helped": "Old", "barrier": "Rain", "next": None},
                 complete=True, version="new")
    changed = call("correct", id=saved["id"], version=saved["version"],
                   fields={"answers": {"helped": "New", "barrier": None}})
    assert rows(call, "reviews") == [{"id": saved["id"], "week": "2026-W51", "complete": True,
                                     "answers": {"helped": "New", "next": None}, "version": changed["version"]}]
    for fields in ({"answers": {}}, {"answers": []}, {"week": "2026-W52"}):
        result = call("correct", id=saved["id"], version=changed["version"], fields=fields)
        assert result["error"] == "invalid_input"
    call("remove", id=saved["id"], version=changed["version"], confirmed=True)
    assert rows(call, "reviews") == []


def test_stale_review_cannot_be_corrected(call, record_id):
    def refused(stale):
        change = {"id": stale["id"], "version": stale["version"]}
        assert call("correct", **change, fields={"answers": {"helped": "Cat"}})["error"] == "conflict"
        assert call("remove", **change, confirmed=True)["error"] == "conflict"

    first = call("review", week="2026-W51", answers={"helped": "Company"}, complete=False, version="new")
    finished = call("review", week="2026-W51", answers={}, complete=True, version=first["version"])
    refused(first)  # Only `complete` changed.
    reworded = call("correct", id=first["id"], version=finished["version"], fields={"answers": {"helped": "Dog"}})
    refused(finished)  # Only the answers changed.
    review, = rows(call, "reviews")
    assert (review["answers"], review["version"]) == ({"helped": "Dog"}, reworded["version"])


@pytest.mark.parametrize("value", [float("nan"), float("inf"), {"nested": [float("-inf")]}])
def test_answers_that_are_not_json_are_refused(call, record_id, value):
    week = {"week": "2026-W51", "complete": True}
    result = call("review", **week, answers={"helped": value}, version="new")
    assert result == {"error": "invalid_input", "field": "answers"}
    assert rows(call, "reviews") == []
    saved = call("review", **week, answers={"helped": "Company"}, version="new")
    change = {"id": saved["id"], "version": saved["version"], "fields": {"answers": {"helped": value}}}
    assert call("correct", **change) == {"error": "invalid_input", "field": "answers"}
    review, = rows(call, "reviews")
    assert (review["answers"], review["version"]) == ({"helped": "Company"}, saved["version"])


def test_entries_come_back_in_date_order(call, record_id):
    for day in ("2026-12-16", "2026-12-14", "2026-12-15"):
        call("log", date=day, type="walk", minutes=20)
        call("reflect", date=day, text="Good.")
    for week in ("2026-W52", "2026-W51"):
        call("review", week=week, answers={"helped": week}, complete=True, version="new")
    for section in ("completed", "reflections"):
        assert [e["date"] for e in rows(call, section)] == ["2026-12-14", "2026-12-15", "2026-12-16"]
    assert [(e["week"], e["answers"]["helped"]) for e in rows(call, "reviews")] == [
        ("2026-W51", "2026-W51"), ("2026-W52", "2026-W52")]


def test_corrected_and_removed_text_leaves_the_file(record_id, monkeypatch):
    """SQLite leaves copies behind when it rebalances a table. This seed left one after seven writes."""
    rng = random.Random(147)
    monkeypatch.setattr(fields_module, "uuid4", lambda: UUID(int=rng.getrandbits(128)))

    def note(number):
        return f"note{number:03d} walk " * rng.randint(1, 40)

    live, erased = {}, []
    with record_module.writing(record_id) as db:
        for number in range(80):
            key = fields_module.new_id("a")
            live[key] = number
            db.execute("INSERT INTO completed (id, date, type, notes) VALUES (?, '2026-12-14', 'walk', ?)",
                       (key, note(number)))
    for number in range(80, 92):
        key = rng.choice(sorted(live))
        erased.append(f"note{live.pop(key):03d}".encode())
        with record_module.reading() as db:
            entry = {"record_id": record_id, "id": key, "version": entries.load(db, key)["version"]}
        if rng.random() < 0.6:
            entries.correct(**entry, fields={"notes": note(number)})
            live[key] = number
        else:
            entries.remove(**entry, confirmed=True)
        saved = record_module.database().read_bytes()
        assert [text for text in erased if text in saved] == []


def test_review_answers_merge(call, record_id):
    week = {"week": "2026-W51"}
    first = call("review", **week, answers={"helped": "Company"}, complete=False, version="new")
    more = {"answers": {"barrier": "Rain"}, "complete": True}
    assert call("review", **week, **more, version="new")["error"] == "conflict"
    second = call("review", **week, **more, version=first["version"])
    assert second["id"] == first["id"]
    assert call("review", **week, **more, version=first["version"])["error"] == "conflict"
    review, = rows(call, "reviews")
    assert review["answers"] == {"helped": "Company", "barrier": "Rain"} and review["complete"] is True
    assert review["version"] == second["version"]
    assert call("review", week="2026-W52", answers={}, complete=True, version=second["version"])["error"] == "conflict"


@pytest.mark.parametrize("invalid", [
    {"answers": []}, {"answers": {" ": "x"}}, {"complete": 1}, {"week": "2026-W54"}, {"week": "../preferences"},
    {"version": None},
])
def test_invalid_review(call, record_id, invalid):
    fields = {"week": "2026-W51", "answers": {}, "complete": True, "version": "new"}
    assert call("review", **(fields | invalid))["error"] == "invalid_input"
    assert rows(call, "reviews") == []


def test_unknown_id(call, record_id):
    for key in (UNKNOWN, "review/2026-W51", ""):
        assert call("correct", id=key, version="x", fields={"minutes": 5}) == {"error": "not_found"}
        assert call("remove", id=key, version="x", confirmed=True) == {"error": "not_found"}
    assert call("remove", id=["a"], version="x", confirmed=True) == {"error": "invalid_input", "field": "id"}
    with record_module.reading() as db, pytest.raises(record_module.RecordError) as error:
        entries.load(db, UNKNOWN)
    assert error.value.response == {"error": "not_found"}


def test_required_details_stay_and_optional_ones_can_be_cleared(call, record_id):
    walk = call("log", date="2026-12-14", type="walk", minutes=20, notes="x", start="09:00", intensity="easy")
    for fields in ({"date": None}, {"type": None}, {"minutes": -1}, {"minutes": 10**30}, {"id": "a-1"}, {}, []):
        assert call("correct", id=walk["id"], version=walk["version"], fields=fields)["error"] == "invalid_input"
    saved = call("correct", id=walk["id"], version=walk["version"],
                 fields={"notes": None, "start": None, "intensity": None, "minutes": None})
    assert rows(call, "completed") == [
        {"id": walk["id"], "date": "2026-12-14", "type": "walk", "minutes": None, "version": saved["version"]}
    ]


def test_clear_an_answer(call, record_id):
    empty = call("read", section="profile")["version"]
    saved = call("update", section="profile", version=empty, fields={"motivation": "Friends", "equipment": None})
    for request in ({"clear": ["goal"]}, {"clear": "equipment"}, {"clear": []},
                    {"clear": ["equipment"], "fields": {"equipment": "Boots"}}):
        assert call("update", section="profile", version=saved["version"], **request)["error"] == "invalid_input"
    cleared = call("update", section="profile", version=saved["version"], clear=["equipment"])
    assert call("read", section="profile") == {"fields": {"motivation": "Friends"}, "version": cleared["version"]}


def test_clearing_the_goal_needs_confirmation(call, record_id):
    version = call("read", section="goals")["version"]
    saved = call("update", section="goals", version=version, fields={"goal": "Hike"}, confirmed=True)
    clear = {"section": "goals", "version": saved["version"], "clear": ["goal"]}
    assert call("update", **clear)["error"] == "unconfirmed"
    assert call("read")["goals"] == ["goal"]
    call("update", **clear, confirmed=True)
    assert call("read")["goals"] == []


def test_reading_without_a_record(call, record):
    none = {"count": 0, "first": None, "last": None}
    assert call("read") == {"profile": [], "preferences": [], "goals": [], "reminders": {"count": 0},
                            **dict.fromkeys(SECTIONS, none)}
    for section in SECTIONS:
        assert call("read", section=section) == {"entries": []}
    assert call("read", section="goals")["fields"] == {}
    assert not record.exists()


def test_linked_facts_are_shown(call, linked):
    walk, swim = linked
    first, second = rows(call, "completed")
    reflection, = rows(call, "reflections")
    assert (first["planned_id"], first["basis"]) == ("p-1", "attempt")
    assert "substitution" not in first
    assert (first["sources"], first["declined"], first["reflections"]) == (["i-1"], ["d-1"], [reflection["id"]])
    assert (second["planned_id"], second["substitution"]) == ("p-2", True)
    assert not second.keys() & {"basis", "sources", "declined", "reflections"}
    source, = rows(call, "sources")
    assert source == {"id": "i-1", "activity_id": walk, "source": "watch", "fingerprint": "f" * 64,
                      "occurrence": 1, "version": source["version"]}
    pair, = rows(call, "declined")
    assert pair == {"id": "d-1", "planned_id": "p-2", "activity_id": walk, "version": pair["version"]}
    planned = rows(call, "planned")[0]
    assert planned["fallback"] == {"condition": "rain", "type": "yoga", "minutes": 10}
    assert (planned["week"], planned["added"], planned["skipped"]) == ("2026-W51", False, False)
    assert "date" not in planned


def test_version_covers_the_link_but_not_reflections(call, linked, record_id):
    walk, swim = linked
    before, substitute = (entry["version"] for entry in rows(call, "completed"))
    call("reflect", date="2026-12-14", text="Again.", activity_id=walk)
    assert rows(call, "completed")[0]["version"] == before
    with record_module.writing(record_id) as db:
        db.execute("DELETE FROM links WHERE activity_id = ?", (walk,))
        db.execute("UPDATE links SET approved = ? WHERE activity_id = ?", ("1" * 64, swim))
    unlinked, approved_again = rows(call, "completed")
    assert unlinked["version"] != before and approved_again["version"] != substitute


@pytest.mark.parametrize("section", ["planned", "completed"])
def test_stale_removal_preserves_a_new_decline(call, week45, section):
    pair = {"planned_id": week45["friday"], "activity_id": week45["dance"]}
    key = pair["planned_id" if section == "planned" else "activity_id"]

    def current():
        return next(entry for entry in rows(call, section) if entry["id"] == key)

    before = current()
    week = "2026-W51"
    versions = {week: call("week", week=week)["version"]}
    assert call("decide", decision="decline", versions=versions, **pair)["id"] == pair["planned_id"]
    assert call("remove", id=key, version=before["version"], confirmed=True) == {"error": "conflict"}
    assert call("outcomes", week=week)["declined"] == [pair]
    assert call("remove", id=key, version=current()["version"], confirmed=True) == {"removed": key}
    assert rows(call, "declined") == []


def test_stale_removal_preserves_a_new_import_match(call, record_id, root):
    walk = call("log", date="2026-12-14", type="walk", minutes=20)
    (root / "walk.csv").write_text("date,type,duration\n2026-12-14,walk,20\n", encoding="utf-8")
    csv = {"file": "walk.csv", "source": "watch"}
    offer = call("preview", **csv)
    assert call("apply_import", **csv, version=offer["version"], decisions={"2": walk["id"]})["saved"]
    assert call("remove", id=walk["id"], version=walk["version"], confirmed=True) == {"error": "conflict"}
    assert call("preview", **csv)["rows"][0]["status"] == "repeated"
    current, = rows(call, "completed")
    assert call("remove", id=walk["id"], version=current["version"], confirmed=True) == {"removed": walk["id"]}
    assert rows(call, "sources") == []


def test_removing_an_activity_removes_its_sources_and_pairs(call, linked):
    walk, swim = linked
    version = rows(call, "completed")[0]["version"]
    call("remove", id=walk, version=version, confirmed=True)
    assert rows(call, "sources") == rows(call, "declined") == []
    assert [e["id"] for e in rows(call, "completed")] == [swim]
    assert len(rows(call, "planned")) == 2
    assert len(rows(call, "reflections")) == 1


@pytest.mark.parametrize("section", ["sources", "declined"])
def test_source_or_declined_pair_can_be_removed_but_not_corrected(call, linked, section):
    entry, = rows(call, section)
    change = {"id": entry["id"], "version": entry["version"]}
    result = call("correct", **change, fields={"activity_id": linked[1]})
    assert result == {"error": "invalid_input", "unknown_field": True}
    before = rows(call, "completed")[0]
    assert call("remove", **change, confirmed=True) == {"removed": entry["id"]}
    assert rows(call, section) == []
    del before[section]
    after = rows(call, "completed")[0]
    assert after.pop("version") != before.pop("version")
    assert after == before


def test_dates_filter_every_dated_section(call, linked):
    call("review", week="2026-W51", answers={}, complete=True, version="new")

    def found(start, end):
        return {name for name in SECTIONS if rows(call, name, start=start, end=end)}

    assert found("2026-12-14", "2026-12-14") == {"completed", "planned", "reviews", "sources", "declined"}
    # The reflection is dated the 20th. Sources and pairs follow the walk on the 14th.
    assert found("2026-12-16", "2026-12-20") == {"planned", "reflections", "reviews"}
    assert found("2026-12-20", None) == {"planned", "reflections", "reviews"}
    assert found("2026-12-21", None) == found(None, "2026-12-13") == set()
    overview = call("read")
    assert overview["completed"] == {"count": 2, "first": "2026-12-14", "last": "2026-12-15"}
    assert overview["reviews"] == {"count": 1, "first": "2026-12-14", "last": "2026-12-20"}
    assert overview["sources"] == {"count": 1, "first": "2026-12-14", "last": "2026-12-14"}


@pytest.mark.parametrize("request_fields", [
    {"section": "meta"}, {"section": ["completed"]}, {"section": "completed", "start": "14 December"},
    {"section": "completed", "end": 5}, {"section": "profile", "start": "2026-12-14"}, {"start": "2026-12-14"},
])
def test_invalid_read(call, record_id, request_fields):
    assert call("read", **request_fields)["error"] == "invalid_input"


def test_opting_out_deletes_postponed_daily_reminders(call, record_id):
    later = "2026-12-15T17:00:00-06:00"

    def fill():
        with record_module.writing(record_id) as db:
            db.execute("DELETE FROM reminders")
            db.executemany("INSERT INTO reminders VALUES (?, NULL, ?, ?, ?)", [
                ("daily/sent", 1, None, later), ("daily/postponed", 0, later, later),
                ("daily/reserved", 0, None, later), ("review/2026-W50", 0, later, None),
                ("review/2026-W51", 0, None, later),
            ])

    def left():
        with record_module.reading() as db:
            return db.execute("SELECT id, reserved_until FROM reminders ORDER BY id").fetchall()

    def update(**request):
        version = call("read", section="preferences")["version"]
        assert "version" in call("update", section="preferences", version=version, **request)

    kept = [("daily/sent", None), ("review/2026-W50", None), ("review/2026-W51", later)]
    fill()
    update(fields={"daily_reminders": True})  # On again after being off.
    assert left() == kept
    fill()
    update(fields={"daily_reminders": True})  # Already on.
    update(fields={"reminder_time": "09:00"})
    assert len(left()) == call("read")["reminders"]["count"] == 5
    update(fields={"daily_reminders": False})
    assert left() == kept
    update(fields={"daily_reminders": True})
    fill()
    update(clear=["daily_reminders"])  # Unanswered means off.
    assert left() == kept


def test_request_encoding_keeps_the_text(call, record_id):
    request = json.dumps({"record_id": record_id, "date": "2026-12-14", "type": "walk", "minutes": 20,
                          "notes": "Café"}, ensure_ascii=False)
    result = subprocess.run(
        [sys.executable, "-B", Path(record_module.__file__).with_name("cli.py"), "log"],
        input=b"\xef\xbb\xbf" + request.encode(), capture_output=True,
        env=os.environ | {"PYTHONIOENCODING": "cp1252"},
    )
    assert result.returncode == 0, result.stdout
    with record_module.reading() as db:
        assert db.execute("SELECT notes FROM completed").fetchall() == [("Café",)]


def test_concurrent_logs_are_all_saved(call, record_id):
    with ThreadPoolExecutor(8) as pool:
        receipts = list(pool.map(
            lambda _: call("log", date="2026-12-14", type="walk", minutes=20), range(8)
        ))
    saved = rows(call, "completed")
    assert len(saved) == 8
    assert {e["id"] for e in saved} == {r["id"] for r in receipts}
