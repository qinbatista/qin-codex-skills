"""Select a tested Python for Qin helpers without importing project code."""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code-skill" / "scripts"))
from hidden_process import hidden_process_options


PROBE = """
import importlib, json, platform, sys
info = sys.version_info
missing = []
for name in sys.argv[1:]:
    try:
        importlib.import_module(name)
    except Exception:
        missing.append(name)
print(json.dumps(dict(executable=sys.executable, version=list(info[:3]),
                      stable=info.releaselevel == "final", missing=missing,
                      machine=platform.machine(), system=sys.platform)))
"""


def version(value):
    if not re.fullmatch(r"(?:3|4)\.\d{1,2}(?:\.\d{1,3})?", value):
        raise argparse.ArgumentTypeError("Use a numeric Python version such as 3.12 or 3.12.2")
    parts = tuple(map(int, value.split(".")))
    return parts if len(parts) == 3 else (*parts, 0)


def command_output(command, timeout=6):
    """Do not forward child output, credentials or unexpected prompts to a consuming CLI."""
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, **hidden_process_options())
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode:
        return None
    return result.stdout.decode("utf-8", errors="replace").strip()


def uv_inventory(uv, selection):
    if not uv:
        return []
    raw = command_output([uv, "--no-config", "--offline", "python", "list", "--managed-python", selection, "--output-format", "json"])
    try:
        rows = json.loads(raw or "[]")
    except ValueError:
        return []
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict) and row.get("implementation") == "cpython"
            and row.get("variant") == "default" and re.fullmatch(r"3\.\d+\.\d+", str(row.get("version")))]


def candidates(uv):
    """Keep virtual-environment executables intact even when they link to the same base."""
    user_bin = Path.home() / ".local" / "bin"
    bundled = Path.home() / ".cache" / "codex-runtimes" / "codex-primary-runtime" / "dependencies" / "python"
    paths = [sys.executable, shutil.which("python3"), shutil.which("python")]
    paths.extend(shutil.which(name, path=str(folder)) for folder in (user_bin, bundled / "bin", bundled) for name in ("python3", "python"))
    # uv shortens managed paths inside its working directory. Preserve the venv path.
    for row in uv_inventory(uv, "--only-installed"):
        if isinstance(row.get("path"), str) and row["path"]:
            paths.append(str(Path(row["path"]).absolute()))
    unique = {}
    for path in paths:
        if not isinstance(path, str) or not Path(path).is_absolute():
            continue
        if path != sys.executable and sys.platform == "win32" and Path(path).parent.name.casefold() == "windowsapps":
            continue
        location = Path(path)
        if location.is_file():
            key = location if (location.parent.parent / "pyvenv.cfg").is_file() else location.resolve()
            unique.setdefault(key, path)
    return list(unique.values())[:24]


def probe(executable, modules):
    raw = command_output([executable, "-IB", "-c", PROBE, *modules])
    try:
        result = json.loads(raw or "null")
    except ValueError:
        return None
    if not isinstance(result, dict) or not result.get("stable") or result.get("system") != sys.platform:
        return None
    numbers = result.get("version")
    if not isinstance(numbers, list) or len(numbers) != 3 or not all(type(n) is int for n in numbers):
        return None
    if not isinstance(result.get("executable"), str) or not Path(result["executable"]).is_absolute():
        return None
    if not isinstance(result.get("missing"), list) or not all(item in modules for item in result["missing"]):
        return None
    return result


def install_latest(uv, minimum, before, installed):
    """Use the host-specific uv catalog. Never replace PATH aliases or the project's interpreter."""
    if os.environ.get("QIN_SKILLS_OFFLINE") == "1" or os.environ.get("UV_OFFLINE", "").lower() in {"1", "true"}:
        return "offline"
    if not uv:
        return "uv_unavailable"
    versions = [version(row["version"]) for row in uv_inventory(uv, "--only-downloads")]
    latest = max((v for v in versions if minimum <= v < before), default=None)
    if not latest:
        return "no_compatible_download"
    if installed and latest <= installed:
        return "current"
    release = ".".join(map(str, latest))
    if command_output([uv, "--no-config", "python", "install", "--no-bin", release], timeout=180) is None:
        return "install_failed"
    return latest


def resolve(minimum, before, modules, *, python=None, install=False):
    """Select the newest working stable interpreter within the given version range."""
    uv = None if python else shutil.which("uv") or shutil.which("uv", path=str(Path.home() / ".local" / "bin"))
    checked = {}
    update = "not_requested"
    for attempt in range(2 if install else 1):
        for path in [python] if python else candidates(uv):
            if path not in checked:
                checked[path] = probe(path, modules)
        eligible = [row for row in checked.values() if row and minimum <= tuple(row["version"]) < before]
        best = max((row for row in eligible if not row["missing"]), key=lambda row: row["version"], default=None)
        if not install or attempt or python:
            break
        present = max((tuple(row["version"]) for row in eligible), default=None)
        update = install_latest(uv, minimum, before, present)
        if isinstance(update, str):
            break
        checked.clear()
    if isinstance(update, tuple):
        update = "installed" if best and tuple(best["version"]) == update else "install_unverified"
    if best:
        return {**best, "version": ".".join(map(str, best["version"])), "status": "ready", "update": update}
    missing = sorted({item for row in eligible for item in row["missing"]})
    return {"status": "pending", "reason": "imports_unavailable" if missing else "no_compatible_python",
            "system": sys.platform, "machine": platform.machine(), "missing": missing, "update": update}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--minimum", type=version, default="3.10")
    parser.add_argument("--before", type=version, default="4.0", help="Exclusive upper limit")
    parser.add_argument("--require", action="append", default=[], help="Trusted import to exercise, repeat as needed")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--python", help="Probe only this exact interpreter path")
    group.add_argument("--install", action="store_true", help="Request a user-scoped stable runtime through uv")
    parser.add_argument("--print-path", action="store_true")
    args = parser.parse_args()
    if not (version("3.9") <= args.minimum < args.before <= version("4.0")):
        parser.error("Select a Python 3 range starting at 3.9 or newer")
    if args.python is not None and not Path(args.python).is_absolute():
        parser.error("--python requires an absolute path")
    if any(not all(part.isidentifier() for part in name.split(".")) for name in args.require):
        parser.error("--require expects an import name")
    modules = list(dict.fromkeys(["ssl", "sqlite3", "json", *args.require]))
    result = resolve(args.minimum, args.before, modules, python=args.python, install=args.install)
    if result["status"] != "ready":
        print(json.dumps(result), file=sys.stderr if args.print_path else sys.stdout)
        return 2
    print(result["executable"] if args.print_path else json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
