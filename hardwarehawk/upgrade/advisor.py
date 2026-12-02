"""Gaming performance model and upgrade recommendations.

The model is intentionally simple and transparent:

* A GPU renders `gpu_k * index / pixel_factor` frames per second
  (index = % of the fastest card at 1440p; `gpu_k` and the resolution exponent are
  fitted to Tom's Hardware measurements when the database is built).
* A CPU prepares `cpu_k * index` frames per second, reduced by memory limitations.
* The achievable frame rate is a soft minimum of both limits.

Suggestions come in four kinds:

* ``upgrade`` - buying hardware; rated by ``impact`` (big / medium / small) from the expected gain,
* ``fix``     - something in this PC is configured wrongly and costs performance; fixing it is free,
* ``tip``     - optional advice that depends on personal preference (e.g. upscaling),
* ``ok``      - the component does not need attention.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from .. import formatting as fmt
from ..hardware.models import SystemInfo
from ..i18n import tr
from .database import HardwareDatabase

SOFT_MIN_POWER = 4.0
REFERENCE_PIXELS = 2560 * 1440
SCORE_TARGET_FPS = 120.0

# Popular resolutions per aspect-ratio group. 16:9 is always shown; an ultrawide group is added
# when the monitor itself is ultrawide (21:9 or 32:9).
RESOLUTION_GROUPS = {
    "16:9": [("1080p", 1920, 1080), ("1440p", 2560, 1440), ("4K", 3840, 2160)],
    "21:9": [("UW-FHD", 2560, 1080), ("UWQHD", 3440, 1440), ("UW-5K", 5120, 2160)],
    "32:9": [("DFHD", 3840, 1080), ("DQHD", 5120, 1440), ("DUHD", 7680, 2160)],
}


def aspect_group(width: int, height: int) -> str:
    ratio = width / height if height else 16 / 9
    if ratio >= 3.2:
        return "32:9"
    if ratio >= 2.2:
        return "21:9"
    return "16:9"


def classify(gpu_cap: float, cpu_cap: float) -> str:
    """gpu / cpu = that part limits; balanced = matched and fast; both = matched but both too slow."""
    ratio = gpu_cap / cpu_cap
    if ratio < 0.85:
        return "gpu"
    if ratio > 1.18:
        return "cpu"
    return "both" if combine(gpu_cap, cpu_cap) < 60 else "balanced"


@dataclass
class ResolutionRow:
    label: str
    width: int
    height: int
    group: str
    gpu_cap: float
    cpu_cap: float
    fps: float
    bottleneck: str
    native: bool = False  # the resolution the analysis is for (monitor or chosen target)
    monitor: bool = False  # the user's current monitor

KIND_ORDER = {"fix": 0, "upgrade": 1, "tip": 2, "ok": 3}
# "monitor" = the new monitor the user plans (chosen target resolution) - listed first.
IMPACT_ORDER = {"monitor": -1, "big": 0, "medium": 1, "small": 2, "": 3}

# Resolutions offered as an upgrade target on the "Potential upgrade" page (key = monitor class).
TARGET_RESOLUTIONS = [
    ("1080p", 1920, 1080),
    ("1440p", 2560, 1440),
    ("4K", 3840, 2160),
    ("UW-FHD", 2560, 1080),
    ("UWQHD", 3440, 1440),
    ("DQHD", 5120, 1440),
    ("UW-5K", 5120, 2160),
]


def target_key(width: int, height: int) -> str:
    return next((key for key, w, h in TARGET_RESOLUTIONS if w == width and h == height), "")


def impact_for(gain: float | None) -> str:
    if gain is None:
        return "medium"
    return "big" if gain >= 0.35 else "medium" if gain >= 0.15 else "small"


@dataclass
class UpgradeOption:
    name: str
    gain: float
    price: float
    fps: float
    note: str = ""
    recommended: bool = False
    kind: str = ""  # gpu | cpu_dropin | cpu_platform
    entry: dict = field(default_factory=dict)
    parts: list[tuple[str, float]] = field(default_factory=list)  # cost breakdown for platform changes

    @property
    def value(self) -> float:
        """FPS gain per currency unit with a mild penalty for expensive parts.

        The exponent > 1 reflects diminishing returns of halo products, so a flagship is
        only "best value" when its gain is far ahead of cheaper options.
        """
        return self.gain / self.price ** 1.25 if self.price else 0.0


@dataclass
class Suggestion:
    key: str
    category: str  # gpu | cpu | ram | storage | display | tip
    kind: str  # upgrade | fix | tip | ok
    title: str
    body: str
    impact: str = ""  # big | medium | small (upgrades only)
    current: str = ""
    proposed: str = ""
    gain: float | None = None
    gain_text: str = ""
    cost_min: float | None = None
    cost_max: float | None = None
    search_query: str = ""
    benchmark_query: str = ""
    how_to: str = ""
    options: list[UpgradeOption] = field(default_factory=list)

    @property
    def recommended(self) -> UpgradeOption | None:
        return next((o for o in self.options if o.recommended), None)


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
    resolution_rows: list[ResolutionRow]
    score: int
    currency: str
    db_origin: str
    db_built: str
    db_sources: list[dict]
    gpu_entry: dict | None = None
    cpu_entry: dict | None = None
    gpu_vram_gb: float = 0.0
    model: dict = field(default_factory=dict)
    fx: dict = field(default_factory=dict)  # {"usd_pln", "date", "vat"} used for MSRP conversion
    target_active: bool = False  # analysed for a chosen resolution instead of the current monitor
    monitor_width: int = 0
    monitor_height: int = 0
    monitor_fps: float = 0.0  # estimate at the current monitor's resolution
    suggestions: list[Suggestion] = field(default_factory=list)

    def of_kind(self, kind: str) -> list[Suggestion]:
        return [s for s in self.suggestions if s.kind == kind]


# ---------------------------------------------------------------------------
# Performance model
# ---------------------------------------------------------------------------
class PerformanceModel:
    def __init__(self, constants: dict) -> None:
        self.gpu_k = float(constants.get("gpu_k", 1.67))
        self.cpu_k = float(constants.get("cpu_k", 2.3))
        self.pixel_exp = float(constants.get("pixel_exp", 0.8))

    def pixel_factor(self, width: int, height: int) -> float:
        return max(0.2, (width * height / REFERENCE_PIXELS) ** self.pixel_exp)

    def gpu_cap(self, index: float, width: int, height: int) -> float:
        return self.gpu_k * index / self.pixel_factor(width, height)

    def cpu_cap(self, index: float, memory_factor: float = 1.0) -> float:
        return self.cpu_k * index * memory_factor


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
    for family in ("AM5", "AM4", "1851", "1700", "1200", "1151", "1150", "1155", "1156", "2011", "AM3"):
        if family in upper:
            return family if family.startswith("AM") else f"LGA{family}"
    return ""


def thread_penalty(threads: int) -> float:
    """Modern games use 6-8+ threads; quad cores without SMT lose a lot that single-thread scores miss."""
    if threads <= 4:
        return 0.6
    if threads <= 6:
        return 0.8
    if threads <= 8:
        return 0.9
    return 1.0


def _estimate_cpu_index(info: SystemInfo) -> float:
    """Rough fallback for CPUs missing from every source."""
    threads, clock = info.cpu.threads or 4, info.cpu.base_clock_mhz or 3000
    return max(12.0, min(65.0, 16 + threads * 1.5 + (clock - 2500) / 130))


def _estimate_gpu_index(info: SystemInfo) -> float:
    gpu = info.primary_gpu
    if gpu.integrated:
        return 3.0
    return max(4.0, min(35.0, fmt.gib(gpu.vram_bytes) * 2.2))


# ---------------------------------------------------------------------------
# Advisor
# ---------------------------------------------------------------------------
class UpgradeAdvisor:
    def __init__(self, info: SystemInfo, db: HardwareDatabase, currency: str, target: tuple[int, int] | None = None) -> None:
        self.info = info
        self.db = db
        self.currency = currency
        self.model = PerformanceModel(db.model)
        self.display = info.primary_display
        self.monitor_width = self.display.width or 1920
        self.monitor_height = self.display.height or 1080
        # A chosen target resolution (planned monitor) replaces the current one in every calculation.
        self.target_active = bool(target) and tuple(target) != (self.monitor_width, self.monitor_height)
        self.width, self.height = tuple(target) if self.target_active else (self.monitor_width, self.monitor_height)

        gpu = info.primary_gpu
        self.gpu_vram = fmt.gib(gpu.vram_bytes)
        self.gpu_entry = db.match_gpu(gpu.name, round(self.gpu_vram) or None)
        self.cpu_entry = db.match_cpu(info.cpu.name)
        self.gpu_index = float(self.gpu_entry["index"]) if self.gpu_entry else _estimate_gpu_index(info)
        self.cpu_index = float(self.cpu_entry["index"]) if self.cpu_entry else _estimate_cpu_index(info)
        if not self.cpu_entry or self.cpu_entry.get("perf_source") == "passmark":
            # Converted / estimated scores do not reflect core count - measured gaming scores already do.
            self.cpu_index *= thread_penalty(info.cpu.threads or 4)
        if "laptop" in gpu.name.lower() and self.gpu_entry:
            self.gpu_index *= 0.75  # mobile GPUs run at much lower power limits
        self.mem_factor = memory_factor(info)
        self.socket = (self.cpu_entry or {}).get("socket") or _socket_family(info.cpu.socket)

        self.gpu_cap = self.model.gpu_cap(self.gpu_index, self.width, self.height)
        self.cpu_cap = self.model.cpu_cap(self.cpu_index, self.mem_factor)
        self.fps = combine(self.gpu_cap, self.cpu_cap)

    # -- helpers ------------------------------------------------------------
    def price(self, entry: dict, pln_key: str = "price_pln", usd_key: str = "price_usd") -> float:
        return float(entry.get(pln_key if self.currency == "PLN" else usd_key) or 0)

    def _gain_with(self, gpu_index: float | None = None, cpu_index: float | None = None, mem: float | None = None) -> tuple[float, float]:
        g = self.model.gpu_cap(gpu_index if gpu_index is not None else self.gpu_index, self.width, self.height)
        c = self.model.cpu_cap(cpu_index if cpu_index is not None else self.cpu_index, mem if mem is not None else self.mem_factor)
        fps = combine(g, c)
        return fps / self.fps - 1.0, fps

    def _res(self) -> str:
        return fmt.resolution(self.width, self.height)

    @staticmethod
    def _pick(options: list[UpgradeOption], min_gain: float) -> list[UpgradeOption]:
        """Mark the best value option (with a meaningful gain) and keep a short list."""
        if not options:
            return []
        worthy = [o for o in options if o.gain >= min_gain] or options
        best = max(worthy, key=lambda o: o.value)
        best.recommended = True
        chosen = {id(best): best}
        for option in sorted(options, key=lambda o: o.value, reverse=True):
            if len(chosen) >= 4:
                break
            chosen.setdefault(id(option), option)
        top = max(options, key=lambda o: o.gain)
        chosen.setdefault(id(top), top)
        return sorted(chosen.values(), key=lambda o: o.price)

    # -- analysis -----------------------------------------------------------
    def analyse(self) -> Analysis:
        bottleneck = classify(self.gpu_cap, self.cpu_cap)
        rows = self._resolution_rows()
        by_res = [(r.label, r.width, r.height, r.fps) for r in rows]

        suggestions: list[Suggestion] = []
        for builder in (self._gpu, self._gpu_config, self._cpu, self._ram, self._storage, self._display, self._driver):
            suggestions.extend(builder(bottleneck))
        combo = self._combo(suggestions)
        if combo:
            suggestions.append(combo)
        self._lookahead_notes(suggestions)
        self._memory_vs_platform(suggestions)
        suggestions.sort(key=lambda s: (KIND_ORDER.get(s.kind, 9), IMPACT_ORDER.get(s.impact, 9), -(s.gain or 0)))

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
            resolution_rows=rows,
            score=int(min(100, round(self.fps / SCORE_TARGET_FPS * 100))),
            currency=self.currency,
            db_origin=self.db.origin,
            db_built=self.db.built_at,
            db_sources=self.db.sources,
            gpu_entry=self.gpu_entry,
            cpu_entry=self.cpu_entry,
            gpu_vram_gb=self.gpu_vram,
            model={"gpu_k": self.model.gpu_k, "cpu_k": self.model.cpu_k, "pixel_exp": self.model.pixel_exp},
            fx=self.db.data.get("fx", {}),
            target_active=self.target_active,
            monitor_width=self.monitor_width,
            monitor_height=self.monitor_height,
            monitor_fps=self._monitor_fps(),
            suggestions=suggestions,
        )

    def _cpu_options_for_gpu(self, gpu_index: float) -> list[UpgradeOption]:
        """CPU / platform options evaluated together with a new graphics card (looking one step ahead)."""
        options: list[UpgradeOption] = []
        current_mem = self.info.ram.memory_type or "DDR4"
        for entry in self.db.cpus:
            price = self.price(entry)
            if not entry.get("available") or price <= 0 or entry["index"] < self.cpu_index * 1.08:
                continue
            if entry.get("socket") == self.socket:
                kind, total, memory, parts = "cpu_dropin", price, self.mem_factor, []
            else:
                platform = self.db.platforms.get(entry.get("socket", ""))
                if not platform:
                    continue
                board = self.price(platform, "board_pln", "board_usd")
                kit = self.db.memory_kits.get(platform.get("memory", "DDR5"), {})
                ram_cost = self.price(kit) if platform.get("memory", "DDR5") not in current_mem else 0.0
                kind, total, memory = "cpu_platform", price + board + ram_cost, 1.0
                parts = [(entry["name"], price), (tr("sg.cpu.part_board", platform=platform.get("label", "")), board)]
                if ram_cost:
                    parts.append((kit.get("label", ""), ram_cost))
            gain, fps = self._gain_with(gpu_index=gpu_index, cpu_index=float(entry["index"]), mem=memory)
            options.append(UpgradeOption(entry["name"], gain, total, fps, kind=kind, entry=entry, parts=parts))
        return options

    def _combo(self, suggestions: list[Suggestion]) -> Suggestion | None:
        """Upgrading only one part helps little when the other one limits right after - show both together."""
        gpu = next((s for s in suggestions if s.key == "gpu_upgrade" and s.recommended), None)
        if not gpu:
            return None
        g = gpu.recommended
        options = [o for o in self._cpu_options_for_gpu(float(g.entry["index"])) if o.gain >= g.gain + 0.15]
        if not options:
            return None
        c = max(options, key=lambda o: o.value)
        gain, fps = c.gain, c.fps
        cpu_alone = next((s.recommended.gain for s in suggestions if s.key in ("cpu_platform", "cpu_dropin") and s.recommended
                          and s.recommended.name == c.name), self._gain_with(cpu_index=float(c.entry["index"]),
                                                                             mem=1.0 if c.kind == "cpu_platform" else self.mem_factor)[0])
        best_single = max(g.gain, cpu_alone)
        if gain < 0.25 or gain < best_single * 1.25:
            return None
        return Suggestion(
            "combo", "combo", "upgrade", tr("sg.combo.title"),
            tr("sg.combo.body" if classify(self.gpu_cap, self.cpu_cap) in ("both", "balanced") else "sg.combo.body_next",
               gpu=g.name, cpu=c.name, gpu_gain=fmt.percent(g.gain), cpu_gain=fmt.percent(cpu_alone),
               fps=round(self.fps), new_fps=round(fps), res=self._res(), cpu_fps=round(self.cpu_cap)),
            impact=impact_for(gain), current=f"{(self.gpu_entry or {}).get('name', self.info.primary_gpu.name)} + {(self.cpu_entry or {}).get('name', self.info.cpu.name)}",
            proposed=f"{g.name} + {c.name}", gain=gain, gain_text=tr("sg.gain_fps", gain=fmt.percent(gain)),
            cost_min=g.price + c.price,
        )

    def _memory_vs_platform(self, suggestions: list[Suggestion]) -> None:
        """If the recommended platform needs a different memory type, buying more of the old one is wasted."""
        option = next((s.recommended for s in suggestions
                       if s.key == "cpu_platform" and s.recommended and len(s.recommended.parts) > 2), None)
        if option is None:
            return
        old = self.info.ram.memory_type or "DDR4"
        socket = option.entry.get("socket", "")
        new = self.db.platforms.get(socket, {}).get("memory", "DDR5")
        if new in old:
            return
        for s in suggestions:
            if s.key in ("ram_capacity", "ram_dual"):
                s.body += " " + tr("sg.ram.platform_note", old=old, new=new, socket=socket)

    def _lookahead_notes(self, suggestions: list[Suggestion]) -> None:
        gpu = next((s for s in suggestions if s.key == "gpu_upgrade" and s.recommended), None)
        if not gpu:
            return
        new_cap = self.model.gpu_cap(float(gpu.recommended.entry["index"]), self.width, self.height)
        if new_cap <= self.cpu_cap * 1.1:
            return
        gpu.body += " " + tr("sg.gpu.cpu_will_limit", cpu=(self.cpu_entry or {}).get("name", self.info.cpu.name), fps=round(self.cpu_cap))
        for s in suggestions:
            if s.key == "cpu_ok":
                s.body += " " + tr("sg.cpu.ok.later", fps=round(self.cpu_cap))

    def _monitor_fps(self) -> float:
        return combine(self.model.gpu_cap(self.gpu_index, self.monitor_width, self.monitor_height), self.cpu_cap)

    def _resolution_rows(self) -> list[ResolutionRow]:
        native_group = aspect_group(self.width, self.height)
        monitor_group = aspect_group(self.monitor_width, self.monitor_height)
        groups = ["16:9"] + [g for g in dict.fromkeys([native_group, monitor_group]) if g != "16:9"]
        rows: list[ResolutionRow] = []
        for group in groups:
            for label, w, h in RESOLUTION_GROUPS[group]:
                gpu_cap = self.model.gpu_cap(self.gpu_index, w, h)
                rows.append(ResolutionRow(label, w, h, group, gpu_cap, self.cpu_cap, combine(gpu_cap, self.cpu_cap),
                                          classify(gpu_cap, self.cpu_cap), native=(w == self.width and h == self.height),
                                          monitor=(w == self.monitor_width and h == self.monitor_height)))
        if not any(r.native for r in rows):
            rows.append(ResolutionRow(tr("perf.native"), self.width, self.height, native_group, self.gpu_cap, self.cpu_cap,
                                      self.fps, classify(self.gpu_cap, self.cpu_cap), native=True,
                                      monitor=not self.target_active))
        if self.target_active and not any(r.monitor for r in rows):
            gpu_cap = self.model.gpu_cap(self.gpu_index, self.monitor_width, self.monitor_height)
            rows.append(ResolutionRow(tr("perf.native"), self.monitor_width, self.monitor_height, monitor_group, gpu_cap,
                                      self.cpu_cap, combine(gpu_cap, self.cpu_cap), classify(gpu_cap, self.cpu_cap), monitor=True))
        order = {group: i for i, group in enumerate(groups)}
        rows.sort(key=lambda r: (order.get(r.group, 9), r.width * r.height))
        return rows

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
                note = tr("sg.gpu.option_note", vram=entry.get("vram_gb") or "?", psu=entry.get("psu_w") or "?")
                options.append(UpgradeOption(entry["name"], gain, price, fps, note, kind="gpu", entry=entry))
        chosen = self._pick(options, min_gain=0.25)
        if not chosen:
            return [Suggestion("gpu_ok", "gpu", "ok", tr("sg.gpu.ok.title"), tr("sg.gpu.ok.body", gpu=current_name), current=current_name)]

        best = next(o for o in chosen if o.recommended)
        body = tr("sg.gpu.body", res=self._res(), fps=round(self.fps), new_fps=round(best.fps), gpu=best.name)
        if bottleneck == "cpu":
            body += " " + tr("sg.gpu.cpu_limited")
        if 0 < self.gpu_vram < 7.5 and self.width * self.height >= 2560 * 1440:
            body += " " + tr("sg.gpu.vram_low", vram=round(self.gpu_vram))
        return [
            Suggestion(
                "gpu_upgrade", "gpu", "upgrade", tr("sg.gpu.title"), body, impact=impact_for(best.gain),
                current=current_name, proposed=best.name, gain=best.gain,
                gain_text=tr("sg.gain_fps", gain=fmt.percent(best.gain)),
                cost_min=best.price, cost_max=None,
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
                    same_socket.append(
                        UpgradeOption(entry["name"], gain, price, fps, tr("sg.cpu.dropin_note", socket=self.socket), kind="cpu_dropin", entry=entry)
                    )
        chosen = self._pick(same_socket, min_gain=0.10)
        if chosen:
            best = next(o for o in chosen if o.recommended)
            results.append(
                Suggestion(
                    "cpu_dropin", "cpu", "upgrade", tr("sg.cpu.dropin.title"),
                    tr("sg.cpu.dropin.body", socket=self.socket, cpu=best.name, fps=round(self.fps), new_fps=round(best.fps)),
                    impact=impact_for(best.gain), current=current_name, proposed=best.name, gain=best.gain,
                    gain_text=tr("sg.gain_fps", gain=fmt.percent(best.gain)), cost_min=best.price,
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
            board = self.price(platform, "board_pln", "board_usd")
            memory_type = platform.get("memory", "DDR5")
            needs_ram = memory_type not in current_mem
            kit = self.db.memory_kits.get(memory_type, {})
            ram_cost = self.price(kit) if needs_ram else 0.0
            gain, fps = self._gain_with(cpu_index=float(entry["index"]), mem=1.0)
            if gain >= 0.08:
                parts = [(entry["name"], price), (tr("sg.cpu.part_board", platform=platform.get("label", entry["socket"])), board)]
                if needs_ram:
                    parts.append((kit.get("label", memory_type), ram_cost))
                note = " + ".join(label for label, _ in parts[1:])
                platform_opts.append(UpgradeOption(entry["name"], gain, price + board + ram_cost, fps, note, kind="cpu_platform", entry=entry, parts=parts))
        chosen = self._pick(platform_opts, min_gain=0.15)
        if chosen:
            best = next(o for o in chosen if o.recommended)
            body = tr("sg.cpu.platform.body", cpu=best.name, fps=round(self.fps), new_fps=round(best.fps))
            body += " " + tr("sg.cpu.platform.cost", parts=" + ".join(f"{name} ({fmt.money(price, self.currency)})" for name, price in best.parts))
            if len(best.parts) > 2:
                new_memory = self.db.platforms.get(best.entry.get("socket", ""), {}).get("memory", "DDR5")
                body += " " + tr("sg.cpu.platform.ram_note", old=current_mem, new=new_memory, socket=best.entry.get("socket", ""))
            results.append(
                Suggestion(
                    "cpu_platform", "cpu", "upgrade", tr("sg.cpu.platform.title"),
                    body,
                    impact=impact_for(best.gain), current=f"{current_name} ({self.socket or '?'})", proposed=best.name, gain=best.gain,
                    gain_text=tr("sg.gain_fps", gain=fmt.percent(best.gain)), cost_min=best.price,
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
                    "ram_xmp", "ram", "fix", tr("sg.ram.xmp.title"),
                    tr("sg.ram.xmp.body", rated=ram.rated_mhz, configured=ram.configured_mhz),
                    current=f"{ram.configured_mhz} MT/s", proposed=f"{ram.rated_mhz} MT/s", gain=max(gain, 0.02),
                    gain_text=tr("sg.gain_upto", gain=fmt.percent(max(gain, 0.02))), how_to=tr("sg.ram.xmp.how"),
                    benchmark_query="how to enable XMP EXPO BIOS",
                )
            )
        if ram.channel_mode == "single":
            gain, _ = self._gain_with(mem=self.mem_factor / 0.85)
            results.append(
                Suggestion(
                    "ram_dual", "ram", "upgrade", tr("sg.ram.dual.title"), tr("sg.ram.dual.body"), impact=impact_for(gain),
                    current=tr("sg.ram.single_channel"), proposed=tr("sg.ram.dual_channel"), gain=gain,
                    gain_text=tr("sg.gain_fps", gain=fmt.percent(gain)),
                    cost_min=kit_price / 2 if kit_price else None,
                    search_query=ram.modules[0].part_number if ram.modules and ram.modules[0].part_number else kit.get("label", ""),
                )
            )
        outdated = bool(ram.memory_type) and ram.memory_type not in ("DDR4", "DDR5", "LPDDR4", "LPDDR5")
        if outdated:
            results.append(
                Suggestion(
                    "ram_outdated", "ram", "tip", tr("sg.ram.outdated.title", type=ram.memory_type),
                    tr("sg.ram.outdated.body", type=ram.memory_type, gb=round(gb)), current=current,
                )
            )
            return results
        if gb < 15:
            gain, _ = self._gain_with(mem=1.0 if ram.channel_mode != "single" else 0.85)
            results.append(
                Suggestion(
                    "ram_capacity", "ram", "upgrade", tr("sg.ram.capacity.title"), tr("sg.ram.capacity.low", gb=round(gb)), impact="big",
                    current=current, proposed=kit.get("label", "32 GB"), gain=max(gain, 0.1),
                    gain_text=tr("sg.ram.gain_stutter"), cost_min=kit_price, search_query=kit.get("label", "32GB RAM"),
                )
            )
        elif gb < 31:
            results.append(
                Suggestion(
                    "ram_capacity", "ram", "upgrade", tr("sg.ram.capacity.title"), tr("sg.ram.capacity.mid", gb=round(gb)), impact="small",
                    current=current, proposed=kit.get("label", "32 GB"), gain=0.06,
                    gain_text=tr("sg.ram.gain_lows"), cost_min=kit_price, search_query=kit.get("label", "32GB RAM"),
                )
            )
        if not any(s.kind in ("upgrade", "fix") for s in results):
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
                    "storage_system_hdd", "storage", "upgrade", tr("sg.storage.hdd.title"), tr("sg.storage.hdd.body"), impact="big",
                    current=f"{system.model} (HDD)", proposed=item.get("label", "NVMe SSD"),
                    gain_text=tr("sg.storage.gain_load"), cost_min=price, search_query=item.get("label", "NVMe SSD"),
                )
            )
        elif not any(d.bus == "NVMe" for d in disks):
            results.append(
                Suggestion(
                    "storage_nvme", "storage", "upgrade", tr("sg.storage.nvme.title"), tr("sg.storage.nvme.body"), impact="small",
                    current=f"{system.model} ({system.bus or system.media})", proposed=item.get("label", "NVMe SSD"),
                    gain_text=tr("sg.storage.gain_nvme"), cost_min=price, search_query=item.get("label", "NVMe SSD"),
                )
            )
        sys_volume = next((v for d in disks for v in d.volumes if d.is_system), None)
        free_total = sum(v.free_bytes for d in disks for v in d.volumes if d.bus != "USB")
        if (sys_volume and sys_volume.total_bytes and sys_volume.free_bytes / sys_volume.total_bytes < 0.10) or free_total < 100 * 1000 ** 3:
            results.append(
                Suggestion(
                    "storage_space", "storage", "upgrade", tr("sg.storage.space.title"), tr("sg.storage.space.body", free=fmt.size(free_total)),
                    impact="medium", current=tr("sg.storage.free", free=fmt.size(free_total)), proposed=item.get("label", "2 TB NVMe"),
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
        if self.target_active:
            results.append(self._target_monitor())
        if d.max_refresh_hz and d.refresh_hz and d.max_refresh_hz - d.refresh_hz >= 5:
            results.append(
                Suggestion(
                    "display_refresh", "display", "fix", tr("sg.display.refresh.title"),
                    tr("sg.display.refresh.body", current=d.refresh_hz, max=d.max_refresh_hz),
                    current=f"{d.refresh_hz} Hz", proposed=f"{d.max_refresh_hz} Hz", gain_text=tr("sg.display.gain_smooth"),
                    how_to=tr("sg.display.refresh.how"),
                )
            )
        if d.max_width and d.width and d.width * d.height < d.max_width * d.max_height:
            results.append(
                Suggestion(
                    "display_native", "display", "fix", tr("sg.display.native.title"),
                    tr("sg.display.native.body", current=fmt.resolution(d.width, d.height), native=fmt.resolution(d.max_width, d.max_height)),
                    current=fmt.resolution(d.width, d.height), proposed=fmt.resolution(d.max_width, d.max_height),
                    how_to=tr("sg.display.native.how"),
                )
            )
        if d.refresh_hz and d.refresh_hz <= 75 and self.fps > d.refresh_hz * 1.4:
            item = self.db.item("monitor")
            results.append(
                Suggestion(
                    "display_monitor", "display", "upgrade", tr("sg.display.monitor.title"),
                    tr("sg.display.monitor.body", fps=round(self.fps), hz=d.refresh_hz), impact="medium",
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
                    "tip_upscaling", "tip", "tip", tr("sg.upscale.title", tech=tech),
                    tr("sg.upscale.body", tech=tech, fps=round(self.fps), res=self._res()) + framegen,
                    gain_text=tr("sg.upscale.gain"), benchmark_query=f"{tech} quality vs native",
                )
            )
        return results

    def _target_monitor(self) -> Suggestion:
        """The planned monitor for the chosen resolution, with how the current PC copes with it."""
        key = target_key(self.width, self.height)
        monitors = self.db.item("monitors") or HardwareDatabase.load_seed().get("monitors", {})
        item = monitors.get(key, {})
        res, now = self._res(), fmt.resolution(self.monitor_width, self.monitor_height)
        monitor_fps = self._monitor_fps()
        change = self.fps / monitor_fps - 1 if monitor_fps else 0
        body = tr("sg.display.target.body", res=res, monitor=now, fps_now=round(monitor_fps), fps=round(self.fps), change=fmt.percent(change))
        if self.fps < 60:
            body += " " + tr("sg.display.target.weak", fps=round(self.fps))
        elif change < -0.05:
            body += " " + tr("sg.display.target.ok")
        else:
            body += " " + tr("sg.display.target.easier")
        return Suggestion(
            "display_target", "display", "upgrade", tr("sg.display.target.title", res=f"{key} {res}".strip()), body,
            impact="monitor", current=f"{now} @ {self.display.refresh_hz} Hz", proposed=item.get("label", f"{key} {res}"),
            gain_text=f"~{round(self.fps)} FPS", cost_min=self.price(item) or None if item else None,
            search_query=item.get("query", item.get("label", f"monitor {res}")),
        )

    # -- Drivers ----------------------------------------------------------------
    def _gpu_config(self, bottleneck: str) -> list[Suggestion]:
        """Free fixes found by the driver probe: Resizable BAR off, card running on fewer PCIe lanes."""
        gpu = self.info.primary_gpu
        details = next((g for g in self.info.details.get("gpus", []) if g.get("name") == gpu.name), None)
        probe = (details or {}).get("probe") or {}
        if gpu.integrated or not probe:
            return []  # also skips simulated cards - the probe describes the real one only
        results: list[Suggestion] = []
        if probe.get("rebar") is False:
            arc = gpu.vendor.lower().startswith("intel") or "arc" in gpu.name.lower()
            results.append(
                Suggestion(
                    "gpu_rebar", "gpu", "fix", tr("sg.gpu.rebar.title"),
                    tr("sg.gpu.rebar.body_arc" if arc else "sg.gpu.rebar.body"),
                    current=tr("common.disabled"), proposed=tr("common.enabled"),
                    gain_text=tr("sg.gpu.rebar.gain_arc" if arc else "sg.gpu.rebar.gain"),
                    how_to=tr("sg.gpu.rebar.how"), benchmark_query="enable Resizable BAR Above 4G decoding BIOS",
                )
            )
        link = probe.get("pcie") or {}
        if link.get("width") and link.get("max_width") and link["width"] < link["max_width"]:
            results.append(
                Suggestion(
                    "gpu_lanes", "gpu", "fix", tr("sg.gpu.lanes.title"),
                    tr("sg.gpu.lanes.body", width=link["width"], max=link["max_width"]),
                    current=f"x{link['width']}", proposed=f"x{link['max_width']}", gain_text=tr("sg.gpu.lanes.gain"),
                    how_to=tr("sg.gpu.lanes.how"),
                )
            )
        return results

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
                "tip_driver", "tip", "tip", tr("sg.driver.title"), tr("sg.driver.body", days=age, date=gpu.driver_date),
                current=gpu.driver_version, gain_text=tr("sg.driver.gain"), benchmark_query=f"{gpu.vendor} driver download",
            )
        ]


def analyse(info: SystemInfo, db: HardwareDatabase, currency: str, target: tuple[int, int] | None = None) -> Analysis:
    return UpgradeAdvisor(info, db, currency, target).analyse()
