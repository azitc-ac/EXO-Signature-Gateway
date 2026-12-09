"""Rückmeldung des Verfassen-Add-ins: Liegt für die eingetragenen Empfänger ein Zertifikat vor?

Das Add-in fragt beim Empfängerwechsel an, damit eine Mail mit verlangter Verschlüsselung
nicht erst beim Versand scheitert. Die Antwort ist je Adresse ein Zustand und sonst nichts —
keine Zertifikatsdetails —, sonst würde der Endpunkt zum Prüfwerkzeug „wer hat ein Zertifikat“:

* `da`          — Empfängerzertifikat liegt vor und ist gültig
* `abgelaufen`  — liegt vor, ist aber abgelaufen
* `fehlt`       — kein Zertifikat
* `intern`      — eigenes Postfach: wird bewusst nicht verschlüsselt
                  (`smime_store.verschluesselungs_cert_path`)

Begrenzt wird je Aufruf (`MAX_JE_AUFRUF`) und je Absender und Minute (`MAX_JE_MINUTE`).
Antwort nur für Postfächer, bei denen S/MIME eingeschaltet ist; sonst bleibt `status` leer.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

import mailbox_match
import settings_store
import smime_store

ZUSTAENDE = ("da", "abgelaufen", "fehlt", "intern")
MAX_JE_AUFRUF = 20
MAX_JE_MINUTE = 60
_aufrufe: dict[str, list[tuple[float, int]]] = {}


class ZuViele(Exception):
    """Mengenbegrenzung überschritten (`je_aufruf`: True = zu viele Adressen in EINEM Aufruf)."""

    def __init__(self, je_aufruf: bool):
        super().__init__("je Aufruf" if je_aufruf else "je Minute")
        self.je_aufruf = je_aufruf


def _drosseln(absender: str, anzahl: int, jetzt: float) -> None:
    if anzahl > MAX_JE_AUFRUF:
        raise ZuViele(True)
    frisch = [(t, n) for t, n in _aufrufe.get(absender, []) if jetzt - t < 60]
    if sum(n for _, n in frisch) + anzahl > MAX_JE_MINUTE:
        _aufrufe[absender] = frisch
        raise ZuViele(False)
    frisch.append((jetzt, anzahl))
    _aufrufe[absender] = frisch


def zustand(adresse: str, jetzt: datetime | None = None) -> str:
    if smime_store.hat_eigenes_zertifikat(adresse):
        return "intern"
    pfad = smime_store.verschluesselungs_cert_path(adresse)
    if pfad is None:
        return "fehlt"
    ablauf = smime_store._ablauf_von(pfad)
    if ablauf is not None and ablauf < (jetzt or datetime.now(timezone.utc)):
        return "abgelaufen"
    return "da"


def pruefen(absender: str, empfaenger: list[str], jetzt: float | None = None) -> dict:
    """{status: {adresse: zustand}, portal: bool, trigger: str} — `status` leer, wenn S/MIME für das
    Postfach des Absenders aus ist. Wirft `ZuViele` bei Überschreitung der Mengenbegrenzung."""
    adressen = list(dict.fromkeys(a.strip().lower() for a in empfaenger if a and "@" in a))
    _drosseln(absender, len(adressen), time.monotonic() if jetzt is None else jetzt)
    cfg = mailbox_match.match_sender(settings_store.get("MAILBOX_CONFIG") or {}, absender)
    if not cfg.get("smime"):
        return {"status": {}, "portal": False, "trigger": ""}
    return {"status": {a: zustand(a) for a in adressen},
            "portal": bool(settings_store.get("SECURE_PORTAL_ENABLED")),
            "trigger": (settings_store.get("ENC_TRIGGER") or "#enc").lower()}
