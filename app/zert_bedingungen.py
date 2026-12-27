"""Bedingungen für den Zertifikatsbezug: neue Fassung bemerken und zustimmen lassen.

Die übrigen Vertragstexte liegen im Gateway, dieser liegt am Hub und kann sich dort ändern, ohne dass das Gateway
aktualisiert wird. Eine neue Fassung sperrt jede Bestellung, auch die automatische Erneuerung. Deshalb merkt sich das
Gateway bei jeder Abfrage der Berechtigung (`hub_client.cert_eligibility`), welche Fassung gilt und welcher zugestimmt
wurde; der Zeitplaner fragt dafür alle sechs Stunden.

`offen()` liest nur das Gemerkte (kein Netz, läuft bei jedem Seitenaufbau) und speist über
`legal_consent.offene_fassungen` dieselbe Aufgabe, dasselbe Banner und denselben Dialog wie die übrigen Texte.
Maßgeblich ist immer der Hub: Zugestimmt ist erst, wenn er es bestätigt.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path

import config

log = logging.getLogger(__name__)

DOC_ID = "cert-terms"
LABEL = "Bedingungen für den Zertifikatsbezug"
_lock = threading.Lock()


def _pfad() -> Path:
    return Path(config.DATA_DIR) / "zert_bedingungen.json"


def _lesen() -> dict:
    try:
        d = json.loads(_pfad().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}


def merken(berechtigung: dict) -> None:
    """Stand aus der Antwort des Hubs festhalten. Wirft nie, die Abfrage selbst ist wichtiger. Eine Antwort ohne
    Fassung (älterer Hub) ändert nichts."""
    aktuell = str(berechtigung.get("terms_current_version") or "")
    if not aktuell:
        return
    neu = {"aktuell": aktuell, "zugestimmt": str(berechtigung.get("terms_accepted_version") or ""),
           "gilt": bool(berechtigung.get("terms_accepted"))}
    try:
        with _lock:
            try:
                alt = _lesen()
            except ValueError:
                alt = {}
            if {k: alt.get(k) for k in neu} == neu:
                return
            import secure_io
            secure_io.write_secret_json(_pfad(), {**neu, "seit": datetime.now(timezone.utc).isoformat()})
        if neu["zugestimmt"] and not neu["gilt"]:
            log.warning("Bedingungen für den Zertifikatsbezug: Fassung %s gilt, zugestimmt wurde Fassung %s. Bis zur "
                        "Zustimmung sind keine Bestellungen und Erneuerungen möglich.", aktuell, neu["zugestimmt"])
        import aufgaben
        aufgaben.vergessen()
    except Exception as exc:                                        # noqa: BLE001
        log.warning("Stand der Zertifikatsbedingungen nicht gemerkt: %s", exc)


def offen() -> dict | None:
    """Neue Fassung, der noch zuzustimmen ist. None ohne Anbindung, ohne frühere Zustimmung (dort führt die Seite
    Lizenz & Konto durch die erste) und solange nichts bekannt ist."""
    import hub_client
    stand = _lesen()
    if not stand.get("zugestimmt") or stand.get("gilt") or not hub_client.is_registered():
        return None
    return {"doc_id": DOC_ID, "label_de": LABEL, "version": stand["aktuell"], "content_hash": "",
            "previous_version": stand["zugestimmt"], "previous_accepted_at": ""}


def status() -> dict | None:
    """Eintrag für die Liste „Rechtliche Dokumente“; None, solange nichts bekannt oder nie zugestimmt ist (dann führt die
    Karte Zertifikatsbezug durch die erste Zustimmung). Ohne Datum: Wann zugestimmt wurde, weiß nur der Hub."""
    import hub_client
    try:
        stand = _lesen()
    except ValueError:
        return None
    if not stand.get("zugestimmt") or not hub_client.is_registered():
        return None
    return {"version": stand["aktuell"], "label_de": LABEL, "title": LABEL, "accepted": bool(stand.get("gilt")),
            "accepted_at": None, "no_consent_required": False}


async def auffrischen() -> None:
    import hub_client
    if hub_client.is_registered():
        await hub_client.cert_eligibility()                         # merkt sich den Stand selbst


async def dokument() -> dict:
    """Geltender Text vom Hub, in der Form von /api/legal/doc."""
    import hub_client
    d = await hub_client.cert_terms()
    if not d.get("ok") or not d.get("text") or not d.get("version"):
        return {"ok": False, "error": d.get("error") or "Der Hub liefert keinen Text."}
    return {"ok": True, "doc_id": DOC_ID, "version": str(d["version"]), "label": LABEL, "title": LABEL,
            "text": d["text"], "klartext": True,
            "content_hash": hashlib.sha256(d["text"].encode("utf-8")).hexdigest()}


async def zustimmen(version: str, content_hash: str) -> dict:
    """Zustimmung an den Hub geben, aber nur zu dem Text, der jetzt dort gilt: Zwischen Anzeige und Klick kann eine
    neue Fassung erschienen sein."""
    import hub_client
    d = await dokument()
    if not d["ok"]:
        return d
    if (version, content_hash) != (d["version"], d["content_hash"]):
        return {"ok": False, "error": f"Inzwischen gilt Fassung {d['version']}. Bitte die Seite neu laden und den neuen "
                                      "Text lesen."}
    erg = await hub_client.cert_accept_terms(version=version)
    if not erg.get("ok"):
        return {"ok": False, "error": erg.get("error") or "Der Hub hat die Zustimmung nicht angenommen."}
    await auffrischen()
    return {"ok": True}
