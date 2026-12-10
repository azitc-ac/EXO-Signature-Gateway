"""Der SMTP-Listener löst seinen Namen nie über socket.getfqdn() auf.

aiosmtpd ruft ohne `hostname` bei JEDER Verbindung socket.getfqdn() auf. Auf Hosts mit
langsamer Namensauflösung wartet dann der erste Client (hier: die Bereitschaftsprüfung
eines Test-Controllers, im Betrieb der Mailserver vor der Begrüßung). Das Produkt gibt
deshalb den Namen selbst mit: öffentlicher Hostname, Zertifikatsdomain, sonst der
Rechnername ohne Auflösung.
"""
from __future__ import annotations

import re
import socket
from pathlib import Path

import pytest

import main
import settings_store

TESTS = Path(__file__).resolve().parent


@pytest.fixture
def kein_getfqdn(monkeypatch):
    def verboten(*a, **k):
        raise AssertionError("socket.getfqdn() aufgerufen — Namensauflösung vor der Begrüßung")
    monkeypatch.setattr(socket, "getfqdn", verboten)


def _einstellungen(monkeypatch, **werte):
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, alt(k, d) if k not in werte else None))


def test_listener_ruft_getfqdn_nicht_auf(kein_getfqdn, monkeypatch):
    _einstellungen(monkeypatch, PUBLIC_HOSTNAME="", LE_DOMAIN="")
    smtp = main._LenientSMTP(object())
    assert smtp.hostname == socket.gethostname()


def test_konfigurierter_name_geht_vor(kein_getfqdn, monkeypatch):
    _einstellungen(monkeypatch, PUBLIC_HOSTNAME="https://sig.firma.example:8443/x", LE_DOMAIN="andere.example")
    assert main._LenientSMTP(object()).hostname == "sig.firma.example"


def test_zertifikatsdomain_als_zweite_wahl(kein_getfqdn, monkeypatch):
    _einstellungen(monkeypatch, PUBLIC_HOSTNAME="", LE_DOMAIN="mail.firma.example")
    assert main._LenientSMTP(object()).hostname == "mail.firma.example"


def test_ausdruecklicher_name_bleibt(kein_getfqdn):
    assert main._LenientSMTP(object(), hostname="feste.example").hostname == "feste.example"


# ── Test-Controller ──────────────────────────────────────────────────────────

def _controller_aufrufe():
    """Zeilen der Tests, die einen aiosmtpd-Controller bauen — ohne die Hilfe selbst,
    ohne dieses Prüfen und ohne `_LenientController` (setzt den Namen selbst)."""
    funde = []
    for pfad in sorted(TESTS.glob("*.py")):
        if pfad.name in ("smtp_helfer.py", Path(__file__).name):
            continue
        for nr, zeile in enumerate(pfad.read_text("utf-8").splitlines(), 1):
            code = zeile.split("#", 1)[0]
            if re.search(r"(?<![\w.])(?:\w+\.)?Controller\(", code) and "_LenientController(" not in code:
                funde.append((pfad.name, nr, code.strip()))
    return funde


def test_jeder_test_controller_geht_ueber_die_hilfe():
    nackt = [f for f in _controller_aufrufe() if "neuer_controller(" not in f[2]]
    assert not nackt, ("Controller ohne festen server_hostname (tests/smtp_helfer.neuer_controller):\n"
                       + "\n".join(f"  {n}:{z}: {c}" for n, z, c in nackt))


def test_jeder_test_client_nennt_seinen_namen():
    """smtplib.SMTP() ohne local_hostname ruft socket.getfqdn() — dieselbe Wartezeit auf der Client-Seite."""
    nackt = []
    for pfad in sorted(TESTS.glob("*.py")):
        if pfad.name in ("smtp_helfer.py", Path(__file__).name, "test_kein_blockieren_in_routen.py"):
            continue
        for nr, zeile in enumerate(pfad.read_text("utf-8").splitlines(), 1):
            code = zeile.split("#", 1)[0]
            if code.lstrip().startswith("class "):
                continue
            if re.search(r"(?:smtplib\.SMTP(?:_SSL)?|_MitVorspann)\(", code) and "local_hostname" not in code:
                nackt.append(f"{pfad.name}:{nr}: {code.strip()}")
    assert not nackt, "SMTP-Client ohne local_hostname:\n  " + "\n  ".join(nackt)


def test_die_hilfe_setzt_den_namen_und_laesst_einen_uebergebenen_gelten():
    from smtp_helfer import neuer_controller

    class Roh:
        def __init__(self, handler, **kw):
            self.kw = kw
    assert neuer_controller(Roh, object()).kw["server_hostname"] == "localhost"
    assert neuer_controller(Roh, object(), server_hostname="x.example").kw["server_hostname"] == "x.example"


def test_kennung_ohne_hostname_loest_keinen_namen_auf(kein_getfqdn, monkeypatch):
    import notbetrieb_echtheit
    _einstellungen(monkeypatch, PUBLIC_HOSTNAME="")
    assert notbetrieb_echtheit.kennung() == (socket.gethostname() or "gateway")


def test_selbstpruefung_gegen_den_eigenen_listener_nennt_ihren_namen():
    from hilfen import webui_quelltext
    quelle = webui_quelltext()
    i = quelle.index('smtplib.SMTP("127.0.0.1", config.SMTP_PORT')
    assert 'local_hostname="localhost"' in quelle[i:i + 160]


# ── EHLO-Name ausgehender Verbindungen ───────────────────────────────────────

@pytest.fixture
def frischer_ehlo(monkeypatch):
    import aussenadresse
    monkeypatch.setattr(aussenadresse, "_fallback_name", None)
    return aussenadresse


def test_ehlo_name_loest_hoechstens_einmal_auf(frischer_ehlo, monkeypatch):
    _einstellungen(monkeypatch, PUBLIC_HOSTNAME="")
    aufrufe = []
    monkeypatch.setattr(socket, "getfqdn", lambda *a: aufrufe.append(1) or "gw.firma.example")
    namen = {frischer_ehlo.ehlo_name() for _ in range(5)}
    assert namen == {"gw.firma.example"} and len(aufrufe) == 1


def test_ehlo_name_konfigurierter_hostname_ohne_aufloesung(frischer_ehlo, kein_getfqdn, monkeypatch):
    _einstellungen(monkeypatch, PUBLIC_HOSTNAME="sig.firma.example")
    assert frischer_ehlo.ehlo_name() == "sig.firma.example"


def test_ehlo_name_langsame_aufloesung_gibt_adressliteral(frischer_ehlo, monkeypatch):
    import threading
    _einstellungen(monkeypatch, PUBLIC_HOSTNAME="")
    frei = threading.Event()
    monkeypatch.setattr(frischer_ehlo, "FALLBACK_ZEITGRENZE", 0.2)
    monkeypatch.setattr(socket, "getfqdn", lambda *a: frei.wait(5) or "spaet.firma.example")
    monkeypatch.setattr(socket, "gethostbyname", lambda n: "10.99.0.7")
    try:
        assert frischer_ehlo.ehlo_name() == "[10.99.0.7]"
        assert frischer_ehlo.ehlo_name() == "[10.99.0.7]"          # gemerkt, kein zweiter Versuch
    finally:
        frei.set()


def test_ehlo_name_ohne_punkt_wird_adressliteral(frischer_ehlo, monkeypatch):
    _einstellungen(monkeypatch, PUBLIC_HOSTNAME="")
    monkeypatch.setattr(socket, "getfqdn", lambda *a: "a1b2c3d4")       # Container-Kennung
    monkeypatch.setattr(socket, "gethostbyname", lambda n: "10.99.0.8")
    assert frischer_ehlo.ehlo_name() == "[10.99.0.8]"


def test_ausgehende_verbindungen_uebergeben_nie_none():
    """`local_hostname=None` lässt smtplib bei jeder Verbindung getfqdn() rufen."""
    app = TESTS.parent / "app"
    schlecht = []
    for pfad in sorted(app.rglob("*.py")):
        for nr, zeile in enumerate(pfad.read_text("utf-8").splitlines(), 1):
            if "local_hostname=aussenadresse.ehlo_hostname()" in zeile.split("#", 1)[0]:
                schlecht.append(f"{pfad.relative_to(app)}:{nr}")
    assert not schlecht, "local_hostname=ehlo_hostname() kann None sein — aussenadresse.ehlo_name() nehmen:\n  " + "\n  ".join(schlecht)
