# Physical activity coach for Codex

Log a walk, plan a week or talk through a setback. Seven skills share one
editable coaching record in your workspace. You can start with a
[quick log](#log-a-walk) or [try a fictional week](examples/demo.md)
without entering any personal information. The coach helps with activity
and habits. Diagnosis and treatment are outside its scope.

## Install locally

Use a POSIX system with Python 3.10 or newer, Git and a Codex CLI that
supports `codex plugin`. The scripts use the standard library, including
`fcntl` for file locking. Native Windows Python lacks `fcntl`. The installation
check used Linux, Python 3.12, Git 2.43 and Codex CLI 0.175.0. For conversations,
configure Codex with your chosen model provider and allow workspace writes.

Start at the root of a clean checkout of this repository. Codex remembers
the marketplace path and copies files from it, including untracked files.
Keep the checkout in place and use a separate private directory for coaching.
The commands below register the local marketplace in your current Codex
home and install the plugin from its absolute path.

```sh
marketplace="$(pwd -P)/marketplace"
cd "$HOME"
codex plugin marketplace add "$marketplace" --json
codex plugin add physical-activity@activity-local --json
codex plugin list --json
```

Look for `physical-activity@activity-local` with `installed` and `enabled`
both true. Start a new Codex session in your private workspace. To create
one from scratch, run the following once.

```sh
mkdir -m 700 "$HOME/activity-journal" &&
  cd "$HOME/activity-journal" &&
  git init -q &&
  codex
```

Type `$physical-activity:` to find `coach`, `onboard`, `plan`, `log`,
`check-in`, `progress` and `import`. Reopen the same workspace in future
sessions. Use `$physical-activity:coach` for an open conversation or choose
one of the focused skills.

To check the package without a model call, see
[Verify the installation](CONTRIBUTING.md#verify-the-installation).

## Log a walk

The plugin keeps editable Markdown locally in `coaching/`.
**Your configured AI provider processes what Codex sends**, including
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
- [Glossary](GLOSSARY.md) of coaching terms

**Understand the design**

- [Where your data goes](docs/privacy.md)
- [Coaching approach](docs/coaching.md)
- [Plugin design](docs/plugin.md)
- [Research behind the plugin](docs/research/bloom-and-gptcoach.md)

**Work on the plugin**

- [Test a change](CONTRIBUTING.md)
- [Evaluate coaching conversations](docs/evals.md)
