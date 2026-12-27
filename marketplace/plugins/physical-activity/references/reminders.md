# Invitations and reminders

The weekly check-in defaults to Sunday at 6 PM local time. A saved
preference alone schedules nothing.

## Change a preference

Follow [First save](commands.md#first-save). Use `read` on
`preferences`, then `update` with that version and only the requested
[fields](commands.md#onboarding). Use `check_in_day` (Monday 1 through Sunday 7)
and `check_in_time` for the weekly check. For daily settings, use
[What can be due](#what-can-be-due).

[Schedule the check](#schedule-the-check) to apply agreed timing changes.

## Schedule the check

When requested, use the desktop app of the host running this conversation.

- **Codex.** Use [Scheduled](https://learn.chatgpt.com/docs/automations?surface=app).
- **Claude Code.** Use a [local scheduled task](https://code.claude.com/docs/en/desktop-scheduled-tasks).
  A worktree is fine. Cloud tasks can't reach the local record, and
  `/loop` ends with its session.

Choose any local folder with the plugin enabled. Keep the computer on and
the desktop app running at delivery. The task needs write access to the
private record to reserve and acknowledge invitations.

Schedule one check per distinct local date and time. Include the weekly check
and the [eligible activity reminder times](#what-can-be-due). Reuse the weekly
check for an activity at the same time. Replace the example ID in this task
prompt with the active `record_id` captured at scheduling. In Claude Code,
write `/physical-activity:check-in` for the skill name.

> Use $physical-activity:check-in in this local project with
> `record_id` `0123456789abcdef0123456789abcdef` throughout. Check status and
> stop silently if the ID differs or the record is uninitialized.
> Follow the reminders reference to run `reserve` with the actual local time
> immediately before delivery. If it returns no invitations, stay quiet. Give
> one invitation covering the reserved items. Acknowledge only delivered IDs
> using the version from `reserve` and the same scheduled `record_id`.

For a queued activity check, include its original `planned_id` and
`scheduled_for` timestamp in the task. When preferences or timing change,
add or update checks for the new times, including agreed postponements.
Remove obsolete activity checks after a move or opt-out. Keep any weekly
check that shares an old activity time. Report saved preferences and verified
scheduler changes separately.

## Check at delivery or in conversation

Use [Run a command](commands.md#run-a-command) for the JSON calls.

1. **Check `status`.** Stop if uninitialized. In a scheduled check, stop
   silently if the record ID differs from the scheduled ID. In conversation,
   keep the active ID and preview with `due` using the current local time
   with offset, for example `{"now":"2026-12-20T18:00:00-06:00"}`. If the
   list is empty, stop. If the person asked what was due, say nothing is due.
2. **Reserve immediately before delivery.** Call `reserve` with that record
   ID and actual local time with offset, for example
   `{"record_id":"0123456789abcdef0123456789abcdef","now":"2026-12-20T18:00:00-06:00"}`.
   Include the original `planned_id` and `scheduled_for` with a queued
   activity check. If the reservation fails or returns an empty list, stop.
3. **Send the invitation.** Send one public message covering the reserved
   items. In Codex, send it in commentary so it reaches the person before the
   next command. If the ten-minute reservation expires before sending,
   reserve again.
4. **Acknowledge after sending.** Call `acknowledge` after the public message,
   using only the IDs it covered, the same record ID and the version from
   `reserve`, for example
   `{"record_id":"0123456789abcdef0123456789abcdef","ids":["review/2026-W51"],"version":"reserved@2026-12-20T18:00:00-06:00"}`.
   Keep the returned version for a reply, then end the turn silently. If
   sending fails, leave the invitations unacknowledged so a later check can
   reserve them after expiry.
5. **Wait for acceptance.** When the person accepts a weekly invitation,
   call the Skill tool with "physical-activity:check-in" for the invited week.

## Postpone

For an invitation already delivered, go straight to `acknowledge` and skip
`reserve`. Use the delivery's `record_id`, selected invitation IDs, the
latest acknowledgement version and the agreed future `until` with UTC
offset. Use [Run a command](commands.md#run-a-command) for the JSON call.

If the version is missing or conflicts, verify the same record ID with
`status`. Stop if the ID changed. Read `reminders` to confirm the selected
invitation and retry with the version from `due`. The acknowledgement
rechecks whether the invitation can be postponed. Once saved, update any
corresponding scheduled check for the [agreed time](#schedule-the-check).

## What can be due

Daily reminders start disabled. Set `daily_reminders` to true only on opt-in.
The script checks active commitments due today and due postponements,
including across weeks. A dated activity's local clock time takes priority
over `reminder_time`. For a schedule like “after lunch”, use the agreed
`reminder_time` and ask if it is missing.

A linked attempt, even if short or untimed, a confirmed substitution and a
skip all settle the daily reminder. An incompatible link leaves it eligible.
A move suppresses the old queued time. Opt-out cancels pending daily
postponements and reservations. The latest weekly check-in and due postponed
reviews have their own eligibility. Completion cancels a review invitation.

## Reminder commands

Use [Check at delivery or in conversation](#check-at-delivery-or-in-conversation)
or [Postpone](#postpone) to choose the request.

| Operation | Request | Example result |
| --- | --- | --- |
| `due` | `{"now":"2026-12-21T18:00:00-06:00","planned_id":"p-123","scheduled_for":"2026-12-21T18:00:00-06:00"}` | `{"invitations":[{"kind":"review","id":"i1","week":"2026-W51"},{"kind":"daily","id":"i2","planned_id":"p-123"}],"version":"v0"}` |
| `reserve` | `{"record_id":"0123456789abcdef0123456789abcdef","now":"2026-12-21T18:00:00-06:00","planned_id":"p-123","scheduled_for":"2026-12-21T18:00:00-06:00"}` | `{"invitations":[{"kind":"review","id":"i1","week":"2026-W51"},{"kind":"daily","id":"i2","planned_id":"p-123"}],"version":"v1"}` |
| `acknowledge` | `{"record_id":"0123456789abcdef0123456789abcdef","ids":["i1","i2"],"version":"v1"}` | `{"version":"v2"}` |
| `acknowledge` | `{"record_id":"0123456789abcdef0123456789abcdef","ids":["i1"],"version":"v2","until":"2026-12-22T09:00:00-06:00"}` | `{"version":"v3"}` |
