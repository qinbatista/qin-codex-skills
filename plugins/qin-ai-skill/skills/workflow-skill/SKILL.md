---
name: workflow-skill
description: "Use for any Git repository edit, immediate scoped commits and pushes, pulls, merges, rebases, pull requests and remote verification. Coordinate parallel assignments, Monitor Mode, task resources and requested Cache cleanup."
---

# Workflow

Grouped installs run `python3 -IB "../management-skill/scripts/skill_pack_update.py" use` here first unless offline, read-only or updates are disabled. Reopen on `updated`. Continue locally on failure.

Before every change on Codex, Claude Code or Gemini, apply the [host switch](../code-skill/references/skill-host-switch.md#change-every-host-together) and [credential rules](../code-skill/references/credentials.md).

Before writing project files, [show the edit tree](../task-analyze-skill/SKILL.md#announce-edit-paths). Confirm the notice covers each path and action before making that change. If the plan changes, show only the revised branches first. Keep temporary cleanup planning separate.

Before editing any Git repository, choose the [Git working mode](#git-working-modes), resolve what its helper reports and tell the user the branch in its two-line notice. Then check [branch ownership](#git-branch-ownership). An edit request includes [immediate commit and push](#immediate-commit-and-push) even when the user never mentions Git. Use [linear updates](#linear-local-updates) for integration, including merge requests.

Before implementation or payload writes, make the [unit cleanup plan](references/project-cache-artifact-policy.md#plan-before-producing-files). Record purpose, deletion set, final destinations and any exact retained inputs with consumers and end conditions. Default to releasing all scratch. Avoid shared pools, convenience backups and speculative copies. Keep source, deliverables and native runtime or assets with their owners. Apply the [project Cache artifact policy](references/project-cache-artifact-policy.md) before writes.

Allocate fresh producer-owned `Cache/temp-<task-key>-<run-id>/` scratch from the first write of each request or test/build/package/deploy unit. A unit that writes no scratch allocates no run. Any generic temporary file/folder, CLI test directory, command output, screenshot, or video/recording with no other explicitly declared destination MUST go inside `Cache/temp-<task>/`—never invent ad-hoc `Delivery/`, `Deliver/`, `Outputs/`, `Recordings/`, or `Documentation/GameplayReview/` folders. A requested generator's required Cache is in scope. Keep receiving-project output and tests in their own project Cache. Write intermediates and test output directly to the new run, including for producers in `remote-*`. Reserve `Cache/remote-*` for exact files in a Git-tracked contract with a lasting consumer and verified synchronization route. Default uncertain output to `temp-*`.

Use the [disposable CLI working directory](references/project-cache-artifact-policy.md#disposable-cli-working-directory) for one-off commands and tests. Their actual working directory and temporary source copies belong in the registered run. Preserve Codex chat text and close task-only CLI sessions through their owner.

Task completion includes releasing the resources the task acquired. From preparation onward, keep the exact handles of owned jobs, processes, allocations, tabs and files. Share ownership with dependent tools and delegates. [Clean up each step](references/task-resource-lifecycle.md#clean-up-each-step) when its last consumer finishes. Before reporting completion, use the [final leftover check](references/ending-resource-audit.md#check-and-reclaim-task-leftovers) to verify release or name the remaining owner and reason.

Apply [Task Analyze](../task-analyze-skill/SKILL.md) for naming, the opening brief and [action completion](../task-analyze-skill/SKILL.md#complete-action-requests) through verification and delivery. Track actual Skill use across branches for [one final report](../task-analyze-skill/SKILL.md#mandatory-visible-skill-reporting).

Use the [shared readable UI rules](references/readable-ui.md) for all UI and visual presentation work, including websites, PDF reports, documents and slide presentations, even without code changes or when another Skill renders or exports.

For image generation, edits, retries or batches, follow [image generation and closure](references/image-generation.md) for browser entry, work during generation, download handoff and bounded cleanup.

## Long text and machine logs

Use [bounded text and log reading](references/text-and-log-reading.md) for long text, build/test output and errors. Start chronological logs at the last page, move back as needed and search specific terms with bounded context.

## Browser testing

For any browser-based test, prefer the Codex or ChatGPT built-in browser surface. On Claude Code or Gemini, that surface is the built-in browser in the [host switch](../code-skill/references/skill-host-switch.md#values-that-differ). Use a named external browser only when the user explicitly requests that browser. If the built-in browser is unavailable, record that limitation and do not silently switch browsers or present a fallback as equivalent evidence. Keep task-created browser surfaces hidden unless the user asks to show them; retain user-opened and shared surfaces.

## Keep work moving

Start ready independent work through concurrent tools or authorized subagents. For [parallel assignments](references/work-handoffs.md#define-one-assignment), separate writable paths, agree on a shared acceptance check and give integration to one owner. Two modules that regenerate the same manifest share a writer. Serialize prerequisites, shared mutations and authorization. Prepare downstream work during waits and [check the combined result](references/work-handoffs.md#check-the-combined-result) before releasing active inputs.

Prefer completion events. Use bounded checks with backoff while independent work proceeds. If a check budget expires or a client stays stale, record the job, latest authoritative state and next recovery action. Continue through service status, a supported wait or another viable recovery path. After a timeout, look up the original request by its job ID, commit or output identity. Resume an accepted job. Retry a write only after confirming it did not land or establishing that the same request can be replayed safely. Apply Task Analyze's blocker rule once no useful authorized action remains.

An authoritative receipt proves submission. If submission is the goal, allow one immediate and one bounded final readback. For backend completion, follow the job to its authoritative final state and verify its output. Start dependent work when its own evidence and authorization requirements are met. Release status tabs once another verified route supplies the result.

## Monitor Mode

Use [Monitor Mode](references/monitor-mode.md) for requested chat monitoring or work that needs ongoing supervision and repeated verification. Keep this chat as monitor. Create authorized workers only for independently owned modules in the same project. Shared modules, functions and mutable owners stay here with coordinated writes and authorized subagents.

Check every five minutes or earlier for completion or actionable failure. Compare progress with scope, Skills, exact-project memory and evidence. Send brief steering only for concrete deviations or blockers. Stop confirmed out-of-scope work through supported controls, or request a pause and verify acknowledgement if only messaging is available. Verify the agreed result before closing supervision.

## Cleanup at every task transition

Use the [Cache cleanup helper](references/cache-cleanup.md#local-index-and-executable-checkpoints) at start, [before every new request or work unit](references/task-resource-lifecycle.md#task-transition-cleanup-checkpoint), at delivery and at finish. Reclaim confirmed unused predecessors before new scratch, builds, packages or tests under standing authorization. An affected resource can remain pending while independent work continues.

Hand off requested final files to their real owner outside scratch. A local package is a deliverable when the user needs it locally. After each verified and reported result, immediately run `checkpoint --phase delivery` and read back absence so completed work leaves no temporary trace. Release consumed packages, exports, git worktrees and intermediates through native owners before delivery cleanup. Preserve only explicitly requested useful review/reuse deliverables, exact necessary active or recovery inputs, and explicit user holds requested directly by the user in conversation. Never mark a completed run `retained` or `user-hold` merely because screenshots, videos, comparisons or reports were linked in chat, or for generic reuse, setup savings or backup insurance. Release holds through the owner after the user ends them.

At current-project startup and finish, read AI-index `cache/README.md` and optional `cache/owners.json`. After cleanup, run Management's `project_ai_index.py cache --project-root ROOT --apply` to replace the bounded ignored `cache/current.json` with current entries. Reference lookups skip cleanup and inventory writes.

Process explicit owners first, then completed or obsolete disposable runs and resumable deletions. Check remaining runs oldest heartbeat first. Abandoned runs require 24 hours without heartbeat or descendant changes and fresh consumer checks. Resume interrupted deletion only from its unchanged original proof. Resolve retention gaps and repair in-scope producers of obsolete entries.

For retries, use the [allocator's continuation command](references/project-cache-artifact-policy.md#separate-executions-and-continuation) with the exact previous run of the same task. Transfer only named inputs to a fresh run. Use the returned environment after verified removal of the predecessor.

After fresh consumer checks, the helper safely unlinks POSIX symlinks and closed FIFO/socket nodes inside the owned run without following or modifying their targets (supporting Unity SDK links and Python venvs). Protect linked ancestors, Windows reparse points/junctions, mounts, hard links and device nodes. Reclaim eligible isolated installations with ordinary symlinks.

Run the leftover check across all tool-owned locations at inline closeout. Keep Codex chats, sessions and databases user-managed. Closeout creates no automatic Ending chat.

## Requested Cache cleanup

For requested Cache, `temp-*`, multi-project or whole-computer cleanup, follow [Cache cleanup](references/cache-cleanup.md). Enumerate exact runs and consumers within scope. Release confirmed disposable Skill-generated support, including eligible legacy `Cache/temp-*` directly under explicit cleanup authorization. Preserve resources with live consumers, including in chats with already completed runs.

For an opted-in [startup countdown](references/cache-cleanup.md#startup-countdown-for-recent-tasks), start one countdown inside the active request after project admission. Continue independent work while it runs. At expiry, look up recent local Codex tasks and inspect the exact runs named by their receipts. Apply the guarded checkpoint to confirmed disposable leftovers and report any pending owner in the current chat.

## Git working modes

Before the first edit in a Git repository, at resume and before reporting completion, run `python3 -B scripts/git_mode.py inspect --repo ROOT` from this Skill's folder. Use `py -3 -B` on Windows. It changes no branch or file. It prints the default `mode`, the `notice` line, where work lands and every finding with its action. `leftovers` block completion. `attention` entries need a decision, a switch or a sync and may stay. Add `--fetch` to refresh the remote-tracking refs and compare with the live remote. Add `--require-clean` at closeout to exit 1 while a leftover remains. Read Git state with the helper and `git` commands only. Never open files inside `.git`, because some hosts refuse that read and end the task. [Git working modes](references/git-modes.md) gives each mode's steps.

A project's own Git rules win. Follow them, name them as the mode with `📘 Project rule`, and still give the notice, push every unit and finish clean. Without project rules use these defaults. `main` is the primary branch under any name and `dev` is the integration branch.

| Mode | Use when | Edit on | Lands on |
| --- | --- | --- | --- |
| ⚡ Fast | The repository has only `main` | `main` in the primary checkout. Take a temporary task worktree when the check is slow or costly, or another task changes the same files | `main`, at once |
| 👥 Team | `dev` exists beside `main` | `dev`, working as in Fast mode | `dev`, at once. `main` only after one confirmation for that promotion |
| 🧪 Worktree | The user wants to try or keep developing a feature apart from `main`, or already works in a feature worktree | The feature's worktree and branch, kept rebased on the latest base | Its own pushed branch. The base only when the user says it is ready |

Choose the mode for each task and combine them. When it differs from the helper's default or changes, tell the user the mode and the reason in one sentence, then start.

- **Notice.** Before the first edit of every task, send two short lines in the user's language above the edit tree: the helper's `notice`, then one emoji and a few words on what changes. Pass `--language zh` for a Chinese notice. In any other language translate the mode name yourself and keep branch names unchanged. When the task needs a new branch, a worktree or a switch, the notice names the planned one before you create or switch. Send the first line again when the branch, worktree or mode changes later. A read-only task sends the first line only.
- **Leftovers first.** List each finding and your plan right after the notice, then [resolve every finding](references/git-modes.md#resolve-leftovers-before-new-work) before new edits. Deliver finished work, delete what is already merged and ask once about unfinished work. Leave files a running session is changing and name that owner.
- **Rebase only.** Integrate by rebase and fast-forward under [linear updates](#linear-local-updates). Never create a merge commit.
- **Finish clean.** No task ends with uncommitted files, unpushed commits, merged branches or finished worktrees. Run the helper with `--fetch --require-clean`, then close with the branch, the verified remote commit and the clean state. The only exception is a user who stops midway. Push what is committed and say what is left and where.

```text
🌿 main → origin/main · ⚡ Fast mode
✏️ Raise the double-jump height in level 2
…
✅ main → origin/main @ 1a2b3c4 · 🧹 clean
```

## Git branch ownership

Choose the delivery policy per repository before creating a branch or committing. Use a team workflow only when the user or applicable project guidance explicitly assigns it to this repository. In that case follow its branch, review and delivery rules. Otherwise use this Skill and the repository's declared destination. A shared computer, account, installed team Skill or incidental mention does not assign ownership. Respect explicit exclusions and local-only requests.

Use a compatible Git client for every authorized operation. Command-line Git and graphical clients apply the same scope, branch, hook, verification, and delivery requirements. Switching clients for routine Git work uses the existing authorization. Honor explicit client choices and operation limits.

- Start each new task branch, including a linked worktree, from the project's designated upstream base. Otherwise use the base of the [working mode](#git-working-modes), which the helper reports as `lands_on`. Continue existing work on its own branch. Follow project rules for review and protected branches. Inspect read-only work in place.
- Immediately before creation, verify the remote identity, fetch the exact primary ref with `git fetch --no-tags <remote> refs/heads/<primary>` and verify `git rev-parse --verify FETCH_HEAD^{commit}` against `git ls-remote --exit-code <remote> refs/heads/<primary>`. Match the complete ref column because archive refs can share the same suffix. If the tips differ, fetch again. Pass that SHA explicitly to `git switch -c <task> <sha>` or `git worktree add -b <task> <path> <sha>`. Verify the new HEAD equals it before editing. A failed fetch or ambiguous primary blocks branch creation. For a repository with no remote, use its verified authoritative local primary. Use the primary checkout directly when isolation is unnecessary.
- Once a task branch is merged, close it immediately in the same task, for every branch name. Verify delivery against the freshly read destination. Prove the exact branch tip is its ancestor, or, for a squash or rebase, match the merged PR's exact head SHA and its landed commit on the destination. A branch that advanced after merge needs a fresh check. Honor a local-only delivery boundary.
- Check worktrees, active changes, open PRs (head and base) and shared consumers. Release the completed clean task worktree through its owner. Delete its published head with `git push --force-with-lease=refs/heads/<task>:<tip> <remote> :refs/heads/<task>`. Delete the verified local branch and stale tracking ref. Check `git worktree list`, local heads, tracking refs and fresh remote heads for absence before reporting completion. Check each local and remote tip independently. Preserve active work, unique undelivered changes, protected refs, release consumers and tags. Report the exact ref and reason for any pending deletion.

For a bulk cleanup, establish the requested checkouts and ref locations first. An unqualified request for all projects starts with the user's local project checkouts. For recent or frequently used projects, use the local project list and recent activity. Inspect local heads and linked worktrees for task refs under any name. Account-wide repository discovery, backup catalogs and deletion of remote branches require explicit scope. Verify personal ownership and include a team repository only when the user explicitly names it or its organization. Apply exclusions before reading or changing refs. Closing this task's own published branch after verified delivery follows the rule above.

## Worktree isolation

- Default to the primary checkout whenever no active writer overlaps your target paths and the [working mode](#git-working-modes) asks for no worktree. Never create redundant task branches or linked worktrees just to inspect or edit files when the primary checkout is clean or disjoint. Before creating any new worktree (authoring or detached verification), run `git worktree list` and `git branch` and first close any already-delivered, merged, or completed idle worktrees and task branches whose consumers have exited.
- Before editing, compare planned paths, generated outputs and dependencies against dirty/staged paths and active owners. Check `git status`, `git diff --cached`, `git worktree list` and active Git operations. Only when isolation is genuinely necessary, create one attached local `codex/<task>` branch and worktree at the exact SHA from [Git branch ownership](#git-branch-ownership). Serialize ref and index writes.
- Consider tracked files, LFS, submodules and recompile/import costs. Use sparse checkout when dependencies allow. Materialize needed inputs only. Keep original caches with their native consumers and avoid copying untracked files, dependencies, builds or whole projects. Follow [worktree lifecycle](references/task-resource-lifecycle.md#worktrees-and-disposable-checkouts) and the owning Git or Codex service.
- Verify in the worktree and [push each unit](#immediate-commit-and-push) to the permitted branch. Amend or squash only task-owned unpublished commits. Correct published changes with a new commit or revert. The one exception is the [feature sync](references/git-modes.md#worktree-mode) of a single-owner feature branch. Where direct integration is authorized, refresh the primary upstream, reconcile overlap, verify and fast-forward in its own checkout. Keep review branches until merge. Preserve the exact committed recovery state on conflict or overlap with an active writer.
- **Immediate detached verification teardown**: A disposable detached verification/build worktree (`git worktree add --detach` inside `Cache/temp-*` for Unity, Xcode, or isolated test builds) must never stay behind after verification completes. Export any required deliverables or recovery receipts outside the worktree, follow [detached worktree teardown](references/task-resource-lifecycle.md#worktrees-and-disposable-checkouts) to clean tool/harness-generated dirt, run `git worktree remove` and `git worktree prune`, verify absence in `git worktree list`, and immediately close the enclosing `Cache/temp-*` run via `task_cache_cleanup.py checkpoint --phase delivery --apply`. Before reporting completion of any task that created or used a branch or worktree, read back `git worktree list` and `git branch` to confirm zero task-owned leftover worktrees or merged branches remain (or report the exact active blocker/user hold).

## Linear local updates

For an authorized branch integration, fetch the destination and pin both tips. Fast-forward when possible. Otherwise replay the selected task commits onto the fetched destination using the rebase command below and fast-forward the destination. Preserve a published source tip by replaying a local copy. For an authorized PR merge use the host's rebase-and-merge method. Never fall back to a merge commit. Opening a PR does not authorize landing it.

Before an ordinary push, run [check_linear_history.py](scripts/check_linear_history.py) with `--repo ROOT --base FETCHED_DESTINATION_SHA --tip CANDIDATE_SHA`. Use full commit hashes. For a new remote branch, check from its verified starting base. The check requires ancestry and rejects merges anywhere in the outgoing range. After pushing, fetch the exact branch and repeat the check with `--verify-remote REMOTE refs/heads/BRANCH` to compare the live push destination and local HEAD with the checked tip. Reconcile any failure. For a host rebase, check the actual landed range and verify the delivered changes.

Require linear incoming and outgoing commit ranges under the shared default, including other contributors' commits. Capture the accepted primary tip before fetching and run `git rev-list --min-parents=2 <accepted-tip>..<fetched-tip>` before integration. A fast-forward can import an existing merge. Before delivery, check `git rev-list --min-parents=2 <fetched-tip>..<candidate-tip>` against the freshly verified upstream. Require empty results and preserve the accepted base. If either range contains a merge, preserve both histories and reconcile the substantive commits and merge-only changes into a linear candidate. Apply the published-history repair below when the incoming commits are already shared.

Keep every ordinary update on one linear history. Fetch the actual configured upstream; fast-forward upstream-only updates with `git merge --no-autostash --ff-only <fetched-tip>`. For divergence, compare both sides and replay only verified unpublished local commits with `git -c rebase.updateRefs=false rebase --no-autostash --no-rebase-merges <fetched-tip>`. Automatic pull workers use that same policy for compatible clean divergence when publication identity is established; conflicts, dirty/index work, active operations, local merge-only changes or unknown publication state remain recoverable pending work. Never create a merge commit or use `--rebase-merges`, `--no-ff`, or `pull --no-rebase`, and never make a worker's policy depend on test-output variables. A local pull does not authorize an automatic commit or remote push.

When a task pulls, rebases or fast-forwards incoming commits in a checkout that follows these defaults, set and read back effective `pull.rebase=true`, `branch.<current>.rebase=true`, `pull.ff=true`, `merge.ff=only`, `rebase.rebaseMerges=false` and `rebase.updateRefs=false` there and tell the user once. Leave the configuration alone under project Git rules and when nothing is integrated. Replace an inherited `pull.ff=only` that blocks divergence replay. Pass `--no-autostash` in automation. Preserve staged, unstaged, untracked, peer and recovery work.

An explicit request to flatten published merge history authorizes that exact repair through delivery. Preserve substantive side commits, merge-only and concurrent changes, final bytes, unrelated dirty work and the original tip through native Git recovery. Publish only the selected branch with an exact-old-tip transaction or specifically authorized lease-protected replacement. Preserve receiver protections. Read back local, tracking and fresh remote tips and check all reachable merges.

When pulling an explicitly flattened upstream, prove the old base, replacement base and substantive content with the repair's exact old/new mapping or independently verified equivalent commit trees. Replay only newer local commits with `rebase --no-autostash --no-rebase-merges --onto <replacement-base> <old-base>`. Retain exact recovery inputs and verify resulting files and upstream. Leave uncertain rewrites pending. Never reset broadly, discard local work or force-push as ordinary recovery.

## Resolve integration conflicts

Recover stopped merges, rebases and stash restores in this task. Inspect status, unmerged stages and common base. Compare both changes, current requirements, callers and tests. Preserve compatible behavior and apply scoped explicit replacements. Stage exact resolutions, continue the pending operation or restore the original index state, and verify combined behavior before delivery.

For rejected pushes, transport failures or failed readbacks, query the remote to see if delivery landed. Fetch and reconcile new upstream work, rerun affected checks and retry while authorized. Escalate only unresolved material ambiguity, access or authorization dependencies. Preserve both inputs and the exact recovery state and continue independent work.

## Immediate commit and push

Credential protection takes priority over immediate delivery. Before staging, check selected files with `credential_guard.py --files PATH ...`. Run `task_cache_cleanup.py audit-staged --project-root ROOT` against the actual index before every commit. The [outgoing history check](scripts/check_linear_history.py) scans every outgoing commit and message before push. Check the proposed message before committing. Stop on any finding or failed inspection. Never bypass the check with `--allow-path` or another client.

Standing authorization covers immediate Git delivery of every in-scope local change, including code, tests, assets, configuration, documentation and Skills. This satisfies a project's requirement for a delivery request. Respect explicit holds and no-commit instructions. For local-only or no-push work, stop at the scoped local commit. A review, read-only inspection or pull alone does not authorize a commit or push.

1. At start, resume and closeout, inspect the working tree, index and outgoing commits with the [mode helper](#git-working-modes). Before new edits, deliver saved changes and unpushed commits belonging to the task, even when the tree is clean, and resolve leftovers from earlier tasks. Skip empty commits. Isolate unrelated or concurrent changes and commits. Exclude secrets, local-only files and disposable outputs.
2. As soon as a coherent unit is saved, review and stage its exact changes, run required checks and hooks, and commit. Report the SHA. Immediately push that unit before unrelated work, optional builds or the next edit. Never wait for a separate push request or batch completed units until the end. Respect mandatory publication checks and use the repository's publisher when required.
3. Verify the remote and outgoing scope, apply [linear updates](#linear-local-updates) and push the checked SHA to the exact permitted ref. For task-branch delivery, push the task branch itself. If it has no upstream, check for an existing same-named branch on the verified project remote, reconcile it if present and set tracking on first push with `git push -u <remote> <branch>` once the branch tip is the checked SHA. A bare SHA as the source sets no upstream. In a shell, write a refspec from a variable as `${TIP}:refs/heads/<branch>`, because zsh and PowerShell misread `$TIP:`. Never push directly to a protected integration base. For direct delivery use the authorized configured upstream.
4. Verify the remote tip after every push and report the branch and verified SHA, including any change after rebase. A local commit, clean status or cached tracking ref cannot prove delivery. Open or update a PR when required. Push permission alone never authorizes merging a PR, force-pushing or deploying.
5. On failure, [recover and retry](#resolve-integration-conflicts) in this task. If no safe target or viable recovery remains, preserve the commit and report the pending SHA, intended destination and exact blocker. Never describe a pending push as delivered.

## Execute

For an existing project index, apply [feature maintenance](../management-skill/references/project-ai-index.md#maintain-feature-routes). Carry the starting commit across implementation and immediate commits. Check each affected module before committing and verify the full task range at closeout.

At start/resume, run [the AI-index gate](../management-skill/references/project-ai-index.md) for the current project before discovery. Obtain first-bootstrap consent when needed. Reference lookups skip their gate and maintenance. Recall exact project/module/file/symbol context through [Project Memory](../project-memory-skill/SKILL.md) and skip absent entries.

Follow [immediate commit and push](#immediate-commit-and-push) for every saved unit. Fetch and integrate the permitted upstream before new edits and before each push. Apply [linear updates](#linear-local-updates) to manual pulls, background source checks, Skill updates and delivery. If integration needs a clean tree, set aside only task-owned paths and restore their index state. Reconcile both intents and rerun affected checks after integration. [Resolve conflicts](#resolve-integration-conflicts) in the same task.

Reconcile root `AGENTS.md` and index scope before final verification and delivery. Use [Verify](../verify-skill/SKILL.md) at the smallest real boundary and start the whole project only if requested. Run `task_cache_cleanup.py audit-staged --project-root <repo>` before each commit. Keep review videos, gameplay recordings, frame dumps, build packages and task support in their declared owner. Exclude `Cache/`, `Documentation/GameplayReview/`, `Delivery/`, `Deliver/`, `Recordings/`, and `Outputs/` from staging unless the user explicitly requests committing an exact binary asset.

Verify committed delivery and match local delivery HEAD to a fresh remote readback unless local-only. Release integrated task branches and worktrees and [finish clean](references/git-modes.md#finish-clean). Restore and verify any temporary integration stash, then drop only that exact consumed stash. Preserve unrelated stashes, branches and live checkouts. Report branch, upstream, commit and any exact pending SHA, blocker and recovery state.

Release exact disposable support at each verified delivery through [resource ownership](references/task-resource-lifecycle.md). Finish the residual guidance check and scoped [inline closure](../project-memory-skill/SKILL.md#inline-guidance-memory-and-resource-closure). Report results, cleanup and concrete blockers, distinguishing source, installation and publication.

## Boundaries

Preserve unrelated work. Perform reversible actions in scope. Obtain authorization for actions outside scope or messages to others. Report evidenced results.

Use [portable, quiet execution](../code-skill/references/skill-platform-compatibility.md) for every script, test and background command, including delegated or nested launches. Capture output without visible windows or focus changes. Open a terminal, browser, report or app only on request to show it.

Use [resource ownership](references/task-resource-lifecycle.md) for temporary resources. Track exact handles and paths when cleanup spans tasks or consumers. Preserve Codex-managed storage and active, shared and user-opened resources.

Standing authorization covers disposable task Cache, verified download duplicates and task-generated cloud files, including Google and ChatGPT files. Check exact ownership and consumers, hand off required outputs, use the provider's normal recovery flow and read back cleanup. Preserve originals, deliverables, active/shared resources and unrelated files. If a higher-priority tool rule requires action-time confirmation for irreversible deletion, ask only for that batch. Reuse unchanged confirmation and report blocked targets.

Keep results with their source, output or memory owner. Maintain current-project root guidance and index through Management. Follow its [authoring rules](../management-skill/SKILL.md#authoring-rules) for Skill edits.
