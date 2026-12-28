"""Ankündigung der automatischen Verlängerung mit Link zum Abwählen (v1.12.116).

Ablauf: 28 Tage vor Ablauf ankündigen, 14 Tage davor (CERT_ORDER_DAYS) bestellen. Empfänger: Verwaltung bei Einwilligung des Inhabers (abschaltbar
über NOTIFY_RENEWAL_NOTICE), sonst der Inhaber mit der Anfrage um Zustimmung (test_einwilligung.py). Abwählen per POST.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).parent))

import settings_store  # noqa: E402

CERT = {"email": "a@x.example", "expiry": "31.12.2026", "days_left": 25}


@pytest.fixture
def welt(monkeypatch):
    werte = {"CERT_ORDER_DAYS": 14, "MAILBOX_CONFIG": {},
             "CA_USER_CONFIG": {"a@x.example": {"backend": "hub:certum", "auto_renew": True}}}
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte[k] if k in werte else alt(k, *a, **kw))
    monkeypatch.setattr(settings_store, "force_update", lambda d: werte.update(d))
    monkeypatch.setattr(settings_store, "update", lambda d: werte.update(d))
    import ca_backends
    import mailbox_match
    import notification
    import einwilligung
    import scheduler
    welt.bestellt, welt.mails = [], []

    class _B:
        def get_name(self): return "hub:certum"
        def get_label(self): return "Certum"
        def get_kurzname(self): return "Certum"
        def get_ca_name(self): return "Certum"
        def can_auto_renew(self): return True
        def liest_postfach(self): return True
        async def initiate_renewal(self, email, cfg, extra=None):
            welt.bestellt.append(email)
            return True
    monkeypatch.setattr(ca_backends, "get_backend", lambda n: _B())
    monkeypatch.setattr(mailbox_match, "match_sender", lambda c, e: {"smime": True})
    monkeypatch.setattr(notification, "_graph_send", lambda to, betreff, html: welt.mails.append((to, betreff, html)) or True)
    monkeypatch.setattr(notification, "_get_notify_to", lambda: "it@x.example")
    monkeypatch.setattr(notification, "send_renewal_notification_to_user", lambda **kw: True)
    monkeypatch.setattr(einwilligung, "liegt_vor", lambda email: welt.einwilligung)
    monkeypatch.setattr(scheduler, "_web_schleife", None)
    welt.offen = ""
    monkeypatch.setattr(scheduler, "_bestellung_offen", lambda email: welt.offen)
    # Aktuelles Standard-Zertifikat = das angekündigte (Abwahl-Link prüft das).
    import smime_store
    monkeypatch.setattr(smime_store, "list_user_certs",
                        lambda email: [{"is_default": True, "expiry": welt.ablauf}])
    welt.ablauf = "31.12.2026"
    welt.einwilligung = {"von": "admin"}
    welt.werte = werte
    return welt


def _lauf(tage, **mehr):
    """Der Tageslauf, wenn das Zertifikat noch `tage` Tage gilt."""
    import scheduler
    return scheduler._automatisch_erneuern("a@x.example", {**CERT, "days_left": tage, **mehr},
                                           settings_store.get("CA_USER_CONFIG")["a@x.example"])


def _neuer_tag(welt, tage=1):
    """Den letzten Versuch zurückdatieren, als wären `tage` Tage vergangen."""
    from datetime import datetime, timedelta
    e = welt.werte["_ERNEUERUNG_ANGEKUENDIGT"]["a@x.example"]
    e["zuletzt"] = (datetime.now() - timedelta(days=tage)).strftime("%Y-%m-%d")


def test_erst_ankuendigen_dann_bestellen(welt):
    _lauf(25)
    assert welt.bestellt == []
    assert [m[0] for m in welt.mails] == ["it@x.example"]                   # Einwilligung → Verwaltung
    assert "/erneuerung/abwahl/" in welt.mails[0][2]
    assert "17.12.2026" in welt.mails[0][1]                            # Bestellung ab: Ablauf − 14 Tage
    _lauf(25)                                                          # Neustart am selben Tag: dieselbe Schwelle
    assert welt.bestellt == [] and len(welt.mails) == 1
    _lauf(14)
    assert welt.bestellt == ["a@x.example"]
    assert welt.werte["_ERNEUERUNG_ANGEKUENDIGT"]["a@x.example"]["bestellt_am"]   # markiert, nicht gelöscht
    # Ist die Bestellung noch offen (Hub wartet auf Bestätigung),
    # darf die nächste Schwelle weder erneut ankündigen noch erneut bestellen.
    welt.offen = "offene Bestellung 42 bei hub:certum"
    _lauf(7)
    _lauf(1)
    assert welt.bestellt == ["a@x.example"] and len(welt.mails) == 1
    # Erledigt sich die Bestellung ohne Zertifikat (abgelehnt): neu bestellen,
    # aber NICHT erneut ankündigen.
    welt.offen = ""
    _lauf(1)                                                           # derselbe Tag, auch nach einem Neustart
    assert welt.bestellt == ["a@x.example"]
    _neuer_tag(welt)
    _lauf(1)
    assert welt.bestellt == ["a@x.example", "a@x.example"] and len(welt.mails) == 1


def test_bezugsweg_ohne_zustimmung_kuendigt_nur_der_verwaltung_an(welt, monkeypatch):
    """Der Inhaber hat dort nichts zu entscheiden; abschalten kann die Verwaltung über den Link."""
    import ca_backends
    monkeypatch.setattr(type(ca_backends.get_backend("x")), "liest_postfach", lambda self: False)
    weg = ca_backends.get_backend("x")
    monkeypatch.setattr(ca_backends, "get_backend", lambda n: weg)
    welt.einwilligung = None
    _lauf(25)
    assert [m[0] for m in welt.mails] == ["it@x.example"] and "/erneuerung/abwahl/" in welt.mails[0][2]


def test_schalter_aus_keine_mail_aber_frist_bleibt(welt):
    welt.werte["NOTIFY_RENEWAL_NOTICE"] = False
    _lauf(25)
    assert welt.mails == [] and welt.bestellt == []
    _lauf(14)
    assert welt.bestellt == ["a@x.example"]


@pytest.mark.parametrize("tage", [14, 10, 3, 0])
def test_spaet_eingeschaltet_bestellt_sofort_ohne_ankuendigung(welt, tage):
    assert _lauf(tage) == "bestellt"
    assert welt.bestellt == ["a@x.example"] and welt.mails == []


def test_neustart_nach_der_ankuendigung_bestellt_nicht_frueher(welt):
    """Die Frist zum Abwählen steht in den Einstellungen, nicht im Speicher."""
    _lauf(20)
    import scheduler
    scheduler._user_notif_sent.clear()
    assert _lauf(20) == "wartet" and _lauf(15) == "wartet"
    assert welt.bestellt == [] and len(welt.mails) == 1


def test_neustart_nach_dem_versuch_bestellt_nicht_doppelt(welt):
    assert _lauf(10) == "bestellt"
    assert _lauf(10) == "wartet"
    _neuer_tag(welt, 6)
    assert _lauf(4) == "wartet", "unter einer Woche, und das Ende ist noch nicht nah"
    _neuer_tag(welt, 1)
    assert _lauf(3) == "bestellt", "in den letzten drei Tagen täglich"


def test_versuche_haben_eine_obergrenze(welt):
    import erneuerung_vorankuendigung as ev
    for _ in range(ev.VERSUCHE_MAX + 5):
        _lauf(0)
        _neuer_tag(welt)
    assert len(welt.bestellt) == ev.VERSUCHE_MAX


def test_andere_frist_verschiebt_eine_verschickte_ankuendigung_nicht(welt):
    _lauf(20)
    welt.werte["CERT_ORDER_DAYS"] = 30
    assert _lauf(18) == "wartet", "angekündigt war Tag 14, bis dahin darf abgewählt werden"
    assert _lauf(14) == "bestellt"


def test_eigene_frist(welt):
    welt.werte["CERT_ORDER_DAYS"] = 5
    assert _lauf(20) == "wartet" and _lauf(19) == "angekuendigt" and _lauf(6) == "wartet" and _lauf(5) == "bestellt"
    assert "26.12.2026" in welt.mails[0][1]


def test_fehlende_einwilligung_verbraucht_keinen_versuch(welt, monkeypatch):
    """Erst gefragt, dann eingewilligt: Es wird sofort bestellt, nicht erst nach einer Woche."""
    import acme_state
    import ca_backends
    import einwilligung
    import scheduler
    import smime_store
    angefragt = []
    weg = ca_backends.get_backend("x")

    async def bestellen(self, email, cfg, extra=None):
        if not welt.einwilligung:
            raise acme_state.EinwilligungFehlt("fehlt")
        welt.bestellt.append(email)
        return True
    monkeypatch.setattr(type(weg), "initiate_renewal", bestellen)
    monkeypatch.setattr(ca_backends, "get_backend", lambda n: weg)
    monkeypatch.setattr(einwilligung, "anfrage_senden", lambda *a, **kw: not angefragt and (angefragt.append(a[0]) or True))
    monkeypatch.setattr(einwilligung, "offene_anfrage", lambda e: {"email": e} if angefragt else None)
    monkeypatch.setattr(smime_store, "list_user_certs", lambda e: [{**CERT, "days_left": 10, "is_default": True}])
    welt.einwilligung = None
    assert scheduler.gleich_erneuern("a@x.example") == "angefragt"
    assert scheduler.gleich_erneuern("a@x.example") == "angefragt" and angefragt == ["a@x.example"]
    assert welt.bestellt == []
    welt.einwilligung = {"von": "admin"}
    assert scheduler.gleich_erneuern("a@x.example") == "bestellt"
    assert scheduler.gleich_erneuern("a@x.example") == "wartet" and welt.bestellt == ["a@x.example"]


def test_einschalten_mit_langer_restlaufzeit_tut_nichts(welt, monkeypatch):
    import scheduler
    import smime_store
    monkeypatch.setattr(smime_store, "list_user_certs", lambda e: [{**CERT, "days_left": 20, "is_default": True}])
    assert scheduler.gleich_erneuern("a@x.example") == "" and welt.mails == [] and welt.bestellt == []


@pytest.mark.parametrize("alt, neu", [([30, 14, 7, 1], 14), ([20, 5], 5), ([7], 7), ([200, 100], 60), (None, None), ([], None)])
def test_uebernahme_der_alten_stufen(alt, neu):
    daten = {} if alt is None else {"CERT_RENEWAL_THRESHOLDS": alt}
    assert settings_store._migrate_v12_to_v13(daten) == ({} if neu is None else {"CERT_ORDER_DAYS": neu})


def test_abwahl_get_aendert_nichts_post_schaltet_ab(welt):
    import re
    from fastapi.testclient import TestClient
    from webui.app import app
    _lauf(25)
    token = re.search(r"/erneuerung/abwahl/([A-Za-z0-9_\-]+)", welt.mails[0][2]).group(1)
    c = TestClient(app)
    r = c.get(f"/erneuerung/abwahl/{token}")
    assert r.status_code == 200 and "Verlängerung abschalten" in r.text
    assert welt.werte["CA_USER_CONFIG"]["a@x.example"]["auto_renew"] is True   # GET ändert nichts
    r = c.post(f"/erneuerung/abwahl/{token}")
    assert "Abgeschaltet" in r.text
    assert welt.werte["CA_USER_CONFIG"]["a@x.example"]["auto_renew"] is False
    assert "nicht mehr gültig" in c.post(f"/erneuerung/abwahl/{token}").text  # einmalig
    _lauf(14)
    assert welt.bestellt == []                                         # abgewählt: keine Bestellung


def test_falsches_merkmal_ist_ungueltig(welt):
    from fastapi.testclient import TestClient
    from webui.app import app
    _lauf(25)
    r = TestClient(app).post("/erneuerung/abwahl/falsch")
    assert "nicht mehr gültig" in r.text
    assert welt.werte["CA_USER_CONFIG"]["a@x.example"]["auto_renew"] is True


def test_abwahl_link_gilt_nur_fuer_das_aktuelle_zertifikat(welt):
    """Wurde inzwischen (auch von Hand) ein neues Zertifikat eingespielt, darf
    ein später Klick die Verlängerung des NEUEN nicht abschalten."""
    import erneuerung_vorankuendigung as ev
    _lauf(25)
    token = welt.mails[0][2].split("/erneuerung/abwahl/")[1].split('"')[0]
    assert ev.abwahl_lesen(token) is not None
    welt.ablauf = "31.12.2027"                                  # neues Zertifikat ist Standard
    assert ev.abwahl_lesen(token) is None and ev.abwahl_ausfuehren(token) is None
    assert welt.werte["CA_USER_CONFIG"]["a@x.example"]["auto_renew"] is True


def test_bestellung_offen_erkennt_hub_und_castle(monkeypatch):
    from datetime import datetime, timedelta, timezone
    import acme_state
    import hub_orders
    import scheduler
    monkeypatch.setattr(hub_orders, "list_pending", lambda: [{"order_id": "42", "email": "A@x.example", "provider": "hub:certum"}])
    monkeypatch.setattr(acme_state, "get_order", lambda e: None)
    assert "42" in scheduler._bestellung_offen("a@x.example")
    assert scheduler._bestellung_offen("b@x.example") == ""
    monkeypatch.setattr(hub_orders, "list_pending", lambda: [])
    jetzt = datetime.now(timezone.utc)
    monkeypatch.setattr(acme_state, "get_order", lambda e: {"status": "validating", "created": jetzt.isoformat()})
    assert "CASTLE" in scheduler._bestellung_offen("a@x.example")
    # Hängender Auftrag von vorgestern blockiert nicht für immer
    monkeypatch.setattr(acme_state, "get_order",
                        lambda e: {"status": "validating", "created": (jetzt - timedelta(days=2)).isoformat()})
    assert scheduler._bestellung_offen("a@x.example") == ""
    monkeypatch.setattr(acme_state, "get_order", lambda e: {"status": "error", "created": jetzt.isoformat()})
    assert scheduler._bestellung_offen("a@x.example") == ""


def test_widerrufenes_standardzertifikat_wird_sofort_bestellt(welt):
    """Mit widerrufenem Standard wird nicht mehr signiert — keine
    Ankündigungsfrist, sofort bestellen."""
    _lauf(200, widerrufen={"grund": "x"})
    assert welt.bestellt == ["a@x.example"] and welt.mails == []


def test_abnahme_zaehlt_notify_user_als_entschieden(monkeypatch):
    import abnahme
    werte = {"CA_USER_CONFIG": {"a@x.example": {"backend": "castle_acme", "notify_user": True},
                                "b@x.example": {"backend": "castle_acme"}}}
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte.get(k))
    p = abnahme._erneuerung_unentschieden()
    assert "b@x.example" in p["befund"] and "a@x.example" not in p["befund"]
