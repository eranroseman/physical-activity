# Issue tracker: GitHub

Issues and specs for this repo live as GitHub issues. Use the `gh` CLI for all operations, run from inside the clone so that it infers the repo.

## Requests from skills

- **"Publish to the issue tracker"**: create a GitHub issue.
- **"Fetch the relevant ticket"**: run `gh issue view <number> --comments`, and fetch its labels too.

GitHub shares one number space across issues and PRs, so a bare `#42` may be either: resolve with `gh pr view 42` and fall back to `gh issue view 42`.

## Commands

- **Create**: `gh issue create --title "..." --body "..."`. Use a heredoc for multi-line bodies.
- **List**: `gh issue list --state open --json number,title,body,labels,comments --jq '[.[] | {number, title, body, labels: [.labels[].name], comments: [.comments[].body]}]'` with appropriate `--label` and `--state` filters.
- **Comment**: `gh issue comment <number> --body "..."`
- **Apply / remove labels**: `gh issue edit <number> --add-label "..."` / `--remove-label "..."`
- **Close**: `gh issue close <number> --comment "..."`

## Pull requests as a triage surface

**PRs as a request surface: no.** _(`mattpocock:triage` reads this flag.)_

Triage covers issues only. External PRs are not treated as feature requests.

## Wayfinding operations

Used by `mattpocock:wayfinder`. The **map** is a single issue with **child** issues as tickets.

### Structure

- **Map**: an issue labelled `wayfinder:map`, holding the Notes / Decisions-so-far / Fog body. `gh issue create --label wayfinder:map`.
- **Child ticket**: an issue linked to the map as a GitHub sub-issue (`gh api` on the sub-issues endpoint), labelled `wayfinder:<type>` (`research`/`prototype`/`grilling`/`task`). Where sub-issues aren't enabled, add the child to a task list in the map body and put `Part of #<map>` at the top of the child body.
- **Blocking**: GitHub's **native issue dependencies**, the canonical, UI-visible representation. A ticket is unblocked when every blocker is closed.
  - Add an edge with `gh api --method POST repos/<owner>/<repo>/issues/<child>/dependencies/blocked_by -F issue_id=<blocker-db-id>`. `<blocker-db-id>` is the blocker's numeric **database id** (`gh api repos/<owner>/<repo>/issues/<n> --jq .id`, _not_ the `#number` or `node_id`).
  - Read `issue_dependencies_summary.blocked_by`, which counts open blockers only. This is the live gate.
  - Where dependencies aren't available, fall back to a `Blocked by: #<n>, #<n>` line at the top of the child body.

### Working a ticket

1. **Find the frontier**: list the map's open children (`gh issue list --state open`, scoped to the map's sub-issues or task list). Drop any with an open blocker or an assignee. First in map order wins.
2. **Claim**: `gh issue edit <n> --add-assignee @me`, the session's first write. The ticket stays assigned to the driving dev.
3. **Resolve**: `gh issue comment <n> --body "<answer>"`, then `gh issue close <n>`, then append a context pointer (gist + link) to the map's Decisions-so-far.
