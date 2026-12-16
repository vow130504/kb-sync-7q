"""Read numeric settings from environment variables.

An empty value (e.g. `ARTICLE_LIMIT=` in .env) means "use the default".
Values are read at call time, so they also pick up variables loaded from .env.
"""
import os


def env_int(name: str, default: int) -> int:
    value = os.getenv(name, "").strip()
    return int(value) if value else default


def env_float(name: str, default: float) -> float:
    value = os.getenv(name, "").strip()
    return float(value) if value else default
