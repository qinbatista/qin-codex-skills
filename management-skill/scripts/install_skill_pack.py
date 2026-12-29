"""Install Qin AI Skill once and connect Codex, Claude Code and Gemini."""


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


PACK = "qin-ai-skill"
LEGACY = "qin-codex-skills"
PACKS = (PACK,)
SKILLS = ("task-analyze-skill", "workflow-skill", "code-skill", "prompt-skill",
          "verify-skill", "optimization-skill", "project-memory-skill", "management-skill")
LINK_MANIFEST = {"name": PACK, "description": "Qin AI Skill shared installation", "author": {"name": "Qin"}}
GUIDANCE = {"codex": "AGENTS.md", "claude": "CLAUDE.md", "gemini": "GEMINI.md"}
# Exact v1 release inventories for installs without a usable daily record.
LEGACY_RELEASES = {
    "413b8963728126d4378c16dcd1370f76f818604a6a064238b865376d1d10c292",  # 406f78b8
    "4179a2174e7f9d1a3beef1fdbfe431290b61768db40b4b72d596f52f197f7f6b",  # b15cfe2b
    "fa308594bb47f8ed53db2ce66e26948f608c666c7642358e9cc782c9883fbd63",  # 9f2fc602
    "a1b9dfac8bb20548620fc9f0a1e3873ad7eca1ba07f77fa8d678c01873ae716a",  # 2f2d7228
    "d18d8c1a8c1fb5f7bc54e9f83ac93185bb46068303fa31556f1ea7cddc262633",  # fdb157ea
    "10ace7bbe47c3863ab278daa71b96dda452f87b0db606793276c8cdd921c0411",  # f5c5b696
    "cc578b0daed4402d626cb6b1ce0817d833b2296f2cf9fee6b8bc9c4f2a373d64",  # 9bfb911c
    "6938dbc3c1a5023945096c7c5c1873b79ac9290df18f24973a15245db46c3cfa",  # 453f1abc
    "135b8aee499b0825c3456c2b156509fcb9143ba529200522f46bffecee7b33df",  # f6cb7993
    "551599c6a18b0ca2af15174dcc0d227aa414a235a6f9b878d77127eb419d2715",  # ed114b8a
    "41a3f1544755ad840dd897f047024ff805f314cb4e04050cb95aba7da06b2c5a",  # 30dbc4fe
    "9320c2900f0dd9faadf1cd6d963232e0294b34eb69bc5fddd93a9b715151f694",  # c9c2b89d
    "a99014196e2263f94595849a5fe89580f9b819fd7e4604c558b1c8ee53acc66e",  # 79816262
    "aed57a014726b62c65d214d38c29f90e5a5126ce4c4f53666d6923afcaa6d79c",  # 13902664
    "c6fc7c37853e135d9279c3ad80e2038e85c38148647f829411e51db72783d9b9",  # 55f72e64
    "55dd817614da1d2aee2081710e089efa735edaa76e9d0cfcceca25d039f12995",  # f4396a0c
    "871e9f93ed52469ed31e96bb41e1e7d9c98e5cd9ce2a239a46694282a3e46655",  # 124b9455
    "2c98bd8965403b4bb82f03f003c435184244c9b90d59f71f9174ff45bed83073",  # 9dab6351
    "4405e883ecd7d27852fa1de3ae8f5e4cb62f34a60d0f74a53742e5046b29c12b",  # 292de847
    "d7c551f360488939df29eab47c4c834adef834fb598039fd67e7bb91725e1380",  # 6929157d
    "e3522c419f8c18bd3c857adb15fa05a1fbed01b4e7e34ecce81a49d368628531",  # 9f9a365d
    "f42cfae5637484d5ad01aea0d30e214384b9b03823951c632ff283f49e0c939d",  # d51a8392
    "514cd9ddad5874486432e1fb940a90b764517448fce47c30447f9e432c96ea2e",  # 0e87d90c
    "8029bf93945b0d6c0f887ca34440b606109b7fbb0fddb3ff58f9f895bcb3d635",  # 9ff8c307
    "4277524f041ae57405d67ba160b2f04ce18877ebf15d4972697f7026de1c98e9",  # 214237cc
    "07349d0b5b03d26bf486ff493d1cb2d7b518cf1873c1ee725c7706ed3a477792",  # 493cb98d
    "d93d9253fa6b46c3d0e2688687a6b91818a91a29a90840842359f3d46bb1d36e",  # b54fdf03
    "1b8e43de259603915265587bff5d0a67c1f86e27a6e61e4b4d26e933a954be27",  # f6493a09
    "b622eddeaed475ed9e7b26c5032c4dc34dbf66867d96f9a51c62ae52a9b992b1",  # 6677fbd8
    "3900d22dc3370eb035e340a5afa5b78f58c8bfd7e4f01e5d076e8f07a075ec94",  # f01d3813
    "2757c599eabbbf3a004eb928edcc1034545f276c6f28026ba862a9146d946f9a",  # 229b7bf7
    "826b6882a46633efd8068a707172c90fa65fe3e79313f0dda78770763d9ccb6d",  # 6e0688bc
    "2c187ea4a57030176d597ebb514ea3903bfcea192be5ee678a81b2c8209b657e",  # 8ef2e3a9
    "445d7fd527c1858062aaaf1ade2eb3c1e2c1d5d7e68ef9a2e1eb9c8e6e6153ce",  # d4b87a3b
    "5127498dc9ff604b1851709a0b7d0f9bbe804f989d9838ef3c42c3bafd55a1fb",  # f21bbfb9
    "3e2e666e67746ff2d3f4e1b7b27b63b0d853fe94f2f61bb22bfdad492ac6c046",  # bb029f78
    "901309cc2dc40c7e5eeb8d14e8761d342a5831c3c6eb2d775f4f2bccb016b792",  # 549a748a
    "544a334f4a86f7754ce5e01e55d8b21a6325a90ba519876fc854e2cad80ecbe5",  # 6dce6a8b
    "34df62d49466240a4bee13f2097c49636f57e269d4500156e75265f3279431f7",  # c4bf821e
    "b4184a1431192a2cde8c8f439230d3806f8412e4e92276ec5f8dd0db26c4186f",  # 1efdb354
    "8a643ce90624d2d252fa58d14d8b2a6f8e664a7393ad32fcd5c8179d74cefe6b",  # 8fa2ad59
    "894bde252a321b6b16f6a85c020d288e805bb5454cafe3878e031f68e929b23c",  # 93d096fd
    "f7efbdc0ce72910a665ccd97de4a603368ea8dbdc9d881ed666fa369812f2a1c",  # c3931588
    "16d6c554f601cb0778def247f01c10f7361cafb6779cd3871237f70a59442253",  # 3900d24e
    "99842220a13513f157c0bad0b317488930e45b5632d2f63f7e382a5842bda472",  # b3b929cc
    "41baa19a8771ac4f1eb3306bc1a18e5d8a76ca847b817cd981c514a586882e80",  # ad6482d8
    "d3b417a7d453d5822d5866c3ff642d1a47e32539a461820472f3c05e881568c5",  # 747ce146
    "f8351ae46613b68a38fc534e61fc8b0f28ec23da9c2313e9175d6f81b7089273",  # 71e9ff07
    "91bc7050de65ad177a9d11df86c0679964328e376269ecff3396ba41fe82b425",  # 8c6b981a
    "ba60c867b4208425d24ae07b0f06413c1654500054f08ab78db5b55be6f269f8",  # 5acdbaad
    "b68c11c7732f918083f28027246c9b26a2d114e91d3c60d4aaa18f2c1c0525a8",  # de139843
    "5c2885538dc20028eba5ffb538b586f52c91e8a0c83e7b8bf72c3883bbfbb712",  # 87485add
    "d7ae42fd29a2417d6894ac76038bf81a5584faed30ae4b7a9bba6c0592047a77",  # 9ac2e060
    "810a0bbf571fb1438bea87562ce9b3556eab2f5d2a126a92b8b08ed6e857ef50",  # 4b290a52
}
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


def files_fingerprint(files):
    inventory = {path.as_posix(): hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()
                 for path, (content, mode) in files.items()}
    return hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()


def record_installation(group, pack, files):
    """Trust only the downloaded package and count the explicit install as today's check."""
    data = group / "Cache" / "skill-updates"
    state = data / "daily.sqlite3"
    if any(path.is_symlink() for path in (group, group / "Cache", data, state)):
        raise ValueError("Linked update path needs review")
    data.mkdir(parents=True, exist_ok=True)
    baseline = files_fingerprint(files)
    with closing(sqlite3.connect(state, timeout=3)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS checks (id INTEGER PRIMARY KEY, day TEXT, result TEXT, baseline TEXT)")
        db.execute("INSERT OR REPLACE INTO checks (id,day,result,baseline) VALUES (1,?,'current',?)", (date.today().isoformat(), baseline))


def shared_link(shell, group):
    """Recognize only our exact plugin shim, never an unrelated directory or redirect."""
    if not os.path.lexists(shell):
        return False
    if not real_directory(shell):
        raise ValueError(f"Review the linked plugin root: {shell}")
    link = shell / PLUGIN_SKILLS
    if not os.path.lexists(link) or real_directory(link):
        return False
    metadata = shell / CLAUDE_MANIFEST
    if (not link.is_symlink() and not getattr(os.path, "isjunction", lambda _: False)(link)
            and not (os.name == "nt" and link.is_dir())):
        raise ValueError(f"Expected a managed plugin link: {link}")
    if (link.resolve() != group or not real_directory(metadata.parent) or metadata.is_symlink()
            or not metadata.is_file() or json.loads(metadata.read_bytes()) != LINK_MANIFEST
            or set(metadata.parent.iterdir()) != {metadata}
            or set(p.name for p in shell.iterdir()) - {PLUGIN_SKILLS, metadata.parent.name, "Cache", ".DS_Store"}):
        raise ValueError(f"Review the existing plugin before changing it: {shell}")
    return True


def package_fingerprint(group, layout):
    """Use the same normalized Git blob IDs as the daily updater, excluding live Cache."""
    plugin = layout == "plugin"
    if plugin:
        manifest = group / CLAUDE_MANIFEST
        source = PurePosixPath("plugin.json")
        generated = layout_files({source: ((group / source).read_bytes(), 0)}, layout)
        if (not real_directory(manifest.parent) or manifest.is_symlink()
                or set(manifest.parent.iterdir()) != {manifest}
                or manifest.read_bytes() != generated[CLAUDE_MANIFEST][0]):
            raise ValueError(f"Review the local plugin manifest: {manifest}")
    inventory = {}
    folders = [group]
    while folders:
        for path in folders.pop().iterdir():
            if path.is_symlink():
                raise ValueError(f"Review linked installation files: {path}")
            if path == group / "Cache" or path.name in ("__pycache__", ".DS_Store"):
                continue
            if plugin and path == (group / CLAUDE_MANIFEST).parent:
                continue
            if real_directory(path):
                folders.append(path)
                continue
            if not path.is_file():
                raise ValueError(f"Unexpected file: {path}")
            name = path.relative_to(group)
            if plugin and name.as_posix() != "plugin.json":
                if name.parts[0] != PLUGIN_SKILLS:
                    raise ValueError(f"Unexpected plugin file: {path}")
                name = name.relative_to(PLUGIN_SKILLS)
            if name.as_posix() in inventory:
                raise ValueError(f"Duplicate package path: {path}")
            content = path.read_bytes()
            inventory[name.as_posix()] = hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()
    return hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()


def trusted_group(group, name, layout, expected=None):
    """Require a verified baseline before touching an old or locally edited package."""
    cache = group / "Cache"
    db_path = cache / "skill-updates" / "daily.sqlite3"
    for item in (group.parent.parent, group.parent, group, cache, db_path.parent, db_path):
        if os.path.lexists(item) and (item.is_symlink() or (item != db_path and not real_directory(item))):
            raise ValueError(f"Review linked installation path: {item}")
    if not require_group(group, name) or not (group / "plugin.json").is_file():
        return None
    current = package_fingerprint(group, layout)
    if current == expected and name == PACK:
        return current  # Resume a verified download after an interrupted registration.
    if db_path.is_file():
        with closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT baseline FROM checks WHERE id=1").fetchone()
        if row == (current,):
            return current
    if name == LEGACY and current in LEGACY_RELEASES:
        return current
    raise ValueError(f"Review unverified local changes before upgrading: {group}")


def registry_plan(registry, group, remove):
    """Replace the exact legacy registration and preserve unrelated entries and options."""
    if registry.is_symlink() or registry.parent.is_symlink():
        raise ValueError(f"Review linked registry: {registry}")
    original = registry.read_bytes() if registry.exists() else None
    data = registry_entries(registry)
    entries = data["entries"]
    paths = {group} if remove else {group, group.with_name(LEGACY)}
    matches = [entry for entry in entries if isinstance(entry, dict) and isinstance(entry.get("path"), str)
               and Path(entry["path"]).expanduser() in paths]
    saved = max(matches, key=len, default={})
    if not remove and any(key != "path" and (key not in saved or saved[key] != value)
                          for entry in matches for key, value in entry.items()):
        raise ValueError(f"Review conflicting Skill registrations: {registry}")
    listed = "~/" + group.relative_to(Path.home().resolve()).as_posix()
    replacement = {**saved, "path": listed}
    result = [entry for entry in entries if entry not in matches]
    if not remove:
        result.insert(entries.index(matches[0]) if matches else len(result), replacement)
    if result == entries:
        return None
    data["entries"] = result
    return original, (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_if_unchanged(path, before, after):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        pending = Path(temp) / "new"
        pending.write_bytes(after)
        pending.chmod(stat.S_IMODE(path.stat().st_mode) if before is not None else 0o600)
        if path.is_symlink() or (path.read_bytes() if path.exists() else None) != before:
            raise ValueError(f"File changed during setup: {path}")
        pending.replace(path)


def routing_plans(remove=False):
    """Move existing opt-in routing blocks only. Preserve personal instructions byte for byte."""
    plans = {}
    for host, filename in GUIDANCE.items():
        path = host_home(host) / filename
        if not path.is_file():
            continue
        original = path.read_bytes()
        owner = PACK if remove else LEGACY
        start, end = (f"<!-- {prefix}{owner} routing -->".encode() for prefix in ("", "/"))
        if start not in original and end not in original:
            continue
        if (path.is_symlink() or original.count(start) != 1 or original.count(end) != 1
                or original.index(start) > original.index(end)
                or (not remove and f"<!-- {PACK} routing -->".encode() in original)):
            raise ValueError(f"Review ambiguous Skill routing in {path}")
        left, right = original.index(start), original.index(end) + len(end)
        updated = b"" if remove else original[left:right].replace(LEGACY.encode(), PACK.encode()).replace(
            b"Qin Codex Skills", b"Qin AI Skill")
        plans[path] = original, original[:left] + updated + original[right:]
    return plans


def install_link(shell, group):
    """Expose the same payload through a Claude plugin. A Windows junction needs no developer mode."""
    shell.mkdir(parents=True, exist_ok=True)
    link = shell / PLUGIN_SKILLS
    manifest = shell / CLAUDE_MANIFEST
    manifest.parent.mkdir()
    try:
        manifest.write_text(json.dumps(LINK_MANIFEST, indent=2) + "\n", encoding="utf-8")
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(group), str(link))
        else:
            link.symlink_to(group, target_is_directory=True)
    except BaseException:
        manifest.unlink(missing_ok=True)
        manifest.parent.rmdir()
        raise


def unlink_shell(shell):
    link = shell / PLUGIN_SKILLS
    if link.is_symlink():
        link.unlink()
    else:
        link.rmdir()  # Windows junction only. Never traverse the linked payload.
    manifest = shell / CLAUDE_MANIFEST
    manifest.unlink()
    manifest.parent.rmdir()
    if not any(shell.iterdir()):
        shell.rmdir()


def retire_verified(old, destination, layout, original):
    """Detach only a verified v1 group after all three new entry points resolve."""
    if original is None:
        return
    lock = old.parent / f".{LEGACY}.install-lock"
    lock.mkdir()
    try:
        if trusted_group(old, LEGACY, layout) != original:
            raise ValueError(f"Installation changed during migration: {old}")
        stage = Path(tempfile.mkdtemp(dir=old.parent, prefix=".qin-migrate-"))
        retired = stage / "previous"
        old.rename(retired)
        try:
            if package_fingerprint(retired, layout) != original:
                raise ValueError(f"Installation changed during migration: {old}")
            cache = retired / "Cache"
            if cache.exists():
                target = destination / "Cache"
                if target.exists():
                    target = target / LEGACY
                if os.path.lexists(target) or not real_directory(cache):
                    raise ValueError(f"Existing migration data needs review: {target}")
                cache.rename(target)
        except BaseException:
            # On a failed rollback leave the recovery directory intact.
            retired.rename(old)
            stage.rmdir()
            raise
        shutil.rmtree(stage)
    finally:
        lock.rmdir()


def install_shared(files, scratch=None):
    """Serialize registration and migration in addition to the per-package write lock."""
    root = skills_root("codex")
    for path in (root.parent, root):
        path.mkdir(exist_ok=True)
        if not real_directory(path):
            raise ValueError(f"Review the installation path: {path}")
    lock = root / f".{PACK}.setup-lock"
    lock.mkdir()
    try:
        return configure_hosts(files, scratch)
    finally:
        lock.rmdir()


def configure_hosts(files, scratch):
    """Preflight both legacy layouts and use one payload and one daily record for all hosts."""
    group = skills_root("codex") / PACK
    shell = skills_root("claude") / PACK
    registry = host_home("gemini").joinpath(*HOSTS["gemini"]["registry"])
    remove = files is None
    if not remove and not all(PurePosixPath(name, "SKILL.md") in files for name in SKILLS):
        raise ValueError("Incomplete Qin AI Skill release")
    if group == shell or shell in group.parents or group in shell.parents:
        raise ValueError("Host installations must have independent entry paths")
    for item in (shell.parent, shell, shell / "Cache"):
        if os.path.lexists(item) and not real_directory(item):
            raise ValueError(f"Review the plugin path: {item}")
    linked = shared_link(shell, group)
    if not linked and shell.is_dir() and any(p.name != "Cache" for p in shell.iterdir()):
        raise ValueError(f"Review an independent plugin before linking: {shell}")
    expected = None if remove else files_fingerprint(files)
    before = trusted_group(group, PACK, "flat", expected)
    legacy = []
    if not remove:
        for destination, layout in ((group, "flat"), (shell, "plugin")):
            old = destination.with_name(LEGACY)
            if os.path.lexists(old.parent / f".{LEGACY}.install-lock"):
                raise ValueError(f"An earlier installation is busy: {old}")
            identity = trusted_group(old, LEGACY, layout)
            if identity and (old / "Cache").exists() and os.path.lexists(destination / "Cache" / LEGACY):
                raise ValueError(f"Existing migration data needs review: {destination}")
            legacy.append((old, destination, layout, identity))
    plan = registry_plan(registry, group, remove)
    guidance = routing_plans(remove)
    if remove:
        if linked:
            unlink_shell(shell)
        if plan:
            write_if_unchanged(registry, *plan)
        for path, change in guidance.items():
            write_if_unchanged(path, *change)
        apply_pack(group.parent, PACK, None, scratch)
        return group

    def check_original(target):
        if trusted_group(target, PACK, "flat", expected) != before:
            raise ValueError(f"Installation changed during download: {target}")

    apply_pack(group.parent, PACK, files, scratch, before_replace=check_original)
    if package_fingerprint(group, "flat") != expected:
        raise ValueError("Shared package verification failed")
    if not linked:
        install_link(shell, group)
    if plan:
        write_if_unchanged(registry, *plan)
    if not shared_link(shell, group) or registry_plan(registry, group, False) is not None:
        raise ValueError("Host registration verification failed")
    for path, change in guidance.items():
        write_if_unchanged(path, *change)
    for item in legacy:
        retire_verified(*item)
    record_installation(group, PACK, files)
    return group


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "update", "uninstall"))
    parser.add_argument("pack", nargs="?", choices=(*PACKS, LEGACY), default=PACK)
    parser.add_argument("--staging-dir", type=Path, help="Existing scratch directory on the installation volume")
    parser.add_argument("--host", choices=tuple(HOSTS), help="Optional single-host installation. The default connects all three hosts")
    args = parser.parse_args()
    try:
        # Preserve scoped commands invoked from a separately installed plugin.
        script = Path(__file__).absolute()
        plugin = skills_root("claude") / PACK
        scoped = plugin / PLUGIN_SKILLS in script.parents and (plugin / "plugin.json").is_file()
        if args.pack == LEGACY:
            if args.action == "uninstall":
                raise ValueError("Migrate with update first, then uninstall the shared installation")
            args.pack = PACK
            args.host = None
        if args.pack == PACK and not args.host and not scoped:
            files = None if args.action == "uninstall" else package_files(fetch_pack(PACK), PACK)
            location = install_shared(files, args.staging_dir)
            print(f"{'Removed' if files is None else 'Installed'} {PACK} for Codex, Claude Code and Gemini: {location}")
            return
        if args.pack == PACK and shared_link(plugin, skills_root("codex") / PACK):
            raise ValueError("Use the shared command without --host for this installation")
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
