# What we borrowed from other coaching plugins

This comparison covers 11 projects. We reviewed 35 files, including plugin manifests, skill instructions, source code, tests and licenses at the linked revisions. Two projects, Local Fitness and Intervals.icu MCP, are adjacent tools included for their handling of activity data. We did not install the projects or measure their effect on physical activity.

The sections below describe what each project does and what we took from it. The [plugin design](../plugin.md) explains how our version works. Our coaching instructions are original guidance informed by these projects.

## Coaching conversations

**Resume a conversation without replaying onboarding.** [Claude Fitness Coach](https://github.com/gautamkhera/claude-fitness-coach/blob/02560fdb15a3dc73bbcbf064e92540eea6ac977c/.claude-plugin/plugin.json) ([MIT](https://github.com/gautamkhera/claude-fitness-coach/blob/02560fdb15a3dc73bbcbf064e92540eea6ac977c/LICENSE)) offers [targeted profile edits](https://github.com/gautamkhera/claude-fitness-coach/blob/02560fdb15a3dc73bbcbf064e92540eea6ac977c/skills/fitness-onboarding/SKILL.md#L237-L252) and asks for [one primary adjustment backed by a dated observation](https://github.com/gautamkhera/claude-fitness-coach/blob/02560fdb15a3dc73bbcbf064e92540eea6ac977c/skills/weekly-review/SKILL.md#L96-L112). Its empty-log rule [assigns zero adherence](https://github.com/gautamkhera/claude-fitness-coach/blob/02560fdb15a3dc73bbcbf064e92540eea6ac977c/skills/weekly-review/SKILL.md#L14-L18).

We took the first two ideas. `onboard` resumes from answered topics or revisits only what changed, and `plan` shows the reason for one proposed change before asking for confirmation. We did not take the empty-log rule, so a gap in our record leaves the [outcome unknown](../progress.md#outcomes-of-a-planned-activity).

**Make the coach easy to correct.** [Motivational Interviewing Skill](https://github.com/heartpunk/motivational-interviewing-skill/blob/ebc96be84935d4d79459fa2d3e3bba71f377c9ca/motivational-interviewing/skills/motivational-interviewing/SKILL.md#L22-L28) ([CC BY 4.0](https://github.com/heartpunk/motivational-interviewing-skill/blob/ebc96be84935d4d79459fa2d3e3bba71f377c9ca/LICENSE.txt)) treats a reflection as a tentative interpretation. It also [discourages pushing for a decision](https://github.com/heartpunk/motivational-interviewing-skill/blob/ebc96be84935d4d79459fa2d3e3bba71f377c9ca/motivational-interviewing/skills/motivational-interviewing/SKILL.md#L62-L70).

Our coach treats its explanations the same way. When the person [corrects the reason for a change](../coaching.md#let-the-person-correct-the-reason-for-a-change), the pending proposal ends. We kept one distinction. A direct request for a workout still receives detailed guidance.

**Let a quick log stay quick.** [Habit Tracker](https://github.com/jayweiler/habit-tracker-skill/blob/f54f28cfcb382bb0ed4e9ffa4b4260d5b775bcf9/skills/habit-tracker/SKILL.md#L93-L99) ([MIT](https://github.com/jayweiler/habit-tracker-skill/blob/f54f28cfcb382bb0ed4e9ffa4b4260d5b775bcf9/LICENSE)) offers people a choice about filling gaps and [reloads confirmed answers after interruption](https://github.com/jayweiler/habit-tracker-skill/blob/f54f28cfcb382bb0ed4e9ffa4b4260d5b775bcf9/skills/habit-tracker/SKILL.md#L315-L320). [Life Coach for Claude Code](https://github.com/zwbao/claude-code-life-coach/blob/25f5a95b12f7d9587e358c0795c5ef0a2c7f1b07/hooks/coach.ts#L215-L247) ([MIT code](https://github.com/zwbao/claude-code-life-coach/blob/25f5a95b12f7d9587e358c0795c5ef0a2c7f1b07/LICENSE)) selects one reminder and respects quiet periods.

Our `log` saves the reported activity first and [offers a missed check-in afterward](../coaching.md#log-first-then-offer-a-review). `check-in` resumes from confirmed answers, combines reminders due at the same time and respects a postponement.

## Record keeping and imports

**Protect manual edits.** [Workout Plugin for Codex](https://github.com/GerardPaligot/workout-plugin/blob/0572fd911815bafbd82dc2ae2540d6c444240857/.codex-plugin/plugin.json) ([Apache 2.0](https://github.com/GerardPaligot/workout-plugin/blob/0572fd911815bafbd82dc2ae2540d6c444240857/LICENSE)) [locks the target, reads it and validates a proposed change](https://github.com/GerardPaligot/workout-plugin/blob/0572fd911815bafbd82dc2ae2540d6c444240857/src/workout-data/cli.mjs#L267-L281) before [replacing one file atomically](https://github.com/GerardPaligot/workout-plugin/blob/0572fd911815bafbd82dc2ae2540d6c444240857/src/workout-data/workspace.mjs#L317-L355). [Claude Gym Coach](https://github.com/nikitavovch/claude-gym-coach/blob/fcc070c941327667e0e09a21e432b3a3889bc6e2/.claude-plugin/plugin.json) ([MIT](https://github.com/nikitavovch/claude-gym-coach/blob/fcc070c941327667e0e09a21e432b3a3889bc6e2/LICENSE)) separates [planned and actual entries](https://github.com/nikitavovch/claude-gym-coach/blob/fcc070c941327667e0e09a21e432b3a3889bc6e2/skills/log/SKILL.md#L322-L346), and its [Markdown parser reports line numbers](https://github.com/nikitavovch/claude-gym-coach/blob/fcc070c941327667e0e09a21e432b3a3889bc6e2/scripts/lib/parse-log.mjs#L115-L171).

Our shared scripts also check the original version, preserve unrelated notes and [replace one file atomically](../plugin.md#make-writes-recoverable). A conflicting edit returns the affected path and line. Because the scripts replace only one file at a time, a move between weeks is [recorded once in the original file](../adr/0005-rescheduled-activities.md), so an interruption cannot leave two active commitments.

**Make setup repeatable.** [AI Health Coach](https://github.com/robbertvanempel/ai-health-coach/blob/4ed6986849c5139b1d3e6eafa5539805fff6a45d/.claude-plugin/plugin.json) ([MIT](https://github.com/robbertvanempel/ai-health-coach/blob/4ed6986849c5139b1d3e6eafa5539805fff6a45d/LICENSE)) [skips existing files](https://github.com/robbertvanempel/ai-health-coach/blob/4ed6986849c5139b1d3e6eafa5539805fff6a45d/skill/ai-health-coach/scripts/init_workspace.py#L33-L50) and [checks Git exclusions and CSV headers](https://github.com/robbertvanempel/ai-health-coach/blob/4ed6986849c5139b1d3e6eafa5539805fff6a45d/skill/ai-health-coach/scripts/validate_workspace.py#L87-L112).

Our setup likewise creates only missing files, and [Git exclusion](../privacy.md) takes effect before anything personal is saved.

**Preserve the origin of an activity.** AI Health Coach [records original values, units, times and sources](https://github.com/robbertvanempel/ai-health-coach/blob/4ed6986849c5139b1d3e6eafa5539805fff6a45d/skill/ai-health-coach/SKILL.md#L80-L87). The [Intervals.icu MCP tool](https://github.com/timtan93/intervals-icu-mcp/blob/e72328ba69e040cd12af3a6aa5e96d4e633b185d/src/tools/register.ts#L437-L478) ([MIT](https://github.com/timtan93/intervals-icu-mcp/blob/e72328ba69e040cd12af3a6aa5e96d4e633b185d/LICENSE)) uses a stable external ID for [repeat calendar uploads](https://github.com/timtan93/intervals-icu-mcp/blob/e72328ba69e040cd12af3a6aa5e96d4e633b185d/src/client.ts#L192-L197).

We adapted both ideas to CSV files. Our import [pairs each ID with its source](../plugin.md#keep-each-fact-in-one-place), skips identical repeats and flags changes to a known ID. A possible match to a manually reported activity goes to the person, with or without an ID. Imports preserve the person's corrections and self-reflections.

**Distinguish saving from reporting.** [Local Fitness](https://github.com/natejswenson/local-fitness/blob/641346912a3ff646ab2bfd22a4ea46d90d8ecf6f/src/local_fitness/agent/tools.py#L3001-L3048) ([MIT](https://github.com/natejswenson/local-fitness/blob/641346912a3ff646ab2bfd22a4ea46d90d8ecf6f/LICENSE)) reports when an activity was saved but a later calculation failed. Its [same-day test](https://github.com/natejswenson/local-fitness/blob/641346912a3ff646ab2bfd22a4ea46d90d8ecf6f/tests/test_plans.py#L783-L791) checks that two planned runs do not double the distance of one actual run.

Our `log` and `import` return the identifiers they saved, so a failed summary can be retried alone. Each completed activity counts once, including two genuine walks on the same day.

**Show coverage in progress reports.** [Trainer](https://github.com/Yuvasee/trainer/blob/fa5f91b5ba8ab7fb4fd9057a183806af02aaf844/.claude/skills/trainer/tools/report.py#L224-L251) ([MIT](https://github.com/Yuvasee/trainer/blob/fa5f91b5ba8ab7fb4fd9057a183806af02aaf844/LICENSE)) counts days with entries and marks an unfinished week.

Our `progress` reports show days with recorded activity and mark an open period, so incomplete records are not mistaken for a decline in activity. An activity with no reported duration counts as activity without inventing minutes, and [weeks without entries stay visible](../progress.md#measures).

## Evaluation

[Running Coach](https://github.com/tomasstankovic/running-coach/blob/44ade5acc6435d51873467f1ab9c9727029d4eaf/.claude-plugin/plugin.json) ([MIT](https://github.com/tomasstankovic/running-coach/blob/44ade5acc6435d51873467f1ab9c9727029d4eaf/LICENSE)) separates [routing, script use, answer and conduct](https://github.com/tomasstankovic/running-coach/blob/44ade5acc6435d51873467f1ab9c9727029d4eaf/tests/eval_stages.py#L23-L47). Its [fixture tests](https://github.com/tomasstankovic/running-coach/blob/44ade5acc6435d51873467f1ab9c9727029d4eaf/tests/test_eval_fixtures.py#L76-L102) run scripts on temporary copies of records and compare their output with expected values.

We adopted both practices. Our [release checks](../evals.md#recommended-release-checks) score routing, record integrity, answer accuracy and coaching conduct separately, because a supportive answer can hide a duplicate activity or an unapproved plan change. The [45-minute week](../evals.md#the-45-minute-week) supplies the same fictional records to pytest and the live conversations, with expected results kept outside the coach's input.

## What we left out

We left out new activity services, background monitoring, streaks and sport-specific training cycles. They expand the scope beyond personal coaching for consistency.
