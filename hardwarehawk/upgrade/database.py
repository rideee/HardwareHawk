"""Benchmark / price database: bundled JSON + optional online refresh from GitHub."""

from __future__ import annotations

import json
import logging
import re
import urllib.request
from pathlib import Path

from .. import __version__
from ..paths import resource, user_data_dir

log = logging.getLogger(__name__)

DB_URL = "https://raw.githubusercontent.com/rideee/HardwareHawk/main/hardwarehawk/data/hardware_db.json"
CACHE_FILE = "hardware_db.json"

# Words that carry no model information in WMI device names.
_NOISE = re.compile(
    r"\(r\)|\(tm\)|®|™|\bnvidia\b|\bgeforce\b|\bamd\b|\bradeon\b(?!\s+graphics)|\bintel\b|\bcore\b|"
    r"\bprocessor\b|\bcpu\b|\b\d+ core\b|\bwith radeon graphics\b|\bw/ radeon.*$|\b\d+th gen\b|\bgen\b"
)
# Variant suffixes: "RTX 4070" must not match "RTX 4070 Ti", "RX 9070" must not match "RX 9070 XT".
_VARIANT_SUFFIX = r"(?!\s*(ti|super|xt|xtx|gre|x3d)\b)"


def normalize(name: str) -> str:
    text = re.sub(r"\(r\)|\(tm\)|®|™", " ", name.lower()).replace("-", " ").replace("_", " ")
    text = _NOISE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def _find(entries: list[dict], name: str, allow_f_suffix: bool) -> dict | None:
    """Return the entry whose longest match key appears in `name`."""
    target = normalize(name)
    best, best_len = None, 0
    for entry in entries:
        for key in entry.get("match", []):
            suffix = "f?" if allow_f_suffix else ""
            pattern = rf"(?<![a-z0-9]){re.escape(key)}{suffix}(?![a-z0-9]){_VARIANT_SUFFIX}"
            if re.search(pattern, target) and len(key) > best_len:
                best, best_len = entry, len(key)
    return best


class HardwareDatabase:
    def __init__(self, data: dict, source: str) -> None:
        self.data = data
        self.source = source  # "bundled" | "online"

    # -- properties -------------------------------------------------------
    @property
    def version(self) -> int:
        return int(self.data.get("version", 0))

    @property
    def updated(self) -> str:
        return str(self.data.get("updated", ""))

    @property
    def gpus(self) -> list[dict]:
        return self.data.get("gpus", [])

    @property
    def cpus(self) -> list[dict]:
        return self.data.get("cpus", [])

    @property
    def platforms(self) -> dict:
        return self.data.get("platforms", {})

    @property
    def memory_kits(self) -> dict:
        return self.data.get("memory_kits", {})

    def item(self, key: str) -> dict:
        return self.data.get(key, {})

    # -- matching ---------------------------------------------------------
    def match_gpu(self, name: str) -> dict | None:
        return _find(self.gpus, name, allow_f_suffix=False)

    def match_cpu(self, name: str) -> dict | None:
        return _find(self.cpus, name, allow_f_suffix=True)

    # -- loading ----------------------------------------------------------
    @staticmethod
    def _valid(data: dict) -> bool:
        return isinstance(data, dict) and isinstance(data.get("gpus"), list) and isinstance(data.get("cpus"), list)

    @classmethod
    def load(cls) -> "HardwareDatabase":
        """Load the newest of: bundled database, previously downloaded cache."""
        with open(resource("data", "hardware_db.json"), encoding="utf-8") as handle:
            bundled = cls(json.load(handle), "bundled")
        cache_path = user_data_dir() / CACHE_FILE
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if cls._valid(cached) and int(cached.get("version", 0)) > bundled.version:
                return cls(cached, "online")
        except (OSError, ValueError):
            pass
        return bundled


def fetch_online(current_version: int, timeout: float = 8.0) -> tuple[HardwareDatabase | None, str]:
    """Download the latest database from GitHub.

    Returns (database or None, status) where status is 'updated', 'current' or 'error'.
    Runs synchronously - call it from a worker thread.
    """
    request = urllib.request.Request(DB_URL, headers={"User-Agent": f"HardwareHawk/{__version__}"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception as error:  # noqa: BLE001 - network errors are expected and reported to the UI
        log.warning("Online database update failed: %s", error)
        return None, "error"
    if not HardwareDatabase._valid(data):
        return None, "error"
    if int(data.get("version", 0)) <= current_version:
        return None, "current"
    Path(user_data_dir() / CACHE_FILE).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return HardwareDatabase(data, "online"), "updated"
