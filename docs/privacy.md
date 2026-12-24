# Where your data goes

Your coaching record stays on your computer, but coaching conversations
don't. Codex or Claude Code sends your messages, and any record details used
in the conversation, to the AI provider you configured. The app can also keep
its own conversation history or memory outside your workspace. The plugin itself adds no
telemetry, chat archive, external storage or fitness-service connection.

## What Git exclusion protects

The record is plain Markdown so that you can
[review and correct what the coach remembers](adr/0002-local-coaching-record.md).
Plain files are also easy to commit by accident. Before the first save,
setup adds `/coaching/` to the workspace's `.gitignore` and checks that the
exclusion works. The coach refuses to save if the record is already tracked
or if there is a symlink under `coaching/`, since either could put personal
data somewhere you didn't expect.

Exclusion only affects Git. The files remain readable on your computer, and
backups or folder syncing can still copy them.

## What deletion leaves behind

The coach can delete only the local files it manages. It cannot reach
external copies, backups, Git history, conversations, provider records or
scheduled tasks. Exported ZIPs you moved elsewhere are yours to protect
and remove.

A small file, `coaching/.physical-activity-state`, stays behind. It holds a
random ID and whether the record is active, with no personal details. It stops
old requests from writing after you delete the record.

To act on any of this, see
[Manage your coaching record](how-to/manage-your-record.md).
