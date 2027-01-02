#!/bin/bash
set -euo pipefail
HIER="$(cd "$(dirname "$0")" && pwd)"
REPO="${UPDATE_REPO:-$HIER}"              # offline-einspielen.sh: Dienst aus dem Paket, Installation anderswo
OFFLINE_PAKET="${OFFLINE_PAKET:-}"        # Ordner eines geprüften Offline-Pakets; dann ohne Netz und ohne Auftragsdatei
OFFLINE_VERSION="${OFFLINE_VERSION:-}"
SPIEGEL_COMMIT=""                         # gesetzt: Das Paket kam von der Webseite, dieser Stand muss darin sein
VORSPANN=""
TRIGGER=$REPO/data/.update-trigger
RESTART_TRIGGER=$REPO/data/.restart-trigger
HOST_TRIGGER=$REPO/data/.host-neustart-trigger
HOST_STATUS=$REPO/data/.host-neustart-status
OS_TRIGGER=$REPO/data/.os-update-trigger
OS_STATUS=$REPO/data/.os-update-status
OS_EINHEIT=exo-gateway-os-update          # eigene systemd-Einheit für apt, zugleich die Sperre gegen einen zweiten Lauf
OS_ERGEBNIS=$REPO/.git/os-update-ergebnis.json
NEUSTART_DATEI="${NEUSTART_DATEI:-/run/reboot-required}"   # legt Debian an, wenn ein Update den Neustart verlangt
STATUS=$REPO/data/.update-status
HEARTBEAT=$REPO/data/.update-heartbeat
TRENNUNG_STATUS=$REPO/data/.daten-trennung   # Zustand der Trennung von Programm und Daten, für Abnahme und Aufgabe
HELFER_MARKE=$REPO/data/.update-helfer   # Stufe dieses Dienstes; die Oberfläche erkennt daran einen veralteten Dienst
HELFER_STUFE=11                           # 2 = Betriebssystem-Inventar (app/os_inventar_host.py), 3 = Gesund-Prüfung mit Rücknahme, 4 = Neustart des Hosts, 5 = Selbstbau auf Wunsch, 6 = Webseite als zweite Quelle, 7 = Kanal Beta nimmt eine neuere Stabil-Fassung, 8 = Daten getrennt vom Programm, 9 = benannte Beta, 10 = Sicherung vor jedem Update, 11 = Pakete des Betriebssystems einspielen
DIENST=signature-gateway                  # Name in docker-compose.yml
ABBILD=exo-signature-gateway:latest
HEALTH_FRIST_S="${HEALTH_FRIST_S:-180}"
HEALTH_TAKT_S="${HEALTH_TAKT_S:-5}"
QUELLE=auto                               # auto: GitHub, sonst die Webseite; github oder spiegel: nur diese
GITHUB_FRIST_S="${GITHUB_FRIST_S:-30}"
SELBST_BAUEN=nein                         # ja: nie ein fertiges Abbild (Einstellung „Immer auf diesem Rechner bauen“)
ZURUECK=nein                              # ja: auf eine ältere benannte Beta, nur auf ausdrücklichen Wunsch (stand-auschecken.sh)
EINMAL="${EINMAL:-}"                      # Tests: einen Auftrag bearbeiten, dann enden
INVENTAR_TAKT=4320                        # Durchläufe à 5 s = 6 Stunden
SICHERUNG_TAKT=17280                      # Durchläufe à 5 s = 24 Stunden: alte Sicherungen vor dem Update auch ohne Update aufräumen

# data/ gehört dem Container, dieser Dienst läuft als root. Er folgt dort keinem Verweis: neue Datei anlegen (O_EXCL),
# Rechte und Besitzer am geöffneten Deskriptor setzen, an den Zielnamen umbenennen. Ein Verweis am Ziel wird ersetzt.
ablegen() {   # $1 = Zieldatei in data/, Inhalt über stdin
  python3 -I -c '
import os, secrets, sys
ordner = os.open(os.path.dirname(sys.argv[1]), os.O_RDONLY | os.O_DIRECTORY)
name, tmp = os.path.basename(sys.argv[1]), ".ablage-" + secrets.token_hex(8)
f = os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=ordner), "wb")
try:
    with f:
        f.write(sys.stdin.buffer.read())
        f.flush()
        os.fchmod(f.fileno(), 0o644)
        try:
            os.fchown(f.fileno(), 1000, 1000)
        except OSError:
            pass
    os.replace(tmp, name, src_dir_fd=ordner, dst_dir_fd=ordner)
except BaseException:
    os.unlink(tmp, dir_fd=ordner)
    raise
' "$1" 2>/dev/null || echo "WARNUNG: $1 nicht geschrieben" >&2
}

# Auftrag der Oberfläche → „kanal selbst_bauen quelle zielversion“. Unlesbar oder unbekannter Kanal: Fehler, nie ein Ersatzkanal.
auftrag_lesen() {   # $1 = Auftragsdatei
  python3 -I -c '
import json, re, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    kanal, ziel = d["channel"], d.get("target_version") or ""
    quelle = d.get("quelle", "auto")
    ok = (kanal in ("release", "nightly", "main") and quelle in ("auto", "github", "spiegel")
          and re.fullmatch(r"[0-9A-Za-z.\-]{0,40}", ziel))
except (OSError, ValueError, KeyError, TypeError, AttributeError):
    ok = False
if not ok:
    sys.exit(1)
print(kanal, "ja" if d.get("selbst_bauen") is True else "nein", "ja" if d.get("zurueck") is True else "nein", quelle, ziel)
' "$1" 2>/dev/null
}

# Status für die Oberfläche: write_status <state> [name wert]…; das Protokoll kommt aus $LOG.
write_status() {
  printf "%s" "$LOG" | python3 -I -c '
import json, sys
d = {"state": sys.argv[1], "log": sys.stdin.buffer.read().decode("utf-8", "replace").strip()}
for k, v in zip(sys.argv[2::2], sys.argv[3::2]):
    d[k] = v == "true" if k == "rolled_back" else v
print(json.dumps(d))
' "$@" | ablegen "$STATUS"
}
jetzt() { date -u +%Y-%m-%dT%H:%M:%SZ; }
write_heartbeat() {
  date -u +%Y-%m-%dT%H:%M:%SZ | ablegen "$HEARTBEAT"
  printf '%s\n' "$HELFER_STUFE" | ablegen "$HELFER_MARKE"
}

# Inventar des Hosts (Pakete, Kernel, Docker) für die Anzeige „Betriebssystem“. Nur lesende, feste Befehle;
# ein Fehler hier darf den Update-Dienst nie stören.
os_inventar_schreiben() {
  [ -f "$REPO/app/os_inventar_host.py" ] || return 0
  python3 -I "$REPO/app/os_inventar_host.py" "$REPO/data" >/dev/null 2>&1 || true
}

host_status() {   # $1 = laeuft | abgelehnt | fehler, $2 = Satz für die Oberfläche
  python3 -I -c 'import json, sys; print(json.dumps({"state": sys.argv[1], "text": sys.argv[2]}))' "$1" "$2" | ablegen "$HOST_STATUS"
}

# Host neu starten. Den Auftrag kann jeder schreiben, der den Container beherrscht. Deshalb entscheidet der Host selbst:
# nur, wenn das Betriebssystem den Neustart verlangt, und nur auf einen frischen Auftrag. Einer, der liegen blieb, weil
# dieser Dienst nicht lief, soll den Host nicht Tage später überraschend neu starten.
host_neustart() {
  local aus frisch
  frisch=$(find "$HOST_TRIGGER" -maxdepth 0 -type f -mmin -10 2>/dev/null) || true
  rm -f "$HOST_TRIGGER"
  if [ -z "$frisch" ]; then
    host_status abgelehnt "Der Auftrag war älter als zehn Minuten. Der Host wurde nicht neu gestartet."
    return 0
  fi
  if os_laeuft; then
    host_status abgelehnt "Gerade werden die Pakete des Betriebssystems eingespielt. Der Host wurde nicht neu gestartet."
    return 0
  fi
  if [ ! -e "$NEUSTART_DATEI" ]; then
    os_inventar_schreiben
    host_status abgelehnt "Der Host verlangt keinen Neustart mehr. Es wurde nichts getan."
    return 0
  fi
  host_status laeuft "Der Host startet neu."
  if ! aus=$(systemctl reboot 2>&1); then
    host_status fehler "Der Host ließ sich nicht neu starten: ${aus:0:300}"
    return 0
  fi
  sleep "${NEUSTART_FRIST_S:-300}"          # beendet der Neustart; in dieser Zeit nichts anderes mehr beginnen
  host_status fehler "Der Host hat den Neustart angenommen, läuft nach fünf Minuten aber noch."
}

# ── Pakete des Betriebssystems (tools/os_update.sh) ──────────────────────────────────────────────────────────────
# apt läuft in der eigenen Einheit $OS_EINHEIT, nicht in diesem Dienst: Startet das Docker-Paket den Docker-Dienst neu, endet
# dieser Dienst mit (Requires=docker.service), dpkg aber nicht. Nach seinem Neustart liest er das Ergebnis und führt
# Gesund-Prüfung und Status zu Ende (os_update_nachsehen). Das gilt auch für alte Unit-Dateien: Es braucht keine neue.
os_status() {   # $1 = laeuft | fertig | abgelehnt | fehler, $2 = Satz; weitere Felder als JSON in $3 (optional)
  python3 -I -c '
import json, sys
d = json.loads(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] else {}
d.update({"state": sys.argv[1], "text": sys.argv[2]})
print(json.dumps(d))' "$1" "$2" "${3:-}" | ablegen "$OS_STATUS"
}
os_state() { python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1])).get("state", ""))' "$OS_STATUS" 2>/dev/null || true; }
os_laeuft() { systemctl is-active --quiet "$OS_EINHEIT" 2>/dev/null; }

os_update_annehmen() {
  # Erst den Status schreiben, dann den Auftrag wegnehmen: Dazwischen sähe die Anwendung weder Auftrag noch Status
  # (os_update.laeuft) und hielte den Lauf für gescheitert. Der Inhalt des Auftrags wird nie gelesen.
  local frisch
  frisch=$(find "$OS_TRIGGER" -maxdepth 0 -type f -mmin -10 2>/dev/null) || true
  if [ -z "$frisch" ]; then
    os_status abgelehnt "Der Auftrag war älter als zehn Minuten. Es wurde nichts eingespielt."; rm -f "$OS_TRIGGER"; return 0
  fi
  if os_laeuft; then os_status laeuft "Die Pakete werden bereits eingespielt."; rm -f "$OS_TRIGGER"; return 0; fi
  if [ -f "$TRIGGER" ] || [ "$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1])).get("state", ""))' "$STATUS" 2>/dev/null || true)" = running ]; then
    os_status abgelehnt "Gerade läuft ein Update des Gateways. Es wurde nichts eingespielt."; rm -f "$OS_TRIGGER"; return 0
  fi
  os_status laeuft "Die Pakete des Betriebssystems werden eingespielt." "{\"beginn\": \"$(jetzt)\"}"
  rm -f "$OS_TRIGGER"
  if [ ! -f "$REPO/tools/os_update.sh" ] || ! install -m 0700 "$REPO/tools/os_update.sh" "$REPO/.git/os_update.sh" 2>/dev/null; then
    os_status fehler "Das Werkzeug für die Pakete ließ sich nicht nach $REPO/.git/ kopieren. Es wurde nichts eingespielt."; return 0
  fi
  rm -f "$OS_ERGEBNIS"
  systemctl reset-failed "$OS_EINHEIT" >/dev/null 2>&1 || true
  local aus
  if ! aus=$(systemd-run --unit="$OS_EINHEIT" --collect --quiet --description="EXO Gateway: Pakete des Betriebssystems" \
        /bin/bash "$REPO/.git/os_update.sh" "$REPO" 2>&1); then
    os_status fehler "Die Einheit für die Pakete ließ sich nicht starten: ${aus:0:300}"; return 0
  fi
}

# Läuft die Einheit nicht mehr, aber der Status sagt „läuft“: Ergebnis holen, Gateway prüfen, Status abschließen.
os_update_nachsehen() {
  [ "$(os_state)" = laeuft ] || return 0
  os_laeuft && return 0
  local erg gesund_ok=true
  if [ ! -f "$OS_ERGEBNIS" ]; then
    os_status fehler "Der Lauf endete ohne Ergebnis, etwa weil der Host neu gestartet wurde. Prüfe auf dem Host „sudo dpkg --audit“."
    os_inventar_schreiben; return 0
  fi
  erg=$(cat "$OS_ERGEBNIS")
  # Gateway und Versand wieder da? Nach einem Update der Docker-Engine einmal starten, wenn sie nicht von selbst kamen.
  if ! gesund_und_version ""; then
    (cd "$REPO" && "${DC[@]}" up -d --no-build 2>&1) >/dev/null || true
    gesund_und_version "" || gesund_ok=false
  fi
  python3 -I -c '
import json, sys
d = json.loads(sys.argv[1]); d["gateway_gesund"] = sys.argv[2] == "true"
if not d["gateway_gesund"]:
    d["state"] = "fehler"
    d["text"] = (d.get("text") or "") + " Das Gateway läuft danach nicht gesund. Prüfe es unter Betrieb, sonst „docker compose up -d“ auf dem Host."
print(json.dumps(d))' "$erg" "$gesund_ok" | ablegen "$OS_STATUS"
  os_inventar_schreiben
}

# ── Programm und Daten getrennt (tools/daten_trennung.py) ─────────────────────────────────────────────────────────
# Der Dienst arbeitet mit einer Kopie in .git/: Nach einem Wechsel auf einen Stand ohne das Werkzeug fehlte es sonst,
# und .git/ erreicht der Container nicht (anders als data/).
TRENNUNG=$REPO/.git/daten_trennung.py
trennung_kopieren() {
  [ -f "$REPO/tools/daten_trennung.py" ] || return 0
  install -m 0600 "$REPO/tools/daten_trennung.py" "$TRENNUNG" 2>/dev/null || cp "$REPO/tools/daten_trennung.py" "$TRENNUNG" || true
}

# Abbild holen im Kanal Beta: mit dem Skript und dem Schlüssel DIESES Dienstes, nicht mit denen des ausgecheckten Stands.
# Eine Beta vor den benannten Listen kennt nur IMAGE-DIGESTS, fände dort die jüngste Fassung und baute selbst.
ABBILD_KOPIE=$REPO/.git/abbild_holen.sh
SCHLUESSEL_KOPIE=$REPO/.git/release-schluessel.pem
abbild_kopieren() {
  [ -f "$REPO/tools/abbild_holen.sh" ] && [ -f "$REPO/tools/release-schluessel.pem" ] || return 0
  cp "$REPO/tools/abbild_holen.sh" "$ABBILD_KOPIE" && cp "$REPO/tools/release-schluessel.pem" "$SCHLUESSEL_KOPIE" \
    || rm -f "$ABBILD_KOPIE" "$SCHLUESSEL_KOPIE"
}
trennung_status() {   # $1 = Ausgabe des Werkzeugs; die letzte Zeile ist JSON
  printf '%s\n' "${1##*$'\n'}" | ablegen "$TRENNUNG_STATUS" || true    # fehlt data/, bleibt es beim Protokoll
}
verweise_pruefen() {  # vor jedem Start; Exit 1 = nicht starten. Vor dem Umzug in Ordnung.
  local erg
  [ -f "$TRENNUNG" ] || return 0
  if ! erg=$(python3 -I "$TRENNUNG" verweise "$REPO" 2>&1); then
    printf '%s\n' "$erg" | sed '$d'
    return 1
  fi
}

# Einmal je Installation, beim ersten Start dieses Dienstes nach dem Update auf die Fassung, die ihn mitbringt: data/,
# certs/ und templates/ ziehen nach <Ordner>-daten/, im Programmordner bleiben Verweise. Die Container halten dafür an.
# Scheitert die Vorprüfung (anderes Dateisystem, eingehängtes Laufwerk, Ordner mit Inhalt am Ziel), wird nichts
# verschoben, das Gateway läuft weiter, und die Oberfläche zeigt die Aufgabe. Ein abgebrochener Lauf wird beim nächsten
# Start fortgesetzt.
#
# TRENNUNG_LIEF steht in .git/, bevor die Container anhalten, und geht erst nach einem gesunden Start weg. Bricht der
# Dienst nach dem Anhalten ab, sieht der nächste Lauf sonst keinen laufenden Container mehr (compose ps zeigt nur
# laufende), und wegen restart: unless-stopped holte auch ein Neustart des Hosts das Gateway nicht zurück.
TRENNUNG_LIEF=$REPO/.git/daten_trennung.lief
daten_trennen() {
  local erg
  [ -f "$TRENNUNG" ] || return 0
  erg=$(python3 -I "$TRENNUNG" stand "$REPO" 2>&1) || true
  case "${erg##*$'\n'}" in
    *'"zustand": "getrennt"'*) trennung_status "$erg"; nach_umzug_starten; return 0 ;;
  esac
  # Erst prüfen, dann anhalten: Was die Vorprüfung ablehnt, lässt das laufende Gateway unberührt.
  if ! erg=$(python3 -I "$TRENNUNG" pruefen "$REPO" 2>&1); then
    echo "Daten getrennt vom Programm: ${erg%%$'\n'*}" >&2
    trennung_status "$erg"
    nach_umzug_starten                 # hielt ein abgebrochener früherer Lauf es an, kommt es so zurück
    return 0
  fi
  [ -z "$(container_von "$DIENST")" ] || : > "$TRENNUNG_LIEF"
  [ ! -f "$TRENNUNG_LIEF" ] || (cd "$REPO" && "${DC[@]}" stop) >/dev/null 2>&1 || true
  erg=$(python3 -I "$TRENNUNG" umziehen "$REPO" 2>&1) || true
  echo "Daten getrennt vom Programm: ${erg%%$'\n'*}" >&2
  trennung_status "$erg"
  nach_umzug_starten
}

trennung_start_status() {   # $1 = Satz; Zustand für Abnahme und Aufgabe
  python3 -I -c 'import json,sys; print(json.dumps({"zustand": "start_gescheitert", "text": sys.argv[1], "hinweise": []}, ensure_ascii=False))' "$1" \
    | ablegen "$TRENNUNG_STATUS" || true
}

# Startet das Gateway wieder, wenn dieser Dienst es für den Umzug angehalten hat — und prüft, dass es gesund läuft.
nach_umzug_starten() {
  local aus versuch satz
  [ -f "$TRENNUNG_LIEF" ] || return 0
  # Nur starten, wenn die Verweise stimmen: Fehlt nach begonnenem Umzug ein Ordner samt Ziel, blockiert „verweise“,
  # sonst legte Docker ihn leer an, und das Gateway begänne von vorn. Den Grund nennt der Zustand des Werkzeugs.
  if ! aus=$(verweise_pruefen); then
    echo "Das Gateway wurde nach dem Umzug der Daten nicht gestartet: ${aus%%$'\n'*}" >&2; return 0
  fi
  for versuch in 1 2 3; do
    # Ohne Fassung: Es läuft dasselbe Abbild wie vor dem Anhalten, und das muss nicht die Fassung im Baum sein.
    if aus=$( (cd "$REPO" && "${DC[@]}" up -d --no-build) 2>&1) && gesund_und_version ""; then
      rm -f "$TRENNUNG_LIEF"
      echo "Daten getrennt vom Programm: Gateway wieder gestartet (Versuch $versuch)." >&2
      return 0
    fi
    echo "Daten getrennt vom Programm: Start nach dem Umzug, Versuch $versuch nicht gesund: ${aus##*$'\n'}" >&2
  done
  satz="Das Gateway startete nach dem Umzug der Daten nicht gesund (3 Versuche). Sieh auf dem Host nach: docker compose logs $DIENST"
  echo "$satz" >&2
  trennung_start_status "$satz"
}

do_git_update() {
  # Die Regel je Kanal steht in stand-auschecken.sh — dieselbe, mit der die
  # Erstinstallation (cloud-init) ihren ersten Stand wählt.
  if [ -n "$OFFLINE_PAKET" ]; then
    STAND_REPO="$REPO" bash "$HIER/stand-auschecken.sh" offline "$TARGET_VERSION" "$OFFLINE_PAKET/stand.bundle" "${SPIEGEL_COMMIT:-}"
    return
  fi
  SELBST_BAUEN="${SELBST_BAUEN:-nein}" ZURUECK="${ZURUECK:-nein}" bash "$REPO/stand-auschecken.sh" "$CHANNEL" "${TARGET_VERSION:-}"
}

# Container nach dem Auschecken: zuerst das fertige, signierte Abbild von ghcr.io (tools/abbild_holen.sh),
# sonst — fehlendes Abbild (Beta: Tests laufen noch), Netz, Signatur — lokal bauen. Der Selbstbau ist der Rückfall.
container_aktualisieren() {
  local ver abbild_log kanal=stable
  [ "$CHANNEL" = "release" ] || kanal=beta
  # Kanal Beta auf einem Stabil-Tag (stand-auschecken.sh nahm die neuere Stabil-Fassung): deren signierte Liste gilt.
  if [ "$kanal" = beta ] && git -C "$REPO" tag --points-at HEAD 2>/dev/null | grep -qE '^v[0-9]+(\.[0-9]+)+$'; then kanal=stable; fi
  ver=$(tr -d "[:space:]" < "$REPO/VERSION" 2>/dev/null || echo "")
  if [ -n "$OFFLINE_PAKET" ]; then
    docker load -i "$OFFLINE_PAKET/bilder.tar.gz"
    if [ -n "${SPIEGEL_COMMIT:-}" ]; then echo "Fertiges Abbild v$ver von der Webseite verwendet"
    else echo "Fertiges Abbild v$ver aus dem Offline-Paket verwendet"; fi
    cd "$REPO" && "${DC[@]}" up -d --no-build --remove-orphans
    return
  fi
  if [ "$SELBST_BAUEN" = ja ]; then
    abbild_log="so eingestellt"
  fi
  local holer="$REPO/tools/abbild_holen.sh" schluessel="$REPO/tools/release-schluessel.pem"
  if [ "$kanal" = beta ] && [ -f "${ABBILD_KOPIE:-}" ] && [ -f "${SCHLUESSEL_KOPIE:-}" ]; then
    holer=$ABBILD_KOPIE; schluessel=$SCHLUESSEL_KOPIE
  fi
  if [ "$SELBST_BAUEN" != ja ] && [ -n "$ver" ] && [ -f "$holer" ] \
     && abbild_log=$(ABBILD_SCHLUESSEL="$schluessel" bash "$holer" "$ver" "$kanal" 2>&1); then
    echo "$abbild_log"
    cd "$REPO" && "${DC[@]}" up -d --no-build --remove-orphans
  else
    [ -n "${abbild_log:-}" ] && echo "Fertiges Abbild nicht verwendet: $abbild_log — Selbstbau"
    cd "$REPO" && "${DC[@]}" up -d --build --remove-orphans
  fi
}

baum_version() { tr -d "[:space:]" < "$REPO/VERSION" 2>/dev/null || true; }
container_von() { (cd "$REPO" && "${DC[@]}" ps -q "$1" 2>/dev/null | head -n 1) || true; }
abbild_von() { local c; c=$(container_von "$1"); [ -z "$c" ] || docker inspect -f '{{.Image}}' "$c" 2>/dev/null || true; }
laufende_version() { local c; c=$(container_von "$DIENST"); [ -z "$c" ] || docker exec "$c" cat /app/VERSION 2>/dev/null | tr -d "[:space:]" || true; }
gesund() {
  local c; c=$(container_von "$DIENST")
  [ -n "$c" ] && [ "$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{end}}' "$c" 2>/dev/null)" = healthy ]
}

# Läuft binnen HEALTH_FRIST_S die erwartete Fassung, und ist der Container „healthy“? Dass die Befehle
# durchliefen, sagt darüber nichts.
gesund_und_version() {   # $1 = erwartete Fassung, leer = nur gesund
  local ende=$(( $(date +%s) + HEALTH_FRIST_S ))
  while :; do
    write_heartbeat
    if gesund && { [ -z "$1" ] || [ "$(laufende_version)" = "$1" ]; }; then return 0; fi
    [ "$(date +%s)" -lt "$ende" ] || return 1
    sleep "$HEALTH_TAKT_S"
  done
}

# Zurück auf Stand und Abbilder von vor dem Update. Einstellungen und Daten (data/) bleiben, wie sie sind.
zuruecknehmen() {
  local aus ok=0
  if [ -n "$VOR_STAND" ] && [ "$(git -C "$REPO" rev-parse HEAD 2>/dev/null)" != "$VOR_STAND" ]; then
    aus=$(git -C "$REPO" reset --hard "$VOR_STAND" 2>&1) || ok=1
    LOG+=$'\n'"$aus"
    bash "$REPO/stand-auschecken.sh" besitz || true
  fi
  if ! aus=$(verweise_pruefen); then
    LOG+=$'\n'"$aus"$'\n'"Das Gateway wird nicht gestartet, damit es keine leeren Daten sieht."
    return 1
  fi
  [ -n "$VOR_ABBILD" ] || { LOG+=$'\n'"Das vorige Abbild ist nicht bekannt, es lief kein Gateway."; return 1; }
  docker tag "$VOR_ABBILD" "$ABBILD" || ok=1
  [ -z "$VOR_ABBILD_MTA" ] || docker tag "$VOR_ABBILD_MTA" exo-signature-gateway-mta:latest || ok=1
  aus=$( (cd "$REPO" && "${DC[@]}" up -d --no-build --remove-orphans) 2>&1) || ok=1
  LOG+=$'\n'"$aus"
  [ "$ok" = 0 ]
}

# Der erste Satz steht in der Oberfläche oben, das Protokoll darunter.
gescheitert() {   # $1 = Satz, $2 = rolled_back, $3 = laufende Fassung
  LOG="$1"$'\n\n'"$LOG"
  write_status error finished "$(jetzt)" version_before "$VER_BEFORE" version_after "$3" target_version "$VER_NEU" \
    channel "$CHANNEL" rolled_back "$2"
}

# Antwortet GitHub? Nur das entscheidet bei „auto“ über den Wechsel zur Webseite. Was GitHub liefert und die Prüfung
# nicht besteht, bleibt ein Fehler: Sonst wäre die zweite Quelle ein Weg um die Prüfung herum.
github_erreichbar() { timeout "$GITHUB_FRIST_S" git -C "$REPO" ls-remote --exit-code origin HEAD >/dev/null 2>&1; }

update_aus_quelle() {   # CHANNEL, QUELLE und TARGET_VERSION sind gesetzt
  local rc=0 aus kanal=stable vorspann=""
  if [ "$QUELLE" = github ] || { [ "$QUELLE" = auto ] && github_erreichbar; }; then
    update_ausfuehren
    return
  fi
  [ "$QUELLE" = spiegel ] || vorspann="GitHub ist nicht erreichbar, das Update kommt von der Webseite."
  [ "$CHANNEL" = release ] || kanal=beta
  VER_BEFORE=$(laufende_version); [ -n "$VER_BEFORE" ] || VER_BEFORE=$(baum_version); VER_NEU=""
  # Die Webseite bietet je Kanal nur die jüngste Fassung. Eine bestimmte Beta gibt es nur bei GitHub.
  local gewuenscht="${TARGET_VERSION:-}"
  if [ -n "$gewuenscht" ] && [ "$CHANNEL" != release ]; then
    LOG=""
    if [ "$QUELLE" = spiegel ]; then
      gescheitert "Beta v$gewuenscht gibt es nur bei GitHub, eingestellt ist die Webseite. Es wurde nichts geändert." false "$VER_BEFORE"
    else
      gescheitert "GitHub ist nicht erreichbar, Beta v$gewuenscht gibt es nur dort. Es wurde nichts geändert." false "$VER_BEFORE"
    fi
    return 1
  fi
  LOG="${vorspann:-Quelle: Webseite.} Das Paket wird geladen …"
  write_status running version_before "$VER_BEFORE"
  OFFLINE_PAKET=$(mktemp -d "$REPO/.git/spiegel-XXXXXX")
  if aus=$(bash "$REPO/tools/spiegel_holen.sh" "$kanal" "$OFFLINE_PAKET" "$VER_BEFORE" 2>&1); then
    read -r TARGET_VERSION SPIEGEL_COMMIT <<< "${aus##*$'\n'}"
    VORSPANN="${vorspann:+$vorspann$'\n'}${aus%$'\n'*}"
    if [ -n "$gewuenscht" ] && [ "${gewuenscht#v}" != "$TARGET_VERSION" ]; then
      LOG="${vorspann:+$vorspann$'\n'}$aus"
      gescheitert "Die Webseite bietet v$TARGET_VERSION an, gewählt ist v${gewuenscht#v}. Es wurde nichts geändert." false "$VER_BEFORE"
      rc=1
    else
      update_ausfuehren || rc=1
    fi
  else
    LOG="${vorspann:+$vorspann$'\n'}$aus"
    gescheitert "${aus##*$'\n'} Es wurde nichts geändert." false "$VER_BEFORE"
    rc=1
  fi
  rm -rf "$OFFLINE_PAKET"; OFFLINE_PAKET=""; SPIEGEL_COMMIT=""; VORSPANN=""
  return "$rc"
}

# ── Sicherung vor jedem Update (tools/vor_update_sicherung.py) ───────────────────────────────────────────────────
# Im laufenden Betrieb, die Container halten nicht an. Wie das Trennungs-Werkzeug als Kopie in .git/, samt Zuordnung:
# Nach einem Wechsel auf einen Stand ohne das Werkzeug fehlte es sonst.
SICHERUNG=$REPO/.git/vor_update_sicherung.py
SICHERUNG_STATUS=$REPO/data/.vor-update-sicherung    # letzte Zeile des Werkzeugs (Liste), für die Anzeige unter Update & Backup
SICHERUNG_SATZ=""
sicherung_kopieren() {
  [ -f "$REPO/tools/vor_update_sicherung.py" ] && [ -f "$REPO/tools/vor_update_zuordnung.txt" ] || return 0
  cp "$REPO/tools/vor_update_sicherung.py" "$SICHERUNG" \
    && cp "$REPO/tools/vor_update_zuordnung.txt" "$REPO/.git/vor_update_zuordnung.txt" \
    || rm -f "$SICHERUNG" "$REPO/.git/vor_update_zuordnung.txt"
}
sicherung_liste() {   # Anzeige nachführen; fehlt data/, bleibt es beim Protokoll
  [ -f "$SICHERUNG" ] || return 0
  local aus; aus=$(python3 -I "$SICHERUNG" "$1" "$REPO" 2>&1) || true
  printf '%s\n' "${aus##*$'\n'}" | ablegen "$SICHERUNG_STATUS" || true
}
vor_update_sichern() {   # Exit 1 = keine Sicherung, dann kein Update; SICHERUNG_SATZ sagt, was geschah
  # Nur ein Stand ohne das Werkzeug darf ohne Sicherung aktualisieren. Liegt es im Ordner und fehlt bloß die Kopie
  # (etwa weil die Platte beim Kopieren voll war), ist das ein Fehler.
  if [ ! -f "$SICHERUNG" ] && [ -f "$REPO/tools/vor_update_sicherung.py" ]; then sicherung_kopieren; fi
  if [ ! -f "$SICHERUNG" ]; then
    if [ -f "$REPO/tools/vor_update_sicherung.py" ]; then
      SICHERUNG_SATZ="Das Sicherungswerkzeug ließ sich nicht nach $REPO/.git/ kopieren (Platte voll oder nicht beschreibbar)."
      return 1
    fi
    SICHERUNG_SATZ="Keine Sicherung vor dem Update: Dieser Update-Dienst bringt das Werkzeug erst mit."
    return 0
  fi
  local aus rc=0
  aus=$(python3 -I "$SICHERUNG" sichern "$REPO" "$VER_BEFORE" "${VOR_STAND:-unbekannt}" "$CHANNEL" "${TARGET_VERSION:-}" 2>&1) || rc=$?
  SICHERUNG_SATZ=${aus%$'\n'*}
  sicherung_liste liste
  return "$rc"
}

# Update und Zurückspielen (tools/vor_update_sicherung.py) nie gleichzeitig: dieselbe Sperre in .git/. Gehalten wird sie
# über Deskriptor 9 dieses Skripts (flock gilt für die geöffnete Datei, nicht für den Prozess, der sie setzt).
SPERRE=$REPO/.git/vor-update.sperre
mit_sperre() {
  local rc=0
  exec 9>>"$SPERRE"
  if ! python3 -I -c 'import fcntl; fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)' 2>/dev/null; then
    exec 9>&-
    VER_BEFORE=$(laufende_version); [ -n "$VER_BEFORE" ] || VER_BEFORE=$(baum_version); VER_NEU=""; LOG=""
    gescheitert "Auf dem Host wird gerade eine Sicherung zurückgespielt. Das Update wurde nicht begonnen, es wurde nichts geändert." false "$VER_BEFORE"
    return 1
  fi
  "$@" || rc=$?
  exec 9>&-
  return "$rc"
}

update_ausfuehren() {   # CHANNEL und TARGET_VERSION sind gesetzt
  local aus grund vorspann VORHER_GESUND=nein
  VER_BEFORE=$(laufende_version); [ -n "$VER_BEFORE" ] || VER_BEFORE=$(baum_version)
  VER_NEU=""
  VOR_STAND=$(git -C "$REPO" rev-parse HEAD 2>/dev/null || true)
  VOR_ABBILD=$(abbild_von "$DIENST")
  VOR_ABBILD_MTA=$(abbild_von mta)
  if gesund; then VORHER_GESUND=ja; fi

  LOG="Kanal ${CHANNEL}${TARGET_VERSION:+ (Ziel: v$TARGET_VERSION)}: Daten werden gesichert ..."
  write_status running version_before "$VER_BEFORE"
  if ! vor_update_sichern; then
    LOG=""
    gescheitert "$SICHERUNG_SATZ Ohne Sicherung kein Update. Es wurde nichts geändert." false "$VER_BEFORE"
    return 1
  fi
  vorspann="${VORSPANN:+$VORSPANN$'\n'}$SICHERUNG_SATZ"
  LOG="Kanal ${CHANNEL}${TARGET_VERSION:+ (Ziel: v$TARGET_VERSION)}: wird aktualisiert..."
  write_status running version_before "$VER_BEFORE"
  LOG=""
  if aus=$(do_git_update 2>&1); then
    LOG="$vorspann"$'\n'"$aus"; VER_NEU=$(baum_version)
    if aus=$(container_aktualisieren 2>&1); then
      LOG+=$'\n'"$aus"
      if gesund_und_version "$VER_NEU"; then
        docker image prune -f >/dev/null 2>&1 || true
        write_status success finished "$(jetzt)" version_before "$VER_BEFORE" version_after "$VER_NEU" channel "$CHANNEL"
        return 0
      fi
      grund="v$VER_NEU ist nach dem Update nicht gesund gestartet."
      aus=$( (cd "$REPO" && "${DC[@]}" logs --no-color --tail 40 "$DIENST") 2>&1) || true
      LOG+=$'\n'"Letzte Zeilen von v$VER_NEU:"$'\n'"$aus"
      # Lief schon vorher nichts Gesundes, ist die alte Fassung kein besserer Stand. Sonst ließe sich eine kaputte
      # Installation nie per Update reparieren.
      if [ "$VORHER_GESUND" = nein ]; then
        gescheitert "$grund Schon vorher war das Gateway nicht gesund, deshalb bleibt die neue Fassung stehen." false "$VER_NEU"
        return 1
      fi
    else
      LOG+=$'\n'"$aus"; grund="v$VER_NEU ließ sich nicht bauen oder starten."
    fi
  else
    LOG="$vorspann"$'\n'"$aus"; grund="Der neue Stand ließ sich nicht holen."
    # Noch nichts angefasst: Das Gateway läuft unverändert weiter.
    if [ "$(git -C "$REPO" rev-parse HEAD 2>/dev/null || true)" = "$VOR_STAND" ]; then
      gescheitert "$grund Es wurde nichts geändert." false "$VER_BEFORE"
      return 1
    fi
  fi

  LOG+=$'\n'"Zurück auf v$VER_BEFORE …"
  write_status running version_before "$VER_BEFORE"
  if zuruecknehmen && gesund_und_version "$VER_BEFORE"; then
    gescheitert "$grund Das Gateway läuft wieder mit v$VER_BEFORE." true "$VER_BEFORE"
  else
    gescheitert "$grund Auch v$VER_BEFORE meldet sich nicht gesund. Sieh auf dem Host nach: docker compose logs $DIENST" true "$(laufende_version)"
  fi
  return 1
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
trennung_kopieren
abbild_kopieren
sicherung_kopieren
daten_trennen
sicherung_liste aufraeumen

if [ -n "$OFFLINE_PAKET" ]; then
  CHANNEL=release TARGET_VERSION="$OFFLINE_VERSION"
  mit_sperre update_ausfuehren
  exit
fi

_hb_counter=0
while true; do
  _hb_counter=$(( _hb_counter + 1 ))
  if [ $(( _hb_counter % 12 )) -eq 0 ]; then write_heartbeat; fi
  if [ $(( _hb_counter % INVENTAR_TAKT )) -eq 0 ]; then os_inventar_schreiben; fi
  if [ $(( _hb_counter % SICHERUNG_TAKT )) -eq 0 ]; then sicherung_liste aufraeumen; fi

  if [ -f "$RESTART_TRIGGER" ] && ! os_laeuft; then   # während der Pakete wartet er: apt startet Docker womöglich selbst neu
    rm -f "$RESTART_TRIGGER"
    cd "$REPO" && "${DC[@]}" restart 2>&1 || true
  fi

  os_update_nachsehen
  if [ -f "$TRIGGER" ] && os_laeuft; then
    rm -f "$TRIGGER"
    LOG="Gerade werden die Pakete des Betriebssystems eingespielt. Das Update des Gateways wurde nicht begonnen, es wurde nichts geändert."
    write_status error finished "$(jetzt)"
  fi
  if [ -f "$TRIGGER" ]; then
    if ! AUFTRAG=$(auftrag_lesen "$TRIGGER"); then
      rm -f "$TRIGGER"
      LOG="Der Update-Auftrag war nicht lesbar. Es wurde nichts geändert. Bitte das Update erneut starten."
      write_status error finished "$(jetzt)"
    else
      read -r CHANNEL SELBST_BAUEN ZURUECK QUELLE TARGET_VERSION <<< "$AUFTRAG" || true
      # Erst „läuft“ vermerken, dann den Auftrag wegnehmen: Dazwischen sähe die Seite weder Auftrag noch Vorgang.
      LOG="Der Update-Dienst hat den Auftrag übernommen."
      write_status running angenommen "$(jetzt)" channel "$CHANNEL"
      rm -f "$TRIGGER"
      if mit_sperre update_aus_quelle; then
        write_heartbeat
        [ -n "$EINMAL" ] || exec "$0"          # mit der neuen Fassung dieses Skripts weiter
      fi
    fi
  fi

  if [ -f "$HOST_TRIGGER" ]; then host_neustart; fi
  if [ -f "$OS_TRIGGER" ]; then os_update_annehmen; fi

  if [ -n "$EINMAL" ]; then exit 0; fi

  sleep 5
done
