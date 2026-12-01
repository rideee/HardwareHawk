"""Upgrade page: bottleneck analysis, then suggestions grouped by what they mean for the user.

* Settings to fix   - something is configured wrongly and costs performance (free to fix)
* Hardware upgrades - parts worth buying, rated by expected impact, each with a detail window
* Tips              - optional advice that depends on personal preference
* No change needed  - components that are fine
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ... import formatting as fmt
from ...i18n import tr
from ...upgrade.advisor import TARGET_RESOLUTIONS, Analysis, Suggestion, UpgradeOption
from ...upgrade.explain import benchmark_search_url, price_search_url
from .. import icons, theme
from ..widgets import Card, Chip, PerfBar, label
from .product_dialog import ProductDialog

CATEGORY_ICONS = {"gpu": "gpu", "cpu": "cpu", "ram": "ram", "storage": "disk", "display": "monitor", "tip": "bolt", "combo": "upgrade"}
IMPACT_COLORS = {"big": theme.ACCENT, "medium": theme.ACCENT_2, "small": theme.INFO, "monitor": theme.WARN}
KIND_COLORS = {"fix": theme.WARN, "tip": theme.INFO, "ok": theme.ACCENT_DIM}


def open_url(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


class UpgradePage(QScrollArea):
    update_requested = Signal()
    target_changed = Signal(object)  # (width, height) or None for the current monitor
    simulation_off = Signal()

    def __init__(self, analysis: Analysis, building: bool = False, market_mismatch: bool = False, simulated: str = "") -> None:
        super().__init__()
        self.analysis = analysis
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        content.setObjectName("page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 28, 32, 32)
        layout.setSpacing(18)

        layout.addWidget(label(tr("upgrade.title"), "h1"))
        layout.addWidget(label(tr("upgrade.subtitle"), "muted", wrap=True))
        if simulated:
            layout.addWidget(self._simulation_banner(simulated))
        layout.addWidget(self._target_selector())
        if analysis.db_origin != "web" or building or market_mismatch:
            layout.addWidget(self._database_banner(building, market_mismatch))
        layout.addWidget(self._bottleneck_card())
        layout.addLayout(self._summary_row())

        fixes, upgrades, tips, fine = (analysis.of_kind(k) for k in ("fix", "upgrade", "tip", "ok"))
        if fixes:
            layout.addLayout(self._section(tr("section.fix"), tr("section.fix_hint"), "alert", theme.WARN))
            for suggestion in fixes:
                layout.addWidget(SimpleCard(suggestion))
        layout.addLayout(self._section(tr("section.upgrade"), tr("section.upgrade_hint"), "upgrade", theme.ACCENT))
        if upgrades:
            layout.addWidget(self._impact_legend())
            for suggestion in upgrades:
                layout.addWidget(UpgradeCard(suggestion, analysis, self))
        else:
            layout.addWidget(label(tr("section.upgrade_none"), "muted", wrap=True))
        if tips:
            layout.addLayout(self._section(tr("section.tip"), tr("section.tip_hint"), "bolt", theme.INFO))
            for suggestion in tips:
                layout.addWidget(SimpleCard(suggestion))
        if fine:
            layout.addLayout(self._section(tr("section.ok"), tr("section.ok_hint"), "check", theme.ACCENT_DIM))
            layout.addWidget(self._ok_list(fine))

        layout.addWidget(self._database_footer())
        layout.addStretch(1)
        self.setWidget(content)

    def _simulation_banner(self, summary: str) -> QFrame:
        frame = QFrame()
        frame.setObjectName("subcard")
        frame.setStyleSheet(f"QFrame#subcard {{ border: 2px solid {theme.WARN}; background: rgba(255,181,71,0.07); }}")
        row = QHBoxLayout(frame)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(14)
        mark = label()
        mark.setPixmap(icons.pixmap("simulator", theme.WARN, 26))
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        title = label(tr("sim.banner_title").upper(), "cardTitle")
        title.setStyleSheet(f"color:{theme.WARN};")
        texts.addWidget(title)
        texts.addWidget(label(tr("sim.banner_text"), wrap=True))
        texts.addWidget(label(summary, "accent", wrap=True))
        row.addLayout(texts, 1)
        off = QPushButton(tr("sim.disable"))
        off.clicked.connect(self.simulation_off.emit)
        row.addWidget(off, 0, Qt.AlignmentFlag.AlignVCenter)
        return frame

    def _emit_target(self) -> None:
        data = self.combo.currentData() or ""
        self.target_changed.emit(tuple(int(v) for v in data.split("x")) if data else None)

    # -- building blocks --------------------------------------------------------
    def _target_selector(self) -> QFrame:
        """Which resolution to analyse: the current monitor or a planned one."""
        a = self.analysis
        frame = QFrame()
        frame.setObjectName("subcard")
        if a.target_active:
            frame.setStyleSheet(f"QFrame#subcard {{ border: 1px solid {theme.WARN}; }}")
        row = QHBoxLayout(frame)
        row.setContentsMargins(16, 12, 16, 12)
        row.setSpacing(14)
        mark = label()
        mark.setPixmap(icons.pixmap("monitor", theme.WARN if a.target_active else theme.ACCENT, 24))
        row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(label(tr("target.title").upper(), "cardTitle"))
        if a.target_active:
            texts.addWidget(label(tr("target.active", res=fmt.resolution(a.width, a.height),
                                     monitor=fmt.resolution(a.monitor_width, a.monitor_height)), "accent", wrap=True))
        texts.addWidget(label(tr("target.hint"), "faint", wrap=True))
        row.addLayout(texts, 1)

        self.combo = QComboBox()
        self.combo.setMinimumWidth(260)
        monitor = (a.monitor_width, a.monitor_height)
        self.combo.addItem(tr("target.monitor", res=fmt.resolution(*monitor)), "")
        for key, w, h in TARGET_RESOLUTIONS:
            if (w, h) != monitor:
                self.combo.addItem(f"{key} - {fmt.resolution(w, h)}", f"{w}x{h}")
        if a.target_active:
            self.combo.setCurrentIndex(max(0, self.combo.findData(f"{a.width}x{a.height}")))
        self.combo.currentIndexChanged.connect(self._emit_target)
        row.addWidget(self.combo, 0, Qt.AlignmentFlag.AlignVCenter)
        return frame

    @staticmethod
    def _section(title: str, hint: str, icon_name: str, color: str) -> QVBoxLayout:
        box = QVBoxLayout()
        box.setSpacing(2)
        box.setContentsMargins(0, 10, 0, 0)
        row = QHBoxLayout()
        row.setSpacing(10)
        mark = label()
        mark.setPixmap(icons.pixmap(icon_name, color, 20))
        row.addWidget(mark)
        row.addWidget(label(title, "h2"))
        row.addStretch(1)
        box.addLayout(row)
        box.addWidget(label(hint, "muted", wrap=True))
        return box

    @staticmethod
    def _impact_legend() -> QFrame:
        frame = QFrame()
        frame.setObjectName("subcard")
        row = QHBoxLayout(frame)
        row.setContentsMargins(14, 8, 14, 8)
        row.setSpacing(10)
        row.addWidget(label(tr("impact.legend"), "faint"))
        for impact in ("big", "medium", "small"):
            row.addWidget(Chip(tr(f"impact.{impact}"), IMPACT_COLORS[impact]))
            row.addWidget(label(tr(f"impact.{impact}_range"), "faint"))
        row.addStretch(1)
        return frame

    def _database_banner(self, building: bool, market_mismatch: bool = False) -> QFrame:
        frame = QFrame()
        frame.setObjectName("subcard")
        frame.setStyleSheet(f"QFrame#subcard {{ border: 1px solid {theme.WARN}; }}")
        row = QHBoxLayout(frame)
        row.setContentsMargins(16, 12, 16, 12)
        mark = label()
        mark.setPixmap(icons.pixmap("globe", theme.WARN, 22))
        row.addWidget(mark)
        text = tr("db.banner_building") if building else tr("db.banner_market") if market_mismatch else tr("db.banner_seed")
        row.addWidget(label(text, wrap=True), 1)
        if not building:
            button = QPushButton(tr("db.build_now"))
            button.setObjectName("primary")
            button.clicked.connect(self.update_requested.emit)
            row.addWidget(button)
        return frame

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
        card.body.addWidget(label(tr("bottleneck.result", fps=round(a.fps), refresh=a.refresh or "?"), "accent", wrap=True))
        card.body.addWidget(label(tr("bottleneck.table_title").upper(), "cardTitle"))
        card.body.addWidget(self._resolution_table())
        card.body.addWidget(label(tr("bottleneck.table_hint"), "muted", wrap=True))
        card.body.addWidget(label(tr("bottleneck.disclaimer"), "faint", wrap=True))
        return card

    def _resolution_table(self) -> QFrame:
        """Bottleneck per popular resolution (16:9 plus the monitor's ultrawide group)."""
        frame = QFrame()
        frame.setObjectName("subcard")
        grid = QGridLayout(frame)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(6)
        headers = [tr("res.resolution"), tr("res.cpu_limit"), tr("res.gpu_limit"), tr("res.fps"), tr("res.limited_by")]
        for column, text in enumerate(headers):
            grid.addWidget(label(text.upper(), "cardTitle"), 0, column)
        row = 1
        group = None
        for r in self.analysis.resolution_rows:
            if r.group != group:
                group = r.group
                grid.addWidget(label(f"<b style='color:{theme.ACCENT_2}'>{tr('res.group_' + group.replace(':', '_'))}</b>"), row, 0, 1, 5)
                row += 1
            style = f"color:{theme.ACCENT}; font-weight:600;" if r.native else ""
            name = f"{r.label} <span style='color:{theme.FAINT}'>{fmt.resolution(r.width, r.height)}</span>"
            if r.native and self.analysis.target_active:
                name += f" &nbsp;<span style='color:{theme.WARN}'>● {tr('res.selected')}</span>"
            elif r.native:
                name += f" &nbsp;<span style='color:{theme.ACCENT}'>● {tr('res.yours')}</span>"
            if r.monitor and self.analysis.target_active:
                name += f" &nbsp;<span style='color:{theme.MUTED}'>● {tr('res.yours')}</span>"
            name_label = label(name)
            name_label.setStyleSheet(style)
            grid.addWidget(name_label, row, 0)
            grid.addWidget(label(f"~{r.cpu_cap:.0f}"), row, 1)
            grid.addWidget(label(f"~{r.gpu_cap:.0f}"), row, 2)
            fps_label = label(f"~{r.fps:.0f} FPS")
            fps_label.setStyleSheet(f"color:{theme.fps_color(r.fps)}; font-weight:700;")
            grid.addWidget(fps_label, row, 3)
            color = theme.ACCENT if r.bottleneck == "balanced" else theme.WARN
            grid.addWidget(Chip(tr(f"bottleneck.{r.bottleneck}_short"), color), row, 4, Qt.AlignmentFlag.AlignLeft)
            row += 1
        grid.setColumnStretch(0, 1)
        return frame

    def _summary_row(self) -> QHBoxLayout:
        """Three plain-language tiles: what to buy, what to fix, what is fine."""
        a = self.analysis
        row = QHBoxLayout()
        row.setSpacing(16)
        priced = [s for s in a.of_kind("upgrade") if s.gain and s.cost_min]
        if priced:
            best = max(priced, key=lambda s: (s.impact == "big", s.gain))
            row.addWidget(self._tile(tr("tile.recommended"), f"{best.proposed}", tr("tile.recommended_sub", gain=fmt.percent(best.gain), price=fmt.money(best.cost_min, a.currency))))
        else:
            row.addWidget(self._tile(tr("tile.recommended"), tr("tile.none"), tr("tile.none_sub")))
        fixes = len(a.of_kind("fix"))
        row.addWidget(self._tile(tr("tile.fix"), str(fixes), tr("tile.fix_sub") if fixes else tr("tile.fix_none"), theme.WARN if fixes else theme.ACCENT))
        components = {s.category for s in a.suggestions if s.category not in ("tip", "display")}
        fine = {s.category for s in a.of_kind("ok")}
        row.addWidget(self._tile(tr("tile.ok"), f"{len(fine)} / {len(components)}", tr("tile.ok_sub")))
        return row

    @staticmethod
    def _tile(title: str, value: str, sub: str, color: str = theme.ACCENT) -> Card:
        card = Card()
        card.body.addWidget(label(title.upper(), "cardTitle"))
        value_label = label(value, "gain", wrap=True)
        value_label.setStyleSheet(f"color:{color};")
        card.body.addWidget(value_label)
        card.body.addWidget(label(sub, "muted", wrap=True))
        return card

    @staticmethod
    def _ok_list(items: list[Suggestion]) -> QFrame:
        frame = QFrame()
        frame.setObjectName("card")
        box = QVBoxLayout(frame)
        box.setContentsMargins(20, 14, 20, 14)
        box.setSpacing(8)
        for suggestion in items:
            row = QHBoxLayout()
            row.setSpacing(10)
            mark = label()
            mark.setPixmap(icons.pixmap(CATEGORY_ICONS.get(suggestion.category, "check"), theme.ACCENT_DIM, 18))
            row.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(label(f"<b>{suggestion.title}</b> &nbsp;<span style='color:{theme.MUTED}'>{suggestion.body}</span>", wrap=True), 1)
            box.addLayout(row)
        return frame

    def _database_footer(self) -> QFrame:
        a = self.analysis
        frame = QFrame()
        frame.setObjectName("subcard")
        row = QHBoxLayout(frame)
        row.setContentsMargins(16, 12, 16, 12)
        if a.db_origin == "web":
            names = ", ".join(sorted({s["name"].split(" - ")[0] for s in a.db_sources if s.get("ok")}))
            text = tr("db.footer_web", date=a.db_built.replace("T", " ")[:16], sources=names)
        else:
            text = tr("db.footer_seed")
        row.addWidget(label(text, "faint", wrap=True), 1)
        button = QPushButton(tr("db.refresh"))
        button.setIcon(icons.icon("refresh", theme.TEXT))
        button.clicked.connect(self.update_requested.emit)
        row.addWidget(button)
        return frame


class SimpleCard(QFrame):
    """Fix / tip card: what, why, how to do it."""

    def __init__(self, s: Suggestion) -> None:
        super().__init__()
        self.setObjectName("card")
        color = KIND_COLORS.get(s.kind, theme.ACCENT)
        self.setStyleSheet(f"QFrame#card {{ border-left: 3px solid {color}; }}")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(16)
        mark = label()
        mark.setPixmap(icons.pixmap(CATEGORY_ICONS.get(s.category, "bolt"), color, 24))
        outer.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)

        main = QVBoxLayout()
        main.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(label(s.title, "h2", wrap=True), 1)
        head.addWidget(Chip(tr(f"kindlabel.{s.kind}"), color))
        main.addLayout(head)
        main.addWidget(label(s.body, "muted", wrap=True))
        if s.current and s.proposed:
            main.addWidget(label(f"<span style='color:{theme.FAINT}'>{tr('upgrade.now')}</span>&nbsp; {s.current} &nbsp;➜&nbsp; <b style='color:{theme.ACCENT}'>{s.proposed}</b>"))
        if s.how_to:
            how = QFrame()
            how.setObjectName("subcard")
            how_box = QVBoxLayout(how)
            how_box.setContentsMargins(12, 8, 12, 8)
            how_box.addWidget(label(tr("upgrade.how_to").upper(), "cardTitle"))
            how_box.addWidget(label(s.how_to, wrap=True))
            main.addWidget(how)
        if s.benchmark_query:
            more = QPushButton(tr("upgrade.learn_more"))
            more.setObjectName("link")
            more.clicked.connect(lambda: open_url(benchmark_search_url(s.benchmark_query).replace("+benchmark", "")))
            main.addWidget(more, 0, Qt.AlignmentFlag.AlignLeft)
        outer.addLayout(main, 1)
        if s.gain_text:
            side = QVBoxLayout()
            gain = label(s.gain_text, "accent", wrap=True)
            gain.setStyleSheet("font-size:15px;")
            gain.setFixedWidth(190)
            side.addWidget(gain)
            side.addWidget(label(tr("upgrade.expected_effect"), "faint"))
            side.addStretch(1)
            outer.addLayout(side)


class UpgradeCard(QFrame):
    """Hardware upgrade with impact rating, alternatives table and detail windows."""

    def __init__(self, s: Suggestion, analysis: Analysis, page: QWidget) -> None:
        super().__init__()
        self.suggestion, self.analysis, self.page = s, analysis, page
        self.setObjectName("card")
        color = IMPACT_COLORS.get(s.impact, theme.ACCENT)
        self.setStyleSheet(f"QFrame#card {{ border-left: 3px solid {color}; }}")
        currency = analysis.currency

        outer = QHBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(18)
        mark = label()
        mark.setPixmap(icons.pixmap(CATEGORY_ICONS.get(s.category, "bolt"), color, 26))
        outer.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)

        main = QVBoxLayout()
        main.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(label(s.title, "h2", wrap=True), 1)
        head.addWidget(Chip(tr(f"impact.{s.impact}"), color))
        main.addLayout(head)
        main.addWidget(label(s.body, "muted", wrap=True))
        if s.current or s.proposed:
            change = f"<span style='color:{theme.FAINT}'>{tr('upgrade.now')}</span>&nbsp; {s.current}"
            if s.proposed:
                change += f" &nbsp;➜&nbsp; <b style='color:{theme.ACCENT}'>{s.proposed}</b>"
            main.addWidget(label(change, wrap=True))
        if s.options:
            main.addWidget(self._options_table(s, currency))

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        recommended = s.recommended
        if recommended:
            why = QPushButton(tr("upgrade.why_this", name=recommended.name))
            why.setObjectName("primary")
            why.setIcon(icons.icon("check", "#06231C"))
            why.clicked.connect(lambda: self.show_details(recommended))
            buttons.addWidget(why)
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
        main.addLayout(buttons)
        outer.addLayout(main, 1)

        side = QVBoxLayout()
        side.setSpacing(4)
        if s.gain_text:
            gain = label(s.gain_text, "gain", wrap=True)
            gain.setMaximumWidth(190)
            if s.gain is None and s.impact != "monitor":
                gain.setStyleSheet("font-size:15px;")  # descriptive effect (e.g. "3-5x faster loading")
            side.addWidget(gain)
            caption = tr("target.fps_caption") if s.impact == "monitor" else tr("upgrade.expected_gain")
            side.addWidget(label(caption, "faint"))
        if s.cost_min:
            side.addSpacing(8)
            side.addWidget(label(fmt.money_range(s.cost_min, s.cost_max, currency), "bigValue"))
            cost_note = tr("upgrade.approx_cost") if currency == "PLN" else tr("upgrade.msrp_cost")
            side.addWidget(label(cost_note, "faint"))
        side.addStretch(1)
        outer.addLayout(side)

    def show_details(self, option: UpgradeOption) -> None:
        ProductDialog(self.analysis, self.suggestion, option, self.window()).exec()

    def _options_table(self, s: Suggestion, currency: str) -> QFrame:
        frame = QFrame()
        frame.setObjectName("subcard")
        grid = QGridLayout(frame)
        grid.setContentsMargins(14, 10, 14, 10)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(6)
        pln = currency == "PLN"
        headers = [tr("opt.model"), tr("opt.fps"), tr("opt.gain"), tr("opt.price") if pln else tr("opt.msrp")]
        if pln:
            headers.append(tr("opt.vs_msrp"))
        headers.append("")
        for column, text in enumerate(headers):
            header = label(text.upper(), "cardTitle")
            if text == tr("opt.vs_msrp"):
                header.setToolTip(tr("opt.vs_msrp_tip"))
            grid.addWidget(header, 0, column)
        for row, option in enumerate(s.options, start=1):
            badge = f" &nbsp;<span style='color:{theme.ACCENT}'>★ {tr('opt.best_value')}</span>" if option.recommended else ""
            name = label(f"<b>{option.name}</b>{badge}<br><span style='color:{theme.FAINT}; font-size:11px'>{option.note}</span>", wrap=True)
            grid.addWidget(name, row, 0)
            grid.addWidget(label(f"~{option.fps:.0f}"), row, 1)
            grid.addWidget(label(fmt.percent(option.gain), "accent"), row, 2)
            grid.addWidget(label(fmt.money(option.price, currency)), row, 3)
            column = 4
            if pln:
                dev = option.entry.get("price_vs_msrp") if option.kind != "cpu_platform" else None
                dev_label = label(fmt.deviation(dev))
                if dev is not None:
                    color = theme.DANGER if dev > 0.25 else theme.WARN if dev > 0.10 else theme.ACCENT
                    dev_label.setStyleSheet(f"color:{color}; font-weight:600;")
                    dev_label.setToolTip(tr("opt.vs_msrp_row", msrp=fmt.msrp_text(option.entry, self.analysis.fx)))
                grid.addWidget(dev_label, row, 4)
                column = 5
            details = QPushButton(tr("opt.details"))
            details.setObjectName("primary" if option.recommended else "ghost")
            details.setCursor(Qt.CursorShape.PointingHandCursor)
            details.clicked.connect(lambda _=False, o=option: self.show_details(o))
            grid.addWidget(details, row, column)
        grid.setColumnStretch(0, 1)
        return frame
