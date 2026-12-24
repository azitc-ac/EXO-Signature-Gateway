"""Hybrid-Postfächer ohne Verbindung zu Exchange lokal (EWS) sind ein unvollständiger Aufbau und
eine dringende Aufgabe — keine Grenze des Add-ins. Ohne die Verbindung gehen Abwesenheit,
Zertifikatsbezug und die Signatur in OWA (lokal) für diese Postfächer nicht."""
import pytest

import abnahme
import aufgaben
import settings_store

PF = {"0f0f0f0f-1111-4222-8333-444444444444": {"primary": "max@firma.at", "hybrid": True, "sig": True}}


@pytest.fixture
def werte(monkeypatch):
    w = {"HYBRID_POSTFAECHER": True, "MAILBOX_CONFIG": dict(PF),
         "EWS_ONPREM_URL": "", "EWS_ONPREM_KONTO": "", "EWS_ONPREM_KENNWORT": ""}
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: w[k] if k in w else alt(k, *a, **kw))
    monkeypatch.setattr(aufgaben, "_eingerichtet", lambda: True)
    aufgaben.vergessen()
    return w


def _offen():
    aufgaben.vergessen()
    return [a for a in aufgaben.offene() if a["kennung"] == "ews-anbindung"]


def test_hybrid_postfach_ohne_verbindung_ist_eine_dringende_aufgabe(werte):
    p = abnahme._ews_anbindung()
    assert p["zustand"] == abnahme.OFFEN and "max@firma.at" in p["befund"] and "0f0f0f0f" not in p["befund"]
    assert "Einstellungen → Exchange lokal" in p["zu_tun"]
    a = _offen()
    assert a and a[0]["dringend"] and a[0]["link"] == "/settings/exchange-lokal#exchange-lokal-ews"


def test_mit_verbindung_keine_aufgabe(werte):
    werte.update(EWS_ONPREM_URL="https://exchange.firma.at/EWS/Exchange.asmx",
                 EWS_ONPREM_KONTO="FIRMA\\svc", EWS_ONPREM_KENNWORT="x")
    assert abnahme._ews_anbindung()["zustand"] == abnahme.OK and not _offen()


def test_ohne_hybrid_nutzer_entfaellt_sie(werte):
    werte["HYBRID_POSTFAECHER"] = False
    assert abnahme._ews_anbindung()["zustand"] == abnahme.ENTFAELLT and not _offen()


def test_reiner_exo_mandant_ist_ok(werte):
    werte["MAILBOX_CONFIG"] = {"g2": {"email": "eva@firma.at", "sig": True}}
    assert abnahme._ews_anbindung()["zustand"] == abnahme.OK and not _offen()


def test_nicht_verarbeitetes_hybrid_postfach_zaehlt_nicht(werte):
    werte["MAILBOX_CONFIG"] = {"g1": {"primary": "max@firma.at", "hybrid": True}}
    assert abnahme._ews_anbindung()["zustand"] == abnahme.OK


def test_hinweis_am_haken_nur_ohne_verbindung():
    t = (settings_store.__file__ and __import__("pathlib").Path(settings_store.__file__).parent
         / "webui/templates/settings_routing.html").read_text(encoding="utf-8")
    assert 'id="hybrid-ohne-ews"' in t
    assert "{% if s.HYBRID_POSTFAECHER is not true or ews_da %}hidden{% endif %}" in t
    assert "h.hidden = !an || !!h.dataset.ewsDa;" in t
