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

**Weg: Oberfläche.** Was ein Betreiber in der Oberfläche tut, wird auch über
die Oberfläche geprüft: im Browser, mit echten Klicks und dem, was die Seite
zeigt (Browser-Test oder von Hand, Screenshot als Beleg). Ein Aufruf der API
oder ein Skript ist höchstens eine Zusatzprüfung, etwa für die Sperre auf dem
Server. Nur was keine Oberfläche hat (Mailversand der Nutzer, Mailfluss),
läuft per Skript. Die Tabelle des Releases nennt je Karte den Weg.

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

### S4 — Last ohne Fehler

- **Ausgangslage:** Kandidat auf VM und Raspi, je zwei Testpostfächer mit
  Signatur (mindestens eines mit S/MIME), eine Test-Verteilerliste, eine
  Echo-Adresse, die das Original als Anlage zurückschickt.
- **Schritte:**
  1. Je Gateway mindestens 40 Mails per Graph `sendMail` als die
     Testpostfächer (echter Weg Exchange → Regel → Gateway), Takt ~10 s.
     Mindest-Mix: intern, extern, gemischt intern+extern (Aufteilung durch
     Exchange), Anhang ~1 MB, an die Verteilerliste, Antworten und
     Weiterleitungen.
  2. Seltene Jobs von Hand anstoßen, statt auf den Takt zu warten:
     Gesundheitsprüfung, Abwesenheit lesen, DMARC-Abruf, Regelprüfung des
     Wächters, Absender-Postfächer auffrischen, Abnahme; Notbetrieb-Abgleich,
     wo eingeschaltet. Jobs ohne Endpunkt (Tagesjob: TLS-, SMTP-, S/MIME-
     und Lizenzprüfung) als „nicht angestoßen“ nennen.
  3. 30 min Nachlauf, dann auswerten.
- **Erwartung:** jede Mail genau einmal beim Empfänger, mit genau einer
  Signatur (intern per Graph gelesen, extern aus dem Original des Echos);
  0 Tracebacks, 0 Rückgabefehler, Warteschlange 0; jede WARNING- und
  ERROR-Art einzeln eingeordnet (bekannt / neu).
- **Beleg:** Zählung je Art mit Zeitraum und Bezugsgröße (Zahl verarbeiteter
  Mails), Signaturzahl je Empfängerkopie, Inhalt der Warteschlange, Antworten
  der angestoßenen Jobs.

---

## Funktionskarten

### F1 — Stufe „Aktiviert“ (v1.12.188–199)

- **Ausgangslage:** Testpostfach, das in keiner Gateway-Verteilerliste steht.
- **Schritte:**
  0. Neu angelegtes Postfach: unter *Postfächer* **Postfächer laden** — erst
     dann steht es in der Liste (die Liste ist eine Stunde zwischengespeichert).
  1. a) *Oberfläche:* Unter *Postfächer* Haken **Aktiviert** setzen,
        speichern; danach versuchen, **Signatur** zu setzen.
     b) *Server:* dasselbe Postfach mit `sig=true` und `verarbeiten=true`
        über `POST /api/mailboxes/save` speichern (der Weg von Massenaktion,
        veralteter Seite und API).
  2. Warten, bis die Regelprobe „greift“ meldet (bis zu ~3 h; der Takt prüft
     alle 20 min). Mit eingeschalteter Zugriffsbeschränkung kommen bis zu
     ~2 h hinzu, in denen Graph das Postfach noch mit 403 [RAOP] ablehnt
     und die Probe gar nicht sendet (gemessen 28.11.2026, Raspi).
  3. Signatur in der Oberfläche einschalten, speichern.
  4. Testmail vom Postfach senden.
- **Erwartung:**
  1. a) Haken **Signatur** ausgegraut mit Hinweis, Marke „wartet auf
        Exchange“.
     b) Antwort nennt das Postfach als *zurückgestellt*; gespeichert ist nur
        „Aktiviert“, Signatur bleibt aus; Postfach steht in Verteilerliste
        und Zugriffsfreigabe.
     In beiden Fällen: Eintrag unter der ExchangeGuid gespeichert (nicht
     unter der E-Mail); Gesundheitsspalte zeigt in der Wartezeit kein ✗
     (Graph-Zugriff und Abwesenheit „⏳ Wartet“).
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

## Release 1.14.0 (Kandidat: v1.13.5, Commit folgt nach grüner CI)

Vorheriger Kandidat `b7fc5a3` (v1.13.1). Der Wechsel bringt den Fix „wartet
statt rotem ✗“ (v1.13.5), danach laufen S4 und die Prüfung der Wartezeit im
Browser erneut.

| Karte | Stand | Weg |
|---|---|---|
| S1 | Schritt 1 grün (HV1, 28.11.); Schritt 2 nach dem Tag | Weg bei HV1 nachzufragen |
| S2 | grün für Debian amd64 (HV1, 28.11.); Image unverändert gegenüber 1.12 | Kommandozeile (README) + Oberfläche (HV1) |
| S3 | grün (Raspi, 28.11.): intern eine Signatur, extern über das Gateway mit DKIM pass; Signaturzahl extern nicht ablesbar (Echo liefert nur Kopfzeilen) | Versand per Graph-Skript (Nutzerversand, keine Gateway-Oberfläche) |
| S4 | Lauf 1 (b7fc5a3) grün im Protokoll: je Gateway 40 Mails, 49 Eingänge, 49 „processed OK“, 0 Tracebacks, Warteschlange 0; Wiederholung auf dem neuen Kandidaten offen | Versand per Skript; Jobs per Browser (Oberfläche) |
| F1 | 1a grün (VM gw-test-f1, Raspi soatest1); 1b grün; 2 läuft; 3–4 offen | 1a Oberfläche (Browser), 1b API, 3 Oberfläche |
| F2 | Schritt 1 grün (HV1, 28.11.); Schritte 2–4 offen | Oberfläche (HV1) |
| F3 | grün (VM, 28.11., kostenlose Bestellung; bezahlte nicht geprüft) | Oberfläche (von Hand) |
| F4 | grün über das Relay (IONOS); Weg der Gateway-Oberfläche nicht separat | Oberfläche des Relays |
