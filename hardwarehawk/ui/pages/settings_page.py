"""Settings page: language, currency, online database, privacy and about."""

from __future__ import annotations

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QComboBox, QFrame, QHBoxLayout, QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ... import APP_NAME, REPO_URL, __version__
from ...i18n import system_language, tr
from ...paths import user_data_dir
from ...settings import AppSettings
from ...upgrade.database import HardwareDatabase
from .. import icons, theme
from ..widgets import Card, Chip, KeyValueGrid, label
from ...hardware.cpuz import is_newer as cpuz_is_newer


class SettingsPage(QScrollArea):
    language_changed = Signal(str)
    currency_changed = Signal(str)
    privacy_changed = Signal()
    restart_requested = Signal()
    update_requested = Signal()
    cpuz_check = Signal()
    cpuz_update = Signal()
    cpuz_remove = Signal()

    def __init__(self, settings: AppSettings, db: HardwareDatabase, building: bool = False, cpuz_state: dict | None = None) -> None:
        super().__init__()
        self.settings = settings
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content.setObjectName("page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 28, 32, 32)
        layout.setSpacing(20)
        layout.addWidget(label(tr("settings.title"), "h1"))

        # -- general -----------------------------------------------------------
        general = Card(tr("settings.general"), "settings")
        self.language_combo = QComboBox()
        auto_name = "Polski" if system_language() == "pl" else "English"
        for code, text in (("auto", tr("settings.lang_auto", lang=auto_name)), ("en", "English"), ("pl", "Polski")):
            self.language_combo.addItem(text, code)
        self.language_combo.setCurrentIndex(max(0, self.language_combo.findData(settings.language)))
        self.language_combo.currentIndexChanged.connect(self._on_language)
        general.body.addLayout(self._row(tr("settings.language"), tr("settings.language_hint"), self.language_combo))

        self.currency_combo = QComboBox()
        for code, text in (("auto", tr("settings.currency_auto")), ("PLN", "PLN (zł)"), ("USD", "USD ($)")):
            self.currency_combo.addItem(text, code)
        self.currency_combo.setCurrentIndex(max(0, self.currency_combo.findData(settings.currency)))
        self.currency_combo.currentIndexChanged.connect(self._on_currency)
        general.body.addLayout(self._row(tr("settings.currency"), tr("settings.currency_hint"), self.currency_combo))

        self.scale_combo = QComboBox()
        for value in (90, 100, 110, 125, 140, 150, 175):
            text = f"{value}%" + (f"  ({tr('settings.scale_default')})" if value == 100 else "")
            self.scale_combo.addItem(text, value)
        self.scale_combo.setCurrentIndex(max(0, self.scale_combo.findData(settings.ui_scale)))
        self.scale_combo.currentIndexChanged.connect(self._on_scale)
        general.body.addLayout(self._row(tr("settings.scale"), tr("settings.scale_hint"), self.scale_combo))
        layout.addWidget(general)

        # -- online data -----------------------------------------------------------
        online = Card(tr("settings.database"), "globe")
        online.body.addWidget(label(tr("settings.database_hint"), "faint", wrap=True))

        row = QHBoxLayout()
        if db.origin == "web":
            status = tr("settings.db_web", date=db.built_at.replace("T", " ")[:16]) + "  ·  " + tr("settings.db_manual")
        else:
            status = tr("settings.db_seed")
        row.addWidget(label(status, "kvValue", wrap=True), 1)
        update_btn = QPushButton(tr("db.building") if building else (tr("db.rebuild") if db.origin == "web" else tr("db.build_now")))
        update_btn.setObjectName("primary")
        update_btn.setIcon(icons.icon("refresh", "#06231C"))
        update_btn.setEnabled(not building)
        update_btn.clicked.connect(self.update_requested.emit)
        row.addWidget(update_btn)
        online.body.addLayout(row)

        for source in db.sources:
            line = QHBoxLayout()
            line.setSpacing(8)
            ok = source.get("ok")
            line.addWidget(Chip("OK" if ok else tr("settings.src_failed"), theme.ACCENT if ok else theme.DANGER))
            link = QPushButton(source["name"])
            link.setObjectName("link")
            url = source.get("url", "")
            link.setToolTip(url)
            link.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            line.addWidget(link)
            detail = tr("settings.src_items", count=source.get("items", 0)) if ok else (
                tr("settings.src_blocked") if source.get("error") == "blocked" else source.get("error", "")
            )
            line.addWidget(label(detail, "faint", wrap=True), 1)
            online.body.addLayout(line)
        layout.addWidget(online)

        # -- CPU-Z --------------------------------------------------------------------
        state = cpuz_state or {}
        tool = Card(tr("settings.cpuz"), "spd")
        tool.body.addWidget(label(tr("settings.cpuz_hint"), "faint", wrap=True))
        status = KeyValueGrid()
        status.add(tr("settings.cpuz_installed"), state.get("installed_version") or tr("settings.cpuz_none"))
        status.add(tr("settings.cpuz_portable"), state.get("portable_version") or tr("settings.cpuz_none"))
        latest = state.get("latest")
        status.add(tr("settings.cpuz_latest"), latest[0] if latest else tr("settings.cpuz_unknown"), accent=bool(latest))
        reading = state.get("reading")
        status.add(tr("settings.cpuz_reading"), reading.get("read_at", "").replace("T", " ")[:16] if reading else tr("settings.cpuz_never"))
        tool.body.addWidget(status)
        tool_buttons = QHBoxLayout()
        check_btn = QPushButton(tr("settings.cpuz_check"))
        check_btn.setIcon(icons.icon("refresh", theme.TEXT))
        check_btn.clicked.connect(self.cpuz_check.emit)
        tool_buttons.addWidget(check_btn)
        if latest and cpuz_is_newer(latest[0], state.get("version", "")):
            update_btn2 = QPushButton(tr("cpuz.update_to", version=latest[0]) if state.get("portable_version") or state.get("installed_version") else tr("settings.cpuz_download", version=latest[0]))
            update_btn2.setObjectName("primary")
            update_btn2.setIcon(icons.icon("download", "#06231C"))
            update_btn2.setEnabled(not state.get("busy"))
            update_btn2.clicked.connect(self.cpuz_update.emit)
            tool_buttons.addWidget(update_btn2)
        if state.get("portable_version"):
            remove_btn = QPushButton(tr("settings.cpuz_remove"))
            remove_btn.setObjectName("ghost")
            remove_btn.clicked.connect(self.cpuz_remove.emit)
            tool_buttons.addWidget(remove_btn)
        tool_buttons.addStretch(1)
        tool.body.addLayout(tool_buttons)
        layout.addWidget(tool)

        # -- privacy -----------------------------------------------------------------
        privacy = Card(tr("settings.privacy"), "check")
        self.hide_name = QCheckBox(tr("settings.hide_pc_name"))
        self.hide_name.setChecked(settings.hide_pc_name)
        self.hide_name.toggled.connect(self._on_privacy)
        privacy.body.addWidget(self.hide_name)
        privacy.body.addWidget(label(tr("settings.privacy_hint"), "faint", wrap=True))
        layout.addWidget(privacy)

        # -- about --------------------------------------------------------------------
        about = Card(tr("settings.about"), "github")
        about.body.addWidget(label(f"<b style='font-size:16px'>{APP_NAME}</b> &nbsp;<span style='color:{theme.ACCENT}'>v{__version__}</span>"))
        about.body.addWidget(label(tr("settings.about_text"), "muted", wrap=True))
        links = QHBoxLayout()
        repo_btn = QPushButton("GitHub")
        repo_btn.setIcon(icons.icon("github", theme.TEXT))
        repo_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(REPO_URL)))
        folder_btn = QPushButton(tr("settings.open_data"))
        folder_btn.setObjectName("ghost")
        folder_btn.setIcon(icons.icon("folder", theme.MUTED))
        folder_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(user_data_dir()))))
        links.addWidget(repo_btn)
        links.addWidget(folder_btn)
        links.addStretch(1)
        about.body.addLayout(links)
        layout.addWidget(about)
        layout.addStretch(1)
        self.setWidget(content)

    @staticmethod
    def _row(title: str, hint: str, control: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label(title, "kvValue"))
        texts.addWidget(label(hint, "faint", wrap=True))
        row.addLayout(texts, 1)
        row.addWidget(control)
        return row

    def _on_language(self) -> None:
        code = self.language_combo.currentData()
        self.settings.language = code
        self.language_changed.emit(code)

    def _on_currency(self) -> None:
        code = self.currency_combo.currentData()
        self.settings.currency = code
        self.currency_changed.emit(code)

    def _on_scale(self) -> None:
        value = self.scale_combo.currentData()
        if value == self.settings.ui_scale:
            return
        self.settings.ui_scale = value
        box = QMessageBox(self)
        box.setWindowTitle(tr("settings.scale"))
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(tr("settings.scale_restart", value=value))
        restart = box.addButton(tr("settings.restart_now"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("settings.restart_later"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is restart:
            self.restart_requested.emit()

    def _on_privacy(self, value: bool) -> None:
        self.settings.hide_pc_name = value
        self.privacy_changed.emit()
