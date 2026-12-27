# CSV import commands

Run these like the other [record commands](commands.md).

Put the UTF-8 CSV under `coaching/imports/`. Use `date` (local YYYY-MM-DD),
`type` and `duration` (whole minutes). Optional columns are `intensity`,
`start` (local HH:MM or HH:MM:SS), `notes` and `source_id`. Keep the same
`source` name across exports from one device or service.

Call `preview` with `{"file":"imports/dance.csv","source":"watch"}`.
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

Call `apply_import` with the same file and source, the preview's `review` and a
decision for each resolved line. An activity ID attaches the source and
preserves all corrections and links. For example, after confirming a match, use
`{"record_id":"0123456789abcdef0123456789abcdef","file":"imports/dance.csv","source":"watch","review":{"digest":"d1","versions":{"weeks/2026-W51.md":"v3"},"lines":{"2":{"path":"weeks/2026-W51.md","matches":{"a-789":"weeks/2026-W51.md"}}}},"decisions":{"2":"a-789"}}`.
For two walks confirmed as distinct, the decisions are `{"2":"new","3":"new"}`.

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
