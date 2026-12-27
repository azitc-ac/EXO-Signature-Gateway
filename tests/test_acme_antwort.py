"""CASTLE: Die Challenge wird erst ausgelöst, wenn die Antwort zugestellt ist.

`reinject.send` legt eine unzustellbare Mail in die Warteschlange und kehrt normal zurück. Galt das als „gesendet“,
löste das Gateway die Challenge aus, bevor CASTLE die Antwort hatte — bei einer Erneuerung mit schon widerrufenem
altem Zertifikat. Warteschlange, Ausgang und Neubau der Antwort laufen hier echt, nur die Leitung ist ersetzt.
"""
import ast
import asyncio
import email
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

import acme_antwort
import acme_client
import acme_state
import handler
import held_mails
import loop_detector
import reinject

EMAIL, CA, KENNUNG = "max@firma.at", "acme@castle.cloud", "QUFBQkJC"
ZUKUNFT = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()


@pytest.fixture
def welt(monkeypatch, tmp_path):
    import domain_routing
    import notification
    import smime_store
    w = {"leitung": True, "hinaus": [], "ausgeloest": 0, "takt": 0, "je_takt": None, "mails": [],
         "ergebnis": {"status": "valid", "certificate": "u"}, "gewartet": [], "fehler": {}, "aufrufe": [], "ziel": domain_routing.EXO}
    werte = {"REINJECT_MODE": "smtp", "ACME_REPLY_METHOD": "auto", "NOTIFY_CERT_RENEWAL": True, "MAILBOX_CONFIG": {}}
    monkeypatch.setattr(acme_state, "ACME_DIR", tmp_path / "acme")
    (tmp_path / "acme").mkdir()
    monkeypatch.setattr(acme_state, "_ORDERS_FILE", tmp_path / "acme" / "orders.json")
    monkeypatch.setattr(acme_state, "_orders", {})
    monkeypatch.setattr(acme_state, "_running_tasks", {})
    monkeypatch.setattr(held_mails, "_HELD_DIR", tmp_path / "held")
    echt_get = acme_state.settings_store.get
    monkeypatch.setattr(acme_state.settings_store, "get", lambda k, *a: werte[k] if k in werte else echt_get(k, *a))
    monkeypatch.setattr(acme_state.settings_store, "reinject_mode", lambda *a: werte["REINJECT_MODE"])
    monkeypatch.setattr(domain_routing, "gruppiere", lambda an: {w["ziel"]: list(an)})

    def leitung(von, an, roh, *a, **k):
        if not w["leitung"]:
            raise OSError("Verbindung abgewiesen")
        w["hinaus"].append(roh)
    monkeypatch.setattr(reinject, "_send_smtp", leitung)
    monkeypatch.setattr(reinject, "_relay_to_target", lambda ziel, von, an, roh, *a: leitung(von, an, roh))
    monkeypatch.setattr(smime_store, "get_signing_cert_path", lambda *a, **k: None)
    monkeypatch.setattr(smime_store, "get_signing_paths", lambda *a, **k: None)
    monkeypatch.setattr(notification, "send_erneuerung_gescheitert", lambda *a: w["mails"].append(a) or True)
    monkeypatch.setattr(acme_state, "get_or_create_account_key", lambda e: None)
    monkeypatch.setattr(acme_state, "get_account_url", lambda e, staging=False: "u")

    class Client:
        def __init__(self, *a, **k):
            pass

        async def _aufruf(self, name, sonst=None):
            """Fehler der Reihe nach aus w["fehler"][name]; ist die Liste leer, gelingt der Aufruf."""
            w["aufrufe"].append(name)
            if w["fehler"].get(name):
                raise w["fehler"][name].pop(0)
            return sonst

        async def trigger_challenge(self, url):
            await self._aufruf("trigger")
            w["ausgeloest"] += 1

        async def poll_order_status(self, url, timeout_sec=0):
            await self._aufruf("poll")
            if isinstance(w["ergebnis"], Exception):
                raise w["ergebnis"]
            return w["ergebnis"]

        async def finalize(self, url, csr):
            await self._aufruf("finalize")

        async def _post(self, url, payload):
            await self._aufruf("warten")
            return httpx.Response(200, json={"status": "valid", "certificate": "u"}, request=httpx.Request("POST", url))

        async def download_certificate(self, url):
            return await self._aufruf("download", "PEM")

    async def fertig(order, pem, mail, fid):
        acme_state.save_order(mail, {**order, "status": "fertig"})
    monkeypatch.setattr(acme_state, "AcmeClient", Client)
    monkeypatch.setattr(acme_state, "_zertifikat_uebernehmen", fertig)

    async def kein_widerruf(*a, **k):
        pytest.fail("nach der Bestellung noch einmal widerrufen")
    monkeypatch.setattr(acme_state, "_revoke_existing_cert_before_reissue", kein_widerruf)
    echt = asyncio.sleep

    async def schlaf(s):
        w["gewartet"].append(s)
        w["takt"] += 1
        assert w["takt"] < 200, "wartet ohne Ende"
        if w["je_takt"]:
            w["je_takt"](w["takt"])
        await echt(0)
    monkeypatch.setattr(acme_state.asyncio, "sleep", schlaf)
    return w


def _antworten():
    """Erster Abschnitt: das Gateway sendet die Antwort."""
    return asyncio.run(acme_state._send_challenge_reply(EMAIL, CA, f"Re: ACME: {KENNUNG}", "ZGlnZXN0", "<c@castle.cloud>"))


def _zweiter_durchlauf(roh):
    """Zweiter Abschnitt wie in handler.py: neu gebaut, markiert, wieder hinaus."""
    neu = handler._rebuild_acme_reply(email.message_from_bytes(roh))
    import mime_policy
    reinject.send(EMAIL, [CA], loop_detector.mark_as_signed_bytes(neu.as_bytes(policy=mime_policy.SMTP_REINJECT)))


def _abschliessen(**mehr):
    order = {"email": EMAIL, "status": "challenge_replied", "flow_id": "f1", "token_part1": KENNUNG, "order_url": "o",
             "challenge_url": "c", "expires": ZUKUNFT, **mehr}
    acme_state.save_order(EMAIL, order)
    asyncio.run(acme_state.complete_order_after_challenge(order))
    return acme_state.get_order(EMAIL)


def _nachstellen():
    """Die Wiederholung aus der Warteschlange, in der Reihenfolge des Schedulers."""
    for m in held_mails.list_all():
        held_mails.zustellen(m["id"])
        held_mails.delete(m["id"])


def test_zugestellt_loest_gleich_aus(welt):
    assert _antworten()
    assert acme_antwort.stand(KENNUNG)[0] == acme_antwort.UNTERWEGS
    _zweiter_durchlauf(welt["hinaus"][0])
    assert _abschliessen()["status"] == "fertig" and welt["ausgeloest"] == 1 and welt["gewartet"] == [30]


@pytest.mark.parametrize("abschnitt", [1, 2])
def test_antwort_in_der_warteschlange_loest_nicht_aus(welt, abschnitt):
    """Beide Abschnitte können hängen bleiben; ausgelöst wird erst nach dem letzten."""
    if abschnitt == 1:
        welt["leitung"] = False
        assert _antworten()
    else:
        assert _antworten()
        welt["leitung"] = False
        _zweiter_durchlauf(welt["hinaus"][0])
    assert held_mails.count("delivery_failed") == 1
    zustaende = []

    def takt(n):
        zustaende.append((acme_state.get_order(EMAIL)["status"], welt["ausgeloest"]))
        if n == 5:
            welt["leitung"] = True
            _nachstellen()
            if abschnitt == 1:
                _zweiter_durchlauf(welt["hinaus"][0])
    welt["je_takt"] = takt
    assert _abschliessen()["status"] == "fertig" and welt["ausgeloest"] == 1
    assert zustaende[:5] == [("antwort_wartet", 0)] * 5 and welt["mails"] == []


def test_aus_der_warteschlange_geloescht_beendet_mit_grund(welt):
    welt["leitung"] = False
    _antworten()
    welt["je_takt"] = lambda n: n == 2 and [held_mails.delete(m["id"]) for m in held_mails.list_all()]
    o = _abschliessen()
    assert o["status"] == "error" and "gelöscht" in o["error"] and welt["ausgeloest"] == 0 and len(welt["mails"]) == 1


def test_wartet_hoechstens_bis_zum_ablauf_der_bestellung(welt):
    welt["leitung"] = False
    _antworten()
    o = _abschliessen(expires=(datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat())
    assert o["status"] == "error" and "nicht zustellen" in o["error"] and welt["ausgeloest"] == 0


def test_ohne_zweiten_durchlauf_nicht_ewig_warten(welt):
    """Greift die Transportregel nicht, geht die Antwort direkt an CASTLE; das Gateway sieht dann nichts mehr."""
    _antworten()
    assert _abschliessen()["status"] == "fertig" and welt["ausgeloest"] == 1
    assert sum(welt["gewartet"]) == acme_state._ZWEITER_DURCHLAUF_S + 30


def test_vorgang_ohne_eintrag_laeuft_wie_bisher(welt):
    assert _abschliessen(token_part1="")["status"] == "fertig" and welt["gewartet"] == [30]


# ── Direktversand: Das Postfix-Protokoll sagt, was der Zielserver antwortete ──

def _protokoll(tmp, mid, *zeilen):
    d = tmp / "mta"
    d.mkdir(exist_ok=True)
    (d / "postfix.tail").write_text(f"x postfix/cleanup[1]: 4F2A1C0B3D: message-id={mid}\n" + "".join(
        f"x postfix/smtp[2]: 4F2A1C0B3D: to=<{CA}>, relay=mx.example[192.0.2.4]:25, delay=1, dsn={dsn}, status={s} ({t})\n"
        for dsn, s, t in zeilen))


@pytest.mark.parametrize("durchlauf", [1, 2])
def test_postfix_aufgeschoben_dann_zugestellt(welt, monkeypatch, tmp_path, durchlauf):
    import domain_routing
    import postfix_protokoll
    monkeypatch.setattr(postfix_protokoll, "mta_verzeichnis", lambda: tmp_path / "mta")
    if durchlauf == 1:
        welt["ziel"] = domain_routing.DIREKT
    _antworten()
    if durchlauf == 2:
        welt["ziel"] = domain_routing.DIREKT
        _zweiter_durchlauf(welt["hinaus"][0])
    mid = email.message_from_bytes(welt["hinaus"][-1])["Message-ID"]
    offen = ("4.7.1", "deferred", "451 später")
    _protokoll(tmp_path, mid, offen)

    def takt(n):
        assert n > 4 or welt["ausgeloest"] == 0
        if n == 4:
            _protokoll(tmp_path, mid, offen, ("2.0.0", "sent", "250 OK"))
    welt["je_takt"] = takt
    assert _abschliessen()["status"] == "fertig" and welt["ausgeloest"] == 1 and welt["takt"] == 5


def test_postfix_abgelehnt_nennt_grund_und_rohtext_getrennt(welt, monkeypatch, tmp_path):
    import domain_routing
    import postfix_protokoll
    monkeypatch.setattr(postfix_protokoll, "mta_verzeichnis", lambda: tmp_path / "mta")
    welt["ziel"] = domain_routing.DIREKT
    _antworten()
    mid = email.message_from_bytes(welt["hinaus"][0])["Message-ID"]
    _protokoll(tmp_path, mid, ("5.7.26", "bounced", "550 not authenticated"))
    o = _abschliessen()
    assert o["status"] == "error" and "abgelehnt" in o["error"] and "authenticated" not in o["error"]
    assert "not authenticated" in o["error_detail"] and welt["ausgeloest"] == 0


def test_neubau_bekommt_eigene_kennung():
    """Unter der Message-ID der eingegangenen Fassung gälte die Mail beim Doppelschutz als schon zugestellt."""
    roh = acme_state._build_challenge_reply_mime(EMAIL, CA, f"Re: ACME: {KENNUNG}", "ZGlnZXN0")
    alt = email.message_from_bytes(roh)
    neu = handler._rebuild_acme_reply(alt)
    assert neu["Message-ID"].endswith("@firma.at>") and neu["Message-ID"] != alt["Message-ID"] and neu["Date"]


def test_andere_post_wird_nicht_festgehalten(welt):
    reinject.send(EMAIL, [CA], b"From: a\r\nSubject: Hallo\r\nMessage-ID: <1@x>\r\n\r\nRe: ACME: abc\r\n")
    assert acme_antwort._lesen() == {}


# ── Übergabe scheitert, Neustart ──────────────────────────────────────────────

def _challenge(welt, monkeypatch, ergebnisse):
    import einwilligung
    monkeypatch.setattr(einwilligung, "liegt_vor", lambda e: {"von": "t"})
    monkeypatch.setattr(acme_state, "compute_key_authorization", lambda *a: "ZGlnZXN0")
    versuche = []

    async def senden(*a):
        versuche.append(a)
        return ergebnisse.pop(0) if ergebnisse else False
    monkeypatch.setattr(acme_state, "_send_challenge_reply", senden)
    order = {"email": EMAIL, "status": "waiting_challenge", "flow_id": "f1", "token_part2": "AAAA", "from_address": CA,
             "order_url": "o", "challenge_url": "c", "expires": ZUKUNFT}
    acme_state.save_order(EMAIL, order)
    import scheduler
    asyncio.run(scheduler._samt_folgeaufgaben(acme_state.handle_challenge_email(dict(order), KENNUNG)))
    return versuche


def test_gescheiterte_uebergabe_wird_wiederholt(welt, monkeypatch):
    assert len(_challenge(welt, monkeypatch, [False, False, True])) == 3
    assert acme_state.get_order(EMAIL)["status"] == "fertig" and welt["mails"] == []


def test_dauerhaft_gescheiterte_uebergabe_wird_gemeldet(welt, monkeypatch):
    assert len(_challenge(welt, monkeypatch, [])) == len(acme_state.WIEDERHOLUNG_ABSTAND_S) + 1
    assert acme_state.get_order(EMAIL)["status"] == "error" and len(welt["mails"]) == 1


@pytest.mark.parametrize("status,weg", [("antwort_wartet", "abschluss"), ("processing_challenge", "abfrage")])
def test_neustart_nimmt_wartende_wieder_auf(welt, monkeypatch, status, weg):
    gerufen = []

    async def abschluss(o):
        gerufen.append("abschluss")

    async def abfrage(e):
        # Nur aus „waiting_challenge“ heraus beantwortet die Abfrage die Challenge.
        assert acme_state.get_order(e)["status"] == "waiting_challenge"
        gerufen.append("abfrage")
    monkeypatch.setattr(acme_state, "complete_order_after_challenge", abschluss)
    monkeypatch.setattr(acme_state, "_poll_mailbox_for_challenge", abfrage)
    acme_state.save_order(EMAIL, {"email": EMAIL, "status": status, "flow_id": "f1"})

    async def lauf():
        acme_state.resume_pending_polls()
        await asyncio.gather(*acme_state._running_tasks.values())
    asyncio.run(lauf())
    assert gerufen == [weg]


def test_jeder_laufende_zustand_steht_an_allen_stellen():
    import scheduler
    html = (Path(__file__).parent.parent / "app/webui/templates/smime.html").read_text(encoding="utf-8")
    for z in scheduler._ACME_LAEUFT:
        assert html.count(f"'{z}'") == 2 and f"\n  {z}:" in html, z


# ── Server- und Netzfehler nach dem Widerruf ──────────────────────────────────

SCHRITTE = ["trigger", "poll", "finalize", "warten", "download"]
_BEREIT = {"status": "ready", "finalize": "https://x/f"}


def _fehler(art):
    return {"500": acme_client.AcmeFehler("x", 500), "503 im Text": RuntimeError("ACME finalize failed: 503 later"),
            "http": httpx.HTTPStatusError("x", request=httpx.Request("POST", "https://x"), response=httpx.Response(502)),
            "netz": httpx.ConnectError("weg"), "frist": httpx.ReadTimeout("t"),
            "403": acme_client.AcmeFehler("x", 403), "404 im Text": RuntimeError("ACME challenge trigger failed: 404 no")}[art]


@pytest.mark.parametrize("art", ["500", "503 im Text", "http", "netz", "frist"])
@pytest.mark.parametrize("schritt", SCHRITTE)
def test_einzelner_fehler_beendet_die_bestellung_nicht(welt, schritt, art):
    welt["ergebnis"], welt["fehler"] = _BEREIT, {schritt: [_fehler(art)]}
    assert _abschliessen(token_part1="", csr_der_b64="AAAA")["status"] == "fertig" and welt["mails"] == []
    assert acme_state.WIEDERHOLUNG_ABSTAND_S[0] in welt["gewartet"] and welt["ausgeloest"] == 1


@pytest.mark.parametrize("schritt", SCHRITTE)
def test_dauerhafter_fehler_endet_nach_allen_versuchen(welt, schritt):
    n = len(acme_state.WIEDERHOLUNG_ABSTAND_S)
    welt["ergebnis"], welt["fehler"] = _BEREIT, {schritt: [_fehler("500") for _ in range(50)]}
    o = _abschliessen(token_part1="", csr_der_b64="AAAA")
    assert o["status"] == "error" and welt["aufrufe"].count(schritt) == n + 1 and len(welt["mails"]) == 1
    assert o["error"] == f"Nach {n + 1} Versuchen aufgegeben: CASTLE meldet einen Serverfehler (HTTP 500)."
    gewartet = [g for g in welt["gewartet"] if g in acme_state.WIEDERHOLUNG_ABSTAND_S[1:]]
    assert gewartet == list(acme_state.WIEDERHOLUNG_ABSTAND_S[1:])


@pytest.mark.parametrize("art", ["403", "404 im Text"])
@pytest.mark.parametrize("schritt", SCHRITTE)
def test_ablehnung_endet_sofort(welt, schritt, art):
    welt["ergebnis"], welt["fehler"] = _BEREIT, {schritt: [_fehler(art)]}
    o = _abschliessen(token_part1="", csr_der_b64="AAAA")
    assert o["status"] == "error" and welt["aufrufe"].count(schritt) == 1 and "abgelehnt" in o["error"]


def test_jeder_schritt_zaehlt_fuer_sich(welt):
    """Drei Fehler je Schritt sind zusammen mehr als die erlaubten Versuche, der Ablauf kommt trotzdem voran."""
    welt["ergebnis"], welt["fehler"] = _BEREIT, {s: [_fehler("netz") for _ in range(3)] for s in ("trigger", "poll", "finalize")}
    assert _abschliessen(token_part1="", csr_der_b64="AAAA")["status"] == "fertig"


def test_zweites_ausloesen_abgelehnt_zustand_entscheidet(welt):
    """Der erste Aufruf kam an, nur die Antwort ging verloren: Der zweite scheitert mit 4xx, die Bestellung ist gut."""
    welt["fehler"] = {"trigger": [_fehler("frist"), _fehler("403")]}
    assert _abschliessen(token_part1="")["status"] == "fertig" and welt["aufrufe"] == ["trigger", "trigger", "poll", "download"]


def test_versuche_ueberstehen_einen_neustart(welt):
    n = len(acme_state.WIEDERHOLUNG_ABSTAND_S)
    welt["fehler"] = {"poll": [_fehler("500") for _ in range(50)]}
    o = _abschliessen(token_part1="", status="validating", schritt="validating", versuche=n)
    assert o["status"] == "error" and welt["aufrufe"] == ["poll"]


def test_zuruecksetzen_waehrend_der_wartezeit_beendet_still(welt):
    welt["fehler"] = {"poll": [_fehler("500") for _ in range(50)]}
    welt["je_takt"] = lambda n: n == 2 and acme_state._orders.clear()
    acme_state.save_order(EMAIL, {"email": EMAIL})
    assert _abschliessen(token_part1="") is None and welt["mails"] == []


# ── Gründe: deutscher Satz statt Rohtext ──────────────────────────────────────

_HTTP500 = httpx.HTTPStatusError("Server error '500 Internal Server Error' for url", request=httpx.Request("POST", "https://x"),
                                 response=httpx.Response(500))
FEHLER = [TimeoutError("ACME order did not complete in 1800s (status=processing)"), _HTTP500,
          acme_client.AcmeFehler("ACME finalize failed: 403 forbidden", 403), httpx.ConnectError("connection refused"),
          RuntimeError("No email-reply-00 challenge found (available: [])"), KeyError("finalize")]


@pytest.mark.parametrize("fehler", FEHLER, ids=lambda f: type(f).__name__)
def test_kein_rohtext_im_grund(welt, fehler):
    welt["ergebnis"] = fehler
    o = _abschliessen(token_part1="")
    assert o["status"] == "error" and str(fehler) == o["error_detail"]
    for grund in (o["error"], welt["mails"][0][1], acme_state.offene_fehler()[EMAIL]):
        assert grund.startswith(("CASTLE ", "Die Bestellung ", "Nach 6 Versuchen aufgegeben: CASTLE ")) and grund.endswith(".")
        for wort in ("ACME", "did not", "failed", "error", "found", "refused", "finalize", "status="):
            assert wort not in grund, grund


@pytest.mark.parametrize("ruf", ["new_order", "ensure_account", "trigger_challenge", "finalize"])
@pytest.mark.parametrize("status,wort", [(403, "abgelehnt"), (500, "Serverfehler")])
def test_status_der_echten_client_fehler_wird_erkannt(monkeypatch, ruf, status, wort):
    """Drei der vier Aufrufe nennen den Status nur im Text; ändert sich der, fällt es hier auf."""
    from cryptography.hazmat.primitives.asymmetric import ec
    c = acme_client.AcmeClient("https://ca.example/d", ec.generate_private_key(ec.SECP256R1()), account_url="u")

    async def post(url, payload):
        return httpx.Response(status, text="internal details", request=httpx.Request("POST", url))

    async def verzeichnis():
        return {"newOrder": "https://x/o", "newAccount": "https://x/a", "newNonce": "https://x/n"}
    monkeypatch.setattr(c, "_post", post)
    monkeypatch.setattr(c, "_fetch_directory", verzeichnis)
    argumente = {"new_order": (EMAIL,), "ensure_account": (), "trigger_challenge": ("https://x/c",),
                 "finalize": ("https://x/f", b"csr")}[ruf]
    with pytest.raises(Exception) as fehler:
        asyncio.run(getattr(c, ruf)(*argumente))
    grund = acme_state.fehlergrund(fehler.value)
    assert wort in grund and f"HTTP {status}" in grund and "internal" not in grund


def test_ungueltige_bestellung_auf_deutsch(welt):
    welt["ergebnis"] = {"status": "invalid"}
    assert _abschliessen(token_part1="")["error"] == "CASTLE hat die Bestellung für ungültig erklärt."


def test_kein_aufruf_gibt_die_ausnahme_als_grund_weiter():
    """Der Grund (drittes Argument) nennt nie `str(exc)`, auch nicht in einem zusammengesetzten Text."""
    baum = ast.parse(Path(acme_state.__file__).read_text(encoding="utf-8"))
    rufe = [k for k in ast.walk(baum) if isinstance(k, ast.Call) and getattr(k.func, "id", "") == "_gescheitert"]
    assert len(rufe) >= 10
    for k in rufe:
        for teil in ast.walk(k.args[2]):
            assert not (isinstance(teil, ast.Call) and getattr(teil.func, "id", "") in ("str", "repr", "type")), \
                f"Zeile {k.lineno}: Rohtext gehört in `detail`"


def test_mail_nennt_den_knopf(monkeypatch):
    import notification
    mails = []
    monkeypatch.setattr(notification, "_should_notify", lambda k: True)
    monkeypatch.setattr(notification, "_get_notify_to", lambda: "admin@firma.at")
    monkeypatch.setattr(notification, "_graph_send", lambda an, betreff, html, **k: mails.append(html) or True)
    assert notification.send_erneuerung_gescheitert(EMAIL, "CASTLE war nicht erreichbar.", True)
    assert "„Zurücksetzen“" in mails[0] and "„Zertifikat bestellen“" in mails[0]
