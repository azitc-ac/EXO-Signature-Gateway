"""Abwesenheits-Poll: Lesen gebündelt (Graph $batch) statt je Postfach einzeln.

Mengengerüst: Je Postfach ein Abwesenheits-GET im Lauf plus ein Profil-GET je Stunde. Einzeln wären das bei N Postfächern
N bis 2N Rundreisen (Graph-Antwortzeit L, 16 parallel: N·L/16 je Aufruf); gebündelt zu 20 sind es N/20 bis 2N/20.
Gespeichert wird nichts zusätzlich: die Ergebnisse landen in den vorhandenen Zwischenspeichern (Profil: TTL-Speicher
von get_user; Abwesenheit: nur für die Dauer des Polls im Speicher, höchstens N kleine Einträge)."""
from __future__ import annotations

import asyncio
import math
import time

import pytest

import abwesenheit
import graph_client


class _Antwort:
    def __init__(self, status=200, daten=None, kopf=None):
        self.status_code = status
        self._d = daten or {}
        self.headers = kopf or {}
        self.text = str(daten)

    @property
    def is_success(self):
        return 200 <= self.status_code < 300

    def json(self):
        return self._d


class _Graph:
    """Attrappe: nimmt $batch-Anfragen an; `regel(pfad, versuch)` liefert (status, kopf) je Teilantwort."""

    def __init__(self, regel=None):
        self.posts = 0
        self.gets = 0
        self.versuche: dict[str, int] = {}
        self.regel = regel or (lambda p, n: (200, None))
        self.groessen: list[int] = []

    async def post(self, url, json=None, timeout=None, headers=None):
        assert url.endswith("/$batch")
        self.posts += 1
        teile = json["requests"]
        self.groessen.append(len(teile))
        antw = []
        for t in teile:
            n = self.versuche[t["url"]] = self.versuche.get(t["url"], 0) + 1
            st, kopf = self.regel(t["url"], n)
            antw.append({"id": t["id"], "status": st, "headers": kopf or {}, "body": {"pfad": t["url"]}})
        return _Antwort(200, {"responses": antw})

    async def get(self, *a, **k):          # pragma: no cover - darf im gebündelten Weg nie laufen
        self.gets += 1
        return _Antwort(200, {})


@pytest.fixture(autouse=True)
def _sauber(monkeypatch):
    monkeypatch.setattr(abwesenheit, "_pause_bis", {"t": 0.0})
    monkeypatch.setattr(abwesenheit, "_drosselung", {"n": 0})
    monkeypatch.setattr(abwesenheit, "_PAUSE_STANDARD_S", 0.01)
    abwesenheit._batch_vorab.clear()
    graph_client._user_data_cache.clear()
    yield
    abwesenheit._batch_vorab.clear()
    graph_client._user_data_cache.clear()


def _lauf(coro):
    return asyncio.run(coro)


def test_pfade_werden_zu_zwanzigern_gebuendelt():
    g = _Graph()
    pfade = [f"/users/u{i}@firma.example/x" for i in range(45)]
    erg = _lauf(abwesenheit._batch_lesen(g, "t", pfade))
    assert sorted(g.groessen) == [5, 20, 20] and len(erg) == 45 and g.gets == 0


def test_429_gemeinsame_pause_und_naechstes_buendel_nie_einzeln():
    """Teilantworten mit 429: größtes Retry-After setzt EINE Pause, die Pfade gehen gebündelt erneut hinaus."""
    def regel(p, n):
        if p.endswith("/a") and n == 1:
            return 429, {"Retry-After": "0.02"}
        if p.endswith("/b") and n == 1:
            return 429, {"Retry-After": "0.05"}
        return 200, None
    g = _Graph(regel)
    t0 = time.monotonic()
    erg = _lauf(abwesenheit._batch_lesen(g, "t", ["/u/a", "/u/b", "/u/c"]))
    assert len(erg) == 3 and g.gets == 0
    assert g.posts == 2 and g.groessen == [3, 2]           # zweite Runde: nur die beiden gedrosselten, gebündelt
    assert abwesenheit._drosselung["n"] == 2
    assert time.monotonic() - t0 >= 0.05                    # größtes Retry-After gilt


def test_fuenfhundert_einmal_wiederholt_dann_einzelweg():
    g = _Graph(lambda p, n: (503, None) if p.endswith("/kaputt") else (200, None))
    erg = _lauf(abwesenheit._batch_lesen(g, "t", ["/u/ok", "/u/kaputt"]))
    assert "/u/ok" in erg and "/u/kaputt" not in erg      # offen → Einzelweg im Aufrufer
    assert g.versuche["/u/kaputt"] == 2                    # genau eine Wiederholung


def test_5xx_der_zweiten_runde_wird_nicht_erneut_gebuendelt():
    g = _Graph(lambda p, n: (502, None) if (p.endswith("/z") and n == 1) else (200, None))
    erg = _lauf(abwesenheit._batch_lesen(g, "t", ["/u/z"]))
    assert "/u/z" in erg and g.versuche["/u/z"] == 2


def test_dauerdrosselung_endet_nach_den_wiederholungen():
    g = _Graph(lambda p, n: (429, {"Retry-After": "0"}))
    erg = _lauf(abwesenheit._batch_lesen(g, "t", ["/u/x"]))
    assert erg == {} and g.versuche["/u/x"] == abwesenheit._WIEDERHOLUNGEN + 2


def test_mengengeruest_5000_postfaecher_rundreisen(monkeypatch):
    """5000 Postfächer: Abwesenheit + Profil = 10000 Abfragen → 500 Bündel; mit 0,3 s Antwortzeit und 16 parallel ≈ 9 s
    statt ≈ 187 s einzeln. Grenze: höchstens die Bündelzahl, nie mehr als 1/10 der Einzelaufrufe."""
    monkeypatch.setattr(abwesenheit, "_ueber_ews", lambda u: False)
    g = _Graph()

    class _Ctx:
        async def __aenter__(self):
            return g

        async def __aexit__(self, *a):
            return False
    monkeypatch.setattr(abwesenheit, "_http", lambda: _Ctx())
    monkeypatch.setattr(graph_client, "_build_select_fields", lambda: "id")
    upns = [f"user{i}@firma.example" for i in range(5000)]
    _lauf(abwesenheit._vorab_lesen(upns, "t"))
    assert g.posts == math.ceil(10000 / 20) and g.gets == 0
    assert g.posts * 0.3 / 16 < 12                          # Sekunden bei 0,3 s je Rundreise (Annahme, nicht gemessen)
    assert len(abwesenheit._batch_vorab) == 5000
    assert all(graph_client.profil_im_speicher(u) for u in upns[:50])


def test_bekannte_profile_werden_nicht_erneut_gelesen(monkeypatch):
    monkeypatch.setattr(abwesenheit, "_ueber_ews", lambda u: False)
    monkeypatch.setattr(graph_client, "_build_select_fields", lambda: "id")
    graph_client.profile_vorbelegen("a@firma.example", {"mail": "a@firma.example"})
    g = _Graph()

    class _Ctx:
        async def __aenter__(self):
            return g

        async def __aexit__(self, *a):
            return False
    monkeypatch.setattr(abwesenheit, "_http", lambda: _Ctx())
    _lauf(abwesenheit._vorab_lesen(["a@firma.example", "b@firma.example"], "t"))
    assert g.posts == 1 and sum(g.groessen) == 3            # 2 Abwesenheiten + 1 Profil (b)


def test_get_setting_nimmt_das_vorab_gelesene_ohne_einzelabruf(monkeypatch):
    monkeypatch.setattr(abwesenheit, "_ueber_ews", lambda u: False)
    abwesenheit._batch_vorab["a@firma.example"] = (200, {"status": "disabled"})
    status, setting = _lauf(abwesenheit._get_setting("A@firma.example", "t"))
    assert (status, setting) == ("ok", {"status": "disabled"})
    assert "a@firma.example" not in abwesenheit._batch_vorab


def test_get_setting_403_aus_dem_buendel_ist_kein_zugriff(monkeypatch):
    monkeypatch.setattr(abwesenheit, "_ueber_ews", lambda u: False)
    gemerkt = []
    monkeypatch.setattr(abwesenheit, "_zugriff_merken", lambda u, t, grund=None: gemerkt.append(u))
    abwesenheit._batch_vorab["a@firma.example"] = (403, {"error": {"code": "ErrorAccessDenied"}})
    status, setting = _lauf(abwesenheit._get_setting("a@firma.example", "t"))
    assert (status, setting) == ("kein_zugriff", None) and gemerkt == ["a@firma.example"]


def test_profil_ablauf_streut():
    for i in range(200):
        graph_client.profile_vorbelegen(f"u{i}@firma.example", {})
    abl = [v[1] for v in graph_client._user_data_cache.values()]
    assert max(abl) - min(abl) > 0.2 * graph_client._USER_DATA_TTL
