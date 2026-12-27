# Use shared scripts for record operations

Several skills update the same coaching record, which the person can also edit by hand. The agent could edit the Markdown directly, but each skill might then overwrite manual edits or differ in how it matches imported activities and calculates progress. Every skill instead uses shared Python standard library scripts for these operations. The scripts require a consistent structure within the editable Markdown and, because they lock files with `fcntl`, a POSIX system with Python.
