# Agent instructions

**This repo is not a coaching workspace.** It contains the source for the local physical activity plugin. A person's local plugin record lives in `~/.physical-activity/` on their own computer. Never read or change that folder while developing. Run the plugin scripts with `PHYSICAL_ACTIVITY_HOME` set to a temporary folder. We tried to enforce this with a setting, which protects tests and evaluations but can't cover a script someone runs by hand.

## Git

Merge branches locally into the base branch and push the base branch in the same motion; fetch before claiming something is absent from the remote.

## Design discipline

Eliminate the problem > add a mechanism > add a rule.

Climb from the top and stop at the first rung that holds. A rule nobody can
enforce goes stale silently. When prose really is the last resort, **say which
higher rungs you tried and why they were unavailable**, so the next reader can
tell whether to re-attempt the climb.

## Task reports

The SDD skill never commits its `.superpowers/sdd/` reports, and its Finish step
deletes the workspace. When writing a report, name a durable destination for
each Concern: an issue, a spec entry or a recorded decline. Close a plan's
workspace only after every Concern's disposition has landed there.

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues; use `gh`. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the default label names. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` at the root and ADRs in `docs/adr/`. See `docs/agents/domain.md`.
