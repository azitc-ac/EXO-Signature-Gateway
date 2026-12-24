#!/bin/bash
# Spielt ein Offline-Paket ein: neue Installation oder Update auf einem Host ohne Internet.
#
#   sudo bash offline-einspielen.sh [zielordner]          (Vorgabe: /opt/exo-gateway)
#
# Liegt im Paket exo-gateway-offline-<version>-<arch>.tar neben bilder.tar.gz (beide Abbilder), stand.bundle (der Stand
# als git-Bündel) und SHA256SUMS mit Signatur. Ein Update läuft über update-watcher.sh der vorhandenen Installation: mit
# derselben Gesund-Prüfung und Rücknahme wie ein Update aus der Oberfläche. Einstellungen und Daten (data/, certs/,
# templates/, .env) bleiben, wie sie sind.
set -euo pipefail

PAKET="$(cd "$(dirname "$0")" && pwd)"
ZIEL="${1:-/opt/exo-gateway}"
abbruch() { echo "FEHLER: $1" >&2; echo "Es wurde nichts geändert." >&2; exit 1; }

for b in docker git openssl sha256sum; do command -v "$b" >/dev/null 2>&1 || abbruch "$b fehlt auf diesem Host."; done

# Vertraut wird dem Schlüssel der vorhandenen Installation. Bei einer neuen gibt es nur den aus dem Paket, deshalb steht
# sein Fingerabdruck in der Ausgabe: Er muss dem auf der Download-Seite gleichen.
SCHLUESSEL="$ZIEL/tools/release-schluessel.pem"
if [ ! -f "$SCHLUESSEL" ]; then
  SCHLUESSEL="$PAKET/release-schluessel.pem"
  echo "Schlüssel aus dem Paket, SHA-256: $(sha256sum "$SCHLUESSEL" | cut -d' ' -f1)"
fi
sig=$(mktemp); trap 'rm -f "$sig"' EXIT
base64 -d "$PAKET/SHA256SUMS.sig" > "$sig" 2>/dev/null || abbruch "Die Signatur ist nicht lesbar."
openssl pkeyutl -verify -pubin -inkey "$SCHLUESSEL" -rawin -in "$PAKET/SHA256SUMS" -sigfile "$sig" >/dev/null 2>&1 \
  || abbruch "Die Signatur des Pakets stimmt nicht. Lade es noch einmal herunter."
(cd "$PAKET" && sha256sum -c --strict --quiet SHA256SUMS) >/dev/null 2>&1 || abbruch "Das Paket ist beschädigt oder unvollständig. Lade es noch einmal herunter."
for d in bilder.tar.gz stand.bundle paket.txt; do
  grep -qE "^[0-9a-f]{64}  $d\$" "$PAKET/SHA256SUMS" || abbruch "$d ist nicht von der Signatur erfasst."
done

wert() { awk -v k="$1" '$1 == k { print $2; exit }' "$PAKET/paket.txt"; }
VERSION=$(wert version); ARCH=$(wert arch)
[[ "$VERSION" =~ ^[0-9]+(\.[0-9]+)+$ ]] || abbruch "Die Version im Paket ist ungültig."
case "$(uname -m)" in x86_64|amd64) hier=amd64 ;; aarch64|arm64) hier=arm64 ;; *) hier=$(uname -m) ;; esac
[ "${OFFLINE_ARCH:-$hier}" = "$ARCH" ] || abbruch "Das Paket ist für $ARCH, dieser Host ist $hier. Lade das passende Paket."

if [ -d "$ZIEL/.git" ]; then
  echo "Update der Installation in $ZIEL auf v$VERSION …"
  # Der Dienst aus dem Paket, nicht der installierte: Ein älterer kennt den Offline-Weg nicht.
  helfer=$(mktemp -d); trap 'rm -rf "$sig" "$helfer"' EXIT
  git -C "$helfer" init -q && git -C "$helfer" fetch -q "$PAKET/stand.bundle" "refs/tags/v$VERSION" \
    && git -C "$helfer" checkout -q FETCH_HEAD -- update-watcher.sh stand-auschecken.sh || abbruch "Der Stand im Paket ist nicht lesbar."
  if OFFLINE_PAKET="$PAKET" OFFLINE_VERSION="$VERSION" UPDATE_REPO="$ZIEL" EINMAL=1 bash "$helfer/update-watcher.sh"; then :; fi
  python3 -I - "$ZIEL/data/.update-status" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
gut = d.get("state") == "success"
print("Fertig, es läuft v" + str(d.get("version_after")) if gut else d.get("log") or "Das Update ist gescheitert.")
sys.exit(0 if gut else 1)
EOF
  systemctl try-restart exo-gateway-updater 2>/dev/null || true      # mit der neuen Fassung des Dienstes weiter
  exit 0
fi

[ ! -e "$ZIEL/docker-compose.yml" ] || abbruch "In $ZIEL liegt eine Installation ohne git. Dort lässt sich das Paket noch nicht einspielen."
echo "Neue Installation von v$VERSION in $ZIEL …"
mkdir -p "$ZIEL"
git -C "$ZIEL" init -q -b main
git -C "$ZIEL" remote add origin https://github.com/azitc-ac/EXO-Signature-Gateway.git
bash -c 'cd "$1" && git fetch -q "$2" "refs/tags/$3:refs/tags/$3" && git reset -q --hard "$3"' _ "$ZIEL" "$PAKET/stand.bundle" "v$VERSION"
docker load -i "$PAKET/bilder.tar.gz"
mkdir -p "$ZIEL/data" "$ZIEL/certs"
chown -R 1000:1000 "$ZIEL/data" "$ZIEL/certs" "$ZIEL/templates"
(cd "$ZIEL" && { docker compose version >/dev/null 2>&1 && docker compose up -d --no-build || docker-compose up -d --no-build; })
echo "Gestartet. Richte als Nächstes den Update-Dienst ein: sudo bash $ZIEL/install-update-watcher.sh"
echo "Danach geht es im Browser weiter: http://<Adresse dieses Hosts>/"
