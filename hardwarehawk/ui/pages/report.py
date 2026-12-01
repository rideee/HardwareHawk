"""Report page: live preview of the HTML report with HTML / PDF export."""

from __future__ import annotations

import datetime as dt
import tempfile
from pathlib import Path

from PySide6.QtCore import QMarginsF, QUrl
from PySide6.QtGui import QDesktopServices, QPageLayout, QPageSize
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from ...i18n import tr
from .. import icons, theme
from ..widgets import label


class ReportPage(QWidget):
    def __init__(self, html: str, hostname: str) -> None:
        super().__init__()
        self.setObjectName("page")
        self.html = html
        self.hostname = hostname
        self._pdf_page: QWebEnginePage | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 24)
        layout.setSpacing(16)

        head = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(label(tr("report.title"), "h1"))
        titles.addWidget(label(tr("report.subtitle"), "muted", wrap=True))
        head.addLayout(titles, 1)

        self.pdf_btn = QPushButton(tr("report.export_pdf"))
        self.pdf_btn.setObjectName("primary")
        self.pdf_btn.setIcon(icons.icon("download", "#06231C"))
        self.pdf_btn.clicked.connect(self.export_pdf)
        html_btn = QPushButton(tr("report.export_html"))
        html_btn.setIcon(icons.icon("report", theme.TEXT))
        html_btn.clicked.connect(self.export_html)
        browser_btn = QPushButton(tr("report.open_browser"))
        browser_btn.setObjectName("ghost")
        browser_btn.setIcon(icons.icon("globe", theme.MUTED))
        browser_btn.clicked.connect(self.open_in_browser)
        for button in (self.pdf_btn, html_btn, browser_btn):
            head.addWidget(button)
        layout.addLayout(head)

        self.status = label("", "accent")
        layout.addWidget(self.status)

        frame = QFrame()
        frame.setObjectName("card")
        frame_layout = QVBoxLayout(frame)
        frame_layout.setContentsMargins(2, 2, 2, 2)
        self.view = QWebEngineView()
        self.view.page().setBackgroundColor(theme.BG)
        self.view.setHtml(html, QUrl("about:blank"))
        frame_layout.addWidget(self.view)
        layout.addWidget(frame, 1)

    def _default_name(self, extension: str) -> str:
        stamp = dt.datetime.now().strftime("%Y-%m-%d")
        return str(Path.home() / "Documents" / f"HardwareHawk_{self.hostname}_{stamp}.{extension}")

    def export_html(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, tr("report.export_html"), self._default_name("html"), "HTML (*.html)")
        if not path:
            return
        Path(path).write_text(self.html, encoding="utf-8")
        self._done(path)

    def export_pdf(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, tr("report.export_pdf"), self._default_name("pdf"), "PDF (*.pdf)")
        if not path:
            return
        self.pdf_btn.setEnabled(False)
        self.status.setText(tr("report.rendering"))
        # Render in an off-screen page so the PDF uses print layout independent of the preview size.
        page = QWebEnginePage(self)
        page.setBackgroundColor(theme.BG)
        layout = QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait, QMarginsF(0, 0, 0, 0))

        def on_loaded(ok: bool) -> None:
            if ok:
                page.printToPdf(path, layout)
            else:
                on_finished(path, False)

        def on_finished(file_path: str, success: bool) -> None:
            self.pdf_btn.setEnabled(True)
            if success:
                self._done(file_path)
            else:
                self.status.setText(tr("report.failed"))
            page.deleteLater()
            self._pdf_page = None

        page.loadFinished.connect(on_loaded)
        page.pdfPrintingFinished.connect(on_finished)
        page.setHtml(self.html, QUrl("about:blank"))
        self._pdf_page = page

    def open_in_browser(self) -> None:
        target = Path(tempfile.gettempdir()) / "HardwareHawk_report.html"
        target.write_text(self.html, encoding="utf-8")
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def _done(self, path: str) -> None:
        self.status.setText(tr("report.saved", path=path))
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
