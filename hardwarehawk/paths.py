"""Filesystem helpers that work both from source and from a frozen (PyInstaller) build."""

import os
import sys
from pathlib import Path


def resource_root() -> Path:
    """Return the directory that contains the `hardwarehawk` package resources."""
    frozen_base = getattr(sys, "_MEIPASS", None)
    if frozen_base:
        return Path(frozen_base)
    return Path(__file__).resolve().parent.parent


def resource(*parts: str) -> Path:
    """Build a path to a bundled resource file."""
    return resource_root().joinpath("hardwarehawk", *parts)


def user_data_dir() -> Path:
    """Per-user writable directory (%APPDATA%/HardwareHawk) for cache and logs."""
    root = Path(os.environ.get("APPDATA", str(Path.home()))) / "HardwareHawk"
    root.mkdir(parents=True, exist_ok=True)
    return root
