"""Verschlüsselung der Notbetrieb-Kopie (Schatten) auf der Platte.

Die Kopie (`notbetrieb/schatten.db` und je Mail eine `.eml`) enthält Mails, Kontakte, Termine. Dateirechte
(600/700) schützen nicht vor einem gestohlenen Datenträger, einem Abbild der VM oder einem Backup des Hosts.
Deshalb liegt nichts davon im Klartext auf der Platte:

* **Datenschlüssel** (32 Zufallsbytes) — nur im Arbeitsspeicher (`_dek`). Er steht nie auf der Platte, in
  keinem Protokoll, in keinem Backup (`notbetrieb/` ist ohnehin vom Backup ausgenommen).
* **Umschläge** in `notbetrieb/schluessel.json` (600): derselbe Datenschlüssel, einmal von der
  **Passphrase** (scrypt + AES-GCM) umhüllt. Nach jedem Start ist die Kopie **gesperrt**, bis jemand die Passphrase
  eingibt: Es wird nichts mehr geschrieben, auch nicht still unverschlüsselt (fail-closed); die Aufgabe „Passphrase
  eingeben“ erscheint. Ein Key-Vault-Umschlag („keyvault“) aus früheren Fassungen bleibt in der Datei stehen und
  wird nicht mehr benutzt; er wird nie gelöscht oder verändert.
* **Mails**: je `.eml` AES-256-GCM (`NBE1` + Nonce + Chiffrat, der Dateiname ist authentifizierte Zusatzdaten —
  eine vertauschte Datei fällt auf).
* **Datenbank**: SQLCipher (AES-256), Schlüssel per HKDF aus dem Datenschlüssel.

Die Passphrase wird beim Einrichten einmal angezeigt (zum Ausdrucken/Ablegen) und nirgends gespeichert; geprüft
wird sie mit `pruefen_passphrase` (Probe-Entschlüsselung, ändert nichts).
"""
from __future__ import annotations

import base64
import json
import logging
import os
import secrets
import threading
import time
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

import config
import secure_io

log = logging.getLogger(__name__)

MAGIE = b"NBE1"
SQLITE_KOPF = b"SQLite format 3\x00"
_SCRYPT = {"n": 2 ** 15, "r": 8, "p": 1}

_lock = threading.RLock()
_dek: bytes | None = None


class Gesperrt(RuntimeError):
    """Die Kopie ist verschlüsselt und der Datenschlüssel liegt nicht im Speicher."""


class KopieUnlesbar(Gesperrt):
    """Die Datenbank der Kopie passt nicht zum Schlüssel (SQLCipher: „file is not a database“). Unterklasse von
    `Gesperrt`, damit jede Stelle, die eine gesperrte Kopie schon abfängt (Seite, Takt, Bereitschaft, 423 statt 500),
    auch diesen Fall abfängt. Nur dieser eine Befund: belegt, gesperrt, voll, E/A-Fehler oder fehlendes Leserecht
    bleiben eigene Fehler — sonst legte jemand wegen einer kurzen Störung eine gesunde Kopie zur Seite."""


UNLESBAR = ("Die Kopie des Ausfallschutzes passt nicht zum Schlüssel und lässt sich nicht lesen. Lege sie unter "
            "EXO-Ausfallschutz → Verschlüsselung der Kopie zur Seite, dann baut sie sich aus Exchange neu auf.")


def _wurzel() -> Path:
    return Path(config.DATA_DIR) / "notbetrieb"


def _pfad() -> Path:
    return _wurzel() / "schluessel.json"


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode("ascii")


def _unb64(s: str) -> bytes:
    return base64.b64decode(s.encode("ascii"))


# ── Zustand ──────────────────────────────────────────────────────────────────

def eingerichtet() -> bool:
    return _pfad().is_file()


def entsperrt() -> bool:
    return _dek is not None


def zustand() -> str:
    """EINE Quelle für Aufgabe, Abnahme und Oberfläche:

    * `nicht_eingerichtet` — keine Schlüsseldatei, keine verschlüsselten Reste.
    * `gesperrt` — Schlüsseldatei da, Datenschlüssel nicht im Speicher (nach jedem Start).
    * `entsperrt` — Schlüssel im Speicher, Schlüsseldatei da, die Datenbank passt (oder es gibt noch keine).
    * `ungesichert` — Schlüssel im Speicher, aber die Schlüsseldatei fehlt: Nach dem nächsten Neustart wäre die
      Kopie verloren. Ausweg: „Neue Passphrase erzeugen“ (passphrase_neu_setzen schreibt die Datei neu).
    * `verwaist` — verschlüsselte Reste (NBE1-Mails, schatten.db ohne SQLite-Kopf), aber weder Schlüsseldatei
      noch Schlüssel: Kein Schlüssel öffnet sie mehr. Ausweg: zur Seite legen (auch über „Einrichten“).
    * `unlesbar` — Schlüssel und Schlüsseldatei da, aber die Datenbank passt nicht dazu. Ausweg: zur Seite legen."""
    if entsperrt():
        if not eingerichtet():
            return "ungesichert"
        return "unlesbar" if db_passt() is False else "entsperrt"
    if eingerichtet():
        return "gesperrt"
    return "verwaist" if verschluesselte_reste() else "nicht_eingerichtet"


# Ob in einer zur Seite gelegten Kopie noch Post liegt, die im Notbetrieb angenommen und nie zurückgespielt wurde, lässt
# sich ohne ihren Schlüssel nicht feststellen. Deshalb nie „darf gelöscht werden“ ohne diese Bedingung.
BEISEITE_HINWEIS = ("Lösch den Ordner erst, wenn du sicher bist, dass darin keine Post aus einem Notbetrieb fehlt: Mit der "
                    "früheren Schlüsseldatei (schluessel.json oder schluessel.json.alt-…) und ihrer Passphrase wäre sie "
                    "wieder lesbar.")

# Was zu tun ist, je Zustand, der die Kopie gefährdet oder unbrauchbar macht — EINE Quelle für Aufgabe, Bereitschaft
# und Oberfläche. Ort: EXO-Ausfallschutz → Verschlüsselung der Kopie.
GEFAHR = {
    "ungesichert": ("Die Schlüsseldatei der Kopie fehlt. Der Schlüssel liegt nur noch im Arbeitsspeicher: Nach dem nächsten "
                    "Neustart wäre die Kopie mit keiner Passphrase mehr lesbar.",
                    "EXO-Ausfallschutz → Verschlüsselung der Kopie → „Neue Passphrase erzeugen“ und die Passphrase ablegen."),
    "verwaist": ("Es liegt eine verschlüsselte Kopie ohne Schlüsseldatei da. Kein Schlüssel öffnet sie mehr, der Abgleich ruht.",
                 "EXO-Ausfallschutz → Verschlüsselung der Kopie → „Zur Seite legen und neu einrichten“. Die alte Kopie "
                 "kommt in einen Ordner verwaist-<Zeit> unter data/notbetrieb. " + BEISEITE_HINWEIS),
    "unlesbar": ("Die Kopie passt nicht zum Schlüssel und lässt sich nicht lesen. Der Abgleich ruht.",
                 "EXO-Ausfallschutz → Verschlüsselung der Kopie → „Zur Seite legen“. Die Kopie baut sich danach aus Exchange "
                 "neu auf; die alte liegt in einem Ordner verwaist-<Zeit> unter data/notbetrieb. " + BEISEITE_HINWEIS),
}


def verschluesselte_reste() -> bool:
    """Liegen verschlüsselte Dateien der Kopie da? Bricht beim ersten Fund ab."""
    w = _wurzel()
    db = w / "schatten.db"
    try:
        if db.is_file() and db.stat().st_size:
            with open(db, "rb") as f:
                if f.read(16) != SQLITE_KOPF:
                    return True
        for p in (w / "mime").rglob("*.eml") if (w / "mime").is_dir() else []:
            with open(p, "rb") as f:
                if f.read(4) == MAGIE:
                    return True
    except OSError:
        return False
    return False


# Ergebnis der Probe je Datei (Gerät, Inode) und Schlüssel: einmal je Prozess und Dateistand. Ersetzt wird die
# Datei immer mit neuem Inode (migrieren, zur Seite legen, Wiederherstellung von Hand); Schreiben in dieselbe
# Datei ändert nicht, zu welchem Schlüssel sie gehört.
_probe: dict = {}


def _schluessel_marke() -> str:
    import hashlib
    return hashlib.sha256(b"nbe-probe" + (_dek or b"")).hexdigest()[:16]


def db_passt() -> bool | None:
    """True: die Datenbank öffnet mit dem Schlüssel im Speicher. False: sie passt nicht dazu („file is not a
    database“). None: nichts zu prüfen (keine Datei, Klartext-Altbestand, kein Schlüssel). Andere Fehler beim Öffnen
    (belegt, voll, E/A, Rechte) werden NICHT als „passt nicht“ gewertet, sondern weitergereicht."""
    db = _wurzel() / "schatten.db"
    if _dek is None:
        return None
    try:
        st = db.stat()
    except FileNotFoundError:
        return None
    if not st.st_size:
        return None
    with open(db, "rb") as f:
        if f.read(16) == SQLITE_KOPF:
            return None
    marke = (st.st_dev, st.st_ino, _schluessel_marke())
    if marke in _probe:
        return _probe[marke]
    import sqlcipher3
    con = sqlcipher3.connect(str(db))
    try:
        con.execute(f"PRAGMA key = \"x'{datenbank_schluessel()}'\"")
        con.execute("SELECT count(*) FROM sqlite_master").fetchone()
        passt = True
    except sqlcipher3.DatabaseError as exc:
        if not _passt_nicht(exc):
            raise
        passt = False
    finally:
        con.close()
    _probe.clear()
    _probe[marke] = passt
    return passt


def _passt_nicht(exc: Exception) -> bool:
    """Genau der Befund „Datei ist keine (mit diesem Schlüssel lesbare) Datenbank“ (SQLITE_NOTADB)."""
    import sqlcipher3
    return (isinstance(exc, sqlcipher3.DatabaseError) and not isinstance(exc, sqlcipher3.OperationalError)
            and "file is not a database" in str(exc))


def db_pruefen() -> None:
    """Vor jedem Öffnen der Kopie (notbetrieb._conn): passt sie nicht zum Schlüssel → `KopieUnlesbar`."""
    if db_passt() is False:
        raise KopieUnlesbar(UNLESBAR)


def zur_seite_legen() -> dict:
    """Unlesbare Kopie (Zustand `verwaist` oder `unlesbar`) nach `notbetrieb/verwaist-<Zeit>/` verschieben — nie
    löschen: Mails, die nur dort lagen, bleiben erhalten, falls sich der passende Schlüssel doch noch findet. Die
    Schlüsseldatei bleibt, wo sie ist. Danach baut der Abgleich die Kopie aus Exchange neu auf. → {ordner, mails}"""
    with _lock:
        z = zustand()
        if z not in ("verwaist", "unlesbar"):
            raise RuntimeError("Die Kopie ist lesbar: Zur Seite gelegt wird nur eine Kopie, die zu keinem Schlüssel passt.")
        return _beiseite()


def _beiseite() -> dict:
    import notbetrieb
    w = _wurzel()
    ziel = w / f"verwaist-{time.strftime('%Y%m%d-%H%M%S')}"
    n = 0
    while ziel.exists():
        n += 1
        ziel = w / f"verwaist-{time.strftime('%Y%m%d-%H%M%S')}-{n}"
    with notbetrieb._lock:
        secure_io.ensure_dir(ziel)
        mails = sum(1 for _ in (w / "mime").rglob("*.eml")) if (w / "mime").is_dir() else 0
        if (w / "mime").is_dir():
            (w / "mime").replace(ziel / "mime")
        for zusatz in ("", "-wal", "-shm", "-journal"):
            q = w / f"schatten.db{zusatz}"
            if q.exists():
                q.replace(ziel / q.name)
        _probe.clear()
        notbetrieb.abgleich_zuruecksetzen()
        _geaendert()
    log.warning("notbetrieb: unlesbare Kopie zur Seite gelegt nach %s (%d Mails)", ziel, mails)
    return {"ordner": str(ziel), "mails": mails}


def vergessen() -> None:
    """Datenschlüssel aus dem Speicher nehmen (Tests, Beenden)."""
    global _dek
    with _lock:
        _dek = None
    _geaendert()


def _umschlaege() -> dict:
    return json.loads(_pfad().read_text(encoding="utf-8"))


# ── Umhüllen ─────────────────────────────────────────────────────────────────

def _kdf(passphrase: str, salz: bytes) -> bytes:
    return Scrypt(salt=salz, length=32, **_SCRYPT).derive(passphrase.encode("utf-8"))


def _mit_passphrase_umhuellen(dek: bytes, passphrase: str) -> dict:
    salz, nonce = os.urandom(16), os.urandom(12)
    return {"salz": _b64(salz), "nonce": _b64(nonce), "n": _SCRYPT["n"],
            "ct": _b64(AESGCM(_kdf(passphrase, salz)).encrypt(nonce, dek, b"nbe-dek"))}


def _passphrase_oeffnen(umschlag: dict, passphrase: str) -> bytes:
    salz = _unb64(umschlag["salz"])
    schluessel = Scrypt(salt=salz, length=32, n=int(umschlag.get("n", _SCRYPT["n"])),
                        r=_SCRYPT["r"], p=_SCRYPT["p"]).derive(passphrase.strip().encode("utf-8"))
    return AESGCM(schluessel).decrypt(_unb64(umschlag["nonce"]), _unb64(umschlag["ct"]), b"nbe-dek")


def neue_passphrase() -> str:
    """Sechs Gruppen zu je fünf Zeichen ohne Verwechslungszeichen — zum Abtippen von Papier."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "-".join("".join(secrets.choice(alphabet) for _ in range(5)) for _ in range(6))


# ── Einrichten / Entsperren ──────────────────────────────────────────────────

def _bald_abgleichen() -> None:
    """Kopie gerade lesbar geworden: der Abgleich soll nicht bis zum nächsten Viertelstundentakt warten."""
    import scheduler
    scheduler.notbetrieb_bald()


def _geaendert() -> None:
    """Nach jedem Wechsel von Schlüssel, Schlüsseldatei oder Kopie: Sammelpunkt und Banner lesen zehn Sekunden lang
    einen Zwischenstand (aufgaben._TTL_S). Ohne das zeigte die Seite direkt nach dem Entsperren noch „gesperrt“."""
    import aufgaben
    aufgaben.vergessen()


def _umschlaege_schreiben(daten: dict) -> None:
    secure_io.ensure_dir(_wurzel())
    secure_io.write_secret_json(_pfad(), daten)
    _geaendert()


def _neuer_datenschluessel() -> bytes:
    return os.urandom(32)


def einrichten() -> dict:
    """Erzeugt den Datenschlüssel, umhüllt ihn und schaltet die Kopie frei. Gibt `{passphrase}` zurück —
    die Passphrase wird NUR hier sichtbar. Bereits Eingerichtetes wird nie überschrieben (die Kopie wäre sonst
    unlesbar). Liegen verschlüsselte Reste ohne Schlüssel da (`verwaist`), kommen sie VOR dem neuen Schlüssel zur
    Seite — sonst lägen unlesbare Dateien neben neuen, und die Seite scheiterte an der alten Datenbank. Der Knopf
    sagt das vorher."""
    global _dek
    with _lock:
        if eingerichtet():
            raise RuntimeError("Die Verschlüsselung ist bereits eingerichtet")
        if _dek is not None:
            raise RuntimeError("Der Schlüssel der Kopie ist noch im Speicher: Erzeuge eine neue Passphrase, statt neu "
                               "einzurichten, sonst ist die Kopie verloren.")
        beiseite = _beiseite() if verschluesselte_reste() else None
        dek = _neuer_datenschluessel()
        passphrase = neue_passphrase()
        daten = {"version": 1, "passphrase": _mit_passphrase_umhuellen(dek, passphrase)}
        _umschlaege_schreiben(daten)
        _dek = dek
        _geaendert()
        _bald_abgleichen()
        migrieren()
    return {"passphrase": passphrase, **({"beiseite": beiseite} if beiseite else {})}


def entsperren(passphrase: str) -> bool:
    global _dek
    with _lock:
        if not eingerichtet():
            return False
        try:
            _dek = _passphrase_oeffnen(_umschlaege()["passphrase"], passphrase)
        except Exception:                                         # noqa: BLE001 — falsche Passphrase
            return False
        _geaendert()
        _bald_abgleichen()
        migrieren()
        return True


def passphrase_bestaetigt() -> bool:
    """Hat jemand die Passphrase schon einmal eingegeben und damit gezeigt, dass er sie hat?"""
    return eingerichtet() and bool(_umschlaege().get("passphrase_bestaetigt"))


def passphrase_bestaetigen(passphrase: str) -> bool:
    """Probe-Entschlüsselung wie `pruefen_passphrase`; gelingt sie, wird das mit Zeitpunkt festgehalten (nur die
    Tatsache, nie die Passphrase). Die übrigen Umschläge der Datei bleiben unangetastet."""
    import time
    if not pruefen_passphrase(passphrase):
        return False
    with _lock:
        daten = _umschlaege()
        daten["passphrase_bestaetigt"] = time.time()
        _umschlaege_schreiben(daten)
    return True


def passphrase_neu_setzen() -> str:
    """Neue Passphrase für den vorhandenen Datenschlüssel — nur im entsperrten Zustand (sonst gibt es den Schlüssel
    nicht, den sie umhüllen soll). Ersetzt NUR den Passphrase-Umschlag und setzt „bestätigt“ zurück; alle anderen
    Einträge der Datei (auch ein früherer Key-Vault-Umschlag) bleiben unverändert. Die neue Passphrase steht nur
    im Rückgabewert. Im Zustand `ungesichert` (Schlüssel im Speicher, Datei fehlt) schreibt sie die Datei neu und
    rettet so die Kopie über den nächsten Neustart."""
    global _dek
    with _lock:
        if _dek is None:
            if not eingerichtet():
                raise RuntimeError("Die Verschlüsselung ist noch nicht eingerichtet")
            raise RuntimeError("Die Kopie ist gesperrt: Erst die bisherige Passphrase eingeben")
        passphrase = neue_passphrase()
        daten = _umschlaege() if eingerichtet() else {"version": 1}
        daten["passphrase"] = _mit_passphrase_umhuellen(_dek, passphrase)
        daten["passphrase_bestaetigt"] = None
        _umschlaege_schreiben(daten)
    return passphrase


def pruefen_passphrase(passphrase: str) -> bool:
    """Probe-Entschlüsselung: stimmt die abgelegte Passphrase? Ändert den Zustand nicht."""
    try:
        return len(_passphrase_oeffnen(_umschlaege()["passphrase"], passphrase)) == 32
    except Exception:                                             # noqa: BLE001
        return False


# ── Nutzung ──────────────────────────────────────────────────────────────────

def _schluessel() -> bytes:
    if _dek is None:
        if not eingerichtet() and verschluesselte_reste():
            # verwaist: Ohne Schlüsseldatei hilft keine Passphrase.
            raise Gesperrt("Die Kopie des Ausfallschutzes hat keine Schlüsseldatei mehr — zur Seite legen")
        raise Gesperrt("Die Kopie des Ausfallschutzes ist gesperrt — Passphrase eingeben")
    return _dek


def datenbank_schluessel() -> str:
    """Hex-Schlüssel für SQLCipher (`PRAGMA key = "x'…'"`)."""
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=b"nbe-db").derive(_schluessel()).hex()


def verschluesseln(pfad: Path | str, daten: bytes) -> bytes:
    nonce = os.urandom(12)
    return MAGIE + nonce + AESGCM(_schluessel()).encrypt(nonce, daten, Path(pfad).name.encode())


def entschluesseln(pfad: Path | str, blob: bytes) -> bytes:
    if not blob.startswith(MAGIE):
        return blob                                    # Altbestand im Klartext: wird beim Einrichten umgestellt
    return AESGCM(_schluessel()).decrypt(blob[4:16], blob[16:], Path(pfad).name.encode())


def lesen(pfad: Path | str) -> bytes:
    return entschluesseln(pfad, Path(pfad).read_bytes())


def schreiben(pfad: Path | str, daten: bytes) -> None:
    secure_io.write_secret_bytes(Path(pfad), verschluesseln(pfad, daten))


def klartext_dateien() -> list[Path]:
    """Dateien der Kopie, die NICHT verschlüsselt sind (Altbestand oder Fehler) — für Migration und Abnahme."""
    w = _wurzel()
    aus: list[Path] = []
    for p in sorted((w / "mime").rglob("*.eml")) if (w / "mime").is_dir() else []:
        with open(p, "rb") as f:
            if f.read(4) != MAGIE:
                aus.append(p)
    db = w / "schatten.db"
    if db.is_file():
        with open(db, "rb") as f:
            if f.read(16) == SQLITE_KOPF:
                aus.append(db)
    return aus


def kopie_vorhanden() -> bool:
    """Liegt überhaupt eine Kopie (Datenbank oder Mails) auf dem Datenträger? Billig: bricht beim ersten Fund ab."""
    w = _wurzel()
    return (w / "schatten.db").is_file() or ((w / "mime").is_dir() and any((w / "mime").rglob("*.eml")))


def _stand_klartext_pfad() -> Path:
    return _wurzel() / "klartext_stand.json"


def klartext_stand() -> dict:
    """Ergebnis der letzten Zählung: `{ts, anzahl, mails, datenbank}` oder `{}`. Enthält keinen Schlüssel."""
    try:
        return json.loads(_stand_klartext_pfad().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def klartext_pruefen() -> dict:
    """Takt: zählt die unverschlüsselten Dateien der Kopie und hält das Ergebnis fest; Abnahme und Aufgabe LESEN es
    nur (sie laufen bei jedem Seitenaufbau, die Zählung öffnet jede Datei). Ohne Kopie wird nichts geschrieben."""
    import time
    dateien = klartext_dateien()
    stand = {"ts": time.time(), "anzahl": len(dateien),
             "mails": sum(1 for p in dateien if p.suffix == ".eml"),
             "datenbank": any(p.name == "schatten.db" for p in dateien)}
    if _wurzel().is_dir():
        secure_io.write_secret_json(_stand_klartext_pfad(), stand)
    return stand


def klartext_takt() -> dict:
    """Ein Durchgang des Takts: im entsperrten Zustand Klartext-Reste verschlüsseln (idempotent), danach zählen.
    Gesperrt oder nicht eingerichtet bleibt der Klartext liegen — er wird gemeldet, nie still verändert."""
    if entsperrt() and klartext_dateien():
        try:
            migrieren()
        except Exception as exc:                                  # noqa: BLE001 — gemeldet über die Zählung
            log.warning("notbetrieb: Klartext-Reste nicht verschlüsselt: %s", str(exc)[:200])
    return klartext_pruefen()


def _lokale_ungesichert() -> int:
    """Im Notbetrieb entstandene Mails, die noch nicht nach Exchange zurückgespielt sind — sie gibt es NUR in der
    Kopie. Wirft `Gesperrt`, wenn die Datenbank verschlüsselt und nicht entsperrt ist (dann ist es unbekannt)."""
    import sqlite3
    db = _wurzel() / "schatten.db"
    if not db.is_file():
        return 0
    abfrage = "SELECT COUNT(*) FROM mails WHERE herkunft = 'lokal' AND zurueck IS NULL"
    with open(db, "rb") as f:
        klar = f.read(16) == SQLITE_KOPF
    try:
        if klar:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        else:
            import sqlcipher3
            con = sqlcipher3.connect(str(db))
            con.execute(f"PRAGMA key = \"x'{datenbank_schluessel()}'\"")
        try:
            return int(con.execute(abfrage).fetchone()[0])
        finally:
            con.close()
    except (sqlite3.OperationalError, sqlite3.DatabaseError) as exc:
        if "no such table" in str(exc):
            return 0
        raise


def verwerfen(passphrase_verloren: bool = False) -> dict:
    """Kopie (Datenbank und Mails) löschen; sie baut sich beim nächsten Abgleich aus Exchange neu auf. Die
    Schlüssel-Umschläge (`schluessel.json`) bleiben. Verweigert, solange der Notfall ausgerufen ist oder Mails
    in der Kopie liegen, die nur dort existieren (noch nicht nach Exchange zurückgespielt), und wenn das nicht
    feststellbar ist (verschlüsselt und gesperrt).

    `passphrase_verloren=True` ist der Ausweg, wenn die Kopie gesperrt ist und niemand die Passphrase hat: Sie ist
    dann ohnehin nicht mehr lesbar, auch nicht die Post darin. Erlaubt nur im gesperrten Zustand (sonst gäbe es den
    Weg über die Passphrase) und nie bei ausgerufenem Notfall. Die Schlüsseldatei wird dabei nicht gelöscht,
    sondern zur Seite gelegt (`schluessel.json.alt-<Zeit>`), damit die Verschlüsselung neu eingerichtet werden kann."""
    import shutil
    import notbetrieb
    with _lock:
        if zustand() in ("verwaist", "unlesbar"):
            raise RuntimeError("Die Kopie passt zu keinem Schlüssel: Lege sie zur Seite (EXO-Ausfallschutz → "
                               "Verschlüsselung der Kopie), statt sie zu verwerfen.")
        if notbetrieb.ausgerufen():
            raise RuntimeError("Der Notfall ist ausgerufen: Die Kopie wird gebraucht und nicht verworfen.")
        if passphrase_verloren and zustand() != "gesperrt":
            raise RuntimeError("Nur bei gesperrter Kopie: Sonst gib die Passphrase ein oder erzeuge eine neue.")
        try:
            offen = 0 if passphrase_verloren else _lokale_ungesichert()
        except Gesperrt:
            raise RuntimeError("Die Kopie ist gesperrt: Erst die Passphrase eingeben, damit geprüft werden kann, ob "
                               "sie Post enthält, die nur dort liegt.") from None
        if offen:
            raise RuntimeError(f"In der Kopie liegen {offen} im Notbetrieb entstandene Mails, die noch nicht nach "
                               "Exchange zurückgespielt sind. Erst zurückspielen, dann verwerfen.")
        with notbetrieb._lock:
            w = _wurzel()
            n_mails = sum(1 for _ in (w / "mime").rglob("*.eml")) if (w / "mime").is_dir() else 0
            if (w / "mime").is_dir():
                shutil.rmtree(w / "mime")
            db = w / "schatten.db"
            hatte_db = db.is_file()
            for name in ("", "-wal", "-shm", "-journal"):
                db.with_name(db.name + name).unlink(missing_ok=True)
        if passphrase_verloren:
            import time
            _pfad().replace(_pfad().with_name(f"schluessel.json.alt-{int(time.time())}"))
        stand = klartext_pruefen()
        _geaendert()
    log.warning("notbetrieb: Kopie verworfen (%d Mails, Datenbank %s%s)", n_mails, "ja" if hatte_db else "nein",
                ", Passphrase verloren, Schlüsseldatei zur Seite gelegt" if passphrase_verloren else "")
    return {"mails": n_mails, "datenbank": hatte_db, "stand": stand}


def migrieren() -> dict:
    """Bestehende Klartext-Kopien verschlüsseln: erst die Mails (je Datei atomar), dann die Datenbank
    (`sqlcipher_export` in eine neue Datei, die die alte ersetzt). Idempotent; wirft `Gesperrt` ohne Schlüssel."""
    import sqlcipher3

    _schluessel()
    mails = 0
    for p in klartext_dateien():
        if p.suffix == ".eml":
            schreiben(p, p.read_bytes())
            mails += 1
    db = _wurzel() / "schatten.db"
    db_umgestellt = False
    if db in klartext_dateien():
        neu = db.with_name("schatten.db.neu")
        neu.unlink(missing_ok=True)
        alt = sqlcipher3.connect(str(db))
        try:
            version = alt.execute("PRAGMA user_version").fetchone()[0]
            alt.execute(f"ATTACH DATABASE '{neu}' AS enc KEY \"x'{datenbank_schluessel()}'\"")
            alt.execute("SELECT sqlcipher_export('enc')")
            alt.execute(f"PRAGMA enc.user_version = {int(version)}")
            alt.execute("DETACH DATABASE enc")
        finally:
            alt.close()
        secure_io.harden_file(neu)
        neu.replace(db)
        for zusatz in ("-wal", "-shm", "-journal"):
            db.with_name(db.name + zusatz).unlink(missing_ok=True)
        db_umgestellt = True
    return {"mails": mails, "datenbank": db_umgestellt}
