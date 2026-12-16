"""Check an ordinary Git delivery against the exact fetched destination commit."""

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code-skill" / "scripts"))
from hidden_process import hidden_process_options


def _git(repo, *args):
    result = subprocess.run(["git", "--no-replace-objects", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace", **hidden_process_options())
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Cannot verify Git history")
    return result.stdout.strip()


def check_linear_history(repo, base, tip):
    """Reject a missing base or any merge after it, even below a single-parent tip."""
    for commit in (base, tip):
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):
            raise ValueError("Use full commit hashes for the fetched base and candidate tip")
        if _git(repo, "cat-file", "-t", commit) != "commit":
            raise ValueError(f"Expected a commit: {commit}")
    if _git(repo, "rev-list", "-1", f"{tip}..{base}"):
        raise RuntimeError(f"Candidate {tip} does not contain destination {base}")
    merge = _git(repo, "rev-list", "-1", "--min-parents=2", f"{base}..{tip}")
    if merge:
        raise RuntimeError(f"Merge commit {merge} in {base}..{tip}. Reconcile the range before delivery.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--base", required=True, help="Fetched destination SHA")
    parser.add_argument("--tip", required=True, help="Candidate or landed SHA")
    args = parser.parse_args()
    try:
        check_linear_history(args.repo, args.base, args.tip)
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Linear history verified: {args.base}..{args.tip}")


if __name__ == "__main__":
    main()
