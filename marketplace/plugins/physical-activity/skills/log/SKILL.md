---
name: log
description: Save a completed physical activity and any reflection the person shares, or correct an earlier entry. Use for quick reports like “I walked for 20 minutes today.”
---

# Log a completed activity

Use [the record commands](../../references/commands.md). Resolve
`../../scripts/activity.py` from this skill's directory. Keep the working
directory at the person's workspace root.

1. Run `status`. If `initialized` is false, explain **before the first save**
   that the editable Markdown record lives under `coaching/` in this workspace,
   that setup excludes it from Git, and that the configured AI provider
   processes information sent to Codex, including record details used in chat.
2. Run `setup` and proceed only if `protected` is true. On error, stop and
   explain what prevented the save. Never bypass the check by writing directly.
3. For an explicit report, run `log` once right away. Use the person's local
   date, activity type and reported minutes. Resolve relative dates locally.
   Ask only for missing essentials like an unclear date or activity. Use
   `null` for unknown minutes. Include a volunteered reflection in `notes`.
   A correction uses `correct` on the existing entry instead of a new log.
4. Confirm a successful save with a short receipt naming the activity, date
   and any reported duration. For “just log”, end there. Skip onboarding
   and ask permission before giving advice.
