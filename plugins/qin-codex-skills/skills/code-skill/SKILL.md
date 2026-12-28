---
name: code-skill
description: "Implement, debug, refactor or review code. Trace a failing input to its owner, preserve public contracts and check behavior in the target runtime. Includes Python guidance and production Docker optimization with C++. Skip exact lookups and unchanged commands."
---

# Code Skill

Grouped installs run `python3 -IB "../management-skill/scripts/skill_pack_update.py" use` here first unless offline, read-only or updates are disabled. Reopen on `updated`. Continue locally on failure.

Before editing a Git repository, check [branch ownership](../workflow-skill/SKILL.md#git-branch-ownership) and follow [immediate commit and push](../workflow-skill/SKILL.md#immediate-commit-and-push) for each saved unit.

Before any write, apply the [project Cache artifact policy](../workflow-skill/references/project-cache-artifact-policy.md). Keep source and deliverables with their owners. Put all scratch in the owning project Cache from its first write, and check exact paths and the Git index before committing.

Launch disposable commands from Workflow's [registered CLI working directory](../workflow-skill/references/project-cache-artifact-policy.md#disposable-cli-working-directory). Give child processes explicit output paths and temporary environments. Tests, logs, caches and staging go directly to the execution's `temp-*` run, even for producers in `remote-*`. Synchronize only accepted, current data that the verified final owner consumes.

## Scope

Apply these writing and structure rules to every local code change in any language, including tests, scripts and temporary code. Follow the domain Skill for its APIs and implementation. Running an unchanged command or an exact read-only lookup skips the code-design workflow.

Name the caller, observable result and implementation steps before detailed execution. Follow [Task Analyze](../task-analyze-skill/SKILL.md#complete-action-requests) through recovery.

## Workflow

For every task, start independent work in parallel by default. Use the highest useful concurrency within available CPU, memory, storage, network and provider limits. As soon as one item is ready, start its dependent steps while other items continue. Serialize only actual dependencies, conflicting writes and required approvals. Apply [parallelization](references/parallelization.md) to both task execution and the code you change.

1. Run the [project AI-index startup gate](../management-skill/references/project-ai-index.md) before reading the current project. Reference projects skip the gate and maintenance. Honor applicable root and nested guidance. Follow [code navigation](../management-skill/references/project-ai-index.md#code-navigation) from module to file to exact method or anchor. Recall [project memory](../project-memory-skill/SKILL.md) with the same project/module/file/symbol selectors. Missing memory is a normal skip. Read the implementation and necessary caller, callee, state and test contracts. For a defect, trace one failing input from the caller to the first incorrect state or output. Expand the search only when that trace crosses an ownership boundary. Fresh source and current user instructions take precedence.
2. Read [code-writing philosophy](references/code-writing-philosophy.md). Use [placement by responsibility](references/code-writing-philosophy.md#place-code-by-responsibility) to choose the feature folder, module, model, script and function owner. Justify new methods and preserve unrelated work. Read only the applicable references below. Update affected [AI-index feature routes](../management-skill/references/project-ai-index.md#maintain-feature-routes) with each move, rename, deletion or behavior change. Record stable entry points, outcomes, safeguards and regression checks. Keep dated evidence in project memory.
3. Before adding a maintained Python test or starting extended testing, follow [Verify's testing Skill and test levels](../verify-skill/SKILL.md#project-testing-skill-and-test-levels). Verify changed code in this active task with a real readback or behavior check at the smallest relevant boundary. Resolve in-scope failures before claiming a fix.
4. Report changed behavior, evidence and remaining limitations. Ending's memory branch consolidates durable architecture, module and method contracts in the project store. It does not verify or repair code. The parallel [Workflow resource audit](../workflow-skill/references/ending-resource-audit.md) releases completed scratch and preserves active and user review/reuse resources.

## References

For Docker work requiring both production use and maximum optimization, follow the [C++ template](references/production-docker.md).

| Work | Read |
| --- | --- |
| Long source/text, build output or machine error logs | [Workflow's bounded text and log reading](../workflow-skill/references/text-and-log-reading.md) |
| Python | [Python rules](references/python-rules.md) |
| UI, PDF/report layout, or other visual presentation | [Coding approach and UI preferences](references/coding-approach.md) |
| Project APIs and AI agents | [Shared API and Agent folders](references/project-agent.md) |
| Embedded prompts | [Prompt Skill](../prompt-skill/SKILL.md), then [prompt strings](references/prompt-generation.md) |
| Independent work, downloads and processing | [Parallelization](references/parallelization.md) |
| Async results, pooled reuse, caches, configuration handoffs, or external retries | [State and side effects](references/state-and-side-effects.md) |
| [Host](references/skill-host-switch.md) helpers, scripts, subprocesses, or tests | [Portable, quiet execution](references/skill-platform-compatibility.md) |

For other languages, use the [installed Skill routing guide](../task-analyze-skill/references/global-skill-routing.md) to find their writing rules and source checkers.

## Verification

For a review, report the failing path and impact without editing. For an authorized fix, preserve the failing input in a regression test when feasible. For a [split fix](../workflow-skill/references/work-handoffs.md#define-one-assignment), name the shared contract and verify the affected callers after integration. For example, a parser fix that preserves zero should still handle a missing value as specified.

Use focused tests, direct-reference checks or a small real fixture. Use syntax checks and mocks for diagnosis and require runtime evidence for runtime claims. Inspect rendered UI at relevant desktop and narrow widths. For Python style, use `scripts/code_rule_guard.py --diff-from HEAD <changed-files>` on added lines alongside behavior checks.

Do not start the whole project or run a full build unless the user requests it. Avoid costly, destructive or external side effects for routine checks. Finish the authorized change and focused checks, then identify any behavior that still needs broader verification.

## Guardrails

Preserve public contracts, serialization, execution order, exceptions, cancellation and thread affinity unless the request changes them. Publish only when authorized.
