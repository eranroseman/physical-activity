# Physical activity coach for Codex and Claude Code

Log a walk, plan a week or talk through a setback. Seven skills share one
private record on your computer. You can start with a
[quick log](#log-a-walk) or [try a fictional week](examples/demo.md)
without entering any personal information. The coach helps with activity
and habits, not diagnosis or treatment.

## Install locally

You need Python 3.10 or later with SQLite, Git and either Codex or Claude
Code with plugin support. Start at the root of a clean checkout. Keep it
in place because the hosts remember its path. Codex also copies untracked
files from the marketplace.

### Codex

On macOS or Linux, run

```sh
codex plugin marketplace add "$(pwd -P)/marketplace" --json
codex plugin add physical-activity@activity-local --json
codex plugin list --json
```

On Windows, use PowerShell

```powershell
codex plugin marketplace add (Resolve-Path marketplace).Path --json
codex plugin add physical-activity@activity-local --json
codex plugin list --json
```

Look for `physical-activity@activity-local` with `installed` and `enabled`
both true.

### Claude Code

On macOS or Linux, run

```sh
claude plugin marketplace add "$(pwd -P)"
claude plugin install physical-activity@activity-local
claude plugin list --json
```

On Windows, use PowerShell

```powershell
claude plugin marketplace add (Get-Location).Path
claude plugin install physical-activity@activity-local
claude plugin list --json
```

Look for `physical-activity@activity-local` with `enabled` true. Keep the
absolute `readFromFolder` path when shown, or use `installPath` if the plugin
is loaded from the cache. A local checkout is loaded from its
`marketplace/plugins/physical-activity` folder even when `installPath` lists
a versioned copy. To install from GitHub without a checkout, use
`eranroseman/physical-activity` as the marketplace argument.

## Allow access once

Both hosts use `~/.physical-activity/record.db` from any local folder.
Before using personal data, [check where it goes](docs/privacy.md).
If you set `PHYSICAL_ACTIVITY_HOME`, as in the [fictional demo](examples/demo.md),
the coach uses that folder instead.

### Codex folder access

Create the folder **before** adding it to Codex. Listing a missing folder
doesn't let Codex create it. On macOS or Linux, run

```sh
record="${PHYSICAL_ACTIVITY_HOME:-$HOME/.physical-activity}"
mkdir -p -m 700 "$record" && (cd "$record" && pwd -P)
```

On Windows, use PowerShell

```powershell
$record = if ($env:PHYSICAL_ACTIVITY_HOME) { $env:PHYSICAL_ACTIVITY_HOME } else { "$HOME\.physical-activity" }
(New-Item -ItemType Directory -Force -Path $record).FullName
```

In [Codex configuration](https://learn.chatgpt.com/docs/config-file/config-reference)
(`~/.codex/config.toml`), use workspace-write mode and put the printed
absolute path in `writable_roots`. Replace the example below. Single quotes
also work for Windows paths like `'C:\Users\Sam\.physical-activity'`.
Keep existing roots and add the path to the same list. This grants
Codex write access to that folder across projects.

```toml
[sandbox_workspace_write]
writable_roots = ['/home/sam/.physical-activity']
```

### Claude Code plugin access

Claude Code can create the record folder. Merge these
[permission rules](https://code.claude.com/docs/en/permissions#permission-rule-syntax)
into `~/.claude/settings.json`, keeping your existing rules. Use the plugin
folder from the installation step in both rules.

```json
{
  "permissions": {
    "allow": [
      "Read(//home/sam/physical-activity/marketplace/plugins/physical-activity/references/*.md)",
      "Bash(python3 -B \"/home/sam/physical-activity/marketplace/plugins/physical-activity/scripts/cli.py\" *)"
    ]
  }
}
```

The `Read` rule uses `//` for an absolute path. The Bash rule uses the
regular absolute path in escaped quotes and ends with ` *` for arguments.
On Windows, write `C:\Users\Sam\...` as `//c/Users/Sam/...` in the `Read`
rule. For Bash, use forward slashes and `py -3 -B` if `python3` is missing.
The rules keep working when you update the plugin in the same folder. If
Claude loads a new folder, update both paths.

## Choose a skill

Start a new `codex` or `claude` session in any local folder.
Type `$physical-activity:` in Codex or `/physical-activity:` in Claude Code
to find `coach`, `onboard`, `plan`, `log`, `check-in`, `progress` and `import`.
Use `coach` for an open conversation or choose one of the focused skills.
**Examples in these docs use the Codex form. In Claude Code, type `/` instead
of `$`.**

## Log a walk

**Your configured AI provider processes what the app sends**, including
your messages and any record details used in the conversation.
See [where your data goes](docs/privacy.md).

> $physical-activity:log Just log a 20-minute walk today.

Before the first save, expect a short privacy explanation. If saving
fails, [check folder access](docs/how-to/manage-your-record.md#fix-a-blocked-save).

Look for the local date, activity and duration in the receipt. To check
what was saved, open another folder and ask `$physical-activity:progress`
what you logged today.

## Host checks

Tested means the offline tests and a live walk with the installed plugin
passed on that system. You can also
[verify the installation without a model call](CONTRIBUTING.md#verify-the-installation).

| Host | Linux | macOS | Windows |
| --- | --- | --- | --- |
| Codex | Tested | Untested | Untested |
| Claude Code | Tested | Untested | Untested |

On Linux, Codex CLI 0.175.0 saved one fictional 20-minute walk and read it
from another folder without a permission failure. Claude Code 2.1.310 saved
fictional walks from separate folders in Manual mode before and after a
temporary plugin upgrade, using the same permission rules. [Live permission check](https://github.com/eranroseman/physical-activity/issues/7)

Claude Code also selected the expected skill for eight plain requests and
completed the installed `coach` handoff to `log` and `plan`. [Skill discovery](https://github.com/eranroseman/physical-activity/issues/5) · [Coach handoff](https://github.com/eranroseman/physical-activity/issues/8)

## Find what you need

**Use the coach**

- [Work through a fictional week](examples/demo.md), from onboarding to replanning
- [Plan a week and set reminders](docs/how-to/plan-and-set-reminders.md)
- [See, correct, remove, import or delete your data](docs/how-to/manage-your-record.md)
- [How progress is counted](docs/progress.md)
- [Glossary](GLOSSARY.md) of coaching terms

**Understand the design**

- [Where your data goes](docs/privacy.md)
- [Coaching approach](docs/coaching.md)
- [Plugin design](docs/plugin.md)
- [Research behind the plugin](docs/research/bloom-and-gptcoach.md)

**Work on the plugin**

- [Test a change](CONTRIBUTING.md)
- [Evaluate coaching conversations](docs/evals.md)
