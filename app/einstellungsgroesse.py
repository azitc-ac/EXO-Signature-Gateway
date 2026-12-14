"""Größe der Einstellungsdatei (settings.json) — EINE Quelle für die Kachel der Übersicht und die Protokollwarnung.

Jede Speicherung schreibt die GANZE Datei (dazu eine Sicherungskopie). Was mit der Postfachzahl oder der Zeit wächst,
macht deshalb jede Speicherung langsamer, ohne dass es einer bemerkt. Darum ist die Größe dauerhaft sichtbar: ab
HINWEIS_BYTES orange, ab WARNUNG_BYTES rot mit den drei größten Schlüsseln. Feste Konstanten, keine Einstellung."""
from __future__ import annotations

import json
import logging
import time

import settings_store

log = logging.getLogger(__name__)

HINWEIS_BYTES = 5 * 1024 * 1024
WARNUNG_BYTES = 10 * 1024 * 1024
_cache: dict = {}
_gewarnt: dict = {"tag": ""}


def _kb(n: float) -> str:
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{n / 1024:.0f} KB"


def groesste_schluessel(n: int = 3) -> list[tuple[str, int]]:
    """Die n größten Schlüssel der obersten Ebene (Name, Bytes). Nur neu gelesen, wenn sich die Datei geändert hat."""
    pfad = settings_store.SETTINGS_FILE
    try:
        st = pfad.stat()
    except OSError:
        return []
    marke = (st.st_mtime_ns, st.st_size)
    if _cache.get("marke") != marke:
        try:
            daten = json.loads(pfad.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        _cache["marke"] = marke
        _cache["liste"] = sorted(((k, len(json.dumps(v, ensure_ascii=False).encode("utf-8")))
                                  for k, v in daten.items()), key=lambda t: -t[1])
    return list(_cache["liste"][:n])


def stufe(groesse: int) -> str:
    return "warnung" if groesse >= WARNUNG_BYTES else "hinweis" if groesse >= HINWEIS_BYTES else "ok"


def messen() -> dict | None:
    """{bytes, stufe, dauer_s, top: [[Name, Bytes]], text} oder None, wenn die Datei fehlt."""
    try:
        groesse = settings_store.SETTINGS_FILE.stat().st_size
    except OSError:
        return None
    top = groesste_schluessel()
    dauer = settings_store.letzter_schreibvorgang.get("dauer_s")
    st = stufe(groesse)
    teile = []
    if dauer is not None:
        teile.append(f"Schreiben {round(dauer * 1000)} ms")
    if top:
        teile.append("größter Schlüssel: " + (", ".join(f"{k} ({_kb(b)})" for k, b in top) if st != "ok"
                                              else f"{top[0][0]} ({_kb(top[0][1])})"))
    if st != "ok":
        teile.append("jede Speicherung schreibt die ganze Datei")
    return {"bytes": groesse, "stufe": st, "dauer_s": dauer, "top": [list(t) for t in top], "text": " · ".join(teile)}


def pruefen() -> None:
    """Ab WARNUNG_BYTES höchstens einmal am Tag eine Zeile im Protokoll (Namen der drei größten Schlüssel)."""
    m = messen()
    if not m or m["stufe"] != "warnung":
        return
    heute = time.strftime("%Y-%m-%d")
    if _gewarnt["tag"] == heute:
        return
    _gewarnt["tag"] = heute
    log.warning("Einstellungsdatei %s groß (Grenze %s); größte Schlüssel: %s", _kb(m["bytes"]), _kb(WARNUNG_BYTES),
                ", ".join(f"{k} ({_kb(b)})" for k, b in m["top"]))
