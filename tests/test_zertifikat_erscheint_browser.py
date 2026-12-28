"""Bestellung läuft, die Seite ist offen: Das neue Zertifikat erscheint ohne Neuladen von Hand."""
import pytest

from test_ui_browser import browser, seite, server  # noqa: F401
from test_umbau_smime_browser import ADRESSE, postfach  # noqa: F401

import smime_store

ALT = {"email": ADRESSE, "is_default": True, "slot_id": "alt", "subject": "CN=Max", "issuer": "CN=CA", "days_left": 170,
       "expiry": "16.06.2027", "warning": False, "expired": False, "has_local_key": True}
NEU = {**ALT, "slot_id": "neu", "expiry": "27.12.2028", "days_left": 730}
LAEUFT = {"ok": True, "aktiv": True, "status": "submitted", "seit": "2026-12-28T16:48:23+00:00"}
KASTEN = ".hub-order"


@pytest.fixture
def lauf(seite, postfach, monkeypatch):  # noqa: F811
    """Seite öffnen, deren Statusabfrage nacheinander `antworten` liefert; die letzte bleibt stehen."""
    certs = [ALT]
    monkeypatch.setattr(smime_store, "list_user_certs", lambda e: [dict(c) for c in certs])

    def los(antworten, breite=1280, thema="light", neu=True):
        rufe = []

        def antwort(route):
            rufe.append(1)
            a = antworten[min(len(rufe), len(antworten)) - 1]
            if a == "weg":
                return route.abort()
            if neu and (not a.get("aktiv") or a["status"] == "issued"):
                certs[:] = [NEU, {**ALT, "is_default": False}]
            route.fulfill(json=a)

        def vorher(pg):
            pg.clock.install()
            pg.route("**/api/smime/hub-order/*", antwort)
            pg.route("**/api/smime/hub-order/*/abholen", lambda r: r.fulfill(json={"ok": True, "eingespielt": 1}))
            pg.geladen = []
            pg.on("load", lambda *_: pg.geladen.append(1))
        pg = seite("/smime", breite=breite, thema=thema, vorher=vorher)
        pg.rufe = rufe
        return pg
    return los


def _weiter(pg, bis):
    for _ in range(40):
        if bis():
            return True
        pg.clock.run_for(5000)
        pg.wait_for_timeout(50)
    return False


@pytest.mark.parametrize("breite", [1280, 393])
def test_im_hintergrund_eingespielt_erscheint_von_selbst(lauf, breite):
    pg = lauf([LAEUFT, LAEUFT, {"ok": True, "aktiv": False, "beendet": None}], breite=breite)
    assert _weiter(pg, lambda: "Neues Zertifikat ist da" in pg.inner_text(KASTEN))
    assert "gültig bis 27.12.2028" in pg.inner_text(KASTEN) and pg.get_attribute(KASTEN, "data-zustand") == "ok"
    pg.wait_for_function("document.querySelector('.user-hdr').innerText.includes('27.12.2028')")
    geladen = len(pg.geladen)
    pg.clock.run_for(120000)
    pg.wait_for_timeout(300)
    assert len(pg.geladen) == geladen, "keine Ladeschleife"
    assert pg.is_visible(KASTEN) and pg.evaluate("document.documentElement.scrollWidth") <= breite


def test_ohne_beobachtete_bestellung_wird_nicht_geladen(lauf):
    pg = lauf([{"ok": True, "aktiv": False, "beendet": None}])
    pg.clock.run_for(120000)
    pg.wait_for_timeout(300)
    assert len(pg.geladen) == 1 and not pg.is_visible(KASTEN)


def test_abgelehnt_laedt_nicht_neu_und_meldet_kein_zertifikat(lauf):
    pg = lauf([LAEUFT, {"ok": True, "aktiv": False, "beendet": {"art": "abgelehnt", "text": "Adresse unbekannt", "am": "2026-12-28T16:50:00+00:00"}}],
              neu=False)
    assert _weiter(pg, lambda: "Adresse unbekannt" in pg.inner_text(KASTEN))
    pg.clock.run_for(60000)
    pg.wait_for_timeout(300)
    assert len(pg.geladen) == 1 and "ist da" not in pg.inner_text(KASTEN)


def test_gleiches_zertifikat_wird_nicht_als_neu_gemeldet(lauf):
    pg = lauf([LAEUFT, {"ok": True, "aktiv": False, "beendet": None}], neu=False)
    assert _weiter(pg, lambda: len(pg.geladen) == 2)
    pg.wait_for_timeout(300)
    assert "Neues Zertifikat" not in pg.inner_text("body")


def test_kurzer_verbindungsabbruch_haelt_die_abfrage_nicht_an(lauf):
    pg = lauf([LAEUFT, "weg", LAEUFT, {"ok": True, "aktiv": False, "beendet": None}])
    assert _weiter(pg, lambda: "Neues Zertifikat ist da" in pg.inner_text(KASTEN))


def test_von_der_seite_abgeholt_meldet_dasselbe(lauf):
    pg = lauf([LAEUFT, {**LAEUFT, "status": "issued"}, {"ok": True, "aktiv": False, "beendet": None}])
    assert _weiter(pg, lambda: "Neues Zertifikat ist da" in pg.inner_text(KASTEN))
