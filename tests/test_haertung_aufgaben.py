"""Aufgaben zur Herkunftsprüfung und zur Quell-IP-Liste.

Beide Aufgaben melden nur Dauerzustände: Post ohne Tenant-Kennung an mehreren Tagen, eine nach dem Anlauf leere Liste
der Exchange-Bereiche. Ein Ausreißer, der Anlauf und eine bewusst ausgeschaltete Prüfung melden nichts."""
import json
import time
from datetime import datetime, timedelta, timezone

import pytest

import abnahme
import settings_store
import smtp_acl
import stats


@pytest.fixture
def einst(monkeypatch):
    werte = {}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, d))
    return werte


def _tage(monkeypatch, tmp_path, tage_mit_treffern):
    """Tageszähler: für jede angegebene Anzahl zurückliegender Tage (0 = heute) ein Treffer."""
    datei = tmp_path / "stats_daily.json"
    heute = stats.heute()
    datei.write_text(json.dumps({(heute - timedelta(days=i)).strftime("%Y-%m-%d"): {"tenant_ohne_kopf": 3}
                                 for i in tage_mit_treffern}))
    monkeypatch.setattr(stats, "_DAILY_FILE", datei)


@pytest.mark.parametrize("treffer,zustand", [([], abnahme.OK), ([0], abnahme.OK), ([5], abnahme.OK),
                                             ([0, 1], abnahme.OFFEN), ([0, 2], abnahme.OFFEN), ([1, 2], abnahme.OFFEN)])
def test_tenant_ohne_kennung_erst_bei_mehreren_tagen(monkeypatch, tmp_path, einst, treffer, zustand):
    _tage(monkeypatch, tmp_path, treffer)
    assert abnahme._tenant_ohne_kennung_anhaltend()["zustand"] == zustand


@pytest.mark.parametrize("schluessel", ["RELAY_TENANT_STRENG", "RELAY_TENANT_CHECK"])
def test_tenant_aufgabe_schweigt_bei_strenger_oder_abgeschalteter_pruefung(monkeypatch, tmp_path, einst, schluessel):
    _tage(monkeypatch, tmp_path, [0, 1, 2])
    einst[schluessel] = schluessel == "RELAY_TENANT_STRENG"
    assert abnahme._tenant_ohne_kennung_anhaltend()["zustand"] == abnahme.OK


def test_tenant_aufgabe_zeigt_auf_die_einstellung_und_ist_ein_banner():
    import aufgaben
    a = {x.kennung: x for x in aufgaben.AUFGABEN}["tenant-ohne-kennung"]
    assert a.link == "/settings/routing#tenant-streng" and a.dringend and a.pruefung is abnahme._tenant_ohne_kennung_anhaltend


def _liste(monkeypatch, einst, bereiche, laeuft_s, alter_tage=0.0, aktiv=True):
    einst["SMTP_SOURCE_ACL_ENABLED"] = aktiv
    monkeypatch.setattr(smtp_acl, "range_count", lambda: bereiche)
    monkeypatch.setattr(smtp_acl, "stand_ts", lambda: time.time() - alter_tage * 86400 if bereiche else 0)
    start = datetime.now(timezone.utc) - timedelta(seconds=laeuft_s)
    monkeypatch.setattr(stats, "get_session_start", lambda: start.isoformat())


@pytest.mark.parametrize("bereiche,laeuft_s,alter,aktiv,zustand", [
    (0, 3600, 0, True, abnahme.OFFEN),       # nach dem Anlauf leer → offen
    (0, 60, 0, True, abnahme.OK),            # eben gestartet → Anlauf
    (0, 3600, 0, False, abnahme.OK),         # bewusst ausgeschaltet → kein Befund dieser Aufgabe
    (80, 3600, 0.1, True, abnahme.OK),       # geladen und frisch
    (80, 3600, 5, True, abnahme.OFFEN),      # Abruf scheitert seit Tagen
])
def test_quell_ip_liste_leer(monkeypatch, einst, bereiche, laeuft_s, alter, aktiv, zustand):
    _liste(monkeypatch, einst, bereiche, laeuft_s, alter, aktiv)
    assert abnahme._quell_ip_liste_leer()["zustand"] == zustand


def test_beide_pruefungen_sind_in_der_abnahme_und_im_modus_addin_entschieden():
    assert abnahme._tenant_ohne_kennung_anhaltend in abnahme.PRUEFUNGEN
    assert abnahme._quell_ip_liste_leer in abnahme.PRUEFUNGEN
    assert "_tenant_ohne_kennung_anhaltend" in abnahme.NUR_MIT_GATEWAY and "_quell_ip_liste_leer" in abnahme.NUR_MIT_GATEWAY


# ── Regelprobe und Graph-Rückfall im Modus smtp ───────────────────────────────

def test_regelprobe_im_smtp_modus_erklaert_die_fehlende_berechtigung(monkeypatch, einst):
    import regel_probe
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "smtp")
    plan = {"hybrid": False, "postfach": "a@firma.example"}
    for fehler in ("sendMail HTTP 403: Access is denied", "Kein Graph-Token", "sendMail HTTP 401: x"):
        t = regel_probe._smtp_modus_hinweis(plan, fehler)
        assert "Mail.Send" in t and "Signatur und S/MIME" in t and "eigene Post des Gateways" in t, fehler
    assert regel_probe._smtp_modus_hinweis(plan, "Graph nicht erreichbar (ConnectError)") == ""    # kein Berechtigungsfehler
    assert regel_probe._smtp_modus_hinweis({**plan, "hybrid": True}, "sendMail HTTP 403") == ""
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "graph")
    assert regel_probe._smtp_modus_hinweis(plan, "sendMail HTTP 403") == ""


def test_regelprobe_befund_bleibt_warn_und_die_freigabe_wartezeit_erkennt_ihn_weiter(monkeypatch):
    """Der Zusatztext steht HINTER dem Fehler: Die Wartezeit-Erkennung (Richtlinien-403) sucht im Text."""
    import health_check
    import regel_probe
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "smtp")
    fehler = "sendMail HTTP 403: ... [RAOP] ..."
    detail = f"Probe nicht gesendet: {fehler}" + regel_probe._smtp_modus_hinweis({"hybrid": False}, fehler)
    assert detail.startswith("Probe nicht gesendet: sendMail HTTP 403")
    c = {"status": "warn", "detail": detail}
    import abwesenheit
    monkeypatch.setattr(abwesenheit, "zugriff_ursache", lambda d: abwesenheit.RICHTLINIE)
    assert health_check._wartet_auf_freigabe("regel_greift", c) is True


@pytest.mark.parametrize("modus,token,zustand,text", [("graph", "t", abnahme.ENTFAELLT, ""),
                                                      ("smtp", "t", abnahme.OK, "Graph-Zugang vorhanden"),
                                                      ("smtp", None, abnahme.OK, "Graph-Rückfall nicht verfügbar")])
def test_graph_rueckfall_zeile(monkeypatch, modus, token, zustand, text):
    import graph_client
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: modus)
    monkeypatch.setattr(graph_client, "_acquire_token", lambda: token)
    p = abnahme._graph_rueckfall()
    assert p["zustand"] == zustand and text in p["befund"]
