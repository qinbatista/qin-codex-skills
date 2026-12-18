---
name: optimization-skill
description: "Optimize code and workflows, audit agent instructions and Skills, or plan repeatable local checks. Compare matched workloads and use blinded ablation for empirical text pruning."
---

# Optimization Skill

Grouped installs run `python3 -IB "../management-skill/scripts/skill_pack_update.py" use` here first unless offline, read-only or updates are disabled. Reopen on `updated`. Continue locally on failure.

Keep benchmarks, fixtures, reports and tool caches in their isolated owner from the first write under the [project Cache artifact policy](../workflow-skill/references/project-cache-artifact-policy.md).

## Scope

Optimize only the requested code, prompt, Skill or process. Briefly state the intended improvement and steps before detailed execution. Recall scoped [project memory](../project-memory-skill/SKILL.md) when available and prefer current evidence. Store preferences globally only when the user makes them global.

## Run repeatable work locally

For repeatable tests, diagnostics or other multi-step work with explicit inputs and checkable results, prefer one local command using an existing runner, CLI or script. Add a small parameterized helper in the owning project or Skill only when authorized and justified by reuse. Keep one-run adapters in task Cache.

Document the command, inputs, output and failure signal. Run it here with a representative input to verify the output and any failure behavior material to acceptance. For a routing change, replay the same requests against both versions. Check missed matches, unintended matches and whether the selected instructions reach the right consumer.

## Workflow

1. Identify the owner, output and behavior to preserve, including order, side effects, cancellation, failures and public contracts. Capture a representative baseline for performance or preservation claims.
2. Make the smallest useful authorized change. Apply applicable code or prompt rules, [local execution](#run-repeatable-work-locally) and [Management's authoring rules](../management-skill/SKILL.md#authoring-rules) for Skill revisions.
3. Verify here with identical inputs and the smallest real comparison or readback. Use independent review when useful for complex or high-risk changes. Whole-project startup or builds require a request.
4. Report verified results, measured gains and limits. Use [Project Memory's inline closeout](../project-memory-skill/SKILL.md#inline-guidance-memory-and-resource-closure) and [Workflow's resource audit](../workflow-skill/references/ending-resource-audit.md) for memory and resources. Finish testing, repair and measurement in the active task.

For Skill reviews, `scripts/skill_optimizer.py` optionally lists Skills with `scan <skills-root>`, flags reference or repetition issues and local tool candidates with `audit <skill-path>`, and checks references and scripts with `verify <skill-path>`. Python syntax checks run in memory. macOS AppleScript compilation fails unless `TMPDIR`, `TEMP` or `TMP` points inside the current project's `Cache/temp-*` run.

## Audit and ablate agent-facing text

When asked to audit, shrink, or prove the value of `AGENTS.md`, Skills, `.cursor/rules`, or architecture/spec docs, follow [agent-text audit and blinded ablation](references/agent-text-ablation.md) with `scripts/agent_text_eval.py`:

1. Run `agent_text_eval.py inventory <repo-root>` to measure exact byte sizes, broken links, and duplicate rules, then classify every claim as restating code/types (delete), mechanically enforceable (convert to types, lints, CI, or tests first, then delete prose), or irreducible judgment call (candidate to keep only if concise).
2. Enforce first and delete dead or now-enforced prose before running any ablation.
3. For remaining non-trivial instructions or Skills (with external-cost authorization for live LLM runs), pre-register a prune rule, prepare clean isolated commits (`prepare-conditions`) differing only in agent-facing text (full vs domain-only vs minimal root), run at least 3 isolated replicates per condition with global config/Skills disabled, audit transcripts for unopened docs and leaks (`audit-transcript`), blind diffs and artifacts (`blind`), and grade with automated probes plus a separate judge model.
4. Score with `scorecard`, report never-opened docs and where text helped or hurt, delete text failing the pre-registered prune rule within authorized scope, and convert recurring failure modes into tests or lints rather than new prose.

## Verification and measurement

For a [benchmark handoff](../workflow-skill/references/work-handoffs.md#check-the-combined-result), bind baseline and candidate to the same input, environment and correctness check. If only the candidate used a warm cache, repeat under matched conditions. Report a missed budget with both values and units. Keep the original threshold unless the user changes it.

Compare outputs and the relevant behavior, including order, side effects, errors and cancellation. For parallel changes, preserve deterministic collection and isolated writes, and measure elapsed time on the critical path.

- Use comparable inputs, scope, configuration, and acceptance criteria.
- Report end-to-end time and resource use, including retry overhead. Use component timings to explain those totals.
- Count cached input and reasoning output separately without double-counting.
- Support stable speed or cost claims with repeated, preferably alternating trials that pass acceptance. Measure text size, token use and runtime separately.
- State any missing comparison or independent verification. Avoid starting unrelated infrastructure to fill an evidence gap.

## Guardrails

Preserve behavior unless the user changes the goal or authorizes enforce-first replacement and pre-registered ablation pruning; replacing prose with an equivalent verified check preserves behavior. Leave incidental optimization ideas outside the current task's scope. Publish only when authorized.
