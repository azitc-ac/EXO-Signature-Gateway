"""Kopfzeile X-Exo-Smime: die Wahl der Knöpfe im Add-in „Senden & S/MIME“.

Die Knöpfe setzen den Kopf am Entwurf; das Gateway übersetzt ihn in dieselben
Entscheidungen wie die Betreff-Auslöser:

  verschluesseln  ≙ #enc       (Verschlüsseln verlangt)
  signieren       ≙ nichts     (normale Signatur, wie ohne Kopf)
  keine           ≙ #nodigsig  (keine digitale Signatur)

Der Betreff-Auslöser hat Vorrang: Er steht lesbar im Betreff und ist die
ausdrücklichere Eingabe, der Kopf dagegen unsichtbar und kann nach einem
Wechsel des Knopfs veraltet sein. Trägt der Betreff `#enc` oder `#nodigsig`,
zählt der Kopf nicht. Der Kopf wird in jedem Fall entfernt, bevor die Post
zugestellt wird (dafür sorgt der Handler).
"""
from __future__ import annotations

KOPF = "X-Exo-Smime"
WERTE = ("verschluesseln", "signieren", "keine")


def wunsch(kopfwert: str | None, betreff_enc: bool, betreff_nodigsig: bool) -> tuple[bool, bool]:
    """(verschluesseln, ohne_digitale_signatur) aus dem Kopf — (False, False), wenn
    der Kopf fehlt, unbekannt ist oder der Betreff schon einen Auslöser trägt."""
    wert = (kopfwert or "").strip().lower()
    if wert not in WERTE or betreff_enc or betreff_nodigsig:
        return False, False
    return wert == "verschluesseln", wert == "keine"
