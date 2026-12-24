#!/bin/bash
# Baut das Offline-Paket eines Releases (aufgerufen von .github/workflows/abbild.yml).
#
#   tools/offline_paket.sh <version> <amd64|arm64> <digest-gateway> <digest-mta> <zielordner>
#
# Ergebnis: <zielordner>/exo-gateway-offline-<version>-<arch>.tar mit beiden Abbildern, dem Stand als git-Bündel und
# offline-einspielen.sh. SHA256SUMS darin ist mit RELEASE_SIGNING_KEY signiert (tools/release_archiv.sh signieren).
# `docker save` verliert den Digest der Registry, deshalb wird nach Digest geholt und danach die Datei signiert.
set -euo pipefail

VERSION="$1"; ARCH="$2"; GW="$3"; MTA="$4"; AUS="$5"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
REGISTRY="${ABBILD_REGISTRY:-ghcr.io/azitc-ac}"
[ -n "${RELEASE_SIGNING_KEY:-}" ] || { echo "RELEASE_SIGNING_KEY fehlt, ohne Signatur kein Paket" >&2; exit 1; }
name="exo-gateway-offline-$VERSION-$ARCH"
bau=$(mktemp -d); trap 'rm -rf "$bau"' EXIT
mkdir -p "$bau/$name" "$AUS"

docker pull --platform "linux/$ARCH" "$REGISTRY/exo-signature-gateway@$GW"
docker pull --platform "linux/$ARCH" "$REGISTRY/exo-signature-gateway-mta@$MTA"
docker tag "$REGISTRY/exo-signature-gateway@$GW" exo-signature-gateway:latest
docker tag "$REGISTRY/exo-signature-gateway-mta@$MTA" exo-signature-gateway-mta:latest
docker save exo-signature-gateway:latest exo-signature-gateway-mta:latest | gzip -c > "$bau/$name/bilder.tar.gz"

git -C "$REPO" bundle create -q "$bau/$name/stand.bundle" "v$VERSION"
git -C "$REPO" show "v$VERSION:offline-einspielen.sh" > "$bau/$name/offline-einspielen.sh"
git -C "$REPO" show "v$VERSION:tools/release-schluessel.pem" > "$bau/$name/release-schluessel.pem"
printf 'version %s\narch %s\ngateway %s\nmta %s\n' "$VERSION" "$ARCH" "$GW" "$MTA" > "$bau/$name/paket.txt"

(cd "$bau/$name" && sha256sum bilder.tar.gz stand.bundle paket.txt offline-einspielen.sh release-schluessel.pem > SHA256SUMS)
sh "$REPO/tools/release_archiv.sh" signieren "$bau/$name"
tar -C "$bau" -cf "$AUS/$name.tar" "$name"
echo "$AUS/$name.tar"
