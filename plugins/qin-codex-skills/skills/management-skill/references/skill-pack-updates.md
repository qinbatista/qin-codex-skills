# Automatic updates for grouped Qin Codex Skills

Run the installed [updater](../scripts/skill_pack_update.py) with `use` when a grouped Skill is selected for work. The eight Skills share one check per local calendar day on that computer. Opening or resuming Codex, using another pack and leaving a session open overnight do not trigger a check. There is no timer or catch-up run.

Skip use-time checks for read-only or no-update tasks. Set `QIN_SKILLS_OFFLINE=1` for offline work. Source checkouts and native plugins leave the grouped installation alone.

## Check and recover

The current installer records a verified baseline. Installation counts as that day's check. To migrate an older copy, preserve local edits and run the current installer's `update qin-codex-skills` once.

Resolve `<updater>` to `~/.agents/skills/qin-codex-skills/management-skill/scripts/skill_pack_update.py` on Codex and Gemini, or to `~/.claude/skills/qin-codex-skills/skills/management-skill/scripts/skill_pack_update.py` on Claude Code. An update keeps the layout of the installation it runs from. Run `python3 -IB "<updater>" status` to read the last result without checking for updates. Use `py -3` on Windows. The daily record lives in the group's preserved `Cache/skill-updates/`.

- The first eligible use claims the date before contacting `qinbatista/qin-codex-skills` on `master`. Concurrent windows share the claim.
- `current` means the published files match. Differences trigger a verified download even if the version number is unchanged. Replacement requires the previous verified bytes under the install lock. Reopen the selected Skill after `updated`.
- A `failed` or interrupted `started` attempt waits for use on a later day. Inspect local edits before a manual update. The explicit `check` command uses the same daily record.

## Older registrations

The legacy `session` command exits without contacting GitHub or claiming a date. The `registered` field reports whether the old command remains in Codex's hooks file. Only Codex had that registration, so a Claude Code installation reports `false`. To remove that exact registration, run `python3 -IB "<updater>" disable`. This leaves first-use checks and unrelated hooks intact.
