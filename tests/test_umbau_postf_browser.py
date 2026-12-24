"""Postfächer, Abwesenheit, Mitarbeiterseiten und Outlook-Bereiche im echten Browser: Grundansicht, Seltenes hinter
„Erweiterte Einstellungen“ bzw. „Mehr“, und dass die Bedienung tut, was ihre Beschriftung sagt."""
import json

import pytest

pytest.importorskip("playwright.sync_api")

from test_ui_browser import _mb_seite_oeffnen, browser, seite, server  # noqa: E402,F401


@pytest.fixture(autouse=True)
def eigene_einstellungen(monkeypatch, tmp_path):
    import settings_store
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")


# ── Outlook: Signatur einfügen ───────────────────────────────────────────────

_OFFICE = """
window.__rufe = []; window.__text = '<div>Hallo Welt</div>'; window.__bereich = %s;
window.Office = {
  HostType: {Outlook: 'Outlook'}, AsyncResultStatus: {Succeeded: 'ok'}, CoercionType: {Html: 'html', Text: 'text'},
  EventType: {}, onReady: cb => cb({host: 'Outlook'}),
  context: {diagnostics: {platform: 'Test'}, ui: {}, officeTheme: null,
    requirements: {isSetSupported: () => window.__bereich},
    mailbox: {userProfile: {emailAddress: 'max@firma.at'}, item: {
      disableClientSignatureAsync: cb => cb({status: 'ok'}),
      body: {
        getTypeAsync: cb => cb({status: 'ok', value: 'html'}),
        getAsync: (t, cb) => cb({status: 'ok', value: window.__text}),
        setAsync: (h, o, cb) => { window.__rufe.push(h); window.__text = h; cb({status: 'ok'}); },
        setSignatureAsync: (h, o, cb) => { window.__rufe.push(h); cb(window.__fehler || {status: 'ok'}); }}}}}};
"""


def _compose(seite, vorlagen, bereich=True, status=None, breite=320, thema="light"):  # noqa: F811
    zustand = status if status is not None else {"code": 200}

    def signatur(r):
        if zustand["code"] != 200:
            return r.fulfill(status=zustand["code"], json={"detail": "kaputt"})
        from urllib.parse import parse_qs, urlparse
        name = (parse_qs(urlparse(r.request.url).query).get("template") or ["default"])[0]
        html = f"<div><table><tr><td>Signaturtext {name} Beispiel</td></tr></table></div>"
        r.fulfill(json={"marked_html": html, "preview_html": html, "zu_gross": 0})

    def vorher(p):
        p.route("https://**", lambda r: r.abort())
        p.add_init_script("try { localStorage.setItem('exo_addin_session', 'merkmal'); } catch (e) {}")
        p.route("**/office.js", lambda r: r.fulfill(content_type="application/javascript",
                                                    body=_OFFICE % json.dumps(bereich)))
        p.route("**/api/addin/templates?*", lambda r: r.fulfill(json={"templates": vorlagen, "default": "default"}))
        p.route("**/api/addin/signature?*", signatur)
        p.route("**/api/addin/meldung", lambda r: r.fulfill(json={"ok": True}))
    return seite("/addin/compose", breite=breite, thema=thema, vorher=vorher)


def _knopf_bereit(pg):
    pg.wait_for_function("() => !document.getElementById('btn-insert').disabled")


@pytest.mark.parametrize("bereich", [True, False])
def test_vorlage_ansehen_aendert_die_mail_nicht(seite, bereich):  # noqa: F811
    pg = _compose(seite, ["default", "Kompakt", "Lang"], bereich=bereich)
    _knopf_bereit(pg)
    assert pg.inner_text("#btn-insert") == "Signatur einfügen"
    for name in ("Kompakt", "Lang", "Kompakt"):
        with pg.expect_response("**/api/addin/signature?*"):
            pg.select_option("#tpl-select", name)
        _knopf_bereit(pg)
    pg.wait_for_timeout(500)                              # auch nichts Verzögertes
    assert pg.evaluate("window.__rufe") == [], "Ansehen darf nichts in die Mail schreiben"
    pg.click("#btn-insert")
    assert "Signaturtext Kompakt" in pg.evaluate("window.__rufe[0]")
    assert pg.inner_text("#btn-insert") == "Signatur ersetzen"
    pg.context.close()


def test_ersetzen_findet_die_eingefuegte_signatur_auch_nach_mehrfachem_ansehen(seite):  # noqa: F811
    """Ohne Signaturbereich sucht das Add-in die alte Signatur im Text: nach der, die drinsteht, nicht nach der
    zuletzt angesehenen — sonst stünden beide untereinander."""
    pg = _compose(seite, ["default", "Kompakt", "Lang"], bereich=False)
    _knopf_bereit(pg)
    pg.click("#btn-insert")
    for name in ("Kompakt", "Lang"):
        with pg.expect_response("**/api/addin/signature?*"):
            pg.select_option("#tpl-select", name)
        _knopf_bereit(pg)
    pg.click("#btn-insert")
    text = pg.evaluate("window.__text")
    assert text.count("Signaturtext") == 1 and "Signaturtext Lang" in text and "Hallo Welt" in text
    assert "ersetzt" in pg.inner_text("#status")
    pg.context.close()


def test_eine_vorlage_ein_klick(seite):  # noqa: F811
    pg = _compose(seite, ["default"])
    _knopf_bereit(pg)
    assert not pg.is_visible("#tpl-row") and not pg.is_visible("#btn-neu")
    pg.click("#btn-insert")
    assert len(pg.evaluate("window.__rufe")) == 1
    pg.context.close()


def test_stoerung_in_alltagssprache_mit_zweitem_versuch(seite):  # noqa: F811
    status = {"code": 500}
    pg = _compose(seite, ["default"], status=status)
    pg.wait_for_selector("#btn-neu", state="visible")
    text = pg.inner_text("body")
    assert "Deine Signatur konnte nicht geladen werden. Versuche es noch einmal." in text
    for technisch in ("HTTP", "500", "Debug", "Body analysieren", "EXO Signatur", "Gateway"):
        assert technisch not in text, technisch
    assert pg.title() == "Signatur einfügen"
    status["code"] = 200
    pg.click("#btn-neu")
    _knopf_bereit(pg)
    assert not pg.is_visible("#btn-neu")
    pg.evaluate("window.__fehler = {status: 'x', error: {message: 'InvalidFormatError'}}")
    with pg.expect_request("**/api/addin/meldung") as gemeldet:
        pg.click("#btn-insert")
    assert "InvalidFormatError" in gemeldet.value.post_data and "InvalidFormatError" not in pg.inner_text("body")
    assert pg.inner_text("#btn-insert") == "Signatur einfügen", "nichts eingefügt, nichts zu ersetzen"
    assert pg.evaluate("document.documentElement.scrollWidth") <= 320
    pg.context.close()


# ── Signieren und Verschlüsseln: ein Schalter für die Hinweise ───────────────

def _optionen(**werte):
    alle = {"signieren": True, "verschluesseln": False, "zertifikatshinweis": True, "hinweis_art": True,
            "hinweis_ohne": True}
    alle.update(werte)
    return {"aktiv": True, "stand": 1, "optionen": {
        n: {"wert": w, "aenderbar": n not in ("verschluesseln",), "hinweis": ""} for n, w in alle.items()}}


def _self_optionen(browser, server, stand, scheitert=False):  # noqa: F811
    """/self mit nachgebildeten Antworten; gespeicherte Werte landen in `stand`."""
    from test_ui_browser import _self_mit_optionen

    def post(koerper):
        if scheitert:
            return 500, {"detail": "kaputt"}
        for n, w in koerper.items():
            stand["optionen"][n]["wert"] = w
        return 200, stand
    pg, gesendet = _self_mit_optionen(browser, server, stand, post=post, breite=320)
    pg.click("#r-smime")
    return pg, gesendet


_SAMMEL = "() => { const k = document.getElementById('so-hinweise'); return [k.checked, k.indeterminate, k.disabled]; }"


def test_ein_schalter_fuer_alle_hinweise(browser, server):  # noqa: F811
    pg, gesendet = _self_optionen(browser, server, _optionen())
    assert pg.locator("#p-smime h2").all_inner_texts() == ["Eine einzelne Mail geschützt senden", "Für alle meine Mails"]
    assert pg.evaluate(_SAMMEL) == [True, False, False]
    assert not pg.is_visible("#so-hinweis_art"), "die einzelnen Hinweise stehen unter „Mehr“"
    pg.click("#so-hinweise")
    pg.wait_for_selector("#so-hinweise-m[data-zustand=ok]")
    assert gesendet == [{"zertifikatshinweis": False, "hinweis_art": False, "hinweis_ohne": False}]
    pg.click("#p-smime summary")
    pg.check("#so-hinweis_art")
    pg.wait_for_selector("#so-hinweis_art-m[data-zustand=ok]")
    assert pg.evaluate(_SAMMEL) == [False, True, False] and "nur einige" in pg.inner_text("#so-hinweise-t")
    assert pg.evaluate("document.documentElement.scrollWidth") <= 320
    pg.context.close()


def test_festgelegter_hinweis_wird_nicht_mitgeschickt(browser, server):  # noqa: F811
    stand = _optionen(hinweis_art=False, hinweis_ohne=False)
    stand["optionen"]["zertifikatshinweis"]["aenderbar"] = False
    pg, gesendet = _self_optionen(browser, server, stand)
    assert pg.evaluate(_SAMMEL) == [False, False, False]
    pg.click("#so-hinweise")
    pg.wait_for_selector("#so-hinweise-m[data-zustand=ok]")
    assert gesendet == [{"hinweis_art": True, "hinweis_ohne": True}]
    pg.context.close()


def test_gescheitertes_speichern_stellt_teilweise_wieder_her(browser, server):  # noqa: F811
    pg, _ = _self_optionen(browser, server, _optionen(hinweis_art=False), scheitert=True)
    assert pg.evaluate(_SAMMEL) == [False, True, False]
    pg.click("#so-hinweise")
    pg.wait_for_selector("#so-hinweise-m[data-zustand=fehler]")
    assert pg.evaluate(_SAMMEL) == [False, True, False]
    pg.context.close()


def test_aufgabenbereich_hat_denselben_sammelschalter(seite):  # noqa: F811
    pg = seite("/addin/senden/optionen", breite=320, vorher=lambda p: p.route("https://**", lambda r: r.abort()))
    pg.evaluate("d => { window.__stand = d; exoOptionenZeigen(d); }", _optionen(hinweis_ohne=False))
    lage = "() => { const k = document.getElementById('o-hinweise'); return [k.checked, k.indeterminate, k.disabled]; }"
    assert pg.evaluate(lage) == [False, True, False]
    assert not pg.is_visible("#o-hinweis_art")
    pg.evaluate("""() => {
      localStorage.setItem('exo_addin_session', 'merkmal');
      window.fetch = (u, o) => { const k = window.__koerper = JSON.parse(o.body);
        for (const n in k) window.__stand.optionen[n].wert = k[n];
        return Promise.resolve(new Response(JSON.stringify(window.__stand), {status: 200})); }; }""")
    pg.click("#o-hinweise")
    pg.wait_for_selector("#m-hinweise[data-zustand=ok]")
    assert pg.evaluate("window.__koerper") == {"zertifikatshinweis": True, "hinweis_art": True, "hinweis_ohne": True}
    assert pg.evaluate(lage) == [True, False, False]
    text = pg.inner_text("body")
    assert "Alle meine Mails digital unterschreiben" in text and "standardmäßig" not in text
    pg.context.close()


# ── Abwesenheit ──────────────────────────────────────────────────────────────

@pytest.fixture
def abwesenheit(seite, monkeypatch):  # noqa: F811
    import settings_store

    def oeffnen(erteilt=True, breite=1280, auto=False, lesen=True):
        for k, w in {"ABWESENHEIT_AKTIV": True, "OOO_CALENDAR_AUTO": auto, "OOO_CALENDAR_READ": lesen}.items():
            monkeypatch.setitem(settings_store._data, k, w)
        rechte = [{"name": n, "zweck": "Zweck", "api": "Graph", "erteilt": erteilt}
                  for n in ("MailboxSettings.ReadWrite", "Calendars.Read")]

        def vorher(p):
            p.route("**/api/setup/berechtigungen?*", lambda r: r.fulfill(json={"ok": True, "berechtigungen": rechte}))
            p.route("**/settings", lambda r: r.fulfill(json={"ok": True}))
            p.route("**/api/abwesenheit/uebersicht*", lambda r: r.fulfill(json={"ok": True, "items": [], "gesamt": 0,
                                                                                "abwesend": 0, "ooo_enabled": True}))
        pg = seite("/abwesenheit", breite=breite, vorher=vorher)
        pg.wait_for_function("() => document.querySelectorAll('.ber-liste code').length === 2")
        return pg
    return oeffnen


SELTENES = ("#ooo-cal-read", "#ooo-cal-refresh", "#ooo-append-banner", "#ooo-append-disclaimer", "#ann-x", "#ann-extern")


@pytest.mark.parametrize("breite", [393, 1280])
def test_abwesenheit_grundansicht_drei_schalter(abwesenheit, breite):
    pg = abwesenheit(breite=breite)
    for da in ("#ooo-enabled", "#ooo-cal-auto", "#ooo-append-sig"):
        assert pg.is_visible(da), da
    for weg in SELTENES + ("#ooo-cal-hours", "#abw-rechte"):
        assert not pg.is_visible(weg), weg
    pg.check("#adv-cb-einstellungen")
    for da in SELTENES + ("#ooo-cal-hours", "#abw-rechte .ber-pruefen", "#ooo-dauer-hinweis"):
        assert pg.is_visible(da), f"{da} muss erreichbar bleiben"
    assert pg.evaluate("document.documentElement.scrollWidth") <= breite
    pg.context.close()


@pytest.mark.parametrize("erteilt", [False, None])
def test_fehlende_berechtigung_zeigt_sich_von_selbst(abwesenheit, erteilt):
    """Auch „nicht prüfbar“ gilt nicht als in Ordnung."""
    pg = abwesenheit(erteilt=erteilt)
    pg.wait_for_selector("#abw-rechte", state="visible")
    assert pg.is_visible("#abw-rechte .ber-erteilen") is (erteilt is False)
    pg.context.close()


def test_termindauer_gehoert_zur_automatik(abwesenheit):
    pg = abwesenheit()
    pg.check("#ooo-cal-auto")
    pg.wait_for_selector("#ooo-cal-hours", state="visible")
    assert not pg.is_visible("#ooo-dauer-hinweis")
    pg.uncheck("#ooo-cal-auto")
    pg.wait_for_selector("#ooo-cal-hours", state="hidden")
    pg.context.close()


def test_ohne_kalender_steht_da_warum_die_automatik_gesperrt_ist(abwesenheit):
    pg = abwesenheit(lesen=False)
    assert pg.is_disabled("#ooo-cal-auto") and "Kalender der Postfächer lesen" in pg.inner_text("#ooo-kal-aus-hinweis")
    pg.context.close()


# ── Ankündigung als Satz ─────────────────────────────────────────────────────

def _satz(pg, zahl):
    return pg.evaluate("""s => { const z = document.querySelector(s).closest('[data-ank-satz]'), t = e => e.getBoundingClientRect();
      const text = z.children[0], feld = z.querySelector('input'), wahl = z.querySelector('select');
      return {text: text.textContent, wahl: Array.from(wahl.options).map(o => o.textContent),
              zeile: t(feld).top < t(wahl).bottom && t(wahl).top < t(feld).bottom}; }""", zahl)


def test_umfang_der_ankuendigung_ist_ein_satz(browser, server, abwesenheit):  # noqa: F811
    from test_ui_browser import _self_kontext, _self_seite
    soll = {"text": "Zeige die nächsten", "wahl": ["Abwesenheiten", "Tage"], "zeile": True}
    ctx, pg = _self_seite(browser, server, _self_kontext(
        announce_supported=True, announce={"an": True, "mode": "tage", "x": 7, "privat": True, "extern": False}), 320, [])
    assert pg.is_visible("#ank-x") and _satz(pg, "#ank-x") == soll
    assert pg.input_value("#ank-x") == "7" and pg.input_value("#ank-mode") == "tage"
    assert "Meine nächsten Abwesenheiten in der Antwort nennen" in pg.inner_text("#ank-karte")
    assert not pg.is_visible("#ank-privat") and not pg.is_visible("#ank-extern")
    pg.click("#ank-karte summary")
    assert pg.is_visible("#ank-privat") and pg.is_visible("#ank-extern")
    assert pg.evaluate("document.documentElement.scrollWidth") <= 320
    ctx.close()
    pg = abwesenheit()
    pg.check("#adv-cb-einstellungen")
    assert _satz(pg, "#ann-x") == soll
    pg.evaluate("() => { document.getElementById('ab-modal').style.display = 'flex'; }")
    assert _satz(pg, "#abm-ank-x")["text"] == soll["text"]
    with pg.expect_request(lambda r: r.url.endswith("/settings") and r.method == "POST") as anfrage:
        pg.evaluate("() => { document.getElementById('ab-modal').style.display = 'none'; }")
        pg.select_option("#ann-mode", "tage")
    assert anfrage.value.post_data_json["OOO_ANNOUNCE_MODE"] == "tage"
    pg.context.close()


# ── Postfachliste: Grundansicht, Abweichungen, Bearbeiten ────────────────────

_STD = {"sig": "default", "min": "", "intern": "", "banner": "", "disclaimer": "", "oof": "", "addin": "*"}


def _postfach(name, **mehr):
    return {"email": f"{name}@firma.at", "name": name, "type": "user", "sig": True, "smime": False,
            "verarbeiten": True, "bereit": True, "standard": dict(_STD), "fest": {}, **mehr}


def _spalten(pg):
    return pg.evaluate("() => Array.from(document.querySelectorAll('#mb-tabelle thead th')).filter(t => t.offsetParent)"
                       ".map(t => t.textContent.trim().split(/\\s{2,}|\\n/)[0])")


def test_grundansicht_zeigt_abweichungen_statt_aller_spalten(seite):  # noqa: F811
    from webui.routen import mailboxes as mbroute
    zeilen = [_postfach("ohne"), _postfach("zwei", min_template="", banner_template="Messe"),
              _postfach("fest", banner_template="Messe", fest={"banner": "Vertrieb"})]
    pg = _mb_seite_oeffnen(seite, zeilen)
    assert _spalten(pg)[:2] == ["Status", "Postfach"] and "Banner" not in _spalten(pg) and "Abweichungen" in _spalten(pg)
    abw = pg.evaluate("() => Array.from(document.querySelectorAll('.mb-abw')).map(t => t.textContent)")
    assert abw == ["–", "Antwort-Signatur, Banner", "– (1 ruht)"]
    # Dieselbe Entscheidung wie der Filter „nur Abweichungen“ am Server.
    assert [z["name"] for z in zeilen if mbroute._eigene_wahl(z)] == ["zwei"]
    assert pg.evaluate("() => { const b = document.querySelector('.tabellen-rollbereich'); return b.scrollWidth - b.clientWidth; }") <= 0
    pg.check("#adv-cb-einstellungen")
    assert {"Banner", "Disclaimer", "Outlook Add-In"} <= set(_spalten(pg)) and "Abweichungen" not in _spalten(pg)
    pg.context.close()


@pytest.mark.parametrize("fenster,grund,alle", [(1920, 1280, 1600), (1440, 1280, 1440), (1024, 960, 960)])
def test_seite_ist_in_der_grundansicht_schmaler(seite, fenster, grund, alle):  # noqa: F811
    """Ein Fünftel schmaler, solange die vielen Spalten zu sind; „Abweichungen“ passt dabei auf zwei Zeilen."""
    zeilen = [_postfach("alles", min_template="", intern_template="Kurz", banner_template="Messe", disclaimer_template="Lang",
                        oof_template="Urlaub"), _postfach("ohne")]
    pg = _mb_seite_oeffnen(seite, zeilen, breite=fenster)
    breite = "() => Math.round(document.querySelector('main').getBoundingClientRect().width)"
    rollt = "() => { const b = document.querySelector('.tabellen-rollbereich'); return b.scrollWidth - b.clientWidth; }"
    assert pg.evaluate(breite) == grund and pg.evaluate(rollt) <= 0
    zeilenzahl = pg.evaluate("""() => { const t = document.querySelector('.mb-abw'), r = document.createRange();
      r.selectNodeContents(t); return new Set([...r.getClientRects()].map(x => Math.round(x.top))).size; }""")
    assert zeilenzahl <= (2 if fenster > 1100 else 3), pg.inner_text(".mb-abw >> nth=0")
    pg.check("#adv-cb-einstellungen")
    assert pg.evaluate(breite) == alle
    pg.uncheck("#adv-cb-einstellungen")
    assert pg.evaluate(breite) == grund
    pg.context.close()


def test_bearbeiten_aendert_dieselbe_auswahl_und_speichert_sie(seite):  # noqa: F811
    zeilen = [_postfach("anna"), _postfach("bernd", banner_template="Messe", fest={"banner": "Vertrieb"}), _postfach("clara")]
    gespeichert = []

    def vorbereiten(p):
        from test_ui_browser import _mb_serverantwort
        p.route("**/api/mailboxes?*", _mb_serverantwort(zeilen))
        p.route("**/api/mailboxes/save", lambda r: (gespeichert.append(r.request.post_data_json), r.fulfill(json={"ok": True})))
    pg = seite("/mailboxes", breite=1280, vorher=vorbereiten)
    pg.wait_for_selector("#mb-tbody tr")
    knopf = pg.locator(".mb-bearbeiten button")
    knopf.nth(1).click()
    assert pg.is_visible(".mb-detail .mb-ruht-weg") and pg.is_disabled(".mb-detail .mb-banner")
    assert not pg.is_enabled("#mb-save-btn"), "Aufklappen ist keine Änderung"
    pg.check(".mb-detail .mb-ruht-weg")
    pg.select_option(".mb-detail .mb-min-sig", "default")
    knopf.nth(0).click()                       # schließt das andere, die Änderung bleibt stehen
    assert pg.locator(".mb-detail").count() == 1
    assert pg.inner_text(".mb-abw >> nth=1").startswith("Antwort-Signatur")
    pg.select_option(".mb-detail .mb-intern", "default")
    knopf.nth(1).click()                       # gespeichert wird bei aufgeklapptem Postfach
    pg.click("#mb-save-btn")
    pg.wait_for_function("() => document.getElementById('mb-result').textContent.includes('Gespeichert')")
    neu = {m["email"]: m for m in gespeichert[0]["mailboxes"]}
    assert set(neu) == {"anna@firma.at", "bernd@firma.at"}
    assert neu["anna@firma.at"]["intern_template"] == "default" and neu["anna@firma.at"]["min_template"] == "__standard__"
    assert neu["bernd@firma.at"]["min_template"] == "default"
    assert neu["bernd@firma.at"]["ruhend_verwerfen"] == ["banner_template"]
    knopf.nth(1).click()
    assert pg.locator(".mb-detail").count() == 0
    assert pg.evaluate("() => Array.from(document.querySelectorAll('td.mb-sp-mehr')).every(t => t.querySelector('select'))")
    pg.context.close()


@pytest.mark.parametrize("thema", ["light", "dark"])
@pytest.mark.parametrize("breite", [320, 393])
def test_postfachliste_ragt_auf_dem_telefon_nicht_hinaus(seite, breite, thema):  # noqa: F811
    pg = _mb_seite_oeffnen(seite, [_postfach("sehr.lange.adresse.einer.abteilung", smime=True), _postfach("b")],
                           breite=breite, thema=thema)
    pg.locator(".mb-bearbeiten button").first.click()
    m = pg.evaluate("""() => { const b = document.querySelector('.tabellen-rollbereich'), r = b.getBoundingClientRect();
      const drin = s => { const e = document.querySelector('#mb-tbody ' + s).getBoundingClientRect(); return e.width > 0 && e.right <= r.right + 1; };
      return {rollt: b.scrollWidth - b.clientWidth, seite: document.documentElement.scrollWidth,
              alle: ['.mb-verarb', '.mb-sig', '.mb-smime', '.mb-template', '.mb-abw', '.mb-bearbeiten button', '.mb-detail .mb-banner'].map(drin)}; }""")
    assert m["rollt"] <= 1 and m["seite"] <= breite and all(m["alle"]), m
    pg.click("#mb-haken-info-knopf")
    assert "bis zu 3 Stunden" in pg.inner_text("#mb-haken-info")
    pg.context.close()


def test_5000_postfaecher_bleiben_fluessig(seite):  # noqa: F811
    zeilen = [_postfach(f"p{i:04d}", banner_template="Messe" if i % 3 else None) for i in range(5000)]
    pg = _mb_seite_oeffnen(seite, zeilen)
    pg.select_option("#mb-je-seite", "500")
    pg.wait_for_function("() => document.querySelectorAll('#mb-tbody tr').length === 500")
    dauer = pg.evaluate("""() => { const t0 = performance.now(), cb = document.getElementById('adv-cb-einstellungen');
      document.querySelectorAll('.mb-bearbeiten button')[250].click(); document.body.offsetHeight;
      const t1 = performance.now(); cb.click(); document.body.offsetHeight; cb.click(); document.body.offsetHeight;
      return [t1 - t0, performance.now() - t1]; }""")
    assert dauer[0] < 1000 and dauer[1] < 3000, dauer
    pg.context.close()


# ── Aktualisieren ────────────────────────────────────────────────────────────

def test_ein_knopf_aktualisiert_liste_und_status_ohne_eingaben_zu_verlieren(seite):  # noqa: F811
    zeilen = [_postfach("anna"), _postfach("bernd")]
    rufe, halten = [], []

    def vorbereiten(p):
        from test_ui_browser import _mb_serverantwort
        antwort = _mb_serverantwort(zeilen)
        p.route("**/api/mailboxes?*", lambda r: (rufe.append("liste neu" if "refresh=1" in r.request.url else "liste"), antwort(r)))
        p.route("**/api/health/mailboxes", lambda r: (rufe.append("pruefung"), halten.append(r)))
        p.route("**/api/mailboxes/fetch-bookings-urls", lambda r: (rufe.append("buchung"), r.fulfill(json={"ok": True, "urls": {}})))
    pg = seite("/mailboxes", breite=1280, vorher=vorbereiten)
    pg.wait_for_selector("#mb-tbody tr")
    rufe.clear()
    pg.click("#mb-aktualisieren-btn")
    pg.wait_for_function("() => document.getElementById('mb-load-status').textContent.includes('Prüfe')")
    pg.uncheck("#mb-tbody tr:nth-child(1) .mb-sig")       # während die Prüfung läuft
    zeilen[1].update(health_overall="error", health_checks={"dg_member": {"status": "error", "detail": "x"}})
    halten[0].fulfill(json={"ok": True, "results": {}})
    pg.wait_for_function("() => document.getElementById('mb-load-status').textContent.includes('Aktualisiert')")
    assert [r for r in rufe if r != "liste"] == ["liste neu", "pruefung", "buchung"]
    assert not pg.is_checked("#mb-tbody tr:nth-child(1) .mb-sig"), "die Eingabe ist verloren"
    assert "✗" in pg.inner_text("#mb-tbody tr:nth-child(2) .mb-status-zelle")
    pg.context.close()


def test_gescheitertes_laden_steht_da_und_laesst_sich_wiederholen(seite):  # noqa: F811
    pg = seite("/mailboxes", breite=1280, vorher=lambda p: p.route(
        "**/api/mailboxes?*", lambda r: r.fulfill(status=500, json={"detail": "Exchange antwortet nicht"})))
    pg.wait_for_function("() => document.getElementById('mb-load-status').textContent.includes('nicht geladen')")
    assert pg.is_visible("#mb-aktualisieren-btn") and pg.is_enabled("#mb-aktualisieren-btn")
    pg.context.close()


# ── Sammelaktionen: ein Satz, immer mit Vorschau ─────────────────────────────

def test_sammelaktion_fuer_diese_seite_mit_vorschau(seite):  # noqa: F811
    from test_ui_browser import _mb_massen_seite
    anfragen = []
    pg = _mb_massen_seite(seite, {"ok": True, "treffer": 30, "aenderungen": 7, "uebersprungen": {},
                                  "zertifikate": None, "tippschutz": 0}, anfragen)
    assert pg.is_disabled("#mb-massen-vorschau") and not pg.is_visible("#mb-massen-spalte")
    wahl = "() => Array.from(document.getElementById('mb-massen-aktion').options).map(o => o.value)"
    assert "ruhend_verwerfen" not in pg.evaluate(wahl) and not pg.is_visible("#regel-probe-alle-btn")
    pg.select_option("#mb-massen-umfang", "seite")
    pg.select_option("#mb-massen-aktion", "auf_standard")
    pg.click("#mb-massen-vorschau")
    pg.wait_for_selector("#mb-massen-dialog[open]")
    assert pg.inner_text("#mb-massen-titel") == "Auf Vorgabe zurücksetzen: 7 Postfächer"
    assert [a.get("vorschau") for a in anfragen] == [True] and len(anfragen[0]["adressen"]) == 30
    pg.click("#mb-massen-ok")
    pg.wait_for_function("() => document.getElementById('mb-massen-status').textContent.includes('geändert')")
    assert len(anfragen) == 2 and anfragen[1]["adressen"] == anfragen[0]["adressen"]
    pg.check("#adv-cb-einstellungen")
    assert "ruhend_verwerfen" in pg.evaluate(wahl) and pg.is_visible("#regel-probe-alle-btn")
    pg.context.close()


def test_sprung_auf_ruhende_wahl_zeigt_filter_und_aktion(seite):  # noqa: F811
    pg = seite("/mailboxes#ruhend", breite=1280)
    assert pg.is_visible("#mb-ruhend-filter") and pg.is_checked("#mb-ruhend-filter")
    assert not pg.is_checked("#adv-cb-einstellungen")
    assert pg.locator("#mb-massen-aktion option[value=ruhend_verwerfen]").count() == 1
    pg.context.close()


# ── Karten unter der Liste ───────────────────────────────────────────────────

def test_gruppenkarte_immer_da_vorlagenwahl_erst_erweitert(seite, monkeypatch):  # noqa: F811
    import settings_store
    monkeypatch.setitem(settings_store._data, "INTERNAL_GROUPS", {})
    monkeypatch.setitem(settings_store._data, "CUSTOM_POLICIES", [])
    monkeypatch.setitem(settings_store._data, "SELF_SERVICE_ENABLED", False)
    pg = seite("/mailboxes", breite=1280)
    pg.wait_for_load_state("networkidle")
    assert pg.is_visible("#vorgaben") and pg.is_visible("#selbstbedienung")
    assert pg.is_visible("#gruppen-karte"), "„andere Signatur für ein Team“ ist ein Grundfall"
    assert not pg.is_visible("#self-tpl-block")
    assert "Gilt für" not in pg.inner_text("#vorgaben")
    pg.check("#adv-cb-einstellungen")
    assert pg.is_visible("#self-tpl-block")
    pg.context.close()


@pytest.mark.parametrize("ohne_addin", [False, True])
def test_interne_signatur_sagt_an_der_auswahl_wenn_nur_das_addin_sie_setzt(seite, monkeypatch, ohne_addin):  # noqa: F811
    import settings_store
    monkeypatch.setitem(settings_store._data, "SIGN_INTERNAL_ONLY_MAIL", False)
    monkeypatch.setitem(settings_store._data, "INTERN_OHNE_ADDIN", ohne_addin)
    pg = seite("/mailboxes", breite=1280)
    pg.wait_for_load_state("networkidle")
    assert not pg.is_visible("#intern-hinweis-vorgabe"), "ohne gewählte interne Signatur kein Hinweis"
    pg.evaluate("""() => { const s = document.getElementById('policy-intern-tpl');
      s.add(new Option('Intern_kurz', 'Intern_kurz')); s.value = 'Intern_kurz'; s.dispatchEvent(new Event('change', {bubbles: true})); }""")
    assert pg.is_visible("#intern-hinweis-vorgabe") is (not ohne_addin)
    if not ohne_addin:
        pg.click("#intern-hinweis-vorgabe a")
        pg.wait_for_url("**/settings/signature*")
        pg.wait_for_function("() => document.getElementById('intern-ohne-addin').offsetParent !== null")
    pg.context.close()


def test_links_im_app_paket_stehen_beim_app_paket(seite, monkeypatch):  # noqa: F811
    import settings_store
    for k, w in {"CLIENT_ID": "x", "TENANT_DOMAIN": "firma.example", "ADDIN_ENABLED": True, "TEAMS_APP_AKTIV": True,
                 "PUBLIC_HOSTNAME": "gateway.firma.at"}.items():
        monkeypatch.setitem(settings_store._data, k, w)
    pg = seite("/setup#self-datenschutz-url", breite=1280)
    assert pg.is_visible("#self-datenschutz-url") and pg.is_visible("#self-nutzung-url")
    assert pg.evaluate("() => !!document.getElementById('self-datenschutz-url').closest('#addin-teams')")
    pg.context.close()


# ── Statusfenster ────────────────────────────────────────────────────────────

def _status(pg, **checks):
    pg.evaluate("c => showHealthModal({email: 'max@firma.at', type: 'user', verarbeiten: true, health_checks: c})",
                {k: {"status": s, "detail": d} for k, (s, d) in checks.items()})


def test_statusfenster_erst_ein_satz_dann_nur_auffaelliges(seite):  # noqa: F811
    pg = seite("/mailboxes", breite=393)
    _status(pg, exo_mailbox=("ok", "da"), imap_permission=("skip", "REINJECT_MODE != graph_plus"))
    assert pg.inner_text("#health-satz") == "Alles in Ordnung"
    assert pg.locator(".gesundheit-zeile:visible").count() == 0
    _status(pg, exo_mailbox=("ok", "da"), dg_member=("error", "Nicht in Distribution Group"),
            smime_cert=("warn", "Läuft in 12 Tagen ab"), imap_permission=("skip", "REINJECT_MODE != graph_plus"),
            neu=("unbekannt", "neuer Zustand"))
    satz = pg.inner_text("#health-satz")
    assert "Verteilerliste" in satz and "S/MIME-Zertifikat" in satz and "neu" in satz
    assert pg.locator(".gesundheit-zeile:visible").count() == 3
    pg.click("#health-alle summary")
    assert pg.is_visible("#regel-probe-btn") and pg.is_visible("#bk-fetch-btn-modal")
    text = pg.inner_text("#health-modal-body")
    assert "Für diesen Versandweg nicht nötig" in text and "Buchungsseite" in text
    for kuerzel in ("REINJECT_MODE", "DG-Mitglied", "Distribution Group", "Bookings"):
        assert kuerzel not in text, kuerzel
    _status(pg, exo_mailbox=("ok", "da"))                 # neu gezeichnet: bleibt aufgeklappt
    assert pg.is_visible("#regel-probe-btn")
    _status(pg)
    assert "Noch nicht geprüft" in pg.inner_text("#health-satz")
    pg.context.close()
