"""Rückmeldungen, die stimmen müssen: Sammelaktion mit gescheiterter Verteilerliste, Wechsel Quelltext → Baukasten."""
import json

import pytest

import config
import signature_engine

pytest.importorskip("playwright")
pytest.importorskip("uvicorn")
from test_ui_browser import _mb_massen_seite, browser, seite, server  # noqa: E402,F401


@pytest.mark.parametrize("ok, text", [(False, "konnte nicht aktualisiert werden: Rechte fehlen"), (True, "Verteilerliste aktualisiert")])
def test_sammelaktion_meldet_die_verteilerliste(seite, ok, text):  # noqa: F811
    pg = _mb_massen_seite(seite, {"ok": True, "treffer": 30, "aenderungen": 7, "uebersprungen": {}, "zertifikate": None,
                                  "tippschutz": 0, "dg_running": True}, [])
    pg.route("**/api/mailboxes/dg-status", lambda r: r.fulfill(json={"state": "done", "ok": ok, "output": "Rechte fehlen"}))
    pg.select_option("#mb-massen-aktion", "sig_an")
    pg.click("#mb-massen-vorschau")
    pg.wait_for_selector("#mb-massen-dialog[open]")
    pg.click("#mb-massen-ok")
    pg.locator("#mb-massen-dg", has_text=text).wait_for(timeout=10000)
    pg.context.close()


@pytest.fixture
def vorlage(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "signature.html").write_text("<p>Standard</p>")
    (tmp_path / "leer.html").write_text("")
    (tmp_path / "leer.meta.json").write_text(json.dumps({"version": 1, "kind": "signatur", "blocks": []}))
    signature_engine._reload_env()
    yield tmp_path
    signature_engine._reload_env()


ALT = "<p style='font-family:Arial'><b>{{ user.displayName }}</b><br>Tel: {{ user.phone }}</p>"


def test_eingefuegter_quelltext_kommt_ohne_speichern_im_baukasten_an(seite, vorlage):  # noqa: F811
    pg = seite("/template?name=leer", breite=1280)
    pg.click("#tab-raw-btn")
    pg.fill("#html_content", ALT)
    pg.click("#tab-builder-btn")
    pg.locator("#umwandlung-hinweis").wait_for()
    assert pg.locator("#umwandlung-hinweis[data-umwandlung=ok]").count() == 1
    pg.click("#tab-raw-btn")
    pg.evaluate("window.__abrufe = 0; const f = window.fetch; window.fetch = (...a) => { if (String(a[0]).includes('/parse')) window.__abrufe++; return f(...a); }")
    pg.click("#tab-builder-btn")
    pg.wait_for_timeout(300)
    assert pg.evaluate("window.__abrufe") == 0, "unveränderter Quelltext überschreibt den Baukasten nicht noch einmal"
    pg.context.close()


def test_nach_dem_speichern_im_quelltext_steht_nichts_offen(seite, vorlage):  # noqa: F811
    pg = seite("/template?name=leer", breite=1280)
    pg.click("#tab-raw-btn")
    pg.fill("#html_content", ALT)
    pg.click("#raw-save-btn")
    pg.wait_for_url("**saved=1**")
    pg.wait_for_timeout(800)
    assert pg.locator("#tab-raw").is_visible(), "bleibt im Quelltext"
    assert pg.is_disabled("#save-builder-btn") and pg.locator("#umwandlung-hinweis").count() == 0
    assert "nicht gespeichert" not in pg.inner_text("body")
    pg.click("#tab-builder-btn")
    pg.locator("#umwandlung-hinweis[data-umwandlung=ok]").wait_for()
    pg.context.close()


def test_selbstbedienung_fragt_vor_dem_verlassen(browser, server):  # noqa: F811
    """Eine angezeigte, nicht gespeicherte Änderung der Abwesenheit geht beim Neuladen nicht still verloren."""
    from test_ui_browser import _self_kontext
    ctx = browser.new_context(viewport={"width": 1000, "height": 850})
    ctx.route("**/api/self/context", lambda r: r.fulfill(json=_self_kontext()))
    ctx.route("**/api/self/preview*", lambda r: r.fulfill(json={"oof_html": "<p>x</p>"}))
    ctx.route("**/appsforoffice.microsoft.com/**", lambda r: r.abort())
    pg, fragen = ctx.new_page(), []
    pg.on("dialog", lambda d: (fragen.append(d.type), d.accept()))
    pg.goto(f"{server}/self", wait_until="domcontentloaded")
    pg.wait_for_selector("#inhalt:not([hidden])", timeout=10000)
    pg.reload(wait_until="domcontentloaded")
    pg.wait_for_selector("#inhalt:not([hidden])", timeout=10000)
    assert fragen == [], "ohne Änderung keine Frage"
    pg.check("input[name=status][value=alwaysEnabled]")
    pg.locator(".hinweis.warn", has_text="Noch nicht gespeichert").first.wait_for()
    pg.reload(wait_until="domcontentloaded")
    assert fragen == ["beforeunload"]
    ctx.close()


def test_abgelehnter_wert_nennt_den_grund(seite):  # noqa: F811
    """Der echte Speicherweg: Der Server lehnt die Frist ab und sagt, warum."""
    pg = seite("/settings/betrieb", breite=1280)
    pg.evaluate("() => { const e = document.createElement('span'); e.id = 'probe-ergebnis'; document.body.append(e); }")
    speichern = "async () => await savePartial({LOG_RETENTION_DAYS: -5}, 'probe-ergebnis')"
    assert pg.evaluate(speichern) is False
    assert pg.inner_text("#probe-ergebnis").startswith("✗ nicht gespeichert: ") and "von 1 bis 3650" in pg.inner_text("#probe-ergebnis")
    pg.route("**/settings", lambda r: r.fulfill(status=502, body="<html>Bad Gateway</html>"))
    assert pg.evaluate(speichern) is False
    assert pg.inner_text("#probe-ergebnis") == "✗ nicht gespeichert"
    pg.context.close()
