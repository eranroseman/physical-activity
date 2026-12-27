# Physical activity coach for Codex and Claude Code

Log a walk, plan a week or talk through a setback. Seven skills share one
editable coaching record in your workspace. You can start with a
[quick log](#log-a-walk) or [try a fictional week](examples/demo.md)
without entering any personal information. The coach helps with activity
and habits. Diagnosis and treatment are outside its scope.

## Install locally

Use a POSIX system with Python 3.10 or newer, Git, and either Codex or Claude
Code with plugin support. The scripts use the standard library, including
`fcntl` for file locking. Native Windows Python lacks `fcntl`.

Start at the root of a clean checkout of this repository. Both hosts remember
its path, so keep the checkout in place. Codex also copies untracked files
from it.

**Codex**

```sh
codex plugin marketplace add "$(pwd -P)/marketplace" --json
codex plugin add physical-activity@activity-local --json
codex plugin list --json
```

Look for `physical-activity@activity-local` with `installed` and `enabled`
both true. Configure Codex with your chosen model provider and allow
workspace writes.

**Claude Code**

```sh
claude plugin marketplace add "$(pwd -P)"
claude plugin install physical-activity@activity-local
claude plugin list
```

Look for `physical-activity@activity-local` with an enabled status. Claude Code
can ask before it runs the plugin's Python script or edits `.gitignore`.

To install in Claude Code without a checkout, use
`eranroseman/physical-activity` in place of `"$(pwd -P)"`.

To check the package for either host without a model call, see
[Verify the installation](CONTRIBUTING.md#verify-the-installation). That check
has been run on Linux with Python 3.12, Git 2.43, Codex CLI 0.175.0 and
Claude Code 2.1.310.

## Open a private workspace

Use a separate private directory for coaching. To create one, run the
following once.

```sh
mkdir -m 700 "$HOME/activity-journal" &&
  cd "$HOME/activity-journal" &&
  git init -q
```

Start a new `codex` or `claude` session there, and reopen the same workspace
in future sessions.

Type `$physical-activity:` in Codex or `/physical-activity:` in Claude Code
to find `coach`, `onboard`, `plan`, `log`, `check-in`, `progress` and `import`.
Use `coach` for an open conversation or choose one of the focused skills.
**Examples in these docs use the Codex form. In Claude Code, type `/` instead
of `$`.**

## Log a walk

The plugin keeps editable Markdown locally in `coaching/`.
**Your configured AI provider processes what the app sends**, including
your messages and any record details used in the conversation.
See [where your data goes](docs/privacy.md).

> $physical-activity:log Just log a 20-minute walk today.

Before the first save, expect a privacy explanation and a setup step that
keeps the record out of Git. If setup fails, [resolve the workspace
issue](docs/how-to/manage-your-record.md#fix-a-blocked-save) before adding
personal data.

The receipt should give the local date, activity and duration. You can
stop there. Reopen the same workspace and ask `$physical-activity:progress`
what you logged today.

## Find what you need

**Use the coach**

- [Work through a fictional week](examples/demo.md), from onboarding to replanning
- [Plan a week and set reminders](docs/how-to/plan-and-set-reminders.md)
- [Edit, import, export or delete your record](docs/how-to/manage-your-record.md)
- [Markdown format](marketplace/plugins/physical-activity/references/record-format.md) of the coaching record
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
