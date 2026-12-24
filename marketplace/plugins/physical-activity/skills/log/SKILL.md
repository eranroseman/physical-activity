---
name: log
description: Save a completed physical activity and any self-reflection the person shares, or correct an earlier entry. Use for quick reports like “I walked for 20 minutes today.”
---

# Log a completed activity

Use [the record commands](../../references/commands.md). Resolve
`../../scripts/activity.py` from this skill's directory. Keep the working
directory at the person's workspace root.

1. Run `status`. If `initialized` is false, explain **before the first save**
   that the editable Markdown record lives under `coaching/` in this workspace,
   that setup excludes it from Git, and that the configured AI provider
   processes information sent to Codex, including record details used in chat.
2. If the record is revoked, follow the restart steps and get fresh
   agreement first. Pass the `record_id` from `status` to `setup`. Require
   `protected: true` and carry the returned ID through every write. On error,
   explain what prevented the save. Never refresh a stale ID to replay it.
3. Save each newly reported activity once right away with `log`. For a
   correction to an existing entry, use `correct` as described below.
   Resolve relative dates locally. Ask only for missing essentials like
   an unclear date or activity. Keep unreported minutes `null`. Two distinct
   walks on the same day get separate entries. See below for plan links.
4. Give a short receipt as soon as the save succeeds. Name the activity,
   local date and reported duration. Report any unsuccessful save separately.
   If a receipt is lost, check with `read` before retrying. If a later summary
   fails, keep the receipt and retry only `summary`.
5. For “just log”, stop after the receipt. Skip onboarding and reminders.
   Follow [the coaching approach](../../references/coaching.md) if invited
   to continue. Ask before giving advice.

## Link an attempt without delaying the save

When a plan may apply, use `week` to identify the active commitment and
`outcomes` to check existing links. Include `planned_id` for a clear attempt,
even if the person stopped early. Use the matching type and the default
`attempt` basis for an ordinary attempt. When they report using the agreed
fallback because its condition applied, use the fallback's type and its
exact condition as `basis`. Save the actual minutes in both cases.

If uncertain, save separately. A `needs_decision` receipt means the report
was saved separately. Clarify the existing skip or substitution before
changing it. After clarifying an attempt, use `decide` with `link`, both
IDs and one `versions` map combining the active week's full map with the
completed file's version from `read`. If a shared version differs, discard
the proposal and reread both sources before asking again.
If `outcomes.incompatible` flags a previous attempt, save the
new activity separately and clarify the old link first. A different
activity needs a [substitution decision](../plan/SKILL.md).
Leave unreported outcomes unknown. Never count a different activity for
a commitment just because it occurred that week.

## Corrections and self-reflections

Use `read` on the relevant weekly file to identify the existing activity,
including an imported one. Clarify which outing if needed. For a correction
call `correct` with that ID, file version and only the corrected fields.
Confirm the corrected details after success. On conflict, reread and check
with the person before retrying.

If `correct` or `outcomes` reports an `incompatible` pair, ask whether to
remove the link or [reconfirm a substitution](../plan/SKILL.md). With
explicit agreement to remove it, use `decide` with `unlink`, both IDs,
`confirmed: true` and the full `versions` map as above. Keep the existing
activity. Treat a substitution as a separate decision. An unreported
duration alone leaves an attempt linked and settles its daily follow-up.

For a self-reflection about an activity, call `reflect` once with the person's
own words, local date and saved `activity_id`. For a weekly self-reflection,
omit the activity ID. Keep the coach's reflections in the conversation.
Acknowledge the returned text so they can correct it. If this fails, the successful activity save still stands.
