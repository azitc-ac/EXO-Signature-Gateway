"""Einrichtungsassistent: nächster offener Schritt, Abschluss mit Abnahme, eine Adresse, App-Pool nur bei Bedarf."""
from __future__ import annotations

import re

import pytest

import abnahme
import config
import exo_mailboxes
import settings_store
import setup_schritte as ss
from test_seiten import client  # noqa: F401  (Fixture)

FRISCH = {"SETUP_COMPLETE": False, "AZURE_APP_CREATED": False, "EXO_CONNECTOR_CREATED": False, "CLIENT_ID": "",
          "TENANT_DOMAIN": "", "REINJECT_MODE": "smtp", "ADMIN_PASSWORD_HASH": "x", "ADDIN_ENABLED": False,
          "ADDIN_BASE_URL": "", "LE_DOMAIN": "", "PUBLIC_HOSTNAME": "gateway.firma.at", "SMIME_ENABLED": False,
          "SMIME_RULES_CREATED": False, "KEYVAULT_URL": "", "GATEWAY_NAME": "EXO Signature Gateway"}


@pytest.fixture
def seite(client, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    monkeypatch.setattr(exo_mailboxes, "_cache", [])
    settings_store.init()

    def laden(**werte):
        import sso
        from webui.routen import setup as route
        settings_store.update({**FRISCH, **werte})
        monkeypatch.setattr(route, "_get_session_user", lambda r: "admin")
        monkeypatch.setattr("webui.deps._get_session_role", lambda r: sso.ROLE_ADMIN)
        r = client.get("/setup", follow_redirects=False)
        assert r.status_code == 200, r.headers
        return r.text
    laden.client = client
    return laden


def _offen(html):
    return [m.group(1) for m in re.finditer(r'<div class="wizard-step[^>]*?id="(step-[^"]+)"([^>]*)>', html)
            if "data-zu" not in m.group(2) and "hidden" not in m.group(2)]


# ── Der erste offene Schritt ─────────────────────────────────────────────────

def test_betriebsart_steht_vor_dem_zertifikat():
    assert ss.REIHENFOLGE.index("step-mode") < ss.REIHENFOLGE.index("step-le")


def test_optionale_schritte_stehen_am_ende_und_ohne_nummer():
    assert set(ss.REIHENFOLGE[-len(ss.OPTIONAL):]) == ss.OPTIONAL
    assert not ss.OPTIONAL & set(ss.nummern("smtp"))


def test_nur_der_erste_offene_schritt_ist_aufgeklappt(seite):
    assert _offen(seite(ADMIN_PASSWORD_HASH="")) == ["step-1"]
    assert _offen(seite(PUBLIC_HOSTNAME="")) == ["step-2"]
    assert _offen(seite()) == ["step-mode"]


def test_freiwillige_schritte_halten_nicht_auf(seite):
    bis_login = {"step-1", "step-2", "step-mode", "step-bausteine", "step-le"}
    assert ss.aufgeklappt("smtp", False, bis_login) == {"step-gateway-name", "step-3"}
    bis_app = bis_login | {"step-gateway-name", "step-3", "step-4"}
    assert ss.aufgeklappt("smtp", False, bis_app) == {"step-addin", "step-7"}
    assert ss.aufgeklappt("addin", False, bis_app) == {"step-addin", "step-10"}


def test_nach_dem_abschluss_ist_hoechstens_ein_schritt_offen(seite):
    html = seite(SETUP_COMPLETE=True, AZURE_APP_CREATED=True, EXO_CONNECTOR_CREATED=True)
    offen = _offen(html)
    assert len(offen) <= 1 and "step-addin" not in offen      # ausgeschaltetes Add-in ist eine Entscheidung


def test_jeder_schritt_hat_einen_schalter(seite):
    html = seite()
    for sid in ss.REIHENFOLGE:
        assert f'aria-controls="{sid}-inhalt"' in html and f'id="{sid}-inhalt"' in html, sid


def test_key_vault_bleibt_erreichbar_wenn_eingetragen(seite):
    tag = r'id="step-keyvault"([^>]*)>'
    assert "hidden" in re.search(tag, seite()).group(1)
    assert "hidden" not in re.search(tag, seite(KEYVAULT_URL="https://kv.example")).group(1)


# ── Abschluss ────────────────────────────────────────────────────────────────

@pytest.fixture
def bericht(monkeypatch):
    zustaende = {}

    def gesetzt():
        punkte = [abnahme._punkt(p.__name__, zustaende.get(p.__name__, abnahme.OK)) for p in abnahme.PRUEFUNGEN]
        return {"punkte": punkte, "offen": 0, "unbekannt": 0, "bereit": False}
    monkeypatch.setattr(abnahme, "bericht", gesetzt)
    return zustaende


def _abschliessen(seite, **rumpf):
    return seite.client.post("/api/setup/mark-complete", json=rumpf)


@pytest.mark.parametrize("trotzdem", [False, True])
def test_standard_passwort_sperrt_immer(seite, bericht, monkeypatch, trotzdem):
    monkeypatch.setattr(config, "WEBUI_PASSWORD", "admin")
    seite(ADMIN_PASSWORD_HASH="", EXO_CONNECTOR_CREATED=True)
    r = _abschliessen(seite, trotzdem=trotzdem)
    assert r.status_code == 409 and r.json()["schritt"] == "step-1"
    assert not settings_store.get("SETUP_COMPLETE")


def test_offene_pflichtpunkte_brauchen_ein_trotzdem(seite, bericht):
    seite()
    bericht.update(_tls=abnahme.OFFEN, _exchange=abnahme.UNBEKANNT, _signaturvorlage=abnahme.OFFEN)
    r = _abschliessen(seite)
    assert r.status_code == 409 and not settings_store.get("SETUP_COMPLETE")
    assert {p["name"] for p in r.json()["offene_pflicht"]} == {"Zertifikat", "Anmeldung bei Microsoft (nicht prüfbar)", "Exchange-Connector"}
    assert len(r.json()["bericht"]["punkte"]) == len(abnahme.PRUEFUNGEN)
    assert _abschliessen(seite, trotzdem=True).json()["ok"] is True
    assert settings_store.get("SETUP_COMPLETE") is True


@pytest.mark.parametrize("rumpf", [b"", b"[]", b'{"trotzdem": "ja"}'])
def test_nur_ein_echtes_trotzdem_uebergeht_die_pruefung(seite, bericht, rumpf):
    seite()
    assert seite.client.post("/api/setup/mark-complete", content=rumpf).status_code == 409
    assert not settings_store.get("SETUP_COMPLETE")


def test_ohne_offene_pflicht_geht_es_direkt(seite, bericht):
    seite(EXO_CONNECTOR_CREATED=True)
    bericht.update(_signaturvorlage=abnahme.OFFEN)                       # Feinarbeit hält nicht auf
    assert _abschliessen(seite).json()["ok"] is True


def test_addin_modus_braucht_keinen_connector(seite, bericht):
    seite(REINJECT_MODE="addin")
    assert _abschliessen(seite).json()["ok"] is True


def test_abgeschlossene_anlage_bleibt_abgeschlossen(seite, monkeypatch):
    monkeypatch.setattr(config, "WEBUI_PASSWORD", "admin")
    monkeypatch.setattr(abnahme, "bericht", lambda: pytest.fail("keine erneute Prüfung"))
    html = seite(SETUP_COMPLETE=True, ADMIN_PASSWORD_HASH="")
    assert 'id="abschluss-btn"' not in html
    assert _abschliessen(seite).json()["ok"] is True and settings_store.get("SETUP_COMPLETE") is True
    r = seite.client.get("/", follow_redirects=False)
    assert r.headers.get("location") != "/setup"


def test_pflichtpunkte_gibt_es_in_der_abnahme():
    from webui.routen.setup import PFLICHTPUNKTE
    assert set(PFLICHTPUNKTE) <= {p.__name__ for p in abnahme.PRUEFUNGEN}


# ── Eine Adresse ─────────────────────────────────────────────────────────────

def _teil(html, von, bis):
    i = html.index(von)
    return html[i:html.index(bis, i)]


def test_zertifikat_und_addin_zeigen_den_hostnamen(seite):
    html = seite(ADDIN_ENABLED=True)
    for von in ('id="le-adresse"', 'id="addin-adresse"'):
        text = _teil(html, von, "ändern</a>")
        assert "Verwendet <strong>gateway.firma.at</strong>" in text and 'href="#step-2"' in text, von
    assert "https://gateway.firma.at/addin/manifest.xml" in html and "http://testserver/addin/" not in html


def test_abweichende_namen_werden_genannt(seite):
    html = seite(ADDIN_ENABLED=True, LE_DOMAIN="*.firma.at", ADDIN_BASE_URL="https://post.firma.at")
    assert "<strong>*.firma.at</strong>, abweichend" in _teil(html, 'id="le-adresse"', "</p>")
    assert "<strong>https://post.firma.at</strong>, abweichend" in _teil(html, 'id="addin-adresse"', "ändern</a>")


@pytest.mark.parametrize("feld", ["le-domain", "addin-base-url"])
def test_abweichende_namen_stehen_unter_erweitert(seite, feld):
    html = seite()
    davor = html[:html.index(f'id="{feld}"')]
    zeile = davor[davor.rindex('<div class="settings-row"'):]
    assert 'data-adv="einstellungen"' in zeile


# ── App-Pool ─────────────────────────────────────────────────────────────────

def _pool_erweitert(html):
    davor = html[:html.index('id="step-app-pool"')]
    return 'data-adv="einstellungen"' in davor[davor.rindex("<div", 0, davor.rindex("<div")):]


@pytest.mark.parametrize("pool,anzahl,erweitert", [([], 0, True), ([], 5000, True), ([], 6000, False),
                                                   ([{"client_id": "x", "label": "2"}], 3, False)])
def test_pool_nur_bei_bedarf_oder_wenn_schon_genutzt(seite, monkeypatch, pool, anzahl, erweitert):
    from webui.routen import setup as route
    monkeypatch.setattr(route, "_postfachzahl", lambda: anzahl)
    settings_store.aendern("APP_POOL", lambda _: pool)
    html = seite()
    assert _pool_erweitert(html) is erweitert
    assert f'id="poolMailboxCount" value="{anzahl or ""}"' in html


def test_schwelle_passt_zur_rechnung_der_karte():
    """Bei hohem Aufkommen (70 Mails, je zwei Aufrufe) empfiehlt die Karte ab 6.000 Aufrufen in 10 Minuten zwei Apps."""
    from webui.routen.setup import POOL_AB_POSTFAECHERN as n
    assert 0.9 <= n * 70 * 2 / 144 / 6000 <= 1


# ── Betriebsart ──────────────────────────────────────────────────────────────

def test_moduskarten_sagen_wann_sie_passen(seite):
    html = seite()
    for wert in ss.MODI:
        karte = _teil(html, f'id="mode-label-{wert}"', "</details>")
        vorn, technik = karte.split("<details>")
        assert f'<label for="modus-{wert}">' in vorn and "Mehr dazu" in technik, wert
        assert not re.search(r"sendMail|IMAP|send-to-all|587|Connector", vorn), wert


# ── Add-in oder Gateway ──────────────────────────────────────────────────────

WERK = {"sig": "addin", "intern": "addin", "banner": "gateway", "disclaimer": "gateway"}


def _gewaehlt(html):
    return {b: re.search(rf'<select id="bw-{b}".*?</select>', html, re.S).group().split(" selected")[0].rsplit('value="', 1)[1].split('"')[0]
            for b in WERK}


def test_bausteine_werden_ausdruecklich_gefragt(seite):
    seite()
    settings_store.force_update({"_MODUS_GEWAEHLT": True})
    html = seite()
    assert _offen(html) == ["step-bausteine"], "die Vorgabe allein zählt nicht als Antwort"
    assert _gewaehlt(html) == WERK
    r = seite.client.post("/api/setup/bausteine", json={**WERK, "banner": "beide"})
    assert r.status_code == 200
    assert settings_store.get("BAUSTEIN_BANNER_ADDIN") is True and settings_store.get("BAUSTEIN_BANNER_GATEWAY") is True
    assert settings_store.get("BAUSTEIN_SIG_GATEWAY") is False and settings_store.get("ADDIN_ENABLED") is True
    html = seite(ADDIN_ENABLED=True)
    assert "step-bausteine" not in _offen(html)
    assert "Add-in: Signatur, Interne Signatur · Gateway: Disclaimer · Beide: Banner" in html


def test_nur_gateway_laesst_das_addin_aus(seite):
    seite()
    assert seite.client.post("/api/setup/bausteine", json=dict.fromkeys(WERK, "gateway")).status_code == 200
    assert not settings_store.get("ADDIN_ENABLED") and settings_store.get("BAUSTEIN_SIG_GATEWAY") is True


@pytest.mark.parametrize("rumpf", [{}, {**WERK, "sig": ""}, {**WERK, "sig": "niemand"}])
def test_ohne_vollstaendige_wahl_wird_nichts_gespeichert(seite, rumpf):
    seite()
    r = seite.client.post("/api/setup/bausteine", json=rumpf)
    assert r.status_code == 400 and "Signatur" in r.json()["error"]
    assert not settings_store.get("_BAUSTEINE_GEWAEHLT") and not settings_store.get("ADDIN_ENABLED")


def test_abgeschlossene_einrichtung_fragt_nicht_nach(seite):
    assert "step-bausteine" not in _offen(seite(SETUP_COMPLETE=True, AZURE_APP_CREATED=True, EXO_CONNECTOR_CREATED=True))


def test_nur_add_in_kennt_den_schritt_nicht():
    assert "step-bausteine" not in ss.nummern("addin") and "step-bausteine" in ss.nummern("smtp")


def test_addin_schritt_nennt_es_nur_freiwillig_wenn_das_gateway_signiert(seite):
    assert "Die Add-ins sind freiwillig" not in seite()
    assert "Die Add-ins sind freiwillig" in seite(BAUSTEIN_SIG_GATEWAY=True)
