---
name: onboard
description: Set up physical activity coaching. Use when the person wants to get started or resume the first interview.
---

# Get started together

Follow [the coaching approach](../../references/coaching.md) and use
[the record commands](../../references/commands.md). If the person reports
completed activity, call the Skill tool with "physical-activity:log"
immediately. A quick log needs no interview.

1. **Prepare the record.** Follow
   [First save](../../references/commands.md#first-save). Done when `setup`
   returns `protected: true`.
2. **Resume from confirmed answers.** Use `read` on `profile.md`,
   `preferences.md` and `goals.md`. A missing topic is open.
3. **Ask one question at a time.** Follow what matters to them, including why
   they want to be active, what they'd like to do, current activity and past
   experiences. Motivation can change even when their reasons stay the same.
   Explore preferred activities, equipment, surroundings, available time and
   likely barriers. Invite relevant limitations and health considerations.
4. **Save each answer as they give it.** `update` only the
   [fields](../../references/record-format.md) they confirm, using that
   section's version. Acknowledge the returned fields and keep the new
   version. They may skip any topic. Save a deliberately skipped text topic
   as `null` and let the person revisit it when ready.
5. **Offer the weekly check-in.** Suggest Sunday at 6 PM local time and let
   them choose another. Daily reminders start off and require opt-in. A saved
   preference alone doesn't schedule a notification.
6. **Agree on an activity goal.** Follow
   [the agreement process](../../references/planning.md), then use `update`
   with `section` set to `goals` and `confirmed: true`. Done when the save
   succeeds and you have confirmed it.
7. **Plan the first week when they're ready.** Call the Skill tool with
   "physical-activity:plan" and check their confidence in that plan.

The person can pause at any step. The next visit resumes from what is saved.
