"""Exercise the grouped updater with a real installation and local release archives."""

import io
import json
import os
import re
import runpy
import sys
import zipfile
from datetime import date
from pathlib import Path, PurePosixPath
from unittest import mock

from test_project_cache_artifact_policy import ProjectCacheTestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import skill_pack_update as updates


class SkillPackUpdateTests(ProjectCacheTestCase):
    short_fixture = True

    def setUp(self):
        self.root = self.fixture_root / "skills"
        self.files = {name + "/SKILL.md": name.encode() for name in updates.SKILLS}
        self.files["plugin.json"] = json.dumps({"name": updates.PACK, "version": "1.0.0"}).encode()
        self.files[updates.SCRIPT] = b"updater"
        self.files["management-skill/scripts/install_skill_pack.py"] = b"installer"
        self.files["code-skill/scripts/hidden_process.py"] = b"platform"
        self.files["code-skill/scripts/skill_host.py"] = b"host"
        package = updates.installer.package_files(self.archive(), updates.PACK)
        self.group = updates.installer.apply_pack(self.root, updates.PACK, package)
        self.entry = self.group / "code-skill/SKILL.md"
        remote = mock.patch.object(updates, "published_files", side_effect=self.release)
        self.remote = remote.start()
        self.addCleanup(remote.stop)

    def archive(self, commit=""):
        buffer = io.BytesIO()
        prefix = f"source/plugins/{updates.PACK}/"
        with zipfile.ZipFile(buffer, "w") as package:
            package.comment = commit.encode("ascii")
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

    def test_claude_layout_keeps_the_same_bytes_and_updates_in_place(self):
        root = self.fixture_root / "claude" / "skills"
        package = updates.installer.package_files(self.archive(), updates.PACK)
        group = updates.installer.apply_pack(root, updates.PACK, updates.installer.layout_files(package, "plugin"))
        updates.installer.record_installation(group, updates.PACK, package)
        entry = group / "skills" / "code-skill" / "SKILL.md"
        self.assertEqual(json.loads((group / ".claude-plugin" / "plugin.json").read_bytes()), {"name": updates.PACK, "version": "1.0.0"})
        self.assertEqual(entry.read_bytes(), self.entry.read_bytes())
        self.assertFalse((group / "code-skill").exists())
        self.assertEqual((updates.installer.group_layout(group), updates.installer.group_layout(self.group)), ("plugin", "flat"))
        self.assertEqual(updates.inventory(group), updates.inventory(self.group))
        with mock.patch.object(updates, "__file__", str(group / "skills" / updates.SCRIPT)), mock.patch.object(updates.installer, "skills_root", return_value=root):
            self.assertEqual(updates.owned_group(), group)
        self.assertEqual(updates.check_daily(group, date(2026, 4, 1)), "current")
        cache = group / "Cache" / "user-data"
        cache.write_bytes(b"keep")
        self.files["code-skill/SKILL.md"] = b"next release"
        with mock.patch.object(updates.installer, "fetch_pack", return_value=self.archive()):
            self.assertEqual(updates.check_daily(group, date(2026, 4, 2)), "updated")
        self.assertEqual(entry.read_bytes(), b"next release")
        self.assertEqual(updates.installer.group_layout(group), "plugin")
        self.assertEqual(updates.inventory(group), self.release())
        self.assertEqual(cache.read_bytes(), b"keep")

    def test_gemini_registry_lists_the_shared_group_once_and_keeps_other_entries(self):
        registry = self.fixture_root / ".gemini" / "config" / "skills.json"
        other = {"path": "~/.agents/skills/another-pack"}
        register = updates.installer.register_group
        with mock.patch.object(Path, "home", return_value=self.fixture_root):
            self.assertTrue(register(registry, self.group))
            self.assertEqual(json.loads(registry.read_bytes()), {"entries": [{"path": "~/skills/" + updates.PACK}]})
            registry.write_text(json.dumps({"entries": [other, {"path": str(self.group)}], "note": "kept"}), encoding="utf-8")
            self.assertFalse(register(registry, self.group))
            self.assertTrue(register(registry, self.group, remove=True))
            self.assertFalse(register(registry, self.group, remove=True))
            self.assertEqual(json.loads(registry.read_bytes()), {"entries": [other], "note": "kept"})
            registry.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Review the Skill registry"):
                register(registry, self.group)
        self.assertEqual(registry.read_text(encoding="utf-8"), "[]")
        self.assertEqual([path.name for path in registry.parent.iterdir()], ["skills.json"])

    def test_installer_command_places_the_same_pack_for_each_host(self):
        home = self.fixture_root / "home"
        home.mkdir()
        registry = home / ".gemini" / "config" / "skills.json"
        unset = {"CODEX_HOME": "", "CLAUDE_CONFIG_DIR": "", "GEMINI_CLI_HOME": "", "QIN_SKILL_HOST": ""}
        shared = ".agents/skills/" + updates.PACK
        cases = (("codex", shared, ""), ("claude", ".claude/skills/" + updates.PACK, "skills/"), ("gemini", shared, ""))
        for host, group, skills in cases:
            with self.subTest(host=host), mock.patch.object(Path, "home", return_value=home), mock.patch.dict(os.environ, unset), mock.patch("builtins.print"), \
                    mock.patch.object(updates.installer, "fetch_pack", return_value=self.archive()):
                with mock.patch.object(sys, "argv", ["installer", "install", updates.PACK, "--host", host]):
                    updates.installer.main()
                installed = home / group
                self.assertEqual(updates.inventory(installed), self.release())
                self.assertEqual((installed / skills / "code-skill" / "SKILL.md").read_bytes(), b"code-skill")
                self.assertEqual((installed / ".claude-plugin").exists(), host == "claude")
                self.assertEqual(updates.last_check(installed)["result"], "current")
                listed = json.loads(registry.read_bytes())["entries"] if registry.exists() else None
                self.assertEqual(listed, [{"path": "~/" + shared}] if host == "gemini" else None)
                with mock.patch.object(sys, "argv", ["installer", "uninstall", updates.PACK, "--host", host]):
                    updates.installer.main()
                self.assertEqual([path.name for path in installed.iterdir()], ["Cache"])
                self.assertEqual(json.loads(registry.read_bytes())["entries"] if registry.exists() else None, [] if host == "gemini" else None)

    def test_this_pack_never_names_or_installs_another_skill_pack(self):
        root = Path(__file__).resolve().parents[2]
        self.assertEqual(updates.installer.PACKS, (updates.PACK,))
        other = re.compile(r"\bqin-(?!codex-skills\b)[a-z0-9]+(?:-[a-z0-9]+)*-skills\b")
        found = []
        for skill in updates.SKILLS:
            for path in sorted((root / skill).rglob("*")):
                if path.suffix in {".md", ".py", ".json", ".yaml", ".txt"} and "Cache" not in path.relative_to(root).parts:
                    found.extend(f"{path.relative_to(root)}: {name}" for name in other.findall(path.read_text(encoding="utf-8")))
        self.assertEqual(found, [])

    def test_installed_claude_command_keeps_codex_and_honors_explicit_targets(self):
        home = self.fixture_root / "home"
        claude_home = home / "custom Claude"
        installer = updates.installer
        env = {"QIN_SKILL_HOST": "codex", "CLAUDE_CONFIG_DIR": str(claude_home), "CODEX_HOME": "", "GEMINI_CLI": "1", "CLAUDECODE": ""}
        with mock.patch.object(Path, "home", return_value=home), mock.patch.dict(os.environ, env), mock.patch("builtins.print"), \
                mock.patch.object(installer, "fetch_pack", side_effect=lambda pack: self.archive()):
            for host in ("codex", "claude"):
                with mock.patch.object(sys, "argv", ["installer", "install", updates.PACK, "--host", host]):
                    installer.main()
            codex = installer.skills_root("codex") / updates.PACK
            claude = installer.skills_root("claude") / updates.PACK
            original = self.release()
            script = claude / "skills" / "management-skill" / "scripts" / "install_skill_pack.py"
            with mock.patch.object(installer, "__file__", str(script)):
                self.assertEqual(installer.detect_host(), "codex")
                os.environ["QIN_SKILL_HOST"] = ""
                self.files["code-skill/SKILL.md"] = b"new version"
                with mock.patch.object(sys, "argv", [str(script), "update", updates.PACK]):
                    installer.main()
                self.assertEqual(updates.inventory(claude), self.release())
                self.assertEqual(updates.inventory(codex), original)
                os.environ["GEMINI_CLI"] = ""
                with mock.patch.object(sys, "argv", [str(script), "uninstall", updates.PACK]):
                    installer.main()
            self.assertEqual(updates.inventory(codex), original)
            self.assertEqual(list(claude.iterdir()), [claude / "Cache"])

    def test_linked_installer_selects_the_invoking_home(self):
        link = self.fixture_root / "claude" / "installer.py"
        link.parent.mkdir()
        try:
            link.symlink_to(updates.installer.__file__)
        except OSError as error:
            self.skipTest(str(error))
        with mock.patch.object(updates.installer, "__file__", str(link)):
            self.assertEqual(updates.installer.detect_host({"CLAUDE_CONFIG_DIR": str(link.parent)}), "claude")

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
        previous = added.replace(updates.PACK.encode(), updates.installer.LEGACY.encode())
        path.write_bytes(previous)
        self.assertTrue(updates.legacy_hook_registered(home))
        self.assertFalse(updates.legacy_hook_registered(home, remove=True))
        self.assertEqual(json.loads(path.read_bytes()), original)
        altered = previous.replace(b"startup|resume", b"startup")
        path.write_bytes(altered)
        with self.assertRaises(ValueError):
            updates.legacy_hook_registered(home, remove=True)
        self.assertEqual(path.read_bytes(), altered)
        self.remote.assert_not_called()

    def isolated_home(self):
        home = (self.fixture_root / "shared home").resolve()
        home.mkdir()
        scope = mock.patch.dict(os.environ, HOME=str(home), USERPROFILE=str(home), CODEX_HOME="",
                                CLAUDE_CONFIG_DIR="", GEMINI_CLI_HOME="", QIN_SKILLS_OFFLINE="0")
        scope.start()
        self.addCleanup(scope.stop)
        self.assertEqual(Path.home().resolve(), home)
        installer = updates.installer
        return (installer.skills_root("codex") / updates.PACK, installer.skills_root("claude") / updates.PACK,
                installer.host_home("gemini") / "config/skills.json")

    def command(self, *arguments):
        with mock.patch.object(sys, "argv", ["installer", *arguments]), mock.patch("builtins.print"), \
                mock.patch.object(updates.installer, "fetch_pack", return_value=self.archive()) as fetch:
            updates.installer.main()
        if arguments[0] == "uninstall":
            fetch.assert_not_called()
        else:
            fetch.assert_called_once_with(updates.PACK)

    def previous_group(self, group, layout):
        installer = updates.installer
        package = installer.package_files(self.archive(), updates.PACK)
        package[PurePosixPath("plugin.json")] = (json.dumps({"name": installer.LEGACY, "version": "1.7.4"}).encode(), 0)
        old = group.with_name(installer.LEGACY)
        for path, (contents, _) in installer.layout_files(package, layout).items():
            target = old / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(contents)
        installer.record_installation(old, installer.LEGACY, package)
        (old / "Cache/keep").write_bytes(layout.encode())
        return old

    def test_single_install_shares_payload_across_all_hosts_and_preserves_neighbors(self):
        group, shell, registry = self.isolated_home()
        registry.parent.mkdir(parents=True)
        registry.write_text(json.dumps({"entries": [{"path": "~/other"}], "keep": 1}))
        self.command("install")
        linked = shell / "skills"
        self.assertTrue(linked.samefile(group))
        self.assertTrue(updates.installer.shared_link(shell, group))
        for name in updates.SKILLS:
            self.assertTrue((linked / name / "SKILL.md").samefile(group / name / "SKILL.md"))
        self.assertEqual(updates.sync_targets(self.release())[1], {h: "current" for h in updates.installer.HOSTS})
        registry_bytes = registry.read_bytes()
        (group / "Cache/retain").write_bytes(b"keep")
        self.command("install", updates.PACK)
        self.assertEqual(registry_bytes, registry.read_bytes())
        self.files["code-skill/SKILL.md"] = b"new"
        commit = "c" * 40
        with mock.patch.object(updates.installer, "fetch_pack", return_value=self.archive(commit)), \
                mock.patch.object(updates.installer, "apply_pack", wraps=updates.installer.apply_pack) as write:
            self.assertEqual(set(updates.sync_release(commit)["hosts"].values()), {"updated"})
            self.assertEqual(write.call_count, 1)
        self.assertEqual((linked / "code-skill/SKILL.md").read_bytes(), b"new")
        self.command("uninstall")
        self.assertFalse(linked.is_symlink())
        self.assertEqual((group / "Cache/retain").read_bytes(), b"keep")
        self.assertEqual(json.loads(registry.read_bytes()), {"entries": [{"path": "~/other"}], "keep": 1})
        self.command("install")
        self.assertTrue(linked.samefile(group))

    def test_resolved_import_keeps_the_linked_client_and_shared_daily_record(self):
        group, shell, _ = self.isolated_home()
        root = Path(__file__).resolve().parents[2]
        helper = "code-skill/scripts/skill_host.py"
        self.files[helper] = (root / helper).read_bytes()
        self.command("install")
        entry = shell / "skills" / updates.SCRIPT
        with mock.patch.object(sys, "argv", [str(entry)]), mock.patch.object(updates, "__file__", str(entry)):
            current = runpy.run_path(str(group / helper))["current_host"]
            self.assertEqual(current({"GEMINI_CLI": "1"}), "claude")
            self.assertEqual(current({"QIN_SKILL_HOST": "gemini"}), "gemini")
            self.assertEqual(updates.owned_group(), group)
            updates.on_use()
            self.remote.assert_not_called()

    def test_upgrade_from_both_legacy_layouts_preserves_cache_and_rules(self):
        group, shell, registry = self.isolated_home()
        old = self.previous_group(group, "flat")
        old_shell = self.previous_group(shell, "plugin")
        rules = updates.installer.host_home("claude") / "CLAUDE.md"
        legacy = updates.installer.LEGACY
        custom = f"user text about {legacy}\n"
        rules.write_text(custom + f"<!-- {legacy} routing -->\n{legacy}\n<!-- /{legacy} routing -->\n")
        registry.parent.mkdir(parents=True)
        registry.write_text(json.dumps({"entries": [{"path": str(old), "label": "keep"}, {"path": str(group)}]}))
        self.command("update", legacy)
        self.assertFalse(old.exists() or old_shell.exists())
        self.assertTrue((shell / "skills").samefile(group))
        self.assertEqual((group / "Cache/keep").read_bytes(), b"flat")
        self.assertEqual((shell / "Cache/keep").read_bytes(), b"plugin")
        self.assertEqual(json.loads(registry.read_bytes())["entries"],
                         [{"path": "~/.agents/skills/" + updates.PACK, "label": "keep"}])
        self.assertTrue(rules.read_text().startswith(custom))
        self.assertEqual(rules.read_text().count(updates.PACK), 3)
        self.assertEqual(updates.last_check(group)["result"], "current")
        self.command("update")
        self.assertEqual((shell / "Cache/keep").read_bytes(), b"plugin")

        self.command("uninstall")
        self.assertEqual(rules.read_text().strip(), custom.strip())

    def test_resume_interrupted_registration_and_reject_concurrent_migration(self):
        group, shell, registry = self.isolated_home()
        installer = updates.installer
        old = self.previous_group(group, "flat")
        with mock.patch.object(installer, "install_link", side_effect=OSError("busy")), \
                mock.patch.object(sys, "stderr"), self.assertRaises(SystemExit):
            self.command("install")
        self.assertTrue(old.exists())
        self.assertFalse(registry.exists())
        lock = group.parent / f".{updates.PACK}.setup-lock"
        lock.mkdir()
        with mock.patch.object(sys, "stderr"), self.assertRaises(SystemExit):
            self.command("update")
        self.assertTrue(old.exists())
        lock.rmdir()
        self.command("update")
        self.assertTrue(installer.shared_link(shell, group))
        self.assertFalse(old.exists())
        self.assertEqual((group / "Cache/keep").read_bytes(), b"flat")

    def test_migration_refuses_edited_plugin_and_foreign_link_before_writing(self):
        group, shell, registry = self.isolated_home()
        old = self.previous_group(group, "flat")
        old_shell = self.previous_group(shell, "plugin")
        local = old_shell / "skills/code-skill/SKILL.md"
        local.write_bytes(b"my changes")
        with mock.patch.object(sys, "stderr"), self.assertRaises(SystemExit):
            self.command("update")
        self.assertEqual(local.read_bytes(), b"my changes")
        self.assertTrue(old.is_dir())
        self.assertFalse(group.exists() or registry.exists())
        local.write_bytes(self.files["code-skill/SKILL.md"])
        shell.mkdir()
        (shell / "notes.md").write_bytes(b"private")
        with mock.patch.object(sys, "stderr"), self.assertRaises(SystemExit):
            self.command("install")
        self.assertEqual((shell / "notes.md").read_bytes(), b"private")
        self.assertFalse(group.exists() or registry.exists())

    def installed_hosts(self, hosts):
        home = (self.fixture_root / "hosts").resolve()
        home.mkdir()
        environment = dict(HOME=str(home), USERPROFILE=str(home), CODEX_HOME="", CLAUDE_CONFIG_DIR="",
                           GEMINI_CLI_HOME="", QIN_SKILL_HOST="", CLAUDECODE="", GEMINI_CLI="", QIN_SKILLS_OFFLINE="0")
        isolated = mock.patch.dict(os.environ, environment)
        isolated.start()
        self.addCleanup(isolated.stop)
        installer = updates.installer
        self.assertEqual(Path.home().resolve(), home)
        with mock.patch.object(installer, "fetch_pack", return_value=self.archive()), mock.patch("builtins.print"):
            for host in hosts:
                with mock.patch.object(sys, "argv", ["installer", "install", updates.PACK, "--host", host]):
                    installer.main()
        return {h: installer.skills_root(h) / updates.PACK for h in installer.HOSTS}

    def test_prepared_payload_runs_on_every_installed_host_before_publication(self):
        root = Path(__file__).resolve().parents[2]
        native = root / "plugins" / updates.PACK
        installer = updates.installer
        groups = self.installed_hosts(installer.HOSTS)
        self.assertEqual(groups["codex"], groups["gemini"])
        for group in set(groups.values()):
            (group / "Cache" / "keep").write_bytes(b"private")
        source = {path.relative_to(root).as_posix(): path.read_bytes() for skill in updates.SKILLS
                  for path in (root / skill).rglob("*")
                  if path.is_file() and installer.skill_file(path.relative_to(root / skill))}
        # Only the source candidate carries the native marketplace. Both candidates exercise the real files.
        if (root / ".agents" / "skills" / "testing-skill").is_dir() or native.is_dir():
            mirror = native / "skills"
            files = {p.relative_to(mirror).as_posix(): p.read_bytes() for p in mirror.rglob("*")
                     if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store"}
            self.assertEqual(set(files), set(source))
            for path in files:
                self.assertEqual(updates.git_blob(files[path]), updates.git_blob(source[path]), path)
            self.files = {**files, "plugin.json": (native / "plugin.json").read_bytes()}
        else:
            self.files = {**source, "plugin.json": self.files["plugin.json"]}
        commit = "a" * 40
        with mock.patch.object(installer, "fetch_pack", return_value=self.archive(commit)) as fetch, \
                mock.patch.object(installer, "apply_pack", wraps=installer.apply_pack) as replace:
            report = updates.sync_release(commit)
            self.assertEqual(report["hosts"], {h: "updated" for h in groups})
            self.assertEqual((fetch.call_count, replace.call_count), (1, 2))
            self.assertEqual(updates.sync_release(commit)["hosts"], {h: "current" for h in groups})
            self.assertEqual(replace.call_count, 2)
        for host, group in groups.items():
            with self.subTest(host=host):
                self.assertEqual(updates.inventory(group), self.release())
                self.assertEqual((group / "Cache" / "keep").read_bytes(), b"private")
                folder = group / "skills" if host == "claude" else group
                for name in updates.SKILLS:
                    self.assertEqual((folder / name / "SKILL.md").read_bytes(), source[name + "/SKILL.md"])
                describe = runpy.run_path(str(folder / "code-skill/scripts/skill_host.py"))["describe"]
                row = describe(environ={"GEMINI_CLI": "1"} if host == "gemini" else {})
                self.assertEqual(row["host"], host)
                self.assertEqual(Path(row["user_skills_root"]) / updates.PACK, group)

    def test_sync_checks_all_groups_before_writing_and_rejects_wrong_release(self):
        groups = self.installed_hosts(("codex", "claude"))
        original = self.release()
        self.files["code-skill/SKILL.md"] = b"new bytes, same version"
        commit = "b" * 40
        with mock.patch.object(updates.installer, "fetch_pack", return_value=self.archive(commit)):
            with self.assertRaisesRegex(ValueError, "selected commit"):
                updates.sync_release("c" * 40)
            with mock.patch.object(updates, "published_files", return_value=original):
                with self.assertRaisesRegex(ValueError, "published tree"):
                    updates.sync_release(commit)
            local = groups["claude"] / "skills/code-skill/SKILL.md"
            local.write_bytes(b"keep my edit")
            with self.assertRaisesRegex(ValueError, "local changes"):
                updates.sync_release(commit)
            self.assertEqual(updates.inventory(groups["codex"]), original)
            self.assertEqual(local.read_bytes(), b"keep my edit")
            local.write_bytes(b"code-skill")
            duplicate = groups["claude"] / "skills/plugin.json"
            duplicate.write_bytes((groups["claude"] / "plugin.json").read_bytes())
            with self.assertRaisesRegex(ValueError, "Duplicate installed package"):
                updates.sync_release(commit)
            duplicate.unlink()
            manifest = groups["claude"] / updates.installer.CLAUDE_MANIFEST
            manifest.write_bytes(b"{}")
            with self.assertRaisesRegex(ValueError, "local plugin manifest"):
                updates.sync_release(commit)
            self.assertEqual(updates.inventory(groups["codex"]), original)

    def test_sync_respects_offline_and_does_not_install_missing_hosts(self):
        groups = self.installed_hosts(("codex",))
        commit = "d" * 40
        self.files["code-skill/SKILL.md"] = b"next"
        with mock.patch.object(updates.installer, "fetch_pack", return_value=self.archive(commit)) as fetch:
            with mock.patch.dict(os.environ, QIN_SKILLS_OFFLINE="1"), self.assertRaisesRegex(ValueError, "offline"):
                updates.sync_release(commit)
            fetch.assert_not_called()
            self.assertEqual(updates.sync_release(commit)["hosts"],
                             {"codex": "updated", "claude": "absent", "gemini": "not registered"})
        self.assertFalse(groups["claude"].exists())
        self.assertFalse(updates.installer.host_home("gemini").exists())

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
