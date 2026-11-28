# Release-Test: Prüfkarten für Stabil-Releases

Ein Stabil-Release heißt immer `1.Y.0`. Getaggt wird erst, wenn alle Karten
dieses Releases grün sind. Danach entsteht der Release-Commit (nur VERSION und
CHANGELOG) mit dem Tag `v1.Y.0`.

Es gibt zwei Arten von Karten:

- **Stammkarten (S)** laufen bei jedem Stabil-Release.
- **Funktionskarten (F)** gehören zu einer Funktion. Wer eine Funktion baut,
  schreibt ihre Karte gleich mit. Zum Release laufen die Karten aller
  Funktionen, die seit dem letzten Stabil-Release neu sind oder sich geändert
  haben (aus dem CHANGELOG abzulesen).

Karten gibt es nur für Dinge, deren Ausfall still bleibt oder teuer wird:
Mailfluss, Sicherheit, Update, Daten, Schalter mit Wirkung. Was ein
automatischer Test vollständig abdeckt, steht unter „Automatisch“ und braucht
keinen Handlauf mehr.

Jede Karte nennt: **Ausgangslage**, **Schritte**, **Erwartung** je Schritt,
**Beleg** (was festgehalten wird) und **Automatisch** (was CI-Tests schon
prüfen).

---

## Stammkarten

### S1 — Update vom letzten Stabil-Release per Knopf

- **Ausgangslage:** frische Installation des letzten Stabil-Release (README
  „Schnellstart“ mit `git checkout v<letztes>`), Update-Watcher installiert
  (`sudo bash install-update-watcher.sh`), Kanal *Stabil*. Bestand anlegen:
  Gateway-Name ändern, eine Vorlage anlegen, Admin-Kennwort gesetzt.
- **Schritte:**
  1. *Vor dem Tag:* Kanal auf *Entwicklung*, Knopf „Aktualisieren“.
  2. *Nach dem Tag:* zurück auf den Stand vor Schritt 1, Kanal *Stabil*,
     Knopf „Aktualisieren“.
- **Erwartung:** Oberfläche zeigt die neue Fassung; `/health` ok mit
  `smtp_listener`; Container *healthy*; Port 25 lauscht; Name, Vorlage,
  Kennwort und Kanal unverändert; `settings.json` außer `UPDATE_CHANNEL`
  unverändert; keine neue offene Aufgabe, außer das CHANGELOG nennt ein „Zu
  tun“; im Protokoll seit dem Start kein Traceback, kein ERROR, keine Zeile
  „Nicht deklarierte Einstellungen“. In Schritt 2 bietet der Knopf genau
  `v1.Y.0` an.
- **Beleg:** Versionsanzeige, `/health`-Antwort, Protokollauszug ab dem Start.
- **Automatisch:** `tests/test_interne_schluessel_deklariert.py` (jeder
  Laufzeitschlüssel deklariert). Der Update-Weg selbst ist nur von Hand prüfbar.

### S2 — Frische Installation

- **Ausgangslage:** leerer Host (Debian amd64 mit Docker), zusätzlich Raspi
  (arm64), wenn sich am Image etwas geändert hat.
- **Schritte:** README „Schnellstart“ auf dem Kandidaten; TLS einrichten;
  anmelden; Einrichtungsseite öffnen.
- **Erwartung:** Kanal *Stabil*; alle Funktionsschalter der Einrichtung auf
  ihrer Vorgabe; keine Seite mit Fehler; Protokoll ohne Traceback und ohne
  „Nicht deklarierte Einstellungen“.
- **Beleg:** Screenshot der Einrichtungsseite, Protokollauszug.
- **Automatisch:** Browser-Tests (`tests/test_ui_browser.py`) für die Seiten.

### S3 — Signatur-Durchlauf im Betrieb

- **Ausgangslage:** Installation mit Tenant (VM oder Raspi) auf dem Kandidaten,
  ein aktives Testpostfach.
- **Schritte:** Testpostfach schickt eine Mail an einen internen und an einen
  externen Empfänger (Echo-Adresse).
- **Erwartung:** beide Kopien mit genau einer Signatur; Kopf `X-Sig-Applied`;
  Mail-Protokoll „Mail processed OK“; Warteschlange leer; keine zweite Kopie
  in *Gesendete Elemente*.
- **Beleg:** Kopfzeilen beider Empfänger, Protokollzeile.

### S4 — Betrieb ohne Fehler

- **Ausgangslage:** Kandidat auf VM und Raspi.
- **Schritte:** mindestens 2 Tage laufen lassen, dann Protokoll auswerten.
- **Erwartung:** 0 Tracebacks, 0 Rückgabefehler, Warteschlange 0; jede WARNING-
  und ERROR-Art einzeln eingeordnet (bekannt / neu).
- **Beleg:** Zählung je Art mit Zeitraum und Anzahl verarbeiteter Mails
  (Bezugsgröße; bei wenig Verkehr ausdrücklich sagen).

---

## Funktionskarten

### F1 — Stufe „Aktiviert“ (v1.12.188–199)

- **Ausgangslage:** Testpostfach, das in keiner Gateway-Verteilerliste steht.
- **Schritte:**
  1. Unter *Postfächer* Haken **Aktiviert** und **Signatur** setzen,
     speichern.
  2. Warten, bis die Regelprobe „greift“ meldet (bis zu ~3 h; der Takt prüft
     alle 20 min).
  3. Signatur erneut einschalten, speichern.
  4. Testmail vom Postfach senden.
- **Erwartung:**
  1. Antwort nennt das Postfach als *zurückgestellt*; gespeichert ist nur
     „Aktiviert“, Signatur bleibt aus; Postfach steht in Verteilerliste und
     Zugriffsfreigabe; Marke „wartet“.
  2. Regelprobe „greift“, Marke verschwindet; nie ein grünes Ampelzeichen,
     solange die Probe nur „wartet“.
  3. Signatur bleibt an (keine Zurückstellung mehr).
  4. Mail mit Signatur.
- **Beleg:** Antwort des Speicherns, Zeitpunkt „greift“, Kopfzeilen der Mail.
- **Automatisch:** `tests/test_verarbeitung.py`, `tests/test_regel_probe.py`.

### F2 — EXO-Ausfallschutz: Schalter in der Einrichtung (v1.12.159)

- **Ausgangslage:** frische Installation (S2), danach eine mit Tenant.
- **Schritte:**
  1. Ab Werk: Einrichtung öffnen.
  2. Haken **EXO-Ausfallschutz vorbereiten** setzen, speichern.
  3. Mindestens einen Abgleich abwarten (alle 15 min).
  4. Haken entfernen, speichern.
- **Erwartung:**
  1. Haken nicht gesetzt; kein Menüpunkt *EXO-Ausfallschutz* auf allen Seiten;
     `/notbetrieb` leitet zur Einrichtung um; kein Band; Abnahme-Punkt grau.
  2. Menüpunkt erscheint mit **PREVIEW**; Seite öffnet sich; Berechtigungen
     werden angezeigt.
  3. Protokoll zeigt den Abgleich; Kopie unter `data/notbetrieb`.
  4. Kein weiterer Abgleich im Protokoll; Mailfluss unberührt. **Menüpunkt
     bleibt**, solange eine Kopie liegt, und die Einrichtung zeigt den Hinweis
     „Es liegt noch eine Kopie … Zurückspielen und Löschen unter
     EXO-Ausfallschutz“ (`notbetrieb.sichtbar()`). Nach dem Löschen der Kopie
     verschwindet der Menüpunkt.
- **Beleg:** Screenshots je Schritt, Protokollauszug Schritt 3 und 4.
- **Automatisch:** `tests/test_notbetrieb_preview.py` (Routen, Menüpunkt,
  Abgleich bei gesetzter Einstellung). Der Weg über den Haken in der
  Einrichtung ist dort nicht geprüft.

### F3 — Zertifikatsbestellung abbrechen (v1.12.177)

- **Ausgangslage:** offene Bestellung über den Betreiber-Hub.
- **Schritte:** *S/MIME* → an der Bestellung **Bestellung abbrechen** → OK.
- **Erwartung:** Rückfrage nennt die Erstattung (kostenlos / voller Preis vor
  Annahme / nichts nach Annahme); danach Bestellung weg, am Postfach „Letzte
  Bestellung … storniert“, neu bestellen möglich; Protokoll „abgebrochen von
  …“ und Hub-Storno mit HTTP 200.
- **Beleg:** Screenshot der Rückfrage, Protokollzeilen.

### F4 — Let's Encrypt per DNS-Provider (v1.12.172)

- **Ausgangslage:** Domäne bei einem unterstützten DNS-Provider (IONOS).
- **Schritte:** TLS-Einrichtung → DNS-01 über den Provider → ausstellen.
- **Erwartung:** Zertifikat ausgestellt und eingespielt; TXT-Eintrag danach
  wieder entfernt; HTTP-01 und DNS-01 von Hand laufen unverändert.
- **Beleg:** Ablaufdatum des neuen Zertifikats, Protokoll.

---

## Release 1.14.0 (Kandidat `b7fc5a3`, v1.13.1)

| Karte | Stand |
|---|---|
| S1 | Schritt 1 grün (HV1, 28.11.); Schritt 2 nach dem Tag |
| S2 | grün für Debian amd64 (HV1, 28.11.); Image unverändert gegenüber 1.12 |
| S3 | offen |
| S4 | läuft (VM und Raspi seit 28.11.) |
| F1 | läuft (Raspi, Testpostfach seit 28.11. 17:54 UTC) |
| F2 | Schritt 1 grün (HV1, 28.11.); Schritte 2–4 offen |
| F3 | grün (VM, 28.11., kostenlose Bestellung; bezahlte nicht geprüft) |
| F4 | grün über das Relay (IONOS); Weg der Gateway-Oberfläche nicht separat |
