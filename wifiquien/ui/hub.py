"""Centro de pestañas: agrupa varias páginas relacionadas bajo una sola entrada del menú lateral.

Así el menú queda corto y ordenado por propósito sin quitar ninguna página: cada página sigue existiendo (y sigue en
`MainWindow.pages` con su clave de siempre), solo que vive como pestaña dentro de su centro. En cada pestaña se oculta
el título grande de la página (ya lo dice la pestaña) y se conserva su frase explicativa, para que se entienda para
qué sirve sin repetir cabeceras.
"""

from __future__ import annotations

from PySide6.QtWidgets import QTabWidget, QVBoxLayout, QWidget

from wifiquien.i18n import t

# Páginas que se pintan al abrirlas (no en cada refresco general).
_LAZY = ("map", "traffic")


class HubPage(QWidget):
    def __init__(self, main, key: str, items: list[tuple[str, str]]):
        super().__init__()
        self.setObjectName("page")
        self.main = main
        self.key = key
        self.keys: list[str] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 12, 20, 0)
        lay.setSpacing(0)
        self.tabs = QTabWidget()
        self.tabs.setObjectName("hubTabs")
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setDrawBase(False)           # sin la línea clara del modo documento
        for page_key, text in items:
            page = main.pages[page_key]
            header = getattr(page, "header", None)
            if header is not None:
                header.title.setVisible(False)          # el nombre ya está en la pestaña
            idx = self.tabs.addTab(page, t(text))
            desc = header.description.text() if header is not None else ""
            if desc:
                self.tabs.setTabToolTip(idx, desc)
            self.keys.append(page_key)
        self.tabs.currentChanged.connect(self._on_tab)
        lay.addWidget(self.tabs, 1)

    def current_key(self) -> str:
        i = self.tabs.currentIndex()
        return self.keys[i] if 0 <= i < len(self.keys) else self.keys[0]

    def show_key(self, page_key: str) -> None:
        if page_key in self.keys:
            self.tabs.setCurrentIndex(self.keys.index(page_key))

    def _on_tab(self, _i: int) -> None:
        key = self.current_key()
        if key in _LAZY:
            self.main.pages[key].refresh()

    def refresh_visible(self) -> None:
        key = self.current_key()
        if key in _LAZY:
            self.main.pages[key].refresh()
