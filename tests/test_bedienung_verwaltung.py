"""Vorschau der Warteschlange, Massenaktion, gleichzeitiges Bearbeiten, Änderungsprotokoll und Gruppen in der Verwaltung."""
import base64
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import config
import held_mails
import policies
import settings_store
import webui.app as webapp
from test_ui_browser import browser, seite, server  # noqa: E402,F401

VORLAGEN = Path(webapp.__file__).parent / "templates"
GUID = "67ced4e1-b94a-4a11-8a8a-0123456789ab"


@pytest.fixture
def klient():
    from webui import deps
    for d in (deps._require_admin, deps._check_auth):
        webapp.app.dependency_overrides[d] = lambda: "admin"
    yield TestClient(webapp.app)
    webapp.app.dependency_overrides.clear()


def test_massenaktion_schickt_die_namen_die_der_server_kennt():
    s = (VORLAGEN / "mailboxes.html").read_text(encoding="utf-8")
    wahl = s.split('id="mb-massen-spalte"')[1].split("</select>")[0]
    werte = re.findall(r'<option value="([\w-]+)\|', wahl)
    assert len(werte) == 6 and set(werte) <= set(policies.WAHL_SLOTS), werte


def _wartend(tmp_path, monkeypatch, **felder):
    monkeypatch.setattr(held_mails, "_HELD_DIR", tmp_path)
    roh = b"From: a@firma.example\r\nTo: b@extern.example\r\nSubject: x\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nBitte <10> St\xc3\xbcck liefern.\r\n"
    (tmp_path / "m1.json").write_text(json.dumps({"id": "m1", "html_preview": "", "raw_mime_b64": base64.b64encode(roh).decode(), **felder}))


def test_vorschau_laesst_sich_einrahmen_und_zeigt_textmails(klient, tmp_path, monkeypatch):
    _wartend(tmp_path, monkeypatch)
    r = klient.get("/api/maintenance/mails/m1/preview")
    assert r.headers["x-frame-options"] == "SAMEORIGIN" and "Bitte &lt;10&gt; Stück liefern." in r.text
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert klient.get("/log/warteschlange").headers["x-frame-options"] == "DENY"
    _wartend(tmp_path, monkeypatch, html_preview="<p>Hallo</p>")
    assert klient.get("/api/maintenance/mails/m1/preview").text == "<p>Hallo</p>"


BLOCK = {"version": 1, "kind": "signatur", "blocks": [{"type": "text", "content": "Eins"}]}


def test_zweites_fenster_ueberschreibt_nicht_still(klient, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "Kompakt.html").write_text("<p>alt</p>", encoding="utf-8")
    from webui.routen import vorlagen
    alt = vorlagen._stand("Kompakt")
    a = klient.post("/api/templates/Kompakt/meta", json={**BLOCK, "stand": alt}).json()
    assert a["ok"] and a["stand"] != alt
    b = klient.post("/api/templates/Kompakt/meta", json={**BLOCK, "stand": alt})
    assert b.status_code == 409 and b.json()["geaendert"] == a["stand"] and "inzwischen" in b.json()["error"]
    assert klient.post("/api/templates/Kompakt/meta", json={**BLOCK, "stand": a["stand"]}).json()["ok"]
    assert "stand" not in json.loads((tmp_path / "Kompakt.meta.json").read_text(encoding="utf-8"))
    r = klient.post("/template", data={"template_name": "Kompakt", "html_content": "<p>zwei</p>", "stand": alt}, follow_redirects=False)
    assert r.status_code == 400 and "inzwischen" in r.text and "<p>zwei" not in (tmp_path / "Kompakt.html").read_text()
    assert klient.post("/template", data={"template_name": "Kompakt", "html_content": "<p>zwei</p>", "stand": a["stand"]},
                       follow_redirects=False).status_code == 303


def test_protokoll_nennt_die_adresse_statt_der_kennung(monkeypatch):
    zeilen = []
    monkeypatch.setattr(settings_store.aenderungsprotokoll, "werte", lambda b, k, alt, neu, geheim=False: zeilen.append((k, alt, neu)))
    s = settings_store._Protokollstand(lambda k: False, lambda k: False)
    s.merken({"MAILBOX_CONFIG": {GUID: {"primary": "jan@firma.example", "sig": True}}, "INTERNAL_GROUPS": {"V": [GUID]}})
    s.gespeichert({"MAILBOX_CONFIG": {}, "INTERNAL_GROUPS": {"V": []}})
    assert zeilen == [("INTERNAL_GROUPS", {"V": ["jan@firma.example"]}, {"V": []}),
                      ("MAILBOX_CONFIG", {"jan@firma.example": {"primary": "jan@firma.example", "sig": True}}, {})]


def test_gruppe_nennt_nicht_mehr_aktivierte(klient, monkeypatch):
    import exo_mailboxes
    werte = {"INTERNAL_GROUPS": {"V": [GUID, "alt@firma.example"]}, "MAILBOX_CONFIG": {}, "DYNAMIC_GROUPS": {}}
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: werte[k] if k in werte else echt(k, *a))
    monkeypatch.setattr(exo_mailboxes, "_cache", [{"guid": GUID, "primary": "bernd@firma.example", "addresses": []}])
    d = klient.get("/api/gruppen/dynamisch").json()["nicht_aktiviert"]
    assert d == {GUID: "bernd@firma.example", "alt@firma.example": "alt@firma.example"}


def test_klick_nach_dem_umbenennen_geht_nicht_verloren(seite):  # noqa: F811
    pg = seite("/mailboxes", breite=1280)
    pg.wait_for_function("() => typeof _renderGroupsTable === 'function' && document.getElementById('mb-load-status')")
    pg.wait_for_load_state("networkidle")               # sonst zeichnet das Laden der Seite die Tabelle noch einmal
    pg.evaluate("() => { _groups['Alt'] = []; _renderGroupsTable(); document.querySelectorAll('details').forEach(d => d.open = true); }")
    feld = pg.locator("input[data-orig='Alt']")
    feld.scroll_into_view_if_needed()
    feld.fill("Neu")
    pg.locator("tr:has(input[data-orig='Alt']) button", has_text="Bearbeiten").click()
    assert pg.inner_text("#members-modal-title") == "Mitglieder: Neu" and pg.is_visible("#members-modal-overlay")
    pg.context.close()


def test_grund_des_servers_bleibt_stehen(seite):  # noqa: F811
    pg = seite("/settings/betrieb", breite=1280)
    pg.route("**/settings", lambda r: r.fulfill(status=400, json={"detail": "Log-Aufbewahrung: eine ganze Zahl von 1 bis 3650"}))
    pg.fill("#log-retention", "0")
    pg.click("#logging-btn")
    pg.wait_for_function("() => document.getElementById('logging-result').textContent.includes('✗')")
    assert "von 1 bis 3650" in pg.inner_text("#logging-result")
    pg.context.close()


def test_escape_schliesst_neue_vorlage(seite):  # noqa: F811
    pg = seite("/template", breite=1280)
    pg.evaluate("() => createNewTemplate()")
    assert pg.is_visible("#neu-modal")
    pg.keyboard.press("Escape")
    assert not pg.is_visible("#neu-modal")
    pg.context.close()


@pytest.fixture
def geraete(tmp_path, monkeypatch):
    import relay_hosts
    monkeypatch.setattr(relay_hosts, "DB_PATH", tmp_path / "relay_hosts.db")
    return relay_hosts


@pytest.mark.parametrize("bereiche, minuten, geht", [
    (["10.1.0.0/16"], 15, True), (["192.0.2.10-192.0.2.20"], "120", True), (["fd00::/48"], 1, True), (["quatsch"], 15, False),
    (["10.1.0.0/16", "quatsch"], 15, False), (["0.0.0.0/0"], 15, False), (["::/0"], 15, False), (["0.0.0.0-255.255.255.255"], 15, False),
    (["10.1.0.0/16"], 500, False), (["10.1.0.0/16"], 0, False)])
def test_lernmodus_nimmt_nur_brauchbares(klient, geraete, monkeypatch, bereiche, minuten, geht):
    da = []
    monkeypatch.setattr(settings_store, "update", lambda d: da.append(d))
    r = klient.post("/api/relay/lernmodus", json={"start": True, "bereiche": bereiche, "minuten": minuten})
    assert (r.status_code == 200) is geht, r.text
    assert bool(da) is geht and (geht or r.json()["error"])


def test_geloeschtes_geraet_wird_nicht_wieder_angelegt(klient, geraete):
    r = klient.post("/api/relay/geraet", json={"ip": "10.1.1.9", "gesperrt": True, "bestehend": True})
    assert r.status_code == 409 and geraete.host("10.1.1.9") is None


def test_geraeteliste_schickt_nur_geaendertes(seite):  # noqa: F811
    pg = seite("/relay", breite=1280)
    da = []
    pg.route("**/api/relay/geraet", lambda r: (da.append(r.request.post_data_json), r.fulfill(json={"ok": True})))
    pg.evaluate("""() => { const g = (ip, n) => ({ip: ip, kommentar: n, ansprechpartner: '', extern: 1, gesperrt: 0, gateway: 0, statistik: {}});
        document.getElementById('geraete-body').innerHTML = '';
        zeichneGeraete([g('10.1.1.20', 'Warenwirtschaft'), g('10.1.1.21', 'Scanner')]); }""")
    pg.evaluate("""async () => { const z = document.querySelector("tr[data-relay-ip='10.1.1.21'] input"); z.value = 'Scanner 2';
        window.laden = () => {}; await geraeteSpeichern(); }""")
    assert da == [{"ip": "10.1.1.21", "bestehend": True, "kommentar": "Scanner 2"}]
    pg.context.close()


# ── Gruppen umbenennen, zwei Fenster ──

@pytest.fixture
def speicher(monkeypatch):
    import copy
    werte = {"INTERNAL_GROUPS": {"Vertrieb": ["k1"], "Rat": ["k2"]}, "DYNAMIC_GROUPS": {}, "GROUP_VARS": {}, "MAILBOX_CONFIG": {},
             "CUSTOM_POLICIES": [{"condition_type": "group", "group_name": "Vertrieb", "vorlagen": {"sig": "Marketing"}},
                                 {"condition_type": "group", "group_name": "Rat", "vorlagen": {"disclaimer": ""}}],
             "BANNER_CAMPAIGNS": [{"id": "1", "name": "Messe", "group": "Vertrieb"}, {"id": "2", "name": "Alle", "group": ""}],
             "NOTBETRIEB_REGELN": [{"ziel": "gruppe:Vertrieb", "mail": 5}, {"ziel": "postfach:Vertrieb", "mail": 1}],
             "SELF_TEMPLATE_GROUPS": ["Vertrieb", "Rat"]}
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: copy.deepcopy(werte[k]) if k in werte else echt(k, *a))
    monkeypatch.setattr(settings_store, "update", werte.update)
    return werte


def _gruppen_speichern(klient, gruppen_, **mehr):
    return klient.post("/api/settings/internal-groups/save", json={"groups": gruppen_, "group_vars": {}, "dynamic": {}, **mehr})


def test_umbenannte_gruppe_behaelt_regel_kampagne_und_freigabe(klient, speicher):
    r = _gruppen_speichern(klient, {"Vertrieb DACH": ["k1"], "Rat": ["k2"]}, umbenannt={"Vertrieb": "Vertrieb DACH"})
    assert r.json() == {"ok": True, "regeln_geaendert": True, "vorlagenwahl": ["Vertrieb DACH", "Rat"]}
    assert [p["group_name"] for p in speicher["CUSTOM_POLICIES"]] == ["Vertrieb DACH", "Rat"]
    assert [c["group"] for c in speicher["BANNER_CAMPAIGNS"]] == ["Vertrieb DACH", ""]
    assert [n["ziel"] for n in speicher["NOTBETRIEB_REGELN"]] == ["gruppe:Vertrieb DACH", "postfach:Vertrieb"]
    assert speicher["SELF_TEMPLATE_GROUPS"] == ["Vertrieb DACH", "Rat"]


def test_getauschte_namen_und_unfug(klient, speicher):
    _gruppen_speichern(klient, {"Rat": ["k1"], "Vertrieb": ["k2"]}, umbenannt={"Vertrieb": "Rat", "Rat": "Vertrieb"})
    assert [p["group_name"] for p in speicher["CUSTOM_POLICIES"]] == ["Rat", "Vertrieb"]
    for unfug in ({"Rat": "gibt es nicht"}, {"Rat": 7}, ["x"], None):
        assert _gruppen_speichern(klient, {"Rat": ["k1"], "Vertrieb": ["k2"]}, umbenannt=unfug).json()["regeln_geaendert"] is False


def test_seite_meldet_das_umbenennen(seite):  # noqa: F811
    pg = seite("/mailboxes", breite=1280)
    pg.wait_for_function("() => typeof renameGroup === 'function'")
    da = []
    pg.route("**/api/settings/internal-groups/save", lambda r: (da.append(r.request.post_data_json), r.fulfill(json={"ok": True, "regeln_geaendert": True})))
    pg.evaluate("""async () => { _groups = {Alt: []}; _gruppenStand = null; _renderGroupsTable();
        const um = (a, n) => { const i = document.querySelector('input[data-orig="' + a + '"]'); i.value = n; renameGroup(i); };
        um('Alt', 'Mitte'); um('Mitte', 'Neu'); await saveGroups(); }""")
    assert da[0]["umbenannt"] == {"Alt": "Neu"} and da[0]["groups"] == {"Neu": []}
    pg.context.close()


def test_vorgaben_aus_zwei_fenstern_bleiben_beide(seite):  # noqa: F811
    pg = seite("/mailboxes", breite=1280)
    pg.wait_for_function("() => typeof savePolicies === 'function' && document.getElementById('policy-min-tpl')")
    da = []
    pg.route("**/settings", lambda r: (da.append(r.request.post_data_json), r.fulfill(json={"ok": True})) if r.request.method == "POST" else r.continue_())
    pg.route("**/api/settings/template-policies", lambda r: r.fulfill(json={"sig": "default", "min": "ausfenster1", "addin": "*"}))
    pg.evaluate("""async () => { const s = document.getElementById('policy-banner-tpl'); s.add(new Option('B', 'MeinBanner'));
        _vorgabenBeimLaden = _vorgabenLesen(); s.value = 'MeinBanner'; await savePolicies(); }""")
    assert da[0]["TEMPLATE_POLICIES"] == {"sig": "default", "min": "ausfenster1", "addin": "*", "banner": "MeinBanner"}
    pg.context.close()


@pytest.mark.parametrize("ja", [True, False])
def test_regeln_aus_zwei_fenstern_fragen_nach(seite, ja):  # noqa: F811
    pg = seite("/mailboxes", breite=1280)
    pg.wait_for_function("() => typeof saveCustomPolicies === 'function'")
    da = []
    pg.route("**/api/settings/custom-policies", lambda r: r.fulfill(json=[{"group_name": "Neu", "vorlagen": {}}]))
    pg.route("**/api/settings/custom-policies/save", lambda r: (da.append(1), r.fulfill(json={"ok": True, "regeln": []})))
    fragen = pg.evaluate("""async ja => { const f = []; window.confirm = t => { f.push(t); return ja; };
        _regelnStand = '[]'; await saveCustomPolicies(); return f; }""", ja)
    assert len(fragen) == 1 and "inzwischen an anderer Stelle" in fragen[0] and len(da) == (1 if ja else 0)
    pg.context.close()


@pytest.mark.parametrize("portal", [True, False])
def test_hilfe_verspricht_den_link_nur_mit_portal(klient, monkeypatch, portal):
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: portal if k == "SECURE_PORTAL_ENABLED" else echt(k, *a))
    from test_mitarbeiter_texte import hilfe_lesen
    text = hilfe_lesen()
    assert ("einen Link und einen Code" in text) is portal and ("wird sie nicht zugestellt" in text) is not portal


def test_verwaiste_bezuege_sind_eine_aufgabe(speicher):
    import abnahme
    assert abnahme._gruppen_bezuege()["zustand"] == abnahme.OK
    speicher["INTERNAL_GROUPS"] = {"Rat": ["k2"]}
    p = abnahme._gruppen_bezuege()
    assert p["zustand"] == abnahme.OFFEN and p["befund"].count("Vertrieb") == 4 and "Messe" in p["befund"] and "Rat" not in p["befund"]
    speicher["BANNER_CAMPAIGNS"][0]["end"] = "2020-01-01T00:00"
    assert "Messe" not in abnahme._gruppen_bezuege()["befund"]


def test_loeschen_einer_gruppe_nennt_die_folgen(seite):  # noqa: F811
    pg = seite("/mailboxes", breite=1280)
    pg.wait_for_function("() => typeof removeGroup === 'function'")
    pg.route("**/api/campaigns", lambda r: r.fulfill(json={"ok": True, "campaigns": [{"name": "Messe", "group": "Alt"}, {"name": "Andere", "group": ""}]}))
    pg.evaluate("""() => { window._fragen = []; window.confirm = t => { _fragen.push(t); return false; };
        _groups = {Alt: []}; _customPolicies = [{group_name: 'Alt', vorlagen: {}}]; _renderGroupsTable();
        document.querySelectorAll('details').forEach(d => d.open = true); }""")
    pg.locator("#gruppen-karte button[data-group='Alt']", has_text="✕").click()
    pg.wait_for_function("() => _fragen.length === 1")
    frage = pg.evaluate("() => _fragen[0]")
    assert "Messe" in frage and "Andere" not in frage and "Gruppen-Regel" in frage
    assert pg.evaluate("() => 'Alt' in _groups") and pg.locator("#gruppen-karte button[data-group='Alt']", has_text="✕").is_enabled()
    pg.context.close()


# ── Seiten für Mitarbeiter und Externe ──

@pytest.mark.parametrize("outlook, vorlage, status, gesperrt", [
    ("", "", "alwaysEnabled", True), ("", "", "disabled", False), ("<p>Bin weg</p>", "", "alwaysEnabled", False), ("", "<p>Vorlage</p>", "alwaysEnabled", False)])
def test_abwesenheit_ohne_text_sagt_es_vor_dem_speichern(browser, server, outlook, vorlage, status, gesperrt):  # noqa: F811
    from test_ui_browser import _self_kontext
    k = _self_kontext(oof_template="", oof_mit_signatur=False)
    k["ooo"] = {**k["ooo"], "text": outlook}
    ctx = browser.new_context(viewport={"width": 393, "height": 850})
    ctx.route("**/api/self/context", lambda r: r.fulfill(json=k))
    ctx.route("**/api/self/preview*", lambda r: r.fulfill(json={"oof_html": vorlage, "sig_html": "", "banner_html": "", "disclaimer_html": ""}))
    pg = ctx.new_page()
    pg.goto(f"{server}/self", wait_until="domcontentloaded")
    pg.wait_for_selector("#inhalt:not([hidden])", timeout=10000)
    assert pg.is_disabled("#speichern"), "nichts geändert, nichts zu speichern"
    pg.check(f"input[name=status][value={status}]")
    pg.evaluate("document.getElementById('status-wahl').querySelector('input:checked').dispatchEvent(new Event('change', {bubbles: true}))")
    pg.wait_for_timeout(900)
    assert pg.is_disabled("#speichern") is gesperrt
    assert pg.is_visible("#ohne-text-hinweis") is gesperrt and ("kein Antworttext" in (pg.text_content("#ohne-text-hinweis") or "")) is gesperrt
    ctx.close()


def test_abgemeldet_beim_speichern_bietet_die_anmeldung_an(browser, server):  # noqa: F811
    from test_ui_browser import _self_kontext
    ctx = browser.new_context(viewport={"width": 393, "height": 850})
    ctx.route("**/api/self/context", lambda r: r.fulfill(json=_self_kontext()))
    ctx.route("**/api/self/preview*", lambda r: r.fulfill(json={"oof_html": "<p>x</p>"}))
    ctx.route("**/api/self/save", lambda r: r.fulfill(status=401, json={"detail": "Anmeldung erforderlich"}))
    pg = ctx.new_page()
    pg.goto(f"{server}/self", wait_until="domcontentloaded")
    pg.wait_for_selector("#inhalt:not([hidden])", timeout=10000)
    pg.check("input[name=status][value=alwaysEnabled]")
    pg.wait_for_timeout(600)
    pg.click("#speichern")
    pg.wait_for_selector("#speicher-hinweis button")
    assert "nichts gespeichert" in pg.inner_text("#speicher-hinweis") and pg.inner_text("#speicher-hinweis button") == "Neu anmelden"
    ctx.close()


def test_portal_code_mit_leerzeichen_und_rueckfrage_beim_neuladen(browser):  # noqa: F811
    vorlage = (VORLAGEN / "portal.html").read_text(encoding="utf-8")
    zeile = next(z for z in vorlage.splitlines() if "getElementById('otp-code').value" in z and "var code" in z)
    pg = browser.new_page()
    pg.set_content('<input id="otp-code" maxlength="12"><textarea id="reply-text"></textarea>')
    pg.fill("#otp-code", " 782 127")
    assert pg.evaluate("() => { " + zeile + "\n return code; }") == "782127"
    i = vorlage.index("window.addEventListener('beforeunload'")
    pg.evaluate("() => { " + vorlage[i:vorlage.index("\n});", i) + 4] + " }")
    pruef = "() => { const e = new Event('beforeunload', {cancelable: true}); window.dispatchEvent(e); return e.defaultPrevented; }"
    assert pg.evaluate(pruef) is False
    pg.fill("#reply-text", "Liebe Frau")
    assert pg.evaluate(pruef) is True
    pg.close()


def test_schmale_vorschau_schneidet_nichts_ab(seite):  # noqa: F811
    pg = seite("/template", breite=1280)
    masse = pg.evaluate("""async () => { const mess = async ein => { const b = document.createElement('div'); b.style.width = '300px'; document.body.appendChild(b);
        sigVorschau(b, '<table style="width:600px"><tr><td>Breit</td></tr></table>', ein); await new Promise(r => setTimeout(r, 900));
        const d = b.querySelector('iframe').contentDocument; const t = d.querySelector('table').getBoundingClientRect(); b.remove(); return t.right; };
        return [await mess(true), await mess(undefined)]; }""")
    assert masse[0] <= 301 and masse[1] >= 600, masse
    pg.context.close()


# ── Verwaltung: Meldungen, Herkunft, Protokoll ──

@pytest.mark.parametrize("fehler, soll", [
    (ConnectionRefusedError(61, "Connection refused"), "nimmt keine Verbindung an"), (TimeoutError("timed out"), "antwortet nicht"),
    (__import__("socket").gaierror(8, "nodename nor servname"), "wurde nicht gefunden"), (ValueError("etwas anderes"), "etwas anderes")])
def test_netzfehler_in_worten(fehler, soll):
    import netzfehler
    assert soll in netzfehler.text(fehler, "Der Server x")
    try:
        try:
            raise fehler
        except Exception as innen:
            raise RuntimeError("Hülle") from innen
    except RuntimeError as aussen:
        text = netzfehler.text(aussen, "Der Server x")
    assert (soll in text) is not isinstance(fehler, ValueError) and "Hülle" in text


def test_testmail_prueft_die_adressen(klient):
    r = klient.post("/api/test-mail", json={"from_email": "kein-at", "to_email": "a@firma.example"})
    assert r.status_code == 400 and "kein-at" in r.json()["detail"]


def _backup(tmp_path, einstellungen, version="1.0.0"):
    import zipfile
    p = tmp_path / "b.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("README.txt", f"EXO\nErstellt: 2026-12-01T10:00:00Z\nVersion:  {version}\n")
        z.writestr("data/settings.json", json.dumps(einstellungen))
    return p.read_bytes()


def test_backup_einer_anderen_installation_warnt(tmp_path, monkeypatch):
    import backup_manager as bm
    werte = {"TENANT_DOMAIN": "firma.onmicrosoft.com", "PUBLIC_HOSTNAME": "gw.firma.example"}
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: werte[k] if k in werte else echt(k, *a))
    monkeypatch.setattr(config, "VERSION", "1.17.0")
    h = bm._herkunft(_backup(tmp_path, werte))
    assert h["warnungen"] == [] and any("Version: 1.0.0" in z for z in h["zeilen"])
    h = bm._herkunft(_backup(tmp_path, {**werte, "TENANT_DOMAIN": "andere.onmicrosoft.com"}, "1.99.0"))
    assert len(h["warnungen"]) == 2 and "neueren Version 1.99.0" in h["warnungen"][0] and "andere.onmicrosoft.com" in h["warnungen"][1]
    assert bm._herkunft(b"kaputt") == {"zeilen": [], "warnungen": []}
    assert "herkunft" in bm.inspect_backup(_backup(tmp_path, werte))


def test_wartende_mail_steht_lesbar_im_protokoll(tmp_path, monkeypatch, klient):
    import aenderungen_routen
    import aenderungsprotokoll
    _wartend(tmp_path, monkeypatch, from_addr="a@firma.example", to_addrs=["b@x.example"])
    e, teile = aenderungen_routen.TABELLE.eintrag("DELETE", "/api/maintenance/mails/m1")
    assert teile["mail_id"] == "a@firma.example → b@x.example"
    assert aenderungen_routen.TABELLE.eintrag("DELETE", "/api/maintenance/mails/weg")[1]["mail_id"] == "weg"
    da = []
    monkeypatch.setattr(aenderungsprotokoll, "merke", lambda *a, **k: da.append(a))
    klient.get("/api/maintenance/mails/m1/preview")
    assert da == [("Betrieb", "Mail in der Warteschlange angesehen", "a@firma.example → b@x.example")]


def test_protokoll_nennt_auch_ausgetretene(monkeypatch):
    import exo_mailboxes
    zeilen = []
    monkeypatch.setattr(exo_mailboxes, "_cache", [{"guid": GUID, "primary": "weg@firma.example", "addresses": []}])
    monkeypatch.setattr(settings_store.aenderungsprotokoll, "werte", lambda b, k, alt, neu, geheim=False: zeilen.append((alt, neu)))
    s = settings_store._Protokollstand(lambda k: False, lambda k: False)
    s.merken({"INTERNAL_GROUPS": {"V": [GUID]}, "MAILBOX_CONFIG": {}})
    s.gespeichert({"INTERNAL_GROUPS": {"V": []}, "MAILBOX_CONFIG": {}})
    assert zeilen == [({"V": ["weg@firma.example"]}, {"V": []})]


def test_schalter_heissen_im_protokoll_wie_in_worten():
    import aenderungen_routen
    import einstellungen_register as reg
    assert not [k for k in aenderungen_routen.NAMEN if k not in reg.REGISTER], "Name ohne Einstellung"
    assert {"BAUSTEIN_INTERN_GATEWAY", "SECURE_PORTAL_ENABLED", "ENC_TRIGGER"} <= set(aenderungen_routen.NAMEN)


def test_gruppenname_hat_eine_grenze(klient, speicher):
    r = _gruppen_speichern(klient, {"x" * 81: []})
    assert r.status_code == 400 and "zu lang" in r.json()["detail"] and speicher["INTERNAL_GROUPS"]
    assert _gruppen_speichern(klient, {"x" * 80: []}).status_code == 200


@pytest.mark.parametrize("am, banner", [("2027-01-15&um=17:00", True), ("2027-01-15&um=20:00", False), ("2027-01-12", True), ("2027-01-11", True), ("2027-01-15", True), ("2027-01-10", False), ("2027-01-16", False), ("", False)])
def test_richtlinienergebnis_an_einem_anderen_tag(klient, monkeypatch, am, banner):
    import vorschau
    gesehen = []

    async def zusammenstellen(email, fall, jetzt=None, **k):
        gesehen.append(jetzt)
        return {"error": None, "teile": []}
    monkeypatch.setattr(vorschau, "zusammenstellen", zusammenstellen)
    assert klient.get("/api/richtlinienergebnis?email=a@firma.example&am=" + am).status_code == 200
    import banner_campaigns
    c = {"id": "1", "name": "Messe", "banner": "B", "enabled": True, "start": "2027-01-11T08:00:00Z", "end": "2027-01-15T18:00:00Z"}
    assert (gesehen[0] is None) is (am == "") and ((banner_campaigns.status(c, gesehen[0]) == "aktiv") if am else False) is banner
    assert klient.get("/api/richtlinienergebnis", params={"email": "a@firma.example", "am": "quatsch"}).status_code == 400


def test_abgelaufenes_zertifikat_fragt_nach(tmp_path, monkeypatch):
    import datetime as dt
    import smime_store
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    monkeypatch.setattr(smime_store, "_eigene_adressen", lambda e: {e})
    monkeypatch.setattr(smime_store, "eigener_ordner", lambda e, schreiben=False: tmp_path)
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    n = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "a@firma.example")])
    jetzt = dt.datetime.now(dt.timezone.utc)
    z = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(5)
         .not_valid_before(jetzt - dt.timedelta(days=400)).not_valid_after(jetzt - dt.timedelta(days=5))
         .add_extension(x509.SubjectAlternativeName([x509.RFC822Name("a@firma.example")]), False).sign(k, hashes.SHA256()))
    datei = pkcs12.serialize_key_and_certificates(b"x", k, z, None, serialization.NoEncryption())
    with pytest.raises(smime_store.Abgelaufen, match="Zum Öffnen alter Mails"):
        smime_store.store_p12_slot("a@firma.example", datei)
    assert smime_store.store_p12_slot("a@firma.example", datei, andere_adresse=True)["slot_id"]


def test_vorschau_der_warteschlange_schliesst_mit_escape(seite):  # noqa: F811
    pg = seite("/log/warteschlange", breite=1280)
    pg.evaluate("() => { document.getElementById('held-preview-modal').style.display = 'flex'; }")
    pg.keyboard.press("Escape")
    assert not pg.is_visible("#held-preview-modal")
    pg.context.close()


@pytest.mark.parametrize("neu, fragt", [("10", True), ("400", False)])
def test_kuerzere_aufbewahrung_fragt_nach(seite, neu, fragt):  # noqa: F811
    pg = seite("/settings/betrieb", breite=1280)
    da = []
    pg.route("**/settings", lambda r: (da.append(1), r.fulfill(json={"ok": True})) if r.request.method == "POST" else r.continue_())
    pg.evaluate("() => { window._f = []; window.confirm = t => { _f.push(t); return false; }; }")
    pg.fill("#log-retention", neu)
    pg.click("#logging-btn")
    pg.wait_for_timeout(500)
    assert len(pg.evaluate("() => _f")) == int(fragt) and len(da) == int(not fragt)
    pg.context.close()


@pytest.mark.parametrize("neu, umbenannt, soll", [
    ({"Einkauf": []}, {}, ["Einkauf"]),                                          # Vertrieb gelöscht
    ({"Vertrieb": [], "Einkauf": []}, {}, ["Vertrieb", "Einkauf"]),              # nichts geändert
    ({"Verkauf": [], "Einkauf": []}, {"Vertrieb": "Verkauf"}, ["Verkauf", "Einkauf"]),
    ({"Vertrieb": [], "Einkauf": [], "Früher": []}, {}, ["Vertrieb", "Einkauf"]),  # neu, gleicher Name wie eine gelöschte
    ({"Vertrieb": [], "Einkauf": [], "Früher": []}, {"Lager": "Früher"}, ["Vertrieb", "Einkauf"])])
def test_vorlagenwahl_gilt_nur_der_gruppe_fuer_die_sie_gegeben_wurde(klient, speicher, neu, umbenannt, soll):
    import gruppen
    speicher.update(INTERNAL_GROUPS={"Vertrieb": [], "Einkauf": [], "Lager": []}, SELF_TEMPLATE_GROUPS=["Vertrieb", "Früher", "Einkauf"],
                    DYNAMIC_GROUPS={}, CUSTOM_POLICIES=[], BANNER_CAMPAIGNS=[], NOTBETRIEB_REGELN=[])
    assert gruppen.verwaiste_bezuege() == ["Freigabe der Vorlagenwahl im Self-Service für „Früher“"]
    r = klient.post("/api/settings/internal-groups/save", json={"groups": neu, "umbenannt": umbenannt})
    assert r.status_code == 200 and r.json()["vorlagenwahl"] == soll and speicher["SELF_TEMPLATE_GROUPS"] == soll
    assert gruppen.verwaiste_bezuege() == []


@pytest.mark.parametrize("ca", ["digicert_direct", "hub"])
def test_ablaufmail_behauptet_keine_laufende_verlaengerung(ca):
    from ca_backends import digicert_direct, hub_provider
    b = digicert_direct.DigiCertDirectBackend() if ca == "digicert_direct" else hub_provider.HubProviderBackend({"id": "a", "label": "A"})
    html = b.get_instructions_html("a@firma.example", 5, "01.02.2027", "https://x", {})
    assert "noch nicht gestartet" in html and "Leite diese Mail an deine IT weiter" in html and "https://x" not in html


def test_loeschen_nennt_zeitfenster_und_vorlagenwahl(seite):  # noqa: F811
    pg = seite("/mailboxes", breite=1280)
    pg.wait_for_load_state("networkidle")
    text = pg.evaluate("""async () => { let t = ''; window.confirm = x => { t = x; return false; };
        _groups['Rat'] = []; _zeitfensterGruppen = ['Rat']; _selfTplFreigabe = ['Rat']; await removeGroup('Rat');
        const mit = t; _zeitfensterGruppen = []; _selfTplFreigabe = []; await removeGroup('Rat'); return [mit, t]; }""")
    assert "Zeitfenster im Ausfallschutz" in text[0] and "selbst wählen" in text[0]
    assert "Zeitfenster" not in text[1] and "selbst wählen" not in text[1]
    pg.context.close()


# ── „Abbrechen“ löst nie etwas aus ──

def _abbrechen_pruefen(*pfade):
    import subprocess
    aus = subprocess.run(["node", str(Path(__file__).parent.parent / "tools" / "abbrechencheck.js"), *map(str, pfade)],
                         capture_output=True, text=True, timeout=60)
    assert aus.returncode == 0, aus.stderr[-800:]
    return json.loads(aus.stdout)


@pytest.mark.skipif(not __import__("shutil").which("node"), reason="node fehlt")
def test_abbrechen_loest_in_keiner_rueckfrage_etwas_aus(tmp_path):
    statisch = VORLAGEN.parent / "static"
    d = _abbrechen_pruefen(VORLAGEN, statisch)
    alle = sum(len(re.findall(r"\bconfirm\(", p.read_text(encoding="utf-8"))) for o in (VORLAGEN, statisch) for p in o.iterdir()
               if p.suffix in (".html", ".js"))
    im_kommentar = 0
    assert d["befunde"] == [] and d["anzahl"] == alle - im_kommentar, "jede Rückfrage ist erfasst"
    for schlecht in ("const x = confirm('a'); await postJSON('/x', {x: x});", "if (confirm('a')) { a(); } else { postJSON('/x'); }",
                     "if (!confirm('a')) { savePartial({}); return; }", "if (confirm('a')) y = 1; postJSON('/x', y);",
                     "postJSON('/x', {voll: confirm('a')});", "const z = confirm('a') ? 1 : fetch('/x');"):
        p = tmp_path / "s.js"
        p.write_text("async function f() { let y; " + schlecht + " }", encoding="utf-8")
        assert _abbrechen_pruefen(p)["befunde"], schlecht
    for gut in ("if (!confirm('a')) return; await postJSON('/x');", "if (b && !confirm('a')) return; postJSON('/x');",
                "return confirm('a') ? postJSON('/x') : null;", "if (confirm('a')) { postJSON('/x'); return; } if (!confirm('b')) return; postJSON('/y');"):
        p.write_text("async function f() { let b; " + gut + " }", encoding="utf-8")
        assert not _abbrechen_pruefen(p)["befunde"], gut


@pytest.mark.parametrize("knopf, antwort, soll", [("hubDisconnect", False, []), ("hubDisconnect", True, [{"close_remote": False}]),
                                                  ("hubKontoSchliessen", False, []), ("hubKontoSchliessen", True, [{"close_remote": True}])])
def test_hub_trennen_und_konto_schliessen(seite, knopf, antwort, soll):  # noqa: F811
    pg = seite("/settings/connect", breite=1280)
    da = []
    pg.context.route("**/api/hub/**", lambda r: (r.request.method == "POST" and da.append(r.request.post_data_json), r.fulfill(json={"ok": True}))[1])
    n = pg.evaluate("async ([k, a]) => { let n = 0; window.confirm = () => { n++; return a; }; await window[k](); return n; }", [knopf, antwort])
    assert n == 1 and da == soll
    pg.context.close()


# ── Zertifikate: gilt noch nicht, falsche Adresse, Ablauf ohne Nachfolger ──

@pytest.fixture
def zertifikate(tmp_path, monkeypatch):
    """`bauen(adresse, ab, bis)` → PKCS#12 ohne Kennwort; Tage relativ zu heute."""
    import datetime as dt
    import smime_store
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(smime_store, "eigener_ordner", lambda e, schreiben=False: tmp_path / e)
    monkeypatch.setattr(smime_store, "_eigene_adressen", lambda e: {e})
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jetzt = dt.datetime.now(dt.timezone.utc)

    def bauen(adresse, ab, bis, nr=[100]):
        nr[0] += 1
        n = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, adresse)])
        z = (x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(nr[0])
             .not_valid_before(jetzt + dt.timedelta(days=ab)).not_valid_after(jetzt + dt.timedelta(days=bis))
             .add_extension(x509.SubjectAlternativeName([x509.RFC822Name(adresse)]), False).sign(k, hashes.SHA256()))
        return pkcs12.serialize_key_and_certificates(b"x", k, z, None, serialization.NoEncryption())
    return bauen


ICH = "a@firma.example"


def test_noch_nicht_gueltiges_zertifikat_verdraengt_das_gueltige_nicht(zertifikate):
    import smime_store as st
    alt = st.store_p12_slot(ICH, zertifikate(ICH, -30, 300))["slot_id"]
    neu = zertifikate(ICH, 20, 400)
    with pytest.raises(st.NochNichtGueltig, match="gilt erst ab"):
        st.store_p12_slot(ICH, neu)
    info = st.store_p12_slot(ICH, neu, andere_adresse=True)
    assert info["is_default"] is False and info["gilt_ab"] and {c["slot_id"]: c["is_default"] for c in st.list_user_certs(ICH)}[alt]
    assert alt in str(st.get_signing_paths(ICH, nur_gueltig=True)[0])
    # Key Vault: Dort zählt allein der Standard, ein Ausweichen auf andere Slots gibt es nicht.
    assert alt in str(st.get_signing_cert_path(ICH, nur_unwiderrufen=True, nur_gueltig=True))


def test_noch_nicht_gueltiges_ist_standard_wenn_sonst_keines_gilt(zertifikate):
    import smime_store as st
    st.store_p12_slot(ICH, zertifikate(ICH, -300, -2), andere_adresse=True)
    assert st.store_p12_slot(ICH, zertifikate(ICH, 20, 400), andere_adresse=True)["is_default"] is True
    assert st.get_signing_paths(ICH, nur_gueltig=True) is None, "bis dahin wird nicht unterschrieben"


def test_ausweichen_nie_auf_ein_zertifikat_mit_fremder_adresse(zertifikate):
    import smime_store as st
    fremd = st.store_p12_slot(ICH, zertifikate("b@firma.example", -30, 300), andere_adresse=True)
    assert fremd["fremde_adresse"] == "b@firma.example"
    assert st.get_signing_paths(ICH, nur_gueltig=True), "ausdrücklich als Standard bestätigt"
    st.store_p12_slot(ICH, zertifikate(ICH, -300, -2), andere_adresse=True)      # abgelaufen, neuer Standard
    assert st.get_signing_paths(ICH, nur_gueltig=True) is None


def test_eine_rueckfrage_nennt_alle_bedenken(zertifikate):
    import smime_store as st
    with pytest.raises(st.AndereAdresse) as e:
        st.store_p12_slot(ICH, zertifikate("b@firma.example", -300, -2))
    assert "abgelaufen" in str(e.value) and "b@firma.example" in str(e.value) and e.value.adressen == ["b@firma.example"]


@pytest.mark.parametrize("cfg, nachfolger, offen", [
    ({}, False, True), ({"backend": "assisted_manual", "notify_user": True}, False, True), ({"backend": "castle_acme", "auto_renew": True}, False, False),
    ({"backend": "castle_acme", "auto_renew": False}, False, True), ({}, True, False)])
def test_ablauf_faellt_auch_bei_hochgeladenen_auf(monkeypatch, cfg, nachfolger, offen):
    import abnahme
    import smime_store
    monkeypatch.setattr(smime_store, "list_certs", lambda: [{"email": ICH, "days_left": 9}])
    monkeypatch.setattr(smime_store, "list_user_certs", lambda e: [{"days_left": 9}] + ([{"days_left": 300}] if nachfolger else []))
    monkeypatch.setattr(settings_store, "get", lambda k, *a: {"CA_USER_CONFIG": {ICH: cfg}, "CERT_WARN_DAYS": 30}.get(k))
    p = abnahme._ablauf_ohne_erneuerung()
    assert (p["zustand"] == abnahme.OFFEN) is offen and (ICH in p["befund"]) is offen


# ── Kampagne, Warteschlange, Abgleich ──

def test_kampagne_nennt_gruppen_mit_ausdruecklich_keinem_banner(monkeypatch):
    import banner_campaigns as bc
    import gruppen
    import signature_engine
    camp = {"id": "1", "name": "Messe", "banner": "B", "enabled": True, "group": "", "fuer": ["ohne"]}
    monkeypatch.setattr(bc, "liste", lambda: [camp])
    monkeypatch.setattr(bc, "status", lambda c, now: "aktiv")
    monkeypatch.setattr(bc, "_arten_je_postfach", lambda c: {"k1": "ohne", "k2": "ohne"})
    monkeypatch.setattr(gruppen, "interne_gruppen", lambda: {"Vorstand": ["k1"], "Rat": ["k3"]})
    monkeypatch.setattr(signature_engine, "vorlage_da", lambda n: True)
    regeln = [{"group_name": "Vorstand", "vorlagen": {"banner": ""}}, {"group_name": "Rat", "vorlagen": {"sig": "X"}}]
    monkeypatch.setattr(settings_store, "get", lambda k, *a: regeln if k == "CUSTOM_POLICIES" else {})
    monkeypatch.setattr(__import__("policies"), "baustein_quelle", lambda s: (True, True))
    r = bc.reichweite()["1"]
    assert r["erreicht"] == 2 and r["trotz_regel"] == ["Vorstand"]
    camp["fuer"] = ["richtlinie"]
    assert bc.reichweite()["1"]["trotz_regel"] == []


def test_alle_zustellen_laesst_ungeklaerte_liegen(seite):  # noqa: F811
    pg = seite("/log/warteschlange", breite=1280)
    da = []
    mails = [{"id": str(i), "timestamp": "2026-12-24T10:00:00Z", "from_addr": "a@x", "to_addrs": ["b@x"], "subject": f"M{i}", **m} for i, m in enumerate(
        [{"reason": "maintenance"}, {"reason": "delivery_failed"}, {"reason": "ruecklauf"}, {"reason": "absender_unbestaetigt"}, {"reason": "maintenance", "gesperrt": True}])]
    pg.route("**/api/maintenance/mails", lambda r: r.fulfill(json={"ok": True, "mails": mails, "maintenance_mode": False}))
    pg.route("**/api/maintenance/mails/*/release", lambda r: (da.append(r.request.url.split("/")[-2]), r.fulfill(json={"ok": True}))[1])
    pg.evaluate("() => loadHeldMails()")
    pg.wait_for_selector("#held-zustellen-alle:not([hidden])")
    pg.evaluate("() => { window._f = []; window.confirm = t => { _f.push(t); return true; }; }")
    pg.click("#held-zustellen-alle")
    pg.wait_for_function("() => _f.length === 1")
    pg.wait_for_timeout(600)
    assert da == ["0", "1"] and "3 weitere Mails" in pg.evaluate("() => _f[0]")
    pg.context.close()


@pytest.mark.parametrize("ok", [True, False])
def test_gescheiterter_abgleich_bleibt_nach_dem_neuladen_sichtbar(monkeypatch, ok):
    import asyncio
    import abnahme
    import setup_wizard
    import verarbeitung
    from webui.routen import mailboxes as r
    werte = {}
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: werte[k] if k in werte else echt(k, *a))
    monkeypatch.setattr(settings_store, "update", werte.update)
    monkeypatch.setattr(verarbeitung, "braucht_gateway", lambda: True)
    monkeypatch.setattr(setup_wizard, "run_mailbox_dg_update", lambda *a: {"ok": ok, "output": "Rechte\nfehlen"})
    monkeypatch.setattr(setup_wizard, "run_app_access_policy_sync", lambda *a: None)
    import threading                                     # eigener Faden: Playwright hält im Hauptfaden eine Schleife offen
    f = threading.Thread(target=lambda: asyncio.run(r._run_dg_update_bg("a", "t", [])))
    f.start()
    f.join(20)
    p = abnahme._postfach_abgleich()
    assert (p["zustand"] == abnahme.OK) is ok and ("Rechte fehlen" in p["befund"]) is not ok
