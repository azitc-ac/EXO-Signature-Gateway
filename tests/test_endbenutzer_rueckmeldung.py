"""Was der Postfachnutzer verlässt: Die Abwesenheit leert keinen Text, der Portal-Code führt weiter, Meldungen nennen die Mail."""
import asyncio
import email
import email.policy
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import abwesenheit
import handler
import portal_store
import settings_store
import smime_store
from webui.app import app
from webui.deps import _require_self
from webui.routen import selfservice as route
from test_ui_browser import browser, seite, server  # noqa: E402,F401

ICH = "erika@firma.at"


@pytest.fixture
def abw(monkeypatch, tmp_path):
    """Selbstbedienung ohne Netz. `lage`: {"exchange": Stand, "vorlage": Name, "geschrieben": [(intern, extern, status)]}"""
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store._data.update({"SELF_SERVICE_ENABLED": True, "ABWESENHEIT_AKTIV": True, "MAILBOX_CONFIG": {ICH: {"primary": ICH, "sig": True}}})
    lage = {"exchange": {"status": "disabled", "internalReplyMessage": "<p>Mich vertritt Max.</p>", "externalReplyMessage": "<p>Extern</p>"},
            "vorlage": "", "geschrieben": []}

    async def lesen(upn, token):
        return "ok", lage["exchange"]

    async def setzen(upn, token, setting, html, html_extern=None, status=None, start=None, ende=None):
        lage["geschrieben"].append((html, html_extern, status))

    async def token():
        return "t"

    async def rendern(*a, **k):
        return "<p>Vorlage</p>", "<p>Vorlage</p>", "Vorlage"
    monkeypatch.setattr(abwesenheit, "_get_setting", lesen)
    monkeypatch.setattr(abwesenheit, "_patch_setting", setzen)
    monkeypatch.setattr(route.graph_client, "_acquire_token_async", token)
    monkeypatch.setattr(route, "_effektive_vorlagen", lambda e: (lage["vorlage"], ""))
    monkeypatch.setattr(route, "_render_oof_fuer", rendern)
    app.dependency_overrides[_require_self] = lambda: ICH
    lage["senden"] = lambda **k: TestClient(app).post("/api/self/save", json={"bereich": "abwesenheit", **k})
    yield lage
    app.dependency_overrides.pop(_require_self, None)


@pytest.mark.parametrize("status", ["disabled", "alwaysEnabled"])
def test_ohne_vorlage_bleibt_der_eigene_text(abw, status):
    assert abw["senden"](oof_status=status).status_code == 200
    assert abw["geschrieben"] == [("<p>Mich vertritt Max.</p>", "<p>Extern</p>", status)]


def test_mit_vorlage_gilt_die_vorlage(abw):
    abw["vorlage"] = "Abwesenheit"
    assert abw["senden"](oof_status="alwaysEnabled").status_code == 200 and abw["geschrieben"][0][0] == "<p>Vorlage</p>"


@pytest.mark.parametrize("leer", ["", "<html><head></head><body>\r\n<div>&nbsp;</div></body></html>"])
def test_ohne_jeden_text_laesst_sie_sich_nicht_einschalten(abw, leer):
    abw["exchange"].update(internalReplyMessage=leer, externalReplyMessage=leer)
    r = abw["senden"](oof_status="alwaysEnabled")
    assert r.status_code == 400 and "kein Antworttext" in r.json()["detail"] and not abw["geschrieben"]
    assert abw["senden"](oof_status="disabled").status_code == 200, "ausschalten geht immer"


def test_vergangener_zeitraum_wird_abgelehnt(abw):
    tag = lambda n: (datetime.now(timezone.utc) + timedelta(days=n)).strftime("%Y-%m-%d")
    r = abw["senden"](oof_status="scheduled", oof_start=tag(-20), oof_ende=tag(-3))
    assert r.status_code == 400 and "schon vorbei" in r.json()["detail"] and not abw["geschrieben"]
    assert abw["senden"](oof_status="scheduled", oof_start=tag(-3), oof_ende=tag(2)).status_code == 200, "läuft gerade"


# ── Portal ───────────────────────────────────────────────────────────────────

@pytest.fixture
def portal(monkeypatch, tmp_path):
    import notification
    monkeypatch.setattr(portal_store, "_DB_PATH", tmp_path / "portal.db")
    monkeypatch.setattr(portal_store, "_BLOB_DIR", tmp_path / "blobs")
    (tmp_path / "blobs").mkdir()
    codes = []
    monkeypatch.setattr(notification, "send_portal_otp", lambda m, code: codes.append(code) or True)
    t, _k = portal_store.create_message(ICH, "Erika", "gast@partner.example", "B", {"html": "x"})
    return TestClient(app), t, codes


def test_nach_dem_neuladen_ist_das_feld_fuer_den_gueltigen_code_da(portal):
    c, t, codes = portal
    stand = lambda: c.get(f"/api/portal/message/{t}").json()["detail"]
    assert stand()["otp_required"] and stand()["eingabe"] is False
    assert c.post(f"/api/portal/otp/{t}").status_code == 200
    assert stand()["eingabe"] is True, "gleich nach dem Neuladen, ohne noch einen Klick"
    r = c.post(f"/api/portal/otp/{t}")
    assert r.status_code == 429 and r.json()["detail"]["eingabe"] is True and "gilt noch" in r.json()["detail"]["text"]
    assert c.post(f"/api/portal/verify/{t}", json={"code": codes[0]}).status_code == 200


def test_nach_zu_vielen_falschen_codes_hilft_nur_ein_neuer(portal):
    c, t, codes = portal
    c.post(f"/api/portal/otp/{t}")
    falsch = "000000" if codes[0] != "000000" else "111111"
    texte = [c.post(f"/api/portal/verify/{t}", json={"code": falsch}).json()["detail"] for _ in range(portal_store.OTP_MAX_ATTEMPTS)]
    assert "stimmt nicht" in texte[0] and "neuen an" in texte[-1]
    r = c.post(f"/api/portal/verify/{t}", json={"code": codes[0]})
    assert r.status_code == 403 and "neuen an" in r.json()["detail"]
    assert c.post(f"/api/portal/otp/{t}").json()["detail"]["eingabe"] is False


# ── Zertifikatsdatei ─────────────────────────────────────────────────────────

def test_falsche_datei_und_falsches_kennwort_sind_verschiedene_meldungen():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.serialization import pkcs12
    from test_smime_store import _cert
    k, c = _cert("x")
    p12 = pkcs12.serialize_key_and_certificates(b"x", k, c, None, serialization.BestAvailableEncryption(b"richtig"))
    for daten, kennwort, text in ((b"\xff\xd8\xff\xe0" + b"0" * 500, "x", "keine Zertifikatsdatei"), (b"", "", "keine Zertifikatsdatei"),
                                  (p12, "falsch", "passt nicht"), (p12, "", "braucht ein Passwort")):
        with pytest.raises(ValueError, match=text):
            smime_store.store_p12_slot(ICH, daten, kennwort)


# ── Meldung an den Absender ──────────────────────────────────────────────────

def test_meldung_nennt_betreff_und_empfaenger(monkeypatch):
    import graph_reinject
    texte = []
    monkeypatch.setattr(handler, "_ist_eigener_absender", lambda a: True)
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "graph")
    monkeypatch.setattr(graph_reinject, "send_via_graph_mime", lambda a, b, roh, *r: texte.append(
        email.message_from_bytes(roh, policy=email.policy.default).get_content()) or True)
    betreff = email.header.Header("Rahmenvertrag für 2027", "utf-8").encode()
    umschlag = SimpleNamespace(mail_from=ICH, rcpt_tos=["kunde@partner.example"], content=f"Subject: {betreff}\r\nTo: x\r\n\r\nText".encode())

    class H(handler.SignatureHandler if hasattr(handler, "SignatureHandler") else object):
        def __init__(self):
            pass

        async def _handle_DATA(self, server, session, envelope):
            handler._send_ndr(envelope.mail_from, ["kunde@partner.example"])
            return "250 OK"
    monkeypatch.setattr(handler.bilanz, "PRUEFUNG", False)
    monkeypatch.setattr(handler.held_mails, "voll_grund_gemerkt", lambda: None)
    assert asyncio.run(H().handle_DATA(None, None, umschlag)).startswith("250")
    assert "„Rahmenvertrag für 2027“ an kunde@partner.example" in texte[0]
    assert handler._betreff_aus(b"\xff\xfe kaputt") == "" and handler._betreff_aus(None) == ""


# ── Zwei Fenster, verdrängter Zeitraum, Abmelden ─────────────────────────────

def _exchange_zeitraum(abw, start, ende):
    abw["exchange"].update(status="scheduled", scheduledStartDateTime={"dateTime": f"{start}T08:00:00", "timeZone": "UTC"},
                           scheduledEndDateTime={"dateTime": f"{ende}T16:00:00", "timeZone": "UTC"})


def test_anderes_fenster_hat_die_abwesenheit_geaendert(abw):
    alt = {"status": "disabled", "start": "", "ende": ""}
    _exchange_zeitraum(abw, "2027-01-04", "2027-01-15")
    vorher = dict(settings_store.get("MAILBOX_CONFIG"))
    r = abw["senden"](oof_status="alwaysEnabled", stand=alt, announce={"an": False})
    d = r.json()
    assert r.status_code == 409 and not abw["geschrieben"] and settings_store.get("MAILBOX_CONFIG") == vorher
    assert d["ooo"]["status"] == "scheduled" and d["ooo"]["start"] == "2027-01-04" and "nichts gespeichert" in d["detail"]
    assert abw["senden"](oof_status="alwaysEnabled", stand=d["ooo"]).status_code == 200, "mit dem neuen Stand gilt die Auswahl"


@pytest.mark.parametrize("stand", [None, {}, "quatsch"])
def test_ohne_stand_wird_wie_bisher_gespeichert(abw, stand):
    assert abw["senden"](oof_status="alwaysEnabled", stand=stand).status_code == 200


def test_alter_zeitraum_zaehlt_nur_wenn_er_gilt(abw):
    _exchange_zeitraum(abw, "2026-01-04", "2026-01-15")
    abw["exchange"]["status"] = "disabled"
    assert abw["senden"](oof_status="alwaysEnabled", stand={"status": "disabled", "start": "", "ende": ""}).status_code == 200


def test_wartezeit_bis_zum_naechsten_code(portal):
    c, t, _codes = portal
    assert portal_store.otp_warten(t) == 0
    assert 0 < c.post(f"/api/portal/otp/{t}").json()["warten"] <= portal_store.OTP_SEND_COOLDOWN
    assert 0 < c.post(f"/api/portal/otp/{t}").json()["detail"]["warten"] <= portal_store.OTP_SEND_COOLDOWN


def _self_kontext(**ooo):
    return {"email": ICH, "freigeschaltet": True, "abwesenheit_aktiv": True, "waehlbar": {}, "fest": {}, "listen": {}, "wahl": {}, "standard": {},
            "oof_template": "Abwesenheit", "sig_template": "", "min_template": "", "zugriff": True, "announce_supported": False,
            "ooo": {"status": "disabled", "start": "", "ende": "", "ganztaegig": True, "start_zeit": "09:00", "ende_zeit": "17:00", **ooo}}


def _self_seite(seite, **ooo):
    pg = seite("/self/hilfe", breite=393)
    gesendet = []
    pg.context.route("**/api/self/context", lambda r: r.fulfill(json=_self_kontext(**ooo)))
    pg.context.route("**/api/self/preview**", lambda r: r.fulfill(json={"oof_html": "<p>Text</p>"}))
    pg.context.route("**/api/self/save", lambda r: (gesendet.append(r.request.post_data_json), r.fulfill(json={"ok": True})))
    pg.goto(pg.url.replace("/self/hilfe", "/self"))
    pg.wait_for_selector("#abw-stand b")
    return pg, gesendet


def test_krankmeldung_verdraengt_den_urlaub_nicht_still(seite):  # noqa: F811
    jahr = datetime.now().year + 1
    pg, gesendet = _self_seite(seite, status="scheduled", start=f"{jahr}-07-04", ende=f"{jahr}-07-15")
    assert f"Eingeplant vom 04.07.{jahr} bis 15.07.{jahr}" in pg.inner_text("#abw-stand") and not pg.is_visible("#abw-geplant")
    pg.check("input[value=alwaysEnabled]")
    assert "gilt dann nicht mehr" in pg.inner_text("#abw-geplant")
    assert "Eingeplant" in pg.inner_text("#abw-stand"), "gespeichert ist noch nichts"
    pg.click("#speichern")
    pg.wait_for_function("() => document.getElementById('abw-stand').textContent.includes('Eingeschaltet')")
    assert gesendet[0]["stand"]["status"] == "scheduled"
    pg.check("input[value=disabled]")
    pg.click("#speichern")
    pg.click("#abw-wieder")
    assert pg.input_value("#von") == f"{jahr}-07-04" and pg.input_value("#bis") == f"{jahr}-07-15" and pg.is_checked("input[value=scheduled]")
    pg.context.close()


def test_ohne_netz_ein_deutscher_satz(seite):  # noqa: F811
    pg, _g = _self_seite(seite)
    pg.context.route("**/api/self/save", lambda r: r.abort())
    pg.check("input[value=alwaysEnabled]")
    pg.click("#speichern")
    pg.wait_for_function("() => document.getElementById('speicher-hinweis').textContent.includes('Keine Verbindung')")
    assert "Failed" not in pg.inner_text("#speicher-hinweis")
    pg.context.close()


def test_abmelden_vergisst_auch_das_merkmal_der_outlook_bereiche(seite):  # noqa: F811
    pg, _g = _self_seite(seite)
    pg.evaluate("() => localStorage.setItem('exo_addin_session', 'merkmal')")
    pg.click("#abmelden")
    pg.wait_for_selector("#login-abgemeldet")
    assert pg.evaluate("() => localStorage.getItem('exo_addin_session')") is None
    # Auch das Abmelden in der Verwaltung führt hierher.
    pg.evaluate("() => localStorage.setItem('exo_addin_session', 'merkmal')")
    pg.goto(pg.url.split("/auth/")[0] + "/auth/logout")
    assert pg.evaluate("() => localStorage.getItem('exo_addin_session')") is None
    pg.context.close()


def test_portal_zaehlt_die_wartezeit_und_sammelt_dateien(seite):  # noqa: F811
    pg = seite("/self/hilfe", breite=393)
    pg.context.route("**/api/portal/message/**", lambda r: r.fulfill(status=401, json={"detail": {"otp_required": True, "recipient_hint": "g***"}}))
    pg.context.route("**/api/portal/otp/**", lambda r: r.fulfill(json={"ok": True, "recipient_hint": "g***", "warten": 2}))
    pg.goto(pg.url.split("/self")[0] + "/portal/abc#c2NobHVlc3NlbA")
    pg.click("#otp-step-request .otp-neu")
    knopf = pg.locator("#otp-step-enter .otp-neu")
    pg.wait_for_function("() => document.querySelector('#otp-step-enter .otp-neu').disabled")
    assert "(in " in knopf.text_content()
    pg.wait_for_function("() => !document.querySelector('#otp-step-enter .otp-neu').disabled")
    assert knopf.inner_text() == "Neuen Code senden"
    datei = lambda n: {"name": n, "mimeType": "text/plain", "buffer": b"x"}
    pg.set_input_files("#reply-files", datei("a.txt"))
    pg.set_input_files("#reply-files", datei("b.txt"))
    assert pg.locator("#reply-file-list").text_content().startswith("a.txt, b.txt")
    pg.evaluate("() => dateienEntfernen()")
    assert pg.locator("#reply-file-list").text_content() == ""
    pg.context.close()
