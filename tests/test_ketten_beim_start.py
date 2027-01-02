"""Fehlende S/MIME-Ketten werden beim Start nachgeladen, nicht erst im Tageslauf.

Ein Zertifikat ohne Kette signiert, bis sie da ist; der Empfänger kann die
Signatur dann nicht bis zur Wurzel prüfen. Im Tageslauf (08:00) vergingen nach
einem Neustart bis zu 24 h. Geprüft am ersten Durchlauf der echten Schleife.
"""
from __future__ import annotations

import inspect
import re

import pytest

import scheduler
import smime_store


class _Ende(Exception):
    pass


def _erster_durchlauf(monkeypatch) -> list[str]:
    """Führt _loop() genau einmal aus; alle anderen Aufgaben sind stillgelegt."""
    aufrufe: list[str] = []
    quelle = inspect.getsource(scheduler._loop)
    for name in set(re.findall(r"\b(_[a-z][a-z_]+)\(\)", quelle)) | set(re.findall(r"_job\('(_[a-z_]+)'", quelle)):
        if name not in ("_ketten_nachtragen", "_loop") and callable(getattr(scheduler, name, None)):
            monkeypatch.setattr(scheduler, name, lambda: None)
    monkeypatch.setattr(scheduler, "_refresh_smtp_acl", lambda: None)
    monkeypatch.setattr(scheduler, "_should_run_daily", lambda _letzter: False)
    monkeypatch.setattr(scheduler, "_regelzustand_faellig", lambda _dauer: False)
    monkeypatch.setattr(smime_store, "ketten_nachtragen", lambda: aufrufe.append("ketten") or 0)

    def schlaf(_s):
        raise _Ende
    monkeypatch.setattr(scheduler.time, "sleep", schlaf)
    with pytest.raises(_Ende):
        scheduler._loop()
    return aufrufe


def test_erster_durchlauf_laedt_ketten(monkeypatch):
    monkeypatch.setattr(scheduler, "_last_ketten_run", scheduler._NIE)
    assert _erster_durchlauf(monkeypatch) == ["ketten"]


def test_danach_erst_nach_dem_takt(monkeypatch):
    monkeypatch.setattr(scheduler, "_last_ketten_run", scheduler.time.monotonic())
    assert _erster_durchlauf(monkeypatch) == []


def test_nicht_mehr_im_tageslauf():
    assert "ketten_nachtragen" not in inspect.getsource(scheduler._run_daily)
