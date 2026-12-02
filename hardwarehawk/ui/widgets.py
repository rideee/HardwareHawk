"""Reusable custom-painted widgets: cards, gauges, bars, charts and layout helpers."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QScrollArea,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import icons, theme


def label(text: str = "", name: str | None = None, wrap: bool = False, selectable: bool = False) -> QLabel:
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    if selectable:
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return widget


def separator() -> QFrame:
    line = QFrame()
    line.setObjectName("separator")
    return line


def icon_label(name: str, color: str = theme.ACCENT, size: int = 20) -> QLabel:
    widget = QLabel()
    widget.setPixmap(icons.pixmap(name, color, size))
    widget.setFixedSize(size + 2, size + 2)
    return widget


class Chip(QLabel):
    """Small rounded pill used for tags such as SSD / NVMe / priority."""

    def __init__(self, text: str, color: str = theme.ACCENT, filled: bool = False) -> None:
        super().__init__(text)
        background = color if filled else _rgba(color, 0.13)
        foreground = "#06231C" if filled else color
        self.setStyleSheet(
            f"background:{background}; color:{foreground}; border-radius:9px; padding:2px 9px;"
            "font-size:11px; font-weight:600;"
        )
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)


def _rgba(hex_color: str, alpha: float) -> str:
    color = QColor(hex_color)
    return f"rgba({color.red()},{color.green()},{color.blue()},{alpha})"


class Card(QFrame):
    """Rounded surface with an icon + uppercase title header."""

    def __init__(self, title: str = "", icon_name: str | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 90))
        self.setGraphicsEffect(shadow)

        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(20, 18, 20, 18)
        self.outer.setSpacing(12)
        self.header = QHBoxLayout()
        self.header.setSpacing(10)
        if icon_name:
            badge = QLabel()
            badge.setPixmap(icons.pixmap(icon_name, theme.ACCENT, 18))
            badge.setFixedSize(34, 34)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setStyleSheet(f"background:{_rgba(theme.ACCENT, 0.10)}; border-radius:10px;")
            self.header.addWidget(badge)
        if title:
            self.header.addWidget(label(title.upper(), "cardTitle"))
        self.header.addStretch(1)
        if icon_name or title:
            self.outer.addLayout(self.header)
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        self.outer.addLayout(self.body)

    def add_header_widget(self, widget: QWidget) -> None:
        self.header.addWidget(widget)


class ClickableCard(Card):
    """Card that navigates somewhere when clicked (used by the overview tiles)."""

    clicked = Signal()

    def __init__(self, title: str = "", icon_name: str | None = None, hint: str = "") -> None:
        super().__init__(title, icon_name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setObjectName("clickcard")
        if hint:
            hint_label = label(hint + " ›", "accent")
            hint_label.setStyleSheet("font-size:12px;")
            self.add_header_widget(hint_label)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class KeyValueGrid(QWidget):
    """Two column list of muted keys and values."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(18)
        self.grid.setVerticalSpacing(7)
        self.grid.setColumnStretch(1, 1)
        self._row = 0

    def add(self, key: str, value: str, accent: bool = False, tip: str = "") -> None:
        if value in (None, "", "0", 0):
            return
        key_label = label(f"{key} <span style='color:{theme.FAINT}'>ⓘ</span>" if tip else key, "kvKey")
        value_label = label(str(value), "accent" if accent else "kvValue", wrap=True, selectable=True)
        if tip:
            key_label.setToolTip(tip)
            value_label.setToolTip(tip)
        self.grid.addWidget(key_label, self._row, 0, Qt.AlignmentFlag.AlignTop)
        self.grid.addWidget(value_label, self._row, 1)
        self._row += 1


class RingGauge(QWidget):
    """Circular score gauge with a teal->cyan gradient arc."""

    def __init__(self, value: float, caption: str, sub: str = "", size: int = 170) -> None:
        super().__init__()
        self.value = max(0.0, min(100.0, value))
        self.caption = caption
        self.sub = sub
        self.setFixedSize(size, size)
        self._shown = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(16)

    def _animate(self) -> None:
        self._shown += (self.value - self._shown) * 0.12 + 0.2
        if self._shown >= self.value:
            self._shown = self.value
            self._timer.stop()
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        margin = 12
        rect = QRectF(margin, margin, self.width() - 2 * margin, self.height() - 2 * margin)
        track = QPen(QColor(theme.SURFACE_3), 12, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(track)
        painter.drawArc(rect, 225 * 16, -270 * 16)

        gradient = QConicalGradient(rect.center(), 225)
        gradient.setColorAt(0.0, QColor(theme.ACCENT))
        gradient.setColorAt(0.75, QColor(theme.ACCENT_2))
        gradient.setColorAt(1.0, QColor(theme.ACCENT))
        painter.setPen(QPen(QBrush(gradient), 12, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(rect, 225 * 16, int(-270 * 16 * self._shown / 100))

        painter.setPen(QColor(theme.TEXT))
        font = QFont(self.font())
        font.setPixelSize(int(self.height() * 0.24))
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(rect.adjusted(0, -14, 0, -14), Qt.AlignmentFlag.AlignCenter, f"{self._shown:.0f}")
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(theme.ACCENT))
        painter.drawText(rect.adjusted(0, 44, 0, 44), Qt.AlignmentFlag.AlignCenter, self.caption.upper())
        if self.sub:
            font.setWeight(QFont.Weight.Normal)
            font.setPixelSize(11)
            painter.setFont(font)
            painter.setPen(QColor(theme.MUTED))
            painter.drawText(rect.adjusted(0, 76, 0, 76), Qt.AlignmentFlag.AlignCenter, self.sub)


class PerfBar(QWidget):
    """Labelled horizontal bar (value 0..1) with gradient fill."""

    def __init__(self, title: str, fraction: float, value_text: str, color: str | None = None, height: int = 8) -> None:
        super().__init__()
        self.title = title
        self.fraction = max(0.0, min(1.0, fraction))
        self.value_text = value_text
        self.color = color
        self.bar_height = height
        self.setMinimumHeight(height + 22)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, fraction: float, value_text: str, color: str | None = None) -> None:
        self.fraction = max(0.0, min(1.0, fraction))
        self.value_text = value_text
        self.color = color
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(200, self.bar_height + 22)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(self.font())
        font.setPixelSize(12)
        painter.setFont(font)
        painter.setPen(QColor(theme.MUTED))
        painter.drawText(QRectF(0, 0, self.width(), 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.title)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(self.color or theme.TEXT))
        painter.drawText(QRectF(0, 0, self.width(), 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.value_text)

        top = self.height() - self.bar_height - 1
        radius = self.bar_height / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.SURFACE_3))
        painter.drawRoundedRect(QRectF(0, top, self.width(), self.bar_height), radius, radius)
        if self.fraction > 0:
            width = max(self.bar_height, self.width() * self.fraction)
            gradient = QLinearGradient(0, 0, width, 0)
            if self.color:
                gradient.setColorAt(0, QColor(self.color).darker(130))
                gradient.setColorAt(1, QColor(self.color))
            else:
                gradient.setColorAt(0, QColor(theme.ACCENT_DIM))
                gradient.setColorAt(1, QColor(theme.ACCENT))
            painter.setBrush(gradient)
            painter.drawRoundedRect(QRectF(0, top, width, self.bar_height), radius, radius)


class FpsChart(QWidget):
    """Horizontal bars with estimated FPS per resolution."""

    def __init__(self, rows: list[tuple[str, str, float]], highlight: str | None = None, scale_max: float = 165.0) -> None:
        super().__init__()
        self.rows = rows  # (label, sub label, fps)
        self.highlight = highlight
        self.scale_max = max(scale_max, max((r[2] for r in rows), default=1) * 1.05)
        self.setMinimumHeight(len(rows) * 34 + 4)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(self.font())
        label_width, value_width, row_height = 118, 70, 34
        bar_width = max(10, self.width() - label_width - value_width)
        for index, (title, sub, fps) in enumerate(self.rows):
            y = index * row_height
            is_highlight = title == self.highlight
            font.setPixelSize(13)
            font.setWeight(QFont.Weight.DemiBold if is_highlight else QFont.Weight.Normal)
            painter.setFont(font)
            painter.setPen(QColor(theme.ACCENT if is_highlight else theme.TEXT))
            painter.drawText(QRectF(0, y, label_width, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
            font.setPixelSize(10)
            font.setWeight(QFont.Weight.Normal)
            painter.setFont(font)
            painter.setPen(QColor(theme.FAINT))
            painter.drawText(QRectF(0, y + 16, label_width, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, sub)

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.SURFACE_3))
            painter.drawRoundedRect(QRectF(label_width, y + 9, bar_width, 10), 5, 5)
            color = QColor(theme.fps_color(fps))
            gradient = QLinearGradient(label_width, 0, label_width + bar_width, 0)
            gradient.setColorAt(0, color.darker(140))
            gradient.setColorAt(1, color)
            painter.setBrush(gradient)
            painter.drawRoundedRect(QRectF(label_width, y + 9, max(10, bar_width * fps / self.scale_max), 10), 5, 5)

            font.setPixelSize(13)
            font.setWeight(QFont.Weight.Bold)
            painter.setFont(font)
            painter.setPen(color)
            painter.drawText(QRectF(label_width + bar_width, y + 2, value_width, 24), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, f"~{fps:.0f} FPS")


class RamSlots(QWidget):
    """Visual memory-slot map: filled slots show module capacity."""

    def __init__(self, modules: list[str], total_slots: int) -> None:
        super().__init__()
        self.modules = modules
        self.total = max(total_slots, len(modules), 1)
        self.setFixedHeight(64)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gap = 10
        width = (self.width() - gap * (self.total - 1)) / self.total
        font = QFont(self.font())
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        for index in range(self.total):
            x = index * (width + gap)
            rect = QRectF(x, 4, width, 44)
            filled = index < len(self.modules)
            if filled:
                gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
                gradient.setColorAt(0, QColor(29, 233, 182, 60))
                gradient.setColorAt(1, QColor(29, 233, 182, 18))
                painter.setBrush(gradient)
                painter.setPen(QPen(QColor(theme.ACCENT), 1.4))
            else:
                painter.setBrush(QColor(theme.SURFACE_2))
                painter.setPen(QPen(QColor(theme.BORDER), 1.2, Qt.PenStyle.DashLine))
            painter.drawRoundedRect(rect, 6, 6)
            # gold contact pins
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.ACCENT if filled else theme.SURFACE_3))
            pins = 7
            for pin in range(pins):
                px = x + 8 + pin * (width - 16) / (pins - 1) - 1.5
                painter.drawRect(QRectF(px, 52, 3, 6))
            painter.setPen(QColor(theme.TEXT if filled else theme.FAINT))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.modules[index] if filled else "—")


class MonitorShape(QWidget):
    """Draws the display as a proportional rectangle with resolution text."""

    def __init__(self, width_px: int, height_px: int, text: str) -> None:
        super().__init__()
        self.ratio = (width_px / height_px) if width_px and height_px else 16 / 9
        self.text = text
        self.setFixedHeight(96)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        max_w, max_h = self.width() - 4, 70
        w = min(max_w, max_h * self.ratio)
        h = w / self.ratio
        x = (self.width() - w) / 2
        rect = QRectF(x, 2 + (max_h - h) / 2, w, h)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0, QColor(29, 233, 182, 45))
        gradient.setColorAt(1, QColor(0, 194, 209, 12))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(theme.ACCENT), 1.6))
        painter.drawRoundedRect(rect, 5, 5)
        painter.setPen(QPen(QColor(theme.FAINT), 2))
        stand_x = self.width() / 2
        painter.drawLine(QPointF(stand_x, rect.bottom() + 2), QPointF(stand_x, 86))
        painter.drawLine(QPointF(stand_x - 18, 88), QPointF(stand_x + 18, 88))
        font = QFont(self.font())
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor(theme.TEXT))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text)


class Spinner(QWidget):
    """Indeterminate loading indicator."""

    def __init__(self, size: int = 56) -> None:
        super().__init__()
        self.setFixedSize(size, size)
        self.angle = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)

    def _tick(self) -> None:
        self.angle = (self.angle + 6) % 360
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(5, 5, self.width() - 10, self.height() - 10)
        painter.setPen(QPen(QColor(theme.SURFACE_3), 5))
        painter.drawEllipse(rect)
        gradient = QConicalGradient(rect.center(), -self.angle)
        gradient.setColorAt(0, QColor(theme.ACCENT))
        gradient.setColorAt(0.7, QColor(29, 233, 182, 0))
        painter.setPen(QPen(QBrush(gradient), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawArc(rect, -self.angle * 16, 250 * 16)


class Sparkline(QWidget):
    """Tiny live history graph (used for CPU / RAM load)."""

    def __init__(self, capacity: int = 60, color: str = theme.ACCENT) -> None:
        super().__init__()
        self.values: list[float] = []
        self.capacity = capacity
        self.color = QColor(color)
        self.setFixedHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def push(self, value: float) -> None:
        self.values = (self.values + [value])[-self.capacity:]
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        if len(self.values) < 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        step = self.width() / (self.capacity - 1)
        offset = self.width() - (len(self.values) - 1) * step
        path = QPainterPath()
        for index, value in enumerate(self.values):
            point = QPointF(offset + index * step, self.height() - 2 - (self.height() - 4) * value / 100)
            path.moveTo(point) if index == 0 else path.lineTo(point)
        fill = QPainterPath(path)
        fill.lineTo(self.width(), self.height())
        fill.lineTo(offset, self.height())
        fill.closeSubpath()
        gradient = QLinearGradient(0, 0, 0, self.height())
        top = QColor(self.color)
        top.setAlpha(70)
        bottom = QColor(self.color)
        bottom.setAlpha(0)
        gradient.setColorAt(0, top)
        gradient.setColorAt(1, bottom)
        painter.fillPath(fill, gradient)
        painter.setPen(QPen(self.color, 1.8))
        painter.drawPath(path)


class ViewportAware:
    """Mixin for grids inside a QScrollArea: lay out by the *visible* width.

    With many columns the content's minimum width can exceed a shrunken window; the grid's own
    width then never decreases and it would keep too many columns. Watching the scroll area's
    viewport fixes that.
    """

    def _viewport(self):
        widget = self.parentWidget()
        while widget is not None:
            if isinstance(widget, QScrollArea):
                return widget.viewport()
            widget = widget.parentWidget()
        return None

    def _watch_viewport(self) -> None:
        viewport = self._viewport()
        if viewport is not None and not getattr(self, "_watching", False):
            viewport.installEventFilter(self)
            self._watching = True

    def available_width(self) -> int:
        viewport = self._viewport()
        if viewport is not None and viewport.width() > 0:
            # Page margins around the grid: viewport width minus what surrounds the grid.
            return max(200, viewport.width() - getattr(self, "side_margins", 64))
        return self.width() or 900

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Resize:
            self._on_viewport_resize()
        return False


class ResponsiveGrid(ViewportAware, QWidget):
    """Masonry layout: as many columns as fit, every card goes to the currently shortest column.

    Columns are independent, so a short card is not followed by an empty gap the height of
    its tallest neighbour (which a plain grid row would create).
    """

    def __init__(self, min_column_width: int = 400, spacing: int = 18, max_columns: int = 3) -> None:
        super().__init__()
        self.min_width = min_column_width
        self.max_columns = max_columns
        self.spacing = spacing
        self.items: list[QWidget] = []
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(spacing)
        self.columns: list[QVBoxLayout] = []
        self._layout_width = -1
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: self._relayout(force=True))

    def add(self, widget: QWidget) -> None:
        self.items.append(widget)
        self._relayout(force=True)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._watch_viewport()
        self._timer.start(0)  # real widths are known only once shown

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._on_viewport_resize()

    def _on_viewport_resize(self) -> None:
        if abs(self.available_width() - self._layout_width) > 40 or self._column_count() != len(self.columns):
            self._timer.start(60)

    def _column_count(self) -> int:
        return max(1, min(self.max_columns, self.available_width() // self.min_width, len(self.items) or 1))

    def _relayout(self, force: bool = False) -> None:
        count = self._column_count()
        if not force and count == len(self.columns):
            return
        for column in self.columns:
            while column.count():
                column.takeAt(0)
            self.row.removeItem(column)
            column.deleteLater()
        self.columns = []
        for _ in range(count):
            column = QVBoxLayout()
            column.setSpacing(self.spacing)
            column.setContentsMargins(0, 0, 0, 0)
            self.row.addLayout(column, 1)
            self.columns.append(column)
        width = self.available_width()
        column_width = max(200, (width - self.spacing * (count - 1)) // count)
        heights = [0] * count
        for widget in self.items:
            target = heights.index(min(heights))
            self.columns[target].addWidget(widget)
            height = widget.heightForWidth(column_width) if widget.hasHeightForWidth() else -1
            heights[target] += (height if height > 0 else widget.sizeHint().height()) + self.spacing
        for column in self.columns:
            column.addStretch(1)
        self._layout_width = self.available_width()


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


class CompareBars(QWidget):
    """Pairs of horizontal bars: current part (muted) vs proposed part (accent) per row."""

    ROW_HEIGHT = 50

    def __init__(self, rows: list[tuple[str, float | None, float | None]], unit: str = "FPS") -> None:
        super().__init__()
        self.rows = rows
        self.unit = unit
        values = [v for _, a, b in rows for v in (a, b) if v]
        self.scale = max(values) * 1.08 if values else 1.0
        self.setMinimumHeight(len(rows) * self.ROW_HEIGHT + 4)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(self.font())
        label_width, value_width = 190, 86
        bar_width = max(20, self.width() - label_width - value_width)
        for index, (title, current, proposed) in enumerate(self.rows):
            y = index * self.ROW_HEIGHT
            font.setPixelSize(12)
            font.setWeight(QFont.Weight.Normal)
            painter.setFont(font)
            painter.setPen(QColor(theme.TEXT))
            painter.drawText(QRectF(0, y + 4, label_width - 10, 36), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, title)
            for offset, value, color in ((6, current, theme.FAINT), (24, proposed, theme.ACCENT)):
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(theme.SURFACE_3))
                painter.drawRoundedRect(QRectF(label_width, y + offset, bar_width, 12), 6, 6)
                if value:
                    painter.setBrush(QColor(color))
                    painter.drawRoundedRect(QRectF(label_width, y + offset, max(12, bar_width * value / self.scale), 12), 6, 6)
                font.setPixelSize(12)
                font.setWeight(QFont.Weight.Bold)
                painter.setFont(font)
                painter.setPen(QColor(color if value else theme.FAINT))
                text = f"{value:.0f} {self.unit}" if value else "—"
                painter.drawText(QRectF(label_width + bar_width, y + offset - 3, value_width, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, text)
