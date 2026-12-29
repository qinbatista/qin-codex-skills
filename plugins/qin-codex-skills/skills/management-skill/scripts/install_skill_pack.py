"""Install a published Qin Skill pack into one user-global directory.

The pack is the same on every host. HOSTS selects where the host loads it from.
"""

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import urllib.request
import zipfile
from contextlib import closing
from datetime import date
from pathlib import Path, PurePosixPath


PACKS = ("qin-codex-skills", "qin-unity-skills")
SOURCE_ARCHIVE = "https://codeload.github.com/qinbatista/{pack}/zip/refs/heads/master"
SKILL_FOLDERS = {"agents", "assets", "references", "scripts"}
OMITTED_NAMES = {"agents.md", "ai-index", "cache", "local", "readme", "test", "tests", "__pycache__"}
MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
HOST_ENVIRONMENT = "QIN_SKILL_HOST"
# This file also runs alone before any Skill is installed, so it carries its own
# installation rows. code-skill/scripts/skill_host.py owns every other host value.
HOSTS = {
    # Codex discovers each Skill directly inside the group.
    "codex": {"home": ("CODEX_HOME", False, ".codex"), "root": (".agents", "skills"), "root_in_host_home": False,
              "layout": "flat", "registry": None, "marker": None},
    # Claude Code loads the group as one plugin with its Skills under skills/.
    "claude": {"home": ("CLAUDE_CONFIG_DIR", False, ".claude"), "root": ("skills",), "root_in_host_home": True,
               "layout": "plugin", "registry": None, "marker": "CLAUDECODE"},
    # Gemini reads the Codex group in place once its Skill registry lists that folder.
    "gemini": {"home": ("GEMINI_CLI_HOME", True, ".gemini"), "root": (".agents", "skills"), "root_in_host_home": False,
               "layout": "flat", "registry": ("config", "skills.json"), "marker": "GEMINI_CLI"},
}
PLUGIN_SKILLS = "skills"
CLAUDE_MANIFEST = PurePosixPath(".claude-plugin", "plugin.json")


def detect_host(environ=None):
    """Match skill_host.current_host: explicit setting, script home, marker, then Codex."""
    environment = os.environ if environ is None else environ
    explicit = str(environment.get(HOST_ENVIRONMENT) or "").strip().lower()
    if explicit:
        if explicit not in HOSTS:
            raise ValueError(f"Unknown Skill host: {explicit}. Use one of: {', '.join(HOSTS)}")
        return explicit
    if script := globals().get("__file__"):
        location = Path(script).expanduser().absolute()
        for name in HOSTS:
            home = host_home(name, environment, lexical=True)
            if location == home or home in location.parents:
                return name
    for name, row in HOSTS.items():
        if row["marker"] and str(environment.get(row["marker"]) or "").strip() not in {"", "0"}:
            return name
    return "codex"


def host_home(host, environ=None, *, lexical=False):
    environment = os.environ if environ is None else environ
    variable, holds_parent, directory = HOSTS[host]["home"]
    configured = str(environment.get(variable) or "").strip()
    base = Path(configured).expanduser() if configured else Path.home()
    # Match the path used for invocation. Keep physical roots for all filesystem operations.
    base = base.absolute() if lexical else base.resolve()
    return base / directory if not configured or holds_parent else base


def skills_root(host, environ=None):
    row = HOSTS[host]
    base = host_home(host, environ) if row["root_in_host_home"] else Path.home().resolve()
    return base.joinpath(*row["root"])


def group_layout(group):
    """Read the layout from the installation itself so an update keeps it."""
    return "plugin" if (group / CLAUDE_MANIFEST).is_file() else "flat"


def layout_files(files, layout):
    """Place the verified package the way the host loads it. The Skill bytes never change."""
    if files is None or layout == "flat":
        return files
    manifest = json.loads(files[PurePosixPath("plugin.json")][0])
    claude = {key: manifest[key] for key in ("name", "version", "description", "author", "repository") if key in manifest}
    placed = {CLAUDE_MANIFEST: ((json.dumps(claude, indent=2) + "\n").encode("utf-8"), 0o644)}
    for path, entry in files.items():
        placed[path if path == PurePosixPath("plugin.json") else PurePosixPath(PLUGIN_SKILLS, *path.parts)] = entry
    return placed


def registry_entries(registry):
    try:
        data = json.loads(registry.read_bytes())
    except FileNotFoundError:
        return {"entries": []}
    except ValueError:
        data = None
    if registry.is_symlink() or not isinstance(data, dict) or not isinstance(data.setdefault("entries", []), list):
        raise ValueError(f"Review the Skill registry before changing it: {registry}")
    return data


def register_group(registry, group, *, remove=False):
    """List the group in the host's Skill registry, or drop it. Other entries stay as written."""
    data = registry_entries(registry)
    home = Path.home().resolve()
    listed = "~/" + group.relative_to(home).as_posix() if home in group.parents else str(group)

    def same(entry):
        path = entry.get("path") if isinstance(entry, dict) else None
        return isinstance(path, str) and Path(path).expanduser() in (group, Path(listed).expanduser())

    kept = [entry for entry in data["entries"] if not same(entry)]
    present = len(kept) != len(data["entries"])
    if remove != present:
        return False
    data["entries"] = kept if remove else [*data["entries"], {"path": listed}]
    registry.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=registry.parent, delete=False) as stream:
        pending = Path(stream.name)
        try:
            stream.write((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
            stream.close()
            pending.replace(registry)
        finally:
            pending.unlink(missing_ok=True)
    return True


def skill_file(relative):
    if relative.parts == ("SKILL.md",):
        return True
    if len(relative.parts) < 2 or relative.parts[0] not in SKILL_FOLDERS:
        return False
    for part in relative.parts[1:]:
        name = part.casefold()
        if name in OMITTED_NAMES or name.startswith((".", "readme.", "github-readme-template")):
            return False
    return relative.suffix.casefold() not in {".pyc", ".pyo", ".log"}


def fetch_pack(pack):
    with urllib.request.urlopen(SOURCE_ARCHIVE.format(pack=pack), timeout=40) as response:
        archive = response.read(MAX_ARCHIVE_BYTES + 1)
    if len(archive) > MAX_ARCHIVE_BYTES:
        raise ValueError("The downloaded package exceeds the supported size.")
    return archive


def package_files(archive, pack):
    files = {}
    seen = set()
    size = 0
    with zipfile.ZipFile(io.BytesIO(archive)) as release:
        for item in release.infolist():
            parts = item.filename.split("/")
            if item.is_dir() or parts[1:3] != ["plugins", pack]:
                continue
            relative = parts[3:]
            if relative == ["plugin.json"]:
                target = PurePosixPath("plugin.json")
            elif len(relative) >= 3 and relative[0] == "skills" and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*-skill", relative[1]):
                if not skill_file(PurePosixPath(*relative[2:])):
                    continue
                target = PurePosixPath(*relative[1:])
            else:
                continue
            mode = item.external_attr >> 16
            key = target.as_posix().casefold()
            if any(part in {"", ".", ".."} or "\\" in part or ":" in part for part in relative):
                raise ValueError(f"Invalid package path: {item.filename}")
            if stat.S_IFMT(mode) not in {0, stat.S_IFREG} or key in seen:
                raise ValueError(f"Invalid package file: {item.filename}")
            size += item.file_size
            if size > MAX_ARCHIVE_BYTES:
                raise ValueError("The expanded package exceeds the supported size.")
            seen.add(key)
            files[target] = release.read(item), mode

    manifest = files.get(PurePosixPath("plugin.json"))
    folders = {path.parts[0] for path in files if len(path.parts) > 1}
    if manifest is None or not matches_manifest(manifest[0], pack):
        raise ValueError("The archive does not contain the selected plugin manifest.")
    if not folders or any(PurePosixPath(folder, "SKILL.md") not in files for folder in folders):
        raise ValueError("The archive is missing a Skill entry.")
    return files


def real_directory(directory):
    info = directory.lstat()
    attributes = getattr(info, "st_file_attributes", 0)
    return stat.S_ISDIR(info.st_mode) and not (attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def matches_manifest(contents, pack):
    metadata = json.loads(contents)
    return isinstance(metadata, dict) and metadata.get("name") == pack


def require_group(destination, pack):
    try:
        if not real_directory(destination):
            raise ValueError(f"Expected a regular package directory: {destination}")
    except FileNotFoundError:
        return False
    cache = destination / "Cache"
    if cache.exists() or cache.is_symlink():
        if not real_directory(cache):
            raise ValueError(f"Expected a regular Cache directory: {cache}")
        # A plugin can populate its runtime Cache before the first grouped install.
        if list(destination.iterdir()) == [cache]:
            return True
    manifest = destination / "plugin.json"
    if not manifest.is_file() or manifest.is_symlink() or not matches_manifest(manifest.read_bytes(), pack):
        raise ValueError(f"This directory does not belong to {pack}: {destination}")
    return True


def replace_around_cache(destination, incoming, previous):
    """Leave the live Cache tree in place, including nested repositories and open databases."""
    previous.mkdir()
    moves = []
    try:
        for source, target in ((destination, previous), (incoming, destination)):
            if not source.exists():
                continue
            for entry in list(source.iterdir()):
                if entry.name.casefold() == "cache":
                    continue
                moved = entry.rename(target / entry.name)
                moves.append((moved, entry))
    except BaseException:
        for moved, original in reversed(moves):
            moved.rename(original)
        previous.rmdir()
        raise


def apply_pack(root, pack, files, scratch=None, *, before_replace=None):
    if pack not in PACKS:
        raise ValueError(f"Unknown Skill pack: {pack}")
    try:
        parent_is_directory = real_directory(root.parent)
    except FileNotFoundError:
        if files is None:
            return root / pack
        root.parent.mkdir(parents=True, exist_ok=True)
        parent_is_directory = real_directory(root.parent)
    if not parent_is_directory:
        raise ValueError(f"Expected a regular parent directory: {root.parent}")
    if files is not None:
        root.mkdir(exist_ok=True)
    try:
        root_is_directory = real_directory(root)
    except FileNotFoundError:
        return root / pack
    if not root_is_directory:
        raise ValueError(f"Expected a regular Skills root: {root}")
    destination = root / pack
    lock = root / f".{pack}.install-lock"
    try:
        lock.mkdir()
    except FileExistsError as error:
        raise ValueError(f"Another operation owns this Skill pack: {lock}") from error

    try:
        installed = require_group(destination, pack)
        keep_cache = installed and (destination / "Cache").is_dir()
        if files is None and not keep_cache:
            if installed:
                shutil.rmtree(destination)
            return destination

        stage_parent = scratch or root
        if not real_directory(stage_parent) or stage_parent.stat().st_dev != root.stat().st_dev:
            raise ValueError("The staging directory must be on the same volume as the Skills directory.")
        stage = Path(tempfile.mkdtemp(prefix=f".{pack}-", dir=stage_parent))
        incoming = stage / "incoming"
        previous = stage / "previous"
        try:
            for relative, (contents, mode) in (files or {}).items():
                target = incoming.joinpath(*relative.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(contents)
                target.chmod(0o755 if mode & 0o111 else 0o644)
            if before_replace is not None:
                before_replace(destination)
            if keep_cache:
                replace_around_cache(destination, incoming, previous)
            else:
                if installed:
                    destination.rename(previous)
                incoming.rename(destination)
        except BaseException:
            if previous.exists():
                if keep_cache:
                    raise RuntimeError(f"Package rollback needs recovery at {previous}")
                previous.rename(destination)
            shutil.rmtree(stage)
            raise
        else:
            shutil.rmtree(stage)
        return destination
    finally:
        lock.rmdir()


def record_installation(group, pack, files):
    """Trust only the downloaded package and count the explicit install as today's check."""
    data = group / "Cache" / "skill-updates"
    state = data / "daily.sqlite3"
    installer = data / "install_skill_pack.py"
    if any(path.is_symlink() for path in (group, group / "Cache", data, state, installer)):
        raise ValueError("Linked update path needs review")
    data.mkdir(parents=True, exist_ok=True)
    if pack == "qin-unity-skills":
        # Unity also works on machines that have never installed Qin Codex.
        with tempfile.TemporaryDirectory(dir=data) as stage:
            copy = Path(stage) / installer.name
            copy.write_bytes(Path(__file__).read_bytes())
            copy.replace(installer)
    inventory = {path.as_posix(): hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()
                 for path, (content, mode) in files.items()}
    baseline = hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()
    with closing(sqlite3.connect(state, timeout=3)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS checks (id INTEGER PRIMARY KEY, day TEXT, result TEXT, baseline TEXT)")
        db.execute("INSERT OR REPLACE INTO checks (id,day,result,baseline) VALUES (1,?,'current',?)", (date.today().isoformat(), baseline))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "update", "uninstall"))
    parser.add_argument("pack", choices=PACKS)
    parser.add_argument("--staging-dir", type=Path, help="Existing scratch directory on the installation volume")
    parser.add_argument("--host", choices=tuple(HOSTS), help="Agent host to install for. Defaults to the detected host, then Codex")
    args = parser.parse_args()
    try:
        host = args.host or detect_host()
        row = HOSTS[host]
        files = None if args.action == "uninstall" else package_files(fetch_pack(args.pack), args.pack)
        location = apply_pack(skills_root(host), args.pack, layout_files(files, row["layout"]), args.staging_dir)
        if files is not None:
            record_installation(location, args.pack, files)
        if row["registry"]:
            register_group(host_home(host).joinpath(*row["registry"]), location, remove=files is None)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, zipfile.BadZipFile) as error:
        parser.exit(1, f"{error}\n")
    print(f"{'Removed' if files is None else 'Installed'} {location}")


if __name__ == "__main__":
    main()
