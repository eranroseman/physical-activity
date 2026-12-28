---
name: coach
description: Use when the person wants to talk about fitness, physical activity barriers or setbacks, asks for workout ideas, is unsure what they need, wants to change reminders or saved profile details, or wants to view, remove or delete saved information.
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

The person can speak naturally. Open the focused skill that fits before
acting on the request, and follow it in this conversation.
If a request reports a new activity and asks to count it toward a
planned activity, start with `log` and follow its substitution handoff for
the saved activity ID.

- **Newly reported activity, an activity correction or a self-reflection.** Call the
  Skill tool with "physical-activity:log" immediately, including for a short
  attempt or an outing without a duration.
- **Getting started or resuming the interview.** Call the Skill tool with
  "physical-activity:onboard".
- **An activity goal, weekly plan, change to a planned activity, skip or substitution.**
  Call the Skill tool with "physical-activity:plan".
- **Review the week together.** Call the Skill tool with
  "physical-activity:check-in" for requests like “Can we talk through how my
  week went?”
- **Report recorded totals, adherence numbers, trends or comparisons.** Call
  the Skill tool with "physical-activity:progress" for requests like “How many
  minutes did I log this week?”
- **An activity CSV or a request to import tracked workouts.** Call the Skill
  tool with "physical-activity:import".
- **Reminder preferences or scheduled checks.** Follow
  [Change a preference](../../references/reminders.md#change-a-preference) or
  [Schedule the check](../../references/reminders.md#schedule-the-check).
- **Postpone an invitation.** Follow
  [Postpone](../../references/reminders.md#postpone).

## Offer overdue invitations

When the person has time for a broader coaching conversation, check for overdue
invitations before choosing a topic. Follow
[Check at delivery or in conversation](../../references/reminders.md#check-at-delivery-or-in-conversation)
also when the person asks what's due. Let a quick log end with its receipt.

## Manage the local record

Follow [Run a command](../../references/commands.md#run-a-command). Use `status` before
opening the record. Before saving new information, follow
[First save](../../references/commands.md#first-save).

- **View.** For “What have you saved about me?” follow
  [show what's saved](../../references/commands.md#show-whats-saved).
- **Correct.** Use `read` for the requested section. Use `update` to change
  or clear profile or preference answers and `correct` for reflections or
  review answers. Use the agreement process to change goals or planned
  activities.
- **Remove one entry.** Follow [removal](../../references/commands.md#remove-one-entry).
- **Delete everything or start again.** Follow
  [the deletion procedure](../../references/deletion.md#delete-the-record).
