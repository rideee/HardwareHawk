"""Upgrade page: bottleneck analysis and prioritised, priced upgrade suggestions."""

from __future__ import annotations

from urllib.parse import quote_plus

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ... import formatting as fmt
from ... import i18n
from ...i18n import tr
from ...upgrade.advisor import Analysis, Suggestion
from .. import icons, theme
from ..widgets import Card, Chip, PerfBar, label

CATEGORY_ICONS = {"gpu": "gpu", "cpu": "cpu", "ram": "ram", "storage": "disk", "display": "monitor", "tip": "bolt"}


def price_search_url(query: str) -> str:
    """Price comparison search - Ceneo for Polish users, Google Shopping otherwise."""
    if i18n.language() == "pl":
        return f"https://www.ceneo.pl/;szukaj-{quote_plus(query)}"
    return f"https://www.google.com/search?tbm=shop&q={quote_plus(query)}"


def benchmark_search_url(query: str) -> str:
    return f"https://www.youtube.com/results?search_query={quote_plus(query + ' benchmark')}"


def open_url(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


class UpgradePage(QScrollArea):
    update_requested = Signal()

    def __init__(self, analysis: Analysis, db_source: str) -> None:
        super().__init__()
        self.analysis = analysis
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content.setObjectName("page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 28, 32, 32)
        layout.setSpacing(20)

        layout.addWidget(label(tr("upgrade.title"), "h1"))
        layout.addWidget(label(tr("upgrade.subtitle"), "muted", wrap=True))
        layout.addWidget(self._bottleneck_card())

        summary = self._summary_row()
        if summary:
            layout.addLayout(summary)

        layout.addWidget(label(tr("upgrade.suggestions"), "h2"))
        for suggestion in analysis.suggestions:
            layout.addWidget(SuggestionCard(suggestion, analysis.currency))

        layout.addWidget(self._database_footer(db_source))
        layout.addStretch(1)
        self.setWidget(content)

    def _bottleneck_card(self) -> Card:
        a = self.analysis
        card = Card(tr("bottleneck.title"), "chart")
        verdict_color = theme.WARN if a.bottleneck != "balanced" else theme.ACCENT
        card.add_header_widget(Chip(tr(f"bottleneck.{a.bottleneck}_short"), verdict_color))
        card.body.addWidget(label(tr(f"bottleneck.{a.bottleneck}_text", res=fmt.resolution(a.width, a.height)), wrap=True))

        scale = max(a.cpu_cap, a.gpu_cap, 165) * 1.05
        cpu_color = theme.WARN if a.bottleneck == "cpu" else None
        gpu_color = theme.WARN if a.bottleneck == "gpu" else None
        card.body.addWidget(PerfBar(tr("bottleneck.cpu_bar", cpu=a.cpu_name), a.cpu_cap / scale, f"~{a.cpu_cap:.0f} FPS", cpu_color, height=12))
        card.body.addWidget(
            PerfBar(tr("bottleneck.gpu_bar", gpu=a.gpu_name, res=fmt.resolution(a.width, a.height)), a.gpu_cap / scale, f"~{a.gpu_cap:.0f} FPS", gpu_color, height=12)
        )
        card.body.addWidget(
            label(tr("bottleneck.result", fps=round(a.fps), refresh=a.refresh or "?"), "accent", wrap=True)
        )
        card.body.addWidget(label(tr("bottleneck.disclaimer"), "faint", wrap=True))
        return card

    def _summary_row(self) -> QHBoxLayout | None:
        """Three quick stat tiles: biggest gain, cheapest meaningful upgrade, free tweaks."""
        items = [s for s in self.analysis.suggestions if s.priority != "ok"]
        if not items:
            return None
        row = QHBoxLayout()
        row.setSpacing(16)
        with_gain = [s for s in items if s.gain and s.cost_min]
        if with_gain:
            best = max(with_gain, key=lambda s: s.gain)
            row.addWidget(self._tile(tr("upgrade.tile_best"), fmt.percent(best.gain), best.proposed))
        free = [s for s in items if s.priority == "free"]
        row.addWidget(self._tile(tr("upgrade.tile_free"), str(len(free)), tr("upgrade.tile_free_sub")))
        high = [s for s in items if s.priority == "high"]
        row.addWidget(self._tile(tr("upgrade.tile_high"), str(len(high)), tr("upgrade.tile_high_sub")))
        return row

    @staticmethod
    def _tile(title: str, value: str, sub: str) -> Card:
        card = Card()
        card.body.addWidget(label(title.upper(), "cardTitle"))
        card.body.addWidget(label(value, "gain"))
        card.body.addWidget(label(sub, "muted", wrap=True))
        return card

    def _database_footer(self, db_source: str) -> QFrame:
        a = self.analysis
        frame = QFrame()
        frame.setObjectName("subcard")
        row = QHBoxLayout(frame)
        row.setContentsMargins(16, 12, 16, 12)
        source = tr("db.source_online") if db_source == "online" else tr("db.source_bundled")
        row.addWidget(label(tr("db.footer", updated=a.db_updated, source=source), "faint", wrap=True), 1)
        button = QPushButton(tr("db.update_now"))
        button.setIcon(icons.icon("globe", theme.TEXT))
        button.clicked.connect(self.update_requested.emit)
        row.addWidget(button)
        return frame


class SuggestionCard(QFrame):
    def __init__(self, s: Suggestion, currency: str) -> None:
        super().__init__()
        self.setObjectName("card")
        color = theme.PRIORITY_COLORS.get(s.priority, theme.ACCENT)
        # Coloured accent stripe on the left reflects the priority.
        self.setStyleSheet(f"QFrame#card {{ border-left: 3px solid {color}; }}")

        outer = QHBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(18)

        icon_box = QVBoxLayout()
        icon_label = label()
        icon_label.setPixmap(icons.pixmap(CATEGORY_ICONS.get(s.category, "bolt"), color, 26))
        icon_box.addWidget(icon_label)
        icon_box.addStretch(1)
        outer.addLayout(icon_box)

        main = QVBoxLayout()
        main.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(label(s.title, "h2", wrap=True), 1)
        head.addWidget(Chip(tr(f"priority.{s.priority}"), color))
        main.addLayout(head)
        main.addWidget(label(s.body, "muted", wrap=True))

        if s.current or s.proposed:
            change = QHBoxLayout()
            change.setSpacing(10)
            if s.current:
                change.addWidget(label(f"<span style='color:{theme.FAINT}'>{tr('upgrade.now')}</span>&nbsp; {s.current}"))
            if s.proposed:
                change.addWidget(label("➜", "accent"))
                change.addWidget(label(f"<b style='color:{theme.ACCENT}'>{s.proposed}</b>"))
            change.addStretch(1)
            main.addLayout(change)

        if s.options:
            main.addWidget(self._options_table(s, currency))

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        if s.search_query:
            price_btn = QPushButton(tr("upgrade.check_prices"))
            price_btn.setIcon(icons.icon("tag", theme.TEXT))
            price_btn.clicked.connect(lambda: open_url(price_search_url(s.search_query)))
            buttons.addWidget(price_btn)
        if s.benchmark_query:
            bench_btn = QPushButton(tr("upgrade.benchmarks"))
            bench_btn.setObjectName("ghost")
            bench_btn.setIcon(icons.icon("play", theme.MUTED))
            bench_btn.clicked.connect(lambda: open_url(benchmark_search_url(s.benchmark_query)))
            buttons.addWidget(bench_btn)
        buttons.addStretch(1)
        if s.search_query or s.benchmark_query:
            main.addLayout(buttons)
        outer.addLayout(main, 1)

        side = QVBoxLayout()
        side.setSpacing(4)
        if s.gain_text:
            gain = label(s.gain_text, "gain")
            gain.setWordWrap(True)
            gain.setMaximumWidth(190)
            side.addWidget(gain)
            side.addWidget(label(tr("upgrade.expected_gain"), "faint"))
        if s.cost_min:
            side.addSpacing(8)
            side.addWidget(label(fmt.money_range(s.cost_min, s.cost_max, currency), "bigValue"))
            side.addWidget(label(tr("upgrade.approx_cost"), "faint"))
        side.addStretch(1)
        if s.gain_text or s.cost_min:
            outer.addLayout(side)

    @staticmethod
    def _options_table(s: Suggestion, currency: str) -> QFrame:
        frame = QFrame()
        frame.setObjectName("subcard")
        grid = QGridLayout(frame)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)
        headers = [tr("opt.model"), tr("opt.fps"), tr("opt.gain"), tr("opt.price"), ""]
        for column, text in enumerate(headers):
            grid.addWidget(label(text.upper(), "cardTitle"), 0, column)
        for row, option in enumerate(s.options, start=1):
            name = label(f"<b>{option.name}</b><br><span style='color:{theme.FAINT}; font-size:11px'>{option.note}</span>", wrap=True)
            grid.addWidget(name, row, 0)
            grid.addWidget(label(f"~{option.fps:.0f}"), row, 1)
            grid.addWidget(label(fmt.percent(option.gain), "accent"), row, 2)
            grid.addWidget(label(fmt.money(option.price, currency)), row, 3)
            if option.recommended:
                grid.addWidget(Chip(tr("opt.best_value"), theme.ACCENT, filled=True), row, 4)
            else:
                link = QPushButton(tr("opt.prices"))
                link.setObjectName("link")
                link.clicked.connect(lambda _=False, q=option.name: open_url(price_search_url(q)))
                grid.addWidget(link, row, 4)
        grid.setColumnStretch(0, 1)
        return frame
