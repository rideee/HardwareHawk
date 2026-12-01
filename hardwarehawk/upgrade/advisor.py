"""Gaming performance model and upgrade recommendations.

The model is intentionally simple and transparent:

* A GPU can render `GPU_K * index / pixel_factor` frames per second
  (index is relative to an RTX 4090 at 1440p).
* A CPU can prepare `CPU_K * index` frames per second
  (index is relative to a Ryzen 7 9800X3D), reduced by memory limitations.
* The achievable frame rate is a soft minimum of both limits.

The constants are calibrated against public benchmark averages for demanding
AAA games at high settings, so absolute FPS values are estimates - the relative
gains between components are what matters for upgrade decisions.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from .. import formatting as fmt
from ..hardware.models import SystemInfo
from ..i18n import tr
from .database import HardwareDatabase

GPU_K = 180.0  # FPS of an index-100 GPU at 2560x1440 in demanding titles
CPU_K = 2.2  # FPS per CPU index point
SOFT_MIN_POWER = 4.0
REFERENCE_PIXELS = 2560 * 1440
SCORE_TARGET_FPS = 120.0

RESOLUTIONS = [
    ("1080p", 1920, 1080),
    ("1440p", 2560, 1440),
    ("UWQHD", 3440, 1440),
    ("4K", 3840, 2160),
]

PRIORITY_ORDER = {"high": 0, "free": 1, "medium": 2, "low": 3, "ok": 4}


@dataclass
class UpgradeOption:
    name: str
    gain: float
    price: float
    fps: float
    note: str = ""
    recommended: bool = False

    @property
    def value(self) -> float:
        """FPS gain per currency unit with a mild penalty for expensive parts.

        The exponent > 1 reflects diminishing returns of halo products, so a
        flagship is only "best value" when its gain is far ahead of cheaper cards.
        """
        return self.gain / self.price ** 1.25 if self.price else 0.0


@dataclass
class Suggestion:
    key: str
    category: str  # gpu | cpu | ram | storage | display | tip
    priority: str  # high | free | medium | low | ok
    title: str
    body: str
    current: str = ""
    proposed: str = ""
    gain: float | None = None
    gain_text: str = ""
    cost_min: float | None = None
    cost_max: float | None = None
    search_query: str = ""
    benchmark_query: str = ""
    options: list[UpgradeOption] = field(default_factory=list)


@dataclass
class Analysis:
    width: int
    height: int
    refresh: int
    cpu_name: str
    gpu_name: str
    cpu_index: float
    gpu_index: float
    cpu_known: bool
    gpu_known: bool
    cpu_socket: str
    gpu_cap: float
    cpu_cap: float
    fps: float
    fps_by_resolution: list[tuple[str, int, int, float]]
    bottleneck: str  # gpu | cpu | balanced
    score: int
    currency: str
    db_version: int
    db_updated: str
    suggestions: list[Suggestion] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Performance model
# ---------------------------------------------------------------------------
def pixel_factor(width: int, height: int) -> float:
    return max(0.2, (width * height / REFERENCE_PIXELS) ** 0.85)


def gpu_fps_cap(index: float, width: int, height: int) -> float:
    return GPU_K * index / 100.0 / pixel_factor(width, height)


def cpu_fps_cap(index: float, memory_factor: float = 1.0) -> float:
    return CPU_K * index * memory_factor


def combine(gpu_cap: float, cpu_cap: float) -> float:
    """Soft minimum: the slower component dominates, the faster one still matters a bit."""
    gpu_cap, cpu_cap = max(gpu_cap, 0.1), max(cpu_cap, 0.1)
    return (gpu_cap ** -SOFT_MIN_POWER + cpu_cap ** -SOFT_MIN_POWER) ** (-1.0 / SOFT_MIN_POWER)


def memory_factor(info: SystemInfo) -> float:
    gb = fmt.gib(info.ram.installed_bytes or info.ram.usable_bytes)
    factor = 1.0
    if gb < 7.5:
        factor *= 0.65
    elif gb < 15:
        factor *= 0.85
    if info.ram.channel_mode == "single":
        factor *= 0.85
    return factor


def _socket_family(text: str) -> str:
    upper = text.upper()
    for family in ("AM5", "AM4", "1851", "1700", "1200", "1151", "1150"):
        if family in upper:
            return family if family.startswith("AM") else f"LGA{family}"
    return ""


def _estimate_cpu_index(info: SystemInfo) -> float:
    """Rough fallback for CPUs missing from the database."""
    threads, clock = info.cpu.threads or 4, info.cpu.base_clock_mhz or 3000
    return max(15.0, min(70.0, 18 + threads * 1.6 + (clock - 2500) / 120))


def _estimate_gpu_index(info: SystemInfo) -> float:
    gpu = info.primary_gpu
    if gpu.integrated:
        return 3.0
    return max(4.0, min(40.0, fmt.gib(gpu.vram_bytes) * 2.5))


# ---------------------------------------------------------------------------
# Advisor
# ---------------------------------------------------------------------------
class UpgradeAdvisor:
    def __init__(self, info: SystemInfo, db: HardwareDatabase, currency: str) -> None:
        self.info = info
        self.db = db
        self.currency = currency
        self.display = info.primary_display
        self.width = self.display.width or 1920
        self.height = self.display.height or 1080

        gpu = info.primary_gpu
        self.gpu_entry = db.match_gpu(gpu.name)
        self.cpu_entry = db.match_cpu(info.cpu.name)
        self.gpu_index = float(self.gpu_entry["index"]) if self.gpu_entry else _estimate_gpu_index(info)
        self.cpu_index = float(self.cpu_entry["index"]) if self.cpu_entry else _estimate_cpu_index(info)
        if "laptop" in gpu.name.lower() and self.gpu_entry:
            self.gpu_index *= 0.75  # mobile GPUs run at much lower power limits
        self.mem_factor = memory_factor(info)
        self.socket = (self.cpu_entry or {}).get("socket") or _socket_family(info.cpu.socket)

        self.gpu_cap = gpu_fps_cap(self.gpu_index, self.width, self.height)
        self.cpu_cap = cpu_fps_cap(self.cpu_index, self.mem_factor)
        self.fps = combine(self.gpu_cap, self.cpu_cap)

    # -- helpers ------------------------------------------------------------
    def price(self, entry: dict) -> float:
        return float(entry.get("price_pln" if self.currency == "PLN" else "price_usd") or 0)

    def _gain_with(self, gpu_index: float | None = None, cpu_index: float | None = None, mem: float | None = None) -> tuple[float, float]:
        g = gpu_fps_cap(gpu_index if gpu_index is not None else self.gpu_index, self.width, self.height)
        c = cpu_fps_cap(cpu_index if cpu_index is not None else self.cpu_index, mem if mem is not None else self.mem_factor)
        fps = combine(g, c)
        return fps / self.fps - 1.0, fps

    def _res(self) -> str:
        return fmt.resolution(self.width, self.height)

    @staticmethod
    def _pick(options: list[UpgradeOption], min_gain: float) -> list[UpgradeOption]:
        """Mark the best value option (with a meaningful gain) and keep a short list."""
        if not options:
            return []
        worthy = [o for o in options if o.gain >= min_gain] or [max(options, key=lambda o: o.gain)]
        best = max(worthy, key=lambda o: o.value)
        best.recommended = True
        by_value = sorted(options, key=lambda o: o.value, reverse=True)
        chosen = {id(best): best}
        for option in by_value:
            if len(chosen) >= 4:
                break
            chosen.setdefault(id(option), option)
        top = max(options, key=lambda o: o.gain)
        chosen.setdefault(id(top), top)
        return sorted(chosen.values(), key=lambda o: o.price)

    # -- analysis -----------------------------------------------------------
    def analyse(self) -> Analysis:
        ratio = self.gpu_cap / self.cpu_cap
        bottleneck = "gpu" if ratio < 0.85 else "cpu" if ratio > 1.18 else "balanced"
        by_res = []
        for label, w, h in RESOLUTIONS:
            by_res.append((label, w, h, combine(gpu_fps_cap(self.gpu_index, w, h), self.cpu_cap)))
        if not any(w == self.width and h == self.height for _, w, h in RESOLUTIONS):
            by_res.append((tr("perf.native"), self.width, self.height, self.fps))
            by_res.sort(key=lambda r: r[1] * r[2])

        suggestions: list[Suggestion] = []
        for builder in (self._gpu, self._cpu, self._ram, self._storage, self._display, self._driver):
            suggestions.extend(builder(bottleneck))
        suggestions.sort(key=lambda s: (PRIORITY_ORDER.get(s.priority, 9), -(s.gain or 0)))

        return Analysis(
            width=self.width,
            height=self.height,
            refresh=self.display.refresh_hz,
            cpu_name=(self.cpu_entry or {}).get("name") or self.info.cpu.name,
            gpu_name=(self.gpu_entry or {}).get("name") or self.info.primary_gpu.name,
            cpu_index=self.cpu_index,
            gpu_index=self.gpu_index,
            cpu_known=self.cpu_entry is not None,
            gpu_known=self.gpu_entry is not None,
            cpu_socket=self.socket,
            gpu_cap=self.gpu_cap,
            cpu_cap=self.cpu_cap,
            fps=self.fps,
            fps_by_resolution=by_res,
            bottleneck=bottleneck,
            score=int(min(100, round(self.fps / SCORE_TARGET_FPS * 100))),
            currency=self.currency,
            db_version=self.db.version,
            db_updated=self.db.updated,
            suggestions=suggestions,
        )

    # -- GPU ----------------------------------------------------------------
    def _gpu(self, bottleneck: str) -> list[Suggestion]:
        current_name = (self.gpu_entry or {}).get("name") or self.info.primary_gpu.name
        options = []
        for entry in self.db.gpus:
            price = self.price(entry)
            if not entry.get("available") or price <= 0 or entry["index"] < self.gpu_index * 1.15:
                continue
            gain, fps = self._gain_with(gpu_index=float(entry["index"]))
            if gain >= 0.10:
                options.append(
                    UpgradeOption(entry["name"], gain, price, fps, tr("sg.gpu.option_note", vram=entry.get("vram_gb", "?"), psu=entry.get("psu_w", "?")))
                )
        chosen = self._pick(options, min_gain=0.25)
        if not chosen:
            return [Suggestion("gpu_ok", "gpu", "ok", tr("sg.gpu.ok.title"), tr("sg.gpu.ok.body", gpu=current_name), current=current_name)]

        best = next(o for o in chosen if o.recommended)
        entry = next(e for e in self.db.gpus if e["name"] == best.name)
        priority = "high" if best.gain >= 0.4 and bottleneck != "cpu" else "medium" if best.gain >= 0.2 else "low"
        body = tr("sg.gpu.body", res=self._res(), fps=round(self.fps), new_fps=round(best.fps), gpu=best.name, psu=entry.get("psu_w", 650))
        if bottleneck == "cpu":
            body += " " + tr("sg.gpu.cpu_limited")
        vram_gb = fmt.gib(self.info.primary_gpu.vram_bytes)
        if 0 < vram_gb < 7.5 and self.width * self.height >= 2560 * 1440:
            body += " " + tr("sg.gpu.vram_low", vram=round(vram_gb))
        return [
            Suggestion(
                "gpu_upgrade", "gpu", priority, tr("sg.gpu.title"), body,
                current=current_name, proposed=best.name, gain=best.gain,
                gain_text=tr("sg.gain_fps", gain=fmt.percent(best.gain)),
                cost_min=min(o.price for o in chosen), cost_max=max(o.price for o in chosen),
                search_query=best.name, benchmark_query=f"{current_name} vs {best.name}", options=chosen,
            )
        ]

    # -- CPU ----------------------------------------------------------------
    def _cpu(self, bottleneck: str) -> list[Suggestion]:
        current_name = (self.cpu_entry or {}).get("name") or self.info.cpu.name
        results: list[Suggestion] = []

        # 1) Drop-in upgrade on the same socket.
        same_socket = []
        for entry in self.db.cpus:
            price = self.price(entry)
            if entry.get("available") and price > 0 and entry.get("socket") == self.socket and entry["index"] >= self.cpu_index * 1.08:
                gain, fps = self._gain_with(cpu_index=float(entry["index"]))
                if gain >= 0.05:
                    same_socket.append(UpgradeOption(entry["name"], gain, price, fps, tr("sg.cpu.dropin_note", socket=self.socket)))
        chosen = self._pick(same_socket, min_gain=0.10)
        if chosen:
            best = next(o for o in chosen if o.recommended)
            priority = "high" if best.gain >= 0.25 else "medium" if best.gain >= 0.10 else "low"
            results.append(
                Suggestion(
                    "cpu_dropin", "cpu", priority, tr("sg.cpu.dropin.title"),
                    tr("sg.cpu.dropin.body", socket=self.socket, cpu=best.name, fps=round(self.fps), new_fps=round(best.fps)),
                    current=current_name, proposed=best.name, gain=best.gain,
                    gain_text=tr("sg.gain_fps", gain=fmt.percent(best.gain)),
                    cost_min=min(o.price for o in chosen), cost_max=max(o.price for o in chosen),
                    search_query=best.name, benchmark_query=f"{current_name} vs {best.name} gaming", options=chosen,
                )
            )

        # 2) New platform (CPU + motherboard + memory if the type changes).
        platform_opts = []
        current_mem = self.info.ram.memory_type or "DDR4"
        for entry in self.db.cpus:
            platform = self.db.platforms.get(entry.get("socket", ""))
            price = self.price(entry)
            if not platform or not entry.get("available") or price <= 0 or entry.get("socket") == self.socket:
                continue
            if entry["index"] < self.cpu_index * 1.12:
                continue
            board = float(platform.get("board_pln" if self.currency == "PLN" else "board_usd", 0))
            needs_ram = platform.get("memory", "DDR5") not in current_mem
            kit = self.db.memory_kits.get(platform.get("memory", "DDR5"), {})
            ram_cost = self.price(kit) if needs_ram else 0.0
            gain, fps = self._gain_with(cpu_index=float(entry["index"]), mem=1.0)
            if gain >= 0.08:
                note = tr("sg.cpu.platform_note", platform=platform.get("label", entry["socket"]))
                if needs_ram:
                    note += " + " + kit.get("label", "DDR5")
                platform_opts.append(UpgradeOption(entry["name"], gain, price + board + ram_cost, fps, note))
        chosen = self._pick(platform_opts, min_gain=0.15)
        if chosen:
            best = next(o for o in chosen if o.recommended)
            better_dropin = results and results[0].gain is not None and results[0].gain >= best.gain * 0.85
            priority = "low" if better_dropin else "high" if best.gain >= 0.35 else "medium" if best.gain >= 0.15 else "low"
            results.append(
                Suggestion(
                    "cpu_platform", "cpu", priority, tr("sg.cpu.platform.title"),
                    tr("sg.cpu.platform.body", cpu=best.name, fps=round(self.fps), new_fps=round(best.fps)),
                    current=f"{current_name} ({self.socket or '?'})", proposed=best.name, gain=best.gain,
                    gain_text=tr("sg.gain_fps", gain=fmt.percent(best.gain)),
                    cost_min=min(o.price for o in chosen), cost_max=max(o.price for o in chosen),
                    search_query=best.name, benchmark_query=f"{current_name} vs {best.name} gaming", options=chosen,
                )
            )

        if not results:
            reason = tr("sg.cpu.ok.gpu_bound") if bottleneck == "gpu" else ""
            results.append(Suggestion("cpu_ok", "cpu", "ok", tr("sg.cpu.ok.title"), tr("sg.cpu.ok.body", cpu=current_name) + (" " + reason if reason else ""), current=current_name))
        return results

    # -- Memory ---------------------------------------------------------------
    def _ram(self, bottleneck: str) -> list[Suggestion]:
        ram = self.info.ram
        gb = fmt.gib(ram.installed_bytes or ram.usable_bytes)
        mem_type = ram.memory_type if ram.memory_type in self.db.memory_kits else ""
        kit = self.db.memory_kits.get(mem_type, {})
        kit_price = self.price(kit) if kit else None
        current = f"{gb:.0f} GB {ram.memory_type} {ram.configured_mhz} MT/s".strip()
        results: list[Suggestion] = []

        if ram.configured_mhz and ram.rated_mhz > ram.configured_mhz + 150:
            boost = 1 + (ram.rated_mhz / ram.configured_mhz - 1) * 0.35
            gain, _ = self._gain_with(cpu_index=self.cpu_index * boost)
            results.append(
                Suggestion(
                    "ram_xmp", "ram", "free", tr("sg.ram.xmp.title"),
                    tr("sg.ram.xmp.body", rated=ram.rated_mhz, configured=ram.configured_mhz),
                    current=f"{ram.configured_mhz} MT/s", proposed=f"{ram.rated_mhz} MT/s", gain=max(gain, 0.02),
                    gain_text=tr("sg.gain_upto", gain=fmt.percent(max(gain, 0.02))),
                    benchmark_query="how to enable XMP EXPO BIOS",
                )
            )
        if ram.channel_mode == "single":
            gain, _ = self._gain_with(mem=self.mem_factor / 0.85)
            results.append(
                Suggestion(
                    "ram_dual", "ram", "high", tr("sg.ram.dual.title"), tr("sg.ram.dual.body"),
                    current=tr("sg.ram.single_channel"), proposed=tr("sg.ram.dual_channel"), gain=gain,
                    gain_text=tr("sg.gain_fps", gain=fmt.percent(gain)),
                    cost_min=kit_price / 2 if kit_price else None,
                    search_query=f"{ram.modules[0].part_number}" if ram.modules and ram.modules[0].part_number else kit.get("label", ""),
                )
            )
        if gb < 15:
            gain, _ = self._gain_with(mem=1.0 if ram.channel_mode != "single" else 0.85)
            results.append(
                Suggestion(
                    "ram_capacity", "ram", "high", tr("sg.ram.capacity.title"), tr("sg.ram.capacity.low", gb=round(gb)),
                    current=current, proposed=kit.get("label", "32 GB"), gain=max(gain, 0.1),
                    gain_text=tr("sg.ram.gain_stutter"), cost_min=kit_price, search_query=kit.get("label", "32GB RAM"),
                )
            )
        elif gb < 31:
            results.append(
                Suggestion(
                    "ram_capacity", "ram", "medium", tr("sg.ram.capacity.title"), tr("sg.ram.capacity.mid", gb=round(gb)),
                    current=current, proposed=kit.get("label", "32 GB"), gain=0.06,
                    gain_text=tr("sg.ram.gain_lows"), cost_min=kit_price, search_query=kit.get("label", "32GB RAM"),
                )
            )
        if not results:
            results.append(Suggestion("ram_ok", "ram", "ok", tr("sg.ram.ok.title"), tr("sg.ram.ok.body", ram=current), current=current))
        return results

    # -- Storage --------------------------------------------------------------
    def _storage(self, bottleneck: str) -> list[Suggestion]:
        disks = self.info.disks
        if not disks:
            return []
        item = self.db.item("storage")
        price = self.price(item) if item else None
        system = next((d for d in disks if d.is_system), disks[0])
        results: list[Suggestion] = []
        if system.media == "HDD":
            results.append(
                Suggestion(
                    "storage_system_hdd", "storage", "high", tr("sg.storage.hdd.title"), tr("sg.storage.hdd.body"),
                    current=f"{system.model} (HDD)", proposed=item.get("label", "NVMe SSD"), gain=None,
                    gain_text=tr("sg.storage.gain_load"), cost_min=price, search_query=item.get("label", "NVMe SSD"),
                )
            )
        elif not any(d.bus == "NVMe" for d in disks):
            results.append(
                Suggestion(
                    "storage_nvme", "storage", "low", tr("sg.storage.nvme.title"), tr("sg.storage.nvme.body"),
                    current=f"{system.model} ({system.bus or system.media})", proposed=item.get("label", "NVMe SSD"),
                    gain_text=tr("sg.storage.gain_nvme"), cost_min=price, search_query=item.get("label", "NVMe SSD"),
                )
            )
        sys_volume = next((v for d in disks for v in d.volumes if d.is_system), None)
        free_total = sum(v.free_bytes for d in disks for v in d.volumes if d.media != "Unknown" or d.bus != "USB")
        if (sys_volume and sys_volume.total_bytes and sys_volume.free_bytes / sys_volume.total_bytes < 0.10) or free_total < 100 * 1000 ** 3:
            results.append(
                Suggestion(
                    "storage_space", "storage", "medium", tr("sg.storage.space.title"),
                    tr("sg.storage.space.body", free=fmt.size(free_total)),
                    current=tr("sg.storage.free", free=fmt.size(free_total)), proposed=item.get("label", "2 TB NVMe"),
                    gain_text=tr("sg.storage.gain_space"), cost_min=price, search_query=item.get("label", "2TB NVMe"),
                )
            )
        if not results:
            results.append(Suggestion("storage_ok", "storage", "ok", tr("sg.storage.ok.title"), tr("sg.storage.ok.body"), current=system.model))
        return results

    # -- Display --------------------------------------------------------------
    def _display(self, bottleneck: str) -> list[Suggestion]:
        d = self.display
        results: list[Suggestion] = []
        if d.max_refresh_hz and d.refresh_hz and d.max_refresh_hz - d.refresh_hz >= 5:
            results.append(
                Suggestion(
                    "display_refresh", "display", "free", tr("sg.display.refresh.title"),
                    tr("sg.display.refresh.body", current=d.refresh_hz, max=d.max_refresh_hz),
                    current=f"{d.refresh_hz} Hz", proposed=f"{d.max_refresh_hz} Hz", gain_text=tr("sg.display.gain_smooth"),
                )
            )
        if d.max_width and d.width and d.width * d.height < d.max_width * d.max_height:
            results.append(
                Suggestion(
                    "display_native", "display", "low", tr("sg.display.native.title"),
                    tr("sg.display.native.body", current=fmt.resolution(d.width, d.height), native=fmt.resolution(d.max_width, d.max_height)),
                    current=fmt.resolution(d.width, d.height), proposed=fmt.resolution(d.max_width, d.max_height),
                )
            )
        if d.refresh_hz and d.refresh_hz <= 75 and self.fps > d.refresh_hz * 1.4:
            item = self.db.item("monitor")
            results.append(
                Suggestion(
                    "display_monitor", "display", "medium", tr("sg.display.monitor.title"),
                    tr("sg.display.monitor.body", fps=round(self.fps), hz=d.refresh_hz),
                    current=f"{fmt.resolution(d.width, d.height)} @ {d.refresh_hz} Hz", proposed=item.get("label", "1440p 165 Hz"),
                    gain_text=tr("sg.display.gain_smooth"), cost_min=self.price(item) if item else None,
                    search_query=item.get("label", "1440p 165Hz monitor"),
                )
            )
        if self.fps < 70:
            name = self.info.primary_gpu.name.upper()
            tech = "DLSS" if "RTX" in name else "FSR / XeSS" if ("RADEON" in name or "ARC" in name) else "FSR"
            framegen = " " + tr("sg.upscale.framegen") if re.search(r"RTX (40|50)\d0|RX (7|9)\d{3}", name) else ""
            results.append(
                Suggestion(
                    "tip_upscaling", "tip", "free", tr("sg.upscale.title", tech=tech),
                    tr("sg.upscale.body", tech=tech, fps=round(self.fps), res=self._res()) + framegen,
                    gain=0.4, gain_text=tr("sg.gain_upto", gain="+30–60%"), benchmark_query=f"{tech} quality vs native",
                )
            )
        return results

    # -- Drivers ----------------------------------------------------------------
    def _driver(self, bottleneck: str) -> list[Suggestion]:
        gpu = self.info.primary_gpu
        try:
            age = (dt.date.today() - dt.date.fromisoformat(gpu.driver_date)).days
        except ValueError:
            return []
        if age < 180:
            return []
        return [
            Suggestion(
                "tip_driver", "tip", "free", tr("sg.driver.title"), tr("sg.driver.body", days=age, date=gpu.driver_date),
                current=gpu.driver_version, gain_text=tr("sg.driver.gain"), benchmark_query=f"{gpu.vendor} driver download",
            )
        ]


def analyse(info: SystemInfo, db: HardwareDatabase, currency: str) -> Analysis:
    return UpgradeAdvisor(info, db, currency).analyse()
