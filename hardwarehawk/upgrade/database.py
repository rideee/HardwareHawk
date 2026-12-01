"""Benchmark / price database.

The database is built locally by `builder.build_database()` from web sources and
stored in %APPDATA%/HardwareHawk/hardware_db.json. When it does not exist yet (first
start, offline) the bundled seed catalog is used instead.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re

from ..paths import resource, user_data_dir

log = logging.getLogger(__name__)

LOCAL_FILE = "hardware_db.json"
SCHEMA_VERSION = 2

# Words that carry no model information in device / product names.
_NOISE = re.compile(
    r"\bnvidia\b|\bgeforce\b|\bamd\b|\bradeon\b(?!\s+graphics)|\bintel\b|\bcore\b|"
    r"\bprocessor\b|\bcpu\b|\b\d+ core\b|\bwith radeon graphics\b|\bw/ radeon.*$|\b\d+th gen\b|\bgen\b"
)
# Variant suffixes: "RTX 4070" must not match "RTX 4070 Ti", "265K" must not match "265K Plus".
_VARIANT_SUFFIX = r"(?!\s*(ti|super|xt|xtx|gre|x3d|x3d2|plus)\b)"
_VRAM_TOKEN = re.compile(r"\b(\d{1,2})\s?gb\b")


def normalize(name: str) -> str:
    text = re.sub(r"\(r\)|\(tm\)|®|™", " ", name.lower()).replace("-", " ").replace("_", " ")
    text = _NOISE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def gpu_key(name: str) -> str:
    """'GeForce RTX 5060 Ti 16GB' -> 'rtx 5060 ti' (memory size is handled separately)."""
    return re.sub(r"\s+", " ", _VRAM_TOKEN.sub(" ", normalize(name))).strip()


def cpu_key(name: str) -> str:
    """'Ryzen 7 9800X3D' -> '9800x3d', 'Core i5-14600K' -> '14600k', 'Core Ultra 7 270K Plus' -> 'ultra 7 270k plus'."""
    text = normalize(name)
    if text.startswith("ultra "):
        return text
    text = re.sub(r"^(ryzen( threadripper)?|athlon)\s+(\d\s+)?(pro\s+)?", "", text)
    text = re.sub(r"^i[3579]\s+", "", text)
    return text.strip()


def vram_from_name(name: str) -> int | None:
    match = _VRAM_TOKEN.search(name.lower())
    return int(match.group(1)) if match else None


def key_matches(key: str, target_normalized: str, allow_f_suffix: bool = False) -> bool:
    suffix = "f?" if allow_f_suffix else ""
    pattern = rf"(?<![a-z0-9]){re.escape(key)}{suffix}(?![a-z0-9]){_VARIANT_SUFFIX}"
    return re.search(pattern, target_normalized) is not None


def _find(entries: list[dict], name: str, allow_f_suffix: bool, vram_gb: float | None = None) -> dict | None:
    """Entry with the longest matching key; ties (e.g. 8 GB vs 16 GB variants) resolved by VRAM."""
    target = normalize(name)
    candidates: list[tuple[int, dict]] = []
    for entry in entries:
        for key in entry.get("match", []):
            if key and key_matches(key, target, allow_f_suffix):
                candidates.append((len(key), entry))
    if not candidates:
        return None
    best_len = max(length for length, _ in candidates)
    best = [entry for length, entry in candidates if length == best_len]
    if len(best) > 1 and vram_gb:
        best.sort(key=lambda e: abs((e.get("vram_gb") or 0) - vram_gb))
    return best[0]


class HardwareDatabase:
    def __init__(self, data: dict) -> None:
        self.data = data

    # -- metadata -----------------------------------------------------------
    @property
    def origin(self) -> str:
        """'web' when built from internet sources, 'seed' for the bundled catalog."""
        return str(self.data.get("origin", "seed"))

    @property
    def built_at(self) -> str:
        return str(self.data.get("built_at", ""))

    @property
    def built_date(self) -> str:
        return self.built_at[:10]

    @property
    def sources(self) -> list[dict]:
        return self.data.get("sources", [])

    @property
    def model(self) -> dict:
        return self.data.get("model", {})

    def age_days(self) -> float:
        try:
            return (dt.datetime.now() - dt.datetime.fromisoformat(self.built_at)).total_seconds() / 86400
        except ValueError:
            return 9999.0

    # -- tables -------------------------------------------------------------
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

    def gpu_by_name(self, name: str) -> dict | None:
        return next((g for g in self.gpus if g["name"] == name), None)

    def cpu_by_name(self, name: str) -> dict | None:
        return next((c for c in self.cpus if c["name"] == name), None)

    # -- matching -----------------------------------------------------------
    def match_gpu(self, name: str, vram_gb: float | None = None) -> dict | None:
        return _find(self.gpus, name, allow_f_suffix=False, vram_gb=vram_gb)

    def match_cpu(self, name: str) -> dict | None:
        return _find(self.cpus, name, allow_f_suffix=True)

    # -- loading / saving ---------------------------------------------------
    @staticmethod
    def valid(data: dict) -> bool:
        return isinstance(data, dict) and isinstance(data.get("gpus"), list) and isinstance(data.get("cpus"), list)

    @staticmethod
    def load_seed() -> dict:
        with open(resource("data", "seed_catalog.json"), encoding="utf-8") as handle:
            return json.load(handle)

    @classmethod
    def load(cls) -> "HardwareDatabase":
        """Locally built database if present, otherwise the bundled seed catalog."""
        try:
            local = json.loads((user_data_dir() / LOCAL_FILE).read_text(encoding="utf-8"))
            if cls.valid(local) and local.get("schema") == SCHEMA_VERSION:
                return cls(local)
        except (OSError, ValueError):
            pass
        return cls(cls.load_seed())

    def save(self) -> None:
        (user_data_dir() / LOCAL_FILE).write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
