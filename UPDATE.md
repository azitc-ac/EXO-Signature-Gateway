# Update-Anleitung — EXO Signature Gateway

## Empfohlen: über die Weboberfläche

**Einstellungen → Betrieb → „Gateway aktualisieren".**

- *Auf Updates prüfen* und aktualisieren. Den Kanal (*Stabil* oder *Beta*) und eine
  bestimmte Version wählst du, wenn oben rechts *Erweiterte Einstellungen* an ist.
- Im Kanal *Stabil* lässt sich gezielt eine neuere Version wählen. Läuft eine
  Beta, geht es damit auch zurück auf die letzte stabile Version. Die
  Einstellungen bleiben unverändert; ein Backup lädst du dabei gleich mit herunter (Haken „Vorher ein Backup herunterladen“).
- Der Update-Dienst lädt das fertige, signierte Abbild der neuen Version und startet den
  Container damit neu. Nur wenn es kein Abbild gibt, baut er es selbst; laufende SMTP-Verbindungen brechen
  dabei kurz ab (wenige Sekunden). Exchange Online stellt solche Mails erneut zu
  — kein Datenverlust.
- Danach prüft der Update-Dienst bis zu drei Minuten lang, ob die neue Version
  läuft und gesund ist. Wenn nicht, holt er die vorige Version zurück, und die
  Oberfläche nennt den Grund mit den letzten Zeilen aus dem Protokoll. War das
  Gateway schon vor dem Update nicht gesund, bleibt die neue Version stehen.
- Nach dem Update zeigt die Oberfläche das Ergebnis samt Versionswechsel; ein
  Klick lädt die Seite neu.

**Voraussetzung:** der Host-Watcher-Dienst (`exo-gateway-updater.service`) läuft.
Auf Azure-VMs richtet ihn `azure-vm-setup.ps1` automatisch ein; auf anderen Wegen
einmalig mit `sudo bash install-update-watcher.sh` (siehe **Einrichtung →
Update-Dienst**).

---

## Backup & Wiederherstellung

Ebenfalls unter **Einstellungen → Betrieb**:

- **Backup erstellen** — umfasst Einstellungen, Signaturvorlagen (samt
  Baukasten-Daten), S/MIME-Zertifikate mit ihren privaten Schlüsseln, Protokolle und
  wartende Mails, nicht aber das TLS-Zertifikat. Vergib ein Passwort.
- **Backup wiederherstellen** — vollständig oder selektiv (einzelne Vorlagen).

Ein Backup über die Kommandozeile ist nicht nötig.

---

## Was bleibt, was wird ersetzt?

| Pfad | Typ | Verhalten beim Update |
|------|-----|----------------------|
| `./data/` | Bind-Mount | **Bleibt erhalten** — settings.json, Zertifikate, Logs, DB |
| `./templates/` | Bind-Mount | **Bleibt erhalten** — Signaturvorlagen |
| `./certs/` | Bind-Mount | **Bleibt erhalten** — TLS-Zertifikate |
| `./.env` | Datei auf Host | **Bleibt erhalten** — wird nie vom Image überschrieben |
| App-Code (`app/`) | Im Image | **Wird ersetzt** durch die neue Version |

---

## Fallback: Kommandozeile

Nur nötig für ein Self-Hosting ohne Watcher-Dienst oder im Notfall — aus dem
Installationsverzeichnis:

```bash
bash stand-auschecken.sh release && docker compose up -d --build
```

Für den Kanal *Beta* steht dort `main` statt `release`. Danach einmal
`sudo bash install-update-watcher.sh`, damit auch der Update-Dienst der neue ist.

Rollback auf einen früheren Stand:

```bash
git log --oneline -10          # letzten funktionierenden Commit/Tag finden
git checkout <commit-oder-tag>
docker compose up -d --build
# zurück auf aktuell:  bash stand-auschecken.sh release && docker compose up -d --build
```

`./data/` bleibt dabei unangetastet; eine ältere Version liest das vorhandene
`settings.json` weiter und ignoriert unbekannte (neuere) Felder.

---

## Hinweise

- Niemals zwei Instanzen auf dasselbe `./data/`-Verzeichnis zeigen lassen — jede
  Instanz braucht ein eigenes.
- Nach dem Update im Dashboard bzw. unter **Postfächer** prüfen, ob alle
  Postfächer konfiguriert sind und der Status grün zeigt.
