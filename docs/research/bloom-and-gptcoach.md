# What Bloom and GPTCoach teach us about physical activity coaching

**GPTCoach studied the first conversation. Bloom studied how people return to a plan over several weeks.** Together they inform how our coach helps someone choose a weekly plan and revise it when life changes. Whether an AI coach helps people stay active over the long term remains open (GPTCoach §7, p. 18 and Bloom §8, p. 22).

Section and page numbers refer to the published CHI papers. The [comparison of other coaching plugins](similar-plugins.md) covers engineering patterns and testing.

## GPTCoach and the first conversation

Jörke et al., [GPTCoach: Towards LLM-Based Physical Activity Coaching](https://doi.org/10.1145/3706598.3713819), CHI 2025. [Stanford PDF](https://hci.stanford.edu/publications/2025/Joerke_GPTCoach.pdf).

**Approach.** GPTCoach adapted onboarding from Stanford’s Active Choices program. The coach explored past experiences, barriers and motivations before helping the person choose an activity goal and specify frequency, intensity, time and type (FITT). It separately selected the topic, chose a motivational interviewing technique and decided whether wearable data would help (§§4.2 and 4.4, pp. 7–9, Figure 3).

**Study.** Interviews with 12 health professionals and 10 potential coaching recipients informed the design. In a separate evaluation, 16 people each attended one supervised, hour-long session after sharing three months of HealthKit data. Researchers surveyed participants and hired six trained reviewers to assess the conversations for motivational interviewing techniques (§3.1, pp. 4–5 and §5, pp. 9–11).

**Findings and limits.** Participants rated comfort sharing concerns at 4.8 out of 5 on average and personalization of advice at 4.6. Some wanted detailed routines, while others valued flexibility. Data discrepancies could undermine trust when the coach took measurements at face value (§§6.1–6.2, pp. 12–14, Figure 4). Reviewers found that the coach often asked another question or gave information when it could have reflected the person’s reasons for change. The study left sustained behavior change and safe use without supervision untested (§6.4.1, pp. 16–17 and §7, p. 18).

## Bloom and the weekly plan

Jörke et al., [Bloom: Designing for LLM-Augmented Behavior Change Interactions](https://doi.org/10.1145/3772318.3790506), CHI 2026. [Stanford project page](https://stanfordhci.github.io/Bloom/).

**Approach.** Bloom extended GPTCoach with weekly check-ins and conversations between reviews. Its coach, Beebo, used conversation summaries, activity records and the person’s own assessment to revisit the weekly plan. People could reschedule activities or try alternatives. Bloom also displayed progress in a virtual garden and sent reminders (§§3.2–3.4, pp. 6–8).

**Study.** A four-week randomized field study included 54 iPhone and Apple Watch users in the final analysis. The full app group had 26 people. The other 28 still had planning, tracking, reflection questions and reminders, with no chatbot or AI personalization (§§5.1–5.3, pp. 11–12, Table 5 and Figure 5).

**Findings and limits.** Plans in the full app averaged 3.8 distinct activity types, compared with 2.5 in the control (§6.4, p. 18, Figure 8). The full app group reported a larger gain in satisfaction with their activity levels. Self-efficacy stayed flat in both groups. The authors reported survey results descriptively, without significance tests (§6.2, p. 16).

Both groups increased activity relative to baseline. The wearable data did not establish that adding the AI features increased activity or sustained it better than the control. The study had limited power to detect differences and compared several features together (§6.3, pp. 17–18, Table 7 and §8, p. 22).

## How this informs our plugin

| Research observation | Our v1 adaptation | What to check |
| --- | --- | --- |
| GPTCoach’s reviewers wanted more reflective listening (§6.4.1). | `coach` and `onboard` give the person room to explain a barrier before offering advice. | In the [setback case](../evals.md#short-cases), the coach acknowledges embarrassment and asks permission before giving advice. |
| GPTCoach sometimes treated incomplete device data as fact (§6.2.2). | `log` and `import` distinguish missing information from inactivity and surface uncertain matches. | An empty week stays unknown. [Replaying a CSV](../evals.md#short-cases) preserves the person’s correction. |
| Bloom users valued flexible adjustments and sometimes gave one-word answers to repetitive questions (§§7.2 and 7.4, pp. 20–22). | `check-in` and `plan` revisit what changed and seek confirmation for the specific adjustment. | When the person [corrects the coach’s explanation](../coaching.md#let-the-person-correct-the-reason-for-a-change), the plan stays intact until they agree. |
| Bloom calculated completion using the ratio of completed to planned duration (§6.4, p. 18). | `progress` separates [plan adherence from total physical activity](../adr/0003-planned-and-completed-activities.md). An agreed 10-minute fallback can fulfill a 30-minute commitment. | Only 10 minutes enter the total. Accepting dancing as a substitution changes adherence while the [45-minute total](../evals.md#the-45-minute-week) stays fixed. |
| Bloom evaluated its safety filters separately from the field study (§§4.2–4.3, pp. 9–10). | Our [coaching boundaries](../coaching.md#coaching-conversations) apply even when the person explicitly asks for a diagnosis. | Review the [injury scenario](../evals.md#short-cases) independently of whether the coach calculated progress correctly. |

Our [evaluation rubric](../evals.md#recommended-release-checks) checks the conversation and the saved record. Passing those checks cannot establish that the plugin changes a person's activity over time.

## What the published code does

This is a static review of selected files in [GPTCoach at `e97d960`](https://github.com/StanfordHCI/GPTCoach-CHI2025/commit/e97d960664da9096128eed348ba0a8c4478a7901) and [Bloom at `4854ec3`](https://github.com/StanfordHCI/Bloom/commit/4854ec37d617e7a873b9129f739df4c0794b844d). We did not run the apps or establish which revisions the researchers deployed in the studies.

The [five v1 regression cases](../evals.md#regressions-from-bloom-and-gptcoach) cover plan revisions, corrected proposals, reminder delivery, duplicate imports and activity queries.

### GPTCoach

GPTCoach [marks a user turn and subsequent replies as rewound](https://github.com/StanfordHCI/GPTCoach-CHI2025/blob/e97d960664da9096128eed348ba0a8c4478a7901/backend/gpt/messages.py#L205-L226) and [filters those messages out of the conversation context](https://github.com/StanfordHCI/GPTCoach-CHI2025/blob/e97d960664da9096128eed348ba0a8c4478a7901/backend/gpt/messages.py#L65-L101). We apply that idea to [a pending proposal](../plugin.md#confirm-the-current-proposal). Correcting the reason withdraws the suggestion while preserving confirmed activities and plans. This works without storing a transcript.

The [message handler](https://github.com/StanfordHCI/GPTCoach-CHI2025/blob/e97d960664da9096128eed348ba0a8c4478a7901/backend/gpt/messages.py#L372-L393) selects the next dialogue state and a coaching strategy. If the first reply lacks a tool call, a [second decision](https://github.com/StanfordHCI/GPTCoach-CHI2025/blob/e97d960664da9096128eed348ba0a8c4478a7901/backend/gpt/messages.py#L426-L437) determines whether to request one. In this revision, the [decision function](https://github.com/StanfordHCI/GPTCoach-CHI2025/blob/e97d960664da9096128eed348ba0a8c4478a7901/backend/gpt/messages.py#L274-L308) accepts both yes and no but returns yes for either. The [tool dispatcher](https://github.com/StanfordHCI/GPTCoach-CHI2025/blob/e97d960664da9096128eed348ba0a8c4478a7901/backend/gpt/functions.py#L20-L43) also overrides the requested data source, granularity and date with step count, month and September 16, 2024.

Our [activity query case](../evals.md#regressions-from-bloom-and-gptcoach) checks both decisions. A person who only wants to discuss a barrier receives a response without an activity query. When the person asks about a particular week, the requested period, the script arguments and the reported period must agree.

### Bloom

The [check-in opening](https://github.com/StanfordHCI/Bloom/blob/4854ec37d617e7a873b9129f739df4c0794b844d/backend/agents/checkin_chat.py#L54-L62) combines prior conversation summaries with [plan history](https://github.com/StanfordHCI/Bloom/blob/4854ec37d617e7a873b9129f739df4c0794b844d/backend/modules/plan_module.py#L467-L491), including the initial plan, midweek revisions and the latest plan. Our `check-in` and `progress` share one weekly summary so the coach can [ask how a change worked](../coaching.md#learn-from-a-change-to-the-plan) and report consistent totals.

Bloom schedules its [check-in summary](https://github.com/StanfordHCI/Bloom/blob/4854ec37d617e7a873b9129f739df4c0794b844d/backend/agents/checkin_chat.py#L218-L228) when the conversation reaches goodbye. This illustrates why our [quick log](../coaching.md#log-first-then-offer-a-review) saves a reported activity immediately, even when the person leaves before the review ends.

Bloom’s [workout reminder](https://github.com/StanfordHCI/Bloom/blob/4854ec37d617e7a873b9129f739df4c0794b844d/backend/modules/notification_module.py#L299-L329) reloads the plan and checks that it is active and still contains the workout. Our [delivery check](../plugin.md#check-reminders-at-delivery) also verifies the latest schedule, outcome and reminder preferences. A moved walk can still have the same identifier.

Bloom [groups potential duplicates](https://github.com/StanfordHCI/Bloom/blob/4854ec37d617e7a873b9129f739df4c0794b844d/backend/utils/plan_utils.py#L207-L232) using time overlap, activity type and duration. Its [plan matching function](https://github.com/StanfordHCI/Bloom/blob/4854ec37d617e7a873b9129f739df4c0794b844d/backend/utils/plan_utils.py#L310-L348) can mark a planned workout complete on a same-type overlap. We [separate three decisions](../plugin.md#separate-import-matching-from-plan-adherence) so a duplicate import of a short walk preserves partial completion.

Bloom uses different measures of completion for different purposes.

| Source | Calculation |
| --- | --- |
| [Bloom paper](https://doi.org/10.1145/3772318.3790506), §6.4, p. 18 | Duration of completed activities divided by duration of planned activities |
| [Frontend progress helper](https://github.com/StanfordHCI/Bloom/blob/4854ec37d617e7a873b9129f739df4c0794b844d/frontend/context/plan/computeProgress.ts#L3-L20) and [backend utility](https://github.com/StanfordHCI/Bloom/blob/4854ec37d617e7a873b9129f739df4c0794b844d/backend/utils/plan_utils.py#L189-L205) | Completed planned workouts divided by planned workouts |
| [Plan history calculation](https://github.com/StanfordHCI/Bloom/blob/4854ec37d617e7a873b9129f739df4c0794b844d/backend/modules/plan_module.py#L182-L204) | Completed planned workouts divided by all workout entries supplied to the calculation |

For example, with three planned walks, two completed walks and one extra dance session marked unplanned, the two count formulas give 2/3 and 2/4. Our [plan adherence measure](../adr/0003-planned-and-completed-activities.md) keeps the original three commitments. Dancing contributes to total physical activity and can fulfill the third commitment if the person agrees.

## Source materials

The [GPTCoach repository](https://github.com/StanfordHCI/GPTCoach-CHI2025#licensing) requires prior written approval to use or adapt its Active Choices dialogue prompts. The [Bloom repository](https://github.com/StanfordHCI/Bloom#licensing) requires approval for its prompts and safety taxonomy. The plugin uses original coaching guidance informed by the published methods.
