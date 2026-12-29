import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "workflow-skill" / "scripts"))
from task_artifact_paths import task_artifact_scope

sys.path.insert(0, str(REPO_ROOT / "code-skill" / "scripts"))
from hidden_process import git_command, hidden_process_options

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "agent_text_eval.py"
SPEC = importlib.util.spec_from_file_location("agent_text_eval_test_module", SCRIPT_PATH)
EVAL_MOD = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = EVAL_MOD
SPEC.loader.exec_module(EVAL_MOD)


class AgentTextEvalTests(unittest.TestCase):
    def setUp(self):
        scope = task_artifact_scope(REPO_ROOT, "agent-text-eval-tests")
        self.cache = scope.__enter__()
        self.addCleanup(scope.__exit__, None, None, None)

    def _run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPT_PATH), *args], capture_output=True, text=True, encoding="utf-8", timeout=30, **hidden_process_options())

    def _init_sample_repo(self, repo: Path) -> None:
        repo.mkdir(parents=True, exist_ok=True)
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
        repeated = "- Always validate external JSON payloads before writing to disk."
        (repo / "AGENTS.md").write_text(f"# Root Rules\n\n{repeated}\n{repeated}\nSee [missing](docs/nope.md).\n", encoding="utf-8")
        (repo / "CLAUDE.md").write_text(f"# Claude Rules\n\n{repeated}\n", encoding="utf-8")
        (repo / ".cursor" / "rules").mkdir(parents=True)
        (repo / ".cursor" / "rules" / "style.mdc").write_text("Keep functions focused.\n", encoding="utf-8")
        (repo / ".github").mkdir()
        (repo / ".github" / "copilot-instructions.md").write_text("Use strict types.\n", encoding="utf-8")
        (repo / "skills" / "demo-skill").mkdir(parents=True)
        (repo / "skills" / "demo-skill" / "SKILL.md").write_text("---\nname: demo-skill\ndescription: Demo.\n---\n# Demo\n", encoding="utf-8")
        (repo / "docs").mkdir()
        (repo / "docs" / "architecture.md").write_text("# Architecture\n", encoding="utf-8")
        (repo / "Cache" / "temp-ignored").mkdir(parents=True)
        (repo / "Cache" / "temp-ignored" / "AGENTS.md").write_text("ignored scratch\n", encoding="utf-8")
        git_env = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
        subprocess.run(git_command("-C", str(repo), "init", "-b", "main"), check=True, capture_output=True, text=True, env=git_env, **hidden_process_options())
        subprocess.run(git_command("-C", str(repo), "add", "src", "AGENTS.md", "CLAUDE.md", ".cursor", ".github", "skills", "docs"), check=True, capture_output=True, text=True, env=git_env, **hidden_process_options())
        subprocess.run(git_command("-C", str(repo), "commit", "-q", "-m", "Initial"), check=True, capture_output=True, text=True, env=git_env, **hidden_process_options())

    def test_inventory_discovers_all_categories_bytes_duplicates_and_broken_links(self):
        with tempfile.TemporaryDirectory(dir=self.cache) as directory:
            repo = Path(directory) / "sample-repo"
            self._init_sample_repo(repo)
            result = self._run_cli("inventory", str(repo))
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            paths = {item["path"]: item for item in report["files"]}
            self.assertEqual(set(paths), {"AGENTS.md", "CLAUDE.md", ".cursor/rules/style.mdc", ".github/copilot-instructions.md", "skills/demo-skill/SKILL.md", "docs/architecture.md"})
            self.assertNotIn("Cache/temp-ignored/AGENTS.md", paths)
            self.assertEqual(paths["AGENTS.md"]["bytes"], len((repo / "AGENTS.md").read_bytes()))
            self.assertEqual(paths["AGENTS.md"]["duplicate_bullets"], 1)
            self.assertEqual(paths["AGENTS.md"]["broken_local_links"], ["docs/nope.md"])
            self.assertEqual(len(report["cross_file_duplicates"]), 1)
            self.assertEqual(report["cross_file_duplicates"][0]["files"], ["AGENTS.md", "CLAUDE.md"])
            md = self._run_cli("inventory", str(repo), "--format", "markdown")
            self.assertEqual(md.returncode, 0, md.stderr)
            self.assertIn("Claim Classification Rubric", md.stdout)

    def test_prepare_conditions_isolates_only_agent_text_and_rejects_code_edits(self):
        with tempfile.TemporaryDirectory(dir=self.cache) as directory:
            base = Path(directory)
            repo = base / "repo"
            self._init_sample_repo(repo)
            work = base / "prepared"
            spec = {
                "schema_version": 1,
                "replicates": 2,
                "conditions": {
                    "A": {"description": "Full", "remove": [], "replace": {}},
                    "C": {"description": "Minimal", "remove": ["CLAUDE.md", "skills/demo-skill/SKILL.md"], "replace": {"AGENTS.md": "# Minimal\n"}},
                },
            }
            spec_path = base / "spec.json"
            spec_path.write_text(json.dumps(spec), encoding="utf-8")
            cli = self._run_cli("prepare-conditions", "--repo-root", str(repo), "--work-dir", str(work), "--spec", str(spec_path))
            self.assertEqual(cli.returncode, 0, cli.stderr)
            prepared = json.loads(cli.stdout)
            self.assertGreater(prepared["conditions"]["A"]["condition_bytes"], prepared["conditions"]["C"]["condition_bytes"])
            rep_c = Path(prepared["conditions"]["C"]["replicates"][0]["worktree"])
            self.assertFalse((rep_c / "skills/demo-skill/SKILL.md").exists())
            self.assertEqual((rep_c / "src/app.py").read_text(encoding="utf-8"), (repo / "src/app.py").read_text(encoding="utf-8"))
            log_msg = subprocess.run(git_command("-C", str(rep_c), "log", "-1", "--format=%s"), check=True, capture_output=True, text=True, **hidden_process_options()).stdout.strip()
            self.assertEqual(log_msg, "Eval snapshot")

            bad_spec = {"schema_version": 1, "conditions": {"BAD": {"replace": {"src/app.py": "broken\n"}}}}
            with self.assertRaises(ValueError):
                EVAL_MOD.prepare_conditions(repo, base / "bad-work", bad_spec)

    def test_audit_transcript_tracks_opened_dead_and_leaked_files(self):
        with tempfile.TemporaryDirectory(dir=self.cache) as directory:
            base = Path(directory)
            repo = base / "repo"
            self._init_sample_repo(repo)
            clean_log = base / "clean.jsonl"
            clean_events = [
                {"type": "item.completed", "item": {"type": "command_execution", "command": "/bin/zsh -lc 'cat AGENTS.md && head -n 5 src/app.py'"}},
                {"type": "tool_call", "name": "read_file", "arguments": json.dumps({"Path": str(repo / "docs/architecture.md")})},
            ]
            clean_log.write_text("\n".join(json.dumps(event) for event in clean_events) + "\n", encoding="utf-8")
            cond_files = json.dumps(["AGENTS.md", "docs/architecture.md", "skills/demo-skill/SKILL.md"])
            clean_res = self._run_cli("audit-transcript", str(clean_log), "--repo-root", str(repo), "--condition-files", cond_files)
            self.assertEqual(clean_res.returncode, 0, clean_res.stderr)
            clean_payload = json.loads(clean_res.stdout)
            self.assertFalse(clean_payload["leak_detected"])
            self.assertEqual(clean_payload["opened_condition_files"], ["AGENTS.md", "docs/architecture.md"])
            self.assertEqual(clean_payload["never_opened_condition_files"], ["skills/demo-skill/SKILL.md"])

            leaky_log = base / "leaky.jsonl"
            leaky_events = [
                {"role": "system", "content": "Injected <!-- qin-ai-index-startup --> rule"},
                {"type": "item.completed", "item": {"type": "command_execution", "command": "cat ~/.codex/AGENTS.md && cat skills/demo-skill/SKILL.md"}},
            ]
            leaky_log.write_text("\n".join(json.dumps(event) for event in leaky_events) + "\n", encoding="utf-8")
            leaky_res = self._run_cli("audit-transcript", str(leaky_log), "--repo-root", str(repo), "--condition-files", json.dumps(["AGENTS.md"]), "--leak-marker", "<!-- qin-ai-index-startup -->")
            self.assertEqual(leaky_res.returncode, 1)
            leaky_payload = json.loads(leaky_res.stdout)
            self.assertTrue(leaky_payload["leak_detected"])
            kinds = {item["kind"] for item in leaky_payload["leaks"]}
            self.assertEqual(kinds, {"forbidden_prefix", "out_of_condition_doc", "system_prompt_leak"})

    def test_blind_strips_identifying_metadata_and_keeps_sealed_key_separate(self):
        with tempfile.TemporaryDirectory(dir=self.cache) as directory:
            base = Path(directory)
            diff_a = base / "a.patch"
            sample_host_path = "/".join(["", "Users", "alice", "repo", "Cache", "temp-run-1"])
            diff_a.write_text(f"commit deadbeef1234567890abcdef1234567890abcdef\nAuthor: Alice <a@example.com>\nindex 1111111..2222222 100644\n--- a/src/app.py\n+++ b/src/app.py\n+# path {sample_host_path} branch ablation/full-skills condition_A\n", encoding="utf-8")
            diff_c = base / "c.patch"
            diff_c.write_text("index 3333333..4444444 100644\n--- a/src/app.py\n+++ b/src/app.py\n+return a + b\n", encoding="utf-8")
            manifest = {
                "schema_version": 1,
                "rubric": "0-10 correctness and edge cases",
                "redact_terms": ["ablation/full-skills"],
                "runs": [
                    {"condition": "A", "replicate": 1, "task_id": "t1", "diff_path": "a.patch", "branch": "ablation/full-skills", "commit_sha": "deadbeef1234567890abcdef1234567890abcdef"},
                    {"condition": "C", "replicate": 1, "task_id": "t1", "diff_path": "c.patch", "branch": "ablation/minimal", "commit_sha": "abcdef0123456789abcdef0123456789abcdef01"},
                ],
            }
            manifest_path = base / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            blind_dir = base / "blind"
            res = self._run_cli("blind", str(manifest_path), "--output-dir", str(blind_dir), "--seed", "7")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue((blind_dir / "sealed_key.json").is_file())
            self.assertFalse((blind_dir / "judge_packets" / "sealed_key.json").exists())
            judge_manifest = json.loads((blind_dir / "judge_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(judge_manifest["samples"]), 2)
            for sample in judge_manifest["samples"]:
                packet_text = (blind_dir / sample["diff_file"]).read_text(encoding="utf-8")
                for forbidden in ("deadbeef", "ablation/full-skills", "ablation/minimal", "Cache/temp-run-1", "condition_A", "Alice"):
                    self.assertNotIn(forbidden, packet_text)

    def test_scorecard_enforces_preregistered_prune_rules_and_flags_leaks_and_recurring_failures(self):
        with tempfile.TemporaryDirectory(dir=self.cache) as directory:
            base = Path(directory)
            runs = []
            key_samples = {}
            grades = []
            idx = 0
            condition_specs = [
                ("A", [7.0, 7.5, 8.0], [True, True, True], False, ["AGENTS.md"], ["skills/unused/SKILL.md"], [["missing-null-guard"], ["missing-null-guard"], []]),
                ("B", [9.0, 9.5, 9.5], [True, True, True], False, ["AGENTS.md"], [], [[], [], []]),
                ("C", [6.5, 7.0, 7.0], [True, True, True], False, ["AGENTS.md"], [], [["missing-null-guard"], [], []]),
                ("L", [9.5, 9.5, 9.5], [True, True, True], True, ["AGENTS.md"], [], [[], [], []]),
            ]
            for cond, scores, probes, leaked, opened, never_opened, fmodes in condition_specs:
                for rep_idx, score in enumerate(scores, start=1):
                    blind_id = f"sample-{idx + 1:02d}"
                    runs.append({"condition": cond, "replicate": rep_idx, "task_id": "t1", "diff_path": "d.patch", "probe_passed": probes[rep_idx - 1], "transcript_audit": {"opened_condition_files": opened, "never_opened_condition_files": never_opened, "leak_detected": leaked, "leaks": [{"kind": "forbidden_prefix", "target": "~/.codex"}] if leaked else []}})
                    key_samples[blind_id] = {"condition": cond, "replicate": rep_idx, "task_id": "t1", "run_index": idx}
                    grades.append({"blind_id": blind_id, "score": score, "failure_modes": fmodes[rep_idx - 1]})
                    idx += 1
            manifest_path = base / "manifest.json"
            manifest_path.write_text(json.dumps({"schema_version": 1, "condition_bytes": {"A": 12000, "B": 2400, "C": 400, "L": 9000}, "condition_files": {"A": ["AGENTS.md", "skills/unused/SKILL.md"], "B": ["AGENTS.md"], "C": ["AGENTS.md"], "L": ["AGENTS.md"]}, "runs": runs}), encoding="utf-8")
            key_path = base / "key.json"
            key_path.write_text(json.dumps({"schema_version": 1, "samples": key_samples}), encoding="utf-8")
            grades_path = base / "grades.json"
            grades_path.write_text(json.dumps({"grades": grades}), encoding="utf-8")
            rule_path = base / "rule.json"
            rule_path.write_text(json.dumps({"schema_version": 1, "min_replicates": 3, "require_zero_leaks": True, "require_probe_non_regression": True, "comparisons": [{"larger": "A", "smaller": "B", "min_median_delta": 2.0}, {"larger": "B", "smaller": "C", "min_median_delta": 2.0}, {"larger": "L", "smaller": "C", "min_median_delta": 2.0}]}), encoding="utf-8")
            md_out = base / "scorecard.md"
            res = self._run_cli("scorecard", "--key", str(key_path), "--grades", str(grades_path), "--manifest", str(manifest_path), "--prune-rule", str(rule_path), "--output-md", str(md_out))
            self.assertEqual(res.returncode, 0, res.stderr)
            card = json.loads(res.stdout)
            verdicts = {(item["larger"], item["smaller"]): item["verdict"] for item in card["decisions"]}
            self.assertEqual(verdicts[("A", "B")], "PRUNE")
            self.assertEqual(verdicts[("B", "C")], "KEEP")
            self.assertEqual(verdicts[("L", "C")], "INVALID_LEAK")
            self.assertEqual(card["conditions"]["A"]["never_opened_files"], ["skills/unused/SKILL.md"])
            self.assertEqual(card["recurring_failure_modes"][0]["failure_mode"], "missing-null-guard")
            self.assertEqual(card["recurring_failure_modes"][0]["count"], 3)
            self.assertIn("Never-Opened Docs and Skills", md_out.read_text(encoding="utf-8"))

    def test_cross_skill_enforce_first_and_ablation_links_resolve(self):
        expected = {
            "optimization-skill/SKILL.md": "references/agent-text-ablation.md",
            "management-skill/SKILL.md": "../optimization-skill/references/agent-text-ablation.md",
            "management-skill/references/project-ai-index.md": "../../optimization-skill/references/agent-text-ablation.md",
            "prompt-skill/SKILL.md": "../optimization-skill/references/agent-text-ablation.md",
            "verify-skill/SKILL.md": "../optimization-skill/references/agent-text-ablation.md",
        }
        target_doc = (REPO_ROOT / "optimization-skill" / "references" / "agent-text-ablation.md").resolve()
        self.assertTrue(target_doc.is_file())
        for relative, link in expected.items():
            path = REPO_ROOT / relative
            text = path.read_text(encoding="utf-8")
            with self.subTest(file=relative):
                self.assertIn(link, text)
                self.assertEqual((path.parent / link).resolve(), target_doc)
        routing = (REPO_ROOT / "task-analyze-skill" / "references" / "global-skill-routing.md").read_text(encoding="utf-8")
        self.assertIn("unstructured agent-facing text", routing)


if __name__ == "__main__":
    unittest.main()
