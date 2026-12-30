"""Portal: Niemand bleibt ahnungslos, keine Antwort geht verloren.

Scheitert die Benachrichtigung, erfährt es am Ende der Absender. Der Inhalt einer Antwort bleibt gespeichert, bis die
Ablage im Postfach des Absenders belegt ist; „von Graph angenommen“ reicht dafür nicht.
"""
from datetime import datetime, timedelta, timezone

import pytest

import abnahme
import graph_client
import handler
import notification
import portal_store
import portal_zustellung as pz
import settings_store
from test_seiten import client  # noqa: F401

VON, AN = "max@firma.at", "erna@partner.example"


@pytest.fixture
def portal(tmp_path, monkeypatch):
    uhr = [datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)]
    monkeypatch.setattr(portal_store, "_DB_PATH", tmp_path / "portal.db")
    monkeypatch.setattr(portal_store, "_BLOB_DIR", tmp_path / "portal")
    monkeypatch.setattr(pz, "_jetzt", lambda: uhr[0])
    w = {"versand": True, "weg": "graph", "im_postfach": False, "gesendet": [], "ndr": [], "uhr": uhr}

    def _benachrichtigen(*a, **k):
        w["gesendet"].append(("benachrichtigung", a))
        if isinstance(w["versand"], Exception):
            raise w["versand"]
        return w["versand"]

    def _antwort(msg, text, name, anhaenge, kennung="", weg=None):
        w["gesendet"].append(("antwort", (text, name, anhaenge, kennung)))
        if w["versand"]:
            weg.append(w["weg"])
        return w["versand"]

    def _lesen(postfach, kopf, wert, seit):
        if isinstance(w["im_postfach"], Exception):
            raise w["im_postfach"]
        return "<exchange@x>" if w["im_postfach"] and postfach == VON and wert == w["gesendet"][-1][1][3] else None
    monkeypatch.setattr(notification, "send_portal_notification", _benachrichtigen)
    monkeypatch.setattr(notification, "send_portal_reply", _antwort)
    monkeypatch.setattr(graph_client, "mail_mit_kopf", _lesen)
    monkeypatch.setattr(handler, "_send_ndr", lambda von, an=None, override_body=None, **k: w["ndr"].append((von, an, override_body)))
    return w


def _nachricht():
    return portal_store.create_message(VON, "Max", AN, "Vertrag", {"x": 1})[0]


def _vor(w, minuten):
    w["uhr"][0] += timedelta(minutes=minuten)
    return pz.lauf()


def _arten(token):
    return [e["art"] for e in portal_store.verlauf(token)]


def _auftraege():
    with pz._db() as c:
        return [dict(z) for z in c.execute("SELECT * FROM portal_auftraege")]


def _benachrichtigen(token):
    return pz.benachrichtigen(token, "https://gw/portal/t#schluessel", VON, "Max", AN, "Vertrag", 30)


# ── Benachrichtigung ─────────────────────────────────────────────────────────

def test_zugestellt_hinterlaesst_keinen_schluessel(portal):
    t = _nachricht()
    assert _benachrichtigen(t) is True
    assert _auftraege() == [] and _arten(t) == ["bereitgestellt", "benachrichtigt"]


@pytest.mark.parametrize("stoerung", [False, RuntimeError("Graph weg")])
def test_wiederholung_bis_es_klappt(portal, stoerung):
    t = _nachricht()
    portal["versand"] = stoerung
    assert _benachrichtigen(t) is False and pz.probleme() == []
    assert _vor(portal, 0) == 0, "nicht vor der Zeit"
    _vor(portal, 2)
    portal["versand"] = True
    _vor(portal, 6)
    assert len(portal["gesendet"]) == 3 and _auftraege() == [] and portal["ndr"] == []
    assert portal_store.get_message(t) and _arten(t)[-1] == "benachrichtigt"


def test_aufgegeben_absender_erfaehrt_es_genau_einmal(portal):
    t = _nachricht()
    portal["versand"] = False
    _benachrichtigen(t)
    for _ in range(12):
        _vor(portal, 61)
    assert len(portal["gesendet"]) == 1 + len(pz.ABSTAENDE_MIN)
    ((von, an, text),) = portal["ndr"]
    assert von == VON and AN in text and "nicht unverschlüsselt gesendet" in text and "Ihre" not in text and "Vertrag" in text
    assert portal_store.get_message(t) is None and portal_store.get_blob(t) is None
    (p,) = pz.probleme()
    assert "schluessel" not in _auftraege()[0]["nutzlast"]
    assert abnahme._portal_zustellung()["zustand"] == abnahme.OFFEN
    assert pz.zur_kenntnis(p["id"]) and abnahme._portal_zustellung()["zustand"] == abnahme.OK


# ── Antwort ──────────────────────────────────────────────────────────────────

ANHANG = [{"name": "a.pdf", "type": "application/pdf", "data": "JVBERg=="}]


def _antworten(t):
    pz.antworten(portal_store.get_message(t), "Passt so.", "Erna", ANHANG)


def test_smtp_annahme_gilt_als_beleg(portal):
    portal["weg"] = "smtp"
    t = _nachricht()
    _antworten(t)
    assert _auftraege() == [] and _arten(t)[-1] == "antwort_im_postfach"


def test_graph_annahme_ist_noch_kein_beleg(portal):
    t = _nachricht()
    _antworten(t)
    (a,) = _auftraege()
    assert a["zustand"] == pz.GESENDET and "Passt so." in a["nutzlast"] and "JVBERg==" in a["nutzlast"]
    portal["im_postfach"] = True
    _vor(portal, 2)
    assert _auftraege() == [] and _arten(t)[-1] == "antwort_im_postfach" and len(portal["gesendet"]) == 1


@pytest.mark.parametrize("befund", [False, RuntimeError("403")])
def test_unbelegte_antwort_bleibt_und_wird_aufgabe(portal, befund):
    """Auch Widerruf, Ablauf und Aufräumen löschen sie nicht. Von selbst wird nicht doppelt gesendet."""
    t = _nachricht()
    portal["im_postfach"] = befund
    _antworten(t)
    for _ in range(10):
        _vor(portal, 61)
    portal_store.delete_message(t)
    portal_store.cleanup_expired()
    (p,) = pz.probleme()
    assert p["art"] == pz.ANTWORT and "Passt so." in _auftraege()[0]["nutzlast"] and len(portal["gesendet"]) == 1
    assert not pz.zur_kenntnis(p["id"]), "eine Antwort lässt sich nicht wegklicken"
    assert "nicht nachweislich" in abnahme._portal_zustellung()["befund"]
    portal["im_postfach"] = True
    assert pz.erneut_senden(p["id"]) and len(portal["gesendet"]) == 2
    _vor(portal, 2)
    assert _auftraege() == [] and pz.probleme() == []


def test_nicht_versandte_antwort_wird_unbegrenzt_wiederholt(portal):
    t = _nachricht()
    portal["versand"] = False
    _antworten(t)
    for _ in range(20):
        _vor(portal, 61)
    assert pz.probleme() and portal["ndr"] == [] and len(portal["gesendet"]) > 15
    portal["versand"], portal["weg"] = True, "smtp"
    _vor(portal, 61)
    assert _auftraege() == [] and _arten(t)[-1] == "antwort_im_postfach"


def test_portal_nutzer_bekommt_ok_sobald_gespeichert(client, portal, monkeypatch):                # noqa: F811
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: False if k == "SECURE_PORTAL_OTP" else None)
    monkeypatch.setattr(portal_store, "is_expired", lambda m: False)
    portal["versand"] = False
    t = _nachricht()
    assert client.post(f"/api/portal/reply/{t}", json={"text": "Passt so."}).json() == {"ok": True}
    assert "Passt so." in _auftraege()[0]["nutzlast"] and portal_store.get_message(t)["replied_at"]


# ── Verlauf, Warnung, Fristen ────────────────────────────────────────────────

def _altern(token, tage):
    """Nachricht um `tage` in die Vergangenheit schieben."""
    with portal_store._conn() as c:
        for f in ("created_at", "expires_at", "geloescht_am"):
            alt = c.execute(f"SELECT {f} FROM portal_messages WHERE token=?", (token,)).fetchone()[0]
            if alt:
                c.execute(f"UPDATE portal_messages SET {f}=? WHERE token=?",
                          ((datetime.fromisoformat(alt) - timedelta(days=tage)).isoformat(), token))


def test_warnung_nur_ungelesen_kurz_vor_ablauf_und_einmal(portal, monkeypatch):
    import scheduler
    gewarnt = []
    monkeypatch.setattr(notification, "send_portal_ablauf", lambda m: gewarnt.append(m["token"]) or True)
    frisch, bald, gelesen = _nachricht(), _nachricht(), _nachricht()
    portal_store.mark_read(gelesen)
    for t in (bald, gelesen):
        _altern(t, portal_store.aufbewahrung_tage() - 2)
    for _ in range(2):
        scheduler._aufraeumen_taeglich()
    assert gewarnt == [bald] and frisch and _arten(bald)[-1] == "ablauf_warnung"


def test_kurze_aufbewahrung_warnt_nicht_sofort(portal, monkeypatch):
    monkeypatch.setattr(portal_store, "aufbewahrung_tage", lambda: 2)
    t = _nachricht()
    assert portal_store.laeuft_ungelesen_ab() == []
    with portal_store._conn() as c:
        c.execute("UPDATE portal_messages SET created_at=?, expires_at=? WHERE token=?", (
            (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat(),
            (datetime.now(timezone.utc) + timedelta(hours=18)).isoformat(), t))
    assert [m["token"] for m in portal_store.laeuft_ungelesen_ab()] == [t]


def test_adressen_und_betreff_bleiben_nicht_fuer_immer(portal):
    alt, offen, frisch = _nachricht(), _nachricht(), _nachricht()
    portal["versand"] = False
    _antworten(offen)
    for t in (alt, offen, frisch):
        portal_store.delete_message(t)
    for t in (alt, offen):
        _altern(t, 100)
    _altern(frisch, 80)
    portal_store.cleanup_expired()
    rest = {m["token"] for m in portal_store.list_messages(beendete=True)}
    assert rest == {offen, frisch}, "Frist gilt nicht für unbelegte Antworten"
    assert portal_store.verlauf(alt) == [] and portal_store.verlauf(frisch)


def test_verlauf_ueber_den_abrufweg(client, portal, monkeypatch):                                 # noqa: F811
    monkeypatch.setattr(portal_store, "is_expired", lambda m: False)
    codes: list = []
    monkeypatch.setattr(notification, "send_portal_otp", lambda m, code: codes.append(code) or True)
    monkeypatch.setattr(notification, "send_portal_read_receipt", lambda m: True)
    t = _nachricht()
    client.post(f"/api/portal/otp/{t}")
    assert client.post(f"/api/portal/verify/{t}", json={"code": "falsch"}).status_code == 403
    zugang = client.post(f"/api/portal/verify/{t}", json={"code": codes[0]}).json()["access"]
    kopf = {"X-Portal-Access": zugang}
    assert client.get(f"/api/portal/message/{t}", headers=kopf).status_code == 200
    client.post(f"/api/portal/read/{t}", headers=kopf)
    v = client.get(f"/api/portal/admin/{t}/verlauf").json()["verlauf"]
    assert [e["art"] for e in v] == ["bereitgestellt", "code_angefordert", "code_falsch", "code_richtig", "abgerufen", "gelesen"]
    assert codes[0] not in str(v)


# ── Nachlesen im Postfach ────────────────────────────────────────────────────

def test_nachlesen_zaehlt_gesendete_elemente_nicht(monkeypatch):
    def _m(ordner, wert):
        return {"parentFolderId": ordner, "internetMessageHeaders": [{"name": "x-portal-antwort", "value": wert}]}
    seiten = {"1": {"value": [_m("gesendet", "k1"), _m("inbox", "andere")], "@odata.nextLink": "2"},
              "2": {"value": [_m("regel", "k2")]}}

    class _R:
        def __init__(self, d):
            self.d = d

        def raise_for_status(self):
            pass

        def json(self):
            return self.d

    class _C:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, headers=None):
            return _R({"id": "gesendet"} if "sentitems" in url else seiten["2" if url == "2" else "1"])
    monkeypatch.setattr(graph_client, "_acquire_token", lambda: "T")
    monkeypatch.setattr(graph_client.httpx, "Client", _C)
    seit = "2026-12-01T10:00:00+00:00"
    assert graph_client.mail_mit_kopf(VON, pz.KOPF, "k2", seit) == ""
    assert graph_client.mail_mit_kopf(VON, pz.KOPF, "k1", seit) is None


def test_jedes_ereignis_hat_einen_text():
    import re
    from pathlib import Path
    app = Path(portal_store.__file__).parent
    quelle = "".join((app / f).read_text(encoding="utf-8") for f in ("portal_store.py", "portal_zustellung.py", "webui/routen/portal.py"))
    arten = set(re.findall(r'ereignis\([^,()]+(?:\[[^]]+\])?, "(\w+)"', quelle)) | {
        "benachrichtigung_fehler", "antwort_fehler", "code_richtig", "code_falsch"}
    assert arten == set(portal_store.EREIGNISSE), arten ^ set(portal_store.EREIGNISSE)
