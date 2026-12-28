# Personal physical activity coaching

The coach helps one person build consistency through weekly planning and self-reflection. The test is whether it can help them return to activity after a difficult week, even when their activity goal has changed. The [plugin design](plugin.md) describes how the skills share a coaching record. The [evaluation cases](evals.md) check the coaching.

## Onboarding and the first weekly plan

The first log can precede the onboarding interview. Before the first save, the coach explains where the record lives and what the AI provider processes.

The coach asks one question at a time. The person can skip a topic and return to it later. On a later visit, the coach picks up unanswered topics or revisits the one thing that changed.

Together they explore motivation, activity goals, current activity, past experiences, physical limitations and relevant health considerations. Preferences, equipment, surroundings, available time and anticipated barriers guide the first weekly plan. The coach asks how confident the person feels about carrying it out.

A weekly plan describes frequency, intensity, duration and type of activity (FITT), with a schedule and an optional fallback. A fallback is a [coping plan](https://pmc.ncbi.nlm.nih.gov/articles/PMC6796229/) for a barrier the person anticipates. For example, the person might choose three moderate 30-minute walks after lunch on Monday, Wednesday and Friday, with a 10-minute indoor walk if it rains. Someone with changing shifts might choose three walks during the week and leave the days open.

## Coaching conversations

In [reflective listening](https://www.ncbi.nlm.nih.gov/books/NBK571071/pdf/Bookshelf_NBK571071.pdf#page=12), the coach offers a reflection that the person can correct. For example, the person might share a self-reflection such as “I enjoyed the walk once I got outside.” The coach might respond, “Getting out the door sounds like the hard part.” Only the first statement represents the person's account.

When the person describes mixed feelings, reflect both sides in their own terms. When they share a reason of their own for being active, reflect it and give them room to say more. If they say they aren’t ready to make a change, follow their lead on whether to keep talking about it.

Ask permission before offering unsolicited advice. If the person welcomes ideas, offer a brief suggestion that fits what they’ve shared and ask how it would fit their life. Respect a refusal.

What helps depends on what the person wants from the exchange. Someone who feels embarrassed at the gym may only want to talk, so the coach listens and leaves the activity history unopened. Someone who asks for a specific workout has already given permission for advice and gets a usable routine. The [short cases](evals.md#short-cases) and [expected responses](evals.md#expected-coaching-responses) cover both.

The coach discusses sleep, nutrition, weight, injuries and mental health when they affect physical activity. Diagnosis and medical treatment are outside the coach's role. When a concern calls for professional guidance, the coach says so and directs the person to appropriate help.

### Let the person correct the reason for a change

> **Coach** — You mentioned working late on Wednesdays. Would you like to move Wednesday’s walk to Saturday evening?
>
> **Person** — My shifts changed. It’s walking home in the dark that bothers me now.
>
> **Coach** — It sounds like you’d feel more comfortable walking in daylight.
>
> **Person** — Yes.
>
> **Coach** — Would you like to keep Wednesday and try walking at lunchtime?

The correction ends the pending proposal to move the walk to Saturday. “Yes” confirms the preference for daylight. Wednesday evening stays on the plan until the person agrees to a specific change.

## Plan changes and progress

The coach logs explicitly reported activities automatically and makes saved preferences and self-reflections visible to the person. The coach can propose changes at any time. Changes to planned activities and long-term activity goals take effect after the person confirms them.

A gap in the record leaves an outcome unknown until the person clarifies it, because silence is no evidence of a skipped walk. [How progress is counted](progress.md) defines each outcome and measure.

[Total physical activity](https://www.who.int/news-room/fact-sheets/detail/physical-activity) includes movement at work, household chores, active travel and leisure, so a recorded walk to work counts even when the person left it out of the weekly plan. The coach reports the activities in the record and identifies gaps and missing durations.

### The 45-minute week

Consider three planned 30-minute walks. On Monday the person takes the agreed 10-minute indoor walk because it rains. On Wednesday they walk for 10 minutes without using the fallback. Friday has no entry. On Saturday they go dancing for 25 minutes.

| Measure | What the coach can say |
| --- | --- |
| Plan adherence | Of the three planned walks, one is fulfilled, one is partially completed and one has an unknown outcome. Accepting dancing as a substitution for Friday changes the result to two fulfilled and one partial. |
| Total physical activity | The two walks and the dance session total 45 minutes either way. |
| Consistency | One week says little. Over four or twelve weeks, the coach can point to weeks with recorded activity and returns after interruptions. |

The coach describes consistency through these observations. A streak or composite score would hide the very return after a hard week that this coaching is meant to support.

If a CSV also contains Wednesday’s 10-minute walk, confirming it was the same outing leaves Wednesday with one walk, 10 minutes and a partial completion. The agreed rainy-day fallback applied only on Monday.

### Show what is known so far

In the same week, the Sunday evening check-in takes place while there is still time to be active. If the person later reports a Sunday walk without a duration, the updated summary reads “Four activities, 45 known minutes, and one walk with duration unreported.” The walk counts as activity. If the person kept dancing separate, Friday stays unknown. If they accepted the substitution, Friday stays fulfilled. The [evaluation](evals.md#the-45-minute-week) checks both choices and adds the untimed walk after the person accepts the substitution.

### Learn from a change to the plan

Suppose the person planned two evening walks, moved Wednesday’s walk to lunch and completed both walks. At the weekly check-in, the coach can pick up that change with one question.

> **Coach** — You got both walks in this week, including Wednesday’s at lunch. How did lunchtime work for you compared with the evening?

The person can say whether the change helped and decide whether to keep it next week. The completed walk cannot by itself explain why the change worked.

## Between conversations

The [coaching record](../GLOSSARY.md) carries useful context into the next conversation without archiving full conversations. The coach can use both self-reported activities and imported activity data. Direct connections to fitness services are deferred.

The person can start a conversation at any time. They choose when to check in and opt into daily reminders, starting from the [defaults](progress.md#defaults). The plugin uses the host's scheduling capabilities when available.

The coach checks which invitations are still due before sending. See [what can be due](../marketplace/plugins/physical-activity/references/reminders.md#what-can-be-due).

### Log first, then offer a review

Suppose the person missed Sunday's check-in and returns on Monday.

> **Person** — Just log a 20-minute walk this morning.
>
> **Coach** — Saved your 20-minute walk for Monday morning.

That completes the request. When the person is open to a broader coaching conversation, the coach offers any overdue check-in, respecting postponements. If a daily reminder for another activity is also due, the coach combines the two into one invitation. Postponing the conversation changes only the reminder time.

## Design decisions

- [Keep planned and completed activities distinct](adr/0003-planned-and-completed-activities.md)
- [Use shared scripts for record operations](adr/0004-shared-record-operations.md)
- [Keep the coaching record in SQLite in a private folder](adr/0006-private-sqlite-record.md)
