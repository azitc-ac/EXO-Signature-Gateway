"""Wie weit ist die Antwort auf eine ACME-Challenge gekommen?

CASTLE prüft die Antwort in dem Augenblick, in dem das Gateway die Challenge auslöst. „Ohne Ausnahme gesendet“ heißt
dabei nicht „zugestellt“: `reinject.send` legt eine unzustellbare Mail in die Warteschlange und kehrt normal zurück.
Außerdem läuft die Antwort über Exchange meist ZWEIMAL durchs Gateway (Transportregel, handler: „Re: ACME:“), und auch
der zweite Abschnitt kann in der Warteschlange enden.

Deshalb hält der gemeinsame Ausgang (`reinject._zustellen_und_festhalten`) je Antwort fest, was geschah, und
`stand()` wertet das zusammen mit der Warteschlange und dem Postfix-Protokoll aus:

  ZUGESTELLT   der Zielserver hat mit 250 angenommen (direkt oder laut Postfix)
  UEBERGEBEN   der letzte Abschnitt ist an Exchange oder ein Routing-Ziel übergeben. Ob dessen Zustellung an den
               Zielserver gelang, sieht das Gateway von hier aus nicht.
  UNTERWEGS    an Exchange übergeben, der zweite Durchlauf steht noch aus
  WARTET       in der Warteschlange des Gateways oder von Postfix
  ABGELEHNT    endgültig abgelehnt
  GELOESCHT    aus der Warteschlange entfernt, ohne zugestellt zu sein
  UNBEKANNT    nichts festgehalten (Vorgang aus einer älteren Fassung, Notbetrieb)

Schlüssel ist der Token aus dem Betreff, er ist je Bestellung einmalig.
"""
from __future__ import annotations

import email as _email
import email.header
import json
import logging
import threading
import time

log = logging.getLogger("acme_antwort")

BETREFF = "Re: ACME: "
ZUGESTELLT, UEBERGEBEN, UNTERWEGS, WARTET = "zugestellt", "uebergeben", "unterwegs", "wartet"
ABGELEHNT, GELOESCHT, UNBEKANNT = "abgelehnt", "geloescht", "unbekannt"
FERTIG = (ZUGESTELLT, UEBERGEBEN)
_POSTFIX = "postfix"                             # an den eigenen Postfix übergeben, Ergebnis steht in dessen Protokoll
_AUFHEBEN_S = 3 * 24 * 3600

_sperre = threading.Lock()


def _datei():
    import acme_state
    return acme_state.ACME_DIR / "antworten.json"


def _lesen() -> dict:
    try:
        d = json.loads(_datei().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def kennung(betreff) -> str:
    """Token aus „Re: ACME: <Token>“, sonst "". Gefaltete und kodierte Betreffzeilen werden aufgelöst."""
    try:
        text = str(email.header.make_header(email.header.decode_header(str(betreff or ""))))
    except Exception:                                            # noqa: BLE001
        text = str(betreff or "")
    text = " ".join(text.split())
    return text[len(BETREFF):].replace(" ", "") if text.startswith(BETREFF) else ""


def _kopf(roh: bytes):
    return _email.message_from_bytes(roh.split(b"\r\n\r\n", 1)[0].split(b"\n\n", 1)[0] + b"\r\n\r\n")


def eintragen(tok: str, stand_: str, **mehr) -> None:
    with _sperre:
        alle = {k: v for k, v in _lesen().items() if time.time() - float(v.get("zeit") or 0) < _AUFHEBEN_S}
        alt = alle.get(tok) or {}
        # Der letzte Abschnitt ist erledigt: Eine zweite Kopie derselben Antwort macht das nicht rückgängig.
        if alt.get("stand") in (*FERTIG, _POSTFIX):
            return
        alle[tok] = {"stand": stand_, "zeit": time.time(), **mehr}
        import secure_io
        secure_io.write_secret_json(_datei(), alle)


def nach_versand(roh: bytes, empfaenger: list[str], eingereiht, abgelehnt: dict) -> None:
    """Vom gemeinsamen Ausgang nach JEDEM Versand gerufen, auch bei Wiederholung und Freigabe. Andere Post: nichts.
    Wirft nie, die Zustellung ist an dieser Stelle schon entschieden."""
    if b"ACME: " not in roh[:65536]:
        return
    try:
        kopf = _kopf(roh)
        tok = kennung(kopf.get("Subject"))
        if not tok:
            return
        if abgelehnt:
            code, text = next(iter(abgelehnt.values()))
            if isinstance(text, bytes):
                text = text.decode("utf-8", "replace")
            eintragen(tok, ABGELEHNT, grund=f"{code} {text}".strip()[:200])
        elif eingereiht:
            eintragen(tok, WARTET)
        else:
            import domain_routing
            import loop_detector
            import settings_store
            ziel = (next(iter(domain_routing.gruppiere(list(empfaenger[:1]))), domain_routing.EXO)
                    if settings_store.reinject_mode() == "smtp" else domain_routing.EXO)
            if ziel == domain_routing.DIREKT:
                eintragen(tok, _POSTFIX, mid=str(kopf.get("Message-ID") or "").strip(), an=empfaenger[0].lower())
            elif ziel != domain_routing.EXO or loop_detector.is_signed(kopf):
                eintragen(tok, UEBERGEBEN)
            else:
                eintragen(tok, UNTERWEGS)
    except Exception as exc:                                     # noqa: BLE001
        log.warning("ACME-Antwort: Zustellstand nicht festgehalten: %s", exc)


def _postfix(eintrag: dict) -> tuple[str, str]:
    import direktversand_probe
    import postfix_protokoll
    an = eintrag.get("an", "")
    try:
        protokoll = (postfix_protokoll.mta_verzeichnis() / direktversand_probe.LOGDATEI).read_text("utf-8", "replace")
    except OSError:
        protokoll = ""
    e = direktversand_probe.zustellstatus(eintrag.get("mid", ""), [an], protokoll)[an]
    if e["zustand"] == "zugestellt":
        return ZUGESTELLT, ""
    if e["zustand"] == "abgelehnt":
        return ABGELEHNT, e.get("antwort", "")
    if e["zustand"] == "verzögert":
        return WARTET, e.get("antwort", "")
    return UNTERWEGS, ""                                         # noch keine Zeile, das Protokoll folgt im Takt


def _in_warteschlange(tok: str) -> bool:
    import held_mails
    return any(kennung(m.get("subject")) == tok for m in held_mails.list_all())


def stand(tok: str) -> tuple[str, str]:
    """(Stand, Einzelheit). Liest Dateien, aus der Ereignisschleife per to_thread rufen."""
    if not tok:
        return UNBEKANNT, ""
    # Reihenfolge: erst die Warteschlange, dann der Eintrag. Die Wiederholung trägt die Zustellung ein, BEVOR sie die
    # Mail löscht; umgekehrt gelesen sähe eine eben zugestellte Antwort wie gelöscht aus.
    liegt = _in_warteschlange(tok)
    e = _lesen().get(tok) or {}
    s = e.get("stand") or UNBEKANNT
    if s in FERTIG:
        return s, ""
    if s == _POSTFIX:
        return _postfix(e)
    if liegt:
        return WARTET, ""
    if s == WARTET:
        return GELOESCHT, ""
    return s, str(e.get("grund") or "")
