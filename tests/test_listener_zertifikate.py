"""Ablaufprüfung der Zertifikate des SMTP-Listeners: je Kandidat (separat UND gemeinsam).

Geprüft wird das separate Zertifikat, das als Vorgabe bedient wird. Das gemeinsame deckt die Prüfung
„TLS-Zertifikat“ ab: ein Befund, eine Aufgabe. `smtp_cert.kandidaten()` ist die EINE Liste, aus der Listener
und Prüfung lesen.
"""
from __future__ import annotations

import ast
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "app"))
import abnahme  # noqa: E402
import aufgaben  # noqa: E402
import config  # noqa: E402
import smtp_cert  # noqa: E402


def _schreiben(ordner: Path, tage: int, stem: str = "c") -> tuple[Path, Path]:
    """Selbstsigniertes Zertifikat, das in `tage` Tagen abläuft (negativ = schon abgelaufen)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    schluessel = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "gw.firma.example")])
    jetzt = datetime.now(timezone.utc)
    ende = jetzt + timedelta(days=tage, hours=1)
    beginn = min(jetzt, ende) - timedelta(days=400)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(schluessel.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(beginn).not_valid_after(ende)
            .sign(schluessel, hashes.SHA256()))
    c, k = ordner / f"{stem}.pem", ordner / f"{stem}.key"
    c.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    k.write_bytes(schluessel.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    return c, k


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    """Eigene Ablage für das separate und das gemeinsame Zertifikat — ohne die echte Datenablage."""
    sep = tmp_path / "smtp_tls"
    sep.mkdir()
    gem = tmp_path / "certs"
    gem.mkdir()
    monkeypatch.setattr(smtp_cert, "CERT", sep / "cert.pem")
    monkeypatch.setattr(smtp_cert, "KEY", sep / "key.pem")
    monkeypatch.setattr(config, "SMTP_TLS_CERT", str(gem / "cert.pem"))
    monkeypatch.setattr(config, "SMTP_TLS_KEY", str(gem / "key.pem"))

    def setzen(separat=None, gemeinsam=None):
        for tage, ziel in ((separat, sep), (gemeinsam, gem)):
            if tage is not None:
                c, k = _schreiben(ziel, tage)
                c.rename(ziel / "cert.pem")
                k.rename(ziel / "key.pem")
    return setzen


# Je Fall: welche der beiden Aufgaben ist offen? Ein Befund, eine Aufgabe — nie beide für dasselbe Zertifikat.
@pytest.mark.parametrize("separat, gemeinsam, neu_offen, alt_offen", [
    (-1, 90, True, False),             # separates abgelaufen → nur die neue Aufgabe
    (5, 90, True, False),
    (14, 90, True, False),             # Grenze: genau 14 Tage zählt noch als „bald“
    (60, 90, False, False),
    (90, 5, False, True),              # gemeinsames läuft ab → nur die bestehende Aufgabe
    (90, -3, False, True),
    (None, 3, False, True),
    (None, 90, False, False),
    (60, None, False, True),           # kein gemeinsames Zertifikat: das meldet die bestehende Prüfung
    (-1, 3, True, True),               # beide betroffen → je eine, für JE ein anderes Zertifikat
])
def test_ein_befund_eine_aufgabe(umgebung, separat, gemeinsam, neu_offen, alt_offen):
    umgebung(separat, gemeinsam)
    neu = abnahme._listener_zertifikate()
    alt = abnahme._tls()
    assert (neu["zustand"] == abnahme.OFFEN) is neu_offen, neu
    assert (alt["zustand"] == abnahme.OFFEN) is alt_offen, alt
    if neu_offen:
        assert neu["zu_tun"] and "separat" in neu["befund"] and "gemeinsam" not in neu["befund"]


def test_ohne_separates_zertifikat_ist_die_pruefung_ok(umgebung):
    p = abnahme._listener_zertifikate()
    assert p["zustand"] == abnahme.OK and "TLS-Zertifikat" in p["befund"]


def test_unlesbares_zertifikat_ist_offen_nicht_ok(umgebung, tmp_path):
    umgebung(60, 90)
    smtp_cert.CERT.write_text("kein pem")
    p = abnahme._listener_zertifikate()
    assert p["zustand"] == abnahme.OFFEN and "separat: nicht lesbar" in p["befund"]


def test_kandidatenliste_ist_in_der_reihenfolge_des_vorrangs(umgebung):
    umgebung(60, 90)
    assert [r for r, _c, _k in smtp_cert.kandidaten()] == ["separat", "gemeinsam"]
    smtp_cert.CERT.unlink()
    assert [r for r, _c, _k in smtp_cert.kandidaten()] == ["gemeinsam"]


def test_listener_und_pruefung_lesen_dieselbe_kandidatenliste():
    """Strukturtest: main baut den Listener aus `smtp_cert.kandidaten()` (keine zweite, eigene Liste), und die
    Prüfung liest sie ebenfalls dort."""
    main = (WURZEL / "app" / "main.py").read_text(encoding="utf-8")
    assert "smtp_cert.kandidaten()" in main
    assert "smtp_cert.pfade()" not in main, "main baut die Kandidaten wieder selbst zusammen"
    quelle = ast.get_source_segment((WURZEL / "app" / "abnahme.py").read_text(encoding="utf-8"),
                                    next(n for n in ast.parse((WURZEL / "app" / "abnahme.py").read_text(
                                        encoding="utf-8")).body
                                         if isinstance(n, ast.FunctionDef) and n.name == "_listener_zertifikate"))
    assert "smtp_cert.kandidaten()" in quelle


def test_die_pruefung_ist_registriert_und_als_aufgabe_sichtbar(umgebung):
    assert abnahme._listener_zertifikate in abnahme.PRUEFUNGEN
    a = next(x for x in aufgaben.AUFGABEN if x.kennung == "listener-zertifikate")
    assert a.pruefung is abnahme._listener_zertifikate and a.link == "/settings/routing#smtp-cert"
    umgebung(-1, 90)
    assert a.pruefung()["zustand"] == abnahme.OFFEN
