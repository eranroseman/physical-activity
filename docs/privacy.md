# Where your data goes

Codex and Claude Code share [one SQLite database](adr/0006-private-sqlite-record.md)
on your computer, normally `~/.physical-activity/record.db`. If you set
`PHYSICAL_ACTIVITY_HOME`, the coach uses that folder instead. Changing
folders in the app or uninstalling the plugin leaves the record in place.

**The record is unencrypted.** Setup restricts the folder to your account
where supported. Anyone who can read that folder can read the record.
Keep it out of synced folders. Syncing can copy your data elsewhere or
damage the database by replacing files during a save. Setup adds a
`.gitignore` if the folder lacks one. It leaves existing rules unchanged.
Git exclusions don't prevent backups or syncing.

Your configured AI provider processes the messages and record details the
app sends during a conversation. The app can keep its own history or
memory. The plugin adds no telemetry, chat archive, external storage or
fitness-service connection.

## When you use a connected health tool

You can ask the coach to read completed activities from a tool you already
connected to your host. The tool and its service process the lookup, and
the AI provider processes the returned details. A third-party tool can send
data to another company. Check the tool and its data handling before you
give permission for a lookup.

The coach requests the agreed activities and dates. It saves only activity
dates, types, durations, available start times and import provenance for the
rows you approve. Use [a CSV](how-to/manage-your-record.md#import-a-csv) to
choose the columns yourself when a connected tool returns broader data.

## What deletion leaves behind

The coach clears the record and tries to remove the database. The folder,
its `.gitignore` and an empty `record.lock` can remain. The lock lets one
process at a time save, start or delete a record. It holds no coaching data.

If a file remains, the coach gives you its path. In the rare case that
the system also prevented clearing old text (`erasure_incomplete`), some
text may still be readable there even though the record is no longer active.

Original CSVs, connected-service data, backups, synced copies, Git history,
conversations, provider records and scheduled tasks are outside the coaching
record. Remove scheduled checks separately in the app.

See [Manage your coaching record](how-to/manage-your-record.md).
