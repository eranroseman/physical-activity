---
name: plan
description: Use when the person wants to set an activity goal, make a weekly plan, move, change or skip a planned activity, or count one activity in place of another.
---

# Plan or revise a week

Use [coaching](../../references/coaching.md) and
[Run a command](../../references/commands.md#run-a-command). Reuse any activity
ID supplied by the caller. For a newly reported activity with no receipt, call
the Skill tool with "physical-activity:log" to save it and return its ID.
For an explicit skip, substitution or link replacement, continue at
[Substitutions and skips](#substitutions-and-skips).

1. **Prepare the record.** Follow
   [First save](../../references/commands.md#first-save) and keep the returned
   ID with the proposal.
2. **Read what is agreed.** Use `read` for relevant goals, preferences and
   constraints. For planned activities, use `week` for the local ISO week and
   start from `active`, including incoming moves.
3. **Show one proposal.** Follow [One decision at a time](../../references/planning.md#one-decision-at-a-time).
   Include FITT, schedule and fallback. To change a planned activity, follow
   [Plan change preview](../../references/commands.md#plan-change-preview) before
   presenting the change. Keep the ID and version from that preview with the exact proposal.
4. **Ask one question that “yes” fully answers,** naming the exact change, for
   example “Shall I move Wednesday's walk to 12:00?” Clarify an ambiguous
   “yes” before writing. Drop the proposal on refusal or correction. Done when
   the person has clearly agreed to the specific change.
5. **Save the agreed change** with `confirmed: true`.
   - **New planned activities.** Call `plan` with one entry per occurrence.
     To extend a plan, call it again with only the newly agreed activities and the
     current week version and `record_id`. Show them as added later. Count
     incoming moves in the proposal and keep their existing entries. For
     flexible days use `date: null`.
   - **Existing planned activity.** Call `revise` with the exact change, record ID
     and `preview_version` from the proposal. Check both weeks with
     `week` to see the outgoing move and the same ID active in the new week.
   - **Activity goal.** Agree separately. Call `update` on `goals` using the
     version from `read` of `goals`. Leave the weekly plan intact.
6. **Confirm the save and check the schedule.** For a first plan, added
   activities or a confirmed timing change, follow
   [Schedule the check](../../references/reminders.md#schedule-the-check).
   Create checks when requested and update existing checks affected by the
   change.

## Substitutions and skips

Check `outcomes` for existing links and declined pairs before suggesting a
substitution. Respect a refusal until the person explicitly reopens it. Use the
saved activity ID from the handoff, or use `read` to identify the activity.

Call `status` to capture the current `record_id`. To replace an existing link
or reclassify a linked attempt, use
[Plan change preview](../../references/commands.md#plan-change-preview).
Use `read` on `completed` to identify the current link, including attempts in
`outcomes.incompatible` and attempts with a fallback basis.

- **Different activity.** Show the planned activity and both completed
  activities from the preview. Ask whether the new activity should replace the current link.
- **Same linked attempt.** Use the existing completed ID for both
  `expected_activity_id` and `activity_id`. Show the planned activity and the
  details of the completed activity from the preview. Ask, for example,
  “Shall I count Monday's 15-minute cycle as a substitute for Wednesday's planned walk?”

With that exact agreement, call `decide` with `substitute`, the previewed IDs
for the planned and completed activities, `record_id`, `preview_version`
and `confirmed: true`. A conflict calls for a fresh preview and agreement.

For the other decisions below, use the recorded IDs and
[affected-week versions](../../references/commands.md#versions-and-conflicts).

| The person says | `decide` with |
| --- | --- |
| “Keep it separate” | `decline` and both IDs |
| Count this activity for that planned activity | `substitute`, both IDs and `confirmed: true` |
| Remove that substitution | `unlink`, both IDs and `confirmed: true` |
| They skipped that planned activity | `skip` |
| Undo that skip | `unskip` and `confirmed: true` |

To undo a mistaken refusal, [remove the declined pair](../../references/commands.md#remove-one-entry).
Use `skip` only when the person explicitly reports skipping. If approved
substitution details changed, ask whether the current activity still counts.
Use `substitute` for the same pair with fresh agreement, or `unlink` if the
person wants to remove the substitution. Report the decision after success and
keep the single logged activity.
