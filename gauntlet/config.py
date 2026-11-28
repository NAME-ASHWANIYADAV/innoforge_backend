"""Typed loaders for the config/ YAML files. All thresholds and model ids come from
here — NEVER hardcode a threshold or a model string in a stage module."""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path
from typing import Any

import yaml


def _find_root() -> Path:
    """Repo root resolution, robust to editable vs site-packages installs:
    1. GAUNTLET_ROOT env var, 2. walk up from CWD to a dir holding config/thresholds.yaml,
    3. the package's parent (editable checkout)."""
    env = os.environ.get("GAUNTLET_ROOT")
    if env:
        return Path(env).resolve()
    cur = Path.cwd().resolve()
    for cand in (cur, *cur.parents):
        if (cand / "config" / "thresholds.yaml").is_file():
            return cand
    return Path(__file__).resolve().parent.parent


ROOT = _find_root()
CONFIG_DIR = ROOT / "config"


def _load(name: str) -> dict[str, Any]:
    path = CONFIG_DIR / name
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise TypeError(f"{path} must contain a mapping at top level")
    return data


@cache
def thresholds() -> dict[str, Any]:
    return _load("thresholds.yaml")


@cache
def features() -> dict[str, Any]:
    return _load("features.yaml")


@cache
def models() -> dict[str, Any]:
    return _load("models.yaml")


@cache
def calibration() -> dict[str, Any]:
    return _load("calibration.yaml")


def tier2_enabled(flag: str) -> bool:
    return bool(features().get("tier2", {}).get(flag, False))


def clear_cache() -> None:
    """Tests use this after monkeypatching config files."""
    thresholds.cache_clear()
    features.cache_clear()
    models.cache_clear()
    calibration.cache_clear()
