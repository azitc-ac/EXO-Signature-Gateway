"""Bestelldateien (Schlüssel und Metadaten mit E-Mail-Adresse) entstehen mit 600."""
from __future__ import annotations

import os
import stat

import hub_orders


def _modus(p) -> int:
    return stat.S_IMODE(os.stat(p).st_mode)


def test_neue_bestellung_nur_fuer_den_besitzer(tmp_path, monkeypatch):
    monkeypatch.setattr(hub_orders, "_DIR", tmp_path / "hub_orders")
    alt = os.umask(0o022)
    try:
        hub_orders.save_pending("abc123", "max@firma.at", "test", b"-----BEGIN PRIVATE KEY-----\n")
    finally:
        os.umask(alt)
    assert _modus(tmp_path / "hub_orders" / "abc123.key") == 0o600
    assert _modus(tmp_path / "hub_orders" / "abc123.json") == 0o600
