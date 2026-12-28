"""S/MIME-Optionen je Nutzer: Standardwerte des Betreibers und persönliche Abweichungen.

Das Gateway entscheidet, das Add-in „S/MIME-Optionen“ zeigt und setzt nur Absichten
(Kopf `X-Exo-Smime`). Auch Standardwerte wirken deshalb im Gateway, nicht erst im Add-in:
Handy, Clients ohne Ereignisse und ein Ausfall des Add-ins verhalten sich gleich, und ein
Add-in-Fehler kann keine Klartextmail erzeugen.

Optionen
  signieren            Alle Mails standardmäßig signieren (Vorgabe an)
  zertifikatshinweis   Infoleiste mit dem Zertifikatszustand der Empfänger (nur Anzeige)
  verschluesseln       Standardmäßig verschlüsseln — nur wählbar, solange das Gateway-Portal
                       eingeschaltet ist: Mails an Empfänger ohne Zertifikat gehen dann über das
                       Portal. Ohne Portal immer aus (sie wären unzustellbar). Rein interne
                       Mails bleiben davon unberührt.
  hinweis_art          Infoleiste „Wird signiert/verschlüsselt gesendet“ (nur Anzeige, Vorgabe an)
  hinweis_ohne         Infoleiste „Wird ohne S/MIME gesendet“ (nur Anzeige, Vorgabe an)

Betreiber (settings.json, flache Schlüssel SMIME_OPT_*): Hauptschalter `SMIME_OPT_AKTIV`
(ab Werk aus), Standard je Option, und je Option, ob Nutzer sie ändern dürfen.

Nutzer: eine sqlite-Datei (`smime_optionen.db`), eine Zeile je Postfach und Option, nur
ABWEICHUNGEN vom Standard, geschrieben per UPSERT. In settings.json würde jede Änderung die
ganze Einstellungsdatei neu schreiben, und sie wüchse mit den Nutzern. Die Datei gehört ins
Backup (persönliche Wahl, nicht rekonstruierbar).
"""
from __future__ import annotations

import logging
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import config
import secure_io
import settings_store
import sqlite_basis

log = logging.getLogger(__name__)

_DB = Path(config.DATA_DIR) / "smime_optionen.db"

# Einstellbare Optionen → (Schlüssel für Standardwert, Schlüssel für „Nutzer darf ändern“)
OPTIONEN = {
    "signieren": ("SMIME_OPT_SIGNIEREN", "SMIME_OPT_SIGNIEREN_AENDERN"),
    "zertifikatshinweis": ("SMIME_OPT_HINWEIS", "SMIME_OPT_HINWEIS_AENDERN"),
}
SCHALTER = "SMIME_OPT_AKTIV"
# Persönliche Optionen ohne Betreiber-Einstellung: feste Vorgabe, immer änderbar (Ausnahme: verschluesseln,
# nur mit Portal). Gespeichert wird wie bei den anderen nur die Abweichung.
NUTZER_STANDARD = {"hinweis_art": True, "hinweis_ohne": True, "verschluesseln": False}
ALLE = tuple(OPTIONEN) + tuple(NUTZER_STANDARD)
VERSCHLUESSELN_ACHTUNG = ("Viele Empfänger außerhalb eurer Firma bekommen dann statt deiner Mail einen Link und müssen einen Code eingeben. "
                          "Mails nur an Kollegen gehen weiter normal.")
MAX_NUTZER = 50_000          # Obergrenze der Abweichler; darüber wird nicht mehr gespeichert (protokolliert)

_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS optionen (
           postfach TEXT NOT NULL, option TEXT NOT NULL, wert INTEGER NOT NULL, zuletzt TEXT NOT NULL,
           PRIMARY KEY (postfach, option)) WITHOUT ROWID""",
)
_sperre = threading.Lock()
_init_sperre = threading.Lock()
_bereit: set[str] = set()
_stand = 0          # zählt jede Änderung; Zwischenspeicher der Laufzeit vergleicht damit


def _zuruecksetzen() -> None:
    global _stand
    with _sperre:
        _bereit.clear()
    _stand = 0


@contextmanager
def _verbinden():
    pfad = _DB
    pfad.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(pfad), timeout=15, isolation_level=None, check_same_thread=False)
    try:
        con.execute("PRAGMA busy_timeout=15000")
        con.execute("PRAGMA synchronous=NORMAL")
        with _sperre:
            erster = str(pfad) not in _bereit
        if erster:
            with _init_sperre:
                with _sperre:
                    erster = str(pfad) not in _bereit
                if erster:
                    sqlite_basis.wal_einschalten(con)
                    for sql in _SCHEMA:
                        con.execute(sql)
                    with _sperre:
                        _bereit.add(str(pfad))
        for datei in (pfad, Path(str(pfad) + "-wal"), Path(str(pfad) + "-shm")):
            if datei.exists():
                secure_io.harden_file(datei)
        yield con
    finally:
        con.close()


def intern_satz() -> str:
    """Satz für jede Stelle, die einem Mitarbeiter „Verschlüsseln“ erklärt: Mit ENC_INTERN_NORMAL (ab Werk an) gehen Mails nur an
    interne Empfänger auch dann unverschlüsselt. Leer, wenn wirklich jede verschlüsselt wird."""
    if settings_store.get("ENC_INTERN_NORMAL") is not True:
        return ""
    return "Geht die Mail nur an Kollegen, wird sie nicht verschlüsselt."


def intern_unsigniert() -> bool:
    """Gehen Mails nur an Kollegen ohne digitale Signatur hinaus? So ab Werk (policies.gateway_signiert_intern). Mit
    der internen Signatur vom Gateway hängt es an der Zuordnung am Postfach; das weiß erst das Gateway beim Versand."""
    import policies
    return settings_store.get("SIGN_INTERNAL_ONLY_MAIL") is not True and not policies.gateway_baut("intern")


def signieren_intern_satz() -> str:
    """Satz für jede Stelle, die einem Mitarbeiter „alle Mails signieren“ erklärt."""
    return "Mails nur an Kollegen gehen ohne digitale Signatur." if intern_unsigniert() else ""


def ohne_zertifikat_satz() -> str:
    """Was mit einer verschlüsselten Mail geschieht, wenn der Empfänger kein Zertifikat hat. Hängt am E-Mail-Portal."""
    if portal_aktiv():
        return "Hat er kein S/MIME-Zertifikat, bekommt er stattdessen einen Link und einen Code."
    return "Liegt für ihn kein S/MIME-Zertifikat vor, wird sie nicht zugestellt, und du bekommst eine Nachricht."


def aktiv() -> bool:
    return settings_store.get(SCHALTER) is True


def portal_aktiv() -> bool:
    """Standardmäßig verschlüsseln setzt das Gateway-Portal voraus."""
    return settings_store.get("SECURE_PORTAL_ENABLED") is True


def betreiber() -> dict:
    """Standardwerte und Änderungsrechte, wie der Betreiber sie eingestellt hat."""
    optionen = {name: {"standard": settings_store.get(std) is not False,
                       "aenderbar": settings_store.get(aend) is not False}
                for name, (std, aend) in OPTIONEN.items()}
    for name, std in NUTZER_STANDARD.items():
        optionen[name] = {"standard": std, "aenderbar": portal_aktiv() if name == "verschluesseln" else True}
    return {"aktiv": aktiv(), "optionen": optionen}


def _schluessel(adresse: str) -> str:
    return (adresse or "").strip().lower()[:254]


def abweichungen(adresse: str) -> dict[str, bool]:
    a = _schluessel(adresse)
    if not a:
        return {}
    with _verbinden() as con:
        return {o: bool(w) for o, w in
                con.execute("SELECT option, wert FROM optionen WHERE postfach=?", (a,))}


def wirksam(adresse: str, eigene: dict[str, bool] | None = None) -> dict[str, bool]:
    """Wirksamer Wert je Option: Abweichung des Nutzers, wenn die Option änderbar ist, sonst Standard.
    Ist der Hauptschalter aus, gilt das heutige Verhalten: signieren an, Zertifikatshinweis aus,
    Art-Hinweise an, nicht standardmäßig verschlüsseln."""
    if not aktiv():
        return {"signieren": True, "zertifikatshinweis": False, "hinweis_art": True, "hinweis_ohne": True,
                "verschluesseln": False}
    b = betreiber()["optionen"]
    eigene = abweichungen(adresse) if eigene is None else eigene
    aus = {name: (eigene[name] if name in eigene and b[name]["aenderbar"] else b[name]["standard"])
           for name in ALLE}
    aus["verschluesseln"] = aus["verschluesseln"] and portal_aktiv()
    return aus


def setzen(adresse: str, werte: dict) -> dict[str, bool]:
    """Nutzer-Abweichungen speichern. Nur bekannte, vom Betreiber freigegebene Optionen; ein Wert
    gleich dem Standard löscht die Abweichung. Wirft PermissionError bei gesperrter Option,
    ValueError bei Unbekanntem oder Nicht-Boolschem."""
    global _stand
    a = _schluessel(adresse)
    if not a or "@" not in a:
        raise ValueError("Adresse fehlt")
    b = betreiber()["optionen"]
    for name, wert in werte.items():
        if name not in ALLE:
            raise ValueError(f"Unbekannte Option: {name!r}")
        if not isinstance(wert, bool):
            raise ValueError(f"Option {name!r}: nur an/aus")
        if not b[name]["aenderbar"]:
            raise PermissionError(name)
    jetzt = datetime.now(timezone.utc).isoformat()
    with _verbinden() as con:
        con.execute("BEGIN IMMEDIATE")
        try:
            vorhanden = con.execute("SELECT COUNT(*) FROM optionen WHERE postfach=?", (a,)).fetchone()[0]
            if not vorhanden and con.execute(
                    "SELECT COUNT(DISTINCT postfach) FROM optionen").fetchone()[0] >= MAX_NUTZER:
                con.execute("ROLLBACK")
                log.warning("S/MIME-Optionen: Obergrenze %d Nutzer erreicht, %s nicht gespeichert",
                            MAX_NUTZER, a)
                raise OverflowError("Obergrenze erreicht")
            for name, wert in werte.items():
                if wert == b[name]["standard"]:
                    con.execute("DELETE FROM optionen WHERE postfach=? AND option=?", (a, name))
                else:
                    con.execute(
                        "INSERT INTO optionen (postfach, option, wert, zuletzt) VALUES (?,?,?,?) "
                        "ON CONFLICT (postfach, option) DO UPDATE SET wert=excluded.wert, zuletzt=excluded.zuletzt",
                        (a, name, int(wert), jetzt))
            con.execute("COMMIT")
        except OverflowError:
            raise
        except Exception:
            con.execute("ROLLBACK")
            raise
    _stand += 1
    return wirksam(a)


def stand() -> int:
    return _stand


def kopf_wirkung(kopfwert: str | None, wert_signieren: bool) -> bool:
    """True, wenn die Standardwahl „nicht signieren“ gilt: Standard aus und kein ausdrücklicher
    Wunsch. Der Kopf des Knopfes „Signieren“ (`signieren`) und der Knopf „Verschlüsseln“
    (`verschluesseln`, wird ohnehin signiert) schlagen den Standard; `keine` ist schon abgedeckt."""
    wunsch = (kopfwert or "").strip().lower()
    return (not wert_signieren) and wunsch not in ("signieren", "verschluesseln", "keine")
