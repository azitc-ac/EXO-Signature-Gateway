"""Post, die das Gateway selbst erzeugt (Meldungen, Berichte, Portal-Benachrichtigungen, Unzustellbarkeitsmeldungen,
Abwesenheitsantworten): genau EINE Zeile im Mail-Protokoll je Versand, mit dem Endergebnis, auf jedem Weg.

Eine Zeile je Versand, nicht je Versuch: Wer einen Weg und danach einen zweiten versucht (SMTP, Rückfall Graph), ruft
`protokollieren` einmal am Ende. Die Zeile trägt die Aktion `eigene_meldung`; Bilanz und Zähler der bearbeiteten Post
berühren sie nicht. Das Schreiben stört den Versand nie: Jeder Fehler wird geschluckt und nur protokolliert.

Message-ID: Auf dem MIME-Weg (reinject.send, Graph-MIME, Smarthost) steht in der Zeile die Kennung aus der Mail selbst.
Ob Graph sendMail mit JSON eine vorgegebene `internetMessageId` übernimmt, ist nicht belegt; dort steht nur eine
Kennung, die der Aufrufer selbst vorgibt, sonst keine. Der Abgleich beim Start (`eingang_schutz.nachtragen`) betrifft
nur den MIME-Weg über reinject.send und findet die Zeile über diese Kennung.
"""
from __future__ import annotations

import email.header
import email.parser
import email.policy
import logging
import re

import probelauf

log = logging.getLogger("eigene_post")

AKTION = "eigene_meldung"
RUECKLAUF_MIN = 60                  # so lange gilt eine Einlieferung mit derselben Kennung als Rücklauf
_GEHEIM = re.compile(r"(?i)(https?://\S+|\b(?:code|kennwort|passwort|pin)\b\s*[:=]\s*\S+|\b\d{6,}\b|\b(?=[\w-]*\d)(?=[\w-]*[^\W\d_])[\w-]{20,}\b)")


def betreff_sauber(betreff: str) -> str:
    """Betreff fürs Protokoll: ohne Links, Codes und Kennwörter (die gehören nicht ins Protokoll)."""
    return _GEHEIM.sub("…", str(betreff or ""))[:200]


def aus_mime(roh: bytes) -> tuple[str, str]:
    """(Betreff, Message-ID) aus einer fertigen Mail."""
    try:
        kopf = email.parser.BytesHeaderParser(policy=email.policy.compat32).parsebytes(roh[:65536])
        return (str(email.header.make_header(email.header.decode_header(kopf.get("Subject", "") or ""))),
                (kopf.get("Message-ID") or "").strip())
    except Exception:                                              # noqa: BLE001
        return "", ""


def protokollieren(absender: str, empfaenger: list[str], betreff: str, message_id: str, ok: bool,
                   weg: str = "", fehler: str = "", groesse: int = 0, wartet: bool = False) -> None:
    """Eine Zeile `eigene_meldung`. `weg`: wie sie hinausging, `fehler`: warum nicht, `wartet`: in der Warteschlange
    (die spätere Zustellung protokolliert held_mails). Wirft nie."""
    try:
        import mail_audit
        text = ("wartet auf erneute Zustellung" if wartet and ok
                else (f"gesendet über {weg}" if weg else "gesendet") if ok else f"nicht gesendet: {fehler or 'unbekannt'}")
        mail_audit.log_event(sender=absender or "", recipients=[a for a in empfaenger if a], subject=betreff_sauber(betreff),
                             message_id=message_id or "", action="eigene_meldung", size_bytes=int(groesse or 0), error=text[:300])
    except Exception as exc:                                       # noqa: BLE001
        log.warning("Eigene Post nicht im Mail-Protokoll (Versand unberührt): %s", exc)


@probelauf.ohne_wirkung(False)
def ist_ruecklauf(message_id: str) -> bool:
    """Kommt eine eigene Mail über Exchange zurück ans Gateway? Nur mit bekannter Kennung feststellbar. Wirft nie."""
    if not message_id:
        return False
    try:
        import mail_audit
        return mail_audit.gibt_es(message_id, AKTION, RUECKLAUF_MIN)
    except Exception:                                              # noqa: BLE001
        return False
