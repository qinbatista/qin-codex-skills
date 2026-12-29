# Git working modes

These defaults apply to every Git repository whose project sets no Git rules of its own. Here `main` means the repository's primary branch under any name, such as `master`, and `dev` means its integration branch, such as `develop`. The helper reports both real names.

## Contents

- [Project rules come first](#project-rules-come-first) and [read the repository](#read-the-repository)
- [Open with the branch notice](#open-with-the-branch-notice) and [resolve leftovers](#resolve-leftovers-before-new-work)
- [Fast mode](#fast-mode), [Team mode](#team-mode) and [Worktree mode](#worktree-mode)
- [Combine modes](#combine-modes) and [finish clean](#finish-clean)

## Project rules come first

A project has Git rules when its guidance, contribution guide, branch protection, review process or CI names the branches, reviews or delivery route to use. Follow them for branching, review and landing. Everything they leave open still applies:

- Open with the [branch notice](#open-with-the-branch-notice). Write its first line for the branch those rules require and replace the mode with `📘 Project rule` and the rule in a few words.
- Leave a branch that those rules keep open for review as it is. Never rebase, land or delete it.
- Commit and push every saved unit to the branch those rules allow.
- [Finish clean](#finish-clean).

## Read the repository

Run [git_mode.py](../scripts/git_mode.py) from the Skills root before the first edit, at resume and before reporting completion. Use `python3 -B` on macOS and Linux and `py -3 -B` on Windows.

```text
python3 -B workflow-skill/scripts/git_mode.py inspect --repo ROOT
python3 -B workflow-skill/scripts/git_mode.py inspect --repo ROOT --fetch --require-clean
```

It changes no branch or file. `--fetch` updates remote-tracking refs and reports the ones the remote has deleted. `--require-clean` exits 1 while a leftover remains. The JSON gives:

| Field | Meaning |
| --- | --- |
| `mode` | The default mode: `fast`, `team` or `worktree` |
| `notice` | The first line of the opening notice |
| `primary`, `integration`, `lands_on` | The real branch names and where finished work lands |
| `ahead`, `behind`, `behind_base` | Distance from the upstream and from the base |
| `leftovers` | What must be resolved before the task ends. `clean` is true when the list is empty |
| `attention` | What needs a decision or a sync but may stay |

The helper only reads Git. You decide whether project rules exist and whether the request asks for another mode.

Read Git state with the helper and `git` commands such as `git config --get` and `git rev-parse`. Never open a file inside `.git` with a file tool. Some hosts refuse that read and end the whole task.

## Open with the branch notice

Send two short lines in the user's language before the first edit of every task, above the [edit tree](../../task-analyze-skill/SKILL.md#announce-edit-paths).

```text
🌿 main → origin/main · ⚡ Fast mode
✏️ Raise the double-jump height in level 2
```

1. The helper's `notice`: the branch the edit lands on, the worktree folder when linked, the upstream and the mode. `--language zh` prints it in Chinese.
2. One emoji and a few words that say what this task changes.

In any other language translate the mode name and the notes yourself. Keep branch and folder names unchanged. When the task needs a new branch, a worktree or a switch, name the planned one in the notice before you create or switch. The helper reports only what exists, so write that line yourself in the same format and mark a new branch as not published yet. Send the first line again whenever the branch, worktree or mode changes later. A read-only task sends the first line only. Right after the notice, list each leftover you found and how you will resolve it. Add nothing when there is none.

## Resolve leftovers before new work

An earlier task that stopped midway is the only acceptable source of unclean state. Resolve every `leftovers` entry and decide every `attention` entry before new edits.

| Finding | Do |
| --- | --- |
| `uncommitted` | Leave files that a running session is changing and name that owner. A live process in that checkout marks one, and so do files changed in the last 10 minutes when another session may be open. `idle_minutes` counts from the newest changed file. The helper's `commit` action is for finished work: verify it, then commit and push it. Remove generated junk and add its ignore rule. Ask about unfinished or unclear work and leave it untouched |
| `unpushed` | Run the delivery checks and push now |
| `operation` | [Finish or abort](../SKILL.md#resolve-integration-conflicts) the stopped rebase, merge or cherry-pick |
| `merged-branch`, `merged-worktree`, `stale-worktree`, `stale-tracking` | Delete it. Confirm no session uses the worktree. Remove the worktree, local branch, remote copy and tracking ref, then read back their absence |
| `unmerged-branch`, `stash` | Ask, unless project rules keep the branch open for review |
| `open-feature`, `behind-base` | Sync a feature under [Worktree mode](#worktree-mode). Leave a review branch as it is |
| `idle-worktree`, `detached-worktree` | Leave it while its session or verification runs. Remove it once that has ended |
| `wrong-branch` | Switch to `dev` before editing |

Ask once, in a single question that lists each item with its branch, file count and age. Offer three choices: finish and deliver it, keep it on its own pushed branch, or discard it. Discarding work that exists nowhere else always needs the user's choice. Continue the requested task on paths the question does not affect. Never fold a leftover into the new task's commit.

## Fast mode

Use it when the repository has one lasting branch and the request is an ordinary change.

1. Edit in the primary checkout on `main`. First fetch and fast-forward, or replay unpublished local commits under [linear updates](../SKILL.md#linear-local-updates).
2. Verify at the smallest real boundary. When the check passes, commit and push to `main` at once.
3. Take a temporary task worktree instead when the check is slow or costly, when a half-done state must stay off `main`, or when another task or session edits the same files or generated outputs. Create it under [worktree isolation](../SKILL.md#worktree-isolation) and push each unit to its branch.
4. When the worktree's work passes, rebase it onto the fetched `main`, fast-forward `main`, push and verify. Remove the worktree and its branch in the same task.

No branch outlives its task.

## Team mode

Use it when `dev` exists beside `main`, or the user says several people share the repository. Create `dev` from the fetched `main` only when the user asks for this mode.

1. Every edit, commit and push targets `dev`. Work as in [Fast mode](#fast-mode) with `dev` in place of `main`. A temporary worktree starts at the fetched `dev`.
2. From a checkout on `main`, switch to `dev` first, or work in a worktree at `dev`. When only the remote has `dev`, create the local branch with `git switch -c dev --track <remote>/dev`. Leave the checkout on `dev` and say so.
3. Other people push to `dev`. Fetch before editing and before each push. Replay only your own unpublished commits. Never rewrite `dev` or `main`.
4. `main` moves only by promotion, and each promotion needs one confirmation. The user's own request to release or merge to `main` is that confirmation. Otherwise deliver on `dev`, say that `main` is unchanged, and ask only when the task requires the change on `main`. State the commit count and both tips in the question.
5. Promote by fast-forward. Fetch both branches, check that `main` is an ancestor of `dev`, run the [history check](../scripts/check_linear_history.py), push the `dev` tip to `main` and verify the remote. When `main` holds commits that `dev` lacks, list them and ask before rewriting either branch.

`main` and `dev` are lasting branches. Never delete them.

## Worktree mode

Use it when the user wants to try, test or keep developing a feature apart from the main line, or when the session already runs in a feature worktree. Typical requests are “I want to test this idea” and “build the new feature and keep debugging it”.

1. Use the worktree the user or the host already opened. Otherwise create one at the freshly fetched base under [branch ownership](../SKILL.md#git-branch-ownership). The base is `main`, or `dev` in Team mode. Name the branch after the feature, such as `feature/boss-fight`. Use the host's worktree tool when it opens worktrees of this repository. Otherwise use a sibling folder named `<repository>-<feature>`, such as `game-boss-fight`.
2. Tell the user the feature branch, its folder and its base, and that the base stays unchanged until they say the feature is ready. Then start.
3. Commit and push every unit to the feature branch. Set its upstream on the first push with `git push -u <remote> <feature>`.
4. Keep it current. At each start and resume, before each push and whenever the base moves, fetch the base. When `behind_base` is above zero, rebase the feature onto the fetched tip with the [linear update](../SKILL.md#linear-local-updates) rebase command and rerun the affected check.
5. Publish the rebased feature with `git push --force-with-lease=refs/heads/<feature>:<old-remote-tip> <remote> <new-tip>:refs/heads/<feature>`. This is the only replacement of a published branch. It requires that the old remote tip is an ancestor of the tip before the rebase, so nobody else's commits are lost. Never use it on `main`, `dev`, a protected branch or a branch another person pushes to.
6. An open feature may stay between tasks. Each task still ends with its worktree clean, its branch pushed and its base synced.
7. Land it only when the user says it is ready. Rebase onto the fetched base, verify, fast-forward the base in its own checkout, push and verify the remote. In Team mode it lands on `dev`, and `main` still needs its confirmation.
8. After landing, remove the worktree, the local branch, the remote branch and the tracking ref, and read back their absence. Release a host-managed worktree through that host. Report it as pending with its owner when the session runs inside it.

Delete an abandoned experiment only on the user's word.

## Combine modes

Choose the mode for each task. When it differs from the helper's default or changes during the task, tell the user the mode and the reason in one sentence, then continue without waiting.

| Request | Mode |
| --- | --- |
| “Fix the typo in the shop title” in a repository with only `main` | Fast, on `main` |
| “I want to build a new boss fight and keep debugging it” | Worktree from `main`. Say so, then start |
| The same request where `dev` exists | Worktree from `dev`. It lands on `dev` |
| A quick fix while a feature worktree is open | Fast on `main` in the primary checkout, then rebase the feature onto the new `main` |
| Two tasks that change the same files | The second one takes a temporary worktree |
| “Release it” where `dev` exists | Team promotion. The request is the confirmation |

## Finish clean

A task is finished only when Git is clean. Before reporting completion:

1. Run the helper with `--fetch --require-clean`.
2. Resolve every remaining leftover. For one that must stay, report its exact ref or path, its owner and the reason.
3. Close with one line that names the branch, the verified remote commit and the clean state. When something must stay, replace the clean mark with `⏳` and that item. The helper still exits 1 for an item that waits for the user's answer. That exit is expected and the `⏳` line reports it.

```text
✅ main → origin/main @ 1a2b3c4 · 🧹 clean
✅ main → origin/main @ 1a2b3c4 · ⏳ enemy.txt waits for your answer
```

When the user stops a task midway, push the commits already made and say in one line what is unfinished and where. The next task resolves it first.
