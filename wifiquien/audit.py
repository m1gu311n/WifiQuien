"""Auditoría de seguridad: junta todas las comprobaciones en una nota y una lista de riesgos.

Fuentes (todas de solo lectura, ya existentes en WifiQuién):
- revisión del router (`router_check`): cifrado, nombre de fábrica, Telnet, FTP, panel, UPnP, TR-069;
- puertos abiertos hacia Internet por UPnP;
- DHCP falso y DNS secuestrado;
- alertas de suplantación del router;
- aparatos sin identificar conectados.

Reglas:
- Solo se marca un riesgo cuando se ha comprobado. Lo que no se puede ver desde fuera (WPS,
  contraseña del panel, firmware) aparece como «no verificable» y no resta puntos hasta que
  el usuario lo revise; nunca se presenta como vulnerabilidad confirmada.
- No se explota nada ni se hacen pruebas destructivas.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from wifiquien import alerts as A

WEIGHT = {A.CRITICAL: 40, A.HIGH: 20, A.MEDIUM: 10, A.LOW: 4, A.INFO: 0}
PENDING, RESOLVED, ACCEPTED = "pendiente", "resuelto", "aceptado"


@dataclass
class Finding:
    id: str
    area: str            # Wifi, Router, Internet, Red local
    title: str
    severity: str        # alerts.INFO..CRITICAL
    verified: bool       # True: comprobado por WifiQuién; False: hay que mirarlo a mano
    detail: str          # qué pasa (explicación técnica en claro)
    advice: str          # cómo arreglarlo
    status: str = PENDING
    passed: bool = False  # comprobado y correcto

    @property
    def severity_label(self) -> str:
        return A.SEVERITY_LABEL.get(self.severity, self.severity)


@dataclass
class AuditResult:
    score: int
    grade: str
    findings: list[Finding]

    @property
    def risks(self) -> list[Finding]:
        return [f for f in self.findings if not f.passed and f.verified]

    @property
    def unverified(self) -> list[Finding]:
        return [f for f in self.findings if not f.verified and not f.passed]

    @property
    def passed(self) -> list[Finding]:
        return [f for f in self.findings if f.passed]

    def counts(self) -> dict[str, int]:
        out = {s: 0 for s in A.SEVERITIES}
        for f in self.risks:
            if f.status == PENDING:
                out[f.severity] += 1
        return out

    def as_dicts(self) -> list[dict]:
        return [asdict(f) for f in self.findings]


def grade(score: int) -> str:
    if score >= 90:
        return "Excelente"
    if score >= 75:
        return "Buena"
    if score >= 50:
        return "Mejorable"
    return "Deficiente"


_ROUTER_SEVERITY = {
    # id de router_check -> gravedad cuando falla
    "cifrado": A.HIGH, "ssid": A.LOW, "telnet": A.HIGH, "ftp": A.MEDIUM, "panel": A.LOW,
    "upnp": A.LOW, "tr069": A.INFO,
}
_AREA = {"cifrado": "Wifi", "ssid": "Wifi", "telnet": "Router", "ftp": "Router", "panel": "Router",
         "upnp": "Router", "tr069": "Router", "password": "Router", "wps": "Wifi", "firmware": "Router",
         "invitados": "Red local"}


def run(*, router_checks=None, wifi_auth: str | None = None, router_model: str | None = None,
        upnp_risky=None, upnp_error: str | None = None, dhcp: tuple[str, str] | None = None,
        dns: list[tuple[str, str]] | None = None, security_alerts=None, unknown_devices=None,
        manual_done: set[str] | None = None, statuses: dict[str, str] | None = None,
        extra=None) -> AuditResult:
    """Calcula la auditoría a partir de los resultados que ya tiene la aplicación.

    Todo es opcional: lo que no se haya comprobado simplemente no aparece como riesgo.
    """
    manual_done = manual_done or set()
    statuses = statuses or {}
    out: list[Finding] = []

    for c in router_checks or []:
        area = _AREA.get(c.id, "Router")
        if c.status == "ok":
            out.append(Finding(c.id, area, c.title, A.INFO, True, c.detail, c.fix, passed=True))
        elif c.status == "manual":
            done = c.id in manual_done
            detail = c.detail
            if c.id == "firmware" and router_model:
                detail += f" Modelo detectado: {router_model}. WifiQuién no puede saber si hay versiones nuevas: " \
                          "no existe una fuente oficial que consultar automáticamente."
            out.append(Finding(c.id, area, c.title, A.INFO, False, detail, c.fix, passed=done,
                               status=RESOLVED if done else PENDING))
        else:
            sev = _ROUTER_SEVERITY.get(c.id, A.MEDIUM)
            if c.id == "cifrado":
                auth = (wifi_auth or "").lower()
                sev = A.CRITICAL if (not auth or "abierta" in auth or "open" in auth) else A.HIGH
            out.append(Finding(c.id, area, c.title, sev, True, c.detail, c.fix))

    for m in upnp_risky or []:
        out.append(Finding(
            f"upnp:{m.protocol}:{m.external_port}", "Internet",
            f"Puerto {m.external_port}/{m.protocol} abierto hacia Internet", A.MEDIUM, True,
            f"El aparato {m.internal_client} ha abierto el puerto {m.external_port} en el router por UPnP "
            f"(«{m.description or 'sin descripción'}»). Cualquiera en Internet puede intentar conectarse.",
            "Si no reconoces el programa, ciérralo en ese aparato o desactiva UPnP en el router."))

    if dhcp:
        level, text = dhcp
        if level in ("riesgo", "ojo"):
            out.append(Finding("dhcp", "Red local", "Servidor DHCP inesperado",
                               A.HIGH if level == "riesgo" else A.MEDIUM, True, text,
                               "Desactiva el DHCP del repetidor o segundo router. Si no tienes ninguno, "
                               "cambia la contraseña del wifi."))
        elif level == "ok":
            out.append(Finding("dhcp", "Red local", "DHCP", A.INFO, True, text, "", passed=True))

    if dns:
        bad = [(lv, tx) for lv, tx in dns if lv in ("riesgo", "ojo")]
        if bad:
            worst = A.HIGH if any(lv == "riesgo" for lv, _ in bad) else A.LOW
            out.append(Finding("dns", "Internet", "Respuestas de DNS alteradas", worst, True,
                               " ".join(tx for _, tx in bad),
                               "Pon en el router un DNS de confianza (el de tu operadora, 1.1.1.1 o 9.9.9.9) "
                               "y revisa que nadie haya cambiado su configuración."))
        elif any(lv == "ok" for lv, _ in dns):
            out.append(Finding("dns", "Internet", "DNS", A.INFO, True,
                               " ".join(tx for lv, tx in dns if lv == "ok"), "", passed=True))

    for i, a in enumerate(security_alerts or []):
        out.append(Finding(f"sec:{a.kind}:{i}", "Red local", "Posible suplantación del router",
                           A.HIGH, True, a.detail,
                           "Si has cambiado de router, confírmalo en Seguridad. Si no, desconecta el wifi y "
                           "revisa qué aparatos hay conectados."))

    unknown = list(unknown_devices or [])
    if unknown:
        names = ", ".join(f"{d.ip}" for d in unknown[:8])
        out.append(Finding("desconocidos", "Red local", f"{len(unknown)} aparato(s) sin identificar conectados",
                           A.LOW, True,
                           f"Conectados ahora y sin marcar como conocidos: {names}. No significa que sean "
                           "intrusos: suelen ser aparatos tuyos sin nombre.",
                           "Abre cada uno, ponle nombre y márcalo como de confianza si es tuyo."))

    out.extend(extra or [])     # p. ej. «Este equipo» (host_security.findings)

    # estado elegido por el usuario
    for f in out:
        st = statuses.get(f.id)
        if st == RESOLVED and f.verified and not f.passed:
            # comprobado de nuevo y sigue ahí: no se puede dar por resuelto
            f.detail += " (Lo marcaste como resuelto, pero la última comprobación lo sigue detectando.)"
        elif st and not f.passed:
            f.status = st
        elif f.passed and f.verified:
            f.status = RESOLVED

    penalty = sum(WEIGHT[f.severity] for f in out
                  if f.verified and not f.passed and f.status == PENDING)
    penalty += sum(WEIGHT[f.severity] // 2 for f in out
                   if f.verified and not f.passed and f.status == ACCEPTED)
    score = max(0, 100 - penalty)
    order = {s: i for i, s in enumerate(reversed(A.SEVERITIES))}
    out.sort(key=lambda f: (f.passed, not f.verified, order.get(f.severity, 9)))
    return AuditResult(score, grade(score), out)
