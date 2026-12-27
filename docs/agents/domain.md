# Domain docs

This page tells the engineering skills how to use this repo's domain documentation. The repo has a single context.

## Before exploring

Read [`GLOSSARY.md`](../../GLOSSARY.md) and the ADRs in [`docs/adr/`](../adr/) that touch the area you're about to work in.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in the glossary, not a synonym it lists under _Avoid_.

If the concept you need isn't there, either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `mattpocock:domain-modeling`).

## Flag ADR conflicts

If your output contradicts an existing ADR, say so explicitly rather than silently overriding it:

> _Contradicts ADR-0002 (local Markdown record), but worth reopening because…_
