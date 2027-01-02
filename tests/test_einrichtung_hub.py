"""Einrichtungsdaten zum Hub (app/einrichtung_hub.py): ab Werk aus, ohne Einwilligung keine Kopfzeile, genau die sieben
Merkmale wie im Text am Schalter und im Hub, Ausschalten schickt einmal „zurückgezogen“, bis der Hub es annimmt."""
import asyncio
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import einrichtung_hub  # noqa: E402
import hub_client  # noqa: E402
import settings_store  # noqa: E402

import hub_baum  # noqa: E402


def _hub_pruefung() -> Path:
    """Prüfung der Gegenseite (HUB_BAUM); ohne sie entfällt der Vergleich über beide Anwendungen."""
    wurzel = hub_baum.pfad()
    if not wurzel:
        pytest.skip(hub_baum.uebersprungen())
    return wurzel / "app" / "einrichtung.py"


@pytest.fixture
def werte(monkeypatch):
    w = {"UPDATE_CHANNEL": "main", "REINJECT_MODE": "graph_plus", "MAILBOX_CONFIG": {"a@firma.at": {"sig": True},
         "b@firma.at": {"sig": True, "smime": True}}, "ABWESENHEIT_AKTIV": True, "NOTBETRIEB_AKTIV": False,
         "SMTP_RELAY_ENABLED": True, "HYBRID_POSTFAECHER": False, "EWS_ONPREM_URL": ""}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: w.get(k, d))
    monkeypatch.setattr(settings_store, "update", lambda u: w.update(u))
    return w


@pytest.fixture
def hub(monkeypatch, werte):
    gesendet = []

    class Antwort:
        status_code = 200

        def json(self):
            return {"ok": True}

    class Client:
        def __init__(self, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def get(self, url, headers):
            if werte.get("_hub_weg"):
                raise OSError("weg")
            gesendet.append(dict(headers))
            return Antwort()
    monkeypatch.setattr(hub_client.httpx, "AsyncClient", Client)
    monkeypatch.setattr(hub_client, "_base", lambda: "https://hub.example")
    monkeypatch.setattr(hub_client, "_key", lambda: "k")
    monkeypatch.setattr(hub_client, "_gateway_headers", lambda key=None: {"X-API-Key": "k"})
    import zert_bedingungen
    monkeypatch.setattr(zert_bedingungen, "merken", lambda d: None)
    return lambda: (asyncio.run(hub_client.cert_eligibility()), gesendet[-1] if gesendet else None)[1]


def test_ab_werk_aus():
    assert settings_store.DEFAULTS["EINRICHTUNG_TEILEN"] is False


def test_ohne_einwilligung_keine_kopfzeile(hub, werte):
    assert einrichtung_hub.KOPF not in hub(), "ausgeschaltet fehlt die Kopfzeile ganz, auch nicht leer"


def test_eingeschaltet_genau_sieben(hub, werte):
    einrichtung_hub.schalten(True, "chefin@firma.at")
    d = json.loads(hub()[einrichtung_hub.KOPF])
    assert d == {"kanal": "main", "betriebsart": "graph_plus", "nutzung": "smime", "abwesenheit": True,
                 "exchange_lokal": False, "ausfallschutz": False, "smtp_relay": True}
    assert werte["_EINRICHTUNG_EINWILLIGUNG"]["von"] == "chefin@firma.at" and werte["_EINRICHTUNG_EINWILLIGUNG"]["an"] is True


def test_keine_zahl_und_kein_name(werte):
    werte["MAILBOX_CONFIG"] = {f"p{i}@firma.at": {"smime": True} for i in range(40)}
    werte["REINJECT_MODE"] = "etwas_neues"
    d = einrichtung_hub.werte()
    assert d["nutzung"] == "smime" and d["betriebsart"] == "smtp"
    assert all(isinstance(v, bool) or v in ("release", "main", "smtp", "graph", "graph_plus", "addin", "signatur", "smime")
               for v in d.values())
    assert "firma.at" not in json.dumps(d) and "40" not in json.dumps(d)


def test_ausschalten_schickt_zurueckgezogen_bis_angenommen(hub, werte):
    einrichtung_hub.schalten(True, "x")
    hub()
    einrichtung_hub.schalten(False, "x")
    werte["_hub_weg"] = True                         # Hub gerade nicht erreichbar
    asyncio.run(hub_client.cert_eligibility())
    assert werte["_EINRICHTUNG_ZURUECK_OFFEN"] is True
    werte["_hub_weg"] = False
    assert hub()[einrichtung_hub.KOPF] == einrichtung_hub.ZURUECK
    assert einrichtung_hub.KOPF not in hub(), "nach der Annahme nicht noch einmal"


def test_ausschalten_ohne_vorheriges_an_schickt_nichts(hub, werte):
    einrichtung_hub.schalten(False, "x")
    assert einrichtung_hub.KOPF not in hub()


def test_text_am_schalter_gateway_und_hub_nennen_dieselben_sieben():
    for name in ("Update-Kanal", "Betriebsart", "nur Signaturen", "S/MIME", "zentrale Abwesenheit", "Exchange lokal",
                 "EXO-Ausfallschutz", "SMTP-Relay"):
        assert name in einrichtung_hub.TEXT, name
    assert set(einrichtung_hub.NAMEN) == set(einrichtung_hub.MERKMALE)
    text = _hub_pruefung().read_text(encoding="utf-8")
    hub_liste = text[text.index("MERKMALE: dict"):text.index("NAMEN =")]
    assert [m for m in einrichtung_hub.MERKMALE] == [z.split('"')[1] for z in hub_liste.splitlines()[1:] if z.strip().startswith('"')]


@pytest.mark.parametrize("art", ["smtp", "graph", "graph_plus", "addin"])
def test_der_hub_nimmt_an_was_das_gateway_sendet(werte, art):
    """Mit der echten Prüfung des Hubs: Lehnte er ab, verwürfe er die Angaben still (ganz, nie teilweise)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("hub_einrichtung", _hub_pruefung())
    hub_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hub_mod)
    werte["REINJECT_MODE"], werte["EINRICHTUNG_TEILEN"] = art, True
    for kanal in ("release", "main"):
        werte["UPDATE_CHANNEL"] = kanal
        assert hub_mod.lesen(einrichtung_hub.kopf()) == einrichtung_hub.werte()
    werte["EINRICHTUNG_TEILEN"], werte["_EINRICHTUNG_ZURUECK_OFFEN"] = False, True
    assert hub_mod.lesen(einrichtung_hub.kopf()) == hub_mod.ZURUECK
