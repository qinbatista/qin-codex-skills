"""Report a repository's Git working mode, branch notice and leftovers. Changes no branch or file."""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code-skill" / "scripts"))
from hidden_process import git_command, hidden_process_options

PRIMARY_NAMES = ("main", "master")
INTEGRATION_NAMES = ("dev", "develop", "development")
OPERATION_MARKERS = {"rebase-merge": "rebase", "rebase-apply": "rebase", "MERGE_HEAD": "merge", "CHERRY_PICK_HEAD": "cherry-pick", "REVERT_HEAD": "revert", "BISECT_LOG": "bisect"}
NOTICE_WORDS = {
    "en": {"fast": "⚡ Fast mode", "team": "👥 Team mode", "worktree": "🧪 Worktree mode", "base": "base {}", "switch": "switch from {}", "unpublished": "not published yet", "local": "local only"},
    "zh": {"fast": "⚡ 快速开发模式", "team": "👥 多人开发模式", "worktree": "🧪 Worktree 模式", "base": "基于 {}", "switch": "由 {} 切换", "unpublished": "尚未推送", "local": "仅本地"},
}
PATH_SAMPLE = 10


def _git(repo, *args, check=True):
    result = subprocess.run(git_command("--no-replace-objects", "-C", str(repo), *args), capture_output=True, text=True, encoding="utf-8", errors="replace", **hidden_process_options())
    if result.returncode and check:
        raise RuntimeError(result.stderr.strip() or f"git {args[0]} failed")
    return "" if result.returncode else result.stdout.strip()


def _exists(repo, ref):
    return bool(_git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False))


def _count(repo, revision_range):
    return int(_git(repo, "rev-list", "--count", revision_range, "--", check=False) or 0)


def _published_ref(repo, name, remote):
    """The fetched copy of a branch, so a stale local branch cannot hide upstream work."""
    tracking = f"refs/remotes/{remote}/{name}"
    return tracking if remote and _exists(repo, tracking) else ""


def _first_branch(repo, names, remote):
    return next((name for name in names if _exists(repo, f"refs/heads/{name}") or _published_ref(repo, name, remote)), "")


def _has_history(repo, branch):
    """A branch that only records its creation is new. One with later entries has carried work."""
    return len(_git(repo, "reflog", "show", "--format=%H", f"refs/heads/{branch}", check=False).splitlines()) > 1


def _status_paths(worktree):
    paths, skip_origin = [], False
    for record in _git(worktree, "status", "--porcelain=v1", "-z", "--untracked-files=normal").split("\0"):
        if record and not skip_origin:
            paths.append(record[3:])
        skip_origin = bool(record) and not skip_origin and ("R" in record[:2] or "C" in record[:2])
    return paths


def _idle_minutes(paths):
    """Minutes since the newest path changed. Reading Git refreshes its index, so only work files and the HEAD log count."""
    stamps = [path.stat().st_mtime for path in paths if path.exists()]
    return int(max(0, time.time() - max(stamps)) // 60) if stamps else None


def _worktree_findings(root, common_dir, base, base_ref):
    """Check every checkout for unfinished operations, unsaved work and finished worktrees."""
    leftovers, attention, checked_out = [], [], set()
    for block in _git(root, "worktree", "list", "--porcelain").split("\n\n"):
        fields = dict(line.partition(" ")[::2] for line in block.splitlines() if line)
        if "worktree" not in fields or "bare" in fields:
            continue
        path, branch = Path(fields["worktree"]), fields.get("branch", "").removeprefix("refs/heads/")
        checked_out.add(branch)
        if "prunable" in fields or not path.exists():
            leftovers.append({"kind": "stale-worktree", "action": "delete", "worktree": str(path), "detail": "The folder is gone. Run git worktree prune."})
            continue
        git_dir = Path(_git(path, "rev-parse", "--absolute-git-dir"))
        operations = sorted({name for marker, name in OPERATION_MARKERS.items() if (git_dir / marker).exists()})
        if operations:
            leftovers.append({"kind": "operation", "action": "resume", "worktree": str(path), "detail": f"Unfinished {', '.join(operations)}. Continue or abort it."})
        paths = _status_paths(path)
        if paths:
            leftovers.append({"kind": "uncommitted", "action": "commit", "worktree": str(path), "branch": branch, "current": path.resolve() == root.resolve(), "count": len(paths), "paths": paths[:PATH_SAMPLE], "idle_minutes": _idle_minutes([path / name for name in paths[:PATH_SAMPLE]])})
        elif git_dir.resolve() != common_dir and path.resolve() != root.resolve():
            idle = _idle_minutes([git_dir / "logs" / "HEAD", git_dir / "HEAD"])
            if not branch:
                attention.append({"kind": "detached-worktree", "action": "review", "worktree": str(path), "idle_minutes": idle, "detail": "Detached checkout. Remove it once its verification or session has ended."})
            elif not _count(root, f"{base_ref}..refs/heads/{branch}"):
                finding = {"worktree": str(path), "branch": branch, "idle_minutes": idle}
                if _has_history(root, branch):
                    leftovers.append({"kind": "merged-worktree", "action": "delete", **finding, "detail": f"Clean and already in {base}. Confirm no session uses it, then remove the worktree and its branch."})
                else:
                    attention.append({"kind": "idle-worktree", "action": "review", **finding, "detail": "No commits yet. Another session may have just opened it."})
    return leftovers, attention, checked_out - {""}


def _branch_findings(root, remote, lasting, current, linked, base, base_ref, checked_out):
    """Check every local branch for unpublished commits and for branches that outlived their task."""
    leftovers, attention = [], []
    for record in _git(root, "for-each-ref", "--format=%(refname:short)%00%(upstream)%00%(upstream:track)", "refs/heads").splitlines():
        name, upstream, track = record.split("\0")
        published = upstream if upstream and "gone" not in track else _published_ref(root, name, remote)
        unique = _count(root, f"{base_ref}..refs/heads/{name}")
        ahead = _count(root, f"{published}..refs/heads/{name}") if published else 0
        if ahead:
            leftovers.append({"kind": "unpushed", "action": "push", "branch": name, "count": ahead, "detail": f"{ahead} commits are not on {published.removeprefix('refs/remotes/')}."})
        elif remote and not published and (unique or name in lasting):
            leftovers.append({"kind": "unpushed", "action": "push", "branch": name, "count": unique, "detail": f"{remote} has no copy of this branch."})
        if name in lasting or (name == current and linked):
            continue
        elsewhere = name in checked_out and name != current
        if not unique and name == current and not _has_history(root, name):
            continue
        if not unique and not elsewhere:
            leftovers.append({"kind": "merged-branch", "action": "delete", "branch": name, "current": name == current, "detail": f"Already in {base}. {'Switch to ' + base + ' first. ' if name == current else ''}Delete the local branch, its remote copy and tracking ref."})
        elif unique and name not in checked_out:
            attention.append({"kind": "unmerged-branch", "action": "ask", "branch": name, "count": unique, "detail": f"{unique} commits not in {base} and no worktree. Ask the user: finish, land or delete. Leave a branch that project rules keep for review."})
        elif unique:
            attention.append({"kind": "open-feature", "action": "sync", "branch": name, "count": unique, "behind": _count(root, f"refs/heads/{name}..{base_ref}"), "detail": f"Open branch on {base}. Keep a feature rebased and land it when the user says it is ready. Leave a branch that project rules keep for review."})
    return leftovers, attention


def inspect_repository(repo, fetch=False, language="en"):
    """Describe where work happens and what earlier tasks left behind."""
    root = Path(_git(repo, "rev-parse", "--show-toplevel"))
    common_dir = (root / _git(root, "rev-parse", "--git-common-dir")).resolve()
    linked = Path(_git(root, "rev-parse", "--absolute-git-dir")).resolve() != common_dir
    current = _git(root, "symbolic-ref", "--quiet", "--short", "HEAD", check=False)
    upstream = _git(root, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}", check=False)
    remotes = _git(root, "remote").split()
    remote = next((name for name in (upstream.split("/", 1)[0], "origin", *remotes) if name in remotes), "")
    live_heads = None
    if fetch and remote:
        _git(root, "fetch", "--no-tags", remote)
        live_heads = {line.split("\trefs/heads/", 1)[1] for line in _git(root, "ls-remote", "--heads", remote).splitlines()}
    remote_head = _git(root, "symbolic-ref", "--quiet", "--short", f"refs/remotes/{remote}/HEAD", check=False) if remote else ""
    primary = remote_head.split("/", 1)[1] if "/" in remote_head else (_first_branch(root, PRIMARY_NAMES, remote) or current)
    integration = _first_branch(root, [name for name in INTEGRATION_NAMES if name != primary], remote)
    lasting = {primary, integration} - {""}
    mode = "worktree" if linked and current not in lasting else ("team" if integration else "fast")
    base = integration or primary
    base_ref = _published_ref(root, base, remote) or f"refs/heads/{base}"

    leftovers, attention, checked_out = _worktree_findings(root, common_dir, base, base_ref)
    branch_leftovers, branch_attention = _branch_findings(root, remote, lasting, current, linked, base, base_ref, checked_out)
    leftovers += branch_leftovers
    attention += branch_attention
    if live_heads is not None:
        tracked = [ref.split("/", 1)[1] for ref in _git(root, "for-each-ref", "--format=%(refname:short)", f"refs/remotes/{remote}").splitlines() if "/" in ref]
        leftovers += [{"kind": "stale-tracking", "action": "delete", "branch": f"{remote}/{name}", "detail": f"{remote} no longer has it. Run git fetch --prune {remote}."} for name in tracked if name != "HEAD" and name not in live_heads]
    stashes = len(_git(root, "stash", "list", check=False).splitlines())
    if stashes:
        attention.append({"kind": "stash", "action": "ask", "count": stashes, "detail": "Saved stashes. Restore this task's own and ask about the rest."})
    wrong_branch = mode == "team" and current == primary
    if wrong_branch:
        attention.append({"kind": "wrong-branch", "action": "switch", "branch": current, "detail": f"Team mode edits land on {base}. Switch to {base} before editing."})
    behind_base = _count(root, f"HEAD..{base_ref}") if current not in lasting else 0
    if mode == "worktree" and behind_base:
        attention.append({"kind": "behind-base", "action": "sync", "branch": current, "count": behind_base, "detail": f"Rebase onto the fetched {base} before more edits and before each push."})

    words = NOTICE_WORDS[language]
    shown = base if wrong_branch else current
    where = shown or f"detached {_git(root, 'rev-parse', '--short', 'HEAD', check=False)}"
    target = ("" if wrong_branch else upstream) or _published_ref(root, shown, remote).removeprefix("refs/remotes/") or (f"{remote}/{shown} ({words['unpublished']})" if remote and shown else words["local"])
    suffix = words["base"].format(base) if mode == "worktree" else (words["switch"].format(current) if wrong_branch else "")
    notice = f"🌿 {where}{' (' + root.name + ')' if linked else ''} → {target} · {words[mode]}{' · ' + suffix if suffix else ''}"
    return {
        "root": str(root), "mode": mode, "notice": notice, "branch": current, "detached": not current, "linked_worktree": linked,
        "remote": remote, "upstream": upstream, "primary": primary, "integration": integration, "lands_on": base,
        "ahead": _count(root, f"{upstream}..HEAD") if upstream else 0, "behind": _count(root, f"HEAD..{upstream}") if upstream else 0, "behind_base": behind_base,
        "fetched": live_heads is not None, "clean": not leftovers, "leftovers": leftovers, "attention": attention,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    inspect_parser = subparsers.add_parser("inspect", help="Print the mode, branch notice and leftovers as JSON")
    inspect_parser.add_argument("--repo", type=Path, required=True)
    inspect_parser.add_argument("--fetch", action="store_true", help="Fetch the remote first and report tracking refs it no longer has")
    inspect_parser.add_argument("--require-clean", action="store_true", help="Exit 1 while any leftover remains; use at closeout")
    inspect_parser.add_argument("--language", choices=sorted(NOTICE_WORDS), default="en", help="Language of the notice line")
    args = parser.parse_args()
    try:
        report = inspect_repository(args.repo, fetch=args.fetch, language=args.language)
    except (OSError, RuntimeError) as error:
        parser.exit(2, f"{error}\n")
    sys.stdout.buffer.write((json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    return int(args.require_clean and not report["clean"])


if __name__ == "__main__":
    raise SystemExit(main())
