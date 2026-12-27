# Delete the record

Follow [Run a command](commands.md#run-a-command). Check `status` and keep the active
`record_id`. If nothing is set up, say so and stop.

Call `deletion_preview` with `{}`. Show the counts of completed activities,
weeks planned, self-reflections, reviews and onboarding answers. Explain
that deletion covers the entire local record, including links, import
sources and reminder status. Original CSVs, external copies, backups, Git
history, conversations, provider records and scheduled tasks stay in place.

Ask for explicit confirmation of that scope. Only then call `delete_record`
with the captured ID and the preview's exact version. For example, use
`{"record_id":"0123456789abcdef0123456789abcdef","version":"v1","confirmed":true}`.

If the record is damaged, follow [errors](commands.md#errors) first.
When the preview reports `unreadable: true`, explain that the whole
unreadable database will be deleted. Ask for explicit confirmation and
use the preview's version even if no ID could be read, for example
`{"version":"v1","confirmed":true}`.

On conflict, revisit the request before a fresh preview and confirmation.
With `deleted: true`, the active record is gone. Give the person any
`remaining` file path. If `erasure_incomplete: true`, explain that the
operating system prevented removing or clearing the file and old text
may still be readable there. The empty `record.lock` coordinates writes.
It stores no coaching facts and doesn't indicate an active record.

## Start again

For a new request follow [First save](commands.md#first-save) again.
Use the new ID only for newly agreed work. Confirm new scheduled checks
separately.
