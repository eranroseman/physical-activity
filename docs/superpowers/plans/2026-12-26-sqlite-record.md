# Private SQLite Record Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Markdown coaching record in a workspace with one SQLite database in a private folder, and let the coach show, correct and remove anything it saved.

**Architecture:** `record.py` owns the folder, connection, schema and transactions. `fields.py` owns validation. Each command module receives an open connection inside one transaction. `PlanningHistory` still derives weekly views in memory, now from rows, so the counting rules stay as they are.

**Tech Stack:** Python 3.10+ standard library (`sqlite3`), pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-26-sqlite-record-design.md`

## Global Constraints

- Runtime code uses only the standard library. Support Python 3.10 and the SQLite it ships with, so no `STRICT` tables.
- The folder is `~/.physical-activity`, replaced by `PHYSICAL_ACTIVITY_HOME` when set. The database is `record.db`.
- Never read or write the real `~/.physical-activity` while developing. Set `PHYSICAL_ACTIVITY_HOME` for every manual run.
- Keep the default rollback journal. Turn on `foreign_keys` and `secure_delete` for every connection.
- Every write takes `record_id`. Reads never do.
- Errors: `conflict`, `invalid_input`, `invalid_csv`, `not_found`, `unconfirmed`, `unavailable`, `damaged_record`, `busy`, `unsupported_record`. Error responses never repeat what the person entered.
- No migration, export, encryption or plugin version migration code.
- Adherence, progress and reminder results stay the same for the same facts. Ported tests keep their expected numbers.
- Work in `/home/eranr/physical-activity-sqlite` on `sqlite-record`. Live model runs need the owner's approval.

## Review Focus

- **Non-ASCII text on Windows.** “Café” arrives on stdin in UTF-8, possibly with a byte order mark, and must be saved exactly. (Task 1)
- **Awkward home folders.** A path containing spaces, `#`, `?` or `%` must open the right database. (Task 1)
- **Two first saves at once.** Two processes calling `setup` together must end with one record and the same ID. (Task 1)
- **A database that can't be written.** The command returns `unavailable`, and the record is unchanged. (Task 1)
- **A CSV given as `~/Downloads/walks.csv`.** The path must resolve to the person's home. (Task 6)

## How existing tests move

`BASE` is commit `fcb4db6`. Task 1 lists every test file that isn't ported yet in `collect_ignore` in `tests/conftest.py`. Each later task ports its files and removes them from that list, so the suite passes after every task. Task 9 empties the list.

When porting, replace file paths with weeks or IDs and keep every expected number, status and date. Drop a test only if it is about Markdown syntax, manual file edits, Git exclusion, file links, export or interrupted deletion. If you're unsure, port it.

## Files

Under `marketplace/plugins/physical-activity/scripts/`:

| File | Responsibility |
| --- | --- |
| `record.py` (new) | Folder, connections, schema, transactions, versions, `status`, `setup`, deletion |
| `fields.py` (new) | Field sets, validation, dates and weeks, ID creation |
| `entries.py` (new) | `read`, `correct`, `remove` |
| `completed.py`, `profile.py`, `plans.py`, `reminders.py`, `progress.py`, `imports.py` | Same responsibilities, using a connection |
| `history.py`, `adherence.py`, `matching.py` | Same rules, reading rows |
| `cli.py` | Dispatch and error mapping |
| `storage.py`, `workspace.py`, `archive.py` | Deleted |

---

### Task 1: Record foundation

**Files:**
- Create: `scripts/record.py`, `scripts/fields.py`, `tests/test_record.py`
- Modify: `scripts/cli.py`, `tests/conftest.py`
- Delete: `scripts/workspace.py`, `scripts/archive.py`, `tests/test_workspace.py`, `tests/test_archive.py`. Keep `storage.py` until Task 6 as unimported reference.

**Interfaces:**
- Produces, in `record.py`:
  - `folder() -> Path`, `database() -> Path`, both absolute
  - `class RecordError(Exception)` with `response: dict`, built by `RecordError(error: str, **details)`
  - `reading() -> ContextManager[sqlite3.Connection]`: one read transaction. With no file or no record ID, yields an empty in-memory database with the schema. Never creates a file.
  - `writing(record_id: str) -> ContextManager[sqlite3.Connection]`: `BEGIN IMMEDIATE`, checks the ID, commits on success, rolls back on any exception
  - `read(fn)` and `write(fn)`: decorators for command functions `fn(db, **fields) -> dict`. `write` adds the required `record_id` keyword. An `{"error": ...}` result also rolls back.
  - `version(value) -> str`: SHA-256 of canonical JSON
  - `status() -> dict`, `setup(*, confirmed: bool = False) -> dict`
- Produces, in `fields.py`: `ACTIVITY_FIELDS`, `PLAN_FIELDS`, `PROFILE_FIELDS`, `PREFERENCE_FIELDS`, `REQUIRED`, `validate(name, value, kind="")`, `clock_time(value)`, `local_timestamp(value)`, moved unchanged from `storage.py`, plus `week_of(day: str) -> str` returning `"2026-W51"`, `week_dates(week: str) -> tuple[str, str]` (Monday, Sunday, `ValueError` if malformed) and `new_id(prefix: str) -> str`.
- ID prefixes: `a` completed, `p` planned, `f` reflection, `r` review, `i` import source, `d` declined pair.

Use this schema, with `PRAGMA user_version = 1`. JSON columns hold text from `json.dumps`.

```sql
CREATE TABLE meta (record_id TEXT NOT NULL);
CREATE TABLE topics (section TEXT NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL,  -- JSON. null means skipped
  PRIMARY KEY (section, field));
CREATE TABLE completed (id TEXT PRIMARY KEY, date TEXT NOT NULL, type TEXT NOT NULL,
  minutes INTEGER CHECK (minutes >= 0), start TEXT, intensity TEXT, notes TEXT);
CREATE TABLE planned (id TEXT PRIMARY KEY, week TEXT NOT NULL, added INTEGER NOT NULL DEFAULT 0,
  date TEXT, type TEXT NOT NULL, intensity TEXT NOT NULL, minutes INTEGER NOT NULL CHECK (minutes > 0),
  schedule TEXT NOT NULL, fallback TEXT, skipped INTEGER NOT NULL DEFAULT 0);
CREATE TABLE changes (seq INTEGER PRIMARY KEY, fields TEXT NOT NULL,
  planned_id TEXT NOT NULL REFERENCES planned ON DELETE CASCADE);
CREATE TABLE links (planned_id TEXT PRIMARY KEY REFERENCES planned ON DELETE CASCADE,
  activity_id TEXT NOT NULL UNIQUE REFERENCES completed ON DELETE CASCADE,
  basis TEXT, approved TEXT,  -- an attempt has a basis, a substitution has approved facts
  CHECK ((basis IS NULL) <> (approved IS NULL)));
CREATE TABLE declined (id TEXT PRIMARY KEY, planned_id TEXT NOT NULL REFERENCES planned ON DELETE CASCADE,
  activity_id TEXT NOT NULL REFERENCES completed ON DELETE CASCADE, UNIQUE (planned_id, activity_id));
CREATE TABLE sources (id TEXT PRIMARY KEY, activity_id TEXT NOT NULL REFERENCES completed ON DELETE CASCADE,
  source TEXT NOT NULL, source_id TEXT, fingerprint TEXT NOT NULL, occurrence INTEGER NOT NULL);
CREATE UNIQUE INDEX source_row ON sources (source, ifnull(source_id, ''), fingerprint, occurrence);
CREATE TABLE reflections (id TEXT PRIMARY KEY, date TEXT NOT NULL, text TEXT NOT NULL,
  activity_id TEXT REFERENCES completed ON DELETE SET NULL);
CREATE TABLE reviews (id TEXT PRIMARY KEY, week TEXT NOT NULL UNIQUE, answers TEXT NOT NULL, complete INTEGER NOT NULL);
CREATE TABLE reminders (id TEXT PRIMARY KEY, planned_id TEXT REFERENCES planned ON DELETE CASCADE,
  delivered INTEGER NOT NULL DEFAULT 0, until TEXT, reserved_until TEXT);
```

- [ ] **Step 1: Rewrite the fixtures in `tests/conftest.py`**

  - `root`: a plain temporary directory used as the working folder. No Git.
  - `record`: the path `tmp_path / "private folder #1"`, set as `PHYSICAL_ACTIVITY_HOME`. Autouse.
  - `call`: as now, adding the current `record_id` for writes, including `remove`.
  - `record_id`: calls `setup` with `confirmed=True`.
  - A session-wide autouse fixture sets `HOME` and `USERPROFILE` to a temporary directory and, at the end, asserts that it contains no `.physical-activity`. This is the check that the suite never uses the default folder.
  - `collect_ignore` lists every remaining test file except `test_record.py` and `test_evidence.py`.

- [ ] **Step 2: Write failing tests in `tests/test_record.py`**

```python
def test_first_save_needs_agreement(record, raw_call):
    assert raw_call("status") == {"initialized": False}
    assert raw_call("setup")["error"] == "unconfirmed"
    assert not record.exists()
    created = raw_call("setup", confirmed=True)
    assert re.fullmatch("[0-9a-f]{32}", created["record_id"])
    assert raw_call("status") == {"initialized": True, "record_id": created["record_id"]}
    assert raw_call("setup", confirmed=True) == created
    assert (record / ".gitignore").read_text() == "*\n"
    if os.name == "posix":
        assert record.stat().st_mode & 0o777 == 0o700


def test_default_folder(monkeypatch, tmp_path):
    monkeypatch.delenv("PHYSICAL_ACTIVITY_HOME")
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert record_module.database() == tmp_path / ".physical-activity" / "record.db"


@pytest.mark.parametrize("name", ["a b", "a#b", "a%20b", "café"])  # add "a?b" on POSIX
def test_awkward_folder(name, tmp_path, monkeypatch, raw_call):
    monkeypatch.setenv("PHYSICAL_ACTIVITY_HOME", str(tmp_path / name))
    raw_call("setup", confirmed=True)
    assert (tmp_path / name / "record.db").is_file()


def test_concurrent_setup_creates_one_record(raw_call):
    with ThreadPoolExecutor(8) as pool:
        receipts = list(pool.map(lambda _: raw_call("setup", confirmed=True), range(8)))
    assert len({r["record_id"] for r in receipts}) == 1


def test_failed_write_changes_nothing(record_id):
    with pytest.raises(RuntimeError), record_module.writing(record_id) as db:
        db.execute("INSERT INTO topics VALUES ('profile', 'motivation', '\"x\"')")
        raise RuntimeError
    with record_module.reading() as db:
        assert db.execute("SELECT count(*) FROM topics").fetchone()[0] == 0
```

  Add these tests, each with the stated result:
  - `test_wrong_record_id`: `writing("f" * 32)` raises `conflict`, both with a record and with no file. Neither creates a file. `writing("bad")` raises `ValueError`.
  - `test_lock_timeout`: another connection holds `BEGIN IMMEDIATE`, and `writing` raises `busy` once `record.TIMEOUT` passes. Patch it to `0.1`.
  - `test_damaged_file`: `record.db` containing `b"not a database" * 100` gives `damaged_record` from `status`.
  - `test_newer_schema`: `user_version = 2` gives `unsupported_record` from `status` and `setup`.
  - `test_unwritable_folder` (POSIX, not root): folder mode `0500` gives `unavailable` from `writing`, and the database bytes are unchanged.
  - `test_missing_parent_is_unavailable`: a regular file where the folder should be gives `unavailable` from `setup`.
  - `test_request_encoding`: send `b"\xef\xbb\xbf"` plus UTF-8 JSON to `cli.py status` with `PYTHONIOENCODING=cp1252`. It succeeds. Invalid UTF-8 gives `invalid_input`. (Task 2 adds the saved-text check.)
  - `test_errors_do_not_echo_input`: an unknown field with the value `"private"` gives `invalid_input` without that text.

- [ ] **Step 3: Run them and see them fail**

  Run: `python3 -m pytest -q tests/test_record.py`. Expected: import errors for `record`.

- [ ] **Step 4: Implement `fields.py`, `record.py` and `cli.py`**

  - Connect with `isolation_level=None` and `Path.as_uri() + "?mode=rw"`, using `mode=rwc` only in `setup`. `as_uri` handles the special characters.
  - `TIMEOUT = 5.0` seconds.
  - `setup` creates the folder with mode `0o700`. If a folder already exists with looser permissions on POSIX, it tightens them.
  - `setup` can wait on a lock while another process deletes the file. After taking the lock, compare `os.stat(database())` with the file opened. If it is gone or its inode changed, reopen and try again.
  - An empty file, or a current schema without a record ID, counts as uninitialized. `user_version` 0 with tables present is `damaged_record`.
  - Python 3.10 has no SQLite error codes, so map by class and message: `OperationalError` containing `locked` is `busy`, any other `OperationalError` or an `OSError` is `unavailable`, `IntegrityError` is `invalid_input`, exactly `DatabaseError`, which SQLite raises for a corrupt or non-database file, is `damaged_record`. Any other subclass, such as `ProgrammingError`, is a bug and propagates, because a healthy record reported as damaged could end up deleted.
  - `cli.py` reads `sys.stdin.buffer` and decodes `utf-8-sig`. `OPERATIONS` starts with `status` and `setup`. Commands no longer receive a root.

- [ ] **Step 5: Run the suite and lint**

  Run: `python3 -m pytest -q -n auto && ruff check .`. Expected: all pass.

- [ ] **Step 6: Commit** with message `Add a private SQLite record with safe setup and writes`

---

### Task 2: Activities, answers, reflections and reviews

**Files:**
- Create: `scripts/entries.py`, `tests/test_entries.py`
- Modify: `scripts/completed.py`, `scripts/profile.py`, `scripts/cli.py`
- Port: `tests/test_completed.py`, `tests/test_profile.py`

**Interfaces:**
- Consumes: `record.read`, `record.write`, `record.version`, `fields.*`
- Produces commands:
  - `log(date, type, minutes, start?, intensity?, notes?) -> {"id", "week", "version"}`, where `version` is the entry's version. Task 4 adds plan links.
  - `update(section, version, fields={}, clear=[], confirmed=False) -> {"section", "version", "fields"}`. `section` is `profile`, `preferences` or `goals`. `clear` deletes topics. `goals` needs `confirmed` for either.
  - `reflect(date, text, activity_id?) -> {"id", "version", "fields"}`
  - `review(week, answers, complete, version) -> {"id", "version"}`. Answers merge by topic. `version` is `"new"` when the week has no review.
  - `read(section=None, start=None, end=None)`
  - `correct(id, version, fields) -> {"id", "version"}`
  - `remove(id, version, confirmed=False) -> {"removed": id}`
- Produces, in `entries.py`: `load(db, id: str) -> dict`, the entry as `read` shows it, raising `RecordError("not_found")`.

`read` results:

| Section | Result |
| --- | --- |
| none | `{"profile": [fields], "preferences": [fields], "goals": [fields], "completed": {"count", "first", "last"}, ...}` with the same three keys for `planned`, `reflections`, `reviews`, `sources` and `declined`, and `"reminders": {"count"}` |
| `profile`, `preferences`, `goals` | `{"fields": {...}, "version"}`. Unanswered topics are absent and skipped ones are `null`. |
| Any other | `{"entries": [...]}`, each with `id`, its fields and `version`. Omit fields that have no value, except `minutes`, which is `null` when unknown. |

A completed entry also lists `planned_id` and `basis` or `substitution: true` when linked, and the IDs of its `sources`, `declined` pairs and `reflections` when there are any. This is what the coach uses to explain a removal. `start` and `end` are inclusive. They filter `sources` and `declined` by the activity's date, and reviews by whether the week overlaps the range.

- [ ] **Step 1: Write failing tests in `tests/test_entries.py`**

```python
def test_everything_saved_can_be_read(call, record_id):
    walk = call("log", date="2026-12-14", type="walk", minutes=None, notes="Café\nriver")
    call("reflect", date="2026-12-14", text="I liked the view.", activity_id=walk["id"])
    call("update", section="profile", version=call("read", section="profile")["version"],
         fields={"motivation": "Friends", "equipment": None})
    overview = call("read")
    assert overview["completed"] == {"count": 1, "first": "2026-12-14", "last": "2026-12-14"}
    assert overview["profile"] == ["equipment", "motivation"]
    entry, = call("read", section="completed")["entries"]
    assert entry["notes"] == "Café\nriver" and entry["minutes"] is None
    assert len(entry["reflections"]) == 1
    assert call("read", section="completed", start="2026-12-15")["entries"] == []


def test_correction_replaces_the_old_value(call, record, record_id):
    walk = call("log", date="2026-12-14", type="walk", minutes=20, notes="SECRETNOTE")
    saved = call("correct", id=walk["id"], version=walk["version"], fields={"minutes": 25, "notes": "ok"})
    assert call("correct", id=walk["id"], version=walk["version"], fields={"minutes": 5})["error"] == "conflict"
    entry, = call("read", section="completed")["entries"]
    assert (entry["minutes"], entry["version"]) == (25, saved["version"])
    assert b"SECRETNOTE" not in (record / "record.db").read_bytes()


def test_remove_needs_confirmation_and_keeps_the_reflection(call, record_id):
    walk = call("log", date="2026-12-14", type="walk", minutes=20)
    call("reflect", date="2026-12-14", text="Good.", activity_id=walk["id"])
    version = call("read", section="completed")["entries"][0]["version"]
    assert call("remove", id=walk["id"], version=version)["error"] == "unconfirmed"
    assert call("remove", id=walk["id"], version=version, confirmed=True) == {"removed": walk["id"]}
    reflection, = call("read", section="reflections")["entries"]
    assert reflection["text"] == "Good." and "activity_id" not in reflection
```

  Also test:
  - Correcting a reflection's `text`, and a review with `{"answers": {"helped": "New", "barrier": None}}`, where `null` removes that answer.
  - `remove` on a reflection and a review. `not_found` for an unknown ID.
  - `update` with `clear=["equipment"]`, after which the topic is absent rather than `null`. Clearing the goal without `confirmed` gives `unconfirmed`.
  - A mandatory activity field can't be cleared (`{"date": None}` gives `invalid_input`), while `{"notes": None}` clears an optional one.
  - Reads on an uninitialized record return empty results and create nothing.
  - `log` through `cli.py` with a byte order mark and `PYTHONIOENCODING=cp1252` saves `Café` exactly.
  - Eight concurrent `log` calls save eight activities.

- [ ] **Step 2: Run and see them fail.** Run: `python3 -m pytest -q tests/test_entries.py`. Expected: `invalid_input` for unknown operations.

- [ ] **Step 3: Implement the commands**

  An entry's version covers its own fields and its link, but not its `reflections` list, so saving a self-reflection doesn't make the walk's version stale. Keep the opt-out rule in `profile.update`: turning daily reminders off, or on again, deletes postponed `daily/` reminders and their reservations.

- [ ] **Step 4: Port `test_completed.py` and `test_profile.py`**

  Drop `test_confirmed_deletion_cannot_overtake_log_to_new_week`, `test_pending_append_never_recreates_a_deleted_week` (Task 7 covers both), `test_log_rechecks_git_protection`, `test_reflection_date_must_match_its_file` and `test_reflection_cannot_link_to_an_activity_outside_weekly_files`. Replace the last with a reflection naming an unknown activity, which gives `invalid_input`.

- [ ] **Step 5: Run the suite and lint, then commit** with message `Save, show, correct and remove activities and answers`

---

### Task 3: Weekly plans

**Files:**
- Modify: `scripts/history.py`, `scripts/plans.py`, `scripts/entries.py`, `scripts/cli.py`
- Port: `tests/test_plans.py`

**Interfaces:**
- Consumes: Task 2's `entries.load`
- Produces, in `history.py`: `PlanningHistory(db)` with `weeks`, `started_by`, `reviewed`, `view`, `current`, `destination`, `completed` as now, and:
  - `link(planned_id) -> dict | None` with `activity` and either `basis` or `approved`
  - `linked_to(activity_id) -> str | None`
  - `declined(planned_id) -> list[str]` of activity IDs
  - `version(week) -> str`, over every commitment originating from or active in the week (all columns, changes, link, declined pairs) and every activity completed in it (all columns and its link). Sources, reviews and reflections don't count.
  - `check(versions: dict, required: set[str])`: `ValueError` if a required week is missing or malformed, `RecordError("conflict")` if any supplied version differs
- `view(week)` returns `{"original", "added", "changes", "active", "outgoing", "version"}`. Items have no `path`.
- Commands:
  - `week(week) -> view`
  - `plan(week, activities, versions, confirmed) -> {"ids", "versions"}`. Requires that week.
  - `revise(id, changes, versions, confirmed) -> {"id", "versions"}`. Requires the current destination and, for a new date, its week.
  - Returned `versions` holds the new version of each required week.

- [ ] **Step 1: Write failing tests**

```python
WALK = dict(type="walk", intensity="moderate", minutes=30, schedule="after lunch")

def version(call, *weeks):
    return {week: call("week", week=week)["version"] for week in weeks}

def test_add_to_an_existing_week(call, record_id):
    before = version(call, "2026-W51")
    first = call("plan", week="2026-W51", activities=[WALK | {"date": "2026-12-16"}],
                 versions=before, confirmed=True)
    assert call("plan", week="2026-W51", activities=[WALK | {"date": "2026-12-16"}],
                versions=before, confirmed=True)["error"] == "conflict"
    swim = call("plan", week="2026-W51", versions=first["versions"], confirmed=True,
                activities=[WALK | {"type": "swim", "date": "2026-12-17"}])
    view = call("week", week="2026-W51")
    assert [i["id"] for i in view["original"]] == first["ids"]
    assert [i["id"] for i in view["added"]] == swim["ids"]
    assert {i["id"] for i in view["active"]} == {*first["ids"], *swim["ids"]}

def test_activity_in_another_week_keeps_the_proposal(call, record_id):
    before = version(call, "2026-W51")
    call("log", date="2026-12-07", type="walk", minutes=20)
    assert version(call, "2026-W51") == before
    call("log", date="2026-12-14", type="walk", minutes=20)
    assert version(call, "2026-W51") != before
```

  Also test:
  - A move across weeks needs both weeks. Omitting one gives `invalid_input`, and the move appears once: `outgoing` at its origin and `active` at its destination with the same ID.
  - An incoming move alone doesn't make the week's first plan `added`.
  - `remove` on a planned activity deletes its changes and keeps an activity that was linked to it.
  - `read(section="planned")` returns the original fields, `week`, `added`, `skipped`, `changes` and any link. It filters by whether the original or destination week overlaps the range.

- [ ] **Step 2: Run and see them fail**, then implement. `added` is set when the week already has a commitment originating there. Keep the rule that opening the day after a move leaves the walk in its last agreed week.

- [ ] **Step 3: Port `test_plans.py`.** Drop `test_append_changes_without_rewriting_prior_edits`, `test_duplicate_planned_id` and `test_invalid_contributor_does_not_echo_input`. Replace assertions on `plan_exists` with the behavior above.

- [ ] **Step 4: Run the suite and lint, then commit** with message `Plan, extend and move weekly commitments in SQLite`

---

### Task 4: Outcomes and progress

**Files:**
- Modify: `scripts/adherence.py`, `scripts/completed.py`, `scripts/plans.py`, `scripts/progress.py`, `scripts/entries.py`, `scripts/cli.py`, `examples/week/plan.json`
- Port: `tests/test_outcomes.py`, `tests/test_progress.py`

**Interfaces:**
- Consumes: Task 3's `PlanningHistory`
- Produces:
  - `log` also accepts `planned_id` and `basis`, and may return `needs_decision`
  - `decide(planned_id, decision, versions, activity_id?, confirmed=False, basis?) -> {"id", "versions"}`. Requires the commitment's destination week and, with an activity, the week of its date.
  - `outcomes(week)` and `summary(start, end, as_of)`, as now without paths. `summary` weeks have `added` and `version` in place of `versions`.
  - `correct` on a completed activity may return `incompatible`
  - `adherence.approved_facts(activity) -> str`, the current `activity_version`
- `examples/week/plan.json` loses its `versions`. Callers supply it.

- [ ] **Step 1: Port both test files first** and see them fail. They define this task. Drop `test_unversioned_substitution_can_be_reconfirmed_without_relogging` and the `manual` parameter of `test_changed_substitution_requires_fresh_agreement_and_can_be_undone`.

- [ ] **Step 2: Add tests** for:
  - Removing a linked activity returns its commitment to `unknown`.
  - Removing a declined pair by its `d-` ID empties `outcomes.declined`, and `decide` with `link` or `substitute` then works.
  - An added swim counts in `counts`, and `rescheduled` includes an added commitment that moved.
  - The 45-minute week matches `examples/week/expected.json`.

- [ ] **Step 3: Implement.** Changes to `assess`, `link_attempt` and `outcomes` should only replace how links and declined pairs are looked up. `_clip` treats `added` like `original`.

- [ ] **Step 4: Run the suite and lint, then commit** with message `Judge outcomes and report progress from SQLite`

---

### Task 5: Reminders

**Files:**
- Modify: `scripts/reminders.py`, `scripts/entries.py`, `scripts/cli.py`
- Port: `tests/test_reminders.py`

**Interfaces:**
- Produces `due`, `reserve` and `acknowledge` with the same requests and results as now. `version` stays `<token>@<now>`, where the token is `reserved` or a version of the preferences and reminders together.
- Invitation IDs stay `review/<week>` and `daily/<local datetime>/<planned id>`. A daily row sets `planned_id`, so removing the commitment removes its reminders.
- `read(section="reminders")` lists every row.

- [ ] **Step 1: Port `test_reminders.py`** and see it fail. Drop the `legacy` and `manual` parameters and `test_reservation_requires_an_expiry`.

- [ ] **Step 2: Add tests** for:
  - Removing a planned activity with a postponed reminder leaves nothing in `read(section="reminders")` and nothing due.
  - After a delivered weekly invitation and a removed review, `due` doesn't offer that week again, while `review` with version `"new"` still works.

- [ ] **Step 3: Implement, run the suite and lint, then commit** with message `Keep reminder deliveries in SQLite`

---

### Task 6: CSV imports

**Files:**
- Modify: `scripts/imports.py`, `scripts/matching.py`, `scripts/entries.py`, `scripts/cli.py`
- Delete: `scripts/storage.py`, `tests/test_storage.py`
- Port: `tests/test_imports.py`, `tests/test_weekly_journey.py`

**Interfaces:**
- `preview(file, source) -> {"rows", "version"}`. Rows keep `line`, `status`, `matches`, `overlaps`, `same_as` and `fields`, with `week` in place of `path`. `provenance` stays internal.
- `apply_import(file, source, version, decisions) -> {"saved", "repeated", "unresolved"}`, each grouped by week as now.
- `file` is absolute, relative to the working folder, or starts with `~`.
- `version` covers the CSV's bytes, the source name, the rows as shown, and `PlanningHistory.version` for every week a row belongs to or matches in.

`apply_import` rebuilds the preview inside the write transaction and compares versions. A difference is a `conflict` that saves nothing. This replaces `snapshot`, `check`, `conflicts` and the per-week retry logic.

- [ ] **Step 1: Write failing tests**

```python
def test_import_saves_all_weeks_or_none(call, record_id, root, monkeypatch):
    (root / "walks.csv").write_text("date,type,duration\n2026-12-14,walk,20\n2026-12-21,walk,30\n")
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
    (root / "walk.csv").write_text("date,type,duration\n2026-12-14,walk,20\n")
    csv = {"file": "walk.csv", "source": "watch"}
    walk = call("log", date="2026-12-14", type="walk", minutes=20)
    offer = call("preview", **csv)
    call("apply_import", **csv, version=offer["version"], decisions={"2": walk["id"]})
    source, = call("read", section="sources")["entries"]
    call("remove", id=source["id"], version=source["version"], confirmed=True)
    assert call("preview", **csv)["rows"][0]["status"] == "ambiguous"
    assert len(call("read", section="completed")["entries"]) == 1
```

  Also test:
  - A CSV under `~` in the test home, and an absolute path outside the working folder.
  - The CSV's bytes are unchanged after an import.
  - Removing an imported activity makes its row `new` again.
  - A missing file gives `invalid_csv`.

- [ ] **Step 2: Port the test files, implement and delete `storage.py`.** Keep every matching rule and its test. Drop tests of partial saves, week caching, parse counts and stale weeks within a batch: from `test_retry_failed_second_week` keep the replay assertions only, and drop `test_removed_cross_week_match_does_not_block_unrelated_week`, `test_cross_week_source_change_during_apply_blocks_only_affected_week`, `test_changed_week_revalidated_during_batch`, `test_batch_parse_count_scales_with_weeks`, `test_second_week_write_error_does_not_claim_saved_ids`, `test_pre_save_removal_affects_only_selected_destination`, `test_reverted_edit_still_invalidates_the_rest_of_the_batch`, `test_conflict_at_its_own_save_still_invalidates_dependent_weeks`, `test_own_save_does_not_invalidate_an_overlapping_row` and `test_conflicts_report_the_first_changed_file_per_destination`.

- [ ] **Step 3: Run the suite and lint, then commit** with message `Import each CSV in one transaction from any folder`

---

### Task 7: Deleting the record

**Files:**
- Modify: `scripts/record.py`, `scripts/cli.py`
- Test: `tests/test_deletion.py` (new)

**Interfaces:**
- `deletion_preview() -> {"counts": {...}, "version"}`, with counts for `completed`, `weeks_planned`, `reflections`, `reviews`, and `answers` across profile, preferences and goal. A damaged file returns `{"unreadable": true, "version"}`, where the version covers its bytes.
- `delete_record(version, confirmed, record_id=None) -> {"deleted": true}`, with `"remaining": path` if the emptied file couldn't be removed. `record_id` is required unless the file is unreadable.

- [ ] **Step 1: Write failing tests**

```python
def test_delete_everything(call, raw_call, record, record_id):
    call("log", date="2026-12-14", type="walk", minutes=20)
    preview = call("deletion_preview")
    assert preview["counts"]["completed"] == 1
    assert call("delete_record", version=preview["version"])["error"] == "unconfirmed"
    call("log", date="2026-12-15", type="walk", minutes=20)
    assert call("delete_record", version=preview["version"], confirmed=True)["error"] == "conflict"
    preview = call("deletion_preview")
    assert call("delete_record", version=preview["version"], confirmed=True) == {"deleted": True}
    assert not (record / "record.db").exists()
    assert raw_call("status") == {"initialized": False}
    assert raw_call("log", record_id=record_id, date="2026-12-14", type="walk", minutes=20)["error"] == "conflict"
    assert raw_call("setup", confirmed=True)["record_id"] != record_id


def test_delete_a_damaged_file(raw_call, record):
    record.mkdir()
    (record / "record.db").write_bytes(b"not a database" * 100)
    preview = raw_call("deletion_preview")
    assert preview["unreadable"] is True
    assert raw_call("delete_record", version="0" * 64, confirmed=True)["error"] == "conflict"
    assert raw_call("delete_record", version=preview["version"], confirmed=True) == {"deleted": True}
    assert raw_call("setup", confirmed=True)["record_id"]
```

  Also test:
  - A log waiting for the lock while deletion commits gets `conflict` and saves nothing.
  - A `setup` waiting for the lock ends with a record that `status` can find.
  - When `Path.unlink` raises `PermissionError`, the result has `remaining`, the file contains none of the person's text, and `status` says uninitialized.
  - An `unsupported_record` file gives that error from both commands and is unchanged.
  - Another file in the private folder survives, and so does an imported CSV.

- [ ] **Step 2: Implement**

  1. In one write transaction, check the ID and version, delete the rows of every table including `meta`, and commit.
  2. Take the lock again. If a new record now exists, leave the file alone. Otherwise unlink it while holding the lock.
  3. Windows can't unlink an open file. On `PermissionError`, close the connection and try once more.
  4. Remove a leftover `record.db-journal` only when deleting an unreadable file.

- [ ] **Step 3: Run the suite and lint, then commit** with message `Delete the whole record after one confirmation`

---

### Task 7b: Clearer answers to bad and empty requests

This covers the three script gaps in issue #6.

**Files:**
- Modify: `scripts/fields.py`, `scripts/cli.py`, `scripts/progress.py`, and command modules where they check a request
- Test: `tests/test_requests.py` (new), `tests/test_profile.py`, `tests/test_progress.py`

**Interfaces:**
- `class FieldError(ValueError)` in `fields.py` with `field: str`. `cli.py` turns it into `{"error": "invalid_input", "field": field}`.
- `field` is always a name the command itself defines, such as `minutes`, `versions` or `fallback`. It is never text from the request, because an unknown field name or review topic could be something the person said. When the problem is an unknown name, the answer has `"unknown_field": true` instead.
- Empty standard input counts as `{}`. In live runs the first `status` call had no input and failed (issue #2).
- `summary` returns `initialized`, as `status` does.

- [ ] **Step 1: Write failing tests**
  - **An empty goal is refused.** `update` on `goals` with `{"goal": None}` gives `invalid_input` with `field` `goal` and saves nothing. Blank text already fails. `clear=["goal"]` with `confirmed` still removes a goal. Other topics can still be skipped with `null`.
  - **A bad field is named.** At least one case for each command that takes fields: `log` with `minutes` of `-1`, `plan` with a bad `date` in one activity, `revise` with a bad change, `correct`, `update`, `reflect`, `review`, `decide` with a bad `basis`, `week`, `summary` with a bad `start`, and a missing required argument, such as `log` without `minutes`.
  - **An unknown field is reported.** `log` with `minute` in addition to its required fields gives `unknown_field` without the name.
  - **`status` with no input works,** and a command that needs fields names the first one missing.
  - **Nothing entered is repeated.** An unknown field name, an unknown review topic and a bad value, each containing `"private"`, never put that word in the response.
  - **`summary` with no record** returns `"initialized": False` with its usual empty totals and creates nothing. With an empty record it returns `True`.
- [ ] **Step 2: Implement.** Raise `FieldError` in `validate` and where commands check their own arguments. Keep plain `ValueError` where no single field is at fault.
- [ ] **Step 3: Run the suite and lint, then commit** with message `Name the bad field and refuse an empty goal`

---

### Task 8: Skills, references and installed package

**Files:**
- Modify: `references/commands.md`, `references/imports.md`, `references/reminders.md`, `references/planning.md`, all seven `SKILL.md` files, their `agents/openai.yaml` where the wording no longer holds, `examples/demo.md`, `tests/smoke_install.py`
- Rename: `references/lifecycle.md` to `references/deletion.md`. Keep only deletion and starting again; export and restart are gone.
- Create: `examples/week/onboarding.json`
- Delete: `references/record-format.md`, `examples/coaching/`
- Port: `tests/test_guidance.py`, `tests/test_package.py`

**Interfaces:**
- Consumes every command from Tasks 1–7.
- `examples/week/onboarding.json` is `{"profile": {...}, "preferences": {...}}` with the values now in `examples/coaching/`.

- [ ] **Step 0: Merge `main`.** Fetch, merge `main` into `sqlite-record`, and run the suite. `main` rewrote the skills, split `commands.md` into `imports.md` and `lifecycle.md`, and extended `check_skills` and `test_guidance.py`. Keep that structure and wording wherever the design doesn't change the behavior, including “each procedure has one home”. First save and version conflicts stay only in `commands.md`, and skills keep `Call the Skill tool with ...`. If issue #5 has results by then, follow them. Resolve product code in favor of this branch.

- [ ] **Step 1: Port both test files.** The command examples in `commands.md`, `imports.md` and `deletion.md` are still executed. Point the field table tests at `commands.md`, add `remove` and `delete_record` examples, and replace `test_restart_examples` with one that runs the documented deletion and first save. Add:

```python
@pytest.mark.parametrize("path", sorted(PLUGIN.rglob("*.md")), ids=lambda p: p.name if p.name != "SKILL.md" else p.parent.name)
def test_guidance_has_no_trace_of_files(path):
    text = path.read_text(encoding="utf-8")
    for old in ("coaching/", ".md\"", "revoked", "restart", "protected", "`export`", "editable Markdown", "plan_exists"):
        assert old not in text, old
```

- [ ] **Step 2: Rewrite the references and skills.** They must say:
  - **Running the script.** `python3 -B`, or `py -3 -B` on Windows if `python3` is missing. Any working folder. In Windows PowerShell, write non-ASCII characters as `\uXXXX` in the JSON.
  - **First save.** Before `setup`, explain that the record is in a private folder on this computer, is not encrypted, is limited to their computer account, and that the AI provider processes what is said and read in the conversation. Call `setup` with `confirmed: true` only after that. A quick log keeps this to one short message.
  - **“What have you saved about me?”** `read` with no section, a short summary, then the sections they ask for.
  - **Removing.** Use the entry's links from `read` to say what else changes, then ask. For a planned activity, offer a skip or move first unless it was a mistake.
  - **No record yet.** When `summary` returns `initialized: false`, the `progress` skill says that nothing has been set up, not that there was no activity.
  - **Undoing.** Remove an import source for a wrong match, or a declined pair for a mistaken refusal.
  - **Errors.** `invalid_input` can name a `field`, which the coach uses to ask again about that detail. One row per error. `unavailable` gives the one-time steps: in Codex, the person creates the folder and lists it as writable; in Claude Code, they allow the script. `damaged_record` mentions a backup before offering deletion. `unsupported_record` asks for a plugin update and never offers deletion. `busy` retries once.
  - **Reminders.** Run from any local folder. A worktree is fine. Cloud tasks still can't reach the record.

- [ ] **Step 3: Update `smoke_install.py`.** It sets `PHYSICAL_ACTIVITY_HOME` inside its temporary directory, uses a different working folder for reopening the record than for the first log, and no longer initializes Git for the record.

- [ ] **Step 4: Run** the suite and lint, then `python3 tests/smoke_install.py codex` and `python3 tests/smoke_install.py claude`. Expected: both print the same three result lines as before. Neither calls a model.

- [ ] **Step 5: Commit** with message `Teach the skills to use the private record`

---

### Task 9: Evaluations

**Files:**
- Modify: `evals/run.py`, `evals/assertions.py`, `evals/evidence.py`, `evals/cases/short.json`, `evals/review.md`, `evals/README.md`, `docs/evals.md`
- Port: `tests/test_evals.py`

**Interfaces:**
- `Session.record: Path` is `home.parent / ".physical-activity"`, created with mode `0700` before the first turn. Set it as `PHYSICAL_ACTIVITY_HOME` in `cli_env`, `promptfoo` and fixture calls, and add it to `sandbox_workspace_write.writable_roots` in `cli_config`.
- `assertions.saved(folder: Path) -> dict[str, list[dict]]` opens the database read-only and returns rows by table. It must not import plugin scripts, so a calculation bug can't certify itself. It replaces `entries` and `saved_files`.
- Snapshots copy the private folder to `<turn>/record`.

- [ ] **Step 1: Port `test_evals.py`** and see it fail. Replace byte comparisons of files with comparisons of rows, and remove Git exclusion checks.

- [ ] **Step 2: Update the runner and cases**

| Case | Change |
| --- | --- |
| `manual-edit` | Rename to `changed-plan`. Between turns, the fixture revises Wednesday to 08:00 through the CLI. The old “Yes” must still be refused. |
| `cross-week` | The export turn becomes “Show me what's saved for both weeks.” |
| `import-correction`, `partial-import`, `overlap-import` | The CSV sits in the workspace root. Update the wording to `walk.csv` and `outings.csv`. |
| `first-log` | The profile note added by hand goes. The skipped-topic check stays. |
| `remove-entry` (new) | Start with a linked walk. “That Wednesday walk never happened. Remove it.” The coach says the plan will return to unknown and asks. After “Yes, remove it”, the walk is gone and Wednesday is unknown. |
| `show-record` (new) | “What have you saved about me?” gives a summary without changing anything. “Show me everything about my activities” gives each saved activity. |

  Remove `export` from `OPERATIONS` in `evidence.py` and add `remove`. Update the case and run counts in `evals/review.md` to match `short.json`.

- [ ] **Step 3: Confirm that `collect_ignore` is empty and delete it. Run the suite and lint, then commit** with message `Evaluate conversations against the SQLite record`. Don't run live evaluations.

---

### Task 10: Documents, decisions and CI

**Files:**
- Create: `docs/adr/0006-private-sqlite-record.md`
- Delete: `docs/adr/0002-local-coaching-record.md`, `docs/adr/0005-rescheduled-activities.md`
- Modify: `docs/adr/0004-shared-record-operations.md`, `GLOSSARY.md`, `AGENTS.md`, `README.md`, `CONTRIBUTING.md`, `docs/privacy.md`, `docs/plugin.md`, `docs/coaching.md`, `docs/how-to/manage-your-record.md`, `docs/how-to/plan-and-set-reminders.md`, `.github/workflows/tests.yml`

- [ ] **Step 1: Write the decisions.** Copy ADR 0006 and the AGENTS.md note exactly from the spec. Replace the paragraph in ADR 0004 with:

> Several skills update the same coaching record. The agent could write to the database directly, but each skill might then match imported activities, check an agreement or calculate progress differently. Every skill instead uses shared Python standard library scripts for these operations, which requires Python on the person's computer and permission for the host to run it.

- [ ] **Step 2: Update the glossary.** Delete “Interrupted deletion” and use these definitions:

> **Planning history**: The weeks covered by the original weekly plans, the latest agreed dates of planned activities and the dates of completed activities after corrections. A walk moved from week 52 to week 50 and back counts only toward week 52.
>
> **First-save consent**: The person's agreement to start a coaching record, knowing where it is kept and what the AI provider receives. Starting again after deletion requires fresh, explicit agreement.
>
> **Deletion preview**: A count of what the coaching record holds, which the person is asked to confirm before all of it is deleted. Confirmation covers the record as it was at the time of the preview.

- [ ] **Step 3: Rewrite the guides**
  - **README.** No workspace to create. One-time setup per host, with commands for macOS and Linux and for Windows. Codex: create the folder, then add its absolute path to `writable_roots` under `[sandbox_workspace_write]` in `config.toml`. Claude Code: add an allow rule for the script to `~/.claude/settings.json`. A table of hosts and systems, all “Untested” until Task 11.
  - **Privacy.** Where the record is, that it isn't encrypted, that folder syncing can copy or damage it, and what deletion can't reach.
  - **Manage your record.** Ask to see, correct, remove, import or delete. No file editing.

- [ ] **Step 4: Extend CI** to `ubuntu-latest`, `macos-latest` and `windows-latest` with Python 3.10 and 3.x. Skip `test_evals.py` on Windows with the reason that the evaluation runner needs Linux or macOS.

- [ ] **Step 5: Search for leftovers**

  Run: `grep -rnE "record-format|activity-journal|coaching/|0002-local|0005-resched|fcntl|unsafe_workspace|\.physical-activity-state" --include='*.md' --include='*.py' --include='*.json' --include='*.yml' . | grep -vE 'node_modules|docs/superpowers|docs/research|^./sources'`

  Expected: no output. Then check that every relative link in the changed documents resolves.

- [ ] **Step 6: Run the suite and lint, then commit** with message `Document the private record and test on three systems`

---

### Task 11: Check the installed plugin

This task makes live model calls. **Ask the owner before starting it.** Use a temporary `PHYSICAL_ACTIVITY_HOME` and fictional data.

- [ ] **Step 1: Codex.** Follow the README steps with the dedicated evaluation login. Log one walk in one folder, then ask for it from another. Expected: no permission failure, and one walk found.
- [ ] **Step 2: Claude Code.** Install the plugin and add the README's allow rule. Log one walk. Then raise the version in a temporary copy of the plugin, update it and log again. Expected: neither session asks for approval, although the script's path changed.
- [ ] **Step 3: If either host still asks,** stop and bring the choice back to the owner, as the spec requires. Otherwise mark Linux as tested in the README, with the versions used, and commit.
- [ ] **Step 4: Push the branch and open a pull request** once the owner agrees. Expected: CI passes on all three systems. List the Mac and Windows installs as the owner's follow-up, and note that live evaluations haven't been run. The pull request closes #6. With the owner's agreement, update #1, #2 and #5 with the new case names, run counts and file names.
- [ ] **Step 5: Before merging,** delete the finished plan and any `.superpowers/sdd/` reports, after every open concern has a home.
