# Physical activity plugin design

`physical-activity` is a personal Codex plugin. The person can talk to `coach` in ordinary language or invoke a focused skill directly. Both routes use the same [coaching method](coaching.md) and [domain vocabulary](../GLOSSARY.md).

## Skills

| Skill | Example request | Responsibility |
| --- | --- | --- |
| `coach` | “I keep meaning to go out after work, but I’m exhausted.” | Explore the situation and bring in a focused skill when useful. |
| `onboard` | “Help me get started.” | Explore motivations, barriers and activity goals, then agree on a first weekly plan. |
| `plan` | “Could we move my Wednesday walk?” | Propose or revise a weekly plan and confirm changes to commitments. |
| `log` | “I went dancing yesterday and really enjoyed it.” | Record completed activities and reflections. |
| `check-in` | “How did this week go?” | Review the week together and agree on the next weekly plan. |
| `progress` | “How does this month compare with last month?” | Present trends and personalized observations. |
| `import` | “Here’s my activity CSV.” | Read documented CSV rows, identify duplicates and resolve uncertain matches with the person. |

## How the coach chooses a response

The shared coaching references draw on [GPTCoach, section 4](https://doi.org/10.1145/3706598.3713819) for three decisions in each conversation. What topic matters now? Which motivational interviewing technique fits the person's last message? Would activity data help? [Bloom, sections 3.2 and 3.4](https://doi.org/10.1145/3772318.3790506) informs the weekly planning cycle and how the coach uses context across conversations.

The references use original guidance on motivational interviewing, goal setting, barriers, action planning, self-efficacy, returning after setbacks and coaching boundaries. An activity count alone cannot tell the coach what a setback meant to the person. Conversation evaluations check whether the coach listens and adapts before offering advice.

## The coaching record

The authoritative coaching record lives in editable Markdown under `coaching/` in the workspace, separate from the installed plugin. Git exclusion takes effect before the first personal record is created. The person can review, correct, export and delete their records. The plugin adds no telemetry, external storage or fitness-service connections. Onboarding explains that the configured AI provider processes the information supplied to Codex for coaching.

| Path under `coaching/` | Contents |
| --- | --- |
| `profile.md` | Motivations, background, constraints and barriers |
| `goals.md` | Activity goals |
| `preferences.md` | Activity preferences, weekly check-in schedule and reminder choices |
| `weeks/2026-W51.md` | An example week containing its agreed plan, subsequent changes, completed activities and weekly review |
| `reflections/` | Reflections and lessons the person wants to carry forward |
| `imports/` | Files for importing activity data |

The [shared scripts](adr/0004-shared-record-operations.md) validate the record, preserve manual edits and detect conflicting changes. Each CSV row supplies the activity date, type and duration. Intensity, start time, notes and a source identifier are optional. The scripts compare rows with earlier imports and self-reported activities, skip exact duplicates and preserve personal corrections and reflections. When a match is ambiguous, the coach asks the person whether the entries refer to the same activity. Importing the same file again leaves the record unchanged.

For weekly, monthly and custom date ranges, scripts calculate plan adherence, overall activity and consistency from the record. The coach presents the results in Markdown tables and simple charts, then connects the observations to the person's activity goals.

## First release acceptance criteria

The first release includes all seven skills in a locally installable Codex plugin, original research-informed references, the Python scripts, installation instructions and a fictional coaching record. An end-to-end demonstration follows onboarding, weekly planning, activity logging, the weekly check-in and replanning. It shows how to configure reminders and verifies the [45-minute week](coaching.md#plan-changes-and-progress) before and after accepting a substitution.

| Suite | What it checks |
| --- | --- |
| Automated tests | Record creation and updates, preservation of edits, conflicting changes, plan revisions, imports, duplicates and reproducible progress calculations |
| Conversation evaluations | Empathy, autonomy, personalization, coaching boundaries and use of the coaching method during repeated setbacks, missing records, conflicting reports and requests outside physical activity coaching |
