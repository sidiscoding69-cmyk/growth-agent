"""Load default prompt templates from disk."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

DEFAULTS_DIR = Path(__file__).resolve().parent / "defaults"


@lru_cache(maxsize=32)
def load_default_prompt(name: str) -> str:
    path = DEFAULTS_DIR / f"{name}.txt"
    if not path.exists():
        raise FileNotFoundError(f"Missing default prompt: {path}")
    return path.read_text(encoding="utf-8").strip()
