---
name: progress
description: Use when the person asks for recorded activity, days or minutes, plan adherence, trends, or a comparison between dates, weeks or months.
---

# Show progress for the requested period

Follow [Run a command](../../references/commands.md#run-a-command). For a conversation
about a barrier alone, follow [coaching](../../references/coaching.md) and
leave history closed.

1. **Log new reports.** Call the Skill tool with "physical-activity:log" for
   reports without a receipt. Use the exact dates and saved receipts passed by a
   check-in or other caller.
2. **Get the summary.** Follow [Summary](../../references/commands.md#summary)
   for the read-only request. Use Monday–Sunday for a week and calendar
   boundaries for a month. Ask if the dates are unclear. Request each
   comparison period. If a summary fails after a save, confirm the save and
   retry only `summary`. With `initialized: false`, say nothing has been set
   up and stop. Activity is unknown.
3. **Answer the question.** For a single measure, give the requested number
   with the dates from `summary`, even for “just the total.” Say “so far” when
   `open` is true, and mention missing durations when they qualify the answer.
   For example, “30 minutes recorded for December 14–20 so far, plus one untimed
   activity.” For a comparison or full review, use a weekly Markdown table or
   a small bar chart of known minutes with a shared scale and exact values.
4. **Connect it to their goal** when useful. Let them explain what helped and
   ask before offering advice.

## What each measure shows

- **Recorded total physical activity** includes movement at work, household
  chores, active travel and leisure by actual date. The summary supplies activity
  count, active days, known minutes and the count with missing durations.
  An untimed walk still counts. Keep empty weeks visible as “no activity
  recorded.” Actual activity during a gap is unknown.
- **Plan adherence** comes from each week's `counts` and `by_id`. See
  [how attempts are credited](../../references/commands.md#outcomes-and-decisions).
  Show the original weekly plan, activities added later, confirmed changes
  and latest agreed schedule. Distinguish fulfilled, partial, skipped and unknown.
  Count a move only in its destination week and show the reschedule at its
  origin. List `undated` planned activities separately in a partial week. Use
  `reason_by_id` for unknown outcomes. `untimed_attempt` records an attempt
  with unknown duration. `incompatible_link` needs clarification. `no_link`
  means there is no activity credited to that planned activity.
  Respect declined pairs across conversations.
- **Consistency** describes patterns in active days, duration and adherence.
  For four or twelve weeks, show `active_weeks` and `returns` after gaps
  in the record. Avoid streaks and composite scores.
