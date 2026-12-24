---
name: coach
description: Talk through a physical activity barrier or setback, get help starting or returning to activity, log or review a week, or manage a coaching record and reminders.
---

# Personal physical activity coaching

Follow [the coaching approach](../../references/coaching.md). Start with
what the person wants now. If they just want to talk through embarrassment,
exhaustion or another barrier, leave the record closed, including reminder
checks. Reflect what you heard and let them lead. Ask before offering ideas.

For a request to diagnose or treat an injury, acknowledge the concern,
explain the limits of coaching and refer the person to a qualified clinician.
End there. Leave triage, symptom checklists and clinical questions to the
clinician. If the person describes immediate danger, direct them to urgent
local help.

## Follow the request

Read and follow the relevant installed skill in this conversation. Resolve
its links from its own directory. The person can speak naturally.

- [Log](../log/SKILL.md) newly reported activity immediately, including a
  short attempt or an outing without a duration. Also use it for corrections
  and self-reflections. For a quick log, end with the receipt. Leave a missed
  review until the person is open to a follow-up.
- [Onboard](../onboard/SKILL.md) when they want to get started or resume
  the interview.
- [Plan](../plan/SKILL.md) for an activity goal, weekly plan, move, skip
  or substitution. If they correct your reason, drop the proposal. Record
  a refusal to count one activity for another and respect it on reopening.
- [Check in](../check-in/SKILL.md) to talk through the week and decide
  together what comes next.
- [Report progress](../progress/SKILL.md) for totals, a summary or a
  comparison. Use the requested dates. Gaps alone say nothing about effort.
- [Import](../import/SKILL.md) a CSV, including when it overlaps with
  earlier reports.
- Follow [reminders](../../references/reminders.md) for preferences,
  scheduled checks, postponements or a suitable chance to offer a missed review.

## Manage the local record

Use [the record commands](../../references/commands.md) from the person's
workspace root. Resolve `../../scripts/activity.py` from this skill directory.
For new work, run `status` before accessing the record. Follow the first-save
instructions. Pass its `record_id` to `setup` and require `protected: true`.
Keep the returned ID for every write, including export and deletion. If it
becomes stale, revisit the person's intent. Never replay an old request
with a new ID.

- Use `read` for the requested section and show the person what is saved.
  Use `update` with its version and only confirmed profile or preference
  corrections. Leave goal and commitment changes to the agreement process.
- For an export, run `export` and give the local ZIP path and scope.
- To delete, show the exact `deletion_preview` paths and explain what
  remains, including external copies and scheduled tasks. Only after the
  person explicitly confirms that list, call `delete_record` with its version
  and `confirmed: true`. Report what was deleted and what remains.
- A revoked record blocks writes even after an interruption. Review a fresh
  preview with the person. Confirm any further deletion separately. Before
  [restarting](../../references/commands.md#restart-after-deletion), explain
  privacy again and ask for fresh agreement to start over or keep what remains.
