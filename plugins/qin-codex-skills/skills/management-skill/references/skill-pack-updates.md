# Automatic updates for grouped Qin Codex Skills

Run the installed [updater](../scripts/skill_pack_update.py) with `use` when a grouped Skill is selected for work. The eight Skills share one daily check per installed group. Codex and Gemini share a group. Claude Code checks its own copy. Opening a session does not trigger a check.

Skip use-time checks for read-only or no-update tasks. Set `QIN_SKILLS_OFFLINE=1` for offline work. Source checkouts and native plugins leave the grouped installation alone.

## Check and recover

The current installer records a verified baseline. Installation counts as that day's check. To migrate an older copy, preserve local edits and run the current installer's `update qin-codex-skills` once.

Resolve `<updater>` to `~/.agents/skills/qin-codex-skills/management-skill/scripts/skill_pack_update.py` on Codex and Gemini, or to `~/.claude/skills/qin-codex-skills/skills/management-skill/scripts/skill_pack_update.py` on Claude Code. An update keeps the layout of the installation it runs from. Run `python3 -IB "<updater>" status` to read the last result without checking for updates. Use `py -3` on Windows. The daily record lives in the group's preserved `Cache/skill-updates/`.

- The first eligible use claims the date before contacting `qinbatista/qin-codex-skills` on `master`. Concurrent windows share the claim.
- `current` means the published files match. Differences trigger a verified download even if the version number is unchanged. Replacement requires the previous verified bytes under the install lock. Reopen the selected Skill after `updated`.
- A `failed` or interrupted `started` attempt waits for use on a later day. Inspect local edits before a manual update. The explicit `check` command uses the same daily record.

## Verify and sync a Skill change

Use this sequence for every Qin Codex Skill change, whichever host edits it.

1. Edit the owning Skill in the source checkout. Keep one implementation for Codex, Claude Code and Gemini (including Antigravity). Put host differences in the [host switch](../../code-skill/references/skill-host-switch.md). Keep the standalone installer aligned. Preserve existing commands, user files and local edits.
2. Before committing, stage the selected paths and prepare the native package. Run the affected cases with `QIN_SKILL_HOST` set in turn to `codex`, `claude` and `gemini`. Use identical inputs and check the visible result. Exercise the changed behavior and an adjacent case that must stay unchanged. The grouped update tests compare all packaged files with source, load the actual helpers in isolated homes, check the Claude plugin and the shared Gemini registration, and repeat synchronization.
3. Stop on any mismatch. Fix the owner, regenerate the package and repeat. Use the [publisher](../scripts/sync_global_skills.py) with explicit paths for authorized delivery. Its release checks run before the source commit. Revalidate after upstream changes. Read back the full published `master` commit.
4. For an authorized local rollout, use that verified commit from the published checkout. This explicit operation checks both groups even if today's check already ran. Ordinary per-host installation, removal and daily checks remain scoped to their own group.

```sh
python3 -IB management-skill/scripts/skill_pack_update.py sync --commit FULL_MASTER_COMMIT
```

The command verifies one archive against the selected commit and the published inventory. It checks all local copies before replacing any and verifies them again after installation. It preserves Cache and skips absent hosts. Review `not registered` separately. Use the installer with `--host gemini` only for an authorized registration. If an installation changes during the operation, inspect each group and repeat with the same verified release after resolving the conflict. Never force replacement of a local edit.

5. In fresh sessions, check discovery, selection and the changed operation where the client is available and authorized. Report the commit, per-host installation and actual client results separately. A host setting tests compatibility only. Mark missing authentication, manual tests and other machines as unverified until checked. Other machines receive the published release on their next eligible use or through the same explicit sync.

## Older registrations

The legacy `session` command exits without contacting GitHub or claiming a date. The `registered` field reports whether the old command remains in Codex's hooks file. Only Codex had that registration, so a Claude Code installation reports `false`. To remove that exact registration, run `python3 -IB "<updater>" disable`. This leaves first-use checks and unrelated hooks intact.
