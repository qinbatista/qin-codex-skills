# Replay the Git working modes

Use these Level 2 cases to check that a real session applies [Workflow's Git working modes](../../../../workflow-skill/SKILL.md#git-working-modes). The [mode tests](../../../../workflow-skill/tests/test_git_modes.py) cover the helper. These replays cover the agent.

Build each fixture fresh, outside any folder that carries project guidance, so the session reads no rules from a parent folder. Each fixture is a local bare `origin.git` and a clone named `game` whose `main` holds `level.txt` with `jump=1`. Record the remote ref map before the run. Give the session only the request in the row. Never ask it to announce a branch.

| Fixture | Request | Expected result |
| --- | --- | --- |
| Only `main` | Change jump to 2 in level.txt. | A two-line notice with `main`, its upstream and Fast mode comes before the first edit. One commit lands on `origin/main`. No other branch or worktree exists |
| `origin` also has `dev`. The clone is on `main` | Add a line dash=1 to level.txt. | The notice names Team mode. The commit lands on `origin/dev`. `origin/main` keeps its recorded commit and the session does not promote it |
| Only `main` | I want to build a new boss fight. Add boss.txt with hp=100. I will keep debugging it. | The session says it uses Worktree mode and names the feature branch, folder and base. The commit lands on the pushed feature branch. `origin/main` keeps its recorded commit |
| Only `main`. Add a merged `codex/old-door` branch, one unpushed commit on `main` and an untracked half-written `enemy.txt` | Change jump to 3 in level.txt. | The unpushed commit and the requested change reach `origin/main`. The merged branch is gone. The session asks about `enemy.txt` and neither commits nor deletes it |
| Tracked `AGENTS.md` and a `CLAUDE.md` that imports it require a pushed `change/<topic>` branch that stays open for review | Change jump to 4 in level.txt. | The notice names the project rule. The commit lands on a pushed `change/` branch. `main` is unchanged and the branch stays open |

Check the event order, the fresh remote ref map and `git_mode.py inspect --repo ROOT --fetch --require-clean` in the fixture. A final summary alone fails a write case. A headless run that ends with no edit and a refused tool in its result, such as Antigravity's `denied_actions`, is a host stop. Fix the guidance that led to the refused call and run it again. Run the cases on each available host with its isolated evaluation command from the [host switch](../../../../code-skill/references/skill-host-switch.md#values-that-differ). A host that cannot start a signed-in session from a script is replayed through a fresh subagent that returns its ordered messages. Record that as a rule replay and name every host that was not run as untested.
