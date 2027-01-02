#!/bin/sh
# Signierte Digest-Liste einer Beta zusätzlich unter eigenem Namen ablegen: IMAGE-DIGESTS-<version> und .sig.
# Nie überschreiben. Liegt die Datei schon am Release und gleicht sie der neuen, geht es weiter (Wiederholungslauf);
# weicht sie ab, bricht es ab: Eine Fassungsnummer bezeichnet genau einen Stand mit genau diesen Abbildern.
#
# Aufruf: tools/beta_digests_ablegen.sh <release-tag> <version> <ordner mit IMAGE-DIGESTS und .sig>
# Braucht gh (angemeldet). GH=… ersetzt den Befehl (Tests).
set -eu
TAG=$1 VERSION=$2 ORDNER=$3
GH=${GH:-gh}
case "$VERSION" in
  *[!0-9A-Za-z.-]*|"") echo "Fassung ungültig: $VERSION" >&2; exit 1 ;;
esac
# Die Liste muss zu dieser Fassung gehören, sonst trüge der Name eine falsche Aussage.
[ "$(awk '$1 == "version" { print $2; exit }' "$ORDNER/IMAGE-DIGESTS")" = "$VERSION" ] \
  || { echo "IMAGE-DIGESTS gehört nicht zu $VERSION" >&2; exit 1; }

arbeit=$(mktemp -d)
trap 'rm -rf "$arbeit"' EXIT
cp "$ORDNER/IMAGE-DIGESTS" "$arbeit/IMAGE-DIGESTS-$VERSION"
cp "$ORDNER/IMAGE-DIGESTS.sig" "$arbeit/IMAGE-DIGESTS-$VERSION.sig"

mkdir "$arbeit/da"
vorhanden=$("$GH" release view "$TAG" --json assets --jq '.assets[].name')
for name in "IMAGE-DIGESTS-$VERSION" "IMAGE-DIGESTS-$VERSION.sig"; do
  if printf '%s\n' "$vorhanden" | grep -qxF "$name"; then
    "$GH" release download "$TAG" -p "$name" -D "$arbeit/da"
    cmp -s "$arbeit/da/$name" "$arbeit/$name" \
      || { echo "$name liegt schon am Release und weicht ab. Nicht überschrieben." >&2; exit 1; }
    echo "$name liegt schon da und ist gleich."
  else
    "$GH" release upload "$TAG" "$arbeit/$name"
    echo "$name abgelegt."
  fi
done
