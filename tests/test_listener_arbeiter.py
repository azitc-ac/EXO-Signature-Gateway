"""Der Listener nimmt mehrere Einlieferungen gleichzeitig an.

Die Bearbeitung einer Mail blockiert (synchrone Aufrufe an Graph und Exchange). Lief sie auf der Schleife des
Listeners, wartete jede Einlieferung auf alle davor: 20 gleichzeitige Verbindungen brauchten das Zwanzigfache
und liefen in den Zeitablauf des Absenders. Die Bearbeitung läuft deshalb in Arbeitern; ist der Pool voll,
wird sofort mit 451 abgelehnt.
"""
from __future__ import annotations

import smtplib
import socket
import threading
import time

import pytest

import handler
import main

DAUER = 3.0          # blockierende Bearbeitung je Mail (Sekunden)
CLIENT_TIMEOUT = 10  # Zeitablauf des Absenders


class _TestHandler(handler.SignatureHandler):
    """Echter handle_DATA-Weg, Bearbeitung ersetzt durch eine blockierende Wartezeit."""
    gleichzeitig = 0
    hoechst = 0
    _sperre = threading.Lock()

    async def handle_MAIL(self, server, session, envelope, address, mail_options):
        envelope.mail_from = address
        return "250 OK"

    async def handle_RCPT(self, server, session, envelope, address, rcpt_options):
        envelope.rcpt_tos.append(address)
        return "250 OK"

    async def _handle_DATA(self, server, session, envelope):
        cls = _TestHandler
        with cls._sperre:
            cls.gleichzeitig += 1
            cls.hoechst = max(cls.hoechst, cls.gleichzeitig)
        time.sleep(DAUER)
        with cls._sperre:
            cls.gleichzeitig -= 1
        return "250 OK"


@pytest.fixture
def listener(monkeypatch):
    import held_mails
    monkeypatch.setattr(held_mails, "voll_grund_gemerkt", lambda: None)
    _TestHandler.gleichzeitig = _TestHandler.hoechst = 0
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    ctrl = main._LenientController(_TestHandler(), hostname="127.0.0.1", port=port)
    ctrl.start()
    yield port
    ctrl.stop()


def _einliefern(port, i, ergebnisse):
    try:
        with smtplib.SMTP("127.0.0.1", port, timeout=CLIENT_TIMEOUT, local_hostname="absender.example") as c:
            c.sendmail(f"a{i}@firma.example", [f"b{i}@firma.example"],
                       f"Subject: t{i}\r\n\r\nText".encode())
        ergebnisse[i] = "250"
    except smtplib.SMTPResponseException as exc:
        ergebnisse[i] = str(exc.smtp_code)
    except Exception as exc:                                            # noqa: BLE001
        ergebnisse[i] = f"fehler:{type(exc).__name__}"


def test_zwanzig_gleichzeitige_einlieferungen_werden_gleichzeitig_bearbeitet(listener):
    n = 20
    ergebnisse = [None] * n
    start = time.monotonic()
    faeden = [threading.Thread(target=_einliefern, args=(listener, i, ergebnisse)) for i in range(n)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join(CLIENT_TIMEOUT + 5)
    dauer = time.monotonic() - start
    assert ergebnisse == ["250"] * n, ergebnisse
    assert dauer < DAUER * 3, f"{dauer:.1f} s für {n} Mails — seriell wären es {n * DAUER:.0f} s"
    assert _TestHandler.hoechst > 1


def test_voll_wird_sofort_mit_451_abgelehnt_und_gezaehlt(listener, monkeypatch):
    import arbeiter_pool
    import stats
    arbeiter_pool.zuruecksetzen_fuer_tests()
    import settings_store
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: 2 if k == "SMTP_ARBEITER" else echt(k, *a, **kw))
    vorher = stats.get().get("arbeiter_voll", 0)
    n = 6
    ergebnisse = [None] * n
    faeden = [threading.Thread(target=_einliefern, args=(listener, i, ergebnisse)) for i in range(n)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join(CLIENT_TIMEOUT + 5)
    assert sorted(ergebnisse) == ["250", "250", "451", "451", "451", "451"], ergebnisse
    assert stats.get().get("arbeiter_voll", 0) - vorher == 4
    assert arbeiter_pool.zaehler()["hoechst"] == 2
    arbeiter_pool.zuruecksetzen_fuer_tests()


def test_pool_groesse_ist_begrenzt(monkeypatch):
    import arbeiter_pool
    import settings_store
    for roh, soll in [(0, 32), ("x", 32), (-5, 1), (9999, 256), (8, 8), (None, 32)]:
        monkeypatch.setattr(settings_store, "get", lambda k, *a, _r=roh, **kw: _r)
        assert arbeiter_pool.groesse_aus_einstellung() == soll, roh


def test_hintergrundaufgabe_ueberlebt_das_ende_der_mail():
    """Aus einem Arbeiter gestartet läuft die Aufgabe auf der Schleife des Listeners weiter."""
    import asyncio
    import arbeiter_pool
    arbeiter_pool.zuruecksetzen_fuer_tests()
    fertig = threading.Event()
    schleifen = {}

    async def aufgabe():
        schleifen["aufgabe"] = asyncio.get_running_loop()
        await asyncio.sleep(0.3)
        fertig.set()

    async def haupt():
        arbeiter_pool.hauptschleife_merken()
        schleifen["haupt"] = asyncio.get_running_loop()

        async def mail():
            arbeiter_pool.hintergrund(aufgabe())         # Mail endet sofort

        await arbeiter_pool.starten(mail)
        await asyncio.sleep(1)

    asyncio.run(haupt())
    assert fertig.is_set()
    assert schleifen["aufgabe"] is schleifen["haupt"]
    arbeiter_pool.zuruecksetzen_fuer_tests()


def test_contextvars_des_aufrufers_gelten_im_arbeiter():
    """`reinject.umleiten()` ist eine ContextVar: ginge sie im Arbeiter verloren, würde eine umgeleitete Mail
    (Webmail, Vorschau) wirklich gesendet."""
    import asyncio
    import contextvars
    import arbeiter_pool
    arbeiter_pool.zuruecksetzen_fuer_tests()
    var = contextvars.ContextVar("test_var", default="vorgabe")

    async def haupt():
        var.set("gesetzt")

        async def mail():
            return var.get()
        return await arbeiter_pool.starten(mail)
    assert asyncio.run(haupt()) == "gesetzt"
    arbeiter_pool.zuruecksetzen_fuer_tests()
