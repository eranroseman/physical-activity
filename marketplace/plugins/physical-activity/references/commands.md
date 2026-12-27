# Coaching record commands

Run `python3 -B "<installed-plugin>/scripts/cli.py" <operation>` from
the person's workspace root. Resolve the script relative to the installed
skill directory via `../../scripts/cli.py`. Pass one JSON object on
stdin and read one JSON object from stdout. Record paths are relative to
`coaching/`. Use the exact identifiers and versions returned by the command.

These commands have their own references.

- [CSV imports](imports.md)
- [Reminders](reminders.md#reminder-commands)
- [Export, deletion and restart](lifecycle.md)

## First save

Start new record work with `status`. Before the first save, even a quick log,
explain that the editable Markdown stays in this workspace, that setup excludes
it from Git, and that the configured AI provider processes information shared in
this conversation, including any record details used. Send this explanation
as a message before calling `log` or any other write. For a revoked record,
follow [restart](lifecycle.md#restart-after-deletion) even if `initialized`
is true.

Pass the `record_id` from `status` to `setup`. For a new workspace it is
`"new"`. For an active record, setup keeps its ID. Require `protected: true`
and carry the **returned** ID through every write for this request.
Here is a first save. Substitute actual IDs from the receipts throughout.

| Operation | Request | Example result |
| --- | --- | --- |
| `status` | `{}` | `{"initialized":false,"protected":false,"state":"new","record_id":"new"}` |
| `setup` | `{"record_id":"new"}` | `{"protected":true,"created":["coaching","coaching/weeks","coaching/reflections","coaching/imports"],"record_id":"0123456789abcdef0123456789abcdef"}` |
| `log` | `{"record_id":"0123456789abcdef0123456789abcdef","date":"2026-12-14","type":"walk","minutes":20}` | `{"id":"a-123","path":"weeks/2026-W51.md","version":"v1"}` |

Keep the ID captured when preparing a proposal, preview or scheduled check.
Read-only calls omit it. A missing or malformed ID gives `invalid_input`.
A stale ID gives `conflict`. Stop and revisit the original intent with the
person. Never fetch a new ID to replay an old request. A scheduled check
with a stale ID ends silently. A revoked ID blocks ordinary writes with
`unconfirmed`.

## Completed activities

Use local ISO dates and times. Supply minutes as a nonnegative integer or
`null` if unknown. Optional fields are `start`, `intensity` and `notes`.
Each `log` creates a distinct entry. If a receipt is lost, check the week's
[record](record-format.md) before deciding whether to retry. Use `read` to
identify an entry and get its current version before a correction.

| Operation | Request | Example result |
| --- | --- | --- |
| `read` | `{"path":"weeks/2026-W51.md"}` | `{"entries":[{"kind":"completed","id":"a-123","date":"2026-12-14","type":"walk","minutes":20}],"version":"v1"}` |
| `correct` | `{"record_id":"0123456789abcdef0123456789abcdef","id":"a-123","version":"v1","fields":{"minutes":25}}` | `{"id":"a-123","path":"weeks/2026-W51.md","version":"v2"}` |

Identifiers and versions above are abbreviated. Confirm only successful
writes. See [errors](#errors) for a nonzero exit.

## Onboarding and self-reflections

Read the relevant section (`profile.md`, `preferences.md` or `goals.md`) to
resume. An absent file returns `{"entries":[],"version":"missing"}`. Supply
the current version and only the [fields](record-format.md) the person
provided. A missing topic is unanswered. Use `null` for a skipped text topic
and let the person return to it later. Set `confirmed` to `true` only after
agreement on the specific activity goal. Otherwise a goal update returns
`unconfirmed`.

Use `reflect` for a self-reflection about an activity or week. Save only
the person's own words. Keep your reflective listening in the conversation. Include
the completed activity's `activity_id` when relevant. Each call adds a new
entry. Acknowledge the returned `fields` so the person can check what was
saved. Keep chat history out of these requests.

| Operation | Request | Example result |
| --- | --- | --- |
| `update` | `{"record_id":"0123456789abcdef0123456789abcdef","section":"profile","fields":{"motivation":"Walk with friends","equipment":null},"version":"missing"}` | `{"path":"profile.md","version":"v1","fields":{"motivation":"Walk with friends","equipment":null}}` |
| `update` | `{"record_id":"0123456789abcdef0123456789abcdef","section":"preferences","fields":{"daily_reminders":false},"version":"v1"}` | `{"path":"preferences.md","version":"v2","fields":{"daily_reminders":false}}` |
| `update` | `{"record_id":"0123456789abcdef0123456789abcdef","section":"goals","fields":{"goal":"Hike"},"version":"missing","confirmed":true}` | `{"path":"goals.md","version":"v1","fields":{"goal":"Hike"}}` |
| `reflect` | `{"record_id":"0123456789abcdef0123456789abcdef","date":"2026-12-14","text":"I liked the view.","activity_id":"a-123"}` | `{"id":"f-456","path":"reflections/2026-12-14.md","version":"v1","fields":{"date":"2026-12-14","text":"I liked the view.","activity_id":"a-123"}}` |

## Versions and conflicts

A version shows which facts the person agreed to. Send the ones you read
when you made the proposal. `plan`, `revise` and `decide` take one
`versions` map covering every file the change depends on.

| Change | Contents of `versions` |
| --- | --- |
| Plan a week, or change a commitment within it | The whole map from `week`, which includes the original files of incoming moves. |
| Move to another week | The maps from `week` for both weeks, combined, including any `"missing"` values. |
| Skip or undo a skip | The whole map from `week` for the active week. |
| Any decision with a completed activity, including `unlink` | The active week's map, plus the activity's file and its version from `read`. |

For example, `"versions":{"weeks/2026-W51.md":"v1","weeks/2026-W52.md":"v2"}`
checks a Friday plan and a Monday activity in different files.

If two reads give different versions for the same path, or a save returns
`conflict`, **start the proposal over**. Discard it, read every source again,
show the person what is there now and ask for fresh agreement.

## Weekly plans

Use `week` before proposing a plan or change. Weeks run Monday through Sunday.
The result shows the local `original` plan, agreed `changes`, currently `active`
commitments including incoming moves, and `outgoing` moves. Each activity
includes its original `path` and `id`.

Pass [the versions](#versions-and-conflicts) you read to `plan` or `revise`.
A successful write returns the saved file's `version`.

Create one entry per new occurrence. Use `date: null` for an open day.
A `schedule` can be a local time like `12:30` or text like “after lunch”.
Confirm the exact activities, any fallback and the condition for using it.
Use `revise` for an agreed change to an existing commitment. Set `confirmed`
to `true` only after agreement. A refusal or a correction to the reason
for a proposal ends that proposal.

| Operation | Request | Example result |
| --- | --- | --- |
| `week` | `{"week":"2026-W53"}` | `{"original":[],"changes":[],"active":[],"outgoing":[],"versions":{"weeks/2026-W53.md":"missing"}}` |
| `plan` | `{"record_id":"0123456789abcdef0123456789abcdef","week":"2026-W53","activities":[{"type":"walk","intensity":"moderate","minutes":30,"date":"2027-01-03","schedule":"after lunch","fallback":{"condition":"rain","type":"indoor walk","minutes":10}}],"versions":{"weeks/2026-W53.md":"missing"},"confirmed":true}` | `{"ids":["p-123"],"version":"v1"}` |
| `revise` | `{"record_id":"0123456789abcdef0123456789abcdef","id":"p-123","changes":{"date":"2027-01-04"},"versions":{"weeks/2026-W53.md":"v1","weeks/2027-W01.md":"missing"},"confirmed":true}` | `{"id":"p-123","version":"v2"}` |

## Outcomes and decisions

Log the activity right away. For a clear attempt, include `planned_id` and
optionally `basis` in `log`. The default basis is `attempt`. Use the agreed
fallback condition, such as `rain`, only when the person reports it applied.
If the link is uncertain or the activity differs, log it separately. Use
`decide` with `link` after clarifying an attempt, including an imported one.
Include the optional `basis` here too if the person confirms the fallback condition.

Every `decide` request needs [the versions](#versions-and-conflicts) you read.

A `needs_decision` receipt means the activity was logged separately because
the commitment was skipped or already has a substitute. To undo a skip,
confirm the planned ID and use `unskip`. To remove an attempt or substitution,
confirm both IDs and use `unlink`. Both require `confirmed: true` and preserve
the completed entry. Linking it again is a separate decision.

Check `outcomes` after corrections or manual edits. Its `incompatible` map
and the correction receipt identify attempts that no longer match and
substitutions whose approved details changed or are unavailable. These
give no credit and leave reminders eligible. For a substitution, the
person can also confirm the current details with a fresh `substitute`.

An `unknown` outcome needs follow-up only when it has no entry in `links`.
A linked attempt with unreported minutes is already answered. Partial
attempts, accepted substitutions and skips also end daily reminders.

Save a skip only on an explicit report. Check
`outcomes.declined` before suggesting a substitution. Leave a declined pairing
closed until the person reopens it. Only their explicit agreement to count
that activity for that commitment authorizes `confirmed: true`.

| Operation | Request | Example result |
| --- | --- | --- |
| `log` | `{"record_id":"0123456789abcdef0123456789abcdef","date":"2026-12-14","type":"indoor walk","minutes":10,"planned_id":"p-123","basis":"rain"}` | `{"id":"a-123","path":"weeks/2026-W51.md","version":"v2"}` |
| `decide` | `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-456","activity_id":"a-456","decision":"link","versions":{"weeks/2026-W51.md":"v3"}}` | `{"id":"p-456","version":"v4"}` |
| `decide` | `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-456","activity_id":"a-456","decision":"unlink","confirmed":true,"versions":{"weeks/2026-W51.md":"v4"}}` | `{"id":"p-456","version":"v5"}` |
| `decide` | `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-789","activity_id":"a-789","decision":"decline","versions":{"weeks/2026-W51.md":"v5"}}` | `{"id":"p-789","version":"v6"}` |
| `decide` | `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-789","activity_id":"a-789","decision":"substitute","confirmed":true,"versions":{"weeks/2026-W51.md":"v6"}}` | `{"id":"p-789","version":"v7"}` |
| `decide` | `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-012","decision":"skip","versions":{"weeks/2026-W51.md":"v7"}}` | `{"id":"p-012","version":"v8"}` |
| `decide` | `{"record_id":"0123456789abcdef0123456789abcdef","planned_id":"p-012","decision":"unskip","confirmed":true,"versions":{"weeks/2026-W51.md":"v8"}}` | `{"id":"p-012","version":"v9"}` |
| `outcomes` | `{"week":"2026-W51"}` | `{"by_id":{"p-123":"fulfilled"},"counts":{"fulfilled":1,"partial":0,"skipped":0,"unknown":0},"links":{"p-123":"a-123"},"incompatible":{},"declined":[],"rescheduled":[]}` |

## Check-in and progress

Call `summary` with inclusive local dates and the current local time. For example,
use `{"start":"2026-12-14","end":"2026-12-20","as_of":"2026-12-20T18:00:00-06:00"}`.
If a save succeeded and the summary failed, retry only `summary`.

With one 30-minute walk planned and 20 minutes completed, it returns this.

```json
{
  "start": "2026-12-14", "end": "2026-12-20", "open": true,
  "activities": 1, "active_days": 1, "known_minutes": 20, "missing_durations": 0,
  "active_weeks": 1, "returns": [],
  "weeks": [{
    "week": "2026-W51", "start": "2026-12-14", "end": "2026-12-20", "open": true,
    "activities": 1, "active_days": 1, "known_minutes": 20, "missing_durations": 0,
    "original": [{"id":"p-123","path":"weeks/2026-W51.md","type":"walk","intensity":"moderate","minutes":30,"date":"2026-12-14","schedule":"after lunch"}],
    "changes": [],
    "active": [{"id":"p-123","path":"weeks/2026-W51.md","type":"walk","intensity":"moderate","minutes":30,"date":"2026-12-14","schedule":"after lunch"}],
    "outgoing": [],
    "versions": {"weeks/2026-W51.md": "v2"},
    "by_id": {"p-123": "partial"},
    "counts": {"fulfilled": 0, "partial": 1, "skipped": 0, "unknown": 0},
    "links": {"p-123": "a-123"},
    "incompatible": {}, "declined": [], "rescheduled": []
  }]
}
```

A partial week adds `undated`. An item in `returns` looks like
`{"week":"2026-W51","gap_weeks":2}`. Use the returned `start`, `end` and `open` for the report and each week.
Each entry in `weeks` combines the plan and outcomes above. Counts use the
latest agreed dates. A partial week lists commitments without a day in
`undated` and leaves them out of the counts. The full week counts them.

`activities`, `active_days`, `known_minutes` and `missing_durations` cover
completed activities by actual date, including unplanned activity. For a
four- or twelve-week comparison, request that range. Use `active_weeks`
and `returns` after gaps of `gap_weeks` weeks. Describe an empty week as
“no activity recorded.”

For an accepted weekly review, resume with `read` on the invited week's file,
such as `weeks/2026-W51.md`.
Use that file's version to save confirmed answers as the person gives them.
For example, call `review` with
`{"record_id":"0123456789abcdef0123456789abcdef","week":"2026-W51","answers":{"helped":"Company"},"complete":false,"version":"v4"}`.
The result contains `path` and `version`. Each save merges answers by topic.
Set `complete` to `true` when the weekly conversation ends. A subsequent
plan requires its own agreement and command.

## Errors

A nonzero exit returns an `error`, with `path` and `line` when available.

| Error | Cause | Response |
| --- | --- | --- |
| `conflict` | A file, preview or reservation changed after its version was read, or the `record_id` is stale. | For a changed file or preview, read the current state and check the disputed change with the person before retrying. For a stale ID, stop and revisit the original intent. Never fetch a new ID to replay the request. A scheduled check ends silently. |
| `interrupted` | Deletion stopped partway. The record is revoked. | Report `deleted` and `remaining`, then follow [restart](lifecycle.md#restart-after-deletion). |
| `invalid_csv` | The CSV header lacks a required column, repeats one or has an unsupported one. | Ask the person to repair the header, then preview again. |
| `invalid_input` | The request has a missing, unknown or malformed field, including `record_id`, or a decision that doesn't fit the current record, such as an unknown `planned_id` or a commitment already skipped. | Check the request against this reference and reread the week before correcting it. |
| `invalid_record` | The saved Markdown is malformed or an entry's reference doesn't resolve. | Show the person the `path` and `line` and agree on a repair using the [record format](record-format.md). |
| `not_found` | `correct` or `revise` received an ID that isn't in the record. | Find the current ID with `read` or `week`. |
| `plan_exists` | `plan` was called for a week that already has planned entries. | Use `week` to show the existing plan and `revise` for an agreed change. |
| `unconfirmed` | An operation that needs agreement lacked `confirmed: true`, or the record is revoked. | Ask for agreement to the specific change. For a revoked record, follow [restart](lifecycle.md#restart-after-deletion). |
| `unsafe_workspace` | Git protection failed, a path is unsafe or a file operation failed. | Stop and explain what prevented the operation. Never write the files directly. |
