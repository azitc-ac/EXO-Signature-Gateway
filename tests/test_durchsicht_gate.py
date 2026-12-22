"""Durchsicht-Gate (tools/durchsicht_gate.py): der Vergleich mit der Abnahme, ohne Browser.

Gesichert wird, dass das Gate wirklich rot wird: Datei fehlt → rot; eine Seite nach der Abnahme
geändert (Text oder Aussehen) → rot; Rauschen der Schriftglättung → grün. Und dass die CI das
Gate bei jedem Push ruft (ohne den Lauf zu blockieren) und die Seitenliste vollständig ist.
"""
import importlib.util
import re
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("durchsicht_gate", WURZEL / "tools" / "durchsicht_gate.py")
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

ZELLEN = gate.RASTER[0] * gate.RASTER[1]


def _bild(stufe=5, text="abc", hoehe=900):
    return {"H": hoehe, "T": text, "S": gate.signatur_packen(bytes([stufe]) * ZELLEN), "ok": True}


def test_abnahme_roundtrip_und_unveraenderter_stand_ist_gruen():
    inhalt = gate.KOPF + gate.zeile("dashboard-light-breit", 900, "abc", _bild()["S"]) + "\tok\n"
    gelesen = gate.zeilen_lesen(inhalt)
    assert gelesen["dashboard-light-breit"]["ok"] is True
    assert gate.vergleichen({"dashboard-light-breit": _bild()}, gelesen) == []


def test_geaenderter_text_wird_rot():
    alt = {"x": _bild(text="abc")}
    assert any("Text geändert" in m for m in gate.vergleichen({"x": _bild(text="abd")}, alt))


def test_geaendertes_aussehen_wird_rot_rauschen_nicht():
    alt = {"x": _bild(stufe=5)}
    assert any("Aussehen geändert" in m for m in gate.vergleichen({"x": _bild(stufe=12)}, alt))
    leicht = bytearray([5]) * ZELLEN
    for i in range(0, ZELLEN, 7):
        leicht[i] = 6                                   # eine Stufe daneben: Schriftglättung
    n = {"x": {**_bild(), "S": gate.signatur_packen(bytes(leicht))}}
    assert gate.vergleichen(n, alt) == []


def test_andere_hoehe_wird_rot():
    assert any("Höhe" in m for m in gate.vergleichen({"x": _bild(hoehe=1200)}, {"x": _bild(hoehe=900)}))


def test_neues_und_fehlendes_bild_wird_rot():
    assert any("nicht abgenommen" in m for m in gate.vergleichen({"x": _bild(), "y": _bild()}, {"x": _bild()}))
    assert any("nicht mehr gerendert" in m for m in gate.vergleichen({"x": _bild()}, {"x": _bild(), "y": _bild()}))


def test_bild_ohne_ok_zaehlt_nicht_als_abgenommen():
    alt = {"x": {**_bild(), "ok": False}}
    assert any("nicht mit „ok“" in m for m in gate.vergleichen({"x": _bild()}, alt))


def test_ohne_abnahmedatei_ist_rot(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "ABNAHME", tmp_path)
    meldung = gate.pruefen_gegen("9.9.9-test", {"x": _bild()})
    assert meldung and "fehlt" in meldung[0]
    (tmp_path / "9.9.9-test.txt").write_text(gate.KOPF + gate.zeile("x", 900, "abc", _bild()["S"]) + "\tok\n",
                                             encoding="utf-8")
    assert gate.pruefen_gegen("9.9.9-test", {"x": _bild()}) == []          # Gegenprobe: mit Datei grün
    assert gate.pruefen_gegen("9.9.9-test", {"x": _bild(text="neu")}) != []


def test_version_wird_maskiert_adressen_und_daten_nicht():
    m = gate.VERSION_MASKE
    assert m.sub("vX", "Fassung v1.15.95 und v1.16.0-beta.2") == "Fassung vX und vX"
    assert m.sub("vX", "Adresse 10.99.0.21, Datum 2026-12-01") == "Adresse 10.99.0.21, Datum 2026-12-01"


def test_ci_ruft_das_gate_bei_jedem_push_ohne_den_lauf_zu_blockieren():
    wf = (WURZEL / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    job = re.search(r"\n  durchsicht:\n(.*?)(?=\n  [a-z][\w-]*:\n|\Z)", wf, re.S)
    assert job, "ci.yml hat keinen Job „durchsicht“"
    text = job.group(1)
    assert "durchsicht_gate.py rendern" in text and "durchsicht_gate.py vergleichen" in text
    assert "fonts-dejavu" in text, "Die feste Schrift wird nicht installiert"
    assert "LC_ALL" in text and "de_DE" in text, "Die deutsche Umgebung fehlt"
    assert "GITHUB_STEP_SUMMARY" in text, "Die geänderten Bilder stehen nicht in der Job-Zusammenfassung"
    assert "upload-artifact" in text
    assert "continue-on-error: true" in text, "Der Job darf main nicht anhalten"


def test_browser_jobs_laufen_nur_auf_abruf():
    """Browser-Tests und Durchsicht-Bilder starten nur per workflow_dispatch; die übrigen Jobs bei jedem Push."""
    wf = (WURZEL / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "\n  workflow_dispatch:" in wf
    jobs = dict(re.findall(r"\n  ([a-z][\w-]*):\n(    .*?)(?=\n  [a-z][\w-]*:\n|\Z)", wf.split("\njobs:", 1)[1], re.S))
    auf_abruf = {n for n, t in jobs.items()
                 if re.search(r"^    if: github\.event_name == 'workflow_dispatch'$", t, re.M)}
    assert {"tests", "browser", "durchsicht", "build"} <= set(jobs)
    assert auf_abruf == {"browser", "durchsicht"}


def test_ci_laedt_den_zweitlauf_hoch_wenn_er_abweicht():
    """Zeigt der Vergleich zweier Läufe eine Abweichung, liegen beide Bildsätze im Artefakt —
    sonst ist nicht zu sehen, was sich zwischen den Läufen geändert hat."""
    wf = (WURZEL / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    job = re.search(r"\n  durchsicht:\n(.*?)(?=\n  [a-z][\w-]*:\n|\Z)", wf, re.S).group(1)
    schritt = re.search(r"- uses: actions/upload-artifact@v4\n\s+if: failure\(\)\n\s+with:\n"
                        r"\s+name: (\S+)\n\s+path: (\S+)", job)
    assert schritt, "Kein Schritt lädt den Zweitlauf bei Fehlschlag hoch"
    assert schritt.group(2) == "bilder-zweitlauf/", schritt.group(2)
    assert schritt.group(1) != "durchsicht-bilder", "Der Zweitlauf braucht einen eigenen Artefaktnamen"


def test_rendern_traegt_die_feste_schrift_vor_den_skripten_der_seite_ein():
    """Seitenskripte messen beim Laden; die Schrift darf nicht erst nach dem Laden dazukommen."""
    quelle = (WURZEL / "tools" / "durchsicht_gate.py").read_text("utf-8")
    assert "k.add_init_script(STIL_FRUEH)" in quelle
    assert quelle.index("k.add_init_script(STIL_FRUEH)") < quelle.index("s = k.new_page()"), \
        "Das Init-Skript muss vor der ersten Seite des Kontexts stehen"


def test_gate_browser_startet_mit_deutscher_umgebung():
    """Datumsfelder folgen der Umgebung des Browsers: ohne LC_ALL/LANG zeigt jedes „mm/dd/yyyy“."""
    quelle = (WURZEL / "tools" / "durchsicht_gate.py").read_text("utf-8")
    assert '"LC_ALL": "de_DE.UTF-8"' in quelle and '"LANG": "de_DE.UTF-8"' in quelle
    assert 'timezone_id="Europe/Vienna"' in quelle and 'locale="de-DE"' in quelle


def test_laufende_zustaende_und_beide_themen_sind_im_lauf():
    quelle = (WURZEL / "tools" / "durchsicht_gate.py").read_text("utf-8")
    for szene in ("backup-update-laeuft", "backup-update-fehler", "log-suche-laeuft", "log-mit-zeilen"):
        assert f'aufnehmen(s, "{szene}"' in quelle, szene
    assert 'for thema in ("light", "dark")' in quelle
    assert max(len(z) for z in gate.LOG_ZEILEN) > 200


def test_seitenliste_kommt_aus_der_routen_momentaufnahme_und_ist_nicht_leer():
    quelle = (WURZEL / "tools" / "durchsicht_gate.py").read_text("utf-8")
    assert "routes_snapshot.json" in quelle
    assert "Seitenliste ist unvollständig" in quelle


def test_gate_und_beispieldaten_brauchen_kein_pytest():
    """Der CI-Job „durchsicht“ installiert nur die Anwendung und den Browser, nicht die Testwerkzeuge."""
    import ast
    for pfad in (Path(__file__).parent.parent / "tools" / "durchsicht_gate.py", Path(__file__).parent / "beispieldaten.py"):
        for n in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
            namen = [a.name for a in n.names] if isinstance(n, ast.Import) else \
                    [n.module or ""] if isinstance(n, ast.ImportFrom) else []
            assert not any(x.split(".")[0] in ("pytest", "xdist") for x in namen), f"{pfad.name}: import {namen}"


def test_gate_setzt_laufabhaengige_werte_fest_und_wartet_auf_stabilen_text():
    """Systemkacheln der Startseite (Laufzeit, Speicher, Dateigrößen) hängen von Rechner und Lauf ab und
    brauchen feste Antworten. Die Ruhe gilt erst, wenn auch der Text steht."""
    quelle = (Path(__file__).parent.parent / "tools" / "durchsicht_gate.py").read_text(encoding="utf-8")
    assert 'pfad == "/api/system/info"' in quelle and '"uptime_s"' in quelle and '"rss_mb"' in quelle
    assert "document.body.innerText" in quelle.split("def _ruhe")[1].split("# Feste Zeilen")[0]


def _archiv_jobs() -> tuple[str, str]:
    wf = (WURZEL / ".github" / "workflows" / "archiv.yml").read_text(encoding="utf-8")
    teile = {m.group(1): m.group(2) for m in
             re.finditer(r"\n  ([a-z][\w-]*):\n(.*?)(?=\n  [a-z][\w-]*:\n|\Z)", wf[wf.index("\njobs:"):], re.S)}
    return teile.get("durchsicht", ""), teile.get("archiv", "")


def test_stabil_archiv_entsteht_nur_nach_bestandener_durchsicht_des_tags():
    durchsicht, archiv = _archiv_jobs()
    assert durchsicht, "archiv.yml hat keinen Job „durchsicht“"
    assert re.search(r"durchsicht_gate\.py pruefen \"\$\{TAG#v\}\"", durchsicht), \
        "Der Job prüft nicht gegen die Abnahme der Tag-Version"
    assert "refs/tags/" in durchsicht, "Der Job rendert nicht den Stand des Tags"
    assert "continue-on-error" not in durchsicht, "Der Job darf nicht überbrückt werden"
    assert "fonts-dejavu" in durchsicht and "LC_ALL" in durchsicht and "de_DE" in durchsicht
    assert re.search(r"needs:\s*\[?[^\n]*\bdurchsicht\b", archiv), "Das Archiv wartet nicht auf die Durchsicht"


def test_durchsicht_job_gleicht_dem_ci_job_in_umgebung_und_abhaengigkeiten():
    """Die Abnahme entsteht aus dem CI-Lauf; ein anderer Aufbau im Release-Lauf wäre immer abweichend."""
    ci = (WURZEL / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    ci_job = re.search(r"\n  durchsicht:\n(.*?)(?=\n  [a-z][\w-]*:\n|\Z)", ci, re.S).group(1)
    release, _ = _archiv_jobs()
    for zeile in ("python-version: \"3.11\"", "pip install -r app/requirements.lock",
                  "pip install -r tests/requirements-browser.txt", "sudo locale-gen de_DE.UTF-8",
                  "python -m playwright install --with-deps chromium", "LC_ALL: de_DE.UTF-8",
                  "apt-get install -y fonts-dejavu-core fontconfig locales", "runs-on: ubuntu-24.04"):
        assert zeile in ci_job and zeile in release, f"abweichend zwischen CI und Release: {zeile}"


def test_fehlende_oder_abweichende_abnahme_beendet_pruefen_mit_fehler(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "ABNAHME", tmp_path)
    neu = {"a": {"H": 10, "T": "abc", "S": gate.signatur_packen(bytes([5] * 1536))}}
    fehlt = gate.pruefen_gegen("9.9.9", neu)
    assert fehlt and "Keine Abnahme" in fehlt[0]
    (tmp_path / "9.9.9.txt").write_text(
        gate.KOPF + gate.zeile("a", 10, "abc", neu["a"]["S"]) + "\tok\n", encoding="utf-8")
    assert gate.pruefen_gegen("9.9.9", neu) == []
    neu["a"]["T"] = "xyz"
    assert gate.pruefen_gegen("9.9.9", neu), "geänderter Text muss auffallen"
