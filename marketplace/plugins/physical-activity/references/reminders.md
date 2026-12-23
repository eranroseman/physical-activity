# Invitations and reminders

Use [the record commands](commands.md) in the original workspace. The
weekly check-in defaults to Sunday at 6 PM local time. Daily activity
reminders start disabled. A saved preference alone schedules nothing.

## Change a preference

Follow the first-save steps in the command reference. Use `read` on
`preferences.md`, then `update` with that version and only the requested
[fields](record-format.md). Use `check_in_day` (Monday 1 through Sunday 7)
and `check_in_time` for the weekly check. Set `daily_reminders` to true only
on opt-in. Daily checks use dated activities with a clock time. For a
schedule like “after lunch”, ask what `reminder_time` to use.

## Schedule the check

When requested, use [Scheduled in the desktop app](https://learn.chatgpt.com/docs/automations?surface=app).
Choose the **original local project** with this plugin enabled and the
Git-ignored `coaching/` directory. A fresh worktree omits the record. Keep
the computer on, the desktop app running and the project accessible at
delivery. The task needs workspace write access to acknowledge invitations.

Schedule a check at the agreed weekly time and, if enabled, at the activity
reminder times. Use this task prompt.

> Use $physical-activity:check-in in this local project. Check status and
> stop if the record is absent or unprotected. Follow the reminders
> reference to run `due` with the actual local time immediately before
> delivery. Give one invitation covering only what is still due. Acknowledge
> delivered IDs. If nothing is due, stay quiet.

For a queued activity check include its original `planned_id` and
`scheduled_for` timestamp in the task. When preferences or timing change,
update the corresponding scheduled checks, including any agreed postponement.
Remove obsolete activity checks on opt-out and keep the weekly check.
Report saved preferences and verified scheduler changes separately.

## Check at delivery or in conversation

Without a scheduler or after a missed run, use the same check at the next
suitable interaction. Let a quick log end with its receipt and leave the
record closed during a conversation solely about a barrier.

1. Run `due` with the current local timestamp including UTC offset, for
   example `{"now":"2026-12-20T18:00:00-06:00"}`. Pass both queued fields
   when applicable. Use the returned invitations even if the original
   activity was completed, moved or disabled. A weekly review or another
   activity can still be due.
2. If the list is empty, stop. Otherwise combine the invitations in one
   message. Use `acknowledge` with only the delivered IDs and the version
   from `due`. Keep the returned version for a reply.
3. For a postponement, call `acknowledge` with just those IDs, the latest
   version and the agreed future `until` including offset. On conflict,
   recheck eligibility. Leave the plan and outcomes intact. When the
   person accepts a weekly review, [resume the invited week](../skills/check-in/SKILL.md).
