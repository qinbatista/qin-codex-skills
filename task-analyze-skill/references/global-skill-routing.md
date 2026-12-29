# Qin global Skill routing

Apply the current project's startup and source-owner rules first. Select by the requested work and actual project context. Open the matched installed `SKILL.md` before the corresponding work, including when the user does not name a Skill. A Skill name or description alone does not load its workflow.

Before **every change**, including configuration, documentation and generated files, [show the user the edit tree](../SKILL.md#announce-edit-paths) with clickable paths and action emojis. Apply the [three-host check](../../code-skill/references/skill-host-switch.md#change-every-host-together) and [credential rules](../../code-skill/references/credentials.md). Write every Skill, rule, hook and helper [for every platform](../../code-skill/references/skill-host-switch.md#write-skills-and-rules-for-every-platform): Codex, Claude Code and Gemini on Windows, macOS and Linux. Keep all keys in a private, ignored `.env`. Open Workflow before editing any Git repository. Choose its [Git working mode](../../workflow-skill/SKILL.md#git-working-modes), tell the user the branch and the change in two emoji lines, push every saved unit and finish with no leftover file or branch. Open Code for credential use on any platform. This applies without an explicit Skill request.

Follow the links relative to this guide so the Skills come from the same installation. For explicit invocation, use the name Codex lists, such as `$code-skill` for the grouped install or `$qin-ai-skill:code-skill` for the plugin. Claude Code lists `/qin-ai-skill:code-skill`. On Gemini, name the Skill in the request. If an optional pack is absent, report that entry as unavailable and use the applicable project workflow.

| Work | Required entry |
| --- | --- |
| Start, scope, resume or close project work | [Task Analyze](../SKILL.md) |
| Edit any Git repository, choose its branch mode, immediately commit and push scoped changes, pull, merge, rebase, coordinate work, wait for results or clean up resources | [Workflow](../../workflow-skill/SKILL.md) |
| Diagnose, implement, refactor or review code, including Python and code that constructs a prompt | [Code](../../code-skill/SKILL.md) |
| Design or test reusable instructions, input authority and output formats for a prompt | [Prompt](../../prompt-skill/SKILL.md) |
| Reproduce a finding, select evidence or check behavior at the actual consumer | [Verify](../../verify-skill/SKILL.md) |
| Plan repeatable local work, optimize code or workflows, or audit and ablate unstructured agent-facing text | [Optimization](../../optimization-skill/SKILL.md) |
| Recall or maintain project knowledge in Obsidian | [Project Memory](../../project-memory-skill/SKILL.md) |
| Create or change a Skill, rule or hook, or maintain Skill selection, packaging, installation, publication or project AI indexes | [Skill Management](../../management-skill/SKILL.md) |

For mixed work, follow the requested result. A review stops at supported findings unless the user asks for changes. For a prompt embedded in code, check the instructions with Prompt, interpolation with Code and the parsed result with Verify. Use [independent assignments](../../workflow-skill/references/work-handoffs.md) only where the work can be separated.

For language, platform or feature-specific work, also match the descriptions of other installed Skills. When a matching pack supplies its own `*/references/global-skill-routing.md`, read it and open the entries it selects. Otherwise open the matching Skill directly. Code supplies the shared writing rules and Verify the evidence standards.

## Require routing across projects

For a grouped installation and an explicit request for default routing, run `python -B management-skill/scripts/sync_global_skills.py --host HOST install-global-agents --source-dir ROOT --routing-only` from the pack for each selected host. Use `codex`, `claude` or `gemini` and the loaded pack root containing the eight Skills. This preserves unrelated guidance and installs only the marked rule in the host's global guidance file. Check the resolved route and any shadowing override. Setup adds no new routing by default. A v1 upgrade retargets existing marked blocks. Shared uninstall removes only the managed block.

For manual setup use one of the following alternatives. The example below assumes the grouped user installation. For a plugin-only setup, replace the instruction to read the fixed path with an instruction to open the routing guide linked from the installed `$qin-ai-skill:task-analyze-skill`.

Set `developer_instructions` in the Codex user `config.toml` under `CODEX_HOME` (default `~/.codex`). Append the paragraph to the existing value when that key is already present. [Codex configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference)

```toml
developer_instructions = """
For tasks involving Qin's project workflow, code, prompts, verification, optimization, project memory, Skill management or another installed Qin Skill, follow the applicable project's startup and source-owner rules. Read ~/.agents/skills/qin-ai-skill/task-analyze-skill/references/global-skill-routing.md and open every matching installed SKILL.md before the corresponding work, even if the user does not name a Skill.
"""
```

On another host, put the same paragraph where that host loads user instructions and name that host's installed path.

- Codex: `developer_instructions` in `config.toml`, with the path above.
- Claude Code: global `CLAUDE.md` under `CLAUDE_CONFIG_DIR` (default `~/.claude`), with `~/.claude/skills/qin-ai-skill/skills/task-analyze-skill/references/global-skill-routing.md`.
- Gemini: global `GEMINI.md` in `~/.gemini`, with the Codex path.

Verify in a fresh session with an ordinary task and check that it opens the installed Skill. Remove the routing paragraph from the user setting when uninstalling the pack.
