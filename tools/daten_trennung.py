"""Programm und Daten trennen: data/, certs/ und templates/ ziehen aus dem git-Ordner in den Nachbarordner
<Ordner>-daten/, im git-Ordner bleiben Verweise auf sie. Läuft auf dem Host als root (update-watcher.sh), nur stdlib.

Warum Verweise statt eines neuen Pfads in docker-compose.yml: Nach „Zurück“ läuft eine ältere Fassung mit ihrer
eigenen Compose-Datei (`./data` usw.) und ihrem eigenen Update-Dienst. Über die Verweise findet auch sie die Daten.

    daten_trennung.py umziehen <ordner>   einmal je Installation; wiederaufnehmbar, nie doppelt
    daten_trennung.py pruefen <ordner>    nur die Vorprüfung des Umzugs (blockiert → nichts anhalten, nichts verschieben)
    daten_trennung.py verweise <ordner>   nach jedem Auschecken: Verweise prüfen und, wo gefahrlos, herstellen
    daten_trennung.py stand <ordner>      nur lesen: Zustand als JSON

Jeder Aufruf gibt zuerst den Satz fürs Protokoll aus, dann die Hinweise, als letzte Zeile JSON: {"zustand": getrennt|offen|blockiert, "text": …, "daten": …, "hinweise": […]}.
Exit 0 = getrennt (oder vor dem Umzug unverändert in Ordnung), 2 = blockiert (kein `up`, Aufgabe in der Oberfläche).

Reihenfolge beim Umzug (gemessen, git 2.56): ERST sparse-checkout setzen und `read-tree -mu HEAD` (nimmt
templates/.gitkeep aus dem Arbeitsbaum, auch unter einem älteren Update-Dienst nach „Zurück“), DANN den Ordner
verschieben und den Verweis anlegen. Andersherum meldet jedes `reset --hard` „not uptodate; will not remove“.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ORDNER = ("data", "certs", "templates")
SPARSE_KENNUNG = "# EXO Signature Gateway: templates/.gitkeep nicht auschecken (Daten liegen in <Ordner>-daten)"
SPARSE_INHALT = f"{SPARSE_KENNUNG}\n/*\n!/templates/.gitkeep\n"
# Was in einem echten Ordner im git-Ordner stehen darf, ohne dass er als „mit Inhalt“ gilt
PLATZHALTER = {".gitkeep"}


def daten_von(repo: Path) -> Path:
    return repo.parent / f"{repo.name}-daten"


def _git(repo: Path, *a: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True)


def _nur_platzhalter(p: Path) -> bool:
    return p.is_dir() and not p.is_symlink() and all(e.name in PLATZHALTER for e in p.iterdir())


def _verweis_ziel(repo: Path, name: str) -> str:
    return f"../{daten_von(repo).name}/{name}"


def _verweis_ok(repo: Path, name: str) -> bool:
    p = repo / name
    return p.is_symlink() and os.readlink(p) == _verweis_ziel(repo, name) and (daten_von(repo) / name).is_dir()


def _verweis_anlegen(repo: Path, name: str) -> None:
    p = repo / name
    tmp = repo / f".{name}.verweis-neu"
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    os.symlink(_verweis_ziel(repo, name), tmp)
    os.replace(tmp, p)                      # ersetzt nur einen Verweis oder nichts; Ordner werden vorher geprüft
    try:
        st = os.stat(repo)
        os.lchown(p, st.st_uid, st.st_gid)
    except OSError:
        pass


def sparse_setzen(repo: Path) -> str:
    """→ Hinweis ('' = gesetzt oder schon unseres). Ein sparse-checkout des Betreibers wird nicht ergänzt: Im cone-Modus
    machte ein angehängtes Muster daraus Muster-Abgleich, und nach `reset --hard` fehlte app/ (gemessen)."""
    datei = repo / ".git" / "info" / "sparse-checkout"
    an = _git(repo, "config", "--get", "core.sparseCheckout").stdout.strip().lower() == "true"
    if an:
        if datei.is_file() and datei.read_text(encoding="utf-8").startswith(SPARSE_KENNUNG):
            return ""
        return ("In diesem Programmordner ist schon ein eigenes sparse-checkout eingerichtet. Es bleibt unverändert; "
                "templates/.gitkeep kann deshalb nach einem Wechsel auf eine ältere Fassung wieder auftauchen. Die Prüfung "
                "des Update-Dienstes hält den Verweis trotzdem.")
    datei.parent.mkdir(parents=True, exist_ok=True)
    datei.write_text(SPARSE_INHALT, encoding="utf-8")
    r = _git(repo, "config", "core.sparseCheckout", "true")
    if r.returncode:
        raise RuntimeError(f"git config core.sparseCheckout: {r.stderr.strip()}")
    r = _git(repo, "read-tree", "-mu", "HEAD")
    if r.returncode:
        raise RuntimeError(f"git read-tree -mu HEAD: {r.stderr.strip()}")
    return ""


def _geraet(p: Path) -> int:
    """Dateisystem eines Pfads (eigene Funktion, damit Tests ein anderes vorgeben können)."""
    return os.stat(p).st_dev


def stand(repo: Path) -> dict:
    daten = daten_von(repo)
    hinweise: list[str] = []
    if all(_verweis_ok(repo, n) for n in ORDNER):
        return {"zustand": "getrennt", "text": f"Die Daten liegen in {daten}, getrennt vom Programm.", "daten": str(daten),
                "hinweise": hinweise}
    return {"zustand": "offen", "text": "Die Daten liegen noch im Programmordner.", "daten": str(daten), "hinweise": hinweise}


def _blockiert(repo: Path, text: str, hinweise: list[str]) -> dict:
    return {"zustand": "blockiert", "text": text, "daten": str(daten_von(repo)), "hinweise": hinweise}


def umziehen(repo: Path, *, nur_pruefen: bool = False, _nach_verschieben=None) -> dict:
    """Wiederaufnehmbar: Jeder Ordner ist in einem von vier Zuständen, und jeder Lauf bringt ihn einen Schritt weiter.
      Verweis richtig                         → fertig
      echter Ordner, Ziel fehlt               → verschieben (rename), dann Verweis
      fehlt, Ziel vorhanden                   → Lauf brach nach dem Verschieben ab: Verweis anlegen
      echter Ordner UND Ziel vorhanden        → nur wenn der Ordner leer ist (oder nur .gitkeep): entfernen, Verweis;
                                                sonst blockiert — nie wird ein Ordner mit Inhalt überschrieben
    Vor dem ersten Verschieben wird alles geprüft (gleiches Dateisystem, keine Konflikte), damit nie halb umgezogen wird,
    weil der dritte Ordner scheitert."""
    repo = repo.resolve()
    daten = daten_von(repo)
    hinweise: list[str] = []
    if stand(repo)["zustand"] == "getrennt":
        if nur_pruefen:
            return stand(repo)
        h = sparse_setzen(repo)                 # auch nachträglich, falls ein früherer Lauf davor abbrach
        return {**stand(repo), "hinweise": [h] if h else []}
    # Vorprüfung
    if daten.exists() and not daten.is_dir():
        return _blockiert(repo, f"{daten} ist kein Ordner. Es wurde nichts verschoben.", hinweise)
    geraet = _geraet(repo)
    if _geraet(repo.parent) != geraet or (daten.is_dir() and _geraet(daten) != geraet):
        return _blockiert(repo, f"{daten} liegt auf einem anderen Dateisystem als der Programmordner. Verschieben wäre dort "
                                "Kopieren; das macht der Update-Dienst nicht. Es wurde nichts verschoben, das Gateway läuft "
                                "unverändert weiter.", hinweise)
    for n in ORDNER:
        p, z = repo / n, daten / n
        if p.is_symlink() and not _verweis_ok(repo, n):
            return _blockiert(repo, f"{p} ist ein Verweis auf {os.readlink(p)}, nicht auf {z}. Es wurde nichts verschoben.",
                              hinweise)
        if z.is_symlink() or (z.exists() and not z.is_dir()):
            return _blockiert(repo, f"{z} ist kein Ordner. Es wurde nichts verschoben.", hinweise)
        if p.is_dir() and not p.is_symlink() and z.is_dir() and not _nur_platzhalter(p):
            leer_z = not any(z.iterdir())
            if not leer_z:
                return _blockiert(repo, f"{p} und {z} enthalten beide Dateien. Welche gelten, entscheidet ein Mensch; es "
                                        "wurde nichts verschoben.", hinweise)
    if nur_pruefen:
        return {**stand(repo), "hinweise": hinweise}
    # Erst sparse, dann verschieben (siehe Kopf)
    h = sparse_setzen(repo)
    if h:
        hinweise.append(h)
    if not daten.is_dir():
        daten.mkdir(mode=0o755)
        st = os.stat(repo)
        try:
            os.chown(daten, st.st_uid, st.st_gid)
        except OSError:
            pass
    for n in ORDNER:
        p, z = repo / n, daten / n
        if _verweis_ok(repo, n):
            continue
        if p.is_dir() and not p.is_symlink():
            if z.is_dir():
                if _nur_platzhalter(p):
                    for e in p.iterdir():
                        e.unlink()
                    p.rmdir()
                else:                           # Ziel leer (Vorprüfung): das Ziel weicht, der Inhalt zieht um
                    z.rmdir()
                    os.rename(p, z)
            else:
                os.rename(p, z)
            if _nach_verschieben:
                _nach_verschieben(n)            # Tests: Abbruch zwischen Verschieben und Verweis
        elif not z.is_dir():
            # Weder Ordner noch Ziel: noch nie angelegt. Leer anlegen, Besitz wie der Container (appuser 1000).
            z.mkdir(mode=0o700)
            try:
                os.chown(z, 1000, 1000)
            except OSError:
                pass
        _verweis_anlegen(repo, n)
    s = stand(repo)
    if s["zustand"] != "getrennt":
        return _blockiert(repo, "Nach dem Umzug stimmen die Verweise nicht. " + s["text"], hinweise)
    return {**s, "hinweise": hinweise}


def verweise(repo: Path) -> dict:
    """Nach jedem Auschecken. Vor dem Umzug (kein <Ordner>-daten) unverändert in Ordnung. Danach: fehlender Verweis →
    anlegen; echter Ordner nur mit .gitkeep (git hat den Verweis ersetzt) → entfernen, Verweis; echter Ordner mit
    anderem Inhalt → blockiert, nichts anfassen."""
    repo = repo.resolve()
    daten = daten_von(repo)
    if not daten.is_dir():
        return {**stand(repo), "hinweise": []}
    hinweise: list[str] = []
    for n in ORDNER:
        p, z = repo / n, daten / n
        if _verweis_ok(repo, n):
            continue
        if not z.is_dir():
            return _blockiert(repo, f"{z} fehlt. Ohne diesen Ordner startet das Gateway nicht.", hinweise)
        if p.is_symlink():
            return _blockiert(repo, f"{p} zeigt auf {os.readlink(p)}, nicht auf {z}.", hinweise)
        if p.is_dir():
            if not _nur_platzhalter(p):
                return _blockiert(repo, f"{p} ist ein Ordner mit Dateien, die Daten liegen aber in {z}. Es wurde nichts "
                                        "geändert und nichts gestartet; prüfe, woher die Dateien kommen.", hinweise)
            for e in p.iterdir():
                e.unlink()
            p.rmdir()
            hinweise.append(f"{p} war wieder ein leerer Ordner und ist jetzt wieder ein Verweis.")
        elif p.exists():
            return _blockiert(repo, f"{p} ist eine Datei, kein Verweis.", hinweise)
        _verweis_anlegen(repo, n)
    return {**stand(repo), "hinweise": hinweise}


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[1] not in ("umziehen", "pruefen", "verweise", "stand"):
        print(__doc__)
        return 1
    repo = Path(argv[2])
    try:
        ergebnis = {"umziehen": umziehen, "verweise": verweise, "stand": stand,
                    "pruefen": lambda r: umziehen(r, nur_pruefen=True)}[argv[1]](repo)
    except (OSError, RuntimeError) as exc:
        ergebnis = _blockiert(repo, f"Abgebrochen: {exc}", [])
    print(ergebnis["text"])                     # erste Zeile: Satz fürs Protokoll
    for h in ergebnis["hinweise"]:
        print(h)
    print(json.dumps(ergebnis, ensure_ascii=False))
    return 2 if ergebnis["zustand"] == "blockiert" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
