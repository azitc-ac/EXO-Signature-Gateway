"""Empfänger-Bilanz: Jeder Empfänger einer angenommenen Mail hat genau ein Ergebnis.

Für jede Mail, die `handle_DATA` mit „250“ annimmt, gilt: Jeder Empfänger aus RCPT TO ist am Ende

* zugestellt (`reinject.send`),
* im Portal (Portalnachricht angelegt),
* abgewiesen (Zielserver lehnt ab, oder Unzustellbarkeitsmeldung statt Zustellung),
* zurückgehalten (Warteschlange mit Grund) oder
* absichtlich verworfen (mit Grund, z. B. Regelprobe).

Kein Empfänger bleibt ohne Ergebnis, keiner wird doppelt zugestellt. Die Ergebnisse tragen die
Stellen ein, die etwas mit Empfängern TUN (`reinject.send`, `held_mails.hold`, der Portal-Zweig,
die Unzustellbarkeitsmeldungen); `handle_DATA` prüft am Ende. Eine Lücke → ERROR, Zähler
`bilanz_luecke`, Audit-Zeile, und die Mail kommt in die Warteschlange statt verloren zu gehen.

Das Buch ist ein veränderbares Wörterbuch im Kontext des Handlers (auch aus `asyncio.to_thread`
sichtbar). Außerhalb eines Handler-Laufs (Wiederholung aus der Warteschlange, Oberfläche) ist jede
Eintragung ohne Wirkung.
"""
from __future__ import annotations

import contextlib
import contextvars
import logging

log = logging.getLogger(__name__)

ZUGESTELLT = "zugestellt"
PORTAL = "portal"
ABGEWIESEN = "abgewiesen"
ZURUECKGEHALTEN = "zurueckgehalten"
VERWORFEN = "verworfen"

# Ergebnisse, die „die Mail erreicht den Empfänger“ bedeuten: davon darf es höchstens eines geben.
_ZUSTELLUNG = (ZUGESTELLT, PORTAL)

# Nur in Tests gesetzt: Lücke/Doppelung wird zum Fehler statt zur Protokollzeile.
STRENG = False
# Schalter für Tests, die den Handler mit nachgebildetem `reinject.send` treiben: dort trägt niemand
# Ergebnisse ein, die Prüfung würde jede Mail als Lücke melden. Im Betrieb immer wahr.
PRUEFUNG = True

_buch: contextvars.ContextVar = contextvars.ContextVar("bilanz_buch", default=None)
_pause: contextvars.ContextVar = contextvars.ContextVar("bilanz_pause", default=False)


def _norm(adresse) -> str:
    return str(adresse or "").strip().lower()


def beginnen(empfaenger) -> None:
    _buch.set({"soll": [_norm(r) for r in empfaenger], "ist": {}, "verschluesselung": False})


def verschluesselung_verlangt() -> None:
    """Der Handler merkt: Für diese Mail ist Verschlüsselung verlangt (und nicht abbedungen). Wird sie
    unverarbeitet zurückgehalten, darf die Freigabe sie nie im Klartext hinausschicken."""
    buch = _buch.get()
    if buch is not None:
        buch["verschluesselung"] = True


def verlangt_verschluesselung() -> bool:
    return bool((_buch.get() or {}).get("verschluesselung"))


def eintragen(empfaenger, art: str, grund: str = "") -> None:
    buch = _buch.get()
    if buch is None or _pause.get():
        return
    for r in empfaenger:
        buch["ist"].setdefault(_norm(r), []).append((art, grund))


@contextlib.contextmanager
def ausserhalb():
    """Post, die das Gateway selbst erzeugt (Meldungen, Portal-Benachrichtigung), zählt nicht für
    die Empfänger der bearbeiteten Mail."""
    marke = _pause.set(True)
    try:
        yield
    finally:
        _pause.reset(marke)


def bearbeitet() -> set[str]:
    """Empfänger, die schon ein Ergebnis haben (zugestellt, Portal, abgewiesen, zurückgehalten)."""
    buch = _buch.get()
    return {r for r, v in buch["ist"].items() if v} if buch else set()


def offen() -> list[str]:
    buch = _buch.get()
    if buch is None:
        return []
    return [r for r in dict.fromkeys(buch["soll"]) if not buch["ist"].get(r)]


def doppelt() -> dict[str, list[str]]:
    buch = _buch.get()
    if buch is None:
        return {}
    erg = {}
    for r in dict.fromkeys(buch["soll"]):
        arten = [a for a, _g in buch["ist"].get(r, []) if a in _ZUSTELLUNG]
        if len(arten) > 1:
            erg[r] = arten
    return erg


def ergebnisse() -> dict[str, list[tuple[str, str]]]:
    buch = _buch.get()
    return {r: list(v) for r, v in (buch["ist"].items() if buch else [])}
