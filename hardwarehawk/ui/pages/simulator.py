"""Simulator tab: pick every component by hand and let HardwareHawk analyse that computer."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ... import formatting as fmt
from ...i18n import tr
from ...upgrade import simulation as sim
from ...upgrade.database import HardwareDatabase
from .. import icons, theme
from ..widgets import Card, Chip, label


def searchable_combo(items: list[tuple[str, str]], current: str) -> QComboBox:
    """Editable combo with "contains" completion - type part of a name to find it."""
    combo = QComboBox()
    combo.setEditable(True)
    combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
    combo.setMinimumWidth(320)
    combo.setMaxVisibleItems(18)
    for text, data in items:
        combo.addItem(text, data)
    completer = QCompleter(combo.model(), combo)
    completer.setFilterMode(Qt.MatchFlag.MatchContains)
    completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
    combo.setCompleter(completer)
    combo.setCurrentIndex(max(0, combo.findData(current)))
    return combo


def plain_combo(items: list[tuple[str, object]], current) -> QComboBox:
    combo = QComboBox()
    for text, data in items:
        combo.addItem(text, data)
    combo.setCurrentIndex(max(0, combo.findData(current)))
    return combo


class SimulatorPage(QScrollArea):
    apply_requested = Signal(dict)
    disable_requested = Signal()
    reset_requested = Signal()

    def __init__(self, db: HardwareDatabase, config: dict, active: bool) -> None:
        super().__init__()
        self.db = db
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content.setObjectName("page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 28, 32, 32)
        layout.setSpacing(18)
        layout.addWidget(label(tr("sim.title"), "h1"))

        intro = QFrame()
        intro.setObjectName("subcard")
        intro_row = QHBoxLayout(intro)
        intro_row.setContentsMargins(16, 12, 16, 12)
        mark = label()
        mark.setPixmap(icons.pixmap("play", theme.ACCENT, 26))
        intro_row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.addWidget(label(tr("details.what_is").upper(), "cardTitle"))
        texts.addWidget(label(tr("sim.intro"), wrap=True))
        intro_row.addLayout(texts, 1)
        layout.addWidget(intro)

        status = QFrame()
        status.setObjectName("subcard")
        status.setStyleSheet(f"QFrame#subcard {{ border: 1px solid {theme.WARN if active else theme.BORDER}; }}")
        status_row = QHBoxLayout(status)
        status_row.setContentsMargins(16, 12, 16, 12)
        status_row.addWidget(Chip(tr("sim.on") if active else tr("sim.off"), theme.WARN if active else theme.FAINT))
        status_row.addWidget(label(tr("sim.on_text") if active else tr("sim.off_text"), wrap=True), 1)
        if active:
            off = QPushButton(tr("sim.disable"))
            off.clicked.connect(self.disable_requested.emit)
            status_row.addWidget(off)
        layout.addWidget(status)

        # -- processor & graphics ---------------------------------------------------
        cpus = sorted(db.cpus, key=lambda c: -c["index"])
        gpus = sorted(db.gpus, key=lambda g: -g["index"])
        main = Card(tr("sim.main"), "cpu")
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(10)
        self.cpu = searchable_combo([(f"{c['name']}  ·  {c.get('socket') or '?'}  ·  {c['index']:.0f}", c["name"]) for c in cpus], config.get("cpu", ""))
        self.gpu = searchable_combo([(f"{g['name']}  ·  {g.get('vram_gb') or '?'} GB  ·  {g['index']:.0f}", g["name"]) for g in gpus], config.get("gpu", ""))
        self._row(grid, 0, tr("sim.cpu"), self.cpu, tr("sim.cpu_hint"))
        self._row(grid, 1, tr("sim.gpu"), self.gpu, tr("sim.gpu_hint"))
        main.body.addLayout(grid)
        layout.addWidget(main)

        # -- memory ------------------------------------------------------------------
        memory = Card(tr("sim.memory"), "memory")
        mem_grid = QGridLayout()
        mem_grid.setHorizontalSpacing(18)
        mem_grid.setVerticalSpacing(10)
        self.ram_gb = plain_combo([(f"{v} GB", v) for v in (4, 8, 12, 16, 24, 32, 48, 64, 96, 128)], config.get("ram_gb", 16))
        self.ram_type = plain_combo([(t, t) for t in sim.RAM_SPEEDS], config.get("ram_type", "DDR4"))
        self.ram_speed = QComboBox()
        self.ram_modules = plain_combo([(tr("sim.modules_value", n=n), n) for n in (1, 2, 4)], config.get("ram_modules", 2))
        self.xmp = QCheckBox(tr("sim.xmp"))
        self.xmp.setChecked(bool(config.get("xmp", True)))
        self.ram_type.currentIndexChanged.connect(lambda: self._fill_speeds(None))
        self._fill_speeds(config.get("ram_speed"))
        self._row(mem_grid, 0, tr("sim.ram_size"), self.ram_gb)
        self._row(mem_grid, 1, tr("sim.ram_type"), self.ram_type)
        self._row(mem_grid, 2, tr("sim.ram_speed"), self.ram_speed, tr("sim.ram_speed_hint"))
        self._row(mem_grid, 3, tr("sim.ram_modules"), self.ram_modules, tr("sim.ram_modules_hint"))
        mem_grid.addWidget(self.xmp, 4, 1)
        memory.body.addLayout(mem_grid)
        layout.addWidget(memory)

        # -- monitor & storage -----------------------------------------------------------
        other = Card(tr("sim.other"), "monitor")
        other_grid = QGridLayout()
        other_grid.setHorizontalSpacing(18)
        other_grid.setVerticalSpacing(10)
        current_res = (config.get("width", 1920), config.get("height", 1080))
        resolutions = sim.RESOLUTIONS if current_res in sim.RESOLUTIONS else sim.RESOLUTIONS + [current_res]
        self.resolution = plain_combo([(fmt.resolution(w, h), f"{w}x{h}") for w, h in resolutions], f"{current_res[0]}x{current_res[1]}")
        rates = sorted(set(sim.REFRESH_RATES + [config.get("refresh", 60)]))
        self.refresh = plain_combo([(f"{r} Hz", r) for r in rates], config.get("refresh", 60))
        self.storage = plain_combo([(tr("sim.storage_nvme"), "nvme"), (tr("sim.storage_sata"), "sata"), (tr("sim.storage_hdd"), "hdd")], config.get("storage", "nvme"))
        self.free = QSpinBox()
        self.free.setRange(5, 20000)
        self.free.setSingleStep(50)
        self.free.setSuffix(" GB")
        self.free.setValue(int(config.get("free_gb", 500)))
        self._row(other_grid, 0, tr("sim.resolution"), self.resolution)
        self._row(other_grid, 1, tr("sim.refresh"), self.refresh)
        self._row(other_grid, 2, tr("sim.storage"), self.storage)
        self._row(other_grid, 3, tr("sim.free"), self.free)
        other.body.addLayout(other_grid)
        layout.addWidget(other)

        buttons = QHBoxLayout()
        apply = QPushButton(tr("sim.apply"))
        apply.setObjectName("primary")
        apply.setIcon(icons.icon("play", "#06231C"))
        apply.clicked.connect(lambda: self.apply_requested.emit(self.config()))
        reset = QPushButton(tr("sim.reset"))
        reset.setObjectName("ghost")
        reset.setIcon(icons.icon("refresh", theme.MUTED))
        reset.clicked.connect(self.reset_requested.emit)
        buttons.addWidget(apply)
        buttons.addWidget(reset)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        layout.addWidget(label(tr("sim.note"), "faint", wrap=True))
        layout.addStretch(1)
        self.setWidget(content)

    @staticmethod
    def _row(grid: QGridLayout, row: int, title: str, widget: QWidget, hint: str = "") -> None:
        grid.addWidget(label(title, "kvKey"), row, 0)
        grid.addWidget(widget, row, 1)
        if hint:
            grid.addWidget(label(hint, "faint", wrap=True), row, 2)
        grid.setColumnStretch(2, 1)

    def _fill_speeds(self, wanted) -> None:
        ram_type = self.ram_type.currentData()
        previous = wanted or self.ram_speed.currentData()
        self.ram_speed.clear()
        speeds = sim.RAM_SPEEDS.get(ram_type, [])
        for speed in speeds:
            self.ram_speed.addItem(f"{speed} MT/s", speed)
        index = self.ram_speed.findData(previous)
        self.ram_speed.setCurrentIndex(index if index >= 0 else min(len(speeds) - 1, 2))

    def config(self) -> dict:
        width, height = (int(v) for v in self.resolution.currentData().split("x"))
        cpu = self.cpu.currentData() if self.cpu.findText(self.cpu.currentText()) >= 0 else self.cpu.itemData(max(0, self.cpu.findText(self.cpu.currentText(), Qt.MatchFlag.MatchContains)))
        gpu = self.gpu.currentData() if self.gpu.findText(self.gpu.currentText()) >= 0 else self.gpu.itemData(max(0, self.gpu.findText(self.gpu.currentText(), Qt.MatchFlag.MatchContains)))
        return {
            "cpu": cpu, "gpu": gpu, "ram_gb": self.ram_gb.currentData(), "ram_type": self.ram_type.currentData(),
            "ram_speed": self.ram_speed.currentData(), "ram_modules": self.ram_modules.currentData(), "xmp": self.xmp.isChecked(),
            "width": width, "height": height, "refresh": self.refresh.currentData(), "storage": self.storage.currentData(),
            "free_gb": self.free.value(),
        }
