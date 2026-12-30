"""Fehler und Zugriffe der Weboberfläche stehen in der Protokolldatei, aber nie ein Schlüssel aus einer Adresse."""
import logging
import re
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from fastapi import FastAPI

import log_manager
import main
import web_protokoll
from webui import deps

NAMEN = ("uvicorn", "uvicorn.error", "uvicorn.access")
LANG = "aB3" * 14


@pytest.fixture
def protokoll(monkeypatch, tmp_path):
    """Protokolldatei wie beim echten Start; danach ist jeder Logger wieder, wie er war."""
    ziele = [logging.getLogger(n) for n in NAMEN]
    vorher = [(z.handlers[:], z.propagate, z.filters[:], z.level) for z in ziele]
    wurzel = logging.getLogger()
    wurzel_vorher, stufe, live = wurzel.handlers[:], wurzel.level, deps._mem_handler.filters[:]
    for z in ziele:
        z.handlers[:], z.propagate, z.filters[:] = [], True, []
    monkeypatch.setattr(log_manager, "LOG_DIR", tmp_path)
    monkeypatch.setattr(logging.getLogger("httpx"), "disabled", True)             # der Abrufer in diesem Test schreibt selbst mit
    log_manager.setup()
    wurzel.setLevel(logging.INFO)
    if deps._mem_handler not in wurzel.handlers:
        wurzel.addHandler(deps._mem_handler)
    deps._LOG_BUFFER.clear()
    yield tmp_path / log_manager._LOG_FILENAME
    for h in set(wurzel.handlers) - set(wurzel_vorher) - {deps._mem_handler}:
        h.close()
    wurzel.handlers[:] = wurzel_vorher
    wurzel.setLevel(stufe)
    deps._mem_handler.filters[:] = live
    for z, (h, p, f, lvl) in zip(ziele, vorher):
        z.handlers[:], z.propagate, z.filters[:] = h, p, f
        z.setLevel(lvl)


def _bedienen(monkeypatch, pfade):
    """`main._run_webui` selbst starten, mit einer kleinen Anwendung und ohne Zertifikat."""
    app = FastAPI()

    @app.get("/kaputt")
    async def kaputt():
        raise ValueError("Grund des Fehlers")

    @app.get("/gut")
    async def gut():
        return {"ok": True}
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    da = []

    def run(app, **k):
        server = uvicorn.Server(uvicorn.Config(app, **{**k, "host": "127.0.0.1"}))
        da.append(server)
        server.run()
    monkeypatch.setattr(main, "fastapi_app", app)
    monkeypatch.setattr(main.config, "WEBUI_PORT", port)
    monkeypatch.setattr(main.config, "SMTP_TLS_CERT", "/gibt/es/nicht")
    monkeypatch.setattr(main.uvicorn, "run", run)
    faden = threading.Thread(target=main._run_webui, daemon=True)
    faden.start()
    ende = time.monotonic() + 10
    while not (da and da[0].started) and time.monotonic() < ende:
        time.sleep(0.02)
    try:
        for pfad in pfade:
            httpx.get(f"http://127.0.0.1:{port}{pfad}")
        with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
            s.sendall(b"\x00\x01kein HTTP\r\n\r\n")
            s.recv(200)
    finally:
        da[0].should_exit = True
        faden.join(10)


def test_fehler_einer_seite_steht_mit_grund_in_der_datei(protokoll, monkeypatch):
    _bedienen(monkeypatch, ["/kaputt", "/gut", "/health", f"/portal/{LANG}", f"/auth/callback?code={LANG}&state=x"])
    text, live = protokoll.read_text("utf-8"), "\n".join(deps._LOG_BUFFER)
    assert "Exception in ASGI application" in text and "ValueError: Grund des Fehlers" in text and "in kaputt" in text
    assert '"GET /kaputt HTTP/1.1" 500' in text and '"GET /gut HTTP/1.1" 200' in text and "Invalid HTTP request" in text
    assert "/health" not in text and LANG not in text and "state=x" not in text
    assert '"GET /portal/… HTTP/1.1" 404' in text and '"GET /auth/callback?… HTTP/1.1" 404' in text
    assert "Grund des Fehlers" in live and "/kaputt" in live and "/gut" not in live and LANG not in live
    assert text.count('"GET /kaputt ') == 1


def test_jede_adresse_mit_schluessel_wird_unkenntlich():
    from webui.app import app
    mit = sorted({p for p in app.openapi()["paths"] if "{token}" in p} | {r.path for r in app.routes if "{token}" in getattr(r, "path", "")})
    assert len(mit) >= 12, mit
    for muster in mit:
        pfad = re.sub(r"\{[a-z_]+\}", "kurz1", muster)                      # auch ein kurzer Schlüssel
        assert "kurz1" not in web_protokoll.ohne_geheimes(pfad), muster


@pytest.mark.parametrize("pfad, soll", [
    ("/settings/betrieb", "/settings/betrieb"), ("/", "/"), ("/wp-includes/wlwmanifest.xml", "/wp-includes/wlwmanifest.xml"),
    ("/api/protokoll?suche=max@firma.at", "/api/protokoll?…"), (f"/x/{LANG}/y", "/x/…/y"), (f"/portal/{LANG}?a=b", "/portal/…?…"),
    ("/api/smime/cert/download/max@firma.at/slot1", "/api/smime/cert/download/max@firma.at/slot1"),
])
def test_was_stehen_bleibt(pfad, soll):
    assert web_protokoll.ohne_geheimes(pfad) == soll
