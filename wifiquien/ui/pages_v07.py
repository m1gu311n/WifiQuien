"""Páginas de la 0.7.0: Optimizador del wifi y mapa de cobertura, y Asistente con IA (opcional).

Optimizador y cobertura usan solo medidas reales de este equipo (lo que ve su tarjeta wifi y el ping al
router). El asistente no envía nada sin que veas el texto exacto y pulses «Enviar».
"""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import TYPE_CHECKING

from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLineEdit, QMessageBox, QPlainTextEdit, QTextBrowser

from wifiquien import APP_NAME, assistant, diagnostics, performance, secret, wifi_optimizer as WO, wifi_quality
from wifiquien.i18n import t
from wifiquien.ui.common import Card, Notice, Page, button, colored_item, label, run_in_thread
from wifiquien.ui.pages_net import _table
from wifiquien.ui.pages_pro import _float, _net, _stretch

if TYPE_CHECKING:
    from wifiquien.ui.window import MainWindow


def own_bssids(status) -> set[str]:
    """Tus propios puntos de acceso: el BSSID al que estás conectado y los vecinos con el mismo nombre de red."""
    if status is None:
        return set()
    own = {status.bssid.lower()} if status.bssid else set()
    for n in status.neighbors:
        if status.ssid and n.ssid == status.ssid and n.bssid:
            own.add(n.bssid.lower())
    return own


# =========================================================================== optimizador y cobertura
class WifiOptimizerPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Optimizador y cobertura", "Qué canal está más libre, si un cambio ha mejorado algo y "
                         "cómo llega el wifi a cada habitación. WifiQuién no cambia el router: te dice qué hacer.")
        self.main = main
        self.header.add_action(button(t("Leer el wifi ahora"), None, self.read_wifi))
        self.status_note = Notice(t("Sin lectura del wifi todavía."), "info")
        self.lay.addWidget(self.status_note)

        c = Card(t("Canal recomendado"), t("Ocupación estimada con las redes vecinas que ve este equipo (las que "
                                           "se oyen fuerte cuentan más; en 2,4 GHz también los canales solapados)."))
        self.dfs = QCheckBox(t("Incluir canales DFS de 5 GHz (pueden tardar en arrancar o cambiar solos)"))
        self.dfs.toggled.connect(lambda _v: self.refresh())
        c.add(self.dfs)
        self.rec = _table(["Banda", "Canal actual", "Más libre", "Ocupación (actual → mejor)", "Qué hacer"])
        _stretch(self.rec)
        self.rec.setMinimumHeight(110)
        c.add(self.rec)
        self.lay.addWidget(c)

        c = Card(t("Antes y después"), t("Guarda una medición «antes», cambia el canal o la ubicación del router y "
                                         "mide «después». Se comparan medidas reales de este equipo."))
        row = QHBoxLayout()
        row.addWidget(button(t("Guardar «antes»"), "primary", self.save_before))
        row.addWidget(button(t("Medir «después» y comparar"), None, self.compare_now))
        row.addStretch()
        c.add(row)
        self.before_lbl = label("", wrap=True)
        c.add(self.before_lbl)
        self.cmp = _table(["Qué", "Resultado"])
        _stretch(self.cmp)
        self.cmp.setMinimumHeight(170)
        c.add(self.cmp)
        self.lay.addWidget(c)

        c = Card(t("Mapa de cobertura por habitaciones"), t("Ve con el portátil a cada sitio, escribe su nombre y "
                                                            "pulsa «Medir aquí». Se guardan señal, velocidad de "
                                                            "enlace y latencia al router en ese sitio."))
        row = QHBoxLayout()
        self.place = QLineEdit()
        self.place.setPlaceholderText(t("Sitio (por ejemplo «Salón»)"))
        self.place.setMaxLength(40)
        row.addWidget(self.place, 1)
        row.addWidget(button(t("Medir aquí"), "primary", self.measure_here))
        row.addWidget(button(t("Borrar mediciones"), "danger", self.clear_survey))
        c.add(row)
        self.cov = _table(["Sitio", "Señal media", "Latencia al router", "Medidas", "Cobertura"])
        _stretch(self.cov)
        self.cov.setMinimumHeight(200)
        c.add(self.cov)
        self.cov_advice = label("", wrap=True)
        c.add(self.cov_advice)
        self.lay.addWidget(c)
        self.lay.addStretch()
        self._pending_place = ""

    # ------------------------------------------------------------------ datos
    def _key(self, what: str) -> str | None:
        net = _net(self.main)
        return f"{what}:{net}" if net else None

    def survey(self) -> WO.Survey:
        k = self._key("wifi_survey")
        return WO.Survey.from_json(self.main.store.get_setting(k, "[]") if k else "[]")

    def _router_ms(self):
        c = self.main.conn_state
        return c.router_ms if c is not None else None

    def read_wifi(self, after=None) -> None:
        def done(st):
            self.main.on_wifi_status(st)
            self.refresh()
            if after:
                after()

        run_in_thread(self, wifi_quality.status, on_done=done,
                      on_fail=lambda m: self._note(f"{t('No se pudo leer el wifi')}: {m}"))

    def _note(self, text: str) -> None:
        from html import escape

        self.status_note.text.setText(escape(text))

    def _connected(self) -> bool:
        st = self.main.wifi_status
        if st is None or not st.connected:
            QMessageBox.information(self, APP_NAME, t("Este equipo no está conectado por wifi (o aún no se ha "
                                                      "leído). Pulsa «Leer el wifi ahora»."))
            return False
        return True

    def save_before(self) -> None:
        def go():
            if not self._connected():
                return
            st = self.main.wifi_status
            snap = WO.snapshot(st, self._router_ms(), own_bssids(st))
            self.main.store.set_setting(self._key("wifi_before"), json.dumps(asdict(snap)))
            self.refresh()
        if self._key("wifi_before"):
            self.read_wifi(go)

    def compare_now(self) -> None:
        raw = self.main.store.get_setting(self._key("wifi_before"), "") if self._key("wifi_before") else ""
        if not raw:
            QMessageBox.information(self, APP_NAME, t("Primero guarda una medición «antes»."))
            return

        def go():
            if not self._connected():
                return
            before = WO.Snapshot(**json.loads(raw))
            st = self.main.wifi_status
            after = WO.snapshot(st, self._router_ms(), own_bssids(st))
            rows = WO.compare(before, after)
            self.cmp.setRowCount(len(rows))
            for r, (k, v) in enumerate(rows):
                lvl = "ok" if "(mejor)" in v else ("riesgo" if "(peor)" in v else None)
                self.cmp.setItem(r, 0, colored_item(t(k)))
                self.cmp.setItem(r, 1, colored_item(v.replace("(mejor)", t("(mejor)")).replace(
                    "(peor)", t("(peor)")).replace("(igual)", t("(igual)")), lvl))
        self.read_wifi(go)

    def measure_here(self) -> None:
        place = self.place.text().strip()
        if not place:
            QMessageBox.information(self, APP_NAME, t("Escribe el nombre del sitio (por ejemplo «Salón»)."))
            return
        if not self._key("wifi_survey"):
            return

        def go():
            if not self._connected():
                return
            sv = self.survey()
            sv.add(place, self.main.wifi_status, self._router_ms())
            self.main.store.set_setting(self._key("wifi_survey"), sv.to_json())
            self.refresh()
        self.read_wifi(go)

    def clear_survey(self) -> None:
        k = self._key("wifi_survey")
        if k and QMessageBox.question(self, APP_NAME, t("¿Borrar todas las mediciones de cobertura de esta red?")) \
                == QMessageBox.Yes:
            self.main.store.set_setting(k, "[]")
            self.refresh()

    # ------------------------------------------------------------------ pintar
    def refresh(self) -> None:
        st = self.main.wifi_status
        if st is None or not st.connected:
            self._note(t("Este equipo no está conectado por wifi o aún no se ha leído. Pulsa «Leer el wifi ahora»."))
            self.rec.setRowCount(0)
        else:
            self._note(f"{t('Conectado en')} {st.band or '?'}, {t('canal')} {st.channel or '?'}, "
                                      f"{t('señal')} {st.signal if st.signal is not None else '?'} %. "
                                      f"{t('Redes vecinas visibles')}: {len(st.neighbors)}.")
            recs = WO.recommend(st, own_bssids(st), self.dfs.isChecked())
            self.rec.setRowCount(len(recs))
            for r, x in enumerate(recs):
                vals = [x.band, str(x.current) if x.current else "—", str(x.best),
                        f"{x.current_load if x.current_load is not None else '—'} → {x.best_load}", t(x.reason)]
                for col, v in enumerate(vals):
                    self.rec.setItem(r, col, colored_item(v, ("ojo" if x.worth_it else None) if col == 4 else None))
        raw = self.main.store.get_setting(self._key("wifi_before"), "") if self._key("wifi_before") else ""
        if raw:
            b = WO.Snapshot(**json.loads(raw))
            self.before_lbl.setText(f"{t('«Antes» guardado')}: {b.at.replace('T', ' ')} · {t('canal')} {b.channel} · "
                                    f"{t('señal')} {b.signal} % · {t('router')} "
                                    f"{'—' if b.router_ms is None else f'{b.router_ms:.0f} ms'}")
        else:
            self.before_lbl.setText(t("Aún no hay medición «antes»."))
        rows = self.survey().by_place()
        self.cov.setRowCount(len(rows))
        names = {"ok": "Buena", "ojo": "Justa", "riesgo": "Débil", "info": "Sin dato"}
        for r, (place, sig, lat, n) in enumerate(rows):
            lvl = WO.coverage_level(sig)
            for col, v in enumerate([place, "—" if sig is None else f"{sig} %", "—" if lat is None else f"{lat} ms",
                                     str(n), t(names[lvl])]):
                self.cov.setItem(r, col, colored_item(v, lvl if col == 4 else None))
        self.cov_advice.setText("\n".join(t(x) for x in WO.coverage_advice(rows)) or
                                t("Aún no hay mediciones. Ve a una habitación y pulsa «Medir aquí»."))


# =========================================================================== asistente con IA
class AssistantPage(Page):
    def __init__(self, main: "MainWindow"):
        super().__init__("Asistente IA", "Opcional. Te explica el diagnóstico de tu red en lenguaje sencillo usando "
                         "la API de Claude con tu propia clave. Desactivado por defecto.")
        self.main = main
        ok, why = assistant.available()
        self.lay.addWidget(Notice(t("Nada sale de este equipo hasta que veas el texto exacto que se enviaría y "
                                    "pulses «Enviar». Ese texto es anónimo: sin MACs, IPs, nombre de la red ni "
                                    "nombres de aparatos o personas. Se envía a Anthropic (api.anthropic.com)."),
                                  "info", "🔒"))
        if not ok:
            self.lay.addWidget(Notice(t(why), "ojo", "⚠️"))
        c = Card(t("Activación y clave"))
        self.enabled = QCheckBox(t("Activar el asistente (acepto que, cuando pulse «Enviar», el resumen anónimo "
                                   "se mande a Anthropic)"))
        self.enabled.setChecked(main.store.get_setting("assistant_enabled", "0") == "1")
        self.enabled.toggled.connect(self.toggle)
        c.add(self.enabled)
        row = QHBoxLayout()
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText(t("(sin cambios)") if main.store.get_setting("assistant_key") else
                                    t("Clave de la API de Anthropic"))
        row.addWidget(self.key, 1)
        row.addWidget(button(t("Guardar clave"), None, self.save_key))
        row.addWidget(button(t("Borrar clave"), "danger", self.forget_key))
        c.add(row)
        c.add(label(t("La clave se guarda cifrada con DPAPI: solo tu usuario de Windows puede leerla. Crea una en "
                      "console.anthropic.com (el uso de la API se factura en tu cuenta de Anthropic)."), wrap=True))
        self.lay.addWidget(c)
        c = Card(t("1. Revisa lo que se enviaría"))
        c.add(button(t("Preparar resumen anónimo"), "primary", self.prepare))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setMinimumHeight(200)
        c.add(self.preview)
        self.lay.addWidget(c)
        c = Card(t("2. Envía y lee la explicación"))
        self.send_btn = button(t("Enviar este texto"), "primary", self.send)
        self.send_btn.setEnabled(False)
        c.add(self.send_btn)
        self.answer = QTextBrowser()
        self.answer.setMinimumHeight(240)
        c.add(self.answer)
        c.add(label(t("Es una explicación generada por IA a partir de tus medidas, no una medida nueva. Puede "
                      "equivocarse: compárala con los datos de la app."), wrap=True))
        self.lay.addWidget(c)
        self.lay.addStretch()
        self._summary = ""
        self._available = ok

    def toggle(self, on: bool) -> None:
        self.main.store.set_setting("assistant_enabled", "1" if on else "0")
        self._update_send()

    def save_key(self) -> None:
        k = self.key.text().strip()
        if not k:
            return
        try:
            self.main.store.set_setting("assistant_key", secret.protect(k))
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"{t('No se pudo guardar la clave')}: {exc}")
            return
        self.key.clear()
        self.key.setPlaceholderText(t("(sin cambios)"))
        QMessageBox.information(self, APP_NAME, t("Clave guardada cifrada."))

    def forget_key(self) -> None:
        self.main.store.set_setting("assistant_key", "")
        self.key.setPlaceholderText(t("Clave de la API de Anthropic"))

    def _api_key(self) -> str:
        tok = self.main.store.get_setting("assistant_key", "")
        if not tok:
            return ""
        try:
            return secret.unprotect(tok)
        except OSError:
            return ""

    def secrets(self) -> list[str]:
        """Textos que nunca deben salir: nombre de la red, nombres de aparatos y de personas."""
        out = []
        w = self.main.wifi_status
        if w is not None:
            out += [w.ssid or ""] + [n.ssid for n in w.neighbors if n.ssid]
        for d in getattr(self.main, "devices", []) or []:
            out += [getattr(d, "alias", "") or "", getattr(d, "hostname", "") or "", getattr(d, "owner", "") or ""]
        return [s for s in out if s]

    def prepare(self) -> None:
        m = self.main
        net = _net(m)
        perf = performance.analyze(m.store.latency(net, 24)) if net else None
        contracted = _float(m.store.get_setting("contracted_down", ""))
        online = sum(1 for x in (m.devices or []) if getattr(x, "online", False))
        diag = diagnostics.diagnose(perf, m.wifi_status, m.last_speed, contracted, online)
        self._summary = assistant.build_summary(diag, perf, m.wifi_status, m.last_speed, online, contracted,
                                                self.secrets())
        self.preview.setPlainText(self._summary)
        self._update_send()

    def _update_send(self) -> None:
        self.send_btn.setEnabled(bool(self._summary) and self.enabled.isChecked() and self._available)

    def send(self) -> None:
        key = self._api_key()
        if not key:
            QMessageBox.information(self, APP_NAME, t("Guarda primero tu clave de la API."))
            return
        if QMessageBox.question(self, APP_NAME, t("Se enviará a Anthropic exactamente el texto del recuadro 1. "
                                                  "¿Enviar?")) != QMessageBox.Yes:
            return
        self.send_btn.setEnabled(False)
        self.answer.setPlainText(t("Enviando…"))
        text = self._summary
        run_in_thread(self, assistant.explain, text, key, on_done=self._done,
                      on_fail=lambda msg: (self.answer.setPlainText(f"{t('Error')}: {msg}"), self._update_send()))

    def _done(self, r: assistant.Reply) -> None:
        self._update_send()
        if r.ok:
            self.answer.setMarkdown(r.text + (f"\n\n*{t(r.note)}*" if r.note else "") +
                                    f"\n\n*{t('Modelo')}: {r.model}*")
        else:
            self.answer.setPlainText(t(r.note) or t("Sin respuesta."))

    def refresh(self) -> None:
        self._update_send()
