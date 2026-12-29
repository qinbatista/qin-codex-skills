"""Check the outgoing history and optionally confirm the live push destination."""

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code-skill" / "scripts"))
from hidden_process import git_command, hidden_process_options
from credential_guard import check_outgoing


def _git(repo, *args):
    result = subprocess.run(git_command("--no-replace-objects", *args), cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace", **hidden_process_options())
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Cannot verify Git history")
    return result.stdout.strip()


def check_linear_history(repo, base, tip):
    """Reject missing bases, merges or exposed credentials anywhere in the range."""
    for commit in (base, tip):
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):
            raise ValueError("Use full commit hashes for the fetched base and candidate tip")
        if _git(repo, "cat-file", "-t", commit) != "commit":
            raise ValueError(f"Expected a commit: {commit}")
    if _git(repo, "rev-list", "-1", f"{tip}..{base}", "--"):
        raise RuntimeError(f"Candidate {tip} does not contain destination {base}")
    merge = _git(repo, "rev-list", "-1", "--min-parents=2", f"{base}..{tip}", "--")
    if merge:
        raise RuntimeError(f"Merge commit {merge} in {base}..{tip}. Reconcile the range before delivery.")
    check_outgoing(repo, base, tip)


def verify_remote_tip(repo, remote, reference, tip):
    """Read the exact branch from the push endpoint without trusting a tracking ref."""
    if not reference.startswith("refs/heads/"):
        raise ValueError("Use the full destination branch ref under refs/heads/")
    _git(repo, "check-ref-format", reference)
    destinations = _git(repo, "remote", "get-url", "--push", "--all", "--", remote).splitlines()
    if len(destinations) != 1:
        raise RuntimeError(f"Expected a single push destination for {remote}")
    records = _git(repo, "ls-remote", "--refs", "--", destinations[0], reference)
    heads = {ref: sha for sha, ref in (line.split("\t", 1) for line in records.splitlines())}
    observed = heads.get(reference, "missing")
    if observed != tip:
        raise RuntimeError(f"{remote} {reference} is {observed}, expected {tip}. Delivery pending.")
    head = _git(repo, "rev-parse", "--verify", "HEAD")
    if head != tip:
        raise RuntimeError(f"Local HEAD is {head}, remote {reference} is {tip}. Check outstanding changes.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True, help="Fetched destination SHA")
    parser.add_argument("--tip", required=True, help="Candidate or landed SHA")
    parser.add_argument("--verify-remote", nargs=2, metavar=("REMOTE", "REF"), help="After push, require the exact remote branch and local HEAD to match the checked tip")
    args = parser.parse_args()
    try:
        check_linear_history(args.repo, args.base, args.tip)
        if args.verify_remote:
            remote, reference = args.verify_remote
            verify_remote_tip(args.repo, remote, reference, args.tip)
            print(f"Verified {remote} {reference} and local HEAD at {args.tip}")
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Linear history verified: {args.base}..{args.tip}")


if __name__ == "__main__":
    main()
