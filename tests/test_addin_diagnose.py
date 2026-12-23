"""Add-in: zu große Signaturen und Fehler aus Outlook im Gateway-Protokoll.

Eine Vorlage mit eingebettetem Bild überschreitet leicht die Grenze von
Office.Body.setSignatureAsync (30.000 Zeichen, MS Learn). Outlook Classic
meldet dann nur „Sys.ArgumentOutOfRangeException … Parameter name: data“;
ohne Meldeweg sähe das Gateway-Protokoll nichts. Geprüft wird:

1. die Grenze selbst (Office zählt UTF-16-Einheiten, nicht Codepunkte),
2. Verfassen-Ereignis: über der Grenze nichts einfügen, Grund melden und protokollieren,
3. Aufgabenbereich: Signatur weiter liefern, aber als zu groß kennzeichnen,
4. Vorlagen-Editor warnt,
5. /api/addin/meldung schreibt Fehler aus Outlook ins Protokoll — beschnitten
   und mit Obergrenze.
"""
import asyncio
import json
import logging

import pytest

import graph_client
import signature_engine
from webui.routen import addin, addin_verfassen as av
from test_addin_verfassen import _OK, _VOLL, _Req, _handler_lauf, _token, umgebung, ohne_messung  # noqa: F401

GRENZE = addin.OUTLOOK_SIGNATUR_MAX


def _gross(n):
    """Rohsignatur, die markiert genau n Zeichen hat."""
    rand = len(addin.markiert(""))
    return "x" * (n - rand)


# ── 1. Grenze ───────────────────────────────────────────────────────────────────

def test_grenze_ist_die_von_outlook():
    assert GRENZE == 30_000
    assert addin.signatur_zu_gross("x" * GRENZE) == 0
    assert addin.signatur_zu_gross("x" * (GRENZE + 1)) == GRENZE + 1


def test_grenze_zaehlt_wie_office_js():
    """😀 ist EIN Codepunkt, für JavaScript aber zwei Einheiten."""
    s = "😀" * (GRENZE // 2 + 1)
    assert len(s) < GRENZE
    assert addin.signatur_zu_gross(s) == GRENZE + 2


# ── 2. Verfassen-Ereignis ───────────────────────────────────────────────────────

@pytest.fixture
def gross_rendern(monkeypatch):
    groesse = {"n": GRENZE + 500}

    async def _user(email):
        return graph_client.UserData(mail=email)
    monkeypatch.setattr(graph_client, "get_user", _user)
    monkeypatch.setattr(signature_engine, "render",
                        lambda u, t, extra=None: (_gross(groesse["n"]), ""))
    return groesse


def test_ereignis_liefert_ueber_der_grenze_nichts(umgebung, gross_rendern, caplog):
    caplog.set_level(logging.INFO)
    r = asyncio.run(av.verfassen_signatur(_Req("Bearer " + _token())))
    body = json.loads(r.body)
    assert body["html"] == ""
    assert body["zu_gross"] == GRENZE + 500 and body["max"] == GRENZE
    assert body["vorlage"] == "default"
    zeilen = [s for s in caplog.records if s.levelno == logging.WARNING]
    assert any("30500 Zeichen" in s.getMessage() and "erika@firma-test.example" in s.getMessage()
               for s in zeilen)


def test_ereignis_an_der_grenze_wie_bisher(umgebung, gross_rendern):
    gross_rendern["n"] = GRENZE
    body = json.loads(asyncio.run(av.verfassen_signatur(_Req("Bearer " + _token()))).body)
    assert len(body["html"]) == GRENZE and "zu_gross" not in body


def test_handler_zeigt_den_grund_und_setzt_nichts():
    p = _handler_lauf(_VOLL, plattform="PC",
                      antwort="{html: '', vorlage: 'Grossbild', zu_gross: 41234, max: 30000}")
    assert p["gesetzt"] is None and p["fertig"] == 1
    assert p["hinweise"] == ["Signatur „Grossbild“ ist für Outlook zu groß "
                             "(41.234 Zeichen, erlaubt 30.000) – das Gateway fügt sie "
                             "beim Versand an."]


def test_handler_meldet_office_fehler_ans_gateway():
    """setSignatureAsync scheitert → Hinweis in Outlook UND Bericht ans Gateway."""
    item = (_VOLL.replace("cb({status: 'succeeded'}); }",
                          "cb({status: 'failed', error: {message: 'Specified argument was "
                          "out of the range of valid values. Parameter name: data'}}); }"))
    assert item != _VOLL
    p = _handler_lauf(item, plattform="PC")
    assert p["fertig"] == 1
    assert p["hinweise"][0].startswith("Gateway-Signatur nicht eingefügt: Specified argument")
    assert p["abrufe"] == 2                                  # Signatur + Bericht


# ── 3. Aufgabenbereich ──────────────────────────────────────────────────────────

class _TaskReq:
    cookies: dict = {}
    headers: dict = {}


def _taskpane(email="erika@firma-test.example"):
    r = asyncio.run(addin.api_addin_signature(_TaskReq(), email=email, template="",
                                              user=email))
    return json.loads(r.body)


def test_aufgabenbereich_kennzeichnet_zu_gross(umgebung, gross_rendern, caplog):
    caplog.set_level(logging.INFO)
    body = _taskpane()
    assert body["zu_gross"] == GRENZE + 500
    assert body["marked_html"]                    # wird über den ganzen Text eingefügt
    assert any(s.levelno == logging.WARNING and "Aufgabenbereich" in s.getMessage()
               for s in caplog.records)


def test_aufgabenbereich_protokolliert_auch_den_erfolg(umgebung, gross_rendern, caplog):
    """Der Aufgabenbereich protokolliert auch den Erfolg: Steht diese Zeile im
    Protokoll, hat das Gateway geliefert, und eine 403 im Client kam von davor."""
    caplog.set_level(logging.INFO)
    gross_rendern["n"] = 100
    assert _taskpane()["zu_gross"] == 0
    assert any("geliefert (100 Zeichen)" in s.getMessage() for s in caplog.records)


def test_taskpane_faellt_bei_zu_gross_auf_den_ganzen_text_zurueck():
    import pathlib
    html = (pathlib.Path(addin.__file__).resolve().parents[1] / "templates"
            / "addin_compose.html").read_text(encoding="utf-8")
    assert "if (_signaturbereich() && !zuGross) {" in html
    assert "_zuGross = d.zu_gross || 0;" in html
    assert "if (cls === 'err') _melden(technisch || msg);" in html      # jede Fehlerzeile ins Protokoll


# ── 4. Vorlagen-Editor ──────────────────────────────────────────────────────────

def test_editor_warnt_bei_zu_grosser_vorlage(monkeypatch):
    from webui.routen import vorlagen
    monkeypatch.setattr(signature_engine, "render", lambda u, t, extra=None: (_gross(GRENZE + 1), ""))
    assert vorlagen._outlook_zu_gross("grossbild") == GRENZE + 1
    monkeypatch.setattr(signature_engine, "render", lambda u, t, extra=None: (_gross(GRENZE), ""))
    assert vorlagen._outlook_zu_gross("grossbild") == 0


def test_editor_zaehlt_bilder_nicht_mit_wie_das_addin(monkeypatch):
    """Der Editor zählt die Bilder nicht mit, sonst warnte er, obwohl Outlook
    die Signatur einfügt — dieselbe Rechnung wie das Add-in
    (addin.signatur_fuer_outlook)."""
    import base64
    from webui.routen import vorlagen
    gross = base64.b64encode(b"\x00" * 120_000).decode()        # 160.000 Zeichen
    klein = "R0lGODlhAQABAAAAACw="
    monkeypatch.setattr(signature_engine, "render", lambda u, t, extra=None: (
        f'<img src="data:image/png;base64,{gross}"><img src="data:image/gif;base64,{klein}">', ""))
    n, bilder = vorlagen._groessenpruefung("grossbild")
    assert n == 0                                         # keine Warnung mehr
    assert bilder == [120_000, len(klein) * 3 // 4]       # Bytes, absteigend
    # Text allein zu lang → weiterhin Warnung, Bilder hin oder her
    monkeypatch.setattr(signature_engine, "render", lambda u, t, extra=None: (
        _gross(GRENZE + 1) + f'<img src="data:image/png;base64,{gross}">', ""))
    assert vorlagen._groessenpruefung("grossbild")[0] > GRENZE


def test_editor_zeigt_die_warnung():
    import pathlib
    html = (pathlib.Path(addin.__file__).resolve().parents[1] / "templates"
            / "template_editor.html").read_text(encoding="utf-8")
    assert "{% if outlook_zu_gross %}" in html
    assert "Eingebettete Bilder zählen dabei nicht mit" in html
    assert "{% if outlook_bilder and outlook_bilder|sum > 150 * 1024 %}" in html


# ── 5. Meldungen aus Outlook ────────────────────────────────────────────────────

class _MeldReq:
    def __init__(self, daten, auth=None):
        self.headers = {"authorization": auth} if auth else {}
        self.cookies = {}
        self.query_params = {}
        self._daten = daten

    async def json(self):
        return self._daten


@pytest.fixture
def meldungen(monkeypatch):
    monkeypatch.setattr(av, "_meldungen", {})


def _melden(daten, auth=None):
    return asyncio.run(av.addin_meldung(_MeldReq(daten, auth)))


def test_meldung_landet_im_protokoll(umgebung, meldungen, caplog):
    r = _melden({"quelle": "verfassen", "text": "Fehler\nmit\x00Steuerzeichen " + "x" * 400,
                 "client": "PC", "vorlage": "Grossbild"}, "Bearer " + _token())
    assert r.status_code == 204
    assert r.headers["access-control-allow-origin"] == "*"
    zeile = [s.getMessage() for s in caplog.records if s.levelno == logging.WARNING][-1]
    assert "verfassen, erika@firma-test.example, PC, Vorlage Grossbild" in zeile
    assert "\n" not in zeile and "\x00" not in zeile
    assert zeile.endswith("x" * 10) and len(zeile) < 450     # Text auf 300 Zeichen gekürzt


def test_meldung_ohne_anmeldung_wird_gekennzeichnet(umgebung, meldungen, caplog):
    _melden({"quelle": "verfassen", "text": "Token-Abruf gescheitert"})
    assert any("ohne Anmeldung" in s.getMessage() for s in caplog.records
               if s.levelno == logging.WARNING)


def test_meldung_hat_eine_obergrenze(umgebung, meldungen, caplog):
    for _ in range(av.MELDUNG_JE_STUNDE + 5):
        _melden({"text": "x"})
    zeilen = [s for s in caplog.records if "Outlook-Add-in meldet" in s.getMessage()]
    assert len(zeilen) == av.MELDUNG_JE_STUNDE


def test_messung_ist_info_und_verdraengt_keinen_fehler(umgebung, meldungen, caplog):
    caplog.set_level(logging.INFO)
    for _ in range(av.MELDUNG_JE_STUNDE + 5):
        _melden({"text": "gelesen 941", "art": "messung"})
    _melden({"text": "echter Fehler"})
    zeilen = [s for s in caplog.records if "Outlook-Add-in meldet" in s.getMessage()]
    assert [z.levelno for z in zeilen] == [logging.INFO] * av.MELDUNG_JE_STUNDE + [logging.WARNING]


def test_meldung_vorabanfrage_erlaubt_post_und_kopf():
    r = asyncio.run(av.addin_meldung_vorab())
    assert r.status_code == 204
    assert "POST" in r.headers["access-control-allow-methods"]
    assert "X-Addin-Session" in r.headers["access-control-allow-headers"]


def test_laufzeit_kennt_die_meldeadresse(umgebung):
    assert av._konfiguration("https://sig.example")["meldung"] == \
        "https://sig.example" + av.MELDUNG_API


# ── Self-Sitzung: dasselbe Postfach unter UPN und Hauptadresse ─────────────────
# Die Anmeldung (UPN) kann eine Kurzform sein, während Outlook die Hauptadresse
# mit Vor- und Nachname nennt — das darf kein 403 „nur das eigene Postfach“ geben.

_MB = {
    "guid-1": {"primary": "max.beispiel@firma.example",
               "known_addresses": ["max.beispiel@firma.example", "m.beispiel@firma.example"]},
    "guid-2": {"primary": "erika@firma.example", "known_addresses": ["erika@firma.example"]},
}


@pytest.fixture
def self_sitzung(monkeypatch):
    import settings_store
    import sso
    monkeypatch.setattr(addin, "_get_session_role", lambda r: sso.ROLE_SELF)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: _MB if k == "MAILBOX_CONFIG" else d)


@pytest.mark.parametrize("anmeldung, abgefragt", [
    ("m.beispiel@firma.example", "max.beispiel@firma.example"),     # UPN → Hauptadresse
    ("max.beispiel@firma.example", "m.beispiel@firma.example"),     # umgekehrt
    ("max.beispiel@firma.example", "max.beispiel@firma.example"),
])
def test_self_dasselbe_postfach_erlaubt(self_sitzung, anmeldung, abgefragt):
    assert addin._addin_postfach(_TaskReq(), abgefragt, anmeldung) == abgefragt


@pytest.mark.parametrize("anmeldung, abgefragt", [
    ("m.beispiel@firma.example", "erika@firma.example"),            # fremdes Postfach
    ("unbekannt@firma.example", "max.beispiel@firma.example"),      # Anmeldung ohne Eintrag
    ("m.beispiel@firma.example", "unbekannt@firma.example"),        # Abfrage ohne Eintrag
])
def test_self_fremdes_postfach_403(self_sitzung, anmeldung, abgefragt):
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as e:
        addin._addin_postfach(_TaskReq(), abgefragt, anmeldung)
    assert e.value.status_code == 403


# ── Geteiltes Postfach: Von-Adresse des Entwurfs ──────────────────────

def test_handler_schickt_die_von_adresse():
    item = _VOLL[:-1] + ", from: {getAsync: " + _OK % "{emailAddress: 'team@firma.example'}" + "}}"
    p = _handler_lauf(item, plattform="PC")
    assert ohne_messung(p["url"]) == "https://x/api?client=PC&anlass=start&js=&von=team%40firma.example"
    assert p["gesetzt"] == "<p>SIG</p>"                  # Verhalten unverändert


def test_handler_ohne_from_wie_bisher():
    p = _handler_lauf(_VOLL, plattform="PC")
    assert ohne_messung(p["url"]) == "https://x/api?client=PC&anlass=start&js="


class _ReqVon(_Req):
    def __init__(self, auth, von):
        super().__init__(auth)
        self.query_params = {"von": von, "client": "PC"}


def test_abweichende_von_adresse_im_protokoll(umgebung, gross_rendern, caplog):
    caplog.set_level(logging.INFO)
    gross_rendern["n"] = 100
    asyncio.run(av.verfassen_signatur(_ReqVon("Bearer " + _token(), "Team@firma.example")))
    zeilen = [s.getMessage() for s in caplog.records if "Von-Adresse" in s.getMessage()]
    assert zeilen and "team@firma.example" in zeilen[0] and "erika@firma-test.example" in zeilen[0]


def test_gleiche_von_adresse_ohne_zeile(umgebung, gross_rendern, caplog):
    caplog.set_level(logging.INFO)
    gross_rendern["n"] = 100
    asyncio.run(av.verfassen_signatur(_ReqVon("Bearer " + _token(), "erika@firma-test.example")))
    assert not [s for s in caplog.records if "Von-Adresse" in s.getMessage()]


class _ReqInline(_Req):
    def __init__(self, auth):
        super().__init__(auth)
        self.query_params = {"inline": "1", "client": "PC"}


def test_ereignis_mit_inline_bildern_bleibt_unter_der_grenze(umgebung, monkeypatch):
    """Logos sollen nicht bis zur Unkenntlichkeit verkleinert werden müssen,
    damit die Signatur unter 30.000 Zeichen bleibt. Mit inline=1 gehen Bilder
    getrennt (signatur_bilder.py), gezählt wird das HTML."""
    import base64
    import os

    async def _user(email):
        return graph_client.UserData(mail=email)
    monkeypatch.setattr(graph_client, "get_user", _user)
    bild = base64.b64encode(os.urandom(40000)).decode()           # ~53.000 Zeichen
    monkeypatch.setattr(signature_engine, "render",
                        lambda u, t, extra=None: (f'<p>Name</p><img src="data:image/png;base64,{bild}">', ""))
    ohne = json.loads(asyncio.run(av.verfassen_signatur(_Req("Bearer " + _token()))).body)
    assert "zu_gross" not in ohne and ohne["ohne_bilder"] is True           # ohne Inline-Weg: ohne Bilder
    assert "<img" not in ohne["html"] and "Name" in ohne["html"] and "bilder" not in ohne
    mit = json.loads(asyncio.run(av.verfassen_signatur(_ReqInline("Bearer " + _token()))).body)
    assert "zu_gross" not in mit and len(mit["html"]) < 2000
    (b,), = [mit["bilder"]]
    assert b["base64"] == bild and f'cid:{b["name"]}' in mit["html"]


# ── Größe: ein Block aus Signatur, Banner und Disclaimer ────────────────────

def _block_rendern(monkeypatch, sig_html, zusatz_html=""):
    async def _user(email):
        return graph_client.UserData(mail=email)
    monkeypatch.setattr(graph_client, "get_user", _user)
    monkeypatch.setattr(signature_engine, "render", lambda u, t, extra=None: (sig_html, ""))
    monkeypatch.setattr(signature_engine, "zusatz_teile",
                        lambda e, u: [{"slot": "disclaimer", "vorlage": "D", "html": zusatz_html,
                                       "txt": ""}] if zusatz_html else [])


def test_grenze_gilt_fuer_die_summe_aus_signatur_und_zusatz(umgebung, monkeypatch):
    """Jeder Teil passt allein unter die Grenze, zusammen nicht."""
    haelfte = GRENZE // 2 + 2000
    _block_rendern(monkeypatch, "<p>" + "a" * haelfte + "</p>", "<p>" + "b" * haelfte + "</p>")
    body = json.loads(asyncio.run(av.verfassen_signatur(_Req("Bearer " + _token()))).body)
    assert body["html"] == "" and body["zu_gross"] > GRENZE
    _block_rendern(monkeypatch, "<p>" + "a" * haelfte + "</p>")
    assert json.loads(asyncio.run(av.verfassen_signatur(_Req("Bearer " + _token()))).body)["html"]


def test_zu_grosser_block_ohne_bilder_wenn_das_reicht_sonst_hinweis_mit_gateway_kennung(umgebung, monkeypatch):
    import base64
    import os
    bild = base64.b64encode(os.urandom(30000)).decode()
    _block_rendern(monkeypatch, f'<p>Name</p><img src="data:image/png;base64,{bild}">', "<p>Disclaimer</p>")
    body = json.loads(asyncio.run(av.verfassen_signatur(_Req("Bearer " + _token()))).body)
    assert body["ohne_bilder"] is True and "<img" not in body["html"] and "Disclaimer" in body["html"]
    # auch ohne Bilder zu groß → nichts eingefügt, Hinweis kennt den Stand des Gateway-Bausteins
    _block_rendern(monkeypatch, "<p>" + "x" * (GRENZE + 10) + "</p>")
    body = json.loads(asyncio.run(av.verfassen_signatur(_Req("Bearer " + _token()))).body)
    assert body["html"] == "" and body["gateway"] is True
    umgebung["BAUSTEIN_SIG_GATEWAY"] = False
    body = json.loads(asyncio.run(av.verfassen_signatur(_Req("Bearer " + _token()))).body)
    assert body["html"] == "" and body["gateway"] is False


def test_hinweis_bei_nicht_gateway_baustein_sagt_nicht_eingefuegt():
    p = _handler_lauf(_VOLL, plattform="PC",
                      antwort="{html: '', vorlage: 'Gross', zu_gross: 41234, max: 30000, gateway: false}")
    assert p["gesetzt"] is None
    assert p["hinweise"] == ["Signatur „Gross“ ist für Outlook zu groß "
                             "(41.234 Zeichen, erlaubt 30.000) – sie wurde nicht eingefügt."]


def test_hinweis_bei_bildlosem_ersatz():
    p = _handler_lauf(_VOLL, plattform="PC", antwort="{html: '<p>SIG</p>', vorlage: 'Gross', ohne_bilder: true}")
    assert p["gesetzt"] == "<p>SIG</p>"
    assert p["hinweise"] == ["Signatur „Gross“ ist für Outlook zu groß – eingefügt ohne die eingebetteten Bilder."]
