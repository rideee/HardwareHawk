"""Settings page: language, currency, online database, privacy and about."""

from __future__ import annotations

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QCheckBox, QComboBox, QFrame, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ... import APP_NAME, REPO_URL, __version__
from ...i18n import system_language, tr
from ...paths import user_data_dir
from ...settings import AppSettings
from ...upgrade.database import HardwareDatabase
from .. import icons, theme
from ..widgets import Card, Chip, label


class SettingsPage(QScrollArea):
    language_changed = Signal(str)
    currency_changed = Signal(str)
    privacy_changed = Signal()
    update_requested = Signal()

    def __init__(self, settings: AppSettings, db: HardwareDatabase, building: bool = False) -> None:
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
        layout.addWidget(general)

        # -- online data -----------------------------------------------------------
        online = Card(tr("settings.database"), "globe")
        online.body.addWidget(label(tr("settings.database_hint"), "faint", wrap=True))
        self.auto_update = QCheckBox(tr("settings.auto_update"))
        self.auto_update.setChecked(settings.auto_update_db)
        self.auto_update.toggled.connect(lambda value: setattr(settings, "auto_update_db", value))
        online.body.addWidget(self.auto_update)

        row = QHBoxLayout()
        if db.origin == "web":
            status = tr("settings.db_web", date=db.built_at.replace("T", " ")[:16])
        else:
            status = tr("settings.db_seed")
        row.addWidget(label(status, "kvValue", wrap=True), 1)
        update_btn = QPushButton(tr("db.building") if building else tr("db.build_now"))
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

    def _on_privacy(self, value: bool) -> None:
        self.settings.hide_pc_name = value
        self.privacy_changed.emit()
