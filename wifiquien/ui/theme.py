"""Colores y hoja de estilos de la ventana.

Un único sitio para el aspecto: fondo gris muy claro, tarjetas blancas con bordes suaves,
barra lateral oscura y un solo color de acento (verde azulado) para lo positivo.
El rojo se reserva para riesgos reales y el ámbar para «conviene mirarlo».
"""

from __future__ import annotations

BG = "#f3f5f8"
SURFACE = "#ffffff"
BORDER = "#e1e6ed"
TEXT = "#1d2733"
MUTED = "#677485"
ACCENT = "#0f8f87"
ACCENT_DARK = "#0b746d"
ACCENT_SOFT = "#e2f3f1"
DANGER = "#c93c3c"
DANGER_SOFT = "#fbe9e9"
WARN = "#b07400"
WARN_SOFT = "#fdf2dd"
INFO = "#3866c9"
INFO_SOFT = "#e7eefb"
NEUTRAL_SOFT = "#eef1f5"
SIDEBAR = "#15212c"
SIDEBAR_TEXT = "#c3cdd8"
SIDEBAR_HOVER = "#203141"

# nivel -> (color, fondo suave, texto corto)
LEVELS = {
    "ok": (ACCENT, ACCENT_SOFT, "Bien"),
    "ojo": (WARN, WARN_SOFT, "Revisar"),
    "riesgo": (DANGER, DANGER_SOFT, "Riesgo"),
    "manual": (INFO, INFO_SOFT, "Compruébalo tú"),
    "info": (MUTED, NEUTRAL_SOFT, "Info"),
}

FONT = "Segoe UI"

QSS = f"""
* {{ font-family: '{FONT}', 'Noto Sans', 'Ubuntu', sans-serif; font-size: 10pt; color: {TEXT}; }}
QMainWindow, #content, QStackedWidget, #page {{ background: {BG}; }}
QDialog {{ background: {BG}; }}

#sidebar {{ background: {SIDEBAR}; }}
#sidebar QLabel {{ color: {SIDEBAR_TEXT}; }}
#brand {{ color: white; font-size: 15pt; font-weight: 600; }}
#brandSub {{ color: #8a99a8; font-size: 8.5pt; }}
#nav {{ background: transparent; border: none; outline: 0; }}
#nav::item {{ color: {SIDEBAR_TEXT}; padding: 8px 12px; margin: 1px 10px; border-radius: 7px; }}
#nav::item:selected {{ background: {ACCENT}; color: white; }}
#nav::item:hover:!selected {{ background: {SIDEBAR_HOVER}; }}
#nav::item:disabled {{ color: #6f8193; font-size: 8pt; font-weight: 600; padding-top: 14px; }}

#topbar {{ background: {SURFACE}; border-bottom: 1px solid {BORDER}; }}
#topTitle {{ font-size: 11pt; font-weight: 600; }}

QFrame#card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}
QFrame#card:hover[clickable="true"] {{ border-color: {ACCENT}; }}
QFrame#soft {{ border-radius: 8px; }}
QLabel {{ background: transparent; }}
QLabel#h1 {{ font-size: 19pt; font-weight: 600; }}
QLabel#h2 {{ font-size: 12.5pt; font-weight: 600; }}
QLabel#h3 {{ font-size: 10.5pt; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#small {{ color: {MUTED}; font-size: 8.8pt; }}
QLabel#big {{ font-size: 22pt; font-weight: 600; }}
QLabel#mono {{ font-family: Consolas, 'DejaVu Sans Mono', monospace; }}

QPushButton {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 7px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {ACCENT}; color: {ACCENT}; }}
QPushButton:pressed {{ background: {ACCENT_SOFT}; }}
QPushButton:disabled {{ color: #a3adb8; background: #f6f7f9; }}
QPushButton[kind="primary"] {{ background: {ACCENT}; color: white; border: 1px solid {ACCENT}; font-weight: 600; }}
QPushButton[kind="primary"]:hover {{ background: {ACCENT_DARK}; color: white; }}
QPushButton[kind="primary"]:disabled {{ background: #9fcfcb; border-color: #9fcfcb; color: white; }}
QPushButton[kind="link"] {{ border: none; background: transparent; color: {ACCENT}; padding: 2px 4px; font-weight: 600; }}
QPushButton[kind="link"]:hover {{ text-decoration: underline; }}

QLineEdit, QComboBox, QPlainTextEdit, QTextEdit, QSpinBox {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 7px; padding: 6px 8px;
    selection-background-color: {ACCENT}; selection-color: white; }}
QLineEdit, QComboBox {{ min-height: 22px; }}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; border: 1px solid {BORDER};
    selection-background-color: {ACCENT_SOFT}; selection-color: {TEXT}; outline: 0; }}

QTableWidget, QTreeWidget, QListWidget#plain {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 9px;
    gridline-color: transparent; alternate-background-color: #f8fafb; outline: 0;
    selection-background-color: {ACCENT_SOFT}; selection-color: {TEXT}; }}
QTableWidget::item {{ padding: 4px 8px; border-bottom: 1px solid #eef1f4; }}
QHeaderView::section {{ background: {SURFACE}; border: none; border-bottom: 1px solid {BORDER};
    padding: 9px 8px; font-weight: 600; color: {MUTED}; }}
QTableCornerButton::section {{ background: {SURFACE}; border: none; }}

QTextBrowser {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 9px; padding: 12px; }}

QTabWidget::pane {{ border: none; background: transparent; }}
QTabBar::tab {{ background: transparent; padding: 8px 16px; margin-right: 4px; color: {MUTED};
    border: none; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {ACCENT}; border-bottom: 2px solid {ACCENT}; font-weight: 600; }}
QTabBar::tab:hover:!selected {{ color: {TEXT}; }}

QProgressBar {{ background: {BORDER}; border: none; border-radius: 3px; max-height: 6px; text-align: center; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}
QProgressBar#gauge {{ max-height: 14px; border-radius: 7px; }}
QProgressBar#gauge::chunk {{ border-radius: 7px; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #c9d1da; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #aab5c1; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #c9d1da; border-radius: 4px; min-width: 30px; }}

QCheckBox {{ spacing: 8px; }}
QToolTip {{ background: {TEXT}; color: white; border: none; padding: 6px 8px; border-radius: 4px; }}
QMenu {{ background: {SURFACE}; border: 1px solid {BORDER}; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: {ACCENT_SOFT}; color: {TEXT}; }}
QGraphicsView {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}
"""


def apply(app) -> None:
    from PySide6.QtGui import QFont

    app.setStyle("Fusion")  # base neutra igual en Windows y Linux
    app.setFont(QFont(FONT, 10))
    app.setStyleSheet(QSS)
