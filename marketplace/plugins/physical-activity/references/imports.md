# Activity import commands

Follow [Run a command](commands.md#run-a-command).

## Preview a CSV

Read the UTF-8 CSV wherever the host can access it. Leave it in place and
unchanged. Use an absolute path, a path relative to the working folder or
`~/Downloads/dance.csv`. Use `date` (local YYYY-MM-DD),
`type` and `duration` (whole minutes). Optional columns are `intensity`,
`start` (local HH:MM or HH:MM:SS), `notes` and `source_id`. Keep the same
`source` name across exports from one device or service.

Call `preview` with `{"file":"dance.csv","source":"watch"}`.

## Preview results

The preview returns `version`, to pass on unchanged, and `rows` with these fields.

| Field | Meaning |
| --- | --- |
| `line` | Starting line in the CSV, where the header is line 1, or the one-based position in an `activities` batch. |
| `status` | One of the values below. |
| `matches` | IDs of saved activities the row could describe. |
| `overlaps` | Other input rows that could describe the same outing, including across midnight. Present only when there are any. |
| `fields`, `week` | The activity and its week. Present on valid rows. |

| Status | Meaning | Decision |
| --- | --- | --- |
| `new` | No likely match. | `"new"` |
| `ambiguous` | Could be a saved activity or another line. Overlapping times can suggest a match even when start times differ. | A matching activity ID, or `"new"` for a separate outing |
| `conflicting` | Details changed under a known source ID. | A matching activity ID, or `"new"` for a separate outing |
| `repeated` | Already imported, or identical to the earlier line in `same_as`. | None |
| `invalid` | Missing or invalid activity details. | None |

The match suggestions treat `dance` and `dancing` as the same activity type.
The saved activity keeps its label when confirming a match.

## Apply approved rows

Call `apply_import` with the same `file` or
[`activities` batch](#connected-activity-rows), the same `source`, the
preview's `version` and a decision for each resolved line. An activity ID
attaches the source and preserves all corrections and links. For example,
after confirming a match, use
`{"record_id":"0123456789abcdef0123456789abcdef","file":"dance.csv","source":"watch","version":"v1","decisions":{"2":"a-789"}}`.
For two walks confirmed as distinct, the decisions are `{"2":"new","3":"new"}`.

The result groups activity IDs or lines by week.

| Field | Contents |
| --- | --- |
| `saved` | IDs of activities added or matched. |
| `repeated` | IDs already imported. |
| `unresolved` | Undecided or invalid rows. The week is `unknown` for a bad date. |

## Recover from a conflict or wrong match

Each `apply_import` call saves its selected rows in one transaction. If the
input or any affected week changes after preview, that call saves nothing.
Follow [conflict handling](commands.md#versions-and-conflicts) and preview again. To undo a mistaken match, [remove the import source](commands.md#remove-one-entry).

## Read from a connected tool

Find a read-only activity listing tool available in the host. If none fits,
offer a CSV or conversational logging. Before the first fetch, name the tool
and its service, agree on activity types and dates, and explain that the
service handles the query and the AI provider sees the returned details. If
another service is involved, name it when known. Wait for the person's agreement.

Fetch completed activities for the agreed import. Request activity type, local
date and time, duration and stable activity ID when the tool supports field
selection. If the tool would return broader history, routes or health
measurements, offer a CSV containing the import fields. On a tool error, say
what could be read and offer a retry or a CSV. Normalize the results as
[connected activity rows](#connected-activity-rows) and pass them to the
import preview. Save only rows the person confirms there.

## Connected activity rows

For a connected health tool, pass `activities` in place of `file` to `preview`
and `apply_import`. Use this shape, with one object per completed activity.

```json
{
  "source": "tracker:watch",
  "activities": [
    {"date": "2026-12-14", "type": "walk", "minutes": 20, "start": "09:30", "source_id": "workout-123"}
  ]
}
```

Use the person's local date and known start time. Convert timestamps using the
agreed local time zone. Ask about ambiguous dates or durations. Use the activity's
type in the person's terms, such as `walk`, and express `minutes` as a whole
number. Omit `start` or `source_id` when unavailable. `source_id` is the stable
activity ID from the tool. Use `source` to name its provider and activity ID
namespace, with a device or account alias when needed. Reuse a source name
for a CSV only if the rows refer to the same source and ID namespace. Imported
activities with different source names still match by activity details.

Retain the ordered batch and pass it to `apply_import` unchanged with the
source, preview's `version`, `record_id` and selected `decisions`. The first
activity is `"1"`. For example, approve only the first row with a decision of
`"new"` for key `"1"`. Use a fresh preview if the result changes or the person
corrects a detail. Include only the fields shown here. The record stores approved
activity details and import provenance.
