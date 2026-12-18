# Automatic updates for grouped Qin Codex Skills

Enable this only for the user who requests automatic changes to the grouped installation. A repository checkout or a native Marketplace plugin has a different owner. The existing Qin Unity hook remains independent.

## Set up and review

Start with the current published group in `~/.agents/skills/qin-codex-skills/`. Resolve `<updater>` below to its [management-skill/scripts/skill_pack_update.py](../scripts/skill_pack_update.py). Use `py -3` on Windows.

```sh
python3 -IB "<updater>" enable
python3 -IB "<updater>" status
```

Setup verifies the installed bytes against the published release and registers one asynchronous `SessionStart` command in `$CODEX_HOME/hooks.json` (default `~/.codex/hooks.json`). A registered command still needs the user's review. In the Codex CLI, open `/hooks`, inspect the user command containing `qin-codex-skills/management-skill/scripts/skill_pack_update.py` and trust it if correct. Leave other registrations alone. See [Codex hook trust](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks).

## Check and recover

The first startup or resume per local day checks the published files on `qinbatista/qin-codex-skills` branch `master`. Setup counts as that day's check. Sending a message or compacting a chat does not schedule a check. Already loaded instructions can remain in use until a fresh session.

- `status` shows registration, date and outcome. The record lives under the group's preserved `Cache/skill-updates/`. Check trust separately in Codex.
- `current` means the files matched. On a difference, the updater checks the archive against the published tree and rechecks local files under the install lock. It reports `updated` after reading the installed files back. A version bump is optional.
- `failed` or an interrupted `started` waits until the next eligible day. Inspect local edits before using the manual installer. Keep any work you need outside the managed group. After a manual replacement, the next matching check refreshes the baseline.
- Run `python3 -IB "<updater>" disable` before uninstalling. This removes only the matching command. A missing pack stays uninstalled.
