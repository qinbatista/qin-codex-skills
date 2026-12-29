# Skill host switch

The eight Skills are the same files on Codex, Claude Code and Gemini, which covers Gemini CLI and Antigravity. Their text names Codex. On another host, read "Codex" as the running host and take each host-specific value from that host's column below. Every rule, helper, output and report that this page does not list is identical on all three hosts.

## Select the host

[skill_host.py](../scripts/skill_host.py) owns the table. It selects one row in this order:

1. `QIN_SKILL_HOST` set to `codex`, `claude` or `gemini`.
2. The host home that contains the running script. When a helper import follows a shared link, keep the launch path if it belongs to that same pack.
3. A host marker in the environment: `CLAUDECODE` for Claude Code or `GEMINI_CLI` for Gemini.
4. Codex.

From the Skills root, `python3 -IB code-skill/scripts/skill_host.py` prints the selected row and `--host NAME` prints another one. Helpers that write a host location accept the same `--host` option. The installer carries its own copy of the installation rows because it also runs before any Skill is installed.

## Values that differ

| Item | Codex | Claude Code | Gemini |
| --- | --- | --- | --- |
| Configuration home | `CODEX_HOME`, default `~/.codex` | `CLAUDE_CONFIG_DIR`, default `~/.claude` | `~/.gemini`. `GEMINI_CLI_HOME` names its parent folder |
| User Skills root | `~/.agents/skills` | `~/.claude/skills` | `~/.agents/skills` |
| Installed pack | `<root>/qin-ai-skill/<skill>/` | `<root>/qin-ai-skill/skills/<skill>/`, loaded as one plugin through the generated `.claude-plugin/plugin.json` | The Codex folder, listed in `~/.gemini/config/skills.json` |
| Project Skills the host discovers | `.agents/skills` | `.claude/skills` | `.agents/skills` |
| Global guidance file | `AGENTS.md`. A non-empty `AGENTS.override.md` shadows it | `CLAUDE.md` | `GEMINI.md` |
| Project root guidance | `AGENTS.md` | `AGENTS.md`. A project `CLAUDE.md` imports it with `@AGENTS.md` | `AGENTS.md`. Gemini CLI reads it once `context.fileName` lists it |
| Routing required in every project | Global `AGENTS.md` or `developer_instructions` in `config.toml` | The same paragraph in global `CLAUDE.md` | The same paragraph in global `GEMINI.md` |
| Explicit Skill call | `$code-skill`, or `$qin-ai-skill:code-skill` for the plugin | `/qin-ai-skill:code-skill` | Name the Skill in the request |
| Session identifier | `CODEX_THREAD_ID` or `CODEX_SESSION_ID` | `CLAUDE_CODE_SESSION_ID` | `GEMINI_SESSION_ID` |
| Built-in browser | Codex or ChatGPT built-in browser | Browser pane of the Claude desktop app | Antigravity browser agent |
| Project and chat inventory | Codex task tools such as `list_projects` and `list_threads` | Session tools of the Claude app | Conversation tools of the Gemini app |
| Isolated evaluation run | `codex exec` with `--ignore-user-config --ignore-rules` | `claude -p --bare --no-session-persistence` | `gemini -p`, or `agy -p` for Antigravity |
| Earlier user Skills root | `$CODEX_HOME/skills` | None | None |
| Retired session hook | `hooks.json` in the Codex home | None | None |

When the running host lacks one of these tools, apply the rule the Skill already gives for an unavailable tool: record the limit and report the step as pending.

## Names that stay the same

The pack keeps one name for each of its own identifiers on every host:

- The pack name `qin-ai-skill` and the memory owner `Global Codex Skills`.
- The environment variables `CODEX_PROJECT_CACHE_ROOT`, `CODEX_OBSIDIAN_VAULT`, `CODEX_TASK_NAME` and `CODEX_TASK_GROUP`.
- The `.codex-task-resource-*.json` ledgers, `codex/<task>` branch names and the marker comments in generated files.
- The wording of helper messages.

## Rules that cover every host

These rules protect all three hosts at once, whichever one is running:

- Task Cache and final outputs stay outside every host's storage: `.codex`, `.agents`, `.claude` and `.gemini`.
- The memory vault stays outside every host home.
- Whole-computer Cache discovery skips those folders.
- Task scope accepts any host's session identifier.
- Ablation audits treat every host's user configuration as out of condition.

## Add another client

[Install the shared pack once](../../management-skill/references/skill-pack-updates.md#install-once-or-upgrade-from-v1). For a client that reads Agent Skills, register the shared root or point its supported discovery path at the eight Skill folders. Keep relative references intact and confirm that the client follows directory links. Select one Skill in a fresh session and verify the resolved `SKILL.md`. A client that cannot load this layout needs an adapter.

For native support, define a row in [skill_host.py](../scripts/skill_host.py) for discovery, configuration, session detection and tool differences. Mirror the installation fields in [the standalone installer](../../management-skill/scripts/install_skill_pack.py). Add registration, migration, removal, sync status and isolated-home tests. Keep one source for Skill behavior. Extend the release host matrix and check fresh discovery, an update, local edits and safe removal on every affected client before advertising support.

## Write Skills and rules for every platform

Every new or changed Skill, rule, guidance file, hook, command, plugin and helper must work on Codex, Claude Code and Gemini (including Antigravity) and on Windows, macOS and Linux. This holds in every pack and project without a reminder. Writing it from one agent or one computer never limits it to that platform. Accept a limit only when the user asks for one or the tool itself exists on one system, such as Xcode. State the limit in the description and make other platforms stop with a clear message.

Before writing, list everything that depends on the agent or the operating system. Then cover each part:

- **One source.** Keep one `SKILL.md` with `name` and `description` frontmatter and relative links. Let every agent find it. Codex and Gemini read a project's `.agents/skills` and Claude Code reads `.claude/skills`. Link the second folder to the source. Where links need extra rights, as on Windows, use a generated copy and a check that both match.
- **Agent features.** State the result first. For hooks, slash commands, subagents, browser tools, session variables and guidance files, give each agent's equivalent from [the table](#values-that-differ). Where an agent has none, give a script or instruction that reaches the same result.
- **Operating systems.** Write helpers as one Python entry point under the [portability rules](skill-platform-compatibility.md). Give commands for `python3` on macOS and Linux and `py -3` on Windows. Handle path separators, spaces, name case, line endings, UTF-8 output, links and process calls wherever the work touches them.
- **Check.** Run [the platform check](skill-platform-compatibility.md#check-a-new-skill) and the Skill's tests once per `QIN_SKILL_HOST` value. Run the real operation on the current system. Name every agent and system that was not actually run as untested.

## Change every host together

Apply this check by default before and after every change, including from Codex. Consider Codex, Claude Code and Gemini separately, and Windows, macOS and Linux wherever files, commands or processes are involved. Check discovery, paths, configuration, commands, equivalent results and [credential handling](credentials.md). Never require a host name in the request.

For ordinary projects use the active host's tools and preserve all three ways of working. Check only applicable integrations. For changes to shared Skills, their documentation, helpers, tests, templates or packaging, finish the change for all three:

- Add a path, setting or tool that differs as one value in every row of `HOSTS`, then read it from there. Mirror it in the installer's rows and in the table above.
- Run the affected tests once per host by setting `QIN_SKILL_HOST` to `codex`, `claude` and `gemini`.
- The host guard test in Code's source tests fails when the rows differ in shape, a Skill entry drops this page or a script names a host location outside the owner.
- Follow [local verification and release synchronization](../../management-skill/references/skill-pack-updates.md#verify-and-sync-a-skill-change) before committing and after publishing. Test the same candidate on all hosts. Reopen changed Skills in fresh sessions after installation.

Helpers that read Codex's own files do the same work from any host and need a Codex home to act on. They are the auth profile tools, the Codex SQLite reader and the repair of the earlier user Skills root.
