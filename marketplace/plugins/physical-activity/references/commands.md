# Coaching record commands

Run `python3 -B "<installed-plugin>/scripts/cli.py" <operation>` from
the person's workspace root. Resolve the script relative to the installed
skill directory via `../../scripts/cli.py`. Pass one JSON object on
stdin and read one JSON object from stdout. Record paths are relative to
`coaching/`. Use the exact identifiers and versions returned by the command.

## First save

Start new record work with `status`. Before the first save, even a quick log,
explain that the editable Markdown stays in this workspace, setup excludes
it from Git and the configured AI provider processes information shared in
this conversation. For a revoked record, follow [restart](#restart-after-deletion)
even if `initialized` is true.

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
and let the person return to it later. Only set `confirmed` to `true` after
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

## Weekly plans

Use `week` before proposing a plan or change. Weeks run Monday through Sunday.
The result shows the local `original` plan, agreed `changes`, currently `active`
commitments including incoming moves, and `outgoing` moves. Each activity
includes its original `path` and `id`.

Pass the complete `versions` map from `week` to `plan` or `revise`, even
when only one file contributes. The map includes the original files of
incoming moves. Before proposing a move across weeks, call `week` for
both the current and destination weeks. Pass the union of both maps
to `revise`, including any `"missing"` values. If a shared path has
different versions, discard the proposal and reread both weeks before
asking for agreement. A successful write returns the saved file's `version`.

Create one entry per new occurrence. Use `date: null` for an open day.
A `schedule` can be a local time like `12:30` or text like “after lunch”.
Confirm the exact activities, any fallback and the condition for using it.
Use `revise` for an agreed change to an existing commitment. Set `confirmed`
to `true` only after agreement. A refusal or a correction to the reason
for a proposal ends that proposal. If the file changes, reread the week
and confirm the change again.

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

For every `decide` request, send the active week's `versions` map. For
decisions involving a completed activity, including `unlink`, add the
original file path and version from `read` to the same map. For example,
`"versions":{"weeks/2026-W51.md":"v1","weeks/2026-W52.md":"v2"}` checks a
Friday plan and a Monday activity in different files. If the two reads
disagree on a shared path or the save reports a conflict, discard the
proposal, reread the entries and recheck the decision with the person.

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

An `unknown` outcome needs follow-up only without an entry in `links`.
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

## CSV imports

Put the UTF-8 CSV under `coaching/imports/`. Use `date` (local YYYY-MM-DD),
`type` and `duration` (whole minutes). Optional columns are `intensity`,
`start` (local HH:MM or HH:MM:SS), `notes` and `source_id`. Keep the same
`source` name across exports from one device or service.

Follow [the import skill](../skills/import/SKILL.md) for reviewing rows with
the person. Call `preview` with `{"file":"imports/dance.csv","source":"watch"}`.
It returns `review`, to pass on unchanged, and `rows` with these fields.

| Field | Meaning |
| --- | --- |
| `line` | Starting line in the CSV. The header is line 1. |
| `status` | One of the values below. |
| `matches` | IDs of saved activities the row could describe. |
| `overlaps` | Other CSV lines that could describe the same outing, including across midnight. Present only when there are any. |
| `fields`, `path`, `provenance` | The activity, its weekly file and its source. Present on valid rows. |

| Status | Meaning | Decision |
| --- | --- | --- |
| `new` | No likely match. | `"new"` |
| `ambiguous` | Could be a saved activity or another line. Overlapping times can suggest a match even when start times differ. | A matching activity ID, or `"new"` for a separate outing |
| `conflicting` | Details changed under a known source ID. | A matching activity ID, or `"new"` for a separate outing |
| `repeated` | Already imported, or identical to the earlier line in `same_as`. | None |
| `invalid` | Needs repair in the CSV. | None |

Call `apply_import` with the same file and source, preview's `review` and a
decision for each resolved line. An activity ID attaches the source and
preserves all corrections and links. For example, after confirming a match, use
`{"record_id":"0123456789abcdef0123456789abcdef","file":"imports/dance.csv","source":"watch","review":{"digest":"d1","versions":{"weeks/2026-W51.md":"v3"},"lines":{"2":{"path":"weeks/2026-W51.md","matches":{"a-789":"weeks/2026-W51.md"}}}},"decisions":{"2":"a-789"}}`.
For two confirmed distinct walks, the decisions are `{"2":"new","3":"new"}`.

The result groups activity IDs or lines by week.

| Field | Contents |
| --- | --- |
| `saved` | IDs of activities added or matched. |
| `repeated` | IDs already imported. |
| `unresolved` | Undecided or invalid lines, which stay in the CSV. The week is `unknown` for a bad date. |
| `failed` | The error for each week that did not save. For a conflict, `path` names the changed file. |

Any edit to a line's weekly file or a file with one of its matches, even to
notes, makes that decision stale. Preview again after a conflict or partial
save within the same record. Previously saved rows replay automatically.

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

## Reminders and weekly answers

Use local timestamps with UTC offsets. Use `due` for a read-only preview.
Call `reserve` immediately before delivery. Both check today's activities,
postponed reminders and the latest weekly check-in. A queued activity
check includes the original `planned_id` and `scheduled_for`. Use the ID
captured at scheduling for both `reserve` and `acknowledge`. The weekly
check remains eligible independently.

Offer the reserved `invitations` together in one message. Stop if none
are due. A reservation keeps other checks from sending the same invitation
for ten minutes. Reserve again if that time elapses before delivery.
Acknowledge only the IDs actually delivered. To postpone some of them,
pass their IDs and the agreed future `until`. Use the version from `reserve`,
then the new version from each `acknowledge` in that exchange. Recheck
eligibility after a conflict.

| Operation | Request | Example result |
| --- | --- | --- |
| `due` | `{"now":"2026-12-21T18:00:00-06:00","planned_id":"p-123","scheduled_for":"2026-12-21T18:00:00-06:00"}` | `{"invitations":[{"kind":"review","id":"i1","week":"2026-W51"},{"kind":"daily","id":"i2","planned_id":"p-123"}],"version":"v0"}` |
| `reserve` | `{"record_id":"0123456789abcdef0123456789abcdef","now":"2026-12-21T18:00:00-06:00","planned_id":"p-123","scheduled_for":"2026-12-21T18:00:00-06:00"}` | `{"invitations":[{"kind":"review","id":"i1","week":"2026-W51"},{"kind":"daily","id":"i2","planned_id":"p-123"}],"version":"v1"}` |
| `acknowledge` | `{"record_id":"0123456789abcdef0123456789abcdef","ids":["i1","i2"],"version":"v1"}` | `{"version":"v2"}` |
| `acknowledge` | `{"record_id":"0123456789abcdef0123456789abcdef","ids":["i1"],"version":"v2","until":"2026-12-22T09:00:00-06:00"}` | `{"version":"v3"}` |

For an accepted weekly review, resume with `read` on the invited week's file,
such as `weeks/2026-W51.md`.
Use that file's version to save confirmed answers as the person gives them.
For example, call `review` with
`{"record_id":"0123456789abcdef0123456789abcdef","week":"2026-W51","answers":{"helped":"Company"},"complete":false,"version":"v4"}`.
The result contains `path` and `version`. Each save merges answers by topic.
Set `complete` to `true` when the weekly conversation ends. A subsequent
plan requires its own agreement and command.

## Local export and deletion

Call `export` with `{"record_id":"0123456789abcdef0123456789abcdef"}` and
give the person the returned `path` under `coaching/`. The ZIP contains the
Markdown files in their original locations
and `derived/YYYY-Www.json` summaries, including incoming moves. The returned
`files` lists its contents. Raw CSVs, the lifecycle file and earlier exports stay out of the ZIP.

Call `deletion_preview` with `{}` and show the exact `paths` under `coaching/`.
These include profile, goal and preference files, weekly files, dated
self-reflections and ZIPs created by `export` under `exports/`. Under `imports/`,
the preview includes all `.csv` files and any file with a valid activity
CSV header, even without an extension or before import. Interrupted saves
and exports can leave `.physical-activity-pending-*.tmp` files. The preview
includes them in the record root, `weeks/`, `reflections/` and `exports/`.
Explain that the command leaves unrelated files and Git exclusion
in place. It cannot remove copies elsewhere, backups, Git history,
conversations, provider records or scheduled tasks.

Only the person can authorize deleting those files. After explicit confirmation
of the displayed list, call `delete_record` with the ID captured before the
preview, its exact version and confirmation. For example, use
`{"record_id":"0123456789abcdef0123456789abcdef","version":"v1","confirmed":true}`.
Report `deleted` and `remaining`. A confirmed deletion changes the ID and
revokes writes before removing any files. The nonpersonal lifecycle file
stays in place. On `conflict`, revisit the request before a fresh preview
and confirmation.

## Restart after deletion

Read `status` and `deletion_preview` while `state` is `revoked`. Speak with
the person before either kind of restart.

- **Empty record.** Explain privacy again and ask whether they want to start
  a new record.
- **Interrupted deletion.** Review the remaining paths together. If they
  still want deletion, get fresh confirmation of the new preview and use
  its version with the current revoked ID for `delete_record`. If they want
  to resume instead, explain privacy again and ask for explicit agreement
  to keep the remaining files. Removed files cannot be restored by setup.

Only after fresh agreement, call `setup` with the current revoked ID, for
example `{"record_id":"fedcba9876543210fedcba9876543210","restart":true}`.
Use its new active ID only for newly agreed work. Confirm any new scheduled
checks separately.

## Errors

A nonzero exit returns an `error`, with `path` and `line` when available.

| Error | Cause | Response |
| --- | --- | --- |
| `conflict` | A file, preview or reservation changed after its version was read, or the `record_id` is stale. | For a changed file or preview, read the current state and check the disputed change with the person before retrying. For a stale ID, stop and revisit the original intent. Never fetch a new ID to replay the request. A scheduled check ends silently. |
| `interrupted` | Deletion stopped partway. The record is revoked. | Report `deleted` and `remaining`, then follow [restart](#restart-after-deletion). |
| `invalid_csv` | The CSV header lacks a required column, repeats one or has an unsupported one. | Ask the person to repair the header, then preview again. |
| `invalid_input` | The request has a missing, unknown or malformed field, including `record_id`, or a decision that doesn't fit the current record, such as an unknown `planned_id` or a commitment already skipped. | Check the request against this reference and reread the week before correcting it. |
| `invalid_record` | The saved Markdown is malformed or an entry's reference doesn't resolve. | Show the person the `path` and `line` and agree on a repair using the [record format](record-format.md). |
| `not_found` | `correct` or `revise` received an ID that isn't in the record. | Find the current ID with `read` or `week`. |
| `plan_exists` | `plan` was called for a week that already has planned entries. | Use `week` to show the existing plan and `revise` for an agreed change. |
| `unconfirmed` | An operation that needs agreement lacked `confirmed: true`, or the record is revoked. | Ask for agreement to the specific change. For a revoked record, follow [restart](#restart-after-deletion). |
| `unsafe_workspace` | Git protection failed, a path is unsafe or a file operation failed. | Stop and explain what prevented the operation. Never write the files directly. |
