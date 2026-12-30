"""Speicher der Webseite füllen: gegen einen nachgebauten Blob-Speicher, der wie Azure nur mit Schreibrecht anlegt und nie überschreibt."""
import os
import shutil
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
RECHT = "sv=1&sp=c&sig=GEHEIM"
pytestmark = pytest.mark.skipif(not all(shutil.which(p) for p in ("openssl", "bash", "curl", "sha256sum")), reason="Werkzeuge fehlen")


@pytest.fixture
def speicher(tmp_path):
    lager, verhalten = {}, {"verfaelschen": False}

    class Blob(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _ende(self, code, inhalt=b""):
            self.send_response(code)
            self.send_header("Content-Length", str(len(inhalt)))
            self.end_headers()
            self.wfile.write(inhalt)

        def do_PUT(self):
            pfad, _, abfrage = self.path.partition("?")
            inhalt = self.rfile.read(int(self.headers["Content-Length"]))
            if abfrage != RECHT:
                return self._ende(403)
            if pfad in lager:
                return self._ende(403)             # wie Azure: „anlegen“ allein darf nicht überschreiben
            assert self.headers["If-None-Match"] == "*" and self.headers["x-ms-blob-type"] == "BlockBlob"
            lager[pfad] = inhalt[:-1] + b"?" if verhalten["verfaelschen"] else inhalt
            self._ende(201)

        def do_GET(self):
            self._ende(200, lager[self.path]) if self.path in lager else self._ende(404)
    s = ThreadingHTTPServer(("127.0.0.1", 0), Blob)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    priv, pub, ordner = tmp_path / "k.pem", tmp_path / "p.pem", tmp_path / "aus"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", priv], check=True)
    subprocess.run(["openssl", "pkey", "-in", priv, "-pubout", "-out", pub], check=True)
    ordner.mkdir()
    pakete = []
    for arch in ("amd64", "arm64"):
        p = ordner / f"exo-gateway-offline-1.2.0-{arch}.tar"
        p.write_bytes(arch.encode() * 5000)
        pakete.append(str(p))
    (ordner / "exo-gateway-aenderungen-1.2.0.md").write_text("## v1.2.0 — Größer\n", encoding="utf-8")
    umg = {**os.environ, "RELEASE_SIGNING_KEY": priv.read_text()}
    liste = ["bash", str(REPO / "tools/spiegel_liste.sh")]
    subprocess.run([*liste, "schreiben", str(ordner), "1.2.0", "a" * 40, f"http://127.0.0.1:{s.server_port}/gateway", *pakete], env=umg, check=True)
    subprocess.run([*liste, "signieren", str(ordner)], env=umg, check=True)

    def lauf(recht=RECHT):
        return subprocess.run(["bash", str(REPO / "tools/spiegel_befuellen.sh"), str(ordner), str(pub)], env={**umg, "SPIEGEL_SAS": recht},
                              capture_output=True, text=True, timeout=60)
    yield lauf, lager, verhalten, ordner
    s.shutdown()


def test_laedt_hoch_und_prueft_von_aussen(speicher):
    lauf, lager, _v, _o = speicher
    r = lauf()
    assert r.returncode == 0 and r.stdout.strip().endswith("OK"), r.stderr
    assert lager["/gateway/stabil/exo-gateway-aenderungen-1.2.0.md"].decode() == "## v1.2.0 — Größer\n"
    assert sorted(lager)[1:] == ["/gateway/stabil/exo-gateway-offline-1.2.0-amd64.tar", "/gateway/stabil/exo-gateway-offline-1.2.0-arm64.tar"]
    r = lauf("?" + RECHT)
    assert r.returncode == 0 and r.stdout.count("lag schon dort") == 3, "ein zweiter Lauf ist harmlos"
    assert "GEHEIM" not in r.stdout + r.stderr


def test_anderes_paket_unter_demselben_namen_ist_ein_fehler(speicher):
    lauf, lager, _v, _o = speicher
    lager["/gateway/stabil/exo-gateway-offline-1.2.0-amd64.tar"] = b"anderes"
    r = lauf()
    assert r.returncode == 1 and "passt" in r.stderr and "OK" not in r.stdout
    assert lager["/gateway/stabil/exo-gateway-offline-1.2.0-amd64.tar"] == b"anderes", "nie überschreiben"


def test_beschaedigt_angekommen_abgelaufen_und_fremd_signiert(speicher):
    lauf, lager, verhalten, ordner = speicher
    r = lauf("sv=1&sp=c&sig=ALT")
    assert r.returncode == 1 and "abgelaufen" in r.stderr and not lager
    verhalten["verfaelschen"] = True
    r = lauf()
    assert r.returncode == 1 and "Von außen geladen passt" in r.stderr
    (ordner / "SPIEGEL").write_text((ordner / "SPIEGEL").read_text() + "x y\n")
    lager.clear()
    assert lauf().returncode == 1 and not lager, "ohne gültige Signatur geht nichts hinaus"
