"""Begrenzung der Unzustellbarkeitsmeldungen je Absender.

Eine Meldung geht an den Absender der abgewiesenen Mail. Ein Absender, der in kurzer Zeit sehr
viele Mails mit Fehlern schickt (Schleife, Massenversand an ungültige Adressen, gefälschter
Absender bei eingehender Post), würde sonst eine Flut von Meldungen auslösen. Über der Grenze
entfällt die Meldung; das Ergebnis „abgewiesen“ steht weiter im Mailprotokoll, und der Zähler
`ndr_unterdrueckt` erscheint im Tagesbericht.

Der Zustand liegt im Speicher (Neustart beginnt neu) und ist begrenzt: höchstens `MAX_ABSENDER`
Einträge mit je höchstens `LIMIT` Zeitstempeln.
"""
from __future__ import annotations

import threading
import time
from collections import deque

LIMIT = 20            # Meldungen je Absender …
FENSTER_S = 3600      # … je Stunde
MAX_ABSENDER = 5000

_lock = threading.Lock()
_zeiten: dict[str, deque] = {}


def erlaubt(absender: str, jetzt: float | None = None) -> bool:
    """Darf jetzt eine weitere Meldung an `absender` gehen? Zählt sie bei „ja“ mit."""
    jetzt = time.monotonic() if jetzt is None else jetzt
    schluessel = (absender or "").strip().lower()
    with _lock:
        if len(_zeiten) >= MAX_ABSENDER and schluessel not in _zeiten:
            for k in [k for k, d in _zeiten.items() if not d or jetzt - d[-1] > FENSTER_S]:
                del _zeiten[k]
            if len(_zeiten) >= MAX_ABSENDER:
                return False                      # Speicher voll: lieber keine Meldung als unbegrenzt
        d = _zeiten.setdefault(schluessel, deque())
        while d and jetzt - d[0] > FENSTER_S:
            d.popleft()
        if len(d) >= LIMIT:
            return False
        d.append(jetzt)
        return True
