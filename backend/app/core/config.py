"""Paths, environment and YAML configuration loading."""
from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
CONFIG_DIR = Path(os.getenv("DISCUTOX_CONFIG_DIR", ROOT_DIR / "config"))
PROMPTS_DIR = Path(os.getenv("DISCUTOX_PROMPTS_DIR", ROOT_DIR / "prompts"))
DATA_DIR = Path(os.getenv("DISCUTOX_DATA_DIR", ROOT_DIR / "data"))
FRONTEND_DIST = Path(os.getenv("DISCUTOX_FRONTEND_DIST", ROOT_DIR / "frontend" / "out"))
ENV_FILE = Path(os.getenv("DISCUTOX_ENV_FILE", ROOT_DIR / ".env"))

load_dotenv(ENV_FILE, override=False)

APP_NAME = "DISCUTOX"
APP_VERSION = "1.0.0"
USER_AGENT = f"DISCUTOX/{APP_VERSION} (+local research assistant; respects robots.txt)"


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def host() -> str:
    return env("DISCUTOX_HOST", "127.0.0.1")


def port() -> int:
    try:
        return int(env("DISCUTOX_PORT", "8765"))
    except ValueError:
        return 8765


@lru_cache(maxsize=None)
def load_yaml(name: str) -> dict[str, Any]:
    path = CONFIG_DIR / name
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def models_config() -> dict[str, Any]:
    return load_yaml("models.yaml")


def budgets_config() -> dict[str, Any]:
    return load_yaml("research_budgets.yaml")


def workflows_config() -> dict[str, Any]:
    return load_yaml("workflows.yaml")


def platforms_config() -> dict[str, Any]:
    return load_yaml("platforms.yaml")


# ---------------------------------------------------------------- API key ---

_KEY_RE = re.compile(r"^[A-Za-z0-9_\-]{20,200}$")


def get_api_key() -> str:
    return env("GEMINI_API_KEY") or env("GOOGLE_API_KEY")


def mask_key(key: str) -> str:
    if not key:
        return ""
    return f"{key[:4]}…{key[-4:]}" if len(key) > 10 else "••••"


def save_api_key(key: str | None) -> None:
    """Persist the key to the local .env file (never to the database or logs)."""
    if key is not None:
        key = key.strip()
        if not _KEY_RE.match(key):
            raise ValueError("That does not look like a Gemini API key.")
    lines: list[str] = []
    if ENV_FILE.exists():
        lines = [ln for ln in ENV_FILE.read_text(encoding="utf-8").splitlines()
                 if not ln.startswith("GEMINI_API_KEY=")]
    if key:
        lines.append(f"GEMINI_API_KEY={key}")
        os.environ["GEMINI_API_KEY"] = key
    else:
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("GOOGLE_API_KEY", None)
    ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
    ENV_FILE.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    try:
        os.chmod(ENV_FILE, 0o600)
    except OSError:
        pass
