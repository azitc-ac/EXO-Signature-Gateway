"""Postfächer, Outlook-Bereich und Rechteliste im echten Browser: Beschriftungen nach dem Speichern, Namen in der
Speicherleiste, Lesbarkeit im dunklen Design, Rechteliste auf dem Telefon."""
import pytest

pytest.importorskip("playwright.sync_api")

from test_ui_browser import _mb_seite_oeffnen, browser, seite, server  # noqa: E402,F401

VORGABEN = {"sig": "default", "min": "", "intern": "", "banner": "", "disclaimer": "", "oof": "", "addin": "*"}


def _zeilen():
    def zeile(name, **mehr):
        return {"email": f"{name}@contoso.example", "name": name, "type": "user", "sig": True, "smime": False,
                "verarbeiten": True, "bereit": True, "standard": dict(VORGABEN), "fest": {}, **mehr}
    return [zeile("anna"), zeile("bernd"), zeile("clara", fest={"sig": "Vertrieb"})]


def _label(pg, nr, klasse):
    return pg.evaluate("([nr, k]) => document.querySelectorAll('#mb-tbody tr')[nr].querySelector('.' + k)"
                       ".querySelector('option[value=\"__standard__\"]').textContent", [nr, klasse])


def test_liste_nennt_nach_dem_speichern_die_neue_vorgabe_und_behaelt_offene_aenderungen(seite):  # noqa: F811
    zeilen = _zeilen()
    pg = _mb_seite_oeffnen(seite, zeilen)
    pg.check("#adv-cb-einstellungen")               # alle Vorlagenspalten
    # Zwei angefangene Änderungen in der Liste: ein Haken und eine eigene Wahl.
    pg.locator("#mb-tbody tr:nth-child(1) .mb-sig").uncheck()
    pg.select_option("#mb-tbody tr:nth-child(2) .mb-min-sig", "default")
    assert pg.is_enabled("#mb-save-btn")

    def speichern(route):
        neu = route.request.post_data_json["TEMPLATE_POLICIES"]
        for z in zeilen:
            z["standard"] = {**neu, "sig": "Festwert" if z["fest"] else neu["sig"]}
        route.fulfill(json={"ok": True})
    pg.route("**/settings", speichern)
    pg.evaluate("""() => { const s = document.getElementById('policy-sig-tpl');
      s.add(new Option('Kompakt', 'Kompakt')); s.value = 'Kompakt'; s.dispatchEvent(new Event('change', {bubbles: true}));
      const a = document.getElementById('policy-addin-all'); a.checked = false;
      a.dispatchEvent(new Event('change', {bubbles: true})); }""")
    pg.click("#policy-btn")
    pg.wait_for_function("""() => document.querySelector('#mb-tbody tr .mb-template option').textContent
                                  === 'Vorgabe (Kompakt)'""", timeout=5000)

    assert _label(pg, 1, "mb-template") == "Vorgabe (Kompakt)"
    assert _label(pg, 1, "mb-addin-modus") == "Vorgabe (nur Standardsignatur)"
    assert _label(pg, 2, "mb-template") == "Festwert", "festgelegte Auswahl nennt nur den wirksamen Wert"
    # Die angefangenen Änderungen stehen noch da, sind noch offen und kämen beim Speichern mit.
    assert not pg.is_checked("#mb-tbody tr:nth-child(1) .mb-sig")
    assert pg.input_value("#mb-tbody tr:nth-child(2) .mb-min-sig") == "default"
    assert pg.is_enabled("#mb-save-btn")
    offen = pg.evaluate("() => _mbPayload().filter(p => _mbSnap[p.email] !== JSON.stringify(p)).map(p => p.email)")
    assert offen == ["anna@contoso.example", "bernd@contoso.example"]


def test_gruppen_kaestchen_folgen_den_gespeicherten_gruppen(seite):  # noqa: F811
    stand = {"gruppen": {"Vertrieb": [], "Einkauf": []}}

    def vorbereiten(p):
        p.route("**/api/settings/internal-groups", lambda r: r.fulfill(json=stand["gruppen"]))
        p.route("**/api/gruppen/dynamisch", lambda r: r.fulfill(json={"ok": True, "definitionen": {}, "status": None}))

        def speichern(r):
            stand["gruppen"] = r.request.post_data_json["groups"]
            r.fulfill(json={"ok": True})
        p.route("**/api/settings/internal-groups/save", speichern)
        p.route("**/settings", lambda r: r.fulfill(json={"ok": True}))
    pg = seite("/mailboxes", breite=1280, vorher=vorbereiten)
    pg.wait_for_selector("#groups-tbody input[data-orig='Vertrieb']")

    def kaestchen():
        return pg.evaluate("() => Object.fromEntries(Array.from(document.querySelectorAll('.self-tpl-gruppe'))"
                           ".map(c => [c.value, c.checked]))")

    def gruppen_speichern():
        pg.click("#groups-btn")
        pg.wait_for_function("() => document.getElementById('groups-save-result').dataset.zustand === 'fertig'")

    pg.evaluate("() => { _groups['R&D \"Süd\"'] = []; addGroup(); }")
    gruppen_speichern()
    assert kaestchen() == {"Einkauf": False, "Neue Gruppe": False, 'R&D "Süd"': False, "Vertrieb": False}

    pg.check("#adv-cb-einstellungen")               # Vorlagenwahl auch bei ausgeschalteter Selbstbedienung zeigen
    # Freigabe erteilen: Sie überlebt das nächste Speichern der Gruppen.
    with pg.expect_response(lambda r: r.url.endswith("/settings")):
        pg.locator(".self-tpl-gruppe[value='Vertrieb']").check()
    pg.wait_for_function("() => _selfTplFreigabe.length === 1")
    pg.evaluate("() => removeGroup('Einkauf')")
    gruppen_speichern()
    assert kaestchen() == {"Neue Gruppe": False, 'R&D "Süd"': False, "Vertrieb": True}
    assert "Vertrieb" in pg.inner_text("#self-tpl-stand")


def test_speicherleiste_nennt_gruppen_und_richtlinien(seite):  # noqa: F811
    pg = seite("/mailboxes", breite=1280)
    pg.wait_for_load_state("networkidle")
    pg.evaluate("() => { addGroup(); addCustomPolicy(); }")
    pg.wait_for_function("() => !document.getElementById('groups-btn').disabled"
                         " && !document.getElementById('cpol-btn').disabled")
    text = pg.inner_text(".speicher-leiste-text")
    assert text == "2 Abschnitte noch nicht gespeichert: Interne Gruppen, Benutzerdefinierte Richtlinien"


def _kontrast(pg, sel):
    """Kontrast der Schrift gegen den ersten deckenden Hintergrund darüber (WCAG)."""
    return pg.evaluate("""sel => {
      const rgb = s => s.match(/[\\d.]+/g).map(Number);
      const hell = c => { const [r, g, b] = c.map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
                          return .2126 * r + .7152 * g + .0722 * b; };
      const el = document.querySelector(sel);
      let h = el, grund = [255, 255, 255];
      while (h) { const b = rgb(getComputedStyle(h).backgroundColor);
                  if (b.length < 4 || b[3] === 1) { grund = b.slice(0, 3); break; } h = h.parentElement; }
      const a = hell(rgb(getComputedStyle(el).color).slice(0, 3)), b = hell(grund);
      return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); }""", sel)


@pytest.mark.parametrize("thema", ["light", "dark"])
def test_spaltenkopf_status_lesbar(seite, thema):  # noqa: F811
    pg = _mb_seite_oeffnen(seite, _zeilen(), thema=thema)
    assert pg.is_visible("#th-status")
    assert _kontrast(pg, "#th-status") >= 4.5


@pytest.mark.parametrize("thema", ["light", "dark"])
def test_anmeldehinweis_im_outlook_bereich_lesbar(seite, thema):  # noqa: F811
    pg = seite("/addin/compose", breite=393, thema=thema,
               vorher=lambda p: p.route("https://**", lambda r: r.abort()))
    pg.evaluate("t => { document.documentElement.setAttribute('data-theme', t);"
                " document.getElementById('login-required').style.display = 'block'; }", thema)
    assert _kontrast(pg, "#login-required p") >= 4.5


@pytest.mark.parametrize("breite", [320, 393])
def test_rechteliste_passt_auf_das_telefon(seite, monkeypatch, breite):  # noqa: F811
    import settings_store
    monkeypatch.setitem(settings_store._data, "ABWESENHEIT_AKTIV", True)
    rechte = [
        {"name": "MailboxSettings.ReadWrite", "zweck": "Zentrale Abwesenheitsnotiz, Abwesenheitsantwort bei Ablage im Posteingang",
         "api": "Graph", "erteilt": None},
        {"name": "Calendars.Read", "zweck": "Abwesenheit aus dem Kalender", "api": "Graph", "erteilt": True, "benoetigt": False}]
    pg = seite("/abwesenheit", breite=breite, vorher=lambda p: p.route(
        "**/api/setup/berechtigungen?*", lambda r: r.fulfill(json={"ok": True, "berechtigungen": rechte})))
    pg.wait_for_selector(".ber-liste code")
    m = pg.evaluate("""() => { const rand = document.querySelector('.ber-liste').closest('.tabellen-rollbereich');
      const tr = document.querySelector('.ber-liste tr'), k = s => tr.querySelector(s).getBoundingClientRect();
      return {rollt: rand.scrollWidth - rand.clientWidth, name: k('code').top, nameUnten: k('code').bottom,
              ergebnis: k('.speicher-hinweis').top, zweck: k('.muted').top}; }""")
    assert m["rollt"] <= 1, "das Ergebnis darf nicht abgeschnitten sein"
    assert abs(m["name"] - m["ergebnis"]) < 8, "Name und Ergebnis stehen in einer Zeile"
    assert m["zweck"] >= m["nameUnten"] - 2, "der Zweck steht darunter"
