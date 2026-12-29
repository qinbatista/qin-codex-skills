"""Real index and outgoing-range checks using only generated inputs."""

import json
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "workflow-skill/scripts"))
sys.path.insert(0, str(ROOT / "code-skill/scripts"))
sys.path.insert(0, str(ROOT / "management-skill/tests"))
import credential_guard
from hidden_process import hidden_process_options
from test_project_cache_artifact_policy import ProjectCacheTestCase


class CredentialGuardTests(ProjectCacheTestCase):
    short_fixture = True

    def setUp(self):
        self.value = secrets.token_hex(16)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args):
        result = subprocess.run(["git", *args], cwd=self.fixture_root, check=True, text=True, capture_output=True, **hidden_process_options())
        return result.stdout.strip()

    def probe(self, script, *args, blocked=True):
        result = subprocess.run([sys.executable, "-B", str(ROOT / script), *args], cwd=self.fixture_root, capture_output=True, text=True, timeout=30, **hidden_process_options())
        self.assertNotIn(self.value, result.stdout + result.stderr)
        self.assertEqual(result.returncode != 0, blocked, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def test_index_is_authoritative_and_exemptions_cannot_waive_credentials(self):
        target = self.fixture_root / "client.ts"
        target.write_text(f"const apiKey = {json.dumps(self.value)}", encoding="utf-8")
        (self.fixture_root / ".env.production").write_text("", encoding="utf-8")
        self.git("add", "-f", ".env.production", "client.ts")
        target.write_text("const apiKey = process.env.SERVICE_KEY", encoding="utf-8")
        audit = ("workflow-skill/scripts/task_cache_cleanup.py", "audit-staged", "--project-root", ".",
                 "--allow-path", ".env.production", "--allow-path", "client.ts")
        result = json.loads(self.probe(*audit).stdout)
        self.assertEqual({v["path"] for v in result["violations"]}, {".env.production", "client.ts"})
        self.git("rm", "--cached", ".env.production")
        self.git("add", "client.ts")
        self.probe(*audit, blocked=False)

    def test_clean_tip_cannot_hide_an_earlier_blob_or_message(self):
        self.git("commit", "-q", "--allow-empty", "-m", "Base")
        base = self.git("rev-parse", "HEAD")
        target = self.fixture_root / "settings.json"
        target.write_text(json.dumps({"client_secret": self.value}), encoding="utf-8")
        self.git("add", "settings.json")
        self.git("commit", "-qm", "Synthetic fixture")
        first = self.git("rev-parse", "HEAD")
        self.git("rm", "-q", "settings.json")
        self.git("commit", "-qm", "Removed fixture")
        tip = self.git("rev-parse", "HEAD")
        checker = "workflow-skill/scripts/check_linear_history.py"
        result = self.probe(checker, "--repo", ".", "--base", base, "--tip", tip)
        self.assertIn(first, result.stderr)
        self.assertIn("settings.json", result.stderr)
        self.probe(checker, "--repo", ".", "--base", first, "--tip", tip, blocked=False)
        self.git("commit", "-q", "--allow-empty", "-m", "Bearer " + self.value)
        result = self.probe("code-skill/scripts/credential_guard.py", "--range", tip, self.git("rev-parse", "HEAD"))
        self.assertIn("commit message", result.stderr)

    def test_preflight_catches_utf16_and_chunk_boundaries_without_echo(self):
        target = self.fixture_root / "Config.cs"
        args = ("code-skill/scripts/credential_guard.py", "--files", target.name)
        for encoding in ("utf-8", "utf-16"):
            target.write_text(" " * 65532 + f"string ApiKey = {json.dumps(self.value)}", encoding=encoding)
            self.probe(*args)
        target.write_text('var apiKey = Environment.GetEnvironmentVariable("SERVICE_KEY");', encoding="utf-8")
        self.probe(*args, blocked=False)

    def test_empty_template_and_private_names(self):
        for path in (".env", "dir/.env.local", ".ENV.PROD", "device.p12", "server.key", "id_ed25519"):
            self.assertTrue(credential_guard.private_path(path))
        template = self.fixture_root / ".env.example"
        template.write_text("SERVICE_API_KEY=\n", encoding="utf-8")
        args = ("code-skill/scripts/credential_guard.py", "--files", template.name)
        self.probe(*args, blocked=False)
        template.write_text(f"SERVICE_API_KEY={self.value}", encoding="utf-8")
        self.probe(*args)
        self.git("add", "-f", template.name)
        self.assertTrue(credential_guard.git_issues(self.fixture_root))

    def test_languages_signatures_and_non_secret_uses(self):
        literal = json.dumps(self.value)
        for sample in (f"var apiKey: String = {literal}", f"const string ApiKey = {literal}",
                       f"password: {self.value}", f"this.apiKey = {literal}", f"X-API-Key: {self.value}",
                       f'<string name="service_api_key">{self.value}</string>',
                       f"<key>CLIENT_SECRET</key><string>{self.value}</string>",
                       f"STRIPE_KEY={literal}", f"--api-key {self.value}",
                       "ghp_" + self.value, "AKIA" + self.value[:16].upper(),
                       "sk-" + self.value, "Bearer " + self.value, "https://app:" + self.value + "@example.invalid",
                       "-----BEGIN " + "PRIVATE KEY-----", f'os.getenv("API_KEY", {literal})',
                       f"process.env.SERVICE_TOKEN || {literal}"):
            self.assertTrue(credential_guard.credential_issue(sample))
        for sample in ('api_key = os.environ["API_KEY"]', 'apiKey = process.env.API_KEY',
                       'key = "Enter"', 'myMap["key"] = "display name"', 'apiKey: $' + '{SERVICE_KEY}'):
            self.assertFalse(credential_guard.credential_issue(sample), sample)
