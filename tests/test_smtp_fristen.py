"""Wartezeiten der SMTP-Rückwege: kurz bis zur Verbindung, lang auf die Antwort nach dem Datenende.

Eine zu kurze Frist nach dem Datenende macht aus einer angenommenen, nur langsam bestätigten Mail einen
„Zustellstatus unklar“ (Warteschlange, Eingriff des Betreibers). `smtp_senden.senden()` stellt die Frist
des Sockets um — das ist die EINE Stelle für alle Wege.
"""
import re
import socket
import smtplib
import threading
from pathlib import Path

import pytest

import smtp_senden

APP = Path(__file__).resolve().parent.parent / "app"
ROH = b"From: a@firma.example\r\nTo: b@firma.example\r\nSubject: x\r\n\r\nText\r\n"


class _Server:
    """Minimaler SMTP-Server: antwortet auf Befehle sofort, auf das Datenende erst nach `ende_verzug` s."""

    def __init__(self, ende_verzug):
        self.ende_verzug = ende_verzug
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._lauf, daemon=True).start()

    def _lauf(self):
        c, _ = self.sock.accept()
        f = c.makefile("rwb", buffering=0)
        f.write(b"220 test\r\n")
        daten = False
        while True:
            z = f.readline()
            if not z:
                break
            if daten:
                if z == b".\r\n":
                    import time
                    time.sleep(self.ende_verzug)
                    f.write(b"250 ok\r\n")
                    daten = False
                continue
            kopf = z[:4].upper()
            if kopf in (b"EHLO", b"HELO"):
                f.write(b"250 test\r\n")
            elif kopf == b"DATA":
                f.write(b"354 go\r\n")
                daten = True
            elif kopf == b"QUIT":
                f.write(b"221 bye\r\n")
                break
            else:
                f.write(b"250 ok\r\n")
        c.close()
        self.sock.close()


def test_antwort_nach_dem_datenende_darf_laenger_dauern_als_die_befehlsfrist(monkeypatch):
    monkeypatch.setattr(smtp_senden, "BEFEHL_WARTE_S", 0.4)
    monkeypatch.setattr(smtp_senden, "DATA_ENDE_WARTE_S", 5)
    srv = _Server(ende_verzug=1.2)                       # länger als die Befehlsfrist, kürzer als die Datenende-Frist
    with smtplib.SMTP("127.0.0.1", srv.port, timeout=2, local_hostname="client.test") as smtp:
        smtp.ehlo()
        assert smtp_senden.senden(smtp, "a@firma.example", ["b@firma.example"], ROH, weg="exchange_smtp") == {}


def test_zu_langsame_antwort_nach_dem_datenende_bleibt_unklar_ohne_erneuten_versuch(monkeypatch):
    monkeypatch.setattr(smtp_senden, "BEFEHL_WARTE_S", 0.4)
    monkeypatch.setattr(smtp_senden, "DATA_ENDE_WARTE_S", 0.6)
    srv = _Server(ende_verzug=2)
    with smtplib.SMTP("127.0.0.1", srv.port, timeout=2, local_hostname="client.test") as smtp:
        smtp.ehlo()
        with pytest.raises(smtp_senden.ZustellstatusUnklar):
            smtp_senden.senden(smtp, "a@firma.example", ["b@firma.example"], ROH, weg="exchange_smtp")


def test_aufrufer_kann_beide_fristen_vorgeben(monkeypatch):
    erg = []

    class _Sock:
        def settimeout(self, t): erg.append(t)

    class _Smtp:
        sock = _Sock()
        def getreply(self): return (354, b"go")
        def sendmail(self, von, rcpts, inhalt):
            self.getreply()
            return {}
    smtp_senden.senden(_Smtp(), "a@x.example", ["b@x.example"], ROH, befehl_s=7, daten_ende_s=9, weg="exchange_smtp")
    assert erg == [7, 9]
    erg.clear()
    smtp_senden.senden(_Smtp(), "a@x.example", ["b@x.example"], ROH, weg="exchange_smtp")
    assert erg == [smtp_senden.BEFEHL_WARTE_S, smtp_senden.DATA_ENDE_WARTE_S]


def test_fristen_liegen_zwischen_der_verbindungsfrist_und_der_annahmegrenze():
    """Befehle länger als die 30 s der Verbindung, Datenende deutlich länger — aber unter den 300 s, nach
    denen aiosmtpd die Verbindung des Absenders schließt (sonst ginge das „250“ an Exchange verloren)."""
    from aiosmtpd.smtp import SMTP
    import inspect
    grenze = inspect.signature(SMTP.__init__).parameters["timeout"].default
    assert 30 < smtp_senden.BEFEHL_WARTE_S < smtp_senden.DATA_ENDE_WARTE_S < grenze


# Jeder Weg, der Post per smtplib abliefert, geht über smtp_senden.senden — die Frist gilt damit überall.
WEGE = [
    ("reinject.py", "_send_smtp"), ("reinject.py", "_an_postfix"), ("reinject.py", "_relay_to_target"),
    ("smtp_submit.py", "deliver_outbound_as_sender"), ("smtp_submit.py", "deliver_inbound"),
    ("handler.py", "_ndr_zustellen"), ("acme_state.py", "_send_reply_direct_smtp"),
]


def _funktionstext(datei, name):
    text = (APP / datei).read_text(encoding="utf-8")
    m = re.search(rf"^(?:async )?def {name}\(.*?(?=^(?:async )?def |^class |\Z)", text, re.M | re.S)
    return m.group(0) if m else None


@pytest.mark.parametrize("datei,name", WEGE)
def test_jeder_weg_sendet_ueber_den_gemeinsamen_helfer(datei, name):
    text = _funktionstext(datei, name)
    if text is None:
        pytest.fail(f"{datei}:{name} nicht gefunden — Liste WEGE pflegen")
    assert "smtp_senden.senden(" in text and ".sendmail(" not in text, f"{datei}:{name}"
