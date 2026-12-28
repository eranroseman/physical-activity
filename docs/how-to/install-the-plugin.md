# Install the physical activity plugin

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
Before using personal data, [check where it goes](../privacy.md).
If you set `PHYSICAL_ACTIVITY_HOME`, as in the [fictional demo](../../examples/demo.md),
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

Try a [fictional week](../../examples/demo.md) or learn how to [manage your coaching record](manage-your-record.md).
