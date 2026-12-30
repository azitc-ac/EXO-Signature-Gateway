#!/usr/bin/env python3
"""Durchsicht-Gate: rendert ALLE Seiten der Weboberfläche und vergleicht mit der Abnahme.

Jede Seite (hell/dunkel × 1440/390 px) samt laufender Zustände (Aktualisierung läuft/fehlgeschlagen,
Suche im Protokoll, Protokoll mit Zeilen) wird gerendert; je Bild zwei Werte:
  T  Prüfsumme des sichtbaren Textes (exakt: jede Textänderung schlägt an, schriftunabhängig),
  S  grobes Raster des Bildes (Helligkeit je Zelle, 16 Stufen, zlib+base64) — vergleicht mit kleiner
     Toleranz, damit Schriftglättung nicht rot färbt, jede Änderung des Aufbaus oder der Farben aber schon.
„Geändert“ heißt: weicht von docs/durchsicht/<version>.txt ab. Fehlt die Datei, ist es rot.

Aufruf:
    durchsicht_gate.py rendern <ordner>                 Bilder + summen.txt
    durchsicht_gate.py abnahme <ordner> <version> [bekannt …]  schreibt docs/durchsicht/<version>.txt aus summen.txt
                                                       (erst NACH dem Ansehen der Bilder)
    durchsicht_gate.py pruefen <version> [<ordner>]     rendert neu und vergleicht mit der Abnahme
    durchsicht_gate.py vergleichen <ordner> <datei>     nur Vergleich, Liste der Abweichungen

Feste Schrift: DejaVu Sans (fonts-dejavu). Fehlt sie, bricht der Lauf ab (Umgebungsvariable
DURCHSICHT_VORSCHAU=1 erlaubt eine Vorschau mit anderer Schrift; sie ist nie Grundlage einer Abnahme).
Die Abnahme entsteht aus den Summen des CI-Laufs (feste Schrift), nie von einem Entwicklungsrechner.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
ABNAHME = WURZEL / "docs" / "durchsicht"
BREITEN = {"breit": (1440, 900), "schmal": (390, 844)}
RASTER = (32, 48)            # Zellen (Breite, Höhe)
STUFEN = 16
# Toleranz: Anteil der Zellen, die um mehr als eine Stufe abweichen dürfen, und Höhe des Bildes (px).
TOLERANZ_ZELLEN = 0.01
TOLERANZ_HOEHE = 2
KOPF = "# Referenzsummen der Oberflächenbilder (erzeugt mit tools/durchsicht_gate.py, feste Schrift DejaVu Sans)\n"

STIL = ("*{animation:none!important;transition:none!important;caret-color:transparent!important;"
        "font-family:'DejaVu Sans',sans-serif!important}")
# Zu Beginn des Dokuments gibt es noch kein <html>: Das Init-Skript wartet darauf (MutationObserver; sein
# Rückruf läuft vor dem ersten Skript der Seite) und trägt die Schrift dann als Erstes ein.
STIL_FRUEH = ("(() => { const css = " + json.dumps(STIL) + "; const eintragen = () => {"
              " const ziel = document.head || document.documentElement; if (!ziel) return false;"
              " const s = document.createElement('style'); s.textContent = css; ziel.appendChild(s); return true; };"
              " if (!eintragen()) { const o = new MutationObserver(() => { if (eintragen()) o.disconnect(); });"
              " o.observe(document, {childList: true}); } })();")
VERSION_MASKE = re.compile(r"\bv\d+\.\d+\.\d+(?:-[A-Za-z0-9.]+)?\b")   # nur mit „v“: Adressen und Datumsangaben bleiben stehen
# Seiten, die keine Ansicht sind (Antwort endet nie, Weiterleitung, Download, Fremdsystem).
NICHT_RENDERN = {"/log/stream", "/auth/logout", "/auth/callback", "/auth/start", "/auth/start-redirect",
                 "/auth/login/microsoft", "/favicon.ico", "/portal/logo"}
# Für das Bild der ganzen Seite vergrößert der Browser kurz das Fenster. Seiten, die eine Tabelle an die Fensterhöhe anpassen
# (rollbereichHoehe), rechnen dann mal vor, mal nach der Aufnahme neu. Kein Mensch sieht diesen Zustand, also bleibt er aus.
OHNE_GROESSENWECHSEL = """window.addEventListener('resize', e => { if (window.__aufnahme) e.stopImmediatePropagation(); }, true);"""


# ───────────────────────────── Vergleich (ohne Browser) ─────────────────────────────

def signatur_packen(stufen: bytes) -> str:
    return base64.b64encode(zlib.compress(stufen, 9)).decode("ascii")


def signatur_lesen(s: str) -> bytes:
    return zlib.decompress(base64.b64decode(s))


def zeile(name: str, hoehe: int, text: str, sig: str) -> str:
    return f"{name}\tH={hoehe}\tT={text}\tS={sig}"


def zeilen_lesen(inhalt: str) -> dict[str, dict]:
    aus = {}
    for z in inhalt.splitlines():
        if not z.strip() or z.startswith("#"):
            continue
        teile = z.rstrip().split("\t")
        werte = {t.split("=", 1)[0]: t.split("=", 1)[1] for t in teile[1:] if "=" in t}
        aus[teile[0]] = {"H": int(werte["H"]), "T": werte["T"], "S": werte["S"], "ok": teile[-1] == "ok"}
    return aus


def vergleichen(neu: dict[str, dict], alt: dict[str, dict], ok_pflicht: bool = True) -> list[str]:
    """Liste der Abweichungen (leer = abgenommener Stand). ok_pflicht=False: zwei Läufe untereinander."""
    meldungen = []
    for name in sorted(set(neu) | set(alt)):
        if name not in alt:
            meldungen.append(f"{name}: nicht abgenommen (neues Bild)")
            continue
        if name not in neu:
            meldungen.append(f"{name}: in der Abnahme, aber nicht mehr gerendert")
            continue
        a, n = alt[name], neu[name]
        if ok_pflicht and not a.get("ok"):
            meldungen.append(f"{name}: in der Abnahme nicht mit „ok“ bestätigt")
        if a["T"] != n["T"]:
            meldungen.append(f"{name}: Text geändert")
        if abs(a["H"] - n["H"]) > TOLERANZ_HOEHE:
            meldungen.append(f"{name}: Höhe {a['H']} → {n['H']}")
        sa, sn = signatur_lesen(a["S"]), signatur_lesen(n["S"])
        if len(sa) != len(sn):
            meldungen.append(f"{name}: Raster anders")
            continue
        abweichend = sum(1 for x, y in zip(sa, sn) if abs(x - y) > 1)
        if abweichend / len(sa) > TOLERANZ_ZELLEN:
            meldungen.append(f"{name}: Aussehen geändert ({abweichend} von {len(sa)} Zellen)")
    return meldungen


def _kurz(pfad: Path) -> str:
    try:
        return str(pfad.relative_to(WURZEL))
    except ValueError:
        return str(pfad)


def abnahme_pfad(version: str) -> Path:
    return ABNAHME / f"{version}.txt"


def pruefen_gegen(version: str, neu: dict[str, dict]) -> list[str]:
    pfad = abnahme_pfad(version)
    if not pfad.exists():
        return [f"Keine Abnahme: {_kurz(pfad)} fehlt — Bilder rendern, ansehen, mit "
                f"`durchsicht_gate.py abnahme <ordner> {version}` festhalten."]
    return vergleichen(neu, zeilen_lesen(pfad.read_text(encoding="utf-8")))


# ───────────────────────────── Rendern (Browser) ─────────────────────────────

def _schrift_vorhanden() -> bool:
    if os.environ.get("DURCHSICHT_VORSCHAU") == "1":
        return True
    try:
        aus = subprocess.run(["fc-list"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "DejaVu Sans" in aus


RASTER_JS = """async ([b64, bw, bh, stufen]) => {
  const bild = new Image(); bild.src = 'data:image/png;base64,' + b64; await bild.decode();
  const c = document.createElement('canvas'); c.width = bw; c.height = bh;
  const g = c.getContext('2d'); g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high';
  g.drawImage(bild, 0, 0, bw, bh);
  const d = g.getImageData(0, 0, bw, bh).data, aus = [];
  for (let i = 0; i < d.length; i += 4) {
    const y = 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2];
    aus.push(Math.min(stufen - 1, Math.floor(y / 256 * stufen)));
  }
  return [aus, bild.height];
}"""


def _ruhe(seite, versuche: int = 30) -> None:
    """Wartet, bis die Seite fertig nachgeladen hat: Schriften da, Höhe UND Text dreimal hintereinander gleich
    (auf einem langsameren Rechner kommen Kacheln und Listen später als die Höhe sich ändert)."""
    seite.evaluate("() => document.fonts.ready")
    gleich, letzte = 0, None
    for _ in range(versuche):
        h = seite.evaluate("() => [document.documentElement.scrollHeight, document.body.innerText]")
        gleich = gleich + 1 if h == letzte else 0
        letzte = h
        if gleich >= 3:
            return
        seite.wait_for_timeout(300)


# Feste Zeilen für das Protokoll: kurz, mittel und eine sehr lange (Umbruch bzw. Überlauf des Kastens).
LOG_ZEILEN = [
    "2026-12-01 10:00:01 INFO  Mail von max@firma.example an erika@extern.example verarbeitet",
    "2026-12-01 10:00:02 WARNING Postfach postfach9@firma.example nicht konfiguriert, Mail unverändert weitergeleitet",
    "2026-12-01 10:00:03 ERROR Zustellung an partner@extern.example abgelehnt: 550 5.7.1 " + "Antwort des fremden Servers " * 8,
    "2026-12-01 10:00:04 INFO  Verbindung beendet",
]

UPDATE_LAEUFT = {"ok": True, "state": "running", "log": "Neue Fassung wird geladen …\nImage wird geprüft …"}
UPDATE_FEHLER = {"ok": True, "state": "error", "log": "Neue Fassung kam nicht hoch, vorherige Fassung wiederhergestellt."}
UPDATE_WACHE = {"ok": True, "installed": True, "running": True, "fresh": True}

MASKE_JS = """(ver) => {
  const re = new RegExp(%s, 'g');
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const uhr = /\\b\\d\\d:\\d\\d(:\\d\\d)?\\b/g;
  const tag = /\\b(\\d{4}-\\d\\d-\\d\\d|\\d\\d\\.\\d\\d\\.\\d{4})\\b/g;
  for (let n = w.nextNode(); n; n = w.nextNode())
    n.nodeValue = n.nodeValue.replace(re, 'vX').split(ver).join('vX').replace(uhr, 'hh:mm').replace(tag, 'TT.MM.JJJJ');
  return document.body.innerText;
}""" % json.dumps(VERSION_MASKE.pattern)


def _freier_port() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _umgebung():
    """Fester Pfad (steht in Seiten), Beispieldaten aus tests/beispieldaten.py, Sitzung als Verwaltung."""
    daten = Path(tempfile.gettempdir()) / "durchsicht-gate-daten-gateway"   # eigener Name: das Relay nutzt ihn nicht mit
    shutil.rmtree(daten, ignore_errors=True)
    daten.mkdir(parents=True)
    os.environ["DATA_DIR"] = str(daten)
    sys.path.insert(0, str(WURZEL / "app"))
    sys.path.insert(0, str(WURZEL / "tests"))
    import sso
    from beispieldaten import Einsetzer
    mp = Einsetzer()
    mp.setattr(sso, "_get_secret", lambda: "durchsicht-gate-geheimnis")
    mp.setattr(sso, "_noch_gueltig", lambda p: True)
    from beispieldaten import beispieldaten_anlegen
    beispieldaten_anlegen(mp)
    # Der freie Platz des Rechners ist je Lauf ein anderer Wert und steht auf der Startseite.
    import plattenplatz
    mp.setattr(plattenplatz, "messen", lambda pfad=None: {
        "total_mb": 102400.0, "used_mb": 30720.0, "free_mb": 71680.0, "pct": 30.0, "pfad": "/app/data"})
    return sso.create_session_cookie("chefin@example.org", role=sso.ROLE_ADMIN), sso.SESSION_COOKIE


def _server() -> str:
    import uvicorn
    from webui.app import app
    port = _freier_port()
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="critical", lifespan="off"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(100):
        if srv.started:
            return f"http://127.0.0.1:{port}"
        time.sleep(0.1)
    sys.exit("Server ist nicht hochgekommen")


def seitenliste(basis: str, keks: str, name: str) -> list[tuple[str, str]]:
    """Alle GET-Seiten aus der Routen-Momentaufnahme, die HTML liefern — ermittelt, nicht gepflegt."""
    import httpx
    schnappschuss = json.loads((WURZEL / "tests" / "routes_snapshot.json").read_text(encoding="utf-8"))
    pfade = sorted(r["pfad"] for r in schnappschuss
                   if "GET" in r["methoden"] and "{" not in r["pfad"]
                   and not r["pfad"].startswith(("/static", "/api", "/notfall/api")) and r["pfad"] not in NICHT_RENDERN)
    aus = []
    with httpx.Client(base_url=basis, cookies={name: keks}, follow_redirects=False, timeout=30) as c:
        for p in pfade:
            try:
                r = c.get(p)
            except httpx.HTTPError:
                continue
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("text/html"):
                aus.append(("start" if p == "/" else p.strip("/").replace("/", "-").replace(".", "_"), p))
    return aus


_VERSCHL = {"wert": False, "aenderbar": False,
            "hinweis": "Noch nicht verfügbar: Mails an Empfänger ohne Zertifikat könnten nicht zugestellt werden. "
                       "Nutze den Knopf „Verschlüsseln“ je Nachricht."}
# Aufgabenbereich „S/MIME-Optionen“: Zustand → Antwort der Optionen-Route
OPTIONEN_ZUSTAENDE = {
    "aus": {"aktiv": False, "stand": 0, "optionen": {
        "signieren": {"wert": True, "aenderbar": True}, "zertifikatshinweis": {"wert": False, "aenderbar": True},
        "verschluesseln": _VERSCHL}},
    "an": {"aktiv": True, "stand": 0, "optionen": {
        "signieren": {"wert": True, "aenderbar": True}, "zertifikatshinweis": {"wert": True, "aenderbar": True},
        "verschluesseln": _VERSCHL}},
    "gesperrt": {"aktiv": True, "stand": 0, "optionen": {
        "signieren": {"wert": True, "aenderbar": False}, "zertifikatshinweis": {"wert": True, "aenderbar": True},
        "verschluesseln": _VERSCHL}},
}


def _optionen_pruefen(seite, name: str, antwort: dict | None) -> None:
    """Zeigt die Szene wirklich ihren Zustand? Sonst Abbruch — ein Bild eines anderen Zustands wäre eine Falschaussage."""
    z = seite.evaluate("""() => {
        const sicht = id => { const e = document.getElementById(id);
            return !!e && getComputedStyle(e).display !== 'none' && e.offsetParent !== null; };
        const k = id => document.getElementById(id);
        return {aus: sicht('aus-hinweis'), rahmen: sicht('rahmen'), status: k('status').getAttribute('data-zustand'),
                sig: [k('o-signieren').checked, k('o-signieren').disabled],
                hin: [k('o-zertifikatshinweis').checked, k('o-zertifikatshinweis').disabled],
                mhin: k('m-zertifikatshinweis').getAttribute('data-zustand'), knopf: sicht('anmelden')}; }""")
    if antwort is None:                                         # Laden gescheitert: weder Schalter noch Aus-Satz
        ok = not z["aus"] and not z["rahmen"] and z["status"] == "fehler" and z["knopf"] == (name == "anmelden")
    elif name == "speicherfehler":                              # Haken zurück, Meldung am Ort, Status leer
        ok = z["rahmen"] and z["mhin"] == "fehler" and z["hin"] == [True, False] and z["status"] in ("", None)
    elif not antwort["aktiv"]:
        ok = z["aus"] and not z["rahmen"] and z["status"] in ("", None)
    else:
        o = antwort["optionen"]
        ok = (z["rahmen"] and not z["aus"] and z["status"] in ("", None)
              and z["sig"] == [o["signieren"]["wert"], not o["signieren"]["aenderbar"]]
              and z["hin"] == [o["zertifikatshinweis"]["wert"], not o["zertifikatshinweis"]["aenderbar"]])
    if not ok:
        sys.exit(f"Szene addin-optionen-{name} zeigt ihren Zustand nicht: {z}")


def rendern(ziel: Path) -> dict[str, dict]:
    if not _schrift_vorhanden():
        sys.exit("Feste Schrift fehlt: DejaVu Sans (Paket fonts-dejavu). Ohne sie sind Prüfsummen nicht vergleichbar.")
    ziel.mkdir(parents=True, exist_ok=True)
    keks, kekname = _umgebung()
    basis = _server()
    seiten = seitenliste(basis, keks, kekname)
    if len(seiten) < 20:
        sys.exit(f"Nur {len(seiten)} Seiten gefunden — die Seitenliste ist unvollständig")
    from playwright.sync_api import sync_playwright
    import config
    from beispieldaten import WAECHTER
    sums: dict[str, dict] = {}
    zustand: dict = {}
    gehalten: list = []

    def weiter(route):
        url = route.request.url.replace(basis, "")
        pfad = url.split("?")[0]
        if pfad == "/api/watchdog/status":
            route.fulfill(status=200, content_type="application/json", body=json.dumps(WAECHTER))
        elif pfad == "/log/stream":
            route.abort()                      # Dauerverbindung
        elif pfad == "/api/system/info":
            # Laufzeit, Speicher und Dateigrößen sind je Rechner und Lauf andere Werte
            d = route.fetch().json()
            d.update({"uptime_s": 90000, "rss_mb": 120.0, "db_size_kb": 512, "logs_size_kb": 2048,
                      "avg_ms_24h": 180, "peak_hour": 9, "peak_hour_cnt": 12,
                      "einstellungsdatei": {"bytes": 300 * 1024, "stufe": "ok", "dauer_s": None, "top": [], "text": ""}})
            route.fulfill(status=200, content_type="application/json", body=json.dumps(d))
        elif pfad == "/api/system/update/releases":
            # Netz (GitHub) ist nicht Teil der Seite: feste Antwort, sonst hängt das Bild an Rate-Limit und Uhrzeit
            route.fulfill(status=200, content_type="application/json", body=json.dumps(
                {"ok": True, "releases": [{"version": "1.0.1", "published_at": "2026-12-01T10:00:00Z"}]}))
        elif pfad == "/api/system/update/check":
            route.fulfill(status=200, content_type="application/json", body=json.dumps(
                {"ok": True, "available": False, "latest": "1.0.1"}))
        elif pfad == "/api/system/update/status" and zustand.get("update"):
            route.fulfill(status=200, content_type="application/json", body=json.dumps(zustand["update"]))
        elif pfad == "/api/system/update/watcher-status":
            route.fulfill(status=200, content_type="application/json", body=json.dumps(UPDATE_WACHE))
        elif pfad.startswith("/api/logs/search") and zustand.get("suche_halten"):
            gehalten.append(route)             # Antwort bleibt aus: die Suche läuft mitten im Bild
        else:
            route.continue_()

    with sync_playwright() as p:
        # Datumsfelder und Zahlen folgen der UMGEBUNG des Browsers, nicht dem Kontext: ohne diese
        # Variablen zeigt jedes Datumsfeld „mm/dd/yyyy“, eine Ansicht, die kein Kunde sieht.
        b = p.chromium.launch(args=["--lang=de-DE"],
                              env={**os.environ, "LC_ALL": "de_DE.UTF-8", "LANG": "de_DE.UTF-8", "LANGUAGE": "de"})
        hilfsseite = b.new_page()
        hilfsseite.goto("about:blank")

        def aufnehmen(seite, name: str, thema: str, breite: str) -> None:
            _ruhe(seite)
            text = seite.evaluate(MASKE_JS, config.VERSION)
            seite.evaluate("window.__aufnahme = true")
            png = seite.screenshot(full_page=True)
            seite.evaluate("window.__aufnahme = false")
            pfad = ziel / f"{name}-{thema}-{breite}.png"
            pfad.write_bytes(png)
            pfad.with_suffix(".txt").write_text(text, encoding="utf-8")      # zum Nachsehen, was sich geändert hat
            stufen, hoehe = hilfsseite.evaluate(RASTER_JS, [base64.b64encode(png).decode("ascii"),
                                                             RASTER[0], RASTER[1], STUFEN])
            sums[pfad.stem] = {"H": hoehe, "T": hashlib.sha256(text.encode("utf-8")).hexdigest()[:12],
                               "S": signatur_packen(bytes(stufen))}

        def gehen(s, pfad: str, warten: int = 2000) -> None:
            s.goto(basis + pfad, wait_until="domcontentloaded", timeout=30000)
            s.add_style_tag(content=STIL)
            try:
                s.wait_for_load_state("networkidle", timeout=15000)
            except Exception:                                   # noqa: BLE001  (Seiten mit Dauerabfrage)
                pass
            s.wait_for_timeout(warten)

        for thema in ("light", "dark"):
            for breite, (w, h) in BREITEN.items():
                k = b.new_context(viewport={"width": w, "height": h}, color_scheme=thema, reduced_motion="reduce",
                                  locale="de-DE", timezone_id="Europe/Vienna")
                k.add_cookies([{"name": kekname, "value": keks, "domain": "127.0.0.1", "path": "/"}])
                k.add_init_script(f"try {{ localStorage.setItem('exo-theme', '{'dark' if thema == 'dark' else 'light'}'); }} catch (e) {{}}")
                k.clock.set_fixed_time("2026-12-01T10:00:00")
                # Die feste Schrift gilt ab dem ersten Zeichen der Seite. Wird sie erst nach dem Laden
                # eingefügt, messen Seitenskripte (Pfeile der Reiterleiste: scrollWidth gegen clientWidth)
                # mit der Schrift des Rechners — je nach Zeitpunkt anders, und die Pfeile stehen oder fehlen.
                k.add_init_script(STIL_FRUEH)
                k.add_init_script(OHNE_GROESSENWECHSEL)
                s = k.new_page()
                s.on("pageerror", lambda e: sys.stderr.write(f"JS-Fehler: {e}\n"))
                s.on("dialog", lambda d: d.accept())      # „Seite verlassen?“ (beforeunload) muss durchgehen, sonst bricht die Navigation ab
                s.route(f"{basis}/**", weiter)
                k.route("**/appsforoffice.microsoft.com/**", lambda r: r.abort())      # Office.js: kein Netz in den Bildern
                for name, pfad in seiten:
                    zustand.clear()
                    gehen(s, pfad)
                    aufnehmen(s, name, thema, breite)
                # Laufende Zustände mittendrin
                zustand.clear()
                zustand["update"] = UPDATE_LAEUFT
                gehen(s, "/settings/betrieb")
                aufnehmen(s, "backup-update-laeuft", thema, breite)
                zustand["update"] = UPDATE_FEHLER
                gehen(s, "/settings/betrieb")
                aufnehmen(s, "backup-update-fehler", thema, breite)
                # Band „Hintergrundlauf abgebrochen“ (nur bei einem Abbruch sichtbar): Zustand im Server-Faden setzen
                import scheduler
                scheduler._abgebrochen["owa_signatur"] = (time.time(), "RuntimeError: Beispiel")
                scheduler._abgebrochen["retry_held_deliveries"] = (time.time(), "OSError: Beispiel")
                try:
                    gehen(s, "/")
                    aufnehmen(s, "start-lauf-abgebrochen", thema, breite)
                finally:
                    scheduler._abgebrochen.clear()
                # Band „Speicherplatz reicht nur noch wenige Tage“: Verlauf mit festem Zuwachs (7.000 MB je Tag
                # bei 71.680 MB frei = gut 10 Tage) und eine Aufschlüsselung in den Datenordner des Servers legen
                import plattenplatz
                jetzt_s = int(time.time())
                punkte = [[jetzt_s - (28 - i) * 21600, 30720.0 - 7000.0 * (28 - i) / 4] for i in range(29)]
                (plattenplatz._pfad() / "plattenplatz_verlauf.json").write_text(json.dumps({
                    "punkte": punkte,
                    "ordner": {"eintraege": {"notbetrieb": 40960.0, "logs": 2048.0, "mail_audit.db": 512.0},
                               "vollstaendig": True, "stand": jetzt_s}}))
                try:
                    gehen(s, "/")
                    aufnehmen(s, "start-platz-prognose", thema, breite)
                finally:
                    (plattenplatz._pfad() / "plattenplatz_verlauf.json").unlink(missing_ok=True)
                # Aufgabenbereich „S/MIME-Optionen“ in seinen Zuständen. Office.js (Netz) bleibt aus: Die Seite
                # startet dann nicht von selbst, und jede Szene setzt ihren Zustand; sie prüft ihn und bricht sonst ab.
                for zname, antwort in OPTIONEN_ZUSTAENDE.items():
                    gehen(s, "/addin/senden/optionen", 600)
                    s.evaluate("(d) => exoOptionenZeigen(d)", antwort)
                    _optionen_pruefen(s, zname, antwort)
                    aufnehmen(s, f"addin-optionen-{zname}", thema, breite)
                gehen(s, "/addin/senden/optionen", 600)
                s.evaluate("() => exoOptionenStatus('Deine Einstellungen konnten gerade nicht geladen werden. "
                           "Schließe den Bereich und öffne ihn erneut.', 'fehler', 'NAA nicht eingerichtet')")
                _optionen_pruefen(s, "laden-fehlgeschlagen", None)
                aufnehmen(s, "addin-optionen-laden-fehlgeschlagen", thema, breite)
                gehen(s, "/addin/senden/optionen", 600)
                s.evaluate("() => exoOptionenStatus('Zum Laden deiner Einstellungen musst du dich einmal anmelden.', 'fehler', 'NAA nicht eingerichtet', true)")
                _optionen_pruefen(s, "anmelden", None)
                aufnehmen(s, "addin-optionen-anmelden", thema, breite)
                # Speicherfehler: echter Klick, Anmeldung und Abruf ersetzt (HTTP 500)
                gehen(s, "/addin/senden/optionen", 600)
                s.evaluate("(d) => exoOptionenZeigen(d)", OPTIONEN_ZUSTAENDE["an"])
                s.evaluate("""() => {
                    ExoAnmeldung.erstelle = () => ({anmeldung: () => Promise.resolve({}), kopf: () => ({})});
                    window.fetch = () => Promise.resolve(new Response('{"detail":"Beispielfehler"}', {status: 500}));
                }""")
                s.click("#mehr > summary")
                s.click("#o-zertifikatshinweis")
                s.wait_for_function("document.getElementById('m-zertifikatshinweis').getAttribute('data-zustand') === 'fehler'")
                _optionen_pruefen(s, "speicherfehler", OPTIONEN_ZUSTAENDE["an"])
                aufnehmen(s, "addin-optionen-fehler", thema, breite)
                # Karte „Add-in“ unter Einstellungen → S/MIME mit eingeschalteten Optionen für Nutzer (Standardwerte und Änderungsrechte sichtbar)
                import settings_store
                settings_store.update({"SMIME_OPT_AKTIV": True, "SMIME_OPT_HINWEIS_AENDERN": False})
                try:
                    gehen(s, "/settings/smime")
                    s.evaluate("() => { var e = document.getElementById('addin'); if (e) e.scrollIntoView(); }")
                    aufnehmen(s, "smime-addin-karte-an", thema, breite)
                finally:
                    settings_store.update({"SMIME_OPT_AKTIV": False, "SMIME_OPT_HINWEIS_AENDERN": True})
                zustand.clear()
                zustand["suche_halten"] = True
                gehen(s, "/log", 600)
                s.evaluate("() => { document.getElementById('searchInput').value = 'fehler'; }")
                s.evaluate("() => { doSearch(); }")        # ohne Rückgabe: evaluate wartete sonst auf die zurückgehaltene Antwort
                s.wait_for_timeout(500)
                aufnehmen(s, "log-suche-laeuft", thema, breite)
                for r in gehalten:
                    try:
                        r.abort()
                    except Exception:                      # noqa: BLE001
                        pass
                gehalten.clear()
                zustand.clear()
                gehen(s, "/log", 600)
                s.evaluate("(zeilen) => { zeilen.forEach(z => appendLine(z)); }", LOG_ZEILEN)
                s.wait_for_timeout(300)
                aufnehmen(s, "log-mit-zeilen", thema, breite)
                k.close()
        b.close()
    (ziel / "summen.txt").write_text(
        "".join(zeile(n, v["H"], v["T"], v["S"]) + "\n" for n, v in sorted(sums.items())), encoding="utf-8")
    return sums


# ───────────────────────────── Aufruf ─────────────────────────────

def _lesen(ordner: Path) -> dict[str, dict]:
    return zeilen_lesen((ordner / "summen.txt").read_text(encoding="utf-8"))


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    befehl = argv[1]
    if befehl == "rendern" and len(argv) == 3:
        n = rendern(Path(argv[2]))
        print(f"{len(n)} Bilder in {argv[2]}")
        return 0
    if befehl == "abnahme" and len(argv) >= 4:
        ordner, version = Path(argv[2]), argv[3]
        neu = _lesen(ordner)
        ABNAHME.mkdir(parents=True, exist_ok=True)
        abnahme_pfad(version).write_text(
            KOPF + "".join(f"# bekannt: {hinweis}\n" for hinweis in argv[4:]) + "".join(zeile(n, v["H"], v["T"], v["S"]) + "\tok\n" for n, v in sorted(neu.items())),
            encoding="utf-8")
        print(f"{len(neu)} Bilder festgehalten in {_kurz(abnahme_pfad(version))}")
        return 0
    if befehl == "pruefen" and len(argv) in (3, 4):
        version = argv[2]
        ordner = Path(argv[3]) if len(argv) == 4 else Path(tempfile.mkdtemp(prefix="durchsicht-bilder-"))
        neu = rendern(ordner)
        abw = pruefen_gegen(version, neu)
        for a in abw:
            print("ABWEICHUNG", a)
        print("Durchsicht:", "bestanden" if not abw else f"{len(abw)} Abweichung(en)")
        return 1 if abw else 0
    if befehl == "vergleichen" and len(argv) == 4:
        abw = vergleichen(_lesen(Path(argv[2])), zeilen_lesen(Path(argv[3]).read_text(encoding="utf-8")),
                          ok_pflicht="summen.txt" not in argv[3])
        for a in abw:
            print("ABWEICHUNG", a)
        print(f"{len(abw)} Abweichung(en)")
        return 1 if abw else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
