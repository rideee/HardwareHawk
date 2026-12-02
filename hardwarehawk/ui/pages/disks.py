"""Disk analysis tool: pick drives, scan them on demand, see what takes the space.

Scanning never starts on its own (it would make the program heavy) and is strictly
read-only - HardwareHawk only lists files, it never moves or deletes anything.
"""

from __future__ import annotations

import datetime as dt
import os
import subprocess
import threading

from PySide6.QtCore import QObject, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QFrame, QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from ... import formatting as fmt
from ...analysis.diskscan import ScanResult, scan
from ...hardware.models import SystemInfo
from ...i18n import tr
from .. import icons, theme
from ..widgets import Card, Chip, PerfBar, clear_layout, label

CATEGORY_COLORS = {
    "games": theme.ACCENT, "video": "#5AB8FF", "images": "#B48CFF", "audio": "#FF8FB1", "archives": "#FFB547",
    "disk_images": "#FF7A59", "installers": "#C9A227", "programs": theme.ACCENT_2, "documents": "#8BD17C",
    "databases": "#7A8699", "ai_models": "#E86BE8", "system": theme.DANGER, "other": "#4A5568",
}
HOTSPOT_MIN_BYTES = 300 * 1000 ** 2


class DiskScanController(QObject):
    """Owns the scan threads and results so they survive page rebuilds (language change etc.)."""

    progress = Signal(str, object, object, str)  # letter, files, bytes (can exceed 32 bits), current folder
    finished = Signal(str, object)  # letter, ScanResult
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.selected: set[str] | None = None
        self.results: dict[str, ScanResult] = {}
        self.live: dict[str, tuple[int, int, str]] = {}
        self._cancel: dict[str, threading.Event] = {}
        self.finished.connect(self._store)

    @property
    def running(self) -> bool:
        return bool(self._cancel)

    def is_running(self, letter: str) -> bool:
        return letter in self._cancel

    def start(self, letters: list[str]) -> None:
        for letter in letters:
            if letter in self._cancel:
                continue
            event = threading.Event()
            self._cancel[letter] = event
            self.live[letter] = (0, 0, f"{letter}:\\")
            threading.Thread(target=self._work, args=(letter, event), daemon=True).start()
        self.changed.emit()

    def stop(self) -> None:
        for event in self._cancel.values():
            event.set()

    def _work(self, letter: str, event: threading.Event) -> None:
        def report(files: int, size: int, path: str) -> None:
            self.progress.emit(letter, files, size, path)

        result = scan(f"{letter}:\\", event, report)
        self.finished.emit(letter, result)

    def _store(self, letter: str, result: ScanResult) -> None:
        self._cancel.pop(letter, None)
        self.live.pop(letter, None)
        self.results[letter] = result
        self.changed.emit()


class DonutChart(QWidget):
    """Category share as a ring with the total in the middle."""

    def __init__(self, parts: list[tuple[str, int, str]], total: int) -> None:
        super().__init__()
        self.parts, self.total = parts, total
        self.setFixedSize(190, 190)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(14, 14, self.width() - 28, self.height() - 28)
        painter.setPen(QPen(QColor(theme.SURFACE_3), 22))
        painter.drawArc(rect, 0, 360 * 16)
        start = 90 * 16
        whole = sum(size for _, size, _ in self.parts) or 1
        for _, size, color in self.parts:
            span = -int(360 * 16 * size / whole)
            painter.setPen(QPen(QColor(color), 22, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            painter.drawArc(rect, start, span)
            start += span
        painter.setPen(QColor(theme.TEXT))
        font = QFont(self.font())
        font.setPixelSize(20)
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(rect.adjusted(0, -10, 0, -10), Qt.AlignmentFlag.AlignCenter, fmt.size(self.total))
        font.setPixelSize(11)
        font.setWeight(QFont.Weight.Normal)
        painter.setFont(font)
        painter.setPen(QColor(theme.MUTED))
        painter.drawText(rect.adjusted(0, 26, 0, 26), Qt.AlignmentFlag.AlignCenter, tr("disks.scanned"))


def show_in_explorer(path: str) -> None:
    subprocess.Popen(["explorer", "/select,", os.path.normpath(path)], creationflags=subprocess.CREATE_NO_WINDOW)


class DiskAnalyzerPage(QScrollArea):
    def __init__(self, info: SystemInfo, controller: DiskScanController) -> None:
        super().__init__()
        self.info, self.controller = info, controller
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.volumes = [(v, d) for d in info.disks for v in d.volumes if v.letter]
        if controller.selected is None:
            controller.selected = {v.letter for v, d in self.volumes if d.is_system}

        content = QWidget()
        content.setObjectName("page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 28, 32, 32)
        layout.setSpacing(18)
        layout.addWidget(label(tr("disks.title"), "h1"))
        layout.addWidget(self._intro())

        picker = Card(tr("disks.pick"), "disk")
        picker.body.addWidget(label(tr("disks.pick_hint"), "faint", wrap=True))
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(10)
        self.checks: dict[str, QCheckBox] = {}
        self.progress_labels: dict[str, QWidget] = {}
        for row, (volume, disk) in enumerate(self.volumes):
            check = QCheckBox(f"{volume.letter}:")
            check.setChecked(volume.letter in controller.selected)
            check.toggled.connect(lambda on, letter=volume.letter: self._toggle(letter, on))
            self.checks[volume.letter] = check
            grid.addWidget(check, row, 0)
            grid.addWidget(label(f"<b>{disk.model}</b> <span style='color:{theme.FAINT}'>· {disk.media}"
                                 f"{' · ' + disk.bus if disk.bus else ''}{' · ' + tr('storage.system') if disk.is_system else ''}</span>"), row, 1)
            used = volume.total_bytes - volume.free_bytes
            bar = PerfBar(tr("disks.used_of", used=fmt.size(used), total=fmt.size(volume.total_bytes)),
                          used / volume.total_bytes if volume.total_bytes else 0, tr("storage.free", free=fmt.size(volume.free_bytes)), height=6)
            bar.setMinimumWidth(260)
            grid.addWidget(bar, row, 2)
            status = label("", "faint")
            self.progress_labels[volume.letter] = status
            grid.addWidget(status, row, 3)
        grid.setColumnStretch(2, 1)
        picker.body.addLayout(grid)

        buttons = QHBoxLayout()
        self.start_btn = QPushButton(tr("disks.analyse"))
        self.start_btn.setObjectName("primary")
        self.start_btn.setIcon(icons.icon("chart", "#06231C"))
        self.start_btn.clicked.connect(self._start)
        self.stop_btn = QPushButton(tr("disks.stop"))
        self.stop_btn.clicked.connect(controller.stop)
        buttons.addWidget(self.start_btn)
        buttons.addWidget(self.stop_btn)
        buttons.addStretch(1)
        buttons.addWidget(label(tr("disks.readonly"), "faint"))
        picker.body.addLayout(buttons)
        layout.addWidget(picker)

        self.results_box = QVBoxLayout()
        self.results_box.setSpacing(18)
        layout.addLayout(self.results_box)
        layout.addStretch(1)
        self.setWidget(content)

        controller.progress.connect(self._on_progress)
        controller.changed.connect(self._refresh)
        self._refresh()

    def _intro(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("subcard")
        row = QHBoxLayout(frame)
        row.setContentsMargins(16, 12, 16, 12)
        mark = label()
        mark.setPixmap(icons.pixmap("disk", theme.ACCENT, 26))
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.addWidget(label(tr("details.what_is").upper(), "cardTitle"))
        texts.addWidget(label(tr("disks.intro"), wrap=True))
        row.addLayout(texts, 1)
        return frame

    def _toggle(self, letter: str, on: bool) -> None:
        (self.controller.selected.add if on else self.controller.selected.discard)(letter)
        self._update_buttons()

    def _start(self) -> None:
        letters = [letter for letter in self.checks if letter in self.controller.selected]
        if letters:
            self.controller.start(letters)

    def _update_buttons(self) -> None:
        self.start_btn.setEnabled(not self.controller.running and bool(self.controller.selected))
        self.stop_btn.setEnabled(self.controller.running)
        for check in self.checks.values():
            check.setEnabled(not self.controller.running)

    def _on_progress(self, letter: str, files: int, size: int, path: str) -> None:
        status = self.progress_labels.get(letter)
        if status is not None:
            status.setText(tr("disks.progress", files=f"{files:,}".replace(",", " "), size=fmt.size(size)))
            status.setToolTip(path)

    def _refresh(self) -> None:
        self._update_buttons()
        for letter, status in self.progress_labels.items():
            if self.controller.is_running(letter):
                status.setStyleSheet(f"color:{theme.ACCENT};")
                if not status.text():
                    status.setText(tr("disks.starting"))
            elif letter in self.controller.results:
                result = self.controller.results[letter]
                status.setStyleSheet(f"color:{theme.WARN if result.cancelled else theme.FAINT};")
                status.setText(tr("disks.done_cancelled") if result.cancelled else tr("disks.done", seconds=f"{result.seconds:.0f}"))
            else:
                status.setText("")
        clear_layout(self.results_box)
        for volume, disk in self.volumes:
            result = self.controller.results.get(volume.letter)
            if result:
                self.results_box.addWidget(self._result_card(volume, disk, result))

    # -- results ------------------------------------------------------------------
    def _result_card(self, volume, disk, result: ScanResult) -> Card:
        card = Card(tr("disks.result_title", letter=volume.letter, model=disk.model), "disk")
        if result.cancelled:
            card.add_header_widget(Chip(tr("disks.partial"), theme.WARN))
        summary = tr("disks.summary", size=fmt.size(result.bytes), files=f"{result.files:,}".replace(",", " "),
                     folders=f"{result.folders:,}".replace(",", " "), seconds=f"{result.seconds:.0f}")
        if result.skipped:
            summary += " " + tr("disks.skipped", count=result.skipped)
        card.body.addWidget(label(summary, "muted", wrap=True))

        charts = QHBoxLayout()
        charts.setSpacing(28)
        parts = sorted(((name, size) for name, size in result.categories.items() if size > 0), key=lambda kv: -kv[1])
        donut = DonutChart([(n, s, CATEGORY_COLORS.get(n, theme.FAINT)) for n, s in parts], result.bytes)
        charts.addWidget(donut, 0, Qt.AlignmentFlag.AlignTop)
        legend = QGridLayout()
        legend.setHorizontalSpacing(12)
        legend.setVerticalSpacing(4)
        for row, (name, size) in enumerate(parts[:12]):
            legend.addWidget(label(f"<span style='color:{CATEGORY_COLORS.get(name, theme.FAINT)}'>■</span> {tr('cat.' + name)}"), row, 0)
            legend.addWidget(label(fmt.size(size), "kvValue"), row, 1, Qt.AlignmentFlag.AlignRight)
            share = size / result.bytes * 100 if result.bytes else 0
            legend.addWidget(label(f"{share:.0f}%", "faint"), row, 2, Qt.AlignmentFlag.AlignRight)
        legend_box = QVBoxLayout()
        legend_box.addWidget(label(tr("disks.by_type").upper(), "cardTitle"))
        legend_box.addLayout(legend)
        legend_box.addStretch(1)
        charts.addLayout(legend_box)

        folders_box = QVBoxLayout()
        folders_box.setSpacing(4)
        folders_box.addWidget(label(tr("disks.by_folder").upper(), "cardTitle"))
        folders = sorted(result.top_folders.items(), key=lambda kv: -kv[1])[:8]
        top_size = folders[0][1] if folders else 1
        for name, size in folders:
            title = tr("disks.root_files") if name == "(root files)" else f"{volume.letter}:\\{name}"
            folders_box.addWidget(PerfBar(title, size / top_size, fmt.size(size), height=6))
        subs = sorted(result.sub_folders.items(), key=lambda kv: -kv[1])[:6]
        if subs:
            folders_box.addSpacing(6)
            folders_box.addWidget(label(tr("disks.biggest_subfolders").upper(), "cardTitle"))
            for name, size in subs:
                folders_box.addWidget(PerfBar(f"{volume.letter}:\\{name}", size / top_size, fmt.size(size), theme.ACCENT_2, height=5))
        folders_box.addStretch(1)
        charts.addLayout(folders_box, 1)
        card.body.addLayout(charts)

        hotspots = sorted(((k, v) for k, v in result.hotspots.items() if v >= HOTSPOT_MIN_BYTES), key=lambda kv: -kv[1])
        if hotspots:
            card.body.addWidget(label(tr("disks.hotspots").upper(), "cardTitle"))
            card.body.addWidget(label(tr("disks.hotspots_hint"), "faint", wrap=True))
            spots = QGridLayout()
            spots.setHorizontalSpacing(18)
            spots.setVerticalSpacing(4)
            for row, (key, size) in enumerate(hotspots):
                name = label(f"<b>{tr('hot.' + key.replace('.', '_'))}</b>")
                spots.addWidget(name, row, 0)
                spots.addWidget(label(fmt.size(size), "accent"), row, 1)
                spots.addWidget(label(tr('hot.' + key.replace('.', '_') + '.tip'), "faint", wrap=True), row, 2)
            spots.setColumnStretch(2, 1)
            card.body.addLayout(spots)

        card.body.addWidget(label(tr("disks.largest").upper(), "cardTitle"))
        table = QGridLayout()
        table.setHorizontalSpacing(16)
        table.setVerticalSpacing(4)
        for column, text in enumerate([tr("disks.file"), tr("disks.type"), tr("disks.size"), tr("disks.modified"), ""]):
            table.addWidget(label(text.upper(), "cardTitle"), 0, column)
        biggest = result.largest[0][0] if result.largest else 1
        for row, (size, path, mtime) in enumerate(result.largest[:25], start=1):
            folder, name = os.path.split(path)
            kind = _kind_for_path(path)
            entry = label(f"<b>{name}</b><br><span style='color:{theme.FAINT}; font-size:11px'>{folder}</span>", wrap=True)
            entry.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            table.addWidget(entry, row, 0)
            table.addWidget(label(f"<span style='color:{CATEGORY_COLORS.get(kind, theme.FAINT)}'>■</span> {tr('cat.' + kind)}"), row, 1)
            size_bar = PerfBar("", size / biggest, fmt.size(size), height=5)
            size_bar.setMinimumWidth(150)
            table.addWidget(size_bar, row, 2)
            table.addWidget(label(dt.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d") if mtime else "", "faint"), row, 3)
            show = QPushButton(tr("disks.show"))
            show.setObjectName("ghost")
            show.setToolTip(path)
            show.clicked.connect(lambda _=False, p=path: show_in_explorer(p))
            table.addWidget(show, row, 4)
        table.setColumnStretch(0, 1)
        card.body.addLayout(table)
        card.body.addWidget(label(tr("disks.note"), "faint", wrap=True))
        return card


def _kind_for_path(path: str) -> str:
    from ...analysis.diskscan import GAME_LIBRARY_NAMES, category_of

    kind = category_of(os.path.basename(path))
    parts = [p.lower() for p in path.split(os.sep)]
    if kind not in ("video", "system") and any(p in GAME_LIBRARY_NAMES for p in parts):
        return "games"
    return kind
