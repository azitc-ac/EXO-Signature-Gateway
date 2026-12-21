"""Mails der Zertifizierungsstelle ersetzen (app/ca_mails.py).

Invarianten:

1. Die Originale werden erst gelöscht, NACHDEM die Erfolgsmail angenommen wurde.
   Scheitert der Versand, bleibt alles stehen.
2. Entfernt wird nur, was zur Positivliste UND zur Referenz der eigenen
   bestätigten Bestellung passt. Fremder Absender, anderer Betreff, andere
   Referenz, andere Mail-Arten bleiben unberührt.
3. EINE Erfolgsmail je Bestellung; Mails, die später eintreffen, werden still
   entfernt (nur bis 24 h nach der Bestätigung), ohne neue Mail.
4. Ohne Einwilligung, ohne Schalter, bei Hybrid-Postfächern: nichts.
"""
import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest

import ca_mails

REF = "exo0a1b2c3d4e5f6a7b"
EMAIL = "max@beispiel.example"
T0 = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)


def _mail(kennung, betreff=None, absender="autoresponder2@certum.pl", wann=None):
    return {"id": kennung, "subject": betreff if betreff is not None else f"E-mail verification - {REF}",
            "from": {"emailAddress": {"address": absender}},
            "receivedDateTime": (wann or T0 + timedelta(seconds=20)).strftime("%Y-%m-%dT%H:%M:%SZ")}


@pytest.fixture
def welt(monkeypatch, tmp_path):
    """Postfach, Versand und Löschen ersetzt — kein Netz."""
    w = {"mails": [], "gesendet": [], "geloescht": [], "versand_ok": True, "loeschen_ok": True,
         "einwilligung": True, "weg": "graph", "aktiv": True}
    monkeypatch.setattr(ca_mails, "_DIR", tmp_path / "ca_mails")
    monkeypatch.setattr(ca_mails.settings_store, "get",
                        lambda k, *a: w["aktiv"] if k == "CA_MAILS_ERSETZEN" else None)
    import einwilligung, ews_onprem

    monkeypatch.setattr(einwilligung, "liegt_vor", lambda e: {"von": "admin:test"} if w["einwilligung"] else None)
    monkeypatch.setattr(ews_onprem, "postfach_weg", lambda e: w["weg"])

    async def _liste(email, seit):
        return list(w["mails"])

    async def _original(email, kennung):
        return f"From: x\r\nSubject: {kennung}\r\n\r\nText".encode()

    async def _loeschen(email, kennung):
        if not w["loeschen_ok"]:
            return False
        w["geloescht"].append(kennung)
        return True

    def _versenden(email, ca, anhaenge):
        if not w["versand_ok"]:
            return False
        w["gesendet"].append((email, ca, anhaenge))
        return True

    monkeypatch.setattr(ca_mails, "_liste", _liste)
    monkeypatch.setattr(ca_mails, "_original", _original)
    monkeypatch.setattr(ca_mails, "_loeschen", _loeschen)
    monkeypatch.setattr(ca_mails, "_versenden", _versenden)
    return w


def _vormerken(w, wann=T0):
    ca_mails.vormerken("order1", EMAIL, REF, "Certum")
    z = json.loads(ca_mails._pfad("order1").read_text())
    z["bestaetigt_am"] = wann.isoformat()
    ca_mails._speichern(z)


def _lauf(w, minuten):
    """Ein Durchgang `minuten` nach der Bestätigung."""
    z = json.loads(ca_mails._pfad("order1").read_text())
    return asyncio.run(ca_mails._bearbeiten(z, T0 + timedelta(minutes=minuten)))


# ── Sammeln und Erfolgsmail ───────────────────────────────────────────

def test_zweite_mail_nach_90_s_eine_erfolgsmail_mit_zwei_anhaengen(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1")]
    _lauf(welt, 1)
    assert welt["gesendet"] == [] and welt["geloescht"] == []      # wartet auf die zweite
    welt["mails"] = [_mail("m1"), _mail("m2", wann=T0 + timedelta(seconds=110))]
    _lauf(welt, 2)
    assert len(welt["gesendet"]) == 1
    assert len(welt["gesendet"][0][2]) == 2
    assert sorted(welt["geloescht"]) == ["m1", "m2"]
    assert welt["gesendet"][0][2][0]["type"] == "message/rfc822"
    assert welt["gesendet"][0][2][0]["name"].endswith(".eml")


def test_zweite_fehlt_mail_kommt_nie_nach_dem_fenster_eine_mail_ein_anhang(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1")]
    _lauf(welt, 4)
    assert welt["gesendet"] == []
    _lauf(welt, ca_mails.SAMMELFENSTER_MIN)
    assert len(welt["gesendet"]) == 1 and len(welt["gesendet"][0][2]) == 1
    assert welt["geloescht"] == ["m1"]


def test_ohne_mail_wird_nichts_gesendet(welt):
    _vormerken(welt)
    _lauf(welt, 10)
    assert welt["gesendet"] == [] and welt["geloescht"] == []


# ── Reihenfolge: erst Versand, dann Löschen (Gegenprobe-Test) ────────────────

def test_versand_scheitert_nichts_wird_geloescht(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    welt["versand_ok"] = False
    _lauf(welt, 1)
    assert welt["geloescht"] == []
    z = json.loads(ca_mails._pfad("order1").read_text())
    assert z["erfolg_gesendet_am"] == ""                         # nächster Takt versucht es erneut
    welt["versand_ok"] = True
    _lauf(welt, 2)
    assert len(welt["gesendet"]) == 1 and sorted(welt["geloescht"]) == ["m1", "m2"]


def test_zweiter_durchgang_sendet_und_loescht_nicht_noch_einmal(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    _lauf(welt, 1)
    _lauf(welt, 2)
    _lauf(welt, 3)
    assert len(welt["gesendet"]) == 1 and sorted(welt["geloescht"]) == ["m1", "m2"]


def test_loeschen_scheitert_erfolgsmail_nicht_doppelt(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    welt["loeschen_ok"] = False
    _lauf(welt, 1)
    welt["loeschen_ok"] = True
    _lauf(welt, 2)
    assert len(welt["gesendet"]) == 1                            # nur eine Erfolgsmail
    assert sorted(welt["geloescht"]) == ["m1", "m2"]             # Löschen wird nachgeholt


def test_zu_grosse_originale_werden_nicht_angehaengt_und_nicht_geloescht(welt, monkeypatch):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    monkeypatch.setattr(ca_mails, "MAX_ANHANG_BYTES", 40)
    _lauf(welt, 1)
    assert len(welt["gesendet"][0][2]) == 1
    assert len(welt["geloescht"]) == 1


# ── Nachzügler ────────────────────────────────────────────────────────

def test_nachzuegler_still_entfernt_ohne_neue_mail(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    _lauf(welt, 1)
    welt["mails"].append(_mail("m3", wann=T0 + timedelta(minutes=30)))
    _lauf(welt, 40)
    assert len(welt["gesendet"]) == 1                            # keine zweite Meldung
    assert "m3" in welt["geloescht"]
    z = json.loads(ca_mails._pfad("order1").read_text())
    assert z["behandelt"]["m3"]["art"] == "nachgezogen"


def test_spaeter_nachzuegler_nach_24_h_bleibt_stehen_und_zustand_wird_beendet(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    _lauf(welt, 1)
    welt["mails"].append(_mail("m3", wann=T0 + timedelta(hours=25)))
    fertig = _lauf(welt, 25 * 60)
    assert fertig is True
    assert "m3" not in welt["geloescht"]


def test_nachzuegler_nach_der_frist_im_postfach_zaehlt_nicht_mehr(welt):
    """Auch innerhalb des Durchgangs: Eingang nach Fristende wird nicht angefasst."""
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    _lauf(welt, 1)
    welt["mails"].append(_mail("spaet", wann=T0 + timedelta(hours=24, minutes=1)))
    _lauf(welt, 23 * 60)
    assert "spaet" not in welt["geloescht"]


# ── Positivliste : alles andere bleibt stehen ─────────────────────────────

@pytest.mark.parametrize("mail", [
    _mail("x", absender="angreifer@example.org"),                         # fremder Absender
    _mail("x", absender="autoresponder2@certum.pl.example.org"),          # Domäne nur ähnlich
    _mail("x", absender="autoresponder2@sub.certum.pl"),                    # Unterdomäne
    _mail("x", absender="info@certum.pl"),                                # anderer lokaler Teil
    _mail("x", betreff="Ihr Zertifikat läuft in 30 Tagen ab - " + REF),   # Erinnerung
    _mail("x", betreff="Order rejected - " + REF),                        # Ablehnung
    _mail("x", betreff="E-mail verification - exo9999999999999999"),      # andere Referenz
    _mail("x", betreff="E-mail verification"),                            # ohne Referenz
    _mail("x", absender="noreply@anbieter-a.example"),                  # anderer Anbieter
    _mail("x", absender="noreply@anbieter-b.example"),
])
def test_andere_mail_arten_bleiben_stehen(welt, mail):
    _vormerken(welt)
    welt["mails"] = [mail]
    _lauf(welt, 10)
    assert welt["gesendet"] == [] and welt["geloescht"] == []


def test_positiv_mail_wird_trotz_fremder_mails_erfasst(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("fremd", absender="x@example.org"), _mail("m1"), _mail("m2")]
    _lauf(welt, 1)
    assert sorted(welt["geloescht"]) == ["m1", "m2"]


def test_zwei_bestellungen_nur_die_passende_referenz(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("andere", betreff="E-mail verification - exo1234567890abcdef"),
                     _mail("m1"), _mail("m2")]
    _lauf(welt, 1)
    assert "andere" not in welt["geloescht"]


# ── Bedingungen ──────────────────────────────────────────────────────────────

def test_ohne_einwilligung_nichts(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    welt["einwilligung"] = False
    _lauf(welt, 10)
    assert welt["gesendet"] == [] and welt["geloescht"] == []


@pytest.mark.parametrize("weg", ["ews", "gesperrt"])
def test_hybrid_postfach_wird_nicht_angefasst(welt, weg):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    welt["weg"] = weg
    _lauf(welt, 10)
    assert welt["gesendet"] == [] and welt["geloescht"] == []


def test_ausgeschaltet_wird_nichts_vorgemerkt_und_nichts_getan(welt):
    welt["aktiv"] = False
    ca_mails.vormerken("order1", EMAIL, REF, "Certum")
    assert not ca_mails._pfad("order1").exists()
    assert asyncio.run(ca_mails.nachholen()) == 0


def test_vormerken_ueberschreibt_den_zustand_nicht(welt):
    _vormerken(welt)
    z = json.loads(ca_mails._pfad("order1").read_text())
    z["erfolg_gesendet_am"] = "x"
    ca_mails._speichern(z)
    ca_mails.vormerken("order1", EMAIL, REF, "Certum")
    assert json.loads(ca_mails._pfad("order1").read_text())["erfolg_gesendet_am"] == "x"


def test_nachholen_arbeitet_die_zustaende_ab(welt, monkeypatch):
    _vormerken(welt, wann=datetime.now(timezone.utc) - timedelta(minutes=10))
    welt["mails"] = [_mail("m1")]
    assert asyncio.run(ca_mails.nachholen()) == 1
    assert welt["geloescht"] == ["m1"]


# ── Struktur ─────────────────────────────────────────────────────────────────

def test_nur_ca_mails_loescht_im_posteingang_der_bestellungen():
    """Das Löschen von CA-Mails hat EINEN Weg (mit der Reihenfolge Versand → Löschen)."""
    import re
    from pathlib import Path
    app = Path(ca_mails.__file__).parent
    quelle = (app / "hub_orders.py").read_text()
    assert not re.search(r"\.delete\(", quelle), "hub_orders darf Mails nicht selbst löschen"
    assert "ca_mails.vormerken" in quelle


def test_loeschen_steht_hinter_dem_versand_im_quelltext():
    import inspect
    quelle = inspect.getsource(ca_mails._bearbeiten)
    assert quelle.index("_versenden") < quelle.index("_loeschen(")
