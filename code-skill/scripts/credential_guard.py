"""Check selected files, the Git index or every outgoing commit without echoing values."""

import argparse
import json
import re
import subprocess
import time
from pathlib import Path, PurePosixPath

from hidden_process import git_command, hidden_process_options


PRIVATE_FILE = re.compile(
    r".*\.env(?:\..*)?|\.envrc|\.netrc|\.npmrc\.local|auth\.json|"
    r"id_(?:rsa|ed25519|ecdsa|dsa)|.*\.(?:pem|key|p8|p12|pfx|jks|keystore)|"
    r"(?:service[-_]?account|credentials?)(?:[-_].*)?\.json", re.I,
)
PROVIDER = re.compile(
    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----|"
    r"(?<![\w-])(?:sk-(?:live-|test-)?|ghp_|github_pat_|gh[ousr]_|glpat-|xox[baprs]-|"
    r"(?:sk|rk|pk)_(?:live|test)_|AIza)[\w-]{16,}|(?:AKIA|ASIA)[A-Z0-9]{16}\b|"
    r"\beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}|"
    r"(?i:\b(?:bearer|authorization[\"\'`: \t]+basic)[ \t]+[a-z0-9._~+/=-]{8,}|[a-z][\w+.-]{1,20}://[^/\s:@]+:[^/@\s$<]+@)"
)
# Match credential names across JSON, YAML, source literals, shell and URL parameters.
FIELD = (
    r"(?:[A-Z][A-Z0-9_]{0,64}_KEY|(?i:(?:api|app|access|account|auth|client|consumer|encryption|license|private|public|master|storage|"
    r"publishable|secret|service|signing|subscription|webhook)[_-]?key(?:[_-]?id)?|"
    r"(?:access|auth|bearer|id|refresh|session|api|personal[_-]?access)[_-]?token|"
    r"(?:client|api|app|webhook|signing|consumer)[_-]?secret|secret|password|passwd|pwd|token|passphrase))"
)
ASSIGNMENT = re.compile(
    r"(?<![\w/])(?:[\w-]{0,64}?" + FIELD + r"|KEY|key)\b[\"'`\]]*"
    r"(?:\s*:\s*(?:string|String|str))?\s*(?:=>|:=|(?!=[=>])=|:)\s*"
    r"(?:[@furb]{0,2}([\"'`])((?:(?!\1)[^\r\n])+?)\1|([a-zA-Z0-9_+./~-]+))"
)
CONFIG_LITERAL = re.compile(
    r"(?:--" + FIELD + r"[ \t]+|<key>[\w-]{0,64}" + FIELD + r"</key>\s*<string>|"
    r"<string\s+name=['\"][\w-]{0,64}" + FIELD + r"['\"]\s*>|"
    r"(?:key|name)=['\"][\w-]{0,64}" + FIELD + r"['\"]\s+value=)"
    r"['\"]?[A-Za-z0-9_+/-]{6,}"
)
REFERENCE = re.compile(r"^(?:\$\{?|\{\{?|%\w+%|<[^>]+>$|process\.env\.|os\.(?:environ|getenv)|env\.)")
FALLBACK = re.compile(
    r"(?i)(?:getenv|environ\.get|env|config)\(\s*['\"][\w-]{0,64}" + FIELD + r"['\"]\s*,\s*['\"][^'\"\r\n]+['\"]|"
    + FIELD + r"['\"\]]*\s*(?:\|\||\?\?|\bor\b)\s*['\"](?!/)[^'\"\r\n]+['\"]"
)


def credential_issue(text):
    # Avoid running the field expressions over entire binary assets and encoded payloads.
    if PROVIDER.search(text):
        return "credential signature"
    lower = text.lower()
    if not any(marker in lower for marker in ("key", "secret", "token", "password", "passwd", "pwd", "passphrase")):
        return ""
    if CONFIG_LITERAL.search(text):
        return "credential signature"
    if any(marker in lower for marker in ("||", "??", " or ", "env(", "environ.get(", "config(")) and FALLBACK.search(text):
        return "literal credential fallback"
    for match in ASSIGNMENT.finditer(text):
        value = (match[2] or match[3]).strip()
        if not value or REFERENCE.match(value):
            continue
        # Generic map keys and lock identifiers also occur in ordinary configuration.
        if match[0].startswith(("key", "token")):
            opaque = re.search(r"\d", value) or re.fullmatch(r"[a-zA-Z]{20,}", value)
            if not opaque or "]" in match[0].split("=")[0]:
                continue
        if not match[1]:
            # Bare variable references are common in code. Inspect opaque unquoted config values.
            if value.lower() in {"true", "false", "none", "null", "undefined", "string", "str"}:
                continue
            if text[match.end():].startswith(("(", "[")) or value.startswith(("self.", "this.", "config.", "settings.")):
                continue
            if "]" in match[0] and value.isidentifier():
                continue
            if not re.search(r"[\d+/-]", value) and ":" not in match[0] and not match[0].split("=")[0].rstrip().isupper():
                continue
        return "literal credential"
    return ""


def private_path(path):
    name = PurePosixPath(path.replace("\\", "/")).name
    return name != ".env.example" and PRIVATE_FILE.fullmatch(name) is not None


def check_stream(stream, *, template=False, size=None, deadline=None):
    """Bound memory for large blobs and retain overlap for signatures across chunks."""
    tail = b""
    reason = ""
    while size is None or size > 0:
        if deadline and time.monotonic() >= deadline:
            raise ValueError("Credential inspection timed out")
        chunk = stream.read(65536 if size is None else min(size, 65536))
        if not chunk:
            if size:
                raise ValueError("Incomplete Git blob")
            break
        if size is not None:
            size -= len(chunk)
        if reason:
            continue
        raw = tail + chunk
        if template:
            if len(raw) > 65536 or b"\0" in raw:
                reason = "invalid environment template"
            tail = raw
        else:
            reason = credential_issue(raw.replace(b"\0", b"").decode("utf-8", "replace"))
            tail = raw[-2048:]
    if template and not all(re.fullmatch(rb"(?:[A-Za-z_]\w*=)?", line) for line in tail.splitlines()):
        return "only empty variable declarations allowed"
    return reason


def _git(repo, *args, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ValueError("Credential inspection timed out")
    try:
        result = subprocess.run(git_command("--no-replace-objects", *args), cwd=repo, capture_output=True, timeout=remaining, **hidden_process_options())
    except subprocess.TimeoutExpired:
        raise ValueError("Credential inspection timed out") from None
    if result.returncode:
        raise ValueError("Cannot inspect Git objects for credentials")
    return result.stdout


def git_issues(repo, commits=None, *, deadline=None):
    """Scan exact post-images. A clean tip cannot excuse a secret in an earlier commit."""
    deadline = deadline or time.monotonic() + 60
    issues = []
    blobs = {}
    for commit in (commits if commits is not None else [None]):
        args = ["diff", "--cached"]
        if commit:
            if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", commit):
                raise ValueError("Full commit SHA required for credential inspection")
            body = _git(repo, "cat-file", "commit", commit, deadline=deadline).partition(b"\n\n")[2]
            issue = credential_issue(body.decode("utf-8", "replace"))
            if issue:
                issues.append({"path": "commit message", "commit": commit, "reason": issue})
            args = ["diff-tree", "--root", "-m", "-r", "--no-commit-id", commit]
        changes = _git(repo, *args, "--no-ext-diff", "--raw", "--no-renames", "--no-abbrev", "-z", "--", deadline=deadline).split(b"\0")
        if changes.pop() or len(changes) % 2:
            raise ValueError("Incomplete credential audit of Git changes")
        for header, filename in zip(changes[::2], changes[1::2]):
            old_mode, mode, old_oid, oid, status = header.split()
            if status == b"D" or mode == b"160000":
                continue
            if status not in (b"A", b"M", b"T") or not oid.strip(b"0"):
                raise ValueError("Unresolved Git changes require credential review")
            path = filename.decode("utf-8", "replace")
            info = {"path": "[redacted]" if credential_issue(path) else path}
            if commit:
                info["commit"] = commit
            if info["path"] != path:
                issues.append({**info, "reason": "credential in path"})
            elif private_path(path):
                issues.append({**info, "reason": "private credential file"})
            else:
                blobs.setdefault((oid, PurePosixPath(path).name == ".env.example"), info)
    if not blobs:
        return issues
    with subprocess.Popen(git_command("--no-replace-objects", "cat-file", "--batch"), cwd=repo, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **hidden_process_options()) as git:
        try:
            for (oid, is_template), info in blobs.items():
                git.stdin.write(oid + b"\n")
                git.stdin.flush()
                header = git.stdout.readline().split()
                if len(header) != 3 or header[:2] != [oid, b"blob"] or not header[2].isdigit():
                    raise ValueError("Missing credential audit blob")
                reason = check_stream(git.stdout, template=is_template, size=int(header[2]), deadline=deadline)
                if git.stdout.read(1) != b"\n":
                    raise ValueError("Invalid Git blob framing")
                if reason:
                    issues.append({**info, "reason": reason})
        finally:
            git.stdin.close()
            if git.poll() is None and time.monotonic() >= deadline:
                git.kill()
        if git.wait():
            raise ValueError("Git credential inspection failed")
    return issues


def check_outgoing(repo, base, tip):
    if not all(re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", rev) for rev in (base, tip)):
        raise ValueError("Full commit hashes required")
    deadline = time.monotonic() + 90
    commits = _git(repo, "rev-list", f"{base}..{tip}", "--", deadline=deadline).decode("ascii").splitlines()
    issues = git_issues(repo, commits, deadline=deadline)
    if issues:
        raise ValueError("Credential check blocked delivery: " + json.dumps(issues))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--files", nargs="+", type=Path)
    mode.add_argument("--range", nargs=2, metavar=("BASE", "TIP"))
    args = parser.parse_args()
    issues = []
    try:
        if args.range:
            check_outgoing(args.repo, *args.range)
        else:
            for path in args.files:
                if credential_issue(str(path)):
                    issues.append({"path": "[redacted]", "reason": "credential in path"})
                    continue
                if private_path(str(path)) or path.is_symlink() or not path.is_file():
                    reason = "private or unverified file"
                else:
                    with path.open("rb") as stream:
                        reason = check_stream(stream, template=path.name == ".env.example")
                if reason:
                    issues.append({"path": str(path), "reason": reason})
    except (ValueError, OSError) as error:
        parser.exit(2, f"Credential check incomplete or blocked: {error}\n")
    print(json.dumps({"status": "blocked" if issues else "clean", "violations": issues}))
    return 2 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
