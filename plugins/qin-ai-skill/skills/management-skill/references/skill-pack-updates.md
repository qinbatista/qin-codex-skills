# Install and update Qin AI Skill

## Install once or upgrade from v1

Save the [current standalone installer](https://raw.githubusercontent.com/qinbatista/qin-ai-skill/master/management-skill/scripts/install_skill_pack.py) outside the installed folders. Use a current Python 3 in the download directory. Use `py -3` instead of `python3` in PowerShell. Run **one** command for your case.

| Starting point | Command |
| --- | --- |
| New user | `python3 -IB install_skill_pack.py install qin-ai-skill` |
| Installed qin-codex-skills | `python3 -IB install_skill_pack.py update qin-codex-skills` |
| Shared v2 install | `python3 -IB install_skill_pack.py update qin-ai-skill` |
| Remove shared Skills for every linked client | `python3 -IB install_skill_pack.py uninstall qin-ai-skill` |

One install works even before all clients are installed. Use the same OS account and [configuration homes](../../code-skill/references/skill-host-switch.md#values-that-differ) for updates. Codex reads the eight directories in `~/.agents/skills/qin-ai-skill/`. The Claude Code plugin at `~/.claude/skills/qin-ai-skill/` points its `skills` directory there with a symbolic link on macOS and Linux or a junction on Windows. Gemini and Antigravity use the same folder through `~/.gemini/config/skills.json`. No client login is needed to place the files. Verify that [Claude skill-directory plugins](https://code.claude.com/docs/en/skills) are allowed. [Gemini CLI](https://geminicli.com/docs/cli/skills/) can also discover user Skills through its shared directory alias.

For v1, download the new installer once. The old updater looks for the old package name. The new installer checks both old layouts against their recorded baselines or recognized published releases. It rewrites only the matching registry paths and marked routing blocks, verifies the shared package and client entries, then retires the verified old directories. Each old Cache moves to its corresponding new root. If a destination Cache exists the previous one goes under `Cache/qin-codex-skills/`. An occupied backup, edited package or unknown link stops migration. Keep a private copy of custom changes, restore verified files and retry. Review loose Skills and separately managed Marketplace installs in their original managers to avoid duplicate names. Setup leaves unrelated Skills and personal guidance alone.

Open a new session. Try `$code-skill` in Codex, `/qin-ai-skill:code-skill` in Claude Code and request `code-skill` by name in Gemini or Antigravity. Verify the selected entry and one real operation. For optional automatic selection follow [global routing](../../task-analyze-skill/references/global-skill-routing.md#require-routing-across-projects). For another client follow [the adapter guide](../../code-skill/references/skill-host-switch.md#add-another-client).

Only use `--host codex`, `--host claude` or `--host gemini` when deliberately maintaining separate installations. Avoid mixing these commands with shared setup. Remove an independent v2 Claude installation with its scoped installer before linking it.

## Daily checks

Run the installed [updater](../scripts/skill_pack_update.py) with `use` when a grouped Skill is selected for work. Shared clients use one daily record. A separately installed Claude plugin has its own record. Opening a session does not trigger a check.

Skip use-time checks for read-only or no-update tasks. Set `QIN_SKILLS_OFFLINE=1` for offline work. Source checkouts and native plugins leave the grouped installation alone.

## Check and recover

The current installer records a verified baseline. Installation counts as that day's check. See [v1 migration](#install-once-or-upgrade-from-v1) for the one-time rename.

Resolve `<updater>` to `~/.agents/skills/qin-ai-skill/management-skill/scripts/skill_pack_update.py` on Codex and Gemini, or to `~/.claude/skills/qin-ai-skill/skills/management-skill/scripts/skill_pack_update.py` on Claude Code. An update keeps the layout of the installation it runs from. Run `python3 -IB "<updater>" status` to read the last result without checking for updates. Use `py -3` on Windows. The daily record lives in the group's preserved `Cache/skill-updates/`.

- The first eligible use claims the date before contacting `qinbatista/qin-ai-skill` on `master`. Concurrent windows share the claim.
- `current` means the published files match. Differences trigger a verified download even if the version number is unchanged. Replacement requires the previous verified bytes under the install lock. Reopen the selected Skill after `updated`.
- A `failed` or interrupted `started` attempt waits for use on a later day. Inspect local edits before a manual update. The explicit `check` command uses the same daily record.

## Verify and sync a Skill change

Use this sequence for every Qin AI Skill change, whichever host edits it.

1. Edit the owning Skill in the source checkout. Keep one implementation for Codex, Claude Code and Gemini (including Antigravity). Put host differences in the [host switch](../../code-skill/references/skill-host-switch.md). Keep the standalone installer aligned. Preserve existing commands, user files and local edits.
2. Before committing, stage the selected paths and prepare the native package. Run the affected cases with `QIN_SKILL_HOST` set in turn to `codex`, `claude` and `gemini`. Use identical inputs and check the visible result. Exercise the changed behavior and an adjacent case that must stay unchanged. The grouped update tests compare all packaged files with source, load the actual helpers in isolated homes, check the Claude plugin and the shared Gemini registration, and repeat synchronization.
3. Stop on any mismatch. Fix the owner, regenerate the package and repeat. Use the [publisher](../scripts/sync_global_skills.py) with explicit paths for authorized delivery. Its release checks run before the source commit. Revalidate after upstream changes. Read back the full published `master` commit.
4. For an authorized local rollout, use that verified commit from the published checkout. This checks every existing entry and writes the shared payload once, even if today's check already ran.

```sh
python3 -IB management-skill/scripts/skill_pack_update.py sync --commit FULL_MASTER_COMMIT
```

The command verifies one archive against the selected commit and the published inventory. It checks all local copies before replacing any and verifies them again after installation. It preserves Cache and skips absent hosts. Review `not registered` separately. Repeat shared installation to repair a missing registration when authorized. If an installation changes during the operation, inspect each group and repeat with the same verified release after resolving the conflict. Never force replacement of a local edit.

5. In fresh sessions, check discovery, selection and the changed operation where the client is available and authorized. Report the commit, per-host installation and actual client results separately. A host setting tests compatibility only. Mark missing authentication, manual tests and other machines as unverified until checked. Other machines receive the published release on their next eligible use or through the same explicit sync.

## Older registrations

The v1 startup command skips the retired folder once it is gone. The legacy `session` command exits without contacting GitHub or claiming a date. The `registered` field reports whether the old command remains in Codex's hooks file. Only Codex had that registration, so a Claude Code installation reports `false`. To remove that exact registration, run `python3 -IB "<updater>" disable`. This leaves first-use checks and unrelated hooks intact.
