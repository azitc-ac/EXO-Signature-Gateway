#!/bin/bash
# Checkt im Repository den Stand eines Update-Kanals aus — EINE Regel für
# Erstinstallation und Update:
#   - update-watcher.sh (Update-Knopf in der Oberfläche)
#   - deploy/azure/cloud-init.yaml (Azure-Vorlage, Marketplace, azure-vm-setup.ps1)
#
# Aufruf: stand-auschecken.sh <kanal> [<version>]
#   release  letztes Release-Tag (v*, nach Versionsnummer sortiert);
#            mit <version> genau dieses Tag (Rollback / gezielte Wahl)
#   nightly  Zweig `nightly` (täglich 23:59 Berlin der letzte grüne main-Stand,
#            .github/workflows/nightly.yml)
#   main     Entwicklungsstand
#   besitz   nichts auschecken, nur den Besitzer angleichen (Start des Update-Dienstes)
#
# Die Erstinstallation klont main. Ohne diesen Schritt bliebe sie dort, obwohl
# neue Installationen auf dem Kanal Stabil (release) stehen, und ihr erster
# Stand wäre keiner, den ein Release freigegeben hat. Steht die Regel hier im Repository,
# lässt sie sich ändern, ohne das Marketplace-Paket neu zertifizieren zu lassen.
set -euo pipefail

KANAL="${1:-}"
ZIEL="${2:-}"
REPO="${STAND_REPO:-$(cd "$(dirname "$0")" && pwd)}"
cd "$REPO"

# Der Update-Dienst läuft als root. Was git dabei anlegt, gehörte sonst root, und der Betreiber könnte im
# eigenen Ordner weder `git pull` noch `git status` ausführen. Nach jedem Lauf — auch einem gescheiterten —
# geht alles, was dem ausführenden Konto gehört, an den Besitzer des Ordners zurück: .git ganz, sonst nur
# versionierte Dateien und ihre Ordner. data/, certs/ und templates/ gehören dem Container und bleiben unberührt.
# Nicht `git` selbst als Besitzer starten: Liegt schon etwas von root im Ordner, scheiterte daran das Update.
besitz_angleichen() {
  local wir soll
  wir=$(id -u)
  soll=$(stat -c '%u:%g' "$REPO" 2>/dev/null) || return 0
  [ "${soll%%:*}" != "$wir" ] || return 0
  {
    find "$REPO/.git" -uid "$wir" -exec chown -h "$soll" {} + &&
    { git ls-files -z -- . ':!data' ':!certs' ':!templates'
      git ls-tree -r -d -z --name-only HEAD -- | grep -zvE '^(data|certs|templates)(/|$)' || true; } \
      | xargs -0 sh -c 'wir=$1; soll=$2; shift 2; [ $# -eq 0 ] || find "$@" -maxdepth 0 -uid "$wir" -exec chown -h "$soll" {} +' sh "$wir" "$soll"
  } 2>/dev/null || echo "WARNUNG: Besitzer der Dateien in $REPO nicht vollständig angeglichen"
  return 0
}
trap besitz_angleichen EXIT

if [ "$KANAL" = "besitz" ]; then
  exit 0                                  # der Abgleich läuft beim Beenden
elif [ "$KANAL" = "release" ]; then
  # --force: Ein Tag, das auf dem Server neu gesetzt wurde (etwa nach einer
  # Bereinigung der Historie), wird übernommen. Ohne --force weist git es mit
  # „would clobber existing tag“ ab, behält die alte Fassung und endet mit 1.
  # Scheitert der Abruf (Netz), gelten die vorhandenen Tags.
  git fetch --tags --force 2>&1 || echo "WARNUNG: git fetch --tags fehlgeschlagen — vorhandene Tags gelten"
  if [ -n "$ZIEL" ]; then
    TAG="v${ZIEL#v}"
    if ! git rev-parse "$TAG" >/dev/null 2>&1; then
      echo "FEHLER: Tag $TAG nicht gefunden (git fetch --tags ausgeführt)"
      exit 1
    fi
    git reset --hard "$TAG" 2>&1
    echo "→ Release $TAG ausgecheckt (gezielt gewählt — ggf. Rollback)"
  else
    LATEST=$(git tag -l 'v*' | grep -E '^v[0-9]+(\.[0-9]+)+$' | sort -V | tail -1)   # nie eine Beta
    if [ -z "$LATEST" ]; then echo "FEHLER: Keine Release-Tags gefunden"; exit 1; fi
    git reset --hard "$LATEST" 2>&1
    echo "→ Release $LATEST ausgecheckt"
  fi
elif [ "$KANAL" = "offline" ]; then
  # Stand aus einem Offline-Paket (git-Bündel), ohne Netz. $3 = Datei
  git fetch --force "$3" "refs/tags/v$ZIEL:refs/tags/v$ZIEL" 2>&1 || { echo "FEHLER: v$ZIEL ist nicht im Paket"; exit 1; }
  git reset --hard "v$ZIEL" 2>&1
  echo "→ Release v$ZIEL aus dem Offline-Paket ausgecheckt"
elif [ "$KANAL" = "nightly" ]; then
  git fetch origin nightly 2>&1 || { echo "FEHLER: Zweig nightly nicht gefunden"; exit 1; }
  git reset --hard origin/nightly 2>&1
  echo "→ Nightly-Stand ausgecheckt"
elif [ "$KANAL" = "main" ]; then
  # Beta ist der jüngste Stand, dessen Prüfungen bestanden sind: Zu ihm gehört das signierte Abbild. Nur wenn sich
  # dessen Liste nicht lesen lässt, gilt die Spitze von main.
  git fetch origin main 2>&1 || { echo "FEHLER: main nicht abrufbar"; exit 1; }
  stand=origin/main
  if geprueft=$(bash "$REPO/tools/abbild_holen.sh" stand 2>&1); then
    commit="${geprueft##* }"
    if ! git merge-base --is-ancestor "$commit" origin/main 2>/dev/null; then
      echo "WARNUNG: Der geprüfte Stand ${commit:0:8} liegt nicht auf main, es gilt die Spitze von main"
    elif git merge-base --is-ancestor "$commit" HEAD; then
      stand=HEAD                           # schon dort oder weiter; nie zurück
    else
      stand="$commit"
    fi
  else
    echo "Der geprüfte Beta-Stand ist nicht abrufbar ($geprueft), es gilt die Spitze von main"
  fi
  neu=$(git show "$stand:VERSION" | tr -d '[:space:]')
  if [ -n "$ZIEL" ] && [ "${ZIEL#v}" != "$neu" ]; then
    echo "FEHLER: Im Kanal Beta gibt es nur den jüngsten geprüften Stand, das ist v$neu und nicht v${ZIEL#v}"
    exit 1
  fi
  git reset --hard "$stand" 2>&1
  echo "→ Beta v$neu ausgecheckt"
else
  # Unbekannter Kanal: nicht still auf main ausweichen — das wäre der
  # experimentellste Stand, den niemand gewählt hat.
  echo "FEHLER: Unbekannter Kanal '$KANAL'"
  exit 1
fi
