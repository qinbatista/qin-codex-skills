# Code

Use the [host switch](../../../code-skill/references/skill-host-switch.md#change-every-host-together) for each edit and follow Management’s `host-sync` route for the same candidate across clients.

Start with [runtime credentials](../../../code-skill/references/credentials.md) and the [guard](../../../code-skill/scripts/credential_guard.py). Trace `--files` to `check_stream` and delivery to `git_issues`. A clean scan still needs a data-flow and client artifact review. Host entry tests require both rules for every change.

For project-owned AI agents, use the [API and Agent template](../../../code-skill/references/project-agent.md). Transport stays reusable. Each project supplies its prompts, workflow, validation and credential provider.

For production Docker requests that also require maximum optimization, route to [production Docker](../../../code-skill/references/production-docker.md) and its [C++ Dockerfile](../../../code-skill/assets/docker/Dockerfile). Check service parity and comparable memory and speed measurements for each migration.

For a defect, identify the caller and expected result before tracing the first incorrect state. Start at [SKILL.md](../../../code-skill/SKILL.md) and the selected philosophy, state, or platform reference. [code_rule_guard.py](../../../code-skill/scripts/code_rule_guard.py) checks Python source for high-confidence findings. [hidden_process.py](../../../code-skill/scripts/hidden_process.py) owns quiet subprocess options and [skill_platform_check.py](../../../code-skill/scripts/skill_platform_check.py) checks compatibility against the maintained [baseline](../../../code-skill/assets/skill-platform-baseline.json).

For every local edit, including tests and scripts, locate the owner through Management’s [code navigation](../../../management-skill/references/project-ai-index.md#code-navigation). Follow Code’s [placement guidance](../../../code-skill/references/code-writing-philosophy.md#place-code-by-responsibility) when choosing a module, folder or file for a rule, model, script or function. Its [method-boundary guidance](../../../code-skill/references/code-writing-philosophy.md#choose-method-boundaries-deliberately) covers cohesive operations, parameterized variants, justified extraction and when to propose a refactor.

For independent tasks and runtime work, [parallelization](../../../code-skill/references/parallelization.md) covers starting ready items, overlapping downloads with verification and choosing resource limits. Workflow owns shared writers and delegation boundaries.

Code owns general writing, structure, lifecycle and side-effect contracts and the Python profile. Prompt owns reusable prompt design. Select the matching language or product Skill for specialized requirements through the Code entry. Preserve supported platform behavior and quiet execution. Use the real affected case for behavior evidence.

Code keeps its release tests in `code-skill/tests/`. The [project testing Skill](../../../.agents/skills/testing-skill/SKILL.md) owns the registry and the [module-boundary replay](../../../.agents/skills/testing-skill/references/module-boundaries.md). Verify owns acceptance. Workflow owns disposable tool output and process cleanup.

[qin_rule_guard_common.py](../../../code-skill/scripts/qin_rule_guard_common.py) owns Git scopes and findings for source checkers. A forwarding or recursion finding spans the declaration and affected body so a change to the call is included. `test_code_work_explains_steps_and_uses_optional_scoped_memory` in [test_code_writing_philosophy.py](../../../code-skill/tests/test_code_writing_philosophy.py) protects startup routing and scoped memory.

[skill_host.py](../../../code-skill/scripts/skill_host.py) owns every path, setting and tool that differs between Codex, Claude Code and Gemini, and the [host switch](../../../code-skill/references/skill-host-switch.md) is its reader-facing table. Read one row where hosts differ. Use the all-host helpers where a guard must hold on every host. Codex stays the default row, so its locations never change. Add a host value to the table first, then to the [host tests](../../../code-skill/tests/test_skill_host.py). Use the `host-switch` feature for selection order and the installer parity check. A change made on one host must pass on all three: `test_skill_host.py` guards the table, the Skill entries and stray host locations.

For a new Skill, rule, hook or helper in any pack, follow `platform-authoring`: [the writing rule](../../../code-skill/references/skill-host-switch.md#write-skills-and-rules-for-every-platform), then [the check without a baseline](../../../code-skill/references/skill-platform-compatibility.md#check-a-new-skill). `HOST_PATTERNS` reads agent names from `skill_host.HOSTS`, so a new host row is covered without editing the checker.

For a new client, use the [adapter guide](../../../code-skill/references/skill-host-switch.md#add-another-client). Keep the shared install path, installer rows and host guard tests aligned.
