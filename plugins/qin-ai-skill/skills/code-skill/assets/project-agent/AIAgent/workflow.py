"""Resolve a named step against trusted, versioned instructions."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STEPS = ("review", "verify")


def instructions(step: str, policy: str) -> str:
    if step not in STEPS or not policy.strip():
        raise ValueError("An agent step and policy are required.")
    parts = [(ROOT / name).read_text(encoding="utf-8").strip()
             for name in ("instructions.md", step + ".md")]
    if not all(parts):
        raise ValueError("Incomplete agent instructions.")
    return "\n\n".join([parts[0], policy, parts[1]])
