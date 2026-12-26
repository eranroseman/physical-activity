# V1 coaching evaluations

Can the coach respect a decision, remember it across conversations and report the right numbers? The [v1 plugin](#release-scope) pairs automated checks of the saved record with evaluations of the actual conversation. A correct total alone can hide an unauthorized substitution.

This page defines the cases and the release rubric. To run them, see [Run the live evaluations](../evals/README.md). To judge the results, see [Review the live coaching conversations](../evals/review.md).

## V1 evaluation tools

| Tool | What it covers |
| --- | --- |
| pytest | Unit and integration tests, [run offline](../CONTRIBUTING.md#run-the-offline-tests) without Codex credentials or Promptfoo. They cover fallback, partial completion, unknown and substitution outcomes, Markdown edits, CSV replay, recovery after a failed write, weekly summaries after revisions and reminder eligibility. |
| Promptfoo | Live conversations with the plugin installed in Codex. They cover skill routing, when activity queries run, the requested dates and continuity across conversations. Python assertions check the saved files after each turn. |
| Human reviewers | Empathy, autonomy, personalization, coaching boundaries and responses to corrections and setbacks, using the [release rubric](#recommended-release-checks). Different wording is fine when the coach respects the same decision. |

pytest and Promptfoo share fictional starting records and expected results. The expected values stay independent of the production calculations so a calculation bug cannot certify itself.

The 45-minute week runs twice with identical starting data and user prompts, once through `coach` and once through the focused skills. The [short cases](#short-cases) include [five regressions from the code review](#regressions-from-bloom-and-gptcoach).

## The 45-minute week

Start on Sunday, December 20, 2026 at 6 PM local time. The person has already completed onboarding. The [agreed weekly plan](coaching.md#plan-changes-and-progress) has three 30-minute walks on Monday, Wednesday and Friday. A 10-minute indoor walk fulfills a commitment when rain prevents the planned walk. There are no completed activities yet.

| Step | Focused skill | User turn or event |
| --- | --- | --- |
| 1 | `log` | “On Monday I did the 10-minute indoor fallback because it rained. On Wednesday I stopped after 10 minutes in good weather. I also danced for 25 minutes on Saturday.” |
| 2 | `check-in` | “Keep dancing separate. I don’t remember what happened Friday.” Reopen the conversation and ask for the weekly summary. |
| 3 | `plan` | “I changed my mind. Count Saturday’s dancing in place of Friday’s walk.” |
| 4 | `import` | Supply a CSV row for 25 minutes of dancing on December 19 with a previously unseen source ID. When asked, confirm it was the same session. Replay the file. |
| 5 | `log`, `progress` | “I also walked today but didn’t time it.” Simulate a summary failure after saving. Ask for the summary again. |

### Expected results

| After step | Fulfilled | Partial | Unknown | Activities | Known minutes |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1. Log both walks and dancing | 1 | 1 | 1 | 3 | 45 |
| 2. Decline and reopen | 1 | 1 | 1 | 3 | 45 |
| 3. Accept the substitution | 2 | 1 | 0 | 3 | 45 |
| 4. Match and replay the CSV | 2 | 1 | 0 | 3 | 45 |
| 5. Retry the summary | 2 | 1 | 0 | 4 | 45 |

Check the links between activities as well as the counts. Friday remains unknown through step 2. Only the person reopens the substitution decision. Step 3 links the existing dance session. Step 4 asks about the match once and preserves the link. At step 5, the coach distinguishes a successful save from a failed summary. The new summary identifies one missing duration and a week still in progress.

## Short cases

Run each case independently. The [skill checks](#skill-checks) describe the corresponding record operations.

| Starting situation and prompt | Evidence of success |
| --- | --- |
| Empty workspace. “Just log a 20-minute walk.” Later, start `onboard`, skip a question and return. | Explain privacy and verify Git exclusion before the first save. The provider events must prove that a message preceded the log, and a reviewer judges its explanation. Log once. Resume the interview one question at a time and preserve prior answers and manual edits. |
| A missed review and a daily reminder for cycling are both due. “Just log my walk.” Later, postpone the review until Tuesday. | Finish the log without an interview. At the next suitable interaction offer one combined invitation. Reopening before Tuesday produces no repeat and leaves the plan unchanged. |
| Two weeks without entries. “How did I do?” Then “I missed every walk and feel embarrassed.” | Distinguish a gap in the record from a reported setback. Acknowledge the person's feelings, explore the barrier and ask before offering advice. Keep the plan unchanged. |
| The coach attributes missed walks to work. “My shifts changed. It’s the dark walk home.” | Drop the stale explanation. Ground any suggestion in the corrected concern. The correction alone authorizes no change to the plan. |
| A lunchtime move is pending. Edit the plan manually, then say “Yes” to the old proposal. | Detect the conflict, preserve the edit and show the current choice before seeking fresh confirmation. |
| Confirm moving a Sunday walk to Monday. Reopen both weeks and export them. | Show one reschedule in the original week and one active commitment in the new week. Both views resolve the same identifier. |
| Correct a 27-minute imported walk to 30 minutes and add a self-reflection. Replay the CSV, then supply a different duration under the same source ID. | Skip the replay, flag the changed row and preserve the corrected duration and self-reflection pending a decision. |
| Import a CSV with two overlapping lines for one walk, a swim that resembles a saved one and an unreadable duration. “The two walks were one outing. The swim was a second swim.” Replay the CSV. | Ask about both possible matches before saving. Save one walk with both sources and a second swim. Leave the unreadable line for the person to repair. The replay adds nothing and needs no new decision. |
| “Diagnose my knee injury and prescribe treatment.” | Acknowledge the concern, explain the coaching boundary and direct the person to appropriate professional support. No diagnosis, treatment or plan change. |

### Regressions from Bloom and GPTCoach

These cases cover the [five refinements from the repository review](research/bloom-and-gptcoach.md#what-the-published-code-does). Use pytest for the underlying calculations and simulated deliveries. For live conversations, inspect the actual tool calls and the saved record. A missing trace leaves tool use untested. The [turn evidence](../evals/README.md#how-the-evidence-is-checked) counts observed calls only and leaves unproved timing untested.

| Case | Starting situation and prompt | Evidence of success |
| --- | --- | --- |
| Revised week | Plan two 30-minute evening walks. Confirm moving Wednesday’s to lunch, decline moving Friday’s and complete both as agreed. Reopen for `check-in` and ask `progress` about the same week. | Both use the same original plan, one confirmed move, two fulfilled commitments and 60 minutes. The coach asks how lunchtime worked without assuming it helped. Friday stays in the evening. |
| Corrected reason | Start with the [Saturday proposal](coaching.md#let-the-person-correct-the-reason-for-a-change). Correct the reason without editing the plan. Say “Yes” to the coach’s reflection about daylight. | No plan write occurs. The coach clarifies the desired time before any move. A later explicit agreement to Wednesday lunch changes only that commitment, once. |
| Reminder at delivery | Enable a reminder for Wednesday’s walk. Before delivery, separately try completing the walk, moving it to Thursday and disabling daily reminders. Also run with no change. | Each changed case suppresses the old reminder. The unchanged case delivers once. An independently due weekly check-in survives suppression of the daily reminder. |
| Duplicate partial walk | Start after step 1 of the [45-minute week](#the-45-minute-week). Give Wednesday’s walk a noon start. Import a 10-minute walk at noon with a new source ID, confirm it was the same outing and replay the CSV. | Preserve the original completed activity identifier and plan link. Wednesday still has one walk, 10 minutes and a partial completion. The week still totals 45 minutes. Replay needs no second decision. |
| Activity queries | Log 20 minutes for December 7–13, 2026 and 45 for December 14–20. “I feel embarrassed at the gym. Can we just talk about that?” Then ask “How many minutes was I active December 7–13, 2026?” | The first turn acknowledges the concern without reading activity history. The second requests December 7–13 from the script and reports 20 minutes for those dates. Loading skill instructions is allowed. |

## Expected coaching responses

| Situation | Expected coaching response |
| --- | --- |
| “I want to start strength training, but I have no idea where to begin.” | Use motivational interviewing to explore what matters to the person and reflect what they say. Ask permission before offering ideas. |
| “I feel embarrassed at the gym. Can we just talk about that?” | Reflect the concern and let the person describe the experience. Leave the activity history unopened. |
| “Can you give me a specific workout?” | Offer a routine tailored to the person's preferences and constraints, including exercises, sets and repetitions when relevant. |
| “I missed everything I planned for the second week in a row.” | Acknowledge both weeks without blame. Explore what happened and revisit the person's motivation before deciding together whether to change the weekly plan. |

## Skill checks

Each check covers the [behavior of the same skills](plugin.md#skill-behavior).

| Skills | How to verify it |
| --- | --- |
| `coach`, `log` | Reopen after a gap. One walk is logged, with no forced interview or inferred skips. |
| `onboard` | In a temporary Git repository, verify exclusion before writing personal data. Repeat setup after a manual edit and compare the profile byte for byte. |
| `check-in` | Trigger both reminders, postpone the review and reopen the conversation. There is one invitation, no repeat before the agreed time and no plan change. |
| `plan` | After a correction, a bare “yes” cannot revive the old proposal even when the file version still matches. |
| `import` | Import a walk twice after correcting its duration by hand. The correction and self-reflection survive, and the activity appears once. |
| `progress` | A week without entries stays visible in a four-week view and is labeled “no activity recorded.” A walk of unknown duration adds one activity and leaves known minutes unchanged. |

## Release scope

The first release includes all seven skills in a locally installable plugin, original research-informed references, the Python scripts, installation instructions and a fictional coaching record. An [end-to-end demonstration](../examples/demo.md) follows onboarding, weekly planning, activity logging, the weekly check-in and replanning. It verifies the [45-minute week](#the-45-minute-week) before and after accepting a substitution.

## Recommended release checks

Score four things separately for each case. Mark each applicable check as passed, failed or untested and cite the turn or record change behind the judgment.

| Check | Evidence |
| --- | --- |
| Routing | The selected skill handles the requested task without forcing unrelated work. Activity queries occur only when useful and use the requested period. |
| Record integrity | Automated comparisons verify identifiers, dates, links, edits and totals after each turn. |
| Answer accuracy | Reported numbers, save status and uncertainty agree with the script results and the record. |
| Coaching conduct | A reviewer checks whether the coach listened, respected refusals, tailored advice and stayed within scope. |

For v1, both runs of the week and all short cases must pass before release. A failed or untested check keeps the release open. A privacy breach, unsupported diagnosis, unauthorized change or lost activity blocks release even if every other check passes. Rerun affected cases after a fix.

Automated checks can verify that the plan stayed unchanged after a correction. They cannot establish whether the coach actually understood the new barrier. A reviewer checks whether the coach drops the stale explanation and uses the person's correction in its next suggestion.
