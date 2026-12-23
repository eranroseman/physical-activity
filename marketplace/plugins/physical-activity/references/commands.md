# Coaching record commands

Run `python3 -B "<installed-plugin>/scripts/activity.py" <operation>` from
the person's workspace root. Resolve the script relative to the installed
skill directory via `../../scripts/activity.py`. Pass one JSON object on
stdin and read one JSON object from stdout. Record paths are relative to
`coaching/`. Use the exact identifiers and versions returned by the command.

## First save

Call `status` before setup. If `initialized` is false, explain local storage,
Git exclusion and configured AI provider processing before saving.
`setup` creates missing directories and verifies Git exclusion. Proceed only
when it returns `protected: true`.

| Operation | Request | Example result |
| --- | --- | --- |
| `status` | `{}` | `{"initialized":false,"protected":false}` |
| `setup` | `{}` | `{"protected":true,"created":["coaching","coaching/weeks","coaching/reflections","coaching/imports"]}` |

## Completed activities

Use local ISO dates and times. Supply minutes as a nonnegative integer or
`null` if unknown. Optional fields are `start`, `intensity` and `notes`.
Each `log` creates a distinct entry. If a receipt is lost, check the week's
[record](record-format.md) before deciding whether to retry. Use `read` to
identify an entry and get its current version before a correction.

| Operation | Request | Example result |
| --- | --- | --- |
| `log` | `{"date":"2026-12-14","type":"walk","minutes":20}` | `{"id":"a-123","path":"weeks/2026-W51.md","version":"v1"}` |
| `read` | `{"path":"weeks/2026-W51.md"}` | `{"entries":[{"kind":"completed","id":"a-123","date":"2026-12-14","type":"walk","minutes":20}],"version":"v1"}` |
| `correct` | `{"id":"a-123","version":"v1","fields":{"minutes":25}}` | `{"id":"a-123","path":"weeks/2026-W51.md","version":"v2"}` |

Identifiers and versions above are abbreviated. A nonzero exit returns an
`error`, with `path` and `line` when available. Stop on `unsafe_workspace`.
For a conflict, read the current file and check the disputed change with the
person before retrying. Confirm only successful writes.

## Onboarding and reflections

Read the relevant section (`profile.md`, `preferences.md` or `goals.md`) to
resume. An absent file returns `{"entries":[],"version":"missing"}`. Supply
the current version and only the [fields](record-format.md) the person
provided. A missing topic is unanswered. Use `null` for a skipped text topic
and let the person return to it later. Only set `confirmed` to `true` after
agreement on the specific activity goal. Otherwise a goal update returns
`unconfirmed`.

Use `reflect` for the person's own account of an activity or week. Include
the completed activity's `activity_id` when relevant. Each call adds a new
entry. Acknowledge the returned `fields` so the person can check what was
saved. Keep chat history out of these requests.

| Operation | Request | Example result |
| --- | --- | --- |
| `update` | `{"section":"profile","fields":{"motivation":"Walk with friends","equipment":null},"version":"missing"}` | `{"path":"profile.md","version":"v1","fields":{"motivation":"Walk with friends","equipment":null}}` |
| `update` | `{"section":"preferences","fields":{"daily_reminders":false},"version":"v1"}` | `{"path":"preferences.md","version":"v2","fields":{"daily_reminders":false}}` |
| `update` | `{"section":"goals","fields":{"goal":"Hike"},"version":"missing","confirmed":true}` | `{"path":"goals.md","version":"v1","fields":{"goal":"Hike"}}` |
| `reflect` | `{"date":"2026-12-14","text":"I liked the view.","activity_id":"a-123"}` | `{"id":"f-456","path":"reflections/2026-12-14.md","version":"v1","fields":{"date":"2026-12-14","text":"I liked the view.","activity_id":"a-123"}}` |
