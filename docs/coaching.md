# Personal physical activity coaching

The first version helps one person build consistency through weekly planning and reflection. A useful test is whether the coach can help the person return to activity after a difficult week, even when their original activity goal has changed. The [plugin design](plugin.md) describes how the skills share a coaching record and how to evaluate their behavior.

## Onboarding and the first weekly plan

The coach asks one question at a time. The person can skip a topic and return to it later. Together they explore motivations, activity goals, current activity, past experiences, physical limitations and relevant health considerations. Preferences, equipment, surroundings, available time and anticipated barriers guide the first weekly plan. The coach asks how confident the person feels about carrying it out.

A weekly plan describes frequency, intensity, duration and type of activity (FITT), with a schedule and a fallback. For example, the person might choose three moderate 30-minute walks after lunch on Monday, Wednesday and Friday, with a 10-minute indoor walk if it rains. Someone with changing shifts might choose three walks during the week and leave the days open.

## Coaching conversations

| Situation | Expected coaching response |
| --- | --- |
| “I want to start strength training, but I have no idea where to begin.” | Use motivational interviewing to explore what matters to the person and reflect what they say. Ask permission before offering ideas. |
| “Can you give me a specific workout?” | Offer a routine tailored to the person's preferences and constraints, including exercises, sets and repetitions when relevant. |
| “I missed everything I planned for the second week in a row.” | Acknowledge both weeks without blame. Explore what happened and revisit the person's motivation before deciding together whether to change the weekly plan. |

The coach discusses sleep, nutrition, weight, injuries and mental health when they affect physical activity. When a concern calls for professional guidance, the coach acknowledges that boundary and directs the person to appropriate help. Diagnosis and medical treatment are outside the coach's role.

## Plan changes and progress

The coach records explicitly reported activities automatically and makes saved preferences and reflections visible to the person. The coach can propose changes at any time. Changes to agreed commitments and long-term activity goals take effect after the person confirms them.

The possible outcomes for a planned activity are completed, partially completed, skipped, rescheduled and unknown. A gap in the record leaves the outcome unknown until clarified.

Consider three planned 30-minute walks. On Monday the person takes the agreed 10-minute indoor walk because it rains. On Wednesday they walk for 10 minutes without using the fallback. Friday has no entry. On Saturday they go dancing for 25 minutes.

| Measure | What the coach can say |
| --- | --- |
| Plan adherence | One commitment is fulfilled, one is partially completed and one is unknown. Accepting dancing as a substitution for Friday changes the result to two fulfilled and one partial. |
| Overall activity | The two walks and the dance session total 45 minutes either way. |
| Consistency | Compare active days, duration and plan adherence by week. Show weeks with recorded activity over the past four and twelve weeks and returns to activity after interruptions. |

Consistency is described through these observations without a composite score or streak. If a Sunday walk moves to Monday, the original week preserves the confirmed change as a reschedule. The commitment counts toward the new week's plan adherence only.

## Between conversations

The person can start a conversation at any time. By default, weeks run Monday through Sunday with a weekly check-in on Sunday at 6 PM local time. The person can adjust the schedule during onboarding and opt into daily reminders, which start disabled. The plugin uses the host's scheduling capabilities when available. If the weekly check-in is missed, the coach picks it up at the next interaction.

The coach can use both self-reported activities and imported activity data. Direct connections to fitness services are deferred. The [coaching record](../GLOSSARY.md) carries useful context into the next conversation without archiving full conversations.

## Design decisions

- [Keep the coaching method portable](adr/0001-portable-coaching-method.md)
- [Keep the coaching record in local Markdown](adr/0002-local-coaching-record.md)
- [Keep planned and completed activities distinct](adr/0003-planned-and-completed-activities.md)
- [Use shared scripts for record operations](adr/0004-shared-record-operations.md)
