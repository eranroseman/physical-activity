from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

import pytest


WEEK = "2026-W51"
PATH = f"weeks/{WEEK}.md"
CSV = {"file": "imports/activity.csv", "source": "watch"}


def apply(call, preview, decisions):
    return call("apply_import", **CSV, review=preview["review"], decisions=decisions)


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


@pytest.mark.parametrize("distinct", [False, True])
def test_overlapping_csv_rows_can_be_one_or_two_outings(record, call, distinct):
    (record / CSV["file"]).write_text(
        "date,type,duration,start,source_id\n2026-12-16,walk,20,12:00,x\n"
        "2026-12-16,Walk,19,12:01,y\n"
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
    entries = call("read", path=PATH)["entries"]
    assert [e["minutes"] for e in entries] == ([20, 19] if distinct else [20])


@pytest.mark.parametrize("saved_first", [True, False])
def test_match_across_midnight_preserves_original_week(record, call, saved_first):
    sunday = ("2026-12-20", "23:58", 20)
    monday = ("2026-12-21", "00:01", 17)
    (date, start, minutes), (day, time, duration) = (sunday, monday) if saved_first else (monday, sunday)
    saved = call("log", date=date, start=start, type="walk", minutes=minutes, notes="My notes")
    walk = saved["id"]
    week = Path(saved["path"]).stem
    (record / CSV["file"]).write_text(f"date,type,start,duration\n{day},walk,{time},{duration}\n")
    review = call("preview", **CSV)
    row, = review["rows"]
    assert (row["status"], row["matches"]) == ("ambiguous", [walk])
    assert apply(call, review, {"2": walk})["saved"] == {week: [walk]}
    before = (record / saved["path"]).read_bytes()
    assert apply(call, call("preview", **CSV), {})["repeated"] == {week: [walk]}
    assert (record / saved["path"]).read_bytes() == before
    assert list((record / "weeks").iterdir()) == [record / saved["path"]]
    entry, = call("read", path=saved["path"])["entries"]
    assert (entry["id"], entry["date"], entry["minutes"], entry["notes"]) == (walk, date, minutes, "My notes")


def test_import_timing_boundaries_and_unknown_duration(record, call):
    walk = call("log", date="2026-12-16", type="walk", minutes=None, start="12:00")["id"]
    (record / CSV["file"]).write_text(
        "date,type,duration,start\n2026-12-16,walk,20,11:40\n"
        "2026-12-16,walk,20,11:40:01\n2026-12-16,walk,20,12:01\n"
        "2026-12-17,walk,10,00:00\n"
    )
    preview = call("preview", **CSV)
    assert [(r["status"], r["matches"]) for r in preview["rows"]] == [
        ("ambiguous", []), ("ambiguous", [walk]), ("ambiguous", [walk]), ("new", []),
    ]
    assert [r.get("overlaps", []) for r in preview["rows"]] == [[3], [2], [], []]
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


def test_corrected_first_line_is_still_a_candidate_for_the_second(record, call):
    (record / CSV["file"]).write_text("date,type,duration,start\n" + "2026-12-16,walk,10,12:00\n" * 2)
    walk, = apply(call, call("preview", **CSV), {"2": "new"})["saved"][WEEK]
    version = call("read", path=PATH)["version"]
    call("correct", id=walk, fields={"start": "13:00"}, version=version)
    review = call("preview", **CSV)
    second = review["rows"][1]
    assert (second["status"], second["matches"]) == ("ambiguous", [walk])
    assert apply(call, review, {"3": walk})["saved"] == {WEEK: [walk]}
    replay(call, [walk, walk])
    activity, = call("read", path=PATH)["entries"]
    assert activity["start"] == "13:00"


def test_dance_substitution(week45, record, call):
    dance = week45["dance"]
    version = call("read", path=PATH)["version"]
    call("decide", planned_id=week45["friday"], activity_id=dance,
         decision="substitute", confirmed=True, versions={PATH: version})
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


@pytest.mark.parametrize("new", [True, False])
def test_removed_cross_week_match_does_not_block_unrelated_week(record, call, new):
    file = record / CSV["file"]
    header = "date,type,duration,source_id\n"
    file.write_text(header + "2026-12-16,walk,10,w3\n")
    walk, = apply(call, call("preview", **CSV), {"2": "new"})["saved"][WEEK]
    file.write_text(header + "2026-12-21,walk,10,w3\n2026-12-28,swim,20,s4\n")
    preview = call("preview", **CSV)
    assert preview["rows"][0]["matches"] == [walk]
    review = preview["review"]
    assert set(review) == {"digest", "versions", "lines"}
    assert review["versions"] == {PATH: call("read", path=PATH)["version"],
                                  "weeks/2026-W52.md": "missing", "weeks/2026-W53.md": "missing"}
    assert review["lines"]["2"] == {"path": "weeks/2026-W52.md", "matches": {walk: PATH}}
    assert review["lines"]["3"] == {"path": "weeks/2026-W53.md", "matches": {}}

    original = record / PATH
    edit = original.read_text().partition("- provenance:")[0]
    original.write_text(edit)
    result = apply(call, preview, {"2": "new" if new else walk, "3": "new"})
    target = "2026-W52" if new else WEEK
    assert result["failed"] == {target: {"error": "conflict", "path": PATH, "line": 1}}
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


def test_conflicting_variants_can_both_match_a_manual_activity(record, call):
    walk = call("log", date="2026-12-16", type="walk", minutes=21, start="12:00")["id"]
    (record / CSV["file"]).write_text(
        "date,type,duration,start,source_id\n2026-12-16,walk,20,12:00,w\n"
        "2026-12-16,walk,19,12:01,w\n"
    )
    review = call("preview", **CSV)
    assert [(r["status"], r["matches"]) for r in review["rows"]] == [("conflicting", [walk])] * 2
    assert apply(call, review, {"2": walk, "3": walk})["saved"] == {WEEK: [walk]}
    replay(call, [walk, walk])
    activity, = call("read", path=PATH)["entries"]
    assert activity["minutes"] == 21 and len(activity["provenance"]) == 2


@pytest.mark.parametrize("adding", [True, False])
def test_cross_week_source_change_during_apply_blocks_only_affected_week(
        record, record_id, root, call, monkeypatch, adding):
    import imports

    file = record / CSV["file"]
    header = "date,type,duration,source_id\n"
    file.write_text(header + "2026-12-16,walk,10,w\n")
    apply(call, call("preview", **CSV), {"2": "new"})
    week = record / PATH
    with_source = week.read_text()
    without_source = with_source.partition("- provenance:")[0]
    week.write_text(without_source if adding else with_source)
    file.write_text(header + "2026-12-21,walk,15,w\n2026-12-28,swim,20,s\n")
    review = call("preview", **CSV)
    save = imports.storage.save

    def edit_other_week(root, document, expected, **kwargs):
        if document.path == "weeks/2026-W52.md":
            week.write_text(with_source if adding else without_source)
        return save(root, document, expected, **kwargs)

    monkeypatch.setattr(imports.storage, "save", edit_other_week)
    result = imports.apply_import(root, record_id=record_id, **CSV, review=review["review"],
                                  decisions={"2": "new", "3": "new"})
    assert result["failed"] == {"2026-W52": {"error": "conflict", "path": PATH, "line": 1}}
    assert result["saved"].keys() == {"2026-W53"}
    assert not (record / "weeks/2026-W52.md").exists()
    assert week.read_text() == (with_source if adding else without_source)


def test_changed_week_revalidated_during_batch(record, record_id, root, call, monkeypatch):
    import imports

    manual = call("log", date="2026-12-16", type="walk", minutes=10)
    (record / CSV["file"]).write_text("date,type,duration\n2026-12-21,walk,15\n2026-12-28,swim,20\n")
    review = call("preview", **CSV)
    save = imports.storage.save

    def reuse_pending_id(root, document, expected, **kwargs):
        if document.path == "weeks/2026-W53.md":
            week = record / PATH
            week.write_text(week.read_text().replace(manual["id"], document.entries[0]["id"]))
        return save(root, document, expected, **kwargs)

    monkeypatch.setattr(imports.storage, "save", reuse_pending_id)
    result = imports.apply_import(root, record_id=record_id, **CSV, review=review["review"],
                                  decisions={"2": "new", "3": "new"})
    assert result["saved"].keys() == {"2026-W52"}
    assert result["failed"]["2026-W53"]["error"] == "invalid_record"
    assert not (record / "weeks/2026-W53.md").exists()


def test_changed_csv_during_apply_is_not_saved(record, record_id, root, monkeypatch):
    import imports

    file = record / CSV["file"]
    file.write_text("date,type,duration\n2026-12-21,walk,15\n")
    review = imports.preview(root, **CSV)
    save = imports.storage.save

    def change_source(root, document, expected, **kwargs):
        file.write_text("date,type,duration\n2026-12-21,walk,25\n")
        return save(root, document, expected, **kwargs)

    monkeypatch.setattr(imports.storage, "save", change_source)
    result = imports.apply_import(root, record_id=record_id, **CSV, review=review["review"],
                                  decisions={"2": "new"})
    assert result["failed"] == {"2026-W52": {"error": "conflict", "path": CSV["file"], "line": 1}}
    assert not list((record / "weeks").iterdir())


@pytest.mark.parametrize("edit", [False, True])
def test_batch_parse_count_scales_with_weeks(record, record_id, root, monkeypatch, edit):
    import imports

    count = 12
    dates = [date(2026, 1, 5) + timedelta(weeks=i) for i in range(count)]
    (record / CSV["file"]).write_text("date,type,duration\n" + "".join(f"{day},walk,10\n" for day in dates))
    review = imports.preview(root, **CSV)
    parse = imports.storage._parse
    read_bytes = imports.storage._bytes
    parses = 0
    prior_reads = 0

    def count_week_reads(target):
        nonlocal prior_reads
        if target.is_file() and target.name.startswith("2026-"):
            prior_reads += 1
        return read_bytes(target)

    def count_parses(path, data):
        nonlocal parses
        parses += 1
        if edit and path == "weeks/2026-W13.md" and data:
            (record / "weeks/2025-W50.md").write_text("Unrelated note\n")
        return parse(path, data)

    monkeypatch.setattr(imports.storage, "_parse", count_parses)
    monkeypatch.setattr(imports.storage, "_bytes", count_week_reads)
    result = imports.apply_import(root, record_id=record_id, **CSV, review=review["review"],
                                  decisions={str(i + 2): "new" for i in range(count)})
    if edit:
        assert (record / "weeks/2025-W50.md").read_text() == "Unrelated note\n"
    assert len(result["saved"]) == 12
    # Each replacement checks bytes once per earlier week. Reuse this same
    # snapshot for CSV matching and the candidate's reference validation.
    assert prior_reads <= 66
    assert parses <= 26  # Load and validate each save, plus the edited file.


def test_second_week_write_error_does_not_claim_saved_ids(record, record_id, call, root, monkeypatch):
    import imports

    (record / CSV["file"]).write_text(
        "date,type,duration,source_id\n2026-12-16,walk,10,x\n" + "2026-12-21,swim,20,y\n" * 2
    )
    preview = call("preview", **CSV)
    save = imports.storage.save

    def fail_second_week(root, document, expected, **kwargs):
        if document.path == "weeks/2026-W52.md":
            raise OSError
        return save(root, document, expected, **kwargs)

    monkeypatch.setattr(imports.storage, "save", fail_second_week)
    result = imports.apply_import(root, record_id=record_id, **CSV, review=preview["review"],
                                  decisions={"2": "new", "3": "new"})
    assert result["saved"].keys() == {WEEK}
    assert not result["repeated"] and result["failed"].keys() == {"2026-W52"}
    assert not (record / "weeks/2026-W52.md").exists()
    retry = apply(call, call("preview", **CSV), {"3": "new"})
    assert retry["saved"].keys() == {"2026-W52"}
    assert retry["repeated"] == result["saved"] | retry["saved"]


def test_matching_keeps_parsed_rows_pristine_and_rebuilds_each_offer(record, root, call):
    import imports
    import matching

    walk = call("log", date="2026-12-16", type="walk", minutes=10)["id"]
    data = b"date,type,duration\n2026-12-16,walk,10\n2026-12-16,walk,15\n2026-12-16,walk,-1\n"
    rows = imports._parse(data, **CSV)
    documents = imports.storage.weeks(root)
    original = deepcopy((rows, documents))
    review = matching.MatchReview.build(rows, documents, "watch")
    assert review.snapshot("digest")["lines"] == {
        "2": {"path": PATH, "matches": {walk: PATH}},
        "3": {"path": PATH, "matches": {walk: PATH}},
    }
    assert (rows, documents) == original
    again = matching.MatchReview.build(rows, [], "watch")
    assert [row["matches"] for row in again.rows] == [[], [], []]
    assert again.rows[0]["overlaps"] == [3] and review.rows[0]["matches"] == [walk]


def test_malformed_reviews_and_unoffered_decisions_are_rejected_before_saving(record, call):
    walk = call("log", date="2026-12-16", type="walk", minutes=10)["id"]
    (record / CSV["file"]).write_text("date,type,duration\n2026-12-16,walk,12\n2026-12-28,swim,20\n")
    preview = call("preview", **CSV)
    review = preview["review"]
    line = review["lines"]["2"]
    other = "a-00000000-0000-0000-0000-000000000000"
    for changes in [
        {"versions": {PATH: review["versions"][PATH]}},
        {"versions": review["versions"] | {PATH: None}},
        {"lines": {"2": line}},
        {"lines": review["lines"] | {"2": {}}},
        {"lines": review["lines"] | {"2": line | {"matches": {}}}},
        {"lines": review["lines"] | {"2": line | {"matches": {other: PATH}}}},
        {"lines": review["lines"] | {"2": line | {"path": "weeks/2026-W53.md"}}},
        {"digest": []}, {"extra": True},
    ]:
        assert call("apply_import", **CSV, review=review | changes,
                    decisions={"3": "new"}) == {"error": "invalid_input"}
    for decisions in [{"2": other}, {"3": walk}, {"2": None}, {"4": "new"}]:
        assert apply(call, preview, decisions) == {"error": "invalid_input"}
    # A new candidate cannot be selected using the old review.
    swim = call("log", date="2026-12-28", type="swim", minutes=20)["id"]
    assert apply(call, preview, {"3": swim}) == {"error": "invalid_input"}
    assert len(call("read", path="weeks/2026-W53.md")["entries"]) == 1


@pytest.mark.parametrize("new", [True, False])
def test_pre_save_removal_affects_only_selected_destination(record, record_id, root, call, monkeypatch, new):
    import imports

    file = record / CSV["file"]
    header = "date,type,duration,source_id\n"
    file.write_text(header + "2026-12-16,walk,10,w3\n")
    walk, = apply(call, call("preview", **CSV), {"2": "new"})["saved"][WEEK]
    file.write_text(header + "2026-12-21,walk,10,w3\n2026-12-28,swim,20,s4\n2026-12-07,run,10,r\n")
    preview = call("preview", **CSV)
    original = record / PATH
    before = original.read_text()
    parse = imports.storage._parse

    def edit_at_validation(path, data):
        if path == "weeks/2026-W50.md" and data:
            original.write_text(before.partition("- provenance:")[0])
        return parse(path, data)

    monkeypatch.setattr(imports.storage, "_parse", edit_at_validation)
    result = imports.apply_import(root, record_id=record_id, **CSV, review=preview["review"],
                                  decisions={"2": "new" if new else walk, "3": "new", "4": "new"})
    target = "2026-W52" if new else WEEK
    failure = result["failed"].pop(target)
    assert not result["failed"] and (failure["error"], failure["path"]) == ("conflict", PATH)
    assert result["saved"].keys() == {"2026-W50", "2026-W53"}
    assert original.read_text() == before.partition("- provenance:")[0]
    assert not (record / "weeks/2026-W52.md").exists()


def test_notes_on_date_file_invalidate_cross_week_attachment(record, call):
    walk = call("log", date="2026-12-20", start="23:57", type="walk", minutes=10)["id"]
    (record / CSV["file"]).write_text("date,type,duration,start\n2026-12-21,walk,10,00:01\n")
    preview = call("preview", **CSV)
    other = "weeks/2026-W52.md"
    (record / other).write_text("Just notes\n")
    result = apply(call, preview, {"2": walk})
    assert result["failed"] == {WEEK: {"error": "conflict", "path": other, "line": 1}}
    assert "provenance" not in call("read", path=PATH)["entries"][0]


@pytest.mark.parametrize("changed", [PATH, CSV["file"]])
def test_reverted_edit_still_invalidates_the_rest_of_the_batch(record, record_id, root, call, monkeypatch, changed):
    import imports

    call("log", date="2026-12-20", start="23:57", type="walk", minutes=10)
    (record / CSV["file"]).write_text("date,type,duration,start\n2026-12-07,run,10,08:00\n2026-12-21,walk,10,00:01\n")
    preview = call("preview", **CSV)
    target = record / changed
    before = target.read_bytes()
    parse = imports.storage._parse

    def edit_then_revert(path, data):
        if data and path == "weeks/2026-W50.md":
            target.write_bytes(before + b"\nA note\n")
        elif data and path == "weeks/2026-W52.md":
            target.write_bytes(before)
        return parse(path, data)

    monkeypatch.setattr(imports.storage, "_parse", edit_then_revert)
    result = imports.apply_import(root, record_id=record_id, **CSV, review=preview["review"],
                                  decisions={"2": "new", "3": "new"})
    assert result["failed"]["2026-W52"] == {"error": "conflict", "path": changed, "line": 1}
    assert result["saved"].keys() == ({"2026-W50"} if changed == PATH else set())
    assert target.read_bytes() == before


@pytest.mark.parametrize("late", [False, True])
def test_conflict_at_its_own_save_still_invalidates_dependent_weeks(record, record_id, root, call, monkeypatch, late):
    import imports

    walk = call("log", date="2026-12-20", start="23:57", type="walk", minutes=10)["id"]
    (record / CSV["file"]).write_text(
        "date,type,duration,start\n2026-12-20,walk,10,23:58\n2026-12-21,walk,10,00:01\n2026-12-28,swim,20,08:00\n"
    )
    preview = call("preview", **CSV)
    assert [row["matches"] for row in preview["rows"]] == [[walk], [walk], []]
    week = record / PATH
    before = week.read_bytes()
    save = imports.storage.save

    def edit_then_revert(root, document, expected, *, guard):
        def edit_after_guard(weeks):
            guard(weeks)
            week.write_bytes(before + b"\nA note\n")

        if document.path == PATH and not late:
            week.write_bytes(before + b"\nA note\n")
        elif document.path == "weeks/2026-W52.md":
            week.write_bytes(before)
        return save(root, document, expected, guard=edit_after_guard if document.path == PATH else guard)

    monkeypatch.setattr(imports.storage, "save", edit_then_revert)
    result = imports.apply_import(root, record_id=record_id, **CSV, review=preview["review"],
                                  decisions={"2": walk, "3": "new", "4": "new"})
    own = result["failed"].pop(WEEK)
    assert (own["error"], own["path"]) == ("conflict", PATH)
    assert result["failed"] == {"2026-W52": {"error": "conflict", "path": PATH, "line": 1}}
    assert result["saved"].keys() == {"2026-W53"}
    assert week.read_bytes() == before


def test_own_save_does_not_invalidate_an_overlapping_row(record, call):
    (record / CSV["file"]).write_text(
        "date,type,duration,start\n2026-12-20,walk,10,23:57\n2026-12-21,walk,10,00:01\n"
    )
    preview = call("preview", **CSV)
    assert [row["overlaps"] for row in preview["rows"]] == [[3], [2]]
    result = apply(call, preview, {"2": "new", "3": "new"})
    assert result["saved"].keys() == {WEEK, "2026-W52"} and not result["failed"]


def test_conflicts_report_the_first_changed_file_per_destination():
    import matching

    a, b, c = (f"weeks/2026-W{week}.md" for week in (10, 11, 12))
    previous = {"versions": {a: "1", b: "1", c: "1"},
                "lines": {"2": {"path": c, "matches": {"b": b}}, "3": {"path": c, "matches": {}}}}
    current = {"versions": {a: "2", c: "1"},
               "lines": {"2": {"path": c, "matches": {}}, "3": {"path": c, "matches": {"a": a}}}}
    assert matching.conflicts(previous, current, {"2": "new", "3": "new"}) == {c: a}
    assert matching.conflicts(previous, current, {"2": "b"}) == {b: b}
    assert matching.conflicts(previous, current, {}) == {}
