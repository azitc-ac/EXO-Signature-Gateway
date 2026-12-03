"""http:// am HTTPS-Port der Weboberfläche bekommt eine Weiterleitung.

Vorher (Raspi, 03.12.2026): `curl http://<gateway>:9443/` → leere Antwort
(exit 52) — ein Lesezeichen aus der Zeit vor dem Zertifikat sah aus wie ein
ausgefallener Dienst. Gemessen an einem echten uvicorn-Server mit der Weiche
aus `web_listener.konfiguration`, genau wie `main._run_webui` ihn startet.
"""
from __future__ import annotations

import datetime
import http.client
import socket
import ssl
import threading
import time

import pytest
import uvicorn

import web_listener


def _zertifikat(tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(1)
            .not_valid_before(jetzt - datetime.timedelta(days=1))
            .not_valid_after(jetzt + datetime.timedelta(days=1))
            .sign(key, hashes.SHA256()))
    (tmp_path / "c.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (tmp_path / "k.pem").write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()))
    return str(tmp_path / "c.pem"), str(tmp_path / "k.pem")


async def _echo(scope, receive, send):
    if scope["type"] != "http":
        return
    text = f'{scope["scheme"]} {scope["client"][0]} {scope["path"]}'.encode()
    await send({"type": "http.response.start", "status": 200,
                "headers": [(b"content-type", b"text/plain")]})
    await send({"type": "http.response.body", "body": text})


@pytest.fixture
def server(tmp_path):
    cert, key = _zertifikat(tmp_path)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cfg = web_listener.konfiguration(_echo, "127.0.0.1", port, cert, key,
                                     log_level="warning", lifespan="off")
    srv = uvicorn.Server(cfg)
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    assert srv.started
    yield port
    srv.should_exit = True
    t.join(5)


def _https(port, pfad="/"):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    c = http.client.HTTPSConnection("127.0.0.1", port, context=ctx, timeout=5)
    c.request("GET", pfad)
    try:
        r = c.getresponse()
        return r.status, r.read().decode()
    finally:
        c.close()


def test_http_am_https_port_wird_weitergeleitet(server):
    c = http.client.HTTPConnection("127.0.0.1", server, timeout=5)
    c.request("GET", "/settings?x=1", headers={"Host": f"gw.firma.at:{server}"})
    r = c.getresponse()
    c.close()
    assert r.status == 301
    assert r.getheader("Location") == f"https://gw.firma.at:{server}/settings?x=1"


def test_https_laeuft_weiter_mit_schema_und_absender(server):
    assert _https(server, "/setup") == (200, "https 127.0.0.1 /setup")


def test_abgebrochene_verbindungen_stoeren_nicht(server):
    for _ in range(3):
        socket.create_connection(("127.0.0.1", server), timeout=2).close()
    with socket.create_connection(("127.0.0.1", server), timeout=2) as s:
        s.sendall(b"\x16\x03\x01\x00\x05kaputt")            # TLS-Anfang, dann Müll
    assert _https(server)[0] == 200


@pytest.mark.parametrize("host, pfad, erwartet", [
    ("gw.firma.at:9443", "/a?b=1", "https://gw.firma.at:9443/a?b=1"),
    ("[2001:db8::1]:9443", "/", "https://[2001:db8::1]:9443/"),
    ("böse.at\x00", "/", "https://10.99.0.5:9443/"),             # kein Hostname → Ersatz
    ("gw.firma.at", "//fremd.example/x", "https://gw.firma.at/"),  # kein fremdes Ziel
    ("", "/x", "https://10.99.0.5:9443/x"),
])
def test_weiterleitung_ziel(host, pfad, erwartet):
    anfrage = f"GET {pfad} HTTP/1.1\r\nHost: {host}\r\n\r\n".encode("latin-1", "replace")
    antwort = web_listener.weiterleitung(anfrage, "10.99.0.5:9443").decode()
    assert f"\r\nLocation: {erwartet}\r\n" in antwort
    assert antwort.startswith("HTTP/1.1 301 ")


def test_viele_https_anfragen_jede_mit_absender(server):
    """Die Anfrage folgt bei TLS 1.3 direkt dem Handshake. Ohne Puffer bis zur
    Übergabe kam sie gelegentlich vor `connection_made` der echten Instanz an —
    ohne Transport und Absender (scope["client"] None → 500 oder Abbruch)."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as pool:
        ergebnisse = list(pool.map(lambda i: _https(server, f"/p{i}"), range(60)))
    assert ergebnisse == [(200, f"https 127.0.0.1 /p{i}") for i in range(60)]
