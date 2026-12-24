# Physical activity plugin design

`physical-activity` is a personal plugin for Codex and Claude Code. The person can talk to `coach` in ordinary language or invoke a focused skill directly. Both routes use the same [coaching method](coaching.md) and [domain vocabulary](../GLOSSARY.md).

## Runtime and development dependencies

The installed plugin uses its host (Codex or Claude Code) and the [shared Python scripts](adr/0004-shared-record-operations.md), which depend only on the standard library. Keep pytest, Promptfoo and their configuration outside the distributed plugin. Verify the packaged plugin can log an activity and report progress in a clean workspace without either development tool installed.

## Hosts

Codex and Claude Code install the same package. Each host reads its own catalog: `marketplace/.agents/plugins/marketplace.json` for Codex and `.claude-plugin/marketplace.json` at the repository root for Claude Code. The Claude Code catalog lives at the root so that the plugin can also be installed directly from GitHub. The package has one `plugin.json`, which holds the version. Instructions name a host only where its scheduler differs.

The [live evaluations](../evals/README.md) run on Codex only, so conversations in Claude Code have no evaluation evidence yet.

## Skills

| Skill | Example request | Responsibility |
| --- | --- | --- |
| `coach` | “I keep meaning to go out after work, but I’m exhausted.” | Explore the situation and bring in a focused skill when useful. |
| `onboard` | “Help me get started.” | Explore motivations, barriers and activity goals, then agree on a first weekly plan. |
| `plan` | “Could we move my Wednesday walk?” | Propose or revise a weekly plan and confirm changes to commitments. |
| `log` | “I went dancing yesterday and really enjoyed it.” | Log completed activities and save self-reflections. |
| `check-in` | “How did this week go?” | Review the week together and agree on the next weekly plan. |
| `progress` | “How does this month compare with last month?” | Present trends and personalized observations. |
| `import` | “Here’s my activity CSV.” | Read documented CSV rows, identify duplicates and resolve uncertain matches with the person. |

## How the coach chooses a response

The shared coaching references draw on [GPTCoach, section 4](https://doi.org/10.1145/3706598.3713819) for three decisions in each conversation. What topic matters now? Which motivational interviewing technique fits the person's last message? Would activity data help? [Bloom, sections 3.2 and 3.4](https://doi.org/10.1145/3772318.3790506) informs the weekly planning cycle and how the coach uses context across conversations.

The coach can discuss a barrier using the person's words alone. It loads activity history on demand. For a progress question, the coach passes the requested period to the shared script and uses the period returned with the results in its answer.

The [Bloom and GPTCoach research note](research/bloom-and-gptcoach.md) distinguishes study findings from our design choices and connects all seven skills to evaluation cases.

The references use original guidance on motivational interviewing, goal setting, barriers, action planning, self-efficacy, returning after setbacks and coaching boundaries. An activity count alone cannot tell the coach what a setback meant to the person. Conversation evaluations check whether the coach listens and adapts before offering advice.

## The coaching record

The authoritative coaching record lives in editable Markdown under `coaching/` in the workspace, separate from the installed plugin. Git exclusion takes effect before anything personal is saved. The person can review, correct, export and delete their record. The plugin adds no telemetry, external storage or fitness-service connections. Before the first save, even during a quick log, the coach explains local storage and how the configured AI provider processes information shared in the conversation.

| Path under `coaching/` | Contents |
| --- | --- |
| `profile.md` | Motivation, background, constraints and barriers |
| `goals.md` | Activity goals |
| `preferences.md` | Activity preferences, weekly check-in schedule and reminder choices |
| `weeks/2026-W51.md` | An example week containing its agreed plan, subsequent changes, completed activities and weekly review |
| `reflections/` | Self-reflections and lessons the person wants to carry forward |
| `imports/` | Files for importing activity data |
| `.physical-activity-state` | Internal record ID and state, excluded from exports |

The [shared scripts](adr/0004-shared-record-operations.md) validate the record, preserve manual edits and detect conflicting changes. Each CSV row supplies the activity date, type and duration. Intensity, start time, notes and a source identifier are optional. The scripts compare rows with earlier imports and self-reported activities, skip exact duplicates and preserve personal corrections and self-reflections. When a match is ambiguous, the coach asks the person whether the entries refer to the same activity. Importing the same file again leaves the record unchanged.

For weekly, monthly and custom date ranges, scripts calculate plan adherence, summarize recorded physical activity and show patterns of consistency. The coach presents the results in Markdown tables and simple charts, then connects the observations to the person's activity goals.

Both `check-in` and `progress` use one weekly summary derived from the original commitments, confirmed changes and completed activities. It shows what changed, the latest agreed schedule, each outcome and the activity totals. The scripts resolve [moves across weeks](adr/0005-rescheduled-activities.md) before counting commitments. A pending or declined proposal contributes nothing to the summary. The coach can [ask how a change worked](coaching.md#learn-from-a-change-to-the-plan) using the same facts it reports in `progress`.

## Skill behavior in v1

The [comparison of coaching plugins](research/similar-plugins.md) and [review of Bloom and GPTCoach](research/bloom-and-gptcoach.md#what-the-published-code-does) informed these [coaching examples](coaching.md#coaching-conversations) and acceptance checks.

| Skills | Behavior | How to verify it |
| --- | --- | --- |
| `coach`, `log` | Log the reported activity before offering a missed review. If the person only wants to log, end after confirming the save. | Reopen after a gap. One walk is logged, with no forced interview or inferred skips. |
| `onboard` | Separate first-use privacy and workspace setup from the coaching interview. Create only missing files and resume from answered topics. | In a temporary Git repository, verify exclusion before writing personal data. Repeat setup after a manual edit and compare the profile byte for byte. |
| `check-in` | Combine coincident reminders, remember a postponement and resume from confirmed answers. | Trigger both reminders, postpone the review and reopen the conversation. There is one invitation, no repeat before the agreed time and no plan change. |
| `plan` | Show the observation behind one proposed change. Withdraw it if the person corrects the observation or declines. | After a correction, a bare “yes” cannot revive the old proposal even when the file version still matches. |
| `import` | Preview new, repeated, conflicting and invalid rows. Retain the match decision for ambiguous entries. | Import a walk twice after correcting its duration by hand. The correction and self-reflection survive, and the activity appears once. |
| `progress` | Show the reporting period, days with recorded activity, known minutes, missing durations and whether the period is still open. | A week without entries stays visible in a four-week view and is labeled “no activity recorded.” A walk of unknown duration adds one activity and leaves known minutes unchanged. |

### Confirm the current proposal

Keep the pending proposal in the conversation with its reason, the exact change and the plan version it concerns. A correction to that reason or a refusal clears the proposal. If agreement is ambiguous, clarify the specific change before calling the write script. On confirmation the script rechecks the version and rejects a conflicting edit. A version check can detect a manual edit, but only the conversation reveals [what the person meant by “yes”](coaching.md#let-the-person-correct-the-reason-for-a-change).

### Check reminders at delivery

Capture the active record ID when scheduling. Pass it through reservation and acknowledgement. A stale check ends without sending anything. The read-only `due` preview needs no ID. Immediately before delivery, the shared script reads current preferences, postponements, the agreed schedule and outcomes. For an activity reminder, look up the planned activity by identifier. Suppress the old reminder if the activity is complete, its scheduled time has changed or the person has opted out. Check separately whether a weekly review is due, already held or postponed. Combine only the invitations still due. Use the same check when offering a missed review in conversation.

### Keep each fact in one place

The shared scripts apply three findings from the [record-keeping research](research/similar-plugins.md#record-keeping-and-imports).

1. **Link a substitution.** Give planned and completed activities stable identifiers. Accepting a substitution links the existing dance session to Friday’s walk. Plan adherence uses that link. Each completed activity contributes once to the recorded total, so two separate walks on the same day both count.
2. **Move a commitment once.** Keep the planned activity in its original weekly file and append the confirmed date change there. Derive each weekly view from the latest agreed date across files. Moving Sunday’s walk to Monday then needs one file update. The [weekly view and export](adr/0005-rescheduled-activities.md) include incoming moves with a reference to the original entry.
3. **Remember the source of an import.** Keep the source and optional source ID with a fingerprint of the original row, separate from editable values. Replaying a known import skips the previously matched row. Changed data under the same ID or an uncertain match to a manual entry goes back to the person for review. A date alone cannot identify an activity.

### Separate import matching from plan adherence

| Decision | Effect |
| --- | --- |
| Is this the same completed activity? | Use type, duration and available timing to suggest matches. Confirming a duplicate attaches the import source to the existing activity and preserves its identifier, corrections and links. |
| Which planned activity, if any, does it relate to? | Resolve the link separately. Ask about an ambiguous match and require agreement for a substitution. An unlinked activity still counts toward total physical activity. |
| Did it fulfill the commitment? | Evaluate the linked activity against the agreed plan, applicable fallback or accepted substitution. A matching time and type alone cannot turn a partial completion into a fulfilled commitment. |

### Make writes recoverable

Read-only `status` returns `state` and `record_id` alongside protection and initialization. Both new values start as `new`. Initial setup checks Git exclusion and issues an active ID. Each `@storage.write` operation locks the workspace and verifies its captured ID before the first domain read. It keeps the lock through replacement and rechecks identity and Git exclusion before saving. A stale ID stops the operation even if the files are identical. Revisit the original intent before starting any new work.

Confirmed deletion checks the exact preview, revokes writes and rotates the ID before removing any file. A new preview and confirmation allow another attempt after interruption. To resume with any remaining files or start over after complete deletion, `setup` requires the current revoked ID and `restart: true`. It issues a fresh active ID. The script enforces the flag but cannot hear the person's decision. The coach explains privacy again, reviews remaining files and asks for fresh agreement. Human reviewers check that exchange.

The shared scripts check for conflicting edits, validate the proposed Markdown and replace one file atomically. A file conflict identifies the affected path and line while preserving the person's edit. Each save returns the identifiers actually written. If a later summary fails, report the successful save and retry only the summary. For a CSV spanning several weeks, report which weeks succeeded so a retry can safely finish the rest.

## First release acceptance criteria

The first release includes all seven skills in a locally installable Codex plugin, original research-informed references, the Python scripts, installation instructions and a fictional coaching record. An end-to-end demonstration follows onboarding, weekly planning, activity logging, the weekly check-in and replanning. It shows how to configure reminders and verifies the [45-minute week](coaching.md#plan-changes-and-progress) before and after accepting a substitution.

| Evaluation | What it checks |
| --- | --- |
| pytest unit and integration tests | Record creation and updates, preservation of edits, conflicting changes, weekly summaries after revisions, reminder eligibility, imports, duplicates and reproducible progress calculations |
| Promptfoo runs against Codex | Skill routing, when activity queries run, the requested date range, continuity across conversations and agreement between each reply and the saved Markdown |
| Human review of the same runs | Empathy, autonomy, personalization, coaching boundaries and how the coach responds to corrections and setbacks |

All three use the [v1 evaluation cases](evals.md). The [45-minute week](evals.md#the-45-minute-week) is the first end-to-end check for the evaluation setup.
