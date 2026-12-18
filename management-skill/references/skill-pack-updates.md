# Automatic updates for grouped Qin Codex Skills

Each grouped Skill runs the installed [updater](../scripts/skill_pack_update.py) with `use` before work. The first use per local calendar day checks the published pack. A matching tree needs no archive or replacement. A changed tree installs only over the last verified bytes. Reopen the selected Skill after `updated`. A source checkout or native plugin never updates a separate group.

The current installer records the downloaded files as the baseline and counts installation as today's check. To migrate an older copy, preserve any edits and run the current installer’s `update qin-codex-skills` once. Set `QIN_SKILLS_OFFLINE=1` to skip use-time checks. Skip them for read-only or no-update tasks.

## Optional session checks

Only enable these if requested. They share the daily record with first use.

Start with the current published group in `~/.agents/skills/qin-codex-skills/`. Resolve `<updater>` below to its [management-skill/scripts/skill_pack_update.py](../scripts/skill_pack_update.py). Use `py -3` on Windows.

```sh
python3 -IB "<updater>" enable
python3 -IB "<updater>" status
```

Setup verifies the installed bytes against the published release and registers one asynchronous `SessionStart` command in `$CODEX_HOME/hooks.json` (default `~/.codex/hooks.json`). A registered command still needs the user's review. In the Codex CLI, open `/hooks`, inspect the user command containing `qin-codex-skills/management-skill/scripts/skill_pack_update.py` and trust it if correct. Leave other registrations alone. See [Codex hook trust](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks).

## Check and recover

The first eligible check reads `qinbatista/qin-codex-skills` on `master`. The daily claim is saved before network access. Other windows and later uses share that claim, including after a failed attempt.

- `status` shows registration, date and outcome. The record lives under the group's preserved `Cache/skill-updates/`. Check trust separately in Codex.
- `current` means the files matched. On a difference, the updater checks the archive against the published tree and rechecks local files under the install lock. It reports `updated` after reading the installed files back. A version bump is optional.
- `failed` or an interrupted `started` waits until the next eligible day. Inspect local edits before using the manual installer. Keep any work you need outside the managed group. After a manual replacement, the next matching check refreshes the baseline.
- Run `python3 -IB "<updater>" disable` before uninstalling. This removes only the matching command. A missing pack stays uninstalled.
