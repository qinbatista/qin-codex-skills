"""Shared process, Git and file operations that need different handling on Windows."""

import copy
import os
import subprocess
import sys
import time


def hidden_process_options(*, creationflags=0, startupinfo=None):
    """Keep Windows console children hidden; leave other platforms unchanged.

    Pass the result to subprocess.run or subprocess.Popen. Streams, timeouts,
    process ownership, and cancellation stay with the caller. GUI programs
    still require their own headless/background mode.
    """
    if sys.platform == "win32":
        incompatible = subprocess.CREATE_NEW_CONSOLE | subprocess.DETACHED_PROCESS
        if creationflags & incompatible:
            raise ValueError("Hidden processes cannot request a new or detached console")
        hidden_startup = copy.copy(startupinfo) if startupinfo is not None else subprocess.STARTUPINFO()
        hidden_startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        hidden_startup.wShowWindow = subprocess.SW_HIDE
        return {
            "creationflags": creationflags | subprocess.CREATE_NO_WINDOW,
            "startupinfo": hidden_startup,
        }
    return {}


def git_command(*arguments):
    """Build a Git command that also works past the 260-character Windows path limit."""
    options = ("-c", "core.longpaths=true") if sys.platform == "win32" else ()
    return ["git", *options, *arguments]


def replace_file(source, target, *, timeout=3):
    """Swap in a finished file. Windows refuses while another session briefly reads the target, so wait for it."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if sys.platform != "win32" or time.monotonic() >= deadline:
                raise
        time.sleep(0.02)
