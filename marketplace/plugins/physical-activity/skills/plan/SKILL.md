---
name: plan
description: Agree on a weekly activity plan, change a commitment or goal, move a planned activity, or decide whether a substitution counts.
---

# Plan or revise a week

Use [coaching](../../references/coaching.md) and [agreement](../../references/planning.md).
For a newly reported activity, [log it](../log/SKILL.md) first. Reuse
the existing entry when discussing an activity already logged.

1. Follow [the record commands](../../references/commands.md) from the
   person's workspace. Run `status`. If uninitialized, explain local storage
   under `coaching/`, Git exclusion and configured provider processing
   before the first save. If revoked, follow the restart steps and obtain
   fresh agreement first. Pass the `record_id` from `status` to `setup` and
   require `protected: true`. Capture the returned ID with the proposal.
   Use `read` for relevant goals, preferences and constraints. For commitments, use
   `week` for the local ISO week. Start from `active`, including incoming moves.
   Before proposing a move to another week, read that week too. If the
   same path has different versions, discard the proposal and reread both weeks.
2. Show one proposal grounded in the person's reason. Include FITT, schedule
   and fallback for the affected activities. Keep the exact proposal and
   its versions in this conversation. Ask for agreement. Drop the proposal on
   refusal or correction. Clarify an ambiguous “yes” before writing.
3. Use the proposal's `record_id` and versions. If the ID becomes stale,
   drop the proposal and revisit the person's intent. Set `confirmed: true`
   only on clear agreement to the specific change.
   - **First plan.** Call `plan` once with one entry per new occurrence and
     the entire `versions` map from `week`. Count incoming moves in the
     proposal and keep their existing entries. For flexible days use `date: null`.
   - **Existing commitment.** Call `revise` with its ID, only the agreed
     changes and one `versions` map combining the current and destination
     weeks, including any `"missing"` values. A Sunday move to Monday is
     one revision. Check both weeks with `week` to see the outgoing move
     and the same ID active in the new week.
   - **Activity goal.** Agree separately. Call `update` on `goals` using
     the version from `read` of `goals.md`. Leave the weekly plan intact.
4. Confirm only what the successful receipt identifies. On conflict,
   withdraw the proposal, reread and show the current choice. Get fresh
   agreement before trying again. If a summary fails, retry only `summary`.

## Substitutions and skips

Check `outcomes` for existing links and declined pairs before suggesting a
substitution. [Clarify incompatible attempts](../log/SKILL.md) first.
Respect a refusal until the person explicitly reopens it.
Pass the active week's full `versions` map to every `decide` call. For a
pairing or unlink, use `read` to identify the completed activity and add
its file version to the same map. If a shared version differs, discard
the proposal and reread both sources. With both IDs, use `decline` for
“keep it separate” or `substitute` and `confirmed: true` for explicit acceptance.
Report the decision after success. Never log the activity again. Use `skip`
only when the person explicitly reports skipping that commitment.
With explicit agreement, undo a skip with `unskip` or remove a substitution
with `unlink` and both IDs. Include `confirmed: true` in either case.
If approved details changed or are missing, ask whether the current
activity still counts. Fresh agreement allows `substitute` for that same pair.
