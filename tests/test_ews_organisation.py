"""Mehrere lokale Exchange-Organisationen: Ein Postfach wird nur in der Organisation angesprochen, die es nachweislich hat.

Zwei nachgebaute Organisationen, jede mit eigener Adresse, eigenem Dienstkonto und eigenen Postfächern. Der Nachbau
antwortet nach dem Zugang, mit dem der Aufruf hinausgeht, und hält jeden Aufruf fest. Testdaten erfunden.
"""
import base64
import json
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import ews_bereich  # noqa: E402
import ews_onprem  # noqa: E402
import ews_organisation as eo  # noqa: E402
import exo_mailboxes  # noqa: E402
import settings_store  # noqa: E402

MAX, ERIKA = "max.mustermann@firma.at", "erika.musterfrau@firma.at"
G_MAX, G_ERIKA, G_ALT = (str(uuid.UUID(int=n + (4 << 76) + (8 << 62))) for n in (1, 2, 3))
URL = {"A": "https://exchange-a.firma.at/EWS/Exchange.asmx", "B": "https://exchange-b.firma.at/EWS/Exchange.asmx"}


def _ordner_id(guid: str) -> str:
    """Aufbau wie bei Exchange SE: 00, 03, Länge 36, GUID als Text, danach die Kennung des Ordners."""
    return base64.b64encode(b"\x00\x03\x24\x00" + guid.encode() + b"\x00\x2e\x00\x00\x00" + bytes(40)).decode()


def _huelle(antwort: str, inhalt: str, code: str = "NoError") -> bytes:
    klasse = "Success" if code == "NoError" else "Error"
    return (f'<s:Envelope xmlns:s="{ews_onprem.NS_SOAP}" xmlns:m="{ews_onprem.NS_M}" xmlns:t="{ews_onprem.NS_T}"><s:Body>'
            f'<m:{antwort}Response><m:ResponseMessage ResponseClass="{klasse}"><m:ResponseCode>{code}</m:ResponseCode>'
            f'{inhalt}</m:ResponseMessage></m:{antwort}Response></s:Body></s:Envelope>').encode()


class Welt:
    def __init__(self):
        self.postfaecher = {"A": {}, "B": {}}       # Organisation → {Adresse: (GUID, Abwesenheitstext)}
        self.aufrufe = []                           # (Organisation, Vorgang, Adresse)
        self.aus, self.verweigert = set(), set()
        self.verzeichnis = {}                       # Organisation → GUIDs mit homeMDB

    def senden(self, ziel, umschlag):
        org = next(o for o, u in URL.items() if u == ews_onprem._wert(ews_onprem.KEY_URL))
        konto, kennwort = ews_onprem._zugang()
        assert (konto, kennwort) == (f"FIRMA{org}\\svc", f"kennwort-{org}"), "Zugang einer anderen Organisation"
        rumpf = ET.fromstring(umschlag).find(f"{{{ews_onprem.NS_SOAP}}}Body")[0].tag.split("}")[1].removesuffix("Request")
        self.aufrufe.append((org, rumpf, ziel))
        if org in self.aus:
            raise ews_onprem.EwsFehler("verbindung", "nicht erreichbar")
        if (org, ziel) in self.verweigert:
            return 200, _huelle(rumpf, "", "ErrorImpersonateUserDenied")
        if ziel not in self.postfaecher[org]:
            return 200, _huelle(rumpf, "", "ErrorNonExistentMailbox")
        guid, text = self.postfaecher[org][ziel]
        if rumpf == "GetFolder":
            return 200, _huelle(rumpf, f'<m:Folders><t:Folder><t:FolderId Id="{_ordner_id(guid)}"/></t:Folder></m:Folders>')
        return 200, _huelle(rumpf, "").replace(b"</m:GetUserOofSettingsResponse>", (
            "<t:OofSettings><t:OofState>Enabled</t:OofState><t:ExternalAudience>All</t:ExternalAudience><t:InternalReply>"
            f"<t:Message>{text}</t:Message></t:InternalReply></t:OofSettings></m:GetUserOofSettingsResponse>").encode())

    def inhalte(self):
        return [(o, a) for o, was, a in self.aufrufe if was != "GetFolder"]


def _zugang(org):
    return {"EWS_ONPREM_URL": URL[org], "EWS_ONPREM_KONTO": f"FIRMA{org}\\svc", "EWS_ONPREM_KENNWORT": f"kennwort-{org}"}


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    w = Welt()
    monkeypatch.setattr(ews_onprem, "_senden", w.senden)
    monkeypatch.setattr(exo_mailboxes, "_cache", [
        {"guid": G_MAX, "primary": MAX, "addresses": [MAX, "max@firma.at"], "type": "MailUser", "display_name": "Max"},
        {"guid": G_ERIKA, "primary": ERIKA, "addresses": [ERIKA], "type": "MailUser", "display_name": "Erika"}])
    settings_store.update({**_zugang("A"), "HYBRID_POSTFAECHER": True, "REINJECT_MODE": "smtp"})
    settings_store.aendern("MAILBOX_CONFIG", lambda _: {
        G_MAX: {"primary": MAX, "sig": True, "hybrid": True}, G_ERIKA: {"primary": ERIKA, "sig": True, "hybrid": True}})
    return w


@pytest.fixture
def zwei(welt):
    """Organisation A (die erste) und B; Max liegt in A, Erika in B."""
    welt.b = eo.hinzufuegen("Firma B")
    eo.schreiben(_zugang("B"), welt.b)
    welt.postfaecher["A"][MAX] = (G_MAX, "Max ist weg")
    welt.postfaecher["B"][ERIKA] = (G_ERIKA, "Erika ist weg")
    return welt


def _unklar(adresse):
    with pytest.raises(ews_onprem.EwsFehler) as e:
        ews_onprem.oof_lesen(adresse)
    assert e.value.code == "organisation" and not e.value.ausfall
    return e.value.detail


# ── Eine Organisation: nichts ändert sich ─────────────────────────────────────

def test_eine_organisation_ohne_nachweis_und_ohne_zusaetzlichen_aufruf(welt):
    welt.postfaecher["A"][MAX] = (G_ALT, "weg")            # fremde Kennung: ohne zweite Organisation ohne Belang
    assert ews_onprem.oof_lesen(MAX)["intern"] == "weg"
    assert welt.aufrufe == [("A", "GetUserOofSettings", MAX)]
    assert not eo.nachweis_noetig() and not eo._DB.exists() and eo.zusatz() == ""


# ── Zuordnung ─────────────────────────────────────────────────────────────────

def test_jedes_postfach_geht_in_seine_organisation(zwei):
    assert ews_onprem.oof_lesen(MAX)["intern"] == "Max ist weg"
    assert ews_onprem.oof_lesen(ERIKA)["intern"] == "Erika ist weg"
    assert zwei.inhalte() == [("A", MAX), ("B", ERIKA)]
    zwei.aufrufe.clear()
    ews_onprem.oof_lesen(MAX)
    assert zwei.aufrufe == [("A", "GetUserOofSettings", MAX)], "der Nachweis ist gemerkt"


def test_gleiche_adresse_in_beiden_organisationen_die_kennung_entscheidet(zwei):
    """In A liegt unter Erikas Adresse noch ein anderes Postfach. Es wird nie gelesen."""
    zwei.postfaecher["A"][ERIKA] = (G_ALT, "VERTRAULICH aus A")
    assert ews_onprem.oof_lesen(ERIKA)["intern"] == "Erika ist weg"
    assert zwei.inhalte() == [("B", ERIKA)]


def test_nur_ein_fremdes_postfach_unter_der_adresse_ergibt_keinen_zugriff(zwei):
    del zwei.postfaecher["B"][ERIKA]
    zwei.postfaecher["A"][ERIKA] = (G_ALT, "VERTRAULICH aus A")
    assert "anderes Postfach" in _unklar(ERIKA) and zwei.inhalte() == []


def test_zwei_organisationen_mit_derselben_kennung_keine_gewinnt(zwei):
    zwei.postfaecher["A"][ERIKA] = (G_ERIKA, "alt")
    text = _unklar(ERIKA)
    assert "Mehrere Organisationen" in text and "Firma B" in text and zwei.inhalte() == []
    assert eo.bekannt(ERIKA) is None


def test_ohne_kennung_aus_exchange_online_kein_zugriff(zwei):
    zwei.postfaecher["A"]["neu@firma.at"] = (G_ALT, "x")
    assert "ExchangeGuid" in _unklar("neu@firma.at") and zwei.aufrufe == []


def test_unlesbare_ordnerkennung_ist_kein_nachweis(zwei, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "_ordner_id", lambda g: "AAAlAFVzZXIx")
    assert "keine Kennung" in _unklar(MAX) and zwei.inhalte() == []


def test_verweigerter_zugriff_ist_kein_nachweis(zwei):
    zwei.verweigert.add(("B", ERIKA))
    _unklar(ERIKA)
    assert zwei.inhalte() == []


# ── Lebenszyklus ──────────────────────────────────────────────────────────────

def test_umzug_in_die_andere_organisation(zwei):
    ews_onprem.oof_lesen(MAX)
    del zwei.postfaecher["A"][MAX]
    zwei.postfaecher["B"][MAX] = (G_MAX, "jetzt in B")
    with pytest.raises(ews_onprem.EwsFehler, match="ErrorNonExistentMailbox"):
        ews_onprem.oof_lesen(MAX)
    assert ews_onprem.oof_lesen(MAX)["intern"] == "jetzt in B"


def test_andere_adresse_der_anbindung_verlangt_neuen_nachweis(zwei):
    ews_onprem.oof_lesen(ERIKA)
    assert eo.bekannt(ERIKA) == zwei.b
    eo.schreiben({"EWS_ONPREM_KONTO": "anderes"}, zwei.b)
    assert eo.bekannt(ERIKA) == zwei.b, "das Konto bestimmt nicht, welche Organisation antwortet"
    eo.schreiben({"EWS_ONPREM_VERBINDEN": "10.99.0.7"}, zwei.b)
    assert eo.bekannt(ERIKA) is None and eo.bekannte([ERIKA]) == {}


def test_nach_dem_entfernen_gehen_die_postfaecher_an_keine_andere(zwei):
    ews_onprem.oof_lesen(ERIKA)
    zwei.postfaecher["A"][ERIKA] = (G_ALT, "VERTRAULICH aus A")
    eo.entfernen(zwei.b)
    zwei.aufrufe.clear()
    assert eo.alle() == [eo.ERSTE] and eo.nachweis_noetig()
    _unklar(ERIKA)
    assert zwei.inhalte() == [] and ews_onprem.oof_lesen(MAX)["intern"] == "Max ist weg"
    assert "kennwort-B" not in json.dumps(settings_store.get_all())


def test_kennung_einer_organisation_wird_nie_wiederverwendet(zwei):
    eo.entfernen(zwei.b)
    assert eo.hinzufuegen("Firma C") not in (zwei.b, eo.ERSTE)


def test_abwesenheitsseite_kennt_die_neu_angelegte_organisation(zwei, monkeypatch):
    """Zweimal entfernt und neu angelegt (Kennung 4): Übersicht und Setzen gehen in diese Organisation. In der Liste
    steht nur, wer eingeschaltet ist — ein bloß bekannter Hybrid-Nutzer nicht."""
    import asyncio

    import abwesenheit
    import graph_client
    for _ in range(2):
        eo.entfernen(zwei.b)
        zwei.b = eo.hinzufuegen("Firma B")
    eo.schreiben(_zugang("B"), zwei.b)
    assert zwei.b == "4"

    async def _token():
        return "t"
    monkeypatch.setattr(graph_client, "_acquire_token_async", _token)

    def liste():
        return {i["upn"]: i for i in asyncio.run(abwesenheit.status_uebersicht(force=True))["items"]}
    assert liste()[ERIKA]["status"] != "?" and liste()[ERIKA]["zugriff"] is True
    zwei.aufrufe.clear()
    asyncio.run(abwesenheit._ews_patch(ERIKA, {"status": "alwaysEnabled"}, {}))
    assert ("B", "SetUserOofSettings", ERIKA) in zwei.aufrufe and not [a for a in zwei.aufrufe if a[0] == "A"]
    settings_store.aendern("MAILBOX_CONFIG", lambda c: {**c, G_ERIKA: {**c[G_ERIKA], "sig": False}})
    assert set(liste()) == {MAX}


def test_vorlaeufig_solange_eine_organisation_nicht_antwortet(zwei, monkeypatch):
    zwei.aus.add("A")
    zwei.postfaecher["A"][ERIKA] = (G_ERIKA, "alt")
    assert ews_onprem.oof_lesen(ERIKA)["intern"] == "Erika ist weg"
    # A antwortet wieder: Nach Ablauf der Frist zählt auch deren Postfach, und es gibt keinen Zugriff mehr.
    zwei.aus.clear()
    ews_onprem._ausfaelle[eo.ERSTE].clear()
    echt = eo._jetzt
    monkeypatch.setattr(eo, "_jetzt", lambda: echt() + timedelta(seconds=eo.VORLAEUFIG_S + 1))
    assert "Mehrere" in _unklar(ERIKA)


def test_pause_nach_gescheitertem_nachweis_und_ihr_ende(zwei):
    del zwei.postfaecher["B"][ERIKA]
    _unklar(ERIKA)
    n = len(zwei.aufrufe)
    _unklar(ERIKA)
    assert len(zwei.aufrufe) == n, "nicht bei jedem Aufruf alle Organisationen fragen"
    zwei.postfaecher["B"][ERIKA] = (G_ERIKA, "da")
    eo.erneut_versuchen()
    assert ews_onprem.oof_lesen(ERIKA)["intern"] == "da"


def test_ausfall_einer_weiteren_sperrt_genau_diese(zwei):
    ews_onprem.oof_lesen(MAX), ews_onprem.oof_lesen(ERIKA)
    zwei.aus.add("B")
    with pytest.raises(ews_onprem.EwsFehler):
        ews_onprem.oof_lesen(ERIKA)
    zwei.aufrufe.clear()
    with pytest.raises(ews_onprem.EwsFehler, match="übersprungen"):
        ews_onprem.oof_lesen(ERIKA)
    assert zwei.aufrufe == [] and ews_onprem.oof_lesen(MAX)["intern"] == "Max ist weg"


# ── Trennung der Zugänge ──────────────────────────────────────────────────────

def test_ausfall_der_einen_sperrt_die_andere_nicht(zwei):
    ews_onprem.oof_lesen(MAX), ews_onprem.oof_lesen(ERIKA)
    zwei.aus.add("A")
    for _ in range(2):
        with pytest.raises(ews_onprem.EwsFehler) as e:
            ews_onprem.oof_lesen(MAX)
        assert e.value.ausfall
    zwei.aufrufe.clear()
    assert ews_onprem.oof_lesen(ERIKA)["intern"] == "Erika ist weg"
    with pytest.raises(ews_onprem.EwsFehler, match="übersprungen"):
        ews_onprem.oof_lesen(MAX)
    assert zwei.aufrufe == [("B", "GetUserOofSettings", ERIKA)]
    with eo.mit(eo.ERSTE):
        assert ews_onprem.ausfall_stand()["code"] == "verbindung"
    with eo.mit(zwei.b):
        assert ews_onprem.ausfall_stand() == {}


def test_verbindung_testen_nur_fuer_die_gewaehlte_organisation(zwei):
    with eo.mit(zwei.b):
        assert ews_onprem.verbindung_testen(ERIKA)["ok"]
        falsch = ews_onprem.verbindung_testen(MAX)
    assert not falsch["ok"] and "nicht zu Firma B" in falsch["detail"] and ("A", MAX) not in zwei.inhalte()


def test_probe_zugang_geht_nie_an_eine_andere_organisation(zwei, monkeypatch):
    """Ein ausstehendes Dienstkonto von B wird geprüft; dabei fragt der Nachweis auch A."""
    gesehen = []
    echt = zwei.senden

    def senden(ziel, umschlag):
        gesehen.append((ews_onprem._wert(ews_onprem.KEY_URL), ews_onprem._zugang()))
        if ews_onprem._zugang()[0] == "neu":
            return 401, b""
        return echt(ziel, umschlag)
    monkeypatch.setattr(ews_onprem, "_senden", senden)
    with eo.mit(zwei.b):
        ews_onprem.verbindung_testen(ERIKA, zugang=("neu", "geheim-B"))
    assert (URL["B"], ("neu", "geheim-B")) in gesehen
    assert all(z == ("FIRMAA\\svc", "kennwort-A") for u, z in gesehen if u == URL["A"])


def test_kennwoerter_nie_in_ansicht_und_getrennt_abgelegt(zwei):
    sicht = json.dumps(settings_store.public_view())
    assert "kennwort-A" not in sicht and "kennwort-B" not in sicht
    assert "kennwort-B" not in json.dumps(settings_store.get(eo.KEY_WEITERE))
    assert eo.KEY_GEHEIM in settings_store.SECRET_KEYS
    assert eo.wert("EWS_ONPREM_KENNWORT", zwei.b) == "kennwort-B"


def test_jeder_schluessel_der_anbindung_gilt_je_organisation():
    """Ein neuer EWS-Schlüssel, der in keiner Liste steht, gälte still für alle Organisationen."""
    da = {k for k in settings_store.DEFAULTS if k.startswith(("EWS_ONPREM_", "EWS_BEREICH_", "EWS_LDAP_", "NOTBETRIEB_LDAP_", "ORGANISATION_"))}
    assert da | {"_EWS_BEREICH_STAND", "NOTBETRIEB_ONPREM_ZIEL"} == set(eo.FELDER) | set(eo.GEHEIM)


AD = {"NOTBETRIEB_LDAP_SERVER": "ldaps://dc-b.firma.at", "NOTBETRIEB_LDAP_BASIS": "DC=b,DC=at", "NOTBETRIEB_ONPREM_ZIEL": "exchange-b"}


def test_organisation_nur_mit_verzeichnis_aendert_am_exchange_nichts(welt):
    """Sonst verlören Hybrid-Nutzer den Zugriff, solange ihr Nachweis scheitert."""
    welt.postfaecher["A"][MAX] = (G_ALT, "ohne Nachweis gelesen")      # andere Kennung: Mit Nachweispflicht abgewiesen
    b = eo.hinzufuegen("Firma B")
    eo.schreiben(AD, b)
    assert eo.mehrere() and not eo.nachweis_noetig() and not eo._DB.exists()
    assert ews_onprem.oof_lesen(MAX)["intern"] == "ohne Nachweis gelesen" and [a[1] for a in welt.aufrufe] == ["GetUserOofSettings"]
    eo.entfernen(b)
    assert not eo.nachweis_noetig(), "ihre Entfernung auch nicht"
    b = eo.hinzufuegen("Firma B")
    eo.schreiben(_zugang("B"), b)
    assert eo.nachweis_noetig()
    _unklar(MAX)
    eo.schreiben({"EWS_ONPREM_URL": ""}, b)
    assert eo.nachweis_noetig(), "gab es je zwei mit Exchange, bleibt der Nachweis Pflicht"


def test_verzeichnis_und_notfallziel_je_organisation(welt, monkeypatch):
    import domain_routing
    import notbetrieb
    import notbetrieb_anmeldung as na
    monkeypatch.setattr(domain_routing, "ziele", lambda: {"exchange-a": {}, "exchange-b": {}})
    settings_store.update({"NOTBETRIEB_LDAP_SERVER": "ldaps://dc-a.firma.at", "NOTBETRIEB_LDAP_BASIS": "DC=a,DC=at", "NOTBETRIEB_ONPREM_ZIEL": "exchange-a"})
    b = eo.hinzufuegen("Firma B")
    assert na.einstellungen(b) == {"server": "", "basis": "", "ca": "", "domaenen": ""}, "nie der Wert der ersten"
    with eo.mit(b):
        assert not na.eingerichtet() and notbetrieb.onprem_ziel(MAX, b) is None
    eo.schreiben(AD, b)
    assert na.einstellungen()["server"] == "ldaps://dc-a.firma.at" and na.einstellungen(b)["basis"] == "DC=b,DC=at"
    with eo.mit(b):
        assert na.eingerichtet() and notbetrieb.onprem_ziel(MAX, b) == "exchange-b"
    assert notbetrieb.onprem_ziel(MAX, eo.ERSTE) == "exchange-a"


def test_namen_und_hosts_sind_eindeutig(zwei):
    with pytest.raises(ValueError, match="gibt es schon"):
        eo.hinzufuegen(" firma  b ")
    with pytest.raises(ValueError):
        eo.hinzufuegen("")
    assert eo.host_doppelt("https://EXCHANGE-A.firma.at/anders", zwei.b) == eo.name(eo.ERSTE)
    assert eo.host_doppelt(URL["B"], zwei.b) == ""


# ── Zugriffsbereich (Verzeichnis) ─────────────────────────────────────────────

class Ldap:
    def __init__(self, welt, org):
        self.w, self.org = welt, org

    def suchen(self, filt, attribute, **_):
        assert "homeMDB=*" in filt
        aus = []
        for g, mdb in self.w.verzeichnis.get(self.org, {}).items():
            roh = uuid.UUID(g).bytes_le
            if "".join(f"\\{b:02x}" for b in roh) in filt and mdb:
                aus.append({"dn": "CN=x", "msExchMailboxGuid": [roh], "homeMDB": [mdb.encode()]})
        return aus

    def schliessen(self):
        pass


@pytest.fixture
def mit_verzeichnis(zwei, monkeypatch):
    eo.schreiben({"EWS_LDAP_SERVER": "dc-a.firma.at"}, eo.ERSTE)
    eo.schreiben({"EWS_LDAP_SERVER": "dc-b.firma.at"}, zwei.b)

    def verbinden(konto, kennwort):
        org = "A" if ews_bereich._wert(ews_bereich.KEY_LDAP) == "dc-a.firma.at" else "B"
        assert (konto, kennwort) == (f"FIRMA{org}\\svc", f"kennwort-{org}")
        return Ldap(zwei, org)
    monkeypatch.setattr(ews_bereich, "_verbinden", verbinden)
    return zwei


def test_verzeichnis_ordnet_zu_bevor_ews_den_zugriff_erlaubt(mit_verzeichnis):
    w = mit_verzeichnis
    w.verweigert |= {("A", MAX), ("B", ERIKA)}               # noch nicht in der Gruppe
    w.verzeichnis = {"A": {G_MAX: "CN=DB1", G_ERIKA: ""}, "B": {G_ERIKA: "CN=DB2"}}      # in A nur ein Mail-User
    assert eo.alle_zuordnen() == {"neu": 2, "offen": 0}
    assert (eo.bekannt(MAX), eo.bekannt(ERIKA)) == (eo.ERSTE, w.b) and w.aufrufe == []
    for org, soll in ((eo.ERSTE, {MAX}), (w.b, {ERIKA})):
        with eo.mit(org):
            assert ews_bereich.soll_mitglieder() == soll
    assert ews_bereich.soll_alle() == {MAX, ERIKA}


def test_postfach_in_beiden_verzeichnissen_keine_gewinnt(mit_verzeichnis):
    w = mit_verzeichnis
    w.verzeichnis = {"A": {G_ERIKA: "CN=DB1"}, "B": {G_ERIKA: "CN=DB2"}}
    eo.alle_zuordnen()
    assert eo.bekannt(ERIKA) is None and w.inhalte() == []
    with eo.mit(w.b):
        assert ERIKA not in ews_bereich.soll_mitglieder() and ERIKA in ews_bereich.soll_ohne_zuordnung()


def test_uebersicht_zaehlt_und_nennt_die_offenen(zwei):
    del zwei.postfaecher["B"][ERIKA]
    ews_onprem.oof_lesen(MAX), _unklar(ERIKA)
    u = eo.uebersicht()
    assert [(o["name"], o["zahl"]) for o in u["liste"]] == [("exchange-a.firma.at", 1), ("Firma B", 0)]
    assert u["offen_zahl"] == 1 and u["offen"][0]["adresse"] == ERIKA and "Firma B" in u["offen"][0]["grund"]


def test_mengengeruest_5000_postfaecher(mit_verzeichnis, monkeypatch):
    n = 5000
    leute = {f"u{i}@firma.at": str(uuid.UUID(int=10_000 + i)) for i in range(n)}
    monkeypatch.setattr(exo_mailboxes, "_cache", [{"guid": g, "primary": a, "addresses": [a], "type": "MailUser"}
                                                  for a, g in leute.items()])
    settings_store.aendern("MAILBOX_CONFIG", lambda _: {g: {"primary": a, "sig": True, "hybrid": True} for a, g in leute.items()})
    monkeypatch.setattr(ews_bereich, "postfaecher_mit_guids", lambda g: set(g) if eo.aktuelle() == eo.ERSTE else set())
    t = time.monotonic()
    assert eo.alle_zuordnen() == {"neu": n, "offen": 0}
    erst = time.monotonic() - t
    t = time.monotonic()
    assert eo.uebersicht()["liste"][0]["zahl"] == n
    assert erst < 60 and time.monotonic() - t < 5, (erst, time.monotonic() - t)


# ── Kennung aus der EWS-Id ────────────────────────────────────────────────────

def test_kennung_aus_der_ews_id():
    # Beginn einer echten Ordner-Kennung von Exchange SE; die GUID ist durch eine erfundene ersetzt.
    g = "11111111-2222-4333-8444-555555555555"
    assert eo.guid_aus_ews_id(_ordner_id(g)) == g == eo.guid_aus_ews_id(_ordner_id(g.upper()))
    # „33“ in 4333 und „44“ in 8444 sind ebenfalls Paare: mit Zähler dahinter.
    gepackt = b"\x01\x03\x24\x00" + b"11\x06" + b"-" + b"22\x02" + b"-4" + b"33\x01" + b"-8" + b"44\x01" + b"-" + b"55\x0a" + b"\x00\x2e"
    assert eo.guid_aus_ews_id(base64.b64encode(gepackt).decode()) == g


@pytest.mark.parametrize("wert", ["", "kein base64!", "AAAlAFVzZXIx", base64.b64encode(b"\x00\x03\x24\x00zu kurz").decode(),
                                  base64.b64encode(b"\x00\x03\x24\x00" + b"x" * 60).decode(),
                                  base64.b64encode(b"\x02\x03\x24\x00" + G_MAX.encode()).decode(),
                                  base64.b64encode(b"\x01\x05\x05").decode()])
def test_andere_formen_ergeben_keine_kennung(wert):
    assert eo.guid_aus_ews_id(wert) == ""


# ── Oberfläche und Schreibwege ────────────────────────────────────────────────

@pytest.fixture
def seite(zwei, monkeypatch):
    from fastapi.testclient import TestClient
    import health_check
    from webui.app import app
    from webui.deps import _check_auth, _require_admin
    monkeypatch.setattr(health_check, "nach_ews_aenderung", lambda: zwei.aufrufe.append("Nachlauf") or "gestartet")
    monkeypatch.setattr(exo_mailboxes, "list_mailboxes", lambda force=False: [])
    app.dependency_overrides[_check_auth] = app.dependency_overrides[_require_admin] = lambda: "admin"
    with TestClient(app, base_url="https://gw.example", headers={"Origin": "https://gw.example"}) as c:
        yield c
    app.dependency_overrides.clear()


def test_speichern_trifft_nur_die_gewaehlte_organisation(zwei, seite):
    r = seite.post("/settings", json={"EWS_ORGANISATION": zwei.b, "EWS_ONPREM_KONTO": "FIRMAB\\neu", "EWS_ONPREM_KENNWORT": "neu-B"})
    assert r.status_code == 200, r.text
    assert eo.wert("EWS_ONPREM_KONTO", zwei.b) == "FIRMAB\\neu" and eo.wert("EWS_ONPREM_KENNWORT", zwei.b) == "neu-B"
    assert eo.wert("EWS_ONPREM_KONTO") == "FIRMAA\\svc" and "Nachlauf" in zwei.aufrufe
    seite.post("/settings", json={"EWS_ONPREM_KONTO": "FIRMAA\\neu"})
    assert eo.wert("EWS_ONPREM_KONTO", zwei.b) == "FIRMAB\\neu"


@pytest.mark.parametrize("daten, status", [
    ({"EWS_ORGANISATION": "99", "EWS_ONPREM_KONTO": "x"}, 404),
    ({"EWS_ORGANISATION": "2", "LOG_LEVEL": "DEBUG"}, 400),
    ({"EWS_ORGANISATION": "2", "EWS_ONPREM_URL": URL["A"]}, 400),
    ({"EWS_ONPREM_URL": URL["B"]}, 400),
    ({"EWS_ORGANISATION": "2", "EWS_ONPREM_URL": "http://exchange-b.firma.at/x"}, 400),
])
def test_unpassendes_wird_nicht_gespeichert(zwei, seite, daten, status):
    vorher = json.dumps(settings_store.get_all(), sort_keys=True, default=str)
    assert seite.post("/settings", json=daten).status_code == status
    assert json.dumps(settings_store.get_all(), sort_keys=True, default=str) == vorher


def test_bestand_der_organisationen_nicht_ueber_die_einstellungen_aenderbar(zwei, seite):
    seite.post("/settings", json={eo.KEY_WEITERE: {}, eo.KEY_GEHEIM: {}, eo.KEY_NACHWEIS: False})
    assert eo.alle() == ["1", zwei.b] and settings_store.get(eo.KEY_NACHWEIS) is True
    assert eo.wert("EWS_ONPREM_KENNWORT", zwei.b) == "kennwort-B"


def test_seite_zeigt_die_gewaehlte_organisation_ohne_kennwort(zwei, seite):
    a, b = seite.get("/settings/exchange-lokal").text, seite.get(f"/settings/exchange-lokal?org={zwei.b}").text
    assert f'value="{URL["A"]}"' in a and f'value="{URL["B"]}"' in b and f'value="{URL["A"]}"' not in b
    for t in (a, b):
        assert "kennwort-A" not in t and "kennwort-B" not in t and 'id="ews-org"' in t
    assert "ews-org-weg-btn\" type" in b and "ews-org-weg-btn\" type" not in a, "die erste lässt sich nicht entfernen"
    assert seite.get("/settings/exchange-lokal?org=99").status_code == 200


def test_seite_mit_einer_organisation_ohne_auswahl(welt, monkeypatch):
    from fastapi.testclient import TestClient
    from webui.app import app
    from webui.deps import _check_auth, _require_admin
    monkeypatch.setattr(exo_mailboxes, "list_mailboxes", lambda force=False: [])
    app.dependency_overrides[_check_auth] = app.dependency_overrides[_require_admin] = lambda: "admin"
    try:
        t = TestClient(app).get("/settings/exchange-lokal").text
    finally:
        app.dependency_overrides.clear()
    assert 'id="ews-org"' not in t and 'id="ews-org-neu"' in t
    assert 'hidden>\n    <label for="ews-name">' in t, "ohne zweite Organisation kein Namensfeld"


def test_anlegen_testen_zuordnen_entfernen_ueber_die_oberflaeche(zwei, seite):
    assert seite.post("/api/ews-organisation", json={"name": "Firma B"}).status_code == 400
    neu = seite.post("/api/ews-organisation", json={"name": "Firma C"}).json()["id"]
    r = seite.post(f"/api/ews-onprem/test?org={zwei.b}", json={"adresse": MAX}).json()
    assert not r["ok"] and "nicht zu Firma B" in r["error"]
    assert seite.post("/api/ews-onprem/test", json={"adresse": ERIKA}).json()["ok"] is False
    assert seite.post(f"/api/ews-onprem/test?org={zwei.b}", json={"adresse": ERIKA}).json()["ok"] is True
    assert seite.post("/api/ews-organisation/zuordnen", json={}).json()["offen"] == 0
    assert seite.post(f"/api/ews-organisation/entfernen?org={neu}", json={}).json()["ok"] and neu not in eo.alle()
    ohne = seite.post("/api/ews-organisation/entfernen", json={"id": zwei.b})
    assert ohne.status_code == 400 and "?org=" in ohne.json()["detail"] and zwei.b in eo.alle()
    assert "leeren" in seite.post(f"/api/ews-organisation/entfernen?org={eo.ERSTE}", json={}).json()["error"]
    assert seite.get(f"/api/ews-bereich/stand?org={neu}").status_code == 404


def test_aufgabe_nennt_postfach_ohne_zuordnung(zwei):
    import abnahme
    assert abnahme._ews_zuordnung()["zustand"] == abnahme.UNBEKANNT
    del zwei.postfaecher["B"][ERIKA]
    eo.alle_zuordnen()
    p = abnahme._ews_zuordnung()
    assert p["zustand"] == abnahme.OFFEN and ERIKA in p["befund"]
    zwei.postfaecher["B"][ERIKA] = (G_ERIKA, "da")
    eo.erneut_versuchen(), eo.alle_zuordnen()
    assert abnahme._ews_zuordnung()["zustand"] == abnahme.OK


def test_pruefung_je_organisation_nennt_die_betroffene(zwei):
    import abnahme
    eo.schreiben({"EWS_BEREICH_NEU_KONTO": "svc-neu", "EWS_BEREICH_NEU_KENNWORT": "x"}, zwei.b)
    p = abnahme._ews_kontowechsel()
    assert p["zustand"] == abnahme.OFFEN and p["befund"].startswith("Firma B:") and "svc-neu" in p["befund"]
