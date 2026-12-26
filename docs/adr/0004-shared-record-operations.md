# Use shared scripts for record operations

The same walk can come up in a conversation, a CSV import and a weekly check-in. The agent could edit the Markdown record directly, but each skill might then match duplicates, preserve manual edits or calculate progress differently. Every skill instead uses shared Python standard library scripts for these operations, which requires Python and a consistent structure within the editable Markdown.
