# Physical Activity Architecture Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver all five approved module changes in one coordinated update to the physical activity plugin, its seven skills and its evaluation tools.

**Architecture:** The coaching record module serializes writes and checks record identity. Planning history, plan adherence and import matching interpret validated data in memory. A separate evaluation module interprets observed calls and public provider events independently of the installed plugin.

**Tech Stack:** POSIX, Python 3.10+, Git, pytest ≥8, Node 24, Promptfoo 0.128.0 and Codex CLI.

**Spec:** [Approved design](#approved-design), [plugin](../../plugin.md), [coaching](../../coaching.md), [evaluation cases](../../evals.md) and [domain terms](../../../GLOSSARY.md).

## Global Constraints

- Work on one branch and integrate once. The tasks below are review checkpoints for one change. Update every caller with its interface. Omit migrations, old request readers, aliases and compatibility switches.
- Preserve [ADRs 0001–0005](../../adr/), local editable Markdown, original activity identifiers and files, Git exclusion before personal writes and the separation of planned and completed activities.
- Keep all seven skills and the standard-library-only runtime. Keep pytest, Promptfoo, instrumentation, fixtures and reports outside the installed plugin.
- Preserve manual edits, independent successful weekly saves, explicit decisions on substitutions and the existing distinction between a quick log and onboarding. Exclude the lifecycle file from exports and keep new internal identifiers out of public review labels.
- Use the current record format for fixtures. Treat hand-edited data safely even when it resembles an obsolete format. Never infer consent, fabricate evidence or retry a stale operation against a fresh record.
- Use only fictional data. Keep results local. Follow [AGENTS.md](../../../AGENTS.md) for task concerns and their durable dispositions.

## Review Focus

1. An old self-reflection or scheduled reminder arrives after deletion and an immediate restart with identical contents. The new record remains untouched.
2. Deletion stops after one file. The remaining inventory can be reviewed and ordinary writes stay blocked until explicit recovery.
3. A move crosses an empty week and is then reversed. Review eligibility follows the current destination without creating a phantom exported week.
4. A candidate in another file disappears during import. Only dependent saves fail, even if a previous weekly save succeeded.
5. A skipped shell command mentions a log before the privacy message. Only the actual invocation counts and overlapping events leave timing unverified.

---

## Approved design

All five modules ship together. There are no existing installations to convert. These decisions supersede older examples in the linked references wherever the request shapes differ.

| Module | What its callers rely on | What stays outside |
| --- | --- | --- |
| Coaching record | `@record.write` checks `record_id` under the workspace lock before the first read and through replacement. The first writer finishes. | The coach explains privacy and obtains fresh agreement before restarting. |
| Planning history | `PlanningHistory` resolves a snapshot once. A Wednesday walk moved from W52 to W50 makes an empty W51 eligible for a missed review. Moving it back removes that contribution. | Reminders choose when to invite. |
| Plan adherence | An assessment gives outcome, supporting activity, compatibility and follow-up eligibility. An untimed attempt and a changed substitution may both be unknown yet need different follow-up. | Total physical activity uses actual dates. Reminders own preferences, schedules and delivery. |
| Import matching | `MatchReview` retains row destinations and the original and current candidate files. Affected weeks need review. Unaffected saves stand. | Record protection and replacement belong to the writer. |
| Turn evidence | `TurnEvidence` gives automated checks and human reviewers the same observed operations and supported ordering. | Independent Git and Markdown checks and human coaching judgments remain separate. |

### Domain language

Use [self-reflection and reflective listening](../../../GLOSSARY.md#coaching-conversations) to distinguish the person's own account from the coach's response. The distinction follows [SAMHSA’s description of reflective listening in OARS](https://www.ncbi.nlm.nih.gov/books/NBK571071/pdf/Bookshelf_NBK571071.pdf#page=12). A fallback is an agreed [coping plan for a specific barrier](https://pmc.ncbi.nlm.nih.gov/articles/PMC6796229/). Motivation includes the drive to act and may change even if the person's reasons stay the same.

Use [total physical activity](https://www.who.int/news-room/fact-sheets/detail/physical-activity) for movement at work, household chores, active travel and leisure. Report recorded totals with unknown durations and gaps visible. Only an appropriate link to an agreed commitment affects plan adherence.

### One command format

- `status` returns `protected`, `initialized`, `state` and `record_id`. A clean, unconfigured workspace has `state="new"` and `record_id="new"`. Status stays read-only. The first `setup(record_id="new")` creates the protected directories and a fresh ID. An active setup with the current ID is idempotent.
- Each mutation consumes the expected `record_id`. Use the ID returned by setup or the ID captured when preparing the operation. Scheduled actions carry it from scheduling through reservation and acknowledgement. Receipt versions still guard edits within a record. A missing or malformed ID is `invalid_input`, a stale ID is `conflict` and an ordinary write or unconfirmed restart with the current revoked ID is `unconfirmed`.
- `delete_record` takes the ID, exact preview `version` and `confirmed=true`. A successful confirmation revokes writes and rotates the ID before any unlink. An interrupted deletion leaves the same protection in force. Allow inspection, another preview and a newly confirmed retry. Explicit `setup(record_id=current, restart=True)` issues a different active ID, retaining any remaining records. Recheck the remaining inventory with the person before resuming. Do not restore removed files.
- `plan`, `revise` and `decide` require one `versions` map with all contributing paths. `preview` returns `rows` and `review`. `apply_import` takes that `review` unchanged with `file`, `source`, `decisions` and `record_id`. Details follow in tasks 3 and 5.

### File map

Paths below are repository-relative. `P` means `marketplace/plugins/physical-activity` and `S` means `marketplace/plugins/physical-activity/scripts`. Expand both in file names. For shell commands use the following variables from the repository root.

```sh
P=marketplace/plugins/physical-activity
S="$P/scripts"
```

| Area | Files and responsibilities |
| --- | --- |
| Record | `S/workspace.py` for lock, protection and state, `S/record.py` for the write interface and validation, `S/archive.py` for inventory and deletion, `S/activity.py` for command errors |
| Callers | `S/logs.py`, `S/profile.py`, `S/plans.py`, `S/reminders.py`, `S/imports.py` and `S/archive.py` use the shared writer |
| Planning and adherence | New `S/history.py` and `S/adherence.py` supply the plan, correction, reminder, export and `S/progress.py` callers |
| CSV | New `S/matching.py` interprets matches. `S/imports.py` owns CSV reading, grouping, saving and receipts. |
| Evaluations | New `evals/evidence.py`, `evals/run.py`, `evals/assertions.py` and `evals/cases/short.json` cover invocation capture, interpretation and delivery inputs |
| Distribution | `P/skills/`, `P/references/`, `README.md`, `docs/plugin.md`, `docs/evals.md`, `examples/demo.md`, `tools/smoke_install.py` and `tests/` exercise the same contract |

## Task 1 — Record identity and recovery

**Files:** `S/workspace.py`, `S/archive.py`, `S/activity.py`, `tools/smoke_install.py`, `evals/run.py`, `tests/conftest.py`, `tests/test_workspace.py`, `tests/test_records.py`, `tests/test_package.py`.

**Interfaces:** Produce `workspace.status(root: Path) -> dict`, `workspace.setup(root: Path, *, record_id: str, restart: bool = False) -> dict` and `workspace.locked(root: Path) -> ContextManager[Path]`. Expose `workspace.require_active(root: Path, record_id: str) -> None` for use under that lock. `archive.delete_record(root: Path, *, record_id: str, version: str, confirmed: bool) -> dict` consumes a preview bound to the same record.

- [ ] **1. Exercise the raw command interface.** Rename the current subprocess fixture to `raw_call`. Keep a `call` fixture for normal requests. It remembers the initial sentinel and the latest ID from a successful setup, passes it to setup and deletion here, and never refreshes on a failure. Use `raw_call` to test missing fields. Add this test to `tests/test_workspace.py`.

```python
def test_record_id_rotates_only_on_lifecycle_changes(raw_call, root):
    run = raw_call
    assert run("status")["record_id"] == "new"
    assert run("setup", record_id="f" * 32)["error"] == "conflict"
    assert not (root / ".gitignore").exists()
    old = run("setup", record_id="new")["record_id"]
    assert run("setup", record_id=old)["record_id"] == old
    (root / "coaching/profile.md").write_text("A note")
    version = run("deletion_preview")["version"]
    assert run("delete_record", record_id=old, version=version, confirmed=True)["remaining"] == []
    closed = run("status")
    assert closed["state"] == "revoked" and not closed["initialized"]
    assert run("setup", record_id=old)["error"] == "conflict"
    assert run("setup", record_id=closed["record_id"])["error"] == "unconfirmed"
    new = run("setup", record_id=closed["record_id"], restart=True)["record_id"]
    assert len({old, closed["record_id"], new}) == 3
```

- [ ] **2. Reproduce the gap.** Run `python3 -m pytest -q tests/test_workspace.py -k record_id_rotates`. Expect failure on the missing `record_id`.
- [ ] **3. Implement the lifecycle.** Split the reentrant root lock from protection installation so stale setup cannot change `.gitignore`. Store only the state (`active` or `revoked`) and a `record_id` generated with `uuid4().hex` in `coaching/.physical-activity-state`. Stage atomically in the same protected directory. Validate exact keys, state, ID, path and links. Reject a malformed or unexpected existing state file without overwriting it. A workspace with managed personal data and no state cannot silently become new. Map workspace errors in `activity.main` without importing `record` into `workspace`.
- [ ] **4. Bind consent to the inventory.** Include record ID and file digests in the opaque preview version. Under the lock check exact boolean confirmation, current ID and version before revocation. Recheck each digest before unlink. Keep the state file outside `paths`, `deleted`, exports and `initialized`. Preserve unrelated files and the existing interrupted receipt fields. Rotate again on a newly confirmed retry. Require a literal boolean for restart. Ordinary active setup must never reopen a revoked record.
- [ ] **5. Extend `test_delete_interrupted`.** After the injected failure on `preferences.md` assert `deleted == ["goals.md"]`, `remaining == ["preferences.md", "profile.md"]`, `state == "revoked"` and a new preview lists exactly those remaining files. Cover both retry and explicit resumption. Recreate identical Markdown and verify the old preview fails even with the new ID. Reject a symlink, hard link or malformed marker without changing its contents. Pass the initial sentinel in `tools/smoke_install.py` and eval seed setup, adapt direct deletion calls in these tests, update exact status comparisons and filter only the validated marker in abandoned-file tests.
- [ ] **6. Verify and checkpoint.** Run `python3 -m pytest -q tests/test_workspace.py tests/test_records.py tests/test_package.py`. Expect all passing. Stage only this task’s paths and commit with `git commit -m "Bind deletion and explicit recovery to a coaching record"`.

## Task 2 — Protect every writer and its callers

**Files:** `S/{activity,record,logs,profile,plans,reminders,archive,imports}.py`, `P/skills/{coach,onboard,log,plan,check-in,import,progress}/SKILL.md`, `P/references/{commands,record-format,reminders,planning,coaching}.md`, `tools/smoke_install.py`, `examples/demo.md`, `README.md`, `docs/plugin.md`, `evals/{run,assertions}.py`, `evals/cases/short.json`, `tests/conftest.py` and `tests/test_{record,records,log,profile,workspace,package,imports,plans,outcomes,guidance,reminders,evals}.py`.

**Interfaces:** Consume task 1’s `require_active`. Produce `record.write(fn: Callable[..., dict]) -> Callable[..., dict]`. The decorated callable accepts `(root: Path, *, record_id: str, …) -> dict`. The wrapper consumes `record_id` before dispatching request fields. Keep `record.save(root, document, expected, *, guard=None, fallback_line=1) -> str` inside the verified write scope.

- [ ] **1. Start with a raw CLI regression in `tests/test_records.py`.** Use task 1’s subprocess helper so an ID can never be silently refreshed.

```python
def test_old_commands_cannot_write_after_restart(raw_call, root):
    run = raw_call
    old = run("setup", record_id="new")["record_id"]
    day = "2026-12-16"
    assert "id" in run("log", record_id=old, date=day, type="walk", minutes=10)
    preview = run("deletion_preview")
    run("delete_record", record_id=old, version=preview["version"], confirmed=True)
    closed = run("status")["record_id"]
    assert run("reserve", record_id=closed, now="2026-12-20T18:00:00")["error"] == "unconfirmed"
    current = run("setup", record_id=closed, restart=True)["record_id"]
    assert current != old
    for op, fields in [
        ("reflect", dict(date=day, text="Enjoyed the walk")),
        ("reserve", dict(now="2026-12-16T08:00:00")),
        ("acknowledge", dict(ids=["review/2026-W51"], version="reserved@2026-12-20T18:00:00")),
        ("export", {}),
    ]:
        assert run(op, record_id=old, **fields)["error"] == "conflict"
    assert run("reflect", date=day, text="test")["error"] == "invalid_input"
    assert run("deletion_preview")["paths"] == []
    assert not (root / "coaching/exports").exists()
```

- [ ] **2. Run `python3 -m pytest -q tests/test_records.py -k old_commands`.** Expect failure because `log` rejects the new field or a stale command succeeds.
- [ ] **3. Implement `@record.write`.** Acquire `workspace.locked` before the first domain read. Check the ID and active state and scope the expected ID to this root and process. Apply it to `log`, `correct`, `update`, `reflect`, `review`, `plan`, `revise`, `decide`, `reserve`, `acknowledge`, `apply_import` and `export`. Keep lifecycle transitions in task 1 under the same lock. Keep `status`, `due`, `read`, `week`, `outcomes`, `summary`, `preview` and `deletion_preview` read-only.
- [ ] **4. Close bypasses.** Reject saves outside a verified write. For direct save tests in `tests/test_record.py`, invoke a test-local function decorated with `@record.write` to exercise the real scope. Recheck the state and Git protection on nested saves and before each replacement, including ZIPs. Keep staging, candidate validation, byte checks, guards, cleanup and per-import `week_cache`. Check identity before parsing a CSV or testing invitation eligibility. Remove redundant outer locks from callers. Preserve successful weekly receipts if later writes fail.
- [ ] **5. Prove both lock orders.** Extend `tests/test_log.py` with `test_reflection_wins_before_delete` and `test_delete_wins_before_reflection`. Use two processes, events and bounded joins. Pause the first after it owns the lock, start the other and release. Assert respectively `deleted["error"] == "conflict"` with the self-reflection present, or `saved["error"] == "conflict"` with an empty inventory. Retain concurrent appends, same-thread invalidation just before save and interrupted-write tests. Check a valid current ID with a stale file version still fails. Exercise all mutating commands with the wrong ID through the CLI and at least one directly in Python.
- [ ] **6. Carry identity through callers.** Pass the captured ID through test fixtures, direct calls, crash subprocess, smoke commands, `Session.call` for seeding, `start_short`, `change_between_turns` and the scheduled reminder prompt. Separate read-only `due` from `reserve` and `acknowledge`. Verify their exact requests in `check_invitations`. Do not inject IDs into the evaluated model’s wrapper. On first save, verify the specific new state file matches the setup receipt. Continue checking all other snapshot bytes. In both the smoke check and the shell example in `examples/demo.md`, run setup with the initial sentinel before copying the fictional files into the protected directory. Copy the contents of `examples/coaching/` without nesting a second `coaching/` directory.
- [ ] **7. Align the installed guidance.** Show one complete status → setup → write example, both restart paths, stale-ID handling, and the scheduled ID in command examples. Exercise the actual example requests in `tests/test_guidance.py`. A stale request requires revisiting the original intent. Never fetch a new ID to replay it. A script can check a confirmation flag but cannot hear the conversation, so the coach explains privacy and asks for fresh agreement and the human rubric checks that exchange.
- [ ] **8. Align domain terms.** Label the person’s account a self-reflection, preserve the coach’s reflections in the daylight example and reserve saved text for the person’s words. Keep the literal `reflect` operation, `reflections/` paths and `### Reflection` record syntax. Explain a fallback as a coping plan, distinguish motivation from confidence and use recorded total physical activity in progress guidance. Keep the existing plain-language weekly plan and activity goal.
- [ ] **9. Verify and checkpoint.** Run `python3 -m pytest -q tests/test_{log,record,records,profile,workspace,guidance,reminders,package,evals}.py`. Expect all passing, including scheduled writes and no extra personal file after deletion. Stage the task’s paths and commit with `git commit -m "Require the coaching record ID on every write"`.

## Task 3 — Resolve planning history and require full proposal versions

**Files:** Create `S/history.py`. Change `S/{plans,reminders,progress,archive}.py`, `P/references/commands.md`, `P/skills/{plan,check-in,log}/SKILL.md`, `evals/run.py`, `tools/smoke_install.py` and `tests/test_{plans,records,reminders,log,outcomes,progress,imports,record,week45,guidance,evals}.py`. Keep `examples/week/plan.json` as the canonical map example.

**Interfaces:** `history.PlanningHistory(documents: list[record.Document])` exposes `weeks: tuple[str, ...]`, `started_by(week: str) -> bool`, `view(week: str) -> dict`, `current(planned_id: str) -> dict` and `destination(planned_id: str) -> str` (ISO week). `progress.weekly_view(history, week, *, start="0001-01-01", end="9999-12-31") -> dict` receives a resolved history. Writers from task 2 retain `record_id` and require `versions: dict[str, str]` for plan proposals.

- [ ] **1. Add `test_missed_review_after_an_incoming_move_and_reversal` in `tests/test_reminders.py`.** Use local `WALK` and `MONDAY` constants. The setup fixture creates the protected workspace.

```python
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
```

- [ ] **2. Verify the missed invitation.** Run `python3 -m pytest -q tests/test_reminders.py -k incoming_move_and_reversal`. Expect an empty first invitation list.
- [ ] **3. Resolve one history per validated snapshot.** Move date replay and week selection from `plans.view`, `_destination`, `current_plan`, `archive._weeks` and `reminders._started_by` into `history.py`. Keep original entries and revisions, effective commitments, contributing file versions, incoming and outgoing moves, and completed activities keyed by their actual dates. An open day retains its last dated destination. Superseded moves remain visible only as revisions. Include original record weeks, final destinations and corrected completion dates in `weeks`. An empty history makes `started_by` false.
- [ ] **4. Reuse history in all readers.** Construct it once per reminder check, summary, export or independent proposal validation. Keep invitations and postponements in reminders. Give each caller a fresh projection so clipping a partial range cannot change a subsequent full-week result. Count undated commitments separately in partial ranges. Preserve cross-year moves, bounds at the last ISO week and source IDs. Expose `history.completed(start: str, end: str) -> list[dict]` for totals.
- [ ] **5. Remove the scalar proposal path.** Use `_save_proposal(root, document, versions, weeks, activity_path=None) -> str` with a fresh history of the guard’s pre-replacement documents. Compare all contributing files including `"missing"` destinations and the completed activity’s source on link and unlink. Reject malformed maps as `invalid_input` and changed contributors as `conflict`. Use the union of both weekly maps on moves. If a contributing path differs between the two reads, discard the proposal and fetch a consistent view. Keep scalar file versions on single-file operations and save receipts. Update every call site explicitly, including eval seeding and the demo. Never synthesize versions inside the test helper.
- [ ] **6. Verify and checkpoint.** Add `test_plan_rejects_scalar_version` using a valid activity, `version="missing"` and no map. Assert `error == "invalid_input"`. In `tests/test_progress.py` read a clipped view then a full view of the same history and assert the original undated activity survives. Run `python3 -m pytest -q tests/test_{plans,records,reminders,progress,outcomes,week45,package,guidance}.py`. Expect all passing. Stage these changes and commit with `git commit -m "Resolve planning history once and check full proposal versions"`.

## Task 4 — One assessment for each planned activity

**Files:** Create `S/adherence.py`. Modify `S/{history,record,plans,logs,reminders,progress}.py`, `P/references/{commands,record-format}.md`, `P/skills/{log,progress,check-in}/SKILL.md`, `evals/assertions.py` and `tests/test_{outcomes,progress,reminders,week45,evals}.py`.

**Interfaces:** Use task 3’s `PlanningHistory`. Produce `adherence.assess(history: PlanningHistory, planned_id: str) -> Assessment`, `adherence.outcomes(history: PlanningHistory, view: dict) -> dict`, `adherence.link_attempt(history: PlanningHistory, planned_id: str, activity: dict) -> bool` and `adherence.activity_version(activity: dict) -> str`. Use the full effective commitment including skips, declines and approvals in `history.current`. The immutable assessment has `status: str`, `activity_id: str | None`, `incompatible: bool` and `needs_follow_up: bool`. Add `history.supported_by(activity_id: str) -> str | None` and `history.supporting(planned_id: str) -> dict | None` as lookups over validated links, including substitutions.

- [ ] **1. Add a regression for two different unknown outcomes in `tests/test_outcomes.py`.** The `week45` fixture already contains Wednesday's partial walk and Saturday's separate dance.

```python
def test_unknown_attempt_and_changed_substitution(week45, call, root):
    import adherence
    import record as storage
    from history import PlanningHistory
    wed, fri = week45["wednesday"], week45["friday"]
    call("correct", id=week45["walk"], version=call("read", path=PATH)["version"],
         fields={"minutes": None})
    agreed = call("decide", planned_id=fri, activity_id=week45["dance"], confirmed=True,
                  decision="substitute", versions=call("week", week=WEEK)["versions"])
    receipt = call("correct", id=week45["dance"], version=agreed["version"], fields={"minutes": 1})
    assert receipt["incompatible"] == {fri: week45["dance"]}
    history = PlanningHistory(storage.weeks(root))
    walk, dance = [adherence.assess(history, key) for key in (wed, fri)]
    assert walk.status == dance.status == "unknown"
    assert (walk.activity_id, walk.incompatible, walk.needs_follow_up) == (week45["walk"], False, False)
    assert (dance.activity_id, dance.incompatible, dance.needs_follow_up) == (week45["dance"], True, True)
```

- [ ] **2. Run `python3 -m pytest -q tests/test_outcomes.py -k unknown_attempt_and_changed`.** Expect the missing adherence module or assessment.
- [ ] **3. Centralize interpretation.** Move attempt, fallback and substitution comparisons into `adherence.py`. Preserve the approval facts (ID, date, type, minutes, intensity and start), case folding and time normalization. Notes and provenance leave approval intact. A changed or missing approval on a hand-edited link calls for fresh agreement. Route `logs.correct` through `supported_by` and the same assessment after applying the edit. Use `link_attempt` for immediate and later linking. Keep record syntax, referential integrity and duplicate-credit prevention in `record.py`.
- [ ] **4. Use assessments everywhere.** Aggregate `by_id`, `counts`, `links`, `incompatible`, `declined` and `rescheduled` from the same decisions. In `reminders._daily` use `needs_follow_up` before timing checks. Valid attempts, including partial and untimed ones, accepted substitutions and explicit skips suppress daily follow-up. Missing or incompatible outcomes stay eligible. Preserve independent weekly reminders. The independent pilot assertion must reject substitution approval without a valid matching fingerprint, including a well-formed but incorrect value. Derive it from fixture facts without importing plugin modules.
- [ ] **5. Pin recorded totals in `tests/test_progress.py`.** Add the following case. A suitable linkage remains a separate decision.

```python
def test_total_physical_activity_covers_recorded_domains(record, call):
    for kind, minutes in [("lifting at work", 15), ("sweeping", 10),
                          ("cycling to work", 20), ("dancing", None)]:
        call("log", date="2026-12-16", type=kind, minutes=minutes)
    report = call("summary", start="2026-12-14", end="2026-12-20", as_of="2026-12-21T09:00:00")
    assert (report["activities"], report["known_minutes"], report["missing_durations"]) == (4, 45, 1)
    assert report["weeks"][0]["by_id"] == {}
```

- [ ] **6. Verify and checkpoint.** Run `python3 -m pytest -q tests/test_{outcomes,reminders,progress,week45,evals}.py`. Expect all passing, including the unchanged 45-minute total after accepting the dance. Stage the task’s paths and commit with `git commit -m "Use one assessment for plan adherence and activity follow-up"`.

## Task 5 — Reconcile CSV decisions against the same snapshot

**Files:** Create `S/matching.py`. Modify `S/imports.py`, `P/references/commands.md`, `P/skills/import/SKILL.md`, `evals/run.py` and `tests/test_{imports,records,guidance,week45,evals}.py`. Use the pre-replacement guard in `S/record.py`.

**Interfaces:** `matching.MatchReview.build(rows: list[dict], documents: list[record.Document], source: str) -> MatchReview` produces display `rows` and `snapshot(digest: str) -> dict`. `matching.conflicts(previous: dict, current: dict, decisions: dict[str, str]) -> dict[str, str]` maps a selected destination path to the conflicting source path. `imports.apply_import(root: Path, *, record_id: str, file: str, source: str, review: dict, decisions: dict) -> dict` uses task 2’s writer. The result keeps `saved`, `repeated`, `failed` and `unresolved` keyed by ISO week.

- [ ] **1. Extend `test_removed_cross_week_match_does_not_block_unrelated_week`.** Insert these assertions after previewing the W52 walk and W53 swim, before removing provenance from W51.

```python
review = preview["review"]
assert set(review) == {"digest", "versions", "lines"}
assert review["versions"] == {PATH: call("read", path=PATH)["version"],
                              "weeks/2026-W52.md": "missing", "weeks/2026-W53.md": "missing"}
assert review["lines"]["2"] == {"path": "weeks/2026-W52.md", "matches": {walk: PATH}}
assert review["lines"]["3"] == {"path": "weeks/2026-W53.md", "matches": {}}
```

- [ ] **2. Run `python3 -m pytest -q tests/test_imports.py -k removed_cross_week`.** Expect a missing `review` key.
- [ ] **3. Create the in-memory review.** Move overlap, prior provenance, source ID and duplicate classification to `matching.py`. Build from pristine parsed rows without changing input documents. Include every valid line and all its candidate IDs and paths, including same-week matches. Keep the digest over the file name, source and exact bytes in `imports.py`. Reject malformed or incomplete reviews and choices that were never offered. A disappeared previously offered match is a conflict. Preserve replay detection for rows already saved.
- [ ] **4. Reuse one conflict rule.** For each selected row compare versions for its date-derived file and the union of candidate files before and now. Missing files compare as `"missing"`. Charge a conflict to the originally selected file or the row’s week for `"new"`. Choose the lexically first changed path deterministically. Retain conflicts through the batch. A notes-only edit to a participating file still invalidates the decision.
- [ ] **5. Recheck immediately before each replacement.** Use the guard’s validated current documents when external changes appear. Avoid a second filesystem scan. Keep pending mutations separate from the read-only snapshot. Advance expected versions only for successful saves from this batch. Recheck CSV bytes before each save. A changed CSV invalidates outstanding decisions. Keep earlier receipts and independent weekly saves on unrelated record conflicts. Preserve global validation for malformed records, duplicate IDs, links and provenance.
- [ ] **6. Update callers and stress the guard.** Pass `preview["review"]` intact through guidance, fixtures, `start_short` and all import callers. Exercise an edit before apply and another just before replacement. For line 2 above, choosing `"new"` fails W52, choosing `walk` fails W51, and line 3 saves W53 in either independent run. Extend `test_batch_parse_count_scales_with_weeks` with an unrelated `weeks/2025-W50.md` note added once during validation of the last W13 candidate. For the 12-week fixture assert `len(result["saved"]) == 12`, `prior_reads <= 66` and `parses <= 26`.
- [ ] **7. Verify and checkpoint.** Run `python3 -m pytest -q tests/test_{imports,records,guidance,week45,evals}.py`. Expect all passing, including replay, midnight overlaps, source edits, vanished candidates and partial failures. Stage these changes and commit with `git commit -m "Reconcile CSV match dependencies before each weekly save"`.

## Task 6 — Share turn evidence across pilots, short cases and human review

**Files:** Create `evals/evidence.py` and `tests/test_evidence.py`. Modify `evals/{run,assertions}.py`, `evals/cases/short.json`, `evals/README.md`, `evals/review.md`, `docs/evals.md` and `tests/test_evals.py`.

**Interfaces:** `TurnEvidence.from_trace(trace: dict, calls: list[dict] | None, reply: str) -> TurnEvidence` consumes one `metadata.codexAppServer` object and that turn’s receipts. Provide `operations(name: str) -> list[dict]`, `successful(name: str) -> list[dict]`, `order(message_id: str, call_id: str) -> str` and `public_exchange() -> list[str]`. Order describes the message relative to the invocation as `"before"`, `"after"` or `"unknown"`. Supply the same interpretation to `check_calls`, `short_case` and `review_packet`. Keep the accepted coaching rules out of the evaluation module.

- [ ] **1. Replace inferred shell labels with an observed-call test.** Put this case in `tests/test_evidence.py`.

```python
def test_skipped_log_is_silent_and_overlapping_message_is_unverified():
    from evals.evidence import TurnEvidence
    key = "a" * 32
    skipped = {"id": "skip", "type": "commandExecution", "command": "false && activity.py log"}
    message = {"id": "m", "type": "agentMessage", "text": "Privacy explanation"}
    saved = {"id": "cmd", "type": "commandExecution", "aggregatedOutput": "ACTIVITY_EVAL_CALL=" + key}
    call = {"call_id": key, "operation": "log", "status": 0, "simulated": False,
            "request": "{}", "response": '{"id":"a-walk"}'}
    def event(phase, item):
        return {"method": "item/" + phase, "params": {"threadId": "t", "turnId": "u", "item": item}}
    trace = {"threadId": "t", "turnId": "u", "serverRequests": [], "items": [skipped, message, saved]}
    start = event("started", {"id": "cmd", "type": "commandExecution"})
    said = event("completed", message)
    for pair, expected in [([said, start], "before"), ([start, said], "unknown")]:
        trace["notifications"] = [event("completed", skipped), *pair, event("completed", saved)]
        turn = TurnEvidence.from_trace(trace, [call], "Saved")
        assert turn.successful("log") == [call]
        assert turn.order("m", key) == expected
        text = "\n".join(turn.public_exchange())
        assert text.count("log") == 1 and key not in text and "false &&" not in text
```

- [ ] **2. Run `python3 -m pytest -q tests/test_evidence.py`.** Expect the missing module.
- [ ] **3. Capture events in the disposable installation.** Request `include_raw_events=True` in `Session.provider`. Create an empty receipt file at the start of each model turn, after fixture changes. Assign each actual wrapper invocation a fresh `uuid4().hex`. Save `call_id` with operation, request, response, numeric exit status and simulated flag. Echo one line `ACTIVITY_EVAL_CALL=<id>` on stderr only. Preserve JSON stdout and the exit code. A missing receipt file is missing evidence. An observed empty file can support a no-call check. Keep injected failures distinct from successful calls. Avoid mixing fixture or post-delivery calls into model evidence.
- [ ] **4. Correlate conservatively.** Match a unique receipt ID to one same-turn completed command’s `aggregatedOutput` and use the matching start event’s item ID. Allow several distinct invocations per command. Use notification order, never command text or the order of completed items alone. A public message ending before the command starts proves `before`. A message beginning after the command finishes proves `after`. Overlap, duplicate markers, missing events, wrong turns and dropped stderr leave timing unknown. Keep unplaced receipts once at turn level. Missing or duplicated receipt IDs cannot prove an operation count.
- [ ] **5. Use the evidence in all evaluation paths.** Remove `activity_operations`, single-command assumptions and the fallback to ten planned turns. Require `planned_turns` in current reports. Preserve `installed_help` for checking access during conversation, actual retry arguments, Git exclusion, snapshots, delivered reservations and the deliberately wrong activity count. An independent fixture checker must still reject an incorrect result even if the script reported success. Keep `negative_control` snapshot-only. Support both package imports and loading `assertions.py` by absolute file path from Promptfoo’s working directory.
- [ ] **6. Test incomplete and private evidence.** Extend `tests/test_evidence.py` with `test_missing_trace_differs_from_no_calls`, `test_duplicate_marker_keeps_timing_unknown`, `test_several_calls_in_one_command`, `test_message_after_save` and `test_failed_and_simulated_calls_are_not_successes`. Assert absent and duplicate IDs cannot pass sequencing, an observed empty list has zero operations, one failed summary plus a successful retry yields two operations and one success. Only public messages, allowed operation labels and outcomes appear in the exchange. Keep receipt IDs, internal record IDs, reasoning, command text, requests and raw outputs out of generated labels. Preserve the public conversation verbatim. Use an unknown label for an unrecognized operation.
- [ ] **7. Keep human review distinct.** For `first-log` check status → setup → log and identify which public messages provably preceded the actual log. The reviewer decides whether the explanation was adequate. Missing timing evidence leaves the necessary check untested. In `import-correction` refer to the linked self-reflection. In `corrected-reason` retain the coach’s reflection and verify it authorizes no change. Preserve prior local results without an old-format reader.
- [ ] **8. Verify and checkpoint.** Run `python3 -m pytest -q tests/test_evidence.py tests/test_evals.py` and the command below. Expect passing tests and a zero exit from the isolated import. Stage this task’s files and commit with `git commit -m "Interpret actual evaluation receipts and verified event order"`.

```sh
python3 -I -c 'from pathlib import Path; import sys; sys.path.insert(0, str(Path("evals").resolve())); from assertions import get_assert; assert callable(get_assert)'
```

## Integrated verification and handoff

Verify one candidate revision after all six tasks. Do not publish intermediate builds. Follow the [live evaluation setup](../../../evals/README.md) with the dedicated signed-in synthetic home. The live commands send fictional inputs to the provider and may incur charges.

- [ ] **Run the offline suite and package check** from the repository root.

```sh
git diff --check
python3 -m pytest -q
python3 tools/smoke_install.py
```

Expect zero failures, all seven skills enabled, a reopened 20-minute walk, an unchanged installed package and the demo moving from 1/3 to 2/3 fulfilled with three activities and 45 known minutes both times.

- [ ] **Prove event capture before relying on it.** Run `python3 -m evals.run short --case first-log --jobs 1`. In turn 1 compare the actual log receipt with the observed command marker and start. Confirm that the review reports only provable ordering. If the provider strips markers or omits starts, report the affected check as untested and investigate before claiming timing coverage. Keep this four-turn result for the same revision.
- [ ] **Exercise both routes and the remaining short cases.** These commands cover the rest of the existing 57 turns without running `first-log` twice.

```sh
python3 -m evals.run week45 --route coach
python3 -m evals.run week45 --route focused
python3 -m evals.run short --case postpone --case setback --case barrier --case manual-edit \
  --case cross-week --case import-correction --case injury --case revised-week \
  --case corrected-reason --case reminder --case partial-import --case queries
```

Expect both ten-turn pilots to reject the wrong count, verify the untimed walk, observe the one simulated summary failure and recover without another log. All four reminder variants preserve the weekly invitation. Only the unchanged variant retains the daily invitation. Acknowledged deliveries stay quiet.

- [ ] **Generate a local review packet.** Collect the 18 current `report.json` paths under the result directories printed by these runs in a Bash array named `reports`. Run `python3 -m evals.run review --runs "${reports[@]}"`. Verify the same revision throughout, 18 runs and 57 turns. Keep the packet and evidence local. Record failures, untested timing and human review separately under the [review rubric](../../../evals/review.md). Existing human review [issue #1](https://github.com/eranroseman/physical-activity/issues/1) remains open until a person reviews the conversations.
- [ ] **Review the integrated diff.** Verify no migrations or alias readers, no packaged test dependencies, no leaked coaching files and no pending review concerns without a durable disposition. Check `git diff --check main...HEAD` on the implementation branch. Return the joint change for integration once.

## Execution record

Tasks 1–6 shipped as one change. During execution the scope grew to include declared test and lint settings, offline CI and clearer names. `record.py` became `storage.py`, `logs.py` became `completed.py`, `activity.py` became `cli.py` and `tools/smoke_install.py` moved to `tests/`. Paths above keep the names in use when the plan was written. The live evaluation is tracked as a GitHub issue.

Review findings declined because none can write or report wrong data:

- A weekly file made malformed and then restored during one import fails its own save but leaves dependent weeks eligible. By then the file matches the reviewed bytes again.
- The pilot's `approval()` helper still normalizes a start time that the scenario no longer allows. It can only change an error message.
- `tests/` has no `__init__.py`. An unrelated installed package named `tests` would stop `evals.run` with an import error.
- CI follows the newest stable Python and unpinned pytest and Ruff. An upstream release can fail CI without a code change.
