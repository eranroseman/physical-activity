---
name: onboard
description: Use when the person wants to start physical activity coaching, set up their profile and first goal, or resume the initial coaching interview.
---

# Get started together

Follow [the coaching approach](../../references/coaching.md) and use
[Run a command](../../references/commands.md#run-a-command). If the person reports
completed activity, call the Skill tool with "physical-activity:log"
immediately. A quick log needs no interview.

1. **Prepare the record.** Follow
   [First save](../../references/commands.md#first-save).
2. **Resume from confirmed answers.** Use `read` on `profile`,
   `preferences` and `goals`. A missing topic is open.
3. **Ask one question at a time.** When exploring their reasons, ask what
   they'd like being more active to make possible. Let them answer in their
   own words before offering examples. Follow what matters to them, including
   what they'd like to do, current activity and past experiences. Motivation
   can change even when their reasons stay the same. Explore preferred
   activities, equipment, surroundings, available time and likely barriers.
   Invite relevant limitations and health considerations.
4. **Save each answer as they give it.** `update` only the
   [onboarding fields](../../references/commands.md#onboarding) they confirm,
   using that section's version. Acknowledge the returned fields and keep the
   new version. They may skip any topic. Save a deliberately skipped text
   topic as `null` and let the person revisit it when ready.
5. **Offer the weekly check-in.** Suggest Sunday at 6 PM local time and let
   them choose another. If they want notifications, follow
   [Schedule the check](../../references/reminders.md#schedule-the-check)
   after saving their preferences.
6. **Agree on an activity goal.** Follow
   [One decision at a time](../../references/planning.md#one-decision-at-a-time),
   then use `update` with `section` set to `goals` and `confirmed: true`. Done
   when the save succeeds and you have confirmed it.
7. **Plan the first week when they're ready.** Call the Skill tool with
   "physical-activity:plan" and check their confidence in that plan.

The person can pause at any step. The next visit resumes from what is saved.
