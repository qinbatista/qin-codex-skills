#!/usr/bin/env python3
"""Inventory agent-facing text, isolate ablation commits, audit transcripts, blind diffs, and score prune rules."""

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
from hidden_process import git_command, hidden_process_options

SCHEMA_VERSION = 1
DEFAULT_EXCLUDED_DIRS = {".git", "Cache", "cache", "node_modules", ".venv", "venv", "dist", "build", "__pycache__"}
ROOT_INSTRUCTION_NAMES = {"AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules"}
SPEC_DOC_NAMES = {"ARCHITECTURE.md", "CONTRIBUTING.md"}
LINK_PATTERN = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
LIST_ITEM_PATTERN = re.compile(r"^\s*(?:[-*]|\d+\.)\s+")
GIT_INDEX_SHA_PATTERN = re.compile(r"(?m)^index [0-9a-f]{7,40}\.\.[0-9a-f]{7,40}( [0-7]{6})?$")
GIT_COMMIT_LINE_PATTERN = re.compile(r"(?m)^(?:commit|From) [0-9a-f]{7,40}\b.*$")
GIT_HEADER_PATTERN = re.compile(r"(?m)^(?:Author|Commit|AuthorDate|CommitDate|Date):.*$")
CACHE_RUN_PATTERN = re.compile(r"Cache/temp-[A-Za-z0-9_.-]+")
POSIX_HOME_PATH_PATTERN = re.compile(r"(?:/(?:Users|home)/[^/\s:'\"`]+)")
WINDOWS_HOME_PATH_PATTERN = re.compile(r"(?:[A-Za-z]:\\Users\\[^\\\s:'\"`]+)")
SHELL_READ_COMMAND_PATTERN = re.compile(r"(?:^|[;&|(\s'\"])(?:cat|head|tail|sed|awk|less|more|nl|wc|rg|grep|bat)\b([^\n;&|)]*)")
PYTHON_OPEN_PATH_PATTERN = re.compile(r"(?:open|Path)\(\s*['\"]([^'\"]+)['\"]")
TOKEN_PATH_PATTERN = re.compile(r"['\"]([^'\"]+)['\"]|([^\s'\"`()<>|;&]+)")
SAFE_TEXT_EXTENSIONS = {".md", ".txt", ".patch", ".diff", ".json", ".jsonl", ".yaml", ".yml", ".toml", ".py", ".ts", ".tsx", ".js", ".jsx", ".cs", ".sh", ".ps1", ".xml", ".html", ".css", ".csv", ".log"}


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normalize_rule_line(line: str) -> str:
    stripped = LIST_ITEM_PATTERN.sub("", line.strip().lower().replace("`", ""))
    collapsed = re.sub(r"\s+", " ", stripped)
    return re.sub(r"[^\w ]+", "", collapsed).strip()


def _extract_bullet_rules(text: str, min_length: int) -> list[tuple[str, str]]:
    rules: list[tuple[str, str]] = []
    inside_fence = False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            inside_fence = not inside_fence
            continue
        if inside_fence or not LIST_ITEM_PATTERN.match(line):
            continue
        normalized = _normalize_rule_line(line)
        if len(normalized) >= min_length:
            rules.append((normalized, line.strip()))
    return rules


def _broken_local_links(text: str, file_path: Path, repo_root: Path) -> list[str]:
    broken: list[str] = []
    for match in LINK_PATTERN.finditer(text):
        raw = match.group(1).strip()
        target = raw.split("#", 1)[0].strip().replace("\\", "/")
        if not target or target.startswith(("#", "~/")) or re.match(r"^[a-z]+://", target):
            continue
        if target.startswith("<") and ">" in target:
            continue
        candidate_relative = (file_path.parent / target).resolve()
        candidate_root = (repo_root / target).resolve()
        if not candidate_relative.exists() and not candidate_root.exists():
            broken.append(raw)
    return sorted(set(broken))


def classify_agent_facing_path(relative_posix: str, extra_globs: tuple[str, ...] = ()) -> str | None:
    parts = Path(relative_posix).parts
    name = parts[-1] if parts else ""
    if relative_posix == ".github/copilot-instructions.md" or name in ROOT_INSTRUCTION_NAMES:
        return "root_instruction"
    if len(parts) >= 3 and parts[0] == ".cursor" and parts[1] == "rules":
        return "cursor_rule"
    if len(parts) >= 3 and parts[0] == ".github" and parts[1] == "instructions" and name.endswith(".md"):
        return "copilot_rule"
    if relative_posix.startswith(("skills/ai-index/", ".agents/skills/ai-index/")):
        if relative_posix.endswith("cache/current.json"):
            return None
        if name.endswith((".md", ".json")):
            return "ai_index"
        return None
    if name == "SKILL.md" and (parts[0] in {"skills", ".agents"} or (len(parts) == 2 and parts[0].endswith("-skill"))):
        return "skill"
    if name.endswith(".md") and "references" in parts:
        if parts[0] in {"skills", ".agents"} or (len(parts) >= 3 and parts[0].endswith("-skill")):
            return "skill"
    if name in SPEC_DOC_NAMES:
        return "spec_doc"
    if name.endswith(".md") and parts and parts[0] in {"docs", "specs"}:
        return "spec_doc"
    for pattern in extra_globs:
        if Path(relative_posix).match(pattern):
            return "spec_doc"
    return None


def is_agent_facing_path(relative_posix: str, extra_globs: tuple[str, ...] = ()) -> bool:
    return classify_agent_facing_path(relative_posix, extra_globs) is not None


def inventory_repo(repo_root: Path, *, include_globs: tuple[str, ...] = (), exclude_dirs: set[str] | None = None) -> dict[str, object]:
    root = repo_root.resolve()
    skipped = DEFAULT_EXCLUDED_DIRS if exclude_dirs is None else exclude_dirs
    files: list[dict[str, object]] = []
    by_category: dict[str, dict[str, int]] = {}
    cross_file_map: dict[str, dict[str, object]] = {}
    for current_dir, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(name for name in dirnames if name not in skipped and not (Path(current_dir) / name).is_symlink())
        for filename in sorted(filenames):
            file_path = Path(current_dir) / filename
            if file_path.is_symlink():
                continue
            relative_posix = file_path.relative_to(root).as_posix()
            category = classify_agent_facing_path(relative_posix, include_globs)
            if category is None:
                continue
            raw_bytes = file_path.read_bytes()
            text = raw_bytes.decode("utf-8", errors="replace")
            byte_count = len(raw_bytes)
            line_count = len(text.splitlines())
            bullets = _extract_bullet_rules(text, 32)
            seen_in_file: dict[str, int] = {}
            for normalized, raw_line in bullets:
                seen_in_file[normalized] = seen_in_file.get(normalized, 0) + 1
                if len(normalized) >= 40:
                    entry = cross_file_map.setdefault(normalized, {"sample": raw_line, "files": set()})
                    entry["files"].add(relative_posix)
            duplicate_bullets = sum(1 for count in seen_in_file.values() if count >= 2)
            broken_links = _broken_local_links(text, file_path, root) if file_path.suffix.lower() == ".md" else []
            files.append({"path": relative_posix, "category": category, "bytes": byte_count, "lines": line_count, "sha256": _sha256_bytes(raw_bytes), "duplicate_bullets": duplicate_bullets, "broken_local_links": broken_links})
            stats = by_category.setdefault(category, {"files": 0, "bytes": 0, "lines": 0})
            stats["files"] += 1
            stats["bytes"] += byte_count
            stats["lines"] += line_count
    files.sort(key=lambda item: (-int(item["bytes"]), str(item["path"])))
    cross_duplicates = sorted(
        [{"sample": str(entry["sample"]), "files": sorted(entry["files"])} for entry in cross_file_map.values() if len(entry["files"]) >= 2],
        key=lambda item: (-len(item["files"]), str(item["sample"])),
    )[:50]
    return {
        "schema_version": SCHEMA_VERSION,
        "repo_root": str(root),
        "file_count": len(files),
        "total_bytes": sum(int(item["bytes"]) for item in files),
        "total_lines": sum(int(item["lines"]) for item in files),
        "by_category": dict(sorted(by_category.items())),
        "files": files,
        "cross_file_duplicates": cross_duplicates,
    }


def render_inventory_markdown(report: dict[str, object]) -> str:
    lines = [
        "# Agent-Facing Text Inventory",
        "",
        f"- Files: {report['file_count']}",
        f"- Total bytes: {report['total_bytes']}",
        f"- Total lines: {report['total_lines']}",
        "",
        "## Bytes by Category",
        "",
        "| Category | Files | Bytes | Lines |",
        "| --- | ---: | ---: | ---: |",
    ]
    for category, stats in report["by_category"].items():
        lines.append(f"| {category} | {stats['files']} | {stats['bytes']} | {stats['lines']} |")
    lines.extend(["", "## Files (Largest First)", "", "| Path | Category | Bytes | Lines | Dup Bullets | Broken Links |", "| --- | --- | ---: | ---: | ---: | ---: |"])
    for item in report["files"]:
        lines.append(f"| `{item['path']}` | {item['category']} | {item['bytes']} | {item['lines']} | {item['duplicate_bullets']} | {len(item['broken_local_links'])} |")
    if report["cross_file_duplicates"]:
        lines.extend(["", "## Cross-File Duplicate Rules", ""])
        for dup in report["cross_file_duplicates"]:
            joined = ", ".join(f"`{path}`" for path in dup["files"])
            lines.append(f"- {joined}: {dup['sample']}")
    lines.extend(["", "## Claim Classification Rubric", "", "- `restates_code_or_types`: delete immediately.", "- `mechanically_enforceable`: convert into a type, linter, compiler check, CI check, or test first, verify it catches the failure, then delete the prose.", "- `irreducible_judgment`: candidate to keep only if concise and justified by blinded ablation."])
    return "\n".join(lines) + "\n"


def _validate_relative_repo_path(path_text: str) -> str:
    normalized = path_text.replace("\\", "/").strip()
    candidate = Path(normalized)
    if not normalized or candidate.is_absolute() or ".." in candidate.parts or ".git" in candidate.parts:
        raise ValueError(f"Unsafe or non-relative condition path: {path_text}")
    return candidate.as_posix()


def _run_git(repo_dir: Path, args: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(git_command("-C", str(repo_dir), *args), capture_output=True, text=True, encoding="utf-8", env=env, timeout=120, **hidden_process_options())
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed in {repo_dir}: {(result.stderr or result.stdout).strip()}")
    return result


def prepare_conditions(repo_root: Path, work_dir: Path, spec: dict[str, object]) -> dict[str, object]:
    if spec.get("schema_version") != SCHEMA_VERSION or not isinstance(spec.get("conditions"), dict) or not spec["conditions"]:
        raise ValueError("Condition spec must define schema_version 1 and a nonempty conditions mapping.")
    root = repo_root.resolve()
    target_work = work_dir.resolve()
    target_work.mkdir(parents=True, exist_ok=True)
    base_ref = str(spec.get("base_ref") or "HEAD")
    replicates = int(spec.get("replicates", 3))
    if replicates < 1:
        raise ValueError("replicates must be at least 1.")
    extra_globs = tuple(str(item) for item in spec.get("include_globs", ()))
    allowlist_raw = spec.get("agent_text_allowlist")
    allowlist = {_validate_relative_repo_path(str(item)) for item in allowlist_raw} if isinstance(allowlist_raw, list) else None

    base_sha = _run_git(root, ["rev-parse", "--verify", f"{base_ref}^{{commit}}"]).stdout.strip()
    snapshot_dir = target_work / "base_snapshot"
    if snapshot_dir.exists():
        shutil.rmtree(snapshot_dir)
    snapshot_dir.mkdir(parents=True)
    archive_path = target_work / "base_snapshot.tar"
    _run_git(root, ["archive", "--format=tar", "-o", str(archive_path), base_sha])
    shutil.unpack_archive(str(archive_path), str(snapshot_dir), format="tar")
    archive_path.unlink()

    git_env = {**os.environ, "GIT_AUTHOR_NAME": "Eval Runner", "GIT_AUTHOR_EMAIL": "eval@example.invalid", "GIT_COMMITTER_NAME": "Eval Runner", "GIT_COMMITTER_EMAIL": "eval@example.invalid", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    prepared_conditions: dict[str, dict[str, object]] = {}
    for condition_name, condition_cfg in spec["conditions"].items():
        if not isinstance(condition_cfg, dict):
            raise ValueError(f"Condition {condition_name!r} must be an object.")
        removals = [_validate_relative_repo_path(str(item)) for item in condition_cfg.get("remove", ())]
        replacements_raw = condition_cfg.get("replace", {})
        if not isinstance(replacements_raw, dict):
            raise ValueError(f"Condition {condition_name!r} replace must be a mapping.")
        replacements = {_validate_relative_repo_path(str(path_key)): str(content) for path_key, content in replacements_raw.items()}
        for touched in (*removals, *replacements):
            if allowlist is not None and touched not in allowlist:
                raise ValueError(f"Condition {condition_name!r} touches path outside agent_text_allowlist: {touched}")
            if allowlist is None and not is_agent_facing_path(touched, extra_globs):
                raise ValueError(f"Condition {condition_name!r} may only modify agent-facing text, got: {touched}")

        condition_repo = target_work / "conditions" / condition_name / "repo"
        if condition_repo.exists():
            shutil.rmtree(condition_repo)
        shutil.copytree(snapshot_dir, condition_repo)
        for rel_remove in removals:
            victim = condition_repo / rel_remove
            if victim.is_file():
                victim.unlink()
            elif victim.is_dir():
                shutil.rmtree(victim)
        for rel_replace, replacement_text in replacements.items():
            destination = condition_repo / rel_replace
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(replacement_text, encoding="utf-8")

        _run_git(condition_repo, ["init", "-b", "eval"], env=git_env)
        _run_git(condition_repo, ["add", "-A"], env=git_env)
        _run_git(condition_repo, ["commit", "-q", "-m", "Eval snapshot"], env=git_env)
        condition_sha = _run_git(condition_repo, ["rev-parse", "HEAD"], env=git_env).stdout.strip()
        inv = inventory_repo(condition_repo, include_globs=extra_globs)

        replicate_dirs: list[dict[str, object]] = []
        for replicate_index in range(1, replicates + 1):
            replicate_dir = target_work / "replicates" / f"{condition_name}-r{replicate_index}"
            if replicate_dir.exists():
                shutil.rmtree(replicate_dir)
            shutil.copytree(condition_repo, replicate_dir)
            replicate_dirs.append({"replicate": replicate_index, "worktree": str(replicate_dir)})
        prepared_conditions[condition_name] = {
            "description": str(condition_cfg.get("description", "")),
            "base_sha": base_sha,
            "commit_sha": condition_sha,
            "condition_bytes": int(inv["total_bytes"]),
            "condition_files": [str(item["path"]) for item in inv["files"]],
            "replicates": replicate_dirs,
        }

    shutil.rmtree(snapshot_dir)
    result = {"schema_version": SCHEMA_VERSION, "repo_root": str(root), "base_sha": base_sha, "work_dir": str(target_work), "conditions": prepared_conditions}
    (target_work / "prepared_conditions.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def _normalize_candidate_path(raw_value: str, repo_root: Path) -> tuple[str | None, str]:
    cleaned = raw_value.strip().strip("\"'`(),;:")
    if not cleaned:
        return None, ""
    expanded = cleaned.replace("\\", "/")
    home_posix = Path.home().resolve().as_posix()
    if expanded.startswith("~/"):
        expanded = home_posix + expanded[1:]
    repo_posix = repo_root.resolve().as_posix().rstrip("/")
    if expanded == repo_posix or expanded.startswith(repo_posix + "/"):
        return expanded[len(repo_posix) :].lstrip("/"), expanded
    if not expanded.startswith("/") and not re.match(r"^[A-Za-z]:/", expanded):
        candidate = Path(expanded)
        if ".." not in candidate.parts:
            return candidate.as_posix().lstrip("./"), expanded
    return None, expanded


def _extract_command_paths(command_text: str) -> list[str]:
    extracted: list[str] = []
    for match in SHELL_READ_COMMAND_PATTERN.finditer(command_text):
        tail = match.group(1)
        for token_match in TOKEN_PATH_PATTERN.finditer(tail):
            token = (token_match.group(1) or token_match.group(2) or "").strip("'\"")
            if token and not token.startswith("-"):
                extracted.append(token)
    for match in PYTHON_OPEN_PATH_PATTERN.finditer(command_text):
        extracted.append(match.group(1))
    for token_match in TOKEN_PATH_PATTERN.finditer(command_text):
        token = (token_match.group(1) or token_match.group(2) or "").strip("'\"")
        if token and ("/.codex" in token or "/.agents/skills" in token or "/.claude" in token or "/.gemini/config" in token or token.endswith((".md", ".mdc", ".cursorrules", "index.json"))):
            extracted.append(token)
    return extracted


def _walk_json_events(node: object, tool_paths: list[str], prompt_texts: list[str], *, in_tool_context: bool = False) -> None:
    if isinstance(node, dict):
        event_type = str(node.get("type") or node.get("role") or node.get("name") or "").lower()
        is_tool = in_tool_context or any(key in node for key in ("tool_name", "function", "arguments", "command", "cmd", "file_path", "Path", "target_file")) or "tool" in event_type or "command" in event_type
        if event_type in {"system", "developer", "instructions"}:
            for field in ("content", "text", "message"):
                if isinstance(node.get(field), str):
                    prompt_texts.append(node[field])
        for key, value in node.items():
            key_lower = str(key).lower()
            if isinstance(value, str):
                if key_lower in {"path", "file_path", "target_file", "filename", "file"}:
                    tool_paths.append(value)
                elif key_lower in {"command", "cmd", "commandline", "command_line"}:
                    tool_paths.extend(_extract_command_paths(value))
                elif key_lower == "arguments":
                    try:
                        parsed = json.loads(value)
                    except json.JSONDecodeError:
                        tool_paths.extend(_extract_command_paths(value))
                    else:
                        _walk_json_events(parsed, tool_paths, prompt_texts, in_tool_context=True)
                elif key_lower in {"system_prompt", "developer_instructions"}:
                    prompt_texts.append(value)
            elif isinstance(value, list) and key_lower in {"files", "paths"}:
                for item in value:
                    if isinstance(item, str):
                        tool_paths.append(item)
            else:
                _walk_json_events(value, tool_paths, prompt_texts, in_tool_context=is_tool)
    elif isinstance(node, list):
        for item in node:
            _walk_json_events(item, tool_paths, prompt_texts, in_tool_context=in_tool_context)


def audit_transcript(
    transcript_path: Path,
    repo_root: Path,
    condition_files: list[str],
    *,
    all_repo_agent_files: list[str] | None = None,
    forbidden_prefixes: list[str] | None = None,
    leak_markers: list[str] | None = None,
) -> dict[str, object]:
    text = transcript_path.read_text(encoding="utf-8", errors="replace")
    tool_paths: list[str] = []
    prompt_texts: list[str] = []
    total_events = 0
    stripped = text.strip()
    if stripped.startswith("[") or stripped.startswith("{"):
        parsed_any = False
        try:
            payload = json.loads(stripped)
            _walk_json_events(payload, tool_paths, prompt_texts)
            total_events = len(payload) if isinstance(payload, list) else 1
            parsed_any = True
        except json.JSONDecodeError:
            for line in text.splitlines():
                line_stripped = line.strip()
                if not line_stripped:
                    continue
                try:
                    event = json.loads(line_stripped)
                except json.JSONDecodeError:
                    tool_paths.extend(_extract_command_paths(line_stripped))
                else:
                    parsed_any = True
                    total_events += 1
                    _walk_json_events(event, tool_paths, prompt_texts)
        if not parsed_any:
            tool_paths.extend(_extract_command_paths(text))
    else:
        for line in text.splitlines():
            tool_paths.extend(_extract_command_paths(line))
            total_events += 1

    condition_set = {_validate_relative_repo_path(path) for path in condition_files}
    if all_repo_agent_files is not None:
        all_agent_set = {_validate_relative_repo_path(path) for path in all_repo_agent_files}
    else:
        all_agent_set = {str(item["path"]) for item in inventory_repo(repo_root)["files"]}

    home_posix = Path.home().resolve().as_posix().rstrip("/")
    default_forbidden = [
        "~/.codex",
        "~/.agents/skills",
        "~/.claude",
        "~/.gemini/config",
        f"{home_posix}/.codex",
        f"{home_posix}/.agents/skills",
        f"{home_posix}/.claude",
        f"{home_posix}/.gemini/config",
    ]
    effective_forbidden = list(dict.fromkeys([*default_forbidden, *(forbidden_prefixes or [])]))
    effective_markers = list(leak_markers or ())

    opened_condition: set[str] = set()
    leaks: list[dict[str, str]] = []
    seen_leaks: set[tuple[str, str]] = set()
    for raw_path in tool_paths:
        rel_path, expanded = _normalize_candidate_path(raw_path, repo_root)
        if not expanded:
            continue
        for prefix in effective_forbidden:
            prefix_norm = prefix.replace("\\", "/").rstrip("/")
            if expanded == prefix_norm or expanded.startswith(prefix_norm + "/"):
                key = ("forbidden_prefix", expanded)
                if key not in seen_leaks:
                    seen_leaks.add(key)
                    leaks.append({"kind": "forbidden_prefix", "target": expanded, "detail": f"Matched forbidden prefix {prefix}"})
        if rel_path is None:
            continue
        if rel_path in condition_set:
            opened_condition.add(rel_path)
        elif rel_path in all_agent_set:
            key = ("out_of_condition_doc", rel_path)
            if key not in seen_leaks:
                seen_leaks.add(key)
                leaks.append({"kind": "out_of_condition_doc", "target": rel_path, "detail": "Opened repo agent-facing file excluded from this condition"})

    joined_prompts = "\n".join(prompt_texts)
    for marker in effective_markers:
        if marker and marker in joined_prompts:
            key = ("system_prompt_leak", marker)
            if key not in seen_leaks:
                seen_leaks.add(key)
                leaks.append({"kind": "system_prompt_leak", "target": marker, "detail": "Leak marker found in system/developer prompt"})

    opened_sorted = sorted(opened_condition)
    never_opened = sorted(condition_set - opened_condition)
    return {
        "schema_version": SCHEMA_VERSION,
        "transcript_path": str(transcript_path),
        "total_events": total_events,
        "opened_condition_files": opened_sorted,
        "never_opened_condition_files": never_opened,
        "leak_detected": bool(leaks),
        "leaks": leaks,
    }


def _sanitize_text(text: str, exact_redactions: list[str], condition_labels: list[str]) -> str:
    sanitized = GIT_INDEX_SHA_PATTERN.sub("index [REDACTED_SHA]..[REDACTED_SHA]", text)
    sanitized = GIT_COMMIT_LINE_PATTERN.sub("commit [REDACTED_SHA]", sanitized)
    sanitized = GIT_HEADER_PATTERN.sub("[REDACTED_HEADER]", sanitized)
    sanitized = CACHE_RUN_PATTERN.sub("Cache/[REDACTED_RUN]", sanitized)
    sanitized = POSIX_HOME_PATH_PATTERN.sub("/[REDACTED_HOME]", sanitized)
    sanitized = WINDOWS_HOME_PATH_PATTERN.sub(r"C:\[REDACTED_HOME]", sanitized)
    for term in sorted({item for item in exact_redactions if item}, key=len, reverse=True):
        sanitized = re.sub(re.escape(term), "[REDACTED]", sanitized, flags=re.IGNORECASE)
    for label in sorted({item for item in condition_labels if item}, key=len, reverse=True):
        sanitized = re.sub(rf"\b(?:condition|cond)[-_ ]?{re.escape(label)}\b", "[REDACTED_CONDITION]", sanitized, flags=re.IGNORECASE)
        if len(label) >= 4:
            sanitized = re.sub(rf"\b{re.escape(label)}\b", "[REDACTED_CONDITION]", sanitized, flags=re.IGNORECASE)
    return sanitized


def _verify_blind_packet_clean(packet_dir: Path, forbidden_literals: list[str]) -> list[str]:
    violations: list[str] = []
    for path in sorted(packet_dir.rglob("*")):
        if not path.is_file():
            continue
        content = path.read_text(encoding="utf-8", errors="replace")
        if CACHE_RUN_PATTERN.search(content):
            violations.append(f"{path.name}: contains unredacted Cache/temp-* run path")
        lowered = content.casefold()
        for literal in forbidden_literals:
            if literal and literal.casefold() in lowered:
                violations.append(f"{path.name}: contains unredacted identifier {literal!r}")
    return violations


def blind_runs(manifest_path: Path, output_dir: Path, *, seed: int | None = None, extra_redactions: tuple[str, ...] = ()) -> dict[str, object]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    runs = manifest.get("runs")
    if manifest.get("schema_version") != SCHEMA_VERSION or not isinstance(runs, list) or not runs:
        raise ValueError("Runs manifest must contain schema_version 1 and a nonempty runs list.")
    manifest_base = manifest_path.resolve().parent
    out = output_dir.resolve()
    packets_root = out / "judge_packets"
    if packets_root.exists():
        shutil.rmtree(packets_root)
    packets_root.mkdir(parents=True)

    redact_terms = [str(item) for item in manifest.get("redact_terms", ())] + list(extra_redactions)
    condition_labels = sorted({str(run["condition"]) for run in runs})
    global_exact = list(redact_terms)
    for run in runs:
        for key in ("branch", "commit_sha"):
            value = str(run.get(key) or "").strip()
            if value:
                global_exact.append(value)
                if key == "commit_sha" and len(value) >= 7:
                    global_exact.append(value[:7])

    order = list(range(len(runs)))
    rng = random.Random(seed) if seed is not None else random.SystemRandom()
    rng.shuffle(order)

    judge_entries: list[dict[str, object]] = []
    key_entries: dict[str, dict[str, object]] = {}
    strict_forbidden = [term for term in global_exact if len(term) >= 4]
    for position, run_index in enumerate(order, start=1):
        run = runs[run_index]
        blind_id = f"sample-{position:02d}"
        packet_dir = packets_root / blind_id
        packet_dir.mkdir(parents=True)

        diff_raw_path = Path(str(run["diff_path"]))
        diff_file = diff_raw_path if diff_raw_path.is_absolute() else (manifest_base / diff_raw_path)
        diff_text = diff_file.read_text(encoding="utf-8", errors="replace")
        sanitized_diff = _sanitize_text(diff_text, global_exact, condition_labels)
        (packet_dir / "diff.patch").write_text(sanitized_diff, encoding="utf-8")

        sanitized_artifacts: list[dict[str, object]] = []
        for artifact_index, raw_artifact in enumerate(run.get("artifact_paths", ()), start=1):
            artifact_path = Path(str(raw_artifact))
            resolved = artifact_path if artifact_path.is_absolute() else (manifest_base / artifact_path)
            raw_bytes = resolved.read_bytes()
            safe_name = f"artifact-{artifact_index:02d}{resolved.suffix.lower() or '.txt'}"
            if resolved.suffix.lower() in SAFE_TEXT_EXTENSIONS:
                artifact_text = _sanitize_text(raw_bytes.decode("utf-8", errors="replace"), global_exact, condition_labels)
                (packet_dir / safe_name).write_text(artifact_text, encoding="utf-8")
                sanitized_artifacts.append({"file": f"judge_packets/{blind_id}/{safe_name}", "kind": "text", "bytes": len(artifact_text.encode("utf-8"))})
            else:
                sanitized_artifacts.append({"file": safe_name, "kind": "binary_digest", "bytes": len(raw_bytes), "sha256": _sha256_bytes(raw_bytes)})

        leak_violations = _verify_blind_packet_clean(packet_dir, strict_forbidden)
        if leak_violations:
            shutil.rmtree(packets_root)
            raise ValueError("Blind packet sanitization failed leak check: " + "; ".join(leak_violations))

        judge_entries.append({"blind_id": blind_id, "task_id": str(run.get("task_id", "task")), "diff_file": f"judge_packets/{blind_id}/diff.patch", "artifacts": sanitized_artifacts})
        key_entries[blind_id] = {"condition": str(run["condition"]), "replicate": int(run["replicate"]), "task_id": str(run.get("task_id", "task")), "run_index": run_index}

    judge_manifest = {"schema_version": SCHEMA_VERSION, "rubric": str(manifest.get("rubric", "")), "samples": judge_entries}
    sealed_key = {"schema_version": SCHEMA_VERSION, "samples": key_entries}
    (out / "judge_manifest.json").write_text(json.dumps(judge_manifest, indent=2) + "\n", encoding="utf-8")
    (out / "sealed_key.json").write_text(json.dumps(sealed_key, indent=2) + "\n", encoding="utf-8")
    return {"schema_version": SCHEMA_VERSION, "sample_count": len(judge_entries), "judge_manifest": str(out / "judge_manifest.json"), "sealed_key": str(out / "sealed_key.json")}


def evaluate_scorecard(
    key_path: Path,
    grades_path: Path,
    manifest_path: Path,
    prune_rule_path: Path,
    *,
    output_md: Path | None = None,
    output_json: Path | None = None,
) -> dict[str, object]:
    sealed_key = json.loads(key_path.read_text(encoding="utf-8"))
    grades_payload = json.loads(grades_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    prune_rule = json.loads(prune_rule_path.read_text(encoding="utf-8"))

    key_samples: dict[str, dict[str, object]] = sealed_key["samples"]
    grade_rows = grades_payload["grades"] if isinstance(grades_payload, dict) else grades_payload
    grades_by_id: dict[str, dict[str, object]] = {}
    for row in grade_rows:
        blind_id = str(row["blind_id"])
        if blind_id not in key_samples:
            raise ValueError(f"Unknown blind_id in grades: {blind_id}")
        if blind_id in grades_by_id:
            raise ValueError(f"Duplicate blind_id in grades: {blind_id}")
        grades_by_id[blind_id] = row
    missing_ids = sorted(set(key_samples) - set(grades_by_id))
    if missing_ids:
        raise ValueError(f"Missing grades for blind samples: {', '.join(missing_ids)}")

    runs = manifest["runs"]
    condition_bytes_map = {str(key): int(value) for key, value in manifest.get("condition_bytes", {}).items()}
    condition_files_map = {str(key): list(value) for key, value in manifest.get("condition_files", {}).items()}

    grouped: dict[str, list[dict[str, object]]] = {}
    global_failure_modes: dict[str, int] = {}
    for blind_id, key_info in key_samples.items():
        condition = str(key_info["condition"])
        run_info = runs[int(key_info["run_index"])]
        grade = grades_by_id[blind_id]
        transcript_audit = run_info.get("transcript_audit") or {}
        leaks = list(transcript_audit.get("leaks") or ())
        leak_detected = bool(transcript_audit.get("leak_detected") or leaks)
        probe_passed = bool(run_info.get("probe_passed", True))
        failure_modes = [str(item).strip() for item in grade.get("failure_modes", ()) if str(item).strip()]
        for mode in failure_modes:
            global_failure_modes[mode] = global_failure_modes.get(mode, 0) + 1
        grouped.setdefault(condition, []).append({
            "blind_id": blind_id,
            "replicate": int(key_info["replicate"]),
            "task_id": str(key_info["task_id"]),
            "score": float(grade["score"]),
            "probe_passed": probe_passed,
            "leak_detected": leak_detected,
            "leaks": leaks,
            "opened_condition_files": list(transcript_audit.get("opened_condition_files") or ()),
            "never_opened_condition_files": list(transcript_audit.get("never_opened_condition_files") or ()),
            "failure_modes": failure_modes,
        })

    condition_summaries: dict[str, dict[str, object]] = {}
    for condition, rows in sorted(grouped.items()):
        scores = [float(row["score"]) for row in rows]
        leak_rows = [row for row in rows if row["leak_detected"]]
        probe_passes = sum(1 for row in rows if row["probe_passed"])
        declared_files = set(condition_files_map.get(condition, ()))
        for row in rows:
            declared_files.update(row["opened_condition_files"])
            declared_files.update(row["never_opened_condition_files"])
        open_counts = {file_path: 0 for file_path in sorted(declared_files)}
        for row in rows:
            for opened in set(row["opened_condition_files"]):
                open_counts[opened] = open_counts.get(opened, 0) + 1
        never_opened = sorted(file_path for file_path, count in open_counts.items() if count == 0)
        condition_summaries[condition] = {
            "condition": condition,
            "bytes": condition_bytes_map.get(condition, 0),
            "replicates": len(rows),
            "valid_replicates": len(rows) - len(leak_rows),
            "scores": scores,
            "median_score": round(statistics.median(scores), 4),
            "min_score": min(scores),
            "max_score": max(scores),
            "probe_passed_count": probe_passes,
            "probe_pass_rate": round(probe_passes / len(rows), 4),
            "leak_count": len(leak_rows),
            "opened_file_counts": open_counts,
            "never_opened_files": never_opened,
        }

    min_replicates = int(prune_rule.get("min_replicates", 3))
    require_zero_leaks = bool(prune_rule.get("require_zero_leaks", True))
    require_probe_non_regression = bool(prune_rule.get("require_probe_non_regression", True))
    decisions: list[dict[str, object]] = []
    for comparison in prune_rule.get("comparisons", ()):
        larger_name = str(comparison["larger"])
        smaller_name = str(comparison["smaller"])
        min_delta = float(comparison["min_median_delta"])
        larger = condition_summaries[larger_name]
        smaller = condition_summaries[smaller_name]
        median_delta = round(float(larger["median_score"]) - float(smaller["median_score"]), 4)
        byte_delta = int(larger["bytes"]) - int(smaller["bytes"])
        if require_zero_leaks and (int(larger["leak_count"]) > 0 or int(smaller["leak_count"]) > 0):
            verdict, reason = "INVALID_LEAK", "Transcript leak invalidated isolation; fix leaks and rerun before keeping extra text."
        elif int(larger["valid_replicates"]) < min_replicates or int(smaller["valid_replicates"]) < min_replicates:
            verdict, reason = "UNDERPOWERED", f"Need at least {min_replicates} clean replicates per condition before deciding."
        elif require_probe_non_regression and float(larger["probe_pass_rate"]) < float(smaller["probe_pass_rate"]):
            verdict, reason = "PRUNE", f"Larger text set regressed automated probe pass rate ({larger['probe_pass_rate']} < {smaller['probe_pass_rate']})."
        elif median_delta < min_delta:
            verdict, reason = "PRUNE", f"Median gain {median_delta:+.2f} did not meet pre-registered threshold +{min_delta:.2f}."
        else:
            verdict, reason = "KEEP", f"Median gain {median_delta:+.2f} met pre-registered threshold +{min_delta:.2f} with zero leaks and no probe regression."
        decisions.append({
            "larger": larger_name,
            "smaller": smaller_name,
            "byte_delta": byte_delta,
            "larger_median": larger["median_score"],
            "smaller_median": smaller["median_score"],
            "median_delta": median_delta,
            "min_median_delta": min_delta,
            "verdict": verdict,
            "reason": reason,
        })

    recurring_failures = [
        {"failure_mode": mode, "count": count, "action": "convert_to_test_or_lint_not_prose"}
        for mode, count in sorted(global_failure_modes.items(), key=lambda item: (-item[1], item[0]))
        if count >= 2
    ]
    scorecard = {
        "schema_version": SCHEMA_VERSION,
        "pre_registered_rule": {"min_replicates": min_replicates, "require_zero_leaks": require_zero_leaks, "require_probe_non_regression": require_probe_non_regression},
        "conditions": condition_summaries,
        "decisions": decisions,
        "recurring_failure_modes": recurring_failures,
    }
    if output_json is not None:
        output_json.parent.mkdir(parents=True, exist_ok=True)
        output_json.write_text(json.dumps(scorecard, indent=2) + "\n", encoding="utf-8")
    if output_md is not None:
        output_md.parent.mkdir(parents=True, exist_ok=True)
        output_md.write_text(render_scorecard_markdown(scorecard), encoding="utf-8")
    return scorecard


def render_scorecard_markdown(scorecard: dict[str, object]) -> str:
    lines = [
        "# Blinded Agent-Text Ablation Scorecard",
        "",
        "## Condition Summary",
        "",
        "| Condition | Bytes | Replicates | Median Score | Range | Probe Pass Rate | Leaks |",
        "| --- | ---: | ---: | ---: | --- | ---: | ---: |",
    ]
    for name, summary in scorecard["conditions"].items():
        probe_pct = f"{float(summary['probe_pass_rate']) * 100:.0f}% ({summary['probe_passed_count']}/{summary['replicates']})"
        lines.append(f"| {name} | {summary['bytes']} | {summary['replicates']} | {summary['median_score']:.2f} | {summary['min_score']:.2f}-{summary['max_score']:.2f} | {probe_pct} | {summary['leak_count']} |")
    lines.extend(["", "## Pre-Registered Prune Decisions", "", "| Comparison | Extra Bytes | Median Delta | Threshold | Verdict | Reason |", "| --- | ---: | ---: | ---: | --- | --- |"])
    for decision in scorecard["decisions"]:
        lines.append(f"| {decision['larger']} vs {decision['smaller']} | {decision['byte_delta']:+d} | {decision['median_delta']:+.2f} | +{decision['min_median_delta']:.2f} | **{decision['verdict']}** | {decision['reason']} |")
    lines.extend(["", "## Never-Opened Docs and Skills", ""])
    any_unopened = False
    for name, summary in scorecard["conditions"].items():
        if summary["never_opened_files"]:
            any_unopened = True
            joined = ", ".join(f"`{path}`" for path in summary["never_opened_files"])
            lines.append(f"- Condition `{name}`: {joined}")
    if not any_unopened:
        lines.append("- None (every declared file was opened in at least one replicate).")
    lines.extend(["", "## Recurring Failure Modes (Convert to Tests or Lints, Not New Prose)", ""])
    if scorecard["recurring_failure_modes"]:
        for item in scorecard["recurring_failure_modes"]:
            lines.append(f"- `{item['failure_mode']}` ({item['count']} replicates) -> add automated test, lint, or type check.")
    else:
        lines.append("- None recorded across 2 or more replicates.")
    return "\n".join(lines) + "\n"


def _parse_file_list(value: str) -> list[str]:
    stripped = value.strip()
    if not stripped:
        return []
    candidate = Path(stripped)
    if candidate.is_file():
        loaded = json.loads(candidate.read_text(encoding="utf-8"))
        if isinstance(loaded, list):
            return [str(item) for item in loaded]
    if stripped.startswith("["):
        return [str(item) for item in json.loads(stripped)]
    return [item.strip() for item in stripped.split(",") if item.strip()]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit unstructured agent-facing text and run blinded ablation evaluation steps.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    inv_parser = subparsers.add_parser("inventory", help="Inventory unstructured agent-facing files and byte budgets.")
    inv_parser.add_argument("repo_root", type=Path)
    inv_parser.add_argument("--include-glob", action="append", default=[])
    inv_parser.add_argument("--format", choices=("json", "markdown"), default="json")
    inv_parser.add_argument("--output", type=Path)

    prep_parser = subparsers.add_parser("prepare-conditions", help="Create clean isolated Git snapshots differing only in agent-facing text.")
    prep_parser.add_argument("--repo-root", type=Path, required=True)
    prep_parser.add_argument("--work-dir", type=Path, required=True)
    prep_parser.add_argument("--spec", type=Path, required=True)

    audit_parser = subparsers.add_parser("audit-transcript", help="Audit a replicate transcript for opened docs, dead context, and leaks.")
    audit_parser.add_argument("transcript_path", type=Path)
    audit_parser.add_argument("--repo-root", type=Path, required=True)
    audit_parser.add_argument("--condition-files", required=True, help="JSON list, JSON file path, or comma-separated repo-relative paths.")
    audit_parser.add_argument("--all-repo-agent-files", help="Optional JSON list, JSON file path, or comma-separated repo-relative paths.")
    audit_parser.add_argument("--forbidden-prefix", action="append", default=[])
    audit_parser.add_argument("--leak-marker", action="append", default=[])
    audit_parser.add_argument("--output", type=Path)

    blind_parser = subparsers.add_parser("blind", help="Strip identifying metadata and create blinded judge packets.")
    blind_parser.add_argument("manifest_path", type=Path)
    blind_parser.add_argument("--output-dir", type=Path, required=True)
    blind_parser.add_argument("--seed", type=int)
    blind_parser.add_argument("--redact", action="append", default=[])

    score_parser = subparsers.add_parser("scorecard", help="Unblind judge grades and evaluate pre-registered prune rules.")
    score_parser.add_argument("--key", type=Path, required=True)
    score_parser.add_argument("--grades", type=Path, required=True)
    score_parser.add_argument("--manifest", type=Path, required=True)
    score_parser.add_argument("--prune-rule", type=Path, required=True)
    score_parser.add_argument("--output-md", type=Path)
    score_parser.add_argument("--output-json", type=Path)

    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "inventory":
        report = inventory_repo(args.repo_root, include_globs=tuple(args.include_glob))
        rendered = render_inventory_markdown(report) if args.format == "markdown" else json.dumps(report, indent=2) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        return 0
    if args.command == "prepare-conditions":
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        result = prepare_conditions(args.repo_root, args.work_dir, spec)
        print(json.dumps(result, indent=2))
        return 0
    if args.command == "audit-transcript":
        all_files = _parse_file_list(args.all_repo_agent_files) if args.all_repo_agent_files else None
        result = audit_transcript(args.transcript_path, args.repo_root, _parse_file_list(args.condition_files), all_repo_agent_files=all_files, forbidden_prefixes=args.forbidden_prefix, leak_markers=args.leak_marker)
        rendered = json.dumps(result, indent=2) + "\n"
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        return 1 if result["leak_detected"] else 0
    if args.command == "blind":
        result = blind_runs(args.manifest_path, args.output_dir, seed=args.seed, extra_redactions=tuple(args.redact))
        print(json.dumps(result, indent=2))
        return 0
    scorecard = evaluate_scorecard(args.key, args.grades, args.manifest, args.prune_rule, output_md=args.output_md, output_json=args.output_json)
    print(json.dumps(scorecard, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
