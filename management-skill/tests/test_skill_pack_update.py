"""Exercise the grouped updater with a real installation and local release archives."""

import io
import json
import os
import sys
import zipfile
from datetime import date
from pathlib import Path
from unittest import mock

from test_project_cache_artifact_policy import ProjectCacheTestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import skill_pack_update as updates


class SkillPackUpdateTests(ProjectCacheTestCase):
    def setUp(self):
        self.root = self.fixture_root / "skills"
        self.files = {name + "/SKILL.md": name.encode() for name in updates.SKILLS}
        self.files["plugin.json"] = json.dumps({"name": updates.PACK, "version": "1.0.0"}).encode()
        self.files[updates.SCRIPT] = b"updater"
        self.files["management-skill/scripts/install_skill_pack.py"] = b"installer"
        self.files["code-skill/scripts/hidden_process.py"] = b"platform"
        package = updates.installer.package_files(self.archive(), updates.PACK)
        self.group = updates.installer.apply_pack(self.root, updates.PACK, package)
        self.entry = self.group / "code-skill/SKILL.md"
        remote = mock.patch.object(updates, "published_files", side_effect=self.release)
        self.remote = remote.start()
        self.addCleanup(remote.stop)

    def archive(self):
        buffer = io.BytesIO()
        prefix = f"source/plugins/{updates.PACK}/"
        with zipfile.ZipFile(buffer, "w") as package:
            for path, contents in self.files.items():
                package.writestr(prefix + ("" if path == "plugin.json" else "skills/") + path, contents)
        return buffer.getvalue()

    def release(self):
        return {name: updates.git_blob(contents) for name, contents in self.files.items()}

    def test_first_use_after_install_shares_the_daily_claim(self):
        for skill in updates.SKILLS:
            entry = Path(__file__).resolve().parents[2] / skill / "SKILL.md"
            self.assertIn('skill_pack_update.py" use', entry.read_text(encoding="utf-8"))
        package = updates.installer.package_files(self.archive(), updates.PACK)
        updates.installer.record_installation(self.group, updates.PACK, package)
        self.files["code-skill/SKILL.md"] = b"next release"
        with mock.patch.object(updates, "GROUP", self.group), mock.patch.dict(os.environ, QIN_SKILLS_OFFLINE="0"):
            updates.on_use()
            with mock.patch.object(updates, "__file__", str(self.group / updates.SCRIPT)):
                updates.on_use()
                self.remote.assert_not_called()
                with mock.patch.object(updates, "date") as calendar, mock.patch.object(updates.installer, "fetch_pack", return_value=self.archive()) as fetch:
                    calendar.today.return_value = date(2099, 1, 2)
                    with mock.patch.dict(os.environ, QIN_SKILLS_OFFLINE="1"):
                        updates.on_use()
                    self.remote.assert_not_called()
                    with mock.patch("builtins.print") as output:
                        updates.on_use()
                        updates.on_use()
                    output.assert_called_once_with("updated")
                    fetch.assert_called_once_with(updates.PACK)
                    self.assertEqual(self.entry.read_bytes(), b"next release")
                    calendar.today.return_value = date(2099, 1, 3)
                    updates.on_use()
                    updates.on_use()
                    self.assertEqual(fetch.call_count, 1)
                    self.assertEqual(self.remote.call_count, 2)

    def test_daily_update(self):
        self.assertEqual(updates.check_daily(self.group, date(2026, 1, 1)), "current")
        cache = self.group / "Cache" / "user-data"
        cache.write_bytes(b"keep")
        self.files["code-skill/SKILL.md"] = b"same version, different bytes"
        with mock.patch.object(updates.installer, "fetch_pack", return_value=self.archive()) as download:
            updates.check_daily(self.group, date(2026, 1, 1))
            download.assert_not_called()
            self.assertEqual(updates.check_daily(self.group, date(2026, 1, 2)), "updated")
            download.assert_called_once_with(updates.PACK)
        self.assertEqual(self.remote.call_count, 2)
        self.assertEqual(self.entry.read_bytes(), self.files["code-skill/SKILL.md"])
        self.assertEqual(cache.read_bytes(), b"keep")
        self.assertEqual(updates.last_check(self.group)["result"], "updated")
        updates.installer.apply_pack(self.root, updates.PACK, None)
        self.assertEqual(updates.check_daily(self.group, date(2026, 1, 3)), "absent")
        self.assertEqual(self.remote.call_count, 2)
        self.assertFalse(self.entry.exists())

    def test_unverified_locals_and_late_edits_are_preserved(self):
        self.entry.write_bytes(b"my change")
        with self.assertRaisesRegex(ValueError, "Local"):
            updates.check_daily(self.group, date(2026, 2, 1))
        self.assertEqual(self.entry.read_bytes(), b"my change")
        self.entry.write_bytes(self.files["code-skill/SKILL.md"])
        updates.check_daily(self.group, date(2026, 2, 2))
        self.files["code-skill/SKILL.md"] = b"incoming"

        def late_change(pack):
            self.entry.write_bytes(b"during download")
            return self.archive()

        with mock.patch.object(updates.installer, "fetch_pack", side_effect=late_change):
            with self.assertRaisesRegex(ValueError, "changed"):
                updates.check_daily(self.group, date(2026, 2, 3))
        self.assertEqual(self.entry.read_bytes(), b"during download")
        self.assertEqual(list(self.root.iterdir()), [self.group])

    def test_offline_and_mismatched_archive_are_recoverable(self):
        old = self.entry.read_bytes()
        before = self.archive()
        updates.check_daily(self.group, date(2026, 3, 1))
        self.files["code-skill/SKILL.md"] = b"next"
        with mock.patch.object(updates, "published_files", side_effect=OSError("offline")) as remote:
            with self.assertRaises(OSError):
                updates.check_daily(self.group, date(2026, 3, 2))
            updates.check_daily(self.group, date(2026, 3, 2))
            remote.assert_called_once()
        self.assertIn("offline", updates.last_check(self.group)["result"])
        with mock.patch.object(updates.installer, "fetch_pack", side_effect=[before, self.archive()]):
            with self.assertRaisesRegex(ValueError, "archive"):
                updates.check_daily(self.group, date(2026, 3, 3))
            self.assertEqual(self.entry.read_bytes(), old)
            self.assertEqual(updates.check_daily(self.group, date(2026, 3, 4)), "updated")

    def test_incomplete_tree_is_rejected_before_download(self):
        manifest = {"tree": [{"type": "blob", "path": f"plugins/{updates.PACK}/plugin.json", "sha": "0" * 40}]}
        for truncated in (True, False):
            with self.subTest(truncated=truncated):
                data = json.dumps(dict(manifest, truncated=truncated)).encode()
                with self.assertRaises(ValueError):
                    updates.parse_tree(data)

    def test_legacy_removal_preserves_other_hooks_and_rejects_conflicts(self):
        home = self.fixture_root / "Codex home"
        home.mkdir()
        path = home / "hooks.json"
        other = {"matcher": "startup|resume", "hooks": [{"type": "command", "command": "other"}]}
        original = {"hooks": {"SessionStart": [other], "Stop": []}}
        added = json.dumps({"hooks": {"SessionStart": [other, updates.grouped_hook()], "Stop": []}}).encode()
        path.write_bytes(added)
        self.assertTrue(updates.legacy_hook_registered(home))
        self.assertEqual(path.read_bytes(), added)
        self.assertFalse(updates.legacy_hook_registered(home, remove=True))
        self.assertFalse(updates.legacy_hook_registered(home))
        self.assertEqual(json.loads(path.read_bytes()), original)
        altered = added.replace(b"startup|resume", b"startup")
        path.write_bytes(altered)
        with self.assertRaises(ValueError):
            updates.legacy_hook_registered(home, remove=True)
        self.assertEqual(path.read_bytes(), altered)
        self.remote.assert_not_called()

    def test_session_commands_leave_first_use_unclaimed(self):
        with mock.patch.object(updates, "GROUP", self.group), mock.patch.dict(os.environ, CODEX_HOME=str(self.fixture_root)):
            for source in ("startup", "resume", "compact"):
                event = json.dumps({"hook_event_name": "SessionStart", "source": source})
                with mock.patch.object(sys, "argv", ["updater", "session"]), mock.patch.object(sys, "stdin", io.StringIO(event)):
                    updates.main()
            with mock.patch.object(sys, "argv", ["updater", "enable"]), mock.patch.object(sys, "stderr", io.StringIO()):
                with self.assertRaises(SystemExit):
                    updates.main()
        self.assertFalse((self.fixture_root / "hooks.json").exists())
        self.assertFalse(updates.state_path(self.group).exists())
        self.remote.assert_not_called()

    def test_overlapping_uses_claim_one_check(self):
        def overlapping_use():
            self.assertEqual(updates.last_check(self.group)["result"], "started")
            updates.on_use()
            return self.release()

        self.remote.side_effect = overlapping_use
        with mock.patch.object(updates, "GROUP", self.group), mock.patch.object(updates, "__file__", str(self.group / updates.SCRIPT)):
            with mock.patch.dict(os.environ, QIN_SKILLS_OFFLINE="0"):
                updates.on_use()
                updates.on_use()
        self.assertEqual(updates.last_check(self.group)["result"], "current")
        self.remote.assert_called_once()
