"""Comparison ladders: the user's part among a few weaker and stronger models.

CPU / GPU rows come from the benchmark database with the estimated FPS in the user's
system (the other component stays the same). Memory has no gaming benchmarks, so its
ladder compares typical kits by bandwidth and first-word latency.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..hardware.models import SystemInfo
from .advisor import Analysis, combine
from .database import HardwareDatabase

WEAKER, STRONGER = 5, 5  # the user's part sits exactly in the middle


@dataclass
class LadderRow:
    name: str
    score: float  # gaming index (CPU/GPU) or an internal memory score
    fps: float | None = None
    diff: float | None = None  # vs the user's part
    price: float | None = None
    available: bool = False
    current: bool = False
    note: str = ""
    compatible: bool = False
    bandwidth: float = 0.0  # memory only (GB/s)
    latency: float = 0.0  # memory only (ns)
    new_platform: bool = False  # memory of another generation


def _price(entry: dict, currency: str) -> float | None:
    value = entry.get("price_pln" if currency == "PLN" else "price_usd")
    return float(value) if value and entry.get("available") else None


STRONGER_STEPS = (1.04, 1.10, 1.20, 1.35, 1.55)
WEAKER_STEPS = (0.93, 0.83, 0.72, 0.60, 0.48)


def _pick(candidates: list[LadderRow], target: float, used: set[str]) -> LadderRow | None:
    """Row closest to `target` score; among near-equal ones prefer a model that is still sold."""
    free = [r for r in candidates if r.name not in used]
    if not free:
        return None
    best = min(free, key=lambda r: abs(r.score - target))
    close = [r for r in free if abs(r.score - best.score) <= max(1.0, best.score * 0.03)]
    return max(close, key=lambda r: (r.available, -abs(r.score - target)))


def _window(rows: list[LadderRow], current: LadderRow) -> list[LadderRow]:
    """A few weaker and stronger rows spread around the current part, strongest first."""
    stronger_pool = [r for r in rows if r.score > current.score * 1.01]
    weaker_pool = [r for r in rows if r.score < current.score * 0.99]
    used: set[str] = set()
    stronger, weaker = [], []
    for step in STRONGER_STEPS[:STRONGER]:
        row = _pick(stronger_pool, current.score * step, used)
        if row:
            used.add(row.name)
            stronger.append(row)
    for step in WEAKER_STEPS[:WEAKER]:
        row = _pick(weaker_pool, current.score * step, used)
        if row:
            used.add(row.name)
            weaker.append(row)
    stronger.sort(key=lambda r: r.score, reverse=True)
    weaker.sort(key=lambda r: r.score, reverse=True)
    return stronger + [current] + weaker


def cpu_ladder(analysis: Analysis, db: HardwareDatabase) -> list[LadderRow]:
    factor = analysis.cpu_cap / analysis.cpu_index if analysis.cpu_index else 2.3
    current_name = (analysis.cpu_entry or {}).get("name", analysis.cpu_name)
    rows, seen = [], {current_name}
    for entry in db.cpus:
        if entry["name"] in seen:
            continue
        seen.add(entry["name"])
        fps = combine(analysis.gpu_cap, factor * entry["index"])
        rows.append(LadderRow(
            entry["name"], entry["index"], fps, entry["index"] / analysis.cpu_index - 1, _price(entry, analysis.currency),
            bool(entry.get("available")), note=entry.get("socket", ""),
            compatible=bool(entry.get("socket")) and entry.get("socket") == analysis.cpu_socket,
        ))
    current = LadderRow(current_name, analysis.cpu_index, analysis.fps, 0.0, current=True, note=analysis.cpu_socket)
    return _window(rows, current)


def gpu_ladder(analysis: Analysis, db: HardwareDatabase) -> list[LadderRow]:
    factor = analysis.gpu_cap / analysis.gpu_index if analysis.gpu_index else 1.6
    current_name = (analysis.gpu_entry or {}).get("name", analysis.gpu_name)
    current_is_igpu = "igpu" in current_name.lower()
    rows, seen = [], {current_name}
    for entry in db.gpus:
        if entry["name"] in seen or ("igpu" in entry["name"].lower() and not current_is_igpu):
            continue
        seen.add(entry["name"])
        fps = combine(factor * entry["index"], analysis.cpu_cap)
        vram = entry.get("vram_gb")
        rows.append(LadderRow(entry["name"], entry["index"], fps, entry["index"] / analysis.gpu_index - 1, _price(entry, analysis.currency),
                              bool(entry.get("available")), note=f"{vram} GB" if vram else ""))
    vram = round(analysis.gpu_vram_gb)
    current = LadderRow(current_name, analysis.gpu_index, analysis.fps, 0.0, current=True, note=f"{vram} GB" if vram else "")
    return _window(rows, current)


# Typical retail kits per generation: (MT/s, CAS latency)
MEMORY_KITS = {
    "DDR3": [(1333, 9), (1600, 11), (1866, 10), (2133, 11), (2400, 11)],
    "DDR4": [(2133, 15), (2400, 17), (2666, 19), (3000, 16), (3200, 16), (3600, 18), (3600, 16), (3600, 14), (4000, 18)],
    "DDR5": [(4800, 40), (5200, 40), (5600, 36), (6000, 36), (6000, 30), (6400, 32), (7200, 34), (8000, 38)],
}
JEDEC_CL = {"DDR3": 11, "DDR4": 15, "DDR5": 40}
NEXT_GEN = {"DDR3": "DDR5", "DDR4": "DDR5"}


def _memory_row(kind: str, speed: int, cl: float, channels: int, **extra) -> LadderRow:
    bandwidth = speed * 8 * channels / 1000
    latency = cl * 2000 / speed
    return LadderRow(f"{kind}-{speed} CL{cl:g}", bandwidth ** 0.5 / latency, bandwidth=bandwidth, latency=latency, **extra)


def ram_ladder(info: SystemInfo, cpuz_reading: dict | None, db: HardwareDatabase, currency: str) -> list[LadderRow]:
    kind = info.ram.memory_type if info.ram.memory_type in MEMORY_KITS else "DDR4"
    channels = max(1, info.details.get("channels", 0) or (2 if len(info.ram.modules) >= 2 else 1))
    speed = info.ram.configured_mhz or MEMORY_KITS[kind][0][0]
    exact = (cpuz_reading or {}).get("memory", {}).get("CAS# latency (CL)")
    part = next((m.get("part_timings", {}).get("cl") for m in info.details.get("modules", []) if m.get("part_timings")), None)
    try:
        cl = float(exact) if exact else float(part or JEDEC_CL.get(kind, 16))
    except ValueError:
        cl = float(part or JEDEC_CL.get(kind, 16))
    current = _memory_row(kind, speed, cl, channels, current=True)

    kit_prices = {}
    for kit_kind, kit in db.memory_kits.items():
        label = kit.get("label", "")
        for kit_speed, kit_cl in MEMORY_KITS.get(kit_kind, []):
            if f"{kit_speed}" in label and f"CL{kit_cl}" in label:
                kit_prices[(kit_kind, kit_speed, kit_cl)] = kit.get("price_pln" if currency == "PLN" else "price_usd")
    rows = []
    for kit_kind in [kind] + ([NEXT_GEN[kind]] if kind in NEXT_GEN else []):
        for kit_speed, kit_cl in MEMORY_KITS[kit_kind]:
            if kit_kind == kind and kit_speed == speed and abs(kit_cl - cl) < 0.5:
                continue
            row = _memory_row(kit_kind, kit_speed, kit_cl, max(2, channels), new_platform=kit_kind != kind,
                              price=kit_prices.get((kit_kind, kit_speed, kit_cl)))
            row.diff = row.score / current.score - 1
            rows.append(row)
    return _window(rows, current)
