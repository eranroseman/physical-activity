# Coaching record commands

## Run a command

Run `python3 -B "<installed-plugin>/scripts/cli.py" <operation>` from any
folder. Resolve the absolute script path from the installed skill directory via
`../../scripts/cli.py` and use the resolved path in double quotes.
On Windows use `py -3 -B` if `python3` is missing.
Pass one UTF-8 JSON object on stdin and read one JSON object from stdout.
In Windows PowerShell write non-ASCII characters as `\uXXXX` in JSON,
for example `"Caf\u00e9"`. IDs and versions below are abbreviated. Use the
exact values from the script. Confirm only successful writes. See
[errors](#errors) for a nonzero exit.

With Claude Code's Bash tool, use a here-string to pass JSON through the
script's allow rule. For example, run
`python3 -B "/absolute/plugin/scripts/cli.py" status <<< '{}'`.
Shell-quote the entire JSON object. If the JSON contains an apostrophe,
escape it for Bash with `'\''` inside the single-quoted argument.

For `update`, use the [onboarding field names](#onboarding).

These commands have their own references.

- [Imports from CSV or a connected tool](imports.md)
- [Reminders](reminders.md#reminder-commands)
- [Deletion and starting again](deletion.md)

## First save

1. Call `status`. If `initialized` is true, use the returned `record_id`
   and continue to the requested action.
2. If `initialized` is false, send the following notice as its own public
   message in regular text, even if setup is already authorized.

   > I'll save this in a private folder on this computer. The record isn't
   > encrypted. Anyone with read access to that folder can read it. Your AI
   > provider processes what we say and any saved details I read into this
   > conversation.

3. After the public message has finished, start the `setup` tool call with
   `confirmed: true`. Keep the returned `record_id`.

Include the ID in every subsequent write. Omit it from reads.

| Operation | Request | Example result |
| --- | --- | --- |
| `status` | `{}` | `{"initialized":false}` |
| `setup` | `{"confirmed":true}` | `{"record_id":"0123456789abcdef0123456789abcdef"}` |
| `log` | `{"record_id":"0123456789abcdef0123456789abcdef","date":"2026-12-14","type":"walk","minutes":20}` | `{"id":"a-123","week":"2026-W51","version":"v1"}` |

## Show what's saved

For “What have you saved about me?” call `read` with no section (`{}`).
Summarize the counts, date ranges and topics briefly, then read the sections
they ask for. If nothing is set up, say so and leave the record uninitialized.

- `profile`, `preferences` and `goals` return `fields` and a section `version`.
- `completed`, `planned`, `reflections`, `reviews`, `sources` and `declined`
  return `entries`, each with its own ID and version. Optional inclusive
  `start` and `end` dates select overlapping weeks or activity dates.
- `reminders` returns invitation entries with delivery, postponement and
  reservation details.

## Completed activities

Each `log` creates a distinct entry. If a receipt is lost, check `completed`
before retrying. For an attempt, also see [links](#outcomes-and-decisions).

A receipt can include `possible_matches` with the ID, date, type, minutes and
any start time of each earlier entry. Matches use the activity type and
overlapping times. Missing times can suggest a match on the same date. The
activity is already saved, and the person decides whether it was a separate
outing. Use [removal](#remove-one-entry) if they confirm an entry is a duplicate.

| Field | Value | Required | Default |
| --- | --- | --- | --- |
| `date` | Local YYYY-MM-DD | Yes | |
| `type` | Text | Yes | |
| `minutes` | Nonnegative whole number, or `null` if unreported | Yes | |
| `start` | Local time with two hour digits, such as `09:00` | No | |
| `intensity` | Text | No | |
| `notes` | Text | No | |

Use `correct` with the entry's ID and version from `read`. Send only changed
fields. You can also correct a self-reflection or weekly review answers.
Use `null` to clear a start, intensity, note, reflection's activity link or
individual review answer. A correction replaces the old value.

| Operation | Request | Example result |
| --- | --- | --- |
| `read` | `{"section":"completed"}` | `{"entries":[{"id":"a-123","date":"2026-12-14","type":"walk","minutes":20,"version":"v1"}]}` |
| `correct` | `{"record_id":"0123456789abcdef0123456789abcdef","id":"a-123","version":"v1","fields":{"minutes":25}}` | `{"id":"a-123","version":"v2"}` |

## Remove one entry

Find it with `read`. For a planned activity offer a skip or move first unless
the entry was a mistake. Also check `declined` and `reminders` for its
`planned_id`. Use this table and the entry's links to explain what else
changes, then ask for confirmation. Only after agreement use `remove` with
the entry's ID and version.

| Removed entry | Effect on linked facts |
| --- | --- |
| Completed activity | Removing the completed activity also removes its import sources and declined pairings. If linked, the planned activity's outcome returns to `unknown`. The next preview checks those CSV rows again against the remaining activities. A self-reflection about the completed activity stays, without the link. |
| Planned activity | Its changes, declined pairings and pending reminders go. A linked completed activity stays, as unplanned activity. |
| Self-reflection | Nothing else changes. |
| Weekly review | A completed review gets no further invitations. An incomplete review keeps its invitation status, including any postponement. The person can still ask to review that week. |
| Import source on an activity | The activity keeps its details and links. The next preview checks the CSV row again and may suggest the same activity as a match. |
| Declined substitution | The pairing is open again, neither accepted nor declined. |

| Operation | Request | Example result |
| --- | --- | --- |
| `remove` | `{"record_id":"0123456789abcdef0123456789abcdef","id":"f-456","version":"v1","confirmed":true}` | `{"removed":"f-456"}` |

## Onboarding

Read the section to resume. Send its version and only confirmed fields to
`update`. Use `clear` with a list of field names to make those topics
unanswered again. Setting or clearing a goal needs `confirmed: true` after
specific agreement.

`profile` supports `motivation`, `background`, `current_activity`,
`past_experiences`, `limitations`, `health`, `constraints`, `barriers`,
`equipment`, `surroundings`, `available_time` and `confidence`. Each is
optional text, or `null` if skipped.

`goals` has one field.

| Field | Value | Required | Default |
| --- | --- | --- | --- |
| `goal` | Text of the agreed activity goal | Yes | |

`preferences` accepts these fields. Times can be `9:00` or `09:00`.

| Field | Value | Required | Default |
| --- | --- | --- | --- |
| `activities` | Text, or `null` if skipped | No | |
| `check_in_day` | Monday `1` through Sunday `7` | No | `7` |
| `check_in_time` | Local time | No | `18:00` |
| `daily_reminders` | `true` or `false` | No | `false` |
| `reminder_time` | Local time for schedules without a clock time | No | |

| Operation | Request | Example result |
| --- | --- | --- |
| `update` | `{"record_id":"0123456789abcdef0123456789abcdef","section":"profile","fields":{"motivation":"Walk with friends","equipment":null},"version":"v0"}` | `{"section":"profile","version":"v1","fields":{"motivation":"Walk with friends","equipment":null}}` |
| `update` | `{"record_id":"0123456789abcdef0123456789abcdef","section":"preferences","fields":{"daily_reminders":false},"version":"v1"}` | `{"section":"preferences","version":"v2","fields":{"daily_reminders":false}}` |
| `update` | `{"record_id":"0123456789abcdef0123456789abcdef","section":"goals","fields":{"goal":"Hike"},"version":"v0","confirmed":true}` | `{"section":"goals","version":"v1","fields":{"goal":"Hike"}}` |

## Self-reflections

| Field | Value | Required | Default |
| --- | --- | --- | --- |
| `date` | Local YYYY-MM-DD | Yes | |
| `text` | Only the person's own words | Yes | |
| `activity_id` | Identifier of a completed activity | No | |

Use `reflect` for a self-reflection about an activity or week. Save only
the person's own words. Keep your reflective listening and the chat history out
of these requests. Include the completed activity's `activity_id` when
relevant. Each call adds a new entry. Acknowledge the returned `fields` so the
person can check what was saved.

| Operation | Request | Example result |
| --- | --- | --- |
| `reflect` | `{"record_id":"0123456789abcdef0123456789abcdef","date":"2026-12-14","text":"I liked the view.","activity_id":"a-123"}` | `{"id":"f-456","version":"v1","fields":{"date":"2026-12-14","text":"I liked the view.","activity_id":"a-123"}}` |

## Versions and conflicts

Keep the ID and versions captured when preparing a proposal, preview or
scheduled check. A stale ID ends a scheduled check silently. Otherwise stop
and revisit the intent. Never fetch a new ID to replay an old request.

For revisions and link replacements, use [Plan change preview](#plan-change-preview).
For calls using `versions`, call `week` for each affected ISO week and put its single `version` in
`versions` under the week name. Find the original `week` by ID in
`read` with section `planned`. The current week is where it appears in
`active`. Use the completed activity's actual date for its week.

| Change | Weeks in `versions` |
| --- | --- |
| Plan or add activities | The requested week |
| Revise a planned activity with a week-version map | Original, current and any new destination |
| Decide, including undoing a decision | Original, current and the completed activity's week if involved |

If two reads give different versions for the same week, or a save returns
`conflict`, **start the proposal over**. Discard it, read every source again,
show the person what is there now and ask for fresh agreement.

## Weekly plans

Use `week` before proposing a plan or change. Weeks run Monday through Sunday.
The result shows the `original` weekly plan, planned activities `added` later,
agreed `changes`, currently `active` activities including incoming moves, and
`outgoing` moves. Additions count toward adherence like other planned activities.
To extend a plan, call `plan` again with only the newly agreed activities
and that week's current version. Successful plan, revision and decision
receipts return updated `versions`.

| Field | Value | Required | Default |
| --- | --- | --- | --- |
| `type` | Text | Yes | |
| `intensity` | Text | Yes | |
| `minutes` | Positive whole number | Yes | |
| `date` | Local YYYY-MM-DD in the requested week, or `null` for an open day | Yes | |
| `schedule` | Local time or text such as “after lunch” | Yes | |
| `fallback` | JSON object with `condition`, `type` and `minutes` | No | |

Create one entry per new occurrence. Use `date: null` for an open day.
A `schedule` can be a local time like `12:30` or text like “after lunch”.
Follow [One decision at a time](planning.md#one-decision-at-a-time) to agree on
the activities and fallback. Use `confirmed: true` after agreement.

| Operation | Request | Example result |
| --- | --- | --- |
| `week` | `{"week":"2026-W53"}` | `{"original":[],"added":[],"changes":[],"active":[],"outgoing":[],"version":"v0"}` |
| `plan` | `{"record_id":"0123456789abcdef0123456789abcdef","week":"2026-W53","activities":[{"type":"walk","intensity":"moderate","minutes":30,"date":"2027-01-03","schedule":"after lunch","fallback":{"condition":"rain","type":"indoor walk","minutes":10}}],"versions":{"2026-W53":"v0"},"confirmed":true}` | `{"ids":["p-123"],"versions":{"2026-W53":"v1"}}` |
| `revise` | `{"record_id":"0123456789abcdef0123456789abcdef","id":"p-123","changes":{"date":"2027-01-04"},"versions":{"2026-W53":"v1","2027-W01":"v0"},"confirmed":true}` | `{"id":"p-123","versions":{"2026-W53":"v2","2027-W01":"v1"}}` |

## Plan change preview

Call `preview_plan_change` before seeking agreement to revise an existing
planned activity, replace its activity link or reclassify a linked attempt.
The reply has `record_id`, `planned_id`, effective `current` fields (with `original_week`
and `week`), the exact `change`, affected `versions` and `preview_version`.
A link replacement also returns `current_activity` and `replacement_activity`.

- **Revision.** Preview with `{"operation":"revise","planned_id":"p-123","changes":{"date":"2027-01-04"}}`.
  After agreement, call `revise` with
  `{"record_id":"0123456789abcdef0123456789abcdef","id":"p-123","changes":{"date":"2027-01-04"},"preview_version":"v1","confirmed":true}`.
- **Replace a link with a different completed activity.** Preview with
  `{"operation":"replace","planned_id":"p-123","expected_activity_id":"a-123","activity_id":"a-456"}`.
  After agreement, call `decide` with
  `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-123","decision":"substitute","expected_activity_id":"a-123","activity_id":"a-456","preview_version":"v2","confirmed":true}`.
- **Count the same linked attempt as a substitution.** Use the same completed
  ID in both fields. The activity must still be linked as an attempt, including
  an incompatible attempt or agreed fallback. Preview with
  `{"operation":"replace","planned_id":"p-123","expected_activity_id":"a-123","activity_id":"a-123"}`.
  Show the planned activity and the details of the completed activity. Ask
  whether it should count as a substitution. After agreement, call `decide` with
  `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-123","decision":"substitute","expected_activity_id":"a-123","activity_id":"a-123","preview_version":"v3","confirmed":true}`.

Use the returned record ID and preview version. Send the exact previewed fields
with the write. A preview-based write uses `preview_version` in place of the
week-version map. A conflict calls for a fresh preview and agreement. A failed
replacement preserves the original link and completed activities.

## Outcomes and decisions

For an attempt link, `log` accepts `planned_id` and optional `basis`.
An existing completed activity can be linked with `decide` using `link` and both
IDs. The default basis is `attempt`. A fallback basis is the exact agreed
condition, such as `rain`.

`outcomes` measures each link against the latest agreed plan. Each link pairs
one planned activity with one completed activity. Each activity can have one link.

| Outcome | When it applies |
| --- | --- |
| `fulfilled` | A matching attempt reaches the planned minutes at the planned intensity or with intensity unreported. An agreed fallback reaches its own minutes with its matching type and condition as `basis`. An approved substitution also fulfills the planned activity. |
| `partial` | An attempt with reported minutes falls short of the required duration, reports a different intensity for the planned activity, or uses a different fallback type without the agreed condition as `basis`. |
| `skipped` | The person explicitly reported skipping that planned activity. |
| `unknown` | The planned activity has no link or skip, the linked attempt has unreported minutes, or the link is incompatible. An untimed attempt still appears in `links`. |

Type and intensity match regardless of capitalization. For each `unknown`
outcome, `reason_by_id` gives `no_link` for no credited activity,
`untimed_attempt` for an attempt with unreported minutes, or `incompatible_link`
for a link that needs clarification. Compatible untimed attempts still appear in
`links`. Incompatible links appear in `incompatible`.

`decide` uses [affected-week versions](#versions-and-conflicts) for ordinary
decisions and an exact [preview version](#plan-change-preview) for replacement.

A `needs_decision` receipt means the activity was logged separately because
the planned activity was skipped or already has an attempt or substitution. `unskip`
takes the planned ID. `unlink` removes the link for the two supplied IDs and
preserves the completed entry. `substitute`, `unskip` and `unlink` require
`confirmed: true` after agreement to the exact decision. Use the replacement
preview to switch to a different activity or change the linked attempt into a
substitution in one operation.

Check `outcomes` after corrections. Its `incompatible` map
and the correction receipt identify attempts that no longer match and
substitutions whose approved details changed. Use `read` on `completed` to
identify the link. An attempt has `basis`. An entry with `substitution: true`
can be approved again with a fresh `substitute` for the same pair.

`outcomes.declined` lists the declined pairs of completed and planned activities.

| Operation | Request | Example result |
| --- | --- | --- |
| `log` | `{"record_id":"0123456789abcdef0123456789abcdef","date":"2026-12-14","type":"indoor walk","minutes":10,"planned_id":"p-123","basis":"rain"}` | `{"id":"a-123","week":"2026-W51","version":"v2"}` |
| `decide` | `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-456","activity_id":"a-456","decision":"link","versions":{"2026-W51":"v3"}}` | `{"id":"p-456","versions":{"2026-W51":"v4"}}` |
| `decide` | `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-456","activity_id":"a-456","decision":"unlink","confirmed":true,"versions":{"2026-W51":"v4"}}` | `{"id":"p-456","versions":{"2026-W51":"v5"}}` |
| `decide` | `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-789","activity_id":"a-789","decision":"decline","versions":{"2026-W51":"v5"}}` | `{"id":"p-789","versions":{"2026-W51":"v6"}}` |
| `decide` | `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-789","activity_id":"a-789","decision":"substitute","confirmed":true,"versions":{"2026-W51":"v6"}}` | `{"id":"p-789","versions":{"2026-W51":"v7"}}` |
| `decide` | `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-012","decision":"skip","versions":{"2026-W51":"v7"}}` | `{"id":"p-012","versions":{"2026-W51":"v8"}}` |
| `decide` | `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-012","decision":"unskip","confirmed":true,"versions":{"2026-W51":"v8"}}` | `{"id":"p-012","versions":{"2026-W51":"v9"}}` |
| `outcomes` | `{"week":"2026-W51"}` | `{"by_id":{"p-123":"fulfilled"},"counts":{"fulfilled":1,"partial":0,"skipped":0,"unknown":0},"links":{"p-123":"a-123"},"incompatible":{},"reason_by_id":{},"declined":[],"rescheduled":[]}` |

## Summary

Call `summary` with inclusive local dates and the current local time. For example,
use `{"start":"2026-12-14","end":"2026-12-20","as_of":"2026-12-20T18:00:00-06:00"}`.

With one 30-minute walk planned and 20 minutes completed, it returns this.

```json
{
  "initialized": true, "start": "2026-12-14", "end": "2026-12-20", "open": true,
  "activities": 1, "active_days": 1, "known_minutes": 20, "missing_durations": 0,
  "active_weeks": 1, "returns": [],
  "weeks": [{
    "week": "2026-W51", "start": "2026-12-14", "end": "2026-12-20", "open": true,
    "activities": 1, "active_days": 1, "known_minutes": 20, "missing_durations": 0,
    "original": [{"id":"p-123","type":"walk","intensity":"moderate","minutes":30,"date":"2026-12-14","schedule":"after lunch"}],
    "added": [], "changes": [],
    "active": [{"id":"p-123","type":"walk","intensity":"moderate","minutes":30,"date":"2026-12-14","schedule":"after lunch"}],
    "outgoing": [],
    "version": "v2",
    "by_id": {"p-123": "partial"},
    "counts": {"fulfilled": 0, "partial": 1, "skipped": 0, "unknown": 0},
    "links": {"p-123": "a-123"},
    "incompatible": {}, "reason_by_id": {}, "declined": [], "rescheduled": []
  }]
}
```

Each entry in `weeks` combines the [plan](#weekly-plans) and
[outcomes](#outcomes-and-decisions) for that portion of the requested range.
Counts use the latest agreed dates. For a partial week, `undated` lists
planned activities without a day and `counts` omits them. Full weeks count them.

`activities`, `active_days`, `known_minutes` and `missing_durations` cover
completed activities by actual date, including unplanned activity. An item
in `returns` looks like `{"week":"2026-W51","gap_weeks":2}`.

## Weekly review

For an accepted weekly review, resume with `read` on `reviews`. Use the
invited week's review version or `"new"` for its first answer. For example,
call `review` with
`{"record_id":"0123456789abcdef0123456789abcdef","week":"2026-W51","answers":{"helped":"Company"},"complete":false,"version":"new"}`.
The result contains `id` and `version`. Each save merges answers by topic.
Set `complete` to `true` when the weekly conversation ends. A subsequent
plan requires its own agreement and command.

| Field | Value | Required | Default |
| --- | --- | --- | --- |
| `answers` | JSON object of confirmed answers by topic | Yes | |
| `complete` | `true` once the person finishes the check-in, otherwise `false` | Yes | |

## Errors

A nonzero exit returns an `error`. Never suggest editing the database directly.

| Error | Response |
| --- | --- |
| `conflict` | Follow [versions and conflicts](#versions-and-conflicts). |
| `invalid_input` | Check the request and current facts. If the response names a `field` that needs clarification, ask again about that detail only. |
| `invalid_csv` | Check the file path, read access, UTF-8 encoding and header before previewing again. |
| `not_found` | Find the current ID with `read` or `week`. |
| `unconfirmed` | Check the required explanation or agreement before confirming the specific operation. |
| `unavailable` | Check access to the record folder (`PHYSICAL_ACTIVITY_HOME` when set, otherwise `~/.physical-activity`). In Codex, have the person create that folder first, then add its absolute path to `sandbox_workspace_write.writable_roots`. In Claude Code, have them allow the installed script. |
| `damaged_record` | Explain that the contents can't be read or counted. A backup may restore them. Then offer [deletion](deletion.md). |
| `busy` | Retry once. If still busy, ask them to try later. |
| `unsupported_record` | Ask them to update the plugin. Never offer deletion. |
