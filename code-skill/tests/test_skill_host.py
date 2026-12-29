"""Check each host row, the selection order and the installer's copy of the installation rows."""

import contextlib
import importlib.util
import io
import json
import re
import unittest
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "skill_host.py"
SPEC = importlib.util.spec_from_file_location("skill_host_under_test", SCRIPT)
skill_host = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(skill_host)
INSTALLER_PATH = Path(__file__).resolve().parents[2] / "management-skill" / "scripts" / "install_skill_pack.py"
INSTALLER_SPEC = importlib.util.spec_from_file_location("install_skill_pack_under_test", INSTALLER_PATH)
installer = importlib.util.module_from_spec(INSTALLER_SPEC)
INSTALLER_SPEC.loader.exec_module(installer)
HOME = Path.home()
OUTSIDE = "/qin-skill-host-test/project/script.py"
ROOT = Path(__file__).resolve().parents[2]
SKILLS = sorted(path.parent.name for path in ROOT.glob("*-skill/SKILL.md"))
HOST_LITERAL = re.compile(r"\.codex(?![\w-])|\.claude(?![\w-])|\.gemini(?![\w-])|\.agents(?![\w-])|CODEX_HOME|CLAUDE_CONFIG_DIR|GEMINI_CLI_HOME")
# Reviewed uses outside the owner: the standalone installer rows, the Codex-only legacy and
# account tools, project-relative .agents paths, and audit patterns that name every host.
# A new host location belongs in skill_host.HOSTS. Raise a count only for one of those reasons.
KNOWN_HOST_LITERALS = {
    "management-skill/scripts/codex_sqlite.py": 2,
    "management-skill/scripts/global_skill_regression_gate.py": 2,
    "management-skill/scripts/install_skill_pack.py": 8,
    "management-skill/scripts/manage_auth_profiles.py": 7,
    "management-skill/scripts/project_ai_index.py": 2,
    "management-skill/scripts/repair_user_skill_root.py": 5,
    "management-skill/scripts/show_all_auth_status.py": 1,
    "management-skill/scripts/skill_pack_update.py": 4,
    "management-skill/scripts/sync_global_skills.py": 7,
    "optimization-skill/scripts/agent_text_eval.py": 15,
    "optimization-skill/scripts/audit_global_skills.py": 5,
    "optimization-skill/scripts/skill_optimizer.py": 6,
    "project-memory-skill/scripts/ending_conversation.py": 1,
    "project-memory-skill/scripts/personal_memory.py": 1,
    "project-memory-skill/scripts/project_change_memory.py": 3,
    "workflow-skill/scripts/task_cache_cleanup.py": 2,
}


class SkillHostTests(unittest.TestCase):
    def test_codex_row_keeps_the_published_locations(self):
        self.assertEqual(skill_host.current_host({}, OUTSIDE), "codex")
        self.assertEqual(skill_host.user_skills_root("codex", {}), HOME / ".agents" / "skills")
        self.assertEqual(skill_host.global_guidance_path("codex", {}), HOME / ".codex" / "AGENTS.md")
        self.assertEqual(skill_host.global_override_path("codex", {}), HOME / ".codex" / "AGENTS.override.md")
        self.assertEqual(skill_host.legacy_skills_root("codex", {}), HOME / ".codex" / "skills")
        moved = {"CODEX_HOME": "/custom/codex"}
        self.assertEqual(skill_host.global_guidance_path("codex", moved), Path("/custom/codex/AGENTS.md"))
        self.assertEqual(skill_host.user_skills_root("codex", moved), HOME / ".agents" / "skills")

    def test_claude_row_installs_inside_its_configuration_home(self):
        self.assertEqual(skill_host.user_skills_root("claude", {}), HOME / ".claude" / "skills")
        self.assertEqual(skill_host.global_guidance_path("claude", {}), HOME / ".claude" / "CLAUDE.md")
        self.assertIsNone(skill_host.global_override_path("claude", {}))
        self.assertIsNone(skill_host.legacy_skills_root("claude", {}))
        moved = {"CLAUDE_CONFIG_DIR": "/custom/claude"}
        self.assertEqual(skill_host.user_skills_root("claude", moved), Path("/custom/claude/skills"))
        self.assertEqual(skill_host.HOSTS["claude"]["pack_layout"], "plugin")

    def test_gemini_row_shares_the_codex_group_through_its_registry(self):
        self.assertEqual(skill_host.user_skills_root("gemini", {}), skill_host.user_skills_root("codex", {}))
        self.assertEqual(skill_host.global_guidance_path("gemini", {}), HOME / ".gemini" / "GEMINI.md")
        moved = {"GEMINI_CLI_HOME": "/custom/parent"}
        self.assertEqual(skill_host.host_home("gemini", moved), Path("/custom/parent/.gemini"))
        self.assertEqual(skill_host.describe("gemini", moved)["pack_registry"], str(Path("/custom/parent/.gemini/config/skills.json")))
        self.assertEqual(skill_host.HOSTS["gemini"]["pack_layout"], "flat")

    def test_selection_prefers_the_setting_then_the_script_home_then_a_marker(self):
        self.assertEqual(skill_host.current_host({"QIN_SKILL_HOST": " Gemini ", "CLAUDECODE": "1"}, OUTSIDE), "gemini")
        installed = HOME / ".claude" / "skills" / "qin-ai-skill" / "skills" / "code-skill" / "scripts" / "skill_host.py"
        self.assertEqual(skill_host.current_host({"GEMINI_CLI": "1"}, installed), "claude")
        self.assertEqual(skill_host.current_host({"CLAUDECODE": "1"}, OUTSIDE), "claude")
        self.assertEqual(skill_host.current_host({"GEMINI_CLI": "1"}, OUTSIDE), "gemini")
        self.assertEqual(skill_host.current_host({"CLAUDECODE": "0", "GEMINI_CLI": ""}, OUTSIDE), "codex")
        with self.assertRaisesRegex(ValueError, "Unknown Skill host"):
            skill_host.current_host({"QIN_SKILL_HOST": "other"}, OUTSIDE)

    def test_rules_for_every_host_cover_each_row(self):
        for part in (".codex", ".agents", ".Claude", ".gemini", "codex-runtimes", "OpenAI.Codex_2p2nqsd0c76g0"):
            self.assertTrue(skill_host.storage_component(part), part)
        for part in ("src", "codex", "claude", "agents"):
            self.assertFalse(skill_host.storage_component(part), part)
        self.assertEqual(skill_host.host_directory_names(), {".codex", ".agents", ".claude", ".gemini"})
        self.assertEqual(skill_host.session_environment_names(), ("CODEX_THREAD_ID", "CODEX_SESSION_ID", "CLAUDE_CODE_SESSION_ID", "GEMINI_SESSION_ID"))
        self.assertEqual(skill_host.all_host_homes({}), (HOME / ".codex", HOME / ".claude", HOME / ".gemini"))

    def test_standalone_installer_rows_match_the_owner(self):
        self.assertEqual(tuple(installer.HOSTS), skill_host.host_names())
        self.assertEqual(installer.HOST_ENVIRONMENT, skill_host.HOST_ENVIRONMENT)
        for name, row in skill_host.HOSTS.items():
            copy = installer.HOSTS[name]
            self.assertEqual(copy["home"], (row["home_environment"], row["home_environment_holds_parent"], row["home_directory"]), name)
            self.assertEqual((copy["root"], copy["root_in_host_home"], copy["layout"], copy["registry"]),
                             (row["skills_root"], row["skills_root_in_host_home"], row["pack_layout"], row["pack_registry"]), name)
            self.assertEqual((copy["marker"],) if copy["marker"] else (), row["markers"], name)
            self.assertEqual(installer.skills_root(name, {}), skill_host.user_skills_root(name, {}).resolve(), name)
        for environment in ({}, {"CLAUDECODE": "1"}, {"GEMINI_CLI": "1"}, {"QIN_SKILL_HOST": "codex", "CLAUDECODE": "1"}):
            self.assertEqual(installer.detect_host(environment), skill_host.current_host(environment, OUTSIDE), environment)

    def test_every_host_row_defines_the_same_values(self):
        codex = set(skill_host.HOSTS["codex"])
        for name, row in skill_host.HOSTS.items():
            self.assertEqual(set(row), codex, name)
            self.assertEqual(set(installer.HOSTS[name]), set(installer.HOSTS["codex"]), name)

    def test_every_skill_entry_and_the_host_table_name_each_host(self):
        self.assertEqual(len(SKILLS), 8)
        for skill in SKILLS:
            entry = (ROOT / skill / "SKILL.md").read_text(encoding="utf-8")
            rule = next((line for line in entry.splitlines() if line.startswith("Before every change on ")), "")
            self.assertIn("Codex, Claude Code or Gemini", rule, skill)
            self.assertIn("skill-host-switch.md#change-every-host-together", rule, skill)
            self.assertIn("references/credentials.md", rule, skill)
        routing = (ROOT / "task-analyze-skill/references/global-skill-routing.md").read_text(encoding="utf-8")
        for target in ("credentials.md", "skill-host-switch.md#change-every-host-together"):
            self.assertIn(target, routing)
        table = (ROOT / "code-skill/references/skill-host-switch.md").read_text(encoding="utf-8")
        self.assertIn("| Item | " + " | ".join(row["label"] for row in skill_host.HOSTS.values()) + " |", table)
        for row in skill_host.HOSTS.values():
            for value in (row["home_environment"], row["global_guidance"], *row["session_environment"], *row["markers"]):
                self.assertIn(f"`{value}`", table, value)

    def test_new_skills_and_rules_are_routed_to_every_agent_and_system(self):
        heading = "## Write Skills and rules for every platform\n"
        rule = (ROOT / "code-skill/references/skill-host-switch.md").read_text(encoding="utf-8").split(heading, 1)[1].split("\n## ", 1)[0]
        scope = rule.strip().split("\n", 1)[0]
        names = [row["label"] for row in skill_host.HOSTS.values()] + ["Windows", "macOS", "Linux"]
        for name in names:
            self.assertIn(name, scope)
        for row in skill_host.HOSTS.values():
            self.assertIn(f"`{row['project_skills']}`", rule)
        for path in ("management-skill/SKILL.md", "task-analyze-skill/references/global-skill-routing.md",
                     "task-analyze-skill/assets/global-agents-entry-rule.md"):
            text = (ROOT / path).read_text(encoding="utf-8")
            line = next((line for line in text.splitlines() if "skill-host-switch.md#write-skills-and-rules-for-every-platform" in line), "")
            for name in names:
                with self.subTest(path=path, name=name):
                    self.assertIn(name, line)
        description = (ROOT / "management-skill/SKILL.md").read_text(encoding="utf-8").split("---", 2)[1]
        self.assertIn("Create", description)
        for name in names:
            self.assertIn(name, description)

    def test_new_host_locations_go_through_the_owner(self):
        found = {}
        for skill in SKILLS:
            for path in sorted((ROOT / skill / "scripts").glob("*.py")):
                relative = path.relative_to(ROOT).as_posix()
                found[relative] = len(HOST_LITERAL.findall(path.read_text(encoding="utf-8")))
        found.pop("code-skill/scripts/skill_host.py")
        added = {path: count for path, count in found.items() if count > KNOWN_HOST_LITERALS.get(path, 0)}
        self.assertEqual(added, {}, "Read host locations from code-skill/scripts/skill_host.py so Codex, Claude Code and Gemini stay aligned.")

    def test_command_prints_the_requested_row(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.dict(skill_host.os.environ, {"CLAUDE_CONFIG_DIR": ""}):
            self.assertEqual(skill_host.main(["--host", "claude"]), 0)
        described = json.loads(output.getvalue())
        self.assertEqual((described["host"], described["label"], described["pack_layout"]), ("claude", "Claude Code", "plugin"))
        self.assertEqual(described["global_guidance"], str(HOME / ".claude" / "CLAUDE.md"))


if __name__ == "__main__":
    unittest.main()
