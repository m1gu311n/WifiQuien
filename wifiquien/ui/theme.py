"""Sistema de diseño de WifiQuién: paletas clara y oscura, tipografía y hoja de estilos.

Un único sitio para el aspecto. Las páginas leen los colores como `theme.ACCENT`, `theme.TEXT`…
en el momento de pintar, así que cambiar de tema solo exige volver a construir la interfaz
(`MainWindow.rebuild_ui`).

Principios:
- Superficies neutras y un solo color de marca (verde azulado «WifiQuién») para lo positivo
  y las acciones principales.
- El rojo se reserva para riesgos reales, el ámbar para «conviene mirarlo» y el azul para
  información o tareas manuales.
- El modo oscuro tiene su propia paleta (no es una inversión): fondos azul pizarra, texto
  con contraste AA y colores de estado más luminosos para que se lean sobre fondo oscuro.
"""

from __future__ import annotations

LIGHT = {
    "BG": "#f4f6f9", "SURFACE": "#ffffff", "SURFACE_2": "#f8fafc", "BORDER": "#e2e7ee", "LINE": "#eef1f5",
    "TEXT": "#18212c", "MUTED": "#64717f", "FAINT": "#9aa6b3",
    "ACCENT": "#0e8a82", "ACCENT_DARK": "#0a6f68", "ACCENT_SOFT": "#e1f3f1", "ON_ACCENT": "#ffffff",
    "DANGER": "#c8373a", "DANGER_SOFT": "#fbe8e8",
    "WARN": "#a86b00", "WARN_SOFT": "#fdf1db",
    "INFO": "#3462c4", "INFO_SOFT": "#e6edfb",
    "VIOLET": "#7c3aed", "VIOLET_SOFT": "#ece7fb",
    "NEUTRAL_SOFT": "#edf0f4",
    "SIDEBAR": "#111b25", "SIDEBAR_TEXT": "#b9c5d1", "SIDEBAR_HOVER": "#1b2835", "SIDEBAR_MUTED": "#6b7d8f",
    "SCROLL": "#cbd3dc", "SCROLL_HOVER": "#a9b5c2", "CHART_GRID": "#edf0f4", "CHART_BAR": "#bcc7d2",
    "LINK_LINE": "#cdd6df", "CODE_BG": "#eef3f6", "TOOLTIP_BG": "#18212c", "TOOLTIP_TEXT": "#ffffff",
    "DISABLED_BG": "#f3f5f7", "DISABLED_TEXT": "#a3adb8", "PRIMARY_DISABLED": "#9fcfcb",
}

# Modo oscuro «ciberseguridad»: fondos azul marino muy oscuros, cian tecnológico como color de marca,
# y azul/violeta/verde/rojo para información, laboratorio, estado correcto y alerta.
DARK = {
    "BG": "#080d18", "SURFACE": "#111c2e", "SURFACE_2": "#0d1524", "BORDER": "#243248", "LINE": "#1a2740",
    "TEXT": "#f1f5f9", "MUTED": "#94a3b8", "FAINT": "#5a6b80",
    "ACCENT": "#06b6d4", "ACCENT_DARK": "#0891b2", "ACCENT_SOFT": "#0b2e3a", "ON_ACCENT": "#04202a",
    "DANGER": "#ef4444", "DANGER_SOFT": "#2c1518",
    "WARN": "#f59e0b", "WARN_SOFT": "#2e2410",
    "INFO": "#3b82f6", "INFO_SOFT": "#13223f",
    "VIOLET": "#8b5cf6", "VIOLET_SOFT": "#1d1740",
    "NEUTRAL_SOFT": "#16202f",
    "SIDEBAR": "#060a12", "SIDEBAR_TEXT": "#aab7c6", "SIDEBAR_HOVER": "#121d2e", "SIDEBAR_MUTED": "#5b6b7d",
    "SCROLL": "#243248", "SCROLL_HOVER": "#35485f", "CHART_GRID": "#1a2638", "CHART_BAR": "#33465c",
    "LINK_LINE": "#243248", "CODE_BG": "#0c1626", "TOOLTIP_BG": "#f1f5f9", "TOOLTIP_TEXT": "#080d18",
    "DISABLED_BG": "#111b29", "DISABLED_TEXT": "#4b5a6b", "PRIMARY_DISABLED": "#0a4a56",
}

MODES = {"claro": LIGHT, "oscuro": DARK}
MODE = "claro"
FONT = "Segoe UI"
FONT_MONO = "Cascadia Mono"

# Estos nombres se rellenan con la paleta activa (ver `set_mode`)
BG = SURFACE = SURFACE_2 = BORDER = LINE = TEXT = MUTED = FAINT = ""
ACCENT = ACCENT_DARK = ACCENT_SOFT = ON_ACCENT = ""
DANGER = DANGER_SOFT = WARN = WARN_SOFT = INFO = INFO_SOFT = NEUTRAL_SOFT = ""
VIOLET = VIOLET_SOFT = ""
SIDEBAR = SIDEBAR_TEXT = SIDEBAR_HOVER = SIDEBAR_MUTED = ""
SCROLL = SCROLL_HOVER = CHART_GRID = CHART_BAR = LINK_LINE = CODE_BG = TOOLTIP_BG = TOOLTIP_TEXT = ""
DISABLED_BG = DISABLED_TEXT = PRIMARY_DISABLED = ""
LEVELS: dict[str, tuple[str, str, str]] = {}
SEVERITY: dict[str, tuple[str, str]] = {}


def set_mode(mode: str) -> None:
    """Activa la paleta "claro" u "oscuro" (cualquier otro valor: claro)."""
    global MODE, LEVELS, SEVERITY
    MODE = mode if mode in MODES else "claro"
    globals().update(MODES[MODE])
    # nivel -> (color, fondo suave, texto corto)
    LEVELS = {
        "ok": (ACCENT, ACCENT_SOFT, "Bien"),
        "ojo": (WARN, WARN_SOFT, "Revisar"),
        "riesgo": (DANGER, DANGER_SOFT, "Riesgo"),
        "manual": (INFO, INFO_SOFT, "Compruébalo tú"),
        "info": (MUTED, NEUTRAL_SOFT, "Info"),
    }
    # gravedad de alertas y auditoría -> (color, fondo suave)
    SEVERITY = {
        "info": (MUTED, NEUTRAL_SOFT),
        "baja": (INFO, INFO_SOFT),
        "media": (WARN, WARN_SOFT),
        "alta": (DANGER, DANGER_SOFT),
        "critica": ("#ffffff", DANGER),
    }


set_mode("claro")


def is_dark() -> bool:
    return MODE == "oscuro"


def qss() -> str:
    return f"""
* {{ font-family: '{FONT}', 'Inter', 'Noto Sans', 'Ubuntu', sans-serif; font-size: 10pt; color: {TEXT}; }}
QMainWindow, #content, QStackedWidget, #page {{ background: {BG}; }}
QDialog, QMessageBox, QInputDialog {{ background: {BG}; }}

#sidebar {{ background: {SIDEBAR}; border-right: 1px solid {SIDEBAR_HOVER}; }}
#sidebar QLabel {{ color: {SIDEBAR_TEXT}; }}
#brand {{ color: #ffffff; font-size: 14.5pt; font-weight: 700; letter-spacing: 0.2px; }}
#brandSub {{ color: {SIDEBAR_MUTED}; font-size: 8.5pt; }}
#nav {{ background: transparent; border: none; outline: 0; }}
#nav::item {{ color: {SIDEBAR_TEXT}; padding: 5px 10px; margin: 0px 10px; border-radius: 7px; }}
#nav::item:selected {{ background: {SIDEBAR_HOVER}; color: #ffffff; border-left: 3px solid {ACCENT}; }}
#nav::item:hover:!selected {{ background: {SIDEBAR_HOVER}; }}
#nav::item:disabled {{ color: {SIDEBAR_MUTED}; font-size: 7.6pt; font-weight: 700; padding-top: 9px; padding-bottom: 2px; }}
QPushButton#themeToggle {{ background: transparent; border: 1px solid {SIDEBAR_HOVER}; color: {SIDEBAR_TEXT};
    border-radius: 7px; padding: 6px 10px; text-align: left; }}
QPushButton#themeToggle:hover {{ background: {SIDEBAR_HOVER}; color: #ffffff; border-color: {SIDEBAR_HOVER}; }}

#topbar {{ background: {SURFACE}; border-bottom: 1px solid {BORDER}; }}
#topTitle {{ font-size: 11pt; font-weight: 600; }}
#crumb {{ color: {MUTED}; font-size: 8.5pt; font-weight: 600; }}

QFrame#card {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}
QFrame#card:hover[clickable="true"] {{ border-color: {ACCENT}; }}
QFrame#soft {{ border-radius: 8px; }}
QFrame#divider {{ background: {LINE}; max-height: 1px; min-height: 1px; border: none; }}
QLabel {{ background: transparent; }}
QLabel#h1 {{ font-size: 18pt; font-weight: 650; }}
QLabel#h2 {{ font-size: 12.5pt; font-weight: 600; }}
QLabel#h3 {{ font-size: 10.5pt; font-weight: 600; }}
QLabel#eyebrow {{ color: {MUTED}; font-size: 8pt; font-weight: 700; letter-spacing: 0.6px; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#small {{ color: {MUTED}; font-size: 8.8pt; }}
QLabel#big {{ font-size: 21pt; font-weight: 650; }}
QLabel#metric {{ font-size: 15pt; font-weight: 650; }}
QLabel#mono {{ font-family: '{FONT_MONO}', Consolas, 'DejaVu Sans Mono', monospace; }}

QPushButton {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 7px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {ACCENT}; color: {ACCENT}; }}
QPushButton:pressed {{ background: {ACCENT_SOFT}; }}
QPushButton:disabled {{ color: {DISABLED_TEXT}; background: {DISABLED_BG}; }}
QPushButton[kind="primary"] {{ background: {ACCENT}; color: {ON_ACCENT}; border: 1px solid {ACCENT}; font-weight: 600; }}
QPushButton[kind="primary"]:hover {{ background: {ACCENT_DARK}; color: {ON_ACCENT}; }}
QPushButton[kind="primary"]:disabled {{ background: {PRIMARY_DISABLED}; border-color: {PRIMARY_DISABLED}; color: {ON_ACCENT}; }}
QPushButton[kind="danger"] {{ background: {DANGER}; color: #ffffff; border: 1px solid {DANGER}; font-weight: 600; }}
QPushButton[kind="danger"]:hover {{ background: {DANGER}; color: #ffffff; border-color: {TEXT}; }}
QPushButton[kind="danger"]:disabled {{ background: {DISABLED_BG}; color: {DISABLED_TEXT}; border-color: {DISABLED_BG}; }}
QPushButton[kind="link"] {{ border: none; background: transparent; color: {ACCENT}; padding: 2px 4px; font-weight: 600; }}
QPushButton[kind="link"]:hover {{ text-decoration: underline; }}
QPushButton[kind="seg"] {{ border-radius: 0; padding: 5px 12px; margin: 0; }}
QPushButton[kind="seg"]:checked {{ background: {ACCENT_SOFT}; color: {ACCENT}; border-color: {ACCENT}; font-weight: 600; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 6px; padding: 4px; }}
QToolButton:hover {{ background: {NEUTRAL_SOFT}; border-color: {BORDER}; }}

QLineEdit, QComboBox, QPlainTextEdit, QTextEdit, QSpinBox, QDateEdit {{
    background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 7px; padding: 6px 8px;
    selection-background-color: {ACCENT}; selection-color: {ON_ACCENT}; }}
QLineEdit, QComboBox, QDateEdit {{ min-height: 22px; }}
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QTextEdit:focus, QDateEdit:focus {{ border-color: {ACCENT}; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; border: 1px solid {BORDER};
    selection-background-color: {ACCENT_SOFT}; selection-color: {TEXT}; outline: 0; }}
QCalendarWidget QWidget {{ background: {SURFACE}; alternate-background-color: {SURFACE_2}; }}

QTableWidget, QTreeWidget, QListWidget#plain {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 9px;
    gridline-color: transparent; alternate-background-color: {SURFACE_2}; outline: 0;
    selection-background-color: {ACCENT_SOFT}; selection-color: {TEXT}; }}
QTableWidget::item {{ padding: 4px 8px; border-bottom: 1px solid {LINE}; }}
QListWidget#plain::item {{ padding: 8px; border-bottom: 1px solid {LINE}; }}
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
QScrollBar::handle:vertical {{ background: {SCROLL}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {SCROLL_HOVER}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {SCROLL}; border-radius: 4px; min-width: 30px; }}

QCheckBox, QRadioButton {{ spacing: 8px; }}
QToolTip {{ background: {TOOLTIP_BG}; color: {TOOLTIP_TEXT}; border: none; padding: 6px 8px; border-radius: 4px; }}
QMenu {{ background: {SURFACE}; border: 1px solid {BORDER}; padding: 4px; border-radius: 8px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: {ACCENT_SOFT}; color: {TEXT}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 4px 6px; }}
QGraphicsView {{ background: {SURFACE}; border: 1px solid {BORDER}; border-radius: 10px; }}
"""


def apply(app, mode: str | None = None) -> None:
    from PySide6.QtGui import QColor, QFont, QPalette

    if mode is not None:
        set_mode(mode)
    app.setStyle("Fusion")  # base neutra igual en Windows y Linux
    app.setFont(QFont(FONT, 10))
    pal = QPalette()
    for role, color in [(QPalette.Window, BG), (QPalette.Base, SURFACE), (QPalette.AlternateBase, SURFACE_2),
                        (QPalette.Text, TEXT), (QPalette.WindowText, TEXT), (QPalette.Button, SURFACE),
                        (QPalette.ButtonText, TEXT), (QPalette.Highlight, ACCENT),
                        (QPalette.HighlightedText, ON_ACCENT), (QPalette.ToolTipBase, TOOLTIP_BG),
                        (QPalette.ToolTipText, TOOLTIP_TEXT), (QPalette.PlaceholderText, FAINT)]:
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    app.setStyleSheet(qss())


# compatibilidad con código antiguo que leía theme.QSS
def __getattr__(name):
    if name == "QSS":
        return qss()
    raise AttributeError(name)
