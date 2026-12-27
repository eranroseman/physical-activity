# Export, delete or restart the record

Run these like the other [record commands](commands.md).

## Export and deletion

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
