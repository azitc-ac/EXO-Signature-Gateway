"""Einstellungen im Browser: Anker, Aufdecken, Benachrichtigungen, Ausnahmen, Selbst zustellen, Warteschlange."""
import json

import pytest

import settings_store
from test_ui_browser import browser, seite, server  # noqa: F401


@pytest.fixture()
def einstellungen(monkeypatch, tmp_path):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store.update({"SETUP_COMPLETE": True})
    return settings_store


@pytest.mark.parametrize("alt,pfad,id_", [
    ("/advanced#watchdog", "/settings/betrieb", "watchdog"),
    ("/advanced#quell-ip", "/settings/routing", "quell-ip"),
    ("/advanced#hosts-eintraege", "/settings/routing", "hosts-eintraege"),
    ("/advanced#gateway-name-karte", "/settings", "gateway-name-karte"),
    ("/backup#wiederherstellen", "/settings/betrieb", "wiederherstellen"),
    ("/settings#ews-bereich", "/settings/exchange-lokal", "ews-bereich"),
    ("/settings/dmarc#dmarc-quelle", "/log/dmarc", "dmarc-quelle"),
    ("/settings/routing#weiterleitungsziele", "/settings/routing", "weiterleitungsziele"),
    ("/settings/routing#direktversand-probe", "/settings/routing", "direktversand-probe"),
    ("/settings#notif-dg-external", "/settings", "notif-dg-external"),
])
def test_alter_anker_fuehrt_zur_sichtbaren_stelle(einstellungen, seite, alt, pfad, id_):  # noqa: F811
    einstellungen.force_update({"HYBRID_POSTFAECHER": True, "DIREKT_ENABLED": False})
    pg = seite("/log/warteschlange", breite=1200)
    pg.goto(pg.url.replace("/log/warteschlange", alt))
    pg.wait_for_url("**" + pfad + "#" + id_)
    pg.wait_for_load_state("load")
    pg.wait_for_timeout(600)
    assert pg.locator("#" + id_).is_visible(), id_
    oben = pg.evaluate("i => document.getElementById(i).getBoundingClientRect().top", id_)
    assert 0 <= oben < pg.viewport_size["height"], oben


def test_schalter_gilt_auf_allen_seiten(einstellungen, seite):  # noqa: F811
    pg = seite("/settings", breite=1200)
    pg.wait_for_load_state("load")
    assert not pg.locator("#ereignisse").is_visible()
    pg.locator("#adv-cb-einstellungen").check()
    assert pg.locator("#ereignisse").is_visible()
    pg.evaluate("location.href = '/settings/routing'")
    pg.wait_for_url("**/settings/routing")
    pg.wait_for_load_state("load")
    assert pg.locator("#hosts-eintraege").is_visible()


def _aenderungen(pg):
    pg.route("**/api/system/changelog*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(
        {"entries": [f"## v1.0.{n} — Fassung {n}\n\n- **Neu:** <b>x</b> {n}" for n in range(8, 0, -1)]})))


def test_was_ist_neu_ist_ein_fenster_mit_den_letzten_acht(einstellungen, seite):  # noqa: F811
    pg = seite("/settings/betrieb", breite=1200, vorher=_aenderungen)
    gefragt = []
    pg.on("request", lambda r: gefragt.append(r.url) if "system/changelog" in r.url else None)
    knopf, fenster = pg.locator("#cl-btn"), pg.locator("#whats-new-overlay")
    # Dreimal öffnen, je ein anderer Weg hinaus. Der Knopf bleibt, was er ist.
    for zu in (lambda: pg.keyboard.press("Escape"), lambda: pg.mouse.click(5, 400), lambda: pg.click("#whats-new-zu")):
        knopf.click()
        fenster.wait_for(state="visible")
        assert knopf.inner_text().strip() == "Was ist neu?"
        assert pg.locator("#whats-new-title").inner_text() == "Letzte Änderungen"
        assert pg.locator("#whats-new-body > div").count() == 8 and "<b>x</b> 8" in pg.locator("#whats-new-body").inner_text()
        zu()
        fenster.wait_for(state="hidden")
    assert len(gefragt) == 3 and all(u.endswith("n=8") for u in gefragt)
    # Klick im Fenster schließt nicht.
    knopf.click()
    pg.click("#whats-new-title")
    assert fenster.is_visible()
    pg.context.close()


def test_verweis_beim_update_nutzt_dasselbe_fenster(einstellungen, seite):  # noqa: F811
    def vorher(pg):
        _aenderungen(pg)
        pg.route("**/api/system/update/check*", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(
            {"available": True, "latest": "v9.9.9", "changelog_entries": [{"header": "## v9.9.9 — Neu", "body": "Text"}]})))
    pg = seite("/settings/betrieb", breite=1200, vorher=vorher)
    pg.evaluate("checkUpdate()")
    pg.locator("#upd-check-result a", has_text="Was ist neu?").click()
    assert pg.locator("#whats-new-title").inner_text() == "Neuerungen in v9.9.9"
    assert pg.locator("#whats-new-body > div").count() == 1
    pg.context.close()


def test_update_ohne_abrufbare_neuerungen_sagt_es(einstellungen, seite):  # noqa: F811
    pg = seite("/settings/betrieb", breite=1200, vorher=lambda p: p.route("**/api/system/update/check*", lambda r: r.fulfill(json={
        "available": True, "latest": "9.9.9", "herkunft": "spiegel", "changelog_entries": [], "changelog_fehlt": True})))
    pg.evaluate("checkUpdate()")
    pg.locator("#upd-check-result", has_text="Die Neuerungen sind gerade nicht abrufbar").wait_for()
    assert "9.9.9" in pg.inner_text("#upd-check-result") and pg.locator("#upd-check-result a").count() == 0
    pg.context.close()


def test_nicht_abrufbare_aenderungen_nennen_den_grund(einstellungen, seite):  # noqa: F811
    pg = seite("/settings/betrieb", breite=1200, vorher=lambda p: p.route("**/api/system/changelog*", lambda r: r.abort()))
    pg.click("#cl-btn")
    pg.locator("#whats-new-body", has_text="Nicht abrufbar").wait_for()
    pg.context.close()


def test_fassung_in_der_fusszeile_oeffnet_was_ist_neu(einstellungen, seite):  # noqa: F811
    pg = seite("/log/warteschlange", breite=1200)
    pg.locator("#ueber-fuss a", has=pg.locator("#ueber-version")).click()
    pg.wait_for_url("**/settings/betrieb#neuerungen")
    fenster = pg.locator("#whats-new-overlay")
    fenster.wait_for(state="visible")
    pg.keyboard.press("Escape")
    fenster.wait_for(state="hidden")
    # Auf derselben Seite noch einmal: Der Klick öffnet wieder.
    pg.locator("#ueber-fuss a", has=pg.locator("#ueber-version")).click()
    fenster.wait_for(state="visible")
    pg.context.close()


def test_schalter_gilt_auch_auf_den_uebrigen_seiten(einstellungen, seite):  # noqa: F811
    pg = seite("/settings/signature", breite=1200)
    pg.wait_for_load_state("load")
    pg.locator("#adv-cb-einstellungen").check()
    for pfad in ("/settings/smime", "/relay", "/mailboxes", "/setup", "/settings/betrieb"):
        pg.goto(pg.url.split("/", 3)[0] + "//" + pg.url.split("/", 3)[2] + pfad)
        pg.wait_for_load_state("load")
        assert pg.locator("#adv-cb-einstellungen").is_checked(), pfad


def test_smime_haken_buendelt_drei_meldungen(einstellungen, seite):  # noqa: F811
    drei = ("NOTIFY_SMIME_EXPIRY", "NOTIFY_CERT_RENEWAL", "NOTIFY_RENEWAL_NOTICE")
    einstellungen.force_update({drei[0]: True, drei[1]: False, drei[2]: True})
    pg = seite("/settings#ereignisse", breite=1200)
    pg.wait_for_load_state("load")
    haken = pg.locator("#notify-smime")
    assert haken.evaluate("h => h.indeterminate") and "abgeschaltet" in pg.locator("#notif-ereignisse-satz").inner_text()
    for soll in (True, False):
        with pg.expect_response("**/settings"):
            haken.click()
        assert [einstellungen.get(k) for k in drei] == [soll] * 3
    pg.route("**/settings", lambda r: r.fulfill(status=400, content_type="application/json", body='{"ok": false}'))
    haken.click()
    pg.wait_for_function("() => !document.getElementById('notify-smime').checked")
    assert [einstellungen.get(k) for k in drei] == [False] * 3


def test_ein_knopf_fuer_empfaenger_und_absender(einstellungen, seite):  # noqa: F811
    """Der Weg nach Exchange läuft nur, wenn sich an der Verteilerliste etwas geändert hat."""
    aufrufe = []
    pg = seite("/settings#notif-dg-external", breite=1200)

    def dg(r):
        aufrufe.append(r.request.post_data_json)
        r.fulfill(status=200, content_type="application/json", body='{"ok": true, "email": "gw@firma.at"}')
    pg.route("**/api/setup/notification-dg", dg)
    pg.wait_for_load_state("load")
    pg.wait_for_timeout(500)
    knopf = pg.locator("#notif-dg-btn")
    assert knopf.is_disabled()
    pg.evaluate("""() => { const s = document.getElementById('notif-mailbox');
      s.add(new Option('max@firma.at', 'max@firma.at')); s.value = 'max@firma.at';
      s.dispatchEvent(new Event('change', {bubbles: true})); }""")
    with pg.expect_response("**/settings"):
        knopf.click()
    pg.wait_for_function("() => document.getElementById('notif-dg-btn').disabled")
    assert einstellungen.get("NOTIFICATION_MAILBOX") == "max@firma.at" and aufrufe == []
    pg.locator("#notif-dg-external").uncheck()                    # ab Werk gesetzt
    with pg.expect_response("**/api/setup/notification-dg"):
        knopf.click()
    assert aufrufe[0]["accept_external"] is False


def _relay(pg, **werte):
    stand = {"ok": True, "ziele": [], "routen": {}, "tenant_routen": {}, "extern_route": "", "dkim": [],
             "direkt": {"aktiv": False}, "direkt_status": {"erreichbar": False}, "coex_stats": {}, **werte}
    pg.route("**/api/relay/liste", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(stand)))
    pg.reload()
    pg.wait_for_load_state("load")
    pg.wait_for_timeout(400)


def test_ausnahmen_und_selbst_zustellen(einstellungen, seite):  # noqa: F811
    pg = seite("/settings/routing", breite=1200)
    sichtbar = lambda i: pg.locator("#" + i).is_visible()   # noqa: E731
    _relay(pg)
    assert pg.locator("#ausnahmen-satz").inner_text() == "Alle Post geht an Exchange Online."
    assert not sichtbar("neu-route-domain") and not sichtbar("verlauf")
    # Aus heißt aus: kein Fehler wegen des fehlenden Containers, keine Felder.
    assert pg.locator("#direkt-status").get_attribute("data-zustand") == "aus"
    assert not any(map(sichtbar, ("direkt-modus", "direkt-btn", "dkim", "port25-btn")))
    pg.locator("#direkt-aktiv").check()
    assert sichtbar("direkt-modus") and sichtbar("direkt-btn") and not sichtbar("dkim")
    pg.locator("#ausnahme-btn").click()
    assert sichtbar("neu-route-domain") and sichtbar("weiterleitungsziele") and not sichtbar("tenant-regel")
    # Vorhandene Regeln stehen ohne Klick da, auch die seltene nach Absender-Tenant.
    _relay(pg, tenant_routen={"11111111-2222-3333-4444-555555555555": "lokal"},
           ziele=[{"id": "lokal", "host": "mail.firma.at", "port": 25}], direkt={"aktiv": True})
    assert sichtbar("tenant-regel") and sichtbar("verlauf") and sichtbar("dkim")
    assert "Eine Regel" in pg.locator("#ausnahmen-satz").inner_text() or "1 Regel" in pg.locator("#ausnahmen-satz").inner_text()
    assert pg.locator("#direkt-status").get_attribute("data-zustand") == "fehler"


def test_warteschlange_immer_sichtbar(einstellungen, seite):  # noqa: F811
    pg = seite("/log/warteschlange", breite=393)
    mails = []
    pg.route("**/api/maintenance/mails", lambda r: r.fulfill(
        status=200, content_type="application/json", body=json.dumps({"ok": True, "maintenance_mode": False, "mails": mails})))
    pg.reload()
    pg.wait_for_function("() => document.getElementById('warteschlange-stand').dataset.zustand === 'ok'")
    assert "Keine Mail wartet." in pg.locator("#warteschlange-stand").inner_text()
    assert not pg.locator("#held-loeschen-alle").is_visible()
    mails.append({"id": "a1", "timestamp": "2024-01-02T03:04:05+00:00", "from_addr": "max@firma.at",
                  "to_addrs": ["erika@firma.at"], "subject": "<b>Angebot</b>", "reason": "delivery_failed"})
    pg.locator("button", has_text="Aktualisieren").click()
    pg.wait_for_function("() => document.getElementById('warteschlange-stand').dataset.zustand === 'warnung'")
    text = pg.locator("#held-mails-table").inner_text()
    assert "Zustellfehler" in text and "<b>Angebot</b>" in text and pg.locator("#held-loeschen-alle").is_visible()


def test_wartungsmodus_geht_bei_fehler_zurueck(einstellungen, seite):  # noqa: F811
    pg = seite("/settings/betrieb", breite=1200)
    pg.on("dialog", lambda d: d.accept())
    pg.wait_for_load_state("load")
    pg.route("**/api/maintenance/mode", lambda r: r.fulfill(status=500, content_type="application/json", body='{"ok": false}'))
    pg.locator("#maintenance-toggle").click()
    pg.wait_for_function("() => !document.getElementById('maintenance-toggle').checked")


def test_reiter_exchange_lokal_folgt_dem_haken(einstellungen, seite):  # noqa: F811
    einstellungen.force_update({"HYBRID_POSTFAECHER": False})
    pg = seite("/settings/routing", breite=1440)
    pg.wait_for_load_state("load")
    reiter = pg.locator("#reiter-exchange-lokal")
    assert not reiter.is_visible()
    assert pg.evaluate("() => { const l = document.querySelector('.nav-sub-tabs'); return l.scrollWidth <= l.clientWidth; }")
    pg.locator("#hybrid-postfaecher").click()
    reiter.wait_for(state="visible")
    assert pg.evaluate("() => { const l = document.querySelector('.nav-sub-tabs'); return l.scrollWidth <= l.clientWidth; }")
    assert einstellungen.get("HYBRID_POSTFAECHER") is True


def test_name_und_adresse_nur_vor_dem_anlegen(einstellungen, seite):  # noqa: F811
    aufrufe = []
    einstellungen.update({"NOTIFICATION_DG_EMAIL": "", "GATEWAY_NAME": "Firma Signaturen"})
    pg = seite("/settings", breite=393)
    pg.route("**/api/setup/notification-dg", lambda r: (aufrufe.append(r.request.post_data_json), r.fulfill(
        status=200, content_type="application/json", body='{"ok": true, "email": "admin.exogw@firma.at"}')))
    assert pg.input_value("#notif-dg-name") == "Firma Signaturen - Admins" and pg.input_value("#notif-dg-neue-adresse") == "admin.exogw"
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), "auf dem Handy nichts abgeschnitten"
    pg.wait_for_function("() => _notifDgStand !== null")
    pg.fill("#notif-dg-neue-adresse", "it.exogw")
    pg.evaluate("addNotifRecipient('max@firma.at')")
    with pg.expect_response("**/api/setup/notification-dg"):
        pg.locator("#notif-dg-btn").click()
    assert aufrufe[0]["adresse"] == "it.exogw" and aufrufe[0]["name"] == "Firma Signaturen - Admins"
    pg.wait_for_function("() => !document.getElementById('notif-dg-name')")


def test_empfehlung_zum_haken_laesst_sich_abwaehlen(einstellungen, seite):  # noqa: F811
    einstellungen.update({"NOTIFICATION_DG_EMAIL": "gw@firma.at", "NOTIFICATION_DG_ACCEPT_EXTERNAL": False,
                          "NOTIFICATION_DG_EXTERN_ENTSCHIEDEN": False})
    pg = seite("/settings#notif-dg-external", breite=1200)
    pg.wait_for_load_state("load")
    with pg.expect_response("**/settings"):
        pg.locator("#notif-dg-empfehlung button").click()
    pg.wait_for_function("() => !document.getElementById('notif-dg-empfehlung')")
    assert einstellungen.get("NOTIFICATION_DG_EXTERN_ENTSCHIEDEN") is True


@pytest.mark.parametrize("antwort, text", [('{"ok": true, "geaendert": 2}', "auch die Anzeigenamen"),
                                           ('{"ok": false, "error": "keine Verbindung"}', "Name gespeichert. Die Anzeigenamen")])
def test_neuer_gateway_name_meldet_auch_die_anzeigenamen(einstellungen, seite, antwort, text):  # noqa: F811
    einstellungen.update({"GATEWAY_NAME": "Alt", "EXO_CONNECTOR_CREATED": False})
    rufe = []
    pg = seite("/settings", breite=1200)
    pg.route("**/api/setup/benachrichtigung-anzeigenamen", lambda r: (rufe.append(r.request.post_data_json), r.fulfill(
        status=200, content_type="application/json", body=antwort)))
    pg.wait_for_function("() => document.getElementById('gateway-name-btn').disabled")
    pg.evaluate("""() => { const e = document.getElementById('gateway-name'); e.value = 'Neu'; e.dispatchEvent(new Event('input', {bubbles: true}));
      return saveGatewayName(); }""")
    assert rufe == [{"alt": "Alt"}] and einstellungen.get("GATEWAY_NAME") == "Neu"
    assert text in pg.inner_text("#gateway-name-result")
    assert pg.locator("#gateway-name-btn").is_disabled(), "gespeichert, also nichts mehr zu sichern"


def test_automatische_sicherung_einschalten(einstellungen, seite, monkeypatch, tmp_path):  # noqa: F811
    import gateway_sicherung
    import sicherung_ziele
    daten, ziel = tmp_path / "daten", tmp_path / "ziel"
    daten.mkdir(), ziel.mkdir()
    monkeypatch.setattr(gateway_sicherung.backup_manager, "DATA_DIR", daten)
    monkeypatch.setattr(sicherung_ziele.Ordner, "pruefen", lambda self: self.ordner.mkdir(parents=True, exist_ok=True))
    pg = seite("/settings/betrieb", breite=393)
    pg.wait_for_function("() => !document.getElementById('sich-formular').hidden")
    pg.click("#sich-ein-btn")
    assert "Verbinden" in pg.inner_text("#sich-msg"), "ohne Verbindung geht nichts hinaus"
    pg.select_option("#sich-ziel", "ordner")
    pg.fill("#sich-ordner", str(ziel))
    for feld in ("#sich-kennwort", "#sich-kennwort2"):
        pg.fill(feld, "ein langes Kennwort")
    pg.click("#sich-ein-btn")
    assert "Haken" in pg.inner_text("#sich-msg")
    pg.check("#sich-verwahrt")
    pg.click("#sich-ein-btn")
    pg.wait_for_function("() => document.getElementById('sich-msg').innerText.includes('Eingeschaltet')", timeout=20000)
    assert len(list(ziel.rglob("*.sicherung"))) == 1 and pg.is_visible("#sich-jetzt") and not pg.is_visible("#sich-ein-btn")
    assert pg.get_attribute("#sich-stand", "data-zustand") == "ok"
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("eingabe, warnt", [("Alt", False), ("Dritter", True)])
def test_warnung_nur_bei_abweichung_vom_namen_in_exchange(einstellungen, seite, eingabe, warnt):  # noqa: F811
    """Steht die Regel in Exchange noch unter „Alt“, ist „Alt“ die Reparatur und kein Grund zur Warnung."""
    import regel_auto_ausnahme as raa
    einstellungen.update({"GATEWAY_NAME": "Neu", "EXO_CONNECTOR_CREATED": True})
    einstellungen.force_update({raa.KEY: {"zustand": raa.KEINE, "gesucht": "Route via Neu (Signatur)",
                                          "andere": ["Route via Alt (Signatur)"], "fehlt": []}})
    dialoge = []
    pg = seite("/settings", breite=1200)
    pg.on("dialog", lambda d: dialoge.append(d.message))      # die Fixture bestätigt jeden Dialog
    pg.route("**/api/setup/benachrichtigung-anzeigenamen", lambda r: r.fulfill(
        status=200, content_type="application/json", body='{"ok": true, "geaendert": 0}'))
    pg.wait_for_function("() => document.getElementById('gateway-name-btn').disabled")
    pg.evaluate("""(v) => { const e = document.getElementById('gateway-name'); e.value = v; e.dispatchEvent(new Event('input', {bubbles: true}));
      return saveGatewayName(); }""", eingabe)
    assert bool(dialoge) is warnt, dialoge
    assert einstellungen.get("GATEWAY_NAME") == eingabe
