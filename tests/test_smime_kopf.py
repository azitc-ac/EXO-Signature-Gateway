"""Kopfzeile X-Exo-Smime (Knöpfe im Add-in „Senden & S/MIME“) im Gateway.

verschluesseln ≙ #enc, signieren ≙ normale Signatur, keine ≙ #nodigsig; der
Betreff-Auslöser hat Vorrang; der Kopf geht nie hinaus. Durch den echten
`handle_DATA`, mit der Anlage aus test_verschluesselung_nie_klartext.
"""
import asyncio

import pytest

import handler
import smime_kopf
from test_verschluesselung_nie_klartext import (  # noqa: F401
    ABS, ENC, _Sitzung, _Umschlag, _mail, _signieren, _verschluesselung, anlage)


def _lauf(betreff, kopf=None):
    roh = _mail(betreff)
    if kopf is not None:
        roh = f"X-Exo-Smime: {kopf}\r\n".encode() + roh
    return asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(roh)))


@pytest.mark.parametrize("kopf, enc, nodig, erwartet", [
    ("verschluesseln", False, False, (True, False)),
    ("  Verschluesseln ", False, False, (True, False)),     # getrimmt, Groß/Klein egal
    ("signieren", False, False, (False, False)),
    ("keine", False, False, (False, True)),
    ("verschluesseln", True, False, (False, False)),         # Betreff-Auslöser hat Vorrang
    ("keine", False, True, (False, False)),
    ("keine", True, False, (False, False)),
    ("unsinn", False, False, (False, False)),
    ("", False, False, (False, False)),
    (None, False, False, (False, False)),
])
def test_wunsch(kopf, enc, nodig, erwartet):
    assert smime_kopf.wunsch(kopf, enc, nodig) == erwartet


def test_kopf_verschluesseln_verschluesselt_wie_enc(anlage):
    signiert = _signieren(anlage)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag", "verschluesseln").startswith("250")
    assert aufrufe == [["kunde@extern.example"]] and len(signiert) == 1
    (_, _, roh), = [z[:3] for z in anlage["zugestellt"]]
    assert b"Geheimer Inhalt" not in roh and b"x-exo-smime" not in roh.lower()


def test_kopf_keine_unterdrueckt_die_digitale_signatur(anlage):
    signiert = _signieren(anlage)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag", "keine").startswith("250")
    assert signiert == [] and aufrufe == []
    (_, _, roh), = [z[:3] for z in anlage["zugestellt"]]
    assert b"x-exo-smime" not in roh.lower()


def test_kopf_signieren_und_ohne_kopf_signieren_gleich(anlage):
    signiert = _signieren(anlage)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag", "signieren").startswith("250")
    assert _lauf("Vertrag").startswith("250")
    assert len(signiert) == 2 and aufrufe == []
    for z in anlage["zugestellt"]:
        assert b"x-exo-smime" not in z[2].lower()


def test_betreff_enc_gewinnt_gegen_kopf_keine(anlage):
    signiert = _signieren(anlage)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag #enc", "keine").startswith("250")
    assert aufrufe == [["kunde@extern.example"]] and len(signiert) == 1, \
        "der Betreff-Auslöser zählt, der Kopf wird ignoriert"


def test_betreff_nodigsig_gewinnt_gegen_kopf_verschluesseln(anlage):
    signiert = _signieren(anlage)
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag #nodigsig", "verschluesseln").startswith("250")
    assert aufrufe == [] and signiert == []


def test_kopf_ohne_smime_am_postfach_verschluesselt_nicht_klartext(anlage):
    """Verschlüsseln verlangt, aber S/MIME aus: wie bei #enc keine Klartext-Zustellung."""
    anlage["werte"]["MAILBOX_CONFIG"][ABS]["smime"] = False
    aufrufe = _verschluesselung(anlage, (ENC, []))
    assert _lauf("Vertrag", "verschluesseln").startswith("250")
    assert anlage["zugestellt"] == [] and aufrufe == [] and len(anlage["ndr"]) == 1


def test_kopfname_ist_eine_quelle():
    from webui.routen import addin_senden
    assert addin_senden.KOPF == smime_kopf.KOPF == "X-Exo-Smime"


@pytest.mark.parametrize("kopf", ["signieren", "verschluesseln", "keine", "unsinn"])
def test_eintreffen_des_kopfes_wird_protokolliert(anlage, caplog, kopf):
    """Jeder Wert — auch „signieren“ — hinterlässt eine Logzeile mit Wert, Absender und Client."""
    import logging
    with caplog.at_level(logging.INFO, logger="handler"):
        _lauf("Hallo", kopf)
    zeilen = [r.getMessage() for r in caplog.records if "X-Exo-Smime empfangen" in r.getMessage()]
    assert len(zeilen) == 1, zeilen
    assert f": {kopf} von {ABS}" in zeilen[0], zeilen[0]


def test_ohne_kopf_keine_empfangszeile(anlage, caplog):
    import logging
    with caplog.at_level(logging.INFO, logger="handler"):
        _lauf("Hallo")
    assert not [r for r in caplog.records if "X-Exo-Smime empfangen" in r.getMessage()]


def test_anzeigewert_begrenzt_und_einzeilig():
    assert smime_kopf.anzeigewert("a\r\nb  c") == "a b c"
    assert smime_kopf.anzeigewert("x" * 200) == "x" * 60 + "…"
    assert smime_kopf.anzeigewert(None) == ""
