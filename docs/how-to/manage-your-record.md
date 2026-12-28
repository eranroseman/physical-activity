# Manage your coaching record

Ask the coach from any local folder after [one-time setup](install-the-plugin.md#allow-access-once).
In Claude Code, type `/` instead of `$` before a skill name.

## See what the coach saved

> $physical-activity:coach What have you saved about me?

Start with the overview, then ask for details such as last week's walks,
your saved goals, declined substitutions, import matches or reminder settings.

## Correct an entry

> $physical-activity:log Yesterday's walk was 25 minutes. Please correct
> the 20-minute entry.

You can also correct a self-reflection or review answer, change or clear
a preference, or ask to move a planned activity. Moving a walk keeps
the original agreement and the change in your history.

## Remove one entry

> $physical-activity:coach I logged the same walk twice. Show me both
> entries and remove the second one.

Check what else will change before confirming. For example, removing a
completed walk leaves its planned outcome unknown and keeps your
self-reflection without the link. For a mistaken import match you can
remove just the source and preview the CSV again.

## Import a CSV

1. Choose a UTF-8 CSV the host can read, such as `~/Downloads/walks.csv`.
   The coach leaves it in place. See the [fictional CSV](../../examples/week/dance.csv).
2. Check its columns.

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
5. Review the result. If the file or relevant activities changed during
   review, ask for a fresh preview. The coach saves the resolved rows
   together and reports any rows still unresolved.

## Import from a connected health tool

> $physical-activity:import Show me the walks my connected tracker recorded
> last week. Let me choose which ones to save.

Use a tool that is already available in your session and can list completed
activities for a date range. Both hosts can use tools through MCP. The tool
needs to return activity type, local date or a timestamp, and duration.
A stable activity ID helps the coach recognize a workout next time. See
[Codex MCP](https://developers.openai.com/learn/docs-mcp) and
[Claude Code MCP](https://code.claude.com/docs/en/mcp) for host setup. If
your tool can't supply those activity details, use a CSV or log in chat.

Check which service handles the lookup and what your AI provider receives
before allowing the coach to read. Then review the results and select which
activities to save. If a watch, phone or earlier chat may describe the same
outing, confirm the match to keep the existing entry and its details. The
coach stores the approved activity type, date, duration, available start time
and import provenance. [See where the data goes](../privacy.md).

## Delete the whole record

1. Ask `$physical-activity:coach` to preview deletion.
2. Review the counts. This includes all plans, activities, answers,
   links, import sources and reminder status. If the database is unreadable,
   the coach can only offer to delete the whole file without counts.
3. Confirm only if you want to delete everything in that preview. If
   something changed, review a new preview before confirming again.
4. Check for a remaining file and remove scheduled checks separately.
   See [what deletion leaves behind](../privacy.md#what-deletion-leaves-behind).

To start again, ask for a new record. Expect another privacy explanation
and a request for explicit agreement. Arrange any reminders again.

## Recover a missing receipt

Ask `$physical-activity:progress` what was saved before asking to log again.
Two separate walks can have identical details, so a repeated request creates
a second entry.

## Fix a blocked save

If another save is in progress, wait a moment and retry. For an access
problem, check that your host can use the [record folder](install-the-plugin.md#allow-access-once).
Use `PHYSICAL_ACTIVITY_HOME` if set, otherwise `~/.physical-activity`.
If the coach reports a newer record format, update the plugin. If it
reports damage, consider restoring a backup before agreeing to deletion.
