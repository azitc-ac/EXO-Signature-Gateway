#!/bin/sh
# Release-Archiv für den Download-Spiegel: bauen und prüfen.
#
#   tools/release_archiv.sh bauen  <git-ref> <zielordner>
#       exo-gateway-<VERSION>.tar.gz (git archive, Präfix exo-gateway-<VERSION>/)
#       und SHA256SUMS. VERSION aus der Datei VERSION des Stands <git-ref>.
#   tools/release_archiv.sh pruefen <ordner> <oeffentlicher-schluessel.pem>
#       erst die Signatur SHA256SUMS.sig über SHA256SUMS, dann die Prüfsummen.
#
# Signatur: Ed25519 über die Bytes von SHA256SUMS, base64. Geprüft wird nur mit openssl (>= 3.0) und
# coreutils, damit es auf einem Host ohne Python-Pakete läuft.
#   tools/release_archiv.sh signieren <ordner>      (Schlüssel in RELEASE_SIGNING_KEY)
#   tools/release_archiv.sh anstossen <kanal> <version>  (WEBSITE_DISPATCH_TOKEN)
#   tools/release_archiv.sh bilder <ordner> <version> <digest-gateway> <digest-mta>
#       schreibt IMAGE-DIGESTS (Zeilen „version“, „gateway“, „mta“) für .github/workflows/abbild.yml;
#       signieren-bilder <ordner> signiert sie (IMAGE-DIGESTS.sig), pruefen-bilder <ordner> <pem> <version> prüft.
# Aufgerufen von .github/workflows/archiv.yml und nightly.yml.
set -eu

befehl=${1:-}
case "$befehl" in
  bauen)
    ref=$2; ziel=$3
    version=$(git show "$ref:VERSION" | tr -d '[:space:]')
    case "${version%-beta.*}" in          # Nightly-Stände heißen X.Y.0-beta.N
      *[!0-9.]*|"") echo "FEHLER: VERSION '$version' ungültig" >&2; exit 1 ;;
    esac
    case "$version" in
      *-beta.*[!0-9]*|*-beta.) echo "FEHLER: VERSION '$version' ungültig" >&2; exit 1 ;;
    esac
    mkdir -p "$ziel"
    name="exo-gateway-$version.tar.gz"
    git archive --format=tar.gz --prefix="exo-gateway-$version/" -o "$ziel/$name" "$ref"
    (cd "$ziel" && sha256sum "$name" > SHA256SUMS)
    echo "$version"
    ;;
  signieren)
    # Ed25519 über SHA256SUMS mit dem Schlüssel aus RELEASE_SIGNING_KEY (PEM).
    # Ohne Schlüssel kein Asset: Fehler statt unsignierter Veröffentlichung.
    ordner=$2
    [ -n "${RELEASE_SIGNING_KEY:-}" ] || { echo "::error::RELEASE_SIGNING_KEY fehlt — ohne Signatur kein Asset" >&2; exit 1; }
    k=$(mktemp)
    trap 'rm -f "$k"' EXIT
    chmod 600 "$k"
    printf '%s\n' "$RELEASE_SIGNING_KEY" > "$k"
    openssl pkeyutl -sign -rawin -inkey "$k" -in "$ordner/SHA256SUMS" | base64 -w0 > "$ordner/SHA256SUMS.sig"
    echo >> "$ordner/SHA256SUMS.sig"
    ;;
  pruefen)
    ordner=$2; schluessel=$3
    [ -f "$ordner/SHA256SUMS" ] || { echo "FEHLER: SHA256SUMS fehlt" >&2; exit 1; }
    [ -f "$ordner/SHA256SUMS.sig" ] || { echo "FEHLER: SHA256SUMS.sig fehlt" >&2; exit 1; }
    sig=$(mktemp)
    trap 'rm -f "$sig"' EXIT
    base64 -d "$ordner/SHA256SUMS.sig" > "$sig" 2>/dev/null \
      || { echo "FEHLER: SHA256SUMS.sig ist kein base64" >&2; exit 1; }
    openssl pkeyutl -verify -pubin -inkey "$schluessel" -rawin \
        -in "$ordner/SHA256SUMS" -sigfile "$sig" >/dev/null 2>&1 \
      || { echo "FEHLER: Signatur ungültig" >&2; exit 1; }
    [ -s "$ordner/SHA256SUMS" ] || { echo "FEHLER: SHA256SUMS leer" >&2; exit 1; }
    (cd "$ordner" && sha256sum -c --strict SHA256SUMS >/dev/null 2>&1) \
      || { echo "FEHLER: Prüfsumme stimmt nicht" >&2; exit 1; }
    echo "OK"
    ;;
  anstossen)
    # repository_dispatch an die Website. Fehlt WEBSITE_DISPATCH_TOKEN: Hinweis,
    # Erfolg. Ist er da und GitHub antwortet nicht 204 (abgelaufen, 401/403):
    # Fehler — ein Token läuft spätestens nach einem Jahr ab, das soll man sehen.
    kanal=$2; version=$3
    if [ -z "${WEBSITE_DISPATCH_TOKEN:-}" ]; then
      echo "::notice::WEBSITE_DISPATCH_TOKEN nicht gesetzt — Website wird nicht angestoßen"
      exit 0
    fi
    url=${DISPATCH_URL:-https://api.github.com/repos/azitc-ac/exo-gateway-web/dispatches}
    code=$(curl -sS -o /dev/null -w '%{http_code}' -X POST \
      -H "Authorization: Bearer $WEBSITE_DISPATCH_TOKEN" \
      -H "Accept: application/vnd.github+json" \
      -d "{\"event_type\":\"gateway-release\",\"client_payload\":{\"kanal\":\"$kanal\",\"version\":\"$version\"}}" \
      "$url") || code=000
    if [ "$code" != 204 ]; then
      echo "::error::Website-Anstoß fehlgeschlagen (HTTP $code) — WEBSITE_DISPATCH_TOKEN abgelaufen oder ohne Recht?" >&2
      exit 1
    fi
    echo "Website angestoßen ($kanal $version)"
    ;;
  bilder)
    ordner=$2; version=$3; gw=$4; mta=$5
    case "$version" in *[!0-9.]*|"") echo "FEHLER: Version '$version' ungültig" >&2; exit 1 ;; esac
    for d in "$gw" "$mta"; do
      case "$d" in sha256:????????????????????????????????????????????????????????????????) ;;
        *) echo "FEHLER: Digest '$d' ungültig" >&2; exit 1 ;; esac
    done
    mkdir -p "$ordner"
    printf 'version %s\ngateway %s\nmta %s\n' "$version" "$gw" "$mta" > "$ordner/IMAGE-DIGESTS"
    ;;
  signieren-bilder)
    ordner=$2
    [ -n "${RELEASE_SIGNING_KEY:-}" ] || { echo "::error::RELEASE_SIGNING_KEY fehlt — ohne Signatur kein Abbild-Eintrag" >&2; exit 1; }
    k=$(mktemp)
    trap 'rm -f "$k"' EXIT
    chmod 600 "$k"
    printf '%s\n' "$RELEASE_SIGNING_KEY" > "$k"
    openssl pkeyutl -sign -rawin -inkey "$k" -in "$ordner/IMAGE-DIGESTS" | base64 -w0 > "$ordner/IMAGE-DIGESTS.sig"
    echo >> "$ordner/IMAGE-DIGESTS.sig"
    ;;
  pruefen-bilder)
    ordner=$2; schluessel=$3; version=$4
    sig=$(mktemp)
    trap 'rm -f "$sig"' EXIT
    base64 -d "$ordner/IMAGE-DIGESTS.sig" > "$sig" 2>/dev/null || { echo "FEHLER: IMAGE-DIGESTS.sig ist kein base64" >&2; exit 1; }
    openssl pkeyutl -verify -pubin -inkey "$schluessel" -rawin -in "$ordner/IMAGE-DIGESTS" -sigfile "$sig" >/dev/null 2>&1 \
      || { echo "FEHLER: Signatur ungültig" >&2; exit 1; }
    grep -qx "version $version" "$ordner/IMAGE-DIGESTS" || { echo "FEHLER: Fassung passt nicht" >&2; exit 1; }
    echo "OK"
    ;;
  *)
    echo "Aufruf: $0 bauen <ref> <ziel> | signieren <ordner> | pruefen <ordner> <schluessel.pem> | anstossen <kanal> <version> | bilder … | signieren-bilder <ordner> | pruefen-bilder <ordner> <schluessel.pem> <version>" >&2
    exit 2
    ;;
esac
