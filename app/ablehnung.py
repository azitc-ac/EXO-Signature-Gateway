"""Endgültig abgelehnte Empfänger: Ergebnis „abgewiesen“ mit Audit je Empfänger und genau einer
Unzustellbarkeitsmeldung je Mail (RFC 5321 §6.1; Meldung als multipart/report, RFC 3464).

Aufgerufen von `reinject.send()` — dem gemeinsamen Ausgang. Keine Meldung bei leerem Absender
(`MAIL FROM:<>`) und nie an Post, die selbst automatisch erzeugt wurde (Auto-Submitted ≠ no).
"""
from __future__ import annotations

import email
import logging

import mail_audit
import stats

log = logging.getLogger(__name__)


def behandeln(mail_from: str, abgelehnt: dict, inhalt: bytes) -> None:
    if not abgelehnt:
        return
    stats.increment_um("rcpt_abgewiesen", len(abgelehnt))
    kopf = email.message_from_bytes(inhalt[:65536])
    betreff = str(kopf.get("Subject") or "")[:200]
    mid = str(kopf.get("Message-ID") or "").strip()
    for adresse, (code, text) in abgelehnt.items():
        try:
            mail_audit.log_event(sender=mail_from, recipients=[adresse], subject=betreff,
                                 message_id=mid, action="abgewiesen",
                                 size_bytes=len(inhalt), error=f"{code} {text}"[:300])
        except Exception as exc:                                    # noqa: BLE001
            log.error("Audit für abgewiesenen Empfänger %s fehlgeschlagen: %s", adresse, exc)
    absender = (mail_from or "").strip()
    automatisch = str(kopf.get("Auto-Submitted") or "no").strip().lower() not in ("", "no")
    if not absender or absender == "<>" or automatisch:
        log.warning("Empfänger abgewiesen (%s), keine Meldung: leerer Absender oder automatische Post",
                    ", ".join(abgelehnt))
        return
    try:
        import handler
        handler._send_ndr(absender, None, abgelehnt=abgelehnt)
    except Exception as exc:                                        # noqa: BLE001
        log.error("Meldung über abgewiesene Empfänger an %s fehlgeschlagen: %s", absender, exc)
