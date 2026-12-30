"""Keine Version und kein Changelog-Eintrag für Nicht-Ausgeliefertes.

Der Changelog ist für Betreiber, und das „Was ist neu?“ der Oberfläche zeigt
ihn ihnen an. Änderungen an Doku, Tests, Werkzeugen, CI oder Prüfabläufen
gehören in die Commit-Nachricht.

Drei Ebenen:
1. Die Liste `tools/nicht_ausgeliefert.txt` widerspricht dem Dockerfile nicht.
2. Der Hook verhält sich so (in einem Wegwerf-Repository ausgeführt).
3. Die Historie seit Einführung hält sich daran — auch Commits, die am Hook
   vorbei entstanden sind (anderer Rechner, --no-verify).
"""
from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("auslieferung", REPO / "tools" / "auslieferung.py")
al = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(al)

# Letzter Commit vor Einführung der Regel; geprüft wird alles danach.
ANKER = "9927c77"


def _git(*args, cwd=REPO, check=True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=check)


# ── 1. Liste gegen das Image ──────────────────────────────────────────────────

def test_was_das_image_kopiert_gilt_als_ausgeliefert():
    quellen = []
    for zeile in (REPO / "Dockerfile").read_text().splitlines():
        if zeile.startswith(("COPY ", "ADD ")) and "--from" not in zeile:
            quellen += zeile.split()[1:-1]
    assert quellen, "keine COPY-Zeilen gefunden"
    dateien = _git("ls-files").stdout.splitlines()
    for q in quellen:
        if q in ("VERSION", "CHANGELOG.md"):    # die Buchführung selbst
            continue
        betroffen = [d for d in dateien if d == q or d.startswith(q.rstrip("/") + "/")]
        assert betroffen, f"COPY-Quelle {q} nicht im Repository"
        assert al.ausgeliefert(betroffen) == betroffen, \
            f"{q} wird ins Image kopiert, steht aber in tools/nicht_ausgeliefert.txt"


def test_host_und_azure_weg_gelten_als_ausgeliefert():
    for p in ("tools/abbild_holen.sh", "tools/release-schluessel.pem", "update-watcher.sh", "install-update-watcher.sh", "stand-auschecken.sh",
              "docker-compose.yml", "deploy/azure/cloud-init.yaml", "azure-vm-setup.ps1",
              "tools/azure-vorlage.py", "legal/README.md"):
        assert al.ausgeliefert([p]) == [p], p


def test_jedes_muster_trifft_etwas():
    dateien = _git("ls-files").stdout.splitlines()
    weg, doch = al.muster()
    for m in weg + doch:
        assert any(d == m or (m.endswith("/") and d.startswith(m)) for d in dateien), \
            f"Muster {m!r} in tools/nicht_ausgeliefert.txt trifft keine Datei"


def unbekannte_oberste(dateien: list[str], text: str | None = None) -> list[str]:
    """Einträge der obersten Ebene, die die Liste weder so noch so einordnet."""
    weg, doch = al.muster(text)
    ebene = sorted({d.split("/")[0] + ("/" if "/" in d else "") for d in dateien})
    return [e for e in ebene if e not in weg and e not in doch]


def test_jeder_oberste_eintrag_ist_eingeordnet():
    fremd = unbekannte_oberste(_git("ls-files").stdout.splitlines())
    assert not fremd, (f"{fremd} weder als ausgeliefert (!…) noch als nicht ausgeliefert "
                       "in tools/nicht_ausgeliefert.txt eingeordnet")


def test_gegenprobe_neuer_ordner():
    assert unbekannte_oberste(["app/a.py", "neu/x.py"], "!app/\n") == ["neu/"]
    assert unbekannte_oberste(["app/a.py"], "!app/\n") == []


def test_ausnahme_geht_vor():
    text = "tools/\n!tools/x.py\n"
    assert al.ausgeliefert(["tools/a.py", "tools/x.py", "app/b.py"], text) == ["tools/x.py", "app/b.py"]


# ── 2. Der Hook ───────────────────────────────────────────────────────────────

@pytest.fixture
def wegwerf(tmp_path):
    r = tmp_path / "r"
    (r / "tools" / "hooks").mkdir(parents=True)
    for rel in ("tools/hooks/pre-commit", "tools/auslieferung.py", "tools/nicht_ausgeliefert.txt"):
        shutil.copy2(REPO / rel, r / rel)
    (r / "app").mkdir(); (r / "docs").mkdir()
    (r / "app" / "a.py").write_text("x = 1\n")
    (r / "docs" / "d.md").write_text("Doku\n")
    (r / "VERSION").write_text("1.2.3\n")
    (r / "CHANGELOG.md").write_text("# Changelog\n\n## v1.2.3 — alt\n\nText\n")
    _git("init", "-q", cwd=r)
    _git("config", "user.email", "t@example.com", cwd=r)
    _git("config", "user.name", "Test", cwd=r)
    _git("add", "-A", cwd=r)
    _git("commit", "-q", "--no-verify", "-m", "start", cwd=r)
    _git("config", "core.hooksPath", "tools/hooks", cwd=r)
    return r


def _commit(r, dateien: dict) -> subprocess.CompletedProcess:
    for rel, inhalt in dateien.items():
        (r / rel).write_text(inhalt)
        _git("add", rel, cwd=r)
    return _git("commit", "-q", "-m", "t", cwd=r, check=False)


def _changelog_mit(neu: str) -> str:
    return f"# Changelog\n\n{neu}\n\n## v1.2.3 — alt\n\nText\n"


def test_hook_nur_doku_keine_version(wegwerf):
    assert _commit(wegwerf, {"docs/d.md": "neu\n"}).returncode == 0
    assert (wegwerf / "VERSION").read_text().strip() == "1.2.3"


def test_hook_doku_mit_changelog_eintrag_abgelehnt(wegwerf):
    p = _commit(wegwerf, {"docs/d.md": "neu\n", "CHANGELOG.md": _changelog_mit("## v1.2.4 — Doku")})
    assert p.returncode != 0 and "ohne ausgelieferte" in p.stdout + p.stderr


def test_hook_titel_eines_bestehenden_eintrags_umformulieren(wegwerf):
    """Ein bestehender Eintrag darf sprachlich überarbeitet werden — auch sein
    Titel —, ohne als neuer Eintrag zu gelten."""
    p = _commit(wegwerf, {"CHANGELOG.md": "# Changelog\n\n## v1.2.3 — neu gefasst\n\nText\n"})
    assert p.returncode == 0, p.stdout + p.stderr
    assert (wegwerf / "VERSION").read_text().strip() == "1.2.3"


def test_hook_doku_mit_version_abgelehnt(wegwerf):
    p = _commit(wegwerf, {"docs/d.md": "neu\n", "VERSION": "1.2.4\n"})
    assert p.returncode != 0


def test_hook_produkt_zaehlt_hoch(wegwerf):
    p = _commit(wegwerf, {"app/a.py": "x = 2\n", "CHANGELOG.md": _changelog_mit("## v1.2.4 — neu")})
    assert p.returncode == 0, p.stdout + p.stderr
    assert (wegwerf / "VERSION").read_text().strip() == "1.2.4"


def test_hook_zweiter_anlauf_zaehlt_nicht_doppelt(wegwerf):
    """Lehnt ein späterer Hook den Commit ab, bleibt die erhöhte VERSION in Arbeitskopie
    und Index stehen. Der nächste Anlauf darf nicht noch einmal zählen — sonst passt
    der Changelog-Kopf (v1.2.4) nicht mehr zur Version."""
    (wegwerf / "VERSION").write_text("1.2.4\n")
    _git("add", "VERSION", cwd=wegwerf)
    p = _commit(wegwerf, {"app/a.py": "x = 4\n", "CHANGELOG.md": _changelog_mit("## v1.2.4 — neu")})
    assert p.returncode == 0, p.stdout + p.stderr
    assert (wegwerf / "VERSION").read_text().strip() == "1.2.4"
    assert _git("show", "HEAD:VERSION", cwd=wegwerf).stdout.strip() == "1.2.4"


def test_hook_produkt_mit_falschem_kopf_abgelehnt(wegwerf):
    """Der neue Eintrag muss die Nummer tragen, auf die der Hook zählt."""
    p = _commit(wegwerf, {"app/a.py": "x = 5\n", "CHANGELOG.md": _changelog_mit("## v1.2.5 — neu")})
    assert p.returncode != 0 and "v1.2.4" in p.stdout + p.stderr
    assert _git("show", "HEAD:VERSION", cwd=wegwerf).stdout.strip() == "1.2.3"


def test_hook_kopf_angleichen_ohne_neue_version(wegwerf):
    """Läuft der oberste Kopf VERSION davon, darf er ohne ausgelieferte Änderung
    umbenannt werden — Anzahl gleich, danach == VERSION."""
    (wegwerf / "VERSION").write_text("1.2.5\n")
    (wegwerf / "CHANGELOG.md").write_text(_changelog_mit("## v1.2.4 — neu"))
    _git("add", "-A", cwd=wegwerf)
    _git("commit", "-q", "--no-verify", "-m", "auseinander", cwd=wegwerf)
    p = _commit(wegwerf, {"CHANGELOG.md": _changelog_mit("## v1.2.5 — neu")})
    assert p.returncode == 0, p.stdout + p.stderr
    assert (wegwerf / "VERSION").read_text().strip() == "1.2.5"


def test_hook_umbenennen_ohne_angleichung_bleibt_verboten(wegwerf):
    """Umbenennen, das nicht zu VERSION führt, ist ein neuer Eintrag — abgelehnt."""
    p = _commit(wegwerf, {"CHANGELOG.md": "# Changelog\n\n## v1.2.9 — alt\n\nText\n"})
    assert p.returncode != 0


def test_version_gleich_oberster_changelog_kopf():
    """VERSION und oberster Changelog-Kopf laufen nicht auseinander — „Was ist neu?“
    wählt Einträge nach der Nummer im Kopf."""
    import re
    version = (REPO / "VERSION").read_text().strip()
    kopf = re.search(r"^## v([0-9][0-9A-Za-z.-]*)", (REPO / "CHANGELOG.md").read_text("utf-8"), re.M).group(1)
    assert kopf == version, f"VERSION {version}, oberster Changelog-Kopf v{kopf}"


def test_hook_produkt_ohne_changelog_abgelehnt(wegwerf):
    assert _commit(wegwerf, {"app/a.py": "x = 3\n"}).returncode != 0


def test_hook_release_commit_bleibt_moeglich(wegwerf):
    p = _commit(wegwerf, {"VERSION": "1.3.0\n", "CHANGELOG.md": _changelog_mit("## v1.3.0 — Release")})
    assert p.returncode == 0, p.stdout + p.stderr
    assert (wegwerf / "VERSION").read_text().strip() == "1.3.0"


# ── 2b. Reine Kommentaränderung (EXO_OHNE_AUSLIEFERUNG=1) ─────────────────────

def _commit_ohne(r, dateien: dict) -> subprocess.CompletedProcess:
    import os
    for rel, inhalt in dateien.items():
        (r / rel).write_text(inhalt)
        subprocess.run(["git", "add", rel], cwd=r, check=True)
    return subprocess.run(["git", "commit", "-q", "-m", "t"], cwd=r, capture_output=True, text=True,
                          env={**os.environ, "EXO_OHNE_AUSLIEFERUNG": "1"})


def test_hook_nur_kommentar_ohne_version(wegwerf):
    p = _commit_ohne(wegwerf, {"app/a.py": '"""Erklärung."""\n# Hinweis\nx = 1  # eins\n'})
    assert p.returncode == 0, p.stdout + p.stderr
    assert (wegwerf / "VERSION").read_text().strip() == "1.2.3"


def test_hook_code_unter_kommentar_ausweg_abgelehnt(wegwerf):
    p = _commit_ohne(wegwerf, {"app/a.py": "x = 2  # nur ein Kommentar?\n"})
    assert p.returncode != 0 and "mehr als Kommentare" in p.stdout + p.stderr
    assert (wegwerf / "VERSION").read_text().strip() == "1.2.3"


@pytest.mark.parametrize("pfad, alt, neu, nur_kommentar", [
    ("app/a.py", "x = 1\n", '"""Doku."""\nx = 1  # warum\n', True),
    ("app/a.py", "def f():\n    return 1\n", 'def f():\n    """Doku."""\n    return 1\n', True),
    ("app/a.py", "x = 1\n", "x = 2\n", False),
    ("app/a.py", 'x = "a"\n', 'x = "b"\n', False),                       # Literal ist Code
    ("app/t.html", "<p>Hallo</p>\n", "{# Hinweis #}<p>Hallo</p><!-- x -->\n", True),
    ("app/t.html", "<p>Hallo</p>\n", "<p>Hallo Welt</p>\n", False),        # sichtbarer Text = Produkt
    ("app/t.html", "<script>\nlet a = 1;\n</script>\n",
     "<script>\n// warum\nlet a = 1; /* x */\n</script>\n", True),              # Skriptkommentar
    ("app/t.html", "<script>\nlet a = 1;\n</script>\n", "<script>\nlet a = 2;\n</script>\n", False),
    ("app/s.js", "let a = 1;\n", "// warum\nlet a = 1; /* x */\n", True),
    ("app/s.js", "let a = 1;\n", "let a = 2;\n", False),
    ("app/x.json", "{}", "{ }", False),                                     # unbekannter Typ zählt
    ("app/x/LIESMICH.md", "a\n", "b\n", True),                              # Begleitdokument
    ("app/dns_provider/KATALOG_VERSION", "version 1\n", "version 2\n", True),  # Katalog-Metadaten
    ("app/s.ps1", "$a = 1\n", "# warum\n<# Block\nmehr #>\n$a = 1\n", True),
    ("app/s.ps1", "$a = 1\n", "$a = 2\n", False),
    ("app/s.ps1", '$t = @"\n# Zeile\n"@\n', '$t = @"\n# andere Zeile\n"@\n', False),  # Here-String ist Inhalt
    ("app/requirements.lock", "a==1\n", "# warum\na==1\n", True),
    ("app/requirements.lock", "a==1\n", "a==2\n", False),
])
def test_nur_kommentare_erkannt(pfad, alt, neu, nur_kommentar):
    mehr = al.mehr_als_kommentare([pfad], lambda p: alt, lambda p: neu)
    assert (mehr == []) is nur_kommentar, mehr


# ── 2b. Zählung: Betas auf main, x.y.z mit z > 0 nur auf dem Stable-Zweig ─────

@pytest.mark.parametrize("zweig, vorher, nachher", [
    ("tagesstand", "1.17.54", "1.17.55"),                 # Zählung vor der ersten Stable nach neuer Regel
    ("tagesstand", "1.18.0", "1.19.0-beta.1"),
    ("main", "1.18.0", "1.19.0-beta.1"),
    ("tagesstand", "1.19.0-beta.1", "1.19.0-beta.2"),
    ("tagesstand", "1.19.0-beta.9", "1.19.0-beta.10"),
    ("stable-1.18", "1.18.0", "1.18.1"),
    ("stable-1.18", "1.18.1", "1.18.2"),
])
def test_hook_zaehlt_betas_und_patch_stables(wegwerf, zweig, vorher, nachher):
    _git("checkout", "-q", "-B", zweig, cwd=wegwerf)
    alt = f"## v{vorher} — alt\n\nText\n"
    (wegwerf / "VERSION").write_text(vorher + "\n")
    (wegwerf / "CHANGELOG.md").write_text("# Changelog\n\n" + alt)
    _git("commit", "-qam", "stand", "--no-verify", cwd=wegwerf)
    falsch = _commit(wegwerf, {"app/a.py": "x = 2\n", "CHANGELOG.md": f"# Changelog\n\n## v9.9.9 — neu\n\nT\n\n{alt}"})
    assert falsch.returncode != 0 and nachher in falsch.stdout + falsch.stderr
    p = _commit(wegwerf, {"CHANGELOG.md": f"# Changelog\n\n## v{nachher} — neu\n\nT\n\n{alt}"})
    assert p.returncode == 0, p.stdout + p.stderr
    assert (wegwerf / "VERSION").read_text().strip() == nachher


def test_hook_beta_wird_mit_dem_release_commit_zur_stable(wegwerf):
    alt = "## v1.19.0-beta.4 — alt\n\nText\n"
    (wegwerf / "VERSION").write_text("1.19.0-beta.4\n")
    (wegwerf / "CHANGELOG.md").write_text("# Changelog\n\n" + alt)
    _git("commit", "-qam", "stand", "--no-verify", cwd=wegwerf)
    p = _commit(wegwerf, {"docs/d.md": "neu\n", "CHANGELOG.md": f"# Changelog\n\n## v1.19.0-beta.5 — Doku\n\nT\n\n{alt}"})
    assert p.returncode != 0, "eine Beta-Nummer ohne ausgelieferte Änderung muss auffallen"
    p = _commit(wegwerf, {"VERSION": "1.19.0\n", "CHANGELOG.md": f"# Changelog\n\n## v1.19.0 — Stable\n\nT\n\n{alt}"})
    assert p.returncode == 0, p.stdout + p.stderr


@pytest.mark.parametrize("zweig, nummer, geht", [("uebergang-1.17", "1.17.999", True), ("uebergang-1.17", "1.17.998", False),
                                                 ("tagesstand", "1.17.999", False)])
def test_hook_uebergangsfassung_nur_auf_ihrem_zweig(wegwerf, zweig, nummer, geht):
    _git("checkout", "-q", "-B", zweig, cwd=wegwerf)
    alt = (wegwerf / "CHANGELOG.md").read_text(encoding="utf-8").replace("# Changelog\n", "", 1)
    p = _commit(wegwerf, {"VERSION": nummer + "\n", "CHANGELOG.md": f"# Changelog\n\n## v{nummer} — Übergang\n\nT\n{alt}"})
    assert (p.returncode == 0) is geht, p.stdout + p.stderr


def test_hook_lehnt_unlesbare_version_ab(wegwerf):
    (wegwerf / "VERSION").write_text("1.19\n")
    _git("commit", "-qam", "stand", "--no-verify", cwd=wegwerf)
    p = _commit(wegwerf, {"app/a.py": "x = 2\n", "CHANGELOG.md": _changelog_mit("## v1.20 — neu")})
    assert p.returncode != 0 and "erwartet X.Y.Z" in p.stdout + p.stderr


# ── 3. Die Historie ───────────────────────────────────────────────────────────

def _kopf_und_version(sha: str) -> tuple[str, str]:
    """(oberster Changelog-Kopf, VERSION) im Stand von `sha`."""
    cl = _git("show", f"{sha}:CHANGELOG.md", check=False).stdout
    m = re.search(r"^## v([0-9][0-9A-Za-z.-]*)", cl, re.M)
    return (m.group(1) if m else "",
            _git("show", f"{sha}:VERSION", check=False).stdout.strip())


def verstoesse(commits: list[tuple[str, list[str], str]]) -> list[str]:
    """(sha, geänderte Dateien, Changelog-Diff) → Commits, die gegen die Regel verstoßen."""
    aus = []
    for sha, dateien, cl_diff in commits:
        if al.ausgeliefert(dateien):
            continue
        # Neu ist nur eine Versionsnummer, die nicht zugleich entfernt wurde —
        # ein umformulierter Titel eines bestehenden Eintrags zählt nicht.
        plus = set(re.findall(r"^\+## v([0-9][0-9A-Za-z.-]*)", cl_diff, re.M))
        minus = set(re.findall(r"^-## v([0-9][0-9A-Za-z.-]*)", cl_diff, re.M))
        neuer_kopf = bool(plus - minus)
        if "VERSION" in dateien:
            version = _git("show", f"{sha}:VERSION", check=False).stdout.strip() if sha else ""
            if not re.fullmatch(r"\d+\.\d+\.0|1\.17\.999", version):     # Release-Commit oder die Übergangsfassung
                aus.append(f"{sha}: VERSION ohne ausgelieferte Änderung")
                continue
            neuer_kopf = None                     # Release-Commit
        # Reine Angleichung (wie im Hook): nur umbenannt, gleiche Anzahl Köpfe,
        # danach trägt der oberste Kopf die Nummer aus VERSION.
        if neuer_kopf and len(plus) == len(minus) and sha:
            kopf, version = _kopf_und_version(sha)
            if kopf and kopf == version:
                neuer_kopf = False
        if neuer_kopf:
            aus.append(f"{sha}: Changelog-Eintrag ohne ausgelieferte Änderung")
    return aus


def test_historie_seit_einfuehrung():
    if _git("cat-file", "-e", f"{ANKER}^{{commit}}", check=False).returncode:
        pytest.fail(f"Anker {ANKER} fehlt — flacher Klon? (fetch-depth 0 in der CI)")
    commits = []
    for sha in _git("rev-list", f"{ANKER}..HEAD").stdout.split():
        dateien = _git("diff-tree", "--no-commit-id", "--name-only", "-r", sha).stdout.split()
        cl = _git("show", "--format=", "-U0", sha, "--", "CHANGELOG.md").stdout
        commits.append((sha, dateien, cl))
    assert not verstoesse(commits)


def test_historie_kopf_angleichung(monkeypatch):
    """Umbenennen ohne ausgelieferte Änderung ist nur als Angleichung an VERSION erlaubt."""
    import sys
    mod = sys.modules[__name__]
    diff = "-## v1.2.4 — x\n+## v1.2.5 — x"
    monkeypatch.setattr(mod, "_kopf_und_version", lambda sha: ("1.2.5", "1.2.5"))
    assert not verstoesse([("abc", ["CHANGELOG.md"], diff)])
    monkeypatch.setattr(mod, "_kopf_und_version", lambda sha: ("1.2.5", "1.2.6"))
    assert verstoesse([("abc", ["CHANGELOG.md"], diff)])
    monkeypatch.setattr(mod, "_kopf_und_version", lambda sha: ("1.2.5", "1.2.5"))
    assert verstoesse([("abc", ["CHANGELOG.md"], "-## v1.2.4 — x\n+## v1.2.5 — x\n+## v1.2.6 — y")])


def test_gegenprobe_historie():
    assert verstoesse([("", ["docs/x.md", "CHANGELOG.md"], "+## v9.9.9 — Doku")])


def test_historie_umformulierter_titel_ist_kein_neuer_eintrag():
    assert not verstoesse([("", ["CHANGELOG.md"], "-## v1.2.3 — alt\n+## v1.2.3 — neu gefasst")])
    assert verstoesse([("", ["tests/t.py", "VERSION"], "")])
    assert not verstoesse([("", ["docs/x.md"], "")])
    assert not verstoesse([("", ["app/x.py", "CHANGELOG.md", "VERSION"], "+## v9.9.9 — x")])
    # reine Changelog-Korrektur ohne neuen Kopf ist erlaubt
    assert not verstoesse([("", ["CHANGELOG.md"], "-## v1.0.1 — weg")])


# ── 2c. Merge-Commits ─────────────────────────────────────────────────────────
# Ein Merge bringt Fassungen beider Seiten mit. Der Hook darf dort nicht zählen
# (VERSION ist Ergebnis der Auflösung), muss aber weiter prüfen, dass VERSION und
# oberster Changelog-Kopf zusammenpassen und keine Fassung doppelt vorkommt.

def _merge_offen(r):
    """Zwei Zweige, beide mit eigener Fassung 1.2.4 — der Merge steht danach offen
    (Konflikt in VERSION/CHANGELOG.md), noch nicht committet."""
    _git("branch", "-M", "haupt", cwd=r)
    _git("checkout", "-q", "-b", "seite", cwd=r)
    p = _commit(r, {"app/b.py": "y = 1\n", "CHANGELOG.md": _changelog_mit("## v1.2.4 — seite")})
    assert p.returncode == 0, p.stdout + p.stderr
    _git("checkout", "-q", "haupt", cwd=r)
    p = _commit(r, {"app/a.py": "x = 2\n", "CHANGELOG.md": _changelog_mit("## v1.2.4 — haupt")})
    assert p.returncode == 0, p.stdout + p.stderr
    m = _git("merge", "--no-commit", "--no-ff", "seite", cwd=r, check=False)
    assert m.returncode != 0 and (r / ".git" / "MERGE_HEAD").exists(), m.stdout + m.stderr


def _aufloesen(r, version: str, changelog: str) -> subprocess.CompletedProcess:
    (r / "VERSION").write_text(version)
    (r / "CHANGELOG.md").write_text(changelog)
    _git("add", "VERSION", "CHANGELOG.md", cwd=r)
    return _git("commit", "-q", "-m", "merge", cwd=r, check=False)


_AUFGELOEST = ("# Changelog\n\n## v1.2.6 — seite\n\nT\n\n## v1.2.4 — haupt\n\nT\n\n"
               "## v1.2.3 — alt\n\nText\n")


def test_hook_merge_commit_zaehlt_nicht_hoch(wegwerf):
    """Ein aufgelöster Merge mit umnummerierter Fassung (HEAD 1.2.4, Ergebnis 1.2.6)
    geht durch: VERSION ist Ergebnis der Auflösung und wird nicht von HEAD aus
    (→ 1.2.5) neu gezählt."""
    _merge_offen(wegwerf)
    p = _aufloesen(wegwerf, "1.2.6\n", _AUFGELOEST)
    assert p.returncode == 0, p.stdout + p.stderr
    assert _git("show", "HEAD:VERSION", cwd=wegwerf).stdout.strip() == "1.2.6"
    assert len(_git("rev-list", "--parents", "-n1", "HEAD", cwd=wegwerf).stdout.split()) == 3  # Merge


def test_hook_merge_commit_version_muss_zum_kopf_passen(wegwerf):
    _merge_offen(wegwerf)
    p = _aufloesen(wegwerf, "1.2.4\n", _AUFGELOEST)
    assert p.returncode != 0
    assert "VERSION" in p.stdout + p.stderr


def test_hook_merge_commit_doppelte_fassung_abgelehnt(wegwerf):
    """Das eigentliche Risiko eines Merges: zwei Einträge mit derselben Nummer."""
    _merge_offen(wegwerf)
    doppelt = ("# Changelog\n\n## v1.2.4 — seite\n\nT\n\n## v1.2.4 — haupt\n\nT\n\n"
               "## v1.2.3 — alt\n\nText\n")
    p = _aufloesen(wegwerf, "1.2.4\n", doppelt)
    assert p.returncode != 0
    assert "doppelt" in (p.stdout + p.stderr)
