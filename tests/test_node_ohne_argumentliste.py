"""Node-Tests übergeben keine Nutzdaten als Kommandozeilenargument.

Linux erlaubt je Argument höchstens 128 KiB (MAX_ARG_STRLEN), macOS deutlich mehr.
Ein Harness, das sein Fall-JSON samt Laufzeit-Quelltext über `process.argv` bekommt,
läuft auf dem Mac und scheitert in der CI mit „Argument list too long“. Nutzdaten
gehören über stdin.
"""
import re
from pathlib import Path

TESTS = Path(__file__).parent


def _verstoesse(texte: dict[str, str]) -> list[str]:
    muster = re.compile(r"JSON\.parse\(\s*process\.argv\[|\bjson\.dumps\(\w+\)\s*\]\s*,\s*capture_output")
    return sorted(f"{n}: {m.group(0)}" for n, t in texte.items() if n != Path(__file__).name
                  for m in muster.finditer(t))


def test_keine_nutzdaten_ueber_die_kommandozeile():
    texte = {p.name: p.read_text(encoding="utf-8") for p in TESTS.glob("test_*.py")}
    assert not _verstoesse(texte)


def test_pruefer_erkennt_beide_muster():
    assert _verstoesse({"a.py": "var f = JSON.parse(process.argv[1]);"})
    assert _verstoesse({"a.py": 'subprocess.run([node, "-e", H, json.dumps(f)], capture_output=True)'})
    assert not _verstoesse({"a.py": 'subprocess.run([node, "-e", H], input=json.dumps(f), capture_output=True)'})
