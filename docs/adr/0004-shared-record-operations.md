# Use shared scripts for record operations

Several skills update the same coaching record, which the person can also edit by hand. The agent could edit the Markdown directly, but each skill might then overwrite manual edits, match imported activities or calculate progress differently. Every skill instead uses shared Python standard library scripts for these operations, which requires a consistent structure within the editable Markdown and a POSIX system with Python, because they lock files with `fcntl`.
