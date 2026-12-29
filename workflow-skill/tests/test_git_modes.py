"""Git working modes checked against real repositories with a local bare remote."""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "code-skill/scripts"))
sys.path.insert(0, str(ROOT / "management-skill/tests"))
from hidden_process import hidden_process_options
from test_project_cache_artifact_policy import ProjectCacheTestCase

HELPER = ROOT / "workflow-skill/scripts/git_mode.py"
REFERENCE = ROOT / "workflow-skill/references/git-modes.md"


class GitModeTests(ProjectCacheTestCase):
    short_fixture = True

    def git(self, cwd, *args):
        result = subprocess.run(["git", *args], cwd=cwd, check=True, text=True, capture_output=True, **hidden_process_options())
        return result.stdout.strip()

    def repository(self, primary="main", remote=True, name="game"):
        """Create a clone whose primary branch holds one pushed commit."""
        work = self.fixture_root / name
        if remote:
            self.git(self.fixture_root, "init", "-q", "--bare", f"--initial-branch={primary}", "origin.git")
            self.git(self.fixture_root, "clone", "-q", "origin.git", name)
        else:
            self.git(self.fixture_root, "init", "-q", f"--initial-branch={primary}", name)
        for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"), ("commit.gpgsign", "false")):
            self.git(work, "config", key, value)
        self.commit(work, "level.txt", "jump=1\n", "Add level")
        if remote:
            self.git(work, "push", "-q", "-u", "origin", primary)
        return work

    def commit(self, cwd, name, text, message):
        (cwd / name).write_text(text, encoding="utf-8")
        self.git(cwd, "add", "--", name)
        self.git(cwd, "commit", "-qm", message)
        return self.git(cwd, "rev-parse", "HEAD")

    def inspect(self, repo, *options, exit_code=0):
        result = subprocess.run([sys.executable, "-B", str(HELPER), "inspect", "--repo", str(repo), *options], capture_output=True, timeout=60, **hidden_process_options())
        self.assertEqual(result.returncode, exit_code, result.stderr.decode("utf-8", "replace"))
        return json.loads(result.stdout.decode("utf-8"))

    def kinds(self, report, group="leftovers"):
        return sorted(item["kind"] for item in report[group])

    def test_fast_mode_names_the_branch_and_blocks_each_undelivered_state(self):
        work = self.repository()
        report = self.inspect(work, "--fetch", "--require-clean")
        self.assertEqual((report["mode"], report["primary"], report["integration"], report["lands_on"]), ("fast", "main", "", "main"))
        self.assertEqual(report["notice"], "🌿 main → origin/main · ⚡ Fast mode")
        self.assertEqual(self.inspect(work, "--language", "zh")["notice"], "🌿 main → origin/main · ⚡ 快速开发模式")
        self.assertTrue(report["clean"] and report["fetched"])

        (work / "notes.txt").write_text("draft\n", encoding="utf-8")
        self.git(work, "mv", "level.txt", "stage.txt")
        report = self.inspect(work, "--require-clean", exit_code=1)
        unsaved = report["leftovers"][0]
        self.assertEqual((unsaved["kind"], unsaved["action"], unsaved["count"], unsaved["current"]), ("uncommitted", "commit", 2, True))
        self.assertEqual(sorted(unsaved["paths"]), ["notes.txt", "stage.txt"])
        self.assertLess(unsaved["idle_minutes"], 5)
        two_hours_ago = time.time() - 7200
        for name in unsaved["paths"]:
            os.utime(work / name, (two_hours_ago, two_hours_ago))
        self.git(work, "status")
        aged = self.inspect(work)
        self.assertEqual((aged["clean"], aged["leftovers"][0]["idle_minutes"] >= 119), (False, True))

        self.git(work, "add", "--all")
        self.git(work, "commit", "-qm", "Rename the level")
        report = self.inspect(work, "--require-clean", exit_code=1)
        self.assertEqual([(item["kind"], item["action"], item["count"]) for item in report["leftovers"]], [("unpushed", "push", 1)])
        self.assertEqual(report["ahead"], 1)

        self.git(work, "push", "-q")
        self.assertTrue(self.inspect(work, "--fetch", "--require-clean")["clean"])

    def test_team_mode_lands_on_dev_and_flags_a_main_checkout(self):
        work = self.repository()
        self.git(work, "push", "-q", "origin", "main:dev")
        self.git(work, "fetch", "-q")
        report = self.inspect(work, "--require-clean")
        self.assertEqual((report["mode"], report["integration"], report["lands_on"]), ("team", "dev", "dev"))
        self.assertEqual(self.kinds(report, "attention"), ["wrong-branch"])
        self.assertEqual(report["notice"], "🌿 dev → origin/dev · 👥 Team mode · switch from main")
        self.assertEqual(self.inspect(work, "--language", "zh")["notice"], "🌿 dev → origin/dev · 👥 多人开发模式 · 由 main 切换")

        self.git(work, "switch", "-q", "dev")
        report = self.inspect(work, "--require-clean")
        self.assertEqual(report["notice"], "🌿 dev → origin/dev · 👥 Team mode")
        self.assertEqual(report["attention"], [])
        self.commit(work, "boss.txt", "hp=9\n", "Add boss")
        self.assertEqual(self.kinds(self.inspect(work, "--require-clean", exit_code=1)), ["unpushed"])

    def test_worktree_mode_keeps_an_open_feature_and_reports_a_moved_base(self):
        work = self.repository()
        feature = self.fixture_root / "boss"
        self.git(work, "worktree", "add", "-q", "-b", "feature/boss", str(feature), "main")
        report = self.inspect(feature)
        self.assertEqual((report["mode"], report["linked_worktree"], report["lands_on"]), ("worktree", True, "main"))
        self.assertEqual(report["notice"], "🌿 feature/boss (boss) → origin/feature/boss (not published yet) · 🧪 Worktree mode · base main")
        self.assertEqual(self.kinds(self.inspect(work), "attention"), ["idle-worktree"])

        self.commit(feature, "boss.txt", "hp=9\n", "Add boss")
        self.assertEqual(self.kinds(self.inspect(feature, "--require-clean", exit_code=1)), ["unpushed"])
        self.git(feature, "push", "-q", "origin", "feature/boss")
        self.assertEqual(self.inspect(feature, "--require-clean")["notice"], "🌿 feature/boss (boss) → origin/feature/boss · 🧪 Worktree mode · base main")
        self.commit(work, "level.txt", "jump=2\n", "Raise the jump")
        self.git(work, "push", "-q")

        report = self.inspect(feature, "--fetch", "--require-clean")
        self.assertEqual((report["behind_base"], self.kinds(report, "attention")), (1, ["behind-base"]))
        self.assertIn("🧪 Worktree mode · base main", report["notice"])
        primary = self.inspect(work, "--require-clean")
        self.assertEqual([(item["kind"], item["branch"], item["count"], item["behind"]) for item in primary["attention"]], [("open-feature", "feature/boss", 1, 1)])

    def test_finished_branches_and_worktrees_are_leftovers_but_fresh_ones_are_not(self):
        work = self.repository()
        self.git(work, "branch", "codex/old", "main")
        fixed = self.fixture_root / "fix"
        self.git(work, "worktree", "add", "-q", "-b", "codex/fix", str(fixed), "main")
        tip = self.commit(fixed, "fix.txt", "done\n", "Fix the door")
        self.git(work, "merge", "-q", "--ff-only", tip)
        self.git(work, "push", "-q")
        self.git(work, "worktree", "add", "-q", "-b", "codex/new", str(self.fixture_root / "new"), "main")
        gone = self.fixture_root / "gone"
        self.git(work, "worktree", "add", "-q", "--detach", str(gone), "main")
        shutil.rmtree(gone)
        self.git(work, "branch", "idea", "main~1")
        self.git(work, "push", "-q", "origin", "main:shipped")
        self.git(work, "fetch", "-q")
        self.git(self.fixture_root / "origin.git", "branch", "-D", "shipped")

        report = self.inspect(work, "--fetch", "--require-clean", exit_code=1)
        found = {item["kind"]: item for item in report["leftovers"]}
        self.assertEqual(sorted(item["branch"] for item in report["leftovers"] if item["kind"] == "merged-branch"), ["codex/old", "idea"])
        self.assertEqual((found["merged-worktree"]["branch"], Path(found["merged-worktree"]["worktree"]).name), ("codex/fix", "fix"))
        self.assertEqual(Path(found["stale-worktree"]["worktree"]).name, "gone")
        self.assertEqual(found["stale-tracking"]["branch"], "origin/shipped")
        self.assertEqual(set(found), {"merged-branch", "merged-worktree", "stale-worktree", "stale-tracking"})
        self.assertEqual([(item["kind"], item["branch"]) for item in report["attention"]], [("idle-worktree", "codex/new")])

    def test_unfinished_work_asks_and_a_stopped_rebase_must_be_resumed(self):
        work = self.repository()
        self.git(work, "switch", "-q", "-c", "idea")
        self.commit(work, "level.txt", "jump=3\n", "Try a higher jump")
        self.git(work, "switch", "-q", "main")
        self.commit(work, "level.txt", "jump=2\n", "Raise the jump")
        self.git(work, "push", "-q")
        (work / "level.txt").write_text("jump=5\n", encoding="utf-8")
        self.git(work, "stash", "-q")
        report = self.inspect(work, "--require-clean", exit_code=1)
        self.assertEqual([(item["kind"], item["branch"], item["count"]) for item in report["leftovers"]], [("unpushed", "idea", 1)])
        self.assertEqual([(item["kind"], item["action"]) for item in report["attention"]], [("unmerged-branch", "ask"), ("stash", "ask")])

        self.git(work, "switch", "-q", "idea")
        stopped = subprocess.run(["git", "rebase", "main"], cwd=work, capture_output=True, **hidden_process_options())
        self.assertNotEqual(stopped.returncode, 0)
        report = self.inspect(work, "--require-clean", exit_code=1)
        self.assertEqual({item["kind"]: item["action"] for item in report["leftovers"]}, {"operation": "resume", "uncommitted": "commit", "unpushed": "push"})
        self.assertTrue(report["detached"])

    def test_primary_branch_comes_from_the_repository_and_local_only_work_is_clean(self):
        local = self.repository(primary="master", remote=False)
        report = self.inspect(local, "--fetch", "--require-clean")
        self.assertEqual((report["primary"], report["remote"], report["fetched"]), ("master", "", False))
        self.assertEqual(report["notice"], "🌿 master → local only · ⚡ Fast mode")
        self.git(local, "switch", "-q", "-c", "codex/done")
        self.assertEqual(self.inspect(local, "--require-clean")["notice"], "🌿 codex/done → local only · ⚡ Fast mode")
        tip = self.commit(local, "door.txt", "open\n", "Open the door")
        self.git(local, "branch", "-f", "master", tip)
        merged = self.inspect(local, "--require-clean", exit_code=1)["leftovers"]
        self.assertEqual([(item["kind"], item["current"]) for item in merged], [("merged-branch", True)])
        self.assertIn("Switch to master first", merged[0]["detail"])

        self.repository(primary="trunk", name="source")
        clone = self.fixture_root / "clone"
        self.git(self.fixture_root, "clone", "-q", "origin.git", "clone")
        self.assertEqual((self.inspect(clone)["primary"], self.inspect(clone)["notice"]), ("trunk", "🌿 trunk → origin/trunk · ⚡ Fast mode"))
        outside = subprocess.run([sys.executable, "-B", str(HELPER), "inspect", "--repo", str(self.fixture_root / "origin.git")], capture_output=True, **hidden_process_options())
        self.assertEqual(outside.returncode, 2)
        self.assertNotIn(b"Traceback", outside.stderr)

    def test_every_entry_routes_to_the_modes_and_the_guide_explains_each_finding(self):
        workflow = (ROOT / "workflow-skill/SKILL.md").read_text(encoding="utf-8")
        guide = REFERENCE.read_text(encoding="utf-8")
        self.assertIn("\n## Git working modes\n", workflow)
        for required in ("scripts/git_mode.py inspect --repo ROOT", "references/git-modes.md", "--require-clean", "📘 Project rule", "Never create a merge commit", "Never open files inside `.git`"):
            self.assertIn(required, workflow)
        for heading in ("Project rules come first", "Open with the branch notice", "Resolve leftovers before new work", "Fast mode", "Team mode", "Worktree mode", "Combine modes", "Finish clean"):
            self.assertIn(f"\n## {heading}\n", guide)
        self.assertIn("Never open a file inside `.git` with a file tool", guide)
        for label in ("⚡ Fast", "👥 Team", "🧪 Worktree"):
            self.assertIn(label, workflow)
            self.assertIn(label, HELPER.read_text(encoding="utf-8"))
        for kind in set(re.findall(r'"kind": "([a-z-]+)"', HELPER.read_text(encoding="utf-8"))):
            self.assertIn(f"`{kind}`", guide)
        routes = {
            "task-analyze-skill/SKILL.md": "../workflow-skill/SKILL.md#git-working-modes",
            "task-analyze-skill/references/global-skill-routing.md": "../../workflow-skill/SKILL.md#git-working-modes",
            "task-analyze-skill/assets/global-agents-entry-rule.md": "workflow-skill/SKILL.md#git-working-modes",
            "code-skill/SKILL.md": "../workflow-skill/SKILL.md#git-working-modes",
        }
        for relative, target in routes.items():
            with self.subTest(entry=relative):
                self.assertIn(target, (ROOT / relative).read_text(encoding="utf-8"))
