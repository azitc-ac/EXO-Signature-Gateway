#!/bin/bash
set -euo pipefail
REPO="$(cd "$(dirname "$0")" && pwd)"
TRIGGER=$REPO/data/.update-trigger
RESTART_TRIGGER=$REPO/data/.restart-trigger
STATUS=$REPO/data/.update-status
HEARTBEAT=$REPO/data/.update-heartbeat
HELFER_MARKE=$REPO/data/.update-helfer   # Stufe dieses Dienstes; die Oberfläche erkennt daran einen veralteten Dienst
HELFER_STUFE=2                            # 2 = liefert das Betriebssystem-Inventar (app/os_inventar_host.py)
INVENTAR_TAKT=4320                        # Durchläufe à 5 s = 6 Stunden

write_status() { printf "%s" "$1" > "$STATUS"; chown 1000:1000 "$STATUS" 2>/dev/null || true; }
write_heartbeat() {
  date -u +%Y-%m-%dT%H:%M:%SZ > "$HEARTBEAT"
  printf '%s\n' "$HELFER_STUFE" > "$HELFER_MARKE" 2>/dev/null || true
  chown 1000:1000 "$HEARTBEAT" "$HELFER_MARKE" 2>/dev/null || true
}

# Inventar des Hosts (Pakete, Kernel, Docker) für die Anzeige „Betriebssystem“. Nur lesende, feste Befehle;
# ein Fehler hier darf den Update-Dienst nie stören.
os_inventar_schreiben() {
  [ -f "$REPO/app/os_inventar_host.py" ] || return 0
  python3 -I "$REPO/app/os_inventar_host.py" "$REPO/data" >/dev/null 2>&1 || true
}

do_git_update() {
  # Die Regel je Kanal steht in stand-auschecken.sh — dieselbe, mit der die
  # Erstinstallation (cloud-init) ihren ersten Stand wählt.
  bash "$REPO/stand-auschecken.sh" "$CHANNEL" "${TARGET_VERSION:-}"
}

# Container nach dem Auschecken: im Kanal Stabil zuerst das fertige, signierte Abbild von ghcr.io (tools/abbild_holen.sh),
# sonst — Kanal, fehlendes Abbild, Netz, Signatur — wie bisher lokal bauen. Der Selbstbau ist der Rückfall.
container_aktualisieren() {
  local ver abbild_log
  ver=$(tr -d "[:space:]" < "$REPO/VERSION" 2>/dev/null || echo "")
  if [ "$CHANNEL" = "release" ] && [ -n "$ver" ] && [ -x "$REPO/tools/abbild_holen.sh" ] \
     && abbild_log=$(bash "$REPO/tools/abbild_holen.sh" "$ver" 2>&1); then
    echo "$abbild_log"
    cd "$REPO" && "${DC[@]}" up -d --no-build --remove-orphans
  else
    [ -n "${abbild_log:-}" ] && echo "Fertiges Abbild nicht verwendet: $abbild_log — Selbstbau"
    cd "$REPO" && "${DC[@]}" up -d --build --remove-orphans
  fi
}

export HOME="${HOME:-/root}"
git config --global --add safe.directory "$REPO" 2>/dev/null || true
# Von früheren Läufen als root angelegte Dateien dem Besitzer des Ordners zurückgeben. Der Dienst startet nach
# jedem Update neu; bestehende Installationen sind damit nach dem ersten Update in Ordnung.
bash "$REPO/stand-auschecken.sh" besitz || true

# Compose-Variante des HOSTS ermitteln: v2 ("docker compose") bevorzugt, sonst
# v1 ("docker-compose"). ⚠️ Der Watcher läuft als root; das v2-Plugin kann
# NUTZER-LOKAL liegen (~/.docker/cli-plugins) und für root fehlen — dann scheitert
# der Rebuild mit "unknown shorthand flag: 'd' in -d", obwohl "docker compose"
# im Login des Betreibers funktioniert. Daher Fallback auf v1 statt Abbruch.
if docker compose version >/dev/null 2>&1; then
  DC=(docker compose)
elif command -v docker-compose >/dev/null 2>&1; then
  DC=(docker-compose)
else
  echo "WARNUNG: weder 'docker compose' (v2) noch 'docker-compose' (v1) fuer Nutzer '$(id -un)' gefunden — Rebuild wird scheitern" >&2
  DC=(docker compose)
fi

# Veraltetes "running" vom letzten Absturz wegräumen
if python3 -c "import json,sys; d=json.load(open('$STATUS')); sys.exit(0 if d.get('state')=='running' else 1)" 2>/dev/null; then
  rm -f "$STATUS"
fi

write_heartbeat  # sofort beim Start schreiben, nicht erst nach 60s
os_inventar_schreiben

_hb_counter=0
while true; do
  _hb_counter=$(( _hb_counter + 1 ))
  if [ $(( _hb_counter % 12 )) -eq 0 ]; then write_heartbeat; fi
  if [ $(( _hb_counter % INVENTAR_TAKT )) -eq 0 ]; then os_inventar_schreiben; fi

  if [ -f "$RESTART_TRIGGER" ]; then
    rm -f "$RESTART_TRIGGER"
    cd "$REPO" && "${DC[@]}" restart 2>&1 || true
  fi

  if [ -f "$TRIGGER" ]; then
    VER_BEFORE=$(cat "$REPO/VERSION" 2>/dev/null | tr -d "[:space:]" || echo "?")
    CHANNEL=$(python3 -c "import json; print(json.load(open('$TRIGGER')).get('channel','main'))" 2>/dev/null || echo "main")
    TARGET_VERSION=$(python3 -c "import json; print(json.load(open('$TRIGGER')).get('target_version','') or '')" 2>/dev/null || echo "")
    rm -f "$TRIGGER"
    _log_target=""; [ -n "$TARGET_VERSION" ] && _log_target=" (Ziel: v${TARGET_VERSION})"
    write_status "{\"state\":\"running\",\"log\":\"Kanal ${CHANNEL}${_log_target}: wird aktualisiert...\",\"version_before\":\"$VER_BEFORE\"}"
    LOG=$(do_git_update 2>&1) && \
      LOG2=$(container_aktualisieren 2>&1) && \
      { docker image prune -f >/dev/null 2>&1 || true; } && \
      VER_AFTER=$(cat "$REPO/VERSION" 2>/dev/null | tr -d "[:space:]" || echo "?") && \
      write_status "{\"state\":\"success\",\"finished\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\",\"version_before\":\"$VER_BEFORE\",\"version_after\":\"$VER_AFTER\",\"channel\":\"$CHANNEL\",\"log\":$(printf "%s\n%s" "$LOG" "$LOG2" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))')}" && \
      write_heartbeat && exec "$0" || \
      write_status "{\"state\":\"error\",\"finished\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\",\"log\":$(printf "%s\n%s" "$LOG" "${LOG2:-}" | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))')}"
  fi

  sleep 5
done
