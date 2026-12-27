# Editing the coaching record

Keep `coaching/.physical-activity-state` intact. The script manages this
file to stop old requests after deletion, including scheduled reminders.
It contains only the record ID and state. It stays out of exports. Use
[the restart steps](lifecycle.md#restart-after-deletion) to resume.

## Completed activities

A completed activity goes in the UTF-8 Markdown file for its local ISO week.
For example, this walk belongs in `coaching/weeks/2026-W51.md`.

```markdown
### Completed [a-c8b82a94-b48c-493b-be94-e777da964c6e]
- date: 2026-12-14
- type: walk
- minutes: 20
- start: 12:30
- intensity: easy
- notes: "Walked to the café.\nReturned through the park."

### My notes
I want to try the riverside path next time.
```

Keep the identifier when correcting an activity. The script gives a second
walk its own identifier even if both walks have the same details.

| Field | Value | Required | Default |
| --- | --- | --- | --- |
| `date` | Local YYYY-MM-DD in this file's week | Yes | |
| `type` | Text | Yes | |
| `minutes` | Whole number, or `unknown` if unreported | Yes | |
| `start` | Local time with two hour digits, such as `09:00` | No | |
| `intensity` | Text | No | |
| `notes` | Text | No | |
| `planned_id` | Identifier of the [planned activity](#attempts-and-substitutions) it attempts | No | |
| `basis` | `attempt` or the reported fallback condition | No | `attempt` |
| `provenance` | JSON list of [import sources](#imported-activities), managed by the script | No | |

The script reads named bullets immediately below the entry heading. Keep
the identifier in brackets. Entry names such as `### Completed` are
reserved. A damaged identifier stops the read and reports the line.
Spaces at the end of a heading are harmless. A blank
line or a new heading ends the field list. Write free notes there in any
Markdown you like. A field uses one physical line. For a multiline value,
use a double-quoted JSON string with `\n` for each line break.

If a correction reports a conflict, read the current file and check the
affected line with the person before retrying with its new version.

## Onboarding

Each section has its own file with one entry. For example, in `profile.md`
this person answered one question and skipped equipment. A later answer
replaces `null`. Quote the literal word `"null"` if it is part of an answer
on its own.

```markdown
### Profile [u-f047edc9-09e5-4fe7-afe1-1aeded039133]
- motivation: Walk with friends
- equipment: null
```

`profile.md` supports `motivation`, `background`, `current_activity`,
`past_experiences`, `limitations`, `health`, `constraints`, `barriers`,
`equipment`, `surroundings`, `available_time` and `confidence`. Each is
optional text, or `null` if skipped.

`goals.md` has one field.

| Field | Value | Required | Default |
| --- | --- | --- | --- |
| `goal` | Text of the agreed activity goal | Yes | |

`preferences.md` accepts these fields. Times can be `9:00` or `09:00`.

| Field | Value | Required | Default |
| --- | --- | --- | --- |
| `activities` | Text, or `null` if skipped | No | |
| `check_in_day` | Monday `1` through Sunday `7` | No | `7` |
| `check_in_time` | Local time | No | `18:00` |
| `daily_reminders` | `true` or `false` | No | `false` |
| `reminder_time` | Local time for schedules without a clock time | No | |
| `invitations` | JSON object of [delivery status](#reminders-and-weekly-answers), managed by the script | No | |
| `reservations` | JSON object of [pending deliveries](#reminders-and-weekly-answers), managed by the script | No | |

## Self-reflections

Each self-reflection has its own identifier in `reflections/YYYY-MM-DD.md`.

| Field | Value | Required | Default |
| --- | --- | --- | --- |
| `date` | Local YYYY-MM-DD matching the filename | Yes | |
| `text` | Only the person's own words | Yes | |
| `activity_id` | Identifier of a completed activity | No | |

For example, this entry in `reflections/2026-12-14.md` uses the optional
`activity_id` to link to the walk above.

```markdown
### Reflection [f-71bf4a93-6bcb-40f5-bdd3-93cdeaa72fd4]
- date: 2026-12-14
- text: I liked the view.
- activity_id: a-c8b82a94-b48c-493b-be94-e777da964c6e
```

## Weekly plans

A planned activity keeps its identifier and its place in the original
weekly file. This example in `weeks/2026-W53.md` shows an agreed move
from Sunday to Monday. The walk is now active in `2027-W01`.

```markdown
### Planned [p-d81a55c4-044e-41bb-86f5-bf27198101df]
- type: walk
- intensity: moderate
- minutes: 30
- date: 2027-01-03
- schedule: after lunch
- fallback: {"condition":"rain","type":"indoor walk","minutes":10}
- change: {"date":"2027-01-04"}
```

Each occurrence has its own entry.

| Field | Value | Required | Default |
| --- | --- | --- | --- |
| `type` | Text | Yes | |
| `intensity` | Text | Yes | |
| `minutes` | Positive whole number | Yes | |
| `date` | Local YYYY-MM-DD in this file's week, or `null` for an open day | Yes | |
| `schedule` | Local time or text such as “after lunch” | Yes | |
| `fallback` | JSON object with `condition`, `type` and `minutes` | No | |
| `change` | JSON object with just the fields that changed | No | |
| `skipped` | `true` for an [explicit skip](#attempts-and-substitutions) | No | |
| `declined` | JSON list of [declined substitutions](#attempts-and-substitutions) | No | |
| `activity_id` | Identifier of the [accepted substitution](#attempts-and-substitutions) | No | |
| `activity_version` | Fingerprint of that activity, managed by the script | No | |

Each confirmed revision adds one `change` line. Read these lines in order.
Opening the day after a move keeps the walk in the week it moved to. See
[why a move stays in its original file](https://github.com/eranroseman/physical-activity/blob/main/docs/adr/0005-rescheduled-activities.md).

## Attempts and substitutions

A completed activity can have a `planned_id` line with the planned activity's
identifier. Its `basis` is `attempt` by default or the reported fallback
condition, such as `rain`. The script compares the corrected activity with
the current plan each time it reports outcomes. An ordinary attempt with a
different reported intensity counts as partial. Capitalization and missing
intensity have no effect. A fallback uses its own condition, type and duration.

Activity types ignore capitalization. A matching attempt with unknown
minutes stays linked and needs no daily reminder. A type that matches neither the planned activity nor its
fallback appears in `outcomes.incompatible` and leaves the reminder eligible.
Confirm removal with [the unlink command](commands.md#outcomes-and-decisions)
to clear just `planned_id` and `basis` before linking another attempt.

The original planned entry holds these optional decisions.

* `skipped: true` marks an explicit skip.
* `declined` is a JSON list of completed activity identifiers the person
  declined to count as substitutions for this commitment.
* `activity_id` identifies the one existing completed activity accepted as a
  substitution. Accepting it removes that pairing from `declined`.
* `activity_version` holds a fingerprint of that activity's ID, date,
  type, minutes, intensity and start time. Changing notes or attaching
  a CSV keeps the approval. If the fingerprint is missing or no longer
  matches, including after a manual edit, the outcome stays unknown and
  the reminder eligible until the person
  [confirms or removes the link](commands.md#outcomes-and-decisions).

An attempt or substitution links one completed activity to one commitment.
The completed activity retains its own date, type and minutes. See
[why planned and completed activities stay distinct](https://github.com/eranroseman/physical-activity/blob/main/docs/adr/0003-planned-and-completed-activities.md).

## Imported activities

Each completed activity can have a `provenance` bullet containing a JSON
list. Each item has a `source`, optional `source_id`, a `fingerprint` of
the normalized CSV fields and an `occurrence` number. Without a source ID,
the number distinguishes identical rows in one export. For example, two
confirmed walks can share a fingerprint with occurrences 1 and 2.

Correct the activity's date, minutes or other details in its ordinary
bullets. The original import information lets the script recognize the row
again after a correction. Confirming another source for the same outing
adds to that list and keeps the activity identifier.

## Reminders and weekly answers

Daily reminders apply to dated activities with a specific local time.
For a schedule such as “after lunch”, the script uses `reminder_time` if
the person chose one. In `preferences.md`, `invitations` maps each invitation
ID to `null` for delivery or a local date and time with UTC offset for a
postponement. The script stores a ten-minute expiration for each pending
delivery in `reservations`. Turning off daily reminders clears their
postponements and reservations. Weekly invitations keep their own status.

A week can have one review.

| Field | Value | Required | Default |
| --- | --- | --- | --- |
| `answers` | JSON object of confirmed answers by topic | Yes | |
| `complete` | `true` once the person finishes the check-in, otherwise `false` | Yes | |

```markdown
### Review [r-7a0f8e25-90e9-4250-b366-7fcabba01bb7]
- answers: {"helped":"Company"}
- complete: false
```
