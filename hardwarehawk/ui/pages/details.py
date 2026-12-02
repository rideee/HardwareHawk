"""CPU-Z style detail tabs: Processor, Mainboard, Memory, SPD and Graphics.

Every tab starts with a short explanation of what it shows. Data that Windows provides
without a kernel driver is shown directly; exact memory timings / SPD contents / voltages
come from an optional CPU-Z reading that the user starts explicitly (UAC prompt).
"""

from __future__ import annotations

import re

import psutil
from PySide6.QtCore import QProcess, Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ... import formatting as fmt
from ...hardware import cpuz, gpu_probe
from ...hardware.details import CpuClockMonitor, nvidia_smi_path
from ...hardware.models import SystemInfo
from ...upgrade import gpu_specs
from ...upgrade import ladder as ladders
from ...upgrade.advisor import Analysis
from ...upgrade.database import HardwareDatabase
from ...i18n import tr
from .. import icons, theme
from ..widgets import Card, Chip, KeyValueGrid, PerfBar, ResponsiveGrid, ViewportAware, label


class DetailPage(QScrollArea):
    """Scrollable page with a title, an explanation card and a responsive card grid."""

    def __init__(self, title: str, intro: str, icon_name: str, max_columns: int = 3) -> None:
        super().__init__()
        self.after_grid: list[QWidget] = []
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content.setObjectName("page")
        self.layout_ = QVBoxLayout(content)
        self.layout_.setContentsMargins(32, 28, 32, 32)
        self.layout_.setSpacing(18)
        self.layout_.addWidget(label(title, "h1"))

        about = QFrame()
        about.setObjectName("subcard")
        row = QHBoxLayout(about)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(14)
        mark = label()
        mark.setPixmap(icons.pixmap(icon_name, theme.ACCENT, 26))
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label(tr("details.what_is").upper(), "cardTitle"))
        texts.addWidget(label(intro, wrap=True))
        row.addLayout(texts, 1)
        self.layout_.addWidget(about)

        self.grid = ResponsiveGrid(min_column_width=440, max_columns=max_columns)
        self.content = content

    def finish(self) -> None:
        self.layout_.addWidget(self.grid)
        for widget in self.after_grid:
            self.layout_.addWidget(widget)
        self.layout_.addStretch(1)
        self.setWidget(self.content)


class LadderCard(Card):
    """The user's part among weaker and stronger models (strongest at the top)."""

    def __init__(self, title: str, hint: str, rows: list, currency: str, memory: bool = False) -> None:
        super().__init__(title, "chart")
        self.body.addWidget(label(hint, "faint", wrap=True))
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)
        if memory:
            headers = [tr("ladder.config"), tr("ladder.bandwidth"), tr("ladder.latency"), tr("ladder.vs_yours"), tr("ladder.price_32")]
        else:
            headers = [tr("ladder.model"), tr("ladder.score"), tr("ladder.fps"), tr("ladder.vs_yours"), tr("opt.price")]
        for column, text in enumerate(headers):
            grid.addWidget(label(text.upper(), "cardTitle"), 0, column)
        top_score = max((r.score for r in rows), default=1) or 1
        for index, r in enumerate(rows, start=1):
            colour = theme.ACCENT if r.current else theme.TEXT
            name = f"<b style='color:{colour}'>{r.name}</b>"
            tags = []
            if r.current:
                tags.append(f"<span style='color:{theme.ACCENT}'>● {tr('ladder.yours')}</span>")
            if r.note:
                tags.append(f"<span style='color:{theme.FAINT}'>{r.note}</span>")
            if r.compatible and not r.current:
                tags.append(f"<span style='color:{theme.ACCENT_2}'>{tr('ladder.fits')}</span>")
            if r.new_platform:
                tags.append(f"<span style='color:{theme.WARN}'>{tr('ladder.new_platform')}</span>")
            # Tags stay on the same line as the name, so every row has the same height.
            grid.addWidget(label(name + ("&nbsp;&nbsp;<span style='font-size:11px'>" + " · ".join(tags) + "</span>" if tags else "")), index, 0)
            if memory:
                grid.addWidget(label(f"{r.bandwidth:.1f} GB/s"), index, 1)
                grid.addWidget(label(f"{r.latency:.1f} ns"), index, 2)
            else:
                bar = PerfBar("", r.score / max(top_score, 100), f"{r.score:.0f}", theme.ACCENT if r.current else None, height=6)
                bar.setMinimumWidth(140)
                grid.addWidget(bar, index, 1)
                grid.addWidget(label(f"~{r.fps:.0f}" if r.fps else "—"), index, 2)
            if r.current:
                diff = label("—", "faint")
            else:
                diff = label(fmt.percent(r.diff) if r.diff is not None else "—")
                diff.setStyleSheet(f"color:{theme.ACCENT if (r.diff or 0) > 0.005 else theme.DANGER if (r.diff or 0) < -0.005 else theme.MUTED}; font-weight:600;")
            grid.addWidget(diff, index, 3)
            grid.addWidget(label(fmt.money(r.price, currency) if r.price else ("—" if r.current else tr("ladder.not_sold") if not r.available else "—"), "faint" if not r.price else "kvValue"), index, 4)
        grid.setColumnStretch(0, 1)
        self.body.addLayout(grid)


class SpdGrid(ViewportAware, QWidget):
    """SPD exception to the masonry layout: modules in slot order, an even number of columns
    (2 / 4 / 6 - whole channel pairs side by side) and all cards the same height, so modules
    can be compared line by line."""

    def __init__(self, min_column_width: int = 380, spacing: int = 18) -> None:
        super().__init__()
        self.cards: list[QWidget] = []
        self.min_width = min_column_width
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(spacing)
        self.spacing = spacing
        self._columns = 0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._equalize)

    def add(self, card: QWidget) -> None:
        self.cards.append(card)
        self._relayout(force=True)

    def _column_count(self) -> int:
        count = len(self.cards)
        if count <= 1:
            return 1
        fit = max(1, self.available_width() // self.min_width)
        columns = min(count, fit, 6)
        return columns - columns % 2 if columns >= 2 else 1

    def _relayout(self, force: bool = False) -> None:
        columns = self._column_count()
        if columns == self._columns and not force:
            return
        self._columns = columns
        for card in self.cards:
            self.grid.removeWidget(card)
        for position, card in enumerate(self.cards):
            self.grid.addWidget(card, position // columns, position % columns)
        for column in range(6):
            self.grid.setColumnStretch(column, 1 if column < columns else 0)
        self._timer.start(0)

    def _equalize(self) -> None:
        width = max(200, (self.available_width() - self.spacing * (self._columns - 1)) // max(1, self._columns))
        for card in self.cards:
            card.setMinimumHeight(0)
        heights = [card.heightForWidth(width) if card.hasHeightForWidth() else card.sizeHint().height() for card in self.cards]
        tallest = max([h for h in heights if h > 0] or [0])
        for card in self.cards:
            card.setMinimumHeight(tallest)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._watch_viewport()
        self._relayout(force=True)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._on_viewport_resize()

    def _on_viewport_resize(self) -> None:
        self._relayout()
        self._timer.start(60)


def _yes(value: bool) -> str:
    return tr("common.yes") if value else tr("common.no")


# ---------------------------------------------------------------------------
# CPU-Z panel (shared by Memory and SPD)
# ---------------------------------------------------------------------------
class CpuzPanel(QFrame):
    """Status of the exact (CPU-Z) data and the button that asks for administrator rights."""

    read_requested = Signal()
    update_requested = Signal()

    def __init__(self, state: dict) -> None:
        super().__init__()
        self.setObjectName("subcard")
        self.setStyleSheet(f"QFrame#subcard {{ border: 1px solid {theme.ACCENT_DIM}; }}")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 12, 16, 12)
        outer.setSpacing(14)
        mark = label()
        mark.setPixmap(icons.pixmap("check" if state.get("reading") else "alert", theme.ACCENT if state.get("reading") else theme.WARN, 24))
        outer.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)

        texts = QVBoxLayout()
        texts.setSpacing(3)
        reading = state.get("reading")
        if reading:
            when = reading.get("read_at", "").replace("T", " ")[:16]
            texts.addWidget(label(tr("cpuz.exact_from", date=when), "accent"))
        else:
            texts.addWidget(label(tr("cpuz.estimated"), "kvValue", wrap=True))
        texts.addWidget(label(tr("cpuz.explain"), "faint", wrap=True))
        texts.addWidget(label(self._version_line(state), "faint", wrap=True))
        outer.addLayout(texts, 1)

        buttons = QVBoxLayout()
        read = QPushButton(tr("cpuz.read_again") if reading else tr("cpuz.read"))
        read.setObjectName("primary")
        read.setIcon(icons.icon("bolt", "#06231C"))
        read.setToolTip(tr("cpuz.read_tip"))
        read.setEnabled(not state.get("busy"))
        read.clicked.connect(self.read_requested.emit)
        buttons.addWidget(read)
        latest = state.get("latest")
        if latest and cpuz.is_newer(latest[0], state.get("version", "")) and state.get("consent"):
            update = QPushButton(tr("cpuz.update_to", version=latest[0]))
            update.setIcon(icons.icon("download", theme.TEXT))
            update.setEnabled(not state.get("busy"))
            update.clicked.connect(self.update_requested.emit)
            buttons.addWidget(update)
        buttons.addStretch(1)
        outer.addLayout(buttons)

    @staticmethod
    def _version_line(state: dict) -> str:
        source, version = state.get("source"), state.get("version", "")
        if source == "portable":
            line = tr("cpuz.version_portable", version=version)
        elif source == "installed":
            line = tr("cpuz.version_installed", version=version)
        else:
            line = tr("cpuz.not_found")
        latest = state.get("latest")
        if latest and cpuz.is_newer(latest[0], version):
            line += " · " + tr("cpuz.newer_available", version=latest[0])
        return line


# ---------------------------------------------------------------------------
# Processor
# ---------------------------------------------------------------------------
class CpuPage(DetailPage):
    def __init__(self, info: SystemInfo, cpuz_state: dict, analysis: Analysis | None = None, db: HardwareDatabase | None = None) -> None:
        super().__init__(tr("details.cpu.title"), tr("details.cpu.intro"), "cpu")
        if analysis and db:
            hint = tr("ladder.cpu_hint", res=fmt.resolution(analysis.width, analysis.height), gpu=analysis.gpu_name)
            if analysis.bottleneck == "gpu":
                hint += " " + tr("ladder.cpu_gpu_bound")
            self.after_grid.append(LadderCard(tr("ladder.cpu_title"), hint,
                                              ladders.cpu_ladder(analysis, db), analysis.currency))
        d = info.details.get("cpu", {})

        main = Card(tr("details.cpu.processor"), "cpu")
        main.body.addWidget(label(d.get("name") or info.cpu.name, "bigValue", wrap=True))
        kv = KeyValueGrid()
        kv.add(tr("details.cpu.codename"), d.get("codename"), True, tr("tip.codename"))
        kv.add(tr("details.cpu.arch"), d.get("microarchitecture"), tip=tr("tip.microarch"))
        kv.add(tr("details.cpu.technology"), d.get("technology"), tip=tr("tip.technology"))
        kv.add(tr("details.cpu.socket"), d.get("socket") or info.cpu.socket, tip=tr("tip.socket"))
        kv.add(tr("details.cpu.cores"), tr("cpu.cores_value", cores=d.get("cores", info.cpu.cores), threads=d.get("threads", info.cpu.threads)), tip=tr("tip.threads"))
        kv.add(tr("details.cpu.cpuid"), tr("details.cpu.cpuid_value", family=d.get("family"), model=d.get("model"), stepping=d.get("stepping"), hex=d.get("cpuid")) if d.get("family") else "", tip=tr("tip.cpuid"))
        kv.add(tr("details.cpu.virtualization"), _yes(d.get("virtualization", False)), tip=tr("tip.virtualization"))
        main.body.addWidget(kv)
        self.grid.add(main)

        clocks = Card(tr("details.cpu.clocks"), "bolt")
        self.base = d.get("base_mhz") or info.cpu.base_clock_mhz
        self.bus = d.get("bus_mhz") or 100
        self.clock_value = label("—", "gain")
        clocks.body.addWidget(self.clock_value)
        clocks.body.addWidget(label(tr("details.cpu.clock_note"), "faint", wrap=True))
        clock_kv = KeyValueGrid()
        clock_kv.add(tr("details.cpu.base"), fmt.mhz(self.base), tip=tr("tip.base_clock"))
        clock_kv.add(tr("details.cpu.bus"), f"{self.bus} MHz", tip=tr("tip.bus"))
        self.multiplier = label("—", "kvValue")
        clock_kv.grid.addWidget(label(f"{tr('details.cpu.multiplier')} <span style='color:{theme.FAINT}'>ⓘ</span>", "kvKey"), 9, 0)
        clock_kv.grid.addWidget(self.multiplier, 9, 1)
        self.multiplier.setToolTip(tr("tip.multiplier"))
        clocks.body.addWidget(clock_kv)
        extra = (cpuz_state.get("reading") or {}).get("cpu", {})
        if extra:
            clocks.body.addWidget(label(tr("details.from_cpuz").upper(), "cardTitle"))
            extra_kv = KeyValueGrid()
            for key, value in extra.items():
                extra_kv.add(key, value)
            clocks.body.addWidget(extra_kv)
        self.grid.add(clocks)

        load = Card(tr("details.cpu.load"), "chart")
        load.body.addWidget(label(tr("details.cpu.load_note"), "faint", wrap=True))
        self.core_bars = []
        bars = QGridLayout()
        bars.setHorizontalSpacing(16)
        threads = psutil.cpu_count() or 1
        for index in range(threads):
            bar = PerfBar(tr("details.cpu.thread", n=index), 0, "0%", height=5)
            bars.addWidget(bar, index // 2, index % 2)
            self.core_bars.append(bar)
        load.body.addLayout(bars)
        self.grid.add(load)

        instr = Card(tr("details.cpu.instructions"), "spd")
        instr.body.addWidget(label(tr("details.cpu.instructions_note"), "faint", wrap=True))
        chips = QGridLayout()  # an even grid: small chips look jumbled in the masonry layout
        chips.setHorizontalSpacing(6)
        chips.setVerticalSpacing(6)
        for position, flag in enumerate(d.get("instructions", [])):
            chip = Chip(flag)
            chip.setToolTip(tr(f"flag.{flag}") if tr(f"flag.{flag}") != f"flag.{flag}" else flag)
            chips.addWidget(chip, position // 6, position % 6, Qt.AlignmentFlag.AlignLeft)
        instr.body.addLayout(chips)
        self.grid.add(instr)

        cache = Card(tr("details.cpu.cache"), "ram")
        cache.body.addWidget(label(tr("details.cpu.cache_note"), "faint", wrap=True))
        table = QGridLayout()
        table.setHorizontalSpacing(18)
        for column, text in enumerate([tr("cache.level"), tr("cache.size"), tr("cache.ways"), tr("cache.line")]):
            table.addWidget(label(text.upper(), "cardTitle"), 0, column)
        for row, c in enumerate(d.get("caches", []), start=1):
            name = f"L{c['level']} {tr('cache.type_' + c['type'].lower())}"
            size = f"{c['size_kb'] // 1024} MB" if c["size_kb"] >= 1024 else f"{c['size_kb']} KB"
            table.addWidget(label(name), row, 0)
            table.addWidget(label(f"{c['count']} × {size}" if c["count"] > 1 else size, "accent"), row, 1)
            table.addWidget(label(tr("cache.ways_value", ways=c["ways"])), row, 2)
            table.addWidget(label(f"{c['line']} B"), row, 3)
        cache.body.addLayout(table)
        self.grid.add(cache)
        self.finish()

        self.monitor = CpuClockMonitor()
        psutil.cpu_percent(percpu=True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)

    def _tick(self) -> None:
        if not self.isVisible():
            return
        percent = self.monitor.percent()
        if percent:
            current = self.base * percent / 100
            self.clock_value.setText(f"{current:,.0f} MHz".replace(",", " "))
            self.multiplier.setText(f"≈ ×{current / self.bus:.1f}" if self.bus else "—")
        for bar, value in zip(self.core_bars, psutil.cpu_percent(percpu=True), strict=False):
            bar.set_value(value / 100, f"{value:.0f}%")


# ---------------------------------------------------------------------------
# Mainboard
# ---------------------------------------------------------------------------
class BoardPage(DetailPage):
    def __init__(self, info: SystemInfo, cpuz_state: dict) -> None:
        super().__init__(tr("details.board.title"), tr("details.board.intro"), "board")
        d = info.details.get("board", {})

        board = Card(tr("details.board.board"), "board")
        board.body.addWidget(label(d.get("model") or info.board.product, "bigValue", wrap=True))
        kv = KeyValueGrid()
        kv.add(tr("board.manufacturer"), d.get("manufacturer") or info.board.manufacturer)
        kv.add(tr("details.board.revision"), d.get("version") if d.get("version") not in ("x.x", "Default string") else "", tip=tr("tip.board_revision"))
        kv.add(tr("board.chipset"), " ".join(filter(None, [d.get("chipset_vendor"), info.board.chipset])), True, tr("tip.chipset"))
        kv.add(tr("details.board.southbridge"), d.get("southbridge"), tip=tr("tip.southbridge"))
        chipset = (cpuz_state.get("reading") or {}).get("chipset", {})
        for key, value in chipset.items():
            kv.add(f"{key} (CPU-Z)", value)
        board.body.addWidget(kv)
        self.grid.add(board)

        bios = Card(tr("details.board.bios"), "spd")
        bios_kv = KeyValueGrid()
        bios_kv.add(tr("details.board.bios_brand"), d.get("bios_brand"))
        bios_kv.add(tr("details.board.bios_version"), d.get("bios_version") or info.board.bios_version, True)
        bios_kv.add(tr("details.board.bios_date"), d.get("bios_date") or info.board.bios_date)
        bios_kv.add("SMBIOS", d.get("smbios"), tip=tr("tip.smbios"))
        bios.body.addWidget(bios_kv)
        bios.body.addWidget(label(tr("details.board.bios_note"), "faint", wrap=True))
        self.grid.add(bios)

        pcie = Card(tr("details.board.graphics_bus"), "gpu")
        nvidia = next((g.get("nvidia") for g in info.details.get("gpus", []) if g.get("nvidia")), None)
        if nvidia:
            gen_now, gen_max = nvidia.get("pcie.link.gen.current"), nvidia.get("pcie.link.gen.max")
            width_now, width_max = nvidia.get("pcie.link.width.current"), nvidia.get("pcie.link.width.max")
            pcie_kv = KeyValueGrid()
            pcie_kv.add(tr("details.board.pcie_max"), f"PCIe {gen_max}.0 x{width_max}", True, tr("tip.pcie"))
            pcie_kv.add(tr("details.board.pcie_now"), f"PCIe {gen_now}.0 x{width_now}", tip=tr("tip.pcie_now"))
            pcie.body.addWidget(pcie_kv)
            pcie.body.addWidget(label(tr("details.board.pcie_note"), "faint", wrap=True))
        else:
            pcie.body.addWidget(label(tr("details.board.pcie_unknown"), "muted", wrap=True))
        self.grid.add(pcie)
        self.finish()


# ---------------------------------------------------------------------------
# Memory
# ---------------------------------------------------------------------------
TIMING_KEYS = [
    ("CAS# latency (CL)", "CL", "tip.cl"),
    ("RAS# to CAS# delay (tRCD)", "tRCD", "tip.trcd"),
    ("RAS# Precharge (tRP)", "tRP", "tip.trp"),
    ("Cycle Time (tRAS)", "tRAS", "tip.tras"),
    ("Bank Cycle Time (tRC)", "tRC", "tip.trc"),
    ("Command Rate (CR)", "CR", "tip.cr"),
]


class MemoryPage(DetailPage):
    read_requested = Signal()
    update_requested = Signal()

    def __init__(self, info: SystemInfo, cpuz_state: dict, db: HardwareDatabase | None = None, currency: str = "PLN") -> None:
        super().__init__(tr("details.memory.title"), tr("details.memory.intro"), "memory")
        if db:
            self.after_grid.append(LadderCard(tr("ladder.ram_title"), tr("ladder.ram_hint"),
                                              ladders.ram_ladder(info, cpuz_state.get("reading"), db, currency), currency, memory=True))
        panel = CpuzPanel(cpuz_state)
        panel.read_requested.connect(self.read_requested.emit)
        panel.update_requested.connect(self.update_requested.emit)
        self.layout_.addWidget(panel)

        ram = info.ram
        modules = info.details.get("modules", [])
        channels = info.details.get("channels", 0)
        general = Card(tr("details.memory.general"), "memory")
        general.body.addWidget(label(f"{fmt.mem_size(ram.installed_bytes or ram.usable_bytes)} {ram.memory_type}", "bigValue"))
        kv = KeyValueGrid()
        kv.add(tr("details.memory.type"), ram.memory_type, tip=tr("tip.mem_type"))
        kv.add(tr("details.memory.channels"), tr("details.memory.channels_value", count=channels) if channels else "", True, tr("tip.channels"))
        kv.add(tr("details.memory.modules"), tr("ram.slots_value", used=len(modules), total=ram.total_slots))
        kv.add(tr("details.memory.transfer"), f"{ram.configured_mhz} MT/s", tip=tr("tip.transfer"))
        kv.add(tr("details.memory.dram_freq"), f"{ram.configured_mhz / 2:.1f} MHz" if ram.configured_mhz else "", tip=tr("tip.dram_freq"))
        general.body.addWidget(kv)
        self.grid.add(general)

        timings = Card(tr("details.memory.timings"), "chart")
        exact = (cpuz_state.get("reading") or {}).get("memory", {})
        table = KeyValueGrid()
        if exact:
            timings.add_header_widget(Chip(tr("details.exact"), theme.ACCENT))
            for key, short, tip in TIMING_KEYS:
                if key in exact:
                    table.add(short, exact[key].replace(".0", ""), short == "CL", tr(tip))
            for key in ("Memory Frequency", "Uncore Frequency", "DRAM Frequency"):
                if key in exact:
                    table.add(key, exact[key])
            timings.body.addWidget(table)
            timings.body.addWidget(label(tr("details.memory.timings_exact_note"), "faint", wrap=True))
        else:
            timings.add_header_widget(Chip(tr("details.estimated"), theme.WARN))
            part = next((m["part_timings"] for m in modules if m.get("part_timings")), {})
            if part:
                table.add("CL", str(part["cl"]), True, tr("tip.cl"))
                table.add(tr("details.memory.rated"), f"{part['speed']} MT/s", tip=tr("tip.rated"))
                latency = part["cl"] * 2000 / part["speed"]
                table.add(tr("details.memory.latency"), f"{latency:.2f} ns", tip=tr("tip.latency"))
                timings.body.addWidget(table)
            timings.body.addWidget(label(tr("details.memory.timings_estimated_note"), "muted", wrap=True))
        self.grid.add(timings)
        self.finish()


# ---------------------------------------------------------------------------
# SPD
# ---------------------------------------------------------------------------
class SpdPage(DetailPage):
    read_requested = Signal()
    update_requested = Signal()

    def __init__(self, info: SystemInfo, cpuz_state: dict, hide_serials: bool) -> None:
        super().__init__(tr("details.spd.title"), tr("details.spd.intro"), "spd")
        self.grid = SpdGrid()  # SPD is the exception: equal heights, whole channel pairs per row
        panel = CpuzPanel(cpuz_state)
        panel.read_requested.connect(self.read_requested.emit)
        panel.update_requested.connect(self.update_requested.emit)
        self.layout_.addWidget(panel)

        spd = (cpuz_state.get("reading") or {}).get("spd", [])
        skip = {"Temperature Limit"}  # often garbage values, and it breaks the row alignment
        field_order = list(dict.fromkeys(key for module in spd for key in module["fields"] if key not in skip))
        for index, module in enumerate(info.details.get("modules", [])):
            card = Card(tr("details.spd.slot", slot=module["slot"] or index + 1), "spd")
            if module.get("form_factor"):
                card.add_header_widget(Chip(module["form_factor"]))
            card.body.addWidget(label(f"{module['size_gb']:.0f} GB · {module['manufacturer']} {module['part_number']}".strip(), "bigValue", wrap=True))
            kv = KeyValueGrid()
            kv.add(tr("details.spd.manufacturer"), module["manufacturer"])
            kv.add(tr("details.spd.part"), module["part_number"], tip=tr("tip.part"))
            kv.add(tr("details.spd.serial"), tr("common.hidden") if hide_serials else module["serial"])
            kv.add(tr("details.spd.size"), f"{module['size_gb']:.0f} GB")
            kv.add(tr("details.spd.speed"), f"{module['speed']} MT/s", tip=tr("tip.spd_speed"))
            kv.add(tr("details.spd.configured"), f"{module['configured']} MT/s", True)
            kv.add(tr("details.spd.voltage"), f"{module['voltage_mv'] / 1000:.2f} V" if module["voltage_mv"] else "", tip=tr("tip.spd_voltage"))
            kv.add(tr("details.spd.width"), f"{module['data_width']} bit" if module["data_width"] else "")
            if module.get("part_timings"):
                part = module["part_timings"]
                kv.add(tr("details.spd.part_rating"), f"{part['speed']} MT/s CL{part['cl']}", tip=tr("tip.part_rating"))
            card.body.addWidget(kv)

            exact = spd[index] if index < len(spd) else None
            if exact:
                card.body.addWidget(label(tr("details.from_cpuz").upper(), "cardTitle"))
                exact_kv = KeyValueGrid()
                # Same fields in the same order on every card, so modules line up row by row.
                for key in field_order:
                    value = exact["fields"].get(key, "—")
                    if key.lower().startswith("serial") and hide_serials:
                        value = tr("common.hidden")
                    exact_kv.add(key, value)
                card.body.addWidget(exact_kv)
                if exact["timings"]:
                    card.body.addWidget(label(tr("details.spd.profiles").upper(), "cardTitle"))
                    profiles = KeyValueGrid()
                    for key, value in cpuz.top_timings(exact["timings"]):
                        name = tr("details.spd.jedec_max") if key == "JEDEC" else key
                        profiles.add(name, value, key.startswith(("XMP", "EXPO")), tr("tip.profiles"))
                    card.body.addWidget(profiles)
            card.outer.addStretch(1)  # equal-height cards keep their content at the top
            self.grid.add(card)
        self.finish()


# ---------------------------------------------------------------------------
# Graphics
# ---------------------------------------------------------------------------
def _colored(text: str, color: str) -> str:
    return f"<span style='color:{color}'>{text}</span>"


def gpu_spec_cards(gpu: dict, vram_bytes: int = 0) -> list[Card]:
    """'Graphics chip' and 'Memory and bus' cards: live driver data first, reference specs second."""
    probe = gpu.get("probe") or {}
    specs = gpu_specs.load()
    vram_bytes = probe.get("vram_bytes") or vram_bytes
    spec = specs.match(gpu["name"], gpu.get("device_id", ""), probe.get("mem_type", ""), vram_bytes / 2 ** 30 if vram_bytes else None) or {}
    chip = spec.get("codename") or gpu_specs.chip_from_pci_name(specs.pci_name(gpu.get("device_id", "")))
    cards: list[Card] = []

    chip_kv = KeyValueGrid()
    chip_kv.add(tr("details.gpu.chip"), chip, True, tip=tr("tip.gpu_chip"))
    chip_kv.add(tr("details.gpu.architecture"), probe.get("architecture") or spec.get("architecture"))
    chip_kv.add(tr("details.gpu.process"), spec.get("process"), tip=tr("tip.gpu_process"))
    if spec.get("transistors_b"):
        chip_kv.add(tr("details.gpu.transistors"), tr("details.gpu.transistors_value", value=f"{spec['transistors_b']:g}"))
    if spec.get("die_mm2"):
        chip_kv.add(tr("details.gpu.die"), f"{spec['die_mm2']:g} mm²")
    chip_kv.add(tr("details.gpu.launch"), fmt.month_year(spec.get("launch", "")))
    shaders = probe.get("shaders") or spec.get("shaders")
    if shaders:
        name = tr("details.gpu.shaders_nv") if gpu.get("vendor") == "NVIDIA" else tr("details.gpu.shaders")
        chip_kv.add(name, f"{shaders:,}".replace(",", " "), tip=tr("tip.gpu_shaders"))
    if spec.get("compute_units"):
        chip_kv.add(tr("details.gpu.compute_units"), spec["compute_units"])
    if spec.get("xe_cores"):
        chip_kv.add(tr("details.gpu.xe_cores"), spec["xe_cores"])
    chip_kv.add("TMU", spec.get("tmus"), tip=tr("tip.gpu_tmu"))
    chip_kv.add("ROP", spec.get("rops"), tip=tr("tip.gpu_rop"))
    if spec.get("base_mhz"):
        boost = f" / {spec['boost_mhz']}" if spec.get("boost_mhz") else ""
        chip_kv.add(tr("details.gpu.ref_clock"), f"{spec['base_mhz']}{boost} MHz", tip=tr("tip.gpu_ref_clock"))
    if spec.get("tdp_w"):
        chip_kv.add(tr("details.gpu.tdp"), f"{spec['tdp_w']} W", tip=tr("tip.gpu_tdp"))
    if chip_kv._row:
        card = Card(tr("details.gpu.chip_card"), "gpu")
        card.body.addWidget(chip_kv)
        if spec:
            card.body.addWidget(label(tr("details.gpu.spec_source", model=spec["model"]), "faint", wrap=True))
        cards.append(card)

    mem_kv = KeyValueGrid()
    mem_kv.add(tr("details.gpu.mem_type"), probe.get("mem_type") or spec.get("mem_type"), True, tip=tr("tip.gpu_mem_type"))
    mem_kv.add(tr("details.gpu.mem_vendor"), probe.get("mem_vendor"), tip=tr("tip.gpu_mem_vendor"))
    width = probe.get("bus_width") or spec.get("bus_width")
    mem_kv.add(tr("details.gpu.bus_width"), f"{width} bit" if width else "", tip=tr("tip.gpu_bus_width"))
    if spec.get("bandwidth_gbs"):
        mem_kv.add(tr("details.gpu.bandwidth"), f"{spec['bandwidth_gbs']:g} GB/s", tip=tr("tip.gpu_bandwidth"))
    link = probe.get("pcie") or {}
    if link.get("width"):
        gen = gpu_probe.PCIE_GEN.get(link.get("gen", 0), "?")
        text = f"PCIe {gen} x{link['width']}"
        if link.get("max_width"):
            text += " " + tr("details.gpu.link_max", value=f"PCIe {gpu_probe.PCIE_GEN.get(link.get('max_gen', 0), '?')} x{link['max_width']}")
        if link["width"] < link.get("max_width", 0):
            text = _colored(text, theme.WARN)
        mem_kv.add(tr("details.gpu.link"), text, tip=tr("tip.gpu_link"))
    interface = re.sub(r"PCIe\s*(\d)(?:\.0)?\s*x?\s*(\d+)", r"PCIe \1.0 x\2", spec.get("bus_interface", ""))
    mem_kv.add(tr("details.gpu.card_interface"), interface, tip=tr("tip.gpu_card_interface"))
    if probe.get("rebar") is not None:
        state = _colored(tr("common.enabled"), theme.ACCENT) if probe["rebar"] else _colored(tr("common.disabled"), theme.WARN)
        mem_kv.add("Resizable BAR", state, tip=tr("tip.gpu_rebar"))
    mem_kv.add("Vulkan", probe.get("api"), tip=tr("tip.gpu_vulkan"))
    if mem_kv._row:
        card = Card(tr("details.gpu.memory_card"), "ram")
        card.body.addWidget(mem_kv)
        if link.get("gen") and link.get("max_gen") and link["gen"] < link["max_gen"]:
            card.body.addWidget(label(tr("details.gpu.link_idle"), "faint", wrap=True))
        cards.append(card)
    return cards


class GpuPage(DetailPage):
    def __init__(self, info: SystemInfo, analysis: Analysis | None = None, db: HardwareDatabase | None = None) -> None:
        super().__init__(tr("details.gpu.title"), tr("details.gpu.intro"), "gpu")
        if analysis and db:
            hint = tr("ladder.gpu_hint", res=fmt.resolution(analysis.width, analysis.height), cpu=analysis.cpu_name)
            if analysis.bottleneck == "cpu":
                hint += " " + tr("ladder.gpu_cpu_bound")
            self.after_grid.append(LadderCard(tr("ladder.gpu_title"), hint,
                                              ladders.gpu_ladder(analysis, db), analysis.currency))
        self.live_cards: dict[int, dict] = {}
        for index, gpu in enumerate(info.details.get("gpus", [])):
            basic = next((g for g in info.gpus if g.name == gpu["name"]), None)
            card = Card(tr("comp.gpu"), "gpu")
            card.add_header_widget(Chip(tr("gpu.integrated") if basic and basic.integrated else tr("gpu.dedicated")))
            card.body.addWidget(label(gpu["name"], "bigValue", wrap=True))
            kv = KeyValueGrid()
            kv.add(tr("details.gpu.vendor"), gpu["vendor"], tip=tr("tip.gpu_vendor"))
            kv.add(tr("details.gpu.board_vendor"), gpu["board_vendor"], tip=tr("tip.board_vendor"))
            kv.add(tr("details.gpu.device_id"), gpu["device_id"], tip=tr("tip.device_id"))
            kv.add(tr("details.gpu.subsystem"), gpu["subsystem"])
            kv.add(tr("details.gpu.revision"), gpu["revision"])
            kv.add(tr("gpu.vram"), fmt.mem_size(basic.vram_bytes) if basic and basic.vram_bytes else "", True)
            kv.add(tr("gpu.driver"), gpu["driver_version"])
            nvidia = gpu.get("nvidia") or {}
            probe = gpu.get("probe") or {}
            kv.add("VBIOS", nvidia.get("vbios_version") or probe.get("vbios") or probe.get("bios"), tip=tr("tip.vbios"))
            if nvidia.get("clocks.max.gr"):
                kv.add(tr("details.gpu.max_clock"), f"{nvidia['clocks.max.gr']} MHz", tip=tr("tip.gpu_max_clock"))
                kv.add(tr("details.gpu.max_mem_clock"), f"{nvidia['clocks.max.mem']} MHz", tip=tr("tip.gpu_mem_clock"))
            if nvidia.get("power.default_limit"):
                kv.add(tr("details.gpu.power_limit"), f"{float(nvidia['power.default_limit']):.0f} W (max {float(nvidia['power.max_limit'] or 0):.0f} W)", tip=tr("tip.power_limit"))
            card.body.addWidget(kv)
            self.grid.add(card)
            for extra in gpu_spec_cards(gpu, basic.vram_bytes if basic else 0):
                self.grid.add(extra)

            if nvidia:
                live = Card(tr("details.gpu.live"), "chart")
                live.body.addWidget(label(tr("details.gpu.live_note"), "faint", wrap=True))
                bars = {
                    "util": PerfBar(tr("details.gpu.utilization"), 0, "—"),
                    "clock": PerfBar(tr("details.gpu.clock"), 0, "—"),
                    "mem_clock": PerfBar(tr("details.gpu.mem_clock"), 0, "—"),
                    "vram": PerfBar(tr("details.gpu.vram_used"), 0, "—"),
                    "power": PerfBar(tr("details.gpu.power"), 0, "—"),
                    "temp": PerfBar(tr("details.gpu.temperature"), 0, "—"),
                    "fan": PerfBar(tr("details.gpu.fan"), 0, "—"),
                }
                for bar in bars.values():
                    live.body.addWidget(bar)
                self.live_cards[index] = bars
                self.grid.add(live)
            elif not basic or not basic.integrated:
                note = Card(tr("details.gpu.live"), "chart")
                note.body.addWidget(label(tr("details.gpu.live_unavailable"), "muted", wrap=True))
                self.grid.add(note)
        self.finish()

        self.process: QProcess | None = None
        if self.live_cards and nvidia_smi_path():
            self.timer = QTimer(self)
            self.timer.timeout.connect(self._poll)
            self.timer.start(2000)

    def _poll(self) -> None:
        if not self.isVisible() or (self.process and self.process.state() != QProcess.ProcessState.NotRunning):
            return
        self.process = QProcess(self)
        self.process.finished.connect(self._on_output)
        fields = "utilization.gpu,clocks.gr,clocks.max.gr,clocks.mem,clocks.max.mem,memory.used,memory.total,power.draw,power.limit,temperature.gpu,fan.speed"
        self.process.start(nvidia_smi_path(), [f"--query-gpu={fields}", "--format=csv,noheader,nounits"])

    def _on_output(self) -> None:
        text = bytes(self.process.readAllStandardOutput()).decode(errors="replace")
        for index, line in enumerate(text.strip().splitlines()):
            bars = self.live_cards.get(index)
            values = [v.strip() for v in line.split(",")]
            if not bars or len(values) < 11:
                continue
            number = [float(v) if v.replace(".", "", 1).isdigit() else 0.0 for v in values]
            util, clock, clock_max, mem, mem_max, used, total, power, limit, temp, fan = number
            bars["util"].set_value(util / 100, f"{util:.0f}%")
            bars["clock"].set_value(clock / clock_max if clock_max else 0, f"{clock:.0f} / {clock_max:.0f} MHz")
            bars["mem_clock"].set_value(mem / mem_max if mem_max else 0, f"{mem:.0f} / {mem_max:.0f} MHz")
            bars["vram"].set_value(used / total if total else 0, f"{used / 1024:.1f} / {total / 1024:.1f} GB")
            bars["power"].set_value(power / limit if limit else 0, f"{power:.0f} / {limit:.0f} W")
            bars["temp"].set_value(temp / 100, f"{temp:.0f} °C", theme.DANGER if temp > 83 else theme.WARN if temp > 75 else None)
            bars["fan"].set_value(fan / 100, f"{fan:.0f}%")

