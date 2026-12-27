# CSV import commands

Run these like the other [record commands](commands.md).

Read the UTF-8 CSV wherever the host can access it. Leave it in place and
unchanged. Use an absolute path, a path relative to the working folder or
`~/Downloads/dance.csv`. Use `date` (local YYYY-MM-DD),
`type` and `duration` (whole minutes). Optional columns are `intensity`,
`start` (local HH:MM or HH:MM:SS), `notes` and `source_id`. Keep the same
`source` name across exports from one device or service.

Call `preview` with `{"file":"dance.csv","source":"watch"}`.
It returns `version`, to pass on unchanged, and `rows` with these fields.

| Field | Meaning |
| --- | --- |
| `line` | Starting line in the CSV. The header is line 1. |
| `status` | One of the values below. |
| `matches` | IDs of saved activities the row could describe. |
| `overlaps` | Other CSV lines that could describe the same outing, including across midnight. Present only when there are any. |
| `fields`, `week` | The activity and its week. Present on valid rows. |

| Status | Meaning | Decision |
| --- | --- | --- |
| `new` | No likely match. | `"new"` |
| `ambiguous` | Could be a saved activity or another line. Overlapping times can suggest a match even when start times differ. | A matching activity ID, or `"new"` for a separate outing |
| `conflicting` | Details changed under a known source ID. | A matching activity ID, or `"new"` for a separate outing |
| `repeated` | Already imported, or identical to the earlier line in `same_as`. | None |
| `invalid` | Needs repair in the CSV. | None |

Call `apply_import` with the same file and source, the preview's `version` and a
decision for each resolved line. An activity ID attaches the source and
preserves all corrections and links. For example, after confirming a match, use
`{"record_id":"0123456789abcdef0123456789abcdef","file":"dance.csv","source":"watch","version":"v1","decisions":{"2":"a-789"}}`.
For two walks confirmed as distinct, the decisions are `{"2":"new","3":"new"}`.

The result groups activity IDs or lines by week.

| Field | Contents |
| --- | --- |
| `saved` | IDs of activities added or matched. |
| `repeated` | IDs already imported. |
| `unresolved` | Undecided or invalid lines, which stay in the CSV. The week is `unknown` for a bad date. |

The import saves in one transaction. If the file or any affected week
changes after preview, nothing saves. Follow [conflict handling](commands.md#versions-and-conflicts)
and preview again. To undo a mistaken match, [remove the import source](commands.md#remove-one-entry).
