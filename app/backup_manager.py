"""
Backup und Wiederherstellung aller persistenten Gateway-Daten.

Backup-Inhalt (ZIP):
  data/   — settings.json, auth.pfx, smime/, acme/, mail_audit.db,
             stats*.json, selfservice_tokens.json
  templates/ — Signatur-Templates (*.html, *.txt) samt Baukasten-Daten (*.meta.json)

Nicht enthalten (werden auf dem Zielsystem neu erstellt):
  data/logs/          — Laufzeit-Logs
  data/le-config/     — Let's Encrypt-Verzeichnis
  data/le-logs/
  data/le-work/
  data/acme-webroot/

PASSWORT (optional, seit v1.11.2)
---------------------------------
Das ZIP enthält alle Geheimnisse des Gateways im Klartext. Mit Passwort wird es
als Ganzes verschlüsselt (`verschluesseln`): AES-256-GCM, Schlüssel per scrypt
aus dem Passwort, Datei `*.gwbak`. Ohne Passwort bleibt es ein ZIP — bewusst,
weil ein Backup mit vergessenem Passwort wertlos ist; das Passwort ist deshalb ein Angebot, keine Pflicht.
Wiederherstellen erkennt die Art am Dateianfang (`MAGIE`), nicht am Namen.
"""

import texte
import io
import json
import logging
import os
import re
import secrets
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import config

import sicherung

import secure_io

log = logging.getLogger(__name__)

DATA_DIR = Path(config.DATA_DIR)
TEMPLATE_DIR = Path(config.TEMPLATE_DIR)

# "notbetrieb": Schatten der Postfächer (notbetrieb.py) — von Exchange jederzeit
# neu abgleichbar und für ein Backup viel zu groß.
_EXCLUDE_DATA_SUBDIRS = {"logs", "le-config", "le-logs", "le-work", "acme-webroot",
                         "notbetrieb", "backup-tmp"}
# Unterverzeichnisse, die selbst ausgeschlossen sind, ihr Elternverzeichnis aber nicht
# ("mta" trägt Konfiguration des Direktversands und gehört ins Backup): das Zustellprotokoll
# des Postfix (data/mta/log, mta/entrypoint.sh) — nachwachsende Protokolle, keine Einstellung.
_EXCLUDE_DATA_PFADE = {("mta", "log")}


def _ausgeschlossen(teile: tuple[str, ...]) -> bool:
    """True, wenn der Pfad unter data/ (als Teile) nicht ins Backup gehört und nicht zurückkommt."""
    return bool(teile) and (teile[0] in _EXCLUDE_DATA_SUBDIRS or teile[:2] in _EXCLUDE_DATA_PFADE)


# ── Verschlüsselung ──────────────────────────────────────────────────────────
MAGIE = b"EXOGW-BACKUP-1\n"
_SALZ, _NONCE = 16, 12
# scrypt: 2^15 × 8 × 128 B = 32 MB Speicher je Ableitung — tragbar auch auf
# kleinen Maschinen, teuer genug gegen Raten.
_SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}
MIN_PASSWORT = 8


class PasswortFehler(ValueError):
    """Passwort fehlt, ist falsch, oder die Datei ist beschädigt."""


def _schluessel(passwort: str, salz: bytes) -> bytes:
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=salz, length=32, **_SCRYPT).derive(passwort.encode("utf-8"))


def ist_verschluesselt(daten: bytes) -> bool:
    return daten[:len(MAGIE)] == MAGIE


def verschluesseln(zip_bytes: bytes, passwort: str) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(passwort or "") < MIN_PASSWORT:
        raise PasswortFehler(f"Passwort zu kurz (mindestens {MIN_PASSWORT} Zeichen).")
    salz, nonce = secrets.token_bytes(_SALZ), secrets.token_bytes(_NONCE)
    # Kopf (Magie+Salz+Nonce) als zugehörige Daten: verändert ihn jemand,
    # scheitert die Entschlüsselung, statt still einen anderen Schlüssel zu nehmen.
    kopf = MAGIE + salz + nonce
    return kopf + AESGCM(_schluessel(passwort, salz)).encrypt(nonce, zip_bytes, kopf)


def entschluesseln(daten: bytes, passwort: str) -> bytes:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if not passwort:
        raise PasswortFehler("Dieses Backup ist verschlüsselt — Passwort angeben.")
    a = len(MAGIE)
    salz, nonce = daten[a:a + _SALZ], daten[a + _SALZ:a + _SALZ + _NONCE]
    kopf = daten[:a + _SALZ + _NONCE]
    try:
        return AESGCM(_schluessel(passwort, salz)).decrypt(nonce, daten[len(kopf):], kopf)
    except (InvalidTag, ValueError):
        raise PasswortFehler("Passwort falsch oder Datei beschädigt.") from None


def oeffnen(daten: bytes, passwort: str = "") -> bytes:
    """Hochgeladene Datei → ZIP-Bytes. Unverschlüsselt: unverändert."""
    return entschluesseln(daten, passwort) if ist_verschluesselt(daten) else daten
# Die Messung des Add-in-Codes (addin_laufzeit) baut sich binnen eines Tages von selbst neu auf; eine
# im Betrieb kopierte WAL-Datenbank wäre zudem nicht konsistent. Ebenso die Postfach-Gesundheit
# (gesundheit_store): Der nächste Prüflauf (alle 30 Minuten) erzeugt sie neu.
# Datenbanken, die bewusst NICHT ins Backup kommen — mit Grund. Jede andere `*.db` unter data/ ist
# enthalten (tests/test_backup_sqlite.py: eine neue Datenbank ohne Eintrag hier fehlt nicht still).
NICHT_GESICHERTE_DATENBANKEN = {
    "addin_laufzeit.db": "Messung des Add-in-Codes, baut sich binnen eines Tages von selbst neu auf",
    "addin_ereignisse.db": "Tageszähler der Add-in-Ereignisse, baut sich binnen eines Tages von selbst neu auf",
    "ews_zuordnung.db": "Nachweis je Postfach, wird beim nächsten Zugriff neu geführt",
    "mailbox_health.db": "Postfach-Gesundheit, der nächste Prüflauf (alle 30 Minuten) erzeugt sie neu",
}
# markierung_bekannt.json gilt nur für die Postfächer DIESES Tenants und baut sich von selbst neu auf.
SICHERUNG_DATEI = "sicherung.json"      # Zugang der automatischen Sicherung (gateway_sicherung)
# Vermerk ohne Geheimnis: War die automatische Sicherung an, steht das im Backup. Nach einer Rücksicherung weiß das Gateway
# damit, dass sie fehlt (gateway_sicherung.vorher). Er entsteht bei jedem Backup neu und wird nie vom Datenträger mitgenommen.
VORHER_DATEI = "sicherung_vorher.json"
_EXCLUDE_DATA_FILES = {SICHERUNG_DATEI, VORHER_DATEI, "settings.bak", "markierung_bekannt.json"} | {n + z for n in NICHT_GESICHERTE_DATENBANKEN
                                          for z in ("", "-wal", "-shm", "-journal")}


# Änderungsprotokoll: Ein eingespieltes Backup ergänzt es, sonst verschwände, was seither geändert wurde.
PROTOKOLL_DB = "aenderungen.db"
_SQLITE_BEGLEITER = ("-wal", "-shm", "-journal")


def _in_zip(zf: zipfile.ZipFile, quelle: Path, name: str) -> None:
    """Datei ins ZIP. Eine SQLite-Datenbank (`*.db`) kommt als konsistente Momentaufnahme der
    Online-Backup-API hinein — auch während jemand schreibt; ihre Begleitdateien (-wal, -shm,
    -journal) kommen nie mit, für ALLE Datenbanken (gefunden per Endung, nicht per Liste: eine
    neue Datenbank fehlt nicht still)."""
    if quelle.name.endswith(_SQLITE_BEGLEITER):
        return
    if not quelle.name.endswith(".db"):
        zf.write(quelle, name)
        return
    import sqlite3
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        ziel = Path(tmp) / quelle.name
        try:
            src = sqlite3.connect(f"file:{quelle}?mode=ro", uri=True, timeout=30)
            try:
                dst = sqlite3.connect(ziel)
                try:
                    src.backup(dst)
                finally:
                    dst.close()
            finally:
                src.close()
        except sqlite3.DatabaseError as exc:
            # Keine lesbare SQLite-Datei: lieber unverändert sichern als das Backup scheitern lassen
            log.warning("Backup: %s ist keine lesbare SQLite-Datenbank (%s) — roh übernommen", quelle.name, exc)
            zf.write(quelle, name)
            return
        zf.write(ziel, name)


class BackupFehler(RuntimeError):
    """Backup nicht möglich (z. B. zu wenig freier Platz) — Text ist für die Oberfläche gedacht."""


def _zu_sichernde_dateien() -> list[tuple[Path, str]]:
    """(Quelle, Name im ZIP) für alles unter data/, was ins Backup kommt."""
    aus: list[tuple[Path, str]] = []
    if DATA_DIR.exists():
        for item in sorted(DATA_DIR.iterdir()):
            if item.is_dir():
                if item.name in _EXCLUDE_DATA_SUBDIRS:
                    continue
                for f in sorted(item.rglob("*")):
                    if f.is_file() and not _ausgeschlossen(f.relative_to(DATA_DIR).parts):
                        aus.append((f, "data/" + str(f.relative_to(DATA_DIR))))
            elif item.is_file() and item.name not in _EXCLUDE_DATA_FILES:
                aus.append((item, f"data/{item.name}"))
    return aus


def _platz_pruefen(dateien: list[tuple[Path, str]], verschluesselt: bool) -> None:
    """Genug freier Platz auf der Platte von data/ — sonst klare Meldung statt eines halben Backups.
    Bedarf: Summe der Quelldateien × 1,2 (ZIP, höchstens so groß wie die Quellen) plus die größte
    Datenbank (Momentaufnahme); verschlüsselt entsteht die Datei ein zweites Mal."""
    import shutil
    summe = 0
    groesste_db = 0
    for f, _n in dateien:
        try:
            g = f.stat().st_size
        except OSError:
            continue
        summe += g
        if f.name.endswith(".db"):
            groesste_db = max(groesste_db, g)
    bedarf = int(summe * 1.2) * (2 if verschluesselt else 1) + groesste_db
    frei = shutil.disk_usage(DATA_DIR).free
    if frei < bedarf:
        raise BackupFehler(
            f"Zu wenig freier Speicherplatz für das Backup: {frei // 2**20} MB frei, "
            f"etwa {bedarf // 2**20} MB nötig. Platz schaffen (z. B. alte Protokolle kürzen) und erneut versuchen.")


def verschluesseln_datei(quelle: Path, ziel: Path, passwort: str) -> None:
    """Wie `verschluesseln`, aber gestreamt (gleiches Dateiformat): Speicherbedarf unabhängig von der Größe."""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    if len(passwort or "") < MIN_PASSWORT:
        raise PasswortFehler(f"Passwort zu kurz (mindestens {MIN_PASSWORT} Zeichen).")
    salz, nonce = secrets.token_bytes(_SALZ), secrets.token_bytes(_NONCE)
    kopf = MAGIE + salz + nonce
    enc = Cipher(algorithms.AES(_schluessel(passwort, salz)), modes.GCM(nonce)).encryptor()
    enc.authenticate_additional_data(kopf)
    with open(quelle, "rb") as ein, open(ziel, "wb") as aus:
        aus.write(kopf)
        while True:
            block = ein.read(1 << 20)
            if not block:
                break
            aus.write(enc.update(block))
        aus.write(enc.finalize())
        aus.write(enc.tag)


def create_backup_datei(passwort: str = "") -> tuple[Path, str]:
    """Wie `create_backup`, aber das Ergebnis liegt als Datei auf derselben Platte (data/backup-tmp/) —
    nie als Ganzes im Speicher. Wer die Datei abgeholt hat, löscht sie (`backup_aufraeumen`)."""
    import socket
    ts        = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    rand      = secrets.token_hex(2)
    safe_host = re.sub(r"[^a-z0-9]+", "-", socket.gethostname().lower())[:20].strip("-") or "gateway"
    filename  = f"backup-{safe_host}-{ts}-{rand}.zip"

    dateien = _zu_sichernde_dateien()
    _platz_pruefen(dateien, bool(passwort))
    arbeit = DATA_DIR / "backup-tmp"
    arbeit.mkdir(parents=True, exist_ok=True)
    _alte_aufraeumen(arbeit)
    zip_pfad = arbeit / filename
    with zipfile.ZipFile(zip_pfad, "w", compression=zipfile.ZIP_DEFLATED) as zf:

        zf.writestr("README.txt", (
            f"EXO Signature Gateway — Backup\n"
            f"Erstellt: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}\n"
            f"Host:     {socket.gethostname()}\n"
            f"Version:  {config.VERSION}\n"
            f"\n"
            f"Inhalt:\n"
            f"  data/       — Konfiguration, S/MIME-Keys, ACME-State, Audit-DB, Statistiken\n"
            f"  templates/  — Signatur-Templates (HTML + TXT + Baukasten-Daten)\n"
            f"\n"
            f"Nicht enthalten (werden neu erstellt):\n"
            f"  Logs (auch das Zustellprotokoll des Direktversands), Let's Encrypt-Zertifikate\n"
            f"\n"
            f"Wiederherstellung:\n"
            f"  Web UI → Einstellungen → Backup → ZIP hochladen → Container neu starten\n"
            f"  Oder: ZIP entpacken, data/ und templates/ in das Gateway-Verzeichnis kopieren.\n"
        ))

        # /app/data/ — selektiv
        for quelle, name in dateien:
            _in_zip(zf, quelle, name)
        import gateway_sicherung
        vermerk = gateway_sicherung.vermerk()
        if vermerk:
            zf.writestr(f"data/{VORHER_DATEI}", json.dumps(vermerk))

        # /app/templates/ — *.html, *.txt und die Baukasten-Daten *.meta.json
        #
        # Ohne die .meta.json kaemen nur HTML und Text zurueck; der Baukasten
        # saehe eine Vorlage ohne Bausteindaten und boete an, sie aus dem HTML
        # zurueckzuuebersetzen. Das ist verlustbehaftet
        # — der Parser erkennt nur, was er kennt, und eine feste Adresse bleibt
        # bewusst Freitext statt Kontaktbaustein (siehe template_parser).
        # Wer sichert, um im Ernstfall weiterarbeiten zu koennen, braucht die
        # Bausteine, nicht bloss ihr Ergebnis.
        #
        # `.bak` und `.kaputt-*` bleiben draussen: Zwischenstaende, die das
        # Backup nur aufblaehen.
        if TEMPLATE_DIR.exists():
            for f in sorted(TEMPLATE_DIR.iterdir()):
                if f.is_file() and (f.suffix in (".html", ".txt")
                                    or f.name.endswith(".meta.json")):
                    zf.write(f, f"templates/{f.name}")

    if passwort:
        ziel = arbeit / (filename[:-len(".zip")] + ".gwbak")
        try:
            verschluesseln_datei(zip_pfad, ziel, passwort)
        except BaseException:
            ziel.unlink(missing_ok=True)
            raise
        finally:
            zip_pfad.unlink(missing_ok=True)
        zip_pfad, filename = ziel, ziel.name
    log.info("Backup created: %s (%d KB, %s)", filename, zip_pfad.stat().st_size // 1024,
             "verschlüsselt" if passwort else "unverschlüsselt")
    return zip_pfad, filename


def _alte_aufraeumen(arbeit: Path, max_alter_s: int = 3600) -> None:
    """Liegengebliebene Backup-Dateien (Abruf nie erfolgt, Absturz) nach einer Stunde entfernen."""
    import time
    for f in arbeit.iterdir():
        try:
            if f.is_file() and time.time() - f.stat().st_mtime > max_alter_s:
                f.unlink()
        except OSError:
            pass


def backup_aufraeumen(pfad: Path) -> None:
    Path(pfad).unlink(missing_ok=True)


def create_backup(passwort: str = "") -> tuple[bytes, str]:
    """Backup als Bytes (für Tests und kleine Bestände). Die Oberfläche nutzt `create_backup_datei`."""
    pfad, name = create_backup_datei(passwort)
    try:
        return pfad.read_bytes(), name
    finally:
        backup_aufraeumen(pfad)


def _zip_quelle(quelle):
    """Bytes (kleine Bestände, Tests) oder Pfad einer Datei → etwas, das `zipfile.ZipFile` öffnet."""
    return io.BytesIO(quelle) if isinstance(quelle, (bytes, bytearray)) else quelle


def validate_backup(zip_bytes) -> list[str]:
    """Prüft Grundstruktur. Returns Fehlerliste (leer = OK)."""
    try:
        with zipfile.ZipFile(_zip_quelle(zip_bytes)) as zf:
            names = set(zf.namelist())
            if "data/settings.json" not in names:
                return ["Kein gültiges Gateway-Backup: data/settings.json fehlt."]
            return []
    except zipfile.BadZipFile:
        return ["Ungültige ZIP-Datei."]
    except Exception as exc:
        return [f"Lesefehler: {exc}"]


# Anzeigenamen der data/-Bereiche. Wer wiederherstellt, denkt in Dingen
# („die S/MIME-Schlüssel", „die Einstellungen") und nicht in Dateinamen.
_BEREICHE: list[tuple[str, str, str]] = [
    # (Schlüssel, Titel, Erläuterung)
    ("einstellungen", "Einstellungen",
     "settings.json — Postfach-Zuordnungen, Betriebsmodus, Zugangsdaten"),
    ("smime", "S/MIME-Schlüssel und -Zertifikate",
     "Private Schlüssel der Postfächer und gesammelte Empfänger-Zertifikate"),
    ("acme", "ACME-Kontodaten",
     "Kontoschlüssel der Zertifikatsstelle — ohne sie beginnt die Ausstellung von vorn"),
    ("auth", "Exchange-Anmeldezertifikat",
     "auth.pfx für die PowerShell-Verbindung"),
    ("datenbanken", "Datenbanken",
     "Protokolle, E-Mail-Portal, Zustimmungen"),
    ("sonstiges", "Weitere Betriebsdaten",
     "Statistiken, Merker, Zwischenstände"),
]


def _bereich_von(rel: str) -> str:
    """data/-Pfad → Bereichsschlüssel."""
    teile = Path(rel).parts
    kopf = teile[0] if teile else rel
    if rel == "settings.json":
        return "einstellungen"
    if kopf == "smime":
        return "smime"
    if kopf == "acme":
        return "acme"
    if rel == "auth.pfx":
        return "auth"
    if rel.endswith(".db"):
        return "datenbanken"
    return "sonstiges"


def inspect_backup(zip_bytes) -> dict:
    """Inhalt eines Backups als Baum — OHNE etwas zu schreiben.

    Grundlage für die Auswahl beim Wiederherstellen. Eine Vorlage erscheint als
    EIN Eintrag, nicht als drei Dateien: `.html`, `.txt` und `.meta.json`
    gehören zusammen, und wer „Blog-Banner" zurückholen will, meint alle drei.
    Sie einzeln anzubieten hiesse, dem Nutzer eine Entscheidung abzuverlangen,
    bei der jede Antwort ausser „alle drei" die Vorlage beschädigt — die
    `.meta.json` ohne ihr `.html` ergibt eine Vorlage, die im Baukasten
    aussieht wie gewünscht und beim Versand etwas anderes liefert.

    Returns {"ok": bool, "error": str, "gruppen": [...]}, wobei jede Gruppe
    `eintraege` mit `dateien` (den echten ZIP-Namen) führt.
    """
    errors = validate_backup(zip_bytes)
    if errors:
        return {"ok": False, "error": errors[0], "gruppen": []}

    vorlagen: dict[str, dict] = {}
    bereiche: dict[str, list[dict]] = {}

    with zipfile.ZipFile(_zip_quelle(zip_bytes)) as zf:
        for entry in zf.infolist():
            name = entry.filename
            if entry.is_dir() or name == "README.txt":
                continue

            if name.startswith("templates/"):
                datei = name[len("templates/"):]
                # „Blog-Banner.meta.json" → „Blog-Banner"; `.suffix` allein
                # liefert dort nur „.json" und liesse den Namen gespalten.
                basis = datei
                for endung in (".meta.json", ".html", ".txt"):
                    if basis.endswith(endung):
                        basis = basis[: -len(endung)]
                        break
                e = vorlagen.setdefault(basis, {
                    "schluessel": f"vorlage:{basis}",
                    "titel": "Standardsignatur" if basis == "signature" else basis,
                    "hinweis": "", "dateien": [], "bytes": 0,
                })
                e["dateien"].append(name)
                e["bytes"] += entry.file_size

            elif name.startswith("data/"):
                rel = name[len("data/"):]
                teile = Path(rel).parts
                if _ausgeschlossen(teile):
                    continue
                bereiche.setdefault(_bereich_von(rel), []).append(
                    {"name": name, "bytes": entry.file_size})

    gruppen: list[dict] = []

    daten_eintraege = []
    for schluessel, titel, erlaeuterung in _BEREICHE:
        dateien = bereiche.get(schluessel) or []
        if not dateien:
            continue
        daten_eintraege.append({
            "schluessel": f"daten:{schluessel}",
            "titel": titel,
            "hinweis": erlaeuterung,
            "dateien": [d["name"] for d in dateien],
            "bytes": sum(d["bytes"] for d in dateien),
        })
    if daten_eintraege:
        gruppen.append({"schluessel": "daten", "titel": "Konfiguration und Daten",
                        "eintraege": daten_eintraege})

    if vorlagen:
        for e in vorlagen.values():
            # Nur das HTML ist Pflicht: Ohne .txt entsteht die Textfassung
            # seit v1.10.89 automatisch daraus.
            fehlend = [t for t, endung in (("HTML", ".html"),)
                       if not any(d.endswith(endung) for d in e["dateien"])]
            e["hinweis"] = ("unvollständig — " + ", ".join(fehlend) + " fehlt"
                            if fehlend else
                            ", ".join(sorted(d.rsplit("/", 1)[-1] for d in e["dateien"])))
        gruppen.append({
            "schluessel": "vorlagen", "titel": "Signaturvorlagen",
            "eintraege": sorted(vorlagen.values(), key=lambda e: e["titel"].lower()),
        })

    return {"ok": True, "error": "", "gruppen": gruppen, "herkunft": _herkunft(zip_bytes)}


def _herkunft(zip_bytes) -> dict:
    """Woher das Backup stammt und was nicht zu diesem Gateway passt ({"zeilen": [...], "warnungen": [...]}). Wirft nie."""
    import re
    import settings_store
    zeilen, warnungen = [], []
    try:
        with zipfile.ZipFile(_zip_quelle(zip_bytes)) as zf:
            namen = set(zf.namelist())
            kopf = zf.read("README.txt").decode("utf-8", "replace") if "README.txt" in namen else ""
            werte = json.loads(zf.read("data/settings.json")) if "data/settings.json" in namen else {}
        werte = werte if isinstance(werte, dict) else {}
        feld = {m.group(1): m.group(2).strip() for m in re.finditer(r"^(Erstellt|Version):\s*(.+)$", kopf, re.M)}
        if feld.get("Erstellt"):
            zeilen.append("Erstellt: " + (settings_store.ortszeit(feld["Erstellt"]) or feld["Erstellt"]))
        if feld.get("Version"):
            zeilen.append(f"Version: {feld['Version'][:20]}")
            def zahl(v): return tuple(int(x) for x in re.findall(r"\d+", v)[:3])
            if zahl(feld["Version"]) > zahl(config.VERSION):
                warnungen.append(f"Es stammt aus der neueren Version {feld['Version'][:20]}, hier läuft {config.VERSION}. Aktualisiere zuerst.")
        for k, name in (("TENANT_DOMAIN", "Tenant"), ("PUBLIC_HOSTNAME", "Außenadresse")):
            dort, hier = str(werte.get(k) or "").strip(), str(settings_store.get(k) or "").strip()
            if dort:
                zeilen.append(f"{name}: {dort[:100]}")
            if dort and hier and dort.lower() != hier.lower():
                warnungen.append(f"{name} im Backup: {dort[:100]}, hier: {hier}. Es gehört wohl zu einer anderen Installation.")
    except Exception as exc:                                # noqa: BLE001
        log.warning("Backup: Herkunft nicht lesbar: %s", exc)
    return {"zeilen": zeilen, "warnungen": warnungen}


def _verschieben(quelle: Path, ziel: Path) -> None:
    """Umbenennen; liegt das Ziel auf einem anderen Dateisystem, daneben kopieren und dort umbenennen."""
    import errno
    import shutil
    try:
        os.replace(quelle, ziel)
        return
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
    tmp = ziel.with_name(ziel.name + ".umzug")
    try:
        tmp.touch(mode=0o600, exist_ok=False)                 # nie offen lesbar, auch nicht während des Kopierens
        shutil.copy2(quelle, tmp)
        os.replace(tmp, ziel)
    finally:
        tmp.unlink(missing_ok=True)
    quelle.unlink()


def restore_backup(zip_bytes, auswahl: list[str] | None = None) -> dict:
    """
    Stellt Backup wieder her. `zip_bytes`: Bytes oder Pfad einer ZIP-Datei.

    `auswahl` = Liste von ZIP-Namen. `None` bedeutet ALLES — so verhält sich
    der Aufruf wie vor der Auswahlmöglichkeit, und ein Aufrufer, der die neue
    Angabe nicht kennt, stellt nicht versehentlich nichts wieder her. Eine
    LEERE Liste ist dagegen eine Aussage („nichts ausgewählt") und wird
    abgelehnt, statt kommentarlos ein Nichts-Ergebnis zu melden.

    Ablauf in zwei Phasen: (1) alles Gewählte wird gestreamt in ein Zwischenverzeichnis
    ausgepackt (CRC jedes Eintrags geprüft) — scheitert hier etwas, bleibt der laufende
    Stand unberührt; (2) jede Datei wird per Umbenennen an ihren Platz gesetzt, die alte
    zuvor beiseitegelegt; scheitert ein Schritt, kommt der alte Stand vollständig zurück.
    settings.json ist der letzte Schritt (Konsistenz-Anker: scheitert vorher etwas, bleibt
    sie unberührt — kein Halbzustand aus neuen Postfach-Flags und altem Betriebsmodus).

    Returns {"ok": bool, "restored_files": int, "warnings": list[str], "error": str}
    """
    import shutil
    import uuid
    errors = validate_backup(zip_bytes)
    if errors:
        return {"ok": False, "error": errors[0], "restored_files": 0, "warnings": []}

    gewaehlt: set[str] | None = None
    if auswahl is not None:
        gewaehlt = {str(n) for n in auswahl}
        if not gewaehlt:
            return {"ok": False, "error": "Nichts ausgewählt — nichts wiederhergestellt.",
                    "restored_files": 0, "warnings": []}

    warnings: list[str] = []
    plan: list[tuple[Path, Path, bool]] = []          # (Ziel, ausgepackt, geheim)
    kennung = uuid.uuid4().hex[:8]
    arbeit = DATA_DIR / "backup-tmp" / f"restore-{kennung}"
    vorlagen_arbeit = TEMPLATE_DIR / f".restore-{kennung}"
    angelegt: list[tuple[Path, Path | None]] = []     # (Ziel, beiseitegelegte alte Datei oder None)
    behalten: list[str] = []                          # nicht zurückgelegte alte Dateien
    settings_ziel = None
    protokoll_staged: Path | None = None
    settings_staged = None
    try:
        with zipfile.ZipFile(_zip_quelle(zip_bytes)) as zf:
            gewaehlte = [e for e in zf.infolist()
                         if not e.is_dir() and e.filename != "README.txt"
                         and (gewaehlt is None or e.filename in gewaehlt)]
            bedarf = int(sum(e.file_size for e in gewaehlte) * 1.2)
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            frei = shutil.disk_usage(DATA_DIR).free
            if frei < bedarf:
                return {"ok": False, "restored_files": 0, "warnings": [],
                        "error": f"Zu wenig freier Speicherplatz für die Wiederherstellung: {frei // 2**20} MB frei, "
                                 f"etwa {bedarf // 2**20} MB nötig. Nichts wurde verändert."}
            arbeit.mkdir(parents=True, exist_ok=True)

            # Phase 1: auspacken (gestreamt), nichts Laufendes anfassen
            for entry in gewaehlte:
                name = entry.filename
                if name.startswith("data/"):
                    rel = name[len("data/"):]
                    # Zip-Slip-Schutz über secure_io.safe_join: ein blosser
                    # startswith()-Vergleich liesse Geschwisterpfade mit gleichem
                    # Präfix durch (/app/data-evil). Siehe dort.
                    target = secure_io.safe_join(DATA_DIR, rel)
                    if target is None:
                        warnings.append(f"Übersprungen (ungültiger Pfad): {name}")
                        continue
                    # Ausgeschlossene Unterverzeichnisse nicht wiederherstellen
                    if _ausgeschlossen(Path(rel).parts):
                        continue
                    staged = arbeit / f"{len(plan):05d}"
                    with zf.open(entry) as quelle, open(staged, "wb") as ziel:
                        shutil.copyfileobj(quelle, ziel, 1 << 20)
                    if rel == "settings.json":
                        settings_ziel, settings_staged = target, staged
                        staged = arbeit / "settings.neu"
                        settings_staged.rename(staged)
                        settings_staged = staged
                        continue                        # kommt zuletzt, mit Zusammenführung
                    if rel == PROTOKOLL_DB:
                        # Wird ergänzt, nie ersetzt. Eigener Name: Die laufende Nummer bekäme sonst die nächste Datei.
                        protokoll_staged = staged.rename(arbeit / "aenderungen.neu")
                        continue
                    plan.append((target, staged, True))
                    if rel == "auth.pfx":
                        warnings.append(
                            "AUTH_PFX_RESTORED: auth.pfx wurde aus dem Backup "
                            "wiederhergestellt — bitte in Entra App-Registrierung "
                            "prüfen ob dieses Zertifikat noch hinterlegt ist "
                            "(Einstellungen → Debug → EXO PowerShell Zertifikat)."
                        )

                elif name.startswith("templates/"):
                    rel = name[len("templates/"):]
                    target = secure_io.safe_join(TEMPLATE_DIR, rel)
                    if target is None:
                        warnings.append(f"Übersprungen (ungültiger Pfad): {name}")
                        continue
                    vorlagen_arbeit.mkdir(parents=True, exist_ok=True)
                    staged = vorlagen_arbeit / f"{len(plan):05d}"
                    with zf.open(entry) as quelle, open(staged, "wb") as ziel:
                        shutil.copyfileobj(quelle, ziel, 1 << 20)
                    # Signaturvorlagen sind KEINE Geheimnisse — hier absichtlich
                    # kein secure_io: ensure_dir() würde auch das
                    # Vorlagenverzeichnis auf 700 ziehen, und der Betreiber
                    # bearbeitet diese Dateien vom Host aus.
                    plan.append((target, staged, False))

            # settings.json: USER_BOOKINGS (auto-ermittelte Bookings-URLs) aus dem laufenden System
            # mergen, damit nach dem Restore ermittelte URLs nicht verloren gehen. Auch hier gilt die
            # Auswahl: Wer nur eine Vorlage zurückholt, will seine laufende Konfiguration NICHT
            # überschrieben bekommen (settings_ziel bleibt dann None).
            if settings_ziel is not None:
                backup_settings_bytes = settings_staged.read_bytes()
                try:
                    current_settings_path = DATA_DIR / "settings.json"
                    if current_settings_path.exists():
                        current = json.loads(current_settings_path.read_bytes())
                        backup_settings = json.loads(backup_settings_bytes)
                        # Merge: current USER_BOOKINGS win over backup (auto-fetched data)
                        live_bookings = current.get("USER_BOOKINGS") or {}
                        if live_bookings:
                            merged = {**backup_settings.get("USER_BOOKINGS", {}), **live_bookings}
                            backup_settings["USER_BOOKINGS"] = merged
                            backup_settings_bytes = json.dumps(backup_settings, ensure_ascii=False,
                                                               indent=2).encode()
                            warnings.append(
                                f"USER_BOOKINGS: {texte.zahl(len(live_bookings), 'Bookings-URL', 'Bookings-URLs')} aus dem "
                                "laufenden System in die wiederhergestellten Einstellungen übernommen."
                            )
                except Exception as merge_exc:
                    log.warning("Backup restore: USER_BOOKINGS merge failed: %s", merge_exc)
                settings_staged.write_bytes(backup_settings_bytes)
                plan.append((settings_ziel, settings_staged, True))

        # Phase 2: einsetzen. Jede alte Datei wird zuerst beiseitegelegt, damit ein Fehler alles zurückdreht.
        for n, (target, staged, geheim) in enumerate(plan):
            # ZWINGEND Rechte wie secure_io: ohne das kämen Anmeldezertifikat, Einstellungen und
            # S/MIME-Privatschluessel mit umask-Rechten (644) zurück — die Wiederherstellung
            # verschlechterte die Rechte genau dann, wenn ein Betreiber ein Problem behebt.
            if geheim:
                secure_io.ensure_dir(target.parent)
                staged.chmod(0o600)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
            alt = None
            if target.exists():
                # Im selben Ordner wie die ausgepackte Datei, damit neben ihrem Ziel: templates/ und data/ sind
                # getrennt eingehängt.
                alt = staged.with_name(staged.name + ".alt")
                _verschieben(target, alt)
            angelegt.append((target, alt))
            _verschieben(staged, target)
        restored = len(plan)
        if protokoll_staged is not None:
            try:
                import aenderungsprotokoll
                log.info("Änderungsprotokoll: %d Einträge aus dem Backup ergänzt", aenderungsprotokoll.einspielen(protokoll_staged))
                restored += 1                                 # zählt wie jede andere gewählte Datei
            except Exception as exc:                          # noqa: BLE001
                warnings.append(f"Änderungsprotokoll aus dem Backup nicht übernommen: {exc}")

        # Settings live neu laden
        try:
            import settings_store
            settings_store.init()
        except Exception as exc:
            warnings.append(f"Settings-Reload: {exc} — Neustart empfohlen.")

        log.info("Backup restored: %d files, %d warnings", restored, len(warnings))
        return {"ok": True, "restored_files": restored, "warnings": warnings, "error": ""}

    except Exception as exc:
        log.error("Backup restore failed: %s — alter Stand wird wiederhergestellt", exc)
        for target, alt in reversed(angelegt):
            try:
                if alt is not None:
                    _verschieben(alt, target)
                elif alt is None:
                    target.unlink(missing_ok=True)
            except OSError as rexc:
                log.error("Rückfall für %s fehlgeschlagen: %s", target, rexc)
                if alt is not None:
                    behalten.append(f"{target.name}: {alt}")
                warnings.append(f"Rückfall für {target.name} fehlgeschlagen: {rexc}")
        if behalten:
            return {"ok": False, "restored_files": 0, "warnings": warnings,
                    "error": f"{exc} — {texte.zahl(len(behalten), 'Datei ließ', 'Dateien ließen')} sich nicht zurücklegen. "
                             f"Die alten Fassungen liegen hier: {'; '.join(behalten)}"}
        return {"ok": False, "error": f"{exc} — der bisherige Stand wurde belassen bzw. wiederhergestellt.",
                "restored_files": 0, "warnings": warnings}
    finally:
        if not behalten:                                      # sonst ginge die einzige alte Kopie verloren
            shutil.rmtree(arbeit, ignore_errors=True)
            shutil.rmtree(vorlagen_arbeit, ignore_errors=True)


def _entschluesseln_datei(quelle: Path, ziel: Path, passwort: str) -> None:
    """Gestreamt entschlüsseln; das GCM-Tag (letzte 16 Byte) wird am Ende geprüft. `ziel` ist bis zum
    Abschluss NICHT vertrauenswürdig — bei jedem Fehler löscht diese Funktion es."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    if not passwort:
        raise PasswortFehler("Dieses Backup ist verschlüsselt — Passwort angeben.")
    a = len(MAGIE)
    laenge = quelle.stat().st_size
    if laenge < a + _SALZ + _NONCE + 16:
        raise PasswortFehler("Passwort falsch oder Datei beschädigt.")
    with open(quelle, "rb") as ein:
        kopf = ein.read(a + _SALZ + _NONCE)
        salz, nonce = kopf[a:a + _SALZ], kopf[a + _SALZ:]
        ein.seek(laenge - 16)
        tag = ein.read(16)
        ein.seek(len(kopf))
        rest = laenge - len(kopf) - 16
        dec = Cipher(algorithms.AES(_schluessel(passwort, salz)), modes.GCM(nonce, tag)).decryptor()
        dec.authenticate_additional_data(kopf)
        try:
            with open(ziel, "wb") as aus:
                while rest > 0:
                    block = ein.read(min(1 << 20, rest))
                    rest -= len(block)
                    aus.write(dec.update(block))
                dec.finalize()
        except (InvalidTag, ValueError):
            ziel.unlink(missing_ok=True)
            raise PasswortFehler("Passwort falsch oder Datei beschädigt.") from None
        except BaseException:
            ziel.unlink(missing_ok=True)
            raise


def upload_uebernehmen(quelle, passwort: str = "") -> Path:
    """Hochgeladene Datei (Dateiobjekt) → Pfad einer geprüften, unverschlüsselten ZIP-Datei in
    data/backup-tmp/. Alles gestreamt: Der Speicherbedarf hängt nicht von der Größe ab. Entschlüsselung
    (GCM-Tag) und ZIP-Prüfung (CRC aller Einträge) laufen VOR jedem Eingriff in data/. Der Aufrufer
    löscht die Datei danach (`backup_aufraeumen`). Raises PasswortFehler, BackupFehler."""
    import shutil
    import uuid
    arbeit = DATA_DIR / "backup-tmp"
    arbeit.mkdir(parents=True, exist_ok=True)
    quelle.seek(0, 2)
    groesse = quelle.tell()
    quelle.seek(0)
    frei = shutil.disk_usage(DATA_DIR).free
    bedarf = int(groesse * 2.2)
    if frei < bedarf:
        raise BackupFehler(f"Zu wenig freier Speicherplatz für die Wiederherstellung: {frei // 2**20} MB frei, "
                           f"etwa {bedarf // 2**20} MB nötig.")
    kennung = uuid.uuid4().hex[:8]
    roh = arbeit / f"upload-{kennung}.bin"
    klar = arbeit / f"upload-{kennung}.zip"
    try:
        with open(roh, "wb") as f:
            shutil.copyfileobj(quelle, f, 1 << 20)
        with open(roh, "rb") as f:
            kopf = f.read(max(len(MAGIE), len(sicherung.MAGIE)))
        if kopf.startswith(sicherung.MAGIE):                 # Datei der automatischen Sicherung
            if not passwort:
                raise PasswortFehler("Diese Sicherung ist verschlüsselt. Gib ihr Kennwort ein.")
            try:
                sicherung.entschluesseln(roh, klar, passwort)
            except sicherung.SicherungFehler as exc:
                raise PasswortFehler(str(exc)) from None
        elif kopf.startswith(MAGIE):
            _entschluesseln_datei(roh, klar, passwort)
            roh.unlink(missing_ok=True)
        else:
            os.replace(roh, klar)
        try:
            with zipfile.ZipFile(klar) as zf:
                if zf.testzip() is not None:
                    raise BackupFehler("Das Backup ist beschädigt (Prüfsumme einer Datei stimmt nicht).")
        except zipfile.BadZipFile:
            raise BackupFehler("Ungültige ZIP-Datei.") from None
        return klar
    except BaseException:
        klar.unlink(missing_ok=True)
        raise
    finally:
        roh.unlink(missing_ok=True)
