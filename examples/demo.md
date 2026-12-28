# A fictional 45-minute week

Sam misses catching up with friends on the river path, and rain sometimes
gets in the way. See how Sam's weekly summary changes when they count
dancing in place of a planned walk.

## Try the conversation

You need a [local installation](../docs/how-to/install-the-plugin.md#install-locally). Your configured
provider receives the messages and record details used in the conversation,
so use fictional data throughout. To see the numbers without a model, skip to
the [scripted check](#check-the-numbers-without-a-model).

Start in the checkout root in a fresh shell. Setting `PHYSICAL_ACTIVITY_HOME`
inside a temporary folder keeps Sam's [answers](week/onboarding.json) out of
your real record. The following commands create an unencrypted private record
for your account and save the fictional answers.

```sh
demo="$(mktemp -d)" &&
  export PHYSICAL_ACTIVITY_HOME="$demo/record" &&
  python3 -B - <<'PYTHON'
import json
from pathlib import Path
import subprocess
import sys

def call(operation, **request):
    script = "marketplace/plugins/physical-activity/scripts/cli.py"
    return json.loads(subprocess.check_output(
        [sys.executable, "-B", script, operation], input=json.dumps(request), text=True))

record_id = call("setup", confirmed=True)["record_id"]
for section, fields in json.loads(Path("examples/week/onboarding.json").read_text()).items():
    version = call("read", section=section)["version"]
    call("update", section=section, fields=fields, version=version, record_id=record_id)
PYTHON
```

After the commands succeed, run `cd "$demo"` and start `codex` or `claude`
from that same shell. In Claude Code, type `/` instead of `$`
before each skill name.

Use the dates below even if you're trying this on a different day. The
scripted review uses Sunday, December 20, 2026 at 6 PM local time (UTC−06:00).
A later conversation can show a closed week.

### Resume onboarding and agree on a goal

> $physical-activity:onboard Let's finish my fictional onboarding. I
> skipped equipment. I'd like to walk the river loop with friends in
> January. Keep the Sunday 6 PM check-in and leave daily reminders off.
> Don't schedule anything.

Confirm the activity goal when the coach checks it with you. Ask to see
the saved goal and the skipped equipment topic in Sam's profile.
You can [change reminder preferences](../docs/how-to/plan-and-set-reminders.md#change-your-reminder-preferences)
separately.

### Choose the first weekly plan

> $physical-activity:plan For December 14–20, 2026, I'd like three moderate
> 30-minute walks after lunch on Monday, Wednesday and Friday. If it rains,
> a 10-minute indoor walk will count.

Check the [three planned activities](week/plan.json), then confirm that exact plan.
Ask to see the plan for `2026-W51`.

### Log what happened

> $physical-activity:log On Monday the 14th I did the 10-minute indoor
> fallback because it rained. On Wednesday the 16th I stopped after 10
> minutes in good weather. I danced for 25 minutes on Saturday the 19th.

Monday's agreed [fallback](../GLOSSARY.md#goals-and-planning) fulfills the
planned walk. Wednesday's walk is a
[partial completion](../GLOSSARY.md#activity-and-progress). Saturday's
dance already counts toward total physical activity.

### Review the week and reopen the conversation

> $physical-activity:check-in Let's review December 14–20, 2026. Keep the
> dance separate from Friday's walk. I don't remember what happened Friday.

Start a new conversation in the same shell with the variable still set.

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
[substitution](../GLOSSARY.md#activity-and-progress). Plan adherence changed.
The recorded total is still 10 + 10 + 25 minutes.

To explore consistency, ask about active days across several weeks. A week
without entries tells you only that no activity was recorded.

### Finish the check-in and choose next week

> $physical-activity:check-in The indoor route was handy. Wednesday lunch
> was short. Save those answers and finish the December 14–20 review.

> $physical-activity:plan For next week I'd like two moderate walks after
> lunch, 20 minutes on Monday, December 21 and 10 minutes on Wednesday,
> December 23. No fallback this time.

Confirm the new plan separately. Ask to see the completed review for
`2026-W51` and the two planned activities for `2026-W52`. The original example
stays unchanged.

Close the demo shell before using the [local installation](../docs/how-to/install-the-plugin.md#install-locally)
for yourself. You can then
[plan a week and set reminders](../docs/how-to/plan-and-set-reminders.md) or
[manage your record](../docs/how-to/manage-your-record.md).

## Check the numbers without a model

From the [repository root](../docs/how-to/install-the-plugin.md#install-locally), run this command.

```sh
python3 tests/smoke_install.py codex
```

For Claude Code, use `claude` instead of `codex`. The
[installation check](../CONTRIBUTING.md#verify-the-installation) replays Sam's
week with the agreements above in a temporary folder that disappears on
exit. It makes no model calls and schedules nothing.

Expect these two lines in the output.

```text
Before substitution, 1/3 fulfilled, 3 activities, 45 known minutes.
After substitution, 2/3 fulfilled, 3 activities, 45 known minutes.
```
