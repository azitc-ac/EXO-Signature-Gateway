"""Zertifikatsdateien entstehen gleich mit 600. Sonst korrigiert sie der nächste Start und warnt jedes Mal."""
import re
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"


def test_zertifikate_gehen_ueber_secure_io():
    text = (APP / "smime_store.py").read_text(encoding="utf-8")
    assert not re.findall(r'\(\w+ / (?:KETTE|"[a-z]+\.pem")\)\.write_\w+\(', text)
    assert len(re.findall(r'secure_io\.write_secret_bytes\(\w+ / (?:KETTE|"cert\.pem")', text)) == 5
