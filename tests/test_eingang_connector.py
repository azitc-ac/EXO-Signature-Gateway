"""Eingangs-Connector aus dem Modus SMTP: in den Graph-Modi eine Altlast (eingang_connector.py).

Zwei Fehler wären teuer: Er verschwindet, obwohl noch Post darüber läuft, oder er fehlt nach der Rückkehr zu SMTP.
"""
import json
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import abnahme
import eingang_connector as ec
import exo_mailboxes
import settings_store
import waechter_regel

SKRIPT = Path(__file__).resolve().parent.parent / "app" / "scripts" / "eingang_connector.ps1"
DA = {"ok": True, "found": True, "vermerk": True, "treffer": 0, "letzter": "", "gelesen": 0, "gesamt": 0, "ohne_details": 0}
WEG = {"ok": True, "found": False}


@pytest.fixture
def lage(monkeypatch, tmp_path):
    """Echter settings_store; `antworten` = was das Skript der Reihe nach liefert, zurück kommen seine Aufrufe."""
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    settings_store.update({"GATEWAY_NAME": "Mein Tor", "REINJECT_MODE": "graph_plus", "EXO_CONNECTOR_CREATED": True})
    monkeypatch.setattr(ec, "_ausgangsadresse", lambda: "192.0.2.7")
    monkeypatch.setattr(exo_mailboxes, "hybrid_addresses", lambda: set())

    def start(*antworten):
        aufrufe, rest = [], list(antworten)

        def ps(skript, regeln=None, extra=()):
            aufrufe.append((regeln, dict(zip(extra[::2], extra[1::2]))))
            return rest.pop(0)
        monkeypatch.setattr(waechter_regel, "ps_regelskript", ps)
        return aufrufe
    return start


def _entfernt(aufrufe):
    return [n for n, x in aufrufe if x.get("-Aktion") == "entfernen"]


@pytest.mark.parametrize("antwort, zustand", [
    (WEG, ec.KEINER), (DA, ec.FREI), ({**DA, "gesamt": 3, "gelesen": 3}, ec.FREI),
    ({**DA, "gesamt": 3, "gelesen": 3, "treffer": 1, "letzter": "2026-12-20T10:00:00Z"}, ec.BENUTZT),
    ({**DA, "gesamt": 90, "gelesen": 30}, ec.UNKLAR),                         # nicht alles gelesen
    ({**DA, "gesamt": 3, "gelesen": 3, "ohne_details": 1}, ec.UNKLAR),
    ({**DA, "vermerk": False}, ec.FREMD),
    ({"ok": False, "error": "x"}, ec.UNBEKANNT), (None, ec.UNBEKANNT)])
def test_zustand_und_entfernen_nur_wenn_belegt_unbenutzt(lage, antwort, zustand):
    lage(antwort)
    assert ec.pruefen()["zustand"] == zustand
    aufrufe = lage(antwort, {"ok": True, "entfernt": True}, WEG)
    ergebnis = ec.entfernen("test")
    assert _entfernt(aufrufe) == (["Mein Tor - Inbound"] if zustand == ec.FREI else [])
    assert ergebnis["ok"] is (zustand in (ec.FREI, ec.KEINER))


def test_ohne_ausgangsadresse_kein_knopf(lage, monkeypatch):
    monkeypatch.setattr(ec, "_ausgangsadresse", lambda: "")
    lage(DA)
    assert ec.pruefen()["zustand"] == ec.UNKLAR


@pytest.mark.parametrize("setzen", [
    {"REINJECT_MODE": "smtp"}, {"GRAPH_SMTP_FALLBACK": True},
    {"MAILBOX_CONFIG": {"g1": {"primary": "a@firma.example", "sig": True, "hybrid": True}}}])
def test_wird_er_gebraucht_bleibt_er(lage, setzen):
    lage(DA)
    ec.pruefen()
    assert abnahme._eingang_connector_altlast()["zustand"] == abnahme.OFFEN
    for schluessel, wert in setzen.items():
        if schluessel == "MAILBOX_CONFIG":
            settings_store.aendern(schluessel, lambda _alt, neu=wert: neu)
        else:
            settings_store.update({schluessel: wert})
    aufrufe = lage()
    assert ec.entfernen("test")["ok"] is False and aufrufe == []
    assert abnahme._eingang_connector_altlast()["zustand"] == abnahme.ENTFAELLT


def test_unbelegt_ist_keine_aufgabe_aber_auch_nicht_gruen(lage):
    assert abnahme._eingang_connector_altlast()["zustand"] == abnahme.UNBEKANNT
    lage({**DA, "gesamt": 90, "gelesen": 30})
    ec.pruefen()
    p = abnahme._eingang_connector_altlast()
    assert p["zustand"] == abnahme.UNBEKANNT and "90 Mails" in p["befund"]
    lage(WEG)
    ec.pruefen()
    assert abnahme._eingang_connector_altlast()["zustand"] == abnahme.OK


def _zurueck_zu_smtp(monkeypatch):
    import setup_wizard
    angelegt = []
    monkeypatch.setattr(setup_wizard, "run_exo_connector_setup", lambda **kw: angelegt.append(kw) or {"ok": True, "output": ""})
    settings_store.update({"REINJECT_MODE": "smtp", "PUBLIC_HOSTNAME": "sig.firma.example"})
    ec.nach_moduswechsel("graph_plus")
    return angelegt


def test_zurueck_zu_smtp_legt_den_entfernten_wieder_an(lage, monkeypatch):
    lage(DA, {"ok": True, "entfernt": True}, WEG)
    assert ec.entfernen("test")["ok"]
    lage(WEG, DA)
    (kw,) = _zurueck_zu_smtp(monkeypatch)
    assert not kw.get("skip_inbound_connector") and kw["smtp_proxy_hostname"] == "sig.firma.example"
    assert abnahme._eingang_connector_fehlt()["zustand"] == abnahme.OK and not ec.gemerkt().get("entfernt")


def test_scheitert_das_nachlesen_wird_er_trotzdem_wieder_angelegt(lage, monkeypatch):
    lage(DA, {"ok": True, "entfernt": True}, None)
    assert ec.entfernen("test")["ok"]
    lage(WEG, DA)
    assert len(_zurueck_zu_smtp(monkeypatch)) == 1


def test_nie_vom_gateway_entfernt_dann_nur_die_aufgabe(lage, monkeypatch):
    """Geänderter Gateway-Name: Der echte Connector heißt anders. Von selbst entstünde ein zweiter."""
    lage(WEG)
    assert _zurueck_zu_smtp(monkeypatch) == []
    p = abnahme._eingang_connector_fehlt()
    assert p["zustand"] == abnahme.OFFEN and "Mein Tor - Inbound" in p["befund"]


def test_takt_fragt_exchange_nur_wenn_es_etwas_zu_klaeren_gibt(lage):
    aufrufe = lage(DA, {**DA, "treffer": 1})
    ec.nachsehen()
    ec.nachsehen()
    ec.nachsehen(taeglich=True)                       # „frei“ ändert sich nicht von selbst zum Besseren
    assert len(aufrufe) == 1
    settings_store.force_update({ec.KEY: {**ec.gemerkt(), "zustand": ec.BENUTZT}})
    ec.nachsehen(taeglich=True)
    assert len(aufrufe) == 2
    settings_store.update({"REINJECT_MODE": "smtp"})
    ec.nachsehen()
    assert len(aufrufe) == 2 and ec.laeuft() is False


def test_im_modus_addin_geschieht_nichts(lage):
    aufrufe = lage()
    settings_store.update({"REINJECT_MODE": "addin"})
    ec.nachsehen()
    ec.nach_moduswechsel("graph")
    assert aufrufe == [] and abnahme._eingang_connector_altlast()["zustand"] == abnahme.ENTFAELLT


def test_moduswechsel_im_speicherweg_stoesst_die_pruefung_an():
    quelle = (SKRIPT.parent.parent / "webui" / "routen" / "settings.py").read_text("utf-8")
    assert quelle.index("weg_vorher = settings_store.reinject_mode()") < quelle.index("settings_store.update(clean)") \
        < quelle.index("eingang_connector.nach_moduswechsel")


# ── Das echte Skript gegen ein nachgebautes Exchange ─────────────────────────────────────────────────────────────────

EXO = r'''
$script:T = Get-Content -Raw $env:EXO | ConvertFrom-Json
function Sichern { $script:T | ConvertTo-Json -Depth 6 | Set-Content $env:EXO }
function Connect-ExchangeOnline { [CmdletBinding()] param($AppId, $Certificate, $Organization, [switch]$ShowBanner, [switch]$ShowProgress) }
function Disconnect-ExchangeOnline { param([switch]$Confirm, $ErrorAction) }
function Get-InboundConnector { [CmdletBinding()] param() if ($script:T.kaputt) { throw 'Zeitüberschreitung' }; $script:T.connectoren }
function Remove-InboundConnector { [CmdletBinding()] param($Identity, [switch]$Confirm) $script:T.connectoren = @($script:T.connectoren | Where-Object { $_.Name -ne $Identity }); Sichern }
function Get-MessageTraceV2 { [CmdletBinding()] param($StartDate, $EndDate, $FromIP, $ResultSize) $script:T.mails | Where-Object { $_.ip -eq $FromIP -and ([datetime]$_.Received) -ge $StartDate } }
function Get-MessageTraceDetailV2 { [CmdletBinding()] param($MessageTraceId, $RecipientAddress) ($script:T.mails | Where-Object { $_.MessageTraceId -eq $MessageTraceId } | Select-Object -First 1).details | ForEach-Object { [pscustomobject]@{ Data = $_ } } }
'''
NAME = "Tor & Co - Inbound"
EIGEN = {"Name": NAME, "Comment": "##Managed by Tor & Co, last update: 2026-11-01 10:00##"}
UEBER = '<root><MEP Name="CustomData" Blob="S:InboundConnectorData=Name=Tor &amp; Co - Inbound;ConnectorType=OnPremises"/></root>'
DIREKT = '<root><MEP Name="ConnectorId" String="X\\Default X"/></root>'


def _mail(nr, details, vor_tagen=1, ip="192.0.2.7"):
    t = datetime.now(timezone.utc) - timedelta(days=vor_tagen, minutes=nr)
    return {"MessageTraceId": f"m{nr}", "RecipientAddress": "a@firma.example", "ip": ip, "details": details,
            "Received": t.strftime("%Y-%m-%dT%H:%M:%SZ")}


@pytest.fixture
def skript(tmp_path):
    if not shutil.which("pwsh"):
        pytest.skip("pwsh fehlt")
    text = SKRIPT.read_text("utf-8")
    text, n = re.subn(r"\$cert = \[System.*?EphemeralKeySet\)\n", "$cert = $null\n", text, flags=re.S)
    assert n == 1 and text.count("$ErrorActionPreference = 'Stop'") == 1
    ziel, daten = tmp_path / "s.ps1", tmp_path / "exo.json"
    ziel.write_text(text.replace("$ErrorActionPreference = 'Stop'", "$ErrorActionPreference = 'Stop'\n" + EXO), "utf-8")

    def lauf(connectoren, mails=(), *extra, **mehr):
        daten.write_text(json.dumps({"connectoren": connectoren, "mails": list(mails), **mehr}), "utf-8")
        r = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-File", str(ziel), "-RuleName", NAME, "-GatewayName",
                            "Tor & Co", "-Ip", "192.0.2.7", *extra], capture_output=True, text=True, timeout=60,
                           env={**os.environ, "EXO": str(daten), "TZ": "Europe/Vienna"})
        assert r.stdout.strip(), r.stderr
        return json.loads(r.stdout.strip().splitlines()[-1]), json.loads(daten.read_text("utf-8"))["connectoren"]
    return lauf


def test_skript_erkennt_post_ueber_den_connector(skript):
    d, _ = skript([EIGEN], [_mail(1, [DIREKT]), _mail(2, [DIREKT, UEBER]), _mail(3, [UEBER], ip="198.51.100.1"),
                            _mail(4, [UEBER], vor_tagen=9)])
    assert (d["found"], d["vermerk"], d["gesamt"], d["gelesen"], d["treffer"]) == (True, True, 2, 2, 1)
    assert d["letzter"].endswith("Z") and ec._bewerten(d, "192.0.2.7")[0] == ec.BENUTZT


def test_skript_ohne_post_und_mit_grenze(skript, lage):
    assert ec._bewerten(skript([EIGEN])[0], "192.0.2.7")[0] == ec.FREI
    d, _ = skript([EIGEN], [_mail(n, [DIREKT]) for n in range(4)], "-Hoechstens", "3")
    assert (d["gesamt"], d["gelesen"], d["treffer"]) == (4, 3, 0) and ec._bewerten(d, "192.0.2.7")[0] == ec.UNKLAR
    d, _ = skript([EIGEN], [_mail(1, [])])
    assert d["ohne_details"] == 1


def test_skript_liest_wirklich_die_neuesten(skript):
    """Mehr Mails als gelesen werden, Kennungen ohne Bezug zur Zeit, je Mail zwei Empfänger: Die neueste lief über den
    Connector und muss unter den gelesenen sein."""
    kennungen = [f"{(n * 7919) % 100000:05d}-{n}" for n in range(40)]
    mails = [{**_mail(n, [UEBER] if n == 0 else [DIREKT]), "MessageTraceId": k} for n, k in enumerate(kennungen)]
    mails[0]["MessageTraceId"] = "zzz"                                  # alphabetisch die letzte, zeitlich die neueste
    doppelt = [{**m, "RecipientAddress": "b@firma.example"} for m in mails]
    d, _ = skript([EIGEN], [m for paar in zip(mails, doppelt) for m in paar][::-1])
    assert (d["gesamt"], d["gelesen"], d["treffer"]) == (40, 30, 1), d
    assert d["letzter"] == mails[0]["Received"] and ec._bewerten(d, "192.0.2.7")[0] == ec.BENUTZT


def test_skript_unterscheidet_fehlt_von_nicht_lesbar(skript):
    assert skript([{**EIGEN, "Name": "Anderes - Inbound"}])[0] == {"ok": True, "found": False}
    assert skript([EIGEN], kaputt=True)[0]["ok"] is False


def test_skript_entfernt_nur_den_eigenen(skript):
    anderer = {"Name": "Relay - Inbound", "Comment": ""}
    d, rest = skript([EIGEN, anderer], (), "-Aktion", "entfernen")
    assert d["ok"] and [c["Name"] for c in rest] == ["Relay - Inbound"]
    d, rest = skript([{**EIGEN, "Comment": "von Hand"}, anderer], (), "-Aktion", "entfernen")
    assert d["ok"] is False and len(rest) == 2


# ── Modus SMTP: passt der Connector zum Zertifikat? ──────────────────────────

@pytest.mark.parametrize("antwort, namen, offen", [
    ({"zertifikat": "gw.firma.example"}, {"gw.firma.example"}, ""), ({"zertifikat": "GW.firma.example"}, {"*.firma.example"}, ""),
    ({"zertifikat": "*.firma.example"}, {"gw.firma.example"}, ""),
    ({"zertifikat": "alt.firma.example"}, {"gw.firma.example"}, "erwartet ein Zertifikat für alt.firma.example"),
    ({"zertifikat": "gw.firma.example", "aus": True}, {"gw.firma.example"}, "ausgeschaltet"),
    ({"zertifikat": ""}, {"gw.firma.example"}, ""),                              # Exchange nennt keinen Namen: nichts behaupten
    ({"zertifikat": "alt.firma.example"}, set(), "")])                           # Zertifikat nicht lesbar: ebenso
def test_smtp_connector_passt_zum_zertifikat(lage, monkeypatch, antwort, namen, offen):
    import smtp_cert
    settings_store.update({"REINJECT_MODE": "smtp"})
    aufrufe = lage({**DA, **antwort})
    monkeypatch.setattr(smtp_cert, "zert_namen", lambda pfad: namen)
    ec.nachsehen(taeglich=True)
    assert len(aufrufe) == 1 and aufrufe[0][1]["-Ip"] == "", "täglich, ohne Nachrichtenverfolgung"
    p = abnahme._eingang_connector_fehlt()
    assert (p["zustand"] == abnahme.OFFEN) is bool(offen) and offen in p["befund"], p
    assert not offen or "neu einrichten" in p["zu_tun"]
