---
name: log
description: Log a completed physical activity, save any self-reflection the person shares, or correct an earlier entry. Use for quick reports like “I walked for 20 minutes today.”
---

# Log a completed activity

Use [the record commands](../../references/commands.md). If a review or plan
hands you an `incompatible` link, start at
[Resolve an incompatible link](#resolve-an-incompatible-link).

1. **Prepare the record.** Follow
   [First save](../../references/commands.md#first-save). If it fails, explain
   what prevented the save.
2. **Save each activity once, right away.** Use `log` for each newly reported
   activity. When a plan may apply,
   [link the attempt](#link-an-attempt-without-delaying-the-save) in that same
   call. To change an existing entry, [correct it](#correct-an-entry). Two
   distinct walks on the same day get separate entries. Resolve relative dates
   locally. Ask only for missing essentials like an unclear date or activity.
   Keep unreported minutes `null`.
3. **Give a short receipt.** Name the activity, local date and reported
   duration. Done when each report has a receipt or an explanation of why it
   wasn't saved. If the receipt includes `possible_matches` and it's unclear
   whether the person reported the same outing, show the matching details
   and ask. Keep the entries until the person confirms which one to
   [remove](../../references/commands.md#remove-one-entry). Before proposing
   removal, check which entry has the details and links they want to keep.
4. **Stop there for “just log”.** Skip onboarding and reminders. If invited to
   continue, follow [the coaching approach](../../references/coaching.md). Ask
   before giving advice.

If a receipt is lost, check with `read` before retrying.

## Link an attempt without delaying the save

When a plan may apply, use `week` to identify the active commitment and
`outcomes` to check existing links. See
[how attempts are credited](../../references/commands.md#outcomes-and-decisions).

- **Clear attempt.** Include `planned_id`, even if the person stopped early.
  Use the matching type and the default `attempt` basis.
- **Agreed fallback.** When they report using it because its condition
  applied, use the fallback's type and its exact condition as `basis`.
- **Uncertain.** Log it separately, then clarify. Use `decide` with `link`,
  both IDs and [the versions](../../references/commands.md#versions-and-conflicts)
  you read. If they confirm that the fallback condition applied, also pass
  the exact condition as `basis`.
- **`needs_decision` receipt.** Confirm the new activity was saved separately.
  If the person wants it counted for the commitment, clarify what should
  happen to the existing decision. For an earlier attempt, confirm and
  [unlink it](#unlink-an-attempt). For a skip or substitution, call the Skill
  tool with "physical-activity:plan" to resolve it. Once the commitment is
  open, use `decide` with `link`, both IDs and fresh versions. Include the
  agreed fallback condition as `basis` if it applied.
- **Different activity.** Save it separately. If the person wants to count
  it for a commitment, call the Skill tool with "physical-activity:plan".

Log the actual minutes in every case. Leave unreported outcomes unknown.

## Correct an entry

1. **Find it.** Use `read` on `completed` or `reflections`, including for an
   imported activity. Clarify which outing if needed.
2. **Correct it.** Call `correct` with that ID, entry version and only the
   corrected fields. Done when you have confirmed the corrected details.
3. **Check for an `incompatible` link.** If reported by `correct`,
   [resolve it](#resolve-an-incompatible-link).

For a mistaken entry, follow [removal](../../references/commands.md#remove-one-entry).

## Resolve an incompatible link

Read the completed entry paired in `correct` or `outcomes`. For an attempt,
[unlink it](#unlink-an-attempt) with agreement. If the person wants to count
that activity as a substitution, call the Skill tool with
"physical-activity:plan" after the unlink succeeds. For an entry already
marked `substitution: true`, call the Skill tool with "physical-activity:plan"
to review the substitution.

## Unlink an attempt

Ask whether to remove the attempt link and keep the logged activity. With
agreement, use `decide` with `unlink`, both IDs, `confirmed: true` and
[the versions](../../references/commands.md#versions-and-conflicts).

## Save a self-reflection

Call `reflect` once with the person's own words, local date and saved
`activity_id`. For a weekly self-reflection, omit the activity ID. Keep the
coach's reflections in the conversation. Acknowledge the returned text so
they can correct it. If this fails, the logged activity still stands.
