---
name: check-in
description: Review the week together. Use when the person wants to reflect on their week, or a weekly review is due or postponed.
---

# Review the week together

Follow [the coaching approach](../../references/coaching.md) and use
[the record commands](../../references/commands.md). For a scheduled check,
a missed review or a postponement, start with
[invitations](#invitations). A person can request a review at any time.

1. **Log new activity.** Call the Skill tool with "physical-activity:log" for
   anything newly reported. A quick log ends there. Done when each report has
   a receipt.
2. **Open the week.** Follow
   [First save](../../references/commands.md#first-save). Use the requested or
   invited Monday–Sunday week. With `read` on `reviews`, resume from
   the saved review's `answers`.
3. **Settle open decisions.** For an explicit skip or substitution decision,
   including “keep it separate”, call the Skill tool with
   "physical-activity:plan". For `incompatible` links, call it with
   "physical-activity:log". Leave a decision closed until the person reopens
   it. “I don't remember” leaves the outcome unknown. Done when each one is
   saved or left unknown.
4. **Reflect the week.** Call the Skill tool with "physical-activity:progress"
   and use its `summary` for that week. Say what changed from the original
   plan, which activities were added later, the agreed schedule, outcomes and recorded total physical activity
   so far. Keep partial attempts distinct from fulfilled commitments. For an
   `unknown` commitment in `links`, acknowledge the attempt instead of asking
   whether it happened. A gap in logging leaves activity unknown.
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

## Invitations

Follow [reminders](../../references/reminders.md). To postpone an invitation
already delivered, skip the steps below. Call `acknowledge` with the same
`record_id`, its ID, the latest version and the agreed future `until`.

1. **Check `status`.** For a scheduled check, carry its `record_id` through
   reservation and acknowledgement. Stop silently if it is stale.
2. **`reserve` immediately before delivery.** Stop if nothing is due.
3. **Deliver one message** covering the reserved items. Acknowledge only what was
   delivered.
4. **Wait for acceptance** before starting a review.
