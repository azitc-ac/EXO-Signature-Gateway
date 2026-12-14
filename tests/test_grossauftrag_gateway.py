"""Der Hub lehnt Bestellungen über der Grenze für Kartenzahlungen mit HTTP 409 ab
(`grund: grossauftrag`). Das Gateway zeigt die Meldung des Hubs unverändert, fordert nicht zum
Aufladen auf und hält einen Sammellauf an."""
import asyncio
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import hub_client
from test_guthaben_grund import _Antwort, _hub_antwortet

TEXT = "Dieser Betrag (3.120,00 €) liegt über der Grenze für Zahlungen per Karte (1.500,00 €)."
KOERPER = {"ok": False, "grund": "grossauftrag", "betrag_cents": 312000, "schwelle_cents": 150000, "message": TEXT}


def test_bestellung_meldet_den_grund_mit_betraegen(monkeypatch):
    _hub_antwortet(monkeypatch, _Antwort(409, KOERPER))
    r = asyncio.run(hub_client.cert_order("a@x.example", "csr"))
    assert r["ok"] is False and r["grund"] == "grossauftrag"
    assert r["betrag_cents"] == 312000 and r["schwelle_cents"] == 150000 and r["error"] == TEXT


def test_anderer_409_bleibt_ein_gewoehnlicher_fehler(monkeypatch):
    _hub_antwortet(monkeypatch, _Antwort(409, {"ok": False, "message": "Doppelt."}))
    r = asyncio.run(hub_client.cert_order("a@x.example", "csr"))
    assert r["ok"] is False and r.get("grund") != "grossauftrag" and r["error"] == "Doppelt."


def test_sammelstart_meldet_den_grund(monkeypatch):
    _hub_antwortet(monkeypatch, _Antwort(409, KOERPER))
    r = asyncio.run(hub_client.cert_sammel_start("certum", 5))
    assert r["ok"] is False and r["grund"] == "grossauftrag" and r["error"] == TEXT
    assert r["schwelle_cents"] == 150000


def test_hub_provider_wirft_die_eigene_klasse_mit_dem_text_des_hubs(monkeypatch):
    from ca_backends import hub_provider
    import einwilligung

    async def _order(*a, **kw):
        return {"ok": False, "grund": "grossauftrag", "betrag_cents": 312000,
                "schwelle_cents": 150000, "error": TEXT}
    monkeypatch.setattr(hub_client, "cert_order", _order)
    monkeypatch.setattr(hub_client, "cert_is_registered", lambda: True)
    monkeypatch.setattr(einwilligung, "liegt_vor", lambda email: {"von": "test"})
    b = hub_provider.HubProviderBackend({"id": "certum", "label": "Certum"})
    with pytest.raises(hub_client.GrossauftragAbgelehnt) as exc:
        asyncio.run(b.initiate_renewal("a@x.example", {}))
    assert str(exc.value) == TEXT, "der Text des Hubs darf keinen Vorspann bekommen"
    assert exc.value.schwelle_cents == 150000 and exc.value.betrag_cents == 312000
    assert not isinstance(exc.value, hub_client.GuthabenReichtNicht)


def test_einzelbestellung_antwortet_409_mit_dem_text(monkeypatch):
    """Die Route wandelt die Ausnahme in 409 mit dem Hub-Text (nicht 402 „aufladen“, nicht 500)."""
    quelle = (pathlib.Path(hub_client.__file__).parent / "webui/routen/smime.py").read_text(encoding="utf-8")
    i = quelle.index("except hub_client.GrossauftragAbgelehnt as exc:")
    assert "raise HTTPException(409, str(exc))" in quelle[i:i + 300]
    assert i < quelle.index("except Exception as exc:", i), "muss vor dem allgemeinen Fehler stehen"


def test_sammellauf_haelt_bei_der_grenze_an(monkeypatch):
    import ca_backends
    import sammelbestellung as sb

    class _Backend:
        def get_name(self):
            return "hub:certum"

        def is_ready(self):
            return True

        def not_ready_reason(self):
            return ""

        async def initiate_renewal(self, email, cfg, extra=None):
            raise hub_client.GrossauftragAbgelehnt(TEXT, 312000, 150000)
    monkeypatch.setattr(ca_backends, "get_backend", lambda pid: _Backend())
    r = asyncio.run(sb._eine_bestellung("a@x.example", "hub:certum"))
    assert r["ok"] is False and r["grund_kurz"] == "grossauftrag" and r["grund"] == TEXT[:200]
    assert not r.get("fehlbetrag_cents"), "kein Aufladebetrag: Aufladen hilft hier nicht"
