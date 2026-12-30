"""Zertifikats-Rückmeldung des Verfassen-Add-ins: nur mit Token, nur Zustände, begrenzt."""
import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import addin_zertifikate as az
import settings_store
import smime_store
from webui.routen import addin_verfassen as av
from test_addin_verfassen import _Req, _token, umgebung  # noqa: F401  (Fixture + Hilfen wiederverwendet)


class _Anfrage(_Req):
    def __init__(self, auth=None, empfaenger="", **mehr):
        super().__init__(auth)
        self.query_params = {"empfaenger": empfaenger, **mehr}


@pytest.fixture
def zert(umgebung, monkeypatch):                        # noqa: F811
    umgebung["MAILBOX_CONFIG"] = {"erika@firma-test.example": {"sig": True, "smime": True, "template": "default"}}
    az._aufrufe.clear()
    zustaende = {"intern@firma-test.example": "intern", "da@x.example": "da",
                 "alt@x.example": "abgelaufen"}
    monkeypatch.setattr(smime_store, "hat_eigenes_zertifikat", lambda a: a == "intern@firma-test.example")
    monkeypatch.setattr(smime_store, "verschluesselungs_cert_path",
                        lambda a: Path(a) if zustaende.get(a) in ("da", "abgelaufen") else None)
    vorbei = datetime.now(timezone.utc) - timedelta(days=1)
    monkeypatch.setattr(smime_store, "_ablauf_von",
                        lambda p: vorbei if str(p) == "alt@x.example" else datetime.now(timezone.utc) + timedelta(days=90))
    return umgebung


def _abruf(auth, empfaenger, **mehr):
    r = asyncio.run(av.verfassen_zertifikate(_Anfrage(auth, empfaenger, **mehr)))
    return r.status_code, json.loads(r.body)


def test_ohne_token_401(zert):
    assert _abruf(None, "da@x.example")[0] == 401
    assert _abruf("Bearer kaputt", "da@x.example")[0] == 401


def test_vier_zustaende(zert):
    code, d = _abruf("Bearer " + _token(), "da@x.example,alt@x.example,neu@x.example,intern@firma-test.example")
    assert code == 200
    assert d["status"] == {"da@x.example": "da", "alt@x.example": "abgelaufen",
                           "neu@x.example": "fehlt", "intern@firma-test.example": "intern"}


def test_antwort_enthaelt_nur_zustaende_keine_zertifikatsdetails(zert):
    _, d = _abruf("Bearer " + _token(), "da@x.example,alt@x.example")
    assert set(d) == {"status", "portal", "trigger"}
    assert set(d["status"].values()) <= set(az.ZUSTAENDE)
    assert "BEGIN" not in json.dumps(d) and "serial" not in json.dumps(d).lower()


def test_regel_zaehlt_fuer_den_absender_der_mail_nicht_fuer_den_angemeldeten(zert):
    zert["SMIME_AUTO_RULES"] = [{"action": "encrypt", "sender": "erika@firma-test.example", "recipient": "@x.example", "mode": "and"}]
    auth = "Bearer " + _token()
    assert _abruf(auth, "da@x.example", von="erika@firma-test.example")[1]["regel"] is True
    assert _abruf(auth, "da@y.example", von="erika@firma-test.example")[1]["regel"] is False
    assert _abruf(auth, "da@x.example", von="vertrieb@firma-test.example")[1]["regel"] is False, "geteiltes Postfach"
    assert "regel" not in _abruf(auth, "da@x.example")[1], "Absender unbekannt: keine Zusage"


def test_ohne_smime_am_postfach_bleibt_status_leer(zert):
    zert["MAILBOX_CONFIG"] = {"erika@firma-test.example": {"sig": True, "template": "default"}}
    assert _abruf("Bearer " + _token(), "da@x.example")[1]["status"] == {}


def test_zu_viele_adressen_je_aufruf(zert):
    viele = ",".join(f"u{i}@x.example" for i in range(az.MAX_JE_AUFRUF + 1))
    assert _abruf("Bearer " + _token(), viele)[0] == 413
    assert _abruf("Bearer " + _token(), ",".join(f"u{i}@x.example" for i in range(az.MAX_JE_AUFRUF)))[0] == 200


def test_zu_viele_adressen_je_minute(zert):
    token = "Bearer " + _token()
    codes = [_abruf(token, ",".join(f"u{n}-{i}@x.example" for i in range(az.MAX_JE_AUFRUF)))[0]
             for n in range(az.MAX_JE_MINUTE // az.MAX_JE_AUFRUF + 1)]
    assert codes == [200] * (az.MAX_JE_MINUTE // az.MAX_JE_AUFRUF) + [429]
    # nach einer Minute wieder frei
    assert az.pruefen("erika@firma-test.example", ["a@x.example"], jetzt=10 ** 9)["status"]


def test_adresse_stammt_aus_dem_token_nicht_aus_parameter(zert):
    # Ein Fremdadressen-Parameter ändert nichts: die Begrenzung hängt am Token-Absender
    for _ in range(3):
        _abruf("Bearer " + _token(), ",".join(f"u{_}-{i}@x.example" for i in range(az.MAX_JE_AUFRUF)))
    assert list(az._aufrufe) == ["erika@firma-test.example"]


def test_add_in_javascript_fragt_ohne_ausloeser_im_betreff():
    js = (Path(__file__).parent.parent / "app/webui/static/verfassen_ereignis.js").read_text(encoding="utf-8")
    assert "betreff.indexOf(d.trigger) < 0" not in js, "der Hinweis hängt nicht mehr am Auslöser im Betreff"
    assert "EXO_VERFASSEN.zertifikate" in js
    assert "abschlussWarten = Promise.race([hinweisFertig, zeitgrenze]);" in js
    assert "Promise.resolve(warten).then(function () { event.completed(); });" in js
