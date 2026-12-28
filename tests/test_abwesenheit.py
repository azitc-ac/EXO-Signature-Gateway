"""Zentrale Abwesenheitsnotiz: Zeitraum, Platzhalter, Idempotenz.

Die tragende Invariante ist die IDEMPOTENZ: ein zweiter Poll ohne echte Änderung
darf NICHT erneut PATCHen — sonst setzt Exchange seine „einmal je Absender"-Dedup
zurück und der Empfänger bekommt bei jedem Lauf eine weitere Auto-Antwort. Der
Test schlägt fehl, wenn man diese Prüfung zurückbaut.

Der echte Graph-Zugriff ist an den Nahtstellen gemockt — die Tests laufen
ohne Tenant und ohne die Berechtigung MailboxSettings.ReadWrite.
"""
from __future__ import annotations

import asyncio

import pytest

import abwesenheit
import config
import graph_client
import settings_store
import signature_engine
from graph_client import UserData


def _run(coro):
    return asyncio.run(coro)


# ── Zeitraum ──────────────────────────────────────────────────────────────────

@pytest.fixture
def utc(monkeypatch):
    """Anzeige-Zeitzone UTC, damit „00:00 UTC" auch lokal 00:00 ist."""
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: "UTC" if k == "LOG_TIMEZONE" else echt(k, d))


def test_zeitraum_scheduled(utc):
    """Ende 00:00 ist das Ende des Vortags (Graph/Outlook: Ende exklusiv)."""
    s = {"status": "scheduled",
         "scheduledStartDateTime": {"dateTime": "2026-10-01T00:00:00.0000000", "timeZone": "UTC"},
         "scheduledEndDateTime": {"dateTime": "2026-10-10T00:00:00.0000000", "timeZone": "UTC"}}
    assert abwesenheit.zeitraum_text(s) == "vom 01.10.2026 bis 09.10.2026"
    z = abwesenheit.zeitraum(s)
    assert (z.en, z.ab, z.bis) == ("from 01.10.2026 to 09.10.2026", "01.10.2026", "09.10.2026")


def test_zeitraum_unbefristet_leer():
    assert abwesenheit.zeitraum_text({"status": "alwaysEnabled"}) == ""


def test_zeitraum_eintaegig_wird_geglaettet(utc):
    """Start und Ende am selben Tag → „am X", und weil der Tag nicht ganz
    gemeint ist, mit Uhrzeit (sonst liest, wer um 21:00 schreibt, „am 30.09.
    abwesend", obwohl die Abwesenheit um 20:00 endete)."""
    s = {"status": "scheduled",
         "scheduledStartDateTime": {"dateTime": "2026-09-30T11:30:00.0000000", "timeZone": "UTC"},
         "scheduledEndDateTime": {"dateTime": "2026-09-30T20:00:00.0000000", "timeZone": "UTC"}}
    assert abwesenheit.zeitraum_text(s) == "am 30.09.2026 von 11:30 bis 20:00 Uhr"
    assert abwesenheit.zeitraum(s).en == "on 30.09.2026 from 11:30 to 20:00"


def test_fenster_texte_eintaegig(utc):
    s = {"dateTime": "2026-09-30T11:30:00", "timeZone": "UTC"}
    e = {"dateTime": "2026-09-30T20:00:00", "timeZone": "UTC"}
    z = abwesenheit._fenster_texte(s, e)
    assert z.de == "am 30.09.2026 von 11:30 bis 20:00 Uhr"
    assert z.ab == "30.09.2026" and z.bis == "30.09.2026"


# ── Platzhalter ───────────────────────────────────────────────────────────────

def test_render_ersetzt_name_und_zeitraum(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "Firma.html").write_text("<p>{name} ist weg {zeitraum}.</p>", encoding="utf-8")
    (tmp_path / "Firma.txt").write_text("{name} ist weg {zeitraum}.", encoding="utf-8")
    signature_engine._reload_env()
    html, txt = abwesenheit.render_oof(
        UserData(displayName="Erika", custom={}), "Firma", "vom 01.10.2026 bis 10.10.2026")
    assert "Erika" in html and "vom 01.10.2026 bis 10.10.2026" in html
    assert "{name}" not in html and "{zeitraum}" not in html
    assert txt == "Erika ist weg vom 01.10.2026 bis 10.10.2026."


def test_render_platzhalter_als_jinja(tmp_path, monkeypatch):
    """Vereinheitlichte Syntax: {{ zeitraum }} / {{ name }} funktionieren wie
    Template-Variablen (nicht nur die {..}-Kurzform)."""
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "J.html").write_text("<p>{{ name }} ist weg {{ zeitraum }}</p>", encoding="utf-8")
    (tmp_path / "J.txt").write_text("{{ name }} ist weg {{ zeitraum }}", encoding="utf-8")
    signature_engine._reload_env()
    html, txt = abwesenheit.render_oof(
        UserData(displayName="Erika", custom={}), "J", "am 30.09.2026")
    assert "Erika ist weg am 30.09.2026" in html
    assert txt == "Erika ist weg am 30.09.2026"


def test_nachricht_als_absatz_entfernt_tabelle():
    """Einspaltige Baukasten-Tabelle → <p>-Absatz (Outlook kollabiert sonst die
    breitenlose Zelle auf 24pt). Inline-Links bleiben erhalten."""
    html = ('<table cellpadding="0" cellspacing="0" border="0" '
            'style="font-family:Calibri;font-size:11pt;color:#1f2937;border-collapse:collapse">\n'
            '  <tr><td style="padding:0">Ich bin weg. Kontakt: '
            '<a href="mailto:x@y.example">x@y.example</a>.</td></tr>\n</table>')
    out = abwesenheit._nachricht_als_absatz(html)
    assert "<table" not in out and "<td" not in out
    assert out.startswith("<p ")
    assert '<a href="mailto:x@y.example">x@y.example</a>' in out      # Inline-Auszeichnung bleibt
    assert "font-family:Calibri" in out and "font-size:11pt" in out


def test_nachricht_als_absatz_laesst_verschachteltes_unveraendert():
    """Zwei/verschachtelte Tabellen: konservativ unverändert lassen (nicht zerlegen)."""
    html = ('<table style="x"><tr><td>A</td></tr></table>'
            '<table style="y"><tr><td>B</td></tr></table>')
    assert abwesenheit._nachricht_als_absatz(html) == html


def test_render_oof_erzeugt_absatz_statt_tabelle(tmp_path, monkeypatch):
    """End-to-End: eine Baukasten-Tabellen-Vorlage wird als Absatz gerendert."""
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "T.html").write_text(
        '<table cellpadding="0" cellspacing="0" border="0" '
        'style="font-family:Calibri;font-size:11pt;color:#1f2937;border-collapse:collapse">\n'
        '  <tr><td style="padding:0">Ich bin {{ zeitraum }} nicht da.</td></tr>\n</table>',
        encoding="utf-8")
    (tmp_path / "T.txt").write_text("Ich bin {{ zeitraum }} nicht da.", encoding="utf-8")
    signature_engine._reload_env()
    html, _ = abwesenheit.render_oof(
        UserData(displayName="Erika", custom={}), "T", "am 30.09.2026")
    assert "<table" not in html and "<td" not in html
    assert "Ich bin am 30.09.2026 nicht da." in html


def test_period_en_varianten():
    assert abwesenheit._period_en("01.10.2026", "05.10.2026") == "from 01.10.2026 to 05.10.2026"
    assert abwesenheit._period_en("01.10.2026", "01.10.2026") == "on 01.10.2026"   # Ein-Tages
    assert abwesenheit._period_en("", "05.10.2026") == "until 05.10.2026"
    assert abwesenheit._period_en("01.10.2026", "") == "from 01.10.2026"
    assert abwesenheit._period_en("", "") == ""


def test_render_oof_namensraum(tmp_path, monkeypatch):
    """Neuer oof-Namensraum: {{ oof.name }} / {{ oof.zeitraum }} / {{ oof.period }}."""
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "N.html").write_text(
        "<p>{{ oof.name }} — {{ oof.zeitraum }} / {{ oof.period }} "
        "({{ oof.abwesend_ab }}–{{ oof.abwesend_bis }})</p>", encoding="utf-8")
    (tmp_path / "N.txt").write_text("{{ oof.name }} {{ oof.period }}", encoding="utf-8")
    signature_engine._reload_env()
    html, txt = abwesenheit.render_oof(
        UserData(displayName="Erika", custom={}),
        "N", "vom 01.10.2026 bis 05.10.2026", "01.10.2026", "05.10.2026")
    assert "Erika" in html and "vom 01.10.2026 bis 05.10.2026" in html
    assert "from 01.10.2026 to 05.10.2026" in html      # oof.period (Englisch)
    assert "01.10.2026–05.10.2026" in html              # ab/bis
    assert txt == "Erika from 01.10.2026 to 05.10.2026"


def test_render_oof_kurzform_mit_praefix(tmp_path, monkeypatch):
    """Kurzform mit Präfix: {oof.zeitraum} / {oof.period} werden ersetzt."""
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "K.html").write_text("<p>{oof.zeitraum} · {oof.period}</p>", encoding="utf-8")
    (tmp_path / "K.txt").write_text("x", encoding="utf-8")
    signature_engine._reload_env()
    html, _ = abwesenheit.render_oof(
        UserData(displayName="E", custom={}), "K",
        "am 01.10.2026", "01.10.2026", "01.10.2026")
    assert "am 01.10.2026 · on 01.10.2026" in html
    assert "{oof." not in html


def test_render_haengt_anhang_an(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "K.html").write_text("<p>OOF</p>", encoding="utf-8")
    (tmp_path / "K.txt").write_text("OOF", encoding="utf-8")
    signature_engine._reload_env()
    html, txt = abwesenheit.render_oof(
        UserData(displayName="E", custom={}), "K", "", anhang_html="<p>SIG</p>", anhang_txt="SIG")
    assert html == "<p>OOF</p><p>SIG</p>"
    assert txt == "OOF\nSIG"


def test_oof_anhang_signatur_und_banner(monkeypatch):
    """_oof_anhang hängt nur an, was per Schalter aktiviert ist."""
    store = {"OOO_APPEND_SIGNATURE": True, "OOO_APPEND_BANNER": True,
             "TEMPLATE_POLICIES": {"sig": "Sig", "banner": "Ban"},
             "CUSTOM_POLICIES": [], "INTERNAL_GROUPS": {}}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: store.get(k, d))
    def fake_render(u, template_name=None, extra=None):
        return (f"<sig:{template_name}>", f"sig:{template_name}")
    monkeypatch.setattr(signature_engine, "render", fake_render)
    h, t = abwesenheit._oof_anhang(UserData(custom={}), "a@x.example", {}, {"sig": True})
    assert "<sig:Sig>" in h and "<sig:Ban>" in h
    assert "Disc" not in h          # ohne OOO_APPEND_DISCLAIMER kein Disclaimer


def test_oof_anhang_disclaimer_nach_banner(monkeypatch):
    """OOO_APPEND_DISCLAIMER hängt den zugewiesenen Disclaimer an — nach dem
    Banner, wie im Mailweg; auch allein, ohne Signatur und Banner."""
    store = {"OOO_APPEND_SIGNATURE": True, "OOO_APPEND_BANNER": True, "OOO_APPEND_DISCLAIMER": True,
             "TEMPLATE_POLICIES": {"sig": "Sig", "banner": "Ban", "disclaimer": "Disc"},
             "CUSTOM_POLICIES": [], "INTERNAL_GROUPS": {}}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(signature_engine, "render",
                        lambda u, template_name=None, extra=None: (f"<{template_name}>", template_name))
    h, t = abwesenheit._oof_anhang(UserData(custom={}), "a@x.example", {}, {"sig": True})
    assert h == "<Sig><Ban><Disc>"
    assert t == "Sig\nBan\nDisc"
    store.update(OOO_APPEND_SIGNATURE=False, OOO_APPEND_BANNER=False)
    h, t = abwesenheit._oof_anhang(UserData(custom={}), "a@x.example", {}, {"sig": True})
    assert h == "<Disc>"


def test_oof_anhang_aus_wenn_schalter_aus(monkeypatch):
    store = {"OOO_APPEND_SIGNATURE": False, "OOO_APPEND_BANNER": False,
             "TEMPLATE_POLICIES": {"sig": "Sig"}, "CUSTOM_POLICIES": [], "INTERNAL_GROUPS": {}}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: store.get(k, d))
    h, t = abwesenheit._oof_anhang(UserData(custom={}), "a@x.example", {}, {"sig": True})
    assert h == "" and t == ""


def test_render_ersetzt_start_und_ende(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "Firma.html").write_text("<p>ab {abwesend_ab}, zurück am {abwesend_bis}</p>", encoding="utf-8")
    (tmp_path / "Firma.txt").write_text("ab {abwesend_ab}, zurück am {abwesend_bis}", encoding="utf-8")
    signature_engine._reload_env()
    html, txt = abwesenheit.render_oof(
        UserData(displayName="E", custom={}), "Firma", "", ab="10.09.2026", bis="25.09.2026")
    assert "ab 10.09.2026, zurück am 25.09.2026" in html
    assert txt == "ab 10.09.2026, zurück am 25.09.2026"


def test_start_ende_text():
    s = {"status": "scheduled",
         "scheduledStartDateTime": {"dateTime": "2026-09-10T00:00:00.0000000", "timeZone": "UTC"},
         "scheduledEndDateTime": {"dateTime": "2026-09-25T00:00:00.0000000", "timeZone": "UTC"}}
    assert abwesenheit.start_ende_text(s) == ("10.09.2026", "25.09.2026")
    assert abwesenheit.start_ende_text({"status": "alwaysEnabled"}) == ("", "")


# ── Vorlagenauswahl ───────────────────────────────────────────────────────────

def test_oof_vorlage_aus_policy(monkeypatch):
    store = {"TEMPLATE_POLICIES": {"oof": "Firma"}, "CUSTOM_POLICIES": [], "INTERNAL_GROUPS": {}}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: store.get(k, d))
    assert abwesenheit.oof_vorlage_fuer("a@x.example", {}, {"use_policy": True}) == "Firma"


def test_oof_folgt_dem_standard_auch_bei_use_policy_false(monkeypatch):
    """Seit v1.9.113 ist die Abwesenheit eine Nutzerwahl, unabhängig von
    use_policy: Ohne eigenes Feld gilt der Standard — auch bei use_policy=false."""
    store = {"TEMPLATE_POLICIES": {"oof": "Firma"}, "CUSTOM_POLICIES": [], "INTERNAL_GROUPS": {}}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: store.get(k, d))
    assert abwesenheit.oof_vorlage_fuer("a@x.example", {}, {"use_policy": False}) == "Firma"


def test_oof_ausdruecklich_keine(monkeypatch):
    """Ein leeres Feld ist eine Wahl („keine"), kein Rückfall auf den Standard."""
    store = {"TEMPLATE_POLICIES": {"oof": "Firma"}, "CUSTOM_POLICIES": [], "INTERNAL_GROUPS": {}}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: store.get(k, d))
    assert abwesenheit.oof_vorlage_fuer("a@x.example", {}, {"oof_template": ""}) == ""


def test_oof_vorlage_per_postfach_bei_use_policy_false(monkeypatch):
    """use_policy=false → Postfach-eigenes oof_template gilt (wie template/banner_template);
    die globale Richtlinie wird NICHT aufgezwungen."""
    store = {"TEMPLATE_POLICIES": {"oof": "Firma"}, "CUSTOM_POLICIES": [], "INTERNAL_GROUPS": {}}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: store.get(k, d))
    cfg = {"use_policy": False, "oof_template": "Eigene"}
    assert abwesenheit.oof_vorlage_fuer("a@x.example", {}, cfg) == "Eigene"


# ── Ein Postfach normalisieren (gemockte Nahtstellen) ─────────────────────────

def _mock_seams(monkeypatch, setting, calls, canonical):
    async def fake_get(upn, token):
        return "ok", dict(setting)

    async def fake_patch(upn, token, s, html, html_extern=None, status=None, start=None, ende=None):
        calls["patch"] += 1
        setting["internalReplyMessage"] = canonical["internalReplyMessage"]
        setting["externalReplyMessage"] = canonical["externalReplyMessage"]
        return canonical

    async def fake_user(upn):
        return UserData(displayName="E", custom={})

    monkeypatch.setattr(abwesenheit, "_get_setting", fake_get)
    monkeypatch.setattr(abwesenheit, "_patch_setting", fake_patch)
    monkeypatch.setattr(graph_client, "get_user", fake_user)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "Firma")
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, extra=None: ("<p>OOF</p>", "OOF"))
    monkeypatch.setattr(abwesenheit, "_state_speichern", lambda st: None)


def test_idempotenz_zweiter_lauf_patcht_nicht(monkeypatch):
    setting = {"status": "alwaysEnabled", "internalReplyMessage": "ALT", "externalReplyMessage": "ALT"}
    calls = {"patch": 0}
    canonical = {"internalReplyMessage": "<p>OOF</p>", "externalReplyMessage": "<p>OOF</p>"}
    _mock_seams(monkeypatch, setting, calls, canonical)

    state: dict = {}
    r1 = _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "TOK", state))
    assert r1 == abwesenheit.GESETZT
    assert calls["patch"] == 1

    # Zweiter Lauf: aktueller Text == zuletzt gesetzter (kanonisch) → kein PATCH.
    r2 = _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "TOK", state))
    assert r2 == abwesenheit.UNVERAENDERT
    assert calls["patch"] == 1  # NICHT erneut gepatcht — DIE Idempotenz-Invariante


def test_nutzer_hat_text_geaendert_wird_neu_gesetzt(monkeypatch):
    setting = {"status": "alwaysEnabled", "internalReplyMessage": "ALT", "externalReplyMessage": "ALT"}
    calls = {"patch": 0}
    canonical = {"internalReplyMessage": "<p>OOF</p>", "externalReplyMessage": "<p>OOF</p>"}
    _mock_seams(monkeypatch, setting, calls, canonical)

    state = {"a@x.example": {"intern": "<p>ANDERS</p>", "extern": "<p>ANDERS</p>"}}
    r = _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "TOK", state))
    assert r == abwesenheit.GESETZT
    assert calls["patch"] == 1


def test_vorlagenaenderung_propagiert_trotz_gleichem_exchange_text(monkeypatch):
    """Ändert sich UNSER Render (Vorlage/Signatur/Variable), muss neu gesetzt
    werden — auch wenn Exchange noch exakt den zuletzt gesetzten Text trägt.
    Schlägt fehl, wenn nur „Exchange == zuletzt-gesetzt" verglichen wird."""
    # Exchange trägt den ALTEN Text; state kennt ihn als kanonisch UND als render.
    setting = {"status": "alwaysEnabled",
               "internalReplyMessage": "<p>ALT</p>", "externalReplyMessage": "<p>ALT</p>"}
    calls = {"patch": 0}
    canonical = {"internalReplyMessage": "<p>NEU</p>", "externalReplyMessage": "<p>NEU</p>"}
    _mock_seams(monkeypatch, setting, calls, canonical)
    # signature_engine.render liefert jetzt den NEUEN Text (Vorlage wurde geändert):
    monkeypatch.setattr(signature_engine, "render",
                        lambda u, template_name=None, extra=None: ("<p>NEU</p>", "NEU"))
    state = {"a@x.example": {"intern": "<p>ALT</p>", "extern": "<p>ALT</p>", "render": "<p>ALT</p>"}}
    r = _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "TOK", state))
    assert r == abwesenheit.GESETZT
    assert calls["patch"] == 1                       # neu gesetzt, obwohl Exchange==ALT==kanonisch
    assert abwesenheit._gemerkt(state["a@x.example"], "render") == abwesenheit._marke("<p>NEU</p>")  # neuer Render gemerkt
    assert "render" not in state["a@x.example"]              # nur die Kennung, nicht der Text


def test_disabled_bekommt_trotzdem_den_text(monkeypatch):
    """Auch bei AUSgeschalteter Abwesenheit wird der Firmentext hinterlegt (damit
    er beim Einschalten schon dasteht) — Status bleibt disabled, nichts wird
    versendet."""
    setting = {"status": "disabled", "internalReplyMessage": "", "externalReplyMessage": ""}
    calls = {"patch": 0}
    canonical = {"internalReplyMessage": "<p>OOF</p>", "externalReplyMessage": "<p>OOF</p>"}
    _mock_seams(monkeypatch, setting, calls, canonical)

    state: dict = {}
    r = _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "TOK", state))
    assert r == abwesenheit.GESETZT
    assert calls["patch"] == 1                       # Text wurde gesetzt
    assert "a@x.example" in state                          # und gemerkt (Idempotenz)


def test_fenster_texte(utc):
    s = {"dateTime": "2026-10-01T00:00:00", "timeZone": "UTC"}
    e = {"dateTime": "2026-10-10T00:00:00", "timeZone": "UTC"}
    z = abwesenheit._fenster_texte(s, e)
    assert z.de == "vom 01.10.2026 bis 09.10.2026" and z.ab == "01.10.2026" and z.bis == "09.10.2026"


def test_kalender_auto_aktiviert_bei_disabled(monkeypatch):
    """Ist die Abwesenheit AUS und liegt ein qualifizierender Kalendertermin vor,
    schaltet die Automatik die native Abwesenheit für dessen Fenster ein — und
    respektiert danach ein manuelles Wieder-Ausschalten (kein erneutes Aktivieren
    für dasselbe Fenster)."""
    setting = {"status": "disabled", "internalReplyMessage": "", "externalReplyMessage": ""}
    patch_calls: list = []

    async def fake_get(upn, token):
        return "ok", dict(setting)

    async def fake_patch(upn, token, s, html, html_extern=None, status=None, start=None, ende=None):
        patch_calls.append({"status": status, "start": start, "ende": ende})
        return {"internalReplyMessage": html, "externalReplyMessage": html}

    async def fake_user(upn):
        return UserData(displayName="E", custom={})

    async def fake_events(upn, token):
        return [{"start": {"dateTime": "2026-10-01T00:00:00", "timeZone": "UTC"},
                 "end": {"dateTime": "2026-10-10T00:00:00", "timeZone": "UTC"}, "privat": False}]

    monkeypatch.setattr(abwesenheit, "_get_setting", fake_get)
    monkeypatch.setattr(abwesenheit, "_patch_setting", fake_patch)
    monkeypatch.setattr(graph_client, "get_user", fake_user)
    monkeypatch.setattr(abwesenheit, "_kalender_oof_events", fake_events)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "Firma")
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, extra=None: ("<p>OOF</p>", "OOF"))
    monkeypatch.setattr(abwesenheit, "_state_speichern", lambda st: None)
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {"OOO_CALENDAR_AUTO": True}.get(k, d))

    state: dict = {}
    r = _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "T", state))
    assert r == abwesenheit.GESETZT
    assert patch_calls[0]["status"] == "scheduled"
    assert patch_calls[0]["start"]["dateTime"].startswith("2026-10-01")
    assert state["a@x.example"].get("auto_win")   # Fenster gemerkt

    # Nutzer schaltet von Hand wieder aus (Status bleibt disabled, gleiches Fenster)
    patch_calls.clear()
    _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "T", state))
    assert all(pc["status"] is None for pc in patch_calls), "darf nicht erneut aktivieren"


def test_kalender_auto_aus_lässt_status(monkeypatch):
    """Ist die Automatik AUS, wird der Status nie verändert (nur Text)."""
    setting = {"status": "disabled", "internalReplyMessage": "", "externalReplyMessage": ""}
    patch_calls: list = []

    async def fake_get(upn, token):
        return "ok", dict(setting)

    async def fake_patch(upn, token, s, html, html_extern=None, status=None, start=None, ende=None):
        patch_calls.append(status)
        return {"internalReplyMessage": html, "externalReplyMessage": html}

    async def fake_user(upn):
        return UserData(displayName="E", custom={})
    monkeypatch.setattr(abwesenheit, "_get_setting", fake_get)
    monkeypatch.setattr(abwesenheit, "_patch_setting", fake_patch)
    monkeypatch.setattr(graph_client, "get_user", fake_user)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "Firma")
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, extra=None: ("<p>OOF</p>", "OOF"))
    monkeypatch.setattr(abwesenheit, "_state_speichern", lambda st: None)
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {"OOO_CALENDAR_AUTO": False}.get(k, d))

    _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "T", {}))
    assert patch_calls == [None]   # nur Text, kein Status


def test_403_meldet_kein_zugriff(monkeypatch):
    async def fake_get(upn, token):
        return "kein_zugriff", None
    monkeypatch.setattr(abwesenheit, "_get_setting", fake_get)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "Firma")
    r = _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "T", {}))
    assert r == abwesenheit.KEIN_ZUGRIFF


def test_ohne_vorlage_wird_uebersprungen(monkeypatch):
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "")
    r = _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "T", {}))
    assert r == abwesenheit.KEINE_VORLAGE


# ── Poll-Steuerung ────────────────────────────────────────────────────────────

def test_poll_aus_wenn_deaktiviert(monkeypatch):
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {"OOO_ENABLED": False}.get(k, d))
    r = _run(abwesenheit.poll_alle())
    assert r["aktiv"] is False


def test_poll_persistiert_state_einmal_und_verarbeitet_alle(monkeypatch):
    """Skalierung: State wird GENAU EINMAL persistiert (nicht je Postfach — sonst
    N volle settings.json-Schreibvorgänge pro Poll), und alle Postfächer laufen
    (nebenläufig) durch."""
    speichern = []
    async def fake_get(upn, token):
        return "ok", {"status": "disabled", "internalReplyMessage": "", "externalReplyMessage": ""}
    async def fake_patch(upn, token, setting, html, **kw):
        return {"internalReplyMessage": html, "externalReplyMessage": html}
    async def fake_user(upn):
        return UserData(displayName="E", custom={})
    async def fake_token():
        return "TOK"
    monkeypatch.setattr(abwesenheit, "_aktive_postfaecher",
                        lambda cfg: [("a@x.example", {}), ("b@x.example", {}), ("c@x.example", {})])
    monkeypatch.setattr(abwesenheit, "_get_setting", fake_get)
    monkeypatch.setattr(abwesenheit, "_patch_setting", fake_patch)
    monkeypatch.setattr(graph_client, "get_user", fake_user)
    monkeypatch.setattr(graph_client, "_acquire_token_async", fake_token)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "Firma")
    monkeypatch.setattr(signature_engine, "render",
                        lambda u, template_name=None, extra=None: ("<p>OOF</p>", "OOF"))

    async def ohne_buendel(*_a, **_k):
        return {}
    monkeypatch.setattr(abwesenheit, "_batch_lesen", ohne_buendel)
    monkeypatch.setattr(abwesenheit, "_state_speichern", lambda st, nur=None: speichern.append("einzeln"))
    monkeypatch.setattr(abwesenheit, "_persist_last", lambda s, st=None, v=None: speichern.append(
        sorted(abwesenheit._state_geaendert(st, v))))
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: {"OOO_ENABLED": True, "ABWESENHEIT_AKTIV": True, "MAILBOX_CONFIG": {"x": 1},
                                           "OOO_CALENDAR_AUTO": False}.get(k, d))
    r = _run(abwesenheit.poll_alle())
    assert r["gesamt"] == 3 and r[abwesenheit.GESETZT] == 3
    assert speichern == [["a@x.example", "b@x.example", "c@x.example"]], (
        f"Zustand und Zählung müssen in EINEM Vorgang geschrieben werden, war {speichern}")


def test_poll_persistiert_letzten_lauf(monkeypatch):
    """Die laufende Zahl (Tagesbericht/Übersicht) speist sich aus _OOO_LAST — der
    Poll muss sie schreiben, mit Bezugsgröße (gesamt) und Zeitstempel."""
    store = {"OOO_ENABLED": True, "ABWESENHEIT_AKTIV": True, "MAILBOX_CONFIG": {}}
    captured: dict = {}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: store.get(k, d))
    monkeypatch.setattr(settings_store, "sammelschreiben",
                        lambda zusammenfuehren=None, ersetzen=None, fluechtig=None: captured.update(
                            {**(ersetzen or {}), **(fluechtig or {})}))
    r = _run(abwesenheit.poll_alle())
    assert r["aktiv"] is True and r["gesamt"] == 0
    assert "_OOO_LAST" in captured
    assert captured["_OOO_LAST"]["gesamt"] == 0 and "ts" in captured["_OOO_LAST"]


# ── Per-Postfach-Opt-in + Kalender-Cache ──────────────────────────────────────

def test_kalender_auto_an_per_postfach_uebersteuert_global(monkeypatch):
    """`ooo_calendar` je Postfach schlägt den Tenant-Default OOO_CALENDAR_AUTO;
    fehlt das Feld, gilt der Default. Schlägt fehl, wenn die Rangfolge kippt."""
    def _mit(global_auto):
        monkeypatch.setattr(settings_store, "get",
                            lambda k, d=None: {"OOO_CALENDAR_AUTO": global_auto}.get(k, d))
    _mit(True)
    assert abwesenheit._kalender_auto_an({}) is True            # kein Feld → Default an
    assert abwesenheit._kalender_auto_an({"ooo_calendar": False}) is False  # Postfach aus
    _mit(False)
    assert abwesenheit._kalender_auto_an({}) is False           # kein Feld → Default aus
    assert abwesenheit._kalender_auto_an({"ooo_calendar": True}) is True    # Postfach an


def test_kalender_cache_vermeidet_zweiten_read(monkeypatch):
    """Der zweite Aufruf innerhalb des Refresh-Fensters liest NICHT erneut bei
    Graph — das ist der Skalierungs-Kern. Schlägt fehl, wenn der Cache entfällt."""
    reads = {"n": 0}

    async def fake_events(upn, token):
        reads["n"] += 1
        return [{"start": {"dateTime": "2026-10-01T00:00:00", "timeZone": "UTC"},
                 "end": {"dateTime": "2026-10-10T00:00:00", "timeZone": "UTC"}, "privat": False}]

    monkeypatch.setattr(abwesenheit, "_kalender_oof_events", fake_events)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: {"OOO_CALENDAR_REFRESH_HOURS": 6}.get(k, d))
    state: dict = {}
    f1 = _run(abwesenheit.kalender_fenster("a@x.example", "T", state))
    f2 = _run(abwesenheit.kalender_fenster("a@x.example", "T", state))
    assert f1 and f2 and f1[0]["dateTime"].startswith("2026-10-01")
    assert reads["n"] == 1, "zweiter Aufruf hätte den Cache nutzen müssen"
    assert state["a@x.example"]["kal"]["events"][0]["start"]["dateTime"].startswith("2026-10-01")


def test_kalender_cache_refresh_nach_ablauf(monkeypatch):
    """Ist der gecachte Wert älter als OOO_CALENDAR_REFRESH_HOURS, wird neu gelesen."""
    reads = {"n": 0}

    async def fake_events(upn, token):
        reads["n"] += 1
        return []     # keine Termine

    monkeypatch.setattr(abwesenheit, "_kalender_oof_events", fake_events)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: {"OOO_CALENDAR_REFRESH_HOURS": 6}.get(k, d))
    # Cache mit einem 7h alten Zeitstempel vorbelegen → abgelaufen.
    from datetime import datetime, timezone, timedelta
    alt = (datetime.now(timezone.utc) - timedelta(hours=7)).isoformat()
    state = {"a@x.example": {"kal": {"ts": alt, "events": []}}}
    _run(abwesenheit.kalender_fenster("a@x.example", "T", state))
    assert reads["n"] == 1, "abgelaufener Cache hätte neu lesen müssen"


def test_kalender_cache_force_liest_neu(monkeypatch):
    """force=True (Self-Save) liest neu, auch wenn der Cache frisch ist."""
    reads = {"n": 0}

    async def fake_events(upn, token):
        reads["n"] += 1
        return []

    monkeypatch.setattr(abwesenheit, "_kalender_oof_events", fake_events)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: {"OOO_CALENDAR_REFRESH_HOURS": 6}.get(k, d))
    from datetime import datetime, timezone
    state = {"a@x.example": {"kal": {"ts": datetime.now(timezone.utc).isoformat(), "events": []}}}
    _run(abwesenheit.kalender_fenster("a@x.example", "T", state, force=True))
    assert reads["n"] == 1, "force hätte den frischen Cache umgehen müssen"


def test_kalender_cache_fehler_wird_nicht_gecacht(monkeypatch):
    """Ein echter Lesefehler (Exception) darf den Cache NICHT auf „kein Termin"
    festschreiben — sonst bliebe die Automatik nach einem Netz-Schluckauf für
    Stunden blind. Der Zeitstempel bleibt der alte, der nächste Poll versucht es
    erneut."""
    async def fake_events(upn, token):
        raise RuntimeError("Graph 503")

    monkeypatch.setattr(abwesenheit, "_kalender_oof_events", fake_events)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: {"OOO_CALENDAR_REFRESH_HOURS": 6}.get(k, d))
    from datetime import datetime, timezone, timedelta
    alt = (datetime.now(timezone.utc) - timedelta(hours=7)).isoformat()
    state = {"a@x.example": {"kal": {"ts": alt, "events": []}}}
    r = _run(abwesenheit.kalender_fenster("a@x.example", "T", state))
    assert r is None
    assert state["a@x.example"]["kal"]["ts"] == alt, "Fehler darf den Zeitstempel nicht erneuern"


def test_kal_cache_ueberlebt_state_neubau(monkeypatch):
    """Nach setze_fuer_postfach muss der Kalender-Cache (`kal`) im State erhalten
    bleiben — sonst liefe beim nächsten Poll wieder ein calendarView-Aufruf."""
    setting = {"status": "disabled", "internalReplyMessage": "", "externalReplyMessage": ""}
    reads = {"n": 0}

    async def fake_get(upn, token):
        return "ok", dict(setting)

    async def fake_patch(upn, token, s, html, html_extern=None, status=None, start=None, ende=None):
        return {"internalReplyMessage": html, "externalReplyMessage": html}

    async def fake_user(upn):
        return UserData(displayName="E", custom={})

    async def fake_events(upn, token):
        reads["n"] += 1
        return [{"start": {"dateTime": "2026-10-01T00:00:00", "timeZone": "UTC"},
                 "end": {"dateTime": "2026-10-10T00:00:00", "timeZone": "UTC"}, "privat": False}]

    monkeypatch.setattr(abwesenheit, "_get_setting", fake_get)
    monkeypatch.setattr(abwesenheit, "_patch_setting", fake_patch)
    monkeypatch.setattr(graph_client, "get_user", fake_user)
    monkeypatch.setattr(abwesenheit, "_kalender_oof_events", fake_events)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "Firma")
    monkeypatch.setattr(signature_engine, "render",
                        lambda u, template_name=None, extra=None: ("<p>OOF</p>", "OOF"))
    monkeypatch.setattr(abwesenheit, "_state_speichern", lambda st: None)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: {"OOO_CALENDAR_AUTO": True,
                                           "OOO_CALENDAR_REFRESH_HOURS": 6}.get(k, d))
    state: dict = {}
    _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "T", state))
    assert "kal" in state["a@x.example"], "Kalender-Cache ging beim State-Neubau verloren"
    # Zweiter Lauf: Cache frisch → kein erneuter calendarView-Read.
    _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "T", state))
    assert reads["n"] == 1, "zweiter Poll hätte den Kalender-Cache nutzen müssen"


# ── Ankündigung künftiger Abwesenheiten ───────────────────────────────────────

def _ev(tage_ab_jetzt_start, tage_ab_jetzt_ende, privat=False):
    from datetime import datetime, timezone, timedelta
    jetzt = datetime.now(timezone.utc)
    def iso(d):
        return (jetzt + timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%S")
    return {"start": {"dateTime": iso(tage_ab_jetzt_start), "timeZone": "UTC"},
            "end": {"dateTime": iso(tage_ab_jetzt_ende), "timeZone": "UTC"},
            "privat": privat}


def test_ankuendigung_auswahl_laufende_und_vergangene_raus():
    """Die aktuell laufende Abwesenheit (steht schon im OOF-Text) und vergangene
    Termine werden ausgenommen; nur künftige bleiben."""
    events = [_ev(-10, -5), _ev(-1, 1), _ev(3, 6), _ev(20, 25)]   # vorbei, laufend, 2 künftige
    cfg = {"mode": "anzahl", "x": 10, "privat": True, "extern": False}
    auswahl = abwesenheit._ankuendigung_auswahl(events, cfg)
    assert len(auswahl) == 2
    # der erste künftige Termin beginnt in 3 Tagen
    from datetime import datetime, timezone
    s0 = abwesenheit._dt(auswahl[0]["start"])
    assert s0 > datetime.now(timezone.utc).replace(tzinfo=None)


def test_ankuendigung_auswahl_modus_anzahl_begrenzt():
    events = [_ev(2, 3), _ev(5, 6), _ev(8, 9), _ev(11, 12)]
    cfg = {"mode": "anzahl", "x": 2, "privat": True, "extern": False}
    assert len(abwesenheit._ankuendigung_auswahl(events, cfg)) == 2


def test_ankuendigung_auswahl_modus_tage_begrenzt():
    events = [_ev(2, 3), _ev(5, 6), _ev(40, 41)]
    cfg = {"mode": "tage", "x": 10, "privat": True, "extern": False}
    auswahl = abwesenheit._ankuendigung_auswahl(events, cfg)
    assert len(auswahl) == 2       # der Termin in 40 Tagen fällt aus dem 10-Tage-Fenster


def test_ankuendigung_auswahl_privat_filter():
    events = [_ev(2, 3, privat=True), _ev(5, 6, privat=False)]
    aus = abwesenheit._ankuendigung_auswahl(events, {"mode": "anzahl", "x": 10, "privat": False, "extern": False})
    assert len(aus) == 1           # privater Termin ausgeschlossen
    ein = abwesenheit._ankuendigung_auswahl(events, {"mode": "anzahl", "x": 10, "privat": True, "extern": False})
    assert len(ein) == 2


def test_ankuendigung_formatieren_de_en(utc):
    events = [{"start": {"dateTime": "2026-11-02T00:00:00", "timeZone": "UTC"},
               "end": {"dateTime": "2026-11-06T00:00:00", "timeZone": "UTC"}},
              {"start": {"dateTime": "2026-11-20T00:00:00", "timeZone": "UTC"},
               "end": {"dateTime": "2026-11-20T00:00:00", "timeZone": "UTC"}}]
    de = abwesenheit._ankuendigung_formatieren(events, "de")
    en = abwesenheit._ankuendigung_formatieren(events, "en")
    # Ganztägige Kalendertermine enden um 00:00 des Folgetags (exklusiv): bis 05.11.
    assert de == "Weitere geplante Abwesenheiten: vom 02.11.2026 bis 05.11.2026; am 20.11.2026."
    assert en == "Further planned absences: from 02.11.2026 to 05.11.2026; on 20.11.2026."
    assert abwesenheit._ankuendigung_formatieren([], "de") == ""


def test_vorlage_nutzt_ankuendigung(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "Mit.html").write_text("<p>{{ oof.ankuendigung }}</p>", encoding="utf-8")
    (tmp_path / "Ohne.html").write_text("<p>{{ oof.zeitraum }}</p>", encoding="utf-8")
    assert abwesenheit._vorlage_nutzt_ankuendigung("Mit") is True
    assert abwesenheit._vorlage_nutzt_ankuendigung("Ohne") is False
    assert abwesenheit._vorlage_nutzt_ankuendigung("") is False


def test_braucht_kalender_durch_template_gate(tmp_path, monkeypatch):
    """Auch ohne Kalender-Automatik braucht ein Postfach den Kalender, wenn seine
    Vorlage die Ankündigungs-Variable nutzt — und NUR dann."""
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "Mit.html").write_text("<p>{{ oof.ankuendigung }}</p>", encoding="utf-8")
    (tmp_path / "Ohne.html").write_text("<p>x</p>", encoding="utf-8")
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {"OOO_CALENDAR_AUTO": False}.get(k, d))
    assert abwesenheit._braucht_kalender({}, "Mit") is True
    assert abwesenheit._braucht_kalender({}, "Ohne") is False


def test_render_oof_ankuendigungs_variable(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "A.html").write_text("<p>Weg. {{ oof.ankuendigung }} [{oof.announcement}]</p>", encoding="utf-8")
    (tmp_path / "A.txt").write_text("{{ oof.ankuendigung }}", encoding="utf-8")
    signature_engine._reload_env()
    html, txt = abwesenheit.render_oof(
        UserData(displayName="E", custom={}), "A", "",
        ankuendigung="Bald weg: am 01.12.2026.", announcement="Soon: on 01.12.2026.")
    assert "Bald weg: am 01.12.2026." in html
    assert "[Soon: on 01.12.2026.]" in html        # Kurzform mit Präfix
    assert txt == "Bald weg: am 01.12.2026."


def test_ankuendigung_nur_intern_divergenz(tmp_path, monkeypatch):
    """Standard (oof_announce_extern=false): die Ankündigung erscheint im INTERNEN
    Text, nicht im externen. Schlägt fehl, wenn beide Fassungen gleich gesetzt
    werden."""
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "Firma.html").write_text("<p>Ich bin weg. {{ oof.ankuendigung }}</p>", encoding="utf-8")
    (tmp_path / "Firma.txt").write_text("weg", encoding="utf-8")
    signature_engine._reload_env()

    patched: dict = {}

    async def fake_get(upn, token):
        return "ok", {"status": "alwaysEnabled", "internalReplyMessage": "", "externalReplyMessage": ""}

    async def fake_patch(upn, token, s, html, html_extern=None, status=None, start=None, ende=None):
        patched["intern"] = html
        patched["extern"] = html if html_extern is None else html_extern
        return {"internalReplyMessage": html, "externalReplyMessage": patched["extern"]}

    async def fake_user(upn):
        return UserData(displayName="E", custom={})

    async def fake_events(upn, token):
        return [_ev(3, 6)]

    monkeypatch.setattr(abwesenheit, "_get_setting", fake_get)
    monkeypatch.setattr(abwesenheit, "_patch_setting", fake_patch)
    monkeypatch.setattr(graph_client, "get_user", fake_user)
    monkeypatch.setattr(abwesenheit, "_kalender_oof_events", fake_events)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "Firma")
    monkeypatch.setattr(abwesenheit, "_state_speichern", lambda st: None)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: {"OOO_CALENDAR_AUTO": False,
                                           "OOO_CALENDAR_REFRESH_HOURS": 6,
                                           "OOO_APPEND_SIGNATURE": False,
                                           "OOO_APPEND_BANNER": False}.get(k, d))
    r = _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {}, {}, "T", {}))
    assert r == abwesenheit.GESETZT
    assert "Weitere geplante Abwesenheiten" in patched["intern"]
    assert "Weitere geplante Abwesenheiten" not in patched["extern"]


def test_ankuendigung_auch_extern(tmp_path, monkeypatch):
    """Mit oof_announce_extern=true steht die Ankündigung auch im externen Text."""
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "Firma.html").write_text("<p>weg {{ oof.ankuendigung }}</p>", encoding="utf-8")
    (tmp_path / "Firma.txt").write_text("weg", encoding="utf-8")
    signature_engine._reload_env()
    patched: dict = {}

    async def fake_get(upn, token):
        return "ok", {"status": "alwaysEnabled", "internalReplyMessage": "", "externalReplyMessage": ""}

    async def fake_patch(upn, token, s, html, html_extern=None, status=None, start=None, ende=None):
        patched["extern"] = html if html_extern is None else html_extern
        return {"internalReplyMessage": html, "externalReplyMessage": patched["extern"]}

    async def fake_user(upn):
        return UserData(displayName="E", custom={})

    async def fake_events(upn, token):
        return [_ev(3, 6)]

    monkeypatch.setattr(abwesenheit, "_get_setting", fake_get)
    monkeypatch.setattr(abwesenheit, "_patch_setting", fake_patch)
    monkeypatch.setattr(graph_client, "get_user", fake_user)
    monkeypatch.setattr(abwesenheit, "_kalender_oof_events", fake_events)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "Firma")
    monkeypatch.setattr(abwesenheit, "_state_speichern", lambda st: None)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: {"OOO_CALENDAR_AUTO": False,
                                           "OOO_CALENDAR_REFRESH_HOURS": 6,
                                           "OOO_APPEND_SIGNATURE": False,
                                           "OOO_APPEND_BANNER": False}.get(k, d))
    _run(abwesenheit.setze_fuer_postfach("a@x.example", "a@x.example", {},
                                         {"oof_announce_extern": True}, "T", {}))
    assert "Weitere geplante Abwesenheiten" in patched["extern"]


def test_ankuendigung_einstellungen_rangfolge(monkeypatch):
    """Rangfolge je Feld: Postfach-eigener Wert ÜBER betreiberweiter Vorgabe
    (OOO_ANNOUNCE_*) ÜBER festem Fallback."""
    store = {"OOO_ANNOUNCE_MODE": "tage", "OOO_ANNOUNCE_X": 10,
             "OOO_ANNOUNCE_PRIVAT": False, "OOO_ANNOUNCE_EXTERN": True}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: store.get(k, d))
    # Kein Postfach-Wert → betreiberweite Vorgabe gilt.
    g = abwesenheit._ankuendigung_einstellungen({})
    assert g["mode"] == "tage" and g["x"] == 10 and g["privat"] is False and g["extern"] is True
    # Postfach-Wert übersteuert die Vorgabe feldweise.
    p = abwesenheit._ankuendigung_einstellungen(
        {"oof_announce_mode": "anzahl", "oof_announce_x": 2, "oof_announce_privat": True})
    assert p["mode"] == "anzahl" and p["x"] == 2 and p["privat"] is True
    assert p["extern"] is True        # nicht gesetzt → weiter die Vorgabe


def test_abwesend_jetzt():
    """`alwaysEnabled` = immer abwesend; `scheduled` nur im Fenster; `disabled` nie."""
    from datetime import datetime, timezone, timedelta
    assert abwesenheit._abwesend_jetzt({"status": "alwaysEnabled"}) is True
    assert abwesenheit._abwesend_jetzt({"status": "disabled"}) is False
    now = datetime.now(timezone.utc)
    def z(d):
        return {"dateTime": (now + timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%S"), "timeZone": "UTC"}
    laufend = {"status": "scheduled", "scheduledStartDateTime": z(-1), "scheduledEndDateTime": z(1)}
    kuenftig = {"status": "scheduled", "scheduledStartDateTime": z(3), "scheduledEndDateTime": z(6)}
    assert abwesenheit._abwesend_jetzt(laufend) is True
    assert abwesenheit._abwesend_jetzt(kuenftig) is False


def test_status_uebersicht_cached_und_zaehlt_abwesende(monkeypatch):
    """Scan liest je Postfach den Status, zählt die gerade Abwesenden — und bedient
    sich beim zweiten Aufruf aus dem Cache (kein erneuter Graph-Lauf)."""
    reads = {"n": 0}
    store = {}

    async def fake_token():
        return "TOK"

    async def fake_get(upn, token):
        reads["n"] += 1
        st = "alwaysEnabled" if upn == "a@x.example" else "disabled"
        return "ok", {"status": st, "internalReplyMessage": "", "externalReplyMessage": ""}

    monkeypatch.setattr(abwesenheit, "_aktive_postfaecher",
                        lambda cfg: [("a@x.example", {}), ("b@x.example", {})])
    monkeypatch.setattr(graph_client, "_acquire_token_async", fake_token)
    monkeypatch.setattr(abwesenheit, "_get_setting", fake_get)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: store.get(k, {"MAILBOX_CONFIG": {"x": 1}}.get(k, d)))
    monkeypatch.setattr(settings_store, "force_update", lambda patch: store.update(patch))

    r1 = _run(abwesenheit.status_uebersicht())
    assert r1["gesamt"] == 2 and r1["abwesend"] == 1
    assert reads["n"] == 2
    # Zweiter Aufruf innerhalb der TTL → Cache, kein weiterer Read.
    r2 = _run(abwesenheit.status_uebersicht())
    assert r2["abwesend"] == 1 and reads["n"] == 2, "zweiter Aufruf hätte den Cache nutzen müssen"
    # force umgeht den Cache.
    _run(abwesenheit.status_uebersicht(force=True))
    assert reads["n"] == 4


def test_ankuendigung_an_false_unterdrueckt_und_spart_read(tmp_path, monkeypatch):
    """`oof_announce=false` schaltet die Ankündigung ab — und dann wird der Kalender
    gar nicht erst gelesen (kein Graph-Aufruf). Default (Feld fehlt) = an."""
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "Mit.html").write_text("<p>{{ oof.ankuendigung }}</p>", encoding="utf-8")
    called = {"n": 0}

    async def fake_events(upn, token):
        called["n"] += 1
        return [_ev(3, 6)]

    monkeypatch.setattr(abwesenheit, "_kalender_oof_events", fake_events)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: {"OOO_CALENDAR_REFRESH_HOURS": 6}.get(k, d))
    de, en = _run(abwesenheit.ankuendigung_fuer_render("a@x.example", "T", "Mit",
                                                       {"oof_announce": False}, {}))
    assert de == "" and en == "" and called["n"] == 0, "aus → leer UND kein Kalender-Read"
    de2, _ = _run(abwesenheit.ankuendigung_fuer_render("a@x.example", "T", "Mit", {}, {}))
    assert "Weitere geplante Abwesenheiten" in de2        # Default an


def test_aktive_postfaecher_email_und_guid(monkeypatch):
    cfg = {
        "a@x.example": {"sig": True},                                   # klassisch, aktiv
        "b@x.example": {"sig": False, "smime": False},                 # inaktiv
        "guid-1": {"primary": "c@x.example", "smime": True},           # GUID-Anker, aktiv
        "guid-2": {"primary": "", "sig": True},                   # kein UPN → raus
    }
    out = dict(abwesenheit._aktive_postfaecher(cfg))
    assert "a@x.example" in out and "c@x.example" in out
    assert "b@x.example" not in out


# ── Signatur/Banner unter der Abwesenheit: EIN Ort für alle Schreibwege ──────
# Poll, Self-Service (/self) und Admin-Dashboard berechnen den Anhang über
# denselben Weg. Setzte ein Weg den Text ohne Signatur, fände der Poll ihn
# abweichend und schriebe ihn neu — jedes Neuschreiben setzt Exchanges
# „einmal je Absender" zurück.

def _anhang_umgebung(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "K.html").write_text("<p>OOF</p>", encoding="utf-8")
    (tmp_path / "K.txt").write_text("OOF", encoding="utf-8")
    signature_engine._reload_env()
    store = {"OOO_APPEND_SIGNATURE": True, "OOO_APPEND_BANNER": True,
             "TEMPLATE_POLICIES": {"sig": "Sig", "banner": "Ban"},
             "CUSTOM_POLICIES": [], "INTERNAL_GROUPS": {}, "MAILBOX_CONFIG": {}}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: store.get(k, d))
    echt = signature_engine.render

    def render(u, template_name=None, extra=None):
        if template_name in ("Sig", "Ban"):
            return (f"<p>{template_name}</p>", template_name)
        return echt(u, template_name=template_name, extra=extra)
    monkeypatch.setattr(signature_engine, "render", render)


def test_render_intern_extern_haengt_signatur_und_banner_selbst_an(tmp_path, monkeypatch):
    import asyncio
    _anhang_umgebung(tmp_path, monkeypatch)
    html, extern = asyncio.run(abwesenheit.render_intern_extern(
        UserData(displayName="E", custom={}), "a@x.example", "", "K", {"sig": True}, {}, ""))
    assert html == "<p>OOF</p><p>Sig</p><p>Ban</p>" and extern == html


def test_render_intern_extern_ohne_anhang_nur_fuer_vorschau(tmp_path, monkeypatch):
    import asyncio
    _anhang_umgebung(tmp_path, monkeypatch)
    html, _ = asyncio.run(abwesenheit.render_intern_extern(
        UserData(displayName="E", custom={}), "a@x.example", "", "K", {"sig": True}, {}, "",
        mit_anhang=False))
    assert html == "<p>OOF</p>"


def test_nur_die_vorschau_schaltet_den_anhang_ab():
    """Alle Aufrufer, die bei Exchange SCHREIBEN, lassen den Anhang an; nur die
    /self-Vorschau (die Signatur und Banner selbst darunter setzt) schaltet ab."""
    import ast
    from pathlib import Path
    app = Path(__file__).resolve().parent.parent / "app"
    funde = []                      # (Datei, umschließende Funktion)
    for f in app.rglob("*.py"):
        baum = ast.parse(f.read_text(encoding="utf-8"))
        for fn in ast.walk(baum):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for knoten in ast.walk(fn):
                if isinstance(knoten, ast.Call) and any(
                        k.arg == "mit_anhang" and isinstance(k.value, ast.Constant)
                        and k.value.value is False for k in knoten.keywords):
                    funde.append((f.name, fn.name))
    assert sorted(set(funde)) == [("selfservice.py", "self_preview")], funde
    # Die Vorgaben selbst: Wer ohne Schlüsselwort aufruft (Self-Save, Admin,
    # Poll), bekommt den Anhang.
    import inspect
    from webui.routen import selfservice
    for fn in (abwesenheit.render_intern_extern, selfservice._render_oof_fuer):
        assert inspect.signature(fn).parameters["mit_anhang"].default is True, fn


# ── Zeitraum mit Uhrzeit ─────────────────────────────────────────────────────

@pytest.mark.parametrize("ein, de, en", [
    # Halber Tag: nicht nur „am 11.10.2026", sondern mit Uhrzeit
    (("2026-10-11T01:30", "2026-10-11T12:00"),
     "am 11.10.2026 von 01:30 bis 12:00 Uhr", "on 11.10.2026 from 01:30 to 12:00"),
    (("2026-10-11T13:00", "2026-10-11T23:59:59"),
     "am 11.10.2026 ab 13:00 Uhr", "on 11.10.2026 from 13:00"),
    (("2026-10-11T00:00", "2026-10-11T12:00"),
     "am 11.10.2026 bis 12:00 Uhr", "on 11.10.2026 until 12:00"),
    (("2026-10-10T14:00", "2026-10-13T09:00"),
     "vom 10.10.2026, 14:00 Uhr bis 13.10.2026, 09:00 Uhr",
     "from 10.10.2026, 14:00 to 13.10.2026, 09:00"),
    (("2026-10-10T14:00", "2026-10-13T00:00"),
     "vom 10.10.2026, 14:00 Uhr bis 12.10.2026", "from 10.10.2026, 14:00 to 12.10.2026"),
    # ganztägig wie aus /self (synth_setting: 00:00 bis 23:59:59)
    (("2026-10-10T00:00", "2026-10-12T23:59:59"),
     "vom 10.10.2026 bis 12.10.2026", "from 10.10.2026 to 12.10.2026"),
])
def test_zeitraum_mit_uhrzeit(utc, ein, de, en):
    s = {"status": "scheduled",
         "scheduledStartDateTime": {"dateTime": ein[0], "timeZone": "UTC"},
         "scheduledEndDateTime": {"dateTime": ein[1], "timeZone": "UTC"}}
    z = abwesenheit.zeitraum(s)
    assert (z.de, z.en) == (de, en)


def test_synth_setting_ganztaegig_ohne_uhrzeit(utc):
    """Die /self-Eingabe „ganztägig" ergibt einen Text ohne Uhrzeit."""
    z = abwesenheit.zeitraum(abwesenheit.synth_setting("scheduled", "2026-10-11", "2026-10-11"))
    assert z.de == "am 11.10.2026"
    z = abwesenheit.zeitraum(abwesenheit.synth_setting("scheduled", "2026-10-11", "2026-10-11",
                                                       "01:30", "12:00"))
    assert z.de == "am 11.10.2026 von 01:30 bis 12:00 Uhr"


def test_englischer_zeitraum_mit_uhrzeit_landet_im_text(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "K.html").write_text("<p>{{ oof.zeitraum }} | {{ oof.period }}</p>", encoding="utf-8")
    (tmp_path / "K.txt").write_text("x", encoding="utf-8")
    signature_engine._reload_env()
    html, _ = abwesenheit.render_oof(UserData(displayName="E", custom={}), "K",
                                     "am 11.10.2026 von 01:30 bis 12:00 Uhr",
                                     "11.10.2026", "11.10.2026",
                                     period="on 11.10.2026 from 01:30 to 12:00")
    assert "am 11.10.2026 von 01:30 bis 12:00 Uhr | on 11.10.2026 from 01:30 to 12:00" in html


def test_jeder_schreibende_aufrufer_gibt_period_mit():
    """Ohne `period` fiele {{ oof.period }} auf die reine Datumsfassung zurück —
    deutsch mit Uhrzeit, englisch ohne. Jeder Aufruf von render_intern_extern
    (und render_oof außer der Vorlagen-Vorschau) muss sie mitgeben."""
    import ast
    from pathlib import Path
    app = Path(__file__).resolve().parent.parent / "app"
    ohne = []
    for f in app.rglob("*.py"):
        for k in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if not isinstance(k, ast.Call):
                continue
            name = getattr(k.func, "attr", None) or getattr(k.func, "id", None)
            if name in ("render_intern_extern", "render_oof") and not any(
                    kw.arg == "period" for kw in k.keywords):
                ohne.append((f.name, name, k.lineno))
    # Erlaubt: die Vorlagen-Vorschau (feste Beispieldaten ohne Uhrzeit, zwei Stellen)
    assert {(f, n) for f, n, _ in ohne} == {("vorlagen.py", "render_oof")}, ohne


# ── Ganztägige Termine und die oben genannte Abwesenheit ──────────────────────
# Zu vermeiden: „Ich bin vom 19.10.2026 bis 21.10.2026 abwesend … Weitere
# geplante Abwesenheiten: vom 19.10.2026, 02:00 Uhr bis 22.10.2026, 02:00 Uhr."
# Zwei Fehler: dieselbe Abwesenheit zweimal, und ein ganztägiger Termin mit 02:00.

def _graph_kalender(monkeypatch, termine):
    """httpx-Ersatz für calendarView, liefert `termine` wie Graph (Prefer UTC)."""
    import httpx
    gesehen = {}

    class _Antwort:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"value": termine}

    class _Client:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, url, headers=None, timeout=None):
            gesehen["url"] = url
            return _Antwort()
    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    return gesehen


def _berlin(monkeypatch):
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {
        "LOG_TIMEZONE": "Europe/Berlin", "OOO_CALENDAR_MIN_HOURS": 8}.get(k, d))


def _graph_termin(start, ende, ganztaegig):
    return {"showAs": "oof", "isAllDay": ganztaegig, "sensitivity": "normal",
            "start": {"dateTime": start + ".0000000", "timeZone": "UTC"},
            "end": {"dateTime": ende + ".0000000", "timeZone": "UTC"}}


def test_ganztaegiger_termin_ohne_uhrzeit(monkeypatch):
    _berlin(monkeypatch)
    gesehen = _graph_kalender(monkeypatch, [
        _graph_termin("2026-10-19T00:00:00", "2026-10-22T00:00:00", True)])
    ev = _run(abwesenheit._kalender_oof_events("a@x.example", "T"))[0]
    assert "isAllDay" in gesehen["url"], "ohne isAllDay im $select ist der Fall nicht erkennbar"
    z = abwesenheit._fenster_texte(ev["start"], ev["end"])
    assert z.de == "vom 19.10.2026 bis 21.10.2026"
    # Lokale Mitternacht als UTC-Zeitpunkt (MESZ = UTC+2) — auch für die Automatik.
    assert ev["start"] == {"dateTime": "2026-10-18T22:00:00.0000000", "timeZone": "UTC"}


def test_termin_mit_uhrzeit_bleibt_wie_er_ist(monkeypatch):
    """Gegenprobe: Nur ganztägige Termine werden verschoben."""
    _berlin(monkeypatch)
    _graph_kalender(monkeypatch, [
        _graph_termin("2026-10-19T06:00:00", "2026-10-19T16:00:00", False)])
    ev = _run(abwesenheit._kalender_oof_events("a@x.example", "T"))[0]
    assert abwesenheit._fenster_texte(ev["start"], ev["end"]).de == \
        "am 19.10.2026 von 08:00 bis 18:00 Uhr"


def test_alter_kalender_cache_wird_neu_gelesen(monkeypatch):
    """Vor der Korrektur gecachte Termine tragen noch 00:00 UTC — sie dürfen
    nicht bis zum nächsten Refresh (Stunden) weiter verwendet werden."""
    from datetime import datetime, timezone
    reads = {"n": 0}

    async def fake_events(upn, token):
        reads["n"] += 1
        return []
    monkeypatch.setattr(abwesenheit, "_kalender_oof_events", fake_events)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: {"OOO_CALENDAR_REFRESH_HOURS": 6}.get(k, d))
    frisch = datetime.now(timezone.utc).isoformat()
    state = {"a@x.example": {"kal": {"ts": frisch, "events": []}}}           # ohne Stand
    _run(abwesenheit.kalender_events("a@x.example", "T", state))
    assert reads["n"] == 1
    _run(abwesenheit.kalender_events("a@x.example", "T", state))             # jetzt mit Stand
    assert reads["n"] == 1


def _lokal_ev(tag_ab, tag_bis_exklusiv):
    """Ganztägiger Termin, wie er nach der Korrektur im Cache steht."""
    return {"start": abwesenheit.als_utc(tag_ab, "00:00:00"),
            "end": abwesenheit.als_utc(tag_bis_exklusiv, "00:00:00"), "privat": False}


@pytest.mark.parametrize("oben, erwartet", [
    ((2, 4), [16]),          # Text oben nennt genau diesen Termin
    ((3, 3), [16]),          # Überschneidung reicht
    (None, [2, 16]),         # unbefristet: oben steht kein Zeitraum
    ((5, 6), [2, 16]),       # Folgetag: eine andere Abwesenheit
])
def test_oben_genannte_abwesenheit_nicht_noch_einmal(monkeypatch, oben, erwartet):
    """Ganztägige Termine in X Tagen (bis X+2, also drei Tage) und in 16 Tagen;
    `oben`/`erwartet` in Tagen ab heute."""
    _berlin(monkeypatch)
    from datetime import datetime, timedelta, timezone
    heute = datetime.now(timezone.utc).date()

    def tag(n):
        return heute + timedelta(days=n)

    def tt(n):
        return f"{tag(n):%d.%m.%Y}"
    events = [_lokal_ev(f"{tag(2)}", f"{tag(5)}"), _lokal_ev(f"{tag(16)}", f"{tag(17)}")]
    cfg = {"mode": "anzahl", "x": 10, "privat": True, "extern": False}
    auswahl = abwesenheit._ankuendigung_auswahl(
        events, cfg, (tt(oben[0]), tt(oben[1])) if oben else ("", ""))
    assert [abwesenheit._fenster_texte(e["start"], e["end"]).ab for e in auswahl] == \
        [tt(n) for n in erwartet]


def test_render_gibt_den_oberen_zeitraum_an_die_ankuendigung(monkeypatch):
    """Der gemeinsame Weg (Poll, Self-Service, Admin) reicht ab/bis durch."""
    gesehen = {}

    async def ank(upn, token, template, cfg, state, oben=("", "")):
        gesehen["oben"] = oben
        return "", ""
    monkeypatch.setattr(abwesenheit, "ankuendigung_fuer_render", ank)
    monkeypatch.setattr(abwesenheit, "render_oof", lambda *a, **k: ("<p>x</p>", "x"))
    _run(abwesenheit.render_intern_extern(
        UserData(displayName="E", custom={}), "a@x.example", "T", "K", {}, {},
        "vom 19.10.2026 bis 21.10.2026", "19.10.2026", "21.10.2026", mit_anhang=False))
    assert gesehen["oben"] == ("19.10.2026", "21.10.2026")


# ── Laufzeit und Drosselung des Abgleichs (laufende Zahl mit Bezugsgröße) ─────────────────────────

def _poll_mit_fake(monkeypatch, antworten, letzte):
    """poll_alle mit drei Postfächern; `antworten` bestimmt, was `_get_setting` meldet."""
    async def fake_get(upn, token):
        antworten(upn)
        return "ok", {"status": "disabled", "internalReplyMessage": "", "externalReplyMessage": ""}
    async def fake_patch(upn, token, setting, html, **kw):
        return {"internalReplyMessage": html, "externalReplyMessage": html}
    async def fake_user(upn):
        return UserData(displayName="E", custom={})
    async def fake_token():
        return "TOK"
    monkeypatch.setattr(abwesenheit, "_aktive_postfaecher",
                        lambda cfg: [("a@x.example", {}), ("b@x.example", {}), ("c@x.example", {})])
    monkeypatch.setattr(abwesenheit, "_get_setting", fake_get)
    monkeypatch.setattr(abwesenheit, "_patch_setting", fake_patch)
    monkeypatch.setattr(graph_client, "get_user", fake_user)
    monkeypatch.setattr(graph_client, "_acquire_token_async", fake_token)
    monkeypatch.setattr(abwesenheit, "oof_vorlage_fuer", lambda *a: "Firma")
    monkeypatch.setattr(signature_engine, "render",
                        lambda u, template_name=None, extra=None: ("<p>OOF</p>", "OOF"))
    monkeypatch.setattr(abwesenheit, "_state_speichern", lambda st: None)
    monkeypatch.setattr(abwesenheit, "_persist_last", lambda s, *a: letzte.update(s))

    async def ohne_buendel(*_a, **_k):
        return {}                                        # nichts vorab gelesen, wie bei einem gescheiterten Bündel
    monkeypatch.setattr(abwesenheit, "_batch_lesen", ohne_buendel)
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: {"OOO_ENABLED": True, "ABWESENHEIT_AKTIV": True, "MAILBOX_CONFIG": {"x": 1},
                                           "OOO_CALENDAR_AUTO": False}.get(k, d))


def test_poll_meldet_dauer_und_drosselung(monkeypatch):
    letzte = {}

    def antworten(upn):
        if upn.startswith("b"):
            abwesenheit._drosselung["n"] += 1            # so zählt _get_setting eine 429
    _poll_mit_fake(monkeypatch, antworten, letzte)
    abwesenheit._drosselung["n"] = 99                    # Altwert aus einem früheren Lauf
    r = _run(abwesenheit.poll_alle())
    assert r["drosselung"] == 1, "Zähler muss je Lauf neu beginnen"
    assert r["gesamt"] == 3 and r["dauer_s"] >= 0 and letzte["drosselung"] == 1 and "dauer_s" in letzte


def test_get_setting_zaehlt_429(monkeypatch):
    import httpx

    class _Antwort:
        status_code = 429
        text = ""

        def raise_for_status(self):
            raise httpx.HTTPStatusError("429", request=None, response=self)

        def json(self):
            return {}

    class _Client:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, *a, **kw): return _Antwort()
    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    monkeypatch.setattr(abwesenheit, "_ueber_ews", lambda upn: False)
    abwesenheit._drosselung["n"] = 0
    monkeypatch.setattr(abwesenheit, "_PAUSE_STANDARD_S", 0.01)
    abwesenheit._pause_bis["t"] = 0.0
    status, setting = _run(abwesenheit._get_setting("a@x.example", "TOK"))
    assert status == "fehler" and setting is None
    assert abwesenheit._drosselung["n"] == abwesenheit._WIEDERHOLUNGEN + 1, "jede 429-Antwort zählt, auch die wiederholten"


def test_uebersicht_nennt_dauer_und_postfaecher_des_letzten_laufs(monkeypatch):
    store = {"_OOO_LAST": {"ts": "2026-12-14T10:00:00+00:00", "gesamt": 5000, "dauer_s": 81.5, "drosselung": 3},
             "MAILBOX_CONFIG": {}}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: store.get(k, d))
    a = abwesenheit.abgleich_stand()
    assert a["letzte_dauer_s"] == 81.5 and a["letzte_postfaecher"] == 5000 and a["letzte_drosselung"] == 3


# ── Ein Client mit Verbindungspool je Poll ────────────────────────────────────────────────────────

def test_poll_nutzt_einen_client_fuer_alle_abfragen(monkeypatch):
    """Alle Graph-Abfragen eines Polls laufen über EINEN httpx-Client (Pool); der wird am Ende geschlossen,
    und der Kontext danach ist wieder leer."""
    import httpx
    erzeugt, benutzt, geschlossen = [], set(), []

    class _Antwort:
        status_code = 200
        text = ""
        def raise_for_status(self): pass
        def json(self): return {"status": "disabled", "internalReplyMessage": "", "externalReplyMessage": ""}

    class _Client:
        def __init__(self, *a, **kw): erzeugt.append(self)
        async def __aenter__(self): return self
        async def __aexit__(self, *a): geschlossen.append(self); return False
        async def get(self, url, headers=None, timeout=None):
            benutzt.add(id(self))
            return _Antwort()
    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    monkeypatch.setattr(abwesenheit, "_ueber_ews", lambda upn: False)
    original_get = abwesenheit._get_setting
    _poll_mit_fake(monkeypatch, lambda upn: None, {})
    monkeypatch.setattr(abwesenheit, "_get_setting", original_get)       # echter Abruf über _http()
    r = _run(abwesenheit.poll_alle())
    assert r["gesamt"] == 3
    assert len(erzeugt) == 1, f"ein Client je Poll erwartet, waren {len(erzeugt)}"
    assert benutzt == {id(erzeugt[0])} and geschlossen == erzeugt
    assert abwesenheit._poll_client.get() is None


def test_einzelabruf_ausserhalb_eines_polls_hat_eigenen_client(monkeypatch):
    import httpx
    erzeugt = []

    class _Client:
        def __init__(self, *a, **kw): erzeugt.append(self)
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
    monkeypatch.setattr(httpx, "AsyncClient", _Client)

    async def lauf():
        async with abwesenheit._http() as c1:
            pass
        async with abwesenheit._http() as c2:
            pass
        return c1, c2
    c1, c2 = _run(lauf())
    assert len(erzeugt) == 2 and c1 is not c2


def test_graph_abfragen_der_abwesenheit_bauen_keinen_eigenen_client():
    """Strukturtest: httpx.AsyncClient wird nur im Pool von poll_alle und im Rückfall von _http() erzeugt;
    jede weitere Stelle würde je Abruf wieder einen neuen TLS-Aufbau bedeuten."""
    import inspect
    quelle = inspect.getsource(abwesenheit)
    assert quelle.count("httpx.AsyncClient(") == 2


# ── 429: gemeinsame Pause und Wiederholung statt Dauerfeuer ────────────────────────────────────────

class _Antw429:
    def __init__(self, code, retry_after=None):
        self.status_code = code
        self.headers = {"Retry-After": str(retry_after)} if retry_after is not None else {}
        self.text = ""

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            raise httpx.HTTPStatusError(str(self.status_code), request=None, response=self)

    def json(self):
        return {"status": "disabled", "internalReplyMessage": "", "externalReplyMessage": ""}


def _client_mit_folge(monkeypatch, folge, zeiten):
    """Client, dessen get() der Reihe nach die Antworten aus `folge` liefert (danach 200) und die Uhrzeit festhält."""
    import time as _t
    import httpx

    class _Client:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, *a, **kw):
            zeiten.append(_t.monotonic())
            return folge.pop(0) if folge else _Antw429(200)
    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    monkeypatch.setattr(abwesenheit, "_ueber_ews", lambda upn: False)
    abwesenheit._drosselung["n"] = 0
    abwesenheit._pause_bis["t"] = 0.0


def test_429_wartet_retry_after_und_wiederholt(monkeypatch):
    zeiten = []
    _client_mit_folge(monkeypatch, [_Antw429(429, retry_after=1)], zeiten)
    status, setting = _run(abwesenheit._get_setting("a@x.example", "TOK"))
    assert status == "ok" and setting is not None, "nach der Pause muss der zweite Versuch gelingen"
    assert len(zeiten) == 2 and zeiten[1] - zeiten[0] >= 0.95, "Retry-After (1 s) muss eingehalten werden"
    assert abwesenheit._drosselung["n"] == 1


def test_429_pause_gilt_fuer_alle_parallelen_abfragen(monkeypatch):
    """Eine 429 hält auch die anderen Postfächer an, statt dass sie weiter in die Drosselung hineinfragen."""
    zeiten = []
    _client_mit_folge(monkeypatch, [_Antw429(429, retry_after=1)], zeiten)

    async def lauf():
        return await asyncio.gather(*[abwesenheit._get_setting(f"u{i}@x.example", "TOK") for i in range(5)])
    erg = _run(lauf())
    assert all(st == "ok" for st, _ in erg)
    erste = zeiten[0]
    # Nur der erste Aufruf bekam 429; alle anderen gehen frühestens nach der Pause hinaus, soweit sie danach starten.
    # Prüfbar: es gibt keinen weiteren Aufruf im Fenster (erste, erste + 1 s) außer den bereits gestarteten fünf.
    assert len(zeiten) == 6 and sorted(zeiten)[5] - erste >= 0.95


def test_429_pause_steht_mit_retry_after_im_protokoll(monkeypatch, caplog):
    import logging
    zeiten = []
    _client_mit_folge(monkeypatch, [_Antw429(429, retry_after=1)], zeiten)
    with caplog.at_level(logging.INFO):
        _run(abwesenheit._get_setting("a@x.example", "TOK"))
    zeilen = [r.getMessage() for r in caplog.records if "drosselt" in r.getMessage()]
    assert len(zeilen) == 1 and "Retry-After 1" in zeilen[0] and "1 s" in zeilen[0], zeilen


def test_429_gibt_nach_den_wiederholungen_auf(monkeypatch):
    zeiten = []
    monkeypatch.setattr(abwesenheit, "_PAUSE_STANDARD_S", 0.01)
    _client_mit_folge(monkeypatch, [_Antw429(429) for _ in range(20)], zeiten)
    status, setting = _run(abwesenheit._get_setting("a@x.example", "TOK"))
    assert status == "fehler" and setting is None
    assert len(zeiten) == abwesenheit._WIEDERHOLUNGEN + 1, "begrenzte Wiederholungen, keine Endlosschleife"


def test_retry_after_wird_gedeckelt(monkeypatch):
    monkeypatch.setattr(abwesenheit, "_WIEDERHOLUNGEN", 0)      # nur die Pause festlegen, nicht abwarten
    abwesenheit._pause_bis["t"] = 0.0

    async def antwort():
        return _Antw429(429, retry_after=100000)
    _run(abwesenheit._mit_drosselung(antwort))
    import time as _t
    assert abwesenheit._pause_bis["t"] - _t.monotonic() <= abwesenheit._PAUSE_MAX_S + 1
    abwesenheit._pause_bis["t"] = 0.0
