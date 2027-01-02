"""Fremde Transportregeln mit „Weitere Regeln nicht verarbeiten“ VOR den Regeln des Gateways.

Exchange wertet Transportregeln nach Rang aus (Priorität 0 zuerst). Trifft eine aktive Regel mit StopRuleProcessing, prüft
Exchange keine Regel mit höherem Rang mehr. Steht eine solche fremde Regel vor einer Regel des Gateways, erreicht die Post, auf
die sie zutrifft, das Gateway nicht: ausgehend ohne Signatur und S/MIME, eingehend ohne Entschlüsseln und ohne übernommenes
Absenderzertifikat. Deshalb legt die Einrichtung die Routing-Regel auf Rang 0 (docs/hintergruende.md), doch eine später
angelegte Regel kann davor rücken.

`pruefen()` liest live (nur lesend) und merkt den Befund in `KEY`; Abnahme und Aufgabe lesen nur den Befund. Ein Lesefehler
ist UNBEKANNT, nie „keine“. Geprüft wird beim Start einer neuen Fassung, nach der Connector-Einrichtung und einmal am Tag.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

import settings_store
import waechter_regel

log = logging.getLogger(__name__)

_LESEN = Path("/app/scripts/get_rule_vorrang.ps1")
KEY = "_REGEL_VORRANG"

OK = "ok"
DAVOR = "davor"            # eine fremde aktive Stop-Regel steht vor einer Regel des Gateways
KEINE = "keine"            # keine Regel des Gateways gefunden
UNBEKANNT = "unbekannt"


def eigene() -> list[str]:
    """Alle Regeln dieses Gateways, auch die eingehenden S/MIME-Regeln."""
    import regel_kennung
    return regel_kennung.regelnamen()


def _aktiv(r: dict) -> bool:
    """Wirkt die Regel? Deaktivierte und Regeln im Testmodus führen keine Aktion aus (Annahme für den Testmodus: Microsoft
    beschreibt ihn als „keine Aktionen“, StopRuleProcessing ist eine Aktion)."""
    return str(r.get("state") or "").lower() == "enabled" and str(r.get("mode") or "").lower() == "enforce"


def bewerten(regeln: list[dict], unsere: list[str]) -> dict:
    """{"zustand", "davor": [{"fremd", "rang", "vor": [eigene Namen]}]} — die EINE Bewertung für Prüfung und Test."""
    klein = {n.lower() for n in unsere}
    gefunden = [r for r in regeln if str(r.get("name") or "").lower() in klein]
    if not gefunden:
        return {"zustand": KEINE, "davor": []}
    davor = []
    for r in sorted(regeln, key=lambda r: int(r.get("prioritaet", 0))):
        if str(r.get("name") or "").lower() in klein or not r.get("stop") or not _aktiv(r):
            continue
        vor = [g["name"] for g in gefunden if int(g.get("prioritaet", 0)) > int(r.get("prioritaet", 0))]
        if vor:
            davor.append({"fremd": str(r["name"])[:200], "rang": int(r.get("prioritaet", 0)), "vor": vor})
    return {"zustand": DAVOR if davor else OK, "davor": davor}


def _merken(befund: dict) -> None:
    import config
    try:
        settings_store.force_update({KEY: {**befund, "fassung": config.VERSION,
                                           "geprueft": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}})
        import aufgaben
        aufgaben.vergessen()
    except Exception as exc:                                # noqa: BLE001
        log.warning("Befund Regel-Vorrang nicht gemerkt: %s", exc)


def pruefen() -> dict:
    data = waechter_regel.ps_regelskript(_LESEN)
    if not data or not data.get("ok"):
        log.info("Regel-Vorrang nicht lesbar: %s", (data or {}).get("error") or "unbekannt")
        befund = {"zustand": UNBEKANNT, "davor": [], "fehler": str((data or {}).get("error") or "keine Antwort")[:200]}
    else:
        roh = data.get("regeln") or []
        befund = bewerten([roh] if isinstance(roh, dict) else list(roh), eigene())
    _merken(befund)
    for d in befund["davor"]:
        log.warning("Fremde Transportregel '%s' (Rang %d) beendet die Regelverarbeitung vor %s: Post, auf die sie zutrifft, "
                    "erreicht das Gateway nicht.", d["fremd"], d["rang"], ", ".join(d["vor"]))
    return befund


def gemerkt() -> dict | None:
    d = settings_store.get(KEY)
    return d if isinstance(d, dict) and d.get("zustand") else None


def nach_update() -> None:
    """Beim Start: einmal je Fassung, und erneut, solange der letzte Befund unbekannt ist. Wirft nie."""
    import config
    try:
        g = gemerkt()
        if g and g.get("fassung") == config.VERSION and g.get("zustand") != UNBEKANNT:
            return
        pruefen()
    except Exception as exc:                                # noqa: BLE001
        log.warning("Regel-Vorrang: Prüfung nach Update fehlgeschlagen: %s", exc)


def taeglich() -> None:
    """Aus dem Tageslauf: Eine fremde Regel kann jederzeit dazukommen. Wirft nie."""
    try:
        pruefen()
    except Exception as exc:                                # noqa: BLE001
        log.warning("Regel-Vorrang: tägliche Prüfung fehlgeschlagen: %s", exc)
