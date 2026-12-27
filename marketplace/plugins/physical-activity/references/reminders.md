# Invitations and reminders

Use [the record commands](commands.md) in the original workspace. The
weekly check-in defaults to Sunday at 6 PM local time. Daily activity
reminders start disabled. A saved preference alone schedules nothing.

## Change a preference

Follow [First save](commands.md#first-save). Use `read` on
`preferences.md`, then `update` with that version and only the requested
[fields](record-format.md). Use `check_in_day` (Monday 1 through Sunday 7)
and `check_in_time` for the weekly check. Set `daily_reminders` to true only
on opt-in. Turning daily reminders off cancels pending daily postponements
and reservations. Weekly reviews keep their own timing.

For a dated activity, a local clock time such as `9:00` or `09:00` takes
priority over `reminder_time`. For a schedule like “after lunch”, ask what
`reminder_time` to use.

## Schedule the check

When requested, use the desktop app of the host running this conversation.

- **Codex.** Use [Scheduled](https://learn.chatgpt.com/docs/automations?surface=app).
- **Claude Code.** Use a [local scheduled task](https://code.claude.com/docs/en/desktop-scheduled-tasks).
  Leave its **Worktree** option off. A cloud task or `/loop` can't replace it.
  Cloud tasks can't reach the local record and `/loop` ends with its session.

Choose the **original local project** with this plugin enabled and the
Git-ignored `coaching/` directory. A fresh worktree omits the record. Keep
the computer on, the desktop app running and the project accessible at
delivery. The task needs workspace write access to reserve and acknowledge
invitations.

Schedule one check per distinct local date and time. Include the weekly
check and, if enabled, the activity reminder times. Reuse the weekly
check for an activity at the same time. Include the active `record_id`
captured at scheduling. Replace the example ID in this task prompt. In
Claude Code, write `/physical-activity:check-in` for the skill name.

> Use $physical-activity:check-in in this local project with
> `record_id` `0123456789abcdef0123456789abcdef` throughout. Check status and
> stop silently if the ID differs or the record is inactive or unprotected.
> Follow the reminders
> reference to run `reserve` with the actual local time immediately before
> delivery. If it returns no invitations, stay quiet. Give one invitation
> covering the reserved items. Acknowledge only delivered IDs using the
> version from `reserve` and the same scheduled `record_id`.

For a queued activity check include its original `planned_id` and
`scheduled_for` timestamp in the task. When preferences or timing change,
update the corresponding scheduled checks, including any agreed postponement.
Remove obsolete activity checks on opt-out and keep the weekly check.
Report saved preferences and verified scheduler changes separately.

## Check at delivery or in conversation

Without a scheduler or after a missed run, use the same check at the next
suitable interaction. Let a quick log end with its receipt and leave the
record closed during a conversation solely about a barrier.

Use the ID from scheduling or, for a new conversation, the active ID from
`status`. A read-only preview with `due` takes just the time, for example
`{"now":"2026-12-20T18:00:00-06:00"}`. Include both queued activity fields
in `due` and `reserve` when applicable.

1. Run `reserve` immediately before sending. Supply the captured ID and
   current local timestamp with UTC offset, for example
   `{"record_id":"0123456789abcdef0123456789abcdef","now":"2026-12-20T18:00:00-06:00"}`.
2. If the reservation fails or the list is empty, stop. Otherwise combine
   the reserved items in one message. A weekly review or another activity
   can still be due after a move, completion or opt-out. Use `acknowledge`
   with the same record ID, only the delivered invitation IDs and the
   version from `reserve`. For the Sunday review the request might be
   `{"record_id":"0123456789abcdef0123456789abcdef","ids":["review/2026-W51"],"version":"reserved@2026-12-20T18:00:00-06:00"}`.
   Keep the returned version for a reply. After a failed send, leave the IDs
   unacknowledged. A new check after ten minutes can reserve anything
   still due. If ten minutes pass before sending, reserve again first.
3. To postpone, use `acknowledge` with that record ID, the selected IDs, the latest
   version and the agreed future `until` including offset. On conflict,
   recheck eligibility only in the same record. Never refresh a stale ID. When the
   person accepts a weekly review, call the Skill tool with
   "physical-activity:check-in" to resume the invited week.

## Reminder commands

Use local timestamps with UTC offsets. Use `due` for a read-only preview.
Call `reserve` immediately before delivery. Both check today's activities,
postponed reminders and the latest weekly check-in. A queued activity
check includes the original `planned_id` and `scheduled_for`. Use the ID
captured at scheduling for both `reserve` and `acknowledge`. The weekly
check remains eligible independently.

Offer the reserved `invitations` together in one message. Stop if none
are due. A reservation keeps other checks from sending the same invitation
for ten minutes. Reserve again if that time elapses before delivery.
Acknowledge only the IDs actually delivered. To postpone some of them,
pass their IDs and the agreed future `until`. Use the version from `reserve`,
then the new version from each `acknowledge` in that exchange. Recheck
eligibility after a conflict.

| Operation | Request | Example result |
| --- | --- | --- |
| `due` | `{"now":"2026-12-21T18:00:00-06:00","planned_id":"p-123","scheduled_for":"2026-12-21T18:00:00-06:00"}` | `{"invitations":[{"kind":"review","id":"i1","week":"2026-W51"},{"kind":"daily","id":"i2","planned_id":"p-123"}],"version":"v0"}` |
| `reserve` | `{"record_id":"0123456789abcdef0123456789abcdef","now":"2026-12-21T18:00:00-06:00","planned_id":"p-123","scheduled_for":"2026-12-21T18:00:00-06:00"}` | `{"invitations":[{"kind":"review","id":"i1","week":"2026-W51"},{"kind":"daily","id":"i2","planned_id":"p-123"}],"version":"v1"}` |
| `acknowledge` | `{"record_id":"0123456789abcdef0123456789abcdef","ids":["i1","i2"],"version":"v1"}` | `{"version":"v2"}` |
| `acknowledge` | `{"record_id":"0123456789abcdef0123456789abcdef","ids":["i1"],"version":"v2","until":"2026-12-22T09:00:00-06:00"}` | `{"version":"v3"}` |
