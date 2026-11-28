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


def test_zurueckgehaltene_mail_nur_fuer_den_besitzer(tmp_path, monkeypatch):
    """Mailinhalt im Fallnetz: Datei 600, Ordner 700 (v1.13.7)."""
    import held_mails
    monkeypatch.setattr(held_mails, "_HELD_DIR", tmp_path / "held_mails")
    alt = os.umask(0o022)
    try:
        mid = held_mails.hold("max@firma.at", ["erika@firma.at"],
                              b"From: max@firma.at\r\nSubject: x\r\n\r\nInhalt\r\n")
    finally:
        os.umask(alt)
    assert _modus(tmp_path / "held_mails" / f"{mid}.json") == 0o600
    assert _modus(tmp_path / "held_mails") == 0o700


def test_selfservice_tokens_nur_fuer_den_besitzer(tmp_path, monkeypatch):
    import selfservice
    monkeypatch.setattr(selfservice, "_TOKEN_FILE", tmp_path / "selfservice_tokens.json")
    alt = os.umask(0o022)
    try:
        selfservice.generate_token("max@firma.at")
    finally:
        os.umask(alt)
    assert _modus(tmp_path / "selfservice_tokens.json") == 0o600
