"""Check the grouped Qin AI installation on first use each local day, on any host."""

import argparse
import hashlib
import http.client
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import urllib.request
import zipfile
from contextlib import closing
from datetime import date
from pathlib import Path, PurePosixPath

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import install_skill_pack as installer


PACK = "qin-ai-skill"
GROUP = Path.home().resolve() / ".agents" / "skills" / PACK
SCRIPT = "management-skill/scripts/skill_pack_update.py"
TREE = f"https://api.github.com/repos/qinbatista/{PACK}/git/trees/master?recursive=1"
SKILLS = ("task-analyze-skill", "workflow-skill", "code-skill", "prompt-skill",
          "verify-skill", "optimization-skill", "project-memory-skill", "management-skill")
ERRORS = (OSError, ValueError, KeyError, TypeError, RuntimeError, sqlite3.Error,
          http.client.HTTPException, zipfile.BadZipFile)


def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def inventory(group):
    """Compare packaged bytes only. Never traverse runtime Cache or follow links."""
    files = {}
    folders = [group]
    # A plugin layout keeps the same Skills under skills/ beside a manifest written at installation.
    plugin = installer.group_layout(group) == "plugin"
    generated = group.joinpath(*installer.CLAUDE_MANIFEST.parts[:1])
    prefix = installer.PLUGIN_SKILLS + "/"
    while folders:
        for path in folders.pop().iterdir():
            if path.is_symlink():
                raise ValueError(f"Linked package entry needs review: {path}")
            if path == group / "Cache" or path.name in ("__pycache__", ".DS_Store") or (plugin and path == generated):
                continue
            if path.is_file():
                relative = path.relative_to(group).as_posix()
                if plugin and relative != "plugin.json" and not relative.startswith(prefix):
                    raise ValueError(f"Unexpected file outside the plugin Skills: {path}")
                key = relative[len(prefix):] if plugin and relative.startswith(prefix) else relative
                if key in files:
                    raise ValueError(f"Duplicate installed package file: {path}")
                files[key] = git_blob(path.read_bytes())
            elif installer.real_directory(path):
                folders.append(path)
            else:
                raise ValueError(f"Unexpected package entry: {path}")
    return files


def parse_tree(data):
    tree = json.loads(data)
    if not isinstance(tree, dict) or tree.get("truncated") is not False:
        raise ValueError("Incomplete release tree")
    files = {}
    prefix = f"plugins/{PACK}/"
    for entry in tree["tree"]:
        path = entry["path"]
        if entry["type"] != "blob" or not path.startswith(prefix):
            continue
        relative = path[len(prefix):]
        if relative.startswith("skills/"):
            relative = relative[len("skills/"):]
        elif relative != "plugin.json":
            continue
        if relative in files or not re.fullmatch("[0-9a-f]{40}", entry["sha"]):
            raise ValueError("Invalid release entry")
        files[relative] = entry["sha"]
    required = {"plugin.json", SCRIPT, "management-skill/scripts/install_skill_pack.py",
                "code-skill/scripts/hidden_process.py", "code-skill/scripts/skill_host.py", *(name + "/SKILL.md" for name in SKILLS)}
    if not required.issubset(files):
        raise ValueError("Missing required Qin AI files")
    return files


def published_files():
    with urllib.request.urlopen(TREE, timeout=15) as response:
        return parse_tree(response.read(4 * 1024 * 1024))


def fingerprint(files):
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def update_group(group, baseline):
    expected = published_files()
    current = inventory(group)
    if current == expected:
        return "current", fingerprint(current)
    if fingerprint(current) != baseline:
        raise ValueError("Local files differ from the last verified installation. Review them before updating.")
    package = installer.package_files(installer.fetch_pack(PACK), PACK)
    downloaded = {path.as_posix(): git_blob(entry[0]) for path, entry in package.items()}
    if downloaded != expected:
        raise ValueError("The downloaded archive differs from the checked release")

    def check_original(destination):
        if inventory(destination) != current:
            raise ValueError("Installed files changed during the update")

    placed = installer.layout_files(package, installer.group_layout(group))
    installer.apply_pack(group.parent, PACK, placed, before_replace=check_original)
    if inventory(group) != expected:
        raise ValueError("Installed files do not match the checked release")
    return "updated", fingerprint(expected)


def installed_snapshot(group, layout):
    """Require the consumer's actual layout, including the generated plugin entry."""
    if not installer.require_group(group, PACK) or installer.group_layout(group) != layout:
        raise ValueError(f"Unexpected installation layout: {group}")
    files = inventory(group)
    if layout == "plugin":
        manifest = group / installer.CLAUDE_MANIFEST
        source = PurePosixPath("plugin.json")
        expected = installer.layout_files({source: ((group / source).read_bytes(), 0)}, layout)
        if (manifest.is_symlink() or not manifest.is_file() or set(manifest.parent.iterdir()) != {manifest}
                or manifest.read_bytes() != expected[installer.CLAUDE_MANIFEST][0]):
            raise ValueError(f"Review the local plugin manifest: {manifest}")
    return files


def sync_targets(expected):
    """Inspect every destination before replacing any. Shared groups get one write."""
    targets, status = {}, {}
    for host, row in installer.HOSTS.items():
        group = installer.skills_root(host) / PACK
        if host == "claude" and installer.shared_link(group, installer.skills_root("codex") / PACK):
            if status.get("codex") not in ("current", "updated"):
                raise ValueError(f"Broken shared plugin link: {group}")
            status[host] = status["codex"]
            continue
        state = state_path(group)
        if not installer.require_group(group, PACK) or not (group / "plugin.json").is_file():
            status[host] = "absent"
            continue
        if row["registry"]:
            registry = installer.host_home(host).joinpath(*row["registry"])
            entries = installer.registry_entries(registry)["entries"]
            paths = [entry.get("path") for entry in entries if isinstance(entry, dict)]
            if not any(isinstance(path, str) and Path(path).expanduser() == group for path in paths):
                status[host] = "not registered"
                continue
        if group not in targets:
            current = installed_snapshot(group, row["layout"])
            if current != expected:
                if not state.is_file():
                    raise ValueError(f"No verified baseline for {group}")
                with closing(sqlite3.connect(state.as_uri() + "?mode=ro", uri=True)) as db:
                    saved = db.execute("SELECT baseline FROM checks WHERE id=1").fetchone()
                if not saved or fingerprint(current) != saved[0]:
                    raise ValueError(f"Review local changes before syncing: {group}")
            targets[group] = (row["layout"], current)
        status[host] = "current" if targets[group][1] == expected else "updated"
    return targets, status


def sync_release(commit):
    """Explicit handoff of one verified master release to already installed hosts."""
    if os.environ.get("QIN_SKILLS_OFFLINE") == "1":
        raise ValueError("Host synchronization is unavailable offline")
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Use the full verified master commit")
    archive = installer.fetch_pack(PACK)
    with zipfile.ZipFile(io.BytesIO(archive)) as release:
        if release.comment != commit.encode("ascii"):
            raise ValueError("The master archive is not the selected commit")
    package = installer.package_files(archive, PACK)
    expected = {path.as_posix(): git_blob(entry[0]) for path, entry in package.items()}
    if expected != published_files():
        raise ValueError("The archive differs from the published tree")
    targets, status = sync_targets(expected)
    if not targets:
        raise ValueError("No installed groups to synchronize")
    for group, (layout, previous) in targets.items():
        if previous == expected:
            continue

        def check_original(destination):
            if installed_snapshot(destination, layout) != previous:
                raise ValueError(f"Installation changed during synchronization: {destination}")

        installer.apply_pack(group.parent, PACK, installer.layout_files(package, layout),
                             before_replace=check_original)
        if installed_snapshot(group, layout) != expected:
            raise ValueError(f"Host verification failed: {group}")
        installer.record_installation(group, PACK, package)
    observed, final = sync_targets(expected)
    if observed.keys() != targets.keys() or any(
            final[name] != ("current" if value == "updated" else value) for name, value in status.items()):
        raise ValueError("Host installations changed during verification")
    return {"commit": commit, "files": len(expected), "hosts": status}


def state_path(group):
    directory = group / "Cache" / "skill-updates"
    path = directory / "daily.sqlite3"
    for item in (group.parent.parent, group.parent, group, group / "Cache", directory, path):
        if item.is_symlink():
            raise ValueError(f"Linked update path needs review: {item}")
    return path


def last_check(group):
    path = state_path(group)
    if not path.is_file():
        return {}
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute("SELECT day, result FROM checks WHERE id=1").fetchone()
        return {"day": row[0], "result": row[1]} if row else {}


def check_daily(group, today):
    path = state_path(group)
    if not installer.require_group(group, PACK) or not (group / "plugin.json").is_file():
        return "absent"
    path.parent.mkdir(parents=True, exist_ok=True)
    day = today.isoformat()
    with closing(sqlite3.connect(path, timeout=3)) as db:
        # Claim the day before network access so concurrent starts share one attempt.
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS checks (id INTEGER PRIMARY KEY, day TEXT, result TEXT, baseline TEXT)")
            db.execute("INSERT OR IGNORE INTO checks (id) VALUES (1)")
            previous, result, baseline = db.execute("SELECT day, result, baseline FROM checks WHERE id=1").fetchone()
            if day == previous:
                return result
            db.execute("UPDATE checks SET day=?, result='started' WHERE id=1", (day,))
        try:
            result, baseline = update_group(group, baseline)
        except ERRORS as error:
            with db:
                db.execute("UPDATE checks SET result=? WHERE day=?", (f"failed: {error}", day))
            raise
        with db:
            db.execute("UPDATE checks SET result=?, baseline=? WHERE day=?", (result, baseline, day))
        return result


def grouped_hook(pack=PACK):
    """Identify the old registration exactly so disable preserves other commands."""
    launch = (f"import pathlib,runpy; p=pathlib.Path.home()/'.agents/skills/{pack}/{SCRIPT}'; "
              "p.is_file() and runpy.run_path(str(p), run_name='__main__')")
    return {
        "matcher": "startup|resume",
        "hooks": [{
            "type": "command",
            "command": f'python3 -IB -c "{launch}" session',
            "commandWindows": f'py -3 -IB -c "{launch}" session',
            "async": True,
            "timeout": 120,
        }],
    }


def legacy_hook_registered(home, *, remove=False):
    path = home / "hooks.json"
    if path.is_symlink():
        raise ValueError("Review the linked hooks.json before configuring updates")
    previous = path.read_bytes() if path.exists() else None
    config = json.loads(previous) if previous is not None else {}
    if not isinstance(config, dict) or not isinstance(config.setdefault("hooks", {}), dict):
        raise ValueError("Expected a Codex hooks object")
    groups = config["hooks"].setdefault("SessionStart", [])
    if not isinstance(groups, list):
        raise ValueError("Expected a SessionStart array")
    matches = []
    for pack in (installer.LEGACY, PACK):
        found = [item for item in groups if f"{pack}/{SCRIPT}" in json.dumps(item)]
        if found and found != [grouped_hook(pack)]:
            raise ValueError("Review the existing Qin AI update command before changing its registration")
        matches.extend(found)
    if not remove or not matches:
        return bool(matches)
    for hook in matches:
        groups.remove(hook)

    with tempfile.NamedTemporaryFile(dir=home, delete=False) as stream:
        pending = Path(stream.name)
        try:
            stream.write((json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode())
            stream.close()
            if path.is_symlink() or (path.read_bytes() if path.exists() else None) != previous:
                raise RuntimeError("Codex hooks changed during setup")
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)
    return False


def owned_group():
    """Find the grouped installation that holds this file, on any host and in either layout."""
    here = Path(__file__).resolve()
    roots = dict.fromkeys(installer.skills_root(host) / PACK for host in installer.HOSTS)
    for group in (GROUP, *roots):
        if here in (group / SCRIPT, group / installer.PLUGIN_SKILLS / SCRIPT):
            return group
    return None


def on_use():
    """Only a grouped Skill may update its own installation."""
    group = None if os.environ.get("QIN_SKILLS_OFFLINE") == "1" else owned_group()
    if group is None:
        return
    today = date.today()
    if last_check(group).get("day") != today.isoformat() and check_daily(group, today) == "updated":
        print("updated")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("use", "check", "status", "enable", "disable", "session", "sync"))
    parser.add_argument("--commit", help="Full verified master commit for explicit host synchronization")
    args = parser.parse_args()
    if (args.action == "sync") != (args.commit is not None):
        parser.error("Use sync and --commit together")
    # A previous installation may still invoke this command before any Skill is used.
    if args.action == "session":
        return
    if args.action == "enable":
        parser.error("First-use checks are built in. Session hooks are retired.")
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    try:
        if args.action == "sync":
            print(json.dumps(sync_release(args.commit)))
            return
        if args.action == "use":
            return on_use()
        group = owned_group() or GROUP
        if args.action == "check":
            print(check_daily(group, date.today()))
            return
        # Only Codex ever had the session registration. A plugin layout belongs to another host.
        codex_group = installer.group_layout(group) == "flat"
        registered = legacy_hook_registered(home, remove=args.action == "disable") if codex_group else False
        print(json.dumps({"trigger": "first_use", "registered": registered, "last_check": last_check(group)}))
    except ERRORS as error:
        if args.action == "use":
            print(f"Qin AI update skipped: {error}", file=sys.stderr)
            return
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
