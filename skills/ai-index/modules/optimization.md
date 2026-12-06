# Optimization

Start at [SKILL.md](../../../optimization-skill/SKILL.md). [skill_optimizer.py](../../../optimization-skill/scripts/skill_optimizer.py), [audit_global_skills.py](../../../optimization-skill/scripts/audit_global_skills.py), and [guidance_ablation.py](../../../optimization-skill/scripts/guidance_ablation.py) are the relevant helper entry points; select the one matching the requested audit/optimization. Menu-path hints use the menu text from the instruction and work across applications.

For auditing and pruning unstructured agent-facing text (`AGENTS.md`, Skills, `.cursor/rules`, docs), follow [guidance audit and blinded ablation](../../../optimization-skill/references/guidance-ablation-audit.md) with `guidance-ablation-inventory`, `guidance-ablation-conditions`, and `guidance-ablation-scorecard`: replace restatements and mechanically enforceable prose with types/lints/tests first, then prove remaining text via 3-replicate A/B/C blinded ablation with transcript leak audits and a separate judge.

For a Skill entrypoint audit, compare discovery triggers, required steps, exceptions, permissions, evidence and owner links before and after. Use `skill_optimizer.py verify` for each affected Skill's references and scripts, and the [release gate](testing-release.md) for candidate and isolated-installation acceptance when delivering global Skills.

For repeatable tests, diagnostics, and multi-step work, select and verify a local command during task design. Reuse existing runners and scripts before considering a maintained helper. [Local execution guidance](../../../optimization-skill/SKILL.md#run-repeatable-work-locally)

Keep changes within the requested scope. Preserve order, side effects, cancellation, failures and public contracts. Capture comparable baseline/output evidence for claimed gains; fewer words or repetition alone does not justify broader changes. One-off measurements use the current project Cache, and Ending never benchmarks or repairs the product. `validate_script` checks Python in memory and puts native AppleScript compiler output in an explicitly bound project Cache task run.

Tests live in `optimization-skill/tests/` and the [project registry](../../../.agents/skills/testing-skill/SKILL.md). Use Management for Skill ownership/consolidation and Verify for measured acceptance. Load Code or Prompt only when that actual source type is affected.
