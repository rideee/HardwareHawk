"""Overview page: hero summary, score gauge, FPS estimate and per-component cards."""

from __future__ import annotations

import datetime as dt

import psutil
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QScrollArea, QVBoxLayout, QWidget, QFrame

from ... import formatting as fmt
from ...hardware.models import SystemInfo
from ...i18n import tr
from ...upgrade.advisor import Analysis
from .. import theme
from ..widgets import (
    Card,
    ClickableCard,
    Chip,
    FpsChart,
    KeyValueGrid,
    MonitorShape,
    PerfBar,
    RamSlots,
    ResponsiveGrid,
    RingGauge,
    Sparkline,
    label,
    separator,
)


class OverviewPage(QScrollArea):
    def __init__(self, info: SystemInfo, analysis: Analysis, hide_pc_name: bool, navigate=None) -> None:
        super().__init__()
        self.navigate = navigate
        self.info = info
        self.analysis = analysis
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content.setObjectName("page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 28, 32, 32)
        layout.setSpacing(20)

        title_row = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title_box.addWidget(label(tr("overview.title"), "h1"))
        host = tr("common.hidden") if hide_pc_name else info.os.hostname
        title_box.addWidget(label(tr("overview.subtitle", host=host, date=info.scanned_at.replace("T", " ")), "muted"))
        title_row.addLayout(title_box)
        title_row.addStretch(1)
        layout.addLayout(title_row)

        layout.addWidget(self._hero())

        grid = ResponsiveGrid(min_column_width=420)
        grid.add(self._cpu_card())
        for gpu_card in self._gpu_cards():
            grid.add(gpu_card)
        grid.add(self._ram_card())
        grid.add(self._display_card())
        grid.add(self._storage_card())
        grid.add(self._board_card())
        grid.add(self._os_card())
        layout.addWidget(grid)
        layout.addStretch(1)
        self.setWidget(content)

        # Live CPU / RAM load in the hero section.
        psutil.cpu_percent(None)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)

    # -- hero ---------------------------------------------------------------
    def _hero(self) -> QFrame:
        a = self.analysis
        hero = QFrame()
        hero.setObjectName("hero")
        row = QHBoxLayout(hero)
        row.setContentsMargins(28, 24, 28, 24)
        row.setSpacing(32)

        gauge_box = QVBoxLayout()
        gauge_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        gauge_box.addWidget(RingGauge(a.score, tr("overview.score"), fmt.resolution(a.width, a.height)), 0, Qt.AlignmentFlag.AlignCenter)
        verdict = {"gpu": tr("bottleneck.gpu_short"), "cpu": tr("bottleneck.cpu_short"), "balanced": tr("bottleneck.balanced_short")}[a.bottleneck]
        chip = Chip(verdict, theme.WARN if a.bottleneck != "balanced" else theme.ACCENT)
        gauge_box.addWidget(chip, 0, Qt.AlignmentFlag.AlignCenter)
        row.addLayout(gauge_box)

        summary = QVBoxLayout()
        summary.setSpacing(8)
        summary.addWidget(label(tr("overview.your_pc"), "cardTitle"))
        cpu_line = label(f"<span style='color:{theme.ACCENT}'>CPU</span>&nbsp;&nbsp;{self.info.cpu.name}", "bigValue", wrap=True)
        gpu_line = label(f"<span style='color:{theme.ACCENT}'>GPU</span>&nbsp;&nbsp;{self.info.primary_gpu.name}", "bigValue", wrap=True)
        ram = self.info.ram
        ram_line = label(
            f"<span style='color:{theme.ACCENT}'>RAM</span>&nbsp;&nbsp;{fmt.mem_size(ram.installed_bytes or ram.usable_bytes)} {ram.memory_type} "
            f"<span style='color:{theme.MUTED}'>@ {ram.configured_mhz} MT/s</span>",
            "bigValue",
        )
        for widget in (cpu_line, gpu_line, ram_line):
            summary.addWidget(widget)
        summary.addSpacing(6)

        load_row = QHBoxLayout()
        load_row.setSpacing(18)
        self.cpu_bar = PerfBar(tr("overview.cpu_load"), 0, "0%")
        self.ram_bar = PerfBar(tr("overview.ram_load"), 0, "0%")
        self.cpu_spark, self.ram_spark = Sparkline(), Sparkline(color=theme.ACCENT_2)
        for bar, spark in ((self.cpu_bar, self.cpu_spark), (self.ram_bar, self.ram_spark)):
            box = QVBoxLayout()
            box.setSpacing(2)
            box.addWidget(bar)
            box.addWidget(spark)
            load_row.addLayout(box)
        summary.addLayout(load_row)
        summary.addStretch(1)
        row.addLayout(summary, 3)

        fps_box = QVBoxLayout()
        fps_box.setSpacing(10)
        fps_box.addWidget(label(tr("overview.fps_title"), "cardTitle"))
        rows = [(name, fmt.resolution(w, h), fps) for name, w, h, fps in a.fps_by_resolution]
        native = next((name for name, w, h, _ in a.fps_by_resolution if w == a.width and h == a.height), None)
        fps_box.addWidget(FpsChart(rows, highlight=native))
        fps_box.addWidget(label(tr("overview.fps_note"), "faint", wrap=True))
        fps_box.addStretch(1)
        row.addLayout(fps_box, 3)
        return hero

    def _tick(self) -> None:
        cpu = psutil.cpu_percent(None)
        ram = psutil.virtual_memory()
        self.cpu_bar.set_value(cpu / 100, f"{cpu:.0f}%")
        self.ram_bar.set_value(ram.percent / 100, f"{ram.percent:.0f}% · {fmt.mem_size(ram.used)}")
        self.cpu_spark.push(cpu)
        self.ram_spark.push(ram.percent)

    # -- component cards ----------------------------------------------------
    def _card(self, title: str, icon_name: str, target: str) -> Card:
        """Component card; clickable (opens the detail tab) when navigation is available."""
        if not self.navigate:
            return Card(title, icon_name)
        card = ClickableCard(title, icon_name, tr("overview.details"))
        card.setToolTip(tr("overview.click_hint"))
        card.clicked.connect(lambda: self.navigate(target))
        return card

    def _cpu_card(self) -> Card:
        cpu, a = self.info.cpu, self.analysis
        card = self._card(tr("comp.cpu"), "cpu", "cpu")
        if cpu.socket:
            card.add_header_widget(Chip(a.cpu_socket or cpu.socket))
        card.body.addWidget(label(cpu.name, "bigValue", wrap=True))
        known = "" if a.cpu_known else " *"
        card.body.addWidget(PerfBar(tr("perf.gaming_index") + known, a.cpu_index / 100, f"{a.cpu_index:.0f} / 100"))
        kv = KeyValueGrid()
        kv.add(tr("cpu.cores"), tr("cpu.cores_value", cores=cpu.cores, threads=cpu.threads))
        kv.add(tr("cpu.base_clock"), fmt.mhz(cpu.base_clock_mhz))
        kv.add(tr("cpu.l2"), f"{cpu.l2_kb / 1024:.0f} MB" if cpu.l2_kb else "")
        kv.add(tr("cpu.l3"), f"{cpu.l3_kb / 1024:.0f} MB" if cpu.l3_kb else "", accent=cpu.l3_kb >= 65536)
        kv.add(tr("cpu.socket"), cpu.socket)
        kv.add(tr("cpu.arch"), cpu.architecture)
        kv.add(tr("perf.cpu_limit"), f"~{a.cpu_cap:.0f} FPS")
        card.body.addWidget(kv)
        if not a.cpu_known:
            card.body.addWidget(label(tr("perf.estimated_note"), "faint", wrap=True))
        return card

    def _gpu_cards(self) -> list[Card]:
        cards = []
        primary = self.info.primary_gpu
        for gpu in self.info.gpus or [primary]:
            card = self._card(tr("comp.gpu"), "gpu", "gpu")
            card.add_header_widget(Chip(tr("gpu.integrated") if gpu.integrated else tr("gpu.dedicated"), theme.INFO if gpu.integrated else theme.ACCENT))
            card.body.addWidget(label(gpu.name, "bigValue", wrap=True))
            if gpu is primary:
                a = self.analysis
                known = "" if a.gpu_known else " *"
                card.body.addWidget(PerfBar(tr("perf.gaming_index") + known, a.gpu_index / 100, f"{a.gpu_index:.0f} / 100"))
            kv = KeyValueGrid()
            kv.add(tr("gpu.vendor"), gpu.vendor)
            kv.add(tr("gpu.vram"), fmt.mem_size(gpu.vram_bytes) if gpu.vram_bytes else "", accent=True)
            kv.add(tr("gpu.driver"), gpu.driver_version)
            kv.add(tr("gpu.driver_date"), gpu.driver_date)
            if gpu is primary:
                kv.add(tr("perf.gpu_limit"), f"~{self.analysis.gpu_cap:.0f} FPS @ {fmt.resolution(self.analysis.width, self.analysis.height)}")
            card.body.addWidget(kv)
            cards.append(card)
        return cards

    def _ram_card(self) -> Card:
        ram = self.info.ram
        card = self._card(tr("comp.ram"), "ram", "memory")
        if ram.memory_type:
            card.add_header_widget(Chip(ram.memory_type))
        card.add_header_widget(Chip(tr("ram.channel_" + ram.channel_mode), theme.WARN if ram.channel_mode == "single" else theme.ACCENT))
        card.body.addWidget(label(f"{fmt.mem_size(ram.installed_bytes or ram.usable_bytes)} {ram.memory_type}", "bigValue"))
        card.body.addWidget(RamSlots([fmt.mem_size(m.capacity_bytes) for m in ram.modules], ram.total_slots))
        kv = KeyValueGrid()
        kv.add(tr("ram.speed"), f"{ram.configured_mhz} MT/s", accent=True)
        if ram.rated_mhz and ram.rated_mhz != ram.configured_mhz:
            kv.add(tr("ram.rated"), f"{ram.rated_mhz} MT/s")
        kv.add(tr("ram.slots"), tr("ram.slots_value", used=len(ram.modules), total=ram.total_slots))
        kv.add(tr("ram.usable"), fmt.mem_size(ram.usable_bytes))
        if ram.modules:
            first = ram.modules[0]
            kv.add(tr("ram.module"), f"{first.manufacturer} {first.part_number}".strip())
        card.body.addWidget(kv)
        return card

    def _display_card(self) -> Card:
        card = Card(tr("comp.display"), "monitor")
        displays = self.info.displays
        if len(displays) > 1:
            card.add_header_widget(Chip(tr("display.count", count=len(displays))))
        for index, d in enumerate(displays):
            if index:
                card.body.addWidget(separator())
            head = QHBoxLayout()
            head.addWidget(label(d.name, "bigValue", wrap=True), 1)
            if d.primary:
                head.addWidget(Chip(tr("display.primary")))
            card.body.addLayout(head)
            card.body.addWidget(MonitorShape(d.width, d.height, f"{fmt.resolution(d.width, d.height)} · {d.refresh_hz} Hz"))
            kv = KeyValueGrid()
            kv.add(tr("display.resolution"), fmt.resolution(d.width, d.height), accent=True)
            kv.add(tr("display.refresh"), f"{d.refresh_hz} Hz" + (f"  ({tr('display.max')} {d.max_refresh_hz} Hz)" if d.max_refresh_hz > d.refresh_hz else ""))
            kv.add(tr("display.size"), f'{d.diagonal_in:.1f}"' if d.diagonal_in else "")
            kv.add(tr("display.scale"), f"{d.scale_pct}%")
            kv.add(tr("display.aspect"), _aspect(d.width, d.height))
            kv.add(tr("display.color"), f"{d.bits_per_pixel}-bit" if d.bits_per_pixel else "")
            card.body.addWidget(kv)
        if not displays:
            card.body.addWidget(label(tr("common.unknown"), "muted"))
        return card

    def _storage_card(self) -> Card:
        card = Card(tr("comp.storage"), "disk")
        total = sum(d.size_bytes for d in self.info.disks)
        card.add_header_widget(Chip(fmt.size(total)))
        for index, disk in enumerate(self.info.disks):
            if index:
                card.body.addWidget(separator())
            head = QHBoxLayout()
            head.setSpacing(6)
            head.addWidget(label(disk.model, "kvValue", wrap=True), 1)
            if disk.is_system:
                head.addWidget(Chip(tr("storage.system"), theme.INFO))
            media_color = theme.DANGER if disk.media == "HDD" else theme.ACCENT
            head.addWidget(Chip(disk.media, media_color))
            if disk.bus:
                head.addWidget(Chip(disk.bus, theme.ACCENT_2))
            card.body.addLayout(head)
            for volume in disk.volumes:
                used = volume.total_bytes - volume.free_bytes
                fraction = used / volume.total_bytes if volume.total_bytes else 0
                color = theme.DANGER if fraction > 0.9 else theme.WARN if fraction > 0.8 else None
                card.body.addWidget(
                    PerfBar(f"{volume.letter}:  {fmt.size(volume.total_bytes)}", fraction, tr("storage.free", free=fmt.size(volume.free_bytes)), color, height=6)
                )
            if not disk.volumes:
                card.body.addWidget(label(fmt.size(disk.size_bytes), "muted"))
        return card

    def _board_card(self) -> Card:
        board = self.info.board
        card = self._card(tr("comp.board"), "board", "board")
        if board.chipset:
            card.add_header_widget(Chip(board.chipset))
        card.body.addWidget(label(board.product or tr("common.unknown"), "bigValue", wrap=True))
        kv = KeyValueGrid()
        kv.add(tr("board.manufacturer"), board.manufacturer)
        kv.add(tr("board.chipset"), board.chipset)
        kv.add(tr("board.bios"), board.bios_version)
        kv.add(tr("board.bios_date"), board.bios_date)
        card.body.addWidget(kv)
        return card

    def _os_card(self) -> Card:
        os_info = self.info.os
        card = Card(tr("comp.os"), "os")
        card.body.addWidget(label(os_info.name, "bigValue"))
        kv = KeyValueGrid()
        kv.add(tr("os.version"), os_info.version)
        kv.add(tr("os.build"), os_info.build)
        kv.add(tr("os.arch"), os_info.architecture)
        if os_info.boot_time:
            uptime = dt.datetime.now() - dt.datetime.fromtimestamp(os_info.boot_time)
            hours = int(uptime.total_seconds() // 3600)
            kv.add(tr("os.uptime"), tr("os.uptime_value", days=hours // 24, hours=hours % 24))
        card.body.addWidget(kv)
        return card


def _aspect(width: int, height: int) -> str:
    if not width or not height:
        return ""
    ratio = width / height
    known = {16 / 9: "16:9", 16 / 10: "16:10", 21 / 9: "21:9", 32 / 9: "32:9", 4 / 3: "4:3", 3 / 2: "3:2", 5 / 4: "5:4"}
    best = min(known, key=lambda r: abs(r - ratio))
    if abs(best - ratio) < 0.06:
        return known[best]
    # Ultrawide 3440x1440 is marketed as 21:9 even though the exact ratio is 43:18.
    return "21:9" if 2.3 < ratio < 2.45 else f"{ratio:.2f}:1"
