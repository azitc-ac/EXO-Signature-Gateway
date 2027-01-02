"""Sicherung der Gateway-Daten vor jedem Update, und der Weg zurück ohne laufendes Gateway. Läuft auf dem Host als root
(update-watcher.sh, oder von Hand), nur stdlib.

    vor_update_sicherung.py vorpruefen <ordner>                       Platz und Schreibrecht, bevor etwas anhält
    vor_update_sicherung.py sichern <ordner> <von> <commit> <kanal> [<ziel>]
                                                                      im laufenden Betrieb: Datenbanken über SQLite, stimmig
    vor_update_sicherung.py aufraeumen <ordner>                       HALTEN und FRIST_TAGE, die neueste bleibt immer
    vor_update_sicherung.py liste <ordner>                            nur lesen
    vor_update_sicherung.py zurueckspielen <ordner> <datei> [--ja] [--aus-sicherung <name>[,<name>…]] [--ja-unterwegs]
                                                                      fragt vorher, außer mit --ja. --aus-sicherung nimmt
                                                                      einzelne Einträge (etwa smime) aus der Sicherung statt
                                                                      von heute, für Mails unterwegs und offene Bestellungen
                                                                      nur mit --ja-unterwegs bzw. zweiter Bestätigung
    vor_update_sicherung.py zurueckspielen <ordner> --fortsetzen      nach einem Abbruch mittendrin
    vor_update_sicherung.py zurueckspielen <ordner> --heute           nach einem Abbruch: zurück auf den heutigen Bestand

Jeder Aufruf gibt zuerst den Satz fürs Protokoll aus, als letzte Zeile JSON. Exit 0 = gelungen, 1 = nicht gelungen (der
Satz sagt warum), 2 = Aufruf falsch.

Die Sicherungen liegen in <Ordner>-sicherung/ neben <Ordner>-daten/: außerhalb von git und jedes Mounts, nur root.
Was beim Rückspielen woher kommt, steht in vor_update_zuordnung.txt neben diesem Werkzeug.
"""
from __future__ import annotations

import datetime as _dt
import fcntl
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import zlib
from pathlib import Path

HALTEN = 3                 # so viele Sicherungen bleiben höchstens
FRIST_TAGE = 30            # ältere werden gelöscht, außer der neuesten (auch ohne Update: täglich im Update-Dienst)
RESERVE = 200 * 1024 * 1024
GZIP_STUFE = 1             # schnell; höhere Stufen packen kaum kleiner
ROLLEN = ("data", "certs", "templates")
DATEIEN_IM_ORDNER = (".env", "docker-compose.override.yml")
MUSTER = re.compile(r"^vor-update-(?P<von>[0-9A-Za-z.+-]+)-(?P<zeit>\d{8}-\d{6})\.tar\.gz$")
ZUORDNUNG = Path(__file__).with_name("vor_update_zuordnung.txt")
HERKUNFT = {"sicherung", "heute", "nicht_gesichert", "einstellungen"}
BEGLEIT_ENDUNGEN = ("-wal", "-shm", "-journal")
SQLITE_KOPF = b"SQLite format 3\x00"
DB_VERSUCHE, DB_FRIST_S = 5, 2.0        # je Datenbank; gesperrt → kurz warten und neu, nicht gleich das Update abbrechen
# Aus der Sicherung statt von heute nur mit zweiter Bestätigung: Mails unterwegs und offene Bestellungen.
UNTERWEGS = ("data/held_mails", "data/hub_orders", "data/acme", "data/sammel_festhalten.jsonl", "data/eingang_schutz.json")
GEHEIM_LISTE = "data/geheimnis_namen.json"   # Namen der Geheimnisse; die Anwendung legt sie beim Start ab (main.py)


FEHLER_UNTERPROZESS = (OSError, subprocess.SubprocessError)


class Abbruch(Exception):
    """Satz für den Administrator; nichts wurde geändert, außer der Satz sagt es."""


def ausgabe(satz: str, **daten) -> None:
    print(satz)
    print(json.dumps({"text": satz, **daten}, ensure_ascii=False))


def zuordnung() -> dict[str, tuple[str, str]]:
    erg = {}
    for z in ZUORDNUNG.read_text(encoding="utf-8").splitlines():
        if not z.strip() or z.lstrip().startswith("#"):
            continue
        pfad, herkunft, grund = z.split(None, 2)
        if herkunft not in HERKUNFT:
            raise ValueError(f"unbekannte Herkunft {herkunft!r} für {pfad}")
        erg[pfad.rstrip("/")] = (herkunft, grund)
    return erg


def herkunft_von(rel: str, zu: dict[str, tuple[str, str]]) -> str:
    """Längster passender Eintrag gewinnt (data/mta/log vor data/mta). Nicht Aufgeführtes: heute."""
    teile = rel.split("/")
    for e in BEGLEIT_ENDUNGEN:
        if teile[-1].endswith(e):
            teile[-1] = teile[-1][: -len(e)]
    for n in range(len(teile), 0, -1):
        if "/".join(teile[:n]) in zu:
            return zu["/".join(teile[:n])][0]
    return "heute"


# ── Orte ──────────────────────────────────────────────────────────────────────────────────────────────────────────────

def ablage(repo: Path) -> Path:
    return repo.parent / f"{repo.name}-sicherung"


def rollenpfad(repo: Path, rolle: str) -> Path:
    """Wo die Daten dieser Rolle wirklich liegen: hinter dem Verweis, nach der Trennung in <Ordner>-daten/."""
    return (repo / rolle).resolve()


def _ausgewaehlt(repo: Path, zu) -> list[tuple[Path, str]]:
    """(Quelle, Name im Archiv) aller zu sichernden Dateien, Ordner und Verweise, ohne „nicht_gesichert“."""
    erg: list[tuple[Path, str]] = []
    for rolle in ROLLEN:
        basis = rollenpfad(repo, rolle)
        if not basis.is_dir():
            continue
        erg.append((basis, rolle))
        for wurzel, ordner, dateien in os.walk(basis, followlinks=False):
            rel_w = os.path.relpath(wurzel, basis)
            behalten = []
            for name in sorted(ordner):
                rel = "/".join(p for p in (rolle, rel_w, name) if p != ".")
                p = Path(wurzel) / name
                if herkunft_von(rel, zu) == "nicht_gesichert":
                    continue
                erg.append((p, rel))
                if not p.is_symlink():
                    behalten.append(name)
            ordner[:] = behalten
            for name in sorted(dateien):
                rel = "/".join(p for p in (rolle, rel_w, name) if p != ".")
                if any(name.endswith(e) for e in BEGLEIT_ENDUNGEN):
                    continue                    # steckt in der stimmigen Kopie der Datenbank
                if herkunft_von(rel, zu) != "nicht_gesichert":
                    erg.append((Path(wurzel) / name, rel))
    for name in DATEIEN_IM_ORDNER:
        if (repo / name).is_file():
            erg.append((repo / name, name))
    return erg


def _groesse(auswahl) -> int:
    """Im laufenden Betrieb: Was zwischen Auswahl und Messen verschwindet, zählt nicht."""
    summe = 0
    for p, _ in auswahl:
        try:
            st = p.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(st.st_mode):
            summe += st.st_size
    return summe


def _liste(repo: Path) -> list[Path]:
    """Eigene Sicherungen, neueste zuerst (nach dem Zeitstempel im Namen)."""
    ordner = ablage(repo)
    if not ordner.is_dir():
        return []
    return sorted((p for p in ordner.iterdir() if MUSTER.match(p.name)), key=lambda p: MUSTER.match(p.name)["zeit"], reverse=True)


def _begleit(datei: Path) -> Path:
    return datei.with_name(datei.name[: -len(".tar.gz")] + ".json")


# ── Sichern ───────────────────────────────────────────────────────────────────────────────────────────────────────────

def vorpruefen(repo: Path) -> dict:
    zu = zuordnung()
    if not rollenpfad(repo, "data").is_dir():
        raise Abbruch(f"Die Daten des Gateways sind nicht zu finden ({repo / 'data'}).")
    ordner = ablage(repo)
    try:
        ordner.mkdir(mode=0o700, exist_ok=True)
        os.chmod(ordner, 0o700)
        probe = ordner / f".probe-{os.getpid()}"
        probe.write_bytes(b"x")
        probe.unlink()
    except OSError as exc:
        raise Abbruch(f"In {ordner} lässt sich nicht schreiben ({exc.strerror or exc}).") from None
    bedarf = int(_groesse(_ausgewaehlt(repo, zu)) * 1.1) + RESERVE
    st = os.statvfs(ordner)
    frei = st.f_bavail * st.f_frsize
    if frei < bedarf:
        mb = 1024 * 1024
        raise Abbruch(f"Für die Sicherung vor dem Update fehlen {(bedarf - frei) // mb + 1} MB auf {ordner} "
                      f"(frei {frei // mb} MB, nötig {bedarf // mb} MB).")
    return {"bedarf": bedarf, "frei": frei, "ordner": str(ordner)}


def _ist_sqlite(p: Path) -> bool:
    try:
        with open(p, "rb") as f:
            return f.read(16) == SQLITE_KOPF
    except OSError:
        return False


def _art(p: Path) -> str:
    """datei | ordner | verweis | sonstiges (Socket, FIFO, Gerät) | weg (seit der Auswahl verschwunden)."""
    try:
        m = p.lstat().st_mode
    except FileNotFoundError:
        return "weg"
    if stat.S_ISLNK(m):
        return "verweis"
    if stat.S_ISDIR(m):
        return "ordner"
    if stat.S_ISREG(m):
        return "datei"
    return "sonstiges"


def _nach_aussen(linkname: str) -> bool:
    return linkname.startswith("/") or ".." in Path(linkname).parts


def _eintrag_pruefen(m: tarfile.TarInfo) -> None:
    """Dieselbe Regel beim Prüfen nach dem Sichern und beim Entpacken: Was hier durchfällt, ließe sich nie einspielen.
    Nur Einträge unter den eigenen Rollen, keine absoluten Pfade, kein „..“, nur Dateien, Ordner und Verweise, Verweise
    nur relativ und innerhalb."""
    erlaubt = set(ROLLEN) | set(DATEIEN_IM_ORDNER)
    teile = Path(m.name).parts
    if not teile or teile[0] not in erlaubt or m.name.startswith("/") or ".." in teile:
        raise Abbruch(f"Die Sicherung enthält einen unzulässigen Eintrag: {m.name}")
    if not (m.isfile() or m.isdir() or m.issym()) or m.islnk():
        raise Abbruch(f"Die Sicherung enthält einen unzulässigen Eintrag: {m.name}")
    if m.issym() and _nach_aussen(m.linkname):
        raise Abbruch(f"Die Sicherung enthält einen Verweis nach außen: {m.name} → {m.linkname}")


class _DbKaputt(Exception):
    """SQLite meldet die Datei als beschädigt: roh mitnehmen, nicht das Update verhindern."""


# Eigener Prozess statt fork: Das Werkzeug kann Fäden haben, und ein fork mit Fäden kann im Kind hängen.
_DB_KIND = """
import sqlite3, sys, time
quelle, ziel, versuche, frist = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
grund = "gesperrt"
for _ in range(versuche):
    try:
        q = sqlite3.connect(quelle, timeout=frist, isolation_level=None)
        z = sqlite3.connect(ziel)
        try:
            # Erst die Lesesperre mit Frist holen: backup() selbst wartet bei einer Sperre endlos. Danach hält die
            # Lesetransaktion den Stand fest, und die Kopie läuft in einem Zug durch.
            q.execute("BEGIN")
            q.execute("SELECT count(*) FROM sqlite_master").fetchone()
            q.backup(z)
        finally:
            z.close()
            q.close()
        sys.exit(0)
    except sqlite3.DatabaseError as exc:
        grund = str(exc)
        if "locked" not in grund and "busy" not in grund:
            break
        time.sleep(1)
sys.stderr.write(grund)
sys.exit(1)
"""


def _db_kopieren(quelle: Path, ziel: Path) -> None:
    """Stimmige Kopie einer SQLite-Datenbank im laufenden Betrieb, über die backup-API in EINEM Schritt.

    Im Kindprozess mit den Rechten des Besitzers der Datei, damit keine Begleitdatei root gehört. Ist die Datenbank
    gesperrt, wird nach kurzer Pause neu versucht (DB_VERSUCHE, je DB_FRIST_S); danach Abbruch mit Grund. Meldet SQLite
    die Datei als beschädigt: _DbKaputt. Ist sie inzwischen weg: FileNotFoundError."""
    st = quelle.stat()
    ziel.parent.mkdir(parents=True, exist_ok=True)
    if os.geteuid() == 0:
        os.chown(ziel.parent, st.st_uid, st.st_gid)
    rechte = {"user": st.st_uid, "group": st.st_gid, "extra_groups": []} if os.geteuid() == 0 else {}
    try:
        r = subprocess.run([sys.executable, "-I", "-c", _DB_KIND, str(quelle), str(ziel), str(DB_VERSUCHE), str(DB_FRIST_S)],
                           capture_output=True, text=True, timeout=DB_VERSUCHE * (DB_FRIST_S + 1) + 600, **rechte)
        code, meldung = r.returncode, (r.stderr or r.stdout).strip()[-300:]
    except subprocess.TimeoutExpired:
        code, meldung = 1, "Zeitgrenze"
    if code != 0 or not ziel.is_file():
        if not quelle.exists():
            raise FileNotFoundError(2, "verschwunden", str(quelle))
        if "malformed" in meldung or "not a database" in meldung:
            raise _DbKaputt(meldung)
        raise Abbruch(f"Die Datenbank {quelle.name} ließ sich nicht sichern ({meldung or 'Abbruch'}).")
    os.chmod(ziel, st.st_mode & 0o777)
    os.utime(ziel, (st.st_atime, st.st_mtime))


def sichern(repo: Path, von: str, commit: str, kanal: str, ziel: str = "") -> dict:
    """Im laufenden Betrieb. Verschwindet eine Datei zwischen Auswahl und Packen (zugestellte Mail, Zwischendatei eines
    atomaren Schreibers), wird sie übersprungen und gezählt. Jede Datei wird erst kopiert und dann gepackt, damit eine
    Datei, die während des Packens kürzer wird, das Archiv nicht zerreißt."""
    vorpruefen(repo)
    zu = zuordnung()
    auswahl = _ausgewaehlt(repo, zu)
    ordner = ablage(repo)
    while True:                                  # eine Sicherung je Sekunde: nie eine vorhandene überschreiben
        zeit = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        name = f"vor-update-{von}-{zeit}.tar.gz"
        if not MUSTER.match(name):
            raise Abbruch(f"Die Fassung {von!r} taugt nicht für einen Dateinamen.")
        if not any((ordner / n).exists() for n in (name, name + ".teil")) and not any(
                MUSTER.match(p.name)["zeit"] == zeit for p in _liste(repo)):
            break
        time.sleep(0.2)
    teil = ordner / (name + ".teil")
    # Stapel für die Kopien: in .git/ (root, durchlaufbar), je Besitzer ein Ordner. In <Ordner>-sicherung/ (700 root)
    # käme der Kindprozess mit den Rechten des Besitzers nicht hinein.
    stapel = repo / ".git" / f"vor-update-stapel-{os.getpid()}"
    _stapelreste_raeumen(repo)
    aussen, weg, roh, ausgelassen = [], [], [], []
    gepackt = 0
    alt = os.umask(0o077)
    try:
        shutil.rmtree(stapel, ignore_errors=True)
        stapel.mkdir(mode=0o711)
        with tarfile.open(teil, "w:gz", compresslevel=GZIP_STUFE, format=tarfile.PAX_FORMAT) as tar:
            for nummer, (quelle, arcname) in enumerate(auswahl):
                art = _art(quelle)
                try:
                    if art == "weg":
                        raise FileNotFoundError(2, "verschwunden", str(quelle))
                    if art == "sonstiges":
                        ausgelassen.append(arcname)          # Socket, FIFO: nichts, was sich zurückspielen ließe
                        continue
                    if art == "verweis" and _nach_aussen(os.readlink(quelle)):
                        aussen.append(arcname)               # beim Zurückspielen von heute
                        continue
                    info = tar.gettarinfo(str(quelle), arcname)
                    if art != "datei":
                        tar.addfile(info)
                    else:
                        info.type, info.linkname = tarfile.REGTYPE, ""   # Hardlink: als eigene Datei
                        kopie = stapel / str(info.uid) / str(nummer)      # Nummer statt Pfad: nie zu lang
                        if _ist_sqlite(quelle):
                            try:
                                _db_kopieren(quelle, kopie)
                            except _DbKaputt as exc:
                                roh.append(f"{arcname} ({exc})")
                                shutil.copyfile(quelle, kopie)
                        else:
                            kopie.parent.mkdir(exist_ok=True)
                            shutil.copyfile(quelle, kopie)
                        info.size = kopie.stat().st_size
                        with open(kopie, "rb") as f:
                            tar.addfile(info, f)
                        kopie.unlink()
                    gepackt += 1
                except FileNotFoundError:
                    weg.append(arcname)
        zahl = _pruefen_archiv(teil)
        if zahl != gepackt:
            raise Abbruch(f"Die Sicherung ist unvollständig ({zahl} statt {gepackt} Einträge).")
        summe = _sha256(teil)
        begleit = {"datei": name, "von": von, "commit": commit, "kanal": kanal, "ziel": ziel, "zeit": zeit,
                   "eintraege": zahl, "sha256": summe, "groesse": teil.stat().st_size, "verweise_aussen": aussen,
                   "verschwunden": len(weg), "roh": roh, "ausgelassen": ausgelassen}
        _begleit(ordner / name).write_text(json.dumps(begleit, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(teil, ordner / name)
    except BaseException:
        teil.unlink(missing_ok=True)
        raise
    finally:
        os.umask(alt)
        shutil.rmtree(stapel, ignore_errors=True)
    aufraeumen(repo)
    return begleit


def _lebt(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _stapelreste_raeumen(repo: Path) -> list[str]:
    """Reste früherer Läufe: Kopien einer abgebrochenen Sicherung (.git/vor-update-stapel-<pid>, Geheimnisse im Klartext)
    und ein entpackter Stapel .zurueck-<zeit>, auf den kein unterbrochenes Zurückspielen mehr zeigt. Ein solcher Stapel
    bleibt, solange darin etwas Verschobenes liegt, das am heutigen Ort fehlt."""
    weg = []
    for p in (repo / ".git").glob("vor-update-stapel-*"):
        nr = p.name.rsplit("-", 1)[-1]
        if nr.isdigit() and (int(nr) == os.getpid() or not _lebt(int(nr))):
            shutil.rmtree(p, ignore_errors=True)
            weg.append(p.name)
    try:
        stand = json.loads(_stand_datei(repo).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stand = {}
    offen = stand.get("stapel") if isinstance(stand, dict) and stand.get("phase") not in (None, "fertig") else None
    # Ein Zurückspielen, das gerade seinen Stapel entpackt, hat noch keinen Stand: dann nichts anfassen.
    try:
        fd = os.open(repo / ".git" / SPERRE, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600)
    except OSError:
        return weg
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        return weg
    try:
        weg += _zurueck_reste(repo, offen)
    finally:
        os.close(fd)
    return weg


def _zurueck_reste(repo: Path, offen: str | None) -> list[str]:
    weg = []
    for p in rollenpfad(repo, "data").parent.glob(".zurueck-*"):
        if str(p) == offen or not p.is_dir() or _stapel_rest(p, {}):
            continue
        shutil.rmtree(p, ignore_errors=True)
        weg.append(p.name)
    return weg


def _pruefen_archiv(datei: Path) -> int:
    """Einmal ganz lesen (prüft gzip und tar), jeden Eintrag nach der Regel des Entpackens prüfen und zählen."""
    zahl = 0
    with tarfile.open(datei, "r:gz") as tar:
        for m in tar:
            _eintrag_pruefen(m)
            zahl += 1
            if m.isfile():
                f = tar.extractfile(m)
                while f.read(1 << 20):
                    pass
    return zahl


def _sha256(datei: Path) -> str:
    h = hashlib.sha256()
    with open(datei, "rb") as f:
        for stueck in iter(lambda: f.read(1 << 20), b""):
            h.update(stueck)
    return h.hexdigest()


def aufraeumen(repo: Path, jetzt: float | None = None) -> list[str]:
    """Nur eigene Dateien. Reste abgebrochener Läufe (.teil) gehen immer; die neueste Sicherung bleibt immer."""
    jetzt = time.time() if jetzt is None else jetzt
    ordner = ablage(repo)
    weg = _stapelreste_raeumen(repo) if (repo / ".git").is_dir() else []
    if not ordner.is_dir():
        return weg
    for p in ordner.iterdir():
        if p.name.endswith(".tar.gz.teil") and MUSTER.match(p.name[: -len(".teil")]):
            p.unlink(missing_ok=True)
            weg.append(p.name)
    for i, p in enumerate(_liste(repo)):
        zeit = _dt.datetime.strptime(MUSTER.match(p.name)["zeit"], "%Y%m%d-%H%M%S").timestamp()
        if i == 0:
            continue
        if i >= HALTEN or jetzt - zeit > FRIST_TAGE * 86400:
            p.unlink(missing_ok=True)
            _begleit(p).unlink(missing_ok=True)
            weg.append(p.name)
    return weg


def liste(repo: Path) -> list[dict]:
    erg = []
    for p in _liste(repo):
        try:
            b = json.loads(_begleit(p).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            b = {"datei": p.name}
        erg.append({**b, "pfad": str(p)})
    return erg


# ── Zurückspielen ─────────────────────────────────────────────────────────────────────────────────────────────────────
# Arbeitsstand in <Ordner>-sicherung/zurueck.json. Phasen: vorbereitet (Stapel fertig, nichts Heutiges berührt) →
# umschalten (je Rolle: heute → <pfad>.vor-zurueck-<zeit>, Stapel → <pfad>) → code (Commit, Verweise) → start → fertig.
# Nichts wird gelöscht: Der heutige Bestand bleibt unter .vor-zurueck-<zeit> liegen. Der Stapel liegt neben den Daten
# (gleiches Dateisystem, sonst scheiterte das Umbenennen), große Einträge ohne Sicherung werden verschoben, nicht kopiert.

SPERRE = "vor-update.sperre"      # in .git/; der Update-Dienst hält sie während eines Updates (update-watcher.sh)
DIENST_EINHEIT = Path("/etc/systemd/system/exo-gateway-updater.service")


def _stand_datei(repo: Path) -> Path:
    return ablage(repo) / "zurueck.json"


def _stand_schreiben(repo: Path, stand: dict) -> None:
    p = _stand_datei(repo)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(stand, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)


def _sperren(repo: Path) -> int:
    fd = os.open(repo / ".git" / SPERRE, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise Abbruch("Der Update-Dienst spielt gerade ein Update ein. Warte, bis es fertig ist. Es wurde nichts geändert.") from None
    return fd


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    # safe.directory: als root in einem Ordner, der einem anderen gehört, verweigert git sonst je nach HOME die Arbeit.
    return subprocess.run(["git", "-c", f"safe.directory={repo}", "-C", str(repo), *args], capture_output=True, text=True)


_COMPOSE: dict[str, list[str]] = {}


def _compose() -> list[str]:
    """Wie update-watcher.sh: „docker compose“ (v2), sonst docker-compose (v1, etwa Debian 12)."""
    dc = os.environ.get("DOCKER", "docker")
    if dc not in _COMPOSE:
        try:
            v2 = subprocess.run([dc, "compose", "version"], capture_output=True, text=True, timeout=60).returncode == 0
        except FEHLER_UNTERPROZESS:
            v2 = False
        v1 = shutil.which("docker-compose")
        _COMPOSE[dc] = [dc, "compose"] if v2 or not v1 else [v1]
    return _COMPOSE[dc]


def _docker(repo: Path, *args: str) -> subprocess.CompletedProcess:
    """Zeitüberschreitung und fehlendes docker sind ein gescheiterter Aufruf wie jeder andere, kein Absturz."""
    try:
        return subprocess.run([*_compose(), *args], cwd=repo, capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", "docker antwortete nicht binnen 30 Minuten")
    except FEHLER_UNTERPROZESS as exc:
        return subprocess.CompletedProcess(args, 127, "", f"docker nicht aufrufbar: {exc}")


def _anhalten(repo: Path) -> None:
    """Vor jedem Umbenennen: Ein laufender Container hielte den umbenannten Ordner fest (Bind-Mount am Inode)."""
    try:
        r = _docker(repo, "stop")
    except FEHLER_UNTERPROZESS as exc:
        raise Abbruch(f"Das Gateway ließ sich nicht anhalten: {exc}.") from None
    if r.returncode:
        raise Abbruch(f"Das Gateway ließ sich nicht anhalten: {(r.stderr or '').strip()[-300:]}.")


def _abbilder(repo: Path) -> dict[str, str]:
    """Abbild-IDs der laufenden Container, für den Weg zurück auf heute (wie zuruecknehmen() im Update-Dienst)."""
    dc = os.environ.get("DOCKER", "docker")
    erg = {}
    for dienst, name in (("signature-gateway", "exo-signature-gateway:latest"), ("mta", "exo-signature-gateway-mta:latest")):
        cid = (_docker(repo, "ps", "-q", dienst).stdout or "").strip().splitlines()
        if cid:
            try:
                r = subprocess.run([dc, "inspect", "-f", "{{.Image}}", cid[0]], capture_output=True, text=True, timeout=120)
            except FEHLER_UNTERPROZESS:
                continue
            if r.returncode == 0 and r.stdout.strip():
                erg[name] = r.stdout.strip()
    return erg


def _besitz_und_verweise(repo: Path) -> None:
    """Nach git reset als root: Besitz zurückgeben (wie zuruecknehmen() im Update-Dienst), Verweise der Trennung setzen."""
    if (repo / "stand-auschecken.sh").exists():
        subprocess.run(["bash", str(repo / "stand-auschecken.sh"), "besitz"], capture_output=True, text=True)
    trennung = repo / "tools" / "daten_trennung.py"
    if trennung.exists():
        subprocess.run([sys.executable, "-I", str(trennung), "verweise", str(repo)], capture_output=True, text=True)


def _dienst_neustarten() -> str:
    """Der Update-Dienst soll zur Fassung passen, die jetzt im Ordner liegt."""
    befehl = os.environ.get("UPDATE_DIENST_NEUSTART")
    if befehl:
        r = subprocess.run(befehl, shell=True, capture_output=True, text=True)
    elif shutil.which("systemctl") and DIENST_EINHEIT.exists():
        r = subprocess.run(["systemctl", "restart", DIENST_EINHEIT.stem], capture_output=True, text=True)
    else:
        return "kein Update-Dienst gefunden"
    return "neu gestartet" if r.returncode == 0 else "Neustart gescheitert"


def _kopieren(quelle: Path, ziel: Path) -> None:
    if ziel.is_symlink() or ziel.is_file():
        ziel.unlink()
    elif ziel.is_dir():
        shutil.rmtree(ziel)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    if quelle.is_dir() and not quelle.is_symlink():
        shutil.copytree(quelle, ziel, symlinks=True, copy_function=shutil.copy2)
        st = quelle.stat()
        os.chown(ziel, st.st_uid, st.st_gid)
        for w, ds, fs in os.walk(quelle):
            for n in ds + fs:
                q = Path(w) / n
                z = ziel / q.relative_to(quelle)
                s = _lstat(q)
                if s is None or not os.path.lexists(z):
                    continue
                os.chown(z, s.st_uid, s.st_gid, follow_symlinks=False)
    else:
        shutil.copy2(quelle, ziel, follow_symlinks=False)
        s = quelle.lstat()
        os.chown(ziel, s.st_uid, s.st_gid, follow_symlinks=False)


def _uebernahme_plan(repo: Path, zu, aus_sicherung: frozenset[str], aussen: list[str]) -> list[tuple[str, str]]:
    """(Art, Pfad) für alles, was laut Zuordnung von heute kommt. Art: kopieren | verschieben (nicht gesichert, oft groß:
    Protokolle, Mailprotokoll) | einstellungen. Geht Ebene für Ebene: Steht ein Ordner als „heute“, kommt er ganz; steht
    er als „sicherung“, wird darin weiter unterschieden (data/mta/log in data/mta)."""
    plan: list[tuple[str, str]] = []

    def gang(heute: Path, rel: str) -> None:
        try:
            eintraege = sorted(heute.iterdir())
        except FileNotFoundError:
            return
        for p in eintraege:
            r = f"{rel}/{p.name}"
            h = herkunft_von(r, zu)
            if r in aus_sicherung:
                continue                             # ausdrücklich verlangt: bleibt, wie in der Sicherung
            if h == "nicht_gesichert":
                plan.append(("verschieben", r))
            elif h == "heute":
                plan.append(("kopieren", r))
            elif h == "einstellungen":
                plan.append(("einstellungen", r))
            elif p.is_dir() and not p.is_symlink() and any(k.startswith(r + "/") for k in zu):
                gang(p, r)
    for rolle in ROLLEN:
        basis = rollenpfad(repo, rolle)
        if basis.is_dir():
            h = zu.get(rolle, ("",))[0]           # die Rolle selbst: nur, wenn sie ausdrücklich steht, sonst Eintrag für Eintrag
            if h == "sicherung":
                continue
            if h in ("heute", "nicht_gesichert"):
                plan.append(("kopieren", rolle))
            else:
                gang(basis, rolle)
    schon = {r for _, r in plan}
    for r in aussen:                              # Verweise nach außen standen nicht in der Sicherung: von heute
        if r not in schon and _heutiger_pfad(repo, r).is_symlink():
            plan.append(("kopieren", r))
    return plan


def _heutiger_pfad(repo: Path, rel: str) -> Path:
    rolle, _, rest = rel.partition("/")
    return rollenpfad(repo, rolle) / rest if rest else rollenpfad(repo, rolle)


def _lstat(p: Path):
    """lstat im laufenden Betrieb: None, wenn die Datei inzwischen weg ist (zugestellt, ersetzt)."""
    try:
        return p.lstat()
    except FileNotFoundError:
        return None


def _groesse_von(p: Path) -> int:
    st = _lstat(p)
    if st is None or stat.S_ISLNK(st.st_mode):
        return 0
    if stat.S_ISREG(st.st_mode):
        return st.st_size
    return sum(x.st_size for w, _, fs in os.walk(p) for n in fs if (x := _lstat(Path(w) / n)) is not None)


def _namen_der_geheimnisse(repo: Path, stapel: Path) -> set[str]:
    namen: set[str] = set()
    for quelle in (rollenpfad(repo, "data") / Path(GEHEIM_LISTE).name, stapel / GEHEIM_LISTE):
        try:
            namen |= {str(n) for n in json.loads(quelle.read_text(encoding="utf-8"))}
        except (OSError, ValueError, TypeError):
            pass
    return namen


def _vorab_pruefen(repo: Path, stapel: Path, plan) -> None:
    """Alles, was sich vor dem Anhalten prüfen lässt: Danach stünde das Gateway, und nichts wäre umgeschaltet."""
    for art, r in plan:
        if art != "einstellungen":
            continue
        if (stapel / r).is_file():
            if not _namen_der_geheimnisse(repo, stapel):
                raise Abbruch("Welche Einstellungen Geheimnisse sind, ist weder heute noch in der Sicherung vermerkt "
                              f"({Path(GEHEIM_LISTE).name}). Es wurde nichts geändert.")
            for p in (stapel / r, _heutiger_pfad(repo, r)):
                try:
                    json.loads(p.read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    raise Abbruch(f"{r} ist nicht lesbar ({p}: {exc}). Es wurde nichts geändert.") from None
    geraet = stapel.stat().st_dev
    for rolle in ROLLEN:
        ort = rollenpfad(repo, rolle)
        if (ort if ort.exists() else ort.parent).stat().st_dev != geraet:
            raise Abbruch(f"{ort} liegt auf einem anderen Datenträger als {stapel.parent}. Umschalten ginge nur über Kopieren; "
                          "es wurde nichts geändert.")
    bedarf = sum(_groesse_von(_heutiger_pfad(repo, r)) for art, r in plan if art != "verschieben") + RESERVE
    st = os.statvfs(stapel)
    frei = st.f_bavail * st.f_frsize
    if frei < bedarf:
        mb = 1024 * 1024
        raise Abbruch(f"Zum Zurückspielen fehlen {(bedarf - frei) // mb + 1} MB auf {stapel.parent} (frei {frei // mb} MB, "
                      f"nötig {bedarf // mb} MB). Es wurde nichts geändert.")


def _uebernehmen(repo: Path, stapel: Path, plan, stand: dict) -> list[str]:
    """Nach dem Anhalten: den Plan ausführen. Was verschoben wird, steht VORHER im Stand, damit ein Abbruch es zurücklegt."""
    # Vereinigt: Nach einem Abbruch mit --fortsetzen fehlt schon Verschobenes im neuen Plan, es liegt im Stapel.
    stand["verschoben"] = sorted(set(stand.get("verschoben", [])) | {r for art, r in plan if art == "verschieben"})
    _stand_schreiben(repo, stand)
    uebernommen = []
    for art, r in plan:
        p = _heutiger_pfad(repo, r)
        if not os.path.lexists(p):
            continue
        if art == "verschieben":
            ziel = stapel / r
            if ziel.is_dir() and not ziel.is_symlink():
                shutil.rmtree(ziel)
            elif os.path.lexists(ziel):
                ziel.unlink()
            ziel.parent.mkdir(parents=True, exist_ok=True)
            os.rename(p, ziel)
            uebernommen.append(r)
        elif art == "kopieren":
            _kopieren(p, stapel / r)
            uebernommen.append(r)
        else:
            _einstellungen(p, stapel / r, stapel, rollenpfad(repo, "data") / Path(GEHEIM_LISTE).name)
            uebernommen.append(r + " (Geheimnisse)")
    return uebernommen


def _einheit(p: Path) -> list[Path]:
    """Eine Datenbank und ihre Begleitdateien (-wal, -shm, -journal) sind eine Einheit. Begleitdateien zuerst, die Datei
    selbst zuletzt: Solange sie an der Quelle liegt, ist ein Schritt nicht fertig."""
    return [p.with_name(p.name + e) for e in BEGLEIT_ENDUNGEN] + [p]


def _da(p: Path) -> bool:
    return any(os.path.lexists(x) for x in _einheit(p))


def _bewegen(quelle: Path, ziel: Path) -> None:
    """Die Einheit an quelle nach ziel, was fehlt, fehlt. Wiederholbar: Schon Bewegtes liegt nicht mehr an der Quelle."""
    for q in _einheit(quelle):
        if os.path.lexists(q):
            z = ziel.with_name(ziel.name + q.name[len(quelle.name):])
            z.parent.mkdir(parents=True, exist_ok=True)
            os.rename(q, z)


def _stapel_rest(stapel: Path, stand: dict) -> list[str]:
    """Was im Stapel liegt und nicht aus der Sicherung stammen kann (nicht_gesichert, verschoben): davon gibt es keine
    andere Fassung."""
    namen = {k for k, (h, _) in zuordnung().items() if h == "nicht_gesichert"} | set(stand.get("verschoben", []))
    return sorted(k for k in namen if _da(stapel / k))


def _stapel_weg(repo: Path, stand: dict, stapel: Path) -> bool:
    """Den Stapel löschen, aber nie, solange darin etwas liegt, das nicht aus der Sicherung stammen kann: auch dann
    nicht, wenn am heutigen Ort etwas mit demselben Namen liegt (ein neu gestartetes Gateway legt ein leeres
    Mailprotokoll an). False: Stapel bleibt, stand["stapel_rest"] nennt den Inhalt."""
    rest = _stapel_rest(stapel, stand)
    if rest:
        stand["stapel_rest"] = [f"{k} (heute liegt auch eines)" if _da(_heutiger_pfad(repo, k)) else k for k in rest]
        return False
    shutil.rmtree(stapel, ignore_errors=True)
    return True


def _verschobenes_zuruecklegen(repo: Path, stand: dict, stapel: Path, abgebrochen: dict[str, Path] | None = None) -> None:
    """Verschobene Einträge (Protokolle, Mailprotokoll) an ihren heutigen Ort zurück: aus dem Stapel (vor dem Umschalten)
    oder aus der abgebrochenen Rolle (danach, dort ohne den Rollennamen). Datenbanken samt Begleitdateien."""
    for r in stand.get("verschoben", []):
        ziel = _heutiger_pfad(repo, r)
        if os.path.lexists(ziel):
            continue
        rolle, _, rest = r.partition("/")
        for quelle in (stapel / r, (abgebrochen or {}).get(rolle, stapel / "-") / rest):
            if os.path.lexists(quelle):
                _bewegen(quelle, ziel)
                break


def _einstellungen(heute: Path, gesichert: Path, stapel: Path, namen_heute: Path) -> None:
    """settings.json aus der Sicherung, die Geheimnisse von heute. Welche das sind, sagen die Namenslisten der heutigen
    UND der gesicherten Fassung (vereinigt: Was in einer der beiden geheim ist, kommt von heute). Ohne beide Listen wird
    nicht zusammengeführt. Fehlt eine der beiden settings.json, gilt die andere."""
    if not gesichert.is_file():
        _kopieren(heute, gesichert)
        return
    namen: set[str] = set()
    for quelle in (namen_heute, stapel / GEHEIM_LISTE):
        try:
            namen |= {str(n) for n in json.loads(quelle.read_text(encoding="utf-8"))}
        except (OSError, ValueError, TypeError):
            pass
    if not namen:
        raise Abbruch("Welche Einstellungen Geheimnisse sind, ist weder heute noch in der Sicherung vermerkt "
                      f"({Path(GEHEIM_LISTE).name}). Es wurde nichts zusammengeführt.")
    try:
        alt = json.loads(gesichert.read_text(encoding="utf-8"))
        neu = json.loads(heute.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Abbruch(f"Die Einstellungen lassen sich nicht zusammenführen ({exc}).") from None
    for k in namen:
        if k in neu:
            alt[k] = neu[k]              # erneuert oder seither dazugekommen: gilt draußen
        else:
            alt.pop(k, None)             # seither gelöscht: kommt nicht wieder
    st = gesichert.stat()
    tmp = gesichert.with_suffix(".zusammen")
    tmp.write_text(json.dumps(alt, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.chown(tmp, st.st_uid, st.st_gid)
    os.replace(tmp, gesichert)


def _veraendert_seit(repo: Path, stapel: Path, zu, zeit: str) -> list[str]:
    """Was beim Zurückspielen aus der Sicherung kommt und heute anders ist: Das geht verloren."""
    seit = _dt.datetime.strptime(zeit, "%Y%m%d-%H%M%S").timestamp()
    erg = []
    for rolle in ROLLEN:
        basis = rollenpfad(repo, rolle)
        if not basis.is_dir():
            continue
        for w, ds, fs in os.walk(basis):
            for n in fs:
                p = Path(w) / n
                r = f"{rolle}/{p.relative_to(basis)}"
                if herkunft_von(r, zu) in ("sicherung", "einstellungen") and (x := _lstat(p)) and x.st_mtime > seit:
                    erg.append(r)
    return sorted(erg)


def _aus_sicherung_pruefen(namen: list[str], zu, stapel: Path) -> frozenset[str]:
    """--aus-sicherung: nur Einträge, die von heute kämen UND in der Sicherung stehen. Kurzform „smime“ = data/smime."""
    erg = set()
    for n in namen:
        pfad = n if "/" in n or n in ROLLEN else f"data/{n}"
        h = zu.get(pfad, ("heute",))[0]
        if h == "nicht_gesichert":
            raise Abbruch(f"{pfad} steht nicht in der Sicherung, es gilt immer der heutige Stand. Es wurde nichts geändert.")
        if h in ("sicherung", "einstellungen"):
            raise Abbruch(f"{pfad} kommt ohnehin aus der Sicherung. Es wurde nichts geändert.")
        if not (stapel / pfad).exists():
            raise Abbruch(f"{pfad} steht nicht in dieser Sicherung. Es wurde nichts geändert.")
        erg.add(pfad)
    return frozenset(erg)


def _neu_seit(repo: Path, pfad: str, zeit: str) -> list[str]:
    """Was unter pfad heute neuer ist als die Sicherung: Das geht mit --aus-sicherung verloren. Nur Namen."""
    seit = _dt.datetime.strptime(zeit, "%Y%m%d-%H%M%S").timestamp()
    basis = _heutiger_pfad(repo, pfad)
    st = _lstat(basis)
    if st is None:
        return []
    if not stat.S_ISDIR(st.st_mode):
        return [pfad] if st.st_mtime > seit else []
    return sorted(f"{pfad}/{Path(w, n).relative_to(basis)}" for w, _, fs in os.walk(basis) for n in fs
                  if (x := _lstat(Path(w, n))) is not None and x.st_mtime > seit)


def zurueckspielen(repo: Path, datei: Path | None, ja: bool, fortsetzen: bool, heute: bool,
                   frage=input, aus_sicherung: list[str] | None = None, ja_unterwegs: bool = False) -> dict:
    sperre = _sperren(repo)
    try:
        return _zurueckspielen(repo, datei, ja, fortsetzen, heute, frage, aus_sicherung, ja_unterwegs)
    finally:
        os.close(sperre)


def _zurueckspielen(repo: Path, datei: Path | None, ja: bool, fortsetzen: bool, heute: bool,
                    frage, aus_sicherung: list[str] | None, ja_unterwegs: bool) -> dict:
    zu = zuordnung()
    sd = _stand_datei(repo)
    stand = json.loads(sd.read_text(encoding="utf-8")) if sd.exists() else None
    if heute:
        return _auf_heute(repo, stand)
    if stand and stand.get("phase") == "heute":
        raise Abbruch("Der Weg zurück auf heute ist unterbrochen. Setze ihn mit --heute fort.")
    if stand and stand.get("phase") != "fertig" and not fortsetzen:
        raise Abbruch("Ein Zurückspielen ist unterbrochen. Setze es mit --fortsetzen fort oder gehe mit --heute auf den "
                      "heutigen Bestand zurück.")
    if fortsetzen:
        if not stand or stand.get("phase") == "fertig":
            raise Abbruch("Es gibt kein unterbrochenes Zurückspielen.")
        return _weiter(repo, stand, zu)
    if datei is None:
        raise Abbruch("Welche Sicherung? Die Liste zeigt: vor_update_sicherung.py liste <ordner>")
    datei = datei if datei.is_absolute() else ablage(repo) / datei
    try:
        b = json.loads(_begleit(datei).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Abbruch(f"Zu {datei.name} fehlt die Begleitdatei oder sie ist nicht lesbar.") from None
    if not datei.is_file() or _sha256(datei) != b.get("sha256"):
        raise Abbruch(f"{datei.name} ist verändert oder unvollständig (Prüfsumme stimmt nicht). Es wurde nichts geändert.")
    if _git(repo, "cat-file", "-e", f"{b['commit']}^{{commit}}").returncode:
        raise Abbruch(f"Den Stand {b['commit'][:8]} von v{b['von']} gibt es in {repo} nicht. Es wurde nichts geändert.")
    zeit = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    stapel = rollenpfad(repo, "data").parent / f".zurueck-{zeit}"
    # Erst den Stapel vollständig bauen, nichts Heutiges berühren.
    alt = os.umask(0o077)
    try:
        stapel.mkdir(mode=0o700)
        with tarfile.open(datei, "r:gz") as tar:
            for m in tar:
                _eintrag_pruefen(m)
                if hasattr(tarfile, "tar_filter"):      # Python ab 3.12 (und nachgezogene 3.11): zusätzlich der Filter
                    tar.extract(m, stapel, numeric_owner=True, set_attrs=True, filter="tar")
                else:
                    tar.extract(m, stapel, numeric_owner=True, set_attrs=True)
        alt_gewaehlt = _aus_sicherung_pruefen(aus_sicherung or [], zu, stapel)
        plan = _uebernahme_plan(repo, zu, alt_gewaehlt, b.get("verweise_aussen", []))
        _vorab_pruefen(repo, stapel, plan)
        verlust = _veraendert_seit(repo, stapel, zu, b["zeit"])
        neu_seit = {p: _neu_seit(repo, p, b["zeit"]) for p in alt_gewaehlt}
    except BaseException:
        shutil.rmtree(stapel, ignore_errors=True)
        raise
    finally:
        os.umask(alt)
    laufend = (repo / "VERSION").read_text(encoding="utf-8").strip() if (repo / "VERSION").exists() else ""
    plan_text = (f"Zurückspielen: von v{laufend or '?'} auf v{b['von']} (Stand {b['commit'][:8]}), Sicherung vom "
                 f"{_dt.datetime.strptime(b['zeit'], '%Y%m%d-%H%M%S'):%d.%m.%Y %H:%M}.\n"
                 "Aus der Sicherung kommen Einstellungen, Vorlagen, Geräte und Sende-Identitäten. Mails unterwegs, Protokolle, "
                 "Zertifikate, Bestellungen, Zustimmungen und Zugänge bleiben auf dem heutigen Stand. "
                 f"{' und '.join(DATEIEN_IM_ORDNER)} in {repo} bleiben, wie sie heute sind.\n"
                 + (f"Seit der Sicherung geändert und danach verloren: {', '.join(verlust[:20])}"
                    + (f" und {len(verlust) - 20} weitere" if len(verlust) > 20 else "") + ".\n" if verlust
                    else "Seit der Sicherung wurde nichts davon geändert.\n")
                 + "".join(f"AUS DER SICHERUNG statt von heute: {p}. Verloren geht, was seither dort dazukam oder sich änderte"
                           + (f": {', '.join(n[:20])}" + (f" und {len(n) - 20} weitere" if len(n) > 20 else "") if n else ": nichts")
                           + ".\n" for p in sorted(alt_gewaehlt) for n in [neu_seit[p]])
                 + "Das Gateway hält dafür an. Der heutige Bestand bleibt daneben liegen.")
    print(plan_text)
    unterwegs = sorted(p for p in alt_gewaehlt if p in UNTERWEGS)
    try:
        if not ja and frage("Zurückspielen? Tippe JA: ").strip() != "JA":
            raise Abbruch("Nicht bestätigt. Es wurde nichts geändert.")
        if unterwegs and not ja_unterwegs and (ja or frage(
                f"{', '.join(unterwegs)} aus der Sicherung: Schon Zugestelltes kann erneut zugestellt werden, seither "
                "Zurückgehaltenes oder Bestelltes fehlt danach. Tippe UNTERWEGS: ").strip() != "UNTERWEGS"):
            raise Abbruch(f"{', '.join(unterwegs)} aus der Sicherung nicht bestätigt"
                          + (" (für Skripte: --ja-unterwegs)" if ja else "") + ". Es wurde nichts geändert.")
    except BaseException:
        shutil.rmtree(stapel, ignore_errors=True)
        raise
    stand = {"phase": "vorbereitet", "zeit": zeit, "stapel": str(stapel), "sicherung": b, "rollen": {},
             "aus_sicherung": sorted(alt_gewaehlt), "heute_commit": _git(repo, "rev-parse", "HEAD").stdout.strip(),
             "heute_abbilder": _abbilder(repo)}
    _stand_schreiben(repo, stand)
    return _weiter(repo, stand, zu)


def _satz(exc: BaseException) -> str:
    """Ein Satz statt eines Tracebacks: Abbruch, Datei-, Archiv- und Unterprozess-Fehler."""
    if isinstance(exc, Abbruch):
        return str(exc)
    if isinstance(exc, subprocess.TimeoutExpired):
        return f"{Path(str(exc.cmd[0] if isinstance(exc.cmd, (list, tuple)) else exc.cmd)).name} antwortete nicht binnen {int(exc.timeout)} s"
    if isinstance(exc, OSError):
        return f"{exc.strerror or exc}" + (f" ({exc.filename})" if exc.filename else "")
    if isinstance(exc, (tarfile.TarError, EOFError, zlib.error)):
        return f"Die Sicherung ist nicht lesbar ({exc or type(exc).__name__})"
    return f"{type(exc).__name__}: {exc}"


def _anhalten_und_uebernehmen(repo: Path, stand: dict, zu) -> None:
    """Phase „vorbereitet“: anhalten, den heutigen Bestand in den Stapel übernehmen. Scheitert etwas, ist nichts
    umgeschaltet: Verschobenes zurück, Stapel weg, Gateway wieder an."""
    stapel = Path(stand["stapel"])
    try:
        _anhalten(repo)
        plan = _uebernahme_plan(repo, zu, frozenset(stand.get("aus_sicherung", [])),
                                stand["sicherung"].get("verweise_aussen", []))
        stand["uebernommen"] = _uebernehmen(repo, stapel, plan, stand)
    except (Abbruch, *FEHLER_UNTERPROZESS) as exc:
        _verschobenes_zuruecklegen(repo, stand, stapel)
        liegt = not _stapel_weg(repo, stand, stapel)
        if liegt:                                   # Stand behalten: Er sagt, wo das Verschobene liegt
            _stand_schreiben(repo, stand)
        else:
            _stand_datei(repo).unlink(missing_ok=True)
        an = _docker(repo, "up", "-d", "--no-build").returncode == 0
        satz = _satz(exc)
        raise Abbruch(f"{satz.rstrip('.')}. Es wurde nichts umgeschaltet; "
                      + ("das Gateway läuft wieder." if an else "das Gateway startete nicht, sieh auf dem Host nach: docker compose logs")
                      + (f" Nicht zurückgelegt und deshalb unter {stapel} liegen geblieben: "
                         + ", ".join(r for r in stand.get("verschoben", []) if os.path.lexists(stapel / r))
                         + ". Setze mit --fortsetzen fort oder gehe mit --heute zurück." if liegt else "")) from None
    stand["phase"] = "umschalten"
    _stand_schreiben(repo, stand)


def _weiter(repo: Path, stand: dict, zu) -> dict:
    stapel = Path(stand["stapel"])
    if stand["phase"] == "vorbereitet":
        _anhalten_und_uebernehmen(repo, stand, zu)
    elif stand["phase"] in ("umschalten", "code"):
        try:
            _anhalten(repo)                      # fortgesetzt: Ein halb gestarteter Container darf nichts festhalten
        except Abbruch as exc:
            raise Abbruch(f"{str(exc).rstrip('.')}. Es wurde nichts weiter geändert; versuche --fortsetzen erneut oder "
                          "gehe mit --heute zurück.") from None
    if stand["phase"] == "umschalten":
        for rolle in ROLLEN:
            neu = stapel / rolle
            ziel = rollenpfad(repo, rolle)
            vorher = ziel.with_name(f"{ziel.name}.vor-zurueck-{stand['zeit']}")
            if stand["rollen"].get(rolle) == "fertig":
                continue
            if not neu.is_dir() and not ziel.exists():
                continue
            if ziel.exists() and not vorher.exists():
                os.rename(ziel, vorher)
            if neu.is_dir() and not ziel.exists():
                os.rename(neu, ziel)
            if not ziel.is_dir() or not any(ziel.iterdir()):
                raise Abbruch(f"{ziel} ist nach dem Umschalten leer. Nichts gestartet. Gehe mit --heute zurück.")
            stand["rollen"][rolle] = "fertig"
            _stand_schreiben(repo, stand)
        if not (rollenpfad(repo, "data") / "settings.json").is_file():
            raise Abbruch("Nach dem Umschalten fehlt data/settings.json. Nichts gestartet. Gehe mit --heute zurück.")
        stand["phase"] = "code"
        _stand_schreiben(repo, stand)
    if stand["phase"] == "code":
        b = stand["sicherung"]
        r = _git(repo, "reset", "--hard", b["commit"])
        if r.returncode:
            raise Abbruch(f"Der Stand {b['commit'][:8]} ließ sich nicht auschecken: {r.stderr.strip()[-300:]}. "
                          "Setze mit --fortsetzen fort oder gehe mit --heute zurück.")
        _besitz_und_verweise(repo)
        stand["phase"] = "start"
        _stand_schreiben(repo, stand)
    if stand["phase"] == "start":
        b = stand["sicherung"]
        holer = repo / "tools" / "abbild_holen.sh"
        kanal = "stable" if b.get("kanal") == "release" else "beta"
        try:
            geholt = holer.exists() and subprocess.run(["bash", str(holer), b["von"], kanal], capture_output=True,
                                                        text=True, timeout=1800).returncode == 0
        except FEHLER_UNTERPROZESS:
            geholt = False
        r = _docker(repo, "up", "-d", "--no-build" if geholt else "--build", "--remove-orphans")
        if r.returncode:
            raise Abbruch(f"Das Gateway v{b['von']} ließ sich nicht starten: {r.stderr.strip()[-300:]}. "
                          "Setze mit --fortsetzen fort oder gehe mit --heute zurück.")
        stand["phase"] = "fertig"
        stand["abbild"] = "fertiges Abbild" if geholt else "auf dem Host gebaut"
        stand["dienst"] = _dienst_neustarten()
        _stand_schreiben(repo, stand)
    _stapel_weg(repo, stand, stapel)
    return stand


def _eintraege_heute(wurzel: Path, rolle: str, zu) -> list[str]:
    """Was unter wurzel (dem abgebrochenen Ordner einer Rolle) laut Zuordnung von heute kommt, auch was erst dort neu
    entstand. Begleitdateien zählen zu ihrer Datenbank."""
    h = zu.get(rolle, ("",))[0]
    if h == "heute":
        return [rolle]
    if h in ("sicherung", "nicht_gesichert", "einstellungen"):
        return []
    erg: list[str] = []

    def gang(ort: Path, rel: str) -> None:
        try:
            namen = sorted({n.name for n in ort.iterdir()})
        except FileNotFoundError:
            return
        gesehen = set()
        for name in namen:
            for e in BEGLEIT_ENDUNGEN:
                if name.endswith(e):
                    name = name[: -len(e)]
            if name in gesehen:
                continue
            gesehen.add(name)
            r_ = f"{rel}/{name}"
            art = herkunft_von(r_, zu)
            p = ort / name
            if art == "heute":
                erg.append(r_)
            elif art == "sicherung" and p.is_dir() and not p.is_symlink() and any(k.startswith(r_ + "/") for k in zu):
                gang(p, r_)
    gang(wurzel, rolle)
    return erg


def _aus_dem_start(repo: Path, stand: dict, abgebrochen: dict[str, Path]) -> list[str]:
    """Phase „start“: Das Gateway der Sicherung lief womöglich schon und hat auf dem, was von heute kommt, weitergearbeitet
    (zurückgehaltene Mails, Portal, Bestellungen, Zertifikate, Nachweise), auch Neues angelegt. Dieser Stand ist jünger.
    Er kommt an den heutigen Ort, der vorige heutige nach <Rolle>.ersetzt-<zeit>. Bestimmt aus dem abgebrochenen Ordner
    und der Zuordnung, nicht aus einer Liste von damals. Je Eintrag zwei Schritte, dazwischen ein Vermerk im Stand:
    „beiseite“ = der heutige liegt unter ersetzt, der jüngere kommt jetzt. Wiederholbar an jeder Stelle."""
    zu = zuordnung()
    tausch = stand.setdefault("tausch", {})
    for rolle, weg in abgebrochen.items():
        basis_alt = rollenpfad(repo, rolle).with_name(f"{rollenpfad(repo, rolle).name}.ersetzt-{stand['zeit']}")
        for eintrag in _eintraege_heute(weg, rolle, zu):
            _, _, rest = eintrag.partition("/")
            jung = weg / rest if rest else weg
            ziel = _heutiger_pfad(repo, eintrag)
            alt = basis_alt / rest if rest else basis_alt
            if not _da(jung):
                continue                               # fertig getauscht, oder dort nichts
            if tausch.get(eintrag) != "beiseite":
                _bewegen(ziel, alt)                    # der heutige Stand beiseite (fehlt er, gab es ihn nicht)
                tausch[eintrag] = "beiseite"
                _stand_schreiben(repo, stand)
            _bewegen(jung, ziel)
            tausch[eintrag] = "fertig"
            _stand_schreiben(repo, stand)
    return sorted(tausch)


def _auf_heute(repo: Path, stand: dict | None) -> dict:
    """Nach einem Abbruch ganz zurück auf heute: Rollen, verschobene Einträge, Programmstand und Abbilder. Eigene Phase
    „heute“, aus der nur --heute weitergeht; jeder Schritt wird aus dem Bestand auf der Platte bestimmt, damit ein
    Abbruch mitten darin mit --heute zu Ende geht."""
    if not stand or stand.get("phase") == "fertig":
        raise Abbruch("Es gibt kein unterbrochenes Zurückspielen.")
    try:
        _anhalten(repo)                                  # vor dem Umbenennen, sonst hielte ein Container den Ordner fest
    except Abbruch as exc:
        raise Abbruch(f"{str(exc).rstrip('.')}. Es wurde nichts umbenannt; versuche --heute erneut, wenn es steht.") from None
    if stand["phase"] != "heute":
        stand["heute_von"] = stand["phase"]              # „start“: das Gateway der Sicherung lief womöglich
        stand["phase"] = "heute"
        _stand_schreiben(repo, stand)
    stapel = Path(stand.get("stapel", ""))
    abgebrochen: dict[str, Path] = {}
    for rolle in ROLLEN:
        ziel = rollenpfad(repo, rolle)
        vorher = ziel.with_name(f"{ziel.name}.vor-zurueck-{stand['zeit']}")
        weg = ziel.with_name(f"{ziel.name}.abgebrochen-{stand['zeit']}")
        if os.path.lexists(vorher):
            if os.path.lexists(ziel):
                if os.path.lexists(weg):
                    raise Abbruch(f"{ziel.name}, {vorher.name} und {weg.name} liegen alle drei vor. Sieh nach, bevor etwas "
                                  "verschoben wird; es wurde nichts weiter geändert.")
                os.rename(ziel, weg)
            os.rename(vorher, ziel)
        if weg.is_dir():
            abgebrochen[rolle] = weg
    # Verschobenes liegt im Stapel (vor dem Umschalten) oder in der abgebrochenen Rolle (danach).
    _verschobenes_zuruecklegen(repo, stand, stapel, abgebrochen)
    stand["aus_dem_start"] = _aus_dem_start(repo, stand, abgebrochen) if stand.get("heute_von") == "start" else []
    code = stand.get("code", "unverändert")
    heute_commit = stand.get("heute_commit", "")
    if heute_commit and _git(repo, "rev-parse", "HEAD").stdout.strip() != heute_commit:
        r = _git(repo, "reset", "--hard", heute_commit)
        code = f"zurück auf {heute_commit[:8]}" if r.returncode == 0 else f"nicht zurück ({r.stderr.strip()[-200:]})"
        _besitz_und_verweise(repo)
    dc = os.environ.get("DOCKER", "docker")
    for name, abbild in stand.get("heute_abbilder", {}).items():
        try:
            subprocess.run([dc, "tag", abbild, name], capture_output=True, text=True, timeout=120)
        except FEHLER_UNTERPROZESS:
            pass
    if stand.get("stapel"):
        _stapel_weg(repo, stand, stapel)
    stand["code"] = code
    _stand_schreiben(repo, stand)
    r = _docker(repo, "up", "-d", "--no-build", "--remove-orphans")
    stand["gestartet"] = r.returncode == 0
    stand["dienst"] = _dienst_neustarten()
    stand["phase"] = "fertig"                  # erst nach dem Start: Bricht es davor ab, startet ein erneutes --heute
    stand["heute"] = True
    _stand_schreiben(repo, stand)
    return stand


# ── Aufruf ────────────────────────────────────────────────────────────────────────────────────────────────────────────

def _was_jetzt(befehl: str, repo: Path) -> str:
    """Nur, wenn ein Zurückspielen wirklich begonnen hat, gibt es etwas fortzusetzen."""
    if befehl == "zurueckspielen":
        try:
            phase = json.loads(_stand_datei(repo).read_text(encoding="utf-8")).get("phase")
        except (OSError, ValueError, AttributeError):
            phase = None
        if phase == "heute":
            return "Setze mit --heute fort."
        if phase not in (None, "fertig"):
            return "Setze mit --fortsetzen fort oder gehe mit --heute zurück."
    return "Es wurde nichts geändert."


_WAS = {"vorpruefen": "Die Prüfung vor der Sicherung", "sichern": "Die Sicherung vor dem Update",
        "aufraeumen": "Das Aufräumen der Sicherungen", "liste": "Die Liste der Sicherungen", "zurueckspielen": "Das Zurückspielen"}


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    befehl, repo = argv[0], Path(argv[1]).resolve()
    try:
        if befehl == "vorpruefen":
            d = vorpruefen(repo)
            ausgabe(f"Platz für die Sicherung vor dem Update: {d['frei'] // 1048576} MB frei, nötig {d['bedarf'] // 1048576} MB.", ok=True, **d)
        elif befehl == "sichern" and len(argv) >= 5:
            b = sichern(repo, argv[2], argv[3], argv[4], argv[5] if len(argv) > 5 else "")
            satz = f"Sicherung vor dem Update: {b['datei']}, {b['groesse'] // 1048576 or '<1'} MB, {b['eintraege']} Einträge, geprüft."
            if b["verschwunden"]:
                satz += f" {b['verschwunden']} Datei(en) verschwanden währenddessen (zugestellt oder ersetzt)."
            if b["roh"]:
                satz += f" WARNUNG: beschädigte Datenbank roh gesichert: {'; '.join(b['roh'])}."
            if b["verweise_aussen"]:
                satz += f" Verweise nach außen nicht gesichert, beim Zurückspielen von heute: {', '.join(b['verweise_aussen'])}."
            ausgabe(satz, ok=True, **b, pfad=str(ablage(repo) / b["datei"]))
        elif befehl == "aufraeumen":
            weg = aufraeumen(repo)
            ausgabe(f"Sicherungen vor dem Update aufgeräumt: {len(weg)} entfernt.", ok=True, entfernt=weg, liste=liste(repo),
                    ordner=str(ablage(repo)), halten=HALTEN, frist_tage=FRIST_TAGE)
        elif befehl == "liste":
            ls = liste(repo)
            ausgabe(f"{len(ls)} Sicherung(en) vor dem Update in {ablage(repo)}.", ok=True, liste=ls, ordner=str(ablage(repo)),
                    halten=HALTEN, frist_tage=FRIST_TAGE)
        elif befehl == "zurueckspielen":
            rest = argv[2:]
            aus = []
            if "--aus-sicherung" in rest:
                i = rest.index("--aus-sicherung")
                if i + 1 >= len(rest) or rest[i + 1].startswith("--"):
                    print(__doc__)
                    return 2
                aus = [n for n in rest.pop(i + 1).split(",") if n]
            datei = next((Path(a) for a in rest if not a.startswith("--")), None)
            s = zurueckspielen(repo, datei, "--ja" in rest, "--fortsetzen" in rest, "--heute" in rest,
                               aus_sicherung=aus, ja_unterwegs="--ja-unterwegs" in rest)
            if s.get("heute"):
                jung = s.get("aus_dem_start") or []
                ausgabe("Zurück auf den heutigen Bestand, Programmstand " + s.get("code", "unverändert") + "."
                        + (f" Das Gateway v{s['sicherung']['von']} lief schon und hat weitergearbeitet: von dort übernommen "
                           f"{', '.join(jung)} (von v{s['sicherung']['von']} geschrieben). Der vorige heutige Stand davon liegt "
                           f"unter *.ersetzt-{s['zeit']}." if jung else "")
                        + (f" Der Stapel {s['stapel']} bleibt liegen, darin ohne andere Fassung: {', '.join(s['stapel_rest'])}."
                           if s.get("stapel_rest") else "")
                        + (" Das Gateway läuft." if s.get("gestartet") else
                           " Das Gateway startete nicht, sieh auf dem Host nach: docker compose logs")
                        + f" Update-Dienst: {s.get('dienst', '?')}.", ok=True, stand=s)
            else:
                ausgabe(f"Zurückgespielt auf v{s['sicherung']['von']} ({s['abbild']}). Der heutige Bestand liegt unter "
                        f"*.vor-zurueck-{s['zeit']}. Update-Dienst: {s.get('dienst', '?')}."
                        + (f" Der Stapel {s['stapel']} bleibt liegen, darin ohne andere Fassung: {', '.join(s['stapel_rest'])}."
                           if s.get("stapel_rest") else ""), ok=True, stand=s)
        else:
            print(__doc__)
            return 2
    except Abbruch as exc:
        ausgabe(str(exc), ok=False)
        return 1
    except (OSError, subprocess.SubprocessError, tarfile.TarError, EOFError, zlib.error, ValueError) as exc:
        ausgabe(f"{_WAS.get(befehl, 'Der Vorgang')} ist gescheitert: {_satz(exc).rstrip('.')}. " + _was_jetzt(befehl, repo), ok=False)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
