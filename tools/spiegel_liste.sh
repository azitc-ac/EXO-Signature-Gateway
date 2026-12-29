#!/bin/bash
# Signierte Liste für die Webseite (zweite Quelle für Updates, tools/spiegel_holen.sh).
#
#   tools/spiegel_liste.sh schreiben <ordner> <version> <commit> <adresse-des-speichers> <paket.tar> [<paket.tar>]
#       SPIEGEL: version, kanal, commit, stand (UTC) und je Paket „paket-<arch> <adresse> <sha256> <bytes>“
#   tools/spiegel_liste.sh signieren <ordner>               (Schlüssel in RELEASE_SIGNING_KEY) → SPIEGEL.sig
#   tools/spiegel_liste.sh pruefen   <ordner> <schluessel.pem>
set -euo pipefail
befehl="${1:-}"; ordner="${2:-}"
case "$befehl" in
  schreiben)
    version=$3; commit=$4; speicher=${5%/}; shift 5
    case "$version" in *-beta.*) kanal=beta; praefix=beta ;; *) kanal=stable; praefix=stabil ;; esac
    [[ "$version" =~ ^[0-9]+(\.[0-9]+)+(-beta\.[0-9]+)?$ && "$commit" =~ ^[0-9a-f]{40}$ && $# -ge 1 ]] || { echo "Angaben ungültig" >&2; exit 1; }
    mkdir -p "$ordner"
    { printf 'version %s\nkanal %s\ncommit %s\nstand %s\n' "$version" "$kanal" "$commit" "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
      for p in "$@"; do
        n=$(basename "$p"); arch=${n%.tar}; arch=${arch##*-}
        [ "$n" = "exo-gateway-offline-$version-$arch.tar" ] || { echo "$n gehört nicht zu v$version" >&2; exit 1; }
        printf 'paket-%s %s/%s/%s %s %s\n' "$arch" "$speicher" "$praefix" "$n" "$(sha256sum "$p" | cut -d' ' -f1)" "$(wc -c < "$p" | tr -d ' ')"
      done; } > "$ordner/SPIEGEL"
    ;;
  signieren)
    [ -n "${RELEASE_SIGNING_KEY:-}" ] || { echo "RELEASE_SIGNING_KEY fehlt, ohne Signatur keine Liste" >&2; exit 1; }
    k=$(mktemp); trap 'rm -f "$k"' EXIT; chmod 600 "$k"; printf '%s\n' "$RELEASE_SIGNING_KEY" > "$k"
    openssl pkeyutl -sign -rawin -inkey "$k" -in "$ordner/SPIEGEL" | base64 | tr -d '\n' > "$ordner/SPIEGEL.sig"; echo >> "$ordner/SPIEGEL.sig"
    ;;
  pruefen)
    s=$(mktemp); trap 'rm -f "$s"' EXIT; base64 -d "$ordner/SPIEGEL.sig" > "$s"
    openssl pkeyutl -verify -pubin -inkey "$3" -rawin -in "$ordner/SPIEGEL" -sigfile "$s" >/dev/null 2>&1 || { echo "FEHLER: Signatur ungültig" >&2; exit 1; }
    echo OK
    ;;
  *) echo "Aufruf: $0 schreiben | signieren | pruefen (siehe Kopf)" >&2; exit 1 ;;
esac
