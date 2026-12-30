"""CASTLE-Erneuerung: Das alte Zertifikat ist schon widerrufen, wenn die neue Bestellung scheitert.

1. Server- oder Netzfehler → neue Versuche mit Abstand, ohne zweiten Widerruf.
2. Dauerhaft → Zustand „error“, Mail an die Administration, Aufgabe „Postfach … ohne Zertifikat“.
3. Ablehnung (4xx) → kein neuer Versuch, aber dieselbe Meldung.
4. Ein Neustart setzt die Versuche fort.
"""
import asyncio

import httpx
import pytest

import abnahme
import acme_client
import acme_state

EMAIL = "max@firma.at"
AUTHZ = {"challenges": [{"type": "email-reply-00", "token": "dG9rZW4", "url": "https://ca.example/c"}]}


def _http(status):
    return acme_client.AcmeFehler(f"ACME new-order failed: {status} x", status)


@pytest.fixture
def welt(monkeypatch, tmp_path):
    w = {"antworten": [], "bestellt": 0, "widerrufen": 0, "mails": [], "gewartet": [], "abfrage": 0, "gueltig": False}
    monkeypatch.setattr(acme_state, "ACME_DIR", tmp_path)
    monkeypatch.setattr(acme_state, "_ORDERS_FILE", tmp_path / "orders.json")
    monkeypatch.setattr(acme_state, "_orders", {})
    monkeypatch.setattr(acme_state, "_running_tasks", {})
    monkeypatch.setattr(acme_state, "_load_orders", lambda: None)
    werte = {"MAILBOX_CONFIG": {EMAIL: {"smime": True}}, "NOTIFY_CERT_RENEWAL": True}
    monkeypatch.setattr(acme_state.settings_store, "get", lambda k, *a: werte.get(k))
    import einwilligung
    import mailbox_match
    import notification
    import smime_store
    monkeypatch.setattr(mailbox_match, "match_sender", lambda cfg, e: {"smime": True})
    monkeypatch.setattr(einwilligung, "liegt_vor", lambda e: {"von": "t"})
    monkeypatch.setattr(einwilligung, "verlangen", lambda e: None)
    monkeypatch.setattr(smime_store, "get_signing_cert_path", lambda *a, **k: "x" if w["gueltig"] else None)
    monkeypatch.setattr(smime_store, "get_signing_paths", lambda *a, **k: None)
    monkeypatch.setattr(smime_store, "list_certs", lambda: [])
    monkeypatch.setattr(notification, "send_erneuerung_gescheitert", lambda *a: w["mails"].append(a) or True)
    monkeypatch.setattr(acme_state, "get_or_create_account_key", lambda e: None)
    monkeypatch.setattr(acme_state, "get_account_url", lambda e, staging=False: "https://ca.example/a")

    class Client:
        def __init__(self, directory_url, key, account_url=""):
            self.directory_url = directory_url
            self.account_url = account_url

        async def ensure_account(self, contact_email=""):
            w["konten"] = w.get("konten", 0) + 1
            a = w["konto_antworten"].pop(0)
            if isinstance(a, Exception):
                raise a
            return a

        async def new_order(self, email):
            w["bestellt"] += 1
            a = w["antworten"].pop(0) if len(w["antworten"]) > 1 else w["antworten"][0]
            if isinstance(a, Exception):
                raise a
            return {"order_url": "https://ca.example/o", "authorizations": ["https://ca.example/z"]}

        async def get_authorization(self, url):
            return AUTHZ

    async def widerruf(email, client, fid):
        w["widerrufen"] += 1

    async def abfrage(email):
        w["abfrage"] += 1

    echt = asyncio.sleep

    async def schlaf(s):
        w["gewartet"].append(s)
        await echt(0)
    monkeypatch.setattr(acme_state, "AcmeClient", Client)
    monkeypatch.setattr(acme_state, "_revoke_existing_cert_before_reissue", widerruf)
    monkeypatch.setattr(acme_state, "_poll_mailbox_for_challenge", abfrage)
    monkeypatch.setattr(acme_state.asyncio, "sleep", schlaf)
    return w


def _bestellen(w, *antworten):
    """Bestellung samt aller Folgeaufgaben bis zum Ende."""
    import scheduler
    w["antworten"] = list(antworten)
    asyncio.run(scheduler._samt_folgeaufgaben(acme_state.initiate_acme_order(EMAIL, {})))


@pytest.mark.parametrize("fehler", [_http(500), _http(503), httpx.ConnectError("weg"), httpx.ReadTimeout("t")])
def test_voruebergehender_fehler_dann_angenommen(welt, fehler):
    _bestellen(welt, fehler, "201")
    assert acme_state.get_order(EMAIL)["status"] == "waiting_challenge" and welt["abfrage"] == 1
    assert welt["bestellt"] == 2 and welt["widerrufen"] == 1 and welt["mails"] == []
    assert welt["gewartet"] == [acme_state.WIEDERHOLUNG_ABSTAND_S[0]]
    assert abnahme._erneuerung_gescheitert()["zustand"] == abnahme.OK


def test_dauerhafter_fehler_meldet_aufgabe_und_mail(welt):
    _bestellen(welt, _http(500))
    n = len(acme_state.WIEDERHOLUNG_ABSTAND_S) + 1
    assert welt["bestellt"] == n and welt["widerrufen"] == 1
    assert welt["gewartet"] == list(acme_state.WIEDERHOLUNG_ABSTAND_S) and 300 <= sum(welt["gewartet"]) <= 1200
    assert acme_state.get_order(EMAIL)["status"] == "error"
    assert len(welt["mails"]) == 1 and welt["mails"][0][0] == EMAIL and welt["mails"][0][2] is True
    p = abnahme._erneuerung_gescheitert()
    assert p["zustand"] == abnahme.OFFEN
    assert f"Postfach {EMAIL} ohne Zertifikat, Erneuerung gescheitert" in p["befund"] and "500" in p["befund"]


def _ohne_konto(w, monkeypatch, *antworten):
    """Erste Bestellung des Postfachs: Bei CASTLE gibt es noch kein Konto."""
    konto = {"url": ""}
    w["konto_antworten"] = list(antworten)
    monkeypatch.setattr(acme_state, "get_account_url", lambda e, staging=False: konto["url"])
    monkeypatch.setattr(acme_state, "save_account_url", lambda url, e, staging=False: konto.update(url=url))


def test_erste_bestellung_ohne_verbindung_wird_wiederholt(welt, monkeypatch):
    _ohne_konto(welt, monkeypatch, httpx.ConnectError("weg"), _http(503), "https://ca.example/neu")
    _bestellen(welt, _http(500), "201")
    assert acme_state.get_order(EMAIL)["status"] == "waiting_challenge" and welt["mails"] == []
    assert welt["konten"] == 3, "das angelegte Konto wird nicht noch einmal angelegt"
    assert welt["widerrufen"] == 1 and welt["bestellt"] == 2, "Widerruf erst mit Konto, und nur einmal"
    assert welt["gewartet"] == list(acme_state.WIEDERHOLUNG_ABSTAND_S[:3])


def test_lehnt_castle_das_konto_ab_endet_die_bestellung_mit_meldung(welt, monkeypatch):
    _ohne_konto(welt, monkeypatch, _http(403))
    with pytest.raises(acme_client.AcmeFehler):
        _bestellen(welt, "201")
    assert acme_state.get_order(EMAIL)["status"] == "error" and welt["bestellt"] == 0 and welt["widerrufen"] == 0


def test_vorgang_aus_einer_aelteren_fassung_widerruft_nicht_noch_einmal(welt):
    acme_state.save_order(EMAIL, {"email": EMAIL, "flow_id": "alt", "staging": False, "versuche": 1,
                                  "status": acme_state.BESTELLUNG_WIEDERHOLEN})
    welt["antworten"] = ["201"]
    asyncio.run(acme_state._bestellung_wiederholen(EMAIL))
    assert welt["bestellt"] == 1 and welt["widerrufen"] == 0


@pytest.mark.parametrize("status", [400, 403, 429])
def test_ablehnung_wird_nicht_wiederholt_aber_gemeldet(welt, status):
    with pytest.raises(acme_client.AcmeFehler):
        _bestellen(welt, _http(status))
    assert welt["bestellt"] == 1 and welt["gewartet"] == [] and len(welt["mails"]) == 1
    assert abnahme._erneuerung_gescheitert()["zustand"] == abnahme.OFFEN


def test_ablehnung_im_zweiten_versuch_beendet_die_versuche(welt):
    _bestellen(welt, _http(500), _http(400))
    assert welt["bestellt"] == 2 and len(welt["mails"]) == 1
    assert acme_state.get_order(EMAIL)["status"] == "error"


def test_neustart_setzt_die_versuche_fort(welt):
    import scheduler
    acme_state.save_order(EMAIL, {"email": EMAIL, "flow_id": "f", "staging": False, "versuche": 3,
                                  "status": acme_state.BESTELLUNG_WIEDERHOLEN, "error": "500"})
    welt["antworten"] = ["201"]

    async def start():
        acme_state.resume_pending_polls()
    asyncio.run(scheduler._samt_folgeaufgaben(start()))
    assert welt["gewartet"] == [acme_state.WIEDERHOLUNG_ABSTAND_S[2]] and welt["widerrufen"] == 0
    assert acme_state.get_order(EMAIL)["status"] == "waiting_challenge"


def test_waehrend_der_versuche_keine_zweite_bestellung_und_keine_aufgabe(welt):
    import scheduler
    acme_state.save_order(EMAIL, {"email": EMAIL, "status": acme_state.BESTELLUNG_WIEDERHOLEN, "versuche": 1,
                                  "created": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()})
    assert "CASTLE-Bestellung" in scheduler._bestellung_offen(EMAIL)
    assert abnahme._erneuerung_gescheitert()["zustand"] == abnahme.OK


def test_zuruecksetzen_verdeckt_die_lage_nicht(welt, monkeypatch):
    """Nach „Zurücksetzen“ gibt es keinen Vorgang mehr — das widerrufene Zertifikat ohne Nachfolger bleibt der Beleg."""
    import smime_store
    monkeypatch.setattr(smime_store, "list_certs", lambda: [{"email": EMAIL, "slot_id": "s1", "is_default": True}])
    monkeypatch.setattr(smime_store, "widerruf", lambda e, s: {"grund": "ersetzt"} if s == "s1" else None)
    assert abnahme._erneuerung_gescheitert()["zustand"] == abnahme.OFFEN
    welt["gueltig"] = True
    assert abnahme._erneuerung_gescheitert()["zustand"] == abnahme.OK


def test_mail_nennt_die_folge(monkeypatch):
    import notification
    gesendet = []
    monkeypatch.setattr(notification, "_should_notify", lambda k: True)
    monkeypatch.setattr(notification, "_get_notify_to", lambda: "admin@firma.at")
    monkeypatch.setattr(notification, "_graph_send", lambda to, betreff, html: gesendet.append((betreff, html)) or True)
    assert notification.send_erneuerung_gescheitert(EMAIL, "500 <x>", True)
    assert notification.send_erneuerung_gescheitert(EMAIL, "500", False)
    assert "Postfach ohne Zertifikat, Erneuerung gescheitert" in gesendet[0][0] and "unsigniert" in gesendet[0][1]
    assert "&lt;x&gt;" in gesendet[0][1] and "bisherigen Zertifikat" in gesendet[1][1]


def test_jedes_ende_im_ablauf_geht_ueber_den_einen_weg():
    import inspect
    quelle = inspect.getsource(acme_state)
    assert quelle.count('"status": "error"') == 1, "Fehlerzustand nur in _gescheitert setzen, sonst fehlt die Meldung"
