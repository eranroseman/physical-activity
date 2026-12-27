# Physical activity plugin design

`physical-activity` is a personal plugin for Codex and Claude Code. The person can talk to `coach` in ordinary language or invoke a focused skill directly. Both routes use the same [coaching method](coaching.md) and [domain vocabulary](../GLOSSARY.md).

## Runtime and development dependencies

The installed plugin uses its host (Codex or Claude Code) and the [shared Python scripts](adr/0004-shared-record-operations.md), which depend only on the standard library. pytest, Promptfoo and their configuration stay outside the distributed plugin. The [installation check](../CONTRIBUTING.md#verify-the-installation) confirms that the packaged plugin works without them.

## Hosts

Codex and Claude Code install the same package. Each host reads its own catalog: `marketplace/.agents/plugins/marketplace.json` for Codex and `.claude-plugin/marketplace.json` at the repository root for Claude Code. The Claude Code catalog lives at the root so that people can also install the plugin directly from GitHub. The package has one `plugin.json`, which holds the version. Instructions name a host only where its scheduler differs.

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

### Skill behavior

The [comparison of coaching plugins](research/similar-plugins.md) and [review of Bloom and GPTCoach](research/bloom-and-gptcoach.md#what-the-published-code-does) informed this behavior and the [coaching examples](coaching.md#coaching-conversations). The [short cases](evals.md#short-cases) and [skill checks](evals.md#skill-checks) verify it.

| Skills | Behavior |
| --- | --- |
| `coach`, `log` | Log the reported activity before offering a missed check-in. If the person only wants to log, end after confirming the save. |
| `onboard` | Separate first-use privacy and workspace setup from the coaching interview. Create only missing files and resume from answered topics. |
| `check-in` | Combine coincident reminders, remember a postponement and resume from confirmed answers. |
| `plan` | Show the observation behind one proposed change. Withdraw it if the person corrects the observation or declines. |
| `import` | Preview new, repeated, conflicting and invalid rows. Retain the match decision for ambiguous entries. |
| `progress` | Show the reporting period, days with recorded activity, known minutes, missing durations and whether the period is still open. |

## How the coach chooses a response

The shared coaching references draw on [GPTCoach, section 4](https://doi.org/10.1145/3706598.3713819) for three decisions in each conversation. What topic matters now? Which motivational interviewing technique fits the person's last message? Would activity data help? [Bloom, sections 3.2 and 3.4](https://doi.org/10.1145/3772318.3790506) informs the weekly planning cycle and how the coach uses context across conversations. The [Bloom and GPTCoach research note](research/bloom-and-gptcoach.md) distinguishes the study findings from our design choices.

The coach can discuss a barrier using the person's words alone. It loads activity history on demand. For a progress question, the coach passes the requested period to the shared script and uses the period returned with the results in its answer.

The references use original guidance on motivational interviewing, goal setting, barriers, action planning, self-efficacy, returning after setbacks and coaching boundaries.

## The coaching record

The authoritative coaching record lives in editable Markdown under `coaching/` in the workspace, separate from the installed plugin. [Where your data goes](privacy.md) covers Git exclusion, what the AI provider receives and what deletion leaves behind. The [record format](../marketplace/plugins/physical-activity/references/record-format.md) defines the fields in each file.

| Path under `coaching/` | Contents |
| --- | --- |
| `profile.md` | Motivation, background, constraints and barriers |
| `goals.md` | Activity goals |
| `preferences.md` | Activity preferences, weekly check-in schedule and reminder choices |
| `weeks/2026-W51.md` | An example week containing its agreed plan, subsequent changes, completed activities and weekly review |
| `reflections/` | Self-reflections and lessons the person wants to carry forward |
| `imports/` | Files for importing activity data |
| `exports/` | ZIP files created when the person exports the record |
| `.physical-activity-state` | Internal record ID and state, excluded from exports |

### Keep each fact in one place

The shared scripts apply three findings from the [record-keeping research](research/similar-plugins.md#record-keeping-and-imports).

1. **Link a substitution.** Planned and completed activities have stable identifiers. Accepting the substitution in the [45-minute week](coaching.md#the-45-minute-week) links the existing dance session to Friday’s walk, and plan adherence uses that link. Each completed activity contributes once to the recorded total, so two separate walks on the same day both count.
2. **Move a commitment once.** A planned activity stays in its [original weekly file](adr/0005-rescheduled-activities.md), where the script appends each confirmed date change. Moving Sunday’s walk to Monday then needs one file update. The weekly view and export find the latest agreed date across files and include incoming moves with a reference to the original entry.
3. **Remember the source of an import.** The record keeps the source and optional source ID with a fingerprint of the original row, separate from editable values. Importing the same file again skips the rows already matched and leaves the record unchanged. Changed data under the same ID or an uncertain match to a manual entry goes back to the person for review. A date alone cannot identify an activity.

### Separate import matching from plan adherence

| Decision | Effect |
| --- | --- |
| Is this the same completed activity? | Use type, duration and available timing to suggest matches. Confirming a duplicate attaches the import source to the existing activity and preserves its identifier, corrections and links. |
| Which planned activity, if any, does it relate to? | Resolve the link separately. Ask about an ambiguous match and require agreement for a substitution. An unlinked activity still counts toward total physical activity. |
| Did it fulfill the commitment? | Evaluate the linked activity against the agreed plan, applicable fallback or accepted substitution. A matching time and type alone cannot turn a partial completion into a fulfilled commitment. |

### Use one weekly summary

Both `check-in` and `progress` use one weekly summary derived from the original commitments, confirmed changes and completed activities. It shows what changed, the latest agreed schedule, each outcome and the activity totals. A pending or declined proposal contributes nothing to the summary. The coach can [ask how a change worked](coaching.md#learn-from-a-change-to-the-plan) using the same facts it reports in `progress`.

For weekly, monthly and custom date ranges, the scripts calculate the [progress measures](progress.md#measures). The coach presents the results in Markdown tables and simple charts, then connects the observations to the person's activity goals.

### Make writes recoverable

**Stale requests.** Each record has an ID, which `status` reports as `new` until setup checks Git exclusion and issues an active one. Every request to write carries the ID captured when the work began. A stale ID stops the operation even if the files are identical, and the coach revisits the original intent before starting any new work.

**Locking.** Each `@storage.write` operation locks the workspace and verifies the captured ID before it first reads the record. It keeps the lock through replacement and rechecks the ID and Git exclusion before saving.

**Conflicting edits.** The scripts check for conflicting edits, validate the proposed Markdown and replace one file atomically. When an edit conflicts, they report the affected path and line and preserve the person's edit.

**Partial success.** Each save returns the identifiers actually written. If a later summary fails, the coach reports the successful save and retries only the summary. For a CSV spanning several weeks, the coach reports which weeks succeeded so a retry can safely finish the rest.

**Deletion and restart.** Confirmed deletion checks the exact preview, revokes writes and rotates the ID before removing any file. After an interruption, a new preview and confirmation allow another attempt. To resume with any remaining files or start over after complete deletion, `setup` requires the current revoked ID and `restart: true`, then issues a fresh active ID. The script enforces the flag but cannot hear the person's decision. The coach explains privacy again, reviews remaining files and asks for fresh agreement. Human reviewers check that exchange.

## Proposals and reminders

### Confirm the current proposal

The pending proposal stays in the conversation with its reason, the exact change and the plan version it concerns. A correction to that reason or a refusal clears it. If agreement is ambiguous, the coach clarifies the specific change before calling the write script.

On confirmation, the script rechecks the version and rejects a conflicting edit. A version check can detect a manual edit, but only the conversation reveals [what the person meant by “yes”](coaching.md#let-the-person-correct-the-reason-for-a-change).

### Check reminders at delivery

A plan or preference can change after a reminder is scheduled. Immediately before delivery, the shared script reads current preferences, postponements, the agreed schedule and outcomes. The same check applies when the coach offers a missed check-in in conversation.

- **Activity reminder.** The script looks up the planned activity by identifier. It suppresses the old reminder if the activity is complete, its scheduled time has changed or the person has opted out.
- **Weekly check-in.** The script checks separately whether a check-in is due, already held or postponed.

The coach combines only the invitations still due into one message.

A scheduled check carries the active record ID captured at scheduling through reservation and acknowledgement. A check with a stale ID ends without sending anything. The read-only `due` preview needs no ID.
