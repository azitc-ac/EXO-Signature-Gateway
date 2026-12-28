"""Mails der Zertifizierungsstelle ersetzen (app/ca_mails.py).

Invarianten:

1. Jede passende Mail wird beim nächsten Takt nach „Gelöschte Elemente“ verschoben, aber erst, wenn ihr
   Original für den Anhang gesichert ist. Scheitert der Versand der Erfolgsmail, wird er wiederholt.
2. Angefasst wird nur, was zur Positivliste UND zur Referenz der eigenen
   bestätigten Bestellung passt. Fremder Absender, anderer Betreff, andere
   Referenz, andere Mail-Arten bleiben unberührt.
3. EINE Erfolgsmail je Bestellung; Mails, die später eintreffen, werden still
   verschoben (nur bis 24 h nach der Bestätigung), ohne neue Mail.
4. Ohne Einwilligung, ohne Schalter, ohne Mails an Postfachinhaber, bei nicht angebundenen
   Hybrid-Postfächern: nichts.
"""
import asyncio
from pathlib import Path
import json
from datetime import datetime, timedelta, timezone

import pytest

import ca_mails

REF = "exo0a1b2c3d4e5f6a7b"
EMAIL = "max@beispiel.example"
ORIGINAL_LISTE = ca_mails._liste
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

    async def _liste(email, seit, ref=""):
        return [m for m in w["mails"] if m["id"] not in w["geloescht"]]      # verschoben = nicht mehr im Posteingang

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


def _vormerken(w, wann=T0, eingerichtet=20):
    """Bestätigt um `wann`; das Zertifikat ist `eingerichtet` Minuten später eingespielt (None: noch nicht)."""
    ca_mails.vormerken("order1", EMAIL, REF, "Certum")
    z = json.loads(ca_mails._pfad("order1").read_text())
    z["bestaetigt_am"] = wann.isoformat()
    ca_mails._speichern(z)
    if eingerichtet is not None:
        ca_mails._marke("order1").write_text((wann + timedelta(minutes=eingerichtet)).isoformat())


def _lauf(w, minuten):
    """Ein Durchgang `minuten` nach der Bestätigung."""
    z = json.loads(ca_mails._pfad("order1").read_text())
    return asyncio.run(ca_mails._bearbeiten(z, T0 + timedelta(minutes=minuten)))


# ── Sammeln und Erfolgsmail ───────────────────────────────────────────

def test_jede_mail_verschwindet_sofort_und_haengt_an_der_einen_erfolgsmail(welt):
    """Im Posteingang liegt zwischen zwei Takten nichts herum; gewartet wird nur mit der Erfolgsmail."""
    _vormerken(welt)
    welt["mails"] = [_mail("m1")]
    _lauf(welt, 1)
    assert welt["geloescht"] == ["m1"] and welt["gesendet"] == []
    welt["mails"].append(_mail("m2", wann=T0 + timedelta(seconds=110)))
    _lauf(welt, 2)
    _lauf(welt, 6)
    assert welt["geloescht"] == ["m1", "m2"] and welt["gesendet"] == []
    welt["mails"].append(_erstellt("e1"))
    _lauf(welt, 7)                                                 # vollständig: nicht bis zum Ende des Fensters warten
    ((_, _, anhaenge),) = welt["gesendet"]
    assert welt["geloescht"] == ["m1", "m2", "e1"]
    import base64
    inhalt = [base64.b64decode(a["data"]).decode() for a in anhaenge]
    assert [k for k in ("m1", "m2", "e1") if any(f"Subject: {k}" in t for t in inhalt)] == ["m1", "m2", "e1"] and len(inhalt) == 3
    assert all(a["type"] == "application/octet-stream" and a["name"].endswith(".eml") for a in anhaenge)
    z = json.loads(ca_mails._pfad("order1").read_text())
    assert z["originale"] == [], "nach dem Versand bleibt keine Kopie auf dem Gateway"


def test_verschoben_wird_erst_wenn_das_original_gesichert_ist(welt, monkeypatch):
    """Nach dem Verschieben gilt die Kennung nicht mehr: Was dann nicht im Zustand steht, fehlt im Anhang."""
    _vormerken(welt)
    welt["mails"] = [_mail("m1")]
    gesichert = []

    async def _loeschen(email, kennung):
        gesichert.append(len(json.loads(ca_mails._pfad("order1").read_text())["originale"]))
        return True
    monkeypatch.setattr(ca_mails, "_loeschen", _loeschen)
    _lauf(welt, 1)
    assert gesichert == [1]


def test_nicht_lesbares_original_bleibt_und_wird_noch_einmal_versucht(welt, monkeypatch):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    echt = ca_mails._original

    async def nur_m1(email, kennung):
        return await echt(email, kennung) if kennung == "m1" else None
    monkeypatch.setattr(ca_mails, "_original", nur_m1)
    _lauf(welt, 1)
    assert welt["geloescht"] == ["m1"]
    monkeypatch.setattr(ca_mails, "_original", echt)
    _lauf(welt, 3)
    assert welt["geloescht"] == ["m1", "m2"]


def test_nie_lesbares_original_bleibt_auch_nach_der_erfolgsmail(welt, monkeypatch):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    echt = ca_mails._original

    async def nur_m1(email, kennung):
        return await echt(email, kennung) if kennung == "m1" else None
    monkeypatch.setattr(ca_mails, "_original", nur_m1)
    for minute in (1, 30, 32, 90):
        _lauf(welt, minute)
    assert len(welt["gesendet"]) == 1 and welt["geloescht"] == ["m1"]


def test_ohne_mails_an_inhaber_bleibt_alles_im_posteingang(welt, monkeypatch):
    """Es käme nie eine Erfolgsmail — dann darf auch nichts verschwinden."""
    monkeypatch.setattr(ca_mails.settings_store, "get",
                        lambda k, *a: {"CA_MAILS_ERSETZEN": True, "NOTIFY_USER_CERT": False}.get(k))
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    for minute in (1, 31):
        _lauf(welt, minute)
    assert welt["geloescht"] == [] and welt["gesendet"] == []


def test_zweite_fehlt_mail_kommt_nie_nach_dem_fenster_eine_mail_ein_anhang(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1")]
    _lauf(welt, 1)
    _lauf(welt, 29)
    assert welt["gesendet"] == []
    _lauf(welt, 30)
    assert len(welt["gesendet"]) == 1 and len(welt["gesendet"][0][2]) == 1
    assert welt["geloescht"] == ["m1"]


def test_ohne_mail_wird_nichts_gesendet(welt):
    _vormerken(welt)
    _lauf(welt, 10)
    assert welt["gesendet"] == [] and welt["geloescht"] == []


# ── Fehlerfälle: Versand, Verschieben ────────────────────────────────────────

def test_versand_scheitert_wird_wiederholt_mit_allen_originalen(welt, caplog):
    """Die Originale liegen dann schon in „Gelöschte Elemente“; die Kopien warten im Zustand auf den nächsten Takt."""
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    welt["versand_ok"] = False
    _lauf(welt, 1)
    _lauf(welt, 31)
    z = json.loads(ca_mails._pfad("order1").read_text())
    assert z["erfolg_gesendet_am"] == "" and len(z["originale"]) == 2
    assert welt["geloescht"] == ["m1", "m2"] and "nicht versendet" in caplog.text
    welt["versand_ok"] = True
    _lauf(welt, 33)
    assert len(welt["gesendet"]) == 1 and len(welt["gesendet"][0][2]) == 2


def test_versand_scheitert_bis_zuletzt_steht_im_protokoll(welt, caplog):
    _vormerken(welt)
    welt["mails"] = [_mail("m1")]
    welt["versand_ok"] = False
    _lauf(welt, 31)
    assert _lauf(welt, 24 * 60 + 1) is True and "endgültig nicht versendet" in caplog.text


def test_zweiter_durchgang_sendet_und_loescht_nicht_noch_einmal(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    _lauf(welt, 41)
    _lauf(welt, 42)
    _lauf(welt, 43)
    assert len(welt["gesendet"]) == 1 and sorted(welt["geloescht"]) == ["m1", "m2"]


def test_verschieben_scheitert_wird_nachgeholt_ohne_doppelten_anhang(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    welt["loeschen_ok"] = False
    for minute in (1, 3, 31):
        _lauf(welt, minute)
    assert len(welt["gesendet"]) == 1 and len(welt["gesendet"][0][2]) == 2
    welt["loeschen_ok"] = True
    _lauf(welt, 33)
    assert len(welt["gesendet"]) == 1 and sorted(welt["geloescht"]) == ["m1", "m2"]


def test_nicht_angehaengte_originale_bleiben_auf_dauer(welt, monkeypatch):
    """Der nächste Durchgang darf sie nicht für Nachzügler halten: Sie hängen an keiner Mail."""
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    monkeypatch.setattr(ca_mails, "MAX_ANHANG_BYTES", 40)
    for minute in (1, 31, 33, 90):
        _lauf(welt, minute)
    assert len(welt["gesendet"]) == 1 and len(welt["gesendet"][0][2]) == 1
    assert welt["geloescht"] == ["m1"]


# ── Nachzügler ────────────────────────────────────────────────────────

def test_nachzuegler_still_entfernt_ohne_neue_mail(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    _lauf(welt, 41)
    welt["mails"].append(_mail("m3", wann=T0 + timedelta(minutes=30)))
    _lauf(welt, 80)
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
    _lauf(welt, 11)
    assert sorted(welt["geloescht"]) == ["m1", "m2"]


def test_zwei_bestellungen_nur_die_passende_referenz(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("andere", betreff="E-mail verification - exo1234567890abcdef"),
                     _mail("m1"), _mail("m2")]
    _lauf(welt, 1)
    assert "andere" not in welt["geloescht"]


def test_betreff_mit_signaturvermerk_von_exchange_passt(welt):
    """Exchange stellt dem Betreff beim Auspacken der Signatur einen Vermerk voran."""
    _vormerken(welt)
    welt["mails"] = [_mail("m1", betreff=f"[signiert von Beispiel AG] E-mail verification - {REF}"),
                     _mail("m2", betreff=f"[signiert von Beispiel AG] E-mail verification - {REF}")]
    _lauf(welt, 11)
    assert sorted(welt["geloescht"]) == ["m1", "m2"]


def test_vermerk_ohne_passenden_rest_bleibt_stehen(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("x", betreff=f"[signiert von Beispiel AG] Order rejected - {REF}"),
                     _mail("y", betreff=f"[a] [b] E-mail verification - {REF}")]
    _lauf(welt, 10)
    assert welt["geloescht"] == []


def test_signaturvermerk_hinten_passt_ebenfalls(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1", betreff=f"E-mail verification - {REF} [signiert von Beispiel AG]"),
                     _mail("m2", betreff=f"E-mail verification - {REF} [signiert von Beispiel AG]")]
    _lauf(welt, 11)
    assert sorted(welt["geloescht"]) == ["m1", "m2"]


def _erstellt(kennung, betreff=None, absender="autoresponder2@certum.pl", minuten=6):
    return _mail(kennung, absender=absender, wann=T0 + timedelta(minutes=minuten),
                 betreff=betreff if betreff is not None else f"Certificate has been created - {REF}")


def test_ausstellungsmail_nach_dem_fenster_kommt_spaeter_und_wird_still_entfernt(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    _lauf(welt, 40)
    assert len(welt["gesendet"]) == 1
    welt["mails"] += [_erstellt("e1", minuten=43, betreff=f"Certificate has been created - {REF} [signiert von Beispiel AG]")]
    _lauf(welt, 44)
    assert len(welt["gesendet"]) == 1                              # keine zweite Erfolgsmail
    assert sorted(welt["geloescht"]) == ["e1", "m1", "m2"]


def test_ausstellungsmail_mit_vermerk_vorn_passt(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2"),
                     _erstellt("e1", betreff=f"[signiert von Beispiel AG] Certificate has been created - {REF}")]
    _lauf(welt, 10)
    assert "e1" in welt["geloescht"]


@pytest.mark.parametrize("mail", [
    _erstellt("f1", absender="autoresponder2@anbieter-a.example"),
    _erstellt("f2", betreff="Certificate has been created - exo0000000000000000"),
    _erstellt("f3", betreff=f"Certificate has been revoked - {REF}"),
    _erstellt("f4", absender="autoresponder2@certum.pl.anbieter-a.example"),
])
def test_ausstellungsmail_fremd_bleibt_stehen(welt, mail):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2"), mail]
    _lauf(welt, 10)
    assert mail["id"] not in welt["geloescht"]


def test_ausstellungsmail_allein_loest_den_versand_nicht_vorzeitig_aus(welt):
    """Gezählt wird je Mail-Art."""
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _erstellt("e1", minuten=1)]
    _lauf(welt, 1)
    assert welt["gesendet"] == []


# ── Bedingungen ──────────────────────────────────────────────────────────────

def test_ohne_einwilligung_nichts(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    welt["einwilligung"] = False
    _lauf(welt, 10)
    assert welt["gesendet"] == [] and welt["geloescht"] == []


def test_hybrid_ohne_anbindung_wird_nicht_angefasst(welt):
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    welt["weg"] = "gesperrt"
    _lauf(welt, 10)
    assert welt["gesendet"] == [] and welt["geloescht"] == []


def test_hybrid_mit_anbindung_wird_wie_exo_bearbeitet(welt):
    """Der Ablauf ist für beide Wege derselbe: Versand vor Löschen."""
    _vormerken(welt)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    welt["weg"] = "ews"
    _lauf(welt, 40)
    assert len(welt["gesendet"]) == 1 and welt["geloescht"] == ["m1", "m2"]


@pytest.fixture
def ews_dienst(monkeypatch):
    """EWS-Aufrufe der Hilfsfunktionen in ca_mails, ohne Netz."""
    import ews_onprem
    d = {"weg": "ews", "geloescht": [], "fehler": None}
    monkeypatch.setattr(ews_onprem, "postfach_weg", lambda e: d["weg"])
    monkeypatch.setattr(ews_onprem, "posteingang_als_graph",
                        lambda e, ab, betreff, n: d.update(suche=(ab, betreff)) or [_mail("e1")])
    monkeypatch.setattr(ews_onprem, "mime_holen", lambda e, k: b"From: x\r\n\r\nText")

    def loeschen(e, k):
        if d["fehler"]:
            raise ews_onprem.EwsFehler("http", "kaputt")
        d["geloescht"].append(k)
        return True

    monkeypatch.setattr(ews_onprem, "nachricht_loeschen", loeschen)
    return d


def test_ews_weg_liest_holt_und_loescht(ews_dienst):
    assert [m["id"] for m in asyncio.run(ca_mails._liste(EMAIL, T0))] == ["e1"]
    assert asyncio.run(ca_mails._original(EMAIL, "e1")).startswith(b"From:")
    assert asyncio.run(ca_mails._loeschen(EMAIL, "e1")) is True
    assert ews_dienst["geloescht"] == ["e1"]


def test_ews_sucht_nach_der_referenz(ews_dienst):
    """EWS liefert höchstens 50 Mails: Ohne Suchbegriff lägen ältere in einem vollen Posteingang dahinter."""
    asyncio.run(ca_mails._liste(EMAIL, T0, REF))
    assert ews_dienst["suche"] == (T0 - timedelta(minutes=15), REF)


def test_ews_fehler_loescht_nicht_und_meldet_misserfolg(ews_dienst):
    ews_dienst["fehler"] = True
    assert asyncio.run(ca_mails._loeschen(EMAIL, "e1")) is False
    assert ews_dienst["geloescht"] == []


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


@pytest.mark.parametrize("lage", ["versand scheitert", "ausgeschaltet", "ohne Einwilligung"])
def test_gesicherte_originale_sind_nach_der_frist_weg(welt, monkeypatch, lage):
    """Kopien fremder Mails liegen nicht unbegrenzt auf dem Gateway, auch wenn die Erfolgsmail nie hinausging."""
    monkeypatch.setattr(ca_mails, "_zuletzt", {})
    _vormerken(welt, wann=datetime.now(timezone.utc) - timedelta(minutes=40))
    welt["mails"], welt["versand_ok"] = [_mail("m1", wann=datetime.now(timezone.utc))], False
    asyncio.run(ca_mails.nachholen())
    z = json.loads(ca_mails._pfad("order1").read_text())
    assert len(z["originale"]) == 1 and ca_mails._pfad("order1").stat().st_mode & 0o777 == 0o600
    welt["aktiv"], welt["einwilligung"] = lage != "ausgeschaltet", lage != "ohne Einwilligung"
    asyncio.run(ca_mails.nachholen())
    assert ca_mails._pfad("order1").exists(), "innerhalb der Frist bleibt der Zustand"
    z["bestaetigt_am"] = (datetime.now(timezone.utc) - timedelta(hours=ca_mails.NACHZUEGLER_H, minutes=1)).isoformat()
    ca_mails._speichern(z)
    ca_mails._zuletzt.clear()
    asyncio.run(ca_mails.nachholen())
    assert not ca_mails._pfad("order1").exists()


# ── Struktur ─────────────────────────────────────────────────────────────────

def test_nur_ca_mails_loescht_im_posteingang_der_bestellungen():
    """Das Löschen von CA-Mails hat EINEN Weg (mit der Reihenfolge Sichern → Verschieben)."""
    import re
    from pathlib import Path
    app = Path(ca_mails.__file__).parent
    quelle = (app / "hub_orders.py").read_text()
    assert not re.search(r"\.delete\(", quelle), "hub_orders darf Mails nicht selbst löschen"
    assert "ca_mails.vormerken" in quelle


def test_zustand_einer_aelteren_fassung_laeuft_weiter(welt):
    _vormerken(welt)
    z = json.loads(ca_mails._pfad("order1").read_text())
    del z["originale"]
    ca_mails._speichern(z)
    welt["mails"] = [_mail("m1")]
    _lauf(welt, 31)
    assert len(welt["gesendet"]) == 1 and welt["geloescht"] == ["m1"]


# ── ACME-Challenge-Mail (Ausstellung über ACME) ──────────────────────────────

TOKEN = "dG9rZW5fZWluczEyMzQ1"


def _acme(kennung, betreff=None, absender="acme@castle.cloud"):
    return _mail(kennung, betreff=betreff if betreff is not None else f"ACME: {TOKEN}", absender=absender)


def _vormerken_acme(w):
    ca_mails.vormerken("acme-1", EMAIL, TOKEN, "CASTLE", art="castle_acme_challenge")
    z = json.loads(ca_mails._pfad("acme-1").read_text())
    z["bestaetigt_am"] = T0.isoformat()
    ca_mails._speichern(z)


def _lauf_acme(minuten):
    z = json.loads(ca_mails._pfad("acme-1").read_text())
    return asyncio.run(ca_mails._bearbeiten(z, T0 + timedelta(minutes=minuten)))


def test_acme_challenge_mail_wird_sofort_ersetzt(welt):
    """Erwartet wird eine Mail: kein Warten auf das Sammelfenster."""
    _vormerken_acme(welt)
    welt["mails"] = [_acme("c1")]
    _lauf_acme(1)
    assert len(welt["gesendet"]) == 1 and welt["gesendet"][0][1] == "CASTLE"
    assert welt["geloescht"] == ["c1"]


@pytest.mark.parametrize("mail", [
    _acme("x", betreff="Re: ACME: " + TOKEN),                  # Antwort des Gateways
    _acme("x", betreff="ACME: anderertoken"),                  # andere Bestellung
    _acme("x", absender="acme@castle.cloud.example"),          # ähnliche Domäne
    _acme("x", absender="info@castle.cloud"),                  # anderer lokaler Teil
    _acme("x", absender="autoresponder2@certum.pl"),           # Absender einer anderen Mail-Art
    _mail("x"),                                                # Certum-Mail passt nicht zur ACME-Art
])
def test_acme_andere_mails_bleiben_stehen(welt, mail):
    _vormerken_acme(welt)
    welt["mails"] = [mail]
    _lauf_acme(10)
    assert welt["gesendet"] == [] and welt["geloescht"] == []


def test_certum_mail_nicht_als_acme_erfasst_und_umgekehrt(welt):
    assert ca_mails.passt(_acme("x"), TOKEN, "castle_acme_challenge")
    assert not ca_mails.passt(_acme("x"), TOKEN, "certum_email_verification")
    assert not ca_mails.passt(_mail("x"), REF, "castle_acme_challenge")


def test_ausstellung_ueber_acme_merkt_die_challenge_mail_vor(welt, monkeypatch):
    import acme_state
    import smime_store
    gemerkt = []
    monkeypatch.setattr(smime_store, "store_pem_slot", lambda *a, **k: {"expiry": "x", "slot_id": "s"})
    monkeypatch.setattr(acme_state, "clear_order", lambda e: None)
    monkeypatch.setattr(acme_state.settings_store, "get", lambda *a, **k: False)
    monkeypatch.setattr(ca_mails, "vormerken", lambda *a, **k: gemerkt.append((a, k)))
    order = {"email": EMAIL, "flow_id": "f1", "cert_key_pem": "k", "token_part1": TOKEN, "created": T0.isoformat()}
    asyncio.run(acme_state._zertifikat_uebernehmen(order, b"cert", EMAIL, "f1"))
    assert gemerkt and gemerkt[0][0][2] == TOKEN and gemerkt[0][1]["art"] == "castle_acme_challenge"
    assert gemerkt[0][1]["bestellt_am"] == T0.isoformat()
    gemerkt.clear()
    order.pop("token_part1")
    asyncio.run(acme_state._zertifikat_uebernehmen(order, b"cert", EMAIL, "f1"))
    assert gemerkt == []


def test_vorgabe_neuinstallation_an_bestand_aus():
    import settings_store
    assert settings_store.DEFAULTS["CA_MAILS_ERSETZEN"] is True
    neu = settings_store._migrate_v9_to_v10(dict(settings_store.DEFAULTS))
    assert neu["CA_MAILS_ERSETZEN"] is True
    for kennzeichen in ({"SETUP_COMPLETE": True}, {"TENANT_ID": "t"}, {"CLIENT_ID": "c"}):
        alt = settings_store._migrate_v9_to_v10({**settings_store.DEFAULTS, **kennzeichen})
        assert alt["CA_MAILS_ERSETZEN"] is False, kennzeichen


def test_anhang_ist_eine_datei_kein_nachrichtenanhang():
    """Ein Anhang mit contentType message/rfc822 wird von Exchange zu einem Nachrichtenanhang ohne
    Inhalt. Als Datei (octet-stream, .eml) bleibt der Inhalt erhalten."""
    quelle = (Path(__file__).resolve().parent.parent / "app" / "ca_mails.py").read_text(encoding="utf-8")
    assert "message/rfc822" not in quelle.split('"type":', 1)[1].split("}", 1)[0]
    assert '"type": "application/octet-stream"' in quelle


def test_loeschen_verschiebt_nach_geloeschte_elemente_statt_graph_delete(monkeypatch):
    import httpx
    gesehen = []

    class Antwort:
        is_success, status_code = True, 201

    class Kunde:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def post(self, url, **k):
            gesehen.append(("POST", url, k.get("json")))
            return Antwort()
        async def delete(self, url, **k):
            gesehen.append(("DELETE", url, None))
            return Antwort()

    async def kopf(): return {"Authorization": "x"}
    monkeypatch.setattr(httpx, "AsyncClient", Kunde)
    monkeypatch.setattr(ca_mails, "_kopf", kopf)
    monkeypatch.setattr(ca_mails, "_ueber_ews", lambda e: False)
    assert asyncio.run(ca_mails._loeschen(EMAIL, "m1")) is True
    assert gesehen == [("POST", f"https://graph.microsoft.com/v1.0/users/{EMAIL}/messages/m1/move",
                        {"destinationId": "deleteditems"})]


# ── Fenster: ab der Bestellung, nicht ab der Bestätigung ──────────────────────

@pytest.fixture
def posteingang(welt, monkeypatch):
    """Der echte Abruf gegen einen nachgespielten Graph-Posteingang: Zeitfilter, neueste zuerst, 50 je Seite."""
    import re
    from urllib.parse import unquote
    import httpx
    echt = ORIGINAL_LISTE

    class Antwort:
        status_code = 200

        def __init__(self, d):
            self._d = d

        def json(self):
            return self._d

    class Kunde:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False

        async def get(self, url, **k):
            welt["abrufe"] = welt.get("abrufe", 0) + 1
            url = unquote(url)
            ab = re.search(r"receivedDateTime ge (\S+?)(?:&|$)", url).group(1)
            ab_nr = int((re.search(r"skip=(\d+)", url) or [0, 0])[1])
            alle = sorted((m for m in welt["mails"] if m["receivedDateTime"] >= ab),
                          key=lambda m: m["receivedDateTime"], reverse=True)
            d = {"value": alle[ab_nr:ab_nr + 50]}
            if len(alle) > ab_nr + 50:
                d["@odata.nextLink"] = f"{url.split('&skip=')[0]}&skip={ab_nr + 50}"
            return Antwort(d)

    async def kopf(): return {"Authorization": "x"}
    monkeypatch.setattr(httpx, "AsyncClient", Kunde)
    monkeypatch.setattr(ca_mails, "_kopf", kopf)
    monkeypatch.setattr(ca_mails, "_liste", echt)
    return welt


def _bestellt(w, minuten_vor_bestaetigung):
    """Zustand wie nach einer Bestellung, die erst später bestätigt wurde (T0 = Bestätigung)."""
    ca_mails.vormerken("order1", EMAIL, REF, "Certum",
                       bestellt_am=(T0 - timedelta(minutes=minuten_vor_bestaetigung)).isoformat())
    z = json.loads(ca_mails._pfad("order1").read_text())
    z["bestaetigt_am"] = T0.isoformat()
    ca_mails._speichern(z)
    ca_mails._marke("order1").write_text((T0 + timedelta(minutes=5)).isoformat())


def test_mails_70_min_vor_der_bestaetigung_werden_ersetzt(posteingang):
    _bestellt(posteingang, 71)
    fremd = "exoffffffffffffffff"
    posteingang["mails"] = [
        _mail("v1", wann=T0 - timedelta(minutes=70)), _mail("v2", wann=T0 - timedelta(minutes=69)),
        _mail("andere", betreff=f"E-mail verification - {fremd}", wann=T0 - timedelta(minutes=68)),
        _mail("absender", absender="x@certum.pl.example", wann=T0 - timedelta(minutes=68))]
    _lauf(posteingang, 41)
    assert len(posteingang["gesendet"]) == 1 and len(posteingang["gesendet"][0][2]) == 2
    assert sorted(posteingang["geloescht"]) == ["v1", "v2"]                  # fremde Referenz, fremder Absender bleiben


def test_mails_vor_der_bestellung_bleiben_unberuehrt(posteingang):
    _bestellt(posteingang, 70)
    posteingang["mails"] = [_mail("alt", wann=T0 - timedelta(minutes=90))]
    _lauf(posteingang, 10)
    assert posteingang["gesendet"] == [] and posteingang["geloescht"] == []


def test_voller_posteingang_zwischen_bestellung_und_bestaetigung(posteingang):
    _bestellt(posteingang, 3 * 24 * 60)
    posteingang["mails"] = [_mail("v1", wann=T0 - timedelta(days=3) + timedelta(minutes=1)),
                            _mail("v2", wann=T0 - timedelta(days=3) + timedelta(minutes=2))]
    posteingang["mails"] += [_mail(f"n{i}", betreff="Angebot", absender="a@firma.example",
                                   wann=T0 - timedelta(minutes=i)) for i in range(120)]
    _lauf(posteingang, 11)
    assert sorted(posteingang["geloescht"]) == ["v1", "v2"] and posteingang["abrufe"] == 3


@pytest.mark.parametrize("bestellt_am", ["", None, "kaputt", (T0 + timedelta(hours=2)).isoformat()])
def test_ohne_brauchbaren_bestellzeitpunkt_gilt_die_bestaetigung(bestellt_am):
    z = {"bestaetigt_am": T0.isoformat(), "bestellt_am": bestellt_am}
    assert ca_mails._ab(z) == T0
    assert ca_mails._ab({"bestaetigt_am": T0.isoformat()}) == T0             # Zustand aus einer älteren Fassung


def test_nachzuegler_frist_zaehlt_weiter_ab_der_bestaetigung(posteingang):
    """Drei Tage zwischen Bestellung und Bestätigung: Der Zustand darf nicht sofort als abgelaufen gelten."""
    _bestellt(posteingang, 3 * 24 * 60)
    assert _lauf(posteingang, 1) is False and _lauf(posteingang, 24 * 60 + 1) is True


def test_hub_bestellung_gibt_ihren_zeitpunkt_weiter():
    import inspect
    import hub_orders
    assert 'bestellt_am=meta.get("created", "")' in inspect.getsource(hub_orders)


def test_hub_bestellung_merkt_die_zertifizierungsstelle_nicht_das_produkt():
    import inspect
    import hub_orders
    quelle = inspect.getsource(hub_orders._bestaetigen)
    aufruf = quelle[quelle.index("ca_mails.vormerken("):]
    assert "_ca_name(" in aufruf[:260] and "_anbieter_label" not in aufruf[:260]


# ── Takt: unabhängig von der Hub-Registrierung ───────────────────────────────

def _schleife_einmal(monkeypatch):
    """Ein Durchgang der echten Schleife; alle anderen Läufe stillgelegt, Hub nicht registriert."""
    import inspect
    import re
    import hub_client
    import scheduler

    class Ende(Exception):
        pass

    def schlaf(_s):
        raise Ende
    echt = ("_loop", "_poll_hub_orders", "_ca_mails_nachholen")
    for name in set(re.findall(r"_job\('(\w+)'", inspect.getsource(scheduler._loop))):
        if name not in echt:
            monkeypatch.setattr(scheduler, name, lambda: None)
    monkeypatch.setattr(scheduler, "_should_run_daily", lambda _l: False)
    monkeypatch.setattr(scheduler, "_regelzustand_faellig", lambda _d: False)
    monkeypatch.setattr(scheduler.settings_store, "nur_notbetrieb", lambda: False)
    monkeypatch.setattr(hub_client, "cert_is_registered", lambda: False)
    monkeypatch.setattr(scheduler.time, "sleep", schlaf)
    with pytest.raises(Ende):
        scheduler._loop()


@pytest.fixture
def takt(welt, monkeypatch):
    import scheduler
    monkeypatch.setattr(ca_mails, "_zuletzt", {})
    monkeypatch.setattr(scheduler, "_last_ca_mails_run", scheduler._NIE)
    ca_mails.vormerken("acme-1", EMAIL, TOKEN, "CASTLE", art="castle_acme_challenge")
    jetzt = datetime.now(timezone.utc)
    welt["mails"] = [_mail("a1", betreff=f"ACME: {TOKEN}", absender="acme@castle.cloud", wann=jetzt)]
    return welt


def test_ohne_hub_registrierung_kommt_die_erfolgsmail(takt, monkeypatch):
    _schleife_einmal(monkeypatch)
    assert len(takt["gesendet"]) == 1 and takt["geloescht"] == ["a1"]


def test_im_takt_bleibt_eine_fremde_mail_mit_gleicher_referenz(takt, monkeypatch):
    jetzt = datetime.now(timezone.utc)
    takt["mails"] += [_mail("f1", betreff=f"ACME: {TOKEN}", absender="acme@castle.cloud.example", wann=jetzt),
                      _mail("f2", betreff=f"ACME: {TOKEN}", absender="kollege@castle.cloud", wann=jetzt)]
    _schleife_einmal(monkeypatch)
    assert takt["geloescht"] == ["a1"] and len(takt["gesendet"][0][2]) == 1


def test_im_takt_mit_schalter_aus_wird_nichts_angefasst(takt, monkeypatch):
    takt["aktiv"] = False
    _schleife_einmal(monkeypatch)
    assert takt["gesendet"] == [] and takt["geloescht"] == []
    assert ca_mails._pfad("acme-1").exists()


def test_takt_ist_kurz_und_wird_eingehalten(takt, monkeypatch):
    import scheduler
    assert scheduler._CA_MAILS_INTERVAL <= 180
    monkeypatch.setattr(scheduler, "_last_ca_mails_run", scheduler.time.monotonic())
    _schleife_einmal(monkeypatch)
    assert takt["gesendet"] == []


def test_ohne_vormerkung_kein_postfachabruf(takt, monkeypatch):
    ca_mails._pfad("acme-1").unlink()
    abrufe = []

    async def _liste(email, seit, ref=""):
        abrufe.append(email)
        return []
    monkeypatch.setattr(ca_mails, "_liste", _liste)
    _schleife_einmal(monkeypatch)
    assert abrufe == []


@pytest.mark.parametrize("alter_min, abrufe_erwartet", [(5, 2), (120, 1)])
def test_nach_der_ersten_stunde_wird_seltener_abgefragt(takt, monkeypatch, alter_min, abrufe_erwartet):
    z = json.loads(ca_mails._pfad("acme-1").read_text())
    z["bestaetigt_am"] = (datetime.now(timezone.utc) - timedelta(minutes=alter_min)).isoformat()
    ca_mails._speichern(z)
    abrufe = []

    async def _liste(email, seit, ref=""):
        abrufe.append(email)
        return []
    monkeypatch.setattr(ca_mails, "_liste", _liste)
    asyncio.run(ca_mails.nachholen())
    asyncio.run(ca_mails.nachholen())
    assert len(abrufe) == abrufe_erwartet
    for name in ca_mails._zuletzt:
        ca_mails._zuletzt[name] -= timedelta(minutes=ca_mails.RUHIG_ABSTAND_MIN)
    asyncio.run(ca_mails.nachholen())
    assert len(abrufe) == abrufe_erwartet + 1


@pytest.mark.parametrize("weg, an, inhaber, soll", [
    ("castle_acme", True, True, True), ("castle_acme", False, True, False), ("castle_acme", True, False, False),
    ("digicert_direct", True, True, False), ("assisted_manual", True, True, False)])
def test_abschlussmail_wird_nur_versprochen_wenn_sie_kommt(monkeypatch, weg, an, inhaber, soll):
    import ca_backends
    import notification
    monkeypatch.setattr(ca_mails, "aktiv", lambda: an)
    monkeypatch.setattr(notification, "mails_an_inhaber", lambda: inhaber)
    assert ca_mails.fasst_zusammen(ca_backends.get_backend(weg)) is soll


@pytest.mark.parametrize("anbieter, soll", [({"id": "certum_smime", "validation": "mailbox"}, True),
                                            ({"id": "certum_smime", "validation": "domain"}, False),
                                            ({"id": "andere", "validation": "mailbox"}, False)])
def test_nur_die_mails_von_certum_sind_beim_hub_bekannt(anbieter, soll):
    from ca_backends.hub_provider import HubProviderBackend
    assert HubProviderBackend(anbieter).ca_mails_bekannt() is soll


# ── EINE Mail: erst wenn das Zertifikat eingerichtet ist, mit den Originalen ─────────────────────────

@pytest.fixture
def inhaber(welt, monkeypatch):
    """Alles, was der Postfachinhaber bekommt, egal über welchen Weg: [(Betreff, HTML, Zahl der Anhänge)]."""
    import notification
    mails = []
    monkeypatch.setattr(ca_mails, "_versenden", lambda e, ca, a: notification.send_user_cert_ready(e, ca, a))
    monkeypatch.setattr(notification, "_graph_send", lambda an, betreff, html, attachments=None, **k: (
        mails.append((betreff, html, len(attachments or []))) or True) if an == EMAIL else True)
    monkeypatch.setattr(notification, "_should_notify", lambda k: True)
    monkeypatch.setattr(notification, "send_hub_cert_issued", lambda *a: True)
    import hub_catalog
    monkeypatch.setattr(hub_catalog, "get", lambda pid: {"id": pid, "label": "Certum S/MIME (EU), 2 Jahre", "umgebung": "prod"})
    return mails


def _eingespielt():
    import hub_orders
    hub_orders._notify_issued(EMAIL, "certum_2j", {}, "order1")


def test_eine_mail_statt_zwei(welt, inhaber):
    _vormerken(welt, eingerichtet=None)
    welt["mails"] = [_mail("m1"), _mail("m2")]
    for minute in (1, 5, 29, 31, 90):
        _lauf(welt, minute)
    assert inhaber == [] and welt["geloescht"] == ["m1", "m2"], "bestätigt, aber noch nicht eingerichtet: nichts zu melden"
    _eingespielt()
    assert inhaber == [], "die Abschlussmail sagt es"
    welt["mails"].append(_erstellt("e1"))
    _lauf(welt, 91)
    _lauf(welt, 200)
    ((betreff, html, anhaenge),) = inhaber
    assert betreff == "Dein Signaturzertifikat ist eingerichtet" and anhaenge == 3
    assert "ab sofort auf dem Mailserver digital signiert" in html and "hängen zur Information an" in html
    assert "Certum" in html and "2 Jahre" not in html and "S/MIME (EU)" not in html


def test_ohne_mails_der_stelle_kommt_die_mail_ohne_anhang(welt, inhaber, monkeypatch):
    _vormerken(welt, eingerichtet=None)
    _eingespielt()
    seit = ca_mails._eingerichtet_am({"order_id": "order1"})
    z = json.loads(ca_mails._pfad("order1").read_text())
    z["bestaetigt_am"] = seit.isoformat()
    ca_mails._speichern(z)
    for minute, zahl in ((1, 0), (9, 0), (10, 1), (12, 1)):
        asyncio.run(ca_mails._bearbeiten(json.loads(ca_mails._pfad("order1").read_text()), seit + timedelta(minutes=minute)))
        assert len(inhaber) == zahl, minute
    assert inhaber[0][2] == 0 and "auffordert" in inhaber[0][1]


@pytest.mark.parametrize("lage", ["nichts vorgemerkt", "ausgeschaltet", "ohne Zustimmung", "schon gesendet"])
def test_laeuft_hier_nichts_kommt_die_mail_sofort(welt, inhaber, lage):
    if lage != "nichts vorgemerkt":
        _vormerken(welt, eingerichtet=None)
    welt["aktiv"], welt["einwilligung"] = lage != "ausgeschaltet", lage != "ohne Zustimmung"
    if lage == "schon gesendet":
        z = json.loads(ca_mails._pfad("order1").read_text())
        z["erfolg_gesendet_am"] = "x"
        ca_mails._speichern(z)
    _eingespielt()
    assert [(b, n) for b, _, n in inhaber] == [("Dein Signaturzertifikat ist eingerichtet", 0)]
    assert "Certum" in inhaber[0][1] and "2 Jahre" not in inhaber[0][1]


def test_zustimmung_inzwischen_widerrufen_die_mail_kommt_trotzdem(welt, inhaber):
    _vormerken(welt, eingerichtet=None)
    _eingespielt()
    welt["einwilligung"] = False
    _lauf(welt, 60)
    assert inhaber == []
    assert _lauf(welt, 24 * 60 + 1) is True and len(inhaber) == 1 and not ca_mails._marke("order1").exists()


@pytest.mark.parametrize("label, name", [
    ("Certum S/MIME (EU), 2 Jahre", "Certum"), ("Certum S/MIME [TEST], 2 Jahre", "Certum (Test)"), ("SwissSign Personal S/MIME", "SwissSign"),
    ("Muster-Zertifikate, 1 Jahr", "Muster-Zertifikate"), ("Muster-Zertifikate", "Muster-Zertifikate")])
def test_name_der_zertifizierungsstelle_ohne_produkt_und_laufzeit(label, name):
    from ca_backends.hub_provider import HubProviderBackend
    assert HubProviderBackend({"id": "a", "label": label}).get_ca_name() == name
