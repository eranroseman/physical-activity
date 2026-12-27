---
name: log
description: Log a completed physical activity, save any self-reflection the person shares, or correct an earlier entry. Use for quick reports like “I walked for 20 minutes today.”
---

# Log a completed activity

Use [the record commands](../../references/commands.md).

1. **Prepare the record.** Follow
   [First save](../../references/commands.md#first-save). For a new record,
   tell the person where their information goes before saving anything. Done
   when `setup` returns `protected: true`. If it fails, explain what
   prevented the save.
2. **Save each activity once, right away.** Use `log` for each newly reported
   activity. When a plan may apply,
   [link the attempt](#link-an-attempt-without-delaying-the-save) in that same
   call. To change an existing entry, [correct it](#correct-an-entry). Two
   distinct walks on the same day get separate entries. Resolve relative dates
   locally. Ask only for missing essentials like an unclear date or activity.
   Keep unreported minutes `null`.
3. **Give a short receipt.** Name the activity, local date and reported
   duration. Done when each report has a receipt or an explanation of why it
   wasn't saved.
4. **Stop there for “just log”.** Skip onboarding and reminders. If invited to
   continue, follow [the coaching approach](../../references/coaching.md). Ask
   before giving advice.

If a receipt is lost, check with `read` before retrying. If a later summary
fails, keep the receipt and retry only `summary`.

## Link an attempt without delaying the save

When a plan may apply, use `week` to identify the active commitment and
`outcomes` to check existing links.

- **Clear attempt.** Include `planned_id`, even if the person stopped early.
  Use the matching type and the default `attempt` basis.
- **Agreed fallback.** When they report using it because its condition
  applied, use the fallback's type and its exact condition as `basis`.
- **Uncertain.** Log it separately, then clarify. Use `decide` with `link`,
  both IDs and [the versions](../../references/commands.md#versions-and-conflicts)
  you read.
- **`needs_decision` receipt.** The report was logged separately. Clarify the
  existing skip or substitution before changing it.
- **Previous attempt in `outcomes.incompatible`.** Log the new activity
  separately and clarify the old link first.
- **Different activity.** Call the Skill tool with "physical-activity:plan"
  for a substitution decision. Count it for a commitment only when the person
  agrees, even if it happened that week.

Log the actual minutes in every case. Leave unreported outcomes unknown.

## Correct an entry

1. **Find it.** Use `read` on the relevant weekly file, including for an
   imported activity. Clarify which outing if needed.
2. **Correct it.** Call `correct` with that ID, file version and only the
   corrected fields. On conflict, reread and check with the person before
   retrying. Done when you have confirmed the corrected details.
3. **Settle an `incompatible` pair** reported by `correct` or `outcomes`. Ask
   whether to remove the link or reconfirm a substitution. To remove it, use
   `decide` with `unlink`, both IDs, `confirmed: true` and the versions. Keep
   the existing activity. To reconfirm, call the Skill tool with
   "physical-activity:plan".

An unreported duration alone leaves an attempt linked and settles its daily
follow-up.

## Save a self-reflection

Call `reflect` once with the person's own words, local date and saved
`activity_id`. For a weekly self-reflection, omit the activity ID. Keep the
coach's reflections in the conversation. Acknowledge the returned text so
they can correct it. If this fails, the logged activity still stands.
