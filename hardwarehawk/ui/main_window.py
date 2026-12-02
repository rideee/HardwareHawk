"""Main application window: sidebar navigation + stacked pages."""

from __future__ import annotations

import ctypes
import datetime as dt
import logging

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QMessageBox,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, __version__, i18n
from ..hardware import cpuz
from ..hardware.detector import detect_system
from ..hardware.models import SystemInfo
from ..i18n import tr
from ..report.html_report import build_html
from ..settings import AppSettings
from ..upgrade.advisor import analyse
from ..upgrade.builder import build_database
from ..upgrade.database import HardwareDatabase
from . import icons, theme
from .pages.details import BoardPage, CpuPage, GpuPage, MemoryPage, SpdPage
from .pages.disks import DiskAnalyzerPage, DiskScanController
from .pages.overview import OverviewPage
from .pages.report import ReportPage
from .pages.settings_page import SettingsPage
from .pages.simulator import SimulatorPage
from ..upgrade import simulation
from .pages.upgrade import UpgradePage
from .widgets import PerfBar, Spinner, label

log = logging.getLogger(__name__)

NAV_ITEMS = [
    ("overview", "nav.overview"),
    ("upgrade", "nav.upgrade"),
    ("simulator", "nav.simulator"),
    ("cpu", "nav.cpu"),
    ("board", "nav.board"),
    ("memory", "nav.memory"),
    ("spd", "nav.spd"),
    ("gpu", "nav.gpu"),
    ("disks", "nav.disks"),
    ("report", "nav.report"),
    ("settings", "nav.settings"),
]
# Small group headings shown above these items (with spacing), and items preceded by extra spacing.
NAV_GROUPS = {"cpu": "nav.group_details", "disks": "nav.group_tools"}
NAV_SPACE_BEFORE = {"settings"}
DB_WARN_DAYS = 7  # yellow: worth refreshing
DB_OLD_DAYS = 30  # red: should be refreshed


class Worker(QThread):
    """Runs a callable off the UI thread and emits its result (or the exception).

    When `with_progress` is set the callable receives a `progress(text, fraction)` callback
    whose calls are forwarded to the UI thread through the `progress` signal.
    """

    done = Signal(object)
    progress = Signal(str, float)

    def __init__(self, func, parent=None, with_progress: bool = False) -> None:
        super().__init__(parent)
        self.func = func
        self.with_progress = with_progress

    def run(self) -> None:
        try:
            result = self.func(self.progress.emit) if self.with_progress else self.func()
        except Exception as error:  # noqa: BLE001 - forwarded to the UI
            log.exception("Background task failed")
            result = error
        self.done.emit(result)


class Toast(QLabel):
    """Small transient notification in the bottom-right corner."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setStyleSheet(
            f"background:{theme.SURFACE_3}; color:{theme.TEXT}; border:1px solid {theme.ACCENT_DIM};"
            "border-radius:10px; padding:10px 16px; font-size:13px;"
        )
        self.effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        self.animation = QPropertyAnimation(self.effect, b"opacity", self)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._fade_out)
        self.hide()

    def show_message(self, text: str, msec: int = 3800) -> None:
        self.setText(text)
        self.adjustSize()
        parent = self.parentWidget()
        self.move(parent.width() - self.width() - 28, parent.height() - self.height() - 28)
        self.raise_()
        self.show()
        self.animation.stop()
        self.animation.setDuration(220)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.start()
        self.timer.start(msec)

    def _fade_out(self) -> None:
        self.animation.setDuration(500)
        self.animation.setStartValue(1.0)
        self.animation.setEndValue(0.0)
        self.animation.finished.connect(self.hide, Qt.ConnectionType.SingleShotConnection)
        self.animation.start()


class MainWindow(QMainWindow):
    def __init__(self, settings: AppSettings) -> None:
        super().__init__()
        self.settings = settings
        self.db = HardwareDatabase.load()
        self.info: SystemInfo | None = None
        self._workers: list[Worker] = []
        self._auto_update_done = False
        self.building = False
        # Optional CPU-Z integration state.
        self.cpuz_reading = cpuz.load_reading()
        self.cpuz_latest: tuple[str, str] | None = None
        self.cpuz_busy = False
        self.upgrade_target: tuple[int, int] | None = None  # planned monitor resolution (session only)
        self.sim_config: dict | None = settings.sim_config  # components chosen on the Simulator tab
        self.sim_active = False  # never on at start - the real hardware is analysed by default
        self.disk_scans = DiskScanController()  # results survive page rebuilds

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.logo_icon())
        self.resize(1440, 920)
        self.setMinimumSize(1020, 680)
        # Reopen where the user left the window (Qt moves it back on screen if monitors changed).
        geometry = settings.window_geometry
        if geometry is not None:
            self.restoreGeometry(geometry)

        root = QWidget()
        root.setObjectName("root")
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_sidebar())
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.toast = Toast(root)

        self.loading = self._build_loading()
        self.stack.addWidget(self.loading)
        self.pages: dict[str, QWidget] = {}
        self._update_db_status()
        self.start_scan()
        if self.settings.cpuz_consent:
            self.check_cpuz_updates(silent=True)

    # -- window chrome --------------------------------------------------------
    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._apply_dark_title_bar()

    def closeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        self.settings.window_geometry = self.saveGeometry()
        super().closeEvent(event)

    def _apply_dark_title_bar(self) -> None:
        """Ask DWM for a dark title bar matching the sidebar colour (Windows 10 20H1+ / 11)."""
        try:
            hwnd = int(self.winId())
            dark = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
            color = theme.SIDEBAR.lstrip("#")
            colorref = ctypes.c_int(int(color[4:6] + color[2:4] + color[0:2], 16))  # 0x00BBGGRR
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(colorref), ctypes.sizeof(colorref))
        except (OSError, AttributeError):
            pass

    # -- sidebar --------------------------------------------------------------
    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(236)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 22, 16, 18)
        layout.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(icons.logo_pixmap(38))
        brand.addWidget(logo)
        name = QLabel(f"<span style='font-size:19px; font-weight:700'>Hardware</span>"
                      f"<span style='font-size:19px; font-weight:700; color:{theme.ACCENT}'>Hawk</span>")
        brand.addWidget(name)
        brand.addStretch(1)
        layout.addLayout(brand)
        self.tagline = label(tr("app.tagline"), "faint")
        self.tagline.setContentsMargins(4, 0, 0, 0)
        layout.addWidget(self.tagline)
        layout.addSpacing(22)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons: dict[str, QPushButton] = {}
        self.group_labels: dict[str, QLabel] = {}
        for key, text_key in NAV_ITEMS:
            if key in NAV_GROUPS:
                layout.addSpacing(16)  # breathing room above each group
                group = label(tr(NAV_GROUPS[key]).upper(), "cardTitle")
                group.setContentsMargins(16, 0, 0, 4)
                layout.addWidget(group)
                self.group_labels[key] = group
            if key in NAV_SPACE_BEFORE:
                layout.addSpacing(16)
            button = QPushButton(tr(text_key))
            button.setObjectName("nav")
            button.setCheckable(True)
            button.setIcon(icons.icon(key, theme.MUTED, theme.ACCENT))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, k=key: self.show_page(k))
            button.setEnabled(False)
            self.nav_group.addButton(button)
            self.nav_buttons[key] = button
            layout.addWidget(button)
        layout.addStretch(1)

        self.build_box = QWidget()
        build_layout = QVBoxLayout(self.build_box)
        build_layout.setContentsMargins(4, 0, 4, 8)
        build_layout.setSpacing(2)
        self.build_title = label(tr("db.building"), "accent")
        self.build_bar = PerfBar("", 0, "", height=4)
        self.build_step = label("", "faint", wrap=True)
        for widget in (self.build_title, self.build_bar, self.build_step):
            build_layout.addWidget(widget)
        self.build_box.hide()
        layout.addWidget(self.build_box)

        self.rescan_btn = QPushButton(tr("nav.rescan"))
        self.rescan_btn.setObjectName("ghost")
        self.rescan_btn.setIcon(icons.icon("refresh", theme.MUTED))
        self.rescan_btn.clicked.connect(self.start_scan)
        layout.addWidget(self.rescan_btn)

        # Benchmark & price database: built once, refreshed only when the user asks.
        self.db_btn = QPushButton(tr("db.rebuild"))
        self.db_btn.setObjectName("ghost")
        self.db_btn.setIcon(icons.icon("globe", theme.MUTED))
        self.db_btn.clicked.connect(lambda: self.update_database())
        layout.addWidget(self.db_btn)
        self.db_status = label("", "faint", wrap=True)
        self.db_status.setContentsMargins(4, 2, 4, 0)
        layout.addWidget(self.db_status)
        layout.addSpacing(8)
        layout.addWidget(label(f"v{__version__}", "faint"))
        return sidebar

    def _retranslate_sidebar(self) -> None:
        self.tagline.setText(tr("app.tagline"))
        for key, text_key in NAV_ITEMS:
            self.nav_buttons[key].setText(tr(text_key))
        self.rescan_btn.setText(tr("nav.rescan"))
        for key, group in self.group_labels.items():
            group.setText(tr(NAV_GROUPS[key]).upper())
        self.build_title.setText(tr("db.building"))
        self._update_db_status()
        self.loading_text.setText(tr("loading.title"))
        self.loading_sub.setText(tr("loading.subtitle"))

    def _build_loading(self) -> QWidget:
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.addStretch(1)
        layout.addWidget(Spinner(64), 0, Qt.AlignmentFlag.AlignCenter)
        layout.addSpacing(16)
        self.loading_text = label(tr("loading.title"), "h2")
        self.loading_sub = label(tr("loading.subtitle"), "muted")
        layout.addWidget(self.loading_text, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.loading_sub, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
        return page

    # -- background work --------------------------------------------------------
    def _run(self, func, callback, progress=None) -> None:
        worker = Worker(func, self, with_progress=progress is not None)
        worker.done.connect(callback)
        if progress is not None:
            worker.progress.connect(progress)
        worker.finished.connect(lambda: self._workers.remove(worker) if worker in self._workers else None)
        self._workers.append(worker)
        worker.start()

    def start_scan(self) -> None:
        for button in self.nav_buttons.values():
            button.setEnabled(False)
        self.rescan_btn.setEnabled(False)
        self.stack.setCurrentWidget(self.loading)
        self._run(detect_system, self._on_scan_done)

    def _on_scan_done(self, result) -> None:
        self.rescan_btn.setEnabled(True)
        if isinstance(result, Exception):
            self.loading_text.setText(tr("loading.failed"))
            self.loading_sub.setText(str(result))
            return
        self.info = result
        for button in self.nav_buttons.values():
            button.setEnabled(True)
        self.build_pages(keep="overview" if not self.pages else None)
        # Built automatically only once - when no database exists yet. Afterwards only on request.
        if self.db.origin != "web" and not self._auto_update_done:
            self._auto_update_done = True
            self.update_database(silent=True)

    def update_database(self, silent: bool = False) -> None:
        """Build the benchmark & price database from web sources in the background."""
        if self.building or self.info is None:
            return
        self.building = True
        self.db_btn.setEnabled(False)
        self.build_box.show()
        self.build_bar.set_value(0, "")
        self.build_step.setText("")
        if not silent:
            self.toast.show_message(tr("db.build_started"))
        if self.db.origin != "web":
            self.build_pages()  # show the "building" banner instead of the "seed data" one
        info = self.info
        market = "PL" if self.settings.effective_currency() == "PLN" else "INT"
        self._run(
            lambda progress: build_database(progress, [gpu.name for gpu in info.gpus], info.cpu.name, market),
            self._on_db_built,
            progress=self._on_build_progress,
        )

    def _on_build_progress(self, text: str, fraction: float) -> None:
        self.build_bar.set_value(fraction, f"{fraction * 100:.0f}%")
        self.build_step.setText(text)

    def _on_db_built(self, result) -> None:
        self.building = False
        self.db_btn.setEnabled(True)
        self.build_box.hide()
        if isinstance(result, HardwareDatabase):
            self.db = result
            shops = ", ".join(s["name"].split(" - ")[0] for s in result.sources if s.get("ok") and "price" in s["name"].lower())
            self.toast.show_message(tr("db.built", gpus=len(result.gpus), cpus=len(result.cpus), shops=shops or "—"), 6000)
        else:
            self.toast.show_message(tr("db.build_failed"), 6000)
        self._update_db_status()
        self.build_pages()

    def _update_db_status(self) -> None:
        """Sidebar line with the build date, yellow after a week and red after a month."""
        if self.db.origin != "web":
            text, color = tr("db.status_none"), theme.WARN
            self.db_btn.setText(tr("db.build_now"))
        else:
            age = self.db.age_days()
            try:
                built = dt.datetime.fromisoformat(self.db.built_at).strftime("%d.%m.%Y %H:%M")
            except ValueError:
                built = self.db.built_at
            if age > DB_OLD_DAYS:
                text, color = tr("db.status_old", date=built, days=int(age)), theme.DANGER
            elif age > DB_WARN_DAYS:
                text, color = tr("db.status_week", date=built, days=int(age)), theme.WARN
            else:
                text, color = tr("db.status_ok", date=built), theme.FAINT
            self.db_btn.setText(tr("db.rebuild"))
        self.db_status.setText(text)
        self.db_status.setStyleSheet(f"color:{color}; font-size:11px;")


    # -- pages -----------------------------------------------------------------
    def current_page_key(self) -> str:
        widget = self.stack.currentWidget()
        return next((key for key, page in self.pages.items() if page is widget), "overview")

    def build_pages(self, keep: str | None = None) -> None:
        """(Re)create every page from the cached scan - used after scans, language or data changes."""
        if self.info is None:
            return
        target = keep or self.current_page_key()
        currency = self.settings.effective_currency()
        analysis = analyse(self.info, self.db, currency)
        hide_name = self.settings.hide_pc_name

        for page in self.pages.values():
            self.stack.removeWidget(page)
            page.deleteLater()
        overview = OverviewPage(self.info, analysis, hide_name, navigate=self.show_page)
        state = self.cpuz_state()
        cpu_page = CpuPage(self.info, state, analysis, self.db)
        board_page = BoardPage(self.info, state)
        memory_page = MemoryPage(self.info, state, self.db, currency)
        spd_page = SpdPage(self.info, state, hide_serials=hide_name)
        for page in (memory_page, spd_page):
            page.read_requested.connect(self.read_cpuz)
            page.update_requested.connect(lambda: self.update_cpuz())
        gpu_page = GpuPage(self.info, analysis, self.db)
        disks_page = DiskAnalyzerPage(self.info, self.disk_scans)
        market_mismatch = self.db.origin == "web" and (currency == "PLN") != (self.db.data.get("market", "PL") == "PL")
        if self.sim_config is None:
            self.sim_config = simulation.default_config(self.info, self.db)
        upgrade_info = simulation.build_info(self.info, self.sim_config, self.db) if self.sim_active else self.info
        if self.sim_active or self.upgrade_target:
            upgrade_analysis = analyse(upgrade_info, self.db, currency, self.upgrade_target)
        else:
            upgrade_analysis = analysis
        upgrade = UpgradePage(upgrade_analysis, building=self.building, market_mismatch=market_mismatch,
                              simulated=self._sim_summary() if self.sim_active else "")
        upgrade.simulation_off.connect(self.disable_simulation)
        simulator = SimulatorPage(self.db, self.sim_config, self.sim_active)
        simulator.apply_requested.connect(self.apply_simulation)
        simulator.disable_requested.connect(self.disable_simulation)
        simulator.reset_requested.connect(self.reset_simulation)
        upgrade.target_changed.connect(self.set_upgrade_target)
        upgrade.update_requested.connect(self.update_database)
        host = "PC" if hide_name else self.info.os.hostname
        report = ReportPage(build_html(self.info, analysis, hide_name, self.cpuz_reading), host)
        settings = SettingsPage(self.settings, self.db, building=self.building, cpuz_state=state)
        settings.restart_requested.connect(self.restart)
        settings.cpuz_check.connect(lambda: self.check_cpuz_updates())
        settings.cpuz_update.connect(lambda: self.update_cpuz())
        settings.cpuz_remove.connect(self.remove_cpuz)
        settings.language_changed.connect(self.change_language)
        settings.currency_changed.connect(lambda _code: self.build_pages())
        settings.privacy_changed.connect(lambda: self.build_pages())
        settings.update_requested.connect(self.update_database)

        self.pages = {
            "overview": overview, "upgrade": upgrade, "simulator": simulator, "cpu": cpu_page, "board": board_page, "memory": memory_page,
            "spd": spd_page, "gpu": gpu_page, "disks": disks_page, "report": report, "settings": settings,
        }
        for page in self.pages.values():
            self.stack.addWidget(page)
        self.show_page(target)

    def show_page(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            return
        self.stack.setCurrentWidget(page)
        self.nav_buttons[key].setChecked(True)

    # -- CPU-Z (optional, exact memory / SPD data) ----------------------------------
    def cpuz_state(self) -> dict:
        exe = cpuz.active_exe()
        source = "portable" if exe and exe == cpuz.portable_exe() else "installed" if exe else None
        return {
            "exe": exe, "source": source, "version": cpuz.file_version(exe), "latest": self.cpuz_latest,
            "consent": self.settings.cpuz_consent, "reading": self.cpuz_reading, "busy": self.cpuz_busy,
            "installed_version": cpuz.file_version(cpuz.installed_exe()), "portable_version": cpuz.file_version(cpuz.portable_exe()),
        }

    def _confirm(self, title: str, text: str) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setIcon(QMessageBox.Icon.Question)
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(text)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        return box.exec() == QMessageBox.StandardButton.Yes

    def check_cpuz_updates(self, silent: bool = False, then=None) -> None:
        """Look up the newest CPU-Z version on cpuid.com (a page read, nothing is downloaded)."""
        def done(result) -> None:
            if isinstance(result, Exception):
                if not silent:
                    self.toast.show_message(tr("cpuz.check_failed"))
                return
            self.cpuz_latest = result
            if then:
                then(result)
                return
            if not silent:
                current = self.cpuz_state()["version"]
                key = "cpuz.update_available" if cpuz.is_newer(result[0], current) else "cpuz.up_to_date"
                self.toast.show_message(tr(key, version=result[0]))
            self.build_pages()
        self._run(cpuz.latest_version, done)

    def read_cpuz(self) -> None:
        if self.cpuz_busy:
            return
        exe = cpuz.active_exe()
        if exe is None:
            # Ask first, then download the official portable build, then read.
            self.check_cpuz_updates(then=lambda latest: self._offer_download(latest, then_read=True))
            return
        self._run_cpuz_report(exe)

    def _offer_download(self, latest: tuple[str, str], then_read: bool = False, update_from: str = "") -> None:
        version, url = latest
        if update_from:
            text = tr("cpuz.confirm_update", version=version, current=update_from, url=url)
        else:
            text = tr("cpuz.confirm_download", version=version, url=url, eula=cpuz.EULA_URL)
        if not self._confirm(tr("cpuz.dialog_title"), text):
            return
        self.settings.cpuz_consent = True
        self.cpuz_busy = True
        self.build_box.show()
        self.build_title.setText(tr("cpuz.downloading"))
        self.build_step.setText(f"CPU-Z {version}")

        def work(progress):
            return cpuz.download(url, lambda fraction: progress(f"CPU-Z {version}", fraction))

        def done(result) -> None:
            self.cpuz_busy = False
            self.build_box.hide()
            self.build_title.setText(tr("db.building"))
            if isinstance(result, Exception):
                self.toast.show_message(tr("cpuz.download_failed", error=str(result)[:120]), 7000)
                self.build_pages()
                return
            self.toast.show_message(tr("cpuz.downloaded", version=result), 5000)
            if then_read:
                self._run_cpuz_report(cpuz.active_exe())
            else:
                self.build_pages()

        self._run(work, done, progress=self._on_build_progress)

    def update_cpuz(self) -> None:
        if self.cpuz_busy:
            return
        current = self.cpuz_state()["version"]

        def offer(latest) -> None:
            if cpuz.is_newer(latest[0], current):
                self._offer_download(latest, update_from=current or "—")
            else:
                self.toast.show_message(tr("cpuz.up_to_date", version=latest[0]))
                self.build_pages()

        if self.cpuz_latest:
            offer(self.cpuz_latest)
        else:
            self.check_cpuz_updates(then=offer)

    def remove_cpuz(self) -> None:
        if cpuz.portable_exe() and self._confirm(tr("cpuz.dialog_title"), tr("cpuz.confirm_remove")):
            cpuz.remove_portable()
            self.toast.show_message(tr("cpuz.removed"))
            self.build_pages()

    def _run_cpuz_report(self, exe) -> None:
        if exe is None:
            return
        self.cpuz_busy = True
        self.toast.show_message(tr("cpuz.uac_hint"), 9000)
        self._run(lambda: cpuz.parse_report(cpuz.run_elevated_report(exe)), self._on_cpuz_read)

    def _on_cpuz_read(self, result) -> None:
        self.cpuz_busy = False
        if isinstance(result, cpuz.UacCancelled):
            self.toast.show_message(tr("cpuz.cancelled"), 5000)
        elif isinstance(result, Exception):
            log.warning("CPU-Z reading failed: %s", result)
            self.toast.show_message(tr("cpuz.read_failed", error=str(result)[:120]), 7000)
        else:
            self.cpuz_reading = cpuz.save_reading(result)
            key = "cpuz.read_ok" if result.get("memory") or result.get("spd") else "cpuz.read_partial"
            self.toast.show_message(tr(key), 5000)
        self.build_pages()

    # -- simulator ---------------------------------------------------------------
    def _sim_summary(self) -> str:
        c = self.sim_config or {}
        return (f"{c.get('cpu')} · {c.get('gpu')} · {c.get('ram_gb')} GB {c.get('ram_type')}-{c.get('ram_speed')} · "
                f"{c.get('width')}×{c.get('height')} @ {c.get('refresh')} Hz")

    def apply_simulation(self, config: dict) -> None:
        self.sim_config = config
        self.settings.sim_config = config
        self.sim_active = True
        self.upgrade_target = None
        self.build_pages(keep="upgrade")
        self.toast.show_message(tr("sim.applied"), 4500)

    def disable_simulation(self) -> None:
        self.sim_active = False
        self.upgrade_target = None
        self.build_pages()
        self.toast.show_message(tr("sim.disabled"), 3500)

    def reset_simulation(self) -> None:
        if self.info is None:
            return
        self.sim_config = simulation.default_config(self.info, self.db)
        self.build_pages(keep="simulator")
        self.toast.show_message(tr("sim.reset_done"), 3500)

    def set_upgrade_target(self, target) -> None:
        self.upgrade_target = tuple(target) if target else None
        self.build_pages(keep="upgrade")

    def restart(self) -> None:
        """Start a new instance (e.g. to apply the interface scale) and close this one."""
        import sys

        from PySide6.QtCore import QProcess
        from PySide6.QtWidgets import QApplication

        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        self.settings.window_geometry = self.saveGeometry()  # quit() skips closeEvent
        self.settings.sync()  # written before the new instance reads it
        if QProcess.startDetached(sys.executable, args):
            QApplication.quit()

    def change_language(self, code: str) -> None:
        i18n.set_language(code)
        self._retranslate_sidebar()
        self.build_pages(keep="settings")
