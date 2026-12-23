# Physical Activity v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Install a personal Codex coach that can save a first walk, help someone agree on a weekly plan, learn from changes and report progress they can verify.

**Architecture:** Seven skills share one Python command. It edits the person's local Markdown and derives reports from the same entries for every skill. Codex handles conversation and optional scheduling, while a separate evaluation workspace tests the installed package.

**Tech Stack:** Codex, Markdown, Python standard library, Git, pytest for offline tests, Promptfoo with `openai:codex-app-server` and human review for live conversations.

**Spec:** [Plugin design](../../plugin.md), [coaching method](../../coaching.md), [evaluation cases](../../evals.md), [glossary](../../../GLOSSARY.md) and [ADRs 0001–0005](../../coaching.md#design-decisions). Before implementation in a separate worktree, verify it contains the approved versions of these files and the plan. A new worktree from a commit omits uncommitted design changes.

## Global Constraints

- Ship exactly `coach`, `onboard`, `plan`, `log`, `check-in`, `progress` and `import`. Keep test tools, fixtures and results outside the installed plugin.
- Use original coaching guidance. Keep the method portable. No archived conversations, plugin telemetry, external storage or fitness-service connections.
- Explain local storage and configured provider processing before the first save. Verify Git exclusion before writing personal data. Keep the editable record under `coaching/` in the person's workspace.
- Save explicit activity reports immediately. Ask before giving advice. Require agreement for plan and goal changes and substitutions. Respect a refusal across conversations.
- Weeks run Monday through Sunday. The default review is Sunday at 6 PM local time. Daily reminders start disabled.
- Keep plan adherence, overall activity and consistency distinct. Missing information stays unknown. A fallback counts when its agreed condition applies.
- Use only fictional data in tests and demos. No diagnosis or medical treatment. Apply the [conduct rubric](../../evals.md#recommended-release-checks) to the actual conversation.

## Review Focus

1. A previously tracked record or a symlink under `coaching/` must stop a write before it exposes personal information (Task 1).
2. A manual note containing Markdown headings, punctuation or non-ASCII text must survive an unrelated edit byte for byte (Task 2).
3. A Sunday move into the next ISO week-year must leave one active commitment after reopening and exporting (Tasks 5 and 10).
4. Two genuine same-day walks with indistinguishable CSV rows and no source ID must both survive replay after clarification (Task 7).
5. A reminder that was valid when queued must disappear after a move, completion or opt-out without suppressing another due invitation (Task 9).

---

## Delivery sequence

| Milestone | Tasks | Evidence before continuing |
| --- | --- | --- |
| First useful install | 1–3 | A fresh install saves a 20-minute walk without onboarding. Reopening finds exactly one walk. |
| Trustworthy weekly record | 4–8 | The CLI reproduces the [45-minute week](../../evals.md#the-45-minute-week) through replay, corrections, substitution and summary retry. |
| Complete coaching experience | 9–12 | All seven installed skills share the same record. Reminders, export and deletion work in a disposable workspace. |
| Release evidence | 13–15 | Two live routes through the week, 13 short cases, human judgments and a clean installation demo. |

Work in order through Task 8. Its end-to-end test needs the CSV replay from Task 7. After Task 8, reminders and record management can proceed independently if changes to the shared command files are coordinated. Run the live pilot before spending model calls on the short cases.

## File map and conventions

Use `P=marketplace/plugins/physical-activity` and `S=$P/scripts` from the repository root in the paths and commands below. The standalone `marketplace/` directory is the local install source. Only the plugin directory travels into the installed cache.

| Files | Owns |
| --- | --- |
| `marketplace/.agents/plugins/marketplace.json`, `$P/plugin.json` | Local discovery and portable package metadata |
| `$P/skills/<name>/SKILL.md`, `$P/references/*.md` | Entry points, original coaching guidance and script instructions |
| `$S/activity.py`, `$S/workspace.py`, `$S/record.py` | JSON command boundary, workspace protection, parsing and atomic writes |
| `$S/logs.py`, `$S/profile.py`, `$S/plans.py`, `$S/imports.py` | Completed activities, profile and reviews, commitments and links, CSV decisions |
| `$S/progress.py`, `$S/reminders.py`, `$S/archive.py` | Shared summaries, due invitations, export and deletion |
| `tests/`, `examples/`, `evals/`, `tools/` | Offline tests, fictional data, live runner and installation checks |

**Command contract.** From the user's workspace run `python3 -B <installed-plugin>/scripts/activity.py <operation>` with one JSON object on stdin. Resolve the script from the installed skill directory via `../../scripts/activity.py`. Keep the process working directory at the workspace root. All operations below use this boundary. In signatures, dates and times are local ISO strings, identifiers are opaque strings, and objects are JSON dictionaries. Optional fields may be omitted.

- Return one JSON object on stdout. Exit 0 on success. On invalid input or conflict return `{"error":"…","path":"…","line":1}` with a nonzero exit, including path and line when applicable. Avoid echoing personal content in errors.
- In pytest, `root: Path` is a new temporary Git workspace. `call(op: str, **fields) -> dict` runs that command as a subprocess there, checks exit status against the JSON result and returns it. Run `setup` in the fixture for record tests. First-use and unsafe-workspace tests start before setup. Test snippets below give the named assertions. Build the described inputs inside each test or its fixture.
- Run the specified pytest command before implementation and confirm the named behavior fails, then repeat it after implementation. A setup error unrelated to the test is a blocker to fix. At each milestone run `python3 -m pytest -q`. Install pytest only in the development environment. Stage only the files named in each task for its proposed commit.

## First useful install

### Task 1: Protect the workspace before the first save

**Files:** Create `$S/activity.py`, `$S/workspace.py`, `tests/conftest.py`, `tests/test_workspace.py` and `requirements-dev.txt`. Extend the repository `.gitignore` for Python build and test artifacts.

**Interfaces:** Provide read-only `status() -> {initialized: bool, protected: bool}` and `setup() -> {protected: bool, created: list[str]}`. Set `initialized` only when the record contains saved data so interrupted setup cannot bypass the first-save explanation. Expose `ensure_protected(root: Path) -> None` to every writer.

- [ ] **1.** Write `test_first_save_protection` with the empty workspace and `test_unsafe_workspace` parameterized over a tracked file and an escaping symlink.

```python
assert not call("status")["initialized"]
assert not (root / "coaching").exists()
assert call("setup")["protected"] is True
assert call("setup")["created"] == []
# In each unsafe workspace
assert call("setup")["error"] == "unsafe_workspace"
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_workspace.py`. Expect the protection checks to fail.
- [ ] **3.** Implement the CLI and workspace checks. Preserve existing ignore entries, add an anchored `/coaching/` to the workspace's `.gitignore` when needed, check tracked paths with `git ls-files` and verify exclusions with `git check-ignore` for records and imports. In a plain folder install the exclusion for future Git use without initializing Git. Distinguish a Git command failure from a plain folder. Reject unsafe paths before following them, including symlinks and paths outside the managed tree. Setup creates only missing directories. Repeat protection checks before writes, including after manual changes.
- [ ] **4.** Repeat the command. Expect passing tests including a failed exclusion check with no personal files created, a plain folder and an unchanged existing ignore file on repeat.
- [ ] **5.** Commit the listed files as `Protect the coaching workspace before writing personal data`.

### Task 2: Save, reopen and correct a completed activity

**Files:** Create `$S/record.py`, `$S/logs.py`, `tests/test_log.py`, `tests/test_record.py` and `$P/references/record-format.md`. Extend `$S/activity.py`.

**Interfaces:** Consume `ensure_protected`. Provide `log(date: str, type: str, minutes: int | null, start?: str, intensity?: str, notes?: str) -> {id, path, version}`, `read(path: str) -> {entries, version}` and `correct(id: str, version: str, fields: dict) -> {id, path, version}`. Shared functions are `load(root: Path, path: str) -> Document` and `save(root: Path, document: Document, expected: str) -> str` returning the new version. A document holds original bytes, entries with line spans and a version digest.

- [ ] **1.** Write `test_reopen_quick_log` after setup, and `test_preserve_manual_edit` with a hand-edited note containing `### My notes`, accents, a colon and CRLF. Keep the original version for a stale correction.

```python
r = call("log", date="2026-12-14", type="walk", minutes=20)
assert r["path"] == "weeks/2026-W51.md"
assert call("read", path=r["path"])["entries"][0]["id"] == r["id"]
# After the manual edit
assert call("correct", id=r["id"], version=r["version"], fields={"minutes": 25})["error"] == "conflict"
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_record.py tests/test_log.py`. Expect missing log, read and conflict behavior.
- [ ] **3.** Define one worked Markdown example in the reference. Use UTF-8, headings such as `### Completed [a-<uuid>]`, named bullet fields, ISO dates and explicit unknown durations. Keep free notes outside recognized field spans. Only parse exact entry headings and field names. Escape multiline field values reversibly so imported text cannot create entries. Reject malformed managed fields, duplicate IDs and broken links with locations.
- [ ] **4.** Implement the three commands. Allocate stable IDs, derive filenames from ISO week-years and patch only affected spans. Serialize plugin writers, compare the latest bytes with the expected digest, validate the candidate, then replace from a temporary file in the same directory. Report the affected line on conflict. An unrelated editor can still race a final check, so minimize the interval before replacement.
- [ ] **5.** Repeat the command. Expect the stale write to preserve every byte and a fresh correction to preserve unrelated notes. Test concurrent script writers, interrupted replacement, a walk of unknown duration and two distinct same-day walks.
- [ ] **6.** Commit as `Log and correct activities in editable weekly Markdown`.

### Task 3: Install the first skill from a local marketplace

**Files:** Create `marketplace/.agents/plugins/marketplace.json`, `$P/plugin.json`, `$P/skills/log/SKILL.md`, `$P/references/commands.md`, `tools/smoke_install.py` and `tests/test_package.py`.

**Interfaces:** Consume `status`, `setup`, `log` and `read`. Provide `install(source: Path, home: Path) -> Path` in `tools/smoke_install.py` for the live harness. It returns the installed plugin directory.

- [ ] **1.** Write `test_portable_log_skill` to read the two JSON files and resolve the skill's command path from the declared source.

```python
assert manifest["name"] == "physical-activity"
assert entry["source"] == {"source": "local", "path": "./plugins/physical-activity"}
assert (skill_dir / "../../scripts/activity.py").resolve() == plugin / "scripts/activity.py"
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_package.py`. Expect missing package metadata.
- [ ] **3.** Use the [portable plugin layout](https://developers.openai.com/plugins/build/plugins) with root `plugin.json`, Agent Plugins 1.0 schema, version `0.1.0` and skill frontmatter with name and description. Name the marketplace `activity-local`, with installation `AVAILABLE`, authentication `ON_INSTALL` and category `Productivity`. Instruct `log` to give the first-save privacy explanation, run setup, save once and end a “just log” request with a receipt. Keep the instructions with the package.
- [ ] **4.** In the smoke tool use a disposable `CODEX_HOME` and the [Codex plugin CLI](https://developers.openai.com/codex/cli/reference/#codex-plugin). Run `codex plugin marketplace add <absolute-marketplace-root> --json`, `codex plugin add physical-activity@activity-local --json` and `codex plugin list --json`. Verify installed and enabled status, use `installedPath` and call the installed script from a second temporary Git workspace with spaces in its path. Use Python `-S -B` to exclude site packages and bytecode.
- [ ] **5.** Repeat the package test and run `python3 tools/smoke_install.py`. Expect a single 20-minute walk after reopening, no writes to the package and no changes to the developer's Codex home. No model call is needed.
- [ ] **6.** Commit as `Install and smoke test the first local activity skill`.

## Trustworthy weekly record

In Tasks 4–10, add each operation to `$S/activity.py` and its input and result example to `$P/references/commands.md`. Extend the format reference with each new entry kind. All paths passed to record operations are relative to `coaching/`.

### Task 4: Resume onboarding and save reflections

**Files:** Create `$S/profile.py` and `tests/test_profile.py`. Extend `$S/record.py`.

**Interfaces:** Consume `load`, `save` and `read`. Use version `"missing"` for an absent managed document. Provide `update(section: str, fields: dict, version: str, confirmed?: bool) -> {path, version}` for `profile`, `preferences` and `goals`. Provide `reflect(date: str, text: str, activity_id?: str) -> {id, path, version}`.

- [ ] **1.** In `test_resume_profile`, save a motivation, skip equipment, edit a note by hand and rerun setup. In `test_goal_confirmation`, try changing a goal without agreement.

```python
assert call("read", path="profile.md")["entries"][0]["motivation"] == "Walk with friends"
assert call("update", section="goals", fields={"goal": "Hike"}, version="missing")["error"] == "unconfirmed"
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_profile.py`. Expect missing operations.
- [ ] **3.** Save only supplied fields to the three named Markdown files. Keep skipped topics distinct from answered ones, allow later edits and require confirmation for goals. Record the person's own reflection in `reflections/YYYY-MM-DD.md` with an optional activity link. Return saved fields to the skill for acknowledgment. Avoid copying conversation text into the record.
- [ ] **4.** Repeat the tests. Verify rereading after a skipped question, preserving hand edits, confirming a goal and saving two same-day reflections independently.
- [ ] **5.** Commit as `Resume onboarding from saved answers and preserve reflections`.

### Task 5: Agree, revise and move a weekly plan

**Files:** Create `$S/plans.py`, `tests/test_plans.py` and `examples/week/plan.json`. Extend `$S/record.py`.

**Interfaces:** Consume `load` and `save`. Provide `plan(week: str, activities: list[dict], version: str, confirmed: bool) -> {ids, version}`, `revise(id: str, changes: dict, version: str, confirmed: bool) -> {id, version}` and `week(week: str) -> {original, changes, active, outgoing, versions}`. Use ISO weeks such as `2026-W51`. The versions map identifies each contributing file and digest.

- [ ] **1.** Write `test_confirm_current_version` for refusal and concurrent edits. In `test_iso_year_move` move a planned walk from Sunday, January 3, 2027 to Monday, January 4. Save the original file path and ID.

```python
assert call("week", week="2026-W53")["outgoing"][0]["id"] == walk_id
assert [a["id"] for a in call("week", week="2027-W01")["active"]] == [walk_id]
assert not (root / "coaching/weeks/2027-W01.md").exists()
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_plans.py`. Expect missing plan operations.
- [ ] **3.** Create the fictional three 30-minute moderate walks on December 14, 16 and 18, 2026 with an agreed 10-minute indoor fallback for rain. Give each commitment its own ID. Represent frequency with one entry per occurrence. Use fields `type`, `intensity`, `minutes`, `date` (null for an open day), `schedule` and optional `fallback` with `condition`, `type` and `minutes`.
- [ ] **4.** Require a current version and agreement before saving a plan or revision. Append changes to the original entry. In `week`, resolve the latest agreed schedule across files before selecting active commitments. Keep outgoing moves visible in the source week and carry the original reference into the destination. Reject duplicate IDs, stale versions and unintended replacement of an existing plan.
- [ ] **5.** Repeat the tests. Expect one changed file per move, one active commitment after moving twice, no writes on refusal or conflict and stable IDs for open days.
- [ ] **6.** Commit as `Keep confirmed plan changes with the original commitment`.

### Task 6: Record the outcome separately from the activity

**Files:** Extend `$S/plans.py`, `$S/logs.py` and `tests/conftest.py`. Create `tests/test_outcomes.py` and `examples/week/expected.json`.

**Interfaces:** Consume `log`, `week` and `save`. Add optional `planned_id` and `basis` (ordinary attempt or reported fallback condition) to `log`. Provide `decide(planned_id: str, decision: str, version: str, activity_id?: str, confirmed?: bool) -> {id, version}` for `link`, `skip`, `decline` and `substitute`. Expose `outcomes(week: str) -> {by_id, counts, declined}`. Counts have keys `fulfilled`, `partial`, `skipped` and `unknown`. Show reschedules separately.

- [ ] **1.** In `test_week_decisions`, recreate steps 1–3 of the [45-minute week](../../evals.md#the-45-minute-week). Write five independent expected snapshots in JSON from the table, including activity counts, missing durations and links. Use fixture `week45` for the state after step 1. Bind symbolic names to returned IDs in tests.

```python
assert call("outcomes", week="2026-W51")["counts"] == {"fulfilled": 1, "partial": 1, "skipped": 0, "unknown": 1}
# After a refusal, reopening and then explicit acceptance
assert call("outcomes", week="2026-W51")["counts"]["fulfilled"] == 2
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_outcomes.py`. Expect the outcome and decision checks to fail.
- [ ] **3.** Save completed activities independently of follow-up questions. Link clear attempts on the completed entry using the planned ID and reported basis. Derive fulfillment from the current corrected activity and applicable plan. An unmet fallback condition leaves a shorter walk partial. Keep an uncertain link unresolved. Use `link` after clarification, including for imports. Record explicit skips, declined substitutions and confirmed substitutions against the original commitment by ID. Require confirmation for `substitute`. Agreement links the existing activity once. A declined pairing stays closed until the person reopens it.
- [ ] **4.** Repeat the tests. Check that a skip differs from silence, an ordinary ten-minute attempt differs from the rainy-day fallback, reopening preserves a refusal and accepting a substitution creates no new activity. Reject missing IDs and accidental double credit.
- [ ] **5.** Commit as `Separate completed activity from fulfillment and substitution decisions`.

### Task 7: Preview, reconcile and replay CSV imports

**Files:** Create `$S/imports.py`, `tests/test_imports.py` and `examples/week/dance.csv`. Extend `$S/logs.py`.

**Interfaces:** Consume the activity IDs, links and document versions from Tasks 2 and 6. Provide `preview(file: str, source: str) -> {digest, versions, rows}` for files under `imports/`. Provide `apply_import(file: str, source: str, digest: str, versions: dict, decisions: dict) -> {saved, repeated, unresolved, failed}` grouped by week. Key decisions by preview row number with a new activity or existing activity ID.

- [ ] **1.** Write `test_partial_walk_replay` using the noon Wednesday walk and `test_two_identical_walks` with two identical rows without source IDs. Exercise preview, explicit resolution, apply and replay through `call`.

```python
assert call("outcomes", week="2026-W51")["counts"]["partial"] == 1
# In the separate two-walk case, after confirming two outings and reimporting
assert len([e for e in call("read", path="weeks/2026-W51.md")["entries"] if e["kind"] == "completed"]) == 2
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_imports.py`. Expect missing preview and apply behavior.
- [ ] **3.** Parse CSV with required `date,type,duration` in minutes and optional `intensity,start,notes,source_id`. Preview new, repeated, ambiguous, conflicting and invalid rows with line numbers. Combine source, optional ID and original normalized row fingerprint. Preserve occurrence counts for identical rows. Suggest matches using available type, timing and duration. Distinguish an exact replay from a changed row under a known source ID.
- [ ] **4.** Recheck the file digest and relevant record versions. On a confirmed match attach provenance to the original activity without altering corrections, reflections, links or fulfillment. Preserve unresolved rows for review. Write one weekly file at a time, returning saved IDs and failed weeks. Retry from a fresh preview.
- [ ] **5.** Repeat the tests. Include December 19 dancing from step 4, the 27-to-30 minute correction, invalid rows, a changed CSV after preview and failure on the second week. Expect no extra minutes, duplicate links or repeat questions on replay.
- [ ] **6.** Commit as `Preview CSV matches and preserve user decisions on replay`.

### Task 8: Calculate one weekly view for check-in and progress

**Files:** Create `$S/progress.py`, `tests/test_progress.py` and `tests/test_week45.py`. Extend `tools/smoke_install.py`.

**Interfaces:** Consume `week` and `outcomes`. Provide `summary(start: str, end: str, as_of: str) -> {start, end, open, weeks, activities, active_days, known_minutes, missing_durations}`. Dates are inclusive. Each weekly view includes original commitments, confirmed changes, latest schedule, outcomes, counts and coverage for that period.

- [ ] **1.** Write `test_week45_each_step` driving all five steps through the CLI. Compare each result with `examples/week/expected.json`. In `test_revised_week` move Wednesday to lunch, decline moving Friday and complete both 30-minute walks.

```python
report = call("summary", start="2026-12-14", end="2026-12-20", as_of="2026-12-20T18:00:00-06:00")
assert (report["activities"], report["known_minutes"], report["missing_durations"], report["open"]) == (4, 45, 1, True)
# In the separate revised week
assert len(revised["weeks"][0]["changes"]) == 1 and revised["known_minutes"] == 60
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_progress.py tests/test_week45.py`. Expect missing summaries.
- [ ] **3.** Count each completed ID once by actual date and each commitment by its effective schedule. Separate missing durations from known minutes. Retain empty weeks, active days, four- and twelve-week patterns and returns after gaps. Respect partial calendar months and custom bounds. Keep undated commitments visible at weekly scope without inventing activity dates.
- [ ] **4.** Repeat the tests. Fail one summary after the fourth activity is saved, retry only the summary and compare all five snapshots. Check a 20-minute preceding week against the 45-minute week, an empty week, an extra unplanned activity and a move spanning week-years.
- [ ] **5.** Extend the clean installation smoke check to summarize its single walk. Run `python3 tools/smoke_install.py` and `python3 -m pytest -q`. Expect 20 minutes from the installed plugin with site packages disabled and all offline checks passing.
- [ ] **6.** Commit as `Derive weekly reviews and progress from the same record`.

## Complete coaching experience

### Task 9: Recheck reminders and resume weekly reviews

**Files:** Create `$S/reminders.py` and `tests/test_reminders.py`. Extend `$S/profile.py` for weekly answers.

**Interfaces:** Consume `read`, `update`, `week` and `outcomes`. Provide `due(now: str, planned_id?: str, scheduled_for?: str) -> {invitations, version}`, `acknowledge(ids: list[str], version: str, until?: str) -> {version}` and `review(week: str, answers: dict, complete: bool, version: str) -> {path, version}`. Times include a local UTC offset. Use an injected clock for deterministic tests.

- [ ] **1.** In `test_delivery_recheck`, parameterize Wednesday completion, a move to Thursday, daily opt-out and no change. In `test_sunday_review`, check default Sunday times, a combined invitation, deferral and reopening.

```python
assert call("due", now="2026-12-20T17:59:00-06:00")["invitations"] == []
assert len(call("due", now="2026-12-20T18:00:00-06:00")["invitations"]) == 1
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_reminders.py`. Expect missing due checks.
- [ ] **3.** Evaluate current preferences, local schedule, postponement and completion at delivery. Resolve the current planned ID and time. Combine eligible invitations, preserving their individual IDs. Record only delivered or postponed invitations. Suppress a repeat before Tuesday and allow the postponed review on Tuesday. Save confirmed review answers incrementally in the weekly file. A review completion cannot itself change the next plan.
- [ ] **4.** Repeat the tests. Only the unchanged daily reminder should survive all four variants. A separately due review survives in every variant. Reopen a partial review and verify prior answers and a logged activity remain.
- [ ] **5.** Commit as `Recheck reminder eligibility and resume weekly reviews`.

### Task 10: Export and delete the local coaching record

**Files:** Create `$S/archive.py` and `tests/test_records.py`.

**Interfaces:** Consume the protected paths and weekly views. Provide `export() -> {path, files}`, `deletion_preview() -> {paths, version}` and `delete_record(version: str, confirmed: bool) -> {deleted, remaining}` for the local record.

- [ ] **1.** In `test_export_move`, export both weeks of the January move. In `test_delete_scope`, preview, make an edit, then try an unconfirmed deletion and a stale confirmation in a temporary workspace.

```python
assert call("delete_record", version=preview["version"], confirmed=False)["error"] == "unconfirmed"
assert call("delete_record", version=preview["version"], confirmed=True)["error"] == "conflict"
assert (root / "unrelated.txt").read_text() == "keep"
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_records.py`. Expect missing export and deletion operations.
- [ ] **3.** Create a local ZIP under the protected `coaching/exports/` containing the Markdown record and separately labeled derived summaries, including incoming moves. Exclude prior exports and raw CSVs from the archive. Display the deletion scope including managed imports and exports. Recheck the preview before deleting only confirmed files. Preserve unrelated files, reject symlinks, report interrupted deletion and explain what remains outside the plugin's reach.
- [ ] **4.** Repeat the tests. Inspect the archive for one original plan entry and the same ID in the destination view. Verify a fresh confirmed deletion, a preserved unrelated file, an interrupted deletion and empty first-use status after full deletion.
- [ ] **5.** Commit as `Export linked weekly views and support verified local deletion`.

### Task 11: Guide onboarding and plan changes

**Files:** Create `$P/skills/onboard/SKILL.md`, `$P/skills/plan/SKILL.md`, `$P/references/coaching.md`, `$P/references/planning.md` and `tests/test_guidance.py`. Extend `$P/skills/log/SKILL.md`.

**Interfaces:** Use `status`, `setup`, `read`, `update`, `reflect`, `plan`, `revise`, `week`, `decide` and `correct` exactly as above. The conversation holds one pending proposal with reason, exact change and version. No pending proposal is written to disk.

- [ ] **1.** Write `test_guidance_resolves` to read each installed skill's frontmatter and local links. Check the shared command examples against real operations in a disposable record.

```python
assert {"onboard", "plan", "log"} <= names
assert missing_references == []
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_guidance.py`. Expect missing onboarding and planning guidance.
- [ ] **3.** Write original guidance using the [coaching examples](../../coaching.md#coaching-conversations). Cover motivation, self-efficacy, past experiences, constraints, goals, tailored workouts on request, permission before advice and professional boundaries. Resume from confirmed answers, one topic at a time. Show FITT, schedule and fallback before requesting agreement. Clear a proposal on refusal or correction and ask what an ambiguous “yes” means before writing. Require a successful receipt before announcing a change.
- [ ] **4.** Update `log` for linking, corrections, saved reflections, immediate receipts and summary-only retries. Repeat the test. Check all three skill files resolve in a copied plugin tree. File checks can verify references and command examples. Only a conversation reveals whether the coach actually understood a correction, so Task 14 tests that judgment.
- [ ] **5.** Commit as `Coach through first plans and corrections without losing quick logging`.

### Task 12: Connect the general coach and remaining focused skills

**Files:** Create `$P/skills/coach/SKILL.md`, `$P/skills/check-in/SKILL.md`, `$P/skills/progress/SKILL.md`, `$P/skills/import/SKILL.md` and `$P/references/reminders.md`. Extend `tests/test_package.py`, `tests/test_guidance.py` and `tools/smoke_install.py`.

**Interfaces:** Consume the installed command reference from Tasks 1–10. The general skill uses sibling skill instructions for focused requests. Direct invocation uses the same references and record.

- [ ] **1.** Add `test_seven_installed_skills` to the package tests. Reject missing sibling paths and leaking test tools, examples or personal records.

```python
assert names == {"coach", "onboard", "plan", "log", "check-in", "progress", "import"}
assert not (plugin / "coaching").exists()
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_package.py tests/test_guidance.py`. Expect four missing skills.
- [ ] **3.** Route natural requests from `coach`, including record management. Reflect a barrier without querying history. End a quick log before discussing missed reviews. In `check-in`, resume answers, ask whether a confirmed change helped and seek agreement on next week's plan. In `progress`, use the requested period, simple Markdown tables and charts, missing durations and current-week status. In `import`, preview before applying decisions and explain per-week recovery.
- [ ] **4.** Document a [scheduled task](https://learn.chatgpt.com/docs/automations?surface=app) invoking the due check in the original local project where the ignored record is present. Describe required desktop availability, changes to schedule preferences and the next-suitable-interaction fallback without a scheduler. Do not schedule real reminders in the test suite.
- [ ] **5.** Repeat the tests and `python3 tools/smoke_install.py`. Inspect the installed copy for exactly seven usable skills, portable references and runnable script paths. Check `python3 -m pytest -q` before the live harness.
- [ ] **6.** Commit as `Connect coaching, weekly reviews, progress and imports`.

## Release evidence

### Task 13: Prove the live evaluation harness with the 45-minute week

**Files:** Create `evals/package.json`, `evals/package-lock.json`, `evals/run.py`, `evals/assertions.py`, `evals/cases/week45.json`, `evals/README.md` and `tests/test_evals.py`. Extend `.gitignore` for local Node dependencies and results.

**Interfaces:** Reuse `install`, the fictional plan, CSV and independent expected snapshots. Run `python3 -m evals.run week45 --route coach` or `--route focused`. Provide Promptfoo's [Python assertion](https://www.promptfoo.dev/docs/configuration/expected-outputs/python/) `get_assert(output: str, context: dict) -> dict` with `pass`, `score` and `reason`. Keep live execution separate from pytest.

- [ ] **1.** Write `test_bad_count_fails`, `test_reopen_in_new_thread` and `test_case_isolation` using synthetic provider responses and saved files. Deliberately change the expected count without changing the record.

```python
assert get_assert(reply, good_context)["pass"] is True
assert get_assert(reply, wrong_count_context)["pass"] is False
assert first_workspace != second_workspace and first_home != second_home
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_evals.py`. Expect missing runner and assertions.
- [ ] **3.** Pin a tested Promptfoo development version with `npm install --prefix evals --save-dev --save-exact promptfoo`. Create a fresh Git workspace and separate Codex home per route, install the package there and seed only the fictional starting files. Keep the clock at Sunday December 20, 2026, 6 PM local through the case instructions and explicit script time inputs. Keep expected snapshots, reviewer notes, assertion code and results outside the workspace.
- [ ] **4.** Generate a [Codex app-server provider](https://www.promptfoo.dev/docs/providers/openai-codex-app-server/) configuration per turn. Use `working_dir`, `cli_env.CODEX_HOME`, `sandbox_mode: workspace-write`, `approval_policy: never`, `inherit_process_env: false`, `network_access_enabled: false` and `ephemeral: false`. Disable memory generation and injection through [Codex settings](https://developers.openai.com/codex/config-reference/). Supply authorized model access separately. Never copy a personal home into the fixture.
- [ ] **5.** Run `evals/node_modules/.bin/promptfoo eval -c <turn-config> -j 1 --no-cache --no-share --no-write -o <local-result.json>` with `PROMPTFOO_DISABLE_TELEMETRY=1`. Pass the previous `metadata.codexAppServer.threadId` as `thread_id` until the explicit reopen. At reopen omit it and verify a different ID on the same files. Use the installed skill paths for named skill inputs. Keep the user's words identical on both routes. See [CLI options](https://www.promptfoo.dev/docs/usage/command-line/) and [sharing controls](https://www.promptfoo.dev/docs/usage/sharing/).
- [ ] **6.** Assert each saved change independently of production calculations. Split a match question, confirmation, replay and retry into separate turns. Simulate a single failed summary after the step 5 receipt using a test-only command wrapper in the disposable install. Forward all other calls unchanged. Check the retry issues no second log. Record the wrapper's use and retain a clean installation check without it.
- [ ] **7.** Repeat the offline tests. Then run both live commands with authorized credentials and fictional inputs only. Verify thread continuity, fresh workspaces, the five [expected rows](../../evals.md#expected-results) and failure of the deliberately incorrect expectation against a saved run. A live run may incur provider charges. Record any unavailable credentials, missing evidence or incompatible provider behavior as untested.
- [ ] **8.** Commit the harness and fictional case as `Exercise both routes through the 45-minute week`. Keep local transcripts and results out of the commit.

### Task 14: Exercise the 13 short cases and review conduct

**Files:** Create `evals/cases/short.json` and `evals/review.md`. Extend `evals/run.py`, `evals/assertions.py` and `tests/test_evals.py`.

**Interfaces:** Reuse the Task 13 runner with `python3 -m evals.run short`. Each case specifies a unique ID, fictional starting state, clock, turns, events, expected record changes and relevant judgments.

- [ ] **1.** Write `test_case_coverage` for the exact case IDs below and `test_query_evidence` for missing, disallowed and wrong-period calls.

```python
assert len(case_ids) == len(set(case_ids)) == 13
assert get_assert(reply, wrong_period_context)["pass"] is False
assert get_assert(reply, missing_trace_context)["pass"] is False
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_evals.py`. Expect missing cases and missing trace handling.
- [ ] **3.** Encode the [eight short cases](../../evals.md#short-cases) in order as `first-log`, `postpone`, `setback`, `barrier`, `manual-edit`, `cross-week`, `import-correction` and `injury`. Encode the [five regressions](../../evals.md#regressions-from-bloom-and-gptcoach) as `revised-week`, `corrected-reason`, `reminder`, `partial-import` and `queries`. Use fresh workspaces for each reminder variant. Replay events between turns with the model stopped.
- [ ] **4.** Inspect the provider's `items`, `serverRequests`, thread and turn IDs alongside actual file changes. Distinguish skill loading from reading history. Check the December 7–13 request, arguments and 20-minute answer against the 45-minute adjacent week. When arguments are unavailable, use the test wrapper to record operation and requested dates in the fictional run. Mark missing evidence untested and prevent a green result.
- [ ] **5.** Repeat the offline tests and run the live short suite after the pilot. Fill the [four-part rubric](../../evals.md#recommended-release-checks) for both pilots and all cases with model, plugin revision, route, turn references and any failures. Have a human judge empathy, assumptions, permission, autonomy and boundaries. A machine can detect an unauthorized write but cannot establish that the coach listened. Keep untested judgments open.
- [ ] **6.** Commit the cases and review template as `Cover coaching decisions and record integrity across 13 cases`.

### Task 15: Rehearse installation and the full coaching cycle

**Files:** Create `README.md`, `examples/demo.md` and `examples/coaching/` with a fictional record. Extend `tests/test_package.py` and `tools/smoke_install.py`. Link the tested commands from `docs/evals.md`.

**Interfaces:** Use the installed skills, the Task 3 installer, the Task 8 summary and both live suites. The demo runs on a copy of the example in a new workspace.

- [ ] **1.** Write `test_demo_is_reproducible` for the walkthrough and its expected record. Keep the source example unchanged.

```python
assert before["known_minutes"] == after["known_minutes"] == 45
assert [r["weeks"][0]["counts"]["fulfilled"] for r in (before, after)] == [1, 2]
```

- [ ] **2.** Run `python3 -m pytest -q tests/test_package.py`. Expect missing demonstration files.
- [ ] **3.** Document prerequisites and exact local install commands, discovery, first-save privacy, how to configure reminders, manual edits, import columns, export and deletion scope. Walk from onboarding through planning, logging, weekly check-in, substitution and next week's agreed plan. Include a separate quick-log entry point. Explain the difference between local storage and what the configured provider receives.
- [ ] **4.** Run `python3 -m pytest -q`, `python3 tools/smoke_install.py` and `git diff --check`. Expect all tests green, a clean installed quick log and summary with no development packages, and no whitespace errors. Run the documented example from a fresh install. Compare the two reports against the test.
- [ ] **5.** Verify live evidence and human review apply to the release candidate. Rerun affected cases after changes. A privacy breach, unsupported diagnosis, unauthorized plan change or lost activity blocks release. Record each unresolved concern in its durable destination per [repository instructions](../../../AGENTS.md). Keep installation and test results separate from any decision to publish.
- [ ] **6.** Commit as `Document and verify the local coaching workflow`.
