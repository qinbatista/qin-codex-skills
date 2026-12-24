"""Python selection, import checks and user-scoped recovery for the installed Qin helpers."""

import ast
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "management-skill" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import skill_runtime as runtime
from hidden_process import hidden_process_options


class SkillRuntimeTests(unittest.TestCase):
    def test_system_python_can_parse_and_open_the_index(self):
        for relative in ("management-skill/scripts/skill_runtime.py", "management-skill/scripts/project_ai_index.py",
                         "workflow-skill/scripts/task_artifact_paths.py", "workflow-skill/scripts/task_cache_cleanup.py"):
            ast.parse((ROOT / relative).read_text(encoding="utf-8"), feature_version=(3, 9))
        command = [sys.executable, "-IB", str(SCRIPTS / "project_ai_index.py"), "inspect",
                   "--project-root", str(ROOT), "--project-scope", "reference"]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30, **hidden_process_options())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "skipped")

    def test_pinned_interpreter_probes_imports_and_preserves_exit_status(self):
        command = [sys.executable, "-IB", str(SCRIPTS / "skill_runtime.py"), "--minimum", "3.9", "--python", sys.executable]
        ready = subprocess.run(command + ["--require", "pathlib", "--print-path"], capture_output=True, text=True, timeout=30, **hidden_process_options())
        self.assertEqual(ready.returncode, 0, ready.stderr)
        self.assertTrue(Path(ready.stdout.strip()).samefile(sys.executable))
        missing = subprocess.run(command + ["--require", "qin_test_missing_package"], capture_output=True, text=True, timeout=30, **hidden_process_options())
        self.assertEqual(missing.returncode, 2)
        self.assertEqual(json.loads(missing.stdout)["missing"], ["qin_test_missing_package"])
        self.assertNotIn("Traceback", missing.stderr)

    def test_highest_compatible_version_with_required_imports(self):
        records = [{"version": [3, minor, 1], "missing": ["ssl"] if minor == 14 else []} for minor in [11, 15, 14, 13, 9]]
        with mock.patch.object(runtime, "candidates", return_value=list("abcde")), mock.patch.object(runtime, "probe", side_effect=records), mock.patch.object(runtime, "install_latest") as install:
            selected = runtime.resolve((3, 10, 0), (3, 15, 0), ["ssl"])
        self.assertEqual(selected["version"], "3.13.1")
        install.assert_not_called()

    def test_rejects_preview_broken_and_unavailable_interpreters(self):
        preview = json.dumps({"stable": False, "version": [3, 16, 0], "system": sys.platform})
        with mock.patch.object(runtime, "command_output", side_effect=[preview, None, "not Python", "{}"]):
            for case in range(4):
                self.assertIsNone(runtime.probe("unavailable", []), case)
        with mock.patch.object(runtime, "candidates", return_value=[]):
            self.assertEqual(runtime.resolve((3, 10, 0), (4, 0, 0), [])["reason"], "no_compatible_python")

    def test_offline_install_never_downloads_or_loses_a_working_runtime(self):
        row = {"version": [3, 12, 1], "missing": []}
        with mock.patch.dict(os.environ, {"QIN_SKILLS_OFFLINE": "1"}), mock.patch.object(runtime, "candidates", return_value=["local"]), mock.patch.object(runtime, "probe", return_value=row), mock.patch.object(runtime, "command_output") as child:
            selected = runtime.resolve((3, 10, 0), (4, 0, 0), [], install=True)
        child.assert_not_called()
        self.assertEqual((selected["status"], selected["update"]), ("ready", "offline"))

    def test_install_uses_stable_catalog_and_does_not_replace_aliases(self):
        rows = [{"implementation": "cpython", "variant": "default", "version": v} for v in ["3.12.5", "3.13.4", "3.14.0a1", "3.15.1"]]
        rows.append({"implementation": "cpython", "variant": "freethreaded", "version": "3.13.5"})
        with mock.patch.dict(os.environ, {"QIN_SKILLS_OFFLINE": "0", "UV_OFFLINE": "0"}):
            with mock.patch.object(runtime, "command_output", side_effect=[json.dumps(rows), ""]) as child:
                self.assertEqual(runtime.install_latest("uv", (3, 10, 0), (3, 14, 0), None), (3, 13, 4))
            self.assertEqual(child.call_args.args[0][-3:], ["install", "--no-bin", "3.13.4"])
            self.assertEqual(runtime.install_latest(None, (3, 10, 0), (4, 0, 0), None), "uv_unavailable")

    def test_successful_installer_still_requires_a_fresh_probe(self):
        for observed, outcome in [(15, "installed"), (12, "install_unverified")]:
            row = {"version": [3, observed, 0], "missing": []}
            with mock.patch.object(runtime, "candidates", side_effect=[[], ["new"]]), mock.patch.object(runtime, "probe", return_value=row), mock.patch.object(runtime, "install_latest", return_value=(3, 15, 0)):
                result = runtime.resolve((3, 10, 0), (4, 0, 0), [], install=True)
            self.assertEqual(result["update"], outcome)

    def test_relative_managed_path_is_resolved_without_changing_the_launcher(self):
        with mock.patch.object(runtime, "uv_inventory", return_value=[{"path": "managed/python"}]), mock.patch.object(Path, "is_file", return_value=True):
            candidates = runtime.candidates("uv")
        self.assertIn(sys.executable, candidates)
        self.assertIn(str(Path.cwd() / "managed" / "python"), candidates)


if __name__ == "__main__":
    unittest.main()
