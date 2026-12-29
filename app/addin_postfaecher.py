"""Knopf „Verteilung prüfen“: Exchange fragen, welche Postfächer das neue Outlook-Add-in schon haben.

Dieselbe Abfrage und Einordnung wie die Postfachprüfung (health_check), nur ohne deren übrige Prüfungen. Je Postfach und Add-in
ein Aufruf von rund einer Sekunde: deshalb im Hintergrund, in Blöcken und nur für Postfächer, denen eine neue Fassung noch
fehlt, höchstens HOECHSTENS je Klick. Den Rest erledigt die laufende Postfachprüfung.
"""
from __future__ import annotations

import logging
import threading

import settings_store

log = logging.getLogger(__name__)

HOECHSTENS = 200
BLOCK = 25
_sperre = threading.Lock()
_lauf: dict = {"zustand": "", "geprueft": 0, "gesamt": 0, "text": ""}


def stand() -> dict:
    return dict(_lauf)


def auswahl() -> tuple[list[str], int]:
    """(zu prüfende Postfächer, wie viele darüber hinaus fehlen). Hybrid-Nutzer und geteilte Postfächer bekommen die Add-ins
    nicht über Exchange Online."""
    import addin_verteilung as av
    import exo_mailboxes
    import health_check
    import mailbox_match
    import verarbeitung
    cfg = settings_store.get("MAILBOX_CONFIG") or {}
    aktive = [a for a in mailbox_match.configured_addresses({k: v for k, v in cfg.items() if verarbeitung.aktiv(v)})
              if not (exo_mailboxes.ist_hybrid(a) or exo_mailboxes.ist_geteilt(a))]
    schluessel = mailbox_match.build_key_index(cfg)
    namen = {a: schluessel.get(a.lower(), a) for a in aktive}
    fertig = [av.angekommen(s["art"], s["version"], set(namen.values())) for s in health_check._addin_soll()
              if av.katalog(s["art"]).get("gesehen")]
    offen = [a for a in aktive if not fertig or not all(namen[a] in f for f in fertig)]
    return offen[:HOECHSTENS], max(0, len(offen) - HOECHSTENS)


def starten() -> dict:
    """Beginnt einen Lauf; läuft schon einer, liefert sie dessen Stand."""
    with _sperre:
        if _lauf["zustand"] == "laeuft":
            return stand()
        emails, rest = auswahl()
        if not emails:
            _lauf.update(zustand="fertig", geprueft=0, gesamt=0, text="Kein Postfach offen, das Exchange dazu befragen könnte.")
            return stand()
        _lauf.update(zustand="laeuft", geprueft=0, gesamt=len(emails), text="")
    threading.Thread(target=_pruefen, args=(emails, rest), daemon=True, name="addin-postfaecher").start()
    return stand()


def _pruefen(emails: list[str], rest: int) -> None:
    import health_check
    ohne, gescheitert = 0, 0
    try:
        for i in range(0, len(emails), BLOCK):
            block = emails[i:i + BLOCK]
            daten = health_check._check_exo_batch_sync(block, nur_addins=True)
            if grund := next((d["error"] for d in daten.values() if isinstance(d, dict) and d.get("error")), ""):
                raise RuntimeError(grund)
            health_check.addins_uebernehmen(block, daten)
            for e in block:
                fassungen = [str(v or "") for v in ((daten.get(e.lower()) or {}).get("addins") or {}).values()]
                gescheitert += any(v.startswith("!") and not health_check._NICHT_GEFUNDEN.search(v) for v in fassungen)
                ohne += not any(v and not v.startswith("!") for v in fassungen)
            _lauf["geprueft"] = min(i + BLOCK, len(emails))
        uhr = settings_store.ortszeit(health_check._now_str())[11:16]
        text = f"Geprüft um {uhr} Uhr."
        if gescheitert:
            text += f" Bei {gescheitert} von {len(emails)} Postfächern antwortete Exchange nicht."
        elif ohne:
            text += (f" Bei {ohne} von {len(emails)} Postfächern nennt Exchange keine Fassung. Sie zählen, sobald sich Outlook "
                     "mit dem neuen Add-in meldet.")
        if rest:
            text += f" {rest} weitere prüft das Gateway nach und nach von selbst."
        _lauf.update(zustand="fertig", text=text)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("Verteilung der Add-ins nicht geprüft: %s", exc)
        _lauf.update(zustand="fehler", text=f"Exchange ließ sich nicht abfragen: {str(exc)[:200]}")
