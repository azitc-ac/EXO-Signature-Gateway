"""Fremde aktive Regel mit StopRuleProcessing VOR einer Gateway-Regel: Warnung. Lesefehler: unbekannt, nie „keine“."""
import pytest

import regel_vorrang as rv

UNSERE = ["Route via GW", "GW - SMIME Signed Inbound", "GW - SMIME Encrypted Inbound"]


def _r(name, rang, stop=False, state="Enabled", mode="Enforce"):
    return {"name": name, "prioritaet": rang, "stop": stop, "state": state, "mode": mode}


def test_stop_regel_vor_der_routing_regel():
    b = rv.bewerten([_r("Fremd", 0, stop=True), _r("Route via GW", 1)], UNSERE)
    assert b["zustand"] == rv.DAVOR and b["davor"] == [{"fremd": "Fremd", "rang": 0, "vor": ["Route via GW"]}]


def test_auch_vor_den_eingehenden_smime_regeln():
    regeln = [_r("Route via GW", 0), _r("Fremd", 1, stop=True), _r("GW - SMIME Signed Inbound", 2, stop=True)]
    b = rv.bewerten(regeln, UNSERE)
    assert b["zustand"] == rv.DAVOR and b["davor"][0]["vor"] == ["GW - SMIME Signed Inbound"]


@pytest.mark.parametrize("fremd", [
    _r("Fremd", 0), _r("Fremd", 0, stop=True, state="Disabled"), _r("Fremd", 0, stop=True, mode="Audit"),
    _r("Fremd", 5, stop=True)])
def test_keine_warnung(fremd):
    """Ohne Stop, deaktiviert, im Testmodus oder HINTER den eigenen Regeln: keine Warnung."""
    assert rv.bewerten([fremd, _r("Route via GW", 1)], UNSERE) == {"zustand": rv.OK, "davor": []}


def test_eigene_stop_regeln_zaehlen_nicht():
    regeln = [_r("Route via GW", 0), _r("GW - SMIME Signed Inbound", 1, stop=True), _r("GW - SMIME Encrypted Inbound", 2, stop=True)]
    assert rv.bewerten(regeln, UNSERE)["zustand"] == rv.OK


def test_ohne_eigene_regel_keine():
    assert rv.bewerten([_r("Fremd", 0, stop=True)], UNSERE)["zustand"] == rv.KEINE


@pytest.fixture
def gemerkt(monkeypatch):
    import settings_store
    daten = {"EXO_CONNECTOR_CREATED": True}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: daten.get(k, d))
    monkeypatch.setattr(settings_store, "force_update", lambda neu: daten.update(neu))
    monkeypatch.setattr(rv, "eigene", lambda: UNSERE)
    return daten


@pytest.mark.parametrize("antwort", [None, {"ok": False, "error": "rule: Zugriff verweigert"}])
def test_lesefehler_ist_unbekannt(gemerkt, monkeypatch, antwort):
    import abnahme
    monkeypatch.setattr(rv.waechter_regel, "ps_regelskript", lambda *a, **k: antwort)
    assert rv.pruefen()["zustand"] == rv.UNBEKANNT
    assert abnahme._regel_vorrang()["zustand"] == abnahme.UNBEKANNT


def test_warnung_in_abnahme_und_aufgabe(gemerkt, monkeypatch):
    import abnahme
    import aufgaben
    monkeypatch.setattr(rv.waechter_regel, "ps_regelskript",
                        lambda *a, **k: {"ok": True, "regeln": [_r("Kunde Stopp", 0, stop=True), _r("Route via GW", 1)]})
    rv.pruefen()
    a = next(a for a in aufgaben.AUFGABEN if a.kennung == "regel-vorrang")
    for p in (abnahme._regel_vorrang(), a.pruefung()):
        assert p["zustand"] == abnahme.OFFEN and "„Kunde Stopp“ (Rang 0) vor „Route via GW“" in p["befund"], p
    monkeypatch.setattr(rv.waechter_regel, "ps_regelskript",
                        lambda *a, **k: {"ok": True, "regeln": [_r("Route via GW", 0), _r("Kunde Stopp", 1, stop=True)]})
    rv.pruefen()
    assert abnahme._regel_vorrang()["zustand"] == abnahme.OK


def test_eine_einzelne_regel_kommt_als_objekt(gemerkt, monkeypatch):
    """ConvertTo-Json macht aus einer Liste mit einem Element ein Objekt."""
    monkeypatch.setattr(rv.waechter_regel, "ps_regelskript", lambda *a, **k: {"ok": True, "regeln": _r("Route via GW", 0)})
    assert rv.pruefen()["zustand"] == rv.OK


def _ps(tmp_path, regeln, fehler=""):
    """get_rule_vorrang.ps1 in echtem pwsh; die Anmeldung ist entfernt, Get-TransportRule eine Attrappe."""
    import json
    import shutil
    import subprocess
    from pathlib import Path
    if not shutil.which("pwsh"):
        pytest.skip("pwsh nicht installiert")
    text = (Path(__file__).resolve().parents[1] / "app" / "scripts" / "get_rule_vorrang.ps1").read_text(encoding="utf-8")
    anfang, anker = text.index("try {\n    $cert"), "$ErrorActionPreference = 'Stop'\n"
    ende = text.index("try {", anfang + 5)
    attrappe = ("$lage = Get-Content -Raw -LiteralPath $env:VORRANG_LAGE | ConvertFrom-Json\n"
                "function Connect-ExchangeOnline { }\nfunction Disconnect-ExchangeOnline { [CmdletBinding()] param($Confirm) }\n"
                "function Get-TransportRule { [CmdletBinding()] param($ResultSize)\n"
                "    if ($lage.fehler) { Write-Error $lage.fehler }\n    @($lage.regeln) }\n")
    text = text[:anfang] + text[ende:]
    text = text.replace(anker, anker + attrappe, 1)
    (tmp_path / "v.ps1").write_text(text, encoding="utf-8")
    (tmp_path / "lage.json").write_text(json.dumps({"regeln": regeln, "fehler": fehler}), encoding="utf-8")
    p = subprocess.run(["pwsh", "-NoLogo", "-NonInteractive", "-NoProfile", "-File", str(tmp_path / "v.ps1")], capture_output=True,
                       text=True, timeout=120, env={**__import__("os").environ, "VORRANG_LAGE": str(tmp_path / "lage.json")})
    zeilen = [z for z in p.stdout.splitlines() if z.strip()]
    assert zeilen, p.stderr[-2000:]
    return json.loads(zeilen[-1])


def test_skript_liest_rang_und_stop(tmp_path):
    d = _ps(tmp_path, [{"Name": "Fremd", "Priority": 0, "State": "Enabled", "Mode": "Enforce", "StopRuleProcessing": True},
                       {"Name": "Route via GW", "Priority": 1, "State": "Enabled", "Mode": "Enforce", "StopRuleProcessing": False}])
    assert d["ok"] is True and rv.bewerten(d["regeln"], UNSERE)["davor"][0]["fremd"] == "Fremd", d


def test_skript_lesefehler_ist_kein_leeres_ergebnis(tmp_path):
    d = _ps(tmp_path, [], fehler="Zugriff verweigert")
    assert d["ok"] is False and "Zugriff verweigert" in d["error"], d
