"""Gateway-eigene Geheimnisdateien werden beim Start gehärtet.

Die Sicherung des privaten S/MIME-Schlüssels (key.pem.bak) fällt unter kein
Muster von secure_io.SECRET_GLOBS und kommt über config.GEHEIME_DATEIEN dazu."""
import os
import re
from pathlib import Path

import config
import secure_io

APP = Path(__file__).resolve().parents[1] / "app"


def test_schluesselsicherung_wird_600(tmp_path):
    slot = tmp_path / "smime" / "max@firma.example" / "certs" / "abc"
    slot.mkdir(parents=True)
    bak = slot / "key.pem.bak"
    bak.write_text("-----BEGIN PRIVATE KEY-----\n")
    os.chmod(bak, 0o644)
    secure_io.harden_tree(tmp_path, secure_io.SECRET_GLOBS + config.GEHEIME_DATEIEN)
    assert oct(bak.stat().st_mode & 0o777) == "0o600"


def test_start_haertet_mit_den_eigenen_namen():
    text = (APP / "main.py").read_text(encoding="utf-8")
    assert re.search(r"harden_tree\(config\.DATA_DIR,\s*secure_io\.SECRET_GLOBS\s*\+\s*config\.GEHEIME_DATEIEN\)", text)
