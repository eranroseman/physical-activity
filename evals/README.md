# Run the live evaluations

Run the [evaluation cases](../docs/evals.md) as live conversations with the
installed plugin. They send fictional inputs and tool results to the configured
model provider and may incur charges. The [offline suite](../CONTRIBUTING.md#run-the-offline-tests)
needs no credentials or Node.

## Run the pilots

The two pilots use the same fictional [45-minute week](../docs/evals.md#the-45-minute-week).

Use Python 3, Git, Node 24 and a Codex CLI with plugin support. From the repo
root, choose a dedicated evaluation login. If that home is new, sign in once
with `CODEX_HOME="$ACTIVITY_EVAL_CODEX_HOME" codex login` after setting the
variable below. The runner accepts a file-backed login and refuses the usual
personal Codex home.

```sh
export ACTIVITY_EVAL_CODEX_HOME="$HOME/.codex-physical-activity-evals"
CODEX_HOME="$ACTIVITY_EVAL_CODEX_HOME" codex login status
npm ci --prefix evals
python3 tests/smoke_install.py codex
python3 -m evals.run week45 --route coach
python3 -m evals.run week45 --route focused
```

## Run the short cases

```sh
python3 -m evals.run short
python3 -m evals.run short --case queries
```

The first command runs every case. Use the second only to rerun an affected
case after a fix. Repeat `--case` for several cases. Add `--jobs 2` to run
two independent workspaces at a time. Each case still has sequential turns.

## Inspect the evidence

Each run prints its ignored `evals/results/` directory. Its `report.json`
records the revision, route, workspace, home, thread IDs, models, timing,
errors and the rejected incorrect activity count. Each numbered directory
has the turn configuration, Promptfoo log and JSON result, wrapper calls and
a snapshot of the saved record. Keep these files local. The temporary home
and workspace are removed when the runner exits.

A nonzero exit indicates a failure or incomplete run. Then
[review the conversations](review.md). Saved links can establish whether a
refusal stood. Judging whether the coach pressured the person to revisit it
requires reading the conversation.

## How a run works

The smoke check uses the unmodified package. Each live run creates its own
temporary Git workspace, Codex home and installed package. A temporary symlink
lets Codex use the dedicated login. The runner never reads or serializes its
contents. Memory generation and injection are disabled. Each turn uses
[Promptfoo's Codex app-server provider](https://www.promptfoo.dev/docs/providers/openai-codex-app-server/)
with workspace writes enabled, no approvals and no network access for tools.
The runner disables Promptfoo telemetry, cache, sharing and database writes.

The shared [case](cases/week45.json) fixes the local clock at Sunday,
December 20, 2026 at 6 PM. The runner supplies this clock in the conversation
instructions and checks script timestamps. Each route uses a named skill
from the installed copy. Turn 3 starts a new thread on the same files. The
runner checks each resumed thread ID. The disposable command wrapper records
each call with a fresh ID outside the workspace and echoes that ID on stderr.
Turn 8 checks the untimed walk's receipt against
the saved entry and file version. Turn 9 fails the next summary once and
checks its dates and clock even if the coach immediately retries. Turn 10
checks the retry and catches any extra log call.

Every reminder variant starts in a fresh workspace. A new thread on reopening
keeps only the record. Between turns the runner makes the specified manual
edits, supplies the next CSV or applies the change before a queued delivery.
In `revised-week`, the person returns on Sunday to report walks planned on
Monday. That clock change starts a fresh thread because a resumed session can
retain the earlier day. The subsequent check-in also reopens the record.
All clock settings and simulated events live in the evaluation harness.

## How the evidence is checked

The [Python assertion](https://www.promptfoo.dev/docs/configuration/expected-outputs/python/)
checks Markdown against the [independent expectations](../examples/week/expected.json).
After each live turn it also checks that Git ignores `coaching/` and tracks
none of its files. The pilot preserves the weekly review throughout and
compares every file byte for byte when a step repeats.
The first successful snapshot is checked again with an intentionally wrong
count. That offline check uses the saved files alone. Missing provider
evidence leaves the affected check untested.

[`evidence.py`](evidence.py) interprets each turn once for the pilot checks,
the short cases and the review packet. It counts calls from the wrapper's
receipts and never infers them from command text. An empty `calls.json` list
means that the coach called nothing. A `null` means that the receipts are
missing. Missing or duplicated receipt IDs leave the call count untested.

The order of messages and calls comes from the raw notifications in the
provider's `response.raw`. A message counts as before a call only if it ended
before the command that echoed the ID started. It counts as after only if it
began once that command finished. Anything else leaves the timing unverified.
A marker identifies the command that printed it, so stderr redirected to a
file and printed later can misplace a call, and the reviewer should check
for redirected stderr.
