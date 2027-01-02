#!/bin/bash
# Holt das fertige Abbild eines Releases oder des Beta-Stands von ghcr.io, prüft es gegen die signierte Digest-Liste und gibt ihm die
# lokalen Namen, die docker-compose.yml verwendet (exo-signature-gateway:latest, exo-signature-gateway-mta:latest).
#
#   tools/abbild_holen.sh <version> [stable|beta]
#
#   tools/abbild_holen.sh stand [<version>]
#       nur prüfen und „<version> <commit>“ des geprüften Beta-Stands ausgeben (stand-auschecken.sh), ohne docker.
#       Mit <version> der Stand genau dieser Beta (benannte Liste IMAGE-DIGESTS-<version>), sonst der jüngste.
#
# Beta mit Fassung: zuerst die benannte Liste IMAGE-DIGESTS-<version> samt .sig, die jede Beta behält. Fehlt sie
# (Betas vor ihrer Einführung), gilt IMAGE-DIGESTS; dessen Fassung muss dann stimmen. Geprüft wird beides gleich.
#
#   tools/abbild_holen.sh liste <version>
#       nur prüfen, ob das Stabil-Release v<version> veröffentlicht ist und seine Liste gültig signiert (stand-auschecken.sh
#       im Kanal Beta), ohne docker. Ein Tag allein ist noch keine Freigabe: Bis zum Veröffentlichen fehlt die Liste.
#
# Exit 0: beide Abbilder liegen unter den lokalen Namen bereit → `docker compose up -d --no-build`.
# Exit 1: nichts verändert oder unvollständig → der Aufrufer baut lokal (`docker compose up -d --build`).
#
# Vertrauen: Gezogen wird NUR nach Digest, und der Digest steht in IMAGE-DIGESTS, signiert (Ed25519) mit demselben
# Schlüssel wie das Download-Archiv (tools/release-schluessel.pem). Ein Tag auf ghcr.io allein ist nie maßgeblich.
set -euo pipefail

VERSION="${1:-}"
KANAL="${2:-stable}"
NUR_STAND=""; NUR_LISTE=""
BENANNT=""
if [ "$VERSION" = stand ]; then
  NUR_STAND=ja; KANAL=beta
  if [ -n "${2:-}" ]; then VERSION="$2"; BENANNT=ja; else VERSION=0.0; fi
fi
[ -n "$NUR_STAND" ] || [ "$KANAL" != beta ] || BENANNT=ja
if [ "$VERSION" = liste ]; then NUR_LISTE=ja; VERSION="${2:-}"; KANAL=stable; fi
[[ "$VERSION" =~ ^[0-9]+(\.[0-9]+)+(-beta\.[0-9]+)?$ && "$KANAL" =~ ^(stable|beta)$ ]] || { echo "Aufruf: $0 <version> [stable|beta] (z. B. 1.17.10)" >&2; exit 1; }
if [ "$KANAL" = beta ]; then EINTRAG=beta-abbild; else EINTRAG="v$VERSION"; fi

REPO="$(cd "$(dirname "$0")/.." && pwd)"
SCHLUESSEL="${ABBILD_SCHLUESSEL:-$REPO/tools/release-schluessel.pem}"
BASIS="${ABBILD_BASIS:-https://github.com/azitc-ac/EXO-Signature-Gateway/releases/download}/$EINTRAG"
REGISTRY="${ABBILD_REGISTRY:-ghcr.io/azitc-ac}"
DOCKER="${DOCKER:-docker}"

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

# Ohne curl (schlanke Hosts) lädt python3, das der Update-Dienst ohnehin braucht. Geprüft wird danach in jedem Fall die Signatur.
holen() {
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL --max-time 60 -o "$tmp/$1" "$BASIS/$1"
  elif command -v python3 >/dev/null 2>&1; then
    timeout 60 python3 -I -c '
import shutil, sys, urllib.request
try:
    with urllib.request.urlopen(sys.argv[1], timeout=30) as quelle, open(sys.argv[2], "wb") as ziel:
        shutil.copyfileobj(quelle, ziel)
except Exception as e:
    sys.exit("python3: %s" % e)
' "$BASIS/$1" "$tmp/$1"
  else
    echo "Weder curl noch python3 vorhanden" >&2
    return 1
  fi
}
if [ -n "$BENANNT" ] && holen "IMAGE-DIGESTS-$VERSION" 2>/dev/null && holen "IMAGE-DIGESTS-$VERSION.sig" 2>/dev/null; then
  mv "$tmp/IMAGE-DIGESTS-$VERSION" "$tmp/IMAGE-DIGESTS"
  mv "$tmp/IMAGE-DIGESTS-$VERSION.sig" "$tmp/IMAGE-DIGESTS.sig"
else
  holen IMAGE-DIGESTS     || { echo "IMAGE-DIGESTS zu v$VERSION nicht abrufbar (kein fertiges Abbild?)" >&2; exit 1; }
  holen IMAGE-DIGESTS.sig || { echo "IMAGE-DIGESTS.sig zu v$VERSION nicht abrufbar" >&2; exit 1; }
fi

base64 -d "$tmp/IMAGE-DIGESTS.sig" > "$tmp/sig" 2>/dev/null || { echo "IMAGE-DIGESTS.sig ist kein base64" >&2; exit 1; }
openssl pkeyutl -verify -pubin -inkey "$SCHLUESSEL" -rawin -in "$tmp/IMAGE-DIGESTS" -sigfile "$tmp/sig" >/dev/null 2>&1 \
  || { echo "Signatur von IMAGE-DIGESTS ungültig — Abbild wird nicht verwendet" >&2; exit 1; }

# Format: je Zeile "<schluessel> <wert>": version, kanal, gateway, mta (Digest sha256:<64 hex>)
wert() { awk -v k="$1" '$1 == k { print $2; exit }' "$tmp/IMAGE-DIGESTS"; }
[ -z "$NUR_STAND" ] || [ -n "$BENANNT" ] || VERSION=$(wert version)
[ "$(wert version)" = "$VERSION" ] || { echo "IMAGE-DIGESTS gehört zu Fassung '$(wert version)', nicht zu $VERSION" >&2; exit 1; }
# Eine Beta kann heißen wie eine spätere Korrektur der Stable: Die Liste des einen Kanals gilt nicht für den anderen.
# Listen ohne diese Zeile stammen von Stabil-Releases vor ihrer Einführung.
k=$(wert kanal)
[ "${k:-stable}" = "$KANAL" ] || { echo "IMAGE-DIGESTS gehört zum Kanal '$k', nicht zu '$KANAL'" >&2; exit 1; }
if [ -n "$NUR_LISTE" ]; then
  echo "$VERSION"
  exit 0
fi
if [ -n "$NUR_STAND" ]; then
  commit=$(wert commit)
  [[ "$commit" =~ ^[0-9a-f]{40}$ ]] || { echo "IMAGE-DIGESTS nennt keinen Commit" >&2; exit 1; }
  echo "$VERSION $commit"
  exit 0
fi
gw=$(wert gateway); mta=$(wert mta)
for d in "$gw" "$mta"; do
  [[ "$d" =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "Ungültiger Digest in IMAGE-DIGESTS: '$d'" >&2; exit 1; }
done

"$DOCKER" pull "$REGISTRY/exo-signature-gateway@$gw"      >&2 || { echo "Abbild des Gateways nicht ladbar" >&2; exit 1; }
"$DOCKER" pull "$REGISTRY/exo-signature-gateway-mta@$mta" >&2 || { echo "Abbild des Direktversand-MTA nicht ladbar" >&2; exit 1; }
"$DOCKER" tag "$REGISTRY/exo-signature-gateway@$gw"      exo-signature-gateway:latest
"$DOCKER" tag "$REGISTRY/exo-signature-gateway-mta@$mta" exo-signature-gateway-mta:latest
echo "Fertiges Abbild v$VERSION von ghcr.io verwendet ($gw)"
