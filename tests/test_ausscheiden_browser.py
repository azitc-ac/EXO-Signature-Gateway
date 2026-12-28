"""Postfach ausscheiden im Browser: Vorschau, Ergebnis im selben Fenster, Nachholen, Abschnitt auf der S/MIME-Seite."""
import pytest

from test_ausscheiden import ANDERE, EMAIL, _ablegen, ablage, lage, protokoll  # noqa: F401
from test_ui_browser import browser, seite, server  # noqa: F401

import ca_backends
import exo_mailboxes
import settings_store
from webui.routen import mailboxes as mb


@pytest.fixture
def postfaecher(lage, monkeypatch):  # noqa: F811
    liste = [{"primary": EMAIL, "addresses": [EMAIL], "guid": "g1", "display_name": "Max Mustermann", "type": "UserMailbox"}]
    monkeypatch.setattr(exo_mailboxes, "mit_hybrid", lambda *_a: [dict(m) for m in liste])
    monkeypatch.setitem(mb._zeilen_cache, "daten", None)      # hängt an der Fassung der Einstellungen, die der Aufbau umgeht
    monkeypatch.setitem(mb._zeilen_cache, "bis", 0.0)
    settings_store._revision += 1      # eine noch laufende ältere Abfrage legt ihr Ergebnis sonst als gültig ab
    monkeypatch.setitem(settings_store._data, "ADMIN_USERS", [{"upn": EMAIL, "role": "admin"}])

    async def wege():
        return []
    monkeypatch.setattr(ca_backends, "list_backends_aktuell", wege)


def _oeffnen(seite, postfach=EMAIL, **mehr):  # noqa: F811
    pg = seite("/mailboxes", **{"breite": 1280, **mehr})
    pg.locator(f'tr.mb-zeile[data-email="{postfach}"] .mb-bearbeiten button').click()
    pg.get_by_role("button", name="Ausscheiden …").click()
    pg.locator("#mb-aus-dialog[open]").wait_for()
    return pg


@pytest.mark.parametrize("breite", [1280, 393])
def test_vorschau_dann_ergebnis_dann_smime_seite(seite, postfaecher, breite):  # noqa: F811
    _ablegen()
    _ablegen()
    pg = _oeffnen(seite, breite=breite)
    text = pg.inner_text("#mb-aus-dialog")
    assert "Vertrieb" in text and "2 Zertifikate bleiben samt Schlüssel" in text and "Darf sich an der Verwaltung anmelden" in text
    assert not pg.is_checked("#mb-aus-widerruf") and pg.is_visible("#mb-aus-widerruf")
    assert not pg.is_visible("#mb-aus-aussteller")
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
    r = pg.locator("#mb-aus-dialog").bounding_box()
    assert abs(r["x"] * 2 + r["width"] - pg.evaluate("innerWidth")) < 20 and r["y"] > 5, "das Fenster steht in der Mitte"
    assert "g1" in settings_store.get("MAILBOX_CONFIG")
    pg.click("#mb-aus-ok")
    pg.locator("#mb-aus-ergebnis", has_text="ist ausgeschieden").wait_for()
    assert not pg.is_visible("#mb-aus-ok") and pg.inner_text("#mb-aus-zu") == "Schließen"
    assert pg.locator("#mb-aus-liste li").count() == 4 and "✗" not in pg.inner_text("#mb-aus-liste")
    assert "g1" not in settings_store.get("MAILBOX_CONFIG")
    pg = seite("/smime", breite=breite)
    assert "Schlüssel aufbewahrt seit" in pg.inner_text(".smime-user") and "gültig bis" not in pg.inner_text(".smime-user .user-hdr")
    assert pg.is_visible("#ausgeschieden")
    assert pg.evaluate("(e => e.scrollWidth <= e.clientWidth + 1)(document.querySelector('.smime-user .user-hdr strong'))"), "Adresse lesbar"
    pg.click("#smime-filter")
    pg.fill("#smime-filter", "gibtesnicht")
    assert not pg.is_visible("#ausgeschieden")


def test_was_nicht_klappt_laesst_sich_im_fenster_nachholen(seite, postfaecher, monkeypatch):  # noqa: F811
    _ablegen()
    echt = mb._speichern

    async def kaputt(body):
        raise RuntimeError("Exchange antwortet nicht")
    monkeypatch.setattr(mb, "_speichern", kaputt)
    pg = _oeffnen(seite)
    pg.click("#mb-aus-ok")
    pg.locator("#mb-aus-ergebnis", has_text="Nicht alles hat geklappt").wait_for()
    assert "✗ Nicht gelungen: Exchange antwortet nicht" in pg.inner_text("#mb-aus-liste")
    monkeypatch.setattr(mb, "_speichern", echt)
    assert pg.inner_text("#mb-aus-ok") == "Nachholen"
    pg.click("#mb-aus-ok")
    pg.locator("#mb-aus-ergebnis", has_text="ist ausgeschieden").wait_for()


def test_ohne_zertifikat_kein_widerruf_und_kein_satz_zu_schluesseln(seite, postfaecher):  # noqa: F811
    pg = _oeffnen(seite, ANDERE)
    assert not pg.is_visible("#mb-aus-widerruf-teil") and not pg.is_visible("#mb-aus-rechte")
    assert pg.inner_text("#mb-aus-schluessel") == ""
