"""Resolve the agent host that runs a Qin Skill: Codex, Claude Code or Gemini.

Every host-specific location and name lives in HOSTS. A script selects one row
with current_host() where the hosts differ, and uses the all-host helpers where
a rule must hold on every host. Codex is the default row.
"""

import argparse
import json
import os
import sys
from pathlib import Path


HOST_ENVIRONMENT = "QIN_SKILL_HOST"
DEFAULT_HOST = "codex"

HOSTS = {
    "codex": {
        "label": "Codex",
        # Configuration home: an environment variable names it directly.
        "home_environment": "CODEX_HOME",
        "home_environment_holds_parent": False,
        "home_directory": ".codex",
        # User Skills root, relative to the user's home or to the host home.
        "skills_root": (".agents", "skills"),
        "skills_root_in_host_home": False,
        "project_skills": ".agents/skills",
        "pack_layout": "flat",
        "pack_registry": None,
        "global_guidance": "AGENTS.md",
        "global_override": "AGENTS.override.md",
        "legacy_skills": "skills",
        "markers": (),
        "session_environment": ("CODEX_THREAD_ID", "CODEX_SESSION_ID"),
        "storage_components": (".codex", ".agents", "codex-runtimes"),
        "storage_prefixes": ("openai.codex_",),
        "cli": "codex",
    },
    "claude": {
        "label": "Claude Code",
        "home_environment": "CLAUDE_CONFIG_DIR",
        "home_environment_holds_parent": False,
        "home_directory": ".claude",
        "skills_root": ("skills",),
        "skills_root_in_host_home": True,
        "project_skills": ".claude/skills",
        "pack_layout": "plugin",
        "pack_registry": None,
        "global_guidance": "CLAUDE.md",
        "global_override": None,
        "legacy_skills": None,
        "markers": ("CLAUDECODE",),
        "session_environment": ("CLAUDE_CODE_SESSION_ID",),
        "storage_components": (".claude",),
        "storage_prefixes": (),
        "cli": "claude",
    },
    "gemini": {
        "label": "Gemini",
        # GEMINI_CLI_HOME names the parent; the host creates .gemini inside it.
        "home_environment": "GEMINI_CLI_HOME",
        "home_environment_holds_parent": True,
        "home_directory": ".gemini",
        "skills_root": (".agents", "skills"),
        "skills_root_in_host_home": False,
        "project_skills": ".agents/skills",
        "pack_layout": "flat",
        "pack_registry": ("config", "skills.json"),
        "global_guidance": "GEMINI.md",
        "global_override": None,
        "legacy_skills": None,
        "markers": ("GEMINI_CLI",),
        "session_environment": ("GEMINI_SESSION_ID",),
        "storage_components": (".gemini",),
        "storage_prefixes": (),
        "cli": "gemini",
    },
}


def host_names():
    return tuple(HOSTS)


def _environment(environ):
    return os.environ if environ is None else environ


def _checked(name):
    if name not in HOSTS:
        raise ValueError(f"Unknown Skill host: {name}. Use one of: {', '.join(HOSTS)}")
    return name


def host_home(host=None, environ=None):
    """Return the host's configuration home without requiring it to exist."""
    environment = _environment(environ)
    row = HOSTS[_checked(host or current_host(environ))]
    configured = str(environment.get(row["home_environment"]) or "").strip()
    if not configured:
        return Path.home() / row["home_directory"]
    base = Path(configured).expanduser()
    return base / row["home_directory"] if row["home_environment_holds_parent"] else base


def _inside(path, owner):
    return path == owner or owner in path.parents


def current_host(environ=None, script=None):
    """Select the host: explicit setting, then the script's host home, then a host marker."""
    environment = _environment(environ)
    explicit = str(environment.get(HOST_ENVIRONMENT) or "").strip().lower()
    if explicit:
        return _checked(explicit)
    location = Path(script or __file__).expanduser().absolute()
    for name in HOSTS:
        if _inside(location, host_home(name, environment).expanduser().absolute()):
            return name
    for name, row in HOSTS.items():
        if any(str(environment.get(marker) or "").strip() not in {"", "0"} for marker in row["markers"]):
            return name
    return DEFAULT_HOST


def user_skills_root(host=None, environ=None):
    name = _checked(host or current_host(environ))
    row = HOSTS[name]
    base = host_home(name, environ) if row["skills_root_in_host_home"] else Path.home()
    return base.joinpath(*row["skills_root"])


def global_guidance_path(host=None, environ=None):
    name = _checked(host or current_host(environ))
    return host_home(name, environ) / HOSTS[name]["global_guidance"]


def global_override_path(host=None, environ=None):
    name = _checked(host or current_host(environ))
    override = HOSTS[name]["global_override"]
    return host_home(name, environ) / override if override else None


def legacy_skills_root(host=None, environ=None):
    """Only Codex had an earlier user Skills root inside its configuration home."""
    name = _checked(host or current_host(environ))
    legacy = HOSTS[name]["legacy_skills"]
    return host_home(name, environ) / legacy if legacy else None


def installed_pack_files(pack, relative, home=None):
    """List where each host keeps one file of an installed pack, Codex first, without requiring it to exist."""
    paths = []
    for name, row in HOSTS.items():
        if home is None:
            root = user_skills_root(name)
        else:
            root = (Path(home) / row["home_directory"] if row["skills_root_in_host_home"] else Path(home)).joinpath(*row["skills_root"])
        group = root / pack
        path = group / "skills" / relative if row["pack_layout"] == "plugin" else group / relative
        if path not in paths:
            paths.append(path)
    return tuple(paths)


def all_host_homes(environ=None):
    return tuple(host_home(name, environ) for name in HOSTS)


def storage_component(part):
    """Recognize a path component that belongs to any host's storage or installed Skills."""
    lowered = part.lower()
    return any(lowered in row["storage_components"] or lowered.startswith(row["storage_prefixes"]) for row in HOSTS.values())


def host_directory_names():
    """Name the directories holding host configuration or user Skills, for discovery to skip."""
    names = set()
    for row in HOSTS.values():
        names.add(row["home_directory"])
        if not row["skills_root_in_host_home"]:
            names.add(row["skills_root"][0])
    return frozenset(names)


def session_environment_names():
    return tuple(name for row in HOSTS.values() for name in row["session_environment"])


def describe(host=None, environ=None):
    name = _checked(host or current_host(environ))
    row = HOSTS[name]
    override = global_override_path(name, environ)
    legacy = legacy_skills_root(name, environ)
    registry = row["pack_registry"]
    return {
        "host": name,
        "label": row["label"],
        "home": str(host_home(name, environ)),
        "user_skills_root": str(user_skills_root(name, environ)),
        "project_skills": row["project_skills"],
        "pack_layout": row["pack_layout"],
        "pack_registry": str(host_home(name, environ).joinpath(*registry)) if registry else None,
        "global_guidance": str(global_guidance_path(name, environ)),
        "global_override": str(override) if override else None,
        "legacy_skills_root": str(legacy) if legacy else None,
        "session_environment": list(row["session_environment"]),
        "cli": row["cli"],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", choices=host_names(), help="Describe this host instead of the detected one")
    args = parser.parse_args(argv)
    try:
        print(json.dumps(describe(args.host), indent=2))
    except ValueError as error:
        parser.exit(2, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
