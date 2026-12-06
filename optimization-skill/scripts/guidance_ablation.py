#!/usr/bin/env python3
"""Inventory agent-facing text, prepare isolated A/B/C ablation worktrees, audit transcripts, blind diffs, and score prune rules."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code-skill" / "scripts"))
from hidden_process import hidden_process_options

PRUNED_DIRS = {
    ".git", ".hg", ".svn", "Cache", "node_modules", ".venv", "venv", "env",
    "dist", "build", "__pycache__", ".pytest_cache", "vendor",
}
ROOT_INSTRUCTION_NAMES = {
    "AGENTS.md", "CLAUDE.md", "GEMINI.md", "COPILOT.md",
    ".cursorrules", ".windsurfrules", ".clinerules",
}
ARCHITECTURE_DOC_NAMES = {
    "ARCHITECTURE.md", "CONTRIBUTING.md", "DESIGN.md", "SPEC.md", "SPECIFICATION.md",
}
MECHANICAL_PATTERNS = (
    ("length-or-size-limit", re.compile(r"\b(?:max(?:imum)?|at most|under|below|exceed(?:s|ing)?|limit(?:ed)? to)\s+\d+\s*(?:lines?|bytes?|chars?|characters?|words?|kb|kib|mb)\b", re.IGNORECASE)),
    ("naming-or-format-rule", re.compile(r"\b(?:must be (?:lowercase|uppercase|hyphenated|camelCase|snake_case|PascalCase)|naming convention|regex|frontmatter (?:must|requires)|schema_version)\b", re.IGNORECASE)),
    ("forbidden-pattern", re.compile(r"\b(?:never (?:use|import|commit|stage|write|call|pass|include)|do not (?:use|import|commit|stage|bind|unpack)|forbid(?:den)?|prohibit(?:ed)?|must not (?:contain|include|import|use))\b", re.IGNORECASE)),
    ("required-check-or-flag", re.compile(r"\b(?:always pass|must include|require(?:s|d)? (?:flag|header|field|key|marker)|shell=False|hidden_process_options)\b", re.IGNORECASE)),
)
CODE_FENCE_PATTERN = re.compile(r"```[a-zA-Z0-9_-]*\n(.*?)```", re.DOTALL)
SHA40_PATTERN = re.compile(r"\b[0-9a-f]{40}\b")
DIFF_INDEX_PATTERN = re.compile(r"^(index )[0-9a-f]{7,40}\.\.[0-9a-f]{7,40}(.*)$", re.MULTILINE)
GIT_ENV = {"GIT_TERMINAL_PROMPT": "0"}
TEXT_SUFFIXES = {".md", ".mdc", ".txt", ".yaml", ".yml", ".rules", ".json", ""}


def run_git(repo_root: Path, args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    git_bin = shutil.which("git")
    if not git_bin:
        raise RuntimeError("git executable is required on PATH")
    env = {**os.environ, **GIT_ENV}
    result = subprocess.run([git_bin, "-C", str(repo_root), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, shell=False, **hidden_process_options())
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"git {' '.join(args)} failed ({result.returncode}): {detail}")
    return result


def classify_agent_file(relative_posix: str) -> str | None:
    parts = relative_posix.split("/")
    name = parts[-1]
    lower_name = name.lower()
    suffix = Path(name).suffix.lower()
    if suffix not in TEXT_SUFFIXES:
        return None
    if len(parts) == 1 and name in ROOT_INSTRUCTION_NAMES:
        return "root_instruction"
    if len(parts) > 1 and name in ROOT_INSTRUCTION_NAMES:
        return "nested_instruction"
    if relative_posix == ".github/copilot-instructions.md":
        return "root_instruction"
    if relative_posix.startswith((".cursor/rules/", ".github/instructions/", ".windsurf/rules/")):
        return "editor_rule"
    is_skill_tree = (
        relative_posix.startswith(("skills/", ".agents/skills/", ".claude/skills/"))
        or (len(parts) >= 2 and parts[0].endswith("-skill"))
        or (len(parts) >= 4 and parts[0] == "plugins" and parts[2] == "skills")
    )
    if is_skill_tree:
        if name == "SKILL.md":
            return "skill_entry"
        if suffix == ".md":
            return "skill_reference"
        if suffix in {".yaml", ".yml"} and "agents" in parts:
            return "skill_metadata"
        if name == "index.json" and "ai-index" in parts:
            return "skill_metadata"
        return None
    if relative_posix.startswith(("docs/", "doc/", "architecture/", "specs/")) and suffix == ".md":
        return "architecture_doc"
    if len(parts) == 1 and (name in ARCHITECTURE_DOC_NAMES or lower_name.startswith(("readme", "spec", "design", "architecture")) and suffix == ".md"):
        return "readme_doc" if lower_name.startswith("readme") else "architecture_doc"
    return None


def analyze_file_signals(text: str) -> dict[str, object]:
    lines = text.splitlines()
    signals = []
    for signal_kind, pattern in MECHANICAL_PATTERNS:
        matched_lines = [line_no for line_no, line in enumerate(lines, start=1) if pattern.search(line)]
        if matched_lines:
            signals.append({"kind": signal_kind, "count": len(matched_lines), "sample_lines": matched_lines[:5]})
    code_blocks = CODE_FENCE_PATTERN.findall(text)
    fenced_lines = sum(len(block.splitlines()) for block in code_blocks)
    if fenced_lines >= 12:
        signals.append({"kind": "large-code-or-schema-block", "count": len(code_blocks), "fenced_lines": fenced_lines})
    return {
        "bytes": len(text.encode("utf-8")),
        "non_whitespace_chars": len(re.sub(r"\s+", "", text)),
        "lines": len(lines),
        "words": len(text.split()),
        "review_signals": signals,
    }


def collect_inventory(repo_root: Path) -> dict[str, object]:
    root = repo_root.expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"Repository root does not exist: {root}")
    entries = []
    for current, directories, files in os.walk(root, followlinks=False):
        current_path = Path(current)
        directories[:] = sorted(name for name in directories if name not in PRUNED_DIRS and not (current_path / name).is_symlink())
        for filename in sorted(files):
            file_path = current_path / filename
            if file_path.is_symlink():
                continue
            rel_posix = file_path.relative_to(root).as_posix()
            category = classify_agent_file(rel_posix)
            if category is None:
                continue
            text = file_path.read_text(encoding="utf-8", errors="replace")
            metrics = analyze_file_signals(text)
            entries.append({"path": rel_posix, "category": category, **metrics})
    entries.sort(key=lambda item: (-item["bytes"], item["path"]))
    by_category = {}
    for entry in entries:
        bucket = by_category.setdefault(entry["category"], {"files": 0, "bytes": 0, "lines": 0})
        bucket["files"] += 1
        bucket["bytes"] += entry["bytes"]
        bucket["lines"] += entry["lines"]
    return {
        "schema_version": 1,
        "repo_root": str(root),
        "file_count": len(entries),
        "total_bytes": sum(entry["bytes"] for entry in entries),
        "total_lines": sum(entry["lines"] for entry in entries),
        "total_words": sum(entry["words"] for entry in entries),
        "by_category": by_category,
        "files": entries,
    }


def resolve_replacement_text(value: object, spec_dir: Path) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict) and isinstance(value.get("text"), str):
        return value["text"]
    if isinstance(value, dict) and isinstance(value.get("file"), str):
        source = (spec_dir / value["file"]).resolve()
        return source.read_text(encoding="utf-8")
    raise ValueError("Condition replace entries must be a string, {'text': ...}, or {'file': ...}")


def safe_relative_posix(path_text: str) -> str:
    if not isinstance(path_text, str) or not path_text.strip() or "\\" in path_text or path_text.startswith("/"):
        raise ValueError(f"Unsafe relative path: {path_text!r}")
    parts = path_text.split("/")
    if any(part in {"", ".", "..", ".git"} for part in parts):
        raise ValueError(f"Unsafe relative path: {path_text!r}")
    return path_text


def prepare_conditions(repo_root: Path, work_dir: Path, spec_path: Path, replicates: int) -> dict[str, object]:
    root = repo_root.expanduser().resolve()
    work = work_dir.expanduser().resolve()
    spec_file = spec_path.expanduser().resolve()
    if replicates < 0 or replicates > 20:
        raise ValueError("replicates must be between 0 and 20")
    spec = json.loads(spec_file.read_text(encoding="utf-8"))
    if not isinstance(spec, dict) or not isinstance(spec.get("conditions"), dict) or not spec["conditions"]:
        raise ValueError("Spec JSON must define a non-empty 'conditions' object")
    base_ref = str(spec.get("base_ref", "HEAD"))
    base_sha = run_git(root, ["rev-parse", "--verify", f"{base_ref}^{{commit}}"]).stdout.strip()
    work.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": 1,
        "repo_root": str(root),
        "work_dir": str(work),
        "base_ref": base_ref,
        "base_sha": base_sha,
        "replicates": replicates,
        "conditions": {},
        "runs": [],
    }
    for cond_name in sorted(spec["conditions"]):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", cond_name):
            raise ValueError(f"Invalid condition name: {cond_name!r}")
        cond_cfg = spec["conditions"][cond_name]
        deletes = [safe_relative_posix(item) for item in cond_cfg.get("delete", [])]
        replaces = {safe_relative_posix(rel): resolve_replacement_text(val, spec_file.parent) for rel, val in cond_cfg.get("replace", {}).items()}
        declared_paths = set(deletes) | set(replaces)
        cond_wt = work / "conditions" / cond_name
        cond_wt.parent.mkdir(parents=True, exist_ok=True)
        run_git(root, ["worktree", "add", "--detach", str(cond_wt), base_sha])
        for rel in deletes:
            target = cond_wt / rel
            if target.is_dir() and not target.is_symlink():
                shutil.rmtree(target)
            elif target.exists() or target.is_symlink():
                target.unlink()
        for rel, content in replaces.items():
            target = cond_wt / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        run_git(cond_wt, ["add", "-A"])
        run_git(cond_wt, ["-c", "user.name=GuidanceAblation", "-c", "user.email=ablation@local", "commit", "--allow-empty", "-m", f"ablation-condition-{cond_name}"])
        cond_sha = run_git(cond_wt, ["rev-parse", "HEAD"]).stdout.strip()
        diff_names = [line.strip() for line in run_git(cond_wt, ["diff", "--name-only", base_sha, cond_sha]).stdout.splitlines() if line.strip()]
        undeclared = [path for path in diff_names if path not in declared_paths and not any(path.startswith(prefix.rstrip("/") + "/") for prefix in deletes)]
        if undeclared:
            raise ValueError(f"Condition {cond_name} modified undeclared paths: {undeclared}")
        cond_inventory = collect_inventory(cond_wt)
        manifest["conditions"][cond_name] = {
            "description": str(cond_cfg.get("description", cond_name)),
            "worktree": str(cond_wt),
            "commit_sha": cond_sha,
            "deleted": deletes,
            "replaced": sorted(replaces),
            "changed_paths": diff_names,
            "agent_text_files": cond_inventory["file_count"],
            "agent_text_bytes": cond_inventory["total_bytes"],
        }
        for rep_index in range(1, replicates + 1):
            run_id = f"{cond_name}-r{rep_index}"
            run_wt = work / "runs" / run_id
            run_wt.parent.mkdir(parents=True, exist_ok=True)
            run_git(root, ["worktree", "add", "--detach", str(run_wt), cond_sha])
            run_entry = {"run_id": run_id, "condition": cond_name, "replicate": rep_index, "commit_sha": cond_sha, "worktree": str(run_wt), "agent_text_bytes": cond_inventory["total_bytes"]}
            manifest["runs"].append(run_entry)
    manifest_path = work / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def retire_conditions(repo_root: Path, manifest_path: Path) -> dict[str, object]:
    root = repo_root.expanduser().resolve()
    manifest = json.loads(manifest_path.expanduser().resolve().read_text(encoding="utf-8"))
    work_dir = Path(manifest["work_dir"]).resolve()
    targets = [Path(run["worktree"]).resolve() for run in manifest.get("runs", [])]
    targets.extend(Path(cond["worktree"]).resolve() for cond in manifest.get("conditions", {}).values())
    removed = []
    for target in targets:
        if not target.is_relative_to(work_dir):
            raise ValueError(f"Refusing to remove worktree outside manifest work_dir: {target}")
        if target.exists():
            run_git(root, ["worktree", "remove", "--force", str(target)])
            removed.append(str(target))
    run_git(root, ["worktree", "prune"])
    remaining_text = run_git(root, ["worktree", "list", "--porcelain"]).stdout
    leaked = [str(target) for target in targets if f"worktree {target}" in remaining_text]
    return {"schema_version": 1, "removed_count": len(removed), "removed": removed, "remaining_worktrees": leaked, "status": "clean" if not leaked else "pending"}


def extract_opened_paths_from_text(text: str, inventory_paths: list[str], excluded_paths: set[str]) -> tuple[list[str], list[str]]:
    opened = set()
    leaks = set()
    normalized = text.replace("\\", "/")
    for rel_path in inventory_paths:
        if rel_path in normalized:
            opened.add(rel_path)
            if rel_path in excluded_paths:
                leaks.add(rel_path)
    return sorted(opened), sorted(leaks)


def extract_tool_activity_text(event: dict[str, object]) -> str:
    event_type = str(event.get("type", ""))
    item = event.get("item")
    if isinstance(item, dict):
        item_type = str(item.get("type", ""))
        if item_type in {"agent_message", "reasoning"}:
            return ""
        if item_type == "command_execution":
            return str(item.get("command", ""))
        if item_type in {"file_read", "read_file", "file_change", "mcp_tool_call", "tool_use"}:
            parts = [str(item.get(key, "")) for key in ("path", "file_path", "command", "arguments", "input") if item.get(key)]
            changes = item.get("changes")
            if isinstance(changes, list):
                parts.extend(str(change.get("path", "")) for change in changes if isinstance(change, dict))
            return "\n".join(parts)
    if event_type in {"tool_use", "command_execution", "file_read", "read_file"}:
        parts = [str(event.get(key, "")) for key in ("path", "file_path", "command", "arguments", "input") if event.get(key)]
        return "\n".join(parts)
    if any(key in event for key in ("command", "path", "file_path")):
        return "\n".join(str(event.get(key, "")) for key in ("command", "path", "file_path") if event.get(key))
    return ""


def parse_json_events(raw: str, is_jsonl: bool) -> list[str]:
    extracted_chunks = []
    raw_items = [line.strip() for line in raw.splitlines() if line.strip()] if is_jsonl else [raw]
    for item_text in raw_items:
        try:
            parsed = json.loads(item_text)
        except ValueError:
            extracted_chunks.append(item_text)
            continue
        events = parsed if isinstance(parsed, list) else parsed.get("events", [parsed]) if isinstance(parsed, dict) and not is_jsonl else [parsed]
        for event in events:
            if isinstance(event, dict):
                extracted = extract_tool_activity_text(event)
                if extracted:
                    extracted_chunks.append(extracted)
    return extracted_chunks


def read_transcript_activity(run_dir: Path) -> str:
    candidates = [run_dir / name for name in ("transcript.jsonl", "events.jsonl", "transcript.json", "transcript.txt")]
    chunks = []
    for candidate in candidates:
        if not candidate.is_file():
            continue
        raw = candidate.read_text(encoding="utf-8", errors="replace")
        if candidate.suffix in {".jsonl", ".json"}:
            chunks.extend(parse_json_events(raw, candidate.suffix == ".jsonl"))
        else:
            chunks.append(raw)
    return "\n".join(chunks)


def audit_transcripts(runs_dir: Path, inventory_path: Path, manifest_path: Path | None = None) -> dict[str, object]:
    inventory = json.loads(inventory_path.expanduser().resolve().read_text(encoding="utf-8"))
    inv_paths = [entry["path"] for entry in inventory.get("files", [])]
    manifest = json.loads(manifest_path.expanduser().resolve().read_text(encoding="utf-8")) if manifest_path else {}
    cond_deleted = {name: set(cfg.get("deleted", [])) for name, cfg in manifest.get("conditions", {}).items()}
    run_records = []
    if manifest.get("runs"):
        for run in manifest["runs"]:
            run_records.append((run["run_id"], run["condition"], Path(run["worktree"])))
    else:
        for child in sorted(runs_dir.expanduser().resolve().iterdir()):
            if child.is_dir():
                cond_guess = child.name.split("-r", 1)[0]
                run_records.append((child.name, cond_guess, child))
    per_run = []
    open_counts = {path: 0 for path in inv_paths}
    by_condition_opens = {}
    for run_id, condition, run_path in run_records:
        log_dir = runs_dir.expanduser().resolve() / run_id
        activity = read_transcript_activity(log_dir) if log_dir.is_dir() else ""
        if not activity and run_path.is_dir() and run_path != log_dir:
            activity = read_transcript_activity(run_path)
        excluded = set()
        for del_item in cond_deleted.get(condition, set()):
            for path in inv_paths:
                if path == del_item or path.startswith(del_item.rstrip("/") + "/"):
                    excluded.add(path)
        opened, leaks = extract_opened_paths_from_text(activity, inv_paths, excluded)
        for path in opened:
            open_counts[path] += 1
            by_condition_opens.setdefault(condition, {}).setdefault(path, 0)
            by_condition_opens[condition][path] += 1
        per_run.append({
            "run_id": run_id,
            "condition": condition,
            "transcript_bytes": len(activity.encode("utf-8")),
            "opened_files": opened,
            "opened_count": len(opened),
            "leaks": leaks,
            "has_leak": bool(leaks),
        })
    never_opened = sorted(path for path, count in open_counts.items() if count == 0)
    return {
        "schema_version": 1,
        "inventory_file_count": len(inv_paths),
        "run_count": len(per_run),
        "total_leaks": sum(len(item["leaks"]) for item in per_run),
        "never_opened_files": never_opened,
        "open_counts": {path: count for path, count in sorted(open_counts.items()) if count > 0},
        "by_condition_opens": by_condition_opens,
        "per_run": per_run,
    }


def sanitize_diff_text(diff_text: str, forbidden_tokens: list[str]) -> str:
    cleaned = DIFF_INDEX_PATTERN.sub(r"\g<1>0000000..0000000\g<2>", diff_text)
    cleaned = SHA40_PATTERN.sub("<REDACTED_SHA>", cleaned)
    for token in sorted((t for t in set(forbidden_tokens) if len(t) >= 4), key=len, reverse=True):
        cleaned = cleaned.replace(token, "<REDACTED>")
    return cleaned


def collect_run_diff(worktree: Path, base_commit: str) -> tuple[str, list[str]]:
    tracked_diff = run_git(worktree, ["diff", base_commit]).stdout
    untracked_raw = run_git(worktree, ["ls-files", "--others", "--exclude-standard"]).stdout
    ignored_names = {"transcript.jsonl", "events.jsonl", "transcript.json", "transcript.txt"}
    untracked_files = [line.strip() for line in untracked_raw.splitlines() if line.strip() and not line.strip().startswith("Cache/") and Path(line.strip()).name not in ignored_names]
    parts = [tracked_diff] if tracked_diff.strip() else []
    for rel in untracked_files:
        file_path = worktree / rel
        if not file_path.is_file():
            continue
        content = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        body = "\n".join(f"+{line}" for line in content)
        parts.append(f"diff --git a/{rel} b/{rel}\nnew file mode 100644\n--- /dev/null\n+++ b/{rel}\n@@ -0,0 +1,{len(content)} @@\n{body}\n")
    changed = [line.strip() for line in run_git(worktree, ["diff", "--name-only", base_commit]).stdout.splitlines() if line.strip()]
    changed.extend(untracked_files)
    return "\n".join(parts), sorted(set(changed))


def blind_package(manifest_path: Path, out_dir: Path, seed: int) -> dict[str, object]:
    manifest = json.loads(manifest_path.expanduser().resolve().read_text(encoding="utf-8"))
    out = out_dir.expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    runs = list(manifest.get("runs", []))
    if not runs:
        raise ValueError("Manifest contains no runs to blind-package")
    rng = random.Random(seed)
    order = list(range(len(runs)))
    rng.shuffle(order)
    forbidden = [manifest.get("base_sha", ""), manifest.get("work_dir", ""), manifest.get("repo_root", "")]
    for cond_name, cond_cfg in manifest.get("conditions", {}).items():
        forbidden.extend([cond_cfg.get("commit_sha", ""), cond_cfg.get("commit_sha", "")[:12], cond_cfg.get("commit_sha", "")[:7], cond_cfg.get("worktree", ""), f"ablation-condition-{cond_name}"])
    for run in runs:
        forbidden.extend([run["run_id"], run["worktree"]])
    blinding_key = {"schema_version": 1, "seed": seed, "candidates": {}}
    judge_candidates = []
    for slot_index, run_index in enumerate(order, start=1):
        run = runs[run_index]
        candidate_id = f"candidate-{slot_index:02d}"
        raw_diff, changed_files = collect_run_diff(Path(run["worktree"]), run["commit_sha"])
        clean_diff = sanitize_diff_text(raw_diff, forbidden)
        cand_dir = out / candidate_id
        cand_dir.mkdir(parents=True, exist_ok=True)
        diff_file = cand_dir / "diff.patch"
        diff_file.write_text(clean_diff, encoding="utf-8")
        diff_sha = hashlib.sha256(clean_diff.encode("utf-8")).hexdigest()
        judge_candidates.append({
            "candidate_id": candidate_id,
            "diff_path": f"{candidate_id}/diff.patch",
            "changed_files": changed_files,
            "diff_bytes": len(clean_diff.encode("utf-8")),
            "diff_sha256": diff_sha,
        })
        blinding_key["candidates"][candidate_id] = {
            "run_id": run["run_id"],
            "condition": run["condition"],
            "replicate": run["replicate"],
            "agent_text_bytes": run.get("agent_text_bytes", 0),
            "changed_files": changed_files,
            "diff_sha256": diff_sha,
        }
    packet = {"schema_version": 1, "candidate_count": len(judge_candidates), "candidates": judge_candidates}
    (out / "judge_packet.json").write_text(json.dumps(packet, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "blinding_key.json").write_text(json.dumps(blinding_key, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"schema_version": 1, "out_dir": str(out), "candidate_count": len(judge_candidates), "judge_packet": str(out / "judge_packet.json"), "blinding_key": str(out / "blinding_key.json")}


def build_scorecard(grades_path: Path, blinding_key_path: Path, prune_threshold: float, probes_path: Path | None = None, audit_path: Path | None = None) -> dict[str, object]:
    grades = json.loads(grades_path.expanduser().resolve().read_text(encoding="utf-8"))
    key_data = json.loads(blinding_key_path.expanduser().resolve().read_text(encoding="utf-8"))
    probes = json.loads(probes_path.expanduser().resolve().read_text(encoding="utf-8")) if probes_path else {}
    audit = json.loads(audit_path.expanduser().resolve().read_text(encoding="utf-8")) if audit_path else {}
    candidates = key_data.get("candidates", {})
    by_condition = {}
    failure_counts = {}
    for cand_id, meta in sorted(candidates.items()):
        cond = meta["condition"]
        grade = grades.get(cand_id)
        if not isinstance(grade, dict) or not isinstance(grade.get("score"), (int, float)):
            raise ValueError(f"Missing numeric grade for {cand_id}")
        probe = probes.get(cand_id) or probes.get(meta["run_id"])
        row = {
            "candidate_id": cand_id,
            "run_id": meta["run_id"],
            "replicate": meta["replicate"],
            "score": float(grade["score"]),
            "agent_text_bytes": int(meta.get("agent_text_bytes", 0)),
            "probe": probe,
        }
        for mode in grade.get("failure_modes", []):
            key = str(mode).strip()
            if key:
                failure_counts[key] = failure_counts.get(key, 0) + 1
        by_condition.setdefault(cond, []).append(row)
    summary = {}
    for cond, rows in sorted(by_condition.items()):
        scores = [row["score"] for row in rows]
        probe_rows = [row["probe"] for row in rows if isinstance(row["probe"], dict) and row["probe"].get("total", 0) > 0]
        probe_rates = [row["passed"] / row["total"] for row in probe_rows]
        summary[cond] = {
            "replicates": len(rows),
            "agent_text_bytes": rows[0]["agent_text_bytes"],
            "scores": scores,
            "median": round(statistics.median(scores), 3),
            "mean": round(statistics.mean(scores), 3),
            "min": min(scores),
            "max": max(scores),
            "probe_pass_rate": round(statistics.mean(probe_rates), 4) if probe_rates else None,
            "runs": rows,
        }
    ordered_by_size = sorted(summary.items(), key=lambda pair: (pair[1]["agent_text_bytes"], pair[0]))
    decisions = []
    winner = ordered_by_size[0][0]
    for cond_name, stats in ordered_by_size[1:]:
        baseline = summary[winner]
        delta = round(stats["median"] - baseline["median"], 3)
        probe_regressed = stats["probe_pass_rate"] is not None and baseline["probe_pass_rate"] is not None and stats["probe_pass_rate"] < baseline["probe_pass_rate"]
        keep = delta >= prune_threshold and not probe_regressed
        decisions.append({
            "larger_condition": cond_name,
            "smaller_condition": winner,
            "larger_bytes": stats["agent_text_bytes"],
            "smaller_bytes": baseline["agent_text_bytes"],
            "median_delta": delta,
            "prune_threshold": prune_threshold,
            "probe_regressed": probe_regressed,
            "verdict": "KEEP" if keep else "PRUNE",
        })
        if keep:
            winner = cond_name
    recurring_failures = [{"failure_mode": mode, "occurrences": count, "action": "convert_to_test_or_lint"} for mode, count in sorted(failure_counts.items(), key=lambda pair: (-pair[1], pair[0])) if count >= 2]
    return {
        "schema_version": 1,
        "prune_threshold": prune_threshold,
        "recommended_condition": winner,
        "conditions": summary,
        "decisions": decisions,
        "never_opened_files": audit.get("never_opened_files", []),
        "total_leaks": audit.get("total_leaks", 0),
        "recurring_failure_modes": recurring_failures,
    }


def render_scorecard_markdown(card: dict[str, object]) -> str:
    lines = [
        "# Blinded Guidance Ablation Scorecard",
        "",
        f"- Pre-registered prune rule: drop larger text set unless `median(larger) - median(smaller) >= {card['prune_threshold']}`",
        f"- Recommended condition: **{card['recommended_condition']}**",
        f"- Transcript leaks detected: **{card['total_leaks']}**",
        "",
        "## Condition Summary",
        "",
        "| Condition | Agent Text Bytes | Replicates | Scores | Median | Mean | Probe Pass Rate |",
        "| --- | ---: | ---: | --- | ---: | ---: | ---: |",
    ]
    for cond, stats in sorted(card["conditions"].items()):
        probe_text = f"{stats['probe_pass_rate'] * 100:.1f}%" if stats["probe_pass_rate"] is not None else "n/a"
        scores_text = ", ".join(f"{val:g}" for val in stats["scores"])
        lines.append(f"| {cond} | {stats['agent_text_bytes']:,} | {stats['replicates']} | {scores_text} | {stats['median']:g} | {stats['mean']:g} | {probe_text} |")
    lines.extend(["", "## Prune Decisions", ""])
    for item in card["decisions"]:
        lines.append(f"- `{item['larger_condition']}` ({item['larger_bytes']:,} B) vs `{item['smaller_condition']}` ({item['smaller_bytes']:,} B): median delta `{item['median_delta']:+g}` (threshold `{item['prune_threshold']:g}`) -> **{item['verdict']}**")
    if card["never_opened_files"]:
        lines.extend(["", f"## Never-Opened Files ({len(card['never_opened_files'])})", ""])
        for rel in card["never_opened_files"][:40]:
            lines.append(f"- `{rel}`")
    if card["recurring_failure_modes"]:
        lines.extend(["", "## Recurring Failure Modes (Convert to Tests/Lints, Not Prose)", ""])
        for failure in card["recurring_failure_modes"]:
            lines.append(f"- `{failure['failure_mode']}` ({failure['occurrences']} runs) -> `{failure['action']}`")
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    inv_parser = subparsers.add_parser("inventory", help="List all unstructured agent-facing files, byte sizes, and mechanical-rule signals.")
    inv_parser.add_argument("repo_root", type=Path)
    inv_parser.add_argument("--output", type=Path)

    prep_parser = subparsers.add_parser("prepare-conditions", help="Create isolated detached git worktrees for A/B/C text conditions inside task Cache.")
    prep_parser.add_argument("--repo-root", type=Path, required=True)
    prep_parser.add_argument("--work-dir", type=Path, required=True)
    prep_parser.add_argument("--spec", type=Path, required=True)
    prep_parser.add_argument("--replicates", type=int, default=3)

    retire_parser = subparsers.add_parser("retire-conditions", help="Remove detached ablation worktrees and verify absence in git worktree list.")
    retire_parser.add_argument("--repo-root", type=Path, required=True)
    retire_parser.add_argument("--manifest", type=Path, required=True)

    audit_parser = subparsers.add_parser("audit-transcripts", help="Verify which agent-facing files were opened per run and flag cross-condition leaks.")
    audit_parser.add_argument("--runs-dir", type=Path, required=True)
    audit_parser.add_argument("--inventory-json", type=Path, required=True)
    audit_parser.add_argument("--manifest", type=Path)
    audit_parser.add_argument("--output", type=Path)

    blind_parser = subparsers.add_parser("blind-package", help="Strip identifying metadata from diffs and create randomized blinded judge packets.")
    blind_parser.add_argument("--manifest", type=Path, required=True)
    blind_parser.add_argument("--out-dir", type=Path, required=True)
    blind_parser.add_argument("--seed", type=int, default=42)

    score_parser = subparsers.add_parser("scorecard", help="Unblind judge and probe grades, apply pre-registered prune rule, and report scorecard.")
    score_parser.add_argument("--grades-json", type=Path, required=True)
    score_parser.add_argument("--blinding-key", type=Path, required=True)
    score_parser.add_argument("--prune-threshold", type=float, default=2.0)
    score_parser.add_argument("--probes-json", type=Path)
    score_parser.add_argument("--audit-json", type=Path)
    score_parser.add_argument("--markdown-out", type=Path)
    score_parser.add_argument("--output", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "inventory":
        result = collect_inventory(args.repo_root)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    elif args.command == "prepare-conditions":
        result = prepare_conditions(args.repo_root, args.work_dir, args.spec, args.replicates)
    elif args.command == "retire-conditions":
        result = retire_conditions(args.repo_root, args.manifest)
    elif args.command == "audit-transcripts":
        result = audit_transcripts(args.runs_dir, args.inventory_json, args.manifest)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    elif args.command == "blind-package":
        result = blind_package(args.manifest, args.out_dir, args.seed)
    elif args.command == "scorecard":
        result = build_scorecard(args.grades_json, args.blinding_key, args.prune_threshold, args.probes_json, args.audit_json)
        if args.markdown_out:
            args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
            args.markdown_out.write_text(render_scorecard_markdown(result), encoding="utf-8")
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    else:
        raise ValueError(f"Unsupported command: {args.command}")
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
