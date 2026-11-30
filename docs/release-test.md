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

### S5 — Azure-cloud-init real (bedingt)

Pflicht, wenn sich seit dem letzten Stable-Tag der Azure-Installationsweg
geändert hat. Das entscheidet `python3 tools/release_karten.py` (git diff gegen
das Tag über `deploy/azure/`, `tools/azure-vorlage.py`, `azure-vm-setup.ps1`,
`stand-auschecken.sh`, `install-update-watcher.sh`), nicht ein Mensch. Ist die
Karte verlangt und steht sie in der Tabelle des Releases nicht auf grün, ist die
CI des Release-Commits rot (`tests/test_release_karten.py`): kein Tag.

- **Ausgangslage:** HV1, frische Debian-12-VM aus dem Cloud-Image, Benutzerdaten
  per NoCloud (`cidata`) aus `deploy/azure/cloud-init.yaml` des Kandidaten, mit
  den Platzhaltern wie in `azure-vm-setup.ps1` (`__ADMIN_USER__`,
  `__REPO_URL__`, `__KENNWORT_WARTEN__` = 0). Ablauf wie beim
  Installationstest (Skript `44-inst-test.ps1` auf HV1). Kosten: keine.
- **Schritte:**
  1. VM starten, ca. 5 min warten.
  2. `cloud-init status --long`; `grep -c "Unable to shellify"
     /var/log/cloud-init.log`; `cloud-init schema --system`.
  3. `curl -s -o /dev/null -w '%{http_code}' http://<IP>`; Version in der
     Fußzeile der Oberfläche.
  4. VM löschen.
- **Erwartung:** Status `done`, 0 × „Unable to shellify“, Schema gültig; HTTP
  200 mit dem Einrichtungsassistenten; die Fußzeile zeigt die Fassung des
  jüngsten Stable-Tags (vor dem Tag ist das noch die bisherige: die cloud-init
  checkt per `stand-auschecken.sh release` das jüngste Tag aus — geprüft wird
  hier der Installationsweg des Kandidaten, nicht sein Programmstand);
  Container `healthy`; Update-Dienst läuft (`systemctl is-active
  exo-gateway-updater`).
- **Beleg:** Ausgabe von Schritt 2 und 3, Zeitpunkt des Löschens.
- **Deckt nicht ab:** die Kennwort-Übergabe der Azure-Vorlage
  (Custom-Script-Erweiterung, `__KENNWORT_WARTEN__` > 0) und alles, was nur das
  Azure-Portal tut; dafür M1 vor jedem Go live im Marketplace.
- **Automatisch:** `tests/test_cloud_init_yaml.py` (jede cloud-config, die in
  `azuredeploy.json` eingebettete Fassung und das gebaute Marketplace-Paket:
  `runcmd`/`bootcmd` nur Befehle), `tests/test_azure_vorlage.py`.

### M1 — Marketplace: Vorschau vor Go live (bei jedem neuen Paket)

Das Angebot im Azure Marketplace bettet die cloud-init in sein Paket ein
(`tools/azure-vorlage.py --paket`). Ein Fix auf `main` erreicht es nie von
selbst, ein fehlerhaftes Paket bleibt bis zum nächsten Paket live.

- **Ausgangslage:** neues Paket im Plan `gateway-vm` hochgeladen, Publish
  abgeschlossen, Vorschau-Link im Partner Center verfügbar.
- **Schritte:**
  1. Aus der Vorschau eine Bereitstellung im **Sponsorship-Abo** (nicht DEV,
     nicht Pay-as-you-go) in eine neue Ressourcengruppe, Standardwerte des
     Assistenten, Region mit verfügbarer Größe (bei `SkuNotAvailable` andere
     Region).
  2. Auf der VM: `cloud-init status --long`; `http://<IP>` aufrufen; Anmeldung
     mit dem Anfangskennwort.
  3. Ressourcengruppe löschen, Löschung abwarten (`az group exists`).
- **Erwartung:** Status `done`, HTTP 200, Anmeldung mit dem Anfangskennwort
  geht, `admin` geht nicht; Ressourcengruppe danach nicht mehr vorhanden.
- **Beleg:** Name der Ressourcengruppe, Ausgaben aus Schritt 2, Ergebnis von
  `az group exists` nach dem Löschen. Erst danach **Go live**.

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
     (Graph-Zugriff, Abwesenheit und Transportregel „◷ Wartet“, solange genau der Richtlinien-403 vorliegt; Obergrenze 24 h).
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

## Release 1.14.0 (Kandidat `daf3dde`, v1.13.19)

Vorherige Kandidaten: `b7fc5a3` (v1.13.1), `7606f7e` (v1.13.6), `b67e8c5` (v1.13.9), `a98c67b` (v1.13.13). Die Befunde aus
den Läufen wurden vor dem Tag behoben (v1.13.5–v1.13.13: „wartet“ statt ✗,
S/MIME ohne Zertifikat sichtbar, Add-in-Frist ab Aktivierung, Update-Dialog,
Dateirechte, geplante CSP; „Wartet“ am Zustand mit Obergrenze 24 h,
`graph_token` in `/health`, Rollenabgleich). Seit `a98c67b` (v1.13.14–v1.13.19)
nur TLS-Zertifikat und Oberfläche: Staging nur als Probe, Neustart-Bedarf aus dem
Serverstand, Ablaufalarm nach Herkunft, Ausstellung als Hintergrundauftrag,
Neustart-Knopf in der Erfolgsmeldung, kein blockierender Aufruf in den Routen der
Oberfläche. Mailpfad seither unverändert (kein Unterschied in Annahme, Signatur,
S/MIME und Zustellwegen zwischen `a98c67b` und `daf3dde`).

| Karte | Stand | Weg |
|---|---|---|
| S1 | Schritt 1 grün (HV1, 28.11., 1.12.155 → 1.13.6 per Knopf); Schritt 2 grün (HV1, 30.11., Checkpoint G0 1.12.155 → v1.14.0 per Knopf im Kanal Stabil, Einzelheiten unten) | Oberfläche (HV1) |
| S2 amd64 | grün (HV1, 28.11.) | README + Oberfläche (HV1) |
| S2 arm64 | grün (Raspi, 28.11., 38f9910): TLS per PFX-Import auf der Erstkonfiguration, Kennwort gesetzt, Kanal Stabil, Schalter aus, 0 Fehler | README + Oberfläche (Browser) |
| Restore | grün (Raspi, 28.11.): Backup (.gwbak) → frische Installation → Wiederherstellen; settings.json bitgleich, Postfächer, S/MIME-Schlüssel, Containerliste gleich; Testmail signiert und S/MIME-signiert | Oberfläche (Browser) |
| S3 | grün (Raspi, 28.11.); extern über S4 Lauf 2 belegt | Versand per Graph-Skript |
| S4 | Lauf 1 (b7fc5a3) und Lauf 2 (7606f7e) grün: je Gateway 40 Mails, 49 Eingänge = 49 verarbeitet, 0 Tracebacks, Warteschlange 0; Originale 22/22 genau eine Signatur, S/MIME-Absender vollständig signiert; extern Stichprobe 15 Originale je eine Signatur. Kurzlauf 3 (a98c67b, 29.11.): je Gateway 10 Mails (intern, extern, gemischt, Anhang), 11 Eingänge = 11 verarbeitet, 0 Tracebacks, 0 ERROR, Warteschlange 0; intern 7/7 genau eine Signatur, keine Doppel, S/MIME-Absender vollständig signiert; Jobs ohne JS-Fehler; extern 8/8 Delivered an mail.de laut Message Trace (TLS1.2); Signaturprüfung der Originale als Nachprüfung, sobald echo25 wieder sendet (mail.de-Tageslimit 554 5.7.1). Gilt für `daf3dde`: Mailpfad seither unverändert | Versand per Skript; Jobs per Browser |
| F1 | grün (Raspi, soatest1, 1a–4); ✗-Fix an neuem Postfach (VM) belegt: Ablage unter GUID, „Wartet“ | 1a/3 Oberfläche (Browser), 1b API |
| F2 | grün (HV1): Schritte 1–4d einzeln belegt, Screenshots je Schritt unter `C:\Lab\gw-test\f2\` auf HV1 | Oberfläche (HV1) |
| F3 | kostenlos grün (VM, 28.11.); bezahlt nicht prüfbar — kein bezahltes Angebot eingerichtet (Certum nur Vorschau) | Oberfläche |
| F4 | grün (Raspi, 29.11., v1.13.19): DNS-01 über IONOS auf frisch geladener Seite ausgestellt; die Erfolgsmeldung trug „Es wirkt erst nach einem Neustart“ samt Knopf, die Aufgabe erschien; Klick auf „Jetzt neu starten“ → Start mit dem neuen Zertifikat, ausgeliefert auf 443 gültig bis 27.02.2027. | Oberfläche (Raspi) |
| Oberfläche (to_thread) | grün (Raspi, 29.11., v1.13.19, Browser): /settings, /settings/signature, /setup laden; Absender-Postfächer aktualisieren; Test-Benachrichtigung; Test-Mail; verify/connector ✓. verify/imap und verify/smime auf der VM (Raspi ohne diese Schritte): Antwort und Anzeige wie die Funktion liefert. Kein JS-Fehler, 0 Tracebacks. Nicht geprüft, nur AST-Test: Wächter-Rolle erteilen, S/MIME-Uploads | Oberfläche (Browser) |

### S1 Schritt 2 — Prüfliste (vorab eingetragen, Lauf auf HV1)

Ausgangslage: Testmaschine auf dem Checkpoint **G0** (v1.12.155 mit Bestand:
geänderter Gateway-Name, eine Vorlage, Admin-Kennwort gesetzt). Vor Schritt 2
`settings.json` sichern (Prüfsumme und Kopie), damit Schritt 6 vergleichen kann.
Weg: Oberfläche, Screenshot je Schritt.

| # | Schritt | Erwartung | Beleg | Ergebnis |
|---|---|---|---|---|
| 1 | Checkpoint G0 zurücksetzen, Maschine starten, anmelden | Oberfläche zeigt v1.12.155; Name, Vorlage vorhanden; Anmeldung mit dem gesetzten Kennwort | Screenshot Versionsanzeige | grün: v1.12.155, Name und Vorlage vorhanden, Anmeldung ok, `/health` ok |
| 2 | *Update & Backup* → Kanal **Stabil (Releases)** | Kanal gespeichert (Meldung am Feld) | Screenshot | grün: Kanal stand in G0 schon auf Stabil; „Auf Updates prüfen“ meldete „Update verfügbar: 1.14.0“ |
| 3 | Versionsauswahl ansehen | angeboten wird genau `v1.14.0` als neueste | Screenshot Auswahl | grün: neueste v1.14.0, nichts Neueres |
| 4 | **Jetzt aktualisieren** | nach dem Neustart zeigt die Oberfläche 1.14.0; `/health` ok mit `smtp_listener`; Container *healthy*; Port 25 lauscht | Screenshot, `/health`-Antwort | grün: nach rund 2 min 1.14.0, `/health` ok mit `smtp_listener`, Container healthy (0 Neustarts), Port 25 lauscht |
| 5 | Einstellungen ansehen | Name, Vorlage, Kennwort und Kanal unverändert | Screenshot | grün: Name, Vorlage, Kanal unverändert, Anmeldung mit dem Kennwort ok |
| 6 | `settings.json` gegen die Sicherung | Unterschied höchstens `UPDATE_CHANNEL` | Diff | grün mit Vermerk: `UPDATE_CHANNEL` gleich; vier interne Fassungsmerker der Add-in-Manifeste/Teams-App angehoben (1.12.155 → 1.12.155.1 bzw. 1.12.156), geschrieben noch vom Prozess 1.12.155 vor dem Update (Fassungsform und fehlendes Feld `grund` gibt es erst ab v1.12.161); keine Folgeaufgabe |
| 7 | Protokoll seit dem Start | 0 × `ERROR`, 0 × Traceback, keine Zeile „Nicht deklarierte Einstellungen“ | Protokollauszug | grün: 0 ERROR, 0 Traceback, 0 „Nicht deklarierte Einstellungen“ |
| 8 | *Einrichtung* → *Verbindungstest & Abnahme* | Seite lädt ohne Fehler; keine neue offene Aufgabe außer denen, die ein „Zu tun“ im CHANGELOG zwischen 1.12.155 und 1.14.0 nennt | Screenshot | grün: Seite ohne Fehler; „0 offene Aufgaben“ |
| 9 | Maschine herunterfahren | — | — | grün |

Fällt ein Schritt durch, wird der Befund geklärt, bevor v1.14.0 weiter im
Kanal Stabil angeboten wird.
