"""Weboberfläche im Protokoll: Fehler mit Traceback und Zugriffe.

uvicorn richtet sich von Haus aus eigene Logger ein, die nicht an den Wurzel-Logger weitergeben. Seine Meldungen, auch der Traceback zu
einem „Internal Server Error“, stünden dann nur in der Container-Ausgabe, und die geht bei jedem Update mit dem alten Container verloren.
`UVICORN` schaltet das ab, `anschliessen` setzt die Filter.

WAS NICHT HINEIN DARF. Manche Adresse ist selbst der Schlüssel: der Link ins Portal, zur Einwilligung, zur Erneuerung. Und in den Angaben
hinter dem Fragezeichen steht beim Anmelden der Code von Microsoft. Beides wird unkenntlich, bevor eine Zeile irgendwohin geht.

Die Protokolldatei bekommt alle Zugriffe, das Live-Protokoll der Oberfläche nur gescheiterte: Es fasst 500 Zeilen, und die Oberfläche
fragt sich selbst im Sekundentakt ab.
"""
from __future__ import annotations

import logging
import re

UVICORN = {"log_config": None, "access_log": True}
STILL = ("/health", "/api/whoami", "/static/", "/favicon")
# Wege, deren nächster Teil ein Schlüssel ist. tests/test_web_protokoll.py vergleicht das mit allen Adressen, die einen tragen.
_NACH = re.compile(r"^(/portal/|/api/portal/(?:otp|verify|message|read|reply|admin)/|/(?:api/)?smime/renew/|/einwilligung/|/erneuerung/abwahl/)[^/]+")
_LANG = re.compile(r"[A-Za-z0-9_.~%=-]{24,}")


def ohne_geheimes(pfad: str) -> str:
    pfad, frage, _ = pfad.partition("?")
    pfad = _LANG.sub("…", _NACH.sub(r"\1…", pfad))
    return pfad + ("?…" if frage else "")


class _Zugriff(logging.Filter):
    def filter(self, satz: logging.LogRecord) -> bool:
        try:
            wer, wie, pfad, http, status = satz.args
        except (TypeError, ValueError):
            return True                              # unbekanntes Format: keine Zugriffszeile
        if any(str(pfad).startswith(p) for p in STILL):
            return False
        satz.args = (wer, wie, ohne_geheimes(str(pfad)), http, status)
        return True


class _LiveNurFehlschlaege(logging.Filter):
    def filter(self, satz: logging.LogRecord) -> bool:
        if satz.name != "uvicorn.access":
            return True
        try:
            return int(satz.args[4]) >= 400
        except (TypeError, IndexError, ValueError):
            return True


def anschliessen() -> None:
    from webui import deps
    for ziel, filterart in ((logging.getLogger("uvicorn.access"), _Zugriff), (deps._mem_handler, _LiveNurFehlschlaege)):
        if not any(isinstance(f, filterart) for f in ziel.filters):
            ziel.addFilter(filterart())
