#!/bin/bash
# Baut das Offline-Paket eines Releases (aufgerufen von .github/workflows/abbild.yml).
#
#   tools/offline_paket.sh <version> <amd64|arm64> <digest-gateway> <digest-mta> <zielordner>
#
# Ergebnis: <zielordner>/exo-gateway-offline-<version>-<arch>.tar mit beiden Abbildern, dem Stand als git-Bündel und
# offline-einspielen.sh. SHA256SUMS darin ist mit RELEASE_SIGNING_KEY signiert (tools/release_archiv.sh signieren).
# Eine Beta hat kein Tag: Dann gilt der Commit in STAND, im Bündel liegt er als Zweig „stand“. ABBILD_LOKAL=ja nimmt die
# Abbilder, die schon als :latest auf diesem Rechner liegen, statt sie nach Digest zu holen.
# `docker save` verliert den Digest der Registry, deshalb wird nach Digest geholt und danach die Datei signiert.
set -euo pipefail

VERSION="$1"; ARCH="$2"; GW="$3"; MTA="$4"; AUS="$5"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
REGISTRY="${ABBILD_REGISTRY:-ghcr.io/azitc-ac}"
[ -n "${RELEASE_SIGNING_KEY:-}" ] || { echo "RELEASE_SIGNING_KEY fehlt, ohne Signatur kein Paket" >&2; exit 1; }
name="exo-gateway-offline-$VERSION-$ARCH"
bau=$(mktemp -d); trap 'rm -rf "$bau"' EXIT
mkdir -p "$bau/$name" "$AUS"

if [ "${ABBILD_LOKAL:-nein}" != ja ]; then
  docker pull --platform "linux/$ARCH" "$REGISTRY/exo-signature-gateway@$GW"
  docker pull --platform "linux/$ARCH" "$REGISTRY/exo-signature-gateway-mta@$MTA"
  docker tag "$REGISTRY/exo-signature-gateway@$GW" exo-signature-gateway:latest
  docker tag "$REGISTRY/exo-signature-gateway-mta@$MTA" exo-signature-gateway-mta:latest
fi
# Nach Digest geholt trägt der Name die Liste aller Architekturen. Ohne --platform sucht ein Docker mit containerd-Speicher
# auch die nicht geholten und bricht ab. Docker vor 28 kennt die Angabe nicht und speichert nur, was da ist.
case "$(docker save --help 2>/dev/null || true)" in *--platform*) nur="--platform linux/$ARCH" ;; *) nur="" ;; esac
# shellcheck disable=SC2086
docker save $nur exo-signature-gateway:latest exo-signature-gateway-mta:latest | gzip -c > "$bau/$name/bilder.tar.gz"

case "$VERSION" in
  *-beta.*)
    stand=$(git -C "$REPO" rev-parse "${STAND:?Eine Beta braucht den Commit in STAND}^{commit}")
    [ "$(git -C "$REPO" show "$stand:VERSION" | tr -d '[:space:]')" = "$VERSION" ] || { echo "$stand ist nicht v$VERSION" >&2; exit 1; }
    git clone -q --bare "$REPO" "$bau/g"; git -C "$bau/g" update-ref refs/heads/stand "$stand"
    git -C "$bau/g" bundle create -q "$bau/$name/stand.bundle" refs/heads/stand ;;
  *)
    stand="v$VERSION"; git -C "$REPO" bundle create -q "$bau/$name/stand.bundle" "$stand" ;;
esac
git -C "$REPO" show "$stand:offline-einspielen.sh" > "$bau/$name/offline-einspielen.sh"
git -C "$REPO" show "$stand:tools/release-schluessel.pem" > "$bau/$name/release-schluessel.pem"
printf 'version %s\narch %s\ngateway %s\nmta %s\n' "$VERSION" "$ARCH" "$GW" "$MTA" > "$bau/$name/paket.txt"

(cd "$bau/$name" && sha256sum bilder.tar.gz stand.bundle paket.txt offline-einspielen.sh release-schluessel.pem > SHA256SUMS)
sh "$REPO/tools/release_archiv.sh" signieren "$bau/$name"
tar -C "$bau" -cf "$AUS/$name.tar" "$name"
echo "$AUS/$name.tar"
