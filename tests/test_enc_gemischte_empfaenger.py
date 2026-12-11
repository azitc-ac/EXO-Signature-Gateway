"""Verschlüsselte Mail an gemischte Empfänger: jeder Empfänger bekommt GENAU EINEN Weg.

`smime_encrypt.encrypt()` liefert bei einem fehlenden Zertifikat nur die FEHLENDEN Empfänger zurück
(`(None, [fehlende])`). Der Portal-Zweig des Handlers legte Portalnachrichten für diese an und kehrte
zurück — wer ein Zertifikat hatte, bekam gar nichts, still und ohne Unzustellbarkeit.

Invariante (Empfänger-Bilanz): Portal-Empfänger ∪ direkt Zugestellte == alle Umschlag-Empfänger,
beide Mengen disjunkt, keiner doppelt. Bcc (nur im Umschlag, nicht in den Köpfen) wird nie offengelegt.
Testdaten erfunden.
"""
import asyncio

import pytest

import handler
from test_verschluesselung_nie_klartext import ABS, ENC, _Sitzung, anlage  # noqa: F401  (Fixture)

MIT_A = "mit.a@extern.example"
MIT_B = "mit.b@extern.example"
OHNE_A = "ohne.a@extern.example"
OHNE_B = "ohne.b@extern.example"
BCC_MIT = "geheim.mit@extern.example"
BCC_OHNE = "geheim.ohne@extern.example"
OHNE = {OHNE_A, OHNE_B, BCC_OHNE}


class _Umschlag:
    def __init__(self, rcpts, to, cc=""):
        self.mail_from = ABS
        self.rcpt_tos = rcpts
        kopf = f"From: {ABS}\r\nTo: {to}\r\n" + (f"Cc: {cc}\r\n" if cc else "")
        self.content = (kopf + "Subject: Vertrag #enc\r\nThread-Topic: Vertrag #enc\r\n"
                        "Message-ID: <m1@firma.example>\r\nMIME-Version: 1.0\r\n"
                        "Content-Type: text/plain; charset=utf-8\r\n\r\nGeheimer Inhalt\r\n").encode()


def _verschluesseln(anlage, verschluesselbar=True):
    import smime_encrypt
    aufrufe = []

    def encrypt(raw, rcpts):
        aufrufe.append(list(rcpts))
        fehlend = [r for r in rcpts if r in OHNE]
        if fehlend:
            return None, fehlend
        return (ENC, []) if verschluesselbar else (None, [])
    anlage["mp"].setattr(smime_encrypt, "encrypt", encrypt)
    return aufrufe


def _lauf(rcpts, to, cc=""):
    return asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(rcpts, to, cc)))


def _bilanz(anlage, rcpts):
    portal = [a[2] for a in anlage["portal"]]
    direkt = [r for z in anlage["zugestellt"] for r in z[1]]
    assert sorted(portal + direkt) == sorted(rcpts), (portal, direkt)       # jeder genau einmal
    return set(portal), set(direkt)


@pytest.mark.parametrize("rcpts,to,cc", [
    ([MIT_A, OHNE_A], f"{MIT_A}, {OHNE_A}", ""),                                   # An: gemischt
    ([MIT_A, OHNE_A, MIT_B], f"{MIT_A}, {OHNE_A}", MIT_B),                          # An + Cc
    ([MIT_A, OHNE_A, BCC_MIT], f"{MIT_A}, {OHNE_A}", ""),                           # Bcc mit Zertifikat
    ([MIT_A, OHNE_A, BCC_OHNE], f"{MIT_A}, {OHNE_A}", ""),                          # Bcc ohne Zertifikat
    ([OHNE_A, MIT_A, OHNE_B, MIT_B, BCC_MIT, BCC_OHNE], f"{OHNE_A}, {MIT_A}", f"{OHNE_B}, {MIT_B}"),
])
def test_gemischt_jeder_empfaenger_genau_ein_weg(anlage, rcpts, to, cc):
    anlage["werte"]["SECURE_PORTAL_ENABLED"] = True
    _verschluesseln(anlage)
    assert _lauf(rcpts, to, cc).startswith("250")
    portal, direkt = _bilanz(anlage, rcpts)
    assert portal == {r for r in rcpts if r in OHNE}
    assert direkt == {r for r in rcpts if r not in OHNE}
    assert len(anlage["zugestellt"]) == 1                      # eine verschlüsselte Zustellung
    roh = anlage["zugestellt"][0][2]
    assert b"Geheimer Inhalt" not in roh and b"pkcs7-mime" in roh        # nie Klartext
    for bcc in (BCC_MIT, BCC_OHNE):                            # Bcc steht in keinem Kopf
        assert bcc.encode() not in roh
    assert anlage["ndr"] == []


def test_alle_ohne_zertifikat_nur_portal(anlage):
    anlage["werte"]["SECURE_PORTAL_ENABLED"] = True
    _verschluesseln(anlage)
    rcpts = [OHNE_A, OHNE_B]
    assert _lauf(rcpts, ", ".join(rcpts)).startswith("250")
    portal, direkt = _bilanz(anlage, rcpts)
    assert direkt == set() and anlage["zugestellt"] == [] and anlage["ereignisse"] == ["portal"]


def test_alle_mit_zertifikat_nur_direkt(anlage):
    anlage["werte"]["SECURE_PORTAL_ENABLED"] = True
    _verschluesseln(anlage)
    rcpts = [MIT_A, MIT_B]
    assert _lauf(rcpts, ", ".join(rcpts)).startswith("250")
    portal, direkt = _bilanz(anlage, rcpts)
    assert portal == set() and anlage["portal"] == [] and anlage["ereignisse"] == ["smime_encrypted"]


def test_gemischt_und_die_mit_zertifikat_nicht_verschluesselbar_alle_ins_portal(anlage):
    """Zertifikat da, Verschlüsselung scheitert (z. B. EC): nie Klartext — alle über das Portal."""
    anlage["werte"]["SECURE_PORTAL_ENABLED"] = True
    _verschluesseln(anlage, verschluesselbar=False)
    rcpts = [MIT_A, OHNE_A]
    assert _lauf(rcpts, ", ".join(rcpts)).startswith("250")
    portal, direkt = _bilanz(anlage, rcpts)
    assert portal == set(rcpts) and anlage["zugestellt"] == []


def test_gemischt_ohne_portal_nichts_geht_hinaus_sondern_ndr(anlage):
    """Portal aus: bisheriges Verhalten bleibt — Unzustellbarkeit, nie Klartext."""
    _verschluesseln(anlage)
    rcpts = [MIT_A, OHNE_A]
    assert _lauf(rcpts, ", ".join(rcpts)).startswith("250")
    assert anlage["zugestellt"] == [] and len(anlage["ndr"]) == 1
