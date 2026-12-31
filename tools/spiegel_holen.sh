#!/bin/bash
# Holt ein Update von der Webseite statt von GitHub: Liste laden, Signatur prüfen, Paket laden, Prüfsumme prüfen.
# Aufgerufen vom Update-Dienst (update-watcher.sh); eingespielt wird danach wie ein Offline-Paket.
#
#   tools/spiegel_holen.sh <stable|beta> <leerer zielordner> <laufende version>
#
# Letzte Zeile bei Erfolg: „<version> <commit>“. Jeder Fehler endet mit Exit 1, bevor am Gateway etwas geändert ist.
#
# Die Adresse steht hier und nicht in data/: Dort kann der Container schreiben. SPIEGEL (signiert) nennt je Architektur
# Adresse, SHA-256 und Größe des Pakets; wo es liegt, lässt sich so ändern, ohne ein Gateway zu aktualisieren.
# Vertraut wird dem Schlüssel des installierten Stands, nie einem mitgelieferten.
#
# Kanal beta nimmt das Neuere von Beta und Stabil (1.20.0 folgt auf 1.20.0-beta.x). Beide Listen werden geprüft, jede
# gegen ihren eigenen Kanal; ist eine nicht erreichbar oder ungültig, gilt die andere.
set -euo pipefail

KANAL="${1:-}"; ZIEL="${2:-}"; LAUFEND="${3:-}"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
SCHLUESSEL="$REPO/tools/release-schluessel.pem"
BASIS="${SPIEGEL_BASIS:-https://exogateway.zarenko.net/download}"
FASSUNG='[0-9]+(\.[0-9]+)+(-beta\.[0-9]+)?'
fehler() { echo "$1" >&2; exit 1; }

case "$KANAL" in stable) ordner=stabil ;; beta) ordner=beta ;; *) fehler "Aufruf: $0 <stable|beta> <zielordner> <laufende version>" ;; esac
[ -d "$ZIEL" ] || fehler "Der Ordner $ZIEL fehlt"
case "${SPIEGEL_ARCH:-$(uname -m)}" in x86_64|amd64) arch=amd64 ;; aarch64|arm64) arch=arm64 ;; *) fehler "Für diese Rechnerart gibt es kein Paket" ;; esac

# $1 = Adresse, $2 = Datei, $3 = höchstens so viele Bytes, $4 = höchstens so viele Sekunden
laden() {
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL --connect-timeout 20 --max-time "$4" --max-filesize "$3" -o "$2" "$1"
  else
    timeout "$4" python3 -I -c '
import sys, urllib.request
adresse, ziel, grenze = sys.argv[1], sys.argv[2], int(sys.argv[3])
try:
    with urllib.request.urlopen(adresse, timeout=30) as quelle, open(ziel, "wb") as f:
        while teil := quelle.read(1 << 20):
            grenze -= len(teil)
            if grenze < 0:
                sys.exit("Die Datei ist größer als angegeben")
            f.write(teil)
except OSError as e:
    sys.exit("python3: %s" % e)
' "$1" "$2" "$3"
  fi
}
signatur_gueltig() {   # $1 = Datei, $2 = Signatur (base64)
  base64 -d "$2" > "$ZIEL/.sig" 2>/dev/null \
    && openssl pkeyutl -verify -pubin -inkey "$SCHLUESSEL" -rawin -in "$1" -sigfile "$ZIEL/.sig" >/dev/null 2>&1
}

# $1 = Ordner auf der Webseite, $2 = Kanal, den die Liste nennen muss. Legt sie als $ZIEL/SPIEGEL-$2 ab; Meldung bei Fehler.
liste_holen() {
  local d="$ZIEL/SPIEGEL-$2"
  laden "$BASIS/$1/SPIEGEL" "$d" 10000 60 && laden "$BASIS/$1/SPIEGEL.sig" "$d.sig" 10000 60 \
    || { echo "Die Webseite ist nicht erreichbar oder bietet in diesem Kanal nichts an."; return 1; }
  signatur_gueltig "$d" "$d.sig" || { echo "Die Signatur der Webseite ist ungültig. Von dort wird nichts eingespielt."; return 1; }
  local k v c
  k=$(awk '$1 == "kanal" { print $2; exit }' "$d"); v=$(awk '$1 == "version" { print $2; exit }' "$d")
  c=$(awk '$1 == "commit" { print $2; exit }' "$d")
  [ "$k" = "$2" ] || { echo "Die Liste gehört zum Kanal „$k“, nicht zu „$2“."; return 1; }
  [[ "$v" =~ ^$FASSUNG$ && "$c" =~ ^[0-9a-f]{40}$ ]] || { echo "Die Liste der Webseite ist unvollständig."; return 1; }
}
fassung() { awk '$1 == "version" { print $2; exit }' "$ZIEL/SPIEGEL-$1"; }
# Exit 0 nur, wenn $1 neuer ist als jede weitere Fassung; bei jedem Fehler 1. Reihenfolge wie update_core:
# 1.18.7 < 1.19.0-beta.1 < 1.19.0
neuer() {
  python3 -I - "$@" <<'PY'
import re, sys
def reihe(v):
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)(?:-beta\.(\d+))?", v)
    return (tuple(map(int, m[1].split("."))), m[2] is None, int(m[2] or 0)) if m else ((), False, 0)
sys.exit(0 if all(reihe(sys.argv[1]) > reihe(a) for a in sys.argv[2:]) else 1)
PY
}

grund=$(liste_holen "$ordner" "$KANAL") && gewaehlt=$KANAL || gewaehlt=""
if [ "$KANAL" = beta ] && stabil_grund=$(liste_holen stabil stable); then
  if [ -z "$gewaehlt" ] || neuer "$(fassung stable)" "$(fassung beta)"; then gewaehlt=stable; fi
fi
[ -n "$gewaehlt" ] || fehler "$grund"
mv "$ZIEL/SPIEGEL-$gewaehlt" "$ZIEL/SPIEGEL"; rm -f "$ZIEL"/SPIEGEL-* "$ZIEL"/SPIEGEL-*.sig
[ "$gewaehlt" = "$KANAL" ] || echo "Die Stabil-Fassung v$(awk '$1 == "version" { print $2; exit }' "$ZIEL/SPIEGEL") ist neuer als die Beta, sie gilt"

wert() { awk -v k="$1" '$1 == k { print $2; exit }' "$ZIEL/SPIEGEL"; }
version=$(wert version); commit=$(wert commit)
read -r _ adresse summe bytes < <(grep "^paket-$arch " "$ZIEL/SPIEGEL") || fehler "Für $arch bietet die Webseite kein Paket an."
[[ "$adresse" =~ ^https://[A-Za-z0-9./_-]+$ || -n "${SPIEGEL_BASIS:-}" ]] && [[ "$summe" =~ ^[0-9a-f]{64}$ && "$bytes" =~ ^[0-9]{1,11}$ ]] \
  || fehler "Die Liste der Webseite ist unvollständig."

# Nie zurück: Eine alte Liste ist echt signiert. Reihenfolge wie update_core: 1.18.7 < 1.19.0-beta.1 < 1.19.0
python3 -I - "$version" "$LAUFEND" <<'EOF' || fehler "Die Webseite bietet v$version an, hier läuft schon v$LAUFEND."
import re, sys
def reihe(v):
    m = re.fullmatch(r"(\d+(?:\.\d+)*)(?:-beta\.(\d+))?", v)
    return (tuple(map(int, m[1].split("."))), m[2] is None, int(m[2] or 0)) if m else ((), False, 0)
sys.exit(0 if reihe(sys.argv[1]) >= reihe(sys.argv[2]) else 1)
EOF

# Paket und Entpacktes liegen kurz nebeneinander; `docker load` braucht entpackt noch einmal rund das Vierfache.
frei() { df -Pk "$1" 2>/dev/null | awk 'NR == 2 { print $4 }'; }
docker_ordner=$(docker info -f '{{.DockerRootDir}}' 2>/dev/null || true); [ -d "$docker_ordner" ] || docker_ordner=$ZIEL
[ "$(frei "$ZIEL")" -gt $(( bytes * 5 / 2 / 1024 )) ] && [ "$(frei "$docker_ordner")" -gt $(( bytes * 5 / 1024 )) ] \
  || fehler "Zu wenig freier Speicherplatz auf dem Host für das Paket ($(( bytes / 1000000 )) MB, gebraucht wird rund das Siebenfache)."

laden "$adresse" "$ZIEL/paket.tar" "$bytes" 3600 || fehler "Das Paket ließ sich nicht laden: $adresse"
[ "$(wc -c < "$ZIEL/paket.tar" | tr -d ' ')" = "$bytes" ] && printf '%s  %s\n' "$summe" "$ZIEL/paket.tar" | sha256sum -c --quiet --strict >/dev/null 2>&1 \
  || fehler "Das geladene Paket stimmt nicht mit der signierten Liste überein. Es wird nicht eingespielt."
tar -xf "$ZIEL/paket.tar" -C "$ZIEL" --no-same-owner --strip-components=1
rm -f "$ZIEL/paket.tar" "$ZIEL/.sig"
for d in bilder.tar.gz stand.bundle; do [ -f "$ZIEL/$d" ] && [ ! -L "$ZIEL/$d" ] || fehler "Im Paket fehlt $d."; done
echo "Paket v$version von der Webseite geladen und geprüft"
echo "$version $commit"
