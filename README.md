# Physical activity coach for Codex and Claude Code

Log a walk, plan a week or talk through a setback. Seven skills share one
private record on your computer. You can start with a
[quick log](#log-a-walk) or [try a fictional week](examples/demo.md)
without entering any personal information. The coach helps with activity
and habits.

The hosted web app lives in the [Coach Jack repository](https://github.com/eranroseman/coach-jack).

## Install locally

[Install the physical activity plugin](docs/how-to/install-the-plugin.md)
and give your host [access to the record folder](docs/how-to/install-the-plugin.md#allow-access-once).

## Log a walk

**Your configured AI provider processes what the app sends**, including
your messages and any record details used in the conversation.
See [where your data goes](docs/privacy.md).

> $physical-activity:log Just log a 20-minute walk today.

In Claude Code, type `/` instead of `$` before the skill name. Before the
first save, expect a short privacy explanation. If saving fails,
[check folder access](docs/how-to/manage-your-record.md#fix-a-blocked-save).

Look for the local date, activity and duration in the receipt. To check
what was saved, open another folder and ask `$physical-activity:progress`
what you logged today.

## Host checks

Tested means the offline tests and a live walk with the installed plugin
passed on that system. You can also
[verify the installation without a model call](CONTRIBUTING.md#verify-the-installation).

| Host | Linux | macOS | Windows |
| --- | --- | --- | --- |
| Codex | Tested | Untested | Untested |
| Claude Code | Tested | Untested | Untested |

On Linux, Codex CLI 0.175.0 saved one fictional 20-minute walk and read it
from another folder without a permission failure. Claude Code 2.1.310 saved
fictional walks from separate folders in Manual mode before and after a
temporary plugin upgrade, using the same permission rules. [Live permission check](https://github.com/eranroseman/physical-activity/issues/7)

Claude Code also selected the expected skill for eight plain requests and
completed the installed `coach` handoff to `log` and `plan`. [Skill discovery](https://github.com/eranroseman/physical-activity/issues/5) · [Coach handoff](https://github.com/eranroseman/physical-activity/issues/8)

## Find what you need

**Use the coach**

- [Work through a fictional week](examples/demo.md), from onboarding to replanning
- [Plan a week and set reminders](docs/how-to/plan-and-set-reminders.md)
- [See, correct, remove, import or delete your data](docs/how-to/manage-your-record.md)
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
