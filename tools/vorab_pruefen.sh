#!/bin/sh
# Führt die Schritte des CI-Jobs „Tests und Prüfskripte“ (ci.yml) vor dem Push lokal aus und wertet JEDEN Exit-Code aus.
#   tools/vorab_pruefen.sh            alles, einschließlich der ganzen Testsuite
#   tools/vorab_pruefen.sh --schnell  ohne Testsuite
# Nur auf GitHub (lokal nicht abbildbar): ARM-TTK, Docker-Builds, Durchsicht-Bilder, Browser-Tests als Pflichtjob.
# Einmalig: .venv/bin/python -m pip install bandit==1.9.4 ruff==0.17.4 pip-audit==2.10.1 (Fassungen wie in ci.yml);
# liegen sie anderswo, EXTRA_PYTHONPATH setzen. Relay-Klon: EXO_RELAY_PFAD (Vorgabe ~/exo-smtp-relay).
cd "$(dirname "$0")/.." || exit 2
PY="${PY:-.venv/bin/python}"
RELAY="${EXO_RELAY_PFAD:-$HOME/exo-smtp-relay}"
LOG="${TMPDIR:-/tmp}/vorab_pruefen.$$"
mkdir -p "$LOG"
ergebnis=""
rot=0
[ -n "$EXTRA_PYTHONPATH" ] && export PYTHONPATH="$EXTRA_PYTHONPATH${PYTHONPATH:+:$PYTHONPATH}"

schritt() {   # schritt <name> <befehl …>
    name="$1"; shift
    timeout 300 "$@" > "$LOG/s.txt" 2>&1
    code=$?
    if [ "$code" -eq 0 ]; then
        ergebnis="$ergebnis\nOK     $name"
    else
        rot=1
        ergebnis="$ergebnis\nROT    $name (Exit $code)"
        tail -15 "$LOG/s.txt"
    fi
}

# Ein fehlendes Werkzeug ist KEIN roter Schritt, sondern ein Abbruch mit eigenem Exit-Code (3): „ROT“ hieße, am Code
# sei etwas falsch, und eine nie gelaufene Prüfung sähe aus wie eine gelaufene mit Befund.
fehlt=""
for mod in pip_audit bandit ruff; do
    "$PY" -c "import $mod" >/dev/null 2>&1 || fehlt="$fehlt $mod"
done
[ "$1" != "--schnell" ] && { "$PY" -c "import pytest, xdist" >/dev/null 2>&1 || fehlt="$fehlt pytest/xdist"; }
command -v node >/dev/null 2>&1 || fehlt="$fehlt node"
if [ -n "$fehlt" ]; then
    for w in $fehlt; do echo "Werkzeug fehlt: $w"; done
    echo "Nichts geprüft. Einrichten: siehe Kopf dieser Datei (pip install mit den Fassungen aus ci.yml)."
    rm -rf "$LOG"
    exit 3
fi

schritt "pip-audit (Lock-Datei)" "$PY" -m pip_audit -r app/requirements.lock --no-deps --disable-pip --progress-spinner off
schritt "bandit (hohe Schwere, hohe Sicherheit)" "$PY" -m bandit -q -r app -lll -iii
schritt "ruff (F, ohne F401/F811)" "$PY" -m ruff check app --select F --ignore F401,F811
schritt "driftcheck (Gateway und Relay)" "$PY" tools/driftcheck.py --relay "$RELAY"
schritt "Rechtstexte wie in der Quelle (HUB_BAUM)" "$PY" tools/legal-sync-check.py
schritt "darkcheck" "$PY" tools/darkcheck.py app/webui/templates app/webui/static/dark-mode.css
schritt "cssklassencheck" "$PY" tools/cssklassencheck.py
schritt "zeilencheck" "$PY" tools/zeilencheck.py
schritt "tabellencheck" "$PY" tools/tabellencheck.py
schritt "jscheck" "$PY" tools/jscheck.py
schritt "jsscopecheck" node tools/jsscopecheck.js app/webui/templates app/webui/static/common.js app/webui/static/sig_preview.js app/webui/static/protokoll_tabelle.js app/webui/static/vorlagen_name.js app/webui/static/relay_kacheln.js app/webui/static/personen_auswahl.js app/webui/static/bild_optimieren.js app/webui/static/umgebung_dialog.js --eigen=app/webui/static/umgebung_dialog.js --eigen=app/webui/static/personen_auswahl.js --eigen=app/webui/static/bild_optimieren.js --eigen=app/webui/static/common.js --eigen=app/webui/static/vorlagen_name.js --eigen=app/webui/static/hinweis_schalter.js --eigen=app/webui/static/relay_kacheln.js --eigen=app/webui/static/sig_preview.js --eigen=app/webui/static/protokoll_tabelle.js --eigen=app/webui/static/verfassen_ereignis.js --eigen=app/webui/static/addin_anmeldung.js --eigen=app/webui/static/addin_info.js
schritt "kopiencheck" node tools/kopiencheck.js --stand=tools/kopien_stand.json app/webui/templates app/webui/static
schritt "spinnercheck" node tools/spinnercheck.js app/webui/templates app/webui/static/common.js
schritt "abbrechencheck" sh -c "node tools/abbrechencheck.js app/webui/templates app/webui/static | grep -q '\"befunde\":\[\]'"
schritt "deadcheck" "$PY" tools/deadcheck.py --gateway-only
schritt "routencheck" "$PY" tools/routencheck.py
schritt "begriffecheck" "$PY" tools/begriffecheck.py
[ -n "$VORAB_ZUSATZ" ] && schritt "Zusatzprüfung (VORAB_ZUSATZ)" sh -c "$VORAB_ZUSATZ"

if [ "$1" != "--schnell" ]; then
    # Die Zusatzwerkzeuge (EXTRA_PYTHONPATH) gehören nicht in die Testumgebung: test_umgebung_wie_lock sähe fremde Fassungen.
    unset PYTHONPATH
    EXO_RELAY_PFAD="$RELAY" SKIP_GRENZE=1 "$PY" -m pytest tests -n auto -q -p no:cacheprovider -rf --junitxml="$LOG/junit.xml" -o junit_logging=all > "$LOG/pytest.log" 2>&1
    code=$?
    grep -E "^FAILED|passed|failed" "$LOG/pytest.log" | tail -60
    # Exit 1 allein aus der Skip-Grenze: Auf dem Mac fehlen yaml und Linux; beides läuft in der CI. Jeder andere
    # Skip und jeder Fehlschlag bleibt rot.
    if [ "$code" -eq 1 ] && ! grep -qE "^FAILED|^ERROR|[0-9] (failed|error)" "$LOG/pytest.log" \
       && ! grep -E "^  tests/" "$LOG/pytest.log" | grep -vE "test_cloud_init_yaml.py|test_ps_argumente.py::test_linux_lehnt" | grep -q .; then
        code=0; ergebnis="$ergebnis\nHINWEIS Nur lokal unvermeidbare Skips (yaml, Linux) — in der CI laufen sie"
    fi
    if [ "$code" -eq 0 ]; then ergebnis="$ergebnis\nOK     Tests"; else rot=1; ergebnis="$ergebnis\nROT    Tests (Exit $code)"; fi
    # Bei Rot die Beweise sichern: Ein Fehlschlag, der nur im vollen Lauf auftritt, ist ohne Ausgabe und ohne
    # Worker-Kontext (JUnit nennt je Test Worker und Protokoll) nicht zu beheben; $LOG wird sonst gelöscht.
    if [ "$code" -ne 0 ]; then
        sicher="${VORAB_ROT_DIR:-$HOME/.cache/vorab_pruefen}/$(date +%Y%m%d-%H%M%S)"
        mkdir -p "$sicher" && cp "$LOG/pytest.log" "$LOG/junit.xml" "$sicher/" 2>/dev/null \
            && ergebnis="$ergebnis\nHINWEIS Ausgabe des roten Laufs gesichert: $sicher"
    fi
fi

printf "\n== Ergebnis ==%b\n" "$ergebnis"
rm -rf "$LOG"
[ "$rot" -eq 0 ] && echo "ALLES GRÜN" || echo "ES GIBT ROTE SCHRITTE"
exit "$rot"
