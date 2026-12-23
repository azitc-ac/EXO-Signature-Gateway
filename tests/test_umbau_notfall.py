"""EXO-Ausfallschutz und SMTP-Relay: was auf der Seite wo steht."""
import re
from pathlib import Path

import pytest

import config
import notbetrieb
import notbetrieb_schluessel
import settings_store
from test_ui_f_fehler import client  # noqa: F401  (Fixture)

RELAY = (Path(__file__).resolve().parent.parent / "app/webui/templates/relay.html").read_text("utf-8")


@pytest.fixture
def seite(client, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    notbetrieb_schluessel.vergessen()
    settings_store.update({"NOTBETRIEB_AKTIV": True, "NOTBETRIEB_AUSGERUFEN": False, "NOTBETRIEB_REGELN": [],
                           "NOTBETRIEB_ONPREM_ZIEL": ""})
    yield lambda: client.get("/notbetrieb").text
    notbetrieb_schluessel.vergessen()


def _teile(html):
    """(Ernstfall, Vorbereiten, Name des offenen Reiters)."""
    e, v = html.index('id="nb-teil-ernstfall"'), html.index('id="nb-teil-vorbereiten"')
    offen = [n for n, i in (("ernstfall", e), ("vorbereiten", v)) if " hidden" not in html[i:html.index(">", i)]]
    assert len(offen) == 1, offen
    assert re.search(rf'id="{offen[0]}"[^>]*aria-selected="true"', html)
    return html[e:v], html[v:html.index("<script>\nconst NB_GRUPPEN")], offen[0]


def _titel(html):
    return re.findall(r'<h2 style="margin-top:0">([^<]+)</h2>', html)


def test_normalbetrieb_oeffnet_vorbereiten_in_der_reihenfolge_der_einrichtung(seite, monkeypatch):
    monkeypatch.setattr(notbetrieb, "onprem_stand", lambda: {"postfaecher": 0, "ohne_ziel": 0, "ziele": {}})
    ernst, vor, offen = _teile(seite())
    assert offen == "vorbereiten"
    assert _titel(ernst) == ["Notfall", "Bereitschaft", "Zurückspielen"]
    assert _titel(vor) == ["1. Verschlüsselung der Kopie", "2. Wie weit die Kopie reicht", "3. Postfachberechtigungen",
                           "4. Anmeldung im Notbetrieb", "5. Webmail auf die Geräte bringen", "6. Kennenlernen und üben",
                           "Post von außen im Notfall"]


def test_nummern_ohne_luecke_mit_zusaetzlichen_karten(seite, monkeypatch):
    monkeypatch.setattr(notbetrieb, "onprem_stand", lambda: {"postfaecher": 2, "ohne_ziel": 0, "ziele": {}})
    monkeypatch.setattr(settings_store, "nur_notbetrieb", lambda: True)
    titel = _titel(_teile(seite())[1])
    assert [int(t.split(".")[0]) for t in titel[:-1]] == list(range(1, 9)), titel


def test_ausgerufen_oeffnet_den_ernstfall_mit_allem_noetigen(seite, monkeypatch):
    monkeypatch.setattr(notbetrieb, "ausgerufen", lambda: True)
    ernst, _vor, offen = _teile(seite())
    assert offen == "ernstfall"
    for kennung in ("nb-ausrufen-btn", "nb-bereit-btn", "nb-zurueck-btn", "nb-eingang-stand"):
        assert f'id="{kennung}"' in ernst, kennung
    assert "/notfall</code>" in ernst
    assert " hidden" not in re.search(r'<div id="nb-eingang-block"([^>]*)>', ernst).group(1)


def test_gesperrte_kopie_wird_im_ernstfall_entsperrt(seite):
    notbetrieb_schluessel.einrichten()
    ernst, vor, offen = _teile(seite())
    assert offen == "vorbereiten" and 'id="nb-verschl-karte"' in vor and 'id="nb-verschl-karte"' not in ernst
    notbetrieb_schluessel.vergessen()
    html = seite()
    ernst, vor, offen = _teile(html)
    assert offen == "ernstfall" and html.count('id="nb-verschl-karte"') == 1
    assert ernst.index('id="nb-verschl-entsperren"') < ernst.index('id="nb-lage"')
    assert _titel(vor)[0] == "1. Wie weit die Kopie reicht"


@pytest.mark.parametrize("aktiv,ausgerufen,kopie,soll", [
    (True, False, "entsperrt", "vorbereiten"), (True, False, "nicht_eingerichtet", "vorbereiten"),
    (True, True, "entsperrt", "ernstfall"), (True, False, "gesperrt", "ernstfall"),
    (False, False, "entsperrt", "ernstfall")])
def test_startreiter(aktiv, ausgerufen, kopie, soll):
    from webui.routen.notbetrieb import start_reiter
    assert start_reiter(aktiv, ausgerufen, kopie) == soll


def test_abweichungen_nur_ohne_eintrag_hinter_erweitert(seite):
    def erweitert():
        return "data-adv" in re.search(r'<div id="nb-abweichungen"([^>]*)>', seite()).group(1)
    assert erweitert()
    settings_store.update({"NOTBETRIEB_REGELN": [{"ziel": "postfach:max@firma.at", "mail": 5, "kal_zurueck": 1, "kal_vor": 1}]})
    assert not erweitert()


def test_relay_geraetekarte_knoepfe_oben_speichern_unten():
    karte = RELAY[RELAY.index("<!-- ── Geräte"):RELAY.index("<!-- ── Abgewiesen")]
    stellen = [karte.index(x) for x in ('id="neu-oeffnen"', 'id="lern-oeffnen"', 'id="neu-bereich"', 'id="lern-bereich"',
                                        'id="geraete-scroll"', 'id="geraete-btn"', 'id="geraete-mehr"')]
    assert stellen == sorted(stellen)
    assert "Vorgelagertes Gateway" not in karte[:karte.index('id="geraete-mehr"')]
    assert "Vorgelagertes Gateway" in karte
