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
    assert a.link == "/advanced#quell-ip" and a.dringend and a.pruefung is abnahme._tenant_ohne_kennung_anhaltend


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
