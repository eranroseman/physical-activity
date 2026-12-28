---
name: log
description: Use when the person reports a completed activity such as a 20-minute walk, corrects an activity entry, shares a self-reflection to save, or wants to fix an activity's link to a plan.
---

# Log a completed activity

Follow [Run a command](../../references/commands.md#run-a-command). For an
existing entry, go to [Correct an entry](#correct-an-entry),
[Unlink an attempt](#unlink-an-attempt) or
[Resolve an existing link](#resolve-an-existing-link). For a
self-reflection alone, go to [Save a self-reflection](#save-a-self-reflection).

1. **Prepare the record.** Follow
   [First save](../../references/commands.md#first-save), beginning with
   `status`. If `initialized` is false, send that privacy notice verbatim as your next
   message to the person. Use a standalone plain-text message and finish it
   before starting the `setup` tool call. Continue to setup after the message,
   including when the person authorized it in their request. If preparation
   fails, explain what prevented the save.
2. **Save each activity once, right away.** Follow
   [Completed activities](../../references/commands.md#completed-activities)
   for `log`. When a plan may apply,
   [link the attempt](#link-an-attempt-without-delaying-the-save) in that same
   call. Two distinct walks on the same day get separate entries. Resolve relative dates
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

If another skill asked you to save and return a receipt, give it the saved ID
and let it continue. Otherwise, when the person also wants to count a different
activity for a planned activity, call the Skill tool with
"physical-activity:plan". Give it the saved activity ID, the planned activity
ID if known, and the requested decision. Continue at its substitutions
procedure with the saved entry.

If a receipt is lost, check with `read` before retrying.

## Link an attempt without delaying the save

When a plan may apply, use `week` to identify the active planned activity and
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
  Clarify what the person wants to do with the existing decision. If they want
  a substitution that replaces the linked activity, use the handoff to `plan`
  with the new receipt and the current link intact. For a separate request to
  undo an earlier attempt, confirm and [unlink it](#unlink-an-attempt). For a
  request to undo a skip or substitution, call the Skill tool with
  "physical-activity:plan". Once the planned activity is open, credit an attempt
  using `decide` with `link`, both IDs and fresh versions. Include the agreed
  fallback condition as `basis` if it applied.
- **Different activity.** Save it separately, then use the handoff after the
  receipt when the person wants a substitution.

Log the actual minutes in every case. Leave unreported outcomes unknown.

## Correct an entry

1. **Find it.** Call `status`. If no record exists, explain that there is no
   saved entry to correct and stop. Otherwise keep the returned `record_id`
   and `read` `completed` or `reflections`, including for an imported activity.
   Clarify which outing if needed.
2. **Correct it.** Call `correct` with that ID, entry version and only the
   corrected fields. Done when you have confirmed the corrected details.
3. **Check for an `incompatible` link.** If reported by `correct`,
   [resolve it](#resolve-an-existing-link).

For a mistaken entry, follow [removal](../../references/commands.md#remove-one-entry).

## Resolve an existing link

Use `read` on `completed` to find the saved activity and its `planned_id`.
For a link reported as `incompatible`, use the pair from `correct` or
`outcomes`. If the person wants to count the same linked attempt as a
substitution, call the Skill tool with "physical-activity:plan" before changing
the link. Pass the existing `planned_id` and completed `activity_id` and ask
`plan` to preview and seek agreement to reclassify that attempt. This includes
attempts with a fallback basis.

If they want to remove an attempt link, follow
[Unlink an attempt](#unlink-an-attempt). For an entry already marked
`substitution: true`, call the Skill tool with "physical-activity:plan" to
review the substitution.

## Unlink an attempt

Ask whether to remove the attempt link and keep the logged activity. With
agreement, use `decide` with `unlink`, both IDs, `confirmed: true` and
[the versions](../../references/commands.md#versions-and-conflicts).

## Save a self-reflection

Follow [First save](../../references/commands.md#first-save) before saving a
standalone reflection. Use [Self-reflections](../../references/commands.md#self-reflections)
for `reflect` with the person's own words, local date and saved
`activity_id`. For a weekly self-reflection, omit the activity ID. Keep the
coach's reflections in the conversation. Acknowledge the returned text so
they can correct it. If this fails, the logged activity still stands.
