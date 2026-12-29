import sys
import copy
import json
import subprocess
import time
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import task_artifact_paths as ARTIFACTS
import task_cache_cleanup as CACHE
import ending_resource_audit as AUDIT
import task_resource_ledger as LEDGER
sys.path.insert(0, str(SCRIPTS.parents[1] / "code-skill" / "scripts"))
from hidden_process import hidden_process_options
sys.path.insert(0, str(SCRIPTS.parents[1] / "management-skill" / "tests"))
from test_project_cache_artifact_policy import ProjectCacheTestCase


class EndingResourceAuditTests(ProjectCacheTestCase):
    fixture_task_name = "ending-audit-tests"
    short_fixture = True

    def setUp(self):
        self.project = self.fixture_root / "p"
        self.project.mkdir()
        self.artifact_base = self.project / "Cache"
        self.task_id = "finished-task"
        self.task_root = ARTIFACTS.resolve_task_artifact_root(self.project, self.task_id, artifact_root=self.artifact_base).as_posix()
        self.ledger = LEDGER.new_ledger(self.project, self.task_id, self.task_root)
        self.ledger_path = self.project / self.task_root / LEDGER.LEDGER_NAME
        self.readback = {"task_id": self.task_id, "run_id": self.ledger["run_id"], "state": "complete", "purpose": "Completed website and package test", "observed_at": time.time(), "source": "owning-chat final outcome and current execution readback"}

    def file(self, resource_id, *, scope="main"):
        path = f"{self.task_root}/{resource_id}.txt"
        LEDGER.acquire_path(self.ledger, self.project, resource_id, path, "test intermediate", scope=scope)
        absolute = self.project / path
        absolute.write_text("completed test output", encoding="utf-8")
        LEDGER.seal_path(self.ledger, self.project, resource_id)
        digest = ARTIFACTS._file_sha256(absolute)
        LEDGER.record_durable_readback(self.ledger, resource_id, digest)
        LEDGER.record_consumer_readback(self.ledger, resource_id, self.task_id, digest)
        LEDGER.save_ledger(self.ledger_path, self.ledger)
        return absolute

    def decision(self, resource_id, **changes):
        decision = {"id": resource_id, "disposition": "release", "reason": "known-result disposable test output", "evidence": "originating task's accepted result and exact creation history", "result_known": True, "needed_for_review": False, "needed_for_reuse": False, "active_use": False}
        decision.update(changes)
        return decision

    def audit(self, decisions, **options):
        return AUDIT.audit_ledger(self.project, self.task_root, self.readback, decisions, **options)

    def test_completed_disposable_files_and_empty_root_are_actually_removed(self):
        first = self.file("first")
        second = self.file("second")
        bytes_before = first.stat().st_size + second.stat().st_size
        result = self.audit([self.decision("first"), self.decision("second")], apply=True)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["bytes_removed"], bytes_before)
        self.assertEqual([item["id"] for item in result["resources"]], ["second", "first"])
        self.assertTrue(all(item["read_back_verified"] for item in result["resources"]))
        self.assertTrue(result["root_removed"])
        self.assertFalse((self.project / self.task_root).exists())

    def test_finished_run_is_removed_while_next_run_in_same_chat_remains_active(self):
        useful = self.file("useful-input")
        self.file("build-intermediate")
        following = LEDGER.new_ledger(self.project, self.task_id, artifact_root=self.artifact_base)
        following_root = Path(following["task_root"])
        LEDGER.acquire_path(following, self.project, "useful-input", str(following_root / useful.name), "selected continuation fixture", scope="inputs")
        copied = ARTIFACTS.copy_run_inputs(self.project, self.task_root, following_root, [useful.name])
        LEDGER.seal_path(following, self.project, "useful-input")
        self.assertEqual(copied[0]["sha256"], ARTIFACTS._file_sha256(useful))
        self.assertEqual((following_root / useful.name).read_bytes(), useful.read_bytes())
        self.assertFalse((following_root / "build-intermediate.txt").exists())
        result = self.audit([self.decision("useful-input"), self.decision("build-intermediate")], apply=True)
        self.assertTrue(result["root_removed"])
        self.assertFalse(Path(self.task_root).exists())
        self.assertEqual((following_root / useful.name).read_text(), "completed test output")
        following_path = following_root / LEDGER.LEDGER_NAME
        LEDGER.acquire_path(following, self.project, "live", str(following_root / "live.txt"), "active follow-up test")
        (following_root / "live.txt").write_text("test still running")
        LEDGER.seal_path(following, self.project, "live")
        LEDGER.save_ledger(following_path, following)
        active_readback = {**self.readback, "run_id": following["run_id"], "state": "active"}
        protected = AUDIT.audit_ledger(self.project, str(following_root), active_readback, [self.decision("live")], apply=True)
        self.assertEqual(protected["resources"][0]["action"], "keep")
        self.assertEqual((following_root / "live.txt").read_text(), "test still running")
        for resource in following["resources"]:
            digest = ARTIFACTS._file_sha256(Path(resource["path"]))
            LEDGER.record_durable_readback(following, resource["id"], digest)
            LEDGER.record_consumer_readback(following, resource["id"], self.task_id, digest)
        LEDGER.save_ledger(following_path, following)
        completed = {**active_readback, "state": "complete", "observed_at": time.time()}
        final = AUDIT.audit_ledger(self.project, str(following_root), completed, [self.decision("useful-input"), self.decision("live")], apply=True)
        self.assertTrue(final["root_removed"])
        self.assertFalse(following_root.exists())

    def test_same_chat_other_run_or_missing_run_readback_cannot_delete_active_run(self):
        target = self.file("live")
        wrong_run = {**self.readback, "run_id": "b" * 32}
        missing_run = {key: value for key, value in self.readback.items() if key != "run_id"}
        for readback in (wrong_run, missing_run):
            with self.subTest(readback=readback), self.assertRaises(ValueError):
                AUDIT.audit_ledger(self.project, self.task_root, readback, [self.decision("live")], apply=True)
            self.assertTrue(target.exists())

    def test_review_reuse_and_live_user_files_survive_beside_disposable_work(self):
        disposable = self.file("disposable", scope="disposable")
        protected = [self.file(name, scope=name) for name in ("review-image", "reusable-simulation", "active-preview")]
        decisions = [self.decision("disposable")]
        for name, flag in (("review-image", "needed_for_review"), ("reusable-simulation", "needed_for_reuse"), ("active-preview", "active_use")):
            decisions.append(self.decision(name, disposition="keep", reason=flag, **{flag: True}))
        result = self.audit(decisions, apply=True)
        self.assertFalse(disposable.exists())
        self.assertTrue(all(path.read_text() == "completed test output" for path in protected))
        self.assertEqual(sum(item["action"] == "keep" for item in result["resources"]), 3)
        self.assertFalse(result["root_removed"])

    def test_active_paused_failed_review_and_unknown_tasks_are_not_cleaned(self):
        target = self.file("live")
        for state in ("active", "paused", "failed", "review", "unknown"):
            with self.subTest(state=state):
                self.readback["state"] = state
                saved = self.ledger_path.read_bytes()
                result = self.audit([self.decision("live")], apply=True)
                self.assertEqual(result["resources"][0]["action"], "keep")
                self.assertEqual(self.ledger_path.read_bytes(), saved)
                self.assertTrue(target.exists())

    def test_stale_or_wrong_task_evidence_cannot_release_files(self):
        target = self.file("output")
        for changes in ({"task_id": "another-task"}, {"observed_at": time.time() - 121}, {"observed_at": time.time() + 3600}, {"observed_at": float("nan")}, {"state": "idle"}):
            with self.subTest(changes=changes):
                readback = {**self.readback, **changes}
                with self.assertRaises(ValueError):
                    AUDIT.audit_ledger(self.project, self.task_root, readback, [self.decision("output")], apply=True)
                self.assertTrue(target.exists())

    def test_release_decisions_cannot_override_review_reuse_active_or_unfinished(self):
        target = self.file("output")
        for flag in ("needed_for_review", "needed_for_reuse", "active_use", "result_known"):
            with self.subTest(flag=flag):
                with self.assertRaises(ValueError):
                    self.audit([self.decision("output", **{flag: flag != "result_known"})], apply=True)
                self.assertTrue(target.exists())

    def test_missing_purpose_and_dry_run_preserve_files(self):
        target = self.file("unknown")
        result = self.audit([], apply=True)
        self.assertEqual(result["status"], "pending")
        self.assertTrue(target.exists())
        before = self.ledger_path.read_bytes()
        result = self.audit([self.decision("unknown")])
        self.assertEqual(result["resources"][0]["action"], "release_candidate")
        self.assertEqual(self.ledger_path.read_bytes(), before)
        self.assertTrue(target.exists())

    def test_changed_file_identity_and_unknown_root_files_survive(self):
        target = self.file("changed")
        target.write_text("user changed these bytes", encoding="utf-8")
        result = self.audit([self.decision("changed")], apply=True)
        self.assertEqual(result["status"], "pending")
        self.assertEqual(target.read_text(), "user changed these bytes")
        other = self.file("independent", scope="other")
        unknown = self.ledger_path.parent / "unrecorded-document.txt"
        unknown.write_text("preserve unknown content")
        result = self.audit([self.decision("independent")], apply=True)
        self.assertFalse(other.exists())
        self.assertEqual(unknown.read_text(), "preserve unknown content")
        self.assertFalse(result["root_removed"])

    def test_unknown_files_block_finalization_even_after_known_files_close(self):
        target = self.file("output")
        unknown = self.ledger_path.parent / "review-document.txt"
        unknown.write_text("user review")
        result = self.audit([self.decision("output")], apply=True)
        self.assertFalse(target.exists())
        self.assertFalse(result["root_removed"])
        self.assertIn("unknown files", result["finalization_reason"])
        self.assertEqual(unknown.read_text(), "user review")

    def test_consumer_barrier_and_busy_ledger_prevent_cleanup(self):
        target = self.file("downstream")
        ledger = LEDGER.load_ledger(self.ledger_path)
        ledger["resources"][0]["consumers"][LEDGER._task_key("consumer")] = {"role": "downstream", "readback_digest": None}
        LEDGER.save_ledger(self.ledger_path, ledger)
        result = self.audit([self.decision("downstream")], apply=True)
        self.assertEqual(result["status"], "pending")
        self.assertTrue(target.exists())
        with LEDGER.ledger_lock(self.ledger_path):
            with self.assertRaises(RuntimeError):
                self.audit([self.decision("downstream")], apply=True)
        self.assertTrue(target.exists())

    def test_bounded_inspection_preserves_unknown_roots_and_retained_cache(self):
        target = self.file("output")
        unknown = self.project / "Cache" / "tmp-old-unknown"
        unknown.mkdir(parents=True)
        retained = self.project / "Cache" / "remote-review"
        retained.mkdir()
        (retained / "image.png").write_bytes(b"user image")
        result = AUDIT.inspect_cache(self.project, artifact_root=self.artifact_base)
        self.assertEqual(len(result["roots"]), 2)
        self.assertTrue(any(item.get("action") == "preserve_unknown" for item in result["roots"]))
        self.assertTrue(target.exists())
        self.assertTrue((retained / "image.png").exists())
        self.assertTrue(AUDIT.inspect_cache(self.project, artifact_root=self.artifact_base, limit=1)["limit_reached"])
        with self.assertRaises(ValueError):
            AUDIT.inspect_cache(self.project, artifact_root=self.artifact_base, limit=65)

    def test_legacy_cache_ledgers_are_readable_but_apply_preserves_all_bytes(self):
        legacy = copy.deepcopy(self.ledger)
        legacy["schema_version"] = LEDGER.LEGACY_SCHEMA_VERSION
        legacy["task_root"] = "Cache/temp-legacy"
        legacy_root = self.project / legacy["task_root"]
        legacy_root.mkdir(parents=True)
        legacy["binding"] = {"project_fingerprint": LEDGER._fingerprint(self.project.resolve()), "cache_root_identity": LEDGER._binding_identity(self.project / "Cache"), "task_root_identity": LEDGER._binding_identity(legacy_root)}
        marker = legacy_root / LEDGER.MARKER_NAME
        marker.write_text(json.dumps(LEDGER._marker_payload(legacy)), encoding="utf-8")
        legacy["binding"]["marker_identity"] = LEDGER._stat_identity(marker.lstat())
        ledger_path = legacy_root / LEDGER.LEDGER_NAME
        ledger_path.write_text(json.dumps(legacy), encoding="utf-8")
        retained = legacy_root / "recoverable-input.bin"
        retained.write_bytes(b"legacy bytes stay with original owner")
        before = ledger_path.read_bytes()
        LEDGER.load_ledger(ledger_path)
        inspected = AUDIT.inspect_cache(self.project, artifact_root=self.artifact_base)
        self.assertTrue(any(item.get("read_only") and item["task_root"] == legacy["task_root"] for item in inspected["roots"]))
        result = AUDIT.audit_ledger(self.project, legacy["task_root"], self.readback, [], apply=True)
        self.assertEqual(result["status"], "pending")
        self.assertFalse(result["applied"])
        self.assertIn("original owner", result["finalization_reason"])
        self.assertEqual(ledger_path.read_bytes(), before)
        self.assertEqual(retained.read_bytes(), b"legacy bytes stay with original owner")
        self.assertFalse(ledger_path.with_name(f"{LEDGER.LEDGER_NAME}.lock").exists())
        with self.assertRaisesRegex(ValueError, "read-only"):
            LEDGER.save_ledger(ledger_path, legacy)

    def test_inspection_and_release_never_traverse_symlink_roots(self):
        target = self.file("output")
        linked = self.project / "Cache" / "temp-linked"
        linked.parent.mkdir(exist_ok=True)
        try:
            linked.symlink_to(self.ledger_path.parent, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks unavailable")
        result = AUDIT.inspect_cache(self.project, artifact_root=self.artifact_base)
        self.assertTrue(any(item.get("action") == "preserve_unknown" and item["task_root"] == "Cache/temp-linked" for item in result["roots"]))
        with self.assertRaises(ValueError):
            AUDIT.audit_ledger(self.project, "Cache/temp-linked", self.readback, [self.decision("output")], apply=True)
        self.assertTrue(target.exists())

    def test_runtime_actions_require_owning_tool_and_identity_bound_absence(self):
        scratch = self.ledger_path.parent
        neighbor = scratch.parent / "user-notes.txt"
        neighbor.write_bytes(b"keep this file")
        page = self.file("preview-input")
        digest = ARTIFACTS._file_sha256(page)
        program = "import pathlib, sys\nprint(pathlib.Path(sys.argv[1]).read_text(), flush=True)\nsys.stdin.readline()"
        command = [sys.executable, "-B", "-c", program, page.name]
        decisions = [self.decision("preview-input"), self.decision("preview")]
        with subprocess.Popen(command, cwd=scratch, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **hidden_process_options()) as child:
            try:
                start_identity = CACHE._process_identity(child.pid)
                self.assertNotIn(start_identity, (None, "unverified"))
                identity = {"pid": child.pid, "start_time": start_identity, "executable": sys.executable, "cwd": str(scratch)}
                LEDGER.acquire_runtime(self.ledger, "preview", "process", identity, "temporary preview of test output")
                LEDGER.record_durable_readback(self.ledger, "preview", digest)
                LEDGER.record_consumer_readback(self.ledger, "preview", self.task_id, digest)
                LEDGER.save_ledger(self.ledger_path, self.ledger)

                result = self.audit(decisions, apply=True)
                action, backing_file = result["resources"]
                self.assertEqual(action["action"], "owner_action_required")
                self.assertEqual(action["identity"]["start_time"], start_identity)
                self.assertEqual(action["identity"]["pid"], child.pid)
                self.assertEqual(backing_file["action"], "pending")
                invalid = self.audit(decisions, apply=True, runtime_receipts={"preview": {"outcome": "PASS"}})
                self.assertEqual(invalid["status"], "pending")
                self.assertEqual(ARTIFACTS._file_sha256(page), digest)
                self.assertIsNone(child.poll())

                output, error = child.communicate(input="close\n", timeout=10)
                self.assertEqual(child.returncode, 0, error)
                self.assertEqual(output.rstrip(), page.read_text(encoding="utf-8"))
                self.assertIsNone(CACHE._process_identity(child.pid))
            finally:
                if child.poll() is None:
                    child.kill()
                    child.communicate(timeout=10)
        receipt = {key: action[key] for key in ("ledger_id", "identity_digest", "release_token")}
        receipt.update(resource_id="preview", kind="process", method="graceful", outcome="PASS", observed="exact_handle_absent", owner_tool="subprocess.Popen")
        completed = self.audit(decisions, apply=True, runtime_receipts={"preview": receipt})
        self.assertEqual(completed["status"], "complete")
        self.assertTrue(completed["root_removed"])
        self.assertFalse(scratch.exists())
        self.assertEqual(neighbor.read_bytes(), b"keep this file")


if __name__ == "__main__":
    unittest.main()
