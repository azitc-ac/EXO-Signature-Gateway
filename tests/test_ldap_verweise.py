"""Verweist ein Domänencontroller auf einen anderen Server, gehen die Zugangsdaten nicht dorthin.

ldap3 folgt Verweisen in der Vorgabe von selbst und meldet sich dort mit denselben Zugangsdaten an, bei einem
ldap://-Verweis ohne Verschlüsselung.
"""
import ast
import socket
import sys
import threading
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))

import ews_bereich as eb  # noqa: E402
import notbetrieb_anmeldung as nba  # noqa: E402


def _antwort(kennung: int, art: int, inhalt: bytes) -> bytes:
    rumpf = bytes([2, 1, kennung, art, len(inhalt)]) + inhalt
    return bytes([0x30, len(rumpf)]) + rumpf


@pytest.fixture
def dc():
    """(Port des Domänencontrollers, Daten beim Server, auf den er verweist)."""
    fremd, eigen, angekommen = socket.create_server(("127.0.0.1", 0)), socket.create_server(("127.0.0.1", 0)), []
    ziel = f"ldap://127.0.0.1:{fremd.getsockname()[1]}/DC=andere,DC=local".encode()
    ok = b"\x0a\x01\x00\x04\x00\x04\x00"

    def annehmen(srv, bedienen):
        while True:
            try:
                c, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=bedienen, args=(c,), daemon=True).start()

    def als_dc(c):
        while daten := c.recv(4096):
            i = 2 if daten[1] < 0x80 else 2 + (daten[1] & 0x7F)      # hinter der Länge folgt die Kennung (02 01 id)
            kennung, art = daten[i + 2], daten[i + 3]
            if art == 0x60:
                c.sendall(_antwort(kennung, 0x61, ok))
            elif art == 0x77:
                c.sendall(_antwort(kennung, 0x78, ok))
            elif art == 0x63:
                c.sendall(_antwort(kennung, 0x65, b"\x0a\x01\x0a\x04\x00\x04\x00\xa3" + bytes([len(ziel) + 2, 4, len(ziel)]) + ziel))

    def als_fremder(c):
        angekommen.append(b"verbunden")
        c.settimeout(2)
        try:
            angekommen.append(c.recv(4096))
        except OSError:
            pass
        c.close()

    threading.Thread(target=annehmen, args=(eigen, als_dc), daemon=True).start()
    threading.Thread(target=annehmen, args=(fremd, als_fremder), daemon=True).start()
    yield eigen.getsockname()[1], angekommen
    eigen.close(), fremd.close()


def test_notbetrieb_anmeldung_folgt_keinem_verweis(dc, monkeypatch):
    import ldap3
    port, angekommen = dc
    monkeypatch.setattr(ldap3.Connection, "start_tls", lambda self, *a, **k: True)
    with pytest.raises(nba.NichtGeprueft) as fehler:              # zählt nicht als Fehlversuch
        nba._ldap_pruefen("max@firma.example", "streng-geheim", {"server": f"ldap://127.0.0.1:{port}", "basis": "DC=andere,DC=local", "ca": ""})
    assert "nicht richtig eingerichtet" in str(fehler.value)
    assert angekommen == [], "Zugangsdaten beim Server, den der Verweis nennt"


def test_zugriffsbereich_nennt_die_falsche_basis(dc):
    import ldap3
    port, angekommen = dc
    v = eb.Verzeichnis.__new__(eb.Verzeichnis)
    v._ldap3, v._geheim, v.basis = ldap3, "x", "DC=andere,DC=local"
    v.c = ldap3.Connection(ldap3.Server("127.0.0.1", port=port, get_info=ldap3.NONE), user="a", password="streng-geheim",
                           raise_exceptions=False, auto_referrals=False)
    assert v.c.bind()
    with pytest.raises(eb.BereichFehler) as fehler:
        v.suchen("(objectClass=user)", ["cn"])
    assert "führt „DC=andere,DC=local“ nicht selbst" in fehler.value.detail and angekommen == []


def test_jede_ldap_verbindung_schaltet_verweise_ab():
    stellen = []
    for p in (WURZEL / "app").rglob("*.py"):
        for k in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(k, ast.Call) and isinstance(k.func, ast.Attribute) and k.func.attr == "Connection" \
                    and isinstance(k.func.value, ast.Name) and "ldap" in k.func.value.id:
                aus = [w.value for w in k.keywords if w.arg == "auto_referrals"]
                stellen.append((p.name, k.lineno, bool(aus) and isinstance(aus[0], ast.Constant) and aus[0].value is False))
    assert len(stellen) >= 3 and all(s[2] for s in stellen), stellen
