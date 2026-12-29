import contextlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


CHECKER_PATH = Path(__file__).resolve().parents[1] / "scripts" / "skill_platform_check.py"
CHECKER_SPEC = importlib.util.spec_from_file_location("skill_platform_check", CHECKER_PATH)
skill_platform_check = importlib.util.module_from_spec(CHECKER_SPEC)
CHECKER_SPEC.loader.exec_module(skill_platform_check)
SYNC_PATH = Path(__file__).resolve().parents[2] / "management-skill" / "scripts" / "sync_global_skills.py"
SYNC_SPEC = importlib.util.spec_from_file_location("sync_global_skills", SYNC_PATH)
sync_global_skills = importlib.util.module_from_spec(SYNC_SPEC)
SYNC_SPEC.loader.exec_module(sync_global_skills)
SKILLS_DIR = Path(__file__).resolve().parents[2]


class SkillPlatformCheckTest(unittest.TestCase):
    def fixture_root(self, script_text):
        temporary_directory = tempfile.TemporaryDirectory()
        root = Path(temporary_directory.name) / "skills"
        script_path = root / "sample-skill" / "scripts" / "helper.py"
        script_path.parent.mkdir(parents=True)
        (root / "sample-skill" / "SKILL.md").write_text("---\nname: sample\ndescription: sample\n---\n", encoding="utf-8")
        script_path.write_text(script_text, encoding="utf-8")
        return temporary_directory, root

    def empty_baseline(self):
        return {"schema_version": skill_platform_check.SCHEMA_VERSION, "generated_by": skill_platform_check.BASELINE_GENERATOR, "findings": []}

    def test_repository_baseline_only_names_approved_public_skills(self):
        baseline_path = SKILLS_DIR / "code-skill" / "assets" / "skill-platform-baseline.json"
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
        owners = {finding["relative_path"].split("/", 1)[0] for finding in baseline["findings"]}
        self.assertTrue(owners.issubset(sync_global_skills.APPROVED_GLOBAL_SKILL_NAMES))

    def test_portable_python_helper_passes(self):
        temporary_directory, root = self.fixture_root("from pathlib import Path\nimport os\nimport shutil\nimport tempfile\nhome = Path.home()\ncache = os.getenv('CACHE_DIR')\ntemporary = tempfile.gettempdir()\ntool = shutil.which('git')\n")
        with temporary_directory:
            self.assertEqual(skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline()), [])

    def test_guarded_macos_helper_passes(self):
        source = "import shutil\nimport subprocess\nimport sys\nif sys.platform == 'darwin':\n    tool = shutil.which('osacompile')\n    if tool is None:\n        raise RuntimeError('macOS tool missing')\n    subprocess.run([tool, '--version'])\nelse:\n    raise RuntimeError('macOS only')\n"
        temporary_directory, root = self.fixture_root(source)
        with temporary_directory:
            self.assertEqual(skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline()), [])

    def test_guarded_windows_helper_passes(self):
        source = "import shutil\nimport subprocess\nimport sys\nif sys.platform == 'win32':\n    tool = shutil.which('cmd.exe')\n    if tool is None:\n        raise RuntimeError('Windows tool missing')\n    subprocess.run([tool, '/c', 'echo'])\nelse:\n    raise RuntimeError('Windows only')\n"
        temporary_directory, root = self.fixture_root(source)
        with temporary_directory:
            self.assertEqual(skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline()), [])

    def test_pure_platform_control_flow_passes(self):
        source = "import os\ncodex_bin = 'codex'\nif os.name == 'nt':\n    resolved_bin = codex_bin\nelse:\n    resolved_bin = 'WindowsCodex'\nif os.name != 'nt' or codex_bin != 'codex':\n    resolved_bin = codex_bin\n"
        temporary_directory, root = self.fixture_root(source)
        with temporary_directory:
            self.assertEqual(skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline()), [])

    def test_guarded_windows_command_without_fallback_or_resolver_fails(self):
        source = "import os\nimport subprocess\nif os.name == 'nt':\n    subprocess.run(['cmd.exe', '/c', 'echo'])\n"
        temporary_directory, root = self.fixture_root(source)
        with temporary_directory:
            findings = skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline())
        self.assertEqual([finding["rule"] for finding in findings], ["SPG003"])
        self.assertEqual([finding["line"] for finding in findings], [3])

    def test_guarded_platform_command_with_explicit_return_fallback_passes(self):
        source = "import shutil\nimport subprocess\nimport sys\ndef validate():\n    if sys.platform == 'darwin':\n        tool = shutil.which('osacompile')\n        subprocess.run([tool])\n    else:\n        return 'unsupported'\n"
        temporary_directory, root = self.fixture_root(source)
        with temporary_directory:
            self.assertEqual(skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline()), [])

    def test_unguarded_macos_command_fails(self):
        temporary_directory, root = self.fixture_root("import subprocess\nsubprocess.run(['osascript', '-e', 'beep'])\n")
        with temporary_directory:
            findings = skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline())
        self.assertEqual([finding["rule"] for finding in findings], ["SPG002"])
        self.assertEqual([finding["line"] for finding in findings], [2])

    def test_unguarded_windows_command_fails(self):
        temporary_directory, root = self.fixture_root("import subprocess\nsubprocess.run(['cmd.exe', '/c', 'echo'])\n")
        with temporary_directory:
            findings = skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline())
        self.assertEqual([finding["rule"] for finding in findings], ["SPG002"])
        self.assertEqual([finding["line"] for finding in findings], [2])

    def test_command_words_in_help_and_error_text_pass(self):
        source = "import argparse\nparser = argparse.ArgumentParser()\nparser.add_argument('--open', help='Open the file')\nraise RuntimeError('Run python3 tool.py on macOS or py -3 tool.py on Windows')\n"
        temporary_directory, root = self.fixture_root(source)
        with temporary_directory:
            self.assertEqual(skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline()), [])

    def test_unguarded_posix_process_api_fails(self):
        source = "import os\nimport signal\nos.killpg(42, signal.SIGTERM)\n"
        temporary_directory, root = self.fixture_root(source)
        with temporary_directory:
            findings = skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline())
        self.assertEqual([finding["rule"] for finding in findings], ["SPG004"])

    def test_guarded_platform_modules_pass(self):
        source = "import os\nif os.name == 'nt':\n    import msvcrt\nelse:\n    import fcntl\n"
        temporary_directory, root = self.fixture_root(source)
        with temporary_directory:
            self.assertEqual(skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline()), [])

    def test_unguarded_platform_subprocess_option_fails(self):
        source = "import subprocess\nsubprocess.Popen(['tool'], start_new_session=True)\n"
        temporary_directory, root = self.fixture_root(source)
        with temporary_directory:
            findings = skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline())
        self.assertEqual([finding["rule"] for finding in findings], ["SPG004"])

    def test_shell_true_fails(self):
        source = "import subprocess\nsubprocess.run(['tool'], shell=True)\n"
        temporary_directory, root = self.fixture_root(source)
        with temporary_directory:
            findings = skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline())
        self.assertEqual([finding["rule"] for finding in findings], ["SPG005"])

    def test_hard_coded_python_child_fails_and_sys_executable_passes(self):
        source = "import subprocess\nimport sys\nsubprocess.run(['python3', 'child.py'])\nsubprocess.run([sys.executable, 'child.py'])\n"
        temporary_directory, root = self.fixture_root(source)
        with temporary_directory:
            findings = skill_platform_check.new_findings(skill_platform_check.collect_findings(root), self.empty_baseline())
        self.assertEqual([finding["rule"] for finding in findings], ["SPG006"])

    def test_selected_file_may_be_relative_to_skills_root(self):
        temporary_directory, root = self.fixture_root("import subprocess\nsubprocess.run(['python3', 'child.py'])\n")
        with temporary_directory:
            findings = skill_platform_check.collect_findings(root, [Path("sample-skill/scripts/helper.py")])
        self.assertEqual([finding["rule"] for finding in findings], ["SPG006"])

    def check_new_skill(self, entry, files=None):
        """Run the command a Skill author runs, without a baseline."""
        with tempfile.TemporaryDirectory() as temporary:
            skill = Path(temporary) / "skills" / "new-skill"
            for name, text in {"SKILL.md": "---\nname: new-skill\ndescription: sample\n---\n" + entry, **(files or {})}.items():
                (skill / name).parent.mkdir(parents=True, exist_ok=True)
                (skill / name).write_text(text, encoding="utf-8")
            errors = io.StringIO()
            with contextlib.redirect_stderr(errors):
                status = skill_platform_check.main(["check", "--skills-root", str(skill.parent)])
        return status, errors.getvalue()

    def test_new_skill_naming_one_agent_fails_and_lists_the_missing_ones(self):
        cases = {
            "Read ~/.claude/settings.json first.\n": "Codex, Gemini",
            "Read `$CODEX_HOME/config.toml` first.\n": "Claude Code, Gemini",
            "Save it under ~/.codex and ~/.claude.\n": "Gemini",
            "Copy it to .claude/skills only.\n": "Codex, Gemini",
            "On Claude Code edit ~/.claude/settings.json.\n": "Codex, Gemini",
            "Run .agents/skills/new-skill/scripts/run.py with $CODEX_HOME set.\n": "Claude Code",
        }
        for entry, missing in cases.items():
            with self.subTest(entry=entry):
                status, errors = self.check_new_skill(entry)
                self.assertEqual(status, 1)
                self.assertIn("new-skill/SKILL.md:5:", errors)
                self.assertIn(f"SPG007: agent-specific name has no equivalent for {missing};", errors)
        status, errors = self.check_new_skill("Run the helper.\n", {"scripts/helper.py": "import os\nSESSION = os.environ.get('CLAUDE_CODE_SESSION_ID')\n"})
        self.assertEqual(status, 1)
        self.assertIn("new-skill/scripts/helper.py:2:", errors)

    def test_new_skill_serving_every_agent_passes(self):
        cases = (
            ("Convert the file and report the row count.\n", {}),
            ("Settings live in ~/.codex, ~/.claude or ~/.gemini.\n", {}),
            ("Read ~/.claude/settings.json. See [others](references/agents.md).\n", {"references/agents.md": "Codex uses ~/.codex and Gemini uses ~/.gemini.\n"}),
            ("On Claude Code read ~/.claude. Take other hosts from skill-host-switch.md.\n", {}),
            ("Codex and Gemini read .agents/skills. Claude Code reads .claude/skills.\n", {}),
            ("Claude Code needs a hook in ~/.claude/settings.json. Codex and Gemini run the script instead.\n", {}),
            ("Sync the copy.\n", {"scripts/sync.py": "from pathlib import Path\nSOURCE = Path('.agents') / 'skills'\nCOPY = Path('.claude') / 'skills'\nWINDOWS = Path('.claude', 'skills')\n"}),
            ("Keep notes in .codex-task-resource-1.json and docs.claude.example.\n", {}),
        )
        for entry, files in cases:
            with self.subTest(entry=entry):
                self.assertEqual(self.check_new_skill(entry, files), (0, ""))

    def test_shell_only_helper_needs_a_portable_or_matching_script(self):
        for name in ("scripts/setup.sh", "scripts/setup.ps1"):
            with self.subTest(name=name):
                status, errors = self.check_new_skill("Run setup.\n", {name: "echo ready\n"})
                self.assertEqual(status, 1)
                self.assertIn(f"new-skill/{name}:1:1: SPG008:", errors)
        for other, text in (("scripts/setup.ps1", "Write-Output 'environment ready'\n"), ("scripts/setup.py", "print('ready')\n")):
            with self.subTest(other=other):
                self.assertEqual(self.check_new_skill("Run setup.\n", {"scripts/setup.sh": "printf 'environment ready'\n", other: text}), (0, ""))

    def test_reviewed_entry_finding_can_be_kept_in_a_baseline(self):
        temporary_directory, root = self.fixture_root("value = 1\n")
        with temporary_directory:
            (root / "sample-skill" / "SKILL.md").write_text("---\nname: sample\ndescription: sample\n---\nRead ~/.claude first.\n", encoding="utf-8")
            baseline = root.parent / "baseline.json"
            self.assertEqual(skill_platform_check.main(["write-baseline", "--skills-root", str(root), "--output", str(baseline)]), 0)
            self.assertEqual([item["rule"] for item in json.loads(baseline.read_text(encoding="utf-8"))["findings"]], ["SPG007"])
            self.assertEqual(skill_platform_check.main(["check", "--skills-root", str(root), "--baseline", str(baseline)]), 0)

    def test_empty_selected_files_scans_no_runtime_helpers(self):
        temporary_directory, root = self.fixture_root("import subprocess\nsubprocess.run(['python3', 'child.py'])\n")
        with temporary_directory:
            self.assertEqual(skill_platform_check.collect_findings(root, []), [])

    def test_selected_skill_names_skip_unrelated_skill_before_traversal(self):
        temporary_directory, root = self.fixture_root("from pathlib import Path\n")
        unrelated_script = root / "external-windows-tool" / "scripts" / "apply.ps1"
        unrelated_script.parent.mkdir(parents=True)
        (unrelated_script.parents[1] / "SKILL.md").write_text("---\nname: external-windows-tool\ndescription: local only\n---\n", encoding="utf-8")
        unrelated_script.write_text("param([switch]$SkipStartupEntry)\n", encoding="utf-8")

        def reject_unrelated_traversal(path):
            if path.name in {"external-windows-tool", "apply.ps1"}:
                raise AssertionError("unrelated skill was traversed")
            return False

        with temporary_directory, patch.object(skill_platform_check, "_is_reparse_point", side_effect=reject_unrelated_traversal):
            findings = skill_platform_check.collect_findings(root, selected_skill_names={"sample-skill"})
        self.assertEqual(findings, [])

    def test_reparse_point_skill_is_skipped_before_windows_traversal(self):
        temporary_directory, root = self.fixture_root("from pathlib import Path\n")
        reparse_skill = root / "vfx-assets-management"
        reparse_skill.mkdir()
        (reparse_skill / "SKILL.md").write_text("---\nname: vfx\ndescription: vfx\n---\n", encoding="utf-8")
        (reparse_skill / "scripts").mkdir()
        (reparse_skill / "scripts" / "helper.py").write_text("import subprocess\nsubprocess.run(['cmd.exe'])\n", encoding="utf-8")
        with temporary_directory, patch.object(skill_platform_check, "_is_reparse_point", side_effect=lambda path: path.name == "vfx-assets-management"):
            candidates = skill_platform_check._candidate_files(root)
        self.assertEqual([path.relative_to(root.resolve()).as_posix() for path in candidates], ["sample-skill/scripts/helper.py"])

    def test_baseline_suppresses_only_existing_occurrence(self):
        temporary_directory, root = self.fixture_root("import subprocess\nsubprocess.run(['osascript'])\n")
        with temporary_directory:
            initial_findings = skill_platform_check.collect_findings(root)
            baseline = {"schema_version": skill_platform_check.SCHEMA_VERSION, "generated_by": skill_platform_check.BASELINE_GENERATOR, "findings": initial_findings}
            self.assertEqual(skill_platform_check.new_findings(initial_findings, baseline), [])
            helper_path = root / "sample-skill" / "scripts" / "helper.py"
            helper_path.write_text("import subprocess\nsubprocess.run(['osascript'])\nsubprocess.run(['osascript'])\n", encoding="utf-8")
            self.assertEqual(len(skill_platform_check.new_findings(skill_platform_check.collect_findings(root), baseline)), 1)

    def test_publisher_fails_before_mutating_repository(self):
        with tempfile.TemporaryDirectory() as temporary_name:
            root = Path(temporary_name)
            staged_skills = root / "skills"
            shutil.copytree(SKILLS_DIR, staged_skills, ignore=shutil.ignore_patterns("Cache", "cache", "work", "__pycache__"))
            introduced_path = staged_skills / "code-skill" / "scripts" / "introduced.py"
            introduced_path.write_text("import subprocess\nsubprocess.run(['cmd.exe', '/c', 'echo'])\n", encoding="utf-8")
            repository_dir = root / "repository"
            repository_dir.mkdir()
            (repository_dir / "sentinel.txt").write_text("unchanged", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "SPG002"):
                sync_global_skills.prepare_repository_snapshot(repository_dir, staged_skills)
            self.assertEqual((repository_dir / "sentinel.txt").read_text(encoding="utf-8"), "unchanged")


if __name__ == "__main__":
    unittest.main()
