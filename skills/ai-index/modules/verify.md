# Verify

For credentials and host routing use [Choose evidence](../../../verify-skill/SKILL.md#choose-evidence). Check runtime failure, actual Git objects, client outputs and host-specific installations separately.

The [Ending migration guide](../../../verify-skill/references/ending-lifecycle.md) routes old verification plans to active-task checks and inline closeout. Project Memory's `ending-manual-policy` target owns the boundary for explicit conversation operations.

Select the smallest observation that distinguishes a fix from the original behavior. Keep source, installed and remote readbacks separate. Start at [SKILL.md](../../../verify-skill/SKILL.md). [task_verification.py](../../../verify-skill/scripts/task_verification.py) selects evidence for the active task. Report helpers such as [generate_test_pdf_report.py](../../../verify-skill/scripts/generate_test_pdf_report.py) belong here only when the requested output needs them.

Verify owns [independent review of findings](../../../verify-skill/SKILL.md#review-a-reported-finding), evidence scope, test levels and acceptance. It does not create a later verification task, launch the whole project by default, or treat a quick/mock check as real acceptance. Retired Ending-verification entry points are compatibility boundaries, not the active workflow. Follow the [visual rubric](../../../verify-skill/references/visual-verification-rubric.md) when visual assessment is in scope. The receiving domain owns its runtime and visual acceptance criteria.

Read the [project testing Skill](../../../.agents/skills/testing-skill/SKILL.md) before new maintained tests or extended campaigns. Tests remain in `verify-skill/tests/`; outcomes/caches stay in the project Cache run. Turn recurring code or agent failure modes into automated tests, linters, or typed checks rather than new prose; empirical multi-replicate LLM ablations follow Optimization's blinded ablation workflow within external-cost authorization. Product testing remains in the active task and is never delegated to Ending.

The entry sends Claude Code and Gemini to the [host switch](../../../code-skill/references/skill-host-switch.md). Verify has no host-specific value of its own. Browser evidence follows Workflow's policy with that host's built-in browser.
