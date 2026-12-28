"""Einrichtungsassistent im Browser: Auf- und Zuklappen, Sprünge auf Anker, Abschluss, Mehr dazu."""
import pytest

import settings_store
from test_ui_browser import browser, seite, server  # noqa: F401  (Fixtures)


@pytest.fixture
def anlage(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store.update({"SETUP_COMPLETE": False, "ADMIN_PASSWORD_HASH": "x", "PUBLIC_HOSTNAME": "gateway.firma.at",
                           "CLIENT_ID": "x", "AZURE_APP_CREATED": True, "TENANT_DOMAIN": "firma.example",
                           "EXO_CONNECTOR_CREATED": True, "ADDIN_ENABLED": True, "SMIME_ENABLED": True})


ANKER = ["step-1", "step-2", "step-le", "step-mode", "step-bausteine", "step-gateway-name", "step-3", "step-4", "step-addin", "step-7",
         "step-smime", "step-10", "step-entra-users", "step-watcher", "step-app-pool", "step-keyvault",
         "addin-hochladen", "addin-knopf", "addin-verfassen", "addin-senden", "addin-powershell", "addin-teams",
         "teams-app-schalter", "exo-auto-ausnahme", "le-domain", "addin-base-url"]


def _vorher(pg):
    pg.route("**/api/setup/addin/stand", lambda r: r.fulfill(json={"ok": True, "farbe": "aus", "text": "–"}))


@pytest.mark.parametrize("breite", [1280, 393])
def test_jeder_anker_oeffnet_seinen_schritt(anlage, seite, breite):  # noqa: F811
    pg = seite("/setup", breite=breite, vorher=_vorher)
    fehler = {}
    for anker in ANKER:
        pg.evaluate("""() => { document.querySelectorAll('.wizard-step').forEach(k => schrittSetzen(k, false));
          document.querySelectorAll('.wizard-step details').forEach(d => d.open = false);
          _toggleAdv('einstellungen', false); history.replaceState(null, '', '/setup'); }""")
        pg.evaluate("a => { location.hash = a; }", anker)
        pg.wait_for_timeout(120)
        lage = pg.evaluate("""a => { const e = document.getElementById(a), r = e && e.getBoundingClientRect();
          const inhalt = e && e.closest('.wizard-step').querySelector('.step-body');
          return e && {sichtbar: e.checkVisibility({contentVisibilityAuto: true}), offen: inhalt.offsetHeight > 0,
                       oben: Math.round(r.top), im_bild: r.top >= 0 && r.top < innerHeight}; }""", anker)
        oben = lage.pop("oben") if lage else None
        if lage != {"sichtbar": True, "offen": True, "im_bild": True}:
            fehler[anker] = (lage, oben)
    assert not fehler, str(fehler)


def test_direkter_aufruf_mit_anker_oeffnet_den_schritt(anlage, seite):  # noqa: F811
    pg = seite("/setup#addin-knopf", breite=1280, vorher=_vorher)
    assert pg.locator("#addin-knopf").is_visible()
    assert not pg.locator("#step-2-inhalt").is_visible()


def test_kopf_klappt_um_und_pruefknopf_nicht(anlage, seite):  # noqa: F811
    pg = seite("/setup", breite=1280, vorher=_vorher)
    pg.route("**/api/setup/verify/connector", lambda r: r.fulfill(json={"ok": True}))
    knopf = pg.locator("#step-7 .schritt-schalter")
    assert knopf.inner_text() == "Ändern" and knopf.get_attribute("aria-expanded") == "false"
    pg.locator("#step-7 .verify-btn").click()
    assert not pg.locator("#step-7-inhalt").is_visible()
    knopf.click()
    assert pg.locator("#step-7-inhalt").is_visible() and knopf.inner_text() == "Zuklappen"
    pg.locator("#step-7 .step-title").click()
    assert not pg.locator("#step-7-inhalt").is_visible() and knopf.inner_text() == "Ändern"


def test_mehr_dazu_waehlt_die_betriebsart_nicht(anlage, seite):  # noqa: F811
    pg = seite("/setup#step-mode", breite=393, vorher=_vorher)
    pg.locator("#mode-label-graph summary").click()
    assert pg.locator("#mode-label-graph details").evaluate("e => e.open")
    assert not pg.locator("#modus-graph").is_checked()
    pg.locator("#mode-label-graph label").click()
    assert pg.locator("#modus-graph").is_checked()


@pytest.mark.parametrize("thema", ["light", "dark"])
def test_abschluss_zeigt_offenes_und_fragt_nach(anlage, seite, thema):  # noqa: F811
    pg = seite("/setup", breite=393, thema=thema, vorher=_vorher)
    gesendet = []

    def antwort(r):
        gesendet.append(r.request.post_data_json)
        if r.request.post_data_json.get("trotzdem"):
            r.fulfill(json={"ok": True})
        else:
            r.fulfill(status=409, json={"ok": False, "error": "Noch offen: Zertifikat", "offene_pflicht": [{"name": "Zertifikat", "zu_tun": "Ausstellen."}],
                      "bericht": {"punkte": [{"name": "TLS-Zertifikat", "zustand": "offen", "befund": "fehlt", "zu_tun": "",
                                              "deckt_nicht": ""}], "offen": 1, "unbekannt": 0, "bereit": False}})
    pg.route("**/api/setup/mark-complete", antwort)
    pg.evaluate("abschlussOeffnen()")
    pg.locator("#abschluss-rueckfrage", has_text="Zertifikat: Ausstellen.").wait_for(timeout=5000)
    assert pg.evaluate("""() => { const r = document.getElementById('abschluss-rueckfrage').getBoundingClientRect();
      return r.top >= 0 && r.bottom <= innerHeight; }"""), "Rückfrage außerhalb des Bildes"
    assert "TLS-Zertifikat" in pg.inner_text("#abnahme-liste")
    assert pg.evaluate("document.documentElement.scrollWidth") <= 393
    with pg.expect_navigation(timeout=10000):
        pg.locator("#abschluss-rueckfrage button", has_text="Trotzdem abschließen").click()
    assert gesendet == [{"trotzdem": False}, {"trotzdem": True}]


# ── Zugeklappte Schritte messen die Seitenprüfungen nicht mit; hier stehen alle offen ────────────────────────────────

@pytest.mark.parametrize("breite", [1280, 393])
def test_alle_schritte_offen_passen_auf_die_seite(anlage, seite, breite):  # noqa: F811
    from test_mobil_alle_seiten import GRENZE_PX, ZEILEN_MIN, ZEILEN_TOLERANZ, _MESSUNG, _ZEILEN_MESSUNG
    pg = seite("/setup", breite=breite, vorher=_vorher)
    pg.evaluate("""() => { _toggleAdv('einstellungen', true); _initAdv('einstellungen');
      document.querySelectorAll('.wizard-step').forEach(k => schrittSetzen(k, true)); }""")
    pg.wait_for_timeout(400)
    assert pg.locator("#step-2-inhalt").is_visible() and pg.locator("#step-app-pool-inhalt").is_visible()
    m = pg.evaluate(_MESSUNG, [GRENZE_PX, ZEILEN_MIN])
    assert not m["ueberlauf"] and not m["gequetscht"], m
    z = pg.evaluate(_ZEILEN_MESSUNG, ZEILEN_TOLERANZ)
    assert not {k: v for k, v in z.items() if isinstance(v, list) and v}, z


def _connector(zustand, **mehr):
    import config
    settings_store.update({"REINJECT_MODE": "graph_plus"})
    settings_store.force_update({"_EINGANG_CONNECTOR": {"zustand": zustand, "name": "EXO Signature Gateway - Inbound", "ip": "192.0.2.7",
                                                        "letzter": "", "grund": "", "fassung": config.VERSION, **mehr}})


@pytest.mark.parametrize("zustand, knopf", [("frei", True), ("benutzt", False), ("unklar", False), ("keiner", False)])
def test_eingangs_connector_knopf_nur_wenn_unbenutzt(anlage, seite, zustand, knopf):  # noqa: F811
    _connector(zustand, letzter="2026-12-20T10:00:00Z", grund="Von der Adresse 192.0.2.7 kamen 90 Mails.")
    pg = seite("/setup#exo-eingang-connector", breite=393, vorher=_vorher)
    assert pg.locator("#eingang-connector-stand").is_visible()
    assert pg.locator("#eingang-connector-btn").count() == int(knopf)


def test_eingangs_connector_entfernen_fragt_nach_und_meldet_den_grund(anlage, seite):  # noqa: F811
    _connector("frei")
    pg = seite("/setup#exo-eingang-connector", breite=1280, vorher=_vorher)
    gesendet = []
    pg.route("**/api/setup/eingang-connector/entfernen", lambda r: (gesendet.append(1), r.fulfill(
        json={"ok": False, "error": "Nicht entfernt. In den letzten Tagen kam noch Post über den Connector."})))
    pg.evaluate("window.confirm = () => false")
    pg.locator("#eingang-connector-btn").click()
    assert not gesendet
    pg.evaluate("window.confirm = () => true")
    pg.locator("#eingang-connector-btn").click()
    pg.wait_for_function("document.getElementById('eingang-connector-result').textContent.includes('kam noch Post')")
    assert gesendet == [1] and pg.locator("#eingang-connector-btn").is_enabled()


@pytest.mark.parametrize("eingerichtet, zugesagt, gespeichert", [(True, False, 0), (True, True, 1), (False, False, 1)])
def test_gateway_name_fragt_auf_eingerichteter_anlage_nach(anlage, seite, eingerichtet, zugesagt, gespeichert):  # noqa: F811
    settings_store.update({"SETUP_COMPLETE": True, "EXO_CONNECTOR_CREATED": eingerichtet, "GATEWAY_NAME": "Alt"})
    pg = seite("/settings", breite=1280)
    gesendet = []
    pg.route("**/settings", lambda r: (gesendet.append(r.request.post_data_json), r.fulfill(json={"ok": True}))
             if r.request.method == "POST" else r.fallback())
    pg.evaluate("z => { window.gefragt = ''; window.confirm = t => { window.gefragt = t; return z; }; }", zugesagt)
    pg.locator("#gateway-name").fill("Neu")
    pg.locator("#gateway-name-btn").click()
    pg.wait_for_timeout(300)
    assert len(gesendet) == gespeichert and ("wirkt nicht mehr" in pg.evaluate("window.gefragt")) is eingerichtet


@pytest.mark.parametrize("breite", [1280, 393])
def test_add_in_oder_gateway_waehlen(anlage, seite, breite):  # noqa: F811
    settings_store.update({"CLIENT_ID": "", "AZURE_APP_CREATED": False, "EXO_CONNECTOR_CREATED": False, "ADDIN_ENABLED": False,
                           "BAUSTEIN_SIG_GATEWAY": False})
    pg = seite("/setup#step-bausteine", breite=breite, vorher=_vorher)
    assert pg.is_visible("#bw-hinweis") and pg.inner_text("#bw-was") == "Signatur"
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    for b in ("sig", "intern"):
        pg.select_option(f"#bw-{b}", "beide")
    assert not pg.is_visible("#bw-hinweis")
    pg.select_option("#bw-intern", "addin")
    pg.select_option("#bw-banner", "addin")
    assert pg.inner_text("#bw-was") == "interne Signatur und Banner"
    pg.select_option("#bw-intern", "beide")
    pg.select_option("#bw-banner", "gateway")
    pg.select_option("#bw-sig", "addin")
    assert pg.inner_text("#bw-was") == "Signatur"
    with pg.expect_navigation():
        pg.click("#bw-btn")
    assert settings_store.get("BAUSTEIN_SIG_GATEWAY") is False and settings_store.get("BAUSTEIN_INTERN_GATEWAY") is True
    assert settings_store.get("ADDIN_ENABLED") is True
    assert "Add-in: Signatur" in pg.inner_text("#step-bausteine .step-status")


@pytest.mark.parametrize("schema, art", [("999", "warn"), (str(settings_store.SETTINGS_SCHEMA_VERSION), "success")])
def test_import_warnung_bleibt_stehen(anlage, seite, tmp_path, monkeypatch, schema, art):  # noqa: F811
    import config
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path / "vorlagen"))
    datei = tmp_path / "k.xml"
    datei.write_text(f'<exo-signature-config version="9.9.9" schema="{schema}"><setting key="LOG_LEVEL" value="INFO"/></exo-signature-config>')
    pg = seite("/settings/betrieb", breite=1280)
    pg.evaluate("window._geladen = 1")
    pg.locator('input[type=file][accept*="xml"]').set_input_files(str(datei))
    kasten = pg.locator(f"#import-result.{art}")
    kasten.wait_for(state="attached")
    pg.wait_for_timeout(2200)
    if art == "warn":
        assert "neueren Fassung (9.9.9" in kasten.text_content() and pg.evaluate("window._geladen") == 1
    else:
        assert pg.evaluate("window._geladen") is None, "ohne Warnung lädt die Seite neu"
