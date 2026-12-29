# Agent-Text Audit and Blinded Ablation

## Contents

- [1. Inventory and classify claims](#1-inventory-and-classify-claims)
- [2. Enforce first, then prune](#2-enforce-first-then-prune)
- [3. Blinded ablation evaluation](#3-blinded-ablation-evaluation)
- [4. Scorecard, prune, and close the loop](#4-scorecard-prune-and-close-the-loop)

Audit unstructured agent-facing text (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, Skills, `.cursor/rules`, `.cursorrules`, `.github/copilot-instructions.md`, and architecture/spec Markdown) so executable code, types, lints, and tests replace prose wherever possible and remaining text proves empirically that it earns its context window.

Keep all temporary snapshots, replicate runs, transcripts, blinded packets, and scorecards inside a fresh registered `Cache/temp-<task>/` run under [the project Cache artifact policy](../../workflow-skill/references/project-cache-artifact-policy.md). Release all temporary runs immediately after reporting verified results.

## 1. Inventory and classify claims

Run the deterministic inventory helper first:

```text
python3 -B optimization-skill/scripts/agent_text_eval.py inventory <repo-root> --format markdown
```

Review every inventoried file, its exact UTF-8 byte size, broken local links, and cross-file duplicate rules. Classify every substantive claim into exactly one bucket:

| Classification | Action |
| --- | --- |
| Restates code, schemas, or types | Delete immediately; source code and types are the authority. |
| Mechanically enforceable | Convert into a linter, type/compiler check, typed API, CI gate, or test first, verify it catches violations, then delete the prose. |
| Irreducible judgment call | Candidate to keep only if concise and empirically justified in Phase 3. |

## 2. Enforce first, then prune

1. Implement executable checks (types, linters, schema validators, CI checks, or unit/integration tests) for every mechanically enforceable claim before deleting its prose.
2. Verify each new check fails on a violation and passes on valid code.
3. Delete dead prose that restates code/types or is now mechanically enforced. Replacing prose with an equivalent verified check preserves behavior.
4. Shrink root instructions (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) to only boundaries, entry points, and irreducible judgment calls that automated checks cannot catch.

## 3. Blinded ablation evaluation

Before keeping remaining non-trivial instructions or Skills (when live LLM runs are authorized under [Verify's external-cost boundary](../../verify-skill/SKILL.md#choose-evidence)), prove empirically that larger text sets beat smaller ones:

1. **Select 1 to 2 representative real tasks** from the repository with an objective numeric rubric and automated probe/stress tests.
2. **Pre-register a prune rule** in JSON before running any replicate (for example: drop the larger text set unless its median score beats the smaller set by at least `+2.0` points, with at least 3 clean replicates per condition, zero leaks, and no probe pass-rate regression). Do not move thresholds after inspecting results.
3. **Prepare isolated clean commits** in `<cache-run>` differing *only* in the agent-facing text under test:
   - `A`: full current instructions and Skills
   - `B`: pruned domain-only instructions
   - `C`: minimal root instructions only (0 extra Skills/docs)
   Use `agent_text_eval.py prepare-conditions --repo-root <repo> --work-dir <cache-run> --spec <cache-run>/spec.json`. The helper rejects any spec touching non-agent-facing files and writes neutral commit metadata so commit logs cannot leak conditions.
4. **Run at least 3 fresh isolated replicates per condition** in clean ephemeral sessions with user config and user Skills disabled. For Codex CLI, `--ignore-user-config --ignore-rules` alone still discovers `$HOME/.agents/skills/` and `$CODEX_HOME/AGENTS.md`; point `HOME` to an empty temporary directory inside `<cache-run>` to block `~/.agents/skills/` (never copy credentials into Cache), and either use an isolated `CODEX_HOME` without global `AGENTS.md` or record any constant host-level `AGENTS.md` limitation explicitly. For Claude Code, run `claude -p --bare --no-session-persistence` and point `CLAUDE_CONFIG_DIR` to an empty directory inside `<cache-run>` to block global `CLAUDE.md` and `~/.claude/skills/`. For Gemini, point `HOME` and `GEMINI_CLI_HOME` to empty directories inside `<cache-run>` to block `~/.gemini/GEMINI.md`, `~/.gemini/config/skills.json` and `~/.agents/skills/`. Capture each run's diff (`git diff HEAD`), built artifacts, automated probe results, and raw tool transcript.
5. **Audit every transcript for dead files and leaks**:
   ```text
   python3 -B optimization-skill/scripts/agent_text_eval.py audit-transcript <transcript.jsonl> --repo-root <replicate-dir> --condition-files <files.json>
   ```
   Verify which docs/Skills were actually opened versus merely sitting unread, and fail any replicate that reads out-of-condition docs, `~/.codex`, `~/.agents/skills`, `~/.claude`, `~/.gemini/config`, or leaked global prompt markers.
6. **Blind diffs and artifacts before judging**:
   ```text
   python3 -B optimization-skill/scripts/agent_text_eval.py blind <cache-run>/runs_manifest.json --output-dir <cache-run>/blind
   ```
   The helper strips commit SHAs, branch names, headers, host paths, `Cache/temp-*` paths, and condition labels, runs a fail-closed leak scan, and keeps `sealed_key.json` outside `judge_packets/`. Grade `judge_manifest.json` + `judge_packets/` with a **separate judge model** that never sees `sealed_key.json` or transcripts, alongside automated probe tests.

## 4. Scorecard, prune, and close the loop

Unblind and apply the pre-registered prune rule deterministically:

```text
python3 -B optimization-skill/scripts/agent_text_eval.py scorecard \
  --key <cache-run>/blind/sealed_key.json \
  --grades <cache-run>/grades.json \
  --manifest <cache-run>/runs_manifest.json \
  --prune-rule <cache-run>/prune_rule.json \
  --output-md <cache-run>/scorecard.md
```

1. Report the scorecard (context bytes, replicate scores, medians, probe pass rates, leak counts), every doc or Skill never opened in any replicate, and concrete evidence of where extra text helped or hurt.
2. Delete every instruction or Skill set that fails the pre-registered prune rule within the authorized audit scope; never keep text on an `INVALID_LEAK` or `UNDERPOWERED` result.
3. Convert every recurring failure mode (occurring in 2 or more replicates) into an automated test, linter, or typed constraint — never new prose.
4. Close `<cache-run>` immediately via Workflow's delivery cleanup checkpoint and verify absence.
