#!/bin/bash
# Füllt die zweite Quelle für Updates nach einem fertigen Abbild (aufgerufen von .github/workflows/spiegel.yml).
#
#   tools/spiegel_lauf.sh lage   <stable|beta> <ordner>   holt und prüft IMAGE-DIGESTS; gibt weiter=ja|nein, version, commit, gateway, mta aus
#   tools/spiegel_lauf.sh paket  <amd64|arm64> <ordner>   ein Offline-Paket (VERSION, COMMIT, GATEWAY, MTA, SPIEGEL_SPEICHER)
#   tools/spiegel_lauf.sh senden <ordner>                 übergibt SPIEGEL und SPIEGEL.sig an die Webseite (WEBSITE_DISPATCH_TOKEN)
#
# Ein Name im Speicher wird nie überschrieben, und zweimal gebaut ist ein Paket nie gleich. Liegt es schon dort, wird deshalb
# dieses genommen und geprüft: So lässt sich ein abgebrochener Lauf wiederholen. Stabil-Pakete kommen vom Release.
set -euo pipefail
export LC_ALL=C
WURZEL="$(cd "$(dirname "$0")/.." && pwd)"
SCHLUESSEL="${SPIEGEL_SCHLUESSEL:-$WURZEL/tools/release-schluessel.pem}"
AB=1.19.0          # frühere Stabile kennen die Webseite als Quelle nicht
fehler() { echo "::error::$1" >&2; exit 1; }
fertig() { echo "::notice::$1" >&2; echo "weiter=nein"; exit 0; }

case "${1:-}" in
  lage)
    kanal=$2; ordner=$3
    [ -n "${SPIEGEL_SAS:-}" ] || fertig "SPIEGEL_SAS ist nicht gesetzt, die Webseite bekommt keine Pakete."
    [ -n "${WEBSITE_DISPATCH_TOKEN:-}" ] || fertig "WEBSITE_DISPATCH_TOKEN ist nicht gesetzt, die Webseite bekommt keine Pakete."
    case "$kanal" in
      beta) tag=beta-abbild ;;
      stable)
        tag=$(gh release view --json tagName -q .tagName)
        [[ "$tag" =~ ^v[0-9]+(\.[0-9]+)+$ ]] || fehler "$tag ist kein Stabil-Tag"
        [ "$(printf '%s\n' "$AB" "${tag#v}" | sort -V | head -1)" = "$AB" ] || fertig "$tag ist älter als v$AB und kommt nicht auf die Webseite." ;;
      *) fehler "Kanal '$kanal' ungültig" ;;
    esac
    mkdir -p "$ordner"; gh release download "$tag" -p IMAGE-DIGESTS -p IMAGE-DIGESTS.sig -D "$ordner"
    wert() { awk -v k="$1" '$1 == k { print $2; exit }' "$ordner/IMAGE-DIGESTS"; }
    version=$(wert version)
    sh "$WURZEL/tools/release_archiv.sh" pruefen-bilder "$ordner" "$SCHLUESSEL" "$version" >/dev/null || fehler "IMAGE-DIGESTS von $tag ist nicht gültig signiert"
    [ "$(wert kanal)" = "$kanal" ] || fehler "IMAGE-DIGESTS von $tag gehört nicht zum Kanal $kanal"
    if [ "$kanal" = beta ]; then commit=$(wert commit)
    else [ "v$version" = "$tag" ] || fehler "IMAGE-DIGESTS passt nicht zu $tag"; commit=$(git -C "$WURZEL" rev-parse --verify "refs/tags/$tag^{commit}"); fi
    # Dieselbe Fassung kann neu gebaut werden (Änderung nur an Tests oder Werkzeugen), dann mit anderen Abbildern. Wer sie
    # schon über die Webseite bekommt, hat davon nichts, und ein zweites Paket unter demselben Namen ist nicht erlaubt.
    pfad=beta; [ "$kanal" = beta ] || pfad=stabil
    dort=$(curl -fsS --max-time 30 "${WEBSEITE:-https://exogateway.zarenko.net/download}/$pfad/SPIEGEL" 2>/dev/null | awk '$1 == "version" { print $2; exit }') || dort=""
    [ "$dort" != "$version" ] || fertig "Die Webseite hat $version schon."
    [[ "$commit" =~ ^[0-9a-f]{40}$ ]] || fehler "IMAGE-DIGESTS von $tag nennt keinen Commit"
    printf 'weiter=ja\nversion=%s\ncommit=%s\ngateway=%s\nmta=%s\n' "$version" "$commit" "$(wert gateway)" "$(wert mta)"
    ;;
  paket)
    arch=$2; ordner=$3; name="exo-gateway-offline-$VERSION-$arch"; datei="$ordner/$name.tar"
    case "$VERSION" in *-beta.*) praefix=beta ;; *) praefix=stabil ;; esac
    adresse="${SPIEGEL_SPEICHER%/}/$praefix/$name.tar"; mkdir -p "$ordner"
    code=$(curl -sSI --connect-timeout 20 --max-time 60 -o /dev/null -w '%{http_code}' "$adresse") || code=000
    case "$code" in
      200) echo "$name.tar liegt schon im Speicher"; curl -fsS --max-time 1800 -o "$datei" "$adresse" ;;
      404) if [ "$praefix" = beta ]; then STAND="$COMMIT" bash "$WURZEL/tools/offline_paket.sh" "$VERSION" "$arch" "$GATEWAY" "$MTA" "$ordner"
           else gh release download "v$VERSION" -p "$name.tar" -D "$ordner"; fi ;;
      *) fehler "Der Speicher ist nicht erreichbar oder nicht öffentlich lesbar (HTTP $code): $adresse" ;;
    esac
    t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
    tar -xf "$datei" -C "$t" && sh "$WURZEL/tools/release_archiv.sh" pruefen "$t/$name" "$SCHLUESSEL" >/dev/null || fehler "$name.tar ist nicht gültig signiert"
    printf 'version %s\narch %s\ngateway %s\nmta %s\n' "$VERSION" "$arch" "$GATEWAY" "$MTA" | cmp -s - "$t/$name/paket.txt" \
      || fehler "$name.tar enthält andere Abbilder als das Release"
    echo "$name.tar geprüft"
    ;;
  senden)
    ordner=$2
    [ -n "${WEBSITE_DISPATCH_TOKEN:-}" ] || fehler "WEBSITE_DISPATCH_TOKEN fehlt"
    # Die Webseite nennt den Kanal wie ihren Ordner („stabil“), SPIEGEL wie das Gateway („stable“).
    case "$(awk '$1 == "kanal" { print $2; exit }' "$ordner/SPIEGEL")" in stable) kanal=stabil ;; beta) kanal=beta ;; *) fehler "SPIEGEL nennt keinen Kanal" ;; esac
    b64() { base64 < "$1" | tr -d '\n'; }          # ohne Zeilenumbrüche, die Webseite prüft streng
    t=$(mktemp); trap 'rm -f "$t"' EXIT
    printf '{"event_type":"gateway-spiegel","client_payload":{"kanal":"%s","spiegel_b64":"%s","sig_b64":"%s"}}' \
      "$kanal" "$(b64 "$ordner/SPIEGEL")" "$(b64 "$ordner/SPIEGEL.sig")" > "$t"
    # Das Token geht über stdin, in der Prozessliste stünde es offen.
    code=$(printf 'header = "Authorization: Bearer %s"\n' "$WEBSITE_DISPATCH_TOKEN" | curl -sS --max-time 60 -K - -o /dev/null -w '%{http_code}' -X POST \
      -H 'Accept: application/vnd.github+json' --data-binary "@$t" "${DISPATCH_URL:-https://api.github.com/repos/azitc-ac/exo-gateway-web/dispatches}") || code=000
    [ "$code" = 204 ] || fehler "Die Webseite nimmt die Liste nicht an (HTTP $code). Ist WEBSITE_DISPATCH_TOKEN abgelaufen?"
    echo "Liste an die Webseite übergeben ($kanal)"
    ;;
  *) echo "Aufruf: $0 lage | paket | senden (siehe Kopf)" >&2; exit 2 ;;
esac
