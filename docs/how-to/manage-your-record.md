# Manage your coaching record

Use this guide to correct, import, export or delete what the coach has
saved. Work in the workspace that holds your `coaching/` directory.
In Claude Code, type `/` instead of `$` before a skill name.

## Correct an activity

1. Open `coaching/weeks/YYYY-Www.md` for the week of the activity.
2. Change the bullet you want to correct. Keep the heading and identifier.
   For `minutes`, use a whole number or `unknown`.
3. Leave a blank line before any free notes.

If an edit conflicts with a change the coach proposed, review the current
entry before agreeing again. See the
[Markdown format](../../marketplace/plugins/physical-activity/references/record-format.md)
for profiles, preferences, goals, self-reflections and weekly plans.

## Import a CSV

1. Complete setup by logging something first, such as
   [a walk](../../README.md#log-a-walk).
2. Put a UTF-8 CSV in `coaching/imports/` with these columns. See the
   [fictional CSV](../../examples/week/dance.csv).

   | Column | Required | Value |
   | --- | --- | --- |
   | `date` | Yes | Local YYYY-MM-DD |
   | `type` | Yes | Activity type, such as `walk` |
   | `duration` | Yes | Whole minutes |
   | `start` | No | Local HH:MM or HH:MM:SS |
   | `intensity` | No | Text |
   | `notes` | No | Text |
   | `source_id` | No | The source's identifier for the activity |

3. Ask `$physical-activity:import` to preview it. Give a source name and
   reuse it for later exports from the same device or service.
4. Review ambiguous matches and changed source rows. Confirming the same
   outing preserves the existing activity and its corrections.

## Export

Ask `$physical-activity:coach` to export your record. The ZIP in
`coaching/exports/` includes the record's original Markdown and derived
weekly JSON summaries. Raw imports, previous exports and the state file stay
out. Protect any copies you keep elsewhere.

## Delete

1. Ask `$physical-activity:coach` to preview deletion.
2. Check the exact paths. The preview includes record Markdown, generated
   ZIPs, and all CSVs or files with an activity CSV header under `imports/`,
   even before import. It also covers `.physical-activity-pending-*.tmp`
   files from interrupted saves and exports.
3. Confirm the list.
4. Remove scheduled checks separately.

The state file, unrelated files and Git exclusion remain. See
[what deletion leaves behind](../privacy.md#what-deletion-leaves-behind).

## Restart after deletion

Confirmed deletion blocks further saves even if it stops partway.

1. Ask `$physical-activity:coach` to show any remaining files.
2. To finish removing them, confirm a new deletion preview.
3. To start over, or to resume with the remaining files, ask the coach to
   restart. Expect a fresh privacy explanation and a request for agreement.
4. Arrange new reminders separately if you want them.

Restarting cannot recover removed files.

## Recover a missing receipt

Ask `$physical-activity:progress` what was saved before asking to log again.
Two separate walks can have identical details, so a repeated request creates
a second entry.

## Fix a blocked save

Setup stops if Git tracks the record, an ignore rule re-includes it, or
`coaching/` contains links or a nested Git repository. To find the cause,
run these from the workspace root.

```sh
git ls-files coaching
find coaching \( -type l -o -type f -links +1 -o -name .git \)
grep -n '^!' .gitignore
```

- If the first command lists files, run `git rm -r --cached coaching` to
  stop tracking them. This keeps your local copies. Earlier commits can
  still contain the record.
- If the second lists links, replace them with ordinary files or directories.
  Move any nested repository out of `coaching/`.
- If the third shows an exception that covers `coaching/`, remove it.

Leave `coaching/.physical-activity-state` intact. Saves stop if it is missing
from an existing record or has been changed.

Then ask the coach to try again.
