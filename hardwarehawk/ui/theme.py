"""Colour palette and the global Qt style sheet (dark mode with a teal-green accent)."""

ACCENT = "#1DE9B6"  # teal-green signature colour
ACCENT_2 = "#00C2D1"  # cyan end of the accent gradient
ACCENT_DIM = "#13A884"
BG = "#0D1014"
SIDEBAR = "#11151B"
SURFACE = "#161B22"
SURFACE_2 = "#1C222B"
SURFACE_3 = "#232A35"
BORDER = "#252C37"
TEXT = "#E6EBF1"
MUTED = "#8A94A6"
FAINT = "#5B6475"
WARN = "#FFB547"
DANGER = "#FF5C7A"
INFO = "#5AB8FF"

FONT_FAMILY = "Segoe UI Variable Text, Segoe UI, sans-serif"


def fps_color(fps: float) -> str:
    if fps < 40:
        return DANGER
    if fps < 60:
        return WARN
    return ACCENT


STYLE_SHEET = f"""
* {{
    font-family: {FONT_FAMILY};
    color: {TEXT};
    outline: none;
}}
QMainWindow, QWidget#root, QStackedWidget, QScrollArea, QWidget#page {{
    background: {BG};
}}
QWidget#sidebar {{
    background: {SIDEBAR};
    border-right: 1px solid {BORDER};
}}
QLabel {{ background: transparent; font-size: 13px; }}
QLabel#h1 {{ font-size: 26px; font-weight: 700; }}
QLabel#h2 {{ font-size: 17px; font-weight: 600; }}
QLabel#cardTitle {{ font-size: 12px; font-weight: 600; color: {MUTED}; letter-spacing: 1.5px; }}
QLabel#bigValue {{ font-size: 19px; font-weight: 650; }}
QLabel#accent {{ color: {ACCENT}; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#faint {{ color: {FAINT}; font-size: 12px; }}
QLabel#kvKey {{ color: {MUTED}; }}
QLabel#kvValue {{ font-weight: 500; }}
QLabel#gain {{ color: {ACCENT}; font-size: 20px; font-weight: 700; }}

QFrame#card {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame#card:hover {{ border: 1px solid #2F3846; }}
QFrame#clickcard {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 14px;
}}
QFrame#clickcard:hover {{ border: 1px solid {ACCENT_DIM}; background: #18202A; }}
QFrame#subcard {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 10px;
}}
QFrame#hero {{
    border: 1px solid {BORDER};
    border-radius: 18px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #13201F, stop:0.45 {SURFACE}, stop:1 {SURFACE});
}}
QFrame#separator {{ background: {BORDER}; max-height: 1px; min-height: 1px; border: none; }}

QPushButton#nav {{
    text-align: left;
    padding: 8px 16px;
    border: none;
    border-radius: 10px;
    font-size: 14px;
    color: {MUTED};
    background: transparent;
}}
QPushButton#nav:hover {{ background: {SURFACE_2}; color: {TEXT}; }}
QPushButton#nav:checked {{
    background: rgba(29, 233, 182, 0.10);
    color: {ACCENT};
    font-weight: 600;
}}

QPushButton {{
    background: {SURFACE_3};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 8px 16px;
    font-size: 13px;
}}
QPushButton:hover {{ border-color: {ACCENT_DIM}; color: {ACCENT}; }}
QPushButton:pressed {{ background: {SURFACE_2}; }}
QPushButton:disabled {{ color: {FAINT}; border-color: {BORDER}; }}
QPushButton#primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 {ACCENT_2});
    color: #06231C;
    border: none;
    font-weight: 700;
}}
QPushButton#primary:hover {{ background: {ACCENT}; color: #031A14; }}
QPushButton#ghost {{ background: transparent; border: 1px solid {BORDER}; color: {MUTED}; }}
QPushButton#ghost:hover {{ color: {ACCENT}; border-color: {ACCENT_DIM}; }}
QPushButton#link {{ background: transparent; border: none; color: {ACCENT}; padding: 4px 6px; text-align: left; }}
QPushButton#link:hover {{ text-decoration: underline; }}

QComboBox {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    border-radius: 9px;
    padding: 7px 12px;
    min-width: 180px;
}}
QComboBox:hover {{ border-color: {ACCENT_DIM}; }}
QComboBox::drop-down {{ border: none; width: 26px; }}
QComboBox QAbstractItemView {{
    background: {SURFACE_2};
    border: 1px solid {BORDER};
    selection-background-color: rgba(29, 233, 182, 0.18);
    selection-color: {ACCENT};
    padding: 4px;
}}
QCheckBox {{ spacing: 10px; font-size: 13px; background: transparent; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border-radius: 5px;
    border: 1px solid {FAINT}; background: {SURFACE_2};
}}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}

QScrollArea {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
QScrollBar::handle:vertical {{ background: {SURFACE_3}; border-radius: 4px; min-height: 40px; }}
QScrollBar::handle:vertical:hover {{ background: {ACCENT_DIM}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
QScrollBar:horizontal {{ height: 0; }}

QToolTip {{
    background: {SURFACE_3}; color: {TEXT}; border: 1px solid {ACCENT_DIM};
    padding: 6px 8px; border-radius: 6px;
}}
QMessageBox, QFileDialog {{ background: {SURFACE}; }}
"""
