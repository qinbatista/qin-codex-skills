"""Behavioral tests for guidance_ablation.py inventory, A/B/C isolation, transcript audit, blinding, and prune scorecards."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ARTIFACT_PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ARTIFACT_PROJECT / "workflow-skill" / "scripts"))
from task_artifact_paths import resolve_task_artifact_root

sys.path.insert(0, str(ARTIFACT_PROJECT / "code-skill" / "scripts"))
from hidden_process import hidden_process_options

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "guidance_ablation.py"
SPEC = importlib.util.spec_from_file_location("guidance_ablation_test_mod", SCRIPT_PATH)
ABLATION = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = ABLATION
SPEC.loader.exec_module(ABLATION)


class GuidanceAblationTests(unittest.TestCase):
    def setUp(self):
        self.cache = resolve_task_artifact_root(ARTIFACT_PROJECT, "guidance-ablation-tests", create=True)
        self.addCleanup(self.cache.rmdir)

    def init_fixture_repo(self, base_dir: Path) -> Path:
        repo = base_dir / "repo"
        repo.mkdir()
        (repo / "AGENTS.md").write_text("# Root\nNever use foo. Max 40 lines.\nKeep judgment crisp.\n", encoding="utf-8")
        (repo / "skills" / "demo").mkdir(parents=True)
        (repo / "skills" / "demo" / "SKILL.md").write_text("---\nname: demo\ndescription: Demo\n---\n# Demo\nAlways pass --strict.\n", encoding="utf-8")
        (repo / "skills" / "ai-index").mkdir(parents=True)
        (repo / "skills" / "ai-index" / "index.json").write_text('{"schema_version": 1}\n', encoding="utf-8")
        (repo / "plugins" / "pack" / "skills" / "mirrored").mkdir(parents=True)
        (repo / "plugins" / "pack" / "skills" / "mirrored" / "SKILL.md").write_text("---\nname: mirrored\ndescription: Mirror\n---\n# Mirror\n", encoding="utf-8")
        (repo / ".cursor" / "rules").mkdir(parents=True)
        (repo / ".cursor" / "rules" / "style.mdc").write_text("Naming convention: must be lowercase.\n", encoding="utf-8")
        (repo / "docs").mkdir()
        (repo / "docs" / "architecture.md").write_text("# Arch\nService calls store.\n", encoding="utf-8")
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
        (repo / "src" / "config.json").write_text('{"env": "dev"}\n', encoding="utf-8")
        ABLATION.run_git(repo, ["init"])
        ABLATION.run_git(repo, ["add", "-A"])
        ABLATION.run_git(repo, ["-c", "user.name=Test", "-c", "user.email=test@local", "commit", "-m", "initial"])
        return repo

    def test_inventory_discovers_agent_files_and_flags_mechanical_signals(self):
        with tempfile.TemporaryDirectory(dir=self.cache) as temp_dir:
            repo = self.init_fixture_repo(Path(temp_dir))
            inv = ABLATION.collect_inventory(repo)
        paths = [entry["path"] for entry in inv["files"]]
        expected = [".cursor/rules/style.mdc", "AGENTS.md", "docs/architecture.md", "plugins/pack/skills/mirrored/SKILL.md", "skills/ai-index/index.json", "skills/demo/SKILL.md"]
        self.assertEqual(sorted(paths), expected)
        self.assertNotIn("src/app.py", paths)
        self.assertNotIn("src/config.json", paths)
        agents_entry = next(entry for entry in inv["files"] if entry["path"] == "AGENTS.md")
        signal_kinds = {sig["kind"] for sig in agents_entry["review_signals"]}
        self.assertIn("forbidden-pattern", signal_kinds)
        self.assertIn("length-or-size-limit", signal_kinds)
        self.assertEqual(inv["total_bytes"], sum(entry["bytes"] for entry in inv["files"]))

    def test_prepare_conditions_blind_package_and_retire_cleanly(self):
        with tempfile.TemporaryDirectory(dir=self.cache) as temp_dir:
            base = Path(temp_dir)
            repo = self.init_fixture_repo(base)
            work = base / "ablation-work"
            spec_path = base / "spec.json"
            spec = {
                "schema_version": 1,
                "base_ref": "HEAD",
                "conditions": {
                    "A": {"description": "Full", "delete": [], "replace": {}},
                    "B": {"description": "Domain only", "delete": [".cursor/rules/style.mdc", "docs/architecture.md"], "replace": {"AGENTS.md": "# Root\nKeep judgment crisp.\n"}},
                    "C": {"description": "Minimal", "delete": [".cursor/rules/style.mdc", "docs/architecture.md", "skills/demo/SKILL.md"], "replace": {"AGENTS.md": "# Root\n"}},
                },
            }
            spec_path.write_text(json.dumps(spec), encoding="utf-8")
            manifest = ABLATION.prepare_conditions(repo, work, spec_path, replicates=2)
            self.assertEqual(len(manifest["runs"]), 6)
            self.assertGreater(manifest["conditions"]["A"]["agent_text_bytes"], manifest["conditions"]["B"]["agent_text_bytes"])
            self.assertGreater(manifest["conditions"]["B"]["agent_text_bytes"], manifest["conditions"]["C"]["agent_text_bytes"])
            for run in manifest["runs"]:
                wt = Path(run["worktree"])
                (wt / "src" / "app.py").write_text(f"def add(a, b):\n    return a + b + {run['replicate']}\n", encoding="utf-8")
                (wt / "transcript.jsonl").write_text('{"type":"item.completed"}\n', encoding="utf-8")
            blind_dir = base / "blind"
            packaged = ABLATION.blind_package(work / "manifest.json", blind_dir, seed=7)
            self.assertEqual(packaged["candidate_count"], 6)
            packet = json.loads((blind_dir / "judge_packet.json").read_text(encoding="utf-8"))
            self.assertEqual(len(packet["candidates"]), 6)
            for cand in packet["candidates"]:
                diff_text = (blind_dir / cand["diff_path"]).read_text(encoding="utf-8")
                self.assertIn("src/app.py", diff_text)
                self.assertNotIn("transcript.jsonl", diff_text)
                self.assertNotIn(manifest["base_sha"], diff_text)
                for cond_name in ("A-r1", "A-r2", "B-r1", "B-r2", "C-r1", "C-r2"):
                    self.assertNotIn(cond_name, diff_text)
            retired = ABLATION.retire_conditions(repo, work / "manifest.json")
            self.assertEqual(retired["status"], "clean")
            self.assertEqual(retired["remaining_worktrees"], [])

    def test_audit_transcripts_ignores_prose_mentions_and_flags_leaks(self):
        with tempfile.TemporaryDirectory(dir=self.cache) as temp_dir:
            base = Path(temp_dir)
            inv_path = base / "inventory.json"
            inv_path.write_text(json.dumps({"files": [{"path": "AGENTS.md"}, {"path": "skills/demo/SKILL.md"}, {"path": "docs/architecture.md"}]}), encoding="utf-8")
            manifest_path = base / "manifest.json"
            manifest = {
                "conditions": {"A": {"deleted": []}, "C": {"deleted": ["skills/demo/SKILL.md", "docs/architecture.md"]}},
                "runs": [
                    {"run_id": "A-r1", "condition": "A", "worktree": str(base / "runs" / "A-r1")},
                    {"run_id": "C-r1", "condition": "C", "worktree": str(base / "runs" / "C-r1")},
                ],
            }
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            run_a = base / "runs" / "A-r1"
            run_c = base / "runs" / "C-r1"
            run_a.mkdir(parents=True)
            run_c.mkdir(parents=True)
            a_events = [
                {"type": "item.completed", "item": {"type": "command_execution", "command": "cat AGENTS.md"}},
                {"type": "item.completed", "item": {"type": "agent_message", "text": "I did not read docs/architecture.md"}},
            ]
            c_events = [
                {"type": "item.completed", "item": {"type": "command_execution", "command": "cat skills/demo/SKILL.md"}},
            ]
            (run_a / "transcript.jsonl").write_text("\n".join(json.dumps(ev) for ev in a_events) + "\n", encoding="utf-8")
            (run_c / "transcript.jsonl").write_text("\n".join(json.dumps(ev) for ev in c_events) + "\n", encoding="utf-8")
            audit = ABLATION.audit_transcripts(base / "runs", inv_path, manifest_path)
        self.assertEqual(audit["never_opened_files"], ["docs/architecture.md"])
        self.assertEqual(audit["total_leaks"], 1)
        run_a_row = next(row for row in audit["per_run"] if row["run_id"] == "A-r1")
        run_c_row = next(row for row in audit["per_run"] if row["run_id"] == "C-r1")
        self.assertEqual(run_a_row["opened_files"], ["AGENTS.md"])
        self.assertFalse(run_a_row["has_leak"])
        self.assertEqual(run_c_row["leaks"], ["skills/demo/SKILL.md"])

    def test_scorecard_applies_prune_rule_probe_gate_and_recurring_failures(self):
        with tempfile.TemporaryDirectory(dir=self.cache) as temp_dir:
            base = Path(temp_dir)
            key = {
                "candidates": {
                    "candidate-01": {"run_id": "A-r1", "condition": "A", "replicate": 1, "agent_text_bytes": 5000},
                    "candidate-02": {"run_id": "A-r2", "condition": "A", "replicate": 2, "agent_text_bytes": 5000},
                    "candidate-03": {"run_id": "A-r3", "condition": "A", "replicate": 3, "agent_text_bytes": 5000},
                    "candidate-04": {"run_id": "B-r1", "condition": "B", "replicate": 1, "agent_text_bytes": 1200},
                    "candidate-05": {"run_id": "B-r2", "condition": "B", "replicate": 2, "agent_text_bytes": 1200},
                    "candidate-06": {"run_id": "B-r3", "condition": "B", "replicate": 3, "agent_text_bytes": 1200},
                    "candidate-07": {"run_id": "C-r1", "condition": "C", "replicate": 1, "agent_text_bytes": 300},
                    "candidate-08": {"run_id": "C-r2", "condition": "C", "replicate": 2, "agent_text_bytes": 300},
                    "candidate-09": {"run_id": "C-r3", "condition": "C", "replicate": 3, "agent_text_bytes": 300},
                }
            }
            grades = {
                "candidate-01": {"score": 8.5, "failure_modes": ["missed-symlink-guard"]},
                "candidate-02": {"score": 9.0, "failure_modes": []},
                "candidate-03": {"score": 8.5, "failure_modes": []},
                "candidate-04": {"score": 8.0, "failure_modes": []},
                "candidate-05": {"score": 8.5, "failure_modes": []},
                "candidate-06": {"score": 8.0, "failure_modes": []},
                "candidate-07": {"score": 5.5, "failure_modes": ["missed-symlink-guard"]},
                "candidate-08": {"score": 5.0, "failure_modes": ["missed-symlink-guard"]},
                "candidate-09": {"score": 6.0, "failure_modes": []},
            }
            probes = {cid: {"passed": 5, "total": 5} for cid in key["candidates"]}
            key_path = base / "key.json"
            grades_path = base / "grades.json"
            probes_path = base / "probes.json"
            key_path.write_text(json.dumps(key), encoding="utf-8")
            grades_path.write_text(json.dumps(grades), encoding="utf-8")
            probes_path.write_text(json.dumps(probes), encoding="utf-8")
            card = ABLATION.build_scorecard(grades_path, key_path, prune_threshold=2.0, probes_path=probes_path)
            self.assertEqual(card["recommended_condition"], "B")
            verdicts = {(item["larger_condition"], item["smaller_condition"]): item["verdict"] for item in card["decisions"]}
            self.assertEqual(verdicts[("B", "C")], "KEEP")
            self.assertEqual(verdicts[("A", "B")], "PRUNE")
            self.assertEqual(card["recurring_failure_modes"][0]["failure_mode"], "missed-symlink-guard")
            self.assertEqual(card["recurring_failure_modes"][0]["action"], "convert_to_test_or_lint")

            probes["candidate-04"] = {"passed": 2, "total": 5}
            probes_path.write_text(json.dumps(probes), encoding="utf-8")
            regressed_card = ABLATION.build_scorecard(grades_path, key_path, prune_threshold=2.0, probes_path=probes_path)
            self.assertEqual(regressed_card["recommended_condition"], "A")

    def test_cli_inventory_and_markdown_scorecard(self):
        with tempfile.TemporaryDirectory(dir=self.cache) as temp_dir:
            base = Path(temp_dir)
            repo = self.init_fixture_repo(base)
            inv_out = base / "inv.json"
            inv_proc = subprocess.run([sys.executable, "-B", str(SCRIPT_PATH), "inventory", str(repo), "--output", str(inv_out)], capture_output=True, text=True, encoding="utf-8", timeout=20, **hidden_process_options())
            self.assertEqual(inv_proc.returncode, 0, inv_proc.stderr)
            self.assertTrue(inv_out.is_file())
            payload = json.loads(inv_out.read_text(encoding="utf-8"))
            self.assertEqual(payload["file_count"], 6)


if __name__ == "__main__":
    unittest.main()
