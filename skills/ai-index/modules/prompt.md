# Prompt

Start at [SKILL.md](../../../prompt-skill/SKILL.md). This owner defines reusable prompts and durable AI instructions: objective, input authority, missing-value behavior, constraints and output/acceptance contracts. It has no dedicated runtime script. Ordinary prose is outside its automatic scope.

Keep one authoritative rule per behavior, separate stable policy from per-run data, and preserve external/public names and quoted user content. Delete prose restating code/types, move mechanically enforceable constraints into types, linters, validators, or tests first, and turn recurring failure modes into executable checks rather than new prose. Prompt logic belongs in the actual owning source; project-specific prompts stay in project Skills/code rather than this global owner.

Output contracts request only the result and fields the task and actual consumer need, without unsolicited explanations, metadata or duplicate content. Preserve required schema fields, source facts and evidence; inspect the consumer before removing an existing field.

The maintained [contract test](../../../prompt-skill/tests/test_prompt_contract.py) checks the visible edit tree, path precedence and the execution entries that route to Task Analyze. The `action-completion-contract` target leads to the adjacent cases. The [testing Skill](../../../.agents/skills/testing-skill/SKILL.md) owns the runner. Use [Management](management.md) for Skill authoring and global or project ownership, and [Verify](verify.md) for affected-case acceptance.

The entry sends Claude Code and Gemini to the [host switch](../../../code-skill/references/skill-host-switch.md). Prompt has no host-specific value of its own. Root guidance stays `AGENTS.md` on every host.
