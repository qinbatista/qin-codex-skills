---
name: optimization-skill
description: "Optimize code and workflows, audit agent instructions and Skills, or plan repeatable local checks. Compare matched workloads and use blinded ablation for empirical text pruning."
---

# Optimization Skill

Grouped installs run `python3 -IB "../management-skill/scripts/skill_pack_update.py" use` here first unless offline, read-only or updates are disabled. Reopen on `updated`. Continue locally on failure.

Before every change on Codex, Claude Code or Gemini, apply the [host switch](../code-skill/references/skill-host-switch.md#change-every-host-together) and [credential rules](../code-skill/references/credentials.md).

Keep benchmarks, fixtures, reports and tool caches in their isolated owner from the first write under the [project Cache artifact policy](../workflow-skill/references/project-cache-artifact-policy.md).

## Scope

Identify the requested gain, baseline and behavior to preserve. Use current evidence and scoped [project memory](../project-memory-skill/SKILL.md). Store only explicitly global preferences globally.

## Run repeatable work locally

For repeatable tests, diagnostics or other multi-step work with explicit inputs and checkable results, prefer one local command using an existing runner, CLI or script. Add a small parameterized helper in the owning project or Skill only when authorized and justified by reuse. Keep one-run adapters in task Cache.

Document the command, inputs, output and failure signal. Run it here with a representative input to verify the output and any failure behavior material to acceptance. For a routing change, replay the same requests against both versions. Check missed matches, unintended matches and whether the selected instructions reach the right consumer.

## Workflow

1. Identify the owner, output and behavior to preserve, including order, side effects, cancellation, failures and public contracts. Capture a representative baseline for performance or preservation claims.
2. Make the smallest useful authorized change. Apply applicable code or prompt rules, [local execution](#run-repeatable-work-locally) and [Management's authoring rules](../management-skill/SKILL.md#authoring-rules) for Skill revisions.
3. Verify here with identical inputs and the smallest real comparison or readback. Use independent review when useful for complex or high-risk changes. Whole-project startup or builds require a request.
4. Report verified results, measured gains and limits. Use [Project Memory's inline closeout](../project-memory-skill/SKILL.md#inline-guidance-memory-and-resource-closure) and [Workflow's resource audit](../workflow-skill/references/ending-resource-audit.md) for memory and resources. Finish testing, repair and measurement in the active task.

Use `scripts/skill_optimizer.py scan <skills-root>` to list direct entries. Run `audit <skill-path>` for review hints and `verify <skill-path>` for links and script checks. The `<skill>/` prefix names the entry directory. Verify Python in memory and bind AppleScript compiler scratch to the current project's `Cache/temp-*`.

## Audit and ablate agent-facing text

For Skills, `AGENTS.md` and other agent guidance, follow the [audit and blinded ablation protocol](references/agent-text-ablation.md).

1. Run `scripts/agent_text_eval.py inventory <repo-root>`. Compare source, package and active entry. Check each trigger, its nearest competing request and the result a consumer can observe.
2. Try one broad instruction at a time on the same tasks and settings. Remove duplication and code restatements. Replace a mechanical rule only after its check rejects a violation. Preserve project conventions, permission boundaries and required output formats.
3. For empirical pruning with authorized model costs, pre-register the rule, run three or more isolated trials per condition, audit transcripts, blind results and score with independent judgment. Report untested behavior separately. A smaller file alone proves only a size change.

## Verification and measurement

For a [benchmark handoff](../workflow-skill/references/work-handoffs.md#check-the-combined-result), bind baseline and candidate to the same input, environment and correctness check. If only the candidate used a warm cache, repeat under matched conditions. Report a missed budget with both values and units. Keep the original threshold unless the user changes it.

Compare outputs and the relevant behavior, including order, side effects, errors and cancellation. For parallel changes, preserve deterministic collection and isolated writes, and measure elapsed time on the critical path.

- Use comparable inputs, scope, configuration, and acceptance criteria.
- Report end-to-end time and resource use, including retry overhead. Use component timings to explain those totals.
- Count cached input and reasoning output separately without double-counting.
- Support stable speed or cost claims with repeated, preferably alternating trials that pass acceptance. Measure text size, token use and runtime separately.
- State any missing comparison or independent verification. Avoid starting unrelated infrastructure to fill an evidence gap.

## Guardrails

Preserve untested judgment calls and unrelated behavior. Publish only when authorized.
