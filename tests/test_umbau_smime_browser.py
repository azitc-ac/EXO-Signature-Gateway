"""S/MIME-Seiten im Browser: sofort speichernde Schalter je Postfach, Bezugswege unter Erweitert, Add-in-Karte."""
import pytest

from test_ui_browser import browser, seite, server  # noqa: F401

import ca_backends
import settings_store
import smime_store

ADRESSE = "max@firma.at"
WEGE = [{"name": "assisted_manual", "label": "Anderweitig besorgen und hier hochladen", "auto": False, "ready": True, "liest_postfach": False},
        {"name": "castle_acme", "label": "CASTLE", "auto": True, "ready": True, "liest_postfach": True},
        {"name": "castle_acme_staging", "label": "Testserver", "auto": True, "ready": True, "liest_postfach": True},
        {"name": "hub:a", "label": "Anbieter A", "auto": True, "ready": True, "hub": True, "umgebung": "prod",
         "preis_text": "19,90 €", "liest_postfach": True}]


@pytest.fixture
def postfach(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    werte = {"MAILBOX_CONFIG": {"g": {"primary": ADRESSE, "smime": True}}, "SMIME_AUTO_ENROLL_CA": "", "SMIME_OPT_AKTIV": False,
             "CA_USER_CONFIG": {ADRESSE: {"backend": "assisted_manual", "portal_url": "https://alt.example/"}}}
    for k, v in werte.items():
        monkeypatch.setitem(settings_store._data, k, v)
    monkeypatch.setattr(smime_store, "list_certs", lambda: [])

    async def wege():
        return [dict(w) for w in WEGE]
    monkeypatch.setattr(ca_backends, "list_backends_aktuell", wege)
    return lambda: settings_store.get("CA_USER_CONFIG")[ADRESSE]


def _offen(seite, **mehr):  # noqa: F811
    pg = seite("/smime", breite=mehr.pop("breite", 1280), **mehr)
    pg.locator(".smime-user .zeile-mehr").click()
    return pg


def test_schalter_speichert_sofort_ohne_halb_getippte_adresse(seite, postfach):  # noqa: F811
    pg = _offen(seite)
    knopf = pg.locator(".lc-portal-btn")
    assert knopf.is_disabled(), "nichts geändert, nichts zu speichern"
    pg.fill(".lc-portal", "https://halb")
    pg.check(".lc-notify")
    pg.locator(".lc-feld", has=pg.locator(".lc-notify")).locator(".lc-stand", has_text="gespeichert").wait_for()
    assert postfach()["notify_user"] is True and postfach()["portal_url"] == "https://alt.example/"
    assert knopf.is_enabled(), "die Adresse ist weiter offen"
    pg.fill(".lc-portal", "https://neu.example/")
    with pg.expect_response("**/api/smime/ca-config/**"):      # der Knopf ist schon während des Speicherns gesperrt
        knopf.click()
    pg.wait_for_function("document.querySelector('.lc-portal-btn').disabled")
    assert postfach()["portal_url"] == "https://neu.example/" and postfach()["notify_user"] is True


def test_abgelehntes_speichern_stellt_auswahl_und_schalter_zurueck(seite, postfach):  # noqa: F811
    pg = _offen(seite)
    pg.route("**/api/smime/ca-config/**", lambda r: r.fulfill(status=500, json={"detail": "Platte voll"}))
    pg.check(".lc-notify")
    pg.locator(".lc-stand", has_text="nicht gespeichert").wait_for()
    assert not pg.locator(".lc-notify").is_checked()
    pg.select_option(".lc-backend", "castle_acme")
    pg.locator(".lc-feld", has=pg.locator(".lc-backend")).locator(".lc-stand", has_text="Platte voll").wait_for()
    assert pg.locator(".lc-backend").input_value() == "assisted_manual"
    assert not pg.locator(".einwilligung").is_visible() and pg.locator(".lc-portal-row").is_visible()


def test_umstellen_zeigt_satz_und_einwilligung_passend_zum_weg(seite, postfach):  # noqa: F811
    pg = _offen(seite)
    assert not pg.locator(".einwilligung").is_visible()
    pg.select_option(".lc-backend", "castle_acme")
    pg.locator(".lc-stand", has_text="gespeichert").first.wait_for()
    assert postfach()["backend"] == "castle_acme"
    assert pg.locator(".einwilligung").is_visible() and "erst vertrauen" in pg.inner_text(".lc-satz")


def test_kostenpflichtiger_weg_bei_automatischer_erneuerung_fragt_nach(seite, postfach, monkeypatch):  # noqa: F811
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {ADRESSE: {"backend": "castle_acme", "auto_renew": True}})
    pg = _offen(seite)
    pg.evaluate("window.confirm = t => { window._frage = t; return false; }")
    pg.select_option(".lc-backend", "hub:a")
    assert "19,90 €" in pg.evaluate("window._frage")
    assert pg.locator(".lc-backend").input_value() == "castle_acme" and postfach()["backend"] == "castle_acme"


def test_automatisch_erneuern_mit_kosten_fragt_vorher(seite, postfach, monkeypatch):  # noqa: F811
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {ADRESSE: {"backend": "hub:a", "auto_renew": False}})
    pg = _offen(seite)
    pg.evaluate("window.confirm = t => { window._frage = t; return false; }")
    pg.locator(".lc-auto-renew").click()
    assert "19,90 €" in pg.evaluate("window._frage")
    assert not pg.locator(".lc-auto-renew").is_checked() and not postfach()["auto_renew"]
    pg.evaluate("window.confirm = () => true")
    pg.locator(".lc-auto-renew").click()
    pg.locator(".lc-stand", has_text="gespeichert").first.wait_for()
    assert postfach()["auto_renew"] is True


def _zertifikat(monkeypatch, tage):
    from datetime import datetime, timedelta
    ablauf = datetime.now() + timedelta(days=tage, hours=2)
    monkeypatch.setattr(smime_store, "list_user_certs", lambda e: [
        {"email": ADRESSE, "is_default": True, "slot_id": "s1", "subject": "CN=Max", "issuer": "CN=CA", "days_left": tage,
         "expiry": ablauf.strftime("%d.%m.%Y"), "warning": tage < 30, "expired": False, "has_local_key": True}])
    monkeypatch.setitem(settings_store._data, "_ERNEUERUNG_ANGEKUENDIGT", {})
    monkeypatch.setitem(settings_store._data, "CERT_ORDER_DAYS", 14)
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {ADRESSE: {"backend": "castle_acme", "auto_renew": False}})
    return lambda rest: (ablauf - timedelta(days=rest)).strftime("%d.%m.%Y")


@pytest.mark.parametrize("breite", [1280, 393])
def test_automatisch_erneuern_nennt_beide_tage(seite, postfach, monkeypatch, breite):  # noqa: F811
    """Der Hinweis steht schon vor dem Einschalten da, die Tage kommen mit dem Haken."""
    tag = _zertifikat(monkeypatch, 90)
    pg = _offen(seite, breite=breite)
    hinweis = pg.inner_text(".lc-auto-opts")
    assert "Automatisch bestellt wird 14 Tage vor Ablauf" in hinweis and "angekündigt 14 Tage vor der Bestellung" in hinweis
    assert "schon jetzt ein neues Zertifikat, klicke oben auf „Zertifikat bestellen“" in hinweis
    zeile = pg.locator(".lc-next-renewal")
    assert not zeile.is_visible()
    pg.check(".lc-auto-renew")
    # Bis zum Ende warten: Ein verspätetes Speichern träfe sonst die Einstellungen des nächsten Tests.
    pg.locator(".lc-auto-opts .lc-stand", has_text="gespeichert").wait_for()
    text = " ".join(zeile.inner_text().split())
    assert text.startswith(f"Ankündigung am {tag(28)}, Bestellung ab {tag(14)}"), text


@pytest.mark.parametrize("breite", [1280, 393])
def test_spaet_einschalten_fragt_sofort_und_sagt_es(seite, postfach, monkeypatch, tmp_path, breite):  # noqa: F811
    import acme_state
    import config
    import einwilligung
    import notification
    from ca_backends.castle_acme import CastleAcmeBackend
    _zertifikat(monkeypatch, 3)
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    gefragt, bestellt = [], []
    monkeypatch.setattr(notification, "send_einwilligung_anfrage", lambda *a, **k: gefragt.append(a[0]) or True)

    async def bestellen(self, email, cfg, extra=None):
        if not einwilligung.liegt_vor(email):
            raise acme_state.EinwilligungFehlt("fehlt")
        bestellt.append(email)
        return True
    monkeypatch.setattr(CastleAcmeBackend, "initiate_renewal", bestellen)
    pg = _offen(seite, breite=breite)
    pg.check(".lc-auto-renew")
    pg.locator(".lc-auto-opts .lc-stand", has_text="Postfachinhaber ist per Mail gefragt").wait_for()
    assert gefragt == [ADRESSE] and bestellt == []
    assert "sobald die Einwilligung vorliegt" in " ".join(pg.inner_text(".lc-next-renewal").split())
    assert "Beim Postfachinhaber angefragt" in pg.inner_text(".einwilligung")
    with pg.expect_navigation():                                   # lädt nach dem Einwilligen neu
        pg.locator(".einwilligung button", has_text="Als Administrator einwilligen").click()
    assert bestellt == [ADRESSE]
    pg.locator(".smime-user .zeile-mehr").click()
    assert "Bestellt am" in pg.inner_text(".lc-next-renewal")


@pytest.mark.parametrize("breite", [393, 1280])
def test_ablehnung_des_inhabers_steht_da_und_laesst_sich_neu_anfragen(seite, postfach, monkeypatch, tmp_path, breite):  # noqa: F811
    import aussenadresse
    import config
    import einwilligung
    import notification
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(aussenadresse, "basis", lambda: "https://gw.example")
    gefragt = []
    monkeypatch.setattr(notification, "send_einwilligung_anfrage", lambda *a, **k: gefragt.append(a[0]) or True)
    postfach()["backend"] = "castle_acme"
    einwilligung.anfrage_beantworten(einwilligung.anfrage_erstellen(ADRESSE, "castle_acme"), zustimmung=False)
    pg = _offen(seite, breite=breite)
    ew = pg.locator(".einwilligung")
    assert "Vom Postfachinhaber abgelehnt am" in ew.inner_text() and ew.is_visible()
    admin = ew.get_by_role("button", name="Als Administrator einwilligen")
    abfangen = "ja => { window.confirm = t => { sessionStorage.frage = t; return ja; }; sessionStorage.frage = ''; }"
    pg.evaluate(abfangen, False)
    admin.click()
    assert "abgelehnt. Trotzdem einwilligen?" in pg.evaluate("sessionStorage.frage") and einwilligung.liegt_vor(ADRESSE) is None
    assert pg.evaluate("document.documentElement.scrollWidth") <= breite
    monkeypatch.setattr(ca_backends, "get_backend", lambda n: type("B", (), {
        "can_auto_renew": lambda s: True, "is_ready": lambda s: True})())
    ew.get_by_role("button", name="Erneut anfragen").click()
    pg.wait_for_function("document.querySelector('.einwilligung')?.dataset.ew === 'angefragt'")
    assert gefragt == [ADRESSE] and einwilligung.zustand(ADRESSE)["zustand"] == "angefragt"
    if not ew.is_visible():
        pg.locator(".smime-user .zeile-mehr").click()
    pg.evaluate(abfangen, True)
    admin.click()
    pg.wait_for_function("document.querySelector('.einwilligung')?.dataset.ew === 'erteilt'")
    assert "Trotzdem einwilligen?" in pg.evaluate("sessionStorage.frage"), "die neue Anfrage lässt das Nein stehen"


@pytest.mark.parametrize("pfad, feld", [("/smime", ".lc-backend"), ("/settings/smime", "#auto-enroll-weg")])
def test_seltene_wege_stehen_am_ende(seite, postfach, pfad, feld):  # noqa: F811
    pg = seite(pfad, breite=1280)
    gruppen = pg.evaluate("""f => [...document.querySelector(f).querySelectorAll('optgroup')]
        .map(g => [g.label, [...g.children].map(o => o.value)])""", feld)
    assert gruppen[-1][0] == "Selten gebraucht" and "castle_acme_staging" in gruppen[-1][1]
    if pfad == "/smime":
        assert pg.locator("#adv-cb-einstellungen").count() == 0


def test_gewaehlter_testserver_bleibt_sichtbar(seite, postfach, monkeypatch):  # noqa: F811
    monkeypatch.setitem(settings_store._data, "CA_USER_CONFIG", {ADRESSE: {"backend": "castle_acme_staging"}})
    pg = _offen(seite)
    assert pg.locator(".lc-backend").input_value() == "castle_acme_staging"


def test_add_in_schalter_erst_nach_dem_einschalten(seite, postfach):  # noqa: F811
    pg = seite("/settings/smime", breite=1280)
    assert not pg.locator("#smime-opt-signieren").is_visible() and not pg.locator("#smime-ereignisse").is_visible()
    pg.check("#smime-opt-aktiv")
    pg.locator("#smime-opt-signieren").wait_for()
    pg.uncheck("#smime-opt-aktiv")
    pg.locator("#smime-opt-signieren").wait_for(state="hidden")


def test_portal_zeigt_firmenname_und_logo_ohne_erweitert(seite, postfach, monkeypatch):  # noqa: F811
    monkeypatch.setitem(settings_store._data, "SECURE_PORTAL_ENABLED", False)
    pg = seite("/settings/smime", breite=1280)
    # Auch ohne Portal: Die Mails an die Administration tragen beides.
    assert pg.locator("#portal-brand-name").is_visible() and pg.get_by_text("Logo hochladen…").is_visible()
    pg.check("#portal-enabled")
    assert pg.locator("#portal-brand-name").is_visible()
    assert not pg.locator("#portal-base-url").is_visible()


@pytest.mark.parametrize("ziel", ["enc-trigger", "smime"])
def test_verweis_auf_erweiterte_stelle_schaltet_sie_ein(seite, postfach, ziel):  # noqa: F811
    pg = seite("/settings/smime#" + ziel, breite=1280)
    assert pg.locator("#" + ziel).is_visible() and pg.locator("#adv-cb-einstellungen").is_checked()


@pytest.mark.parametrize("breite", [393, 1280])
def test_bezug_und_erneuerung_passt_in_die_breite(seite, postfach, breite):  # noqa: F811
    pg = _offen(seite, breite=breite)
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    rechts = pg.evaluate("""() => { const k = document.querySelector('.lifecycle-section'), r = k.getBoundingClientRect().right;
        return [...k.querySelectorAll('select, input, button')].filter(e => e.getClientRects().length)
            .filter(e => e.getBoundingClientRect().right > r).map(e => e.className); }""")
    assert rechts == []


# ── Altlasten: ein Postfach, von dem nur noch ein Zertifikat hier liegt ─────────────────────────────────────────────
@pytest.fixture
def altlast(monkeypatch, tmp_path):
    """Echte Dateien: test@firma.at ist nicht für S/MIME aktiviert, hat aber ein Zertifikat mit allem Zubehör."""
    import acme_state
    import config
    import einwilligung
    import hub_orders
    from test_smime_store import _pfx
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(smime_store, "SMIME_DIR", tmp_path / "smime")
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(hub_orders, "list_pending", lambda: [])
    monkeypatch.setattr(acme_state, "clear_order", lambda e: None)
    for k, v in {"MAILBOX_CONFIG": {"g": {"primary": ADRESSE, "smime": True}, "h": {"primary": "test@firma.at", "sig": True}},
                 "CA_USER_CONFIG": {ADRESSE: {"backend": "castle_acme"}, "test@firma.at": {"backend": "castle_acme"}},
                 "_ERNEUERUNG_ANGEKUENDIGT": {}}.items():
        monkeypatch.setitem(settings_store._data, k, v)
    for a in (ADRESSE, "test@firma.at"):
        smime_store.store_p12_slot(a, _pfx(a)[0], "", andere_adresse=True)
        einwilligung.erteilen(a, "nutzer")
        slot = next((tmp_path / "smime" / a / "certs").iterdir())
        for name in ("chain.pem", "key.pem.bak", "widerrufen.json"):
            (slot / name).write_text("{}")
    return tmp_path / "smime"


@pytest.mark.parametrize("breite", [1280, 393])
def test_altlast_ist_erkennbar_und_laesst_sich_entfernen(seite, altlast, breite):  # noqa: F811
    import einwilligung
    pg = seite("/smime", breite=breite)
    zeile = pg.locator(".smime-user", has_text="test@firma.at")
    assert "S/MIME ist aus" in zeile.inner_text() and zeile.locator("button", has_text="Zertifikat bestellen").count() == 0
    andere = pg.locator(".smime-user", has_text=ADRESSE)
    assert "S/MIME ist aus" not in andere.inner_text() and andere.locator("button", has_text="Entfernen").count() == 0
    with pg.expect_navigation():
        zeile.locator("button", has_text="Entfernen").click()
    assert pg.locator(".smime-user", has_text="test@firma.at").count() == 0
    assert not (altlast / "test@firma.at").exists(), "auch Schlüsselkopie und Kette sind weg"
    assert (altlast / ADRESSE / "certs").is_dir() and einwilligung.liegt_vor(ADRESSE)
    assert settings_store.get("CA_USER_CONFIG") == {ADRESSE: {"backend": "castle_acme"}}
    assert einwilligung.liegt_vor("test@firma.at") is None


def test_entfernen_nur_ohne_smime_und_ohne_laufende_bestellung(altlast, monkeypatch):
    import hub_orders
    from fastapi.testclient import TestClient
    from webui.app import app
    from webui.deps import _require_admin
    monkeypatch.setitem(app.dependency_overrides, _require_admin, lambda: "admin")
    c = TestClient(app)
    assert c.post(f"/api/smime/entfernen/{ADRESSE}").status_code == 409
    monkeypatch.setattr(hub_orders, "list_pending", lambda: [{"email": "Test@firma.at", "order_id": "1"}])
    assert c.post("/api/smime/entfernen/test@firma.at").status_code == 409
    assert (altlast / ADRESSE / "certs").is_dir() and (altlast / "test@firma.at" / "certs").is_dir()


def test_einzelnes_zertifikat_loeschen_laesst_keinen_schluessel_zurueck(altlast):
    slot = smime_store.list_user_certs("test@firma.at")[0]["slot_id"]
    smime_store.delete_cert_slot("test@firma.at", slot)
    assert not (altlast / "test@firma.at").exists()


@pytest.mark.parametrize("breite", [320, 393])
@pytest.mark.parametrize("schalter", [True, False])
def test_zustimmung_auf_der_eigenen_seite_widerrufen(browser, server, breite, schalter):  # noqa: F811
    """Auch ohne die Schalter zum Senden muss sich eine Zustimmung widerrufen lassen."""
    from test_ui_browser import _OPT_AN, _self_kontext
    k = _self_kontext(zustimmung={"am": "27.12.2026", "selbst": True, "abschlussmail": True, "ablauf": "22.01.2027"})
    rufe = []
    ctx = browser.new_context(viewport={"width": breite, "height": 850})
    ctx.route("**/api/self/context", lambda r: r.fulfill(json=k))
    ctx.route("**/api/self/preview*", lambda r: r.fulfill(json={}))
    ctx.route("**/api/addin/senden/optionen", lambda r: r.fulfill(json={**_OPT_AN, "aktiv": schalter}))
    ctx.route("**/api/self/zustimmung/widerrufen", lambda r: rufe.append(r.request.method) or r.fulfill(
        json={"ok": True, "zustimmung": {"widerrufen_am": "03.01.2027"}}))
    pg = ctx.new_page()
    pg.goto(f"{server}/self", wait_until="domcontentloaded")
    pg.locator("#r-smime").click(timeout=10000)
    assert pg.is_visible("#smime-alle") is schalter
    text = pg.inner_text("#zst-karte")
    assert "Ich habe am 27.12.2026 zugestimmt. Der Mailserver darf:" in text and "gesammelt in einer Abschlussmail" in text
    pg.click("#zst-widerrufen")
    assert "gilt weiter bis 22.01.2027. Nach einem Widerruf wird nicht mehr von selbst verlängert." in pg.inner_text("#zst-frage")
    pg.click("#zst-nein")
    assert rufe == [] and pg.is_visible("#zst-widerrufen")
    pg.click("#zst-widerrufen")
    pg.click("#zst-ja")
    pg.locator("#zst-widerrufen-am", has_text="Widerrufen am 03.01.2027.").wait_for()
    assert rufe == ["POST"] and not pg.is_visible("#zst-erteilt")
    assert pg.evaluate("document.documentElement.scrollWidth") <= breite
    ctx.close()


def test_fehlender_vault_schluessel_steht_am_zertifikat(seite, postfach, monkeypatch):  # noqa: F811
    """Zwei Zertifikate, der Schlüssel des neuen fehlt im Vault: nach dem Prüfen sofort und nach dem Neuladen in der Zeile."""
    import keyvault
    z = {"email": ADRESSE, "subject": "CN=Max", "issuer": "CN=CA", "days_left": 90, "expiry": "01.01.2030", "warning": False,
         "expired": False, "has_local_key": False}
    monkeypatch.setattr(smime_store, "list_user_certs", lambda e: [{**z, "slot_id": "neu", "is_default": True, "has_kv_backup": True},
                                                                   {**z, "slot_id": "alt", "is_default": False}])
    monkeypatch.setattr(keyvault, "is_configured", lambda: True)
    monkeypatch.setitem(settings_store._data, "KV_KEY_STATUS", {})
    slots = {"neu": "fehlt", "alt": "vorhanden"}
    pg = seite("/smime", breite=1280, vorher=lambda p: p.route("**/api/smime/kv-status/refresh", lambda r: r.fulfill(
        json={"ok": True, "results": {ADRESSE: {"exists": False, "zustand": "fehlt", "slots": slots}}})))
    pg.locator("#schluesselverwaltung summary").click()
    assert pg.locator("[data-kv-slot]", has_text="Fehlt").count() == 0
    pg.get_by_role("button", name="Key Vault Status prüfen").click()
    pg.locator("#kv-status-result", has_text="2 geprüft · 1 mit Schlüssel im Tresor · 1 ohne").wait_for()
    assert "Fehlt im Key Vault" in pg.locator("[data-kv-slot=neu]").text_content()
    assert "Fehlt" not in pg.locator("[data-kv-slot=alt]").text_content()
    monkeypatch.setitem(settings_store._data, "KV_KEY_STATUS", {ADRESSE: {"slots": slots}})
    pg.reload()
    assert "Fehlt im Key Vault" in pg.locator("[data-kv-slot=neu]").text_content()
