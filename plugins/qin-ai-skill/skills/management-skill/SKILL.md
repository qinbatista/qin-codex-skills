---
name: management-skill
description: "Create and maintain Skills, rules, project AI indexes and root guidance that work on Codex, Claude Code and Gemini across Windows, macOS and Linux. Diagnose Skill selection, packaging and installation issues and handle authorized releases."
---

# Skill Management

Grouped installs run `python3 -IB "scripts/skill_pack_update.py" use` here first unless offline, read-only or updates are disabled. Reopen on `updated`. Continue locally on failure.

Before every change on Codex, Claude Code or Gemini, apply the [host switch](../code-skill/references/skill-host-switch.md#change-every-host-together) and [credential rules](../code-skill/references/credentials.md).

Before writing, apply the [project Cache artifact policy](../workflow-skill/references/project-cache-artifact-policy.md). Keep scratch in the owning Cache from its first write, and source, installations and recovery backups with their owners. Check exact paths and the Git index before committing.

Identify the entry the consumer loads, its editable source and the requested delivery boundary. Resolve the vault through Project Memory and recall only relevant project records.

## Maintain

For every new or changed Skill, rule, hook or helper, in this pack or any project, first apply [the cross-platform writing rule](../code-skill/references/skill-host-switch.md#write-skills-and-rules-for-every-platform). It covers Codex, Claude Code and Gemini on Windows, macOS and Linux.

Treat every shared Skill change as a change for all three hosts. Review Codex, Claude Code and Gemini at design and delivery, even for a single-host request. Run the affected checks once for each `QIN_SKILL_HOST` value. Preserve common behavior and keep host differences in the shared table.

Apply [runtime preflight and recovery](references/runtime-preflight.md) before starting a version-sensitive helper. Use the latest compatible stable runtime, verify required imports and repair authorized missing tools in their actual environment. Check the original operation after recovery.

Compare a request the Skill should handle with a similar request owned elsewhere. Put the distinction in the description. Give the starter prompt a concrete input and observable result. Follow both routes to the consumer. For a stale rule, identify the file the session loads. A Skill release leaves global `AGENTS.md` unchanged. For a [release handoff](../workflow-skill/references/work-handoffs.md#check-the-combined-result), compare the maintained entry, published revision, package and installed copy. Trace the first difference to its owner. If all match, check selection in a fresh session.

### Automatic project AI index

Apply [feature maintenance](references/project-ai-index.md#maintain-feature-routes) to each changed operation. Inspect Git changes at startup, update the affected module and feature as each change lands, then check the complete range from the starting commit. Resolve actual anchors, preventive checks and matching Obsidian evidence before delivery. A request to improve the AI-index mechanism belongs here. Treat other projects as references unless the user asks to change them.

At start/resume and finish, use [the project AI-index function](references/project-ai-index.md) for the current project. Update its index for every project change. Only an explicit change of main project selects a new project. Reference lookups skip prompts and maintenance. Pass `--project-scope reference` if invoking the helper there. Ask for consent before reading rules for and creating a first index. Repair or expand any existing index within editable scope without another creation question.

Use the project-local `skills/ai-index` owner by default. Migrate `.agents/skills/ai-index` safely within authorized scope unless the user selects another location. Keep it out of global installs and plugins. Use `scripts/project_ai_index.py` to validate routes and apply reviewed, source-bound changes.

When inspection or apply reports `compression.status: due`, run [AI Index Compression](references/project-ai-index.md#ai-index-compression) inline. Review flagged guidance and matching Obsidian scopes before edits and recheck before delivery.

For every local code edit, including tests, use [code navigation](references/project-ai-index.md#code-navigation) by module, exact file and reviewed method or key line, with scoped memory and necessary relationships. Keep stable targets current and selected excerpts bounded. Store history in Project Memory. Follow Code for method boundaries and extraction.

For the current editable project, read `cache/README.md` and optional `owners.json` at startup and finish. After native cleanup, run `project_ai_index.py cache --project-root ROOT --apply` to replace the bounded, ignored `cache/current.json` inventory with current entries only. `inspect` and `check` report stale state without writing. Reference and explicit read-only work skip writes.

### Authoring rules

Write every new or revised passage in English, including project documentation, Skills, `AGENTS.md`, AI-index prose and metadata, and [durable memory](../project-memory-skill/SKILL.md). This applies in any team, source, template or conversation language. Review before saving or delivering. Preserve exact identifiers, paths, commands and quotations where fidelity requires them.

Keep essential routing, judgment and acceptance in the entry. Link conditional procedures to one owner. Remove code restatements and duplicates. Replace a mechanical rule with a type, lint or test after seeing it reject a violation. Compare one general instruction at a time on matched tasks, preserving required formats, permissions, evidence and failure handling. Use [blinded ablation](../optimization-skill/references/agent-text-ablation.md) for empirical pruning.

Use existing local tools for deterministic transformations, validation, file handling and repeated operations. Describe invocation, inputs, outputs and failures in the Skill. Keep mechanics with their code owner and add helpers only for demonstrated reuse. Pass run inputs, adapters and changing state as data from the [project Cache task directory](../workflow-skill/references/project-cache-artifact-policy.md). Store durable knowledge in project memory and keep source, configuration and deliverables with their owners.

Revise global or domain Skills for explicitly requested durable changes or authorized reusable defect repairs. Keep corrections narrow and remove superseded rules. Maintain the current project's index after each project change and root guidance as needed. Installation and publication follow their own authorization.

Preserve unrelated edits, installed Skills and private history. Verify changed behavior and fix failures in the active task. Ending handles memory and [Workflow's resource audit](../workflow-skill/references/ending-resource-audit.md). Complete publication checks and code repair in the active task.

### Promote rules without multiplying owners

For a cross-project audit, group checkouts by verified repository and revision. Review local differences separately. Promote a rule only with evidence from distinct consumers or an explicit global preference. Keep product identifiers, configuration values, provider settings, incidents and acceptance records with their project owners.

Extend an existing Skill or focused reference first. Code owns state, lifecycle and side effects. Verify owns acceptance evidence. Workflow owns coordination, Git, browser surfaces and resources. Project Memory owns durable knowledge. Link to the owner and add only local constraints. Remove copied procedures when consolidating. Keep one source definition across installations and add project adapters only for real domain contracts.

Check helpers, installers, validators and tests for superseded behavior. Update cases by purpose, preserve distinct compatibility coverage and verify the actual operation before claiming the fix prevents recurrence.

## Install

Grouped installs [check on first use](references/skill-pack-updates.md). Starting or resuming Codex leaves unused packs alone. Use the updater's `disable` command to remove an obsolete session hook on request.

This installer manages only Qin AI Skill. Use the latest [standalone installer](scripts/install_skill_pack.py) for [installation and v1 migration](references/skill-pack-updates.md#install-once-or-upgrade-from-v1). One `install qin-ai-skill` reads the published master archive, puts all eight Skills in `~/.agents/skills/qin-ai-skill/`, links the Claude Code plugin and registers the same group for Gemini and Antigravity. Use `update qin-codex-skills` once for a previous grouped installation. Preserve unknown files and resolve conflicts before removing old copies.

Run `update qin-ai-skill` or `uninstall qin-ai-skill` for the shared installation. All three clients see the change. Cache stays with its owner, including independent Git checkouts and user data. Resolve helpers relative to the loaded Skill or its siblings. Reserve `--host` for explicitly isolated installations.

Use `~/.agents/skills` for standalone user Skills. Resolve `CODEX_HOME` (default `~/.codex`) for configuration, global `AGENTS.md`, plugins and system resources. On Claude Code or Gemini, take these three from the [host switch](../code-skill/references/skill-host-switch.md#values-that-differ). Preserve `.system`, plugin resources and unique content. Verify the destination before retiring an authorized legacy copy.

Apply the [directory repair workflow](references/skill-directory-repair.md) to encountered old roots, duplicates and stale paths within scope. Correct source and installation together using the repair helper. Keep project Skills in their single declared owner, visible `skills/` or existing `.agents/skills`. Report conflicts and permission failures. Limit discovery to affected owners.

For explicitly requested legacy loose-Skill installation, run `scripts/sync_global_skills.py deploy --source-dir ROOT --skills-dir TARGET` from the source checkout. It locks the target, backs up, replaces exact managed targets and restores on failure, preserving user AGENTS and unrelated Skills. It reports vault status via `--existing-only` and treats existing `task-analyze-skill/local/` as recovery inputs. The release gate applies to publication. Report source, installation and publication outcomes separately.

Use Workflow's `task_artifact_scope` for installer, candidate and regression runs, closing owned files and registration on success or failure. Preserve borrowed runs and bind release subprocesses to the candidate project's Cache. Isolate live probe profiles and output in their own registered owner. Report the exact cleanup failure path and reason alongside the original error or timeout.

Skills load on demand. Change always-loaded global guidance only on explicit request through `install-global-agents`, which keeps a persistent backup and restore command. It writes the running host's file: `AGENTS.md` on Codex, `CLAUDE.md` on Claude Code or `GEMINI.md` on Gemini. Put `--host NAME` before the command to select another host.

- For requested default activation, follow [cross-project routing](../task-analyze-skill/references/global-skill-routing.md#require-routing-across-projects). Use `--routing-only` on each requested host and verify the installed guide, preserving existing instructions.
- For the mandatory AI-index startup entry, use `install-global-agents --source-dir ROOT --startup-only` to replace only the marked startup block. Verify in a fresh Codex session because existing sessions may retain prior instructions.
- For Ending/closeout repair, use `install-global-agents --source-dir ROOT --closeout-only` to replace the marked block or one recognized legacy Ending paragraph. Preserve unrelated guidance and memory routing. Stop on ambiguous markers or conflicting copies. Follow Project Memory's inline closure and keep chat lifecycle user-managed.

Ordinary official-root deployments report stale, missing or shadowed activation without changing user guidance. Report startup and closeout activation separately.

On Windows, inherit destination Skill root permissions before restoring private local state. On permission failure, stop and restore previous targets. Preserve private state, unrelated Skills and destination access policy.

## Publish

For Qin AI Skill changes, [verify and sync the same release across hosts](references/skill-pack-updates.md#verify-and-sync-a-skill-change). Test all three host settings and both installation layouts locally before committing. Check each installed consumer after delivery. Keep real client evidence separate from local compatibility tests.

Publish only when authorized. The `push` command validates the exact candidate and isolated installation before maintained-source writes, staging, commit or push. Use the current capability catalog and real check results. Retire obsolete tests when the user changes the behavior they cover.

Select exact task files with repeated `--include-path`, including generated READMEs when templates change. Select known task commits, including recovery commits, with repeated `--include-commit` full hashes. Use the configured upstream and read back its exact remote ref. Fast-forward upstream-only changes and rebase only unpublished local commits with `--no-rebase-merges`. Preserve unselected work and index entries. Report missing upstream or unresolved integration with the local commit and recovery state.

Keep source portable and free of private history, machine paths and secrets. After readback, release disposable support under the [resource lifecycle](../workflow-skill/references/task-resource-lifecycle.md). Hand off final deliverables and minimum recovery state first, and preserve review/reuse resources until references are rebound. Keep clean-clone tests in each Skill's non-runtime `tests/`, retire duplicates and obsolete cases, and follow the [test placement policy](../workflow-skill/references/project-cache-artifact-policy.md) for other harnesses.
