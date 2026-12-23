#!/usr/bin/env python3
"""Rendert das Zeichen des Gateways (app/webui/static/favicon.svg) in alle
Rastergrößen, die ausserhalb des Browsers gebraucht werden.

    .venv/bin/python tools/symbole_rendern.py            # alles
    .venv/bin/python tools/symbole_rendern.py --nur-pwa  # nur die zwei 512er

Erzeugt:
  static/favicon.ico            16/32/48 (Browser, Fehlerseiten)
  static/apple-touch-icon.png   180, auf weissem Grund (iOS füllt Transparenz schwarz)
  static/symbol/<n>.png         16 32 64 80 128 192 — Add-in-Symbole (Menüband,
                                Add-in-Liste) und Teams-App (color.png = 192)
  static/symbole/<name>-<n>.png  Symbole der Knöpfe und Gruppen (sammel, schloss, siegel,
                                zahnrad) in allen Befehlsgrößen, aus static/symbole/<name>.svg
  static/symbol/512.png         Homescreen-App (Manifest des Webmails), „any“
  static/symbol/maskable-512.png  dasselbe als „maskable“: weißer Grund, das Zeichen
                                im sicheren Kreis (Radius 40 % der Breite, web.dev
                                „maskable icon“) — Android schneidet sonst nicht
                                zu, sondern setzt das Symbol verkleinert auf Weiß
  static/symbol/quelle.sha256   Prüfsumme des SVG, aus dem gerendert wurde —
                                tests/test_favicon.py schlägt an, wenn das SVG
                                geändert, aber nicht neu gerendert wurde.

Braucht Playwright mit Chromium (wie tools/readme_screenshots.py); das Image
selbst rendert nichts, es liefert die Dateien nur aus.
"""
from __future__ import annotations

import base64
import hashlib
import struct
import sys
import zlib
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
STATIC = WURZEL / "app" / "webui" / "static"
QUELLE = STATIC / "favicon.svg"
SYMBOL = STATIC / "symbol"
ADDIN_GROESSEN = (16, 32, 64, 80, 128, 192)
ICO_GROESSEN = (16, 32, 48)
# Symbole der Knöpfe und Gruppen (static/symbole/<name>.svg → <name>-<n>.png): alle
# Größen, die Microsoft für Befehlssymbole nennt (16, 20 und 32 sind Pflicht).
BEFEHL_NAMEN = ("sammel", "umschlag", "abwesenheit", "verfassen", "schloss", "siegel", "zahnrad", "info")
BEFEHL_GROESSEN = (16, 20, 24, 32, 40, 48, 64, 80, 96, 192)
# Linienfassungen für Teams (outline.png: 32 px, weiß auf transparent) — nur diese eine Größe.
UMRISS_NAMEN = ("abwesenheit-umriss",)
UMRISS_GROESSE = 32


def _png(seite, svg_b64: str, n: int, grund: str = "transparent", rand: int = 0) -> bytes:
    innen = n - 2 * rand
    seite.set_content(
        f'<html><body style="margin:0;background:{grund}">'
        f'<div style="width:{n}px;height:{n}px;display:grid;place-items:center">'
        f'<img src="data:image/svg+xml;base64,{svg_b64}" width="{innen}" height="{innen}">'
        f'</div></body></html>')
    seite.wait_for_function("document.images[0].complete")
    return seite.screenshot(clip={"x": 0, "y": 0, "width": n, "height": n},
                            omit_background=(grund == "transparent"))


def _ico(bilder: dict[int, bytes]) -> bytes:
    """ICO mit eingebetteten PNGs (seit Windows Vista zulässig)."""
    kopf = struct.pack("<HHH", 0, 1, len(bilder))
    eintraege, daten = b"", b""
    versatz = 6 + 16 * len(bilder)
    for n, png in sorted(bilder.items()):
        eintraege += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(png), versatz)
        daten += png
        versatz += len(png)
    return kopf + eintraege + daten


# Maskable: Das Motiv muss ganz im Kreis mit Radius 0,4·n liegen. Gemessen am
# gerenderten Bild: Das Zeichen füllt seinen Kasten nur zu ~93 % in
# der Breite und ist breiter als hoch (~265 × 225 bei 286er Kasten) — die
# halbe Diagonale des Motivs ist damit ~0,6 der Kastenbreite, nicht 0,707.
# Rand 17 % (Kasten 338 px) hält sie bei ~204 ≤ 205 px. Ein grösserer Rand
# (etwa 22 %) liesse das Motiv sichtbar klein erscheinen (etwa 50 % Durchmesser).
MASKABLE_RAND = 0.17


def _pwa(seite, b64: str) -> None:
    (SYMBOL / "512.png").write_bytes(_png(seite, b64, 512))
    (SYMBOL / "maskable-512.png").write_bytes(_png(seite, b64, 512, "#ffffff", rand=round(512 * MASKABLE_RAND)))


def _reinweiss(seite, svg_b64: str, n: int) -> bytes:
    """Jeder Bildpunkt ist Weiß (255, 255, 255) oder ganz durchsichtig, keine Zwischentöne: So verlangt es Microsoft für
    outline.png. Maßgeblich ist, ob der Strich mindestens den halben Bildpunkt deckt (gemessen in 16-facher Größe)."""
    f = 16
    deckung = seite.evaluate("""async ([b64, n, f]) => {
      const bild = new Image(); bild.src = 'data:image/svg+xml;base64,' + b64; await bild.decode();
      const c = document.createElement('canvas'); c.width = c.height = n * f;
      const x = c.getContext('2d'); x.drawImage(bild, 0, 0, n * f, n * f);
      const d = x.getImageData(0, 0, n * f, n * f).data, aus = new Array(n * n).fill(0);
      for (let i = 0; i < n * f * n * f; i++) aus[Math.floor(i / (n * f) / f) * n + Math.floor((i % (n * f)) / f)] += d[i * 4 + 3];
      return aus.map(s => s / (255 * f * f)); }""", [svg_b64, n, f])
    zeilen = b"".join(b"\0" + b"".join(b"\xff\xff\xff\xff" if deckung[z * n + s] >= 0.5 else b"\0\0\0\0" for s in range(n))
                      for z in range(n))

    def block(art: bytes, inhalt: bytes) -> bytes:
        return struct.pack(">I", len(inhalt)) + art + inhalt + struct.pack(">I", zlib.crc32(art + inhalt))
    return (b"\x89PNG\r\n\x1a\n" + block(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0))
            + block(b"IDAT", zlib.compress(zeilen, 9)) + block(b"IEND", b""))


def _umriss(seite, name: str) -> None:
    quelle = base64.b64encode((STATIC / "symbole" / f"{name}.svg").read_bytes()).decode()
    (STATIC / "symbole" / f"{name}-{UMRISS_GROESSE}.png").write_bytes(_reinweiss(seite, quelle, UMRISS_GROESSE))


def main() -> int:
    from playwright.sync_api import sync_playwright
    svg = QUELLE.read_bytes()
    b64 = base64.b64encode(svg).decode()
    SYMBOL.mkdir(exist_ok=True)
    nur_pwa = "--nur-pwa" in sys.argv
    # --nur-befehle name,name: nur diese Knopf-/Gruppensymbole neu rendern (andere Bilder bleiben
    # Byte für Byte, denn ihre Prüfsumme geht in die Fassung der Manifeste ein).
    nur_befehle = next((a.split("=", 1)[1].split(",") for a in sys.argv if a.startswith("--nur-befehle=")), None)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        seite = browser.new_page(device_scale_factor=1)
        if nur_befehle:
            for name in (n for n in nur_befehle if n in UMRISS_NAMEN):
                _umriss(seite, name)
            for name in (n for n in nur_befehle if n not in UMRISS_NAMEN):
                quelle = base64.b64encode((STATIC / "symbole" / f"{name}.svg").read_bytes()).decode()
                for n in BEFEHL_GROESSEN:
                    (STATIC / "symbole" / f"{name}-{n}.png").write_bytes(_png(seite, quelle, n))
            browser.close()
            (STATIC / "symbole" / "quellen.sha256").write_text(
                "".join(f"{hashlib.sha256((STATIC / 'symbole' / (n + '.svg')).read_bytes()).hexdigest()}  {n}.svg\n"
                        for n in BEFEHL_NAMEN + UMRISS_NAMEN))
            print("gerendert:", ", ".join(nur_befehle))
            return 0
        _pwa(seite, b64)
        if nur_pwa:
            browser.close()
            print("gerendert: symbol/512.png, symbol/maskable-512.png")
            return 0
        for n in ADDIN_GROESSEN:
            (SYMBOL / f"{n}.png").write_bytes(_png(seite, b64, n))
        (STATIC / "favicon.ico").write_bytes(_ico({n: _png(seite, b64, n) for n in ICO_GROESSEN}))
        (STATIC / "apple-touch-icon.png").write_bytes(_png(seite, b64, 180, "#ffffff", rand=14))
        for name in UMRISS_NAMEN:
            _umriss(seite, name)
        for name in BEFEHL_NAMEN:
            quelle = base64.b64encode((STATIC / "symbole" / f"{name}.svg").read_bytes()).decode()
            for n in BEFEHL_GROESSEN:
                (STATIC / "symbole" / f"{name}-{n}.png").write_bytes(_png(seite, quelle, n))
        browser.close()
    (SYMBOL / "quelle.sha256").write_text(hashlib.sha256(svg).hexdigest() + "\n")
    (STATIC / "symbole" / "quellen.sha256").write_text(
        "".join(f"{hashlib.sha256((STATIC / 'symbole' / (n + '.svg')).read_bytes()).hexdigest()}  {n}.svg\n"
                for n in BEFEHL_NAMEN + UMRISS_NAMEN))
    print("gerendert:", ", ".join(f"{n}px" for n in ADDIN_GROESSEN), "+ favicon.ico + apple-touch-icon.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
