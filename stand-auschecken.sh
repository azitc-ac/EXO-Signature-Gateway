#!/bin/bash
# Checkt im Repository den Stand eines Update-Kanals aus — EINE Regel für
# Erstinstallation und Update:
#   - update-watcher.sh (Update-Knopf in der Oberfläche)
#   - deploy/azure/cloud-init.yaml (Azure-Vorlage, Marketplace, azure-vm-setup.ps1)
#
# Aufruf: stand-auschecken.sh <kanal> [<version>]
#   release  letztes Release-Tag (v*, nach Versionsnummer sortiert);
#            mit <version> genau dieses Tag, aber nie zurück auf eine ältere
#            als die laufende (außer auf das jüngste Release, etwa von einer Beta)
#   main     Beta: jüngster geprüfter Stand vom Zweig beta (nightly = alter Name für den Kanal);
#            mit SELBST_BAUEN=ja in der Umgebung der neueste, geprüft oder nicht;
#            mit <version> der Form X.Y.Z-beta.N genau diese Beta: Commit nur aus ihrer gültig signierten Liste und nur,
#            wenn er auf dem Zweig beta liegt; zurück auf eine ältere als die laufende nur mit ZURUECK=ja
#   besitz   nichts auschecken, nur den Besitzer angleichen (Start des Update-Dienstes)
#
# Die Erstinstallation klont den Standardzweig. Ohne diesen Schritt bliebe sie dort, obwohl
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

# Den Auftrag schreibt das Gateway in data/. Was er verlangen darf, entscheidet deshalb der Host.
# Der Zweig nightly wird nicht mehr gepflegt; ein Auftrag mit diesem Namen meint Beta.
[ "$KANAL" != "nightly" ] || KANAL=main
# Exit 0 nur, wenn $1 neuer ist als jede weitere Fassung; bei jedem Fehler 1. Reihenfolge wie update_core:
# 1.18.7 < 1.19.0-beta.1 < 1.19.0
neuer() {
  python3 -I - "$@" <<'PY'
import re, sys
def reihe(v):
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)(?:-beta\.(\d+))?", v)
    return (tuple(map(int, m[1].split("."))), m[2] is None, int(m[2] or 0)) if m else ((), False, 0)
sys.exit(0 if all(reihe(sys.argv[1]) > reihe(a) for a in sys.argv[2:]) else 1)
PY
}

if [ "$KANAL" = "besitz" ]; then
  exit 0                                  # der Abgleich läuft beim Beenden
elif [ "$KANAL" = "release" ]; then
  # --force: Ein Tag, das auf dem Server neu gesetzt wurde (etwa nach einer
  # Bereinigung der Historie), wird übernommen. Ohne --force weist git es mit
  # „would clobber existing tag“ ab, behält die alte Fassung und endet mit 1.
  # Scheitert der Abruf (Netz), gelten die vorhandenen Tags.
  git fetch --tags --force 2>&1 || echo "WARNUNG: git fetch --tags fehlgeschlagen — vorhandene Tags gelten"
  LATEST=$(git tag -l 'v*' | grep -E '^v[0-9]+(\.[0-9]+)+$' | sort -V | tail -1 || true)   # nie eine Beta
  if [ -n "$ZIEL" ]; then
    TAG="v${ZIEL#v}"
    if ! [[ "$TAG" =~ ^v[0-9]+(\.[0-9]+)+$ ]] || ! git rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then
      echo "FEHLER: Release $TAG nicht gefunden (git fetch --tags ausgeführt)"
      exit 1
    fi
    # Dieselbe Regel wie update_core.ziele: vorwärts immer, zurück nur auf das jüngste Release. Maßgeblich ist der
    # Stand im Repository, nicht, was der Auftrag über die laufende Fassung sagt.
    jetzt="v$(git show HEAD:VERSION 2>/dev/null | tr -d '[:space:]' || true)"
    if [ "$TAG" != "$LATEST" ] && [ "$TAG" != "$jetzt" ] \
       && [ "$(printf '%s\n' "$TAG" "$jetzt" | sort -V | tail -1)" = "$jetzt" ]; then
      echo "FEHLER: $TAG ist älter als der laufende Stand $jetzt. Zurück geht es nur auf das jüngste Release ($LATEST)."
      exit 1
    fi
    git reset --hard "$TAG" 2>&1
    echo "→ Release $TAG ausgecheckt (gezielt gewählt)"
  else
    if [ -z "$LATEST" ]; then echo "FEHLER: Keine Release-Tags gefunden"; exit 1; fi
    git reset --hard "$LATEST" 2>&1
    echo "→ Release $LATEST ausgecheckt"
  fi
elif [ "$KANAL" = "offline" ]; then
  # Stand aus einem Offline-Paket (git-Bündel), ohne Netz. $3 = Datei, $4 = erwarteter Commit (Paket der Webseite)
  if [[ "$ZIEL" == *-beta.* ]]; then
    git fetch --force "$3" refs/heads/stand 2>&1 || { echo "FEHLER: v$ZIEL ist nicht im Paket"; exit 1; }
    neu=$(git rev-parse FETCH_HEAD)
  else
    git fetch --force "$3" "refs/tags/v$ZIEL:refs/tags/v$ZIEL" 2>&1 || { echo "FEHLER: v$ZIEL ist nicht im Paket"; exit 1; }
    neu=$(git rev-parse "refs/tags/v$ZIEL^{commit}")
  fi
  if [ -n "${4:-}" ] && [ "$neu" != "$4" ]; then echo "FEHLER: Das Paket enthält einen anderen Stand als die Liste nennt"; exit 1; fi
  if [ "$(git show "$neu:VERSION" | tr -d '[:space:]')" != "$ZIEL" ]; then echo "FEHLER: Der Stand im Paket ist nicht v$ZIEL"; exit 1; fi
  git reset --hard "$neu" 2>&1
  echo "→ Release v$ZIEL aus dem Offline-Paket ausgecheckt"
elif [ "$KANAL" = "main" ] && [[ "${ZIEL#v}" =~ ^[0-9]+(\.[0-9]+)+-beta\.[0-9]+$ ]]; then
  # Benannte Beta: Der Commit kommt allein aus der signierten Liste dieser Fassung (tools/abbild_holen.sh stand <v>), nie
  # aus der Spitze des Zweigs. Auch mit SELBST_BAUEN: gebaut wird dann genau dieser Stand.
  ziel="${ZIEL#v}"
  git fetch origin +refs/heads/beta:refs/remotes/origin/beta 2>&1 || { echo "FEHLER: Der Zweig beta ist nicht abrufbar"; exit 1; }
  if ! geprueft=$(bash "$REPO/tools/abbild_holen.sh" stand "$ziel" 2>&1); then
    echo "FEHLER: Beta v$ziel ist für diese Fassung nicht verfügbar: Es gibt keine gültig signierte Liste dazu (${geprueft##*$'\n'}). Einzeln wählbar sind Betas ab 1.20.0-beta.52."
    exit 1
  fi
  commit="${geprueft##* }"
  if ! git merge-base --is-ancestor "$commit" origin/beta 2>/dev/null; then
    echo "FEHLER: Der Stand ${commit:0:8} von Beta v$ziel liegt nicht auf dem Zweig beta"
    exit 1
  fi
  if [ "$(git show "$commit:VERSION" 2>/dev/null | tr -d '[:space:]')" != "$ziel" ]; then
    echo "FEHLER: Der Stand ${commit:0:8} ist nicht v$ziel"
    exit 1
  fi
  jetzt=$(git show HEAD:VERSION 2>/dev/null | tr -d '[:space:]' || true)
  if [ -n "$jetzt" ] && neuer "$jetzt" "$ziel" && [ "${ZURUECK:-nein}" != ja ]; then
    echo "FEHLER: Beta v$ziel ist älter als der laufende Stand v$jetzt. Zurück geht es nur, wenn du es ausdrücklich verlangst."
    exit 1
  fi
  git reset --hard "$commit" 2>&1
  echo "→ Beta v$ziel ausgecheckt (gezielt gewählt)"
elif [ "$KANAL" = "main" ]; then
  # Beta ist der jüngste Stand, dessen Prüfungen bestanden sind: Zu ihm gehört das signierte Abbild. Nur wenn sich
  # dessen Liste nicht lesen lässt, gilt die Spitze des Zweigs. Der Kanal heißt intern weiter „main“, die Betas liegen
  # aber auf „beta“: Auf main bleibt eine Fassung liegen, die auch Gateways bis 1.17 als neuer erkennen.
  # Ziel ausdrücklich nennen: Ein Klon mit nur einem Zweig legte origin/beta sonst nicht an.
  git fetch origin +refs/heads/beta:refs/remotes/origin/beta 2>&1 || { echo "FEHLER: Der Zweig beta ist nicht abrufbar"; exit 1; }
  stand=origin/beta
  if [ "${SELBST_BAUEN:-nein}" = ja ]; then
    # Der Host baut selbst, ein geprüftes Abbild braucht es nicht: neuester Stand, aber nie zurück.
    echo "Auf diesem Rechner bauen ist eingestellt, es gilt der neueste Stand"
    if git merge-base --is-ancestor origin/beta HEAD; then stand=HEAD; fi
  elif geprueft=$(bash "$REPO/tools/abbild_holen.sh" stand 2>&1); then
    commit="${geprueft##* }"
    if ! git merge-base --is-ancestor "$commit" origin/beta 2>/dev/null; then
      echo "WARNUNG: Der geprüfte Stand ${commit:0:8} liegt nicht auf dem Zweig beta, es gilt dessen Spitze"
    elif git merge-base --is-ancestor "$commit" HEAD; then
      stand=HEAD                           # schon dort oder weiter; nie zurück
    else
      stand="$commit"
    fi
  else
    echo "Der geprüfte Beta-Stand ist nicht abrufbar ($geprueft), es gilt der neueste Stand"
  fi
  neu=$(git show "$stand:VERSION" | tr -d '[:space:]')
  # Ist die jüngste Stabil-Fassung neuer (1.20.0 folgt auf 1.20.0-beta.x), gilt ihr Tag — aber erst, wenn das Release
  # veröffentlicht ist und seine Liste gültig signiert (tools/abbild_holen.sh liste), auch beim Selbstbau: Ein Tag allein
  # ist noch keine Freigabe. Der Kanal bleibt Beta; das Abbild kommt dann aus der Liste des Stabil-Releases
  # (update-watcher.sh: Stand auf einem Stabil-Tag). Nie zurück.
  git fetch --tags --force 2>&1 || echo "WARNUNG: git fetch --tags fehlgeschlagen — vorhandene Tags gelten"
  STABIL=$(git tag -l 'v*' | grep -E '^v[0-9]+(\.[0-9]+)+$' | sort -V | tail -1 || true)
  jetzt=$(git show HEAD:VERSION 2>/dev/null | tr -d '[:space:]' || true)
  if [ -n "$STABIL" ] && neuer "${STABIL#v}" "$neu" "${jetzt:-0}"; then
    if freigabe=$(bash "$REPO/tools/abbild_holen.sh" liste "${STABIL#v}" 2>&1); then
      echo "Die Stabil-Fassung $STABIL ist neuer als die Beta v$neu, sie gilt"
      stand="refs/tags/$STABIL"; neu="${STABIL#v}"
    else
      echo "Die Stabil-Fassung $STABIL ist noch nicht freigegeben (${freigabe##*$'\n'}), sie gilt noch nicht"
    fi
  fi
  if [ -n "$jetzt" ] && neuer "$jetzt" "$neu"; then
    echo "Hier läuft schon v$jetzt, neuer als die Beta v$neu: es bleibt dabei"   # etwa auf einer Stabil-Fassung
    stand=HEAD; neu="$jetzt"
  fi
  if [ -n "$ZIEL" ] && [ "${ZIEL#v}" != "$neu" ]; then
    echo "FEHLER: Im Kanal Beta gibt es nur den jüngsten Stand, das ist v$neu und nicht v${ZIEL#v}"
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

# Daten liegen getrennt vom Programm (tools/daten_trennung.py): Nach dem Auschecken müssen die Verweise data, certs und
# templates noch stehen. Fehlt einer, wird er angelegt; hat git einen durch einen leeren Ordner ersetzt, ebenso. Ein Ordner
# mit Inhalt bleibt, wie er ist, und dann startet nichts: Sonst sähe das Gateway leere Daten. Vor dem Umzug tut das nichts.
# Die Kopie in .git/ legt der Update-Dienst an; sie gilt auch, wenn der ausgecheckte Stand das Werkzeug nicht mehr hat.
trennung="$REPO/.git/daten_trennung.py"; [ -f "$trennung" ] || trennung="$REPO/tools/daten_trennung.py"
if [ -f "$trennung" ]; then
  if ! erg=$(python3 -I "$trennung" verweise "$REPO" 2>&1); then
    echo "FEHLER: ${erg%%$'\n'*}"
    exit 1
  fi
  printf '%s\n' "$erg" | sed '$d'           # Satz und Hinweise; die letzte Zeile (JSON) ist für Programme
fi
