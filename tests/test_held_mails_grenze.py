"""Die Warteschlange verwirft nie still die älteste Mail — sie kann die einzige Kopie sein."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

import pytest  # noqa: E402

import held_mails  # noqa: E402
import stats  # noqa: E402

ROH = b"From: a@firma.example\r\nTo: b@extern.example\r\nSubject: x\r\n\r\ntext\r\n"


def _halten(n=1):
    return [held_mails._hold("a@firma.example", ["b@extern.example"], ROH, reason="maintenance")
            for _ in range(n)]


def test_ueber_der_warnschwelle_bleibt_jede_mail_erhalten_und_wird_gezaehlt(monkeypatch):
    monkeypatch.setattr(held_mails, "_WARNSCHWELLE", 5)
    vorher = stats.get().get("held_ueber_schwelle", 0)
    ids = _halten(9)
    vorhanden = {m["id"] for m in held_mails.list_all()}
    assert set(ids) <= vorhanden and len(vorhanden) == 9, "keine Mail darf verschwinden"
    assert stats.get().get("held_ueber_schwelle", 0) - vorher == 4


def test_an_der_harten_grenze_wird_abgelehnt_statt_eine_aeltere_zu_verwerfen(monkeypatch):
    monkeypatch.setattr(held_mails, "_HARTE_GRENZE", 3)
    ids = _halten(3)
    vorher = stats.get().get("held_voll", 0)
    with pytest.raises(held_mails.WarteschlangeVoll):
        _halten(1)
    assert {m["id"] for m in held_mails.list_all()} == set(ids), "die drei bleiben unberührt"
    assert stats.get().get("held_voll", 0) - vorher == 1


def test_voll_grund_bei_anzahl_und_bei_platzmangel(monkeypatch):
    assert held_mails.voll_grund() is None
    monkeypatch.setattr(held_mails, "_HARTE_GRENZE", 2)
    _halten(2)
    assert "Grenze" in held_mails.voll_grund()
    monkeypatch.setattr(held_mails, "_HARTE_GRENZE", 100)
    assert held_mails.voll_grund() is None
    monkeypatch.setattr(held_mails, "_MIN_FREI_BYTES", 10 ** 18)
    assert "Speicherplatz" in held_mails.voll_grund()


@pytest.mark.parametrize("grund", ["anzahl", "platz"])
def test_volle_warteschlange_lehnt_vor_250_mit_451_ab(monkeypatch, grund):
    """Nichts wird angenommen, nichts verarbeitet, nichts zugestellt: Exchange/Absender wiederholt."""
    import asyncio
    import handler
    import reinject
    if grund == "anzahl":
        monkeypatch.setattr(held_mails, "_HARTE_GRENZE", 1)
        _halten(1)
    else:
        monkeypatch.setattr(held_mails, "_MIN_FREI_BYTES", 10 ** 18)
    zugestellt = []
    monkeypatch.setattr(reinject, "send", lambda *a, **k: zugestellt.append(a))
    vorher = stats.get().get("held_voll", 0)

    class _U:
        mail_from, rcpt_tos, content = "a@firma.example", ["b@extern.example"], ROH
    antwort = asyncio.run(handler.SignatureHandler().handle_DATA(None, object(), _U()))
    assert antwort.startswith("451 4.3.1"), antwort
    assert zugestellt == []
    assert stats.get().get("held_voll", 0) - vorher == 1


def test_band_zeigt_fuellstand_ab_der_warnschwelle(monkeypatch):
    from webui import deps
    monkeypatch.setattr(held_mails, "_WARNSCHWELLE", 3)
    _halten(2)
    assert deps._bilanz_gemeldet() is None
    _halten(1)
    stand = deps._bilanz_gemeldet()
    assert stand["voll"] == 3 and stand["voll_max"] == held_mails._HARTE_GRENZE
