---
name: plan
description: Agree on a weekly activity plan or goal. Use when the person wants to plan, move or skip an activity, or count one in place of another.
---

# Plan or revise a week

Use [coaching](../../references/coaching.md), [agreement](../../references/planning.md)
and [the record commands](../../references/commands.md). For a newly reported
activity, call the Skill tool with "physical-activity:log" first. Reuse the
existing entry when discussing an activity already logged.

1. **Prepare the record.** Follow
   [First save](../../references/commands.md#first-save) and keep the returned
   ID with the proposal.
2. **Read what is agreed.** Use `read` for relevant goals, preferences and
   constraints. For commitments, use `week` for the local ISO week and start
   from `active`, including incoming moves. For a move to another week, read
   that week too.
3. **Show one proposal** grounded in the person's reason. Include FITT,
   schedule and fallback for the affected activities. Keep the exact proposal
   and [its versions](../../references/commands.md#versions-and-conflicts) in
   this conversation.
4. **Ask one question that “yes” fully answers,** naming the exact change, for
   example “Shall I move Wednesday's walk to 12:00?” Clarify an ambiguous
   “yes” before writing. Drop the proposal on refusal or correction. Done when
   the person has clearly agreed to the specific change.
5. **Save it** with the proposal's `record_id` and versions and
   `confirmed: true`.
   - **New commitments.** Call `plan` with one entry per occurrence. To extend
     a plan, call it again with only the newly agreed activities and the
     current week version. Show them as added later. Count
     incoming moves in the proposal and keep their existing entries. For
     flexible days use `date: null`.
   - **Existing commitment.** Call `revise` with its ID and only the agreed
     changes. A Sunday move to Monday is one revision. Check both weeks with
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
substitution. Respect a refusal until the person explicitly reopens it. If a
commitment still has an attempt, call the Skill tool with "physical-activity:log"
and follow its **Unlink an attempt** procedure. Continue from the updated
record once the unlink succeeds.

Use `read` to identify the completed activity. Send every `decide` call with
[the versions](../../references/commands.md#versions-and-conflicts) you read.

| The person says | `decide` with |
| --- | --- |
| “Keep it separate” | `decline` and both IDs |
| Count this activity for that commitment | `substitute`, both IDs and `confirmed: true` |
| Remove that substitution | `unlink`, both IDs and `confirmed: true` |
| They skipped that commitment | `skip` |
| Undo that skip | `unskip` and `confirmed: true` |

To undo a mistaken refusal, [remove the declined pair](../../references/commands.md#remove-one-entry).
Use `skip` only when the person explicitly reports skipping. If approved
substitution details changed, ask whether the current activity still counts.
Use `substitute` for the same pair with fresh agreement, or `unlink` if the
person wants to remove the substitution. Report the decision after success and
keep the single logged activity.
