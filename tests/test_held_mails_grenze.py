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
