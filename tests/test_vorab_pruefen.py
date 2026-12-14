"""tools/vorab_pruefen.sh führt jeden Prüfschritt des Jobs „Tests und Prüfskripte“ aus ci.yml aus und wertet jeden
Exit-Code aus. Wer in der CI ein Werkzeug oder Prüfskript ergänzt, nimmt es auch dort auf — oder trägt es mit
Grund in GITHUB_NUR ein."""
import re
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
CI = (WURZEL / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
SKRIPT = (WURZEL / "tools" / "vorab_pruefen.sh").read_text(encoding="utf-8")

# Nur auf GitHub, mit Grund: lokal nicht abbildbar.
GITHUB_NUR = {
    "arm-ttk": "braucht pwsh und das ARM-TTK-Archiv",
    "docker build": "braucht docker",
    "durchsicht": "feste Schrift, Chromium-Bilder; eigener Job",
}


def _job() -> str:
    teil = CI.split("name: Tests und Prüfskripte", 1)[1]
    return re.split(r"\n  [a-z0-9-]+:\n    name:", teil, maxsplit=1)[0]


def test_jedes_pruefwerkzeug_der_ci_steht_im_vorab_skript():
    erwartet = set(re.findall(r"tools/[a-z_]+\.(?:py|js)", _job()))
    erwartet |= {"bandit", "ruff", "pip_audit"}
    fehlen = sorted(e for e in erwartet if e not in SKRIPT)
    assert not fehlen, f"In ci.yml, aber nicht in tools/vorab_pruefen.sh: {fehlen}"


def test_jsscope_aufruf_ist_derselbe_wie_in_ci():
    ci = re.search(r"run: (node tools/jsscopecheck\.js [^\n]+)", CI).group(1).strip()
    assert ci in SKRIPT, "jsscopecheck-Aufruf weicht von ci.yml ab"


def test_aufrufe_stimmen_mit_ci_ueberein():
    for muster in ("bandit -q -r app -lll -iii", "ruff check app --select F --ignore F401,F811",
                   "pip_audit -r app/requirements.lock --no-deps --disable-pip --progress-spinner off"):
        assert muster in SKRIPT, muster
    assert "pip-audit -r app/requirements.lock --no-deps --disable-pip --progress-spinner off" in CI


def test_exit_codes_werden_ausgewertet_und_tests_laufen_mit_relay():
    assert "code=$?" in SKRIPT and 'exit "$rot"' in SKRIPT and "EXO_RELAY_PFAD" in SKRIPT


def test_github_nur_schritte_gibt_es_wirklich_in_ci():
    ci = CI.lower()
    for name in GITHUB_NUR:
        assert name in ci, f"{name}: steht nicht mehr in ci.yml — aus GITHUB_NUR streichen"
