"""Einrichtungsassistent: Schritte als EINE Quelle, Add-in-Schritt vorn, Stand der Bereitstellung.

Invarianten:
* Jeder Schritt der Seite steht in setup_schritte.SCHRITTE, in dieser Reihenfolge,
  und ist je Betriebsart genau dort sichtbar (nicht `hidden`), wo er zutrifft.
* Der Add-in-Schritt folgt in ALLEN Betriebsarten direkt auf die App-Registrierung.
* Er gilt als erledigt, sobald die Soll-Fassung im Katalog „Integrierte Apps“ gesehen
  wurde; scheitert die Abfrage, bleibt der Stand „unbekannt“ (nichts wird behauptet).
* Der App-Schritt (Zertifikat, Exchange.ManageAsApp, Rolle) hängt von keiner Betriebsart ab.
"""
from __future__ import annotations

import ast
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import addin_verteilung as av
import setup_schritte
import settings_store
from test_seiten import client  # noqa: F401  (Fixture)

WURZEL = Path(__file__).resolve().parent.parent
TAG = re.compile(r'<div class="wizard-step[^>]*?id="(step-[^"]+)"([^>]*)>', re.S)


def _seite(client, monkeypatch, modus, smime=True):
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: modus)
    import config as _cfg
    settings_store.update({"AZURE_APP_CREATED": True, "ADMIN_PASSWORD_HASH": "", "REINJECT_MODE": modus,
                           "SMIME_ENABLED": smime, "SMIME_RULES_CREATED": False, "KEYVAULT_URL": ""})
    r = client.get("/setup", auth=("admin", _cfg.WEBUI_PASSWORD or "admin"), follow_redirects=False)
    assert r.status_code == 200, r.status_code
    return r.text


def _schritte(html):
    return [(m.group(1), " hidden" in m.group(2) or m.group(2).strip().endswith("hidden"))
            for m in TAG.finditer(html)]


@pytest.mark.parametrize("smime", [True, False])
@pytest.mark.parametrize("modus", setup_schritte.MODI)
def test_jeder_schritt_ist_je_modus_richtig_sichtbar(client, monkeypatch, modus, smime):
    schritte = _schritte(_seite(client, monkeypatch, modus, smime))
    assert [s for s, _ in schritte] == setup_schritte.REIHENFOLGE, "Reihenfolge/Menge weicht von SCHRITTE ab"
    for sid, versteckt in schritte:
        assert versteckt == (not setup_schritte.sichtbar(sid, modus, smime)), (modus, sid)


@pytest.mark.parametrize("modus", setup_schritte.MODI)
def test_addin_schritt_folgt_der_app_registrierung(client, monkeypatch, modus):
    ids = [s for s, _ in _schritte(_seite(client, monkeypatch, modus))]
    assert ids.index("step-addin") == ids.index("step-4") + 1
    assert setup_schritte.sichtbar("step-addin", modus)


@pytest.mark.parametrize("modus", setup_schritte.MODI)
def test_nummern_laufen_durch_und_stehen_auf_der_karte(client, monkeypatch, modus):
    """Jeder sichtbare Schritt trägt die Nummer aus der einen Quelle, lückenlos ab 1; optionale tragen keine."""
    html = _seite(client, monkeypatch, modus)
    soll = setup_schritte.nummern(modus, True)
    assert list(soll.values()) == list(range(1, len(soll) + 1))
    for sid, versteckt in _schritte(html):
        kopf = html[html.index(f'id="{sid}"'):].split('class="step-body"')[0]
        nr = re.search(r'<span class="step-badge">(\d+)</span>', kopf)
        assert (int(nr.group(1)) if nr else None) == soll.get(sid), (modus, sid)
        assert (sid in soll) == (not versteckt and sid not in setup_schritte.OPTIONAL), (modus, sid)


@pytest.mark.parametrize("modus", ("smtp", "graph", "graph_plus"))
def test_nur_ausfallschutz_zeigt_keine_schritte_fuer_den_mailfluss(client, monkeypatch, modus):
    """Rolle „Nur EXO-Ausfallschutz“: Connector, Regeln, IMAP, S/MIME, Bausteine und Add-in treffen nicht zu, die
    Nummern laufen ohne sie lückenlos durch."""
    monkeypatch.setattr(settings_store, "nur_notbetrieb", lambda: True)
    html = _seite(client, monkeypatch, modus, smime=True)
    versteckt = {sid for sid, weg in _schritte(html) if weg}
    assert setup_schritte.NICHT_BEI_NUR_AUSFALLSCHUTZ <= versteckt, setup_schritte.NICHT_BEI_NUR_AUSFALLSCHUTZ - versteckt
    for sid, weg in _schritte(html):
        assert weg == (not setup_schritte.sichtbar(sid, modus, True, nur=True)), (modus, sid)
    soll = setup_schritte.nummern(modus, True, nur=True)
    assert list(soll.values()) == list(range(1, len(soll) + 1))
    for sid in soll:
        kopf = html[html.index(f'id="{sid}"'):].split('class="step-body"')[0]
        assert f'<span class="step-badge">{soll[sid]}</span>' in kopf, sid
    assert {"step-4", "step-10", "step-watcher"} <= set(soll)


def test_addin_modus_blendet_den_mailfluss_aus():
    for sid in ("step-7", "step-smime", "step-imap", "step-keyvault"):
        assert not setup_schritte.sichtbar(sid, "addin"), sid
    for modus in ("smtp", "graph", "graph_plus"):
        assert setup_schritte.sichtbar("step-7", modus)


# ── Stand der Bereitstellung ────────────────────────────────────────────────

@pytest.fixture
def katalog(monkeypatch):
    daten = {}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: daten.get(k, settings_store.DEFAULTS.get(k, d)))
    monkeypatch.setattr(settings_store, "force_update", lambda x: daten.update(x))
    return daten


JETZT = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)


def test_bereitstellung_vier_zustaende(katalog):
    assert av.bereitstellung("verfassen", "1.2.3")["zustand"] == av.BEREIT_UNBEKANNT      # nie gelesen
    av.katalog_gelesen("verfassen", "", JETZT)                                              # nicht im Katalog
    assert av.bereitstellung("verfassen", "1.2.3", JETZT)["zustand"] == av.BEREIT_HOCHLADEN
    av.katalog_gelesen("verfassen", "1.2.2", JETZT)                                         # alte Fassung
    assert av.bereitstellung("verfassen", "1.2.3", JETZT)["zustand"] == av.BEREIT_HOCHLADEN
    av.katalog_gelesen("verfassen", "1.2.3", JETZT)
    assert av.bereitstellung("verfassen", "1.2.3", JETZT + timedelta(hours=1))["zustand"] == av.BEREIT_VERTEILUNG
    assert av.bereitstellung("verfassen", "1.2.3", JETZT + timedelta(hours=73))["zustand"] == av.BEREIT_FERTIG


def test_erledigt_ab_verteilung(katalog):
    for z, erwartet in ((av.BEREIT_UNBEKANNT, False), (av.BEREIT_HOCHLADEN, False),
                        (av.BEREIT_VERTEILUNG, True), (av.BEREIT_FERTIG, True)):
        assert av.bereitstellung_erledigt(z) is erwartet, z


def test_schritt_traegt_done_nur_wenn_erledigt(client, monkeypatch):
    from webui.routen import setup as route
    for erledigt in (False, True):
        monkeypatch.setattr(route, "_addin_bereitstellung",
                            lambda e=erledigt: {"zustand": "x", "seit": "", "farbe": "ok", "text": "T", "erledigt": e})
        html = _seite(client, monkeypatch, "smtp")
        tag = re.search(r'<div class="wizard-step([^"]*)" id="step-addin"', html)
        assert tag, "Schritt fehlt"
        assert ("done" in tag.group(1).split()) is erledigt


def test_stand_pruefen_faellt_auf_unbekannt_zurueck(client, monkeypatch, katalog):
    import health_check
    monkeypatch.setattr(health_check, "katalog_lesen_sync", lambda: {"ok": False, "fehler": "keine Anmeldung"})
    katalog.update({"CLIENT_ID": "x", "TENANT_DOMAIN": "contoso.example"})     # Anmeldung erledigt
    katalog["ADDIN_ENABLED"] = True
    katalog["_ADDIN_VERFASSEN_STAND"] = {"version": "1.2.3"}
    av.katalog_gelesen("verfassen", "1.2.3", JETZT)          # alter Katalogstand darf nicht als „fertig“ durchgehen
    d = client.post("/api/setup/addin/stand").json()
    assert d["zustand"] == av.BEREIT_UNBEKANNT and d["erledigt"] is False and "keine Anmeldung" in d["text"]
    monkeypatch.setattr(health_check, "katalog_lesen_sync", lambda: {"ok": True, "fehler": ""})
    d = client.post("/api/setup/addin/stand").json()
    assert d["zustand"] in (av.BEREIT_VERTEILUNG, av.BEREIT_FERTIG) and d["erledigt"] is True


def test_katalog_lesen_meldet_den_fehler_ohne_postfach(monkeypatch):
    import health_check
    monkeypatch.setattr(health_check, "_AUTH_CERT_PATH", WURZEL / "nicht" / "da.pfx")
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {"CLIENT_ID": "x", "TENANT_DOMAIN": "t.example"}.get(k, d))
    erg = health_check.katalog_lesen_sync()
    assert erg["ok"] is False and erg["fehler"]


# ── App-Schritt unabhängig von der Betriebsart ──────────────────────────────

def test_app_schritt_haengt_nicht_von_der_betriebsart_ab():
    quelle = (WURZEL / "app/setup_wizard.py").read_text(encoding="utf-8")
    baum = ast.parse(quelle)
    for name in ("create_app_registration", "_upload_key_credential", "_generate_auth_cert",
                 "_write_auth_pfx", "_assign_exchange_admin_role"):
        fn = next(n for n in baum.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
        text = ast.get_source_segment(quelle, fn)
        for verboten in ("reinject_mode", "addin_modus", "braucht_gateway", "REINJECT_MODE"):
            assert verboten not in text, f"{name} hängt von der Betriebsart ab ({verboten})"
    spec = next(s for s in __import__("setup_wizard")._EXO_PERMISSION_SPECS if s["name"] == "Exchange.ManageAsApp")
    assert "nur_wenn_fn" not in spec, "Exchange.ManageAsApp darf nicht bedingt sein"


# ── Add-in-Schritt: eine Stelle für die Bereitstellung ──────────────────────

def _schritt_html(html):
    i = html.index('id="step-addin"')
    j = html.index('id="step-7"')
    return html[i:j]


def test_manifest_adresse_des_verfassen_addins_steht_einmal(client, monkeypatch):
    html = _seite(client, monkeypatch, "smtp")
    settings_store.update({"ADDIN_ENABLED": True})
    html = _seite(client, monkeypatch, "smtp")
    schritt = _schritt_html(html)
    adresse = re.search(r"<code[^>]*>(http[^<]*/addin/verfassen/manifest\.xml)</code>", schritt)
    assert adresse, "Handweg zeigt die Manifest-Adresse nicht"
    assert schritt.count("/addin/verfassen/manifest.xml</code>") == 1


def test_haekchen_entfaellt_im_addin_modus(client, monkeypatch):
    settings_store.update({"ADDIN_ENABLED": False})
    assert 'id="addin-enabled"' in _schritt_html(_seite(client, monkeypatch, "smtp"))
    html = _schritt_html(_seite(client, monkeypatch, "addin"))
    assert 'id="addin-enabled"' not in html
    assert 'id="addin-setup" >' in html or 'id="addin-setup" style="display:none"' not in html, \
        "Der Bereich muss im Add-in-Modus sichtbar sein"


def test_modus_speichern_schaltet_das_addin_ein():
    quelle = (WURZEL / "app/webui/templates/setup.html").read_text(encoding="utf-8")
    assert "if (mode === 'addin') werte.ADDIN_ENABLED = true;" in quelle


def test_stand_wird_beim_oeffnen_einmal_abgefragt(client, monkeypatch, katalog):
    settings_store.update({"ADDIN_ENABLED": True})
    katalog.update({"CLIENT_ID": "x", "TENANT_DOMAIN": "contoso.example"})     # Anmeldung erledigt
    html = _seite(client, monkeypatch, "smtp")
    assert "if (k && !k.closest('[hidden]')) addinKatalogLesen()" in html and "DOMContentLoaded" in html
    # Schon gelesen → keine Abfrage beim Öffnen
    from webui.routen import setup as route
    monkeypatch.setattr(route, "_addin_tabelle", lambda base: {"zeilen": [], "noetig": 0, "unbekannt": 0, "gelesen": "heute"})
    monkeypatch.setattr(route, "_addin_bereitstellung",
                        lambda: {"zustand": av.BEREIT_HOCHLADEN, "seit": "", "farbe": "warnung", "text": "T", "erledigt": False,
                                 "dran": True})
    html = _seite(client, monkeypatch, "smtp")
    assert "if (k && !k.closest('[hidden]')) addinKatalogLesen()" not in html


def test_modus_karte_addin_ist_da(client, monkeypatch):
    html = _seite(client, monkeypatch, "addin")
    assert 'name="reinject-mode-wizard" value="addin"' in html
    assert re.search(r'id="mode-label-addin" data-gewaehlt', html)
