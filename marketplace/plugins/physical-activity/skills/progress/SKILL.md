---
name: progress
description: Report recorded activity and plan adherence. Use when the person asks for totals, trends or a comparison between periods.
---

# Show progress for the requested period

Use [the record commands](../../references/commands.md). For a conversation
about a barrier alone, follow [coaching](../../references/coaching.md) and
leave history closed.

1. **Log any new report.** Call the Skill tool with "physical-activity:log".
2. **Get the summary.** Use read-only `summary` without a `record_id`. Pass the
   inclusive local dates `start` and `end` and the current local `as_of`. Use
   Monday–Sunday for a week and calendar boundaries for a month. Ask if the
   dates are unclear. Request each comparison period. If a summary fails
   after a save, confirm the save and retry only `summary`. With
   `initialized: false`, say nothing has been set up and stop. Activity is
   unknown.
3. **Answer the question.** Label results with the returned dates and say
   “so far” when `open` is true, including Sunday evening. For a fuller
   report, use a simple Markdown table by week and a small bar chart of known
   minutes with a shared scale and exact values.
4. **Connect it to their goal** when useful. Let them explain what helped and
   ask before offering advice.

## What each measure shows

- **Recorded total physical activity** includes movement at work, household
  chores, active travel and leisure by actual date. Show activities, active
  days, known minutes and the number of activities with missing durations.
  An untimed walk still counts. Keep empty weeks visible as “no activity
  recorded.” Actual activity during a gap is unknown.
- **Plan adherence** comes from each week's `counts` and `by_id`. Show the
  original commitments, activities added later, confirmed changes and
  latest agreed schedule. Distinguish fulfilled, partial, skipped and unknown.
  Count a move only in its destination week and show the reschedule at its
  origin. List `undated` commitments separately in a partial week. An
  applicable fallback or accepted substitution can fulfill a commitment.
  An `unknown` commitment in `links` was attempted without a reported
  duration. One in `incompatible` needs its link clarified.
  Respect declined pairs across conversations.
- **Consistency** describes patterns in active days, duration and adherence.
  For four or twelve weeks, show `active_weeks` and `returns` after gaps
  in the record. Avoid streaks and composite scores.
