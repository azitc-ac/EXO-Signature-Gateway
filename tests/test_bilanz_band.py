"""Band der Warteschlange „… Mails warten auf dich“: unklarer Zustellstatus, vermutete Schleife, Bilanz-Lücke
(aus der Warteschlange) und doppelt bediente Empfänger (aus dem Mailprotokoll). Das Band steht auf
jeder Seite und verschwindet, sobald nichts mehr aussteht. Testdaten erfunden."""
from types import SimpleNamespace

import aufgaben
import held_mails
from webui import deps

ROH = b"From: a@firma.example\r\nTo: b@firma.example\r\nSubject: Hallo\r\n\r\nText\r\n"


def _seite(monkeypatch):
    monkeypatch.setattr(aufgaben, "offene", lambda: [])
    req = SimpleNamespace(state=SimpleNamespace(user_role="admin", angemeldet=True), url=SimpleNamespace(path="/"))
    return deps.templates.env.get_template("base.html").render(request=req, active="")


def test_ohne_befund_kein_band(monkeypatch):
    assert deps._bilanz_gemeldet() is None
    assert 'id="warteschlange-banner"' not in _seite(monkeypatch)


def test_band_je_grund_und_es_verschwindet_nach_der_entscheidung(monkeypatch):
    ids = [held_mails.hold("a@firma.example", ["b@firma.example"], ROH, reason=g)
           for g in ("zustellstatus_unklar", "schleife_vermutet", "bilanz_luecke")]
    stand = deps._bilanz_gemeldet()
    assert (stand["unklar"], stand["schleife"], stand["luecke"]) == (1, 1, 1)
    html = _seite(monkeypatch)
    assert 'id="warteschlange-banner"' in html and "3 Mails warten auf dich" in html
    assert "1 mit unklarem Zustellstatus" in html and "1 mit vermuteter Schleife" in html
    assert "1 mit einem Empfänger ohne Ergebnis" in html
    assert 'href="/advanced#maintenance"' in html
    for i in ids:                                   # erledigt: gelöscht
        held_mails.delete(i)
    assert deps._bilanz_gemeldet() is None
    assert 'id="warteschlange-banner"' not in _seite(monkeypatch)


def test_andere_gruende_loesen_das_band_nicht_aus():
    held_mails.hold("a@firma.example", ["b@firma.example"], ROH, reason="maintenance")
    assert deps._bilanz_gemeldet() is None


def test_doppelt_kommt_aus_dem_mailprotokoll(monkeypatch):
    import mail_audit
    monkeypatch.setattr(mail_audit, "count_events", lambda **kw: 2 if kw.get("action") == "bilanz_doppelt" else 0)
    assert deps._bilanz_gemeldet()["doppelt"] == 2
    html = _seite(monkeypatch)
    assert "2 Mails doppelt zugestellt" in html and 'href="/mails?ergebnis=bilanz_doppelt"' in html
