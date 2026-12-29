import json
import contextlib
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import task_artifact_paths as artifacts
import task_cache_cleanup as cleanup

sys.path.insert(0, str(SCRIPTS.parents[1] / "code-skill" / "scripts"))
from hidden_process import hidden_process_options
sys.path.insert(0, str(SCRIPTS.parents[1] / "management-skill" / "tests"))
from test_project_cache_artifact_policy import ProjectCacheTestCase


class TaskCacheCleanupTests(ProjectCacheTestCase):
    fixture_task_name = "cache-cleanup-tests"
    short_fixture = True

    def setUp(self):
        self.owner = self.fixture_root.parent
        self.root = self.fixture_root
        self.project = self.root / "project"
        self.project.mkdir()
        self.base = self.project / "Cache"
        # Native Time Machine setup has dedicated policy tests. These isolated
        # fixtures exercise cleanup, not the availability of a network backup.
        exclusion = mock.patch.object(artifacts, "_ensure_cache_backup_exclusion")
        exclusion.start()
        self.addCleanup(exclusion.stop)

    def run_root(self, task="mine"):
        return artifacts.resolve_task_artifact_root(self.project, task, artifact_root=self.base, create=True)

    def retain_run(self, project, task, run, *, state, reason, artifact_root=None):
        if state not in {"retained", "recovery"}:
            return cleanup.touch_run(project, task, run, state=state, reason=reason, artifact_root=artifact_root)
        if not any(run.iterdir()):
            (run / "required-input.bin").write_bytes(b"explicit required fixture")
        retained = [{"path": str(child.relative_to(run)), "kind": "recovery-input" if state == "recovery" else "active-input",
                     "consumer": "this exact fixture's test", "reason": reason, "until": "fixture assertion and native-consumer closure"}
                    for child in run.iterdir()]
        cleanup.plan_run(project, task, run, {"purpose": "native retention boundary", "delete": ["."], "outputs": [], "retain": retained, "trigger": "verified-result-reported"}, artifact_root=artifact_root)
        return cleanup.touch_run(project, task, run, state=state, reason=reason, artifact_root=artifact_root)

    def record_path(self, path):
        return self.base / cleanup.REGISTRY / "runs" / (cleanup._key(path) + ".json")

    def sweep(self, **kwargs):
        return cleanup.checkpoint(self.project, "mine", artifact_root=self.base, apply=True, **kwargs)

    def legacy_run(self):
        base = self.root / "legacy-store"
        registry = base / cleanup.LEGACY_REGISTRY
        for name in ("projects", "runs"):
            (registry / name).mkdir(parents=True)
        (registry / "projects" / (cleanup._key(self.project) + ".json")).write_text(json.dumps({"schema_version": 1, "project_root": str(self.project), "cache_roots": [str(self.base)]}))
        name = artifacts.RUN_NAME_RE.fullmatch(self.run_root().name)
        run = base / ("p-" + cleanup._key(self.project)[:16]) / name[0]
        run.mkdir(parents=True)
        (run / "payload").write_bytes(b"retired legacy support")
        record = json.loads(self.record_path(self.base / name[0]).read_text())
        record.update(path=str(run), identity=cleanup._identity(run.stat()), state="retained", location="external")
        record_path = registry / "runs" / (cleanup._key(run) + ".json")
        record_path.write_text(json.dumps(record))
        return base, run, record, record_path

    def test_legacy_cleanup_retains_guards_and_never_allows_new_output(self):
        base, run, record, record_path = self.legacy_run()
        # Model a legacy external store inside the required task-owned fixture.
        exists = Path.exists
        def fixture_exists(path):
            if path.name == ".git" and path.parent in self.owner.parents:
                return False
            return exists(path)
        with mock.patch.object(Path, "exists", fixture_exists):
            self.assertEqual(cleanup._bound_path(run, self.project, base), "legacy-external")
            with self.assertRaises(ValueError):
                artifacts.resolve_task_artifact_root(self.project, "mine", artifact_root=base, create=True)
            with self.assertRaises(ValueError):
                cleanup.touch_run(self.project, "mine", run, artifact_root=base, state="working")
            result = cleanup.checkpoint(self.project, "mine", artifact_root=base, apply=True)
            self.assertEqual(result["results"][0]["action"], "pending")
            with mock.patch.object(cleanup, "probe_activity", return_value={"safe": False, "reason": "live reader"}), self.assertRaises(ValueError):
                cleanup.release_retention(self.project, "mine", run, run_id=record["run_id"], expected_identity=record["identity"], reason="Audited retired support", artifact_root=base)
            with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
                cleanup.release_retention(self.project, "mine", run, run_id=record["run_id"], expected_identity=record["identity"], reason="Audited retired support", artifact_root=base)
                result = cleanup.checkpoint(self.project, "mine", artifact_root=base, apply=True)
            self.assertEqual(result["results"][0]["action"], "deleted", result)
            self.assertFalse(run.exists())
            self.assertFalse(record_path.exists())

    def test_legacy_owner_identity_and_automatic_checkpoint_remain_exact(self):
        base, run, record, record_path = self.legacy_run()
        foreign_project = self.root / "foreign-project"
        foreign_project.mkdir()
        foreign_run = base / "foreign-owner" / "temp-foreign"
        foreign_run.mkdir(parents=True)
        (foreign_run / "keep.bin").write_bytes(b"another project's work")
        foreign_record = {**record, "project_root": str(foreign_project), "path": str(foreign_run),
                          "identity": cleanup._identity(foreign_run.stat()), "state": "complete"}
        foreign_record_path = record_path.parent / (cleanup._key(foreign_run) + ".json")
        foreign_record_path.write_text(json.dumps(foreign_record), encoding="utf-8")
        exists = Path.exists
        def fixture_exists(path):
            return False if path.name == ".git" and path.parent in self.owner.parents else exists(path)
        with mock.patch.object(Path, "exists", fixture_exists), mock.patch.object(cleanup, "_legacy_base", return_value=base):
            result = self.sweep()
            self.assertTrue(any(item.get("path") == str(run) and item["action"] == "pending" for item in result["results"]))
            self.assertFalse(any(item.get("path") == str(foreign_run) for item in result["results"]))
            with self.assertRaises(ValueError):
                cleanup.release_retention(self.project, "mine", run, run_id=record["run_id"], expected_identity=[0, 0], reason="Audited retired support", artifact_root=base)
            (run / ".git").mkdir()
            with self.assertRaises(ValueError):
                cleanup.release_retention(self.project, "mine", run, run_id=record["run_id"], expected_identity=record["identity"], reason="Audited retired support", artifact_root=base)
        self.assertTrue(run.exists())
        self.assertTrue(record_path.exists())
        self.assertEqual((foreign_run / "keep.bin").read_bytes(), b"another project's work")
        self.assertTrue(foreign_record_path.exists())

    def test_remounted_device_requires_original_volume_and_inode(self):
        run = self.run_root()
        record = json.loads(self.record_path(run).read_text())
        record["identity"][0] += 1
        with mock.patch.object(cleanup, "_volume_identity", return_value="same-volume"):
            self.assertFalse(cleanup._record_identity_matches(run, record))
            record["filesystem_uuid"] = "same-volume"
            self.assertTrue(cleanup._record_identity_matches(run, record))
            record["identity"][1] += 1
            self.assertFalse(cleanup._record_identity_matches(run, record))
        record["identity"][1] -= 1
        with mock.patch.object(cleanup, "_volume_identity", return_value="different-volume"):
            self.assertFalse(cleanup._record_identity_matches(run, record))

    def finish_when_native_readers_close(self, run, finish):
        # Spotlight can briefly read a new fixture; keep every native guard active.
        deadline = time.monotonic() + 5
        for attempt in range(10):
            result = finish()
            if "safe" in result:
                waiting = result["safe"] is False and result.get("reason") == "active open files or working directory"
            else:
                entries = result.get("results", [])
                waiting = len(entries) == 1 and entries[0].get("path") == str(run) and entries[0].get("action") in {"keep", "pending"} and entries[0].get("reason") == "active open files or working directory"
            if not waiting or attempt == 9 or time.monotonic() >= deadline:
                return result
            self.assertTrue(run.exists(), result)
            time.sleep(0.1)

    def test_allocator_registers_task_project_run_without_payload_pollution(self):
        run = self.run_root()
        record = json.loads(self.record_path(run).read_text())
        self.assertEqual(record["task_id"], "mine")
        self.assertEqual(record["project_root"], str(self.project))
        self.assertEqual(record["run_id"], artifacts.task_artifact_run_id(run))
        self.assertEqual(record["state"], "working")
        self.assertEqual(list(run.iterdir()), [])

    def test_disposable_cli_cleans_relative_source_files_and_tool_caches_on_exit(self):
        source = self.project / "maintained.py"
        source.write_bytes(b"value = 42\n")
        profile = self.root / "configured-codex"
        profile.mkdir()
        transcript = profile / "chat.txt"
        transcript.write_bytes(b"session text")
        installed = self.root / ".agents" / "skills" / "pack"
        scripts = installed / "workflow-skill" / "scripts"
        scripts.mkdir(parents=True)
        for name in ("task_artifact_paths.py", "task_cache_cleanup.py"):
            shutil.copyfile(SCRIPTS / name, scripts / name)
        code_scripts = installed / "code-skill" / "scripts"
        code_scripts.mkdir(parents=True)
        for helper in ("hidden_process.py", "skill_host.py", "credential_guard.py"):
            shutil.copyfile(SCRIPTS.parents[1] / "code-skill" / "scripts" / helper, code_scripts / helper)
        environment = dict(os.environ, CODEX_HOME=str(profile), PIP_CACHE_DIR=str(profile), NPM_CONFIG_CACHE=str(profile), PYTHONDONTWRITEBYTECODE="")
        probe = """
import json, os, shutil, sys, tempfile
from pathlib import Path
root = Path.cwd()
shutil.copyfile(sys.argv[1], "verification.py")
import verification
assert verification.value == 42 and not Path("__pycache__").exists()
assert Path(os.environ["PWD"]) == root == Path(os.environ["CODEX_PROJECT_CACHE_ROOT"])
assert Path(tempfile.gettempdir()) == root / "tmp"
for name in ("XDG_CACHE_HOME", "PIP_CACHE_DIR", "npm_config_cache"):
    cache = Path(os.environ[name])
    assert cache.is_relative_to(root)
    cache.mkdir(parents=True, exist_ok=True)
    (cache / "data").write_bytes(b"temporary cache")
print(json.dumps(str(root)))
sys.exit(int(sys.argv[2]))
"""
        command = [sys.executable, str(scripts / "task_artifact_paths.py"), "--project-root", str(self.project), "--task-id", "disposable-cli", "--exec"]
        for status in (0, 7):
            with self.subTest(status=status):
                child = subprocess.run([*command, sys.executable, "-c", probe, str(source), str(status)], cwd=self.project, env=environment, capture_output=True, text=True, timeout=60, **hidden_process_options())
                self.assertEqual(child.returncode, status, child.stderr)
                run = Path(json.loads(child.stdout))
                self.assertEqual(run.parent, self.base)
                self.assertRegex(run.name, artifacts.RUN_NAME_RE)
                self.assertFalse(run.exists())
                self.assertFalse(self.record_path(run).exists())
        self.assertEqual(set(self.project.iterdir()), {source, self.base})
        self.assertEqual(source.read_bytes(), b"value = 42\n")
        self.assertEqual(list(profile.iterdir()), [transcript])
        self.assertEqual(transcript.read_bytes(), b"session text")
        self.assertEqual(list(installed.rglob("__pycache__")), [])

    def test_codex_storage_rejects_allocation_before_first_write(self):
        profile = self.root / "profile"
        claude = self.root / "claude-profile"
        owners = (profile / "worktrees" / "checkout", self.root / ".codex" / "sessions", self.root / ".agents" / "skills",
                  claude / "plugins" / "checkout", self.root / ".claude" / "worktrees" / "checkout", self.root / ".gemini" / "config")
        for owner in owners:
            owner.mkdir(parents=True)
            with self.subTest(owner=owner), mock.patch.dict(os.environ, {"CODEX_HOME": str(profile), "CLAUDE_CONFIG_DIR": str(claude)}):
                with self.assertRaisesRegex(ValueError, "outside Codex"):
                    artifacts.resolve_task_artifact_root(owner, "test", create=True)
                with self.assertRaisesRegex(ValueError, "outside Codex"):
                    cleanup.register_project(owner)
                self.assertEqual(list(owner.iterdir()), [])
        run = self.run_root()
        plan = {"purpose": "final file", "delete": ["."], "outputs": [{"path": str(profile / "copy.py")}], "retain": [], "trigger": "verified-result-reported"}
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(profile)}), self.assertRaisesRegex(ValueError, "outside task Cache and Codex"):
            cleanup.plan_run(self.project, "mine", run, plan)

    def test_native_command_timeout_is_bounded_and_reports_owned_child(self):
        started = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            cleanup._run_command([sys.executable, "-B", "-c", "import time; time.sleep(30)"], timeout=0.1)
        self.assertLess(time.monotonic() - started, 3)
        self.assertTrue(caught.exception.native_exit_confirmed)
        self.assertIsInstance(caught.exception.native_pid, int)

    def test_allocator_automatically_cleans_finished_predecessor(self):
        previous = self.run_root()
        (previous / "disposable.bin").write_bytes(b"old")
        cleanup.touch_run(self.project, "mine", previous, artifact_root=self.base, state="complete")
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            following = self.run_root()
        self.assertFalse(previous.exists())
        self.assertTrue(following.is_dir())
        self.assertTrue(self.record_path(following).is_file())

    def test_allocator_proceeds_when_old_run_probe_is_pending(self):
        previous = self.run_root()
        cleanup.touch_run(self.project, "mine", previous, artifact_root=self.base, state="complete")
        with mock.patch.object(cleanup, "probe_activity", side_effect=subprocess.TimeoutExpired("probe", 30)):
            following = self.run_root()
        self.assertTrue(previous.exists())
        self.assertTrue(following.is_dir())

    def test_allocator_bounds_repeated_pending_review_diagnostics(self):
        report = {"bytes_deleted": 0, "results": [{"action": "pending", "reason": "review required", "path": f"run-{index}"} for index in range(20)]}
        stderr = io.StringIO()
        with mock.patch.object(cleanup, "checkpoint", return_value=report), contextlib.redirect_stderr(stderr):
            run = self.run_root()
        event = json.loads(stderr.getvalue())
        self.assertEqual(event["result_counts"], {"deleted": 0, "pending": 20})
        self.assertEqual(len(event["results"]), 5)
        self.assertEqual(event["results_omitted"], 15)
        self.assertTrue(run.exists())

    def test_concurrent_allocators_keep_distinct_registered_runs(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            runs = list(pool.map(self.run_root, ["mine"] * 8))
        self.assertEqual(len(set(runs)), 8)
        self.assertTrue(all(path.is_dir() and self.record_path(path).is_file() for path in runs))

    @unittest.skipUnless(sys.platform == "darwin" or sys.platform.startswith("linux"), "native POSIX activity check")
    def test_real_native_finish_deletes_payload_and_registry(self):
        if not shutil.which("lsof") or not shutil.which("ps"):
            self.skipTest("native probes unavailable")
        run = self.run_root()
        (run / "nested").mkdir()
        (run / "nested" / "result.bin").write_bytes(b"disposable" * 100)
        result = self.finish_when_native_readers_close(run, lambda: self.sweep(phase="finish", current_run=run))
        self.assertEqual(result["results"][0]["action"], "deleted", result)
        self.assertEqual(result["bytes_deleted"], 1000)
        self.assertFalse(run.exists())
        self.assertFalse(self.record_path(run).exists())

    def test_planned_delivery_closes_each_same_chat_unit_with_native_readback(self):
        if not shutil.which("lsof") or not shutil.which("ps"):
            self.skipTest("native probes unavailable")
        first, second = self.run_root(), self.run_root()
        self.assertEqual(cleanup._read(self.record_path(first))["cleanup_plan"]["delete"], ["."])
        (first / "intermediate.bin").write_bytes(b"consumed scratch")
        output = self.project / "results" / "accepted.bin"
        output.parent.mkdir()
        output.write_bytes(b"requested final bytes")
        plan = {"purpose": "deliver accepted result", "delete": ["."], "retain": [], "trigger": "verified-result-reported",
                "outputs": [{"path": str(output), "sha256": hashlib.sha256(output.read_bytes()).hexdigest()}]}
        cleanup.plan_run(self.project, "mine", first, plan)
        result = self.finish_when_native_readers_close(first, lambda: self.sweep(phase="delivery", current_run=first))
        self.assertTrue(result["requested_complete"], result)
        self.assertFalse(first.exists())
        self.assertFalse(self.record_path(first).exists())
        self.assertTrue(second.is_dir(), "later unit in the same chat has its own owner")
        self.assertEqual(output.read_bytes(), b"requested final bytes")
        self.assertTrue(self.sweep(phase="delivery", current_run=first)["requested_complete"])

    def test_plan_blocks_missing_handoff_and_undeclared_retention(self):
        run = self.run_root()
        output = self.project / "final.bin"
        output.write_bytes(b"changed final bytes")
        plan = {"purpose": "verified handoff", "delete": ["."], "retain": [], "trigger": "verified-result-reported",
                "outputs": [{"path": str(output), "sha256": "0" * 64}]}
        cleanup.plan_run(self.project, "mine", run, plan)
        with self.assertRaisesRegex(ValueError, "handoff hash"):
            self.sweep(phase="delivery", current_run=run)
        self.assertEqual(cleanup._read(self.record_path(run))["state"], "working")
        with self.assertRaisesRegex(ValueError, "exact necessary files"):
            cleanup.touch_run(self.project, "mine", run, state="retained", reason="May save steps on a future review")
        (run / "needed.bin").write_bytes(b"actual retry input")
        (run / "old.log").write_text("disposable log")
        plan.update(outputs=[], retain=[{"path": "needed.bin", "kind": "recovery-input", "consumer": "pending exact upload", "reason": "only retry input", "until": "upload acknowledgement"}])
        cleanup.plan_run(self.project, "mine", run, plan)
        with self.assertRaisesRegex(ValueError, "remove unneeded scratch.*old.log"):
            cleanup.touch_run(self.project, "mine", run, state="recovery", reason="pending exact upload")
        (run / "old.log").unlink()
        record = cleanup.touch_run(self.project, "mine", run, state="recovery", reason="pending exact upload")
        self.assertEqual(record["state"], "recovery")

    def test_plan_rejects_cache_outputs_whole_run_holds_and_wrong_owner(self):
        run = self.run_root()
        plan = {"purpose": "one independent unit", "delete": ["."], "retain": [], "outputs": [], "trigger": "verified-result-reported"}
        for destination in (run / "final.txt", self.base / "remote-insurance" / "final.txt"):
            with self.assertRaisesRegex(ValueError, "outside task Cache"):
                cleanup.plan_run(self.project, "mine", run, dict(plan, outputs=[{"path": str(destination), "sha256": None}]))
        for relative in (".", "../source.py", str(self.project / "source.py")):
            with self.assertRaisesRegex(ValueError, "exact relative"):
                cleanup.plan_run(self.project, "mine", run, dict(plan, retain=[{"path": relative}]))
        for field in ("outputs", "retain"):
            with self.assertRaises(ValueError):
                cleanup.plan_run(self.project, "mine", run, dict(plan, **{field: [None]}))
        with self.assertRaisesRegex(ValueError, "exact task/project/run"):
            cleanup.plan_run(self.project, "other", run, plan)

    def test_transition_cleans_exact_obsolete_run_preserves_current_and_unfinished(self):
        previous, current, working = self.run_root(), self.run_root(), self.run_root()
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            result = self.sweep(phase="transition", current_run=current, obsolete_runs=[previous])
        self.assertFalse(previous.exists(), result)
        self.assertTrue(current.exists())
        self.assertTrue(working.exists())
        with self.assertRaises(ValueError):
            self.sweep(current_run=current, obsolete_runs=[current])

    def test_foreign_stale_run_deletes_but_recent_file_and_heartbeat_protect(self):
        old = self.run_root("foreign-old")
        recent = self.run_root("foreign-recent")
        touched = self.run_root("foreign-heartbeat")
        (old / "payload").write_bytes(b"old")
        later = time.time() + cleanup.STALE_SECONDS + 100
        (recent / "deep").mkdir()
        (recent / "deep" / "new").write_bytes(b"new")
        os.utime(recent / "deep" / "new", (later, later))
        with mock.patch.object(cleanup.time, "time", return_value=later):
            cleanup.touch_run(self.project, "foreign-heartbeat", touched, artifact_root=self.base)
            with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}), mock.patch.object(cleanup, "_process_identity", return_value=None):
                result = self.sweep()
        self.assertFalse(old.exists(), result)
        self.assertTrue(recent.exists())
        self.assertTrue(touched.exists())

    def test_foreign_old_working_run_protects_original_live_pid_identity(self):
        run = self.run_root("foreign-producer")
        with mock.patch.object(cleanup.time, "time", return_value=time.time() + cleanup.STALE_SECONDS + 100), mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            result = self.sweep()
        self.assertTrue(run.exists())
        self.assertIn("producer", result["results"][0]["reason"])

    def test_next_day_review_waits_for_verified_output_handoff(self):
        run = self.run_root("interrupted")
        payload = run / "only-copy.bin"
        payload.write_bytes(b"requested output")
        destination = self.project / "delivered.bin"
        plan = {"purpose": "deliver the requested file", "delete": ["."], "outputs": [{"path": str(destination), "sha256": artifacts._file_sha256(payload)}], "retain": [], "trigger": "verified-result-reported"}
        cleanup.plan_run(self.project, "interrupted", run, plan)
        record = json.loads(self.record_path(run).read_text())
        due = max(record["heartbeat"], cleanup._snapshot(run)["latest"]) + 24 * 3600
        with mock.patch.object(cleanup, "_process_identity", return_value=None), mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            with mock.patch.object(cleanup.time, "time", return_value=due - 1):
                self.assertEqual(self.sweep()["results"][0]["action"], "keep")
            with mock.patch.object(cleanup.time, "time", return_value=due):
                self.assertEqual(self.sweep()["results"][0]["action"], "pending")
                destination.write_bytes(b"incomplete")
                self.assertEqual(self.sweep()["results"][0]["action"], "pending")
                self.assertTrue(self.record_path(run).is_file())
                destination.write_bytes(payload.read_bytes())
                self.assertEqual(self.sweep()["results"][0]["action"], "deleted")
        self.assertEqual(destination.read_bytes(), b"requested output")
        self.assertFalse(run.exists())
        self.assertFalse(self.record_path(run).exists())

    def test_old_unverified_producer_identity_never_adopts_a_live_pid(self):
        run = self.run_root("foreign-legacy-producer")
        record_path = self.record_path(run)
        record = json.loads(record_path.read_text())
        record["creator_identity"] = "unverified"
        record_path.write_text(json.dumps(record))
        with mock.patch.object(cleanup.time, "time", return_value=time.time() + cleanup.STALE_SECONDS + 100), mock.patch.object(cleanup, "_process_identity", return_value="live process identity"), mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            result = self.sweep()
        self.assertTrue(run.exists(), result)
        self.assertEqual(result["results"][0]["action"], "pending")
        self.assertIn("identity was not recorded", result["results"][0]["reason"])

    def test_recent_retention_recovery_and_native_ledger_are_protected(self):
        retained, recovery, ledger = self.run_root("retain"), self.run_root("recover"), self.run_root("ledger")
        self.retain_run(self.project, "retain", retained, artifact_root=self.base, state="retained", reason="User is reviewing this exact exported fixture")
        self.retain_run(self.project, "recover", recovery, artifact_root=self.base, state="recovery", reason="Retry still needs this exact failed-job input")
        (ledger / ".codex-task-resource-ledger.json").write_text("{}")
        with mock.patch.object(cleanup.time, "time", return_value=time.time() + cleanup.STALE_SECONDS / 2), mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            result = self.sweep()
        self.assertTrue(all(path.exists() for path in (retained, recovery, ledger)), result)
        self.assertTrue(all(item["action"] == "keep" for item in result["results"]), result)
        for protected in (retained, recovery):
            owner = json.loads(self.record_path(protected).read_text())["task_id"]
            with self.assertRaisesRegex(ValueError, "finish cannot erase"):
                cleanup.checkpoint(self.project, owner, artifact_root=self.base, phase="finish", current_run=protected, apply=True)

    def test_retention_requires_reason_and_expires_with_inactivity(self):
        run = self.run_root()
        for state in ("retained", "recovery"):
            for reason in (None, " ", "fresh task-owned disposable support allocation"):
                with self.assertRaisesRegex(ValueError, "concrete current"):
                    cleanup.touch_run(self.project, "mine", run, artifact_root=self.base, state=state, reason=reason)
        record = self.retain_run(self.project, "mine", run, artifact_root=self.base, state="retained", reason="User reviews this native fixture until its acceptance decision")
        self.assertEqual(record["retention_review_at"], record["heartbeat"] + cleanup.STALE_SECONDS)
        current = self.sweep()
        self.assertEqual(current["results"][0]["action"], "keep")
        with mock.patch.object(cleanup.time, "time", return_value=record["retention_review_at"] + 1), mock.patch.object(cleanup, "_process_identity", return_value="unverified"):
            due = self.sweep()
        self.assertEqual(due["results"][0]["action"], "pending")
        self.assertIn("process identity", due["results"][0]["reason"])
        self.assertTrue(run.exists())
        record.pop("retention_reason")
        record.pop("retention_review_at")
        cleanup._write(self.record_path(run), record)
        legacy = self.sweep()
        self.assertEqual(legacy["results"][0]["action"], "pending")
        self.assertTrue(run.exists())

    def test_next_day_expiry_reclaims_stopped_retained_recovery_and_own_runs(self):
        runs = [self.run_root(task) for task in ("review", "retry", "mine")]
        for task, run, state in zip(("review", "retry", "mine"), runs, ("retained", "recovery", "working")):
            (run / "payload").write_bytes(b"unused task support")
            record = self.retain_run(self.project, task, run, state=state, reason="Temporary review/retry of this task")
            if state in {"retained", "recovery"}:
                legacy_hours = 48 if state == "retained" else 72
                record["retention_review_at"] = record["heartbeat"] + legacy_hours * 3600
                cleanup._write(self.record_path(run), record)
        held = self.run_root("held-review")
        review = held / "proof.png"
        review.write_bytes(b"user-held review output")
        cleanup.plan_run(self.project, "held-review", held, {"purpose": "Hold the review output at the user's request", "delete": ["."], "outputs": [], "retain": [{"path": review.name, "kind": "user-hold", "consumer": "User reviewing the output", "reason": "User requested this exact file", "until": "User releases the hold"}], "trigger": "verified-result-reported"})
        now = time.time()
        with mock.patch.object(cleanup.time, "time", return_value=now + 24 * 3600 - 60), mock.patch.object(cleanup, "_process_identity", return_value=None), mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            self.sweep()
        self.assertTrue(all(run.exists() for run in runs))
        with mock.patch.object(cleanup.time, "time", return_value=now + 24 * 3600 + 100), mock.patch.object(cleanup, "_process_identity", return_value=None), mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            result = self.sweep()
        self.assertIn("explicit user hold awaits owner release", [entry.get("reason") for entry in result["results"]])
        self.assertTrue(all(not run.exists() and not self.record_path(run).exists() for run in runs), result)
        held_record = cleanup.touch_run(self.project, "held-review", held, state="retained", reason="User requested this exact file")
        with mock.patch.object(cleanup.time, "time", return_value=time.time() + cleanup.STALE_SECONDS + 100), mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            result = self.sweep()
            self.assertEqual(result["results"][0]["action"], "keep", result)
            self.assertEqual(review.read_bytes(), b"user-held review output")
            cleanup.release_retention(self.project, "held-review", held, run_id=held_record["run_id"], expected_identity=held_record["identity"], reason="Fixture user released the review hold")
            result = self.sweep()
        self.assertFalse(held.exists(), result)
        self.assertFalse(self.record_path(held).exists())

    def test_stale_retention_preserves_recent_descendants_and_live_consumers(self):
        live, changed = self.run_root("live-review"), self.run_root("changed-review")
        for task, run in (("live-review", live), ("changed-review", changed)):
            self.retain_run(self.project, task, run, state="retained", reason="Local debug review")
        later = time.time() + cleanup.STALE_SECONDS + 100
        (changed / "new").write_bytes(b"still used")
        os.utime(changed / "new", (later, later))
        with mock.patch.object(cleanup.time, "time", return_value=later), mock.patch.object(cleanup, "_process_identity", return_value=None), mock.patch.object(cleanup, "probe_activity", return_value={"safe": False, "reason": "active open files"}):
            result = self.sweep()
        self.assertTrue(live.exists() and changed.exists(), result)

    @unittest.skipUnless(sys.platform == "darwin" or sys.platform.startswith("linux"), "native POSIX activity check")
    def test_real_idle_recovery_expires_with_native_probes_and_current_run_protected(self):
        run, current = self.run_root("stopped-retry"), self.run_root("mine")
        (run / "retry-input.bin").write_bytes(b"consumed interrupted task")
        record = self.retain_run(self.project, "stopped-retry", run, state="recovery", reason="Temporary failed upload retry input")
        producer = subprocess.Popen([sys.executable, "-B", "-c", "pass"], **hidden_process_options())
        self.assertEqual(producer.wait(timeout=10), 0)
        # A real exited child models the interrupted producer; time is advanced
        # while filesystem, process, lsof and unlink operations stay native.
        record["creator_pid"] = producer.pid
        record["creator_identity"] = "exited producer"
        cleanup._write(self.record_path(run), record)
        with mock.patch.object(cleanup.time, "time", return_value=time.time() + cleanup.STALE_SECONDS + 100):
            result = self.finish_when_native_readers_close(run, lambda: self.sweep(current_run=current))
        self.assertFalse(run.exists(), result)
        self.assertFalse(self.record_path(run).exists())
        self.assertTrue(current.exists())

    def test_sweep_cli_prioritizes_completed_runs_and_reports_unregistered_projects(self):
        working = self.run_root("daily-cache-cleanup")
        complete = self.run_root("delivered-build")
        payload = b"completed build support"
        (complete / "build.bin").write_bytes(payload)
        cleanup.touch_run(self.project, "delivered-build", complete, state="complete")
        other_project = self.root / "other-project"
        legacy = other_project / "Cache" / "temp"
        legacy.mkdir(parents=True)
        missing = self.root / "unavailable-project"
        command = [sys.executable, "-B", str(SCRIPTS / "task_cache_cleanup.py"), "sweep", "--task-id", "daily-cache-cleanup"]
        for project in (self.project, missing, self.project, other_project):
            command.extend(["--project-root", str(project)])

        result = subprocess.run(command + ["--apply"], capture_output=True, text=True, timeout=60, **hidden_process_options())
        self.assertEqual(result.returncode, 2, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["pending_count"], 1, report)
        self.assertEqual(report["directories_deleted"], 1, report)
        self.assertEqual(report["bytes_deleted"], len(payload), report)
        self.assertEqual([entry["project_root"] for entry in report["projects"]], [str(self.project), str(other_project)])
        self.assertEqual(report["projects"][0]["results"][0]["path"], str(complete))
        self.assertEqual([entry["path"] for entry in report["projects"][1]["unclassified"]], [str(legacy)])
        self.assertFalse(complete.exists())
        self.assertFalse(self.record_path(complete).exists())
        self.assertTrue(working.is_dir())
        self.assertTrue(legacy.is_dir())

        registered = subprocess.run(
            [sys.executable, "-B", str(SCRIPTS / "task_cache_cleanup.py"), "register",
             "--project-root", str(other_project), "--task-id", "daily-cache-cleanup", "--run-root", str(legacy),
             "--state", "complete", "--reason", "Verified empty test staging", "--skip-cache-index"],
            capture_output=True, text=True, timeout=20, **hidden_process_options(),
        )
        self.assertEqual(registered.returncode, 0, registered.stderr)
        self.assertEqual(json.loads(registered.stdout)["cache_index"]["reason"], "multi-project cleanup")
        receipt = cleanup.sweep([other_project], "daily-cache-cleanup", apply=True)
        self.assertEqual(receipt["directories_deleted"], 1, receipt)
        self.assertFalse(legacy.exists())

    def test_recent_countdown_waits_once_and_calendar_entrypoints_are_inert(self):
        countdown = ["cleanup", "recent-countdown", "--task-id", "current-chat", "--delay-seconds", "0.1"]
        environment = {name: str(self.root) for name in ("LOCALAPPDATA", "XDG_STATE_HOME")}
        with mock.patch.object(Path, "home", return_value=self.root), mock.patch.dict(os.environ, environment):
            before = set(self.root.rglob("*"))
            with mock.patch.object(sys, "argv", countdown), mock.patch.object(cleanup.time, "sleep") as wait, \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cleanup.main(), 0)
            wait.assert_called_once_with(0.1)
            self.assertEqual(json.loads(output.getvalue()), {"status": "ready", "task_id": "current-chat", "delay_seconds": 0.1})
            stale_sweep = ["cleanup", "sweep", "--once-per-day", "--project-root", str(self.project), "--task-id", "current-chat", "--apply"]
            for command in (stale_sweep, ["cleanup", "daily-status"]):
                with mock.patch.object(sys, "argv", command), contextlib.redirect_stderr(io.StringIO()) as error:
                    self.assertEqual(cleanup.main(), 2)
                self.assertIn("calendar sweep retired", error.getvalue())
            self.assertEqual(set(self.root.rglob("*")), before)

    @unittest.skipUnless(sys.platform == "darwin" or sys.platform.startswith("linux"), "native POSIX activity check")
    def test_recent_run_inspection_is_read_only_and_uses_exact_ownership(self):
        if not shutil.which("lsof") or not shutil.which("ps"):
            self.skipTest("native probes unavailable")
        candidate = self.run_root("recent-completed")
        other = self.run_root("active-other-task")
        (candidate / "output.bin").write_bytes(b"consumed")
        cleanup.touch_run(self.project, "recent-completed", candidate, state="complete")
        record = self.record_path(candidate).read_bytes()
        with mock.patch.object(cleanup, "_lock", side_effect=AssertionError("inspection cannot write a lock")):
            result = self.finish_when_native_readers_close(candidate, lambda: {"results": [cleanup.inspect_run(self.project, "recent-completed", candidate)]})["results"][0]
            self.assertEqual((result["action"], result["state"], result["applied"], result["bytes"]), ("eligible", "complete", False, 8))
            with self.assertRaisesRegex(ValueError, "exact project/task/run"):
                cleanup.inspect_run(self.project, "recent-completed", other)
            with self.assertRaisesRegex(ValueError, "inside its project's Cache"):
                cleanup.inspect_run(self.project, "recent-completed", self.project / "Assets")
            missing = cleanup.inspect_run(self.project, "recent-completed", self.base / "temp-closed")
            self.assertEqual(missing["action"], "absent")
            self.assertIsNone(missing["state"])
        self.assertEqual(self.record_path(candidate).read_bytes(), record)
        self.assertEqual((candidate / "output.bin").read_bytes(), b"consumed")
        self.assertTrue(other.exists())

    @unittest.skipUnless(sys.platform == "darwin" or sys.platform.startswith("linux"), "native POSIX activity check")
    def test_case_alias_scan_and_cleanup_use_existing_native_owner(self):
        alias = self.project.with_name(self.project.name.upper())
        if not alias.is_dir() or not alias.samefile(self.project):
            self.skipTest("fixture filesystem is case sensitive")
        run = self.run_root()
        payload = run / "consumed.bin"
        payload.write_bytes(b"completed test output")
        self.assertEqual(cleanup.scan(alias)["unclassified"], [])

        # Both known spellings can have their own historical project documents.
        cleanup.register_project(alias)
        alias_run = alias / "Cache" / run.name
        self.assertEqual(cleanup.scan(alias)["unclassified"], [])
        result = self.finish_when_native_readers_close(run, lambda: cleanup.checkpoint(alias, "mine", phase="delivery", current_run=alias_run, apply=True))
        self.assertTrue(result["requested_complete"], result)
        self.assertFalse(alias_run.exists())
        self.assertFalse(self.record_path(run).exists())

        finished = self.run_root("old-test")
        (finished / "consumed.bin").write_bytes(b"completed predecessor")
        cleanup.touch_run(self.project, "old-test", finished, state="complete")
        result = self.finish_when_native_readers_close(finished, lambda: cleanup.checkpoint(alias, "new-task", apply=True))
        self.assertEqual([entry["action"] for entry in result["results"]], ["deleted"], result)
        self.assertFalse(finished.exists() or self.record_path(finished).exists())

        parent = self.run_root()
        child = alias / "Cache" / parent.name / "nested"
        child.mkdir()
        cleanup.register_run(alias, "nested-owner", child, legacy_reason="Separate registered fixture owner")
        guarded = self.sweep(phase="delivery", current_run=parent, requested_only=True)
        self.assertFalse(guarded["requested_complete"], guarded)
        self.assertTrue(any("registered descendant" in entry.get("reason", "") for entry in guarded["results"]), guarded)
        self.assertTrue(child.exists())

    def test_local_registry_uses_temp_name_and_preserves_legacy_live_owner(self):
        first = self.run_root()
        registry = self.base / cleanup.REGISTRY
        self.assertTrue(registry.is_dir())
        old = self.base / cleanup.PREVIOUS_REGISTRY
        registry.rename(old)
        second = self.run_root("another")
        self.assertFalse(registry.exists())
        self.assertTrue((old / "runs" / (cleanup._key(first) + ".json")).is_file())
        self.assertTrue((old / "runs" / (cleanup._key(second) + ".json")).is_file())
        self.assertNotIn(str(old), {x["path"] for x in cleanup.scan(self.project)["unclassified"]})
        with self.assertRaisesRegex(ValueError, "not disposable"):
            cleanup.register_run(self.project, "control", old, legacy_reason="must not adopt control state", state="complete")

    def test_invalid_heartbeat_never_supplies_inactivity_evidence(self):
        run = self.run_root()
        original = cleanup._read(self.record_path(run))
        for value in (float("nan"), float("inf"), True, "old"):
            cleanup._write(self.record_path(run), {**original, "heartbeat": value})
            result = self.sweep()
            self.assertTrue(run.exists(), result)
            self.assertEqual(result["results"][0]["action"], "pending")
            self.assertIn("inactivity", result["results"][0]["reason"])

    def test_registration_and_retention_surface_current_index_failure(self):
        with mock.patch.object(cleanup, "_refresh_cache_index", return_value={"status": "pending", "reason": "owner conflict"}):
            run = self.run_root()
            record = self.retain_run(self.project, "mine", run, state="retained", reason="Current local debug")
        self.assertEqual(record["cache_index"]["status"], "pending")
        self.assertNotIn("cache_index", cleanup._read(self.record_path(run)))

    def test_unknown_legacy_is_never_deleted_then_exact_audited_adoption_cleans(self):
        legacy = self.project / "Cache" / "old-generated"
        legacy.mkdir(parents=True)
        (legacy / "intermediate.bin").write_bytes(b"trash")
        cleanup.register_project(self.project, self.base)
        self.assertEqual(cleanup.scan(self.project, self.base)["unclassified"][0]["action"], "needs-review")
        self.assertEqual(self.sweep()["results"], [])
        with self.assertRaises(ValueError):
            cleanup.register_run(self.project, "mine", legacy, artifact_root=self.base)
        cleanup.register_run(self.project, "mine", legacy, artifact_root=self.base, legacy_reason="Exact source hash verified; completed test intermediate has no consumers", state="complete")
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            self.sweep()
        self.assertFalse(legacy.exists())

    @unittest.skipUnless(sys.platform == "darwin" or sys.platform.startswith("linux"), "native POSIX activity check")
    def test_explicit_owner_release_rejects_open_consumer_then_finishes(self):
        if not shutil.which("lsof") or not shutil.which("ps"):
            self.skipTest("native probes unavailable")
        run = self.run_root()
        payload = run / "input.bin"
        payload.write_bytes(b"retired recovery")
        record = self.retain_run(self.project, "mine", run, artifact_root=self.base, state="recovery", reason="Recovery input needed for an identified retry")
        arguments = dict(artifact_root=self.base, run_id=record["run_id"],
                         expected_identity=record["identity"], reason="Actual owner retired this recovery input")
        child = subprocess.Popen([sys.executable, "-c",
                                  "import sys; f=open(sys.argv[1], 'rb'); print('ready', flush=True); sys.stdin.read(1)",
                                  str(payload)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                 **hidden_process_options())
        try:
            self.assertEqual(child.stdout.readline().strip(), "ready")
            with self.assertRaisesRegex(ValueError, "consumer check"):
                cleanup.release_retention(self.project, "mine", run, **arguments)
            self.assertEqual(cleanup._read(self.record_path(run))["state"], "recovery")
        finally:
            child.communicate("x", timeout=10)
        released = cleanup.release_retention(self.project, "mine", run, **arguments)
        self.assertEqual(released["state"], "complete")
        self.assertEqual(released["retention_release"]["previous_state"], "recovery")
        self.assertTrue(run.is_dir(), "release marks completion; checkpoint owns deletion")
        result = self.sweep()
        self.assertFalse(run.exists(), result)
        self.assertFalse(self.record_path(run).exists())

    def test_explicit_owner_release_rejects_wrong_identity_owner_and_blocked(self):
        run = self.run_root()
        record = self.retain_run(self.project, "mine", run, artifact_root=self.base, state="retained", reason="Explicit user fixture review remains open")
        arguments = dict(artifact_root=self.base, run_id=record["run_id"],
                         expected_identity=record["identity"], reason="Actual owner release")
        for changes in ({"expected_identity": [0, 0]}, {"run_id": "wrong"}, {"reason": " "}):
            with self.assertRaises(ValueError):
                cleanup.release_retention(self.project, "mine", run, **(arguments | changes))
        with self.assertRaises(ValueError):
            cleanup.release_retention(self.project, "other", run, **arguments)
        other_project = self.root / "other-project"
        other_project.mkdir()
        with self.assertRaises(ValueError):
            cleanup.release_retention(other_project, "mine", run, **arguments)
        with self.assertRaisesRegex(ValueError, "finish cannot erase"):
            cleanup.touch_run(self.project, "mine", run, artifact_root=self.base, state="complete")
        self.assertEqual(cleanup._read(self.record_path(run))["state"], "retained")
        record["state"] = "blocked"
        cleanup._write(self.record_path(run), record)
        with self.assertRaisesRegex(ValueError, "only retained/recovery"):
            cleanup.release_retention(self.project, "mine", run, **arguments)
        self.assertEqual(cleanup._read(self.record_path(run))["state"], "blocked")

    def test_path_replacement_and_wrong_task_cannot_be_adopted_or_deleted(self):
        run = self.run_root()
        with self.assertRaises(ValueError):
            cleanup.touch_run(self.project, "another", run, artifact_root=self.base, state="complete")
        original = run.with_name("saved-original")
        run.rename(original)
        run.mkdir()
        (run / "keep").write_bytes(b"new identity")
        with self.assertRaises(ValueError):
            self.sweep(phase="finish", current_run=run)
        self.assertEqual((run / "keep").read_bytes(), b"new identity")

    def test_recursive_mutation_during_probe_invalidates_fresh_plan(self):
        run = self.run_root()
        (run / "nested").mkdir()
        payload = run / "nested" / "payload"
        payload.write_bytes(b"first")
        count = 0
        def mutate_probe(path, **kwargs):
            nonlocal count
            count += 1
            if count == 2:
                payload.write_bytes(b"second")
            return {"safe": True}
        with mock.patch.object(cleanup, "probe_activity", side_effect=mutate_probe):
            result = self.sweep(phase="finish", current_run=run)
        self.assertEqual(result["results"][0]["action"], "pending")
        self.assertEqual(payload.read_bytes(), b"second")

    def test_metadata_only_changes_during_native_probes_keep_exact_cleanup_valid(self):
        if not shutil.which("lsof") or not shutil.which("ps"):
            self.skipTest("native probes unavailable")
        run = self.run_root()
        payload = run / "payload"
        payload.write_bytes(b"unchanged")
        native_probe = cleanup.probe_activity
        def update_metadata(path, **kwargs):
            result = native_probe(path, **kwargs)
            os.chmod(payload, payload.stat().st_mode)
            return result
        with mock.patch.object(cleanup, "probe_activity", side_effect=update_metadata):
            result = self.finish_when_native_readers_close(run, lambda: self.sweep(phase="finish", current_run=run))
        self.assertEqual(result["results"][0]["action"], "deleted", result)
        self.assertFalse(run.exists())

    def test_interrupted_deletion_resumes_only_its_original_proof(self):
        run = self.run_root()
        (run / "payload").write_bytes(b"first")
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}), mock.patch.object(cleanup, "_remove_snapshot", side_effect=OSError("permission denied")):
            result = self.sweep(phase="finish", current_run=run)
        self.assertEqual(result["results"][0]["action"], "pending")
        self.assertEqual(json.loads(self.record_path(run).read_text())["state"], "blocked")
        with self.assertRaises(ValueError):
            cleanup.touch_run(self.project, "mine", run, artifact_root=self.base)
        self.assertTrue(cleanup._plan_path(self.record_path(run)).is_file())
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            resumed = self.sweep(phase="finish", current_run=run)
        self.assertTrue(resumed["requested_complete"], resumed)
        self.assertTrue(resumed["results"][0]["resumed"])
        self.assertFalse(run.exists())
        self.assertFalse(cleanup._plan_path(self.record_path(run)).exists())
        self.assertTrue(self.sweep(phase="finish", current_run=run)["requested_complete"])

    def test_original_plan_rejects_new_changed_and_corrupt_recovery_inputs(self):
        for mutation in ("new", "changed", "proof", "retention"):
            run = self.run_root()
            payload = run / "payload"
            payload.write_bytes(b"first")
            with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}), mock.patch.object(cleanup, "_remove_snapshot", side_effect=OSError("injected interrupted unlink")):
                self.sweep(phase="finish", current_run=run)
            if mutation == "new":
                (run / "new-input").write_bytes(b"future consumer")
            elif mutation == "changed":
                details = payload.stat()
                payload.write_bytes(b"later")
                os.utime(payload, ns=(details.st_atime_ns, details.st_mtime_ns))
            elif mutation == "proof":
                cleanup._plan_path(self.record_path(run)).write_bytes(b"changed proof")
            else:
                (run / ".retain").write_text("Concrete future review consumer")
            with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
                result = self.sweep(phase="finish", current_run=run, requested_only=True)
            self.assertFalse(result["requested_complete"], result)
            self.assertTrue(run.is_dir())
            self.assertEqual(payload.read_bytes(), b"later" if mutation == "changed" else b"first")

    @unittest.skipUnless(sys.platform == "darwin" or sys.platform.startswith("linux"), "native POSIX process/consumer checks")
    def test_process_death_releases_lock_and_resumes_real_partial_deletion(self):
        if not shutil.which("lsof") or not shutil.which("ps"):
            self.skipTest("native probes unavailable")
        run = self.run_root()
        (run / "first").write_bytes(b"first payload")
        (run / "second").write_bytes(b"second payload")
        program = "\n".join([
            "import json,os,sys,time; from pathlib import Path",
            "sys.path.insert(0,sys.argv[1]); import task_cache_cleanup as c",
            "def interrupt(path,snapshot,**kwargs):",
            "    (path/'first').unlink()",
            "    os._exit(41)",
            "c._remove_snapshot=interrupt",
            "deadline=time.monotonic()+8",
            "for attempt in range(15):",
            "    result=c.checkpoint(Path(sys.argv[2]),'mine',phase='finish',current_run=Path(sys.argv[3]),apply=True,requested_only=True)",
            "    entries=result.get('results',[])",
            "    waiting=len(entries)==1 and entries[0].get('reason')=='active open files or working directory'",
            "    if not waiting or time.monotonic()>=deadline: break",
            "    time.sleep(.1)",
            "print(json.dumps(result))",
        ])
        child = subprocess.run([sys.executable, "-B", "-c", program, str(SCRIPTS), str(self.project), str(run)], capture_output=True, text=True, timeout=30, **hidden_process_options())
        self.assertEqual(child.returncode, 41, child.stdout + child.stderr)
        self.assertFalse((run / "first").exists())
        self.assertTrue((run / "second").exists())
        self.assertTrue(self.record_path(run).with_suffix(".lock").exists())
        result = self.finish_when_native_readers_close(run, lambda: self.sweep(phase="finish", current_run=run, requested_only=True))
        self.assertTrue(result["requested_complete"], result)
        self.assertFalse(self.record_path(run).with_suffix(".lock").exists())
        self.assertFalse(cleanup._plan_path(self.record_path(run)).exists())

    def test_requested_finish_precedes_slow_foreign_records(self):
        def allocate(task, prefix):
            task_key = hashlib.sha256(task.encode()).hexdigest()[:24]
            for number in range(1000):
                run_id = f"{number:032x}"
                candidate = self.base / f"temp-{task_key}-{run_id}"
                if cleanup._key(candidate).startswith(prefix):
                    return artifacts.resolve_task_artifact_root(self.project, task, run_id=run_id, create=True)
            self.fail("could not construct ordered registry fixture")
        own = allocate("mine", "f")
        foreign = allocate("foreign", "0")
        calls = []
        sweep = cleanup._sweep_record
        def delayed(record_path, *args):
            calls.append(record_path.stem)
            if record_path.stem == cleanup._key(foreign):
                time.sleep(1.1)
            return sweep(record_path, *args)
        with mock.patch.object(cleanup, "_sweep_record", side_effect=delayed), mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            result = self.sweep(phase="finish", current_run=own, budget_seconds=1)
        self.assertTrue(result["requested_complete"], result)
        self.assertEqual(calls[0], cleanup._key(own))
        self.assertTrue(foreign.is_dir())

    def test_fresh_completed_foreign_run_closes_without_delaying_a_day(self):
        retired = self.run_root("completed-owner")
        (retired / "payload").write_bytes(b"delivered disposable support")
        cleanup.touch_run(self.project, "completed-owner", retired, state="complete")
        active = self.run_root("still-working")
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            result = self.sweep()
        self.assertFalse(retired.exists(), result)
        self.assertFalse(self.record_path(retired).exists())
        self.assertTrue(active.is_dir())

    def test_allocator_cli_failure_closes_created_payload_and_registration(self):
        created = []
        native_environment = artifacts.task_artifact_environment
        def fail_after_tmp_creation(root, **kwargs):
            created.append(root)
            native_environment(root, **kwargs)
            (root / "tmp" / "partial-output").write_bytes(b"failed setup support")
            raise OSError("injected environment setup failure")
        argv = ["task_artifact_paths.py", "--project-root", str(self.project), "--task-id", "mine", "--create"]
        output = io.StringIO()
        with mock.patch.object(sys, "argv", argv), mock.patch.object(artifacts, "task_artifact_environment", side_effect=fail_after_tmp_creation), mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}), contextlib.redirect_stderr(output):
            status = artifacts.main()
        self.assertEqual(status, 2)
        self.assertEqual(json.loads(output.getvalue())["cleanup"], "removed")
        self.assertEqual(len(created), 1)
        self.assertFalse(created[0].exists())
        self.assertFalse(self.record_path(created[0]).exists())

    def test_abandoned_control_writes_have_one_slot_and_close_with_owner(self):
        run = self.run_root()
        record = self.record_path(run)
        pending = record.with_name(record.name + ".pending")
        pending.write_bytes(b"interrupted record write")
        plan_pending = cleanup._plan_path(record).with_name(cleanup._plan_path(record).name + ".pending")
        plan_pending.parent.mkdir(exist_ok=True)
        plan_pending.write_bytes(b"interrupted proof write")
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            result = self.sweep(phase="finish", current_run=run, requested_only=True)
        self.assertTrue(result["requested_complete"], result)
        self.assertFalse(pending.exists())
        self.assertFalse(plan_pending.exists())

        protected = self.run_root()
        pending = self.record_path(protected).with_name(self.record_path(protected).name + ".pending")
        pending.write_bytes(b"old interrupted slot")
        def writer_reappears(path, **kwargs):
            pending.write_bytes(b"new writer input")
            return {"safe": True}
        with mock.patch.object(cleanup, "probe_activity", side_effect=writer_reappears), self.assertRaisesRegex(ValueError, "control record changed"):
            self.sweep(phase="finish", current_run=protected, requested_only=True)
        self.assertEqual(pending.read_bytes(), b"new writer input")
        self.assertTrue(protected.is_dir())

    def test_child_cleanup_cannot_bypass_parent_retention_or_native_ledger(self):
        for marker in (None, ".codex-task-resource-ledger.json", ".retain", ".git"):
            parent = self.run_root("parent")
            child = parent / "Library"
            child.mkdir()
            (child / "source-input").write_bytes(b"future input")
            if marker is None:
                self.retain_run(self.project, "parent", parent, state="retained", reason="Prepared environment needed after pending artwork")
            else:
                (parent / marker).write_text("original native owner")
            with self.assertRaises(ValueError):
                cleanup.register_run(self.project, "mine", child, legacy_reason="Attempted independent child cleanup", state="complete")
            self.assertEqual((child / "source-input").read_bytes(), b"future input")

    def test_parent_cleanup_cannot_bypass_registered_child_lifecycle(self):
        for state in ("working", "retained", "complete"):
            parent = self.run_root()
            child = parent / "prepared-input"
            child.mkdir()
            payload = child / "source-input"
            payload.write_bytes(b"separate consumer input")
            reason = "Prepared child consumed after pending artwork" if state == "retained" else None
            cleanup.register_run(self.project, "child-owner", child, legacy_reason="Exact child created by the fixture")
            if state in {"retained", "recovery"}:
                self.retain_run(self.project, "child-owner", child, state=state, reason=reason)
            elif state != "working":
                cleanup.touch_run(self.project, "child-owner", child, state=state)
            with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
                result = self.sweep(phase="finish", current_run=parent, requested_only=True)
            self.assertFalse(result["requested_complete"], result)
            self.assertEqual(payload.read_bytes(), b"separate consumer input")
            self.assertTrue(self.record_path(child).exists())
            if state == "complete":
                with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
                    child_result = cleanup.checkpoint(self.project, "child-owner", phase="finish", current_run=child, apply=True, requested_only=True)
                    parent_result = self.sweep(phase="finish", current_run=parent, requested_only=True)
                self.assertTrue(child_result["requested_complete"], child_result)
                self.assertTrue(parent_result["requested_complete"], parent_result)

    def test_native_lock_storage_is_bounded_and_live_legacy_owner_is_preserved(self):
        run = self.run_root()
        path = self.record_path(run)
        marker = path.with_suffix(".lock")
        marker.write_text(str(os.getpid()))
        before = marker.read_bytes()
        with self.assertRaises(ValueError):
            with cleanup._lock(path):
                self.fail("live legacy lock was bypassed")
        self.assertEqual(marker.read_bytes(), before)
        marker.unlink()
        for number in range(90):
            target = path.with_name(hashlib.sha256(str(number).encode()).hexdigest() + ".json")
            with cleanup._lock(target):
                self.assertTrue(target.with_suffix(".lock").exists())
        self.assertLessEqual(len(list((self.base / cleanup.REGISTRY / "locks").iterdir())), 64)
        self.assertEqual(list(path.parent.glob("*.lock")), [])

    def test_git_and_retention_markers_block_even_inside_deep_tree(self):
        for barrier in (".git", ".keep", ".task-cache-retain"):
            run = self.run_root()
            (run / "nested").mkdir()
            (run / "nested" / barrier).write_text("keep")
            with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
                self.sweep(phase="finish", current_run=run)
            self.assertTrue(run.exists())

    def test_tracked_legacy_files_cannot_be_registered(self):
        git = shutil.which("git")
        if not git:
            self.skipTest("Git unavailable")
        short_owner = os.environ.get("CODEX_PROJECT_CACHE_ROOT") if sys.platform == "win32" else None
        project_scope = tempfile.TemporaryDirectory(prefix="g-", dir=short_owner) if short_owner else contextlib.nullcontext(self.project)
        with project_scope as project_path:
            project = Path(project_path)
            base = project / "Cache"
            options = ["-c", "core.longpaths=true"] if sys.platform == "win32" else []
            subprocess.run([git, *options, "init", "-q", str(project)], check=True, capture_output=True, **hidden_process_options())
            candidate = base / "canonical"
            candidate.mkdir(parents=True)
            (candidate / "source.txt").write_text("authored")
            subprocess.run([git, *options, "-C", str(project), "add", "Cache"], check=True, capture_output=True, **hidden_process_options())
            with self.assertRaisesRegex(ValueError, "tracked"):
                cleanup.register_run(project, "mine", candidate, artifact_root=base, legacy_reason="incorrect assertion")
            self.assertTrue((candidate / "source.txt").exists())

    @unittest.skipIf(sys.platform == "win32", "link privilege differs on Windows")
    def test_link_inside_candidate_cannot_delete_external_target(self):
        run = self.run_root()
        target_file = self.root / "keep"
        target_file.write_text("original")
        target_dir = self.root / "keep-dir"
        target_dir.mkdir()
        (target_dir / "nested.txt").write_text("untouched")
        (run / "link-file").symlink_to(target_file)
        (run / "link-dir").symlink_to(target_dir)
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            result = self.sweep(phase="finish", current_run=run)
        self.assertTrue(result["requested_complete"], result)
        self.assertFalse(run.exists())
        self.assertFalse(self.record_path(run).exists())
        self.assertEqual(target_file.read_text(), "original")
        self.assertEqual((target_dir / "nested.txt").read_text(), "untouched")

    @unittest.skipUnless(sys.platform == "darwin" or sys.platform.startswith("linux"), "POSIX shell wrapper test")
    def test_shell_wrapper_invocation_and_prefix_siblings_do_not_self_block(self):
        if not shutil.which("lsof") or not shutil.which("ps") or not shutil.which("sh"):
            self.skipTest("native POSIX tools unavailable")
        run = self.run_root("shell-delivery")
        (run / "scratch.bin").write_bytes(b"shell delivered")
        # Invoking checkpoint through sh -c puts the exact run path in the parent
        # shell's command line; probe_activity must exclude our own ancestor chain.
        shell_cmd = (
            f'"{sys.executable}" -B "{SCRIPTS / "task_cache_cleanup.py"}" checkpoint '
            f'--project-root "{self.project}" --task-id shell-delivery '
            f'--artifact-root "{self.base}" --phase delivery --current-run "{run}" --apply'
        )
        completed = subprocess.run(["sh", "-c", shell_cmd], capture_output=True, text=True, timeout=30, **hidden_process_options())
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        payload = json.loads(completed.stdout)
        self.assertTrue(payload["requested_complete"], payload)
        self.assertFalse(run.exists())
        self.assertFalse(self.record_path(run).exists())
        # Exact path boundary check prevents /Cache/temp-1 from matching /Cache/temp-1234.
        self.assertFalse(cleanup._command_references_path("python3 /p/Cache/temp-1234/run.py", "/p/Cache/temp-1"))
        self.assertTrue(cleanup._command_references_path("python3 /p/Cache/temp-1/run.py", "/p/Cache/temp-1"))
        self.assertTrue(cleanup._command_references_path("python3 /p/Cache/temp-1", "/p/Cache/temp-1"))

    def test_release_retention_clears_plan_retain_for_delivery_checkpoint(self):
        run = self.run_root("release-then-deliver")
        (run / "needed.bin").write_bytes(b"temporary input")
        record = self.retain_run(self.project, "release-then-deliver", run, state="retained", reason="Active step input")
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            released = cleanup.release_retention(self.project, "release-then-deliver", run, run_id=record["run_id"], expected_identity=record["identity"], reason="Owner finished")
            self.assertEqual(released["cleanup_plan"]["retain"], [])
            result = cleanup.checkpoint(self.project, "release-then-deliver", phase="delivery", current_run=run, apply=True, requested_only=True)
        self.assertTrue(result["requested_complete"], result)
        self.assertFalse(run.exists())
        self.assertFalse(self.record_path(run).exists())

    def test_interrupted_deletion_resumes_after_ctime_only_metadata_update(self):
        run = self.run_root("ctime-resume")
        payload = run / "bundle.plist"
        payload.write_bytes(b"unchanged bytes")
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}), mock.patch.object(cleanup, "_remove_snapshot", side_effect=TimeoutError("deletion paused")):
            first = cleanup.checkpoint(self.project, "ctime-resume", artifact_root=self.base, phase="finish", current_run=run, apply=True)
        self.assertEqual(first["results"][0]["action"], "pending")
        # Simulate macOS com.apple.provenance / xattr bumping ctime without modifying bytes.
        os.chmod(payload, payload.stat().st_mode)
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            resumed = cleanup.checkpoint(self.project, "ctime-resume", artifact_root=self.base, phase="finish", current_run=run, apply=True)
        self.assertTrue(resumed["requested_complete"], resumed)
        self.assertFalse(run.exists())

    def test_checkpoint_closes_completed_child_before_parent_in_one_pass(self):
        parent = self.run_root("nested-parent")
        child = parent / "nested-child"
        child.mkdir()
        (child / "leaf.bin").write_bytes(b"leaf")
        cleanup.register_run(self.project, "nested-child", child, legacy_reason="Completed child", state="complete")
        cleanup.touch_run(self.project, "nested-parent", parent, state="complete")
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            result = self.sweep()
        self.assertFalse(child.exists(), result)
        self.assertFalse(parent.exists(), result)
        self.assertFalse(self.record_path(child).exists())
        self.assertFalse(self.record_path(parent).exists())

    def test_nested_retained_parent_and_child_release_without_deadlock(self):
        parent = self.run_root("nested-hold-parent")
        child = parent / "nested-hold-child"
        child.mkdir()
        (child / "proof.bin").write_bytes(b"proof")
        child_rec = cleanup.register_run(self.project, "nested-hold-child", child, legacy_reason="Child proof", state="working")
        child_rec = self.retain_run(self.project, "nested-hold-child", child, state="recovery", reason="Child recovery")
        parent_rec = self.retain_run(self.project, "nested-hold-parent", parent, state="recovery", reason="Parent envelope")
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            cleanup.release_retention(self.project, "nested-hold-parent", parent, run_id=parent_rec["run_id"], expected_identity=parent_rec["identity"], reason="Owner closed parent")
            cleanup.release_retention(self.project, "nested-hold-child", child, run_id=child_rec["run_id"], expected_identity=child_rec["identity"], reason="Owner closed child")
            result = self.sweep()
        self.assertFalse(child.exists(), result)
        self.assertFalse(parent.exists(), result)

    def test_requested_only_delivery_closes_same_task_completed_child_before_parent(self):
        parent = self.run_root("cascade-parent")
        child = parent / "stage-child"
        child.mkdir()
        (child / "leaf.bin").write_bytes(b"leaf")
        cleanup.register_run(self.project, "cascade-parent", child, legacy_reason="Completed child", state="complete")
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            result = cleanup.checkpoint(self.project, "cascade-parent", artifact_root=self.base, phase="delivery", current_run=parent, apply=True, requested_only=True)
        self.assertTrue(result["requested_complete"], result)
        self.assertFalse(child.exists())
        self.assertFalse(parent.exists())

    def test_probe_activity_short_circuits_on_active_process_before_spawning_lsof(self):
        run = self.run_root("ps-fastpath")
        def native(arguments, **kwargs):
            name = Path(arguments[0]).name
            if name == "lsof":
                raise AssertionError("lsof must not launch when ps already found an active consumer")
            if "pid=,state=,comm=" in arguments:
                return subprocess.CompletedProcess(arguments, 0, "1 Ss /sbin/launchd\n", "")
            return subprocess.CompletedProcess(arguments, 0, f"1 0 /sbin/launchd\n4242 1 python3 worker.py --run {run}\n", "")
        with mock.patch.object(cleanup.sys, "platform", "darwin"), mock.patch.object(cleanup.shutil, "which", side_effect=lambda name: name), mock.patch.object(cleanup, "_run_command", side_effect=native):
            result = cleanup.probe_activity(run)
        self.assertFalse(result["safe"])
        self.assertEqual(result["reason"], "active process references exact run")
        self.assertEqual(result["pid"], "4242")

    def test_released_retention_delivery_succeeds_even_after_historical_output_moved(self):
        run = self.run_root("released-output")
        (run / "kept.bin").write_bytes(b"retained")
        delivered = self.project / "docs" / "moved-report.md"
        delivered.parent.mkdir(parents=True, exist_ok=True)
        delivered.write_text("report", encoding="utf-8")
        plan = {"purpose": "Deliver then retire", "delete": ["."], "trigger": "verified-result-reported",
                "outputs": [{"path": str(delivered), "sha256": hashlib.sha256(delivered.read_bytes()).hexdigest()}],
                "retain": [{"path": "kept.bin", "kind": "recovery-input", "consumer": "Reviewer", "reason": "Review input", "until": "Review done"}]}
        cleanup.plan_run(self.project, "released-output", run, plan, artifact_root=self.base)
        rec = cleanup.touch_run(self.project, "released-output", run, state="retained", reason="Temporary review", artifact_root=self.base)
        delivered.unlink()
        with mock.patch.object(cleanup, "probe_activity", return_value={"safe": True}):
            cleanup.release_retention(self.project, "released-output", run, run_id=rec["run_id"], expected_identity=rec["identity"], reason="Review finished", artifact_root=self.base)
            result = cleanup.checkpoint(self.project, "released-output", artifact_root=self.base, phase="delivery", current_run=run, apply=True, requested_only=True)
        self.assertTrue(result["requested_complete"], result)
        self.assertFalse(run.exists())

    @unittest.skipUnless(sys.platform == "darwin", "Darwin native volume UUID")
    def test_darwin_volume_identity_uses_getattrlist_without_subprocess(self):
        with mock.patch.object(cleanup, "_run_command", side_effect=AssertionError("must use getattrlist without diskutil subprocess")):
            vol_uuid = cleanup._volume_identity(self.project)
        self.assertIsInstance(vol_uuid, str)
        self.assertRegex(vol_uuid, r"^[0-9a-f-]{36}$")

    @unittest.skipIf(sys.platform == "win32", "POSIX links and FIFOs required")
    def test_completed_run_removes_internal_links_and_closed_fifo(self):
        run = self.run_root()
        (run / "payload").write_bytes(b"disposable")
        (run / "internal-link").symlink_to("payload")
        os.mkfifo(run / "closed-pipe")
        descriptor = os.open(run / "closed-pipe", os.O_RDWR | os.O_NONBLOCK)
        try:
            guarded = self.sweep(phase="finish", current_run=run)
            self.assertFalse(guarded["requested_complete"], guarded)
            self.assertTrue(run.exists())
        finally:
            os.close(descriptor)
        result = self.finish_when_native_readers_close(run, lambda: self.sweep(phase="finish", current_run=run))
        self.assertTrue(result["requested_complete"], result)
        self.assertFalse(run.exists())
        self.assertFalse(self.record_path(run).exists())

    def test_discovery_registers_roots_only_and_scan_is_fast_without_full_walk(self):
        cache = self.project / "Cache"
        cache.mkdir()
        (cache / "canonical-assets").mkdir()
        (cache / "temp-allowed").mkdir()
        (cache / "remote-allowed").mkdir()
        (cache / "loose.zip").write_bytes(b"unknown")
        dependency = self.project / "node_modules" / "dependency" / "cache"
        dependency.mkdir(parents=True)
        sibling = self.root / "another" / "Cache"
        sibling.mkdir(parents=True)
        (sibling.parent / ".git").mkdir()
        native = self.project / "Library" / "Native" / "Cache"
        native.mkdir(parents=True)
        (native / "data").write_bytes(b"native")
        result = cleanup.discover([self.root], project_root=self.project, artifact_root=self.base, apply=True)
        self.assertEqual({item["path"] for item in result["cache_roots"]}, {str(cache), str(sibling)})
        self.assertEqual([item["path"] for item in result["unclassified_cache_roots"]], [str(native)])
        self.assertEqual({Path(item["path"]).name for item in result["violations"]}, {"canonical-assets", "loose.zip"})
        scanned = cleanup.scan(self.project, self.base)
        self.assertEqual(scanned["registered"], [])
        self.assertEqual(scanned["violations"], result["violations"])
        self.assertTrue(any(item["path"] == str(cache / "canonical-assets") for item in scanned["unclassified"]))
        self.assertEqual(self.sweep()["results"], [])

    @unittest.skipUnless(sys.platform == "win32", "Windows native process identity required")
    def test_windows_process_identity_observes_live_and_exited_child(self):
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], **hidden_process_options())
        try:
            identity = cleanup._process_identity(child.pid)
            self.assertIsInstance(identity, str)
            self.assertNotEqual(identity, "unverified")
            self.assertTrue(identity.startswith(f"{child.pid} "))
            self.assertEqual(cleanup._process_identity(child.pid), identity)
        finally:
            child.terminate()
            child.wait(timeout=10)
        self.assertIsNone(cleanup._process_identity(child.pid))

    def test_working_script_protects_completed_input_between_launches(self):
        source = self.run_root()
        active = self.run_root("consumer")
        script = active / "run.py"
        script.write_text(f"source = 'R:/Cache/{source.name}/data'")
        waiting = self.sweep(phase="finish", current_run=source, requested_only=True)
        self.assertFalse(waiting["requested_complete"], waiting)
        self.assertIn("active input", waiting["results"][0]["reason"])
        script.unlink()
        finished = self.sweep(phase="finish", current_run=source, requested_only=True)
        self.assertTrue(finished["requested_complete"], finished)
        self.assertTrue(active.is_dir())

    @unittest.skipUnless(sys.platform == "win32", "Windows cache with NTFS directory indexes")
    def test_large_windows_run_checks_members_without_rewalking_each_probe(self):
        run = self.run_root()
        folder = run / "Library"
        folder.mkdir()
        for index in range(2048):
            (folder / str(index)).write_bytes(b"data")
        initial = cleanup._snapshot(run)
        self.assertEqual(initial["entries"]["Library"][3], 0)
        with mock.patch.object(cleanup, "_snapshot", wraps=cleanup._snapshot) as snapshots:
            result = self.sweep(phase="finish", current_run=run, requested_only=True)
        self.assertTrue(result["requested_complete"], result)
        self.assertEqual(result["bytes_deleted"], 2048 * 4)
        self.assertEqual(snapshots.call_count, 2)

    @unittest.skipUnless(sys.platform == "win32", "Windows alternate path spelling")
    def test_windows_alias_argument_preserves_registered_run(self):
        run = self.run_root()
        alias = "R:/Cache/" + run.name + "/p"
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", alias],
                                 cwd=self.root, **hidden_process_options())
        try:
            result = self.sweep(phase="finish", current_run=run, requested_only=True)
            self.assertFalse(result["requested_complete"], result)
            self.assertEqual(result["results"][0]["reason"], "active process references exact run")
            self.assertTrue(run.exists())
        finally:
            child.terminate()
            child.wait(timeout=10)

    @unittest.skipUnless(sys.platform == "win32", "Windows native consumer check required")
    def test_windows_native_consumer_check_blocks_open_file_then_deletes_after_close(self):
        run = self.run_root()
        payload = run / "held.txt"
        payload.write_text("held", encoding="utf-8")
        command = "import sys; stream=open(sys.stdin.readline().strip(), 'rb'); print('ready',flush=True); sys.stdin.readline(); stream.close(); print('closed',flush=True); sys.stdin.readline()"
        child = subprocess.Popen([sys.executable, "-c", command], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, cwd=self.root, **hidden_process_options())
        try:
            child.stdin.write(str(payload) + "\n")
            child.stdin.flush()
            self.assertEqual(child.stdout.readline().strip(), "ready")
            active = cleanup.probe_activity(run, deadline=time.monotonic() + 10)
            self.assertEqual(active["reason"], "active open files or working directory", active)
            self.assertEqual(active["pid"], child.pid)
            guarded = self.sweep(phase="finish", current_run=run)
            self.assertFalse(guarded["requested_complete"], guarded)
            self.assertTrue(payload.exists())
            child.stdin.write("close\n")
            child.stdin.flush()
            self.assertEqual(child.stdout.readline().strip(), "closed")
            cleared = cleanup.probe_activity(run, deadline=time.monotonic() + 10)
            self.assertTrue(cleared["safe"], cleared)
            finished = self.sweep(phase="finish", current_run=run)
            self.assertTrue(finished["requested_complete"], finished)
            self.assertFalse(run.exists())
        finally:
            child.terminate()
            child.communicate(timeout=10)

    @unittest.skipUnless(sys.platform == "win32", "Windows native process arguments required")
    def test_windows_process_argument_without_open_handle_blocks_exact_run(self):
        run = self.run_root()
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", str(run)],
                                 cwd=self.root, **hidden_process_options())
        try:
            observed = cleanup.probe_activity(run, deadline=time.monotonic() + 10)
            self.assertEqual(observed["reason"], "active process references exact run", observed)
            self.assertEqual(observed["pid"], child.pid)
        finally:
            child.terminate()
            child.wait(timeout=10)

    def test_unknown_platform_fails_closed(self):
        run = self.run_root()
        with mock.patch.object(cleanup.sys, "platform", "unsupported"):
            self.assertFalse(cleanup.probe_activity(run)["safe"])

    def test_remote_prefix_requires_owner_review_without_adopting_or_deleting(self):
        names = {"remote-game-config", "remote-ios-runtime-evidence", *{f"remote-test-{index}" for index in range(6)}}
        for name in names:
            payload = self.base / name / "nested" / "Cache"
            payload.mkdir(parents=True)
            (payload / "payload").write_bytes(name.encode())
        discovered = cleanup.discover([self.project], project_root=self.project, artifact_root=self.base)
        scanned = cleanup.scan(self.project, self.base)
        checkpoint = self.sweep()
        for report in (discovered, scanned, checkpoint):
            self.assertEqual({Path(item["path"]).name for item in report["remote_review"]}, names)
            self.assertTrue(all(item["action"] == "needs-owner-review" for item in report["remote_review"]))
        self.assertEqual(scanned["registered"], [])
        self.assertEqual(checkpoint["results"], [])
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            run = self.run_root()
        event = json.loads(stderr.getvalue())
        self.assertEqual(event["remote_review_count"], len(names))
        self.assertEqual(len(event["remote_review"]), 5)
        self.assertEqual(event["remote_review_omitted"], 3)
        self.assertTrue(run.is_dir())
        self.assertEqual({Path(item["path"]).name for item in self.sweep()["remote_review"]}, names)
        for name in names:
            self.assertEqual((self.base / name / "nested" / "Cache" / "payload").read_bytes(), name.encode())

    def test_lsof_preflight_preserves_unknown_state_and_matches_exact_observers(self):
        with mock.patch.object(cleanup.sys, "platform", "darwin"), mock.patch.object(cleanup, "_run_command") as native:
            native.return_value = subprocess.CompletedProcess([], 0, "1 Ss /sbin/launchd\n2 S /usr/sbin/lsof\n3 U /tools/not-lsof\n9 ?E (dotnet)\n10 ? (id)\n", "")
            self.assertIsNone(cleanup._lsof_preflight("ps"))
            native.return_value = subprocess.CompletedProcess([], 0, "4 U /usr/sbin/lsof\n5 U+ lsof\n6 U (lsof)\n", "")
            result = cleanup._lsof_preflight("ps")
            self.assertTrue(result["pending"])
            self.assertEqual(result["native_pids"], ["4", "5", "6"])
            for code, stdout, stderr in [(1, "", ""), (0, "", ""), (0, "bad format", ""), (0, "4 ?E lsof\n", ""), (0, "4 ?E (lsof)\n", ""), (0, "4 U lsof\n", "warning")]:
                native.return_value = subprocess.CompletedProcess([], code, stdout, stderr)
                self.assertTrue(cleanup._lsof_preflight("ps")["pending"])
        with mock.patch.object(cleanup.sys, "platform", "linux"), mock.patch.object(cleanup, "_run_command") as native:
            self.assertIsNone(cleanup._lsof_preflight("ps"))
            native.assert_not_called()

    def test_lsof_preflight_rechecks_exiting_observers_within_budget(self):
        exiting = subprocess.CompletedProcess([], 0, "4 ?E (lsof)\n", "")
        cleared = subprocess.CompletedProcess([], 0, "1 Ss /sbin/launchd\n", "")
        with mock.patch.object(cleanup.sys, "platform", "darwin"), mock.patch.object(cleanup, "_run_command") as native, \
                mock.patch.object(cleanup.time, "sleep") as pause:
            native.side_effect = [exiting, cleared]
            self.assertIsNone(cleanup._lsof_preflight("ps", deadline=time.monotonic() + 3))
            pause.assert_called_once()
            self.assertEqual(native.call_count, 2)
            native.side_effect = [exiting, exiting]
            with mock.patch.object(cleanup.time, "monotonic", return_value=10) as clock:
                pause.side_effect = lambda _: setattr(clock, "return_value", 12.5)
                result = cleanup._lsof_preflight("ps", deadline=13)
            self.assertTrue(result["pending"])
            self.assertEqual(result["native_pids"], ["4"])
            self.assertEqual(native.call_count, 4)
            for call in native.call_args_list:
                self.assertEqual(call.args[0], ["ps", "-axo", "pid=,state=,comm="])

    def test_lsof_preflight_suppresses_new_observer_before_handle_inventory(self):
        run = self.run_root()
        with mock.patch.object(cleanup.sys, "platform", "darwin"), mock.patch.object(cleanup.shutil, "which", side_effect=lambda name: name), mock.patch.object(cleanup, "_run_command", return_value=subprocess.CompletedProcess([], 0, "7 U /usr/sbin/lsof\n", "")) as native:
            result = cleanup.probe_activity(run)
            self.assertFalse(result["safe"])
            self.assertTrue(result["pending"])
            self.assertEqual(result["native_pids"], ["7"])
            self.assertEqual(native.call_count, 1)
            self.assertEqual(native.call_args.args[0], ["ps", "-axo", "pid=,state=,comm="])

    @unittest.skipUnless(sys.platform == "darwin", "native Darwin process inventory")
    def test_real_lsof_preflight_uses_only_process_metadata(self):
        ps = shutil.which("ps")
        if not ps:
            self.skipTest("native process inventory unavailable")
        real = cleanup._run_command
        def metadata_only(arguments, **kwargs):
            self.assertEqual(Path(arguments[0]).name, "ps")
            return real(arguments, **kwargs)
        with mock.patch.object(cleanup, "_run_command", side_effect=metadata_only):
            result = cleanup._lsof_preflight(ps, deadline=time.monotonic() + 2)
        if result is not None:
            self.assertTrue(result["pending"], result)
            self.assertFalse(result["safe"], result)

    def test_open_handle_inventory_uses_exact_directory_boundary(self):
        run = self.run_root()
        def native(arguments, **kwargs):
            if Path(arguments[0]).name == "lsof":
                self.assertNotIn("+D", arguments)
                self.assertIn("-Fpn0", arguments)
                return subprocess.CompletedProcess(arguments, 0, fields, "")
            if "pid=,state=,comm=" in arguments:
                return subprocess.CompletedProcess(arguments, 0, "1 Ss /sbin/launchd\n", "")
            return subprocess.CompletedProcess(arguments, 0, "", "")
        with mock.patch.object(cleanup.sys, "platform", "darwin"), mock.patch.object(cleanup.shutil, "which", side_effect=lambda name: name), mock.patch.object(cleanup, "_run_command", side_effect=native):
            fields = f"p123\0\nn{run}-sibling/open.bin\0\n"
            self.assertTrue(cleanup.probe_activity(run)["safe"])
            fields += f"n{run / 'directory with spaces' / 'file'}\nname.bin\0\n"
            self.assertEqual(cleanup.probe_activity(run)["reason"], "active open files or working directory")
            fields = "unverified output"
            self.assertTrue(cleanup.probe_activity(run)["pending"])

    @unittest.skipUnless(sys.platform == "darwin" or sys.platform.startswith("linux"), "native POSIX activity check")
    def test_real_open_file_and_process_reference_are_protected(self):
        if not shutil.which("lsof") or not shutil.which("ps"):
            self.skipTest("native probes unavailable")
        run = self.run_root()
        payload = run / "open.bin"
        payload.write_bytes(b"keep")
        # Keep the path out of argv/cwd so ps cannot mask a missing native handle.
        command = "import sys; stream=open(sys.stdin.readline().strip(), 'rb'); print('ready',flush=True); sys.stdin.readline(); stream.close(); print('closed',flush=True); sys.stdin.readline()"
        process = subprocess.Popen([sys.executable, "-c", command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=self.root, **hidden_process_options())
        try:
            process.stdin.write(str(payload) + "\n")
            process.stdin.flush()
            self.assertEqual(process.stdout.readline().strip(), "ready")
            active = cleanup.probe_activity(run)
            self.assertFalse(active["safe"], active)
            self.assertEqual(active["reason"], "active open files or working directory", active)
            command = [sys.executable, "-B", str(SCRIPTS / "task_cache_cleanup.py"), "checkpoint", "--project-root", str(self.project), "--task-id", "mine", "--phase", "finish", "--current-run", str(run), "--apply"]
            pending = subprocess.run(command, capture_output=True, text=True, timeout=30, **hidden_process_options())
            self.assertEqual(pending.returncode, 2, pending.stderr)
            result = json.loads(pending.stdout)
            self.assertFalse(result["requested_complete"], result)
            self.assertEqual(result["results"][0]["action"], "keep", result)
            self.assertTrue(payload.exists())
            process.stdin.write("close\n")
            process.stdin.flush()
            self.assertEqual(process.stdout.readline().strip(), "closed")
            inactive = self.finish_when_native_readers_close(run, lambda: cleanup.probe_activity(run))
            self.assertTrue(inactive["safe"], inactive)
        finally:
            process.terminate()
            process.communicate(timeout=10)

    @unittest.skipIf(sys.platform == "win32", "macOS mount syntax requires POSIX paths")
    def test_only_verified_disjoint_macos_mount_warnings_are_scoped(self):
        run = self.run_root()
        outside = self.root / "other-mount"
        warning = f"lsof: WARNING: can't stat() smbfs file system {outside}\n      Output information may be incomplete.\n      assuming \"dev=36000040\" from mount table\n"
        inventory = {"/": ("apfs", {"local"}), str(outside): ("smbfs", set())}
        def native(arguments, **kwargs):
            if Path(arguments[0]).name == "lsof":
                return subprocess.CompletedProcess(arguments, 1, "", warning)
            if "pid=,state=,comm=" in arguments:
                return subprocess.CompletedProcess(arguments, 0, "1 Ss /sbin/launchd\n", "")
            return subprocess.CompletedProcess(arguments, 0, "", "")
        with mock.patch.object(cleanup.sys, "platform", "darwin"), mock.patch.object(cleanup.shutil, "which", side_effect=lambda name: name), mock.patch.object(cleanup, "_run_command", side_effect=native), mock.patch.object(cleanup, "_macos_mounts", return_value=inventory):
            clear = cleanup.probe_activity(run)
            self.assertTrue(clear["safe"], clear)
            self.assertEqual(clear["scope_warnings"], [warning.rstrip()])
            for rejected in (warning + "lsof: unexpected warning\n", warning.replace(str(outside), str(run)), warning.replace(str(outside), str(run / "nested-mount")), warning.replace(str(outside), "/"), warning.replace("smbfs", "nfs")):
                with mock.patch.object(cleanup, "_run_command", side_effect=lambda arguments, **kwargs: subprocess.CompletedProcess(arguments, 1, "", rejected) if Path(arguments[0]).name == "lsof" else subprocess.CompletedProcess(arguments, 0, "1 Ss /sbin/launchd\n", "")):
                    result = cleanup.probe_activity(run)
                    self.assertFalse(result["safe"], result)
                    self.assertTrue(result["pending"], result)
            # Target/child mounts must fail even when present in the native table.
            for location in (run, run / "nested-mount"):
                inventory.clear()
                inventory.update({"/": ("apfs", {"local"}), str(location): ("smbfs", set())})
                warning = f"lsof: WARNING: can't stat() smbfs file system {location}\n      Output information may be incomplete.\n"
                self.assertFalse(cleanup.probe_activity(run)["safe"])

    @unittest.skipUnless(sys.platform == "darwin", "native Darwin mount inventory")
    def test_real_mount_inventory_does_not_launch_blocking_mount_command(self):
        with mock.patch.object(cleanup, "_run_command", side_effect=AssertionError("must read local native mount table")):
            inventory = cleanup._macos_mounts()
        self.assertIsInstance(inventory, dict)
        owner = max((p for p in inventory if self.project.is_relative_to(p)), key=len)
        self.assertIn("local", inventory[owner][1])

    def test_cli_scan_reads_actual_registry(self):
        run = self.run_root()
        result = subprocess.run([sys.executable, str(SCRIPTS / "task_cache_cleanup.py"), "scan", "--project-root", str(self.project), "--artifact-root", str(self.base)], capture_output=True, text=True, check=True, **hidden_process_options())
        readback = json.loads(result.stdout)
        self.assertEqual(readback["registered"][0]["path"], str(run))

    def test_cli_continuation_transfers_selected_inputs_and_removes_each_predecessor(self):
        command = [sys.executable, "-B", str(SCRIPTS / "task_artifact_paths.py"), "--project-root", str(self.project), "--task-id", "repeat-build", "--create"]

        def allocate(*arguments):
            result = subprocess.run([*command, *arguments], capture_output=True, text=True, timeout=60, **hidden_process_options())
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        previous = Path(allocate()["task_root"])
        sibling = self.run_root("repeat-build")
        (sibling / "active.bin").write_bytes(b"another unit of the same task")
        relative = "fixtures/source.bin"
        required = previous / relative
        required.parent.mkdir()
        required.write_bytes(b"reusable build input")
        os.utime(required, (1600000000, 1600000000))
        for inputs in (["--input", relative], ["--input", relative], []):
            (previous / "discarded-package.bin").write_bytes(b"old package" * 1024)
            continued = allocate("--continue-from", str(previous), *inputs)
            following = Path(continued["task_root"])
            self.assertNotEqual(previous, following)
            self.assertEqual(continued["previous_run_cleanup"], "removed")
            self.assertFalse(previous.exists())
            self.assertFalse(self.record_path(previous).exists())
            self.assertEqual(set(self.base.glob("temp-*-*")) - {self.base / cleanup.REGISTRY}, {following, sibling})
            self.assertEqual(continued["temporary_environment"]["TMPDIR"], str(following / "tmp"))
            self.assertFalse((following / "discarded-package.bin").exists())
            if inputs:
                self.assertEqual((following / relative).read_bytes(), b"reusable build input")
                self.assertEqual((following / relative).stat().st_mtime, 1600000000)
                self.assertEqual(continued["transferred_inputs"], [{"path": relative, "sha256": hashlib.sha256(b"reusable build input").hexdigest()}])
            else:
                self.assertFalse((following / relative).exists())
            previous = following
        self.assertEqual((sibling / "active.bin").read_bytes(), b"another unit of the same task")
        delivered = cleanup.checkpoint(self.project, "repeat-build", phase="delivery", current_run=previous, apply=True, requested_only=True)
        self.assertTrue(delivered["requested_complete"], delivered)
        self.assertEqual(set(self.base.glob("temp-*-*")) - {self.base / cleanup.REGISTRY}, {sibling})

    def test_continuation_refuses_missing_and_held_inputs_then_reuses_verified_successor_on_retry(self):
        source = self.run_root()
        payload = source / "input.bin"
        payload.write_bytes(b"keep across a failed continuation")
        command = [str(SCRIPTS / "task_artifact_paths.py"), "--project-root", str(self.project), "--task-id", "mine", "--create", "--continue-from", str(source), "--input"]

        def continue_with(name):
            stdout, stderr = io.StringIO(), io.StringIO()
            with mock.patch.object(sys, "argv", [*command, name]), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                status = artifacts.main()
            return status, json.loads((stdout.getvalue() if status == 0 else stderr.getvalue()).splitlines()[-1])

        status, failure = continue_with("missing.bin")
        self.assertEqual(status, 2, failure)
        self.assertEqual(failure["cleanup"], "removed")
        self.assertFalse(self.record_path(Path(failure["task_root"])).exists())
        self.assertTrue(payload.is_file())

        reader = subprocess.Popen([sys.executable, "-c",
                                   "import sys; f=open(sys.argv[1], 'rb'); print('ready', flush=True); sys.stdin.read(1)",
                                   str(payload)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                                  **hidden_process_options())
        try:
            self.assertEqual(reader.stdout.readline().strip(), "ready")
            status, failure = continue_with(payload.name)
            self.assertEqual(status, 2, failure)
            self.assertIn("consumer check", failure["reason"])
            self.assertEqual(failure["cleanup"], "removed")
            self.assertTrue(payload.is_file())
        finally:
            reader.communicate("x", timeout=10)

        record = cleanup._read(self.record_path(source))
        plan = record["cleanup_plan"]
        held = {"path": payload.name, "kind": "user-hold", "consumer": "exact user review", "reason": "keep this input", "until": "user release"}
        cleanup.plan_run(self.project, "mine", source, plan | {"retain": [held]})
        status, failure = continue_with(payload.name)
        self.assertEqual(status, 2, failure)
        self.assertIn("explicit user hold", failure["reason"])
        self.assertEqual(failure["cleanup"], "removed")

        cleanup.plan_run(self.project, "mine", source, plan | {"retain": [held | {"kind": "recovery-input"}]})
        cleanup.touch_run(self.project, "mine", source, state="recovery", reason="This input is needed by the retry")
        with mock.patch.object(cleanup, "_remove_snapshot", side_effect=OSError("forced deletion interruption")):
            status, pending = continue_with(payload.name)
        self.assertEqual(status, 2, pending)
        self.assertEqual(pending["status"], "pending")
        self.assertIsNone(pending["temporary_environment"])
        following = Path(pending["task_root"])
        self.assertEqual((following / payload.name).read_bytes(), payload.read_bytes())
        self.assertTrue(cleanup._plan_path(self.record_path(source)).is_file())

        status, resumed = continue_with(payload.name)
        self.assertEqual(status, 0, resumed)
        self.assertEqual(resumed["run_id"], pending["run_id"])
        self.assertEqual(resumed["previous_run_cleanup"], "removed")
        self.assertFalse(source.exists())
        self.assertFalse(self.record_path(source).exists())
        self.assertFalse(cleanup._plan_path(self.record_path(source)).exists())
        self.assertTrue((following / payload.name).is_file())

    @unittest.skipUnless(sys.platform == "darwin" or sys.platform.startswith("linux"), "native POSIX activity check")
    def test_allocator_main_and_cleanup_main_complete_real_cli_lifecycle(self):
        if not shutil.which("lsof") or not shutil.which("ps"):
            self.skipTest("native probes unavailable")
        allocated = subprocess.run([sys.executable, str(SCRIPTS / "task_artifact_paths.py"), "--project-root", str(self.project), "--task-id", "cli-task", "--artifact-root", str(self.base), "--create"], capture_output=True, text=True, check=True, **hidden_process_options())
        run = Path(json.loads(allocated.stdout)["task_root"])
        (run / "payload").write_bytes(b"cli")
        plan_file = run / "plan.json"
        plan_file.write_text(json.dumps({"purpose": "real CLI unit plan", "delete": ["."], "outputs": [], "retain": [], "trigger": "verified-result-reported"}))
        planned = subprocess.run([sys.executable, str(SCRIPTS / "task_cache_cleanup.py"), "plan", "--project-root", str(self.project), "--task-id", "cli-task", "--run-root", str(run), "--plan", str(plan_file)], capture_output=True, text=True, check=True, **hidden_process_options())
        self.assertEqual(json.loads(planned.stdout)["cleanup_plan"]["purpose"], "real CLI unit plan")
        def finish():
            finished = subprocess.run([sys.executable, str(SCRIPTS / "task_cache_cleanup.py"), "checkpoint", "--project-root", str(self.project), "--task-id", "cli-task", "--artifact-root", str(self.base), "--phase", "delivery", "--current-run", str(run), "--apply"], capture_output=True, text=True, check=True, **hidden_process_options())
            return json.loads(finished.stdout)
        result = self.finish_when_native_readers_close(run, finish)
        self.assertEqual(result["results"][0]["action"], "deleted", result)
        self.assertFalse(run.exists())
        self.assertFalse(self.record_path(run).exists())

    @unittest.skipUnless(sys.platform == "darwin" or sys.platform.startswith("linux"), "native POSIX activity check")
    def test_retire_detached_worktree_enforces_guards_and_unblocks_delivery(self):
        if not shutil.which("git") or not shutil.which("lsof") or not shutil.which("ps"):
            self.skipTest("git or native probes unavailable")
        git_project = self.root / "git-wt-project"
        git_project.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=git_project, check=True, **hidden_process_options())
        (git_project / ".gitignore").write_text("Cache/\n", encoding="utf-8")
        (git_project / "app.txt").write_text("base\n", encoding="utf-8")
        subprocess.run(["git", "add", ".gitignore", "app.txt"], cwd=git_project, check=True, **hidden_process_options())
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "init"], cwd=git_project, check=True, **hidden_process_options())
        run = artifacts.resolve_task_artifact_root(git_project, "wt-task", create=True)
        named_wt = run / "named-branch-wt"
        subprocess.run(["git", "worktree", "add", "-q", "-b", "codex/authoring", str(named_wt), "HEAD"], cwd=git_project, check=True, **hidden_process_options())
        detached_wt = run / "detached-verify-wt"
        subprocess.run(["git", "worktree", "add", "-q", "--detach", str(detached_wt), "HEAD"], cwd=git_project, check=True, **hidden_process_options())
        try:
            with self.assertRaisesRegex(ValueError, "attached named branch"):
                cleanup.retire_detached_worktree(git_project, named_wt, discard_generated=True, apply=True)
            (detached_wt / "app.txt").write_text("tool dirt\n", encoding="utf-8")
            (detached_wt / "generated.tmp").write_text("junk\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "uncommitted files"):
                cleanup.retire_detached_worktree(git_project, detached_wt, discard_generated=False, apply=True)
            preview = cleanup.retire_detached_worktree(git_project, detached_wt, discard_generated=True, apply=False)
            self.assertEqual(preview["action"], "eligible")
            self.assertEqual(preview["dirty_count"], 2)
            retired = cleanup.retire_detached_worktree(git_project, detached_wt, discard_generated=True, apply=True)
            self.assertEqual(retired["action"], "removed")
            self.assertFalse(detached_wt.exists())
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(named_wt)], cwd=git_project, check=False, **hidden_process_options())
            subprocess.run(["git", "worktree", "prune"], cwd=git_project, check=False, **hidden_process_options())
        closed = self.finish_when_native_readers_close(run, lambda: cleanup.checkpoint(git_project, "wt-task", phase="delivery", current_run=run, apply=True, requested_only=True))
        self.assertTrue(closed["requested_complete"], closed)
        self.assertFalse(run.exists())

    def test_audit_staged_files_blocks_media_and_capture_paths(self):
        if not shutil.which("git"):
            self.skipTest("git unavailable")
        git_project = self.root / "git-audit-project"
        git_project.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=git_project, check=True, **hidden_process_options())
        (git_project / "README.md").write_text("clean\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=git_project, check=True, **hidden_process_options())
        clean = cleanup.audit_staged_files(git_project)
        self.assertEqual(clean["status"], "clean")
        self.assertEqual(clean["violations"], [])

        review_mp4 = git_project / "Documentation" / "GameplayReview" / "demo.mp4"
        review_mp4.parent.mkdir(parents=True)
        review_mp4.write_bytes(b"fake mp4")
        delivery_file = git_project / "Delivery" / "preview.txt"
        delivery_file.parent.mkdir(parents=True)
        delivery_file.write_text("delivery", encoding="utf-8")
        deliver_file = git_project / "Deliver" / "preview.txt"
        deliver_file.parent.mkdir(parents=True)
        deliver_file.write_text("deliver", encoding="utf-8")
        loose_mp4 = git_project / "Assets" / "capture.mp4"
        loose_mp4.parent.mkdir(parents=True)
        loose_mp4.write_bytes(b"mp4")
        big_zip = git_project / "Assets" / "bundle.zip"
        big_zip.write_bytes(b"0" * 1024)
        subprocess.run(["git", "add", "-f", "Documentation/GameplayReview/demo.mp4", "Delivery/preview.txt", "Deliver/preview.txt", "Assets/capture.mp4", "Assets/bundle.zip"], cwd=git_project, check=True, **hidden_process_options())

        blocked = cleanup.audit_staged_files(git_project, max_bytes=512)
        self.assertEqual(blocked["status"], "blocked")
        flagged = {item["path"] for item in blocked["violations"]}
        self.assertEqual(flagged, {
            "Documentation/GameplayReview/demo.mp4",
            "Delivery/preview.txt",
            "Deliver/preview.txt",
            "Assets/capture.mp4",
            "Assets/bundle.zip",
        })

        cli_blocked = subprocess.run([sys.executable, "-B", str(SCRIPTS / "task_cache_cleanup.py"), "audit-staged", "--project-root", str(git_project), "--max-bytes", "512"], capture_output=True, text=True, **hidden_process_options())
        self.assertEqual(cli_blocked.returncode, 2)
        self.assertEqual(json.loads(cli_blocked.stdout)["status"], "blocked")

        exempted = cleanup.audit_staged_files(git_project, max_bytes=512, allow_paths=list(flagged))
        self.assertEqual(exempted["status"], "clean")

    def test_probe_activity_settles_transient_open_handle_flash_within_deadline(self):
        run = self.run_root("spotlight-flash")
        resolved = str(run.resolve(strict=True))
        lsof_calls = {"count": 0}
        def fake_native(arguments, **kwargs):
            name = Path(arguments[0]).name
            if name == "ps":
                if "pid=,state=,comm=" in arguments:
                    return subprocess.CompletedProcess(arguments, 0, "1 Ss /sbin/launchd\n", "")
                return subprocess.CompletedProcess(arguments, 0, "1 0 /sbin/launchd\n", "")
            if name == "lsof":
                lsof_calls["count"] += 1
                if lsof_calls["count"] == 1:
                    return subprocess.CompletedProcess(arguments, 0, f"p999\0n{resolved}{os.sep}video.mp4\0\n", "")
                return subprocess.CompletedProcess(arguments, 0, "p1\0n/other/path\0\n", "")
            raise AssertionError(f"unexpected command: {arguments}")
        with mock.patch.object(cleanup.sys, "platform", "darwin"), mock.patch.object(cleanup.shutil, "which", side_effect=lambda name: name), mock.patch.object(cleanup, "_run_command", side_effect=fake_native):
            settled = cleanup.probe_activity(run, deadline=time.monotonic() + 5)
        self.assertTrue(settled["safe"], settled)
        self.assertEqual(lsof_calls["count"], 2)


if __name__ == "__main__":
    unittest.main()
