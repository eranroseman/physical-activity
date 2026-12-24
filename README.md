# Physical activity coach for Codex

Save a walk, plan a week or talk through a setback. Seven skills share one
editable coaching record in your workspace. You can start with a
[quick log](#save-a-walk) or [try a fictional week](examples/demo.md)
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
one of the focused skills below.

## Save a walk

The plugin keeps editable Markdown locally in `coaching/`.
**Your configured AI provider processes what Codex sends**, including
your messages and any record details used in the conversation.
The plugin adds no telemetry, chat archive, external storage or fitness-service
connection. Git exclusion leaves the files readable on your computer and
doesn't prevent backups or folder syncing.

> $physical-activity:log Just log a 20-minute walk today.

Before the first save, expect a privacy explanation and setup that adds
`/coaching/` to the workspace's `.gitignore` and checks protection. A
tracked record or a symlink under `coaching/` blocks saving. If setup
fails, resolve the workspace issue before adding personal data. Leave
`coaching/.physical-activity-state` intact. It holds the record's ID and
state so old requests cannot write after you delete the record.

The receipt should give the local date, activity and duration. You can
stop there. Reopen the same workspace and ask `$physical-activity:progress`
what you logged today. If a receipt went missing, check before asking to
log again. Two separate walks can have identical details.

## Plan a week and set reminders

* Ask `$physical-activity:onboard` to help you start. Skip any question or
  resume later. Agree on an activity goal and use `$physical-activity:plan`
  to choose activities, times and fallbacks for Monday through Sunday.
* Start `$physical-activity:check-in` whenever you want to review a week.
  The default is Sunday at 6 PM local time. Daily reminders start off.
* To change preferences, try “$physical-activity:coach Move my weekly
  check-in to Sunday at 5 PM. Enable daily reminders and use 12:30 PM for
  plans like ‘after lunch’.” Dated activities with clock times use those
  times. Ask to turn daily reminders off at any time.

A saved preference alone schedules nothing. For notifications, use Scheduled
in the Codex desktop app with the **original local project** and the
[reminder prompt](marketplace/plugins/physical-activity/references/reminders.md#schedule-the-check).
Set one check per distinct time, verify the checks in the scheduler and update
or remove them when plans or preferences change. Leave the app running
with the project accessible and writable. A fresh Git worktree omits the
record. Without scheduling, the coach can offer a missed check-in during
a suitable conversation. The delivery check reserves each invitation for
ten minutes so overlapping runs can share one message. An interruption
after sending but before acknowledgement can cause a repeat after expiry.

## Manage your record

**Edit.** Open `coaching/weeks/YYYY-Www.md` to correct a completed activity.
Keep its heading and identifier. Change the `minutes` bullet to a whole
number or `unknown`. Leave a blank line before free notes. If an edit
conflicts with a proposed change, review the current entry before agreeing
again. See the [Markdown format](marketplace/plugins/physical-activity/references/record-format.md)
for profiles, preferences, goals, self-reflections and weekly plans.

**Import.** After setup, put a UTF-8 CSV in `coaching/imports/`. Ask
`$physical-activity:import` to preview it and give a consistent source name.
Include `date` (local YYYY-MM-DD), `type` and `duration` (whole minutes).
Optional columns are `start` (local HH:MM or HH:MM:SS), `intensity`, `notes`
and `source_id`. Review ambiguous matches and changed source rows. Confirming
the same outing preserves the existing activity and its corrections.
See the [fictional CSV](examples/week/dance.csv).

**Export.** Ask `$physical-activity:coach` to export your record. The ZIP
in `coaching/exports/` includes the record's original Markdown and derived
weekly JSON summaries. Raw imports, previous exports and the state file
stay out. Protect any copies you keep elsewhere.

**Delete.** Ask the coach to preview deletion. Check the exact paths before
confirming. The preview includes record Markdown, generated ZIPs and all
CSVs or files with an activity CSV header under `imports/`, even before
import. It also covers `.physical-activity-pending-*.tmp` from interrupted
saves and exports. The state file, unrelated files and Git exclusion
remain. Deletion cannot remove
external copies, backups, Git history, conversations, provider records
or scheduled tasks. Remove obsolete checks separately.

**Restart.** Confirmed deletion blocks further saves even if it stops
partway. Review any remaining files with the coach. You can confirm a
new deletion preview to finish removing them. To start over or resume
with the remaining files, expect a fresh privacy explanation and a request
for agreement. Restarting cannot recover removed files. Arrange new
reminders separately if you want them.

## Verify the installation

From the repository root, run the installation check with no model calls
or development packages. It uses a disposable Codex home and two temporary
Git workspaces. It checks skill discovery, reopens the quick log and runs
the [45-minute demonstration](examples/demo.md) through the installed scripts.

```sh
python3 tests/smoke_install.py
```

The check needs the Codex CLI, so continuous integration leaves it out. Run it
yourself before a release.

For offline development tests, run these commands in a Python virtual
environment from the repository root. Installing the development group needs
pip 25.1 or newer. [`pyproject.toml`](pyproject.toml) holds the test and lint
settings.

```sh
python3 -m pip install --upgrade pip
python3 -m pip install --group dev
ruff check .
python3 -m pytest -q -n auto
git diff --check
```

[GitHub Actions](.github/workflows/tests.yml) runs the same lint and tests on
every pull request and every push to `main`, without credentials or model calls.

See the [evaluation guide](docs/evals.md#how-to-run-a-case) for the two live
routes, short cases and human review. A passing installation check verifies
local behavior. Release still requires review of the actual conversations.
