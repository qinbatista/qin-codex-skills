# Guidance Audit and Blinded Ablation

Replace unstructured agent-facing prose with executable code, types, lints, and tests first. Keep remaining prose only when it earns its context window in a blinded ablation evaluation.

Keep all temporary worktrees, transcripts, blinded packets, and scorecards inside the owning project's ignored `Cache/temp-<task>/` run via Workflow's [project Cache artifact policy](../../workflow-skill/references/project-cache-artifact-policy.md). Retire every detached worktree and clean the run immediately after reporting verified results.

## 1. Inventory and classify every claim

Run the deterministic inventory helper on the target repository:

```text
python3 -B optimization-skill/scripts/guidance_ablation.py inventory <repo-root> --output <cache-run>/inventory.json
```

It enumerates every unstructured agent-facing file (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `.cursorrules`, `.cursor/rules/**`, `.github/copilot-instructions.md`, `skills/**`, `.agents/skills/**`, `*-skill/**`, and architecture/spec Markdown docs), reports exact UTF-8 byte sizes and line counts, and flags mechanical-rule signals.

Classify every substantive claim in each inventoried file into exactly one bucket:

| Classification | Action |
| --- | --- |
| Restates code, schemas, or types | Delete immediately; source code and types are the authority. |
| Mechanically enforceable | Convert into a linter, compiler/type check, typed API, CI gate, or test first, verify it catches the violation, then delete the prose. |
| Irreducible judgment call | Candidate to keep only if concise and proven in Phase 3 ablation. |

## 2. Enforce first, then prune

1. Implement the automated checks, typed APIs, lints, or tests for every mechanically enforceable claim before deleting the corresponding prose.
2. Run each new check against both a failing and passing case to prove enforcement works.
3. Delete all code-restatement prose and all prose now covered by automated checks.
4. Shrink root instructions (`AGENTS.md` / `GEMINI.md` / `CLAUDE.md`) to only non-automatable project boundaries, entry points, and irreducible judgment calls.

Do not patch recurring agent failure modes by adding more prose; add a test, linter rule, or typed constraint instead.

## 3. Blinded ablation evaluation

Before keeping remaining non-trivial instructions or Skills, prove empirically that they beat smaller instruction sets:

1. **Pick 1 to 2 representative real tasks** from the repository with an objective numeric rubric (for example 0 to 10 across correctness, edge cases, contract adherence, and code quality) plus automated probe/stress tests.
2. **Pre-register the prune rule** before launching any worker (default: drop the larger text set unless `median(larger) - median(smaller) >= 2.0` points on the rubric and probe pass rate does not regress). Never adjust the threshold after seeing results.
3. **Prepare isolated A/B/C commits and worktrees** inside `<cache-run>` using `prepare-conditions` so commits differ *only* in the agent-facing text under test:
   - **A**: Full current instructions and Skills.
   - **B**: Pruned domain-only instructions (only irreducible judgment calls).
   - **C**: Minimal root instructions only (0 extra Skills/docs).
   `guidance_ablation.py prepare-conditions --repo-root <repo> --work-dir <cache-run> --spec <cache-run>/spec.json --replicates 3` rejects any non-declared file changes automatically.
4. **Run 3 fresh isolated replicates per condition** (9 runs total) in clean ephemeral agent sessions with user config and host user skills isolated (for Codex CLI: set `HOME=<cache-run>/clean-home` while keeping `CODEX_HOME` for auth, and pass `--ephemeral --ignore-user-config --ignore-rules --disable plugins` so `~/.agents/skills` and plugins never leak; note that `$CODEX_HOME/AGENTS.md` still injects across all conditions unless run with an isolated auth-only `CODEX_HOME`, so disclose any shared host-global baseline in the report). Save each run's raw event/tool transcript to `<cache-run>/runs/<run-id>/transcript.jsonl`.
5. **Audit transcripts for leaks and unread docs**:
   `guidance_ablation.py audit-transcripts --runs-dir <cache-run>/runs --inventory-json <cache-run>/inventory.json --manifest <cache-run>/manifest.json --output <cache-run>/audit.json`
   Verify which files were actually opened versus merely sitting unread in the repo or system prompt, and flag any cross-condition leak.
6. **Grade blinded diffs and automated probes only**:
   `guidance_ablation.py blind-package --manifest <cache-run>/manifest.json --out-dir <cache-run>/blind --seed 42`
   This strips commit SHAs, branch names, worktree paths, condition labels, and agent self-notes, producing `judge_packet.json` + `candidate-XX/diff.patch` while keeping `blinding_key.json` separate. Grade `judge_packet.json` with a **separate judge model** (different model/session that never sees `blinding_key.json` or transcripts) and execute the automated probe tests against each run worktree.

## 4. Scorecard, prune, and convert failures

Unblind and apply the pre-registered prune rule deterministically:

```text
python3 -B optimization-skill/scripts/guidance_ablation.py scorecard \
  --grades-json <cache-run>/grades.json \
  --blinding-key <cache-run>/blind/blinding_key.json \
  --probes-json <cache-run>/probes.json \
  --audit-json <cache-run>/audit.json \
  --prune-threshold 2.0 \
  --markdown-out <cache-run>/scorecard.md
```

1. Report the scorecard (per-condition byte budget, replicate scores, medians, probe pass rates), every doc/Skill that was **never opened**, and concrete evidence of where extra text helped or hurt.
2. Delete every instruction/Skill set that fails the pre-registered prune rule within authorized scope (respecting explicit read-only or external-repo boundaries).
3. Turn every recurring failure mode (occurring in 2 or more runs) into an automated test, type, or linter rule—not new prose.
4. Tear down all detached worktrees with `guidance_ablation.py retire-conditions --repo-root <repo> --manifest <cache-run>/manifest.json`, verify absence in `git worktree list`, and run Workflow's delivery cleanup on `<cache-run>`.
