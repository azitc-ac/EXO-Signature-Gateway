"""Update von der Webseite: echte Skripte, git und openssl; nachgebaut sind docker und der Webserver (file://)."""
import base64
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from test_offline_paket import FAKE

REPO = Path(__file__).resolve().parent.parent
SKRIPTE = ("update-watcher.sh", "stand-auschecken.sh", "offline-einspielen.sh", "tools/offline_paket.sh", "tools/release_archiv.sh",
           "tools/spiegel_holen.sh", "tools/spiegel_liste.sh")
pytestmark = pytest.mark.skipif(not all(shutil.which(p) for p in ("openssl", "git", "bash", "sha256sum", "timeout")), reason="Werkzeuge fehlen")


@pytest.fixture
def welt(tmp_path):
    """Installation auf 1.1.0. Auf GitHub (Ordner „quelle“) liegen 1.0.0, 1.1.0, 1.2.0 und die Beta 1.3.0-beta.1."""
    quelle, ziel, lage, bin_, web = (tmp_path / n for n in ("quelle", "gateway", "lage", "bin", "web"))
    for d in (quelle / "tools", lage, bin_, web):
        d.mkdir(parents=True)
    priv, pub = tmp_path / "k.pem", quelle / "tools" / "release-schluessel.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", priv], check=True)
    subprocess.run(["openssl", "pkey", "-in", priv, "-pubout", "-out", pub], check=True)
    umg = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.invalid", "HOME": str(tmp_path), "PATH": f"{bin_}:{os.environ['PATH']}", "LAGE": str(lage),
           "HEALTH_FRIST_S": "0", "HEALTH_TAKT_S": "0", "EINMAL": "1", "SPIEGEL_ARCH": "amd64", "SPIEGEL_BASIS": f"file://{web}",
           "GITHUB_FRIST_S": "5", "ABBILD_LOKAL": "ja"}

    def git(*a, in_=quelle):
        return subprocess.run(["git", "-C", str(in_), *a], env=umg, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q", "-b", "main")
    for n in SKRIPTE:
        shutil.copy(REPO / n, quelle / n)
    (quelle / ".gitignore").write_text("data/\n")
    commits = {}
    for fassung in ("1.0.0", "1.1.0", "1.2.0", "1.3.0-beta.1"):
        (quelle / "VERSION").write_text(fassung + "\n")
        git("add", "-A"), git("commit", "-qm", fassung)
        commits[fassung] = git("rev-parse", "HEAD")
        if "beta" not in fassung:
            git("tag", "v" + fassung)
    (bin_ / "docker").write_text(FAKE)
    (bin_ / "docker").chmod(0o755)
    subprocess.run(["git", "clone", "-q", str(quelle), str(ziel)], env=umg, check=True, capture_output=True)
    git("reset", "-q", "--hard", "v1.1.0", in_=ziel), git("tag", "-d", "v1.2.0", in_=ziel)
    (ziel / "data").mkdir()
    for n, inhalt in (("container", "1.1.0\n"), ("tag", "1.1.0\n"), ("krank", "")):
        (lage / n).write_text(inhalt)

    class Welt:
        pass
    w = Welt()
    w.lage, w.ziel, w.web, w.commits, w.git, w.tmp = lage, ziel, web, commits, git, tmp_path

    def anbieten(fassung, ordner=None, schluessel=priv.read_text(), commit=None, liste=lambda t: t):
        """Paket bauen, Liste schreiben und signieren wie beim Befüllen."""
        (lage / "paket_fassung").write_text(fassung + "\n")
        u = {**umg, "RELEASE_SIGNING_KEY": schluessel, "STAND": commits[fassung]}
        subprocess.run(["bash", str(quelle / "tools/offline_paket.sh"), fassung, "amd64", "-", "-", str(web / "pakete")], env=u, check=True, capture_output=True)
        paket = web / "pakete" / f"exo-gateway-offline-{fassung}-amd64.tar"
        ordner = web / (ordner or ("beta" if "beta" in fassung else "stabil"))
        subprocess.run(["bash", str(quelle / "tools/spiegel_liste.sh"), "schreiben", str(ordner), fassung, commit or commits[fassung], "https://x.example", str(paket)],
                       env=u, check=True)
        t = (ordner / "SPIEGEL").read_text()
        zeile = f"paket-amd64 https://x.example/{'beta' if 'beta' in fassung else 'stabil'}/{paket.name} "
        assert zeile in t
        (ordner / "SPIEGEL").write_text(liste(t.replace(zeile, f"paket-amd64 file://{paket} ")))
        subprocess.run(["bash", str(quelle / "tools/spiegel_liste.sh"), "signieren", str(ordner)], env=u, check=True)
        assert subprocess.run(["bash", str(quelle / "tools/spiegel_liste.sh"), "pruefen", str(ordner), str(pub)], capture_output=True).returncode == \
            (0 if schluessel == priv.read_text() else 1)
        return paket
    w.anbieten = anbieten
    w.github_weg = lambda: quelle.rename(tmp_path / "weg")

    def update(kanal="release", **mehr):
        (lage / "aufrufe").write_text("")
        (ziel / "data" / ".update-trigger").write_text(json.dumps({"channel": kanal, **mehr}))
        r = subprocess.run(["bash", str(ziel / "update-watcher.sh")], env=umg, capture_output=True, text=True, timeout=90)
        assert r.returncode == 0, r.stderr
        assert not list((ziel / ".git").glob("spiegel-*")), "der Arbeitsordner blieb liegen"
        return json.loads((ziel / "data" / ".update-status").read_text())
    w.update = update
    w.fassung = lambda: ((ziel / "VERSION").read_text().strip(), (lage / "container").read_text().strip())
    return w


def _abgelehnt(welt, d, satz):
    assert d["state"] == "error" and d["rolled_back"] is False and "Es wurde nichts geändert." in d["log"] and satz in d["log"], d["log"]
    assert welt.fassung() == ("1.1.0", "1.1.0") and "up -d" not in (welt.lage / "aufrufe").read_text()


@pytest.mark.parametrize("kanal, fassung", [("release", "1.2.0"), ("main", "1.3.0-beta.1")])
def test_github_weg_update_kommt_von_der_download_seite(welt, kanal, fassung):
    welt.anbieten(fassung)
    welt.github_weg()
    d = welt.update(kanal)
    assert d["state"] == "success" and d["version_after"] == fassung, d["log"]
    assert welt.fassung() == (fassung, fassung) and welt.git("rev-parse", "HEAD", in_=welt.ziel) == welt.commits[fassung]
    assert d["log"].startswith("GitHub ist nicht erreichbar, das Update kommt von der Webseite.")
    import updater
    assert updater.weg(d["log"]) == "Von der Webseite geladen."
    assert " --build" not in (welt.lage / "aufrufe").read_text(), "das fertige Abbild muss genügen"


def test_github_da_wird_die_download_seite_nicht_gefragt(welt):
    welt.anbieten("1.2.0", liste=lambda t: "kaputt")
    d = welt.update(quelle="auto")
    assert d["state"] == "success" and "Webseite" not in d["log"] and welt.fassung()[0] == "1.2.0"


def test_quelle_github_weicht_nicht_aus_und_quelle_webseite_fragt_github_nicht(welt):
    welt.anbieten("1.2.0")
    d = welt.update(quelle="spiegel")
    assert d["state"] == "success" and "Paket v1.2.0 von der Webseite" in d["log"] and "GitHub" not in d["log"]
    welt.github_weg()
    assert "Webseite" not in welt.update("main", quelle="github")["log"]


def test_veraendertes_paket(welt):
    paket = welt.anbieten("1.2.0")
    inhalt = bytearray(paket.read_bytes())
    inhalt[len(inhalt) // 2] ^= 1
    paket.write_bytes(inhalt)
    welt.github_weg()
    _abgelehnt(welt, welt.update(), "stimmt nicht mit der signierten Liste überein")


def test_veraenderte_liste_und_fremde_signatur(welt, tmp_path):
    welt.anbieten("1.2.0")
    s = welt.web / "stabil/SPIEGEL"
    s.write_text(s.read_text().replace("version 1.2.0", "version 1.2.1"))
    welt.github_weg()
    _abgelehnt(welt, welt.update(), "Die Signatur der Webseite ist ungültig")


def test_fremder_schluessel(welt, tmp_path):
    fremd = tmp_path / "fremd.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", fremd], check=True)
    welt.anbieten("1.2.0", schluessel=fremd.read_text())
    welt.github_weg()
    _abgelehnt(welt, welt.update(), "Die Signatur der Webseite ist ungültig")


def test_aeltere_fassung_mit_gueltiger_signatur(welt):
    welt.anbieten("1.0.0")
    welt.github_weg()
    _abgelehnt(welt, welt.update(), "bietet v1.0.0 an, hier läuft schon v1.1.0")


def test_liste_des_anderen_kanals(welt):
    welt.anbieten("1.3.0-beta.1", ordner="stabil")
    welt.github_weg()
    _abgelehnt(welt, welt.update(), "Die Liste gehört zum Kanal „beta“")


def test_paket_mit_anderem_stand_als_angekuendigt(welt):
    welt.anbieten("1.2.0", commit="0" * 40)
    welt.github_weg()
    _abgelehnt(welt, welt.update(), "enthält einen anderen Stand")


def test_zu_wenig_platz_und_nichts_im_angebot(welt):
    welt.anbieten("1.2.0", liste=lambda t: " ".join(t.rstrip("\n").split(" ")[:-1]) + " 99999999999\n")
    welt.github_weg()
    _abgelehnt(welt, welt.update(), "Zu wenig freier Speicherplatz")
    shutil.rmtree(welt.web / "stabil")
    _abgelehnt(welt, welt.update(), "nicht erreichbar oder bietet in diesem Kanal nichts an")


def test_kranke_fassung_wird_zurueckgenommen(welt):
    welt.anbieten("1.2.0")
    welt.github_weg()
    (welt.lage / "krank").write_text("1.2.0\n")
    d = welt.update()
    assert d["state"] == "error" and d["rolled_back"] is True and welt.fassung() == ("1.1.0", "1.1.0")


def test_unbekannte_quelle_ist_kein_auftrag(welt):
    d = welt.update(quelle="https://boese.example")
    assert d["state"] == "error" and "nicht lesbar" in d["log"] and welt.fassung() == ("1.1.0", "1.1.0")


def test_nur_https_und_feste_adresse_im_skript():
    t = (REPO / "tools/spiegel_holen.sh").read_text(encoding="utf-8")
    assert "https://exogateway.zarenko.net/download" in t and "data/" not in t.replace("nicht in data/", "")


# ── Oberfläche und Auftrag ───────────────────────────────────────────────────

@pytest.fixture
def updater_mit(monkeypatch, tmp_path):
    import settings_store
    import updater
    u = updater._updater
    werte = {"UPDATE_QUELLE": "auto"}
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte.get(k))
    monkeypatch.setattr(u, "trigger", tmp_path / "auftrag")
    monkeypatch.setattr(u, "status_file", tmp_path / "status")
    monkeypatch.setattr(u, "remote_version_file", tmp_path / "fern")
    netz = {"github": None, "webseite": "version 1.20.0\nkanal stable\ncommit " + "a" * 40 + "\n", "speicher": None, "sig": None}
    gefragt = []
    k = Ed25519PrivateKey.generate()
    pub = tmp_path / "pub.pem"
    pub.write_bytes(k.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    monkeypatch.setattr(updater, "SCHLUESSEL", pub)

    def holen(url, timeout=10, accept=None):
        wo = "webseite" if "exogateway.zarenko.net" in url else "speicher" if "speicher.example" in url else "github"
        gefragt.append(wo)
        if url.endswith("SPIEGEL.sig"):
            return netz["sig"] or base64.b64encode(k.sign(netz["webseite"].encode())).decode() + "\n"
        if netz[wo] is None:
            import urllib.error
            raise urllib.error.URLError("weg")
        return netz[wo]
    monkeypatch.setattr(u, "_get", holen)
    return u, werte, netz, gefragt


def test_suche_weicht_nur_bei_stummem_github_aus(updater_mit):
    u, werte, netz, gefragt = updater_mit
    d = u.check_update("release", "1.19.0")
    assert d["ok"] and d["available"] and (d["latest"], d["herkunft"]) == ("1.20.0", "spiegel")
    netz["github"] = '{"tag_name": "v1.19.0"}'
    gefragt.clear()
    d = u.check_update("release", "1.19.0")
    assert d["ok"] and not d["available"] and "herkunft" not in d and gefragt == ["github"]
    netz["github"], werte["UPDATE_QUELLE"] = None, "github"
    gefragt.clear()
    assert not u.check_update("release", "1.19.0")["ok"] and "webseite" not in gefragt
    werte["UPDATE_QUELLE"] = "spiegel"
    gefragt.clear()
    assert u.check_update("release", "1.19.0")["latest"] == "1.20.0" and set(gefragt) == {"webseite"} and u.ziele("1.19.0") == []


TEXT = "# Changelog\n\n## v1.20.0 — Neu\n\n- Größer\n\n## v1.19.0 — Alt\n\n- Klein\n"


def _mit_aenderungen(netz, **anders):
    a = {"adresse": "https://speicher.example/gateway/stabil/exo-gateway-aenderungen-1.20.0.md",
         "summe": hashlib.sha256(TEXT.encode()).hexdigest(), "groesse": len(TEXT.encode()), **anders}
    netz["webseite"] += f"aenderungen {a['adresse']} {a['summe']} {a['groesse']}\n"
    netz["speicher"] = TEXT


def test_neuerungen_kommen_bei_updates_von_der_webseite_von_dort(updater_mit):
    u, werte, netz, gefragt = updater_mit
    werte["UPDATE_QUELLE"] = "spiegel"
    _mit_aenderungen(netz)
    d = u.check_update("release", "1.19.0")
    assert [e["header"] for e in d["changelog_entries"]] == ["## v1.20.0 — Neu"] and "Größer" in d["changelog_entries"][0]["body"]
    assert d["changelog_fehlt"] is False and "github" not in gefragt
    gefragt.clear()
    d = u.check_update("release", "1.20.0")
    assert not d["available"] and d["changelog_fehlt"] is False and "speicher" not in gefragt, "aktuell: nichts laden"


@pytest.mark.parametrize("anders", [{"summe": "0" * 64}, {"adresse": "http://speicher.example/x.md"}, {"adresse": "file:///app/VERSION"},
                                    {"groesse": 99_000_000}, {"groesse": "x"}])
def test_neuerungen_nur_wie_in_der_signierten_liste(updater_mit, anders):
    u, werte, netz, gefragt = updater_mit
    werte["UPDATE_QUELLE"] = "spiegel"
    _mit_aenderungen(netz, **anders)
    d = u.check_update("release", "1.19.0")
    assert d["available"] and d["changelog_entries"] == [] and d["changelog_fehlt"] is True, "das Update selbst geht trotzdem"
    if "summe" not in anders:
        assert "speicher" not in gefragt


def test_liste_ohne_neuerungen_oder_speicher_stumm(updater_mit):
    u, werte, netz, _g = updater_mit
    werte["UPDATE_QUELLE"] = "spiegel"
    d = u.check_update("release", "1.19.0")
    assert d["available"] and d["changelog_fehlt"] is True
    _mit_aenderungen(netz)
    netz["speicher"] = None
    assert u.check_update("release", "1.19.0")["changelog_fehlt"] is True


def test_falsch_signierte_liste_bietet_nichts_an(updater_mit):
    u, werte, netz, _g = updater_mit
    werte["UPDATE_QUELLE"] = "spiegel"
    netz["sig"] = base64.b64encode(b"x" * 64).decode()
    assert not u.check_update("release", "1.19.0")["ok"]


def test_schluessel_in_der_anwendung_ist_der_des_update_dienstes():
    assert (REPO / "app/release-schluessel.pem").read_bytes() == (REPO / "tools/release-schluessel.pem").read_bytes()


def test_beide_stumm_nennt_den_fehler_von_github_und_falscher_kanal_zaehlt_nicht(updater_mit):
    u, _w, netz, _g = updater_mit
    netz["webseite"] = None
    d = u.check_update("release", "1.19.0")
    assert not d["ok"] and "GitHub" in d["error"]
    netz["webseite"] = "version 1.20.0-beta.1\nkanal beta\n"
    assert not u.check_update("release", "1.19.0")["ok"]
    assert u.check_update("main", "1.19.0")["latest"] == "1.20.0-beta.1"


@pytest.mark.parametrize("wert, soll", [("auto", "auto"), ("github", "github"), ("spiegel", "spiegel"), ("https://boese.example", "auto"), (None, "auto")])
def test_auftrag_nennt_nur_bekannte_quellen(updater_mit, wert, soll):
    u, werte, _n, _g = updater_mit
    werte["UPDATE_QUELLE"] = wert
    assert u.request_update("chefin@firma.at", "1.19.0", channel="release")["ok"]
    assert json.loads(u.trigger.read_text())["quelle"] == soll


@pytest.mark.parametrize("quelle, satz", [("auto", "GitHub ist nicht erreichbar, Beta v1.3.0-beta.1 gibt es nur dort."),
                                          ("spiegel", "Beta v1.3.0-beta.1 gibt es nur bei GitHub, eingestellt ist die Webseite.")])
def test_bestimmte_beta_faellt_nicht_auf_die_webseite_zurueck(welt, quelle, satz):
    """Auch wenn die Webseite genau diese Beta anbietet: Sie bietet je Kanal nur die jüngste, ein Ziel gibt es nur bei GitHub."""
    welt.anbieten("1.3.0-beta.1")
    welt.github_weg()
    _abgelehnt(welt, welt.update("main", quelle=quelle, target_version="1.3.0-beta.1", zurueck=True), satz)


def test_stabil_mit_ziel_nur_wenn_die_webseite_genau_dieses_bietet(welt):
    welt.anbieten("1.2.0")
    welt.github_weg()
    _abgelehnt(welt, welt.update(target_version="1.0.0"), "Die Webseite bietet v1.2.0 an, gewählt ist v1.0.0.")
    d = welt.update(target_version="1.2.0")
    assert d["state"] == "success" and welt.fassung() == ("1.2.0", "1.2.0"), d["log"]
