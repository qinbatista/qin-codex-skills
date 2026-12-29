#!/usr/bin/env python3
"""Opportunistic, identity-bound cleanup of registered disposable task runs.

Invoke a checkpoint at task boundaries. Inspect exact recent-task runs after
the startup countdown. Explicit project sweeps remain available for broader
cleanup requests.
"""

from __future__ import annotations

import argparse
import contextlib
import errno
import gzip
import hashlib
import json
import math
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import time
import uuid
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True

import task_artifact_paths as artifacts

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "code-skill" / "scripts"))
from hidden_process import git_command, hidden_process_options, replace_file
import credential_guard
import skill_host

REGISTRY = "temp-task-cache-registry"
PREVIOUS_REGISTRY = "remote-task-cache-registry"
LEGACY_REGISTRY = ".task-cache-registry"
SCHEMA = 1
CHECKPOINT_SECONDS = 180 if sys.platform == "win32" else 30
STALE_SECONDS = 24 * 3600
LEGACY_RETENTION_SECONDS = 72 * 3600
PROTECTED_STATES = {"retained", "recovery", "blocked"}
STATES = PROTECTED_STATES | {"working", "complete", "obsolete"}
BARRIERS = {".git", ".keep", ".retain", ".task-cache-retain", ".codex-task-resource-owner.json", ".codex-task-resource-ledger.json"}
MAX_ENTRIES = 1000000
MAX_PLAN_BYTES = 256 * 1024 * 1024
LOCK_PROTOCOL = "task-cache-native-lock-v1"
DELETION_PROGRESS_FIELDS = {"state", "block_reason", "deletion_plan", "deletion_error", "deletion_attempt_at", "continuation_process"}


def _native_file_lock(stream, acquire):
    if os.name == "nt":
        import msvcrt
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK if acquire else msvcrt.LK_UNLCK, 1)
    elif sys.platform == "darwin" or sys.platform.startswith("linux"):
        import fcntl
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB if acquire else fcntl.LOCK_UN)
    else:
        raise ValueError("native registry locking unavailable on this host")


def _key(value):
    return hashlib.sha256(os.fsencode(os.path.normcase(str(value)))).hexdigest()


def _safe_stat(path):
    observed = path.lstat()
    if stat.S_ISLNK(observed.st_mode) or getattr(observed, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
        raise ValueError("symlinks and reparse points are protected")
    if not stat.S_ISDIR(observed.st_mode) and not stat.S_ISREG(observed.st_mode):
        raise ValueError("special files are protected")
    if stat.S_ISREG(observed.st_mode) and observed.st_nlink != 1:
        raise ValueError("hard-linked files are protected")
    return observed


def _safe_member_stat(path, root):
    """Inspect an owned member without following links or opening IPC nodes."""
    if sys.platform == "win32":
        return _safe_stat(path)
    observed = path.lstat()
    if getattr(observed, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0):
        raise ValueError("reparse points are protected")
    if stat.S_ISLNK(observed.st_mode):
        # Unlinking a POSIX symlink inside an owned run never traverses or
        # modifies its target (e.g. Unity SDK links or Python venvs).
        pass
    elif stat.S_ISFIFO(observed.st_mode) or stat.S_ISSOCK(observed.st_mode):
        pass
    else:
        return _safe_stat(path)
    return observed


def _identity(observed):
    return [observed.st_dev, observed.st_ino]


def _same_directory(first, second):
    if first == second:
        return True
    try:
        artifacts._check_ancestors(first)
        artifacts._check_ancestors(second)
        return _identity(_safe_stat(first)) == _identity(_safe_stat(second))
    except FileNotFoundError:
        return False


def _darwin_getattrlist_volume_uuid(path):
    """Read macOS volume UUID in-process without diskutil IPC (sandbox-safe)."""
    import ctypes

    class AttrList(ctypes.Structure):
        _fields_ = [
            ("bitmapcount", ctypes.c_uint16),
            ("reserved", ctypes.c_uint16),
            ("commonattr", ctypes.c_uint32),
            ("volattr", ctypes.c_uint32),
            ("dirattr", ctypes.c_uint32),
            ("fileattr", ctypes.c_uint32),
            ("forkattr", ctypes.c_uint32),
        ]

    class VolUuidBuf(ctypes.Structure):
        _fields_ = [("length", ctypes.c_uint32), ("uuid", ctypes.c_ubyte * 16)]

    library = ctypes.CDLL(None)
    native = library.getattrlist
    native.argtypes = [ctypes.c_char_p, ctypes.POINTER(AttrList), ctypes.c_void_p, ctypes.c_size_t, ctypes.c_ulong]
    native.restype = ctypes.c_int
    # ATTR_BIT_MAP_COUNT=5, ATTR_VOL_INFO=0x80000000, ATTR_VOL_UUID=0x00040000, FSOPT_NOFOLLOW=0x01
    query = AttrList(bitmapcount=5, volattr=0x80040000)
    result = VolUuidBuf()
    if native(os.fsencode(str(path)), ctypes.byref(query), ctypes.byref(result), ctypes.sizeof(result), 1) == 0 and result.length == ctypes.sizeof(result):
        value = uuid.UUID(bytes=bytes(result.uuid))
        if value.int != 0:
            return str(value)
    return None


def _volume_identity(path):
    """macOS device numbers change after reboot; a volume UUID does not."""
    if sys.platform != "darwin":
        return None
    try:
        native_uuid = _darwin_getattrlist_volume_uuid(path)
        if native_uuid:
            return native_uuid
    except (OSError, AttributeError, ValueError):
        pass
    executable = shutil.which("diskutil")
    filesystem_tool = shutil.which("df")
    if executable is None or filesystem_tool is None:
        return None
    try:
        filesystem = _run_command([filesystem_tool, "-P", str(path)], timeout=5)
        rows = filesystem.stdout.splitlines()
        if filesystem.returncode or filesystem.stderr.strip() or len(rows) != 2:
            return None
        device = rows[1].split()[0]
        if re.fullmatch(r"/dev/disk[0-9]+(?:s[0-9]+)*", device) is None:
            return None
        result = _run_command([executable, "info", "-plist", device], timeout=5)
        if result.returncode or result.stderr.strip():
            return None
        volume = plistlib.loads(result.stdout.encode("utf-8"))
        if volume.get("DeviceNode") != device or Path(volume.get("MountPoint", "")).stat().st_dev != Path(path).stat().st_dev:
            return None
        value = volume.get("VolumeUUID")
        return str(uuid.UUID(value)) if isinstance(value, str) else None
    except (OSError, ValueError, plistlib.InvalidFileException, subprocess.TimeoutExpired):
        return None


def _record_identity_matches(path, record):
    identity = _identity(_safe_stat(path))
    if identity == record["identity"]:
        return True
    stored_volume = record.get("filesystem_uuid")
    return bool(stored_volume and identity[1] == record["identity"][1] and _volume_identity(path) == stored_volume)


def _cleanup_base(project, artifact_root=None):
    """Accept an existing legacy ledger for cleanup, never new allocation."""
    project = Path(project).resolve(strict=True)
    if artifact_root is None or Path(artifact_root) == project / "Cache":
        return artifacts.resolve_artifact_base(project, artifact_root=artifact_root)
    base = artifacts._absolute_path(artifact_root, "legacy artifact directory")
    artifacts._check_ancestors(base)
    if _same_directory(base, project / "Cache"):
        return artifacts.resolve_artifact_base(project)
    hosts = [home.resolve(strict=False) for home in skill_host.all_host_homes()]
    if (base == Path(base.anchor) or base == Path.home() or artifacts._codex_component(base)
            or any(artifacts._within(base, owner) for owner in (project, *hosts, Path.home() / ".agents"))
            or any((owner / ".git").exists() for owner in (base, *base.parents))):
        raise ValueError("legacy cleanup must remain outside projects and Codex storage")
    record = _read(base / LEGACY_REGISTRY / "projects" / (_key(project) + ".json"))
    if record.get("project_root") != str(project):
        raise ValueError("legacy artifact ledger does not own the exact project")
    return base


def _legacy_base(project):
    base = artifacts.legacy_artifact_base()
    if not (base / LEGACY_REGISTRY / "projects" / (_key(project) + ".json")).is_file():
        return None
    return _cleanup_base(project, base)


def _registry(base, project, create=False):
    base = artifacts.resolve_artifact_base(project, artifact_root=base) if create else _cleanup_base(project, base)
    name = REGISTRY if base == Path(project) / "Cache" else LEGACY_REGISTRY
    if name == REGISTRY and (base / PREVIOUS_REGISTRY).exists():
        if (base / REGISTRY).exists():
            raise ValueError("two Cache control registries exist; preserve both for owner reconciliation")
        # Continue the live owner's local ledger; never rename its lock domain.
        name = PREVIOUS_REGISTRY
    directory = base / name
    artifacts._check_ancestors(directory)
    if create:
        for name in ("projects", "runs"):
            (directory / name).mkdir(parents=True, exist_ok=True)
            artifacts._check_ancestors(directory / name)
    return directory


def _read(path):
    artifacts._check_ancestors(path.parent)
    _safe_stat(path)
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict) or value.get("schema_version") != SCHEMA:
        raise ValueError("unsupported resource registry record")
    return value


def _cache_spellings(registry):
    """Find registered names for this same link-free local Cache directory."""
    if registry.name == LEGACY_REGISTRY:
        return ()
    base = registry.parent
    roots = [base]
    for record_path in sorted((registry / "projects").glob("*.json")):
        try:
            record = _read(record_path)
            project = artifacts._absolute_path(record["project_root"], "registered project")
            cache = project / "Cache"
            if record_path.stem == _key(project) and cache not in roots and _same_directory(base, cache):
                roots.append(cache)
        except (OSError, ValueError, KeyError):
            continue
    return roots


def _run_spellings(path, cache_roots):
    if cache_roots:
        for parent in path.parents:
            if parent in cache_roots or (parent.name.lower() == "cache" and _same_directory(parent, cache_roots[0])):
                artifacts._check_ancestors(path)
                relative = path.relative_to(parent)
                return tuple(dict.fromkeys((path, *(root / relative for root in cache_roots))))
    return (path,)


def _run_registration(path, registry, cache_roots):
    matches = []
    for candidate in _run_spellings(path, cache_roots):
        record = registry / "runs" / (_key(candidate) + ".json")
        if record.exists() or record.is_symlink():
            matches.append(record)
    if len(matches) > 1:
        raise ValueError("multiple registry records identify the same run; exact owner review required")
    return matches[0] if matches else None


@contextlib.contextmanager
def _lock(path):
    """Finite native locks survive crashes; markers interoperate with old writers."""
    if path.parent.name not in {"projects", "runs"} or re.fullmatch(r"[0-9a-f]{64}\.json", path.name) is None:
        raise ValueError("registry lock requires an exact project or run record")
    directory = path.parent.parent
    pool = directory / "locks"
    artifacts._check_ancestors(pool)
    pool.mkdir(exist_ok=True)
    bucket = pool / (f"{int(_key(path)[:2], 16) % 64:02x}.lock")
    artifacts._check_ancestors(pool)
    lock = path.with_suffix(".lock")
    deadline = time.monotonic() + 3
    descriptor = os.open(bucket, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(descriptor, "r+b") as stream:
        opened = os.fstat(stream.fileno())
        named = bucket.lstat()
        if not stat.S_ISREG(named.st_mode) or getattr(named, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0) or _identity(opened) != _identity(named):
            raise ValueError("native registry lock identity changed")
        while True:
            try:
                _native_file_lock(stream, True)
                break
            except OSError as error:
                if error.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                    raise
                if time.monotonic() >= deadline:
                    raise ValueError("resource registry lock busy; native owner is still holding it") from error
                time.sleep(0.02)
        owned = False
        prepared = False
        try:
            opened = os.fstat(stream.fileno())
            if opened.st_nlink != 1:
                stream.seek(0)
                claim = json.loads(stream.read().decode("utf-8"))
                relative = claim.get("record", "")
                if opened.st_nlink != 2 or claim.get("protocol") != LOCK_PROTOCOL or claim.get("bucket") != bucket.name or re.fullmatch(r"(?:projects|runs)/[0-9a-f]{64}\.json", relative) is None:
                    raise ValueError("native lock claim proof is inconsistent; preserve its aliases")
                abandoned = (directory / relative).with_suffix(".lock")
                artifacts._check_ancestors(abandoned.parent)
                observed = abandoned.lstat()
                if _identity(observed) != _identity(opened) or not stat.S_ISREG(observed.st_mode):
                    raise ValueError("native lock marker identity changed")
                abandoned.unlink()
            prepared = True
            claim = {"protocol": LOCK_PROTOCOL, "bucket": bucket.name, "record": path.relative_to(directory).as_posix()}
            stream.seek(0)
            stream.truncate()
            stream.write(json.dumps(claim, sort_keys=True).encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
            while True:
                try:
                    # Link a complete claim atomically; a killed writer cannot
                    # leave an ownerless, empty O_EXCL marker behind.
                    os.link(bucket, lock)
                    owned = True
                    if _identity(lock.lstat()) != _identity(os.fstat(stream.fileno())) or _identity(bucket.lstat()) != _identity(os.fstat(stream.fileno())):
                        raise ValueError("native registry lock namespace changed")
                    break
                except FileExistsError:
                    observed = _safe_stat(lock)
                    contents = lock.read_text(encoding="utf-8").strip()
                    if contents.isdigit() and _process_identity(int(contents)) is None:
                        if _identity(_safe_stat(lock)) != _identity(observed) or lock.read_text(encoding="utf-8").strip() != contents:
                            raise ValueError("legacy lock changed during owner readback")
                        lock.unlink()
                        continue
                    if not contents.isdigit():
                        raise ValueError("legacy lock owner proof is unavailable; owner review required")
                    if time.monotonic() >= deadline:
                        raise ValueError("legacy registry lock still has a live or unverified owner")
                    time.sleep(0.02)
            yield
        finally:
            try:
                if prepared:
                    observed = lock.lstat() if lock.exists() or lock.is_symlink() else None
                    if observed is not None and _identity(observed) == _identity(os.fstat(stream.fileno())) and stat.S_ISREG(observed.st_mode):
                        lock.unlink()
                    elif owned:
                        raise ValueError("registry lock marker changed during operation")
                    if os.fstat(stream.fileno()).st_nlink != 1:
                        raise ValueError("native registry lock has an unknown alias")
                    stream.seek(0)
                    stream.truncate()
                    stream.write(b"{}\n")
                    stream.flush()
            finally:
                _native_file_lock(stream, False)


def _write(path, value):
    artifacts._check_ancestors(path.parent)
    temporary = path.with_name(path.name + ".pending")
    _discard_control_pending(temporary)
    created = None
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            created = _identity(os.fstat(stream.fileno()))
            json.dump(value, stream, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        replace_file(temporary, path)
    finally:
        if created is not None and (temporary.exists() or temporary.is_symlink()):
            if _identity(_safe_stat(temporary)) != created:
                raise ValueError("temporary control record identity changed")
            temporary.unlink()


def _discard_control_pending(path):
    if path.exists() or path.is_symlink():
        before = _safe_stat(path)
        activity = probe_activity(path)
        if not activity["safe"]:
            raise ValueError("uncommitted control record has a current reader: " + activity["reason"])
        after = _safe_stat(path)
        fields = ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")
        if any(getattr(before, field) != getattr(after, field) for field in fields):
            raise ValueError("uncommitted control record changed")
        path.unlink()


def register_project(project_root, artifact_root=None, cache_roots=None):
    project = artifacts._absolute_path(project_root, "project_root")
    artifacts._check_ancestors(project)
    project = project.resolve(strict=True)
    artifacts._check_new_artifact_owner(project)
    base = artifacts.resolve_artifact_base(project, artifact_root=artifact_root)
    directory = _registry(base, project, create=True)
    record_path = directory / "projects" / (_key(project) + ".json")
    selected = []
    for candidate in cache_roots if cache_roots is not None else [project / "Cache"]:
        cache = artifacts._absolute_path(candidate, "cache_root")
        artifacts._check_ancestors(cache)
        if project not in cache.parents or cache.name.lower() != "cache":
            raise ValueError("Cache roots must be exact project-owned Cache directories")
        selected.append(str(cache))
    with _lock(record_path):
        previous = _read(record_path)["cache_roots"] if record_path.exists() else []
        _write(record_path, {"schema_version": SCHEMA, "project_root": str(project), "cache_roots": sorted(set(previous + selected))})
    return base


def _bound_path(path, project, base):
    artifacts._check_ancestors(path)
    if not path.is_dir():
        raise ValueError("run must be an existing exact directory")
    base = _cleanup_base(project, base)
    registry = _registry(base, project)
    project_record = _read(registry / "projects" / (_key(project) + ".json"))
    roots = [artifacts._absolute_path(root, "registered Cache") for root in project_record["cache_roots"]]
    if project_record["project_root"] != str(project) or any(project not in root.parents or root.name.lower() != "cache" for root in roots):
        raise ValueError("registered Cache ownership is inconsistent")
    external = base if base == project / "Cache" else base / ("p-" + _key(project)[:16])
    if path.parent == external and artifacts.RUN_NAME_RE.fullmatch(path.name):
        location, boundary = ("project" if base == project / "Cache" else "legacy-external"), external
    elif base != project / "Cache" and path.parent == external and re.fullmatch(r"t-[0-9a-f]{24}", path.name):
        location, boundary = "legacy-external", external
    else:
        matches = [root for root in roots if root in path.parents]
        if not matches:
            raise ValueError("run is outside its registered project Cache or exact external owner")
        location, boundary = "legacy", max(matches, key=lambda value: len(value.parts))
    if _safe_stat(path).st_dev != _safe_stat(boundary).st_dev:
        raise ValueError("mounted resources require their native owner")
    cache_roots = _cache_spellings(registry)
    for ancestor in path.parents:
        if ancestor == boundary:
            break
        if any((ancestor / marker).exists() or (ancestor / marker).is_symlink() for marker in BARRIERS):
            raise ValueError("ancestor Git, retention or native resource ledger is protected")
        parent_record = _run_registration(ancestor, registry, cache_roots)
        if parent_record is not None:
            parent = _read(parent_record)
            if (not _same_directory(Path(parent["path"]), ancestor)
                    or not _same_directory(Path(parent["project_root"]), project) or parent.get("state") in PROTECTED_STATES):
                raise ValueError("ancestor registered resource requires its owner's release")
    if project in path.parents and any((ancestor / ".git").exists() for ancestor in (project, *project.parents)):
        git = shutil.which("git")
        if not git:
            raise ValueError("Git tracking probe unavailable")
        tracked = _run_command(git_command("-C", str(project), "ls-files", "-z", "--", str(path)))
        if tracked.returncode or tracked.stderr.strip() or tracked.stdout:
            raise ValueError("tracked or unverified Git files are protected")
    return location


def register_run(project_root, task_id, run_root, *, artifact_root=None, legacy_reason=None, state="working", refresh_index=True):
    if not isinstance(task_id, str) or not task_id.strip() or any(ord(char) < 32 for char in task_id):
        raise ValueError("task_id must be a nonempty identifier")
    if state not in STATES:
        raise ValueError("invalid lifecycle state")
    project = artifacts._absolute_path(project_root, "project_root").resolve(strict=True)
    base = register_project(project, artifact_root)
    path = artifacts._absolute_path(run_root, "run_root")
    if path.name in {REGISTRY, PREVIOUS_REGISTRY, LEGACY_REGISTRY}:
        raise ValueError("Cache control registries are not disposable task payload")
    location = _bound_path(path, project, base)
    if location == "project" and artifacts.RUN_NAME_RE.fullmatch(path.name)["task_key"] != hashlib.sha256(task_id.encode("utf-8")).hexdigest()[:24]:
        raise ValueError("task identifier does not match allocated run")
    # An existing run is never adopted from its name or age. Automatic allocation
    # registers an empty newly created run, before any payload is written.
    populated = any(path.iterdir())
    if (location == "legacy" or populated) and not (isinstance(legacy_reason, str) and legacy_reason.strip()):
        raise ValueError("existing runs require an exact audited disposable reason")
    now = time.time()
    retention = _retention_fields(state, legacy_reason, now)
    snapshot = _snapshot(path)
    registry = _registry(base, project)
    record_path = registry / "runs" / (_key(path) + ".json")
    record = {"schema_version": SCHEMA, "path": str(path), "project_root": str(project), "task_id": task_id, "run_id": artifacts.task_artifact_run_id(path) if location == "project" else uuid.uuid4().hex, "location": location, "identity": snapshot["identity"], "state": state, "heartbeat": now, "registered_at": now, "creator_pid": os.getpid(), "creator_identity": _process_identity(os.getpid()), "disposable_reason": legacy_reason or "fresh task-owned disposable support allocation"}
    record["filesystem_uuid"] = _volume_identity(path)
    record.update(retention)
    record["cleanup_plan"] = {"purpose": task_id, "delete": ["."], "outputs": [], "retain": [], "trigger": "verified-result-reported"}
    with _lock(record_path):
        if _run_registration(path, registry, _cache_spellings(registry)) is not None:
            raise ValueError("run already registered; use touch/checkpoint without replacing ownership")
        _write(record_path, record)
    cache_index = _refresh_cache_index(project) if refresh_index else {"status": "skipped", "reason": "multi-project cleanup"}
    return {**record, "cache_index": cache_index}


def plan_run(project_root, task_id, run_root, plan, *, artifact_root=None):
    """Bind one unit's deletion, output destinations and necessary retained files."""
    if not isinstance(plan, dict) or not isinstance(plan.get("purpose"), str) or not plan["purpose"].strip():
        raise ValueError("cleanup plan requires a concrete purpose")
    if plan.get("delete") != ["."] or plan.get("trigger") != "verified-result-reported":
        raise ValueError("each run must delete its entire scratch after its verified result is reported")
    outputs, retained = plan.get("outputs"), plan.get("retain")
    if not isinstance(outputs, list) or not isinstance(retained, list):
        raise ValueError("cleanup plan requires outputs and retain lists, empty when unnecessary")
    project = Path(project_root).resolve(strict=True)
    base = _cleanup_base(project, artifact_root)
    path = artifacts._absolute_path(run_root, "run_root")
    for output in outputs:
        if not isinstance(output, dict) or not isinstance(output.get("path"), str):
            raise ValueError("planned outputs require an absolute file path")
        destination = artifacts._absolute_path(output["path"], "final output")
        artifacts._check_ancestors(destination.parent)
        if artifacts._within(destination, base) or artifacts._in_codex_storage(destination):
            raise ValueError("final outputs must have an owner outside task Cache and Codex storage")
        if output.get("sha256") is not None and re.fullmatch(r"[0-9a-f]{64}", str(output["sha256"])) is None:
            raise ValueError("final output hash must be SHA-256 or null until handoff")
    for item in retained:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            raise ValueError("planned retention requires an exact relative input path")
        relative = Path(item["path"])
        if relative.is_absolute() or not relative.parts or any(part in {".", ".."} for part in relative.parts):
            raise ValueError("retention must name exact relative inputs, never the whole run")
        if item.get("kind") not in {"active-input", "recovery-input", "user-hold"}:
            raise ValueError("retention kind must be active-input, recovery-input or explicit user-hold")
        if any(not isinstance(item.get(key), str) or not item[key].strip() for key in ("consumer", "reason", "until")):
            raise ValueError("retained files require an actual consumer, necessity and end condition")
    record_path = _registry(base, project) / "runs" / (_key(path) + ".json")
    with _lock(record_path):
        record = _read(record_path)
        if record["task_id"] != task_id or record["project_root"] != str(project) or record["path"] != str(path):
            raise ValueError("cleanup plan does not own this exact task/project/run")
        _bound_path(path, project, base)
        if not _record_identity_matches(path, record) or record["state"] in PROTECTED_STATES:
            raise ValueError("release retained/blocked ownership before replacing its cleanup plan")
        record["cleanup_plan"] = plan
        _write(record_path, record)
    return record


def _retention_fields(state, reason, now, plan=None):
    if state not in {"retained", "recovery"}:
        return {}
    if not isinstance(reason, str) or not reason.strip() or reason.strip() == "fresh task-owned disposable support allocation":
        raise ValueError("retention/recovery requires a concrete current consumer, review or minimum recovery reason")
    if not plan or not plan.get("retain"):
        raise ValueError("retention requires a cleanup plan naming exact necessary files, consumer and end condition; review/reuse alone is insufficient")
    return {"retention_reason": reason.strip(), "retention_review_at": now + STALE_SECONDS}


def _verify_final_outputs(plan):
    for output in plan.get("outputs", []):
        destination = artifacts._absolute_path(output["path"], "final output")
        artifacts._check_ancestors(destination.parent)
        _safe_stat(destination)
        if not output.get("sha256") or artifacts._file_sha256(destination) != output["sha256"]:
            raise ValueError("final output is missing or differs from its verified handoff hash")


def touch_run(project_root, task_id, run_root, *, artifact_root=None, state="working", reason=None):
    if state not in STATES:
        raise ValueError("invalid lifecycle state")
    project = Path(project_root).resolve(strict=True)
    base = _cleanup_base(project, artifact_root)
    if base != project / "Cache" and state == "working":
        raise ValueError("legacy external runs are cleanup inputs, not new working output")
    path = artifacts._absolute_path(run_root, "run_root")
    record_path = _registry(base, project) / "runs" / (_key(path) + ".json")
    with _lock(record_path):
        record = _read(record_path)
        if record["task_id"] != task_id or record["project_root"] != str(project) or record["path"] != str(path):
            raise ValueError("lifecycle update does not own this exact task/project/run")
        _bound_path(path, project, base)
        if not _record_identity_matches(path, record):
            raise ValueError("run identity changed")
        if record["state"] == "blocked":
            raise ValueError("blocked deletion requires owner review; touch cannot bypass it")
        if record["state"] in {"retained", "recovery"} and state not in {"retained", "recovery"}:
            raise ValueError("retention/recovery must be released by its actual owner; finish cannot erase protection")
        now = time.time()
        record.update(_retention_fields(state, reason, now, record.get("cleanup_plan")))
        if state in {"retained", "recovery"}:
            retained = [path / item["path"] for item in record["cleanup_plan"]["retain"]]
            for required in retained:
                artifacts._check_ancestors(required.parent)
                _safe_stat(required)
            snapshot = _snapshot(path)
            extras = [name for name in snapshot["entries"] if name != "." and not any(path / name == required or required in (path / name).parents or path / name in required.parents for required in retained)]
            if extras:
                raise ValueError("remove unneeded scratch before retention: " + ", ".join(extras[:10]))
        if state in {"complete", "obsolete"}:
            plan = record.get("cleanup_plan", {})
            if plan.get("retain"):
                raise ValueError("handoff necessary retained files and clear the plan before delivery")
            # Normal delivery/finish verifies planned external outputs exist; obsolete
            # or post-retention-release retirements allow historical outputs to have moved.
            if state == "complete" and not record.get("retention_release"):
                _verify_final_outputs(plan)
        record.update(state=state, heartbeat=now)
        _write(record_path, record)
    return {**record, "cache_index": _refresh_cache_index(project)}


def release_retention(project_root, task_id, run_root, *, run_id, expected_identity, reason,
                      artifact_root=None, budget_seconds=30):
    """Release only an actual owner's explicitly retired retention/recovery run."""
    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("retention release requires the owner's nonempty reason")
    if not 0 < budget_seconds <= 300:
        raise ValueError("release budget must be between 0 and 300 seconds")
    deadline = time.monotonic() + budget_seconds
    project = Path(project_root).resolve(strict=True)
    base = _cleanup_base(project, artifact_root)
    path = artifacts._absolute_path(run_root, "run_root")
    record_path = _registry(base, project) / "runs" / (_key(path) + ".json")
    with _lock(record_path):
        record = _read(record_path)
        if (record["task_id"] != task_id or record["project_root"] != str(project)
                or record["path"] != str(path) or record["run_id"] != run_id):
            raise ValueError("retention release does not own this exact project/task/run")
        if record["state"] not in {"retained", "recovery"}:
            raise ValueError("only retained/recovery runs permit explicit owner release")
        if list(expected_identity) != record["identity"]:
            raise ValueError("retention release identity does not match registered run")
        _bound_path(path, project, base)
        # Releasing a parent hold does not delete files; allow registered children so parent holds can release before children close.
        snapshot = _snapshot(path, deadline)
        if not _record_identity_matches(path, record):
            raise ValueError("retained run identity changed")
        activity = probe_activity(path, deadline=deadline)
        if not activity["safe"]:
            raise ValueError("retention release consumer check: " + activity["reason"])
        if _snapshot(path, deadline) != snapshot:
            raise ValueError("retained run changed during consumer readback")
        plan = record.get("cleanup_plan")
        released_retain = list(plan.get("retain", [])) if isinstance(plan, dict) else []
        if isinstance(plan, dict) and "retain" in plan:
            plan["retain"] = []
        record["retention_release"] = {"previous_state": record["state"], "reason": reason.strip(),
                                       "released_at": time.time(), "consumer_probe": activity,
                                       "released_retain": released_retain}
        record.update(state="complete", heartbeat=time.time())
        _write(record_path, record)
    return {**record, "cache_index": _refresh_cache_index(project)}


def _file_change_time(path, observed):
    if sys.platform != "win32":
        return observed.st_ctime_ns
    import ctypes
    from ctypes import wintypes

    class FileBasicInfo(ctypes.Structure):
        _fields_ = [("creation", ctypes.c_int64), ("access", ctypes.c_int64), ("write", ctypes.c_int64), ("change", ctypes.c_int64), ("attributes", wintypes.DWORD)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.GetFileInformationByHandleEx.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.GetFileInformationByHandleEx.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    handle = kernel.CreateFileW(str(path), 0x80, 7, None, 3, 0x00200000, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        info = FileBasicInfo()
        if not kernel.GetFileInformationByHandleEx(handle, 0, ctypes.byref(info), ctypes.sizeof(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        current = _safe_stat(path)
        if (current.st_dev, current.st_ino, current.st_size, current.st_mtime_ns) != (observed.st_dev, observed.st_ino, observed.st_size, observed.st_mtime_ns):
            raise ValueError("file changed during native change-time inspection")
        return info.change
    finally:
        kernel.CloseHandle(handle)


def _snapshot(path, deadline=None, *, include_ctime=False, registry=None):
    artifacts._check_ancestors(path)
    root = _safe_stat(path)
    spellings = _run_spellings(path, _cache_spellings(registry)) if registry is not None else (path,)
    registered_stems = set()
    if registry is not None:
        runs_dir = registry / "runs"
        if runs_dir.is_dir():
            for entry in runs_dir.iterdir():
                if entry.name.endswith(".json"):
                    registered_stems.add(entry.stem)
    for alternate in spellings[1:]:
        if _key(alternate) in registered_stems:
            raise ValueError("multiple registry records identify the same run; exact owner review required")
    check_descendants = bool(registered_stems - {_key(spelling) for spelling in spellings})
    entries = {}
    latest = 0
    byte_count = 0
    file_ctimes = {}
    root_text = str(path)
    pending = [(path, ".")]
    while pending:
        if deadline is not None and time.monotonic() >= deadline:
            raise ValueError("checkpoint inspection budget exhausted; preserve this run")
        current, relative = pending.pop()
        observed = _safe_member_stat(current, path) if relative != "." else root
        if observed.st_dev != root.st_dev:
            raise ValueError("mounted filesystems are protected")
        if relative != "." and current.name in BARRIERS:
            raise ValueError("Git, retention or native resource-ledger barrier")
        latest = max(latest, observed.st_mtime_ns, observed.st_ctime_ns)
        # ctime tracks provider metadata too; retain it for inactivity age above,
        # but bind deletion to object, permissions, size and content-write time.
        # NTFS can return either zero or the index allocation for an unchanged
        # directory. Bind the member list, identity, mode and mtime instead.
        size = 0 if os.name == "nt" and stat.S_ISDIR(observed.st_mode) else observed.st_size
        entries[relative] = (observed.st_dev, observed.st_ino, observed.st_mode, size, observed.st_mtime_ns)
        if len(entries) > MAX_ENTRIES:
            raise ValueError("run exceeds bounded inspection limit")
        if stat.S_ISDIR(observed.st_mode):
            if check_descendants and relative != ".":
                for spelling in spellings:
                    if _key(spelling / relative) in registered_stems:
                        raise ValueError("registered descendant has a separate lifecycle; close its exact owner before the parent")
            with os.scandir(current) as children:
                for child in children:
                    child_rel = child.name if relative == "." else relative + os.sep + child.name
                    pending.append((Path(child.path), child_rel))
        else:
            byte_count += observed.st_size
            if include_ctime:
                file_ctimes[relative] = _file_change_time(current, observed)
    result = {"identity": _identity(root), "entries": entries, "latest": latest / 1000000000, "bytes": byte_count}
    if include_ctime:
        result["file_ctimes"] = file_ctimes
    return result


def _run_command(arguments, timeout=10):
    launch_cwd = Path.cwd().anchor if os.name == "nt" else None
    process = subprocess.Popen(arguments, cwd=launch_cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, **hidden_process_options())
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as error:
        process.kill()
        try:
            process.communicate(timeout=0.2)
        except subprocess.TimeoutExpired:
            # An uninterruptible native I/O wait must not hang this checkpoint.
            # Closing our pipes does not claim that the native child exited.
            process.stdout.close()
            process.stderr.close()
        error.native_pid = process.pid
        error.native_exit_confirmed = process.poll() is not None
        raise
    return subprocess.CompletedProcess(arguments, process.returncode, stdout, stderr)


def _remaining(deadline):
    remaining = 10 if deadline is None else min(10, deadline - time.monotonic())
    if remaining <= 0:
        raise TimeoutError("checkpoint activity budget exhausted")
    return remaining


def _process_identity(pid, deadline=None):
    if sys.platform == "darwin" or sys.platform.startswith("linux"):
        ps = shutil.which("ps")
        if ps:
            result = _run_command([ps, "-p", str(pid), "-o", "pid=,lstart="], timeout=_remaining(deadline))
            if result.returncode == 1 and not result.stdout.strip() and not result.stderr.strip():
                return None
            if result.returncode == 0 and result.stdout.strip() and not result.stderr.strip():
                return result.stdout.strip()
        return "unverified"
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetProcessTimes.argtypes = [wintypes.HANDLE, *([ctypes.POINTER(wintypes.FILETIME)] * 4)]
        kernel.GetProcessTimes.restype = wintypes.BOOL
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return None if ctypes.get_last_error() == 87 else "unverified"
        try:
            created, exited, kernel_time, user_time = (wintypes.FILETIME() for _ in range(4))
            if not kernel.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(kernel_time), ctypes.byref(user_time)):
                return "unverified"
            if exited.dwHighDateTime or exited.dwLowDateTime:
                return None
            return f"{pid} {created.dwHighDateTime:08x}{created.dwLowDateTime:08x}"
        finally:
            kernel.CloseHandle(handle)
    return "unverified"


def _macos_mounts():
    """Read Darwin's current mount table without waiting on network filesystems."""
    if sys.platform != "darwin":
        return None
    import ctypes

    class StatFS64(ctypes.Structure):
        _fields_ = [("bsize", ctypes.c_uint32), ("iosize", ctypes.c_int32),
                    ("counts", ctypes.c_uint64 * 5), ("fsid", ctypes.c_int32 * 2),
                    ("owner", ctypes.c_uint32), ("type", ctypes.c_uint32),
                    ("flags", ctypes.c_uint32), ("subtype", ctypes.c_uint32),
                    ("fstype", ctypes.c_char * 16), ("mountpoint", ctypes.c_char * 1024),
                    ("source", ctypes.c_char * 1024), ("flags_ext", ctypes.c_uint32),
                    ("reserved", ctypes.c_uint32 * 7)]

    library = ctypes.CDLL(None)
    native = getattr(library, "getmntinfo$INODE64", library.getmntinfo)
    native.argtypes = [ctypes.POINTER(ctypes.POINTER(StatFS64)), ctypes.c_int]
    native.restype = ctypes.c_int
    pointer = ctypes.POINTER(StatFS64)()
    count = native(ctypes.byref(pointer), 2)  # MNT_NOWAIT from Darwin sys/mount.h
    if not pointer or not 0 < count <= 4096:
        return None
    mounts = {}
    for item in pointer[:count]:
        location, filesystem = os.fsdecode(item.mountpoint), os.fsdecode(item.fstype)
        if not location.startswith("/") or location != os.path.normpath(location) or location in mounts or not filesystem:
            return None
        mounts[location] = (filesystem, {"local"} if item.flags & 0x1000 else set())
    return mounts


def _outside_mount_warnings(path, stderr, *, deadline=None):
    """Classify only macOS stat warnings for verified, disjoint mounts."""
    if sys.platform != "darwin":
        return None
    try:
        mounts = _macos_mounts()
    except (OSError, AttributeError, ValueError):
        return None
    if not mounts:
        return None
    target = Path(path).resolve(strict=True)
    ancestors = [location for location in mounts if target.is_relative_to(location)]
    if not ancestors or "local" not in mounts[max(ancestors, key=len)][1]:
        return None
    lines = stderr.strip().splitlines()
    warnings = []
    index = 0
    while index < len(lines):
        match = re.fullmatch(r"lsof: WARNING: can't stat\(\) ([^ ]+) file system (/.*)", lines[index])
        if not match or index + 1 >= len(lines) or lines[index + 1].strip() != "Output information may be incomplete.":
            return None
        filesystem, location = match.groups()
        if filesystem != "smbfs" or location not in mounts or mounts[location][0] != filesystem or "local" in mounts[location][1]:
            return None
        warned = Path(location)
        if target.is_relative_to(warned) or warned.is_relative_to(target):
            return None
        block = lines[index:index + 2]
        index += 2
        if index < len(lines) and re.fullmatch(r'\s+assuming "dev=[0-9a-fA-Fx]+" from mount table', lines[index]):
            block.append(lines[index])
            index += 1
        warnings.append("\n".join(block))
    return warnings or None


def _lsof_preflight(ps, *, deadline=None):
    """Do not multiply Darwin observers already stuck in a kernel I/O wait."""
    if sys.platform != "darwin":
        return None
    pending = {"safe": False, "pending": True}
    # Share one retry budget across kernel waits and observers caught during exit.
    retry_until = min(deadline - 0.5, time.monotonic() + 2.5) if deadline is not None else 0.0
    while True:
        observed = _run_command([ps, "-axo", "pid=,state=,comm="], timeout=_remaining(deadline))
        if observed.returncode or observed.stderr.strip() or not observed.stdout.strip():
            return {**pending, "reason": "lsof preflight process inventory unavailable"}
        blocked = []
        exiting = []
        for line in observed.stdout.splitlines():
            fields = line.strip().split(None, 2)
            if len(fields) != 3 or not fields[0].isdigit():
                return {**pending, "reason": "lsof preflight process inventory malformed"}
            observer = Path(fields[2]).name in {"lsof", "(lsof)"}
            if not observer:
                continue
            if fields[1] in {"?", "?E"}:
                exiting.append(fields[0])
                continue
            if not re.fullmatch(r"[A-Z][A-Za-z+<>-]*", fields[1]):
                return {**pending, "reason": "lsof preflight observer state unverified", "native_pids": [fields[0]]}
            if fields[1].startswith("U"):
                blocked.append(fields[0])
        if not blocked and not exiting:
            return None
        if deadline is None or time.monotonic() >= retry_until:
            if exiting:
                return {**pending, "reason": "lsof preflight observer state unverified", "native_pids": exiting[:16]}
            return {**pending, "reason": "lsof remains in an uninterruptible kernel wait; new observer launch suppressed",
                    "native_pids": blocked[:16], "native_pid_count": len(blocked)}
        time.sleep(min(0.4, max(0.05, retry_until - time.monotonic())))


def _windows_native_consumers(path, deadline, members=None):
    """Check process arguments once, then test each member for conflicting opens."""
    import ctypes
    from ctypes import wintypes

    class IoStatus(ctypes.Structure):
        _fields_ = [("status", ctypes.c_void_p), ("information", ctypes.c_size_t)]

    class UnicodeString(ctypes.Structure):
        _fields_ = [("length", wintypes.USHORT), ("maximum", wintypes.USHORT), ("buffer", ctypes.c_void_p)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    native = ctypes.WinDLL("ntdll")
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                   wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    native.NtQueryInformationFile.argtypes = [wintypes.HANDLE, ctypes.POINTER(IoStatus), ctypes.c_void_p,
                                               wintypes.ULONG, wintypes.ULONG]
    native.NtQueryInformationFile.restype = ctypes.c_long
    native.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, wintypes.ULONG, ctypes.c_void_p,
                                                  wintypes.ULONG, ctypes.POINTER(wintypes.ULONG)]
    native.NtQueryInformationProcess.restype = ctypes.c_long
    psapi.EnumProcesses.argtypes = [ctypes.POINTER(wintypes.DWORD), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    psapi.EnumProcesses.restype = wintypes.BOOL

    target = os.path.normcase(str(path))
    # A readable command line can retain a run even before it opens a handle.
    # Native file PIDs above remain the authoritative check for protected processes.
    count = 4096
    while count <= 65536:
        _remaining(deadline)
        pids = (wintypes.DWORD * count)()
        used = wintypes.DWORD()
        if not psapi.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(used)):
            raise ctypes.WinError(ctypes.get_last_error())
        if used.value < ctypes.sizeof(pids):
            break
        count *= 2
    else:
        raise ValueError("Windows process inventory exceeds bounded buffer")
    ancestors = {os.getpid()}
    class ProcessBasicInfo(ctypes.Structure):
        _fields_ = [("reserved1", ctypes.c_void_p), ("peb", ctypes.c_void_p), ("reserved2", ctypes.c_void_p * 2),
                    ("unique_pid", ctypes.c_size_t), ("parent_pid", ctypes.c_size_t)]
    walker = os.getpid()
    depth = 0
    while depth < 64:
        depth += 1
        handle = kernel.OpenProcess(0x1000, False, walker)
        if not handle:
            break
        try:
            basic = ProcessBasicInfo()
            required = wintypes.ULONG()
            if native.NtQueryInformationProcess(handle, 0, ctypes.byref(basic), ctypes.sizeof(basic), ctypes.byref(required)):
                break
            parent = int(basic.parent_pid)
            if not parent or parent in ancestors:
                break
            ancestors.add(parent)
            walker = parent
        finally:
            kernel.CloseHandle(handle)
    for pid in pids[:used.value // ctypes.sizeof(wintypes.DWORD)]:
        _remaining(deadline)
        if not pid or pid in ancestors:
            continue
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            continue  # Protected process arguments are inaccessible; its open handles were queried above.
        try:
            buffer = ctypes.create_string_buffer(65536)
            required = wintypes.ULONG()
            status = native.NtQueryInformationProcess(handle, 60, buffer, len(buffer), ctypes.byref(required))
            if status:
                continue
            argument = UnicodeString.from_buffer(buffer)
            start = argument.buffer or 0
            if (argument.length % 2 or argument.length > argument.maximum
                    or start < ctypes.addressof(buffer) or start + argument.length > ctypes.addressof(buffer) + len(buffer)):
                raise ValueError("Windows process command line has invalid bounds")
            command = ctypes.wstring_at(start, argument.length // 2)
            normalized = os.path.normcase(command)
            # A SUBST drive can spell the same registered owner differently.
            alias = artifacts.RUN_NAME_RE.fullmatch(path.name) and re.search(
                r"(?:^|[\\\s\"'=])" + re.escape(path.name.lower()) + r"(?=$|[\\\s\"',;)])", normalized)
            if alias or _command_references_path(normalized, target):
                return {"safe": False, "reason": "active process references exact run", "pid": pid}
        finally:
            kernel.CloseHandle(handle)
    if members is None:
        members = _snapshot(path, deadline)["entries"]
    for relative in members:
        _remaining(deadline)
        member = path if relative == "." else path / relative
        # Read + DELETE access without sharing tests conflicting readers,
        # writers, mapped data and directory handles. Never truncate or unlink.
        # A system-wide PID query per idle file costs minutes on a busy host.
        handle = kernel.CreateFileW(str(member), 0x80010000, 0, None, 3, 0x02200000, None)
        if handle != ctypes.c_void_p(-1).value:
            if not kernel.CloseHandle(handle):
                raise ctypes.WinError(ctypes.get_last_error())
            continue
        error = ctypes.get_last_error()
        if error != 32:  # ERROR_SHARING_VIOLATION
            raise ctypes.WinError(error)
        handle = kernel.CreateFileW(str(member), 0x80, 7, None, 3, 0x02200000, None)
        if handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            size = 256
            while size <= 65536:
                _remaining(deadline)
                buffer = ctypes.create_string_buffer(size)
                status_block = IoStatus()
                status = native.NtQueryInformationFile(handle, ctypes.byref(status_block), buffer, size, 47)
                if status == 0:
                    count = wintypes.ULONG.from_buffer(buffer).value
                    offset = ctypes.sizeof(ctypes.c_void_p)
                    if count > (status_block.information - offset) // offset or status_block.information > size:
                        raise ValueError("Windows open-file inventory has invalid bounds")
                    for index in range(count):
                        pid = ctypes.c_size_t.from_buffer(buffer, offset + index * offset).value
                        if pid and pid != os.getpid():
                            return {"safe": False, "reason": "active open files or working directory", "pid": pid}
                    # A conflict with no attributable PID is still a conflict.
                    return {"safe": False, "reason": "active open files or working directory"}
                if status & 0xffffffff not in {0x80000005, 0xc0000023, 0xc0000004}:
                    raise OSError(f"Windows open-file inventory failed: 0x{status & 0xffffffff:08x}")
                size *= 2
            else:
                raise ValueError("Windows open-file inventory exceeds bounded buffer")
        finally:
            kernel.CloseHandle(handle)

    return {"safe": True, "reason": "native open-file and process probes clear"}


def _command_references_path(command, target):
    """Match an exact path argument boundary instead of a prefix substring."""
    if not target:
        return False
    start = 0
    while True:
        at = command.find(target, start)
        if at < 0:
            return False
        before_ok = at == 0 or command[at - 1] in ' \t"\'=:('
        end = at + len(target)
        after_ok = end == len(command) or command[end] in '/\\"\' \t,;):'
        if before_ok and after_ok:
            return True
        start = at + 1


def probe_activity(path, *, deadline=None, members=None):
    """Fresh native consumers; unsupported/inaccessible probes fail closed."""
    if sys.platform == "darwin" or sys.platform.startswith("linux"):
        lsof = shutil.which("lsof")
        ps = shutil.which("ps")
        if not lsof or not ps:
            return {"safe": False, "pending": True, "reason": "lsof/ps unavailable; consumer probe pending"}
        blocked = _lsof_preflight(ps, deadline=deadline)
        if blocked:
            return blocked
        target = str(Path(path).resolve(strict=True))
        # Check fast process command lines (~10ms) before spawning a full-system lsof
        # dump (~1-3s), short-circuiting immediately when another live process owns the run.
        processes = _run_command([ps, "-axo", "pid=,ppid=,command="], timeout=_remaining(deadline))
        if processes.returncode or processes.stderr.strip():
            return {"safe": False, "pending": True, "reason": "process probe incomplete"}
        rows = {}
        for line in processes.stdout.splitlines():
            match = re.fullmatch(r"\s*(\d+)\s+(\d+)\s+(.+)", line)
            if match is not None:
                rows[match[1]] = (match[2], match[3])
        ancestors = {str(os.getpid())}
        walker = str(os.getpid())
        while walker in rows:
            parent = rows[walker][0]
            if not parent or parent == "0" or parent in ancestors:
                break
            ancestors.add(parent)
            walker = parent
        needles = tuple(dict.fromkeys((str(path), target)))
        for pid, row in rows.items():
            if pid not in ancestors and any(_command_references_path(row[1], needle) for needle in needles):
                return {"safe": False, "reason": "active process references exact run", "pid": pid}
        # Inventory open handles once instead of making lsof traverse every file
        # in a large build tree. NUL-delimited names preserve spaces/newlines.
        # Allow a brief settle window when a budget deadline is provided so transient
        # OS indexers (e.g. macOS Spotlight/mdworker scanning a newly written MP4)
        # do not strand completed Cache/temp-* runs as undeleted pending folders.
        settle_until = min(deadline - 0.5, time.monotonic() + 1.5) if deadline is not None else 0.0
        while True:
            opened = _run_command([lsof, "-nP", "-Fpn0"], timeout=_remaining(deadline))
            warnings = _outside_mount_warnings(path, opened.stderr, deadline=deadline) if opened.stderr.strip() and opened.returncode in {0, 1} else []
            if opened.returncode not in {0, 1} or warnings is None:
                return {"safe": False, "pending": True, "reason": "open-file probe incomplete: " + opened.stderr.strip()[:300]}
            context = {"scope_warnings": warnings} if warnings else {}
            holder_pid = None
            current_pid = None
            for field in opened.stdout.split("\0"):
                field = field.lstrip("\n")
                if field.startswith("p"):
                    current_pid = field[1:]
                elif field.startswith("n") and (field[1:] == target or field[1:].startswith(target + os.sep)):
                    holder_pid = current_pid or "unknown"
                    break
            if holder_pid is None:
                if opened.stdout.strip() and "\0" not in opened.stdout:
                    return {**context, "safe": False, "pending": True, "reason": "open-file probe returned unverified field format"}
                return {**context, "safe": True, "reason": "native open-file and process probes clear"}
            if deadline is None or time.monotonic() >= settle_until:
                result = {**context, "safe": False, "reason": "active open files or working directory"}
                if holder_pid != "unknown":
                    result["pid"] = holder_pid
                return result
            time.sleep(min(0.25, max(0.05, settle_until - time.monotonic())))
    elif sys.platform == "win32":
        try:
            return _windows_native_consumers(Path(path), deadline, members)
        except (OSError, ValueError, TimeoutError) as error:
            return {"safe": False, "pending": True, "reason": "Windows native consumer probe incomplete: " + str(error)[:300]}
    else:
        return {"safe": False, "pending": True, "reason": "unsupported host activity probe"}


def _plan_path(record_path):
    return record_path.parent.parent / "deletions" / (record_path.stem + ".json.gz")


def _write_deletion_plan(record_path, record, snapshot):
    target = _plan_path(record_path)
    artifacts._check_ancestors(target.parent)
    target.parent.mkdir(exist_ok=True)
    stored_snapshot = dict(snapshot)
    if len(snapshot["entries"]) <= 2000 and snapshot["bytes"] <= 32 * 1024 * 1024:
        run_path = Path(record["path"])
        hashes = {}
        for relative, expected in snapshot["entries"].items():
            if stat.S_ISREG(expected[2]):
                hashes[relative] = artifacts._file_sha256(run_path / relative)
        stored_snapshot["file_sha256"] = hashes
    plan = {"schema_version": 1, "authority": {key: value for key, value in record.items() if key not in DELETION_PROGRESS_FIELDS}, "snapshot": stored_snapshot}
    temporary = target.with_name(target.name + ".pending")
    created = None
    try:
        _discard_control_pending(temporary)
        with temporary.open("xb") as stream:
            created = _identity(os.fstat(stream.fileno()))
            with gzip.GzipFile(fileobj=stream, mode="wb", compresslevel=1, mtime=0) as compressed:
                count = 0
                for chunk in json.JSONEncoder(sort_keys=True, separators=(",", ":")).iterencode(plan):
                    data = chunk.encode("utf-8")
                    count += len(data)
                    if count > MAX_PLAN_BYTES:
                        raise ValueError("deletion proof exceeds its bounded size; payload preserved")
                    compressed.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        digest = artifacts._file_sha256(temporary)
        replace_file(temporary, target)
        return {"schema_version": 1, "sha256": digest, "entries": len(snapshot["entries"]), "bytes": snapshot["bytes"]}
    finally:
        if created is not None and temporary.exists():
            if _identity(_safe_stat(temporary)) != created:
                raise ValueError("temporary deletion proof identity changed")
            temporary.unlink()


def _read_deletion_plan(record_path, record):
    metadata = record.get("deletion_plan")
    if not isinstance(metadata, dict) or metadata.get("schema_version") != 1:
        raise ValueError("interrupted deletion has no original proof; exact owner review required")
    target = _plan_path(record_path)
    _safe_stat(target)
    if artifacts._file_sha256(target) != metadata.get("sha256"):
        raise ValueError("original deletion proof changed; payload preserved")
    with gzip.open(target, "rb") as stream:
        raw = stream.read(MAX_PLAN_BYTES + 1)
    if len(raw) > MAX_PLAN_BYTES:
        raise ValueError("deletion proof exceeds its bounded size")
    plan = json.loads(raw)
    if not isinstance(plan, dict):
        raise ValueError("invalid original deletion proof")
    authority = {key: value for key, value in record.items() if key not in DELETION_PROGRESS_FIELDS}
    if plan.get("schema_version") != 1 or plan.get("authority") != authority:
        raise ValueError("deletion owner or retention evidence changed")
    snapshot = plan.get("snapshot", {})
    if not isinstance(snapshot, dict):
        raise ValueError("invalid original deletion snapshot")
    entries = snapshot.get("entries", {})
    file_ctimes = snapshot.get("file_ctimes", {})
    identity = snapshot.get("identity")
    if not isinstance(identity, list) or len(identity) != 2 or any(type(value) is not int for value in identity) or not isinstance(file_ctimes, dict):
        raise ValueError("invalid original deletion change identity")
    if type(metadata.get("bytes")) is not int or metadata["bytes"] < 0 or snapshot.get("bytes") != metadata["bytes"]:
        raise ValueError("invalid original deletion byte inventory")
    if not isinstance(entries, dict) or len(entries) != metadata.get("entries") or not 0 < len(entries) <= MAX_ENTRIES or "." not in entries:
        raise ValueError("invalid original deletion entry inventory")
    for relative, expected in entries.items():
        if not isinstance(relative, str) or Path(relative).is_absolute() or ".." in Path(relative).parts or str(Path(relative)) != relative:
            raise ValueError("invalid original deletion member boundary")
        if not isinstance(expected, list) or len(expected) != 5 or any(type(value) is not int for value in expected):
            raise ValueError("invalid original deletion member identity")
        if not stat.S_ISDIR(expected[2]) and type(file_ctimes.get(relative)) is not int:
            raise ValueError("missing original deletion member change identity")
    file_sha256 = snapshot.get("file_sha256")
    if file_sha256 is not None:
        if not isinstance(file_sha256, dict) or any(not isinstance(k, str) or re.fullmatch(r"[0-9a-f]{64}", str(v)) is None for k, v in file_sha256.items()):
            raise ValueError("invalid original deletion file digest inventory")
    snapshot["entries"] = {relative: tuple(expected) for relative, expected in entries.items()}
    return snapshot


def _remaining_deletion(path, original, deadline, registry=None):
    current = _snapshot(path, deadline, include_ctime=True, registry=registry)
    device = current["identity"][0]
    original_hashes = original.get("file_sha256") or {}
    for relative, observed in current["entries"].items():
        expected = original["entries"].get(relative)
        if expected is None:
            raise ValueError("new member appeared after deletion started; owner review required")
        if expected[0] != original["identity"][0] or observed[:3] != (device, expected[1], expected[2]):
            raise ValueError("deletion member identity changed; replacement preserved")
        if not stat.S_ISDIR(observed[2]):
            if observed[3:] != expected[3:]:
                raise ValueError("deletion member changed after interruption; payload preserved")
            if current["file_ctimes"][relative] != original["file_ctimes"][relative]:
                # macOS provenance/Spotlight xattr updates bump ctime without changing bytes.
                # Allow resume only when an original SHA-256 digest proves identical content.
                expected_sha = original_hashes.get(relative)
                if not (expected_sha and stat.S_ISREG(observed[2]) and artifacts._file_sha256(path / relative) == expected_sha):
                    raise ValueError("deletion member changed after interruption; payload preserved")
    return current


def _discard_deletion_plan(record_path, record):
    target = _plan_path(record_path)
    if target.exists() or target.is_symlink():
        _safe_stat(target)
        if artifacts._file_sha256(target) != record.get("deletion_plan", {}).get("sha256"):
            raise ValueError("payload is absent but deletion proof changed; owner review required")
        target.unlink()
    _discard_control_pending(target.with_name(target.name + ".pending"))
    _discard_control_pending(record_path.with_name(record_path.name + ".pending"))


def _finish_deletion(record_path, record, path, snapshot, result, deadline):
    try:
        _remove_snapshot(path, snapshot, deadline=deadline)
        if path.exists() or path.is_symlink():
            raise ValueError("deletion absence readback failed")
        _discard_deletion_plan(record_path, record)
        record_path.unlink()
    except Exception as error:
        record["deletion_error"] = {"type": type(error).__name__, "message": str(error)[:600], "at": time.time()}
        _write(record_path, record)
        raise
    return {**result, "action": "deleted", "bytes": snapshot["bytes"]}


def _remove_snapshot(path, snapshot, *, deadline=None):
    # Recheck each entry while deleting. Do not follow newly introduced links or
    # remove a replacement file. Persisted plans permit exact guarded continuation.
    artifacts._check_ancestors(path)
    entries = snapshot["entries"]
    ordered = sorted(entries.items(), key=lambda item: (0 if item[0] == "." else item[0].count(os.sep) + 1, item[0]), reverse=True)
    last_parent = None
    for relative, expected in ordered:
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError("deletion paused at its budget; original proof permits the next checkpoint")
        current = path if relative == "." else path / relative
        if relative != ".":
            parent_rel = "." if os.sep not in relative else relative.rsplit(os.sep, 1)[0]
            if parent_rel != last_parent:
                parent_path = path if parent_rel == "." else path / parent_rel
                parent_observed = _safe_stat(parent_path)
                expected_parent = entries.get(parent_rel)
                if expected_parent is None or (parent_observed.st_dev, parent_observed.st_ino, parent_observed.st_mode) != expected_parent[:3]:
                    raise ValueError("parent directory identity changed during deletion")
                last_parent = parent_rel
        observed = _safe_member_stat(current, path) if relative != "." else _safe_stat(current)
        stable = (observed.st_dev, observed.st_ino, observed.st_mode)
        if stable != expected[:3]:
            raise ValueError("entry identity changed during deletion")
        if stat.S_ISDIR(observed.st_mode):
            current.rmdir()
        else:
            if (observed.st_size, observed.st_mtime_ns) != expected[3:]:
                raise ValueError("file changed during deletion")
            current.unlink()


def _continuation_record_path(project, run):
    base = project / "Cache"
    if run.parent != base or artifacts.RUN_NAME_RE.fullmatch(run.name) is None:
        raise ValueError("continuation requires an exact project Cache execution directory")
    return _registry(base, project) / "runs" / (_key(run) + ".json")


def _owned_continuation_record(project, task_id, run, record_path):
    record = _read(record_path)
    if (record["task_id"], record["project_root"], record["path"], record["run_id"], record["location"]) != (
        task_id, str(project), str(run), artifacts.task_artifact_run_id(run), "project"
    ):
        raise ValueError("continuation does not own the exact project/task/run")
    if not _record_identity_matches(run, record):
        raise ValueError("continuation run identity changed")
    return record


def _verify_continued_inputs(project, task_id, handoff):
    destination = artifacts._absolute_path(handoff["path"], "continuation destination")
    record_path = _continuation_record_path(project, destination)
    record = _owned_continuation_record(project, task_id, destination, record_path)
    if record["state"] != "working" or record["identity"] != handoff["identity"]:
        raise ValueError("continuation destination is no longer the verified working run")
    for item in handoff["inputs"]:
        path = destination.joinpath(*item["path"].split("/"))
        if not path.is_relative_to(destination) or ".." in path.parts:
            raise ValueError("continuation input escaped its destination")
        artifacts._check_ancestors(path.parent)
        _safe_stat(path)
        if artifacts._file_sha256(path) != item["sha256"]:
            raise ValueError("continuation destination input changed: " + item["path"])
    return destination


def _another_producer_is_live(pid, recorded_identity, deadline):
    if pid == os.getpid():
        return False
    live = _process_identity(pid, deadline)
    return live == "unverified" or (live is not None and recorded_identity in {live, "unverified"})


def _continuation_process():
    pid = os.getpid()
    return {"pid": pid, "identity": _process_identity(pid)}


def claim_run_continuation(project_root, task_id, previous, inputs):
    """Resume a verified successor exclusively while its old run awaits deletion."""
    project = Path(project_root).resolve(strict=True)
    source = artifacts._absolute_path(previous, "previous run")
    record_path = _continuation_record_path(project, source)
    with _lock(record_path):
        record = _owned_continuation_record(project, task_id, source, record_path)
        handoff = record.get("continuation")
        if handoff is None:
            return None
        if record["state"] != "blocked" or sorted(inputs) != sorted(item["path"] for item in handoff["inputs"]):
            raise ValueError("retry the pending continuation with its original input selection")
        owner = record["continuation_process"]
        if _another_producer_is_live(owner["pid"], owner["identity"], time.monotonic() + 5):
            raise ValueError("another process is already continuing this run")
        _verify_continued_inputs(project, task_id, handoff)
        record["continuation_process"] = _continuation_process()
        _write(record_path, record)
        return handoff


def prepare_run_continuation(project_root, task_id, previous, following, inputs):
    """Verify selected inputs in the successor and bind old-run deletion to the original proof."""
    project = Path(project_root).resolve(strict=True)
    source = artifacts._absolute_path(previous, "previous run")
    destination = artifacts._absolute_path(following, "next run")
    if source == destination:
        raise ValueError("continuation requires a fresh execution directory")
    record_path = _continuation_record_path(project, source)
    destination_record = _continuation_record_path(project, destination)
    deadline = time.monotonic() + 30
    with _lock(record_path):
        record = _owned_continuation_record(project, task_id, source, record_path)
        if record["state"] not in STATES - {"blocked"}:
            raise ValueError("previous run already has a pending deletion or continuation")
        successor = _owned_continuation_record(project, task_id, destination, destination_record)
        if successor["state"] != "working":
            raise ValueError("continuation destination must be a fresh working run")
        plan = record.get("cleanup_plan", {})
        if not record.get("retention_release"):
            retained = plan.get("retain", [])
            if any(item["kind"] == "user-hold" for item in retained):
                raise ValueError("explicit user hold awaits owner release")
            if any(Path(item["path"]).as_posix() not in inputs for item in retained):
                raise ValueError("continuation must transfer each planned retained file")
        _verify_final_outputs(plan)
        _bound_path(source, project, project / "Cache")
        if _another_producer_is_live(record["creator_pid"], record["creator_identity"], deadline):
            raise ValueError("previous run has a live or unverified producer")
        registry = record_path.parent.parent
        original = _snapshot(source, deadline, include_ctime=True, registry=registry)
        activity = probe_activity(source, deadline=deadline)
        if not activity["safe"]:
            raise ValueError("previous run consumer check: " + activity["reason"])
        receipts = artifacts.copy_run_inputs(project, source, destination, inputs, preserve_metadata=True) if inputs else []
        # Start a fresh bounded inspection after the potentially large input transfer.
        deadline = time.monotonic() + 30
        proof = _snapshot(source, deadline, include_ctime=True, registry=registry)
        if proof["entries"] != original["entries"] or proof["file_ctimes"] != original["file_ctimes"]:
            raise ValueError("previous run changed during continuation; original inputs preserved")
        handoff = {"path": str(destination), "identity": successor["identity"], "inputs": receipts}
        record["continuation"] = handoff
        record["continuation_process"] = _continuation_process()
        _begin_deletion(record_path, record, proof)
    return handoff


def _begin_deletion(record_path, record, proof):
    record["deletion_plan"] = _write_deletion_plan(record_path, record, proof)
    record["state"] = "blocked"
    record["block_reason"] = "deletion started; resume only the unchanged original proof"
    _write(record_path, record)


def _working_reference(registry, path, deadline):
    """A producer can read a prior run between child launches with no open handle."""
    token = path.name.lower().encode()
    if not artifacts.RUN_NAME_RE.fullmatch(path.name):
        return None
    for peer in (registry / "runs").glob("*.json"):
        _remaining(deadline)
        try:
            record = _read(peer)
        except FileNotFoundError:
            continue
        if record.get("state") not in {"working", "recovery"}:
            continue
        owner = Path(record["path"])
        if owner == path or owner.parent != path.parent or not owner.exists():
            continue
        if token in json.dumps(record.get("cleanup_plan", {})).lower().encode():
            return owner
        artifacts._check_ancestors(owner)
        for source in owner.iterdir():
            if source.suffix.lower() not in {".py", ".ps1", ".cmd", ".bat", ".sh", ".json", ".toml"}:
                continue
            _remaining(deadline)
            try:
                observed = _safe_stat(source)
                if stat.S_ISREG(observed.st_mode):
                    with source.open("rb") as stream:
                        tail = b""
                        while block := stream.read(65536):
                            _remaining(deadline)
                            if token in (tail + block).lower():
                                return source
                            tail = block[-len(token):]
            except FileNotFoundError:
                continue
    return None


def _sweep_record(record_path, base, task_id, current_run, apply, now, deadline):
    with (_lock(record_path) if apply else contextlib.nullcontext()):
        record = _read(record_path)
        path = artifacts._absolute_path(record["path"], "registered run")
        project = Path(record["project_root"])
        result = {"path": str(path), "task_id": record["task_id"], "run_id": record["run_id"]}
        if record_path.stem != _key(path):
            raise ValueError("registry filename does not match exact run")
        retained = record.get("cleanup_plan", {}).get("retain", [])
        if any(item.get("kind") == "user-hold" for item in retained) and not record.get("retention_release"):
            if not path.exists() and not path.is_symlink():
                return {**result, "action": "pending", "reason": "explicit user-held payload is missing"}
            return {**result, "action": "keep", "reason": "explicit user hold awaits owner release"}
        if not path.exists() and not path.is_symlink():
            if apply:
                _discard_deletion_plan(record_path, record)
                record_path.unlink()
            return {**result, "action": "absent"}
        if record["state"] not in STATES:
            raise ValueError("invalid registered lifecycle state")
        if type(record.get("heartbeat")) not in (int, float) or not math.isfinite(record["heartbeat"]):
            raise ValueError("registered heartbeat is invalid; inactivity cannot be verified")
        if current_run is not None and _same_directory(path, current_run):
            return {**result, "action": "keep", "reason": "current run"}
        if record["state"] in {"complete", "obsolete", "blocked"}:
            reference = _working_reference(record_path.parent.parent, path, deadline)
            if reference:
                return {**result, "action": "keep", "reason": "active input referenced by " + str(reference)}
        if record["state"] == "blocked":
            if not record.get("deletion_plan"):
                return {**result, "action": "pending", "reason": "interrupted legacy deletion has no original proof; exact owner review required"}
            _bound_path(path, project, base)
            if not _record_identity_matches(path, record):
                raise ValueError("interrupted run identity changed")
            if record.get("continuation"):
                owner = record["continuation_process"]
                if _another_producer_is_live(owner["pid"], owner["identity"], deadline):
                    return {**result, "action": "keep", "reason": "another process is already continuing this run"}
            original = _read_deletion_plan(record_path, record)
            if record.get("continuation"):
                _verify_continued_inputs(project, record["task_id"], record["continuation"])
            remaining = _remaining_deletion(path, original, deadline, record_path.parent.parent)
            for attempt in range(2):
                activity = probe_activity(path, deadline=deadline, members=remaining["entries"])
                if not activity["safe"]:
                    return {**result, "action": "pending", "reason": activity["reason"], "resumable": True}
                fresh = _remaining_deletion(path, original, deadline, record_path.parent.parent)
                if fresh["entries"] != remaining["entries"] or fresh["file_ctimes"] != remaining["file_ctimes"]:
                    raise ValueError("interrupted deletion changed during consumer readback")
                remaining = fresh
            if not apply:
                return {**result, "action": "eligible", "bytes": remaining["bytes"], "resumable": True}
            return _finish_deletion(record_path, record, path, remaining, {**result, "resumed": True}, deadline)
        expiring = record["state"] in {"working", "retained", "recovery"}
        if record["state"] in {"retained", "recovery"}:
            retention_reason = record.get("retention_reason")
            review_at = record.get("retention_review_at")
            if (not record.get("cleanup_plan", {}).get("retain")
                    or not isinstance(retention_reason, str) or not retention_reason.strip()
                    or retention_reason == "fresh task-owned disposable support allocation"
                    or type(review_at) not in (int, float) or not math.isfinite(review_at)
                    or review_at > record["heartbeat"] + LEGACY_RETENTION_SECONDS):
                return {**result, "action": "pending", "reason": "retention owner review required; renew a concrete need or explicitly release the exact run", "retention_reason": retention_reason, "retention_review_at": review_at}
            review_at = min(review_at, record["heartbeat"] + STALE_SECONDS)
            if now < review_at:
                return {**result, "action": "keep", "reason": "current retention need recorded", "retention_reason": retention_reason, "retention_review_at": review_at}
        if expiring and now - record["heartbeat"] < STALE_SECONDS:
            return {**result, "action": "keep", "reason": "task heartbeat is within the idle period"}
        _bound_path(path, project, base)
        snapshot = _snapshot(path, deadline, registry=record_path.parent.parent)
        if not _record_identity_matches(path, record):
            raise ValueError("registered run identity changed")
        inactive = now - max(record["heartbeat"], snapshot["latest"])
        if expiring and inactive < STALE_SECONDS:
            return {**result, "action": "keep", "reason": "task files changed within the idle period"}
        if expiring:
            creator = _process_identity(record["creator_pid"], deadline)
            if creator == "unverified":
                return {**result, "action": "pending", "reason": "original producer process identity is unverified"}
            if creator is not None and record["creator_identity"] == "unverified":
                return {**result, "action": "pending", "reason": "original producer identity was not recorded; live PID cannot be matched safely"}
            if creator is not None and creator == record["creator_identity"]:
                return {**result, "action": "keep", "reason": "original producer process remains alive"}
            _verify_final_outputs(record.get("cleanup_plan", {}))
        activity = probe_activity(path, deadline=deadline, members=snapshot["entries"])
        if activity.get("scope_warnings"):
            result["scope_warnings"] = activity["scope_warnings"]
        if not activity["safe"]:
            return {**result, "action": "pending" if activity.get("pending") else "keep", "reason": activity["reason"]}
        if not apply:
            return {**result, "action": "eligible", "bytes": snapshot["bytes"], "inactive_seconds": inactive}
        # Confirm consumers a second time under the registry lock, then re-read
        # the tree once to prove zero mutation occurred across both probes.
        activity = probe_activity(path, deadline=deadline, members=snapshot["entries"])
        if activity.get("scope_warnings"):
            result["scope_warnings"] = list(dict.fromkeys(result.get("scope_warnings", []) + activity["scope_warnings"]))
        if not activity["safe"]:
            return {**result, "action": "pending" if activity.get("pending") else "keep", "reason": activity["reason"]}
        proof = _snapshot(path, deadline, include_ctime=True, registry=record_path.parent.parent)
        if proof["entries"] != snapshot["entries"]:
            raise ValueError("run changed during consumer readback")
        reference = _working_reference(record_path.parent.parent, path, deadline)
        if reference:
            return {**result, "action": "keep", "reason": "active input referenced by " + str(reference)}
        _begin_deletion(record_path, record, proof)
        return _finish_deletion(record_path, record, path, proof, result, deadline)


def _refresh_cache_index(project):
    """Refresh only an established current-project index, never bootstrap one."""
    if not any((project / path).is_dir() for path in ("skills/ai-index", ".agents/skills/ai-index")):
        return {"status": "skipped", "reason": "no established project AI index"}
    helper = Path(__file__).resolve().parents[2] / "management-skill" / "scripts" / "project_ai_index.py"
    if not helper.is_file():
        return {"status": "pending", "reason": "Management Cache index helper unavailable"}
    try:
        result = _run_command([sys.executable, "-B", str(helper), "cache", "--project-root", str(project), "--apply"], timeout=10)
        if result.returncode:
            return {"status": "pending", "reason": "Cache index refresh failed", "detail": result.stdout[:1000]}
        value = json.loads(result.stdout)
        return {key: value[key] for key in ("status", "reason", "cache_index", "current_path") if key in value}
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return {"status": "pending", "reason": str(error)[:500]}


def _checkpoint_owner(path, project, task_id, registry, cache_roots):
    record_path = _run_registration(path, registry, cache_roots)
    if record_path is None:
        return path, project, None
    record = _read(record_path)
    owner = artifacts._absolute_path(record["project_root"], "registered project")
    registered_run = artifacts._absolute_path(record["path"], "registered run")
    if (record["task_id"] != task_id or not _same_directory(owner, project)
            or record_path.stem != _key(registered_run) or registered_run not in _run_spellings(path, cache_roots)):
        raise ValueError("checkpoint does not own the exact project/task/run")
    return registered_run, owner, record["state"]


def checkpoint(project_root, task_id, *, artifact_root=None, phase="start", current_run=None, obsolete_runs=(), apply=False, budget_seconds=CHECKPOINT_SECONDS, requested_only=False, refresh_index=True):
    if phase not in {"start", "transition", "delivery", "finish"}:
        raise ValueError("invalid checkpoint phase")
    if not 0 < budget_seconds <= 300:
        raise ValueError("checkpoint budget must be between 0 and 300 seconds")
    deadline = time.monotonic() + budget_seconds
    project = Path(project_root).resolve(strict=True)
    base = _cleanup_base(project, artifact_root)
    current = artifacts._absolute_path(current_run, "current_run") if current_run else None
    obsolete = [artifacts._absolute_path(value, "obsolete_run") for value in obsolete_runs]
    closing = phase in {"delivery", "finish"}
    if requested_only and not obsolete and not (closing and current is not None):
        raise ValueError("requested-only cleanup requires exact finished or obsolete runs")
    if current is not None and any(_same_directory(current, path) for path in obsolete):
        raise ValueError("current run cannot also be obsolete")
    if not apply and (obsolete or closing):
        raise ValueError("lifecycle changes require --apply; scan is read-only")
    registry = _registry(base, project)
    requested = []
    if obsolete or closing:
        cache_roots = _cache_spellings(registry)
    for previous in obsolete:
        path, owner, state = _checkpoint_owner(previous, project, task_id, registry, cache_roots)
        if path.exists() and state != "blocked":
            touch_run(owner, task_id, path, artifact_root=base, state="obsolete")
        requested.append(path)
    if closing:
        if current is None:
            raise ValueError("finish requires exact current_run")
        path, owner, state = _checkpoint_owner(current, project, task_id, registry, cache_roots)
        if state is None and (path.exists() or path.is_symlink()):
            raise ValueError("finish cannot adopt an unregistered existing run")
        if path.exists() and state != "blocked":
            touch_run(owner, task_id, path, artifact_root=base, state="complete")
        requested.append(path)
        current = None
    bases = [base]
    if base == project / "Cache":
        legacy = _legacy_base(project)
        if legacy is not None and legacy != base:
            bases.append(legacy)
    results = []
    records = []
    for owner in bases:
        for record in sorted((_registry(owner, project) / "runs").glob("*.json")):
            if owner != project / "Cache":
                try:
                    if _read(record).get("project_root") != str(project):
                        continue  # The old external registry is shared by unrelated projects.
                except (OSError, ValueError):
                    pass  # Unknown ownership stays pending for exact review.
            records.append((owner, record))
    requested_keys = {_key(path) for path in requested}
    if requested:
        for _owner, record_path in records:
            if record_path.stem in requested_keys:
                continue
            try:
                child_record = _read(record_path)
                child_path = artifacts._absolute_path(child_record["path"], "registered run")
            except (OSError, ValueError, KeyError):
                continue
            if (child_record.get("task_id") == task_id
                    and child_record.get("state") in {"complete", "obsolete"}
                    and any(parent in child_path.parents for parent in requested)):
                requested_keys.add(record_path.stem)
    if requested_only:
        records = [(owner, record) for owner, record in records if record.stem in requested_keys]
    def priority(item):
        _, record_path = item
        depth = 0
        try:
            record = _read(record_path)
            raw_path = record.get("path")
            if isinstance(raw_path, str):
                depth = len(Path(raw_path).parts)
        except (OSError, ValueError):
            record = None
        if record_path.stem in requested_keys:
            return (0, -depth, 0)
        if record is not None:
            state = record.get("state")
            if state in {"complete", "obsolete"}:
                return (1, -depth, 0)
            if record.get("deletion_plan"):
                err = record.get("deletion_error")
                # Process clean timeout resumptions ahead of previously stuck errors
                # so a broken blocked run never starves healthy completed runs.
                err_type = err.get("type") if isinstance(err, dict) else None
                bucket = 1 if err_type in (None, "TimeoutError") else 4
                return (bucket, -depth, -1 if bucket == 1 else 0)
            heartbeat = record.get("heartbeat")
            if type(heartbeat) in (int, float) and math.isfinite(heartbeat):
                return (3, -depth, heartbeat)
        return (5, -depth, 0)
    records.sort(key=priority)
    for owner, record_path in records:
        if time.monotonic() >= deadline:
            results.append({"record": str(record_path), "action": "pending", "reason": "checkpoint budget exhausted; remaining records await next checkpoint"})
            break
        try:
            results.append(_sweep_record(record_path, owner, task_id, current, apply, time.time(), deadline))
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
            pending = {"record": str(record_path), "action": "pending", "reason": str(error)}
            if hasattr(error, "native_pid"):
                pending.update(native_pid=error.native_pid, native_exit_confirmed=error.native_exit_confirmed)
            results.append(pending)
    completed = all(not path.exists() and not path.is_symlink() and not (_registry(base, project) / "runs" / (_key(path) + ".json")).exists() for path in requested) if requested else None
    try:
        remote_review = _remote_owner_review(project / "Cache", project)
    except (OSError, ValueError) as error:
        remote_review = []
        results.append({"path": str(project / "Cache"), "action": "pending", "reason": "remote owner inventory failed: " + str(error)})
    cache_index = {"status": "skipped", "reason": "read-only checkpoint"}
    if apply:
        cache_index = _refresh_cache_index(project) if refresh_index else {"status": "skipped", "reason": "multi-project sweep"}
    return {"phase": phase, "applied": apply, "results": results, "requested_complete": completed, "remote_review": remote_review, "cache_index": cache_index, "bytes_deleted": sum(item.get("bytes", 0) for item in results if item["action"] == "deleted")}


def scan(project_root, artifact_root=None):
    project = Path(project_root).resolve(strict=True)
    base = _cleanup_base(project, artifact_root)
    directory = _registry(base, project)
    records = []
    errors = []
    known = set()
    cache_roots = _cache_spellings(directory)
    for record_path in sorted((directory / "runs").glob("*.json")):
        try:
            record = _read(record_path)
            records.append(record)
            registered_run = artifacts._absolute_path(record["path"], "registered run")
            known.update(str(path) for path in _run_spellings(registered_run, cache_roots))
        except (OSError, ValueError, KeyError) as error:
            errors.append({"path": str(record_path), "reason": str(error)})
    unknown = []
    violations = []
    remote_review = {}
    roots = {project / "Cache": project}
    for record_path in sorted((directory / "projects").glob("*.json")):
        try:
            record = _read(record_path)
            owner = Path(record["project_root"])
            roots.update((Path(value), owner) for value in record["cache_roots"])
            if base != project / "Cache":
                roots[base / ("p-" + _key(owner)[:16])] = owner
        except (OSError, ValueError, KeyError) as error:
            errors.append({"path": str(record_path), "reason": str(error)})
    seen = set()
    for root, owner in roots.items():
        try:
            artifacts._check_ancestors(root)
            if not root.is_dir():
                continue
            identity = tuple(_identity(_safe_stat(root)))
            if identity in seen:
                continue
            seen.add(identity)
            if root.name.lower() == "cache":
                violations.extend(_cache_violations(root, owner))
                remote_review.update((item["path"], item) for item in _remote_owner_review(root, owner))
            unknown.extend({"path": str(child), "project_root": str(owner), "action": "needs-review"} for child in sorted(root.iterdir()) if str(child) not in known and child.name not in {REGISTRY, PREVIOUS_REGISTRY, LEGACY_REGISTRY})
        except (OSError, ValueError) as error:
            errors.append({"path": str(root), "reason": str(error)})
    return {"registered": records, "unclassified": unknown, "violations": violations, "remote_review": list(remote_review.values()), "errors": errors}


def sweep(project_roots, task_id, *, apply=False, budget_seconds=CHECKPOINT_SECONDS):
    """Run the indexed checkpoint and shallow Cache inventory for each selected project."""
    projects = []
    errors = []
    seen = set()
    for path in project_roots:
        try:
            project = Path(path).resolve(strict=True)
            identity = tuple(_identity(_safe_stat(project)))
            if identity in seen:
                continue
            seen.add(identity)
            result = checkpoint(project, task_id, apply=apply, budget_seconds=budget_seconds, refresh_index=False)
        except (OSError, ValueError, KeyError) as error:
            errors.append({"project_root": str(path), "reason": str(error)})
            continue
        report = {"project_root": str(project), **result}
        projects.append(report)
        try:
            inventory = scan(project)
            report.update({key: inventory[key] for key in ("remote_review", "unclassified", "violations", "errors")})
        except (OSError, ValueError, KeyError) as error:
            report["errors"] = [{"path": str(project / "Cache"), "reason": str(error)}]
    deleted = [item for project in projects for item in project["results"] if item["action"] == "deleted"]
    pending = sum(item["action"] == "pending" for project in projects for item in project["results"])
    return {"applied": apply, "projects": projects, "errors": errors, "directories_deleted": len(deleted),
            "bytes_deleted": sum(item["bytes"] for item in deleted),
            "pending_count": pending + len(errors) + sum(len(project["errors"]) for project in projects)}


def recent_countdown(task_id, delay_seconds=60):
    """Wait once for the active task's recent-task review."""
    if not task_id or not task_id.strip() or any(ord(char) < 32 for char in task_id):
        raise ValueError("recent countdown requires the active task identifier")
    if not math.isfinite(delay_seconds) or delay_seconds < 0:
        raise ValueError("countdown must be a finite nonnegative number of seconds")
    time.sleep(delay_seconds)
    return {"status": "ready", "task_id": task_id, "delay_seconds": delay_seconds}


def inspect_run(project_root, task_id, run_root, *, budget_seconds=CHECKPOINT_SECONDS):
    """Read the exact recent task run and current consumer evidence without writes."""
    if not 0 < budget_seconds <= 300:
        raise ValueError("inspection budget must be between 0 and 300 seconds")
    deadline = time.monotonic() + budget_seconds
    project = Path(project_root).resolve(strict=True)
    base = _cleanup_base(project)
    registry = _registry(base, project)
    path = artifacts._absolute_path(run_root, "recent task run")
    cache_roots = _cache_spellings(registry)
    if not any(base in spelling.parents for spelling in _run_spellings(path, cache_roots)):
        raise ValueError("recent task run must be inside its project's Cache")
    path, _, state = _checkpoint_owner(path, project, task_id, registry, cache_roots)
    result = {"applied": False, "path": str(path), "task_id": task_id, "state": state}
    if state is None:
        if path.exists():
            return {**result, "action": "pending", "reason": "existing run lacks an exact registration"}
        return {**result, "action": "absent"}
    record = registry / "runs" / (_key(path) + ".json")
    try:
        review = _sweep_record(record, base, task_id, None, False, time.time(), deadline)
        if review["task_id"] != task_id or review["path"] != str(path):
            raise ValueError("run owner changed during inspection")
        return {**result, **review}
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        return {**result, "action": "pending", "reason": str(error)}


def _remote_owner_review(cache, project):
    """Inventory direct remote names without inferring ownership or deletion consent."""
    if not cache.exists() and not cache.is_symlink():
        return []
    artifacts._check_ancestors(cache)
    return [{"path": str(child), "project_root": str(project), "action": "needs-owner-review", "reason": "remote-* supplies no durable owner or synchronization proof; verify native references and retire consumed test payloads"} for child in sorted(cache.iterdir()) if child.name.startswith("remote-") and child.name not in {REGISTRY, PREVIOUS_REGISTRY}]


def _cache_violations(cache, project):
    artifacts._check_ancestors(cache)
    return [{"path": str(child), "project_root": str(project), "action": "needs-review", "reason": "project Cache permits only temp-* or remote-* child directories"} for child in cache.iterdir() if child.is_symlink() or not child.is_dir() or not child.name.startswith(("temp-", "remote-"))]


def discover(search_roots, *, project_root, artifact_root=None, apply=False, limit=100000):
    """One bounded inventory; later checkpoints use the registry, not whole disk."""
    found = []
    violations = []
    remote_review = []
    unclassified = []
    errors = []
    project = Path(project_root).resolve(strict=True)
    base = artifacts.resolve_artifact_base(project, artifact_root=artifact_root)
    known = {str(project / "Cache"): project}
    for record_path in (_registry(base, project) / "projects").glob("*.json"):
        record = _read(record_path)
        known.update({value: Path(record["project_root"]) for value in record["cache_roots"]})
    count = 0
    for search in search_roots:
        root = artifacts._absolute_path(search, "search_root")
        artifacts._check_ancestors(root)
        device = root.stat().st_dev
        pending = [root]
        while pending and count < limit:
            current = pending.pop()
            count += 1
            try:
                observed = _safe_stat(current)
                if observed.st_dev != device:
                    continue
                if current.name.lower() == "cache":
                    owner = known.get(str(current))
                    if owner is None and (current.parent / ".git").exists():
                        owner = current.parent
                    if owner is None:
                        unclassified.append({"path": str(current), "action": "native_or_unclassified", "reason": "not a verified project Cache root; no naming violation or deletion authority"})
                    else:
                        found.append({"path": str(current), "project_root": str(owner), "action": "needs-review"})
                        violations.extend(_cache_violations(current, owner))
                        remote_review.extend(_remote_owner_review(current, owner))
                        if apply:
                            register_project(owner, artifact_root=base, cache_roots=[current])
                    continue
                pending.extend(child for child in current.iterdir() if child.name not in {".git", "node_modules", REGISTRY, PREVIOUS_REGISTRY, *skill_host.host_directory_names()} and child.is_dir() and not child.is_symlink())
            except (OSError, ValueError) as error:
                errors.append({"path": str(current), "reason": str(error)})
    return {"cache_roots": found, "unclassified_cache_roots": unclassified, "violations": violations, "remote_review": remote_review, "errors": errors, "visited": count, "limit_reached": count >= limit}


def retire_detached_worktree(project_root, worktree_path, *, discard_generated=False, apply=False, budget_seconds=30):
    """Safely retire one disposable detached Git worktree inside project Cache/temp-*."""
    if not 0 < budget_seconds <= 300:
        raise ValueError("worktree retirement budget must be between 0 and 300 seconds")
    deadline = time.monotonic() + budget_seconds
    project = Path(project_root).resolve(strict=True)
    cache_root = (project / "Cache").resolve(strict=True)
    worktree = artifacts._absolute_path(worktree_path, "worktree")
    artifacts._check_ancestors(worktree)
    if not worktree.is_dir():
        raise ValueError("worktree must be an existing directory")
    resolved_wt = worktree.resolve(strict=True)
    if not resolved_wt.is_relative_to(cache_root):
        raise ValueError("retire-worktree only permits detached worktrees inside project Cache/temp-*")
    rel_parts = resolved_wt.relative_to(cache_root).parts
    if not rel_parts or not rel_parts[0].startswith("temp-"):
        raise ValueError("retire-worktree requires a worktree inside a direct Cache/temp-* run")
    git_marker = resolved_wt / ".git"
    if not git_marker.is_file() or git_marker.is_symlink():
        raise ValueError("target is not a linked Git worktree")
    non_git_barriers = tuple(marker for marker in BARRIERS if marker != ".git")
    for ancestor in (resolved_wt, *resolved_wt.parents):
        if any((ancestor / marker).exists() or (ancestor / marker).is_symlink() for marker in non_git_barriers):
            raise ValueError("retention or native resource-ledger barrier protects this worktree")
        if ancestor == cache_root:
            break
    git = shutil.which("git")
    if not git:
        raise ValueError("Git executable unavailable")
    branch_probe = _run_command(git_command("-C", str(resolved_wt), "rev-parse", "--abbrev-ref", "HEAD"), timeout=_remaining(deadline))
    if branch_probe.returncode != 0 or branch_probe.stdout.strip() != "HEAD":
        raise ValueError("attached named branch worktree is protected; land and remove through Git branch ownership")
    activity = probe_activity(resolved_wt, deadline=deadline)
    if not activity.get("safe"):
        return {"action": "pending", "path": str(resolved_wt), "reason": activity.get("reason", "active native consumer")}
    status_probe = _run_command(git_command("-C", str(resolved_wt), "status", "--porcelain"), timeout=_remaining(deadline))
    if status_probe.returncode != 0:
        raise ValueError("unable to verify detached worktree status: " + status_probe.stderr.strip()[:200])
    dirty_lines = [line for line in status_probe.stdout.splitlines() if line.strip()]
    if dirty_lines and not discard_generated:
        raise ValueError("detached worktree has uncommitted files; export required evidence and pass --discard-generated only for disposable tool/harness dirt")
    if not apply:
        return {"action": "eligible", "path": str(resolved_wt), "detached": True, "dirty_count": len(dirty_lines)}
    if dirty_lines:
        reset = _run_command(git_command("-C", str(resolved_wt), "checkout", "--", "."), timeout=_remaining(deadline))
        if reset.returncode != 0:
            raise ValueError("failed to reset detached worktree changes: " + reset.stderr.strip()[:200])
        cleaned = _run_command(git_command("-C", str(resolved_wt), "clean", "-fdx"), timeout=_remaining(deadline))
        if cleaned.returncode != 0:
            raise ValueError("failed to clean detached worktree untracked files: " + cleaned.stderr.strip()[:200])
        recheck = _run_command(git_command("-C", str(resolved_wt), "status", "--porcelain"), timeout=_remaining(deadline))
        if recheck.returncode != 0 or recheck.stdout.strip():
            raise ValueError("detached worktree remained dirty after cleaning")
    removed = _run_command(git_command("-C", str(project), "worktree", "remove", str(resolved_wt)), timeout=_remaining(deadline))
    if removed.returncode != 0:
        raise ValueError("git worktree remove failed: " + removed.stderr.strip()[:200])
    _run_command(git_command("-C", str(project), "worktree", "prune"), timeout=_remaining(deadline))
    if resolved_wt.exists() or resolved_wt.is_symlink():
        raise ValueError("detached worktree absence readback failed")
    listing = _run_command(git_command("-C", str(project), "worktree", "list", "--porcelain"), timeout=_remaining(deadline))
    if listing.returncode != 0:
        raise ValueError("git worktree list readback failed")
    registered = {Path(line.split(" ", 1)[1]).resolve(strict=False) for line in listing.stdout.splitlines() if line.startswith("worktree ")}
    if resolved_wt in registered:
        raise ValueError("detached worktree still appears in git worktree list")
    return {"action": "removed", "path": str(resolved_wt), "detached": True, "discarded_dirty": len(dirty_lines)}


STAGED_FORBIDDEN_PREFIXES = (
    "cache/",
    "documentation/gameplayreview/",
    "delivery/",
    "deliver/",
    "outputs/",
    "recordings/",
    "test-videos/",
)
STAGED_FORBIDDEN_EXTENSIONS = frozenset({
    ".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v",
    ".ppm", ".ipa", ".aab", ".apk", ".xcarchive", ".dmg", ".pkg",
})
STAGED_OVERSIZED_ARCHIVE_EXTENSIONS = frozenset({
    ".gif", ".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".sqlite", ".sqlite3", ".db",
})
DEFAULT_STAGED_MAX_BYTES = 5 * 1024 * 1024


def audit_staged_files(project_root, *, max_bytes=DEFAULT_STAGED_MAX_BYTES, allow_paths=(), budget_seconds=30):
    """Check staged credentials and block disposable outputs before committing."""
    if not 0 < budget_seconds <= 300:
        raise ValueError("staged audit budget must be between 0 and 300 seconds")
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")
    deadline = time.monotonic() + budget_seconds
    project = Path(project_root).resolve(strict=True)
    git = shutil.which("git")
    if not git:
        raise ValueError("Git executable unavailable")
    allowed = {str(item).replace("\\", "/").lstrip("./").lower() for item in allow_paths}
    diff = _run_command(git_command("--no-replace-objects", "-C", str(project), "diff", "--cached", "--name-status", "-z"), timeout=_remaining(deadline))
    if diff.returncode != 0:
        raise ValueError("unable to read staged Git index: " + diff.stderr.strip()[:200])
    tokens = [tok for tok in diff.stdout.split("\0") if tok]
    staged = []
    index = 0
    while index < len(tokens):
        status = tokens[index]
        index += 1
        if status.startswith(("R", "C")):
            if index + 1 >= len(tokens):
                break
            rel_path = tokens[index + 1]
            index += 2
        else:
            if index >= len(tokens):
                break
            rel_path = tokens[index]
            index += 1
        if status.startswith("D"):
            continue
        staged.append(rel_path)
    # Credential checks must run even for explicitly authorized large assets.
    violations = credential_guard.git_issues(project, deadline=deadline)
    for rel_path in staged:
        normalized = rel_path.replace("\\", "/").lstrip("./")
        lowered = normalized.lower()
        if lowered in allowed:
            continue
        suffix = Path(lowered).suffix
        reason = None
        size = None
        if any(lowered == prefix.rstrip("/") or lowered.startswith(prefix) for prefix in STAGED_FORBIDDEN_PREFIXES):
            reason = "forbidden cache, delivery, or gameplay-review path"
        elif suffix in STAGED_FORBIDDEN_EXTENSIONS:
            reason = f"forbidden disposable review media or package extension ({suffix})"
        elif suffix in STAGED_OVERSIZED_ARCHIVE_EXTENSIONS:
            probe = _run_command(git_command("-C", str(project), "cat-file", "-s", f":{rel_path}"), timeout=_remaining(deadline))
            if probe.returncode == 0 and probe.stdout.strip().isdigit():
                size = int(probe.stdout.strip())
                if size > max_bytes:
                    reason = f"oversized staged binary/archive ({size} bytes > {max_bytes} bytes)"
        if reason:
            entry = {"path": normalized, "reason": reason}
            if size is not None:
                entry["bytes"] = size
            violations.append(entry)
    return {
        "status": "blocked" if violations else "clean",
        "project_root": str(project),
        "checked": len(staged),
        "violations": violations,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("discover", "scan", "register", "plan", "touch", "release-retention", "checkpoint", "sweep", "recent-countdown", "inspect-run", "retire-worktree", "audit-staged", "daily-status"))
    parser.add_argument("--project-root", type=Path, action="append", default=[], help="Repeat only for a multi-project sweep")
    parser.add_argument("--artifact-root", type=Path)
    parser.add_argument("--task-id")
    parser.add_argument("--run-root", type=Path)
    parser.add_argument("--worktree", type=Path, help="Detached verification worktree path inside project Cache/temp-*")
    parser.add_argument("--discard-generated", action="store_true", help="Discard tool/harness-generated mutations in a verified detached worktree before removal")
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_STAGED_MAX_BYTES, help="Byte cap for staged archives/GIFs/DBs in audit-staged")
    parser.add_argument("--allow-path", action="append", default=[], help="Explicitly user-authorized staged relative path for audit-staged")
    parser.add_argument("--plan", type=Path, help="Unit cleanup plan JSON inside its task Cache run")
    parser.add_argument("--run-id", help="Registered run ID required for explicit retention release")
    parser.add_argument("--identity", type=int, nargs=2, metavar=("DEVICE", "INODE"), help="Registered directory identity required for retention release")
    parser.add_argument("--state", choices=sorted(STATES), default="working")
    parser.add_argument("--reason", help="Audited disposal/release evidence, or concrete current retention/recovery need")
    parser.add_argument("--phase", choices=("start", "transition", "delivery", "finish"), default="start")
    parser.add_argument("--current-run", type=Path)
    parser.add_argument("--obsolete-run", type=Path, action="append", default=[])
    parser.add_argument("--search-root", type=Path, action="append", default=[])
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--requested-only", action="store_true", help="Close only explicit finished/obsolete runs, for nested owners and test fixtures")
    parser.add_argument("--skip-cache-index", action="store_true", help="Register a reviewed legacy run without refreshing another project's AI index")
    parser.add_argument("--delay-seconds", type=float, help="Time from an actual task start to the recent-task review")
    parser.add_argument("--once-per-day", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--budget-seconds", type=float, default=CHECKPOINT_SECONDS)
    args = parser.parse_args()
    try:
        if args.once_per_day or args.command == "daily-status":
            raise ValueError("calendar sweep retired. Use recent-countdown for the active task")
        if args.command == "recent-countdown":
            if args.apply or args.project_root or args.run_root or args.artifact_root:
                raise ValueError("recent countdown uses the active task identifier and delay only")
            delay = args.delay_seconds if args.delay_seconds is not None else 60
            print(json.dumps(recent_countdown(args.task_id, delay), sort_keys=True))
            return 0
        if args.delay_seconds is not None:
            raise ValueError("--delay-seconds applies only to recent-countdown")
        if not args.project_root:
            raise ValueError("this command requires --project-root")
        if args.requested_only and args.command != "checkpoint":
            raise ValueError("--requested-only applies only to checkpoint")
        if args.skip_cache_index and args.command != "register":
            raise ValueError("--skip-cache-index applies only to register")
        if args.command in {"register", "plan", "touch", "release-retention", "checkpoint", "sweep", "inspect-run"} and not args.task_id:
            raise ValueError("this command requires --task-id")
        if args.command == "sweep":
            if args.artifact_root is not None:
                raise ValueError("sweep uses the project Cache and default legacy registry; check exact custom stores separately")
            if args.current_run is not None or args.obsolete_run or args.phase != "start":
                raise ValueError("use checkpoint for exact run transitions")
            result = sweep(args.project_root, args.task_id, apply=args.apply, budget_seconds=args.budget_seconds)
            print(json.dumps(result, sort_keys=True))
            return 2 if result.get("pending_count") else 0
        if len(args.project_root) != 1:
            raise ValueError("multiple project roots require sweep")
        args.project_root = args.project_root[0]
        if args.command in {"register", "plan", "touch", "release-retention", "inspect-run"} and args.run_root is None:
            raise ValueError("this command requires --run-root")
        if args.command == "discover":
            if not args.search_root:
                raise ValueError("discover requires explicit --search-root")
            result = discover(args.search_root, project_root=args.project_root, artifact_root=args.artifact_root, apply=args.apply)
        elif args.command == "scan":
            result = scan(args.project_root, args.artifact_root)
        elif args.command == "inspect-run":
            if args.apply or args.artifact_root:
                raise ValueError("inspect-run is read-only and uses the project Cache")
            result = inspect_run(args.project_root, args.task_id, args.run_root, budget_seconds=args.budget_seconds)
            print(json.dumps(result, sort_keys=True))
            return 2 if result["action"] == "pending" else 0
        elif args.command == "register":
            result = register_run(args.project_root, args.task_id, args.run_root, artifact_root=args.artifact_root, legacy_reason=args.reason, state=args.state, refresh_index=not args.skip_cache_index)
        elif args.command == "plan":
            if args.plan is None:
                raise ValueError("plan requires --plan JSON")
            artifacts._check_ancestors(args.plan.parent)
            _safe_stat(args.plan)
            if not artifacts._within(args.plan, args.run_root):
                raise ValueError("plan JSON must belong to its exact task run")
            result = plan_run(args.project_root, args.task_id, args.run_root, json.loads(args.plan.read_text(encoding="utf-8")), artifact_root=args.artifact_root)
        elif args.command == "touch":
            result = touch_run(args.project_root, args.task_id, args.run_root, artifact_root=args.artifact_root, state=args.state, reason=args.reason)
        elif args.command == "release-retention":
            if not args.run_id or args.identity is None:
                raise ValueError("retention release requires --run-id and --identity")
            result = release_retention(args.project_root, args.task_id, args.run_root, run_id=args.run_id,
                                       expected_identity=args.identity, reason=args.reason,
                                       artifact_root=args.artifact_root, budget_seconds=args.budget_seconds)
        elif args.command == "retire-worktree":
            if args.worktree is None:
                raise ValueError("retire-worktree requires --worktree")
            result = retire_detached_worktree(args.project_root, args.worktree, discard_generated=args.discard_generated, apply=args.apply, budget_seconds=args.budget_seconds)
            print(json.dumps(result, sort_keys=True))
            return 2 if result.get("action") == "pending" else 0
        elif args.command == "audit-staged":
            result = audit_staged_files(args.project_root, max_bytes=args.max_bytes, allow_paths=args.allow_path, budget_seconds=args.budget_seconds)
            print(json.dumps(result, sort_keys=True))
            return 2 if result.get("status") != "clean" else 0
        else:
            result = checkpoint(args.project_root, args.task_id, artifact_root=args.artifact_root, phase=args.phase, current_run=args.current_run, obsolete_runs=args.obsolete_run, apply=args.apply, budget_seconds=args.budget_seconds, requested_only=args.requested_only)
            if args.phase == "start" and args.apply:
                result["cleanup_after_idle_seconds"] = STALE_SECONDS
        print(json.dumps(result, sort_keys=True))
        return 2 if result.get("requested_complete") is False or any(item.get("action") == "pending" for item in result.get("results", [])) else 0
    except (OSError, ValueError, KeyError) as error:
        print(json.dumps({"status": "error", "reason": str(error)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
