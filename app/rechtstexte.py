"""Geltende Fassung der Rechtstexte: vom Hub, ersatzweise der ausgelieferte Stand.

Maßgeblich ist der Hub. Ein angebundenes Gateway fragt im Takt, welche Fassungen gelten, holt geänderte Texte und merkt
sie sich. Damit erscheint eine neue Fassung ohne Update. Unter `legal/` liegt der Stand der Auslieferung als Rückfall:
für die Zustimmung VOR der Anbindung, für Gateways ohne Anbindung und solange der Hub nicht antwortet.

Übernommen wird ein Text nur, wenn er zu der Prüfsumme passt, die der Hub nennt. Ist der ausgelieferte Stand neuer als
der gemerkte, gilt der ausgelieferte. Ohne Anbindung fragt das Gateway nichts ab.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
from datetime import datetime, timezone
from pathlib import Path

import config

log = logging.getLogger(__name__)

_FASSUNG = re.compile(r"^\d{1,3}\.\d{1,3}$")
_GRENZE = 1_000_000                              # Zeichen je Text; die Texte haben unter 60.000
_lock = threading.Lock()
_gelesen: tuple[tuple, dict] | None = None       # (Dateistand, Inhalt)


def _pfad() -> Path:
    return Path(config.DATA_DIR) / "rechtstexte.json"


def _gemerkt() -> dict:
    """{doc_id: {version, sha256, text}}; bei jedem Seitenaufbau gebraucht, deshalb nur bei geänderter Datei gelesen."""
    global _gelesen
    p = _pfad()
    try:
        st = p.stat()
    except OSError:
        return {}
    marke = (str(p), st.st_mtime_ns, st.st_size)
    if _gelesen and _gelesen[0] == marke:
        return _gelesen[1]
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError) as exc:
        log.warning("Gemerkte Rechtstexte nicht lesbar, es gilt der ausgelieferte Stand: %s", exc)
        d = {}
    _gelesen = (marke, d)
    return d


def _zahl(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.split(".")) if _FASSUNG.match(version or "") else (0,)


def vom_hub(doc_id: str, ausgelieferte_fassung: str) -> tuple[str, bytes] | None:
    """(Fassung, Text) vom Hub, wenn sie gilt; None = der ausgelieferte Stand gilt."""
    d = _gemerkt().get(doc_id)
    if not isinstance(d, dict) or _zahl(str(d.get("version"))) < _zahl(ausgelieferte_fassung):
        return None
    text = str(d.get("text") or "").encode("utf-8")
    if not text or hashlib.sha256(text).hexdigest() != d.get("sha256"):
        return None                              # Datei beschädigt oder von Hand geändert
    return str(d["version"]), text


async def auffrischen() -> list[str]:
    """Beim Hub nachfragen und geänderte Texte holen. Rückgabe: Kennungen mit neuer Fassung. Ein Fehler lässt den Stand,
    wie er ist."""
    import httpx

    import hub_client
    import legal_consent
    if not hub_client.is_registered():
        return []
    basis, neu = hub_client._base(), {}
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(f"{basis}/api/legal")
        if r.status_code == 404:                 # älterer Hub ohne Abfrage
            return []
        r.raise_for_status()
        stand = r.json().get("documents") or {}
        for doc_id in legal_consent.CURRENT_DOCUMENTS:
            soll = stand.get(doc_id) or {}
            version, summe = str(soll.get("version") or ""), str(soll.get("sha256") or "")
            if not _FASSUNG.match(version) or not summe:
                continue
            if (version, summe) == (legal_consent.fassung(doc_id), legal_consent.compute_document_hash(doc_id)):
                continue
            t = await c.get(f"{basis}/api/legal/{doc_id}")
            t.raise_for_status()
            text = t.json().get("text")
            if not isinstance(text, str) or len(text) > _GRENZE or hashlib.sha256(text.encode("utf-8")).hexdigest() != summe:
                log.error("Rechtstext %s Fassung %s vom Hub passt nicht zu seiner Prüfsumme, nicht übernommen", doc_id, version)
                continue
            neu[doc_id] = {"version": version, "sha256": summe, "text": text, "geholt": datetime.now(timezone.utc).isoformat()}
    if not neu:
        return []
    import secure_io
    with _lock:
        secure_io.write_secret_json(_pfad(), {**_gemerkt(), **neu})
    log.info("Rechtstexte vom Hub übernommen: %s", ", ".join(f"{k} {d['version']}" for k, d in neu.items()))
    import aufgaben
    aufgaben.vergessen()
    return list(neu)
