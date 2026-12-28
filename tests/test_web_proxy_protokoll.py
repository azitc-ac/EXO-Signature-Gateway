"""PROXY-Protokoll (v1/v2) vor TLS an der Weboberfläche — nur von eingetragenen Proxys.

Eine Weiche, die TCP durchreicht, stellt der Verbindung einen PROXY-Vorspann voran. Gilt er von einer fremden Quelle,
könnte sich jeder eine beliebige Absenderadresse geben (und Sperren und Begrenzungen umgehen); deshalb wird er nur von
Adressen aus WEBUI_VERTRAUTE_PROXYS gelesen. Geprüft an einem echten uvicorn-Server mit der Weiche aus
web_listener.konfiguration, wie in test_web_http_weiterleitung."""
from __future__ import annotations

import socket
import ssl
import threading
import time

import pytest
import uvicorn

import settings_store
import web_listener
import web_proxys
from test_web_http_weiterleitung import _echo, _zertifikat

V1 = b"PROXY TCP4 203.0.113.9 10.0.0.1 40000 443\r\n"
V2 = (web_proxys._V2_KENNUNG + bytes([0x21, 0x11, 0, 12]) + socket.inet_aton("203.0.113.9")
      + socket.inet_aton("10.0.0.1") + (40000).to_bytes(2, "big") + (443).to_bytes(2, "big"))


@pytest.fixture
def server(tmp_path, monkeypatch):
    vertraut = {"liste": ["127.0.0.1"]}
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: vertraut["liste"] if k == web_proxys.SCHLUESSEL else echt(k, d))
    cert, key = _zertifikat(tmp_path)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cfg = web_listener.konfiguration(_echo, "127.0.0.1", port, cert, key, log_level="warning", lifespan="off")
    srv = uvicorn.Server(cfg)
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    for _ in range(100):
        if srv.started:
            break
        time.sleep(0.05)
    assert srv.started
    yield port, vertraut
    srv.should_exit = True
    t.join(5)


def _geschlossen(s) -> bool:
    """Die Gegenseite hat die Verbindung beendet (Ende oder Rücksetzen — ungelesene Daten lösen Letzteres aus)."""
    try:
        return s.recv(100) == b""
    except ConnectionResetError:
        return True


def _anfrage(port, vorspann: bytes | list[bytes] = b"", tls=True, warten=5, kopf: bytes = b""):
    """Verbindung öffnen, Vorspann senden (Liste = in Stücken, mit Pause), dann GET / — Antworttext oder rohe Bytes."""
    s = socket.create_connection(("127.0.0.1", port), timeout=warten)
    teile = vorspann if isinstance(vorspann, list) else [vorspann]
    for i, t in enumerate(teile):
        if t:
            s.sendall(t)
        if i < len(teile) - 1:
            time.sleep(0.2)
    try:
        if not tls:
            s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
            return s.recv(4096)
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        with ctx.wrap_socket(s, server_hostname="localhost") as ts:
            ts.sendall(b"GET /x HTTP/1.1\r\nHost: localhost\r\n" + kopf + b"Connection: close\r\n\r\n")
            roh = b""
            while True:
                d = ts.recv(4096)
                if not d:
                    break
                roh += d
            import re
            m = re.search(r"https \S+ /x", roh.decode())
            return m.group(0) if m else roh.decode()
    finally:
        s.close()


def test_v1_vorspann_vom_vertrauten_proxy_liefert_die_echte_adresse(server):
    port, _ = server
    assert _anfrage(port, V1) == "https 203.0.113.9 /x"


def test_v2_vorspann_ebenso(server):
    port, _ = server
    assert _anfrage(port, V2) == "https 203.0.113.9 /x"


def test_ipv6_ursprung(server):
    port, _ = server
    v = b"PROXY TCP6 2001:db8::7 2001:db8::1 40000 443\r\n"
    assert _anfrage(port, v) == "https 2001:db8::7 /x"


def test_gegenprobe_fremde_quelle_kann_keine_adresse_vortaeuschen(server):
    """Dieselben Bytes von einer Quelle, die nicht in der Liste steht: kein Vorspann, keine fremde Adresse."""
    port, vertraut = server
    vertraut["liste"] = ["192.0.2.77"]
    antwort = _anfrage(port, V1, tls=False)
    assert antwort.startswith(b"HTTP/1.1 301") and b"203.0.113.9" not in antwort


def test_vertrauter_proxy_ohne_vorspann_laeuft_wie_bisher(server):
    port, _ = server
    assert _anfrage(port) == "https 127.0.0.1 /x"


def test_vorspann_in_stuecken_wird_abgewartet(server):
    port, _ = server
    assert _anfrage(port, [V1[:10], V1[10:]]) == "https 203.0.113.9 /x"
    assert _anfrage(port, [V2[:5], V2[5:20], V2[20:]]) == "https 203.0.113.9 /x"


def test_kaputter_vorspann_schliesst_die_verbindung(server):
    port, _ = server
    s = socket.create_connection(("127.0.0.1", port), timeout=3)
    s.sendall(b"PROXY TCP4 kein-ip 10.0.0.1 1 2\r\n")
    assert _geschlossen(s)
    s.close()


def test_halber_vorspann_haelt_nicht_ewig(server, monkeypatch):
    port, _ = server
    monkeypatch.setattr(web_listener, "_WARTEN_S", 1)
    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    s.sendall(V1[:15])
    t0 = time.monotonic()
    assert _geschlossen(s)
    assert time.monotonic() - t0 < 4
    s.close()


@pytest.mark.parametrize("daten, zustand", [
    (b"\x16\x03\x01\x02", "kein"), (b"GET / HTTP/1.1", "kein"), (b"P", "mehr"), (b"PROXY TCP4 1.2.3.4", "mehr"),
    (V1, "ok"), (V2, "ok"), (V2[:12], "mehr"), (V2[:20], "mehr"), (b"PROXY UNKNOWN\r\n", "ok"),
    (web_proxys._V2_KENNUNG + bytes([0x20, 0, 0, 0]), "ok"),               # LOCAL: Zustandsprüfung
])
def test_vorspann_erkennung(daten, zustand):
    assert web_proxys.proxy_kopf(daten)[0] == zustand


@pytest.mark.parametrize("daten", [
    b"PROXY TCP4 1.2.3.4 5.6.7.8 70000 443\r\n", b"PROXY TCP4 2001:db8::1 1.2.3.4 1 2\r\n",
    b"PROXY QUIC 1 2 3 4\r\n", b"PROXY " + b"x" * 120,
    web_proxys._V2_KENNUNG + bytes([0x31, 0x11, 0, 12]),                    # Version 3
    web_proxys._V2_KENNUNG + bytes([0x21, 0x11, 0xff, 0xff]),               # Nutzlast zu groß
])
def test_fehlerhafter_vorspann_wird_abgelehnt(daten):
    with pytest.raises(ValueError):
        web_proxys.proxy_kopf(daten)


def test_vorspannlaenge_wird_genau_verbraucht():
    zustand, laenge, _ = web_proxys.proxy_kopf(V1 + b"\x16\x03\x01")
    assert (zustand, laenge) == ("ok", len(V1))
    assert web_proxys.proxy_kopf(V2 + b"\x16")[1] == len(V2)


def test_gegenprobe_fremde_quelle_mit_tls_nach_dem_vorspann_kommt_nicht_durch(server):
    """Ohne Eintrag gilt der Vorspann nicht: Der Server liest die Bytes als Klartext und wartet vergeblich auf ein
    Anfrageende — ein TLS-Aufbau dahinter gelingt nicht, und es erscheint nie eine vorgetäuschte Adresse."""
    port, vertraut = server
    vertraut["liste"] = ["192.0.2.77"]
    with pytest.raises(OSError):
        _anfrage(port, V1, warten=2)


@pytest.mark.parametrize("kopf", [bytes([0x21, 0x00, 0, 0]), bytes([0x21, 0x31, 0, 0]), bytes([0x20, 0x11, 0, 0])])
def test_vorspann_ohne_tcp_adresse_liefert_keine(kopf):
    """UNSPEC, UNIX-Socket, LOCAL: verbraucht, aber ohne Ursprungsadresse (die Sitzung bleibt unter der des Proxys)."""
    zustand, laenge, adresse = web_proxys.proxy_kopf(web_proxys._V2_KENNUNG + kopf)
    assert (zustand, laenge, adresse) == ("ok", 16, None)


def test_selbst_gesetztes_forwarded_for_ueberstimmt_den_vorspann_nicht(server):
    """Die Weiche reicht den verschlüsselten Strom durch, der Kopf darin stammt also vom Anrufer. Mit Vorspann ist die Gegenstelle
    der Anrufer selbst, kein eingetragener Proxy, und sein Kopf gilt nicht. Ohne Vorspann gälte er: Beides muss zusammen stehen."""
    port, _ = server
    kopf = b"X-Forwarded-For: 198.51.100.66\r\n"
    assert _anfrage(port, V1, kopf=kopf) == "https 203.0.113.9 /x"
    assert _anfrage(port, V2, kopf=kopf) == "https 203.0.113.9 /x"
    assert _anfrage(port, kopf=kopf) == "https 198.51.100.66 /x"
