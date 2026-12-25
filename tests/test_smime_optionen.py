"""S/MIME-Optionen: wirksamer Wert, Speicher, Wirkung im Handler (durch den echten handle_DATA)."""
import itertools

import pytest

import settings_store
import smime_optionen as so
from test_smime_kopf import _lauf
from test_verschluesselung_nie_klartext import (  # noqa: F401
    ENC, _signieren, _verschluesselung, anlage)

ADR = "erika@firma.example"


@pytest.fixture
def betreiber(monkeypatch):
    """Betreiberwerte setzen — auch dort, wo die Anlage `settings_store.get` durch ein Wörterbuch ersetzt."""
    werte: dict = {}

    def setzen(**w):
        werte.update({"SMIME_OPT_AKTIV": True, **w})
        vorher = settings_store.get
        monkeypatch.setattr(settings_store, "get",
                            lambda k: werte[k] if k in werte else vorher(k))
    return setzen


def test_ab_werk_aus_und_heutiges_verhalten():
    assert so.aktiv() is False
    assert so.wirksam(ADR) == {"signieren": True, "zertifikatshinweis": False, "hinweis_art": True,
                               "hinweis_ohne": True, "verschluesseln": False}


def test_matrix_wirksamer_wert(betreiber):
    """Standard × änderbar × Abweichung des Nutzers — alle Zweige."""
    for std, aend, abw in itertools.product([True, False], [True, False], [None, True, False]):
        betreiber(SMIME_OPT_SIGNIEREN=std, SMIME_OPT_SIGNIEREN_AENDERN=aend)
        so._zuruecksetzen()
        eigene = {} if abw is None else {"signieren": abw}
        erwartet = abw if (abw is not None and aend) else std
        assert so.wirksam(ADR, eigene)["signieren"] is erwartet, (std, aend, abw)


def test_verschluesseln_standard_nur_mit_portal(betreiber):
    """Ohne Gateway-Portal bleibt „standardmäßig verschlüsseln“ gesperrt (Mails an Empfänger ohne Zertifikat
    wären unzustellbar); mit Portal ist es wählbar, und ohne Wahl des Nutzers aus."""
    betreiber(SECURE_PORTAL_ENABLED=False)
    assert so.wirksam(ADR)["verschluesseln"] is False
    with pytest.raises(PermissionError):
        so.setzen(ADR, {"verschluesseln": True})
    betreiber(SECURE_PORTAL_ENABLED=True)
    assert so.wirksam(ADR)["verschluesseln"] is False            # Vorgabe aus
    assert so.setzen(ADR, {"verschluesseln": True})["verschluesseln"] is True
    betreiber(SECURE_PORTAL_ENABLED=False)                        # Portal später abgeschaltet: wirkt nicht mehr
    assert so.wirksam(ADR)["verschluesseln"] is False


def test_hinweise_ab_werk_an_und_abwaehlbar(betreiber):
    betreiber()
    w = so.wirksam(ADR)
    assert w["hinweis_art"] is True and w["hinweis_ohne"] is True
    assert so.setzen(ADR, {"hinweis_ohne": False})["hinweis_ohne"] is False
    assert so.abweichungen(ADR) == {"hinweis_ohne": False}
    assert so.wirksam(ADR)["hinweis_art"] is True                 # die anderen bleiben
    so.setzen(ADR, {"hinweis_ohne": True})                        # = Vorgabe → Zeile weg
    assert so.abweichungen(ADR) == {}


def test_setzen_speichert_nur_abweichungen(betreiber):
    betreiber(SMIME_OPT_SIGNIEREN=True)
    assert so.setzen(ADR, {"signieren": False})["signieren"] is False
    assert so.abweichungen(ADR) == {"signieren": False}
    so.setzen(ADR, {"signieren": True})          # = Standard → Zeile weg
    assert so.abweichungen(ADR) == {}


def test_setzen_pruefungen(betreiber):
    betreiber(SMIME_OPT_SIGNIEREN_AENDERN=False)
    with pytest.raises(PermissionError):
        so.setzen(ADR, {"signieren": False})
    with pytest.raises(ValueError):
        so.setzen(ADR, {"unbekannt": True})
    with pytest.raises(ValueError):
        so.setzen(ADR, {"zertifikatshinweis": "ja"})
    with pytest.raises(ValueError):
        so.setzen("keine-adresse", {"zertifikatshinweis": False})


def test_abweichung_wirkt_nicht_mehr_wenn_betreiber_sperrt(betreiber):
    betreiber()
    so.setzen(ADR, {"signieren": False})
    assert so.wirksam(ADR)["signieren"] is False
    betreiber(SMIME_OPT_SIGNIEREN_AENDERN=False)
    assert so.wirksam(ADR)["signieren"] is True


def test_obergrenze(monkeypatch, betreiber):
    betreiber()
    monkeypatch.setattr(so, "MAX_NUTZER", 1)
    so.setzen("a@firma.example", {"signieren": False})
    with pytest.raises(OverflowError):
        so.setzen("b@firma.example", {"signieren": False})
    so.setzen("a@firma.example", {"zertifikatshinweis": False})      # bekannter Nutzer geht weiter


@pytest.mark.parametrize("kopf, std, erwartet", [
    (None, True, False), (None, False, True), ("signieren", False, False),
    ("verschluesseln", False, False), ("keine", False, False), ("", False, True),
])
def test_kopf_wirkung(kopf, std, erwartet):
    assert so.kopf_wirkung(kopf, std) is erwartet


def test_handler_standard_aus_signiert_nicht(anlage, betreiber):
    betreiber(SMIME_OPT_SIGNIEREN=False)
    signiert = _signieren(anlage)
    _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag").startswith("250")
    assert signiert == []


def test_handler_knopf_signieren_schlaegt_standard_aus(anlage, betreiber):
    betreiber(SMIME_OPT_SIGNIEREN=False)
    signiert = _signieren(anlage)
    _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag", "signieren").startswith("250")
    assert len(signiert) == 1


def test_handler_hauptschalter_aus_signiert_wie_bisher(anlage, betreiber):
    betreiber(SMIME_OPT_AKTIV=False, SMIME_OPT_SIGNIEREN=False)
    signiert = _signieren(anlage)
    _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag").startswith("250")
    assert len(signiert) == 1


def test_handler_enc_wird_nie_klartext_durch_standard(anlage, betreiber):
    """Nie Klartext: auch mit Standard „nicht signieren“ geht #enc verschlüsselt hinaus."""
    betreiber(SMIME_OPT_SIGNIEREN=False)
    _signieren(anlage)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag #enc").startswith("250")
    assert aufrufe == [["kunde@extern.example"]]
    (_, _, roh), = [z[:3] for z in anlage["zugestellt"]]
    assert b"Geheimer Inhalt" not in roh


def test_handler_nutzerwahl_aus_wirkt(anlage, betreiber):
    from test_verschluesselung_nie_klartext import ABS
    betreiber()
    so.setzen(ABS, {"signieren": False})
    signiert = _signieren(anlage)
    _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag").startswith("250")
    assert signiert == []


def _standard_verschluesseln(betreiber, portal=True):
    from test_verschluesselung_nie_klartext import ABS
    betreiber(SECURE_PORTAL_ENABLED=True)
    so.setzen(ABS, {"verschluesseln": True})
    betreiber(SECURE_PORTAL_ENABLED=portal)


def test_handler_standard_verschluesseln_mit_portal(anlage, betreiber):
    """Ohne Auslöser und ohne ausdrücklichen Wunsch wird verschlüsselt, wenn der Nutzer es als Standard
    gewählt hat und das Gateway-Portal die Empfänger ohne Zertifikat auffängt."""
    _standard_verschluesseln(betreiber)
    _signieren(anlage)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag").startswith("250")
    assert aufrufe == [["kunde@extern.example"]]
    (_, _, roh), = [z[:3] for z in anlage["zugestellt"]]
    assert b"Geheimer Inhalt" not in roh


@pytest.mark.parametrize("kopf", ["signieren", "keine"])
def test_handler_standard_verschluesseln_weicht_dem_ausdruecklichen_wunsch(anlage, betreiber, kopf):
    _standard_verschluesseln(betreiber)
    _signieren(anlage)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag", kopf).startswith("250")
    assert aufrufe == []


def test_handler_standard_verschluesseln_ohne_portal_wirkt_nicht(anlage, betreiber):
    """Wird das Portal später abgeschaltet, bleibt die Wahl gespeichert, wirkt aber nicht: Mails an Empfänger
    ohne Zertifikat wären sonst unzustellbar."""
    _standard_verschluesseln(betreiber, portal=False)
    _signieren(anlage)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag").startswith("250")
    assert aufrufe == []


def test_handler_standard_verschluesseln_laesst_interne_mails_in_ruhe(anlage, betreiber, monkeypatch):
    import intern
    _standard_verschluesseln(betreiber)
    monkeypatch.setattr(intern, "alle_intern", lambda adressen, absender: True)
    _signieren(anlage)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag").startswith("250")
    assert aufrufe == []


def _kodiert(betreff):
    """Betreff, wie ein Client ihn sendet: Umlaute als Encoded-Word."""
    from email import header
    return header.Header(betreff, "utf-8").encode()


def _zugestellter_betreff(anlage):
    import email
    from email import header
    (_, _, roh), = [z[:3] for z in anlage["zugestellt"]]
    return str(header.make_header(header.decode_header(email.message_from_bytes(roh)["Subject"])))


@pytest.mark.parametrize("betreff, erwartet", [
    ("AW: [verschlüsselt] Vertrag", "AW: Vertrag"),
    ("WG: [verschlüsselt, signiert von Max Mustermann] Vertrag", "WG: Vertrag"),
    ("AW: Vertrag [Absender nicht bestätigt]", "AW: Vertrag"),
    ("AW: Vertrag [Signatur nicht bestätigt]", "AW: Vertrag"),          # Vorgabe bis v1.17.175, steht in älteren Mails
    ("Vertrag", "Vertrag"),
])
def test_handler_nimmt_vermerke_aus_ausgehenden_betreffen(anlage, betreff, erwartet):
    """Antworten und Weiterleitungen einer entschlüsselten Mail tragen den Vermerk der empfangenen Mail; er geht
    nicht an den Empfänger."""
    _signieren(anlage)
    _verschluesselung(anlage, (ENC, []))
    assert _lauf(_kodiert(betreff)).startswith("250")
    assert _zugestellter_betreff(anlage) == erwartet


def test_handler_laesst_vermerke_stehen_wenn_das_entfernen_aus_ist(anlage, monkeypatch):
    vorher = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: False if k == "STRIP_SUBJECT_TAGS" else vorher(k, *a))
    _signieren(anlage)
    _verschluesselung(anlage, (ENC, []))
    assert _lauf(_kodiert("AW: [verschlüsselt] Vertrag")).startswith("250")
    assert _zugestellter_betreff(anlage) == "AW: [verschlüsselt] Vertrag"


# ── Route ────────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient
    from webui import app as app_modul
    from webui.routen import addin_verfassen as av

    async def _adresse(request):
        return request.headers.get("x-test-nutzer", "")
    monkeypatch.setattr(av, "anmelde_adresse", _adresse)
    return TestClient(app_modul.app)


URL = "/api/addin/senden/optionen"
ICH = {"x-test-nutzer": "erika@firma.example"}


def test_route_ohne_anmeldung_401(client):
    assert client.get(URL).status_code == 401
    assert client.post(URL, json={"signieren": False}).status_code == 401


def test_route_lesen_und_speichern(client, betreiber):
    betreiber()
    d = client.get(URL, headers=ICH).json()
    assert d["aktiv"] is True and d["optionen"]["signieren"] == {"wert": True, "aenderbar": True}
    v = d["optionen"]["verschluesseln"]
    assert v["aenderbar"] is False and v["hinweis"].startswith("Nur verfügbar bei aktiviertem Gateway-Portal")
    assert d["optionen"]["hinweis_art"] == {"wert": True, "aenderbar": True}
    assert d["optionen"]["hinweis_ohne"] == {"wert": True, "aenderbar": True}
    r = client.post(URL, json={"signieren": False}, headers=ICH)
    assert r.status_code == 200 and r.json()["optionen"]["signieren"]["wert"] is False
    assert so.abweichungen("erika@firma.example") == {"signieren": False}
    assert client.get(URL, headers={"x-test-nutzer": "max@firma.example"}).json()["optionen"]["signieren"]["wert"] is True


def test_route_fehlerfaelle(client, betreiber):
    betreiber(SMIME_OPT_HINWEIS_AENDERN=False)
    assert client.post(URL, json={"verschluesseln": True}, headers=ICH).status_code == 403      # ohne Portal
    assert client.post(URL, json={"zertifikatshinweis": False}, headers=ICH).status_code == 403
    assert client.post(URL, json={"unbekannt": True}, headers=ICH).status_code == 400
    assert client.post(URL, json={"signieren": "ja"}, headers=ICH).status_code == 400
    assert client.post(URL, json=[1], headers=ICH).status_code == 400
    assert client.post(URL, content=b"kein json", headers=ICH).status_code == 400
    assert so.abweichungen("erika@firma.example") == {}


def test_route_nur_eigene_adresse(client, betreiber):
    """Die Adresse kommt aus der Anmeldung; eine Adresse im Körper oder in der Abfrage zählt nicht."""
    betreiber()
    client.post(URL + "?email=max@firma.example", json={"signieren": False, "email": "max@firma.example"}, headers=ICH)
    assert so.abweichungen("max@firma.example") == {}


def test_admin_schluessel_sind_deklariert_und_haben_schalter():
    from pathlib import Path
    # Die Schalter stehen in der Karte „Add-in“ unter Einstellungen → S/MIME, nicht im Einrichtungsassistenten.
    vorlagen = Path(__file__).resolve().parent.parent / "app/webui/templates"
    setup = (vorlagen / "settings_smime.html").read_text(encoding="utf-8")
    assert 'data-schalter="SMIME_OPT_AKTIV"' not in (vorlagen / "setup.html").read_text(encoding="utf-8")
    for k in ["SMIME_OPT_AKTIV"] + [x for paar in so.OPTIONEN.values() for x in paar]:
        assert k in settings_store.DEFAULTS, k
        assert f'data-schalter="{k}"' in setup, f"kein Schalter für {k}"


# ── Rückfall: Sitzungsmerkmal aus dem Anmeldefenster ─────────────────────────────────────────

def test_sitzungsmerkmal_ersetzt_die_stille_anmeldung(betreiber):
    """Ohne NAA reicht das Merkmal des Anmeldefensters (X-Addin-Session) — aber nur das einer echten
    Adresse: Notfall-Login, Müll und ein Merkmal neben einem Bearer-Kopf zählen nicht."""
    from fastapi.testclient import TestClient
    from webui import app as app_modul
    import sso
    betreiber()
    c = TestClient(app_modul.app)
    gut = sso.create_session_cookie("Erika@Firma.Example", local=False, role=sso.ROLE_SELF)
    d = c.get(URL, headers={"X-Addin-Session": gut})
    assert d.status_code == 200 and d.json()["optionen"]["signieren"]["wert"] is True
    assert c.post(URL, json={"signieren": False}, headers={"X-Addin-Session": gut}).status_code == 200
    assert so.abweichungen("erika@firma.example") == {"signieren": False}
    notfall = sso.create_session_cookie("admin", local=True)
    assert c.get(URL, headers={"X-Addin-Session": notfall}).status_code == 401
    ohne_adresse = sso.create_session_cookie("erika", local=False, role=sso.ROLE_SELF)
    assert c.get(URL, headers={"X-Addin-Session": ohne_adresse}).status_code == 401
    assert c.get(URL, headers={"X-Addin-Session": "muell"}).status_code == 401
    assert c.get(URL, headers={"X-Addin-Session": gut, "Authorization": "Bearer ungueltig"}).status_code == 401


# ── Ereigniszähler ──────────────────────────────────────────────────────────────────────

def test_ereigniszaehler_nimmt_nur_bekanntes_und_begrenzt(client):
    import addin_ereignisse as ae
    assert ae.zaehlen("Win32", {"neueMail": 3, "empfaenger": 2, "unbekannt": 9, "absender": True, "infoleiste": -1}) == 5
    assert ae.zaehlen("Win32", {"neueMail": 4}) == 4
    assert ae.zaehlen("x", "kein wörterbuch") == 0 and ae.zaehlen("x", {"neueMail": 10**9}) == 0
    assert ae.heute()["summe"] == {"neueMail": 7, "empfaenger": 2, "absender": 0, "infoleiste": 0}
    for i in range(30):
        ae.zaehlen(f"client{i}", {"neueMail": 1})
    assert len(ae.heute()["clients"]) <= ae.MAX_CLIENTS + 1            # + „andere“


def test_zaehlerroute_ohne_anmeldung_und_begrenzt(client):
    import addin_ereignisse as ae
    from webui.routen import addin_senden as aus
    r = client.post(aus.ZAEHLER_API, json={"client": "OWA", "z": {"neueMail": 2}})
    assert r.status_code == 204 and ae.heute()["clients"]["owa"] == {"neueMail": 2}
    assert client.post(aus.ZAEHLER_API, content=b"kein json").status_code == 204
    aus._zaehler_minute.update(minute=10**12, n=aus.ZAEHLER_JE_MINUTE)             # Minute „läuft“ nicht ab
    import time as _t
    aus._zaehler_minute["minute"] = int(_t.time() // 60)
    assert client.post(aus.ZAEHLER_API, json={"z": {"neueMail": 1}}).status_code == 429
    aus._zaehler_minute.update(minute=0, n=0)


def test_ereignisse_handler_zaehlen_und_beenden_immer():
    """Jeder der vier Handler zählt und endet mit event.completed(), auch wenn die Meldung wirft."""
    from pathlib import Path
    js = (Path(__file__).resolve().parent.parent / "app/webui/static/senden_ereignis.js").read_text(encoding="utf-8")
    for name, fn in (("smimeNeueMail", "neueMail"), ("smimeEmpfaenger", "empfaenger"),
                     ("smimeAbsender", "absender"), ("smimeInfoleiste", "infoleiste")):
        assert f"associate('{name}', function (e) {{ ereignis('{fn}', e); }})" in js, name


def test_keine_doppelte_leiste_verfassen_und_senden(betreiber):
    """Mit den S/MIME-Optionen zeigt das Senden-Add-in die Zertifikatszeile; das Verfassen-Add-in gibt seine ab.
    Ohne sie bleibt alles beim Alten."""
    from webui.routen import addin_senden as aus, addin_verfassen as av
    import json
    import re
    betreiber()
    assert av._konfiguration("https://sig.example")["zertifikate"] == ""
    m = re.search(r"var EXO_SENDEN = (\{.*?\});\n", aus.laufzeit_quelltext("https://sig.example"), re.S)
    assert json.loads(m.group(1))["smimeOpt"] is True
    betreiber(SMIME_OPT_AKTIV=False)
    assert av._konfiguration("https://sig.example")["zertifikate"].endswith(av.ZERTIFIKATE_API)
    m = re.search(r"var EXO_SENDEN = (\{.*?\});\n", aus.laufzeit_quelltext("https://sig.example"), re.S)
    assert json.loads(m.group(1))["smimeOpt"] is False
