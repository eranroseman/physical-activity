from pathlib import Path

import pytest


WEEK = "2026-W51"
PATH = f"weeks/{WEEK}.md"
CSV = {"file": "imports/activity.csv", "source": "watch"}


def apply(call, preview, decisions):
    return call("apply_import", **CSV, digest=preview["digest"],
                versions=preview["versions"], decisions=decisions)


def replay(call, ids):
    preview = call("preview", **CSV)
    assert [row["status"] for row in preview["rows"]] == ["repeated"] * len(ids)
    assert apply(call, preview, {}) == {
        "saved": {}, "repeated": {WEEK: ids}, "unresolved": {}, "failed": {},
    }


def test_partial_walk_replay(week45, record, call):
    walk = week45["walk"]
    version = call("read", path=PATH)["version"]
    call("correct", id=walk, fields={"start": "12:00"}, version=version)
    (record / CSV["file"]).write_text(
        "date,type,duration,start,source_id\n2026-12-16,walk,10,12:00,w1\n"
    )
    preview = call("preview", **CSV)
    row, = preview["rows"]
    assert row["status"] == "ambiguous" and row["matches"] == [walk]
    assert apply(call, preview, {})["unresolved"] == {WEEK: [2]}
    assert apply(call, preview, {"2": walk})["saved"] == {WEEK: [walk]}
    before = (record / PATH).read_bytes()
    replay(call, [walk])
    assert (record / PATH).read_bytes() == before
    assert call("outcomes", week="2026-W51")["counts"]["partial"] == 1
    assert call("outcomes", week=WEEK)["links"][week45["wednesday"]] == walk
    done = [e for e in call("read", path=PATH)["entries"] if e["kind"] == "completed"]
    assert len(done) == 3 and sum(e["minutes"] for e in done) == 45


@pytest.mark.parametrize("distinct", [False, True])
def test_overlapping_walk_decision_survives_replay(record, call, distinct):
    walk = call("log", date="2026-12-16", type="walk", minutes=20, start="12:00")["id"]
    (record / CSV["file"]).write_text("date,type,duration,start\n2026-12-16,Walk,20,12:01\n")
    preview = call("preview", **CSV)
    row, = preview["rows"]
    assert (row["status"], row["matches"]) == ("ambiguous", [walk])
    assert apply(call, preview, {})["unresolved"] == {WEEK: [2]}
    saved, = apply(call, preview, {"2": "new" if distinct else walk})["saved"][WEEK]
    assert (saved != walk) == distinct
    before = (record / PATH).read_bytes()
    replay(call, [saved])
    assert (record / PATH).read_bytes() == before
    assert [e["id"] for e in call("read", path=PATH)["entries"]] == ([walk, saved] if distinct else [walk])


def test_import_timing_boundaries_and_unknown_duration(record, call):
    walk = call("log", date="2026-12-16", type="walk", minutes=None, start="12:00")["id"]
    (record / CSV["file"]).write_text(
        "date,type,duration,start\n2026-12-16,walk,20,11:40\n"
        "2026-12-16,walk,20,11:40:01\n2026-12-16,walk,20,12:01\n"
    )
    preview = call("preview", **CSV)
    assert [(r["status"], r["matches"]) for r in preview["rows"]] == [
        ("new", []), ("ambiguous", [walk]), ("ambiguous", [walk]),
    ]
    assert apply(call, preview, {"4": walk})["saved"] == {WEEK: [walk]}
    assert call("read", path=PATH)["entries"][0]["minutes"] is None


def test_two_identical_walks(record, call):
    (record / CSV["file"]).write_text("date,type,duration\n" + "2026-12-16,walk,10\n" * 2)
    preview = call("preview", **CSV)
    assert [row["status"] for row in preview["rows"]] == ["ambiguous", "ambiguous"]
    ids = apply(call, preview, {"2": "new", "3": "new"})["saved"][WEEK]
    assert len(set(ids)) == 2
    replay(call, ids)
    assert len([e for e in call("read", path="weeks/2026-W51.md")["entries"] if e["kind"] == "completed"]) == 2


def test_dance_substitution(week45, record, call):
    dance = week45["dance"]
    version = call("read", path=PATH)["version"]
    call("decide", planned_id=week45["friday"], activity_id=dance,
         decision="substitute", confirmed=True, version=version)
    before = call("outcomes", week=WEEK)
    assert before["counts"]["fulfilled"] == 2
    example = Path(__file__).resolve().parents[1] / "examples/week/dance.csv"
    (record / CSV["file"]).write_bytes(example.read_bytes())
    preview = call("preview", **CSV)
    row, = preview["rows"]
    assert row["status"] == "ambiguous" and row["matches"] == [dance]
    assert apply(call, preview, {"2": dance})["saved"] == {WEEK: [dance]}
    replay(call, [dance])
    assert call("outcomes", week=WEEK) == before
    done = [e for e in call("read", path=PATH)["entries"] if e["kind"] == "completed"]
    assert len(done) == 3 and sum(e["minutes"] for e in done) == 45


def test_correct_then_replay_and_review_changed_id(record, call):
    file = record / CSV["file"]
    original = "date,type,duration,source_id\n2026-12-16,walk,27,w2\n"
    file.write_text(original)
    preview = call("preview", **CSV)
    assert preview["rows"][0]["status"] == "new"
    walk, = apply(call, preview, {"2": "new"})["saved"][WEEK]
    week = record / PATH
    week.write_text(week.read_text().replace("- minutes: 27", "- minutes: 30"))
    reflection = call("reflect", date="2026-12-16", activity_id=walk, text="Loved the park.")
    note = record / reflection["path"]
    corrected, text = week.read_bytes(), note.read_bytes()
    replay(call, [walk])
    file.write_text(original.replace(",27,", ",30,"))
    preview = call("preview", **CSV)
    row, = preview["rows"]
    assert row["status"] == "conflicting" and row["matches"] == [walk]
    assert apply(call, preview, {})["unresolved"] == {WEEK: [2]}
    assert (week.read_bytes(), note.read_bytes()) == (corrected, text)
    assert apply(call, preview, {"2": walk})["saved"] == {WEEK: [walk]}
    replay(call, [walk])
    file.write_text(original)
    replay(call, [walk])
    entry, = call("read", path=PATH)["entries"]
    assert entry["minutes"] == 30 and len(entry["provenance"]) == 2
    assert note.read_bytes() == text


def test_invalid_rows_and_normalized_replay(record, call):
    file = record / CSV["file"]
    file.write_text("date,type,start,intensity,notes,duration\n"
                    '2026-12-16,walk,12:00,easy,"Park, then\nhome",010\n'
                    "2026-12-17,walk,24:60,easy,,20\n"
                    "2026-12-31,walk,12:00,easy,,-3\n"
                    "2026-12-32,walk,12:00,easy,,10\n")
    preview = call("preview", **CSV)
    assert [(r["line"], r["status"]) for r in preview["rows"]] == [
        (2, "new"), (4, "invalid"), (5, "invalid"), (6, "invalid"),
    ]
    result = apply(call, preview, {"2": "new", "4": "new"})
    assert result["unresolved"] == {WEEK: [4], "2026-W53": [5], "unknown": [6]}
    entry, = call("read", path=PATH)["entries"]
    assert entry["notes"] == "Park, then\nhome" and entry["intensity"] == "easy"
    file.write_text('duration,notes,start,date,type,intensity\n10,"Park, then\nhome",12:00,2026-12-16, walk ,easy\n')
    replay(call, [entry["id"]])


def test_reject_changed_file_and_unprotected_paths(record, call):
    file = record / CSV["file"]
    file.write_text("date,type,duration\n2026-12-16,walk,10\n")
    preview = call("preview", **CSV)
    file.write_text(file.read_text().replace("10", "15"))
    assert apply(call, preview, {"2": "new"}) == {"error": "conflict", "path": CSV["file"], "line": 1}
    for path in [str(file), "weeks/activity.csv", "imports/../weeks/activity.csv"]:
        assert "error" in call("preview", file=path, source="watch")
    file.write_text("date,type,notes\n2026-12-16,walk,private\n")
    assert call("preview", **CSV) == {"error": "invalid_csv", "path": CSV["file"], "line": 1}
    (record / "imports/link.csv").symlink_to(file)
    assert call("preview", file="imports/link.csv", source="watch") == {"error": "unsafe_workspace"}
    assert not list((record / "weeks").iterdir())


def test_retry_failed_second_week(record, call):
    (record / CSV["file"]).write_text(
        "date,type,duration,source_id\n2026-12-16,walk,10,x\n2026-12-21,swim,20,y\n"
    )
    preview = call("preview", **CSV)
    second = record / "weeks/2026-W52.md"
    note = "### My notes\nWalked to the café.\n"
    second.write_text(note)
    result = apply(call, preview, {"2": "new", "3": "new"})
    assert result["saved"].keys() == {WEEK}
    assert result["failed"]["2026-W52"]["error"] == "conflict"
    assert second.read_text() == note
    retry = call("preview", **CSV)
    assert [r["status"] for r in retry["rows"]] == ["repeated", "new"]
    confirmed = apply(call, retry, {"3": "new"})
    assert confirmed["saved"].keys() == {"2026-W52"}
    assert confirmed["repeated"] == result["saved"]
    assert second.read_text().startswith(note)
    assert len(call("read", path=PATH)["entries"]) == 1


def test_stale_cross_week_source_id(record, call):
    file = record / CSV["file"]
    first = "date,type,duration,source_id\n2026-12-16,walk,10,w3\n"
    second = first.replace("12-16", "12-21")
    file.write_text(second)
    preview = call("preview", **CSV)
    file.write_text(first)
    walk, = apply(call, call("preview", **CSV), {"2": "new"})["saved"][WEEK]
    file.write_text(second)
    stale = apply(call, preview, {"2": "new"})
    assert not stale["saved"] and stale["failed"]
    review = call("preview", **CSV)
    assert review["rows"][0]["status"] == "conflicting"
    assert apply(call, review, {"2": walk})["saved"] == {WEEK: [walk]}
    replay(call, [walk])
    assert not (record / "weeks/2026-W52.md").exists()


def test_removed_cross_week_match_does_not_block_unrelated_week(record, call):
    file = record / CSV["file"]
    header = "date,type,duration,source_id\n"
    file.write_text(header + "2026-12-16,walk,10,w3\n")
    walk, = apply(call, call("preview", **CSV), {"2": "new"})["saved"][WEEK]
    file.write_text(header + "2026-12-21,walk,10,w3\n2026-12-28,swim,20,s4\n")
    preview = call("preview", **CSV)
    assert preview["rows"][0]["matches"] == [walk]

    original = record / PATH
    edit = original.read_text().partition("- provenance:")[0]
    original.write_text(edit)
    fresh_outing = apply(call, preview, {"2": "new"})
    assert fresh_outing["failed"]["2026-W52"]["path"] == PATH
    result = apply(call, preview, {"2": walk, "3": "new"})
    assert result["failed"] == {WEEK: {"error": "conflict", "path": PATH, "line": 1}}
    assert result["saved"].keys() == {"2026-W53"}
    assert original.read_text() == edit
    assert not (record / "weeks/2026-W52.md").exists()


def test_duplicate_source_id_in_one_file(record, call):
    (record / CSV["file"]).write_text("date,type,duration,source_id\n" + "2026-12-16,walk,10,w4\n" * 2)
    preview = call("preview", **CSV)
    assert [r["status"] for r in preview["rows"]] == ["new", "repeated"]
    (record / PATH).write_text("An unrelated edit\n")
    stale = apply(call, preview, {"2": "new"})
    assert stale["failed"] and not stale["saved"] and not stale["repeated"]
    result = apply(call, call("preview", **CSV), {"2": "new", "3": "new"})
    walk, = result["saved"][WEEK]
    assert result["repeated"] == {WEEK: [walk]}
    replay(call, [walk, walk])
    assert len(call("read", path=PATH)["entries"]) == 1


def test_second_week_write_error_does_not_claim_saved_ids(record, call, root, monkeypatch):
    import imports

    (record / CSV["file"]).write_text(
        "date,type,duration,source_id\n2026-12-16,walk,10,x\n" + "2026-12-21,swim,20,y\n" * 2
    )
    preview = call("preview", **CSV)
    save = imports.record.save

    def fail_second_week(root, document, expected):
        if document.path == "weeks/2026-W52.md":
            raise OSError
        return save(root, document, expected)

    monkeypatch.setattr(imports.record, "save", fail_second_week)
    result = imports.apply_import(root, **CSV, digest=preview["digest"], versions=preview["versions"],
                                  decisions={"2": "new", "3": "new"})
    assert result["saved"].keys() == {WEEK}
    assert not result["repeated"] and result["failed"].keys() == {"2026-W52"}
    assert not (record / "weeks/2026-W52.md").exists()
    retry = apply(call, call("preview", **CSV), {"3": "new"})
    assert retry["saved"].keys() == {"2026-W52"}
    assert retry["repeated"] == result["saved"] | retry["saved"]
