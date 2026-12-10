"""Runtime configuration. Everything has an offline default; no key is required."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = ROOT / "data" / "fixtures"
KNOWLEDGE_DIR = ROOT / "data" / "knowledge"


def db_path() -> str:
    return os.environ.get("FELLAH_DB_PATH", str(ROOT / "data" / "fellah.db"))


def llm_settings() -> dict:
    """Optional LLM provider. Only used when explicitly enabled AND a key is present."""
    provider = os.environ.get("FELLAH_LLM_PROVIDER", "").strip().lower()
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    enabled = provider == "anthropic" and bool(key)
    return {
        "enabled": enabled,
        "provider": "anthropic" if enabled else None,
        "model": os.environ.get("FELLAH_LLM_MODEL", "claude-opus-5-5"),
        "api_key": key if enabled else None,
        "timeout_s": float(os.environ.get("FELLAH_LLM_TIMEOUT_S", "20")),
    }
