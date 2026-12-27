---
name: check-in
description: Review the week together. Use when the person wants to reflect on their week, or a weekly review is due or postponed.
---

# Review the week together

For an invitation, read only the matching procedure.

- **Postpone a delivered invitation.** Follow
  [Postpone](../../references/reminders.md#postpone).
- **Run a scheduled check or offer an overdue invitation.** Follow
  [Check at delivery or in conversation](../../references/reminders.md#check-at-delivery-or-in-conversation).

## Hold the review

Start when the person requests or accepts a review. Follow
[the coaching approach](../../references/coaching.md) and
[the weekly review commands](../../references/commands.md#weekly-review).

1. **Log new activity.** Call the Skill tool with "physical-activity:log" for
   anything newly reported. Done when each report has a receipt. A quick log
   ends there.
2. **Open the week.** Follow
   [First save](../../references/commands.md#first-save). Use the requested or
   invited Monday–Sunday week. With `read` on `reviews`, resume from
   the saved review's `answers`.
3. **Settle open decisions.** For an explicit skip or substitution decision,
   including “keep it separate”, call the Skill tool with
   "physical-activity:plan". For an `incompatible` link, read the paired
   completed entry. Call the Skill tool with "physical-activity:log" to resolve
   an attempt. For an entry marked `substitution: true`, call it with
   "physical-activity:plan". Leave a decision closed until the person reopens
   it. “I don't remember” leaves the outcome unknown.
4. **Reflect the week.** Call the Skill tool with "physical-activity:progress"
   to summarize the invited or requested week. Acknowledge linked attempts.
   Ask what happened only when an unknown outcome has no linked attempt.
5. **Ask one question at a time.** For a confirmed change, ask how it worked,
   for example “How did lunchtime work for you compared with the evening?”
   Completion alone doesn't tell you whether it helped. Explore barriers
   without blame. Ask permission before suggesting any adjustments.
6. **Save each confirmed answer.** Call `review` by topic with the review
   version (initially `"new"`) and `complete: false`. Acknowledge the answer and use
   the returned version. Reread after other writes or a conflict and clarify
   differences.
7. **Close the review.** Done when `complete: true` is saved. A pause leaves
   the review open.
8. **Look ahead.** Ask what they'd like to keep or change next week. To plan
   it, call the Skill tool with "physical-activity:plan". Finishing a review
   leaves existing commitments and goals intact.
