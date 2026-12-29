# Project testing and release

Use [edit-path replays](../../../.agents/skills/testing-skill/references/edit-paths.md) alongside the registered prompt contract. Inspect the first actual write and the preceding user message.

The grouped update suite exercises the [cross-host release sequence](../../../management-skill/references/skill-pack-updates.md#verify-and-sync-a-skill-change). Only the source candidate includes the native marketplace. Both candidates load real Skill files.

[Credential checks](../../../workflow-skill/tests/test_credential_guard.py) exercise staged blobs, outgoing history, templates and redaction. Run the affected tests for all three host selections. Distinguish settings-based tests from live host sessions.

The [project agent checks](../../../code-skill/tests/test_project_agent.py) exercise prompt selection, invalid input and missing credentials without sending an API request.

Start at the [project testing Skill](../../../.agents/skills/testing-skill/SKILL.md), [test registry](../../../.agents/skills/testing-skill/references/test-registry.json) and [audit_registry.py](../../../.agents/skills/testing-skill/scripts/audit_registry.py). They own stable test purpose, goal, level, relative path, runner and Skill ownership; results remain in the current project Cache run.

The project testing Skill owns the opt-in [Codex Python writing cases](../../../.agents/skills/testing-skill/references/codex-python-writing.md) and [replay command](../../../.agents/skills/testing-skill/scripts/replay_python_writing.py). Its [Git closeout case](../../../.agents/skills/testing-skill/references/git-closeout.md) checks delivery, branch cleanup and repository ownership against local bare remotes. Its [Git mode replays](../../../.agents/skills/testing-skill/references/git-modes.md) check the branch notice, mode choice, leftover repair and clean finish in a real session.

The [resource ledger tests](../../../workflow-skill/tests/test_task_resource_ledger.py) replace an ownership marker with a distinct file carrying the original bytes and timestamp.

[Verify's ordinary-task examples](../../../verify-skill/references/task-cleanup-examples.md) cover two research tabs with a loopback CLI preview and a failing JSON command. The observer checks live output, native closure, control survival and scratch registration.

Each global Skill's clean-clone tests stay in that Skill's `tests/`. Project-only tests stay under the project testing Skill. Consolidate by purpose before adding cases; retain distinct compatibility and release coverage. A test that configures `CODEX_PROJECT_CACHE_ROOT` takes its folder from `external_fixture` in [test_project_cache_artifact_policy.py](../../../management-skill/tests/test_project_cache_artifact_policy.py). The owner accepts only this project's Cache, so a system temp folder fails when the suite runs outside the release gate. On Windows the gate sets `QIN_SKILL_GATE_FIXTURE_ROOT` and fixtures use that shorter run to stay under the path limit. A failed check lists every failed test in `failed_tests` of the uploaded report. Select the [Verify](verify.md) test level that supports the acceptance claim under the [verification rules](../rules/verification.md).

The [CI matrix](../../../.github/workflows/ci.yml) runs the release suite on Python 3.10 and 3.11 on Linux, macOS and Windows in registered Cache runs and closes each run through the delivery checkpoint. Its Management suite includes the [runtime tests](../../../management-skill/tests/test_skill_runtime.py). They check Python 3.9 syntax and run the actual launcher on the current host. On macOS, Linux or Windows repeat with the system launcher and the latest stable interpreter available, then inspect the absolute project root with `--audit-all`. Distinguish host execution from syntax checks.

[Management](management.md) owns the capability catalog, candidate assembly and release gate. Run [global_skill_regression_gate.py](../../../management-skill/scripts/global_skill_regression_gate.py) against its [capability catalog](../../../management-skill/assets/global-skill-capability-catalog.json). Each release command has its own execution timeout. Allow up to 60 seconds for its final native process and open-file checks. An unresolved owner still fails the release. The [release contract](../../../management-skill/references/global-skill-release-gate.md) distinguishes candidate verification from consumer installation. The publisher validates its selected source and isolated installation before source/index/commit/remote mutation; do not invent attestations or replace real behavior with a mock.

This project-only registry/index is source guidance, not an installable global Skill. Management owns authorized publication and exact candidate selection; Verify owns evidence interpretation.

The release check for the source index uses `inspect --audit-all`. Resolve stale targets in their module, exercise each affected feature and run [the registry check](../../../.agents/skills/testing-skill/scripts/audit_registry.py) before publication. The packaged helper ships without this repository's private project index.

[test_skill_host.py](../../../code-skill/tests/test_skill_host.py) covers host selection and installer parity. Tests that assert Codex locations pin `QIN_SKILL_HOST=codex`, because a suite started inside Claude Code or Gemini otherwise selects that host's row. The updater tests install the same package for all three hosts in an isolated home. Run affected registry cases with `QIN_SKILL_HOST` set to `codex`, `claude` and `gemini`.

The grouped update suite tests one shared install, v1 migration, interruption recovery, safe rejection, uninstall and separate host layouts. Compare shared files and registration with the prepared archive under all host settings.
