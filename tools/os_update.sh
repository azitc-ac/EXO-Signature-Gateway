#!/bin/bash
# Pakete des Betriebssystems einspielen. Läuft als root in einer eigenen systemd-Einheit (exo-gateway-os-update), die der
# Update-Dienst mit systemd-run startet: Startet das Docker-Paket den Docker-Dienst neu, endet damit auch der Update-Dienst
# (Requires=docker.service), dieser Lauf aber nicht. Der Update-Dienst liest danach das Ergebnis und prüft das Gateway.
#
# Feste Befehle, nichts aus einem Auftrag: keine Paketnamen, keine Optionen, keine neuen Quellen. Es wird nichts entfernt
# (upgrade, nie full-upgrade), neue Abhängigkeiten dürfen dazukommen (--with-new-pkgs, sonst blieben Kernel neuer ABI für
# immer zurück). Kein Wechsel der Debian-Hauptversion: kein --allow-releaseinfo-change. Kein Neustart des Hosts.
#
# Aufruf: os_update.sh <Programmordner>. Ergebnis: <Programmordner>/.git/os-update-ergebnis.json, Protokoll daneben.
set -u
REPO=$1
ERGEBNIS=$REPO/.git/os-update-ergebnis.json
PROTOKOLL=$REPO/.git/os-update.log
NEUSTART_DATEI="${NEUSTART_DATEI:-/run/reboot-required}"
PLATZ_WURZEL_KB="${PLATZ_WURZEL_KB:-1048576}"     # 1 GB auf /: Paketarchiv und entpackte Pakete
PLATZ_BOOT_KB="${PLATZ_BOOT_KB:-204800}"          # 200 MB auf /boot, wenn es eine eigene Partition ist: ein weiterer Kernel

# Englische Meldungen, sonst erkennt die Auswertung „Could not get lock“ auf deutschen Hosts nicht. needrestart startet
# ohne Rückfrage sonst womöglich selbst Dienste neu (auch Docker): nur auflisten.
export LC_ALL=C LANGUAGE=C DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l NEEDRESTART_SUSPEND=1
APT_OPT=(-q -o DPkg::Lock::Timeout=0)

: > "$PROTOKOLL"
chmod 600 "$PROTOKOLL" 2>/dev/null || true

ergebnis() {   # $1 = fertig | abgelehnt | fehler, $2 = Satz
  python3 -I - "$1" "$2" "$PROTOKOLL" "$ERGEBNIS" "$NEUSTART_DATEI" "${PLAN:-}" <<'PY'
import json, os, re, sys
state, text, protokoll, ziel, neustart, plan = sys.argv[1:7]
log = open(protokoll, encoding="utf-8", errors="replace").read()
inst = re.findall(r"^Inst (\S+) (?:\[([^\]]+)\] )?\((\S+)", plan, re.M)
zurueck = []
m = re.search(r"^The following packages have been kept back:\n((?:  .*\n?)+)", log, re.M)
if m:
    zurueck = m.group(1).split()
docker = {"docker-ce", "docker-ce-cli", "containerd.io", "docker.io", "containerd", "runc", "docker-compose-plugin"}
d = {"state": state, "text": text, "ende": __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
     .strftime("%Y-%m-%dT%H:%M:%SZ"),
     "eingespielt": [{"name": n, "alt": a or "", "neu": v} for n, a, v in inst] if state == "fertig" else [],
     "geplant": len(inst), "zurueckgehalten": zurueck, "neustart_noetig": os.path.exists(neustart),
     "docker_betroffen": any(n in docker for n, _, _ in inst), "protokoll": "\n".join(log.splitlines()[-80:])}
tmp = ziel + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(d, f)
os.chmod(tmp, 0o600)
os.replace(tmp, ziel)
PY
  exit 0
}

belegt() { grep -q "Could not get lock" "$PROTOKOLL"; }

# 1. Eine unterbrochene Installation (Host mitten im Lauf neu gestartet) melden, nicht selbst reparieren.
if aus=$(dpkg --audit 2>&1) && [ -n "$aus" ]; then
  printf '%s\n' "$aus" >> "$PROTOKOLL"
  ergebnis fehler "Eine frühere Paketinstallation ist unvollständig. Führe auf dem Host „sudo dpkg --configure -a“ aus und prüfe das Ergebnis, dann erneut."
fi

# 2. Platz für Archiv und einen weiteren Kernel.
frei() { df -Pk "$1" 2>/dev/null | awk 'NR==2 {print $4}'; }
w=$(frei /)
if [ -z "$w" ] || [ "$w" -lt "$PLATZ_WURZEL_KB" ]; then
  ergebnis abgelehnt "Zu wenig Platz auf / (${w:-unbekannt} KB frei, nötig $PLATZ_WURZEL_KB KB). Es wurde nichts eingespielt."
fi
if [ "$(df -Pk /boot 2>/dev/null | awk 'NR==2 {print $6}')" = /boot ]; then
  b=$(frei /boot)
  if [ -z "$b" ] || [ "$b" -lt "$PLATZ_BOOT_KB" ]; then
    ergebnis abgelehnt "Zu wenig Platz auf /boot (${b:-unbekannt} KB frei, nötig $PLATZ_BOOT_KB KB). Entferne alte Kernel, dann erneut."
  fi
fi

# 3. Paketlisten. Sperre der Listen wie die von dpkg: später erneut, nichts entsperren.
apt-get "${APT_OPT[@]}" update >> "$PROTOKOLL" 2>&1; rc=$?
if belegt; then ergebnis abgelehnt "Die Paketverwaltung ist gerade belegt, etwa durch automatische Updates. Versuch es später erneut."; fi
# Quellen mit „stable“ statt Codename: Nach einer neuen Debian-Fassung meldet apt den neuen Codenamen als Fehler (gemessen
# apt 2.6 und 3.0). Kein Sprung auf die neue Hauptversion; der Wechsel stable → oldstable bei Codename-Quellen läuft durch.
if grep -q "changed its 'Codename' value" "$PROTOKOLL"; then
  ergebnis fehler "Eine Paketquelle ist auf eine neue Debian-Hauptversion gewechselt. Das macht dieser Lauf nicht mit: Trage in den Paketquellen den Codenamen deiner Fassung ein (etwa bookworm oder trixie statt stable), dann erneut."
fi
if [ "$rc" != 0 ]; then ergebnis fehler "Die Paketlisten ließen sich nicht laden. Es wurde nichts eingespielt."; fi

# 4. Was kommt (für Anzeige und Docker-Hinweis), dann einspielen.
PLAN=$(apt-get "${APT_OPT[@]}" -s upgrade --with-new-pkgs 2>&1) || true
apt-get "${APT_OPT[@]}" -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold upgrade --with-new-pkgs \
  >> "$PROTOKOLL" 2>&1; rc=$?
if belegt; then ergebnis abgelehnt "Die Paketverwaltung ist gerade belegt, etwa durch automatische Updates. Versuch es später erneut."; fi
if [ "$rc" != 0 ]; then ergebnis fehler "Das Einspielen ist gescheitert. Das Protokoll steht unten."; fi
ergebnis fertig "Die Pakete des Betriebssystems sind eingespielt."
