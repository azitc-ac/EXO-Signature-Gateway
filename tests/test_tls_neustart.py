"""Neues TLS-Zertifikat: der Neustart-Bedarf hängt nicht an einer einzelnen Antwort.

Die DNS-01-Ausstellung kann auf dem Server durchlaufen (200, Zertifikat
abgelegt), während der Browser „Netzwerkfehler: Load failed“ zeigt — etwa wenn
Safari die Seite während der rund 16 s aussetzt. Der Betreiber sähe einen
Fehler, und das alte Zertifikat bliebe bis zum nächsten Neustart in Betrieb,
ohne dass es irgendwo steht.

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


_BASE = __import__('pathlib').Path(__file__).resolve().parent.parent / 'app/webui/templates/base.html'
_q = _BASE.read_text(encoding='utf-8')
_i = _q.index('function ortsdatum(iso)')
_j = _q.index('function ortsformat(')
_ORTSDATUM = ("const ZEITZONE = 'Europe/Berlin';\n" + _q[_j:_q.index('\n      }\n', _j) + 8]
              + "\n" + _q[_i:_q.index('\n}\n', _i) + 2]).replace('%', '%%')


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
# Die Ausstellwege selbst (DNS-01, HTTP-01) laufen seit v1.13.18 als
# Hintergrundauftrag — tests/test_tls_auftrag.py. Hier: Meldung nach der
# Ausstellung und der Rückgriff auf den Serverstand nach einem abgerissenen
# Abruf (PFX-Import).

_NAMEN = ("tlsAusgestellt", "tlsNachAbriss", "tlsStandZeigen")


def _funktionen() -> str:
    teile = []
    for name in _NAMEN:
        m = re.search(r"async function %s\(.*?\n\}\n" % name, SEITE, re.S)
        assert m, name
        teile.append(m.group(0))
    m = re.search(r"const TLS_NEUSTART_IN_MELDUNG = .*?;\n", SEITE, re.S)
    assert m, "TLS_NEUSTART_IN_MELDUNG"
    teile.append(m.group(0))
    return "\n".join(teile)


def _spielen(aufruf: str, stand_antwort: dict) -> dict:
    if not shutil.which("node"):
        pytest.skip("node fehlt")
    js = """
const els = {};
function el(id){ return els[id] || (els[id] = {id, innerHTML:'', textContent:'', className:'',
                                               style:{}, hidden:true, checked:false}); }
const document = { getElementById: el };
function esc(s){ return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;'); }
""" + _ORTSDATUM + """
function showAlert(e, art, html){ e.className = 'alert ' + art; e.innerHTML = html; }
const STAND = %s;
async function getJSON(url){ return url === '/api/setup/tls/stand' ? STAND : {ok:false}; }
%s
(async () => { const r = el('res'); const erg = await %s; console.log(JSON.stringify({
  erg, art: r.className, text: r.innerHTML,
  box: !el('tls-neustart').hidden, boxtext: el('tls-neustart-text').innerHTML })); })();
""" % (json.dumps(stand_antwort), _funktionen(), aufruf)
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


_DATEI = {"namen": ["gw.example.com"], "not_after": "2027-02-27T10:31:40+00:00"}
_ABRISS = json.dumps({"ok": False, "abrufFehler": True,
                      "error": "Netzwerkfehler: TypeError: Load failed"})


def test_abgerissene_antwort_aber_server_fertig_kein_fehler_und_knopf():
    aus = _spielen("tlsNachAbriss(r, %s)" % _ABRISS,
                   {"ok": True, "neustart_noetig": True, "datei": _DATEI})
    assert aus["erg"] is True and "error" not in aus["art"] and "Fehler" not in aus["text"], aus
    assert aus["box"] and "27.02.2027" in aus["boxtext"], "Neustart-Knopf sichtbar"


def test_abgerissene_antwort_und_nichts_ausgestellt_sagt_das():
    aus = _spielen("tlsNachAbriss(r, %s)" % _ABRISS,
                   {"ok": True, "neustart_noetig": False, "datei": _DATEI})
    assert "error" in aus["art"] and "unverändert" in aus["text"], aus
    assert not aus["box"]


def test_fachlicher_fehler_ist_kein_abriss():
    aus = _spielen("tlsNachAbriss(r, {ok:false, error:'Zone nicht gefunden'})",
                   {"ok": True, "neustart_noetig": False})
    assert aus["erg"] is False and aus["text"] == ""


def test_erfolg_zeigt_knopf_aus_dem_serverstand():
    aus = _spielen("tlsAusgestellt(r, {hostnames:['gw.example.com'], not_after:'2027-02-27'})",
                   {"ok": True, "neustart_noetig": True, "datei": _DATEI})
    assert "success" in aus["art"] and aus["box"]


def test_staging_probe_ohne_neustart():
    aus = _spielen("tlsAusgestellt(r, {staging:true, hostnames:['gw.example.com'], "
                   "not_after:'2026-12-01'})",
                   {"ok": True, "neustart_noetig": False, "datei": _DATEI})
    assert "success" in aus["art"] and "unverändert" in aus["text"], aus
    assert "Neustart erforderlich" not in aus["text"] and not aus["box"]


# Handy: Die Box #tls-neustart steht oben in der Karte, die Meldung unten
# am Abschnitt — außer Sicht. Der Knopf gehört deshalb IN die Meldung.

def test_erfolg_traegt_neustartknopf_in_der_meldung():
    aus = _spielen("tlsAusgestellt(r, {staging:false, hostnames:['gw.example.com'], "
                   "not_after:'2027-02-27'})",
                   {"ok": True, "neustart_noetig": True, "datei": _DATEI})
    assert "success" in aus["art"], aus
    assert "Jetzt neu starten" in aus["text"] and "tlsNeustart(this)" in aus["text"], aus
    assert "erst nach einem <strong>Neustart" in aus["text"], aus


def test_ohne_offenen_neustart_kein_knopf_in_der_meldung():
    aus = _spielen("tlsAusgestellt(r, {staging:false, hostnames:['gw.example.com'], "
                   "not_after:'2027-02-27'})",
                   {"ok": True, "neustart_noetig": False, "datei": _DATEI})
    assert "success" in aus["art"] and "Jetzt neu starten" not in aus["text"], aus


def test_pfx_import_meldung_traegt_knopf():
    aus = _spielen("tlsAusgestellt(r, {hostnames:['gw.example.com'], not_after:'2027-02-27', "
                   "warnung:'Name weicht ab'}, '', 'Importiert')",
                   {"ok": True, "neustart_noetig": True, "datei": _DATEI})
    assert aus["text"].startswith("Importiert") and "Name weicht ab" in aus["text"], aus
    assert "Jetzt neu starten" in aus["text"], aus
    m = re.search(r"async function importTlsPfx\(.*?\n\}\n", SEITE, re.S)
    assert m and "tlsAusgestellt(" in m.group(0), "PFX-Weg über die gemeinsame Meldung"


def test_abriss_mit_fertigem_server_traegt_knopf():
    aus = _spielen("tlsNachAbriss(r, %s)" % _ABRISS,
                   {"ok": True, "neustart_noetig": True, "datei": _DATEI})
    assert "Jetzt neu starten" in aus["text"], aus


def test_staging_meldung_ohne_knopf():
    aus = _spielen("tlsAusgestellt(r, {staging:true, hostnames:['gw.example.com'], "
                   "not_after:'2026-12-01'})",
                   {"ok": True, "neustart_noetig": True, "datei": _DATEI})
    assert "Jetzt neu starten" not in aus["text"], aus


def test_import_nennt_aussteller_und_ca_hinweis():
    """PFX einer internen CA: Aussteller und Hinweis zum Stammzertifikat stehen
    in der Erfolgsmeldung (vorher nur Name und Ablaufdatum)."""
    aus = _spielen("tlsAusgestellt(r, {staging:false, hostnames:['gw.example.com'], "
                   "not_after:'2027-02-27', aussteller:'Firma <Test>-CA', "
                   "ca_hinweis:'Verteile das Stammzertifikat <x>'}, '', 'Importiert')",
                   {"ok": True, "neustart_noetig": False, "datei": _DATEI})
    assert "Importiert (gw.example.com, Aussteller Firma &lt;Test>-CA" in aus["text"], aus
    assert "Verteile das Stammzertifikat &lt;x>" in aus["text"], aus
