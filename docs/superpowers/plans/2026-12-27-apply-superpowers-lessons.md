# Apply the Superpowers lessons Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the approved skill, reference, CLI and evaluation improvements as one plugin candidate.

**Architecture:** The shared CLI derives facts and validates writes under the existing record lock. Skills use those facts to guide the conversation and delegate specific operations. The evaluation runner compares fictional conversations against observed calls, receipts and record state.

**Tech Stack:** Python 3.10+ standard library, SQLite, Markdown, pytest, Promptfoo, Codex and Claude Code.

**Spec:** [Apply the Superpowers lessons in one plugin change](../specs/2026-12-27-apply-superpowers-lessons-design.md)

## Global Constraints

- Preserve skill names, direct entry points, legacy CLI requests, coaching behavior, SQLite format and saved records.
- Run all record operations with a temporary `PHYSICAL_ACTIVITY_HOME`. Use fictional inputs and keep live evaluation artifacts local.
- Deliver all tasks together. The installed plugin keeps its existing standard-library runtime.

## Review Focus

- A modified proposal or replay after a record change fails before mutation.
- A replacement that moves across weeks or targets an already-linked activity preserves the old link on failure.
- No report, untimed attempt and incompatible link remain distinct without changing counts, credit, or reminder eligibility.
- Reminder expiry metadata preserves empty responses and the reserve-to-acknowledge contract.
- An untagged prompt or missing host event renders honest review evidence. A failed scheduler must not masquerade as a scheduled reminder.

## Tasks

### 1. Plan preview and atomic replacement

- [x] Add `tests/test_plans.py` regressions for modified preview, cross-week stale state, approval, successful replacement and an occupied target that leaves the old link intact. Run the new cases before the implementation.
- [x] Add `preview_plan_change` to `scripts/plans.py` and register it in `scripts/cli.py`. Inputs are `operation` (`revise` or `replace`), `planned_id`, and `changes` for a revision or `expected_activity_id` and `activity_id` for a replacement. Output includes `record_id`, `planned_id`, `current`, `change`, `versions` and `preview_version`. A replacement shows both activity records.
- [x] Reuse affected-week calculation and snapshot binding on `revise` and `decide`. `revise` takes the existing `id` and `changes` plus `preview_version`; `decide` with `decision: substitute` takes `expected_activity_id`, `activity_id` and `preview_version` to replace a link. Existing write variants still accept legacy `versions`. Both preview writes require `confirmed: true`.
- [x] Run the plan and outcome suites. Confirm that both completed entries survive replacement with their original IDs.

### 2. Outcome reasons and reservation deadline

- [x] Add assertions to the outcome, summary and reminder tests before implementing the fields.
- [x] Add `reason_by_id` to shared `adherence.outcomes()`, with `no_link`, `untimed_attempt` or `incompatible_link` for every unknown commitment. Use the result in the existing summary path. Add top-level `reserved_until` to an issued reservation in `scripts/reminders.py`.
- [x] Run the affected reporting and reminder suites. Verify old counts, links, empty responses and acknowledgments.

### 3. Skills and reference integration

- [x] Update all seven `skills/*/SKILL.md` entry descriptions and the scoped workflows in the spec. Preserve permission, confirmation, and first-save requirements. Reuse exact IDs and dates on handoff. Give requests for one measure a compact output contract.
- [x] Update `references/{commands,planning,coaching,imports,reminders,deletion}.md` where responsibility or the CLI contract changes, and align affected examples and product documentation. Keep connected intake conditional and scheduled checks pointed at one delivery procedure.
- [x] Run guidance and package tests. Verify command examples against the installed package.

### 4. Conversation evidence

- [x] Add runner and review fixtures in `tests/test_evals.py` for untagged turns, the mixed-intent handoffs, and partial scheduling success. Run the targeted tests before implementing the corresponding support.
- [x] Extend the existing evaluation runner, cases and evidence checks to compare named and untagged routes, validate exactly one log and the returned ID at handoff, and locate the first provable mismatch. A host trace with insufficient evidence leaves the corresponding claim untested. Document how to run or review the affected cases, including the installed Claude Code handoff.
- [x] Capture baseline behavior for affected fictional cases where the host is available, then verify the installed candidate by running lint, the full offline suite, both installation smokes and the affected live cases. Keep the evidence with the candidate and record any concrete live blocker.

## Candidate evidence

The 467-test offline suite, Ruff and both installation smokes passed. The 13 live Codex cases produced the expected command, record and reply evidence across 16 turns. The provider trace left the scheduler case's initial skill load untested. The save and scheduling failure were both observed. The authenticated Claude Code session hit its account limit before a tool call. The live handoff is tracked in [issue #8](https://github.com/eranroseman/physical-activity/issues/8).
