---
name: task-analyze-skill
description: "Scope, resume and close project tasks. Show a linked folder tree with action emojis before every project edit. Identify the requested outcome, constraints and acceptance evidence, then carry authorized actions through delivery. Own chat naming and final Skill and memory reporting."
---

# Task Analyze

Grouped installs run `python3 -IB "../management-skill/scripts/skill_pack_update.py" use` here first unless offline, read-only or updates are disabled. Reopen on `updated`. Continue locally on failure.

Before every change on Codex, Claude Code or Gemini, apply the [host switch](../code-skill/references/skill-host-switch.md#change-every-host-together) and [credential rules](../code-skill/references/credentials.md).

Read the request and [matching Qin Skills](references/global-skill-routing.md). Apply required startup and source-owner gates before project discovery or scoped memory recall.

Run [automatic project AI index](../management-skill/references/project-ai-index.md) at start/resume and finish for the current project only. Reference lookups skip its gate and maintenance. Only an explicit change of main project changes the scope. Ask for consent only before first bootstrap. Repair or expand existing indexes automatically within editable scope. For every project change, update and read back related index guidance or metadata before delivery. Reconcile concise root `AGENTS.md` when needed and check for remaining guidance changes in this chat.

When inspection reports `compression.status: due`, follow [AI Index Compression](../management-skill/references/project-ai-index.md#ai-index-compression), including exact-owner Obsidian review. Recheck after edits and before delivery. In explicit read-only scope, report flagged files only.

## Complete action requests

Before a version-sensitive step, follow [runtime preflight and recovery](../management-skill/references/runtime-preflight.md). Check the host, required software, packages and native libraries. Resolve routine compatibility failures and verify the actual operation. Prefer the newest compatible stable release within project constraints.

For an existing index, follow [feature maintenance](../management-skill/references/project-ai-index.md#maintain-feature-routes) at start, each coherent change and finish. Keep the starting commit for the end comparison. Distinguish improving the shared index system from updating individual project indexes.

Distinguish a question, a review and a requested change. “Is this feasible?” calls for an assessment. “If it is feasible, implement it” includes the change and verification. Before a [handoff](../workflow-skill/references/work-handoffs.md#define-one-assignment), carry forward the user's exclusions and identify the observation that would prove each requested result.

State the concrete final result, what will prove it, and any required delivery before detailed execution. Say whether it is feasible given the known prerequisites. Include steps, qualitative difficulty, known models and real dependencies. Keep simple briefs to one sentence. For changes in a Git repository, open with Workflow's [branch notice](../workflow-skill/SKILL.md#git-working-modes), then [announce edit paths](#announce-edit-paths) before writing. Name each parallel branch and where it joins. Say "inherited" or "model ID not exposed" when appropriate.

For repeatable work, choose a [local check](../optimization-skill/SKILL.md#run-repeatable-work-locally) with fixed inputs and an observable pass condition. For open-ended work, use the requested quality criteria and any stated time or cost limit.

An action request authorizes its necessary in-scope steps. Carry out every technically viable step within that authority. Use evidence and reasonable reversible assumptions to resolve routine choices without asking. Ask only for indispensable input, a decision only the user can make, or required authorization. When a follow-up narrows scope, remove excluded targets from pending reads, edits and delivery. Keep the original goal for the rest. Ask for the exact dependency once and continue independent work while waiting.

After a failure, diagnose the cause, repair it within scope, and retry the affected step or use another authorized approach. Use [Workflow's ready-work policy](../workflow-skill/SKILL.md#keep-work-moving) for external dependencies. Take the next useful action after failed attempts, unverified outcomes and expired check budgets. Share verified milestones and material changes. Never use an interim update to list unfinished work or hand back a step you can perform.

Before ending, check every requested outcome against actual evidence, including verification and delivery. Continue on every unmet requirement that still has a viable authorized path. End after verified completion, a user stop, or when relevant attempts or authoritative evidence show no further useful authorized work. Lead with verified results. State a blocker's exact cause and minimum external change needed. Keep the acceptance criteria unless the user changes them. Report only supported results.

## Announce edit paths

For every project update, including a one-file fix, documentation, assets, configuration and generated deliverables, send a user-visible folder tree in the user's language **before the first edit**. Inspect paths read-only first. Announce the plan before creating, changing, moving, renaming or deleting project content, including through a generator or a delegated writer. Skip the tree for read-only requests.

1. Start with the user's explicit path, then the project's path rules in its instructions, index, configuration or path map. A bare filename specifies only a name. “Standalone” describes the file's role. Neither selects the project root.
2. When the directory is unspecified, search the actual source tree for the feature and comparable files before selecting a path. A root listing or missing guide is insufficient. Reuse the existing module that owns the behavior. Follow its siblings' names and layout. Choose a small new subfolder only when the responsibility needs its own home. Use the root only for root-owned work. Name the local precedent in one short phrase. For example, place a new billing tax file beside the invoice files. Keep disposable Cache and tool paths out of the tree.
3. Put clickable links to the project root and affected files or folders above the tree. Use each real absolute path as the link target. For a new path, link the nearest existing parent and show the planned child in the tree. Where links are unavailable, print copyable paths.
4. Show the tree directly in chat in a fenced text block. Use 📦 for the root and 📂 for grouping. Show only affected branches. For each file or cohesive group, pair an emoji with a short action and purpose. Make it clear what to create, edit, move or delete. Use ➕ Add, ✏️ Edit, 🗑️ Delete, ➡️ Move, 🏷️ Rename and 🔄 Regenerate. Show both paths with → for moves and renames. Keep every deletion explicit. Use 🧪 for checks, alongside the file action when editing tests.

```text
📦 shop/
├─ 📂 orders/
│  ├─ ✏️ Edit invoice.py — apply the rounding rule
│  └─ ➕ Add totals.py — share the calculation
└─ 🧪 ✏️ Edit tests/test_invoice.py — cover half cents
```

Keep a small change to a link and a compact tree. Proceed without waiting for approval when authorized. On resume, confirm the plan still applies. Before touching a new destination or changing an action, show the affected branch again with the reason. A plan grants no additional authority.

## Mandatory visible Skill reporting

Record each exact Skill name actually used, the step or action and the reason in task context. Count Skills you read and applied. Delegated branches return the same details internally. Give one combined inventory in the final response, including partial, failed or paused outcomes. Identify planned but unused, missing or unreadable Skills separately. If none applied, report `Skills: none` and why. Check for omissions and report outward actions and results without private chain-of-thought.

In the same final response, include **Memory used**. For each distinct entry that informed work, give project → module → file → function or symbol as available, the recall identifier and the decision or action it supported. Preserve this record across compaction and authorized branches under [Project Memory's evidence rules](../project-memory-skill/references/project-knowledge.md#report-memory-used). If none informed work, report `Memory used: none` and the reason.

## Correct task names

Automatic naming is available once per chat. A creation title, user-chosen title or confirmed earlier rename uses that allowance. Inspect the exact chat's native title, creation context and history. Rely on its creation or rename receipt and readback. Preserve the current title unless first naming is demonstrably pending.

Use the shortest clear noun phrase for the main module, system, component or file, usually one to four words, such as `WeatherManager`, `Pantone Helper` or `BOM System`. Prefer exact identifiers. Add a qualifier only to distinguish the target. Omit actions, status, steps and request descriptions.

When first naming is pending and the target is clear, use the title tool and read back the result. Keep the first confirmed thread ID and title only in this chat's native receipt/history and carry that state across compaction. Read an uncertain result before retrying. Change a locked title only when the user explicitly requests a rename of this exact chat. Keep the original first-name record in that case. Report unavailable title control.

Resolve unambiguous spelling errors in function, feature or task names from authoritative source or context. Use the verified name in titles, plans, updates, labels and results. Clarify only ambiguous targets. Preserve literal quotations, data, proper names and exact identifiers. Show original spelling only for an exact reference or diagnostic.

## Carry out the task

Run [Workflow's cleanup checkpoint](../workflow-skill/references/task-resource-lifecycle.md#task-transition-cleanup-checkpoint) before each request or work unit, at delivery and finish. Reclaim confirmed disposable completed or obsolete support. Check registered abandoned runs and repair in-scope Cache naming violations.

Before implementation, make [Workflow's unit cleanup plan](../workflow-skill/references/project-cache-artifact-policy.md#plan-before-producing-files). Keep support in project Cache from its first write under the [project Cache artifact policy](../workflow-skill/references/project-cache-artifact-policy.md), including delegated output and tool caches. [Release task resources](../workflow-skill/references/task-resource-lifecycle.md#clean-up-each-step) when each step finishes and verify final cleanup before reporting the task complete.

Before any repository edit, choose the [Git working mode](../workflow-skill/SKILL.md#git-working-modes), resolve the leftovers it reports and open with its two-line branch notice. Select [the project's delivery policy](../workflow-skill/SKILL.md#git-branch-ownership). Finish with no uncommitted file, unpushed commit or merged branch left behind. Apply [linear updates](../workflow-skill/SKILL.md#linear-local-updates) to merges, pulls and pushes. Follow [immediate commit and push](../workflow-skill/SKILL.md#immediate-commit-and-push) for each saved unit without a separate delivery request. Check for unpushed task commits at start, resume and finish, even on a clean tree. Verify the remote tip or report the pending commit and blocker. Honor explicit read-only, hold, local-only and no-push scope.

Start independent work promptly and join it only when needed. Use [Monitor Mode](../workflow-skill/SKILL.md#monitor-mode) for supervision or repeated verification, with worker selection by module ownership and authorization.

[Verify](../verify-skill/SKILL.md) consequential changes here at the smallest real boundary. For every identifiable project task, including questions and investigations, complete [inline project guidance, memory and resource closure](../project-memory-skill/SKILL.md#inline-guidance-memory-and-resource-closure) in this chat. Honor explicit read-only, no-delete and hold limits and first-index consent. Read back each outcome independently and record actual skips or pending causes. Preserve active work and user review/reuse.
