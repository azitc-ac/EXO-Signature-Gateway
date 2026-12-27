"""Zweite Kopie in „Gesendete Elemente“: vermerken, wo sie entsteht, und genau eine übrig lassen.

Outlook legt beim Senden das Original ab. Gibt das Gateway die Mail per Graph `sendMail` mit MIME an Exchange
zurück, legt Exchange IMMER eine weitere Kopie beim Absender an; abschalten lässt sich das nur beim
JSON-Versand (`saveToSentItems`). Das gilt für jede so zurückgegebene Mail, auch für unverändert durchgereichte.

Deshalb EIN Ort statt einer Sonderbehandlung je Handler-Zweig: `graph_reinject` vermerkt den angenommenen
Versand hier, und wer die Mail weiterreicht (Handler, Freigabe, automatische Wiederholung), ruft danach
`aufraeumen()`. Außerhalb eines solchen Laufs (Meldungen des Gateways, Webmail) gibt es kein Original beim
Absender; dort wird nichts vermerkt und nichts entfernt.

SENT_ITEMS_UPDATE entscheidet nur, WELCHE Fassung bleibt: an = die mit Signatur, aus = das Original. Von einer
verschlüsselten Mail bleibt immer das Original, die Kopie könnte der Absender nicht lesen.

Digital signierte Mails: Auch dort bleibt das Original, ergänzt um Signatur, Banner und Disclaimer. Aus der signierten
Kopie übernähme das klassische Outlook beim erneuten Senden „digital signieren“ und scheiterte, denn das Zertifikat
liegt auf dem Gateway.
"""
from __future__ import annotations

import contextvars
import logging

log = logging.getLogger(__name__)

ORIGINAL, KOPIE = "original", "kopie"

# Liste im Kontext: auch aus asyncio.to_thread sichtbar (gleiches Objekt).
_lauf: contextvars.ContextVar[list | None] = contextvars.ContextVar("gesendete_kopie_lauf", default=None)


def beginnen() -> list:
    """Ab hier wird im laufenden Kontext eine Mail weitergereicht, deren Original beim Absender liegt."""
    eintraege: list = []
    _lauf.set(eintraege)
    return eintraege


def aktiv() -> bool:
    return _lauf.get() is not None


def ist_verschluesselt(msg) -> bool:
    """Über ALLE Teile: Der verschlüsselte Teil kann in einer Hülle mit lesbarem Hinweistext stecken."""
    return any((t.get_content_type() or "").lower() in ("application/pkcs7-mime", "application/x-pkcs7-mime")
               and "enveloped" in (t.get_param("smime-type") or "").lower() for t in msg.walk())


def ist_signiert(msg) -> bool:
    """Trägt die Mail obenauf eine digitale Signatur (S/MIME)?"""
    art = (msg.get_content_type() or "").lower()
    return art == "multipart/signed" or (art in ("application/pkcs7-mime", "application/x-pkcs7-mime")
                                         and "signed" in (msg.get_param("smime-type") or "").lower())


def mit_logos(rumpf: str, msg) -> str:
    """HTML für das ergänzte Original: Die Bilder, die das Gateway eingebettet hat, hängen nur an der versandten Mail.
    Im Original fehlen sie, deshalb kommen sie in den Text. Bilder des Absenders hängen am Original selbst."""
    import mail_processor as mp
    return mp.cid_als_data(rumpf, [b for b in mp.eingebettete_bilder(msg) if b[0].endswith(mp.CID_GATEWAY)])[0]


def ergaenzung(msg) -> dict | None:
    """Womit das Original einer digital signierten Mail ergänzt wird; None = nicht signiert oder kein lesbarer Text."""
    if not ist_signiert(msg):
        return None
    import handler
    import mail_processor as mp
    rumpf, art = mp.extract_html(msg), "html"
    if rumpf:
        rumpf = mit_logos(rumpf, msg)
    else:
        rumpf, art = mp.extract_text(msg), "text"
    return {"html_body": rumpf, "rumpf_art": art, "subject": handler._decode_subject(msg.get("Subject", "") or ""),
            "original_ergaenzen": True} if rumpf else None


def vermerken(postfach: str, mid: str, msg) -> None:
    """Exchange hat den MIME-Versand angenommen: In `postfach` entsteht eine Kopie."""
    eintraege = _lauf.get()
    if eintraege is not None and postfach and mid:
        eintraege.append((postfach, mid, msg))


def senden(arbeit) -> list:
    """`arbeit()` in eigenem Kontext ausführen (Freigabe, Wiederholung) und die Vermerke liefern."""
    def _lauf_mit_vermerk():
        eintraege = beginnen()
        arbeit()
        return eintraege
    return contextvars.copy_context().run(_lauf_mit_vermerk)


def aufraeumen(eintraege: list, umschlag_absender: str) -> None:
    """Je Nachricht höchstens eine Aufräumung einplanen. Hat der Handler schon eine eigene geplant (signierte
    oder verschlüsselte Fassung einsetzen), gilt diese: Zwei Durchgänge, die Verschiedenes behalten wollen,
    löschten zusammen alles. Wirft nie, die Mail ist da schon zugestellt."""
    if not eintraege:
        return
    try:
        import arbeiter_pool
        import exo_mailboxes
        import handler
        import settings_store
        signierte = bool(settings_store.get("SENT_ITEMS_UPDATE"))
        for postfach, mid, msg in eintraege:
            if exo_mailboxes.ist_hybrid(postfach) or not handler._is_first_for_mid(umschlag_absender or "", mid):
                continue
            verschluesselt = ist_verschluesselt(msg)
            if signierte and not verschluesselt and (neu := ergaenzung(msg)):
                arbeiter_pool.hintergrund(handler._cleanup_sent_item(postfach, mid, neu.pop("html_body"), **neu))
                continue
            signiert = signierte and ist_signiert(msg)
            arbeiter_pool.hintergrund(handler._cleanup_sent_item(
                postfach, mid, "", nur_duplikate=True,
                behalten=KOPIE if signierte and not verschluesselt and not signiert else ORIGINAL))
    except Exception as exc:                                        # noqa: BLE001
        log.warning("Gesendete Elemente: Aufräumen nicht eingeplant: %s", exc)
