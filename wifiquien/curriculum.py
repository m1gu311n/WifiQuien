"""Ruta de aprendizaje de WifiQuién, organizada **por temas** (no por ciclos SMR/ASIR).

Agrupa el material que ya existe (fichas de `study`, bancos de preguntas y la práctica de laboratorio) en una serie
de temas con progreso. Cuando se completan todos los temas y la práctica de laboratorio, el usuario puede descargar un
certificado de WifiQuién de conocimientos en redes y su mantenimiento.

El progreso se guarda en los ajustes (`Store`), no lleva datos personales salvo el nombre que el usuario escriba al
pedir el certificado, y ese nombre solo se usa para generar el PDF/HTML en su equipo.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from wifiquien import study
from wifiquien.learn import LearnContext

# Umbral para dar un tema por superado (aciertos sobre el total del test del tema).
PASS_RATIO = 0.8
TOPIC_QUIZ_COUNT = 6


@dataclass
class Topic:
    id: str
    icon: str
    name: str
    summary: str
    lessons: list[str]              # títulos exactos de las fichas que forman el tema
    modules: list[str]              # módulos que alimentan el test del tema
    needs_lab: bool = False         # si pide además la práctica de laboratorio


TOPICS: list[Topic] = [
    Topic("fundamentos", "🌐", "Fundamentos de redes",
          "Qué es una red, cómo viaja la información y qué aparatos la forman.",
          ["Qué es una red: tipos y topologías",
           "Medios de transmisión: cobre, fibra y radio",
           "Dispositivos de red",
           "Modelos OSI y TCP/IP: encapsulación"],
          ["RL", "PAR"]),
    Topic("cableado", "🔌", "Cableado y conexión",
          "Cable de red, normas de conexión y cómo dejar lista la red de un equipo.",
          ["Cable de red: normas T568A y T568B",
           "Cableado estructurado",
           "Configurar la red en Windows y Linux"],
          ["RL"]),
    Topic("ip", "🔢", "Direccionamiento IP y subredes",
          "De binario a IPv6: direcciones, máscaras, subredes, VLSM y NAT.",
          ["Binario, decimal y hexadecimal",
           "Direcciones IPv4: clases, privadas y máscara",
           "Subnetting con tu propia red",
           "VLSM y sumarización de rutas",
           "IPv6 para administradores",
           "NAT, PAT y proxy"],
          ["RL", "PAR", "SRI"]),
    Topic("conmutacion", "🔀", "Conmutación y enrutamiento",
          "Switches, VLAN, árbol de expansión, rutas y la capa de transporte.",
          ["Ethernet y switching",
           "VLAN, enlaces troncales y enrutamiento entre VLAN",
           "STP: evitar bucles en la red",
           "Enrutamiento: tabla de rutas y protocolos",
           "TCP y UDP: la capa de transporte"],
          ["PAR"]),
    Topic("servicios", "🧩", "Servicios de red",
          "DHCP, DNS, web, correo, compartición y acceso remoto, de casa al servidor.",
          ["Servicios de red y puertos",
           "DHCP en el router de casa u oficina",
           "DNS para el día a día",
           "Compartir carpetas e impresoras",
           "Servidor web y FTP básicos",
           "Acceso remoto",
           "Configurar el correo en un cliente",
           "DHCP a fondo: DORA, reservas y relay",
           "DNS a fondo: zonas y registros",
           "Servicios web: HTTP, HTTPS y servidores",
           "Correo electrónico: SMTP, IMAP, POP3",
           "Acceso remoto y transferencia de ficheros"],
          ["SR", "SRI"]),
    Topic("wifi", "📶", "Redes wifi",
          "Bandas, canales, seguridad y cómo montar y afinar una red inalámbrica.",
          ["Montar una red wifi",
           "Wifi profesional: estándares y seguridad"],
          ["RL", "PAR"]),
    Topic("seguridad", "🛡", "Seguridad y mantenimiento",
          "Proteger la red, hacer copias, monitorizar y diagnosticar averías.",
          ["Conceptos de seguridad informática",
           "Contraseñas y autenticación",
           "Malware, phishing e ingeniería social",
           "Copias de seguridad",
           "Cortafuegos personal y actualizaciones",
           "Seguridad física: SAI, discos y acceso",
           "Legislación: datos personales y delitos informáticos",
           "Cortafuegos: filtrado con estado",
           "VPN: túneles cifrados",
           "Alta disponibilidad y redundancia",
           "Monitorización: SNMP, syslog y alertas",
           "Ataques de red de capa 2 y cómo se paran",
           "Auditoría, bastionado y legalidad",
           "Diagnosticar fallos de red paso a paso"],
          ["SI", "SAD"], needs_lab=True),
]

TOPIC_BY_ID = {tp.id: tp for tp in TOPICS}


def lessons(topic: Topic, ctx: LearnContext | None = None):
    """Las fichas (objetos Card) de un tema, en el orden en que se listan."""
    ctx = ctx or LearnContext()
    by_title = {c.title: c for c in study.cards(ctx)}
    return [by_title[title] for title in topic.lessons if title in by_title]


def topic_quiz(topic: Topic, count: int = TOPIC_QUIZ_COUNT, seed: int | None = None):
    """Preguntas de test para un tema, tomadas de los módulos que lo alimentan."""
    import random

    pool = []
    seen = set()
    for m in topic.modules:
        for q in study.quiz(module=m, count=10_000, seed=seed):
            if q.text not in seen:
                seen.add(q.text)
                pool.append(q)
    rng = random.Random(seed)
    rng.shuffle(pool)
    return pool[:count]


def passed(correct: int, total: int) -> bool:
    return total > 0 and correct / total >= PASS_RATIO


# ------------------------------------------------------------------------------- progreso (en los ajustes)
_KEY_TOPICS = "learn_topics_done"
_KEY_LAB = "learn_lab_done"
_KEY_NAME = "learn_cert_name"


@dataclass
class Progress:
    done: set[str] = field(default_factory=set)
    lab_done: bool = False

    @property
    def topics_total(self) -> int:
        return len(TOPICS)

    @property
    def topics_done(self) -> int:
        return sum(1 for tp in TOPICS if tp.id in self.done)

    def is_done(self, topic: Topic) -> bool:
        return topic.id in self.done

    @property
    def percent(self) -> int:
        # Cada tema vale lo mismo; la práctica de laboratorio cuenta como un paso más.
        steps = self.topics_total + 1
        got = self.topics_done + (1 if self.lab_done else 0)
        return round(got * 100 / steps)

    @property
    def complete(self) -> bool:
        return self.topics_done == self.topics_total and self.lab_done


def load_progress(store) -> Progress:
    try:
        done = set(json.loads(store.get_setting(_KEY_TOPICS, "[]") or "[]"))
    except (ValueError, TypeError):
        done = set()
    done = {d for d in done if d in TOPIC_BY_ID}
    lab = (store.get_setting(_KEY_LAB, "0") or "0") == "1"
    return Progress(done=done, lab_done=lab)


def mark_topic_done(store, topic_id: str) -> None:
    if topic_id not in TOPIC_BY_ID:
        return
    p = load_progress(store)
    p.done.add(topic_id)
    store.set_setting(_KEY_TOPICS, json.dumps(sorted(p.done)))


def mark_lab_done(store) -> None:
    store.set_setting(_KEY_LAB, "1")


def reset_progress(store) -> None:
    store.set_setting(_KEY_TOPICS, "[]")
    store.set_setting(_KEY_LAB, "0")


def saved_name(store) -> str:
    return store.get_setting(_KEY_NAME, "") or ""


def save_name(store, name: str) -> None:
    store.set_setting(_KEY_NAME, " ".join((name or "").split())[:80])
