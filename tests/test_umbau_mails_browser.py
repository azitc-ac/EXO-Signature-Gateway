"""Protokolle → Mails, Übersicht, Meldungen, technisches Protokoll und Anmeldung im Browser."""
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest

import mail_audit
import settings_store
from test_ui_browser import browser, seite, server  # noqa: F401
from webui import deps


@pytest.fixture(autouse=True)
def eigene_daten(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a, **kw: True if k == "SETUP_COMPLETE" else echt(k, *a, **kw))
    monkeypatch.setattr(mail_audit, "DB_PATH", tmp_path / "mail_audit.db")
    mail_audit.init_db()


def _mails(anzahl, aktion="signed", an="kunde@beispiel.example", abstand_min=0.05):
    jetzt = datetime.now(timezone.utc)
    with mail_audit._conn() as c:
        for i in range(anzahl):
            c.execute("INSERT INTO mail_log (ts, sender, recipients, subject, action, processing_ms) VALUES (?,?,?,?,?,5)",
                      ((jetzt - timedelta(minutes=i * abstand_min)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "max.mustermann@firma.at", json.dumps([an]), f"Betreff {i}", aktion))


def _geladen(pg):
    pg.wait_for_function("() => document.getElementById('mail-zeilen').children.length > 0")


# ── Mails ────────────────────────────────────────────────────────────────────

def test_mails_suchen_und_nachladen(seite):  # noqa: F811
    _mails(130)
    _mails(2, an="erika.muster@beispiel.example")
    pg = seite("/mails", breite=1280)
    _geladen(pg)
    zeilen = pg.locator("#mail-zeilen tr")
    assert zeilen.count() == 100 and pg.inner_text("#mail-anzahl") == "100 von 132 Mails"
    pg.route("**/api/audit/suche*", lambda r: r.abort())          # gescheitertes Nachladen: Liste bleibt, Meldung am Knopf
    pg.click("#mail-mehr")
    pg.wait_for_function("() => document.getElementById('mail-mehr-meldung').textContent.includes('nicht laden')")
    assert zeilen.count() == 100
    pg.unroute("**/api/audit/suche*")
    pg.click("#mail-mehr")
    pg.wait_for_function("() => document.getElementById('mail-zeilen').children.length === 132")
    assert pg.inner_text("#mail-mehr-meldung") == ""
    assert pg.is_hidden("#mail-mehr") and pg.inner_text("#mail-anzahl") == "132 Mails"
    pg.click("#mail-text")
    pg.fill("#mail-text", "erika")
    pg.press("#mail-text", "Enter")
    pg.wait_for_function("() => document.getElementById('mail-zeilen').children.length === 2")
    assert pg.inner_text("#mail-anzahl") == "2 Treffer"
    assert "erika" not in pg.url, "das Suchwort bliebe im Verlauf des Browsers stehen"
    pg.fill("#mail-text", "gibtesnicht")
    pg.click("#mail-suchen")
    pg.wait_for_function("() => document.getElementById('mail-zeilen').innerText.includes('Keine Mail gefunden')")
    pg.context.close()


def test_mails_nennen_wie_weit_gesucht_wurde(seite, monkeypatch):  # noqa: F811
    _mails(3, an="erika.muster@beispiel.example", abstand_min=60 * 24)
    monkeypatch.setattr(mail_audit, "SUCHE_BUDGET_S", -1)
    pg = seite("/mails", breite=1280)
    pg.click("#mail-text")
    pg.fill("#mail-text", "erika")
    pg.click("#mail-suchen")
    pg.wait_for_function("() => document.getElementById('mail-anzahl').innerText.includes('durchsucht zurück bis')")
    for _ in range(5):
        if pg.is_hidden("#mail-mehr"):
            break
        pg.click("#mail-mehr")
        pg.wait_for_function("() => !document.getElementById('mail-mehr').disabled")
    assert pg.locator("#mail-zeilen tr").count() == 3
    pg.context.close()


@pytest.mark.parametrize("adresse,erwartet", [
    ("?tag=2026-02&ergebnis=@fehler", {"von": "2026-02-01", "bis": "2026-02-28", "ergebnis": "@fehler"}),
    ("?tag=2025", {"von": "2025-01-01", "bis": "2025-12-31"}),
    ("?tag=2026-01-02&stunde=09", {"tag": "2026-01-02", "stunde": "9"}),
    ("?von=2026-01-02&bis=2026-01-04", {"von": "2026-01-02", "bis": "2026-01-04"}),
    ("?zeitraum=alle", {}),
])
def test_adresse_stellt_den_filter_ein(seite, adresse, erwartet):  # noqa: F811
    anfragen = []

    def vorher(pg):
        pg.route("**/api/audit/suche*", lambda r: (anfragen.append(r.request.url), r.fulfill(
            json={"events": [], "gesamt": 0, "weiter": "", "durchsucht_ab": ""})))
    pg = seite("/mails" + adresse, breite=1280, vorher=vorher)
    _geladen(pg)
    assert {k: v[0] for k, v in parse_qs(urlparse(anfragen[-1]).query).items()} == erwartet
    pg.reload(wait_until="domcontentloaded")                     # die Seite merkt sich den Filter in der Adresse
    _geladen(pg)
    assert {k: v[0] for k, v in parse_qs(urlparse(anfragen[-1]).query).items()} == erwartet
    if "stunde" in erwartet:
        assert "Nur 9 bis 10 Uhr" in pg.inner_text("#mail-stunde")
        pg.click("text=Ganzen Tag zeigen")
        pg.wait_for_function("() => document.getElementById('mail-stunde').hidden")
        assert "stunde" not in anfragen[-1]
    pg.context.close()


# ── Übersicht ────────────────────────────────────────────────────────────────

def test_technische_kacheln_sind_zugeklappt_und_zahlen_fuehren_zu_den_mails(seite):  # noqa: F811
    _mails(4)
    pg = seite("/", breite=1280)
    pg.wait_for_function("() => document.getElementById('platz-wert').textContent !== '…'")
    assert pg.is_visible("#wartende-mails") and pg.inner_text("#wartend-wert") == "0"
    assert "frei" in pg.inner_text("#platz-wert") and "von" in pg.inner_text("#platz-text")
    assert not pg.is_visible("#sysGrid") and not pg.is_visible("#poolStatusBlock")
    pg.click("#technik summary")
    assert pg.is_visible("#sysGrid") and pg.is_visible("#poolStatusBlock")
    beschriftungen = pg.locator("#sysGrid .sys-label").all_inner_texts()
    assert len(beschriftungen) >= 5 and not [b for b in beschriftungen if "DISK" in b.upper()]
    pg.click("text=Mail-Peak heute")
    pg.wait_for_url("**/mails?**stunde=*")
    pg.context.close()


def test_fenster_schliesst_mit_escape(seite):  # noqa: F811
    pg = seite("/", breite=1280)
    pg.evaluate("() => { openMailHourlyModal(); }")
    assert pg.is_visible("#mailHourlyModal")
    pg.keyboard.press("Escape")
    assert not pg.is_visible("#mailHourlyModal")
    pg.context.close()


# ── Meldungen ────────────────────────────────────────────────────────────────

def _stoerungen(monkeypatch, anzahl):
    g = deps.templates.env.globals
    if anzahl > 0:
        monkeypatch.setitem(g, "wartung_gemeldet", lambda: {"aktiv": True, "zurueck": 3})
    if anzahl > 1:
        monkeypatch.setitem(g, "zustellfehler_stand", lambda: {"wiederholt": 0, "aufgegeben": 2})
    if anzahl > 2:
        monkeypatch.setitem(g, "scheduler_steht", lambda: 20)
    if anzahl > 3:
        monkeypatch.setitem(g, "lernmodus_rest_min", lambda: 5)


GESUND = lambda pg: pg.route("**/health", lambda r: r.fulfill(json={"smtp_listener": True}))  # noqa: E731


@pytest.mark.parametrize("breite", [393, 1280])
def test_ab_drei_meldungen_klappt_der_rest_zu(seite, monkeypatch, breite):  # noqa: F811
    _stoerungen(monkeypatch, 4)
    pg = seite("/mails", breite=breite, vorher=GESUND)
    assert pg.is_visible("#wartung-banner") and pg.is_visible("#warteschlange-banner")
    assert not pg.is_visible("#scheduler-banner") and not pg.is_visible("#lernmodus-banner")
    assert pg.inner_text("#meldungen-mehr").startswith("2 weitere Meldungen")
    if breite == 393:
        assert pg.locator("main").bounding_box()["y"] < 400
    pg.click("#meldungen-mehr")
    assert pg.is_visible("#scheduler-banner") and pg.is_visible("#lernmodus-banner")
    pg.evaluate("() => betriebsbaenderAuffrischen()")            # minütliche Auffrischung klappt nicht wieder zu
    assert pg.is_visible("#lernmodus-banner")
    pg.context.close()


def test_zwei_meldungen_bleiben_beide_stehen(seite, monkeypatch):  # noqa: F811
    _stoerungen(monkeypatch, 2)
    pg = seite("/mails", breite=1280, vorher=GESUND)
    assert pg.is_visible("#wartung-banner") and pg.is_visible("#warteschlange-banner")
    assert pg.is_hidden("#meldungen-mehr")
    # Eine dritte kommt im Hintergrund dazu: Sie wird gezählt, nicht verschluckt.
    _stoerungen(monkeypatch, 3)
    pg.evaluate("() => betriebsbaenderAuffrischen()")
    assert pg.inner_text("#meldungen-mehr").startswith("1 weitere Meldung ")
    pg.context.close()


# ── Technisches Protokoll ────────────────────────────────────────────────────

def test_live_schalter_zeigt_seinen_zustand(seite):  # noqa: F811
    pg = seite("/log", breite=1280)
    knopf = pg.locator("#connStatus")
    pg.wait_for_function("() => document.getElementById('connStatus').textContent === '● Live'")
    knopf.click()
    assert knopf.inner_text() == "Angehalten" and knopf.get_attribute("aria-pressed") == "false"
    knopf.click()
    pg.wait_for_function("() => document.getElementById('connStatus').textContent === '● Live'")
    assert not pg.is_visible("#btnVerbose")
    pg.click("#log-mehr summary")
    for name in ("DEBUG zeigen", "Umbrechen", "Anzeige leeren"):
        assert pg.locator("#log-mehr button", has_text=name).is_visible(), name
    pg.context.close()


def test_schnellsuche_auf_deutsch_und_felder_mit_beschriftung_in_einer_zeile(seite):  # noqa: F811
    pg = seite("/log", breite=393)
    gesucht = []
    pg.route("**/api/logs/search*", lambda r: (gesucht.append(parse_qs(urlparse(r.request.url).query)["q"][0]),
                                               r.fulfill(json={"results": [], "count": 0})))
    pg.evaluate("() => { document.getElementById('qs-details').open = true; }")
    for name, begriff in (("Fehler", "ERROR"), ("Warnungen", "WARNING"), ("Signatur angehängt", "signed"),
                          ("Verschlüsselung", "crypt"), ("Zertifikate", "acme")):
        pg.locator("#qs-details").get_by_role("button", name=name, exact=True).click()
        pg.wait_for_timeout(100)
        assert gesucht[-1] == begriff
    for beschriftung, feld in (("searchFrom", "#searchFrom"), ("searchTo", "#searchTo")):
        a, b = pg.locator(f"label[for={beschriftung}]").bounding_box(), pg.locator(feld).bounding_box()
        assert abs((a["y"] + a["height"] / 2) - (b["y"] + b["height"] / 2)) < 12, (a, b)
    pg.context.close()


# ── Anmeldung ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("breite", [393, 1280])
def test_anmeldeseite_ohne_menue_zustand_und_konto(browser, server, monkeypatch, breite):  # noqa: F811
    import sso
    monkeypatch.setattr(sso, "sso_configured", lambda: False)
    ctx = browser.new_context(viewport={"width": breite, "height": 850})
    pg = ctx.new_page()
    fehler = []
    pg.on("pageerror", lambda e: fehler.append(str(e)))
    pg.goto(f"{server}/auth/login", wait_until="domcontentloaded")
    pg.wait_for_timeout(500)
    for wahl in ("#nav-toggle", "#nav-online", "#user-badge", "#nav-links a"):
        assert not pg.locator(wahl).first.is_visible(), wahl
    assert pg.is_visible("#local-pw") and not fehler, fehler
    ctx.close()


def test_einzelheiten_je_mail_mit_grund_und_sprung_ins_protokoll(seite):  # noqa: F811
    _mails(2, aktion="durchgereicht")
    with mail_audit._conn() as c:
        c.execute("UPDATE mail_log SET error=?, message_id=?, size_bytes=4096 WHERE subject='Betreff 0'",
                  ("Absenderadresse war im Gateway nicht aktiviert <b>x</b>", "<m1+a@firma.example>"))
    pg = seite("/mails", breite=1280)
    _geladen(pg)
    grund = pg.locator("#mail-zeilen .mail-grund")
    assert grund.count() == 1 and grund.get_attribute("data-art") == "neutral", "ein Grund ist kein Fehler, also nicht rot"
    pg.locator("#mail-zeilen .mail-auf").first.click()
    d = pg.locator("#mail-zeilen tr.mail-details")
    text = d.inner_text()
    for teil in ("unverändert weitergegeben", "nicht aktiviert <b>x</b>", "4 KB", "<m1+a@firma.example>"):
        assert teil in text, (teil, text)
    ziel = d.locator("a").get_attribute("href")
    assert "?" not in ziel and ziel.startswith("/log#suche="), "die Kennung gehört nicht in die Adresse, die der Server sieht"
    pg.locator("#mail-zeilen .mail-auf").first.click()
    assert d.count() == 0
    pg.locator("#mail-zeilen .mail-auf").first.click()
    d.locator("a").click()
    pg.wait_for_url("**/log")
    assert pg.input_value("#searchInput") == "<m1+a@firma.example>"
    pg.wait_for_function("() => /Treffer/.test(document.getElementById('searchStats').textContent)")
    pg.context.close()


@pytest.mark.parametrize("breite", [1280, 393])
def test_einzelheiten_nennen_das_zertifikat(seite, breite):  # noqa: F811
    """Zeilen ohne Angabe (älter als die Funktion) zeigen nichts davon."""
    z = {"adresse": "max@firma.at", "bis": "2028-12-27", "serie": "1A2B3C4D5E6F", "aussteller": "Muster-CA <b>", "schluessel": "Gateway"}
    mail_audit.log_event(sender="max@firma.at", recipients=["a@b.example"], subject="Alt", message_id="<0@x>", action="smime_signed")
    mail_audit.log_event(sender="max@firma.at", recipients=["a@b.example"], subject="Neu", message_id="<1@x>", action="smime_signiert_verschluesselt",
                         smime=[{**z, "art": "signiert"}, {**z, "art": "verschluesselt", "adresse": "a@b.example", "schluessel": ""},
                                {"weitere": 3}])
    pg = seite("/mails", breite=breite)
    pg.wait_for_function("() => document.querySelectorAll('#mail-zeilen .mail-auf').length === 2")
    for name, da in (("Neu", True), ("Alt", False)):
        pg.locator("#mail-zeilen tr", has_text=name).locator(".mail-auf").click()
        text = pg.locator(".mail-details", has_text=name).inner_text()
        assert ("Signiert mit" in text) is da and "Ereignis" in text
        if da:
            assert "Zertifikat von max@firma.at, gültig bis 27.12.2028" in text and "Seriennummer 1A2B3C4D5E6F" in text
            assert "Schlüssel: Gateway" in text and "Muster-CA <b>" in text
            assert "a@b.example, Zertifikat gültig bis 27.12.2028" in text and "und 3 weitere" in text
    assert pg.evaluate("document.documentElement.scrollWidth") <= breite
