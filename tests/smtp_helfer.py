"""Gemeinsame Hilfe für Tests, die einen aiosmtpd-Controller starten.

Ohne `server_hostname` ruft aiosmtpd bei der ersten Verbindung socket.getfqdn() auf.
Auf einem Rechner mit langsamer Namensauflösung dauert das Sekunden bis über eine
halbe Minute, die Bereitschaftsprüfung des Controllers wartet eine Sekunde — der Test
bricht mit „SMTP server started, but not responding“ ab, ohne dass etwas kaputt ist.
Darum geht JEDER Test-Controller über `neuer_controller` (durchgesetzt von
tests/test_smtp_hilfe.py). Die Klasse `main._LenientController` setzt den Namen selbst;
dort darf kein fester Name übergeben werden, weil Begrüßung und Namenswahl des
Produkts geprüft werden.
"""
from __future__ import annotations


# smtplib.SMTP() ohne local_hostname fragt im Konstruktor ebenfalls socket.getfqdn() —
# auch der Test-Client ist davon betroffen: immer `local_hostname=` mitgeben.


def neuer_controller(klasse, handler, **kwargs):
    """Controller mit festem Namen; ein ausdrücklich übergebener Name gilt."""
    kwargs.setdefault("server_hostname", "localhost")
    return klasse(handler, **kwargs)
