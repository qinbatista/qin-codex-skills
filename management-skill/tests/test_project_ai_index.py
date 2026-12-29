import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT = Path(__file__).resolve().parents[2]
SCRIPT = PROJECT / "management-skill" / "scripts" / "project_ai_index.py"
SPEC = importlib.util.spec_from_file_location("project_ai_index", SCRIPT)
INDEX = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(INDEX)
sys.path.insert(0, str(PROJECT / "code-skill" / "scripts"))
from hidden_process import git_command, hidden_process_options
sys.path.insert(0, str(PROJECT / "management-skill" / "tests"))
from test_project_cache_artifact_policy import ProjectCacheTestCase


class ProjectAIIndexTests(ProjectCacheTestCase):
    fixture_task_name = "project-ai-index-tests"

    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="ai-index-", dir=self.fixture_root)
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.project = self.base / "project"
        self.work = self.project / "Cache/temp-ai-index"
        self.project.mkdir()
        self.work.mkdir(parents=True)
        environment = mock.patch.dict(os.environ, {"YOFA_TASK_ARTIFACT_ROOT": str(self.base / "artifacts")})
        environment.start()
        self.addCleanup(environment.stop)
        self.write("src/api.py", "def request():\n    return 'accepted'\n")
        self.write("assets/original.txt", "source asset\n")
        self.write("src/AGENTS.md", "Scoped source instructions must survive.\n")
        self.write("unrelated.txt", "uncommitted user work\n")

    def write(self, relative, content):
        path = self.project / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))
        return path

    def manifest(self):
        prefix = INDEX.INDEX_DIRECTORY
        return {"schema_version": 1, "rules": {"repository": f"{prefix}/rules/repository.md", "structure": f"{prefix}/rules/structure.md", "verification": f"{prefix}/rules/verification.md"}, "modules": [{"id": "api", "summary": "Request handling", "document": f"{prefix}/modules/api.md", "sources": ["src/api.py"], "dependencies": [{"module": "assets", "reason": "Requests may refer to canonical assets."}]}, {"id": "assets", "summary": "Original asset ownership", "document": f"{prefix}/modules/assets.md", "sources": ["assets"], "dependencies": []}]}

    def plan(self):
        prefix = INDEX.INDEX_DIRECTORY
        contents = {"AGENTS.md": "# Project\nKeep original assets. Read [AI index](skills/ai-index/SKILL.md).\n", INDEX.SKILL_PATH: "---\nname: ai-index\ndescription: Route project work to its owning instructions.\n---\nRead [the index](index.json), then the selected module only.\n", INDEX.MANIFEST_PATH: json.dumps(self.manifest(), indent=2), f"{prefix}/rules/repository.md": "# Repository and assets\nPreserve unrelated changes and canonical assets.\n", f"{prefix}/rules/structure.md": "# Structure\nRequests belong in src; originals belong in assets.\n", f"{prefix}/rules/verification.md": "# Verification\nExercise the affected request and read its actual result.\n", f"{prefix}/modules/api.md": "# API\nRequest handler: src/api.py::request.\n", f"{prefix}/modules/assets.md": "# Assets\nUNRELATED_ASSET_DETAIL is scoped to asset tasks.\n"}
        return {"schema_version": 1, "project_root": str(self.project), "bootstrap_approved": True, "evidence": {"src/api.py": INDEX.file_hash(self.project / "src/api.py")}, "files": [{"path": relative, "expected_sha256": INDEX.file_hash(self.project / relative), "content": content} for relative, content in contents.items()]}

    def bootstrap(self):
        result = INDEX.apply_plan(self.project, self.plan(), self.work)
        self.assertEqual(result["status"], "complete", result)
        return result

    def cli(self, command, *arguments):
        return subprocess.run([sys.executable, "-B", str(SCRIPT), command, "--project-root", str(self.project), *arguments], capture_output=True, text=True, timeout=30, check=False, **hidden_process_options())

    def test_real_cli_bootstrap_repeat_and_selected_route(self):
        first = self.cli("inspect", "--phase", "start")
        self.assertEqual(json.loads(first.stdout)["status"], "approval_required")
        first = self.cli("inspect", "--phase", "start", "--allow-bootstrap")
        before = json.loads(first.stdout)
        self.assertEqual(first.returncode, 2)
        self.assertEqual(before["status"], "missing")
        self.assertIn("src/AGENTS.md", before["discovery"]["agents_files"])
        self.assertNotIn("def request", first.stdout)
        plan_path = self.work / "plan.json"
        plan_path.write_text(json.dumps(self.plan()), encoding="utf-8")
        applied = self.cli("apply", "--plan", str(plan_path), "--work-dir", str(self.work))
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        fresh = self.cli("check")
        self.assertEqual(json.loads(fresh.stdout)["status"], "ready")
        self.assertTrue((self.project / "skills/ai-index/SKILL.md").is_file())
        self.assertFalse((self.project / INDEX.LEGACY_INDEX_DIRECTORY).exists())
        self.assertTrue(json.loads(fresh.stdout)["structural_check_only"])
        routed = self.cli("route", "--module", "api")
        route = json.loads(routed.stdout)
        self.assertEqual(route["sources"], ["src/api.py"])
        self.assertEqual(route["code_targets"], [])
        self.assertEqual(route["dependencies"][0]["module"], "assets")
        self.assertNotIn("UNRELATED_ASSET_DETAIL", routed.stdout)
        self.assertNotIn("content", route)
        timestamps = {record["path"]: (self.project / record["path"]).stat().st_mtime_ns for record in self.plan()["files"]}
        plan_path.write_text(json.dumps(self.plan()), encoding="utf-8")
        repeated = self.cli("apply", "--plan", str(plan_path), "--work-dir", str(self.work))
        self.assertEqual(json.loads(repeated.stdout)["status"], "unchanged")
        self.assertEqual(timestamps, {path: (self.project / path).stat().st_mtime_ns for path in timestamps})
        self.assertEqual((self.project / "src/AGENTS.md").read_text(), "Scoped source instructions must survive.\n")
        self.assertEqual((self.project / "unrelated.txt").read_text(), "uncommitted user work\n")
        self.assertFalse(list(self.work.glob("ai-index-recovery-*")))

    def test_missing_index_repeats_approval_without_project_discovery(self):
        with mock.patch.object(INDEX, "validate_index", side_effect=AssertionError("content read before consent")), mock.patch.object(INDEX, "bootstrap_inventory", side_effect=AssertionError("tree discovery before consent")), mock.patch.object(INDEX, "shallow_structure", side_effect=AssertionError("directory listing before consent")):
            for phase in ("start", "end", "start"):
                result = INDEX.check_project(self.project, phase)
                self.assertEqual(result["status"], "approval_required")
                self.assertEqual(result["required_action"], "ask_user")
                self.assertTrue(result["blocks_project_work"])
                self.assertEqual(result["remind_at"], "next_project_start_or_resume")
                self.assertEqual(result["index_state"], "missing")
                self.assertEqual(result["read_scope"], "index_presence_only")
                self.assertNotIn("discovery", result)
                self.assertNotIn("structure", result)
        self.assertFalse((self.project / "AGENTS.md").exists())
        self.assertFalse((self.project / INDEX.MANIFEST_PATH).exists())

    def test_reference_scope_skips_real_cli_prompts_routes_and_writes(self):
        for state in ("missing", "partial", "complete"):
            with self.subTest(state=state):
                if state == "partial":
                    self.write(INDEX.MANIFEST_PATH, "malformed reference index\n")
                elif state == "complete":
                    self.bootstrap()
                before = {path.relative_to(self.project).as_posix(): path.read_bytes() for path in self.project.rglob("*") if path.is_file()}
                for command, arguments in (("inspect", ("--phase", "start")), ("inspect", ("--phase", "end", "--allow-bootstrap")), ("check", ()), ("route", ("--module", "api", "--target", "request")), ("apply", ("--plan", str(self.base / "unread-plan.json"), "--work-dir", str(self.base / "unused-work"))), ("cache", ("--apply",))):
                    result = self.cli(command, "--project-scope", "reference", *arguments)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    payload = json.loads(result.stdout)
                    self.assertEqual(payload["status"], "skipped")
                    self.assertEqual(payload["project_scope"], "reference")
                    self.assertEqual(payload["read_scope"], "none")
                    self.assertFalse(payload["blocks_project_work"])
                    for forbidden in ("question", "required_action", "discovery", "documents", "excerpt"):
                        self.assertNotIn(forbidden, payload)
                after = {path.relative_to(self.project).as_posix(): path.read_bytes() for path in self.project.rglob("*") if path.is_file()}
                self.assertEqual(before, after)
        current = self.cli("check", "--project-scope", "current")
        self.assertEqual(json.loads(current.stdout)["status"], "ready")

    def test_reference_api_skips_before_index_reads_or_artifact_allocation(self):
        with mock.patch.object(INDEX, "bootstrap_state", side_effect=AssertionError("reference presence check")), mock.patch.object(INDEX, "validate_index", side_effect=AssertionError("reference content read")), mock.patch.object(INDEX, "validate_task_directory", side_effect=AssertionError("reference write preparation")), mock.patch.object(INDEX, "project_lock", side_effect=AssertionError("reference lock allocation")):
            results = (INDEX.check_project(self.project, project_scope="reference"), INDEX.route_module(self.project, project_scope="reference"), INDEX.apply_plan(self.project, None, None, project_scope="reference"), INDEX.sync_cache_index(self.project, apply=True, project_scope="reference"))
            self.assertTrue(all(result["status"] == "skipped" for result in results))
        with self.assertRaisesRegex(ValueError, "project_scope"):
            INDEX.check_project(self.project, project_scope="unknown")
        self.assertEqual(json.loads(self.cli("inspect", "--project-scope", "current").stdout)["status"], "approval_required")
        self.assertFalse((self.project / INDEX.INDEX_DIRECTORY).exists())

    def test_visible_index_real_cli_repair_route_and_scoped_apply(self):
        visible = INDEX.VISIBLE_INDEX_DIRECTORY
        (self.project / visible).mkdir(parents=True)
        plan = json.loads(json.dumps(self.plan()).replace(INDEX.INDEX_DIRECTORY, visible))
        plan.pop("bootstrap_approved")
        plan_path = self.work / "visible-plan.json"
        plan_path.write_text(json.dumps(plan), encoding="utf-8")
        applied = self.cli("apply", "--plan", str(plan_path), "--work-dir", str(self.work))
        self.assertEqual(json.loads(applied.stdout)["status"], "complete", applied.stdout)
        inspected = json.loads(self.cli("inspect").stdout)
        self.assertEqual(inspected["status"], "ready", inspected)
        self.assertIn(f"{visible}/SKILL.md", inspected["documents"])
        routed = json.loads(self.cli("route", "--module", "api").stdout)
        self.assertEqual(routed["document"], f"{visible}/modules/api.md")
        self.assertFalse((self.project / ".agents").exists())
        target = f"{visible}/modules/api.md"
        update = {"schema_version": 1, "project_root": str(self.project), "evidence": plan["evidence"], "files": [{"path": target, "expected_sha256": INDEX.file_hash(self.project / target), "content": "# API\nCurrent request owner: src/api.py.\n"}]}
        self.assertEqual(INDEX.apply_plan(self.project, update, self.work)["status"], "complete")
        self.assertIn("Current request owner", (self.project / target).read_text())
        self.assertFalse((self.project / ".agents").exists())
        for forbidden in (f"{INDEX.LEGACY_INDEX_DIRECTORY}/rules/extra.md", "skills/another-skill/SKILL.md", "src/api.py"):
            with self.subTest(forbidden=forbidden), self.assertRaisesRegex(ValueError, "outside"):
                INDEX.guidance_target(self.project, forbidden)

    def test_cache_cli_refresh_tracks_current_owners_without_payload_deletion(self):
        missing = json.loads(self.cli("cache", "--apply").stdout)
        self.assertEqual(missing["status"], "approval_required")
        self.assertFalse((self.project / INDEX.INDEX_DIRECTORY).exists())
        for record in self.plan()["files"]:
            self.write(record["path"], record["content"])
        task = self.write("Cache/temp-upload/native-export/object.bin", "consumed compiler output")
        remote = self.write("Cache/remote-assets/private/payload.bin", "canonical asset")
        local = self.write("Cache/remote-local-case/case.txt", "local fixture")
        record = {"path": str(task.parent.parent), "project_root": str(self.project), "task_id": "upload", "state": "complete", "heartbeat": 100, "disposable_reason": "upload accepted and no local continuation"}
        self.write(f"Cache/{INDEX.task_cache_cleanup.REGISTRY}/runs/example.json", json.dumps(record))
        folder = f"{INDEX.INDEX_DIRECTORY}/cache"
        self.write(f"{folder}/owners.json", json.dumps({"schema_version": 1, "owners": [{"path": "Cache/remote-assets", "kind": "remote", "consumer": "asset loader", "sync": "native manifest synchronization", "cleanup": "asset owner only"}, {"path": "Cache/remote-local-case", "kind": "remote", "consumer": "local test only"}]}))
        inspected = json.loads(self.cli("inspect").stdout)
        self.assertEqual(inspected["cache_management"]["required_action"], "refresh_cache_index")
        self.assertFalse((self.project / folder / "current.json").exists())
        applied = self.cli("cache", "--apply")
        self.assertEqual(applied.returncode, 0, applied.stdout + applied.stderr)
        inventory = json.loads((self.project / folder / "current.json").read_text())
        rows = {row["path"]: row for row in inventory["entries"]}
        self.assertEqual(rows["Cache/temp-upload"]["state"], "complete")
        alias = self.project.with_name(self.project.name.upper())
        if alias.is_dir() and alias.samefile(self.project):
            alias_inventory = INDEX.collect_cache_inventory(alias)
            self.assertEqual(alias_inventory["issues"], [])
            self.assertEqual(alias_inventory["entries"], inventory["entries"])
        self.assertEqual(rows["Cache/remote-assets"]["kind"], "remote_requires_review")
        self.assertEqual(rows["Cache/remote-assets"]["sync"], "native manifest synchronization")
        self.assertEqual(rows["Cache/remote-local-case"]["kind"], "remote_requires_review")
        self.assertEqual(inventory["cleanup_after_idle_seconds"], 24 * 3600)
        self.assertEqual(inventory["codex_sessions"], "user_managed_excluded")
        self.assertNotIn("payload.bin", json.dumps(inventory))
        self.assertEqual(task.read_text(), "consumed compiler output")
        self.assertEqual(remote.read_text(), "canonical asset")
        self.assertEqual(local.read_text(), "local fixture")
        self.assertIn("current.json", (self.project / folder / ".gitignore").read_text().splitlines())
        repeat = self.cli("cache", "--apply")
        self.assertEqual(json.loads(repeat.stdout)["status"], "unchanged")
        task.unlink()
        task.parent.rmdir()
        task.parent.parent.rmdir()
        refreshed = self.cli("cache", "--apply")
        self.assertEqual(refreshed.returncode, 0, refreshed.stdout)
        rows = json.loads((self.project / folder / "current.json").read_text())["entries"]
        self.assertNotIn("Cache/temp-upload", [row["path"] for row in rows])
        self.assertTrue((self.project / f"Cache/{INDEX.task_cache_cleanup.REGISTRY}/runs/example.json").exists())
        self.assertEqual(json.loads(self.cli("inspect").stdout)["cache_management"]["status"], "ready")
        skill = self.project / INDEX.SKILL_PATH
        skill.write_text(skill.read_text() + "\nRead [Cache ownership](cache/README.md).\n")
        (self.project / folder / "current.json").unlink()
        cloned = json.loads(self.cli("inspect").stdout)
        self.assertEqual(cloned["status"], "ready", cloned)
        self.assertEqual(cloned["cache_management"]["required_action"], "refresh_cache_index")

    def test_cache_refresh_preserves_windows_line_endings_and_is_idempotent(self):
        for record in self.plan()["files"]:
            self.write(record["path"], record["content"])
        folder = self.project / INDEX.INDEX_DIRECTORY / "cache"
        folder.mkdir(parents=True)
        ignore = folder / ".gitignore"
        original = b"personal-entry\r\n\r\n# managed-cache-current-start\r\ncurrent.json\r\n*.pending\r\n# managed-cache-current-end\r\n"
        ignore.write_bytes(original)
        first = self.cli("cache", "--apply")
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertEqual(ignore.read_bytes(), original)
        self.assertEqual(json.loads(self.cli("cache", "--apply").stdout)["status"], "unchanged")
        self.assertEqual(ignore.read_bytes(), original)

    def test_cache_inventory_bounds_rows_and_preserves_authored_policy(self):
        for record in self.plan()["files"]:
            self.write(record["path"], record["content"])
        folder = f"{INDEX.INDEX_DIRECTORY}/cache"
        readme = self.write(f"{folder}/README.md", "# Cache\nProject-specific source assets remain protected.\n")
        ignore = self.write(f"{folder}/.gitignore", "current.json\n!current.json\n")
        for index in range(INDEX.MAX_CACHE_ROWS + 3):
            self.write(f"Cache/temp-case-{index:04d}/payload.txt", "unused case")
        result = INDEX.sync_cache_index(self.project, apply=True)
        self.assertEqual(result["entry_count"], INDEX.MAX_CACHE_ROWS + 4)
        current = self.project / folder / "current.json"
        first = current.read_bytes()
        rows = json.loads(first)
        self.assertEqual(len(rows["entries"]), INDEX.MAX_CACHE_ROWS)
        self.assertEqual(rows["omitted_count"], 4)
        self.assertEqual(readme.read_text(), "# Cache\nProject-specific source assets remain protected.\n")
        self.assertTrue(ignore.read_text().endswith(INDEX.CACHE_IGNORE_BLOCK))
        self.assertIn("!current.json", ignore.read_text())
        self.assertEqual(INDEX.sync_cache_index(self.project, apply=True)["status"], "unchanged")
        self.assertEqual(first, current.read_bytes())

    def test_cache_inventory_rejects_policy_escape_and_never_follows_remote_payload(self):
        for record in self.plan()["files"]:
            self.write(record["path"], record["content"])
        folder = f"{INDEX.INDEX_DIRECTORY}/cache"
        self.write("Cache/remote-assets/private/secret.txt", "private payload")
        original = Path.iterdir
        def guarded_iterdir(path):
            if "remote-assets" in path.parts:
                raise AssertionError("remote payload traversal")
            return original(path)
        with mock.patch.object(Path, "iterdir", guarded_iterdir):
            self.assertEqual(INDEX.sync_cache_index(self.project, apply=True)["status"], "complete")
        current = (self.project / folder / "current.json").read_bytes()
        self.write(f"{folder}/owners.json", json.dumps({"schema_version": 1, "owners": [{"path": "Cache/../../outside", "kind": "durable"}]}))
        rejected = self.cli("cache", "--apply")
        self.assertEqual(rejected.returncode, 2)
        self.assertEqual((self.project / folder / "current.json").read_bytes(), current)
        inspected = json.loads(self.cli("inspect").stdout)
        self.assertEqual(inspected["status"], "ready", inspected)
        self.assertEqual(inspected["cache_management"]["required_action"], "review_cache_owner")

    def test_legacy_only_index_remains_readable_until_migrated(self):
        for record in self.plan()["files"]:
            self.write(record["path"].replace(INDEX.INDEX_DIRECTORY, INDEX.LEGACY_INDEX_DIRECTORY), record["content"].replace(INDEX.INDEX_DIRECTORY, INDEX.LEGACY_INDEX_DIRECTORY))
        result = json.loads(self.cli("route", "--module", "api").stdout)
        self.assertEqual(result["status"], "ready", result)
        self.assertEqual(result["document"], f"{INDEX.LEGACY_INDEX_DIRECTORY}/modules/api.md")
        self.assertFalse((self.project / INDEX.INDEX_DIRECTORY).exists())

    def test_visible_owner_precedes_existing_legacy_without_rewriting_it(self):
        self.bootstrap()
        legacy = {}
        for record in self.plan()["files"]:
            if record["path"].startswith(INDEX.INDEX_DIRECTORY):
                path = record["path"].replace(INDEX.INDEX_DIRECTORY, INDEX.LEGACY_INDEX_DIRECTORY)
                self.write(path, record["content"].replace(INDEX.INDEX_DIRECTORY, INDEX.LEGACY_INDEX_DIRECTORY))
                legacy[path] = (self.project / path).read_bytes()
        result = INDEX.check_project(self.project)
        self.assertEqual(result["status"], "ready", result)
        self.assertIn(f"{INDEX.VISIBLE_INDEX_DIRECTORY}/index.json", result["documents"])
        self.assertNotIn(f"{INDEX.LEGACY_INDEX_DIRECTORY}/index.json", result["documents"])
        self.assertEqual(legacy, {relative: (self.project / relative).read_bytes() for relative in legacy})

    def test_partial_visible_owner_is_repair_case_without_legacy_fallback(self):
        for record in self.plan()["files"]:
            self.write(record["path"].replace(INDEX.INDEX_DIRECTORY, INDEX.LEGACY_INDEX_DIRECTORY), record["content"].replace(INDEX.INDEX_DIRECTORY, INDEX.LEGACY_INDEX_DIRECTORY))
        (self.project / INDEX.VISIBLE_INDEX_DIRECTORY).mkdir(parents=True)
        for command in ("inspect", "check", "route"):
            result = json.loads(self.cli(command).stdout)
            self.assertEqual(result["status"], "needs_review", result)
            self.assertNotIn("question", result)
            self.assertIn(f"{INDEX.VISIBLE_INDEX_DIRECTORY}/SKILL.md", result["documents"])

    def test_existing_partial_index_is_repaired_without_another_bootstrap_question(self):
        for state in ("directory-only", "entry-only", "manifest-only", "empty-manifest", "malformed-manifest", "empty-routes"):
            with self.subTest(state=state):
                (self.project / INDEX.INDEX_DIRECTORY).mkdir(parents=True, exist_ok=True)
                for relative in (INDEX.SKILL_PATH, INDEX.MANIFEST_PATH):
                    (self.project / relative).unlink(missing_ok=True)
                if state not in {"directory-only", "manifest-only"}:
                    self.write(INDEX.SKILL_PATH, "Unfinished index.\n")
                if state in {"manifest-only", "empty-manifest"}:
                    self.write(INDEX.MANIFEST_PATH, "{}\n")
                if state == "malformed-manifest":
                    self.write(INDEX.MANIFEST_PATH, "{\n")
                if state == "empty-routes":
                    self.write(INDEX.MANIFEST_PATH, json.dumps({"schema_version": 1, "rules": {}, "modules": []}))
                for command, arguments in (("inspect", ("--phase", "start")), ("inspect", ("--phase", "end")), ("check", ()), ("route", ())):
                    result = self.cli(command, *arguments)
                    payload = json.loads(result.stdout)
                    self.assertEqual(payload["status"], "needs_review", payload)
                    self.assertNotIn("required_action", payload)
                    self.assertNotIn("question", payload)
                    self.assertNotIn("discovery", payload)
                plan = self.plan()
                plan.pop("bootstrap_approved")
                self.assertEqual(INDEX.apply_plan(self.project, plan, self.work)["status"], "complete")
                self.assertEqual(json.loads(self.cli("check").stdout)["status"], "ready")

    def test_all_unapproved_cli_entrypoints_keep_the_question_visible(self):
        for command, arguments in (("inspect", ("--phase", "start")), ("inspect", ("--phase", "end")), ("check", ()), ("route", ()), ("route", ("--target", "request")), ("route", ("--module", "api")), ("route", ("--module", "api", "--target", "request"))):
            with self.subTest(command=command, arguments=arguments):
                result = self.cli(command, *arguments)
                payload = json.loads(result.stdout)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(payload["required_action"], "ask_user")
                self.assertTrue(payload["blocks_project_work"])
                self.assertIn("create", payload["question"])
                self.assertNotIn("discovery", payload)
                self.assertNotIn("structure", payload)
        self.assertFalse((self.project / "AGENTS.md").exists())

    def test_code_target_cli_menu_selected_excerpt_and_moved_anchor(self):
        self.bootstrap()
        manifest = self.manifest()
        manifest["modules"][0]["code_targets"] = [{"id": "request", "file": "src/api.py", "symbol": "request", "anchor": "def request():", "summary": "Accept a request.", "related": [{"module": "assets", "target": "original", "reason": "Read the original only when changing asset handling."}]}]
        manifest["modules"][1]["code_targets"] = [{"id": "original", "file": "assets/original.txt", "symbol": "original", "anchor": "source asset", "summary": "Canonical request asset."}]
        self.write(INDEX.MANIFEST_PATH, json.dumps(manifest))
        (self.project / "src/api.py").write_bytes(b"\xff")
        (self.project / "assets/original.txt").write_bytes(b"\xff")
        modules = self.cli("route")
        self.assertEqual(modules.returncode, 0, modules.stdout + modules.stderr)
        self.assertEqual(json.loads(modules.stdout), {"status": "ready", "structural_check_only": True, "modules": [{key: module[key] for key in ("id", "summary", "document")} for module in manifest["modules"]]})
        for detail in ("src/api.py", "assets/original.txt", "code_targets", "anchor", "def request", "Canonical request asset", "Read the original only"):
            self.assertNotIn(detail, modules.stdout)
        missing_module = self.cli("route", "--target", "request")
        self.assertEqual(missing_module.returncode, 2)
        self.assertEqual(json.loads(missing_module.stdout)["status"], "needs_review")
        self.assertIn("--target requires --module", json.loads(missing_module.stdout)["issues"][0])
        menu = self.cli("route", "--module", "api")
        self.assertEqual(menu.returncode, 0, menu.stdout + menu.stderr)
        self.assertEqual(json.loads(menu.stdout)["code_targets"][0]["symbol"], "request")
        self.assertNotIn("excerpt", json.loads(menu.stdout))
        source = "# preceding context\n" * 50 + "def request():\n    return 'accepted'\n" + "# following context\n" * 50
        self.write("src/api.py", source)
        selected = self.cli("route", "--module", "api", "--target", "request", "--context-lines", "40")
        payload = json.loads(selected.stdout)
        self.assertEqual(selected.returncode, 0, selected.stdout + selected.stderr)
        self.assertEqual(payload["location"], {"line": 51, "start_line": 11, "end_line": 91})
        self.assertEqual(len(payload["excerpt"].splitlines()), 81)
        self.assertIn("return 'accepted'", payload["excerpt"])
        self.assertEqual(payload["source_sha256"], INDEX.file_hash(self.project / "src/api.py"))
        self.assertFalse(payload["structural_check_only"])
        self.assertEqual(payload["related"], [{"module": "assets", "target": "original", "reason": "Read the original only when changing asset handling.", "file": "assets/original.txt", "symbol": "original"}])
        self.write("src/api.py", "# inserted later\n" + source)
        moved = self.cli("route", "--module", "api", "--target", "request", "--context-lines", "0")
        current = json.loads(moved.stdout)
        self.assertEqual(moved.returncode, 0, moved.stdout + moved.stderr)
        self.assertEqual(current["location"], {"line": 52, "start_line": 52, "end_line": 52})
        self.assertEqual(current["excerpt"], "def request():")
        self.assertNotEqual(current["source_sha256"], payload["source_sha256"])

    def test_code_target_cli_stale_unknown_and_bounded_failures(self):
        self.bootstrap()
        manifest = self.manifest()
        manifest["modules"][0]["code_targets"] = [{"id": "request", "file": "src/api.py", "symbol": "request", "anchor": "def request():", "summary": "Accept a request."}]
        self.write(INDEX.MANIFEST_PATH, json.dumps(manifest))
        oversized_excerpt = "def request():\n" + "x" * (INDEX.MAX_EXCERPT_BYTES + 1)
        for source in ("def renamed():\n    return 'accepted'\n", "def request():\n    pass\ndef request():\n    pass\n", "x" * (INDEX.MAX_SOURCE_BYTES + 1), oversized_excerpt):
            with self.subTest(source_length=len(source)):
                self.write("src/api.py", source)
                result = self.cli("route", "--module", "api", "--target", "request")
                payload = json.loads(result.stdout)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(payload["status"], "needs_review")
                self.assertNotIn("excerpt", payload)
                self.assertTrue(payload["issues"])
                if source == oversized_excerpt:
                    self.assertIn("16 KiB", payload["issues"][0])
                    reduced = self.cli("route", "--module", "api", "--target", "request", "--context-lines", "0")
                    self.assertEqual(reduced.returncode, 0, reduced.stdout + reduced.stderr)
                    self.assertEqual(json.loads(reduced.stdout)["excerpt"], "def request():")
        (self.project / "src/api.py").write_bytes(b"\xff")
        undecodable = self.cli("route", "--module", "api", "--target", "request")
        self.assertEqual(undecodable.returncode, 2)
        self.assertEqual(json.loads(undecodable.stdout)["status"], "pending")
        self.assertIn("utf-8", json.loads(undecodable.stdout)["reason"])
        self.assertNotIn("Traceback", undecodable.stderr)
        missing = self.cli("route", "--module", "api", "--target", "unknown")
        self.assertEqual(missing.returncode, 2)
        self.assertIn("unknown code target", json.loads(missing.stdout)["issues"][0])
        for context in ("-1", "41"):
            with self.subTest(context=context):
                result = self.cli("route", "--module", "api", "--target", "request", "--context-lines", context)
                self.assertEqual(result.returncode, 2)
                self.assertIn("between 0 and 40", json.loads(result.stdout)["reason"])

    def indexed_feature(self):
        self.bootstrap()
        manifest = self.manifest()
        api, assets = manifest["modules"]
        api["code_targets"] = [{"id": "request", "file": "src/api.py", "symbol": "request",
                                "anchor": "def request():", "summary": "Accept a request."}]
        assets["code_targets"] = [{"id": "source", "file": "assets/original.txt", "symbol": "original",
                                   "anchor": "source asset", "summary": "Read the selected asset."}]
        api["features"] = [{"id": "submit", "action": "Submit a request.", "steps": ["request", "assets/source"],
                            "result": "The original stays intact.", "verify": "Read the source after submitting twice.",
                            "pitfalls": [{"symptom": "The second response differs.", "cause": "Mutated input.",
                                          "guard": "Copy before editing.", "check": "Compare both responses."}]}]
        self.write(INDEX.MANIFEST_PATH, json.dumps(manifest))
        return manifest

    def test_feature_route_resolves_dependency_and_withholds_stale_claims(self):
        manifest = self.indexed_feature()
        menu = json.loads(self.cli("route", "--module", "api").stdout)
        self.assertEqual(menu["features"], [{"id": "submit", "action": "Submit a request."}])
        arguments = ("route", "--module", "api", "--feature", "submit")
        route = json.loads(self.cli(*arguments).stdout)
        self.assertEqual(route["feature"], manifest["modules"][0]["features"][0])
        reverse = json.loads(self.cli("route", "--module", "assets", "--target", "source").stdout)
        self.assertEqual(reverse["features"][0]["feature"], "submit")
        self.assertEqual([step["symbol"] for step in route["steps"]], ["request", "original"])
        self.assertNotIn("def request", json.dumps(route))
        for args in [("route", "--feature", "submit"), (*arguments, "--target", "request"), (*arguments[:-1], "unknown")]:
            self.assertEqual(self.cli(*args).returncode, 2)
        self.write("assets/original.txt", "source asset\nsource asset\n")
        self.assertEqual(self.cli("check").returncode, 0)
        blocked = json.loads(self.cli(*arguments).stdout)
        self.assertNotIn("feature", blocked)
        self.assertEqual(blocked["anchors"]["failures"][0]["reason"], "ambiguous_anchor")
        review = json.loads(self.cli("inspect", "--phase", "end", "--changed-path", "src/api.py").stdout)
        self.assertEqual(review["status"], "needs_review")
        self.assertEqual(review["coverage"]["anchors"]["selected"], 2)
        self.assertEqual(review["coverage"]["features"], [{"module": "api", "feature": "submit"}])
        self.write("src/api.py", "def renamed():\n    pass\n")
        audit = json.loads(self.cli("inspect", "--audit-all").stdout)
        self.assertEqual({f["reason"] for f in audit["coverage"]["anchors"]["failures"]}, {"missing_anchor", "ambiguous_anchor"})
        self.assertNotIn("def renamed", json.dumps(audit))

    def test_invalid_features_do_not_replace_the_live_index(self):
        manifest = self.indexed_feature()
        owner = manifest["modules"][0]
        feature = owner["features"][0]
        before = INDEX.file_hash(self.project / INDEX.MANIFEST_PATH)
        for override in [{"steps": []}, {"steps": ["assets/source"]}, {"steps": ["request", "missing"]},
                         {"verify": ""}, {"pitfalls": [{"symptom": "Stale"}]}, {"result": "x" * 501}]:
            owner["features"] = [{**feature, **override}]
            plan = self.plan()
            plan["files"] = [{"path": INDEX.MANIFEST_PATH, "expected_sha256": before, "content": json.dumps(manifest)}]
            self.assertEqual(INDEX.apply_plan(self.project, plan, self.work)["status"], "pending", override)
            self.assertEqual(INDEX.file_hash(self.project / INDEX.MANIFEST_PATH), before)
        owner["features"] = [feature]
        owner["dependencies"] = []
        self.write(INDEX.MANIFEST_PATH, json.dumps(manifest))
        self.assertEqual(self.cli("check").returncode, 2)

    def test_git_review_catches_missed_commit_and_unrelated_index_edits(self):
        manifest = self.indexed_feature()

        def git(*args):
            command = git_command("-c", "user.name=Index Test", "-c", "user.email=index@example.invalid", "-c", "commit.gpgsign=false", *args)
            return subprocess.run(command, cwd=self.project, check=True, text=True, capture_output=True, timeout=15, **hidden_process_options()).stdout.strip()

        git("init", "-q")
        git("add", ".")
        git("commit", "-qm", "Index the request")
        base = git("rev-parse", "HEAD")
        self.write("src/api.py", "def request():\n    return 'changed'\n")
        git("commit", "-qam", "Change the result without updating the index")
        self.write("assets/new file.txt", "new asset")
        self.write("assets/original.txt", "# note\nsource asset\n")
        git("add", "assets/original.txt")
        before = git("status", "--porcelain")
        startup = json.loads(self.cli("inspect", "--git").stdout)
        self.assertEqual(startup["git"]["base"], base)
        self.assertEqual(startup["coverage"]["changed_without_target"], ["assets/new file.txt"])
        self.assertEqual(startup["coverage"]["modules_without_index_change"], ["api", "assets"])
        self.assertEqual(git("status", "--porcelain"), before)
        manifest["modules"][1]["summary"] = "New asset contract."
        self.write(INDEX.MANIFEST_PATH, json.dumps(manifest))
        end = ("inspect", "--phase", "end", "--since", base)
        self.assertEqual(json.loads(self.cli(*end).stdout)["coverage"]["modules_without_index_change"], ["api"])
        self.assertEqual(self.cli(*end).returncode, 2)
        self.write(manifest["modules"][0]["document"], "# API\nRead the changed response field.\n")
        final = json.loads(self.cli(*end).stdout)
        self.assertEqual(final["status"], "ready", final)
        self.assertEqual(final["coverage"]["modules_without_index_change"], [])
        self.assertEqual(self.cli("inspect", "--since", "HEAD").returncode, 2)

    def test_audit_scope_consent_and_markdown_only_owner(self):
        args = ("inspect", "--git", "--audit-all", "--vault", str(self.base / "missing"))
        self.assertEqual(json.loads(self.cli(*args).stdout)["status"], "approval_required")
        self.assertEqual(json.loads(self.cli(*args, "--project-scope", "reference").stdout)["status"], "skipped")
        f = self.write("AI-INDEX.md", "# Existing routes\n")
        self.assertEqual(json.loads(self.cli(*args).stdout)["required_action"], "review_markdown_index")
        self.assertEqual(json.loads(self.cli("cache", "--apply").stdout)["status"], "skipped")
        self.assertEqual(INDEX.apply_plan(self.project, self.plan(), self.work)["status"], "pending")
        self.assertEqual(f.read_text(), "# Existing routes\n")
        self.assertFalse((self.project / INDEX.INDEX_DIRECTORY).exists())
        self.assertFalse((self.base / "missing").exists())

    def test_audit_keeps_memory_status_separate_and_checks_only_selected_sources(self):
        self.indexed_feature()
        self.write("assets/extra.txt", "new")
        (self.project / "src/api.py").write_bytes(b"\xff")
        missing = self.base / "missing"
        result = json.loads(self.cli("inspect", "--changed-path", "assets/extra.txt", "--vault", str(missing)).stdout)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["memory"]["status"], "pending")
        self.assertEqual(result["coverage"]["anchors"]["selected"], 0)
        self.assertEqual(result["coverage"]["changed_without_feature"], ["assets/extra.txt"])
        self.assertFalse(missing.exists())
        all_routes = json.loads(self.cli("inspect", "--audit-all").stdout)
        self.assertEqual(all_routes["coverage"]["anchors"]["failures"][0]["reason"], "unreadable_source")

    def test_code_target_metadata_rejects_unsafe_ownership_and_relations(self):
        self.bootstrap()
        entry = {"id": "request", "file": "src/api.py", "symbol": "request", "anchor": "def request():", "summary": "Accept a request."}
        relation = {"module": "assets", "target": "original", "reason": "Relevant asset contract."}
        cases = [("../outside.py", None), (str(self.project / "src/api.py"), None), ("assets/original.txt", None), ("src/missing.py", None), (None, [{"module": "assets", "target": "missing", "reason": "Unknown target."}]), (None, [relation, relation]), (None, [{"module": "api", "target": "request", "reason": "Self reference."}]), (None, [{"module": "assets", "target": "original", "reason": ""}])]
        for file, related in cases:
            with self.subTest(file=file, related=related):
                manifest = self.manifest()
                target = dict(entry)
                if file is not None:
                    target["file"] = file
                if related is not None:
                    target["related"] = related
                manifest["modules"][0]["code_targets"] = [target]
                manifest["modules"][1]["code_targets"] = [{"id": "original", "file": "assets/original.txt", "symbol": "original", "anchor": "source asset", "summary": "Canonical asset."}]
                self.write(INDEX.MANIFEST_PATH, json.dumps(manifest))
                result = self.cli("check")
                self.assertEqual(result.returncode, 2)
                self.assertEqual(json.loads(result.stdout)["status"], "needs_review")
                self.assertTrue(json.loads(result.stdout)["issues"])
        for invalid in ([entry, entry], [{**entry, "anchor": "def request():\n    pass"}], [{**entry, "line": 1}]):
            with self.subTest(invalid=invalid):
                manifest = self.manifest()
                manifest["modules"][0]["code_targets"] = invalid
                self.write(INDEX.MANIFEST_PATH, json.dumps(manifest))
                result = self.cli("check")
                self.assertEqual(result.returncode, 2)
                self.assertTrue(json.loads(result.stdout)["issues"])

    def test_bootstrap_cannot_apply_without_explicit_approval_and_existing_index_needs_no_new_approval(self):
        plan = self.plan()
        plan.pop("bootstrap_approved")
        denied = INDEX.apply_plan(self.project, plan, self.work)
        self.assertEqual(denied["status"], "pending")
        self.assertIn("explicit user approval", denied["reason"])
        self.assertFalse((self.project / INDEX.SKILL_PATH).exists())
        plan["bootstrap_approved"] = True
        self.assertEqual(INDEX.apply_plan(self.project, plan, self.work)["status"], "complete")
        plan = self.plan()
        plan.pop("bootstrap_approved")
        self.assertEqual(INDEX.apply_plan(self.project, plan, self.work)["status"], "unchanged")
        document = f"{INDEX.INDEX_DIRECTORY}/modules/worker.md"
        manifest = next(record for record in plan["files"] if record["path"] == INDEX.MANIFEST_PATH)
        expanded = json.loads(manifest["content"])
        expanded["modules"].append({"id": "worker", "summary": "Worker request handling", "document": document, "sources": ["src/api.py"], "dependencies": []})
        manifest["content"] = json.dumps(expanded)
        plan["files"].append({"path": document, "expected_sha256": None, "content": "# Worker\nReuse the request handler.\n"})
        self.assertEqual(INDEX.apply_plan(self.project, plan, self.work)["status"], "complete")
        self.assertEqual(json.loads(self.cli("route", "--module", "worker").stdout)["status"], "ready")
        self.assertEqual(INDEX.check_project(self.project)["status"], "ready")

    def test_existing_index_does_not_discover_the_whole_project(self):
        self.bootstrap()
        with mock.patch.object(INDEX, "bootstrap_inventory", side_effect=AssertionError("unexpected whole-tree discovery")):
            result = INDEX.check_project(self.project, "end", ["src/api.py", "new-module/worker.py"])
        self.assertEqual(result["affected_modules"], ["api"])
        self.assertEqual(result["unmapped_paths"], ["new-module/worker.py"])
        self.assertEqual(result["status"], "needs_review")
        self.assertIn("src/", result["structure"])

    def test_changed_directory_source_maps_descendants_and_guidance_is_ignored(self):
        self.bootstrap()
        result = INDEX.check_project(self.project, "end", ["assets/new.png", "AGENTS.md", INDEX.SKILL_PATH])
        self.assertEqual(result["affected_modules"], ["assets"])
        self.assertEqual(result["unmapped_paths"], [])

    def test_user_intent_and_module_rename_reconcile_with_real_end_readback(self):
        self.bootstrap()
        self.write("src/jobs.py", "def submit():\n    return 'queued'\n")
        plan = self.plan()
        plan["evidence"]["src/jobs.py"] = INDEX.file_hash(self.project / "src/jobs.py")
        manifest = self.manifest()
        manifest["modules"][0].update({"id": "jobs", "summary": "Asynchronous submission", "document": f"{INDEX.INDEX_DIRECTORY}/modules/jobs.md", "sources": ["src/jobs.py"]})
        for record in plan["files"]:
            if record["path"] == INDEX.MANIFEST_PATH:
                record["content"] = json.dumps(manifest)
            if record["path"] == "AGENTS.md":
                record["content"] += "All task submissions return a job ID.\n"
            if record["path"].endswith("/modules/api.md"):
                record["content"] = None
        plan["files"].append({"path": f"{INDEX.INDEX_DIRECTORY}/modules/jobs.md", "expected_sha256": None, "content": "# Jobs\nSubmit jobs through src/jobs.py::submit.\n"})
        result = INDEX.apply_plan(self.project, plan, self.work)
        self.assertEqual(result["status"], "complete", result)
        self.assertFalse((self.project / INDEX.INDEX_DIRECTORY / "modules/api.md").exists())
        self.assertEqual(INDEX.check_project(self.project, "end", ["src/jobs.py"])["affected_modules"], ["jobs"])
        self.assertEqual(INDEX.route_module(self.project, "api")["status"], "needs_review")
        self.assertIn("job ID", (self.project / "AGENTS.md").read_text())

    def test_dangling_sources_and_dependencies_are_reported(self):
        self.bootstrap()
        (self.project / "src/api.py").unlink()
        result = INDEX.check_project(self.project)
        self.assertEqual(result["status"], "needs_review")
        self.assertTrue(any("missing module source" in issue for issue in result["issues"]))
        manifest = self.manifest()
        manifest["modules"][0]["dependencies"][0]["module"] = "unknown"
        self.write(INDEX.MANIFEST_PATH, json.dumps(manifest))
        self.assertTrue(any("unknown or self dependency" in issue for issue in INDEX.check_project(self.project)["issues"]))

    def test_stale_source_and_guidance_preimage_do_not_mutate_any_target(self):
        for stale in ("source", "guidance"):
            with self.subTest(stale=stale):
                plan = self.plan()
                if stale == "source":
                    self.write("src/api.py", "changed source\n")
                else:
                    self.write("AGENTS.md", "concurrent user guidance\n")
                before = {record["path"]: INDEX.file_hash(self.project / record["path"]) for record in plan["files"]}
                result = INDEX.apply_plan(self.project, plan, self.work)
                self.assertEqual(result["status"], "pending")
                self.assertEqual(before, {path: INDEX.file_hash(self.project / path) for path in before})

    def test_invalid_candidate_is_rejected_before_any_write(self):
        plan = self.plan()
        next(record for record in plan["files"] if record["path"].endswith("/modules/api.md"))["content"] = "See [missing](absent.md)."
        result = INDEX.apply_plan(self.project, plan, self.work)
        self.assertEqual(result["status"], "pending")
        self.assertIn("missing document link", result["reason"])
        self.assertFalse((self.project / "AGENTS.md").exists())

    def test_linked_subdocuments_are_checked_and_hashed_without_following_source_docs(self):
        self.bootstrap()
        detail = f"{INDEX.INDEX_DIRECTORY}/modules/request-details.md"
        self.write(detail, "# Request details\nSee [API](api.md) and [source](../../../src/AGENTS.md).\n")
        self.write(f"{INDEX.INDEX_DIRECTORY}/modules/api.md", "# API\nRead [request details](request-details.md).\n")
        self.write("src/AGENTS.md", "Scoped source guide with [a source-only link](not-indexed.md).\n")
        checked = self.cli("inspect", "--phase", "end")
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertEqual(json.loads(checked.stdout)["guidance_hashes"][detail], INDEX.file_hash(self.project / detail))
        self.write(detail, "# Request details\nSee [missing](absent.md).\n")
        checked = self.cli("check")
        self.assertEqual(checked.returncode, 2)
        self.assertIn("missing document link", checked.stdout)

    def test_machine_local_links_cannot_enter_an_existing_project_index(self):
        self.bootstrap()
        original = (self.project / INDEX.INDEX_DIRECTORY / "modules/api.md").read_bytes()
        asset = self.project / "assets/original.txt"
        for link in (asset.as_uri(), asset.as_posix(), "C:/another-checkout/source.txt"):
            with self.subTest(link=link):
                plan = self.plan()
                next(record for record in plan["files"] if record["path"].endswith("/modules/api.md"))["content"] = f"# API\nRead [source](<{link}>).\n"
                result = INDEX.apply_plan(self.project, plan, self.work)
                self.assertEqual(result["status"], "pending", result)
                self.assertIn("project-relative", result["reason"])
                self.assertEqual((self.project / INDEX.INDEX_DIRECTORY / "modules/api.md").read_bytes(), original)

    def test_every_proposed_guidance_document_is_validated_before_bootstrap(self):
        plan = self.plan()
        extra = f"{INDEX.INDEX_DIRECTORY}/modules/extra.md"
        plan["files"].append({"path": extra, "expected_sha256": None, "content": "# Extra\nRead [missing](absent.md).\n"})
        result = INDEX.apply_plan(self.project, plan, self.work)
        self.assertEqual(result["status"], "pending", result)
        self.assertIn("missing document link", result["reason"])
        self.assertFalse((self.project / "AGENTS.md").exists())
        self.assertFalse((self.project / extra).exists())

    def test_skill_requires_a_real_description_before_creation(self):
        plan = self.plan()
        skill = next(record for record in plan["files"] if record["path"] == INDEX.SKILL_PATH)
        skill["content"] = skill["content"].replace("description: Route project work to its owning instructions.", 'description: ""')
        result = INDEX.apply_plan(self.project, plan, self.work)
        self.assertEqual(result["status"], "pending")
        self.assertIn("nonempty frontmatter description", result["reason"])
        self.assertFalse((self.project / "AGENTS.md").exists())

    def test_new_project_indexes_its_proposed_guidance_without_invented_code(self):
        empty = self.base / "empty-project"
        empty.mkdir()
        plan = self.plan()
        plan.update({"project_root": str(empty), "evidence": {}})
        manifest = self.manifest()
        manifest["modules"] = [{"id": "project", "summary": "Initial project scope", "document": f"{INDEX.INDEX_DIRECTORY}/modules/api.md", "sources": ["AGENTS.md"], "dependencies": []}]
        next(record for record in plan["files"] if record["path"] == INDEX.MANIFEST_PATH)["content"] = json.dumps(manifest)
        empty_work = empty / "Cache/temp-ai-index"
        empty_work.mkdir(parents=True)
        result = INDEX.apply_plan(empty, plan, empty_work)
        self.assertEqual(result["status"], "complete", result)
        self.assertEqual(INDEX.route_module(empty, "project")["sources"], ["AGENTS.md"])
        self.assertFalse((empty / "src").exists())

    def test_replaying_bootstrap_preimages_is_pending_not_blindly_retried(self):
        plan = self.plan()
        self.assertEqual(INDEX.apply_plan(self.project, plan, self.work)["status"], "complete")
        result = INDEX.apply_plan(self.project, plan, self.work)
        self.assertEqual(result["status"], "pending")
        self.assertIn("preimage changed", result["reason"])
        self.assertEqual(INDEX.check_project(self.project)["status"], "ready")

    def test_forbidden_targets_path_aliases_and_empty_content_are_rejected(self):
        for target in ("../outside.md", "src/api.py", "plugins/ai-index/SKILL.md", "src/AGENTS.md", f"{INDEX.INDEX_DIRECTORY}/AGENTS.md", f"{INDEX.INDEX_DIRECTORY}/../escape.md", "C:/AGENTS.md", ".agents\\skills\\ai-index\\SKILL.md"):
            with self.subTest(target=target):
                plan = self.plan()
                plan["files"].append({"path": target, "expected_sha256": None, "content": "prohibited"})
                self.assertEqual(INDEX.apply_plan(self.project, plan, self.work)["status"], "pending")
                self.assertFalse((self.project / "AGENTS.md").exists())
        plan = self.plan()
        plan["files"][0]["content"] = " "
        self.assertEqual(INDEX.apply_plan(self.project, plan, self.work)["status"], "pending")
        plan = self.plan()
        plan["files"].append({"path": f"{INDEX.INDEX_DIRECTORY}/modules/API.md", "expected_sha256": None, "content": "alias"})
        self.assertEqual(INDEX.apply_plan(self.project, plan, self.work)["status"], "pending")

    def test_symlink_target_and_symlink_project_are_rejected(self):
        outside = self.base / "outside"
        outside.mkdir()
        try:
            (self.project / ".agents").symlink_to(outside, target_is_directory=True)
        except OSError as error:
            self.skipTest(f"host does not permit symlink creation: {error}")
        result = INDEX.apply_plan(self.project, self.plan(), self.work)
        self.assertEqual(result["status"], "pending")
        self.assertEqual(list(outside.iterdir()), [])
        alias = self.base / "alias"
        alias.symlink_to(self.project, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink"):
            INDEX.check_project(alias)

    def test_cross_project_plan_and_project_local_recovery_are_rejected(self):
        plan = self.plan()
        plan["project_root"] = str(self.base / "other")
        self.assertEqual(INDEX.apply_plan(self.project, plan, self.work)["status"], "pending")
        with self.assertRaises(ValueError):
            INDEX.apply_plan(self.project, self.plan(), self.project / "Cache")

    def test_write_failure_rolls_back_and_releases_cooperative_lock(self):
        self.write("AGENTS.md", "old root instructions\n")
        plan = self.plan()
        writer = INDEX.write_guidance

        def fail_skill(target, content):
            if target == self.project / INDEX.SKILL_PATH:
                raise OSError("injected write failure")
            writer(target, content)

        with mock.patch.object(INDEX, "write_guidance", side_effect=fail_skill):
            result = INDEX.apply_plan(self.project, plan, self.work)
        self.assertEqual(result["status"], "pending")
        self.assertEqual(result["unresolved"], [])
        self.assertEqual((self.project / "AGENTS.md").read_text(), "old root instructions\n")
        self.assertFalse((self.project / ".agents").exists())
        self.assertFalse(list(self.base.glob("artifacts/*/ai-index.lock")))

    def test_rollback_preserves_newer_writer_and_retains_exact_recovery(self):
        self.write("AGENTS.md", "old root instructions\n")
        plan = self.plan()
        writer = INDEX.write_guidance

        def concurrent_failure(target, content):
            if target == self.project / INDEX.SKILL_PATH:
                (self.project / "AGENTS.md").write_text("newer user's edit\n", encoding="utf-8")
                raise OSError("injected failure after external edit")
            writer(target, content)

        with mock.patch.object(INDEX, "write_guidance", side_effect=concurrent_failure):
            result = INDEX.apply_plan(self.project, plan, self.work)
        self.assertEqual(result["unresolved"], ["AGENTS.md"])
        self.assertEqual((self.project / "AGENTS.md").read_text(), "newer user's edit\n")
        saved = json.loads(Path(result["recovery"]).read_text())
        self.assertEqual(saved["project_root"], str(self.project))

    def test_existing_lock_is_pending_without_breaking_another_writer(self):
        owner = INDEX.project_artifact_directory(self.project, create=True)
        lock = owner / "ai-index.lock"
        lock.write_text('{"token":"another-writer","pid":1}', encoding="utf-8")
        result = INDEX.apply_plan(self.project, self.plan(), self.work)
        self.assertEqual(result["status"], "pending")
        self.assertEqual(json.loads(lock.read_text())["token"], "another-writer")
        self.assertFalse((self.project / "AGENTS.md").exists())

    def test_missing_index_inventory_prunes_generated_folders_and_nested_projects(self):
        self.write("data/generated/AGENTS.md", "not project guidance")
        self.write("vendor/package/AGENTS.md", "not project guidance")
        self.write("nested/.git/HEAD", "ref: refs/heads/main")
        self.write("nested/AGENTS.md", "independent project")
        result = INDEX.check_project(self.project, bootstrap_approved=True)
        self.assertEqual(result["discovery"]["agents_files"], ["src/AGENTS.md"])
        self.assertNotIn("data/", result["structure"])

    def test_noncanonical_existing_skill_is_reviewed_without_replacement(self):
        self.write("AGENTS.md", "Keep current project guidance.\n")
        self.write(INDEX.SKILL_PATH, "Existing custom index without machine manifest.\n")
        before = (self.project / INDEX.SKILL_PATH).read_bytes()
        result = INDEX.check_project(self.project)
        self.assertEqual(result["status"], "needs_review")
        self.assertNotIn("question", result)
        self.assertNotIn("discovery", result)
        self.assertEqual((self.project / INDEX.SKILL_PATH).read_bytes(), before)

    def test_large_root_advisory_never_erases_rules(self):
        self.bootstrap()
        source = (self.project / "AGENTS.md").read_text() + " preserve" * 900
        self.write("AGENTS.md", source)
        result = INDEX.check_project(self.project)
        self.assertTrue(any("AGENTS.md exceeds" in warning for warning in result["advisories"]))
        self.assertEqual((self.project / "AGENTS.md").read_text(), source)

    def test_compression_cli_detects_growth_and_clears_after_reviewed_apply(self):
        self.bootstrap()
        stable = {item["path"]: item["content"] for item in self.plan()["files"]}
        root = "AGENTS.md"
        module = f"{INDEX.INDEX_DIRECTORY}/modules/api.md"
        skill = INDEX.SKILL_PATH
        manifest = INDEX.MANIFEST_PATH
        self.write(root, stable[root] + "\n" * 58)
        self.write(skill, stable[skill] + "\n" * 35)  # Exactly 40 lines.
        self.assertEqual(json.loads(self.cli("inspect").stdout)["compression"]["status"], "within_budget")
        originals = {root: stable[root] + "\n" * 59, skill: stable[skill] + "\n" * 36, module: stable[module] + "旧说明" * 3300}
        expanded = self.manifest()
        expanded["modules"].extend({**expanded["modules"][0], "id": f"legacy-api-{number}"} for number in range(70))
        originals[manifest] = json.dumps(expanded, separators=(",", ":"))
        for path, content in originals.items():
            self.write(path, content)
        cache = self.write(f"{INDEX.INDEX_DIRECTORY}/cache/current.json", "\n" * 1000)
        reference = json.loads(self.cli("inspect", "--project-scope", "reference").stdout)
        self.assertNotIn("compression", reference)
        for phase in ("start", "end"):
            inspected = self.cli("inspect", "--phase", phase)
            self.assertEqual(inspected.returncode, 0, inspected.stdout)
            compression = json.loads(inspected.stdout)["compression"]
            self.assertEqual(compression["status"], "due")
            self.assertEqual(compression["required_action"], "review_index_and_project_memory")
            targets = {item["path"]: item for item in compression["targets"]}
            self.assertEqual(set(targets), set(originals))
            self.assertEqual(targets[root]["lines"], 61)
            self.assertEqual(targets[skill]["lines"], 41)
            self.assertEqual(targets[module]["reasons"], ["characters"])
            self.assertEqual(targets[manifest]["lines"], 1)
            self.assertGreater(targets[manifest]["canonical_lines"], 800)
        for path, content in originals.items():
            self.assertEqual((self.project / path).read_bytes(), content.encode())
        plan = self.plan()
        plan["files"] = [item for item in plan["files"] if item["path"] in originals]
        result = INDEX.apply_plan(self.project, plan, self.work)
        self.assertEqual(result["status"], "complete", result)
        self.assertEqual(result["compression"]["status"], "within_budget")
        self.assertEqual(json.loads(self.cli("inspect", "--phase", "end").stdout)["compression"]["status"], "within_budget")
        self.assertEqual(json.loads(self.cli("route", "--module", "api").stdout)["sources"], ["src/api.py"])
        self.assertEqual(cache.read_text(), "\n" * 1000)


if __name__ == "__main__":
    unittest.main()
