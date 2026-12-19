"""Submission (587): TLS-Pflicht je Sende-Identität.

Zusagen:
  - Jede Identität verlangt TLS bei der Anmeldung, solange der Haken „TLS erforderlich“
    nicht ausdrücklich abgewählt ist; Bestand ohne das Feld gilt als „verlangt“.
  - Ohne TLS und mit Haken: Anmeldung abgewiesen (535), auch mit richtigem Kennwort.
  - Haken abgewählt: Anmeldung ohne TLS gelingt; die Sitzung trägt die TLS-Angabe.
  - Mit TLS gelingt die Anmeldung immer.
  - Der Listener selbst verlangt kein STARTTLS mehr — sonst käme eine Identität ohne TLS nie bis zur
    Anmeldung; ohne Anmeldung nimmt er trotzdem nichts an.
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import main
import sende_identitaeten as si
import settings_store


class _Sitzung:
    def __init__(self, tls: bool):
        self.peer = ("10.99.0.5", 40000)
        self.ssl = {"ssl_object": object()} if tls else None


@pytest.fixture
def ident(tmp_path, monkeypatch):
    monkeypatch.setattr(si, "PFAD", tmp_path / "sende_identitaeten.json")
    monkeypatch.setattr(si, "_cache", None)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: True if k == "SUBMISSION_ENABLED" else d)
    import login_drossel
    login_drossel._FEHLER.clear()
    rec = si.anlegen("Drucker", "drucker.eg", "geheim-genug-1", "firma.example")
    return rec


def _anmelden(tls: bool, passwort: str = "geheim-genug-1"):
    from aiosmtpd.smtp import LoginPassword
    return main._submission_authenticator(
        None, _Sitzung(tls), None, "LOGIN", LoginPassword(b"drucker.eg", passwort.encode()))


def _haken(rec, wert):
    assert si.aktualisieren(rec["id"], tls_erforderlich=wert)


def test_neue_identitaet_verlangt_tls(ident):
    assert ident["tls_erforderlich"] is True


def test_bestand_ohne_feld_gilt_als_erforderlich(ident):
    daten = json.loads(si.PFAD.read_text())
    for r in daten["identitaeten"]:
        assert "tls_erforderlich" in r          # neu angelegt trägt das Feld …
        del r["tls_erforderlich"]               # … der Bestand davor nicht
    si.PFAD.write_text(json.dumps(daten))
    si._cache = None
    assert si.liste()[0]["tls_erforderlich"] is True
    assert _anmelden(tls=False).success is False


def test_mit_haken_ohne_tls_abgewiesen_auch_mit_richtigem_kennwort(ident):
    assert _anmelden(tls=False).success is False


def test_mit_haken_mit_tls_angenommen_und_angabe_in_der_sitzung(ident):
    erg = _anmelden(tls=True)
    assert erg.success is True and erg.auth_data["tls"] is True
    assert erg.auth_data["login"] == "drucker.eg"


def test_haken_abgewaehlt_ohne_tls_angenommen_mit_angabe(ident):
    _haken(ident, False)
    erg = _anmelden(tls=False)
    assert erg.success is True
    assert erg.auth_data["tls"] is False


def test_haken_wieder_an_weist_ohne_tls_ab(ident):
    _haken(ident, False)
    _haken(ident, True)
    assert _anmelden(tls=False).success is False


def test_abweisung_ohne_tls_steht_im_ereignisprotokoll(ident):
    import anmelde_ereignisse
    vorher = anmelde_ereignisse._gesamt.get("587", 0)
    _anmelden(tls=False)
    assert anmelde_ereignisse._gesamt.get("587", 0) == vorher + 1
    assert "TLS" in anmelde_ereignisse.letzte(1)[0]["grund"]


def test_falsches_kennwort_bleibt_abgewiesen_mit_und_ohne_haken(ident):
    _haken(ident, False)
    assert _anmelden(tls=False, passwort="falsch-falsch").success is False


def test_listener_verlangt_kein_starttls_aber_anmeldung():
    quelle = Path(main.__file__).read_text(encoding="utf-8")
    block = quelle[quelle.index("sub_controller = _LenientController("):]
    block = block[:block.index("authenticator=_submission_authenticator")]
    assert "require_starttls=False" in block
    assert "auth_require_tls=False" in block
    assert "auth_required=True" in block
