"""Neues TLS-Zertifikat: der Neustart-Bedarf hängt nicht an einer einzelnen Antwort.

Anlass: Die DNS-01-Ausstellung lief auf dem Server durch (200, Zertifikat
abgelegt), der Browser zeigte aber „Netzwerkfehler: Load failed“. Safari hatte
die Seite während der rund 16 s ausgesetzt, die Antwort kam nie an. Der Betreiber
sah einen Fehler, und das alte Zertifikat blieb bis zum nächsten Neustart in
Betrieb, ohne dass es irgendwo stand.

Geprüft:
  * tls_stand vergleicht die Datei mit dem beim Start geladenen Zertifikat,
  * Abnahme und Aufgabe melden den offenen Neustart aus DERSELBEN Funktion,
  * die Seite fragt nach einem abgerissenen Abruf den Server, statt „Fehler“ zu
    zeigen, und bietet den Neustart-Knopf an (in Node gespielt).
"""
from __future__ import annotations

import datetime as _dt
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

WURZEL = Path(__file__).parent.parent
SEITE = (WURZEL / "app/webui/templates/setup.html").read_text(encoding="utf-8")


def _zert(name="gw.example.com", aussteller="Let's Encrypt") -> bytes:
    key = ec.generate_private_key(ec.SECP256R1())
    jetzt = _dt.datetime.now(_dt.timezone.utc)
    c = (x509.CertificateBuilder()
         .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]))
         .issuer_name(x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, aussteller),
                                 x509.NameAttribute(NameOID.COMMON_NAME, "R99")]))
         .public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(jetzt - _dt.timedelta(days=1))
         .not_valid_after(jetzt + _dt.timedelta(days=90))
         .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), False)
         .sign(key, hashes.SHA256()))
    return c.public_bytes(serialization.Encoding.PEM)


@pytest.fixture
def stand(tmp_path, monkeypatch):
    import config
    import tls_stand
    cert = tmp_path / "cert.pem"
    monkeypatch.setattr(config, "SMTP_TLS_CERT", str(cert))
    monkeypatch.setattr(tls_stand, "_geladen", None)
    return tls_stand, cert


# ── tls_stand ────────────────────────────────────────────────────────────────

def test_neues_zertifikat_nach_dem_start_braucht_neustart(stand):
    tls_stand, cert = stand
    cert.write_bytes(_zert())
    tls_stand.merken_beim_start(True)
    assert tls_stand.stand()["neustart_noetig"] is False, "gerade gestartet: nichts offen"
    cert.write_bytes(_zert())                       # Ausstellung überschreibt die Datei
    st = tls_stand.stand()
    assert st["neustart_noetig"] is True
    assert st["datei"]["namen"] == ["gw.example.com"] and st["datei"]["not_after"]
    tls_stand.merken_beim_start(True)               # Neustart lädt das neue
    assert tls_stand.stand()["neustart_noetig"] is False


def test_ohne_tls_gestartet_und_jetzt_zertifikat_da(stand):
    tls_stand, cert = stand
    tls_stand.merken_beim_start(False)
    cert.write_bytes(_zert())
    assert tls_stand.stand()["neustart_noetig"] is True


def test_unbekannter_startstand_behauptet_nichts(stand):
    tls_stand, cert = stand
    cert.write_bytes(_zert())
    assert tls_stand.stand()["neustart_noetig"] is False


def test_staging_aussteller_erkannt(stand):
    tls_stand, cert = stand
    cert.write_bytes(_zert(aussteller="(STAGING) Let's Encrypt"))
    assert tls_stand.stand()["datei"]["staging"] is True


def test_main_merkt_den_stand_vor_dem_start_der_oberflaeche():
    quelle = (WURZEL / "app/main.py").read_text(encoding="utf-8")
    m = re.search(r"def _run_webui\(\).*?uvicorn\.run\(", quelle, re.S)
    assert m and "tls_stand.merken_beim_start(" in m.group(0)


# ── Abnahme und Aufgabe aus derselben Funktion ───────────────────────────────

def test_abnahme_und_aufgabe_melden_offenen_neustart(stand):
    import abnahme
    import aufgaben
    tls_stand, cert = stand
    cert.write_bytes(_zert())
    tls_stand.merken_beim_start(True)
    assert abnahme._tls_neustart()["zustand"] == abnahme.OK
    cert.write_bytes(_zert())
    punkt = abnahme._tls_neustart()
    assert punkt["zustand"] == abnahme.OFFEN and "gw.example.com" in punkt["befund"]
    assert abnahme._tls_neustart in abnahme.PRUEFUNGEN
    a = next(a for a in aufgaben.AUFGABEN if a.kennung == "tls-neustart")
    assert a.pruefung is abnahme._tls_neustart and a.link == "/setup#step-le"


# ── Seite (Node) ─────────────────────────────────────────────────────────────

_NAMEN = ("dns01Auto", "tlsAusgestellt", "tlsNachAbriss", "tlsStandZeigen")


def _funktionen() -> str:
    teile = []
    for name in _NAMEN:
        m = re.search(r"async function %s\(.*?\n\}\n" % name, SEITE, re.S)
        if m:
            teile.append(m.group(0))
    assert teile and "dns01Auto" in teile[0]
    return "\n".join(teile)


def _spielen(auto: dict, stand_antwort: dict) -> dict:
    if not shutil.which("node"):
        pytest.skip("node fehlt")
    js = """
const els = {};
function el(id){ return els[id] || (els[id] = {id, innerHTML:'', textContent:'', className:'',
                                               style:{}, hidden:true, checked:false}); }
const document = { getElementById: el };
function esc(s){ return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;'); }
function errText(d){ return d.error || ''; }
function feldWert(){ return ''; }
function showAlert(e, art, html){ e.className = 'alert ' + art; e.innerHTML = html; }
function hideAlert(){}
async function dns01Speichern(){ return true; }
async function knopfAktion(btn, text, arbeit){ return arbeit(); }
const AUTO = %s, STAND = %s;
async function postJSON(){ return AUTO; }
async function getJSON(url){ return url === '/api/setup/tls/stand' ? STAND : {ok:false}; }
%s
dns01Auto({}).then(() => console.log(JSON.stringify({
  art: el('dns01-auto-result').className, text: el('dns01-auto-result').innerHTML,
  box: !el('tls-neustart').hidden, boxtext: el('tls-neustart-text').innerHTML })));
""" % (json.dumps(auto), json.dumps(stand_antwort), _funktionen())
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


_DATEI = {"namen": ["gw.example.com"], "not_after": "2027-02-27T10:31:40+00:00"}


def test_abgerissene_antwort_aber_server_fertig_kein_fehler_und_knopf():
    aus = _spielen({"ok": False, "abrufFehler": True,
                    "error": "Netzwerkfehler: TypeError: Load failed"},
                   {"ok": True, "neustart_noetig": True, "datei": _DATEI})
    assert "error" not in aus["art"] and "Fehler" not in aus["text"], aus
    assert aus["box"] and "2027-02-27" in aus["boxtext"], "Neustart-Knopf sichtbar"


def test_abgerissene_antwort_und_nichts_ausgestellt_sagt_das():
    aus = _spielen({"ok": False, "abrufFehler": True, "error": "Load failed"},
                   {"ok": True, "neustart_noetig": False, "datei": _DATEI})
    assert "error" in aus["art"] and "unverändert" in aus["text"], aus
    assert not aus["box"]


def test_fachlicher_fehler_bleibt_fehler():
    aus = _spielen({"ok": False, "error": "Zone nicht gefunden"},
                   {"ok": True, "neustart_noetig": False})
    assert "error" in aus["art"] and "Zone nicht gefunden" in aus["text"]


def test_erfolg_zeigt_knopf_aus_dem_serverstand():
    aus = _spielen({"ok": True, "hostnames": ["gw.example.com"], "not_after": "2027-02-27"},
                   {"ok": True, "neustart_noetig": True, "datei": _DATEI})
    assert "success" in aus["art"] and aus["box"]


def test_staging_probe_ohne_neustart():
    aus = _spielen({"ok": True, "staging": True, "hostnames": ["gw.example.com"],
                    "not_after": "2026-12-01"},
                   {"ok": True, "neustart_noetig": False, "datei": _DATEI})
    assert "success" in aus["art"] and "unverändert" in aus["text"], aus
    assert "Neustart erforderlich" not in aus["text"] and not aus["box"]
