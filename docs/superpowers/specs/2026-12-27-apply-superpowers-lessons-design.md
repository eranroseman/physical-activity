# Apply the Superpowers lessons in one plugin change

## Intent

Make the seven Physical Activity skills easier to select and follow, move deterministic work into the shared CLI, and make conversation failures easier to diagnose. Deliver the skills, references, scripts and evaluation changes together. Test them as one installed plugin candidate.

Keep the existing skill names, host entry points, coaching method, record format and confirmed decisions. Development, installation checks and evaluations use fictional records in temporary `PHYSICAL_ACTIVITY_HOME` directories. Live evaluation artifacts stay local under the existing evaluation workflow.

## Approaches

| Approach | Trade-off |
| --- | --- |
| Start with a single coaching conversation | Fast feedback on one handoff, with the other lessons to address afterward. |
| Start with the skills and references | Clarifies the instructions. The two-write replacement and manual version collection still need their own implementation. |
| **Implement the full set together, as requested** | The CLI and its consumers can change together, and the final installed candidate can exercise the complete workflow. The implementation can still build and test each dependency in order. |

## Skills and references

- **Discovery.** Give all seven skill descriptions concise, trigger-first wording that uses the person's language. Distinguish weekly reflection in `check-in` from a question about recorded totals in `progress`, an activity correction in `log` from a profile or preference correction in `coach`, and onboarding from a quick save. Include the existing intent to revise, skip, substitute, resume or finish an import where relevant.
- **Entry points.** Route a correction or link operation to its procedure before the normal new-activity save in `log`. A request to correct an entry checks whether that entry exists before any setup. In `plan`, handle explicit skips and substitutions in their own procedure before the routine for proposing a weekly plan. A newly reported activity still gets saved first.
- **Handoffs.** When `log` calls `plan` for a substitution, carry the saved activity ID, the commitment when known, and the exact pending decision. Resume the relevant procedure with that saved entry. When `check-in` calls `progress`, carry the requested week and the receipts for new activities already saved on the turn. The caller can use the returned facts and finish its own task. Use specific handoffs at these points.
- **Reference ownership.** Link to the CLI invocation section and the relevant operation at the step that needs it. Let `log` and `plan` own decisions about what to ask or do. Let the record reference explain arguments, receipts and errors, including the outcome and version fields. Use one deletion procedure that previews the scope before asking for confirmation. Put connected-source intake, scoped consent and row mapping together in the conditional import reference. Keep shared references and the CLI at plugin level.
- **Reminders.** The scheduled prompt invokes `check-in`, supplies its record ID and any required activity timing fields, and points to the shared delivery procedure. That procedure controls reservation, delivery and acknowledgment. Use the reservation deadline returned by the command. Report a saved preference and a verified host schedule change as separate facts. A scheduler error after a successful preference save gets a clear partial-success reply.
- **Progress replies.** A question about one measure leads with that measure and the returned dates, with open-period or missing-duration information when it qualifies the answer. Comparisons and full reviews can use the weekly table or chart. Use the shared outcome reason to distinguish an untimed attempt, an incompatible link and a commitment with no linked report. Show the person's own account separately from a tentative coaching interpretation when the interpretation grounds a proposed change.

The agent interprets the person's intent and agreement. Those depend on the conversation. The CLI provides and validates the record facts, and host scheduling provides its own result. This division gives the agent the evidence it needs for its next action.

## Shared CLI

### Plan change preview

Add one read-only preview for two changes to an existing commitment: revising its agreed fields and replacing its current activity link. Return the current facts, the validated change, the affected week versions and the record identity that produced them. Preview and write share the calculation of affected weeks. A revision covers the original, current and proposed destination weeks. A replacement uses the weeks described below. The skill can show the full proposal from a single snapshot.

Use the existing versioning approach to issue a preview version bound to the operation, exact validated change, record identity and affected week versions. The skill shows the proposal before consent and sends the same change and preview version on agreement. Recompute and compare the preview version under the existing write lock. A changed patch, stale record ID or stale version leaves the record untouched and sends the proposal back for fresh review. Existing callers of `revise` can continue using the affected-week version map.

### Replace a link in one write

Extend substitution to accept an expected current linked activity ID and the preview version for an explicitly approved replacement. Check the record identity, current link, target eligibility, preview version and both completed activities under the existing write lock. The affected weeks include the commitment's origin and current schedule, and the prior and proposed activities' actual weeks. Apply the replacement and its outcome as one write. Preserve both completed entries, their reflections, and their source history. A stale or conflicting replacement, including a target already linked elsewhere, leaves the original link intact. Standalone unlink, a substitution with an open commitment and existing CLI callers retain their behavior.

### Return facts the scripts already know

- Add an outcome reason keyed by commitment ID to `outcomes` and to each weekly view in `summary`. For an `unknown` outcome, distinguish no linked report, an untimed compatible attempt, and an incompatible link. Retain existing totals, statuses, link maps and reminder eligibility. Update the executable reference examples alongside the response.
- Return `reserved_until` when `reserve` actually issues a reservation. Use the timestamp produced by the script. Existing empty responses, versions and acknowledgment behavior retain their meaning.

## Evaluation and release evidence

Use the existing fictional cases, CLI receipt evidence and local review packet. A failing run should show the first mismatch the evidence can establish, such as the selected skill, command arguments, command result, saved record or final reply. Cite a turn and its artifact. Mark a step untested when the host trace cannot prove it. Apply the same rule to success claims about scheduling.

| Case | Observable result |
| --- | --- |
| Plain-language intent | With the plugin installed, send untagged prompts that distinguish an activity correction from a profile correction and a reflection from a request for totals. Check the observed route and whether the requested record operations took place. The same review tool accepts named and unnamed prompts. |
| Coaching handoff | In a fictional record with Friday's commitment, ask `coach` to log a dance and count it in place of the walk. Check the `log` receipt once, the completed ID used by `plan`, and the final record and reply. Exercise the installed workflow in Codex and Claude Code. A separate weekly review turn with newly reported activity verifies one save and the exact requested week in `progress`. |
| Plan changes | Preview a revision crossing a week boundary. A modified patch, relevant write or replacement record invalidates the old proposal. Preview a link replacement with activities from separate weeks. After approval, both completed entries survive and the commitment points to the new one. Simulate a stale link, version conflict and occupied target to verify the prior link survives. |
| Report and reminder evidence | Compare a one-measure answer with a fuller review, including an untimed attempt and an incompatible link. In a controlled scheduler-failure case, prove that the preference saved and that the coach never claims a schedule was created. Check that a successful reservation exposes its actual deadline and accepts the existing acknowledgment. |
| Package and regression | Run the offline suite, lint, install smokes and the affected conversation cases against the integrated candidate. Run the existing live release rubric when releasing. Record any unavailable host or evidence check as untested and identify the specific blocker. |

Capture baseline behavior for the narrow coaching cases and compare the integrated candidate using the same fictional inputs. Use the evidence to tune wording and keep the existing examples executable. The implementation plan can choose helper names, payload field names beyond the decision above, and the smallest changes to the current runner that make these checks observable.
