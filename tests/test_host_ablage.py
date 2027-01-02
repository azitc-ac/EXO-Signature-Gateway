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


def _auftrag(tmp_path, inhalt):
    text = SKRIPT_PFAD.read_text(encoding="utf-8")
    funktion = text[text.index("auftrag_lesen() {"):text.index("\n}\n", text.index("auftrag_lesen() {")) + 3]
    datei = tmp_path / ".update-trigger"
    datei.write_text(inhalt)
    return subprocess.run(["bash", "-c", funktion + '\nauftrag_lesen "$1"', "x", str(datei)], capture_output=True, text=True, timeout=30)


def test_gueltiger_auftrag(tmp_path):
    assert _auftrag(tmp_path, '{"channel": "release", "target_version": "1.17.0"}').stdout == "release nein nein auto 1.17.0\n"
    assert _auftrag(tmp_path, '{"channel": "main"}').stdout.strip() == "main nein nein auto"
    assert _auftrag(tmp_path, '{"channel": "nightly", "target_version": null}').stdout.strip() == "nightly nein nein auto"


def test_unlesbarer_auftrag_waehlt_keinen_kanal(tmp_path):
    """Ein beschädigter Auftrag darf nicht auf main ausweichen: Der Kanal Stabil bekäme sonst den Entwicklungsstand."""
    for inhalt in ("", "{", "{channel:release}", "[]", "{}", '{"channel": "x"}', '{"channel": ["main"]}',
                   '{"channel": "release", "target_version": "1.0\\" ,"}', '{"channel": "release", "target_version": 7}'):
        r = _auftrag(tmp_path, inhalt)
        assert r.returncode != 0 and not r.stdout, inhalt
    text = SKRIPT_PFAD.read_text(encoding="utf-8")
    i = text.index('if ! AUFTRAG=$(auftrag_lesen "$TRIGGER")')
    abgelehnt, _, rest = text[i:].partition("    else\n")
    assert 'rm -f "$TRIGGER"' in abgelehnt and "error" in abgelehnt and "update_aus_quelle" not in abgelehnt
    assert "update_aus_quelle" in rest


def test_auftrag_wird_in_einem_schritt_geschrieben(tmp_path, monkeypatch):
    """Der Dienst liest alle fünf Sekunden: Er darf nie eine angefangene Datei unter dem Zielnamen finden."""
    import update_core
    u = update_core.UpdateCore.__new__(update_core.UpdateCore) if hasattr(update_core, "UpdateCore") else update_core.Updater.__new__(update_core.Updater)
    ziel, gesehen = tmp_path / ".update-trigger", []
    echt = Path.write_text
    monkeypatch.setattr(Path, "write_text", lambda p, t, *a, **k: (gesehen.append(p), echt(p, t, *a, **k))[1])
    assert u._write_trigger(ziel, {"channel": "main"})["ok"]
    assert gesehen and ziel not in gesehen and ziel.read_text() == '{"channel": "main"}'
    assert ziel.stat().st_mode & 0o777 == 0o644 and [p.name for p in tmp_path.iterdir()] == [".update-trigger"]
