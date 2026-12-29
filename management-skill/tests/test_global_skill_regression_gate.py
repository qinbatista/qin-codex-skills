import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest import mock

from test_project_cache_artifact_policy import external_fixture


MODULE_PATH = Path(__file__).resolve().parents[1] / "scripts" / "global_skill_regression_gate.py"
MODULE_SPEC = importlib.util.spec_from_file_location("global_skill_regression_gate", MODULE_PATH)
GATE = importlib.util.module_from_spec(MODULE_SPEC)
MODULE_SPEC.loader.exec_module(GATE)
PROJECT_ROOT = Path(__file__).resolve().parents[2]


class GlobalSkillRegressionGateTests(unittest.TestCase):
    def test_cli_defaults_to_the_official_user_skill_root(self):
        report = {"status": "pass", "summary": {}}
        argv = ["global_skill_regression_gate.py", "check", "--mode", "source"]
        with mock.patch.object(GATE.sys, "argv", argv), mock.patch.object(GATE, "run_gate", return_value=report) as runner, mock.patch.object(GATE, "write_report"), mock.patch.object(GATE, "append_history"), mock.patch("builtins.print"):
            self.assertEqual(GATE.main(), 0)
        runner.assert_called_once_with(Path.cwd().resolve(), GATE.skill_host.user_skills_root().resolve(), "source")

    def test_discovery_preserves_the_selected_host(self):
        probe = """
import os, sys, unittest
loader = unittest.TestLoader()
suite = loader.discover(sys.argv[1])
if loader.errors or not suite.countTestCases():
    raise RuntimeError(loader.errors)
print(os.environ["QIN_SKILL_HOST"])
"""
        for host in ("claude", "gemini"):
            result = subprocess.run(
                [sys.executable, "-B", "-c", probe, str(MODULE_PATH.parents[1] / "tests")],
                env=dict(os.environ, QIN_SKILL_HOST=host), capture_output=True, text=True, timeout=30,
                **GATE.hidden_process_options(),
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), host)

    def test_cli_defaults_reports_to_the_configured_task_cache(self):
        report = {"status": "pass", "summary": {}}
        task_cache = GATE.resolve_task_artifact_root(PROJECT_ROOT, "testing-skill")
        argv = ["global_skill_regression_gate.py", "check", "--project-root", str(PROJECT_ROOT), "--mode", "source"]
        with mock.patch.dict(os.environ, {"CODEX_PROJECT_CACHE_ROOT": str(task_cache)}), mock.patch.object(GATE.sys, "argv", argv), mock.patch.object(GATE, "run_gate", return_value=report), mock.patch.object(GATE, "write_report") as write_report, mock.patch.object(GATE, "append_history") as append_history, mock.patch("builtins.print"):
            self.assertEqual(GATE.main(), 0)
        write_report.assert_called_once_with(task_cache / "global-skill-regression" / "latest.json", report)
        append_history.assert_called_once_with(task_cache / "global-skill-regression" / "history.jsonl", report)

    def test_cli_rejects_a_report_path_outside_the_project_cache_before_running(self):
        for option in ("--output", "--history"):
            argv = ["global_skill_regression_gate.py", "check", "--mode", "source", "--project-root", str(PROJECT_ROOT), option, str(PROJECT_ROOT / "report.json")]
            with self.subTest(option=option), mock.patch.object(GATE.sys, "argv", argv), mock.patch.object(GATE, "run_gate") as runner:
                with self.assertRaisesRegex(ValueError, "owning project's Cache"):
                    GATE.main()
                runner.assert_not_called()

    def test_catalog_has_unique_capabilities_and_complete_check_mapping(self):
        catalog = GATE.load_catalog(PROJECT_ROOT)
        capability_ids = [capability["id"] for capability in catalog["capabilities"]]
        check_ids = {check["id"] for check in catalog["checks"]}
        referenced = {check_id for capability in catalog["capabilities"] for check_id in capability["checks"]}
        self.assertEqual(len(capability_ids), len(set(capability_ids)))
        self.assertEqual(check_ids, referenced)
        self.assertTrue({"skill-usage-visibility", "action-completion", "coordination", "verification", "ending-memory", "project-isolation", "concise-code", "installation", "source-publication"}.issubset(capability_ids))
        for capability in catalog["capabilities"]:
            self.assertIn(capability["owner_skill"], catalog["managed_skills"])
            self.assertTrue(capability["function"].strip())
            self.assertTrue(capability["checks"])
        self.assertFalse(any(check["kind"] == "attestation" for check in catalog["checks"]))
        self.assertNotIn("lifecycle-trigger-matrix", check_ids)
        self.assertNotIn("model-capability-sync", check_ids)
        self.assertNotIn("cache-layout-units", check_ids)
        project_testing = next(check for check in catalog["checks"] if check["id"] == "project-testing-units")
        self.assertEqual(project_testing["targets"], ["source"])
        self.assertIn("project-testing-units", next(capability for capability in catalog["capabilities"] if capability["id"] == "verification")["checks"])
        project_index = next(check for check in catalog["checks"] if check["id"] == "project-ai-index-check")
        self.assertEqual(project_index["targets"], ["source"])
        self.assertIn("project-ai-index-check", next(capability for capability in catalog["capabilities"] if capability["id"] == "project-ai-index")["checks"])

    def test_catalog_previews_steps_and_keeps_verification_in_task(self):
        policy = GATE.load_catalog(PROJECT_ROOT)["policy"]
        self.assertEqual(policy["workflow_version"], 6)
        self.assertEqual(policy["ending_placement"], "active_task")
        self.assertEqual(policy["ending_completion"], "inline_guidance_memory_and_resource_readback")
        self.assertEqual(policy["codex_sessions"], "user_managed")
        for obsolete in ("ending_creation_requires_native_delete_route", "ending_launch_completion", "ending_origin_recovery"):
            self.assertNotIn(obsolete, policy)
        self.assertEqual(policy["execution_preview"], "brief_goal_and_steps_before_execution")
        self.assertEqual(policy["action_request_completion"], "execute_recover_deliver_or_evidenced_blocker")
        self.assertEqual(policy["skill_usage_reporting"], "final_only_actual_use_steps_and_reasons")
        self.assertEqual(policy["verification_owner"], "active_task")
        self.assertEqual(policy["ending_purpose"], "memory_resources_and_project_index")
        self.assertEqual(policy["project_index_lifecycle"], "start_resume_intent_structure_finish")
        self.assertEqual(policy["missing_memory"], "respect_vault_creation_scope_then_skip_absent_matching_note")
        self.assertTrue(policy["process_contract_is_not_result_memory"])

    def test_catalog_preserves_safe_install_and_publication_separation(self):
        policy = GATE.load_catalog(PROJECT_ROOT)["policy"]
        required = ("local_install_always_replaces_managed_skills", "local_install_preserves_user_global_agents", "local_install_backup_and_safe_write_prerequisites_only", "maintainer_publication_owns_release_validation", "github_publication_requires_pass")
        for flag in required:
            self.assertTrue(policy[flag], flag)
        forbidden = ("local_deployment_completion_requires_pass", "local_install_write_requires_pass", "local_install_semantic_precheck_allowed", "local_installation_completion_requires_pass", "consumer_install_runs_semantic_validation", "agent_owns_install_test_repair")
        for flag in forbidden:
            self.assertFalse(policy[flag], flag)
        self.assertNotIn("local_deployment_requires_pass", policy)

    def test_capability_counters_report_runs_and_assertions_separately(self):
        catalog = {
            "capabilities": [
                {"id": "GSR-001", "owner_skill": "test", "name": "one", "function": "one", "checks": ["a", "b"]},
                {"id": "GSR-002", "owner_skill": "test", "name": "two", "function": "two", "checks": ["b"]},
            ]
        }
        results = [
            {"check_id": "a", "status": "pass", "test_count": 3, "passed_count": 3},
            {"check_id": "b", "status": "pass", "test_count": 5, "passed_count": 5},
        ]
        summaries = GATE.capability_results(catalog, results)
        self.assertEqual((summaries[0]["test_runs"], summaries[0]["passed_runs"]), (2, 2))
        self.assertEqual((summaries[0]["test_count"], summaries[0]["passed_count"]), (8, 8))
        self.assertEqual(summaries[0]["status"], "pass")
        self.assertEqual((summaries[1]["test_runs"], summaries[1]["passed_runs"]), (1, 1))

    def test_capability_fails_when_any_mapped_check_fails(self):
        catalog = {"capabilities": [{"id": "GSR-001", "owner_skill": "test", "name": "one", "function": "one", "checks": ["a"]}]}
        summary = GATE.capability_results(catalog, [{"check_id": "a", "status": "fail", "test_count": 4, "passed_count": 3}])[0]
        self.assertEqual(summary["status"], "fail")
        self.assertEqual((summary["test_count"], summary["passed_count"]), (4, 3))

    def test_zero_test_command_is_a_failure_even_with_exit_zero(self):
        completed = subprocess.CompletedProcess(["test"], 0, stdout="Ran 0 tests\nOK\n", stderr="")
        native_run = subprocess.run
        def execute(command, **kwargs):
            return completed if command == ["test"] else native_run(command, **kwargs)
        with mock.patch.object(GATE, "verify_cache_git"), mock.patch.object(GATE.subprocess, "run", side_effect=execute):
            result = GATE.command_result("zero", "source", ["test"], PROJECT_ROOT, 1, {})
        self.assertEqual(result["status"], "fail")
        self.assertEqual((result["test_count"], result["passed_count"]), (0, 0))

    def test_failure_report_names_tests_that_the_output_tail_omits(self):
        output = "ERROR: test_first (suite.Case)\n" + "x" * 5000 + "\nFAIL: test_last (suite.Case)\nRan 2 tests\n"
        completed = subprocess.CompletedProcess(["test"], 1, stdout="", stderr=output)
        native_run = subprocess.run
        def execute(command, **kwargs):
            return completed if command == ["test"] else native_run(command, **kwargs)
        with mock.patch.object(GATE, "verify_cache_git"), mock.patch.object(GATE.subprocess, "run", side_effect=execute):
            result = GATE.command_result("names", "source", ["test"], PROJECT_ROOT, 1, {})
        self.assertNotIn("test_first", result["stderr_tail"])
        self.assertEqual(result["failed_tests"], ["ERROR: test_first", "FAIL: test_last"])

    def test_unit_checks_run_once_as_each_host_and_name_the_failing_host(self):
        catalog = GATE.load_catalog(PROJECT_ROOT)
        matrix = {check["id"] for check in catalog["checks"] if check.get("each_host") == ["source"]}
        self.assertEqual(matrix, {f"{name}-units" for name in ("prompt", "code", "project-memory", "verify", "optimization", "management", "workflow")})
        self.assertEqual(set(next(item for item in catalog["capabilities"] if item["id"] == "host-parity")["checks"]), matrix)
        check = {"id": "units", "kind": "command", "each_host": ["source"], "command": ["test"]}
        roots = {"source": PROJECT_ROOT, "deployed": PROJECT_ROOT}
        seen = []
        native_run = subprocess.run
        def execute(command, **kwargs):
            if command != ["test"]:
                return native_run(command, **kwargs)
            seen.append(kwargs["env"].get("QIN_SKILL_HOST"))
            failed = seen[-1] == broken
            return subprocess.CompletedProcess(command, int(failed), stdout="", stderr="Ran 2 tests\n" + ("FAILED\n" if failed else "OK\n"))
        with mock.patch.object(GATE, "verify_cache_git"), mock.patch.object(GATE.subprocess, "run", side_effect=execute):
            broken = ""
            passed = GATE.run_check(check, "source", PROJECT_ROOT, PROJECT_ROOT, roots, [])
            self.assertEqual(seen, ["codex", "claude", "gemini"])
            self.assertEqual((passed["status"], passed["test_count"], passed["passed_count"], passed["hosts"]), ("pass", 6, 6, seen))
            seen.clear()
            broken = "claude"
            failed = GATE.run_check(check, "source", PROJECT_ROOT, PROJECT_ROOT, roots, [])
            self.assertEqual((failed["status"], failed["host"], seen), ("fail", "claude", ["codex", "claude"]))
            seen.clear()
            GATE.run_check(check, "deployed", PROJECT_ROOT, PROJECT_ROOT, roots, [])
            self.assertEqual(seen, [os.environ.get("QIN_SKILL_HOST")])

    def test_attestation_rejects_a_stale_watched_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            watched = root / "code-skill" / "SKILL.md"
            watched.parent.mkdir(parents=True)
            watched.write_text("before", encoding="utf-8")
            attestation = root / "management-skill" / "assets" / "attestation.json"
            attestation.parent.mkdir(parents=True)
            attestation.write_text(json.dumps({
                "schema_version": 1,
                "check_id": "sample",
                "status": "pass",
                "trial_count": 3,
                "passed_trials": 3,
                "watched_files": {"code-skill/SKILL.md": GATE.attestation_watched_file_sha256(watched)},
            }), encoding="utf-8")
            check = {"id": "sample", "kind": "attestation", "path": "management-skill/assets/attestation.json", "watched_files": ["code-skill/SKILL.md"]}
            self.assertEqual(GATE.attestation_result(check, root)["status"], "pass")
            watched.write_text("after", encoding="utf-8")
            result = GATE.attestation_result(check, root)
            self.assertEqual(result["status"], "fail")
            self.assertIn("stale watched file", result["errors"][0])

    def test_attestation_normalizes_watched_text_but_not_bound_evidence(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            watched = root / "code-skill" / "SKILL.md"
            evidence = root / "Cache" / "remote-test" / "evidence.json"
            attestation = root / "management-skill" / "assets" / "attestation.json"
            watched.parent.mkdir(parents=True)
            evidence.parent.mkdir(parents=True)
            attestation.parent.mkdir(parents=True)
            watched.write_bytes(b"line one\nline two\n")
            evidence.write_bytes(b'{"line":"one"}\n')
            payload = {"schema_version": 1, "check_id": "sample", "status": "pass", "trial_count": 1, "passed_trials": 1, "evidence_sha256": GATE.sha256_file(evidence), "watched_files": {"code-skill/SKILL.md": GATE.attestation_watched_file_sha256(watched)}}
            attestation.write_text(json.dumps(payload), encoding="utf-8")
            check = {"id": "sample", "kind": "attestation", "path": "management-skill/assets/attestation.json", "evidence": "Cache/remote-test/evidence.json", "bind_evidence": True, "watched_files": ["code-skill/SKILL.md"]}
            watched.write_bytes(b"line one\r\nline two\r\n")
            self.assertEqual(GATE.attestation_result(check, root)["status"], "pass")
            evidence.write_bytes(b'{"line":"one"}\r\n')
            result = GATE.attestation_result(check, root)
            self.assertEqual(result["status"], "fail")
            self.assertIn("attestation evidence digest is stale", result["errors"])
            watched.write_bytes(b"line one\r\nchanged\r\n")
            result = GATE.attestation_result(check, root)
            self.assertEqual(result["status"], "fail")
            self.assertIn("stale watched file: code-skill/SKILL.md", result["errors"])

    def test_deployment_parity_normalizes_known_text_but_keeps_binary_bytes_exact(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "source"
            deployed = Path(temp_dir) / "deployed"
            source_skill = root / "code-skill"
            deployed_skill = deployed / "code-skill"
            source_skill.mkdir(parents=True)
            deployed_skill.mkdir(parents=True)
            (source_skill / "SKILL.md").write_bytes(b"line one\nline two\n")
            (deployed_skill / "SKILL.md").write_bytes(b"line one\r\nline two\r\n")
            (source_skill / "fixture.bin").write_bytes(b"same\n")
            (deployed_skill / "fixture.bin").write_bytes(b"same\n")
            self.assertEqual(GATE.deployment_parity_result("deployment-parity", root, deployed, ["code-skill"])["status"], "pass")
            (deployed_skill / "fixture.bin").write_bytes(b"same\r\n")
            result = GATE.deployment_parity_result("deployment-parity", root, deployed, ["code-skill"])
            self.assertEqual(result["status"], "fail")
            self.assertEqual(result["differences"], ["code-skill"])

    def test_global_agents_parity_compares_templates_without_reading_user_content(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "source"
            deployed = Path(temp_dir) / "deployed"
            source_asset = root / "task-analyze-skill" / "assets" / "global-agents-entry-rule.md"
            deployed_asset = deployed / "task-analyze-skill" / "assets" / "global-agents-entry-rule.md"
            directive = "This template is written only by the explicit `install-global-agents` command; deploy, pull, and sync preserve user AGENTS.md files.\n\n"
            source_asset.parent.mkdir(parents=True)
            deployed_asset.parent.mkdir(parents=True)
            source_asset.write_text(directive + "# lifecycle\n", encoding="utf-8")
            deployed_asset.write_text(directive + "# lifecycle\n", encoding="utf-8")
            (deployed.parent / "AGENTS.md").write_text("# personal instructions\n", encoding="utf-8")

            matching = GATE.global_agents_parity_result("global-agents-parity", root, deployed)

            self.assertEqual(matching["status"], "pass")
            deployed_asset.write_text(directive + "# changed lifecycle\n", encoding="utf-8")
            drifted = GATE.global_agents_parity_result("global-agents-parity", root, deployed)
            self.assertEqual(drifted["status"], "fail")
            self.assertEqual(drifted["failed_targets"], [str(deployed_asset)])

    def test_candidate_layout_installs_global_agents_and_excludes_private_local_state(self):
        catalog = GATE.load_catalog(PROJECT_ROOT)
        # The configured run must sit in this project's Cache, whatever temp folder the host uses.
        with external_fixture("candidate-layout-test") as fixture:
            deployed = fixture / "deployed"
            deployed.mkdir()
            for skill_name in catalog["managed_skills"]:
                source = PROJECT_ROOT / skill_name
                target = deployed / skill_name
                GATE.shutil.copytree(source, target)
            private = deployed / "task-analyze-skill" / "local" / "events.jsonl"
            private.parent.mkdir(parents=True)
            private.write_text("private", encoding="utf-8")
            for plugin_id, skill_name in (("chrome", "control-chrome"), ("sites", "sites-building")):
                plugin_skill = deployed.parent / "plugins" / "cache" / "openai-bundled" / plugin_id / "1.0.0" / "skills" / skill_name / "SKILL.md"
                plugin_skill.parent.mkdir(parents=True)
                plugin_skill.write_text(f"{plugin_id}:{skill_name}\n", encoding="utf-8")
            expected_cache = fixture / "external-candidates"
            expected_cache.mkdir()
            with mock.patch.dict(os.environ, {"CODEX_PROJECT_CACHE_ROOT": str(expected_cache)}):
                with GATE.candidate_layouts(PROJECT_ROOT, deployed, catalog["managed_skills"]) as roots:
                    workspace = roots["source"].parents[1]
                    self.assertEqual(workspace.parent, expected_cache)
                    self.assertEqual((roots["source"].parent.name, roots["source"].name), ("s", "k"))
                    self.assertEqual((roots["deployed"].parent.name, roots["deployed"].name), ("d", "k"))
                    self.assertTrue((roots["source"].parent / "AGENTS.md").is_file())
                    self.assertTrue((roots["deployed"].parent / "AGENTS.md").is_file())
                    for root in roots.values():
                        self.assertEqual((root / ".gitignore").read_bytes(), (PROJECT_ROOT / ".gitignore").read_bytes())
                        GATE.verify_cache_git(root, root / "Cache" / "temp-candidate-check")
                    source_testing_skill = PROJECT_ROOT / ".agents" / "skills" / "testing-skill" / "SKILL.md"
                    self.assertEqual((roots["source"] / ".agents" / "skills" / "testing-skill" / "SKILL.md").is_file(), source_testing_skill.is_file())
                    self.assertFalse((roots["deployed"] / ".agents" / "skills" / "testing-skill").exists())
                    index_path = GATE.PROJECT_AI_INDEX_SKILL_RELATIVE_PATH / "index.json"
                    self.assertEqual((roots["source"] / index_path).is_file(), (PROJECT_ROOT / index_path).is_file())
                    if (PROJECT_ROOT / index_path).is_file():
                        self.assertEqual((roots["source"] / index_path).read_bytes(), (PROJECT_ROOT / index_path).read_bytes())
                    self.assertFalse((roots["deployed"] / GATE.PROJECT_AI_INDEX_SKILL_RELATIVE_PATH).exists())
                    for relative in GATE.PLUGIN_RELEASE_INPUTS:
                        self.assertEqual((roots["source"] / relative).exists(), (PROJECT_ROOT / relative).exists())
                        self.assertFalse((roots["deployed"] / relative).exists())
                    for name in ("README.md", "README.zh.md"):
                        if (PROJECT_ROOT / name).is_file():
                            self.assertEqual((roots["source"] / name).read_bytes(), (PROJECT_ROOT / name).read_bytes())
                        self.assertFalse((roots["deployed"] / name).exists())
                    self.assertFalse((roots["deployed"] / "task-analyze-skill" / "local").exists())
                    for root in roots.values():
                        candidate_cache = root.parent / "plugins" / "cache"
                        self.assertTrue(any(candidate_cache.glob("*/*/*/skills/control-chrome/SKILL.md")))
                        self.assertTrue(any(candidate_cache.glob("*/*/*/skills/sites-building/SKILL.md")))
                        for relative in (
                            "workflow-skill/references/task-resource-lifecycle.md",
                            "workflow-skill/scripts/task_resource_ledger.py",
                            "workflow-skill/tests/test_task_resource_ledger.py",
                        ):
                            self.assertTrue((root / relative).is_file(), relative)
                self.assertFalse(workspace.exists())

    def test_publication_candidates_use_shallow_owned_layout_on_windows(self):
        previous_fixture = os.environ.get("QIN_SKILL_GATE_FIXTURE_ROOT")
        with GATE.task_artifact_scope(PROJECT_ROOT, "shallow-release-layout-test") as run:
            source = run / "publication" / "s"
            deployed = run / "publication" / "i"
            asset = source / "task-analyze-skill" / "assets" / "global-agents-entry-rule.md"
            asset.parent.mkdir(parents=True)
            asset.write_bytes((PROJECT_ROOT / "task-analyze-skill" / "assets" / asset.name).read_bytes())
            (source / ".gitignore").write_bytes((PROJECT_ROOT / ".gitignore").read_bytes())
            deployed.mkdir()
            with GATE.candidate_layouts(source, deployed, [], layout_run_root=run,
                                        layout_owner_project=PROJECT_ROOT) as roots:
                if os.name == "nt":
                    self.assertEqual(os.environ.get("QIN_SKILL_GATE_FIXTURE_ROOT"), str(run))
                for root in roots.values():
                    self.assertTrue(root.is_relative_to(run))
                    self.assertEqual(root.parents[2], run)
                    GATE.verify_cache_git(root, root / "Cache" / "temp-check")
            self.assertFalse(any(child.name.startswith("c-") for child in run.iterdir()))
        self.assertEqual(os.environ.get("QIN_SKILL_GATE_FIXTURE_ROOT"), previous_fixture)

    @unittest.skipUnless((PROJECT_ROOT / ".agents" / "skills" / "testing-skill" / "SKILL.md").is_file(), "project testing Skill is source-only")
    def test_source_candidate_registry_check_accepts_inventory_and_rejects_missing_registry(self):
        catalog = GATE.load_catalog(PROJECT_ROOT)
        check = next(item for item in catalog["checks"] if item["id"] == "project-testing-units")
        cache_root = GATE.resolve_task_artifact_root(PROJECT_ROOT, "testing-skill")
        cache_root.mkdir(parents=True)
        self.addCleanup(cache_root.rmdir)
        with mock.patch.dict(os.environ, {"CODEX_PROJECT_CACHE_ROOT": str(cache_root)}):
            with GATE.candidate_layouts(PROJECT_ROOT, PROJECT_ROOT, catalog["managed_skills"]) as roots:
                healthy = GATE.run_check(check, "source", PROJECT_ROOT, PROJECT_ROOT, roots, catalog["managed_skills"])
                self.assertEqual(healthy["status"], "pass", healthy)
                registry = roots["source"] / ".agents" / "skills" / "testing-skill" / "references" / "test-registry.json"
                registry.unlink()
                invalid = GATE.run_check(check, "source", PROJECT_ROOT, PROJECT_ROOT, roots, catalog["managed_skills"])
                self.assertEqual(invalid["status"], "fail", invalid)

    def test_command_tempfile_stays_in_project_cache_and_cleans_on_timeout(self):
        task_cache = GATE.resolve_task_artifact_root(PROJECT_ROOT, "testing-skill")
        task_cache.mkdir(parents=True, exist_ok=True)
        self.addCleanup(task_cache.rmdir)
        with tempfile.TemporaryDirectory(prefix="gate-check-", dir=task_cache) as project_dir:
            project_root = Path(project_dir)
            code = "import os,tempfile; from pathlib import Path; p=Path(tempfile.gettempdir()); assert all(Path(os.environ[k]) == p for k in ('TMP','TEMP','TMPDIR')); assert Path(os.environ['CODEX_PROJECT_CACHE_ROOT']) == p.parent; assert 'YOFA_TASK_ARTIFACT_ROOT' not in os.environ; assert p.is_relative_to(Path.cwd() / 'Cache'); print('Ran 1 test')"
            cleanup = sys.modules["task_cache_cleanup"]
            with mock.patch.object(cleanup, "checkpoint", wraps=cleanup.checkpoint) as checkpoint:
                with mock.patch.object(GATE.subprocess, "run", wraps=GATE.subprocess.run) as runner:
                    result = GATE.command_result("cache", "source", [sys.executable, "-B", "-c", code], project_root, 10, {})
            self.assertEqual(checkpoint.call_args.kwargs["budget_seconds"], 60)
            self.assertTrue(checkpoint.call_args.kwargs["requested_only"])
            self.assertEqual(result["status"], "pass", result)
            command_call = next(call for call in runner.call_args_list if call.kwargs.get("env", {}).get("CODEX_PROJECT_CACHE_ROOT"))
            completed_cache = Path(command_call.kwargs["env"]["CODEX_PROJECT_CACHE_ROOT"])
            self.assertFalse(completed_cache.exists())
            self.assertTrue(completed_cache.parent.is_dir())
            self.assertEqual(list((project_root / "Cache" / "temp-task-cache-registry" / "runs").glob("*.json")), [])
            observed = []
            original_run = subprocess.run

            def timeout(*args, **kwargs):
                if "env" not in kwargs:
                    return original_run(*args, **kwargs)
                observed.append(Path(kwargs["env"]["CODEX_PROJECT_CACHE_ROOT"]))
                self.assertTrue(observed[-1].is_dir())
                self.assertTrue(observed[-1].is_relative_to(project_root / "Cache"))
                raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

            with mock.patch.object(GATE.subprocess, "run", side_effect=timeout):
                with self.assertRaises(subprocess.TimeoutExpired):
                    GATE.command_result("timeout", "source", ["test"], project_root, 1, {})
            self.assertFalse(observed[0].exists())
            self.assertTrue(observed[0].parent.is_dir())
            self.assertEqual(list((project_root / "Cache" / "temp-task-cache-registry" / "runs").glob("*.json")), [])

    def test_candidate_cache_override_rejects_project_codex_and_tokens_before_writing(self):
        for cache_root in (PROJECT_ROOT / "management-skill", Path.home() / ".codex" / "scratch", PROJECT_ROOT / "Cache" / "remote-test", Path("%SystemDrive%/tmp")):
            with self.subTest(cache_root=cache_root):
                with mock.patch.dict(os.environ, {"CODEX_PROJECT_CACHE_ROOT": str(cache_root)}):
                    with mock.patch.object(Path, "mkdir", side_effect=AssertionError("invalid cache must fail before writing")):
                        with self.assertRaises(ValueError):
                            with GATE.candidate_layouts(PROJECT_ROOT, PROJECT_ROOT, []):
                                self.fail("invalid cache was accepted")

    def test_candidate_layout_uses_ephemeral_contract_fixtures_without_plugin_cache(self):
        catalog = GATE.load_catalog(PROJECT_ROOT)
        inherited_owner = os.environ.get("CODEX_PROJECT_CACHE_ROOT")
        configurations = (inherited_owner, None) if inherited_owner else (None,)
        with tempfile.TemporaryDirectory() as temp_dir:
            deployed = Path(temp_dir) / "deployed"
            deployed.mkdir()
            for skill_name in catalog["managed_skills"]:
                GATE.shutil.copytree(PROJECT_ROOT / skill_name, deployed / skill_name)
            for configured_owner in configurations:
                with self.subTest(configured_owner=configured_owner), mock.patch.dict(os.environ), ExitStack() as siblings:
                    if configured_owner:
                        os.environ["CODEX_PROJECT_CACHE_ROOT"] = configured_owner
                    else:
                        os.environ.pop("CODEX_PROJECT_CACHE_ROOT", None)
                    with GATE.candidate_layouts(PROJECT_ROOT, deployed, catalog["managed_skills"]) as roots:
                        selected_owner = os.environ.get("CODEX_PROJECT_CACHE_ROOT")
                        workspace = roots["source"].parents[1]
                        run_root = workspace.parent
                        if selected_owner:
                            self.assertEqual(run_root, GATE.project_task_cache_root(PROJECT_ROOT, Path(selected_owner)))
                            sibling = Path(siblings.enter_context(tempfile.TemporaryDirectory(prefix="retained-sibling-", dir=run_root)))
                            retained = sibling / "resource.bin"
                            retained.write_bytes(b"keep active sibling")
                        for root in roots.values():
                            candidate_cache = root.parent / "plugins" / "cache"
                            for plugin_id, skill_name in GATE.REQUIRED_PLUGIN_CONTRACTS:
                                fixture = candidate_cache / "ci-contract-fixture" / plugin_id / "0.0.0" / "skills" / skill_name / "SKILL.md"
                                self.assertTrue(fixture.is_file())
                                self.assertIn("Candidate-only contract fixture", fixture.read_text(encoding="utf-8"))
                    self.assertFalse(workspace.exists())
                    if selected_owner:
                        self.assertTrue(run_root.is_dir())
                        self.assertEqual(retained.read_bytes(), b"keep active sibling")
                    else:
                        self.assertFalse(run_root.exists())

    def test_runner_uses_argument_arrays_without_shell_execution(self):
        text = MODULE_PATH.read_text(encoding="utf-8")
        self.assertNotIn("shell=True", text)
        self.assertIn("sys.executable", text)
        self.assertIn("subprocess.run(command", text)


if __name__ == "__main__":
    unittest.main()
