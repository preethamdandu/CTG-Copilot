"""Load config.yaml from the repository root."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

def repo_root() -> Path:
    """Return the repository root (the directory that contains config.yaml)."""
    return Path(__file__).resolve().parents[1]


def load_config(path: Path | None = None) -> dict[str, Any]:
    """Load the project config.

    Parameters
    ----------
    path:
        Optional path to a YAML file. Defaults to ``config.yaml`` at the repo root.
    """
    config_path = path if path is not None else repo_root() / "config.yaml"
    with config_path.open() as handle:
        loaded = yaml.safe_load(handle)
    if not isinstance(loaded, dict):
        raise ValueError(f"{config_path} must contain a YAML mapping")
    return loaded
