# Physical activity plugin design

`physical-activity` is a personal plugin for Codex and Claude Code. The person can talk to `coach` in ordinary language or invoke a focused skill directly. Both routes use the same [coaching method](coaching.md) and [domain vocabulary](../GLOSSARY.md).

## Runtime and development dependencies

The installed plugin uses its host (Codex or Claude Code) and the [shared Python scripts](adr/0004-shared-record-operations.md), which depend only on the standard library. pytest, Promptfoo and their configuration stay outside the distributed plugin. The [installation check](../CONTRIBUTING.md#verify-the-installation) confirms that the packaged plugin works without them.

## Hosts

Codex and Claude Code install the same package. Each host reads its own catalog: `marketplace/.agents/plugins/marketplace.json` for Codex and `.claude-plugin/marketplace.json` at the repository root for Claude Code. The Claude Code catalog lives at the root so that people can also install the plugin directly from GitHub. The package has one `plugin.json`, which holds the version.

The automated live evaluations run on Codex. A separate installed Claude Code handoff verified that `coach` saved one fictional activity through `log` and reused its ID in `plan`. [Live evaluation instructions](../evals/README.md) · [Claude Code handoff evidence](https://github.com/eranroseman/physical-activity/issues/8)

## Skills

| Skill | Example request | Responsibility |
| --- | --- | --- |
| `coach` | “I keep meaning to go out after work, but I’m exhausted.” | Explore the situation and bring in a focused skill when useful. |
| `onboard` | “Help me get started.” | Explore motivations, barriers and activity goals, then agree on a first weekly plan. |
| `plan` | “Could we move my Wednesday walk?” | Propose or revise a weekly plan and confirm changes to planned activities. |
| `log` | “I went dancing yesterday and really enjoyed it.” | Log completed activities and save self-reflections. |
| `check-in` | “How did this week go?” | Review the week together and agree on the next weekly plan. |
| `progress` | “How does this month compare with last month?” | Present trends and personalized observations. |
| `import` | “Here’s my activity CSV.” | Preview activities from a CSV or an available health tool and save the rows the person approves. |

### Skill behavior

The [comparison of coaching plugins](research/similar-plugins.md) and [review of Bloom and GPTCoach](research/bloom-and-gptcoach.md#what-the-published-code-does) informed this behavior and the [coaching examples](coaching.md#coaching-conversations). The [short cases](evals.md#short-cases) and [skill checks](evals.md#skill-checks) verify it.

| Skills | Behavior |
| --- | --- |
| `coach`, `log` | Log the reported activity before offering a missed check-in. If the person only wants to log, end after confirming the save. |
| `onboard` | Explain privacy before the first save. Resume the coaching interview from unanswered topics. |
| `check-in` | Combine coincident reminders, remember a postponement and resume from confirmed answers. |
| `plan` | Show the observation behind one proposed change. Withdraw it if the person corrects the observation or declines. |
| `import` | Preview new, repeated, conflicting and invalid rows. Retain the match decision for ambiguous entries. |
| `progress` | Lead with the requested measure and its dates. Show the other measures, missing durations and open-period status where they qualify the answer or belong in a full report. |

## How the coach chooses a response

The shared coaching references draw on [GPTCoach, section 4](https://doi.org/10.1145/3706598.3713819) for three decisions in each conversation. What topic matters now? Which motivational interviewing technique fits the person's last message? Would activity data help? [Bloom, sections 3.2 and 3.4](https://doi.org/10.1145/3772318.3790506) informs the weekly planning cycle and how the coach uses context across conversations. The [Bloom and GPTCoach research note](research/bloom-and-gptcoach.md) distinguishes the study findings from our design choices.

The coach can discuss a barrier using the person's words alone. It loads activity history on demand. For a progress question, the coach passes the requested period to the shared script and uses the period returned with the results in its answer.

The references use original guidance on motivational interviewing, goal setting, barriers, action planning, self-efficacy, returning after setbacks and coaching boundaries.

The [motivational interviewing and behaviour change skills survey](research/motivational-interviewing-and-behaviour-change.md) compares reusable Agent Skills and identifies ontology terms for reviewing coaching interactions.

## The coaching record

Both hosts use [one private SQLite database](adr/0006-private-sqlite-record.md) from any local folder. [Where your data goes](privacy.md) explains access, what the provider receives and what deletion leaves behind. The [record commands](../marketplace/plugins/physical-activity/references/commands.md) define the fields the skills can show or change.

### Keep each fact in one place

The shared scripts apply three findings from the [record-keeping research](research/similar-plugins.md#record-keeping-and-imports).

1. **Link a substitution.** Planned and completed activities have stable identifiers. Accepting the substitution in the [45-minute week](coaching.md#the-45-minute-week) links the existing dance session to Friday’s walk, and plan adherence uses that link. Each completed activity contributes once to the recorded total, so two separate walks on the same day both count.
2. **Move a planned activity once.** The record keeps the original plan and each agreed change linked to one planned activity. Moving Sunday’s walk to Monday shifts it to the new week for adherence while preserving the original agreement.
3. **Remember the source of an import.** The record keeps the source and optional source ID with a fingerprint of the original row, separate from editable values. Importing the same rows again skips those already matched. Changed data under the same source ID or a possible match to an activity from another source goes back to the person for review. A date alone cannot identify an activity.

### Separate import matching from plan adherence

| Decision | Effect |
| --- | --- |
| Is this the same completed activity? | Use type, duration and available timing to suggest matches. Confirming a duplicate attaches the import source to the existing activity and preserves its identifier, corrections and links. |
| Which planned activity, if any, does it relate to? | Resolve the link separately. Ask about an ambiguous match and require agreement for a substitution. An unlinked activity still counts toward total physical activity. |
| Did it fulfill the planned activity? | Evaluate the linked activity against the agreed plan, applicable fallback or accepted substitution. A matching time and type alone cannot turn a partial completion into a `fulfilled` outcome. |

### Use one weekly summary

Both `check-in` and `progress` use one weekly summary derived from the original weekly plan, confirmed changes and completed activities. It shows what changed, the latest agreed schedule, each outcome and the activity totals. A pending or declined proposal contributes nothing to the summary. The coach can [ask how a change worked](coaching.md#learn-from-a-change-to-the-plan) using the same facts it reports in `progress`.

For weekly, monthly and custom date ranges, the scripts calculate the [progress measures](progress.md#measures). The coach presents the results in Markdown tables and simple charts, then connects the observations to the person's activity goals.

### Make writes recoverable

**Record identity.** Setup creates a random ID. Every subsequent write supplies that ID. A stale request stops even if a new record contains identical activities.

**Concurrent changes.** Setup, writes and deletion take turns using an empty `record.lock` file. Each write checks the ID and relevant versions before saving changes in one transaction. Moving a walk checks both weeks. Logging an activity in an unrelated week leaves the proposal valid.

**Imports and receipts.** A changed input or affected week calls for a fresh preview. Otherwise the script saves all resolved rows together and reports unresolved rows separately.

**Deletion.** The coach asks for confirmation of a specific preview. Deletion clears the record, including its ID, before removing the database. The [deletion guide](../marketplace/plugins/physical-activity/references/deletion.md) covers unreadable records, remaining files and fresh consent to start again.

## Proposals and reminders

### Confirm the current proposal

The pending proposal stays in the conversation with its reason, the exact change and the plan version it concerns. A correction to that reason or a refusal clears it. If agreement is ambiguous, the coach clarifies the specific change before calling the write script.

For a revision or a link replacement, the CLI previews the exact change and affected weeks from one snapshot. The write rechecks that preview under the lock. A confirmed replacement changes the link in one transaction and retains both completed entries. Only the conversation reveals [what the person meant by “yes”](coaching.md#let-the-person-correct-the-reason-for-a-change).

### Check reminders at delivery

A plan or preference can change after a reminder is scheduled. Immediately before delivery, the shared script reads current preferences, postponements, the agreed schedule and outcomes. The same check applies when the coach offers a missed check-in in conversation.

The coach combines the [invitations still due](../marketplace/plugins/physical-activity/references/reminders.md#what-can-be-due) into one message.

A scheduled check carries the active record ID captured at scheduling through reservation and acknowledgement. A check with a stale ID ends without sending anything. The read-only `due` preview needs no ID.
