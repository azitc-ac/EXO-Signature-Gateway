"""TLS-Ausstellung als Hintergrundauftrag: Das Ergebnis hängt nicht am Browser.

Auf Mobilgeräten kann ein langer POST (DNS-01-Ausstellung, rund 27 s) nach
etwa 16 s abreißen, obwohl der Server ausstellt; die Antwort ginge verloren und
die Seite schickte den Betreiber in einen unnötigen zweiten Lauf. Deshalb
startet der POST nur den Auftrag (tls_auftrag.py), das Ergebnis liegt am Server
und ist über GET /api/setup/tls/auftrag abrufbar.

Geprüft:
  * über einen ECHTEN Socket: Der Client bricht nach 1 s ab, die Ausstellung
    dauert länger — danach liefert der Stand das Ergebnis der Probe,
  * Neustart mitten im Lauf, zweiter Start, Fehler der CA,
  * die Seite (in Node gespielt): Abriss der Startantwort, Abriss eines Takts,
    fachliche Ablehnung, Fehler, Anzeige des letzten Laufs beim Laden.
"""
from __future__ import annotations

import asyncio
import json
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import pytest

WURZEL = Path(__file__).parent.parent
SEITE = (WURZEL / "app/webui/templates/setup.html").read_text(encoding="utf-8")


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    import config
    import settings_store
    import tls_auftrag
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store.update({"DNS01_PROVIDER": "ionos", "LE_EMAIL": "it@example.com"})
    monkeypatch.setattr(tls_auftrag, "_aktiv", {})
    return tls_auftrag


_BASE = __import__('pathlib').Path(__file__).resolve().parent.parent / 'app/webui/templates/base.html'
_q = _BASE.read_text(encoding='utf-8')
_i = _q.index('function ortsdatum(iso)')
_j = _q.index('function ortsformat(')
_ORTSDATUM = ("const ZEITZONE = 'Europe/Berlin';\n" + _q[_j:_q.index('\n      }\n', _j) + 8]
              + "\n" + _q[_i:_q.index('\n}\n', _i) + 2]).replace('%', '%%')


def _probe(dauer_s: float):
    async def automatisch(namen, email, staging=False, **_):
        await asyncio.sleep(dauer_s)
        return {"hostnames": list(namen), "not_after": "2027-02-27T10:00:00+00:00",
                "staging": staging}
    return automatisch


# ── Echter Server, Client bricht ab ──────────────────────────────────────────

@pytest.fixture
def server(umgebung):
    uvicorn = pytest.importorskip("uvicorn")
    from fastapi import FastAPI
    from webui import app as wa                                  # noqa: F401  (Import-Reihenfolge)
    from webui.routen import setup as rs
    app = FastAPI()
    app.include_router(rs.router)
    app.dependency_overrides[rs._require_admin] = lambda: "testadmin"
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, lifespan="off",
                                        log_level="warning"))
    t = threading.Thread(target=srv.run, daemon=True)
    t.start()
    ende = time.monotonic() + 10
    while not srv.started and time.monotonic() < ende:
        time.sleep(0.02)
    assert srv.started
    yield port
    srv.should_exit = True
    t.join(timeout=10)


def _abbrechender_post(port: int, pfad: str, body: dict, nach_s: float = 1.0) -> bytes:
    """POST senden, höchstens `nach_s` auf eine Antwort warten, dann auflegen —
    wie ein mobiler Browser, der die Seite aussetzt."""
    daten = json.dumps(body).encode()
    kopf = (f"POST {pfad} HTTP/1.1\r\nHost: gw\r\nContent-Type: application/json\r\n"
            f"Content-Length: {len(daten)}\r\n\r\n").encode()
    s = socket.create_connection(("127.0.0.1", port))
    s.sendall(kopf + daten)
    s.settimeout(nach_s)
    try:
        antwort = s.recv(65536)
    except socket.timeout:
        antwort = b""
    s.close()
    return antwort


def _auftrag(port: int) -> tuple[int, dict]:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/setup/tls/auftrag",
                                    timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as exc:
        return exc.code, {}


def test_client_bricht_nach_1s_ab_stand_liefert_die_probe(server, monkeypatch):
    import tls_acme_dns
    monkeypatch.setattr(tls_acme_dns, "automatisch", _probe(2.0))
    antwort = _abbrechender_post(server, "/api/setup/tls/dns01/auto",
                                 {"domain": "gw.example.com", "staging": True})
    ende = time.monotonic() + 10
    while True:
        status, d = _auftrag(server)
        a = (d or {}).get("auftrag") or {}
        if a.get("zustand") not in (None, "laeuft") or time.monotonic() > ende:
            break
        time.sleep(0.1)
    assert status == 200, "Stand des Auftrags nicht abrufbar"
    assert a.get("zustand") == "fertig", a
    assert a["ergebnis"]["staging"] is True and a["ergebnis"]["hostnames"] == ["gw.example.com"]
    assert "Probe bestanden" in d["auftrag"]["detail"]
    # Und die Startantwort kam sofort, nicht erst nach der Ausstellung:
    assert antwort.startswith(b"HTTP/1.1 202"), antwort[:80]


# ── Lebenslauf eines Auftrags ────────────────────────────────────────────────

def _laufen(coro):
    return asyncio.run(coro)


def test_fertig_und_fehler_landen_im_stand(umgebung):
    tls_auftrag = umgebung

    async def ok():
        return {"hostnames": ["a"], "staging": True}

    async def kaputt():
        raise RuntimeError("urn:ietf:params:acme:error:dns — TXT nicht gefunden")

    async def zwei(arbeit):
        tls_auftrag.starten("dns01_auto", arbeit, staging=True)
        while tls_auftrag._aktiv:
            await asyncio.sleep(0.01)
        return tls_auftrag.stand()
    st = _laufen(zwei(ok))
    assert st["zustand"] == "fertig" and st["ergebnis"]["staging"] is True and st["beendet"]
    st = _laufen(zwei(kaputt))
    assert st["zustand"] == "fehler" and "TXT nicht gefunden" in st["fehler"]


def test_zweiter_start_waehrend_eines_laufs_abgelehnt(umgebung):
    tls_auftrag = umgebung

    async def lang():
        await asyncio.sleep(0.3)
        return {}

    async def ablauf():
        erster = tls_auftrag.starten("dns01_auto", lang)
        with pytest.raises(tls_auftrag.LaeuftSchon) as exc:
            tls_auftrag.starten("http01", lang)
        assert exc.value.stand["id"] == erster["id"]
        while tls_auftrag._aktiv:
            await asyncio.sleep(0.01)
    _laufen(ablauf())


def test_neustart_mitten_im_lauf_meldet_unterbrechung(umgebung):
    tls_auftrag = umgebung
    tls_auftrag._schreiben({"id": "abc", "art": "dns01_auto", "zustand": "laeuft",
                            "gestartet": "2026-11-29T15:40:46+00:00"})
    st = tls_auftrag.stand()                     # dieser Prozess führt „abc“ nicht aus
    assert st["zustand"] == "fehler" and "Neustart" in st["fehler"]
    assert tls_auftrag._lesen()["zustand"] == "fehler", "bleibt nicht ewig auf „läuft“"


def test_routen_starten_nur(umgebung, monkeypatch):
    """Alle Ausstellwege der Oberfläche (samt DNS-01 Schritt 1) gehen über _auftrag_starten —
    keiner wartet mehr selbst auf die CA."""
    import inspect
    from webui import app as wa
    from webui.routen import setup as rs
    for f in (rs.api_tls_dns01_auto, rs.api_tls_dns01_start, rs.api_tls_dns01_finish,
              wa.api_letsencrypt):
        quelle = inspect.getsource(f)
        assert "_auftrag_starten(" in quelle or "starten_antwort(" in quelle, f.__name__
        assert not re.search(r"await\s+(tls_acme_dns|asyncio\.to_thread\(le_certbot)",
                             quelle.split("def _arbeit")[0].split("def _erfolg")[0]), f.__name__


def test_finish_ohne_offene_bestellung_sofort_400(umgebung, monkeypatch):
    pytest.importorskip("starlette.testclient")
    from starlette.testclient import TestClient
    from fastapi import FastAPI
    from webui import app as wa                                  # noqa: F401
    from webui.routen import setup as rs
    import tls_acme_dns
    monkeypatch.setattr(tls_acme_dns, "pending", lambda: None)
    app = FastAPI()
    app.include_router(rs.router)
    app.dependency_overrides[rs._require_admin] = lambda: "testadmin"
    with TestClient(app) as c:
        r = c.post("/api/setup/tls/dns01/finish")
        assert r.status_code == 400 and "Schritt 1" in r.json()["error"]
        assert c.get("/api/setup/tls/auftrag").json()["auftrag"] is None


# ── Seite (Node) ─────────────────────────────────────────────────────────────

_NAMEN = ("dns01Auto", "dns01Start", "dns01RecordZeigen", "tlsAusstellen", "tlsAuftragFolgen", "tlsAuftragZeigen",
          "tlsLetzterAuftrag", "tlsAusgestellt", "tlsStandZeigen", "_tlsZeit")


def _funktionen() -> str:
    teile = []
    for name in _NAMEN:
        m = re.search(r"(?:async )?function %s\(.*?\n\}\n" % name, SEITE, re.S)
        assert m, name
        teile.append(m.group(0))
    for name in ("TLS_AUFTRAG_ZIEL", "TLS_AUFTRAG_TAKT_MS"):
        m = re.search(r"const %s = .*?;\n" % name, SEITE, re.S)
        assert m, name
        teile.append(m.group(0))
    return "\n".join(teile).replace("const TLS_AUFTRAG_TAKT_MS = 2000", "const TLS_AUFTRAG_TAKT_MS = 1")


def _spielen(start: dict | None, takte: list[dict], aufruf: str = "dns01Auto({})",
             ziel: str = "dns01-auto-result") -> dict:
    """`start` = Antwort des POST, `takte` = Antworten auf GET /api/setup/tls/auftrag
    der Reihe nach (die letzte wiederholt sich)."""
    if not shutil.which("node"):
        pytest.skip("node fehlt")
    js = """
const els = {};
function el(id){ return els[id] || (els[id] = {id, innerHTML:'', textContent:'', className:'',
                                               style:{}, hidden:true, checked:false}); }
const document = { getElementById: el };
function esc(s){ return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;'); }
const escAttr = esc;
""" + _ORTSDATUM + """
function errText(d){ return d.error || ''; }
function feldWert(){ return ''; }
function showAlert(e, art, html){ e.className = 'alert ' + art; e.innerHTML = html; }
function hideAlert(){}
async function dns01Speichern(){ return true; }
async function knopfAktion(btn, text, arbeit){ return arbeit(() => {}); }
const START = %s, TAKTE = %s;
let posts = 0, i = 0;
async function postJSON(){ posts++; return START; }
async function getJSON(url){
  if (url === '/api/setup/tls/stand') return {ok:true, neustart_noetig: false};
  const d = TAKTE[Math.min(i, TAKTE.length - 1)]; i++; return d;
}
%s
(async () => { await %s; console.log(JSON.stringify({
  art: el('%s').className, text: el('%s').innerHTML, posts, takte: i })); })();
""" % (json.dumps(start), json.dumps(takte), _funktionen(), aufruf, ziel, ziel)
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


_ALT = {"ok": True, "auftrag": {"id": "alt", "art": "dns01_auto", "zustand": "fertig",
                                "ergebnis": {"hostnames": ["gw.example.com"]}}}
_PROBE = {"ok": True, "auftrag": {"id": "neu", "art": "dns01_auto", "zustand": "fertig",
                                  "staging": True, "beendet": "2026-11-29T15:41:13+00:00",
                                  "ergebnis": {"hostnames": ["gw.example.com"], "staging": True,
                                               "not_after": "2026-12-01"}}}
_LAEUFT = {"ok": True, "auftrag": {"id": "neu", "art": "dns01_auto", "zustand": "laeuft"}}
_ABRISS = {"ok": False, "abrufFehler": True, "error": "Netzwerkfehler: TypeError: Load failed"}


def test_startantwort_abgerissen_probe_trotzdem_bestanden():
    aus = _spielen(_ABRISS, [_ALT, _LAEUFT, _LAEUFT, _PROBE])
    assert "success" in aus["art"] and "Probe bestanden" in aus["text"], aus
    assert "erneut" not in aus["text"] and "Fehler" not in aus["text"]


def test_startantwort_abgerissen_und_nichts_gestartet_sagt_das():
    aus = _spielen(_ABRISS, [_ALT])
    assert "error" in aus["art"] and "nicht beim Gateway angekommen" in aus["text"], aus


def test_abgerissener_takt_wird_wiederholt():
    aus = _spielen({"ok": True, "auftrag": {"id": "neu", "zustand": "laeuft"}},
                   [_ALT, _LAEUFT, _ABRISS, _ABRISS, _PROBE])
    assert "success" in aus["art"] and "Probe bestanden" in aus["text"], aus


def test_fachliche_ablehnung_ohne_abfragetakt():
    aus = _spielen({"ok": False, "http": 400, "error": "Kein DNS-Provider gewählt und gespeichert."},
                   [_ALT])
    assert "error" in aus["art"] and "Kein DNS-Provider" in aus["text"] and aus["takte"] == 1


def test_fehler_der_ca_erscheint():
    fehler = {"ok": True, "auftrag": {"id": "neu", "art": "dns01_auto", "zustand": "fehler",
                                      "fehler": "TXT-Record nicht gefunden"}}
    aus = _spielen({"ok": True, "auftrag": {"id": "neu", "zustand": "laeuft"}}, [_ALT, fehler])
    assert "error" in aus["art"] and "TXT-Record nicht gefunden" in aus["text"], aus


def test_laufender_auftrag_wird_uebernommen():
    """409: Es läuft schon einer — die Seite folgt ihm, statt „Fehler“ zu zeigen."""
    aus = _spielen({"ok": False, "http": 409, "error": "Es läuft bereits eine Ausstellung.",
                    "auftrag": {"id": "neu", "zustand": "laeuft"}}, [_ALT, _LAEUFT, _PROBE])
    assert "success" in aus["art"] and "Probe bestanden" in aus["text"], aus


def test_neuladen_zeigt_den_letzten_lauf():
    aus = _spielen(None, [_PROBE], aufruf="tlsLetzterAuftrag()")
    assert "success" in aus["art"] and "Letzter Lauf" in aus["text"], aus
    assert "Probe bestanden" in aus["text"] and aus["posts"] == 0


def test_schritt1_von_hand_abgerissen_record_erscheint_trotzdem():
    """DNS-01 von Hand, Schritt 1: Startantwort verloren — der TXT-Record kommt
    aus dem Auftragsstand, Schritt 2 wird freigegeben."""
    fertig = {"ok": True, "auftrag": {"id": "neu", "art": "dns01_start", "zustand": "fertig",
                                      "ergebnis": {"record_name": "_acme-challenge.gw.example.com",
                                                   "record_value": "abc123", "staging": True}}}
    aus = _spielen(_ABRISS, [_ALT, fertig], aufruf="dns01Start({})", ziel="dns01-record")
    assert "_acme-challenge.gw.example.com" in aus["text"] and "abc123" in aus["text"], aus
