"""Notfall-Anmeldung mit zwei Active Directorys an einem Tenant (zwei Firmen, keine Vertrauensstellung nötig).

Geprüft wird, WELCHER Domänencontroller ein Kennwort sieht und welches Postfach danach aufgeht. Testdaten erfunden.
"""
import json
import types

import pytest

import ews_organisation as eo
import notbetrieb
import notbetrieb_anmeldung as nba
import notbetrieb_bereitschaft as nbb
import notbetrieb_rechte
from test_notbetrieb import _ad, graph, nb  # noqa: F401

SID = {"max": "S-1-5-21-1-1-1-1105", "erika": "S-1-5-21-2-2-2-1105", "max_b": "S-1-5-21-2-2-2-1106"}


class Verzeichnisse:
    """{Host: {Anmeldename: (Kennwort, Konto)}}; `gesehen` = jedes Kennwort, das hinausging, samt Host."""

    def __init__(self):
        self.gesehen, self.aus, self.filter = [], set(), []
        max_a = self._konto("NORD", "max", SID["max"], "max@nord.example")
        erika = self._konto("SUED", "erika", SID["erika"], "erika@sued.example")
        max_b = self._konto("SUED", "max", SID["max_b"], "max@sued.example")
        self.konten = {
            "dc.nord.local": {"max@nord.example": ("geheim-a", max_a), "nord\\max": ("geheim-a", max_a)},
            "dc.sued.local": {"erika@sued.example": ("geheim-b", erika), "sued\\erika": ("geheim-b", erika),
                              "sued\\max": ("geheim-c", max_b), "max@sued.example": ("geheim-c", max_b)}}
        # Bind mit der SID ([MS-ADTS] 5.1.1.1.1, Namensform 9): über die SID, die das Konto beim Anlegen hatte.
        self.je_sid = {h: {k[1]["objectSid"][0].lower(): k for k in z.values()} for h, z in self.konten.items()}

    @staticmethod
    def _konto(domaene, name, sid, mail):
        return {"mail": [mail], "userPrincipalName": [mail], "msDS-PrincipalName": [f"{domaene}\\{name}"], "objectSid": [sid]}

    def einsetzen(self, monkeypatch):
        import ldap3
        welt = self

        class Conn:
            closed, entries = True, []

            def __init__(self, host, user=None, password=None, **_k):
                self.host, self.user, self.password, self.result = host, user, password, {"result": 0}
                self.extend = types.SimpleNamespace(standard=types.SimpleNamespace(who_am_i=lambda: "u:" + self.konto["msDS-PrincipalName"][0]))

            def open(self):
                self.closed = self.host in welt.aus

            def bind(self):
                welt.gesehen.append((self.host, self.user, self.password))
                kennwort, self.konto = (welt.konten[self.host].get(self.user.lower())
                                        or welt.je_sid[self.host].get(self.user.lower(), (None, None)))
                self.result = {"result": 0 if kennwort == self.password else 49}
                return kennwort == self.password

            def search(self, _basis, _filter, **_k):
                welt.filter.append(_filter)
                self.entries = [types.SimpleNamespace(entry_attributes_as_dict=self.konto)]

            def unbind(self):
                pass
        monkeypatch.setattr(ldap3, "Connection", Conn)
        monkeypatch.setattr(ldap3, "Server", lambda host, **_k: host)
        monkeypatch.setattr(ldap3, "Tls", lambda **_k: None)


POSTFAECHER = ("max@nord.example", "erika@sued.example", "max@sued.example")


@pytest.fixture
def firmen(nb, graph, monkeypatch):  # noqa: F811
    nb.update({"NOTBETRIEB_LDAP_SERVER": "ldaps://dc.nord.local", "NOTBETRIEB_LDAP_BASIS": "DC=nord,DC=local",
               "NOTBETRIEB_LDAP_DOMAENEN": "NORD", "EWS_ONPREM_NAME": "Nord",
               eo.KEY_WEITERE: {"2": {eo.KEY_NAME: "Süd", "NOTBETRIEB_LDAP_SERVER": "ldaps://dc.sued.local",
                                      "NOTBETRIEB_LDAP_BASIS": "DC=sued,DC=local", "NOTBETRIEB_LDAP_DOMAENEN": "SUED"}}})
    notbetrieb_rechte.speichern(notbetrieb_rechte.parse(json.dumps({"rechte": [], "konten": [
        {"primary": a, "upn": a, "typ": "UserMailbox"} for a in POSTFAECHER]})))
    graph.seiten["/users?$select"] = {"value": [
        _ad("max@nord.example", SID["max"], mail="max@nord.example", proxyAddresses=["smtp:chef@nord.example"]) | {"onPremisesDomainName": "nord.local"},
        _ad("erika@sued.example", SID["erika"], mail="erika@sued.example") | {"onPremisesDomainName": "sued.local"},
        _ad("max@sued.example", SID["max_b"], mail="max@sued.example") | {"onPremisesDomainName": "SUED.local"}]}
    assert notbetrieb.profile_sichern()["ok"]
    w = Verzeichnisse()
    w.einsetzen(monkeypatch)
    w.nb = nb
    return w


@pytest.mark.parametrize("name, kennwort, host, postfach", [
    ("max@nord.example", "geheim-a", "dc.nord.local", "max@nord.example"),
    ("Erika@Sued.example", "geheim-b", "dc.sued.local", "erika@sued.example"),
    ("SUED\\erika", "geheim-b", "dc.sued.local", "erika@sued.example"),
    ("NORD\\max", "geheim-a", "dc.nord.local", "max@nord.example"),
    ("SUED\\max", "geheim-c", "dc.sued.local", "max@sued.example")])
def test_genau_ein_verzeichnis_sieht_das_kennwort(firmen, name, kennwort, host, postfach):
    erg = nba.anmelden(name, kennwort)
    assert erg["ok"] and erg["postfach"] == postfach
    assert [(h, k) for h, _n, k in firmen.gesehen] == [(host, kennwort)]


@pytest.mark.parametrize("name, meldung", [("fremd@extern.example", nba.FALSCH), ("OST\\max", nba.UNKLAR), ("max", nba.UNKLAR)])
def test_nicht_eindeutig_heisst_kein_kennwort_verlaesst_das_gateway(firmen, name, meldung):
    erg = nba.anmelden(name, "geheim-a", "198.51.100.7")
    assert not erg["ok"] and erg["error"] == meldung and firmen.gesehen == []


def test_falsches_kennwort_geht_nicht_an_die_andere_firma(firmen):
    assert not nba.anmelden("max@nord.example", "geheim-c")["ok"]
    assert [h for h, *_ in firmen.gesehen] == ["dc.nord.local"]


def test_ausfall_der_einen_beruehrt_die_andere_nicht(firmen):
    firmen.aus.add("dc.nord.local")
    assert "nicht erreichbar" in nba.anmelden("max@nord.example", "geheim-a")["error"] and firmen.gesehen == []
    assert nba.anmelden("erika@sued.example", "geheim-b")["ok"]


def test_mail_im_ad_gibt_kein_fremdes_postfach(firmen):
    """Wer in Süd `mail` setzen darf, trägt dort eine Adresse von Nord ein. Maßgeblich ist das Konto, das Entra kennt."""
    konto = firmen.konten["dc.sued.local"]["sued\\erika"][1]
    konto["mail"], konto["proxyAddresses"] = ["max@nord.example"], ["SMTP:max@nord.example"]
    assert nba.anmelden("SUED\\erika", "geheim-b")["postfach"] == "erika@sued.example"


def test_konto_aus_vertrauter_domaene_wird_abgewiesen(firmen):
    """Mit Vertrauensstellung lässt der Domänencontroller von Süd auch ein Konto aus Nord zu."""
    firmen.konten["dc.sued.local"]["sued\\max"] = firmen.konten["dc.nord.local"]["nord\\max"]
    firmen.konten["dc.sued.local"]["sued\\max"][1]["msDS-PrincipalName"] = ["SUED\\max"]
    erg = nba.anmelden("SUED\\max", "geheim-a")
    assert not erg["ok"] and erg["error"] == nba.NICHT_ABGEGLICHEN


@pytest.mark.parametrize("sid", [[], ["S-1-5-21-9-9-9-1"], [SID["max_b"]]])
def test_ohne_passende_kennung_kein_zugang(firmen, sid):
    """SID fehlt, ist unbekannt oder gehört zu einem anderen Konto desselben Verzeichnisses."""
    firmen.konten["dc.sued.local"]["erika@sued.example"][1]["objectSid"] = sid
    assert nba.anmelden("erika@sued.example", "geheim-b")["error"] == nba.NICHT_ABGEGLICHEN


def test_zweite_firma_ohne_verzeichnis(firmen):
    firmen.nb[eo.KEY_WEITERE] = {"2": {eo.KEY_NAME: "Süd", "NOTBETRIEB_LDAP_DOMAENEN": "sued.local, SUED"}}
    for name in ("erika@sued.example", "SUED\\erika"):
        assert nba.anmelden(name, "geheim-b")["error"] == nba.NICHT_VORGESEHEN
    assert firmen.gesehen == [] and nba.anmelden("max@nord.example", "geheim-a")["ok"]
    p = nbb._ad_konten()
    assert p["zustand"] == "offen" and "sued.local (2)" in p["befund"], "der Admin erfährt es vor dem Notfall"


def test_bereitschaft_nennt_die_gestoerte_organisation(firmen):
    assert nbb._anmeldung(True)["zustand"] == "ok" and nbb._ad_konten()["zustand"] == "ok"
    firmen.aus.add("dc.sued.local")
    p = nbb._anmeldung(True)
    assert p["zustand"] == "offen" and "Süd: Domänencontroller nicht erreichbar" in p["befund"] and "Nord: Domänencontroller verschl" in p["befund"]


def test_bevor_entra_gelesen_ist_kein_raten(firmen):
    with notbetrieb._conn() as conn:
        conn.execute("DELETE FROM ad_konten")
        conn.execute("DELETE FROM meta WHERE k='ad_konten_gelesen'")
    assert nba.anmelden("max@nord.example", "geheim-a")["error"] == nba.UNKLAR and firmen.gesehen == []
    assert nbb._ad_konten()["zustand"] == "offen"


def test_domaene_gehoert_zur_naechsthoeheren_oder_zu_keiner(firmen):
    f = nba.organisation_der_domaene
    assert (f("nord.local"), f("WERK.nord.local"), f("sued"), f("xnord.local"), f("")) == ("1", "1", "2", None, None)
    firmen.nb[eo.KEY_WEITERE]["2"]["NOTBETRIEB_LDAP_DOMAENEN"] = "werk.nord.local, NORD"
    assert f("werk.nord.local") == "2" and f("nord") is None, "genauer gewinnt, doppelt vergeben gilt nicht"


def test_eine_organisation_entra_vor_mail_im_ad(firmen, caplog):
    """Auch mit einer Organisation gilt die Adresse, die Entra zur SID kennt, nicht `mail` aus dem AD. Ohne Angaben aus
    Entra bleibt es bei mail/UPN aus dem AD."""
    firmen.nb[eo.KEY_WEITERE] = {}
    firmen.konten["dc.nord.local"]["max@nord.example"][1]["mail"] = ["erika@sued.example"]
    firmen.konten["dc.nord.local"]["max@nord.example"][1]["userPrincipalName"] = []
    assert nba.anmelden("max@nord.example", "geheim-a")["postfach"] == "max@nord.example"
    assert "es gilt Entra: max@nord.example" in caplog.text
    with notbetrieb._conn() as conn:
        conn.execute("DELETE FROM ad_konten")
    assert nba.anmelden("max@nord.example", "geheim-a")["ok"]


def test_notfallziel_folgt_der_firma_des_postfachs(firmen, monkeypatch):
    import domain_routing
    monkeypatch.setattr(domain_routing, "ziele", lambda: {"ex-nord": {}, "ex-sued": {}})
    monkeypatch.setattr(domain_routing, "route_fuer", lambda d: domain_routing.EXO)
    firmen.nb["NOTBETRIEB_ONPREM_ZIEL"] = "ex-nord"
    firmen.nb[eo.KEY_WEITERE]["2"]["NOTBETRIEB_ONPREM_ZIEL"] = "ex-sued"
    alle = [*POSTFAECHER, "neu@sued.example"]
    soll = {"max@nord.example": "ex-nord", "erika@sued.example": "ex-sued", "max@sued.example": "ex-sued", "neu@sued.example": None}
    assert notbetrieb.onprem_ziele(alle) == soll and {a: notbetrieb.onprem_ziel(a) for a in alle} == soll
    del firmen.nb[eo.KEY_WEITERE]["2"]["NOTBETRIEB_ONPREM_ZIEL"]
    assert notbetrieb.onprem_ziel("erika@sued.example") is None, "nie das Exchange der anderen Firma"
    firmen.nb[eo.KEY_WEITERE] = {}
    assert notbetrieb.onprem_ziel("neu@sued.example") == "ex-nord", "mit einer Organisation wie bisher"


# ── Oberfläche ────────────────────────────────────────────────────────────────

@pytest.fixture
def seite(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    import settings_store
    from webui.app import app
    from webui.deps import _require_admin
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store.update({"NOTBETRIEB_AKTIV": True, "NOTBETRIEB_LDAP_SERVER": "ldaps://dc.nord.local", "NOTBETRIEB_LDAP_BASIS": "DC=nord,DC=local"})
    app.dependency_overrides[_require_admin] = lambda: "admin"
    yield TestClient(app, base_url="https://testserver", follow_redirects=False)
    app.dependency_overrides.pop(_require_admin, None)


def test_zweite_firma_eintragen_ueber_die_oberflaeche(seite):
    t = seite.get("/notbetrieb").text
    assert 'id="ews-org"' not in t and 'id="ews-org-neu"' in t and 'value="ldaps://dc.nord.local"' in t
    b = seite.post("/api/ews-organisation", json={"name": "Firma Süd"}).json()["id"]
    felder = {"EWS_ORGANISATION": b, "NOTBETRIEB_LDAP_SERVER": "ldaps://dc.sued.local", "NOTBETRIEB_LDAP_BASIS": "DC=sued,DC=local",
              "NOTBETRIEB_LDAP_DOMAENEN": "SUED", "EWS_ONPREM_NAME": "Süd"}
    assert seite.post("/settings", json=felder).json()["ok"]
    assert nba.einstellungen("1")["server"] == "ldaps://dc.nord.local" and nba.einstellungen(b)["domaenen"] == "SUED"
    assert not eo.nachweis_noetig(), "ohne Exchange-Adresse bleibt der Zugriff auf Postfächer, wie er ist"
    t = seite.get(f"/notbetrieb?org={b}").text
    assert 'value="ldaps://dc.sued.local"' in t and 'value="SUED"' in t and "ews-org-weg-btn" in t
    assert 'value="ldaps://dc.nord.local"' in seite.get("/notbetrieb?org=99").text, "veraltetes Lesezeichen"


@pytest.mark.parametrize("domaenen, teil", [("nord.local", "gehört schon zur Organisation"), ("SUED WEST", "kein Domänenname"),
                                            ("(cn=*)", "kein Domänenname")])
def test_domaene_nur_einmal_und_gueltig(seite, domaenen, teil):
    b = seite.post("/api/ews-organisation", json={"name": "Süd"}).json()["id"]
    r = seite.post("/settings", json={"EWS_ORGANISATION": b, "NOTBETRIEB_LDAP_DOMAENEN": domaenen})
    assert r.status_code == 400 and teil in r.json()["error"] and nba.einstellungen(b)["domaenen"] == ""


def test_dieselbe_basis_in_zwei_organisationen(seite):
    b = seite.post("/api/ews-organisation", json={"name": "Süd"}).json()["id"]
    r = seite.post("/settings", json={"EWS_ORGANISATION": b, "NOTBETRIEB_LDAP_BASIS": "dc=Nord, DC=local"})
    assert r.status_code == 400 and "nord.local" in r.json()["error"]
