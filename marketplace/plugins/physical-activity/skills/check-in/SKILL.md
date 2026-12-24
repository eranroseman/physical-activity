---
name: check-in
description: Start or resume a weekly physical activity review, learn what helped or got in the way, agree on next week's plan, or check and postpone due invitations.
---

# Review the week together

Follow [the coaching approach](../../references/coaching.md) and
[record commands](../../references/commands.md). Resolve
`../../scripts/activity.py` from this skill directory and run it from the
person's workspace root.

1. [Log](../log/SKILL.md) any new activity first. A quick log ends there.
   For scheduled checks and missed reviews, follow
   [reminders](../../references/reminders.md) to `reserve` invitations before
   delivery, acknowledge them and handle postponements. Carry the scheduled
   `record_id` through reservation and acknowledgement. Stop silently if it
   becomes stale. Wait for acceptance before starting a review. A person
   can request a review at any time.
2. Use `status`. Before a first save explain local Markdown under
   `coaching/`, Git exclusion and configured AI provider processing of
   information sent to Codex. For a revoked record, follow the restart
   steps and get fresh agreement first. Pass the `record_id` from `status`
   to `setup`. Require `protected: true` and use its ID for review writes.
   Use the requested or invited Monday–Sunday week. With `read` on
   `weeks/YYYY-Www.md`, resume from the saved review's `answers`.
3. Handle explicit skips and substitution decisions through
   [plan](../plan/SKILL.md). For “keep it separate” record the declined
   pairing with `decide`. Send the full `versions` map from `week` including
   the completed activity's file version from `read`. If the reads disagree,
   discard the proposal and reread both sources. Check `outcomes` on reopening
   and leave that decision closed until the person reopens it. “I don't remember” leaves
   the outcome unknown.
4. Use the same `summary` as [progress](../progress/SKILL.md) for that week.
   Reflect what changed from the original plan, the agreed schedule,
   outcomes and recorded total physical activity so far. Keep partial attempts
   distinct from fulfilled commitments. For an `unknown` commitment in
   `links`, acknowledge the attempt instead of asking whether it happened.
   Clarify `incompatible` links through [log](../log/SKILL.md).
   A gap in logging leaves activity unknown.
5. Ask one question at a time. For a confirmed change, ask how it worked,
   for example “How did lunchtime work for you compared with the evening?”
   Completion alone doesn't tell you whether it helped. Explore barriers
   without blame. Ask permission before suggesting any adjustments.
6. Save confirmed answers by topic with `review`, the current weekly file
   version and `complete: false`. Acknowledge the answer and use the returned
   version. Reread after other writes or a conflict and clarify differences.
   On finishing, save `complete: true`. A pause leaves the review open.
7. Ask what they'd like to keep or change next week. Use
   [plan](../plan/SKILL.md) to check for incoming moves and get agreement
   on a specific plan before saving it. Finishing a review leaves existing
   commitments and goals intact.
