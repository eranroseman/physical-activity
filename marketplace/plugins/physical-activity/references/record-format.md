# Editing a weekly record

A completed activity goes in the UTF-8 Markdown file for its local ISO week.
For example, this walk belongs in `coaching/weeks/2026-W51.md`.

```markdown
### Completed [a-c8b82a94-b48c-493b-be94-e777da964c6e]
- date: 2026-12-14
- type: walk
- minutes: 20
- start: 12:30
- intensity: easy
- notes: "Walked to the café.\nReturned through the park."

### My notes
I want to try the riverside path next time.
```

Keep the identifier when correcting an activity. The script gives a second
walk its own identifier even if both walks have the same details. The date,
type and minutes are required. Use `unknown` for an unreported duration.
Start time, intensity and notes are optional. Times are local.

The script reads named bullets immediately below the entry heading. A blank
line or a new heading ends the field list. Write free notes there in any
Markdown you like. A field uses one physical line. For a multiline value,
use a double-quoted JSON string with `\n` for each line break.

If a correction reports a conflict, read the current file and check the
affected line with the person before retrying with its new version.
