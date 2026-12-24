# Plan a week and set reminders

Use this guide to agree on a weekly plan and receive check-in or activity
reminders. It assumes the plugin is [installed](../../README.md#install-locally).
To practice with fictional data first, try the [example week](../../examples/demo.md).

## Plan and review a week

1. Ask `$physical-activity:onboard` to help you start. Skip any question or
   resume later.
2. Agree on an activity goal, then use `$physical-activity:plan` to choose
   activities, times and fallbacks for Monday through Sunday.
3. Start `$physical-activity:check-in` whenever you want to review a week.

## Change your reminder preferences

The weekly check-in defaults to Sunday at 6 PM local time. Daily reminders
start off. Tell the coach what to change, for example:

> $physical-activity:coach Move my weekly check-in to Sunday at 5 PM. Enable
> daily reminders and use 12:30 PM for plans like "after lunch".

Dated activities with clock times use those times. Ask to turn daily
reminders off at any time.

## Schedule notifications

A saved preference alone schedules nothing. To receive notifications:

1. In the Codex desktop app, open Scheduled and choose the **original local
   project**. A fresh Git worktree omits the record.
2. Add one check per distinct time, using the
   [reminder prompt](../../marketplace/plugins/physical-activity/references/reminders.md#schedule-the-check).
3. Verify the checks in the scheduler.
4. Leave the app running with the project accessible and writable.

Update or remove the checks when your plans or preferences change.

Without scheduling, the coach can offer a missed check-in during a suitable
conversation.

## If a reminder repeats

Each delivery reserves its invitation for ten minutes so overlapping checks
can share one message. If a check is interrupted after sending but before
acknowledging, the invitation can repeat once that time expires.
