# Keep the coaching record in SQLite in a private folder

## Why

The person talks to the coach. They don't edit files. The record should therefore suit the scripts that read and write it. Today it is hand-editable Markdown in a workspace, which costs a custom parser and writer, a version per file, imports that can partly fail, Git exclusion checks and a setup step in which the person creates a workspace. The coach also has no command to remove a mistaken activity or correct a self-reflection.

Nobody has installed the plugin, so the storage and commands can change together without migration.

## Goals

- One SQLite database in a fixed private folder, used from any folder and by both Codex and Claude Code.
- The coach can show, correct or remove anything it has saved.
- Commands use weeks, dates and IDs, with no imitation file paths.
- The scripts run on Windows, Linux and macOS.
- Development and tests never touch a real record.

## Non-goals

- Migration, export, encryption, or several records per computer account.
- Detecting the same activity logged twice in conversation. This has its own issue.
- Changing the coaching method or how adherence, progress and reminders are counted.

## What would make this a failure

- A quick log now needs repeated permission prompts after the one-time setup.
- The person can't find out something the coach has saved about them.
- A stale reminder or proposal writes to a new or changed record.
- Progress figures differ from today's for the same facts.

## Approaches

| Approach | Trade-off |
| --- | --- |
| Swap storage and keep the commands | Smallest change, but scripts would imitate weekly files that no longer exist. |
| **Proper tables and simpler commands (chosen)** | The database enforces links and unique IDs, and skill instructions get shorter. Scripts, skills, tests and evaluations all change. |
| JSON entries inside SQLite | Easy to add fields, but the scripts would still do most checks. |

The second was chosen because, with no installs, the commands will never be cheaper to change.

## Where the record lives

- The folder is `.physical-activity` in the person's home directory. The database is `record.db` inside it.
- `PHYSICAL_ACTIVITY_HOME` replaces the folder. It exists for tests, evaluations and development.
- `setup` requests mode `0700` when creating the folder. On POSIX it also removes group and other permissions. On Windows it leaves existing access rules in place, including any inherited by a folder the person created.
- If the folder has no `.gitignore`, setup adds one containing `*`. It preserves an existing file even if the person's rules allow Git to track the record. There are no other Git checks.
- The host's plugin data folders are unsuitable. Each host has its own, and Claude Code normally deletes its folder on uninstall.
- The person allows access once, following exact steps in the README for their host.
  - **Codex.** The person creates the folder themselves, then adds it to `sandbox_workspace_write.writable_roots`. The order matters, because Codex can't create a missing folder even when it is listed.
  - **Claude Code.** The person allows reference reads and runs of the script using the plugin's loaded folder. `setup` can create the record folder.

### Permission check on Linux, 2026-12-26

A throwaway script that wrote one row to SQLite gave these results with Codex CLI 0.175.0 and Claude Code 2.1.310.

| Host | Condition | Result |
| --- | --- | --- |
| Codex sandbox | Folder not listed | Blocked |
| Codex sandbox and one live session | Folder listed but missing | Blocked |
| Codex sandbox | Folder listed and present | Saved repeatedly from two working folders |
| Claude Code, live | No allow rule | Asked for approval |
| Claude Code, live | Allow rule | Saved without asking |

### Installed plugin check on Linux, 2026-12-27

With plugin 0.1.0, Codex CLI 0.175.0 saved one fictional 20-minute walk. A new session in another folder read the same walk without a permission failure.

Claude Code 2.1.310 listed the versioned cache as `installPath` and loaded the marketplace source in `readFromFolder`. The initial rules targeted the cache and omitted reference reads. Claude denied the reference before the record CLI ran. With the revised rules for `readFromFolder`, two scripted Manual-mode sessions from another folder opened the reference and saved fictional walks, including after a temporary update from 0.1.0 to 0.1.1. The same rules applied to both sessions. The live check remains tracked in [issue #7](https://github.com/eranroseman/physical-activity/issues/7).

## Storage

Use Python's `sqlite3` and support the SQLite versions that ship with Python 3.10, so avoid `STRICT` tables.

- **Connections.** Turn on foreign keys and `secure_delete`. Keep the default rollback journal, so the journal disappears after a successful write. After every saved write, run `VACUUM` with temporary storage in memory. `secure_delete` alone misses copies left behind when SQLite rebalances a table, so corrected or removed text could stay readable in the file. If the rebuild fails, the change is still saved and the next write rebuilds the file. A lock timeout before commit gives `busy`. After commit, the rebuild can wait another five seconds for a lock before the person gets a receipt. We accept that delay to give SQLite a chance to clear old text.
- **Writes.** Take the write lock before the first read. Check the record ID and expected versions, make every change and commit once. Any failure leaves the record unchanged.
- **Record ID.** A random ID is created with each record. Every write supplies it, as today. A different or missing record gives `conflict`.
- **Schema version.** Store it in `user_version`. An unknown version gives `unsupported_record`. There is no migration framework.

The builder decides columns. The tables must represent these facts.

| Facts | Rules the database enforces |
| --- | --- |
| Completed activities | Unique ID, required date and type, minutes nonnegative or unknown |
| Planned activities, holding the original agreement | Unique ID, original week, positive minutes, date optional |
| Agreed changes to a planned activity | Ordered, belong to one planned activity |
| Links between a planned and a completed activity | Each side appears at most once. A link is either an attempt with its basis or a substitution with the approved facts |
| Declined substitutions | One per pair |
| Import sources | Belong to one completed activity. The same source row is never saved twice |
| Self-reflections | May refer to a completed activity |
| Weekly reviews | At most one per week |
| Profile, goal and preferences | One value per topic. An unanswered topic differs from a skipped one |
| Reminder invitations and reservations | One status per invitation |

Scripts still check rules that span facts, such as a skipped commitment having no link. Field validation stays as strict as it is now.

## Commands

Requests and responses remain one JSON object each. `record_id` is required on every write and omitted from reads.

| Command | Change |
| --- | --- |
| `status` | Returns `initialized` and, when there is a record, `record_id`. |
| `setup` | Requires `confirmed: true` after the privacy explanation. Creates a record, or returns the existing ID. |
| `log`, `reflect` | Same fields. Receipts drop `path`. |
| `read` | With no section, returns an overview: the count of each kind of entry, their date range and which profile topics are answered. With a `section`, returns every saved detail in it. Dated sections accept `start` and `end`. |
| `correct` | Changes a completed activity, self-reflection or saved review answer by ID. |
| `remove` | New. Removes one entry by ID. Requires its version and `confirmed: true`. Import sources and declined substitutions count as entries, so a wrong import match or a mistaken refusal can be undone. |
| `update` | Same sections. Can also clear an answer, which makes the topic unanswered again. |
| `plan` | Uses week names. Also adds agreed activities to a week that already has a plan. `week` and `summary` mark them as added later, so the original plan stays accurate. They count toward adherence like any other commitment. The week's version stops a repeated request from adding them twice. |
| `revise`, `decide`, `week`, `outcomes` | Same meaning, using week names in place of file paths. |
| `review`, `summary`, `due`, `reserve`, `acknowledge` | Same meaning, without file paths. |
| `preview`, `apply_import` | Accept a path to a CSV anywhere the host can read. Never copy, change or delete it. |
| `deletion_preview` | Returns counts by kind of entry and a version. |
| `delete_record` | Requires that version and `confirmed: true`. |
| `export` | Removed. |

The overview uses the same entries as a detailed read so both agree about date ranges, including moved commitments. It loads and versions whole entries. Separate aggregate queries would duplicate those rules, and we haven't observed a delay that warrants them.

### Versions

A proposal must still be rejected if its facts changed after the person agreed to it.

- `week` returns one `version` for the week. It covers the commitments active in or originating from that week, and the activities completed in it.
- `plan`, `revise` and `decide` take `versions`, a map from week name to version, for every affected week: a move needs both weeks, and a decision about an activity in another week needs that week too. The script works out which weeks are affected and rejects a request that omits one.
- Logging a walk in an unaffected week doesn't cancel a proposal.
- `correct`, `remove`, `update` and `review` use the version of the entry or section they change. `read` returns it.
- An activity's entry version includes the IDs of the declined pairings that removal would delete, plus import source IDs for a completed activity. A new pairing or source therefore requires a fresh read even for a correction. Reflections survive removal. Reminder delivery state can change independently because removing a commitment cancels its pending reminders in any state. Neither affects the entry version. Week versions still follow planning and outcome facts.

### Correcting and removing

A correction replaces the old value and keeps no copy. Agreed plan changes are the exception, because progress reports show them. A commitment changes through `revise`.

| Removed entry | Effect on linked facts |
| --- | --- |
| Completed activity | Its commitment returns to `unknown`. Its import sources and declined pairings go too. The next preview checks those CSV rows again against the remaining activities. A self-reflection about it stays, without the link. |
| Planned activity | Its changes, declined pairings and pending reminders go. A linked completed activity stays, as unplanned activity. |
| Self-reflection | Nothing else changes. |
| Weekly review | A completed review gets no further invitations. An incomplete review keeps its invitation status, including any postponement. The person can still ask to review that week. |
| Import source on an activity | The activity keeps its details and links. The next preview checks the CSV row again and may suggest the same activity as a match. |
| Declined substitution | The pairing is open again, neither accepted nor declined. |

The coach says what a removal affects before asking for confirmation. Removing a planned activity is for mistakes. A skip or move keeps its history.

As now, correcting the approved facts of an accepted substitution leaves the outcome unknown until the person confirms it again.

### Reminder reservations

The existing `reserved@now` version can be shared by simultaneous reservations. Callers acknowledge the IDs returned by their own reservation. Mixing lists could acknowledge another delivery because the timestamp alone cannot distinguish batches. We kept the existing protocol for compatibility.

If one invitation disappears, acknowledgement checks every ID before writing. A check with a daily opt-out confirmed that the mixed list failed and the remaining review could still use its original version. We declined a separate test for this combination because the suite already checks reservation retries and the state immediately after opt-out.

### Imports

An import saves in one transaction. `failed` disappears from the result. If the CSV or an affected week changed since the preview, nothing is saved and the coach previews again. Undecided rows are still reported as `unresolved`, and importing the same file again changes nothing.

### Deleting everything

`delete_record` removes all rows, including the record ID, in one transaction, then deletes the database file. The order matters: a process already waiting for the lock finds no matching ID and stops, and the database normally contains no personal text even if file removal fails. A database without a record ID counts as uninitialized.

Setup, deletion and ordinary writes share an empty `record.lock` in the private folder. All take a SQLite `BEGIN IMMEDIATE` on it and always roll back. The file stores no personal data and stays in place so later setups use the same lock. Reads, including deletion previews, use only the database. Writers must wait even when deletion closes a damaged database to verify its bytes and truncate it. Otherwise a write to an intact table could succeed just before deletion erased it. On Windows, deletion can close the database and retry removal once while setup still waits on the separate lock.

Both deletion commands check the schema version and required tables and run SQLite's full integrity check. Invalid UTF-8 in a SQLite text value also makes the file unreadable, even if the integrity check passes. For an unreadable file, deletion checks the file identity and byte version again under the writer lock, removes any leftover rollback journal, truncates the file and then removes it. A journal or truncation failure gives `unavailable`. After the rows are committed or the file truncated, cleanup failure returns `deleted: true` and the path of any remaining file. A replacement record stays intact.

If both the post-commit rebuild and file removal fail, deletion verifies that the same file is still uninitialized and truncates it under the writer lock. If the system prevents that too, the response includes `deleted: true`, `remaining` and `erasure_incomplete: true`. The record is uninitialized, but old text may still be readable in the file. An error closing a handle after commit or truncation cannot undo the deletion.

Nothing keeps the old ID. A stale reminder either finds no record or a different ID, and ends silently. Starting again is an ordinary first save with a fresh privacy explanation. The `revoked` state, `restart` and `interrupted` go.

### Errors

Keep `conflict`, `invalid_input`, `invalid_csv`, `not_found` and `unconfirmed`. Remove `plan_exists`. Replace `unsafe_workspace` with `unavailable`, for a folder that can't be created, read or written, and explain the one-time steps for the host. Replace `invalid_record` with `damaged_record`, for a file SQLite can't read. Add `busy` and `unsupported_record`. Never suggest editing the database directly.

- **`damaged_record`.** The coach explains that the contents can't be read or counted and that a backup might still restore them. It then offers to delete the file. `deletion_preview` reports the file as unreadable with a version based on its bytes, and `delete_record` accepts that version with `confirmed: true`. Nothing is deleted or set aside automatically.
- **`unsupported_record`.** The coach asks the person to update the plugin and doesn't offer deletion, because the record is probably intact.

## What the person sees

- “What have you saved about me?” gets a short summary, with details on request. The coach can reach every saved detail through `read`, including declined substitutions, import sources and reminder settings.
- The privacy explanation before the first save says where the record is, that anyone with read access to the folder can read the unencrypted record, and that the AI provider processes what is said and read in the conversation.
- Scheduled checks can run from any local folder. They still can't run in the cloud.

## Protecting a real record during development

- Test fixtures and evaluations always set `PHYSICAL_ACTIVITY_HOME` to a temporary folder. A test fails if the suite would use the default folder.
- AGENTS.md gains this note, which covers scripts run by hand. The setting can't enforce that case, and refusing to run from a checkout would break local installs.

> **This repo is not a coaching workspace.** It holds the plugin's source. A person's coaching record lives in `~/.physical-activity/` on their own computer. Never read or change that folder while developing. Run the scripts with `PHYSICAL_ACTIVITY_HOME` set to a temporary folder. We tried to enforce this with a setting, which protects tests and evaluations but can't cover a script someone runs by hand.

## Supported systems

- CI runs the offline tests on Windows, Linux and macOS, with the oldest supported and current Python.
- Skills must give a Python command that works on Windows, where `python3` may not exist.
- The README lists each host and system as tested or untested. One counts as tested after the automated tests pass and a person has installed the plugin and logged a walk there. The person who owns the repo arranges the Mac and Windows checks. They don't block merging.

## Evaluations

Evaluations open the database read-only and compare its facts directly, so a calculation bug can't certify itself. They copy the database between turns as evidence. Scenarios about Markdown edits, export, Git exclusion and interrupted deletion are replaced with ones about showing, correcting, removing and deleting. Offline checks of the evaluation code are part of this work. Live runs may cost money and need separate approval.

The weekly journey checks all five progress snapshots, including import replay. We declined an extra week-version comparison after the summary because SQLite enforces `query_only` for reads of the saved record and the storage tests verify that protection.

## Documents

- **ADRs.** Add `0006-private-sqlite-record.md`. Delete 0002 and 0005, whose reasons no longer apply. Remove manual edits and `fcntl` from the reasoning in 0004.
- **Glossary.** Remove “Interrupted deletion”. Rewrite “Planning history”, “First-save consent” and “Deletion preview” without files or Git.
- **Plugin references.** Delete `record-format.md` and move the field tables the coach needs into `commands.md`.
- **Guides.** Rewrite the README setup, `privacy.md`, `manage-your-record.md`, `plan-and-set-reminders.md`, `plugin.md`, `evals.md` and the demo where they describe files, Git or export.

Proposed ADR 0006:

> # Keep the coaching record in SQLite in a private folder
>
> The person sees and changes their coaching record by talking to the coach, from any folder and in either Codex or Claude Code. We keep it in one SQLite database in a private folder in their home directory, because uninstalling the plugin can delete a host's plugin data folder, which also isn't shared between hosts, a workspace would tie the record to one folder, and readable files would need their own parsing and conflict checks. In return, the person must allow each host to use the folder once, and can't read the record without the coach or a database tool.

## Left to the builder

Table columns and indexes, module boundaries, how versions are computed, the lock timeout, the exact shape of `read` results and the order of work.
