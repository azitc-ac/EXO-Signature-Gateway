"""Einrichtung, Erweitert, Backup, EXO-Ausfallschutz: Anzeigen und Texte passen zum tatsächlichen Zustand."""
from __future__ import annotations

import re

import pytest

import backup_manager
import config
import notbetrieb
import notbetrieb_schluessel
import settings_store
import setup_schritte
from test_seiten import client  # noqa: F401  (Fixture)

FRISCH = {"SETUP_COMPLETE": False, "AZURE_APP_CREATED": False, "EXO_CONNECTOR_CREATED": False, "CLIENT_ID": "",
          "TENANT_DOMAIN": "", "REINJECT_MODE": "smtp", "ADMIN_PASSWORD_HASH": "", "ADDIN_ENABLED": True,
          "PUBLIC_HOSTNAME": "gateway.contoso.example"}


def _setup(client, **werte):  # noqa: F811
    settings_store.update({**FRISCH, **werte})
    r = client.get("/setup", auth=("admin", config.WEBUI_PASSWORD or "admin"), follow_redirects=False)
    assert r.status_code == 200, r.status_code
    return r.text


def _schritt(html, sid):
    m = re.search(r'<div class="wizard-step([^"]*)" id="' + sid + r'".*?(?=<div class="wizard-step|\Z)', html, re.S)
    assert m, sid
    return "done" in m.group(1).split(), m.group(0)


def _flach(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


# ── Betriebsart: erst die Wahl hakt den Schritt ab ───────────────────────────

def test_vorgabe_allein_hakt_die_betriebsart_nicht_ab(client):  # noqa: F811
    fertig, html = _schritt(_setup(client), "step-mode")
    assert not fertig and "Bitte wählen, vorgeschlagen: SMTP Port 25" in html
    assert client.post("/api/setup/modus-gewaehlt").json()["ok"] is True
    fertig, html = _schritt(_setup(client), "step-mode")
    assert fertig and "Bitte wählen" not in html


@pytest.mark.parametrize("werte", [{"SETUP_COMPLETE": True}, {"AZURE_APP_CREATED": True}, {"CLIENT_ID": "x"},
                                   {"EXO_CONNECTOR_CREATED": True}, {"REINJECT_MODE": "graph"}])
def test_bestehende_anlage_bleibt_abgehakt(client, werte):  # noqa: F811
    assert _schritt(_setup(client, **werte), "step-mode")[0]


# ── Verweise im Assistenten ──────────────────────────────────────────────────

def test_verweise_nennen_die_kartentitel(client):  # noqa: F811
    html = _setup(client, REINJECT_MODE="graph_plus", AZURE_APP_CREATED=True, SMIME_ENABLED=True)
    titel = [_flach(t) for t in re.findall(r'<span class="step-title">(.*?)</span>', html, re.S)]
    assert "IMAP-Zugriff einrichten" in titel and "Schritt „IMAP-Zugriff einrichten“" in html
    assert "Schritt IMAP-Zustellung" not in html
    assert "S/MIME – Inbound Transport-Regeln" in titel and "direkt darunter" not in _schritt(html, "step-mode")[1]
    imap = _schritt(html, "step-imap")[1]
    assert f'<a href="#step-4">{setup_schritte.verweis("step-4", "graph_plus")}</a>' in imap and "<em>Berechtigungen →" not in imap
    assert "Anwendungsberechtigungen" in _schritt(html, "step-4")[1]


# ── Add-in-Schritt vor der Anmeldung ─────────────────────────────────────────

def test_addin_schritt_vor_der_anmeldung_neutral(client, monkeypatch):  # noqa: F811
    import health_check
    monkeypatch.setattr(health_check, "katalog_lesen_sync",
                        lambda: pytest.fail("Exchange wird vor der Anmeldung nicht gefragt"))
    seite = _setup(client)
    html = _schritt(seite, "step-addin")[1]
    assert f"Kommt nach {setup_schritte.verweis('step-3', 'smtp')}" in html
    assert re.search(r'id="addin-bereit-stand"[^>]*data-zustand="aus"', html)
    assert "SSO-Login wird fehlschlagen" not in html
    assert "if (k && !k.closest('[hidden]')) addinKatalogLesen()" not in seite
    d = client.post("/api/setup/addin/stand").json()
    assert d["ok"] and d["farbe"] == "aus" and "CLIENT_ID" not in d["text"]


def test_addin_schritt_nach_der_anmeldung_fragt_exchange(client, monkeypatch):  # noqa: F811
    import health_check
    monkeypatch.setattr(health_check, "katalog_lesen_sync", lambda: {"ok": False, "fehler": "Zugriff verweigert"})
    seite = _setup(client, CLIENT_ID="x", TENANT_DOMAIN="contoso.example", AZURE_APP_CREATED=True)
    assert "if (k && !k.closest('[hidden]')) addinKatalogLesen()" in seite
    assert "SSO Redirect URI" in _schritt(seite, "step-addin")[1]
    d = client.post("/api/setup/addin/stand").json()
    assert d["farbe"] == "fehler" and "Zugriff verweigert" in d["text"]


# ── Gateway-Name: eine Stelle erklärt, was eine Änderung bewirkt ─────────────

def test_gateway_name_verspricht_keine_umbenennung(client):  # noqa: F811
    html = _schritt(_setup(client, AZURE_APP_CREATED=True), "step-gateway-name")[1]
    assert 'href="/settings#gateway-name-karte"' in html and "erneutem" not in html
    erweitert = client.get("/settings").text
    assert 'id="gateway-name-karte"' in erweitert
    text = _flach(erweitert[erweitert.index('id="gateway-name-karte"'):])[:900]
    assert "werden nicht umbenannt" in text and "erneutem Ausführen" not in text


# ── Erweitert: reine Haken ohne Knopf ────────────────────────────────────────

@pytest.mark.parametrize("feld", ["graph-smtp-fallback", "ident-graph"])
def test_reiner_haken_speichert_ohne_knopf(client, feld):  # noqa: F811
    settings_store.update({"REINJECT_MODE": "graph"})          # der Ausweichweg steht nur in den Graph-Rückwegen da
    html = client.get("/settings/routing").text + client.get("/relay").text
    assert re.search(r'<input type="checkbox" id="' + feld + r'"[^>]*onchange="', html)
    assert f'data-wache="{feld}"' not in html


# ── Backup ───────────────────────────────────────────────────────────────────

def test_backup_seite_nennt_die_fehlende_kopie(client):  # noqa: F811
    assert backup_manager._ausgeschlossen(("notbetrieb", "schatten.db"))
    html = client.get("/settings/betrieb").text
    liste = html[html.index("Nicht enthalten"):html.index("Mit Passwort schützen", html.index("Nicht enthalten"))]
    assert "Kopie des Ausfallschutzes" in liste and "zurückgespielt" in liste


# ── EXO-Ausfallschutz ────────────────────────────────────────────────────────

@pytest.fixture
def ausfallschutz(client, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    notbetrieb_schluessel.vergessen()
    settings_store.update({"NOTBETRIEB_AKTIV": True, "NOTBETRIEB_AUSGERUFEN": False, "DIREKT_VERSAND_AKTIV": False,
                           "NOTBETRIEB_ONPREM_ZIEL": ""})
    yield lambda: client.get("/notbetrieb").text
    notbetrieb_schluessel.vergessen()


@pytest.mark.parametrize("aktiv", [True, False])
def test_notfall_zeigt_den_stand_des_direktversands(ausfallschutz, monkeypatch, aktiv):
    import direktversand
    monkeypatch.setattr(notbetrieb, "ausgerufen", lambda: True)
    monkeypatch.setattr(direktversand, "aktiv", lambda: aktiv)
    html = ausfallschutz()
    karte = html[html.index('id="nb-lage"'):html.index("Nach der Störung</h3>")]
    text = _flach(karte)
    assert ("externe über den Direktversand" in text) is aktiv
    assert ("Post an externe wartet in der Warteschlange" in text) is not aktiv
    assert ("Direktversand: eingerichtet." in text) is aktiv
    assert ('href="/settings/routing#direkt-status"' in karte) is not aktiv
    assert "Notfall ist ausgerufen" in text and "<strong>Notfall ausrufen</strong>" not in karte


def test_normalbetrieb_nennt_ausrufen_als_ersten_schritt(ausfallschutz):
    html = ausfallschutz()
    assert "<strong>Notfall ausrufen</strong>" in html and "nb-schritt-ausgerufen" not in html


def _block_versteckt(html):
    return " hidden" in re.search(r'<div id="nb-verschl-eingabe-block"([^>]*)>', html).group(1)


def test_passphrase_feld_erst_nach_dem_einrichten(ausfallschutz):
    html = ausfallschutz()
    assert _block_versteckt(html) and 'id="nb-verschl-entsperren"' not in html
    notbetrieb_schluessel.einrichten()
    html = ausfallschutz()
    assert not _block_versteckt(html) and 'id="nb-verschl-entsperren"' not in html
    notbetrieb_schluessel.vergessen()
    html = ausfallschutz()
    assert not _block_versteckt(html)
    assert re.search(r'id="nb-verschl-entsperren"[^>]*>Entsperren</button>', html)


def test_text_zur_kopie_nennt_die_auswahl(ausfallschutz):
    text = _flach(ausfallschutz())
    assert "jedes aktivierten Postfachs" not in text
    assert "jedes Postfachs, das oben gewählt ist" in text
    assert text.index("Welche Postfächer") < text.index("Stand der Kopie")


@pytest.mark.parametrize("stand,ziel,da", [
    ({"postfaecher": 0, "ohne_ziel": 0, "ziele": {}}, "", False),
    ({"postfaecher": 2, "ohne_ziel": 1, "ziele": {}}, "", True),
    ({"postfaecher": 0, "ohne_ziel": 0, "ziele": {}}, "exchange-lokal", True),      # ein Ziel bleibt änderbar
    (None, "", True),                                                                # gesperrt: Zahl unbekannt
])
def test_onprem_karte_nur_wenn_sie_zutrifft(ausfallschutz, monkeypatch, stand, ziel, da):
    def lesen():
        if stand is None:
            raise notbetrieb_schluessel.Gesperrt("gesperrt")
        return stand
    monkeypatch.setattr(notbetrieb, "onprem_stand", lesen)
    settings_store.update({"NOTBETRIEB_ONPREM_ZIEL": ziel})
    html = ausfallschutz()
    assert ('id="nb-onprem-karte"' in html) is da
    assert ("erst nach dem Entsperren" in html) is (stand is None)
