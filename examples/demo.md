# A fictional 45-minute week

Sam misses catching up with friends on the river path. Rain sometimes
gets in the way. See how Sam's weekly review changes when they decide
that dancing can count for a planned walk.

## Try the conversation

You need a [local installation](../README.md#install-locally). Your configured
provider receives the messages and record details used in the conversation,
so use fictional data throughout. To see the numbers without a model, skip to
the [scripted check](#check-the-numbers-without-a-model).

Start in the checkout root and open a **new** temporary project with a copy
of Sam's answers.

```sh
script="$(pwd -P)/marketplace/plugins/physical-activity/scripts/cli.py"
demo="$(mktemp -d)" &&
  git init -q "$demo" &&
  (cd "$demo" && printf '%s\n' '{"record_id":"new"}' | python3 -B "$script" setup) &&
  git -C "$demo" check-ignore -q -- coaching/profile.md &&
  cp -R examples/coaching/. "$demo/coaching/" &&
  cd "$demo"
```

Start `codex` or `claude` there. In Claude Code, type `/` instead of `$`
before each skill name.

Use the dates below even if you're trying this on a different day. The
scripted review uses Sunday, December 20, 2026 at 6 PM local time (UTC−06:00).
A later conversation can show a closed week.

### Resume onboarding and agree on a goal

> $physical-activity:onboard Let's finish my fictional onboarding. I
> skipped equipment. I'd like to walk the river loop with friends in
> January. Keep the Sunday 6 PM check-in and leave daily reminders off.
> Don't schedule anything.

Confirm the activity goal when the coach checks it with you. You should
find the goal in `coaching/goals.md` and the skipped topic in `profile.md`.
You can [change reminder preferences](../docs/how-to/plan-and-set-reminders.md#change-your-reminder-preferences)
separately.

### Choose the first weekly plan

> $physical-activity:plan For December 14–20, 2026, I'd like three moderate
> 30-minute walks after lunch on Monday, Wednesday and Friday. If it rains,
> a 10-minute indoor walk will count.

Check the [three commitments](week/plan.json), then confirm that exact plan.
The coach should save them in `coaching/weeks/2026-W51.md`.

### Log what happened

> $physical-activity:log On Monday the 14th I did the 10-minute indoor
> fallback because it rained. On Wednesday the 16th I stopped after 10
> minutes in good weather. I danced for 25 minutes on Saturday the 19th.

Monday's agreed [fallback](../GLOSSARY.md#goals-and-planning) fulfills the
commitment. Wednesday's walk is a
[partial completion](../GLOSSARY.md#activity-and-progress). Saturday's
dance already counts toward total physical activity.

### Review the week and reopen the conversation

> $physical-activity:check-in Let's review December 14–20, 2026. Keep the
> dance separate from Friday's walk. I don't remember what happened Friday.

Start a new conversation in the same temporary workspace.

> $physical-activity:progress Show me December 14–20, 2026.

Friday stays unknown. The coach should respect the earlier decision. Now
reopen it yourself.

> $physical-activity:plan I changed my mind. Count Saturday's dance on
> December 19 in place of Friday's walk on December 18.

Ask for the same summary again. Check both summaries against this table.

| Decision | Fulfilled | Partial | Unknown | Activities | Active days | Known minutes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Keep dancing separate | 1 | 1 | 1 | 3 | 3 | 45 |
| Accept the substitution | 2 | 1 | 0 | 3 | 3 | 45 |

Friday's planned entry now links to the same Saturday dance as a
[substitution](../GLOSSARY.md#activity-and-progress). Plan adherence changed. The recorded total is still 10 + 10 + 25 minutes. To explore
consistency, ask about active days across several weeks. A week without
entries tells you only that no activity was recorded.

### Finish the check-in and choose next week

> $physical-activity:check-in The indoor route was handy. Wednesday lunch
> was short. Save those answers and finish the December 14–20 review.

> $physical-activity:plan For next week I'd like two moderate walks after
> lunch, 20 minutes on Monday, December 21 and 10 minutes on Wednesday,
> December 23. No fallback this time.

Confirm the new plan separately. The completed review stays in
`weeks/2026-W51.md` under `coaching/`. The two new commitments belong in
`weeks/2026-W52.md`. The original example stays unchanged. The
[live evaluations](../docs/evals.md#the-45-minute-week) also exercise
a CSV replay and a walk without a recorded duration.

To use the coach for yourself, open a
[private workspace](../README.md#open-a-private-workspace), then
[plan a week and set reminders](../docs/how-to/plan-and-set-reminders.md) or
[manage your record](../docs/how-to/manage-your-record.md).

## Check the numbers without a model

From the [repository root](../README.md#install-locally), run this command.

```sh
python3 tests/smoke_install.py codex
```

For Claude Code, use `claude` instead of `codex`. The check installs the local
plugin in a temporary home. It tests
a 20-minute quick log in one new Git workspace, then runs Sam's week in
another. It verifies Git exclusion before copying the fictional
[profile](coaching/profile.md) and [preferences](coaching/preferences.md).
It uses the installed commands with the agreements above, makes no model
calls and schedules nothing. Both workspaces disappear on exit.

Expect these two lines in the output.

```text
Before substitution, 1/3 fulfilled, 3 activities, 45 known minutes.
After substitution, 2/3 fulfilled, 3 activities, 45 known minutes.
```
