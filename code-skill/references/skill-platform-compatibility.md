# Skill Runtime Portability

For scripts, tests, and background commands, use portable host APIs and keep execution invisible. Preserve working Windows, macOS, and Linux branches when platform behavior differs; do not replace them with a one-platform shortcut. Project code follows its declared runtime and supported platforms, including fixed containers or managed runtimes.

- Prefer one Python entry point over new shell/PowerShell wrappers. Preserve necessary existing platform implementations. Declare supported platforms and fail clearly on unsupported ones.
- Use `pathlib` and environment/config discovery; keep local machine paths out of source. Apply the [project Cache artifact policy](../../workflow-skill/references/project-cache-artifact-policy.md) before task-support writes. Use `tempfile` only with `dir` inside the resolved project Cache task owner, bind child temporary/output/cache paths before launch, and suppress project-local bytecode/test caches. Native project runtime/asset owners keep their required boundaries.
- Resolve external tools through PATH-aware discovery before launching. Use `sys.executable` for child Python and subprocess argument arrays instead of `shell=True`.
- Guard OS-specific imports, APIs, and subprocess options such as `fcntl`, `msvcrt`, `os.killpg`, `os.startfile`, `start_new_session`, and Windows `creationflags`.
- Windows limits ordinary paths to 260 characters, and a registered Cache run adds 69 to the project path. Build Git commands with `git_command()` from `hidden_process.py`, which enables long paths. Put `--` after a revision range so Git never tests it as a filename. A child working directory cannot exceed the limit, so keep nested projects shallow.
- Compare measured waits with a controlled clock. Windows timers can advance in steps of about 16 ms.
- A wrapper forwards arguments and exit status; it does not duplicate business logic.

## Quiet execution

- Use the current non-interactive tool session and capture output/errors there or in task-owned logs. For browser-based tests, read and apply [Workflow's browser testing policy](../../workflow-skill/SKILL.md#browser-testing). Do not open or activate a separate visible browser merely to show results unless the user explicitly asks to show it. Do not change OS-wide settings or hide/close unrelated windows.
- Image generation follows [the image workflow](../../workflow-skill/references/image-generation.md), including its required built-in browser entry and per-job account and tab closure. A CLI/API preference for quiet execution does not authorize a different image provider.
- Apply `code-skill/scripts/hidden_process.py`'s `hidden_process_options()` to every maintained Skill `subprocess.run`/`Popen` launch, including nested helpers and tests. Project code uses the same guarded policy in its own process owner, without depending on an installed Skill path. Keep the caller's streams, arguments, environment, exit status, timeout, and cancellation behavior. Hidden execution must still report failures.
- On Windows, the helper combines `CREATE_NO_WINDOW` with a copied `STARTUPINFO` using `STARTF_USESHOWWINDOW` and `SW_HIDE`. It preserves compatible flags and standard handles, and rejects `CREATE_NEW_CONSOLE` and `DETACHED_PROCESS`, which disable that guarantee. It passes no Windows options on macOS/Linux.
- Console hiding does not make GUI applications headless. Use the application's native background/headless/export mode for browser checks, document rendering, and similar work; disable automatic preview opening. Prefer a CLI/API when an application cannot run invisibly, and report an unverified GUI boundary rather than opening a window.

For example, after importing the shared helper:

```python
result = subprocess.run([sys.executable, "worker.py"], capture_output=True, text=True, timeout=30, check=True, shell=False, **hidden_process_options())
```

## Focused checks

Run the focused platform check during the task when runtime code changes. From the Skills root, the command is:

```text
python3 code-skill/scripts/skill_platform_check.py check --skills-root . --baseline code-skill/assets/skill-platform-baseline.json
```

### Check a new Skill

For a Skill in any other pack or project, pass the folder that contains it and omit the baseline so every finding fails:

```text
python3 code-skill/scripts/skill_platform_check.py check --skills-root PATH/TO/skills
```

`SPG007` means the Skill names one agent's folder or variable and never says what the other agents use. `SPG008` means a shell script has no Python entry or matching `.sh`/`.ps1` script. Fix the Skill. Keep a baseline only for reviewed findings on a platform the user chose. The check cannot read intent, so also follow [the writing rule](skill-host-switch.md#write-skills-and-rules-for-every-platform).

On Windows use `py -3` instead of `python3` in the existing tool session; use `python` only when it resolves to the intended Python 3 environment. Child Python processes use `sys.executable`. Test the changed native branch when available and distinguish runtime evidence from simulated/static checks. Checker success alone does not prove execution or window suppression on every platform.
