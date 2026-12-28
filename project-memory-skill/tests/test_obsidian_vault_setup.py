import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
SPEC = importlib.util.spec_from_file_location("obsidian_vault_setup", SCRIPTS / "obsidian_vault_setup.py")
SETUP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SETUP)
from hidden_process import hidden_process_options


FAKE_GENERATOR = '''
import json
import sys
from pathlib import Path
command = sys.argv[1]
vault = Path(sys.argv[sys.argv.index("--vault") + 1])
if command == "init":
    (vault / "AI Memory").mkdir(parents=True)
    (vault / "Projects").mkdir()
    (vault / "AI Memory" / "ai_memory.py").write_text("# memory runtime\\n")
    (vault / "AI Memory" / "events.jsonl").write_text("")
elif command == "verify" and not (vault / "AI Memory" / "ai_memory.py").is_file():
    sys.exit(1)
print(json.dumps({"status": "written" if command == "init" else "pass"}))
'''


class ObsidianVaultSetupTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="vault-setup-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        package = self.source / "qin_llm_wiki"
        package.mkdir(parents=True)
        (package / "__main__.py").write_text(FAKE_GENERATOR, encoding="utf-8")
        self.real_location_guard = SETUP._guard_location
        # Disposable Cache fixtures model external vaults; location safety has its own unmocked check below.
        location_fixture = mock.patch.object(SETUP, "_guard_location", side_effect=lambda target, project_root: Path(target).resolve())
        location_fixture.start()
        self.addCleanup(location_fixture.stop)

    def test_creates_vault_outside_codex_and_reuses_it(self):
        vault = self.root / "Obsidian" / "Memory"
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.root / "codex")}, clear=False):
            created = SETUP.ensure_vault(vault=vault, source=self.source)
            reused = SETUP.ensure_vault(vault=vault, source=self.source)
        self.assertEqual(created["status"], "created")
        self.assertEqual(reused["status"], "ready")
        self.assertEqual(created["vault"], str(vault.resolve()))
        self.assertTrue(created["backup_required"])
        self.assertTrue((vault / "AI Memory" / "ai_memory.py").is_file())
        self.assertTrue((vault / "AI Memory" / "events.jsonl").is_file())
        self.assertFalse((vault / ".git").exists())
        self.assertFalse((self.root / "codex").exists())

    def test_no_configured_vault_uses_durable_default(self):
        target = self.root / "Documents" / "Obsidian" / "LLM Memory"
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.root / "codex"), "CODEX_OBSIDIAN_VAULT": ""}, clear=False):
            with mock.patch.object(SETUP, "DEFAULT_VAULT", target), mock.patch.object(SETUP, "_resolve_vault", return_value=None), mock.patch.object(SETUP, "_obsidian_config_paths", return_value=[]):
                result = SETUP.ensure_vault(source=self.source)
        self.assertEqual(result["status"], "created")
        self.assertEqual(result["vault"], str(target.resolve()))
        self.assertTrue((target / "Projects").is_dir())

    def test_existing_only_never_creates_missing_vault_or_parent(self):
        target = self.root / "absent-parent" / "Memory"
        with mock.patch.dict(os.environ, {"CODEX_OBSIDIAN_VAULT": ""}, clear=False), mock.patch.object(SETUP, "DEFAULT_VAULT", target), mock.patch.object(SETUP, "_resolve_vault", return_value=None), mock.patch.object(SETUP, "_obsidian_config_paths", return_value=[]):
            result = SETUP.ensure_vault(existing_only=True, source=self.source)
        self.assertEqual(result["reason"], "vault_creation_disabled")
        self.assertFalse(target.parent.exists())
        target.mkdir(parents=True)
        result = SETUP.ensure_vault(vault=target, existing_only=True)
        self.assertEqual(result["reason"], "vault_creation_disabled")
        self.assertEqual(list(target.iterdir()), [])
        (target / "AI Memory").mkdir()
        (target / "Projects").mkdir()
        (target / "AI Memory" / "ai_memory.py").write_text("# existing vault\n", encoding="utf-8")
        result = SETUP.ensure_vault(vault=target, existing_only=True)
        self.assertEqual((result["status"], result["created"]), ("ready", False))

    def test_existing_only_native_cli_returns_pending_without_writes(self):
        target = self.root / "cli-missing-parent" / "Memory"
        environment = dict(os.environ, CODEX_HOME=str(self.root / "codex"), CODEX_OBSIDIAN_VAULT="", PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, "-B", str(SCRIPTS / "obsidian_vault_setup.py"), "--vault", str(target), "--existing-only"], env=environment, capture_output=True, text=True, timeout=15, **hidden_process_options())
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["reason"], "vault_creation_disabled")
        self.assertFalse(target.parent.exists())
        self.assertFalse((self.root / "codex").exists())

    def test_registered_vault_waits_for_sync_instead_of_creating_blank_default(self):
        registered = self.root / "iCloud" / "MyAILLM"
        default = self.root / "Documents" / "Obsidian" / "LLM Memory"
        config = self.root / "obsidian.json"
        config.write_text(json.dumps({"vaults": {"old": {"path": str(registered), "open": True}}}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.root / "codex"), "CODEX_OBSIDIAN_VAULT": ""}, clear=False):
            with mock.patch.object(SETUP, "DEFAULT_VAULT", default), mock.patch.object(SETUP, "_obsidian_config_paths", return_value=[config]):
                result = SETUP.ensure_vault(source=self.source)
        self.assertEqual(result["reason"], "registered_vault_unavailable")
        self.assertEqual(result["vault"], str(registered))
        self.assertFalse(default.exists())
        (registered / "AI Memory").mkdir(parents=True)
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.root / "codex"), "CODEX_OBSIDIAN_VAULT": ""}, clear=False):
            with mock.patch.object(SETUP, "DEFAULT_VAULT", default), mock.patch.object(SETUP, "_obsidian_config_paths", return_value=[config]):
                partial = SETUP.ensure_vault(source=self.source)
        self.assertEqual(partial["reason"], "registered_vault_unavailable")
        self.assertFalse(default.exists())
        (registered / "AI Memory").rmdir()
        (registered / "Projects").mkdir()
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.root / "codex"), "CODEX_OBSIDIAN_VAULT": ""}, clear=False):
            with mock.patch.object(SETUP, "DEFAULT_VAULT", default), mock.patch.object(SETUP, "_obsidian_config_paths", return_value=[config]):
                projects_only = SETUP.ensure_vault(source=self.source)
        self.assertEqual(projects_only["reason"], "registered_vault_unavailable")
        self.assertFalse(default.exists())

    def test_reuses_registered_memory_vault_even_when_not_open(self):
        registered = self.root / "iCloud" / "MyAILLM"
        (registered / "AI Memory").mkdir(parents=True)
        (registered / "Projects").mkdir()
        (registered / "AI Memory" / "ai_memory.py").write_text("# existing vault\n", encoding="utf-8")
        config = self.root / "obsidian.json"
        config.write_text(json.dumps({"vaults": {"old": {"path": str(registered), "open": False}}}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.root / "codex"), "CODEX_OBSIDIAN_VAULT": ""}, clear=False):
            with mock.patch.object(SETUP, "_obsidian_config_paths", return_value=[config]):
                result = SETUP.ensure_vault(source=self.source)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["vault"], str(registered.resolve()))

    def test_configured_missing_vault_does_not_create_empty_replacement(self):
        configured = self.root / "iCloud" / "MyAILLM"
        with mock.patch.dict(os.environ, {"CODEX_HOME": str(self.root / "codex"), "CODEX_OBSIDIAN_VAULT": str(configured)}, clear=False):
            result = SETUP.ensure_vault(source=self.source)
        self.assertEqual(result["reason"], "configured_vault_unavailable")
        self.assertFalse(configured.exists())

    def test_refuses_codex_and_project_locations(self):
        logical_root = Path.home() / "Documents" / "vault-location-fixture"
        project = logical_root / "project"
        targets = ((logical_root / "codex" / "memory", None), (logical_root / "claude" / "memory", None), (logical_root / "parent" / ".gemini" / "memory", None),
                   (project / "vault", project), (logical_root / "Cache" / "vault", None))
        hosts = {"CODEX_HOME": str(logical_root / "codex"), "CLAUDE_CONFIG_DIR": str(logical_root / "claude"), "GEMINI_CLI_HOME": str(logical_root / "parent")}
        with mock.patch.dict(os.environ, hosts, clear=False):
            with mock.patch.object(SETUP, "_guard_location", side_effect=self.real_location_guard):
                with mock.patch.object(SETUP, "_memory_vault", side_effect=AssertionError("unsafe location must fail before vault access")):
                    for target, project_root in targets:
                        with self.subTest(target=target):
                            result = SETUP.ensure_vault(vault=target, project_root=project_root, source=self.source)
                            self.assertEqual(result["reason"], "unsafe_vault_location")

    def test_existing_vault_can_be_its_own_workspace_but_a_project_cannot_create_one_in_place(self):
        logical = Path.home() / "Documents" / "existing-memory-vault-fixture"
        with mock.patch.object(SETUP, "_guard_location", side_effect=self.real_location_guard):
            with mock.patch.object(SETUP, "_memory_vault", return_value=True), mock.patch.object(SETUP, "_run", side_effect=AssertionError("existing vault must not run a generator")):
                result = SETUP.ensure_vault(vault=logical, project_root=logical)
                self.assertEqual((result["status"], result["created"]), ("ready", False))
            with mock.patch.object(SETUP, "_memory_vault", return_value=False):
                result = SETUP.ensure_vault(vault=logical, project_root=logical, source=self.source)
                self.assertEqual((result["reason"], result["created"]), ("unsafe_vault_location", False))

    def test_preserves_nonempty_directory(self):
        vault = self.root / "other-vault"
        vault.mkdir()
        (vault / "note.md").write_text("keep me", encoding="utf-8")
        result = SETUP.ensure_vault(vault=vault, source=self.source)
        self.assertEqual(result["reason"], "target_is_not_an_empty_memory_vault")
        self.assertEqual((vault / "note.md").read_text(encoding="utf-8"), "keep me")


if __name__ == "__main__":
    unittest.main()
