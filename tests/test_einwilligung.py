"""Einwilligung: Das Gateway liest ein Postfach und handelt im Namen seines
Inhabers nur mit Rechtsgrund (einwilligung.py).

Das gilt für jeden Bezugsweg, auch CASTLE: Ohne Einwilligung wird weder
gelesen noch geantwortet. Diese Tests halten die Kernsperren fest: vor der Bestellung, vor jedem Lesen,
vor jeder Antwort im Namen des Inhabers.
"""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest

import config
import einwilligung


@pytest.fixture
def ablage(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    return tmp_path


# ── Modul ────────────────────────────────────────────────────────────────────

def test_erteilen_widerrufen(ablage):
    assert einwilligung.liegt_vor("a@x.example") is None
    einwilligung.erteilen("A@X.example", "admin:chefin")
    e = einwilligung.liegt_vor("a@x.example")
    assert e["von"] == "admin:chefin" and set(e["umfang"]) == {"lesen", "im_namen"}
    assert einwilligung.widerrufen("a@x.example")
    assert einwilligung.liegt_vor("a@x.example") is None


def test_neue_fassung_macht_alte_einwilligung_ungueltig(ablage, monkeypatch):
    einwilligung.erteilen("a@x.example", "nutzer")
    monkeypatch.setattr(einwilligung, "FASSUNG", einwilligung.FASSUNG + 1)
    assert einwilligung.liegt_vor("a@x.example") is None


def test_unvollstaendiger_umfang_gilt_nicht(ablage):
    einwilligung.erteilen("a@x.example", "nutzer")
    d = json.loads((ablage / "einwilligungen.json").read_text())
    d["erteilt"]["a@x.example"]["umfang"] = ["lesen"]
    (ablage / "einwilligungen.json").write_text(json.dumps(d))
    assert einwilligung.liegt_vor("a@x.example") is None


def test_datei_ist_600(ablage):
    einwilligung.erteilen("a@x.example", "nutzer")
    assert oct((ablage / "einwilligungen.json").stat().st_mode & 0o777) == "0o600"


def test_token_nur_als_hash_und_einmalig(ablage):
    token = einwilligung.anfrage_erstellen("a@x.example", "castle_acme", "2026-10-22T10:00:00Z", "admin:x")
    assert token not in (ablage / "einwilligungen.json").read_text(), "Token im Klartext gespeichert"
    # Lesen (GET) verbraucht nichts — Mail-Scanner öffnen Links vorab
    assert einwilligung.anfrage_lesen(token)["email"] == "a@x.example"
    assert einwilligung.anfrage_lesen(token)["email"] == "a@x.example"
    assert einwilligung.liegt_vor("a@x.example") is None
    a = einwilligung.anfrage_beantworten(token, zustimmung=True)
    assert a["anbieter"] == "castle_acme" and a["terms_at"]
    assert einwilligung.liegt_vor("a@x.example")["von"] == "nutzer"
    assert einwilligung.anfrage_beantworten(token, zustimmung=True) is None, "zweimal einlösbar"


def test_ablehnung_erteilt_nichts(ablage):
    token = einwilligung.anfrage_erstellen("a@x.example", "castle_acme")
    assert einwilligung.anfrage_beantworten(token, zustimmung=False)
    assert einwilligung.liegt_vor("a@x.example") is None
    assert einwilligung.anfrage_lesen(token) is None


def test_abgelaufene_anfrage_gilt_nicht(ablage, monkeypatch):
    token = einwilligung.anfrage_erstellen("a@x.example", "castle_acme")
    spaeter = datetime.now(timezone.utc) + timedelta(days=einwilligung.ANFRAGE_GUELTIG_TAGE + 1)
    monkeypatch.setattr(einwilligung, "_jetzt", lambda: spaeter)
    assert einwilligung.anfrage_lesen(token) is None
    assert einwilligung.anfrage_beantworten(token, zustimmung=True) is None
    assert einwilligung.liegt_vor("a@x.example") is None


def test_neue_anfrage_entwertet_die_alte(ablage):
    alt = einwilligung.anfrage_erstellen("a@x.example", "castle_acme")
    neu = einwilligung.anfrage_erstellen("a@x.example", "castle_acme")
    assert einwilligung.anfrage_lesen(alt) is None and einwilligung.anfrage_lesen(neu)


def test_anfrage_senden_nicht_doppelt(ablage, monkeypatch):
    import notification
    gesendet = []
    monkeypatch.setattr(notification, "send_einwilligung_anfrage",
                        lambda email, link, ca, **k: gesendet.append(link) or True)
    assert einwilligung.anfrage_senden("a@x.example", "castle_acme") is True
    assert einwilligung.anfrage_senden("a@x.example", "castle_acme") is False, "Hintergrundwege schicken keine zweite"
    assert einwilligung.anfrage_senden("a@x.example", "castle_acme", erneut=True) is True
    assert len(gesendet) == 2 and all("/einwilligung/" in l for l in gesendet)


# ── Kernsperren in acme_state ────────────────────────────────────────────────

@pytest.fixture
def smime_aktiv(monkeypatch):
    import mailbox_match
    monkeypatch.setattr(mailbox_match, "match_sender", lambda cfg, email: {"smime": True})


def test_ohne_einwilligung_keine_castle_bestellung(ablage, smime_aktiv, monkeypatch):
    import acme_state
    monkeypatch.setattr(acme_state, "get_or_create_account_key",
                        lambda email: pytest.fail("Konto/Order ohne Einwilligung angelegt"))
    with pytest.raises(acme_state.EinwilligungFehlt):
        asyncio.run(acme_state.initiate_acme_order("a@x.example", {}))


def test_mit_einwilligung_geht_es_weiter(ablage, smime_aktiv, monkeypatch):
    import acme_state

    class Weiter(Exception):
        pass

    def _schluessel(email):
        raise Weiter()
    monkeypatch.setattr(acme_state, "get_or_create_account_key", _schluessel)
    einwilligung.erteilen("a@x.example", "nutzer")
    with pytest.raises(Weiter):
        asyncio.run(acme_state.initiate_acme_order("a@x.example", {}))


def test_ohne_einwilligung_keine_antwort_im_namen(ablage, monkeypatch):
    """Auch der SMTP-Abfangweg (handler.py) und eine vor dem Widerruf angelegte
    Order antworten nicht mehr."""
    import acme_state
    gespeichert = {}
    order = {"email": "a@x.example", "status": "waiting_challenge", "token_part2": "AAAA",
             "from_address": "acme@castle.cloud", "flow_id": "t"}
    monkeypatch.setattr(acme_state, "_orders", {"a@x.example": dict(order)})
    monkeypatch.setattr(acme_state, "_save_orders", lambda: None)
    monkeypatch.setattr(acme_state, "save_order", lambda email, st: gespeichert.update(st))
    monkeypatch.setattr(acme_state, "get_or_create_account_key", lambda email: object())
    monkeypatch.setattr(acme_state, "compute_key_authorization", lambda a, b, k: "digest")

    async def _senden(*a, **kw):
        pytest.fail("Antwort im Namen des Inhabers ohne Einwilligung")
    monkeypatch.setattr(acme_state, "_send_challenge_reply", _senden)
    asyncio.run(acme_state.handle_challenge_email(dict(order), "QUFBQQ"))
    assert gespeichert.get("status") == "error" and "Einwilligung" in gespeichert.get("error", "")


def test_ohne_einwilligung_wird_das_postfach_nicht_gelesen(ablage, monkeypatch):
    """Auch ein nach Neustart wieder aufgenommener Poll (resume_pending_polls)
    liest ohne Einwilligung nicht."""
    import acme_state
    import graph_client
    gespeichert = {}
    order = {"email": "a@x.example", "status": "waiting_challenge", "flow_id": "t",
             "created": "2026-10-22T10:00:00+00:00"}
    monkeypatch.setattr(acme_state, "get_order", lambda email: dict(order))
    monkeypatch.setattr(acme_state, "save_order", lambda email, st: gespeichert.update(st))

    async def _schlafen(s):
        return None
    monkeypatch.setattr(acme_state.asyncio, "sleep", _schlafen)

    async def _token():
        pytest.fail("Graph-Token für das Lesen ohne Einwilligung geholt")
    monkeypatch.setattr(graph_client, "_acquire_token_async", _token)
    asyncio.run(acme_state._poll_mailbox_for_challenge("a@x.example"))
    assert gespeichert.get("status") == "error"


# ── Aufrufer: fragen statt scheitern ─────────────────────────────────────────

def test_sammellauf_fragt_den_inhaber(ablage, monkeypatch):
    import acme_state
    import ca_backends
    import sammelbestellung as sb
    import settings_store
    angefragt = []

    class _Castle:
        def get_name(self): return "castle_acme"
        async def initiate_renewal(self, email, cfg, extra=None):
            raise acme_state.EinwilligungFehlt("fehlt")
    monkeypatch.setattr(ca_backends, "get_backend", lambda name: _Castle())
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {} if k == "CA_USER_CONFIG" else d)
    monkeypatch.setattr(einwilligung, "anfrage_senden",
                        lambda email, anbieter, terms="", von="", erneut=False: angefragt.append((email, terms)) or True)
    r = asyncio.run(sb._eine_bestellung("a@x.example", "castle_acme", "2026-10-22T10:00:00Z"))
    assert r["ok"] is False and r.get("angefragt") is True
    assert angefragt == [("a@x.example", "2026-10-22T10:00:00Z")]
    assert r.get("grund_kurz") != "zahlung"


def test_verlaengerung_fragt_statt_still_zu_scheitern(ablage, monkeypatch):
    import acme_state
    import ca_backends
    import mailbox_match
    import scheduler
    import settings_store
    angefragt = []

    class _Castle:
        def can_auto_renew(self): return True
        async def initiate_renewal(self, email, cfg, extra=None):
            raise acme_state.EinwilligungFehlt("fehlt")
    monkeypatch.setattr(ca_backends, "get_backend", lambda name: _Castle())
    monkeypatch.setattr(mailbox_match, "match_sender", lambda cfg, email: {"smime": True})
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {} if k == "MAILBOX_CONFIG" else d)
    monkeypatch.setattr(einwilligung, "anfrage_senden",
                        lambda email, anbieter, terms="", von="", erneut=False: angefragt.append(von) or True)
    import notification
    monkeypatch.setattr(notification, "send_renewal_notification_to_user",
                        lambda **kw: pytest.fail("Upload-Mail statt Einwilligungsanfrage"))
    scheduler._automatisch_erneuern(
        "a@x.example", {}, {"backend": "castle_acme", "auto_renew": True, "notify_user": True})
    assert angefragt == ["verlaengerung"]


def test_automatik_willigt_nur_mit_bewusster_einwilligung_ein(monkeypatch):
    """Die Automatik beim Aktivieren setzt auto_confirm nicht von sich aus."""
    import sammelbestellung
    import settings_store
    from webui.routen import mailboxes
    gerufen = {}

    async def _start(weg, adressen, **kw):
        gerufen.update(kw)
        return {"ok": True}
    monkeypatch.setattr(sammelbestellung, "lauf_starten", _start)
    werte = {"SMIME_AUTO_ENROLL": True, "SMIME_AUTO_ENROLL_CA": "castle_acme",
             "SMIME_AUTO_ENROLL_EINWILLIGUNG_AT": ""}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, d))
    asyncio.run(mailboxes._auto_enrollment_anstossen(["a@x.example"]))
    assert gerufen["auto_confirm"] is False
    werte["SMIME_AUTO_ENROLL_EINWILLIGUNG_AT"] = "2026-10-22T18:00:00Z"
    asyncio.run(mailboxes._auto_enrollment_anstossen(["a@x.example"]))
    assert gerufen["auto_confirm"] is True


# ── Hub-Anbieter: erst Zustimmung, dann Bestellung (seit v1.10.40) ───────────

def _hub_backend(monkeypatch, bestellt):
    import hub_client
    from ca_backends import hub_provider
    monkeypatch.setattr(hub_client, "cert_is_registered", lambda: True)

    async def _order(email, csr, meta, provider="", ca_terms_accepted_at=""):
        bestellt.append(email)
        return {"ok": False, "error": "Test-Ende"}
    monkeypatch.setattr(hub_client, "cert_order", _order)
    return hub_provider.HubProviderBackend({"id": "certum", "available": True, "label": "Certum"})


def test_hub_bestellt_ohne_einwilligung_nicht(ablage, monkeypatch):
    """Auch der Hub-Weg bestellt erst mit Einwilligung."""
    import acme_state
    from ca_backends import hub_provider
    bestellt = []
    backend = _hub_backend(monkeypatch, bestellt)
    monkeypatch.setattr(hub_provider, "_generate_key_and_csr_pem",
                        lambda e: pytest.fail("Schlüssel ohne Einwilligung erzeugt"))
    with pytest.raises(acme_state.EinwilligungFehlt):
        asyncio.run(backend.initiate_renewal("a@x.example", {}))
    assert bestellt == []


def test_hub_bestellt_mit_einwilligung(ablage, monkeypatch):
    from ca_backends import hub_provider
    bestellt = []
    backend = _hub_backend(monkeypatch, bestellt)
    monkeypatch.setattr(hub_provider, "_generate_key_and_csr_pem", lambda e: (b"k", b"c"))
    einwilligung.erteilen("a@x.example", "nutzer")
    with pytest.raises(RuntimeError, match="Test-Ende"):
        asyncio.run(backend.initiate_renewal("a@x.example", {}))
    assert bestellt == ["a@x.example"]


def test_ankuendigung_verlangt_keinen_klick_mehr():
    """Bestellt wird nur noch mit Einwilligung, bestätigt dann das Gateway —
    die Ankündigung darf den Inhaber nicht mehr zum Klicken auffordern."""
    import usermail
    _, html = usermail.rendern("cert_pending", "erika@example.org", "Certum")
    assert "Klick in diesen Mails nichts an" in html
    assert "klicken Sie darin" not in html.lower() and "Bitte klicken" not in html


def test_sammelbestellung_beschreibt_den_weg_ohne_haken_richtig():
    """Auch der Hub-Weg fragt den Inhaber per Mail, bevor bestellt wird.
    Hinweis und Rückfrage der Sammelbestellung dürfen nicht behaupten, bei
    Hub-Anbietern klicke der Inhaber den Link der Zertifizierungsstelle."""
    from pathlib import Path
    seite = (Path(__file__).parent.parent / "app/webui/templates/smime.html").read_text("utf-8")
    assert "Link der Zertifizierungsstelle selbst" not in seite
    assert "(CASTLE) bzw." not in seite
    assert seite.count("seine Bestellung startet nach") == 2       # Hinweis + Rückfrage


# ── Ablehnung: einmal fragen genügt ──────────────────────────────────────────────────────────────────────────────────
INHABER = "a@x.example"


@pytest.fixture
def verlaengerung(ablage, monkeypatch):
    """Täglicher Lauf mit echter Einwilligung, echtem Plan und einem Weg, der die Zustimmung verlangt."""
    import aussenadresse
    import ca_backends
    import erneuerung_vorankuendigung as ev
    import ews_onprem
    import mailbox_match
    import notification
    import scheduler
    import settings_store
    werte = {"CERT_ORDER_DAYS": 14}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    monkeypatch.setattr(settings_store, "force_update", werte.update)
    monkeypatch.setattr(settings_store, "update", werte.update)
    lage = {"ablauf": "31.12.2026", "mails": []}

    class _Weg:
        def get_name(self): return "castle_acme"
        def can_auto_renew(self): return True
        def liest_postfach(self): return True
        def get_kurzname(self): return "CASTLE"
        def get_ca_name(self): return "CASTLE"
        def pruefweg(self): return "antwort"
        def ist_test(self): return False
        def ca_mails_bekannt(self): return True
        async def initiate_renewal(self, email, cfg, extra=None): einwilligung.verlangen(email)
    monkeypatch.setattr(ca_backends, "get_backend", lambda name: _Weg())
    monkeypatch.setattr(mailbox_match, "match_sender", lambda cfg, email: {"smime": True})
    monkeypatch.setattr(ews_onprem, "bezug_sperre", lambda e: "")
    monkeypatch.setattr(aussenadresse, "basis", lambda: "https://gw.example")
    monkeypatch.setattr(ev, "aktueller_ablauf", lambda e: lage["ablauf"])
    monkeypatch.setattr(scheduler, "_bestellung_offen", lambda e: "")
    monkeypatch.setattr(notification, "send_einwilligung_anfrage",
                        lambda email, link, weg, **k: lage["mails"].append(link.rsplit("/", 1)[1]) or True)

    def lauf(tage):
        return scheduler._automatisch_erneuern(INHABER, {"expiry": lage["ablauf"], "days_left": tage},
                                               {"backend": "castle_acme", "auto_renew": True, "notify_user": True})
    lage["lauf"] = lauf
    return lage


def test_nach_ablehnung_keine_taeglichen_anfragen(verlaengerung):
    assert verlaengerung["lauf"](14) == "angefragt"
    assert einwilligung.anfrage_beantworten(verlaengerung["mails"][0], zustimmung=False)
    assert einwilligung.zustand(INHABER)["zustand"] == "abgelehnt"
    # "abgelehnt" statt "": sonst bekäme der Inhaber stattdessen die Erinnerung „läuft ab“.
    assert {verlaengerung["lauf"](tage) for tage in range(13, -6, -1)} == {"abgelehnt"}
    assert len(verlaengerung["mails"]) == 1


def test_neues_zertifikat_fragt_wieder(verlaengerung):
    verlaengerung["lauf"](14)
    einwilligung.anfrage_beantworten(verlaengerung["mails"][0], zustimmung=False)
    verlaengerung["ablauf"] = "31.12.2027"
    assert einwilligung.zustand(INHABER)["zustand"] == "fehlt"
    assert verlaengerung["lauf"](14) == "angefragt" and len(verlaengerung["mails"]) == 2


def test_automatik_und_sammellauf_uebergehen_ein_nein(verlaengerung):
    verlaengerung["lauf"](14)
    einwilligung.anfrage_beantworten(verlaengerung["mails"][0], zustimmung=False)

    def uebergangen():
        for von in ("automatik", "admin:chefin"):
            einwilligung.erteilen_viele([INHABER, "b@x.example"], von)
        assert einwilligung.liegt_vor(INHABER) is None and einwilligung.liegt_vor("b@x.example")
        assert einwilligung.zustand(INHABER)["nein_am"]
    uebergangen()
    assert einwilligung.anfrage_senden(INHABER, "castle_acme") is False
    assert einwilligung.anfrage_senden(INHABER, "castle_acme", erneut=True) is True
    assert einwilligung.zustand(INHABER)["zustand"] == "angefragt"
    uebergangen()                                                  # die neue Anfrage hebt das Nein nicht auf
    assert einwilligung.offene_anfrage(INHABER), "der Sammellauf entwertet den neuen Link nicht"
    verlaengerung["ablauf"] = "31.12.2027"
    uebergangen()                                                  # ein neues Zertifikat auch nicht
    assert einwilligung.anfrage_beantworten(verlaengerung["mails"][1], zustimmung=True)
    einwilligung.widerrufen(INHABER)
    einwilligung.erteilen_viele([INHABER], "automatik")
    assert einwilligung.liegt_vor(INHABER), "mit seiner Zustimmung ist das Nein erledigt"


def test_unbeantwortete_neue_anfrage_startet_die_taeglichen_nicht_wieder(verlaengerung, monkeypatch):
    verlaengerung["lauf"](14)
    einwilligung.anfrage_beantworten(verlaengerung["mails"][0], zustimmung=False)
    einwilligung.anfrage_senden(INHABER, "castle_acme", erneut=True)
    assert verlaengerung["lauf"](13) == "angefragt"
    spaeter = einwilligung._jetzt() + einwilligung.timedelta(days=einwilligung.ANFRAGE_GUELTIG_TAGE + 1)
    monkeypatch.setattr(einwilligung, "_jetzt", lambda: spaeter)
    assert verlaengerung["lauf"](5) == "abgelehnt" and len(verlaengerung["mails"]) == 2


def test_administrator_kann_ein_nein_uebergehen_und_es_steht_im_protokoll(verlaengerung, caplog):
    from starlette.testclient import TestClient
    from webui import app as wa
    from webui.routen import smime as rs
    einwilligung.anfrage_beantworten(einwilligung.anfrage_erstellen(INHABER, "castle_acme"), zustimmung=False)
    wa.app.dependency_overrides[rs._require_admin] = lambda: "chefin"
    try:
        with TestClient(wa.app) as c:
            r = c.post("/api/smime/einwilligung/" + INHABER, json={"aktion": "admin"})
    finally:
        wa.app.dependency_overrides.pop(rs._require_admin, None)
    assert r.json()["zustand"] == "erteilt" and einwilligung.liegt_vor(INHABER)["von"] == "admin:chefin"
    zeile, = [x.getMessage() for x in caplog.records if "obwohl der Postfachinhaber" in x.getMessage()]
    assert INHABER in zeile and "admin:chefin" in zeile
    assert "nein_am" not in einwilligung.zustand(INHABER)


def test_ohne_zertifikat_gilt_die_ablehnung_bis_es_eines_gibt(verlaengerung):
    verlaengerung["ablauf"] = ""
    einwilligung.anfrage_beantworten(einwilligung.anfrage_erstellen(INHABER, "castle_acme"), zustimmung=False)
    assert einwilligung.anfrage_senden(INHABER, "castle_acme") is False


def test_sammellauf_fragt_nach_ablehnung_nicht_noch_einmal(verlaengerung):
    import sammelbestellung as sb
    einwilligung.anfrage_beantworten(einwilligung.anfrage_erstellen(INHABER, "castle_acme"), zustimmung=False)
    r = asyncio.run(sb._eine_bestellung(INHABER, "castle_acme", ""))
    assert r["ok"] is False and "abgelehnt" in r["grund"] and not r.get("angefragt") and verlaengerung["mails"] == []


def test_ablehnen_auf_der_seite_meldet_es_der_verwaltung_einmal(verlaengerung, monkeypatch):
    from starlette.testclient import TestClient
    import notification
    from webui import app as wa
    gesendet = []
    monkeypatch.setattr(notification, "_get_notify_to", lambda: ["it@x.example"])
    monkeypatch.setattr(notification, "_graph_send", lambda an, betreff, html, **kw: gesendet.append((an, betreff, html)) or True)
    seite = "/einwilligung/" + einwilligung.anfrage_erstellen(INHABER, "castle_acme")
    with TestClient(wa.app) as c:
        assert "Abgelehnt" in c.post(seite, data={"antwort": "nein"}).text
        c.post(seite, data={"antwort": "nein"})
    ((an, betreff, html),) = [g for g in gesendet if "abgelehnt" in g[1]]
    assert an == ["it@x.example"] and INHABER in betreff and "31.12.2026" in html and "CASTLE" in html


# ── Ankündigung der Verlängerung und Anfrage sind EINE Mail ──────────────────────────────────────────────────────────
@pytest.fixture
def ankuendigung(verlaengerung, monkeypatch):
    """Ablauf in 28 Tagen, Bestellung 14 Tage davor; `tag(n)` ist der Tageslauf n Tage nach der Ankündigung."""
    import ca_backends
    start = datetime.now(timezone.utc)
    verlaengerung["ablauf"] = (datetime.now() + timedelta(days=28)).strftime("%d.%m.%Y")
    verlaengerung["ab"] = (datetime.now() + timedelta(days=14)).strftime("%d.%m.%Y")
    verlaengerung["bestellt"] = []

    async def bestellen(self, email, cfg, extra=None):
        einwilligung.verlangen(email)
        verlaengerung["bestellt"].append(email)
    monkeypatch.setattr(type(ca_backends.get_backend("x")), "initiate_renewal", bestellen)

    def tag(n):
        # der Lauf startet nie auf die Sekunde gleich: am Bestelltag ein paar Minuten später
        monkeypatch.setattr(einwilligung, "_jetzt", lambda: start + timedelta(days=n, minutes=5 if n else 0))
        return verlaengerung["lauf"](28 - n)
    verlaengerung["tag"] = tag
    return verlaengerung


def test_eine_mail_statt_ankuendigung_und_anfrage(ankuendigung):
    assert ankuendigung["tag"](0) == "angekuendigt"
    assert {ankuendigung["tag"](n) for n in range(1, 14)} == {"wartet"}
    assert ankuendigung["tag"](14) == "angefragt", "am Bestelltag gilt die Anfrage noch"
    assert len(ankuendigung["mails"]) == 1
    for n in range(15, 40):
        ankuendigung["tag"](n)
    assert len(ankuendigung["mails"]) == 3, "danach je abgelaufener Anfrage eine neue, keine tägliche"


def test_anfrage_gilt_ueber_den_bestelltag(ankuendigung):
    ankuendigung["tag"](0)
    a = einwilligung.offene_anfrage(INHABER)
    assert (datetime.fromisoformat(a["ablauf"]) - datetime.fromisoformat(a["erstellt"])).days == 15
    assert a["bestellung_ab"] == ankuendigung["ab"]


def test_zustimmung_zur_ankuendigung_bestellt_erst_am_bestelltag(ankuendigung):
    from starlette.testclient import TestClient
    from webui import app as wa
    ankuendigung["tag"](0)
    with TestClient(wa.app) as c:
        r = c.post("/einwilligung/" + ankuendigung["mails"][0], data={"antwort": "ja"})
    assert f"ab dem <strong>{ankuendigung['ab']}</strong> verlängert" in r.text and "jetzt beantragt" not in r.text
    assert ankuendigung["bestellt"] == [] and ankuendigung["tag"](13) == "wartet"
    assert ankuendigung["tag"](14) == "bestellt" and ankuendigung["bestellt"] == [INHABER]


def test_ablehnen_der_ankuendigung_beendet_alles(ankuendigung):
    ankuendigung["tag"](0)
    einwilligung.anfrage_beantworten(ankuendigung["mails"][0], zustimmung=False)
    assert {ankuendigung["tag"](n) for n in range(14, 40)} == {"abgelehnt"}
    assert len(ankuendigung["mails"]) == 1 and ankuendigung["bestellt"] == []


def test_gescheiterter_versand_blockiert_die_naechste_anfrage_nicht(ankuendigung, monkeypatch):
    import notification
    echt = notification.send_einwilligung_anfrage
    monkeypatch.setattr(notification, "send_einwilligung_anfrage", lambda *a, **k: False)
    ankuendigung["tag"](0)
    assert einwilligung.offene_anfrage(INHABER) is None, "niemand hat den Link"
    monkeypatch.setattr(notification, "send_einwilligung_anfrage", echt)
    assert ankuendigung["tag"](14) == "angefragt" and len(ankuendigung["mails"]) == 1


def test_die_eine_mail_nennt_ablauf_bestelltag_und_frist(ablage, monkeypatch):
    import ca_backends
    import notification
    post = []
    monkeypatch.setattr(notification, "_graph_send", lambda an, betreff, html, **k: post.append((betreff, html)) or True)
    weg = ca_backends.get_backend("castle_acme")
    notification.send_einwilligung_anfrage(INHABER, "https://gw.example/einwilligung/t", weg, gueltig_bis="09.01.2027",
                                           ablauf="22.01.2027", ab="08.01.2027")
    notification.send_einwilligung_anfrage(INHABER, "https://gw.example/einwilligung/t", weg, gueltig_bis="10.01.2027")
    verlaengern, neu = (h for _, h in post)
    assert all(d in verlaengern for d in ("22.01.2027", "08.01.2027", "09.01.2027")) and "verlängern" in verlaengern
    assert "Ansehen und entscheiden" in verlaengern and "abschalten" not in verlaengern
    assert "ein S/MIME-Zertifikat einrichten" in neu and "10.01.2027" in neu and "läuft am" not in neu
    assert all("Der Link führt zu gw.example und gilt bis zum" in h for h in (verlaengern, neu))


# ── Der Inhaber widerruft selbst (eigene Seite) ──────────────────────────────────────────────────────────────────────
@pytest.fixture
def selbst(verlaengerung, monkeypatch):
    """Angemeldet als INHABER auf der eigenen Seite, mit einem zweiten Postfach daneben."""
    from starlette.testclient import TestClient
    import notification
    import settings_store
    from webui import app as wa
    from webui.routen import selfservice as ss
    lage = verlaengerung
    werte = {"SELF_SERVICE_ENABLED": True, "CERT_ORDER_DAYS": 14,
             "MAILBOX_CONFIG": {"g1": {"primary": INHABER, "smime": True}, "g2": {"primary": "b@x.example", "smime": True}}}
    lage["werte"] = werte
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    monkeypatch.setattr(ss.mailbox_match, "match_sender_key", lambda cfg, e: next((k for k, v in cfg.items() if v["primary"] == e), None))
    lage["post"] = []
    monkeypatch.setattr(notification, "_get_notify_to", lambda: "it@x.example")
    monkeypatch.setattr(notification, "_graph_send", lambda an, betreff, html, **k: lage["post"].append((an, betreff)) or True)
    wa.app.dependency_overrides[ss._require_self] = lambda: INHABER
    lage["client"] = TestClient(wa.app)
    yield lage
    wa.app.dependency_overrides.pop(ss._require_self, None)


WEG = "/api/self/zustimmung/widerrufen"


@pytest.mark.parametrize("von", ["nutzer", "admin:chefin", "automatik"])
def test_selbst_widerrufen_beendet_jede_automatik(selbst, von):
    einwilligung.erteilen(INHABER, von)
    einwilligung.erteilen("b@x.example", "nutzer")
    d = selbst["client"].post(WEG).json()
    assert d["ok"] and d["zustimmung"]["widerrufen_am"]
    z = einwilligung.zustand(INHABER)
    assert einwilligung.liegt_vor(INHABER) is None and z["nein_art"] == "widerrufen"
    assert einwilligung.liegt_vor("b@x.example"), "nur das eigene Postfach"
    # Weder Verlängerung noch Nachfrage noch Automatik und Sammellauf.
    assert {selbst["lauf"](t) for t in (14, 7, 1, 0)} == {"abgelehnt"} and selbst["mails"] == []
    einwilligung.erteilen_viele([INHABER], "automatik")
    assert einwilligung.liegt_vor(INHABER) is None
    assert [b for _, b in selbst["post"]] == [f"S/MIME: {INHABER} hat die Zustimmung widerrufen"]


def test_nach_dem_widerruf_kann_die_verwaltung_neu_fragen_oder_einwilligen(selbst, caplog):
    einwilligung.erteilen(INHABER, "nutzer")
    selbst["client"].post(WEG)
    assert einwilligung.anfrage_senden(INHABER, "castle_acme", erneut=True)
    einwilligung.anfrage_beantworten(selbst["mails"][0], zustimmung=True)
    assert einwilligung.liegt_vor(INHABER)["von"] == "nutzer" and "nein_am" not in einwilligung.zustand(INHABER)
    selbst["client"].post(WEG)
    einwilligung.erteilen(INHABER, "admin:chefin")
    assert "widerrufen hat" in caplog.text and einwilligung.liegt_vor(INHABER)["von"] == "admin:chefin"


def test_widerruf_ohne_zustimmung_vermerkt_und_meldet_nichts(selbst):
    assert selbst["client"].post(WEG).json()["zustimmung"] is None
    assert selbst["post"] == [] and einwilligung.zustand(INHABER) == {"zustand": "fehlt"}


def test_widerrufen_nur_wenn_die_seite_freigeschaltet_ist(selbst):
    einwilligung.erteilen(INHABER, "nutzer")
    selbst["werte"]["SELF_SERVICE_ENABLED"] = False
    assert selbst["client"].post(WEG).status_code == 403 and einwilligung.liegt_vor(INHABER)


def test_widerruf_verlangt_eine_anmeldung(ablage):
    from starlette.testclient import TestClient
    from webui import app as wa
    einwilligung.erteilen(INHABER, "nutzer")
    r = TestClient(wa.app).post(WEG, json={"email": INHABER}, follow_redirects=False)
    assert r.status_code in (401, 403) and einwilligung.liegt_vor(INHABER)


def test_bestehende_zustimmungen_gelten_mit_den_neuen_texten_weiter(ablage):
    """Umfang und Fassung bleiben: Sonst stünde bis zur neuen Zustimmung jede Verlängerung still."""
    assert (einwilligung.FASSUNG, einwilligung.UMFANG) == (1, ("lesen", "im_namen"))
