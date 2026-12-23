"""Anbindung an den Hub: Was der Hub antwortet, steht verständlich auf der Seite. Eine Mail, die nicht hinausging,
ist kein Erfolg, und „gesperrt“ ist kein abgelaufener Link."""
import asyncio

import httpx
import pytest

import hub_client
import settings_store

ECHTER_CLIENT = httpx.AsyncClient          # vor jeder Nachstellung
GESCHEITERT = "Die Bestätigungsmail an neu@example.com ließ sich nicht verschicken."


@pytest.fixture
def hub(monkeypatch):
    """Echter Client, nur der Transport ist nachgestellt."""
    werte = {"HUB_BASE_URL": "https://hub.example", "HUB_API_KEY": "k", "HUB_CUSTOMER_EMAIL": "admin@example.com",
             "HUB_CUSTOMER_COMPANY": "Muster GmbH", "HUB_CLAIM_TOKEN": ""}
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte.get(k))
    monkeypatch.setattr(settings_store, "update", werte.update)
    werte["_antwort"] = {}
    echt = httpx.AsyncClient
    monkeypatch.setattr(hub_client.httpx, "AsyncClient", lambda **kw: echt(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=werte["_antwort"]))))
    return werte


@pytest.mark.parametrize("ruf", ["account_email_change", "account_billing_email"])
def test_gescheiterte_mail_beim_adresswechsel_ist_ein_fehler(hub, ruf):
    ziel = {"ok": True, "ziel": "neu@example.com"}
    def rufen(**mehr):
        hub["_antwort"] = {**ziel, **mehr}
        return asyncio.run(getattr(hub_client, ruf)("neu@example.com"))
    r = rufen(email_sent=False, message=GESCHEITERT)
    assert r == {"ok": False, "error": GESCHEITERT}
    assert rufen(email_sent=True)["ok"] and rufen()["ok"]                    # ohne Angabe: ältere Antwort


def test_gescheiterte_mail_beim_verbinden_wartet_nicht_auf_die_bestaetigung(hub):
    hub["_antwort"] = {"ok": True, "status": "pending_confirmation", "email_sent": False, "message": GESCHEITERT}
    assert asyncio.run(hub_client.register()) == {"ok": False, "error": GESCHEITERT} and hub["HUB_CLAIM_TOKEN"] == ""
    hub["_antwort"]["email_sent"] = True
    r = asyncio.run(hub_client.register())
    assert r["ok"] and r["pruefcode"] and hub["HUB_CLAIM_TOKEN"]


def test_freigabe_von_hand_ohne_mail_bleibt_ein_erfolg(hub):
    hub["_antwort"] = {"ok": True, "status": "pending", "email_sent": False, "message": "Wartet auf Freigabe."}
    assert asyncio.run(hub_client.register())["ok"]


# ── Konto schließen ──────────────────────────────────────────────────────────

def _hub_antwortet(monkeypatch, *antworten):
    """Jede Anfrage bekommt die nächste Antwort; liefert die Liste der gerufenen Wege."""
    wege, rest = [], list(antworten)

    def antwort(r):
        wege.append(r.url.path)
        a = rest.pop(0)
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(hub_client.httpx, "AsyncClient", lambda **kw: ECHTER_CLIENT(transport=httpx.MockTransport(antwort)))
    return wege


@pytest.mark.parametrize("antwort", [httpx.Response(502, text="x"), httpx.ConnectError("weg"),
                                     httpx.Response(200, json={"ok": False}), httpx.Response(200, text="<html>")])
def test_unbestaetigtes_schliessen_laesst_das_gateway_verbunden(hub, monkeypatch, antwort):
    """Ohne Bestätigung des Hubs bleibt der Schlüssel: Nur damit lässt sich das Schließen nachholen."""
    _hub_antwortet(monkeypatch, antwort)
    r = asyncio.run(hub_client.disconnect(close_remote=True))
    assert not r["ok"] and "bleibt verbunden" in r["error"] and hub["HUB_API_KEY"] == "k"


def test_schliessen_gibt_weiter_was_mit_dem_abo_geschah(hub, monkeypatch):
    abo = {"status": "beendet", "erstattet_cents": 8100, "meldung": "Abo beendet. 81,00 € wurden zurückgezahlt."}
    wege = _hub_antwortet(monkeypatch, httpx.Response(200, json={"ok": True, "abo": abo, "guthaben_cents": 0}))
    r = asyncio.run(hub_client.disconnect(close_remote=True))
    assert r["ok"] and r["abo"] == abo and hub["HUB_API_KEY"] == "" and wege == ["/api/account/disconnect"]


def test_nur_trennen_laesst_das_konto_in_ruhe(hub, monkeypatch):
    wege = _hub_antwortet(monkeypatch, httpx.ConnectError("weg"))
    assert asyncio.run(hub_client.disconnect()) == {"ok": True} and hub["HUB_API_KEY"] == ""
    assert wege == ["/api/gateway/deactivate"]


def test_vorschau_eines_aelteren_hubs_ist_kein_nein(hub, monkeypatch):
    _hub_antwortet(monkeypatch, httpx.Response(404), httpx.Response(200, json={
        "ok": True, "guthaben_cents": 500, "abrufbar": True, "abo": None, "neu": 1}))
    assert asyncio.run(hub_client.schliessen_vorschau())["ok"] is False
    assert asyncio.run(hub_client.schliessen_vorschau()) == {"ok": True, "guthaben_cents": 500, "abrufbar": True, "abo": None}


@pytest.mark.parametrize("v, drin, nicht", [
    ({"ok": True, "abrufbar": True, "guthaben_cents": 1250, "abo": {"lizenzen": 40, "erstattung_cents": 8100}},
     ["40 Lizenzen", "81,00 €", "12,50 €"], []),
    ({"ok": True, "abrufbar": True, "guthaben_cents": 0, "abo": None}, [], ["Abo", "Guthaben"]),
    ({"ok": True, "abrufbar": True, "guthaben_cents": 0, "abo": {"lizenzen": 40, "erstattung_cents": None}},
     ["40 Lizenzen", "nennt der Hub gerade nicht"], ["0,00"]),
    ({"ok": True, "abrufbar": False, "guthaben_cents": 0, "abo": None}, ["laufendes Lizenz-Abo"], ["0,00"]),
    ({"ok": False}, ["laufendes Lizenz-Abo", "Guthaben"], ["undefined", "NaN"]),
], ids=["abo und guthaben", "nichts", "betrag unbekannt", "stripe stumm", "hub stumm"])
def test_rueckfrage_nennt_die_folgen(v, drin, nicht):
    import json
    import re
    import shutil
    import subprocess
    from pathlib import Path
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    q = (Path(__file__).parent.parent / "app/webui/templates/settings_connect.html").read_text("utf-8")
    fn = re.search(r"^function _schliessenText.*?^}", q, re.S | re.M)[0] + re.search(r"^function _eur\(.*$", q, re.M)[0]
    text = subprocess.run([node, "-e", f"{fn}; process.stdout.write(_schliessenText({json.dumps(v)}))"],
                          capture_output=True, text=True, timeout=30, check=True).stdout
    assert all(d in text for d in drin) and not any(n in text for n in nicht), text
