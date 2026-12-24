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
