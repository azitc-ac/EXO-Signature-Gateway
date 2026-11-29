"""Frisch aktiviertes Postfach: in der Wartezeit kein rotes ✗.

(a) Ein im Zwischenspeicher fehlendes Postfach löst einen frischen Abruf aus,
    bevor es als „nicht in EXO“ gilt (exo_mailboxes.resolve_guid_frisch).
(b) Der 403 der Zugriffsprüfungen wird bei „wartet auf Exchange“ zu „wartet“.
(c) Beim Richtlinien-403 empfiehlt die Abwesenheitsprüfung keine
    Berechtigungsprüfung mehr.
"""
from __future__ import annotations

import ast
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import abwesenheit
import exo_mailboxes
import health_check

APP = Path(__file__).resolve().parents[1] / "app"


def _cfg(**f):
    e = {"primary": "neu@firma.at", "verarbeiten": True, "sig": False, "smime": False,
         "aktiviert_seit": datetime.now(timezone.utc).isoformat()}
    e.update(f)
    return e


RAOP = ('Probe nicht gesendet: sendMail HTTP 403: {"error":{"code":"ErrorAccessDenied","message":'
        '"Access to OData is disabled: [RAOP] : Blocked by tenant configured AppOnly AccessPolicy settings."}}')


def _vor(stunden):
    return (datetime.now(timezone.utc) - timedelta(hours=stunden)).isoformat()


def _richtlinie(detail):
    r = health_check._make_result("error", detail)
    r[health_check.FREIGABE_403] = True
    return r


def _checks():
    return {"graph_postfach": _richtlinie("HTTP 403"),
            "abwesenheit": _richtlinie("Kein Zugriff"),
            "exo_mailbox": health_check._make_result("ok", "da"),
            "dg_member": health_check._make_result("ok", "Mitglied")}


def test_wartet_statt_fehler_in_der_frist():
    c = health_check._wartezeit_anwenden(_checks(), _cfg(), None)
    assert c["graph_postfach"]["status"] == "wartet"
    assert c["abwesenheit"]["status"] == "wartet"
    assert health_check._compute_overall(c) == "wartet"


@pytest.mark.parametrize("cfg", [
    _cfg(sig=True),                                                                     # schon aktiv
    _cfg(verarbeiten=False),                                                            # nicht aktiviert
    _cfg(bereit=True),                                                                  # Probe hat gegriffen
])
def test_fehler_bleibt_fehler_ausserhalb_der_wartezeit(cfg):
    c = health_check._wartezeit_anwenden(_checks(), cfg, None)
    assert c["graph_postfach"]["status"] == "error"
    assert health_check._compute_overall(c) == "error"


def test_anderer_fehler_bleibt_rot_auch_in_der_wartezeit():
    c = _checks()
    c["exo_mailbox"] = health_check._make_result("error", "nicht in EXO")
    c = health_check._wartezeit_anwenden(c, _cfg(), None)
    assert health_check._compute_overall(c) == "error"


def test_prueflauf_wendet_wartezeit_vor_dem_speichern_an():
    baum = ast.parse((APP / "health_check.py").read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(baum) if isinstance(n, ast.AsyncFunctionDef)
              and n.name == "run_checks_for_mailbox")
    aufrufe = [n.func.id for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
    assert "_wartezeit_anwenden" in aufrufe


def test_oberflaeche_kennt_wartet():
    html = (APP / "webui" / "templates" / "mailboxes.html").read_text(encoding="utf-8")
    for karte in ("_STATUS_FARBE", "_STATUS_ZEICHEN", "_STATUS_TEXT"):
        zeile = next(z for z in html.splitlines() if z.startswith(f"var {karte} ="))
        assert "wartet:" in zeile, karte


@pytest.mark.parametrize("grund,rat", [(abwesenheit.RICHTLINIE, False), (abwesenheit.ZUSTIMMUNG, True)])
def test_abwesenheit_rat_nach_ursache(monkeypatch, grund, rat):
    monkeypatch.setattr(health_check.settings_store, "get",
                        lambda k, d=None: True if k == "ABWESENHEIT_AKTIV" else d)

    async def _lesen(email, token):
        return "kein_zugriff", None
    monkeypatch.setattr(abwesenheit, "_get_setting", _lesen)
    monkeypatch.setattr(abwesenheit, "_zugriff_laden", lambda: {"neu@firma.at": {"grund": grund}})
    r = asyncio.run(health_check._check_abwesenheit("neu@firma.at", "token"))
    assert r["status"] == "error"
    assert ("MailboxSettings.ReadWrite" in r["detail"]) is rat


def test_unbekanntes_postfach_loest_einen_frischen_abruf_aus(monkeypatch):
    stand = {"liste": []}
    abrufe = []

    def _liste(*args, **kw):
        if (args and args[0]) or kw.get("force"):
            abrufe.append(1)
            stand["liste"] = [{"guid": "g-1", "primary": "neu@firma.at", "addresses": ["neu@firma.at"]}]
        return stand["liste"]
    monkeypatch.setattr(exo_mailboxes, "list_mailboxes", _liste)
    monkeypatch.setattr(exo_mailboxes, "_frisch_ts", exo_mailboxes._ABGELAUFEN)
    assert exo_mailboxes.resolve_guid_frisch("neu@firma.at") == "g-1"
    assert len(abrufe) == 1
    # Ein wirklich fehlendes Postfach: innerhalb der Pause kein weiterer Abruf
    assert exo_mailboxes.resolve_guid_frisch("weg@firma.at") is None
    assert len(abrufe) == 1


def test_gesundheit_und_speichern_nutzen_den_frischen_weg():
    assert "resolve_guid_frisch(email)" in (APP / "health_check.py").read_text(encoding="utf-8")
    assert "exo_mailboxes.frisch_abrufen" in (APP / "webui" / "routen" / "mailboxes.py").read_text(encoding="utf-8")


# ── Add-in-Frist ab der Aktivierung des Postfachs (v1.13.5) ─────────────────
def test_addin_frist_zaehlt_ab_aktivierung(monkeypatch):
    import addin_verteilung as av
    jetzt = datetime.now(timezone.utc)
    vor_zehn_tagen = jetzt - timedelta(days=10)
    monkeypatch.setattr(av, "ist_aktuell", lambda ist, soll: False)
    monkeypatch.setattr(av, "im_katalog_aktuell", lambda art, soll: False)
    monkeypatch.setattr(av, "erstmals", lambda art, soll: vor_zehn_tagen)
    # Bestandspostfach (ohne aktiviert_seit) nach 10 Tagen ohne Add-in: Zuweisung prüfen
    assert av.einordnen("verfassen", "2.0", "", jetzt=jetzt) == av.ZUWEISUNG
    # Eben aktiviertes Postfach: noch in der Frist, kein Fehler
    assert av.einordnen("verfassen", "2.0", "", jetzt=jetzt,
                        seit=jetzt - timedelta(hours=1)) == av.NICHT_INSTALLIERT
    # Nach Ablauf der Frist auch für das neue Postfach wieder eine Aufgabe
    assert av.einordnen("verfassen", "2.0", "", jetzt=jetzt,
                        seit=jetzt - timedelta(days=4)) == av.ZUWEISUNG


def test_addin_aufrufer_geben_die_aktivierung_mit():
    hc = (APP / "health_check.py").read_text(encoding="utf-8")
    ab = (APP / "abnahme.py").read_text(encoding="utf-8")
    assert 'av.einordnen(art, a["version"], ist, seit=seit)' in hc
    assert 'seit=verarbeitung._zeit((cfg or {}).get("aktiviert_seit"))' in hc
    assert 'av.einordnen(art, soll, c.get("ist") or "", seit=seit)' in ab


# ── Regelprobe kann in der Wartezeit nicht senden (v1.13.9) ─────────────────
def test_regelprobe_403_in_der_wartezeit_wartet():
    c = _checks()
    c["regel_greift"] = health_check._make_result("warn", RAOP)
    c = health_check._wartezeit_anwenden(c, _cfg(), None)
    assert c["regel_greift"]["status"] == "wartet"
    assert health_check._compute_overall(c) == "wartet"


def test_regelprobe_anderer_fehler_bleibt():
    c = _checks()
    c["regel_greift"] = health_check._make_result("warn", "Probe nicht gesendet: HTTP 500")
    c = health_check._wartezeit_anwenden(c, _cfg(), None)
    assert c["regel_greift"]["status"] == "warn"


def test_beide_schreibwege_der_regelprobe_wenden_die_wartezeit_an():
    hc = (APP / "health_check.py").read_text(encoding="utf-8")
    rp = (APP / "regel_probe.py").read_text(encoding="utf-8")
    assert "_wartezeit_anwenden(checks, adr_idx.get(email.lower()), health.get(email))" in hc
    assert "health_check._wartezeit_anwenden(checks, cfg, eintrag)" in rp


# ── Kein fester Zeitrahmen: Zustand + Obergrenze 24 h (v1.13.12) ────────────
@pytest.mark.parametrize("stunden", [0, 2, 4, 8, 23.9])
def test_wartet_solange_der_zustand_passt(stunden):
    """3 h reichten auf der VM nicht (gemessen 28.11.: über 3½ h) — es gibt keine feste Frist."""
    c = _checks()
    c["regel_greift"] = health_check._make_result("warn", RAOP)
    c = health_check._wartezeit_anwenden(c, _cfg(aktiviert_seit=_vor(stunden)), None)
    assert {c[n]["status"] for n in health_check._WARTEN_PRUEFUNGEN} == {"wartet"}
    assert health_check._compute_overall(c) == "wartet"


def test_nach_24_h_fehler_mit_hinweis_auf_microsoft():
    c = _checks()
    c["regel_greift"] = health_check._make_result("warn", RAOP)
    c = health_check._wartezeit_anwenden(c, _cfg(aktiviert_seit=_vor(24.1)), None)
    for n in health_check._WARTEN_PRUEFUNGEN:
        assert c[n]["status"] == "error", n
        assert c[n]["detail"].startswith("Freigabe wirkt seit über 24 h nicht"), c[n]["detail"]
    # zweimal angewandt (Prüflauf + Regelprobe): Hinweis nicht doppelt
    c = health_check._wartezeit_anwenden(c, _cfg(aktiviert_seit=_vor(24.1)), None)
    assert c["graph_postfach"]["detail"].count("Freigabe wirkt seit") == 1


def test_anderer_403_ohne_richtlinie_bleibt_fehler():
    c = _checks()
    c["graph_postfach"] = health_check._make_result("error", "HTTP 403")      # ohne Merkmal
    c["regel_greift"] = health_check._make_result(
        "warn", 'Probe nicht gesendet: sendMail HTTP 403: {"error":{"code":"ErrorAccessDenied"}}')
    c = health_check._wartezeit_anwenden(c, _cfg(), None)
    assert c["graph_postfach"]["status"] == "error"
    assert c["regel_greift"]["status"] == "warn"
    assert c["abwesenheit"]["status"] == "wartet"


def test_nicht_in_der_verteilerliste_wartet_nicht():
    c = _checks()
    c["dg_member"] = health_check._make_result("error", "Nicht in Distribution Group")
    c = health_check._wartezeit_anwenden(c, _cfg(), None)
    assert c["graph_postfach"]["status"] == "error"


class _Antwort:
    def __init__(self, code, text):
        self.status_code, self.text = code, text

    def json(self):
        import json
        return json.loads(self.text)


@pytest.mark.parametrize("text,merkmal", [
    ('{"error":{"code":"ErrorAccessDenied","message":"Access to OData is disabled: [RAOP] : Blocked"}}', True),
    ('{"error":{"code":"ErrorAccessDenied","message":"Access is denied. Check credentials."}}', False),
])
def test_graph_postfach_setzt_merkmal_nur_beim_richtlinien_403(monkeypatch, text, merkmal):
    class _Client:
        def __init__(self, *a, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False
        async def get(self, *a, **k): return _Antwort(403, text)
    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    r = asyncio.run(health_check._check_graph_postfach("neu@firma.at", "token"))
    assert r["status"] == "error"
    assert (r.get(health_check.FREIGABE_403) is True) is merkmal


def test_abwesenheit_setzt_merkmal_nur_bei_richtlinie(monkeypatch):
    monkeypatch.setattr(health_check.settings_store, "get",
                        lambda k, d=None: True if k == "ABWESENHEIT_AKTIV" else d)

    async def _lesen(email, token):
        return "kein_zugriff", None
    monkeypatch.setattr(abwesenheit, "_get_setting", _lesen)
    for grund, merkmal in ((abwesenheit.RICHTLINIE, True), (abwesenheit.ZUSTIMMUNG, False)):
        monkeypatch.setattr(abwesenheit, "_zugriff_laden", lambda g=grund: {"neu@firma.at": {"grund": g}})
        r = asyncio.run(health_check._check_abwesenheit("neu@firma.at", "token"))
        assert (r.get(health_check.FREIGABE_403) is True) is merkmal, grund
