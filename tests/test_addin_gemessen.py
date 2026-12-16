"""Get-App -Mailbox liefert Add-ins aus „Integrierte Apps“ nicht (MS Learn, Get-App, Parameter
-Mailbox). Meldet Outlook den Code eines Add-ins, schlägt diese Messung ein leeres Get-App-Ergebnis:
Anzeige und Abnahme dürfen dann nicht „nicht installiert“ bzw. „ohne neue Fassung“ sagen."""
import pytest

import abnahme
import addin_laufzeit as al
import addin_verteilung as av
import health_check
import settings_store
import gesundheit_store

VERF = "00000000-0000-0000-0000-000000000033"
KNOPF = "11111111-2222-3333-4444-555555555555"
SEN = "99999999-8888-7777-6666-555555555555"
ANNA = "anna@firma.example"
BERT = "bert@firma.example"
SOLL = "1.15.100"


@pytest.fixture
def werte(monkeypatch):
    w = {"ADDIN_ENABLED": True,
         "_ADDIN_VERFASSEN_STAND": {"hash": "h", "version": SOLL, "seit": "2026-12-01"},
         "_ADDIN_MANIFEST_STAND": {"hash": "h", "version": "1.9.163"},
         "_ADDIN_VERTEILUNG": {}, "_ADDIN_LAUFZEIT": {}, 
         "MAILBOX_CONFIG": {ANNA: {"email": ANNA, "sig": True}, BERT: {"email": BERT, "sig": True}}}
    monkeypatch.setattr(health_check, "_addin_id_aus_adresse",
                        lambda art: {"verfassen": VERF, "knopf": KNOPF, "senden": SEN}[art])
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: w[k] if k in w else alt(k, *a, **kw))
    monkeypatch.setattr(settings_store, "force_update", lambda d: w.update(d))
    return w


def _pruefen(email, verfassen, **kw):
    return health_check._check_addins({VERF: verfassen, KNOPF: "1.9.163", SEN: ""}, email=email, **kw)


def _gemessen(email, art_client="PC"):
    # feste Fassung: config.VERSION ist ohne VERSION-Datei „dev“, und das ist keine auswertbare Fassung
    assert al.gesehen(email, art_client, SOLL, gateway=SOLL)


def test_messung_schlaegt_leeres_get_app(werte):
    _gemessen(ANNA)
    r = _pruefen(ANNA, "")["verfassen"]
    assert r["status"] == "info" and r["lage"] == av.GEMESSEN, r
    assert "nicht installiert" not in r["detail"].lower()
    assert "Code in Outlook gemessen" in r["detail"] and "PC" in r["detail"], r["detail"]


def test_ohne_messung_heisst_es_von_exchange_nicht_gemeldet(werte):
    r = _pruefen(ANNA, "")["verfassen"]
    assert r["status"] == "skip" and r["detail"] == "Von Exchange nicht gemeldet", r
    assert r.get("lage") == av.NICHT_INSTALLIERT


def test_messung_eines_anderen_postfachs_zaehlt_nicht(werte):
    _gemessen(BERT)
    assert _pruefen(ANNA, "")["verfassen"]["lage"] == av.NICHT_INSTALLIERT


def test_get_app_mit_fassung_bleibt_die_maßgebliche_quelle(werte):
    _gemessen(ANNA)
    r = _pruefen(ANNA, SOLL)["verfassen"]
    assert r["status"] == "ok" and r["lage"] == av.AKTUELL, r


def test_abnahme_zaehlt_gemessene_postfaecher_weder_als_aktuell_noch_als_fehlend(werte):
    _gemessen(ANNA)
    gesundheit_store.ersetzen({
        ANNA: {"checks": {"addin_verfassen": _pruefen(ANNA, "")["verfassen"]}},
        BERT: {"checks": {"addin_verfassen": _pruefen(BERT, SOLL)["verfassen"]}},
    })
    p = abnahme._addin_fassung_art("verfassen", "Verfassen-Add-in aktuell")
    text = str(p)
    assert p["zustand"] == abnahme.OK, p
    assert "1 von 1 Postfächern aktuell" in text, text
    assert "1 Postfach laut Messung in Outlook" in text, text
    assert "ohne neue Fassung" not in text


def test_abnahme_nur_gemessene_postfaecher_ist_in_ordnung(werte):
    _gemessen(ANNA)
    gesundheit_store.ersetzen({ANNA: {"checks": {"addin_verfassen": _pruefen(ANNA, "")["verfassen"]}}})
    p = abnahme._addin_fassung_art("verfassen", "Verfassen-Add-in aktuell")
    assert p["zustand"] == abnahme.OK and "laut Messung in Outlook" in str(p), p


def test_abnahme_ohne_messung_bleibt_wie_bisher(werte):
    gesundheit_store.ersetzen({ANNA: {"checks": {"addin_verfassen": _pruefen(ANNA, "")["verfassen"]}}})
    p = abnahme._addin_fassung_art("verfassen", "Verfassen-Add-in aktuell")
    assert p["zustand"] == abnahme.ENTFAELLT, p


def test_abnahme_gemessenes_und_ungemeldetes_postfach_ist_nicht_bei_keinem_installiert(werte):
    """Anna: Get-App leer, aber gemessen. Bert: Get-App leer, keine Messung. Keines meldet eine Fassung —
    „bei keinem installiert“ wäre falsch, denn bei Anna läuft das Add-in."""
    _gemessen(ANNA)
    gesundheit_store.ersetzen({
        ANNA: {"checks": {"addin_verfassen": _pruefen(ANNA, "")["verfassen"]}},
        BERT: {"checks": {"addin_verfassen": _pruefen(BERT, "")["verfassen"]}},
    })
    p = abnahme._addin_fassung_art("verfassen", "Verfassen-Add-in aktuell")
    assert p["zustand"] == abnahme.OK and "installiert" not in p["befund"].replace("Von Exchange", ""), p
    assert "1 Postfach laut Messung in Outlook" in p["befund"], p


# ── Zuweisung aus dem Katalog (Get-App -OrganizationApp -PrivateCatalog) ──────────────────────

def _katalog(werte, an, benutzer=0, art="verfassen", version=SOLL):
    av.katalog_gelesen(art, version, zuweisung={"an": an, "standard": "Enabled", "benutzer": benutzer})


def test_zuweisung_text(werte):
    assert av.zuweisung_text("verfassen") == ""
    _katalog(werte, "Everyone")
    assert av.zuweisung_text("verfassen") == "alle"
    _katalog(werte, "SpecificUsers", 12)
    assert av.zuweisung_text("verfassen") == "bestimmte Benutzer (12)"


def test_katalog_speichert_nur_kennzahlen_nicht_die_liste(werte):
    _katalog(werte, "SpecificUsers", 5000)
    eintrag = settings_store.get(av.KATALOG_KEY)["verfassen"]
    assert eintrag["zuweisung"] == {"an": "SpecificUsers", "standard": "Enabled", "benutzer": 5000}


def test_zuweisung_bleibt_bei_erneutem_lesen_ohne_angabe_erhalten(werte):
    _katalog(werte, "Everyone")
    av.katalog_gelesen("verfassen", SOLL)
    assert av.zuweisung_text("verfassen") == "alle"


def test_gemessenes_postfach_zeigt_die_zuweisung_im_katalog(werte):
    _katalog(werte, "Everyone")
    _gemessen(ANNA)
    r = _pruefen(ANNA, "")["verfassen"]
    assert "zugewiesen an alle" in r["detail"] and r["zugewiesen"] == "alle", r


def test_bestimmte_benutzer_zeigen_ob_das_postfach_in_der_liste_steht(werte):
    _katalog(werte, "SpecificUsers", 3)
    r = _pruefen(ANNA, "", in_liste={VERF: False})["verfassen"]
    assert "bestimmte Benutzer (3)" in r["detail"] and "steht nicht in der Liste" in r["detail"], r
    assert r["in_liste"] is False
    r = _pruefen(ANNA, "", in_liste={VERF: True})["verfassen"]
    assert "steht in der Liste" in r["detail"] and "nicht in der Liste" not in r["detail"], r


def test_ausgelieferte_aktuelle_fassung_bleibt_kurz(werte):
    _katalog(werte, "Everyone")
    r = _pruefen(ANNA, SOLL)["verfassen"]
    assert r["status"] == "ok" and "zugewiesen" not in r["detail"] and "zugewiesen" not in r, r


def test_ohne_katalogstand_kein_zusatz(werte):
    r = _pruefen(ANNA, "")["verfassen"]
    assert "Katalog" not in r["detail"] and "zugewiesen" not in r
