---
name: testing-skill
description: Maintain this project's test purposes and scripts; use before adding Python tests or planning extended project verification.
---

# Project testing

Read [the test registry](references/test-registry.json) before adding a maintained Python test or running an extended test campaign. For Skill routing changes, check the intended owner, a nearby out-of-scope request and the matching packaged entry. Select the corresponding registry case first. Update or combine useful cases, remove obsolete exact duplicates after updating their runners and references, and add a script only for an uncovered behavior or compatibility boundary. The registry records each script's purpose, goal, level, repository-relative path, runner, and owning Skill. Update it whenever a script moves, changes purpose, or is retired.

For user-facing edit plans, [replay the folder choices and first write](references/edit-paths.md) with declared paths, inferred owners, a new module, a rename and deletion, and a read-only control.

For a requested Level 2 check of Codex-written Python, run the [writing cases](references/codex-python-writing.md). Each independent answer faces real CSV, pagination or SQLite failure cases.

Use the [parcel CLI replay](references/module-boundaries.md) to check whether a second maintainer can find and change one feature while its sibling keeps the same source and behavior.

Replay the [Git closeout case](references/git-closeout.md) to check account scope, worktree base, branch deletion and same-named tag retention with local remotes.

Replay the [Git working modes](references/git-modes.md) in a real session to check the branch notice, the mode for each request, leftover repair and a clean finish.

Use Verify's [ordinary-task cleanup examples](../../../verify-skill/references/task-cleanup-examples.md) for an end-to-end trial with a fresh worker and a separate observer.

To test [per-step browser cleanup](../../../workflow-skill/references/task-resource-lifecycle.md#clean-up-each-step), list the initial built-in browser tab IDs. Open a hidden control tab, then open two hidden research tabs with identical URLs. Close the research tabs by their returned handles and verify both IDs are absent while the control and pre-existing tabs remain. Close the control and verify all three test IDs are absent. Release test handles on failure too. Record a provider limitation if the built-in browser or its close/readback operation is unavailable.

For compute cleanup, run a bounded workload in an isolated worker, touch its memory allocation, then wait for verified exit and check its process identity. For a GPU check, submit a small device operation, verify its output and completion, release the buffer and compare the runtime's allocation counter with its baseline. Record the hardware, runtime and measured scope. Close all probe handles and remove its registered scratch.

Choose the smallest level that proves the task's claim:

| Level | Evidence |
| --- | --- |
| 1 | Focused function and syntax/code-error checks; insufficient alone for consequential runtime behavior. |
| 2 | Real execution of the affected case; the usual choice. |
| 3 | Real checks across related code when a structural change can affect multiple paths. |
| 4 | Full environment or release validation when explicitly requested or required by the release contract. |

Prefer new maintained project-only tests in this Skill's non-runtime `tests/`. This repository's eight managed global Skills must carry their own `tests/` into the clean-clone release gate, so leave those files in their native Skill folders and register them here. For other toolchains, keep tests where the actual runner requires them and record their repository-relative paths here; never duplicate a test just to place a copy in this Skill. Temporary fixtures, logs, results, bytecode and runner caches follow the [project Cache artifact policy](../../../workflow-skill/references/project-cache-artifact-policy.md) from their first write. Use the [disposable CLI working directory](../../../workflow-skill/references/project-cache-artifact-policy.md#disposable-cli-working-directory) for one-off tests. Bind the runner's actual working directory, child temporary environment and cache/output options before launch. At closeout, check the tagged run and its registration for absence, including after failed tests.

Run [the registry auditor](scripts/audit_registry.py) after changing test files or entries. It checks the registry against all managed Skill test files and this Skill's own tests, including missing files and duplicate purposes. A nonzero exit means the inventory needs repair. Use the host's Python 3 interpreter:

```text
macOS/Linux: python3 .agents/skills/testing-skill/scripts/audit_registry.py --project-root .
Windows PowerShell: py -3 .agents\skills\testing-skill\scripts\audit_registry.py --project-root .
```

For a change to a global Skill, run the affected registry cases once per host with `QIN_SKILL_HOST` set to `codex`, `claude` and `gemini`. The [host switch](../../../code-skill/references/skill-host-switch.md#change-every-host-together) lists what each host must keep.

Before committing, prepare the marketplace and run [the grouped update tests](../../../management-skill/tests/test_skill_pack_update.py) against that candidate. A stale mirror must fail. A same-day sync must preserve both layouts, the shared registration, unrelated files and existing edits. After delivery, [check the installed consumers](../../../management-skill/references/skill-pack-updates.md#verify-and-sync-a-skill-change) and distinguish local compatibility from a live client response.

Registry runner `unittest` means `python -m unittest discover -s <path parent> -p <path name>` with the host's Python 3 interpreter. Run only the affected script or smallest real case for routine level 2 verification; run the broader release gate when level 4 is required for publication. Report the actual runtime and any untested platform or provider boundary.
