"""Modo profesor: recoger y corregir las prácticas guiadas de varios alumnos.

El alumno exporta su práctica a un archivo .json (Aprender → Práctica → «Exportar para el profesor»).
El profesor importa todos los archivos y ve una tabla con las notas, qué preguntas fallan más y puede
exportarlo todo a CSV para su hoja de calificaciones.

La huella (SHA-256) solo sirve para detectar archivos dañados o editados a mano por error: no es una
firma y no impide que alguien modifique el archivo a propósito.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

FORMAT = "wifiquien-practica"
VERSION = 1


def _fingerprint(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def export_results(results, student: str, group: str = "", network: str = "") -> dict:
    """results: lista de practice.Result."""
    items = []
    for r in results:
        items.append({"id": r.step.id, "question": r.step.question, "answer": r.answer,
                      "expected": r.expected, "ok": r.ok})
    payload = {
        "format": FORMAT, "version": VERSION, "student": student.strip()[:80], "group": group.strip()[:40],
        "date": datetime.now().isoformat(timespec="seconds"), "network": network, "results": items,
        "score": [sum(1 for i in items if i["ok"]), sum(1 for i in items if i["ok"] is not None)],
    }
    payload["fingerprint"] = _fingerprint(payload)
    return payload


def save(payload: dict, path: str | Path) -> None:
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


@dataclass
class Submission:
    file: str
    student: str
    group: str
    date: str
    ok: int
    total: int
    answers: dict           # id -> (respuesta, correcta?)
    intact: bool

    @property
    def grade10(self) -> float | None:
        return round(10 * self.ok / self.total, 1) if self.total else None


def load(path: str | Path) -> Submission:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("format") != FORMAT:
        raise ValueError(f"{Path(path).name}: no es una práctica de WifiQuién")
    fp = data.pop("fingerprint", None)
    intact = fp == _fingerprint(data)
    results = data.get("results") or []
    answers = {r.get("id"): (r.get("answer", ""), r.get("ok")) for r in results}
    ok = sum(1 for r in results if r.get("ok") is True)
    total = sum(1 for r in results if r.get("ok") is not None)
    return Submission(Path(path).name, str(data.get("student") or "(sin nombre)"), str(data.get("group") or ""),
                      str(data.get("date") or ""), ok, total, answers, intact)


def load_many(paths) -> tuple[list[Submission], list[str]]:
    subs, errors = [], []
    for p in paths:
        try:
            subs.append(load(p))
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            errors.append(str(exc))
    subs.sort(key=lambda s: (s.group.lower(), s.student.lower()))
    return subs, errors


def question_stats(subs: list[Submission]) -> list[tuple[str, int, int]]:
    """Por pregunta: (id, aciertos, respondidas). Ordenado de más fallada a menos."""
    stats: dict[str, list[int]] = {}
    for s in subs:
        for qid, (_ans, ok) in s.answers.items():
            if ok is None:
                continue
            st = stats.setdefault(qid, [0, 0])
            st[1] += 1
            if ok:
                st[0] += 1
    return sorted(((q, a, n) for q, (a, n) in stats.items()), key=lambda x: (x[1] / x[2] if x[2] else 1, x[0]))


def export_csv(subs: list[Submission], path: str | Path, question_ids: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Alumno/a", "Grupo", "Fecha", "Aciertos", "Preguntas", "Nota (0-10)", "Archivo íntegro"]
                   + question_ids)
        for s in subs:
            marks = []
            for q in question_ids:
                ok = s.answers.get(q, ("", None))[1]
                marks.append("Bien" if ok else ("Mal" if ok is False else ""))
            w.writerow([s.student, s.group, s.date, s.ok, s.total,
                        "" if s.grade10 is None else str(s.grade10).replace(".", ","), "Sí" if s.intact else "No"]
                       + marks)
