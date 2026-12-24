---
name: onboard
description: Start or resume physical activity coaching, explore motivation and constraints, and agree on an activity goal and first weekly plan.
---

# Get started together

Follow [the coaching approach](../../references/coaching.md). If the person
reports completed activity, [log it](../log/SKILL.md) immediately. A quick
log needs no interview.

1. Use [the record commands](../../references/commands.md) from the person's
   workspace. Run `status`. If uninitialized, **tell them before saving** that
   editable Markdown stays under `coaching/` here, setup excludes it from Git,
   and the configured AI provider processes what they share here, including
   record details used in conversation. For a revoked record, follow the
   restart steps and obtain fresh agreement first. Pass the `record_id`
   from `status` to `setup`. Require `protected: true` and use the returned ID
   for each write. If it becomes stale, stop and revisit the request.
2. Use `read` on `profile.md`, `preferences.md` and `goals.md`. Resume from
   confirmed answers. A missing topic is open. Save a deliberately skipped
   text topic as `null` and let the person revisit it when ready.
3. Ask one question at a time. Follow what matters to them, including why
   they want to be active, what they'd like to do, current activity and past
   experiences. Motivation can change even when their reasons stay the same.
   Explore preferred activities, equipment, surroundings,
   available time and likely barriers. Invite relevant limitations and
   health considerations. They may skip any topic.
4. As they answer, `update` only the [fields](../../references/record-format.md)
   they confirm, using that section's version. Acknowledge the returned
   fields and keep the new version. Offer the Sunday 6 PM local check-in
   and let them choose another time. Daily reminders start off and require
   opt-in. A saved preference alone doesn't schedule a notification.
5. Follow [the agreement process](../../references/planning.md) for a
   specific activity goal. After agreement use `update` with `section`
   set to `goals` and `confirmed: true`. Confirm the saved goal only after
   success. When they're ready, [plan the week](../plan/SKILL.md) together
   and check their confidence in that plan.
