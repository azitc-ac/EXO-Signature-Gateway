"""Notbetrieb-Kopie: Mails, deren Inhalt beim Abruf nicht lesbar war, gehen nicht verloren.

Der Delta-Link rückt nach einer Seite weiter, auch wenn der Inhalt einer Mail nicht kam (HTTP 503/504). Ohne
Vormerkung käme diese Mail nie wieder. Sie wird vorgemerkt, im nächsten Abgleich erneut abgerufen und von der
Abnahme als offen gezeigt, bis sie in der Kopie liegt.
"""
from __future__ import annotations

from datetime import timedelta

import abnahme
import notbetrieb
import notbetrieb_bereitschaft as nbb
from test_notbetrieb import JETZT, MIME, _iso, graph, nb  # noqa: F401

DELTA = "mailFolders/ord-in/messages/delta"


def _delta_mit_n1(graph, empfangen=None):
    graph.seiten[DELTA] = {"value": [
        {"id": "n1", "internetMessageId": "<m1@extern.example>", "receivedDateTime": _iso(empfangen or JETZT),
         "isRead": False}], "@odata.deltaLink": "https://graph/delta?stand=1"}


def _weiter(graph, n: int):
    """Der gemerkte Delta-Link liefert nichts Neues mehr — die Mail käme darüber nie wieder."""
    graph.seiten = {f"stand={n}": {"value": [], "@odata.deltaLink": f"https://graph/delta?stand={n + 1}"}}


def _vorgemerkt():
    with notbetrieb._conn() as conn:
        return [(z["postfach"], z["graph_id"], z["versuche"], z["status"])
                for z in conn.execute("SELECT * FROM nachholen")]


def test_nicht_lesbarer_inhalt_wird_im_naechsten_abgleich_nachgeholt(nb, graph):
    _delta_mit_n1(graph)
    graph.mime_status["n1"] = 504
    erg = notbetrieb.abgleich_alle()
    assert erg["neu"] == 0 and erg["fehler"] == 1 and erg["mails"] == 0
    assert erg["nachholen"] == {"a@firma.at": 1}
    _weiter(graph, 1)
    graph.mime_status.clear()
    graph.mime["n1"] = MIME
    erg = notbetrieb.abgleich_alle()
    assert erg["neu"] == 1 and erg["nachgeholt"] == 1 and erg["mails"] == 1 and erg["nachholen"] == {}
    assert _vorgemerkt() == []
    with notbetrieb._conn() as conn:
        z = conn.execute("SELECT ordner, imid FROM mails WHERE graph_id='n1'").fetchone()
    assert z["ordner"] == "ord-in" and z["imid"] == "<m1@extern.example>"


def test_vormerkung_bleibt_bei_weiterem_fehler_und_zaehlt_versuche(nb, graph):
    _delta_mit_n1(graph)
    graph.mime_status["n1"] = 504
    notbetrieb.abgleich_alle()
    _weiter(graph, 1)
    graph.mime_status["n1"] = 503
    erg = notbetrieb.abgleich_alle()
    assert erg["mails"] == 0 and erg["fehler"] == 1 and erg["nachholen"] == {"a@firma.at": 1}
    assert _vorgemerkt() == [("a@firma.at", "n1", 2, "503")]


def test_404_wird_nicht_vorgemerkt_und_beendet_eine_vormerkung(nb, graph):
    _delta_mit_n1(graph)
    graph.mime_status["n1"] = 404
    erg = notbetrieb.abgleich_alle()
    assert erg["nachholen"] == {} and _vorgemerkt() == []          # die Mail ist in Exchange weg
    notbetrieb._vormerken("a@firma.at", "n2", "ord-in", "", _iso(JETZT), 0, 504)
    graph.mime_status["n2"] = 404
    _weiter(graph, 1)
    notbetrieb.abgleich_alle()
    assert _vorgemerkt() == []


def test_vormerkung_endet_wenn_die_mail_aus_dem_fenster_faellt(nb, graph):
    notbetrieb.abgleich_alle()                                     # legt das Schema an
    notbetrieb._vormerken("a@firma.at", "alt1", "ord-in", "", _iso(JETZT - timedelta(days=400)), 0, 504)
    graph.aufrufe.clear()
    erg = notbetrieb.abgleich_alle()
    assert erg["nachholen"] == {} and _vorgemerkt() == []
    assert not any("/alt1/$value" in a[1] for a in graph.aufrufe)  # gar nicht erst abgerufen


def test_abnahme_kopie_ist_offen_solange_etwas_vorgemerkt_ist(nb, graph):
    _delta_mit_n1(graph)
    graph.mime_status["n1"] = 504
    notbetrieb.abgleich_alle()
    # Auch wenn der letzte Lauf selbst keinen Fehler zählte: Vorgemerktes bleibt sichtbar.
    st = notbetrieb.status()
    st["letzter_lauf"] = {**st["letzter_lauf"], "fehler": 0, "postfaecher_fehler": 0}
    p = nbb._kopie(st)
    assert p["zustand"] == abnahme.OFFEN
    assert "1 Mails fehlen" in p["befund"] and "a@firma.at: 1" in p["befund"]
    _weiter(graph, 1)
    graph.mime_status.clear()
    graph.mime["n1"] = MIME
    notbetrieb.abgleich_alle()
    assert nbb._kopie(notbetrieb.status())["zustand"] == abnahme.OK
