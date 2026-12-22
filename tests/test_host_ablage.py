"""Der Host-Dienst schreibt in data/ nur über ablegen()."""
import subprocess
from pathlib import Path

SKRIPT_PFAD = Path(__file__).resolve().parent.parent / "update-watcher.sh"
ERLAUBT: set[str] = set()


def test_folgt_in_data_keinem_verweis(tmp_path):
    """data/ gehört dem Container, der Dienst läuft als root: Ein Verweis dort darf keine fremde Datei treffen."""
    daten = tmp_path / "data"
    daten.mkdir()
    fremd = tmp_path / "fremd"
    fremd.write_text("wichtig")
    fremd.chmod(0o600)
    ziel = daten / ".update-heartbeat"
    ziel.symlink_to(fremd)
    text = SKRIPT_PFAD.read_text(encoding="utf-8")
    funktion = text[text.index("ablegen() {"):text.index("\n}\n", text.index("ablegen() {")) + 3]
    r = subprocess.run(["bash", "-c", funktion + '\nprintf neu | ablegen "$1"', "x", str(ziel)], capture_output=True, text=True,
                       timeout=30)
    assert r.returncode == 0 and not r.stderr, r.stderr
    assert fremd.read_text() == "wichtig" and fremd.stat().st_mode & 0o777 == 0o600
    assert not ziel.is_symlink() and ziel.read_text() == "neu" and ziel.stat().st_mode & 0o777 == 0o644
    assert [p.name for p in daten.iterdir()] == [".update-heartbeat"], "keine Reste"


def test_kein_schreiben_nach_data_an_ablegen_vorbei():
    """Umleitung, chown, touch, cp oder mv auf eine Datei in data/ folgt Verweisen."""
    import re
    text = SKRIPT_PFAD.read_text(encoding="utf-8")
    namen = set(re.findall(r'^([A-Z_]+)="?\$(?:\{?REPO\}?/data|DATA)/', text, re.M))
    assert namen
    muster = re.compile(r'(?:>\s*|\b(?:chown|chmod|touch|cp|mv|tee)\b[^|;&\n]*)"?\$\{?(?:' + "|".join(namen) + r')\b')
    treffer = [z for z in text.splitlines() if muster.search(z) and not z.lstrip().startswith("#")
               and z.strip() not in ERLAUBT]
    assert not treffer, treffer


def test_inventar_folgt_keinem_verweis(tmp_path, monkeypatch):
    import os_inventar_host as h
    monkeypatch.setattr(h, "inventar", lambda d: {"pakete": {"a": "1"}, "kernel": "6"})
    monkeypatch.setattr(h.secrets, "token_hex", lambda n: "fest")
    fremd = tmp_path / "fremd"
    fremd.write_text("wichtig")
    daten = tmp_path / "data"
    daten.mkdir()
    (daten / ".os-inventar.json").symlink_to(fremd)
    assert h.main(["x", str(daten)]) == 0
    assert fremd.read_text() == "wichtig" and not (daten / ".os-inventar.json").is_symlink()
    (daten / ".os-inventar.json.fest").symlink_to(fremd)              # selbst ein erratener Zwischenname hilft nicht
    try:
        h.main(["x", str(daten)])
    except FileExistsError:
        pass
    assert fremd.read_text() == "wichtig"
