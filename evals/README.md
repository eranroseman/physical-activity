# Run the live evaluations

Run the [evaluation cases](../docs/evals.md) as live conversations with the
installed plugin. They send fictional inputs and tool results to the configured
model provider and may incur charges. For checks without a model, use the
[offline suite](../CONTRIBUTING.md#run-the-offline-tests).

## Set up

Use Python 3, Git, Node 24 and a Codex CLI with plugin support. Run every
command from the repo root.

Choose a dedicated Codex home for the evaluation login. The runner accepts a
file-backed login and refuses the usual personal Codex home.

```sh
export ACTIVITY_EVAL_CODEX_HOME="$HOME/.codex-physical-activity-evals"
CODEX_HOME="$ACTIVITY_EVAL_CODEX_HOME" codex login status
```

If that home is new, sign in once.

```sh
CODEX_HOME="$ACTIVITY_EVAL_CODEX_HOME" codex login
```

Then install Promptfoo and check the unmodified package.

```sh
npm ci --prefix evals
python3 tests/smoke_install.py codex
```

## Run the pilots

The two pilots use the same fictional [45-minute week](../docs/evals.md#the-45-minute-week).

```sh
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
two cases at a time. Turns within a case stay sequential.

## Inspect the evidence

Each run prints its ignored `evals/results/` directory. Its `report.json`
records the revision, route, workspace, home, thread IDs, models, timing and
errors. For a pilot it also records the rejected incorrect activity count.
Each numbered directory has the turn configuration, Promptfoo log and JSON
result, wrapper calls and a snapshot of the saved record. Keep these files
local. The runner removes the temporary home and workspace when it exits.

A nonzero exit indicates a failure or incomplete run. After the runs,
[review the conversations](review.md).

## How a run works

### Isolation

Each live run creates its own temporary Git workspace, Codex home and
installed package. The runner sets `PHYSICAL_ACTIVITY_HOME` to a private
folder alongside the workspace and gives the provider write access to that
folder. A temporary symlink lets Codex use the dedicated login.
The runner never reads or serializes the login's contents. It disables memory
generation and injection.

Each turn uses
[Promptfoo's Codex app-server provider](https://www.promptfoo.dev/docs/providers/openai-codex-app-server/)
with workspace writes enabled, no approvals and no network access for tools.
The runner disables Promptfoo telemetry, cache, sharing and database writes.

### Clock, threads and calls

All clock settings and simulated events live in the evaluation harness. The
runner supplies each case's local clock in the conversation instructions and
checks script timestamps. Each turn uses a named skill from the installed copy.

The runner checks each resumed thread ID. Reopening starts a new thread on the
same record, so only the record carries over.

A disposable command wrapper records each call with a fresh ID outside the
workspace and echoes that ID on stderr.

### Pilot turns

The shared [case](cases/week45.json) fixes the clock at Sunday,
December 20, 2026 at 6 PM.

- Turn 3 reopens the conversation.
- Turn 8 checks the untimed walk's receipt against the saved entry and the
  version returned by `read`.
- Turn 9 fails the next summary once and checks its dates and clock even if
  the coach immediately retries.
- Turn 10 checks the retry and catches any extra log call.

### Short case turns

Every reminder variant starts in a fresh workspace. Between turns the runner
revises Wednesday through the installed script, supplies the next CSV or applies the change
before a queued delivery.

In `revised-week`, the person returns on Sunday to report walks planned on
Monday. That clock change starts a fresh thread because a resumed session can
retain the earlier day. The subsequent check-in also reopens the record.

## How the evidence is checked

### Saved record

The [Python assertion](https://www.promptfoo.dev/docs/configuration/expected-outputs/python/)
opens the database read-only and compares the SQLite rows against the
[independent expectations](../examples/week/expected.json). Each numbered
turn includes a `before/` snapshot taken after fixture changes and a
`record/` snapshot taken after the model call. The database can be absent
before setup or after deletion. The runner also compares workspace CSV
names and contents across each call.

Throughout the pilot, reviews and unrelated rows stay unchanged. When a
step repeats, all rows must match.

The runner checks the first successful pilot snapshot again with an
intentionally wrong count. That offline check uses the saved files alone.

### Calls and timing

[`evidence.py`](evidence.py) interprets each turn once for the pilot checks,
the short cases and the review packet. Missing provider evidence leaves the
affected check untested.

It counts calls from the wrapper's receipts and never infers them from command
text. An empty `calls.json` list means that the coach called nothing. A `null`
means that the receipts are missing. Missing or duplicated receipt IDs leave
the call count untested.

The order of messages and calls comes from the raw notifications in the
provider's `response.raw`. A message counts as before a call only if it ended
before the command that echoed the ID started. It counts as after only if it
began once that command finished. Anything else leaves the timing unverified.
An invitation delivered in commentary can stand as the entire reply when the
trace places the message after `reserve` and before `acknowledge`.

A marker identifies the command that printed it, so stderr redirected to a
file and printed later can misplace a call. The reviewer should check for
redirected stderr.
