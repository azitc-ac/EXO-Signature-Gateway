"""Webseite nach einem fertigen Abbild befüllen: tools/spiegel_lauf.sh gegen nachgebaute Dienste (GitHub, Docker, Speicher) und spiegel.yml."""
import base64
import json
import os
import re
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
WF = REPO / ".github" / "workflows"
GW, MTA = "sha256:" + "a" * 64, "sha256:" + "b" * 64
ZUGANG = {"SPIEGEL_SAS": "sv=1&sp=c&sig=GEHEIM", "WEBSITE_DISPATCH_TOKEN": "tok-GEHEIM"}
pytestmark = pytest.mark.skipif(not all(shutil.which(p) for p in ("openssl", "bash", "curl", "sha256sum", "git")), reason="Werkzeuge fehlen")

# gh: „release view“ nennt das neueste Stabil-Tag, „release download“ kopiert aus $LAGE/<tag>/
GH = r'''#!/bin/bash
echo "$*" >> "$LAGE/gh"
case "$1 $2" in
  "release view") cat "$LAGE/neuestes" ;;
  "release download") tag=$3; shift 3; n=(); while [ $# -gt 0 ]; do case "$1" in -p) n+=("$2") ;; -D) ziel=$2 ;; esac; shift 2; done
    mkdir -p "$ziel"; for d in "${n[@]}"; do cp "$LAGE/$tag/$d" "$ziel/" || exit 1; done ;;
  *) exit 1 ;;
esac
'''
DOCKER = r'''#!/bin/bash
echo "$*" >> "$LAGE/docker"
case "$1 $2" in "save --help") [ -e "$LAGE/altes_docker" ] || echo "      --platform strings   Save only the given platform(s)"; exit 0 ;; esac
case "$1" in save) echo "abbild $RANDOM $RANDOM" ;; pull|tag) ;; *) exit 1 ;; esac
'''


@pytest.fixture
def welt(tmp_path):
    lage, bin_, quelle = tmp_path / "lage", tmp_path / "bin", tmp_path / "quelle"
    for d in (lage, bin_, quelle / "tools"):
        d.mkdir(parents=True)
    for n, inhalt in (("gh", GH), ("docker", DOCKER)):
        (bin_ / n).write_text(inhalt)
        (bin_ / n).chmod(0o755)
    priv, pub = tmp_path / "k.pem", quelle / "tools" / "release-schluessel.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", priv], check=True)
    subprocess.run(["openssl", "pkey", "-in", priv, "-pubout", "-out", pub], check=True)
    for n in ("release_archiv.sh", "offline_paket.sh", "spiegel_liste.sh", "spiegel_befuellen.sh", "spiegel_lauf.sh"):
        shutil.copy(REPO / "tools" / n, quelle / "tools" / n)
    (quelle / "offline-einspielen.sh").write_text("#!/bin/sh\n")
    lager_web, lager, anstoesse, verhalten = {}, {}, [], {"webseite": 204, "speicher": None}

    class Dienst(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _ende(self, code, inhalt=b"", rumpf=True):
            self.send_response(code)
            self.send_header("Content-Length", str(len(inhalt)))
            self.end_headers()
            if rumpf:
                self.wfile.write(inhalt)

        def do_HEAD(self):
            self._ende(verhalten["speicher"] or (200 if self.path in lager else 404), rumpf=False)

        def do_GET(self):
            alles = {**lager, **lager_web}
            self._ende(200, alles[self.path]) if self.path in alles else self._ende(404)

        def do_PUT(self):
            pfad, inhalt = self.path.partition("?")[0], self.rfile.read(int(self.headers["Content-Length"]))
            if pfad in lager:
                return self._ende(403)             # wie Azure
            lager[pfad] = inhalt
            self._ende(201)

        def do_POST(self):
            anstoesse.append((self.headers["Authorization"], json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            if verhalten["webseite"] == 204:             # die Webseite stellt die Liste danach bereit
                d = anstoesse[-1][1]["client_payload"]
                lager_web[f"/download/{d['kanal']}/SPIEGEL"] = base64.b64decode(d["spiegel_b64"])
            self._ende(verhalten["webseite"])
    s = ThreadingHTTPServer(("127.0.0.1", 0), Dienst)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    basis = f"http://127.0.0.1:{s.server_port}"
    umg = {**{k: v for k, v in os.environ.items() if k not in ZUGANG}, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid", "PATH": f"{bin_}:{os.environ['PATH']}", "LAGE": str(lage),
           "RELEASE_SIGNING_KEY": priv.read_text(), "SPIEGEL_SPEICHER": basis + "/gateway", "DISPATCH_URL": basis + "/dispatches", "WEBSEITE": basis + "/download"}

    def git(*a):
        return subprocess.run(["git", "-C", str(quelle), *a], env=umg, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q", "-b", "main")

    class Welt:
        pass
    w = Welt()
    w.lage, w.lager, w.anstoesse, w.verhalten, w.umg, w.tmp = lage, lager, anstoesse, verhalten, umg, tmp_path

    def sh(skript, *a, **extra):
        return subprocess.run(["bash", str(quelle / "tools" / skript), *map(str, a)], env={**umg, **extra}, capture_output=True, text=True, timeout=60)
    w.sh = sh

    def release(version):
        """Ein Stand mit signierter IMAGE-DIGESTS; bei einer Stabilen hängen auch die Offline-Pakete am Release."""
        (quelle / "VERSION").write_text(version + "\n")
        git("add", "-A"), git("commit", "-qm", version)
        beta = "-beta." in version
        ordner = lage / ("beta-abbild" if beta else "v" + version)
        shutil.rmtree(ordner, ignore_errors=True)
        archiv = ["sh", str(quelle / "tools/release_archiv.sh")]
        subprocess.run([*archiv, "bilder", ordner, version, GW, MTA, "beta" if beta else "stable", git("rev-parse", "HEAD")], env=umg, check=True)
        subprocess.run([*archiv, "signieren-bilder", ordner], env=umg, check=True)
        if not beta:
            git("tag", "v" + version)
            (lage / "neuestes").write_text("v" + version + "\n")
            for arch in ("amd64", "arm64"):
                r = sh("offline_paket.sh", version, arch, GW, MTA, ordner)
                assert r.returncode == 0, r.stderr
        return git("rev-parse", "HEAD")
    w.release = release

    def lauf(kanal, **zugang):
        """Die Schritte von spiegel.yml der Reihe nach; das letzte Ergebnis."""
        for d in ("digests", "spiegel"):
            shutil.rmtree(tmp_path / d, ignore_errors=True)
        r = sh("spiegel_lauf.sh", "lage", kanal, tmp_path / "digests", **zugang)
        w.stand = dict(z.split("=", 1) for z in r.stdout.splitlines())
        if r.returncode or w.stand["weiter"] != "ja":
            return r
        werte = {k.upper(): w.stand[k] for k in ("version", "commit", "gateway", "mta")}
        aus = tmp_path / "spiegel"
        for arch in ("amd64", "arm64"):
            r = sh("spiegel_lauf.sh", "paket", arch, aus, **werte)
            if r.returncode:
                return r
        pakete = [aus / f"exo-gateway-offline-{werte['VERSION']}-{a}.tar" for a in ("amd64", "arm64")]
        for schritt in (("spiegel_liste.sh", "schreiben", aus, werte["VERSION"], werte["COMMIT"], umg["SPIEGEL_SPEICHER"], *pakete),
                        ("spiegel_liste.sh", "signieren", aus), ("spiegel_befuellen.sh", aus, pub), ("spiegel_lauf.sh", "senden", aus)):
            r = sh(*schritt, **zugang)
            if r.returncode:
                return r
        return r
    w.lauf = lauf
    yield w
    s.shutdown()


@pytest.mark.parametrize("alt", [False, True])
def test_gespeichert_wird_nur_die_geholte_architektur(welt, alt):
    """Ein Docker mit containerd-Speicher sucht sonst auch die anderen Architekturen und bricht ab; vor 28 fehlt die Angabe."""
    if alt:
        (welt.lage / "altes_docker").touch()
    welt.release("1.19.0-beta.9")
    assert welt.lauf("beta", **ZUGANG).returncode == 0
    gespeichert = [z for z in (welt.lage / "docker").read_text().splitlines() if z.startswith("save ") and "--help" not in z]
    ab = ["", ""] if alt else ["--platform linux/amd64 ", "--platform linux/arm64 "]
    assert gespeichert == [f"save {a}exo-signature-gateway:latest exo-signature-gateway-mta:latest" for a in ab]


def test_dieselbe_fassung_neu_gebaut_ist_kein_fehler(welt, monkeypatch):
    welt.release("1.19.0-beta.8")
    assert welt.lauf("beta", **ZUGANG).returncode == 0
    monkeypatch.setitem(globals(), "GW", "sha256:" + "c" * 64)
    (welt.tmp / "quelle" / "test.txt").write_text("nur ein Test geändert")
    welt.release("1.19.0-beta.8")
    r = welt.lauf("beta", **ZUGANG)
    assert r.returncode == 0 and welt.stand == {"weiter": "nein"} and "hat 1.19.0-beta.8 schon" in r.stderr
    assert len(welt.anstoesse) == 1 and len(welt.lager) == 2
    welt.release("1.19.0-beta.9")
    assert welt.lauf("beta", **ZUGANG).returncode == 0 and len(welt.anstoesse) == 2


def test_beta_kommt_mit_beiden_paketen_und_signierter_liste_auf_die_webseite(welt):
    commit = welt.release("1.19.0-beta.8")
    r = welt.lauf("beta", **ZUGANG)
    assert r.returncode == 0, r.stderr
    assert sorted(welt.lager) == [f"/gateway/beta/exo-gateway-offline-1.19.0-beta.8-{a}.tar" for a in ("amd64", "arm64")]
    ((kopf, d),) = welt.anstoesse
    assert kopf == "Bearer tok-GEHEIM" and d["event_type"] == "gateway-spiegel" and set(d["client_payload"]) == {"kanal", "spiegel_b64", "sig_b64"}
    p = d["client_payload"]
    assert p["kanal"] == "beta" and "\n" not in p["spiegel_b64"] + p["sig_b64"]
    liste = base64.b64decode(p["spiegel_b64"], validate=True)
    assert liste == (welt.tmp / "spiegel/SPIEGEL").read_bytes() and f"commit {commit}\n".encode() in liste and b"\nkanal beta\n" in liste
    assert base64.b64decode(p["sig_b64"], validate=True) == (welt.tmp / "spiegel/SPIEGEL.sig").read_bytes()
    assert "GEHEIM" not in r.stdout + r.stderr


def test_stabil_nimmt_die_pakete_vom_release_und_baut_nichts(welt):
    welt.release("1.19.0")
    (welt.lage / "docker").unlink()
    r = welt.lauf("stable", **ZUGANG)
    assert r.returncode == 0, r.stderr
    assert not (welt.lage / "docker").exists()
    name = "exo-gateway-offline-1.19.0-amd64.tar"
    assert welt.lager[f"/gateway/stabil/{name}"] == (welt.lage / "v1.19.0" / name).read_bytes()
    p = welt.anstoesse[0][1]["client_payload"]
    assert p["kanal"] == "stabil" and b"\nkanal stable\n" in base64.b64decode(p["spiegel_b64"])


def test_abgebrochener_lauf_laesst_sich_wiederholen(welt):
    """Neu gebaut wäre das Paket nie gleich, und überschreiben darf niemand."""
    welt.release("1.19.0-beta.8")
    welt.verhalten["webseite"] = 401
    r = welt.lauf("beta", **ZUGANG)
    assert r.returncode == 1 and "HTTP 401" in r.stderr and "GEHEIM" not in r.stdout + r.stderr
    vorher = dict(welt.lager)
    del welt.lager["/gateway/beta/exo-gateway-offline-1.19.0-beta.8-arm64.tar"]
    welt.verhalten["webseite"] = 204
    r = welt.lauf("beta", **ZUGANG)
    assert r.returncode == 0, r.stderr
    amd = "/gateway/beta/exo-gateway-offline-1.19.0-beta.8-amd64.tar"
    assert welt.lager[amd] == vorher[amd] and len(welt.lager) == 2


@pytest.mark.parametrize("fehlt", sorted(ZUGANG))
def test_ohne_zugang_gruen_mit_hinweis_und_ohne_jede_aktion(welt, fehlt):
    welt.release("1.19.0-beta.8")
    r = welt.lauf("beta", **{k: v for k, v in ZUGANG.items() if k != fehlt})
    assert r.returncode == 0 and welt.stand == {"weiter": "nein"} and f"::notice::{fehlt} ist nicht gesetzt" in r.stderr
    assert not welt.lager and not welt.anstoesse and not (welt.lage / "gh").exists()


@pytest.mark.parametrize("tag, dran", [("1.18.0", False), ("1.18.30", False), ("1.19.0", True), ("1.20.1", True)])
def test_stabile_ohne_diese_quelle_bleiben_draussen(welt, tag, dran):
    welt.release(tag)
    r = welt.sh("spiegel_lauf.sh", "lage", "stable", welt.tmp / "digests", **ZUGANG)
    assert r.returncode == 0 and ("weiter=ja" in r.stdout) == dran, r.stderr


def test_nichts_ungeprueftes_geht_hinaus(welt):
    welt.release("1.19.0-beta.8")
    d = welt.lage / "beta-abbild/IMAGE-DIGESTS"
    echt = d.read_text()
    d.write_text(echt.replace("a" * 64, "c" * 64))
    r = welt.lauf("beta", **ZUGANG)
    assert r.returncode == 1 and "nicht gültig signiert" in r.stderr
    d.write_text(echt)
    # Im Speicher liegt schon etwas anderes unter diesem Namen.
    welt.lager["/gateway/beta/exo-gateway-offline-1.19.0-beta.8-amd64.tar"] = b"fremd"
    assert welt.lauf("beta", **ZUGANG).returncode == 1
    welt.lager.clear()
    welt.verhalten["speicher"] = 403
    r = welt.lauf("beta", **ZUGANG)
    assert r.returncode == 1 and "nicht öffentlich lesbar" in r.stderr
    assert not welt.lager and not welt.anstoesse


def test_paket_mit_anderen_abbildern_als_im_release_wird_abgelehnt(welt):
    welt.release("1.19.0")
    r = welt.sh("spiegel_lauf.sh", "paket", "amd64", welt.tmp / "aus", VERSION="1.19.0", COMMIT="a" * 40, GATEWAY="sha256:" + "c" * 64, MTA=MTA)
    assert r.returncode == 1 and "andere Abbilder" in r.stderr


def test_ablauf_kann_abbild_und_beta_liste_nicht_aufhalten():
    import yaml
    w = yaml.safe_load((WF / "spiegel.yml").read_text(encoding="utf-8"))
    an = w[True]                                             # „on“ liest YAML als True
    assert an["workflow_run"] == {"workflows": ["Abbild"], "types": ["completed"]} and set(an) == {"workflow_run", "workflow_dispatch"}
    assert yaml.safe_load((WF / "abbild.yml").read_text(encoding="utf-8"))["name"] == "Abbild"
    for datei in WF.glob("*.yml"):
        if datei.name != "spiegel.yml":
            assert "spiegel_lauf" not in datei.read_text(encoding="utf-8"), datei.name
    assert w["permissions"] == {"contents": "read"} and all("permissions" not in j for j in w["jobs"].values())
    assert w["concurrency"]["cancel-in-progress"] is False
    bedingung = w["jobs"]["lage"]["if"]
    assert "conclusion == 'success'" in bedingung and "head_repository.full_name == github.repository" in bedingung
    assert w["jobs"]["paket"]["if"] == "needs.lage.outputs.weiter == 'ja'" and w["jobs"]["webseite"]["needs"] == ["lage", "paket"]


def test_liste_geht_erst_nach_der_pruefung_von_aussen_hinaus():
    import yaml
    schritte = yaml.safe_load((WF / "spiegel.yml").read_text(encoding="utf-8"))["jobs"]["webseite"]["steps"]
    laeufe = [s["run"] for s in schritte if "run" in s]
    assert [next(i for i, x in enumerate(laeufe) if n in x) for n in ("signieren", "spiegel_befuellen.sh", "senden")] == [0, 1, 2]
    assert not any("continue-on-error" in s or "if" in s for s in schritte)


def test_changelog_kommt_vom_stand_des_pakets():
    """Eine Patch-Stable steht nur auf ihrem Zweig; der Changelog von main nennte sie nicht."""
    import yaml
    schritte = yaml.safe_load((WF / "spiegel.yml").read_text(encoding="utf-8"))["jobs"]["webseite"]["steps"]
    lauf = next(s["run"] for s in schritte if "spiegel_liste.sh schreiben" in s.get("run", ""))
    assert 'git show "$COMMIT:CHANGELOG.md" > "spiegel/exo-gateway-aenderungen-$VERSION.md"' in lauf
    assert lauf.index("CHANGELOG.md") < lauf.index("schreiben")


def test_geheimnisse_nur_ueber_die_umgebung():
    t = (WF / "spiegel.yml").read_text(encoding="utf-8")
    for z in t.splitlines():
        if "secrets." in z:
            assert re.fullmatch(r"\s+[A-Z_]+: \$\{\{ secrets\.[A-Z_]+ \}\}", z), z
    s = (REPO / "tools/spiegel_lauf.sh").read_text(encoding="utf-8")
    assert "-K -" in s and not re.search(r"-H \S*\"?Authorization", s), "auf der Befehlszeile stünde das Token in der Prozessliste"
