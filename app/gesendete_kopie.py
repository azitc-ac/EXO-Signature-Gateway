"""Zweite Kopie in „Gesendete Elemente“: vermerken, wo sie entsteht, und genau eine übrig lassen.

Outlook legt beim Senden das Original ab. Gibt das Gateway die Mail per Graph `sendMail` mit MIME an Exchange
zurück, legt Exchange IMMER eine weitere Kopie beim Absender an; abschalten lässt sich das nur beim
JSON-Versand (`saveToSentItems`). Das gilt für jede so zurückgegebene Mail, auch für unverändert durchgereichte.

Deshalb EIN Ort statt einer Sonderbehandlung je Handler-Zweig: `graph_reinject` vermerkt den angenommenen
Versand hier, und wer die Mail weiterreicht (Handler, Freigabe, automatische Wiederholung), ruft danach
`aufraeumen()`. Außerhalb eines solchen Laufs (Meldungen des Gateways, Webmail) gibt es kein Original beim
Absender; dort wird nichts vermerkt und nichts entfernt.

SENT_ITEMS_UPDATE entscheidet nur, WELCHE Fassung bleibt: an = die signierte, aus = das Original. Von einer
verschlüsselten Mail bleibt immer das Original, die Kopie könnte der Absender nicht lesen.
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


def vermerken(postfach: str, mid: str, msg) -> None:
    """Exchange hat den MIME-Versand angenommen: In `postfach` entsteht eine Kopie."""
    eintraege = _lauf.get()
    if eintraege is not None and postfach and mid:
        eintraege.append((postfach, mid, ist_verschluesselt(msg)))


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
        for postfach, mid, verschluesselt in eintraege:
            if exo_mailboxes.ist_hybrid(postfach) or not handler._is_first_for_mid(umschlag_absender or "", mid):
                continue
            arbeiter_pool.hintergrund(handler._cleanup_sent_item(
                postfach, mid, "", nur_duplikate=True,
                behalten=KOPIE if signierte and not verschluesselt else ORIGINAL))
    except Exception as exc:                                        # noqa: BLE001
        log.warning("Gesendete Elemente: Aufräumen nicht eingeplant: %s", exc)
