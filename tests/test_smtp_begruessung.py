"""Die SMTP-Begrüßung der Listener nennt den Gateway-Namen, nicht Software und
Version und nicht die Container-ID.

Also nicht „220 <Container-ID> Python SMTP <Fassung>“ auf 25 und 587. Geprüft wird an
einem echten `_LenientController` auf einem freien Port.
"""
from __future__ import annotations

import socket

import pytest

import main


@pytest.fixture
def listener(monkeypatch):
    import settings_store
    werte = {"PUBLIC_HOSTNAME": "https://sig.firma.at/", "LE_DOMAIN": "", "SMTP_PROXY_QUELLEN": []}
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte.get(k))
    import smtp_relay
    monkeypatch.setattr(smtp_relay, "ist_relay_quelle", lambda ip: False)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    ctrl = main._LenientController(object(), hostname="127.0.0.1", port=port)
    ctrl.start()
    yield port, werte
    ctrl.stop()


def _gespraech(port: int) -> tuple[str, str]:
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        f = s.makefile("rb")
        gruss = f.readline().decode()
        s.sendall(b"EHLO exchange.test\r\n")
        ehlo = f.readline().decode()
        s.sendall(b"QUIT\r\n")
    return gruss.strip(), ehlo.strip()


def test_begruessung_mit_gateway_namen_ohne_software(listener):
    port, _ = listener
    gruss, ehlo = _gespraech(port)
    assert gruss == "220 sig.firma.at ESMTP"
    assert ehlo == "250-sig.firma.at"


def test_ohne_oeffentlichen_namen_die_zertifikatsdomain(listener):
    port, werte = listener
    werte["PUBLIC_HOSTNAME"] = ""
    werte["LE_DOMAIN"] = "gw.firma.at"
    gruss, _ = _gespraech(port)
    assert gruss == "220 gw.firma.at ESMTP"


def test_namensaenderung_wirkt_ohne_neustart(listener):
    port, werte = listener
    werte["PUBLIC_HOSTNAME"] = "neu.firma.at"
    gruss, _ = _gespraech(port)
    assert gruss == "220 neu.firma.at ESMTP"


def test_ohne_jeden_namen_keine_softwareangabe(listener):
    port, werte = listener
    werte["PUBLIC_HOSTNAME"] = ""
    gruss, _ = _gespraech(port)
    assert gruss.startswith("220 ") and gruss.endswith(" ESMTP")
    assert "Python" not in gruss and "1.4" not in gruss
