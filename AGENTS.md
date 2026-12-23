## Agent skills

### Git

Merge branches locally into the base branch and push the base branch in the same motion; fetch before claiming something is absent from the remote.

### Issue tracker

Issues live in this repo's GitHub Issues; use `gh`. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, and `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Use the single-context layout. See `docs/agents/domain.md`.

### Design discipline

Eliminate the problem > add a mechanism > add a rule; prose is the last resort.

Climb from the top and stop at the first rung that holds. A rule nobody can
enforce is the weakest thing you can ship, and it goes stale silently. When
prose really is the last resort, **say which higher rungs you tried and why
they were unavailable** — an unexplained rule is indistinguishable from a lazy
one, and the next reader cannot tell whether to re-attempt the climb.

### Task reports

The SDD skill never commits its `.superpowers/sdd/` reports, and its Finish step
deletes the workspace — a report is not a durable home. Reports name a
destination per Concern at write time; a plan's workspace closes only after
every Concern's disposition has landed in that home — an issue, a spec entry, or
a recorded decline.
