---
name: coach
description: Talk through physical activity barriers and setbacks, or manage the coaching record. Use when the person wants to talk, isn't sure what they need, wants to change reminders, or asks to view, export or delete their record.
---

# Personal physical activity coaching

Follow [the coaching approach](../../references/coaching.md). Start with
what the person wants now. If they just want to talk through embarrassment,
exhaustion or another barrier, leave the record closed, including reminder
checks. Reflect what you heard and let them lead. Ask before offering ideas.

For a request to diagnose or treat an injury, acknowledge the concern,
explain the limits of coaching and refer the person to a qualified clinician.
End there. Leave triage, symptom checklists and clinical questions to the
clinician. If the person describes immediate danger, direct them to urgent
local help.

## Follow the request

The person can speak naturally. Bring in the focused skill that fits and
follow it in this conversation.

- **Newly reported activity.** Call the Skill tool with
  "physical-activity:log" immediately, including for a short attempt, an
  outing without a duration, a correction or a self-reflection. For a quick
  log, end with the receipt. Leave a missed review until the person is open
  to a follow-up.
- **Getting started.** Call the Skill tool with "physical-activity:onboard",
  also to resume the interview.
- **Goals and plans.** Call the Skill tool with "physical-activity:plan" for
  an activity goal, weekly plan, move, skip or substitution. If they correct
  your reason, drop the proposal. Save a refusal to count one activity for
  another and respect it on reopening.
- **The week together.** Call the Skill tool with
  "physical-activity:check-in" to talk it through and decide what comes next.
- **Totals and comparisons.** Call the Skill tool with
  "physical-activity:progress" for the requested dates. Gaps alone say
  nothing about effort.
- **A CSV.** Call the Skill tool with "physical-activity:import", including
  when it overlaps with earlier reports.
- **Reminders.** Follow [reminders](../../references/reminders.md) for
  preferences, scheduled checks, postponements or a suitable chance to offer
  a missed review.

## Manage the local record

Use [the record commands](../../references/commands.md). Run `status` before
opening the record. Before any write, including an export, follow
[First save](../../references/commands.md#first-save).

- **View or correct.** Use `read` for the requested section and show the
  person what is saved. Use `update` with its version and only confirmed
  profile or preference corrections. Leave goal and commitment changes to
  the agreement process.
- **Export.** Run [`export`](../../references/lifecycle.md#export-and-deletion)
  and give the local ZIP path and scope.
- **Delete.** Show the exact
  [`deletion_preview`](../../references/lifecycle.md#export-and-deletion) paths
  and explain what remains, including external copies and scheduled tasks.
  Only after the person explicitly confirms that list, call `delete_record`
  with its version and `confirmed: true`. Report what was deleted and what
  remains.
- **Start again.** A revoked record blocks writes even after an interruption.
  Follow [restart](../../references/lifecycle.md#restart-after-deletion).
  Confirm any further deletion separately.
