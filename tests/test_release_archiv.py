"""Download-Spiegel: Archiv bauen, signieren, prüfen, Website anstoßen.

Geprüft wird über `tools/release_archiv.sh` selbst — dasselbe Skript, das die
CI ausführt —, und die Workflows auf die Eigenschaften, die still brechen würden
(prerelease, Tag-Name ≠ Zweig-Name).
"""
from __future__ import annotations

import http.server
import re
import shutil
import subprocess
import tarfile
import threading
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SKRIPT = REPO / "tools" / "release_archiv.sh"
WF = REPO / ".github" / "workflows"

pytestmark = pytest.mark.skipif(not shutil.which("openssl"), reason="openssl fehlt")


def _sh(*args, cwd=None, env=None, check=False):
    import os
    e = {**os.environ, **(env or {})}
    for k in ("RELEASE_SIGNING_KEY", "WEBSITE_DISPATCH_TOKEN", "DISPATCH_URL"):
        if env is None or k not in env:
            e.pop(k, None)
    return subprocess.run(["sh", str(SKRIPT), *args], cwd=cwd, env=e,
                          capture_output=True, text=True, check=check)


def _schluessel(d: Path, name="k") -> tuple[str, Path]:
    priv, pub = d / f"{name}.pem", d / f"{name}.pub.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", priv], check=True)
    subprocess.run(["openssl", "pkey", "-in", priv, "-pubout", "-out", pub], check=True)
    return priv.read_text(), pub


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "r"
    r.mkdir()
    (r / "VERSION").write_text("1.2.3\n")
    (r / "app.py").write_text("x = 1\n")
    for a in (["init", "-q"], ["config", "user.email", "t@example.com"],
              ["config", "user.name", "T"], ["add", "-A"], ["commit", "-q", "-m", "s"]):
        subprocess.run(["git", *a], cwd=r, check=True)
    return r


@pytest.fixture
def signiert(repo, tmp_path):
    ziel = tmp_path / "archiv"
    p = _sh("bauen", "HEAD", str(ziel), cwd=repo, check=True)
    assert p.stdout.strip() == "1.2.3"
    priv, pub = _schluessel(tmp_path)
    _sh("signieren", str(ziel), env={"RELEASE_SIGNING_KEY": priv}, check=True)
    return ziel, pub, tmp_path


def _pruefen(ziel, pub):
    return _sh("pruefen", str(ziel), str(pub)).returncode


@pytest.mark.parametrize("version, ok", [("1.19.0-beta.1", True), ("1.19.0-beta.12", True), ("1.19.0", True),
                                         ("1.19.0-beta.", False), ("1.19.0-beta.1/x", False), ("1.19.0-rc1", False),
                                         ("1.19.0;x-beta.1", False), ("", False)])
def test_nightly_stand_mit_beta_nummer_laesst_sich_bauen(repo, tmp_path, version, ok):
    (repo / "VERSION").write_text(version + "\n")
    subprocess.run(["git", "commit", "-qam", "v"], cwd=repo, check=True)
    p = _sh("bauen", "HEAD", str(tmp_path / "a"), cwd=repo)
    assert (p.returncode == 0) is ok, p.stderr
    assert (tmp_path / "a" / f"exo-gateway-{version}.tar.gz").exists() is ok


def test_archiv_aufbau(signiert):
    ziel, pub, _ = signiert
    assert sorted(p.name for p in ziel.iterdir()) == \
        ["SHA256SUMS", "SHA256SUMS.sig", "exo-gateway-1.2.3.tar.gz"]
    assert re.fullmatch(r"[0-9a-f]{64}  exo-gateway-1\.2\.3\.tar\.gz\n",
                        (ziel / "SHA256SUMS").read_text())
    with tarfile.open(ziel / "exo-gateway-1.2.3.tar.gz") as t:
        namen = t.getnames()
    assert "exo-gateway-1.2.3/app.py" in namen
    assert all(n.startswith("exo-gateway-1.2.3") for n in namen)
    assert _pruefen(ziel, pub) == 0


def test_gegenprobe_archiv_manipuliert(signiert):
    ziel, pub, _ = signiert
    with open(ziel / "exo-gateway-1.2.3.tar.gz", "ab") as f:
        f.write(b"x")
    assert _pruefen(ziel, pub) != 0


def test_gegenprobe_summen_manipuliert(signiert):
    ziel, pub, _ = signiert
    s = ziel / "SHA256SUMS"
    alt = s.read_text()
    # Ein anderes Zeichen als das vorhandene — mit fest "0" bliebe die Datei bei
    # einer Prüfsumme, die mit 0 beginnt, unverändert (1 zu 16).
    s.write_text(("1" if alt[0] == "0" else "0") + alt[1:])
    assert _pruefen(ziel, pub) != 0


def test_gegenprobe_signatur_manipuliert(signiert):
    ziel, pub, _ = signiert
    s = ziel / "SHA256SUMS.sig"
    t = s.read_text()
    s.write_text(("B" if t[0] != "B" else "C") + t[1:])
    assert _pruefen(ziel, pub) != 0


def test_gegenprobe_fremder_schluessel(signiert):
    ziel, _, tmp = signiert
    _, fremd = _schluessel(tmp, "fremd")
    assert _pruefen(ziel, fremd) != 0


def test_gegenprobe_signatur_fehlt(signiert):
    ziel, pub, _ = signiert
    (ziel / "SHA256SUMS.sig").unlink()
    assert _pruefen(ziel, pub) != 0


def test_ohne_schluessel_keine_signatur(repo, tmp_path):
    ziel = tmp_path / "a"
    _sh("bauen", "HEAD", str(ziel), cwd=repo, check=True)
    assert _sh("signieren", str(ziel)).returncode != 0


def test_repo_schluessel_ist_ed25519():
    p = subprocess.run(["openssl", "pkey", "-pubin", "-in", REPO / "tools" / "release-schluessel.pem",
                        "-text", "-noout"], capture_output=True, text=True, check=True)
    assert "ED25519" in p.stdout


# ── Website anstoßen ──────────────────────────────────────────────────────────

class _Attrappe(http.server.BaseHTTPRequestHandler):
    antwort = 204
    rumpf = b""

    def do_POST(self):  # noqa: N802
        type(self).rumpf = self.rfile.read(int(self.headers["Content-Length"]))
        type(self).auth = self.headers.get("Authorization")
        self.send_response(type(self).antwort)
        self.end_headers()

    def log_message(self, *a):
        pass


@pytest.fixture
def attrappe():
    s = http.server.HTTPServer(("127.0.0.1", 0), _Attrappe)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s, f"http://127.0.0.1:{s.server_port}/dispatches"
    s.shutdown()
    s.server_close()


def test_anstossen_ohne_token_uebersprungen():
    p = _sh("anstossen", "release", "1.2.3")
    assert p.returncode == 0 and "nicht gesetzt" in p.stdout


@pytest.mark.parametrize("code,ok", [(204, True), (401, False), (403, False), (404, False), (200, False)])
def test_anstossen_wertet_antwort_aus(attrappe, code, ok):
    _, url = attrappe
    _Attrappe.antwort = code
    p = _sh("anstossen", "nightly", "1.2.3",
            env={"WEBSITE_DISPATCH_TOKEN": "t0k", "DISPATCH_URL": url})
    assert (p.returncode == 0) is ok, p.stderr
    if ok:
        assert b'"event_type":"gateway-release"' in _Attrappe.rumpf
        assert b'"kanal":"nightly","version":"1.2.3"' in _Attrappe.rumpf
        assert _Attrappe.auth == "Bearer t0k"


def test_anstossen_nicht_erreichbar_ist_rot():
    p = _sh("anstossen", "release", "1.2.3",
            env={"WEBSITE_DISPATCH_TOKEN": "t", "DISPATCH_URL": "http://127.0.0.1:9/x"})
    assert p.returncode != 0


# ── Workflows ─────────────────────────────────────────────────────────────────

def _befehl(text: str, anfang: str) -> str:
    """Ein Shell-Befehl samt Fortsetzungszeilen (\\ am Zeilenende)."""
    i = text.index(anfang)
    teile = []
    for zeile in text[i:].splitlines():
        teile.append(zeile)
        if not zeile.rstrip().endswith("\\"):
            break
    return "\n".join(teile)


def test_nightly_release_ist_prerelease_und_kollidiert_nicht():
    t = (WF / "nightly.yml").read_text()
    # Tag des Archiv-Releases ≠ Zweig `nightly` (git fetch origin nightly nähme das Tag)
    tags = set(re.findall(r"gh release (?:create|edit|upload|view|delete-asset) (\S+)", t))
    assert tags == {"nightly-archiv"}
    assert "refs/tags/nightly-archiv" in t and "refs/tags/nightly\n" not in t
    # nie releases/latest: create UND edit setzen prerelease
    for befehl in ("create", "edit"):
        zeile = _befehl(t, f"gh release {befehl} nightly-archiv")
        assert "--prerelease" in zeile and "--latest=false" in zeile, befehl
    # Tag beginnt nicht mit v → stand-auschecken.sh (Stabil, v*) sieht ihn nicht
    assert not "nightly-archiv".startswith("v")


def test_gegenprobe_nightly_ohne_prerelease():
    t = (WF / "nightly.yml").read_text().replace("--prerelease ", "")
    assert "--prerelease" not in _befehl(t, "gh release create nightly-archiv")


def test_stabil_workflow_laedt_nur_hoch():
    t = (WF / "archiv.yml").read_text()
    assert "gh release upload" in t
    # Release-Text wird nicht angefasst
    assert not re.search(r"gh release (create|edit)|--notes", t)
    for wf in ("archiv.yml", "nightly.yml"):
        t = (WF / wf).read_text()
        assert "release_archiv.sh signieren archiv" in t
        assert "release_archiv.sh pruefen archiv tools/release-schluessel.pem" in t
        assert "release_archiv.sh anstossen" in t
        assert "secrets.WEBSITE_DISPATCH_TOKEN" in t
