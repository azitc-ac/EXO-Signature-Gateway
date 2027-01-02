"""tools/beta_digests_ablegen.sh: jede Beta behält ihre signierte Digest-Liste, nichts wird überschrieben."""
import subprocess
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
SKRIPT = WURZEL / "tools/beta_digests_ablegen.sh"

# Nachgebautes gh: Assets eines Releases liegen in $ASSETS.
GH = """#!/bin/sh
case "$1 $2" in
  "release view") ls "$ASSETS" ;;
  "release download") cp "$ASSETS/$5" "$7/$5" ;;
  "release upload") [ -e "$ASSETS/$(basename "$4")" ] && { echo "exists" >&2; exit 1; }; cp "$4" "$ASSETS/" ;;
  *) exit 9 ;;
esac
"""


def _lauf(tmp_path, version="1.20.0-beta.48", inhalt=None):
    gh = tmp_path / "gh"
    gh.write_text(GH)
    gh.chmod(0o755)
    assets = tmp_path / "assets"
    assets.mkdir(exist_ok=True)
    ordner = tmp_path / "dist"
    ordner.mkdir(exist_ok=True)
    (ordner / "IMAGE-DIGESTS").write_text(inhalt or f"version {version}\nkanal beta\ngateway sha256:aa\n")
    (ordner / "IMAGE-DIGESTS.sig").write_text("c2ln\n")
    p = subprocess.run(["sh", str(SKRIPT), "beta-abbild", version, str(ordner)], capture_output=True, text=True,
                       timeout=30, env={"PATH": "/usr/bin:/bin", "GH": str(gh), "ASSETS": str(assets)})
    return p, assets


def test_legt_je_fassung_ab(tmp_path):
    p, assets = _lauf(tmp_path)
    assert p.returncode == 0, p.stderr
    assert sorted(x.name for x in assets.iterdir()) == ["IMAGE-DIGESTS-1.20.0-beta.48", "IMAGE-DIGESTS-1.20.0-beta.48.sig"]


def test_wiederholung_gleich_geht_weiter(tmp_path):
    _lauf(tmp_path)
    p, _ = _lauf(tmp_path)
    assert p.returncode == 0, p.stderr
    assert "schon da und ist gleich" in p.stdout


def test_wiederholung_anders_ist_rot_und_ueberschreibt_nicht(tmp_path):
    _lauf(tmp_path)
    p, assets = _lauf(tmp_path, inhalt="version 1.20.0-beta.48\nkanal beta\ngateway sha256:bb\n")
    assert p.returncode != 0
    assert "sha256:aa" in (assets / "IMAGE-DIGESTS-1.20.0-beta.48").read_text()


@pytest.mark.parametrize("version", ["1.20.0-beta.49", "../x", ""])
def test_liste_muss_zur_fassung_passen(tmp_path, version):
    p, assets = _lauf(tmp_path, version=version, inhalt="version 1.20.0-beta.48\n")
    assert p.returncode != 0
    assert not list(assets.iterdir())


def test_workflow_ruft_es_fuer_beta():
    text = (WURZEL / ".github/workflows/abbild.yml").read_text(encoding="utf-8")
    assert 'sh tools/beta_digests_ablegen.sh "$TAG" "$VERSION" dist-bilder' in text
    schritt = text[text.index("An das Release hängen"):text.index("beta_digests_ablegen")]
    assert 'if [ "$KANAL" = beta ]' in schritt.splitlines()[-2] + schritt.splitlines()[-1]
