"""Loads config.yaml, .env and prompt files. Paths are resolved relative to this folder."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")


@lru_cache(maxsize=1)
def _load_config_cached(mtime: float) -> dict:
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def config() -> dict:
    """Re-reads config.yaml whenever it changes on disk."""
    return _load_config_cached((ROOT / "config.yaml").stat().st_mtime)


def path(key: str) -> Path:
    p = ROOT / config()["paths"][key]
    p.mkdir(parents=True, exist_ok=True)
    return p


def prompt(name: str, **values: str) -> str:
    """Load prompts/<name>.md and fill {placeholders}. Unknown braces are left alone."""
    text = (path("prompts_dir") / f"{name}.md").read_text(encoding="utf-8")
    for k, v in values.items():
        text = text.replace("{" + k + "}", str(v))
    return text


def provider() -> str:
    return os.getenv("LLM_PROVIDER", "groq").strip().lower()


def model_names() -> tuple[str, str]:
    if provider() == "gemini":
        return (os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
                os.getenv("GEMINI_FAST_MODEL", "gemini-3.5-flash-lite"))
    return (os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            os.getenv("GROQ_FAST_MODEL", "openai/gpt-oss-20b"))
