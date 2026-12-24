---
name: progress
description: Report physical activity, plan adherence and consistency for a week, month or custom dates, or compare periods and show returns after gaps.
---

# Show progress for the requested period

Use [the record commands](../../references/commands.md). Resolve
`../../scripts/activity.py` from this skill directory and run it from the
person's workspace root. [Log](../log/SKILL.md) any new report first.
For a conversation about a barrier alone, follow [coaching](../../references/coaching.md)
and leave history closed.

Use read-only `summary` without a `record_id`. Pass the inclusive local dates
`start` and `end` and current local `as_of`. Use Monday–Sunday for a week and
calendar boundaries for a month. Ask if the dates are unclear. Request each comparison period. If a
summary fails after a save, confirm the save and retry only `summary`.

Answer a specific question directly. Label results with the returned dates
and say “so far” when `open` is true, including Sunday evening. For a fuller
report, use a simple Markdown table by week and a small bar chart of known
minutes with a shared scale and exact values.

- **Recorded total physical activity** includes movement at work, household
  chores, active travel and leisure by actual date. Show activities, active
  days, known minutes and the count with missing durations.
  An untimed walk still counts. Keep empty weeks visible as “no activity
  recorded.” Actual activity during a gap is unknown.
- **Plan adherence** comes from each week's `counts` and `by_id`. Show the
  original commitments, confirmed changes and latest agreed schedule when
  reviewing a plan. Distinguish fulfilled, partial, skipped and unknown.
  Count a move only in its destination week and show the reschedule at its
  origin. List `undated` commitments separately in a partial week. An
  applicable fallback or accepted substitution can fulfill a commitment.
  An `unknown` commitment in `links` was attempted without a reported
  duration. One in `incompatible` needs its link clarified.
  Respect declined pairs across conversations.
- **Consistency** describes patterns in active days, duration and adherence.
  For four or twelve weeks, show `active_weeks` and `returns` after gaps
  in recording. Avoid streaks and composite scores.

Connect observations to the person's stated activity goal when useful.
Let them explain what helped and ask before offering advice.
