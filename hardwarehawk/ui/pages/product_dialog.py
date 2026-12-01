"""Product detail window: why a part is recommended, specs, measured results and sources."""

from __future__ import annotations

from collections import OrderedDict

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QFrame, QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ... import formatting as fmt
from ...i18n import tr
from ...upgrade.advisor import Analysis, Suggestion, UpgradeOption
from ...upgrade.explain import explain
from .. import icons, theme
from ..widgets import Card, Chip, CompareBars, KeyValueGrid, label


def _open(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


class ProductDialog(QDialog):
    def __init__(self, analysis: Analysis, suggestion: Suggestion, option: UpgradeOption, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(option.name)
        self.setWindowIcon(icons.logo_icon())
        self.resize(900, 820)
        self.setStyleSheet(f"QDialog {{ background: {theme.BG}; }}")
        info = explain(analysis, suggestion, option)
        entry = option.entry
        currency = analysis.currency

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        content.setObjectName("page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)

        # -- header ---------------------------------------------------------------
        head = QHBoxLayout()
        head.setSpacing(16)
        badge = label()
        badge.setPixmap(icons.pixmap("gpu" if option.kind == "gpu" else "cpu", theme.ACCENT, 34))
        head.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        titles = QVBoxLayout()
        titles.setSpacing(4)
        titles.addWidget(label(option.name, "h1", wrap=True))
        chips = QHBoxLayout()
        chips.setSpacing(6)
        if option.recommended:
            chips.addWidget(Chip(tr("opt.best_value"), theme.ACCENT, filled=True))
        chips.addWidget(Chip(tr(f"kind.{option.kind}")))
        if entry.get("vram_gb"):
            chips.addWidget(Chip(f"{entry['vram_gb']} GB VRAM", theme.ACCENT_2))
        if entry.get("socket"):
            chips.addWidget(Chip(entry["socket"], theme.ACCENT_2))
        chips.addStretch(1)
        titles.addLayout(chips)
        head.addLayout(titles, 1)
        prices = QVBoxLayout()
        prices.setSpacing(2)
        prices.addWidget(label(fmt.money(option.price, currency), "h1"), 0, Qt.AlignmentFlag.AlignRight)
        price_note = tr("detail.price_live", shop=entry.get("price_shop", "")) if entry.get("price_source") == "shops" else tr("detail.price_catalog")
        if currency != "PLN":
            price_note = tr("detail.price_usd")  # outside Poland: manufacturer's suggested price only
        if option.kind == "cpu_platform":
            price_note = tr("detail.price_platform")
        prices.addWidget(label(price_note, "faint"), 0, Qt.AlignmentFlag.AlignRight)
        if currency == "PLN" and entry.get("msrp_usd") and option.kind != "cpu_platform":
            msrp_line = tr("detail.msrp_line", msrp=fmt.msrp_text(entry, analysis.fx))
            prices.addWidget(label(msrp_line, "faint"), 0, Qt.AlignmentFlag.AlignRight)
            if entry.get("price_vs_msrp") is not None:
                dev = entry["price_vs_msrp"]
                text = tr("detail.vs_msrp_more", pct=fmt.deviation(dev)) if dev > 0.005 else (
                    tr("detail.vs_msrp_less", pct=fmt.deviation(dev)) if dev < -0.005 else tr("detail.vs_msrp_equal"))
                color = theme.DANGER if dev > 0.25 else theme.WARN if dev > 0.10 else theme.ACCENT
                prices.addWidget(Chip(text, color), 0, Qt.AlignmentFlag.AlignRight)
        prices.addWidget(label(tr("sg.gain_fps", gain=fmt.percent(option.gain)), "gain"), 0, Qt.AlignmentFlag.AlignRight)
        head.addLayout(prices)
        layout.addLayout(head)

        # -- why ------------------------------------------------------------------
        why = Card(tr("detail.why"), "check")
        for reason in info.reasons:
            why.body.addLayout(self._bullet(reason, "check", theme.ACCENT))
        for caution in info.cautions:
            why.body.addLayout(self._bullet(caution, "alert", theme.WARN))
        layout.addWidget(why)

        if info.cost_parts:
            cost = Card(tr("detail.cost"), "tag")
            grid = QGridLayout()
            grid.setHorizontalSpacing(18)
            for row, (part, price) in enumerate(info.cost_parts):
                grid.addWidget(label(part, wrap=True), row, 0)
                grid.addWidget(label(fmt.money(price, currency), "kvValue"), row, 1, Qt.AlignmentFlag.AlignRight)
            grid.addWidget(label(f"<b>{tr('detail.total')}</b>"), len(info.cost_parts), 0)
            grid.addWidget(label(f"<b style='color:{theme.ACCENT}'>{fmt.money(option.price, currency)}</b>"), len(info.cost_parts), 1, Qt.AlignmentFlag.AlignRight)
            grid.setColumnStretch(0, 1)
            cost.body.addLayout(grid)
            layout.addWidget(cost)

        # -- about + specs --------------------------------------------------------------
        about = Card(tr("detail.about"), "report")
        if info.about:
            about.body.addWidget(label(info.about, wrap=True))
        specs = KeyValueGrid()
        for key, value in info.specs:
            specs.add(key, value)
        about.body.addWidget(specs)
        layout.addWidget(about)

        # -- measured / estimated performance ---------------------------------------------------
        if info.bench:
            bench = Card(tr("detail.bench"), "chart")
            legend = QHBoxLayout()
            current_name = analysis.gpu_name if option.kind == "gpu" else analysis.cpu_name
            legend.addWidget(label(f"<span style='color:{theme.FAINT}'>■</span> {tr('detail.yours')}: {current_name}"))
            legend.addWidget(label(f"<span style='color:{theme.ACCENT}'>■</span> {option.name}"))
            legend.addStretch(1)
            bench.body.addLayout(legend)
            bench.body.addWidget(CompareBars(info.bench, info.bench_unit))
            note = tr("detail.bench_note_gpu") if option.kind == "gpu" else tr("detail.bench_note_cpu")
            bench.body.addWidget(label(note, "faint", wrap=True))
            layout.addWidget(bench)

        # -- sources ----------------------------------------------------------------------------
        links = Card(tr("detail.sources"), "globe")
        groups: OrderedDict[str, list[tuple[str, str]]] = OrderedDict()
        for group, text, url in info.links:
            groups.setdefault(group, []).append((text, url))
        for group, items in groups.items():
            links.body.addWidget(label(group.upper(), "cardTitle"))
            for text, url in items:
                button = QPushButton(text)
                button.setObjectName("link")
                button.setIcon(icons.icon("globe", theme.ACCENT, size=14))
                button.setToolTip(url)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda _=False, u=url: _open(u))
                links.body.addWidget(button)
        layout.addWidget(links)
        layout.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        # -- footer -------------------------------------------------------------------------------
        footer = QFrame()
        footer.setObjectName("dialogFooter")
        footer.setStyleSheet(f"QFrame#dialogFooter {{ background:{theme.SIDEBAR}; border-top:1px solid {theme.BORDER}; }}")
        footer_row = QHBoxLayout(footer)
        footer_row.setContentsMargins(20, 12, 20, 12)
        footer_row.addStretch(1)
        if entry.get("price_url"):
            offer = QPushButton(tr("detail.open_offer"))
            offer.setObjectName("primary")
            offer.setIcon(icons.icon("tag", "#06231C"))
            offer.clicked.connect(lambda: _open(entry["price_url"]))
            footer_row.addWidget(offer)
        close = QPushButton(tr("detail.close"))
        close.clicked.connect(self.accept)
        footer_row.addWidget(close)
        outer.addWidget(footer)

    @staticmethod
    def _bullet(text: str, icon_name: str, color: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)
        mark = label()
        mark.setPixmap(icons.pixmap(icon_name, color, 16))
        mark.setFixedWidth(20)
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(label(text, wrap=True), 1)
        return row
