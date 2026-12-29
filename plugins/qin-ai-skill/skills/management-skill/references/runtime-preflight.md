# Check and repair the execution environment

Before an operation depends on software, check the host, CPU architecture, actual executable, version and required capabilities in the process that will run it. Prefer the newest compatible stable version. Respect the receiving project's runtime, engine, SDK, container, package manager, version bounds and lockfiles. A new installation can coexist with a pinned project.

## Select Python before running Qin helpers

Run [skill_runtime.py](../scripts/skill_runtime.py) once per execution environment. It accepts a Python 3.9 launcher. Use `python3 -IB` on macOS/Linux or `py -3 -IB` on Windows. Use an available Python 3 launcher if that command is absent. Resolve the script from the installed Management Skill. Reuse the returned absolute executable with `-B` for the index, Workflow and Project Memory scripts. These scripts can need sibling imports, so isolate the selector itself with `-I`. Launch Python children with the selected interpreter's `sys.executable`.

```text
skill_runtime.py
skill_runtime.py --minimum 3.12 --before 3.15 --print-path
skill_runtime.py --python ABSOLUTE_VENV_PYTHON --require PIL.Image
skill_runtime.py --install --minimum 3.12 --before 3.15
```

The default checks installed interpreters, including managed uv versions and the Codex runtime, for stable Python 3.10+, TLS and SQLite. It needs no download. Use `--require` for trusted imports only. Use `--python` for a fixed project environment. The end of a version range is exclusive. Check exit status before using `--print-path`. A missing or broken runtime returns 2 and a reason. The AI index startup path also works directly on Python 3.9.

For an authorized installation or upgrade use `--install`. It asks uv for its newest compatible stable CPython build for this host, installs it in user scope without changing aliases and probes the result again. Check `update` separately. A valid fallback can remain available when installation fails. `QIN_SKILLS_OFFLINE=1` and `UV_OFFLINE=1` suppress downloads. For read-only work omit `--install`. Reselect after a change to the host, PATH, environment, version bounds or dependencies.

If Python itself is missing, use an existing trusted manager to install it before invoking the selector. For uv use `uv python install --no-bin 3` and `uv python find --managed-python 3`. If needed, install or update uv from its [official distribution](https://docs.astral.sh/uv/getting-started/installation/) using the host's supported user installation. Verify the local manager and catalog before choosing a release. Avoid relying on a Windows Store stub, a shell alias or a machine-specific interpreter path.

## Repair required software, packages and libraries

1. Resolve the exact dependency from the project manifest, lock, official tool distribution or verified package metadata. Check the real launch context, including GUI hosts and CI. Select a matching package for macOS, Linux or Windows and the native architecture. Check runtime ABI, OS support, permissions and available storage when relevant.
2. Reuse a working compatible installation. When a task needs a missing or incompatible dependency and installation is authorized, repair it in user or project scope. Choose the latest stable release satisfying the contract. Prefer a maintained native package or wheel. If the newest build lacks platform support, select the next compatible release and verify it. Keep other projects' versions working. Respect offline, no-update, read-only and managed-device restrictions.
3. Use the existing environment and lock-aware installer for project dependencies, such as frozen uv sync, npm ci, a frozen pnpm install or the project's native SDK restore. Inspect install scripts and preserve unrelated files. For an isolated Python tool, create a venv in its authorized owner. Use `uv pip install --python VENV_PYTHON REQUIREMENT` or `VENV_PYTHON -m pip install REQUIREMENT` with the reviewed distribution and constraints. Never infer a distribution solely from an import error. Use Workflow's [task Cache](../../workflow-skill/references/project-cache-artifact-policy.md) for disposable environments, downloads and probes.
4. Check the resolved binary again in a fresh process. Run the real import, CLI operation or smallest build that depends on it. Check native loading and dependency consistency when applicable. Retry the original failed step once the cause is corrected. Avoid repeating a failing command unchanged. If blocked, identify the exact dependency, attempted recovery and remaining limitation.

Use official or configured trusted sources. Preserve signature, checksum and TLS checks. Do not overwrite system Python, bypass externally managed installations, silently change lockfiles, elevate privileges or bulk-upgrade unrelated software. Record proven compatibility pitfalls and regression checks in the existing project index and memory.
