#!/usr/bin/env python3
"""Erzeugt `winmail_addin_logo.dat`: TNEF-Hülle einer künstlichen Outlook-Mail.

Inhalt wie bei einer Mail aus dem klassischen Outlook mit Signatur des
Verfassen-Add-ins: HTML-Rumpf (PR_HTML) im Word-Gerüst, das Kennzeichen ohne
Anführungszeichen (`<div id=exo-sig-s>`), ein eingebettetes Logo als Anhang mit
Content-ID (PR_ATTACH_CONTENT_ID) und MIME-Typ (PR_ATTACH_MIME_TAG).
Alle Werte sind erfunden; das Logo ist ein einfarbiges Quadrat mit Rahmen.

    python3 tests/daten/tnef_testmail_erzeugen.py     # schreibt die .dat neu

Aufbau (MS-OXTNEF): Signatur 0x223E9F78, Schlüssel; je Attribut Ebene (1 Byte),
Kennung (2 Byte Name, 2 Byte Typ), Länge (4), Daten, Prüfsumme (Bytesumme & 0xFFFF).
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

ZIEL = Path(__file__).resolve().parent / "winmail_addin_logo.dat"
CID = "image001.png@01DD72E0.C19C2720"

# TNEF-Attribute (Name, Typ)
ATT_TNEFVERSION = (0x9006, 0x0008)
ATT_OEMCODEPAGE = (0x9007, 0x0006)
ATT_MAPIPROPS = (0x9003, 0x0006)
ATT_ATTACHRENDDATA = (0x9002, 0x0006)
ATT_ATTACHTITLE = (0x8010, 0x0001)
ATT_ATTACHDATA = (0x800F, 0x0006)
ATT_ATTACHMENT = (0x9005, 0x0006)
EBENE_NACHRICHT, EBENE_ANHANG = 1, 2

# MAPI-Typen
PT_LONG, PT_STRING8, PT_BINARY = 0x0003, 0x001E, 0x0102


def _attribut(ebene: int, kennung: tuple[int, int], daten: bytes) -> bytes:
    name, typ = kennung
    return (struct.pack("<BHHI", ebene, name, typ, len(daten)) + daten
            + struct.pack("<H", sum(daten) & 0xFFFF))


def _laenge_aufgefuellt(daten: bytes) -> bytes:
    rest = (-len(daten)) % 4
    return struct.pack("<I", len(daten)) + daten + b"\x00" * rest


def _mapi(eigenschaften: list[tuple[int, int, object]]) -> bytes:
    """[(Typ, Kennung, Wert)] → MAPI-Eigenschaftsblock."""
    out = struct.pack("<I", len(eigenschaften))
    for typ, kennung, wert in eigenschaften:
        out += struct.pack("<HH", typ, kennung)
        if typ == PT_LONG:
            out += struct.pack("<I", wert)
        elif typ == PT_STRING8:
            out += struct.pack("<I", 1) + _laenge_aufgefuellt(wert.encode("cp1252") + b"\x00")
        elif typ == PT_BINARY:
            out += struct.pack("<I", 1) + _laenge_aufgefuellt(wert)
        else:
            raise ValueError(typ)
    return out


def _png(breite: int = 100, hoehe: int = 100) -> bytes:
    """Einfarbiges Quadrat (Grau) mit dunklerem Rahmen, ohne Bibliotheken."""
    zeilen = b""
    for y in range(hoehe):
        zeile = b"\x00"                                   # Filter: keiner
        for x in range(breite):
            rand = x < 4 or y < 4 or x >= breite - 4 or y >= hoehe - 4
            zeile += bytes((100, 116, 139)) if rand else bytes((226, 232, 240))
        zeilen += zeile

    def stueck(art: bytes, daten: bytes) -> bytes:
        return (struct.pack(">I", len(daten)) + art + daten
                + struct.pack(">I", zlib.crc32(art + daten) & 0xFFFFFFFF))
    return (b"\x89PNG\r\n\x1a\n"
            + stueck(b"IHDR", struct.pack(">IIBBBBB", breite, hoehe, 8, 2, 0, 0, 0))
            + stueck(b"IDAT", zlib.compress(zeilen, 9))
            + stueck(b"IEND", b""))


HTML = f"""<html xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office" \
xmlns:w="urn:schemas-microsoft-com:office:word" xmlns="http://www.w3.org/TR/REC-html40"><head>\
<meta http-equiv=Content-Type content="text/html; charset=utf-8">\
<meta name=Generator content="Microsoft Word 15 (filtered medium)"></head>\
<body lang=DE link="#0563C1" vlink="#954F72" style='word-wrap:break-word'><div class=WordSection1>\
<p class=MsoNormal>Hallo Max,<o:p></o:p></p><p class=MsoNormal><o:p>&nbsp;</o:p></p>\
<p class=MsoNormal>anbei der Entwurf.<o:p></o:p></p><p class=MsoNormal><o:p>&nbsp;</o:p></p>\
<div id=exo-sig-s><table class=MsoNormalTable border=0 cellspacing=0 cellpadding=0 style='border-collapse:collapse'>\
<tr><td style='padding:0in 4.5pt 0in 0in'><p class=MsoNormal><img width=100 height=100 \
style='width:1.0416in;height:1.0416in' id="Bild_x0020_1" src="cid:{CID}" alt="Musterfirma"><o:p></o:p></p></td>\
<td style='border:none;border-left:solid #E2E8F0 1.0pt;padding:0in 0in 0in 4.5pt'>\
<p class=MsoNormal><b><span style='color:#6B7280'>Erika Mustermann</span></b><o:p></o:p></p>\
<p class=MsoNormal><span style='font-size:10.0pt;color:#6B7280'>Musterfirma GmbH</span><o:p></o:p></p>\
<p class=MsoNormal><span style='font-size:10.0pt;color:#6B7280'>Tel. +49 30 1234567 · \
<a href="https://www.example.com">www.example.com</a></span><o:p></o:p></p></td></tr></table></div>\
<p class=MsoNormal><o:p>&nbsp;</o:p></p></div></body></html>"""


def erzeugen() -> bytes:
    png = _png()
    teile = [struct.pack("<IH", 0x223E9F78, 0x0001)]
    teile.append(_attribut(EBENE_NACHRICHT, ATT_TNEFVERSION, struct.pack("<I", 0x00010000)))
    teile.append(_attribut(EBENE_NACHRICHT, ATT_OEMCODEPAGE, struct.pack("<II", 1252, 0)))
    teile.append(_attribut(EBENE_NACHRICHT, ATT_MAPIPROPS, _mapi([
        (PT_LONG, 0x3FDE, 65001),                       # PR_INTERNET_CPID: UTF-8
        (PT_BINARY, 0x1013, HTML.encode("utf-8")),      # PR_HTML
    ])))
    teile.append(_attribut(EBENE_ANHANG, ATT_ATTACHRENDDATA,
                           struct.pack("<HIHHI", 1, 0xFFFFFFFF, 0xFFFF, 0xFFFF, 1)))
    teile.append(_attribut(EBENE_ANHANG, ATT_ATTACHTITLE, b"image001.png\x00"))
    teile.append(_attribut(EBENE_ANHANG, ATT_ATTACHDATA, png))
    teile.append(_attribut(EBENE_ANHANG, ATT_ATTACHMENT, _mapi([
        (PT_STRING8, 0x3707, "image001.png"),           # PR_ATTACH_LONG_FILENAME
        (PT_STRING8, 0x370E, "image/png"),              # PR_ATTACH_MIME_TAG
        (PT_STRING8, 0x3712, CID),                      # PR_ATTACH_CONTENT_ID
    ])))
    return b"".join(teile)


if __name__ == "__main__":
    ZIEL.write_bytes(erzeugen())
    print(f"{ZIEL} geschrieben ({ZIEL.stat().st_size} Byte)")
