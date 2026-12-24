# Invitations and reminders

Use [the record commands](commands.md) in the original workspace. The
weekly check-in defaults to Sunday at 6 PM local time. Daily activity
reminders start disabled. A saved preference alone schedules nothing.

## Change a preference

Follow the first-save steps in the command reference. Use `read` on
`preferences.md`, then `update` with that version and only the requested
[fields](record-format.md). Use `check_in_day` (Monday 1 through Sunday 7)
and `check_in_time` for the weekly check. Set `daily_reminders` to true only
on opt-in. Turning daily reminders off cancels pending daily postponements
and reservations. Weekly reviews keep their own timing.

For a dated activity, a local clock time such as `9:00` or `09:00` takes
priority over `reminder_time`. For a schedule like “after lunch”, ask what
`reminder_time` to use.

## Schedule the check

When requested, use [Scheduled in the desktop app](https://learn.chatgpt.com/docs/automations?surface=app).
Choose the **original local project** with this plugin enabled and the
Git-ignored `coaching/` directory. A fresh worktree omits the record. Keep
the computer on, the desktop app running and the project accessible at
delivery. The task needs workspace write access to reserve and acknowledge
invitations.

Schedule one check per distinct local date and time. Include the weekly
check and, if enabled, the activity reminder times. Reuse the weekly
check for an activity at the same time. Use this task prompt.

> Use $physical-activity:check-in in this local project. Check status and
> stop if the record is absent or unprotected. Follow the reminders
> reference to run `reserve` with the actual local time immediately before
> delivery. If it returns no invitations, stay quiet. Give one invitation
> covering the reserved items. Acknowledge only delivered IDs using the
> version from `reserve`.

For a queued activity check include its original `planned_id` and
`scheduled_for` timestamp in the task. When preferences or timing change,
update the corresponding scheduled checks, including any agreed postponement.
Remove obsolete activity checks on opt-out and keep the weekly check.
Report saved preferences and verified scheduler changes separately.

## Check at delivery or in conversation

Without a scheduler or after a missed run, use the same check at the next
suitable interaction. Let a quick log end with its receipt and leave the
record closed during a conversation solely about a barrier.

1. Run `reserve` immediately before sending. Supply the current local timestamp
   including UTC offset, for example `{"now":"2026-12-20T18:00:00-06:00"}`.
   Pass both queued fields when applicable. Use `due` only for a read-only
   preview. It leaves invitations available to other checks.
2. If the reservation fails or the list is empty, stop. Otherwise combine
   the reserved items in one message. A weekly review or another activity
   can still be due after a move, completion or opt-out. Use `acknowledge`
   with only the delivered IDs and the version from `reserve`. Keep the
   returned version for a reply. After a failed send, leave the IDs
   unacknowledged. A new check after ten minutes can reserve anything
   still due. If ten minutes pass before sending, reserve again first.
3. For a postponement, call `acknowledge` with just those IDs, the latest
   version and the agreed future `until` including offset. On conflict,
   recheck eligibility. Leave the plan and outcomes intact. When the
   person accepts a weekly review, [resume the invited week](../skills/check-in/SKILL.md).
