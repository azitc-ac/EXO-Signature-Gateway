"""Arbeiter für die Bearbeitung eingelieferter Mails.

Die Bearbeitung einer Mail ruft synchrone Clients (Graph, Exchange) und blockiert. Auf der Schleife des
Listeners hielte jede Mail alle anderen Einlieferungen auf. Hier läuft jede Mail in einem eigenen Faden mit
eigener Schleife; die Schleife des Listeners bleibt frei. Ist die Höchstzahl gleichzeitiger Arbeiter erreicht,
nimmt `starten()` nichts an — der Aufrufer lehnt dann vorübergehend ab (451), der Absender wiederholt.

Hintergrundaufgaben, die länger leben als eine Mail (ACME-Antwort, Aufräumen der Gesendet-Kopie), gehören
auf die Schleife des Listeners: `hintergrund()`. Unter der Schleife eines Arbeiters würden sie mit dem Ende
der Mail abgebrochen.
"""
from __future__ import annotations

import asyncio
import contextvars
import logging
import threading
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger("arbeiter_pool")

STANDARD = 32
GRENZE = (1, 256)

_sperre = threading.Lock()
_executor: ThreadPoolExecutor | None = None
_groesse = STANDARD
_belegt = 0
_hoechst = 0
_abgelehnt = 0
_hauptschleife: asyncio.AbstractEventLoop | None = None


def groesse_aus_einstellung() -> int:
    import settings_store
    try:
        n = int(settings_store.get("SMTP_ARBEITER") or STANDARD)
    except (TypeError, ValueError):
        n = STANDARD
    return max(GRENZE[0], min(GRENZE[1], n))


def _pool() -> tuple[ThreadPoolExecutor, int]:
    """Der Pool wird beim ersten Gebrauch mit der eingestellten Größe angelegt (Änderung wirkt nach Neustart)."""
    global _executor, _groesse
    with _sperre:
        if _executor is None:
            _groesse = groesse_aus_einstellung()
            _executor = ThreadPoolExecutor(max_workers=_groesse, thread_name_prefix="smtp-arbeiter")
        return _executor, _groesse


def hauptschleife_merken() -> None:
    """Muss auf der Schleife des Listeners aufgerufen werden, bevor Mails in Arbeiter gehen."""
    global _hauptschleife
    _hauptschleife = asyncio.get_running_loop()


def _lauf(coro_fabrik):
    global _belegt
    try:
        return asyncio.run(coro_fabrik())
    finally:
        with _sperre:
            _belegt -= 1


def starten(coro_fabrik):
    """Startet `coro_fabrik()` in einem Arbeiter. Liefert ein awaitbares Future oder None, wenn der Pool voll ist."""
    global _belegt, _hoechst, _abgelehnt
    executor, groesse = _pool()
    with _sperre:
        if _belegt >= groesse:
            _abgelehnt += 1
            return None
        _belegt += 1
        _hoechst = max(_hoechst, _belegt)
    try:
        # ContextVars des Aufrufers (Umleitung des Rückwegs, Bearbeiter des Webmails …) gelten im Arbeiter weiter:
        # Ohne die Kopie ginge z. B. `reinject.umleiten()` verloren und die Mail würde wirklich gesendet.
        kontext = contextvars.copy_context()
        return asyncio.wrap_future(executor.submit(kontext.run, _lauf, coro_fabrik))
    except Exception:
        with _sperre:
            _belegt -= 1
        raise


def hintergrund(coro):
    """Startet eine Hintergrundaufgabe auf der Schleife des Listeners.
    Aus einem Arbeiter: concurrent Future (cancel/done/add_done_callback wie bei einer Task)."""
    try:
        laufende = asyncio.get_running_loop()
    except RuntimeError:
        laufende = None
    if _hauptschleife is None or laufende is _hauptschleife:
        return asyncio.ensure_future(coro)
    return asyncio.run_coroutine_threadsafe(coro, _hauptschleife)


def zaehler() -> dict:
    with _sperre:
        return {"groesse": _groesse, "belegt": _belegt, "hoechst": _hoechst, "abgelehnt": _abgelehnt}


def zuruecksetzen_fuer_tests() -> None:
    global _executor, _belegt, _hoechst, _abgelehnt, _hauptschleife
    with _sperre:
        if _executor is not None:
            _executor.shutdown(wait=False)
        _executor = None
        _belegt = _hoechst = _abgelehnt = 0
        _hauptschleife = None
