"""Die ab Werk gesetzte Freigabe (CASTLE) lässt sich entfernen: bleibt entfernt, die Rückfrage nennt die Folgen, und ein noch
eingestellter Bezugsweg wird gemeldet."""
import json

import pytest

import abnahme
import aufgaben
import settings_store
import smime_store
import trust_store
from test_ui_browser import browser, seite, server  # noqa: F401
from test_ui_d_fehler import ERWEITERT

CASTLE = next(iter(trust_store.AB_WERK))
SCHLUESSEL = ("TRUSTED_ISSUERS", "TRUST_WERK_ENTFERNT", "SMIME_AUTO_ENROLL_CA", "CA_USER_CONFIG", "MAILBOX_CONFIG")


@pytest.fixture(autouse=True)
def eigener_stand(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    vorher = {k: settings_store.get(k) for k in SCHLUESSEL}
    for k in SCHLUESSEL:
        monkeypatch.setitem(settings_store._data, k, type(settings_store.DEFAULTS[k])())
    yield
    settings_store._data.update(vorher)


def _bezug(monkeypatch, vorgabe="castle_acme"):
    monkeypatch.setitem(settings_store._data, "SMIME_AUTO_ENROLL_CA", vorgabe)
    monkeypatch.setitem(settings_store._data, "MAILBOX_CONFIG", {
        "a@firma.at": {"smime": True}, "b@firma.at": {"smime": True}, "c@firma.at": {"sig": True}, "d@firma.at": {"smime": True}})
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {
        "b@firma.at": {"backend": "castle_acme"}, "d@firma.at": {"backend": "assisted_manual"}})


def test_ab_werk_freigegeben_und_entfernt_bleibt_entfernt_auch_nach_neustart():
    assert CASTLE in trust_store.freigaben()
    assert trust_store.freigabe_zuruecknehmen(CASTLE.lower()) is True
    assert CASTLE not in trust_store.freigaben()
    assert trust_store.freigabe_zuruecknehmen(CASTLE) is False, "schon entfernt"
    assert json.loads(settings_store.SETTINGS_FILE.read_text())["TRUST_WERK_ENTFERNT"] == [CASTLE]
    settings_store.init()                                   # Neustart: Vorgaben plus Datei
    assert CASTLE not in trust_store.freigaben()
    assert trust_store.freigaben_liste() == [
        {"fingerabdruck": CASTLE, "bezeichnung": "CASTLE Platform IRE1", "ab_werk": True, "entfernt": True}]


def test_wieder_freigeben_auch_ueber_ein_wartendes_zertifikat():
    """cert_wartestand ruft dasselbe freigeben(): Der Aussteller darf danach nicht weiter als entfernt gelten."""
    trust_store.freigabe_zuruecknehmen(CASTLE)
    trust_store.freigeben(CASTLE, "CASTLE (freigegeben)")
    assert CASTLE in trust_store.freigaben() and trust_store.werk_entfernt() == set()
    assert trust_store.freigabe_zuruecknehmen(CASTLE) and CASTLE not in trust_store.freigaben()


def test_auch_eine_zusaetzliche_eigene_freigabe_geht_mit(monkeypatch):
    monkeypatch.setitem(settings_store._data, "TRUSTED_ISSUERS", {CASTLE: "von Hand"})
    trust_store.freigabe_zuruecknehmen(CASTLE)
    assert CASTLE not in trust_store.freigaben()


def test_wirkung_auf_die_bewertung(monkeypatch):
    monkeypatch.setattr(trust_store, "wurzeln", lambda *a: {"AA": "Trustcenter"})
    monkeypatch.setattr(trust_store, "abdruck", lambda c: c)
    assert trust_store.bewerten(["BLATT", CASTLE])[0] is True
    trust_store.freigabe_zuruecknehmen(CASTLE)
    assert trust_store.bewerten(["BLATT", CASTLE]) == (False, "Aussteller unbekannt")


def test_folgen_zaehlen_bezugsweg_und_zertifikate(monkeypatch):
    _bezug(monkeypatch)
    monkeypatch.setattr(smime_store, "list_certs", lambda: [
        {"email": "a@firma.at", "issuer": "IRE1, CASTLE Platform", "expired": False}, {"email": "x@firma.at", "issuer": "CASTLE", "expired": True},
        {"email": "d@firma.at", "issuer": "Certum", "expired": False}])
    # a: folgt der Vorgabe, b: eigener Eintrag; c hat kein S/MIME, d einen anderen Weg
    assert trust_store.folgen(CASTLE) == {"vorgabe": True, "postfaecher": 2, "zertifikate": 1}
    assert trust_store.folgen("AB" * 32) is None


def test_aufgabe_nur_solange_beides_nicht_zusammenpasst(monkeypatch):
    assert any(a.pruefung is abnahme._castle_ohne_freigabe for a in aufgaben.AUFGABEN)
    _bezug(monkeypatch)
    assert abnahme._castle_ohne_freigabe()["zustand"] == abnahme.OK
    trust_store.freigabe_zuruecknehmen(CASTLE)
    p = abnahme._castle_ohne_freigabe()
    assert p["zustand"] == abnahme.OFFEN and "als Vorgabe für neue Postfächer und bei 2 Postfächern" in p["befund"]
    _bezug(monkeypatch, vorgabe="")
    assert "eingestellt: bei 1 Postfach." in abnahme._castle_ohne_freigabe()["befund"]
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {})
    assert abnahme._castle_ohne_freigabe()["zustand"] == abnahme.OK


def test_oberflaeche_rueckfrage_entfernen_wieder_freigeben(seite, monkeypatch):  # noqa: F811
    _bezug(monkeypatch)
    pg = seite("/settings/smime", breite=1280)
    pg.evaluate(ERWEITERT)
    # confirm() festhalten statt es zu schließen: erst ablehnen, dann zustimmen.
    pg.evaluate("window._fragen = []; window._ja = false; window.confirm = t => { window._fragen.push(t); return window._ja; }; 0")
    zeile = pg.locator("#aussteller-tbody tr", has_text="CASTLE Platform IRE1")
    knopf = zeile.get_by_role("button", name="Freigabe zurücknehmen")
    knopf.click()
    pg.wait_for_function("window._fragen.length === 1")
    frage = pg.evaluate("window._fragen[0]")
    for satz in ("CASTLE ist als Bezugsweg für neue Postfächer eingestellt.", "2 Postfächer beziehen Zertifikate von CASTLE.",
                 "Bestellen, Erneuern und Signieren funktionieren weiter.", "„Absender nicht bestätigt“"):
        assert satz in frage, frage
    assert CASTLE in trust_store.freigaben(), "abgelehnt heißt unverändert"
    pg.evaluate("window._ja = true")
    knopf.click()
    zeile.get_by_role("button", name="Wieder freigeben").wait_for()
    assert "ab Werk, Freigabe zurückgenommen" in zeile.inner_text() and CASTLE not in trust_store.freigaben()
    zeile.get_by_role("button", name="Wieder freigeben").click()
    knopf.wait_for()
    assert CASTLE in trust_store.freigaben()
    pg.context.close()
