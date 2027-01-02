"""Im SMTP-Modus geht die eigene Post des Gateways über den SMTP-Weg, Graph nur als Rückfall.

Der Weg von `notification._graph_send` (alle Benachrichtigungen, Portal-Mails, Berichte) und der
Unzustellbarkeitsmeldung (`handler._send_ndr`) folgt dem Modus des Rückwegs: `smtp` → Zustellweg des
Gateways (reinject.send, ohne Mail.Send), `graph`/`graph_plus` → Graph wie bisher.
"""
import ast
import re
from pathlib import Path

import pytest

import domain_routing
import notification
import reinject
import settings_store

APP = Path(__file__).resolve().parent.parent / "app"


class _GraphZaehler:
    """Ersatz für httpx.Client: zählt Posts und antwortet 202."""
    urls: list = []

    def __init__(self, *a, **kw): pass
    def __enter__(self): return self
    def __exit__(self, *a): return False

    def post(self, url, json=None, headers=None):
        _GraphZaehler.urls.append(url)

        class _A:
            status_code = 202
            text = ""
        return _A()


@pytest.fixture
def lage(monkeypatch):
    _GraphZaehler.urls = []
    wege = []
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "smtp")
    monkeypatch.setattr(domain_routing, "route_fuer_empfaenger", lambda a: domain_routing.EXO)
    monkeypatch.setattr(notification, "_absender_hybrid", lambda s: False)
    monkeypatch.setattr(notification.graph_client, "_acquire_token", lambda: "t")
    monkeypatch.setattr(notification.httpx, "Client", _GraphZaehler)
    monkeypatch.setattr(reinject, "send", lambda von, an, roh, **kw: wege.append((von, an, roh, kw)))
    return wege


def _alle_benachrichtigungen():
    """Jede Funktion in notification.py, die `_graph_send` ruft — samt der Zeile ihres Aufrufs."""
    baum = ast.parse((APP / "notification.py").read_text(encoding="utf-8"))
    namen = []
    for f in ast.walk(baum):
        if isinstance(f, ast.FunctionDef) and f.name != "_graph_send":
            if any(isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_graph_send" for n in ast.walk(f)):
                namen.append(f.name)
    return namen


def test_smtp_modus_keine_graph_post_fuer_eigene_mails(lage):
    assert notification._graph_send("a@firma.example", "Bericht", "<p>x</p>", sender="gw@firma.example")
    assert _GraphZaehler.urls == []
    (von, an, roh, kw), = lage
    assert von == "gw@firma.example" and an == ["a@firma.example"]
    assert kw.get("queue_on_failure") is False, "erst der Versuch ohne Warteschlange, damit der Rückfall greifen kann"
    assert b"X-Sig-Applied" in roh, "Markierung gegen die Schleife über den Transportregeln"


def test_graph_modi_bleiben_bei_graph(lage, monkeypatch):
    for modus in ("graph", "graph_plus"):
        _GraphZaehler.urls = []
        monkeypatch.setattr(settings_store, "reinject_mode", lambda m=modus: m)
        assert notification._graph_send("a@firma.example", "B", "<p>x</p>", sender="gw@firma.example")
        assert len(_GraphZaehler.urls) == 1 and not lage


def test_alle_sendefunktionen_gehen_ueber_denselben_weg():
    """Die Weiche sitzt in EINER Stelle (_versenden, gerufen allein von _graph_send): keine andere Funktion in
    notification.py spricht Graph oder httpx."""
    quelle = (APP / "notification.py").read_text(encoding="utf-8")
    baum = ast.parse(quelle)
    weiche = next(f for f in baum.body if isinstance(f, ast.FunctionDef) and f.name == "_versenden")
    innen = {id(f) for f in ast.walk(weiche) if isinstance(f, ast.FunctionDef)}
    rufer = {f.name for f in ast.walk(baum) if isinstance(f, ast.FunctionDef)
             and any(isinstance(n, ast.Name) and n.id == "_versenden" for n in ast.walk(f))}
    assert rufer == {"_graph_send"}, f"_versenden nur über _graph_send (dort die Zeile im Mail-Protokoll): {rufer}"
    for f in ast.walk(baum):
        if isinstance(f, ast.FunctionDef) and f.name not in ("_graph_send", "_per_graph") and id(f) not in innen:
            benutzt = {n.id for n in ast.walk(f) if isinstance(n, ast.Name)}
            importiert = {a.name for n in ast.walk(f) if isinstance(n, ast.Import) for a in n.names}
            assert not ({"httpx", "graph_reinject"} & (benutzt | importiert)), f.name
            texte = [n.value for n in ast.walk(f) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
            assert not any("/sendMail" in t for t in texte), f.name
            assert "_per_graph" not in benutzt, f"{f.name} umgeht die Weiche in _graph_send"
    assert len(_alle_benachrichtigungen()) >= 20


def test_rueckfall_auf_graph_wenn_smtp_scheitert(lage, monkeypatch, caplog):
    def kaputt(von, an, roh, **kw):
        raise reinject.ZustellungFehlgeschlagen("Zustellung fehlgeschlagen (Smarthost nicht erreichbar)", list(an))
    monkeypatch.setattr(reinject, "send", kaputt)
    with caplog.at_level("WARNING"):
        assert notification._graph_send("a@firma.example", "B", "<p>x</p>", sender="gw@firma.example")
    assert len(_GraphZaehler.urls) == 1
    assert any("Rückfall Graph" in r.getMessage() for r in caplog.records), "der Rückfall wird protokolliert"


def test_kein_rueckfall_bei_unklarem_zustellstatus(lage, monkeypatch):
    """Nach einem Abbruch NACH dem Senden des Inhalts käme die Mail über Graph womöglich doppelt an."""
    aufrufe = []

    def unklar(von, an, roh, **kw):
        aufrufe.append(kw)
        if kw.get("queue_on_failure") is False:
            raise reinject.ZustellungFehlgeschlagen("Zustellung fehlgeschlagen; Zustellstatus unklar: abgebrochen", list(an))
    monkeypatch.setattr(reinject, "send", unklar)
    notification._graph_send("a@firma.example", "B", "<p>x</p>", sender="gw@firma.example")
    assert _GraphZaehler.urls == []
    assert [a.get("queue_on_failure") for a in aufrufe] == [False, True], "danach in die Warteschlange"


def test_ohne_graph_zugang_landet_die_post_in_der_warteschlange(lage, monkeypatch):
    """SMTP-Installation ohne Mail.Send: der Versuch scheitert → Zustellweg mit Warteschlange, kein Verlust."""
    aufrufe = []

    def kaputt(von, an, roh, **kw):
        aufrufe.append(kw)
        if kw.get("queue_on_failure") is False:
            raise reinject.ZustellungFehlgeschlagen("Zustellung fehlgeschlagen (x)", list(an))
    monkeypatch.setattr(reinject, "send", kaputt)
    monkeypatch.setattr(notification.graph_client, "_acquire_token", lambda: None)
    assert notification._graph_send("a@firma.example", "B", "<p>x</p>", sender="gw@firma.example")
    assert _GraphZaehler.urls == [] and [a.get("queue_on_failure") for a in aufrufe] == [False, True]


def test_geroutete_empfaenger_fallen_nie_auf_graph_zurueck(lage, monkeypatch):
    """Ein Empfänger mit eigener Route (Direktversand) darf nie über Graph/Exchange gehen."""
    monkeypatch.setattr(domain_routing, "route_fuer_empfaenger", lambda a: "direkt")

    def kaputt(von, an, roh, **kw):
        raise reinject.ZustellungFehlgeschlagen("x", list(an))
    monkeypatch.setattr(reinject, "send", kaputt)
    notification._graph_send("p@partner.example", "B", "<p>x</p>", sender="gw@firma.example")
    assert _GraphZaehler.urls == []


def test_regel_probe_und_acme_graph_bleiben_bewusst_bei_graph():
    """Die Regelprobe misst den Weg Graph → Transportregel; die ACME-Option „graph“ ist die ausdrückliche Wahl des
    Betreibers (Hybrid-Nutzer werden dort schon umgelenkt). Beides gehört nicht in den Modus-Wechsel."""
    probe = (APP / "regel_probe.py").read_text(encoding="utf-8")
    assert "/sendMail" in probe
    acme = (APP / "acme_state.py").read_text(encoding="utf-8")
    assert re.search(r'if method == "graph":', acme)
