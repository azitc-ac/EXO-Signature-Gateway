"""Neue Add-in-Fassung: „Aktualisieren“ nur, wenn wirklich etwas zu tun ist.

Postfachprüfung und Aufgabe „Verfassen-Add-in aktuell“ dürfen nicht zum
Aktualisieren im Admin Center auffordern, wenn das längst geschehen ist und
Exchange die neue Fassung nur noch verteilt — der Betreiber kann dann nichts
tun.

Regel (addin_verteilung.einordnen, für beide Stellen):
  a) kein Postfach auf der Soll-Fassung      → OFFEN, Weg ins Admin Center
  b) mindestens eins, < 72 h seit erstem Sehen → Verteilung, KEINE Aufgabe
  c) ≥ 72 h und noch alte/keine Fassung       → OFFEN, Zuweisung prüfen
"""
from datetime import datetime, timedelta, timezone

import pytest

import abnahme
import addin_verteilung as av
import aufgaben
import health_check
import settings_store
import gesundheit_store

VERF = "00000000-0000-0000-0000-000000000033"
KNOPF = "11111111-2222-3333-4444-555555555555"
SOLL = "1.11.57"
# Relativ zu jetzt (test_keine_zeitbomben); Sekundengenau wie der gespeicherte ISO-Wert.
T0 = datetime.now(timezone.utc).replace(microsecond=0)


@pytest.fixture
def stand(monkeypatch):
    werte = {
        "ADDIN_ENABLED": True,
        "_ADDIN_VERFASSEN_STAND": {"hash": "h", "version": SOLL, "seit": "2026-11-12"},
        "_ADDIN_MANIFEST_STAND": {"hash": "h", "version": "1.9.163"},
        "_ADDIN_SENDEN_STAND": {"hash": "h", "version": "1.16.34", "seit": "2026-12-15"},
        "_ADDIN_VERTEILUNG": {},
    }
    monkeypatch.setattr(health_check, "_addin_id_aus_adresse",
                        lambda art: VERF if art == "verfassen" else KNOPF)
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a, **kw: werte[k] if k in werte else alt(k, *a, **kw))
    monkeypatch.setattr(settings_store, "force_update", lambda d: werte.update(d))
    monkeypatch.setattr(aufgaben, "_eingerichtet", lambda: True)
    aufgaben.vergessen()
    return werte


def _uhr(monkeypatch, t):
    monkeypatch.setattr(av, "_jetzt", lambda: t)


def _postfaecher(werte, fassungen: dict):
    """Postfachprüfung für mehrere Postfächer wie im Sammellauf: erst vormerken,
    dann je Postfach bewerten und in MAILBOX_HEALTH ablegen."""
    health_check._verteilung_vormerken({e: {"addins": {VERF: v}} for e, v in fassungen.items()})
    gesundheit = {}
    for e, v in fassungen.items():
        r = health_check._check_addins({VERF: v, KNOPF: "1.9.163"})
        gesundheit[e] = {"checks": {"addin_verfassen": r["verfassen"]}}
    gesundheit_store.ersetzen(gesundheit)
    return gesundheit


def _aufgabe_da():
    aufgaben.vergessen()
    return any(a["kennung"] == "addins-hochladen" for a in aufgaben.offene())


# ── a) noch kein Postfach aktuell → Aktualisieren ─────────────────────────────

def test_a_niemand_aktuell_bleibt_offen_mit_admin_center(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    g = _postfaecher(stand, {"a@x.example": "1.10.31", "b@x.example": "1.10.31"})
    assert g["a@x.example"]["checks"]["addin_verfassen"]["status"] == "warn"
    assert "Aktualisieren" in g["a@x.example"]["checks"]["addin_verfassen"]["detail"]
    p = abnahme._addin_fassung()
    assert p["zustand"] == abnahme.OFFEN and "Aktualisieren" in p["zu_tun"]
    assert _aufgabe_da()


# ── b) Verteilung läuft → keine Aufgabe, keine Warnung ────────────────────────

def test_b_verteilung_erzeugt_weder_aufgabe_noch_warnung(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    # Reihenfolge absichtlich: das veraltete Postfach VOR dem aktuellen.
    g = _postfaecher(stand, {"alt@x.example": "1.10.31", "neu@x.example": SOLL, "neu2@x.example": SOLL,
                              "leer@x.example": ""})
    alt = g["alt@x.example"]["checks"]["addin_verfassen"]
    assert alt["status"] == "info", alt
    assert "Aktualisieren" not in alt["detail"] and "Nichts zu tun" in alt["detail"]
    assert health_check._compute_overall({"x": alt}) == "ok"
    assert g["leer@x.example"]["checks"]["addin_verfassen"]["status"] == "skip"
    p = abnahme._addin_fassung()
    assert p["zustand"] == abnahme.OK, p
    assert "Verteilung läuft: 2 von 4" in p["befund"]
    assert not _aufgabe_da()


def test_b_auch_spaeter_innerhalb_des_fensters(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    _postfaecher(stand, {"alt@x.example": "1.10.31", "neu@x.example": SOLL})
    _uhr(monkeypatch, T0 + timedelta(hours=71))
    assert abnahme._addin_fassung()["zustand"] == abnahme.OK
    assert not _aufgabe_da()


# ── c) nach 72 h noch nicht da → Zuweisung prüfen ─────────────────────────────

def test_c_nach_72_stunden_offen_mit_zuweisung(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    _postfaecher(stand, {"alt@x.example": "1.10.31", "neu@x.example": SOLL, "leer@x.example": ""})
    _uhr(monkeypatch, T0 + timedelta(hours=73))
    # Abnahme rechnet gegen JETZT — auch ohne neue Postfachprüfung.
    p = abnahme._addin_fassung()
    assert p["zustand"] == abnahme.OFFEN
    assert "Zuweisung" in p["zu_tun"] or "Jeder" in p["zu_tun"]
    assert "Aktualisieren" not in p["zu_tun"]
    assert "1 Postfach ohne neue Fassung" in p["befund"]          # nur das mit alter Fassung, nicht das ohne Meldung
    # Postfachprüfung nach Ablauf: Warnung mit dem Zuweisungsweg.
    r = health_check._check_addins({VERF: "1.10.31", KNOPF: "1.9.163"})["verfassen"]
    assert r["status"] == "warn" and "Zuweisung" in r["detail"]


# ── neue Soll-Fassung → Uhr beginnt neu ───────────────────────────────────────

def test_neue_soll_fassung_setzt_die_uhr_zurueck(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    _postfaecher(stand, {"alt@x.example": "1.10.31", "neu@x.example": SOLL})
    assert av.erstmals("verfassen", SOLL) == T0
    stand["_ADDIN_VERFASSEN_STAND"] = {"hash": "h2", "version": "1.11.60", "seit": "2026-11-20"}
    _uhr(monkeypatch, T0 + timedelta(days=5))
    assert av.erstmals("verfassen", "1.11.60") is None
    g = _postfaecher(stand, {"alt@x.example": SOLL, "neu@x.example": SOLL})   # keiner auf 1.11.60
    assert g["alt@x.example"]["checks"]["addin_verfassen"]["status"] == "warn"
    assert "Aktualisieren" in abnahme._addin_fassung()["zu_tun"]
    # Erst das erste Postfach auf 1.11.60 startet die neue Uhr.
    _postfaecher(stand, {"alt@x.example": SOLL, "neu@x.example": "1.11.60"})
    assert av.erstmals("verfassen", "1.11.60") == T0 + timedelta(days=5)
    assert abnahme._addin_fassung()["zustand"] == abnahme.OK


# ── Prüfung lief nicht → kein falsches OK ─────────────────────────────────────

def test_ohne_pruefung_kein_falsches_ok(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    assert abnahme._addin_fassung()["zustand"] == abnahme.UNBEKANNT
    # PowerShell-Fehler: Postfachprüfung lieferte „nicht abgefragt“.
    gesundheit_store.ersetzen({"a@x.example": {"checks": {
        "addin_verfassen": health_check._check_addins(None)["verfassen"]}}})
    assert abnahme._addin_fassung()["zustand"] == abnahme.UNBEKANNT
    # Ergebnisse gegen eine ÄLTERE Soll-Fassung zählen nicht als Befund.
    gesundheit_store.ersetzen({"a@x.example": {"checks": {"addin_verfassen": {
        "status": "ok", "ist": "1.10.31", "soll": "1.10.31"}}}})
    assert abnahme._addin_fassung()["zustand"] == abnahme.UNBEKANNT


def test_alle_aktuell_ist_ok(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    _postfaecher(stand, {"a@x.example": SOLL, "b@x.example": "1.11.58"})
    p = abnahme._addin_fassung()
    assert p["zustand"] == abnahme.OK and "2 von 2" in p["befund"]


def test_sammellauf_merkt_vor_bevor_er_bewertet(stand, monkeypatch):
    """Im echten Sammellauf (run_all_checks) kommt das veraltete Postfach VOR
    dem aktuellen. Ohne Vormerken über ALLE Postfächer bekäme es
    „Aktualisieren“ — obwohl die neue Fassung im selben Lauf schon gesehen wird."""
    import asyncio
    _uhr(monkeypatch, T0)
    stand["MAILBOX_CONFIG"] = {"alt@x.example": {}, "neu@x.example": {}}
    import mailbox_match
    monkeypatch.setattr(mailbox_match, "configured_addresses", lambda cfg: ["alt@x.example", "neu@x.example"])
    monkeypatch.setattr(health_check, "_veraltete_entfernen", lambda aktuell: None)
    exo = {"alt@x.example": {"dg_member": True, "addins": {VERF: "1.10.31", KNOPF: "1.9.163"}},
           "neu@x.example": {"dg_member": True, "addins": {VERF: SOLL, KNOPF: "1.9.163"}}}
    monkeypatch.setattr(health_check, "_check_exo_batch_sync", lambda emails: exo)
    bewertet = []

    async def _einzeln(email, exo_data=None, **_kw):
        r = health_check._check_addins(exo_data[email]["addins"])["verfassen"]
        bewertet.append((email, r["status"]))
        return {"checks": {"addin_verfassen": r}}
    monkeypatch.setattr(health_check, "run_checks_for_mailbox", _einzeln)
    asyncio.run(health_check.run_all_checks())
    assert bewertet[0] == ("alt@x.example", "info"), bewertet


# ── Get-App gescheitert ≠ nicht installiert (v1.12.43) ────────────────────────

def test_abfragefehler_ist_nicht_nicht_installiert(stand, monkeypatch):
    """-ErrorAction SilentlyContinue darf keinen Fehler von Get-App verschlucken:
    Sonst wird aus „nicht abfragbar“ „nicht installiert“, in der Abnahme
    „entfällt“."""
    _uhr(monkeypatch, T0)
    r = health_check._check_addins({VERF: "!Der Vorgang wurde gedrosselt", KNOPF: "1.9.163"})
    assert r["verfassen"]["status"] == "skip" and "Abfrage fehlgeschlagen" in r["verfassen"]["detail"]
    assert "soll" not in r["verfassen"], "ein Abfragefehler ist kein Befund gegen das Soll"
    gesundheit_store.ersetzen({"a@x.example": {"checks": {"addin_verfassen": r["verfassen"]}}})
    assert abnahme._addin_fassung()["zustand"] == abnahme.UNBEKANNT


def test_ps_trennt_nicht_gefunden_von_fehler():
    import inspect
    quelle = inspect.getsource(health_check)
    assert "Get-App -Mailbox $email -Identity $aid -ErrorAction SilentlyContinue" not in quelle
    assert "ManagementObjectNotFoundException" in quelle and '"!" + ' in quelle


# ── Katalog „Integrierte Apps“ (seit v1.12.161) ──────────────────────────────
# Get-App -OrganizationApp -PrivateCatalog zeigt die Fassung im Admin Center
# Minuten nach dem Aktualisieren — das Postfach hinkt bis zu 72 h hinterher.

def test_katalog_aktuell_ohne_postfach_ist_verteilung_ohne_aufgabe(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    health_check._katalog_merken({VERF: SOLL, KNOPF: "!Drosselung"})
    _postfaecher(stand, {"a@x.example": "1.10.31", "b@x.example": "1.10.31"})
    p = abnahme._addin_fassung()
    assert p["zustand"] == abnahme.OK and f"Im Admin Center liegt Fassung {SOLL}" in p["befund"], p
    assert not _aufgabe_da()
    assert av.katalog("knopf") == {}, "gescheiterte Abfrage: Der Stand bleibt unbekannt"


def test_katalog_aktuell_ist_auch_nach_72_stunden_nichts_hochzuladen(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    health_check._katalog_merken({VERF: SOLL})
    _uhr(monkeypatch, T0 + timedelta(hours=73))
    health_check._katalog_merken({VERF: SOLL})              # erneut gelesen: Uhr bleibt
    _postfaecher(stand, {"a@x.example": "1.10.31"})
    p = abnahme._addin_fassung()
    assert p["zustand"] == abnahme.OK and not _aufgabe_da(), p


def test_katalog_alt_ist_aktualisieren_mit_grund_und_datum(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    stand["_ADDIN_VERFASSEN_STAND"].update(grund=["Anzeigename geändert (bisher „A“, jetzt „B“)"], rechte_neu=False)
    health_check._katalog_merken({VERF: "1.10.31"})
    _postfaecher(stand, {"a@x.example": "1.10.31"})
    p = abnahme._addin_fassung()
    assert p["zustand"] == abnahme.OFFEN
    assert "vom 12.11.2026" in p["befund"] and "Anzeigename" in p["befund"], p["befund"]
    assert "Im Admin Center steht Fassung 1.10.31" in p["befund"]
    assert "Berechtigungen" not in p["zu_tun"]
    assert p["anlass"] == "neue Fassung vom 12.11.2026"
    stand["_ADDIN_VERFASSEN_STAND"]["rechte_neu"] = True
    assert "neuen Berechtigungen" in abnahme._addin_fassung()["zu_tun"]


def test_ps_fragt_den_katalog_ab():
    import inspect
    quelle = inspect.getsource(health_check)
    assert "Get-App -OrganizationApp -PrivateCatalog -Identity $aid" in quelle
    assert '$results["_katalog"] = $katalog' in quelle


# ── Katalog als maßgebliche Quelle ────────────────────────────────────────────

def test_katalog_alt_ohne_postfachergebnis_ist_offen_mit_link(stand, monkeypatch):
    """Alte Fassung im Katalog, die Postfachprüfung liefert nichts (nicht abgefragt oder keine Daten): Aufgabe."""
    _uhr(monkeypatch, T0)
    health_check._katalog_merken({VERF: "1.10.31"})
    p = abnahme._addin_fassung()
    assert p["zustand"] == abnahme.OFFEN, p
    assert "Im Admin Center steht Fassung 1.10.31" in p["befund"] and SOLL in p["befund"]
    assert "Integrierte Apps" in p["zu_tun"]
    assert _aufgabe_da()


def test_katalog_alt_trotz_gemessen_oder_nirgends_installiert_ist_offen(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    health_check._katalog_merken({VERF: "1.10.31"})
    gesundheit_store.ersetzen({"a@x.example": {"checks": {"addin_verfassen": {
        "status": "ok", "ist": "", "soll": SOLL, "lage": av.GEMESSEN}}}})
    assert abnahme._addin_fassung()["zustand"] == abnahme.OFFEN
    gesundheit_store.ersetzen({"a@x.example": {"checks": {"addin_verfassen": {
        "status": "warn", "ist": "", "soll": SOLL}}}})
    assert abnahme._addin_fassung()["zustand"] == abnahme.OFFEN


def test_katalog_aktuell_oder_ungelesen_erzeugt_keine_aufgabe(stand, monkeypatch):
    _uhr(monkeypatch, T0)
    # nie gelesen: Postfachsicht entscheidet (hier: nicht abgefragt → unbekannt)
    assert abnahme._addin_fassung()["zustand"] == abnahme.UNBEKANNT
    # Lesefehler zählt nicht als Lesung
    health_check._katalog_merken({VERF: "!Drosselung"})
    assert abnahme._addin_fassung()["zustand"] == abnahme.UNBEKANNT
    # Katalog aktuell: keine Aufgabe aus dem Katalog
    health_check._katalog_merken({VERF: SOLL})
    assert abnahme._addin_fassung()["zustand"] != abnahme.OFFEN


def test_aufgabe_nennt_den_weg_wenn_der_katalog_nicht_lesbar_ist(stand, monkeypatch):
    """Von Hand aktualisiert, aber Exchange verweigert das Nachlesen: Ohne den Hinweis bliebe die Aufgabe unerklärt offen."""
    _uhr(monkeypatch, T0)
    health_check._katalog_merken({VERF: "1.10.31"})
    assert "nachlesen" not in abnahme._addin_fassung()["zu_tun"]
    health_check._katalog_merken({VERF: "!Response StatusCode: 403, ReasonPhrase: 'Forbidden'"})
    p = abnahme._addin_fassung()
    assert p["zustand"] == abnahme.OFFEN and "nicht nachlesen" in p["zu_tun"]


def test_katalog_alt_aber_postfach_schon_aktuell_bleibt_bei_der_verteilung(stand, monkeypatch):
    """Ein Postfach mit der neuen Fassung belegt, dass der Katalog neuer ist als der gemerkte Stand."""
    _uhr(monkeypatch, T0)
    health_check._katalog_merken({VERF: "1.10.31"})
    _postfaecher(stand, {"a@x.example": SOLL})
    assert abnahme._addin_fassung()["zustand"] == abnahme.OK


def test_taeglicher_katalogjob_liest_den_katalog_nur_mit_add_in(stand, monkeypatch):
    import scheduler
    aufrufe = []
    monkeypatch.setattr(health_check, "katalog_lesen_sync", lambda: aufrufe.append(1) or {"ok": True, "fehler": ""})
    scheduler._addin_katalog()
    assert aufrufe == [1]
    stand["ADDIN_ENABLED"] = False
    scheduler._addin_katalog()
    assert aufrufe == [1]
    assert "_addin_katalog" in scheduler.NUR_NOTBETRIEB_RUHT


def test_nicht_gefunden_zaehlt_auch_ohne_fehlerkategorie():
    """Exchange liefert für ein entferntes Add-in mitunter nur den Meldungstext. Als unbekannter Fehler gewertet, bliebe der
    alte Stand stehen und das Add-in gälte weiter als bereitgestellt."""
    from pathlib import Path
    quelle = Path(health_check.__file__).read_text(encoding="utf-8")
    zeilen = [z for z in quelle.split("\n") if "ManagementObjectNotFoundException" in z and "$grund" in z]
    assert len(zeilen) == 2 and all("$_.Exception.Message -like \"*couldn't be found*\"" in z for z in zeilen)
