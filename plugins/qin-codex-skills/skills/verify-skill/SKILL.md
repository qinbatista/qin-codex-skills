---
name: verify-skill
description: "Verify a change, investigate a reported defect or check a delivered result. Select the smallest real test and distinguish observed failures from unverified risks."
---

# Verify

Grouped installs run `python3 -IB "../management-skill/scripts/skill_pack_update.py" use` here first unless offline, read-only or updates are disabled. Reopen on `updated`. Continue locally on failure.

Before every change on Codex, Claude Code or Gemini, apply the [host switch](../code-skill/references/skill-host-switch.md#change-every-host-together) and [credential rules](../code-skill/references/credentials.md).

Before verification writes, apply the [project Cache artifact policy](../workflow-skill/references/project-cache-artifact-policy.md). Put scratch and tool caches in the isolated run from the first write. Keep maintained tests with their source owner and check exact paths and the Git index before committing. Run disposable test commands in Workflow's [registered CLI working directory](../workflow-skill/references/project-cache-artifact-policy.md#disposable-cli-working-directory). Check that the run and its registration disappear on exit, including after a failed test.

Verify in the active task. Use scoped Project Memory and skip absent records. Apply [Task Analyze's action completion rule](../task-analyze-skill/SKILL.md#complete-action-requests) when a check fails or cannot run.

## Project testing Skill and test levels

Before adding a maintained Python test or starting extended project testing, look for an applicable testing Skill in the declared project Skill owner and existing test owners. Read it if present. If absent, create `testing-skill` before adding maintained tests, under visible `skills/` for visible-source projects or the existing `.agents/skills` owner. Keep a current map of purpose, goal, level, relative script path, runner and file owner. Prefer its non-runtime `tests/` for new scripts. Map toolchain and release tests, including clean-clone tests, at their required paths as single copies.

Select the smallest level that supports the claim.

1. Focused function or syntax/code-error check. Consequential behavior needs real evidence.
2. Affected case in its actual runtime. Use by default.
3. All related code when a structural change affects multiple paths.
4. Full-system or release validation when explicitly requested or required by the release contract.

Audit tests by purpose before adding coverage or widening a run. Update or combine useful cases and remove obsolete exact duplicates after updating references. Keep distinct compatibility and release coverage.

## Choose evidence

For credentials, verify that a missing or blank variable stops the operation without exposing values. Use ephemeral synthetic inputs for the successful path. Check ignore and tracking state, index, outgoing commits, logs and built artifacts. For shared Skill changes, require affected tests under `QIN_SKILL_HOST` set to `codex`, `claude` and `gemini`. Separate simulated host selection from actual installation and live sessions.

For large logs, use [Workflow's bounded reading](../workflow-skill/references/text-and-log-reading.md). Start at the latest page and trace observed identifiers to their cause.

- API, client and push/release tests default to workflow acceptance. Check contracts, job completion, save/reopen where applicable, artifact generation, downloads and valid bytes. Decode images and check document delivery, format and required files/pages. Keep intrinsic production checks and their actual statuses. Add quality, source fidelity or layout review only at the user's request. Otherwise report quality as unassessed and keep testing or delivery moving.
- Simple code edits: read back the changed value and exercise the affected consumer when one exists.
- Logic or structural changes: exercise the behavior and consequential failure boundary with focused existing tests or a small isolated case.
- UI/layout creation, repair or requested visual review: apply the [shared readable UI rules](../workflow-skill/references/readable-ui.md). Inspect actual renders at desktop and narrow widths for web, or intended reading size for PDFs, reports and slides. Check containment, alignment, typography, density and existing interactions. Ordinary API/client/release workflow tests skip this visual-quality gate.
- Data, scripts, APIs, and installation: use a bounded real input, output readback, or state query that proves the promised result.

Use one real path through the affected behavior or actual output. Use syntax checks, mocks and smoke tests for diagnosis and keep claims within their evidence. Prefer existing runtimes and focused checks. Whole-application startup, full builds, exhaustive tests and external costs require user authorization. If broader verification needs authorization, complete the authorized implementation and available focused checks first, then state the specific evidence gap.

For browser-based verification, read and apply [Workflow's browser testing policy](../workflow-skill/SKILL.md#browser-testing).

When asked to demonstrate automatic task cleanup, use the [ordinary-task examples](references/task-cleanup-examples.md). They let an observer check a real result while its inputs are live and check what remains after the worker finishes.

Use [portable, quiet execution](../code-skill/references/skill-platform-compatibility.md) for hidden subprocesses, native headless rendering and captured output. Preserve platform branches and report the ones actually tested.

## Bind evidence to the actual target

Choose an observation that would differ if the change were missing. For a service, identify the caller, workspace and version actually serving the request. For a routing rule, resolve a matching case and a neighboring case to their intended owners. Bind material evidence to the source revision or hash, served process or installed artifact, effective configuration, runtime/ABI and provider/environment. Keep secrets out of evidence and use existing reporting.

- Source review and hashes establish source evidence. Mocks and synthetic fixtures cover modeled contracts. Verify runtime claims through the affected consumer.
- Report the actual surface, whether browser, desktop application, emulator, simulator, physical device, store package or provider backend. Run supported checks and state outstanding surfaces.
- Verify each claimed stage at its owner, from build/export and installation through submission, backend completion and provider acceptance. For remote side effects, read authoritative resulting state after a callback or request.
- Read effective configuration and delivered bytes through the final consumer. Bind any log, preview or receipt to the exact result.

Exercise failure or ordering boundaries that could invalidate the fix under [state and side effects](../code-skill/references/state-and-side-effects.md). Report observed results and pending limits with current evidence.

## Review a reported finding

For a [review handoff](../workflow-skill/references/work-handoffs.md#check-the-combined-result), give the reviewer the target, user request and constraints. Let them assess the change independently. Keep review-only work read-only.

Check the claim against the caller, input and affected revision. Report severity, location, impact and the smallest supporting observation. Distinguish reproduced failures from source-only risks. Prioritize likely regressions and credible high-impact failures such as data loss or duplicate charges. If the evidence contradicts a finding, explain why.

For an authorized fix, replay the failing case and a nearby valid case. For example, verify a retry creates one order and two distinct requests still create two. State missing inputs, skipped checks and scope limits. An incomplete review cannot support a clean verdict.

## Finish

For a project change, exercise the affected operation and its recorded failure case. Follow [feature maintenance](../management-skill/references/project-ai-index.md#maintain-feature-routes) to verify selected anchors, module updates and the limits of prior evidence before delivery.

Map requirements to evidence first. For each outcome, record the input, expected observation and actual result. Include a case that would expose a plausible failure. Add cases only for an uncovered requirement or observed failure, and run moved tests from their final path. Turn recurring code or agent failure modes into automated tests, linters, or typed checks rather than new prose; empirical multi-replicate LLM ablations for agent-facing text follow [Optimization's blinded ablation workflow](../optimization-skill/references/agent-text-ablation.md) within external-cost authorization. For a review, report supported findings and coverage limits. When changes are authorized, fix failures within scope and rerun the affected checks, including any required visual review.

Read back final bytes and references in their durable owner. Keep disposable captures and packages in ignored `Cache/temp-<task>/`. Run `task_cache_cleanup.py audit-staged` before committing. Follow the [unit cleanup plan](../workflow-skill/references/project-cache-artifact-policy.md#plan-before-producing-files) after each verified result. Release unused surfaces and scratch. Keep only active inputs, necessary recovery state and explicit user holds.

Finish verification and authorized repairs in the active task. Follow [Project Memory's inline closeout](../project-memory-skill/SKILL.md#inline-guidance-memory-and-resource-closure) and [Workflow's resource audit](../workflow-skill/references/ending-resource-audit.md). Preserve active and user review/reuse resources. For historical Ending commands, see [Ending migration](references/ending-lifecycle.md).

The optional `scripts/task_verification.py` helper selects bounded verification scope. Report helpers remain available for explicitly requested visual/PDF reports.
