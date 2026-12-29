# Codex plugin release

Before publication, compare the complete native payload to the eight source Skills with [the prepared package case](../../../management-skill/tests/test_skill_pack_update.py). After publication, follow the [same-commit sync](../../../management-skill/references/skill-pack-updates.md#verify-and-sync-a-skill-change).

Verify the [credential guard](../../../code-skill/scripts/credential_guard.py), its reference and all eight default entry rules in both package layouts. Verify the [edit notice](../../../task-analyze-skill/SKILL.md#announce-edit-paths) in both layouts. Check global routing separately from package installation.

The Code Skill ships both folders of the [project agent template](../../../code-skill/references/project-agent.md). Check transport, instructions and step prompts in the native package and grouped installation.

Verify the [runtime selector](../../../management-skill/scripts/skill_runtime.py) and its [recovery guide](../../../management-skill/references/runtime-preflight.md) in both layouts. Run a real index lookup with the returned interpreter and check that installation preserved the user's existing Cache.

Before a release that changes GitHub workflows, check workflow write access for the repository account. Ordinary source push permissions alone can leave the validated release undeliverable.

Run [the structural audit](../../../optimization-skill/scripts/audit_global_skills.py) on the source root for discovery and reference navigation warnings. Management's `distributed-links-test` verifies that the linked files and sections are present in the package.

Check both installation layouts. The grouped installer puts each Skill beside its peers under the pack directory. Codex loads plugin Skills under `skills/` with names such as `qin-ai-skill:code-skill`. Resolve the [routing table](../../../task-analyze-skill/references/global-skill-routing.md) relative to its own file in each layout. Management's `skill-routing-test` and `skill-interface-test` cover sibling links, identity and launcher metadata. Use Codex discovery to verify the actual installed names and interfaces.

The [plugin manifest](../../../plugins/qin-ai-skill/plugin.json) and [Skill list](../../../plugins/qin-ai-skill/skills.json) select the user-global payload. The [release action](../../../.github/actions/publish-plugin/publish.py) reads tracked files from the exact source commit and creates a Git marketplace tree containing its catalog, manifest and selected Skill files.

Stage Skill changes and run the shared release action's `--prepare` command to include the native marketplace in the source commit. For an unprepared direct push, the [publish workflow](../../../.github/workflows/publish-plugin.yml) adds the generated files in a single fast-forward on `master`. The [grouped installer](../../../management-skill/scripts/install_skill_pack.py) reads only the selected package from the `master` archive. Native Marketplace clients can use the same branch. [Installation](../../../README.md#install-the-global-skill-pack)

The [host switch](../../../code-skill/references/skill-host-switch.md) maps one payload to the Codex group, the Claude Code plugin and Gemini's registration of the Codex group. Test the [installed entries](../../../management-skill/tests/test_project_cache_artifact_policy.py) with `VERIFY_INSTALLED_GLOBAL_SKILLS=1` for each host. A loose copy can hide a broken plugin. In an isolated home, install both layouts with `--host`, then invoke the Claude installer without host flags or markers. Confirm that only the Claude copy changes.

Prepare the qin-ai-skill mirror and marketplace together. Include tracked deletions under the former plugin name to avoid shipping duplicate packages. Check the published master archive and a v1 migration.
