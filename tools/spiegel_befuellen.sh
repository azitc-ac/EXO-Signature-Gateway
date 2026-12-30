#!/bin/bash
# Lädt die Pakete eines Stands in den Speicher der Webseite (zweite Quelle für Updates) und prüft sie von außen.
#
#   tools/spiegel_befuellen.sh <ordner> <schluessel.pem>
#
# <ordner> enthält SPIEGEL, SPIEGEL.sig (tools/spiegel_liste.sh) und die darin genannten Pakete. Das Schreibrecht steht in
# SPIEGEL_SAS (Azure Blob Storage, nur „anlegen“). Reihenfolge: Signatur prüfen, hochladen, ohne Anmeldung wieder laden und
# vergleichen. Erst wenn das hier „OK“ sagt, darf SPIEGEL auf die Webseite: Sonst verwiese sie auf ein Paket, das fehlt.
# Ein Name wird nie überschrieben. Liegt dort schon dasselbe Paket, zählt das als hochgeladen, ein anderes ist ein Fehler.
set -euo pipefail
ordner="${1:?Ordner fehlt}"; schluessel="${2:?Schlüssel fehlt}"; hier="$(cd "$(dirname "$0")" && pwd)"
[ -n "${SPIEGEL_SAS:-}" ] || { echo "SPIEGEL_SAS fehlt" >&2; exit 1; }
bash "$hier/spiegel_liste.sh" pruefen "$ordner" "$schluessel" >/dev/null

summe_von_aussen() {   # $1 = Adresse → SHA-256, ohne Anmeldung geladen; leer, wenn es dort nichts gibt
  local t; t=$(mktemp)
  if curl -fsSL --max-time 1800 -o "$t" "$1" 2>/dev/null; then sha256sum "$t" | cut -d' ' -f1; fi
  rm -f "$t"
}

anzahl=0
while read -r schluesselwort adresse summe bytes; do
  case "$schluesselwort" in paket-*) typ=application/x-tar ;; aenderungen) typ="text/markdown; charset=utf-8" ;; *) continue ;; esac
  datei="$ordner/$(basename "$adresse")"
  [ -f "$datei" ] && [ "$(sha256sum "$datei" | cut -d' ' -f1)" = "$summe" ] && [ "$(wc -c < "$datei" | tr -d ' ')" = "$bytes" ] \
    || { echo "FEHLER: $(basename "$adresse") fehlt oder passt nicht zur Liste" >&2; exit 1; }
  # Erst nachsehen: Auf einen vorhandenen Namen antwortet der Speicher mit 403 (das Recht „anlegen“ reicht nicht zum
  # Überschreiben), das wäre von einem abgelaufenen Schreibrecht nicht zu unterscheiden.
  dort=$(summe_von_aussen "$adresse")
  if [ -n "$dort" ]; then
    [ "$dort" = "$summe" ] || { echo "FEHLER: Unter $(basename "$adresse") liegt schon ein anderes Paket, es passt nicht zur Liste" >&2; exit 1; }
    echo "$(basename "$adresse"): lag schon dort, von außen geprüft"; anzahl=$((anzahl + 1)); continue
  fi
  # Die Adresse mit dem Schreibrecht geht über stdin: In der Prozessliste wäre sie für jeden auf dem Rechner lesbar.
  code=$(printf 'url = "%s?%s"\n' "$adresse" "${SPIEGEL_SAS#\?}" | curl -sS --max-time 3600 -K - -o /dev/null -w '%{http_code}' -T "$datei" \
           -H 'x-ms-blob-type: BlockBlob' -H 'x-ms-version: 2022-11-02' -H 'If-None-Match: *' -H "Content-Type: $typ" 2>/dev/null) || code="${code:-000}"
  case "$code" in
    201) ;;
    403) echo "FEHLER: Der Speicher lehnt das Schreiben ab (HTTP 403). Ist das Schreibrecht abgelaufen?" >&2; exit 1 ;;
    *) echo "FEHLER: Hochladen gescheitert (HTTP $code): $(basename "$adresse")" >&2; exit 1 ;;
  esac
  [ "$(summe_von_aussen "$adresse")" = "$summe" ] \
    || { echo "FEHLER: Von außen geladen passt $(basename "$adresse") nicht zur Liste" >&2; exit 1; }
  echo "$(basename "$adresse"): hochgeladen, von außen geprüft"
  anzahl=$((anzahl + 1))
done < "$ordner/SPIEGEL"
[ "$anzahl" -gt 0 ] || { echo "FEHLER: Die Liste nennt kein Paket" >&2; exit 1; }
echo OK
