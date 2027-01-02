# Changelog — EXO Signature Gateway

Format: `v[VERSION] — [Datum] — [Kurzbeschreibung]`  
Wichtige Bugfixes werden mit Ursache dokumentiert.

---

## v1.20.0-beta.73 — 2027-01-02 — Mailprotokoll: ACME-Antwort und Regelprobe

- **Mailprotokoll:** Die Antwort an die Zertifizierungsstelle bei der Zertifikatsbestellung (ACME) steht jetzt mit einer Zeile „Vom Gateway selbst“ im Protokoll, Betreff „Antwort an die Zertifizierungsstelle (ACME)“, mit dem Weg (SMTP, Graph, direkt an den Mailserver) oder „wartet auf erneute Zustellung“. Der echte Betreff trägt das Challenge-Token und erscheint deshalb nicht
- Die Regelprobe („Regel prüfen“ unter Postfächer) steht beim Senden mit einer Zeile „Vom Gateway selbst“ im Protokoll, Betreff „Selbsttest der Mailregel“, auch wenn sie nicht gesendet werden konnte. Kommt sie am Gateway an, wird sie wie bisher verworfen, jetzt aber ohne zweite Zeile. Bisher stand bei der Ankunft eine Zeile „Regelprobe“ mit dem vollständigen Betreff samt Kennung der Probe im Protokoll. Ältere Zeilen dieser Art bleiben stehen, bis die Aufbewahrungsfrist des Protokolls sie entfernt
- Beide zählen nicht in der Stundenübersicht und nicht in der Bilanz der bearbeiteten Post

**Zu tun:** nichts.

## v1.20.0-beta.72 — 2027-01-02 — Pakete des Betriebssystems: keine falsche Meldung „gescheitert“

- **Automatisch aktualisieren:** Der Update-Dienst nahm den Auftrag für die Pakete des Betriebssystems weg, bevor er „läuft“ meldete. Sah die nächtliche Automatik genau dazwischen nach, fand sie weder Auftrag noch Status und schickte eine Mail „gescheitert“, obwohl die Pakete danach eingespielt wurden. Der Dienst meldet jetzt zuerst und nimmt den Auftrag erst danach weg, auf jedem Weg
- Der Hinweis in den Benachrichtigungen nennt den Weg jetzt richtig: Betrieb → Gateway aktualisieren → Automatisch aktualisieren
- Der Speichern-Knopf unter „Automatisch aktualisieren“ hat die Farbe der übrigen Speichern-Knöpfe

**Zu tun:** nichts. Der Update-Dienst übernimmt die neue Fassung beim nächsten Update.

## v1.20.0-beta.71 — 2027-01-02 — Mailprotokoll: eigene Mail in der Warteschlange, Betreff lesbar

- **Mailprotokoll:** Landet eine eigene Mail des Gateways in der Warteschlange, weil kein Zustellweg sie annahm, sagt ihre Zeile jetzt „wartet auf erneute Zustellung“ statt „gesendet über SMTP“. Die spätere Zustellung erscheint wie bei jeder Mail aus der Warteschlange als „Verzögert zugestellt“
- Im Betreff werden lange Zeichenfolgen nur noch ausgeblendet, wenn sie Buchstaben und Ziffern mischen, wie bei einem Schlüssel. Lange Wörter wie „Zertifikatsbestellung“ bleiben stehen
- Die Signatur-Vorschau im Webmail des Notbetriebs liest nichts mehr aus dem Mailprotokoll

**Zu tun:** nichts.

## v1.20.0-beta.70 — 2027-01-02 — Eigene Mails des Gateways im Mailprotokoll

- **Mailprotokoll:** Jede Mail, die das Gateway selbst schreibt, steht jetzt beim Versand mit genau einer Zeile im Protokoll, Aktion „Vom Gateway selbst“: Meldungen und Berichte, Nachrichten des E-Mail-Portals (Benachrichtigung, Zugangscode, Lesebestätigung, Antwort), Mails an Mitarbeiter zu ihrem Zertifikat, Unzustellbarkeitsmeldungen und die Abwesenheitsantwort des Gateways. Die Zeile nennt das Endergebnis und den Weg (SMTP, Graph oder Notbetrieb), auch wenn der erste Weg scheitert und ein zweiter greift, und sie erscheint auch dann, wenn keiner die Mail annahm
- Im Betreff stehen keine Links, Zugangscodes oder Kennwörter; sie erscheinen als „…“
- Nach einem Neustart erscheinen eigene Mails nicht mehr als „Zugestellt (nachgetragen)“
- Schickt Exchange eine eigene Mail noch einmal ans Gateway, vermerkt die Zeile dazu „Rücklauf einer Mail des Gateways selbst über Exchange“
- Zählungen und Bilanz der bearbeiteten Post und die Stundenübersicht zählen eigene Mails nicht mit

**Zu tun:** nichts.

## v1.20.0-beta.69 — 2027-01-02 — USt-IdNr. im EU-Ausland

- **Lizenz & Konto → Abrechnungsdaten:** Das Feld für die USt-IdNr. sagt jetzt, dass sie in der EU außerhalb Deutschlands Pflicht ist. Liegt deine Rechnungsanschrift dort und fehlt die Nummer, lehnt der Hub bezahlte Bestellungen und Lizenzkäufe mit einem Hinweis ab; die Karte lässt sich weiter hinterlegen, Kostenloses bleibt frei

**Zu tun:** nichts, wenn deine Rechnungsanschrift in Deutschland oder außerhalb der EU liegt. Sonst trage die USt-IdNr. bei den Abrechnungsdaten ein.

## v1.20.0-beta.68 — 2027-01-02 — Datenschutzerklärung 1.11

- **Datenschutzerklärung 1.11:** beschreibt, auf welchen Wegen private Schlüssel das Gateway verlassen (nur auf deine Veranlassung: automatische Sicherung, immer verschlüsselt; Backup, Export oder Schlüssel zum Herunterladen; Übernahme in deinen Azure Key Vault), die automatische Sicherung nach OneDrive, Dropbox oder in einen eigenen Ordner samt Aufbewahrung am Zielort, und die freiwilligen Einrichtungsdaten mit sofortigem Löschen beim Ausschalten
- Eine neue Fassung der Datenschutzerklärung erscheint jetzt wie eine neue Preisliste als Aufgabe mit Banner („Neue Fassung ansehen“), ohne Zustimmung. Sind beide neu, zeigt das Fenster beide nacheinander

**Zu tun:** nichts. Die neue Fassung unter „Rechtliche Dokumente“ ansehen, wenn der Hinweis erscheint.

## v1.20.0-beta.67 — 2027-01-02 — Einrichtungsdaten zum Hub übermitteln (freiwillig)

- **Lizenz & Konto → Anbindung:** Neuer Schalter „Einrichtungsdaten zum Hub übermitteln“, ab Werk aus. Eingeschaltet schickt ein verbundenes Gateway mit seiner Abfrage der Berechtigung genau sieben Angaben mit: Update-Kanal, Betriebsart, ob nur Signaturen oder auch S/MIME genutzt werden (ohne Anzahl), und ob zentrale Abwesenheit, Exchange lokal, Ausfallschutz und SMTP-Relay eingeschaltet sind. Jede Angabe ist eine Auswahl oder ja/nein, keine Zahl und kein Name. Unter „Was genau gesendet würde“ stehen die Werte so, wie sie übertragen würden. Ausgeschaltet fehlt die Angabe in jeder Anfrage an den Hub
- Schaltest du es aus, meldet das Gateway das sofort an den Hub, und der löscht die Angaben. Ist der Hub gerade nicht erreichbar, geht die Meldung mit der nächsten Abfrage. Das Gateway hält fest, wann und von wem der Schalter gesetzt wurde; das Änderungsprotokoll zeigt es
- **Änderungsprotokoll:** Hält jetzt auch fest, wenn die automatische Sicherung nach einer Rücksicherung ausgeschaltet bleiben soll

**Zu tun:** nichts.

## v1.20.0-beta.66 — 2027-01-02 — Pakete des Betriebssystems einspielen, automatisch aktualisieren

- **Betriebssystem:** Unter *Betrieb → Updates* spielt „Pakete des Betriebssystems einspielen“ die anstehenden Pakete des Hosts ein. Der Update-Dienst startet dafür eine eigene systemd-Einheit `exo-gateway-os-update` mit festen Befehlen: `apt-get update`, dann `apt-get upgrade --with-new-pkgs` mit den vorhandenen Konfigurationsdateien. Es wird nichts entfernt, keine Paketquelle hinzugefügt und nicht auf eine neue Debian-Hauptversion gewechselt. Vorher prüft er den freien Platz auf `/` und `/boot` und ob eine frühere Installation unvollständig ist. Ist die Paketverwaltung gerade belegt, etwa durch automatische Updates, wird nichts erzwungen. Steht die Docker-Engine unter den Paketen, sagt das der Bestätigungsdialog, und danach prüft der Dienst, ob Gateway und Versand wieder gesund laufen. Der letzte Lauf steht mit eingespielten und zurückgehaltenen Paketen und dem Protokoll auf der Karte. Einen Neustart des Hosts löst der Lauf nie selbst aus; verlangt der Host einen, gilt der Knopf „Host neu starten“
- Update des Gateways, Pakete des Betriebssystems und Neustart des Hosts laufen nie gleichzeitig. Ein Neustart des Containers wartet, bis die Pakete eingespielt sind
- Für Pakete des Betriebssystems gibt es keine Rücknahme. Das steht neben dem Knopf
- **Automatisch aktualisieren:** Neu unter *Betrieb → Updates*, ab Werk aus. Im Nachtfenster (Beginn und Länge einstellbar, Vorgabe 03:00 für drei Stunden) kommt erst das Gateway: Gibt es im eingestellten Kanal eine neuere Fassung, wird sie eingespielt, mit der Sicherung vor dem Update und der Rücknahme, wenn sie nicht gesund startet. Danach, und nur wenn das gelang oder keines nötig war, folgen die Pakete des Betriebssystems, sofern welche anstehen. Beides lässt sich einzeln einschalten. Ein Schritt beginnt nur, wenn bis zum Fensterende noch genug Zeit ist (Gateway 30, Betriebssystem 45 Minuten); was läuft, läuft zu Ende. Den Host startet die Automatik nie neu. Nach einer Nacht, in der etwas eingespielt wurde oder scheiterte, geht eine Mail an die Benachrichtigungsadresse (abschaltbar unter *Einstellungen → Benachrichtigungen*)

**Zu tun:** nichts. Der Update-Dienst übernimmt die neue Fassung mit dem Update von selbst.

## v1.20.0-beta.65 — 2027-01-02 — Update-Kanal einer neuen Installation

- Eine neue Installation aus einer Beta (`bash stand-auschecken.sh main`) stand in *Betrieb → Updates* auf dem Kanal Stabil, und das nächste Update hätte das Stabil-Release statt der nächsten Beta geholt. Jetzt übernimmt eine neue Installation beim ersten Start den Kanal ihrer Fassung: Beta aus einer Beta, sonst Stabil. Bestehende Installationen behalten ihren Kanal

**Zu tun:** Hast du ein Gateway aus einer Beta neu aufgesetzt und soll es auf Beta bleiben, sieh unter *Einstellungen → Betrieb → Updates* nach, dass der Kanal „Beta“ gewählt ist.

## v1.20.0-beta.64 — 2027-01-02 — Komponenten: bewusst zurückgehaltene Pakete

- *Betrieb → Updates → Komponenten* zählt ein Python-Paket, das bewusst auf seiner Fassung bleibt, nicht mehr als veraltet. Es steht unter „bewusst zurückgehalten“ mit dem Grund. Derzeit ist das webauthn 3.0.1: 3.1.0 stellt ES384 an die erste Stelle der Verfahren und prüft Bestätigungen strenger, das wird erst nach einem Test der Anmeldung mit Passkey übernommen

**Zu tun:** nichts.

## v1.20.0-beta.63 — 2027-01-02 — Warnung bei fremder Stop-Regel vor den Gateway-Regeln

- **Transportregeln:** Steht eine fremde aktive Regel mit „Weitere Regeln nicht verarbeiten“ vor einer Regel des Gateways, auch vor den eingehenden S/MIME-Regeln, erreicht die Post, auf die sie zutrifft, das Gateway nicht: ausgehend ohne Signatur und S/MIME, eingehend ohne Entschlüsseln. Das Gateway liest die Regeln jetzt beim Start einer neuen Fassung, nach der Connector-Einrichtung, mit „Regeln prüfen“ und einmal am Tag. Findet es eine solche Regel, erscheint die Aufgabe „Fremde Transportregel steht vor den Gateway-Regeln“ mit ihrem Namen und Rang. Ausgeschaltete Regeln und Regeln im Testmodus zählen nicht. Lassen sich die Regeln nicht lesen, zeigt die Abnahme „unbekannt“ statt „in Ordnung“

**Zu tun:** Erscheint die Aufgabe, schiebe die genannte Regel im Exchange Admin Center unter *Nachrichtenfluss → Regeln* hinter die Regeln des Gateways, oder wähle bei ihr „Weitere Regeln nicht verarbeiten“ ab. Danach in der Einrichtung „Regeln prüfen“.

## v1.20.0-beta.62 — 2027-01-02 — Automatische Sicherung nach einer Rücksicherung

- **Automatische Sicherung:** Nach einer Rücksicherung auf einem neuen Server war sie aus, und die Abnahme zeigte „entfällt“, als wäre sie nie eingerichtet gewesen. Ihr Zugang und ihr Kennwort stehen bewusst in keinem Backup. Jetzt trägt jedes Backup nur den Vermerk, ob sie an war und welche Art von Ziel sie hatte. War sie an, erscheint nach der Rücksicherung die Aufgabe „Automatische Sicherung prüfen“ mit dem bisherigen Ziel, bis du sie neu einrichtest oder auf ihrer Karte „Aus lassen“ wählst. War sie aus, gibt es keine Meldung

**Zu tun:** nichts. Backups aus früheren Fassungen tragen den Vermerk nicht; richte die automatische Sicherung nach einer Rücksicherung daraus selbst neu ein.

## v1.20.0-beta.61 — 2027-01-02 — Update: „Letztes Update“ gleich nach dem Ergebnis

- *Betrieb → Updates → Letztes Update* zeigte nach einem Update weiter das vorige, auch nach dem Neuladen, bis der Ergebnisdialog geschlossen oder ein neues Update begonnen wurde. Jetzt gilt ein Ergebnis gleich als letztes Update, ob Erfolg oder Fehler

**Zu tun:** nichts.

## v1.20.0-beta.60 — 2027-01-02 — Sicherung vor jedem Update

- **Sicherung vor dem Update:** Der Update-Dienst sichert vor jedem Update die Einstellungen und Daten des Gateways auf dem Host, in `<Ordner>-sicherung/` neben dem Installationsordner (nur root). Das geschieht im laufenden Betrieb, ohne Auszeit; Datenbanken werden über SQLite stimmig kopiert
- Scheitert die Sicherung (zu wenig Platz, Ordner nicht beschreibbar, Datenbank länger gesperrt), startet das Update nicht, und das Gateway läuft unverändert weiter. Dateien, die während der Sicherung verschwinden (etwa eine gerade zugestellte Mail), werden übersprungen; eine beschädigte Datenbank wird unverändert mitgenommen und gemeldet
- Es bleiben höchstens drei Sicherungen, keine älter als 30 Tage, die jüngste immer. Aufgeräumt wird auch ohne Update einmal am Tag. *Betrieb → Updates* zeigt unter dem Backup-Schalter, wann zuletzt gesichert wurde
- Nicht darin: Mailprotokoll, Zähler des Relays, Protokolldateien, Zwischenspeicher und Notbetrieb. Das Mailprotokoll steckt weiter in der täglichen Sicherung
- **Zurückspielen** auf dem Host mit `tools/vor_update_sicherung.py`, beschrieben in `docs/betrieb.md` unter *Zurück auf den Stand vor dem Update*. Aus der Sicherung kommen Programmstand, Einstellungen, Vorlagen, Geräte und Sende-Identitäten; was sich im Betrieb bewegt (zurückgehaltene Mails, Zertifikate und Schlüssel, Bestellungen, Geheimnisse), bleibt auf dem heutigen Stand. Einzelne Bereiche lassen sich ausdrücklich aus der Sicherung nehmen. Vorher nennt das Werkzeug, was dabei verloren geht, und verlangt eine Bestätigung. Update und Zurückspielen laufen nie gleichzeitig. Bricht das Zurückspielen ab, geht es weiter oder ganz zurück auf heute, samt Programmstand und Abbild. Lief die ältere Fassung dabei schon an, behält der Weg zurück auf heute, was sie an Post angenommen hat, und nennt es. Mailprotokoll und Protokolle werden beim Zurückspielen nur verschoben, nie gelöscht. Das Werkzeug arbeitet mit `docker compose` und mit `docker-compose`

**Zu tun:** nichts. Der Update-Dienst kommt mit dem Update.

## v1.20.0-beta.59 — 2027-01-02 — Diagnosepaket

- **Diagnosepaket:** Es enthält zu Bestellungen nur noch fest vorgegebene Angaben.

**Zu tun:** nichts.

## v1.20.0-beta.58 — 2027-01-02 — Update: Anzeige ab dem ersten Augenblick richtig

- **Kurz nach dem Start eines Updates** konnte *Betrieb → Updates* „Kein laufender Update-Vorgang mehr vermerkt“ zeigen, obwohl das Update lief. Der Update-Dienst nahm den Auftrag weg und fragte dann GitHub ab (bis 30 Sekunden), bevor er zum ersten Mal „läuft“ vermerkte; dazwischen sah die Seite weder Auftrag noch Vorgang. Stand von einem früheren Update noch ein ungelesener Erfolg der laufenden Fassung, erschien an dieser Stelle sogar vorschnell *Update erfolgreich*
- Jetzt vermerkt der Update-Dienst „läuft“, bevor er den Auftrag wegnimmt. Solange der Auftrag noch liegt, zeigt die Seite „Der Auftrag liegt beim Update-Dienst“. Holt der Dienst ihn nicht binnen zwei Minuten ab, zieht das Gateway ihn zurück und sagt es, statt endlos „läuft“ zu zeigen
- Ein Ergebnis von vorher gilt nach einem neuen Auftrag nicht mehr: Es wandert beim Auftrag unter *Letztes Update*
- *Letztes Update* wird während des Updates mitgeführt und steht nach dem Ergebnis auf dem neuen Stand, ohne die Seite neu zu laden

**Zu tun:** nichts. Der Update-Dienst kommt mit dem Update; seine Hälfte wirkt ab dem Update danach, die des Gateways sofort.

## v1.20.0-beta.57 — 2027-01-02 — Update: eine bestimmte Beta einspielen

- **Bestimmte Beta:** Im Kanal *Beta* lässt sich unter *Betrieb → Updates → Bestimmte Beta* genau eine Fassung eintragen, etwa `1.20.0-beta.52`, statt immer die jüngste zu nehmen. Der Stand kommt allein aus der signierten Liste dieser Beta und muss auf dem Zweig *beta* liegen; fehlt die Liste oder passt sie nicht, bleibt alles, wie es ist, und die Meldung sagt warum. Einzeln wählbar sind Betas ab 1.20.0-beta.52
- Auf eine ältere Beta als die laufende geht es nur über den Knopf *Zurück auf v…* mit dem Hinweis zum Zurück. Ohne Eintrag verhält sich das Update wie bisher
- Der Update-Dienst auf dem Host braucht dafür diese Fassung. Ein älterer bekommt keine bestimmte Beta, das Gateway meldet es am Knopf
- Das fertige Abbild einer bestimmten Beta holt der laufende Update-Dienst mit seinem eigenen Werkzeug und Schlüssel. So lädt auch eine Beta ab 1.20.0-beta.52 ihr geprüftes Abbild, statt auf dem Host zu bauen
- Eine bestimmte Beta gibt es nur bei GitHub. Ist GitHub nicht erreichbar, bricht das Update ab und ändert nichts, statt die jüngste Beta von der Webseite zu nehmen. Nach dem Zurück auf eine Beta vor dieser Fassung fehlt das Feld *Bestimmte Beta*, von dort geht es nur auf die jüngste
- **Kanal Stabil mit Ziel-Version:** War GitHub nicht erreichbar, nahm das Update die jüngste stabile Fassung von der Webseite, auch wenn eine andere gewählt war. Jetzt bricht es ab und ändert nichts, wenn die Webseite nicht genau die gewählte anbietet
- *Update erfolgreich* erscheint nur noch für die Fassung, die gerade läuft. Ein älterer, nie bestätigter Erfolg, etwa nach einem Wechsel des Stands von Hand, gilt als gelesen und steht unter *Letztes Update*

**Zu tun:** nichts. Der Update-Dienst kommt mit dem Update.

## v1.20.0-beta.56 — 2027-01-02 — Python-Pakete: neuer Stand innerhalb der Linie

- **Gateway-Abbild:** 23 Python-Pakete auf den neuesten Stand ihrer Linie, darunter cryptography 50.0.2 (mit OpenSSL 4.0.3), pyOpenSSL 26.5.1, msal 1.40.0, sqlcipher3 0.5.7 (SQLCipher 4.12.0, SQLite 3.51.1), starlette 1.11.2 und FastAPI 0.139.2
- Neuere Linien einzelner Pakete zeigt *Betrieb → Updates → Komponenten* als „noch nicht übernommen“
- Eine mit dem bisherigen sqlcipher3 angelegte Notbetriebs-Datenbank öffnet und beschreibt die neue Fassung. Nach einem Zurück auf die vorige Fassung öffnet sie wieder

**Zu tun:** nichts.

## v1.20.0-beta.55 — 2027-01-02 — Exchange-Modul 3.11.1

- **Gateway-Abbild:** ExchangeOnlineManagement 3.10.1 → 3.11.1. Die Versionshinweise von Microsoft nennen für 3.11.1 nur ein zusätzliches Cmdlet für Defender for Office 365

**Zu tun:** nichts.

## v1.20.0-beta.54 — 2027-01-02 — PowerShell 7.6.11

- **Gateway-Abbild:** PowerShell 7.6.2 → 7.6.11, dieselbe Linie 7.6 mit den Korrekturen seither. Das Exchange-Modul verlangt ab 3.10 mindestens PowerShell 7.6

**Zu tun:** nichts.

## v1.20.0-beta.53 — 2027-01-02 — Basisabbilder: Python 3.11.18, Alpine 3.22.8

- **Gateway-Abbild:** neuer Stand von `python:3.11-slim` (Python 3.11.18 auf Debian 13) mit den Debian-Updates seit dem letzten Bau
- **Versand-Container:** neuer Stand von `alpine:3.22` (Alpine 3.22.8). Postfix bleibt 3.10.15

**Zu tun:** nichts. Das Update bringt die neuen Abbilder mit.

## v1.20.0-beta.52 — 2027-01-02 — Komponenten: Abfrage nur mit „Nach Updates sehen“, klarere Anzeige

- **Komponenten:** Das Soll fragt das Gateway nur dann einmal am Tag von selbst ab, wenn **„Nach Updates sehen“** an ist. Ist es aus, fragt es nur auf **Soll jetzt abfragen**, und die Seite sagt das. Die Ziele der Abfrage stehen in den Hintergründen unter „Komponenten: Ist und Soll“
- Ein Soll, das älter als drei Tage ist, gilt als „unbekannt“ mit Datum
- Pakete des Host und Python-Pakete zeigen Ist und Soll als Zahl der veralteten, etwa „369 von 1297 veraltet“ gegen „0 veraltet“. Beim Host steht dazu, wie viele davon Sicherheitsupdates sind, und diese stehen in der Liste zuerst
- „Neustart nötig“ zeigt als Zustand „nötig“ oder „in Ordnung“, „Automatische Updates“ zeigt „ausgeschaltet“ oder „in Ordnung“

**Zu tun:** nichts. Willst du das Soll täglich sehen, lass „Nach Updates sehen“ an.

## v1.20.0-beta.51 — 2027-01-02 — Updates des Hosts: Alter der Paketlisten am täglichen Lauf

- **Komponenten, Host:** Ob die Paketlisten zu alt sind, misst das Gateway am letzten erfolgreichen täglichen Abruf von Debian oder an der jüngsten Paketliste, je nachdem, was jünger ist. Ein `sudo apt update` von Hand zählt damit ebenfalls
- Veraltete Pakete, zu denen apt mehrere Angaben zu Abhängigkeiten anhängt, zählt das Gateway jetzt mit

**Zu tun:** nichts.

## v1.20.0-beta.50 — 2027-01-02 — Python-Pakete: Linie unter 1.0, neuere Linien sichtbar

- **Komponenten, Python-Pakete:** Bei Paketen unter 1.0 gilt als Linie die Nebenversion, etwa 0.139 bei FastAPI. Dort kann schon die Nebenversion Bestehendes ändern, darum ist das Soll nur die neueste Fassung mit derselben Nebenversion
- Gibt es eine neuere Linie, die das Gateway noch nicht übernommen hat, steht sie bei den Einzelheiten als „mit neuerer Linie, noch nicht übernommen“. Das ist kein Fehler und ändert den Zustand nicht

**Zu tun:** nichts.

## v1.20.0-beta.49 — 2027-01-02 — Updates des Hosts: jedes veraltete Paket gezählt

- **Komponenten, Host:** Veraltete Pakete zählt das Gateway jetzt vollständig, auch die, bei denen apt eine Angabe zu ersetzten Paketen anhängt. Darunter sind oft Sicherheitsupdates. Ist eine Zeile trotzdem nicht lesbar oder scheitert die Rechnung auf dem Host, steht „unbekannt“ mit Grund
- Ob die Paketlisten zu alt sind, misst das Gateway am letzten Laden der Listen, nicht am Datum der Quelle. Das Alter steht als „Paketlisten geladen“ bei den Einzelheiten
- Die Angaben von apt liest der Update-Dienst jetzt auch auf Hosts mit anderer Systemsprache richtig

**Zu tun:** nichts.

## v1.20.0-beta.48 — 2027-01-02 — Betrieb → Updates: Komponenten mit Ist und Soll

- **Komponenten: Ist und Soll** (Betrieb → Updates): Für jede Komponente steht, welche Fassung läuft und welche die neueste derselben Linie ist:
  - **Gateway-Abbild:** Python 3.11, PowerShell 7.6, ExchangeOnlineManagement 3, die Python-Pakete, OpenSSL und das Basisabbild
  - **Versand-Container:** Alpine 3.22 und Postfix
  - **Host:** veraltete Pakete mit Herkunft und Kennzeichen „Sicherheitsupdate“, die Docker-Engine, automatische Updates mit letztem Lauf und Ergebnis, Neustart nötig
- Das Soll fragt das Gateway einmal am Tag bei den Quellen ab, mit dem Knopf **Soll jetzt abfragen** auch sofort: Docker Hub, GitHub, PowerShell Gallery, PyPI, Debian, Alpine. Ist eine Quelle nicht erreichbar oder ein Wert nicht lesbar, steht „unbekannt“, nie „aktuell“
- Veraltete Pakete des Hosts rechnet der Update-Dienst gegen die Paketlisten des Hosts, ohne etwas einzuspielen. Sind die Listen älter als drei Tage, steht „unbekannt“ mit dem Befehl zum Auffrischen
- **Docker-Engine:** Stammt sie aus der Paketquelle von Docker (download.docker.com, so richtet es die Azure-Vorlage ein), erfassen die automatischen Updates von Debian sie ab Werk nicht. Die Betriebssystem-Karte sagt das jetzt ausdrücklich
- Die Zeile zu den automatischen Updates nennt den Umfang: ab Werk Sicherheitsupdates und Punktversionen von Debian, oder nur Sicherheitsupdates

**Zu tun:** nichts. Die Angaben des Hosts erscheinen nach dem Update mit dem nächsten Lauf des Update-Dienstes, spätestens nach sechs Stunden.

## v1.20.0-beta.47 — 2027-01-01 — Rückbau erkennt „nicht vorhanden“ an der Meldung von Exchange Online

- **Rückbau:** Ob ein gesuchtes Objekt fehlt oder nur nicht lesbar ist, erkennt der Rückbau jetzt am Fehlertyp, den Exchange Online selbst meldet. Ein fehlendes Objekt hält den Rückbau damit nicht mehr auf. Jeder andere Fehler hält ihn weiterhin vor dem ersten Entfernen an

**Zu tun:** nichts.

## v1.20.0-beta.46 — 2027-01-01 — Rückbau: fehlendes Cmdlet heißt „nicht lesbar“

- **Rückbau:** Fehlt dem Gateway in Exchange die Rolle für ein Cmdlet (etwa zum Lesen der Verteilerlisten), galt das gesuchte Objekt bisher als „nicht vorhanden“. Jetzt ist es „nicht lesbar“, und der Rückbau entfernt nichts

**Zu tun:** nichts.

## v1.20.0-beta.45 — 2027-01-01 — Gateway-Name: Meldung je nach Lage, Rückbau liest streng

- **Connector neu einrichten und S/MIME-Regeln:** Stehen die Objekte nur unter dem früheren Namen in Exchange, sagt die Meldung, dass du diesen Namen wieder einträgst. Stehen sie doppelt da, unter dem eingestellten und einem früheren Namen, nennt sie die Transportregeln und Connectoren des früheren Namens einzeln: Entferne sie im Exchange Admin Center, zuerst die Regeln, dann die Connectoren, und erst, wenn der Satz unter dem eingestellten Namen vollständig und aktiv ist
- **Rückbau:** Jedes gesuchte Objekt wird so gelesen, dass „gibt es nicht“ und „nicht lesbar“ verschieden sind. Ist eines nicht lesbar (etwa bei einer Drosselung durch Exchange), entfernt der Rückbau nichts und nennt es. Bisher galt ein Lesefehler als „nicht vorhanden“: Fehlte dadurch die eigene Transportregel in der Liste, wurde der Connector entfernt, auf den sie weiter zeigt
- **Einstellungen → Gateway-Name:** Der Abgleich nach dem Speichern umfasst nur die Verteilerliste. Bei eingeschalteter Zugriffsbeschränkung der App legte er sonst sofort Gruppe und Richtlinie unter dem neuen Namen an

**Zu tun:** nichts.

## v1.20.0-beta.44 — 2027-01-01 — Gateway-Name geändert: keine zweiten Regeln, Rückbau hält bei alten an

- **Connector neu einrichten und S/MIME-Regeln:** Gibt es in Exchange schon Connectoren dieses Gateways unter einem anderen Namen (Ziel ist der eigene Hostname, Vermerk „##Managed by …“), legen beide nichts an und nennen den früheren Namen. Bisher entstanden nach einer Umbenennung neue Connectoren und Regeln neben den alten, und die alten griffen weiter
- **Rückbau:** Leitet eine aktive Transportregel unter einem anderen Namen zu diesem Gateway, entfernt der Rückbau nichts und nennt die Regel. Sonst leitete sie nach dem Rückbau an ein Gateway, das es nicht mehr gibt, und die Post bliebe in Exchange hängen. Mitentfernen lässt sie sich nur ausdrücklich mit `--auch-regel "<Name>"`. Ebenso bricht er vor dem ersten Entfernen ab, wenn Regeln, Connectoren oder der Dienstprinzipal der App nicht lesbar sind. Bisher fehlten bei einem Lesefehler die FullAccess-Rechte und Rollen still in der Liste
- **Einstellungen → Gateway-Name:** Die Warnung beim Speichern erscheint nur noch, wenn der neue Name von dem abweicht, unter dem die Regeln in Exchange stehen. Wer zum Namen in Exchange zurückkehrt, repariert und wird nicht mehr gewarnt. Nach dem Speichern wird die Verteilerliste gleich unter dem neuen Namen abgeglichen: Ein Fehler vom Abgleich unter dem alten Namen bleibt nicht bis zum nächsten Speichern der Postfachliste stehen
- **Add-in-Fassung:** Kehrt das Manifest zu einem früheren Inhalt zurück (etwa nach Umbenennen und Zurückbenennen) und liegt genau dessen Fassung im Admin Center, gilt sie wieder. Bisher zählte jede Umbenennung die Fassung hoch, und die Abnahme verlangte ein Hochladen, das nichts Neues brachte

**Zu tun:** nichts.

## v1.20.0-beta.43 — 2027-01-01 — Portal: Mailrahmen passt auch bei Tabellen-Newslettern, Floats und Überlauf

- **Portal für Empfänger ohne Zertifikat:** Die Höhe des Mailrahmens wird jetzt ohne den Rahmen selbst gemessen. Mails mit einer Tabelle über die volle Höhe (übliche Newsletter-Form) oder einem Block mit Bildschirmhöhe wuchsen sonst weiter, und Mails mit Floats, festen Höhen mit Überlauf oder absolut platziertem Inhalt bekamen einen zu kleinen Rahmen, in dem nur gescrollt werden konnte. Die Seite springt beim Messen nicht

**Zu tun:** nichts.

## v1.20.0-beta.42 — 2027-01-01 — Portal: Mailrahmen wächst nicht mehr, Ersatzschrift für Mails ohne Schriftangabe

- **Portal für Empfänger ohne Zertifikat:** Bei Mails, deren Inhalt die ganze Höhe einnimmt (häufig bei Vorlagen aus Newsletter-Programmen) oder die ohne DOCTYPE kommen, wurde der Rahmen um die Mail bei jeder Neuberechnung 8 px höher, und unter der Mail entstand eine lange leere Fläche. Jetzt richtet sich der Rahmen nach dem Inhalt und bleibt stehen
- **Schrift:** Mails ohne eigene Schriftangabe erschienen in der Serifenschrift des Browsers. Jetzt bekommen sie eine Systemschrift. Schriftangaben der Mail selbst gelten wie bisher

**Zu tun:** nichts.

## v1.20.0-beta.41 — 2027-01-01 — Ausfallschutz: Kontakte auch ohne Kalender, Fehler bei Kalender und Kontakten sichtbar

- **Kalender und Kontakte für den Notfall:** Scheiterte beim Abgleich der Kalender eines Postfachs (etwa weil der App Calendars.Read fehlt), wurden auch dessen Kontakte nicht kopiert. Jetzt sind es zwei getrennte Schritte, die Kontakte kommen auch ohne Kalender
- **Anzeige:** *Notbetrieb → Letzter Abgleich* zählt die Fehler bei Kalender und Kontakten mit („Fehler bei Kalender/Kontakten“), ebenso die Abschlusszeile des Abgleichs im Protokoll. Bisher wurden sie nur einzeln protokolliert
- **Abnahme, Prüfpunkt Kontakte:** Der Hinweis nannte einen Schritt „Betriebsmodus“, den es in der Einrichtung nicht gibt. Jetzt: *Einstellungen → Einrichtung → Schritt Modus & Funktionen → „Fehlende Berechtigungen erteilen“*

**Zu tun:** nichts.

## v1.20.0-beta.40 — 2027-01-01 — Postfachprüfung meldet ein gescheitertes Hinzufügen zur Verteilerliste

- **Verteilerliste:** Fehlte ein Postfach in der Verteilerliste und scheiterte das Hinzufügen, meldete die Postfachprüfung es trotzdem als Mitglied, sobald in der Fehlermeldung das Wort „member“ vorkam. Das traf auch den Fall, dass der App das nötige Exchange-Cmdlet fehlt: Die Liste blieb leer, die Prüfung grün. Jetzt zählt nur die eindeutige Meldung „already a member“ als Mitglied. Jeder andere Fehler zeigt die Prüfung unter *Postfächer* als Fehler mit dem Grund, und er steht im Protokoll
- **Graph++, FullAccess:** Konnte das Gateway den Dienstprinzipal der App in Exchange nicht lesen oder fand es ihn nicht, wurde die Prüfung des Postfachzugriffs still übersprungen. Jetzt ist das ein Fehler mit Grund

**Zu tun:** nichts. Zeigt die Postfachprüfung danach einen Fehler, steht der Grund dabei.

## v1.20.0-beta.39 — 2027-01-01 — Mehrere Firmen: Knopf nach dem Speichern; Ausfallschutz nennt fehlende Rechte

- **Mehrere Firmen:** Nach dem Speichern drehte sich am Knopf weiter ein Pfeil, obwohl alles gespeichert war. Jetzt steht der Knopf danach wieder normal da, gesperrt, bis du etwas änderst. „✓ gespeichert“ bleibt wie bisher stehen
- **EXO-Ausfallschutz, Protokoll:** Verweigert Microsoft Graph beim Abgleich den Kalender oder die Kontakte eines Postfachs mit 403, nennt die Protokollzeile jetzt das fehlende Recht (Calendars.Read bzw. Contacts.Read) und wo du es nachholst: *Einstellungen → Einrichtung → Schritt Modus & Funktionen → Fehlende Berechtigungen erteilen*. Sperrt stattdessen die Zugriffsrichtlinie der App das Postfach, steht das da. Andere Fehler erscheinen wie bisher

**Zu tun:** nichts.

## v1.20.0-beta.38 — 2027-01-01 — Abteilungsfilter nur mit gelesenen Abteilungen

- **Abteilungen aus Entra nicht lesbar:** Konnte das Gateway seit dem Start die Abteilungen noch nie lesen (fehlendes Recht, Ausfall), zeigt die Liste bei einem Abteilungsfilter den Grund statt Treffern, und eine Sammelaktion mit Abteilungsfilter wird abgelehnt, ohne etwas zu ändern. Bisher hätte „Abteilung: keine“ dann alle Postfächer getroffen. Ein früher gelesener Stand gilt bei einem Fehler weiter
- Nach Ablauf der Stunde zeigt die Liste sofort den zuletzt gelesenen Stand und liest die Abteilungen im Hintergrund neu. Gewartet wird nur bei *Aktualisieren* und beim allerersten Lesen

**Zu tun:** nichts.

## v1.20.0-beta.37 — 2027-01-01 — Vorlagen-Vorschau auch im Dunkelmodus

- **Vorschau hell oder dunkel:** Im Vorlagen-Editor schaltest du die Vorschau neben *Desktop* und *Mobil* zwischen *Hell* und *Dunkel* um. *Dunkel* zeigt ungefähr, wie ein Mailprogramm im Dunkelmodus die Signatur umrechnet: Helle Flächen werden dunkel, dunkle Schrift hell, Bilder bleiben unverändert. So siehst du etwa, ob ein Logo mit durchsichtigem Hintergrund auf dunklem Grund noch lesbar ist. Jedes Mailprogramm rechnet die Farben anders um, manche gar nicht. Prüfe deshalb im Zweifel auch im Mailprogramm selbst. Die Wahl merkt sich dein Browser. An der Vorlage ändert sich nichts

**Zu tun:** nichts.

## v1.20.0-beta.36 — 2027-01-01 — Abteilung und Filter in der Postfachliste

- **Abteilung in der Postfachliste:** Unter dem Namen des Postfachs steht seine Abteilung aus Entra (Feld *Abteilung*), sofern dort eine eingetragen ist. Unter *Filter* wählst du eine Abteilung oder „Abteilung: keine“. Der Filter wirkt zusammen mit der Suche und den anderen Filtern, und eine Sammelaktion für „alle Postfächer“ erfasst nur die gefilterten. So schaltest du zum Beispiel alle im Vertrieb ein, ohne dafür eine dynamische Gruppe anzulegen
- Das Gateway liest die Abteilungen beim Öffnen der Liste und höchstens einmal je Stunde. *Aktualisieren* liest sofort neu. Kennt Entra keine einzige Abteilung, erscheint die Auswahl nicht
- E-Mail-Adresse und Anzeigename in der Liste werden jetzt als Text dargestellt. Spitze Klammern in einem Anzeigenamen konnten die Zeile bisher verfälschen

**Zu tun:** nichts. Das Gateway nutzt dafür dasselbe Recht wie für die Signaturvariablen.

## v1.20.0-beta.35 — 2027-01-01 — Verweise nur in einem frisch angelegten Programmordner

- **Daten getrennt vom Programm:** Das Wiederherstellen der Verweise beim Auschecken (beta.34) greift nur noch in einem frisch angelegten Programmordner, in dem keiner der Ordner `data/`, `certs/` und `templates/` eigene Dateien enthält. Liegen deine Daten noch im Programmordner und daneben ein älterer Ordner `<Programmordner>-daten`, etwa eine Kopie von Hand, bleibt alles unverändert: `templates/` zeigt nicht auf die alte Kopie, und Updates kommen weiter an

**Zu tun:** nichts.

## v1.20.0-beta.34 — 2026-12-31 — Neu angelegter Programmordner findet die Daten wieder

- **Daten getrennt vom Programm, neuer Programmordner:** Legst du den Programmordner neu an (neuer `git clone` neben dem vorhandenen `<Programmordner>-daten`), legt jetzt schon das Auschecken des Stands die Verweise auf `data/`, `certs/` und `templates/` wieder an, nicht erst der nächste Start des Update-Dienstes. Damit legt `docker compose up` danach keine leeren Ordner an. Ein Ordner im Programmordner, der schon Dateien enthält, bleibt unverändert
- **Kein Umzug, wenn der Programmordner oder der Nachbarordner selbst eingehängt ist** (etwa per bind): Dort ginge das Verschieben nicht. Der Update-Dienst verschiebt dann nichts und hält nichts an

**Zu tun:** nichts.

## v1.20.0-beta.33 — 2026-12-31 — Abmelden über das Menü im Änderungsprotokoll

- **Änderungsprotokoll:** Abmelden über den Eintrag „Abmelden“ im Menü steht jetzt mit dem Konto als „Abgemeldet“ im Änderungsprotokoll, wie schon das Abmelden aus Outlook, Teams und dem Mitarbeiterbereich. Ohne bestehende Sitzung entsteht keine Zeile

**Zu tun:** nichts.

## v1.20.0-beta.32 — 2026-12-31 — Änderungen des Gateways in Exchange im Protokoll

- **Protokoll:** Ergänzt die Postfach-Prüfung von selbst ein fehlendes Mitglied der Verteilerliste oder den fehlenden Vollzugriff für IMAP, steht das jetzt als INFO-Zeile mit Postfach und Änderung im Protokoll. Bisher stand es nur im Prüfergebnis. Ebenso nennt die Zugriffsbeschränkung der App jedes Postfach, das sie in ihre Gruppe aufnimmt oder daraus entfernt, auch wenn Exchange die Liste in einem Sammelaufruf setzt

**Zu tun:** nichts.

## v1.20.0-beta.31 — 2026-12-31 — Daten getrennt vom Programm

- **Neu: Die Daten liegen neben dem Programmordner, nicht mehr darin.** Beim ersten Start nach diesem Update zieht der Update-Dienst des Hosts `data/`, `certs/` und `templates/` in den Nachbarordner `<Programmordner>-daten/` um, zum Beispiel von `/opt/exo-gateway/data` nach `/opt/exo-gateway-daten/data`. Im Programmordner bleiben Verweise mit den alten Namen, deshalb ändern sich `docker-compose.yml` und die Sicherung unter *Update & Backup* nicht, und auch eine ältere Fassung findet die Daten nach einem Wechsel zurück. Die Container halten dafür kurz an. Verschoben wird nur innerhalb desselben Dateisystems, kopiert wird nichts. Bricht der Umzug ab, setzt ihn der nächste Start fort
- **Ein Update tauscht damit nur noch das Programm.** Der Update-Dienst prüft nach jedem Wechsel des Stands, ob die Verweise stehen. Hat git einen durch einen leeren Ordner ersetzt, stellt er ihn wieder her. Steht an seiner Stelle ein Ordner mit Dateien, fasst er nichts an und startet das Gateway nicht, damit es nicht mit leeren Daten von vorn beginnt; der Grund steht im Update-Protokoll
- **Kein Umzug, wenn er nicht sicher ist:** Liegt der Nachbarordner auf einem anderen Dateisystem, ist einer der drei Ordner (oder ein Ordner darin) ein eigenes Laufwerk, oder enthält der Nachbarordner schon Dateien, verschiebt der Update-Dienst nichts und hält auch nichts an. Das Gateway läuft mit den Daten im Programmordner weiter, Updates kommen weiter an, und die Aufgabe „Programm und Daten auf dem Host trennen“ nennt den Grund. Startet das Gateway nach dem Umzug nicht gesund, versucht es der Update-Dienst dreimal, danach nennt die Aufgabe das; wird der Update-Dienst mitten im Umzug unterbrochen, startet er das Gateway beim nächsten Lauf wieder
- **Datenordner nicht beschreibbar:** Statt eines Abbruchs mit Traceback steht im Containerprotokoll ein Satz, was fehlt, und das Gateway startet nicht

**Zu tun:** Meist nichts: Der Update-Dienst erledigt den Umzug von selbst, auch wenn er dabei unterbrochen wird. Zeigt *Einstellungen → Betrieb* oder die Abnahme die Aufgabe „Programm und Daten auf dem Host trennen“, behebe dort den genannten Grund und starte danach den Update-Dienst neu (`sudo systemctl restart exo-gateway-updater`). Läuft auf dem Host noch ein älterer Update-Dienst, richte ihn neu ein (`sudo bash install-update-watcher.sh` im Programmordner). Sicherst du den Programmordner auf dem Host selbst (etwa mit `tar` oder einer Sicherung der VM-Ordner), nimm `<Programmordner>-daten` dazu: Solche Werkzeuge folgen Verweisen meist nicht. Legst du den Programmordner von Hand neu an (neuer `git clone`), verschiebe den Ordner `<Programmordner>-daten` nicht; der Update-Dienst legt die Verweise beim nächsten Start wieder an.

## v1.20.0-beta.29 — 2026-12-31 — Rolle „Nur EXO-Ausfallschutz“, Firmen und kleinere Anzeigen

- **Rolle „Nur EXO-Ausfallschutz“, Assistent:** Die Schritte Connector und Transportregeln, S/MIME-Regeln, IMAP, Bausteine, Outlook-Add-in und Key Vault erscheinen in dieser Rolle nicht mehr. Das Gateway bearbeitet dort keine Post und ändert nichts im Tenant, die Schritte hätten nur mit einer Ablehnung geendet. Die Nummern laufen ohne sie durch.
- **Rolle „Nur EXO-Ausfallschutz“, Umfang „Nur die im Gateway aktivierten“:** Es zählt der Haken „Aktiviert“ unter *Postfächer*. Bisher zählten nur Postfächer mit Signatur oder S/MIME. In dieser Rolle hat keines eine, und der Abgleich lief mit null Postfächern.
- **Assistent, Modus & Funktionen:** „Nur EXO-Ausfallschutz“ und „EXO-Ausfallschutz vorbereiten“ hängen jetzt sichtbar zusammen: Wer die Rolle wählt, schaltet den Ausfallschutz mit ein, wer ihn abwählt, wählt die Rolle mit ab. Bisher blieb der Ausfallschutz nach dem Speichern still eingeschaltet, wenn die Rolle angehakt blieb.
- **Postfächer, Speichern:** Im Modus „Nur Add-in“ und in der Rolle „Nur EXO-Ausfallschutz“ steht nach dem Speichern nur „Gespeichert.“. Bisher hieß es „Verteilerliste aktualisiert“, obwohl es dort keine Verteilerliste gibt.
- **EXO-Ausfallschutz → Direktversand, Prüfen:** Die Vorabprüfung nimmt den eingegebenen HELO-Namen, nicht den gespeicherten. Bisher meldete sie eine Abweichung vom PTR, die nach dem Einrichten nicht mehr bestanden hätte.
- **EXO-Ausfallschutz → Verschlüsselung der Kopie:** Nach „Neue Passphrase erzeugen“ steht in der Zustandszeile „Passphrase noch nicht bestätigt“, bis du sie bestätigst. Bisher stand dort weiter „Passphrase bestätigt“.
- **EXO-Ausfallschutz → Anmeldung, „Weitere Domänennamen“:** Der Hinweis sagt jetzt, dass das Feld nur bei mehreren Organisationen wirkt.
- **Einstellungen → Signatur → Mehrere Firmen:** Die Statuszeile („Keiner Firma zugeordnet …“) zeigt nach dem Speichern gleich den neuen Stand, nicht erst nach dem Neuladen. Bleibt nur eine Firma übrig und ist für sie noch eine Domänenzuordnung oder „extern“ gespeichert, bleiben die Felder erreichbar, mit dem Hinweis, dass sie erst mit einer zweiten Firma wieder gelten. Bisher ließ sich die Zuordnung dann weder ändern noch leeren.
- **Einrichtung → Zugriff der App auf Postfächer:** Nach „Einschränkung aufheben“ sagt die Karte, dass die Gruppe „… - App Scope“ in Exchange bestehen bleibt und ohne die Regel keine Wirkung hat. Sie bleibt für ein erneutes Einschalten stehen.

**Zu tun:** Nichts.

## v1.20.0-beta.26 — 2026-12-31 — Automatische Sicherung: Rücksicherung proben ohne Unix-Dateirechte

- **Automatische Sicherung, OneDrive und Dropbox:** „Rücksicherung proben“ holt die Sicherung jetzt auch auf Systemen ohne Unix-Dateirechte vom Ziel. Dort scheiterte das bisher mit einem internen Fehler.

**Zu tun:** Nichts.

## v1.20.0-beta.25 — 2026-12-31 — Notfall-Anmeldung: Postfach aus Entra, auch mit einer Organisation

- **Notfall-Anmeldung, Postfach:** Weicht die Microsoft-Adresse vom Konto im lokalen Active Directory ab (etwa UPN im Active Directory mit lokaler Domäne, kein Feld `mail`, Postfach unter der Microsoft-Adresse), gelang die Anmeldung, danach hieß es aber „zu diesem Konto gibt es kein Postfach in Exchange Online“. Jetzt öffnet das Gateway das Postfach, das Entra zu genau dem angemeldeten Konto kennt, mit Adresse, `DOMÄNE\name` und UPN. Das Feld `mail` im Active Directory zählt dann nicht mehr. Wer dort schreiben darf, kann sich damit kein fremdes Postfach geben. Kennt Entra das Konto nicht, gilt wie bisher `mail` aus dem Active Directory.
- **Notbetrieb → Bereitschaft:** Solange die Kontenliste noch nicht aus Entra gelesen ist, steht unter „Konten für die Anmeldung“, was das heißt: Mit einer abweichenden Microsoft-Adresse kommt bis dahin „Name oder Kennwort falsch“. Nach dem Einrichten oder Entsperren der Kopie liest das Gateway sie im nächsten Takt, nicht erst nach bis zu 15 Minuten.

**Zu tun:** Nichts.

## v1.20.0-beta.24 — 2026-12-31 — Automatische Sicherung: ohne Anmeldung nur die Anmeldung

- **Automatische Sicherung:** Ohne Anmeldung antwortet jede Schnittstelle der automatischen Sicherung mit der Anmeldung, auch für ein Ziel, das diese Fassung nicht anbietet. Bisher verriet die Antwort ohne Anmeldung, dass es das Ziel nicht gibt.

**Zu tun:** Nichts.

## v1.20.0-beta.23 — 2026-12-31 — Automatische Sicherung in einen Ordner: Festschreiben mit Schreibzugriff

- **Automatische Sicherung, Ziel Ordner:** Bevor die Sicherungsdatei ihren endgültigen Namen bekommt, schreibt das Gateway sie fest auf die Platte. Dafür öffnet es die Datei jetzt mit Schreibzugriff, wie es manche Dateisysteme verlangen.

**Zu tun:** Nichts.

## v1.20.0-beta.22 — 2026-12-31 — Automatische Sicherung: nicht angebotenes Ziel fällt nicht still aus

- **Automatische Sicherung:** Ist ein Ziel gespeichert, das diese Fassung nicht anbietet, scheitert die tägliche Sicherung mit genau diesem Grund und erscheint als Aufgabe, statt still auszufallen. Unter *Einstellungen → Betrieb → Automatische Sicherung → Ändern* wählst du ein anderes Ziel. Was am alten Ziel liegt, bleibt dort.

**Zu tun:** Nur wenn die Sicherung mit diesem Grund scheitert: unter *Ändern* ein anderes Ziel wählen.

## v1.20.0-beta.21 — 2026-12-31 — Ausfallschutz: Banner sofort nach dem Entsperren aktuell

- **EXO-Ausfallschutz:** Nach dem Entsperren, Einrichten, Zur-Seite-Legen, Verwerfen oder einer neuen Passphrase zeigen Sammelpunkt und Banner sofort den neuen Zustand. Bisher konnten sie bis zu zehn Sekunden lang den alten zeigen, auch nach dem Neuladen der Seite, etwa noch „Passphrase eingeben“, während die Karte schon „Kopie passt nicht zum Schlüssel“ sagte.

**Zu tun:** Nichts.

## v1.20.0-beta.20 — 2026-12-31 — Ausfallschutz: Hinweise je Zustand der Kopie

- **Aufgabe „Kopie des EXO-Ausfallschutzes wieder sichern“:** Der Titel nennt keinen festen Weg mehr. Was zu tun ist, steht je nach Zustand im Text: neue Passphrase erzeugen, wenn die Schlüsseldatei fehlt, oder die Kopie zur Seite legen, wenn sie zu keinem Schlüssel passt.
- **Protokoll:** Fehlt die Schlüsseldatei einer verschlüsselten Kopie, verlangt die Meldung nicht mehr die Passphrase. Sie sagt, dass die Kopie zur Seite gelegt werden muss.

**Zu tun:** Nichts.

## v1.20.0-beta.19 — 2026-12-31 — Kanal Beta: Stabil-Fassung erst nach der Freigabe

- **Kanal Beta:** Eine neuere Stabil-Fassung kommt erst, wenn ihr Release veröffentlicht ist und seine signierte Liste vorliegt. Ein Tag allein genügt nicht. Das gilt auch, wenn der Host selbst baut. Bis dahin bleibt es bei der Beta. Läuft auf dem Host schon eine neuere Fassung als die Beta, bleibt sie auch dann.

**Zu tun:** Nichts.

## v1.20.0-beta.18 — 2026-12-31 — Kanal Beta bekommt auch die fertige Stabil-Fassung

- **Kanal Beta:** Ist die jüngste Stabil-Fassung neuer als die jüngste Beta, bietet das Gateway sie im Kanal Beta an und spielt sie ein. Auf 1.20.0-beta.x folgt also 1.20.0, ohne dass du den Kanal wechselst. Der Kanal bleibt Beta, die nächste Beta kommt danach wie gewohnt. Das gilt für GitHub und für die Webseite als zweite Quelle. Geprüft wird jede Fassung gegen die Signatur ihres eigenen Kanals. Ist eine der beiden Listen nicht erreichbar oder ungültig, gilt die andere. Eine ältere Fassung als die laufende spielt das Gateway auch im Kanal Beta nie ein.
- Unter *Einstellungen → Betrieb → Gateway aktualisieren* siehst du die angebotene Fassung. Der Update-Dienst des Hosts kann das nach dem ersten Update auf diese Fassung. Bis dahin bietet die Oberfläche im Kanal Beta nur Betas an.

**Zu tun:** Nichts.

## v1.20.0-beta.17 — 2026-12-31 — Notfall-Webseite: Anmeldung auch mit der Microsoft-Adresse

- **Anmeldung im Notbetrieb:** Mitarbeiter melden sich jetzt auch mit ihrer Microsoft-Adresse an, wenn diese nicht der Anmeldename (UPN) im lokalen Active Directory ist. Ordnet Entra die Adresse genau einem Konto im Active Directory zu, meldet das Gateway dieses Konto über seine Kennung (SID) an. `DOMÄNE\name` und die UPN aus dem Active Directory gehen wie bisher. Je Versuch fragt das Gateway den Domänencontroller genau einmal. Ein Tippfehler zählt deshalb nur einmal für die Kontosperre im Active Directory.
- **Fehlversuche je Konto:** Adresse, UPN und `DOMÄNE\name` desselben Kontos zählen auf dieselbe Sperre. Wer sich mit der Adresse vertippt hat, bekommt mit dem Windows-Namen keine weiteren Versuche.
- **Mehrere Firmen:** Eine Adresse, die Entra keinem oder mehreren Konten zuordnet, bekommt dieselbe Meldung wie ein falsches Kennwort und zählt als Fehlversuch. Ein Kennwort wird dabei nicht gesendet. Die Prüfung nach der Anmeldung (die Kennung muss zum Postfach passen) bleibt unverändert.

**Zu tun:** Nichts.

## v1.20.0-beta.16 — 2026-12-31 — Zur Seite gelegte Kopie erst löschen, wenn keine Post aus einem Notbetrieb fehlt

- **EXO-Ausfallschutz → Verschlüsselung der Kopie:** Ob in einer zur Seite gelegten Kopie (Ordner `verwaist-<Zeit>` unter `data/notbetrieb`) noch Post liegt, die im Notbetrieb angenommen und nie zurückgespielt wurde, kann das Gateway ohne ihren Schlüssel nicht feststellen. Lösch den Ordner deshalb erst, wenn du sicher bist, dass darin keine solche Post fehlt. Mit der früheren Schlüsseldatei (`schluessel.json` oder `schluessel.json.alt-…`) und ihrer Passphrase wäre sie wieder lesbar. So steht es jetzt auch in den Hinweisen und Meldungen der Seite.
- **„Kopie löschen“ bei fehlender Schlüsseldatei:** Die Meldung danach sagt nicht mehr „Verschlüsselung und Passphrase bleiben“, sondern dass du eine neue Passphrase erzeugen musst.

**Zu tun:** Nichts.

## v1.20.0-beta.15 — 2026-12-31 — „Kopie löschen“ behält die Verschlüsselung, Zugriff der App bleibt bei Teilfehlern unverändert

- **EXO-Ausfallschutz → „Kopie löschen“:** Gelöscht werden jetzt nur noch Mails und Datenbank der Kopie. Die Verschlüsselung und deine Passphrase bleiben. Bisher löschte der Knopf auch die Schlüsseldatei, während der Schlüssel im Arbeitsspeicher blieb. Die neu aufgebaute Kopie war dann nach dem nächsten Neustart mit keiner Passphrase mehr lesbar, und die Seite *EXO-Ausfallschutz* endete mit einem Fehler (HTTP 500). Wie „Kopie verwerfen“ verweigert der Knopf das Löschen, solange der Notfall ausgerufen ist oder im Notbetrieb angenommene Post noch nicht zurückgespielt ist.
- **Drei neue Zustände unter *Verschlüsselung der Kopie*, jeder mit seinem Ausweg:**
  - *Entsperrt, aber ohne Schlüsseldatei:* Nach dem nächsten Neustart wäre die Kopie verloren. „Neue Passphrase erzeugen“ schreibt die Schlüsseldatei neu und rettet die Kopie samt der Post, die nur dort liegt.
  - *Verschlüsselte Kopie ohne Schlüssel:* Kein Schlüssel öffnet sie mehr. „Zur Seite legen und neu einrichten“ verschiebt sie in einen Ordner `verwaist-<Zeit>` unter `data/notbetrieb` und richtet die Verschlüsselung neu ein.
  - *Kopie passt nicht zum Schlüssel:* „Zur Seite legen“ verschiebt sie ebenso, danach baut sie sich aus Exchange neu auf.
  Zur Seite gelegt wird nur auf Knopfdruck, nie von selbst. Als „passt nicht“ gilt nur der Befund „keine Datenbank“. Eine belegte Datei, ein voller Datenträger oder fehlende Rechte bleiben eigene Fehler. Die Seite bleibt in jedem dieser Zustände erreichbar, der Abgleich ruht, und die Bereitschaft nennt den Grund, statt „Prüfung gescheitert“ zu melden. Ist der Notfall ausgerufen, warnt der Knopf, dass im Notbetrieb angenommene Mails in der alten Kopie bleiben.
- **Menüpunkt *EXO-Ausfallschutz*:** Ist die Funktion aus und liegt nach „Kopie löschen“ nur noch die Schlüsseldatei da, verschwindet der Menüpunkt wieder. Schaltest du die Funktion später ein, gilt dieselbe Passphrase.
- **Zugriff der App auf die Postfächer:** Lässt sich ein Teil der Liste nicht ermitteln (Postfächer des EXO-Ausfallschutzes, etwa bei gesperrter Kopie, oder Sende-Identitäten), ändert das Gateway in Exchange nichts mehr und nennt unter *Einrichtung → Zugriff der App* den Grund. Bisher glich es mit der verkürzten Liste ab und nahm Postfächer aus der Gruppe. Exchange verweigerte der App danach den Zugriff darauf. Der nächste vollständige Lauf gleicht wieder ab. Einschalten mit unvollständiger Liste wird verweigert. Aufheben geht weiterhin.

**Zu tun:** Zeigt der Sammelpunkt „Kopie des EXO-Ausfallschutzes retten oder zur Seite legen“, folge dem Link dorthin. Hast du „Kopie löschen“ früher benutzt und das Gateway seitdem nicht neu gestartet, erzeuge dort eine neue Passphrase und lege sie ab. Sonst ist nichts zu tun.

## v1.20.0-beta.14 — 2026-12-31 — S/MIME-Optionen: Links öffnen in Outlook für Windows im Browser

- **Add-in „S/MIME-Optionen“:** „Meine verschlüsselten Portal-Nachrichten“, „Hilfe“ und die übrigen Links mit neuem Fenster öffnen in Outlook für Windows (klassisch) jetzt im Browser. Bisher öffnete Outlook sie in einem eigenen Fenster, das hinter das Verfassen-Fenster rutschte, sobald man dort klickte; jeder weitere Klick öffnete ein zusätzliches Fenster dahinter. Am Link steht danach „(im Browser geöffnet)“. In Outlook im Web und im neuen Outlook bleibt es beim neuen Browser-Tab.

**Zu tun:** Nichts.

## v1.20.0-beta.13 — 2026-12-31 — Weg dieser Mail eindeutig zugeordnet, Auswahl der Organisation nach dem Speichern aktuell

- **Weg dieser Mail:** Das Gateway ordnet den Weg jetzt über eine Kennung mit 32 Zeichen der Mail zu. Die 8 Zeichen, die im technischen Protokoll vor jeder Zeile stehen, kommen bei sehr vielen aufbewahrten Mails mehrfach vor, und der Weg hätte dann Empfänger einer anderen Mail zeigen können. Im Protokoll stehen weiter die kurzen 8 Zeichen, „Im technischen Protokoll suchen“ findet die Mail wie bisher.
- **Mehrere Exchange-Organisationen:** Nach „Speichern“ unter *Exchange lokal → Verbindung (EWS)* zeigt die Auswahl der Organisation gleich den neuen Namen und ob sie eingerichtet ist. Bisher stand dort bis zum Neuladen der Seite weiter „(nicht eingerichtet)“. Dasselbe gilt für den Namen unter *Notbetrieb → Anmeldung im Notbetrieb*.

**Zu tun:** Nichts.

## v1.20.0-beta.11 — 2026-12-31 — Weg dieser Mail: wohin sie ging und was der Server antwortete
- **Protokolle → Mails → Mail aufklappen:** Unter „Weg dieser Mail“ steht jetzt je Empfänger, auf welchem Weg das Gateway die Mail weitergab (Exchange über SMTP, Port 587, Microsoft Graph, Ablage im Postfach, Direktversand, Weiterleitung), an welchen Server und was dieser antwortete. Bisher hielt das Gateway nur fest, was es mit einer Mail tat, aber nicht, wohin sie danach ging.
- **Kennung von Exchange:** Nimmt Exchange eine Mail über SMTP an, nennt es seine eigene Kennung (`InternalId`). Sie steht jetzt in der Antwort, ebenso die Message-ID. Damit findest du dieselbe Mail in der Nachrichtenverfolgung von Exchange. Bei Microsoft Graph steht die `request-id` da, die der Microsoft-Support verlangt.
- **Je Empfänger:** Lehnt ein Server einzelne Empfänger ab, steht jeder mit seinem Code und Text da, die übrigen als „übergeben“. Liegt eine Mail in der Warteschlange, steht das ebenfalls im Weg, und ihre spätere Zustellung erscheint bei derselben Mail.
- **„Im technischen Protokoll suchen“** sucht jetzt nach der Kennung der Mail. Das trifft genau ihre Zeilen, auch wenn dieselbe Message-ID mehrmals vorkommt.
- Der Weg wird so lange aufbewahrt wie die Mail im Mailprotokoll. Mails von vor dem Update haben keinen.

**Zu tun:** Nichts.

## v1.20.0-beta.10 — 2026-12-31 — Mailprotokoll täglich aufräumen, Sicherung im Tagesbericht

- **Mailprotokoll:** Abgelaufene Einträge löscht das Gateway jetzt jeden Tag. Bisher geschah das nur beim Start, die eingestellte Frist griff bei langer Laufzeit also zu spät.
- **Tagesbericht:** Ist die automatische Sicherung eingeschaltet, nennt er die letzte geprüfte Sicherung und warnt, wenn sie ausbleibt.

**Zu tun:** Nichts.

## v1.20.0-beta.9 — 2026-12-31 — Modus SMTP: Passt der Eingangs-Connector zum Zertifikat?

- **Neue Prüfung im Modus SMTP:** Exchange erkennt das Gateway am TLS-Zertifikat. Passt der Name im Eingangs-Connector nicht mehr dazu, etwa nach einem neuen Hostnamen, oder ist der Connector ausgeschaltet, kann Exchange Mails abweisen. Das Gateway sieht jetzt täglich nach und zeigt dann eine Aufgabe.

**Zu tun:** Nichts.

## v1.20.0-beta.8 — 2026-12-30 — Automatische Sicherung: Grund einer abgelehnten Anmeldung im Protokoll

- **Verbinden abgelehnt:** Lehnt OneDrive oder Dropbox die Anmeldung ab, steht der Grund jetzt im technischen Protokoll.
- **Kennwort im Browser speichern:** Der Browser schlug dafür den Einmal-Code als Benutzernamen vor. Das Feld wird nach dem Verbinden geleert.

**Zu tun:** Nichts.

## v1.20.0-beta.7 — 2026-12-30 — Automatische Sicherung: OneDrive lässt sich verbinden

- **OneDrive verbinden:** Nach der Anmeldung verschwand der Code nach drei Sekunden aus der Adresszeile, das Verbinden gelang deshalb kaum. Jetzt zeigt eine Seite den Code mit dem Knopf „Code kopieren“. Er bleibt in deinem Browser und wird an keinen Server geschickt.

**Zu tun:** Nichts.

## v1.20.0-beta.6 — 2026-12-30 — Automatische Sicherung

- **Einstellungen → Betrieb → Automatische Sicherung:** Das Gateway legt jeden Tag ein Backup an, verschlüsselt es mit deinem Kennwort und bringt es an einen anderen Ort: in dein OneDrive, deine Dropbox oder einen Ordner. Es bleiben die letzten 30 Tage und je Monat eine, zwölf Monate lang. Ab Werk ist das ausgeschaltet.
- **Geprüft statt nur hochgeladen:** Eine Sicherung zählt erst, wenn sie unversehrt am Ziel liegt. „Rücksicherung proben“ holt die neueste und öffnet sie mit dem Kennwort, das du eintippst. Am laufenden Stand ändert sich nichts.
- **Störung:** Scheitert eine Sicherung, versucht es das Gateway stündlich wieder und zeigt eine Aufgabe. Fehlen am Ziel Sicherungen, die es nicht selbst aufgeräumt hat, meldet es auch das.
- **Backup wiederherstellen** nimmt auch die verschlüsselten Dateien der automatischen Sicherung an.

**Zu tun:** Nichts. Willst du die Sicherung nutzen, schalte sie ein und bewahre das Kennwort außerhalb des Servers auf. Ohne es lässt sich keine Sicherung öffnen.

## v1.20.0-beta.5 — 2026-12-30 — Zertifikatsdateien gleich mit den richtigen Rechten

- **S/MIME-Zertifikate:** Nach einer Verlängerung waren die öffentlichen Zertifikatsdateien für andere Benutzer des Servers lesbar, bis der nächste Start es korrigierte und eine Warnung ins Protokoll schrieb. Private Schlüssel waren nie betroffen. Jetzt entstehen alle Dateien gleich mit engen Rechten.

**Zu tun:** Nichts.

## v1.20.0-beta.4 — 2026-12-30 — Kürzere Adressen für Benachrichtigungen, Verteilerliste offen für den Hub

- **Neue Namen:** Legt das Gateway die Verteilerliste und das Absenderpostfach neu an, schlägt es kurze Adressen vor: `admin.exogw` („<Gateway-Name> - Admins“) und `noreply.exogw` („<Gateway-Name> - Mitteilungen“). Name und Adresse kannst du vorher ändern. Ist eine Adresse schon vergeben, sagt das Gateway es und legt nichts an. Vorhandene Listen und Postfächer behalten ihre Namen.
- **Verteilerliste nimmt Mail von außen an:** Bei neuen Gateways ist der Haken von Anfang an gesetzt. So lässt sich die Liste für die Registrierung am Lizenz-Hub verwenden, und der Zugang hängt nicht an einer Person. Bei bestehenden Listen ändert sich nichts von selbst.
- **Gateway-Name geändert:** Die Anzeigenamen von Verteilerliste und Absenderpostfach ziehen mit, wenn sie noch dem Vorschlag entsprechen. Die Adressen bleiben.

**Zu tun:** Hast du schon eine Verteilerliste ohne den Haken, zeigt das Gateway eine Aufgabe. Setz unter *Einstellungen → Benachrichtigungen → Erweiterte Einstellungen* den Haken „Verteilerliste nimmt auch Mail von außerhalb des Tenants an“, oder wähl dort „So lassen“.

## v1.20.0-beta.3 — 2026-12-30 — Benachrichtigungen kommen auch im Modus SMTP an, eigener Zweig für Betas

- **Benachrichtigungen im Modus SMTP:** Exchange verwarf Berichte und Warnungen an die Benachrichtigungsgruppe des Gateways, weil sie nur interne Absender annimmt. Das Gateway merkte davon nichts. Jetzt gehen sie direkt an die eingetragenen Empfänger. In den Graph-Modi war alles in Ordnung.
- **Kanal Beta:** Betas liegen auf GitHub künftig im Zweig `beta` statt in `main`. Das Gateway sucht ab dieser Fassung dort, für dich ändert sich an der Bedienung nichts. Den täglichen Zweig `nightly` gibt es nicht mehr.
- **Links zur Anleitung** führen immer zum aktuellen Stand der Dokumentation.

**Zu tun:** Nichts. Im Modus SMTP kommen Berichte und Warnungen jetzt womöglich zum ersten Mal an.

## v1.20.0-beta.2 — 2026-12-30 — Add-in nennt die Verschlüsselungsregel, Suche nach Updates sagt, was zu tun ist

- **Add-ins in Outlook:** Verschlüsselt eine S/MIME-Regel im Gateway die Mail ohnehin, steht das jetzt in der Hinweisleiste, zum Beispiel „Regel deiner IT: Die Mail geht über das E-Mail-Portal“. Bisher las es sich, als müsste der Mitarbeiter erst „Verschlüsseln“ wählen. In einem geteilten Postfach zählt der Absender der Mail.
- **Weniger Anfragen an den Hub:** Ist dein Gateway mit dem Hub verbunden, fragt es Anbieter und Preise im Leerlauf nur noch alle 6 Stunden ab, bisher alle 15 Minuten. Beim Öffnen einer Seite mit Preisen und vor jeder automatischen Erneuerung holt es sie weiter frisch.
- **Auf Updates prüfen:** Ist die Quelle nicht erreichbar, steht dort, welche Adressen die Firewall zulassen muss und dass das Gateway weiterläuft. Bisher erschien ein technischer Text wie „[Errno 111] Connection refused“. Er steht jetzt im Protokoll.

**Zu tun:** Nichts. Die Add-ins musst du dafür nicht neu hochladen.

## v1.20.0-beta.1 — 2026-12-30 — Eigene Frist für das Mailprotokoll, Protokolle füllen die Platte nicht mehr, CASTLE wiederholt auch die erste Bestellung

- **Einstellungen → Betrieb → Protokollierung:** „Mailprotokoll aufbewahren (Tage)“ ist jetzt ein eigenes Feld, ab Werk 90 Tage. Es gilt für die einzelnen Mails unter *Protokolle → Mails* und für die Kopfdaten beendeter Portal-Nachrichten. Bisher galt dafür die Log-Aufbewahrung, ab Werk 30 Tage. Hast du diese selbst geändert, gilt dein Wert weiter für beides.
- **Protokolldateien** werden ab 100 MB geteilt und belegen zusammen höchstens 1 GB. Die ältesten gehen zuerst. Bisher konnte eine Fehlerschleife den Datenträger füllen, bevor die Frist in Tagen griff.
- **Container-Ausgabe** (`docker compose logs`) ist auf 30 MB je Container begrenzt. Das Protokoll des Gateways liegt davon unabhängig in `data/logs`.
- **Abbrüche im Protokoll:** Bricht das Gateway beim Start oder eine Hintergrundaufgabe ab, steht der Grund jetzt auch in der Protokolldatei.
- **Erste Bestellung bei CASTLE:** War CASTLE dabei nicht erreichbar, brach sie sofort ab. Jetzt versucht es das Gateway wie bei jeder anderen Bestellung bis zu fünfmal erneut, mit wachsendem Abstand.
- **Protokolle → Mails:** Eine Mail, die erst später aus der Warteschlange zugestellt wurde, blieb dort teilweise als „Zustellfehler“ stehen. Jetzt steht auch die spätere Zustellung da.
- **„Meine verschlüsselten Portal-Nachrichten“** zeigt die 50 neuesten. Gibt es mehr, steht das jetzt darunter. Bisher fehlten die älteren ohne Hinweis.
- **Einstellungen → Lizenz & Konto:** Beim Abschließen eines Abos und beim Ändern der Postfachzahl stehen Felder und Knopf auf einer Höhe. Gibt es noch keine Rechnung, steht das da.

**Zu tun:** Nichts. Willst du das Mailprotokoll weiter nur 30 Tage behalten, stell dort 30 ein, am besten gleich nach dem Update. Hast du `docker-compose.yml` selbst angepasst, übernimm den Teil `logging`.

## v1.19.0 — 2026-12-30 — Stabil-Release: Zusammenfassung seit v1.18.0

v1.19.0 ist das nächste Stabil-Release nach v1.18.0 und entspricht inhaltlich v1.19.0-beta.21. Schwerpunkte:

- **Neu: Outlook-Add-ins klar aufgeteilt.** „Signatur einfügen“ setzt die Signatur beim Schreiben und hat einen eigenen Knopf für eine andere. „Meine Abwesenheit & Signatur“ öffnet die eigenen Einstellungen, „S/MIME-Optionen“ verschlüsselt und signiert. Alle haben neue Symbole. Bis ein Postfach die neuen Fassungen hat, arbeitet es mit den bisherigen weiter (v1.19.0-beta.2).
- **Neu: Eine Aufgabe zum Hochladen der Add-ins.** Ein Banner und ein Knopf führen durch beide Schritte, dazu kommt einmal eine E-Mail, nach sieben Tagen eine Erinnerung. „Verteilung prüfen“ zeigt, welche Postfächer die neue Fassung schon haben (v1.19.0-beta.6, v1.19.0-beta.7, v1.19.0-beta.9).
- **Neu: Updates auch ohne GitHub.** Antwortet GitHub nicht, holt das Gateway Updates von exogateway.zarenko.net, mit derselben Signaturprüfung. Die Quelle wählst du unter *Einstellungen → Betrieb* (v1.19.0-beta.7, v1.19.0-beta.18).
- **Neu: Backup vor dem Update.** „Jetzt aktualisieren“ lädt zuerst ein Backup herunter, auf Wunsch mit Passwort. Das Update startet erst, wenn es gespeichert ist (v1.19.0-beta.17).
- **Neu: Postfach ausscheiden.** Verlässt jemand die Firma, erledigt „Postfächer → Bearbeiten → Ausscheiden …“ alle Schritte und zeigt vorher, was passiert. Zertifikate und Schlüssel bleiben, damit alte Mails lesbar sind (v1.18.13, v1.18.15).
- **Neu: Rechnungen im Gateway.** Unter *Einstellungen → Lizenz & Konto* stehen alle Rechnungen und Gutschriften als PDF. Offene bezahlst du von dort (v1.19.0-beta.21).
- **Neu: Eigene Seite für Portal-Nachrichten.** Mitarbeiter sehen unter „Meine verschlüsselten Portal-Nachrichten“, was gelesen, beantwortet und bis wann es abrufbar ist. Der Link steht im Add-in „S/MIME-Optionen“ (v1.19.0-beta.1, v1.19.0-beta.3).
- **Neu: Logo und Firmenname** stehen in den Mails an die Administration, in Outlook in der richtigen Größe und Schrift (v1.19.0-beta.7, v1.19.0-beta.11, v1.19.0-beta.13).
- **Vertraulichkeit.** Hing an einer Mail eine Kalenderdatei (`.ics`), hielt das Gateway sie für einen Termin und gab sie unverändert weiter, ohne Signatur und trotz S/MIME-Regel „Verschlüsseln“ offen. Jetzt gelten für solche Mails dieselben Regeln wie für jede andere. Betroffen sind auch frühere Fassungen, darunter 1.17.1 (v1.18.4).
- **Störungen bei Microsoft.** Die Oberfläche bleibt bedienbar, wenn Microsoft nicht erreichbar ist, und Mails warten nicht mehr auf den Abruf der Postfachliste (v1.19.0-beta.12, v1.19.0-beta.14). Das SMTP-Relay nimmt nach einem Neustart sofort Post von Geräten an (v1.19.0-beta.15).
- **Zertifikate von CASTLE.** Netz- und Serverfehler beenden eine Bestellung nicht mehr, und sie wartet, bis die Antwort zugestellt ist. Bisher konnte ein Postfach danach ohne Zertifikat dastehen (v1.18.1, v1.18.3, v1.18.5).
- **S/MIME mit Azure Key Vault.** Der Status steht je Zertifikat, und Mails an ein früheres Zertifikat lassen sich sicher öffnen (v1.18.27). Schlüssel mit elliptischen Kurven bleiben auf dem Gateway, weil Key Vault damit nicht entschlüsseln kann (v1.19.0-beta.15).
- **Zertifikat eingerichtet: eine Mail statt zwei.** Sie nennt die Zertifizierungsstelle und enthält deren Originale (v1.18.28). Ein neues Zertifikat erscheint von selbst auf der S/MIME-Seite (v1.18.22).
- **Interne Signatur.** Sie hat eigene Haken unter „Quelle der Bausteine“ und lässt sich getrennt von der normalen wählen. Deine bisherige Einstellung bleibt (v1.18.7, v1.18.14).
- **Neue Installationen.** Die Signatur kommt ab Werk vom Outlook-Add-in, und die Einrichtung fragt, was Add-in und Gateway setzen. Bestehende Installationen bleiben, wie sie sind (v1.18.16).
- **Protokolle.** Das Mailprotokoll nennt das benutzte Zertifikat (v1.18.23). Das Änderungsprotokoll sagt, woher ein Zertifikat kommt und wer zugestimmt hat (v1.18.8, v1.18.9, v1.18.10). Fehler der Weboberfläche stehen mit Grund im Protokoll (v1.19.0-beta.20). DEBUG endet nach 24 Stunden von selbst (v1.19.0-beta.16).
- **Hilfeseite für Mitarbeiter.** `/self/hilfe` öffnet sich nur noch nach der Anmeldung mit einem Microsoft-Konto deiner Firma (v1.18.6).
- **Notfall-Webmail.** Mails von dort bekommen Signatur, Banner und Disclaimer immer vom Gateway (v1.18.17).
- **Speichern.** Was du änderst, während das Speichern noch läuft, geht nicht mehr verloren (v1.18.1).
- **Konfiguration importieren.** Dateien aus älteren Fassungen werden wie bei einem Update umgestellt (v1.18.18).
- **Update nach Wahl.** Mit „Immer auf diesem Rechner bauen“ lädt das Gateway nie ein fertiges Abbild (v1.18.24).
- **Lange Mails.** Listen mit Text aus der Signatur halten den Versand nicht mehr auf (v1.18.29).
- **Vertragstexte.** Hub-Nutzungsbedingungen 3.4, Preisliste 1.8, Zahlungsbedingungen für den Rechnungskauf 1.2 und Datenschutzerklärung 1.10 liegen bei. Eine Zustimmung kommt auch dann beim Hub an, wenn er gerade nicht erreichbar war (v1.19.0-beta.19, v1.19.0-beta.21).
- **Vorschau.** Funktionen, die noch nicht überall erprobt sind, tragen das Kennzeichen „Vorschau“ statt „Preview“ (v1.19.0-beta.13).

**Zu tun:**
- **Aktualisiere zeitnah**, wenn bei dir eine S/MIME-Regel „Verschlüsseln“ gilt, siehe „Vertraulichkeit“.
- **Outlook-Add-ins:** Lade die neuen Fassungen hoch. Die Aufgabe „Neue Outlook-Add-ins hochladen“ führt dich hin. „Meine Abwesenheit & Signatur“ folgt spätestens 72 Stunden nach „Signatur einfügen“, das Gateway meldet sich dann. Outlook braucht danach bis zu 3 Tage.
- **Mit Hub-Anbindung:** Stimme den Hub-Nutzungsbedingungen 3.4 zu, sobald die Aufgabe erscheint. Bis dahin gibt es Zertifikate noch 60 Tage, neue Lizenzen und eine neue Karte erst danach.
- **Interne Signatur genutzt:** Sieh unter *Einstellungen → Signatur → Quelle der Bausteine* nach, ob beide Haken so stehen, wie du es willst.
- **Link zur Hilfeseite weitergegeben:** Leute ohne Microsoft-Konto deiner Firma können sie nicht mehr öffnen. Schick ihnen die Angaben auf anderem Weg.
- **Mails zu Zertifikaten nach dem Betreff sortiert:** Passe deine Regel an. Der Betreff heißt nur noch bei einer automatischen Erneuerung „S/MIME-Zertifikat erneuert“, sonst „Neues S/MIME-Zertifikat“.
- **Firewall mit beschränktem Ausgang:** Gib für die zweite Update-Quelle exogateway.zarenko.net und exogatewayupdates.blob.core.windows.net auf Port 443 frei.
- **Empfohlen:** Trag unter *Einstellungen → S/MIME → Firmenname und Logo* beides ein.

## v1.19.0-beta.21 — 2026-12-30 — Rechnungen im Gateway ansehen; Passwort für das Backup an beiden Stellen gleich

- **Rechnungen ansehen:** *Einstellungen → Lizenz & Konto → Zahlungsmittel und Rechnungen* zeigt alle Rechnungen und Gutschriften mit Datum, Betrag und PDF. Zahlst du auf Rechnung, steht dabei, was offen oder überfällig ist, und „Bezahlen“ öffnet die Seite dafür.
- **Update & Backup:** „Mit Passwort schützen (optional)“ sieht bei „Backup erstellen“ jetzt genauso aus wie vor dem Update: zugeklappt und platzsparend. Stimmt am Passwort etwas nicht, klappt der Bereich auf und zeigt es am Feld.
- In der Oberfläche heißt es „optional“, wo bisher „freiwillig“ stand.
- **Vertragstexte liegen aktuell bei:** Hub-Nutzungsbedingungen 3.4, Zahlungsbedingungen für den Rechnungskauf 1.2, Preisliste 1.8 und Datenschutzerklärung 1.10. Ein angebundenes Gateway holt sie auch ohne Update. Bis du den Nutzungsbedingungen zugestimmt hast, gibt es Zertifikate noch 60 Tage.

**Zu tun:** Stimme den Hub-Nutzungsbedingungen 3.4 zu, wenn die Aufgabe erscheint. Ohne Anbindung an den Hub ist nichts zu tun.

## v1.19.0-beta.20 — 2026-12-30 — Fehler der Weboberfläche stehen im Protokoll

- **Protokoll:** Zeigt eine Seite „Internal Server Error“, steht der Grund jetzt im Protokoll. Bisher landete er nur in der Ausgabe des Containers und war nach dem nächsten Update weg.
- **Zugriffe auf die Weboberfläche** stehen in der Protokolldatei, mit Adresse des Aufrufers, Seite und Ergebnis. Das Live-Protokoll zeigt nur gescheiterte, sonst wäre es in Minuten voll. Persönliche Links, zum Beispiel ins Portal, und alles hinter dem Fragezeichen werden unkenntlich gemacht.

**Zu tun:** Nichts.

## v1.19.0-beta.19 — 2026-12-30 — Zustimmungen kommen sicher beim Hub an

- **Vertragsbedingungen:** War der Hub nicht erreichbar, als du neuen Bedingungen zugestimmt hast, erfuhr er nie davon und lehnte Zertifikate und Lizenzen weiter ab. Das Gateway meldet die Zustimmung jetzt nach, alle paar Stunden und direkt vor jeder Bestellung, bis der Hub sie hat. Das gilt auch für Zustimmungen von früher.
- **Datenschutzerklärung 1.9** liegt bei. Sie nennt genau, wie lange der Hub welche Angaben aufbewahrt. Zustimmen musst du dem nicht.

**Zu tun:** Nichts.

## v1.19.0-beta.18 — 2026-12-30 — „Was ist neu?“ auch bei Updates von der Webseite

- **Einstellungen → Betrieb:** Kommt ein Update von der Webseite, zeigt „Was ist neu?“ jetzt die Neuerungen, bisher nur bei GitHub. Der Text ist durch die Signatur der Update-Liste gedeckt.
- Lassen sich die Neuerungen nicht abrufen, steht das dort. Das Update geht trotzdem.
- Eine Update-Liste der Webseite mit ungültiger Signatur wird gar nicht erst angezeigt. Eingespielt wurde so etwas schon bisher nicht.

**Zu tun:** Nichts. Die Neuerungen siehst du ab dem nächsten Update nach diesem.

## v1.19.0-beta.17 — 2026-12-30 — Vor dem Update ein Backup, gleich beim Klick

- **Einstellungen → Betrieb, „Jetzt aktualisieren“:** Neben dem Knopf steht jetzt der Haken „Vorher ein Backup herunterladen“, ab Werk an. Beim Klick öffnet sich der Speichern-Dialog, und erst wenn das Backup gespeichert ist, startet das Update. Brichst du ab oder lässt sich das Backup nicht erstellen, bleibt das Gateway, wie es ist.
- Auf Wunsch schützt du das Backup dabei mit einem Passwort.
- Den Speichern-Dialog haben nur Edge und Chrome. In Firefox und Safari landet das Backup im Download-Ordner, und die Seite fragt nach, bevor sie aktualisiert.

**Zu tun:** Nichts. Willst du kein Backup, nimm den Haken heraus.

## v1.19.0-beta.16 — 2026-12-30 — Log-Stufe DEBUG endet nach 24 Stunden von selbst

- **Einstellungen → Betrieb, Log-Stufe:** DEBUG ist zur Fehlersuche gedacht und füllt den Datenträger. Nach 24 Stunden gilt von selbst wieder INFO. Bis wann DEBUG läuft, steht neben dem Feld, der Rücksprung im Änderungsprotokoll. Steht dein Gateway schon auf DEBUG, beginnen die 24 Stunden mit diesem Update.
- Die Stufe wirkt sofort. Bisher stand dort, sie brauche einen Neustart.
- Bei DEBUG fehlen jetzt die Meldungen der Bibliotheken asyncio, httpcore, msal und urllib3. Sie machten bis zu 90 % der Datei aus und halfen bei der Fehlersuche nicht. Ihre Warnungen bleiben.
- **Weniger Last im Leerlauf:** Das Gateway sieht alle zwei Sekunden nach, ob eine Zertifikatsbestellung wartet. Dafür richtet es nur noch dann etwas ein, wenn wirklich eine dran ist.

**Zu tun:** Nichts.

## v1.19.0-beta.15 — 2026-12-29 — Key Vault nur für RSA-Schlüssel, Relay nach einem Neustart sofort bereit

- **Key Vault und EC-Schlüssel:** Zertifikate mit EC-Schlüssel, zum Beispiel von CASTLE, ließen sich nicht in den Key Vault übertragen, die Migration brach mit „BadParameter“ ab. Azure Key Vault kann mit solchen Schlüsseln nur signieren, keine Mails entschlüsseln. Sie bleiben deshalb auf dem Gateway, und die Seite S/MIME sagt das. „→ KV“ erscheint nur noch bei RSA-Schlüsseln, „Alle migrieren“ überspringt die übrigen und nennt ihre Zahl.
- **SMTP-Relay nach einem Neustart:** Das Gateway merkt sich die zuletzt abgerufene Postfachliste. Bisher lehnte es nach einem Neustart Post von Geräten vorübergehend ab (451), bis Exchange Online die Liste geliefert hatte, bei einem Ausfall von Microsoft also für dessen ganze Dauer.
- **Einrichtung, Azure Key Vault:** Bist du im Browser nicht am Gateway angemeldet, steht das jetzt da. Bisher hieß es „Kein Token erhalten oder Sitzung abgelaufen“. Nach dem Zuweisen der Rolle verschwindet die überholte Meldung „Zugriff verweigert (403)“.

**Zu tun:** Nichts.

## v1.19.0-beta.14 — 2026-12-29 — Mails warten nicht mehr auf den Abruf der Postfachliste

- **Mailverarbeitung:** Das Gateway holt die Liste der Postfächer etwa alle 45 Minuten neu aus Exchange Online. So lange konnten Mails warten, normalerweise Sekunden, ohne Verbindung zu Microsoft mehrere Minuten. Jetzt gilt bis zum Ende des Abrufs die bisherige Liste.
- **Übersicht** und andere Seiten warten ebenfalls nicht mehr darauf.
- Scheitert der Abruf, versuchen es wartende Aufrufe nicht mehr alle nacheinander selbst.
- **Anmeldung bei Microsoft abgebrochen:** Wer dort „Cancel“ wählte, sah danach nur „Internal Server Error“. Jetzt steht im Fenster, dass nichts geändert wurde und wie es weitergeht. Das gilt für die Einrichtung, die Berechtigungen, Azure, die Wächter und den Teams-Katalog.
- Protokoll: Lassen sich Microsofts Adressbereiche nach einem Start nicht erneuern, nennt die Meldung die gespeicherte Anzahl statt 0.

**Zu tun:** Nichts.

## v1.19.0-beta.13 — 2026-12-29 — Update-Dialog zeigt nur noch das Wesentliche

- **Datenschutzerklärung 1.8** als mitgelieferte Fassung. Sie beschreibt, was ein mit dem Hub verbundenes Gateway von selbst abfragt und was dabei gespeichert wird. Du musst nicht zustimmen.
- Funktionen, die noch nicht überall erprobt sind, tragen jetzt das Kennzeichen „Vorschau“. Bisher stand dort „Preview“.
- **Nach einem Update** zeigt der Dialog die alte und die neue Version und einen Satz, woher sie kam, zum Beispiel „Fertiges Abbild geladen.“ Die technischen Zeilen stehen nur noch unter *Vollständiges Protokoll anzeigen*. Zu sehen ab dem nächsten Update nach diesem.
- **Mails an die Administration:** Im klassischen Outlook erschienen Tabellen und der Firmenname in Times New Roman. Jetzt haben sie dieselbe Schrift wie der übrige Text.

**Zu tun:** Nichts.

## v1.19.0-beta.12 — 2026-12-29 — Oberfläche bleibt bedienbar, wenn Microsoft nicht erreichbar ist

- **Behoben: War Microsoft nicht erreichbar, blieb die Weboberfläche minutenlang stehen.** Das betraf Gateways, die seit dem letzten Start noch keine Verbindung zu Microsoft hatten, etwa nach einem Neustart während einer Störung. Schon die Zustandsabfrage `/health` versuchte dann jedes Mal, die Anmeldung bei Microsoft aufzubauen, und hielt dabei alle anderen Seiten an. Jetzt geschieht das nur noch dort, wo wirklich ein Token gebraucht wird, und blockiert keine andere Abfrage.
- Dasselbe gilt jetzt für die Suche nach Updates, wenn GitHub nicht antwortet, und für die Verbindung zu Key Vault.

**Zu tun:** Nichts.

## v1.19.0-beta.11 — 2026-12-29 — Firmenlogo in Mails in der richtigen Größe

- **Behoben: Das Firmenlogo erschien im klassischen Outlook in voller Pixelgröße** und füllte bei großen Bildern das ganze Fenster. Betroffen waren die Mails an die Administration und die Mails des E-Mail-Portals an Empfänger. Jetzt steht es dort höchstens 48 beziehungsweise 52 Pixel hoch, der Firmenname daneben oder darunter. Ein kleineres Bild musst du dafür nicht hochladen.

**Zu tun:** Nichts.

## v1.19.0-beta.10 — 2026-12-29 — Entfernter Bypass-Wächter kommt nicht zurück

- **Behoben: Nach dem Entfernen des letzten Bypass-Wächters stand beim nächsten Start wieder ein „Wächter 1“ in der Liste,** „eingerichtet, noch kein Heartbeat“ und „vor dem Register angelegt“. In Azure gab es ihn nicht. Das Gateway hatte ihn aus einem alten, liegen gebliebenen Zugangsmerkmal neu angelegt; das wird jetzt gelöscht.

**Zu tun:** Nichts. Ein solcher „Wächter 1“ verschwindet beim Start, sobald er eine halbe Stunde lang da war, ohne sich zu melden.

## v1.19.0-beta.9 — 2026-12-29 — „Verteilung prüfen“ bei den Outlook-Add-ins

- **Aus „Neu prüfen“ wird „Verteilung prüfen“.** Der Knopf unter der Tabelle der Outlook-Add-ins fragt Exchange, welche Postfächer die neue Fassung schon haben, und aktualisiert danach die Spalte „Verteilt“. Bisher las er nur den Stand des Admin Centers, und den gibt Microsoft dem Gateway zurzeit nicht heraus. Nennt Exchange zu einem Postfach nichts, steht das daneben.
- Der Hinweis auf die verweigerte Abfrage (403) entfällt. Den Stand des Admin Centers liest das Gateway bei jedem Hochladen mit.
- **Geteilte Postfächer** zählen bei „Verteilt“ nicht mehr mit. Sie bekommen selbst kein Add-in, dort arbeitet das der Person, die sie öffnet.
- **Bypass-Wächter in Azure entfernen:** Das Gateway sieht nach dem Löschen in Azure nach. Ist noch etwas da, bleibt der Wächter in der Liste, dort steht, was übrig ist, und du drückst noch einmal *Entfernen*. Bei „zu viele Anfragen“ (429) wartet es und versucht es erneut. Bisher konnte ein Speicherkonto stehen bleiben, ohne dass es gemeldet wurde.
- Ohne Wächter steht neben „Bypass-Wächter aktiv“ nicht mehr grün „Aktiv“, sondern dass keiner eingerichtet ist.

**Zu tun:** Nichts.

## v1.19.0-beta.8 — 2026-12-29 — Add-in zeigt, ob es schon das neue ist

- **„Info“ im Outlook-Add-in für Signaturen:** Unter *Angaben für die IT* steht jetzt je Outlook „neues Add-in“ oder „noch das alte Add-in“. Bisher ließ sich das nicht erkennen, denn nach einem Neustart von Outlook lädt auch das alte Add-in den neuen Programmcode.
- Die Zeile „Manifest“ heißt jetzt „Add-in-Fassung im Gateway“. Sie nennt die Fassung, die das Gateway bereithält, nicht die in deinem Outlook.
- **„S/MIME-Optionen“ meldet seine Fassung schon, wenn du eine Mail beginnst.** Bisher geschah das erst beim Senden oder beim Klick auf *Verschlüsseln* oder *Signieren*; nach einem Neustart von Outlook stand unter „Info“ so lange der alte Stand.

**Zu tun:** Nichts.

## v1.19.0-beta.7 — 2026-12-29 — Updates auch ohne GitHub, E-Mail zu neuen Add-ins

- **Neu: Webseite als zweite Quelle.** Antwortet GitHub nicht, holt das Gateway Updates von unserer Webseite exogateway.zarenko.net. Unter *Einstellungen → Betrieb → Gateway aktualisieren* (erweiterte Einstellungen) wählst du „Automatisch“, „GitHub“ oder „Webseite“. Vorgabe ist „Automatisch“: zuerst GitHub, die Webseite nur als Ersatz.
- **Geprüft vor dem Einspielen:** Das Gateway nimmt von dort nur Pakete mit gültiger Signatur, nie eine ältere Version als die laufende. Passt etwas nicht, bleibt alles, wie es ist, und das Update-Protokoll nennt den Grund.
- Von der Webseite kommt immer das fertige Abbild der neuesten Version. Eine bestimmte Version wählst du weiter nur bei GitHub.
- **Add-ins hochladen:** Neben dem Anmeldecode steht jetzt, was Microsoft dabei anzeigt: das Werkzeug „Centralized Deployment PowerShell Tools“ und als Ort den Standort des Gateways, bei Azure zum Beispiel Irland.
- **Neu: E-Mail, wenn ein Outlook-Add-in hochzuladen ist.** Sie kommt einmal je neuer Fassung und nach sieben Tagen noch einmal als Erinnerung. Dann wird auch das Banner gelb und erscheint wieder, falls du es ausgeblendet hast. Abschalten kannst du sie unter *Einstellungen → Allgemein → Benachrichtigungen*.
- **Neu: Logo und Firmenname in den Mails an die Administration.** Beides trägst du unter *Einstellungen → S/MIME → Firmenname und Logo* ein; die Angaben gelten auch für das E-Mail-Portal und sind jetzt auch ohne Portal erreichbar. Die Fußzeile nennt die Adresse des Gateways.
- **Spalte „Verteilt“ bei den Outlook-Add-ins** zählt nur noch Postfächer mit der neuen Fassung. Bisher zählte auch das alte Add-in, wenn Outlook es nach dem Hochladen noch benutzte.

**Zu tun:** Nichts. Beschränkt deine Firewall den ausgehenden Verkehr des Hosts, gib für die zweite Quelle exogateway.zarenko.net und den Speicher der Pakete auf Port 443 frei.

## v1.19.0-beta.6 — 2026-12-29 — Neue Outlook-Add-ins: eine Aufgabe statt mehrerer

- **Eine Aufgabe, ein Banner:** Was an Outlook-Add-ins hochzuladen ist, steht jetzt in einer Aufgabe „Neue Outlook-Add-ins hochladen“ mit einem Knopf. Bisher waren es bis zu drei, dazu mit der langen Anleitung für den Weg von Hand.
- **Schritt für Schritt:** „Meine Abwesenheit & Signatur“ meldet sich von selbst, sobald es an der Reihe ist. Bis dahin steht beim Hochladen, wann es folgt. Die Aufgabe zur Teams-App erscheint erst, wenn die Outlook-Add-ins hochgeladen sind.
- Der Knopf heißt überall „Hochladen“, auch bei einer neuen Fassung.
- **Nach einem Update** beginnt die Seite beim Neuladen oben. Bisher stand sie bei „Gateway aktualisieren“, und neue Hinweise lagen über dem Bildrand.

**Zu tun:** Nichts.

## v1.19.0-beta.5 — 2026-12-29 — Neue Add-ins: Banner, wenn etwas hochzuladen ist

- **Banner statt nur einer Aufgabe:** Ist eine neue Fassung von „Signatur einfügen“ hochzuladen, steht das jetzt oben auf jeder Seite, mit dem Weg zum Hochladen. Sobald „Meine Abwesenheit & Signatur“ an der Reihe ist, kommt dafür ein eigenes Banner.
- **Von Hand hochgeladen:** Der Hinweis zu „Signatur einfügen“ verschwindet, sobald das erste Postfach die neue Fassung benutzt. Bisher blieb er stehen, wenn Microsoft dem Gateway das Nachlesen verweigert.

**Zu tun:** Nichts.

## v1.19.0-beta.4 — 2026-12-29 — Neue Add-ins: das zweite folgt spätestens 72 Stunden nach dem ersten

- **„Meine Abwesenheit & Signatur“** gibt das Gateway spätestens 72 Stunden nach dem Hochladen von „Signatur einfügen“ frei, früher, wenn alle aktiven Postfächer umgestellt sind. Bisher zählten 4 Tage, und erst ab dem ersten Postfach mit der neuen Fassung.
- Hast du „Signatur einfügen“ von Hand hochgeladen und Microsoft verweigert dem Gateway das Nachlesen, zählen die 72 Stunden ab dem ersten Postfach, das die neue Fassung benutzt.

**Zu tun:** Nichts.

## v1.19.0-beta.3 — 2026-12-29 — Eigene Seite für Portal-Nachrichten

- **„Meine verschlüsselten Portal-Nachrichten“** ist jetzt eine eigene Seite und zeigt nur diese Nachrichten. Bisher stand die Liste bei Abwesenheit und Signatur. Dorthin führt der Link im Add-in „S/MIME-Optionen“; unter „Meine Abwesenheit & Signatur“ steht er in der Fußzeile, sobald es Nachrichten gibt.

**Zu tun:** Nichts.

## v1.19.0-beta.2 — 2026-12-29 — Outlook-Add-ins neu aufgeteilt, mit neuen Namen und Symbolen

- Das Add-in, das die Signatur beim Schreiben einfügt, heißt jetzt „Signatur einfügen“. Es hat einen eigenen Knopf, mit dem man eine andere Signatur wählt oder sie erneut einfügt.
- Das Knopf-Add-in heißt „Meine Abwesenheit & Signatur“ und öffnet die eigene Abwesenheit und die Signaturwahl. Ist die zentrale Abwesenheit ausgeschaltet, heißt es „Meine Signatur“. Die Teams-App trägt denselben Namen.
- Das S/MIME-Add-in heißt „S/MIME-Optionen“, ohne den Namen des Gateways davor.
- Bis ein Postfach die neuen Fassungen übernommen hat, arbeitet es mit den bisherigen Add-ins weiter. Outlook braucht dafür nach dem Aktualisieren bis zu 3 Tage.

**Zu tun:** Aktualisiere die Add-ins im Microsoft 365 Admin Center unter Einstellungen → Integrierte Apps, in zwei Schritten. Die Dateien und Adressen stehen im Gateway unter Einrichtung → Outlook-Add-ins.
1. Jetzt: „Signatur einfügen“, „S/MIME-Optionen“ und die Teams-App, soweit du sie nutzt. Stimme den Änderungen zu.
2. Danach das Knopf-Add-in. Das Gateway gibt es frei, sobald alle aktiven Postfächer umgestellt sind, spätestens 4 Tage nach der ersten Meldung. Die Einrichtung zeigt den Stand, und eine Aufgabe erinnert dich.

## v1.19.0-beta.1 — 2026-12-29 — S/MIME-Optionen in Outlook: Link zu den eigenen Portal-Nachrichten

- **Add-in „S/MIME-Optionen“:** Bei eingeschaltetem E-Mail-Portal steht unter den Schaltern der Link „Meine verschlüsselten Portal-Nachrichten“. Er öffnet im Browser die Seite des Mitarbeiters mit der Liste seiner Nachrichten: gelesen, beantwortet, abrufbar bis. Bisher stand sie nur ganz unten auf dieser Seite.
- Die Liste heißt dort jetzt ebenso. Bisher hieß sie „Meine verschlüsselten Nachrichten“, zeigte aber nur die aus dem E-Mail-Portal.

**Zu tun:** Nichts. Das Add-in musst du dafür nicht neu hochladen.

## v1.18.29 — 2026-12-29 — Mails mit langen Listen ohne Verzögerung

- **Lange Listen mit einem Text aus der Signatur**, etwa dem Firmennamen in jeder Zeile, halten den Versand einer Mail nicht mehr auf. Vor dem Anhängen sieht das Gateway nach, ob die Signatur schon in der Mail steht. Bei 10.000 solcher Zeilen dauerte das mehrere Sekunden, jetzt einen Bruchteil davon. Andere Mails waren nicht betroffen.

**Zu tun:** Nichts.

## v1.18.28 — 2026-12-28 — Zertifikat eingerichtet: eine Mail statt zwei

- **Postfachinhaber bekommen nach der Ausstellung nur noch eine Mail:** „Dein Signaturzertifikat ist eingerichtet“. Ersetzt das Gateway die Mails der Zertifizierungsstelle, hängen die Originale dort an. „Deine Adresse ist bestätigt“ gibt es nicht mehr.
- **Name der Zertifizierungsstelle:** Mails und Seiten für Postfachinhaber nennen die Stelle, zum Beispiel „Certum“, statt des Produkts mit Laufzeit.
- **Signaturen → Vorlagen:** Aus „Zertifikat: fertig eingerichtet“ und „Zertifikat: Mails der Zertifizierungsstelle ersetzt“ wird eine Vorlage. Nicht angepasste Texte bekommen die neue Fassung beim Update von selbst. Hast du die erste angepasst, gilt dein Text weiter, und der Editor weist auf die neue Fassung hin. Eine eigene Fassung der zweiten wird nicht mehr benutzt und liegt danach im Datenordner unter `vorlagen-alt`.

**Zu tun:** Nichts.

## v1.18.27 — 2026-12-28 — Key Vault: Status je Zertifikat, ältere Mails sicher lesbar

- **S/MIME → Schlüsselverwaltung, „Key Vault Status prüfen“:** Geprüft wird jetzt jedes Zertifikat statt nur die Adresse. Fehlt im Key Vault der Schlüssel zu einem Zertifikat, steht das in dessen Zeile.
- **Mails an ein früheres Zertifikat:** Fehlt dessen Schlüssel im Key Vault das Recht zu entschlüsseln, trägt das Gateway es an genau diesem Schlüssel nach. Im Modus „Strikt“ konnten solche Mails verschlüsselt bleiben.
- **Technisches Protokoll:** Liegt ein Schlüssel nur auf dem Gateway, etwa nach einer Erneuerung, steht beim Entschlüsseln kein Fehler mehr. Das Gateway nimmt dann den lokalen Schlüssel.

**Zu tun:** Nichts.

## v1.18.26 — 2026-12-28 — Mailprotokoll: „Ereignis“ statt „Was geschah“

- **Protokolle → Mails:** In der aufgeklappten Mail heißt die erste Zeile „Ereignis“.

**Zu tun:** Nichts.

## v1.18.25 — 2026-12-28 — Drehender Pfeil hört nach dem Ergebnis auf

- **Einstellungen → Betrieb, Neustart des Hosts:** Neben „Der Host ist neu gestartet, das Gateway läuft wieder“ dreht sich kein Pfeil mehr. Dasselbe gilt für andere Stellen, an denen ein Ergebnis auf eine Fortschrittsanzeige folgt, etwa wenn sich die Postfächer nicht laden lassen.

**Zu tun:** Nichts.

## v1.18.24 — 2026-12-28 — Update: auf Wunsch immer auf dem eigenen Rechner bauen

- **Einstellungen → Betrieb → Gateway aktualisieren** (erweiterte Einstellungen): Mit „Immer auf diesem Rechner bauen“ lädt das Update nie ein fertiges Abbild, sondern baut jede Version aus dem Quelltext. Vorgabe ist aus. Gibt es kein fertiges Abbild, baut das Gateway wie bisher von selbst.
- **Kanal Beta:** Mit dem Haken kommt der neueste Stand, auch wenn seine automatischen Prüfungen noch fehlen. Ohne ihn wartet Beta weiter auf den nächsten geprüften Stand.

**Zu tun:** Nichts.

## v1.18.23 — 2026-12-28 — Mailprotokoll nennt das benutzte Zertifikat

- **Protokolle → Mails:** Klappst du eine Mail auf, steht dort, mit welchem Zertifikat sie signiert oder entschlüsselt und für welche Empfänger-Zertifikate sie verschlüsselt wurde: gültig bis, Aussteller, Seriennummer. Dazu steht, ob der Schlüssel aus dem Key Vault oder vom Gateway kam.
- Dieselben Angaben stehen im technischen Protokoll. Mails von vor dem Update haben sie nicht.

**Zu tun:** Nichts.

## v1.18.22 — 2026-12-28 — Neues Zertifikat erscheint von selbst auf der S/MIME-Seite

- **S/MIME, Zertifikat bestellen:** Spielt das Gateway das Zertifikat im Hintergrund ein, während die Seite offen ist, lädt sie jetzt immer von selbst neu. Bisher konnte der Fortschrittskasten verschwinden, und das alte Zertifikat blieb bis zum Neuladen stehen.
- Danach steht beim Postfach „Neues Zertifikat ist da, gültig bis …“.
- Bricht die Verbindung während der Bestellung kurz ab, fragt die Seite weiter nach.

**Zu tun:** Nichts.

## v1.18.21 — 2026-12-28 — Hinweis bei „Automatisch erneuern“ klarer

- **S/MIME, je Postfach unter „…“:** Der Hinweis nennt den Weg zu einem neuen Zertifikat vor dem Ablauf: „Zertifikat bestellen“. „Automatisch erneuern“ bestellt erst kurz vor dem Ablauf; wie viele Tage vorher, steht dabei.

**Zu tun:** Nichts.

## v1.18.20 — 2026-12-28 — Bezugsweg heißt „Anderweitig besorgen und hier hochladen“

- **S/MIME, Bezugsweg für Zertifikate:** Aus „Selbst besorgen und hochladen“ wird „Anderweitig besorgen und hier hochladen“. Das Zertifikat kommt von woanders, hochgeladen wird es im Gateway. Am Ablauf ändert sich nichts.

**Zu tun:** Nichts.

## v1.18.19 — 2026-12-28 — Veralteter Add-in-Code: welches Postfach, welches Gerät

- **Einstellungen → Signatur:** Der Hinweis „Postfach mit veraltetem Add-in-Code“ nennt jetzt die E-Mail-Adresse. Bisher stand dort bei den meisten Postfächern nur die Kennung aus Exchange.
- **Gerät finden:** Dazu stehen Uhrzeit und IP-Adresse der Meldung, auch im Postfach-Status. Den Rechnernamen gibt Outlook nicht an Add-ins weiter. Sitzt das Gateway außerhalb des Büros, ist es die gemeinsame Adresse des Büros. Meldungen von vor dem Update haben keine IP-Adresse. Gespeichert wird sie 14 Tage.

**Zu tun:** Nichts.

## v1.18.18 — 2026-12-28 — Konfiguration aus älteren Fassungen richtig importieren

- **Konfiguration importieren (XML):** Eine Datei aus einer älteren Fassung wird jetzt so umgestellt wie bei einem Update. Bisher konnten dabei einzelne Einstellungen verloren gehen, zum Beispiel, dass die interne Signatur vom Gateway kommt.
- Stammt die Datei aus einer neueren Fassung oder nennt sie keine, sagt die Seite das nach dem Import. Neue Exporte nennen ihren Stand.

**Zu tun:** Nichts.

## v1.18.17 — 2026-12-28 — Notfall-Webmail immer mit Signatur

- **Notfall-Webmail:** Dort gibt es kein Add-in. Mails von dort bekommen Signatur, Banner und Disclaimer deshalb immer vom Gateway, auch wenn sie sonst nur vom Add-in kommen. Die Vorschau zeigt sie wie bisher. Was du unter „Quelle der Bausteine“ für beide ausgeschaltet hast, bleibt auch im Webmail weg.

**Zu tun:** Nichts.

## v1.18.16 — 2026-12-28 — Neue Installationen: Signatur vom Add-in, die Einrichtung fragt danach

- **Neue Installationen:** Die Signatur und die interne Signatur setzt ab Werk nur das Outlook-Add-in, Banner und Disclaimer weiter das Gateway. So sieht jeder seine Signatur schon beim Schreiben.
- **Neue Installationen:** Die Einrichtung hat dafür einen eigenen Schritt „Signatur und Banner: Add-in oder Gateway“. Dort wählst du für jeden Baustein Add-in, Gateway oder beide. Wählst du das Add-in, ist „Outlook-Add-ins bereitstellen“ gleich eingeschaltet. Solange das Add-in nicht verteilt ist, gehen Mails ohne Signatur hinaus.
- Bestehende Installationen behalten ihre Einstellung, auch wenn du eine ältere Konfiguration importierst.

**Zu tun:** Nichts.

## v1.18.15 — 2026-12-28 — Postfach ausscheiden meldet jeden offenen Schritt

- „Ausscheiden …“ prüft jetzt, ob das Postfach danach wirklich nicht mehr aktiviert ist. Sind die Zertifikate gerade nicht lesbar, steht das als offener Schritt im Fenster, und du kannst den Rest nachholen.
- **Änderungsprotokoll:** Abgebrochene Bestellungen und widerrufene Zertifikate stehen dort mit dem Stand vorher und nachher.
- **Bestellung über den Hub:** Lässt sich der Start nicht ins Änderungsprotokoll schreiben, wird trotzdem bestellt.

**Zu tun:** Nichts.

## v1.18.14 — 2026-12-28 — Interne Signatur bleibt beim Update erhalten, Bezugsweg steht einmal im Protokoll

- **Interne Signatur:** Kam sie bisher vom Gateway, setzt das Update den neuen Haken „Gateway“ dafür. Rein interne Mails behalten damit ihre Signatur. Kam sie wegen des Hakens der normalen Signatur nicht vom Add-in, bleibt auch das so.
- **Änderungsprotokoll:** Ein geänderter Bezugsweg steht nur noch einmal da, mit altem und neuem Namen. Das gilt auch, wenn ihn eine Sammelbestellung ändert.
- **Bestellung über den Hub:** Lässt sich das bisherige Zertifikat nicht lesen, bleibt keine angefangene Bestellung mehr liegen, die weitere Bestellungen für das Postfach sperrt.

**Zu tun:** Nichts.

## v1.18.13 — 2026-12-28 — Postfach ausscheiden

- **Eine Person verlässt die Firma:** Unter „Postfächer“ → „Bearbeiten“ gibt es jetzt „Ausscheiden …“. Du siehst zuerst, was bei diesem Postfach passiert, und bestätigst dann. Das Gateway bearbeitet seine Mails nicht mehr, nimmt es aus Verteilerliste und Gruppen, schaltet die automatische Erneuerung aus, bricht laufende Zertifikatsbestellungen ab, macht offene Links ungültig und löscht seine persönlichen Angaben.
- **Zertifikate und Schlüssel bleiben**, damit sich alte verschlüsselte Mails weiter öffnen lassen. Sie stehen auf der Seite „S/MIME“ unter „Ausgeschiedene Postfächer“. An ihren Ablauf erinnert das Gateway nicht mehr. Löschen kannst du sie nur dort, mit „Entfernen“.
- Ein Zertifikat von CASTLE wird nur widerrufen, wenn du den Haken dafür setzt. Bei anderen Zertifizierungsstellen nennt das Fenster den Aussteller.
- Darf sich die Person an der Verwaltung anmelden oder bekommt sie Benachrichtigungen, zeigt das Fenster das mit einem Link zur Stelle. Entzogen wird es nicht von selbst.
- Klappt ein Schritt nicht, laufen die übrigen weiter, und du kannst den Rest nachholen. Kommt die Person zurück, aktivierst du das Postfach neu.
- Der Filter „nur ruhende Zuweisungen“ erscheint nur noch, wenn es ruhende Zuweisungen gibt.

**Zu tun:** Nichts.

## v1.18.12 — 2026-12-28 — „Lokal“ statt „örtlich“

- Oberfläche, Änderungsprotokoll und Anleitungen sprechen jetzt einheitlich vom lokalen Kennwort, vom lokalen Konto und von der lokalen Anmeldung. Im Änderungsprotokoll steht zum Beispiel „Angemeldet mit dem lokalen Kennwort“. Ältere Einträge behalten ihren Wortlaut.

**Zu tun:** Nichts.

## v1.18.11 — 2026-12-28 — Mail zum neuen Zertifikat nennt den richtigen Weg

- **Benachrichtigung an die Verwaltung:** Nach jeder Ausstellung über CASTLE stand dort „per Self-Service erneuert“, auch bei der automatischen Erneuerung. Jetzt nennt sie den Weg, zum Beispiel „wurde automatisch erneuert“ oder „wurde von Hand bestellt“. Statt „Subject“ steht der Aussteller da.
- Die Mail zu Bestellungen über den Hub ist genauso aufgebaut und nennt den Anbieter mit Namen statt mit seiner Kennung.
- Der Betreff heißt nur noch bei einer automatischen Erneuerung „S/MIME-Zertifikat erneuert“, sonst „Neues S/MIME-Zertifikat“. Klappt das Hochladen über den Link nicht, heißt er „S/MIME-Zertifikat nicht hochgeladen“.

**Zu tun:** Nur wenn du diese Mails nach dem Betreff sortierst: Passe deine Regel an.

## v1.18.10 — 2026-12-28 — Änderungsprotokoll: auch Abwahl und Hochladen über einen Link nennen das Postfach

- Schaltet der Postfachinhaber die automatische Verlängerung über den Link in der Ankündigung ab oder lädt er sein Zertifikat über einen Link hoch, steht jetzt das Postfach unter „Wer“, mit dem Weg dahinter. Bisher stand dort „ohne Anmeldung“.

**Zu tun:** Nichts.

## v1.18.9 — 2026-12-28 — Änderungsprotokoll: wer zugestimmt hat und was vorher galt

- **Zustimmung über den Link in der Mail:** Unter „Wer“ steht jetzt das Postfach mit dem Zusatz „über den Einwilligungslink“, auch bei der Bestellung, die daraus folgt. Bisher stand dort „ohne Anmeldung“.
- **Bezugsweg geändert** nennt den bisherigen und den neuen Bezugsweg. Die Zeile erscheint nur noch, wenn er sich wirklich geändert hat, nicht schon beim Umschalten von „Automatisch erneuern“.
- **Einwilligung bearbeitet** nennt den Stand vorher und nachher, zum Beispiel „keine“ und „erteilt durch …“.
- Die Felder „Automatisch erneuern“, „Postfachinhaber benachrichtigen“, „Testumgebung“ und „Bezugsweg“ stehen mit ihrem Namen da.

**Zu tun:** Nichts.

## v1.18.8 — 2026-12-28 — Änderungsprotokoll nennt, woher ein Zertifikat kommt

- **Protokolle → Änderungen:** Bei einer Erneuerung stand dort nur „Zertifikat gespeichert“. Jetzt gibt es drei Zeilen: Erneuerung gestartet (mit Anbieter und Ablauf des bisherigen Zertifikats), altes Zertifikat widerrufen (nur bei CASTLE) und Zertifikat gespeichert (mit Aussteller und Ablauf).
- Jede dieser Zeilen beginnt mit der Herkunft: „Automatische Erneuerung“, „Von Hand bestellt“, „Sammelbestellung“, „Nach Zustimmung des Inhabers bestellt“, „Von Hand hochgeladen“, „Vom Inhaber über den Link hochgeladen“ oder „Aus einer Sicherung eingespielt“. Suchst du nach „Automatische Erneuerung“, siehst du nur, was das Gateway von selbst getan hat.

**Zu tun:** Nichts. Ältere Einträge bleiben, wie sie sind. Bestellungen, die beim Update schon liefen, stehen als „Herkunft unbekannt“ da.

## v1.18.7 — 2026-12-28 — Interne Signatur hat eigene Haken unter „Quelle der Bausteine“

- **Einstellungen → Signatur → Quelle der Bausteine** hat eine Zeile „Interne Signatur“ mit den Haken Add-in und Gateway, wie Signatur, Banner und Disclaimer. Der Haken „Gateway“ ersetzt den Schalter „Interne Signatur auch ohne Add-in anhängen“.
- Bisher hing die interne Signatur im Add-in am Haken der normalen Signatur. Jetzt lassen sich beide getrennt wählen.
- **„Rein interne Mails auch signieren“** legt weiter fest, ob das Gateway Mails nur an Kollegen überhaupt bearbeitet. Ist unter „Quelle der Bausteine“ das Gateway für die interne Signatur aus, setzt es sie auch dann nicht. Ohne zugeordnete interne Signatur gilt wie bisher die normale.
- Der Hinweis „Die interne Signatur setzt nur das Outlook-Add-in“ auf der Postfächer-Seite entfällt.

**Zu tun:** Nur wenn du die interne Signatur nutzt: Sieh einmal unter „Quelle der Bausteine“ nach, ob beide Haken so stehen, wie du es willst. Deine bisherigen Einstellungen wurden übernommen. Ausnahme: Kam die normale Signatur nur vom Add-in und war „Interne Signatur auch ohne Add-in anhängen“ an, setzt das Gateway die interne Signatur jetzt tatsächlich, vorher blieb der Schalter dort wirkungslos.

## v1.18.6 — 2026-12-28 — Hilfeseite für Mitarbeiter nur noch mit Microsoft-Anmeldung

- **`/self/hilfe`** war bisher ohne Anmeldung lesbar. Jetzt meldet sich der Mitarbeiter mit seinem Microsoft-Konto an, meist ohne etwas einzugeben, und landet danach auf der Hilfe, auch beim richtigen Abschnitt.
- Lesen kann sie jeder mit einem Konto deiner Firma, auch wenn die Selbstbedienung aus ist oder sein Postfach nicht im Gateway aktiviert ist. Andere Seiten öffnen sich dadurch nicht.

**Zu tun:** Nur wenn du den Link an Leute ohne Microsoft-Konto deiner Firma gegeben hast: Sie können die Seite nicht mehr öffnen. Schick ihnen die Angaben, die sie brauchen, auf anderem Weg.

## v1.18.5 — 2026-12-28 — CASTLE: Netz- und Serverfehler beenden eine Bestellung nicht mehr

- **CASTLE:** Ein einzelner Netz- oder Serverfehler, während das Gateway auf die Prüfung wartete oder das Zertifikat abholte, beendete die ganze Bestellung. Bei einer Erneuerung war das alte Zertifikat dann schon widerrufen, und das Postfach signierte nicht mehr. Jetzt wiederholt das Gateway den gescheiterten Schritt bis zu fünfmal mit wachsendem Abstand, auch über einen Neustart hinweg. Lehnt CASTLE die Bestellung ab, endet sie wie bisher sofort.

**Zu tun:** Nichts.

## v1.18.4 — 2026-12-28 — Verschlüsselungsregel gilt auch bei angehängter Kalenderdatei

- **Sicherheit:** Hing an einer Mail eine Kalenderdatei (`.ics`) oder eine Mail mit einer Einladung, hielt das Gateway die ganze Mail für einen Termin und gab sie unverändert weiter: ohne Signatur und trotz S/MIME-Regel „Verschlüsseln“ offen, ohne Hinweis an den Absender. Mit `#enc` im Betreff oder dem Knopf im Add-in wurde sie angehalten. Betroffen sind auch frühere Fassungen, darunter 1.17.1.
- Jetzt gelten für solche Mails dieselben Regeln wie für jede andere Mail mit Anhang, auch mit `#enc` und dem Knopf. Einladungen, Absagen und Antworten darauf bleiben unverändert.

**Zu tun:** Nichts.

## v1.18.3 — 2026-12-27 — CASTLE: Bestellung wartet, bis die Antwort zugestellt ist

- **CASTLE:** Konnte das Gateway die Antwort auf die Prüfmail nicht gleich zustellen, legte es sie in die Warteschlange und ließ CASTLE trotzdem sofort prüfen. Die Bestellung scheiterte dann, und bei einer Erneuerung war das alte Zertifikat schon widerrufen: Das Postfach signierte nicht mehr. Jetzt wartet die Bestellung, solange die Antwort in der Warteschlange des Gateways oder des Direktversands liegt, und geht danach von selbst weiter, auch nach einem Neustart. Die S/MIME-Seite zeigt das beim Postfach an.
- Nimmt kein Zustellweg die Antwort an, versucht es das Gateway mehrmals, statt die Bestellung sofort aufzugeben.
- **Grenze:** Nimmt Exchange Online die Antwort an und kann sie danach nicht zustellen, erkennt das Gateway das nicht. Die Bestellung kann dann weiterhin scheitern.
- **Meldungen:** Scheitert eine Bestellung, nennen S/MIME-Seite und Mail an die Administration den Grund als deutschen Satz und die beiden Knöpfe für den neuen Versuch. Die Antwort der Zertifizierungsstelle steht auf der Seite unter „Technische Einzelheiten“.

**Zu tun:** Nichts.

## v1.18.2 — 2026-12-27 — Anmeldebild mit Koffer

- **Anmeldeseite:** Das animierte Bild zeigt neben Siegel und Schloss jetzt auch den Koffer für die Abwesenheit, wie das Symbol des Add-ins. Er sitzt oben rechts, das Schloss gespiegelt darunter und näher am Umschlag.

**Zu tun:** Nichts.

## v1.18.1 — 2026-12-27 — Änderungen während des Speicherns gehen nicht mehr verloren

- **Speichern:** Wer ein Feld änderte, während das Speichern noch lief, verlor diese Änderung ohne Hinweis: Der Knopf zeigte „gespeichert“ und blieb gesperrt. Jetzt bleibt sie als „noch nicht gespeichert“ stehen, und der Knopf ist wieder bedienbar.
- **CASTLE:** Eine Neubestellung scheiterte mit einem Serverfehler der Zertifizierungsstelle, wenn das Postfach noch ein gültiges CASTLE-Zertifikat hatte, das nicht als Standard eingestellt war. Das Gateway widerruft vor der Bestellung jetzt alle gültigen CASTLE-Zertifikate des Postfachs, nicht nur das Standard-Zertifikat. Die Schlüssel bleiben zum Entschlüsseln erhalten.

**Zu tun:** Nichts.

## v1.18.0 — 2026-12-29 — Stabil-Release: Zusammenfassung seit v1.17.0

v1.18.0 ist das nächste Stabil-Release nach v1.17.0 und entspricht inhaltlich v1.17.228. Schwerpunkte:

- **Neu: Änderungsprotokoll.** Unter *Protokolle → Änderungen* steht, wer wann was geändert hat, bei Einstellungen, Postfächern und SMTP-Geräten mit altem und neuem Wert. Geheimes ist verdeckt. Einträge bleiben 365 Tage, einstellbar (v1.17.129).
- **Neu: Outlook-Add-ins direkt aus dem Gateway hochladen.** Du meldest dich jedes Mal mit einem Code als globaler Administrator an, das Gateway lädt fehlende Add-ins hoch und bringt vorhandene auf die neue Fassung. Die Anmeldung wird nicht gespeichert. Der Weg von Hand bleibt (v1.17.104).
- **Neu: Zugriff der Gateway-App einschränken.** Die App erreicht auf Wunsch nur noch die Postfächer, die das Gateway verarbeitet (v1.17.88).
- **Neu: Hilfeseite für Mitarbeiter.** Unter `/self/hilfe` steht in Alltagssprache, wie Signatur und Verschlüsseln funktionieren, ohne Anmeldung (v1.17.158).
- **Betriebsrolle „Nur Notbetrieb“ (Preview).** Das Gateway hält nur die Kopie für den Ernstfall bereit und versendet im Notfall direkt (v1.17.8, v1.17.10).
- **Ausfallschutz.** Die Kopie liegt nur noch verschlüsselt auf der Platte und wird mit deiner Passphrase entsperrt (v1.17.9, v1.17.20–1.17.22). Bei Konten mit gleichem Namen in mehreren Domänen zählt nur das wirklich angemeldete; „Weg prüfen“ prüft jeden lokalen Zielserver (v1.17.122).
- **Zustellung.** Blindkopie-Empfänger bleiben verdeckt und gehen nicht leer aus (v1.17.83, v1.17.89). Mehrfach genannte Empfänger bekommen die Mail nur einmal (v1.17.14), und eine nach einem Neustart wiederholte Einlieferung wird erkannt (v1.17.13). Post an Microsoft-365-Gruppen, die nur interne Absender annehmen, kommt an (v1.17.84). Beschädigtes HTML hält den Mailfluss nicht mehr auf (v1.17.85). Alle akzeptierten Domänen des Tenants gelten als eigene, auch ohne Postfach in der Cloud (v1.17.122). Benennst du ein Postfach oder eine Gruppe in Exchange um, übernehmen die Einstellungen die neue Adresse (v1.17.92).
- **S/MIME.** Verlangt eine Mail Verschlüsselung und ist sie nicht möglich, bekommt der Absender eine Meldung statt einer unverschlüsselten Zustellung (v1.17.28–1.17.31). Eine gescheiterte Entschlüsselung wird immer erkannt (v1.17.97). Interne Exchange-Kopfzeilen stehen nicht mehr im signierten Teil (v1.17.102). Eine Erfolgsmail ersetzt auf Wunsch die Mails der Zertifizierungsstelle (v1.17.38–1.17.48, v1.17.59). Bestellungen über den Hub sichern den Schlüssel vorab und werden nicht doppelt ausgelöst (v1.17.50).
- **S/MIME mit Azure Key Vault.** Nach einer Erneuerung waren Signaturen ungültig, bis der neue Schlüssel in den Key Vault übertragen war. Jetzt sucht das Gateway zu jedem Zertifikat den passenden Schlüssel, nimmt sonst den lokalen und prüft jede Signatur vor dem Versand. Gateways ohne Key Vault waren nicht betroffen (v1.17.226).
- **Vertraulichkeit: Verschlüsselung verlangt heißt verschlüsselt oder nicht gesendet.** Mails, die Outlook schon selbst signiert hatte, dazu Mails mit Kalenderteil und automatisch erzeugte, gingen trotz `#enc` oder „Verschlüsseln“ lesbar hinaus, ebenso Mails an interne Empfänger, wenn interne Mails nicht signiert werden. Jetzt werden sie nicht gesendet, und der Absender erfährt den Grund (v1.17.213, v1.17.215). Automatische S/MIME-Regeln „Verschlüsseln“ gelten jetzt auch für Mails, die Outlook selbst signiert hat (v1.17.221). Outlook, Self-Service und Hilfe sagen außerdem, dass Mails nur an Kollegen normal gehen und dass Termine und Einladungen nie verschlüsselt werden, auch nicht mit `#enc` (v1.17.212, v1.17.214, v1.17.215).
- **Vertraulichkeit bei internen Signaturen.** Eine Signatur, die du für interne Mails vorgesehen hast, geht nicht mehr nach außen, auch wenn jemand sie vorher bearbeitet hat. Das Gateway nimmt sie auch aus der reinen Textfassung der Mail. Lässt sie sich nicht sicher entfernen, geht die Mail nicht hinaus, und der Absender bekommt eine Meldung (v1.17.138).
- **Outlook-Add-in.** Banner und Disclaimer passen immer zu Empfänger, Absender und Kampagne (v1.17.113). Eigener Text in der Signatur, eine gelöschte und eine von Hand gewählte Signatur bleiben beim Empfängerwechsel erhalten (v1.17.125, v1.17.126, v1.17.132, v1.17.137). Beginnt oder endet eine Kampagne vor dem Senden, steht genau ein Banner in der Mail (v1.17.128, v1.17.130).
- **Backup und Update.** Ein Backup mit Signaturvorlagen lässt sich wieder einspielen; seit v1.15.140 brach das ab (v1.17.135). Startet eine neue Version nach dem Update nicht gesund, holt das Gateway die vorige zurück und nennt den Grund (v1.17.133). Es gibt nur noch die Kanäle „Stabil“ und „Beta“; zurück geht es von einer Beta auf die letzte stabile Version (v1.17.136).
- **Sicherheit.** Post von außen mit einer Adresse deiner eigenen Organisation gilt als Post von außen; besteht sie die Echtheitsprüfung von Exchange nicht, wartet sie auf deine Entscheidung (v1.17.77). Obergrenzen schützen Port 25 und 587 (v1.17.87). Adressen aus Zertifikaten, Dateinamen, die Herkunft von Anfragen und Portal-Codes werden strenger geprüft (v1.17.78, v1.17.79, v1.17.95, v1.17.96). Zugangsdaten für die Notfall-Anmeldung und den Zugriffsbereich gehen nur an den eingetragenen Domänencontroller (v1.17.134). Die TLS-Pflicht auf Port 587 gilt je Sende-Identität (v1.17.34).
- **Sicheres E-Mail-Portal** (bisher „Nachrichtenportal“, v1.17.203). Benachrichtigungen und Antworten gelten erst als erledigt, wenn die Zustellung belegt ist; Absender sehen den Verlauf ihrer eigenen Nachrichten (v1.17.69, v1.17.72).
- **Oberfläche.** Einrichtung, Einstellungen, Postfächer, S/MIME, Signatur-Editor, Ausfallschutz, Protokolle und Übersicht sind neu geordnet: Alltägliches zuerst, Seltenes eingeklappt (v1.17.105–1.17.116). Mails lassen sich durchsuchen (v1.17.111).
- **Outlook-Add-ins auf einen Blick.** Eine Tabelle zeigt je Add-in, welche Version im Gateway und welche im Admin Center liegt und ob du etwas hochladen musst. Mehrere aktualisierst du mit einer einzigen Anmeldung (v1.17.140).
- **Schnellere Updates im Kanal Beta.** Wie bei „Stabil“ lädt das Gateway ein fertiges, signiertes Abbild, statt selbst zu bauen (v1.17.141). „Letztes Update“ bleibt mit Zeit und Weg sichtbar (v1.17.146).
- **Eingaben werden geprüft.** Unbrauchbare Aufbewahrungsfristen löschten das Mailprotokoll oder verhinderten den Start; sie werden jetzt abgewiesen (v1.17.142). Auch Hostname, doppelte Relay-Geräte und Zertifikate auf fremde Adressen fallen auf (v1.17.143, v1.17.144).
- **Für Mitarbeiter und Empfänger.** Der eigene Abwesenheitstext bleibt erhalten, wenn keine Vorlage zugewiesen ist. Meldungen an Absender nennen die betroffene Mail, und das E-Mail-Portal führt nach falschem oder verlorenem Zugangscode weiter (v1.17.145).
- **S/MIME-Zertifikate laufen von selbst.** Das Gateway bestätigt Bestellungen und spielt Zertifikate ein, auch wenn keine Seite offen ist (v1.17.194). Die Mails der Zertifizierungsstelle verschwinden aus dem Posteingang, der Mitarbeiter bekommt eine Mail mit allen Originalen (v1.17.192). Vor einer Verlängerung bekommt er eine Mail, in der er zustimmen oder ablehnen kann (v1.17.193). Ablehnen beendet weitere Anfragen, und auf seiner Seite kann er eine Zustimmung widerrufen (v1.17.190, v1.17.195). Den Bestelltag stellst du ein (v1.17.182).
- **Antworten auf Portal-Nachrichten.** Schreibt dein Mitarbeiter auf die Antwort aus dem E-Mail-Portal zurück, geht seine Mail immer verschlüsselt hinaus, auch vom Handy (v1.17.165).
- **Texte für Mitarbeiter.** Mails, Hilfe und Seiten sind kürzer und sagen, was los ist und was zu tun ist. Unten steht, wie sie eure IT erreichen, wenn du den Kontakt einträgst (v1.17.176, v1.17.195). Eigene Fassungen der Nachrichtentexte bleiben, die mitgelieferten kannst du vor dem Übernehmen ansehen (v1.17.189).
- **Zustellung in den Graph-Modi.** Mails mancher Postfächer kamen von Exchange zum Gateway zurück und blieben in der Warteschlange. Die Ursache ist behoben, und was trotzdem zurückkommt, wird einmal erneut zugestellt (v1.17.200).
- **Zertifikate bezahlst du bei der Bestellung.** Ein Guthaben gibt es nicht mehr. Du hinterlegst eine Karte, ohne dass etwas abgebucht wird; kommt eine Bestellung nicht zustande, geht der Betrag auf dieselbe Karte zurück (v1.17.209).
- **Umstieg auf Debian 13.** Läuft dein Host noch mit Debian 12, führt der Hinweis unter *Einstellungen → Betrieb* zu einer [Anleitung](https://github.com/azitc-ac/EXO-Signature-Gateway/blob/main/docs/debian-13-umstieg.md) (v1.17.227).
- **Geänderte Einstellungen sind markiert.** Jede Einstellungsseite zeigt, was vom Standard abweicht, und nennt an jedem Feld den Standard (v1.17.202).
- **Gateway-Name.** Passt er nicht zu den Regeln in Exchange, fragt das Gateway vor dem Speichern nach und meldet es als dringende Aufgabe (v1.17.201).
- **CASTLE-Freigabe zurücknehmen.** Der ab Werk freigegebene Aussteller lässt sich wie jeder andere entfernen (v1.17.205).
- **Neu: Eingangs-Connector nach dem Wechsel zu Graph entfernen.** Den Eingangs-Connector aus dem Modus SMTP braucht es in Graph-only und Graph++ nicht mehr. Das Gateway findet ihn und entfernt ihn auf Klick, wenn 7 Tage keine Post darüber kam (v1.17.198, v1.17.208).
- **Host neu starten.** Steht nach Updates des Betriebssystems ein Neustart aus, löst du ihn in der Oberfläche aus (v1.17.178).
- **Abmelden** beendet die Sitzung auch auf dem Server (v1.17.170).
- **Neu erteilte Rechte** wirken nach wenigen Minuten statt nach bis zu 90 (v1.17.91, v1.17.211).
- **Neuer Schlüssel für die Signatur der Releases.** Das Update bringt ihn mit. Archive bis v1.17.1 prüfst du von Hand weiter mit dem bisherigen (v1.17.228).
- **Preview.** Funktionen, die noch nicht überall erprobt sind, tragen das Abzeichen „Preview“ (v1.17.118).
- **Entfallen.** „Private Mails“ (`#privat`) gibt es nicht mehr. Mit `#nogw` im Betreff geht eine Mail unberührt durch das Gateway (v1.17.26). „Selbsterstellte Desktop-Signaturen entfernen“ ist gestrichen, weil sich solche Signaturen nicht sicher erkennen lassen (v1.17.202).

**Zu tun:**
- **Aktualisiere zeitnah**, wenn bei dir jemand `#enc` oder „Verschlüsseln“ nutzt, siehe „Vertraulichkeit“.
- **Outlook:** Beende das klassische Outlook nach dem Update ganz und starte es neu. Aktualisiere im Microsoft 365 Admin Center das Add-in „Signatur automatisch einfügen“, von Hand oder mit „Add-ins hochladen“; die Aufgabe im Gateway führt dorthin. Die Verteilung dauert bis zu 72 Stunden.
- **Eigene Signatur für interne Mails:** Aktualisiere zeitnah, siehe „Vertraulichkeit“.
- **Bisher auf „Nightly“ oder „Entwicklung“:** Du stehst nach dem Update auf „Beta“. Willst du nur freigegebene Versionen, stell unter *Einstellungen → Betrieb* auf „Stabil“.
- **Notfall-Anmeldung findet nach dem Update keine Konten mehr:** Trag die Basis-DN der Domäne ein, die dein Domänencontroller selbst führt.
- **Ausfallschutz eingeschaltet:** Bestätige unter *Notbetrieb → Verschlüsselung der Kopie* die Passphrase schon vor dem Update, denn der Neustart sperrt die Kopie. Ist noch keine eingerichtet, richte sie ein und bewahre die Passphrase sicher auf; bis dahin ruht der Abgleich. Hast du mehrere lokale Zielserver, klicke auf „Weg prüfen“.
- **Dienste, die von außen mit deiner Domäne senden:** Richte für sie SPF und DKIM ein, sonst hält das Gateway ihre Mails an.
- **Mit Hub-Anbindung:** Stimme den neuen Bedingungen zu, sobald der Hinweis erscheint. Bis dahin sind neue kostenpflichtige Vorgänge gesperrt, der Mailfluss läuft weiter.
- **Modus Graph++:** Erscheint die Aufgabe „Fehlende Berechtigungen der Gateway-App erteilen“, melde dich dort einmal als Administrator an.
- **Graph-only und Graph++:** Erscheint die Aufgabe „Nicht mehr gebrauchten Eingangs-Connector entfernen“, entferne ihn dort.
- **Kostenpflichtige Zertifikate über den Hub:** Prüfe unter *Einstellungen → Lizenz & Konto*, ob eine Karte hinterlegt ist.
- **Warteschlange in Graph-only und Graph++:** Stelle Mails mit dem Grund „von Exchange zurückgekommen“ dort zu. Sie gehen jetzt hinaus.
- **Aufgabe „Gateway-Name passt nicht zu den Objekten in Exchange“:** Trag den Namen ein, den sie nennt.
- **Aufgabe „Ausnahmen im Mailfluss sind ohne Wirkung“:** Entferne die genannten Ausnahmen.
- **„Selbsterstellte Desktop-Signaturen entfernen“ war eingeschaltet:** Bitte die Mitarbeiter, ihre eigene Signatur in Outlook am PC zu löschen.
- **Betriebsart „Nur Add-in“:** Prüfe unter *Einstellungen → Signatur* die Auswahl unter „Interne Mails“.
- **Mail-Routing mit dem Ziel „direkt“:** Sieh nach, ob an einer Regel „wirkt noch nicht“ steht.
- **`#privat` genutzt:** Nimm für diese Mails `#nogw`.
- **Eigene `docker-compose.yml`:** Ergänze am Gateway-Dienst `stop_grace_period: 40s`.
- **Regel in Exchange oder Outlook auf „Signatur nicht bestätigt“:** Der Vermerk im Betreff heißt jetzt „Absender nicht bestätigt“. Stell die Regel um.
- **Eigene Fassungen der Nachrichtentexte:** Sieh dir unter *Signaturen → Nachrichten an Postfachinhaber und externe Empfänger* die neuen Texte an. Eine eigene Fassung von „Zustimmung erbeten“ sagt sonst nichts von der Verlängerung.
- **Eigene Anleitungen für Mitarbeiter:** Mehrere Mails haben neue Betreffzeilen, und angehaltene Mails melden sich mit „Nicht zugestellt: …“.
- **IT-Kontakt:** Trag ihn unter *Einstellungen → IT-Kontakt für Mitarbeiter* ein.
- **Empfohlen:** Schränke unter *Einrichtung → Zugriff der App auf Postfächer* den Zugriff ein. Bis Exchange das anwendet, vergehen 30 Minuten bis gut 3 Stunden.

## v1.17.228 — 2026-12-28 — Neuer Schlüssel für die Signatur der Releases

- **Releases ab v1.18.0 tragen eine Signatur mit einem neuen Schlüssel.** Das Update legt ihn auf dem Host ab (`tools/release-schluessel.pem`), der Update-Dienst prüft damit fertige Abbilder und Offline-Pakete.
- **Prüfst du Archive von Hand,** nimm ab v1.18.0 den neuen Schlüssel. Archive bis v1.17.1 bleiben mit dem bisherigen gültig. Beide Fingerabdrücke stehen in der [Installationsanleitung](docs/installation.md#release-archiv-selbst-prüfen-optional).

**Zu tun:** Nichts.

## v1.17.227 — 2026-12-28 — Debian 12: Anleitung zum Umstieg auf Debian 13

- **Einstellungen → Betrieb:** Der Hinweis zur Unterstützung von Debian 12 führt jetzt zu einer Anleitung: vorher sichern, umsteigen, prüfen, zurück. Auf arm64-VMs in der Cloud ist vor dem Neustart ein zusätzlicher Schritt nötig, sonst startet der Rechner womöglich nicht mehr.

**Zu tun:** Nichts.

## v1.17.226 — 2026-12-28 — Key Vault: gültige Signatur auch nach einer Erneuerung

- **Mit Azure Key Vault waren Signaturen nach einer Erneuerung ungültig**, bis der neue Schlüssel in den Key Vault übertragen war: Das Gateway signierte mit dem dort liegenden Schlüssel des alten Zertifikats und legte schon das neue bei. Empfänger sahen eine Warnung, der Inhalt der Mails war nicht betroffen. Gateways ohne Key Vault waren nicht betroffen.
- Das Gateway sucht jetzt zu jedem Zertifikat den passenden Schlüssel im Key Vault. Liegt er dort nicht, signiert es mit dem lokalen Schlüssel. Beides darf nebeneinander bestehen, auch dauerhaft.
- Vor dem Versand prüft das Gateway jede Signatur aus dem Key Vault gegen das Zertifikat. Eine unpassende geht nicht mehr hinaus.
- **Postfach-Status:** Die Prüfung „Key Vault“ meldet einen Fehler, wenn dort kein Schlüssel zum aktuellen Zertifikat liegt.

**Zu tun:** Nichts.

## v1.17.225 — 2026-12-28 — Mail zur abgelehnten Zertifikatsbestellung nennt die richtige Rückzahlung

- Lehnt die Zertifizierungsstelle eine Bestellung ab, sprach die Mail an die Verwaltung noch von einem Prepaid-Betrag. Jetzt steht dort, dass ein eingezogener Betrag auf dasselbe Zahlungsmittel zurückgeht. An der Rückzahlung selbst ändert sich nichts.

**Zu tun:** Nichts.

## v1.17.224 — 2026-12-28 — Portal-Mail nennt wieder den Betreff

- **E-Mail-Portal:** Die Mail „Verschlüsselte Nachricht von …“ an externe Empfänger nennt wieder den Betreff der Nachricht, wie bis v1.17.157. So erkennt der Empfänger, worum es geht. Der Betreff ist damit so wenig geschützt wie beim Verschlüsseln mit S/MIME, dort steht er ebenfalls offen in der Mail. Text und Anhänge liegen weiter nur im Portal.

**Zu tun:** Nur wenn der Betreff nicht in der Portal-Mail stehen soll: Nimm `{{ betreff }}` unter *Signaturen → Vorlagen* aus der Nachricht „E-Mail-Portal: verschlüsselte Nachricht bereit“, im Betreff und im Text. Eigene Fassungen bleiben unverändert.

## v1.17.223 — 2026-12-27 — Änderungsprotokoll: keine Einträge mehr ohne gültigen Link oder Sitzung

- **Sicherheit:** Das Änderungsprotokoll nahm auch Aufrufe ohne Anmeldung auf, die nichts bewirkt hatten, etwa mit einem ungültigen Link zur Einwilligung oder ein Abmelden ohne Sitzung. So konnten falsche Einträge entstehen und das Protokoll füllen. Betroffen sind die Fassungen ab Einführung des Änderungsprotokolls. Zugang, Rechte und Zertifikate waren nicht betroffen.
- Jetzt entsteht ein Eintrag nur, wenn der Link gilt oder eine Sitzung besteht.
- Antwortet jemand über den Link in der Mail auf die Bitte um Einwilligung, nennt der Eintrag jetzt das Postfach und ob zugestimmt oder abgelehnt wurde. Auch beim Abschalten der automatischen Verlängerung steht das Postfach dabei.

**Zu tun:** Aktualisieren, wenn dein Gateway aus dem Internet erreichbar ist. Ältere Einträge „Einwilligung über den Link beantwortet“ und „Automatische Verlängerung über den Link abgewählt“ belegen für sich allein nichts. Ob eine Einwilligung vorliegt, zeigt die S/MIME-Seite am Postfach.

## v1.17.222 — 2026-12-27 — Kampagnenwechsel: kein zweiter Banner neben dem neuen

- Wechselte eine Kampagne zwischen Schreiben und Senden, konnte der alte Banner neben dem neuen stehen bleiben, wenn Outlook classic ihn in ein Bild verwandelt hatte. Dasselbe galt für Banner nur aus einem Bild und für reine Textmails. Das Gateway suchte die Vorlage des alten Banners nur unter den Signaturen und fand sie nicht. Jetzt sucht es unter den Bannern.

**Zu tun:** Nichts.

## v1.17.221 — 2026-12-27 — Regel „Verschlüsseln“ gilt auch für Mails, die Outlook selbst signiert hat

- **Vertraulichkeit:** Ist in Outlook ein eigenes Zertifikat eingerichtet, kommt die Mail schon signiert am Gateway an und lässt sich dort nicht mehr verschlüsseln. Verlangte eine automatische S/MIME-Regel die Verschlüsselung, ging sie bisher trotzdem lesbar hinaus. Jetzt wird sie nicht gesendet, und der Absender bekommt eine Nachricht mit dem Grund und dem Weg zur Lösung. Bei `#enc` und „Verschlüsseln“ gilt das schon seit v1.17.213.
- Termine und Einladungen hält eine Regel nicht auf. Sie gehen weiter unverschlüsselt hinaus.

**Zu tun:** Nur wenn du unter Einstellungen → S/MIME → Automatische S/MIME-Regeln eine Regel „Verschlüsseln“ hast und Mitarbeiter in Outlook mit einem eigenen Zertifikat signieren: Sag ihnen, dass sie diese Signatur bei den betroffenen Empfängern abschalten. Das Gateway signiert dann selbst.

## v1.17.220 — 2026-12-27 — Bedingungen für den Zertifikatsbezug stehen bei den rechtlichen Dokumenten

- **Einstellungen → Lizenz & Konto → Rechtliche Dokumente** zeigt jetzt auch die Bedingungen für den Zertifikatsbezug, mit Fassung, Stand der Zustimmung und zum Nachlesen. Bisher fehlten sie dort, obwohl die Meldung zu einer abgelehnten Bestellung auf diese Liste verwies.
- Gilt für ein Dokument eine neue Fassung, der du noch nicht zugestimmt hast, führt ein Link in der Liste direkt zur Zustimmung. Vorher stand dort „nur bei Bedarf“.
- **Zertifikat bestellen:** Fehlt die Zustimmung zu einer neuen Fassung, stand der Hinweis als Programmfehler im Protokoll. Er ist jetzt eine Info, und die Meldung auf der Seite nennt nur noch den Grund und den Weg.

**Zu tun:** Nichts.

## v1.17.219 — 2026-12-27 — Outlook verspricht für interne Mails keine digitale Signatur mehr, die es nicht gibt

- Ist „Rein interne Mails auch signieren“ aus (ab Werk), gehen Mails nur an Kollegen ohne digitale Signatur hinaus. Die Zeile über der Mail sagte trotzdem „Wird digital signiert gesendet“. Jetzt steht „(nur an Kollegen: nicht)“ dabei, bis ein externer Empfänger erkannt ist. Auch „S/MIME-Optionen“ und Self-Service weisen darauf hin.

**Zu tun:** Nichts. Sollen auch interne Mails digital signiert werden, schalte unter Einstellungen → Signatur „Rein interne Mails auch signieren“ ein.

## v1.17.218 — 2026-12-27 — Protokoll: keine Warnung mehr bei jedem Senden aus Outlook

- Das Add-in „S/MIME-Optionen“ prüft vor dem Senden, ob „Verschlüsseln“ gewählt ist. War es nicht gewählt, also im Normalfall, stand trotzdem jedes Mal „Outlook-Add-in meldet … Sperrprüfung“ als Warnung im Protokoll. Die Zeile ist jetzt eine Info und kann keine echten Fehler desselben Postfachs mehr verdrängen.

**Zu tun:** Nichts. Outlook classic übernimmt den neuen Code spätestens nach einem Neustart von Outlook.

## v1.17.217 — 2026-12-27 — Postfach-Status: Abbruch und Startzeit des Add-ins auch direkt nach einem Update

- **Postfächer → Status:** „Add-in zuletzt abgebrochen“ erschien nur, wenn sich jedes Outlook des Postfachs seit dem letzten Update gemeldet hatte. Brach das Add-in gleich nach dem Update ab, fehlte die Warnung. Jetzt steht sie immer da.
- Aus demselben Grund fehlte die Startzeit, sobald ein weiteres Outlook seit dem Update nicht benutzt worden war. Jetzt zählen die Outlooks, die sich seitdem gemeldet haben.

**Zu tun:** Nichts.

## v1.17.216 — 2026-12-27 — Banner: der richtige, auch aus Outlook classic und bei internen Mails

- **Outlook classic:** Outlook wandelt einen Banner mit Text beim Senden manchmal in ein Bild um. Das Gateway erkannte ihn dann nicht mehr: Nach einem Kampagnenwechsel ging der alte Banner hinaus statt des neuen, ohne Wechsel konnte er doppelt erscheinen. Jetzt erkennt es ihn am Alternativtext des Bildes.
- **Banner nur aus einem Bild:** Stand noch der Banner einer anderen Kampagne im Entwurf, konnte der neue fehlen. Jetzt wird er angehängt.
- **Mails nur an Kollegen:** War der Entwurf erst an externe Empfänger gerichtet und die Signatur von Hand gewählt, blieb deren Banner stehen, obwohl interne Mails keinen bekommen. Das Gateway nimmt ihn jetzt heraus, solange niemand hineingeschrieben hat.

**Zu tun:** Nichts.

## v1.17.215 — 2026-12-27 — Verschlüsselung gilt auch für interne Empfänger, wenn sie verlangt ist; Abwesenheit und Kampagnen speichern keine falsche Vorbelegung

- **Vertraulichkeit:** Ist „Rein interne Mails auch signieren“ aus (ab Werk), gab das Gateway Mails an interne Empfänger unverändert weiter, ohne `#enc`, „Verschlüsseln“ oder eine Verschlüsselungsregel zu beachten. Lesbar kamen sie deshalb in zwei Fällen an: wenn „an ausschließlich interne Empfänger normal zustellen“ ausgeschaltet war, und in der Betriebsart „SMTP Port 25“ bei den internen Empfängern einer Mail, die auch nach außen ging. Jetzt werden sie verschlüsselt, oder der Absender bekommt eine Meldung mit dem Grund.
- **Fehler während der Verarbeitung:** Scheiterte die Bearbeitung einer Mail sehr früh, gab das Gateway das Original weiter, auch wenn Verschlüsselung verlangt war. Eine solche Mail geht jetzt nicht hinaus, der Absender bekommt eine Meldung. Ohne Verschlüsselungswunsch bleibt es bei der Weitergabe.
- **Termine und Einladungen werden nie verschlüsselt, auch nicht mit `#enc` im Titel.** Sie laufen nicht über das Gateway: Exchange stellt sie direkt zu, damit sie sich annehmen und nachverfolgen lassen. Darauf weisen jetzt Outlook („S/MIME-Optionen“), Self-Service, die Hilfe für Mitarbeiter und Einstellungen → S/MIME hin.
- **Abwesenheit → Bearbeiten:** Ließ sich der Stand nicht aus Exchange lesen, zeigte das Fenster „Aus“, und Speichern schaltete eine laufende Abwesenheit ab. Jetzt steht dort der Grund, und Speichern ist gesperrt.
- **Kampagnen:** Gibt es die Zielgruppe nicht mehr, bleibt sie im Formular sichtbar. Vorher konnte das Feld nach einer Aktion in der Liste leer sein, und Speichern setzte die Kampagne auf alle Postfächer.
- **„… Einstellungen weichen vom Standard ab“** öffnet auch zugeklappte Schritte der Einrichtung und zählt nur, was sich zeigen lässt.
- **Hilfe zum Verschlüsseln:** „Einen Link und einen Code“ steht nur noch da, wenn das E-Mail-Portal eingeschaltet ist.
- **Kleinigkeiten:** Die Übersicht zählt Mails mit nicht bestätigtem Absender zu denen, die auf deine Entscheidung warten. Der Verweis von Mailfluss zu „Modus & Funktionen“ springt an die richtige Stelle.

**Zu tun:** Sag es den Mitarbeitern, die mit `#enc` arbeiten: Vertrauliches gehört in eine eigene Mail, nicht in den Termin.

## v1.17.214 — 2026-12-27 — Outlook zeigt geänderte S/MIME-Optionen bei der nächsten Mail

- **Zeile über der Mail:** Wer „Alle meine Mails nach außen verschlüsseln“ oder „Alle meine Mails digital signieren“ umschaltete, sah in Outlook bis zu 15 Minuten lang noch den alten Stand, also auch „Wird verschlüsselt gesendet“, obwohl es schon ausgeschaltet war. Jetzt berichtigt sich die Zeile beim Öffnen der nächsten Mail, spätestens eine Minute nach der Änderung. Gesendet wurde schon immer nach dem neuen Stand.

**Zu tun:** Nichts.

## v1.17.213 — 2026-12-27 — Verschlüsselung verlangt: drei Arten von Mails gingen trotzdem lesbar hinaus

- **Betroffen:** Mails eines eigenen Absenders mit `#enc` im Betreff oder dem Knopf „Verschlüsseln“, die das Gateway sonst unverändert weitergibt. Das waren Mails, die Outlook schon selbst S/MIME-signiert hatte und die Exchange als Anlage verpackt lieferte, außerdem Mails mit Kalenderteil und automatisch erzeugte Mails (Kopfzeile `Auto-Submitted: auto-generated`), soweit sie über das Gateway laufen. Sie kamen unverschlüsselt an, ohne Meldung.
- **Jetzt:** Eine solche Mail wird nicht gesendet, und der Absender bekommt eine Nachricht „Nicht zugestellt: …“ mit dem Grund und dem Ausweg. Kann das Gateway nicht feststellen, ob eine Mail schon verschlüsselt ist, sendet es sie mit diesem Wunsch ebenfalls nicht.
- **Unverändert:** Ohne Verschlüsselungswunsch gehen diese Mails weiter wie bisher. Dasselbe gilt für vom Mailprogramm verschlüsselte Mails, Post von außen, Abwesenheitsantworten und Mails nur an interne Empfänger, solange „an ausschließlich interne Empfänger normal zustellen“ eingeschaltet ist.

**Zu tun:** Aktualisiere zeitnah. Betroffene Mails stehen unter Protokolle → Mails als unverändert weitergegeben. Termine und Einladungen aus Outlook laufen nicht über das Gateway und werden nie verschlüsselt, siehe v1.17.215.

## v1.17.212 — 2026-12-27 — „Verschlüsseln“ sagt jetzt, dass Mails nur an Kollegen normal gehen

- **Worum es geht:** Mails an ausschließlich interne Empfänger stellt das Gateway unverschlüsselt zu. Für „Alle meine Mails verschlüsseln“ gilt das immer, für den Knopf „Verschlüsseln“ und `#enc`, solange unter Einstellungen → S/MIME „an ausschließlich interne Empfänger normal zustellen“ eingeschaltet ist (ab Werk an). Den Mitarbeitern sagte das niemand: In Outlook stand „Wird verschlüsselt gesendet“, auch wenn die Mail nur an Kollegen ging.
- **In Outlook:** Über der Mail steht jetzt „Wird verschlüsselt gesendet (nur an Kollegen: normal)“. Wird wirklich jede Mail verschlüsselt, bleibt es bei „Wird verschlüsselt gesendet“.
- **„S/MIME-Optionen“, Self-Service und Hilfe:** Der Schalter heißt „Alle meine Mails nach außen verschlüsseln“. Rückfrage und Erklärungen nennen die Ausnahme.
- **Unverändert:** wann das Gateway verschlüsselt. Mails, bei denen auch externe Empfänger dabei sind, werden weiterhin verschlüsselt.

**Zu tun:** Sollen auch rein interne Mails verschlüsselt werden, schalte unter Einstellungen → S/MIME → Sicheres E-Mail-Portal „an ausschließlich interne Empfänger normal zustellen“ aus. Es gilt dann für den Knopf und `#enc`.

## v1.17.211 — 2026-12-27 — Erteilte Rechte wirken nach Minuten, Abwesenheitsantwort ohne internen Vermerk

- **Nach „Fehlende Berechtigungen erteilen“:** Entra trägt ein neues Recht erst nach einigen Minuten in Anmeldungen ein. Meldete sich das Gateway in dieser Zeit an, arbeitete es bis zu 90 Minuten ohne das Recht weiter: Port 587 lehnte mit `535 5.7.3` ab, und die Post nahm den Ersatzweg über Graph. Jetzt fragt das Gateway nach einer solchen Ablehnung höchstens einmal je Minute nach und wiederholt den Versuch, sobald das Recht da ist. Dasselbe gilt für das Ablegen im Posteingang per IMAP.
- **Abwesenheitsantwort nach außen:** In Graph++ beantwortet das Gateway Post von außen selbst. Im Betreff dieser Antwort stand auch der Vermerk für den eigenen Mitarbeiter, etwa „[Absender nicht bestätigt]“. Er fehlt dort jetzt, der Absender sieht seinen eigenen Betreff.

**Zu tun:** Nichts.

## v1.17.210 — 2026-12-27 — Kampagnen: Meldung nach dem Speichern verdeckt keine neuere

- **Signaturen → Kampagnen:** Wer gleich nach dem Speichern weiterarbeitete, dem konnte der Hinweis „erreicht kein Postfach“ eine neuere Meldung überschreiben, etwa die zu einer fehlenden Angabe. Die neuere bleibt jetzt stehen.

**Zu tun:** Nichts.

## v1.17.209 — 2026-12-27 — Zertifikate werden bei der Bestellung bezahlt, ein Guthaben gibt es nicht mehr

- **Einstellungen → Lizenz & Konto:** Aus „Guthaben und Rechnung“ wird „Zahlungsmittel und Rechnungen“. Dort hinterlegst, ersetzt oder entfernst du deine Karte. Beim Hinterlegen wird nichts mehr abgebucht. „Guthaben aufladen“, „Guthaben auszahlen“ und „Betrag je Aufladung“ entfallen.
- **Zertifikate bestellen:** Der Preis wird bei der Bestellung von der hinterlegten Karte eingezogen, bei einer Sammelbestellung in einer einzigen Abbuchung. Die Rückfrage nennt den Betrag. Fehlt die Karte, sagt die Vorschau vor dem Start, wo du sie hinterlegst. Kunden mit Zahlung auf Rechnung bestellen wie bisher.
- **Rückzahlungen:** Kommt eine Bestellung nicht zustande, geht der Betrag auf dieselbe Karte zurück. Nimmt die Karte ihn nicht mehr an, steht das auf derselben Seite, und du nennst dort ein Bankkonto. Restguthaben aus früheren Fassungen wird vollständig zurückgezahlt.
- **Rechtliche Dokumente:** Hub-Nutzungsbedingungen 3.2, Preisliste 1.7 und Datenschutzerklärung 1.7. Die Preise sind unverändert.

**Zu tun:** Gateways mit Anbindung an den Hub: der neuen Fassung der Bedingungen zustimmen, sobald der Hinweis erscheint. Bis dahin sind neue kostenpflichtige Vorgänge gesperrt; der Mailfluss läuft weiter. Bestellst du kostenpflichtige Zertifikate, prüfe außerdem unter Einstellungen → Lizenz & Konto, ob eine Karte hinterlegt ist.

## v1.17.208 — 2026-12-27 — Eingangs-Connector: Die Prüfung liest wirklich die neuesten Mails

- **Einrichtung → EXO Outbound Connector → „Connector prüfen“:** Kommt von der Adresse des Gateways viel Post, liest die Prüfung nur 30 Mails. Das waren nicht die neuesten, sondern beliebige der letzten sieben Tage. Lief kurz vorher Post über den Connector, hieß es deshalb oft „nicht zu klären“ statt „wird noch benutzt“. Jetzt sind es die neuesten 30. Zum Entfernen angeboten wurde der Connector in diesem Fall auch bisher nicht.

**Zu tun:** Nichts.

## v1.17.207 — 2026-12-27 — „Was ist neu?“ öffnet immer dasselbe Fenster

- **Einstellungen → Betrieb:** Der Knopf „Was ist neu?“ klappte bisher weiter unten auf der Seite eine Liste auf und mit demselben Klick wieder zu. Jetzt öffnet er ein Fenster mit den letzten acht Fassungen. Es ist dasselbe, das der Verweis bei einem verfügbaren Update und die Fassungsnummer in der Fußzeile öffnen. Es schließt mit Esc, mit einem Klick daneben oder mit ✕.

**Zu tun:** Nichts.

## v1.17.206 — 2026-12-27 — Mailfluss: „Ausnahmen“ zeigt nur, was in der Betriebsart wirkt

- **Graph-only und Graph++:** Die Karte „Ausnahmen“ zeigte dort immer eine gelbe Warnung, auch ohne eine einzige Ausnahme. Jetzt bietet sie nur an, was in diesen Betriebsarten wirkt: die Post eines fremden Tenants weiterreichen. Ein Satz sagt, dass es die beiden anderen Arten nur mit „SMTP Port 25“ gibt.
- **Warnung nur mit Anlass:** Ist noch eine Ausnahme gespeichert, die in der Betriebsart nicht wirkt, nennt die Karte sie beim Namen, und du kannst sie dort entfernen. Dazu kommt die neue Aufgabe „Ausnahmen im Mailfluss sind ohne Wirkung“.
- **„Selbst zustellen“:** Ausgeschaltet stand dort immer „an deine Zielserver“, auch wenn es keine gab. Jetzt nennt die Zeile die Zielserver, an die wirklich Post geht, sonst nur Exchange Online.

**Zu tun:** Nur, wenn die Aufgabe erscheint: Einstellungen → Mailfluss → Ausnahmen, die genannten Ausnahmen entfernen oder zu „SMTP Port 25“ wechseln.

## v1.17.205 — 2026-12-27 — Die ab Werk gesetzte Freigabe für CASTLE lässt sich zurücknehmen

- **Einstellungen → S/MIME → „Freigegebene Aussteller“:** Der ab Werk freigegebene Aussteller „CASTLE Platform IRE1“ hat jetzt wie die eigenen den Knopf „Freigabe zurücknehmen“. Das bleibt auch nach Updates so. „Wieder freigeben“ steht danach an derselben Stelle.
- **Rückfrage mit den Folgen:** Sie nennt, ob CASTLE als Bezugsweg eingestellt ist und wie viele Postfächer Zertifikate von dort haben. Bestellen, Erneuern und Signieren mit CASTLE funktionieren ohne die Freigabe weiter. Mails von außen mit CASTLE-Signatur bekommen den Vermerk „Absender nicht bestätigt“, und neue Zertifikate daraus warten auf eine Entscheidung.
- **Neue Aufgabe „CASTLE ist Bezugsweg, aber nicht mehr freigegeben“:** Sie erscheint, solange beides nicht zusammenpasst.

**Zu tun:** Nichts. CASTLE bleibt freigegeben, solange du es nicht änderst.

## v1.17.204 — 2026-12-27 — Vermerke wie „[verschlüsselt]“ stehen ab Werk hinter dem Betreff

- **Geändert: Standard der „Indikator-Position“ ist jetzt „Hinten“.** So bleibt der Anfang des Betreffs lesbar, auch in schmalen Listen am Telefon. Das gilt für neue Installationen. Eine bestehende behält ihre Einstellung. Steht sie auf „Vorne“, erscheint daran jetzt „geändert, Standard: Hinten“.
- **Hilfe für Mitarbeiter:** Beim Vermerk „Absender nicht bestätigt“ hieß es fest „vor dem Betreff“. Jetzt steht dort „im Betreff“, das stimmt bei beiden Einstellungen.

**Zu tun:** Nichts. Wer umstellen möchte: Einstellungen → S/MIME → Erweiterte Einstellungen → „Indikator-Position“.

## v1.17.203 — 2026-12-27 — „Sicheres E-Mail-Portal“ statt „Secure Message Portal“ und „Nachrichtenportal“

- **Ein Name für eine Sache:** Die Seite, auf der Empfänger ohne Zertifikat verschlüsselte Nachrichten lesen, hatte in der Oberfläche und der Anleitung drei Namen. Jetzt heißt sie in Überschriften „Sicheres E-Mail-Portal“ und im Text „E-Mail-Portal“, auch im Outlook-Add-in, in der Vorlagenliste und in den Mails an Administratoren.
- **Unverändert:** Adressen, Links, Einstellungen und die Mails an Empfänger bleiben, wie sie sind. Das „Notfall-Webmail“ des Ausfallschutzes ist etwas anderes und behält seinen Namen.

**Zu tun:** Nichts.

## v1.17.202 — 2026-12-27 — Geänderte Einstellungen sind auf jeder Seite markiert

- **„… Einstellungen weichen vom Standard ab“:** Diesen Hinweis gibt es jetzt auf jeder Einstellungsseite, auch bei Signatur, S/MIME, Abwesenheit und Postfächern. Ein Klick führt zum ersten geänderten Feld. An jedem steht, was der Standard ist, auch an Feldern, die immer zu sehen sind. Angaben, die jeder selbst einträgt, etwa Adressen und Namen, zählen nicht als Abweichung.
- **Einstellungen → Signatur ist neu gegliedert:** Aus der langen Karte „Signatur einsetzen“ sind drei geworden: „Signatur einsetzen“, „Interne Mails“ und „Weitere Einstellungen“, jede mit eigenem Speichern-Knopf. „In Gesendete Elemente die Fassung mit Signatur behalten“ und „Letztes Wort bei Antworten“ sind ohne „Erweiterte Einstellungen“ zu sehen. Lehnt das Gateway das Speichern ab, steht der Grund jetzt neben dem Knopf.
- **Entfernt: „Selbsterstellte Desktop-Signaturen entfernen (experimentell)“.** Solche Signaturen tragen kein Merkmal, an dem sie sicher zu erkennen sind. Hatte jemand die Funktion eingeschaltet, bleibt eine in Outlook am PC selbst angelegte Signatur jetzt in der Mail stehen. Die Signatur der Outlook-App auf iPhone und Android entfernt das Gateway weiterhin.
- **Einstellungen → S/MIME:** Unter „Ausgehende Mails signieren, wenn ein Zertifikat vorliegt“ steht jetzt, was dem Schalter vorgeht: das Wort im Betreff, die Wahl im Add-in, Regeln und die Standardwahl des Postfachs.
- **Klarere Bezeichnungen:** Eine Vorlage, die du einem Postfach selbst gibst, heißt überall „Zuweisung am Postfach“ statt „eigene Wahl“. Bei den Variablen steht jetzt „Angaben des Postfachs“ (`user`, `custom_u`) und „Angaben des Bearbeiters“ (`bearbeiter`, `custom_b`). Im eigenen Postfach sind beide dieselbe Person.

**Zu tun:** Nur, wenn „Selbsterstellte Desktop-Signaturen entfernen“ eingeschaltet war: Bitte die Mitarbeiter, ihre eigene Signatur in Outlook am PC zu löschen, sonst steht sie zusätzlich zur Signatur des Gateways in der Mail.

## v1.17.201 — 2026-12-27 — Geänderter Gateway-Name fällt sofort auf

- **Worum es geht:** Das Gateway sucht seine Regeln, Connectors und Verteilerlisten in Exchange unter dem Gateway-Namen. Eine Änderung in den Einstellungen benennt sie dort nicht um. Danach wirkten Änderungen an den Postfächern nicht mehr, und trotzdem stand dort „gespeichert“.
- **Rückfrage:** Auf einer eingerichteten Anlage fragt die Seite vor dem Speichern des Namens nach und nennt die Folgen.
- **Neue dringende Aufgabe „Gateway-Name passt nicht zu den Objekten in Exchange“:** Sie erscheint kurz nach dem Speichern und einmal nach jedem Update. Sie nennt die Regel, die in Exchange wirklich zum Gateway leitet, und den Namen, den du wieder eintragen solltest. Bisher meldeten die Prüfungen nur, es sei noch keine Regel angelegt.
- **Postfächer speichern:** Fehlt die Regel in Exchange, meldet die Seite jetzt einen Fehler. Eine zweite Verteilerliste unter dem neuen Namen entsteht nicht mehr.

**Zu tun:** Nur, wenn die Aufgabe erscheint: Trag unter Einstellungen → Gateway-Name den Namen ein, den sie nennt.

## v1.17.200 — 2026-12-27 — Graph-Modi: Mails mancher Postfächer kamen zum Gateway zurück und warteten

- **Ursache gefunden:** In Graph-only und Graph++ gibt das Gateway Mails mit einer eigenen Kopfzeile an Exchange zurück, damit die Transportregel sie nicht noch einmal umleitet. Exchange verwirft diese Kopfzeile, wenn das Postfach sie noch nicht kennt. Die Mail kam dann zum Gateway zurück und wartete in der Warteschlange mit dem Grund „von Exchange zurückgekommen“. Bei einem betroffenen Postfach passierte das mit jeder Mail.
- **Behoben:** Vor der ersten Mail eines Postfachs macht das Gateway die Kopfzeile dort bekannt. Dafür legt es kurz einen leeren Entwurf an und löscht ihn endgültig. Kommt trotzdem eine Mail zurück, holt das Gateway das nach und stellt sie einmal erneut zu. Erst wenn auch das nicht hilft, wartet sie.
- **Zustellen aus der Warteschlange:** Wer eine zurückgekommene Mail innerhalb von zwei Minuten freigab, sah „zugestellt“, sie ging aber nicht hinaus. Jetzt wird sie wirklich gesendet.
- **Tagesbericht:** Eine neue Zeile zählt, wie viele zurückgekommene Mails danach zugestellt wurden.

**Zu tun:** Nur in Graph-only und Graph++: Liegen in der Warteschlange noch Mails mit dem Grund „von Exchange zurückgekommen“, stelle sie dort zu. Sie gehen jetzt hinaus.

## v1.17.199 — 2026-12-27 — Stand der Outlook-Add-ins, wenn Microsoft die Abfrage verweigert

- **Hintergrund:** Seit dem 26.12.2026 beantwortet Exchange Online die Frage, welche Fassung der Add-ins im Admin Center liegt, für Apps mit „403 Forbidden“. Mit der Anmeldung eines Administrators geht sie weiter. Die Add-ins selbst sind nicht betroffen.
- **Einrichtung → Outlook-Add-ins:** Die Tabelle zeigte dann bei allen „unbekannt“ und eine technische Fehlermeldung. Jetzt gilt der zuletzt gelesene Stand mit seinem Datum, und darunter steht, warum er nicht neuer ist und wie du ihn liest: „Aktualisieren“ oder „Hochladen“ klicken und anmelden. Hochgeladen wird nur, was fehlt.
- **Aufgabe „Add-in aktualisieren“:** Hast du es von Hand im Admin Center getan, merkt das Gateway es zurzeit erst, wenn ein Postfach die neue Fassung meldet. Die Aufgabe sagt das und nennt den schnelleren Weg.

**Zu tun:** Nichts.

## v1.17.198 — 2026-12-27 — Nicht mehr gebrauchten Eingangs-Connector entfernen

- **Neue Aufgabe in den Modi Graph-only und Graph++:** Wer von SMTP Port 25 umgestellt hat, hat in Exchange noch den Eingangs-Connector „<Gateway-Name> - Inbound“. Er wird dort nicht mehr gebraucht, nimmt aber weiter Post von jedem an, der das TLS-Zertifikat des Gateways samt Schlüssel hat. Das Gateway prüft jetzt, ob es ihn noch gibt, und bietet „Connector entfernen“ an.
- **Der Knopf erscheint nur, wenn nichts mehr darüber läuft:** Vorher liest das Gateway in Exchange nach, ob in den letzten 7 Tagen Post über den Connector kam. Kam welche oder lässt es sich nicht klären, steht dort eine Warnung mit dem Grund. Auch der Rückfall auf SMTP und Postfächer im lokalen Exchange verhindern das Entfernen.
- **Zurück zu SMTP Port 25:** Einen Connector, den das Gateway entfernt hat, legt es beim Umstellen wieder an. Fehlt er aus einem anderen Grund, erscheint eine dringende Aufgabe.

**Zu tun:** Nur, wenn die Aufgabe „Nicht mehr gebrauchten Eingangs-Connector entfernen“ oben rechts erscheint: Einrichtung → EXO Outbound Connector + Transport Rule → „Connector entfernen“.

## v1.17.197 — 2026-12-27 — Gescheiterte Entschlüsselung auch bei EC-Zertifikaten erkennen

- **Entschlüsselung bei Zertifikaten mit EC-Schlüssel (z. B. CASTLE):** Scheiterte sie, hieß es immer, die Mail sei „an ein fremdes Zertifikat verschlüsselt“, auch wenn es das eigene war und nur der Schlüssel im Gateway nicht dazu passte. Der Fehler stand dadurch nicht unter „Entschlüsselung fehlgeschlagen“ und nicht im Tagesbericht. Jetzt nennt das Gateway die richtige Ursache. Geprüft wurde bisher nur die Empfängerangabe von RSA-Zertifikaten. Zugestellt wurden diese Mails immer, unverändert verschlüsselt, und das Entschlüsseln mit passendem Schlüssel war nicht betroffen.

**Zu tun:** Nichts.

## v1.17.196 — 2026-12-27 — Gesendete Elemente: signierte Kopie wird sicher erkannt

- **Digital signierte Mails in „Gesendete Elemente“:** Ob ein Element das Original aus Outlook oder die signierte Kopie des Versands ist, sagt Exchange über die Nachrichtenklasse. Graph nennt diese Angabe in der Antwort anders als in der Anfrage, dadurch blieb die Kopie unerkannt. Lag sie zuerst da, wäre sie statt des Originals geändert worden, und ihre digitale Signatur wäre ungültig. Betroffen ist nur die Einstellung „In Gesendete Elemente die Fassung mit Signatur behalten“ in den Graph-Modi.

**Zu tun:** Nichts.

## v1.17.195 — 2026-12-27 — Texte für Mitarbeiter überarbeitet, Zustimmung selbst widerrufen

- **Zustimmung widerrufen (neu):** Mitarbeiter sehen auf ihrer Seite („Meine Abwesenheit & Signatur“), wozu sie oder die IT beim Signaturzertifikat zugestimmt haben, und können es dort widerrufen. Danach wird nicht mehr von selbst verlängert und nicht mehr von selbst gefragt, und die Verwaltung bekommt eine Mail. Willst du trotzdem für das Postfach einwilligen, fragt die S/MIME-Seite nach und nennt den Widerruf.
- **Zustimmen mit einem Klick:** Die Seite zum Zustimmen hat keine Haken mehr. Sie nennt die zwei Punkte, für die der Knopf „Zustimmen“ gilt. Neu genannt wird, dass die Mails der Zertifizierungsstelle in einer Abschlussmail gesammelt werden, wenn das eingeschaltet ist, und dass die Zustimmung auch nach einem Wechsel der Zertifizierungsstelle gilt. Bestehende Zustimmungen gelten weiter.
- **Mails an Mitarbeiter:** Neue, kürzere Texte zu Zertifikaten, Zustimmung und verschlüsselten Nachrichten. Alle haben dieselbe Fußzeile mit Firmenname, Kontakt zur IT und dem Weg zur Hilfe. Mails an externe Empfänger behalten ihre eigene Fußzeile ohne diese Angaben.
- **Angehaltene Mails:** Hält das Gateway eine Mail an, heißt die Meldung „Nicht zugestellt: …“ und nennt Grund und nächsten Schritt. „Nicht angekommen: …“ steht nur noch da, wenn der Mailserver des Empfängers abgelehnt hat.
- **Zertifikat selbst erneuern:** Die Erinnerung enthält die Anleitung Schritt für Schritt, dieselbe steht in der Hilfe. Bestellt das Gateway selbst, sagt die Mail nur, dass die IT die Verlängerung startet.
- **Einheitliche Wörter:** Überall „verschlüsselt“ statt „geschützt“. Der Reiter heißt „Verschlüsseln & Signieren“, die Antwort-Signatur „Signatur ab der zweiten Mail“.
- **Schalter und Knöpfe:** „Alle meine Mails verschlüsseln“ fehlt, solange es nicht wählbar ist. „Gespeichert“ steht nur am zuletzt benutzten Schalter und nennt den Zustand. „Speichern“ bei der Abwesenheit ist grau, solange nichts geändert ist.
- **Outlook, Bereich „Info“:** Eine Zeile sagt, ob das Add-in aktuell ist. Die Fassungen stehen zugeklappt unter „Angaben für die IT“.

**Zu tun:** Nichts. Hast du Nachrichtentexte angepasst, bleiben deine Fassungen. Die neuen kannst du dort mit „Mitgelieferten Text laden“ ansehen und übernehmen: Signaturen → Nachrichten an Postfachinhaber und externe Empfänger.

## v1.17.194 — 2026-12-27 — S/MIME: Bestellungen kommen auch ohne offene Seite zügig voran

- **Certum und andere Bestellungen über den Hub:** In der ersten Stunde nach der Bestellung fragt das Gateway den Stand jetzt selbst engmaschig ab (sofort, nach 5, 10, 20 und 30 Sekunden, dann jede Minute), bestätigt mit der Einwilligung des Postfachinhabers und spielt das Zertifikat ein. Bisher ging das nur so schnell, solange die S/MIME-Seite offen war, sonst alle 15 Minuten. Das gilt auch für Sammelbestellungen, automatische Bestellungen und Verlängerungen.
- **Sammelbestellungen:** Abgefragt wird nacheinander, höchstens 30-mal in der Minute. Bei 100 offenen Bestellungen ist jede etwa alle drei bis vier Minuten dran.
- **S/MIME-Seite:** Sie zeigt den Stand nur noch an und löst die Bestätigung nicht mehr selbst aus.
- **Mails der Zertifizierungsstelle:** Die Mail mit dem Bestätigungslink wird gleich nach der Bestätigung verschoben (bei eingeschalteter Erfolgsmail).

**Zu tun:** Nichts.

## v1.17.193 — 2026-12-27 — S/MIME: Ankündigung der Verlängerung und Bitte um Zustimmung in einer Mail

- **Eine Mail statt zwei (CASTLE und Hub):** Fehlt die Zustimmung des Postfachinhabers, enthält die Ankündigung der Verlängerung gleich den Link zum Zustimmen oder Ablehnen. Bisher kam 14 Tage später eine zweite Mail. Der Link gilt bis zum Bestelltag, mindestens 14 Tage (bisher 7), und das Datum steht in der Mail. Kommt keine Antwort, fragt das Gateway erst nach Ablauf des Links erneut.
- **Bestellt wird am Bestelltag:** Stimmt der Postfachinhaber früher zu, geht vom laufenden Zertifikat keine Restlaufzeit verloren.
- **DigiCert mit eigenem Konto:** Hier braucht es keine Zustimmung. Die Ankündigung mit dem Link zum Abschalten geht jetzt nur an die Verwaltung.
- **Entfallene Nachricht:** „Zertifikat: Verlängerung angekündigt“ gibt es unter den Nachrichtentexten nicht mehr. An ihre Stelle tritt „Zertifikat: Zustimmung erbeten“.
- **Versand gescheitert:** Kam die Bitte um Zustimmung nicht hinaus, galt sie trotzdem als offen und blockierte die nächste. Das ist behoben.

**Zu tun:** Nichts. Hast du den Text „Zertifikat: Zustimmung erbeten“ angepasst, übernimm bei Gelegenheit die neuen Platzhalter für Ablauf, Bestelltag und Gültigkeit des Links. Deine Fassung nennt sonst noch 7 Tage und sagt nichts von der Verlängerung.

## v1.17.192 — 2026-12-27 — S/MIME: Mails der Zertifizierungsstelle bleiben nicht mehr im Posteingang liegen

- **Sofort verschoben:** Nach der Bestätigung einer Bestellung verschiebt das Gateway die Mails der Zertifizierungsstelle innerhalb von etwa zwei Minuten nach „Gelöschte Elemente“. Bisher lagen sie bis zur Erfolgsmail im Posteingang.
- **Vollständige Erfolgsmail:** Sie wartet bei Certum jetzt auch auf „Certificate has been created“ und enthält damit alle Originale. Fehlt eine Mail, geht sie nach 30 Minuten mit den vorhandenen hinaus.
- **Versand gescheitert:** Das Gateway versucht die Erfolgsmail bis 24 Stunden nach der Bestätigung immer wieder. Die Originale liegen solange lesbar in „Gelöschte Elemente“.
- **Nicht angehängte Originale:** Eine Mail, die zu groß für den Anhang oder nicht lesbar war, wurde bisher trotzdem entfernt. Jetzt bleibt sie im Posteingang.
- Das alles gilt nur, wenn „Mails der Zertifizierungsstelle durch eine Erfolgsmail ersetzen“ eingeschaltet ist.

**Zu tun:** Nichts.

## v1.17.191 — 2026-12-27 — Gesendete Elemente: digital signierte Mails lassen sich erneut senden

- **„In Gesendete Elemente die Fassung mit Signatur behalten“, Mail digital signiert:** Dort bleibt jetzt das Original aus Outlook, ergänzt um Signatur, Banner und Disclaimer. Das Siegel der digitalen Signatur hat nur noch die Mail beim Empfänger. Bisher blieb die digital signierte Kopie. Das klassische Outlook übernahm daraus beim erneuten Senden „digital signieren“ und brach mit „Invalid Certificate“ ab, weil das Zertifikat auf dem Gateway liegt. Schon abgelegte Mails ändern sich nicht.
- **Logos in „Gesendete Elemente“:** Ergänzt das Gateway das Original, steckt ein Logo aus der Vorlage jetzt im Text. Bisher verwies der Text auf ein Bild, das im Original fehlte.
- **Aus der Warteschlange freigegebene Mails:** Ein Betreff mit Umlauten stand danach in „Gesendete Elemente“ in kodierter Form. Das ist behoben.

**Zu tun:** Nichts.

## v1.17.190 — 2026-12-27 — S/MIME: Nach einer Ablehnung wird nicht jeden Tag neu gefragt

- **Zustimmung abgelehnt:** Lehnte ein Postfachinhaber die Zustimmung zu seinem Zertifikat ab, schickte das Gateway ihm bei „Automatisch erneuern“ jeden Tag eine neue Anfrage, auch nach dem Ablauf. Jetzt wird die Ablehnung gespeichert, und das Gateway fragt für dieses Zertifikat nicht mehr von selbst.
- **Nachricht an die Verwaltung (neu):** Lehnt ein Postfachinhaber ab, bekommen die Empfänger der Benachrichtigungen einmal eine Mail. Sie folgt dem Schalter für Meldungen zu S/MIME-Zertifikaten.
- **S/MIME-Seite:** Beim Postfach steht unter „Einwilligung“, dass und wann abgelehnt wurde. Mit „Erneut anfragen“ fragst du noch einmal. Mit dem nächsten Zertifikat fragt das Gateway wieder selbst.
- **Sammelbestellung:** Postfächer, deren Inhaber abgelehnt hat, werden mit Grund übersprungen.
- **Kein Einwilligen aus Versehen:** Die Automatik beim Aktivieren und die Sammelbestellung willigen nach einer Ablehnung nicht mehr für den Postfachinhaber ein. „Als Administrator einwilligen“ beim einzelnen Postfach nennt die Ablehnung in der Rückfrage; bestätigst du trotzdem, steht das im Protokoll.

**Zu tun:** Nichts.

## v1.17.189 — 2026-12-27 — Nachrichtentexte: mitgelieferten Text ansehen, bevor er gilt

- **Signaturen → Nachrichten an Postfachinhaber und externe Empfänger, „Mitgelieferten Text laden“ (neu):** Der Knopf holt den mitgelieferten Text in den Editor, ohne ihn zu speichern. Mit „Speichern“ übernimmst du ihn, mit „Verwerfen“ kommt zurück, was vorher dastand. Er ersetzt „Standard wiederherstellen“, das sofort galt.
- **Auswahlliste:** Bei Nachrichten mit eigenem Text steht jetzt „(angepasst)“, und „mitgelieferter Text neu“, wenn er seither überarbeitet wurde.
- **„Eigene Fassung behalten“ (neu):** Wurde der mitgelieferte Text überarbeitet und du bleibst bei deinem, erledigt dieser Knopf den Hinweis und die Aufgabe dazu.
- **Betreff einer Nachricht:** Nach einer Änderung nur am Betreff blieb „Speichern“ gesperrt. Das ist behoben.

**Zu tun:** Nichts.

## v1.17.188 — 2026-12-26 — Vorhandene Disclaimer, Banner und Signaturen sicherer erkennen

- **Disclaimer und Banner doppelt:** Outlook bricht lange Absätze im HTML-Quelltext um. Das Gateway hielt die Stücke für eigene Zeilen, erkannte einen vorhandenen Disclaimer oder Banner nicht mehr und hängte ihn noch einmal an. Jetzt zählt nur, was als Zeile zu sehen ist. Derselbe Vergleich erkennt, ob eine interne oder externe Signatur in der Mail steht.

**Zu tun:** Nichts.

## v1.17.187 — 2026-12-26 — Neustart des Hosts: Rückmeldung am Knopf, Verbindungsanzeige ohne Verzug

- **Einstellungen → Betrieb, „Host neu starten“:** Der Verlauf des Neustarts steht jetzt direkt über dem Hinweis mit dem Knopf. Bisher stand er unter allen Hinweisen und war oft nicht zu sehen.
- **Anzeige „online“ in der Kopfzeile:** Antwortet das Gateway gar nicht, etwa während der Host neu startet, steht dort nach spätestens 40 Sekunden „keine Verbindung“. Bisher konnte „online“ minutenlang stehen bleiben.
- **„Letztes Update“:** Wurde das Abbild auf dem Host selbst gebaut, nennt die Zeile den tatsächlichen Grund. Bisher stand dort auch bei Netzfehlern, das fertige Abbild habe es noch nicht gegeben.

**Zu tun:** Nichts.

## v1.17.186 — 2026-12-26 — Update: fertiges Abbild auch auf Hosts ohne curl

- **Update auf Hosts ohne `curl`:** Der Update-Dienst lädt das fertige Abbild jetzt auch, wenn auf dem Host kein `curl` installiert ist. Bisher baute er das Abbild dort selbst, was je nach Host deutlich länger dauert. Im Kanal Beta holte er außerdem den neuesten Stand statt des zuletzt geprüften. Die Signatur wird wie bisher vor der Verwendung geprüft.

**Zu tun:** Nichts.

## v1.17.185 — 2026-12-26 — S/MIME: Nicht mehr genutzte Postfächer entfernen

- **S/MIME, Knopf „Entfernen“ (neu):** Liegt von einem Postfach noch ein Zertifikat vor, obwohl S/MIME dafür ausgeschaltet ist, steht in der Zeile „S/MIME ist aus“. „Entfernen“ löscht alles, was davon noch da ist: Zertifikate samt Schlüssel, Bezugsweg und Einwilligung. Solche Zeilen stehen jetzt am Ende der Liste.
- **Zertifikat löschen:** Beim Löschen eines einzelnen Zertifikats blieben die Zertifikatskette und bei Azure Key Vault die Sicherungskopie des Schlüssels auf der Platte liegen. Jetzt wird beides mit gelöscht.

**Zu tun:** Nichts.

## v1.17.184 — 2026-12-26 — Mails und Seite zur Zustimmung sagen, was wirklich geschieht

- **Bitte um Zustimmung (Mail und Seite):** Der Text ist sachlicher und nennt die Zertifizierungsstelle beim Namen. Er beschreibt den Ablauf passend zum Bezugsweg: Bei CASTLE beantwortet der Mailserver eine Mail, bei Anbietern mit Bestätigungsmail öffnet er den Link darin. Bei Testzertifikaten steht das dabei. Der Betreff lautet jetzt „Zustimmung erforderlich: Signaturzertifikat für …“.
- **Verlängerung angekündigt:** Die Mail sagt jetzt, dass der Postfachinhaber noch um Zustimmung gebeten wird. Bisher stand dort „Du musst nichts tun“.
- **Weitere Mails zum Zertifikat:** Sie behaupten nicht mehr, der Postfachinhaber habe zugestimmt, wenn der Administrator eingewilligt hat. „Gleich bekommst du eine Mail“ geht nur noch hinaus, wenn der Anbieter eine schickt.

**Zu tun:** Hast du die Texte dieser Mails selbst angepasst, bleiben sie unverändert. Eine Aufgabe weist dich auf die neue mitgelieferte Fassung hin. Nennt eure eigene Anleitung den alten Betreff „Dein Ja wird gebraucht“, passe sie an. Sonst nichts.

## v1.17.183 — 2026-12-26 — S/MIME: Zustimmung nur anfragen, wenn danach bestellt werden kann

- **Mails an Postfachinhaber:** Kennt das Gateway den Namen der Zertifizierungsstelle gerade nicht, steht in den Mails und auf der Seite zum Zustimmen „unserer Zertifizierungsstelle“. Bisher erschien dort eine interne Kennung.
- **S/MIME, „Beim Postfachinhaber anfragen“:** Ist das Postfach nicht für S/MIME aktiviert oder kann der Bezugsweg nicht bestellen, geht keine Mail hinaus, und die Seite sagt, warum. Das betraf vor allem Postfächer, von denen nur noch ein altes Zertifikat vorhanden ist. Auch eine schon verschickte Anfrage löst für solche Postfächer keine Bestellung mehr aus.
- **Protokoll:** Zu jeder Einwilligungsanfrage steht jetzt da, wer sie ausgelöst hat und für welchen Bezugsweg.

**Zu tun:** Nichts.

## v1.17.182 — 2026-12-26 — S/MIME: Bestelltag für „Automatisch erneuern“ einstellbar

- **Einstellungen → S/MIME, Feld „Automatisch erneuern: bestellen (Tage vor Ablauf)“ (neu):** Vorgabe 14. Angekündigt wird 14 Tage vor der Bestellung, bisher war das 30 Tage vor dem Ablauf. Schon verschickte Ankündigungen behalten ihr Datum.
- **Spät eingeschaltet:** Schaltest du „Automatisch erneuern“ erst nach dem Bestelltag ein, bestellt das Gateway sofort. Fehlt die Einwilligung, fragt es sofort beim Postfachinhaber an und bestellt, sobald sie vorliegt. Bisher wartete es bis zur nächsten festen Stufe, manchmal bis einen Tag vor dem Ablauf.
- **Gescheiterte Bestellungen** wiederholt das Gateway wöchentlich, in den letzten drei Tagen täglich.
- **S/MIME → Bezug und Erneuerung:** Unter „Automatisch erneuern“ stehen der Tag der Ankündigung und der Tag der Bestellung, dazu, was ohne Einwilligung geschieht. Bisher stand dort als „Nächste Erneuerung“ der Tag der Ankündigung.

**Zu tun:** Nichts. Postfächer mit „Automatisch erneuern“, deren Zertifikat in weniger als 14 Tagen abläuft und noch nicht bestellt ist, bestellt das Gateway beim nächsten Tageslauf.

## v1.17.181 — 2026-12-26 — „Signaturzertifikat“ in Mails und Seiten für Mitarbeiter

- **Mails und Seiten für Mitarbeiter:** Statt „digitale Unterschrift“ heißt es jetzt „Signaturzertifikat“, und die Mails werden „digital signiert“. Jede Mail dazu erklärt in einem Satz, was das ist und dass es nichts mit der Signatur unter der Mail zu tun hat. Dieselben Wörter stehen auf der Hilfeseite, in „Meine Abwesenheit & Signatur“, in den S/MIME-Optionen in Outlook und auf den Seiten zum Zustimmen, Hochladen und Abschalten.

**Zu tun:** Hast du die Texte dieser Mails selbst angepasst, bleiben sie unverändert. Eine Aufgabe weist dich auf die neue mitgelieferte Fassung hin. Nennt eure eigene Anleitung die alten Betreffzeilen, passe sie an. Sonst nichts.

## v1.17.180 — 2026-12-26 — Geänderte erweiterte Einstellungen sind markiert

- **Erweiterte Einstellungen:** Neben dem Schalter steht jetzt „3 Einstellungen weichen vom Standard ab“ statt „3 abweichend“. Ein Klick darauf blendet sie ein. An jedem geänderten Feld steht, was der Standard wäre. Das Postfach für Benachrichtigungen und die übliche Adresse des Hubs zählen nicht mehr mit, beides ist keine Abweichung.

**Zu tun:** Nichts.

## v1.17.179 — 2026-12-26 — Klarere Rückfrage beim Anerkennen einer Zertifizierungsstelle

- **S/MIME, wartende Zertifikate:** Die Rückfragen beim Freigeben sprechen von „dieser Zertifizierungsstelle“ statt von „derselben Stelle“.

**Zu tun:** Nichts.

## v1.17.178 — 2026-12-26 — Host aus der Oberfläche neu starten

- **Einstellungen → Betrieb, Knopf „Host neu starten“ (neu):** Er erscheint im Hinweis „Neustart des Hosts nötig“. Das Gateway fragt vorher nach, wartet, bis der Rechner wieder da ist, und sagt, ob der Neustart gelungen ist. Während eines Updates oder Backups ist der Neustart gesperrt. Wer ihn ausgelöst hat, steht im Änderungsprotokoll.
- **Hinweise zum Betriebssystem:** „Neustart nötig“ sagt jetzt, dass die Updates schon installiert sind und erst nach dem Neustart wirken, welche Pakete betroffen sind und seit wann der Neustart aussteht. Bei ausgeschalteten Sicherheitsupdates und voller Platte steht dabei, was zu tun ist.

**Zu tun:** Aktualisierst du über die Oberfläche, nichts. Hast du den neuen Stand von Hand geholt, führe auf dem Host im Installationsverzeichnis einmal `sudo bash install-update-watcher.sh` aus. Eine Aufgabe erinnert dich daran.

## v1.17.177 — 2026-12-25 — Mails und Seiten für Mitarbeiter am Telefon, zweiter Teil

- **Mails an Mitarbeiter:** Der Knopf ist am Telefon groß genug und bleibt ein Stück, bisher zerfiel er auf schmalen Anzeigen in zwei Teile. Die Adresse darunter lässt sich antippen und macht die Mail nicht mehr breiter als die Anzeige. Zwischen den Absätzen ist Abstand, kleine graue Hinweise sind lesbar. Dieselben Knöpfe trägt jetzt auch die Mail zum erneuerten TLS-Zertifikat.
- **Hinweis zur Echtheit in der Fußzeile:** Er nennt zuerst den Anruf bei der IT. „Meine Abwesenheit & Signatur“ ist am Telefon nicht überall zu finden, deshalb steht dort jetzt „am Computer“.
- **Meine Abwesenheit & Signatur:** Auf schmalen Anzeigen bleiben „Speichern“ und „Noch nicht gespeichert“ am unteren Rand in Sicht. Reiter, Kästchen und „Hilfe“ sind am Telefon leichter zu treffen.
- **Zustimmungsseite:** „Ablehnen“ fragt auf der Seite selbst nach statt in einem Browserfenster, das manche Mail-Apps unterdrücken können. Auf der Seite zum Abschalten der Verlängerung ist der Knopf nicht mehr als empfohlener Schritt hervorgehoben.

**Zu tun:** Hast du den Text der Mails „Bestätigung angekündigt“, „Zustimmung erbeten“ oder zur Ankündigung der Verlängerung selbst angepasst, bleibt er unverändert. Eine Aufgabe weist dich auf die neue mitgelieferte Fassung hin; geändert ist nur die Schriftgröße des letzten Satzes. Sonst nichts.

## v1.17.176 — 2026-12-25 — IT-Kontakt in Mails an Mitarbeiter, Vermerk „Absender nicht bestätigt“

- **Einstellungen → IT-Kontakt für Mitarbeiter (neu):** Trag ein, wie deine Mitarbeiter euch erreichen, etwa „Helpdesk, Durchwahl 100“. Der Kontakt steht dann unten in den Mails des Gateways an sie. Dort hieß es bisher nur „ruf deine IT an“. Externe Empfänger sehen ihn nicht. Leer bleibt alles wie bisher.
- **Betreff-Vermerk:** Lässt sich die S/MIME-Signatur einer eingehenden Mail nicht bestätigen, steht im Betreff jetzt „[Absender nicht bestätigt]“ statt „[Signatur nicht bestätigt]“. „Signatur“ lasen viele als den Text unter der Mail. Protokoll und Tagesbericht nennen weiter die Signatur als Grund. Einen eigenen Text unter *Einstellungen → S/MIME* behält das Gateway.

**Zu tun:** Hast du in Exchange oder Outlook eine Regel auf den Betreff „Signatur nicht bestätigt“, stell sie auf den neuen Vermerk um. Sonst nichts.

## v1.17.175 — 2026-12-25 — Rückfrage, bevor alle Mails verschlüsselt werden

- **S/MIME-Optionen in Outlook und „Meine Abwesenheit & Signatur“:** Wer „Alle meine Mails verschlüsseln“ einschaltet, wird erst gefragt und liest dabei, was das für die Empfänger heißt. Bisher galt der Schalter mit dem ersten Klick, auch bei einem Versehen. Ausschalten geht weiter ohne Rückfrage.

**Zu tun:** Nichts.

## v1.17.174 — 2026-12-25 — Klarere Meldungen beim SMTP-Relay und in den Aufgaben

- **SMTP-Relay:** Ist am Gerät keine vollständige Absenderadresse eingetragen, sagt das die Ablehnung. Bisher stand dort „Absenderdomäne (leer) gehört nicht zu diesem Tenant“.
- **Aufgaben und Abnahme:** Drei Hinweise nannten Schalter und Knöpfe noch mit ihrem früheren Namen.

**Zu tun:** Nichts.

## v1.17.173 — 2026-12-25 — Mails und Seiten für Mitarbeiter am Telefon

- **Portal-Mail:** Der Knopf „Nachricht öffnen“ reagiert auf der ganzen Fläche, bisher nur auf der Schrift.
- **Portal:** Ist eine einzelne Datei größer als 3 MB, sagt die Seite das und nennt den Ausweg. Bisher riet sie, die Datei auf mehrere Antworten zu verteilen.
- **Meine Abwesenheit & Signatur, Zustimmungsseite:** Am Telefon sind Schrift, Felder und Knöpfe größer. „Ablehnen“ fragt nach. Die Fußzeile der Mails ist lesbar.

**Zu tun:** Nichts.

## v1.17.172 — 2026-12-25 — Lernmodus des SMTP-Relays nimmt nur Geräte mit zulässigen Mails auf

- **SMTP-Relay, Lernmodus:** Ein Gerät, dessen Mail abgelehnt wurde, etwa weil sie nach außen ging, stand danach trotzdem in der Geräteliste und durfte intern senden. Eingetragen wird jetzt nur, wessen Mail zulässig war. Ob früher ein falsches Gerät hineinkam, zeigt die Geräteliste unter *SMTP-Relay*.
- **Einrichtung:** Klarere Beschriftungen und Meldungen. Der Assistent sagt, dass die Rolle „Globaler Administrator“ gerade aktiv sein muss, und nach dem Einrichten von Exchange, dass Post erst mit den ersten aktivierten Postfächern durchs Gateway läuft.

**Zu tun:** Nichts.

## v1.17.171 — 2026-12-25 — Nachrichtenportal am Telefon, ehrlichere Zustände in der Verwaltung

- **Portal:** Schrift, Eingabefelder und Knöpfe sind am Telefon groß genug. Passen die Anhänge einer Antwort nicht unter die Grenze von 3 MB, verkleinert die Seite Fotos und sagt es vor dem Senden; bisher scheiterte daran schon ein einzelnes Handyfoto. Andere Dateien bleiben unverändert. Die Grenze steht vor dem Hochladen da. Die Seite sagt, wo heruntergeladene Dateien liegen und bis wann die Nachricht abrufbar ist.
- **Portal:** Einzelne Dateien lassen sich vor dem Senden wieder entfernen. Die Seite sagt, dass der Absender sieht, wann die Nachricht geöffnet wurde.
- **Mail mit dem Zugangscode:** Sie erklärt den Weg zurück zur Seite und warnt davor, den Code weiterzugeben.
- **Zustimmung zur Verlängerung:** Die Bestätigungsseite nennt wieder die Ausgabestelle, deren Mail als Nächstes kommt; der Name fehlte.
- **Abmelden im Signatur-Bereich von Outlook:** Es beendet die Sitzung jetzt auch auf dem Server, und der Link verschwindet, wenn niemand angemeldet ist. Zwei Anmeldungen in derselben Sekunde teilten sich eine Sitzung, das Abmelden der einen beendete auch die andere; jede Anmeldung ist nun eine eigene Sitzung.
- **Meine Abwesenheit und Geschützte Mails:** Die Vorschau nennt keinen unmöglichen Zeitraum mehr. Der Bereich erklärt, wie man ohne Knopf verschlüsselt, etwa am Handy.
- **Postfächer → Aktualisieren:** Die Liste zeigt sofort das Ergebnis des eben gelaufenen Prüflaufs. Bisher konnte bis zu 30 Sekunden lang der vorige Stand dastehen, etwa „S/MIME ohne Zertifikat“ direkt nach dem Import.
- **S/MIME-Übersicht:** Lautet das Zertifikat auf eine andere Adresse oder gilt es erst später, steht das jetzt rot in der zugeklappten Zeile. Bisher stand dort grün „gültig bis“.
- **Einrichtung:** Beim Wechsel auf „Graph-only“ oder „Nur Add-in“ warnt der Assistent, wenn Postfächer S/MIME nutzen; diese Betriebsarten können es nicht. Eine Eingabe, die keine Client-ID ist, wird abgelehnt.
- **Wartungsmodus:** Liegen nach dem Ausschalten noch Mails in der Warteschlange, erinnert ein Band auf jeder Seite daran. Von selbst gehen sie nicht hinaus.
- **Speichern-Knöpfe:** Scheitert das Speichern, bleibt der Grund stehen, auch wenn der Knopf innerhalb des bearbeiteten Bereichs liegt.

**Zu tun:** Nichts.

## v1.17.170 — 2026-12-25 — Abmelden beendet die Sitzung auch auf dem Server

- **Abmelden:** Die Sitzung gilt danach nirgends mehr, auch nicht in einem zweiten Fenster. Bisher löschte das Abmelden sie nur im Browser; eine vorher kopierte Sitzung galt bis zu acht Stunden weiter. Andere Geräte bleiben angemeldet.
- **Meine Abwesenheit:** Ein geplanter Urlaub, den eine Krankmeldung verdrängt hat, wird jetzt auf jedem Gerät wieder angeboten, nicht nur in dem Browser, in dem er eingetragen wurde. Die Vorschau nennt den Zeitraum, und ein vergangener fällt schon vor dem Speichern auf.
- **Outlook:** Die Meldung „Signatur eingefügt“ bleibt immer gleich lang stehen und verschwindet, sobald du eine andere Vorlage ansiehst.
- **Texte:** Fußzeile der Mitarbeiter-Mails, Hilfe, Upload-Seite, Nachrichtenportal und die Meldung zu einem Empfänger ohne Zertifikat.
- **Einrichtung:** Die Schritte sagen klarer, was geschieht: Die Transportregel leitet nur die Post der aktivierten Postfächer über das Gateway, die Add-ins sind freiwillig, und die Test-Mail trägt erst eine Signatur, wenn das Postfach aktiviert ist. „Notbetrieb“ heißt überall „EXO-Ausfallschutz“.

**Zu tun:** Nichts.

## v1.17.169 — 2026-12-25 — Keine doppelte Signatur nach Empfängerwechsel, „Abbrechen“ trennt den Hub nicht mehr

- **Einstellungen → Lizenz & Konto:** „Anbindung entfernen“ fragte in einem zweiten Fenster nach dem Konto, und „Abbrechen“ trennte dort das Gateway vom Hub. Jetzt gibt es zwei Knöpfe, „Anbindung entfernen“ und „Konto beim Hub schließen“, mit je einer Rückfrage. „Abbrechen“ ändert nichts. Wie du ein getrenntes Gateway selbst wieder verbindest, steht in `docs/betrieb.md`.
- **Einrichtung:** Die Seite sagte an einer Stelle, der Haken „Im Namen Ihrer Organisation zustimmen“ sei zu setzen, an anderer, er sei unnötig. Er ist unnötig. Die nötige Rolle steht jetzt da: Globaler Administrator.
- **Aufgaben** nennen die Wege so, wie sie in der Oberfläche heißen. Das betrifft die Zertifikatsprüfung bei Zielservern, den Entra-Login und den EXO-Ausfallschutz.
- **Benachrichtigungen:** Beim Haken für S/MIME-Zertifikate steht jetzt, dass ohne ihn auch Mails zu Ablauf und gescheiterter Verlängerung ausbleiben.
- **Doppelte Signatur behoben:** Wechselte man in Outlook den Empfänger von intern auf extern, konnte die Signatur für externe Empfänger zweimal unter der Mail stehen. Das Gateway erkennt jetzt auch eine Signatur, deren Kennung Outlook verworfen hat, und ersetzt sie.
- **S/MIME-Zertifikate:** Gilt ein importiertes Zertifikat erst später, fragt die Seite nach, und das bisherige bleibt so lange der Standard. Mit einem Schlüssel im Key Vault gingen Mails sonst bis dahin ohne Unterschrift hinaus. Lautet ein Zertifikat auf eine andere Adresse, steht das dauerhaft in der Liste. Läuft ein selbst hochgeladenes Zertifikat ohne Nachfolger ab, erscheint eine Aufgabe.
- **Warteschlange:** „Alle zustellen“ gibt nach einer Wartung alle Mails auf einmal frei.
- **Postfächer:** Scheitert der Abgleich mit Exchange, bleibt das als Aufgabe stehen.
- **Kampagnen** nennen Gruppen, deren Regel eigentlich keinen Banner vorsieht. **Richtlinienergebnis:** „Stand am“ hat eine Uhrzeit.
- **Weitere Texte:** Folgen von „Bei einem Fehler die Mail ohne Signatur zustellen“, der Schutz von Port 25 ohne geladene Adressbereiche und Personendaten im Diagnose-Bundle sind erklärt.

**Zu tun:** Sieh unter *Einstellungen → Lizenz & Konto* nach, ob dein Gateway verbunden ist, falls du dort schon einmal „Anbindung entfernen“ abgebrochen hast.

## v1.17.168 — 2026-12-24 — Mitarbeiter und Externe: Abwesenheit ohne Überraschung, richtige Ablauf-Mail

- **Mail „Deine digitale Unterschrift läuft ab“:** Bei DigiCert und Zertifikaten über den Hub stand darin „Die Verlängerung ist schon unterwegs“. Die Mail geht aber nur hinaus, wenn das Gateway nicht selbst bestellt hat. Jetzt bittet sie den Mitarbeiter, sie an die IT weiterzuleiten. Beim Hochladen von Hand steht der einfache Weg zuerst.
- **Meine Abwesenheit:** Oben steht, was gerade gilt. Wer sich krankmeldet, während ein Urlaub geplant ist, erfährt vorher, dass der Zeitraum entfällt, und kann ihn danach mit einem Klick wieder eintragen. Hat ein anderes Fenster oder Outlook die Abwesenheit geändert, wird nichts still überschrieben.
- **Abmelden** gilt im selben Browser jetzt auch für die Outlook-Bereiche. Bisher blieb „Meine Abwesenheit & Signatur“ dort nach dem Abmelden erreichbar.
- **Gruppen:** Mit einer gelöschten Gruppe verschwindet auch ihre Freigabe der Vorlagenwahl im Self-Service. Bisher galt sie wieder, sobald eine neue Gruppe denselben Namen bekam.
- **Nachrichtenportal:** Der Knopf für einen neuen Code zählt die Wartezeit herunter. Mehrere Dateien lassen sich nacheinander anhängen. Abgelaufene Nachrichten und fehlende Verbindung werden in Worten erklärt.
- **Texte:** Hilfe, Datenschutzseite, Notfall-Anmeldung, Outlook-Bereiche und die Meldung über einen nicht zustellbaren Portal-Link sind verständlicher. Der Betreff einer Portal-Antwort beginnt mit „Antwort von …“.

**Zu tun:** Hast du Mitarbeiter mit Zertifikaten von DigiCert oder über den Hub, sieh unter *S/MIME* nach, ob eines bald abläuft und keine Verlängerung läuft.

## v1.17.167 — 2026-12-24 — Verwaltung: klarere Meldungen, Herkunft von Backups, Vorschau auf einen anderen Tag

- **Richtlinienergebnis:** „Stand am“ zeigt, was ein Postfach an einem anderen Tag bekommt, etwa während einer geplanten Kampagne.
- **Backup wiederherstellen:** Vor dem Einspielen stehen Datum, Version, Tenant und Außenadresse des Backups da. Passt etwas nicht zu dieser Installation, warnt die Seite.
- **Änderungsprotokoll:** Schalter stehen mit ihrem Namen statt mit einem Kürzel da, wartende Mails mit Absender und Empfänger, ausgetretene Postfächer mit ihrer Adresse. Neu festgehalten wird, wenn jemand eine wartende Mail ansieht. Zertifikate nennen, für wen und bis wann sie gelten.
- **Fehlermeldungen:** Testmail und fehlende Skripte sagen in Worten, was los ist. Im Mailprotokoll erklärt eine Mail mit „Fehler“, was das heißt.
- **Postfächer:** Nach einer Massenaktion steht das Ergebnis der Verteilerliste direkt darunter statt am Ende der Seite. Gruppennamen haben höchstens 80 Zeichen, und die Rückfrage beim Umwandeln sagt, dass sofort gespeichert wird.
- **S/MIME:** Beim Import eines abgelaufenen Zertifikats fragt die Seite nach. „Zertifikat bestellen“ sagt, wenn der gewählte Bezugsweg nicht bestellt.
- **Kampagnen** warnen, wenn der Banner noch den Beispieltext der Vorlage trägt. **SMTP-Relay** zeigt, was am Gerät einzutragen ist. Kürzere Aufbewahrungsfristen fragen nach.

**Zu tun:** Nichts.

## v1.17.166 — 2026-12-24 — Mitarbeiter und Externe: verständlichere Mails und Seiten

- **Zustimmung zur digitalen Unterschrift:** Mail und Seite erklären zuerst, was geschieht und warum, dann erst, wofür das Ja gilt. Was das Gateway mit der Zustimmung darf, bleibt unverändert.
- **Meine Signatur:** Der Reiter „Signatur“ ist immer da, auch wenn die IT sie festlegt. Bei geschützten Nachrichten steht oben „Gelesen am …“ und „Beantwortet am …“, der ganze Verlauf unter „Alle Einzelheiten“.
- **Mail „Empfänger abgelehnt“:** Sie sagt in Worten, was los ist, etwa „Diese Adresse gibt es dort nicht.“ Der Fehlercode steht darunter für die IT.
- **Hochladen und Nachrichtenportal:** Weniger Fachwörter. Externe lesen schon vor dem Zugangscode, woran sie den Absender erkennen.
- Jede Mail des Gateways an Mitarbeiter führt unten zur Hilfeseite „Ist diese Mail echt?“.

**Zu tun:** Hast du den Text der Mail „Zustimmung erbeten“ selbst angepasst, bleibt er unverändert. Eine Aufgabe weist dich auf den neuen mitgelieferten Text hin.

## v1.17.165 — 2026-12-24 — Rückantworten auf Portal-Antworten sind immer geschützt

- **Geändert:** Antwortet ein Empfänger im Nachrichtenportal und dein Mitarbeiter schreibt ihm zurück, verschlüsselt das Gateway diese Mail jetzt immer. Bisher tat es das nur mit „Verschlüsseln“ im Add-in oder `#enc` im Betreff, vom Handy ging sie also ungeschützt hinaus. Das gilt auch bei „Allen antworten“, dann für alle Empfänger.
- Das Gateway erkennt solche Rückantworten an einer versiegelten Kennung in der Mail, die es selbst verschickt hat. Der Betreff spielt keine Rolle. Leitet dein Mitarbeiter die Mail an jemand anderen weiter, bleibt es wie bisher.
- Die Mail mit der Antwort aus dem Portal sagt deinem Mitarbeiter, dass er einfach antworten kann. Die Übersicht zählt die geschützten Rückantworten.
- Für Antworten auf andere verschlüsselte Mails ändert sich nichts: Das Add-in schaltet „Verschlüsseln“ vor, ohne Add-in gilt `#enc`.

**Zu tun:** Nichts. Geschützt sind Rückantworten auf Portal-Antworten, die ab dieser Fassung eingehen. Bei älteren gilt weiter „Verschlüsseln“ oder `#enc`.

## v1.17.164 — 2026-12-24 — Mitarbeiter-Seiten sagen früher, was fehlt und was nicht geschützt ist

- **Antworten auf geschützte Nachrichten:** Antwortet ein Empfänger im Nachrichtenportal, steht in der Mail an deinen Mitarbeiter jetzt, dass seine eigene Antwort nur geschützt ist, wenn „Verschlüsseln“ gewählt ist, am Handy mit `#enc` im Betreff. Dasselbe steht auf der Hilfeseite. Ab v1.17.165 schützt das Gateway diese Rückantworten von selbst.
- **Abwesenheit:** Fehlt der Antworttext, sagt es die Seite schon beim Auswählen und nicht erst beim Speichern. Kommt der Text aus Outlook, zeigt die Vorschau ihn. „Immer an“ heißt „Ab sofort, bis ich sie ausschalte“.
- **Abgemeldet:** Wer im anderen Fenster abgemeldet wurde, liest beim Speichern, dass nichts gespeichert ist, und bekommt einen Knopf zum Anmelden.
- **Nachrichtenportal:** Ein Code mit Leerzeichen gilt auch. Vor dem Neuladen fragt die Seite nach, wenn eine Antwort angefangen ist. Bei einem unvollständigen Link steht, was zu tun ist.
- **Mails an Mitarbeiter:** Die Mail zum Ablauf der digitalen Unterschrift erklärt, warum sie auf eine fremde Seite führt, und was zu tun ist, wenn sie verdächtig wirkt.

**Zu tun:** Hast du den Text der Portal-Benachrichtigung an Externe selbst angepasst, bleibt er unverändert. Eine Aufgabe weist dich auf den neuen mitgelieferten Text hin.

## v1.17.163 — 2026-12-24 — Umbenannte Gruppen behalten Regel und Kampagne

- **Postfächer → Gruppen und Regeln:** Benanntest du eine Gruppe um und speichertest nur die Gruppen, verloren ihre Gruppen-Regel, ihre Kampagnen, die Zeitfenster des Ausfallschutzes und die Freigabe zur Selbstbedienung die Zuordnung. Für die Mitglieder galten dann die Vorgaben für alle. Alle vier folgen jetzt dem neuen Namen. Beim Löschen einer Gruppe steht dabei, welche Regel und welche Kampagnen dann nicht mehr wirken.
- **Neue Aufgabe:** Nennt eine Regel oder Kampagne eine Gruppe, die es nicht gibt, meldet das Gateway es.
- **Zwei Fenster:** Bei den Vorgaben für alle speichert die Seite nur, was du geändert hast. Wurden Gruppen oder Gruppen-Regeln inzwischen an anderer Stelle geändert, fragt sie nach. Dasselbe gilt für die Geräteliste des SMTP-Relays: Ein älteres Fenster schreibt keine alten Werte mehr zurück.
- **Gruppen:** Aktivierte Postfächer lassen sich aufnehmen, auch wenn ihre Signatur noch nicht eingeschaltet ist.
- **Signaturen → Vorschau:** Hängt das Gateway wegen einer Gruppen-Regel oder einer Wahl am Postfach kein Banner oder keinen Disclaimer an, steht das dabei.
- **SMTP-Relay → Lernmodus:** Er nimmt nur noch gültige Bereiche bis zur Größe /8 und 1 bis 120 Minuten an.
- **Benachrichtigungen:** Lässt sich die Verteilerliste nicht anlegen, nennt die Seite den Grund.
- **Hilfeseite für Mitarbeiter:** Sie verspricht Empfängern ohne Schlüssel den Link mit Code nur, wenn das Nachrichtenportal eingeschaltet ist.

**Zu tun:** Hast du früher eine Gruppe umbenannt, zeigt dir eine Aufgabe oben rechts, welche Regel, Kampagne oder Zeitfenster noch den alten Namen trägt. Wähle dort die richtige Gruppe aus.

## v1.17.162 — 2026-12-24 — Zugriff der App: fehlenden Eintrag in Exchange selbst anlegen

- **Einrichtung → Zugriff der App:** Damit die App Postfächer mit Copilot- oder Defender-Lizenz erreicht, muss Exchange sie als Dienstprinzipal kennen. Diesen Eintrag legte bisher nur die Einrichtung von Graph++ an, sonst blieb die Aufgabe „Exchange kennt die App noch nicht“ offen. „Jetzt abgleichen“ legt ihn jetzt an. Rechte gibt der Eintrag allein keine; die Rollen gelten wie bisher nur für die Postfächer des Gateways.

**Zu tun:** Nichts. Hast du die Einschränkung eingeschaltet, holt der nächste Abgleich den Eintrag von selbst nach.

## v1.17.161 — 2026-12-24 — Massenaktion „Vorlage setzen“, Vorschau in der Warteschlange, zwei offene Fenster

- **Postfächer:** Die Massenaktion „Vorlage setzen“ endete immer mit „unbekannte Spalte“. Nach dem Speichern einer Gruppen-Regel zeigt die Liste den neuen Stand sofort. Eine Gruppe nennt Mitglieder, die nicht mehr aktiviert sind, mit ihrer Adresse. Der erste Klick nach dem Umbenennen einer Gruppe wirkt.
- **Warteschlange:** Die Vorschau einer Mail blieb leer. Sie zeigt jetzt den Inhalt, auch bei reinen Textmails. Bilder aus dem Internet lädt sie nicht nach.
- **Signaturen:** Speichern zwei Fenster dieselbe Vorlage, überschreibt das zweite nicht mehr still, sondern fragt nach. Beim Übernehmen von HTML in den Baukasten bleibt Text hinter einem Platzhalter an seiner Stelle, und eine Trennlinie zwischen zwei Spalten bleibt erhalten.
- **Protokolle → Änderungen:** Postfächer stehen mit ihrer Adresse da statt mit einer Kennung, und die Suche findet sie. Hochgeladene Zertifikate nennen das Postfach, ein eingespieltes Backup die gewählten Teile. Ältere Einträge bleiben, wie sie sind.
- **Einstellungen:** Lehnt das Gateway einen Wert ab, steht der Grund dabei.
- **SMTP-Relay:** Der Hinweis zu Port 587 nennt den öffentlichen Namen des Gateways und sagt, wenn noch ein TLS-Zertifikat fehlt.

**Zu tun:** Nichts.

## v1.17.160 — 2026-12-24 — „Erneut senden“ aus Outlook läuft über das Gateway

Wer in Outlook eine gesendete Mail über „Erneut senden“ an andere Empfänger schickt, bekommt jetzt dieselbe Behandlung wie bei einer neuen Mail.

- **Interne Signatur:** Outlook verwirft beim erneuten Senden die Kennung, an der das Gateway die Signatur des Add-ins erkennt. Ging die Mail nun an Externe, blieb die interne Signatur stehen und die externe kam dazu. Das Gateway erkennt sie jetzt auch am Text und ersetzt sie. Das gilt ebenso für reine Textmails.
- **Rückweg über Graph:** Mit „Gesendete Elemente“ aktualisieren trug die abgelegte Kopie die Markierung „schon bearbeitet“. Erneut gesendet ging sie am Gateway vorbei. Die Kopie behält diese Markierung nicht mehr. Das gilt für Mails, die ab dieser Fassung gesendet werden.

**Zu tun:** nichts. Mails, die vor dem Update gesendet wurden, tragen die Markierung noch. Schick sie bei Bedarf als neue Mail oder per Weiterleitung statt über „Erneut senden“.

## v1.17.159 — 2026-12-24 — Update-Dienst: nie zurück auf eine ältere Stable

- **Sicherheit:** Der Update-Dienst auf dem Host prüft jetzt selbst, auf welche Fassung er wechselt. Erlaubt sind neuere Fassungen und das jüngste Stable-Release, etwa als Rückweg von einer Beta. Bisher prüfte das nur das Gateway. Ein Auftrag für den früheren Kanal „Nightly“ führt jetzt zum geprüften Beta-Stand.
- Die automatische Rücknahme nach einem Update, das nicht gesund startet, funktioniert unverändert.
- **Exchange lokal und Zugriff der App:** Enthält der Verzeichnisname der Gruppe einen Apostroph, legte das Gateway den Verwaltungsbereich nicht richtig an.

**Zu tun:** Nichts. Die neue Regel gilt ab dem nächsten Update.

## v1.17.158 — 2026-12-24 — Mails und Seiten für Mitarbeiter in Alltagssprache

- **Geändert:** Mails und Seiten für Mitarbeiter duzen jetzt durchgehend und kommen ohne Fachwörter aus. Statt „S/MIME-Zertifikat läuft in 12 Tagen ab“ steht dort „Deine digitale Unterschrift läuft in 12 Tagen ab“. Kam eine Mail nicht an, beginnt der Betreff mit „Nicht angekommen:“, und im Text steht, was zu tun ist. Externe Empfänger werden weiter gesiezt.
- **Portal:** Die Hinweismail an Externe nennt den Betreff der geschützten Nachricht nicht mehr, denn er stand dort ungeschützt. In einer eigenen Fassung des Texts bleibt der Platzhalter `{{ betreff }}` möglich.
- **Meine Signatur und Outlook-Add-in:** Ganz oben steht, wie man eine Mail vertraulich sendet und dass der Betreff nicht geschützt ist. Der Reiter „S/MIME“ heißt „Geschützte Mails“.
- **Neu: Hilfeseite für Mitarbeiter.** Die Seite `/self/hilfe` erklärt Mitarbeitern in Alltagssprache die Signatur, geschützte Mails und welche Nachrichten von dir kommen. Sie ist ohne Anmeldung lesbar und enthält keine Daten. Den Link findest du unter *Postfächer → Selbstbedienung der Mitarbeiter*.

**Zu tun:** Hast du einen Nachrichtentext selbst angepasst, bleibt er unverändert. Eine Aufgabe weist dich darauf hin, dass es einen neuen mitgelieferten Text gibt: Vergleiche beide unter *Signaturen → Vorlagen*. Gib deinen Mitarbeitern den Link zu `/self/hilfe`, bevor die ersten neuen Mails kommen, sonst halten sie die ungewohnten Texte womöglich für Betrug.

## v1.17.157 — 2026-12-24 — Mailprotokoll nennt den Grund, Vorlagen nur mit Ersatz löschen, Kampagnen ordnen

- **Protokolle → Mails:** Geht eine Mail ohne Signatur weiter, steht der Grund dabei, etwa „Absenderadresse war im Gateway nicht aktiviert“. Er gilt für den Zeitpunkt der Mail, die Postfachliste zeigt dagegen nur den heutigen Stand. Ein Klick auf die Uhrzeit öffnet die Einzelheiten mit Message-ID und dem Sprung ins technische Protokoll. Mails von vor dem Update haben keinen nachgetragenen Grund.
- **Geändert:** Das Ergebnis „Signiert“ heißt jetzt „Signatur angehängt“. Es war mit „S/MIME signiert“ zu verwechseln.
- **Signaturen → Kampagnen:** Pfeile ändern die Rangfolge, „Jetzt beenden“ beendet eine laufende Kampagne sofort. Scheitert das Löschen, sagt die Seite es jetzt.
- **Postfächer:** „Gruppen und Regeln“ steht immer da, nicht erst mit „Erweiterte Einstellungen“. Wählst du eine interne Signatur, die nur das Outlook-Add-in setzt, sagt es die Seite gleich an der Auswahl und führt zum passenden Schalter.
- **Signaturen → Vorlagen:** Eine benutzte Vorlage lässt sich nur noch löschen, wenn du einen Ersatz wählst. Postfächer, Richtlinien und Kampagnen wechseln dann in einem Schritt auf ihn. Bisher zeigten sie danach ins Leere, und statt deiner Signatur ging die mitgelieferte Beispielvorlage hinaus.
- **Umzug von einem anderen Signaturprodukt:** Enthält eine Vorlage Platzhalter, die das Gateway nicht kennt, etwa `{First name}`, `{rt}` oder `%%DisplayName%%`, nennt der Editor sie beim Öffnen und Speichern, der Import schon vor dem Übernehmen. Dasselbe gilt für vertippte Variablen wie `{{ user.vorname }}` und für Bilder, deren Verweis aus einer anderen Mail stammt. Geändert wird nichts von selbst.

**Zu tun:** Nichts. Hast du früher eine benutzte Vorlage gelöscht, sieh unter *Postfächer* nach, ob dort noch eine Vorlage mit dem Zusatz „(andere Art)“ steht, und wähle eine andere.

## v1.17.156 — 2026-12-24 — Zugriff der App: fehlende Freigabe wird angelegt und begründet

- **Einrichtung → Zugriff der App:** Hatte die App eine der beiden Exchange-Rollen schon mit einem anderen Bereich, etwa von einem früheren Gateway, legte der Abgleich sie nicht mehr an, und die Aufgabe blieb für immer offen. Jetzt zählt nur die Rolle mit dem Bereich dieses Gateways. Scheitert das Anlegen, nennt die Aufgabe den Grund.
- Die Aufgabe zur Verbindung mit dem lokalen Exchange nennt die Adresse des Postfachs statt seiner Kennung.

**Zu tun:** Nichts. Der Abgleich läuft alle sechs Stunden von selbst.

## v1.17.155 — 2026-12-24 — Mehrere Firmen in einem Tenant: Mails untereinander intern oder extern

- **Signatur:** Teilen sich mehrere Firmen einen Tenant, galten Mails zwischen ihnen immer als intern. Unter *Einstellungen → Signatur → Mehrere Firmen in einem Tenant* legst du je Firma fest, ob ihre Post an die anderen als intern oder extern gilt. „Extern“ heißt: normale Signatur samt Banner und Disclaimer, und ein Wunsch nach Verschlüsselung wirkt wie bei Post nach außen. Add-in und Gateway entscheiden gleich. Vorgabe ist „intern“, ohne Einstellung ändert sich nichts.
- **Portal:** Wartet ein Zugangscode auf die Eingabe, zeigt die Seite nach dem Neuladen gleich das Feld dafür. Bisher war dazu noch ein Klick auf „Code anfordern“ nötig.

**Zu tun:** Nichts.

## v1.17.154 — 2026-12-24 — Ausfallschutz für zwei Firmen in einem Tenant

- **EXO-Ausfallschutz:** Synchronisieren zwei getrennte Active Directorys in denselben Tenant, bekommt jede Firma eigene Domänencontroller und ein eigenes Ziel für Postfächer auf dem lokalen Exchange. Du legst sie unter *Notbetrieb → Anmeldung im Notbetrieb* an. Eine Vertrauensstellung ist nicht nötig.
- Vor der Anmeldung steht fest, welches Verzeichnis zuständig ist, und nur dieses bekommt das Kennwort. Lässt sich das nicht eindeutig sagen, wird nichts gesendet, und die Person bekommt einen Hinweis. Danach muss das Konto das sein, das Entra zu dem Postfach kennt.
- Die Bereitschaft prüft jeden Domänencontroller und nennt AD-Domänen, zu denen keiner eingetragen ist. Bei nur einem Active Directory bleibt die Anmeldung, wie sie war.
- **Einstellungen:** Lehnt das Gateway einen Wert ab, steht der Grund jetzt neben dem Knopf „Speichern“. Bisher stand dort nur „nicht gespeichert“, zum Beispiel bei einer Aufbewahrungsfrist außerhalb der erlaubten Tage.

**Zu tun:** Nur wenn du schon mehrere Exchange-Organisationen angelegt hast: Trage unter *Notbetrieb → Anmeldung im Notbetrieb* für jede den Domänencontroller und die weiteren Domänennamen ein, unter „On-Prem-Postfächer“ das Ziel. Ohne Eintrag kann sich diese Firma im Notfall nicht anmelden, und ihre Post an lokale Postfächer wartet.

## v1.17.153 — 2026-12-24 — Ausfallschutz nennt, wer sich im Notfall nicht anmelden kann

- **EXO-Ausfallschutz:** Im Notfall melden sich die Benutzer am lokalen Active Directory an. Wer nur ein Cloud-Konto hat, kommt dann nicht hinein. Die Bereitschaft zeigt das jetzt unter „Konten für die Anmeldung“ mit Zahl und Beispielen. Die Angabe kommt aus Entra und wird einmal am Tag mit den Profilen gelesen, neue Berechtigungen sind nicht nötig.
- Vorbereitung für zwei Firmen in einem Tenant: Domänencontroller und Notfall-Ziel lassen sich je Organisation ablegen. Eine Organisation ohne Exchange-Adresse ändert nichts am Zugriff auf das lokale Exchange.

**Zu tun:** Nichts.

## v1.17.152 — 2026-12-24 — Zuweisung der Add-ins wird nach dem Hochladen nachgelesen

- Nach dem ersten Hochladen eines Add-ins stand dort „allen Benutzern zugewiesen“, sobald Microsoft das Hochladen angenommen hatte. Jetzt liest das Gateway die Zuweisung aus Exchange nach und schreibt das erst, wenn sie belegt ist. Bis dahin heißt es „gesendet, aber noch nicht bestätigt“. Ist das Add-in nicht allen zugewiesen, steht das dort mit dem nächsten Schritt.
- Nennt Exchange ein gerade hochgeladenes Add-in noch nicht, gilt es nicht mehr als „noch nicht hochgeladen“.
- **Backup einspielen:** Die Zahl der wiederhergestellten Dateien war um eins zu klein, wenn das Änderungsprotokoll dabei war. Es wird ergänzt statt ersetzt und zählt jetzt mit.

**Zu tun:** Nichts.

## v1.17.151 — 2026-12-24 — Veralteter Update-Dienst auch in Einrichtung und Betrieb sichtbar

- Der Schritt „Update-Dienst“ in der Einrichtung und die Karte „Gateway aktualisieren“ zeigten einen älteren Update-Dienst als aktiv, während die Betriebsbereitschaft ihn bemängelte. Jetzt nennen ihn alle drei veraltet, und die Einrichtung zeigt den Befehl dazu.
- „Auf Updates prüfen“ erklärt verständlich, wenn GitHub nach vielen Abfragen eine Pause verlangt. Bisher stand dort nur „HTTP 403“.

**Zu tun:** Nichts.

## v1.17.150 — 2026-12-24 — Veralteter Update-Dienst wird erkannt

- Der Update-Dienst auf dem Host liest sein Skript nur beim Start. Wer den Stand von Hand gewechselt hat, statt über die Oberfläche zu aktualisieren, arbeitete mit dem alten Dienst weiter. Der meldet ein Update als gelungen, auch wenn die neue Fassung nicht startet. Das Gateway erkennt das jetzt und zeigt die Aufgabe „Update-Dienst auf dem Host einrichten“.
- `install-update-watcher.sh` startet einen schon laufenden Update-Dienst neu. Bisher lief der alte weiter.

**Zu tun:** Nur wenn die Aufgabe erscheint: auf dem Host im Installationsverzeichnis `sudo bash install-update-watcher.sh` ausführen.

## v1.17.149 — 2026-12-24 — „Meine Signatur“ öffnet auch bei gesperrter Notfallkopie

- Ist der EXO-Ausfallschutz eingeschaltet, ist seine verschlüsselte Kopie nach jedem Neustart gesperrt, bis jemand die Passphrase eingibt. So lange ließ sich auch die Seite „Meine Signatur“ nicht öffnen, für keinen Mitarbeiter („Fehler beim Laden (423)“). Jetzt öffnet sie sich, nur der Hinweis auf den Notfall-Zugang fehlt bis zur Eingabe.

**Zu tun:** Nichts.

## v1.17.148 — 2026-12-24 — Kanal Beta nimmt nur noch geprüfte Stände

- Im Kanal *Beta* holte ein Update immer den allerneuesten Stand, auch wenn dessen automatische Prüfungen noch liefen. Jetzt kommt der jüngste Stand, der alle Prüfungen bestanden hat. Zu ihm gibt es immer ein fertiges Abbild. „Auf Updates prüfen“ zeigt denselben.
- War in einem Update-Auftrag für *Beta* eine bestimmte Version genannt, wurde sie übergangen. Jetzt bricht das Update ab, ohne etwas zu ändern, und nennt die verfügbare Version. In der Oberfläche lässt sich eine Version nur bei *Stabil* wählen.
- **Outlook-Add-ins:** Nennt Exchange nicht, wem ein Add-in zugewiesen ist, steht das jetzt in der Tabelle. Bisher blieb die Annahme „alle“ stehen.

**Zu tun:** Nichts.

## v1.17.147 — 2026-12-24 — Installieren und aktualisieren ohne Internet

- Zu jedem Stabil-Release gibt es künftig ein Offline-Paket für `amd64` und `arm64` mit allem, was der Host braucht. Du lädst es auf einem anderen Rechner, kopierst es auf den Host und startest `offline-einspielen.sh`. Das geht für eine neue Installation und für ein Update.
- Das Skript prüft Signatur und Prüfsummen, bevor es etwas ändert. Startet die neue Version nicht gesund, kommt die vorige zurück, wie bei einem Update aus der Oberfläche.
- Exchange Online und Microsoft Graph muss der Host weiterhin erreichen.
- Anleitung: `docs/installation.md`, Abschnitt „Ohne Internet: Offline-Paket“.

**Zu tun:** Nichts.

## v1.17.146 — 2026-12-24 — „Letztes Update“ bleibt sichtbar

- Auf der Karte „Gateway aktualisieren“ steht jetzt dauerhaft, wann du zuletzt aktualisiert hast, von welcher Version auf welche, und ob das fertige Abbild geladen oder auf deinem Rechner gebaut wurde, samt Grund. Das Protokoll lässt sich dort aufklappen. Bisher verschwand all das, sobald du den Dialog geschlossen hattest.

**Zu tun:** Nichts.

## v1.17.145 — 2026-12-24 — Für Mitarbeiter und Empfänger: Abwesenheit, Zugangscode, Fehlermeldungen

- **Abwesenheitstext wurde gelöscht:** Speicherte ein Mitarbeiter seine Abwesenheit auf seiner eigenen Seite, ohne dass ihm eine Abwesenheitsvorlage zugewiesen ist, wurde sein Text in Exchange geleert, auch beim Ausschalten. Absender bekamen dann eine leere Antwort. Jetzt bleibt der Text stehen. Gibt es gar keinen, lässt sich die Abwesenheit nicht einschalten, und die Seite sagt, was zu tun ist.
- **Abwesenheit in der Vergangenheit** wird abgelehnt. Wer die Seite mit ungespeicherten Änderungen verlässt, wird gefragt.
- **Zugangscode im Portal:** Nach dem Neuladen der Seite fehlte das Feld für den schon gesendeten Code. Jetzt ist es da. Nach zu vielen falschen Eingaben sagt die Seite, dass ein neuer Code nötig ist.
- **Zertifikat hochladen:** Statt einer englischen Technikmeldung steht da, ob die Datei falsch ist, das Passwort nicht passt oder fehlt.
- **Meldungen an Absender** nennen jetzt Betreff und Empfänger der betroffenen Mail.
- **Outlook-Add-ins:** Ein im Admin Center entferntes Add-in galt in der Tabelle mitunter weiter als aktuell.

**Zu tun:** Nichts. Vermisst jemand seinen Abwesenheitstext, muss er ihn in Outlook neu eintragen, oder du weist eine Abwesenheitsvorlage zu.

## v1.17.144 — 2026-12-24 — Rückmeldungen stimmen: Sammelaktion, Zertifikat-Import, Vorlagen-Editor

- **Sammelaktion auf der Seite Postfächer:** Konnte Exchange die Verteilerliste danach nicht übernehmen, stand trotzdem nur „geändert“ da. Jetzt siehst du wie beim einzelnen Speichern, ob es geklappt hat. Auch der Zähler oben stimmt sofort.
- **Zertifikat eines Postfachs importieren:** Lautet es auf eine fremde Adresse, fragt die Seite nach. Bisher wurde es ohne Hinweis übernommen, und Empfänger hielten die Signaturen für ungültig. Lädt der Postfachinhaber selbst ein falsches hoch, wird es abgewiesen.
- **Vorlagen-Editor:** Eingefügtes HTML kommt beim Wechsel in den Baukasten jetzt auch ohne vorheriges Speichern an. Nach dem Speichern im Quelltext bleibt die Seite dort, statt zugleich „gespeichert“ und „nicht gespeichert“ zu melden.
- **Outlook-Add-ins:** Lässt sich ein Add-in im Admin Center nicht abfragen, steht in der Tabelle der Grund. Bisher blieb der letzte Stand stehen, mit der Uhrzeit der anderen Add-ins.
- **S/MIME-Seite:** Liegt der Zeitpunkt der nächsten Erneuerung schon zurück, steht dort „fällig seit“.

**Zu tun:** Nichts.

## v1.17.143 — 2026-12-24 — Eingaben werden geprüft, statt still Schaden anzurichten

- **Hostname:** Das Feld nahm jeden Text an, auch mit Leerzeichen. Jetzt muss es ein vollständiger Name sein. Aus `https://sig.example.com/` wird von selbst `sig.example.com`.
- **SMTP-Relay:** Trugst du beim Hinzufügen eine schon vorhandene Geräteadresse ein, wurde der alte Eintrag überschrieben. Jetzt sagt die Seite, dass es das Gerät schon gibt.
- **Empfänger-Zertifikat:** Lautet das Zertifikat auf eine andere Adresse, fragt die Seite nach, bevor sie es importiert.
- **Vorlagen:** Ließ sich eine Vorlage nicht speichern, erschien im Quelltext-Editor nur „Internal Server Error“, und die Eingabe war weg. Jetzt bleibt der Text stehen, und die Meldung nennt den Grund. Zu lange Namen werden abgewiesen.
- **Meldung an den Absender:** Blieb eine Mail wegen der internen Signatur liegen, stand im Betreff fälschlich „Verschlüsselungsfehler“.
- **Abnahme:** „TLS-Zertifikat in Betrieb“ ist ohne Zertifikat nicht mehr grün.

**Zu tun:** Nichts.

## v1.17.142 — 2026-12-24 — Aufbewahrungsfristen: unbrauchbare Zahlen werden abgewiesen

Die Felder für Fristen in Tagen nahmen jede Zahl an und meldeten „gespeichert“. Das hatte Folgen:

- **Negative Zahl**, etwa -5: Beim nächsten Start löschte das Gateway das ganze Mailprotokoll, beim Änderungsprotokoll ebenso dessen Einträge. Im Portal galten neue Nachrichten sofort als abgelaufen.
- **Viel zu große Zahl**, etwa 99999999: Das Gateway startete danach nicht mehr.
- **Leeres Feld, 0 oder 1.5** wurden still durch eine andere Zahl ersetzt.

Jetzt weist die Seite solche Eingaben ab und nennt den erlaubten Bereich. Ein schon gespeicherter unbrauchbarer Wert richtet keinen Schaden mehr an, dann gilt die Vorgabe. Betroffen waren die Aufbewahrung von Mailprotokoll, Krypto- und Fehlereinträgen, Änderungsprotokoll und Portal, dazu die Tage vor der Erneuerung des TLS-Zertifikats und vor der Ablaufwarnung. Die Log-Aufbewahrung darf jetzt bis zu 3650 Tage betragen.

**Zu tun:** Nichts.

## v1.17.141 — 2026-12-24 — Kanal Beta: fertige Abbilder statt Bauen auf deinem Rechner

- Im Kanal *Beta* lädt der Update-Dienst jetzt wie bei *Stabil* ein fertiges, signiertes Abbild. Das Update ist dadurch schneller und belastet deinen Rechner weniger.
- Das Abbild entsteht erst, wenn alle automatischen Prüfungen bestanden sind, etwa eine Viertelstunde nach einem neuen Stand. Aktualisierst du früher, baut das Gateway wie bisher selbst.
- Das Update auf diese Fassung baut noch einmal selbst, ab dem nächsten wird geladen.

**Zu tun:** Nichts.

## v1.17.140 — 2026-12-24 — Outlook-Add-ins in einer Tabelle, S/MIME-Seite ohne Schalter

**Outlook-Add-ins** (*Einstellungen → Einrichtung → Outlook Add-in*)

- Eine Tabelle zeigt je Add-in die Fassung im Gateway, die im Admin Center, den Status und den Knopf zum Hochladen. Darüber steht, ob du etwas hochladen musst: Ja oder Nein.
- Müssen mehrere aktualisiert werden, erledigt „Alle aktualisieren“ das mit einer einzigen Anmeldung. Die Anmeldung öffnet ein eigenes Fenster, die Seite bleibt stehen.
- „Verteilt“ zählt die Postfächer, in denen Outlook das Add-in seit dem Hochladen benutzt hat. Die Zählung beginnt mit diesem Update.
- Der Weg von Hand steht eingeklappt darunter.

**S/MIME**

- Auf der S/MIME-Seite gibt es den Schalter „Erweiterte Einstellungen“ nicht mehr. Testserver und eigenes DigiCert-Konto stehen am Ende der Auswahl unter „Selten gebraucht“.
- Auf der Seite Postfächer lassen sich „Zertifikat automatisch erneuern“ und „Postfachinhaber vor Ablauf benachrichtigen“ jetzt für viele Postfächer auf einmal schalten. Die Vorschau nennt, wie viele sich ändern, welche übersprungen werden und was eine Erneuerung kostet.

**Interne Signatur**

- Hält das Gateway eine Mail zurück, weil sich die interne Signatur nicht sicher entfernen ließ, steht die Zahl dieser Fälle im Tagesbericht.
- Alle Meldungen an Absender sagen jetzt eindeutig, dass die Mail nicht zugestellt wurde.

**Zu tun:** Nichts.

## v1.17.139 — 2026-12-24 — Outlook-Add-ins: die Aufgabe „aktualisieren“ erledigt sich

- Ob du ein Add-in hochladen musst, entscheidet jetzt allein der Vergleich mit dem Admin Center. Liegt dort die Fassung des Gateways oder eine neuere, ist nichts zu tun. Bisher wartete die Aufgabe zusätzlich darauf, dass jedes Postfach die neue Fassung meldet. Für Add-ins aus „Integrierte Apps“ meldet Exchange das nie, deshalb blieb sie auch nach dem Hochladen stehen.
- Nach „Add-ins hochladen“ verschwindet die Aufgabe sofort.
- Liegt im Admin Center eine neuere Fassung, steht beim Hochladen „ist schon aktuell“ statt einer Fehlermeldung.
- Offen bleibt die Aufgabe, wenn das Add-in im Admin Center nicht allen Benutzern zugewiesen ist.

**Zu tun:** Nichts.

## v1.17.138 — 2026-12-24 — Vertraulichkeit: interne Signatur geht nicht mehr nach außen

Betrifft dich nur, wenn du für interne Mails eine eigene Signatur zugeordnet hast. Kommt zu so einer Mail ein externer Empfänger dazu, ersetzt das Gateway sie beim Versand, falls das Add-in es nicht schon getan hat. Das hatte Lücken:

- **Bearbeitete Signatur:** Hatte jemand in der internen Signatur etwas geändert, etwa die Namenszeile ergänzt, erkannte das Gateway sie nicht mehr, und sie ging an den externen Empfänger. Jetzt richtet es sich danach, welche Vorlage das Add-in eingesetzt hat. Das stimmt auch nach jeder Änderung.
- **Textteil:** Mails tragen neben der gestalteten Fassung meist eine reine Textfassung. Dort blieb die interne Signatur stehen. Jetzt wird auch die Textfassung ersetzt.
- **Weitere Fälle:** Auch bei `#nosig`, bei zwei stehen gebliebenen Signaturen und wenn nur das Add-in die Signatur baut, kommt die interne heraus.
- Eigene Absätze in der Signatur bleiben erhalten. Änderungen in ihren Zeilen gehen verloren, das Protokoll vermerkt es.
- Lässt sich die interne Signatur nicht sicher entfernen, geht die Mail nicht hinaus, und der Absender bekommt eine Meldung.

**Zu tun:** Mit eigener Signatur für interne Mails zeitnah aktualisieren. Sonst nichts.

## v1.17.137 — 2026-12-24 — Outlook classic: Handwahl und Absenderwechsel

- **Von Hand gewählte Signatur:** Hattest du im klassischen Outlook eine Signatur von Hand gewählt und danach den Empfänger von extern auf intern geändert, blieb der Banner stehen, mit dem Hinweis „Signatur nicht gewechselt …“. Das Add-in hatte von der Wahl nichts erfahren. Jetzt bleibt deine Signatur, und Banner und Disclaimer passen sich an.
- **Anderer Absender:** Wählst du im klassischen Outlook einen anderen Absender, etwa ein geteiltes Postfach, entfernt Outlook die bisherige Signatur selbst. Seit v1.17.125 hielt das Add-in das für eine Löschung durch dich, und der Entwurf blieb ohne Signatur. Jetzt kommt wieder die Signatur des neuen Absenders hinein. Hast du etwas in die Signatur geschrieben und steht sie noch da, bleibt sie unverändert.

**Zu tun:** Outlook classic nach dem Update ganz beenden und neu starten, damit es den neuen Add-in-Code lädt.

## v1.17.136 — 2026-12-24 — Updates: nur noch die Kanäle Stabil und Beta

- Es gibt nur noch zwei Kanäle: **Stabil** mit freigegebenen Versionen und **Beta** mit neuen Funktionen und Korrekturen vor der Freigabe. „Nightly“ und „Entwicklung“ heißen jetzt beide „Beta“; wer dort stand, wird von selbst umgestellt.
- Zurück geht es nur noch von einer Beta auf die letzte stabile Version: Kanal auf „Stabil“ stellen und sie unter „Ziel-Version“ wählen. Ältere stabile Versionen stehen nicht mehr zur Wahl, denn sie kennen Einstellungen einer neueren Version nicht.
- Ist eine Beta neuer als die letzte stabile Version, sagt „Auf Updates prüfen“ das, statt „Bereits aktuell“ zu melden.
- Scheitert ein Update, steht der Grund in einem Satz da und das Protokoll eingeklappt darunter.

**Zu tun:** Nichts. Willst du nur freigegebene Versionen, stell unter *Einstellungen → Betrieb* den Kanal auf „Stabil“.

## v1.17.135 — 2026-12-24 — Backup einspielen funktioniert wieder, auch mit Signaturvorlagen

- Seit v1.15.140 brach das Einspielen eines Backups mit „Invalid cross-device link“ ab, sobald es eine Vorlage enthielt, die es auf dem Gateway schon gibt. Der bisherige Stand blieb dabei erhalten, wiederhergestellt wurde nichts. Ursache: Die Ordner `data` und `templates` sind getrennt eingehängt, und das Gateway wollte die alte Vorlage vom einen in den anderen verschieben. Betroffen sind auch die stabilen Versionen 1.16.0 und 1.17.0.
- Bricht das Einspielen ab und lässt sich auch die alte Fassung einer Datei nicht zurücklegen, löscht das Gateway sie nicht mehr, sondern nennt ihren Ablageort.

**Zu tun:** Nichts. Brauchst du auf einer älteren Version sofort eine Wiederherstellung, wähle beim Einspielen alles außer den Signaturvorlagen aus.

## v1.17.134 — 2026-12-24 — Sicherheit: Zugangsdaten gehen nur an den eingetragenen Domänencontroller

- Antwortet ein Domänencontroller mit einem Verweis auf einen anderen Server, folgte das Gateway ihm und meldete sich dort mit denselben Zugangsdaten an, je nach Verweis ohne Verschlüsselung. Dazu kommt es, wenn die eingetragene Basis-DN nicht zu diesem Domänencontroller gehört. Betroffen waren die Notfall-Anmeldung und die Einrichtung des Zugriffsbereichs für Exchange lokal. Jetzt folgt das Gateway keinem Verweis mehr.
- Passt die Basis-DN nicht, nennt die Einrichtung des Zugriffsbereichs das als Ursache. Bei der Notfall-Anmeldung steht es im Protokoll, und es zählt nicht als Fehlversuch.

**Zu tun:** Nichts. Findet eine Suche danach nichts mehr, trag die Basis-DN der Domäne ein, die dieser Domänencontroller selbst führt.

## v1.17.133 — 2026-12-24 — Update: Startet die neue Version nicht, kommt die vorige zurück

- Nach einem Update über die Oberfläche prüft der Update-Dienst bis zu drei Minuten lang, ob die neue Version wirklich läuft und gesund ist. Bisher galt es als gelungen, sobald die Befehle durchgelaufen waren.
- Startet sie nicht gesund oder lässt sie sich nicht bauen, holt der Dienst die vorige Version zurück. Die Oberfläche nennt den Grund und die letzten Zeilen aus dem Protokoll der neuen. Einstellungen und Daten bleiben, wie sie sind.
- War das Gateway schon vor dem Update nicht gesund, bleibt die neue Version stehen. So lässt sich eine gestörte Installation weiterhin per Update reparieren.

**Zu tun:** Nichts. Der Update-Dienst übernimmt die neue Prüfung mit diesem Update, sie gilt ab dem nächsten.

## v1.17.132 — 2026-12-24 — Outlook classic: Signatur wechselt wieder mit dem Empfänger

- Seit v1.17.125 blieben im klassischen Outlook Signatur und Banner stehen, wenn du in einem neuen Entwurf nur den Empfänger geändert hast, mit dem Hinweis „Signatur nicht gewechselt, weil sie im Entwurf geändert oder gelöscht wurde“. Das Add-in erkannte seine eigene Signatur beim Zurücklesen des Entwurfs nicht wieder und hielt sie für geändert. Jetzt merkt es sich nach dem Einfügen, was es liest. Kommt dasselbe zurück, ist der Entwurf unberührt, und die Signatur wechselt. Was du in die Signatur schreibst, bleibt weiterhin stehen.
- Eine Linie über dem Disclaimer hielt das Add-in in manchen Vorlagen für den Beginn der zitierten Mail und wechselte deshalb nicht.
- Das Protokoll des Gateways nennt beim Wechsel der Signatur in Outlook classic, was das Add-in im Entwurf gelesen hat: nur Längen und Ja/Nein, nie Text aus der Mail.

**Zu tun:** Outlook classic nach dem Update ganz beenden und neu starten, damit es den neuen Add-in-Code lädt.

## v1.17.131 — 2026-12-23 — Backup einspielen: Einträge des Änderungsprotokolls kommen dazu

- Beim Einspielen eines Backups wurden seine Einträge nicht ins Änderungsprotokoll übernommen, die Seite nannte dazu einen Hinweis. Vorhandene Einträge blieben erhalten. Jetzt kommen die fehlenden dazu, auch auf einem neuen System.

**Zu tun:** Nichts.

## v1.17.130 — 2026-12-23 — Outlook classic: Banner einer beendeten Kampagne wird beim Versand getauscht

- Outlook classic entfernt die Kennung eines Banners, der als Tabelle aufgebaut ist. Endete die Kampagne vor dem Senden, blieb ihr Banner deshalb in der Mail, oder ein zweiter kam dazu. Das Gateway findet ihn jetzt an seinem Inhalt und tauscht ihn gegen den aktuellen. Hat jemand hineingeschrieben, bleibt er stehen.
- Änderungsprotokoll: Fehler beim Laden stehen über der Tabelle statt darin.

**Zu tun:** Nichts.

## v1.17.129 — 2026-12-23 — Änderungsprotokoll: wer hat wann was geändert

- **Neu: Änderungsprotokoll.** Unter *Protokolle → Änderungen* steht jede Änderung an Einstellungen, Postfächern, Signaturen, Regeln, Zertifikaten, Routing und Notbetrieb mit Konto, IP-Adresse und Zeitpunkt. Bei Einstellungen, Postfächern, SMTP-Geräten und Sende-Identitäten siehst du den alten und den neuen Wert, bei Aktionen in Microsoft 365 auch, wenn sie nicht gelangen.
- Anmeldungen an der Verwaltung und am Notfall-Postfach stehen ebenfalls darin. Abgewiesene Versuche zählen in einer Zeile hoch.
- Kennwörter, Schlüssel und Zugangsdaten sind immer verdeckt. Du siehst nur, dass sie gesetzt, geändert oder entfernt wurden.
- Was das Gateway von selbst ändert, etwa ein erneuertes Zertifikat, steht unter „System“.
- Du kannst nach Bereich, Konto, Zeitraum und Text filtern und die Auswahl als CSV laden. Lesen darf das Protokoll nur die Verwaltung.
- Einträge bleiben 365 Tage. Die Frist änderst du unter Einstellungen → Betrieb.
- Spielst du ein Backup ein, bleibt das Protokoll erhalten; fehlende Einträge aus dem Backup kommen dazu.
- Lässt sich das Protokoll nicht schreiben, etwa weil der Datenträger voll ist, gelten Änderungen trotzdem. Eine Aufgabe meldet die Lücke.

**Zu tun:** Nichts. Das Protokoll beginnt mit dem Update.

## v1.17.128 — 2026-12-23 — Kampagne wechselt vor dem Senden: kein doppelter Banner

- Begann oder endete eine Kampagne, während eine Mail offen war, konnten nach dem Versand zwei Banner darin stehen. Das geschah, wenn Outlook die Kennung des Banners entfernt hatte und er nur aus einem Bild oder sehr kurzem Text bestand. Das Gateway hielt ihn dann für gelöscht und hängte den aktuellen an.
- Jetzt erkennt das Gateway den Banner auch ohne Kennung. Steht der Bereich noch unverändert da, tauscht es ihn gegen den aktuellen. Ist das nicht sicher, bleibt der vorhandene Banner stehen, und es kommt keiner dazu.

**Zu tun:** Nichts.

## v1.17.127 — 2026-12-23 — Hub-Konto schließen: Rückfrage nennt Abo und Erstattung

- Schließt du dein Konto beim EXO Signature HUB, endet auch dein Lizenz-Abo sofort, und die nicht genutzte Zeit wird erstattet. Die Rückfrage nennt vorher die Zahl der Lizenzen, den Betrag und dein Guthaben, das ebenfalls erstattet wird. Danach steht da, was mit dem Abo geschah.
- Bestätigt der Hub das Schließen nicht, bleibt dein Gateway verbunden, und die Seite sagt es. Bisher meldete sie Erfolg und löschte den Zugang, auch wenn der Hub nicht erreichbar war.

**Zu tun:** Nichts.

## v1.17.126 — 2026-12-23 — Von Hand gewählte Signatur bleibt beim Empfängerwechsel

- Hast du im Aufgabenbereich eine Signatur gewählt und wechselst danach die Empfänger, bleibt sie jetzt auch dann stehen, wenn für interne Empfänger eine andere vorgesehen ist. Nur Banner und Disclaimer richten sich nach den Empfängern. Das gilt auch bei der Prüfung vor dem Senden.
- Eine interne Signatur ersetzt das Gateway beim Versand an externe Empfänger weiterhin. Hat jemand in die Signatur hineingeschrieben, bleibt dieser Text jetzt in der Mail, als schlichter Absatz an derselben Stelle. Bisher ging er dabei verloren.
- Gruppen: Lassen sich Mitglieder oder Variablen nicht speichern, steht der Grund jetzt im Fenster. „Abbrechen“ verwirft die Änderung dann wirklich; bisher ging sie beim nächsten Speichern doch mit.

**Zu tun:** Outlook classic nach dem Update ganz beenden und neu starten, damit es den neuen Add-in-Code lädt.

## v1.17.125 — 2026-12-23 — Outlook-Add-in: eigener Text in der Signatur bleibt beim Empfängerwechsel

- Hat deine interne Signatur eine andere Vorlage als die für externe Empfänger, ersetzte das Add-in beim Wechsel der Empfänger den ganzen Signaturblock. Text, den jemand hineingeschrieben hatte, ging dabei verloren, und eine gelöschte Signatur kam zurück. Jetzt wechselt das Add-in nur, solange die Signatur unverändert im Entwurf steht. Das gilt auch beim Wechsel des Absenders, bei wieder geöffneten Entwürfen und bei der Prüfung vor dem Senden.
- Bleibt die Signatur deshalb stehen, sagt das eine Zeile über dem Entwurf.
- Outlook classic zeigt dem Add-in nicht, wo die Signatur endet. Steht eigener Text direkt unter der Signatur, wechselt sie dort ebenfalls nicht.

**Zu tun:** Outlook classic nach dem Update ganz beenden und neu starten, damit es den neuen Add-in-Code lädt.

## v1.17.124 — 2026-12-23 — Abwesenheit: Suche sagt, warum ein Postfach fehlt

- Findet die Suche auf der Seite Abwesenheit ein Postfach nicht, steht dort jetzt, dass die Liste nur Postfächer mit eingeschalteter Signatur oder S/MIME zeigt.
- Schnittstelle: Ein Aufruf zum Entfernen einer Exchange-Organisation ohne Angabe der Organisation wird mit klarer Meldung abgelehnt.

**Zu tun:** Nichts.

## v1.17.123 — 2026-12-23 — Verbinden mit dem Hub: Prüfcode groß, Fehler verständlich

- Der Prüfcode steht groß in einer eigenen Zeile und lässt sich kopieren.
- Ließ sich die Bestätigungsmail nicht verschicken, sagt die Seite das. Bisher wartete sie auf eine Bestätigung, die nie kommen konnte. Das gilt auch beim Wechsel der Konto- und der Rechnungsadresse.
- Ist dein Konto gesperrt oder nicht freigegeben, steht das jetzt da, statt „Bestätigungslink evtl. abgelaufen“.

**Zu tun:** Nichts.

## v1.17.122 — 2026-12-23 — Domänen ohne Cloud-Postfach, Anmeldung im Notbetrieb, „Weg prüfen“ je Ziel

- Liegen alle Postfächer einer deiner Domänen im lokalen Exchange, galt sie als fremd. Geräte mit Absender aus dieser Domäne bekamen 550, Post an sie nahm die Route für externe Empfänger, und im Notfall wies der Posteingang sie ab. Jetzt zählen alle akzeptierten Domänen deines Tenants als eigene. Das Gateway liest sie täglich neu.
- Geräte und Sende-Identitäten mit „nur intern“ erreichen jetzt auch Postfächer im lokalen Exchange. Das Gateway kennt sie, wenn unter Einstellungen → Mailfluss „Hybrid-Nutzer einbeziehen“ oder das Routing je Empfänger eingeschaltet ist.
- Notbetrieb, Anmeldung mit `DOMÄNE\name`: Es zählt nur noch das Konto, das der Domänencontroller selbst als angemeldet nennt. Gab es denselben Namen in zwei Domänen, die einander vertrauen, konnte bisher das falsche Postfach zugeordnet werden; dann hielt nur der zweite Faktor den Zugriff auf. Ein Konto aus einer anderen Domäne bekommt jetzt eine klare Ablehnung.
- Notbetrieb: Ist der Domänencontroller nicht erreichbar, zählt das nicht mehr als falsches Kennwort. Ein Ausfall sperrt deine Nutzer nicht mehr zusätzlich aus.
- Notbetrieb, „Weg prüfen“: Geprüft wird jeder lokale Zielserver, nicht nur der erste. Die Bereitschaft nennt Ziele, die noch nie geprüft wurden.

**Zu tun:** Nutzt du mehrere lokale Zielserver, klicke unter EXO-Ausfallschutz auf „Weg prüfen“. Sonst nichts.

## v1.17.121 — 2026-12-23 — Bereich „Info“ in den Outlook-Add-ins

- In „Signatur einfügen“ und in den S/MIME-Einstellungen steht unten ein Bereich „Info“. Zugeklappt sagt er, ob das Add-in in deinem Outlook aktuell ist oder ob du Outlook neu starten musst. Aufgeklappt zeigt er für jedes deiner Outlooks (PC, Web, Handy) die Fassung und den Tag der letzten Meldung, dazu die heutige Fassung des Gateways und die Fassung des Manifests.
- Der Postfach-Status nennt bei veraltetem Add-in-Code jetzt den Tag der Meldung und die Fassung, die das Gateway an diesem Tag hatte. Bisher las sich die zweite Zahl wie die heutige Fassung.

**Zu tun:** Nichts. Die Add-ins musst du nicht aktualisieren.

## v1.17.120 — 2026-12-23 — Ausfallschutz: ein Knopf für die Passphrase; Enter in Kennwortfeldern

- In allen Kennwortfeldern löst Enter jetzt den Knopf daneben aus, zum Beispiel „Entsperren“ beim Ausfallschutz. Ein gesperrter Knopf bleibt gesperrt.
- Ausfallschutz: An der Passphrase steht nur noch der Knopf, der gerade passt. Ist die Kopie gesperrt, heißt er „Entsperren“ und zählt zugleich als Bestätigung. Ist sie offen, heißt er „Passphrase bestätigen“.

**Zu tun:** Nichts.

## v1.17.119 — 2026-12-23 — Postfächer und Signaturen: weniger Leerraum auf breiten Bildschirmen

- Beide Seiten sind auf breiten Bildschirmen ein Fünftel schmaler. Die Postfachliste nutzt die volle Breite erst mit „Erweiterten Einstellungen“, wenn alle Spalten zu sehen sind. Lange Einträge unter „Abweichungen“ stehen in zwei Zeilen.

**Zu tun:** Nichts.

## v1.17.118 — 2026-12-23 — Einheitliches Kennzeichen „Preview“

- Funktionen, die noch nicht in allen Umgebungen erprobt sind, tragen überall dasselbe Abzeichen „Preview“. Bisher hieß es mal „PREVIEW“, mal „Vorschau“ oder „in Erprobung“.
- Neu gekennzeichnet sind Azure DNS mit der Zone in einem anderen Tenant (Einrichtung) und „Weitere Exchange-Organisation“ (Einstellungen → Exchange lokal). Beide lassen sich weiter benutzen.

**Zu tun:** Nichts.

## v1.17.117 — 2026-12-23 — Speichern-Knöpfe überall gleich, Prüfcode bleibt sichtbar

- Nach dem Speichern sind alle Speichern-Knöpfe wieder gesperrt, bis du etwas änderst. Bei einigen blieb der Zustand bisher offen, etwa bei der Key-Vault-Adresse und dem Postfach für DMARC-Berichte.
- Der Signatur-Editor meldet beim Öffnen einer Vorlage ohne Bausteine nichts Ungespeichertes mehr.
- Solange eine Anbindung an EXO Signature HUB auf deine Bestätigung wartet, steht der Prüfcode auf der Seite, auch nach dem Neuladen. Du gibst ihn auf der Bestätigungsseite ein.

**Zu tun:** Nichts.

## v1.17.116 — 2026-12-23 — Seite „Diagnose“ aufgeräumt

- Die Seite „Debug“ heißt jetzt „Diagnose“ und ist verlinkt: Einstellungen → Betrieb, mit eingeschalteten „Erweiterten Einstellungen“. Zuerst steht dort die Aufzeichnung von Mails.
- Der Proxy für Zertifizierungsstellen steht unter Einstellungen → S/MIME, ebenfalls unter „Erweiterte Einstellungen“. Ein Knopf speichert und prüft die Verbindung.
- Das Labor zu ausgehenden Kopfzeilen und der Selbsttest der Signaturverarbeitung sind entfallen. Die Einstellung „Mailformat für castle.cloud“ aus dem Labor bleibt unter „Diagnose“.

**Zu tun:** Nichts.

## v1.17.115 — 2026-12-23 — Einstellungen neu geordnet

- Die Reiter heißen jetzt Allgemein, Signatur, S/MIME, Mailfluss, Lizenz & Konto, Betrieb und Einrichtung. Mit „Hybrid-Nutzer einbeziehen“ kommt „Exchange lokal“ dazu, mit allem für einen Exchange-Server im eigenen Haus. Den Haken findest du unter Mailfluss.
- „Erweitert“ und „Update & Backup“ gibt es nicht mehr. Update, Backup, Wartungsmodus, Bypass-Wächter, Neustart, Protokollierung und Diagnose stehen unter Betrieb. Den Schutz von Port 25, Hosts-Einträge und Feinheiten der Zustellwege findest du unter Mailfluss; dort stehen nur noch die, die im gewählten Rückweg wirken.
- Warteschlange und DMARC sind eigene Reiter unter Protokolle.
- Der Zertifikatsbezug und das eigene DigiCert-Konto stehen unter S/MIME, der Gateway-Name unter Allgemein, die Korrektur für Lexware-Mails unter Signatur, die Sende-Identitäten auf der Seite SMTP-Relay.
- Der Schalter „Erweiterte Einstellungen“ gilt für alle Seiten zugleich. Auf den meisten Reitern steht daneben, wie viele verborgene Einstellungen vom Standard abweichen.
- Benachrichtigungen: Empfänger und Absender speicherst du mit einem Knopf, die Haken für einzelne Ereignisse sofort. Die drei Meldungen zu S/MIME-Zertifikaten sind ein Haken; deine bisherige Auswahl bleibt, bis du ihn änderst.
- Das Gateway sieht einmal am Tag bei GitHub nach einer neuen Fassung und zeigt sie unter „Offene Aufgaben“. Angaben über dein Gateway gehen dabei nicht hinaus, eingespielt wird nichts von selbst. Abschalten kannst du das unter Einstellungen → Betrieb.
- Die Fassungsnummer in der Fußzeile führt zu „Was ist neu?“.

**Zu tun:** Nichts. Alte Adressen und Lesezeichen leiten weiter.

## v1.17.114 — 2026-12-23 — Übersicht auf dem Telefon: Zahlentabelle passt in die Breite

- Mit S/MIME- oder Fehlerzeilen und großen Zahlen war die Tabelle „Mails“ auf dem Telefon breiter als der Bildschirm. Lange Wörter werden jetzt getrennt.

**Zu tun:** Nichts.

## v1.17.113 — 2026-12-23 — Outlook-Add-in: Banner und Disclaimer passen immer zur Mail

- Ändern sich beim Schreiben Empfänger oder Absender, passt das Add-in auch Banner und Disclaimer an. Hast du in den Signaturbereich geschrieben, bleibt dein Text stehen. Auf dem Handy kann Outlook ihn dabei ersetzen.
- Wählst du im Add-in von Hand eine andere Signatur, kommen Banner und Disclaimer mit.
- Beginnt oder endet eine Kampagne zwischen Schreiben und Senden, trägt die Mail nur noch einen Banner, sofern das Gateway Banner anfügt. Bisher waren es zwei.
- Antworten gingen ohne Signatur hinaus, wenn das Add-in keine eingesetzt hatte und „wieder einfügen“ aus war. Jetzt hängt das Gateway sie an.
- Mails im Nur-Text-Format tragen Banner und Disclaimer nicht mehr doppelt.
- Betriebsart „Nur Add-in“: Über Banner und Disclaimer in internen Mails entscheidet allein die Auswahl unter Einstellungen → Signatur → Interne Mails.

**Zu tun:** Klassisches Outlook einmal beenden und neu starten, damit es den neuen Add-in-Code lädt. In der Betriebsart „Nur Add-in“ prüfe die Auswahl unter Interne Mails. Neu hochladen musst du kein Add-in.

## v1.17.112 — 2026-12-23 — Relay-Statistik in der Übersicht, genauer gezählt

- Bei eingeschaltetem SMTP-Relay stehen Kacheln und Ranglisten in der Übersicht statt auf der Relay-Seite. Dort wählst du den Zeitraum für die Zahlen je Gerät in der Karte „Geräte“.
- Als angenommen zählt nur Post, die das Gateway quittiert hat. Eine Mail, die erst nach einer Wiederholung durchging, stand bisher zweimal da. „Letzte 7 Tage“ gilt auf die Stunde genau statt nach ganzen Tagen. Die Zahlen können dadurch niedriger ausfallen als bisher und stimmen mit denen des EXO SMTP Relay überein.
- Geräte aus dem eigenen Netz, die nicht eingetragen sind und ohne TLS senden, erscheinen jetzt unter „Abgewiesen“ und lassen sich übernehmen. Abgewiesen werden sie wie bisher.

**Zu tun:** Nichts.

## v1.17.111 — 2026-12-23 — Mails suchen, Übersicht auf das Wichtige gekürzt

- Protokolle → Mails: Du suchst einzelne Mails nach Absender, Empfänger, Betreff, Zeitraum und Ergebnis. Das bisherige Protokoll steht daneben im Reiter „Technisches Protokoll“. Die Zahlen der Übersicht führen direkt zu den passenden Mails.
- Übersicht: Wartende Mails und Speicherplatz stehen oben, Technik unter „Technische Details“. Die Zeile „Selbstprüfung“ fasst geprüfte Mails, Mails ohne Ergebnis und verhinderte doppelte Signaturen zusammen.
- Meldungen: Alles zur Warteschlange steht in einem Band. Ab drei Meldungen klappt der Rest zu.
- Findet „Auf Updates prüfen“ eine neue Fassung, steht sie danach unter „Offene Aufgaben“.
- Die Ergebnisse im Mailprotokoll sind ausgeschrieben, zum Beispiel „Mit S/MIME signiert“. Die Anmeldeseite zeigt kein Menü mehr und sagt, womit du dich anmeldest.

**Zu tun:** Nichts. Bei einem sehr großen Mailprotokoll dauert der erste Start einige Sekunden länger.

## v1.17.110 — 2026-12-23 — Postfächer, Abwesenheit und Seiten für Mitarbeiter aufgeräumt

- Postfächer: Die Liste zeigt die wichtigsten Spalten und nennt „Abweichungen“ von der Vorgabe. Die übrigen Vorlagen eines Postfachs öffnest du mit „Bearbeiten“, alle Spalten mit „Erweiterte Einstellungen“. Auf dem Telefon passt die Liste in die Breite.
- Postfächer → Aktionen: Du wählst „alle Treffer“ oder „diese Seite“ und die Aktion, siehst zuerst die Zahl der Änderungen und bestätigst. Das gilt dann sofort, auch für „diese Seite“.
- Postfächer: „Aktualisieren“ ersetzt „Postfächer laden“ und „Status aktualisieren“. Das Statusfenster sagt zuerst, ob alles in Ordnung ist. Vorgaben, Gruppen und Selbstbedienung haben eigene Karten.
- Abwesenheit: Seltenes steht unter „Erweiterte Einstellungen“. Fehlt eine Berechtigung, erscheint sie von selbst.
- Outlook, „Signatur einfügen“: Das Ansehen einer Vorlage ändert die Mail nicht mehr. Eingefügt wird mit dem Knopf.
- Outlook und /self: „Signieren und Verschlüsseln“ hat einen gemeinsamen Schalter für die Hinweise beim Schreiben.

**Zu tun:** Nichts.

## v1.17.109 — 2026-12-23 — Einrichtung: ein Schritt nach dem anderen

- Die Schritte sind durchgehend nummeriert. Offen ist nur der nächste, erledigte öffnest du mit „Ändern“. App-Pool und Key Vault stehen am Ende unter „Optional, später“.
- Die Betriebsart wählst du vor dem Zertifikat. Jede Karte sagt, wann sie passt.
- „Einrichtung abschließen“ prüft zuerst die Betriebsbereitschaft und nennt, was noch fehlt. Mit dem Standard-Passwort geht der Abschluss nicht mehr. Abgeschlossene Installationen bleiben abgeschlossen.
- Den öffentlichen Namen trägst du nur noch unter „Öffentlicher Hostname“ ein. Zertifikat und Add-ins verwenden ihn, auch wenn du das Gateway gerade unter einem internen Namen geöffnet hast.

**Zu tun:** Nichts.

## v1.17.108 — 2026-12-23 — S/MIME-Seiten: Ablauf auf einen Blick, klare Wege zum Zertifikat

- Die Liste unter S/MIME zeigt je Postfach, bis wann das Zertifikat gilt. Postfächer, bei denen etwas zu tun ist, stehen oben.
- Zu jedem Bezugsweg steht ein Satz, was er kostet und ob Empfänger dem Aussteller erst vertrauen müssen. Testserver und das eigene DigiCert-Konto findest du unter „Erweiterte Einstellungen“. Ein eingestellter Weg bleibt.
- Bezugsweg und Schalter je Postfach speichern sofort. Bevor eine automatische Erneuerung Geld kostet, fragt das Gateway nach. „Massenoperation“ heißt jetzt „Zertifikate für mehrere Postfächer bestellen“.
- Einstellungen → S/MIME beginnt mit Zertifikat, Schlüsselablage, Signieren und Portal. Betreff-Vermerke, die Kürzel im Betreff, Schlüsseltyp, Regeln und Aussteller stehen unter „Erweiterte Einstellungen“.
- Firmenname und Logo stehen direkt beim Portal. Die Seiten für Empfänger und Postfachinhaber nennen die Firma, ohne Eintrag nennt das Portal den Namen des Gateways.
- „Signatur beim Senden noch einmal prüfen“ steht jetzt unter Einstellungen → Signatur → Erweiterte Einstellungen.

**Zu tun:** Nichts.

## v1.17.107 — 2026-12-23 — Signatur-Editor leichter zu bedienen

- „Neue Vorlage“ beginnt mit einem fertigen Beispiel, das du anpasst: „Mit Logo“, „Kompakt“ oder „Minimal“, auch für Banner und Disclaimer. „Leer“ gibt es weiter.
- Die Felder heißen Position, Abteilung und Firma statt jobTitle, department und companyName. Gespeicherte Vorlagen ändern sich dadurch nicht.
- Neue Bausteine stehen gleich offen da. Seltenes wie „Anzeigen wenn“ liegt unter „Weitere Einstellungen“, „Signatur einrahmen“ am Ende der Bausteinliste. Beim Baustein „Logo / Bild“ wählst du direkt eine Datei oder gibst eine Internetadresse an.
- Im Kopf steht, wer die Vorlage benutzt. Duplizieren, Umbenennen, Importieren, Exportieren und Löschen findest du unter „Weitere Aktionen“.
- Die Rückfrage vor dem Löschen zeigte bei Gruppen-Richtlinien ein „?“ statt des Namens.

**Zu tun:** Nichts.

## v1.17.106 — 2026-12-23 — Ausfallschutz und SMTP-Relay klarer aufgebaut

- EXO-Ausfallschutz hat zwei Reiter: „Ernstfall“ mit Ausrufen, Bereitschaft und Zurückspielen, „Vorbereiten“ mit der Einrichtung in nummerierten Schritten. Ist der Notfall ausgerufen oder die Kopie gesperrt, öffnet sich „Ernstfall“ von selbst, und die Passphrase gibst du dort ganz oben ein.
- Fehlt nach einer Störung noch Post in Exchange, steht das über den Reitern, mit einem Link zum Zurückspielen. Greylisting, Grenzwerte und Abweichungen je Gruppe stehen unter „Erweiterte Einstellungen“.
- SMTP-Relay: Auf die Statistik folgt gleich die Geräteliste. Geräte kommen über „Gerät hinzufügen“ oder „Geräte automatisch erkennen“ (bisher „Lernmodus“) dazu, „Speichern“ steht unter der Tabelle.

**Zu tun:** Nichts.

## v1.17.105 — 2026-12-23 — Einstellungen → Signatur übersichtlicher

- „Webseite der Firma“ und „Rein interne Mails auch signieren“ stehen jetzt in der Grundeinstellung. Die Auswahl für Banner und Disclaimer in internen Mails erscheint, sobald das Gateway interne Mails signiert.
- Eigene Variablen, abweichende Angaben für einzelne Personen und die Liste aller Variablen findest du unter „Erweiterte Einstellungen“. Die Liste nennt jede Angabe mit deutschem Namen.
- Der Schutz vor doppelten Signaturen und die Kopfzeile gegen Mailschleifen stehen dort unter „Technik und Fehlersuche“. Der Name der Kopfzeile ist nur noch zu sehen, ein eigener Name gilt weiter.

**Zu tun:** Nichts.

## v1.17.104 — 2026-12-23 — Outlook-Add-ins direkt aus dem Gateway hochladen

- Einstellungen → Einrichtung → Outlook Add-in hat den Knopf „Add-ins hochladen“. Fehlende Add-ins lädt das Gateway hoch und weist sie allen Benutzern zu. Vorhandene bringt es auf die neue Fassung, auch wenn du sie früher von Hand hochgeladen hast. Die Zuweisung bleibt dabei.
- Du meldest dich jedes Mal mit einem Code als globaler Administrator an. Das Gateway speichert diese Anmeldung nicht. Microsoft zeigt dabei sein eigenes Werkzeug für Add-ins an, nicht das Gateway.
- Der Weg von Hand im Admin Center bleibt. Du brauchst ihn, wenn eine Richtlinie für bedingten Zugriff die Anmeldung mit Code sperrt. Die Teams-App lädst du weiter als Paket hoch.

**Zu tun:** Nichts.

## v1.17.103 — 2026-12-23 — Fehler in der Oberfläche behoben, Key Vault im Modus „Strikt“ ohne Ausnahme

**S/MIME-Schlüssel**
- Modus „Strikt“ im Azure Key Vault: Scheiterte erst der Aufruf zum Signieren, signierte das Gateway mit einer lokalen Kopie, falls noch eine da war. Jetzt geht die Mail unsigniert hinaus, wie der Modus es zusagt.
- Beim Wechsel des Schlüsselpassworts wird auch die Kopie aus der Key-Vault-Migration (`key.pem.bak`) umgestellt. Bisher behielt sie das alte Passwort und wäre bei einem Ausfall des Key Vault nicht lesbar gewesen. Die Postfachprüfung meldet eine unlesbare Kopie.
- Freigegebene Aussteller stehen jetzt unter Einstellungen → S/MIME → Vertrauenswürdige Aussteller (Erweiterte Einstellungen) und lassen sich dort zurücknehmen. Bereits übernommene Zertifikate bleiben.
- Die Texte zu Azure Key Vault sagen je Modus, ob eine Kopie auf dem Gateway bleibt. „Fallback“ heißt jetzt „Mit Sicherung“, an der Einstellung ändert sich nichts.

**Signaturen und Kampagnen**
- Die Vorschau im Editor folgt dem Tippen, ohne zu speichern.
- Kampagnen zeigen, wie viele Postfächer sie erreichen, und bei keinem den Grund. Bisher stand dort nur „aktiv“.
- Umlaute und Leerzeichen in neuen Vorlagennamen werden umgeschrieben („Büro Wien“ wird zu „Buero_Wien“) statt entfernt.
- Leerer oder fehlerhafter Quelltext wird abgelehnt, die bisherige Fassung gilt weiter.
- Nachrichten an Postfachinhaber und externe Empfänger: Unbekannte Platzhalter werden beim Speichern abgelehnt. Bisher verschickte das Gateway dann ohne Hinweis den mitgelieferten Text.

**Einstellungen und Einrichtung**
- Mail-Routing: Alle Speichern-Knöpfe zeigen ungespeicherte Änderungen, und Speichern in einem Abschnitt verwirft keine Eingaben in anderen. Die Seite nennt den eingestellten Rückweg und welche Regeln damit wirken. Regeln mit dem Ziel „direkt“ sagen, wenn sie nicht wirken, weil „Selbst zustellen“ aus ist.
- Gateway-Name: Die Seite sagt jetzt, dass vorhandene Objekte in Exchange nicht umbenannt werden.
- Einrichtung: „Modus & Funktionen“ wird erst nach dem Speichern abgehakt. Der Add-in-Schritt zeigt vor der Anmeldung keinen Fehler mehr.
- Anbindung: Eine Anleitung zum Verbinden statt zweier widersprüchlicher. Bei Zahlung auf Rechnung wird kein Aufladen angeboten.
- Kopfleiste: Passen die Menüpunkte nicht in die Zeile, erscheint das Menüsymbol. Bisher waren Punkte abgeschnitten, auf Tablets und kleinen Notebooks fehlten sie ganz.
- Steht die Mailannahme auf Port 25, sagt das ein rotes Band mit Verweis auf das Protokoll. Bisher stand oben nur „offline“, obwohl die Oberfläche lief.
- Der Hinweis zu vollem Speicher führt dorthin, wo sich der größte Posten verkleinern lässt.
- Backup: Die Seite nennt, dass die Kopie des Ausfallschutzes samt noch nicht zurückgespielter Post nicht enthalten ist.
- Ausfallschutz: Im Notfall steht dort, ob der Direktversand eingerichtet ist. Felder erscheinen nur, wenn sie zutreffen.
- Erweitert: „Bei Graph-Fehlern über den SMTP-Smarthost zustellen“ und „Sende-Identitäten über Graph zustellen“ speichern sofort, ohne Knopf.
- Postfächer: Neue Vorgaben und Gruppen erscheinen sofort. Das Protokoll der Postfachprüfung nennt den Grund eines Fehlers.
- S/MIME-Seite: Die Liste der Portal-Nachrichten ist lesbar, Knöpfe bei wartenden Zertifikaten sind nicht mehr abgeschnitten. Die Rechteliste passt auf das Telefon.

**Zu tun:** Hast du unter Einstellungen → Mail-Routing Regeln mit dem Ziel „direkt“, sieh nach, ob dort „wirkt noch nicht“ steht. Meldet die Postfachprüfung „Kopie des Schlüssels nicht lesbar“, setze unter Einstellungen → S/MIME erst das alte und dann wieder das neue Schlüsselpasswort. Sonst ist nichts zu tun.

## v1.17.102 — 2026-12-23 — S/MIME: interne Exchange-Kopfzeilen nicht mehr im signierten oder verschlüsselten Teil

- Signierte Mails enthielten im signierten Teil alle Kopfzeilen, mit denen Exchange die Mail an das Gateway übergeben hat: Zustellweg, Tenant-Kennung, Spam-Bewertung und die alten DKIM- und ARC-Signaturen. Empfänger konnten sie im Quelltext lesen. Das galt für Schlüssel auf dem Gateway und in Azure Key Vault. Beim Verschlüsseln standen sie im verschlüsselten Teil, wenn die Mail nicht zugleich signiert war.
- Jetzt stehen dort nur noch die Angaben zu Inhalt und Kodierung und der Inhalt selbst. Absender, Betreff und die übrigen üblichen Angaben stehen wie bisher außen. Bereits verschickte Mails bleiben, wie sie sind.

**Zu tun:** Nichts. Neue Zertifikate sind nicht nötig, private Schlüssel waren nicht betroffen.

## v1.17.101 — 2026-12-23 — Falsche und missverständliche Texte berichtigt, Lesbarkeit im dunklen Design

- Portal: Statt „Ende-zu-Ende-verschlüsselt“ steht dort jetzt „Verschlüsselt gespeichert, wird erst in Ihrem Browser entschlüsselt“. Den Schlüssel erzeugt das Gateway. Das Datum der Nachricht erscheint in deutscher Schreibweise.
- S/MIME: Was bei einem fehlenden Empfängerzertifikat passiert, richtet sich im Text danach, ob das Portal eingeschaltet ist.
- Quelle der Bausteine: Setzt weder Gateway noch Add-in einen Baustein ein, sagt die Rückfrage das. Bisher stand dort „nur noch vom Add-in“.
- Vorschau: Die letzte Zeile der Signatur ist nicht mehr abgeschnitten. Die Begründung „keine Signatur“ nennt das eingestellte Schlüsselwort.
- Übersicht: Das Diagramm „Heute empfangen“ sagt, dass es nur S/MIME-Mails zählt. Der Hinweis zur gesperrten Zugriffsrichtlinie führt zu den Postfächern.
- Dunkles Design: Feldnamen im Baukasten und die Kopfzeile der Abwesenheitstabelle sind lesbar.

**Zu tun:** Nichts.

## v1.17.100 — 2026-12-23 — Fehler in Oberfläche, Tagesbericht und Kampagnen behoben

- Tagesbericht und Startmeldung kommen auch, wenn als Absender „Automatisch (erster Empfänger)“ eingestellt ist. Bisher blieben sie dann ohne Meldung aus.
- Der Tagesbericht kommt zur eingestellten Uhrzeit in der angezeigten Zeitzone. Bisher galt die Uhr des Containers, meist ein bis zwei Stunden später.
- Banner und Disclaimer: Wird eine benutzte Vorlage gelöscht, hängt das Gateway nichts an. Bisher setzte es an ihrer Stelle die Standardsignatur ein, die Signatur stand dann zweimal in der Mail. Beim Umbenennen ziehen Kampagnen mit, und vor dem Löschen steht, wo die Vorlage benutzt wird.
- Abwesenheit: Ließ sich der Stand eines Postfachs nicht laden, zeigte das Fenster „Bearbeiten“ die Werte des zuvor geöffneten, und „Speichern“ hätte sie ins falsche Postfach geschrieben. Jetzt bleibt „Speichern“ gesperrt, bis der richtige Stand da ist. Ein Zeitraum braucht außerdem Von und Bis.
- Kampagne mit einer gelöschten Zielgruppe: Beim Bearbeiten bleibt die Gruppe sichtbar, statt dass die Kampagne nach dem Speichern an alle geht.
- Portal: Mehr als fünf Anhänge werden mit einer Meldung abgewiesen. Bisher gingen die übrigen verloren, und der Empfänger las „Antwort gesendet“.
- „Zertifikat bestellen“ nimmt den Bezugsweg, der im Feld steht, auch wenn er noch nicht gespeichert war.
- Baukasten: Nach der Übernahme einer HTML-Vorlage überschreibt ein neuer Baustein nicht mehr den ersten.
- Kleinere Korrekturen: Das Fenster zur Warteschlange zeigt dieselbe Zahl wie die Kachel, „Alle übrigen Zertifikate“ lässt sich speichern, der Lizenzkauf schlägt die fehlende Zahl an Postfächern vor, ein toter Verweis auf der Seite SMTP-Relay ist berichtigt, die Postfachliste im Ausfallschutz erscheint auch ohne Messung des Platzbedarfs, und die Sammelknöpfe der Postfachliste heißen „Einschalten“ und „Ausschalten“.

**Zu tun:** Nichts.

## v1.17.99 — 2026-12-23 — Rückweg über Graph: alte DKIM-Signatur wird entfernt

- Schickt das Gateway eine bearbeitete Mail über Microsoft Graph zurück, entfernt es jetzt die DKIM- und ARC-Kopfzeilen von vor der Bearbeitung. Bisher blieben sie bei einem Teil der Mails stehen: Der Empfänger sah neben der gültigen Signatur eine zweite, ungültige. Bei den Rückwegen über SMTP und Port 587 war das schon so.
- Inhalt und S/MIME-Signatur der Mail ändern sich dadurch nicht.

**Zu tun:** Nichts.

## v1.17.98 — 2026-12-23 — Hybrid: mehrere Exchange-Organisationen an einem Tenant

- Unter *Einstellungen → Exchange lokal (EWS)* lassen sich weitere Exchange-Organisationen anlegen, jede mit eigener EWS-Adresse, eigenem Dienstkonto, eigener CA und eigenem Zugriffsbereich. Das ist für Tenants, deren Hybrid-Nutzer in getrennten lokalen Umgebungen liegen.
- Abwesenheit, Kalender, Zertifikatsbezug, Signatur in OWA (lokal), Regelprobe und Add-in nutzen für jedes Postfach die Organisation, in der es liegt. Das Gateway stellt sie über die Kennung des Postfachs (ExchangeGuid) fest, nicht über Adresse oder Domäne. Weist keine Organisation das Postfach nach oder mehrere, greift das Gateway nicht darauf zu und meldet es als Aufgabe.
- Ist eine Organisation nicht erreichbar, arbeiten die anderen weiter.
- Mit nur einer Exchange-Organisation ändert sich nichts.

**Zu tun:** Nichts.

## v1.17.97 — 2026-12-23 — S/MIME: gescheiterte Entschlüsselung wird immer erkannt

- Passt ein im Gateway abgelegter Schlüssel nicht zu seinem Zertifikat oder ist eine verschlüsselte Mail beschädigt, meldete OpenSSL in seltenen Fällen trotzdem Erfolg und lieferte unlesbare Daten. Die Mail wurde dann als entschlüsselt zugestellt, mit unbrauchbarem Inhalt.
- Das Gateway vergleicht jetzt vor dem Entschlüsseln Schlüssel und Zertifikat und prüft danach, ob eine lesbare Nachricht herausgekommen ist, auch bei Schlüsseln im Azure Key Vault. Sonst stellt es die Mail unverändert verschlüsselt zu und vermerkt den Fehler im Mailprotokoll.

**Zu tun:** Nichts.

## v1.17.96 — 2026-12-23 — Sicherheit: Herkunft von Anfragen und Tenant-Kennung strenger geprüft

- Schreibende Anfragen an die Oberfläche mit einer Anmeldesitzung brauchen eine Herkunftsangabe, wie jeder Browser sie mitschickt. Skripte, die mit Benutzername und Kennwort statt mit einer Sitzung arbeiten, sind nicht betroffen.
- Der Live-Protokollstrom trägt seine Zugangsmarke nicht mehr in der Adresse.
- Steht die Tenant-Kennung von Exchange Online mehrfach mit verschiedenen Werten im Kopf einer Mail, weist das Gateway sie ab wie Post aus einem fremden Tenant.

**Zu tun:** Nichts.

## v1.17.95 — 2026-12-23 — Sicherheit: strengere Prüfung von Adressen aus Zertifikaten und von Dateinamen

- Sperrlisten und Ausstellerzertifikate ruft das Gateway nur noch aus dem öffentlichen Internet ab, über http und https auf den Standard-Ports. Jede Weiterleitung wird neu geprüft.
- Liegt die Sperrliste einer eigenen Zertifizierungsstelle nur im internen Netz, gilt das Zertifikat als nicht prüfbar. Die Mail an diesen Empfänger geht dann über das Nachrichtenportal statt verschlüsselt. Im Protokoll steht „liegt nicht im öffentlichen Internet“.
- E-Mail-Adressen und Dateinamen aus Formularen, aus der Adresszeile und aus dem Konfigurationsimport werden geprüft, bevor daraus ein Speicherort wird. Unzulässige lehnt das Gateway ab.

Eine Aktualisierung auf diese Fassung ist empfohlen.

**Zu tun:** Nichts.

## v1.17.94 — 2026-12-23 — Benachrichtigungen: Speichern direkt am Feld

- Unter Einstellungen → Benachrichtigungen hat jeder Abschnitt seinen eigenen Speichern-Knopf direkt am Feld: Absender, Empfänger, Tagesbericht und Ereignisse. Bisher gab es einen gemeinsamen Knopf am Ende der Karte, am Telefon mehrere Bildschirme weiter unten. „Benachrichtigungen aktivieren“ speichert sofort.
- Hinzugefügte oder entfernte Empfänger lassen sich speichern. Bisher blieb der Knopf dabei gesperrt, ebenso nach dem Anlegen eines neuen Absenderpostfachs.
- Steht die gespeicherte Absenderadresse nicht in der Postfachliste, zeigt das Feld sie mit einem Hinweis an. Bisher stand dort fälschlich „Automatisch“.
- Das Absenderpostfach erscheint nicht mehr von selbst als Empfänger, wenn schon andere Empfänger eingetragen sind.

**Zu tun:** Nichts.

## v1.17.93 — 2026-12-23 — Update-Dienst: Ein unlesbarer Auftrag löst kein Update mehr aus

- Der Update-Dienst auf dem Host behandelte einen beschädigten Auftrag wie ein Update auf den Entwicklungsstand (Kanal main), auch wenn der Kanal Stabil gewählt war. Jetzt lehnt er ihn ab, ändert nichts und meldet das als Fehler in der Oberfläche.
- Die Oberfläche schreibt den Auftrag in einem Schritt, damit der Dienst ihn nie halb geschrieben liest.

**Zu tun:** Nichts.

## v1.17.92 — 2026-12-23 — Umbenannte Postfächer und Gruppen: Das Gateway zieht nach

- Benennst du das Benachrichtigungspostfach, einen Empfänger, das Postfach der Direktversand-Probe oder das Relaispostfach in Exchange um, übernimmt das Gateway die neue Adresse in seine Einstellungen, spätestens nach 45 Minuten. Es merkt sich dafür die feste Kennung aus Exchange.
- Die Adresse der Benachrichtigungsgruppe liest es alle sechs Stunden neu.
- „In EXO speichern“ und „Postfach anlegen“ finden die Gruppe und das Postfach auch nach einer Umbenennung. Bisher wurde nach dem ursprünglichen Namen gesucht und dann ein zweites Objekt angelegt.
- Ein Empfänger, der mit einer Alias-Adresse eingetragen ist, bleibt beim Speichern in der Gruppe. Lässt sich ein Empfänger nicht hinzufügen, sagt es die Meldung neben dem Knopf.

**Zu tun:** Nichts.

## v1.17.91 — 2026-12-23 — Neu erteilte Exchange-Rechte wirken sofort

- Nach „Fehlende Berechtigungen erteilen“ zeigte die Einrichtung ein neues Exchange-Recht schon als erteilt, das Gateway arbeitete aber bis zu 90 Minuten mit einem älteren Token ohne dieses Recht weiter. Port 587 lehnte in dieser Zeit mit `535 5.7.3` ab, und die Post nahm den Ersatzweg über Graph. Das Gateway holt sich jetzt sofort ein neues Token, wie bisher schon bei Graph-Rechten.

**Zu tun:** Nichts.

## v1.17.90 — 2026-12-23 — Eingeschränkter Zugriff: Postfach mit Alias-Adresse bleibt freigegeben

- Ist der Zugriff der App eingeschränkt und steht ein Postfach nur mit einer Alias-Adresse in den Einstellungen, etwa als Benachrichtigungspostfach, fiel es beim Abgleich jedes zweite Mal aus der Liste. Exchange sperrte danach den Zugriff, und das Gateway konnte aus diesem Postfach nichts mehr senden. Seit v1.17.88 läuft der Abgleich alle sechs Stunden, der Fehler trat dadurch laufend auf.
- Das Gateway führt jetzt immer die Hauptadresse und erkennt Aliase beim Abgleich. Lässt sich ein Mitglied nicht nachsehen, bleibt es drin.
- Die Aufgabe „Zugriffsbeschränkung der Gateway-App abgleichen“ erschien in diesem Fall auch dann, wenn das Postfach freigegeben war. Das ist behoben.

**Zu tun:** Nichts. Das Gateway gleicht die Liste nach dem Update selbst ab.

## v1.17.89 — 2026-12-22 — Blindkopie-Empfänger gehen in den Graph-Modi nicht mehr leer aus

- Exchange übergibt eine Mail mit Blindkopie in mehreren Teilen. Ging der erste Teil über Graph an alle aus der An-Liste, verwarf das Gateway die übrigen als schon erledigt, auch den mit der Blindkopie. Dieser Empfänger bekam die Mail nicht. Betroffen waren der Modus Graph und Graph++, wenn Port 587 nicht zustellen konnte.
- Das Gateway führt jetzt je Mail Buch, für wen Exchange sie angenommen hat. Ein Teil entfällt nur für diese Empfänger, alle anderen werden beliefert. Teile derselben Mail stellt es nacheinander zu.
- Bei einer Mail an einen Verteiler mit internen und externen Mitgliedern kann in diesen Fällen ein Mitglied die Mail doppelt bekommen. Das Gateway sieht nicht, wen Exchange über den Verteiler schon beliefert hat, und stellt im Zweifel zu.

**Zu tun:** Nichts weiter als das Update. In den Modi Graph und Graph++ empfiehlt es sich bald.

## v1.17.88 — 2026-12-22 — Zugriff der Gateway-App auf Postfächer einschränken

- Microsoft gibt Anwendungsrechte für den ganzen Tenant: Die App des Gateways darf damit auf jedes Postfach zugreifen. Unter *Einrichtung → Zugriff der App auf Postfächer* lässt sich das jetzt auf die Postfächer begrenzen, die das Gateway braucht, und ebenso wieder aufheben. Ab Werk bleibt es aus.
- Das Gateway zieht die Liste von selbst nach, etwa wenn du ein Postfach aktivierst, und prüft alle sechs Stunden, ob der Tenant noch dazu passt. Weicht er ab, erscheint eine Aufgabe.
- In der Liste stehen jetzt auch die Postfächer des Notbetriebs und der Probe des Direktversands. War die Einschränkung schon an, konnten beide dort bisher am Zugriff scheitern.

**Zu tun:** Empfohlen, nicht nötig: Schränke den Zugriff unter *Einrichtung → Zugriff der App auf Postfächer* ein. Bis Exchange das anwendet, vergehen 30 Minuten bis gut 3 Stunden.

## v1.17.87 — 2026-12-22 — Obergrenzen für Port 25 und 587

- Ein einzelnes Gerät oder ein fehlerhafter Absender konnte beliebig viele Verbindungen öffnen und beliebig viele Empfänger je Mail nennen. Jetzt gelten Obergrenzen: 1.000 Empfänger je Mail, 500 gleichzeitige Verbindungen, davon höchstens 100 je Adresse. Hinter einer eingetragenen Firewall oder einem vorgelagerten Gateway entfällt die Grenze je Adresse.
- Darüber lehnt das Gateway vorläufig ab, und der Absender versucht es erneut. Es geht keine Mail verloren. Der Tagesbericht nennt es, wenn eine Grenze erreicht wurde.
- Einstellbar unter *Erweitert → Obergrenzen für Port 25 und 587*, 0 schaltet eine Grenze ab.
- Absender- und Empfängeradressen mit Steuerzeichen weist das Gateway ab.

**Zu tun:** Nichts.

## v1.17.86 — 2026-12-22 — Update-Dienst: Schreiben in den Datenordner abgesichert

- Der Update-Dienst auf dem Host läuft als root und legt seinen Status im Datenordner ab, der dem Container gehört. Er folgte dort symbolischen Verweisen; aus einem übernommenen Container ließen sich so Dateien auf dem Host überschreiben. Jetzt ersetzt er einen Verweis, statt ihm zu folgen.
- Der Dienst übernimmt die Änderung mit dem nächsten Update selbst.

**Zu tun:** Nichts.

## v1.17.85 — 2026-12-22 — Beschädigtes HTML hält den Mailfluss nicht mehr auf

- Eine Mail mit sehr vielen nicht geschlossenen HTML-Tags konnte die Verarbeitung für längere Zeit blockieren, auch für andere Mails. Das Gateway erkennt solches HTML jetzt vorab und stellt die Mail unverändert zu, ohne Signatur. Im Protokoll steht sie als Fallback.
- War für so eine Mail Verschlüsselung verlangt, geht sie nicht hinaus, und der Absender bekommt eine Meldung.
- Auch das Webmail des Notbetriebs zeigt solche Mails ohne Verzögerung, dann als reinen Text.
- Große Mails mit vielen Bildern oder langen Verläufen sind nicht betroffen.

**Zu tun:** Nichts.

## v1.17.84 — 2026-12-22 — Modus SMTP: Post an nur-interne Microsoft-365-Gruppen kommt an

- Im Modus SMTP kam Post an Microsoft-365-Gruppen mit der Standardeinstellung „nur Absender aus der Organisation“ mit `550 5.7.193` zurück. Exchange wertet Post, die das Gateway per SMTP zurückgibt, als extern. Das Gateway gibt sie jetzt per Graph zurück, dann gilt sie als intern.
- Das Gateway liest dafür alle 45 Minuten, welche Gruppen so eingestellt sind. Eine neue Gruppe erkennt es nach höchstens einer Stunde. Am Connector und an den Gruppen ändert sich nichts.
- Scheitert Graph, geht die Post wie bisher über SMTP. Der Tagesbericht nennt beide Zahlen.
- Bekannte Einschränkung: Post aus einem geteilten Postfach an eine solche Gruppe kommt weiterhin zurück. Post von Geräten am SMTP-Relay ebenso, denn deren Absender ist nicht von Exchange bestätigt.
- Abschalten: *Erweitert → Post an Microsoft-365-Gruppen über Graph zustellen*.

**Zu tun:** Nichts.

## v1.17.83 — 2026-12-22 — Blindkopie bleibt in den Graph-Modi verdeckt

- In den Modi Graph und Graph++ konnte ein Blindkopie-Empfänger im An-Feld stehen und war damit für alle Empfänger sichtbar. Graph kennt keinen getrennten Umschlag, und das Gateway trug Empfänger ohne Kopfzeile unter „An“ ein. Sie stehen jetzt nur noch im Bcc-Feld.
- In Graph++ geht Post mit Blindkopie über Port 587. Dort sind Umschlag und Kopfzeilen getrennt, und die An-Liste bleibt vollständig.
- Der Modus SMTP war nicht betroffen.

**Zu tun:** Nichts weiter als das Update. In den Modi Graph und Graph++ empfiehlt es sich bald.

## v1.17.82 — 2026-12-22 — Graph++: Fehlende Rechte und Ersatzwege werden sichtbar

- Das Gateway prüft alle sechs Stunden, welche Rechte seine App hat, und meldet eine Aufgabe, wenn der eingestellte Modus ein Recht braucht, das fehlt. Nach einem Wechsel des Modus gilt das sofort. Bisher zeigte es nur die Abnahme.
- `SMTP.SendAsApp` gehört in Graph++ jetzt zu den geprüften Rechten. Damit stellt das Gateway Mails an interne und externe Empfänger zugleich über Port 587 zu; ohne das Recht nahm es still den Weg über Graph.
- Der Tagesbericht nennt in Graph++ immer, wie viel Post einen Ersatzweg nahm: beim Ablegen im Posteingang und bei gemischten Empfängern.

**Zu tun:** Nur im Modus Graph++: Erscheint die Aufgabe „Fehlende Berechtigungen der Gateway-App erteilen“, melde dich über *Einrichtung → Fehlende Berechtigungen erteilen* einmal als Administrator an.

## v1.17.81 — 2026-12-22 — Postfächer in den Vorschauen suchen, Felder mit Namen

- Richtlinienergebnis, Was-wäre-wenn-Vorschau und Vorlagen-Editor: Bei mehr als 15 Postfächern steht über der Auswahl ein Suchfeld für Name oder Adresse.
- Alle Auswahlfelder tragen einen Namen. Im Vorlagen-Editor führt ein Klick auf die Beschriftung ins Feld, und Vorleseprogramme nennen sie.

**Zu tun:** Nichts.

## v1.17.80 — 2026-12-22 — Kleine Verbesserungen an Oberfläche und Anzeige

- Übersicht: Die Zeile „TLS / Let's Encrypt“ führt mit einem Klick zum TLS-Zertifikat und seiner Erneuerung.
- DKIM: Der Tag, ab dem ein alter DNS-Eintrag gelöscht werden kann, richtet sich nach der eingestellten Zeitzone.
- Die Oberfläche bleibt bedienbar, während die Prüfung der Graph-Verbindung, die Prüfung der Anmeldung oder die Suche nach Entra-Nutzern auf Microsoft wartet.
- Neu in den Hintergründen: was `550 5.7.708` bedeutet und was du tun kannst.

**Zu tun:** Nichts.

## v1.17.79 — 2026-12-22 — Sicherheit: Einrichtungsseite nicht für Self-Service-Nutzer

- Wer nur den Self-Service nutzen darf, wird von der Einrichtungsseite auf seine eigene Seite geleitet. Bisher war sie für angemeldete Self-Service-Nutzer lesbar, mit Kennungen von Tenant und App, aber ohne Geheimnisse. Ändern konnten sie dort nichts.

**Zu tun:** Nichts.

## v1.17.78 — 2026-12-22 — Sicherheit: Portal-Codes und Herkunftsprüfung

- Portal: Je Nachricht lassen sich höchstens zehn Zugangscodes in 24 Stunden anfordern. Jeder Code erlaubt wie bisher fünf Versuche.
- Schreibende Anfragen ohne nachvollziehbare Herkunft (`Origin: null`) weist die Verwaltungsoberfläche ab.
- Anbindung an den Hub: Beim Verbinden zeigt das Gateway einen Prüfcode. Er muss mit dem auf der Bestätigungsseite übereinstimmen.

**Zu tun:** Nichts.

## v1.17.77 — 2026-12-22 — Sicherheit: Post von außen mit eigener Absenderadresse

- Eine Mail, die Exchange von außen angenommen hat, gilt auch dann als Post von außen, wenn sie eine Adresse der eigenen Organisation als Absender trägt. Bisher entschied allein die Adresse: Kam solche Post mit S/MIME ans Gateway, behandelte es sie wie Post des eigenen Postfachs. Jetzt wird sie beim Empfänger abgelegt und nie als das Postfach neu versandt.
- Fällt sie zusätzlich durch die Echtheitsprüfung von Exchange, wartet sie in der Warteschlange mit dem Grund „Absender nicht bestätigt“. Du entscheidest dort, ob sie zugestellt oder gelöscht wird; eine automatische Wiederholung gibt es nicht. Eine Aufgabe weist darauf hin.
- Der Tagesbericht nennt die Zahl solcher Mails, auch wenn sie null ist.

**Zu tun:** Zeitnah aktualisieren. Sendet ein externer Dienst signierte Mails mit eurer Domäne, richte SPF und DKIM für ihn ein, sonst werden sie angehalten.

## v1.17.76 — 2026-12-22 — Lizenzkauf erst nach Zustimmung zur geltenden Fassung

- Lizenz kaufen, Menge ändern und Zahlungsweise ändern setzen jetzt auch die Zustimmung zur geltenden Fassung der Hub-Nutzungsbedingungen voraus. Bisher genügte die Lizenzbedingungen-Ergänzung. Laufende Lizenzen, ihre Verlängerung, die Kündigung und der Mailfluss bleiben unberührt.

**Zu tun:** Nichts.

## v1.17.75 — 2026-12-22 — Azure DNS einrichten: Zone in einem anderen Tenant

- „Azure DNS einrichten“ funktioniert auch, wenn die DNS-Zone in einem anderen Tenant liegt als das Konto, mit dem du dich anmeldest. Tenant-ID oder Domäne lassen sich dafür eintragen; Microsoft fragt dort beim ersten Mal nach der Zustimmung. Findet sich keine passende Zone, schlägt die Einrichtung die übrigen Tenants deines Kontos vor.
- Scheitert ein Schritt, nennt die Oberfläche jetzt den Grund, etwa eine fehlende Rolle oder die fehlende Zustimmung eines Administrators. Bisher stand dort bei vielen Fehlern nur „HTTP 404“ oder „HTTP 502“.

**Zu tun:** Nichts. Voraussetzungen und Ablauf stehen in der [Anleitung zu Azure DNS](docs/azure-dns.md).

## v1.17.74 — 2026-12-22 — Self-Service: Zeiten im Portal-Verlauf, Vorbereitung der neuen Add-ins

- Der Verlauf der eigenen Portal-Nachrichten zeigt die Zeiten in der eingestellten Zeitzone des Gateways statt in der des Browsers.
- Die neue Aufteilung der Outlook-Add-ins ist vorbereitet, aber noch nicht eingeschaltet. An den Manifesten ändert sich mit dieser Fassung nichts.

**Zu tun:** Nichts.

## v1.17.73 — 2026-12-22 — Hub-Nutzungsbedingungen 3.1

- Ziffer 10.3 beschreibt die Bezahlung von Zertifikaten, wie sie gilt: Einzug bei der Bestellung, vorhandenes Guthaben wird zuerst verbraucht, ein Guthaben im Voraus ist nicht nötig. Angebundene Gateways bekommen die neue Fassung vom Hub, sobald sie dort gilt.

**Zu tun:** Gateways mit Anbindung an den Hub: der neuen Fassung zustimmen, sobald der Hinweis erscheint. Bis dahin sind neue kostenpflichtige Vorgänge gesperrt; der Mailfluss läuft weiter.

## v1.17.72 — 2026-12-22 — Self-Service: Verlauf der eigenen Portal-Nachrichten

- Wer eine verschlüsselte Nachricht über das Portal gesendet hat, sieht auf seiner Self-Service-Seite, was damit geschehen ist: Benachrichtigung, Abruf, Antwort, Löschung. Angezeigt werden nur die Nachrichten des eigenen Postfachs. Die Karte erscheint, sobald es welche gibt. Bisher sah den Verlauf nur die Verwaltung.

**Zu tun:** Nichts. Voraussetzung ist, dass Self-Service eingeschaltet ist.

## v1.17.71 — 2026-12-22 — Rechtstexte: Es gilt die Fassung des Hubs

- Ist das Gateway am EXO Signature Hub angebunden, fragt es alle sechs Stunden ab, welche Fassungen der Rechtstexte gelten, und zeigt deren Text. Eine neue Fassung erscheint damit als Banner und Aufgabe, ohne dass du aktualisieren musst. Bis zur Zustimmung sind neue kostenpflichtige Vorgänge gesperrt, der Mailfluss läuft weiter.
- Übertragen wird bei der Abfrage nichts über dein Gateway oder deine Postfächer. Ein Text wird nur übernommen, wenn er zu der Prüfsumme passt, die der Hub nennt.
- Ohne Anbindung fragt das Gateway nichts ab, dort gilt der mit dem Gateway ausgelieferte Stand.

**Zu tun:** Nichts.

## v1.17.70 — 2026-12-22 — Preisliste: Bezahlung bei der Bestellung, neue Fassung als Hinweis

- Die Preisliste 1.6 beschreibt in Abschnitt 3 die Bezahlung von Zertifikaten, wie sie gilt: Einzug bei der Bestellung, vorhandenes Guthaben wird zuerst verbraucht. Ein im Voraus aufgeladenes Guthaben ist nicht nötig.
- Erscheint eine neue Preisliste, zeigt das Gateway ein blaues Banner und die Aufgabe „Neue Preisliste ansehen“. „Ansehen“ öffnet den Text, „Gelesen“ erledigt die Aufgabe. Zustimmen musst du nicht. Auf neuen Installationen erscheint der Hinweis erst bei der nächsten Fassung.

**Zu tun:** Nichts. Die Aufgabe erscheint nach dem Update für die Preisliste 1.6.

## v1.17.69 — 2026-12-22 — Portal: Benachrichtigungen und Antworten sind nachweislich zugestellt

- Scheitert die Benachrichtigung an den Empfänger, versucht es das Gateway rund zwei Stunden lang erneut. Danach zieht es die Nachricht zurück, informiert den Absender und legt eine Aufgabe an. Bisher galt die Nachricht als zugestellt, obwohl der Empfänger nichts von ihr erfuhr.
- Antwortet der Empfänger im Portal, bleibt der Inhalt gespeichert, bis die Mail im Postfach des Absenders belegt ist: durch die Annahme von Exchange oder durch Nachlesen im Postfach. Lässt sie sich nicht belegen, erscheint eine Aufgabe, und du kannst sie erneut senden. Bisher genügte die Annahme durch Microsoft Graph.
- Hat der Empfänger eine Nachricht drei Tage vor Ablauf nicht geöffnet, bekommt der Absender eine Warnung. Den Text änderst du wie die übrigen unter Signaturen.
- S/MIME → Secure Message Portal zeigt je Nachricht den Verlauf: Benachrichtigung, Zugangscodes, Abrufe, Antwort, Löschung. IP-Adressen werden nicht gespeichert. Abgelaufene und widerrufene Nachrichten lassen sich einblenden.
- Adressen, Betreff und Verlauf beendeter Nachrichten werden nach der Aufbewahrungsfrist des Mailprotokolls gelöscht. Bisher blieben Adressen und Betreff unbefristet stehen.

**Zu tun:** Nichts. Beim ersten Aufräumen nach dem Update entfernt das Gateway alte Einträge jenseits der Frist.

## v1.17.68 — 2026-12-22 — SMTP-Relay: Kacheln und Zahlen zu TLS, Ziel und Ablehnungen

- Oben auf der Seite SMTP-Relay stehen Kacheln wie im EXO SMTP Relay: angenommen, davon mit TLS, davon nach außen, abgelehnt, Geräte, abgewiesene Geräte. Sie gelten für den gewählten Zeitraum.
- Die Geräteliste zählt je Gerät, wie viele Mails mit TLS und im Klartext kamen, wie viele nach innen und außen gingen und wie viele abgelehnt wurden. Bisher stand dort nur, ob die letzte Mail verschlüsselt war. Für Sende-Identitäten (Port 587) gibt es TLS, Klartext und Ablehnungen je Anmeldung.
- Das Protokoll der Seite zeigt je Mail, ob sie mit TLS oder im Klartext eingeliefert wurde.
- Gezählt wird ab dem Einspielen. Reicht der Zeitraum weiter zurück, nennt die Seite den ersten erfassten Tag.

**Zu tun:** Nichts.

## v1.17.67 — 2026-12-22 — Preisliste 1.6: Zertifikate mit einem und zwei Jahren Laufzeit

- Die Preisliste nennt für S/MIME-Zertifikate von Certum beide Laufzeiten mit Preis: 12,90 € für ein Jahr, 19,90 € für zwei Jahre, jeweils netto. Die Preise stehen unter Vorbehalt, maßgeblich ist der Katalog. Bisher stand dort nur ein Hinweis auf ihn.
- Der Verweis auf den Katalog ist anklickbar und führt direkt zu Einstellungen → Anbindung & Lizenzen → Zertifikatsbezug.

**Zu tun:** Nichts. Die Preisliste dient der Information, eine Zustimmung ist nicht nötig.

## v1.17.66 — 2026-12-22 — Neue Bedingungen für den Zertifikatsbezug erscheinen als Banner

- Gilt am Hub eine neue Fassung der Bedingungen für den Zertifikatsbezug, zeigt das Gateway auf jeder Seite ein Banner und legt die Aufgabe „Geänderten Vertragsbedingungen zustimmen“ an. „Lesen und zustimmen“ öffnet den Text, zugestimmt wird direkt dort. Bisher fiel eine neue Fassung erst auf, wenn eine Bestellung oder automatische Erneuerung abgelehnt wurde, und die Zustimmung stand nur unter Einstellungen → Anbindung & Lizenzen.
- Das Gateway fragt beim Start und danach alle sechs Stunden nach. Zugestimmt wird nur dem Text, der im Fenster stand: Erscheint dazwischen eine neue Fassung, bittet es, die Seite neu zu laden.

**Zu tun:** Nichts. Ist eine neue Fassung offen, erscheint das Banner von selbst.

## v1.17.65 — 2026-12-22 — Gesendete Elemente: es bleibt genau eine Fassung

- Gibt das Gateway eine Mail per Graph an Exchange zurück, legt Exchange beim Absender eine zweite Kopie an. Entfernt wurde sie nur bei unsignierter interner Post oder wenn „Signatur auch in Gesendete Elemente schreiben“ eingeschaltet war. In den übrigen Fällen standen beide in „Gesendete Elemente“. Jetzt entfernt das Gateway die zweite Kopie immer, auch bei unverändert weitergegebener Post und bei Mails aus der Warteschlange.
- Der Schalter (Einstellungen → Signatur) heißt jetzt „In Gesendete Elemente die Fassung mit Signatur behalten“ und bestimmt nur noch, welche Fassung bleibt. Aus, wie in der Vorgabe: das Original ohne Signatur. Von verschlüsselten Mails bleibt immer eine lesbare Fassung.
- Das betrifft Graph-only und Graph++. Bereits vorhandene doppelte Mails bleiben stehen.

**Zu tun:** Nichts.

## v1.17.64 — 2026-12-22 — Nachrichten an Postfachinhaber: berichtigte Texte kommen auf jeder Anlage an

- „Standard wiederherstellen“ und Speichern ohne Änderung legten eine Kopie des damaligen Textes an. Ab dann galt die Kopie, spätere Verbesserungen kamen nicht an. Ein Beispiel ist die Ankündigung eines Zertifikats, die noch zum Klick auf den Bestätigungslink aufforderte, obwohl das Gateway selbst bestätigt. Beides lässt jetzt keine Kopie mehr zurück.
- Beim Start weichen solche unveränderten Kopien und werden im Datenverzeichnis unter `vorlagen-alt` gesichert. Selbst angepasste Texte bleiben unberührt.
- Wurde der mitgelieferte Text seit deiner Anpassung überarbeitet, sagen es der Editor und eine Aufgabe. Dein Text gilt weiter, bis du ihn änderst.

**Zu tun:** Nichts. Erscheint die Aufgabe „Eigene Nachrichtentexte prüfen“, öffne die genannte Vorlage, prüfe den Text und speichere ihn.

## v1.17.63 — 2026-12-22 — Signierte und verschlüsselte Post von außen behält ihre Kopfzeilen

- Nimmt das Gateway bei eingehender Post die S/MIME-Hülle ab, bleiben jetzt alle Kopfzeilen der Mail erhalten: der Zustellweg, das Prüfergebnis von Exchange und die Kennzeichen automatischer Post. Bisher blieben nur zwölf. Der Zustellweg war danach nicht mehr nachvollziehbar, und die Abwesenheitsantwort des Gateways erkannte Rundschreiben und Listenpost nicht, wenn sie signiert waren.
- Sicherheit: Als Absender gilt immer der der äußeren Mail, den Exchange geprüft hat und gegen den das Gateway das Zertifikat prüft. Bisher konnte ein anderer Absender im signierten Inhalt ihn in der Anzeige ersetzen. Der Vermerk „signiert von …“ im Betreff nannte auch dann den Namen aus dem Zertifikat.

**Zu tun:** Nichts. Aktualisiere bald, wenn S/MIME für eingehende Post eingeschaltet ist.

## v1.17.62 — 2026-12-22 — S/MIME: Felder wechseln sofort mit dem Bezugsweg

- Wählst du bei einem Postfach einen anderen Bezugsweg, erscheinen die passenden Felder sofort: Portal-Adresse und Upload-Link beim manuellen Bezug, „Automatisch erneuern“ bei Wegen, die selbst bestellen. Bisher wechselten sie erst nach dem Speichern und Neuladen.
- Der Abschnitt „Lifecycle / Auto-Enroll-Einstellungen“ heißt jetzt „Bezug und Erneuerung“.

**Zu tun:** Nichts.

## v1.17.61 — 2026-12-22 — Hub-Fehler nennen den wirklichen Grund

- Lehnt der Hub eine Anfrage ab und nennt einen Grund, zeigt das Gateway ihn an. Bisher stand bei Bestellungen, beim Kontostatus und beim Support-Upload immer „Nicht freigegeben/ungültiger Key“, auch wenn etwa nur eine Zustimmung veraltet oder das Konto gesperrt war.
- Fehlt die Zustimmung zu den Nutzungsbedingungen oder ist sie veraltet, steht der Weg dabei: Einstellungen → Anbindung & Lizenzen → „Nutzungsbedingungen akzeptieren“.

**Zu tun:** Nichts.

## v1.17.60 — 2026-12-22 — S/MIME: der Bestellknopf heißt überall „Zertifikat bestellen“

- Bei Postfächern mit Zertifikat hieß derselbe Knopf „Auto-Enroll“. Er ist auch nicht mehr ausgegraut, wenn der Bezugsweg nicht selbst bestellen kann: Ein Klick öffnet die Einstellungen des Postfachs, dort wählst du den Weg.
- Der Hinweis auf ablaufende Zertifikate ohne automatische Erneuerung nennt jetzt diesen Knopf.

**Zu tun:** Nichts.

## v1.17.59 — 2026-12-22 — Zertifikats-Mails: auch bei später Bestätigung vollständig ersetzt

- Das Gateway ersetzt die Mails der Zertifizierungsstelle durch eine eigene Erfolgsmail und sucht sie jetzt ab der Bestellung. Bisher begann die Suche 15 Minuten vor der Bestätigung: Kam die Bestätigung später, etwa weil die Einwilligung zunächst fehlte, blieben die Mails im Posteingang liegen. Das gilt für Bestellungen über den Hub und über CASTLE.
- Auch in einem vollen Posteingang werden sie gefunden. Entfernt wird weiterhin nur, was zur Referenz der eigenen Bestellung und zum Absender der Zertifizierungsstelle passt.

**Zu tun:** Nichts. Liegen gebliebene Mails früherer Bestellungen kannst du löschen.

## v1.17.58 — 2026-12-22 — Postfach-Status: läuft das Verfassen-Add-in, und wie schnell startet es?

- Beim Verfassen-Add-in steht jetzt zuerst, was zählt: „Add-in läuft, Code aktuell, Startzeit 850 ms“. Die Startzeit reicht vom Öffnen der Mail im Add-in bis zum Abruf der Signatur, samt Anmeldung.
- Eine Warnung erscheint, wenn das Add-in in diesem Postfach zuletzt abgebrochen ist oder zehn Sekunden und länger zum Starten braucht.

**Zu tun:** Nichts. Die Startzeit erscheint, sobald ein Postfach nach dem Update die nächste Mail verfasst und du den Postfach-Status prüfst.

## v1.17.57 — 2026-12-22 — Postfach-Status: Add-in-Fassung auch bei Vorabfassungen richtig

- Das Verfassen-Add-in meldet dem Gateway, mit welcher Fassung es läuft. Bei Vorabfassungen wie 1.19.0-beta.1 ging der Zusatz verloren, das Postfach hätte als veraltet gegolten. Messung, Postfach-Status und Protokoll verwenden jetzt die vollständige Fassung.

**Zu tun:** Nichts.

## v1.17.56 — 2026-12-22 — Verfassen-Add-in: Hinweiszeile auch mit älterem Manifest

- Die Hinweiszeile „Signatur … eingefügt“ nennt ein Bild aus dem Manifest des Add-ins. Hält Outlook noch ein Manifest von vor v1.17.17, kennt es das heutige Bild nicht. Lehnt Outlook den Hinweis deshalb ab, setzt das Add-in ihn jetzt mit dem früheren Bild.

**Zu tun:** Nichts. Das Manifest bleibt unverändert, das Add-in lädt die Änderung beim nächsten Verfassen selbst.

## v1.17.55 — 2026-12-22 — Update: Vorabfassungen heißen künftig 1.19.0-beta.1

- Nach der nächsten Stable 1.18.0 zählen Vorabfassungen als 1.19.0-beta.1, 1.19.0-beta.2 und so weiter. Nummern wie 1.18.1 gehören dann allein Korrekturen der Stable. Update-Prüfung, „Was ist neu?“, der Downgrade-Hinweis und die Fassung der Add-in-Manifeste ordnen Vorabfassungen richtig ein: nach 1.18.x, vor 1.19.0.
- Im Kanal Stabil liest „Was ist neu?“ die Einträge aus der Fassung, die installiert wird. So erscheinen auch die einer Korrektur wie 1.18.1. Eine Vorabfassung wird in diesem Kanal nie installiert.

**Zu tun:** Nichts. Im Kanal Nightly oder Entwicklung solltest du auf diese oder eine neuere Fassung aktualisieren, bevor die erste Vorabfassung 1.19.0-beta.1 erscheint: Ältere Fassungen erkennen sie nicht als Update.

## v1.17.54 — 2026-12-22 — Update-Dienst: Dateien gehören wieder dem Besitzer des Ordners

- Der Update-Dienst läuft als root. Dateien, die er beim Aktualisieren anlegt, gehörten bisher root; danach scheiterten `git pull` und ähnliche Befehle unter dem eigenen Konto an fehlenden Rechten. Nach jedem Lauf gehen sie jetzt an den Besitzer des Installationsordners zurück. `data/`, `certs/`, `templates/` und nicht versionierte Dateien bleiben unberührt.

**Zu tun:** Nichts. Der Update-Dienst korrigiert vorhandene Dateien nach dem Update von selbst.

## v1.17.53 — 2026-12-22 — CASTLE: gescheiterte Erneuerung wird wiederholt und gemeldet

- Bei einer Erneuerung über CASTLE muss das alte Zertifikat widerrufen sein, bevor das neue bestellt wird. Antwortet CASTLE dann mit einem Serverfehler oder gar nicht, gibt das Gateway die Bestellung jetzt bis zu fünfmal neu auf, verteilt über gut 15 Minuten und auch über einen Neustart hinweg. Bisher blieb das Postfach nach einem einzigen Fehler ohne gültiges Zertifikat. Lehnt CASTLE die Bestellung ab, wird nicht wiederholt.
- Scheitert die Ausstellung endgültig, bekommt die Administration eine Mail, und unter „Offene Aufgaben“ steht „Gescheiterte Zertifikatserneuerung nachholen“ mit Postfach und Grund. Das gilt für jeden Schritt der Ausstellung, auch nach „Zurücksetzen“, bis das Postfach wieder ein gültiges Zertifikat hat.
- Die Mail nennt, ob das Postfach jetzt ohne Zertifikat ist. Bisher war in solchen Fällen von einem gescheiterten Upload die Rede.

**Zu tun:** Nichts. Steht nach dem Update die neue Aufgabe da, unter S/MIME beim Postfach „Zurücksetzen“ und neu bestellen.

## v1.17.52 — 2026-12-22 — azure-vm-setup.ps1 wählt das Image passend zur VM-Größe

- Das Skript erkennt ARM-Größen am Namen, wie die Azure-Vorlage, und nimmt das passende Debian-Image. Bisher blieb es beim ARM-Image, auch wenn mit `-VmSize` eine x64-Größe gewählt war; Azure lehnte die Bereitstellung dann ab.
- `-VmImage` ist nur noch nötig, wenn du ausdrücklich ein anderes Image willst.

**Zu tun:** Nichts.

## v1.17.51 — 2026-12-22 — „Deploy to Azure“: ARM-Größen werden am Namen erkannt

- Die Azure-Vorlage wählt das ARM-Abbild jetzt für jede VM-Größe mit ARM-Merkmal im Namen, zum Beispiel `Standard_D4ps_v5` oder `Standard_B4pls_v2`. Bisher galt das nur für zwei fest eingetragene Größen; jede andere ARM-Größe bekam das x64-Abbild, und Azure lehnte die Bereitstellung ab.

**Zu tun:** Nichts. Bestehende VMs sind nicht betroffen.

## v1.17.50 — 2026-12-22 — Zertifikatsbestellung über den Hub: Schlüssel vorab gesichert, keine doppelte Bestellung

- Der private Schlüssel wird gespeichert, bevor die Bestellung hinausgeht. Bisher geschah das erst nach der Antwort des Hubs; blieb sie aus, war der Schlüssel verloren und ein trotzdem ausgestelltes Zertifikat unbrauchbar.
- Das Gateway wartet bis zu drei Minuten auf den Hub. Kommt keine Antwort, meldet es nicht mehr „fehlgeschlagen“, sondern „ausstehend, wird geprüft“, fragt beim Hub nach und übernimmt die Bestellung, sobald sie dort vorliegt. Ist sie nicht angekommen, steht das am Postfach, und du kannst neu bestellen.
- Solange für ein Postfach eine Bestellung über den Hub offen ist, startet das Gateway keine zweite.
- Dunkles Design: Code-Stellen haben eine einheitliche, lesbare Farbe, gesperrte Knöpfe bleiben lesbar, und Datumsfelder haben denselben Rahmen wie andere Felder.

**Zu tun:** Nichts.

## v1.17.49 — 2026-12-22 — Betriebssystem-Karte: Vergleichsstand für Debian 12 auf amd64

- Auf Hosts mit Debian 12 und x86-Prozessor vergleicht die Karte „Betriebssystem“ jetzt Pakete, Kernel und Docker mit einem Vergleichsstand. Bisher zeigte sie dort nur das Inventar mit dem Hinweis „keine Referenz“.
- Der Vergleichsstand nennt dieselben Paketfassungen wie der für Debian 12 auf ARM; jede davon liegt im Debian-Archiv für amd64 vor.

**Zu tun:** Nichts.

## v1.17.48 — 2026-12-22 — Erfolgsmail: schneller, und auch ohne Hub-Registrierung

- Die Mails der Zertifizierungsstelle werden jetzt auch auf Gateways ersetzt, die nicht beim Hub registriert sind, zum Beispiel bei der Ausstellung über CASTLE. Der Lauf hing bisher an der Abfrage der Hub-Bestellungen.
- Das Gateway sieht in der ersten Stunde nach der Bestellung etwa alle zwei Minuten nach statt alle 15 Minuten, danach wie zuvor alle 15 Minuten, bis 24 Stunden um sind. Ohne offene Bestellung wird kein Postfach abgefragt.
- In der Betriebsrolle „Nur Notbetrieb“ ruht dieser Lauf, weil er Postfächer im Tenant liest und ändert.

**Zu tun:** Nichts. Es gilt weiterhin der Schalter „Mails der Zertifizierungsstelle durch eine Erfolgsmail ersetzen“.

## v1.17.47 — 2026-12-21 — S/MIME-Seite: Portal-Liste mit Höchsthöhe, E-Mail-Spalte ohne Zeichenumbruch

- Die Liste der Portal-Nachrichten hat eine Höchsthöhe von 420 px mit Rollbalken; die Karte wächst nicht mehr mit jeder aufgelaufenen Nachricht.
- In der Tabelle der Empfänger-Zertifikate bricht die E-Mail-Adresse auf schmalen Bildschirmen nicht mehr zeichenweise um; die Tabelle rollt bei Platzmangel seitlich.

**Zu tun:** Nichts.

## v1.17.46 — 2026-12-21 — Ausfallschutz: Die Seite zeigt nach dem Entsperren den neuen Zustand

- Nach „Passphrase eingeben“ bleibt das rote Banner „Die Kopie ist gesperrt“ nicht mehr stehen: Die Seite baut sich nach dem Entsperren neu auf und zeigt den tatsächlichen Zustand.
- „Passphrase prüfen“ entsperrt die Kopie nicht. Ist sie gesperrt, sagt die Meldung das ausdrücklich („die Passphrase stimmt, die Kopie ist aber noch gesperrt — dafür ‚Passphrase eingeben‘ drücken“), statt zu melden, die Passphrase öffne die Kopie.

**Zu tun:** Nichts. Nach jedem Neustart des Gateways ist die Kopie weiterhin gesperrt, bis die Passphrase unter „Passphrase eingeben“ eingegeben wird.

## v1.17.45 — 2026-12-21 — Zertifikatsbestellung: Produktion oder Test steht bei jedem Anbieter

- Jeder Anbieter aus dem Hub-Katalog nennt seine Umgebung in der Beschriftung, in den S/MIME-Einstellungen, in der Einzel- und in der Sammelbestellung: „Produktion (kostenpflichtig)“ mit Preis, Test-Anbieter mit „[TEST]“ und dem Hinweis, dass die Zertifikate nicht vertrauenswürdig sind. Welche Umgebung ein Anbieter hat, meldet der Hub; fehlt die Angabe, gilt der Anbieter als Produktion.
- Der Bestelldialog erscheint für Hub-Anbieter jetzt auch dann, wenn der Anbieter keinen Bedingungs-Link hat. Er zeigt die Umgebung (bei Produktion mit Preis) und die Zustimmung nennt sie ausdrücklich; bestellt wird erst nach dem Haken. Das gilt für die Einzelbestellung, die Sammelbestellung und das Einschalten des Standardbezugswegs.

**Zu tun:** Nichts.

## v1.17.44 — 2026-12-21 — Erfolgsmail: Vorgabe bei neuen Installationen wieder an

- „Mails der Zertifizierungsstelle ersetzen“ ist bei neuen Installationen wieder an. Bestehende Installationen bleiben unverändert (aus, bis du es einschaltest).

**Zu tun:** Nichts.

## v1.17.43 — 2026-12-21 — Erfolgsmail: Originale bleiben lesbar, Funktion ab Werk wieder aus

- Die Originale der Zertifizierungsstelle hingen der Erfolgsmail als Nachrichtenanhänge an; Exchange macht daraus leere Anhänge. Sie hängen jetzt als .eml-Datei an und behalten ihren Inhalt.
- Die Originale werden nach „Gelöschte Elemente“ verschoben und dort lesbar abgelegt. Zuvor landeten sie in den „Wiederherstellbaren Elementen“.
- „Mails der Zertifizierungsstelle ersetzen“ ist auch bei neuen Installationen wieder aus; sie wird bewusst eingeschaltet (Einstellungen → S/MIME). Bestehende Installationen bleiben aus.

**Zu tun:** Nichts. Waren die Funktion eingeschaltet und eine Erfolgsmail mit leeren Anhängen eingegangen, liegen die Originale in den „Wiederherstellbaren Elementen“ des Postfachs (Aufbewahrung standardmäßig 14 Tage).

## v1.17.42 — 2026-12-21 — Erfolgsmail: Ausstellungsmail von Certum wird mit entfernt

- Die Mail „Certificate has been created - <Referenz>“, die Certum rund sechs Minuten nach der Bestätigung schickt, gehört jetzt zu den Mails, die durch die Erfolgsmail ersetzt werden. Sie trifft in der Regel nach der Erfolgsmail ein und wird dann still nach „Gelöschte Elemente“ verschoben, ohne weitere Mail (bis 24 Stunden nach der Bestätigung). Absender, Betreff und Referenz müssen zur eigenen Bestellung passen.
- Der Vermerk „[signiert von …]“, den Exchange dem Betreff voran- oder nachstellt, wird bei beiden Mail-Arten an beiden Stellen erkannt.

**Zu tun:** Nichts.

## v1.17.41 — 2026-12-21 — Erfolgsmail: ab Werk an bei neuen Installationen, auch für Exchange lokal

- „Mails der Zertifizierungsstelle durch eine Erfolgsmail ersetzen“ ist bei neuen Installationen eingeschaltet. Bestehende Installationen behalten „aus“; wer die Funktion will, schaltet sie unter Einstellungen → S/MIME → Signieren & Verschlüsseln ein.
- Die Funktion gilt jetzt auch für Postfächer in der lokalen Exchange-Organisation, sofern die Anbindung an Exchange lokal (EWS) eingerichtet ist: Die Originalmail wird per EWS gelesen und nach „Gelöschte Elemente“ verschoben. Ohne Anbindung bleiben diese Postfächer unberührt. Ablauf und Positivliste sind unverändert: Erfolgsmail zuerst, Originale erst nach angenommenem Versand.

**Zu tun:** Nichts. Bestehende Installationen bleiben ausgeschaltet. Für Postfächer in Exchange lokal braucht das EWS-Dienstkonto Zugriff auf das Löschen im Posteingang des Postfachs.

## v1.17.40 — 2026-12-21 — Erfolgsmail: Mails mit Signaturvermerk im Betreff werden erkannt

- Die Bestätigungsmails der Zertifizierungsstelle liegen im Postfach mit dem Betreffvermerk „[signiert von …]“, den Exchange beim Auspacken der Signatur voranstellt. Die Erkennung für „Mails der Zertifizierungsstelle durch eine Erfolgsmail ersetzen“ akzeptiert diesen Vermerk; ohne ihn wäre keine dieser Mails erkannt worden.

**Zu tun:** Nichts.

## v1.17.39 — 2026-12-21 — Erfolgsmail auch für die ACME-Ausstellung

- Der Schalter „Mails der Zertifizierungsstelle durch eine Erfolgsmail ersetzen“ gilt auch für Zertifikate, die über ACME ausgestellt werden (CASTLE). Nach der Ausstellung erhält der Postfachinhaber die Erfolgsmail; die Challenge-Mail („ACME: …“) hängt dort als Anhang an und wird aus dem Posteingang nach „Gelöschte Elemente“ verschoben. Die Mail wird nur entfernt, wenn Absender, Betreff und Token zur eigenen Bestellung passen.

**Zu tun:** Nichts.

## v1.17.38 — 2026-12-21 — Mails der Zertifizierungsstelle durch eine Erfolgsmail ersetzen

- Neuer Schalter unter Einstellungen → S/MIME → Signieren & Verschlüsseln: „Mails der Zertifizierungsstelle durch eine Erfolgsmail ersetzen“ (ab Werk aus). Bestätigt das Gateway eine Zertifikatsbestellung mit Zustimmung des Postfachinhabers, bekommt dieser eine Erfolgsmail. Die Bestätigungsmails der Zertifizierungsstelle (Certum schickt zwei je Bestellung) hängen dort als .eml-Anhang an und werden aus dem Posteingang nach „Gelöschte Elemente“ verschoben, also wiederherstellbar.
- Das Gateway sammelt dafür fünf Minuten ab der Bestätigung, oder bis beide Mails da sind, und sendet danach eine einzige Erfolgsmail. Erst wenn sie angenommen wurde, werden die Originale verschoben; scheitert der Versand, bleibt der Posteingang unverändert. Mails, die später eintreffen (bis 24 Stunden nach der Bestätigung), werden still entfernt, ohne weitere Mail.
- Entfernt wird nur, was genau beschrieben ist: Absender der Zertifizierungsstelle (als Adresse, nicht als Teilstring), Betreff „E-mail verification - <Referenz>“ und die Referenz einer eigenen bestätigten Bestellung. Erinnerungen, Ablauf- und Fehlermeldungen, Mails anderer Anbieter und Mails mit fremdem Absender bleiben liegen.
- Gilt für Postfächer in Exchange Online mit erteilter Zustimmung. Postfächer in der lokalen Exchange-Organisation bleiben unberührt. Der Text der Erfolgsmail ist unter Einstellungen → Vorlagen anpassbar und folgt dem Schalter „Mails an Postfachinhaber“; ist dieser aus, wird nichts gesendet und nichts entfernt.

**Zu tun:** Nichts; die Funktion ist ab Werk aus. Zum Einschalten braucht die App die Berechtigung Mail.ReadWrite (Anwendung), die der Einrichtungsassistent vergibt. Fehlt sie, bleiben die Originale im Posteingang und das Protokoll nennt den Grund.

## v1.17.37 — 2026-12-20 — Betriebssystem des Hosts: Anzeige gegen den erprobten Stand

- Unter Einstellungen → Update & Backup zeigt eine Zeile das Betriebssystem des Docker-Hosts: wie viele Pakete älter sind als der erprobte Stand, ob Kernel und Docker-Version abweichen. Die Zeile klappt Einzelheiten auf (Kernel, Docker, Anzahl der Pakete, die ältesten Abweichungen).
- Der Update-Dienst auf dem Host liest dafür alle sechs Stunden und nach jedem Update mit festen, nur lesenden Befehlen Paketliste, Kernel und Docker-Version (`data/.os-inventar.json`, ohne Geheimnisse). Er ändert am Host nichts.
- Verglichen werden nur Pakete, die auf dem Host und im erprobten Stand vorkommen. Neuere Pakete (zum Beispiel Sicherheitsupdates) und zusätzlich installierte Pakete zählen nicht als Abweichung. Raspberry-Pi-Pakete und der Raspberry-Pi-Kernel werden angezeigt, aber nicht verglichen.
- Zusätzlich zeigt die Karte vier Angaben zum Host: „Neustart nötig“ (wenn der Host einen Neustart verlangt, mit den betroffenen Paketen), ob automatische Sicherheitsupdates an oder aus sind (unattended-upgrades installiert und aktiv), bis wann die Debian-Fassung unterstützt wird (Debian 12: Langzeitunterstützung bis 30.06.2028, Umstieg auf Debian 13 empfohlen; Debian 13: reguläre Unterstützung bis 09.08.2028, LTS bis 30.06.2030) und wie voll die Platte ist (Datenordner und Docker-Ordner; gelb ab 85 %, rot ab 95 %). Einen Knopf zum Umstellen gibt es nicht.
- Der erprobte Stand liegt als Referenz in der Fassung (Debian 12 arm64, Debian 13 arm64 und amd64). Für andere Systeme, etwa Debian 12 auf amd64, zeigt die Zeile nur das Inventar („keine Referenz“). Es gibt noch keinen Knopf, der den Host auf den Stand bringt.

**Zu tun:** Nichts. Der Update-Dienst wird mit diesem Update automatisch erneuert; bis dahin steht in der Zeile, dass der Dienst noch kein Inventar liefert.
## v1.17.35 — 2026-12-20 — Neue Azure-Installationen auf Debian 13

- „Deploy to Azure“, das Marketplace-Angebot und `azure-vm-setup.ps1` legen die VM mit Debian 13 („trixie“) an, ARM64 (`13-arm64`) oder x64 (`13-gen2`). Debian 12 („bookworm“) ist seit dem 11.07.2026 nur noch in Langzeitunterstützung (bis 30.06.2028).
- Docker kommt weiter aus dem Docker-Paketarchiv, das für Debian 13 vorliegt; Docker Compose ist Version 2.
- Das Gateway selbst ändert sich nicht.

**Zu tun:** Nichts. Eine bestehende Installation auf Debian 12 läuft unverändert weiter.

## v1.17.34 — 2026-12-19 — Submission (587): TLS-Pflicht je Sende-Identität

- Jede Sende-Identität hat den Haken „TLS erforderlich“, ab Werk an (Einstellungen → SMTP-Relay → Sende-Identitäten). Mit dem Haken weist das Gateway eine Anmeldung auf Port 587 ohne TLS ab (535), auch bei richtigem Kennwort. Identitäten aus früheren Fassungen haben das Feld nicht und gelten als „TLS erforderlich“.
- Wählst du den Haken ab, darf sich diese Identität ohne TLS anmelden (Geräte, die kein STARTTLS können). Die Zeile zeigt dann einen Warnhinweis: Das Kennwort geht im Klartext durchs Netz. Die Prüfung läuft nach dem Senden des Kennworts; im Protokoll steht je Einlieferung, ob TLS verwendet wurde.
- Der Listener selbst verlangt kein STARTTLS mehr vor der Anmeldung, sonst käme eine Identität ohne TLS nie bis dahin. Ohne Anmeldung nimmt er weiterhin nichts an. Der Port bleibt geschlossen, solange kein TLS-Zertifikat hinterlegt ist.

**Zu tun:** Nichts. Hängt ein Gerät ohne TLS an einer Identität, wählst du bei dieser den Haken „TLS erforderlich“ ab; sonst meldet es sich nicht mehr an.

## v1.17.33 — 2026-12-19 — Notbetrieb: Seite bei gesperrter Kopie erreichbar

- Nach jedem Neustart des Gateways ist die verschlüsselte Notbetrieb-Kopie gesperrt, bis die Passphrase eingegeben wird. Die Seite „Notbetrieb“, auf der die Passphrase eingegeben wird, antwortete in diesem Zustand mit 423 und einer JSON-Meldung statt mit der Seite: Die Zählung der Postfächer mit zweitem Faktor öffnete die Kopie ohne Abfang. Die Seite bleibt jetzt erreichbar; an der Stelle der Zählung steht der Hinweis, dass sie erst nach Eingabe der Passphrase möglich ist.
- Die 423-Antwort für die gesperrte Kopie trägt den Zeichensatz (UTF-8) im Content-Type; Sonderzeichen wie der Gedankenstrich erscheinen im Browser nicht mehr als „â€”“.

**Zu tun:** Nichts. War die Kopie nach einem Neustart gesperrt: Notbetrieb öffnen und die Passphrase eingeben.

## v1.17.32 — 2026-12-19 — Notbetrieb-Kopie: nicht lesbare Mails werden nachgeholt

- Konnte beim Abgleich der Notbetrieb-Kopie der Inhalt einer einzelnen Mail nicht gelesen werden (Exchange antwortete mit 503 oder 504), rückte der Abgleichstand des Ordners trotzdem weiter. Die Mail wurde danach nie wieder angeboten und fehlte dauerhaft in der Kopie; der Fehler tauchte nur in der Zählung des einen Laufs auf. Jetzt wird die Mail vorgemerkt und bei jedem Abgleich (alle 15 Minuten) erneut abgerufen, bis sie in der Kopie liegt, in Exchange nicht mehr existiert (404) oder aus dem Aufbewahrungsfenster des Postfachs gefallen ist.
- Solange Mails vorgemerkt sind, zeigt die Notbetrieb-Bereitschaft („Kopie“) offen an, wie viele je Postfach fehlen. Im Protokoll steht je Versuch „Notbetrieb: MIME von … weiter nicht lesbar“.
- Kalender, Kontakte, Rechte-Abbild und Profile für Signaturen waren nicht betroffen: Sie werden als Ganzes ersetzt und bei einem Fehler im nächsten Lauf erneut gelesen.

**Zu tun:** Nichts. Mails, die vor diesem Update beim Abgleich ausgefallen sind, wurden nicht vorgemerkt; sie kommen mit „Kopie verwerfen“ (Notbetrieb → Verschlüsselung der Kopie) und dem folgenden Neuaufbau wieder hinein.

## v1.17.31 — 2026-12-19 — Verschlüsselung verlangt, signierte Mail eines Hybrid-Nutzers: Meldung statt unverschlüsselter Zustellung

- Die Meldung aus v1.17.30 gilt jetzt auch für eigene Absender, die das Gateway nicht als intern erkennt (etwa Hybrid-Nutzer mit einer Adresse außerhalb der bekannten Postfächer und Domänen). Ihre vom Mailprogramm signierte Mail wurde bisher wie eingehende Post behandelt: Die Signatur wurde abgenommen und die Mail ohne Verschlüsselung zugestellt, auch bei `#enc` oder „Verschlüsseln“. Jetzt erhalten sie die Unzustellbarkeitsmeldung. Eingehende Post von fremden Absendern bleibt unverändert.

**Zu tun:** Nichts.

## v1.17.30 — 2026-12-19 — Verschlüsselung verlangt, Mail vom Mailprogramm bereits signiert: Meldung statt unverschlüsselt

- Hat das Mailprogramm des Absenders die Mail schon S/MIME-signiert und der Absender verlangt zusätzlich Verschlüsselung (`#enc` im Betreff oder „Verschlüsseln“ im Add-in), ging sie bisher mit seiner Signatur, aber unverschlüsselt hinaus. Das Gateway kann sie nicht zusätzlich verschlüsseln, ohne die Signatur des Absenders zu zerstören. Jetzt wird die Mail nicht versandt, und der Absender erhält eine Unzustellbarkeitsmeldung mit dem Hinweis, die Mail im Mailprogramm selbst zu verschlüsseln oder ohne Verschlüsselungswunsch nur signiert zu senden.
- Unverändert bleiben: vom Mailprogramm verschlüsselte Mails, signierte Mails ohne Verschlüsselungswunsch, die Standardwahl „Alle Mails verschlüsseln“ allein, rein interne Mails bei eingeschaltetem „#enc an interne Empfänger normal zustellen“ und Post von fremden Absendern.

**Zu tun:** Nichts.

## v1.17.29 — 2026-12-19 — Verschlüsselung verlangt, Postfach nicht aktiviert: Meldung statt Klartext

- Schreibt ein Absender `#enc` in den Betreff (oder wählt im Add-in „Verschlüsseln“), sein Postfach ist im Gateway aber weder für Signatur noch für S/MIME aktiviert, ging die Mail bisher unverschlüsselt und ohne Meldung hinaus. Jetzt wird sie nicht versandt, und der Absender erhält eine Unzustellbarkeitsmeldung mit Grund — wie bei einem Postfach mit Signatur, aber ohne S/MIME-Freigabe. Betroffen sind nur Absender aus dem eigenen Tenant; eingehende Post von außen mit `#enc` im Betreff und bereits bearbeitete Post laufen unverändert weiter.

**Zu tun:** Nichts. Wer Verschlüsselung nutzen will, braucht S/MIME-Freigabe für das Postfach (Postfächer → S/MIME).

## v1.17.28 — 2026-12-18 — Standardwahl „verschlüsseln“ ohne S/MIME-Freigabe: Meldung statt Klartext

- Hat ein Nutzer in den S/MIME-Optionen „Alle Mails standardmäßig verschlüsseln“ gewählt, S/MIME ist für sein Postfach aber nicht freigegeben, ging die Mail bisher unverschlüsselt hinaus. Jetzt wird sie nicht versandt, und der Absender erhält eine Unzustellbarkeitsmeldung mit Grund — wie bei `#enc`, beim Knopf „Verschlüsseln“ und bei einer Verschlüsselungsregel. Die Meldung nennt als Ausweg, die Standardwahl in den S/MIME-Optionen auszuschalten oder den Administrator zu fragen.

**Zu tun:** Nichts. Wer die Standardwahl nutzt, braucht S/MIME-Freigabe für das Postfach (Postfächer → S/MIME).

## v1.17.27 — 2026-12-18 — Debug-Aufzeichnung statt automatischem Abfangen von ACME-Testmails

- Das Debug-Werkzeug „MIME-Observatorium“ fing bisher jede Mail mit „ACME: TEST-“ im Betreff oder mit dem Kopf `X-ACME-Observatory` im Arbeitsspeicher ab, ohne dass ein Admin es einschaltete. Das entfällt. Stattdessen gibt es im Debug-Tab die Karte **Aufzeichnung**, ab Werk aus.
- Ein Admin startet sie mit einem Filter (Absender, Empfänger, Betreff, Kopfzeile, Weg; mindestens ein Feld Pflicht, alle gesetzten Felder müssen passen) und einer Dauer (Vorgabe 15 Minuten, höchstens 4 Stunden). Aufgezeichnet wird die ganze Mail, wie sie am Gateway ankam, und das Ergebnis nach dem Gateway (signiert, verschlüsselt, mit Signatur). Alles liegt nur im Arbeitsspeicher: nie auf der Platte, nie im Backup, ein Neustart beendet die Aufzeichnung. Grenzen: 20 Mails, je Fassung 256 KB, insgesamt 4 MB; die älteste wird verdrängt.
- Solange sie läuft, erscheint eine dringende Aufgabe mit Banner. Nach dem Ende bleibt der Puffer 15 Minuten ansehbar und wird dann geleert. Zugriff nur mit der Admin-Rolle; jeder Abruf wird ohne Inhalt protokolliert. Im Tagesbericht steht an Tagen mit Aufzeichnung die Zahl der aufgezeichneten Mails. Für die frühere ACME-Beobachtung gibt es den Filter „ACME-Test“.

**Zu tun:** Nichts.

## v1.17.26 — 2026-12-18 — Mail unberührt durchreichen (#nogw); Private Mails (#privat) entfallen

- **Neu: `#nogw` im Betreff.** Die Mail geht unberührt durch das Gateway: keine Signatur, kein Banner, kein Disclaimer und keine S/MIME-Signierung. Das Kürzel wird vor dem Versand aus dem Betreff entfernt (Schreibweise egal, nur als ganzes Wort) und gilt nur für diese eine Mail. Verlangt eine Regel für die Mail eine Verschlüsselung (`#enc`, S/MIME-Regel „verschlüsseln“, Standardwahl „verschlüsseln“), gilt die Verschlüsselung; `#nogw` lässt dann nur Signatur, Banner und Disclaimer weg. Im Mailprotokoll erscheint die Aktion „durchgereicht wegen #nogw“ (ohne Betreff), im Tagesbericht eine Zeile mit der Anzahl. Alle Nutzer dürfen das Kürzel; abschaltbar mit der Einstellung `NOGW_ERLAUBT` (Betriebsdoku, Abschnitt „Mail unberührt durchreichen“).
- **Entfallen: Private Mails (`#privat`).** Der Abschnitt „Private Mails“ unter Einstellungen → Signatur, das Kürzel im Betreff und die Wahl „Privat“ im Verfassen-Add-in entfallen. Mails mit `#privat` bekommen die normale Signatur; das Kürzel bleibt im Betreff stehen. Die gespeicherten Werte (`PRIVAT_SIG_AKTIV`, `PRIVAT_TRIGGER`, `PRIVAT_SIGNATUREN`) werden beim Start einmalig in `settings.obsolete-privat.json` neben der `settings.json` gesichert und danach aus den Einstellungen entfernt.

**Zu tun:** Wer private Mails genutzt hat, setzt für diese Mails `#nogw` ein, wenn sie ohne Signatur hinausgehen sollen.

## v1.17.25 — 2026-12-18 — DigiCert-Direktanbindung und Tenant-Weiterleitung: als eingefroren gekennzeichnet

- Die DigiCert-Direktanbindung (eigenes CertCentral-Konto) und die Weiterleitung für fremde Tenants tragen an ihrer Stelle in der Oberfläche und in der Dokumentation den Hinweis, dass keine neuen Funktionen dazukommen. Fehler- und Sicherheitskorrekturen bleiben. Beide Funktionen arbeiten unverändert weiter.

**Zu tun:** Nichts.

## v1.17.22 — 2026-12-17 — Notbetrieb: Die Kopie wird nur noch mit der Passphrase entsperrt

- Der Key-Vault-Weg für die Kopie des Notbetriebs entfällt, damit der Notbetrieb bei einem Ausfall der Microsoft-Dienste nicht wieder von Azure abhängt. Entfernt sind die Knöpfe „Key-Vault-Recht setzen“ und „Key Vault prüfen“ auf der Seite Notbetrieb, die tägliche Probe, die Aufgabe „Key-Vault-Recht für den Notbetrieb-Schlüssel“ und das automatische Entsperren beim Start.
- **Nach jedem Neustart ist die Kopie gesperrt**, bis jemand unter Notbetrieb → Verschlüsselung der Kopie die Passphrase eingibt. Solange ruht der Abgleich. Das zeigen die dringende Aufgabe „Passphrase der Notbetrieb-Kopie eingeben und bestätigen“ und eine Zeile oben auf der Seite Notbetrieb.
- Ist die Passphrase nicht mehr auffindbar, gibt es bei gesperrter Kopie den Ausweg „Kopie verwerfen, Passphrase verloren“ (mit Rückfrage): Er löscht die Kopie, legt die Schlüsseldatei zur Seite (nicht gelöscht) und lässt die Verschlüsselung neu einrichten; die Kopie baut sich aus Exchange neu auf. Post, die nur in der Kopie lag, geht dabei verloren.
- Ein Key-Vault-Umschlag in der Schlüsseldatei einer früheren Fassung bleibt dort unverändert stehen und wird nicht mehr benutzt; nichts wird gelöscht. Der Key Vault für die S/MIME-Schlüssel (Einrichtung → Azure Key Vault, Rolle „Key Vault Crypto Officer“, Zugriffsprüfung) ist nicht betroffen.

**Zu tun:** Wenn der Notbetrieb eingeschaltet ist und die Kopie bisher über den Key Vault entsperrt wurde: Halte die Passphrase bereit und gib sie nach jedem Neustart ein (Notbetrieb → Verschlüsselung der Kopie). Bestätige die Passphrase am besten schon vor dem Update (Passphrase prüfen); der Neustart beim Update sperrt die Kopie. Ist sie nicht auffindbar: „Passphrase nicht mehr auffindbar“ in derselben Karte.

## v1.17.21 — 2026-12-17 — Notbetrieb: Passphrase der Kopie bestätigen und neu erzeugen

- Ohne Key Vault ist die Kopie des Notbetriebs nach jedem Neustart gesperrt, bis die Passphrase eingegeben wird. Damit niemand erst im Ernstfall merkt, dass sie fehlt, gibt es die dringende Aufgabe „Passphrase der Notbetrieb-Kopie eingeben und bestätigen“: Sie erscheint, solange die Kopie gesperrt ist oder die Passphrase nie eingegeben wurde. „Passphrase prüfen“ bestätigt sie (festgehalten wird nur, dass sie geprüft wurde).
- Neuer Knopf „Neue Passphrase erzeugen“ (nur bei entsperrter Kopie, mit Rückfrage): ersetzt den Passphrase-Umschlag für denselben Datenschlüssel, die Kopie bleibt lesbar. Die neue Passphrase wird einmal angezeigt; die bisherige gilt nicht mehr. Ein früher angelegter Key-Vault-Umschlag in der Schlüsseldatei bleibt unverändert.
- Ganz oben auf der Seite Notbetrieb steht eine Zeile, wenn die Kopie gesperrt ist oder die Passphrase noch nicht bestätigt wurde.

**Zu tun:** Gib unter Notbetrieb → Verschlüsselung der Kopie die abgelegte Passphrase ein und wähle „Passphrase prüfen“. Ist sie nicht auffindbar: „Neue Passphrase erzeugen“ und ausdrucken oder sicher ablegen.

## v1.17.20 — 2026-12-17 — Notbetrieb: unverschlüsselte Reste der Kopie werden gemeldet und verschlüsselt

- Eine Kopie des Notbetriebs aus einer Fassung vor v1.17.9 liegt im Klartext auf dem Datenträger und blieb es, wenn die Verschlüsselung nie eingerichtet wurde. Das Gateway zählt jetzt alle 15 Minuten die unverschlüsselten Dateien (Mails und Datenbank), auch bei ausgeschaltetem Notbetrieb.
- Liegen Reste vor, erscheint die dringende Aufgabe „Notbetrieb-Kopie liegt unverschlüsselt vor“ (Banner), dazu ein roter Hinweis auf der Seite Notbetrieb. Ist die Kopie entsperrt, verschlüsselt der Takt die Reste selbst. Ohne Einrichtung oder gesperrt bleibt der Klartext unverändert liegen und wird gemeldet.
- Neuer Knopf „Kopie verwerfen“ (mit Rückfrage): löscht Datenbank und Mails der Kopie; sie baut sich beim nächsten Abgleich aus Exchange neu auf. Der Knopf verweigert, solange der Notfall ausgerufen ist, solange in der Kopie Post liegt, die im Notbetrieb entstand und noch nicht nach Exchange zurückgespielt ist, und wenn die Kopie verschlüsselt und gesperrt ist.
- Betriebshinweis in der Dokumentation: Gegen ein gestohlenes Abbild schützt die Verschlüsselung der Kopie nur zusammen mit der Verschlüsselung des Host-Datenträgers; Blöcke früherer Klartext-Dateien können bis zum Überschreiben zurückbleiben.

**Zu tun:** Folge der Aufgabe, falls sie erscheint: Notbetrieb → Verschlüsselung der Kopie → „Einrichten“ (verschlüsselt die vorhandene Kopie, die Passphrase wird einmal angezeigt) oder „Kopie verwerfen“. Schalte außerdem die Verschlüsselung des Host-Datenträgers ein.

## v1.17.19 — 2026-12-17 — Einrichtung: Befehle zum Einspielen einer neuen Add-in-Fassung

- Unter „So stellst du die Add-ins bereit“ gibt es den Abschnitt „Neue Fassung per PowerShell einspielen“. Er zeigt zum Kopieren die Anmeldung (`Connect-OrganizationAddInService`) und je Add-in einen Befehl, der das Manifest herunterlädt und mit `Set-OrganizationAddIn -ProductId … -ManifestPath …` in Integrierte Apps aktualisiert. Die Kennung ist die aus dem Manifest, die Fassung steht am Add-in.
- Das Gateway führt die Befehle nicht aus: Die Anmeldung des Moduls `O365CentralizedAddInDeployment` ist nur mit einem Administratorkonto am Administrationsrechner möglich.

**Zu tun:** Nichts. Der Weg über das Admin Center bleibt unverändert möglich.

## v1.17.18 — 2026-12-17 — Veraltete Add-in-Fassung im Admin Center wird als Aufgabe gemeldet

- Steht im Microsoft 365 Admin Center (Integrierte Apps) eine ältere Fassung eines Outlook-Add-ins als im Gateway, erscheint dazu eine Aufgabe, auch wenn die Postfachprüfung keine Fassung liefert. Die Fassung im Admin Center wird zusätzlich einmal täglich gelesen.

**Zu tun:** Folge der Aufgabe und aktualisiere das genannte Add-in im Admin Center.

## v1.17.17 — 2026-12-17 — Verfassen-Add-in mit eigenen Bild-IDs und Bild-Adressen

- Das Verfassen-Add-in („Signatur automatisch einfügen“) nutzte dieselben Bild-IDs (`icon16`, `icon32`, `icon80`) und Adressen (`/addin/icon/…`) wie eine frühere Fassung des Add-ins „S/MIME-Optionen“ und das Diagnose-Add-in. Classic Outlook zeigte in der Infoleiste „Signatur … eingefügt“ deshalb mitunter das Standardzeichen statt des eigenen Bildes. Das Add-in hat jetzt eigene IDs (`verf16`, `verf32`, `verf80`) und eigene, versionierte Adressen (`/addin/bild/v2/verfassen/…`); das Skript setzt die Infoleiste mit der neuen ID. Microsoft verlangt für neue Symbole andere Adressen als für die alten.
- Die bisherigen Adressen (`/addin/icon/…`) bleiben erreichbar, damit Manifeste älterer Fassungen ihre Bilder weiter finden. Die Bildantworten tragen kein Cache-Control, wie es die Dokumentation von Microsoft für Bilder aus Manifesten verlangt.

**Zu tun:** Aktualisiere im Microsoft 365 Admin Center unter Einstellungen → Integrierte Apps das Add-in „Signatur automatisch einfügen“ (Manifest erneut hochladen) und stimme der Änderung zu; die Verteilung dauert bis zu 72 Stunden. Danach in Outlook (klassisch) den Ordner `%LOCALAPPDATA%\Microsoft\Office\16.0\Wef\` leeren, falls das alte Zeichen bleibt.

## v1.17.16 — 2026-12-16 — Zustellung vor einem Neustart erscheint im Mail-Protokoll

- Endete das Gateway zwischen dem Weiterreichen einer Nachricht und ihrem Protokolleintrag, fehlte die erste Verarbeitung im Mail-Protokoll: Die Wiedereinlieferung wurde als Duplikat unterdrückt (richtig), die Empfänger-Bilanz fand aber nur den Vermerk des unterdrückten Duplikats. Beim Start trägt das Gateway solche Zustellungen jetzt unter der Aktion „Zugestellt (nachgetragen)“ ins Protokoll nach, sofern kein Eintrag zur Message-ID vorliegt. Absender, Empfänger, Betreff, Message-ID und Größe liegen dafür höchstens zwei Minuten in der Eingangsschutz-Datei (Rechte 600) und werden nach dem Nachtrag entfernt.

**Zu tun:** nichts.

## v1.17.15 — 2026-12-16 — Schloss-Symbol füllt die Fläche; Bildtausch ohne neue Manifest-Fassung

- Das Schloss-Symbol (S/MIME-Optionen) ist größer gezeichnet: Die grüne Scheibe füllt jetzt etwa 90 Prozent der Fläche statt 82, der weiße Ring ist dünner (wie beim Siegel).
- Die Bilder von Knopf-, Senden-Add-in und Teams-App stehen hinter gleichbleibenden Adressen. Ein Bildtausch erzeugt keine neue Manifest-Fassung mehr und braucht keine neue Zustimmung im Admin Center; Outlook holt das neue Bild, sobald sein Zwischenspeicher es neu lädt (Ordner `Wef` leeren beschleunigt das im klassischen Outlook).

**Zu tun:** nichts.

## v1.17.14 — 2026-12-17 — Mehrfach genannte Empfänger werden nur einmal bedient

- Nennt ein Absender dieselbe Empfängeradresse mehrfach (auch in unterschiedlicher Groß-/Kleinschreibung), wird die Mail nur einmal an sie zugestellt. Zuvor kam sie doppelt an.

**Zu tun:** Nichts.

## v1.17.13 — 2026-12-16 — Keine doppelte Zustellung über einen Neustart hinweg

- Der Schutz vor doppelter Zustellung derselben Einlieferung hielt seine Tabelle nur im Speicher. Startete das Gateway neu, nachdem die Post hinausgegangen war, aber bevor Exchange die Annahme bestätigt bekam, wiederholte Exchange die Einlieferung etwa eine Minute später — und das Gateway stellte dieselbe Nachricht ein zweites Mal nach außen zu. Die Tabelle wird jetzt auch auf der Platte geführt (nur Hashwerte, keine Adressen oder Inhalte): „begonnen“ vor dem Weiterreichen, „gesendet“ unmittelbar danach, noch vor Protokoll und Bilanz. Eine Wiedereinlieferung nach einem Neustart gilt im Fenster von 120 s als Duplikat.
- Starb das Gateway mitten im Weiterreichen, ist unbekannt, ob die Post hinausging. Unterdrücken würde sie verlieren; sie wird deshalb zugestellt, in der Statistik als „Wiedereinlieferung, Ausgang unklar“ gezählt und im Protokoll gewarnt. Ein Doppel ist dann möglich, ein Verlust nicht.
- Das Gateway behandelt SIGTERM jetzt selbst (`docker stop`, Neustart, Update): Es wartet bis zu 25 s auf laufende Zustellungen, bevor es sich beendet. Zuvor reagierte der Container als Prozess 1 gar nicht auf das Signal und wurde nach 10 s hart beendet. `docker-compose.yml` gibt dafür 40 s Frist (`stop_grace_period`).

**Zu tun:** Aktualisieren genügt; ein Neustart des Gateways übernimmt auch die neue Frist aus `docker-compose.yml` (bei bestehenden Installationen `docker compose up -d`, das der Update-Dienst ohnehin ausführt). Wer die Datei selbst angepasst hat, ergänzt `stop_grace_period: 40s` am Gateway-Dienst.

## v1.17.12 — 2026-12-16 — Notbetrieb: Key-Vault-Recht für den Schlüssel der Kopie

- Ist ein Key Vault eingetragen, kann das Gateway den Schlüssel der verschlüsselten Notbetrieb-Kopie dort ablegen und beim Start selbst entsperren. Dafür braucht die App im Vault das Recht, Schlüssel anzulegen sowie zu ver- und entpacken (Rolle „Key Vault Crypto Officer“, dieselbe wie für S/MIME-Schlüssel).
- Auf der Seite Notbetrieb setzt „Key-Vault-Recht setzen“ diese Rolle, hinterlegt den Schlüssel der Kopie im Vault und prüft ihn mit einer Probe (ver- und entpacken von Zufallsdaten). „Key Vault prüfen“ wiederholt nur die Probe. Der Notbetrieb-Takt wiederholt sie täglich, Abnahme und Aufgabe zeigen das Ergebnis.
- Der Schlüssel `notbetrieb-kek` wird nur noch angelegt, wenn er fehlt; bisher erzeugte jede Einrichtung eine neue Version.

**Zu tun:** Nur mit Key Vault und eingerichteter Verschlüsselung der Kopie: auf der Seite Notbetrieb „Key-Vault-Recht setzen“ (braucht den Azure-Zugriff der Einrichtung). Die Aufgabe „Key-Vault-Recht für den Notbetrieb-Schlüssel“ führt dorthin und verschwindet, sobald die Probe gelingt. Ohne Key Vault bleibt es bei der Passphrase.

## v1.17.11 — 2026-12-16 — Fertiges Abbild auf ghcr.io

- Zu jedem Stabil-Release entsteht das Abbild des Gateways und des Direktversand-Postfix für `linux/amd64` und `linux/arm64` und liegt auf ghcr.io. Zusammen mit dem Release erscheint `IMAGE-DIGESTS` samt Signatur (derselbe Schlüssel wie beim Download-Archiv).
- Der Update-Dienst zieht im Kanal Stabil das Abbild, und zwar nur nach dem Digest aus der signierten Liste, und startet es ohne lokalen Bau. Ein Update dauert damit nicht mehr so lange, wie der Bau auf dem Gerät braucht (auf einem Raspberry Pi mehrere Minuten).
- Fehlt das Abbild (anderer Kanal, kein Netz, Signatur ungültig), baut das Gateway wie bisher lokal. Neuinstallationen können dasselbe mit `bash tools/abbild_holen.sh "$(cat VERSION)"` vor dem Start nutzen; `docs/installation.md` beschreibt es.

**Zu tun:** nichts. Der Update-Dienst auf dem Host nutzt das Abbild ab dem nächsten Update von selbst; ein bereits laufender Dienst muss dafür nicht neu eingerichtet werden.

## v1.17.10 — 2026-12-16 — Betriebsrolle „Nur Notbetrieb“: Direktversand mit Vorabprüfung

- In der Rolle „Nur Notbetrieb“ erscheint auf der Seite Notbetrieb die Karte **Versand nach außen (Direktversand)**: Ein Gateway, das nur den Ausfallschutz hält, hat keinen anderen Weg nach außen, deshalb gehört der Direktversand zur Rolle.
- **Vorab prüfen** ändert nichts und zeigt, ob Empfänger die Post annehmen würden: ausgehender Port 25, öffentliche Ausgangsadresse, SPF der Absenderdomäne für diese Adresse, PTR samt Vorwärtsauflösung und ob der HELO-Name dazu passt. Jeder offene Punkt nennt den nächsten Schritt (etwa den SPF-Eintrag, der zu setzen ist). Geprüft wird die eingetragene Adresse, auch bevor sie gespeichert ist.
- **Direktversand einrichten** schaltet die Betriebsart MX mit Adresse und HELO-Name ein. Ein bereits eingerichteter Smarthost bleibt unangetastet. Die Bereitschaft des Notbetriebs („Versand nach außen“) zeigt den Stand weiter an.

**Zu tun:** Bei der Rolle „Nur Notbetrieb“: Notbetrieb → Versand nach außen → Domäne, Adresse und HELO-Name eintragen, „Vorab prüfen“ und die offenen Punkte erledigen, dann „Direktversand einrichten“. Ohne die Rolle: nichts.

## v1.17.9 — 2026-12-16 — Notbetrieb: Kopie nur noch verschlüsselt auf der Platte

- Die Kopie des Ausfallschutzes (Datenbank und Mails, Kontakte, Termine) liegt nicht mehr im Klartext auf dem Datenträger: Die Datenbank ist mit SQLCipher (AES-256) verschlüsselt, jede Mail einzeln mit AES-256-GCM. Dateirechte schützten bisher nicht vor einem gestohlenen Datenträger, einem VM-Abbild oder einem Host-Backup.
- Der Datenschlüssel steht nie auf der Platte, in keinem Protokoll und in keinem Backup, sondern nur im Arbeitsspeicher. Auf der Platte liegen zwei Umschläge: einmal mit einer **Passphrase** (scrypt), und — wenn ein Key Vault eingerichtet ist — einmal mit einem Schlüssel `notbetrieb-kek` im Key Vault. Mit Key Vault entsperrt sich das Gateway nach dem Start selbst; ohne ihn gibt die Passphrase die Kopie nach jedem Neustart frei.
- Lässt sich der Schlüssel nicht entpacken (Key Vault nicht erreichbar, Zugriff entzogen, noch nicht eingerichtet), ruht der Abgleich der Kopie, und es wird nichts mehr geschrieben — auch nicht unverschlüsselt. Die Bereitschaftsprüfung (Aufgabe „Notbetrieb bereit machen“) nennt den Punkt „Verschlüsselung der Kopie“ mit dem nächsten Schritt. Das Lesen der Kopie meldet in diesem Zustand „gesperrt“.
- Auf der Seite Notbetrieb gibt es die Karte **Verschlüsselung der Kopie**: Einrichten (die Passphrase wird einmal angezeigt und verschwindet erst, wenn du bestätigst, sie abgelegt zu haben), Passphrase eingeben und Passphrase prüfen (Probe-Entschlüsselung, ändert nichts). Eine bereits vorhandene Klartext-Kopie wird beim Einrichten verschlüsselt.

**Zu tun:** Wenn der Ausfallschutz eingeschaltet ist: Notbetrieb → Verschlüsselung der Kopie → „Einrichten“ und die angezeigte Passphrase ausdrucken oder sicher ablegen. Bis dahin ruht der Abgleich. Ist ein Key Vault angebunden, braucht das Gateway dort das Recht, Schlüssel anzulegen und mit ihnen zu ent-/verpacken (Rolle „Key Vault Crypto Officer“ bzw. Berechtigungen create/wrapKey/unwrapKey); sonst bleibt es bei der Passphrase.

## v1.17.8 — 2026-12-16 — Betriebsrolle „Nur Notbetrieb“

- Neuer Schalter im Assistenten (Schritt „Betriebsart“, unter dem EXO-Ausfallschutz): **Nur Notbetrieb**. Das Gateway ist dann ausschließlich der Ausfallschutz, etwa als zweites Gateway neben dem produktiven. Es legt nichts im Tenant an und ändert nichts: keine Connectoren, keine Transportregeln, keine Verteilerlisten, keine Signatur, kein S/MIME, keine Abwesenheitsnotiz.
- Hintergrundläufe, die Postfächer, Gruppen, Regeln oder den Teams-Katalog im Tenant lesen oder schreiben, ruhen. Weiter laufen der Abgleich der Kopie, die Zertifikatspflege, die Zustellung wartender Post, der Direktversand samt Probe und die Plattenplatzprüfung. Die Schritte des Assistenten, die in Exchange anlegen, melden in dieser Rolle, dass sie nichts ändern.
- Eingehende Post wird in der Rolle nicht bearbeitet. Prüfungen der Abnahme, die ein Gateway im Mailfluss voraussetzen, entfallen wie im Modus Add-in.
- Die Rolle setzt den eingeschalteten Ausfallschutz voraus und lässt sich nicht mit dem Modus Add-in verbinden (der Notbetrieb braucht den Listener). Sie wirkt nach dem Speichern und einem Neustart des Gateways.

**Zu tun:** nichts. Die Rolle ist standardmäßig aus.

## v1.17.7 — 2026-12-15 — Fehlermeldungen des Hubs: Webseiten-Antworten lesbar

- Antwortet der Hub-Zugang mit einer Webseite statt mit einer Meldung (etwa „403 Forbidden“ eines Webservers oder Proxys davor), zeigt das Gateway nur noch deren sichtbaren Text, also Überschrift, Satz und Server-Zeile, bis 600 Zeichen. Zuvor füllten Doctype und Titel die 200 Zeichen, und der eigentliche Satz fehlte.

**Zu tun:** nichts.

## v1.17.6 — 2026-12-15 — „Meine Signatur“: Knöpfe im Blau des Gateways

- Die Seite „Meine Signatur“ (Aufgabenbereich in Outlook und Tab in Teams) verwendet für ihre Knöpfe dasselbe Blau wie die Weboberfläche und der Bereich „EXO Signatur“; zuvor war es ein anderer Blauton. Hell und dunkel gleichermaßen.

**Zu tun:** nichts.

## v1.17.5 — 2026-12-15 — Add-in „S/MIME-Optionen“: Optionen in zwei Karten

- Die fünf Schalter stehen in zwei abgesetzten Karten: „Beim Senden“ (signieren, verschlüsseln) und „Hinweise am Entwurf“ (Zertifikatsauswertung und die zwei Hinweiszeilen). Hell und dunkel gleichermaßen; die Schalter speichern wie bisher sofort.

**Zu tun:** nichts.

## v1.17.4 — 2026-12-15 — Add-in „S/MIME-Optionen“: die Zertifikatszeile nennt den Knopf

- Fehlt für einen Empfänger das Zertifikat und ist das Portal eingerichtet, steht in der Infoleiste jetzt „mit „Verschlüsseln“ geht die Mail über das Portal“ statt des Auslösers `#enc` im Betreff. Hat der Nutzer „Verschlüsseln“ schon gewählt, steht dort „die Mail geht über das Portal“. Das Verfassen-Add-in ohne Knopf nennt weiter den Auslöser.

**Zu tun:** nichts.

## v1.17.3 — 2026-12-15 — Add-in „S/MIME-Optionen“: die Leiste erscheint schneller

- Das Add-in holt das Anmelde-Token je Ereignis nur noch einmal. Optionen, Zertifikatsabruf und Prüfung beim Senden warteten bisher nacheinander jeweils auf eine eigene Token-Anfrage; gleichzeitige Aufrufe teilen jetzt eine Anfrage, und ein gerade geholtes Token gilt eine Minute weiter. Das verkürzt vor allem den ersten Start nach dem Hochfahren.

**Zu tun:** nichts.

## v1.17.2 — 2026-12-15 — Zertifikatsbestellung nennt die Tenant-ID

- Jede Zertifikatsbestellung über den Zertifikatsdienst enthält die Tenant-ID des Gateways. Die Zertifizierungsstelle weist den Endkunden darüber aus; Kunden, die nur Zertifikate beziehen, brauchen dafür keine Lizenz. Die Tenant-ID wird ausschließlich mit der Bestellung übermittelt, für keinen anderen Abruf.

**Zu tun:** nichts.

## v1.17.1 — 2026-12-15 — Aktualisieren: der Lauf ist sofort zu sehen

- Nach dem Klick auf „Jetzt aktualisieren“ bleibt der Knopf gesperrt und zeigt den drehenden Pfeil, und der Kasten „Update läuft …“ erscheint sofort. Die Seite wirkt zwischen dem Start und der ersten Statusabfrage nicht mehr untätig.

**Zu tun:** nichts.

## v1.17.0 — 2026-12-15 — Stabil-Release: Zusammenfassung seit v1.16.0

v1.17.0 ist das nächste Stabil-Release nach v1.16.0 und entspricht inhaltlich v1.16.37. Schwerpunkte:

- **Zustellung ohne Verlust und ohne Doppel.** Doppelt eingelieferte Nachrichten werden nur einmal zugestellt, auch bei gleichzeitiger Verarbeitung und bei abweichender Exchange-Kennung; das Mail-Protokoll führt sie als eigene Aktion (v1.16.4–1.16.12). Mehrere Mails werden gleichzeitig bearbeitet (v1.16.6). Nachgestellte Mails schließen ihren Zustellfehler im Protokoll ab (v1.16.17).
- **S/MIME.** Selbst verschlüsselte und signierte Post des Absenders bleibt unangetastet; bei Post an ein fremdes Zertifikat erscheint ein Hinweis statt eines Fehlers; die Entschlüsselung über den Key Vault funktioniert nach einer Zertifikatserneuerung (v1.16.10, v1.16.13, v1.16.14).
- **Add-ins.** „S/MIME-Optionen“: Hinweise sind abwählbar, die Standardwahl „verschlüsseln“ ist einstellbar, die Infoleiste nennt die Art des Sendens und trägt größere Symbole; die Prüfung der Signatur beim Senden steht unter *Einstellungen → S/MIME* (v1.16.20, v1.16.21, v1.16.34, v1.16.36, v1.16.37). Das Verfassen-Add-in zeigt den Zertifikatshinweis auch bei Antworten und Weiterleitungen (v1.16.33). Die Seite „Meine Signatur“ hat einen Reiter für die S/MIME-Optionen (v1.16.9). Die Einrichtungskarte „Outlook Add-in“ ist übersichtlicher (v1.16.35).
- **Abwesenheit.** Der Abgleich liest und schreibt gebündelt, wartet bei Drosselung durch Microsoft und wiederholt, meldet eine nicht erreichbare lokale Exchange als einen Zustand, hält die Einstellungsdatei klein und läuft auch bei erzwungenem FIPS-Modus (v1.16.18–1.16.32).
- **Betrieb.** Weboberfläche hinter Proxys und TCP-Weichen mit echter Client-Adresse und PROXY-Protokoll (v1.16.22, v1.16.24); Aufgaben zum ablaufenden Zertifikat des SMTP-Listeners (v1.16.2, v1.16.3); sicheres Schreiben von Dateien (v1.16.16); Übersicht mit der Größe der Einstellungsdatei (v1.16.29, v1.16.31).

**Zu tun:** Aktualisiere im Microsoft 365 Admin Center unter Einstellungen → Integrierte Apps das Add-in „S/MIME-Optionen“ (Manifest erneut hochladen) und stimme der Änderung zu. Die Verteilung an die Postfächer dauert bis zu 72 Stunden; die Aufgabe „… im Admin Center aktualisieren“ führt durch die Schritte und verschwindet mit dem Aktualisieren.

## v1.16.37 — 2026-12-15 — Symbole der Infoleiste größer

- Schloss, Siegel und Hinweis-Symbol füllen ihre Fläche jetzt fast ganz und wirken in der Infoleiste so groß wie die Symbole von Outlook selbst. Ein neu gerendertes Symbol ändert zudem die Fassung des Add-ins „S/MIME-Optionen“, damit Outlook das neue Bild lädt.

**Zu tun:** Aktualisiere im Microsoft 365 Admin Center unter Einstellungen → Integrierte Apps das Add-in „S/MIME-Optionen“ (Manifest erneut hochladen) und stimme der Änderung zu; die Verteilung dauert bis zu 72 Stunden.

## v1.16.36 — 2026-12-15 — „Signatur beim Senden noch einmal prüfen“ unter Einstellungen → S/MIME

- Der Schalter steht jetzt unter Einstellungen → S/MIME → Add-in, bei den anderen Optionen des Add-ins „S/MIME-Optionen wählen“, und nicht mehr in der Einrichtungskarte „Outlook Add-in“. Die Prüfung tauscht beim Senden einer neuen Mail die Signatur aus, wenn sich die Empfänger geändert haben; sie läuft über dieses Add-in. Der Wert bleibt erhalten.

**Zu tun:** nichts.

## v1.16.35 — 2026-12-15 — Einrichtung: Karte „Outlook Add-in“ übersichtlicher

- Die Karte beschreibt die Bereitstellung der Add-ins einmal für alle drei, statt je Add-in mit eigenen Schritten. Jedes Add-in hat darunter dieselbe Zeile mit Manifest-Adresse, Kopieren, Herunterladen und Erreichbarkeit prüfen sowie der Fassung.
- Die Add-ins heißen wie im Admin Center: „Signatur einfügen & Abwesenheit verwalten“, „Signatur automatisch einfügen“, „S/MIME-Optionen wählen“; die Teams-App („Signatur & Abwesenheit verwalten“) hat einen eigenen Abschnitt mit eigener Beschreibung.
- Die Gateway-Adresse steht einmal oben. Texte sind kürzer; Fehlersuche, Hinweise für Exchange lokal und die Beschreibung der Prüfung beim Senden stehen in der Dokumentation (Link „Mehr dazu“).

**Zu tun:** nichts.

## v1.16.34 — 2026-12-15 — S/MIME-Optionen: Hinweise abwählbar, Symbole, „standardmäßig verschlüsseln“

- **Hinweise abwählbar:** In den S/MIME-Optionen (Aufgabenbereich des Add-ins und Reiter „S/MIME“ in „Meine Signatur“) schaltet jeder Nutzer die Hinweiszeilen einzeln ab: „Wird signiert/verschlüsselt gesendet“, „Wird ohne S/MIME gesendet“ und die Zertifikatsauswertung. Ab Werk sind alle an; gespeichert wird nur die Abweichung je Postfach.
- **Symbole in der Infoleiste:** Die Zeile trägt ein Schloss, wenn die Mail verschlüsselt, ein Siegel, wenn sie signiert gesendet wird; das (i) steht nur bei „Wird ohne S/MIME gesendet“ und bei Meldungen.
- **„Alle Mails standardmäßig verschlüsseln“:** Ist das Gateway-Portal nicht aktiviert, bleibt die Option ausgegraut mit dem Hinweis „Nur verfügbar bei aktiviertem Gateway-Portal, frage ggf. deine(n) Administrator(in).“ Mit aktiviertem Portal ist sie wählbar; eingeschaltet erscheint der gelbe Hinweis „Achtung: Mails an Empfänger ohne Zertifikat werden über das Gateway-Portal zugestellt.“ Das Gateway verschlüsselt dann jede Mail, für die der Nutzer weder „Signieren“ noch „Ohne S/MIME“ gewählt hat; rein interne Mails bleiben unverändert. Wird das Portal abgeschaltet, wirkt die Wahl nicht mehr. Das Verschlüsseln-Schloss und die Infoleiste zeigen den Standard von Anfang an.
- **Add-in „S/MIME-Optionen“:** Die Gruppe im Menüband heißt „S/MIME-Optionen“ (statt des Gateway-Namens), der Knopf für die Einstellungen „Einstellungen“.
- **Fassung des Add-ins „S/MIME-Optionen“:** Die Fassung ist wie bei den anderen Add-ins die Gateway-Version, mit der sich das Manifest zuletzt inhaltlich geändert hat (hier 1.16.34), und steht in der Einrichtung mit Datum. Sie steigt nur bei einer Änderung des Manifests.
- **Betreff ohne Vermerke:** Antworten und Weiterleitungen tragen den Vermerk der empfangenen Mail („AW: [verschlüsselt] Vertrag“) nicht mehr hinaus. Das Add-in „S/MIME-Optionen“ nimmt ihn beim Öffnen der Antwort aus dem Betreff (nach dem Vorschalten von „Verschlüsseln“, das ihn als Erkennungszeichen braucht); das Gateway entfernt ihn zusätzlich bei jeder ausgehenden Mail, auch bei Clients ohne Add-in. Beides folgt dem Schalter „Betreff-Tag-Stacking verhindern“ unter Einstellungen → S/MIME und den dort eingestellten Namen der Vermerke.

**Zu tun:** Aktualisiere im Microsoft 365 Admin Center unter Einstellungen → Integrierte Apps das Add-in „S/MIME-Optionen“ (Manifest erneut hochladen) und stimme der Änderung zu. Die Verteilung an die Postfächer dauert bis zu 72 Stunden; die Aufgaben „… im Admin Center aktualisieren“ führen durch die Schritte und verschwinden, sobald die neue Fassung angekommen ist. Auf Exchange lokal die Add-ins mit den Befehlen der Einrichtungsseite erneut bereitstellen. Die Hinweise, das Symbol der Infoleiste und „standardmäßig verschlüsseln“ wirken ohne neue Fassung; das neue Symbol, der Gruppenname und der Knopf „Einstellungen“ erscheinen erst mit ihr.

## v1.16.33 — 2026-12-14 — Verfassen-Add-in: Zertifikatshinweis auch bei Antworten und Weiterleitungen

- Beim Antworten, Allen antworten und Weiterleiten steht der Hinweis zu den Empfängerzertifikaten („Alle Empfänger haben ein Zertifikat“ bzw. „1 von 2 Empfängern ohne“) jetzt sofort beim Öffnen des Entwurfs da. Bisher erschien er erst, nachdem ein Empfänger geändert wurde. Die Signatur wird dabei nicht aufgehalten.

**Zu tun:** nichts.

## v1.16.32 — 2026-12-14 — Abwesenheit: Zustand wird auch für nicht erreichbare Postfächer verkleinert

- Die Umstellung des gemerkten Abwesenheitszustands auf kurze Kennungen gilt jetzt für alle Postfächer, auch für solche, die ein Lauf übersprungen hat (z. B. weil die lokale Exchange nicht erreichbar ist). Zugriff auf Exchange ist dafür nicht nötig.

**Zu tun:** nichts.

## v1.16.31 — 2026-12-14 — Übersicht: Kachel „Einstellungsdatei“ ruhiger

- Unter 5 MB zeigt die Kachel nur die Größe; die Schreibdauer erscheint ab 100 ms. Ab 5 MB nennt sie die größten Bereiche mit verständlichem Namen (z. B. „Abwesenheit“).

**Zu tun:** nichts.

## v1.16.30 — 2026-12-14 — Abwesenheit: läuft auch auf Systemen mit erzwungenem FIPS-Modus

- Der Abwesenheits-Abgleich verwendet für seine Vergleichskennungen SHA-1 ausdrücklich als nicht sicherheitsrelevant. Auf Hosts, deren OpenSSL im FIPS-Modus SHA-1 für Sicherheitszwecke sperrt, läuft der Abgleich dadurch ohne Fehler.

**Zu tun:** nichts.

## v1.16.29 — 2026-12-14 — Übersicht: Größe der Einstellungsdatei

- Die Übersicht zeigt die Größe der Einstellungsdatei, die Dauer des letzten Schreibvorgangs und den größten Schlüssel. Ab 5 MB ist die Kachel orange, ab 10 MB rot und nennt die drei größten Schlüssel; ab 10 MB steht außerdem höchstens einmal am Tag eine Warnung im Protokoll. Jede Speicherung schreibt die ganze Datei, daher macht eine große Datei jede Speicherung langsamer.

**Zu tun:** nichts.

## v1.16.28 — 2026-12-14 — Abwesenheit: kleinerer Zustand in der Einstellungsdatei

- Der Abwesenheits-Abgleich merkt sich je Postfach nur noch eine kurze Kennung der zuletzt gesetzten Texte statt der Texte selbst. Die Einstellungsdatei bleibt dadurch auch bei mehreren tausend Postfächern klein, und jede Speicherung in der Oberfläche schreibt weniger.
- Bestehende Einträge werden beim nächsten Abgleich automatisch umgestellt; es wird nichts neu gesetzt.

**Zu tun:** nichts.

## v1.16.27 — 2026-12-14 — Abwesenheit: Kalender gebündelt, weniger Schreibvorgänge, ruhigeres Protokoll

- Der Abwesenheits-Abgleich liest auch die Kalender gebündelt (bis zu 20 Abfragen in einer Anfrage an Microsoft Graph). Der Ablauf des Kalender-Zwischenspeichers ist je Postfach um bis zu 20 % verkürzt und dadurch über die Zeit verteilt; nach einem Neustart oder dem Knopf „Kalender jetzt lesen“ lesen nicht mehr alle Postfächer im selben Moment.
- Der Abgleich schreibt `settings.json` nur noch, wenn sich Zustand oder Zählung ändern, und dann in einem Vorgang statt in zweien. Speichert die Oberfläche während eines Laufs den Eintrag eines Postfachs, bleibt diese Änderung erhalten und wird nicht mehr von der älteren Fassung des Laufs überschrieben.
- Ist die lokale Exchange nicht erreichbar, steht im Protokoll eine einzige Warnung mit Ursache statt je einer Zeile pro Hybrid-Postfach.

**Zu tun:** nichts.

## v1.16.26 — 2026-12-14 — Abwesenheit: Ursache bei nicht erreichbarer lokaler Exchange

- Die Meldung zu übersprungenen Hybrid-Postfächern nennt jetzt die Ursache: „Anmeldung abgelehnt (Zugangsdaten prüfen)“ verlangt eine Handlung, „nicht erreichbar (Verbindung/TLS/ausgelastet)“ meist nicht. Sie steht im Protokoll, im Dashboard und im Tagesbericht; die Zählung bleibt „übersprungen“.

**Zu tun:** nichts.

## v1.16.25 — 2026-12-14 — Abwesenheit: nicht erreichbare lokale Exchange als ein Zustand

- Ist die Anbindung an die lokale Exchange nicht erreichbar, zählte der Abwesenheits-Abgleich jedes betroffene Postfach einzeln als Fehler. Jetzt steht dort EINE Meldung: „On-Prem-Exchange nicht erreichbar, N Postfächer übersprungen“ — im Protokoll, im Dashboard (Kasten „Zentrale Abwesenheit“) und im Tagesbericht. Fehler eines einzelnen Postfachs bleiben Fehler.
- Die Abschlusszeile des Abgleichs nennt die Dauer mit einer Nachkommastelle und die Zahl der übersprungenen Postfächer.

**Zu tun:** nichts.

## v1.16.24 — 2026-12-14 — Weboberfläche hinter TCP-Weichen: PROXY-Protokoll

- Reicht eine Weiche oder ein Lastverteiler die HTTPS-Verbindung auf TCP-Ebene durch (etwa nginx `stream` oder HAProxy im TCP-Modus), gibt es keinen `X-Forwarded-For`-Kopf; das Gateway sah als Absender nur die Weiche. Die Weboberfläche liest jetzt einen vorangestellten PROXY-Vorspann (v1 und v2) vor dem TLS-Aufbau und verwendet die darin genannte Ursprungsadresse für Anmeldebegrenzung, Sperren und Protokoll. Der Vorspann gilt nur für Verbindungen von Adressen aus Einstellungen → Erweitert → „Proxys vor der Weboberfläche“; von anderen Quellen wird er nicht ausgewertet, damit niemand seine Adresse selbst festlegen kann. Ein eingetragener Proxy, der keinen Vorspann sendet, wird wie bisher behandelt; ein unvollständiger oder fehlerhafter Vorspann schließt die Verbindung.

**Zu tun:** nichts. Wer eine solche Weiche betreibt, trägt ihre Adresse unter „Proxys vor der Weboberfläche“ ein, startet das Gateway neu und schaltet in der Weiche das PROXY-Protokoll für diese Verbindung ein (nginx: `proxy_protocol on;` im `stream`-Server). Die Weiche und das Gateway müssen es gemeinsam einschalten, sonst bricht die Verbindung ab.

## v1.16.23 — 2026-12-14 — Abwesenheit: Lesen gebündelt, kürzerer Abgleich bei vielen Postfächern

- Der Abwesenheits-Abgleich liest die Abwesenheitseinstellung und die noch nicht gemerkten Benutzerprofile aller Postfächer jetzt gebündelt (bis zu 20 Abfragen in einer Anfrage an Microsoft Graph) statt einzeln. Bei vielen Postfächern verkürzt das den Lauf deutlich, ohne dass sich Ergebnis oder Berechtigungen ändern. Bei Drosselung durch Microsoft (HTTP 429) wartet der ganze Lauf auf die längste genannte Wartezeit und wiederholt die betroffenen Abfragen gebündelt; bei Serverfehlern (5xx) folgt eine Wiederholung, danach die Einzelabfrage.
- Die gemerkten Benutzerprofile laufen nicht mehr alle im selben Augenblick ab, sondern gestreut innerhalb einer Stunde.

**Zu tun:** nichts.

## v1.16.22 — 2026-12-14 — Weboberfläche hinter Proxys: echte Client-Adresse nur von vertrauten Proxys

- Steht ein Reverse-Proxy, eine Weiche oder ein Lastverteiler vor dem Gateway, sah es als Absender aller Anfragen nur dessen Adresse. Begrenzungen von Anmeldeversuchen und Meldungen, Sperren nach Fehlversuchen und die Protokollzeilen trafen dann alle Nutzer gemeinsam. Neu unter Einstellungen → Erweitert → „Proxys vor der Weboberfläche“: Die eingetragenen Adressen (einzeln oder als Netz) gelten als vertraute Proxys, und für Verbindungen von ihnen zählt die Adresse aus dem Kopf `X-Forwarded-For`. Von anderen Verbindungen wird der Kopf ignoriert, damit niemand seine Adresse selbst festlegen kann; die eigene Maschine (127.0.0.1) gilt immer. Leer lassen, wenn nichts vor dem Gateway steht. Die Einstellung wirkt nach einem Neustart.

**Zu tun:** nichts. Steht ein Proxy oder Lastverteiler vor dem Gateway, trage seine Adresse unter Einstellungen → Erweitert → „Proxys vor der Weboberfläche“ ein und starte das Gateway neu; der Proxy muss `X-Forwarded-For` setzen.

## v1.16.21 — 2026-12-14 — Senden-Add-in: Ereigniszähler gehen nicht mehr verloren, Infoleiste meldet ihre Teilzeiten

- Die Ereigniszähler des Add-ins „S/MIME-Optionen“ wurden bisher bis zu 30 Sekunden gesammelt gemeldet. Beendet Outlook die Laufzeit eines Ereignisses früher, gingen die gesammelten Zählungen verloren; „Empfänger geändert“ blieb dadurch oft bei 0. Jetzt meldet jede Laufzeit das erste Ereignis sofort und alle weiteren spätestens eine Sekunde später, beim Verlassen der Seite den Rest. Der Zähler-Endpunkt hat zusätzlich zur Obergrenze für das ganze Gateway (3000 je Minute) eine Grenze je Quelladresse (600 je Minute); darüber antwortet er mit 429, was das Add-in ignoriert.
- Erscheint die Infoleiste im Verfassen-Fenster erst nach mehr als einer Sekunde, schreibt das Gateway eine Zeile mit den Teilzeiten ins Protokoll (Anmeldung, Optionen, Zertifikate, Leiste gesetzt, je ab dem Ereignis). So ist ablesbar, wo die Zeit bleibt. Schnelle Verfassen-Fenster erzeugen keine Zeile.

**Zu tun:** nichts. Outlook übernimmt die neue Fassung des Add-ins beim nächsten Laden des Manifests.

## v1.16.20 — 2026-12-14 — S/MIME-Optionen: Infoleiste nennt die Art des Sendens auch ohne Signatur

- Ist „Alle Mails standardmäßig signieren“ aus und der Zertifikatshinweis an, zeigte die Infoleiste im Verfassen-Fenster nur „Zertifikat: 1 von 1 Empfängern ohne …“. Jetzt steht davor „Wird ohne S/MIME gesendet“, wie bei den anderen Arten des Sendens. Ohne Zertifikatshinweis bleibt die Leiste in diesem Fall weiter leer.

**Zu tun:** nichts. Outlook übernimmt die neue Fassung des Add-ins nach dem nächsten Laden des Manifests.

## v1.16.19 — 2026-12-14 — Abwesenheits-Abgleich: Drosselung steht mit Wartezeit im Protokoll

- Wartet der Abgleich der automatischen Antworten wegen einer Drosselung durch Microsoft (HTTP 429), schreibt das Gateway eine Zeile mit dem Wert aus `Retry-After` und der gewählten Pause ins Protokoll. Betreiber sehen so, wie lange und wie oft Microsoft bremst, nicht nur die Zahl der Drosselungen.

**Zu tun:** nichts.

## v1.16.18 — 2026-12-14 — Abwesenheits-Abgleich: bei Drosselung durch Microsoft warten und wiederholen

- Antwortet Microsoft beim Abgleich der automatischen Antworten mit HTTP 429 (Drosselung), warten jetzt alle laufenden Abfragen des Abgleichs gemeinsam die in `Retry-After` genannte Zeit (höchstens 60 Sekunden, ohne Angabe 5 Sekunden) und wiederholen die betroffene Abfrage bis zu dreimal. Bisher zählte jede 429-Antwort als Fehler dieses Postfachs, und die übrigen Abfragen fragten ungebremst weiter. Bei vielen Postfächern bleiben so weniger Postfächer bis zum nächsten Takt unbearbeitet. Gelingt es auch nach den Wiederholungen nicht, bleibt es beim Fehler und der nächste Takt versucht es erneut. Die Zeile unter „Kalender jetzt lesen“ zählt weiterhin jede 429-Antwort.

**Zu tun:** nichts.

## v1.16.17 — 2026-12-14 — Nachgestellte Mails schließen ihren Zustellfehler im Protokoll ab

- Scheitert die Zustellung vorübergehend (etwa „451 4.3.2 Temporary server error“ vom Zielserver), nimmt das Gateway die Mail an, legt sie in die Warteschlange und stellt sie später automatisch zu. Im Mail-Protokoll stand dazu nur die Zeile „Zustellfehler“, auch nachdem die Mail längst angekommen war. Jetzt folgt bei Erfolg die Zeile „Verzögert zugestellt“ mit Absender, Empfängern, Betreff, Message-ID und der Zahl der Versuche — beim automatischen Nachstellen ebenso wie bei der Freigabe in der Oberfläche. Scheitert die Wiederholung, bleibt es beim Fehler.
- Mails aus Wartung oder Schleifenverdacht sind keine Zustellfehler und bekommen die Zeile nicht.

**Zu tun:** nichts.

## v1.16.16 — 2026-12-14 — Dateien sicher schreiben, Speicherleiste nennt den richtigen Abschnitt

- Einstellungs-, Schlüssel- und Zertifikatsdateien werden erst auf den Datenträger geschrieben und dann umbenannt; unter Linux wird zusätzlich das Verzeichnis gesichert. Ein Stromausfall zwischen Schreiben und Umbenennen lässt keine leere Datei mehr zurück. Unter Windows entfällt die Verzeichnissicherung. Das Schreiben dauert minimal länger (ein zusätzlicher Schreibabschluss je Datei); geschrieben wird nur beim Ändern von Einstellungen oder bei Schlüsselvorgängen.
- Die Speicherleiste („nicht gespeichert“) nennt bei Karten mit mehreren Abschnitten den Abschnitt direkt vor dem Knopf statt den ersten der Karte. Knöpfe, die eine ganze Karte speichern, tragen ihren Namen selbst (Benachrichtigungen, EWS-Zugriffsbereich, S/MIME-Signieren, Portal, Schlüsselpasswort, Quelle der Bausteine).
- Im Mail-Protokoll steht bei unverändert weitergegebener S/MIME-Post des Absenders jetzt auch dann „verschlüsselt“ oder „signiert“, wenn Exchange die Hülle als TNEF oder als `smime.p7m`-Anhang liefert; bisher stand dort der Sammeltext „mit S/MIME versehen“.

**Zu tun:** nichts.

## v1.16.15 — 2026-12-14 — Self-Service: Reiter erscheinen ohne Wartezeit

- Die Self-Service-Seite `/self` wählte den Reiter erst, nachdem die S/MIME-Optionen geladen waren. Bis zur Antwort stand der Inhalt ohne gewählten Reiter da, bei langsamer Verbindung spürbar. Jetzt stehen Abwesenheit, Signatur und Antwort-Signatur sofort, und der Reiter „S/MIME“ kommt dazu, sobald die Optionen da sind. War „S/MIME“ zuletzt der gewählte Reiter, wird er danach wieder geöffnet, solange nichts anderes angeklickt wurde.

**Zu tun:** nichts.

## v1.16.14 — 2026-12-14 — Post an ein fremdes Zertifikat: Hinweis statt Fehler

- Ist eine eingehende verschlüsselte Mail an ein Zertifikat verschlüsselt, das das Gateway für den Empfänger nicht führt (Aussteller und Seriennummer bzw. Schlüsselkennung passen zu keinem seiner Zertifikate), ist das ein erwarteter Fall. Das Gateway stellt die Mail unverändert zu, schreibt eine Warnung statt eines Fehlers und im Mail-Protokoll „Durchgereicht“ mit dem Grund „an fremdes Zertifikat verschlüsselt“. Der Fall zählt nicht mehr als Entschlüsselungsfehler und löst keinen Fehleralarm aus.
- Passt die Mail zu einem Zertifikat des Gateways und die Entschlüsselung scheitert trotzdem (Schlüssel passt nicht zum Zertifikat, Key Vault nicht erreichbar), bleibt es ein Fehler mit Zeile „Entschlüsselung fehlgeschlagen“ im Mail-Protokoll.

**Zu tun:** nichts.

## v1.16.13 — 2026-12-14 — Selbst verschlüsselte und signierte Post des Absenders bleibt unangetastet

- Verschlüsselt oder signiert ein Absender seine Mail selbst (Outlook mit eigenem Zertifikat), reicht das Gateway sie unverändert weiter: keine Vorlage, keine Signatur, keine Neusignierung. Das gilt auch, wenn Exchange die Hülle als TNEF (winmail.dat) oder als Anhang `smime.p7m` anliefert. Bisher wurde die Hülle dort zur Anlage einer neu signierten Mail und war für den Empfänger nicht mehr als verschlüsselte Nachricht erkennbar; eine Absender-Signatur ging beim Einsetzen der Vorlage verloren.
- **Geändert:** Verschlüsselt ein INTERNER Absender eine Mail selbst, wird sie beim Eingang nicht mehr entschlüsselt, auch wenn der Empfänger einen Schlüssel im Gateway hat; ebenso wird eine Signatur eines internen Absenders nicht abgenommen. Die Mail bleibt verschlüsselt im Postfach, der Empfänger braucht dafür Outlook mit seinem Schlüssel. Post von außen wird wie bisher entschlüsselt.
- Jede so weitergereichte Mail steht im Mail-Protokoll als „Durchgereicht“ mit dem Grund (vom Absender verschlüsselt bzw. signiert).
- Ein Empfänger, für den das Gateway kein Zertifikat führt, ist kein Kandidat für die Entschlüsselung mehr; die Mail wird mit Hinweis und Protokollzeile „kein Schlüssel“ durchgereicht, nicht als Fehler.

**Zu tun:** nichts. Wer interne Mails bisher im Gateway entschlüsseln ließ, stellt sicher, dass die Empfänger Outlook mit ihrem Schlüssel nutzen.

## v1.16.12 — 2026-12-14 — Doppelt eingelieferte Nachrichten im Mail-Protokoll

- Wird dieselbe Nachricht mehrfach eingeliefert und nur einmal zugestellt, steht jede unterdrückte Einlieferung jetzt als eigene Zeile „Doppelt, nicht erneut“ (Aktion `duplikat_unterdrueckt`) im Mail-Protokoll, mit Absender, Empfängern, Betreff und Message-ID. Bisher zeigte nur der Tagesbericht die Zahl; das Protokoll führte allein die zugestellte Einlieferung.
- Die Zeilen folgen der üblichen Aufbewahrung des Protokolls (kurze Frist wie bei normaler Post).

**Zu tun:** nichts.

## v1.16.11 — 2026-12-14 — Self-Service: vier Reiter bleiben in einer Zeile

- Sind in `/self` vier Reiter sichtbar (mit „S/MIME“), blieb der vierte bei breiterer Systemschrift nicht in der Zeile, sondern rutschte darunter. Die Reiterleiste bricht bei vier Reitern nicht mehr um; die Reiter werden schmaler, „Antwort-Signatur“ bricht notfalls am Bindestrich.

**Zu tun:** nichts.

## v1.16.10 — 2026-12-14 — Entschlüsselung über den Key Vault nach einer Zertifikatserneuerung

- Mails, die ein Partner noch an das **frühere** Zertifikat verschlüsselt, lassen sich mit Key-Vault-Schlüsseln wieder lesen. Das Gateway sucht den passenden Empfängereintrag über alle Zertifikate des Postfachs (Aussteller und Seriennummer) und entschlüsselt mit der Schlüsselversion im Vault, die zu diesem Zertifikat gehört. Jeder Import legt unter demselben Schlüsselnamen eine neue Version an; bisher rechnete der Vault immer mit der jüngsten.
- Im Modus „strict“ (kein lokaler Schlüssel) wird das Zertifikat jetzt auch dann gefunden, wenn weder `key.pem` noch `key.pem.bak` vorliegt. Bisher meldete die Entschlüsselung dort „no cert“ und die Mail blieb verschlüsselt.
- Alte Schlüsselversionen müssen im Vault erhalten bleiben (nicht endgültig löschen, Purge Protection empfohlen).

**Zu tun:** nichts. Bestehende Schlüssel werden anhand ihres öffentlichen Teils der passenden Version zugeordnet.

## v1.16.9 — 2026-12-14 — S/MIME-Optionen auch im Self-Service und im Teams-Tab

- Die Seite „Meine Signatur“ (Browser, Teams-Tab, Aufgabenbereich) hat einen Reiter **S/MIME-Optionen**, sobald du die S/MIME-Optionen für Nutzer freigeschaltet hast. Jeder Nutzer wählt dort seine Standardwerte für „Alle Mails signieren“ und „Zertifikatshinweis einblenden“; jeder Schalter gilt sofort und meldet am Ort, ob er gespeichert wurde. Was du als Betreiber festlegst, ist gesperrt und trägt den Hinweis „Diese Option hat dein Administrator festgelegt“. „Alle Mails verschlüsseln“ bleibt gesperrt.
- Der Reiter nutzt dieselben Endpunkte und dieselben Betreiber-Einstellungen wie der Aufgabenbereich im Senden-Add-in; eine Wahl gilt in beiden. Ohne Freigabe erscheint der Reiter nicht.

**Zu tun:** nichts.

## v1.16.8 — 2026-12-14 — Doppelte Einlieferung: abweichende Exchange-Kennung wird zugestellt

- Trägt eine erneut eingelieferte Nachricht eine andere Exchange-Kennung (Network-Message-Id) als die schon zugestellte, wird sie zugestellt statt geparkt; ob es eine Wiedereinlieferung oder der zurückgekommene eigene Versand ist, lässt sich daran nicht sicher sagen. Der Tagesbericht zeigt den Fall als „Wiedereinlieferung mit neuer Kennung zugestellt“. Schleifen fängt wie bisher die Markierung `X-Sig-Applied` ab.

**Zu tun:** nichts.

## v1.16.7 — 2026-12-14 — Doppelt eingelieferte Nachrichten werden nur einmal zugestellt

- Liefert Exchange dieselbe Nachricht mehrfach ein (Wiederholung nach Zeitablauf, mehrere Verbindungen zugleich), stellt das Gateway sie nur einmal zu — in jedem Zustellmodus, nicht mehr nur über Graph. Maßgeblich sind Message-ID, Datum und Empfängerliste. Eine gleichzeitige zweite Einlieferung wartet auf das Ergebnis der ersten.
- Gemeldet wird nur eine vollständig angenommene Zustellung. Ist sie gescheitert oder wurden Empfänger in die Warteschlange gestellt, wird die erneute Einlieferung ganz normal zugestellt; es geht nichts verloren.
- Kommt der eigene Versand mit anderer Exchange-Kennung zurück, wird die Mail geparkt statt verworfen.
- Neue Kennzahlen im Tagesbericht: „Doppelt eingelieferte Nachrichten nicht erneut zugestellt“ und „Rücklauf eigener Post geparkt“ (erscheinen, sobald es vorkam). Das Protokoll nennt die Message-ID.

**Zu tun:** nichts.

## v1.16.6 — 2026-12-14 — Mehrere Mails gleichzeitig bearbeiten

- Der SMTP-Listener bearbeitet bis zu 32 eingelieferte Mails gleichzeitig. Bisher wartete jede Einlieferung, bis alle davor fertig waren; bei vielen gleichzeitigen Verbindungen lief der Absender in seinen Zeitablauf und lieferte später erneut.
- Sind alle Arbeiter belegt, lehnt der Listener sofort vorübergehend ab (451 4.3.2); der Absender wiederholt später. Im Tagesbericht erscheint dazu die Zeile „Listener ausgelastet“, sobald es vorkam.
- Neue Einstellung *Erweitert → SMTP → Gleichzeitig bearbeitete Mails* (1–256, Vorgabe 32, wirkt nach einem Neustart).

### Geändert
- Die Reihenfolge, in der Mails desselben Absenders zugestellt werden, kann von der Reihenfolge der Einlieferung abweichen, wenn mehrere gleichzeitig eingehen.

**Zu tun:** nichts.

## v1.16.5 — 2026-12-14 — Postfix-Protokoll in Ortszeit (Direktversand)

- Der Postfix-Container des Direktversands liest die Zeitzone aus der Datei `zeitzone` im gemeinsamen Datenordner und schreibt sein Protokoll in dieser Ortszeit. Ohne die Datei oder bei einem unbekannten Zonennamen bleibt es bei UTC. Ändert sich die Zone, startet sich der Container neu; die Warteschlange liegt im Volume.

**Zu tun:** nichts.

## v1.16.4 — 2026-12-14 — Schutz vor Doppelversand hält bei gleichzeitiger Verarbeitung

- Die Erkennung „dieselbe Mail schon bearbeitet“ (Aufräumen der Gesendet-Kopie) und die Sperre gegen doppeltes Senden über Graph prüfen und tragen jetzt unter einer Sperre ein. Zwei gleichzeitige Einlieferungen mit derselben Message-ID und denselben Empfängern senden damit nie beide; die zweite wartet und sieht das Ergebnis der ersten. Andere Empfängerlisten (aufgespaltene Teile derselben Mail) laufen unabhängig.

**Zu tun:** nichts.

## v1.16.3 — 2026-12-14 — Aufgabe zum Listener-Zertifikat: eine Aufgabe je Zertifikat

- Die Aufgabe „Ablaufendes Zertifikat des SMTP-Listeners erneuern“ meldet nur noch das separate Zertifikat (*Erweitert → SMTP-Zertifikat (separat)*). Das gemeinsame Zertifikat meldet weiterhin die Aufgabe „TLS-Zertifikat beziehen oder erneuern“, damit für dasselbe Zertifikat nicht zwei Aufgaben offen sind.

**Zu tun:** nichts.

## v1.16.2 — 2026-12-14 — Aufgabe: ablaufendes Zertifikat des SMTP-Listeners

- Du bekommst rechtzeitig Bescheid, wenn ein Zertifikat des SMTP-Listeners abläuft: Die neue Aufgabe „Ablaufendes Zertifikat des SMTP-Listeners erneuern“ erscheint, sobald das separate (*Erweitert → SMTP-Zertifikat (separat)*) oder das gemeinsame Zertifikat in 14 Tagen oder weniger abläuft, abgelaufen oder nicht lesbar ist. Sie verlinkt die Karte, die Abnahme zeigt den Punkt offen.
- Das separate Zertifikat ist die Vorgabe, wenn ein Absender keinen oder einen unpassenden Namen angibt; ein abgelaufenes lässt Verbindungen scheitern. Die Prüfung liest dieselbe Zertifikatsliste wie der Listener selbst.

**Zu tun:** nichts.

## v1.16.1 — 2026-12-14 — Nach v1.16.0: Sammelbestellung, Abwesenheits-Abgleich, Übersicht, Verfassen-Add-in, Protokoll

### Anzeige: Graph-Token „unbekannt“, Warnbox am Verschlüsseln-Haken, Darstellungskorrekturen

- `/health` meldet `graph_token: null` (unbekannt), solange seit dem Start noch kein Graph-Aufruf ein Token verlangt hat; im Modus SMTP ist ein leerer Cache nach dem Start der Normalfall und bedeutet nicht, dass Graph nicht funktioniert. `true` und `false` bleiben für gültiges beziehungsweise angefordertes, aber fehlendes Token.
- Im Add-in „S/MIME-Optionen“ steht der Hinweis am gesperrten Haken „Alle Mails standardmäßig verschlüsseln“ als hervorgehobene Warnbox mit Symbol.
- Die Abschlussseiten der Anmeldung (Add-in und Teams-Tab) folgen dem Dunkelmodus; das Feld `#enc` in den S/MIME-Einstellungen bricht auf schmalen Bildschirmen nicht mehr mitten im Wort um; der Hinweis zu den Grenzen des Graph-Wegs ist kürzer, sodass sein Link nicht abgeschnitten wird.

### Verfassen-Add-in: Nur-Text-Entwurf behält die Signatur beim Empfängerwechsel

- In einem Entwurf im Nur-Text-Format ersetzt Outlook im Web einen vorhandenen Signaturblock nicht (auch nicht den vom Add-in gesetzten). Das Add-in setzt dort beim Wechsel von Empfänger oder Absender deshalb keine zweite Signatur mehr und zeigt in der Leiste: „Im Nur-Text-Format wechselt die Signatur nicht automatisch.“ Die erste Signatur beim Öffnen des Entwurfs wird weiterhin gesetzt. HTML-Entwürfe sind unverändert.

### Verfassen-Add-in: verwaister Signaturblock wird beim Wechsel entfernt

- Löscht man in Outlook im Web die Signatur nur teilweise, entfernt Outlook die Hülle der Signatur, der Rest des Blocks bleibt stehen. Beim nächsten Wechsel (Empfänger, Absender) legte `setSignatureAsync` eine neue Signatur an und ersetzte den Rest nicht — die Mail trug zwei Signaturen. Das Add-in entfernt jetzt vor dem Setzen jeden eigenen Block (Marker `exo-sig-s`), der nicht mehr in der Hülle der Signatur steckt; Text wird nie als Kennzeichen gewertet, kaputtes HTML bleibt unberührt.
- Steht beim Versand mehr als ein Block des Add-ins im Entwurf, schreibt das Gateway eine Zeile „SIGNATUR doppelt im Entwurf“ ins Protokoll. Den Entwurf ändert es nicht.

### Zertifikatsbestellung: Hinweis bei Beträgen über der Kartengrenze

- Liegt eine Bestellung über der Grenze für Kartenzahlungen, die der Hub-Betreiber festlegt, lehnt der Hub sie mit einem Hinweis ab und verweist auf Rechnung. Das Gateway zeigt diesen Hinweis unverändert an. Bisher erschien er mit dem Vorspann „Hub-Bestellung fehlgeschlagen“ wie eine Störung.
- Ein Sammellauf hält an, wenn der Hub die Grenze meldet, und lässt die Adresse vorn in der Liste. Zum Aufladen von Guthaben fordert das Gateway in diesem Fall nicht auf, weil Aufladen nicht hilft.

### Sammelbestellung für tausende Postfächer: gesammeltes Speichern, Verteilerliste per Datei

- Eine Sammelbestellung schrieb für jedes Postfach die Einwilligung und den Bezugsweg einzeln in die Einstellungen. Jeder Schreibvorgang speichert die gesamte Datei neu; bei mehreren tausend Postfächern summierte sich das auf Minuten, bevor die erste Bestellung beginnt und während des Laufs. Jetzt wird die Einwilligung für alle Postfächer in einem Schritt gespeichert, der Bezugsweg in Paketen zu 50 Postfächern sowie bei Ende, Pause, Abbruch und Fehler eines Laufs. Dazwischen liegt jede Vormerkung in einer kleinen Datei im Datenverzeichnis; nach einem Absturz oder Neustart holt der nächste Lauf sie nach, damit kein bestelltes Postfach ohne Bezugsweg bleibt.
- Die Empfängerliste der Benachrichtigungen (Verteilerliste) geht wie die übrigen Mitgliederlisten per Datei an Exchange und nicht mehr im Skripttext. Das Skript selbst wird als Datei ausgeführt. Damit entfällt die Grenze von 128 KiB je Argument bei sehr langen Empfängerlisten.

### Abwesenheit: Dauer und Drosselung des Abgleichs sichtbar

- Die Zeile unter „Kalender jetzt lesen“ nennt zusätzlich, wie lange der letzte Abgleich für wie viele Postfächer gebraucht hat und wie oft Microsoft dabei gedrosselt hat (HTTP 429). Dauert ein Lauf länger als der halbe Takt, schreibt das Gateway eine Warnung ins Protokoll; die Zeile zeigt so rechtzeitig, wann der Takt bei wachsender Postfachzahl nicht mehr reicht.

### Abwesenheit: eine Verbindung für alle Abfragen eines Abgleichs

- Der Abwesenheits-Abgleich nutzt für seine Graph-Abfragen (Einstellung lesen, setzen, Kalender lesen) einen gemeinsamen Client mit Verbindungspool statt je Abfrage eine neue TLS-Verbindung. Das spart bei vielen Postfächern Verbindungsaufbau und Last; der Client wird am Ende jedes Abgleichs geschlossen, auch bei Abbruch.

### Übersicht: Erklärung zur Empfänger-Bilanz, Farben der Schutzzeilen

- In der Zahlentabelle der Übersicht lassen sich die Zeilen „Empfänger-Bilanz: geprüfte Mails“ und „davon Empfänger ohne Ergebnis“ anklicken: Darunter erscheint über die volle Tabellenbreite eine Erklärung, was gezählt wird und warum die Null in der zweiten Zeile nur zusammen mit der ersten etwas aussagt. Ein zweiter Klick schließt sie wieder. Zeilen mit Erklärung tragen ein ⓘ und eine gepunktete Unterstreichung.
- Die Schutzzeilen „davon Empfänger ohne Ergebnis“ und „Fehler (Gateway)“ zeigen eine Null jetzt grün und eine Zahl über 0 rot (bisher waren sie immer rot). Grün heißt gut, Gelb Achtung, Rot Fehler, Schwarz neutral; Zeilen ohne Bewertung wie „Verarbeitet“ bleiben schwarz.

### Protokoll: Eingang der Kopfzeile X-Exo-Smime

- Trägt eine eingelieferte Mail die Kopfzeile `X-Exo-Smime`, schreibt das Gateway eine Zeile ins Protokoll: Wert, Absender und – falls vorhanden – das Mailprogramm (`X-Mailer`/`User-Agent`). Bisher blieb der Wert „signieren“ spurlos; so lässt sich nachvollziehen, ob ein Client (z. B. Outlook auf dem Handy) den Kopf überhaupt setzt. Ohne Kopf entsteht keine Zeile. Der Kopf wird wie bisher vor der Zustellung entfernt.

**Zu tun:** nichts.

## v1.16.0 — 2026-12-14 — Stabil-Release: Zusammenfassung seit v1.15.0

v1.16.0 ist das nächste Stabil-Release nach v1.15.0 und entspricht inhaltlich v1.15.172. Schwerpunkte:

- **Add-ins.** Neues Add-in „S/MIME-Optionen“ mit Leiste, Hinweis vor dem Senden und Knöpfen „Signieren“/„Verschlüsseln“ (v1.15.87–1.15.169); die Optionen für Nutzer legst du unter *Einstellungen → S/MIME* fest (v1.15.167). Betriebsart „Nur Add-in“ ohne Mailfluss durchs Gateway (v1.15.54–1.15.60), „Quelle der Bausteine“ für Signatur, Banner und Disclaimer (v1.15.52–1.15.80), Postfach-Status mit Messung des Add-in-Codes (v1.15.88, v1.15.113), eigene Symbole je App (v1.15.147–1.15.160).
- **Zustellung ohne Verlust.** Unklarer Zustellstatus, vermutete Schleifen, volle Warteschlange und teilweise gescheiterte Wiederholungen halten Post zurück statt sie zu verlieren oder doppelt zu senden; verlangte Verschlüsselung geht nie im Klartext hinaus; Textdatei-Anhänge werden nicht verändert; Meldungen an Absender sind begrenzt und gehen nicht an Unbekannte (v1.15.121–1.15.136, v1.15.171); die SMTP-Rückwege warten bis zu 240 Sekunden auf die Bestätigung nach dem Datenende, damit eine unter Last langsam bestätigte Mail nicht als „Zustellstatus unklar“ zurückgehalten wird.
- **Eigene Post im Modus SMTP.** Benachrichtigungen und Zustellmeldungen des Gateways gehen im Modus SMTP über den Smarthost, Graph ist nur der Rückfall (v1.15.170, v1.15.172).
- **Behoben: Absendername der eigenen Post.** Benachrichtigungen, Portal-Mails und Zustellmeldungen, die im Modus SMTP über den Zustellweg des Gateways gehen, tragen im Absender den Anzeigenamen des Postfachs (bei Portal-Mails den Namen des ursprünglichen Absenders) statt nur der Adresse. Über Graph ergänzt Exchange den Namen selbst; auf dem Zustellweg baut ihn das Gateway in den Kopf.
- **Härtung.** Sitzungs-Cookie mit „Secure“ auch hinter einem TLS-Proxy (neue Einstellung unter Erweitert), Aufgaben für anhaltende Post ohne Tenant-Kennung und eine leere Quell-IP-Liste, Rechte der Schlüsselsicherung (v1.15.23, v1.15.89, v1.15.171).
- **Betrieb.** Postfachliste mit Seiten, Suche und Filter am Server und eigener Gesundheitsdatenbank (v1.15.109–1.15.120); Backup als konsistente Momentaufnahme, ohne Speicherspitze, wiederherstellen gestreamt und vorab geprüft (v1.15.137–1.15.140); gleichzeitige Änderungen an Einstellungen, Postfach- und Admin-Listen gehen nicht verloren (v1.15.98–1.15.145); Speicherplatz-Prognose und Band für abgebrochene Hintergrundläufe (v1.15.143–1.15.146); dauerhaftes Postfix-Protokoll im Direktversand (v1.15.164).
- **Zertifikate und DNS.** Neue S/MIME-Zertifikate mit RSA 3072, Zwischenzertifikate in der Signatur (v1.15.12, v1.15.16); DKIM-Schlüsselwechsel ohne Lücke, Azure DNS per Knopf einrichten (v1.15.37–1.15.48).
- **Oberfläche.** Einheitliche Knöpfe, Statuszeilen und Beschriftungen über dem Feld, Beispielwerte, deutsche Datumsformate (v1.15.26–1.15.70).

**Zu tun:**
- Aktualisiere im Microsoft 365 Admin Center unter Einstellungen → Integrierte Apps das Add-in „S/MIME-Optionen“ (Manifest erneut hochladen) und stimme der Änderung sofort zu; die Aufgaben im Gateway führen dorthin (v1.15.147).
- Lade die neuen Fassungen von „Signatur & Abwesenheit“ und der Teams-Apps (Symbole) im Admin Center bzw. über „Im Teams-Katalog aktualisieren“ hoch (v1.15.148–1.15.160).
- Hast du Hybrid-Postfächer, trage unter *Einstellungen → Exchange lokal (EWS)* Adresse, Dienstkonto und Kennwort ein (v1.15.77).
- Stehen Nutzer ohne Add-in (Handy, andere Clients) vor Antworten auf verschlüsselte Mails: Antworten werden nur noch mit „Verschlüsseln“-Knopf oder `#enc` im Betreff verschlüsselt (v1.15.163).
- Steht dein Gateway hinter einem TLS-Proxy, schalte unter *Einstellungen → Erweitert* „Das Gateway steht hinter einem TLS-Proxy“ ein (v1.15.171).
## v1.15.172 — 2026-12-13 — SMTP-Modus: Hinweise zu Regelprobe und Graph-Rückfall

- Fehlt im Modus SMTP die Berechtigung Mail.Send, sagt der Befund der Regelprobe, was das bedeutet: Die Probe sendet per Graph, ohne sie starten Signatur und S/MIME für das Postfach nicht; die eigene Post des Gateways ist davon nicht betroffen.
- Die Abnahme zeigt im Modus SMTP die Hinweiszeile „Graph-Rückfall für eigene Post“: Ohne Graph-Zugang entfällt der Rückfall, und eine gescheiterte eigene Mail geht in die Warteschlange.

**Zu tun:** nichts.

## v1.15.171 — 2026-12-13 — Härtung: Sitzungs-Cookie hinter TLS-Proxy, Warnungen am Eingang, keine Meldung an Unbekannte

- **Sitzungs-Cookie hinter einem TLS-Proxy:** Das Cookie trägt das Merkmal „Secure“ auch dann, wenn ein Proxy TLS beendet und im Gateway kein Zertifikat liegt. Es genügt eine https-Anfrage von einem vertrauten Proxy (Webserver-Auswertung von `X-Forwarded-Proto`, standardmäßig nur von 127.0.0.1) oder der neue Schalter „Das Gateway steht hinter einem TLS-Proxy“ unter Erweitert.
- **Herkunftsprüfung:** Kommt an mindestens zwei der letzten drei Tage Post aus dem Exchange-Weg ohne Tenant-Kennung an und ist die strenge Prüfung aus, erscheint eine Aufgabe mit Banner und Link zum Schalter „Post ohne Tenant-Kennung abweisen“.
- **Quell-IP-Prüfung:** Ist nach dem Anlauf (15 Minuten) keine Exchange-Adressliste geladen oder der Abruf seit Tagen gescheitert, erscheint eine Aufgabe mit Banner, denn die Prüfung lässt dann jede Quelle durch.
- **Unzustellbarkeitsmeldungen:** Solange weder Postfächer noch Domänen bekannt sind (vor der Ersteinrichtung), bekommen nur erkannte eigene Absender eine Meldung; an andere geht keine (Schutz vor Rückstreuung).

**Zu tun:** nichts.

## v1.15.170 — 2026-12-13 — SMTP-Modus: eigene Post des Gateways über Port 25

- Im SMTP-Modus versendet das Gateway seine eigenen Mails — Berichte, Warnungen, Portal-Benachrichtigungen, Zertifikatsmeldungen und Unzustellbarkeitsmeldungen — über denselben Smarthost-Weg wie jede bearbeitete Mail. Graph wird nur noch benutzt, wenn dieser Weg scheitert; das steht dann als Warnung im Protokoll. Bleibt der Zustellstatus nach einem Abbruch unklar oder steht kein Graph-Zugang zur Verfügung, geht die Mail in die Warteschlange statt ein zweites Mal hinaus. Unzustellbarkeitsmeldungen erscheinen damit nicht mehr in den Gesendeten Elementen des Absenders. Die Graph-Modi verhalten sich unverändert.

**Zu tun:** nichts.

## v1.15.169 — 2026-12-12 — S/MIME-Optionen: „Verschlüsseln“ abwählen führt zum Standard zurück

- Wer „Verschlüsseln“ im Add-in wieder abwählt (etwa bei einer Antwort auf eine verschlüsselte Mail), landet beim eigenen Standard: „Wird signiert gesendet“, wenn „Alle Mails standardmäßig signieren“ gilt, sonst „Wird ohne S/MIME gesendet“. Bisher ging die Mail danach immer unsigniert hinaus. „Ohne S/MIME“ ergibt sich nur noch, wenn der Standard es verlangt oder „Signieren“ selbst abgewählt wird.

**Zu tun:** nichts.

## v1.15.168 — 2026-12-12 — S/MIME-Optionen: „Trotzdem senden“ und vollständige Leiste nach dem Klick

- Fehlt beim Senden mit „Verschlüsseln“ ein Zertifikat und gibt es kein Portal, bietet der Dialog neben „Nicht senden“ jetzt auch „Trotzdem senden“ an. Das gelingt ohne neues Manifest: Das Add-in wählt die Sendeart zur Laufzeit (Outlook mit Mailbox 1.14, klassisches Outlook ab Version 2404); ältere Clients blockieren wie bisher ohne „Trotzdem senden“.
- Nach einem Klick auf „Verschlüsseln“ oder „Signieren“ behält die Leiste den Zustand der Empfängerzertifikate („· Zertifikat: 1 von 2 Empfängern ohne“) statt nur die Art des Sendens zu zeigen.

**Zu tun:** nichts.

## v1.15.167 — 2026-12-12 — S/MIME-Optionen für Nutzer: eigene Karte unter Einstellungen → S/MIME

- Hauptschalter, Standardwerte, „Nutzer dürfen das selbst ändern“ und die Zählerzeile „Ereignisse des Add-ins heute“ stehen jetzt in der Karte „Add-in: S/MIME-Optionen für Nutzer“ unter Einstellungen → S/MIME. Der Einrichtungsassistent verweist mit einem Satz dorthin; die Einstellungen selbst sind dieselben.

**Zu tun:** nichts.

## v1.15.166 — 2026-12-12 — S/MIME-Optionen: Hinweis beim Senden erreicht die Zertifikatsprüfung

- Der Hinweis beim Senden mit „Verschlüsseln“ (fehlendes Zertifikat, kein Portal) las die Wahl des Knopfs nicht zuverlässig zurück: Der Kopf am Entwurf wird jetzt unabhängig von der Schreibweise des Schlüssels gelesen, und der Knopf legt die Wahl zusätzlich in der Sitzungsablage des Entwurfs ab, aus der der Sende-Handler sie ebenfalls liest.
- Jeder Ausgang der Prüfung beim Senden (Optionen, Wahl, Konfiguration, Empfänger, Abruf, Hinweis) steht mit festem Text im Protokoll des Gateways (Quelle „senden“), ohne Adressen.
- Die Testkopie des Manifests lädt auch die Funktionsdatei der Knöpfe mit dem Testkennzeichen; ihre Meldungen erscheinen als „<Client>-test“ und mischen sich nicht mit der ausgelieferten Fassung.

**Zu tun:** nichts.

## v1.15.165 — 2026-12-12 — S/MIME-Optionen: eine Leiste mit dem Gesamtzustand

- Das Add-in „S/MIME-Optionen“ zeigt über der Mail eine einzige Leiste statt bis zu drei: die Art des Sendens (signiert, verschlüsselt, ohne S/MIME) und dahinter den Zustand der Empfängerzertifikate, etwa „Wird verschlüsselt gesendet · Zertifikat: 1 von 2 Empfängern ohne“. Outlook klappt ab vier Leisten alle zusammen; zusammen mit der Leiste des Verfassen-Add-ins und dem Hinweis beim Senden bleiben es höchstens drei.
- Nach einem Klick auf „Verschlüsseln“ oder „Signieren“ widerspricht keine zweite Leiste mehr der ersten.

**Zu tun:** nichts.

## v1.15.164 — 2026-12-12 — Direktversand: dauerhaftes Postfix-Protokoll

- Behoben: Das dauerhafte Postfix-Protokoll blieb leer; Suche und „Letzte Zustellungen“ zeigten nichts. Der Pfad des Zustellprotokolls kommt jetzt aus dem Postfix-Container selbst und wird auch dann gesetzt, wenn eine ältere Konfigurationsdatei einen anderen Pfad enthält. Das Protokollverzeichnis steht dafür vor jedem Pfad unter den erlaubten Präfixen.
- Bestehende Installationen werden beim Update ohne Handgriff korrigiert.

**Zu tun:** nichts.

## v1.15.163 — 2026-12-12 — Antworten auf verschlüsselte Mails: Verschlüsseln wird sichtbar vorgeschaltet

- Der Vermerk „[verschlüsselt]“ im Betreff löst im Gateway keine Verschlüsselung mehr aus. Verschlüsselt wird bei `#enc` im Betreff, mit dem Knopf „Verschlüsseln“ und durch eine Verschlüsselungsregel. Der Vermerk bleibt als Anzeige bei eingehenden und gesendeten Mails.
- Das Add-in „S/MIME-Optionen“ schaltet bei einer Antwort oder Weiterleitung, deren Betreff den Vermerk trägt, „Verschlüsseln“ vor: Der Kopf wird gesetzt und die Infoleiste zeigt „Wird verschlüsselt gesendet“. Mit dem Knopf wählst du es ab. Das gilt auch, wenn die S/MIME-Optionen im Gateway ausgeschaltet sind. Bei neuen Mails und bei Antworten ohne Vermerk bleibt alles wie es ist. Steht `#enc` im Betreff, zeigt die Infoleiste „wird verschlüsselt gesendet“.
- Gilt auch für Portal-Antworten: Die Mail, die ein Absender nach der Antwort eines Empfängers im Portal erhält, trägt den Vermerk; die Rückantwort geht nur verschlüsselt hinaus, wenn das Add-in vorschaltet, du den Knopf drückst oder `#enc` schreibst.

**Zu tun:** Antworten auf verschlüsselte Mails und Portal-Antworten werden nur noch verschlüsselt, wenn das Add-in „Verschlüsseln“ vorschaltet, du den Knopf drückst oder `#enc` schreibst. Ohne Add-in (Handy, andere Clients) weise deine Nutzer an, `#enc` in den Betreff zu schreiben.

## v1.15.162 — 2026-12-12 — Verschlüsseln an eigene Postfächer: Zeile und Zustellung stimmen überein

- Die Zeile zu den Empfängerzertifikaten im Add-in und die Entscheidung des Gateways beim Verschlüsseln beruhen auf derselben Abfrage. Eine Adresse ohne Zertifikat und ein eigenes Postfach, das das Gateway nicht verschlüsselt, werden in der Zeile nie als verschlüsselbar gemeldet.
- Eigene Postfächer, deren Schlüssel das Gateway verwaltet, nimmt das Gateway beim Verschlüsseln aus: Die Eingangsregel entschlüsselt nur Post von außen, sodass der Empfänger eine intern verschlüsselte Mail nirgends öffnen könnte. Mit dem Schalter „Verschlüsselte Mails an rein interne Empfänger normal zustellen“ (Vorgabe an) geht eine solche Mail unverschlüsselt zu, sowohl bei „Verschlüsseln“ im Add-in als auch bei `#enc` im Betreff; ohne den Schalter landet sie im Portal.

**Zu tun:** nichts.

## v1.15.161 — 2026-12-12 — S/MIME-Optionen: Zertifikatszeile erreicht die Zertifikatsprüfung, Zähler vollständig

- Die Laufzeit von „S/MIME-Optionen“ kennt die Adresse der Zertifikatsprüfung. Die Zeile zu den Empfängerzertifikaten und die Sperre beim Senden mit „Verschlüsseln“ ohne Zertifikat und ohne Portal fragen das Gateway jetzt tatsächlich ab; ohne diese Adresse blieben beide stumm und das Senden wurde immer freigegeben.
- Ereignisse, die innerhalb von 30 Sekunden nach einer Meldung eintreffen, werden nach etwa 2 Sekunden nachgemeldet und gehen nicht mehr verloren, wenn Outlook die Laufzeit vorher beendet.
- Die Zählerzeile in der Einrichtung lautet „N Ereignisse aus M Clients“; die Zeile „Infoleiste“ heißt „Infoleiste geschlossen“, weil nur das Schließen gezählt wird.

**Zu tun:** nichts.

## v1.15.160 — 2026-12-12 — Jede App mit eigenem Symbol

- „S/MIME-Optionen“ trägt das komplette Zeichen des Gateways (Umschlag, Unterschrift, Siegel, Schloss) als Symbol der App.
- „Signatur & Abwesenheit“ und die Teams-App zeigen den Umschlag mit Unterschrift.
- Das Verfassen-Add-in hat ein eigenes Symbol: den Umschlag mit Unterschrift und einem runden Abzeichen „Einfügen“ (Pfeil nach unten auf einer Linie) unten rechts. Es kommt unter der bisherigen Adresse; die Fassung des Verfassen-Add-ins ändert sich nicht, Outlook übernimmt das neue Bild mit dem nächsten Abruf (zwischengespeicherte Symbole können einige Zeit alt bleiben).
- Das Manifest von „S/MIME-Optionen“ bleibt unverändert (Fassung 1.1.0.0, keine neue Zustimmung nötig); sein Symbol kommt unter der bestehenden Adresse.

**Zu tun:** Die Symbole von „Signatur & Abwesenheit“ gehören zu dessen Fassung und zu den Teams-Apps. Lade, falls noch nicht geschehen, die neue Fassung im Admin Center (Integrierte Apps) bzw. über „Im Teams-Katalog aktualisieren“ hoch; die Aufgaben im Gateway führen dorthin. „S/MIME-Optionen“ und das Verfassen-Add-in behalten ihre Fassung.

## v1.15.159 — 2026-12-12 — S/MIME-Optionen: Testkopie meldet sich als eigener Client

- Die Testkopie des Manifests (`/addin/senden-test/manifest.xml`) lädt die Laufzeit mit `?test=1` und meldet sich im Ereigniszähler und in der Postfachprüfung als „<Client>-test“. Test und ausgelieferte Fassung sind dadurch getrennt zu sehen.

**Zu tun:** nichts.

## v1.15.158 — 2026-12-12 — S/MIME-Optionen: Testkopie des Manifests

- Neue Adresse `/addin/senden-test/manifest.xml`: dasselbe Manifest wie „S/MIME-Optionen“ unter eigener Kennung und dem Namen „… S/MIME-Optionen (Test)“. Sie dient dazu, das Add-in in einem einzelnen Postfach über „Benutzerdefiniertes Add-In hinzufügen“ auszuprobieren, ohne die Verteilung an alle abzuwarten. Alle Ereignisse, Knöpfe und der Sendeschutz entsprechen dem ausgelieferten Manifest.

**Zu tun:** nichts.

## v1.15.157 — 2026-12-12 — Postfachprüfung: Absturz bei veralteten Add-ins behoben

- Waren die Fassungen mehrerer Add-ins unterschiedlich weit verteilt (eines noch veraltet, ein anderes schon ausgeliefert), brach die Postfachprüfung mit einem Vergleichsfehler ab. Die Statusspalten aller Postfächer blieben dadurch leer oder alt. Der nächste Prüflauf (alle 30 Minuten) stellt sie wieder her.
- Ein Fehler in einem einzelnen Prüfpunkt betrifft jetzt nur diesen Punkt: Er steht auf „Fehler“ mit Angabe der Ursache, die übrigen Punkte des Postfachs werden weiter geprüft.

**Zu tun:** nichts.

## v1.15.156 — 2026-12-12 — Senden-Add-in: Hinweise und Warnung vor dem Senden (S/MIME-Optionen)

Gilt nur, wenn die S/MIME-Optionen in der Einrichtung eingeschaltet sind (ab Werk aus):

- Beim Schreiben einer neuen Mail steht „S/MIME: Diese Mail wird signiert gesendet“, wenn Signieren Standard ist.
- Ändern sich die Empfänger, zeigt eine Zeile, wie viele externe Empfänger kein Zertifikat haben (und ob die Mail über das Portal geht). Das Verfassen-Add-in zeigt diese Zeile dann nicht mehr; es gibt nur eine.
- Wählst du „Verschlüsseln“ und für einen Empfänger liegt kein Zertifikat vor, und es gibt kein Portal, hält Outlook die Mail vor dem Senden an und nennt die Empfänger; du kannst trotzdem senden. Ohne Anmeldung, bei Fehlern oder wenn das Gateway nicht rechtzeitig antwortet, wird immer gesendet; der Schutz bleibt im Gateway.
- Die Konfiguration wird 15 Minuten zwischengespeichert, ein Abruf je Nutzer und Viertelstunde. Das klassische Outlook übernimmt das Ein- und Ausschalten nach einem Neustart.

**Zu tun:** nichts.

## v1.15.155 — 2026-12-12 — Senden-Add-in: Ereigniszähler in der Verwaltung

- Die Ereignisse des Senden-Add-ins (Neue Mail, Empfänger geändert, Absender geändert, Infoleiste) werden gezählt, je Tag und Client, ohne Adressen und Inhalte. In der Einrichtung unter „S/MIME-Optionen für Nutzer“ steht die Tageszahl; bei null erklärt die Zeile, dass Outlook ein neues Manifest nach der Zustimmung erst nach 24 bis 72 Stunden übernimmt.
- Fehlermeldungen im Aufgabenbereich „S/MIME-Optionen“ („Nicht gespeichert: …“) stehen als abgesetzte Zeile in Fehlerfarbe, hell und dunkel.
- Die Ereignisse selbst bewirken noch nichts; der Zähler zeigt zuerst, ob und wie oft Outlook sie ausführt. Die Zählerdatenbank wird nicht gesichert und baut sich binnen eines Tages neu auf.

**Zu tun:** nichts.

## v1.15.154 — 2026-12-12 — S/MIME-Optionen: Anmelden, wenn die stille Anmeldung nicht klappt

- Gelingt die stille Anmeldung nicht (zum Beispiel bei einem Cloud-Konto, bei dem Outlook die verschachtelte Anmeldung nicht bereitstellt), zeigt der Aufgabenbereich „S/MIME-Optionen“ den Knopf „Anmelden“. Das Anmeldefenster entspricht dem im Self-Service und im Verfassen-Bereich; danach stehen die Optionen.
- Das Gateway nimmt dafür das Sitzungsmerkmal des Anmeldefensters (nur mit einer echten Postfachadresse; das Notfall-Login zählt nicht).

**Zu tun:** nichts.

## v1.15.153 — 2026-12-12 — S/MIME-Optionen: Meldung beim Laden und klarere Texte

- Lässt sich die Einstellung nicht laden, zeigt der Aufgabenbereich weder Schalter noch den Satz „noch nicht freigeschaltet“, sondern „Deine Einstellungen konnten gerade nicht geladen werden. Schließe den Bereich und öffne ihn erneut.“ Die technische Ursache steht unter „Details“ und im Protokoll des Gateways.
- Unter „Alle Mails standardmäßig signieren“ steht, was die Option bewirkt: „Jede Mail wird digital signiert, auch ohne Knopfdruck.“

**Zu tun:** nichts.

## v1.15.152 — 2026-12-12 — Aufgabenbereiche der Add-ins folgen dem Design von Outlook

- Die Aufgabenbereiche „S/MIME-Optionen“ und „EXO Signatur“ (Verfassen) sind in dunklem Outlook dunkel statt als weißer Kasten. Maßgeblich ist das Design von Outlook, sonst das des Systems. Die Signaturvorschau bleibt hell, weil sie die Mail so zeigt, wie sie der Empfänger sieht.

**Zu tun:** nichts.

## v1.15.151 — 2026-12-12 — S/MIME-Optionen: Aufgabenbereich bei ausgeschalteten Optionen

- Solange der Betreiber die Optionen für Nutzer nicht eingeschaltet hat, zeigt der Aufgabenbereich „S/MIME-Optionen“ keine Schalter mehr, sondern den Satz „Diese Optionen hat deine IT noch nicht freigeschaltet“ und den Hinweis, je Nachricht mit den Knöpfen „Verschlüsseln“ und „Signieren“ zu arbeiten.
- Fehler beim Speichern setzen den Schalter zurück und nennen den Grund an der Option.

**Zu tun:** nichts.

## v1.15.150 — 2026-12-12 — S/MIME-Optionen für Nutzer

- Neuer Abschnitt „S/MIME-Optionen für Nutzer“ in der Einrichtung (unter dem S/MIME-Add-in): Hauptschalter (ab Werk aus), Standardwerte „Alle Mails standardmäßig signieren“ und „Zertifikatshinweis einblenden“, und je Option, ob Nutzer sie selbst ändern dürfen.
- Im Aufgabenbereich des Add-ins „S/MIME-Optionen“ stellen Nutzer diese Werte für sich ein; jede Änderung wird sofort gespeichert. „Standardmäßig verschlüsseln“ ist sichtbar, aber nicht einstellbar, weil Mails an Empfänger ohne Zertifikat nicht zustellbar wären; verschlüsselt wird weiterhin je Nachricht (Knopf „Verschlüsseln“ oder `#enc`).
- Wirkung im Gateway: Ist „standardmäßig signieren“ für einen Nutzer aus, wird eine Mail nur signiert, wenn er den Knopf „Signieren“ oder „Verschlüsseln“ wählt oder `#enc` im Betreff steht. Ausgeschaltet bleibt alles wie bisher. Die persönlichen Abweichungen liegen in einer eigenen Datenbank und sind im Backup enthalten.

**Zu tun:** nichts. Die Optionen sind ab Werk aus; schalte sie in der Einrichtung ein, wenn Nutzer sie verwenden sollen.

## v1.15.149 — 2026-12-12 — Zahnrad-Symbol dezenter

- Das Symbol für „Optionen“ ist ein freistehendes Zahnrad in neutralem Mittelgrau ohne Kreis; Verschlüsseln und Signieren fallen dadurch stärker ins Auge. Das Grau ist auf hellem und dunklem Menüband lesbar.

**Zu tun:** Die Symbole gehören zu den Fassungen von „Signatur & Abwesenheit“ und der Teams-Apps; lade deren neue Fassung im Admin Center bzw. über „Im Teams-Katalog aktualisieren“ hoch (die Aufgaben im Gateway führen dorthin). „S/MIME-Optionen“ behält die Fassung 1.1.0.0.

## v1.15.148 — 2026-12-12 — Symbole der Knöpfe aus dem Gateway-Zeichen

- Die Symbole von Verschlüsseln und Signieren sind das Schloss im grünen Kreis und das rote Wachssiegel aus dem Zeichen des Gateways, Optionen ein weißes Zahnrad auf blauem Kreis mit weißem Ring.
- Die Aufgabe „Add-in „S/MIME-Optionen“ aktualisieren“ nennt den richtigen Abschnitt der Einrichtung.

**Zu tun:** Die Symbole sind Teil der Fassungen von „Signatur & Abwesenheit“ und der Teams-Apps. Lade, falls noch nicht geschehen, deren neue Fassung im Admin Center bzw. über „Im Teams-Katalog aktualisieren“ hoch; die Aufgaben im Gateway führen dorthin. Das Add-in „S/MIME-Optionen“ behält die Fassung 1.1.0.0, die Symbole kommen unter bestehenden Adressen.

## v1.15.147 — 2026-12-12 — Add-in „S/MIME-Optionen“: neue Fassung mit eigenen Symbolen und allen Ereignissen

- Das Add-in „Senden & S/MIME“ heißt jetzt „S/MIME-Optionen“. Die Knöpfe haben eigene Symbole: Verschlüsseln ein grünes Schloss, Signieren ein rotes Siegel, Optionen ein Zahnrad. Die Gruppe im Menüband trägt den Namen des Gateways.
- Das Add-in meldet sich jetzt bei allen Ereignissen an, die für die S/MIME-Bedienung absehbar sind: neue Nachricht, geänderte Empfänger, geänderter Absender, geschlossene Infoleiste und Senden. Auf Outlook für iOS und Android gelten die ersten drei (dort gibt es keine Menüband-Knöpfe). Das Verhalten kommt bei jedem Start vom Gateway und ist zunächst ohne Wirkung; spätere Funktionen brauchen keine neue Bereitstellung mehr.
- Die Prüfung beim Senden arbeitet im Modus „SoftBlock“ und fragt das Gateway höchstens drei Sekunden lang. Bei Zeitüberschreitung, Fehler oder wenn das Gateway nicht erreichbar ist, wird die Nachricht gesendet. Sie ist Bedienkomfort: Verlangt eine Nachricht Verschlüsselung und fehlt ein Zertifikat, geht sie im Gateway nie unverschlüsselt hinaus.
- Das Add-in „Signatur & Abwesenheit“ hat ein Sammel-Symbol ohne Siegel und Schloss, die Gruppe im Menüband heißt wie der Knopf. Dasselbe Symbol tragen die Teams-App-Pakete.
- Das Verfassen-Add-in bleibt unverändert und braucht kein Aktualisieren.

**Zu tun:** Aktualisiere im Microsoft 365 Admin Center unter Einstellungen → Integrierte Apps das Add-in „S/MIME-Optionen“ (Manifest erneut hochladen) und stimme der Änderung sofort zu: Bis zur Zustimmung können Nutzer das Add-in nicht verwenden. Aktualisiere ebenso „Signatur & Abwesenheit“ und, falls im Einsatz, die Teams-Apps (Einrichtung → Teams-Katalog). Die Verteilung an die Postfächer dauert bis zu 72 Stunden. Die Aufgabe „Add-in „S/MIME-Optionen“ im Admin Center aktualisieren“ führt durch die Schritte und verschwindet, sobald die neue Fassung angekommen ist.

## v1.15.146 — 2026-12-12 — Speicherplatz: Prognose „reicht noch N Tage“, größte Posten, Hebel

- Das Gateway rechnet aus dem Zuwachs der letzten sieben Tage aus, wie lange der freie Platz des Datenvolumens noch reicht. Bei weniger als 14 Tagen erscheint oben ein Band, und die Verwaltung erhält höchstens einmal am Tag eine Mail — auch bei geringer Belegung. Die Entwarnung folgt erst bei mehr als 21 Tagen. Die Kachel „Disk frei“ zeigt die Prognose. Voraussetzung sind 48 Stunden Verlauf (ein Messpunkt alle sechs Stunden).
- Band und Mails nennen die größten Posten unter `data/` (täglich gemessen) mit dem passenden Regler — Log-Aufbewahrung, Notbetrieb-Fenster, Aufbewahrung des Secure Portals — und weisen auf das Vergrößern der Platte hin.
- Die Warnmail ab 90 % Belegung nennt ebenfalls Prognose, größte Posten und Regler.
- Die Betreiber-Dokumentation hat den neuen Abschnitt „Speicherplatz“ mit der Übersicht, was wovon wächst, und der Anleitung zum Vergrößern des Datenträgers in Azure.

**Zu tun:** nichts.

## v1.15.145 — 2026-12-12 — Zusatz-Apps und Rückadressen: gleichzeitige Änderungen gehen nicht verloren

- Legen zwei Administratoren zugleich Zusatz-Apps an (Einrichtung → App-Pool) oder trägt die Einrichtung eine Rückadresse der Bootstrap-App ein, während die Liste anderweitig geändert wird, bleiben alle Einträge erhalten. Bisher konnte der später speichernde Vorgang den anderen überschreiben; die zugehörige App stand dann in Entra, aber nicht im Gateway.
- Das Entfernen eines Geheimnisses einer Zusatz-App ändert nur diesen Eintrag.

**Zu tun:** nichts.

## v1.15.144 — 2026-12-12 — Band „Hintergrundlauf abgebrochen“ nennt verständliche Namen

- Das Band nennt den abgebrochenen Lauf mit seiner Bezeichnung („Abwesenheitsabgleich“, „Zurückgehaltene Post nachstellen“ …) statt mit dem internen Namen.

**Zu tun:** nichts.

## v1.15.143 — 2026-12-12 — Abgebrochene Hintergrundläufe werden angezeigt

- Endet einer der regelmäßigen Hintergrundläufe (Nachstellen zurückgehaltener Post, Statusprüfung, Abwesenheitsabgleich, Regelprüfung u. a.) mit einem Fehler, zeigt die Oberfläche das Band „Hintergrundlauf abgebrochen: <Name>“ mit Verweis auf das Protokoll. Das Band verschwindet, sobald der Lauf wieder gelingt, spätestens nach 24 Stunden.
- Ein fehlgeschlagener Lauf hält die übrigen Läufe desselben Durchgangs nicht mehr auf; sie werden im selben Takt ausgeführt.

**Zu tun:** nichts.

## v1.15.142 — 2026-12-12 — Konfigurationsimport übernimmt Postfachliste und Admin-Liste; klare Meldung bei gesperrtem Schreiben

- Der Import einer Konfigurationsdatei (Einstellungen → Erweitert) setzt Postfachliste, Zertifikatseinstellungen und Admin-Liste in einem Schritt und scheitert nicht an der Schreibsperre aus v1.15.141. In v1.15.141 endete der Import einer Datei mit diesen Werten mit einem Fehler (HTTP 500); bitte auf diese Fassung aktualisieren, bevor eine Konfiguration importiert wird.
- Versucht dennoch ein Vorgang, eine der gesperrten Einstellungen an der Sammelschreibung vorbei zu schreiben, steht im Protokoll eine Fehlerzeile mit Schlüssel und Aufrufer, und die Oberfläche zeigt „Die Änderung wurde nicht gespeichert …“ statt eines Serverfehlers. Nichts wird dabei geschrieben.

**Zu tun:** nichts.

## v1.15.141 — 2026-12-12 — Admin-Liste und Hub-Schlüssel: gleichzeitige Änderungen gehen nicht verloren

- Änderungen an der Liste der Administratoren und Bearbeiter (Hinzufügen, Rolle ändern, Entfernen, Abgleich bei der Anmeldung, Ersteinrichtung) konnten sich bei gleichzeitigem Ablauf gegenseitig überschreiben — etwa konnte der Abgleich bei einer Anmeldung einen soeben entzogenen Zugang wieder einsetzen. Jede Änderung geschieht jetzt in einem Schritt.
- Postfachliste, Zertifikatseinstellungen und Admin-Liste lassen sich nur noch in einem Schritt schreiben. Ein ganzer, veralteter Wert — etwa aus einem lange offenen Browser-Tab über den allgemeinen Speichern-Weg — wird nicht mehr angenommen, sondern verworfen und im Protokoll vermerkt.
- Ein von Hand eingetragener Hub-Schlüssel verwirft einen noch offenen Verbindungs-Claim; sonst konnte dieser den Schlüssel später überschreiben.

**Zu tun:** nichts.

## v1.15.140 — 2026-12-12 — Backup wiederherstellen: gestreamt, vorab geprüft, mit Rückfall

- Das Wiederherstellen las die hochgeladene Datei vollständig in den Arbeitsspeicher, entschlüsselte sie dort als Ganzes und schrieb danach Datei für Datei in `data/`. Bei großen Backups konnte der Vorgang am Speicher scheitern, und ein Fehler mittendrin ließ einen Mischstand aus altem und wiederhergestelltem Zustand zurück. Jetzt wird die Datei in Blöcken auf die Platte geschrieben und gestreamt entschlüsselt; die Prüfsumme der Verschlüsselung (falsches Passwort, geändertes oder abgeschnittenes Backup) und die Prüfsummen aller Dateien im ZIP werden geprüft, bevor irgendetwas in `data/` oder `templates/` angefasst wird. Ein beschädigtes Backup wird mit einer Fehlermeldung abgelehnt; der laufende Stand bleibt unverändert.
- Eingesetzt wird per Umbenennen: Jede ersetzte Datei wird zuvor beiseitegelegt, die Einstellungen kommen als Letztes. Scheitert ein Schritt, kommt der bisherige Stand vollständig zurück. Vorab wird der freie Platz geprüft.

**Zu tun:** nichts.

## v1.15.139 — 2026-12-12 — Zertifikatseinstellungen je Postfach gehen bei gleichzeitigen Änderungen nicht mehr verloren

- Die Zertifikatseinstellungen je Postfach (Bezugsweg, „Automatisch erneuern“, Test-/Echtbetrieb) wurden an acht Stellen gelesen, geändert und als Ganzes zurückgeschrieben: beim Speichern in der Oberfläche, bei der Sammelbestellung, beim Abwählen über den Link in der Vorankündigung, beim Widerruf eines Zertifikats, bei der Umstellung der Testumgebung und beim Festhalten des Bezugswegs. Änderte in der Zwischenzeit eine andere Stelle denselben Bestand (etwa ein Sammellauf, während jemand in der Oberfläche speichert), überschrieb der spätere Schreiber die Änderung des früheren. Alle Stellen schreiben jetzt in einem Schritt (lesen, ändern, schreiben unter einer Sperre), wie es für die Postfachliste schon gilt.

**Zu tun:** nichts.

## v1.15.138 — 2026-12-12 — Backup: ohne Speicherspitze, mit Platzprüfung

- Das Backup baute das ZIP bisher vollständig im Arbeitsspeicher auf (bei Passwort zusätzlich ein zweites Mal für die Verschlüsselung). Bei großen Protokolldatenbanken konnte das einen kleinen Rechner (Raspberry Pi, kleine VM) zum Absturz bringen. Jetzt entsteht das ZIP als Datei im Verzeichnis `data/backup-tmp/` auf derselben Platte, die Verschlüsselung läuft in Blöcken (gleiches Dateiformat, bestehende Backups lassen sich weiter wiederherstellen), und der Download wird aus der Datei gesendet. Die Datei wird nach dem Abruf gelöscht, nicht abgeholte nach einer Stunde.
- Vor dem Erstellen prüft das Gateway den freien Platz (Größe der zu sichernden Daten × 1,2, mit Passwort doppelt, plus die größte Datenbank). Reicht er nicht, erscheint eine klare Meldung in der Oberfläche statt eines unvollständigen Backups.
- Unter „Nicht enthalten“ stehen jetzt auch die beiden bewusst ausgenommenen Datenbanken (Add-in-Messung und Postfach-Gesundheit), die sich selbst neu aufbauen. Jede andere Datenbank ist im Backup enthalten.

**Zu tun:** nichts.

## v1.15.137 — 2026-12-12 — Backup: Datenbanken als konsistente Momentaufnahme

- Das Backup kopierte die SQLite-Datenbanken (Protokoll, Portal, Zustimmungen u. a.) als gewöhnliche Dateien. Im Schreibprotokoll-Betrieb (WAL) stehen frische Einträge zunächst in der Begleitdatei, nicht in der Hauptdatei; ein Backup während des Betriebs konnte deshalb jüngste Einträge verlieren oder einen inkonsistenten Stand enthalten. Jetzt entsteht je Datenbank eine Momentaufnahme über die Online-Sicherung von SQLite; Begleitdateien (`-wal`, `-shm`, `-journal`) kommen nie ins Backup. Welche Dateien Datenbanken sind, entscheidet die Endung `.db` — eine neue Datenbank fehlt nicht still.
- Eine nicht lesbare `.db`-Datei wird unverändert gesichert und im Protokoll vermerkt, statt das Backup scheitern zu lassen.

**Zu tun:** nichts.

## v1.15.136 — 2026-12-11 — Textdatei-Anhänge werden nicht mehr verändert

- Enthielt eine Mail nur einen HTML-Text (ohne Textfassung) und eine Textdatei als Anhang (etwa eine `.txt`-Datei), schrieb das Gateway die Textsignatur in den Inhalt dieses Anhangs statt in den Mailtext; ebenso konnte ein als Anhang angehängtes HTML-Dokument die Stelle des Mailtexts einnehmen. Die Erkennung „Anhang“ griff nie. Jetzt gilt jeder Teil mit Dateiname oder Disposition „attachment“ als Anhang und bleibt unberührt. Betroffene Mails sind nicht rückholbar; künftige Post kommt unverändert an.

**Zu tun:** nichts.

## v1.15.135 — 2026-12-11 — Wiederholung mit gemischter Ablehnung: kein Empfänger ohne Ergebnis

- Lehnt ein Zielserver bei der automatischen Wiederholung oder Freigabe einen Empfänger endgültig ab (5xx) und einen anderen vorübergehend (4xx), erhält der endgültig abgelehnte jetzt sein Ergebnis: Eintrag „abgewiesen“ im Mailprotokoll und eine Unzustellbarkeitsmeldung an den Absender (sofern aus den eigenen Domänen). Er bleibt nicht mehr in der Warteschlange liegen und verschwindet auch nicht ohne Meldung; es bleibt nur der vorübergehend abgelehnte zur nächsten Wiederholung.

**Zu tun:** nichts.

## v1.15.134 — 2026-12-11 — Keine Doppelzustellung bei teilweise gescheiterter Wiederholung

- Eine zurückgehaltene Zustellfehler-Mail, die bei der automatischen Wiederholung oder der Freigabe nur für einen Teil der Empfänger scheitert (ein Server lehnt einen Empfänger vorübergehend ab), behält danach nur die noch offenen Empfänger. Bisher bekamen beim nächsten Versuch auch die Empfänger, bei denen die Zustellung schon geklungen hatte, die Mail ein zweites Mal.
- Die Prüfung „Warteschlange voll“ läuft für jede angenommene Mail höchstens alle 5 Sekunden neu (Messung: 3,3 ms je Prüfung bei 2.000 Mails in der Warteschlange).

**Zu tun:** nichts.

## v1.15.133 — 2026-12-11 — Volle Warteschlange: 451 statt Verlust; keine Meldungen an externe Absender

- Ist die Warteschlange zurückgehaltener Mails voll (2.000 Mails) oder der freie Speicherplatz unter 1 GB, antwortet das Gateway im SMTP-Dialog vorübergehend mit 451 — vor der Annahme. Exchange bzw. der Absender stellt die Mail später erneut zu (bis zu 2 Tage); nichts geht verloren und nichts geht unbearbeitet hinaus. Ab 100 Mails zeigt ein Band „Warteschlange: n von 2000 Mails“; das Gateway nimmt dann weiter an, du solltest die Warteschlange aber leeren (Einstellungen → Erweitert).
- Unzustellbarkeitsmeldungen gehen nur noch an Absender aus den eigenen Domänen. Bei eingehender Post ist der Absender oft gefälscht; eine Meldung an ihn wäre Rückstreuung. Für externe Absender bleibt das Ergebnis „abgewiesen“ im Mailprotokoll, die Zahl der unterdrückten Meldungen steht im Tagesbericht. Sind noch keine Postfächer und Domänen bekannt, meldet das Gateway wie bisher.

**Zu tun:** nichts.

## v1.15.132 — 2026-12-11 — Warteschlange verwirft nichts mehr, Meldungen an Absender begrenzt

- Die Warteschlange zurückgehaltener Mails verwarf ab 100 Einträgen still die älteste — obwohl diese Mail bei Wartungsmodus, Zustellfehler oder Verdacht die einzige Kopie sein kann. Jetzt bleibt jede Mail erhalten: Ab 100 Einträgen meldet das Gateway das im Protokoll und im Tagesbericht („Warteschlange über der Warnschwelle“); an der harten Grenze von 2.000 Mails lehnt es das Zurückhalten ab und meldet „Warteschlange VOLL“ — dann wird die Mail wie bei jedem anderen Fehler vor dem Zurückhalten behandelt, statt eine ältere zu löschen. Prüfe die Warteschlange unter Einstellungen → Erweitert und gib Mails frei oder lösche sie.
- Unzustellbarkeitsmeldungen an einen Absender sind auf 20 je Stunde begrenzt. Sendet jemand (oder eine Schleife, oder ein gefälschter Absender bei eingehender Post) in Masse fehlerhafte Mails, entfällt ab der Grenze die Meldung; das Ergebnis „abgewiesen“ steht weiter im Mailprotokoll, die Zahl der unterdrückten Meldungen im Tagesbericht.

**Zu tun:** nichts.

## v1.15.131 — 2026-12-11 — Portal-Ausfall bei verlangter Verschlüsselung wird gemeldet

- Scheitert beim Verschlüsseln das Anlegen oder Benachrichtigen im Portal für einen Empfänger, erfährt der Absender per Unzustellbarkeitsmeldung genau diese Empfänger. Bisher blieb der Fehler im Protokoll, die Mail galt als erledigt und wurde nicht zugestellt. Das Mailprotokoll führt den Fall als Verschlüsselungsfehler, nicht als Portalzustellung; die übrigen Empfänger werden wie gewohnt bedient. Nie geht die Mail dabei im Klartext hinaus.

**Zu tun:** nichts.

## v1.15.130 — 2026-12-11 — „Neu verarbeiten“ für gesperrte Mails in der Warteschlange

- Mails, die Verschlüsselung verlangten und unverarbeitet zurückgehalten wurden, tragen in der Warteschlange statt „Zustellen“ die Aktion „Neu verarbeiten“: Das gespeicherte Original läuft noch einmal durch die normale Verarbeitung — verschlüsselt, über das Portal oder mit Meldung an den Absender, nie im Klartext. Nach Erfolg verschwindet der Eintrag.
- Bei vermuteter Schleife gilt: Ohne verlangte Verschlüsselung lässt sich die Mail freigeben. Verlangte sie Verschlüsselung, bleibt nur „Löschen“ — eine erneute Verarbeitung ließe die Schleife wieder anlaufen. Der Hinweis über der Liste erklärt die Gründe und die Aktionen je Grund.
**Zu tun:** nichts.

## v1.15.129 — 2026-12-11 — Zurückgehaltene Mails mit verlangter Verschlüsselung gehen nie im Klartext hinaus

- Wird eine Mail unverarbeitet zurückgehalten (etwa bei einer Bilanz-Lücke) und hatte der Absender Verschlüsselung verlangt, ist die Freigabe in der Warteschlange gesperrt: Sie würde das Original im Klartext senden, mit sichtbarem Auslöser im Betreff. Die Oberfläche nennt den Grund; die Mail lässt sich löschen und vom Absender neu senden.
**Zu tun:** nichts.

## v1.15.128 — 2026-12-11 — Mailprotokoll: Namen der neuen Fehler-Aktionen

- Im Mailprotokoll erscheinen „Empfänger abgewiesen“, „Bilanz: Lücke“, „Bilanz: doppelt“ und „Schleife vermutet“ mit Namen und der Farbe der Gruppe „Fehler“.
**Zu tun:** nichts.

## v1.15.127 — 2026-12-11 — Direktversand: Bcc-Zeilen verlassen das Haus nicht

- Liefert ein Gerät oder Client im SMTP-Relay einen `Bcc:`- oder `Resent-Bcc:`-Kopf mit, entfernt das Gateway ihn beim Direktversand (samt Fortsetzungszeilen), bevor die Mail signiert und übergeben wird. Exchange Online streicht diese Köpfe selbst, der eigene Postfix nicht — sonst hätten alle direkten Empfänger die verdeckten gesehen. Text und Anhänge bleiben unverändert.
**Zu tun:** nichts.

## v1.15.126 — 2026-12-11 — Warnband für Mails, die deine Entscheidung brauchen

- Ein Band auf jeder Seite (für Verwalter) meldet zurückgehaltene Mails mit unklarem Zustellstatus, vermuteter Schleife oder Bilanz-Lücke sowie doppelt zugestellte Empfänger (heute und gestern, aus dem Mailprotokoll) und verweist auf die Warteschlange. Es verschwindet, sobald die Mails zugestellt oder gelöscht sind.
- Die Zeilen der Empfänger-Bilanz stehen in der Mail-Statistik der Übersicht direkt unter „Antworten in Ketten“ und „davon Stapel verhindert“.
**Zu tun:** nichts.

## v1.15.125 — 2026-12-11 — Unklarer Zustellstatus und vermutete Schleifen: zurückhalten statt verlieren oder doppelt senden

- Bricht die Verbindung zum Zielserver ab, nachdem der Mailinhalt gesendet wurde und bevor der Server den Empfang quittierte, ist offen, ob die Mail angekommen ist. Das Gateway sendet sie dann weder erneut noch weicht es auf einen anderen Zustellweg aus, sondern hält sie mit dem Grund „Zustellstatus unklar“ in der Warteschlange zurück. Du entscheidest dort: zustellen oder löschen. Es gibt keine automatische Wiederholung für diesen Grund. Bricht die Verbindung vor dem Senden des Inhalts ab, gilt weiter der bisherige Zustellfehler mit automatischer Wiederholung.
- Trägt die innere Hülle einer signierten Mail die Kennung dieses Gateways, wird sie als vermutete Schleife zurückgehalten (Grund „Schleife vermutet“), statt stillschweigend angenommen zu werden. Du kannst sie in der Warteschlange freigeben oder löschen.
- Dashboard und Tagesbericht zeigen die Empfänger-Bilanz jetzt immer, auch mit 0: „von N Mails: 0 ohne Ergebnis, 0 doppelt“. Die Warteschlangen-Kachel nennt zurückgehaltene Mails mit unklarem Zustellstatus, vermuteter Schleife oder Bilanz-Lücke getrennt.
**Zu tun:** nichts.

## v1.15.124 — 2026-12-11 — Empfänger-Bilanz: keine Mail geht still verloren oder doppelt hinaus

- Jede angenommene Mail wird am Ende geprüft: Jeder Empfänger hat genau ein Ergebnis — zugestellt, Portal, abgewiesen, zurückgehalten oder absichtlich verworfen (mit Grund). Bleibt ein Empfänger ohne Ergebnis, steht ein Fehler im Protokoll, die Statistik zählt „Bilanz: Lücke“, das Mailprotokoll zeigt die Aktion „Bilanz: Lücke“, und die Mail wird zurückgehalten statt verloren zu gehen. Wird ein Empfänger doppelt bedient, meldet das Gateway „Bilanz: doppelt“.
- Eigene signierte Post, die über eine externe Weiterleitung zurückkam und deren Signaturhülle sich nicht abnehmen ließ, wurde bisher verworfen. Sie wird jetzt unverändert zugestellt.
- Scheitert nach der erfolgreichen Zustellung ein nachgelagerter Schritt (etwa der Vermerk für die Signaturkette) und ist „Bei Fehler Original weiterleiten“ aktiv, bekommen nur Empfänger ohne Ergebnis das Original. Bisher erhielten alle Empfänger die Mail ein zweites Mal, unsigniert.
- Die Tenant-Weiterleitung an ein zweites Gateway behandelt abgelehnte Empfänger wie die übrige Zustellung (Meldung, Mailprotokoll, Warteschlange bei vorläufiger Ablehnung).
**Zu tun:** nichts.

## v1.15.123 — 2026-12-11 — Direktversand: Start ohne Aufbewahrungsdatei

- Fehlt beim Start des Direktversands die Datei mit der Aufbewahrungsdauer der Postfix-Protokolle, wird der Standardwert ohne Fehlermeldung verwendet.
**Zu tun:** nichts.

## v1.15.122 — 2026-12-11 — Abgelehnte Empfänger werden gemeldet, Postfix-Protokolle komprimiert

- Lehnt der Zielserver beim Einliefern nur einzelne Empfänger ab (etwa „Postfach unbekannt“), geht die Mail an die übrigen. Bisher blieb die Ablehnung unbemerkt, der Empfänger bekam nichts. Jetzt gilt: Endgültig abgelehnte Empfänger (5xx) erscheinen im Mailprotokoll mit der Aktion „abgewiesen“ (eine Zeile je Empfänger, mit Antwort des Servers), der Absender erhält genau eine Unzustellbarkeitsmeldung, und die Statistik zählt sie. Vorläufig abgelehnte Empfänger (4xx) kommen wie jeder Zustellfehler in die Warteschlange, nur sie. Keine Meldung gibt es bei leerem Absender und bei automatisch erzeugter Post.
- Ältere Tage des Postfix-Protokolls (Direktversand) werden komprimiert; das Dateidatum bleibt erhalten, die Aufbewahrung rechnet weiter ab dem Entstehungstag.
**Zu tun:** nichts.

## v1.15.121 — 2026-12-11 — Verschlüsselte Mail an gemischte Empfänger

- Eine verschlüsselt angeforderte Mail (Knopf „Verschlüsseln“ oder `#enc`) an mehrere Empfänger, von denen nur ein Teil ein Zertifikat hat, ging bei aktivem Nachrichtenportal nur an die Empfänger ohne Zertifikat (über das Portal). Die Empfänger mit Zertifikat bekamen die Mail nicht, ohne Unzustellbarkeitsmeldung an den Absender. Jetzt gehen Empfänger mit Zertifikat verschlüsselt direkt, alle übrigen über das Portal — jeder Empfänger genau einmal, auch bei An, Cc und Bcc. Bcc-Empfänger erscheinen in keinem Kopf. Ist die Verschlüsselung auch für die Empfänger mit Zertifikat nicht möglich, gehen alle über das Portal, nie im Klartext.
- Ohne aktives Portal bleibt es bei der Unzustellbarkeitsmeldung für die ganze Mail.
- - Verschlüsselte Mails an gemischte Empfänger, die vor dem Update gesendet wurden, findest du im Mailprotokoll unter der Aktion „Portal“ mit mehreren Empfängern; sende sie bei Bedarf erneut.
**Zu tun:** nichts.

## v1.15.120 — 2026-12-11 — Große Postfachlisten bei Exchange-Abgleich

- Verteilerliste, Regelaufteilung, App-Zugriffsbereich, Buchungsadressen und Rückbau-Vorschau übergeben ihre Adresslisten an PowerShell jetzt als Datei statt als Kommandozeilenargument. Unter Linux darf ein einzelnes Argument höchstens 128 KiB lang sein; ab etwa 4.500 Postfächern scheiterte der Abgleich mit „Argument list too long“, bevor Exchange erreicht wurde. Die Dateien sind nur für den Besitzer lesbar und werden nach dem Aufruf gelöscht.
**Zu tun:** nichts.

## v1.15.119 — 2026-12-11 — Postfachliste: Speichern vieler Zeilen ohne Stillstand

- Das Speichern der Postfachliste (auch „Alle Treffer“) berechnete für jede gesendete Zeile den Adressindex der Konfiguration neu; die Zeit wuchs quadratisch mit der Zahl der Zeilen. Bei 5.000 geänderten Postfächern stand die Weboberfläche gut 13 Sekunden, jetzt rund eine halbe Sekunde (2.500 Zeilen: 2,1 s → 0,2 s; 1.000 Zeilen: 0,36 s → 0,07 s). Der Index wird einmal je Speichervorgang gebaut.
- Nach einer Massenaktion mit S/MIME zeigt die Statuszeile, dass die Zertifikatsbestellung gestartet wurde und wo der Fortschritt steht.

**Zu tun:** nichts.

## v1.15.118 — 2026-12-11 — Postfachliste: Massenaktionen auf alle Treffer

- Neben „Alle (diese Seite)“ gibt es „Alle Treffer (N)“ und „Keine Treffer (N)“ für Aktivieren, Signatur und S/MIME sowie „Auf alle Treffer“ (Vorlage setzen), „Alle Treffer auf Standard“ und „Alle Treffer verwerfen“ (ruhende Wahl). Sie wirken auf alle Postfächer, die Suche und Filter treffen — über alle Seiten, nicht nur auf die angezeigte.
- Vor dem Ausführen zeigt ein Dialog eine Vorschau: wie viele Postfächer sich ändern und welche übersprungen werden, mit Grund (festgelegt durch eine Gruppe, von Exchange noch nicht erfasst, Raum-/Gerätepostfach, schon so gesetzt). Geändert wird erst nach „Anwenden“.
- Beim Einschalten von S/MIME nennt die Vorschau, wie viele Zertifikate neu bestellt würden (ohne Postfächer mit gültigem Zertifikat), die Kosten aus dem Katalog des gewählten Anbieters und den Hinweis „Eine Abbuchung je Sammellauf“. Ab 20 neuen Zertifikaten wird „Anwenden“ erst nach Eintippen der Zahl frei; der Server prüft das ebenfalls.
- Die Aktion läuft in einem Durchgang über den Speicherweg der Postfachliste: Es entsteht ein Sammellauf mit einer Abbuchung; Verteilerliste, Verarbeitungs-Sperre und festgelegte Vorlagen gelten unverändert. Ungespeicherte Änderungen auf der Seite werden vorher abgefragt.

**Zu tun:** nichts.

## v1.15.117 — 2026-12-11 — Postfachliste: Seiten, Suche und Filter am Server

- Die Postfachliste lädt eine Seite nach der anderen (50, 100, 250 oder 500 Zeilen) statt aller Postfächer auf einmal. Unter der Tabelle stehen Blätterknöpfe und der Zähler („101–200 von 5.000 Postfächern · Seite 2 von 50“). Suche und Filter wirken am Server auf alle Postfächer, nicht nur auf die geladene Seite; bei einem Filter zeigt der Zähler die Treffer und die Gesamtzahl.
- „Speichern“ schickt nur noch die Zeilen, die du auf der Seite geändert hast; alle übrigen Einträge bleiben unberührt, und Exchange wird nur für die geänderten Postfächer befragt.
- Blätterst du, suchst oder filterst du mit ungespeicherten Änderungen, fragt ein Dialog: „Speichern und weiter“, „Verwerfen“ oder „Abbrechen“. Bei „Abbrechen“ bleiben Seite, Änderungen und Filter, wie sie waren.
- „Alle“ und „Kein“ der Sammelaktionen wirken auf die angezeigte Seite und sind entsprechend beschriftet („Alle (diese Seite)“).
- Die Personenauswahlen (Mitglieder statischer Gruppen, „Immer dabei“, „Nie dabei“) bieten weiterhin alle Postfächer mit Signatur oder S/MIME an, unabhängig von der angezeigten Seite.

**Zu tun:** nichts.

## v1.15.116 — 2026-12-11 — Postfachliste liest die Gesundheit ohne die Oberfläche zu blockieren

- Die Postfachliste, ihr Speicherweg und die Gesundheits-Abfrage lesen den Prüfstand in einem eigenen Faden; bei vielen Postfächern bleibt die Oberfläche währenddessen bedienbar. Das Verwerfen veralteter Prüfergebnisse nach einer Änderung der Anbindung an Exchange lokal läuft im Nachlauf statt im Speichervorgang.

**Zu tun:** nichts.

## v1.15.115 — 2026-12-11 — Postfach-Gesundheit in eigener Datenbank

- Das Ergebnis der Postfachprüfung (Status und Einzelprüfungen je Postfach) liegt nicht mehr in `settings.json`, sondern in einer eigenen Datenbankdatei (`mailbox_health.db` im Datenverzeichnis). Es wächst mit der Zahl der Postfächer und machte bei vielen Postfächern den größten Teil der Einstellungsdatei aus; jede Änderung einer Einstellung schrieb es mit. Jetzt bleibt `settings.json` klein, und ein Prüflauf schreibt je Postfach eine Zeile.
- Der bisherige Bestand wird beim ersten Start übernommen und danach aus `settings.json` entfernt. Nichts geht verloren; bricht die Übernahme ab, bleibt der alte Bestand erhalten und wird beim nächsten Start erneut übernommen.
- Die Sicherung (Update & Backup) enthält die Gesundheit nicht mehr: Sie ist abgeleitet und wird beim nächsten Prüflauf (alle 30 Minuten) neu erzeugt. Das Diagnosepaket enthält statt aller Einträge die Zahl je Status und die auffälligen Postfächer.

**Zu tun:** nichts.

## v1.15.114 — 2026-12-11 — Senden & S/MIME: Knöpfe „Signieren“ und „Verschlüsseln“ enden immer

- Ein Klick auf „Signieren“ oder „Verschlüsseln“ in Classic Outlook konnte dauerhaft „… bearbeitet Ihre Anforderung“ anzeigen: Der Handler beendete den Vorgang nur, wenn alle Teilschritte (Anmeldung für die Fassungsmeldung, Kopfzeile lesen und setzen) zurückkamen oder nicht synchron warfen. Jetzt beendet eine feste Zeitgrenze von 3,5 Sekunden den Vorgang in jedem Fall; ein Fehler in einem Teilschritt hält den Knopf nicht mehr auf.
- Die Handler werden beim Laden des Skripts als Erstes registriert, damit ein Fehler weiter unten im Skript sie nicht verhindert.
- Fehler und Zeitüberschreitungen des Add-ins stehen im Protokoll des Gateways („Outlook-Add-in meldet (senden, …)“), über dieselbe Meldeführung wie beim Verfassen-Add-in.

**Zu tun:** nichts. Outlook lädt das geänderte Skript beim nächsten Start des Add-ins; Outlook neu zu starten beschleunigt das.

## v1.15.113 — 2026-12-11 — Add-ins im Postfach-Status: Messung und Zuweisung statt „nicht installiert“

- Exchange liefert Add-ins aus „Integrierte Apps“ bei `Get-App -Mailbox` nicht (Microsoft: der Parameter liefert nur vom Benutzer installierte und Standard-Add-ins). Ein leeres Ergebnis hieß bisher „Nicht installiert“, und nach 72 Stunden „Zuweisung prüfen“, auch wenn Outlook den Code des Add-ins ausführte.
- Hat Outlook den Code des Add-ins „Verfassen“ oder „Senden & S/MIME“ für das Postfach gemeldet, geht die Messung vor: Der Status ist „Hinweis“ mit dem gemessenen Stand. Die Abnahme zählt solche Postfächer weder als aktuell noch als fehlend und nennt sie gesondert.
- Ohne Messung steht „Von Exchange nicht gemeldet“ statt „Nicht installiert“.
- Der Katalog „Integrierte Apps“ wird mitgelesen: Das Add-in ist „allen“ oder „bestimmten Benutzern (n)“ zugewiesen. Bei bestimmten Benutzern zeigt der Status, ob das Postfach in der Liste steht. Die Zuweisung erscheint dort, wo das Add-in nicht als ausgeliefert und aktuell gemeldet ist.

**Zu tun:** nichts. Die Zuweisung erscheint nach der nächsten Postfachprüfung (Postfächer → Status aktualisieren).

## v1.15.112 — 2026-12-11 — Add-in-Abrufe blockieren die Oberfläche nicht mehr

- Das Festhalten des Code-Stands, den die Add-ins „Verfassen“ und „Senden & S/MIME“ melden, schreibt in eine Datenbankdatei. Es lief direkt in der Ereignisschleife der Weboberfläche und hielt sie bei Plattenzugriff oder Sperre der Datei an. Es läuft jetzt in einem eigenen Faden.

**Zu tun:** nichts.

## v1.15.111 — 2026-12-11 — Add-in-Messung: Erststart mit mehreren Zugriffen, Aufräumen nach dem Systemstart

- Die Datenbank der Add-in-Messung wird beim ersten Zugriff von genau einem Faden eingerichtet. Öffneten mehrere Zugriffe die frische Datei gleichzeitig, konnte der Wechsel in den WAL-Modus sofort mit „database is locked“ scheitern, ohne die Wartezeit abzuwarten; er wird jetzt wiederholt.
- Das Aufräumen abgelaufener Messungen (höchstens einmal je Stunde) lief nach einem Systemstart vor Ablauf der ersten Stunde nicht an, weil „noch nie aufgeräumt“ als Zahl 0 gespeichert war und mit der Systemlaufzeit verglichen wurde. Der Zeitpunkt wird jetzt je Datenbankdatei geführt, „noch nie“ ist ein eigener Zustand.

**Zu tun:** nichts.

## v1.15.110 — 2026-12-11 — Postfach-Einstellungen: Änderungen gleichzeitiger Schreiber gehen nicht mehr verloren

- Die Einstellungen aller Postfächer werden von mehreren Stellen geschrieben: Postfachliste, Abwesenheit (Kalender-Automatik, Ankündigung), Self-Service, Vorlagen-Umbenennung, Abgleich der Adressen. Jede Stelle las den Stand, änderte ihn und schrieb ihn zurück; schrieb dazwischen eine andere Stelle, ging deren Änderung verloren (etwa ein Abwesenheitsfeld, während die Postfachliste auf Exchange wartete).
- Alle Stellen lesen, ändern und schreiben jetzt in einem Schritt unter derselben Sperre. Beim Speichern einzelner Zeilen der Postfachliste werden Felder, die andere Stellen im selben Eintrag pflegen, erst beim Schreiben aus dem aktuellen Stand übernommen.
- Die Sperre der Postfachliste aus v1.15.109 entfällt nicht; sie ordnet weiterhin gleichzeitige Speichervorgänge der Liste.

**Zu tun:** nichts.

## v1.15.109 — 2026-12-11 — Postfachliste: Abruf in Seiten, Speichern einzelner Zeilen

- Der Abruf der Postfachliste kann seitenweise erfolgen, mit Suche und Filtern (Typ, Signatur, S/MIME, eigene Wahl, ruhende Wahl) am Server; die Antwort nennt Gesamtzahl, Treffer und Seitenzahl. Ohne Seitenangabe liefert er wie bisher die ganze Liste. Die abgeleiteten Zeilen werden kurz zwischengespeichert und mit jeder Änderung der Einstellungen neu gebaut.
- Das Speichern kann sich auf einzelne Zeilen beschränken: Mit `teil` ändern oder entfernen nur die gesendeten Zeilen ihren Eintrag, alle übrigen bleiben unverändert und die Verteilerliste folgt dem Endstand. Ohne `teil` gilt weiter die ganze gesendete Liste.
- Zwei gleichzeitige Speichervorgänge laufen nacheinander ab. Bisher las jeder den Stand vor dem Warten auf Exchange, sodass der zweite die Änderungen des ersten überschreiben konnte.
- Die Oberfläche nutzt die neuen Möglichkeiten noch nicht; sie ändert sich mit einer folgenden Fassung.

**Zu tun:** nichts.

## v1.15.108 — 2026-12-11 — Gesundheitsprüfung: Add-in-Messung in einem Zug

- Die Postfachprüfung liest die gemessene Fassung des Add-in-Codes einmal für alle Postfächer, statt sie je Postfach und Add-in einzeln abzurufen. Der Einzelabruf baute jedes Mal den Zuordnungsindex der Postfachkonfiguration neu auf; der Aufwand wuchs quadratisch mit der Zahl der Postfächer. Gemessen für 2 Abfragen je Postfach: 1.000 Postfächer 1,16 s → 0,01 s, 5.000 Postfächer 14,4 s → 0,05 s.

**Zu tun:** nichts.

## v1.15.107 — 2026-12-11 — Messung des Add-in-Codes in eigener Datenbank

- Welche Fassung des Add-in-Codes Outlook je Postfach und Client ausführt, liegt jetzt in einer eigenen Datenbank im Datenordner statt in den Einstellungen. Jede Tagesmeldung schreibt eine Zeile; die Einstellungsdatei wird dafür nicht mehr neu geschrieben. Gemessen mit 30.000 Zeilen (5.000 Postfächer, 3 Clients, 2 Add-ins): 0,7 ms je Schreibvorgang.
- Die Grenze liegt bei 50.000 Postfächern (vorher 1.000, darüber hörte die Messung ohne Hinweis auf). Postfächer über der Grenze fehlen nicht mehr still: Der Postfach-Status nennt die Zahl („n Postfächer nicht gemessen“), das Protokoll hat eine Zeile je Postfach.
- Vorhandene Messwerte werden beim ersten Aufruf automatisch übernommen. Die Datenbank gehört nicht ins Backup; sie baut sich binnen eines Tages von selbst neu auf.

**Zu tun:** nichts.

## v1.15.106 — 2026-12-11 — Einrichtung „Senden & S/MIME“: kürzere Texte

- Der Abschnitt **Senden & S/MIME** in der Einrichtung ist kürzer gefasst: Die Einleitung und die Zeile zur Fassung des Add-ins passen jetzt auf einem breiten Bildschirm ohne Aufklappen; am Handy bleiben sie wie alle Hinweise eingeklappt.

**Zu tun:** nichts.

## v1.15.105 — 2026-12-11 — Einrichtung und Einstellung für das Add-in „Senden & S/MIME“

- In der Einrichtung gibt es einen Abschnitt **Senden & S/MIME** mit der Adresse des Manifests (kopieren, Erreichbarkeit prüfen), den Schritten im Admin Center und „Stand prüfen“. Das Manifest ist fest (Fassung 1.0.0.0); ein Aktualisieren ist nie nötig.
- Neuer Schalter **Signatur beim Senden prüfen** (Vorgabe aus): Beim Senden einer neuen HTML-Mail gleicht das Add-in die Signatur mit der aktuellen Vorlage ab und tauscht sie nur bei Abweichung. Gesendet wird immer; bei jedem Fehler bleibt der Entwurf unverändert.
- Ist der Schalter an und das Add-in im Admin Center nicht bereitgestellt, erscheint die Aufgabe „Add-in „Senden & S/MIME“ im Admin Center bereitstellen“.

**Zu tun:** Nur wenn du die Prüfung beim Senden nutzen willst: unter *Einrichtung → Senden & S/MIME* das Add-in im Admin Center bereitstellen und den Schalter einschalten. Ohne Schalter ändert sich nichts.

## v1.15.104 — 2026-12-11 — Postfach-Status zeigt das Add-in „Senden & S/MIME“

- Die Postfachprüfung fragt jetzt auch das Add-in „Senden & S/MIME“ ab: Je Postfach steht, ob Exchange es ausgeliefert hat und in welcher Fassung. Im Postfach-Status erscheint es als „Add-in Senden“ neben den beiden anderen.
- Das Add-in meldet beim Senden einmal je Tag und Client, welche Fassung seines Codes Outlook ausführt. Die Postfachprüfung zeigt diesen gemessenen Stand getrennt vom Verfassen-Add-in und warnt, wenn Outlook eine ältere Fassung ausführt (klassisches Outlook ganz beenden und neu starten).
- Das Melden hält das Senden nie auf (höchstens zwei Sekunden) und nutzt dieselbe stille Anmeldung wie die Signaturprüfung. Konten auf Exchange lokal ohne Token melden sich dort nicht.

**Zu tun:** nichts.

## v1.15.103 — 2026-12-11 — Add-in „Senden & S/MIME“: Signatur-Schlussprüfung (Vorgabe aus)

- Das Add-in „Senden & S/MIME“ meldet sich jetzt wie das Verfassen-Add-in still am Gateway an (Skript steht in der Freigabeliste für Outlook Classic). Mit der Einstellung `SENDEN_PRUEFUNG_AKTIV` (Vorgabe aus) prüft es beim Senden einer neuen HTML-Mail, ob die eingefügte Vorlage noch zu Absender und Empfängern passt, und tauscht die Signatur nur dann, einmal. Gesendet wird in jedem Fall, spätestens nach 4,5 Sekunden.
- Das Verfassen-Add-in hinterlegt dafür im Entwurf die Kopfzeile `X-Exo-Sig-Vorlage` mit einer Kurzkennung der Vorlage (kein Vorlagenname). Das Gateway entfernt sie beim Versand.
- Die Prüfung richtet sich nach dieser Kennung, nicht nach dem Text: Eine von Hand getauschte Signatur erkennt sie nicht. Antworten, Weiterleitungen, Nur-Text und Outlook mobil bleiben unberührt.

**Zu tun:** nichts.

## v1.15.102 — 2026-12-11 — Protokollseite: Kasten folgt Elementen, die nach dem Laden erscheinen

- Die Höhe des Protokollkastens wird jetzt neu berechnet, sobald sich oberhalb davon etwas ändert (Hinweisleiste, nachgeladene Schrift). Bisher beobachtete die Seite nur die Suchkarte; erschien eine Leiste erst nach der ersten Messung, ragte der Kasten um deren Höhe über den unteren Fensterrand hinaus, erschien sie davor, nicht.

**Zu tun:** nichts.

## v1.15.101 — 2026-12-11 — Sammelbestellung: eine Abbuchung für den ganzen Lauf, Zahlungsfehler richtig gemeldet

- Eine Sammelbestellung (mehrere Zertifikate in einem Lauf) lässt den Hub den fehlenden Betrag für alle Bestellungen **einmal** einziehen (Gesamtpreis abzüglich Guthaben, mindestens 0,50 €) statt je Zertifikat. Die Vorschau nennt diesen Betrag und dass er in einer einzigen Abbuchung eingezogen wird; vorher stand dort ein Vielfaches des Aufladeschritts. Wird der Lauf abgebrochen oder werden nicht alle Postfächer bestellt, geht der nicht verbrauchte Teil ans Zahlungsmittel zurück. Ein Hub ohne Sammelbestellung (vor 0.24.193) wird weiter je Bestellung bezahlt.
- Lehnt der Hub eine Bestellung wegen der Zahlung ab (Karte abgelehnt oder kein Zahlungsmittel hinterlegt), nennt das Gateway jetzt Grund und Betrag und hält den Sammellauf an. Bisher erschien dafür „Nicht freigegeben/ungültiger Key“.

**Zu tun:** nichts.

## v1.15.100 — 2026-12-11 — Einstellungsseite: kein Fehler bei unvollständigem Einstellungsspeicher

- Die Einstellungsseite antwortete in seltenen Zuständen mit „Internal Server Error“: Fehlte dem Einstellungsspeicher ein deklarierter Schlüssel (etwa `NOTIFICATION_MAILBOX`), konnte die Vorlage ihn nicht ausgeben. Die Ansicht für Vorlagen (`get_all()`, `public_view()`) enthält jetzt jeden deklarierten Schlüssel mit seinem Vorgabewert, so wie `get()` es schon immer tat.

**Zu tun:** nichts.

## v1.15.99 — 2026-12-11 — Vorlagen-Meta und Dateischreiben: gleichzeitig und unter Windows sicher

- Die Meta-Dateien der Signaturvorlagen werden wie die übrigen Zustandsdateien über eine eigene Temp-Datei je Schreibvorgang geschrieben.
- Das gemeinsame Schreiben von Dateien stellt gleichzeitige Schreiber auf dasselbe Ziel hintereinander (Sperre je Zielpfad); unter Windows wird das Umbenennen bei „Zugriff verweigert“ kurz wiederholt, falls ein Virenscanner oder Suchindex die Zieldatei gerade hält.

**Zu tun:** nichts.

## v1.15.98 — 2026-12-11 — Einstellungen: gleichzeitiges Speichern ohne Fehler

- `settings.json` wird beim Speichern über eine Temp-Datei mit eindeutigem Namen geschrieben (Rechte 600 von Anfang an) statt über eine feste `settings.tmp`. Schreiben mehrere Prozesse oder Aufgaben gleichzeitig, etwa der Webprozess und ein Aufruf per `docker exec`, findet keiner mehr die Datei des anderen vor; bisher konnte der zweite Schreiber mit „Datei nicht gefunden“ abbrechen und die Änderung ging verloren.
- Dasselbe gilt für die Zustandsdateien des Gateways (Plattenplatz-Warnung, Wächter, Abwesenheits-Zugriff, Abweisungen eigener Exchange-Post, CSP-Berichte, Zertifikats-Durchsicht, Widerrufsvermerk) und für das TLS-Zertifikat: Sie werden über eine eigene Temp-Datei je Schreibvorgang geschrieben, die Rechte stehen vor dem Umbenennen.
- Die Sicherungskopie `settings.bak` wird kopiert statt umbenannt: `settings.json` fehlt beim Speichern keinen Augenblick, ein gleichzeitig startender Prozess fällt dadurch nicht auf die Vorgabewerte zurück.

**Zu tun:** nichts.

## v1.15.97 — 2026-12-11 — DKIM-Schlüsselwechsel in Ortszeit

- Beim DKIM-Schlüsselwechsel steht „seit …“ in der Anzeige-Zeitzone der Einstellungen (Einstellungen → Erweitert) statt in UTC, wie alle anderen Zeitangaben der Oberfläche; ein unlesbarer Zeitpunkt bleibt leer.

**Zu tun:** nichts.

## v1.15.96 — 2026-12-11 — Zustellprotokoll des Direktversands bleibt über Updates erhalten

- Der Postfix-Container des Direktversands schreibt sein Zustellprotokoll nach `data/mta/log/postfix.log` (Verzeichnis nur für den Gateway-Benutzer, Datei lesbar) statt in den Container. Es überlebt damit ein Update, rotiert täglich und wird nach 30 Tagen gelöscht. Die Aufbewahrung ist die vorhandene Einstellung „Aufbewahrung (Tage)“ (Vorgabe 30); das Gateway gibt sie beim Speichern und beim Start an den Postfix-Container weiter. `0` behält das frühere Verhalten (Protokoll nur im Container, die letzten sieben Tage).
- Das Backup und das Diagnosepaket enthalten das Protokoll nicht: Es wächst nach und ist keine Einstellung. Die übrige MTA-Konfiguration bleibt im Backup. Ein älteres Backup, das das Protokoll noch enthält, stellt es nicht wieder her.

**Zu tun:** nichts.

## v1.15.95 — 2026-12-11 — Hinweise in der Oberfläche als Kurzfassung

- Erklärtexte in der Oberfläche sind jetzt Kurzfassungen mit höchstens 300 sichtbaren Zeichen: ein, zwei Sätze, ohne Aufklappbereich und ohne Tabelle. Wo mehr dazugehört, führt „Mehr dazu“ zur Langfassung in `docs/hintergruende.md` auf GitHub. Betroffen sind rund 80 Hinweise auf den Seiten Postfächer, Notbetrieb, Verbindung, Erweitert, S/MIME, Einrichtung und weiteren.
- Der Aufklappbereich „mehr…“ der Lizenz-Erklärung entfällt; die Zwei-Wege-Erklärung steht in der Langfassung.
- Die Liste der verfügbaren Signatur-Variablen im Vorlagen-Editor steht nicht mehr unter dem Editor, sondern in der Langfassung („Signatur-Variablen“); der Hinweis nennt weiter die Namensräume und führt zu allen Variablen.

**Zu tun:** nichts.

## v1.15.94 — 2026-12-10 — Knöpfe „Verschlüsseln“/„Signieren“ wirken im Gateway

- Die Kopfzeile `X-Exo-Smime`, die die Knöpfe des Add-ins „Senden & S/MIME“ am Entwurf setzen, wird jetzt ausgewertet: `verschluesseln` verschlüsselt die Mail wie `#enc` im Betreff, `signieren` lässt die normale Signatur, `keine` unterdrückt die digitale Signatur wie `#nodigsig`. Für Verschlüsselung gelten dieselben Regeln wie bei `#enc` (Zertifikat, Portal, Unzustellbarkeitsmeldung bei abgeschaltetem S/MIME).
- Trägt der Betreff `#enc` oder `#nodigsig`, hat dieser Vorrang und der Kopf bleibt ohne Wirkung: Der Auslöser steht lesbar im Betreff, der Kopf ist unsichtbar und kann nach einem Wechsel des Knopfs veraltet sein.
- Der Kopf wird vor der Zustellung entfernt und erreicht den Empfänger nie.

**Zu tun:** nichts.

## v1.15.93 — 2026-12-10 — Verfassen-Add-in: Zertifikats-Hinweis auch ohne #enc

- Die Zeile zu den Empfängerzertifikaten erschien nur, wenn der Betreff den Auslöser (etwa `#enc`) trug. Sie erscheint jetzt, sobald das Postfach S/MIME hat und externe Empfänger eingetragen sind: „Zertifikat: 1 von 3 Empfängern ohne – mit #enc geht die Mail über das Portal“, bei vorhandenem Auslöser „… – die Mail geht über das Portal“, sonst „Alle Empfänger haben ein Zertifikat“. Ohne Portal steht nur die Zählung.
- Rein interne Mails und Postfächer ohne S/MIME zeigen keine Zeile. Gezählt werden nur externe Empfänger; ein abgelaufenes Zertifikat gilt als fehlend.

**Zu tun:** nichts. Outlook einmal ganz neu starten, damit der neue Code geladen wird.

## v1.15.92 — 2026-12-10 — Ausgehende SMTP-Verbindungen: EHLO-Name einmal bestimmt

- Ausgehende Verbindungen (Smarthost, Submission, Weiterleitung, Zertifikats-Bestellung) nannten sich ohne eingetragenen öffentlichen Hostnamen über eine Namensauflösung des eigenen Rechners (`socket.getfqdn()`), bei jeder Verbindung neu. Auf Hosts mit langsamer Namensauflösung kostete das jedes Mal Sekunden bis über eine halbe Minute.
- Der Name wird jetzt höchstens einmal je Prozess bestimmt und gemerkt: der öffentliche Hostname; sonst einmalig der Rechnername, abgefragt im Hintergrund mit einer Frist von drei Sekunden und nur übernommen, wenn er einen Punkt enthält; sonst die Adresse als Literal `[ip]`, wie es die Python-Bibliothek selbst bildet. Eine Änderung des öffentlichen Hostnamens gilt sofort.

**Zu tun:** nichts. Mit eingetragenem öffentlichem Hostnamen (Einrichtung) steht dieser Name in der EHLO-Zeile.

## v1.15.91 — 2026-12-10 — SMTP-Listener begrüßt ohne Namensauflösung

- Der SMTP-Listener (Port 25 und 587) ermittelte den Namen für Begrüßung und EHLO-Antwort bei jeder Verbindung über eine Namensauflösung des eigenen Rechners (`socket.getfqdn()`), bevor er den konfigurierten Namen einsetzte. Auf Hosts mit langsamer Namensauflösung wartete der Absender dadurch Sekunden bis über eine halbe Minute auf die Begrüßung. Der Name kommt jetzt direkt aus der Konfiguration (öffentlicher Hostname, sonst Zertifikatsdomain, sonst Rechnername), ohne Auflösung. Die Begrüßung selbst bleibt unverändert.
- Dieselbe Auflösung entfällt bei der Kennung für den Notbetrieb-Posteingang (Rückfall ohne öffentlichen Hostname) und bei der Selbstprüfung des Listeners in den Einstellungen.
- Ausgehende Verbindungen (Smarthost, Submission) nutzen weiter den öffentlichen Hostnamen als EHLO-Namen; ist keiner eingestellt, wählt die Python-Bibliothek den Namen wie bisher.

**Zu tun:** nichts. Wer noch keinen öffentlichen Hostnamen eingetragen hat, sollte ihn unter Einrichtung setzen — er erscheint dann in Begrüßung und EHLO.

## v1.15.90 — 2026-12-10 — Lange Pfade und Namen in Code-Feldern brechen auf schmalen Bildschirmen um

- Lange Pfade, Adressen und Namen in `<code>`-Elementen ragten auf Telefonbreite über den Rand der Karte hinaus. Sie brechen jetzt an beliebiger Stelle um.

**Zu tun:** nichts.

## v1.15.89 — 2026-12-10 — Schreibende Anfragen ohne Anmeldung bekommen 401 statt der Anmeldeseite

- Eine Anfrage ohne Anmeldung an eine Verwaltungsseite außerhalb von `/api/` — etwa `POST /settings` — wurde zur Anmeldeseite umgeleitet. Ein Skript oder `fetch`, das der Umleitung folgt, erhielt die Anmeldeseite mit Status 200 und konnte die Änderung für gespeichert halten, obwohl nichts geschrieben wurde.
- Jetzt gibt es eine gemeinsame Entscheidung: Schreibende Methoden (POST, PUT, PATCH, DELETE), Anfragen mit `Accept: application/json` sowie alles unter `/api/` und `/log/` bekommen ohne Anmeldung 401, mit Auslieferungs-Kennwort 403. Nur ein Browser, der eine Seite per GET lädt, wird zur Anmeldung umgeleitet.
- Geändert wurde nur die Antwort auf nicht angemeldete Anfragen; wer angemeldet ist, merkt nichts.

**Zu tun:** nichts.

## v1.15.88 — 2026-12-10 — Postfach-Status: Add-in-Code in Outlook wird gemessen

- Die Postfachprüfung meldete „Signatur automatisch einfügen … aktuell“, sobald das Manifest in Exchange aktuell war. Welchen Code Outlook ausführt, sagt das nicht: Das klassische Outlook behält die Laufzeit des Add-ins bis zum Neustart und führte so eine ältere Fassung aus, während der Status „aktuell“ zeigte; neuere Funktionen (etwa der Zertifikats-Hinweis) fehlten, ohne dass etwas auffiel.
- Das Gateway hält jetzt je Postfach und Client (PC, Web, Mac, Handy) fest, welche Fassung der Laufzeit beim letzten Abruf lief und welche Fassung das Gateway damals auslieferte. Ein Client, der eine ältere Fassung als das Gateway ausführte, macht aus „aktuell“ eine Warnung: „Outlook führt veralteten Code aus: PC 1.15.67 statt 1.15.84 … Outlook ganz beenden und neu starten“. Bei aktuellem Code zeigt die Zeile den gemessenen Stand je Client.
- Unter Einstellungen → Signatur steht ein Hinweis „N Postfächer mit veraltetem Add-in-Code“ mit den betroffenen Postfächern und Clients. Er verschwindet, sobald das Postfach mit dem neuen Stand abruft. Wurde das Gateway seit dem Abruf aktualisiert, gilt der Stand als nicht neu gemessen — weder aktuell noch veraltet.
- Gemessen wird nur für Postfächer, die das Gateway betreut; Einträge verfallen nach 14 Tagen. Das Knopf-Add-in und das Add-in „Senden & S/MIME“ melden ihre Fassung nicht mit und zeigen deshalb keinen gemessenen Stand.

**Zu tun:** nichts. Ein Postfach erscheint mit seinem Stand, sobald sein Outlook das Verfassen-Add-in einmal abgerufen hat.

## v1.15.87 — 2026-12-11 — Neues Add-in „Senden & S/MIME“ (erste Fassung)

- Zusätzliches Outlook-Add-in mit eigener Kennung und eigenem Manifest unter `/addin/senden/manifest.xml`. Beim Verfassen erscheint im Menüband eine Gruppe mit den Knöpfen „Verschlüsseln“ und „Signieren“ sowie „S/MIME-Optionen“ (Aufgabenbereich, vorerst ein Platzhalter). Die Knöpfe schalten die Kopfzeile `X-Exo-Smime` (`verschluesseln`, `signieren`, `keine`) und zeigen einen kurzen Hinweis.
- Das Gateway wertet diese Kopfzeile noch nicht aus; die Markierungen `#enc` und `#nodigsig` gelten unverändert.
- Beim Senden fragt das Add-in die Einstellung `SENDEN_PRUEFUNG_AKTIV` ab (Vorgabe aus). Die Nachricht wird in jedem Fall gesendet, auch wenn das Gateway nicht antwortet (Zeitgrenze unter drei Sekunden).
- Das Manifest ist für die geplanten Ausbaustufen vollständig, damit nach der Bereitstellung keine neue Zustimmung im Admin Center nötig wird. Das Verfassen-Add-in bleibt unverändert.

**Zu tun:** nichts — das Add-in ist optional. Zur Nutzung im Microsoft 365 Admin Center unter „Integrierte Apps“ das Manifest von `/addin/senden/manifest.xml` hochladen.

## v1.15.86 — 2026-12-10 — Verfassen-Add-in: Zertifikats-Zeile auch bei langsamer Signatur-Antwort

- Die Zeile „Verschlüsselung: n von m Empfängern ohne Zertifikat“ erscheint jetzt auf jedem Weg, auf dem das Add-in beim Ändern der Empfänger endet — auch wenn die Signatur-Antwort des Gateways zu spät kommt und die Zeitgrenze greift. Bisher wartete nur der reguläre Abschluss auf die Zeile (höchstens drei Sekunden).

**Zu tun:** nichts. Outlook einmal ganz neu starten, damit der neue Code geladen wird.

## v1.15.85 — 2026-12-10 — Verfassen-Add-in: Zertifikats-Hinweis erscheint zuverlässig

- Die Zeile „Verschlüsselung: n von m Empfängern ohne Zertifikat“ blieb im Verfassen-Fenster aus, weil Outlook das Add-in beendete, bevor der Hinweis fertig war. Das Add-in wartet jetzt mit dem Beenden auf den Hinweis (höchstens drei Sekunden; scheitert der Abruf, bleibt es still und beendet trotzdem).
- Das Manifest ändert sich nicht; die Laufzeit-Datei kommt vom Gateway.

**Zu tun:** nichts. Outlook einmal ganz neu starten, damit der neue Code geladen wird.

## v1.15.84 — 2026-12-10 — Zeitangaben in der Anzeige-Zeitzone, Gruppenrahmen auf schmalen Bildschirmen

- Uhrzeiten und Daten, die die Oberfläche im Browser berechnet (Zeitstempel in Tabellen, „geprüft um …“, „Stand …“, Gültigkeitsdaten), erscheinen in der Log-Zeitzone aus Einstellungen → Erweitert statt in der Zeitzone des Browsers. Bisher zeigte derselbe Zeitpunkt auf einem Rechner in einer anderen Zeitzone eine andere Uhrzeit als in den Protokollen.
- Gruppenrahmen (`fieldset`) ragen auf schmalen Bildschirmen (z. B. 390 px) nicht mehr über den Rand hinaus.

**Zu tun:** nichts. Prüfe unter Einstellungen → Erweitert (Log-Zeitzone), dass die gewünschte Zeitzone eingestellt ist.

## v1.15.83 — 2026-12-09 — Verfassen-Add-in: Hinweis zu fehlenden Empfängerzertifikaten (Vorschau)

- Trägt der Betreff den Verschlüsselungs-Auslöser (Vorgabe `#enc`), zeigt das Verfassen-Add-in nach jedem Empfängerwechsel eine kurze Zeile am Entwurf, zum Beispiel „Verschlüsselung: 2 von 3 Empfängern ohne Zertifikat, die Mail geht über das Portal“ oder „Zertifikate für alle Empfänger vorhanden“. Eigene Postfächer zählen nicht mit, sie werden nicht verschlüsselt. Nur für Postfächer, bei denen S/MIME eingeschaltet ist.
- Dafür liefert das Gateway je Empfänger nur den Zustand (vorhanden, abgelaufen, fehlt, intern), keine Zertifikatsdaten; der Abruf braucht die Anmeldung des Add-ins und ist je Aufruf (20 Adressen) und je Minute (60 Adressen) begrenzt.
- Das Manifest des Add-ins bleibt unverändert; im Admin Center ist nichts zu aktualisieren.

**Zu tun:** nichts.

## v1.15.82 — 2026-12-09 — Protokoll: Umbrechen auf Wunsch

- Im Live-Protokoll gibt es den Schalter „Umbrechen“ (Vorgabe aus). Eingeschaltet brechen lange Zeilen um; die Wahl bleibt im Browser gespeichert. Ausgeschaltet rollen lange Zeilen seitlich, auch auf schmalen Bildschirmen.

**Zu tun:** nichts.

## v1.15.81 — 2026-12-09 — Protokoll: Zeilen brechen nicht mehr um

- Das Protokoll bricht lange Zeilen auch auf schmalen Bildschirmen (unter 600 px Breite) nicht mehr um. Sie rollen seitlich im Kasten, wie auf großen Bildschirmen; eine Zeile bleibt eine Zeile.

**Zu tun:** nichts.

## v1.15.80 — 2026-12-08 — Quelle der Bausteine: Hinweisbox mit Link zur Dokumentation

- Die Hinweisbox zeigt nur noch die zwei Kurzpunkte und den Link „Mehr dazu“. Die Mindestversionen der Outlook-Clients, die Sonderfälle (Nur-Text-Mails und „Privat“ auf Outlook mobil, Pflicht-Disclaimer, „Letztes Wort bei Antworten“) und der Hinweis zu Hybrid-Postfächern stehen in der Dokumentation unter „Quelle der Bausteine: Add-in oder Gateway“.

**Zu tun:** nichts.

## v1.15.79 — 2026-12-08 — Quelle der Bausteine: Zeile zu Outlook mobil gekürzt

- Unter „Details“ der Hinweisbox steht unter der Tabelle nur noch: „Außerdem auf Outlook mobil: Nur-Text-Mails und das Stichwort „Privat“ werden nicht berücksichtigt.“

**Zu tun:** nichts.

## v1.15.78 — 2026-12-08 — Quelle der Bausteine: kürzere Hinweisbox mit Mindestversionen

- Die Hinweisbox unter „Quelle der Bausteine“ nennt nur noch zwei Punkte: Mails, die nicht aus Outlook kommen, bekommen den Baustein nicht; gelöschte oder falsch gewählte Signaturen sowie gelöschte Disclaimer werden nicht korrigiert (je nach betroffenem Baustein gekürzt, bei „nur Banner“ entfällt der zweite Punkt). Titel: „Ohne Gateway hängen … allein am Add-in:“.
- Unter „Details“ stehen die Mindestversionen der Outlook-Clients nach Microsoft Learn: Windows klassisch 2104 (Build 13929.20296), Empfängerwechsel ab 2110 (Build 14527.20226), Absenderwechsel ab 2304 (Build 16327.20248); Outlook-App auf iOS und Android ab 4.2352.0, 4.2425.0 bzw. 4.2502.0; Outlook für Mac nur mit der neuen Oberfläche (ab 16.38.506, eine Mindestversion je Ereignis nennt Microsoft nicht).
- Der Hinweis am Haken „Hybrid-Nutzer einbeziehen“ (v1.15.77) aktualisiert sich nach dem Umlegen des Hakens, ohne die Seite neu zu laden.

**Zu tun:** nichts.

## v1.15.77 — 2026-12-08 — Hybrid-Postfächer ohne Verbindung zu Exchange lokal

- Sind Hybrid-Postfächer aktiviert, aber die Verbindung zu Exchange lokal (EWS) ist nicht eingetragen, gehen für diese Postfächer Abwesenheit, Zertifikatsbezug und die Signatur in OWA (lokal) nicht. Das meldet jetzt eine dringende Aufgabe („Verbindung zu Exchange lokal für Hybrid-Postfächer eintragen“) und ein Hinweis am Haken „Hybrid-Nutzer einbeziehen“ unter Einstellungen → Postfächer.
- Die Hinweisbox „Ohne Gateway fehlt …“ (Quelle der Bausteine) nennt diesen Fall nicht mehr; er ist ein unvollständiger Aufbau, keine Grenze des Add-ins.

**Zu tun:** Bei Hybrid-Postfächern unter Einstellungen → Exchange lokal (EWS) die EWS-Adresse, das Dienstkonto und das Kennwort eintragen; die Aufgabe verschwindet danach von selbst.

## v1.15.76 — 2026-12-08 — Quelle der Bausteine: eine gemeinsame Hinweisbox

- Fehlen mehrere Bausteine ohne das Gateway, steht eine Box „Ohne Gateway fehlen Signatur, Banner und Disclaimer:“ mit den gemeinsamen Punkten einmal, die Besonderheiten je Baustein mit dessen Namen davor.
- Der Punkt zu Antworten aus Postfächern auf dem eigenen Exchange-Server (Hybrid) erscheint nur, wenn es verarbeitete Hybrid-Postfächer gibt und der Zugang dorthin nicht eingerichtet ist.
- Klarere Sätze zur Signatur bei Antworten und zum Pflicht-Disclaimer.

**Zu tun:** nichts.

## v1.15.75 — 2026-12-08 — Quelle der Bausteine: kurze Hinweise statt langer Aufzählung

- Der Kasten „Ohne Gateway fehlt …“ nennt in Alltagssprache, wo ein Baustein fehlt (höchstens vier Punkte, z. B. „in Mails, die nicht aus Outlook kommen“). Versionen und genaue Grenzen stehen unter „Details“ im aufklappbaren Feld.
- Einleitung und Rückfrage beim Abschalten des Gateways sind gekürzt.

**Zu tun:** nichts.

## v1.15.74 — 2026-12-08 — Quelle der Bausteine: Lückenhinweis nur, wo es Lücken gibt

- Der Kasten „Ohne das Gateway als Rückfall“ erscheint nur noch, wenn das Add-in einen Baustein setzt und das Gateway ihn nicht anfügt. Setzt ihn weder Add-in noch Gateway, steht stattdessen eine Zeile („Kein Banner: weder Add-in noch Gateway setzen ihn.“); gilt für Signatur, Banner und Disclaimer.

**Zu tun:** nichts.

## v1.15.73 — 2026-12-08 — Gelöschte Bausteine wieder einfügen oder weglassen

- Hat das Verfassen-Add-in Signatur, Banner oder Disclaimer in den Entwurf gesetzt und jemand löscht den Baustein vor dem Senden, fügt das Gateway ihn beim Versand wieder an. Unter **Einstellungen → Signatur → Quelle der Bausteine** lässt sich das je Baustein abschalten („… im Entwurf gelöscht, fügt das Gateway … wieder ein“); dann bleibt ein gelöschter Baustein weg. Die Wahl wirkt nur, wo das Gateway den Baustein anfügt; sonst ist sie ausgegraut.
- Banner und Disclaimer: Bisher galt der Kopf des Add-ins allein als „steht im Entwurf“, ein gelöschter Banner blieb deshalb immer weg. Jetzt prüft das Gateway zusätzlich, ob der Baustein im Verfassenbereich noch steht; ein reines Bild ohne Text lässt sich so nicht prüfen und bleibt am Kopf erkannt. Die Signatur wurde schon bisher wieder angefügt.
- Das Protokoll nennt den Fall: „vom Nutzer im Entwurf gelöscht → wieder eingefügt / gelassen“.

**Zu tun:** nichts. Wer gelöschte Banner bisher nicht zurückhaben wollte, schaltet die Wahl für Banner und Disclaimer ab.

## v1.15.72 — 2026-12-08 — Laufanzeigen: Hub-Anbindung und Zertifikatsbestellung

- „Verbinden“ bleibt jetzt auch nach der Zustimmung gesperrt und zeigt den drehenden Pfeil, solange die Registrierung übermittelt wird.
- Während ein ausgestelltes Zertifikat eingespielt wird, zeigt die Bestellanzeige nur den drehenden Pfeil; der Haken erscheint erst danach.
- Neu: Hinweisband beim Wechsel auf HTTPS; die Ladeanzeige im Protokoll dreht ebenfalls.

**Zu tun:** nichts.

## v1.15.71 — 2026-12-08 — Meldungen nach der Ladeanzeige bleiben sichtbar

- Seit v1.15.69 blieb das Ergebnis nach der Ladeanzeige in drei Fällen unsichtbar: bei der Hub-Anbindung („Registrierung übermittelt“ bzw. Fehlermeldung) und bei der Anzeige eines TLS-Auftrags. Die Ergebnisse erscheinen wieder; „Verbinde…“ steht neutral statt im Fehlerrot.

**Zu tun:** nichts.

## v1.15.70 — 2026-12-08 — Daten im deutschen Format

- Daten stehen überall im deutschen Format (08.12.2026) statt als rohes ISO-Datum („2026-12-08“): Zustimmungs- und Einwilligungsdatum, Widerruf und Anfrage bei Zertifikaten, Gültigkeitsende und Fristen in den Zertifikatslisten, Ausstellungs- und Bereitstellungsmeldungen, Versionsliste im Update.

**Zu tun:** nichts.

## v1.15.69 — 2026-12-08 — Laufende Vorgänge zeigen überall den drehenden Pfeil

- Fünf Anzeigen eines laufenden Vorgangs zeigten nur Text: das Laden der Bedingungen (Reiter bei der Zustimmung und Fenster zum Zertifikatsbezug), „Verbinde… Registrierung wird übermittelt“ bei der Hub-Anbindung, „Ausstellung läuft“ beim Öffnen der TLS-Seite und der Zustand einer laufenden Zertifikatsbestellung („wird eingespielt“). Sie nutzen jetzt wie alle übrigen Abläufe die gemeinsame Anzeige mit drehendem Pfeil.

**Zu tun:** nichts.

## v1.15.68 — 2026-12-08 — Verfassen-Add-in: Abbruch vor dem Abruf wird gemeldet und angezeigt

- Gibt das Verfassen-Add-in auf, bevor es das Gateway fragt (die stille Anmeldung hängt, dem Client fehlen die Schnittstellen zum Setzen einer Signatur, der Client nennt die Art des Entwurfs nicht), kam bisher nichts am Gateway an: kein Abruf, keine Protokollzeile, und der Nutzer bekam bei „Nur Add-in“ keine Signatur. Jetzt gilt für den ganzen Ablauf eine Zeitgrenze von 60 Sekunden (Office bricht erst nach 300 Sekunden ab). Läuft sie ab, meldet das Add-in „Zeitüberschreitung vor Route-Aufruf, Schritt …“ mit dem zuletzt erreichten Schritt und beendet den Ereignishandler; eine danach eintreffende Antwort setzt keine Signatur mehr.
- Die beiden stillen Wege (Schnittstellen fehlen, Art des Entwurfs fehlt) melden sich einmal je Laufzeit. Die Meldung hängt an keinem Token und funktioniert deshalb auch, wenn die Anmeldung der Grund ist; das Postfach steht im Profil des Clients und zählt nur, wenn es ein bekanntes Postfach des Tenants ist. Der Bestand ist begrenzt.
- Einstellungen → Signaturen → „Quelle der Bausteine“ zeigt oben „N Postfächer: Das Add-in gab vor dem Abruf auf“ mit Postfach, Grund, Schritt und Zeitpunkt (Anzeige-Zeitzone) und nennt die Folge je nach Quelle der Bausteine: das Gateway fügt die Signatur beim Versand an, oder die Mails gehen ohne Signatur hinaus. Clients, die gar keine Signatur setzen können (fehlende Schnittstellen), stehen getrennt als Hinweis darunter und lösen keine Warnung aus. Ein Eintrag verschwindet, sobald dasselbe Postfach das Gateway wieder erreicht, spätestens nach 14 Tagen. Im Protokoll steht die Zeile „Outlook-Add-in meldet … [Abbruch vor dem Abruf: …]“.

**Zu tun:** nichts. Das Add-in lädt die neue Fassung beim nächsten Start von Outlook selbst; die Anzeige erscheint, sobald ein Postfach einen Abbruch meldet.

## v1.15.67 — 2026-12-08 — Signatur behält Zeilenabstände auch beim Einfügen durch das Gateway

- Die Absatz-Härtung aus v1.15.66 gilt jetzt für jede gerenderte Vorlage: Gateway-Versand, Vorschau, Abwesenheitsnotiz und Add-in liefern dasselbe HTML. Text direkt in Tabellenzellen steht in einem eigenen Absatz mit `margin:0`, sodass Formatvorlagen einer beantworteten Mail (Abstand nach unten, 1,5-fache Zeilenhöhe) die Signatur beim Empfänger nicht auseinanderziehen. Die Erkennung vorhandener Signaturen im Verlauf wertet nur den Text aus und ist davon nicht berührt. Die Größenprüfung für Outlook zählt die längere Fassung.

**Zu tun:** nichts.

## v1.15.66 — 2026-12-08 — Verfassen-Add-in: Signatur behält beim Antworten ihre Zeilenabstände

- Beim Antworten übernimmt Outlook die Formatvorlagen der Ursprungsmail in den Entwurf. Text, der direkt in einer Tabellenzelle der Signatur stand, erbte dadurch deren Absatzabstände und Zeilenhöhe; die Signatur erschien auseinandergezogen. Das Add-in setzt jetzt jeden solchen Zelleninhalt in einen eigenen Absatz mit `margin:0` und eigener Zeilenhöhe (die der Zelle, sonst normal). Platzhalterzellen und Zellen mit Absätzen oder Blöcken bleiben unverändert. Gilt für Signatur, Banner und Disclaimer, die das Add-in einfügt.

**Zu tun:** nichts.

## v1.15.65 — 2026-12-08 — Nur-Text-Signatur nur mit Text im Entwurf, Hinweise nach Baustein-Quelle, Frist für die Betreff-Suche

- Nur-Text-Entwürfe: Die Kopfzeile des Add-ins schaltet den Rückfall des Gateways nur ab, wenn der Text-Block der Vorlage auch im Entwurf steht. Löscht der Anwender den eingesetzten Block, fügt das Gateway die Signatur beim Versand wie zuvor an.
- Texte, die zusagen, das Gateway füge die Signatur beim Versand an (Aufgabenbereich bei Nur-Text-Mails, Vorlagen-Editor bei zu großen Signaturen, Einrichtung bei Antworten ohne Anbindung), richten sich nach „Quelle der Bausteine“: Ist das Gateway für die Signatur nicht zuständig, sagen sie das.
- Die Suche nach der beantworteten Mail über Exchange lokal wartet höchstens 8 Sekunden; danach bleibt der Entwurf leer und das Gateway verfährt wie ohne Bezug.
- „Quelle der Bausteine“ nennt weitere Fälle, die bei „Gateway: nein“ offen bleiben: Nur-Text-Mails auf Outlook mobil, Antworten von Postfächern in der lokalen Exchange ohne Anbindung, private Mails auf Outlook mobil und die Wirkung von „Letztes Wort bei Antworten“.

**Zu tun:** nichts.

## v1.15.64 — 2026-12-08 — Verfassen-Add-in: zu große Signatur ohne eingebettete Bilder, passender Hinweis

- Passt der Block aus Signatur, Banner und Disclaimer nicht in Outlooks Grenze von 30.000 Zeichen, fügt das Add-in ihn jetzt ohne die eingebetteten Bilder ein (verlinkte Bilder bleiben), sofern er so passt; der Hinweis in Outlook sagt das. Das betrifft vor allem Clients ohne Inline-Anhänge.
- Passt er auch dann nicht, bleibt der Entwurf leer. Der Hinweis nennt dann, ob das Gateway die Signatur beim Versand anfügt; ist das Gateway nicht für die Signatur zuständig („Quelle der Bausteine“), steht dort, dass sie nicht eingefügt wurde.

**Zu tun:** nichts.

## v1.15.63 — 2026-12-08 — Verfassen-Add-in: Hybrid-Antworten ohne In-Reply-To, Signatur in Nur-Text-Entwürfen

- Antwortet ein Nutzer mit Postfach in der lokalen Exchange-Organisation und nennt der Outlook-Client die beantwortete Mail nicht (kein `inReplyTo`), sucht das Gateway sie jetzt über die Anbindung an Exchange lokal im Posteingang und in den Gesendeten Elementen: nach dem Betreff (ohne „AW:“/„Re:“) und, falls vorhanden, dem Absender aus den Empfängern des Entwurfs. Damit gilt auch dort die Antwort-Signatur, wenn die Kette schon eine Signatur trägt. Ohne Treffer oder ohne Anbindung bleibt der Entwurf leer, und das Gateway entscheidet beim Versand.

- Entwürfe im Nur-Text-Format bekommen den Signaturblock (samt Banner und Disclaimer, soweit das Add-in sie baut) jetzt als Text vom Add-in. Der Entwurf wird mit der Kopfzeile `X-Exo-Sig-Text` gekennzeichnet; das Gateway hängt den Block dann nicht noch einmal an und entfernt die Kopfzeile vor der Zustellung. Clients ohne Kopfzeilen-Schnittstelle (Outlook mobil) lassen den Entwurf unberührt, das Gateway signiert dort wie bisher beim Versand.

**Zu tun:** nichts.

## v1.15.62 — 2026-12-08 — Add-in-Verteilung: Hinweis auf Outlook-Neustart

- Beim Stand „Verteilung läuft“ steht nun, dass ein geöffnetes Outlook das Add-in oft erst nach einem Neustart zeigt (Microsoft: „Users might need to relaunch the relevant Office application“).

**Zu tun:** nichts.

## v1.15.61 — 2026-12-08 — Diagnose-Add-in „EXO Senden-Prüfung“ (auf Wunsch aktivierbar)

- Das Gateway kann ein eigenes Diagnose-Add-in „EXO Senden-Prüfung“ ausliefern. Es zeigt je Outlook-Client, ob sich der Nachrichtentext beim Senden noch ändern lässt — Grundlage dafür, ob eine Schlussprüfung vor dem Versand in den eingesetzten Clients möglich ist. Es reagiert auf das Senden-Ereignis, versucht den Nachrichtentext auf vier Wegen zu ändern (`setAsync`, `setSignatureAsync`, `prependAsync`, `setSelectedDataAsync`), liest ihn zurück und schreibt Ergebnis und Client-Kennung ins Protokoll („Senden-Prüfung“). Die Nachricht wird immer gesendet (Sendemodus „PromptUser“).
- Ausgeliefert wird es nur, wenn die Umgebungsvariable `EXO_PROBE_ONMESSAGESEND=1` gesetzt ist (in `.env`); sonst antworten alle Adressen mit 404. Es hat eigene Kennung, eigene Adressen und keinen Fassungsstand; das Verfassen-Manifest bleibt unverändert und enthält kein OnMessageSend.

**Zu tun:** nichts. Ohne die Variable ist das Add-in nicht erreichbar.

## v1.15.60 — 2026-12-08 — Zurück aus „Nur Add-in“: Verteilerliste wird gefüllt; Wartehinweis bei Least Privilege

- Beim Wechsel von „Nur Add-in“ in einen Gateway-Betrieb (SMTP Port 25, Graph-only, Graph++) füllt das Gateway die Verteilerliste für alle verarbeiteten Postfächer im Hintergrund. Die Seite nennt, dass Connector und Transportregeln im Schritt „Connector“ eingerichtet werden und die Regel neue Mitglieder erst nach bis zu etwa drei Stunden erfasst.
- Die Sperre beim Wechsel auf „Nur Add-in“ prüft zusätzlich zum Einrichtungsstand die zuletzt aus Exchange gelesene Signatur-Regel (innerhalb von 48 Stunden). Eine Änderung der Loop-Kennung setzt die Einrichtungsmarken zurück, obwohl Connector und Regeln in Exchange bleiben; die gelesene Regel schließt diese Lücke.
- Im Schritt „Outlook Add-in“ steht bei eingeschaltetem Least Privilege ein Hinweis: Neue Postfächer kommen in die Scope-Gruppe der Zugriffsfreigabe, und bis Exchange sie berücksichtigt, vergehen erfahrungsgemäß zwei bis gut drei Stunden.
- Im Modus-Schritt zeigt „Nur Add-in“ keinen Relay-Hinweis für andere Modi mehr; Sperren und Hinweise gelten beim Öffnen der Seite.

**Zu tun:** nichts.

## v1.15.59 — 2026-12-08 — „Nur Add-in“: Schutz beim Wechsel, Sperren im Modus-Schritt

- Der Wechsel auf „Nur Add-in“ wird abgelehnt, solange der Connector oder die Transportregeln des Gateways in Exchange stehen: Sie leiten Post an das Gateway, das in dieser Betriebsart keinen SMTP-Port bindet. Die Meldung nennt den Weg (Rückbau). Erst danach lässt sich die Betriebsart wechseln.
- Ein Wechsel in oder aus „Nur Add-in“ wirkt nach einem Neustart des Gateways (der Listener wird beim Start gebunden oder nicht). Nach dem Speichern erscheint dafür „Jetzt neu starten“.
- Im Modus-Schritt sind SMTP-Relay und EXO-Ausfallschutz bei „Nur Add-in“ gesperrt, mit Erklärsatz; die Sperren gelten schon beim Öffnen der Seite. „Nur Add-in“ steht als erste Karte.
- Datumsangaben zur Fassung der Add-ins (Verfassen, Knopf, Teams, Notfall-Teams) und das Datum in der Liste wartender Zertifikate erscheinen als TT.MM.JJJJ.

**Zu tun:** nichts.

## v1.15.58 — 2026-12-08 — Betriebsart „Nur Add-in“ im Assistenten; Bereitstellung an einem Ort

- Im Schritt „Modus & Funktionen“ gibt es die Betriebsart **Nur Add-in**: Das Outlook-Add-in setzt Signatur, Banner und Disclaimer beim Verfassen; es gibt keinen Rückweg, keinen Connector, keine Transportregeln, keine Verteilerliste. Das Gateway bindet weder Port 25 noch 587. S/MIME, SMTP-Relay und Notbetrieb sind in dieser Betriebsart nicht wählbar. Beim Speichern wird das Add-in mit eingeschaltet; das Häkchen „Outlook Add-in bereitstellen“ entfällt dort. Ein Wechsel der Betriebsart wirkt nach einem Neustart.
- Der Zustand „Gateway erreichbar“ (`/health`) erwartet in dieser Betriebsart keinen SMTP-Listener. Externe Erreichbarkeit und TLS-Zertifikat bleiben geprüft, denn das Add-in lädt von dort.
- Die Bereitstellung des Verfassen-Add-ins steht an einem Ort im Schritt „Outlook Add-in“ (Adresse, Erreichbarkeit, Fassung, Integrierte Apps, Stand prüfen). Der Stand wird beim Öffnen des Schritts einmal abgefragt; „Stand unbekannt“ erscheint nur, wenn die Abfrage scheitert.
- Zeitangaben in der Statuszeile des Add-in-Schritts, im Hinweis zum abgeschalteten Signatur-Weg und im Bericht über lokale Admin-Anmeldungen erscheinen in der eingestellten Anzeige-Zeitzone statt in UTC.

**Zu tun:** nichts.

## v1.15.57 — 2026-12-08 — Einrichtung: Add-in-Schritt vorn, Stand der Bereitstellung

- Der Schritt „Outlook Add-in“ steht jetzt direkt hinter der App-Registrierung (vorher am Ende). Microsoft verteilt ein Add-in bis zu 72 Stunden lang; diese Zeit läuft so parallel zur übrigen Einrichtung. Die Voraussetzungen (öffentlicher Name, Zertifikat, App mit den Einträgen für die stille Anmeldung) entstehen davor.
- Die Statuszeile des Schritts zeigt, wie weit die Bereitstellung ist: noch nicht im Admin Center, „Verteilung läuft seit …“ oder bereitgestellt. „Stand prüfen“ liest den Katalog „Integrierte Apps“ in Exchange; scheitert die Abfrage, steht dort „Stand unbekannt“. Der Schritt gilt als erledigt, sobald die aktuelle Fassung im Katalog steht.
- Kurzer Handweg im Schritt: Adresse des Manifests kopieren, Integrierte Apps öffnen, bei den Benutzern „Alle Nutzer“ wählen. Das empfehlen wir: Jedes später aktivierte Postfach ist dann sofort bedient. Wer das Add-in bewusst auf eine Gruppe begrenzt, muss neue Postfächer der Gruppe hinzufügen; für sie beginnt die Verteilung von vorn.
- Die Schrittliste der Einrichtung folgt der Betriebsart: In der Betriebsart „Add-in“ entfallen Key Vault, Connector, Transportregeln, S/MIME und IMAP.
- Neue Aufgabe „Verfassen-Add-in im Admin Center bereitstellen“ (Sammelpunkt oben rechts), solange das Add-in eingeschaltet, aber nicht im Katalog zu sehen ist; in der Betriebsart „Add-in“ auch, solange es nicht eingeschaltet ist.

**Zu tun:** Ist das Verfassen-Add-in eingeschaltet, aber noch nicht im Admin Center bereitgestellt, stelle es unter Einrichtung → Outlook Add-in bereit (Integrierte Apps, Benutzer: „Alle Nutzer“) und klicke danach auf „Stand prüfen“.

## v1.15.56 — 2026-12-08 — Quelle der Bausteine: Hinweise je Baustein, Rückfrage für alle

- Die Hinweise zu den Folgen eines abgeschalteten Gateways stehen jetzt beim jeweiligen Baustein (Signatur, Banner, Disclaimer). Der Pflicht-Disclaimer-Hinweis gehört zum Disclaimer.
- Die Signatur zieht sich nach einem Empfänger- oder Absenderwechsel nach, sofern der Outlook-Client die Ereignisse dazu kennt (Mailbox 1.11 bzw. 1.13; mobil ab App-Stand 4.2425.0 bzw. 4.2502.0). Auf anderen Clients bleibt sie, wie sie war.
- Die Rückfrage vor dem Speichern erscheint, sobald irgendein Baustein nicht mehr vom Gateway angefügt werden soll (vorher nur bei der Signatur). „Bestätigen“ ist als Hauptaktion hervorgehoben.

**Zu tun:** nichts.

## v1.15.55 — 2026-12-08 — Einstellungen → Signatur: „Quelle der Bausteine“

- Neue Karte oben auf der Seite Signatur: Für Signatur, Banner und Disclaimer wählst du getrennt, ob das **Add-in** sie beim Verfassen einsetzt und/oder das **Gateway** sie beim Versand anfügt. Eine Statuszeile zeigt, wer was baut. Die Vorgaben bleiben: Signatur von Add-in und Gateway, Banner und Disclaimer nur vom Gateway.
- Schaltest du „Das Gateway fügt die Signatur an“ ab, nennt die Karte die Fälle, in denen dann keine Signatur entsteht (Post, die nicht in Outlook geschrieben wird; Outlook-Versionen ohne automatisches Einfügen; nachträglich geänderter Absender oder Empfänger; Pflicht-Disclaimer). Gespeichert wird erst nach „Bestätigen“ im Hinweis auf der Seite.
- In der Betriebsart „Add-in“ sind alle Schalter festgelegt (alles vom Add-in) und nur zur Ansicht.
- Texte der Vorschau, die auf diese Einstellung verweisen, führen jetzt zu einem vorhandenen Abschnitt.

**Zu tun:** nichts.

## v1.15.54 — 2026-12-07 — Betriebsart „Add-in“: Signaturen nur aus dem Verfassen-Add-in, ohne Mailfluss durchs Gateway

- Neue Betriebsart `REINJECT_MODE=addin` (zunächst nur über die Konfigurationsdatei; die Auswahl im Assistenten folgt). Sie ist für Installationen gedacht, die nur Signaturen über das Verfassen-Add-in ausliefern und kein S/MIME einsetzen: Es gibt keinen Rückweg, keinen Connector, keine Transportregeln und keinen Port 25. Alle drei Bausteine (Signatur, Banner, Disclaimer) kommen in dieser Betriebsart vom Add-in, keiner vom Gateway.
- Ohne Mailfluss entfällt die Verteilerliste: Beim Speichern der Postfächer wird keine Gruppe befüllt, die Gesundheitsprüfung trägt keine Postfächer nach, und eine Wartezeit auf die Transportregel gibt es nicht — ein aktiviertes Postfach ist sofort bereit. Die Zugriffsfreigabe für Graph (Gruppe der App-Berechtigung bei eingeschränkten Rechten) bleibt unverändert.
- Die Abnahme führt Prüfungen, die nur für den Mailfluss gelten (Rückweg, Regeln, S/MIME, Direktversand, Notbetrieb, Exchange-Erkennung am Eingang), als „nicht zutreffend“ statt als Lücke. Erreichbarkeit von außen, TLS-Zertifikat und Anmeldung bleiben Pflicht: Outlook-Clients erreichen das Gateway ausschließlich über HTTPS.
- Der Connector wird in dieser Betriebsart nicht eingerichtet; der Aufruf wird abgewiesen.

**Zu tun:** nichts. Bestehende Installationen behalten ihren Rückweg-Modus.

## v1.15.53 — 2026-12-07 — Verfassen-Add-in: Banner und Disclaimer aus derselben Entscheidung wie beim Versand

- Steht `BAUSTEIN_BANNER_ADDIN` oder `BAUSTEIN_DISCLAIMER_ADDIN` auf `true`, setzt das Verfassen-Add-in Banner und Disclaimer zusammen mit der Signatur in den Entwurf — in derselben Reihenfolge und nach denselben Regeln wie das Gateway (Richtlinie, Kampagne, `#nosig`, Antworten in einer Kette). Die Vorgaben bleiben: nur die Signatur kommt vom Add-in.
- Hat das Add-in Banner oder Disclaimer schon gesetzt, hängt das Gateway sie nicht noch einmal an. Erkannt wird das am Kopf `X-Exo-Sig-Zusatz`, an der Markierung im Entwurf oder — wo ein Client beides verwirft — am Text.
- Die Größenprüfung für Outlooks Signaturbereich zählt Signatur, Banner und Disclaimer gemeinsam.

**Zu tun:** nichts.

## v1.15.52 — 2026-12-07 — Quelle von Signatur, Banner und Disclaimer einstellbar

- In der Konfigurationsdatei lässt sich je Baustein festlegen, ob ihn das Gateway beim Versand anhängt: `BAUSTEIN_SIG_GATEWAY`, `BAUSTEIN_BANNER_GATEWAY`, `BAUSTEIN_DISCLAIMER_GATEWAY`. Steht ein Baustein auf `false`, hängt das Gateway ihn nicht an; bei der Signatur ändert es dann auch die Signatur des Add-ins im Entwurf nicht mehr. Die Vorschau im Richtlinienergebnis nennt die Quelle des Bausteins.
- Das Verfassen-Add-in setzt in dieser Fassung nur die Signatur. `BAUSTEIN_BANNER_ADDIN` und `BAUSTEIN_DISCLAIMER_ADDIN` haben noch keine Wirkung — wer Banner oder Disclaimer beim Gateway auf `false` stellt, hat sie deshalb nirgends. Die Vorgaben entsprechen dem bisherigen Verhalten (Signatur: Add-in und Gateway; Banner und Disclaimer: nur Gateway).

**Zu tun:** nichts; die Gateway-Schalter für Banner und Disclaimer auf den Vorgaben lassen.

## v1.15.51 — 2026-12-06 — Statuszeilen: Zustände abgesetzt und einheitlich

- Zustände, die sich durch eine Aktion ändern, erscheinen jetzt in einer eigenen Statuszeile statt als grauer Hinweistext: abgesetzte Fläche, farbiger Randstreifen und Symbol je Zustand (in Ordnung, Warnung, Fehler, aus, lädt). Eine Änderung leuchtet kurz auf; Bildschirmleser melden sie. Die Farben stehen in Hell und Dunkel.
- Umgestellt sind: Teams-Katalog (Einrichtung und Notbetrieb), Ausnahme für Abwesenheitsnotizen und Kalender, Azure-DNS-Anwendung, OWA-Signatur-Abgleich, Berechtigungsbereich für EWS, Postfächer on-prem im Notbetrieb, Mail-Routing, Direktversand (Zustand und tägliche Probe, auch je externer Adresse), Postfachabgleich, DMARC-Auswertung, Lizenzstand und SMTP-Zertifikat. Details wie Zustellprobleme oder Abweichungslisten stehen unter der Statuszeile.
- Folgekarten zeigen den Zustand nicht mehr selbst, sondern nennen die Quelle mit Verweis darauf (Mail-Routing auf der Relay-Seite → Einstellungen → Mail-Routing).

**Zu tun:** nichts.

## v1.15.50 — 2026-12-06 — Einstellungen: Kästchen neben seiner Beschriftung

- Einstellungen, die mit einem einzelnen Kästchen geschaltet werden und deren Beschriftung davor steht, zeigen Kästchen und Beschriftung jetzt in einer Zeile: Kästchen links, Text daneben, ein Knopf der Zeile rechts daneben, der Erklärtext darunter. Bisher stand das Kästchen allein unter der Beschriftung und wirkte wie ein verlorenes Feld.

**Zu tun:** nichts.

## v1.15.49 — 2026-12-06 — Wegweiser zu Einstellungen berichtigt

- Mehrere Hinweise nannten Wege zu Einstellungen, die es unter diesem Namen nicht mehr gibt. Sie zeigen jetzt auf die richtige Stelle:
  - **Einrichtung → Update-Dienst:** Gateway-Updates aus der Oberfläche liegen unter *Einstellungen → Update & Backup → Gateway aktualisieren*, nicht unter „Erweitert“.
  - **Update & Backup:** Der Hinweis auf das EXO-PowerShell-Zertifikat führt nach *Einstellungen → Erweitert → EXO PowerShell Zertifikat*; der Hinweis bei nicht erkanntem Update-Dienst heißt *Einstellungen → Einrichtung → Update-Dienst*.
  - **Postfächer:** Das Outlook Add-in wird unter *Einstellungen → Einrichtung → Outlook Add-in* eingeschaltet; dort liegt auch *App-Paket herunterladen*.
  - **Erweitert → Diagnose & Support:** Die Registrierung beim Support-Hub liegt unter *Einstellungen → Anbindung & Lizenzen → Anbindung*.
  - **EXO-Ausfallschutz:** Fehlt die Außenadresse für das Teams-Paket, wird sie unter *Einstellungen → Einrichtung → Outlook Add-in* als Basis-URL eingetragen.

**Zu tun:** nichts.

## v1.15.48 — 2026-12-06 — DKIM: neuer Schlüssel gilt erst, wenn er im DNS steht

- **Einstellungen → Mail-Routing → Selbst zustellen → DKIM-Schlüssel:** *Neuer Schlüssel* stellt nicht mehr sofort um. Der neue Schlüssel bekommt einen neuen Selektor und liegt zunächst nur bereit; signiert wird weiter mit dem bisherigen. Die Tabelle zeigt den neuen Eintrag. Setze ihn zusätzlich als TXT ins DNS und lass den bisherigen stehen. Sobald der neue Eintrag im öffentlichen DNS zu finden ist und zum Schlüssel passt, stellt das Gateway von selbst um (stündliche Prüfung). Mit *Jetzt umstellen* geht es sofort, aber auch nur nach erfolgreicher Prüfung. *Verwerfen* löscht den bereitliegenden Schlüssel.
- Bisher galt der neue Schlüssel ab dem Klick. Bis zur Veröffentlichung bestand die DKIM-Prüfung beim Empfänger nicht, und bei einer DMARC-Richtlinie `quarantine` oder `reject` ohne passendes SPF konnte Post im Spam landen oder abgewiesen werden. Jetzt besteht die Prüfung während des ganzen Wechsels.
- Nach dem Umstellen nennt die Tabelle den bisherigen Eintrag und das Datum, ab dem du ihn löschen kannst (sieben Tage später). Post, die vorher signiert wurde, kann verzögert ankommen und wird dann noch gegen ihn geprüft.
- Fehlt die Schlüsseldatei (etwa nach einer Wiederherstellung ohne Schlüssel), gilt der neue Schlüssel wie bisher sofort unter dem bisherigen Selektor. Signiert wird in diesem Fall ohnehin nicht; ersetze den Wert des vorhandenen DNS-Eintrags.

**Zu tun:** nichts.

## v1.15.45 — 2026-12-06 — Azure DNS: Meldung bei gleichnamiger fremder App

- **Azure DNS einrichten:** Die Meldung bei einer gleichnamigen App, die nicht zu diesem Gateway gehört, spricht jetzt allgemein von einer zweiten Installation mit demselben Namen. Das kann auch ein anderes Produkt sein, das seine DNS-App nach demselben Muster benennt. Am Verhalten ändert sich nichts.

**Zu tun:** nichts.

## v1.15.44 — 2026-12-06 — Azure DNS: App heißt wie die übrigen Apps des Gateways

- **Azure DNS einrichten:** Die App-Registrierung in Microsoft Entra heißt jetzt *<Gateway-Name> - AzureDNS* (etwa „EXO Signature Gateway - AzureDNS“), wie die übrigen Objekte des Gateways, statt nach dem Rechnernamen. Den Gateway-Namen legst du unter *Einstellungen* fest.
- Änderst du den Gateway-Namen später, gibt *Azure DNS einrichten* der bisherigen App den neuen Namen. Die App wird über ihre gespeicherte ID erkannt, nicht über den Namen, so bleibt keine verwaiste App zurück.
- Gibt es in Entra schon eine gleichnamige App, die nicht zu diesem Gateway gehört, etwa die eines zweiten Gateways mit demselben Namen, bricht die Einrichtung mit einer Meldung ab, statt sie zu übernehmen. Sonst verlöre jenes Gateway seinen Zugang zu Azure DNS. Gib in diesem Fall jedem Gateway einen eigenen Namen.

**Zu tun:** nichts. Eine bereits eingerichtete App behält ihren Namen, bis du *Azure DNS einrichten* erneut ausführst.

## v1.15.43 — 2026-12-05 — Azure DNS per Knopf einrichten

- **Einrichtung → TLS-Zertifikat → 3 · Let's Encrypt über DNS-01 → DNS-Provider „Azure DNS“:** Neuer Knopf *Azure DNS einrichten*. Du meldest dich einmal bei Microsoft an, fügst die Adresse aus dem Anmeldefenster ein und wählst die Zone (vorgewählt ist die, in der der Name des Zertifikats liegt). Das Gateway legt eine eigene App-Registrierung `gateway-dns (Hostname)` an, die sich mit einem Zertifikat statt eines Geheimnisses anmeldet, gibt ihr die Rolle *DNS Zone Contributor* nur auf dieser Zone, trägt die Felder ein und testet die Verbindung. Den privaten Schlüssel erzeugt das Gateway selbst; er erscheint nirgends in der Oberfläche, statt eines Eingabefelds steht dort, bis wann das Zertifikat der App gilt.
- Dafür brauchst du in Microsoft Entra die Rolle *Anwendungsentwickler* oder *Cloudanwendungsadministrator* und auf der Zone *Besitzer* oder *Administrator für Benutzerzugriff*. Fehlt eine, nennt die Meldung sie; die Antwort von Azure steht aufklappbar darunter.
- Das Zertifikat der App gilt ein Jahr. Der Tageslauf erneuert es 30 Tage vor Ablauf selbst und entfernt das alte am Folgetag. Schlägt das fehl, zeigt die Statuszeile des TLS-Zertifikats es gelb an; ist das Zertifikat der App abgelaufen, gilt die Erneuerung des TLS-Zertifikats nicht mehr als automatisch, bis du *Azure DNS erneut einrichten* klickst.
- Die Anmeldeart `zertifikat` ist jetzt wählbar. Das Feld *Client-Geheimnis* erscheint nur noch bei der Anmeldeart `app`.
- Die Einrichtung läuft im Hintergrund weiter; die Seite fragt den Stand ab. Ein abgebrochener Seitenaufruf (etwa auf dem Telefon) bricht sie nicht ab.

**Zu tun:** nichts. Eine von Hand eingerichtete Anmeldung (`app` oder `managed`) gilt unverändert weiter.

## v1.15.42 — 2026-12-05 — DKIM: Schlüssel wechseln ohne Lücke

- **Einstellungen → Mail-Routing → Selbst zustellen → DKIM-Schlüssel:** Neuer Knopf *Neuer Schlüssel* je Domäne. Er legt einen neuen Schlüssel unter einem neuen Selektor an und stellt die Signatur sofort darauf um. Bisher ging das nur über *Entfernen* und erneutes *Erzeugen* — dazwischen ging Post dieser Domäne unsigniert hinaus. Den neuen DNS-Eintrag zeigt die Tabelle; bis er veröffentlicht ist, besteht die DKIM-Prüfung beim Empfänger nicht. Fehlt die Schlüsseldatei (etwa nach einer Wiederherstellung ohne Schlüssel), legt der Knopf den neuen Schlüssel unter dem bisherigen Selektor an; dann den Wert des vorhandenen DNS-Eintrags ersetzen.

**Zu tun:** nichts.

## v1.15.41 — 2026-12-05 — Protokollansicht wieder dunkel

- **Protokolle und Konsolenausgaben** (Protokollseite, PowerShell-Ausgabe beim Einrichten des Connectors) hatten seit v1.15.38 keinen dunklen Hintergrund; im hellen Modus stand hellgraue Schrift auf Weiss. Ursache war eine überzählige Klammer im Stylesheet, durch die der Browser die Regel für diese Kästen verwarf.

**Zu tun:** nichts.

## v1.15.40 — 2026-12-05 — Mail-Routing: einzelne Domäne über Exchange Online

- **Einstellungen → Mail-Routing:** Eine Regel für eine Empfängerdomäne kann jetzt ausdrücklich *Exchange Online* als Ziel haben. Sie geht der Regel für externe Empfänger vor: Stellt das Gateway externe Post selbst zu (`direkt`), schickst du so einzelne Partnerdomänen trotzdem über Exchange Online. Ohne Regel für eine Domäne gilt wie bisher die Regel für externe Empfänger; *Entfernen* löscht die Regel.

**Zu tun:** nichts.

## v1.15.39 — 2026-12-05 — Feldbreiten einheitlich, Protokoll auf dem Telefon

- **Einstellungen:** Auswahlfelder sind wie Textfelder höchstens 560 px breit; Knöpfe direkt in einer Einstellungszeile behalten ihre eigene Breite.
- **Protokolle:** Auf schmalen Bildschirmen (bis 600 px) brechen lange Protokollzeilen um, statt seitlich zu rollen.

**Zu tun:** nichts.

## v1.15.38 — 2026-12-05 — Einstellungen: Beschriftung über dem Feld

- **Einstellungszeilen:** Die Beschriftung steht jetzt über dem Eingabefeld, auf jeder Bildschirmbreite. Erklärtexte nutzen die ganze Breite der Karte statt neben einer festen Beschriftungsspalte umzubrechen; „mehr“ steht links unter seinem Text.
- **Speichern-Knöpfe** haben auf allen Seiten dieselbe Größe, auch in der mitlaufenden Leiste am unteren Rand.
- **S/MIME → Schlüsselablage:** Die Passwortfelder tragen eine sichtbare Beschriftung.
- Der Dialog zu den Bedingungen der Zertifizierungsstelle spricht dich mit „du“ an.

**Zu tun:** nichts.

## v1.15.37 — 2026-12-05 — Azure DNS: Anmeldung mit Zertifikat vorbereitet

- **Azure DNS (Let's Encrypt über DNS-01):** Die Anmeldung an Azure DNS kann neben einem Client-Geheimnis auch ein Zertifikat der App verwenden. Unter *Einrichtung → TLS* wählst du weiter `app` (App-Registrierung mit Geheimnis) oder `managed` (verwaltete Identität einer Azure-VM); bestehende Einstellungen gelten unverändert.

**Zu tun:** nichts.

## v1.15.35 — 2026-12-05 — Beispielwerte in Notbetrieb, S/MIME-Regeln und Selbsttest

- **Beispielwerte:** Der LDAP-Server im Notbetrieb, die Domänenregel unter *Einstellungen → S/MIME* und die Beispielmail im Selbsttest nennen reservierte Beispieladressen (`contoso.local`, `example.com`).

**Zu tun:** nichts.

## v1.15.34 — 2026-12-05 — SMTP-Relay: Beispielnetze in Hinweisen

- **SMTP-Relay:** Die Hinweise und Fehlermeldungen für Netz und Spanne nennen reservierte Beispieladressen (`192.0.2.0/24`, `198.51.100.10-198.51.100.20`), passend zum Eingabefeld.

**Zu tun:** nichts.

## v1.15.33 — 2026-12-05 — Beispielwerte und Hinweistexte; „Was ist neu?“ kürzer

- **Beispielwerte** in Eingabefeldern und Meldungen nutzen reservierte Beispieladressen: Geräte und Netze unter *SMTP-Relay*, Proxy unter *Diagnose*, Adresse für Zertifikatsmails unter *Einstellungen → S/MIME*, LDAP-Basis unter *Einstellungen*. Der Selbsttest unter *Erweitert* zeigt eine Beispielsignatur von Max Mustermann.
- **„Was ist neu?“** ist kürzer: Die Fassungen 1.0 bis 1.9 stehen je Hauptversion in einem zusammenfassenden Abschnitt.

**Zu tun:** nichts.

## v1.15.32 — 2026-12-05 — Reiterleiste: Pfeile zum Weiterrollen

- Die Reiterleiste der Einstellungen und der Signaturen zeigt an ihren Enden Pfeile **‹ ›**, sobald nicht alle Reiter in die Zeile passen – nur in der Richtung, in die es weitergeht. Ein Klick rollt die Leiste ein Stück weiter. Bisher ließ sie sich nur wischen oder mit dem Mausrad rollen; am Desktop war der Rand nur am Verlauf zu erkennen.
- Die Leiste wackelt beim Wischen nicht mehr senkrecht.

**Zu tun:** nichts.

## v1.15.31 — 2026-12-05 — S/MIME: fehlende Zertifikatsketten schon beim Start nachladen

- Fehlt einem S/MIME-Zertifikat die Kette (Zwischenzertifikate), lädt das Gateway sie jetzt **beim Start** und danach alle sechs Stunden über die im Zertifikat angegebene Adresse nach. Bisher geschah das nur im Tageslauf um 08:00; nach einem Neustart signierte ein solches Zertifikat bis dahin ohne Kette, und der Empfänger konnte die Signatur nicht bis zur Wurzel prüfen. Ein gescheiterter Abruf wird wie bisher höchstens alle sieben Tage wiederholt.

**Zu tun:** nichts.

## v1.15.30 — 2026-12-05 — Knöpfe einheitlich: Schrift, Löschen in Rot, Dateiauswahl

- **Schrift:** Knöpfe, Eingabefelder und Auswahllisten nutzen die Schrift der Oberfläche. Bisher setzte der Browser dort eine eigene (Arial), sodass ein Knopf neben einem gleich gestalteten Link anders aussah.
- **Löschen, Entfernen, Widerrufen** sind überall rot, auch in Tabellenzeilen (Geräte, Identitäten, Weiterleitungsziele, DKIM, Zertifikate, Portal-Nachrichten, Kampagnen, Wächter, Lizenz) und beim ACME-Kontoschlüssel unter *Diagnose*.
- **Dateiauswahl:** Der Knopf „Datei auswählen“ sieht aus wie die übrigen kleinen grauen Knöpfe, hell wie dunkel.

**Zu tun:** nichts.

## v1.15.29 — 2026-12-04 — Knöpfe mit Serveraufruf zeigen, dass sie arbeiten

- **Knöpfe, die etwas beim Server auslösen oder abfragen** (Verbindung prüfen, Hub, Lizenz, Zertifikate, Key Vault, Weiterleitung, Notbetrieb, Sicherung, Diagnose u. a.), sind während des Abrufs gesperrt und zeigen den drehenden Pfeil. Bisher blieben viele davon bis zur Antwort unverändert bedienbar; ein zweiter Klick löste die Aktion ein weiteres Mal aus. Reiter, Blättern und Abläufe mit eigener Anzeige am Ort bleiben wie bisher.

**Zu tun:** nichts.

## v1.15.28 — 2026-12-04 — Speichern-Knöpfe zeigen, dass gespeichert wird

- **Speichern-Knöpfe** sind während des Speicherns gesperrt und zeigen den drehenden Pfeil – auch wenn das Speichern über die Leiste am unteren Rand ausgelöst wird. Bisher blieb der Knopf bis zur Antwort unverändert bedienbar; ein zweiter Klick schickte dieselben Einstellungen ein weiteres Mal.

**Zu tun:** nichts.

## v1.15.27 — 2026-12-04 — Beispielwerte in Eingabefeldern

- **Beispielwerte** in Eingabefeldern und Hinweisen (Mail-Adressen, Domänen, IP-Adressen) nutzen reservierte Domänen und Netze (`example.com`, `192.0.2.x`).

**Zu tun:** nichts.

## v1.15.26 — 2026-12-04 — Gekürzte Hinweise ohne Strich, Beispielwerte, Rechtstexte

- **Gekürzte Hinweistexte:** Steht in der verborgenen dritten Zeile eines auf zwei Zeilen gekürzten Hinweises ein Code-Ausdruck, ragte dessen Innenabstand als Strich unter die zweite Zeile. Zugeklappt hat er jetzt keinen Innenabstand mehr.
- **Beispielwerte in Eingabefeldern** (u. a. EWS-Adresse, Domänencontroller, Testadresse, Hosts-Einträge) nutzen eine reservierte Domäne.
- **DMARC-Auswertung:** Der Vorschau-Hinweis sagt, dass sich Befunde und Empfehlungen mit den nächsten Fassungen noch ändern können.
- **Rechtstexte:** In der Datenschutzerklärung nennt die Schlusszeile jetzt dieselbe Fassung wie der Kopf (1.6 vom 2. Dezember 2026). Inhaltlich ändert sich nichts; eine Zustimmung ist nicht nötig.

**Zu tun:** nichts.

## v1.15.25 — 2026-12-04 — S/MIME: „Signaturen eingehender Mails entfernen“ gilt auch für verschlüsselte Post

Ist unter *S/MIME → Signieren* der Schalter „S/MIME-Signaturen eingehender Mails entfernen“ ausgeschaltet, bleibt die Signatur jetzt auch in eingehend **verschlüsselter** Post stehen. Das Gateway entschlüsselt die Mail, lässt die innere Signatur unverändert, und Outlook prüft und zeigt sie selbst an. Bisher galt der Schalter nur für signierte, unverschlüsselte Post. Nach dem Entschlüsseln wurde die Signatur immer entfernt.

Ist der Schalter an (Vorgabe), ändert sich nichts.

**Zu tun:** nichts.

## v1.15.24 — 2026-12-04 — Einrichtung: klare Anzeige nach gelöschter App, Sprung zum Ergebnis

- **Schritt 5 (Entra App-Registrierung)** zeigt rot „App fehlt im Tenant“ samt nächstem Schritt („Erneut anmelden“), sobald Entra die App des Gateways als gelöscht ablehnt. Bisher stand dort weiter grün „wurde erstellt“.
- **Anwendungsberechtigungen:** Statt „Ohne eingerichtete App-Zugangsdaten nicht prüfbar“ steht der tatsächliche Grund. Das ist entweder die gelöschte App oder die Verteilung eines neuen Zertifikats durch Entra (bis etwa 15 Minuten), nach der du „Erneut prüfen“ klickst.
- **Zustimmungsseite von Microsoft:** Die Rechte-Erklärung sagt jetzt, dass der Haken „Im Namen Ihrer Organisation zustimmen“ für die Einrichtung nicht nötig ist.
- **Nach der Anmeldung** landet die Seite bei Schritt 5, mit dem Kopf der Karte direkt unter der Navigation. Bisher blieb die alte Scrollhöhe stehen und zeigte auf eine andere Stelle, weil sich der Inhalt darüber geändert hatte. Dasselbe gilt für den Schalter der Teams-App, die Auto-Antwort-Ausnahme und die Aktualisierung im Teams-Katalog.

**Zu tun:** nichts.

## v1.15.23 — 2026-12-04 — Rechte der Schlüsselsicherung beim Start gehärtet

Nach dem Umzug eines S/MIME-Schlüssels in den Azure Key Vault bleibt eine lokale Sicherung `key.pem.bak` liegen. Die Härtung der Dateirechte beim Start erfasst jetzt auch diese Dateien und setzt sie auf 600, falls sie weiter offen waren (z. B. 644).

**Zu tun:** nichts. Die Rechte werden beim nächsten Start nach dem Update korrigiert.

## v1.15.22 — 2026-12-04 — DNS-01: Hinweis zur Tenant-ID allgemeiner gefasst

Der Hinweis am Feld „Tenant-ID“ von Azure DNS lautet jetzt: Tenant der Azure-Subscription mit der DNS-Zone; kann ein anderer sein als der Microsoft-365-Tenant, an den die Post geht. DNS-Provider-Katalog 1.0.8.

**Zu tun:** nichts.

## v1.15.21 — 2026-12-04 — Einrichtung: Ausweg, wenn App-Registrierungen im Tenant fehlen

Wurde die App-Registrierung des Gateways im Tenant gelöscht, meldete die Einrichtung „Keine Graph-Zugangsdaten konfiguriert“, obwohl alles konfiguriert war. Fehlte zusätzlich die Anmelde-App (Bootstrap-App), gab es keinen Weg zurück: „Erneut anmelden“ scheiterte bei Microsoft mit `AADSTS700016`, und nach abgeschlossener Einrichtung ließ sich keine neue Client-ID der Anmelde-App eintragen.

Jetzt gilt:
- Lehnt Entra die App des Gateways als „im Tenant nicht vorhanden“ ab, nennt die Prüfung in Schritt 4 das und den Ausweg: „Erneut anmelden“ legt die App-Registrierung neu an und hinterlegt ein frisches Zertifikat.
- Unter *Einrichtung → Schritt 4* steht auch nach abgeschlossener Einrichtung „Anmelde-App fehlt im Tenant oder soll ersetzt werden“: Anleitung zum Anlegen und Feld für die neue Client-ID.

**Zu tun:** nichts.

## v1.15.20 — 2026-12-04 — DNS-01: Hinweis zur Tenant-ID bei Azure DNS

Beim Provider **Azure DNS** erklärt das Feld „Tenant-ID“ jetzt, was gemeint ist: der Tenant der Azure-Subscription, in der die DNS-Zone liegt. Das kann ein anderer sein als der Microsoft-365-Tenant des Gateways. Die Anleitung „Azure DNS vorbereiten“ liegt jetzt unter `docs/azure-dns.md` und beschreibt zusätzlich die Tenant-ID, die Einstellung „Warten auf DNS (s)“, die Reihenfolge „DNS-Provider testen“ vor dem Ausstellen und den Zertifikatsnamen bei mehreren Tenants. Der Link unter *Einrichtung → TLS-Zertifikat* zeigt auf den neuen Ort. DNS-Provider-Katalog 1.0.7.

**Zu tun:** nichts.

## v1.15.19 — 2026-12-04 — Rechte-Härtung beim Start auf eigene Dateien beschränkt

Beim Start setzt das Gateway die Rechte schutzbedürftiger Dateien im Datenverzeichnis auf 600. Die Liste der erfassten Dateinamen enthält jetzt nur noch Dateien, die das Gateway selbst anlegt (Schlüssel, Zertifikate, Einstellungen, Datenbanken, ACME-Bestellungen).

**Zu tun:** nichts.

## v1.15.18 — 2026-12-04 — Standardvorlage einheitlich

Die Standardvorlage im Image (`/app/templates`) ist jetzt identisch mit der Standardvorlage, die beim ersten Start in den Vorlagenordner gelegt wird. Beide Installationswege liefern damit dieselbe Vorlage.

**Zu tun:** nichts. Eine Standardvorlage, die bereits in deinem Vorlagenordner liegt, bleibt unverändert.

## v1.15.17 — 2026-12-03 — DNS-01: Azure DNS erprobt, Anleitung zum Vorbereiten

Let's Encrypt über DNS-01 mit **Azure DNS** ist gegen einen echten Azure-Tenant
erprobt (Anmeldung über eine App-Registrierung mit Rolle nur auf die Zone) und
in der Auswahl nicht mehr als „vorbereitet“ gekennzeichnet. Die Anmeldung über
eine verwaltete Identität bleibt ungeprüft. Neben dem Provider steht unter
*Einrichtung → TLS-Zertifikat → Let's Encrypt über DNS-01* ein Link auf die
Anleitung „Azure DNS vorbereiten“ (`app/dns_provider/AZURE-DNS.md`).

**Zu tun:** nichts.

---

## v1.15.16 — 2026-12-03 — S/MIME-Signaturen enthalten die Zwischenzertifikate

Signierte Mails trugen nur das eigene Zertifikat, nicht die Zwischenzertifikate
der ausstellenden Zertifizierungsstelle. Beim Import (PFX) und bei der
Ausstellung (Hub, DigiCert, CASTLE) wurden sie verworfen. Outlook konnte die
Kette dann nicht selbst bilden und zeigte die Signatur bei vielen Empfängern
zunächst als ungültig, bis jemand das Zertifikat einmal öffnete.

Jetzt speichert das Gateway die Zwischenzertifikate mit und schickt sie bei
jeder Signatur mit, auch beim Signieren über Azure Key Vault. Für vorhandene
Zertifikate lädt der tägliche Lauf die fehlenden Zwischenzertifikate über die
im Zertifikat angegebene Adresse der Zertifizierungsstelle nach.

**Zu tun:** nichts.

---

## v1.15.15 — 2026-12-03 — Protokollseite: eindeutige Kopieren-Knöpfe

Die beiden Knöpfe „Kopieren“ der Protokollseite heißen jetzt *Treffer kopieren*
(Suchergebnisse) und *Protokoll kopieren* (Live-Protokoll).

**Zu tun:** nichts.

---

## v1.15.13 — 2026-12-03 — S/MIME: Sperrgrund für EC präzisiert

Der Hinweis an den gesperrten EC-Schlüsseln (*Einstellungen → S/MIME →
Zertifikat bestellen → Schlüssel für neue Zertifikate*) nennt jetzt den
tatsächlichen Grund: Das Verhalten von Outlook mit EC-Zertifikaten ist noch
nicht geprüft, und einige Zertifizierungsstellen geben EC nur zum Signieren aus.

**Zu tun:** nichts.

---

## v1.15.12 — 2026-12-03 — S/MIME: neue Zertifikate mit RSA 3072

- **Stärkerer Schlüssel.** Zertifikate über den Betreiber-Hub (Certum,
  SwissSign, Sectigo, DigiCert, SSL.com) und über DigiCert direkt bekommen
  jetzt einen RSA-Schlüssel mit 3072 statt 2048 Bit. Alle diese
  Zertifizierungsstellen nehmen RSA 3072 an.
- **Wählbar** unter *Einstellungen → S/MIME → Zertifikat bestellen →
  Schlüssel für neue Zertifikate*: RSA 3072 (Vorgabe) oder RSA 2048. EC-Schlüssel
  sind dort sichtbar, aber gesperrt: Wie Outlook EC-Zertifikate behandelt, ist
  noch nicht geprüft (Microsoft rät allgemein von EC-Zertifikaten ab, erlaubt
  sie aber), und einige Zertifizierungsstellen geben EC nur zum Signieren aus.
- Über die CASTLE Platform bestellte Zertifikate behalten ihren bisherigen
  Schlüssel (EC P-256).
- Die Zertifikatsdetails nennen den Schlüssel einheitlich („RSA 3072 Bit“,
  „EC P-256“).

**Zu tun:** nichts. Vorhandene Zertifikate bleiben unverändert; der neue
Schlüssel gilt ab der nächsten Bestellung oder Erneuerung.

---

## v1.15.11 — 2026-12-03 — Jedes Eingabefeld hat eine Beschriftung

Bildschirmleser lesen jedes Eingabefeld der Oberfläche mit seinem Namen vor,
und ein Klick auf die Beschriftung setzt den Cursor ins Feld. Bei einem Teil der
Felder fehlte diese Verknüpfung bisher. Auf der Erststart-Seite standen
„Kennwort der Weboberfläche“ und „Hostname“ in drei Formularen ohne eindeutige
Zuordnung. Jetzt hat jedes Feld eine verknüpfte Beschriftung oder einen
zugänglichen Namen, auch die Auswahlfelder, die erst beim Laden entstehen
(Rollen, Regeln, Notbetrieb-Ziele).

**Zu tun:** nichts.

---

## v1.15.10 — 2026-12-03 — Rückmeldungen: Neustart, DNS-Provider, Update-Seite

- **„Jetzt neu starten“** meldet am Ort „Gateway startet neu …“, wartet, bis der
  Dienst wieder antwortet, und lädt die Seite dann neu. Bisher stand in der
  TLS-Karte danach gar nichts, und die Seite lud nach fester Zeit, auch wenn
  der Dienst noch nicht zurück war. Gilt für alle fünf Neustart-Knöpfe.
- **DNS-Provider speichern:** „noch nicht gespeichert“ blieb nach dem Speichern
  stehen, weil das Leeren des Geheimnisfelds als neue Änderung galt.
- **Update & Backup:**
  - Der Kanalwechsel meldet bleibend „Kanal … eingestellt“.
  - Der Dialog „Neuerungen in …“ und der Dialog nach dem Update schließen
    mit Escape.
  - Während des Updates steht der Kanalname wie in der Auswahl
    („Entwicklung (experimentell)“ statt „main“).
- **Reiterleiste der Einstellungen:** Muss sie zum aktiven Reiter rollen,
  beginnt sie an einem ganzen Reiter statt mitten im Wort.

**Zu tun:** nichts.

---

## v1.15.9 — 2026-12-03 — Erststart, Anmeldung und Postfächer: klarere Hinweise

- **Erststart, Weg DNS-01:** Der Hinweis nennt jetzt die unterstützten
  DNS-Provider. Nach dem Start stellst du unter *Einrichtung → TLS-Zertifikat →
  Let's Encrypt über DNS-01* auf den Provider um, dann erneuert das Gateway
  selbst. Die Zugangsdaten des Providers fragt die Erststart-Seite bewusst nicht
  ab: Sie läuft über unverschlüsseltes HTTP.
- **Erstanmeldung:** Solange keine Entra-Admins eingerichtet sind, steht das
  Kennwortfeld offen da („Anmeldung mit dem Kennwort der Weboberfläche“) statt
  zugeklappt unter „Notfall-Zugang“.
- **Nach dem Kennwortwechsel** im Assistenten sagt die Anmeldeseite „Kennwort
  geändert. Bitte mit dem neuen Kennwort anmelden.“ statt kommentarlos
  abzumelden.
- **Assistent, Schritt 4:** „Anmelde-App (Bootstrap-App) eingebunden“ statt
  „… wurde erstellt“ — die Anmelde-App legst du selbst an.
- **Postfächer:** Der Zähler heißt „Postfächer mit Signatur oder S/MIME“ und
  nennt daneben, wie viele nur „Aktiviert“ sind (zählen nicht zur Lizenz).
  Setzt du bei einem schon verarbeiteten Postfach nur „Signatur“, meldet das
  Speichern „gilt ab sofort“ statt des Hinweises auf bis zu drei Stunden
  Wartezeit — der gilt nur für neu aktivierte Postfächer.

**Zu tun:** nichts.

---

## v1.15.8 — 2026-12-03 — TLS-Karte zeigt, ob automatisch erneuert wird

Die Karte *TLS-Zertifikat* versprach „Die Erneuerung erfolgt automatisch“,
auch wenn das Zertifikat über DNS-01 von Hand, per Import oder bei
ausgeschaltetem „Automatisch erneuern“ gar nicht selbst erneuert wird. Jetzt
entscheidet dieselbe Prüfung wie beim täglichen Erneuerungslauf:

- **automatisch:** „gültig bis …, wird N Tage vor Ablauf automatisch erneuert“.
- **nicht automatisch:** gelber Hinweis mit Grund (DNS-01 von Hand, importiertes
  Zertifikat, Schalter aus, Zertifikat nicht über HTTP-01 ausgestellt oder ohne
  alle eingetragenen Namen) und was zu tun ist, mit Datum („DNS-Provider
  eintragen oder bis … von Hand erneuern“).
- **letzter Versuch fehlgeschlagen:** gelb mit der Fehlermeldung, etwa bei einem
  ungültigen Schlüssel des DNS-Providers. Das Gateway versucht es täglich erneut.

**Zu tun:** nichts. Steht bei dir jetzt der gelbe Hinweis, folge ihm.

---

## v1.15.7 — 2026-12-03 — Protokollseite: verständliche Schalter, feste Leiste, Neuverbinden

- **Schalter mit deutschen Namen:** *Mitlaufen*, *DEBUG zeigen*, *Live* /
  *Live angehalten* statt autoscroll/verbose/logging; die beiden Leeren-Knöpfe
  heißen *Suche leeren* und *Anzeige leeren*.
- **Feste Bildlaufleiste am Protokollkasten.** Lange Zeilen brechen nicht um;
  Chrome und Edge unter Windows 11 blendeten die Leiste aber aus, bis man
  darüberfuhr. Jetzt steht sie fest.
- **Nach einem Neustart des Gateways** stand im Live-Protokoll endlos
  „Verbinde…“, weil die Verbindungskennung des alten Dienstes nicht mehr galt.
  Jetzt lädt die Seite selbst neu, sobald das Gateway wieder antwortet.
- **Der Kasten bleibt im Fenster**, wenn Suchergebnisse aufgehen.
- Suchfeld, Live-Filter und Zeitraum sind über ihre Beschriftung erreichbar
  (Bildschirmleser).

**Zu tun:** nichts.

---

## v1.15.6 — 2026-12-03 — Testmail mit Inhalt, Grund für fehlende Signatur

- **Testmail kam ohne Inhalt an.** Die Testmail aus dem Assistenten und unter
  *Erweitert* ging mit bloßen LF-Zeilenenden ans Gateway. An einen internen
  Empfänger reichte das Gateway sie unverändert durch, und Exchange stellte sie
  mit leerem Inhalt zu. Die Testmail trägt jetzt CRLF. Zusätzlich bringt das
  Gateway jede Mail vor der Rückgabe an Exchange auf CRLF, auch unverändert
  durchgereichte (etwa von Geräten, die bloße LF schicken).
- **Grund für fehlende Signatur im Protokoll.** Bleibt eine Mail unsigniert,
  weil alle Empfänger intern sind oder der Absender nicht aktiviert ist, steht
  das jetzt im Protokoll (`Keine Signatur: …`) samt der Einstellung, die es
  ändert. Bisher erschien dort nur „re-inject OK“.
- **Testmail-Ergebnis nennt die Signatur.** Nach dem Senden steht da, welche
  Signatur beim Empfänger zu erwarten ist, oder warum keine: Rein interne Post
  bleibt ab Werk unsigniert (*Einstellungen → Signatur → „Rein interne Mails auch
  signieren“*). Zum Prüfen einen externen Empfänger nehmen.
- **`X-Sig-Applied` heißt „verarbeitet“, nicht „signiert“.** Die Kopfzeile trägt
  jede Mail, die das Gateway zurückgibt, auch unverändert durchgereichte;
  sonst schickte die Transportregel sie erneut ans Gateway. Assistent und
  Einstellung sagen das jetzt.
- **Assistent, Schritt 6:** Die Transportregel erfasst die Post der aktivierten
  Postfächer (Mitglieder der Verteilergruppe), nicht „alle ausgehenden Mails“.
  Die Gruppe steht jetzt unter *Angelegte Objekte anzeigen*. Verweise auf andere
  Schritte nennen die richtige Nummer samt Titel („Erst Schritt 4 (Entra-Login)
  abschließen“ statt „Schritt 3“).
- **Anwendungsrechte nur für gewählte Funktionen.** `MailboxSettings.ReadWrite`
  beantragt der Assistent nur noch mit zentraler Abwesenheit oder in den
  Graph-Modi (Abwesenheitsantwort bei Ablage im Posteingang). `Calendars.Read`
  folgt zentraler Abwesenheit bzw. Notbetrieb, `IMAP.AccessAsApp` dem Modus
  Graph++. Schaltest du eine dieser Funktionen später ein, meldet die
  Rechteprüfung das fehlende Recht, und *Fehlende Berechtigungen erteilen*
  ergänzt es. Schon erteilte Rechte bleiben; die Prüfung zeigt sie als „erteilt,
  nicht benötigt — in Entra widerrufbar“.
- **Anleitung zur Anmelde-App:** nennt die heutigen Bezeichnungen im Entra
  Admin Center (*Nur ein Mandant*, *Öffentlicher Client/nativ (mobil und
  Desktop)*, *Authentication (Preview) → Einstellungen*) neben den älteren.
- **Graue Knöpfe:** Ein aktiver grauer Knopf hat jetzt einen sichtbaren Rand, ein
  gesperrter ist durchsichtig mit gestricheltem Rand. Bisher sahen beide fast
  gleich aus.
- **Protokollseite** nutzt die Breite wie die Postfächer-Seite (bis 1600 Pixel),
  lange Zeilen sind auf einen Blick lesbar.

**Zu tun:** nichts.

---

## v1.15.5 — 2026-12-03 — Anmeldeseite: Kennwortfeld so breit wie der Knopf

Unter *Notfall-Zugang* (bzw. *Lokaler Zugang*) war das Kennwortfeld fest 200
Pixel breit, der Knopf *Anmelden* darunter so breit wie die Karte. Feld und
Augen-Knopf reichen jetzt über dieselbe Breite, die Beschriftung steht über
dem Feld.

**Zu tun:** nichts.

---

## v1.15.4 — 2026-12-03 — Weboberfläche: Neuladen bleibt an der Stelle

Viele Aktionen laden die Seite neu. Trug die Adresse noch einen Anker (etwa
`/setup#step-1` nach der Anmeldung oder `/advanced#watchdog` aus einem
Verweis), sprang die Seite danach wieder zu diesem Anker statt an die Stelle,
an der man gearbeitet hatte. Beim Neuladen und bei Zurück/Vor stellt jetzt der
Browser die letzte Stelle wieder her; der Ankersprung gilt nur noch für den
ersten Aufruf und für Klicks auf Verweise. Auf *Erweitert* (Wartung,
Watchdog) und *Signatur* (Festschreiben) entfallen eigene, doppelte
Sprungroutinen.

**Zu tun:** nichts.

---

## v1.15.2 — 2026-12-03 — HTTP-Weiterleitung am Web-Port, SMTP-Begrüßung, Ortszeit, Zertifikatshinweise

- **SMTP-Begrüßung ohne Softwareangabe.** Die Listener auf Port 25 und 587
  meldeten sich mit `220 <Container-Kennung> Python SMTP 1.4.6`, also mit
  Software, Version und einem internen Namen. Jetzt heißt es
  `220 <öffentlicher Hostname> ESMTP`, auch in der EHLO-Antwort. Der Name kommt
  aus dem öffentlichen Hostnamen, sonst aus der Zertifikatsdomain; eine
  Änderung wirkt ohne Neustart.
- **http:// am Port der Weboberfläche leitet weiter.** Mit Zertifikat lieferte
  ein Aufruf per http:// an diesem Port eine leere Antwort, ein altes Lesezeichen
  sah aus wie ein ausgefallener Dienst. Jetzt kommt eine Weiterleitung auf
  https:// mit demselben Namen, Port und Pfad.
- **Zertifikat importieren: Aussteller und Hinweis auf eine interne CA.** Die
  Erfolgsmeldung nennt den Aussteller. Stammt das Zertifikat nicht von einer
  öffentlich vertrauten CA (interne CA oder selbst signiert), steht dabei, dass
  du ihr Stammzertifikat an die Arbeitsplätze verteilen musst, sonst warnt der
  Browser nach dem Wechsel auf HTTPS. Die Einrichtungsseite auf Port 80 meldet
  einen Import jetzt als „Zertifikat importiert“ statt „ausgestellt“, leitet in
  diesem Fall nicht mehr selbsttätig weiter und zeigt die Version.
- **Let's Encrypt für interne Namen wird sofort abgelehnt.** Für Namen wie
  `gw.contoso.local` oder einen Namen ohne Domäne kann Let's Encrypt nicht
  ausstellen. Statt eines Fehlers der CA kommt jetzt gleich der Hinweis auf den
  Import eines vorhandenen Zertifikats (PFX).
- **Zeiten in Ortszeit.** Mehrere Angaben unter *Einstellungen* und
  *Weiterleitung* sowie die Zeitspalte im Mailprotokoll der Übersicht zeigten
  rohes UTC; nachts wirkte das Datum wie gestern. Sie erscheinen jetzt in deiner
  Ortszeit.
- **Anmeldung im Assistenten: die Rechte vorher sehen.** Vor *Jetzt anmelden*
  listet der Assistent die delegierten Rechte, die Microsoft danach zur
  Zustimmung vorlegt, mit ihrem Zweck. Dieselbe Liste steht in
  `docs/installation.md`.
- **Domänenregel „Selbst zustellen“ wirkt auch mit Weiterleitung je
  Empfänger.** War *Weiterleitung je Empfänger* eingeschaltet, ging Post an eine
  Domäne mit der Regel „Selbst zustellen“ trotzdem über Exchange Online. Die
  Prüfung je Empfänger gilt jetzt nur für Ziele mit Postfächern.
- **Update & Backup:** Nach einem Update zeigt die Seite sofort die neue Version
  (Navigation, „Aktuelle Version“, Fuß). Bisher stand bis zum Neuladen weiter
  „Update verfügbar“ neben „Update erfolgreich!“.
- **SMTP-Relay, Geräte:** Das Feld neben der Adresse ist als „Name / Bemerkung“
  beschriftet. Fehlermeldungen verschwinden, sobald du im betreffenden Feld
  tippst.

**Zu tun:** nichts.

---

## v1.15.1 — 2026-12-03 — Hinweis „gespeichert“ verschiebt keine Knöpfe mehr

Nach dem Speichern erschien „✓ gespeichert“ direkt hinter dem Speichern-Knopf.
Standen in derselben Zeile weitere Knöpfe oder ein Ergebnistext, sprangen sie
dabei für einige Sekunden zur Seite und danach zurück. Der Hinweis steht jetzt
am Ende der Knopfzeile.

**Zu tun:** nichts.

---

## v1.15.0 — 2026-12-02 — Stabil-Release: Zusammenfassung seit v1.14.0

v1.15.0 ist das nächste Stabil-Release nach v1.14.0 und entspricht inhaltlich
v1.14.18. Schwerpunkte:

- **Azure: Erstinstallation repariert.** Seit v1.12.155 brach die
  Erstinstallation einer Azure-VM in cloud-init ab: Docker und Gateway wurden
  nicht installiert, die VM blieb leer (v1.14.6). v1.14.0 enthält die
  fehlerhafte Datei noch. Wer das Release auscheckt und `azure-vm-setup.ps1`
  ausführt, bekommt erst ab v1.15.0 eine funktionierende VM.
- **Zustellfehler schickt nie mehr das unbearbeitete Original.** Scheiterte
  beim Zurückgeben einer schon signierten Mail an Exchange ein Zustellweg
  unerwartet, ging bei eingeschaltetem „Fallback bei Fehler“ das Original ohne
  Signatur und ohne S/MIME hinaus. Jetzt wird das Anmeldetoken bei einem
  Verbindungsabbruch einmal neu angefordert, der Ersatzweg nimmt die bearbeitete
  Mail, und im Zweifel kommt die bearbeitete Mail in die Warteschlange
  (v1.14.18).
- **Update:** Der Kanal Stabil bietet als Zielversion nur noch Stabil-Releases
  an (v1.14.17). „Was ist neu?“ zeigt genau die Einträge zwischen deiner Fassung
  und dem angebotenen Update (v1.14.13).
- **Installation:** Die Anleitung startet auf dem Release statt auf dem
  Entwicklungsstand, richtet den Update-Dienst als festen Schritt ein und
  beschreibt die Anmelde-App so, wie du sie anlegst. Neue Aufgabe
  „Update-Dienst auf dem Host einrichten“, wenn der Dienst kein Lebenszeichen
  gibt (v1.14.5). Auf Azure ist Graph++ als Rückweg nötig, weil Azure Port 25
  ausgehend sperrt (v1.14.8).
- **Rechtstexte:** Lizenzbedingungen-Ergänzung 4.0 mit Gewährleistung für
  kostenpflichtige Lizenzen, Nutzungsbedingungen Hub 3.0 mit Support auf
  Anfrage, Preisliste 1.5 (v1.14.10); Datenschutzerklärung 1.6 mit neuer
  Kontaktadresse (v1.14.14).
- **Oberfläche:** Meldungen neben einem Knopf stehen auf halber Knopfhöhe
  (v1.14.16).

**Bekannte Einschränkung:** Post aus einem aktivierten Postfach an eine
Microsoft-365-Gruppe mit Standardeinstellungen kommt weiterhin mit
`550 5.7.193` als unzustellbar zurück (wie in v1.14.0 beschrieben).

**Zu tun:**
- Ist dein Gateway am Hub angebunden, stimme unter der Aufgabe „Geänderten
  Vertragsbedingungen zustimmen“ den neuen Fassungen zu (v1.14.10).
- Zeigt dein Gateway die Aufgabe „Update-Dienst auf dem Host einrichten“,
  führe auf dem Host im Installationsverzeichnis
  `sudo bash install-update-watcher.sh` aus (v1.14.5).
- Läuft dein Gateway auf einer Azure-VM, prüfe unter *Einrichtung → Modus &
  Funktionen*, dass Graph++ gewählt ist (v1.14.8).
- Hast du seit dem 12.11.2026 eine Azure-VM angelegt und antwortet das Gateway
  dort nicht, lösche die Ressourcengruppe und lege die VM mit v1.15.0 neu an
  (v1.14.6).

---

## v1.14.18 — 2026-12-02 — Zustellfehler schickt nie mehr das unbearbeitete Original

Scheiterte beim Zurückgeben einer bearbeiteten Mail an Exchange ein Zustellweg
mit einem unerwarteten Fehler, wertete das Gateway das als gescheiterte
Verarbeitung. Bei eingeschaltetem „Fallback bei Fehler“ (*Signatur-Einstellungen*) ging dann
das ursprüngliche Original hinaus, ohne Signatur und ohne S/MIME, obwohl die
Mail schon signiert war. Das trat etwa bei gemischten Empfängern (intern und
extern) im Modus Graph++ auf, wenn der Abruf des Anmeldetokens für Port 587
abbrach, weil Microsoft eine ruhende Verbindung geschlossen hatte.

Jetzt gilt:

- Ein Anmeldetoken wird bei einem Verbindungsabbruch einmal neu angefordert.
- Scheitert der Token-Abruf für Port 587 oder IMAP trotzdem, nimmt das Gateway
  den vorgesehenen Ersatzweg (Graph) mit der bearbeiteten Mail.
- Wirft ein Zustellweg unerwartet, kommt die bearbeitete Mail in die
  Warteschlange und wird wie jeder andere Zustellfehler erneut versucht.

**Zu tun:** nichts.

---

## v1.14.17 — 2026-12-02 — Update: Kanal Stabil bietet nur Stabil-Releases als Ziel an

Unter *Update & Backup* stand in der Auswahl der Zielversion des Kanals Stabil
ganz oben „nightly-archiv“, das Release mit dem Archiv des Nightly-Stands.
Gewählt, brach das Update mit „Tag vnightly-archiv nicht gefunden“ ab; es wurde
nichts eingespielt. Die Auswahl zeigt jetzt nur Releases, die weder Entwurf
noch Vorab-Release sind und deren Tag eine Versionsnummer ist.

**Zu tun:** nichts.

---

## v1.14.16 — 2026-12-02 — Ergebnistext mittig neben dem Knopf

In Knopfzeilen steht eine Meldung neben einem Knopf (etwa „Verbunden …“ nach
„Verbindung testen“) jetzt auf halber Knopfhöhe. Vorher saß sie oben, weil die
Zeile ihre Elemente auf volle Höhe streckte.

**Zu tun:** nichts.

---

## v1.14.14 — 2026-12-02 — Datenschutzerklärung 1.6: Kontaktadresse des Verantwortlichen

Neue Fassung 1.6 der Datenschutzerklärung (Gateway & Hub): Als E-Mail-Adresse
des Verantwortlichen steht jetzt support@zarenko.net. Sonst ist der Text
unverändert. Die Datenschutzerklärung ist nicht zustimmungspflichtig; eine
erneute Zustimmung ist nicht nötig.

**Zu tun:** nichts.

---

## v1.14.13 — 2026-12-01 — Update: „Was ist neu?“ zeigt die Einträge des angebotenen Updates

Die Liste unter *Update & Backup → Was ist neu?* nahm die obersten Einträge des
Changelogs, so viele, wie die Versionsnummern auseinanderlagen. Der Changelog
kommt aus dem Entwicklungsstand: Im Kanal Stabil standen dort auch Einträge, die
erst nach dem angebotenen Release entstanden, und Versionen ohne eigenen Eintrag
verschoben die Auswahl. Jetzt erscheinen genau die Einträge, deren Version über
deiner liegt und höchstens der des angebotenen Updates entspricht.

**Zu tun:** nichts.

---

## v1.14.10 — 2026-11-30 — Rechtstexte: Gewährleistung für kostenpflichtige Lizenzen, Support auf Anfrage

Neue Fassungen der Lizenzbedingungen-Ergänzung (4.0), der Nutzungsbedingungen
für den EXO Signature Hub (3.0), der Preisliste (1.5) und der
Datenschutzerklärung (1.5):

- **Gewährleistung für kostenpflichtige Lizenzen** (Lizenzbedingungen-Ergänzung,
  neue Ziffer 8a): Mängel der Software werden während der Laufzeit unentgeltlich
  beseitigt, Fehlerbehebungs- und Sicherheitsupdates sind geschuldet. „Wie
  besehen“ gilt nur noch für die unentgeltliche Nutzung, die zwingende Haftung
  bleibt unberührt (8.1). Dazu Haftung bei Arglist (8.2), wesentliche
  Vertragspflichten (8.3), Schäden aus dem Betrieb (8.5), Datensicherung (8.7),
  Erstattung beim Lizenzschlüssel, wenn die Lizenz wegen eines Mangels endet
  (3.6), und Fernzugriffe nur auf deinen Wunsch (6.5).
- **Support** (Nutzungsbedingungen Ziffer 7, Preisliste Abschnitt 5): Hilfe aus
  Kulanz bleibt unentgeltlich und ohne Anspruch. Neu ist Support auf Anfrage für
  150,00 € netto je Stunde im 15-Minuten-Takt, nur nach vorheriger Beauftragung
  in Textform. Mängelbeseitigung bei kostenpflichtigen Lizenzen ist kein Support
  und wird nicht berechnet.
- **Zertifizierungsstellen** (Preisliste Abschnitt 2, Datenschutzerklärung 4.2
  und 6): genannt wird nur noch, wer angebunden ist, derzeit Certum.

**Zu tun:** Ist dein Gateway am Hub angebunden, zeigt es die Aufgabe „Geänderten
Vertragsbedingungen zustimmen“. Sieh dir die neuen Fassungen an und stimme zu.
Bis dahin gilt die bisherige Fassung, neue kostenpflichtige Vorgänge sind so
lange nicht möglich; der Mailfluss läuft unverändert weiter.

---

## v1.14.6 — 2026-11-30 — Azure: Erstinstallation brach seit v1.12.155 in cloud-init ab

In `deploy/azure/cloud-init.yaml` stand seit v1.12.155 eine Befehlszeile mit
einem Doppelpunkt gefolgt von einem Leerzeichen, ohne Anführungszeichen. YAML
liest so eine Zeile als Zuordnung statt als Befehl. cloud-init meldet dann
„Unable to shellify type 'dict'“ und bricht den ganzen Befehlsblock ab: Docker
wird nicht installiert, das Gateway nicht gebaut, die VM bleibt leer. Betroffen
sind alle Wege, die diese Datei nutzen: der Knopf „Deploy to Azure“,
`azure-vm-setup.ps1` und das Angebot im Azure Marketplace, sobald es die Datei
in dieser Fassung enthält.

Die Zeile steht jetzt als Block.

**Zu tun:** Hast du seit dem 12.11.2026 eine VM über die Azure-Vorlage, den Knopf
„Deploy to Azure“ oder `azure-vm-setup.ps1` angelegt und antwortet das Gateway
dort nicht, lösche die Ressourcengruppe und lege die VM neu an. Laufende
Installationen sind nicht betroffen: cloud-init läuft nur beim ersten Start.

---

## v1.14.5 — 2026-11-30 — Aufgabe „Update-Dienst auf dem Host einrichten“

Ohne den Update-Dienst auf dem Host bleibt der Knopf „Jetzt aktualisieren“
unter *Update & Backup* wirkungslos.

Neue Aufgabe **„Update-Dienst auf dem Host einrichten“** (Sammelpunkt oben rechts
und Abnahme): Sie erscheint, wenn vom Update-Dienst seit mehr als fünf Minuten
kein Lebenszeichen kam.

**Zu tun:** Zeigt dein Gateway die Aufgabe „Update-Dienst auf dem Host
einrichten“, führe auf dem Host im Installationsverzeichnis
`sudo bash install-update-watcher.sh` aus. Installationen aus der Azure-Vorlage
haben den Dienst schon.

---

## v1.14.0 — 2026-11-29 — Stabil-Release: Zusammenfassung seit v1.12.155

v1.14.0 ist das nächste Stabil-Release nach v1.12.155. Es fasst die Entwicklung
seit v1.12.155 zusammen und entspricht inhaltlich v1.13.20. v1.13.0 war
ein Zwischenstand. Seither kamen Korrekturen hinzu (v1.13.1–v1.13.20).
Schwerpunkte:

- **Postfächer aktivieren in zwei Stufen:** Der Haken „Aktiviert“ trägt ein
  Postfach zuerst nur in Verteilerliste und Zugriffsgruppe ein. Signatur und
  S/MIME wirken erst, wenn eine Regelprobe belegt, dass Exchange die Post des
  Postfachs ans Gateway leitet (v1.12.188–191, v1.12.194–195, v1.12.199).
  Solange Exchange die Zugriffsfreigabe eines frisch aktivierten Postfachs
  noch nicht anwendet, zeigen Graph-Zugriff, Abwesenheit und Transportregel
  „Wartet“ statt eines Fehlers. „Wartet“ hängt am Zustand, nicht an einer
  Frist, mit einer Obergrenze von 24 Stunden (v1.13.5, v1.13.9, v1.13.12). Ein neu angelegtes Postfach wird unter seiner
  ExchangeGuid gespeichert, auch wenn die Postfachliste noch nicht neu geladen
  wurde (v1.13.5).
- **S/MIME ohne Zertifikat sichtbar:** Ist S/MIME eingeschaltet, aber kein
  Zertifikat vorhanden, ging die Post bisher still unsigniert hinaus. Jetzt
  zeigt die Postfachzeile eine Marke, und das Protokoll schreibt eine Warnung,
  höchstens einmal je Stunde und Absender (v1.13.5).
- **EXO-Ausfallschutz (Notbetrieb) als Vorschau,** ab Werk aus (v1.12.159,
  v1.12.169).
- **Zertifikate:** Let's Encrypt per DNS-01 über einen DNS-Provider (IONOS,
  Azure DNS vorbereitet, v1.12.172, v1.12.174). Laufende
  Zertifikatsbestellungen lassen sich abbrechen und hängen nicht mehr ohne
  Ende (v1.12.177).
- **TLS-Zertifikat der Oberfläche:** Eine Ausstellung über Let's-Encrypt-Staging
  ist nur noch eine Probe und ersetzt das Zertifikat am Gateway
  nicht. Der Ablaufalarm nennt den Weg passend zur Herkunft des Zertifikats
  (v1.13.17). Die Ausstellung läuft als Hintergrundauftrag am Gateway weiter,
  auch wenn der Browser die Verbindung schließt, und das Ergebnis bleibt
  abrufbar (v1.13.18). Die Erfolgsmeldung sagt, dass das neue Zertifikat erst
  nach einem Neustart wirkt, und trägt den Knopf dafür (v1.13.19).
- **Rückbau-Vorschau:** Ein Kommandozeilenwerkzeug listet die Exchange- und
  Entra-Objekte eines Gateways mit Einordnung auf. Entfernt wird erst nach
  ausdrücklicher Bestätigung mit dem Gateway-Namen (v1.13.3–v1.13.4).
- **DMARC-Auswertung (Vorschau):** Einzelheiten je Befund, Quelle und Abgleich
  mit dem Mail-Protokoll (v1.12.156, v1.12.158).
- **Private Mails:** eigene Signatur ohne Banner und Disclaimer (v1.12.157).
- **Outlook-Add-ins und Teams-Katalog:** neue Fassung mit Grund,
  Katalogfassung aus dem Admin Center, geteilte Postfächer kein
  Zuweisungsfehler (v1.12.161–163, v1.12.196). Die 72-Stunden-Frist der
  Add-in-Prüfung beginnt je Postfach bei der Aktivierung, damit gibt es keinen
  Fehlalarm für neue Postfächer mehr (v1.13.6). Die Startwarnung zu
  Fassungsständen entfällt (v1.13.1).
- **Sicherheit und Dateirechte:** Bestelldateien, Fallnetz und
  Self-Service-Tokens werden mit 600 geschrieben (v1.13.5, v1.13.7). Die
  Härtung beim Start nennt jede korrigierte Datei namentlich im Protokoll
  (v1.13.11). Die geplante Content-Security-Policy (nur Bericht, nicht
  erzwungen) kennt die Office.js-Quellen der Add-in-Seiten, und ein
  CSP-Bericht nennt die auslösende Datei (v1.13.8–9).
- **Betrieb und Überwachung:** Der Bypass-Wächter prüft den Regelzustand
  stündlich (v1.12.192–193). Neu sind ein Band bei stehenden
  Hintergrundaufgaben, Raum- und Gerätepostfächer im Speicherweg (v1.12.197)
  und eine Warnmail bei knappem Datenvolumen (v1.12.180). Der Tagesbericht
  zählt Antworten ohne erkannte Zitatgrenze und Verdacht auf Doppelsignatur
  (v1.12.170). `/health` meldet ein vorhandenes Graph-Token, und eine neu
  erteilte Anwendungsberechtigung wirkt sofort (v1.13.13).
- **Signaturen:** Lexware-Belege werden am Absenderprogramm erkannt, die neue
  Vorlage erscheint als Geschäftsbrief (v1.12.167–168). Bei Werkzeug-Mails
  steht die Signatur in der Layout-Box (v1.12.166).
- **Oberfläche:** Mail-Protokoll einzeilig mit ziehbaren Spalten (v1.12.176),
  Übersicht mit Diagrammen für heute (v1.12.179), Abwesenheitszeitraum je
  Zeile (v1.12.164), Fußzeile „Über“ und Datenschutz (v1.12.173, v1.12.178).
  Der Update-Dialog zeigt die vorherige Fassung auch nach dem Neuladen
  (v1.13.7). Der Status „Wartet“ braucht keine Emoji-Schrift mehr (v1.13.11).
  Lange Aufrufe wie „Wächter-Rolle erteilen“, Test-Mail und
  Test-Benachrichtigung halten die übrige Oberfläche nicht mehr an (v1.13.18).
- **Fehlerbehebungen:** Testmail bei strenger Herkunftsprüfung (v1.12.185),
  Adresszuordnung und Zustellfehler in Worten (v1.12.190), Systemangaben der
  Übersicht (v1.12.181).

**Bekannte Einschränkung:** Post aus einem aktivierten Postfach an eine
Microsoft-365-Gruppe mit Standardeinstellungen kommt mit `550 5.7.193` als
unzustellbar zurück. Das gilt auch für frühere Fassungen. Behoben wird das
mit einem der nächsten Updates (zuerst im Kanal Entwicklung, im Kanal Stabil
mit dem nächsten Stable-Release). Bis dahin erreicht Post solche Gruppen nur aus Postfächern, die
nicht über das Gateway laufen.

Die Einzelheiten stehen in den Einträgen v1.12.156 bis v1.13.20.

**Zu tun:** nichts. Keiner der Einträge v1.12.156 bis v1.13.20 verlangt
einen Handgriff, und bestehende Postfächer behalten ihre Einstellungen.

---

## v1.13.19 — 2026-11-29 — TLS-Zertifikat: Neustart-Knopf direkt in der Erfolgsmeldung

Ein neues TLS-Zertifikat wirkt erst nach einem Neustart des Dienstes. Der
Hinweis darauf samt Knopf „Jetzt neu starten“ stand bisher nur oben in der
Karte TLS-Zertifikat. Die Erfolgsmeldung erscheint dagegen unten beim jeweiligen
Abschnitt. Auf dem Handy lag der Knopf damit außer Sicht: Die Meldung sagte
nur „Zertifikat ausgestellt“, und das Gateway lieferte weiter das alte
Zertifikat aus.

Jetzt sagt die Erfolgsmeldung selbst „Es wirkt erst nach einem Neustart“ und
trägt den Knopf, sobald das Gateway einen offenen Neustart meldet. Das gilt für
alle Wege: DNS-01 über die DNS-API, DNS-01 von Hand, HTTP-01 und den
PFX-Import. Der Import nutzt dafür jetzt dieselbe Meldung wie die Ausstellung.
Eine Staging-Probe zeigt keinen Knopf, weil sie das Zertifikat am Gateway nicht
ändert. Der Hinweis oben in der Karte bleibt: Er erscheint auch nach dem
Neuladen der Seite, solange das neue Zertifikat noch nicht geladen ist.

**Zu tun:** nichts.

---

## v1.13.18 — 2026-11-29 — TLS-Zertifikat als Hintergrundauftrag, keine blockierenden Aufrufe in der Oberfläche

**Die Antwort einer Ausstellung hing am Browser.** Let's Encrypt braucht je nach
Weg 15 Sekunden bis mehrere Minuten (DNS-Verbreitung, Bearbeitung bei der CA).
Bisher hielt die Oberfläche die Anfrage so lange offen. Mobile Browser schließen
eine solche Anfrage nach rund 16 Sekunden. Das Gateway stellte trotzdem aus, die
Antwort kam aber nie an. Die Seite zeigte einen Fehler, bei der Staging-Probe
sogar „kein neues Zertifikat, bitte erneut versuchen“, obwohl die Probe
bestanden war.

Jetzt startet der Knopf die Ausstellung nur und bekommt sofort eine Kennung
zurück. Die Ausstellung läuft am Gateway weiter, und die Seite fragt alle zwei
Sekunden nach dem Stand. Das gilt für alle Wege unter Einstellungen →
Einrichtung → TLS-Zertifikat: Let's Encrypt (HTTP-01), DNS-01 über die DNS-API
und DNS-01 von Hand, dort für beide Schritte. Der TXT-Record aus Schritt 1
erscheint auch nach dem Neuladen wieder, samt dem Knopf für Schritt 2.
- Das Ergebnis bleibt am Gateway gespeichert, auch das einer Probe. Lädst du
  die Seite neu, steht der letzte Lauf mit Uhrzeit an seiner Stelle. Läuft er
  noch, verfolgt die Seite ihn weiter.
- Reißt eine einzelne Abfrage ab, fragt die Seite beim nächsten Takt erneut.
  Geht schon die Startantwort verloren, erkennt die Seite den gestarteten Lauf
  am Gateway. Kam die Anfrage gar nicht an, sagt sie das.
- Es läuft höchstens eine Ausstellung zugleich. Ein zweiter Start folgt dem
  laufenden Auftrag, statt einen neuen anzulegen.
- Unterbricht ein Neustart des Dienstes eine Ausstellung, steht sie danach als
  unterbrochen da und nicht dauerhaft als „läuft“.

**Keine blockierenden Aufrufe mehr in der Oberfläche.** Die Oberfläche
bearbeitet alle Anfragen in einer gemeinsamen Ereignisschleife. Einige
Funktionen riefen PowerShell, SMTP, synchrones HTTP oder openssl direkt darin
auf. Solange so ein Aufruf lief, antwortete die gesamte Oberfläche nicht.
Betroffen waren:
- Wächter → Rolle erteilen: PowerShell, bis zu 180 s
- Test-Mail und Test-Benachrichtigung
- Erneuerungs-Hinweis an den Inhaber, Benachrichtigungen beim
  Self-Service-Upload und Einwilligungsanfrage
- Freigabe eines wartenden Zertifikats
- Prüfungen von Connector, IMAP und S/MIME-Regeln in der Einrichtung
- Auth-Zertifikat erzeugen und DER-Upload eines Empfängerzertifikats
- Absenderliste auf den Einstellungsseiten
Diese Aufrufe laufen jetzt in einem eigenen Thread.  Der Mailfluss war davon nicht betroffen, der SMTP-Listener hat
seine eigene Ereignisschleife.

**Zu tun:** nichts.

## v1.13.17 — 2026-11-29 — TLS-Zertifikat: Staging nur als Probe, Neustart-Bedarf sichtbar, Ablaufalarm nach Herkunft

**Staging überschrieb das Zertifikat in Betrieb.** „Nur testen
(Let's-Encrypt-Staging)“ legte das Testzertifikat bis hierhin an dieselbe Stelle
wie ein echtes, auf beiden DNS-01-Wegen (über die DNS-API und von Hand), und
setzte die Erneuerungsmethode. Bis zum nächsten Neustart fiel das nicht auf.
Danach lieferten Oberfläche und SMTP-Listener ein Zertifikat aus, dem kein
Browser und kein Exchange-Connector traut, und die Oberfläche war nur noch über
die Warnung des Browsers erreichbar. Jetzt ist Staging eine Probe: Das Gateway
holt das Zertifikat, meldet das Ergebnis und lässt Zertifikat, Schlüssel und
Erneuerungsmethode unverändert. Die automatische Erneuerung holt immer ein
gültiges Zertifikat. Ein Staging-Zertifikat aus einer älteren Fassung wird damit
bei der nächsten Erneuerung ersetzt.

**Ein neues Zertifikat braucht einen Neustart, und das steht jetzt am Gateway.**
Oberfläche und SMTP-Listener lesen das Zertifikat beim Start. Bisher sagte das
nur die Antwort des Aufrufs, der das Zertifikat ausgestellt hatte. Riss diese
Antwort ab, etwa weil der Browser die Seite während der Ausstellung aussetzte
(Safari: „Netzwerkfehler: Load failed“), erschien ein Fehler, obwohl das
Zertifikat schon abgelegt war, und das alte blieb ohne Hinweis in Betrieb.
Jetzt vergleicht das Gateway das abgelegte Zertifikat mit dem beim Start
geladenen:
- Unter Einstellungen → Einrichtung → TLS-Zertifikat erscheint dann ein Hinweis
  mit dem Knopf „Jetzt neu starten“. Das gilt für jeden Weg: DNS-01, HTTP-01 und
  PFX-Import.
- Oben rechts steht die Aufgabe „Neu starten, damit das neue TLS-Zertifikat
  wirkt“, auch in der Abnahme.
- Reißt die Antwort einer Ausstellung ab, fragt die Seite den Stand beim Server
  ab und meldet, ob ein neues Zertifikat bereitliegt.

**Ablaufalarm nach Herkunft.** Die Mail „TLS-Zertifikat läuft ab“ empfahl immer
„unter Einstellungen → Let's Encrypt erneuern“. Ein importiertes Zertifikat und
das separate SMTP-Zertifikat erneuert das Gateway aber nicht selbst. Die Mail
nennt jetzt je nach Herkunft den richtigen Weg: über Let's Encrypt erneuern,
als PFX neu importieren, oder ein neues Zertifikat beantragen und unter
Erweitert → SMTP-Zertifikat (separat) hochladen. Jeder versandte Alarm steht zusätzlich im Protokoll.

**Zu tun:** nichts.

## v1.13.13 — 2026-11-29 — `/health` meldet ein vorhandenes Graph-Token; Rollenabgleich wirkt

Das Feld `graph_token` in `/health` stand immer auf `false`, auch wenn das
Gateway laufend über Graph arbeitete. Es fragte den Token-Cache über
`acquire_token_silent` ohne Konto ab. Das ist in der Microsoft-Bibliothek MSAL
ein bewusstes No-op, das immer leer zurückkommt. Jetzt liest das Feld direkt im
Token-Cache des App-Pools, den der Betrieb beim Abruf füllt. Nach dem ersten
Graph-Aufruf steht es auf `true`, nach dem Ablauf des Tokens wieder auf `false`.
Das Feld ist weiter nur informativ und steuert den Bypass-Wächter nicht.

Derselbe Fehler betraf den Abgleich der Anwendungsberechtigungen. Nach einer
neu erteilten Rolle sollte das Gateway sein zwischengespeichertes Token
verwerfen, damit der Betrieb die Rolle sofort nutzt. Weil das Betriebstoken nie
gefunden wurde, unterblieb das, und die neue Rolle wirkte erst mit dem Ablauf
des alten Tokens.

**Zu tun:** nichts.

## v1.13.12 — 2026-11-29 — „Wartet“ ohne feste Frist: Zustand statt drei Stunden

Ein frisch aktiviertes Postfach zeigt „Wartet“, solange Exchange die
Zugriffsfreigabe der Gateway-App noch nicht anwendet (v1.13.5, v1.13.9). Bisher
galt das höchstens drei Stunden ab der Aktivierung. Microsoft nennt für die
Wirkung einer ApplicationAccessPolicy keine Dauer. Nach drei Stunden sprang das Postfach deshalb auf ✗, obwohl nichts falsch war.

Jetzt hängt „Wartet“ am Zustand, nicht an einer Frist. Das Postfach ist
aktiviert, aber noch nicht bereit, und es steht in der Verteilerliste. Der
Fehler ist genau der 403 der Zugriffsrichtlinie (`[RAOP]` bzw. `AccessPolicy`).
Jeder andere Fehler bleibt sofort ein Fehler, auch ein anderer 403. Eine
Obergrenze von 24 Stunden fängt den Fall ab, dass die Freigabe nie wirkt.
Danach zeigt die Zeile ✗ mit dem Hinweis „Freigabe wirkt seit über 24 h nicht
— Microsoft-Seite prüfen“.

**Zu tun:** nichts.

## v1.13.11 — 2026-11-29 — Postfachstatus „Wartet“ ohne Emoji-Zeichen; Härtung nennt korrigierte Dateien

Die Gesundheitsspalte der Postfächer zeigte den Zustand „Wartet“ (v1.13.5)
als ⏳. Das Zeichen hat Emoji-Darstellung. Auf Systemen ohne Emoji-Schrift
erscheint es als leeres Kästchen, und weil die Spalte nur das Zeichen zeigt,
war der Zustand dort nicht zu erkennen. Es heißt jetzt ◷ (Uhrsymbol aus den
geometrischen Formen, wie ● und ✗ in gewöhnlichen Schriften enthalten).

**Dateirechte beim Start:** Das Gateway zieht beim Start die Rechte aller
Geheimnisdateien unter `data/` auf 600 (Ordner 700) nach. Bisher stand danach
nur eine Sammelwarnung im Protokoll („1 Datei(en) … korrigiert“). Welche Datei
zu offen entstanden war, ließ sich damit nicht feststellen. Jetzt steht jede
korrigierte Datei und jeder korrigierte Ordner mit seinem Pfad relativ zu
`data/` als eigene Zeile im Protokoll (INFO, ohne Inhalt).

**Zu tun:** nichts.

## v1.13.9 — 2026-11-28 — Wartezeit auch für die Regelprüfung; CSP-Bericht nennt die Datei

**Regelprüfung in der Wartezeit:** Solange die Zugriffsfreigabe eines frisch
aktivierten Postfachs noch nicht wirkt, kann das Gateway die Prüfmail gar
nicht senden. Die Zeile „Transportregel“ meldete dann „Probe nicht gesendet:
… 403“ als Warnung, und das Postfach stand auf ⚠. Sie folgt jetzt derselben
Regel wie Graph-Zugriff und Abwesenheit (v1.13.5) und zeigt **⏳ Wartet**,
höchstens drei Stunden ab der Aktivierung. Andere Fehler der Prüfmail bleiben
Warnungen.

**CSP-Bericht:** Bei einem Verstoß speichert die Auswertung jetzt auch die
auslösende Datei. Für `eval` ist das die einzige Spur, woher es kommt.

**Zu tun:** nichts.

## v1.13.8 — 2026-11-28 — Geplante CSP: Office.js auf den Add-in-Seiten

Die Content-Security-Policy ist weiterhin nur berichtend. Auf den Seiten,
die in Outlook und Teams laufen (Add-in, Self-Service), erlaubt sie jetzt
die Quellen, die Office.js braucht: appsforoffice.microsoft.com,
ajax.aspnetcdn.com und res.cdn.office.net (Skripte, bei res.cdn.office.net
auch Verbindungen), dazu `eval`. Diese Quellen standen bisher als Verstöße im
CSP-Bericht der Abnahme. Würde die Richtlinie später durchgesetzt, hätten sie
die Add-ins gebrochen. Auf allen anderen Seiten bleibt die Richtlinie
unverändert streng.

**Zu tun:** nichts.

## v1.13.7 — 2026-11-28 — Update-Dialog nach Neuladen, Rechte von Fallnetz und Self-Service-Tokens

**Update-Dialog nach dem Neuladen:** Wer die Seite *Update & Backup* nach
einem Update neu lud, sah „Neu gebaut — Version unverändert“, obwohl das
Update gelaufen war (z. B. 1.12.155 → 1.13.6). Der Dialog nahm als
„vorher“ die Fassung, die die Seite ausliefert. Nach dem Neuladen ist das
bereits die neue. Ist sie gleich der neuen Fassung, gilt jetzt der Stand aus
der Statusdatei des Updates.

**Rechte:** Zurückgehaltene Mails im Fallnetz (`data/held_mails`, mit
Mailinhalt) und die Anmelde-Tokens der Self-Service-Seite
(`data/selfservice_tokens.json`) entstanden mit den Rechten der umask
(Dateien 644, Fallnetz-Ordner 755). Geschützt waren sie nur durch das
Datenverzeichnis mit 700. Jetzt werden sie mit 600 geschrieben, der Ordner
des Fallnetzes mit 700. Bestehende Dateien erhalten die Rechte beim nächsten
Schreiben.

**Zu tun:** nichts.

## v1.13.6 — 2026-11-28 — Add-ins: Frist für neu aktivierte Postfächer

Ein eben aktiviertes Postfach galt in Postfachprüfung und Abnahme sofort als
„seit über 72 Stunden ohne neue Fassung des Add-ins“, mit der Aufforderung,
die Zuweisung im Admin Center zu prüfen. Die 72 Stunden zählten ab dem
Zeitpunkt, an dem die Fassung das erste andere Postfach erreicht hatte. Das
neue Postfach bekommt die an „Jeder“ zugewiesenen Add-ins aber erst nach
Stunden. Die Frist läuft jetzt je Postfach frühestens ab seiner Aktivierung
im Gateway. Für Postfächer, die schon vorher aktiv waren, bleibt alles wie
bisher.

**Zu tun:** nichts.

## v1.13.5 — 2026-11-28 — Postfächer: „wartet“ statt ✗, S/MIME ohne Zertifikat sichtbar, Rechte der Bestelldateien

Nach dem Aktivieren eines Postfachs zeigte die Gesundheitsspalte bis zu rund
zwei Stunden ein rotes ✗, obwohl nichts kaputt war. Drei Ursachen fielen
zusammen:

- **Postfach „nicht in EXO gefunden“:** Die Postfachliste wird eine Stunde
  zwischengespeichert. Ein eben angelegtes Postfach fehlte darin. Das
  Speichern legte es deshalb unter seiner E-Mail-Adresse statt der
  ExchangeGuid ab, und die Prüfung meldete es als nicht vorhanden. Jetzt löst
  eine unbekannte Adresse beim Speichern und in der Prüfung einen frischen
  Abruf aus (höchstens alle 10 Minuten).
- **Graph 403 in der Wartezeit:** Die Zugriffsfreigabe für neu aktivierte
  Postfächer wirkt in Exchange verzögert.
  Solange ein Postfach „wartet auf Exchange“ (aktiviert, Regelprobe noch
  nicht angekommen, höchstens drei Stunden), führen die Prüfungen
  „Graph-Zugriff“ und „Abwesenheit“ den 403 jetzt als **⏳ Wartet**. Nach
  Ablauf der drei Stunden bleibt ein 403 ein Fehler.
- **Irreführender Rat bei der Abwesenheit:** Bei einem 403 der
  Zugriffsrichtlinie empfahl die Prüfung, die Berechtigung
  MailboxSettings.ReadWrite zu prüfen. Sie nennt jetzt die verzögerte
  Freigabe bzw. RBAC for Applications. Der Rat zur Berechtigung bleibt für
  den Fall, dass wirklich die Zustimmung fehlt.

**S/MIME eingeschaltet, aber kein Zertifikat:** Das Gateway schickte die
Post dann unsigniert. Das Protokoll vermerkte das nur auf DEBUG, ein
Betreiber merkte also nicht, dass seine Post ohne S/MIME-Signatur hinausging.
Jetzt erscheint eine WARNING (je Absender höchstens einmal pro Stunde), und
die Postfachzeile trägt die Marke **S/MIME ohne Zertifikat**, solange die
Prüfung kein Zertifikat findet.

**Rechte der Bestelldateien:** Die Metadaten einer Zertifikatsbestellung
(`data/hub_orders/*.json`, mit E-Mail-Adresse) entstanden mit den Rechten der
umask, meist 644. Der private Schlüssel der Bestellung lag zwischen Schreiben
und `chmod` kurz ebenso. Der Ordner selbst ist 700, von außen war also nichts
lesbar. Jetzt entstehen alle Bestelldateien atomar mit 600. Bestehende
Metadateien behalten ihre Rechte, bis sie neu geschrieben werden. Sie
enthalten kein Geheimnis.

**Zu tun:** nichts.

## v1.13.4 — 2026-11-28 — Rückbau-Vorschau: Datenverzeichnis und fehlende Anbindung

Die Rückbau-Vorschau findet das Datenverzeichnis auch bei abweichendem
Installationsort. Ist das Gateway noch nicht an Exchange
angebunden (keine App-ID, keine Tenant-Domäne oder kein `auth.pfx`), meldet
der Aufruf, was fehlt, und versucht keine Anmeldung.

**Zu tun:** nichts.

## v1.13.3 — 2026-11-28 — Rückbau-Vorschau für Exchange-Objekte (Kommandozeile)

Neu ist die Rückbau-Vorschau, Aufruf
`docker exec exo-signature-gateway python3 /app/rueckbau.py`. Sie zeigt
die Objekte, die dieses Gateway in Exchange Online angelegt hat:
Transportregeln, Connectoren, Verteilerlisten, App-Scope-Gruppe,
ApplicationAccessPolicy, RBAC-Scope und Rollenzuweisungen, FullAccess-Rechte
und den Dienstprinzipal. Ohne weitere Angabe ändert es nichts. Erst
`--ausfuehren --bestaetigung "<Gateway-Name>"` entfernt die Objekte.

Gefunden wird nur über exakte Namen, gebildet aus dem Gateway-Namen wie bei
der Einrichtung, nie über Platzhalter. Im selben Tenant stehen oft Objekte
eines zweiten Gateways mit ähnlichem Namen. Entfernt wird nur, was einen
Vermerk „##Managed by <Name>“ trägt oder eindeutig darauf verweist: die
Verteilerliste im `FromMemberOf` einer Regel mit Vermerk, Policy, Scope und
Rollen über die App-ID dieses Gateways. Alles andere erscheint als „Name
passt, kein Vermerk“ oder „unklar“ und bleibt stehen, ebenso die
RemoteDomain „Castle ACME“, die sich mehrere Gateways teilen können. Die
Regeln fallen vor ihren Verteilerlisten, damit keine Regel ohne Gate
zurückbleibt.

Entra-Apps, Add-ins, Postfachinhalte, DNS, Zertifikate und der Wächter in
Azure gehören nicht zum Skript. Die Ausgabe führt sie als Handarbeit auf.

**Zu tun:** nichts.

## v1.13.1 — 2026-11-28 — Keine Startwarnung mehr zu Fassungsständen der Add-ins und Teams-Apps

Beim Start meldete das Gateway „Nicht deklarierte Einstellungen in
settings.json: _ADDIN_KATALOG, _ADDIN_MANIFEST_LOKAL_STAND, _TEAMS_KATALOG“.
Die drei Schlüssel sind Laufzeitzustand, den das Gateway selbst schreibt
(Fassung der Add-ins und Teams-Apps im Katalog, Fassung des Manifests für
Exchange lokal), standen aber nicht in der Liste der internen Einstellungen.
Die Warnung erschien auf jeder Installation, die einen dieser Stände einmal
gespeichert hatte, auch nach dem Update von v1.12.155. An der Funktion
änderte das nichts; die Werte blieben erhalten.

**Zu tun:** nichts.

## v1.13.0 — 2026-11-28 — Zusammenfassung seit v1.12.155: Stufe „Aktiviert“, EXO-Ausfallschutz (Vorschau), Let's Encrypt per DNS-Provider, DMARC-Einzelheiten

v1.13.0 fasst die Entwicklung seit dem Release v1.12.155 zusammen. Inhaltlich
entspricht sie v1.12.199. Schwerpunkte:

- **Postfächer aktivieren in zwei Stufen:** Der Haken „Aktiviert“ trägt ein
  Postfach zuerst nur in Verteilerliste und Zugriffsgruppe ein. Signatur und
  S/MIME wirken erst, wenn eine Regelprobe belegt, dass Exchange die Post des
  Postfachs ans Gateway leitet (v1.12.188–191, v1.12.194–195). Eine vorläufige
  Probe („wartet“) wird bis zum endgültigen Ergebnis nachgeprüft (v1.12.199).
- **EXO-Ausfallschutz (Notbetrieb) als Vorschau,** ab Werk aus (v1.12.159,
  v1.12.169).
- **Zertifikate:** Let's Encrypt per DNS-01 über einen DNS-Provider (IONOS,
  Azure DNS vorbereitet, v1.12.172, v1.12.174); laufende
  Zertifikatsbestellungen lassen sich abbrechen und hängen nicht mehr ohne
  Ende (v1.12.177).
- **DMARC-Auswertung (Vorschau):** Einzelheiten je Befund, Quelle und Abgleich
  mit dem Mail-Protokoll (v1.12.156, v1.12.158).
- **Private Mails:** eigene Signatur ohne Banner und Disclaimer (v1.12.157).
- **Outlook-Add-ins und Teams-Katalog:** neue Fassung mit Grund,
  Katalogfassung aus dem Admin Center, geteilte Postfächer kein
  Zuweisungsfehler (v1.12.161–163, v1.12.196).
- **Betrieb und Überwachung:** Bypass-Wächter prüft den Regelzustand stündlich
  (v1.12.192–193); Band bei stehenden Hintergrundaufgaben, Raum- und
  Gerätepostfächer im Speicherweg (v1.12.197); Warnmail bei knappem
  Datenvolumen (v1.12.180); Tagesbericht zählt Antworten ohne erkannte
  Zitatgrenze und Verdacht auf Doppelsignatur (v1.12.170).
- **Signaturen:** Lexware-Belege am Absenderprogramm erkannt, neue Vorlage als
  Geschäftsbrief (v1.12.167–168); Signatur in der Layout-Box von
  Werkzeug-Mails (v1.12.166).
- **Oberfläche:** Mail-Protokoll einzeilig mit ziehbaren Spalten (v1.12.176),
  Übersicht mit Diagrammen für heute (v1.12.179), Abwesenheitszeitraum je
  Zeile (v1.12.164), Fußzeile „Über“ und Datenschutz (v1.12.173, v1.12.178).
- **Fehlerbehebungen:** Testmail bei strenger Herkunftsprüfung (v1.12.185),
  Adresszuordnung und Zustellfehler in Worten (v1.12.190), Systemangaben der
  Übersicht (v1.12.181).

Die Einzelheiten stehen in den Einträgen v1.12.156 bis v1.12.199.

**Zu tun:** nichts. Keiner der Einträge v1.12.156 bis v1.12.199 verlangt einen
Handgriff; bestehende Postfächer behalten ihre Einstellungen.

## v1.12.199 — 2026-11-28 — Regelprüfung: „wartet“ bleibt nicht stehen

Die automatische Regelprüfung frisch aktivierter Postfächer lief nur innerhalb
der ersten 3 Stunden nach dem Aktivieren. Ergab die letzte Probe in diesem
Zeitraum „Regel greift noch nicht“, blieb dieses vorläufige Ergebnis danach
stehen. Es ist als Hinweis eingestuft und zählt nicht in den Postfachstatus, der
deshalb grün zeigte, obwohl keine Probe je angekommen war. Betroffen waren
Postfächer, die schon vorher Signatur oder S/MIME hatten.

Jetzt prüft der Takt (alle 20 Minuten) weiter, solange die letzte Probe
„wartet“ lautet. Die erste Probe nach Ablauf der 3 Stunden liefert ein
endgültiges Ergebnis: „greift“ (grün) oder „greift nicht“ (rot). Danach wird
nicht weiter geprüft.

**Zu tun:** nichts. Betroffene Postfächer werden beim nächsten Takt erneut
geprüft.

## v1.12.197 — 2026-11-28 — Band bei stehenden Hintergrundaufgaben, Raum- und Gerätepostfächer, lesbarer 403

**Stehende Hintergrundaufgaben werden gemeldet.** Nachstellen zurückgehaltener
Post, Statusprüfung, Regelprüfung und Zertifikatsprüfungen laufen nacheinander
in einem gemeinsamen Hintergrundablauf. Blieb er hängen, etwa an einem
Exchange-Aufruf, fielen alle zugleich aus, ohne dass es irgendwo zu sehen war.
Jetzt erscheint auf jeder Seite ein rotes Band, wenn er seit über 60 Minuten
keinen Durchlauf mehr begonnen hat.

**Raum- und Gerätepostfächer lassen sich nicht aktivieren.** Die Postfachliste
sperrte ihre Haken schon, der Speicherweg nahm sie aber trotzdem an, etwa aus
einer Sammelaktion einer älteren Seite. Dann kamen sie in Verteilerliste und
Zugriffsfreigabe. Jetzt weist auch der Speicherweg sie ab.

**Verweigerter Graph-Zugriff in Worten.** Das Statusfenster eines Postfachs
zeigte bei HTTP 403 die rohe Exchange-Meldung und nannte als Ursache nur
Premium-Lizenzen. Jetzt steht dort derselbe Text wie in Warteschlange und
Freigabe, die häufigste Ursache zuerst: Nach dem Einschalten unter „Aktiviert“
wirkt die Freigabe verzögert. Die rohe Meldung steht im Protokoll.

**Zu tun:** nichts.

## v1.12.196 — 2026-11-28 — Outlook-Add-ins: geteilte Postfächer kein Zuweisungsfehler

Die Aufgabe „Verfassen-Add-in im Admin Center aktualisieren“ meldete geteilte
Postfächer, denen Exchange die neue Fassung nicht ausgeliefert hatte, und
verlangte eine Zuweisung an alle. Geteilte Postfächer bekommen aber gar keine
Add-ins: Microsoft empfiehlt, Add-ins nicht an ein geteiltes Postfach zu
verteilen, sondern an das Hauptpostfach der Nutzer; dort laufen sie auch, wenn
das geteilte Postfach geöffnet ist ([Microsoft Learn: Shared folders and
shared mailbox scenarios](https://learn.microsoft.com/en-us/office/dev/add-ins/outlook/delegate-access)).

In der Postfachprüfung steht bei geteilten Postfächern jetzt „Entfällt bei
geteilten Postfächern“. Sie zählen weder für die Aufgabe noch für die Abnahme.
Der Eintrag verschwindet nach der nächsten Statusprüfung (alle 30 Minuten oder
mit „Status aktualisieren“).

**Zu tun:** nichts.

## v1.12.195 — 2026-11-28 — Postfachliste: Spalte „Aktiviert“ statt „Verarbeitung“

Die Spalte aus v1.12.188 heißt jetzt „Aktiviert“, ohne die Unterzeile. Der
Hinweis auf der Spaltenüberschrift erklärt: Der Haken aktiviert für das
Postfach die Verarbeitung durch das Gateway, Exchange braucht bis zu drei
Stunden, um das zu übernehmen, und erst dann lassen sich Signatur und S/MIME
anhaken. Meldungen, Sammelaktion, Testmail-Hinweis und `docs/betrieb.md`
verweisen auf die Spalte unter diesem Namen.

**Zu tun:** nichts.

## v1.12.194 — 2026-11-28 — Postfachliste: Statusanzeige auf dem Telefon, lesbare Meldungen, „wirkt in bis zu 3 h“ nach bestätigter Regel

In der Statusspalte der Postfachliste rutschte auf dem Telefon bei gesunden
Postfächern das ℹ unter das grüne ●, weil das ● breiter ist als das ✗. Die
Zeilen standen damit auf zwei Höhen. Zeichen und ℹ stehen jetzt immer
nebeneinander.

Die Marke „wirkt in bis zu 3 h“ an frisch aktivierten Postfächern blieb bisher
die vollen drei Stunden stehen, sofern niemand von Hand „Regel prüfen“
drückte. Die automatische Regelprobe aus v1.12.188 prüft jetzt auch diese
Postfächer. Kommt die Prüfmail am Gateway an, verschwindet die Marke.

Im Statusfenster eines Postfachs standen Prüfung, Ergebnis und Erklärung auf
dem Telefon in drei schmalen Spalten; der Text lief Wort für Wort untereinander.
Jetzt steht die Erklärung unter Prüfung und Ergebnis über die volle Breite.

Ist ein Outlook-Add-in einem Postfach nicht ausgeliefert, etwa einem geteilten
Postfach, stand dort die rohe Exchange-Meldung („Get-App: ||The operation
couldn't be performed because object … couldn't be found.“). Das ist jetzt
„Nicht installiert“. Andere Abfragefehler stehen als „Exchange-Abfrage
fehlgeschlagen: …“.

Nach dem Speichern der Postfachliste stand unter „Gespeichert“ die Ausgabe des
PowerShell-Abgleichs, samt Farbsteuerzeichen („[33;1mWARNING: …“). Die Ausgabe
gehört ins Protokoll; die Meldung lautet nur noch „Gespeichert“. Ausgaben von
PowerShell werden überall ohne Farbsteuerzeichen weitergegeben, auch in den
Fehlermeldungen der Einrichtung und des Bypass-Wächters.

**Zu tun:** nichts.

## v1.12.193 — 2026-11-28 — Bypass-Wächter: Regelzustand stündlich statt täglich geprüft

Unabhängig vom externen Wächter liest das Gateway selbst aus, ob die
Signatur-Transportregel abgeschaltet ist. So fällt ein hängender Bypass auch
dann auf, wenn der Wächter selbst ausgefallen ist. Diese Prüfung lief nur
einmal am Tag. Außerdem verwirft jedes Speichern der Postfachliste ihr letztes
Ergebnis, weil sich die Regel dabei ändern kann. Ein hängender Bypass bei
totem Wächter konnte so bis zu 24 Stunden unbemerkt bleiben.

Jetzt läuft die Prüfung stündlich, nach einem verworfenen Ergebnis schon nach
zehn Minuten wieder. Wie bisher nur mit eingerichtetem Bypass-Wächter.

**Zu tun:** nichts.

## v1.12.192 — 2026-11-28 — Bypass-Wächter: veraltete Herzschlagfelder entfernt

Seit es das Register für mehrere Wächter gibt, steht der Herzschlag jedes
Wächters (zuletzt gesehen, Zustand, aktiver Bypass, Fehler) im Register. Die
gleichnamigen Felder in `watchdog_state.json` stammen aus der Zeit davor;
niemand schreibt sie mehr. Gelesen wurden sie trotzdem weiter als Rückfall,
nämlich vom Band „Bypass-Wächter ohne Exchange-Zugriff“ und von der
Statusabfrage der Wächter-Seite. Ein Fehlertext oder ein „Bypass aktiv“ aus
der Zeit vor der Übernahme hätte dort für immer gestanden.

Jetzt lesen Band und Statusabfrage nur noch das Register. Die Altfelder werden
beim Start entfernt, sobald das Register sie übernommen hat. Der von der
Regelprüfung geschriebene Zustand der Transportregel bleibt in der Datei.

**Zu tun:** nichts.

## v1.12.191 — 2026-11-28 — „Postfächer laden“ führt auch die Adressen der Einträge nach

Der Knopf „Postfächer laden“ fragt Exchange frisch ab, frischte bisher aber
nur die angezeigte Liste auf. Die Adressen der gespeicherten Einträge, nach
denen das Gateway Absender zuordnet, wurden seit v1.12.190 nur beim Abgleich
alle 45 Minuten nachgeführt. Jetzt nimmt der Knopf denselben Weg: Eine in
Exchange entfernte Nebenadresse verschwindet damit sofort aus dem Eintrag. Das
Laden beim Öffnen der Seite nutzt weiter den Zwischenspeicher und schreibt
nichts.

**Zu tun:** nichts.

## v1.12.190 — 2026-11-28 — Fehlerbehebungen: Adresszuordnung, Testmail-Absender, Zustellfehler in Worten

**Adresse gehörte zwei Postfächern.** Wurde eine Nebenadresse in Exchange aus
einem Postfach entfernt und als eigenes (etwa geteiltes) Postfach angelegt,
führte der Eintrag des alten Postfachs sie weiter. Der Adress-Zwischenspeicher
wurde nur beim Speichern der Postfachliste erneuert. Je nach Stelle ordnete das
Gateway die Adresse dann dem alten oder dem neuen Postfach zu: Die
Signaturzuordnung nahm den letzten passenden Eintrag, die übrigen Zuordnungen
den ersten. Jetzt gilt überall dieselbe Regel: Die Hauptadresse eines Postfachs
geht der Nebenadresse eines anderen vor. Außerdem führt das Gateway die
Adressen der Einträge bei jedem Abgleich mit Exchange (alle 45 Minuten) nach.

**Testmail mit einem Absender, als der das Gateway nicht senden darf.** In
den Modi Graph-only und Graph++ sendet das Gateway die Testmail als der
angegebene Absender. Für ein Postfach ohne Verarbeitung verweigert Exchange
das (HTTP 403, Zugriffsfreigabe). Die Oberfläche meldete trotzdem „an das
Gateway übergeben“, und die Mail lag danach in der Warteschlange. Jetzt weist
die Testmail einen solchen Absender gleich ab und nennt den Grund. Im Modus
SMTP Port 25 gilt das nicht, dort geht jeder Absender über den Smarthost.

**Zustellfehler in Worten.** Scheiterte Graph sendMail, stand in Warteschlange
und Protokoll nur „Graph sendMail und Ablage im Posteingang fehlgeschlagen“.
Jetzt steht der Grund dabei, bei verweigertem Zugriff mit dem Hinweis auf die
Verarbeitung in der Postfachliste. Die Freigabe einer solchen Mail antwortet
mit 502 und diesem Grund statt mit einem internen Serverfehler (500).

Beim Zusammenführen von Einträgen (Umstellung auf ExchangeGuid) bleiben die
Verarbeitung und deren Bereitschaft aus v1.12.188 jetzt erhalten.

**Zu tun:** nichts.

## v1.12.189 — 2026-11-28 — Postfächer: Erklärung der Haken und des Ausfallschutzes

Der aufklappbare Hinweis über der Postfachliste („Was bewirken die Haken?“)
beschrieb noch nur die eine Verteilerliste. Er erklärt jetzt die Stufe
„Verarbeitung“ aus v1.12.188 und den Ausfallschutz. Mit eingerichtetem
Bypass-Wächter geht bei einem Gateway-Ausfall die Post reiner
Signatur-Postfächer unsigniert hinaus, und die Post von S/MIME-Postfächern
wartet in Exchange; ohne Wächter wartet jede Post. Diese Rückhaltung greift für ein
Postfach erst, wenn Exchange es in die S/MIME-Verteilerliste übernommen hat,
also bis zu rund drei Stunden nach dem Einschalten von S/MIME. Dieselbe
Erklärung steht in `docs/betrieb.md` unter „Postfächer einschalten“.

**Zu tun:** nichts.

## v1.12.188 — 2026-11-28 — Postfächer: erst „Verarbeitung“, dann Signatur und S/MIME

Exchange erfasst ein neues Mitglied der Verteilerliste in der Transportregel
erst nach bis zu rund drei Stunden, und eine neue Zugriffsfreigabe für die
Gateway-App wirkt ebenfalls verzögert. Bisher schaltete man Signatur oder S/MIME
ein und wusste nicht, ab wann es greift. In dieser Zeit lief die Post unsigniert
vorbei, oder das Gateway bekam beim Versand ein 403 und legte die Mail in die
Warteschlange.

Neu ist die Spalte **Verarbeitung** in der Postfachliste. Sie nimmt das
Postfach in die Verteilerliste und in die Zugriffsfreigabe auf, noch ohne
Signatur und S/MIME. Solange beides aus ist, gibt das Gateway die Post des
Postfachs unverändert weiter. Das Gateway prüft danach alle 20 Minuten mit
einer Regelprobe (Prüfmail des Postfachs an sich selbst), ob Exchange es
erfasst hat. Erst wenn eine Probe am Gateway ankommt, lassen sich Signatur und
S/MIME anhaken. Die Probe belegt beides zugleich: Sie geht per Graph als das
Postfach hinaus (Zugriffsfreigabe wirkt) und erreicht das Gateway nur über die
Transportregel. Bis dahin steht am Postfach „wartet auf Exchange“.
Durchgesetzt wird die Sperre beim Speichern, nicht nur in der Oberfläche.
Verlangt ein Speichervorgang Signatur oder S/MIME für ein Postfach, das noch
nicht bereit ist, wird nur die Verarbeitung gespeichert, und die Meldung nennt
das Postfach.

Die beiden Verteilerlisten sind jetzt eine Obermenge statt einer Aufteilung.
Die Signatur-Liste enthält jedes verarbeitete Postfach, die S/MIME-Liste
zusätzlich die S/MIME-Postfächer. Bisher wechselte ein Postfach beim Einschalten
von S/MIME die Liste und wartete erneut auf Exchange. Außerdem nahm die
Gesundheitsprüfung jedes Postfach in die Signatur-Liste auf, und die
Listenpflege nahm S/MIME-Postfächer wieder heraus. Beide Regeln leiten zum
selben Gateway. Fällt es aus, schaltet der Wächter weiterhin nur die
Signatur-Regel ab, und die S/MIME-Regel hält die Post der S/MIME-Postfächer
zurück. Verzögert ist nach dem Einschalten von S/MIME nur noch dieser
Ausfallschutz; die Liste zeigt das als „Ausfallschutz wirkt in bis zu 3 h“.

Hybrid-Nutzer, für die keine Regelprobe möglich ist, gelten drei Stunden nach
Beginn der Verarbeitung als bereit.

Bestehende Postfächer mit Signatur oder S/MIME gelten als verarbeitet und
bereit. Ihre Haken bleiben frei. Wer nur Signatur und S/MIME abschaltet und die
Verarbeitung behält, bleibt bereit. Wer die Verarbeitung abschaltet, verlässt
die Verteilerliste und wartet beim nächsten Mal wieder.

**Zu tun:** nichts. S/MIME-Postfächer kommen beim nächsten Speichern der
Postfachliste zusätzlich in die Signatur-Verteilerliste; die Gesundheitsprüfung
trägt sie ohnehin nach. Neue Postfächer zuerst mit „Verarbeitung“ speichern,
Signatur und S/MIME anhaken, sobald „wartet auf Exchange“ verschwunden ist.

## v1.12.185 — 2026-11-27 — Fehlerbehebung: Testmail bei strenger Herkunftsprüfung abgewiesen

Mit eingeschalteter Option „Post ohne Tenant-Kennung abweisen“ (Erweitert →
Quell-IP-Allowlist) wies das Gateway die eigene Testmail aus der Oberfläche ab:
„554 5.7.1 Access denied: message carries no tenant identifier“. Die Testmail
wird an den eigenen Listener eingeliefert, kommt also nicht aus Exchange und
trägt keine Tenant-Kennung. Ohne die Option zählte jede Testmail als „Post ohne
Kennung“ — genau die Zahl, nach der die Abnahme die strenge Prüfung empfiehlt.

Jetzt trägt die Testmail eine Einmal-Kennung, die nur der laufende Dienst kennt,
einmal gilt, nach fünf Minuten verfällt und nur von der eigenen Loopback-Adresse
angenommen wird. Genau diese Nachricht ist von der Herkunftsprüfung ausgenommen;
alle andere Post ohne Tenant-Kennung wird bei eingeschalteter Option weiterhin
abgewiesen.

**Zu tun:** nichts. Hast du die Option vorübergehend ausgeschaltet, um die
Testmail zu senden, kannst du sie nach dem Update wieder einschalten.

## v1.12.184 — 2026-11-27 — Kontaktadresse: support@zarenko.net

Lizenzanfragen (README, LICENSE.md, auch für die Nonprofit-Lizenz) und
Sicherheitsmeldungen (SECURITY.md) gehen jetzt an support@zarenko.net, wie auf
der Produktwebseite.

**Zu tun:** nichts.

## v1.12.182 — 2026-11-27 — Platzhalter in Eingabefeldern blasser

Platzhalter wie „z. B. 203.0.113.10“ hatten den Standardton des Browsers und
ließen sich auf manchen Bildschirmen kaum von einem eingetragenen Wert
unterscheiden. Sie stehen jetzt in allen Eingabefeldern in einem eigenen,
gedämpften Ton (`#94a3b8`, hell wie dunkel).

**Zu tun:** nichts.

## v1.12.181 — 2026-11-27 — Fehlerbehebung: Systemangaben der Übersicht

In v1.12.180 lieferte die Abfrage der Systemangaben (Kacheln „Disk“, „Logs“
usw. der Übersicht) einen Fehler: Beim Umstellen der Plattenplatz-Messung
fehlte der Pfad für die Größe der Protokolldateien. Behoben.

**Zu tun:** nichts.

## v1.12.180 — 2026-11-27 — Warnmail bei knappem Datenvolumen

Ist das Datenvolumen des Gateways zu 90 % oder mehr belegt, bekommt die
Verwaltung jetzt eine Mail an die Benachrichtigungsadresse, auf demselben Weg
wie die Zertifikatswarnungen. Die Mail nennt Belegung, freien Platz und
Gesamtgröße. Sie kommt höchstens einmal am Tag, solange der Zustand anhält.
Fällt die Belegung unter 85 %, folgt eine Entwarnung; dazwischen bleibt es
ruhig, damit eine Belegung knapp an der Schwelle nicht täglich hin und her
meldet. Geprüft wird stündlich.

Bisher färbte nur die Kachel „Disk belegt“ der Übersicht ab 75 % orange und ab
90 % rot. Kachel und Mail nutzen jetzt dieselben Schwellen aus einer Quelle.
Gemessen wird das Datenverzeichnis, in dem auch die Notbetrieb-Kopie und die
Daten des Mailservers für den Direktversand liegen. Die Warnmail folgt dem
Hauptschalter der Benachrichtigungen.

**Zu tun:** nichts.

## v1.12.179 — 2026-11-27 — Übersicht: Diagramme für heute, Zahlentabelle eingeklappt

- **Zwei Diagramme oben:** „Heute gesendet“ (S/MIME verschlüsselt, S/MIME
  signiert, über das Portal, nur Signatur, Zustellfehler) und „Heute
  empfangen“ (S/MIME verschlüsselt, S/MIME signiert), jeweils nach Ortszeit.
  Jede Mail zählt genau einmal, nach ihrer höchsten Stufe: Eine signierte und
  verschlüsselte Mail zählt unter „verschlüsselt“. Beide Diagramme zusammen
  ergeben die Zahl „Verarbeitet“ von heute. Die Legende nennt die Zahlen; ein
  Klick auf ein Stück oder einen Legendeneintrag öffnet die Liste dieser Mails.
  Ohne Mails steht dort ein Hinweis statt eines leeren Kreises.
- Empfangene Mails ohne S/MIME erscheinen nicht: Sie erreichen das Gateway
  nicht, weil nur S/MIME-Post von außen über die Regeln zum Gateway geht.
- **Zahlentabelle eingeklappt:** Sichtbar bleiben „Verarbeitet“, „Fehler
  (Gateway)“ mit seinen „davon“-Zeilen und „Antworten in Ketten / davon Stapel
  verhindert“ (diese Schutzzahl bleibt immer sichtbar). **Alle Zeilen** klappt
  den Rest auf; der Browser merkt sich die Wahl.

**Zu tun:** nichts.

## v1.12.178 — 2026-11-27 — Fußzeile: Datenschutz verweist auf die Erklärung des Produkts

Der Link „Datenschutz“ in der Fußzeile der Weboberfläche führte zur
Datenschutzerklärung der Produktwebseite. Er heißt jetzt „Datenschutz
(Produkt)“ und führt zur Datenschutzerklärung des Produkts (Gateway und Hub),
derselben, der beim Anbinden an den Betreiber-Hub zugestimmt wird. Das
Impressum bleibt auf der Webseite.

**Zu tun:** nichts.

## v1.12.177 — 2026-11-27 — Zertifikatsbestellung abbrechen; keine hängende Bestellung mehr ohne Ende

Eine offene Zertifikatsbestellung über den Betreiber-Hub ließ sich bisher weder
abbrechen noch beenden. Wartete die Zertifizierungsstelle nicht mehr auf den
Postfachinhaber, stellte aber auch nicht aus, blieb sie unbegrenzt offen und
blockierte das erneute Bestellen.

- **Bestellung abbrechen:** Unter *S/MIME* steht an jeder offenen Bestellung der
  Knopf **Bestellung abbrechen**. Die Rückfrage nennt, was erstattet wird: den
  vollen Preis, solange die Zertifizierungsstelle die Bestellung noch nicht
  angenommen hat, danach nichts. Der Abbruch storniert die Bestellung beim
  Betreiber-Hub und räumt sie im Gateway auf; danach kann sofort neu bestellt
  werden. Ist der Hub gerade nicht erreichbar, wird trotzdem aufgeräumt und
  der Storno beim Hub automatisch nachgeholt. Ist die Bestellung inzwischen
  ausgestellt, wird das Zertifikat eingespielt statt verworfen.
- **Bestätigung erkannt:** Hat die Zertifizierungsstelle die E-Mail-Bestätigung
  bereits (etwa nach einem Klick direkt in ihrer Mail), zeigt die Seite nicht
  mehr „Wartet auf Bestätigung durch den Postfachinhaber“ an. Sie bietet dann
  auch keinen Bestätigungslink mehr an und schickt keine weiteren
  Bestätigungsversuche an die Stelle. Bisher löste jeder Aufruf der Seite einen
  solchen Versuch aus, und die Stelle lehnte ihn ab.
- **Alter sichtbar:** „seit …“ nennt das Datum und das Alter in Tagen, nicht nur
  die Uhrzeit.
- **Zeitlimit:** Nach 14 Tagen ohne Ausstellung heißt die Bestellung „hängt bei
  der Zertifizierungsstelle“, mit dem Hinweis, abzubrechen und neu zu bestellen.
  Abgebrochen wird nicht automatisch, weil nach der Annahme durch die Stelle
  nicht mehr erstattet wird.
- **Ende sichtbar:** Wird eine Bestellung abgelehnt oder storniert, steht das
  noch 14 Tage am Postfach („Letzte Bestellung abgelehnt am …: Grund. Neu
  bestellen ist möglich.“), statt dass die Anzeige wortlos verschwindet.
- **Bestätigungsfehler sichtbar:** Ein gescheiterter Bestätigungsversuch
  erscheint mit seiner Meldung an der Bestellung.

Der Storno beim Hub braucht Hub 0.24.169; mit einer älteren Fassung wird im
Gateway aufgeräumt, und der Storno beim Hub wird nachgeholt, sobald er möglich
ist.

**Zu tun:** nichts.

## v1.12.176 — 2026-11-27 — Mail-Protokoll und Mail-Listen: einzeilig, Spalten ziehbar

Im Mail-Protokoll der Übersicht brachen Absender und Empfänger in mehrere
Zeilen um, während der Betreff mit „…“ gekürzt wurde. Ob eine Ansicht
einzeilig oder mehrzeilig aussah, hing deshalb nur von den Adressen ab, nicht
vom Zeitraum. Jetzt gilt für alle Listen mit Absender, Empfänger und Betreff:

- jede Zeile ist einzeilig, zu Langes endet mit „…“, der volle Text erscheint
  beim Darüberfahren;
- die Spalten Absender, Empfänger und Betreff (bzw. Grund/Ergebnis) lassen
  sich am rechten Spaltenrand breiter oder schmaler ziehen; die Breite merkt
  sich der Browser je Liste;
- eine Fehlermeldung steht in derselben Zeile hinter dem Betreff.

Betroffen: Mail-Protokoll der Übersicht (alle Zeiträume), Relay-Protokoll und
abgewiesene Einlieferungen, Zustellvorgänge des Direktversands,
Portal-Nachrichten und die Warteschlange. Alle laufen über denselben Baustein.

**Zu tun:** nichts.

## v1.12.175 — 2026-11-27 — Links in Vorschauen öffnen in einem neuen Tab

Ein Klick auf einen Link in einer HTML-Vorschau öffnete die Seite bisher im
Vorschaurahmen selbst. Jetzt öffnet er in einem neuen Tab. Das gilt für alle
Vorschauen: Vorlagen-Editor (Signatur, Banner, Disclaimer, Abwesenheit),
Signaturvorschau und Richtlinienergebnis, Self-Service und Einstell-Add-in,
zurückgehaltene Mails, Selbsttest, Portal und Notbetrieb (Lesebereich und
Vorschau beim Senden). Die gespeicherten Vorlagen bleiben unverändert; geändert
wird nur das angezeigte Dokument.

Der neue Tab verlässt die Sandbox des Rahmens, sonst liefen dort keine Skripte.
Damit daraus keine Lücke wird, gehen nur `http(s)`- und `mailto`-Links in den
neuen Tab. Alle anderen (etwa `javascript:`) bleiben im Rahmen, auch wenn die
Vorlage oder Mail selbst ein Ziel vorgibt. Im Rahmen laufen weiterhin keine
Skripte und keine Formulare. Im Notbetrieb liefert der Server das Dokument mit
`<base target="_blank">` aus; die durchgesetzte Content-Security-Policy bleibt
ohne Skript und wird nur um die beiden Popup-Rechte der Sandbox ergänzt.

**Zu tun:** nichts.

## v1.12.173 — 2026-11-27 — Fußzeile „Über“ in der Weboberfläche

Jede Seite der Verwaltung zeigt unten, wer die Software herausgibt: Logo,
„Alexander Zarenko – IT Consulting“, Produkt und laufende Fassung sowie Links
zu Produktseite, Blog, Impressum und Datenschutz (jeweils in neuem Tab). Die
Angaben stehen an einer Stelle (`app/ueber.py`); die Fassung kommt aus
`VERSION`. Die Seiten für Nutzer (Self-Service, Portal, Add-ins) bleiben ohne
Fußzeile.

**Zu tun:** nichts.

## v1.12.172 — 2026-11-27 — Let's Encrypt DNS-01 über einen DNS-Provider (IONOS, Azure DNS vorbereitet)

Bisher ging Let's Encrypt ohne offenen Port 80 nur von Hand: TXT-Record selbst
setzen, und das bei jeder Erneuerung (~alle 90 Tage) wieder. Jetzt kann das
Gateway den Record über die API deines DNS-Providers selbst setzen — beim
Ausstellen und bei der automatischen Erneuerung.

- **Einrichten:** *Einrichtung → TLS-Zertifikat → 3 · Let's Encrypt über DNS-01*.
  DNS-Provider wählen, Zugangsdaten eintragen, **Speichern**, dann **Verbindung
  testen** (listet nur die Zonen, ändert nichts) und **Zertifikat über DNS-01
  ausstellen**. Danach ist ein Neustart nötig, wie bei den anderen Wegen.
- **Ablauf:** Das Gateway legt den TXT-Wert an, wartet, bis er auf jedem
  autoritativen Nameserver der Zone steht (Wartezeit einstellbar, Vorgabe 300 s),
  löst erst dann die Prüfung bei Let's Encrypt aus und entfernt seinen Wert
  danach immer wieder — auch wenn etwas scheitert. Fremde TXT-Records unter
  demselben Namen (SPF, Domänennachweise, ein anderer ACME-Client) bleiben
  stehen. Mehrere Namen (durch Komma getrennt) und Wildcards (`*.example.com`)
  gehen auf diesem Weg.
- **Erneuerung:** Die Einstellung *Methode* (`LE_METHODE`) entscheidet, wer
  erneuert. Sie wird beim Ausstellen gesetzt — über HTTP-01 auf certbot, über
  DNS-01 auf den DNS-Provider. Vorher hätte nach einem Wechsel zu DNS-01 certbot
  weiter die alte Linie erneuert. Ein importiertes Zertifikat oder eines mit
  anderen Namen wird nicht überschrieben; dann meldet das Gateway den nahenden
  Ablauf wie bisher.
- **Provider:** IONOS (DNS API, API-Key aus Präfix und Geheimnis) und Azure DNS
  (App-Registrierung oder verwaltete Identität) — Azure DNS ist vorbereitet,
  aber noch nicht gegen den echten Dienst erprobt und als solches markiert.
- **Geheimnisse:** Die Zugangsdaten liegen geschützt in den Einstellungen, die
  Seite zeigt sie nie (nur „gespeichert“), Meldungen, Protokoll und Antworten
  enthalten sie nicht — auch dann nicht, wenn der Provider den Schlüssel in
  seiner Fehlermeldung wiederholt. Ein leeres Feld beim Speichern lässt das
  gespeicherte Geheimnis unverändert.
- **Netz:** ausgehend 443 zur DNS-API und 53 (UDP/TCP) zu den Nameservern der
  Zone. Ist 53 gesperrt, löst das Gateway nach der Wartezeit trotzdem aus
  (siehe *Betrieb*, ausgehende Verbindungen).

**Zu tun:** nichts. DNS-01 von Hand und HTTP-01 laufen unverändert weiter.

## v1.12.170 — 2026-11-26 — Tagesbericht: Antworten ohne erkannte Zitatgrenze und Verdacht auf Doppelsignatur

Das Gateway erkennt das Zitat einer Antwort an Merkmalen der Mail-Programme
(Outlook im Web und Desktop, Outlook mobil, Gmail, Yahoo, Thunderbird, Apple
Mail). Ändert ein Programm sein Merkmal, rutscht die Signatur ans Ende unter
das Zitat — bisher ohne jedes Signal. Zwei neue Zähler machen das sichtbar,
ohne etwas an der Mail zu ändern:

- **Antworten ohne erkannte Zitatgrenze (von N):** Die Mail ist eine Antwort
  oder Weiterleitung, aber keine bekannte Zitatgrenze wurde gefunden.
- **Verdacht auf Doppelsignatur (von N):** Vor der eingefügten Signatur steht
  im Verfassenbereich schon ein Text, der ihr gleicht — eine Signatur des
  Mail-Programms wurde nicht entfernt. Erkannt am Inhalt der eigenen
  Signatur, nicht an Merkmalen der Programme.

Beide erscheinen im Tagesbericht, sobald sie anschlagen, zusammen mit der
Bezugsgröße.

**Zu tun:** nichts.

## v1.12.169 — 2026-11-26 — Notbetrieb (Vorschau): nachgerüstete Mail-Spalten mit Typ

Die Ablage des Notbetriebs legte einige Spalten der Mail-Tabelle (Betreff,
Absender, Empfänger, Anhang, Text, Exchange-Kennung) ohne Typ an, in jeder
Datenbank, auch in neuen. Die Spalte „Anhang“ war damit keine
Ganzzahl-Spalte. Jetzt entstehen sie mit Typ; bestehende Spalten bleiben, wie
sie sind.

**Zu tun:** nichts.

## v1.12.168 — 2026-11-26 — Lexware: neue Vorlage linksbündig als Geschäftsbrief, Signatur unter dem Text

Die aktuelle Mail-Vorlage von Lexware Office legt den Text in eine zentrierte
weiße Box auf grauem Rahmen, mit eigener Schrift und festen Zeilenabständen.
Bei Belegen, die das Gateway als Lexware erkennt (`X-Mailer: lxo`), entfernt
es jetzt Rahmen, Hintergrund (auch den Outlook-eigenen VML-Hintergrund) und
Zentrierung und setzt die Schrift auf Calibri 11pt — wie bei der älteren
Vorlage. Die Signatur steht direkt unter dem letzten Text.

Andere Werkzeuge mit derselben Baukasten-Vorlage bleiben unverändert. Bleibt
nach der Korrektur Zentrierung oder Hintergrund übrig, zählt das als
„Lexware-Beleg mit unbekanntem Aufbau“ im Tagesbericht.

**Zu tun:** nichts.

## v1.12.167 — 2026-11-26 — Lexware-Belege am Absenderprogramm erkannt, neue Vorlage fällt im Tagesbericht auf

Die Formatkorrekturen für Lexware-Belege (Ausrichtung, Schrift, Abstände)
und ihr Wächter erkannten Lexware nur an einem Merkmal der Mail-Vorlage. Die
aktuelle Vorlage von Lexware Office hat dieses Merkmal nicht mehr: Die
Korrekturen griffen nicht, und der Wächter meldete nichts, weil er am selben
Merkmal hing.

Jetzt erkennt das Gateway Lexware am Kopf `X-Mailer: lxo`, unabhängig vom
Aufbau der Mail. Ein so erkannter Beleg ohne bekannte Vorlage wird
protokolliert und gezählt; der Tagesbericht zeigt „Lexware-Belege mit
unbekanntem Aufbau (von N)“. Die Korrekturen selbst sind für die neue
Vorlage noch nicht angepasst.

**Zu tun:** nichts.

## v1.12.166 — 2026-11-26 — Signatur in der Layout-Box von Werkzeug-Mails statt darunter

Mails aus Rechnungs- und Newsletter-Werkzeugen legen ihren Text oft in eine
zentrierte Box fester Breite mit eigenem Hintergrund, umgeben von einem
farbigen Rahmen. Ohne Zitat setzte das Gateway die Signatur vor `</body>` —
unter den Rahmen, ausserhalb der Box, mit anderem Rand als der Text.
Beobachtet an der aktuellen Vorlage von Lexware Office.

Jetzt gilt allgemein: Steckt der Inhalt hinter einer Kette einzelner Hüllen,
und ist darunter eine Layout-Box (Tabelle, feste Breite oder Hintergrund),
kommt die Signatur ans Ende des innersten Inhalts-Containers — direkt unter
den letzten Text, in der Box. Ist das Gerüst nicht eindeutig (mehrere Blöcke
nebeneinander, unsauber verschachtelt), bleibt es bei „vor `</body>`“.
Antworten mit Zitat sind nicht betroffen.

**Zu tun:** nichts.

## v1.12.165 — 2026-11-26 — Kampagnen: Hinweis, dass Abwesenheitsnotizen den regulären Banner behalten

Eine Banner-Kampagne ersetzt den Banner der Mails, unter die das Gateway einen
Banner setzt. Die Abwesenheitsnotiz behält dagegen den regulären Banner des
Postfachs — in der Vorschau der Selbstbedienung wie in der Notiz, die in
Exchange steht. Das ist beabsichtigt und steht jetzt auf der Seite
Kampagnen und in der Funktionsübersicht.

**Zu tun:** nichts.

## v1.12.164 — 2026-11-26 — Abwesenheit: Zeitraum je Zeile „Von“ und „Bis“, auch in schmaler Ansicht

Im Zeitraum einer Abwesenheit mit Uhrzeit standen Von-Datum, Uhrzeit und
Bis-Datum in einer Zeile; in schmaler Ansicht (Outlook für iOS, Add-in
„Signatur & Abwesenheit“) rutschte die Bis-Uhrzeit allein in die nächste
Zeile.

Jetzt steht je Zeile „Von: Datum + Uhrzeit“ und „Bis: Datum + Uhrzeit“, die
Beschriftungen bündig in einer Spalte, in der Selbstbedienung (zugleich
Aufgabenbereich des Add-ins) wie im Bearbeiten-Fenster der Seite Abwesenheit.

**Zu tun:** nichts.

## v1.12.163 — 2026-11-25 — Teams-Katalog: Ablehnung von Microsoft, Fassung trotzdem im Katalog, gilt als Erfolg

Lehnt Microsoft das Hochladen einer neuen Fassung ab, liest das Gateway den
Katalog jetzt noch einmal. Steht die Fassung des Pakets dort, meldet
„Im Teams-Katalog aktualisieren“ Erfolg. Bisher zeigte die Oberfläche in
diesem Fall „fehlgeschlagen“.

**Zu tun:** nichts.

## v1.12.162 — 2026-11-25 — Teams-Katalog: Aktualisieren auch, wenn die App für das angemeldete Konto unsichtbar ist

„Im Teams-Katalog aktualisieren“ meldete „Die App ist noch nicht im
Teams-Katalog“, obwohl sie dort stand: Mit der Anmeldung des Admins lieferte
Graph für diese App keinen Treffer, die Gateway-App fand sie unter derselben
Kennung. Jetzt holt das Gateway die
Katalog-ID in diesem Fall über die Gateway-App, lädt mit der Anmeldung hoch und
prüft das Ergebnis wieder über die Gateway-App. Lehnt Microsoft das Hochladen
ab, nennt die Meldung zusätzlich die Sichtbarkeit der App als Prüfpunkt.

**Zu tun:** nichts.

## v1.12.161 — 2026-11-25 — Add-ins: neue Fassung mit Grund, Katalogfassung aus dem Admin Center, Kennung aus der Außenadresse

Ein über „Integrierte Apps“ bereitgestelltes Outlook-Add-in übernimmt ein
geändertes Manifest erst, wenn ein Admin es im Admin Center aktualisiert; danach
verteilt Exchange bis zu 72 Stunden. Eine neue Fassung entsteht, wenn sich der
Inhalt des Manifests ändert — durch den Code eines Updates, aber auch durch den
Gateway-Namen (Anbieter, Anzeigename, Gruppe im Menüband) oder das Umschalten der
zentralen Abwesenheit (Knopfbeschriftung). Die Aufgabe sagte bisher nicht, woher
eine neue Fassung kam, und las sich nach einer Umbenennung wie die Folge des
nächsten Updates. Der Hinweis am Gateway-Namen (*Erweitert*) nennt jetzt, dass
eine Änderung auch die Add-ins und die Teams-App betrifft.

* **Grund und Datum in der Aufgabe:** Die Aufgaben „Verfassen-Add-in/Knopf-Add-in
  im Admin Center aktualisieren“ und „Teams-App … im Katalog aktualisieren“ nennen
  jetzt, wann die neue Fassung entstand und warum (etwa „Anzeigename geändert (bisher …, jetzt …)“,
  „Manifest mit Gateway vX geändert“, „Berechtigung geändert“, „Symbol geändert“).
  Unter der Aufgabe steht „neue Fassung vom …“ statt „seit v…“. Der Abschnitt in der Einrichtung zeigt den Grund ebenfalls.
* **„Neue Berechtigungen bestätigen“ nur noch, wenn sie sich geändert haben**
  (Vergleich von `<Permissions>` mit der vorigen Fassung). Bisher stand es bei
  jeder neuen Fassung.
* **Katalogfassung:** Die Postfachprüfung liest zusätzlich mit
  `Get-App -OrganizationApp -PrivateCatalog` die Fassung im Katalog
  „Integrierte Apps“. Die steht Minuten nach dem Aktualisieren auf dem neuen
  Stand, die Postfächer erst Stunden bis Tage später. Ist der Katalog aktuell,
  gilt das Aktualisieren als erledigt — auch wenn noch kein Postfach die neue
  Fassung hat — und die Aufgabe wird zu „Verteilung läuft“; die 72-Stunden-Frist
  zählt ab dem ersten Prüflauf, der den Katalog aktuell sah. Bisher war erst das
  erste aktualisierte Postfach der Beleg, und bis dahin blieb die Aufforderung
  stehen, obwohl nichts mehr zu tun war. Scheitert die Katalogabfrage, gilt die
  bisherige Einordnung.
* **Kennung aus der Außenadresse:** Die Kennungen der Outlook-Add-ins und
  Teams-Apps entstehen jetzt immer aus der eingestellten Außenadresse
  (`ADDIN_BASE_URL`, sonst `PUBLIC_HOSTNAME`), nicht aus der Adresse, über die
  die Oberfläche gerade aufgerufen wird. Ein Paket, das über eine interne Adresse
  heruntergeladen wurde, trug bisher eine andere Kennung; Microsoft lehnte das
  Hochladen dann mit „different product ID“ ab. Die Postfachprüfung rechnete
  schon so. Die Adressen im Manifest selbst bleiben unverändert.

**Zu tun:** nichts. Die Manifeste dieser Fassung sind inhaltlich unverändert.

## v1.12.159 — 2026-11-24 — EXO-Ausfallschutz (Notbetrieb) als PREVIEW, ab Werk aus

Neue Funktion für den Fall, dass Exchange Online ausfällt. Sie ist als
**PREVIEW** gekennzeichnet und ab Werk **ausgeschaltet**. Solange der Schalter
aus ist, ändert sich am Verhalten des Gateways nichts.

* **Schalter:** *Einrichtung → Betriebsart → EXO-Ausfallschutz vorbereiten*
  (Einstellung `NOTBETRIEB_AKTIV`). Erst danach erscheint der Menüpunkt
  **EXO-Ausfallschutz**.
* **Was er tut, wenn er an ist:** Das Gateway hält eine Kopie von Posteingang
  und Gesendeten Elementen der letzten Tage (dazu Kalender und, optional,
  persönliche Kontakte) und führt sie alle 15 Minuten nach. Wird der Notfall
  ausgerufen, geht Post, die das Gateway sonst an Exchange übergäbe, in diese
  Kopie und über den Direktversand hinaus; ein Webmail unter `/notfall`
  (Anmeldung mit AD-Kennwort und zweitem Faktor, auch als Teams-App) zeigt sie
  den Postfächern. Post von außen nimmt das Gateway dann selbst an, mit
  Empfängerprüfung, Greylisting, Grenzen je Absendernetz und SPF/DKIM/DMARC.
  Nach dem Ausfall spielt es Neues an Exchange zurück.
* **Ausgeschaltet:** Alle Routen unter `/notfall` und `/api/notbetrieb/`
  antworten mit 404, der Abgleich läuft nicht, ein liegengebliebenes
  „ausgerufen“ lenkt nichts um, und die Abnahme führt den Punkt als
  „entfällt“. Liegt nach dem Ausschalten noch eine Kopie, bleiben
  Zurückspielen und Löschen erreichbar, damit keine Daten unerreichbar
  liegen bleiben. Die Sperre gilt je Router, also auch für künftige Routen.
* **Berechtigungen:** Mit eingeschaltetem Schalter zusätzlich `Contacts.Read`
  (optional); `Calendars.Read` deckt auch den Kalender im Notbetrieb ab.

Außerdem in dieser Fassung:

* **Teams-Katalog:** Ist im Katalog eine ältere Fassung der Teams-App
  „Signatur & Abwesenheit“ hinterlegt als das aktuelle Paket, entsteht eine
  Aufgabe. Das Gateway liest die Fassung einmal täglich
  (`AppCatalog.Read.All`, nur bei bereitgestellter Teams-App); der
  Seitenaufbau wartet nicht darauf.
* **Eigene Hosts-Einträge:** Namen lassen sich im Gateway auf feste Adressen
  auflösen (etwa ein On-Prem-Ziel, das öffentlich anders auflöst). Ohne
  Einträge gilt wie bisher das DNS.
* Technische Eingabefelder (Hostnamen, Adressen) ohne Autokorrektur und
  automatische Großschreibung.
* Adressvorschläge: in Adresslisten ausgeblendete Postfächer erscheinen nicht.
* SMTP: Eine Einlieferung ohne Absenderadresse der Verbindung wird abgewiesen
  statt ohne Zugangsprüfung angenommen. Über das Netz kommt das nicht vor
  (PROXY ohne Ursprung schloss die Verbindung schon bisher).
* SMTP AUTH LOGIN beantwortet die üblichen Rückfragen; auf dem
  Submission-Listener (587) fordert das Gateway kein Client-Zertifikat an.
* Direktversand-Probe erkennt Junk über die Kennung des Junk-Ordners.

**Zu tun:** nichts.

## v1.12.158 — 2026-11-24 — DMARC: Einzelheiten je Befund, Quelle und Abgleich mit dem Mailprotokoll

Ein Befund wie „besteht DMARC nur über SPF“ nannte bisher nur IP-Adresse und
Anzahl. Wann das war, wer es gemeldet hat und welches System dahintersteckt,
blieb offen. Die Auswertung fasste alle Berichte je Domäne und IP zusammen,
dabei gingen genau diese Angaben verloren.

* **Einzelheiten aus den Berichten.** Jeder Befund lässt sich aufklappen und
  zeigt die Berichtszeilen, die ihn tragen: Berichtstag, Melder (der
  empfangende Anbieter), Anzahl, Empfängerdomäne (sofern der Melder sie
  angibt), SPF-Domäne, DKIM-Domäne mit Selektor bzw. „keine Signatur“,
  Return-Path-Domäne, Disposition und Grund (etwa „forwarded“). Die
  freiwilligen Angaben `envelope_to`, `envelope_from` und `reason` werden ab
  dieser Fassung eingelesen; bei schon gespeicherten Berichten fehlen sie.
* **Quelle benannt.** In Befunden und in der Tabelle „Absendende Quellen“
  steht neben der IP, wer dahintersteht, soweit erkennbar: dieses Gateway
  (öffentliche Adresse aus DIREKT_AUSSEN_IP, dem öffentlichen Namen, dem
  HELO-Namen und einer Messung der Ausgangsadresse), Exchange Online (nach
  der Adressliste von Microsoft), Google und einige Versanddienste nach dem
  Rückwärtsnamen.
* **Abgleich mit dem Mailprotokoll.** Ist die Quelle dieses Gateway, listet der
  Befund die Mails der Domäne aus dem eigenen Protokoll im selben Zeitraum mit
  Zeit, Absender, Empfänger und Betreff. Mails an Empfänger, die zum Melder
  passen (Empfängerdomäne aus dem Bericht, sonst die Domänen des Anbieters,
  etwa gmail.com für Google), stehen zuerst. Das ist eine Kandidatenliste:
  Sammelberichte nennen weder Uhrzeit noch Empfängeradresse noch Betreff,
  und „Enterprise Outlook“ (Microsoft 365) lässt sich keiner Domäne zuordnen.

**Zu tun:** nichts.

## v1.12.157 — 2026-11-23 — Private Mails: eigene Signatur ohne Banner und Disclaimer

Für Postfächer, die geschäftlich und privat genutzt werden, gibt es unter
*Einstellungen → Signatur → Erweitert → Private Mails* (ab Werk aus) eine
private Signatur je Postfach. Eine Mail gilt als privat, wenn

* das Kürzel im Betreff steht (Vorgabe `#privat`, wird vor dem Versand
  entfernt), oder
* im Aufgabenbereich des Verfassen-Add-ins „Privat (ohne Banner und
  Disclaimer)“ gewählt und eingefügt ist. Das Add-in markiert den Entwurf mit
  einem Kopf, den das Gateway auswertet und vor dem Versand entfernt.

Eine private Mail bekommt die private Signatur und weder Banner noch
Disclaimer, auch in einer Antwortkette. Hatte das Add-in schon die
geschäftliche Signatur eingefügt und steht nur das Kürzel im Betreff, ersetzt
das Gateway sie durch die private. Ein Empfängerwechsel im Entwurf setzt nach
der Wahl „Privat“ nicht wieder die geschäftliche Signatur.

Kürzel und Kopf wirken nur für Postfächer mit einer hinterlegten privaten
Signatur. Für alle anderen bleibt alles wie bisher, Banner und Disclaimer
eingeschlossen. Rein interne Post, die das Gateway nicht signiert, geht
weiterhin unverändert durch.

**Zu tun:** nichts.

## v1.12.156 — 2026-11-23 — Zwei Spalten „unten“ ausrichten, DMARC als Vorschau

**Baukasten:** Im Baustein „Zwei Spalten“ lassen sich beide Spalten jetzt auch
unten ausrichten (bisher nur oben und Mitte). Aus importiertem HTML wurde
`vertical-align:bottom` schon übernommen, war im Editor aber nicht einstellbar.
Beim Erzeugen gelten nur noch die drei Werte oben, Mitte und unten; ein anderer
Wert (etwa aus importiertem HTML) fällt auf die Vorgabe zurück.

**DMARC:** Reiter und Seite tragen die Kennzeichnung PREVIEW — Befunde und
Empfehlungen werden noch abgestimmt. Die Funktion selbst ist unverändert.

**Zu tun:** nichts.

## v1.12.153 — 2026-11-21 — „#enc“ an eigene Postfächer bleibt lesbar

Das Gateway entschlüsselt eingehende Post nur, wenn sie von außen kommt. Lag für
ein eigenes Postfach ein Zertifikat im Empfängerbestand (eingesammelt,
freigegeben oder importiert), verschlüsselte das Gateway eine interne
„#enc“-Mail an dieses Postfach. Der Schlüssel liegt aber nur im Gateway, nicht
beim Nutzer; die Mail ließ sich nirgends öffnen.

* **„#enc“ an ausschließlich interne Empfänger** wird ab Werk signiert und
  unverschlüsselt zugestellt (Einstellungen → S/MIME → Secure Message Portal,
  bisher Vorgabe aus). Hast du den Schalter bewusst ausgeschaltet und
  gespeichert, bleibt er aus.
* **Eigene Postfächer zählen beim Verschlüsseln als „ohne Zertifikat“**, auch
  wenn ihr Zertifikat im Empfängerbestand liegt. Ist bei gemischten Empfängern
  (intern und extern) ein eigenes Postfach dabei, geht die Mail deshalb an alle
  über das Portal — wie bisher, sobald ein Empfänger kein verwendbares
  Zertifikat hat — und ist für alle lesbar. Ohne eigenes Postfach unter den
  Empfängern wird wie bisher verschlüsselt.

**Zu tun:** nichts. Willst du „#enc“ an interne Empfänger weiter über das
Portal schicken, schalte den Schalter unter Einstellungen → S/MIME → Secure
Message Portal aus.

---

## v1.12.149 — 2026-11-21 — Übersicht: jede Zahl sagt, was sie misst

### Heute heißt heute, in deiner Zeitzone

„Heute“, die Monate und das Jahr zählen jetzt nach dem Tag in der eingestellten
Zeitzone (Erweitert → Protokoll-Zeitzone), wie schon Peak und Stundenansicht.
Bisher galt für die Zahlen der UTC-Tag; Post zwischen Mitternacht und 1 bzw.
2 Uhr erschien unter dem Vortag. Die Klicklisten grenzen genauso ab. Ältere
Tage bleiben, wie sie gezählt wurden.

Der Tagesbericht nennt seine Zahlen jetzt „Seit dem letzten Bericht“ mit
Zeitpunkt, denn das misst er. Bisher stand dort „Statistiken heute“. Der
Monatsname steht auf Deutsch.

### Zahl und Klickliste zeigen dieselben Mails

* **Verarbeitet:** Das ist jede Mail, die das Gateway bearbeitet oder geprüft
  hat: Signatur, S/MIME, Portal, Entschlüsselung und Prüfung eingehender
  Signaturen. Eingehend signierte Post zählte bisher nur, wenn die Hülle
  abgenommen wurde. Der Klick zeigte bisher alle Protokollzeilen, auch
  durchgereichte; jetzt nur die gezählten. Das Portal schreibt eine Zeile je
  Mail statt je Empfänger.
* **S/MIME signiert / verschlüsselt:** Signiert und verschlüsselte Mails stehen
  jetzt in beiden Klicklisten. Bisher fehlten sie unter „signiert“.
* **Mail-Peak:** Der Klick zeigt nur die Mails dieser Stunde, nicht den ganzen
  Tag.

### Fehler aufgeteilt

* **Fehler (Gateway)** zählt echte Ausfälle: abgebrochene Verarbeitung,
  gescheiterte Ver- oder Entschlüsselung, gescheiterte Tenant-Weiterleitung und
  Zustellfehler, die in die Warteschlange gingen. Die ersten zwei Ausfälle
  zählten bisher teils nicht oder gar nicht. Darunter stehen die einzelnen Teile,
  sobald sie vorkommen, auch „davon Fallback“.
* **Ohne Empfängerzertifikat abgewiesen** ist eine eigene Zeile. Das ist ein
  Bedienfall und zählte bisher als Fehler.
* Fehlerzähler, die bisher nur im Tagesbericht standen, erscheinen in der
  Übersicht, sobald sie vorkommen.

### Anzeige

* **Add-in-Signatur ersetzt** erscheint nur, wenn das Gateway bei Antworten das
  letzte Wort hat; sonst bleibt die Zahl immer 0.
* **Zustellung über Microsoft Graph** erscheint nur in den Graph-Modi.
* **Key Vault** steht als „davon über Key Vault“ unter „S/MIME signiert“ und
  nur, wenn ein Key Vault eingetragen ist.
* **Graph App-Pool:** Die Zahlen heißen jetzt „Token-Abrufe“. Gezählt werden
  Token-Anforderungen, nicht einzelne Graph-Aufrufe.
* **Zertifikate:** „läuft bald ab“ nutzt dieselbe Schwelle wie das Band oben
  (Warnfrist für Zertifikate) statt fest 30 Tagen.
* **Zentrale Abwesenheit** nennt den Zeitpunkt des letzten Abgleichs.
* **Kachel Warteschlange:** Sie trennt Wartungsmodus, Graph-Rücklauf und
  Zustellfehler. Bisher lief alles außer den Zustellfehlern unter
  „Wartungsmodus“.

Außerdem konnte das Schreiben des Tagesbericht-Stands Zählungen verlieren, die
genau in diesem Moment eingingen. Das ist behoben.

**Zu tun:** nichts.

---

## v1.12.147 — 2026-11-21 — Widerruf ohne stille Neubestellung, Bestellungen überstehen Neustarts, Direktversand ohne alte DKIM, sichererer Vorlagenimport

### S/MIME

* **Widerruf bestellt nicht mehr still neu.** Das Gateway behandelte ein
  widerrufenes Standardzertifikat wie ein abgelaufenes und bestellte am Folgetag
  ohne Ankündigung ein neues, auch beim Grund „nicht mehr benötigt“. Beim
  Bezug über den Hub konnte das Kosten verursachen. Jetzt schaltet der Widerruf
  des Standardzertifikats „Automatisch erneuern“ für das Postfach ab. Ausnahmen
  sind die Gründe „ersetzt“ und „Schlüssel kompromittiert“: Dann wird wie
  bisher gleich neu bestellt. Der Widerruf eines älteren, nicht mehr benutzten
  Zertifikats lässt die Einstellung unberührt. Dialog und Rückmeldung sagen,
  was passiert.
* **CASTLE-Bestellungen überstehen einen Neustart.** Startete das Gateway neu,
  während eine Bestellung nach der Antwort auf die Challenge oder beim
  Abschließen war, blieb sie liegen. Es kam keine Fehlermail, und eine neue
  Bestellung war einen Tag gesperrt; das alte Zertifikat war zu diesem Zeitpunkt
  schon widerrufen. Jetzt nimmt das Gateway sie nach dem Neustart wieder auf.
  War sie bei CASTLE schon fertig, holt es nur noch das Zertifikat ab.

### Direktversand

* **Alte DKIM-/ARC-Signaturen werden entfernt.** Post, die das Gateway über den
  eigenen Postfix direkt zustellt, trug neben der eigenen DKIM-Signatur noch
  die Signatur von vor dem Gateway. Weil das Gateway den Inhalt verändert,
  stand beim Empfänger „dkim=fail“ daneben, und die ARC-Kette war gebrochen.
  Die Rückwege über Port 25 und 587 entfernen sie schon; jetzt auch dieser Weg.

### Vorlagen importieren

* **Probe-Darstellung beim Prüfen.** Bisher prüfte der Import nur die Syntax.
  Eine Vorlage mit unbekanntem Filter oder fehlender eingebundener Datei galt
  als importierbar, und beim Versand fiel die Signatur dann still weg. Jetzt
  stellt der Import jede Vorlage probeweise mit derselben abgesicherten
  Umgebung dar wie der Versand und lehnt sie mit Grund ab, wenn das scheitert.
* **Die Art einer Vorlage ändert sich nicht still.** Ein Paket ohne
  Baukasten-Daten machte beim Überschreiben aus einem Banner, Disclaimer oder
  einer Abwesenheitsvorlage eine Signatur; sie verschwand aus ihrer Auswahl.
  Jetzt bietet der Dialog in diesem Fall nur Umbenennen an und sagt, warum.

**Zu tun:** nichts.

---

## v1.12.146 — 2026-11-21 — Korrekturen: DMARC-Auswertung, S/MIME, Add-in, Vorlagen importieren

### DMARC-Auswertung

* **Ein kaputter Anhang hielt den Abruf an.** Die rua-Adresse steht öffentlich
  im DNS. Eine Mail mit beschädigten gzip- oder zip-Daten oder unlesbarem
  Anhang brach den ganzen Abruf ab, ohne dass das Ergebnis gespeichert wurde.
  Danach blieb die Auswertung stehen, und die Anzeige zeigte weiter den letzten
  Erfolg. Jetzt zählt so ein Anhang als einzelner Fehler, und der Abruf läuft
  weiter. Netzfehler und Zeitüberschreitungen werden als Ergebnis des Abrufs
  gemeldet statt als Fehler der Seite.
* **Ein unbekanntes Ziel wird neu bestimmt.** Antwortete Graph beim Erkennen
  des Ziels einmal mit einem vorübergehenden Fehler, blieb das Ziel dauerhaft
  „unbekannt“. Jetzt versucht es jeder Abruf erneut. Eine nicht mehr gefundene
  Gruppe wird wie ein Postfach zurückgesetzt.
* **Rolle für die Gruppe folgt der Postfach-Eingrenzung.** Ob die Gateway-App
  `Group-Conversation.Read.All` braucht, wurde nur beim Erkennen des Ziels
  festgelegt. Wer danach die Eingrenzung umschaltete, bekam die Rolle weder
  beantragt noch angezeigt. Jetzt wird es bei jeder Prüfung aus Ziel und
  Eingrenzung abgeleitet.
* **Die DMARC-Lese-App nennt den echten Grund,** wenn sie kein Token bekommt,
  etwa „AADSTS700016“, wenn die App in Entra gelöscht wurde. Bisher hieß es
  immer, Entra brauche noch einige Minuten.
* **Berichte mit einem Zeitraum in der Zukunft werden abgewiesen.** Sie wären
  nie aus dem Auswertungsfenster gefallen und hätten die angezeigte Richtlinie
  bestimmt.

### S/MIME

* **Auch ein nur noch widerrufenes Zertifikat** lässt die Post jetzt sichtbar
  unsigniert hinausgehen: Es zählt mit in „Unsigniert versandt (Zertifikat
  abgelaufen/widerrufen)“. Bisher geschah das ohne Zahl.
* **Die Sammelbestellung übersprang Postfächer, deren einziges Zertifikat
  widerrufen ist,** als hätten sie ein gültiges. Jetzt sind sie bestellbar.
* Beim Widerruf stand im Protokoll „non-EC — cannot keypair-revoke“ auch nach
  einem erfolgreichen Widerruf mit dem Schlüsselpaar des Zertifikats.

### Add-in

* **Der Aufgabenbereich des Einstell-Add-ins zeigte die Signatur ungeschützt
  in der Seite an.** Seit Vorlagen auch aus importierten Paketen kommen, lief
  dort Skript aus einer Vorlage, etwa aus einem Freitext-Baustein, mit der
  Sitzung des Nutzers. Jetzt steht die Vorschau wie auf der Self-Service-Seite
  in einem abgeschotteten Rahmen ohne Skripte.

### Vorlagen importieren

* Ein beschädigter oder verschlüsselter Eintrag im Vorlagenpaket führte zu
  einem Serverfehler. Jetzt meldet der Dialog, welche Datei nicht lesbar ist.

**Zu tun:** nichts.

---

## v1.12.145 — 2026-11-21 — Abgelaufene Signaturzertifikate, Erneuerungs-Hinweise, verlorene Zähler, Mehrzahl

### Kein Signieren mehr mit abgelaufenen Zertifikaten

Das Gateway signierte ausgehende Mails mit dem Standardzertifikat des Postfachs,
solange es nicht widerrufen war, auch wenn es abgelaufen war. Die Empfänger sahen
dann eine ungültige Signatur. Das betraf auch den Weg über den Key Vault.

Jetzt signiert das Gateway nur mit einem zeitlich gültigen Zertifikat. Ist das
Standardzertifikat abgelaufen, aber ein anderes gültiges vorhanden, nimmt es
dieses. Gibt es keines, geht die Mail **unsigniert** hinaus:

* Die Zahl steht als „Unsigniert versandt (Zertifikat abgelaufen)“ in Übersicht
  und Tagesbericht.
* Die Ablaufmail an die Verwaltung sagt ausdrücklich, dass Mails dieses
  Postfachs unsigniert hinausgehen.

Entschlüsseln eingehender Post mit dem abgelaufenen Schlüssel geht weiter.

### Erneuerung

* **Ablaufmail an die Verwaltung:** Nach dem Ablauf kam sie jeden Tag, ohne
  Ende. Jetzt kommt sie vor dem Ablauf weiter täglich (Warnfrist
  `CERT_WARN_DAYS`), danach einmal pro Woche. Gemerkt wird das in den
  Einstellungen, also auch über Neustarts hinweg.
* **Bewusst abgewählte automatische Erneuerung:** Bisher galt das als
  „entschieden“, und ein ablaufendes Zertifikat war nur am Ablauf-Band zu sehen.
  Jetzt erscheint die Aufgabe „Ablaufendes Zertifikat ohne automatische
  Erneuerung“, sobald es in der Warnfrist liegt. Ab 30 Tagen nach dem Ablauf
  gilt das Weglassen als gewollt, und die Aufgabe entfällt.
* **Erneuerungsmail an den Postfachinhaber:** Sie richtet sich jetzt nach dem
  Schalter „Mails an Postfachinhaber“ (`NOTIFY_USER_CERT`), wie alle anderen
  Mails an Inhaber. Bisher ging sie auch bei ausgeschaltetem Schalter hinaus.

### Zähler, die verloren gingen

Drei Zähler wurden hochgezählt, standen aber nicht in der Liste der bekannten
Kennzahlen: Zustellfehler in die Warteschlange, Graph-Rücklauf in die
Warteschlange und „#enc an rein interne Empfänger normal zugestellt“. Beim
Neustart wurden sie verworfen, angezeigt wurden sie nirgends. Jetzt bleiben sie
erhalten und erscheinen in Tagesbericht und Übersicht, sobald sie vorkommen.

### Einzahl und Mehrzahl

Texte wie „Regel(n)“, „Gerät(e)“, „Secret(s)“ oder „1 Mails“ stehen jetzt in
richtiger Einzahl oder Mehrzahl, in der Oberfläche, in Mails und in Meldungen.
Der Betreff der Lizenz-Erinnerung lautete bei einem Tag „läuft in 1 Tagen ab“.
Alle Stellen nutzen einen gemeinsamen Baustein; Protokollzeilen sind davon ausgenommen.

**Zu tun:** nichts. Läuft ein Signaturzertifikat mit abgewählter Erneuerung ab,
erscheint die neue Aufgabe von selbst.

---

## v1.12.144 — 2026-11-21 — Nachträglich gefüllte Hinweise lassen sich aufklappen

Lange Erklärtexte werden auf zwei Zeilen gekürzt und bekommen einen Schalter
„mehr“. Hinweise, deren Text ein Skript erst nach dem Seitenaufbau einsetzt
(etwa unter Einstellungen → DMARC das erkannte Ziel und „Letzter Abruf …“),
waren beim Aufbau noch leer und bekamen deshalb keinen Schalter. Wurde die
Fenstergröße danach neu bewertet (am Telefon schon beim Ein- und Ausblenden
der Adressleiste), kürzte das Gateway sie trotzdem auf zwei Zeilen. Der Text
war dann abgeschnitten und ließ sich nicht aufklappen.

Jetzt bekommt ein Hinweis, der bei der Neubewertung überläuft, seinen Schalter
dazu, und ein Hinweis wird auch neu bewertet, wenn sich sein Text ändert.
Hinweise, die ausdrücklich nie gekürzt werden sollen (`data-clamp="nie"`),
bleiben auch nach einer Größenänderung vollständig.

Außerdem stehen die DMARC-Befunde jetzt in richtiger Einzahl („1 Mail von …
trug …“ statt „1 Mails von … trugen …“), in der Oberfläche wie im Tagesbericht.

**Zu tun:** nichts.

---

## v1.12.143 — 2026-11-21 — DMARC: Hinweis zur Gruppe folgt dem aktuellen Stand

Der Hinweis unter dem DMARC-Ziel („Erkannt als Microsoft-365-Gruppe …“) wurde
beim Erkennen des Ziels gespeichert und danach nicht mehr angepasst. Nach dem
Anlegen der DMARC-Lese-App stand dort deshalb weiter „… legt sie an“, und nach
dem Abschalten der Postfach-Eingrenzung weiter der Hinweis auf sie. Er wird
jetzt bei jedem Seitenaufbau aus dem aktuellen Zustand gebildet: ohne
Eingrenzung kein Hinweis, mit Eingrenzung und Lese-App „liest die Gruppe über
die eigene DMARC-Lese-App“, ohne Lese-App wie bisher der Weg dorthin.

**Zu tun:** nichts.

---

## v1.12.142 — 2026-11-21 — DMARC aus einer M365-Gruppe: Abruf funktioniert

Der Abruf aus einer Microsoft-365-Gruppe (seit v1.12.138) scheiterte an zwei
Stellen:

* **Unterhaltungen:** Die Abfrage `…/threads` filterte nach Zustelldatum.
  Exchange nimmt dort nur einen Filter auf `IsLocked` an und antwortet sonst mit
  `501 ConversationFilterOther`. Der vorgesehene Ausweichweg griff nur bei 400.
  Das Gateway fragt jetzt ohne Filter ab und prüft das Datum selbst.
* **Anhänge:** `…/posts/{id}/attachments` unterstützt Microsoft mit
  Anwendungsberechtigung nicht (Graph v1.0 „List attachments“, Antwort 403
  `ErrorAccessDenied`). Das Gateway holt die Anhänge jetzt mit
  `$expand=attachments` zusammen mit den Beiträgen, also eine Abfrage je
  Unterhaltung statt einer je Anhang.

Der Abruf aus einem Postfach ist unverändert.

**Zu tun:** nichts. Nach dem Update unter Einstellungen → DMARC „Jetzt abrufen“
klicken, oder auf den nächsten Abruf warten.

---

## v1.12.141 — 2026-11-21 — DMARC aus einer M365-Gruppe trotz Postfach-Eingrenzung

### Neu: DMARC-Lese-App

Mit aktiver Postfach-Eingrenzung (ApplicationAccessPolicy) ließ sich eine
Microsoft-365-Gruppe als DMARC-Ziel nicht lesen: Exchange nimmt Gruppen in die
Eingrenzung nicht auf, und die Eingrenzung gilt für die ganze Gateway-App. Das
Gateway liest die Gruppe in diesem Fall jetzt über eine eigene, kleine App
„… - DMARC-Leser“. Sie hat nur `Group-Conversation.Read.All`, meldet sich mit
demselben Zertifikat an wie die Gateway-App (kein zusätzliches Geheimnis) und
fällt nicht unter die Eingrenzung. Die Gateway-App bleibt eingegrenzt und
bekommt die Gruppenrolle in diesem Fall nicht.

* **Anlegen und Löschen:** Einstellungen → DMARC → „Fehlende Berechtigungen
  erteilen“. Dieselbe Admin-Anmeldung legt die Lese-App an, wenn sie gebraucht
  wird, und löscht sie, sobald sie es nicht mehr wird (anderes Ziel, Eingrenzung
  aus).
* **Prüfung:** Die Tabelle der Berechtigungen zeigt die Zeile „DMARC-Lese-App“,
  gelesen aus einem frischen Token der Lese-App.
* **Zertifikat erneuern:** Das neue Zertifikat geht an die Gateway-App, die
  Pool-Apps und die Lese-App.
* Nach dem Anlegen braucht Entra einige Minuten, bis die Lese-App Tokens
  bekommt; der Abruf sagt das so.

**Zu tun:** nichts. Liest du DMARC-Berichte aus einer Microsoft-365-Gruppe und
ist die Postfach-Eingrenzung aktiv, klicke unter Einstellungen → DMARC auf
„Fehlende Berechtigungen erteilen“.

---

## v1.12.140 — 2026-11-21 — DMARC-Berichte mit aktiver Postfach-Eingrenzung

Ist die Postfach-Eingrenzung der Gateway-App eingeschaltet (ApplicationAccessPolicy
mit RestrictAccess auf die Gruppe „… - App Scope“), liest die App per Graph nur
Postfächer dieser Gruppe. Mit v1.12.138 fehlte das DMARC-Postfach in der Liste,
aus der das Gateway die Gruppe pflegt; der Abruf scheiterte mit HTTP 403, und die
Meldung nannte fälschlich eine fehlende Berechtigung.

* Ein als **Postfach** erkanntes DMARC-Ziel gehört jetzt zur Gruppe „App Scope“.
  Beim Speichern des Ziels zieht das Gateway die Gruppe sofort nach; Exchange
  braucht danach einige Zeit, bis der Zugriff wirkt.
* Eine **Microsoft-365-Gruppe** lässt sich in die Eingrenzung nicht aufnehmen
  (Exchange nimmt GroupMailbox dort nicht an). Die DMARC-Seite sagt das schon
  beim Erkennen des Ziels und nennt den Weg: Nimm im DMARC-Eintrag zusätzlich
  ein geteiltes Postfach als `rua`-Adresse auf (`rua=mailto:…,mailto:…`, DMARC
  erlaubt mehrere) und trag dieses Postfach ein.
* Ein 403 durch die Eingrenzung wird als solcher gemeldet, nicht mehr als
  fehlende Graph-Rolle.

**Zu tun:** nichts. Nutzt du die Eingrenzung und hast schon ein DMARC-Postfach
eingetragen, speichere es unter Einstellungen → DMARC einmal neu.

---

## v1.12.138 — 2026-11-20 — DMARC-Berichte auswerten

### Neu: Einstellungen → DMARC

Empfänger wie Google, Microsoft oder Yahoo schicken täglich Sammelberichte
(RFC 7489) an die `rua=`-Adresse deines DMARC-Eintrags: welche IP-Adressen in
deinem Namen gesendet haben und ob SPF, DKIM und DMARC bestanden. Das Gateway
liest diese Berichte jetzt selbst, alle sechs Stunden, nur lesend und außerhalb
des Mailpfads, und zeigt Domänen, absendende Quellen (mit Rückwärtsnamen) und
Befunde mit Empfehlung:

* **hoch** — Mails haben DMARC nicht bestanden und wurden trotzdem zugestellt
  (Fälschung oder ein eigener Versender ohne SPF/DKIM).
* **mittel** — eine Quelle besteht nur teilweise; DMARC hängt allein an SPF
  (bricht bei Weiterleitung); neben einer gültigen reist eine ungültige
  DKIM-Signatur der eigenen Domäne mit; die Richtlinie steht auf `p=none`.
* **Info** — abgewiesene Fälschungsversuche; `pct` unter 100.

Neue Befunde der Stufen hoch und mittel meldet das Gateway einmal per Mail an
die Verwaltung (abschaltbar unter Einstellungen → Allgemein →
Benachrichtigungen). Der Tagesbericht zeigt die Zeile „DMARC-Berichte“ mit der
Zahl der Berichte und Befunde, sobald ein Ziel eingetragen ist, die Abnahme
einen eigenen Punkt.

Als Ziel taugt ein Postfach (auch ein geteiltes) oder eine
Microsoft-365-Gruppe; das Gateway erkennt die Art selbst. Ein Postfach liest
es mit seinen vorhandenen Rechten. Gruppenpost ist über den Postfachweg nicht
erreichbar; dafür braucht die Gateway-App `Group-Conversation.Read.All`
(Anwendungsrecht, gilt für die Unterhaltungen aller Gruppen und lässt sich
nicht über RBAC for Applications eingrenzen). Das Gateway verlangt es nur,
wenn eine Gruppe eingetragen ist; die Seite bietet „Fehlende Berechtigungen
erteilen“ an.

Berichte sind Fremddaten: XML mit DOCTYPE oder Entitäten wird verworfen, ein
Anhang darf höchstens 10 MB groß sein und entpackt höchstens 50 MB ergeben
(gezählt an den tatsächlich entpackten Bytes), ein ZIP höchstens fünf
Dateien enthalten. Einzelfallberichte (`ruf=`) werden nur gezählt. Berichte
bleiben 90 Tage gespeichert, ausgewertet werden die letzten 30.

**Zu tun:** nichts. Die Auswertung ist freiwillig. Willst du sie nutzen:
Einstellungen → DMARC → die `rua`-Adresse eintragen und speichern; bei einer
Microsoft-365-Gruppe danach „Fehlende Berechtigungen erteilen“.

---

## v1.12.137 — 2026-11-20 — Port 587 hinterließ eine gebrochene DKIM-Signatur; Größenwarnung im Editor zählt wie das Add-in

### Port 587: alte DKIM-Signatur wird entfernt

Exchange signiert eine Mail mit DKIM, bevor sie über den Connector zum Gateway
geht. Nach dem Einfügen der Signatur passt diese DKIM-Signatur nicht mehr; auf
dem Rückweg signiert Exchange am Ausgang neu. Beim Rückweg über SMTP Port 25
entfernt das Gateway die alte Signatur seit v1.8.73. Der Rückweg über Port 587
— in Graph++ für von Exchange aufgeteilte Mails mit internen und externen
Empfängern — reichte sie dagegen durch. Der Empfänger sah zwei
DKIM-Signaturen, eine gültige und eine gebrochene („dkim=pass; fail“), dazu
eine gebrochene ARC-Kette. DMARC bestand weiterhin über die gültige Signatur;
strenge Empfänger können eine gebrochene Signatur trotzdem negativ werten.

Jetzt entfernt auch der 587-Weg die alten DKIM- und ARC-Kopfzeilen, nur im
Kopf; der Inhalt und eine S/MIME-Signatur bleiben unverändert.

### Vorlagen-Editor: Größenwarnung

Seit v1.12.136 gibt das Verfassen-Add-in eingebettete Bilder als Inline-Anhang
mit; für Outlooks Grenze von 30.000 Zeichen zählt nur noch das HTML. Der
Vorlagen-Editor rechnete noch mit Bildern und warnte „zu groß für Outlooks
Signaturbereich“ auch bei Vorlagen, die Outlook längst einfügte.

Editor und Add-in rechnen jetzt an einer Stelle. Die Warnung erscheint nur,
wenn das HTML auch ohne Bilder über der Grenze liegt — dann ist der Text oder
der HTML-Aufbau zu lang, nicht ein Bild. Tragen die eingebetteten Bilder
zusammen mehr als 150 KB, nennt der Editor ihr Gewicht als Hinweis: Diese
Größe trägt jede Mail mit, und „Verkleinern“ im Logo-Baustein spart sie
meist ohne sichtbaren Unterschied.

Die Protokollzeile bei einer zu großen Signatur unterscheidet jetzt, ob die
Bilder mitgezählt wurden (Outlook ohne Inline-Anhänge) oder nicht.

**Zu tun:** nichts.

## v1.12.136 — 2026-11-20 — Verfassen-Add-in: Bilder der Signatur als Inline-Anhang — keine 30.000-Zeichen-Falle mehr

Outlook nimmt eine Signatur, die ein Add-in einsetzt (`setSignatureAsync`),
nur bis 30.000 Zeichen — das ganze HTML, eingebettete Bilder eingeschlossen.
Ein Logo in ordentlicher Qualität verbrauchte davon schnell den größten Teil.
Das Verfassen-Add-in fügte die Signatur dann nicht ein („… ist für Outlook zu
groß – das Gateway fügt sie beim Versand an“); Bilder mussten bis zu
sichtbaren Qualitätsverlusten verkleinert werden, damit die Meldung verschwand.

Jetzt hängt das Add-in eingebettete Bilder als **Inline-Anhang** an — der Weg,
den Microsoft für Bilder in Signaturen beschreibt — und setzt eine schlanke
Signatur, die darauf verweist. Für die Grenze zählt nur noch das HTML ohne
Bilder. Dasselbe Bild wird nicht doppelt angehängt, wenn die Signatur beim
Empfänger- oder Absenderwechsel neu gesetzt wird. Ersetzt das Gateway beim
Versand eine Signatur des Add-ins, entfernt es deren Bilder mit, damit sie
beim Empfänger nicht als lose Anhänge erscheinen.

Outlook-Versionen ohne diese Funktion (Anforderungssatz Mailbox 1.8) bekommen
die Signatur wie bisher mit eingebetteten Bildern.

Das Add-in-Skript lädt Outlook vom Gateway; ein neues Manifest ist nicht nötig.
Das klassische Outlook unter Windows hält eine ältere Fassung des Skripts
allerdings eine Weile im Zwischenspeicher, bis dahin gilt dort noch der alte Weg.

**Zu tun:** nichts.

## v1.12.135 — 2026-11-20 — Baukasten: hochgeladene Bilder werden passend verkleinert

Ein Bild im Baustein *Logo* wurde bisher unverändert eingebettet; über 512 KB
lehnte der Baukasten es ab („Bitte vorher verkleinern“). Ein Logo direkt aus
der Grafikabteilung musste deshalb von Hand verkleinert werden — oft stärker
als nötig, mit sichtbarem Qualitätsverlust. Die Anzeigebreite im Baukasten
verkleinert die Datei nicht.

Jetzt verkleinert der Baukasten das Bild beim Hochladen selbst, im Browser:
* auf etwa die **doppelte Anzeigebreite** (scharf auch auf hochauflösenden
  Bildschirmen), nie größer als das Original;
* Bilder **mit Transparenz als PNG**, sonst als das kleinere aus **JPG** und PNG
  — Fotos werden JPG, flache Grafiken bleiben meist PNG;
* **SVG** wird in ein Pixelbild umgewandelt (Outlook zeigt eingebettete SVG
  nicht), **GIF** bleibt unverändert (eine Animation ginge verloren).

Unter dem Bild steht, was geschah, etwa „Verkleinert: 1.600 × 800 px, 3,7 MB →
300 × 150 px, 18 KB (JPG)“. Ein schon eingebettetes Bild lässt sich mit dem
Knopf **Verkleinern** nachträglich ebenso behandeln. Hochladen geht jetzt bis
15 MB, eingebettet werden höchstens 512 KB.

Wer Logos bisher von Hand stark verkleinert hat, kann das Original jetzt neu
hochladen.

**Zu tun:** nichts.

## v1.12.134 — 2026-11-20 — Portal: Aufbewahrung 30 Tage, „kein Archiv“ erklärt; #enc an interne Empfänger optional normal zustellen

* **Aufbewahrung im Portal:** Die Vorgabe steigt von 14 auf 30 Tage — Empfänger,
  die spät öffnen, finden die Nachricht noch. Einen bereits gespeicherten Wert
  behält deine Installation; ändern unter *Einstellungen → S/MIME → Secure
  Message Portal* (Erweitert).
* **Das Portal ist kein Archiv.** Die Oberfläche und die Funktionsübersicht
  sagen das jetzt ausdrücklich: Die gesendete Mail bleibt in den Gesendeten
  Elementen des Absenders, Antworten aus dem Portal kommen per Mail in sein
  Postfach, und beim ersten Öffnen erhält er eine Lesebestätigung. Die
  Portal-Kopie wird nach der Frist gelöscht.
* **Neu: `#enc` an ausschließlich interne Empfänger normal zustellen**
  (*Einstellungen → S/MIME → Secure Message Portal*, Vorgabe aus). Eigene
  Postfächer haben meist kein Empfängerzertifikat; solche Mails gingen bisher
  ins Portal oder wurden abgewiesen. Eingeschaltet stellt das Gateway sie
  S/MIME-signiert, aber unverschlüsselt zu. Der Schalter greift nur, wenn
  alle Empfänger intern sind — im Umschlag und in An/Cc. Mails mit auch
  externen Empfängern laufen unverändert über Verschlüsselung bzw. Portal,
  weil eine getrennte Zustellung an die internen Empfänger die Mail sonst
  unter Umständen auch unverschlüsselt an die externen brächte.

**Zu tun:** nichts.

## v1.12.132 — 2026-11-20 — Fehlerbehebungen: S/MIME-Erneuerung, Vorlagen-Import, Self-Service, Oberfläche

Behoben sind folgende Fehler aus den Fassungen v1.12.113 bis v1.12.131.

**S/MIME-Erneuerung und Widerruf**
* **Keine zweite Bestellung, solange eine offen ist.** Der tägliche Lauf bestellte
  an jeder Erneuerungsschwelle erneut, solange das alte Zertifikat in Gebrauch
  war — auch wenn eine Bestellung beim Anbieter noch auf Bestätigung wartete
  oder eine CASTLE-Prüfung lief. Bei kostenpflichtigen Anbietern konnte so eine
  zweite Bestellung entstehen. Jetzt prüft der Lauf vorher, ob eine Bestellung
  offen ist. Die Ankündigung wird nach der Bestellung als erledigt markiert und
  nicht wiederholt.
* **Nach einem Widerruf** signiert das Gateway nur noch mit einem neueren, noch
  gültigen Zertifikat desselben Postfachs — nicht mit einem älteren, das bei
  einer früheren Erneuerung schon widerrufen wurde, und nicht mit einem
  abgelaufenen. Ein widerrufenes Zertifikat wird sofort erneuert (ohne
  Ankündigung), nicht erst kurz vor seinem alten Ablaufdatum.
* Der Widerruf vor einer Neuausstellung trifft nur noch das aktuelle Zertifikat
  und nur, wenn es von CASTLE ausgestellt ist.
* Lässt sich nach einem erfolgreichen Widerruf der Vermerk nicht speichern,
  meldet der Knopf einen Fehler statt Erfolg — das Gateway würde sonst weiter
  mit dem widerrufenen Zertifikat signieren.
* Der Link zum Abschalten der Verlängerung gilt nur für das angekündigte
  Zertifikat; nach einem neuen Zertifikat ist er wirkungslos.
* Die Abnahme zählt ältere Einträge mit „benachrichtigen“ als entschieden, wie
  der Erneuerungslauf. Nach einer Sammelbestellung gilt der dabei verwendete
  Anbieter als Bezugsweg.

**Vorlagen importieren**
* Grenzen (200 Dateien, 20 MB) gelten über alle hochgeladenen Dateien
  zusammen, nicht je ZIP; das Entpacken blockiert die Oberfläche nicht mehr.
* Nachrichten an Postfachinhaber (`usermail_…`) lassen sich nicht importieren
  oder per Umbenennen erzeugen. Dateinamen mit Zeilenumbruch werden abgewiesen,
  `default.*` nur umbenannt importiert.
* Überschreiben sichert jetzt HTML, Text und Baukasten-Daten der alten Fassung
  (`.bak`), nicht nur das HTML. Ein zweiter Klick auf „Importieren“ nach Erfolg
  ist gesperrt.

**Self-Service:** Die Vorschauen auf `/self` stehen jetzt in einem abgeschotteten
Rahmen wie im Editor. Bisher wurden sie direkt in die Seite gesetzt; ein
Bild-Ereignis (`onerror`) in einer — etwa importierten — Vorlage hätte dort Code
ausgeführt.

**Oberfläche**
* Werte in Knöpfen (z. B. Postfachadressen auf der Seite S/MIME) werden als
  sicher maskierte Zeichenkette übergeben. Eine gültige Adresse mit Apostroph
  (`o'brien@…`) machte den Knopf bisher funktionslos.
* „Immer dabei“/„Nie dabei“: Ein Postfach aus der jeweils anderen Liste lässt
  sich per Auswahl verschieben (bisher gesperrt). Gemerkte Postfach-Filter
  klappen den Filterbereich auf, damit sie nicht unbemerkt wirken.
* Übersicht: auch RAM, Audit-DB und Mail-Logs mit einheitlichen Einheiten.
* Einstellungen → Exchange lokal: Ein ausstehendes Dienstkonto öffnet den
  Abschnitt *Zugriffsbereich*, damit die Warnung sichtbar ist.
* Einrichtung: Exchange-Connector, S/MIME-Regeln und IMAP-Zugriff lassen sich
  nicht zweimal gleichzeitig anstoßen.

**Zu tun:** nichts.

## v1.12.131 — 2026-11-20 — Übersicht: nur Zeilen, die hier gelten; Spalten richtig benannt; Speicher in GB

* **Zeilen je Funktion.** Die Zeilen zu S/MIME, zu den Korrekturen der
  Add-in-Signatur und zu den Abwesenheitsantworten des Gateways erscheinen nur
  noch, wenn die Funktion genutzt wird (S/MIME an einem Postfach, Outlook-Add-in
  an, Rückweg Graph++) oder im laufenden Jahr schon etwas gezählt wurde. Auf
  einer Anlage ohne diese Funktionen standen sie überall auf 0. Die Schutzzeilen
  („davon Stapel verhindert“ samt Bezugszeile, Fallback, Fehler) bleiben immer.
* **Spalten.** Die Unterzeile nennt die Spalten, wie sie dastehen
  (Heute · 3 Tage · drei Monate · Jahr ab 1. Januar). Die Spalte des Vorjahres
  erscheint nur, wenn es dort Zahlen gibt. Die Jahreszahl enthält auch Monate vor
  den drei gezeigten; daher kann sie größer sein als deren Summe.
* **Graph-Aufrufe.** Der Hinweis unter *Cloud-Aufrufe* erklärt, warum der Graph
  App-Pool mehr Aufrufe zeigt: Er zählt alle Graph-Aufrufe, auch Lese-Abfragen,
  die Tabelle nur die zugestellten Mails.
* **Speicher** in GB statt „15151.6 MB“.

**Zu tun:** nichts.

## v1.12.130 — 2026-11-20 — Warteschlange: aufgegebene Zustellfehler werden nicht mehr als „wird wiederholt“ angezeigt

Konnte eine Mail nicht zugestellt werden, versucht das Gateway es zwei Tage lang
erneut und gibt dann auf. Die Mail bleibt liegen, bis du sie zustellst oder
löschst. Banner und Übersicht sagten aber für alle Zustellfehler „werden
automatisch erneut zugestellt“, auch für Mails, die seit Wochen aufgegeben
waren.

Jetzt unterscheiden beide:
* **Banner:** Wie viele Mails noch automatisch wiederholt werden und wie viele
  aufgegeben sind und auf deine Entscheidung warten.
* **Übersicht → Warteschlange:** die Zahl der aufgegebenen in Klammern.
* **Erweitert → Wartungsmodus → Warteschlange:** Aufgegebene stehen als
  „Zustellfehler · aufgegeben“.

**Zu tun:** Sieh unter *Erweitert → Wartungsmodus* nach, ob aufgegebene Mails
liegen, und stelle sie zu oder lösche sie.

## v1.12.129 — 2026-11-20 — Einstellungen: Basis und Erweitert neu eingeteilt

Ohne den Schalter *Erweiterte Einstellungen* steht jetzt, was im einfachen Fall
zu entscheiden ist. Technische Schalter mit sinnvoller Vorgabe stehen unter
Erweitert. Wirksam bleibt jede Einstellung wie bisher, auch wenn sie gerade
nicht angezeigt wird.

* **Signatur:** In der Basis stehen jetzt *Interne Mails* (Banner und
  Disclaimer), der *Nicht-signieren-Trigger* samt „Der Trigger entfernt“ und
  *Antworten in derselben Kette*. Unter Erweitert: Fallback bei Fehler,
  Loop-Header, Gesendete Elemente, doppelte Signatur überspringen,
  Stacking verhindern, Bildeinbettung, Erkennung fremder Signaturen, interne
  Signatur ohne Add-in und Vorrang, letztes Wort bei Antworten.
* **Allgemein:** Die Meldung *Container-Neustart* steht unter Erweitert. In der
  Karte *Exchange lokal (EWS)* ist der Abschnitt *Zugriffsbereich (Gruppe)*
  zugeklappt, solange kein Domänencontroller eingetragen ist; ein Hinweis aus
  den offenen Aufgaben öffnet ihn.
* **S/MIME:** Die Prüfung gegen Sperrlisten (CRL, Vorgabe an) steht unter
  Erweitert, ebenso Azure Key Vault, solange kein Vault eingetragen ist.

Außerdem: Bricht ein Scanner aus dem Internet eine Verbindung zu Port 80 ab,
schreibt das Gateway dafür keinen vollständigen Fehlerbericht mehr ins
Protokoll, sondern eine Zeile auf Debug-Stufe. Echte Fehler bleiben sichtbar.

**Zu tun:** nichts.

## v1.12.128 — 2026-11-20 — Abnahme schneller; Oberfläche bleibt während Exchange-Abfragen bedienbar

* **Abnahme** (*Einrichtung → Verbindungstest & Abnahme*): Die Punkte werden
  jetzt nebeneinander geprüft statt nacheinander. Zwei davon (Kennung und
  Empfängerbedingung der Transportregeln) bauen je eine PowerShell-Sitzung zu
  Exchange Online auf, rund 15 Sekunden je Sitzung; zusammen machten sie den
  größten Teil der Laufzeit aus. Jetzt bestimmt der langsamste Punkt die Dauer, nicht die Summe.
* **Die Oberfläche stand still**, solange die Abnahme lief, und ebenso beim
  Einrichten des Exchange-Connectors, der S/MIME-Regeln und des IMAP-Zugriffs:
  Diese Schritte warteten auf Exchange, ohne andere Anfragen durchzulassen,
  auch die des Outlook-Add-ins und des Self-Service. Sie laufen jetzt im
  Hintergrund; die übrige Oberfläche bleibt bedienbar.

**Zu tun:** nichts.

## v1.12.127 — 2026-11-20 — S/MIME: Post an ein früheres Zertifikat wird wieder entschlüsselt

Hat ein Postfach mehrere Zertifikate, etwa nach einer Erneuerung, versuchte das
Gateway eingehende verschlüsselte Post nur mit dem Schlüssel des
Standard-Zertifikats zu öffnen. Nach einer Erneuerung ist das das neue. Partner
verschlüsseln aber noch eine Weile an das alte, das sie aus früherer Post
kennen. Solche Mails blieben verschlüsselt. Mit der automatischen Verlängerung
ist das kein Randfall mehr.

Jetzt versucht das Gateway alle Zertifikate des Postfachs mit lokalem Schlüssel,
das Standard-Zertifikat zuerst. Widerrufene zählen mit: Mit einem widerrufenen
Zertifikat wird nicht mehr signiert, an es verschlüsselte Post bleibt lesbar.
Mit Azure Key Vault gilt das für den lokalen Rückfall (`key.pem.bak`).

**Zu tun:** nichts.

## v1.12.126 — 2026-11-20 — Beispielvorlagen zum Importieren

Im Repository liegt unter `contrib/beispielvorlagen/` ein Paket mit neun
Vorlagen, alle im Baukasten bearbeitbar: Klassisch mit Logo, Zwei Spalten,
Kasten mit runden Ecken, Geteiltes Postfach (mit „Anzeigen wenn“), kurze interne
Signatur, Antwort-Signatur, zweisprachige Abwesenheit mit Zeitraum, ein
Kampagnen-Banner und ein Disclaimer. Das Logo ist ein neutraler Platzhalter.
Importieren über *Signaturen → Vorlagen → Importieren …* mit
`beispielvorlagen.zip`; je Vorlage liegt ein Vorschaubild bei.

**Zu tun:** nichts.

## v1.12.125 — 2026-11-20 — S/MIME: CASTLE-Zertifikate widerrufen; widerrufene signieren nicht mehr

**Widerrufen per Knopf.** Auf der Seite *S/MIME* steht bei jedem gültigen
Zertifikat von CASTLE der Knopf **Widerrufen** (nur Admins). Ein Dialog fragt
nach dem Grund (nicht mehr benötigt, durch ein neues ersetzt, Schlüssel
kompromittiert) und weist darauf hin, dass sich ein Widerruf nicht zurücknehmen
lässt. Das Gateway widerruft dann über das ACME-Konto des Postfachs bei CASTLE.
Zertifikate anderer Aussteller widerrufst du weiter beim Aussteller.

**Widerrufen heißt: nicht mehr signieren.** Nach dem Widerruf signiert das
Gateway mit diesem Zertifikat nicht mehr, weder mit dem lokalen Schlüssel noch
über Azure Key Vault. Hat das Postfach ein weiteres gültiges Zertifikat mit
lokalem Schlüssel, signiert es damit. Der Schlüssel des widerrufenen Zertifikats
bleibt liegen: Mails, die an dieses Zertifikat verschlüsselt wurden, lassen sich
weiter öffnen. In der Liste steht das Zertifikat als „Widerrufen“, die
Postfachprüfung meldet, dass kein Signierschlüssel bereitsteht.

Auch der Widerruf, den das Gateway vor jeder Neuausstellung bei CASTLE vornimmt
(dort nötig, sonst scheitert die Ausstellung), geht jetzt diesen Weg und erscheint
in der Liste als „Widerrufen“. Ein schon widerrufenes Zertifikat wird dabei nicht
ein zweites Mal widerrufen.

**Zu tun:** nichts.

## v1.12.124 — 2026-11-20 — Vorlagen importieren/exportieren: Knöpfe in der üblichen Farbe

Die Knöpfe „Importieren“ und „Herunterladen“ in den Dialogen aus v1.12.123 waren
blau, eine Farbe, die Schritten eines Ablaufs vorbehalten ist. Sie sind jetzt
grau wie die übrigen Knöpfe der Seite.

**Zu tun:** nichts.

## v1.12.123 — 2026-11-20 — Vorlagen importieren und exportieren

Unter *Signaturen → Vorlagen* stehen neben „+ Neue Vorlage“ zwei neue Knöpfe,
für Admins und die Rolle Bearbeiter:

* **Importieren …** — ein ZIP (aus „Exportieren“, aus einem Backup oder ein
  Paket mit Beispielvorlagen) oder einzelne Dateien `Name.html`, `Name.txt`,
  `Name.meta.json` hochladen. Zuerst prüft das Gateway das Paket, ohne etwas zu
  speichern, und zeigt je Vorlage Art, Dateien und Zustand. Fehlerhafte Vorlagen
  (ungültige Vorlagensyntax, kaputte Baukasten-Daten, Nachrichten an
  Postfachinhaber) sind nicht wählbar; Dateien in Unterordnern oder mit fremder
  Endung erscheinen als übersprungen, mit Grund.
  **Eine Vorlage gleichen Namens wird nie still überschrieben:** Vorgabe ist
  Umbenennen (mit einem freien Namen vorbelegt). Überschreiben gibt es nur auf
  ausdrückliche Wahl, mit Rückfrage; die bisherige Fassung bleibt als
  `Name.html.bak` liegen. Die Standardvorlage lässt sich nur umbenannt
  importieren.
* **Exportieren …** — Vorlagen auswählen und als ZIP herunterladen, im selben
  Format, das der Import liest.

Grenzen: höchstens 200 Dateien, je Datei 2 MB, zusammen 20 MB (entpackt).

*Backup wiederherstellen* bleibt unverändert: Es nimmt nur vollständige
Sicherungen an und stellt Vorlagen ohne Rückfrage wieder her.

**Zu tun:** nichts.

## v1.12.122 — 2026-11-20 — Postfachliste: Unterstrich in den Auswahlen wieder sichtbar; Beschriftung der Add-in-Auswahl

* **Postfachliste:** Seit v1.12.120 haben die Auswahlen eine feste Höhe, damit eine
  Zeile auf einer Linie steht. Mit dem üblichen Innenabstand blieb darin zu wenig
  Platz für die Schrift: Unterstrich und Unterlängen wurden abgeschnitten, aus
  „Mit_Logo“ wurde scheinbar „Mit Logo“. Der senkrechte Innenabstand entfällt dort.
* **Gruppen-Regeln (schmale Ansicht):** Bei festgelegter, aufgeklappter
  Add-in-Auswahl stand die Beschriftung mittig neben der ganzen Liste statt neben
  ihrer Auswahl. Die Beschriftungen stehen jetzt auf der Grundlinie ihrer Auswahl.

**Zu tun:** nichts.

## v1.12.120 — 2026-11-20 — Postfächer: Auswahlen auf einer Linie, Gruppenknöpfe mit Abstand, Filter bleiben erhalten

* **Postfachliste:** Eine Auswahl mit der Marke „Ausnahme“ darunter machte ihre
  Zelle höher; weil jede Auswahl zellenmittig saß, standen die Auswahlen einer
  Zeile auf zwei Höhen. Jetzt stehen alle Auswahlen einer Zeile oben bündig,
  die Haken für Signatur und S/MIME und der Status auf ihrer Mitte.
* **Interne Gruppen:** Die Tabelle war auf 520 px begrenzt; Anzahl und Knöpfe
  (Regel, Variablen, Umwandeln) brachen untereinander um und berührten sich.
  Die Tabelle nutzt jetzt bis 900 px, die Knöpfe stehen breit auf einer Linie
  und brechen schmal mit Abstand um.
* **Gruppen-Regeln:** Die Add-in-Auswahl steht in der breiten Ansicht in
  derselben Reihe wie Signatur, Banner und Disclaimer statt allein darunter.
* **Erklärtexte** auf der Seite *Postfächer* liefen mal über die ganze Breite,
  mal fest auf 640 px, mit zwei Zeilenhöhen. Jetzt gilt für alle dieselbe Breite
  (höchstens 760 px) und Zeilenhöhe.
* **Filter bleiben erhalten:** Die Einstellungen im Bereich *Filter* (Typ,
  Signatur, S/MIME, nur Ausnahmen, nur ruhende Wahl) überstehen das Neuladen der
  Seite. Gemerkt wird je Browser; der Suchtext bleibt bewusst aussen vor.
* **Einzahl und Mehrzahl** auch in den übrigen Meldungen: Sammelaktionen der
  Postfachliste („1 Zeile gesetzt“), Transportregel-Prüfung unter *Signatur*,
  Zertifikats-Umstellung im Einrichtungsassistenten („1 Secret gelöscht“) und
  Wiederherstellung von Bookings-Adressen.

**Zu tun:** nichts.

## v1.12.118 — 2026-11-20 — Abnahme und Aufgaben: echte Einzahl und Mehrzahl

Befunde in *Abnahme* und im Sammelpunkt *Offene Aufgaben* lauteten etwa
„6 Postfach/Postfächer ohne Entscheidung“, „Vorlage(n)“ oder „1 Schlüsseldatei(en)
liegen im Klartext“. Sie nennen jetzt die passende Form samt Verb („6 Postfächer“,
„1 Schlüsseldatei liegt“). Betroffen waren 13 Texte.

**Zu tun:** nichts.

## v1.12.117 — 2026-11-20 — Personenauswahl: Lücke unter dem Empfängerfeld

Unter *Einstellungen → Benachrichtigung → Empfänger* stand seit v1.12.114 unter
dem Suchfeld eine Lücke von rund 115 px; der Pfeil ▼ hing mitten darin, die
Trefferliste öffnete erst darunter. Die Lücke ist behoben. Die übrigen
Einbaustellen (Verwaltung, Gruppen, Mitglieder) stehen in Zeilen und waren nicht
betroffen.

**Zu tun:** nichts.

## v1.12.116 — 2026-11-20 — Automatische S/MIME-Verlängerung wird angekündigt, mit Link zum Abschalten

Seit v1.12.115 verlängert der tägliche Lauf Zertifikate auch über den Hub und
nach Sammelbestellungen — je nach Anbieter kostenpflichtig. Eine Verlängerung
kommt jetzt nicht mehr unangekündigt:

* Bei der **ersten Erneuerungsschwelle** (Vorgabe: 30 Tage vor Ablauf) wird
  angekündigt statt bestellt; bestellt wird bei der **nächsten** (Vorgabe: 14
  Tage). Die Ankündigung nennt Postfach, Ablaufdatum, Anbieter und den Tag der
  Bestellung und enthält einen Link **„Automatische Verlängerung abschalten“**.
  Der Link öffnet eine Bestätigungsseite (ohne Anmeldung); erst deren Knopf
  schaltet „Automatisch erneuern“ für das Postfach ab — ein Mail-Scanner, der
  Links vorab öffnet, löst nichts aus. Der Link gilt einmal und nur bis zur
  Bestellung.
* **Empfänger:** Hat der Postfachinhaber eingewilligt, dass das Gateway für ihn
  bestellt, geht die Ankündigung an die Verwaltung (Adressen unter
  *Einstellungen → Benachrichtigung*). Sonst an den Postfachinhaber selbst — als
  anpassbare Nachricht „Zertifikat: Verlängerung angekündigt“ unter *Vorlagen*,
  abhängig vom Schalter „Nachrichten an Postfachinhaber“.
* **Neuer Schalter** unter *Einstellungen → Benachrichtigung → Welche Ereignisse*:
  „S/MIME automatische Verlängerung steht bevor“. Ausgeschaltet geht keine
  Ankündigung an die Verwaltung; die Frist bis zur Bestellung bleibt trotzdem.
* Ist nur eine Erneuerungsschwelle eingestellt, bleibt kein Zeitfenster — dann
  wird wie bisher ohne Ankündigung bestellt. Ein Neustart des Gateways zwischen
  Ankündigung und Bestellung verkürzt die Frist nicht.

**Zu tun:** nichts.

---

## v1.12.115 — 2026-11-20 — Automatische S/MIME-Verlängerung über den Hub und nach Sammelbestellung

**Zustimmungsbeleg bei der Verlängerung.** Bestellungen über den Hub (Certum,
SwissSign) tragen den Zeitpunkt, zu dem den Bedingungen der Zertifizierungsstelle
zugestimmt wurde. Die automatische Verlängerung im täglichen Lauf schickte keinen
mit; bei Anbietern mit Bedingungen lehnt die Gegenstelle das ab — die Verlängerung
kam nicht zustande, es blieb bei der Ablaufwarnung. Das Gateway merkt sich jetzt
den Beleg der letzten angenommenen Bestellung je Postfach und Anbieter und
verwendet ihn für die Verlängerung beim selben Anbieter. Ein Wechsel des Anbieters
braucht wie bisher eine neue Zustimmung.

**„Automatisch erneuern“ nach Sammel- und Auto-Bestellung.** Nur der Haken beim
Postfach unter *S/MIME* schaltete die automatische Erneuerung ein; Postfächer aus
der Sammelbestellung oder der automatischen Bestellung beim Aktivieren erneuerte
der tägliche Lauf nie. Diese Bestellungen setzen den Haken jetzt mit (ein bewusst
abgewählter bleibt aus). Postfächer ohne eigenen Bezugsweg nehmen bei gesetztem
Haken den Standardbezugsweg; Einträge, die nur „benachrichtigen“ tragen, bestellen
weiterhin nicht von selbst.

**Einstellungen → Benachrichtigung → Empfänger:** Jede Änderung der Liste (hinzufügen,
entfernen) hängte alle Empfänger noch einmal an — die Anzeige wuchs, gespeichert
wurde aber das Richtige. Das ist behoben.

**Zu tun:** Postfächer, die schon früher so bestellt wurden, werden nicht still
umgestellt — das hieße, ungefragt (je nach Anbieter kostenpflichtige)
Verlängerungen einzuschalten. Der Sammelpunkt oben rechts listet sie unter
„Automatische Erneuerung bestellter Postfächer entscheiden“: unter *S/MIME* beim
Postfach „Automatisch erneuern“ setzen oder bewusst leer lassen und speichern.

---

## v1.12.114 — 2026-11-20 — Personenauswahl überall gleich: statische Gruppen, Benachrichtigung, Verwaltung

Die Personenauswahl aus v1.12.113 ist jetzt ein gemeinsamer Baustein und ersetzt
drei weitere Auswahlfelder:

* **Statische Gruppen → Mitglieder:** statt einer Liste mit einem Kästchen je
  aktiviertem Postfach stehen die Mitglieder oben als Chips (✕ entfernt), darunter
  das Suchfeld. Mitglieder, deren Postfach nicht mehr aktiviert ist, bleiben
  sichtbar und gehen beim Speichern nicht mehr verloren — die alte Liste zeigte
  nur aktivierte Postfächer und schrieb nur die angehakten zurück.
* **Einstellungen → Benachrichtigung → Empfänger** und **Einstellungen →
  Verwaltung → Benutzer suchen:** gleiche Suche (Name und Adresse, Akzente und
  „ue“ für „ü“ egal), gleiche Bedienung. Bei der Verwaltung sucht das Feld nach
  kurzer Tipp-Pause zusätzlich in Entra; ein Fehler dieser Suche steht in der
  Liste. Bereits Eingetragene erscheinen ausgegraut statt gar nicht.

Behoben: In beiden Feldern der Einstellungen übernahm **Enter** keinen Eintrag.

**Zu tun:** nichts.

---

## v1.12.113 — 2026-11-20 — Automatische S/MIME-Erneuerung (CASTLE) lief nicht durch; Vorlage „Standard“; Personenauswahl in dynamischen Gruppen; EWS-Karte nur mit Hybrid-Nutzern

**Automatische Erneuerung über CASTLE.** Der tägliche Lauf startete die
Bestellung, brach die anschließende Abfrage des Postfachs nach der
Challenge-Mail aber sofort wieder ab. Die Bestellung blieb bei „Warte auf Challenge-E-Mail…“ stehen,
die Zeitüberschreitung mit Fehlermeldung an die Verwaltung lief in der
abgebrochenen Aufgabe und kam nie. Weil das Gateway bei CASTLE das bisherige
Zertifikat vor der Neubestellung widerruft, konnte ein Postfach so mit
widerrufenem Zertifikat und ohne neues zurückbleiben. Erneuerungen aus dem
täglichen Lauf laufen jetzt in derselben Schleife wie eine Bestellung aus der
Oberfläche. Bestellungen über den Hub (Certum, SwissSign) waren nicht
betroffen; ihr Stand wird dauerhaft gespeichert und regelmäßig abgefragt.

Hast du Postfächer mit „Automatisch erneuern“ über CASTLE, sieh unter
*S/MIME* nach, ob bei einem Postfach „Warte auf Challenge-E-Mail…“ hängen geblieben ist.
Ein Neustart des Gateways nimmt sie wieder auf; sonst starte die Bestellung beim Postfach unter *S/MIME* neu.

* Die Erneuerungs-Mail an den Postfachinhaber (CASTLE) behauptete, das Gateway
  habe bereits bestellt und es sei nichts zu tun. Sie geht aber nur hinaus, wenn
  das Gateway gerade NICHT bestellt hat (Haken „Automatisch erneuern“ aus oder
  Start gescheitert). Sie sagt jetzt, dass noch nichts beantragt ist und die
  Verwaltung die Erneuerung anstößt.
* „Nächste Erneuerung“ unter *S/MIME* nannte den Tag vor dem Ablauf (kleinste
  Schwelle). Der tägliche Lauf beginnt aber bei der größten (Vorgabe: 30 Tage
  vorher); die Anzeige rechnet jetzt damit.

**Vorlage „Standard“.** Die Standardvorlage heißt in der Oberfläche jetzt
„Standard“ statt „default“ — in allen Auswahllisten, im Vorlagen-Editor, im
Richtlinienergebnis, im Self-Service und im Verfassen-Add-in. Intern und in
gespeicherten Zuordnungen, Richtlinien und Sicherungen bleibt der Schlüssel
`default`; nichts wird umgeschrieben. Die erste Option einer Postfach-Auswahl,
die der Gruppe bzw. der Standardrichtlinie folgt, heißt jetzt „Vorgabe (…)“
statt „Standard (…)“ — sonst stünde dort „Standard (Standard)“. Der Name
„Standard“ lässt sich für eigene Vorlagen nicht mehr neu vergeben (anlegen,
umbenennen, kopieren; Groß-/Kleinschreibung egal).

**Dynamische Gruppen: Personenauswahl.** „Immer dabei“ und „Nie dabei“ im
Regel-Dialog suchen beim Tippen in Name und Adresse der aktivierten Postfächer
(Groß-/Kleinschreibung und Akzente egal, „ue“ findet „ü“) und zeigen Name und
Adresse untereinander. Auswahl per Tipp, Klick oder Pfeiltasten und Enter;
Postfächer, die schon in einer der beiden Listen stehen, sind ausgegraut. Die
bisherige Vorschlagsliste des Browsers zeigte auf Telefonen und in Teams nur
die Adressen.

**Einstellungen: Exchange lokal (EWS) nur mit Hybrid-Nutzern.** Die Karte
*Exchange lokal (EWS)* erscheint nur noch, wenn unter *Postfächer* „Hybrid-Nutzer
einbeziehen“ gesetzt ist — ohne Hybrid-Nutzer wirkt die Anbindung für niemanden.
Eingetragene Werte bleiben gespeichert und erscheinen wieder, sobald der Haken
gesetzt wird. Die EWS-Aufgaben im Sammelpunkt (Zugriffsbereich, Gruppe,
Kontowechsel) entfallen ohne den Haken ebenfalls.

**Zu tun:** Gibt es bei dir eine eigene Vorlage namens „Standard“, benenne sie
um (*Signaturen* → Vorlage öffnen → *Umbenennen*) — sie stünde sonst neben der
Standardvorlage zweimal gleich in jeder Auswahl. Der Sammelpunkt oben rechts
meldet das. Zur CASTLE-Erneuerung siehe oben.

---

## v1.12.112 — 2026-11-19 — Interne Mails ohne Banner und Disclaimer (einstellbar); Gruppenfarben, Variablen-Hilfe, Farbfeld

**Interne Mails.** Signiert das Gateway rein interne Post (interne Signatur oder
„Rein interne Mails auch signieren“), hängte es bisher immer auch Banner und
Disclaimer an. Neu unter *Einstellungen → Signaturen → Interne Mails*: ohne Banner
und Disclaimer (Vorgabe), nur mit Disclaimer, nur mit Banner, oder mit beiden.
Bei internen Antworten in einer Kette bleibt nur, was diese Einstellung UND
„Antworten in derselben Kette“ erlauben. Die Vorschau unter
*Signaturen → Richtlinienergebnis* (Fall *Intern*) zeigt das Ergebnis.
Sollen interne Mails weiter Banner und Disclaimer tragen, stelle dort „Mit
Banner und Disclaimer“ ein.

**Oberfläche:**

* **Postfächer:** Der Farbpunkt vor Gruppennamen (Gruppenliste, Gruppen-Regeln)
  war mit der blassen Hintergrundfarbe des Chips gefüllt — hell kaum, dunkel
  fast gar nicht zu sehen. Er trägt jetzt die Textfarbe der Gruppe. In der
  Gruppenliste steht er wieder neben dem Namensfeld statt in einer eigenen Zeile.
  Farbplatz 3 (Violett) hatte grauen Text und Rahmen und passte nicht zu den
  übrigen; er ist jetzt durchgehend violett, ebenso der Kampagnen-Chip unter
  *Signaturen → Richtlinienergebnis*.
* **Vorlagen-Editor:** Die Kurzhilfe zu den Variablen (`user`, `bearbeiter`,
  `custom_u`, `custom_b`) steht jetzt auch im Baukasten, nicht nur unter
  *Quelltext*. Das Farbfeld eines Textbausteins mit der Farbe „Standard“ bekam
  den Wert „base“ und meldete in der Browser-Konsole eine Warnung; es zeigt jetzt
  die Grundfarbe der Vorlage. Kurze Farbwerte wie `#fff` erscheinen richtig.

**Zu tun:** nichts.

---

## v1.12.110 — 2026-11-19 — Postfächer: kompakte Werkzeugleiste, Festlegung als farbiger Gruppen-Chip; Signaturen: Richtlinienergebnis als eigene Seite

### Postfächer

* **Werkzeugleiste über der Liste:** Über der Postfachliste standen bisher der
  Erklärtext, sechs Filter und sechs Sammelaktionen offen. Auf dem Telefon
  (393 px) lag die erste Postfachzeile dadurch rund 850 px tief, also unter dem
  Bildschirmrand. Jetzt steht dort eine Leiste: Suchfeld, **Filter** und
  **Aktionen**. *Filter* klappt Typ, Signatur, S/MIME, „nur Ausnahmen“ und
  „nur ruhende Wahl“ auf; der Knopf zeigt, wie viele davon greifen
  („Filter (2)“). *Aktionen* enthält alle Sammelaktionen für die sichtbaren
  Zeilen: Signatur/S/MIME für alle an oder aus, Vorlage setzen, Ausnahmen auf
  Standard, ruhende Wahl verwerfen und die Transportregel prüfen. Es ist immer
  nur ein Bereich offen. Der Erklärtext steht eingeklappt unter „Was bewirkt
  die Markierung?“. Bei 393 px beginnt die Liste jetzt bei rund 330 px. Der
  Sprung aus der Aufgabe „Ruhende Postfach-Wahlen“ (`/mailboxes#ruhend`) öffnet
  den Filterbereich mit gesetztem Filter.
* **Festgelegte Auswahl:** Im gesperrten Auswahlfeld steht nur noch der
  wirksame Wert, also der Vorlagenname, ohne „Festgelegt (…)“. Darunter steht
  nur die Quelle: der Name der Gruppe oder „Standardrichtlinie“. Den ganzen
  Satz („Festgelegt durch Gruppe „…““) zeigt der Tooltip. Eine ruhende eigene
  Wahl samt „verwerfen“ steht weiterhin darunter.
* **Gruppenfarben:** Jede interne Gruppe bekommt eine feste Farbe aus acht.
  Sie ergibt sich aus dem Namen, ist also auf jedem Rechner gleich. Die Quelle
  unter einer festgelegten Auswahl erscheint als Chip in dieser Farbe; die
  Standardrichtlinie bekommt einen neutralen Chip. Dieselbe Farbe steht als
  Punkt vor der Gruppe in der Gruppenliste und in den Gruppen-Regeln. Wird
  eine Gruppe umbenannt, kann sich ihre Farbe ändern. Die Add-in-Auswahl
  vereinigt mehrere Gruppen; dort erscheint je Gruppe ein Chip.

### Signaturen

* **Signaturen → Richtlinienergebnis** (neu, `/richtlinienergebnis`, neben der
  *Was-wäre-wenn-Vorschau*): Für ein gewähltes Postfach, auf Wunsch mit der
  Person, die „im Auftrag von“ schreibt, steht je Fall — *Neue Mail*,
  *Antwort in einer Kette, in der das Postfach schon signiert hat*, *Rein
  interne Mail* und *Neue Mail mit #nosig* — das vollständige Ergebnis, das
  das Gateway anhängt: Signatur, Banner (auch aus einer laufenden Kampagne) und
  Disclaimer, gerendert. Jeder Teil trägt seine Herkunft (Standard, Gruppe X,
  Postfach, Kampagne Y; festgeschrieben hervorgehoben). Entfällt etwas, steht
  der Grund dabei: nur für S/MIME freigeschaltet, rein interne Post
  unverändert, #nosig, Banner/Disclaimer laut Einstellung „Antworten in
  derselben Kette“ bzw. „Der Trigger entfernt“. Die Seite trifft dieselbe
  Entscheidung wie der Mailweg; sie ist auch für die Rolle Signatur-Editor
  zugänglich.
* **Vorlagen-Editor:** Die Vorschau heißt wieder „Vorschau“ und zeigt nur die
  bearbeitete Vorlage für das gewählte Postfach und die gewählte schreibende
  Person — ohne Banner und Disclaimer des Postfachs, ohne Fall-Umschalter und
  ohne Herkunftsangaben. Seit v1.12.104 zeigte sie stattdessen das
  Richtlinienergebnis; eine Vorlage, die das gewählte Postfach nicht bekam,
  war dort nur in einem zugeklappten Bereich zu sehen. Der Link
  „Richtlinienergebnis für dieses Postfach ansehen“ öffnet die neue Seite für
  dasselbe Postfach und nennt dort je Fall, ob die bearbeitete Vorlage wirksam
  ist und wenn nicht, warum.

**Zu tun:** nichts.

---

## v1.12.109 — 2026-11-19 — Self-Service: Erklärtext der Antwort-Signatur in der reinen Ansicht

In der reinen Ansicht des Reiters *Antwort-Signatur* (seit v1.12.108) verwies
der Erklärtext auf die Auswahl „— keine —“, die es dort nicht gibt. Der Satz
entfällt in dieser Ansicht.

**Zu tun:** nichts.

---

## v1.12.108 — 2026-11-19 — Self-Service: Antwort-Signatur auch als reine Ansicht

Unter *Self-Service* (`/self`, auch im Knopf-Add-in und im Teams-Tab) erschien
der Reiter *Antwort-Signatur* nur, wenn die Antwort-Signatur wählbar oder
festgeschrieben war. Wirkte eine aus der Standardrichtlinie oder einer
Gruppen-Regel, ohne dass der Nutzer sie wählen durfte, blieb der Reiter ganz
verborgen, und niemand sah, welche Antwort-Signatur gilt. Jetzt erscheint er in
diesem Fall als reine Ansicht: ohne Auswahl und ohne Speichern-Knopf, mit dem
Hinweis „Von deiner Organisation vorgegeben: …“ und der Vorschau. Ohne
Antwort-Signatur bleibt er weg.

**Zu tun:** nichts.

---

## v1.12.107 — 2026-11-19 — Vorschau: aufgeklappte unwirksame Vorlage nicht mehr abgeschnitten; „Antwort-Signatur“ einheitlich

* **Vorschau (Richtlinienergebnis):** Die als unwirksam markierte, bearbeitete
  Vorlage liegt in einem zugeklappten Bereich. Dort hatte die Vorschau beim
  Laden die Höhe 0 gemessen und blieb nach dem Aufklappen bei 60 px stehen;
  der Inhalt war abgeschnitten. Die Vorschau misst jetzt neu, sobald sie
  sichtbar wird oder ihre Breite ändert. Das gilt für jede Signatur-Vorschau.
* **Gruppen-Regeln:** Der Slot hieß dort „Minimalsignatur“, überall sonst
  „Antwort-Signatur“. Jetzt heißt er überall „Antwort-Signatur“.

**Zu tun:** nichts.

---

## v1.12.106 — 2026-11-19 — Eigene Variablen auch für die schreibende Person (custom_u / custom_b)

Eigene Variablen galten bisher nur für den Postfachinhaber. Schreibt jemand
„im Auftrag von“ eines geteilten Postfachs, gab es für die Person zwar
`{{ bearbeiter.* }}`, aber keine eigenen Variablen. Jetzt gibt es jede eigene
Variable zweimal:

* `{{ custom_u.NAME }}` — Wert des Postfachinhabers (wie `user.*`),
* `{{ custom_b.NAME }}` — Wert der schreibenden Person (wie `bearbeiter.*`;
  ohne „im Auftrag von“ ist das der Inhaber selbst).

Gleichwertig ist die lange Schreibweise `{{ user.custom.NAME }}` bzw.
`{{ bearbeiter.custom.NAME }}`; die Vorschlagsliste bietet beide an.

`{{ custom.NAME }}` ist der alte Name für `custom_u.NAME` und gilt weiter;
bestehende Vorlagen rendern unverändert. Unterstrich statt Bindestrich, weil
`custom-b` in Vorlagen eine Subtraktion wäre. Die Werte der Person kommen aus
denselben Quellen wie beim Inhaber (Entra-Feld, Gruppen-Zuweisung,
Benutzer-Override nach ihrer Adresse) — ein eigener „Bearbeiter-Override“ ist
deshalb nicht nötig.

* **Einstellungen → Signaturen** zeigt unter *Alle Variablen* die vier
  Namensräume, alle Benutzerfelder und die eigenen Variablen; jede Zeile einer
  eigenen Variablen nennt ihre Namen `custom_u.…`, `custom_b.…` und den alten.
* **Vorlagen-Editor:** Die Vorschlagsliste bietet `custom_u.` und `custom_b.`
  an (wer `custom.` tippt, bekommt beide). Ein gewählter Vorschlag setzt
  `{{ … }}` selbst, außer der Cursor steht schon in einem offenen `{{` oder
  `{%` — dort bleibt es beim Namen. Die Feldauswahl im Baukasten führt beide
  Gruppen.
* **Import in den Baukasten:** Ein Feld mit eigener Variable (`{{ custom.abt }}`)
  wurde als Benutzerfeld „abt“ gelesen, das der Baukasten nicht kennt — der
  Baustein fiel beim nächsten Speichern weg. Der Import behält jetzt den
  vollen Namen, in allen drei Schreibweisen.

Daneben nennt das Protokoll jetzt auch in der Zeile „Stille Anmeldung per …“
(NAA wie Identitätstoken) die Plattform; bisher stand sie nur in der Zeile des
Identitätstokens.

**Zu tun:** nichts.

---

## v1.12.104 — 2026-11-19 — Vorschau (Richtlinienergebnis) und Was-wäre-wenn-Vorschau; Postfächer nur mit S/MIME ohne Signatur

Es gibt jetzt zwei Vorschauen mit klar getrennter Aufgabe:

* **Vorschau (Richtlinienergebnis)** — rechts im Vorlagen-Editor. Sie zeigt,
  was das gewählte Postfach im Betrieb tatsächlich bekommt, nach
  Standardrichtlinie, Gruppen-Regeln, eigener Wahl und laufenden Kampagnen —
  wie das Richtlinienergebnis bei Gruppenrichtlinien. Über der Vorschau steht
  je Teil die Herkunft („Standard“, „Gruppe Vertrieb“, „Postfach“,
  „Kampagne Sommer“) und ob sie festgeschrieben ist. Umschaltbar sind die Fälle
  *Neue Mail*, *Antwort* (in einer Kette, in der das Postfach schon signiert
  hat) und *Intern* (nur, wenn dem Postfach eine interne Signatur zugeordnet
  ist). Bekommt das Postfach die bearbeitete Vorlage in diesem Fall nicht,
  steht das ausdrücklich da („… bekommt diese Vorlage hier nicht — wirksam ist
  „X“ (Gruppe Vertrieb, festgeschrieben)“), ebenso, wenn eine laufende
  Kampagne einen bearbeiteten Banner ersetzt. Die bearbeitete Vorlage lässt
  sich dann darunter aufklappen, als unwirksam beschriftet.
* **Was-wäre-wenn-Vorschau** — der Reiter unter *Signaturen* (bisher
  „Vorschau“). Dort stellst du Signatur, Banner, Disclaimer und Abwesenheit
  frei zusammen, unabhängig von der Zuordnung. Die Textfassung und der
  HTML-Quelltext zeigen jetzt auch Banner und Disclaimer; die Mail trägt sie
  seit v1.9.142 in beiden Teilen.

Bisher renderte die Editor-Vorschau immer die bearbeitete Vorlage als
Signatur, ob das Postfach sie bekam oder nicht, und hängte Banner und
Disclaimer auch dort an, wo die Mail sie nicht trägt (Antworten nach der
Einstellung *Antworten in derselben Kette*). Die Self-Service-Seite rechnete
die wirksame Vorlage im Browser nach: War die Antwort-Signatur weder wählbar
noch festgeschrieben, hieß es „Keine Antwort-Signatur“, obwohl die Richtlinie
eine lieferte, und Banner und Disclaimer standen unter der Antwort unabhängig
von dieser Einstellung. Mailweg, Editor-Vorschau und Self-Service entscheiden
jetzt mit derselben Funktion.

Zwei Fehler im Mailweg sind behoben:

* **Postfach nur mit S/MIME.** Ein Postfach mit Haken *S/MIME*, aber ohne
  Haken *Signatur*, bekam trotzdem die volle Signatur samt Banner und
  Disclaimer. In der Postfachliste hängen Antwort-, interne Signatur, Banner
  und Disclaimer am Signatur-Haken (ohne ihn ausgegraut). Jetzt hängt das
  Gateway an solche Post nichts an; signiert bzw. verschlüsselt wird sie wie
  bisher. Dieselbe Regel gilt für das Verfassen- und das Knopf-Add-in (sie
  fügen nichts ein) und für den Anhang unter der Abwesenheitsnotiz.
* **Kampagne bei „im Auftrag von“.** Schreibt eine Person für ein geteiltes
  Postfach, entschied eine Kampagne mit Einschränkung auf „Postfächer mit
  Banner aus der Richtlinie“ bzw. „mit eigenem Banner“ nach dem Banner der
  Person, nicht nach dem des geteilten Postfachs. Ein geteiltes Postfach mit
  eigenem Banner bekam so den Kampagnenbanner. Maßgeblich ist jetzt das
  Postfach, dessen Banner es ist.

Unter der Abwesenheitsnotiz zeigt die Self-Service-Vorschau den regulären
Banner, nicht den einer Kampagne — wie die Notiz selbst, die beim Setzen
festgehalten wird.

Daneben:

* **EWS-Zugriffsbereich:** „Befehle anzeigen“ bot nach der Einrichtung weiter
  die Übernahme der Adressen aus der bisherigen festen Liste an, obwohl sie
  längst übernommen waren. Der Schritt entfällt jetzt, bis ein neuer Bestand
  ausgewertet wird.
* **Stille Anmeldung der Add-ins:** Das Protokoll nennt jetzt die Plattform
  (etwa „PC“, „OfficeOnline“, „iOS“) statt „unbekannt“.

**Zu tun:** Postfächer, die bisher nur S/MIME hatten und eine Signatur bekommen
sollen, unter *Postfächer* mit dem Haken „Signatur“ versehen.

---

## v1.12.103 — 2026-11-19 — EWS-Kontowechsel füllt die Gruppe, „wartet“ endet beim ersten Zugriff; Classic-Aufgabenbereich startet nicht mehr zur Anmeldeseite

**Kontowechsel.** Ein neues Dienstkonto wird erst wirksam, wenn „Prüfen“ alle
Punkte besteht, darunter die vollständige Gruppe. Gefüllt wurde die Gruppe aber
nur vom Abgleich. Stand der Schalter „automatisch pflegen“ noch aus, scheiterte
die Prüfung nach den Exchange-Befehlen an „es fehlen N“, obwohl EWS schon ging.
Jetzt nimmt das ausstehende Konto bei „Prüfen“ die fehlenden Mitglieder selbst
auf, mit seiner eigenen Delegation. Es fügt nur hinzu und entfernt nichts. Das
Audit nennt jede Aufnahme.

**„wartet“.** Ein frisch aufgenommenes Mitglied galt pauschal zwei Stunden lang
als „wartet“, weil Exchange die Gruppe verzögert übernimmt. Solange „wartet“ galt, verdeckte es auch echte
Fehler. Die Wartezeit endet jetzt beim ersten erfolgreichen EWS-Zugriff auf das
Postfach. Zwei Stunden bleiben die Obergrenze.

**Knopf-Add-in in Classic Outlook.** Classic Outlook (Windows) zeigt den
Aufgabenbereich in einem eigenen Fenster statt in einem Rahmen. `/self` hielt
sich dort für ein normales Browserfenster und startete nach 1,5 Sekunden
unabhängig von Office. Lud office.js länger, sprang der Aufgabenbereich zur
Anmeldeseite. Erkannt wird der Office-Aufgabenbereich jetzt zusätzlich an dem
Adressparameter `_host_Info`, den Office anhängt. Dann wartet `/self` auf
Office.

**Zu tun:** nichts.

---

## v1.12.102 — 2026-11-19 — Gruppen-Regeln: Vorlagen auf breiten Bildschirmen nebeneinander

Unter *Postfächer → Vorlagenrichtlinien* stand in jeder Gruppen-Regel eine Zeile
je Vorlage (Signatur, Antwort, Intern, Banner, Disclaimer, Abwesenheit, Add-in).
Auf breiten Bildschirmen blieb rechts der größte Teil leer. Ist die Karte breit
genug (ab 760 px), stehen die Auswahlfelder jetzt nebeneinander wie die Spalten
der Postfachliste, die Beschriftung jeweils darüber. Die Add-in-Auswahl mit
ihrer Liste nimmt eine eigene Zeile ein. Schmal bleibt es bei einer Zeile je
Vorlage. Maßgeblich ist die Breite der Karte, nicht die des Fensters.

**Zu tun:** nichts.

---

## v1.12.101 — 2026-11-19 — EWS-Zugriffsbereich: Befehlsvorschau ohne Basis-DN, Mitgliederzahl nach der Einrichtung

Zwei Fehler in der Karte *Einstellungen → Exchange lokal (EWS) →
Zugriffsbereich*:

* **„Befehle anzeigen“ vor der Einrichtung** meldete „Basis-DN fehlt“, obwohl
  das Feld optional ist (leer = aus dem Verzeichnis). Erst „AD-Teil
  einrichten“ las den Wert aus dem RootDSE des Domänencontrollers. Die
  Vorschau liest ihn jetzt ebenso, und zwar anonym. Active Directory gibt den
  RootDSE ohne Anmeldung heraus, Admin-Daten sind dafür nicht nötig.
* **Direkt nach „AD-Teil einrichten“** zeigte die Karte „0 Mitglieder“, obwohl
  die Übernahme aus der bisherigen Liste eben Adressen in die Gruppe
  eingetragen hatte. Die Zahl stammte aus dem letzten Abgleich, und den gab es
  noch nicht. Die Einrichtung misst die Gruppe jetzt gleich mit derselben
  Verbindung, nur lesend, ohne etwas zu ändern.

**Zu tun:** nichts.

---

## v1.12.100 — 2026-11-19 — Spitzenstunde in Ortszeit; DNS-Meldung beim EWS-Zugriffsbereich; Plural „Postfächer“

**Spitzenstunde in Ortszeit.** Die Kachel *Mail-Peak heute* und der
Stundenverlauf der Übersicht rechneten mit der UTC-Stunde des Protokolls
(`mail_log.ts` ist UTC) und mit dem UTC-Kalendertag. In Berlin erschien Post
von 10 Uhr deshalb als „9–10 Uhr“ (im Sommer um zwei Stunden versetzt), und die
Hervorhebung der laufenden Stunde im Verlauf lag neben der Stunde, zu der die
Balken gehörten. Beide gruppieren jetzt nach Stunde und Tag in der
Anzeige-Zeitzone (*Einstellungen → Erweitert → Logging → Log-Zeitzone*, `LOG_TIMEZONE`).
Dasselbe gilt für die Graph-Aufrufzählung je App (Stunde und Tag): Sie nahm die
Uhr des Containers, und die läuft in UTC. Bereits gespeicherte Stundenwerte der
Graph-Aufrufe bleiben in UTC; die neue Zählung beginnt mit dem Update.

Weiterhin in UTC abgegrenzt sind die Tagesfilter des Mail-Protokolls
(Datum, Monat, Jahr). Kurz nach Mitternacht Ortszeit zählt die Übersicht dort
noch zum Vortag.

**EWS-Zugriffsbereich: nicht auflösbarer Domänencontroller.** Ist unter
*Einstellungen → Exchange lokal (EWS) → Zugriffsbereich* ein DC-Name
eingetragen, den das Gateway nicht auflösen kann, meldete die Prüfung nur
„Domänencontroller nicht erreichbar (invalid server address)“ — der Text der
LDAP-Bibliothek nennt DNS nicht. Das Gateway löst den Namen jetzt vorab auf und
sagt, was zu tun ist: die IP-Adresse eintragen (sie muss im Zertifikat des
Domänencontrollers stehen) oder dem DNS-Server des Gateways den Namen bekannt
machen.

**Plural.** An sechs Stellen wurde die Mehrzahl als Endung an „Postfach“
gehängt, sichtbar etwa als „dynamisch: 8 Postfachfächer“ in der Gruppenkarte und
in den Abwesenheits-Hinweisen der Übersicht und des Betriebsbands.

**Zu tun:** nichts.

---

## v1.12.99 — 2026-11-19 — Vorlagenrichtlinien in zwei Ebenen: Gruppen-Regeln schreiben fest

Die Zuweisung der Vorlagen folgt jetzt für **jede** Vorlage derselben Regel —
Signatur, Antwort-, interne Signatur, Banner, Disclaimer, Abwesenheit und
Add-in-Auswahl. Es gibt zwei Ebenen:

1. **Standardrichtlinie** (*Postfächer → Vorlagenrichtlinien*) — gilt für alle,
   niedrigste Priorität.
2. **Benutzerdefinierte Richtlinien** (Gruppen-Regeln darunter) — eine Ebene
   tiefer, mit Vorrang für die Mitglieder ihrer Gruppe.

Für jede Vorlage eines Postfachs greift die Gruppen-Regel, sobald eine passende
Regel diese Vorlage festlegt, sonst die Standardrichtlinie. Ob die greifende
Ebene **festschreibt**, stellst du unter *Einstellungen → Signatur → Erweiterte
Einstellungen → Vorlagenrichtlinien festschreiben* ein:

* **Benutzerdefinierte Richtlinien schreiben fest** — Vorgabe **an**. Die
  Auswahl ist am Postfach und im Self-Service ausgegraut („festgelegt durch
  Gruppe …“).
* **Standardrichtlinien schreiben fest** — Vorgabe **aus**. Die Standardrichtlinie
  ist der Ausgangspunkt („Standard (…)“), jedes Postfach kann abweichen.

Warum Gruppen festschreiben: Eine Gruppen-Regel ist eine bewusste Zuweisung für
eine bestimmte Personengruppe (Marke, Firma, Abteilung). Bisher war sie für
Signatur, Antwort-, interne Signatur und Abwesenheit nur ein Standard, den jede
eigene Wahl still überstimmte — außer jemand setzte an der Regel je Vorlage
*fest*. Banner, Disclaimer und Add-in-Auswahl hingen dagegen am Haken
*Banner/Disclaimer nach Richtlinie* je Postfach. Drei Mechanismen für dieselbe
Frage — jetzt ist es einer.

Ein **Unterbrechen der Vererbung** gibt es nicht mehr: Der Haken
*Banner/Disclaimer nach Richtlinie* (`use_policy`) und die *fest*-Kästchen je
Regel sind entfallen. Wer an einem Postfach selbst wählen soll, darf in keiner
Gruppe mit einer Regel für diese Vorlage sein — oder du schaltest das
Festschreiben der Gruppen-Regeln aus. Banner, Disclaimer und Add-in-Auswahl sind
in der Postfachliste wählbar wie die Signatur („Standard (…)“, eine Vorlage oder
„— kein —“; Add-in: „Standard“ oder „Eigene Auswahl“). Im Self-Service bleiben
wie bisher nur Signatur, Antwort-Signatur und Abwesenheit wählbar.

Eine eigene Wahl unter Sperre **ruht**: Sie bleibt gespeichert und gilt wieder,
sobald die Sperre entfällt. Die Postfachliste zeigt sie unter der Auswahl
(„eigene Wahl … ruht“) mit einem Kästchen *verwerfen*; dazu der Filter *nur
ruhende Wahl* und die Sammelaktion *Ruhende Wahl: Sichtbare verwerfen*. Filter
*nur Ausnahmen* und *Sichtbare auf Standard* erfassen jetzt alle Vorlagen,
*Vorlage für Sichtbare* auch Banner und Disclaimer.

Was beim Update umgestellt wird (Schema v9, im Protokoll je Postfach vermerkt):

* Postfächer **mit** Haken *nach Richtlinie*: Ihre gespeicherten Banner-,
  Disclaimer- und Add-in-Felder galten nicht und werden entfernt — sonst griffen
  sie jetzt als Wahl. Keine Wirkungsänderung.
* Postfächer **ohne** Haken: Ihre eigenen Banner, Disclaimer und Add-in-Auswahl
  bleiben als Wahl; ein leeres Feld wird ausdrücklich „— kein —“ bzw. „nur
  Standardsignatur“. Keine Wirkungsänderung — außer das Postfach liegt in einer
  Gruppe mit Regel für diese Vorlage.
* Die *fest*-Angaben der Gruppen-Regeln entfallen; der neue Schalter schreibt
  alle Gruppen-Regeln fest.

**Was sich wirksam ändert:** Liegt ein Postfach in einer Gruppe, deren Regel eine
Vorlage festlegt, und hatte es dort eine eigene, abweichende Wahl, die bisher galt
(Signatur usw. ohne *fest* an der Regel; Banner, Disclaimer, Add-in bei
abgeschaltetem Haken), gilt ab jetzt der Wert der Gruppe; die Wahl ruht.

**Zu tun:** Sind Postfächer davon betroffen, steht unter den offenen Aufgaben
*Ruhende Postfach-Wahlen nach der Richtlinien-Umstellung prüfen*. Öffne
*Postfächer* mit dem Filter *nur ruhende Wahl* und entscheide je Postfach:
Wahl verwerfen (Kästchen *verwerfen*, dann *Speichern*), das Postfach aus der
Gruppe nehmen bzw. die Regel anpassen — oder, wenn eigene Wahlen allgemein
Vorrang behalten sollen, *Benutzerdefinierte Richtlinien schreiben fest*
ausschalten. Sonst nichts.

---

## v1.12.98 — 2026-11-19 — Dynamische interne Gruppen

Interne Gruppen (*Postfächer → Interne Gruppen*) können jetzt **dynamisch** sein:
Die Mitglieder ergeben sich aus einer Regel statt aus einer Auswahl von Hand. Bei
hunderten Postfächern war das Anhaken mühsam und veraltete mit jedem Abteilungswechsel.

**Die Regel.** Bedingungen auf Entra-Attribute — dieselben Felder wie bei den eigenen
Signaturvariablen (Abteilung, Stadt, Erweiterungsattribute 1–15, Telefon …) — und auf
Gateway-Felder (Postfachtyp, Hybrid-Nutzer, Domäne der Adresse, Signatur aktiv, S/MIME
aktiv). Vergleiche: *ist*, *ist nicht*, *enthält*, *beginnt mit*, *endet mit*, *ist leer*,
*ist nicht leer*, *ist eine von*; Groß-/Kleinschreibung zählt nicht, Werte werden
getrimmt. Verknüpft wird mit *alle*/*mindestens eine*, in höchstens zwei Ebenen
(Wurzel und Untergruppen). Eine Regel ohne Bedingung trifft niemanden — eine frisch
angelegte dynamische Gruppe nimmt also nicht versehentlich alle Postfächer auf. Je
Gruppe gibt es dazu *immer dabei* und *nie dabei*; *nie* schlägt Regel und *immer*.
Gruppen in Gruppen gibt es nicht.

**Woher die Werte kommen.** Nicht je Mail aus Entra, sondern aus einem Schnappschuss:
Das Gateway liest stündlich alle Nutzer des Tenants in Seiten zu 999 (`GET /users`,
dasselbe Recht `User.Read.All` wie für die Signaturvariablen) und behält nur die, die
zu einem aktivierten Postfach gehören. Die Zahl der Abrufe hängt damit an der
Nutzerzahl, nicht an der Zahl der Postfächer (2 000 Nutzer: 3 Abrufe statt 700
Einzelabfragen). Der Profilspeicher der Signaturen wird dabei mit denselben Daten
gefüllt, sodass Gruppe und Signatur dieselben Werte sehen. Der letzte gute Stand liegt
in `data/entra_schnappschuss.json` (Rechte 600, enthält Profildaten) und übersteht
Neustarts. Scheitert ein Abruf — auch nur eine Seite —, bleibt der alte Stand; keine
Gruppe wird geleert. Postfächer ohne Entra-Eintrag (etwa Hybrid-Nutzer ohne Objekt)
behalten ihre Gateway-Felder, ihre Entra-Felder gelten als leer. Neue Postfächer ohne
Eintrag lösen nach dem Speichern der Postfachliste ein Einlesen im Hintergrund aus.
Ist der Stand älter als 24 Stunden, erscheint die Aufgabe *Entra für dynamische
Gruppen neu einlesen*.

**Nichts unter dem Radar.** Jede Änderung der Mitglieder — durch eine geänderte Regel,
geänderte Attribute oder die Postfachliste — steht mit Grund im Audit (Aktion
`dyn_gruppe_mitglieder`, etwa „Regel gespeichert von …: +3 (…); −1 (…)“). Die
Gruppenkarte zeigt Stand des Schnappschusses, „zuletzt neu berechnet“ und die letzten
Änderungen.

**Regel-Editor** mit Live-Vorschau: Während der Eingabe wertet das Gateway die noch
nicht gespeicherte Regel gegen den Schnappschuss aus — Zahl der Mitglieder, die ersten
200 (filterbar), „+N neu, −M fallen raus“ gegenüber dem gespeicherten Stand und je
Mitglied *Warum?* (welche Bedingungen griffen, oder *immer dabei*). Knopf *Entra neu
einlesen* im Editor. Statische Gruppen bleiben; *In dynamische umwandeln* übernimmt die
bisherigen Mitglieder als *immer dabei*, *In statische umwandeln* schreibt die
aktuellen Mitglieder fest.

Alle Leser der Gruppen (Gruppen-Regeln samt *fest*, Gruppen-Variablen, Banner-Kampagnen,
Self-Service-Freigaben) bekommen die berechneten Mitglieder über denselben Weg wie
bisher und gelten für dynamische Gruppen unverändert. Das Ergebnis wird gemerkt und nur
neu berechnet, wenn sich Schnappschuss, Regeln oder die Postfachliste geändert haben.

**Zu tun:** nichts. Das Recht `User.Read.All` hat die App bereits für die
Signaturvariablen.

---

## v1.12.97 — 2026-11-19 — Verfassen-Aufgabenbereich meldet sich still an

Beim Verfassen öffnet der Knopf des Add-ins einen eigenen Aufgabenbereich
(Signatur auswählen und einfügen). Der meldete sich bisher nur über das
Office-Anmeldefenster an („Jetzt anmelden“) — als einzige Seite des Add-ins, seit
v1.12.95 der Aufgabenbereich *Signatur & Abwesenheit* still anmeldet.

Jetzt gilt dort derselbe Ablauf, mit demselben Baustein und demselben Endpunkt:

1. **NAA**: Outlook reicht das angemeldete Konto durch, kein Fenster.
2. Für Konten auf **Exchange lokal** das **Exchange-Identitätstoken** — geprüft
   gegen dieselbe Zielgruppe (die Adresse dieses Aufgabenbereichs aus dem Manifest
   des Knopf-Add-ins), ausgestellt wird nur eine Self-Service-Sitzung für genau
   das Postfach aus dem Token.
3. Erst wenn beides scheitert, erscheint wie bisher „Jetzt anmelden“.

Der stille Versuch läuft je Öffnen des Aufgabenbereichs einmal: ohne gespeicherte
Anmeldung gleich beim Start, sonst beim ersten „nicht angemeldet“ eines Abrufs
(etwa wenn die gespeicherte Anmeldung abgelaufen ist). *Erneut versuchen* startet
keinen zweiten stillen Versuch, und nach *Abmelden* meldet sich der
Aufgabenbereich nicht still wieder an. Die NAA-Angaben für beide Aufgabenbereiche
stammen jetzt aus einer gemeinsamen Quelle.

Die still ausgestellte Sitzung hat die Self-Service-Rolle — für diesen
Aufgabenbereich genügt sie: Vorlagenliste, Signatur und Fehlermeldung ans
Gateway gelten ohnehin nur für das eigene Postfach. Wie in v1.12.95 setzt sie
voraus, dass der Self-Service freigeschaltet und das Postfach im Gateway
aktiviert ist; sonst bleibt es beim Anmeldefenster.

Manifest und Entra-Registrierung bleiben unverändert (die NAA-Umleitung für
diese Adresse ist seit dem Verfassen-Add-in eingetragen).

**Zu tun:** nichts.

---

## v1.12.96 — 2026-11-19 — EWS-Dienstkonto: neues Konto erst nach bestandener Prüfung wirksam

Legte *Exchange lokal (EWS) → Zugriffsbereich → AD-Teil einrichten* ein **neues**
Dienstkonto an, ersetzte das Gateway sofort Konto und Kennwort der EWS-Anbindung —
bevor Scope und Rollenzuweisung in der Exchange-Verwaltungsshell bestanden. Bis
dahin hat das neue Konto keine *ApplicationImpersonation*; EWS fiel damit für
**alle** Hybrid-Nutzer aus (Abwesenheit, Zertifikatsbezug, OWA-Signatur,
Add-in-Bezug), auch für die, die mit dem bisherigen Konto liefen.

Jetzt gilt:

* Gibt es schon ein Dienstkonto, bleibt das neue **ausstehend**. Das Gateway
  arbeitet mit dem bisherigen weiter; die Karte zeigt „Neues Dienstkonto … wartet
  auf die Exchange-Befehle und ‚Prüfen‘ — bis dahin arbeitet das Gateway mit …“,
  und unter den offenen Aufgaben steht *Neues EWS-Dienstkonto prüfen oder verwerfen*.
* **Prüfen** testet mit den Zugangsdaten des neuen Kontos — Delegation an der
  Gruppe und eine EWS-Probe auf ein Mitglied. Erst wenn jeder Punkt besteht, wird
  das neue Konto wirksam (Eintrag im Audit: „Dienstkonto gewechselt von … auf …“),
  und die Hybrid-Nutzer werden neu geprüft. Scheitert ein Punkt, bleibt das
  bisherige Konto, und der Punkt *Kontowechsel* nennt den Grund. Eine gescheiterte
  Probe mit dem neuen Konto löst keine Ausfallsperre für das bisherige aus.
* **Ausstehendes Konto verwerfen** löscht die Zugangsdaten des neuen Kontos; das
  Konto im AD bleibt bestehen — entferne es dort, wenn du es nicht brauchst.
* Ohne bisheriges Konto (Ersteinrichtung) gilt das neue wie bisher sofort.
* Das Gruppenpflegen per LDAPS nutzt während des Wechsels das neue Konto — ihm hat
  die Einrichtung die Delegation an der Gruppe erteilt.

Außerdem: Scheitert LDAPS an der TLS-Prüfung (etwa an einem selbstsignierten
Zertifikat des Domänencontrollers), nennt die Meldung jetzt den Domänencontroller
statt des Exchange-Zertifikats und verweist auf *Eigene CA*. Die Karte nennt diesen
Schritt vor *AD-Teil einrichten*.

**Zu tun:** nichts.

---

## v1.12.95 — 2026-11-19 — Add-in-Aufgabenbereich meldet sich still an

Der Knopf *Signatur & Abwesenheit* (ohne Abwesenheiten: *Signatur*) öffnet in
Outlook den Aufgabenbereich mit deinen Self-Service-Einstellungen. Bisher verlangte er dort eine Anmeldung über
das Office-Anmeldefenster; still ging es nur im Teams-/Outlook-Tab. Die Seite
ist für Aufgabenbereich und Tab dieselbe, bekam die Angaben für die stille
Anmeldung aber nur im Tab.

Jetzt meldet sich auch der Aufgabenbereich zuerst still an, auf demselben Weg
wie das Verfassen-Add-in:

1. **NAA** (Nested App Authentication): Outlook reicht das angemeldete Konto
   durch, kein Fenster.
2. Für Konten auf **Exchange lokal** (Hybrid-Nutzer), für die es kein NAA gibt:
   das **Exchange-Identitätstoken** von Outlook. Das Gateway prüft es wie beim
   Verfassen-Add-in (Signatur gegen die eingetragene lokale Exchange, Zeiten,
   Zielgruppe) und stellt eine Self-Service-Sitzung nur für genau das Postfach
   aus, das das Token nennt — und nur für Hybrid-Nutzer, die das Gateway
   betreut. Ein Token des Verfassen-Add-ins gilt hier nicht; die Zielgruppe ist
   die Adresse aus dem Manifest des Knopf-Add-ins. Konten in Exchange Online
   nehmen diesen Weg nie (Microsoft hat die Exchange-Online-Tokens abgeschaltet).
3. Erst wenn beides scheitert, kommt wie bisher das Anmeldefenster. Der stille
   Versuch läuft je Öffnen des Aufgabenbereichs genau einmal.

Der Ablauf steht in **einem** Baustein, den Aufgabenbereich, Tab und
Verfassen-Add-in gemeinsam nutzen. Für das Verfassen-Add-in ändert sich dabei
eine Kleinigkeit: Meldet Outlook ein Konto ausdrücklich als Exchange lokal
(Kontoart `enterprise`), führt jetzt jeder NAA-Fehler zum Identitätstoken, nicht
nur `crypto_nonexistent` — NAA gibt es für solche Konten laut Microsoft
grundsätzlich nicht. Meldet Outlook NAA als nicht verfügbar, entfällt der
vergebliche NAA-Versuch.

Manifest und Entra-Registrierung bleiben unverändert: Der Aufgabenbereich liegt
unter derselben Adresse wie das Verfassen-Add-in, und dafür ist die
NAA-Umleitung bereits eingetragen (Prüfung unter *Anmeldeprüfung* bzw. Abnahme).

**Zu tun:** nichts.

---

## v1.12.94 — 2026-11-19 — EWS-Karte: technische Felder ohne Autokorrektur

Die neuen Felder der Karte *Exchange lokal (EWS) → Zugriffsbereich* (Domänencontroller,
Basis-DN, Ablage, Gruppe, Dienstkonto, Admin-Konto) schalten Großschreibung am
Wortanfang, Autokorrektur und Rechtschreibprüfung aus. Auf Tablets und Telefonen
machte die Tastatur sonst aus `dc01.contoso.com` ein `Dc01.contoso.com`.

**Zu tun:** nichts.

---

## v1.12.93 — 2026-11-19 — EWS-Karte auf dem Telefon

In der Karte *Exchange lokal (EWS)* ragte auf schmalen Bildschirmen (bis 600 px)
das Feld *Bisherige Zuweisung* über den Rand: Der Befehl darin ist lang, und die
Spalte nahm seine volle Breite an, statt ihn in sich rollen zu lassen. Die Spalte
ist jetzt auf die Zeilenbreite begrenzt.

**Zu tun:** nichts.

---

## v1.12.92 — 2026-11-19 — Exchange lokal: Zugriffsbereich des EWS-Dienstkontos als Gruppe

Für Hybrid-Nutzer spricht das Gateway per EWS mit einem Dienstkonto, das über
*ApplicationImpersonation* die Postfächer übernimmt. Welche, legt in der lokalen
Exchange ein Management Scope fest. Bisher legtest du Konto, Scope und
Rollenzuweisung von Hand an; ein neuer Hybrid-Nutzer außerhalb des Scopes
scheiterte mit `ErrorImpersonateUserDenied`, bis du den Scope erweitert hattest.

Neu unter **Einstellungen → Exchange lokal (EWS) → Zugriffsbereich (Gruppe)**:

* **Einrichtung:** Das Gateway legt per LDAPS (Port 636) im AD an, was es kann —
  auf Wunsch das Dienstkonto (zufälliges Kennwort mit 32 Zeichen, läuft nicht ab;
  Konto und Kennwort trägt es selbst in die Anbindung ein), eine universelle
  Sicherheitsgruppe ohne Mailadresse und für das Dienstkonto das Recht, **nur das
  Attribut `member` genau dieser Gruppe** zu schreiben. Die Admin-Anmeldung dafür
  gibst du einmal ein; sie wird weder gespeichert noch protokolliert, auch nicht in
  Fehlermeldungen. Ein vorhandenes Konto gleichen Namens bricht die Einrichtung ab,
  statt sein Kennwort zu ersetzen; eine vorhandene Gruppe wird nur übernommen,
  wenn sie eine universelle Sicherheitsgruppe ohne Mailadresse ist.
* **Exchange-Teil als Befehle:** Scope (`-RecipientRestrictionFilter "MemberOfGroup
  -eq '<DN der Gruppe>'"`) und Rollenzuweisung (`-CustomRecipientWriteScope`)
  brauchen die Exchange-Verwaltungsshell der lokalen Organisation. Sie läuft über
  WinRM/WSMan, und das gibt es für PowerShell unter Linux nicht (Microsoft:
  „WSMan remoting isn't supported on non-Windows platforms“). Die Karte zeigt die
  Befehle zum Kopieren; danach prüft **„Prüfen“** Gruppe, Delegation, Mitglieder
  und per EWS den Zugriff auf ein Mitglied. Wer alles selbst ausführen will,
  bekommt mit „Befehle anzeigen“ die vollständige Liste — dieselbe, die die
  Einrichtung ausführt.
* **Bestand:** Hat das Dienstkonto schon eine Zuweisung, etwa mit einer festen
  Adressliste als Scope, wertet die Karte die Ausgabe eines Lesebefehls aus. Die
  Adressen der Liste kommen in die Gruppe; die alte Zuweisung samt Scope steht nur
  dann in den Befehlen, wenn du das Entfernen ausdrücklich ankreuzt — auszuführen
  erst nach erfolgreicher Prüfung.
* **Pflege:** Soll sind die Hybrid-Nutzer mit Signatur oder S/MIME. Mit dem neuen
  Schalter **„Mitglieder automatisch pflegen“** (Vorgabe aus) gleicht das Gateway
  beim Speichern der Postfachliste und stündlich ab: aufnehmen beim Aktivieren,
  entfernen, wenn beides abgeschaltet ist. Ausgeschaltet misst es nur. Eine
  Abweichung erscheint als Aufgabe „Gruppe des EWS-Dienstkontos abgleichen“;
  „Jetzt abgleichen“ ändert die Mitglieder auch bei ausgeschaltetem Schalter.
  Jede Änderung (Konto, Gruppe, Delegation, Mitglied hinzu/weg) steht im
  Protokoll und unter Betrieb → Audit; die Karte zeigt Gruppe, Mitgliederzahl,
  letzten Abgleich und die letzten Änderungen.
* **Ausbreitung:** Exchange übernimmt Gruppenänderungen für Impersonation
  verzögert. Ein frisch aufgenommenes Mitglied gilt zwei Stunden lang als
  „wartet“; eine Ablehnung in dieser Zeit ist in der Postfachprüfung eine Warnung
  und löst die Aufgabe „EWS-Zugriff auf Hybrid-Postfächer erweitern“ nicht aus.

Zu bedenken: Das Recht, die Gruppe zu pflegen, heißt auch, dass das Gateway
jedes Postfach der lokalen Organisation in den Bereich legen kann. Der Scope
begrenzt, was es tut, nicht, was es könnte — deshalb ist jede Änderung im Audit.

Neue Abhängigkeit: `ldap3` 2.9.1 (mit `pyasn1`), nur bei eingerichtetem
Zugriffsbereich geladen.

**Zu tun:** nichts zwingend. Willst du den Bereich künftig vom Gateway pflegen
lassen: *Einstellungen → Exchange lokal (EWS) → Zugriffsbereich (Gruppe)* —
Domänencontroller eintragen, speichern, unter *Einrichtung* „AD-Teil
einrichten“, die angezeigten Exchange-Befehle ausführen, dann „Prüfen“.

---

## v1.12.91 — 2026-11-19 — Postfachliste: Ausnahmen sichtbar, Haken „Banner/Disclaimer nach Richtlinie“

**Haken umbenannt.** Die Spalte *Vorlagen-Richtlinien* der Postfach-Tabelle
heißt jetzt **Banner/Disclaimer nach Richtlinie** (Zusatz: „auch
Add-in-Auswahl“). Seit v1.9.113 steuert der Haken nur noch Banner, Disclaimer
und die Add-in-Auswahl; Signatur, Antwort-, interne Signatur und Abwesenheit
wählt jedes Postfach unabhängig davon. Der alte Name klang nach allen Vorlagen
und legte nahe, die Auswahlfelder daneben seien bei gesetztem Haken
wirkungslos. Kopfzeile, Tooltip und die Erläuterungen unter
*Vorlagenrichtlinien* sind angeglichen. Gespeichert wird weiter dasselbe Feld
(`use_policy`) — an deinen Einträgen ändert sich nichts.

**Ausnahmen markiert.** „Standard (X)“ (das Postfach folgt Gruppe bzw.
globalem Standard und wandert mit, wenn du ihn änderst) und eine bewusst
gewählte Vorlage X sahen in der Zeile fast gleich aus. Weicht ein Postfach bei
Signatur, Antwort-, interner Signatur oder Abwesenheit vom Standard ab — auch
mit „— keine —“ —, trägt die Auswahl jetzt die Marke **Ausnahme**. Die Marke
folgt jeder Änderung sofort, auch vor dem Speichern. Eine von einer
Gruppen-Regel *fest* vorgegebene Vorlage ist keine Ausnahme; dort zeigt die
Zeile weiter „festgelegt durch …“.

**Filter „nur Ausnahmen“** in der Filterzeile: zeigt nur Postfächer mit
mindestens einer Ausnahme.

**Sammelaktion „Ausnahmen: Sichtbare auf Standard“:** setzt in allen
sichtbaren Zeilen die vier Wahl-Vorlagen auf „Standard“ und meldet, wie viele
Vorlagen in wie vielen Zeilen das waren. Festgelegte Vorlagen überspringt
sie. Wie bei den übrigen Sammelaktionen gilt das erst nach **Speichern**.
Zusammen mit dem Filter räumst du so gezielt die Ausnahmen auf, etwa vor
einer Umstellung der Standards.

**Self-Service: Gruppen als Kästchen, Stand statt Vorgabe.** Die Gruppen, die
im Self-Service Vorlagen wählen dürfen, wählst du jetzt per Kästchen je
interner Gruppe statt im Mehrfach-Auswahlfeld (dort ging mit einem Klick ohne
Strg die bisherige Auswahl verloren, und gespeichert wurde sofort). Gespeichert
wird weiter sofort. Darunter steht, was **gerade** gilt: „Derzeit dürfen
wählen: … — Kategorien: …“ bzw. „Derzeit darf niemand Vorlagen wählen.“ —
mitgezählt sind einzeln per `self_templates` freigeschaltete Postfächer, und
die Zeile sagt, wenn keine Kategorie gewählt oder der Self-Service
ausgeschaltet ist. Bisher stand dort nur die Vorgabe („Standardmäßig können
Nutzer … nicht“), auch wenn längst Gruppen freigeschaltet waren. Neu im
Hinweis: Eine von einer Gruppen-Regel *fest* vorgegebene Vorlage ist im
Self-Service nie wählbar.

**Zu tun:** nichts.

---

## v1.12.90 — 2026-11-19 — Gruppen-Regeln: alle Vorlagen in einer Regel, je Vorlage „fest“

Unter **Postfächer → Vorlagenrichtlinien → Benutzerdefinierte Richtlinien** legt eine Regel
für ihre Gruppe jetzt alle Vorlagen auf einmal fest: Signatur, Antwort-,
interne Signatur, Abwesenheit, Banner, Disclaimer und die Add-in-Auswahl. Jede
Regel ist eine Karte; je Vorlage wählst du *— nicht festgelegt —* (die Regel
sagt dazu nichts), *— keine —* oder eine Vorlage. Mit den Pfeilen änderst du
die Reihenfolge — je Vorlage gilt die erste passende Regel, die sie festlegt.

**Neu: „fest“** für Signatur, Antwort-, interne Signatur und Abwesenheit. Bisher
war ein Gruppenwert nur ein Standard: Wählte ein Postfach selbst (im
Self-Service oder in der Postfachliste), galt diese Wahl. Das passt zu
Ausnahmen je Postfach, nicht aber zu einer Markenvorgabe, die für eine ganze
Gruppe verbindlich sein soll. Ist eine Vorlage *fest*, gilt der Gruppenwert
auch gegen eine eigene Wahl:

* **Self-Service** zeigt statt der Auswahl „Von deiner Organisation
  festgelegt: …“ und nimmt für diese Vorlage nichts an.
* **Postfachliste**: Die Auswahl ist gesperrt und zeigt den Gruppenwert samt
  Gruppe; die Sammelauswahl überspringt solche Zeilen. Speichern lässt den
  Eintrag für diese Vorlage unverändert.
* **Gateway und Verfassen-Add-in** fügen die festgelegte Vorlage ein.
* Eine schon getroffene eigene Wahl **ruht**: Sie bleibt gespeichert, die
  Postfachliste zeigt „eigene Wahl … ruht“, und sie gilt wieder, sobald *fest*
  entfällt. Der Haken *Vorlagen-Richtlinien* eines Postfachs hebt
  *fest* nicht auf — er steuert weiterhin nur Banner, Disclaimer und
  Add-in-Auswahl.
* Entscheidend ist die Regel, die für die Vorlage greift: Legt eine frühere
  Regel dieselbe Vorlage ohne *fest* fest, ist sie nicht gesperrt.

Die **Add-in-Auswahl** bleibt davon unabhängig: Sie legt fest, welche Vorlagen
im Knopf-Add-in zur Wahl stehen, und gilt wie bisher vereinigt über alle
Gruppen eines Postfachs. Eine festgeschriebene Signatur schränkt sie nicht ein.

**Umstellung beim Start:** Die bisherigen Regeln (eine Regel je Vorlage) werden
in das neue Format übernommen. Aufeinanderfolgende Regeln derselben Gruppe
werden zu einer zusammengefasst; legte eine spätere davon eine Vorlage fest,
die eine frühere schon festlegte, war sie nie wirksam und entfällt (das
Protokoll nennt sie). *fest* ist anfangs bei keiner Regel gesetzt — die Wirkung
ändert sich durch das Update nicht. Eine ältere Sicherung mit Regeln im alten
Format wird beim Zurückspielen weiterhin richtig gelesen.

**Übersicht → Zertifikate:** Die Ablaufzeile des TLS-Zertifikats nutzt jetzt die
Farben der Palette. Vorher stand sie in den Farbnamen „green/orange/red“, die der
Dunkelmodus nicht umschaltet; das Grün war dort kaum lesbar.

**Zu tun:** nichts.

---

## v1.12.88 — 2026-11-18 — Tabellen auf dem Telefon: kleine Mindestbreite

Die Tabellen *Standards und Richtlinien* und *Übersicht → Zertifikate* haben
eine kleine Mindestbreite (300 bzw. 320 px), die auch auf einem 393-px-Bildschirm
Platz hat; breitere Inhalte rollen statt sich zusammenzuquetschen.

**Zu tun:** nichts.

---

## v1.12.87 — 2026-11-18 — Nachbesserungen: Telefonansicht, Texte, Fassung des Knopf-Add-ins

* **Einrichtung → Outlook Add-in → Knopf** zeigt jetzt wie das Verfassen-Add-in
  die Fassung des Manifests. Bisher stand die Soll-Fassung nur in der Aufgabe.
* **Aufgabe „EWS-Zugriff …“:** Bei einem einzelnen Postfach spricht der Text
  von diesem Postfach, statt „1 Postfach/Postfächern“ zu schreiben.
* **Postfächer → Standards und Richtlinien** auf dem Telefon (bis 600 px): Die
  erklärende Spalte „Gilt für“ entfällt dort, sie brach Wort für Wort um. Die
  Auswahlfelder nehmen die Zellbreite und werden nicht mehr abgeschnitten.
* **Übersicht → Zertifikate** auf dem Telefon: Das Ablaufdatum bricht um,
  statt abgeschnitten zu werden.
* **Übersicht → System:** Die geschäftigste Stunde steht als „9–10 Uhr“ statt
  „9:xx Uhr“, was wie ein nicht ersetzter Platzhalter aussah. Ebenso in den
  Aufrufzahlen des App-Pools.

**Zu tun:** nichts.

---

## v1.12.85 — 2026-11-18 — Aufgabe für veraltetes Knopf-Add-in, kompaktere Übersicht

**Knopf-Add-in als Aufgabe:** Lieferte Exchange den Postfächern noch eine ältere
Fassung des Knopf-Add-ins („Signatur und Abwesenheit“), erschien das nur als
Warnung in der Prüfung des einzelnen Postfachs. Eine Aufgabe gab es bisher nur
für das Verfassen-Add-in. Beide Add-ins teilen jetzt dieselbe Prüfung, und für
jedes gibt es eine eigene Aufgabe im Sammelpunkt oben rechts. Die Aufgabe für
das Knopf-Add-in führt zu *Einrichtung → Outlook Add-in → Knopf*. Das
Aktualisieren selbst geschieht im Microsoft 365 Admin Center unter *Integrierte
Apps*; eine Schnittstelle, über die das Gateway das übernehmen könnte, bietet
Microsoft dafür nicht. Wie beim Verfassen-Add-in entsteht keine Aufgabe, solange
Exchange eine bereits bestätigte Fassung noch verteilt (bis zu 72 Stunden).

**EWS-Zugriff als Aufgabe:** Verweigert Exchange lokal dem EWS-Dienstkonto ein
Hybrid-Postfach (`ErrorImpersonateUserDenied`: Postfach außerhalb des Management
Scope; `ErrorImpersonationDenied`: Rolle ApplicationImpersonation fehlt),
entsteht jetzt die Aufgabe „EWS-Zugriff auf Hybrid-Postfächer erweitern“. Sie
nennt die betroffenen Postfächer und den Weg. Bisher stand das nur in der Prüfung
des einzelnen Postfachs. Den Scope erweitert das Gateway nicht selbst: Es spricht
mit Exchange lokal nur über EWS, nicht über die Verwaltungsshell. Am wenigsten
Pflege macht ein Scope, dessen Filter auf eine Gruppe zeigt; dann genügt es, neue
Hybrid-Nutzer in diese Gruppe aufzunehmen.

**Übersicht → Zertifikate:** Die S/MIME-Zertifikate der Postfächer stehen nicht
mehr als eine Zeile je Postfach in der Karte, sondern zusammengefasst: Anzahl,
abgelaufene, bald ablaufende und der nächste Ablauf. Aufgeklappt erscheint die
Liste nach Restlaufzeit sortiert und scrollt ab einer festen Höhe. Ist ein
Zertifikat abgelaufen, ist sie von selbst aufgeklappt.

**Postfächer → Standards und Richtlinien:** Die Tabelle ist in der Breite
begrenzt und zieht sich auf breiten Bildschirmen nicht mehr auseinander. Die
Schlosssymbole („nicht löschbar“) entfallen; diese Zeilen haben ohnehin keinen
Löschknopf.

**Zu tun:** Erscheint eine der neuen Aufgaben („Knopf-Add-in im Admin Center
aktualisieren“, „EWS-Zugriff auf Hybrid-Postfächer erweitern“), folge dem Weg
dort. Sonst nichts.

---

## v1.12.83 — 2026-11-18 — Hinweis zu `New-App -Url` präzisiert

Unter *Einrichtung → Outlook Add-in → Exchange lokal* heißt es jetzt deutlicher:
`-Url` lädt das Manifest aus dem Exchange-Dienst heraus, nicht über die
Proxy-Einstellung deiner Sitzung. Es kommt vor, dass der Exchange-Dienst bei
`-Url` keine Verbindung aufbaut. Der empfohlene Weg bleibt `-FileData`.

**Zu tun:** nichts.

---

## v1.12.81 — 2026-11-18 — Identitätstoken: msexchuid als reine GUID

Exchange Server SE (15.2.2562) liefert `msexchuid` im Exchange-Identitätstoken
als reine GUID ohne den Zusatz `@<Server>`. Das Gateway nimmt jetzt beide Formen an. Die
Zuordnung zum Hybrid-Postfach über dessen GUID bleibt unverändert streng.

**Zu tun:** nichts.

---

## v1.12.80 — 2026-11-18 — Identitätstoken: Ablehnung nennt die Form

Lehnt das Gateway ein Exchange-Identitätstoken ab, weil `msexchuid` nicht die
erwartete Form hat, nennt die Protokollzeile jetzt die Form des Werts und die
vorhandenen Schlüssel von `appctx`. Die Kennung selbst nennt sie nicht:
Buchstaben- und Ziffernfolgen erscheinen nur als ihre Länge, etwa
`8-4-4-4-12@…`. Damit lässt sich die von Exchange gelieferte Form erkennen,
ohne sie zu erraten.

**Zu tun:** nichts.

---

## v1.12.79 — 2026-11-18 — Hybrid-Postfächer zählen nur, wenn das Gateway sie bedient

Für die Postfachzählung der Lizenz (Fair Use) zählen Hybrid-Postfächer nur
noch, solange die Option *Hybrid-Nutzer einbeziehen* wirkt, also eingeschaltet
und mit Rückweg SMTP Port 25. Ist sie aus, bleiben die Einträge gespeichert und
kommen beim Wiedereinschalten zurück. Das Gateway nimmt sie dann aber weder in
die Verteilerliste auf noch versieht es ihre Post mit einer Signatur. Bisher
wurden sie trotzdem mitgezählt.

**Zu tun:** nichts.

---

## v1.12.77 — 2026-11-18 — Verfassen-Add-in für Konten auf Exchange lokal (Exchange-Identitätstoken)

**Ursache.** Im klassischen Outlook mit einem Konto auf Exchange lokal (ohne
Hybrid Modern Auth) lud das Verfassen-Add-in, fügte aber nichts ein. Die
Meldung lautete „Gateway-Signatur nicht eingefügt: crypto_nonexistent“. Das
Add-in meldet sich per NAA an. NAA gibt es laut Microsoft nur für
Microsoft-Konten und Entra-ID-Identitäten (Microsoft Learn, „Nested app auth
requirement sets“), nicht für ein Konto auf Exchange lokal. Ohne NAA-Brücke
fällt MSAL auf seinen Browser-Weg zurück. Das klassische Outlook führt
Ereignisse aber in einer JavaScript-only-Laufzeit aus, und dort fehlt die
Web Crypto API (Microsoft Learn, „Runtimes in Office Add-ins“). Daher kommt
`crypto_nonexistent`.

**Rückfall: Exchange-Identitätstoken.** Scheitert NAA mit
`crypto_nonexistent` oder ist NAA laut `isSetSupported("NestedAppAuth", "1.1")`
nicht vorhanden, holt das Add-in das Exchange-Identitätstoken
(`getUserIdentityTokenAsync`). In Exchange Online ist es abgeschaltet, in
Exchange lokal weiter verfügbar (Microsoft Learn, „Inside the Exchange identity
token“). NAA bleibt der erste Weg. Ein Konto in Exchange Online
(`accountType` office365) nimmt den Rückfall nie, und für Cloud-Konten ändert
sich nichts.

Das Gateway prüft das Token nach „Validate an Exchange identity token“:
`typ` JWT, `alg` RS256, `x5t`, `aud` = Adresse der Laufzeit des Add-ins (mit
eingestellter Außenadresse nur diese), `nbf`/`exp` mit 5 Minuten Spielraum,
`appctx.version` ExIdTok.V1 und `iss` des Exchange-Dienstes. Die Signatur
prüft es gegen das Auth-Zertifikat aus dem Metadaten-Dokument (`amurl`). Das
`amurl` muss auf den Host der eingetragenen EWS-Adresse zeigen. Geladen wird
das Dokument über dieselbe TLS-Verbindung wie EWS (eigene CA, „Verbinden
mit“), ohne Umleitungen. Das Ergebnis wird eine Stunde zwischengespeichert.
Der Fingerabdruck des Zertifikats muss dem `x5t` entsprechen. Das Token nennt
keine Adresse, nur `msexchuid` (`<GUID>@<Server>`). Die GUID muss die
ExchangeGuid eines **Hybrid-Nutzers** des Gateways sein. Gehört sie einem
Exchange-Online-Postfach, wird das Token abgelehnt. Jede Ablehnung steht mit
Grund im Protokoll („Exchange-Identitätstoken abgelehnt“).

Dass `msexchuid` die ExchangeGuid des Postfachs trägt, ist von Microsoft nicht
dokumentiert. Passt sie nicht, wird nichts eingefügt, das Gateway signiert beim
Versand wie bisher, und das Protokoll nennt die GUID aus dem Token.

**Zu tun:** nichts. Das Manifest bleibt gleich; das klassische Outlook lädt die
neue Laufzeit beim nächsten Start. Der Rückfall braucht die EWS-Adresse der
lokalen Exchange unter *Einstellungen → Allgemein → Exchange lokal (EWS)* und
eingeschaltete Hybrid-Postfächer. Ohne die EWS-Adresse bleibt es beim
bisherigen Verhalten.

---

## v1.12.76 — 2026-11-18 — Let's Encrypt: Schaltfläche in der Einrichtung scheiterte beim Kopieren

**Fehler:** *Einrichtung → Let's Encrypt → Zertifikat beantragen/erneuern*
meldete „Zertifikat kopieren fehlgeschlagen: … `le-config/live/<Domäne>/fullchain.pem`
… No such file or directory“, obwohl ein gültiges Zertifikat vorlag.

**Ursache:** Die Schaltfläche rief certbot über einen eigenen, älteren Weg auf,
ohne festen Zertifikatsnamen, und suchte das Ergebnis danach unter
`live/<Domäne>`. Ersteinrichtung und automatische Erneuerung verwalten das
Zertifikat aber unter dem festen Namen `gateway`. Gab es diese Linie, legte
certbot kein Verzeichnis `live/<Domäne>` an, zum Beispiel weil das Zertifikat
noch nicht zur Erneuerung fällig war, und das Kopieren lief ins Leere.

**Jetzt:** Die Schaltfläche nutzt denselben Weg wie Ersteinrichtung und
Erneuerung. Ist das Zertifikat noch nicht fällig, wird das vorhandene übernommen
und sein Ablaufdatum angezeigt.

**Zu tun:** nichts. Hat die Schaltfläche bei dir diesen Fehler gemeldet, läuft
das Gateway weiter mit dem bisherigen Zertifikat. Nach dem Update kannst du
sie erneut drücken.

---

## v1.12.75 — 2026-11-18 — Abruf der Add-in-Manifeste im Protokoll

Jeder Abruf eines Add-in-Manifests (Knopf, Knopf für Exchange lokal,
Verfassen) erscheint jetzt im Protokoll, mit IP, weitergereichter IP und
Programm. Damit lässt sich prüfen, ob `New-App -Url` den Gateway überhaupt
erreicht. Meldet Exchange „The app couldn't be downloaded“, ohne dass eine
solche Zeile erscheint, kam die Anfrage nie an (z. B. Proxy des
Exchange-Servers).

**Zu tun:** nichts.

---

## v1.12.74 — 2026-11-18 — Neue Mail aus Outlook im Web (Exchange lokal) bekam eine zweite Signatur; Knopf-Add-in für Exchange lokal

**Neue Mail aus dem klassischen Outlook im Web: keine zweite Signatur mehr.**
Das klassische Outlook im Web (Exchange 2016/2019/SE lokal) umschließt den
ganzen Text einer Mail mit `<div id="divtagdefaultwrapper">`, samt der
Signatur, die es selbst einfügt. Das Gateway hielt jede solche Hülle für den
Anfang eines Zitats. Bei einer neuen Mail galt damit der ganze Rumpf als
„Zitat“. Die von Outlook im Web eingefügte Gateway-Signatur (Übertragen der
Signatur für Hybrid-Nutzer, v1.12.63) stand für die Prüfung nicht im
Verfassenbereich, sondern „im Zitat“. Das Gateway wertete die Mail deshalb als
Antwort in einer schon signierten Kette und hängte die Antwort-Signatur an,
samt Trennlinie über dem Text. Im Protokoll stand dazu `SIG-KETTE: … (erkannt:
Kennung im Zitat)` und `Signature inserted before OWA forward wrapper`.
Ohne eingefügte Signatur landete die Gateway-Signatur samt Trennlinie über dem
Text statt darunter. Eine solche Hülle gilt jetzt nur noch als Zitatgrenze,
wenn eigener Text oder ein Bild vor ihr steht, also wenn sie zu einer zitierten
Mail gehört. Erkennung der Signatur im Verfassenbereich, Ketten-Erkennung und
Einfügestelle nutzen dafür dieselbe Prüfung. Antworten aus Outlook im Web
erkennt das Gateway wie bisher am Antwort-Trenner (`divRplyFwdMsg`).

**Knopf-Add-in für Exchange lokal: eigene Fassung des Manifests.** Exchange
lokal unterstützt die Mailbox-Anforderungssätze 1.1 bis 1.5 (Microsoft Learn,
„Outlook JavaScript API requirement sets“). Das Manifest des Knopf-Add-ins
verlangt in einem Zusatzteil 1.13 (Bereich anheften, Lese-Knopf ohne
ausgewählte Mail), und `New-App` lehnte es ab: „The API version (1.13) required
by this app isn't supported by the Exchange Server version“. Für Exchange lokal
gibt es jetzt `/addin/lokal/manifest.xml`, ohne diesen Zusatzteil, mit derselben
Kennung wie in Exchange Online. Wird ein Hybrid-Postfach nach Exchange Online
verschoben, bleibt es für Outlook dasselbe Add-in. Das Manifest für Exchange
Online bleibt unverändert. Das Verfassen-Add-in verlangt höchstens 1.5 und
nimmt weiter dasselbe Manifest.

**Anleitung: `-FileData` zuerst.** `New-App -Url` lädt das Manifest vom
Exchange-Server aus, nicht vom Rechner des Admins. Die Anleitung nennt
zuerst den Befehl mit `-FileData` (Manifest
herunterladen, auf den Server legen) und danach den mit `-Url`.

**Zu tun:** Wenn du das Knopf-Add-in in Exchange lokal bereitstellen willst:
Das bisherige Manifest ließ sich dort nicht einspielen. Nimm die neue Fassung
unter *Einrichtung → Outlook Add-in → Exchange lokal (Hybrid-Nutzer)*. Für die
Signatur-Korrektur ist nichts zu tun.

---

## v1.12.72 — 2026-11-18 — Regelprobe für Hybrid-Nutzer über die Koexistenz-Domäne; Status nach Einrichten der EWS-Anbindung

**Regelprobe für Hybrid-Nutzer: Ziel ist die Routing-Adresse.** Die Probe
eines Hybrid-Nutzers geht per EWS aus seinem lokalen Postfach an das
Absender-Postfach der Benachrichtigungen in Exchange Online. Sie ging bisher an
dessen primäre Adresse. Ist deren Domäne in der lokalen Organisation
Authoritative und gibt es dort für das reine Cloud-Postfach weder MailUser
noch RemoteMailbox, kennt die lokale Exchange den Empfänger nicht: Sie lehnt
mit `550 5.1.10 RESOLVER.ADR.RecipientNotFound` ab, die
Unzustellbarkeitsmeldung landet beim Hybrid-Nutzer, und die Probe meldete nach
zehn Minuten „weder am Gateway noch im Posteingang“. Ziel ist jetzt die
Adresse des Prüfpostfachs in der Koexistenz-Domäne
(`…@<tenant>.mail.onmicrosoft.com`). Diese Domäne legt der Hybrid Configuration
Wizard lokal als Accepted Domain an, und der Hybrid-Send-Connector leitet genau
sie nach Exchange Online. Ein reines Cloud-Postfach bekommt diese Adresse nicht
von selbst, denn Adressrichtlinien gelten in Exchange Online nur für
Microsoft-365-Gruppen. Fehlt sie, geht die Probe an die Adresse in der
Start-Domäne (`…@<tenant>.onmicrosoft.com`), die jedes Postfach in Exchange
Online trägt. Diese Adresse leitet die lokale Exchange über den Send-Connector
für alle Domänen (`smtp:*`) nach Exchange Online. Diesen Weg setzt das
Hybrid-Szenario ohnehin voraus, denn die lokale Organisation versendet über
Exchange Online. Fehlt er, kommt eine Unzustellbarkeitsmeldung, und die Probe
meldet „nicht prüfbar“ (siehe unten). Hat das Prüfpostfach keine der beiden
Adressen, entfällt die Probe mit diesem Grund, und es geht keine Mail hinaus. Die Kennung der Probe bleibt an genau dieses
Prüfpostfach gebunden. Das Gateway akzeptiert die Routing-Adresse ebenso wie
die primäre, falls Exchange Online den Umschlag-Empfänger umschreibt. Für
EXO-Postfächer bleibt die Bindung „an sich selbst“.

**Unzustellbare Probe: „nicht prüfbar“ statt Warnung.** Scheitert die Probe
trotzdem in der lokalen Organisation, sucht das Gateway die
Unzustellbarkeitsmeldung zur Probe im Posteingang des Hybrid-Nutzers
(Nachrichtenklasse `REPORT.IPM.Note.NDR`, Kennung der Probe im Betreff). Das
Ergebnis heißt dann „Nicht prüfbar — Probe lokal unzustellbar (NDR …)“, mit dem
Statuscode aus der Meldung, als Hinweis und nicht als Warnung: Die Probe hat
Exchange Online nie erreicht, über die Transportregel sagt das nichts. Das
Gateway entfernt die Meldung (EWS `DeleteItem`, `SoftDelete`). Sie erscheint
damit weder im Posteingang noch unter „Gelöschte Elemente“, bleibt aber über
„Gelöschte Elemente wiederherstellen“ erreichbar.

**Status der Hybrid-Nutzer nach dem Einrichten der Anbindung an Exchange
lokal.** Nach dem Speichern der Anbindung standen „Abwesenheit“ und „Postfach
lesen (EWS)“ weiter auf „entfällt“, bis zum nächsten Prüflauf. Eine Änderung
an Adresse, Dienstkonto, Kennwort, Verbindungsadresse oder eigener CA startet
jetzt im Hintergrund eine Prüfung der Hybrid-Nutzer. Es läuft höchstens eine
gleichzeitig. Ein früheres „OK“ dieser beiden Prüfungen wird dabei verworfen,
denn es galt der alten Anbindung.

**Zu tun:** nichts.

---

## v1.12.71 — 2026-11-18 — App-Scope-Gruppe mit hunderten Postfächern; doppelte Standard-Auswahl

**App-Scope-Gruppe (ApplicationAccessPolicy).** Ist die Beschränkung der App
auf die Gateway-Postfächer eingeschaltet, pflegt das Gateway nach jedem
Speichern der Postfächer eine mail-enabled Security-Gruppe mit allen aktiven
Postfächern. Sie wurde wie früher die Verteilerliste je Mitglied mit
`Add-`/`Remove-DistributionGroupMember` abgeglichen, unter einer festen
Zeitgrenze von 180 s — bei hunderten neu aktivierten Postfächern zu kurz. Sie
nutzt jetzt denselben Abgleich wie die Verteilerliste (v1.12.67): ab 20
Änderungen ein `Update-DistributionGroupMember` mit der ganzen Soll-Liste,
bei Fehlschlag Rückfall auf den Einzelabgleich, Zusammenfassung in der
Protokollzeile `[DG-SYNC]`. Microsoft dokumentiert das Cmdlet ausdrücklich
auch für mail-enabled Security-Gruppen. Die Gruppe gehört nicht der
App-Identität, deshalb geht `-BypassSecurityGroupManagerCheck` wie bisher bei
jedem Aufruf mit, auch beim Sammelaufruf. Die Zeitgrenze wächst wie bei der
Verteilerliste mit der Zahl der Mitglieder. Unverändert: Bei leerer Soll-Liste
bleibt die Gruppe unangetastet (eine leere Gruppe würde unter RestrictAccess
jeden Zugriff sperren), und Fehler einzelner Adressen brechen den Lauf nicht ab.

**Postfachliste.** Bei Postfächern, die bei Standardsignatur, Antwort-Signatur,
interner Signatur oder Abwesenheit dem Standard folgen, enthielt die Auswahl
zusätzlich den Eintrag „__standard__ (andere Art)“. Ursache: Der interne Wert
für „folgt dem Standard“ lief in das Sicherheitsnetz, das zugewiesene Vorlagen
fremder Art sichtbar hält, und wurde dort als Vorlage angehängt. Wählen ließ
er sich ohne Schaden (gleicher Wert wie „Standard (…)“). Er erscheint nicht
mehr; das Sicherheitsnetz für echte Vorlagen bleibt.

**Zu tun:** nichts.

---

## v1.12.69 — 2026-11-18 — Outlook-Add-in auch für Hybrid-Nutzer

Das Outlook-Add-in (Knopf und Verfassen-Add-in) war für Hybrid-Nutzer gesperrt:
Die Add-in-Auswahl in der Postfachliste war ausgegraut, beim Speichern wurde sie
verworfen, und die Postfachprüfung meldete „entfällt“. Die Sperre ist aufgehoben.
Was ein Postfach in Exchange Online voraussetzt, ist jetzt einzeln gelöst:

* **Signatur abrufen und einfügen** brauchen kein Postfach: Die Daten der
  Person kommen aus Entra (dort hat ein Hybrid-Nutzer sein Konto), Vorlage und
  Freigabeliste aus dem Gateway.
* **Antworten.** Das Verfassen-Add-in sucht die beantwortete Mail, um zwischen
  voller und Antwort-Signatur zu wählen. Für Postfächer in Exchange Online
  unverändert per Graph. Für Hybrid-Nutzer mit Anbindung an Exchange lokal per
  EWS: Suche nach der Message-ID aus `inReplyTo` in Posteingang und Gesendete
  Elemente, ausgewertet von derselben Stelle wie der Graph-Weg. Die Schätzung
  über Konversation oder Betreff (für Clients ohne `inReplyTo`) gibt es dort
  nicht. Findet das Add-in die Mail nicht oder fehlt die Anbindung, bleibt der
  Entwurf leer und das Gateway signiert beim Versand. Bisher lief der Graph-Abruf
  auch für Hybrid-Nutzer und scheiterte, mit einer Warnung im Protokoll.
* **Bereitstellung.** *Integrierte Apps* im Microsoft 365 Admin Center erreicht
  Postfächer in der lokalen Exchange nicht (laut Microsoft nicht unterstützt).
  Neu unter *Einrichtung → Outlook Add-in → Exchange lokal (Hybrid-Nutzer)*:
  die Befehle für die Exchange-Verwaltungsshell (`New-App -OrganizationApp
  -Url … -ProvidedTo Everyone -DefaultStateForUser Enabled`, alternativ mit
  `-FileData` und dem heruntergeladenen Manifest; für eine neue Fassung vorher
  `Remove-App`). Dieselben Manifeste wie für Exchange Online. Der Abschnitt
  erscheint, sobald Hybrid-Nutzer möglich sind.
* **Postfachprüfung.** `Get-App` gibt es nur in Exchange Online, die lokale
  Verwaltungsshell erreicht das Gateway nicht. Beleg ist deshalb der Abruf:
  *Add-in Signatur* und *Add-in Knopf* nennen für Hybrid-Nutzer den Tag des
  letzten Abrufs aus Outlook, ohne Abruf „entfällt“ mit dem Weg zur
  Bereitstellung — nie ein Fehler.
* **Self-Service.** Über den Knopf erreichen Hybrid-Nutzer jetzt *Meine
  Signatur*. Ohne Anbindung an Exchange lokal ist ihre Abwesenheit dort nicht
  erreichbar; die Seite blendet den Reiter für sie aus, statt einen Graph-Fehler
  zu zeigen. Postfächer in Exchange Online: unverändert.

Grenzen laut Microsoft: Gegen Exchange lokal setzt nur das klassische Outlook
für Windows (Microsoft 365 oder 2021 und neuer) die neueren Add-in-Funktionen
um (Signaturbereich, Start-Ereignis). Outlook im Web der lokalen Exchange kennt
Add-in-Funktionen bis Mailbox 1.6, Outlook für iOS/Android lädt mit lokalem
Konto keine Add-ins.

**Zu tun:** nichts. Willst du das Add-in für Hybrid-Nutzer, stelle es in
Exchange lokal bereit: *Einrichtung → Outlook Add-in → Exchange lokal
(Hybrid-Nutzer)*, Befehl kopieren und in der Exchange-Verwaltungsshell
ausführen. Für Antworten richte die Anbindung an Exchange lokal ein
(*Einstellungen → Allgemein → Exchange lokal (EWS)*).

---

## v1.12.68 — 2026-11-18 — Zeitgeber nach einem Neustart des Hosts

Zwei Stellen werteten „noch nie“ bzw. „abgelaufen“ als Zeitpunkt 0 der
Systemuhr (`time.monotonic()`), die beim Start des Hosts bei 0 beginnt:

- **Takte im Hintergrund** (Postfachliste vorwärmen, Microsoft-Adressbereiche,
  Hub-Bestellungen, Postfachprüfung, Wiederholungen, MailUser-Abgleich,
  Direktversand-Probe, OWA-Signatur, Abwesenheit): Nach einem Neustart des
  Hosts (nicht nur des Containers) lief jeder Takt erst, wenn die Laufzeit des
  Systems sein Intervall überschritt — der tägliche MailUser-Abgleich also erst
  nach 24 Stunden, das Vorwärmen der Postfachliste erst nach 45 Minuten. Jetzt
  laufen alle beim ersten Durchgang.
- **Postfachliste neu laden** (`invalidate_cache`): In der ersten Stunde nach
  einem Neustart des Hosts blieb der alte Stand stehen.

**Zu tun:** nichts.

---

## v1.12.67 — 2026-11-18 — Hunderte Hybrid-Nutzer; Regelprobe auch für Hybrid-Nutzer

Abläufe, die mit der Zahl der Postfächer wachsen, tragen jetzt den Betrieb mit
hunderten Hybrid-Nutzern (v1.12.55).

**Postfachliste.** Die Liste suchte für jede Zeile den Eintrag in der ganzen
Konfiguration neu (Index je Zeile neu gebaut). Bei 700 Postfächern dauerte die
Abfrage 3,7 s, mit einer Gruppenregel 3,4 s, und blockierte währenddessen den
Webserver. Der Index wird jetzt einmal je Abfrage gebaut: 0,3 s bzw. 0,2 s,
gleiches Ergebnis. Neu über der Tabelle: **Vorlage für Sichtbare** — wählt für
alle sichtbaren Zeilen Standardsignatur, Antwort-Signatur, interne Signatur
oder Abwesenheit (etwa nach dem Filter „Hybrid“), wirksam nach *Speichern*.
Gesperrte Zellen (ohne Signatur-Haken) bleiben unberührt; die Meldung nennt,
wie viele.

**Postfächer laden.** Mit Hybrid-Nutzern holt die Abfrage zusätzlich alle
MailUser des Tenants. Ihre Zeitgrenze steigt dafür von 180 auf 600 s, das
Protokoll nennt nach jedem Abruf Anzahl und Dauer. Scheitert ein Abruf, bleibt
der bisherige Stand stehen, und der nächste Versuch folgt erst nach fünf
Minuten (*Postfächer laden* fragt immer sofort). Bisher löste nach einem
Fehlschlag jede Anzeige der Liste erneut einen Abruf bis zur Zeitgrenze aus.

**Verteilerliste.** Bisher je Mitglied ein Aufruf
`Add-`/`Remove-DistributionGroupMember`; hunderte neu aktivierte Postfächer
überschritten die feste Zeitgrenze von 180 s mitten im Abgleich. Ab 20
Änderungen setzt jetzt ein `Update-DistributionGroupMember` die ganze
Soll-Liste auf einmal (nie mit leerer Liste). Scheitert er, wird die Liste neu
gelesen und wie bisher einzeln abgeglichen, mit Fehler je Mitglied. Eine Zeile
`[DG-SYNC]` fasst jeden Lauf zusammen (Soll, hinzugefügt, entfernt, Fehler,
Sammelaufruf). Die Zeitgrenze wächst mit der Zahl der Mitglieder (2 s je
Mitglied, mindestens wie bisher), die Postfachseite wartet bis zu 20 Minuten
auf das Ergebnis. Beide Wege (eine Regel und getrennte Regeln für Signatur und
S/MIME) nutzen denselben Abgleich. Die Transportregel und ihr Gate auf die
Verteilerliste bleiben unberührt.

**Gesundheitsprüfung.** Drei Engpässe behoben:
* Die Abfrage der Outlook-Add-ins (`Get-App`) lief auch für Hybrid-Nutzer,
  obwohl sie ein Postfach in Exchange Online voraussetzt und für sie nicht
  ausgewertet wird: je Hybrid-Nutzer und Add-in ein Aufruf von rund einer
  Sekunde. Sie entfällt für Hybrid-Nutzer.
* Jedes Ergebnis schrieb die ganze `settings.json` neu (700 Postfächer: 1,7 MB,
  0,33 s je Schreiben, rund vier Minuten und gut 1 GB Schreiblast je Lauf). Der
  Sammellauf schreibt jetzt alle 25 Postfächer und am Ende. Ein parallel
  eingetroffenes Ergebnis der Regelprobe bleibt erhalten.
* Die EWS-Proben der Hybrid-Nutzer (*EWS-Zugriff*, *Postfach lesen (EWS)*)
  gelten nach einem Erfolg sechs Stunden; Fehler werden bei jedem Lauf neu
  geprüft.

**Exchange lokal nicht erreichbar.** Bisher wartete jeder Aufruf je Postfach
bis zum Fehler. Bei hunderten Hybrid-Nutzern standen Gesundheitsprüfung,
Abwesenheitsabgleich und OWA-Abgleich damit bis zu Stunden, und mit ihnen die
übrigen Aufgaben des Zeitplans, etwa die Wiederholung zurückgehaltener Post.
Nach einem Fehler, der die Anbindung betrifft (keine Verbindung, TLS,
Anmeldung, „Server ausgelastet“), schlagen weitere Aufrufe 60 s lang sofort
fehl; danach geht wieder einer hinaus, ein Erfolg hebt die Sperre auf. Fehler
eines einzelnen Postfachs (Management Scope) lösen sie nicht aus. *Verbindung
testen* geht immer hinaus, und eine geänderte Anbindung gilt sofort.

**OWA-Signatur.** Der stündliche Abgleich pausierte vor jedem Postfach, auch
wenn sich nichts geändert hatte (500 Hybrid-Nutzer: 100 s je Stunde ohne
einen Aufruf). Die Pause gilt jetzt nur zwischen zwei Aufrufen an die lokale
Exchange. Während eines Laufs zeigt die Karte den Fortschritt.

**Lizenz.** Unverändert: Jedes gespeichert aktivierte Postfach zählt, auch ein
Hybrid-Nutzer.

**Regelprobe für Hybrid-Nutzer.** Bisher „entfällt“: Eine Mail an sich selbst
bleibt in der lokalen Organisation. Jetzt sendet das Gateway die Prüfmail über
die Anbindung an Exchange lokal (EWS `CreateItem`, nur senden, keine Kopie in
„Gesendete Elemente“) aus dem lokalen Postfach an das Absender-Postfach der
Benachrichtigungen (*Einstellungen → Benachrichtigungen → Absender*, ein
Postfach in Exchange Online). Sie nimmt damit den Weg jeder Mail des Nutzers:
lokal → Exchange Online → Transportregel → Gateway. Greift die Regel, verwirft
das Gateway sie; sonst sucht und löscht es sie in diesem Postfach per Graph.
Die Schnellaktion *Transportregel: Sichtbare prüfen* schließt Hybrid-Nutzer
jetzt ein. Ohne Anbindung, ohne Absender-Postfach oder bei nicht wirksamer
Hybrid-Option entfällt die Probe weiter, mit dem Grund im Gesundheitsstatus.

Sicherheit: Verworfen wird eine Probe eines Hybrid-Nutzers nur, wenn der
Absender eine Adresse genau dieses Nutzers und der einzige Empfänger eine
Adresse genau dieses Postfachs in Exchange Online ist — beides beim Ausstellen
der Kennung festgelegt. Für Postfächer in Exchange Online bleibt die Bindung,
wie sie war: Absender und einziger Empfänger sind das Postfach selbst.

Voraussetzung: Das Dienstkonto der Anbindung darf das Postfach per
ApplicationImpersonation öffnen (wie für die Abwesenheit), und Exchange lokal
stellt Post an Postfächer in Exchange Online über den Hybrid-Connector zu.

**Zu tun:** nichts. Willst du die Regel für Hybrid-Nutzer prüfen, richte die
Anbindung an Exchange lokal ein und wähle unter *Einstellungen →
Benachrichtigungen* ein Absender-Postfach.

---

## v1.12.64 — 2026-11-18 — Regelprobe: greift die Transportregel schon?

Neu im Gesundheitsstatus eines Postfachs (Postfächer → Statusspalte → ℹ):
Knopf **Regel prüfen**, und in der Postfachliste die Schnellaktion
**Transportregel: Sichtbare prüfen** für alle sichtbaren, gespeichert
aktivierten Postfächer. Die Probe belegt durch einen echten Durchlauf, ob die
Transportregel (`FromMemberOf` auf die Verteilerliste des Gateways) Post dieses
Postfachs schon zum Gateway leitet. Exchange übernimmt neue Mitglieder der
Verteilerliste erst nach bis zu ~3 Stunden (v1.12.57, Marke „wirkt in bis zu
3 h“); die Probe zeigt, ob es im Einzelfall schon so weit ist.

Ablauf: Das Gateway sendet per Graph eine Mail des Postfachs an sich selbst
(ohne Kopie in „Gesendete Elemente“). Sie trägt eine einmalige Kennung im Kopf
`X-GW-Regelprobe` und im Betreff. Greift die Regel, kommt sie am Gateway an;
das Gateway erkennt die Kennung, vermerkt die Laufzeit und verwirft die Mail —
sie wird nicht zugestellt (Mailprotokoll: *Regelprobe*). Greift die Regel
nicht, stellt Exchange die Mail in den Posteingang zu; das Gateway sucht sie
dort nach 2,5 Minuten und löscht sie (Berechtigung `Mail.ReadWrite`, gehört zum
Standardumfang). Nach spätestens 10 Minuten steht das Ergebnis fest.

Ergebnis als Prüfung **Transportregel** mit Zeitpunkt der Probe:
* *Regel greift* (OK) — mit der Laufzeit bis zum Gateway; die Marke „wirkt in
  bis zu 3 h“ entfällt dann.
* *Regel greift noch nicht* (Hinweis) — innerhalb von 3 Stunden nach der
  Aktivierung des Postfachs; kein Fehler.
* *Regel greift nicht* (Fehler) — danach; Mitgliedschaft in der Verteilerliste
  und Transportregel prüfen.
* *Ohne Ergebnis* (Warnung) — Probe weder am Gateway noch im Posteingang, oder
  sie kam über ein Gateway, ohne als Probe erkannt zu werden; später erneut
  prüfen.

Das Ergebnis bleibt bei späteren Statusprüfungen stehen, solange das Postfach
aktiv ist und die Probe nach der letzten Aktivierung lief. Geprüft wird nur
auf Knopfdruck, nie von selbst. Je Postfach läuft höchstens eine Probe; die
Schnellaktion prüft höchstens drei Postfächer gleichzeitig, ein Fehler bei
einem Postfach bricht den Lauf nicht ab.

Sicherheit: Verworfen wird nur eine Mail mit einer vom Gateway ausgestellten,
noch offenen Kennung (zufällig, 192 Bit, einmalig, nach höchstens 11 Minuten
ungültig), deren Absender und einziger Empfänger genau das geprüfte Postfach
ist — und nur auf dem Weg von Exchange, nie von einem Relay-Gerät oder über
Port 587. Jede andere Mail mit dem Kopf oder Betreff läuft normal weiter und
erscheint mit einer Warnung im Protokoll. Startet das Gateway während einer
Probe neu, wird eine danach eintreffende Probe normal zugestellt.

Hybrid-Nutzer werden nicht geprüft: Eine Mail an sich selbst stellt die lokale
Exchange-Organisation direkt zu, sie erreicht Exchange Online und die Regel
nie. Der Gesundheitsstatus nennt den Grund.

**Zu tun:** nichts.

---

## v1.12.63 — 2026-11-18 — Signatur in OWA (lokal) für Hybrid-Nutzer

Neue Option in der Karte *Einstellungen → Allgemein → Exchange lokal (EWS)*:
**Signatur der Hybrid-Nutzer in ihre OWA-Einstellungen übertragen**. Vorgabe:
aus. Sie wirkt nur mit eingerichteter Anbindung an Exchange lokal (v1.12.59).

Hybrid-Nutzer schreiben in OWA der lokalen Exchange ohne Outlook-Add-in. Mit
der Option schreibt das Gateway die Signatur jedes Hybrid-Nutzers mit
aktivierter Signatur in dessen OWA-Einstellungen; OWA fügt sie beim Verfassen
einer neuen Mail selbst ein. Inhalt ist dieselbe Signatur, die das Gateway beim
Versand einsetzen würde (Vorlage des Postfachs, Gruppe oder global, mit den
Daten des Nutzers) — mit derselben Kennung wie die Signatur des Add-ins.
Erreicht die Mail das Gateway, erkennt es die Kennung im Verfassenbereich und
setzt keine zweite Signatur, wie bei einer per Add-in eingefügten. Antworten
und Weiterleitungen fügt OWA nicht ein: Darüber entscheidet weiter das Gateway
(volle oder Antwort-Signatur, Erkennung in der Kette).

Technik: Die Signatur steht in der Benutzerkonfiguration `OWA.UserOptions`
im Stammordner des Postfachs (Einträge `signaturehtml`, `signaturetext`,
`autoaddsignature`, `autoaddsignatureonreply`), gelesen und geschrieben per
EWS `GetUserConfiguration`, `UpdateUserConfiguration` bzw.
`CreateUserConfiguration`, wenn das Postfach noch keine OWA-Einstellungen hat.
`UpdateUserConfiguration` ersetzt alle Einträge auf einmal; das Gateway liest
deshalb zuerst, ergänzt nur seine vier Einträge und schreibt den vollständigen
Stand zurück — übrige OWA-Einstellungen bleiben samt ihren Typen erhalten.
Danach liest es zurück; weicht der gespeicherte Stand ab, gilt das als Fehler.

Abgeglichen wird stündlich und per Knopf **Jetzt übertragen** (eine Adresse
oder alle Hybrid-Nutzer). Im Takt schreibt das Gateway nur, wenn sich die
Signatur seit dem letzten Übertragen geändert hat (Prüfsumme je Postfach), der
Knopf schreibt immer. Die Postfächer werden nacheinander bearbeitet; ein Fehler
bei einem Postfach (etwa außerhalb des Management Scope) bricht den Lauf nicht
ab und wird beim nächsten Lauf erneut versucht. Die Karte zeigt die Zählung des
letzten Laufs: übertragen, unverändert, ohne Signatur, entfernt, ohne Zugriff,
Fehler — mit der Zahl der Hybrid-Nutzer als Bezugsgröße.

Wird die Option ausgeschaltet, die Signatur eines Postfachs deaktiviert oder ist
es kein Hybrid-Nutzer mehr, nimmt der nächste Abgleich die übertragene Signatur
wieder heraus — nur, wenn dort noch die des Gateways steht; eine inzwischen
selbst gesetzte bleibt. Bei ausgeschalteter Option und ohne früher übertragene
Signaturen geht kein Aufruf an die lokale Exchange. EXO-Postfächer sind nie
betroffen.

Die Markierung der Signatur steht jetzt an einer Stelle für Add-in und OWA.
Der Hinweis in der Karte *Postfächer* nannte S/MIME für Hybrid-Nutzer noch als
nicht verfügbar (überholt seit v1.12.62); er nennt jetzt, was die Anbindung an
Exchange lokal voraussetzt.

**Zu tun:** nichts — die Option ist ausgeschaltet. Willst du sie nutzen, prüfe
vorher an einem Postfach mit *Jetzt übertragen* und einer Testmail aus OWA, dass
die Signatur einmal erscheint.

---

## v1.12.62 — 2026-11-18 — S/MIME für Hybrid-Nutzer

S/MIME ist für Hybrid-Nutzer (Postfach in der lokalen Exchange-Organisation,
v1.12.55) nicht mehr gesperrt. Die Spalte S/MIME in der Postfachliste ist für
sie bedienbar, und das Speichern behält den Haken.

**Was geht — ohne weitere Einrichtung.** Signieren, Verschlüsseln und
Entschlüsseln laufen vollständig am Gateway; der Rückweg ist für Hybrid-Nutzer
ohnehin der Smarthost (Modus SMTP Port 25). Ausgehend signiert das Gateway mit
dem Zertifikat des Nutzers und verschlüsselt mit den gespeicherten
Empfängerzertifikaten. Eingehend erreicht verschlüsselte und signierte Post das
Gateway über die bestehenden S/MIME-Regeln (sie prüfen den Absender, nicht den
Empfänger); es entschlüsselt mit dem Schlüssel des Empfängers, prüft eine
innere Signatur und stellt über den Smarthost zu, Exchange Online leitet an die
lokale Organisation weiter. Absenderzertifikate werden wie bei allen
Empfängern gesammelt. Mit aktiver Regeltrennung kommen Hybrid-Nutzer mit S/MIME
in die S/MIME-Verteilerliste — wie bisher nur, solange die Hybrid-Option wirkt.
Die Gesundheitsprüfung prüft Zertifikat, Schlüssel und Key Vault wie bei
EXO-Postfächern (eine gemeinsame Prüfung für beide). „Gesendete Elemente“
liegen lokal und werden nicht nachgebessert; nötig ist das nicht, denn über den
Smarthost entsteht keine verschlüsselte Kopie — dort liegt Outlooks lesbares
Original.

Post, die das Gateway ALS den Absender schickt, geht für Hybrid-Nutzer
ebenfalls über den Smarthost statt über Graph sendMail (das ein Postfach in
Exchange Online voraussetzt): die Mails des sicheren Portals (Benachrichtigung
des Empfängers bei `#enc` ohne Empfängerzertifikat, Zugangscode,
Lesebestätigung, Antwort aus dem Portal) und die Unzustellbarkeitsmeldung
„kein Verschlüsselungszertifikat“. Für EXO-Postfächer bleibt es bei Graph.

**Behoben, für alle Postfächer:** Die Unzustellbarkeitsmeldung an den Absender
(„kein Verschlüsselungszertifikat“ bzw. „Verschlüsselungsfehler“, gesendet
wenn eine verschlüsselt verlangte Mail weder verschlüsselt noch über das
Portal zugestellt werden kann) wurde nicht verschickt: Der Betreff enthält
„ü“, und der Aufbau der Meldung brach mit einem Kodierungsfehler ab. Die Mail selbst ging dabei nie im Klartext hinaus;
nur die Rückmeldung an den Absender fehlte. Der Betreff wird jetzt als
RFC-2047-Wort kodiert.

**Zertifikat beziehen.** Ein importiertes Zertifikat (*S/MIME → Importieren*,
PKCS#12) geht immer. Die Bezugswege, die das Postfach lesen — CASTLE (die
Challenge-Mail) und die Anbieter über den Hub (die Bestätigungsmail der
Zertifizierungsstelle) —, brauchen die Anbindung an Exchange lokal (EWS,
v1.12.59). Mit ihr liest das Gateway den Posteingang des Hybrid-Nutzers per
EWS: `FindItem` im Posteingang (jüngste zuerst, am Server gefiltert nach
Empfangszeit und Betreff-Teil), danach ein `GetItem` für die Treffer (Betreff,
Absender, Message-ID, Text). Das Ergebnis hat die Form des Graph-Abrufs; die
Auswertung — Referenz im Betreff, Absender der Zertifizierungsstelle, Link
bzw. Challenge im Text — ist für beide Wege dieselbe. Die Challenge-Antwort an
CASTLE geht für Hybrid-Nutzer über den Smarthost, wie jede ihrer Mails; steht
`ACME_REPLY_METHOD` auf `graph` (Senden ALS das Postfach per Graph), wird für
sie auf diesen Weg umgelenkt. Über EWS wird nichts gesendet.

Ohne Anbindung sperrt das Gateway diese Bezugswege für Hybrid-Nutzer: im Kern
vor jeder Bestellung (Einzelbestellung, Sammellauf, automatische Bestellung
beim Aktivieren, Verlängerung) mit dem Grund „Anbindung an Exchange lokal
fehlt“ — nicht als fehlende Einwilligung, denn eine Zustimmung des Inhabers
änderte nichts. Auf der S/MIME-Seite trägt das Postfach die Marke
**Hybrid — Bezug nur per Import**, der Bestellknopf nennt den Grund. Eine schon
laufende CASTLE-Bestellung bricht mit diesem Grund ab, statt zwanzig Minuten
auf eine Mail zu warten, die das Gateway nicht lesen kann; ebenso, wenn die
lokale Exchange das Postfach verweigert (Management Scope). Die DigiCert-
Direktanbindung liest kein Postfach und bleibt frei.

Neue Prüfung **Postfach lesen (EWS)** für Hybrid-Nutzer mit S/MIME: Mit
Anbindung sucht das Gateway die Kennung der jüngsten Mail im Posteingang (kein
Betreff, kein Text) und meldet, ob der Zertifikatsbezug möglich ist; ohne
Anbindung „entfällt“ mit Hinweis auf den Import.

Die Entscheidung „EWS oder Graph“ steht für Abwesenheit, Kalender und
Zertifikatsbezug an einer Stelle. EXO-Postfächer gehen unverändert den
Graph-Weg — auch bei eingerichteter Anbindung.

Voraussetzung für den Bezug über EWS: Das Dienstkonto der Anbindung darf das
Postfach per ApplicationImpersonation öffnen (wie für die Abwesenheit). Lesen
im Postfach braucht wie bisher die Einwilligung des Inhabers oder die bewusste
des Administrators.

**Zu tun:** nichts. Willst du für Hybrid-Nutzer Zertifikate über CASTLE oder
den Hub beziehen, richte die Anbindung unter *Einstellungen → Allgemein →
Exchange lokal (EWS)* ein; sonst spiele das Zertifikat unter *S/MIME →
Importieren* ein.

---

## v1.12.61 — 2026-11-18 — Exchange lokal: eigene CA und Kalender-Automatik für Hybrid-Nutzer

Zwei Ergänzungen zur Anbindung an Exchange lokal (EWS, v1.12.59).

**Eigene CA.** Lokale Exchange-Server tragen oft ein Zertifikat einer internen
CA. Bisher vertraute die Anbindung nur den öffentlichen CAs (certifi), der
Verbindungstest scheiterte dann mit „TLS-Prüfung fehlgeschlagen“. Neu in der
Karte *Einstellungen → Allgemein → Exchange lokal (EWS)*: das Feld **Eigene CA
(optional)** — PEM einfügen oder eine Datei laden (PEM oder DER/.cer, wird im
Browser in PEM umgewandelt), gespeichert mit demselben Knopf wie die übrigen
Felder. Das Zertifikat ergänzt die öffentlichen CAs, es ersetzt sie nicht; die
TLS-Prüfung und die Prüfung des Hostnamens bleiben immer an. Ohne Eintrag ist
die Verbindung unverändert.

Beim Speichern wird geprüft: Jeder Block muss ein lesbares X.509-Zertifikat
sein, gültig zum jetzigen Zeitpunkt, und entweder ein CA-Zertifikat oder
selbstsigniert (etwa das Standardzertifikat einer frisch installierten
Exchange). Ein von der CA ausgestelltes Serverzertifikat wird abgelehnt — die
Meldung nennt die ausstellende CA, deren Zertifikat stattdessen hineingehört.
Ein privater Schlüssel wird nie angenommen. Gespeichert werden nur die
Zertifikate selbst, Begleittext (etwa „Bag Attributes“) fällt weg. Das Feld ist
kein Geheimnis und erscheint in Sicherung und Export wie die übrigen Felder.

Scheitert die TLS-Prüfung, nennt der Verbindungstest jetzt zusätzlich, ob ein
eigenes CA-Zertifikat hinterlegt ist.

**Kalender-Automatik und Ankündigung für Hybrid-Nutzer.** Beides las den
Kalender nur per Graph und entfiel deshalb für Hybrid-Nutzer. Mit eingerichteter
Anbindung liest das Gateway ihren Kalender jetzt per EWS (`FindItem` mit
`CalendarView`, dasselbe Zeitfenster von 120 Tagen, Serientermine als einzelne
Vorkommen) und übersetzt die Termine in dieselbe Form wie der Graph-Weg. Die
Auswertung ist für beide Wege eine: Status „Abwesend“ (`OOF`) ab der
Mindestdauer, privat und vertraulich markierte Termine gelten als privat wie bei
Graph, ganztägige Termine beginnen um Mitternacht der Anzeige-Zeitzone. Gelesen
werden nur Beginn, Ende, Status, Ganztägig und Vertraulichkeit — kein Betreff,
kein Text. Verweigert die lokale Exchange den Zugriff (Management Scope), wird
das wie eine fehlende Graph-Berechtigung gemerkt und nicht als „keine Termine“
gelesen; andere Fehler lassen den zuletzt gelesenen Stand stehen.
EXO-Postfächer lesen ihren Kalender unverändert per Graph.

**Zu tun:** nichts — beides ist optional. Hast du die Anbindung eingerichtet
und das Exchange-Zertifikat stammt von einer internen CA, trage deren
Zertifikat unter *Eigene CA* ein. Die Kalender-Automatik folgt für
Hybrid-Nutzer denselben Schaltern wie für alle anderen Postfächer.

---

## v1.12.59 — 2026-11-17 — Abwesenheit für Hybrid-Nutzer über Exchange lokal (EWS)

Neue, optionale Anbindung an eine lokale Exchange-Organisation (2016, 2019,
Subscription Edition) per Exchange Web Services. Erste Funktion: die
**Abwesenheit für Hybrid-Nutzer** (v1.12.55). Ihr Postfach liegt lokal, Graph
erreicht es nicht — bisher war die Abwesenheit für sie gesperrt. Mit der
Anbindung bekommen sie dieselbe Funktion wie EXO-Postfächer: zentraler
Firmentext im Abgleich, Übersicht und Editor unter *Abwesenheit*, Self-Service,
Wahl der Abwesenheitsvorlage in der Postfachliste. Kalender-Automatik und
Ankündigung künftiger Abwesenheiten lesen den Kalender per Graph und entfallen
für Hybrid-Nutzer.

Einrichten unter *Einstellungen → Allgemein → Exchange lokal (EWS)*: EWS-Adresse
(`https://…/EWS/Exchange.asmx`), Dienstkonto (`DOMÄNE\konto` oder UPN), Kennwort,
optional eine IP-Adresse für Split-DNS (die Verbindung geht an diese Adresse,
das Zertifikat wird weiter gegen den Hostnamen geprüft). *Verbindung testen*
liest die Abwesenheit einer Adresse und meldet das Ergebnis am Knopf. Die
Gesundheitsprüfung zeigt bei Hybrid-Nutzern dann „EWS-Zugriff“ statt
„übersprungen“.

Voraussetzungen bei der lokalen Exchange:

* ein Dienstkonto mit der Rolle ApplicationImpersonation
  (`New-ManagementRoleAssignment -Role ApplicationImpersonation -User <Konto>`),
  empfohlen eingeschränkt per Management Scope auf die Hybrid-Nutzer
  (`-CustomRecipientWriteScope`). Ein Postfach außerhalb des Scopes meldet
  „Dienstkonto darf dieses Postfach nicht“;
* EWS vom Gateway aus per HTTPS erreichbar, Anmeldung per NTLM;
* ein Zertifikat, dem das Gateway vertraut. Die TLS-Prüfung ist immer an.

Technik: Anfragen mit `RequestServerVersion Exchange2016` und
`ExchangeImpersonation` auf das Zielpostfach, SOAP ausschließlich über einen
XML-Parser gebaut und gelesen (Sonderzeichen, HTML und leere Nachrichten bleiben
erhalten). Nach jedem Setzen liest das Gateway die Abwesenheit zurück und
vergleicht künftig gegen diese Fassung — wie beim Graph-Weg, damit der Abgleich
nicht bei jedem Lauf neu schreibt und die Antwort „einmal je Absender“ nicht
zurücksetzt. Zeitlimit je Aufruf 20 s; das Protokoll nennt nach jedem Aufruf
den Ausgang. Neue Abhängigkeiten: `requests_ntlm` 1.3.0 und `pyspnego` 0.12.4
(reines Python).

Ohne Anbindung (Felder leer) bleibt alles wie bisher: Die Abwesenheit für
Hybrid-Nutzer ist gesperrt, und kein Aufruf geht an die lokale Exchange.
EXO-Postfächer laufen nie über EWS. Das Kennwort wird nie in die Seite
geschrieben, in der Oberfläche maskiert und nicht exportiert.

**Zu tun:** nichts — die Anbindung ist optional. Wer die Abwesenheit für
Hybrid-Nutzer möchte, richtet sie unter *Einstellungen → Allgemein* ein.

---

## v1.12.57 — 2026-11-17 — Postfachliste: „wirkt in bis zu 3 h“ nach dem Aktivieren

Ein frisch aktiviertes Postfach zeigt in der Postfachliste drei Stunden lang
die Marke **wirkt in bis zu 3 h** (Tooltip: Exchange übernimmt neue Mitglieder
der Verteilerliste mit Verzögerung — meist schneller, verlassen kann man sich
darauf nicht).

Herleitung: Die Mitgliedsliste der Verteilerliste ist nach wenigen Minuten
aktuell, die Transportregel (`FromMemberOf`) erfasst ein neues Mitglied aber
erst nach bis zu rund drei Stunden — manchmal deutlich schneller, aber nicht
verlässlich (Exchange hält die Auflösung der Gruppe zwischengespeichert). In dieser Zeit erreicht die Post des Postfachs das
Gateway noch nicht, und es wirkte, als sei das Postfach falsch eingerichtet.

Dafür speichert *Postfächer → Speichern* je Postfach den Zeitpunkt der
Aktivierung (`aktiviert_seit`, UTC) — nur beim Übergang „weder Signatur noch
S/MIME → eines von beiden an“. Erneutes Speichern behält ihn, Aus- und
Wiedereinschalten setzt ihn neu. Postfächer, die schon vor dieser Fassung
aktiv waren, haben keinen Zeitpunkt und bekommen keine Marke.

Die Meldung nach dem Speichern nennt jetzt „bis zu ~3 Stunden, oft weniger“
statt „5–15 Min.“. Die Angaben zu Änderungen an der
Transportregel selbst (*Einstellungen → Signatur*) bleiben unverändert.

Dasselbe gilt für Hybrid-Nutzer (v1.12.55): Auch sie kommen über die
Verteilerliste zur Transportregel, und auch bei ihnen dauert es bis zu drei
Stunden, bis ihre Post das Gateway erreicht. Die Marke erscheint bei ihnen
ebenso, neben der Marke **Hybrid** (Tooltip-Hinweise seit v1.12.56).

**Zu tun:** nichts.

---

## v1.12.56 — 2026-11-17 — Postfachliste: Hybrid-Hinweis kürzer

Die Zeile unter dem Namen eines Hybrid-Nutzers entfällt. Die gesperrten
Spalten (S/MIME, Abwesenheit, Add-in) nennen den Grund nur noch als Tooltip
„Bei Hybrid nicht verfügbar“.

**Zu tun:** nichts.

---

## v1.12.55 — 2026-11-17 — Hybrid-Nutzer in der Postfachliste

Neue Option unter *Einstellungen → Allgemein → Postfächer*: **Hybrid-Nutzer
einbeziehen (Postfach in der lokalen Exchange-Organisation)**. Vorgabe: aus.

Gedacht für Hybrid-Umgebungen, in denen die lokale Organisation ihre Post über
Exchange Online verschickt. Solche Nutzer stehen in Exchange Online als
`MailUser` (aus dem lokalen Active Directory synchronisiert, mit eigener
ExchangeGuid). Ist die Option an, holt die Postfachliste sie in derselben
PowerShell-Sitzung mit `Get-MailUser` dazu und zeigt sie mit der Marke
**Hybrid**. Teams-Objekte (`*.teams.ms`, Null-GUID), nur in der Cloud angelegte
MailUser und Gäste (`GuestMailUser`) erscheinen nicht. Die Einstellungen eines
Hybrid-Nutzers hängen wie bei Cloud-Postfächern an der ExchangeGuid und bleiben
bei einer späteren Migration nach Exchange Online erhalten.

Was für Hybrid-Nutzer gilt:

- **Signatur, Banner, Disclaimer** wie bei Cloud-Postfächern. Aktivierte
  Hybrid-Nutzer kommen zusätzlich in die Verteilerliste des Gateways, damit die
  Transportregel ihre Post ans Gateway leitet.
- **Rückweg immer über den Smarthost.** Graph sendMail, Port 587 und IMAP APPEND
  setzen ein Postfach in Exchange Online voraus und kommen für sie nicht in
  Frage. Deshalb wirkt die Option nur mit dem Rückweg **SMTP Port 25**: In den
  Graph-Modi legt die Einrichtung keinen Eingangs-Connector für das Gateway an,
  und Port 25 ausgehend ist dort oft gesperrt. Steht der Rückweg auf Graph-only
  oder Graph++, bleiben Hybrid-Nutzer aus Postfachliste und Verteilerliste
  heraus; ein bestehender Eintrag bleibt gespeichert. Kommt dennoch Post eines
  Hybrid-Nutzers an, versucht das Gateway nur den Smarthost und legt sie bei
  einem Fehler in die Warteschlange.
- **Nicht verfügbar:** Abwesenheit, S/MIME und das Outlook-Add-in. Die
  Postfachliste sperrt diese Spalten; S/MIME wird auch beim Speichern
  abgelehnt. Die Gesundheitsprüfung lässt Graph-Zugriff, Abwesenheit, Add-ins
  und S/MIME für sie aus. „Gesendete Elemente“ werden nicht nachgebessert —
  sie liegen in der lokalen Organisation.
- **Intern:** Hybrid-Nutzer zählen als interne Empfänger (interne Signatur,
  interne Abwesenheitsantwort des Gateways).
- **Lizenz:** Aktivierte Hybrid-Nutzer zählen wie jedes aktivierte Postfach.

Bei ausgeschalteter Option ändert sich nichts: Die Postfachliste fragt
`Get-MailUser` nicht ab. Die Liste der lokalen Postfächer für das
Per-Empfänger-Routing (*Mail-Routing*) bleibt davon unabhängig.

**Zu tun:** nichts — die Option ist ausgeschaltet. Wenn du sie einschaltest:
Rückweg SMTP Port 25 mit funktionierendem Smarthost prüfen, danach
*Postfächer → Postfächer laden*, Hybrid-Nutzer aktivieren und speichern (mit
Aktualisierung der Verteilerliste).

---

## v1.12.52 — 2026-11-17 — Baukasten: Schriftauswahl, bearbeiter.-Vorschläge, Vorschau „Schreibt“

**Schriftart als Auswahl.** In den globalen Einstellungen und im Baustein
Freitext steht die Schriftart jetzt als Auswahl gängiger Schriften (Calibri,
Aptos, Arial, Segoe UI, Verdana, Tahoma, Trebuchet MS, Georgia, Cambria,
Times New Roman, Courier New), jeweils mit Ersatzschriften für Empfänger, bei
denen sie fehlt. Unter **Eigene …** bleibt das Freitextfeld wie bisher.
Gespeichert wird unverändert der Text; eine gespeicherte Schrift, die in
keiner Vorgabe steht, erscheint als „Eigene …“ mit ihrem Wert.

**Vorschläge für `bearbeiter.`** Die Vorschlagsliste beim Tippen kannte nur
`user.`, `custom.` und `oof.`, obwohl Hinweistext und Feldauswahl
`bearbeiter.*` anboten. Die erkannten Präfixe ergeben sich jetzt aus der
Liste der Felder selbst.

**Vorschau mit getrennter Person.** Live-Vorschau im Baukasten und die Seite
*Vorschau* haben eine Auswahl **Schreibt**. Mit einer anderen Person als dem
Inhaber zeigt die Vorschau, was beim Schreiben „im Auftrag von“ eines
geteilten Postfachs entsteht: `bearbeiter.*` aus dieser Person und die
Bedingung „nur wenn jemand für das Postfach schreibt“ erfüllt. Banner und
Disclaimer bleiben beim Inhaber, wie im Mailweg. Bisher setzte die Vorschau
immer den Inhaber ein. Die Auswahl erscheint nur bei Signaturvorlagen.

**Zu tun:** nichts.

## v1.12.51 — 2026-11-16 — Kampagnen: wählbar, welche Postfächer den Banner bekommen

Der Schalter „Übernahme erzwingen“ aus v1.12.49 unterschied nur, ob ein
Postfach Richtlinien übernimmt. Er erfasste damit den eigentlichen Fall nicht:
Ein Postfach oder eine Gruppe, für die bewusst kein Banner gilt, soll auch
während einer Kampagne ohne bleiben, alle anderen sollen den Banner der
Kampagne bekommen.

Unter *Signaturen → Kampagnen* steht jetzt **Übernahme erzwingen für** mit
drei Kästchen:

- **alle mit Richtlinien-Banner**: Postfächer mit Richtlinien-Übernahme, deren
  Richtlinie einen Banner hat
- **alle mit individuellem Banner**: Postfächer ohne Richtlinien-Übernahme
  mit eigenem Banner
- **alle ohne Banner**: Postfächer, die ohne Kampagne keinen Banner hätten,
  gleich ob über die Richtlinie oder einzeln

Maßgeblich ist der Banner, den das Postfach ohne Kampagne bekäme. Vorgabe
sind die ersten beiden, also alle Postfächer mit einem Banner. Mindestens ein
Kästchen muss gewählt sein. Die Kampagnenliste zeigt die Auswahl je Kampagne.

**Zu tun:** nichts. Bestehende Kampagnen gelten nach dem Update für alle
Postfächer mit Banner; Postfächer ohne Banner erreichen sie nicht mehr. Hatte
eine Kampagne in v1.12.49 „Übernahme erzwingen“ gesetzt, gilt sie weiter für
alle. Soll eine Kampagne auch Postfächer ohne Banner erreichen, öffne sie unter
*Signaturen → Kampagnen → Bearbeiten* und setze „alle ohne Banner“.

## v1.12.50 — 2026-11-16 — Baukasten: mehr Platz für Freitext und HTML-Code

Die Eingabefelder der Bausteine **Freitext** und **HTML-Code** waren 60 px
hoch und standen neben einer 110 px breiten Beschriftung, in einer Spalte von
rund 400 px. Längere Texte und Disclaimer ließen sich darin kaum bearbeiten.

Jetzt steht die Beschriftung über dem Feld, das Feld nutzt die volle Breite
der Karte und ist mindestens fünf (Freitext) bzw. acht Zeilen (HTML-Code)
hoch. Beim Öffnen richtet sich die Höhe nach dem vorhandenen Text, beim
Tippen wächst das Feld mit, bis 60 % der Fensterhöhe; danach rollt es. Der
HTML-Code erscheint in Festbreitenschrift, ohne Rechtschreibprüfung.

Neu ist **Groß bearbeiten** neben beiden Feldern: Die Eingabe öffnet sich fast
bildschirmfüllend (auf dem Telefon ganz). Jede Änderung geht sofort in den
Baustein; *Fertig*, Esc oder ein Klick daneben schließen. Die
Variablen-Vorschläge (`user.`, `custom.`) funktionieren auch dort und bleiben
im sichtbaren Bereich.

**Zu tun:** nichts.

## v1.12.49 — 2026-11-16 — Banner-Kampagnen respektieren Postfächer ohne Richtlinien

Ein Postfach, bei dem „Vorlagen-Richtlinien“ abgeschaltet ist, bekam trotzdem
den Banner jeder aktiven Kampagne, auch wenn dort kein Banner ausgewählt war.
Die Kampagne stand vor der Postfach-Einstellung und fragte nicht danach, ob
das Postfach Richtlinien übernimmt. Wer ein Postfach bewusst aus den
Richtlinien nahm, konnte es so nicht vor Kampagnen schützen.

Jetzt erreicht eine Kampagne solche Postfächer nur, wenn sie **Übernahme
erzwingen** trägt (neuer Schalter unter *Signaturen → Kampagnen*). Ohne den
Schalter behält das Postfach seinen eigenen Banner bzw. bleibt ohne. Für
Postfächer mit Richtlinien-Übernahme ändert sich nichts. Die Vorschauen
(Self-Service, Vorlagen) folgen derselben Regel.

Die Protokollzeile „HTML-Auto-Signatur unterdrückt …“ nennt jetzt die
tatsächlich angehängten Vorlagen (`angehängt: Banner …, Disclaimer …`). Bisher
stand dort immer `(banner+disclaimer)`, auch wenn eines davon gar nicht
zugewiesen war.

**Zu tun:** nichts. Soll eine laufende Kampagne weiterhin auch Postfächer ohne
Richtlinien-Übernahme erreichen, öffne sie unter *Signaturen → Kampagnen →
Bearbeiten* und setze „Übernahme erzwingen“.

## v1.12.48 — 2026-11-16 — Antwort-Signatur nur, wenn die EIGENE Signatur im Zitat steht

Ob eine Antwort die volle oder die Antwort-Signatur bekommt, hängt daran, ob
deine Signatur schon in der beantworteten Mail steht. Gezählt hat dabei aber
jede Kennung des Gateways im Zitat (`exo-sig-start`, `id="exo-sig-s"`,
`class="exo-gateway-sig"`), und die ist für alle Absender gleich. Folgen:

- Wer zum ersten Mal auf die signierte Mail eines Kollegen oder eines anderen
  Gateways antwortete, bekam nur die Antwort-Signatur. Das galt im Versand
  und im Verfassen-Add-in.
- War „Signatur-Stacking in Antwort-Ketten verhindern“ eingeschaltet (die
  Vorgabe), entfiel die Signatur in diesem Fall sogar ganz.

Jetzt zählt ein markierter Block nur, wenn er dir gehört: Trägt deine
Signatur Name oder Adresse des Postfachs, muss der Block sie tragen. Sonst
müssen mindestens die Hälfte ihrer Zeilen darin stehen. Firma, Anschrift und
Zentrale teilen Kollegen, Name und Adresse nicht. Ein geteiltes Postfach gilt
dabei als ein Absender: Antwortet eine zweite Person als info@ auf eine
Mail, die eine Kollegin als info@ signiert hat, bleibt es bei der
Antwort-Signatur. Die Protokollzeile `SIG-KETTE:` nennt jetzt, woran die
Kette erkannt wurde: Kennung der beantworteten Mail, Kennung im Zitat oder
Text der Signatur.

**Teams-Katalog-Knopf (aus v1.12.45) korrigiert.** Der Knopf fragte die
Berechtigung `AppCatalog.Submit` an. Sie erlaubt nur, ein Paket zur Prüfung
einzureichen, nicht es zu veröffentlichen. Microsoft lehnte den Upload deshalb
mit 403 ab, auch mit einem Global Admin. Jetzt fragt die Anmeldung
`AppCatalog.ReadWrite.All` an („Read and write to all app catalogs“). Diese
Berechtigung braucht eine Admin-Zustimmung; der Anmeldedialog bietet sie beim
ersten Mal an. Sie ist delegiert, das Token kann also nie mehr als das
angemeldete Konto selbst. Die Fehlermeldung bei 403 nennt jetzt beide
möglichen Ursachen (Rolle und Zustimmung) und gibt den Text von Microsoft
mit.

**Ankerlinks (aus v1.12.46).** Auf einem langsamen Gerät sprang der Browser
zum Ziel, bevor das Skript das Polster unter der Navigation setzte, und das
Ziel lag kurz unter der Navigation. Das Polster steht jetzt schon beim Laden
der Seite.

**Zu tun:** nichts. Beim ersten Klick auf „Im Teams-Katalog aktualisieren“
erscheint die Zustimmungsabfrage für „Read and write to all app catalogs“;
stimme als Admin zu.

## v1.12.47 — 2026-11-16 — Lange Message-IDs auch in selbst gebauten Antworten unverändert

Seit v1.9.136 bleiben lange Kopfzeilen auf dem Rückweg unverändert. Die
Message-ID von Exchange Online hat 85 Zeichen ohne Leerzeichen, und die
übliche Faltung bei 78 Zeichen hätte sie als RFC-2047-Wort kodiert
(`=?utf-8?q?=3CAAAPR00…?=`). Zwei vom Gateway selbst gebaute Antworten setzen
diese Kennung aber in `In-Reply-To` und `References` und serialisierten noch
mit der 78er-Faltung: die Antwort auf eine ACME-Challenge (Zertifikatsbezug
per Mail) und deren bereinigter Neubau auf dem Rückweg. Die Kennung kam dort
kodiert an und war damit für das Threading unbrauchbar. Jetzt serialisieren
alle Stellen über dieselbe Einstellung (CRLF, Faltung erst ab 998 Zeichen),
auch Benachrichtigungen, Rückläufermeldungen, Direktversand-Probe und
Abwesenheitsantwort.

**Zu tun:** nichts.

## v1.12.46 — 2026-11-16 — Ankerlinks zeigen die Karte ab ihrem Kopf

Ein Link auf eine Stelle innerhalb einer Seite, etwa aus den offenen
Aufgaben auf „Auto-Antwort-Ausnahme“ in der Einrichtung, scrollte das Ziel
unter die feste Navigation. Kopf und Schritt-Nummer der Karte lagen oberhalb
außer Sicht, sichtbar waren nur angeschnittene Knöpfe ohne Zusammenhang.
Jetzt steht die Karte, in der das Ziel liegt, mit ihrem Kopf direkt unter der
Navigation. Ist die Karte dafür zu hoch (etwa auf dem Telefon), steht das Ziel
selbst oben. Eingeklappte Bereiche um das Ziel öffnen sich. Das gilt auf
allen Seiten, auch für andere Sprünge, die nicht mehr unter die Navigation
rutschen.

**Zu tun:** nichts.

## v1.12.45 — 2026-11-16 — Teams-App per Knopf aktualisieren, Aufgaben mit Tätigkeitstitel, Test-Mail als HTML

- **„Im Teams-Katalog aktualisieren“** (Einrichtung → Add-in, Abschnitt Teams-App).
  Steht im Teams-Katalog eine ältere Fassung als im Paket des Gateways, lädt
  der Knopf das Paket als neue Fassung hoch. Das ist dasselbe Paket wie beim
  Download. Microsoft erlaubt das nur mit der Anmeldung eines Admins
  (Graph „Update teamsApp“). Das Konto braucht eine aktive Rolle Teams-Administrator
  oder höher; bei PIM aktiviere sie vorher. Danach liest das Gateway den
  Katalog neu. Erfolg meldet es nur, wenn die Fassung dort veröffentlicht ist.
  Eine bloß zur Prüfung eingereichte Fassung meldet es mit dem Weg zur
  Freigabe im Teams Admin Center. Das erste Hochladen bleibt bei *Integrierte
  Apps*, weil Graph dafür nur eine Einreichung zur Prüfung kennt.
- **Offene Aufgaben haben jetzt einen eigenen Titel, der sagt, was zu tun
  ist.** Bisher stand dort der Name der Prüfung, und der beschreibt den
  Sollzustand. Über einer offenen Aufgabe las sich „Bypass-Wächter aktuell“
  deshalb wie eine Erfolgsmeldung. Jetzt heißt sie „Bypass-Wächter
  aktualisieren“, entsprechend für alle Aufgaben.
- **Test-Mail.** Einrichtung (Schritt Verbindungstest & Abnahme) und
  Erweitert nutzen jetzt ein gemeinsames Formular mit Formatwahl: HTML
  (Vorgabe), HTML mit Text-Alternative (multipart/alternative, so sendet
  Outlook) oder Nur-Text. Bisher ging die Test-Mail aus der Einrichtung immer
  als Nur-Text hinaus, also nicht in der Form, in der Outlook sendet. Ohne
  Formatangabe sendet das Backend jetzt HTML; ein unbekanntes Format weist es
  ab, statt still auf Nur-Text zu wechseln.
- **Breite in Einstellungszeilen.** Speichern-Knöpfe und Auswahllisten in der
  Feldspalte nehmen ihre eigene Breite, statt sich über die ganze Zeile zu
  ziehen (etwa „Exchange Online erkennen an“, „Vorgeschaltete Firewall“,
  Log-Level, Zeitzone). Lange Auswahllisten bleiben auf die Spaltenbreite
  begrenzt.

**Zu tun:** nichts. Steht die Teams-App bei dir im Katalog auf einer älteren
Fassung, ist der Knopf unter Einrichtung → Add-in der kürzere Weg.

## v1.12.44 — 2026-11-16 — Bypass-Wächter: Azure-Anmeldung direkt am Wächter

Fehlte beim „Code aktualisieren“ oder „Entfernen“ eines Azure-Wächters die
Azure-Anmeldung, verwies eine Meldung auf „Wächter hinzufügen → Azure-Zugriff
holen“. Den Knopf gab es dort aber erst nach Wahl von „Azure Function“, also
war er nicht zu finden. Jetzt erscheint unter der Wächterliste „Azure-Anmeldung
öffnen“. Nach der Anmeldung läuft die Aktion von selbst weiter.

**Zu tun:** nichts.

## v1.12.43 — 2026-11-16 — Prüfungen: keine grünen Befunde mehr auf veralteten oder unvollständigen Grundlagen

Mehrere Prüfungen meldeten auf veralteten oder unvollständigen Grundlagen
„OK“, und einige Einstellungen bekamen nur neu angelegte Objekte:

- **Berechtigungen der Gateway-App.** „Exchange erreichbar“ verglich mit einer
  fest eingetragenen Auswahl von Rollen. Fehlten andere, etwa die für
  Abwesenheiten oder den Kalender, blieb der Punkt grün. Jetzt gilt dieselbe
  Liste, aus der die Einrichtung die Berechtigungen beantragt.
- **Anmeldung per Microsoft-Knopf.** Die Bootstrap-App braucht für SSO,
  Add-in-Anmeldung und Self-Service eine Web-Rückadresse und die
  ID-Token-Ausgabe. Die Einrichtung setzt beides, geprüft wurde es nie. Fehlte
  es, scheiterte die Anmeldung mit AADSTS700054. Jetzt prüfen es die Abnahme
  und „Anmeldung prüfen“; „In Entra ergänzen“ trägt es nach.
- **Azure-Wächter.** Regelname, Health-Adresse und Organisation setzte nur das
  Anlegen. Nach einer Umbenennung prüfte der Wächter die alte Regel. „Code
  aktualisieren“ zieht diese Einstellungen jetzt mit, und die Aufgabe
  „Bypass-Wächter aktuell“ meldet veraltete Einstellungen.
- **Fassung der Add-ins je Postfach.** Ein Fehler beim Abfragen in Exchange
  galt als „nicht installiert“, in der Abnahme als „entfällt“. Jetzt heißt er
  „nicht abgefragt“.
- **S/MIME-Schlüssel.** Ein Zertifikat ohne lokalen Schlüssel galt als „Key
  Vault“, auch wenn kein Key Vault eingetragen war. Das ist jetzt ein Fehler.
- **Routing-Regeln.** Die Prüfung aus v1.12.39 umfasst jetzt auch die
  Ausnahme für Kalenderelemente; „Ausnahme ergänzen“ setzt beide. Ein aktives
  Gate ohne Verteilerliste meldet die Abnahme jetzt selbst. Bisher tat das nur
  das Band, und nur mit eingerichtetem Bypass-Wächter.
- **Alter von Befunden.** Die Liste der Microsoft-Adressbereiche nennt ihren
  Stand und gilt nach drei Tagen ohne erfolgreichen Abruf als offen. Die
  Add-in-Fassung nennt den Zeitpunkt der letzten Postfachprüfung. Ein
  gemerkter Regelbefund bleibt sichtbar, auch wenn der Einrichtungsmerker
  zurückgesetzt wurde.

**Zu tun:** Abnahme ausführen. Neue offene Punkte zeigen ihren Weg: fehlende
Rollen über „Fehlende Berechtigungen erteilen“, die Anmeldung über
„Anmeldung prüfen“ → „In Entra ergänzen“, Wächter über „Code aktualisieren“,
Regel-Ausnahmen über Einrichtung → Schritt 6 → „Ausnahme ergänzen“.

## v1.12.42 — 2026-11-16 — Add-in-Fassung: Prüfung meldete nach einem Update fälschlich „aktuell“

Die Postfachprüfung vergleicht je Postfach die Fassung des Add-ins in Outlook
mit der Fassung, die das Gateway ausliefert. Diese Soll-Fassung entstand bisher
nur, wenn jemand das Manifest abrief. Ein per Adresse in „Integrierte Apps“
bereitgestelltes Add-in ruft Microsoft aber selten ab. Änderte ein
Gateway-Update das Manifest, blieb die gemerkte Soll-Fassung deshalb alt. Die
Prüfung verglich alt mit alt und meldete „aktuell“, obwohl Outlook noch das
alte Manifest hatte. So fehlte etwa das Ereignis „Empfänger geändert“ (seit
v1.11.56), und die interne Signatur schaltete beim Verfassen nicht um, ohne
dass eine Aufgabe erschien.

Jetzt bestimmt das Gateway die Soll-Fassung bei jeder Prüfung und beim Öffnen
der Einrichtung selbst, aus demselben Code, der das Manifest ausliefert.

**Zu tun:** Postfächer → „Status aktualisieren“. Erscheint danach die Aufgabe
„Verfassen-Add-in aktuell“: Einrichtung → Verfassen-Add-in → „Integrierte Apps
öffnen“ → Add-in → Aktualisieren. Exchange verteilt die neue Fassung danach
binnen bis zu 72 Stunden.

## v1.12.41 — 2026-11-16 — Verfassen-Add-in: eigenes Postfach auch bei abweichendem Anmeldenamen

Weicht der Anmeldename (UPN) einer Person von ihrer Hauptadresse ab (etwa
Kurzform bei der Anmeldung, Vor- und Nachname als Hauptadresse), hielt das
Verfassen-Add-in sie für die Bearbeiterin eines fremden Postfachs: Die
Anmeldung nannte den UPN, Outlook als Von-Adresse die Hauptadresse, und beide
wurden als Text verglichen. Die Signatur kam zwar aus dem richtigen Postfach,
aber Bausteine mit der Bedingung „Verfasser im fremden Postfach“ und die
Variable `bearbeiter` behandelten die Person wie eine zweite.

Jetzt zählt der Postfach-Eintrag (ExchangeGuid samt bekannter Adressen): Gehören
UPN und Von-Adresse zu demselben Postfach, ist es das eigene. Dieselbe Prüfung
nutzen der Aufgabenbereich (dort seit v1.11.51) und der Versand beim Vergleich
von `From` und `Sender`.

**Zu tun:** nichts.

## v1.12.40 — 2026-11-16 — Dateirechte: mitentstehende Verzeichnisse

- **Verzeichnisse, die beim Anlegen mit entstehen, bekommen 700.** Legt das
  Gateway für eine geschützte Datei einen Pfad mit mehreren neuen Ebenen an,
  bekam bisher nur die letzte Ebene 700; die darüber entstandenen erhielten die
  Vorgabe des Systems (im Container 755). Eine 600-Datei darin war damit nur
  halb geschützt: Name, Existenz und Größe blieben für andere Systembenutzer
  lesbar, der Inhalt nicht. Jetzt werden neu entstandene Ebenen ebenfalls auf
  700 gesetzt. Schon vorhandene Verzeichnisse bleiben unverändert. Bestehende
  Verzeichnisse mit Schlüsseln härtet ohnehin jeder Start.

**Zu tun:** nichts.

## v1.12.39 — 2026-11-16 — Abwesenheitsnotizen: fehlende Regel-Ausnahme erkennen und nachziehen

Die Routing-Regel leitet den gesamten Ausgang der aktivierten Postfächer ans
Gateway, auch die Abwesenheitsnotizen, die Exchange selbst verschickt. Diese
haben nach RFC 3834 einen leeren Umschlag-Absender. Auf dem Rückweg über den
Smarthost ordnet Exchange eine solche Mail dem Tenant nur über die Domäne des
Gateway-Zertifikats zu. Liegt die nicht unter einer Domäne des Tenants, lehnt
Exchange die Zustellung an externe Empfänger ab (`550 5.7.64 TenantAttribution`
oder `451 4.4.4`). Die Notiz bleibt in der Warteschlange, und auch „Freigeben“
scheitert dann.

Seit v1.9.88 nehmen die Regeln automatische Antworten aus (Kopfzeile
`Auto-Submitted` enthält `auto`), und Exchange verschickt sie selbst. Diese
Ausnahme bekamen aber nur neu angelegte Regeln. Ältere Regeln behielten den
alten Stand, und keine Prüfung im Gateway zeigte das. Eine schon vorhandene
getrennte S/MIME-Regel bekam die Ausnahme auf keinem Weg.

Neu:

- Das Gateway liest die Ausnahme an seinen Routing-Regeln (Signatur, ggf.
  S/MIME) einmal nach jedem Update und nach jeder Connector-Einrichtung. Fehlt
  sie, erscheint eine Aufgabe oben rechts, und die Abnahme meldet den Punkt
  „Routing-Regeln nehmen Abwesenheitsnotizen aus“.
- Einrichtung → Schritt 6 „EXO Outbound Connector + Transport Rule“ zeigt den
  Befund, mit „Regeln prüfen“ und „Ausnahme ergänzen“. Ergänzt wird nur diese
  eine Ausnahme; Gate, Connector und die übrigen Bedingungen bleiben. Ob es
  gewirkt hat, liest das Gateway danach aus Exchange nach.
- Die Regeltrennung (S/MIME-Weg) ergänzt die Ausnahme jetzt auch an einer schon
  vorhandenen S/MIME-Regel.
- Neben den Manifest-Adressen beider Outlook-Add-ins führt „Integrierte Apps
  öffnen“ direkt zur Liste im Microsoft 365 Admin Center. Die Aufgabe zur
  Add-in-Fassung verweist auf diese Stelle.

Eine Abwesenheitsnotiz, die schon in der Warteschlange liegt, lässt sich nicht
nachträglich zustellen. Lösche sie dort.

**Zu tun:** Erscheint nach dem Update die Aufgabe „Routing-Regeln nehmen
Abwesenheitsnotizen aus“: Einrichtung → Schritt 6 → „Ausnahme ergänzen“. Die
Regel wirkt nach etwa 15 Minuten.

## v1.12.38 — 2026-11-15 — Direktversand-Probe auch an externe Empfänger (Empfehlung)

Die tägliche Probe des Direktversands misst bisher nur, ob Post im eigenen
Tenant ankommt. Große Anbieter beurteilen eine eigene Versand-IP aber auch nach
ihrer Vorgeschichte und weisen bei zu viel Post vorübergehend ab (Gmail nennt
dafür ausdrücklich 4.7.28 und rät neuen Absendern, mit wenig Post zu beginnen).

Unter Einstellungen → Mail-Routing → Selbst zustellen → Tägliche Probe kannst du
jetzt bis zu fünf externe Testpostfächer eintragen, etwa je eines bei Gmail und
Outlook.com. Das Gateway schickt ihnen die tägliche Probe über denselben Weg und
liest aus dem Zustellprotokoll seines Postfix-Containers, was der fremde Server
geantwortet hat: zugestellt, verzögert oder abgelehnt, mit Antworttext. Das
Ergebnis steht je Adresse auf der Karte und im Tagesbericht und ändert die
Ampel der internen Probe nicht. „Zugestellt“ heißt nur, dass der Server des
Anbieters die Post angenommen hat; ob sie im Posteingang oder im Junk liegt,
sieht das Gateway nicht.

Der Postfix-Container legt dafür das Ende seines Zustellprotokolls in
`data/mta/postfix.tail` ab (Rechte 600, gehört dem Gateway). Er wird beim
Update mit neu gebaut.

**Zu tun:** nichts. Die externen Testpostfächer sind eine Empfehlung, keine Pflicht.

## v1.12.36 — 2026-11-15 — Neue Add-in-Fassung: „wird verteilt“ statt Aufforderung zum Aktualisieren

Stand ein Postfach noch auf einer älteren Fassung des Verfassen-Add-ins,
forderten Postfachprüfung und die Aufgabe „Verfassen-Add-in aktuell“ dazu auf,
das Add-in im Admin Center zu aktualisieren — auch dann, wenn das längst
geschehen war und Exchange die neue Fassung nur noch Postfach für Postfach
verteilt. Zu tun war in diesem Fall nichts.

Jetzt unterscheidet das Gateway drei Lagen, für Postfachprüfung und Aufgabe
gleich:

- **Noch kein Postfach hat die neue Fassung:** wie bisher eine Aufgabe mit dem
  Weg ins Admin Center (Integrierte Apps → Aktualisieren).
- **Mindestens ein Postfach hat sie:** Das Aktualisieren ist erledigt, Exchange
  verteilt (laut Microsoft bis zu 72 Stunden). Keine Aufgabe; in der
  Postfachliste steht neutral „wird verteilt“ (ℹ Hinweis statt ⚠ Warnung).
- **72 Stunden nach dem ersten aktuellen Postfach noch nicht da:** Aufgabe mit
  dem Hinweis, die Zuweisung zu prüfen (Add-in an alle zuweisen).

Den Zeitpunkt der Aktualisierung im Admin Center sieht das Gateway nicht; die
72 Stunden zählen ab der ersten Postfachprüfung, die ein Postfach auf der neuen
Fassung sah. Liegt noch keine Postfachprüfung gegen die aktuelle Fassung vor,
meldet die Abnahme „unbekannt“ statt „in Ordnung“.

**Zu tun:** nichts.

## v1.12.35 — 2026-11-15 — S/MIME-Eingangsregeln: Stand wird nach dem Neu-Erstellen gemerkt

Nach „Transport-Regeln neu erstellen“ (Einrichtung → S/MIME – Inbound
Transport-Regeln) merkt sich das Gateway, dass die Regeln dem aktuellen Stand
entsprechen. In v1.12.34 ging dieser Merker verloren, weil er über einen
Speicherweg geschrieben wurde, der nur bekannte Einstellungen annimmt. Die
Aufgabe „S/MIME-Eingangsregeln aktuell“ blieb deshalb nach dem Knopf offen,
obwohl die Regeln im Tenant richtig standen.

**Zu tun:** Wenn du in v1.12.34 schon „Transport-Regeln neu erstellen“
gedrückt hast, drücke den Knopf nach dem Update noch einmal; die Regeln selbst
ändern sich dabei nicht mehr.

## v1.12.34 — 2026-11-15 — Signierte Einladungen externer Absender laufen nicht mehr übers Gateway

Die Transportregel „SMIME Signed Inbound“ leitete jede signierte Mail von
außen ans Gateway, auch Besprechungsanfragen. Das Gateway nahm die Signatur ab
und stellte die Mail neu zu. Im Rückweg-Modus Graph++ geschieht das per Ablage
im Postfach, und dabei legt Exchange keinen Kalendereintrag an. Die Regel nimmt
Kalenderelemente jetzt aus (`ExceptIfMessageTypeMatches Calendaring`), wie es
die ausgehenden Gateway-Regeln schon tun. Exchange stellt signierte Einladungen
damit selbst zu, mit Kalendereintrag und Antwortknöpfen; die Signatur zeigt
Outlook selbst an. Das Absenderzertifikat sammelt das Gateway bei der nächsten
signierten normalen Mail desselben Absenders ein.

Verschlüsselte Einladungen sind von außen nicht als Kalenderelement erkennbar;
die Regel „SMIME Encrypted Inbound“ bleibt unverändert.

Der Soll-Abgleich der Tenant-Konfiguration meldet die fehlende Ausnahme als
Warnung.

**Zu tun:** Hast du die S/MIME-Eingangsregeln eingerichtet: Einrichtung →
S/MIME – Inbound Transport-Regeln → „Transport-Regeln neu erstellen“. Die
bestehenden Regeln werden dabei ergänzt, nicht ersetzt. Der Punkt erscheint
unter „Offene Aufgaben“, bis das erledigt ist.

## v1.12.33 — 2026-11-15 — Graph++: Eingang wahlweise per Graph statt IMAP; nicht bestätigte Signaturen mit Warnvermerk

**Eingang per Graph statt IMAP (Graph++, in Erprobung).** Post von externen
Absendern, die das Gateway bearbeitet hat – vor allem entschlüsselte
S/MIME-Post –, legt Graph++ bisher per IMAP APPEND in den Posteingang. Unter
*Erweitert → Zustellwege → Eingang per Graph statt IMAP* lässt sich jetzt
stattdessen die Graph-API wählen: Die Nachricht wird direkt als empfangene
Mail angelegt, mit Absender, Message-ID, Zeiten und Unterhaltung. Dieser Weg
trägt HTML mit eingebetteten Bildern, große Anhänge und Nur-Text.
Scheitert die Graph-Anlage, versucht das Gateway IMAP; scheitert auch das,
geht die Mail den bisherigen Weg bis zur Warteschlange – verloren geht nichts.
Mails, die noch verschlüsselt oder signiert sind (etwa wenn dem Gateway der
Schlüssel fehlt), gehen weiter per IMAP, weil die Graph-Anlage eine solche
Hülle nicht abbilden kann. Verschlüsselte oder signierte Einladungen externer
Absender kommen über den Graph-Weg als `.ics`-Anlage an, und die
Original-Kopfzeilen stehen nicht in der Nachricht. Der Tagesbericht zeigt bei
eingeschaltetem Graph-Weg immer die Zeile „Eingang abgelegt (Graph / IMAP)“ –
fällt alles auf IMAP zurück, ist sie orange.

**Nicht bestätigte Signatur: Hülle entfernt, Warnvermerk im Betreff.** Ließ
sich die S/MIME-Signatur einer eingehenden Mail nicht bestätigen (Inhalt
verändert, Aussteller unbekannt, Zertifikat passt nicht zum Absender), ging
die Mail bisher signiert weiter, und Outlook warnte selbst. Jetzt entfernt
das Gateway die Hülle auch dann – wie bei bestätigten Signaturen – und setzt
stattdessen den Vermerk „[Signatur nicht bestätigt]“ in den Betreff. Er
behauptet nie „signiert von …“, und eingesammelt wird dabei kein Zertifikat,
das nicht schon vorher eingesammelt worden wäre. Der Text ist unter
*Einstellungen → S/MIME → Betreff* anpassbar. Mit ausgeschaltetem „S/MIME-
Signaturen eingehender Mails entfernen“ bleibt es beim alten Verhalten.

**Zu tun:** nichts. Die Vorgabe bleibt IMAP. Nutzt du Graph++, kannst du den
neuen Weg unter *Erweitert* einschalten und im Tagesbericht verfolgen.

## v1.12.32 — 2026-11-15 — Graph-Rückfall in den Posteingang behält Message-ID, Sendezeit und Unterhaltung

Scheitern die anderen Zustellwege, legt das Gateway eingehende Post per Graph
als nachgebaute Nachricht direkt in den Posteingang. Dabei vergab Exchange
bisher eine neue Message-ID, als Sendezeit erschien die Einlieferzeit, und eine
Antwort landete in einer eigenen Unterhaltung statt beim Vorgänger. Jetzt
übergibt das Gateway beim Anlegen die Message-ID, die Sendezeit aus dem
Date-Kopf sowie In-Reply-To und References der Originalmail. Fehlt ein Wert oder
ist er ungültig, wird er weggelassen; ein unlesbarer Date-Kopf fällt auf die
Einlieferzeit zurück.

**Zu tun:** nichts.

## v1.12.31 — 2026-11-15 — Tägliche Probe des Direktversands

„Selbst zustellen eingerichtet“ hiess bisher nicht „kommt an“. Ob Postfix, DKIM,
DNS und Port 25 tragen und ob die Post im Junk-Ordner landet, merkte erst ein
Empfänger.

Jetzt schickt das Gateway einmal am Tag eine Mail über genau diesen Weg an ein
internes Postfach. Sie kommt über den eigenen MX zurück wie Post von aussen. Alle
15 Minuten prüft das Gateway per Graph, ob sie angekommen ist, in welchem Ordner
sie liegt und wie SPF, DKIM und DMARC ausgefallen sind; danach löscht es sie.
Grün ist die Probe nur, wenn die Mail angekommen ist und alle drei bestanden hat.
„Gesendet“ allein ist eine Warnung, der Junk-Ordner ebenfalls; fehlt die Mail nach
60 Minuten oder ist die letzte Probe älter als 26 Stunden, ist es ein Fehler.

Zu sehen ist das Ergebnis unter Einstellungen → Mail-Routing → Selbst zustellen
(dort auch „Probe jetzt“), im Tagesbericht als Zeile „Direktversand-Probe“
(immer, solange Selbst zustellen an ist) und in der Abnahme.

**Zu tun:** Nutzt du „Selbst zustellen“, trag unter Einstellungen → Mail-Routing
→ Selbst zustellen ein internes Postfach als Probe-Postfach ein (z. B. ein
geteiltes Postfach). Die App liest und löscht dort per Graph; ist ihr Zugriff
per RBAC for Applications auf bestimmte Postfächer eingegrenzt, nimm das
Probe-Postfach in den Bereich auf. Ohne Selbst zustellen ist nichts zu tun.

## v1.12.25 — 2026-11-15 — Oberfläche: Erweitert nach Zweck gegliedert

**Einstellungen → Erweitert** ist in fünf Abschnitte gegliedert statt in der
Reihenfolge, in der die Karten entstanden sind: *Betrieb & Ausfallsicherheit*,
*Zustellwege (Feinheiten)*, *Sicherheit am Eingang*, *Kompatibilität mit
Absender-Programmen* und *Diagnose & Support*. Alle Schalter, Felder und Sprungziele
(etwa `/advanced#maintenance`, `#watchdog`, `#quell-ip`) bleiben gleich. Die
Lexware-Korrektur heißt jetzt „Rechnungsmails aus Lexware lesbar machen“ und steht
unter Kompatibilität.

Mehrere Erklärtexte beschreiben jetzt, was eine Einstellung tut. Die Überschrift der Aufrufzählung auf der Übersicht heißt „Cloud-Aufrufe (Microsoft
Graph, Azure Key Vault)“, weil sie beides zählt. Der Proxy auf der Debug-Seite heißt
„Proxy für die Zertifizierungsstelle (ACME)“; er gilt für alle ACME-Aufrufe. Das
Exchange-Kopfzeilen-Labor auf der Debug-Seite ist eingeklappt.

**Zu tun:** nichts.

## v1.12.24 — 2026-11-15 — Port 587 mit Outlook Classic: kein Hängen nach STARTTLS, übliche Anmelde-Rückfragen, Meldungen ohne Zeichensalat

Drei Korrekturen am Submission-Listener (Port 587):

- **Kein Hängen nach STARTTLS.** Der Listener forderte beim TLS-Aufbau unter
  Umständen ein Client-Zertifikat an — dieselbe Erkennung, mit der Port 25
  Exchange Online am Zertifikat erkennt. Outlook Classic beantwortete die
  Anforderung nicht und das Senden lief ins Leere. Auf 587 spricht nie
  Exchange, sondern ein Programm oder Gerät mit Anmeldung; dort wird jetzt
  kein Zertifikat mehr angefordert. Port 25 bleibt unverändert.
- **AUTH LOGIN mit den üblichen Rückfragen.** Der Server fragte bei der
  Anmeldung „User Name“ und „Password“ jeweils mit einem Nullzeichen am Ende.
  Outlook Classic antwortete darauf nicht und brach nach 60 Sekunden ab. Jetzt
  lauten die Rückfragen „Username:“ und „Password:“, wie bei üblichen
  Mailservern.
- **Fehlermeldungen ohne Zeichensalat.** SMTP-Antworten müssen ASCII sein
  (RFC 5321). Meldungen mit Umlauten kamen in Outlook als „fÃ¼r“ an. Das
  Gateway schreibt Umlaute und typografische Zeichen jetzt in ASCII um
  („für“ → „fuer“, „—“ → „-“). Das gilt für alle Antworten, auch auf Port 25:
  Dort konnte die Ablehnung „Verschlüsselung fehlgeschlagen“ wegen des
  Umlauts bisher nicht gesendet werden. Die SMTP-Bibliothek brach beim
  Kodieren ab und antwortete stattdessen allgemein mit
  „500 Error: (UnicodeEncodeError) …“. Der Absender erfuhr dadurch nicht, woran
  die Zustellung gescheitert war.

**Zu tun:** nichts.

## v1.12.23 — 2026-11-15 — Telefonbreite: Darstellungsfehler auf mehreren Seiten behoben

Bei 320 und 393 px Fensterbreite ragte auf mehreren Seiten etwas aus dem Bild
oder wurde zusammengequetscht. Behoben:

- **Live-Protokoll:** Die Knöpfe „verbose“, „logging“ und die Verbindungsanzeige
  ragten bei 320 px aus dem Bild.
- **Postfächer** (Links zu Datenschutz und Nutzungsbedingungen) und **Relay**
  (Kommentarfeld beim Hinzufügen eines Geräts): Eingabefelder mit fester
  Mindestbreite von 320 px.
- **Vorschau:** Die Umschalter HTML / Plaintext / Quelltext brachen nicht um.
- **Anbindung & Lizenzen:** In der Liste der Rechtsdokumente stand der Titel
  in drei Zeilen à 90 px neben „Lesen“ und „PDF“.
- **Erweitert** (Kopf der Warteschlange) und **Debug** (Schritt D): Titel und
  Knöpfe brechen jetzt um.

**Zu tun:** nichts.

## v1.12.22 — 2026-11-15 — Band „Transportregel ohne Absender-Gate“

Die Signatur-Transportregel greift nur für Absender aus der Verteilerliste
des Gateways (Absender-Gate, `FromMemberOf`). Ist die Regel aktiv und das Gate
leer, läuft **jeder interne Absender** durchs Gateway. Kann das Gateway dann
nicht zustellen, staut sich die gesamte interne Post.

Die tägliche Regelabfrage des Gateways las bisher nur, ob die Regel aktiv ist
und ob sie eine Empfängerbedingung trägt. Ein leeres Gate fiel im Betrieb
nicht auf. Jetzt liest sie auch das Gate und zeigt bei aktiver Regel ohne Gate
ein rotes Band auf jeder Seite. Behoben wird das über **Postfächer →
Speichern**: Das setzt das Gate wieder auf die Verteilerliste.

Die Abfrage ist rein lesend und braucht keine zusätzliche Berechtigung.

**Zu tun:** nichts.

## v1.12.20 — 2026-11-15 — Mail-Routing: Seite nach Zweck gegliedert, Port 25 wird vor „Selbst per MX“ geprüft

Die Seite *Einstellungen → Mail-Routing* erklärt jetzt, was sie tut, statt ein
einzelnes Einsatzszenario zu beschreiben. Sie ist nach der Frage „Wohin geht
eine Mail?“ gegliedert:

- **Zielserver** (bisher „Weiterleitungsziele“): Server, an die das Gateway Post
  übergeben kann. Ein Ziel allein bewirkt nichts.
- **Regeln**: nach Absender-Tenant, nach Empfängerdomäne und für externe
  Empfänger, in dieser Reihenfolge geprüft. Der Hinweis, dass Domänen- und
  Externen-Regeln nur mit dem Rückweg „SMTP Port 25“ wirken, steht einmal oben
  statt versteckt in einer Karte. „Per-Empfänger-Routing“ heißt jetzt „Nur
  Postfächer weiterleiten, die nicht in Exchange Online liegen“ und ist
  eingeklappt.
- **Selbst zustellen** (bisher „Direktversand (eigener Postfix)“).
- **Wenn das Ziel ein lokaler Exchange ist** (bisher „Hybrid-Koexistenz“),
  eingeklappt, mit einem kurzen Sicherheitsabsatz.
- **Verlauf** (bisher „Durch das Gateway geroutet“).

Felder, gespeicherte Einstellungen und Schnittstellen sind unverändert.

**Port 25 vor „Selbst per MX zustellen“.** Läuft das Gateway in Azure, AWS oder
einer ähnlichen Cloud, ist Port 25 ausgehend dort in aller Regel gesperrt;
Zustellen geht dann nur über einen Smarthost. Wer „Selbst zustellen“ mit der
Betriebsart „Selbst per MX zustellen“ speichert, bekommt jetzt vorher
automatisch denselben Test wie mit „Port 25 prüfen“. Ist der Port gesperrt,
fragt die Seite nach; ohne Bestätigung wird nicht gespeichert. Gemessen wird die
tatsächliche Verbindung, nicht die Umgebung erraten — so greift es auch bei
Providern und Firmenfirewalls.

**Zu tun:** nichts.

## v1.12.19 — 2026-11-15 — Bypass-Wächter: Zeile auf dem Handy lesbar

In der Liste der Bypass-Wächter (Erweitert → Failover) standen die Knöpfe
„Code aktualisieren“, „Umbenennen“ und „Entfernen“ ohne Umbruch neben dem
Text. Auf dem Handy blieben für Name und Zustand nur wenige Zeichen, der Name
stand Wort für Wort untereinander. Jetzt rutschen die Knöpfe auf schmalen
Bildschirmen unter den Text.

**Zu tun:** nichts.

## v1.12.18 — 2026-11-15 — Neuer Einstellungsreiter „Mail-Routing“

Domänen-Routing, Direktversand und Hybrid-Koexistenz richtest du jetzt unter
**Einstellungen → Mail-Routing** ein. Bisher standen sie als Karten auf der Seite
*SMTP-Relay*. Die erscheint nur bei eingeschaltetem Relay, und die Karten nur mit
dem Anzeige-Schalter „Domänen-Routing“ bzw. „Hybrid-Koexistenz“ unter
*Einstellungen → Erweitert*. Wer den Direktversand ohne Relay nutzen wollte,
kam an die Einrichtung nicht heran.

- **Funktion und Einrichtung getrennt:** Das Hauptmenü *SMTP-Relay* zeigt den
  Betrieb (Statistik, Lernmodus, Geräte, Abgewiesene, Protokoll,
  Sende-Identitäten) und eine Zeile zum Stand des Routings mit dem Knopf
  *Einrichten*. Die Einrichtung liegt im neuen Reiter, unabhängig davon, ob das
  Relay aktiv ist.
- **Anzeige-Schalter entfallen:** Die beiden Schalter unter *Erweitert* haben
  nur Karten ein- und ausgeblendet, am Mailfluss änderten sie nichts. Mit dem
  eigenen Reiter sind sie überflüssig. Die gespeicherten Werte
  (`DOMAIN_ROUTING_ENABLED`, `COEX_ENABLED`) werden beim Start entfernt.
- Die Aufgabe „TLS am Rückweg“ verweist auf die Weiterleitungsziele im neuen
  Reiter.
- Schnittstellen und gespeicherte Routing-Daten sind unverändert.

**Zu tun:** nichts. Deine Ziele, Routen, DKIM-Schlüssel und die
Koexistenz-Parameter findest du unter *Einstellungen → Mail-Routing*.

## v1.12.17 — 2026-11-15 — Nur-Text-Mails: „Gesendete Elemente“ bleibt Nur-Text, Signatur im Protokoll

**Gesendete Elemente.** Ist „Gesendete Elemente aktualisieren“ eingeschaltet,
ersetzt das Gateway den Eintrag durch die versandte Fassung mit Signatur. Bei
einer Nur-Text-Mail wurde der Rumpf dabei in HTML verpackt (`<pre>`), der Eintrag
erschien danach als HTML-Mail. Jetzt bleibt er Nur-Text. Eine Nur-Text-Mail
**mit Anhang** wurde bisher gar nicht nachgebessert, weil nur nach einem
HTML-Teil gesucht wurde; sie wird jetzt ebenfalls aktualisiert. Dasselbe gilt
für Mails, die aus der Warteschlange freigegeben werden.

**Protokoll.** Jede eingefügte Signatur hinterlässt jetzt eine Zeile
`SIGNATUR: Vorlage '…' für … (Format[, Bearbeiter …])`. Bisher schrieb nur der
HTML-Weg etwas; bei einer signierten Nur-Text-Mail war im Protokoll nicht zu
sehen, ob und mit welcher Vorlage signiert wurde. Hat die Vorlage keine
Textfassung, meldet das Gateway das als Warnung.

**Zu tun:** nichts.

## v1.12.14 — 2026-11-15 — Baukasten: Baustein nur zeigen, wenn jemand für ein Postfach schreibt

Jeder Baustein im Baukasten hat die neue Einstellung **„Anzeigen wenn“**:
*Immer* (Vorgabe, wie bisher), *Verfasser im eigenen Postfach* oder
*Verfasser im fremden Postfach*.

Gedacht ist das für geteilte Postfächer. Eine Vorlage kann mit
`{{ bearbeiter.displayName }}` die Person zeigen, die schreibt, und daneben den
Namen des Postfachs. Das Verfassen-Add-in kennt diese Person immer. Das Gateway
kennt sie nur bei „Senden im Auftrag von“, weil dann der `Sender`-Kopf sie nennt.
Bei „Senden als“ fehlt dieser Kopf, und `bearbeiter` ist das Postfach selbst.
Ohne Bedingung stünde der Postfachname dann zweimal in der Signatur. Setzt du den
Baustein mit dem Postfachnamen auf *Verfasser im fremden Postfach*, erscheint er
nur, wenn die Person bekannt ist.

Die Einstellung wirkt in der HTML- und in der Text-Signatur, auch in zweispaltigen
Bausteinen. Verglichen wird die Adresse ohne Rücksicht auf Groß- und
Kleinschreibung. Unbekannte Werte werden ignoriert und gelangen nicht in die
Vorlage.

**Zu tun:** nichts. Bestehende Vorlagen bleiben unverändert.

## v1.12.12 — 2026-11-15 — Zurückkommender Graph-Versand wird geparkt statt verworfen

Schickt das Gateway eine Mail per Graph `sendMail` an Exchange zurück, trägt
sie die Gateway-Markierung `X-Sig-Applied`. Daran erkennt die Transportregel,
dass sie nicht noch einmal ans Gateway gehen soll. Beim Versand aus einem
**geteilten Postfach** kann Exchange diese Markierung verwerfen. Die Mail lief dann ein zweites Mal ans Gateway, mit
gleicher Message-ID und gleichen Empfängern. Die Duplikat-Sperre hielt das
für ein Duplikat, meldete „OK“, und die Mail wurde **nie zugestellt**. Es gab
keine Unzustellbarkeitsmeldung und keine Zahl, die es zeigte.

- **Rücklauf erkannt:** Ein Rücklauf ist bei Exchange eine neue Einlieferung
  und trägt eine andere `Network-Message-Id` als die erste. Ein echtes Duplikat
  wird weiter übersprungen. Ein Rücklauf kommt in die Warteschlange (Grund
  „Rücklauf“), und zwar in der Fassung des ersten Durchlaufs. Dazu erscheinen
  ein Hinweisband und eine Zeile im Tagesbericht.
- **Keine automatische Wiederholung:** Sie nähme denselben Weg und käme
  wieder zurück.
- **Sperre erst nach angenommenem Versand:** Die Duplikat-Sperre merkte sich
  eine Mail schon vor dem Versand. Scheiterte er, hielt sie den ersten
  Wiederholungsversuch aus der Warteschlange (nach einer Minute, Fenster 120 s)
  für ein Duplikat und meldete ihn als zugestellt. Jetzt merkt sie sich die
  Mail erst, wenn Graph den Versand angenommen hat.

Betroffen sind die Modi Graph-only und Graph++. Im Modus SMTP geht nur Post
von Sende-Identitäten über Graph.

**Zu tun:** nichts, das Update genügt. Steht nach dem Update das Band
„Nicht zugestellt: Rücklauf“ an, liegen dort Mails, die das Gateway früher
verworfen hätte.

## v1.12.11 — 2026-11-14 — Eingehende Post im Rückfallweg nicht mehr als Entwurf

Findet das Gateway für eingehende Post keinen Zustellweg (587, Graph sendMail
über den Empfänger), legt es die Nachricht per Graph direkt in den Posteingang
— zuerst als MIME, dann als JSON-Nachbau. Danach folgte bisher ein PATCH, der
sie als „nicht Entwurf“ markieren sollte. Der PATCH meldete Erfolg und wirkte
nie: `isDraft` lässt sich nach dem Anlegen nicht mehr ändern (Graph v1.0,
„Update message“), die Nachricht blieb ein Entwurf, und Outlook zeigte in einer
empfangenen Mail einen Senden-Knopf.

- **JSON-Nachbau:** Die Kennzeichnung als empfangene, ungelesene Nachricht
  (`PR_MESSAGE_FLAGS`) geht jetzt beim Anlegen mit — nur so wirkt sie.
- **MIME-Anlage:** bleibt ein Entwurf; beim MIME-Anlegen lässt sich die
  Kennzeichnung nicht mitgeben. Der wirkungslose PATCH entfällt, und das
  Protokoll sagt jetzt „als Entwurf“.

Der Weg wird nur erreicht, wenn alle regulären Zustellwege scheitern; im Modus
Graph++ stellt das Gateway eingehende Post per IMAP zu; der Rückfallweg greift
dort nur für Empfänger, bei denen das scheitert.

**Zu tun:** nichts — kommt mit dem nächsten Update.

## v1.12.10 — 2026-11-13 — dnspython 2.9.2

- **dnspython 2.9.0 → 2.9.2** (GHSA-vvf4-9x63-8xvv, CVE-2026-128089, CVSS 7.5):
  Eine präparierte DNS-Zonendatei konnte über einen WKS-Eintrag Speicher und
  Rechenzeit erschöpfen. Betroffen ist nur das Einlesen von Zonendateien
  (`from_text()`); das Gateway liest keine, es fragt DNS nur ab. Die
  Aktualisierung schließt die Lücke trotzdem.

**Zu tun:** nichts — kommt mit dem nächsten Update.

## v1.12.8 — 2026-11-13 — Verschlüsseln hängt nicht mehr am Schalter „Signieren“

- **Bisher:** War unter *Einstellungen → S/MIME* das automatische Signieren
  ausgeschaltet, schickte das Gateway bei „#enc“ eine Unzustellbarkeits-
  meldung „S/MIME ist für Ihr Postfach nicht freigegeben“ — auch wenn das
  Postfach freigegeben war.
- **Jetzt:** Verschlüsseln geht immer, wenn S/MIME für das Postfach
  freigegeben ist. Der Schalter betrifft nur das Signieren; bei ausgeschaltetem
  Signieren wird mit „#enc“ also nur verschlüsselt. Der Hinweis am Schalter
  sagt das jetzt.

**Zu tun:** nichts.

## v1.12.7 — 2026-11-13 — „#enc“: erst signieren, dann verschlüsseln

- **Bisher:** Mit „#enc“ wurde eine Nachricht nur verschlüsselt, nicht
  signiert. Nach dem Entschlüsseln sah der Empfänger nicht, von wem sie
  stammt; ohne „#enc“ dagegen wurde signiert.
- **Jetzt:** Die Nachricht wird zuerst signiert und dann verschlüsselt, wie
  es S/MIME vorsieht. Es gelten dieselben Schalter wie ohne „#enc“: Signieren
  für das Postfach, „#nodigsig“ im Betreff, S/MIME-Regeln. Mit „#nodigsig“
  wird weiterhin nur verschlüsselt.
- Geht die Nachricht ins Nachrichtenportal, bekommt das Portal die
  unsignierte Fassung — sonst stünde die Signatur dort als Anhang
  „smime.p7s“.

**Zu tun:** nichts.

## v1.12.6 — 2026-11-13 — Nachrichtenportal zeigt eingebettete Bilder (Logo der Signatur)

- **Fehler:** Ging eine Nachricht mit „#enc“ ins Nachrichtenportal, weil für
  den Empfänger kein Zertifikat vorlag, fehlte dort das Logo der Signatur:
  An seiner Stelle stand ein kaputtes Bild, und unter *Anhänge* erschien
  derselbe Bildteil als „image001.png 0 KB“. Eingebettete Bilder verweisen
  im HTML mit `cid:` auf einen Teil der Mail; das Portal zeigt die Nachricht
  im Browser, und der kennt diese Verweise nicht. Außerdem legte das Gateway
  jeden Teil mit Dateinamen als Anhang ab.
- **Jetzt:** Eingebettete Bilder stehen im Portal direkt im Text, als Bild
  im HTML selbst; als Anhang erscheint nur noch, was die Nachricht nicht
  einbettet. Ebenso in der Vorschau zurückgehaltener Mails (*Einstellungen →
  Erweitert → Wartungsmodus*). Anhänge unter 1 KB zeigt das Portal als „<1 KB“ statt
  „0 KB“.
- Betrifft nur neu angelegte Portal-Nachrichten; bestehende bleiben, wie sie
  sind.

**Zu tun:** nichts.

## v1.12.5 — 2026-11-13 — Key Vault austragen räumt die Ressourcen-ID mit ab

- **Fehler:** Wurde die Key-Vault-Adresse geleert oder auf einen anderen
  Vault geändert, blieb die gespeicherte Azure-Ressourcen-ID des bisherigen
  Vaults stehen. Die Einrichtung gibt sie an *Rolle sicherstellen (Crypto
  Officer)* weiter — nach einem Wechsel wäre die Rolle am alten Vault
  vergeben worden.
- **Jetzt:** Ändert sich die Adresse ohne neue Ressourcen-ID, wird die alte
  geleert; die Einrichtung ermittelt sie bei Bedarf über den Vault-Namen neu.

**Zu tun:** nichts.

## v1.12.4 — 2026-11-13 — Key Vault ohne Zugriff wird als Aufgabe gemeldet; Befund der Statusprüfung bleibt stehen

- **Fehler:** War ein Key Vault eingetragen, die App des Gateways aber ohne
  Rolle darauf, fiel das nirgends auf. Die Einrichtung zeigte
  „Konfiguriert“, die Postfach-Prüfung nannte den lokalen Schlüssel neutral
  „Lokaler Schlüssel — nicht in Key Vault“, und jeder S/MIME-Schlüssel blieb
  lokal.
- **Jetzt:** Das Gateway merkt sich den letzten Befund über die Rechte am
  Vault: beim Signieren, bei *Key Vault Status prüfen* und bei *Verbindung
  testen* (nur für den eingetragenen Vault). Antwortet der Vault mit 403,
  erscheint im Sammelpunkt *Offene Aufgaben* „Key Vault eingetragen, aber
  die App darf ihn nicht lesen“, und der Einrichtungsschritt zeigt „Kein
  Zugriff (403)“ statt „Konfiguriert“. Geschrieben wird der Befund nur, wenn
  er wechselt.
- **Fehler:** *S/MIME → Schlüsselverwaltung → Key Vault Status prüfen* zeigte
  den Befund und lud die Seite nach vier Sekunden neu. Dabei klappte die
  Schlüsselverwaltung zu und der Befund war weg. Die Seite lädt jetzt nicht
  mehr neu; „Stand“ wird an Ort und Stelle aktualisiert.
- Ebenso bei *Alle zu KV migrieren*: Dort ist das Neuladen nötig, weil sich
  die Zeilen darunter ändern. Danach klappt die Schlüsselverwaltung wieder
  auf und zeigt, wie viele Schlüssel migriert wurden.

**Zu tun:** Erscheint die Aufgabe „Key Vault nutzbar“, öffne *Einrichtung →
Azure Key Vault*, klicke *Verbindung testen* und dann *Rolle sicherstellen
(Crypto Officer)*. Brauchst du den Vault nicht, leere die Adresse und
speichere. Ob es dich betrifft, zeigt sich nach der ersten signierten Mail
oder nach *Verbindung testen*.

## v1.12.3 — 2026-11-13 — S/MIME: fehlende Rechte am Key Vault werden gemeldet

- **Fehler:** Antwortete der Key Vault beim Nachsehen nach dem Schlüssel eines
  Absenders mit 403 (keine Berechtigung), galt das wie „kein Schlüssel im
  Vault“. Das Gateway signierte dann ohne Meldung mit dem lokalen Schlüssel,
  auch im strengen Schlüsselmodus, der genau diesen Rückfall ausschließen
  soll. Ein Rechteproblem am Vault blieb so unsichtbar.
- **Jetzt:** 403, eine unerwartete Antwort oder ein fehlendes Zugriffstoken
  gelten als Störung des Vaults. Im strengen Modus wird dann nicht signiert;
  sonst signiert das Gateway weiter mit dem lokalen Schlüssel und schreibt
  eine Warnung ins Protokoll („keine Berechtigung, den Schlüssel … zu lesen“).
  „Kein Schlüssel im Vault“ (404) verhält sich wie bisher.
- Die Protokollzeile beim Einreihen in die Warteschlange hieß „Zustellung
  endgültig fehlgeschlagen“, obwohl danach automatisch wiederholt wird. Sie
  heißt jetzt „Zustellung fehlgeschlagen … in Warteschlange gelegt“.

**Zu tun:** nichts. Findest du die neue Warnung im Protokoll, fehlt der App
des Gateways die Rolle *Key Vault Crypto Officer* auf dem Vault: in der
Einrichtung beim Azure Key Vault *Verbindung testen* und dann *Rolle
sicherstellen (Crypto Officer)*.

## v1.12.2 — 2026-11-13 — Geteilte Postfächer: Signatur der Person wird ersetzt; Postfach-Prüfung kennt {{ bearbeiter }}

- **Fehler:** Schrieb jemand „im Auftrag von“ oder „als“ ein geteiltes
  Postfach, setzte das Verfassen-Add-in beim Öffnen die Signatur der Person.
  Den Wechsel der Von-Adresse bekommt es nur über das Ereignis „Absender
  geändert“ mit, also erst mit dem neuen Manifest (v1.11.56) und nicht in
  jedem Outlook. Das Gateway erkannte „im Auftrag von“, ließ die Signatur
  aber stehen, weil schon eine im Entwurf stand. Beim Empfänger stand die
  Signatur der Person unter einer Mail des geteilten Postfachs.
- **Jetzt:** Bei Post aus einem geteilten Postfach prüft das Gateway, ob die
  Add-in-Signatur im Entwurf zum geteilten Postfach gehört, und ersetzt sie
  sonst durch dessen Signatur. Maßgeblich sind die Zeilen, die nur das
  Postfach hat (Name, Funktion, Kontakt); gemeinsame Zeilen wie Firma und
  Anschrift zählen nicht. Geprüft wird gegen alle Vorlagen, die dort
  entstehen können (Signatur, Antwort-Signatur, interne, Auswahl im
  Knopf-Add-in). Bei „Senden als“ ist die schreibende Person dem Gateway
  unbekannt. Nennt eine Vorlage Postfach und Person in derselben Zeile, ersetzt
  das Gateway dort deshalb auch die richtige Add-in-Signatur; `{{ bearbeiter }}`
  nennt dann das geteilte Postfach selbst.
- **Übersicht:** Neue Zeilen „Geteiltes Postfach mit Add-in-Signatur“ und
  „davon Signatur der Person ersetzt“.
- **Fehler:** Die Postfach-Prüfung meldete jede Vorlage mit
  `{{ bearbeiter.* }}` als Fehler („'bearbeiter' is undefined“), obwohl sie
  beim Versand renderte. Prüfung und Versand bauen die Vorlagenvariablen
  jetzt an einer Stelle.

**Zu tun:** nichts.

## v1.12.1 — 2026-11-13 — Keine doppelte Zustellung nach einer Störung; Tenant-Weiterleitung wartet länger

- **Fehler:** Gab die einliefernde Stelle auf, bevor das Gateway geantwortet
  hatte, lieferte sie dieselbe Nachricht erneut ein. War die erste Fassung da
  schon wegen eines Zustellfehlers in der Warteschlange, kam mit jedem
  weiteren gescheiterten Versuch eine Kopie hinzu, und jede wurde später
  nachgestellt.
- **Jetzt:** Die Warteschlange erkennt eine erneute Einlieferung an
  Message-ID, Date-Kopf und Empfänger. Eine Nachricht, die schon wartet, wird
  nicht noch einmal eingereiht. Wird sie über einen späteren Versuch
  zugestellt, verschwindet die wartende Kopie für diese Empfänger. War sie
  bereits zugestellt, wird ein späterer gescheiterter Versuch nicht mehr
  eingereiht. Das Protokoll nennt jeden dieser Fälle. Ohne Message-ID oder
  Date-Kopf bleibt es beim bisherigen Verhalten. Der Date-Kopf gehört dazu,
  weil manche Geräte jede Nachricht mit derselben Message-ID schreiben. Das
  Gedächtnis für zugestellte Nachrichten (2 Tage) liegt im Speicher; nach
  einem Neustart gilt das bisherige Verhalten, es geht nichts verloren.
- **Tenant-Weiterleitung an ein zweites Gateway:** Die Weiterleitung gab nach
  30 s auf. Das Ziel wartet aber selbst bis zu 30 s auf seinen Rückweg zu
  Exchange, bevor es eine Nachricht einreiht und antwortet, und war damit
  regelmäßig knapp zu spät. Nach dem Senden der Daten wartet die
  Weiterleitung jetzt bis zu 240 s auf die Antwort (Verbindungsaufbau weiter
  30 s). Länger geht nicht: Das Gateway selbst schließt eine einliefernde
  Verbindung 300 s nach dem Datenbefehl. Die Weiterleitung läuft dafür in
  einem eigenen Thread und hält andere Verbindungen nicht mehr an.

**Zu tun:** nichts.

## v1.12.0 — 2026-11-13 — Zusammenfassung seit v1.11.29: interne Signatur, Senden aus geteilten Postfächern, „#enc“ ohne Klartext-Rückfall, klassisches Outlook

v1.12.0 fasst die Entwicklung seit v1.11.29 zusammen. Schwerpunkte:

- **Sicherheit:** „#enc“ geht bei gescheiterter Verschlüsselung nie mehr im
  Klartext hinaus (Portal oder Unzustellbarkeitsmeldung), S/MIME mit
  EC-Zertifikaten (v1.11.36–38). Das Diagnosepaket maskiert alle Geheimnisse,
  das Mail-Protokoll hält wirklich 7 Tage (v1.11.47).
- **Interne Signatur und geteilte Postfächer:** eigener Vorlagen-Slot „intern“
  für Post, die nur im Haus bleibt; Senden „im Auftrag von“ und aus geteilten
  Postfächern mit deren Signatur und S/MIME-Zertifikat (v1.11.52–56).
- **Verfassen-Add-in:** Signaturwechsel bei geänderten Empfängern oder
  geänderter Von-Adresse (neues Manifest, v1.11.56); zu große Signaturen
  erkannt (v1.11.41); Ereignis und Fassung des Add-ins im Protokoll, Hinweis
  am PC einschaltbar (v1.11.60).
- **Klassisches Outlook (winmail.dat):** Antwortketten und Add-in-Signatur
  erkannt, eingebettete Logos bleiben eingebettet, keine zweite Signatur
  (v1.11.58, v1.11.66).
- **Gesendete Elemente:** kein doppeltes Element mehr, wenn Exchange die Kopie
  verzögert findet (v1.11.59).
- **Abwesenheit:** wird zurückgenommen, wenn der Kalendertermin entfällt
  (v1.11.33).
- **Betrieb:** Warnband, wenn eigene Exchange-Post abgewiesen wird (v1.11.31);
  Bypass-Wächter übersteht Exchange-Störungen und ist aktualisierbar
  (v1.11.64); neue Installationen starten auf dem letzten Release (v1.11.63).

Die Einzelheiten stehen in den Einträgen v1.11.30 bis v1.11.67.

**Zu tun:** nichts über die Einträge v1.11.30 bis v1.11.67 hinaus. Im Kern
sind das zwei Punkte, und beide erscheinen im Sammelpunkt *Offene Aufgaben*
oben rechts:

- *Verfassen-Add-in:* Im *Microsoft 365 Admin Center → Einstellungen →
  Integrierte Apps* das Add-in aktualisieren und die Berechtigungen bestätigen
  (v1.11.56). Bis Microsoft die neue Fassung an die Postfächer ausliefert,
  können Stunden bis Tage vergehen; bis dahin arbeitet die bisherige weiter.
- *Bypass-Wächter als Azure Function:* *Erweitert → Bypass-Wächter → Code
  aktualisieren* (v1.11.64).

## v1.11.66 — 2026-11-12 — Interne Mails aus dem klassischen Outlook: Logo der Add-in-Signatur intakt, keine zweite Signatur

- Das klassische Outlook schickt Mails innerhalb der Organisation oft als
  `winmail.dat` (TNEF). Das Gateway packt sie aus. Zwei Fehler traten dabei auf,
  sobald das Verfassen-Add-in eine Signatur mit Logo gesetzt hatte:
  - **Logo defekt:** Eingebettete Bilder kamen als gewöhnlicher Anhang ohne
    Content-ID zurück. Das Logo stand als loses Bild über der Mail. An seiner
    Stelle zeigte Outlook „Das verknüpfte Bild kann nicht angezeigt werden“,
    OWA ein defektes Bild. Jetzt bleiben eingebettete Bilder mit ihrer
    Content-ID eingebettet (`multipart/related`). Echte Dateianhänge bleiben
    Anhänge.
  - **Zweite Signatur:** In `winmail.dat` schreibt Outlook das Kennzeichen des
    Add-ins ohne Anführungszeichen (`<div id=exo-sig-s>`). Das Gateway suchte nur
    die Schreibweisen mit Anführungszeichen, hielt die Signatur für fehlend und
    hängte seine eigene an. Jetzt prüft eine gemeinsame Erkennung alle
    Schreibweisen, und alle Prüfstellen nutzen sie: Signatur im Entwurf,
    Signatur in der Kette, Signatur im Zitat.

**Zu tun:** nichts.

## v1.11.64 — 2026-11-12 — Bypass-Wächter: übersteht Exchange-Störungen, Code aktualisierbar, verwaiste Wächter sichtbar

- **Wächter räumt die Exchange-Sitzung auf.** Bricht der Verbindungsaufbau zu
  Exchange Online im Azure-Wächter ab (etwa bei einer Störung bei Microsoft),
  meldete er bisher Fehler wie „Module could not be correctly formed. Please run
  Connect-ExchangeOnline again.“. Während einer solchen Störung kann er die
  Transportregel nicht schalten, und der Hinweis erscheint als Band in der
  Oberfläche. Nach Ende der Störung erholt er sich von selbst. Damit kein halb geladenes Sitzungsmodul aus einem abgebrochenen
  Versuch in den nächsten Lauf hineinwirkt, räumt er die Sitzung jetzt vor jedem
  Verbinden und nach jedem Fehler auf. Die cron-Variante startet ohnehin bei jedem Lauf eine frische
  PowerShell.
- **Code bestehender Azure-Wächter aktualisierbar.** Bisher lud das Gateway den
  Code des Wächters nur beim Anlegen hoch. Eine Korrektur wie die obige erreichte
  bestehende Wächter nie. Unter *Erweitert → Bypass-Wächter* zeigt jeder
  Azure-Wächter mit älterem Code jetzt „älterer Wächter-Code“ und den Knopf
  **Code aktualisieren**. Er nutzt denselben Weg wie das Anlegen und braucht den
  Azure-Login wie dort. Einstellungen und Token des Wächters bleiben unverändert.
- **Verwaiste Wächter werden gemeldet.** Ein Wächter, der aus dem Gateway
  entfernt oder ersetzt wurde, in Azure aber weiterläuft, meldet sich mit einem
  ungültigen Token. Er kann die Transportregel bei einem Ausfall aber weiterhin
  schalten, ohne dass das Gateway davon weiß. Bisher stand das nur als `401` im
  Zugriffsprotokoll. Jetzt steht einmal pro Stunde eine Warnung mit
  Absenderadresse im Protokoll, und die Wächterliste zeigt einen Hinweis.

**Zu tun:** Betreibst du einen Bypass-Wächter als Azure Function, öffne
*Erweitert → Bypass-Wächter* und klicke beim Wächter auf **Code aktualisieren**.
Die Aufgabe dazu steht oben rechts, bis alle Azure-Wächter aktuell sind. Zeigt
die Liste einen unbekannten Wächter, stoppe oder lösche ihn im Azure-Portal.

## v1.11.63 — 2026-11-12 — Neue Installationen starten auf dem letzten Release

- Die Erstinstallation (Azure-Vorlage, Azure Marketplace, `azure-vm-setup.ps1`)
  klonte das Repository und baute den Stand von `main`. Neue Installationen
  stehen aber auf dem Kanal **Stabil**. Ihr erster Stand war damit keiner, den
  ein Release freigegeben hatte, und ein Update auf Stabil bekamen sie erst mit
  dem nächsten Release angeboten. Jetzt checkt die Installation nach dem Klonen
  das letzte Release aus. Gibt es keines, bleibt sie wie bisher bei `main`.
  Update-Knopf und Erstinstallation nutzen dieselbe Regel.

**Zu tun:** nichts. Bestehende Installationen sind nicht betroffen; ihr Update
verhält sich wie bisher.

## v1.11.62 — 2026-11-12 — Verfassen-Add-in: Hinweis zum klassischen Outlook korrigiert

- Der Schalter „Hinweis … auch am PC anzeigen“ wirkt im klassischen Outlook
  erst nach einem Neustart von Outlook. Das klassische Outlook legt die Laufzeit
  des Add-ins lokal ab und erneuert sie nur beim Start. Im Web und im neuen
  Outlook gilt der Schalter ab der nächsten neuen Mail. Bisher stand in der
  Einrichtung pauschal „ab der nächsten neuen Mail“.

**Zu tun:** nichts.

## v1.11.60 — 2026-11-12 — Verfassen-Add-in: Ereignis und Fassung im Protokoll, Hinweis am PC einschaltbar

- Jeder Abruf des Verfassen-Add-ins nennt im Protokoll jetzt das auslösende
  Ereignis: `Verfassen-Add-in: Signatur 'Intern' für … geliefert (PC, Ereignis:
  Empfänger geändert)`. Die Ereignisse **Empfänger geändert** und **Absender
  geändert** registriert erst das Manifest ab v1.11.56. Taucht eines davon auf,
  hat Outlook die neue Fassung geladen. Solange nur **Start** erscheint, arbeitet
  der Client noch mit der älteren. Nach einem Manifest-Update muss man damit
  nicht mehr raten, ob die Verteilung angekommen ist.
- Die Laufzeit des Add-ins kommt bei jedem Start frisch vom Gateway und meldet
  ihre Fassung mit. Nimmt ein Client sie trotzdem aus einem Zwischenspeicher,
  steht `Laufzeit … aus dem Zwischenspeicher` in derselben Zeile.
- Neuer Schalter unter *Einrichtung → Add-in → Signatur automatisch beim
  Verfassen*: **Hinweis „Signatur … eingefügt“ auch am PC anzeigen**. Auf dem
  Handy erscheint die Zeile wie bisher immer. Am PC nennt sie zusätzlich den
  Auslöser (Empfänger oder Absender geändert). Der Schalter wirkt ab der nächsten
  neuen Mail, ohne das Manifest zu ändern. Vorgabe: aus.
- Die Beschreibung des Verfassen-Add-ins in der Einrichtung nennt jetzt Antworten
  sowie den Wechsel nach Empfängern und Absender. Bisher hieß es dort, Antworten
  und Weiterleitungen lasse das Add-in aus.

**Zu tun:** nichts. Das Manifest bleibt unverändert, eine erneute Bestätigung im
Admin Center ist nicht nötig.

## v1.11.59 — 2026-11-12 — Gesendete Elemente: kein doppeltes Element mehr nach Suchverzug

- Mit „Gesendete Elemente aktualisieren“ entfernt das Gateway nach dem Versand
  das unsignierte Original aus den Gesendeten Elementen des Absenders und
  behält die signierte Kopie, die beim Versand über die Graph-Schnittstelle
  entsteht. Dazu sucht es die Elemente mit derselben Message-ID nach 8, 28 und
  73 Sekunden. Fand der erste Durchgang nur **ein** Element, galt die Arbeit
  als erledigt: Das Element wurde nachgebessert und die Suche beendet. Die
  Suche von Exchange sieht ein frisch angelegtes Element aber erst mit
  Verzögerung. Die signierte Kopie war dann schon angelegt, nur noch nicht
  auffindbar, und erschien danach neben dem Original. Folge: zwei Einträge in
  den Gesendeten Elementen, einer signiert, einer nicht. Das betraf etwa jeden
  zehnten Versand und bestand seit v1.4.154.
- Jetzt bessert das Gateway ein einzelnes Element nach und sucht weiter. Taucht
  die Kopie in einem späteren Durchgang auf, wird das Original gelöscht. Taucht
  sie nicht auf, wie beim Rückweg über SMTP, bleibt das nachgebesserte
  Original. Am Ende steht im Protokoll, wenn keine zweite Kopie gefunden wurde.

**Zu tun:** nichts. Bereits doppelt vorhandene Einträge bleiben stehen; lösche
das unsignierte Element bei Bedarf von Hand.

## v1.11.58 — 2026-11-12 — Antworten als winmail.dat: Kette und Add-in-Signatur erkannt

- Manche Antworten gibt Exchange als `winmail.dat` (TNEF) an das Gateway
  weiter, etwa solche, die über die Graph-Schnittstelle oder bestimmte
  Clients beantwortet werden. Das Gateway entpackte sie erst beim Einsetzen der
  Signatur. Die Prüfungen davor — „bereits in dieser Kette signiert“, Signatur
  des Verfassen-Add-ins im Entwurf, interne Signatur — sahen dadurch kein HTML.
  Folge: Eine solche Antwort bekam die volle Signatur erneut statt der
  Antwort-Signatur, und eine vom Add-in gesetzte Signatur konnte ein zweites
  Mal angehängt werden. Jetzt wird TNEF vor allen Prüfungen entpackt.

**Zu tun:** nichts.

## v1.11.56 — 2026-11-12 — Interne Signatur; Senden aus geteilten Postfächern

### Interne Signatur
- Neue Zuordnung **Interne Signatur** unter *Postfächer* — global, je Gruppe
  (Gruppenregel „Interne Signatur“) und je Postfach. Sie gilt, solange
  **alle** Empfänger intern sind; ohne Zuordnung bleibt alles wie bisher.
- „Intern“ heißt: Postfach dieses Tenants **oder** Adresse unter einer eigenen
  (akzeptierten) Domäne. Bisher zählten nur Postfächer; Verteiler und Kontakte
  unter der eigenen Domäne galten als extern. Die Definition gilt jetzt auch
  für „Rein interne Mails auch signieren“.
- Das **Verfassen-Add-in** reagiert auf Änderungen der Empfänger: interne
  Signatur, solange alle intern sind, sonst die normale. Gesetzt wird nur, wenn
  sich die Wahl ändert.
- **Beim Versand** prüft das Gateway nach: Steht eine interne Signatur im
  Entwurf, ist aber ein externer Empfänger dabei, ersetzt es sie durch die
  normale. Eine interne Signatur geht damit nie nach außen. Kennzahl in der
  Übersicht: „Interne Signatur nach außen ersetzt“.
- Zwei Schalter unter *Einstellungen → Signatur → Erweitert*:
  - **Interne Signatur auch ohne Add-in anhängen** (Standard aus): Das Gateway
    hängt die interne Signatur auch an rein interne Mails, die ohne Add-in
    geschrieben wurden.
  - **Interne Signatur hat Vorrang vor der Antwort-Signatur** (Standard aus):
    In einer Antwortkette gilt sonst die Antwort-Signatur.

### Senden aus geteilten Postfächern
- **Im Auftrag von:** Exchange setzt dann den Umschlag-Absender auf die
  Person, die Von-Adresse auf das geteilte Postfach. Das Gateway nahm bisher
  Signatur und S/MIME-Zertifikat der Person. Jetzt gelten Signatur und
  S/MIME-Einstellungen des geteilten Postfachs, wenn es aktiviert ist.
  Signiert wird ausschließlich mit dessen Zertifikat; fehlt es bei
  eingeschaltetem S/MIME, geht die Mail unsigniert hinaus (Hinweis im
  Protokoll). Ist S/MIME für das geteilte Postfach aus, ist unsigniert der
  Normalfall.
- **Von-Adresse im Add-in:** Wechselt jemand im Entwurf die Von-Adresse auf ein
  aktiviertes geteiltes Postfach, setzt das Verfassen-Add-in dessen Signatur.
  Bisher blieb die persönliche stehen, und das Gateway hängte die des
  geteilten Postfachs dazu — zwei Signaturen.
- Neue Vorlagenvariable **`bearbeiter.*`** (dieselben Felder wie `user`, auch
  im Baukasten unter „Schreibende Person“): die Person, die schreibt — bei
  „im Auftrag von“ und beim Wechsel der Von-Adresse im Add-in die Person,
  sonst der Inhaber selbst. Damit kann die Signatur eines geteilten Postfachs
  den Namen der schreibenden Person tragen. Bei „Senden als“ ohne Add-in gibt
  Exchange keinen Hinweis auf die Person mit; dort steht der Inhaber.

**Zu tun:** Das Manifest des Verfassen-Add-ins hat zwei neue Ereignisse
(Empfänger und Von-Adresse geändert). Microsoft verlangt für jede Änderung an
einem Ereignis-Add-in eine neue Bestätigung: *Microsoft 365 Admin Center →
Einstellungen → Integrierte Apps → Verfassen-Add-in → Aktualisieren* und die
Berechtigungen bestätigen. Bis dahin arbeitet die bisherige Fassung weiter.
Der Sammelpunkt oben rechts zeigt, solange Postfächer noch die alte Fassung
bekommen.

## v1.11.55 — 2026-11-12 — S/MIME-Hülle behält „im Auftrag von“; Protokollstufe wirkt sofort

- **S/MIME und „Senden im Auftrag von“.** Signierte und verschlüsselte Mails
  übernahmen in die äußere Hülle nur einen Teil der Kopfzeilen; `Sender`
  fehlte. Bei „Senden im Auftrag von“ aus einem geteilten Postfach sah der
  Empfänger deshalb nur das geteilte Postfach, nicht die Person. Die Hülle
  übernimmt jetzt auch `Sender`, `Thread-Topic` und `Thread-Index` (Outlook
  ordnet Unterhaltungen danach). Die Liste steht an einer Stelle für alle
  Hüllen — signiert lokal, signiert über den Key Vault und verschlüsselt.
- **Protokollstufe.** Die Einstellung *Erweitert → Log-Level* erreichte bisher
  nur den Webserver; die Mailverarbeitung blieb auf der Stufe aus der
  Umgebungsvariable. Jetzt gilt die Einstellung für alles, und zwar sofort
  beim Speichern.

**Zu tun:** nichts.

## v1.11.54 — 2026-11-12 — Einrichtung: Zertifikat wird wieder an der App hinterlegt

- Beim Anmelden im Einrichtungsablauf (auch über die Aufgabe im Sammelpunkt)
  brach das Hinterlegen des Auth-Zertifikats mit „KeyCredentialsInvalidEndDate“
  ab. Das Gateway meldete Entra als Ablauf „jetzt + 3650 Tage“, gerechnet nach
  dem Erzeugen des Zertifikats — damit lag das gemeldete Ende hinter dem
  tatsächlichen Ablauf, und Entra lehnt das ab. Jetzt werden Beginn und Ende
  aus dem Zertifikat selbst übernommen. Betraf ebenso das Hinterlegen an
  Pool-Apps, die das vorhandene Zertifikat wiederverwenden.
- Ein abgebrochener Versuch ließ das bisherige Zertifikat unverändert; das neue
  wird erst nach erfolgreichem Hinterlegen gespeichert.

**Zu tun:** nichts. Ist die Aufgabe zum Zertifikat im Sammelpunkt noch offen,
führe sie nach dem Update erneut aus.

## v1.11.53 — 2026-11-12 — Diagnosepaket: Beleg der AVV-Zustimmung geht mit

- Mit jedem Diagnosepaket geht der Beleg der Zustimmung zur Vereinbarung zur
  Auftragsverarbeitung mit: Fassung, Prüfsumme des Texts, Zeitpunkt der
  Zustimmung und wer zugestimmt hat. Der Hub dokumentiert die Zustimmung zur
  Auftragsverarbeitung je Kunde.
- Zustimmungen speichern jetzt, wer zugestimmt hat. Für ältere Zustimmungen
  ist das nicht mehr zu ermitteln; ihr Beleg bleibt dort leer.

**Zu tun:** nichts.

## v1.11.52 — 2026-11-12 — Diagnose für Senden aus geteilten Postfächern

- Das Verfassen-Add-in übermittelt die Von-Adresse des Entwurfs. Weicht sie
  vom angemeldeten Nutzer ab — jemand schreibt aus einem geteilten Postfach —,
  steht das im Protokoll („Entwurf mit Von-Adresse …, angemeldet ist …“). Die
  eingefügte Signatur ändert sich dadurch noch nicht; sie bleibt die der
  angemeldeten Person.
- Auf Protokollstufe DEBUG schreibt der Handler alle Kopfzeilen eingehender
  Mails ins Protokoll (Werte gekürzt), etwa um zu sehen, welche Angaben
  Exchange bei „Senden als“ oder „Senden im Auftrag von“ mitgibt.

**Zu tun:** nichts.

## v1.11.51 — 2026-11-12 — Aufgabenbereich: 403 bei abweichendem UPN behoben

- Wich der Anmeldename (UPN) eines Postfach-Nutzers von seiner Hauptadresse
  ab, lud der Aufgabenbereich des Add-ins keine Signatur: „Fehler beim Laden:
  HTTP 403“. Outlook fragt mit der Hauptadresse an, die Anmeldung trägt den
  UPN, und die Prüfung „nur das eigene Postfach“ verglich beide als Text. Jetzt
  zählt der Postfach-Eintrag: Gehören UPN und abgefragte Adresse zum selben
  Postfach (Hauptadresse oder bekannte Adresse), wird geliefert. Ein fremdes
  oder nicht betreutes Postfach bleibt gesperrt. Das Verfassen-Add-in war nicht
  betroffen; es nimmt die Adresse aus dem Anmeldetoken.

**Zu tun:** nichts.

## v1.11.50 — 2026-11-12 — Vorlagen-Editor: zu große Signatur — erst Bilder verkleinern

- Der Hinweis auf eine für Outlook zu große Signatur nennt jetzt die
  eingebetteten Bilder mit ihrer Zeichenzahl und empfiehlt zuerst, sie zu
  verkleinern (Pixelmaße etwa doppelte Anzeigegröße, Fotos als JPG, Grafiken
  als optimiertes PNG). Eingebettete Bilder erscheinen beim Empfänger ohne
  Nachladen und sind deshalb meist die bessere Wahl; eine Bildadresse
  (https://…) ist der letzte Ausweg. Die Anzeigebreite im Baukasten verkleinert
  die Datei nicht.

**Zu tun:** nichts.

## v1.11.49 — 2026-11-12 — Datenschutzerklärung 1.4: Zahlungsabwicklung über Stripe

- Abschnitt *Eingesetzte Dienstleister* nennt jetzt die Zahlungsabwicklung
  über Stripe (Stripe Payments Europe, Limited, Dublin): welche Daten
  übermittelt werden, dass Karten- und Kontodaten direkt bei Stripe
  eingegeben werden und der Hub davon nur Zahlungsart und die letzten vier
  Ziffern erhält, dass Stripe für die Zahlungsabwicklung im Auftrag und für
  Betrugsvermeidung und Authentifizierung selbst verantwortlich handelt.
  Die Empfängerübersicht ist um Stripe ergänzt. Bisher fehlte Stripe in der
  Erklärung.

**Zu tun:** nichts.

## v1.11.48 — 2026-11-12 — Auftragsverarbeitung 1.2, Datenschutzerklärung 1.3

- **Vereinbarung zur Auftragsverarbeitung 1.2** (Diagnosepakete):
  - *Datenarten* nennen jetzt vollständig, was ein Diagnosepaket enthält:
    Systeminformationen, Protokolldateien der letzten Tage mit Adressen und
    Betreffzeilen, Stand laufender Zertifikatsbestellungen und beim
    Mailprotokoll zusätzlich Verarbeitungsdauer, Fehlermeldung und Adresse
    des einliefernden Geräts (höchstens 1.000 Einträge der letzten sieben Tage).
  - *Technische Maßnahmen*: ausschließlich HTTPS, tägliche automatische
    Löschung, keine Diagnosepakete in Datensicherungen des Hub, Löschung mit
    dem Kundenkonto, Protokoll von Abruf, Auswertung und Bericht.
  - *Unterauftragsverarbeiter*: Microsoft Ireland Operations Limited für den
    Betrieb des Hub auf Microsoft Azure (Region Nordeuropa) und für die
    E-Mail-Benachrichtigung über den Eingang eines Pakets. Der bisher genannte
    Entra Application Proxy wird nicht mehr eingesetzt.
- **Datenschutzerklärung 1.3**: Abschnitt *Eingesetzte Dienstleister* und die
  Empfängerübersicht nennen den Betrieb des Hub auf Microsoft Azure statt des
  Entra Application Proxy.

**Zu tun:** nichts. Vor dem nächsten Diagnosepaket fragt das Gateway die
Zustimmung zur Fassung 1.2 der Vereinbarung ab.

## v1.11.47 — 2026-11-12 — Sicherheit: Diagnosepaket maskiert alle Geheimnisse; Mailprotokoll wirklich 7 Tage; Hub nur über https

- **Geheimnisse im Diagnosepaket.** Das Paket für den Support maskierte
  Einstellungen über ein eigenes Suchmuster statt über die zentrale Liste der
  Geheimnisse. Dadurch gingen unter anderem der Hub-API-Schlüssel, der
  Lizenzschlüssel, der DigiCert-API-Schlüssel, die SMTP-Passwörter der
  Weiterleitungsziele und des Direktversands sowie die Client-Secrets im
  App-Pool (eine Liste, die das Suchmuster nicht durchsuchte) im Klartext mit.
  Jetzt gilt die zentrale Liste, zusätzlich ein Suchmuster auf jeder Ebene
  einschließlich Listen; Zugangsdaten in Adressen (etwa beim ACME-Proxy)
  werden entfernt.
- **Protokolldateien im Paket** werden von Tokens, Passwortangaben und
  privaten Schlüsseln bereinigt. Betreffzeilen bleiben enthalten; sie sind
  für die Fehlersuche nötig und in der Vereinbarung zur Auftragsverarbeitung
  genannt.
- **Abwesenheitstexte und Benutzerangaben** (Telefonnummern, Titel) stehen
  nur noch als Anzahl im Paket, nicht mehr mit Inhalt.
- **Mailprotokoll:** Das Paket enthielt nicht die letzten sieben Tage,
  sondern die neuesten 1.000 Einträge ohne Datumsgrenze — bei wenig Verkehr
  bis zu zwei Jahre. Jetzt sind es die letzten sieben Tage, höchstens 1.000
  Einträge.
- **Hub nur über https.** Die Hub-Adresse ließ sich auch mit `http://`
  speichern; API-Schlüssel und Diagnosepakete wären dann unverschlüsselt
  gegangen. Speichern verlangt jetzt `https://`, und eine früher gespeicherte
  `http://`-Adresse setzt die Hub-Verbindung aus (mit Warnung im Protokoll),
  statt unverschlüsselt zu senden.

**Zu tun:** Hast du vor dieser Fassung ein Diagnosepaket weitergegeben, erneuere
die darin enthaltenen Schlüssel und Kennwörter. Steht bei dir unter
*Einstellungen → Hub* eine Adresse mit `http://`, trage sie mit `https://` ein.

## v1.11.46 — 2026-11-12 — Update: neu gesetzte Release-Tags werden übernommen

- Das Update im Kanal *Stabil* holt Tags jetzt mit `git fetch --tags --force`.
  Bisher wies git ein auf dem Server neu gesetztes Tag ab („would clobber
  existing tag“) und behielt lokal die alte Fassung. Das Update selbst lief
  trotzdem weiter: Neue Tags kamen an, und das neueste wurde ausgecheckt.

**Zu tun:** nichts. Die Kanäle *Nightly* und *Entwicklung* folgen dem Zweig
und sind nicht betroffen. Im Kanal *Stabil* erscheint bis zum nächsten Update
im Update-Protokoll die Zeile „would clobber existing tag“; sie ist harmlos.

## v1.11.41 — 2026-11-12 — Add-in: zu große Signaturen erkannt; Fehler aus Outlook und PROXY-Abbrüche im Protokoll

- **Signaturen über 30.000 Zeichen.** Outlook nimmt in den Signaturbereich
  (`setSignatureAsync`) höchstens 30.000 Zeichen auf. Eine größere Vorlage —
  meist mit einem eingebetteten Bild — scheiterte beim Verfassen mit einer
  Meldung wie „Sys.ArgumentOutOfRangeException … Parameter name: data“, ohne
  Hinweis auf die Ursache. Jetzt:
  - Das Verfassen-Add-in fügt eine solche Signatur nicht ein und zeigt
    „Signatur … ist für Outlook zu groß (n Zeichen, erlaubt 30.000) – das
    Gateway fügt sie beim Versand an“. Das Gateway signiert die Mail beim
    Versand wie ohne Add-in.
  - Der Aufgabenbereich (Knopf „Einfügen“) setzt sie über den ganzen Text
    statt über den Signaturbereich; dort liegt die Grenze bei 1.000.000.
  - Der Vorlagen-Editor warnt bei einer Signaturvorlage, die über der Grenze
    liegt. Binde Logos als Bildadresse (https://…) ein statt eingebettet.
  - Das Protokoll nennt Vorlage, Postfach und Zeichenzahl.
- **Fehler aus Outlook im Gateway-Protokoll.** Was in Outlook schiefgeht —
  ein Hinweis des Verfassen-Add-ins, eine rote Zeile im Aufgabenbereich —
  sah bisher nur der Anwender. Beide Add-ins melden solche Fehler jetzt an
  das Gateway (`/api/addin/meldung`); sie erscheinen als Warnung
  „Outlook-Add-in meldet …“ mit Postfach, Outlook-Variante und Vorlage.
  Gekürzt auf 300 Zeichen, ohne Steuerzeichen, höchstens 30 Meldungen je
  Absender und Stunde. Auch ohne Anmeldung angenommen, weil ein gescheiterter
  Token-Abruf selbst eine der Ursachen ist; solche Zeilen sind als „ohne
  Anmeldung“ gekennzeichnet.
- **Aufgabenbereich: Abruf im Protokoll.** Jede gelieferte Signatur steht
  mit Vorlage und Zeichenzahl im Protokoll, eine Abweisung „nur das eigene
  Postfach“ mit beiden Adressen. Meldet der Aufgabenbereich einen HTTP-Fehler,
  ohne dass eine dieser Zeilen erscheint, kam die Antwort nicht vom Gateway
  (etwa von einer Firewall davor).
- **PROXY-Protokoll: Abbruch im Protokoll.** Ist im Feld *Vorgeschaltete
  Firewall (PROXY-Protokoll)* eine Adresse eingetragen, die den Vorspann nicht
  sendet, schließt das Gateway die Verbindung nach 10 Sekunden. Exchange
  meldet dann nur „451 4.4.0 Socket error: Connection closed by remote host“
  und hält die Post zurück; im Gateway-Protokoll stand nichts Verwertbares.
  Jetzt erscheint eine Warnung mit der Adresse und der Abhilfe.

**Zu tun:** nichts. Findest du im Protokoll „ohne gültigen PROXY-Vorspann
beendet“, leere unter *Einstellungen → Erweitert → SMTP-Quell-IP-Allowlist*
das Feld *Vorgeschaltete Firewall (PROXY-Protokoll)* oder schalte das
PROXY-Protokoll an der Firewall ein.

## v1.11.40 — 2026-11-11 — Portal-Benachrichtigung: Betreff

- Die Portal-Benachrichtigung trägt den Betreff „Verschlüsselte Nachricht
  von …“; er sagt dem Empfänger klar, was ihn erwartet.

**Zu tun:** nichts.

## v1.11.39 — 2026-11-11 — Betreff-Hinweise sichtbar in der Unterhaltungsansicht; „#enc“ bleibt im Haus

- Mails aus Outlook tragen neben dem Betreff die Kopfzeile `Thread-Topic`
  (Betreff ohne „AW:“). Exchange nimmt sie als Thema der Unterhaltung, wenn
  der Betreff auf ihr **endet**, und behandelt alles davor wie ein „AW:“.
  Ein vorangestellter Hinweis wie „[signiert von …] Angebot“ verschwand
  deshalb in der Unterhaltungsansicht von Outlook/OWA, obwohl er im Betreff
  stand. Wo das Gateway den Betreff umschreibt (Hinweise bei eingehender
  S/MIME-Post, entfernte Trigger wie „#nosig“, verschlüsselte Post), passt es
  `Thread-Topic` jetzt an.
- Bei verschlüsselter Post wird die ganze Nachricht samt Kopf verschlüsselt.
  „#enc“ wurde bisher erst danach aus dem äußeren Betreff entfernt; in der
  verschlüsselten Nachricht stand es weiter in Betreff und `Thread-Topic`
  und war beim Empfänger nach dem Entschlüsseln zu sehen. Es wird jetzt vor
  dem Verschlüsseln entfernt.

**Zu tun:** nichts.

## v1.11.38 — 2026-11-11 — „#enc“ ohne freigegebenes S/MIME: nicht versandt statt Klartext; Portal-Benachrichtigung neu formuliert

- **„#enc“ bei abgeschaltetem S/MIME:** Ist S/MIME für das Postfach des
  Absenders (oder insgesamt) nicht freigegeben, ignorierte das Gateway „#enc“
  und schickte die Mail **im Klartext**. Jetzt wird sie nicht versandt; der
  Absender erhält eine Unzustellbarkeitsmeldung („S/MIME ist für Ihr Postfach
  nicht freigegeben“). Das gilt für ausdrückliches Verlangen: den
  Betreff-Trigger und Verschlüsselungsregeln. Der automatische Weg über den
  Antwort-Tag „[verschlüsselt]“ bleibt in diesem Fall unverschlüsselt, weil
  den Tag auch ein fremder Betreff tragen kann.
- **Portal-Benachrichtigung:** Microsofts Spamfilter stufte die Benachrichtigung
  trotz bestandener SPF-, DKIM- und DMARC-Prüfung als Spam ein. Die Vorgabe
  ist neu formuliert: Betreff „<Betreff> (Nachricht von <Absender>)“ statt
  „Verschlüsselte Nachricht von …“, keine Schloss-Symbole, Knopf „Nachricht
  öffnen“, ein persönlicher Einleitungssatz. Der Satz, dass die Nachricht erst
  im Browser lesbar wird, bleibt. Hast du die Vorlage unter *Nutzer-Mails*
  angepasst, bleibt deine Fassung unverändert.

**Zu tun:** nichts.

## v1.11.36 — 2026-11-11 — Sicherheit: „#enc“ ging bei gescheiterter Verschlüsselung im Klartext hinaus; S/MIME mit EC-Zertifikaten

- **Fehler (sicherheitsrelevant):** Scheiterte die Verschlüsselung, obwohl für
  alle Empfänger ein Zertifikat vorlag, stellte das Gateway die Mail
  **unverschlüsselt** zu, und das Mail-Protokoll zeigte sie als
  „verschlüsselt“. Es galt nur der Fall „Zertifikat fehlt“ als Fehler (Portal
  bzw. Unzustellbarkeitsmeldung); eine gescheiterte Verschlüsselung lief
  durch. Ausgelöst wurde das von jedem Empfänger mit EC-Zertifikat (siehe
  unten).
- **Ebenso:** „#enc“ zusammen mit „#nodigsig“ schaltete die Verschlüsselung ab.
  Die Signatur zu unterdrücken ist kein Verzicht auf Verschlüsselung.
- **Jetzt:** Wer verschlüsseln will, schickt nie Klartext. Scheitert die
  Verschlüsselung, geht die Nachricht ins Nachrichtenportal (wenn aktiv),
  sonst erhält der Absender eine Unzustellbarkeitsmeldung „Verschlüsselung
  fehlgeschlagen — NICHT unverschlüsselt versandt“. Eine letzte Sperre vor
  dem Versand verweigert jede Mail, die verschlüsselt werden sollte und es
  nicht ist. Das Protokoll zeigt „Verschl. fehlgeschl.“, der Tagesbericht
  zählt die Fälle, „verschlüsselt“ erscheint nur noch, wenn verschlüsselt
  wurde.
- **EC-Zertifikate:** Zertifikate mit elliptischen Kurven (z. B. CASTLE,
  P-256) konnte das Gateway weder zum Verschlüsseln benutzen noch eine an sie
  verschlüsselte Mail entschlüsseln. Der eingebaute Weg kannte nur RSA, und
  `openssl smime` baut PKCS#7 ohne ECDH; beim Entschlüsseln brach es an jeder
  Hülle mit EC-Empfänger ab, auch wenn der eigene Empfänger darin RSA war.
  Beides geht jetzt über `openssl cms` (RSA-Empfänger weiter über den
  eingebauten Weg). Bisherige Formate entschlüsselt `cms` byte-identisch.

**Zu tun:** nichts über das Update hinaus — aktualisiere zeitnah. Betroffen
war nur Post mit „#enc“ (oder Verschlüsselungsregel bzw. Antwort auf eine
verschlüsselte Nachricht) an Empfänger mit EC-Zertifikat. Ob das bei dir
vorkam, zeigt das *Mail-Protokoll*: Aktion „S/MIME enc.“ an einen solchen
Empfänger.

## v1.11.35 — 2026-11-11 — Benachrichtigungen im Direktversand mit Textfassung

- Benachrichtigungen, die seit v1.11.34 über den Direktversand gehen, bestanden
  nur aus einem HTML-Teil. Sie tragen jetzt zusätzlich eine Textfassung
  (`multipart/alternative`), wie es jedes Mailprogramm schickt. Reines HTML
  ohne Textteil ist ein verbreitetes Merkmal, an dem Spamfilter ansetzen. Die
  Links stehen in der Textfassung ausgeschrieben.

**Zu tun:** nichts.

## v1.11.34 — 2026-11-11 — Benachrichtigungen an externe Empfänger folgen dem Direktversand

- Gateway-eigene Mails (Portal-Benachrichtigung, Einmalcode fürs Portal und
  alle übrigen Benachrichtigungen) gingen immer per Graph `sendMail` hinaus.
  Graph übergibt sie an den Exchange-Transport; dank der Gateway-Markierung
  laufen sie an der Transportregel vorbei und verlassen Exchange über
  Microsofts eigenen Ausgang. Steht die Route für externe Empfänger auf
  *Direktversand* oder einem eigenen Ziel, ist genau dieser Ausgang der Weg,
  den die Route umgehen soll — ist er für den Tenant gesperrt, kam die
  Benachrichtigung nie an (`550 5.7.708`), obwohl das Portal angelegt war.
- Jetzt geht eine Benachrichtigung an einen Empfänger, den die Route an
  Exchange vorbeiführt, als MIME denselben Weg wie jede andere ausgehende
  Post (Direktversand mit DKIM-Signatur). Für alle anderen Empfänger und in
  den Rückwegen Graph-only und Graph++ (dort wirkt Routing nicht) bleibt es
  bei Graph.

**Zu tun:** nichts.

## v1.11.33 — 2026-11-11 — Abwesenheit aus dem Kalender: wird zurückgenommen, wenn der Termin entfällt

- Die Kalender-Automatik schaltete die Abwesenheit nur **ein**: Bei einem
  Abwesend-Termin setzte sie sie für dessen Zeitraum auf „geplant“. Wurde der
  Termin danach gelöscht, blieb die Abwesenheit trotzdem stehen.
- Jetzt nimmt das Gateway eine Abwesenheit, die es selbst aus dem Kalender
  gesetzt hat, wieder zurück, sobald der Termin entfällt. Ist der Termin
  verschoben oder folgt ein weiterer, übernimmt es dessen Zeitraum. Hat
  jemand den Zeitraum von Hand geändert, bleibt er unangetastet.
- Wirkt beim nächsten Kalenderlesen, sofort mit *Kalender jetzt lesen*.
  Kann der Kalender nicht gelesen werden (kein Zugriff), wird nichts
  zurückgenommen.

**Zu tun:** nichts.

## v1.11.32 — 2026-11-11 — Abwesenheit: richtige Ursache bei fehlendem Zugriff, Band erst nach 2 Stunden

- Konnte das Gateway die Abwesenheit eines Postfachs nicht lesen, hieß es
  überall „MailboxSettings.ReadWrite ist nicht per Admin-Consent erteilt“.
  Häufig sperrt stattdessen die **Zugriffsrichtlinie der
  Gateway-App** das Postfach (Graph meldet `[RAOP] … AppOnly AccessPolicy`),
  etwa gleich nach dem Aktivieren eines neuen Postfachs. Das Gateway trägt es
  dann zwar in die Gruppe *… - App Scope* ein, Microsoft übernimmt die Freigabe
  aber erst nach bis zu 2 Stunden.
- Jetzt liest das Gateway die Ursache aus der Antwort von Graph. Übersicht,
  Bearbeiten-Fenster, Self-Service und Tagesbericht nennen sie richtig. Eine
  frische Freigabe gilt als normaler Übergang und nicht als Warnung.
- Neues Band **Abwesenheit: kein Zugriff auf … Postfach**, wenn der Zugriff
  länger als 2 Stunden fehlt, mit Postfach, Ursache und Abhilfe.

**Zu tun:** nichts.

## v1.11.31 — 2026-11-11 — Warnband, wenn eigene Exchange-Post abgewiesen wird

- Neues Band auf jeder Verwaltungsseite: **Post aus deinem Exchange Online
  wird abgewiesen**. Es erscheint, wenn das Gateway in den letzten 24 Stunden
  an Port 25 eine Mail abgewiesen hat, die die Kennung deines eigenen Tenants
  trägt. Das ist mit Sicherheit eigene Post und kein Scanner aus dem
  Internet; die Absender bekommen eine Unzustellbarkeitsmeldung. Häufigste
  Ursache ist eine Firewall, die die Absenderadresse umschreibt. Der Link
  führt zur Quell-IP-Prüfung.
- Die Abnahme meldet denselben Befund unter *Exchange Online wird am Eingang
  erkannt*, und der Tagesbericht hat eine Zeile *Eigene Exchange-Post
  abgewiesen*, sobald es vorkam. Der Text der Abnahme zur Erkennung am
  Zertifikat ist verständlicher formuliert.

**Zu tun:** nichts.

## v1.11.30 — 2026-11-11 — Postfächer: Spaltenbreiten der Gruppenrichtlinien

- In der Tabelle *Benutzerdefinierte Richtlinien* klaffte je nach
  Fensterbreite eine große Lücke zwischen *Gruppe* und *Betrifft*. Jetzt haben
  *Gruppe* und *Betrifft* eine feste Breite, und der übrige Platz geht an die
  Spalte *Vorlage*, in der auch die Add-in-Auswahl aufklappt.

**Zu tun:** nichts.

## v1.11.29 — 2026-11-11 — Add-in: wählbare Vorlagen je Gruppe

- Unter *Postfächer → Benutzerdefinierte Richtlinien* gibt es bei *Betrifft*
  die neue Option **Add-in-Auswahl**. Damit legst du je Gruppe fest, welche
  Vorlagen ihre Mitglieder im Outlook-Add-in wählen können, etwa je Firma die
  Vorlagen mit dem passenden Markenauftritt. Bisher ging das nur für einzelne
  Postfächer oder für alle.
- Ist jemand in mehreren solchen Gruppen, kann er die Vorlagen aller dieser
  Gruppen wählen. Wer in keiner ist, bekommt wie bisher die Auswahl aus
  *Vorlagenrichtlinien → Add-in*. Die Standardvorlage des Postfachs bleibt immer
  wählbar.
- Durchgesetzt wird die Auswahl auf dem Server: Das Add-in liefert eine nicht
  freigegebene Vorlage nicht aus. Umbenannte Vorlagen werden in den Listen
  mitgeführt.

**Zu tun:** nichts.

## v1.11.27 — 2026-11-11 — Baukasten: Bausteine in Kasten und Spalten verschieben

- Jeder Baustein hat in seinen Einstellungen ein Feld **Verschieben nach**.
  Damit lässt er sich in einen Kasten oder eine Spalte eines Zweispalters
  bringen und wieder heraus auf die Hauptebene. Bisher ging das nur durch
  Löschen und Neuanlegen.
- Angeboten werden nur Ziele, die auch *+ Block hinzufügen* dort anbietet: Ein
  Kasten bleibt auf der Hauptebene, ein Zweispalter kann in einen Kasten, aber
  nicht in eine Spalte.

**Zu tun:** nichts.

## v1.11.26 — 2026-11-11 — Abwesenheit: „Kalender jetzt lesen“ und wann ein Termin wirkt

- Die Abwesenheits-Übersicht zeigt jetzt, wann der Abgleich zuletzt lief, wie
  oft der Kalender gelesen wird und **bis wann** ein neuer Abwesend-Termin
  spätestens wirkt. Der Abgleich läuft alle 10 Minuten, den Kalender liest er
  aber nur alle *Kalender neu lesen alle* Stunden (Vorgabe 6). Ein neuer Termin
  wirkte deshalb erst nach bis zu gut sechs Stunden, ohne dass das irgendwo
  stand.
- Neuer Knopf **Kalender jetzt lesen**: Er liest die Kalender aller
  aktivierten Postfächer sofort neu und gleicht die Abwesenheit ab.

**Zu tun:** nichts.

## v1.11.25 — 2026-11-11 — Vor- und Nachname als Standardvariablen

- `user.givenName` (Vorname) und `user.surname` (Nachname) stehen jetzt wie
  `user.displayName` als Standardvariablen bereit: im Baustein *Feld*, in der
  Vorschlagsliste beim Tippen, in der Variablenübersicht unter
  *Einstellungen → Signatur* und als Postfach-Überschreibung. Bisher ließen sie
  sich nur als eigene Variable auf das Entra-Feld abbilden. Solche eigenen
  Variablen funktionieren unverändert weiter.

**Zu tun:** nichts.

## v1.11.24 — 2026-11-11 — Exchange Online am Zertifikat erkennen (auch hinter einer Firewall mit Source-NAT)

- **Neu: Das Gateway erkennt Exchange Online auch am Client-Zertifikat.**
  Exchange Online legt beim Einliefern ein Zertifikat auf
  `mail.protection.outlook.com` vor. Es ist dasselbe, an dem ein Exchange vor
  Ort im Hybrid-Betrieb Exchange Online erkennt (am 11.11.2026 an beiden Stellen
  mit gleicher Seriennummer gemessen). Bisher galt allein die Absenderadresse.
  Ein Gateway hinter einer Firewall, die die Absenderadresse auf ihre eigene
  umschreibt, wies deshalb jede Mail mit `554 5.7.1 Access denied` ab.
- Neu unter *Einstellungen → Erweitert → SMTP-Quell-IP-Allowlist*: **Exchange
  Online erkennen an**
  - *Adresse oder Zertifikat* (Vorgabe): Eines von beiden genügt. Das
    Zertifikat wird nur angefordert, wenn die Adresse nicht reicht. Verbindungen,
    die bisher angenommen wurden, laufen unverändert.
  - *Adresse und Zertifikat*: Beides wird verlangt.
  - *nur Adresse*: Verhalten bis v1.11.23.
- Erkannt wird am Namen und an der Zertifikatskette, nicht an einem bestimmten
  Zertifikat. Ein Zertifikatswechsel bei Microsoft bleibt so ohne Folgen,
  solange die Kette zu einer bekannten Wurzel führt. Mitgeliefert wird die
  Wurzel „DigiCert Global Root CA“, auf die das heutige Zertifikat zurückgeht
  und die in der allgemeinen CA-Liste nicht mehr steht.
- Die Prüfung der Tenant-Kennung bleibt in jeder Stufe bestehen: Das
  Zertifikat belegt „aus Exchange Online“, nicht „aus deinem Tenant“.
- Die Abnahme zeigt unter *Exchange Online wird am Eingang erkannt* die Stufe
  und wie viele Mails am Zertifikat bzw. nur am Zertifikat erkannt wurden.
- Der Messschalter `SMTP_CLIENTZERT_BEOBACHTEN` entfällt; ein gesetzter Wert
  wird beim Start entfernt.

**Zu tun:** nichts. Läuft dein Gateway hinter einer Firewall mit Source-NAT
und hast du dafür die Firewall-Adresse als *vorgelagertes Gateway* oder im
Feld *Vorgeschaltete Firewall* eingetragen, kannst du den Eintrag nach einer
erfolgreichen Testmail wieder entfernen.

## v1.11.19 — 2026-11-11 — Port 25: genauer Grund bei abgebrochenem TLS

- Bricht ein TLS-Aufbau an Port 25 an einem Zertifikat ab, nennt die
  Protokollzeile jetzt auch die Prüfmeldung, etwa „unable to get local issuer
  certificate“ (Wurzel unbekannt) oder „unsuitable certificate purpose“
  (falscher Verwendungszweck). Bisher stand dort nur
  „SSLCertVerificationError“, und die beiden Fälle waren nicht zu
  unterscheiden.

**Zu tun:** nichts.

## v1.11.16 — 2026-11-11 — Firewall mit Source-NAT: Weg ohne PROXY-Protokoll benannt

- Der Hinweis unter *Erweitert* nennt jetzt den Weg für Firewalls ohne
  PROXY-Protokoll: Trage ihre Adresse auf der Relay-Seite mit der Rolle
  *vorgelagertes Gateway* ein. Sie gilt dann wie der Exchange-Connector, die
  Herkunftsprüfung bleibt wirksam. Voraussetzung ist, dass die Firewall Port 25
  nur aus Microsofts Exchange-Online-Bereichen weiterleitet. Schalte dazu
  *Post ohne Tenant-Kennung abweisen* ein.
- Mit der Rolle *Gerät* gehört die Adresse nicht in die Geräteliste: Dort
  greifen die Relay-Grenzen, und eingehende Post mit fremdem Absender wird
  abgewiesen.

**Zu tun:** nichts.

## v1.11.15 — 2026-11-11 — Erweitert: Knopf des Firewall-Felds in der üblichen Form

- Der Speichern-Knopf beim Feld *Vorgeschaltete Firewall* hat jetzt dieselbe
  Darstellung wie die übrigen Speichern-Knöpfe der Seite.

**Zu tun:** nichts.

## v1.11.14 — 2026-11-11 — Port 25 hinter einer Firewall: PROXY-Protokoll

- **Gateway hinter einer Firewall mit Source-NAT.** Leitet eine Firewall Port 25
  weiter und schreibt dabei die Absenderadresse auf ihre eigene um, sieht das
  Gateway Exchange Online nur als diese interne Adresse. Die Quell-IP-Prüfung
  weist dann jede Mail eines aktivierten Postfachs mit `554 5.7.1` ab. In der
  Liste *Abgewiesen* erscheint die Firewall mit „nicht in der Geräteliste“.
- Das Gateway versteht jetzt das **PROXY-Protokoll** (v1 und v2), mit dem eine
  vorgeschaltete Firewall oder ein Proxy die ursprüngliche Absenderadresse
  mitliefert. Neu unter *Einstellungen → Erweitert → SMTP-Quell-IP-Allowlist*:
  das Feld *Vorgeschaltete Firewall (PROXY-Protokoll)*. Nur von dort
  eingetragenen Adressen wird der Vorspann angenommen, und von ihnen wird er
  verlangt. Andere Verbindungen, etwa Geräte im eigenen Netz, bleiben
  unberührt. Die Ursprungsadresse gilt für die ganze Sitzung, auch nach
  STARTTLS: für die Quell-IP-Prüfung, das Relay, die Herkunftsprüfung und das
  Protokoll. Ungültige Angaben werden beim Speichern abgelehnt.
- Der bessere Weg bleibt eine Weiterleitung ohne Source-NAT. Die interne
  Adresse der Firewall gehört
  nicht in die Geräteliste: Über sie käme sonst alles, was die Firewall an
  Port 25 durchlässt.

**Zu tun:** nichts. Die Einstellung ist leer und damit aus.

## v1.11.13 — 2026-11-11 — Baukasten: Variablen-Vorschläge auch in einzeiligen Feldern

- Die Vorschlagsliste für `user.…` und `custom.…` erschien nur in
  mehrzeiligen Feldern (Freitext, HTML-Code). In den einzeiligen Feldern der
  Bausteine fehlte sie: Link des Logos, Präfix, Anzeigetext, Social-URL.
  Platzhalter wurden dort trotzdem richtig ausgewertet. Jetzt erscheint die
  Liste auch dort.

**Zu tun:** nichts.

## v1.11.12 — 2026-11-11 — Postfachprüfung: Vorlagenfehler wieder vor fehlendem Konto

- Die in v1.11.11 eingeführte Meldung „Entra-Konto zu dieser Adresse nicht
  gefunden“ stand vor der Vorlagenprüfung. Eine kaputte oder fehlende Vorlage
  wurde dadurch bei einem nicht gefundenen Konto nur als Warnung gemeldet.
  Jetzt wird zuerst die Vorlage geprüft. Ob das Konto gefunden wurde, sagt
  der Profilabruf selbst; eine zweite Graph-Abfrage entfällt.

**Zu tun:** nichts.

## v1.11.11 — 2026-11-11 — Signatur: Benutzerdaten auch bei abweichendem UPN

- **Leere Signaturdaten bei einzelnen Postfächern.** Das Gateway fragte das
  Entra-Profil mit der Mailadresse ab (`GET /users/{adresse}`). Graph nimmt
  dort aber nur Objekt-ID oder UPN an. Wich der UPN von der Mailadresse ab
  (z. B. `…@contoso.onmicrosoft.com` oder eine andere Schreibweise des Namens),
  kam 404 zurück. Die Signatur entstand dann mit leerem Profil: kein Name,
  keine Funktion, keine auf Entra-Felder gemappten Variablen wie Vor- und
  Nachname. Betroffen waren immer nur genau diese Postfächer.
  Jetzt sucht das Gateway in diesem Fall über die Mailadresse und die
  Proxy-Adressen (`mail`, `proxyAddresses`) und nimmt den Treffer, wenn es
  genau einer ist. Eine Aliasadresse als Absender findet damit ebenfalls das
  richtige Konto.
- **Health-Check sagt, was fehlt.** Statt „Benutzerdaten unvollständig
  (displayName leer)“ meldet die Prüfung jetzt „Entra-Konto zu dieser Adresse
  nicht gefunden“, wenn kein Profil gefunden wird. Die alte Meldung ließ auf
  einen fehlenden Namen in Entra schließen, obwohl einer da war.
- **CSP-Berichte:** Der erste gemeldete Verstoß wird sofort gespeichert. Bisher
  blieb er in der ersten Minute nach einem Systemstart nur im Speicher.

**Zu tun:** nichts. Ein nicht gefundenes Profil wurde nie zwischengespeichert;
die nächste Mail nach dem Update bekommt die vollständigen Daten.

## v1.11.9 — 2026-11-11 — Baukasten: Unterstreichung, verlinktes Logo, sortierte Postfachliste

- **Unterstreichung in allen Bausteinen mit Schriftschnitt.** Bisher bot nur
  der Freitext „Unterstrichen“ an. Jetzt haben es auch Grußformel, Name, Feld,
  Anschrift und die Link-Bausteine (Telefon, Mobil, E-Mail, Website,
  Buchungslink, Social Media). Der Name lässt sich außerdem kursiv setzen.
  Bei Links liegt die Unterstreichung am Link selbst, ein Präfix wie „Tel:“
  bleibt ohne. Beim Übernehmen einer vorhandenen Signatur wird eine
  Unterstreichung jetzt mit übernommen.
- **Logo mit Link.** Der Logo-Baustein hat ein optionales Feld „Link“. Ein
  Klick aufs Logo öffnet dann das Ziel, etwa die Firmenwebseite. Erlaubt sind
  dieselben Ziele wie im Freitext (`https://`, `http://`, `mailto:`, `tel:`)
  oder ein Platzhalter wie `{{ user.website }}`. Ein anderes Ziel wird
  verworfen, das Logo bleibt stehen. Beim Übernehmen einer vorhandenen
  Signatur wurde der Link eines verlinkten Logos zwar erkannt, beim Erzeugen
  aber nicht ausgegeben. Er bleibt jetzt erhalten.
- **Postfachliste der Live-Vorschau alphabetisch.** Exchange liefert die
  Postfächer in keiner verlässlichen Reihenfolge. Die Liste im
  Signatur-Editor und auf der Vorschau-Seite ist jetzt nach Anzeigename
  sortiert. Groß-/Kleinschreibung spielt keine Rolle, Umlaute zählen wie ihr
  Grundbuchstabe. Dieselbe Sortierung gilt für die
  Postfachverwaltung.

**Zu tun:** nichts.

## v1.11.7 — 2026-11-11 — Content-Security-Policy: Verstöße werden gesammelt

- Die Weboberfläche schickt seit Längerem eine Content-Security-Policy im
  Modus „nur berichten“ mit, aber ohne Adresse für die Berichte. Kein Browser
  hat deshalb je einen Verstoß gemeldet, und es ließ sich nicht sagen, was
  die Richtlinie brechen würde, wenn man sie durchsetzt.
- Jetzt melden Browser Verstöße an das Gateway. Es zählt sie je Art
  (Direktive, blockierte Quelle, Seite) und speichert keine vollständigen
  Adressen, damit dort keine Tokens landen. Die Liste ist auf 100 Arten
  begrenzt.
- Die Abnahme nennt die gemeldeten Arten unter *Keine Verstöße gegen die
  geplante Content-Security-Policy*. Durchgesetzt wird die Richtlinie
  weiterhin nicht. Die Liste ist die Grundlage dafür.

**Zu tun:** nichts.

## v1.11.6 — 2026-11-11 — Abhängigkeiten mit bekannten Lücken angehoben

- Vier festgenagelte Pakete hatten veröffentlichte Lücken und sind
  angehoben:
  - `cryptography` 50.0.0: Die betroffene PKCS#7-Entschlüsselung benutzt das
    Gateway nicht.
  - `PyJWT` 2.15.0.
  - `urllib3` 2.8.0.
  - `certifi` 2026.10.18: Entfernt eine Zertifizierungsstelle, deren
    Zwischenzertifikate kompromittiert sind.

**Zu tun:** nichts. Die neuen Fassungen kommen mit dem Update.

## v1.11.4 — 2026-11-11 — Herkunftsprüfung: Zähler, strenger Modus, Abnahme

- Post aus dem Exchange-Weg mit der Kennung eines **fremden** Tenants weist
  das Gateway ab. Fehlte die Kennung ganz, wurde die Post angenommen und nur
  im Protokoll vermerkt. Das bleibt die Vorgabe, ist jetzt aber sichtbar:
  Unter *Erweitert → Quell-IP-Allowlist* steht, wie viele Mails ohne Kennung
  angenommen wurden, gemessen an allen geprüften. Der Tagesbericht nennt
  die Zahl, sobald sie über 0 liegt.
- Neuer Schalter **„Post ohne Tenant-Kennung abweisen“** am selben Ort.
  Eingeschaltet antwortet das Gateway auf solche Post mit `554`. Geräte aus
  der Relay-Liste und angemeldete Einlieferungen über Port 587 sind
  ausgenommen, sie tragen nie eine Kennung.
- Die Abnahme hat zwei neue Punkte. *Herkunftsprüfung streng* empfiehlt den
  Schalter, sobald 200 Mails ohne einen Fall ohne Kennung geprüft sind, und
  nennt sonst die Zahl der Fälle zum Klären. *Quell-IP-Allowlist geladen*
  meldet, wenn die Liste der Exchange-Adressbereiche leer ist; dann lässt
  die Prüfung jede Quelle durch.

**Zu tun:** nichts. Zeigt die Abnahme die Empfehlung, schalte den neuen
Schalter ein.

## v1.11.3 — 2026-11-11 — Anmeldung: Kennwortwechsel und Rollenentzug beenden Sitzungen

- Eine Anmeldung an der Weboberfläche galt bisher ihre vollen 8 Stunden,
  auch nachdem das örtliche Kennwort geändert oder einem Entra-Konto die
  Rolle entzogen war. Wer das Kennwort wechselte, weil es bekannt geworden
  war, sperrte damit niemanden aus.
- Jetzt prüft das Gateway bei jeder Anfrage: Eine örtliche Anmeldung gilt nur
  mit dem gerade gültigen Kennwort; ein Wechsel beendet alle anderen örtlichen
  Sitzungen, die eigene läuft mit neuem Merkmal weiter. Eine Entra-Anmeldung
  gilt nur, solange das Konto unter *Zugangsdaten → Entra-Konten (SSO)* mit
  derselben Rolle eingetragen ist; Entfernen oder Herabstufen wirkt sofort.
  Self-Service-Anmeldungen aus Outlook und Teams sind nicht betroffen.

**Zu tun:** nichts. Örtlich angemeldete Sitzungen enden mit dem Update
einmalig; melde dich danach neu an.

## v1.11.2 — 2026-11-11 — Backup optional mit Passwort

- Unter *Update & Backup → Backup erstellen* lässt sich jetzt ein Passwort
  angeben. Das Backup wird dann als Ganzes verschlüsselt (AES-256-GCM,
  Schlüssel per scrypt aus dem Passwort) und als `.gwbak` heruntergeladen.
  Ohne das Passwort ist es nicht lesbar; es lässt sich auch nicht
  zurücksetzen. Ohne Passwort entsteht wie bisher ein ZIP.
- Wiederherstellen (auch in der Ersteinrichtung) erkennt ein verschlüsseltes
  Backup am Dateianfang und fragt nach dem Passwort. Ein falsches Passwort
  oder eine veränderte Datei wird abgewiesen, bevor etwas geschrieben wird.
- Das Passwort geht nur im Rumpf einer Anfrage an das Gateway, nie in eine
  Adresse; die fertige Datei lässt sich genau einmal abholen.

**Zu tun:** nichts. Bewahrst du Backups außerhalb des Gateways auf, nutze
künftig ein Passwort und verwahre es getrennt vom Backup.

## v1.11.1 — 2026-11-11 — Portal-Benachrichtigung: Gateway-Markierung gesetzt

- Die Benachrichtigung über eine Nachricht im Secure Message Portal geht vom
  Postfach des ursprünglichen Absenders aus. Ist dieses Postfach im Gateway
  aktiviert, führte die Transportregel die Benachrichtigung erneut über das
  Gateway, weil ihr die Gateway-Markierung fehlte. Jeder andere Weg, auf dem
  das Gateway Post an Exchange zurückgibt, setzte sie bereits. Ohne die
  Benachrichtigung lässt sich die Nachricht im Portal nicht öffnen. Jetzt tragen alle
  Benachrichtigungen, die das Gateway per Graph versendet, die Markierung.

**Zu tun:** nichts.

## v1.11.0 — 2026-11-11 — Release: Sicherheit bei S/MIME und TLS, Update-Kanäle, Azure Marketplace, Direktversand

Mit v1.11.0 beginnt eine neue Release-Reihe. Sie fasst die Entwicklung seit
v1.10.0 zusammen und bringt vor allem die Sicherheitskorrekturen aus
v1.10.110 bis v1.10.117 in den Kanal *Stabil*: Prüfung eingehender
S/MIME-Signaturen, Adress- und Ausstellerprüfung der Empfängerzertifikate,
Zertifikatsprüfung bei ausgehendem TLS, Sperre des Auslieferungs-Kennworts
und Literale in PowerShell-Skripten. Dazu kommen die Update-Kanäle, das
Angebot im Azure Marketplace, der Direktversand und der Sammelpunkt für
offene Aufgaben. Die Einzelheiten stehen in den Einträgen v1.10.1 bis
v1.10.117.

**Zu tun:** nichts über die Einträge v1.10.1 bis v1.10.117 hinaus. Was dort
zu tun ist, erscheint im Sammelpunkt *Offene Aufgaben* oben rechts.

## v1.10.117 — 2026-11-11 — PowerShell: Einstellungswerte nur noch als Literal im Skript

- Die Skripte für Exchange Online entstehen im Gateway als Text. Einige
  setzten Einstellungswerte roh ein: den Gateway-Namen und die Mitgliederliste
  beim Verteiler für Benachrichtigungen, Gateway- und Regelnamen bei den
  Prüfungen von Connector und S/MIME-Regeln, die Postfachliste beim Abruf der
  Bookings-Adressen. Teils standen sie in doppelten Anführungszeichen, in denen
  PowerShell Ausdrücke auswertet. Ein Gateway-Name mit Sonderzeichen konnte so
  das Skript brechen oder einen Befehl einschleusen, mit den Rechten der
  Exchange-Anmeldung. Ändern konnte den Namen nur, wer als Administrator
  angemeldet ist.
- Jetzt geht jeder Wert über einen gemeinsamen Baustein und steht in
  einfachen Anführungszeichen.

**Zu tun:** nichts.

## v1.10.115 — 2026-11-11 — S/MIME eingehend: Vermerk nur für den angezeigten Absender, Durchsicht des Altbestands

- **Vermerk „signiert von …“ nur, wenn das Zertifikat auf den From-Kopf
  lautet.** Seit v1.10.110 genügte ein Zertifikat für die Adresse im
  Sender-Kopf. Der Empfänger sieht aber From als Absender; der Vermerk
  bescheinigte damit einer anderen Adresse die Echtheit, und weil die
  Signatur entfernt wurde, konnte Outlook den Widerspruch nicht mehr zeigen.
  Passt das Zertifikat nur auf den Sender-Kopf, bleibt die Mail jetzt signiert
  und ohne Vermerk; eingesammelt wird das Zertifikat weiterhin, unter seiner
  eigenen Adresse.
- **Herkunft je Empfängerzertifikat.** Jedes Zertifikat im Bestand trägt
  jetzt, wie es hineinkam: eingesammelt, freigegeben, hochgeladen oder
  wiederhergestellt. Konfigurationsexport und -import nehmen die Angabe mit.
- **Durchsicht des Altbestands.** Die Nachprüfung aus v1.10.110 ließ
  Zertifikate ohne bekannten Aussteller im Bestand, weil sich eingesammelte
  nicht von hochgeladenen unterscheiden ließen. Darunter konnten
  selbst ausgestellte sein, die bis v1.10.109 ohne Ausstellerprüfung
  eingesammelt wurden. Die Nachprüfung läuft nach dem Update einmal erneut und
  legt solche Zertifikate auf der S/MIME-Seite unter **„Zertifikate zur
  Durchsicht“** vor. Bis du entscheidest, wird weiter mit ihnen verschlüsselt.

**Zu tun:** Erscheint die Aufgabe „Empfängerzertifikate ohne bekannten
Aussteller durchgesehen“, gehe auf *S/MIME → Zertifikate zur Durchsicht* und
entscheide je Zeile: **behalten**, wenn du das Zertifikat kennst (etwa von der
eigenen Zertifizierungsstelle eines Partners), sonst **entfernen**. Im Zweifel
beim Partner nachfragen.

## v1.10.113 — 2026-11-10 — Auslieferungs-Kennwort erlaubt nur das Ändern

- Solange für die Weboberfläche das Auslieferungs-Kennwort gilt (`admin`,
  Compose-Weg ohne eigenes `WEBUI_PASSWORD`), lässt die örtliche Anmeldung
  damit nur noch eines zu: in *Einrichtung → Schritt 1* ein eigenes Kennwort
  setzen. Seiten führen dorthin, API-Aufrufe antworten mit 403. Bisher
  meldete das Kennwort voll an. Assistent und Sammelpunkt wiesen darauf hin,
  gesperrt war aber nichts. Eine Anmeldung über Entra (SSO) ist nicht
  betroffen. Auch VMs aus der Azure-Vorlage sind es nicht, dort gilt von
  Anfang an das im Portal vergebene Kennwort.

**Zu tun:** nichts, wenn du ein eigenes Kennwort gesetzt hast. Sonst setzt
du es nach der Anmeldung in *Einrichtung → Schritt 1*.

## v1.10.112 — 2026-11-10 — Ausgehendes TLS prüft das Zertifikat der Gegenstelle

- **Rückweg an Exchange Online, Unzustellbarkeitsmeldung, IMAP-Ablage:** Das
  Gateway prüft jetzt Zertifikat und Hostnamen der Gegenstelle. Bisher war
  die Verbindung zwar verschlüsselt, die Gegenstelle aber nicht geprüft,
  sodass TLS gegen einen Mittelsmann auf dem Weg nicht schützte. Bei der
  IMAP-Ablage (Graph++) betraf das auch die Anmeldung per OAuth-Token. Der
  Smarthost `*.mail.protection.outlook.com` besteht die Prüfung.
- **Eigene Weiterleitungsziele** (*SMTP-Relay → Weiterleitungsziele*) haben
  den neuen Schalter **„Zertifikat prüfen“**. Neue Ziele prüfen ab Werk.
  Bestehende Ziele behalten ihr bisheriges Verhalten ohne Prüfung, damit ein
  Ziel mit IP-Adresse oder eigenem Zertifikat nach dem Update nicht
  scheitert. Die Tabelle zeigt sie als „ohne Prüfung (übernommen)“. Läuft
  ein Ziel ohne Prüfung, steht das bei jeder Übergabe im Protokoll.
- Neue Aufgabe „TLS-Rückweg mit Zertifikatsprüfung“. Sie meldet übernommene
  Ziele und einen Smarthost, der als IP-Adresse eingetragen ist.

**Zu tun:** Hast du eigene Weiterleitungsziele, öffne unter *SMTP-Relay →
Weiterleitungsziele* jedes Ziel mit „Bearbeiten“. Schalte „Zertifikat
prüfen“ ein, wenn der Host ein Name mit gültigem Zertifikat ist, sonst lass
es aus. Dann speichern. Steht der Exchange-Smarthost als IP-Adresse in der
Konfiguration, trage dort den Namen `<tenant>.mail.protection.outlook.com`
ein. Der Sammelpunkt oben rechts zeigt beides an, solange es offen ist.

## v1.10.110 — 2026-11-10 — Eingehende S/MIME-Signaturen werden geprüft

- **Betreff-Vermerk „signiert von …“ nur noch nach Prüfung.** Bisher kam der
  Name aus dem beigelegten Zertifikat, und die Signatur wurde entfernt, ohne
  dass sie geprüft war. Jetzt muss dreierlei stimmen: die Signatur über den Inhalt, die
  Adresse im Zertifikat (gegen den From- oder Sender-Kopf, RFC 8550 §3) und
  eine Kette zu einem bekannten oder freigegebenen Aussteller. Stimmt etwas
  nicht, geht die Mail **unverändert signiert** weiter, ohne Vermerk, und
  Outlook zeigt selbst an, was es von der Signatur hält. Das Mail-Protokoll
  nennt den Grund.
- **Eingesammelte Empfängerzertifikate müssen auf den Absender lauten.** Ein
  Zertifikat kommt nur noch in den Bestand, wenn es auf die From- oder
  Sender-Adresse lautet, ein Personenzertifikat für E-Mail-Schutz ist und
  gilt. Außerdem muss jeder Aussteller der Kette eine Zertifizierungsstelle
  sein (BasicConstraints, Pfadlänge, Gültigkeit). Maßgeblich war bisher der
  Envelope-Absender. Bei Versanddiensten ist das eine Bounce-Adresse, und
  Zertifikate landeten unter solchen Adressen. Ein Zertifikat, das nicht
  passt, wartet mit Begründung auf eine Entscheidung. Lautet es auf eine
  andere Adresse oder ist es kein Personenzertifikat, lässt es sich nur
  verwerfen, nicht freigeben. Ein gewolltes Zertifikat lädst du unter
  *S/MIME → Empfängerzertifikat* ausdrücklich hoch.
- **Ein Weg in den Bestand.** Der Rückfall über `openssl`, der bislang am
  Vertrauensspeicher vorbei speicherte, ist entfallen. Jedes eingesammelte
  Zertifikat geht durch dieselbe Prüfung. Auch die Freigabe „Aussteller
  freigeben“ nimmt nur noch eine echte Zertifizierungsstelle an.
- **Nachprüfung des Bestands.** Einmal nach dem Update prüft das Gateway
  die vorhandenen Empfängerzertifikate auf Adresse, Zertifikatsart und
  Ausstellerkette. Was nicht passt, wandert in den Wartestand, und du
  bekommst den üblichen Hinweis. Bewusst nicht beanstandet werden abgelaufene
  Zertifikate und solche von unbekannten Ausstellern: Hochgeladene lassen
  sich im Bestand nicht von eingesammelten unterscheiden, und ein Hochladen
  ist deine Entscheidung.
- Die Liste der wartenden Zertifikate zeigt jetzt den Grund. Neu ist die
  Aufgabe „Keine Empfängerzertifikate in Warteschlange“ im Sammelpunkt.

**Zu tun:** Sieh nach dem Update unter *S/MIME → Zertifikate, die auf
Freigabe warten* nach, ob die Nachprüfung etwas verschoben hat. Der
Sammelpunkt oben rechts führt dorthin. Verwirf, was auf eine fremde Adresse
lautet. Ein Partner, der eine Bounce-Adresse als Absender hatte, wird beim
nächsten signierten Eingang unter seiner richtigen Adresse eingesammelt.

## v1.10.107 — 2026-11-10 — Update-Kanäle Stabil, Nightly und Entwicklung

- **Neu: drei Update-Kanäle** unter *Update & Backup*:
  - **Stabil**: freigegebene Versionen (Releases), mit Auswahl einer
    bestimmten Version und Rollback wie bisher.
  - **Nightly**: täglich um 23:59 (Berlin) der jüngste Stand, dessen
    automatische Prüfungen bestanden sind.
  - **Entwicklung (experimentell)**: jeder Stand sofort, auch ungeprüft. Nur
    für Testinstallationen.
- **Geändert: Der Kanal ist eine Einstellung des Gateways.** Bisher merkte
  ihn sich nur der Browser, mit der Vorgabe „Entwicklungsstand“; zwei Admins
  konnten so verschiedene Kanäle sehen. Jetzt gilt `UPDATE_CHANNEL`, die Wahl
  speichert sofort. Neue Installationen stehen auf **Stabil**. Bestehende
  Installationen stellt das Update einmalig auf **Nightly** um, den
  geprüften Stand statt jedes ungeprüften.
- Der Update-Dienst auf dem Host lehnt einen unbekannten Kanal jetzt ab.
  Bisher behandelte er alles außer „release“ als Entwicklungsstand.
- Die Befehlszeile (`git pull`) holt weiterhin den Entwicklungsstand.

**Zu tun:** Prüfe unter *Einstellungen → Update & Backup* den Kanal. Nach
diesem Update steht er auf *Nightly*; wolltest du bisher Releases, stelle
*Stabil* ein. Der Update-Dienst auf dem Host erneuert sich mit diesem Update
selbst; der Kanal *Nightly* wirkt ab dem nächsten Update.

## v1.10.104 — 2026-11-10 — Eingehende S/MIME-Post im Mail-Protokoll und im Dashboard

- **Neu: „S/MIME signiert empfangen“.** Eingehend signierte Mails von außen
  entfernt das Gateway die Signatur, sammelt das Zertifikat ein und setzt
  „[signiert von …]“ in den Betreff. Ins Mail-Protokoll schrieben sie bisher
  keine Zeile, und gezählt wurden sie nur indirekt unter „Zertifikate
  gesammelt“. Jetzt hat jede eine Protokollzeile (Aktion *S/MIME sign. ein*)
  und einen eigenen Zähler. Im Dashboard steht er als „S/MIME signiert
  empfangen“, im Tagesbericht ebenfalls. Ein Klick auf die Zahl öffnet die
  Mails. Lässt sich die Signatur nicht entfernen oder ist das Entfernen
  abgeschaltet, zählt die Mail trotzdem, mit Grund in der Zeile.
- **Fehler:** Eingehend verschlüsselte Mails, die das Gateway nicht
  entschlüsseln konnte, gingen verschlüsselt an den Empfänger, ohne Spur im
  Mail-Protokoll. Fehlt der Schlüssel, steht jetzt eine Zeile *Durchgereicht*
  mit dem Grund darin; scheitert die Entschlüsselung, eine Zeile *Fehler*.
- Die neuen Zeilen gehören zu den lange aufbewahrten Kategorien wie die
  übrigen S/MIME-Zeilen.

**Zu tun:** nichts. Der Zähler beginnt mit dem Update bei null; frühere
signierte Eingänge lassen sich nicht nachtragen.

## v1.10.103 — 2026-11-10 — Verfassen-Add-in: kein Fehler mehr bei Nur-Text-Mails

- **Fehler:** In einer Nur-Text-Mail (etwa aus dem Explorer über *Senden an →
  E-Mail-Empfänger*) zeigte Outlook „Gateway-Signatur nicht eingefügt: Fehler
  beim Ausführen der Operation“. Das Add-in setzt die Signatur als HTML, und
  `setSignatureAsync` lehnt HTML in einem Textkörper ab (`InvalidFormatError`,
  so in Microsofts Office.js-Referenz beschrieben). Jetzt erkennt das Add-in
  den Textkörper und fügt nichts ein; die Signatur setzt das Gateway beim
  Versand, wie bei jeder reinen Textmail. Eine Textsignatur vom Add-in hätte
  keine Markierung getragen und wäre beim Versand ein zweites Mal angefügt
  worden.
- Der Knopf *Signatur einfügen* im Aufgabenbereich prüft dasselbe und meldet
  „Nur-Text-Mail: Die Signatur fügt das Gateway beim Versand ein.“ statt eines
  Fehlers.

**Zu tun:** nichts. Das Add-in lädt sein Skript vom Gateway; ein neues Manifest
ist nicht nötig.

## v1.10.100 — 2026-11-09 — Sammelbestellung: Hinweis ohne Admin-Einwilligung berichtigt

- **Fehler:** Hinweis und Rückfrage der Sammelbestellung (*S/MIME →
  Massenoperation starten → Zertifikate beantragen*) sagten, ohne den Haken
  „Ich willige als Administrator ein“ klicke der Postfachinhaber bei Anbietern
  über den Hub den Link der Zertifizierungsstelle selbst. Seit v1.10.40 gilt
  für alle Bezugswege: Wer noch nicht eingewilligt hat, wird per Mail gefragt,
  und seine Bestellung startet erst nach der Zustimmung. Beide Texte sagen das
  jetzt.

**Zu tun:** nichts.

## v1.10.99 — 2026-11-09 — Zertifikatsbestellung: Bestätigen und Abholen je Bestellung nur einmal zugleich

- **Fehler:** Die S/MIME-Seite und der Hintergrundlauf bestätigen eine
  Bestellung bei der Zertifizierungsstelle beide über denselben Weg. Liefen
  sie gleichzeitig, sahen beide die Bestellung als unbestätigt an und schickten
  je eine Bestätigung. Die erste wurde angenommen (HTTP 202), die zweite
  lehnte Certum ab (HTTP 400, „The order is being processed“). Wer die zweite
  ausgelöst hatte, sah „abgelehnt“, obwohl die Bestellung bestätigt war.
  Jetzt bestätigt je Bestellung nur einer. Wer zu spät kommt, ruft die
  Zertifizierungsstelle nicht mehr an, und ob schon bestätigt ist, liest das
  Gateway frisch nach.
- **Gleiche Ursache beim Abholen:** Holten Seite und Hintergrundlauf ein
  ausgestelltes Zertifikat gleichzeitig ab, konnte es zweimal eingespielt
  werden, und der Postfachinhaber bekam die Mail „ausgestellt“ doppelt. Auch
  das läuft jetzt je Bestellung nur einmal.

**Zu tun:** nichts.

## v1.10.98 — 2026-11-09 — SMTP-Relay: Rolle „vorgelagertes Gateway“ für die Tenant-Weiterleitung

- **Fehler:** Teilen sich zwei Gateways eine öffentliche Adresse, nimmt das
  erste die Post aus Exchange an und reicht die des zweiten Tenants über die
  Tenant-Weiterleitung weiter. Beim zweiten kommt dann jede Post von dieser
  einen Adresse, und die liegt nicht in Microsofts Bereichen. Zulassen ließ
  sie sich nur über die Geräteliste des SMTP-Relays, und dort galten die
  Grenzen für Geräte: Die Absenderdomäne muss zum eigenen Tenant gehören.
  Damit wies das zweite Gateway jede Post mit externem Absender ab, die eine
  Transportregel herschickt, also eingehende signierte oder verschlüsselte
  Mails von außen. Darunter waren die Bestätigungsmails der
  Zertifizierungsstelle (Certum), sodass Zertifikatsbestellungen nie bestätigt
  wurden. Exchange bekam ein vorläufiges 451 und stellte erneut zu, ohne
  Erfolg.
- **Neu:** In der Geräteliste (*SMTP-Relay → Geräte*, Spalte **Darf**) hat
  jedes Gerät eine Rolle: *nur intern senden*, *auch extern senden* oder
  *vorgelagertes Gateway*. Post eines vorgelagerten Gateways behandelt das
  Gateway wie Post vom Exchange-Connector: ohne Absender- und Zielgrenze, mit
  Herkunftsprüfung des Tenants und Tenant-Weiterleitung. Die Einlieferungen
  zählt die Geräteliste weiter, die Relay-Statistik nicht. Sperren nimmt die
  Rolle zurück, ebenso das Abschalten des Relays. Der Lernmodus vergibt sie
  nie; das tut nur der Betreiber.

**Zu tun:** Nur wenn dir ein anderes Gateway Post weiterreicht: unter
*SMTP-Relay → Geräte* bei dessen Adresse **Darf** auf *vorgelagertes Gateway*
stellen und speichern. Abgewiesene Post dieses Gateways erscheint bis dahin
unter *Abgewiesen* mit dem Grund „Absenderdomäne … gehört nicht zu diesem
Tenant“.

## v1.10.97 — 2026-11-09 — S/MIME: bestätigte Bestellung wartet nicht mehr auf den Postfachinhaber

- **Fehler:** Das Gateway bestätigt eine Bestellung bei der
  Zertifizierungsstelle selbst, wenn für das Postfach eine Einwilligung
  vorliegt. Geschah das beim Öffnen der S/MIME-Seite, merkte es sich die
  Bestätigung nicht. Die Seite zeigte weiter „Wartet auf Bestätigung durch den
  Postfachinhaber“ samt Link. Ein Klick darauf endete bei Certum mit „The
  order is being processed or has been canceled“: Die Bestellung war längst
  bestätigt. Die Bestätigung im Hintergrund hatte den Merker schon immer
  gesetzt. Jetzt laufen beide über denselben Weg.
- **Neu:** Eine bestätigte Bestellung zeigt „Bestätigt um …“ und, sobald der
  Betreiber-Hub sie liefert, die letzte Meldung der Zertifizierungsstelle
  (etwa den Bestellstatus bei Certum). Den Link bietet die Seite dann nicht
  mehr an.

**Zu tun:** nichts.

## v1.10.96 — 2026-11-09 — Zertifikatsbezug: die Oberfläche nennt, was zur Freischaltung fehlt

- **Fehler:** Unter *Einstellungen → Anbindung & Lizenzen → Zertifikatsbezug*
  stand bei einem noch nicht freigeschalteten Bezug nur „noch nicht aktiv“.
  Der Hub schaltet den Bezug von selbst frei und meldet dem Gateway den
  fehlenden Schritt. Diesen Grund zeigte die Seite nur an, wenn der Bezug
  schon freigeschaltet war. Jetzt steht er auch davor im Abschnitt, und das
  Kopfzeichen verweist darauf. Einen Antrag gibt es nicht.
- **Freischaltung ohne Guthaben:** Der Hub verlangte für die Freischaltung
  bisher Guthaben oder die automatische Aufladung, auch wenn nur kostenlose
  Anbieter genutzt werden sollten. Jetzt genügt die
  Zustimmung zu den Bedingungen. Guthaben prüft erst die einzelne
  kostenpflichtige Bestellung.
- Drei Meldungen verwiesen noch auf die alten Reiter „Erweitert“ bzw.
  „Anbindung“. Sie nennen jetzt *Einstellungen → Anbindung & Lizenzen*.

**Zu tun:** nichts.

## v1.10.95 — 2026-11-09 — Einrichtungsseite auf Port 80 ohne Benutzernamen

- **Fehler:** Die Einrichtungsseite auf Port 80 (TLS-Zertifikat vor dem ersten
  Start) nannte im Hinweistext noch den Benutzer `admin`. Seit v1.10.77 gibt es
  dort und auf der Anmeldeseite nur noch das Kennwort. Der Text nennt jetzt nur
  das Kennwort.

**Zu tun:** nichts.

## v1.10.94 — 2026-11-09 — Vorlagen-Editor: kein „Website verlassen?“ beim Speichern

- **Fehler:** Beim Speichern im Quelltext-Reiter des Vorlagen-Editors fragte
  der Browser „Website verlassen?“. Gespeichert wurde trotzdem. Das Speichern
  schickt dort ein Formular ab, also einen Seitenwechsel, und in diesem
  Moment galt die Änderung noch als ungesichert. Das Formular gibt die
  Rückfrage beim Absenden jetzt frei.

**Zu tun:** nichts.

## v1.10.93 — 2026-11-09 — Abnahme ohne überflüssige Hinweise; keine falsche Rückadressen-Meldung

- **Anmeldung prüfen (SSO):** Nach jeder Einrichtung meldete die Prüfung, die
  hinterlegten Rückadressen „wichen vom Stand in Azure ab und wurden
  nachgezogen“. In Azure war dabei nichts falsch. Jetzt vergleichen
  Einrichtung und Prüfung dieselben Rückadressen, und das Auffrischen der
  Anzeige geschieht still.
- **Abnahme:** Die Hinweise „Nicht geprüft: … zeigt erst der Betrieb“ an
  sechs Punkten entfallen, ebenso drei, deren Lücke längst geschlossen ist:
  Secrets in Entra entfernt der Wechsel aufs Zertifikat vollständig, und auf
  das Schlüsselpasswort im Backup weist die Backup-Seite hin. „Nicht
  geprüft“ erscheint nur noch, wenn eine Prüfung im Einzelfall nicht möglich
  war, und bei Postfächern mit eigener Rollenzuweisungsrichtlinie.
- **Benachrichtigungen:** Der Hinweis bei fehlendem Absender oder Empfänger
  sagt jetzt, was zu tun ist, statt was sonst passiert.

**Zu tun:** nichts.

## v1.10.92 — 2026-11-09 — TLS-Zertifikat im Sammelpunkt; gesperrte Felder im Dunkelmodus

- **Offene Aufgaben:** Ein ablaufendes oder abgelaufenes TLS-Zertifikat ist
  jetzt eine dringende Aufgabe im Sammelpunkt; bisher stand der Hinweis nur
  auf der Übersicht. Die Schwelle ist dieselbe wie für die automatische
  Erneuerung (*Erneuern ab … Tagen*): Ist sie erreicht und das Zertifikat
  noch alt, hat die Erneuerung nicht gegriffen. Die Abnahme rechnete bisher
  fest mit 14 Tagen, die Übersicht mit dieser Einstellung.
- **Dunkelmodus:** Gesperrte mehrzeilige Felder, etwa die automatische
  Textfassung im Vorlagen-Editor, erscheinen jetzt ausgegraut wie gesperrte
  Eingabefelder.

**Zu tun:** nichts.

## v1.10.91 — 2026-11-09 — Textfassung: Links mit Adresse, Bestand nach Zeitstempel

- **Baukasten, Text-Baustein:** Ein Link erscheint in der Textfassung jetzt
  als „Text (Adresse)“ wie bei allen anderen Vorlagen; bisher fiel die
  Adresse weg, und „jetzt lesen“ stand im Nur-Text-Teil ohne Ziel. Steht die
  Adresse schon im Text, bleibt es beim Text. Einrückungen und geschützte
  Leerzeichen fasst die Textfassung zusammen, wie es das HTML tut.
- **Bestand:** Bei Baukasten-Vorlagen gilt eine vorhandene Textfassung nur
  dann als „selbst angepasst“, wenn sie nach dem letzten Speichern im
  Baukasten geändert wurde. Der reine Inhaltsvergleich aus v1.10.89 hätte
  jede vom Baukasten erzeugte Fassung festgehalten, sobald sich dessen
  Ausgabe ändert — etwa durch die Adressen aus dem ersten Punkt.

**Zu tun:** nichts.

## v1.10.90 — 2026-11-09 — Textfassung aus dem Baukasten ohne Quelltext-Umbrüche

- **Baukasten:** Freitext- und Etikett-Bausteine übernahmen in die
  Textfassung die Zeilenumbrüche und Einrückungen ihres HTML-Quelltexts und
  geschützte Leerzeichen — etwa „… und mehr —“ und darunter, eingerückt,
  „blog.zarenko.net“. Sie gehen jetzt durch denselben Umwandler wie
  handgeschriebene Vorlagen; ein Link erscheint dabei als „Text (Adresse)“,
  sofern die Adresse nicht schon im Text steht.
- **Bestand:** Ob eine vorhandene Textfassung als „selbst angepasst“ gilt,
  entscheidet der Vergleich mit dem automatischen Ergebnis jetzt ohne
  Rücksicht auf Leerraum. Eine Fassung, die eine ältere Baukasten-Version
  erzeugt hat, wird so automatisch und bekommt die bereinigte Form.

**Zu tun:** nichts.

## v1.10.89 — 2026-11-09 — Textfassung der Vorlagen automatisch

- **Fehler:** Hatte eine Vorlage keine eigene Nur-Text-Fassung, setzte das
  Gateway den Text der Standardsignatur ein. Bei einem Banner oder Disclaimer
  stand im Nur-Text-Teil einer Mail deshalb unter der Signatur die
  Standardsignatur ein zweites Mal, vom Banner kein Wort. Und eine
  handgeschriebene Textfassung veraltete bei jeder Änderung am HTML, ohne dass
  es auffiel.
- **Neu:** Die Textfassung entsteht standardmäßig automatisch. Bei
  Baukasten-Vorlagen kommt sie aus den Bausteinen, sonst und nach einer
  Hand-Änderung am HTML aus dem HTML der Vorlage. Verlinkte Texte erscheinen
  als „Text (Adresse)“, Leerzeilen leerer Felder entfallen. Im Editor zeigt das
  gesperrte Feld *Plaintext-Signatur* das Ergebnis und folgt Änderungen am
  HTML. Mit *Selbst anpassen* wird es zum Bearbeiten freigegeben. Abwählen
  und Speichern kehrt zur automatischen Fassung zurück; erneutes Anwählen
  beginnt mit dem frischen Ergebnis.
- **Bestand:** Eine vorhandene Textfassung bleibt als „selbst angepasst“
  erhalten, wenn sie vom automatischen Ergebnis abweicht. Alle anderen gelten
  ab jetzt als automatisch, ohne Änderung am Versand.
- **Backup:** Eine Vorlage ohne `.txt` gilt bei der Wiederherstellung nicht
  mehr als unvollständig.

**Zu tun:** nichts.

## v1.10.88 — 2026-11-09 — Anmeldeseite zeigte Admin-Hinweise; Bänder ohne Neuladen

- **Sicherheit:** Die Anmeldeseite zeigte auch ohne Anmeldung den Sammelpunkt
  „Offene Aufgaben“ samt Befunden (seit v1.10.82), ab v1.10.87 zusätzlich die
  Betriebsbänder, und schon länger die Bänder zu Lernmodus und Bypass. Ursache:
  Ohne Sitzung galt für die Seitenvorlage die Rolle „Admin“, weil die lokale
  Anmeldung keinen Sitzungskeks hat. Jetzt erscheinen Admin-Teile der
  Oberfläche nur nach erfolgreicher Anmeldung. Zugriff auf Einstellungen oder
  Daten war darüber nicht möglich; sichtbar waren die Texte der Hinweise.
- **Betriebsbänder nur für Admins:** Auch Lernmodus und Bypass sehen
  Bearbeiter nicht mehr; sie können dort nichts tun.
- **Bänder ohne Neuladen:** Nach dem Ausschalten des Wartungsmodus blieb das
  Band stehen, bis die Seite neu geladen wurde. Die Bänder werden jetzt nach
  jeder Aktion an Wartungsmodus, Warteschlange, Wächter und Lernmodus sofort
  neu gezeichnet und zusätzlich jede Minute aufgefrischt — auch für
  Änderungen im Hintergrund wie neue Zustellfehler. Die Relay-Seite lädt
  beim Starten und Beenden des Lernmodus deshalb nicht mehr neu.

**Zu tun:** nichts — das Update behebt es.

## v1.10.87 — 2026-11-09 — Betriebszustände auf jeder Seite; Kennwort und Lizenz im Sammelpunkt

- **Betriebszustände auf jeder Seite:** Wartungsmodus, Zustellfehler und ein
  funktionsunfähiger Bypass-Wächter standen nur auf der Übersicht. Wer auf
  einer anderen Seite arbeitete, sah sie nicht, und ein vergessener
  Wartungsmodus hält alle Post zurück. Sie erscheinen jetzt wie der
  SMTP-Lernmodus als Band über jeder Seite, mit Link zur zuständigen Stelle:
  Wartungsmodus gelb, Zustellfehler und Wächter rot. Der Wächter gilt als
  funktionsunfähig, wenn er sich länger als 15 Minuten nicht meldet oder die
  Transportregel nicht schalten kann. Ein aktiver Bypass hat weiterhin sein
  eigenes Band und erscheint nicht doppelt. Die Bänder sehen nur Admins.
- **Offene Aufgaben:** Das noch gültige Auslieferungs-Kennwort und eine
  überschrittene Fair-Use-Grenze bzw. ein überschrittenes Lizenzlimit sind
  jetzt dringende Aufgaben im Sammelpunkt (vorher Hinweise auf der Übersicht
  bzw. der Postfachseite). Der Zähler auf der Postfachseite bleibt.

**Zu tun:** nichts.

## v1.10.86 — 2026-11-09 — Geänderte Vertragsbedingungen im Sammelpunkt

- **Offene Aufgaben:** Der Hinweis auf geänderte Vertragsbedingungen
  (Ziffer 13.3 der Nutzungsbedingungen) stand als eigenes Band über jeder
  Seite, außerhalb der offenen Aufgaben, und ließ sich nicht ausblenden. Er
  ist jetzt eine dringende Aufgabe wie die übrigen: im Sammelpunkt oben rechts
  und als ausblendbares Banner, mit den betroffenen Dokumenten und Fassungen.
  „Zum Ziel →“ öffnet den Zustimmungsdialog auf der aktuellen Seite. Erscheint
  eine weitere neue Fassung, kommt das Banner wieder.
- **Abnahme:** Neuer Punkt „Geänderten Vertragsbedingungen zustimmen“. Kann
  das Gateway die Zustimmungen nicht lesen, meldet er „unbekannt“ statt
  „zugestimmt“.

**Zu tun:** nichts.

## v1.10.85 — 2026-11-08 — Nach „Erneut anmelden“ verschwindet die Aufgabe sofort

- **Einrichtung:** Nach „Erneut anmelden“ lud die Seite neu, sobald das
  Zertifikat an der App hinterlegt war. Das alte Client Secret löscht das
  Gateway aber erst, wenn Entra das Zertifikat annimmt, meist wenige Sekunden
  später. Die frisch geladene Seite zeigte die Aufgabe „Anmeldung der App per
  Zertifikat“ samt Banner deshalb noch als offen. Jetzt wartet die Seite mit
  dem Hinweis „Entra prüft das neue Zertifikat …“, bis das Secret gelöscht
  ist (höchstens zwei Minuten), und lädt erst dann neu. Der Sammelpunkt
  verwirft danach seinen Zwischenstand.
- **Offene Aufgaben:** Wird eine Aufgabe gerade im Hintergrund erledigt,
  zeigt der Sammelpunkt oben rechts „Wird gerade erledigt …“ mit
  Fortschrittsanzeige statt des Handlungsschritts, und das Banner entfällt.
  Das gilt auf jeder Seite, nicht nur auf der Einrichtungsseite.
- **Exchange-Administratorrolle:** Bei jeder erneuten Anmeldung stand
  „Could not assign Exchange Administrator role … A conflicting object“ als
  Warnung im Protokoll. Die Rolle war schon zugewiesen; Entra meldet das als
  Konflikt. Das gilt jetzt als Erfolg, wie bereits bei den übrigen
  Berechtigungen, auch bei der Rollenvergabe an den Bypass-Wächter.

**Zu tun:** nichts.

## v1.10.84 — 2026-11-08 — Einrichtungs-Anmeldung nur für Gateway-Admins; abgelehntes Zertifikat wird gemeldet

- **Sicherheit:** Der Beginn der Einrichtungs-Anmeldung war ohne Anmeldung am
  Gateway erreichbar. Dadurch ließen sich ohne Rechte am Gateway Admin-Konten
  eintragen oder die Anbindung an Entra umstellen. Er verlangt jetzt eine
  Admin-Sitzung, wie die Einrichtungsseite selbst.
  Prüfe unter *Einstellungen → Zugangsdaten → Entra-Konten (SSO)* die Liste
  auf Konten, die dort nicht hingehören.
- **Einrichtung, Vorprüfung des Kontos:** Gleich nach der Anmeldung prüft
  das Gateway, ob das Konto eine aktive Rolle Globaler Administrator hat (auch
  über eine Gruppe). Fehlt sie, bricht es ab, bevor etwas geschrieben wird,
  und sagt das im Anmeldefenster: anderes Konto wählen oder die Rolle per PIM
  aktivieren. Bisher lief der Ablauf mit einem gewöhnlichen Konto weiter, und
  jeder Schreibversuch scheiterte einzeln an Entra.
- **Einrichtung, „Erneut anmelden“:** Lehnte Entra das Hinterlegen des
  Anmeldezertifikats ab (etwa `403 Authorization_RequestDenied`, wenn dem
  angemeldeten Konto die nötige Rolle fehlt), zeigte das Anmeldefenster
  trotzdem „Entra-Login abgeschlossen“. Das Gateway meldete sich weiter mit
  dem Client Secret an, und die Aufgabe „Anmeldung der App per Zertifikat“
  blieb ohne erkennbaren Grund offen. Jetzt meldet das Fenster den Fehler und
  nennt den Weg: mit einem Konto mit der Rolle Globaler Administrator
  anmelden (bei PIM die Rolle vorher aktivieren) und „Erneut anmelden“
  wiederholen.
- **Sicherheit:** Zwei Abschlussfenster der Anmeldeabläufe setzten den
  Fehlertext, oft eine Antwort von Microsoft Graph, unmaskiert in die Seite.
  Jetzt wird er in allen Abschlussfenstern maskiert.
- Die Anleitung unter „Erneut anmelden“ beschrieb nur den Notweg über
  `localhost` (Adresse kopieren und einfügen). Im Normalfall schließt sich das
  Anmeldefenster von selbst; das steht jetzt zuerst.

**Zu tun:** aktualisieren und die Liste der Admins prüfen (siehe oben). Die
Aufgabe „Anmeldung der App per Zertifikat“ bleibt offen, bis das Zertifikat
hinterlegt ist.

## v1.10.83 — 2026-11-08 — Backup: Hinweis auf enthaltene Geheimnisse; „Erneut anmelden“ heißt überall so

- **Backup erstellen** sagt jetzt ausdrücklich, dass das Archiv alle
  Geheimnisse des Gateways enthält: Anmeldedaten der App, Anmeldezertifikat,
  ACME-Kontoschlüssel und die S/MIME-Privatschlüssel samt Schlüsselpasswort.
  Das Schlüsselpasswort schützt einzeln abhandengekommene Schlüsseldateien,
  nicht aber das Archiv, weil es mit darin liegt. Auch mit Key Vault bleibt
  eine lokale Rückfallkopie jedes Schlüssels im Archiv. Ein eigenes Passwort
  für das Archiv gibt es bewusst nicht: Ginge es verloren, wäre die Sicherung
  wertlos.
- **Einrichtung, Schritt 5:** Der Knopf „App-Registrierung neu einrichten“
  heißt jetzt „Erneut anmelden“. Er löste schon immer die erneute Anmeldung
  aus, bei der die bestehende App-Registrierung wiederverwendet und das
  Zertifikat erneuert wird. Aufgaben, Abnahme und Fehlermeldungen nannten den
  Weg aber „Erneut anmelden“, sodass die Anleitung auf einen Knopf verwies,
  der so nicht beschriftet war.
- **Offene Aufgaben:** Der Link in Liste und Banner heißt „Zum Ziel →“
  statt „Zur Stelle“.

**Zu tun:** nichts.

## v1.10.82 — 2026-11-07 — Offene Aufgaben oben rechts; S/MIME-Schlüsselpasswort wirkt überall

- **Offene Aufgaben:** Neben dem Hell/Dunkel-Schalter zeigt ein Symbol mit
  Zähler, was auf diesem Gateway noch zu tun ist. Jede Aufgabe nennt Befund,
  Weg und einen Link zur Stelle, an der sie erledigt wird. Sie stützt sich auf
  dieselbe Prüfung wie die Abnahme und verschwindet von selbst, sobald die
  Prüfung grün ist. Aufgenommen sind: Anmeldung per Zertifikat (v1.10.80),
  S/MIME-Schlüssel im Klartext, Benachrichtigung, Signaturvorlage, aktivierte
  Postfächer. Vor der Einrichtung bleibt die Liste leer; dort führt der
  Assistent.
- **Dringende Aufgaben** erscheinen zusätzlich als Banner auf jeder Seite.
  „Ausblenden“ merkt sich der Browser; ändert sich der Befund, erscheint das
  Banner wieder. Oben rechts bleibt die Aufgabe in jedem Fall erreichbar.
- **S/MIME-Schlüsselpasswort:** Das Signieren las das Passwort nur aus der
  `.env`, das Neuverschlüsseln nach dem Setzen in der Oberfläche dagegen aus
  den Einstellungen. Ein in der Oberfläche gesetztes Passwort verschlüsselte
  die Schlüssel also, und `openssl` konnte sie beim Signieren danach nicht mehr
  öffnen — S/MIME-Signaturen mit lokalem Schlüssel fielen aus. Dasselbe galt
  für das Übernehmen neu ausgestellter Zertifikate (ACME, Betreiber-Bezug) bei
  einem Passwort in der `.env`. Alle Stellen lesen das Passwort jetzt aus
  einer Quelle: Oberfläche vor `.env`.
- Das Passwort steht nicht mehr auf der Kommandozeile von `openssl` (dort war
  es für andere Prozesse derselben Maschine lesbar), sondern wird über die
  Umgebung übergeben.
- Die Abnahme prüft neu „S/MIME-Schlüssel verschlüsselt abgelegt“. Sie misst
  die Schlüsseldateien selbst, nicht die Einstellung. Ein gesetztes Passwort
  schützt einzeln abhandengekommene Schlüsseldateien; ein vollständiges Backup
  enthält auch die Einstellungen und damit das Passwort. Am stärksten schützt
  Azure Key Vault.
- Das Bypass-Banner zeigt „gemeldet seit“ jetzt im selben Format wie „zuletzt
  geprüft“.

**Zu tun:** Zeigt die Aufgabenliste „S/MIME-Schlüssel verschlüsselt abgelegt“
als offen, setze unter *Einstellungen → S/MIME → Schlüsselablage* ein Passwort
und notiere es außerhalb des Gateways. Hattest du dort schon eines gesetzt,
signiert das Gateway nach dem Update wieder per S/MIME.

## v1.10.80 — 2026-11-07 — App-Anmeldung per Zertifikat statt Client Secret

- Das Gateway holt seine App-Tokens (Graph, Key Vault, SMTP-587) jetzt mit dem
  Zertifikat aus `auth.pfx`. Mit demselben Zertifikat meldet es sich schon
  immer bei Exchange-PowerShell an; es ist an der App hinterlegt. Ein Client
  Secret ist damit überflüssig.
- Bisher legte die Einrichtung ein Secret mit Laufzeit bis 2099 an, und jede
  erneute Anmeldung in *Einrichtung → Entra App-Registrierung* ein weiteres.
  Die älteren blieben in Entra gültig.
- Neue Installationen und neue Pool-Apps bekommen kein Secret mehr; Pool-Apps
  erhalten dasselbe Zertifikat wie die Haupt-App.
- Nach einer erneuten Anmeldung hinterlegt das Gateway das Zertifikat an Haupt-
  und Pool-Apps, wartet, bis Entra Tokens dafür ausstellt (meist wenige
  Minuten), und löscht erst dann alle Secrets dieser Apps in Entra und in den
  Einstellungen. Nimmt Entra das Zertifikat binnen 15 Minuten nicht an, bleibt
  alles, wie es ist.
- Solange noch ein Secret vorliegt und das Zertifikat an einer App fehlt,
  springt das Secret ein; das Protokoll meldet es. Abgelehnte Tokens in den
  ersten Minuten nach dem Hinterlegen erscheinen als Hinweis statt als Fehler.
- Die Abnahme prüft neu „Anmeldung der App per Zertifikat“ und meldet ein
  verbliebenes Secret.

**Zu tun:** *Einrichtung → Entra App-Registrierung → Erneut anmelden*. Danach
in einigen Minuten die Abnahme starten; „Anmeldung der App per Zertifikat“
steht dann auf grün. Steht `CLIENT_SECRET` in deiner `.env`, entferne die
Zeile dort. Bis dahin läuft das Gateway unverändert weiter.

## v1.10.78 — 2026-11-07 — Bypass-Banner „Erneut prüfen“; Update-Dienst; ausblendbare Hinweise

- Das Bypass-Banner hat einen Knopf **Erneut prüfen**. Er liest die
  Signatur-Transportregel live aus Exchange (nur lesend, etwa 10–20 s). Ist sie
  aktiv, verschwindet das Banner; ist sie wirklich abgeschaltet, bleibt es
  stehen. Das Banner nennt außerdem, wann die Regel zuletzt geprüft wurde.
  Wegklicken lässt es sich bewusst nicht: Ein vergessener Bypass soll auf jeder
  Seite auffallen.
- Der Dienst auf dem Host, der Updates und Neustarts aus der Oberfläche
  ausführt, heißt in der Oberfläche jetzt **Update-Dienst** statt
  „Update-Watcher“. „Wächter“ meint damit nur noch die Ausfallsicherung
  (Bypass-Wächter). Der Dienstname auf dem Host
  (`exo-gateway-updater.service`) bleibt.
- Hinweise lassen sich mit **Nicht mehr anzeigen** ausblenden, zuerst der
  Hinweis „Noch nicht im Betrieb erprobt“ bei den S/MIME-Regeln. Gemerkt wird
  das je Browser.

**Zu tun:** nichts.

## v1.10.77 — 2026-11-07 — Örtliche Anmeldung nur mit Kennwort

- Die örtliche Anmeldung (Notfall-Zugang auf der Anmeldeseite, Einrichtungsseite
  auf Port 80, HTTP-Basic) fragt keinen Benutzernamen mehr ab, nur das
  Kennwort. Es gibt genau ein örtliches Konto; das Feld verleitete dazu, den
  SSH-Benutzer der VM einzutragen.
- Die Einstellung *Lokaler Admin → Benutzername* entfällt (`WEBUI_USERNAME`
  wird beim Start aus der Konfiguration entfernt). Bei HTTP-Basic zählt der
  eingegebene Benutzername nicht.
- Die Bremse gegen Fehlversuche wirkt weiter je Adresse und zusätzlich über
  alle Adressen hinweg.
- Azure-Vorlage: Die Hinweise am Anfangskennwort nennen keinen Benutzer mehr.

**Zu tun:** nichts. Hattest du einen eigenen Benutzernamen gesetzt, meldest du
dich ab jetzt nur mit dem Kennwort an.

## v1.10.76 — 2026-11-07 — Kein falscher Bypass-Hinweis nach dem Assistenten; Gateway-Name lädt neu

- Nach dem Einrichtungsassistenten meldete die Weboberfläche „Ausfallsicherung
  aktiv (Bypass) — ausgehende Post wird ohne Signatur zugestellt“, obwohl kein
  Wächter eingerichtet war und die Regel längst lief. Die Abnahme am Ende des
  Assistenten liest die Signatur-Transportregel aus; zu diesem Zeitpunkt ist
  sie noch aus, weil erst danach Postfächer aktiviert werden. Dieser Stand
  blieb gespeichert, und das Banner wertete ihn als Bypass.
- Eine abgeschaltete Regel gilt jetzt nur als Bypass, wenn ein Wächter
  eingerichtet ist. Außerdem verwerfen Connector-Einrichtung,
  Verteilerlisten-Abgleich und Regel-Split den gespeicherten Regelzustand, weil
  sie die Regel selbst an- oder abschalten; die nächste Abfrage trägt ihn neu
  ein.
- Assistent, Schritt Gateway-Name: Nach dem Speichern lädt die Seite neu. Der
  Name steht in den folgenden Schritten, etwa als Vorschlag „<Name> Login“ für
  die Bootstrap-App in Entra; ohne Neuladen zeigten sie den alten Namen.

**Zu tun:** nichts. Steht das Banner bei dir ohne eingerichteten Wächter, ist
es nach dem Update weg.

## v1.10.75 — 2026-11-06 — Azure-Vorlage: SSH-Schlüssel auch neu erzeugen

- Der Portal-Assistent der Azure-Vorlage (Deploy to Azure und Marketplace)
  verlangte einen öffentlichen SSH-Schlüssel als Text. Wer keinen zur Hand
  hatte, kam an dieser Stelle nicht weiter.
- Das Feld ist jetzt das Azure-Element für Anmeldedaten: vorhandener
  öffentlicher Schlüssel, ein in Azure gespeicherter Schlüssel, oder ein neues
  Schlüsselpaar, das das Portal erzeugt. Den privaten Schlüssel lädst du dann
  beim Erstellen herunter. Anmeldung per Kennwort bleibt für SSH abgeschaltet.
- Die Vorlage nimmt den Schlüssel als Text (`adminSshPublicKey`) oder, wenn der
  leer ist, aus dem Azure-Schlüsselobjekt in der Ressourcengruppe
  (`sshKeyName`).

**Zu tun:** nichts. Bestehende VMs sind nicht betroffen; die Änderung gilt nur
für neue Bereitstellungen.

## v1.10.74 — 2026-11-06 — Einrichtungsseite auf Port 80 verlangt die Anmeldung

- Vor dem ersten TLS-Zertifikat zeigt das Gateway auf Port 80 eine schlanke
  Einrichtungsseite: Hostname, Let's Encrypt (HTTP-01 oder DNS-01) oder
  PFX-Import. Diese Seite nahm alles ohne Anmeldung an. Wer die IP einer frischen
  Installation vor dem Betreiber fand, konnte einen fremden Hostnamen oder ein
  eigenes Zertifikat setzen. An die Weboberfläche kam er damit nicht, die
  Einrichtung musste aber neu gemacht werden.
- Jedes Formular der Seite fragt jetzt Benutzer und Kennwort der Weboberfläche
  ab. Ohne gültige Anmeldung ändert die Seite keine Einstellung und bestellt
  nichts. Ohne Anmeldung zeigt sie auch die gespeicherte E-Mail für Let's
  Encrypt nicht mehr an.
- Die örtliche Admin-Anmeldung bremste Fehlversuche nicht überall gleich.
  Jetzt gilt an allen Stellen dieselbe Bremse mit demselben Eintrag im
  Anmeldeprotokoll.
- Die Seite läuft vor TLS; das Kennwort geht dort unverschlüsselt über das
  Netz. Der erste Schritt des Einrichtungsassistenten verlangt ohnehin ein
  neues Kennwort.

**Zu tun:** nichts. Ein Gateway mit TLS-Zertifikat zeigt die Seite nicht mehr
und leitet Port 80 auf HTTPS um. Bei einer neuen Installation meldest du dich
auf der Seite mit `admin` und `admin` an, auf einer VM aus der Azure-Vorlage
mit dem Anfangskennwort aus dem Portal.

## v1.10.73 — 2026-11-06 — Azure-Vorlage: Anfangskennwort statt admin/admin

- Eine VM aus der Azure-Vorlage (Knopf *Deploy to Azure*, künftig auch der
  Azure Marketplace) war über ihre öffentliche IP mit `admin` / `admin`
  erreichbar, bis jemand den Einrichtungsassistenten öffnete. Wer die Adresse
  vorher fand, konnte sich anmelden und das Kennwort selbst setzen.
- Der Assistent im Portal fragt jetzt ein Anfangskennwort für den Benutzer
  `admin` ab (mindestens 12 Zeichen, mit Bestätigung). Es geht verschlüsselt
  an die VM, über eine Custom-Script-Erweiterung mit `protectedSettings`. Nicht
  über die cloud-init-Daten (Custom Data): Microsoft rät davon für Geheimnisse
  ab, sie liegen unverschlüsselt auf der VM.
- cloud-init startet das Gateway erst, wenn das Kennwort angekommen ist. Kommt
  es nicht innerhalb von 30 Minuten, startet das Gateway gar nicht, statt mit
  `admin` / `admin` zu laufen.
- Unverändert: Eine Installation per `azure-vm-setup.ps1` oder von Hand
  beginnt weiter mit `admin` / `admin`, und der erste Schritt des Assistenten
  verlangt ein neues Kennwort.

**Zu tun:** nichts. Bestehende Gateways sind nicht betroffen. Bei einer neuen
VM aus der Vorlage meldest du dich mit `admin` und dem Kennwort an, das du im
Portal vergeben hast.

## v1.10.72 — 2026-11-06 — Vorschau zeigt den Banner einer laufenden Kampagne

- Läuft eine Banner-Kampagne, trägt die Mail deren Banner statt des Banners
  aus Richtlinie oder Postfach. Die Vorschauen zeigten trotzdem den regulären
  Banner, also nicht, was tatsächlich hinausging. Betroffen waren die Vorschau
  im Self-Service und im Outlook-Add-in sowie die Vorschau im Vorlagen-Editor.
- Die Auswahl steht jetzt an einer Stelle, die Mailweg und Vorschauen
  gemeinsam nutzen. Zeitfenster und Zielgruppe gelten in der Vorschau also
  genauso wie beim Versand.
- Unverändert: Auf der Seite *Vorschau* wählst du Banner und Disclaimer selbst
  aus; dort gilt deine Auswahl. Der Banner, der optional unter der
  Abwesenheitsnotiz steht, berücksichtigt keine Kampagne. Er wird beim Setzen
  der Notiz eingefügt und endete sonst nicht mit dem Zeitfenster der Kampagne.

**Zu tun:** nichts.

## v1.10.71 — 2026-11-06 — Symbol des Gateways ohne Farbverläufe

- Das Zeichen des Gateways (Umschlag, Signaturschwung, Siegel, Schloss) hat
  jetzt volle Farben statt der vier Farbverläufe. Der Azure Marketplace lehnt
  Logos mit Verlauf ab, und das Angebots-Logo entsteht aus derselben Datei.
- Der weiße Ring um das Schloss war am rechten Rand um eine Viertel-Einheit
  abgeschnitten. Das Bildfeld hat jetzt einen Rand, der Ring ist vollständig.
- Neu gerendert sind Favicon, das Symbol für den iOS-Home-Bildschirm, die
  Symbole beider Outlook-Add-ins und die der Teams-App.
- Die Anmeldeseite behält ihre eigene, animierte Zeichnung.

**Zu tun:** Weil sich das Symbol geändert hat, steigt die Fassung beider
Outlook-Add-ins und der Teams-App. Aktualisiere die Add-ins im Admin Center:
*Einstellungen → Integrierte Apps* → jeweils das Add-in öffnen →
**Aktualisieren**. Bis dahin meldet der Postfach-Status die Add-in-Fassung als
veraltet. Für das neue Symbol der Teams-App lade das App-Paket neu herunter
(*Einrichtung → Outlook Add-in → App-Paket herunterladen (.zip)*) und lade es
unter *Integrierte Apps* hoch. Das ist optional, die App funktioniert auch mit
dem alten Symbol.

## v1.10.70 — 2026-11-06 — Baukasten: Tausch eines eingebetteten Logos gibt den Speichern-Knopf frei

- Wer im Signatur-Baukasten ein eingebettetes Logo gegen ein anderes tauschte,
  bekam keinen Speichern-Knopf. Die Speichern-Wache vergleicht die Werte der
  Eingabefelder; ein eingebettetes Bild steht in keinem, weil das URL-Feld
  dann entfällt. „Logo A eingebettet“ und „Logo B eingebettet“ ergaben so
  denselben Stand. Erkannt wurde nur der Wechsel zwischen URL und Einbettung.
- Das Logo-Formular trägt jetzt ein verstecktes Feld mit einer Kennung des
  Bildes (Länge und Prüfsumme der Data-URI). Ein Bildtausch gilt damit als
  Änderung.

**Zu tun:** nichts. Hast du ein Logo getauscht und die Vorlage danach nur über
eine zweite, künstliche Änderung speichern können, ist sie richtig gespeichert.

## v1.10.67 — 2026-11-02 — Assistent: SMTP-Relay in jedem Modus wählbar, damit Port 587 auch in Azure erreichbar ist

- Die Seite *SMTP-Relay* enthält neben der Geräteliste auch die Einlieferung
  mit Login auf Port 587 (Sende-Identitäten), die in jedem Rückweg-Modus
  läuft. Ihr Menüpunkt erscheint nur bei eingeschaltetem Relay. Der Assistent
  ließ den Haken aber nur im Modus *SMTP Port 25* zu. In Graph-only und
  Graph++, also auch in jeder Azure-Installation, war der Weg für Geräte
  damit nicht zu erreichen.
- Jetzt ist der Haken *SMTP-Relay für eigene Geräte* in jedem Modus wählbar.
  Gedacht ist das Relay weiterhin für ein Gateway im eigenen Netz mit
  *SMTP Port 25*: Nur dort werden Geräte an ihrer Adresse erkannt, ohne dass
  sie umgestellt werden müssen. In anderen Modi lehnt das Gateway das
  weiterhin mit `451 4.3.2` ab, und der Hinweis im Assistenten sagt, dass dort
  nur die Einlieferung mit Login über Port 587 bleibt.

**Zu tun:** Willst du Geräte in Graph-only oder Graph++ (etwa in Azure)
einliefern lassen: *Einrichtung → Modus & Funktionen*, Haken *SMTP-Relay für
eigene Geräte* setzen, speichern. Danach unter *SMTP-Relay → Sende-Identitäten*
die Einlieferung über 587 einschalten und Identitäten anlegen.

## v1.10.63 — 2026-11-02 — Add-in beim Verfassen: „Fehler beim Laden: HTTP 403“ für Nutzer ohne Verwaltungsrolle behoben

- Der Bereich des Add-ins beim Verfassen (Signatur-Vorschau und
  Vorlagenwahl) zeigte jedem Postfach-Nutzer ohne Verwaltungsrolle „Fehler
  beim Laden: HTTP 403“. Der Link zum Self-Service darunter funktionierte.
  Ursache: Das Add-in meldet Postfach-Nutzer mit der Self-Service-Rolle an,
  die beiden Abrufe für Signatur und Vorlagenliste verlangten aber eine
  Verwaltungs- oder Bearbeitersitzung. Jetzt genügt jede gültige Sitzung.
  Eine Self-Service-Sitzung bekommt dabei nur das eigene Postfach, ein
  fremdes wird weiterhin mit 403 abgewiesen.
- Nicht betroffen: das automatische Einfügen der Signatur beim Verfassen und
  der Self-Service.

**Zu tun:** Nichts. Nach dem Update lädt der Bereich die Signatur.

## v1.10.60 — 2026-11-02 — Abwesenheit: Disclaimer wahlweise unter der Notiz

- **Disclaimer unter der Abwesenheit:** Neuer Schalter *Abwesenheit →
  „Zugewiesenen Disclaimer unter die Abwesenheit hängen“*
  (`OOO_APPEND_DISCLAIMER`, Vorgabe aus). Bisher ließen sich unter die
  Abwesenheitsnotiz nur Signatur und Banner hängen, der Disclaimer mit den
  Pflichtangaben nie. Die Reihenfolge ist wie im Mailweg: Signatur, Banner,
  Disclaimer. Die Vorschau im Self-Service zeigt den Disclaimer, sobald der
  Schalter an ist.

**Zu tun:** Nichts. Willst du den Disclaimer unter der Abwesenheit, schalte ihn
unter *Abwesenheit* ein.

## v1.10.56 — 2026-10-31 — Azure-Vorlage nach Marketplace-Richtlinie 300.4.4

- Die Vorlage belegt den SSH-Benutzer nicht mehr mit `azureuser` vor. Die
  Zertifizierungsrichtlinie verbietet Vorbelegungen für Benutzernamen; der
  Assistent fragt den Namen ab.
- Die Liste zulässiger VM-Größen steht nicht mehr in der Vorlage, sondern nur
  noch im Assistenten. Die Richtlinie verbietet einschließende Größenlisten in
  der Vorlage. Wer die Vorlage ohne Assistent aufruft, kann jede Größe angeben;
  `Standard_B2pls_v2` und `Standard_B2ps_v2` bekommen das ARM64-Image, alle
  anderen das x64-Image.

**Zu tun:** Nichts. Betrifft nur das Anlegen neuer VMs.

---

## v1.10.54 — 2026-10-31 — Azure-Vorlage erfüllt die Marketplace-Anforderungen

- **Die Vorlage erfüllt die Anforderungen des Azure Marketplace.** Dafür
  geändert:
  - API-Versionen auf `2025-04-01` (VM) und `2025-05-01` (Netzwerk); die
    bisherigen waren älter als zwei Jahre. Die VM entsteht damit unverändert:
    Sicherheitstyp „Standard“, Datenträger über SCSI.
  - Im Assistenten haben alle Felder einen Hinweistext, der SSH-Benutzer hat
    keine Vorbelegung mehr, und der SSH-Schlüssel hat eine Längengrenze.
- cloud-init richtet den Update-Watcher über `install-update-watcher.sh` ein
  (seit v1.10.49): Dienst aktiv und beim Start eingeschaltet, Gateway nach
  etwa drei Minuten bereit.

**Zu tun:** Nichts. Betrifft nur das Anlegen neuer VMs.

---

## v1.10.53 — 2026-10-31 — Azure-Assistent: Größenauswahl kennzeichnet statt filtert

- Die Größenauswahl des Assistenten listet alle Kandidaten und kennzeichnet
  die im Abo und in der Region gesperrten mit einem Hinweis (i): „Größe nicht
  verfügbar … NotAvailableForSubscription“. Der Tooltip sagt jetzt, dass du
  eine Größe ohne Hinweis wählst. Wählst du trotzdem eine gesperrte, lehnt
  Azure sie bei der Prüfung ab, bevor etwas angelegt wird.

**Zu tun:** Nichts. Betrifft nur das Anlegen neuer VMs.

---

## v1.10.52 — 2026-10-31 — Azure-Vorlage: Größenauswahl im eigenen Abo, Assistent im Portal

- **Neu: Assistent beim „Deploy to Azure“-Knopf** (`deploy/azure/createUiDefinition.json`).
  Er fragt VM-Name, Größe, SSH-Benutzer, öffentlichen SSH-Schlüssel und die
  erlaubte SSH-Quelle ab und prüft die Eingaben schon im Portal. Vorgeschlagen
  wird `Standard_B2pls_v2`.
- Welche VM-Größen verfügbar sind, legt Azure je Abo, Region und Zone fest.
  Eine nicht verfügbare Größe lässt die Prüfung der Vorlage scheitern, bevor
  etwas angelegt wird. Die Vorlage führt jetzt eine Kandidatenliste: ARM64 `Standard_B2pls_v2`, `Standard_B2ps_v2`, x64
  `Standard_B2als_v2`, `Standard_B2as_v2`, `Standard_B2s`, `Standard_B2ms`.
- `Standard_D2als_v6` ist nicht mehr dabei. Die Reihe läuft nur mit
  NVMe-Datenträgern und verlangt beschleunigte Netzwerkanbindung; beides setzt
  die Vorlage nicht, die Bereitstellung wäre gescheitert. Das Beispiel in
  `azure-vm-setup.ps1` nennt jetzt `Standard_B2als_v2`.

**Zu tun:** Nichts. Betrifft nur das Anlegen neuer VMs.

---

## v1.10.51 — 2026-10-31 — Nonprofit Edition, Betrieb nach Umgebung, neue Vertragsfassungen

- **Neu: Nonprofit Edition (LICENSE.md).** Gemeinnützige Organisationen nutzen
  das Gateway kostenlos und ohne Postfach-Obergrenze. Voraussetzung ist die
  Anerkennung bei Microsoft for Nonprofits, ein Freistellungsbescheid oder
  Feststellungsbescheid nach § 60a AO oder eine gleichwertige Anerkennung im
  eigenen Land; Größe und Rechtsform spielen keine Rolle. Ab dem 101. Postfach
  gibt es dafür eine kostenlose Nonprofit-Lizenz mit zwölf Monaten Laufzeit,
  die auf neuen Nachweis verlängert wird. Sie umfasst alle Funktionen;
  S/MIME-Zertifikate bleiben nach Preisliste kostenpflichtig. Entfällt die
  Gemeinnützigkeit, endet die Lizenz mit ihrer Laufzeit, ohne Nachberechnung.
  Dashboard und Postfach-Seite weisen bei der Lizenzangabe darauf hin.
- **Neu: Betrieb nach Umgebung, für alle Editionen.** In der eigenen Umgebung
  der Organisation (eigene Server oder ein Cloud-Abonnement auf ihren Namen)
  betreibt sie das Gateway selbst oder durch einen Dienstleister ihrer Wahl.
  Als Managed Service in einer fremden Umgebung betreiben es nur der
  Lizenzgeber oder ein von ihm schriftlich autorisierter Partner. Bisher war
  nur der Betrieb durch den Lizenznehmer in eigener Infrastruktur vorgesehen.
- **Geltungsbereich.** Die Bedingungen gelten ausdrücklich auch gegenüber
  juristischen Personen und rechtsfähigen Personengesellschaften, etwa
  gemeinnützigen Vereinen, die nicht in jedem Fall Unternehmer nach § 14 BGB
  sind. Verträge mit Verbrauchern werden weiterhin nicht geschlossen.
- **Neue Fassungen:** Hub-Nutzungsbedingungen 2.4, Lizenzbedingungen-Ergänzung
  3.0, Preisliste 1.4, Produkt-Datenschutzhinweise 1.2, Auftragsverarbeitung
  1.1, Zahlungsbedingungen Rechnungskauf 1.1. Jede Fassung führt oben ihre
  Änderungen gegenüber der vorigen auf. Ein Managed Service bedarf einer
  gesonderten Vereinbarung samt Auftragsverarbeitungsvertrag.

**Zu tun:** Stimme den neuen Fassungen zu: Die Leiste „Geänderte
Vertragsbedingungen liegen zur Zustimmung bereit“ oben in der Oberfläche →
*Ansehen und zustimmen*. Bis dahin gilt die bisherige Fassung fort, neue
kostenpflichtige Vorgänge (Lizenzkauf, Guthaben, Rechnungskauf,
Diagnosepaket) sind gesperrt. Der Mailfluss läuft unverändert weiter.

---

## v1.10.50 — 2026-10-31 — Azure-Vorlage: nur tatsächlich angebotene VM-Größen

- Die Auswahl der VM-Größe in der Vorlage enthielt drei x64-Größen
  (`Standard_B2als_v2`, `Standard_B2s`, `Standard_B2ms`), die Azure in
  northeurope nicht führt. Die Bereitstellung wäre erst beim Anlegen der VM
  gescheitert. Angeboten werden jetzt die vier ARM64-Größen und als x64-Größe
  `Standard_D2als_v6` (2 vCPU, 4 GB). Das Beispiel in `azure-vm-setup.ps1`
  nennt dieselbe Größe.

**Zu tun:** Nichts. Betrifft nur das Anlegen neuer VMs.

---

## v1.10.49 — 2026-10-31 — Azure: Gateway per Vorlage aus dem Portal ausrollen

- **Neu: „Deploy to Azure“.** README und `docs/installation.md` haben einen
  Knopf, der die Vorlage `deploy/azure/azuredeploy.json` im Azure-Portal öffnet.
  Sie legt eine Debian-12-VM an (Vorgabe `Standard_B2pls_v2`, ARM64, 2 vCPU,
  4 GB; wahlweise x64), dazu statische IP, Netzwerk-Sicherheitsgruppe mit 22,
  80, 443, 25 und 587, und ein eigenes virtuelles Netz. Beim ersten Start
  installiert cloud-init Docker und das Gateway und richtet den Update-Watcher
  ein. Eine Kommandozeile ist dafür nicht nötig. SSH lässt sich in der Vorlage
  auf eine Quelladresse beschränken.
- **Eine Quelle für die Erstinstallation.** Die cloud-init-Konfiguration steht
  jetzt in `deploy/azure/cloud-init.yaml`. `azure-vm-setup.ps1` liest sie, statt
  eine eigene Fassung mitzuführen, und die Vorlage bettet sie ein. Den
  Update-Watcher richtet cloud-init über `install-update-watcher.sh` ein, wie
  auf jedem anderen Host.
- `azure-vm-setup.ps1`: Vorgabegröße `Standard_B2pls_v2` statt
  `Standard_B2ps_v2` (gleiche Leistung, halber Preis).
  Die `.env` enthält nur noch den Sitzungsschlüssel der Oberfläche; die
  leeren Platzhalter für Tenant, App und Smarthost entfallen, weil der
  Einrichtungsassistent diese Werte setzt. Die cloud-init-Datei wird ohne
  Byte-Order-Mark geschrieben.

**Zu tun:** Nichts. Bestehende Installationen sind nicht betroffen; die
Vorlage und das geänderte Skript wirken nur beim Anlegen einer neuen VM.

---

## v1.10.48 — 2026-10-30 — Outlook Classic: Trennlinie zum Zitat wieder sichtbar

- **Behoben: Bei Antworten aus Outlook Desktop fehlte in Outlook Classic die
  Linie zwischen Signatur bzw. Banner und dem zitierten Text.** Outlook Desktop
  hängt seinen Antworttrenner als oberen Rand an den „Von:“-Block. Das Gateway
  setzt Signatur und Banner unmittelbar davor, und beide enden mit einer
  Tabelle. Outlook Classic zeichnet den Rand eines Blocks, der direkt auf eine
  Tabelle folgt, nicht. Im Browser war die Linie zu sehen, in Outlook Classic
  nicht. Im HTML der Mail stand sie in jedem Fall.
- Jetzt steht zwischen eingefügtem Block und Trenner ein leerer Absatz, wie
  ihn Outlook dort selbst setzt. Der Absatz liegt innerhalb der
  Gateway-Markierungen und vermehrt sich bei weiteren Durchläufen nicht.
- Antworten aus Outlook für iOS, Outlook im Web, Apple Mail und Gmail sind
  nicht betroffen. Dort ist die Linie ein eigenes Element oder wird vom
  Gateway selbst gesetzt.

**Zu tun:** Nichts. Die Änderung gilt für alle Mails, die nach dem Update
verarbeitet werden. Bereits versendete Mails bleiben, wie sie sind.

---

## v1.10.47 — 2026-10-26 — Handy: Hinweis, welche Signatur eingefügt wurde

- **Neu: Hinweiszeile in Outlook für iOS und Android.** Fügt das
  Verfassen-Add-in eine Signatur ein, steht oben im Entwurf zum Beispiel
  „Signatur „Standard“ eingefügt – ändern unter Apps → Signatur &
  Abwesenheit“. Outlook auf dem Handy kennt beim Verfassen keine Add-in-Knöpfe,
  nur das Start-Ereignis. Die Zeile ist deshalb der einzige Hinweis, welche
  Vorlage kam und wo man sie ändert. Am PC erscheint sie nicht, dort steht der
  Knopf bereit.
- Der Signatur-Abruf des Add-ins liefert dafür zusätzlich den Namen der
  Vorlage. Der Name der App kommt aus derselben Quelle wie das Teams-Paket.

**Zu tun:** Nichts. Das Manifest bleibt unverändert, die Laufzeit liefert das
Gateway live aus. Ein neues Hochladen oder eine neue Zustimmung ist nicht
nötig.

---

## v1.10.46 — 2026-10-26 — Add-ins: Zuweisung an alle, Benutzerrollen für Add-ins

- **Neu: Hinweis auf zwischengespeicherte Add-ins.** Eine schon offene
  Outlook-Sitzung, vor allem Outlook im Web, merkt eine neue Bereitstellung
  über *Integrierte Apps* nicht. Das Verfassen-Add-in fügt dort dann nichts
  ein, obwohl es richtig bereitgestellt ist. *Einrichtung → Outlook-Add-in*
  sagt jetzt: zum Testen ab- und neu anmelden. Als Nachweis gilt die Zeile
  `Verfassen-Add-in: Signatur … geliefert` im Protokoll. `Get-App` zeigt
  Bereitstellungen über *Integrierte Apps* nicht.
- **Geändert: Add-ins und App für alle Benutzer zuweisen.** *Einrichtung →
  Outlook-Add-in* empfiehlt jetzt an allen drei Stellen (Knopf, Verfassen,
  App) die Zuweisung *Alle Benutzer* statt der Verteilerliste. Bei Postfächern,
  die das Gateway nicht betreut, hat das Add-in nichts zu tun. Eine engere
  Zuweisung bringt also keinen Vorteil.
- **Neu: Hinweis auf die Benutzerrollen für Add-ins.** Ohne *My Custom Apps*,
  *My Marketplace Apps* und *My ReadWriteMailbox Apps* in der
  Rollenzuweisungsrichtlinie laufen die Add-ins nur bei Admins. Eine Admin-Rolle
  hebt die Sperre auf, deshalb fällt es beim Einrichten nicht auf. Normale
  Nutzer sehen „Der Zugriff auf Add-Ins wurde von Ihrer Organisation
  eingeschränkt“, und das Verfassen-Add-in fügt nichts ein. Die App „Signatur &
  Abwesenheit“ läuft trotzdem.
- **Neu: Die Abnahme prüft die Benutzerrollen für Add-ins.** Der neue Punkt
  „Add-ins für alle Nutzer erlaubt“ liest die Standard-Rollenzuweisungsrichtlinie
  und `AppsForOfficeEnabled`, nur lesend. Er meldet fehlende Rollen mit dem Weg
  im Exchange Admin Center. Das Gateway ändert die Richtlinie nicht, sie ist
  eine Entscheidung im Tenant. Postfächer mit einer eigenen Richtlinie prüft
  der Punkt nicht.

**Zu tun:** Öffne die Abnahme und sieh dir den Punkt „Add-ins für alle Nutzer
erlaubt“ an. Meldet er fehlende Rollen, hake sie im Exchange Admin Center
unter *Rollen → Benutzerrollen* an.

---

## v1.10.45 — 2026-10-26 — Teams-App für alle anheften: Hinweis in Einrichtung und Doku

- **Neu: Hinweis zum zentralen Anheften.** *Einrichtung → Outlook-Add-in →
  Deployment im Teams Admin Center* und `docs/betrieb.md` beschreiben jetzt
  den Weg, „Signatur & Abwesenheit“ in Teams für alle anzuheften: über die
  Einrichtungsrichtlinie *Global (organisationsweiter Standard)* → *Angeheftete
  Apps*. Die Änderung wirkt laut Microsoft nach einigen Stunden.
- **Für Outlook gibt es keinen solchen Weg.** Die Einrichtungsrichtlinie gilt
  nur für Teams. In der linken Leiste von Outlook heftet jeder Nutzer die App
  selbst an (*Weitere Apps* → Rechtsklick → *Anheften*).

**Zu tun:** Nichts. Wenn du die App in Teams für alle anheften willst, folge
dem Hinweis unter *Einrichtung → Outlook-Add-in*.

---

## v1.10.44 — 2026-10-23 — Post anderer Gateways umging die eingehenden S/MIME-Regeln

- **Korrektur: Signierte und verschlüsselte Post von einem anderen Gateway
  erreichte dein Gateway nicht.** Das Gateway markiert bearbeitete Post mit
  `X-Sig-Applied`, damit die Transportregeln sie nicht noch einmal umleiten.
  Der Wert war bisher überall `1`, auch bei jeder anderen Installation. Kam
  eine Mail von einem anderen Gateway, trug sie die Markierung also schon.
  Die eingehenden S/MIME-Regeln deines Tenants nahmen sie deshalb aus: Das
  Zertifikat des Absenders wurde nicht übernommen, und verschlüsselte Post
  wäre nicht entschlüsselt worden. Auch das Gateway selbst hielt solche Post
  für schon bearbeitet.
- **Neu: eine eigene Kennung je Installation.** Der Wert ist jetzt aus der
  Tenant-ID abgeleitet (`1-` und zwölf Hexzeichen). Die Regeln nehmen genau
  diesen Wert aus. Eine fremde Markierung ersetzt das Gateway durch die
  eigene. Zwei Gateways im selben Tenant teilen die Kennung.
- **Neu: Prüfen und Angleichen.** Unter *Einstellungen → Signatur →
  Erweiterte Einstellungen* zeigt das Feld *Loop-Detection-Header* die
  Kennung dieser Installation. *Regeln prüfen* liest die Ausnahme aller
  Gateway-Regeln, *Regeln angleichen* setzt sie auf die eigene Kennung. Dabei
  ändert sich nur diese Ausnahme; Gruppen, Connectoren und übrige Bedingungen
  bleiben. Die Abnahme hat dafür den Punkt *Transportregeln mit eigener
  Loop-Kennung*. Neue Regeln bekommen die Kennung von der Einrichtung.
- Bis zum Angleichen läuft der Mailfluss wie bisher: Die alten Regeln nehmen
  auch die neue Kennung aus, weil sie mit `1` beginnt. Erst nach dem
  Angleichen erreicht Post anderer Gateways deine S/MIME-Regeln. Beim
  Angleichen kann eine Mail, die gerade unterwegs ist, einmal ein zweites Mal
  durchs Gateway laufen.

**Zu tun:** Öffne nach dem Update *Einstellungen → Signatur → Erweiterte
Einstellungen*, tippe beim *Loop-Detection-Header* auf *Regeln prüfen* und
danach auf *Regeln angleichen*. Betreibst du mehrere Gateways im selben
Tenant, aktualisiere zuerst alle und gleiche dann an jedem die Regeln an.

## v1.10.43 — 2026-10-23 — Anmeldeseite: Logo-Animation kürzer

- **Geändert: Der Ablauf dauert rund 2 statt 5 Sekunden.** Der Brief steckt
  von Anfang an halb im Umschlag und rutscht hinein, die Unterschrift entsteht
  gleichzeitig. Danach schließt sich die Lasche, und Siegel und Schloss
  erscheinen.

**Zu tun:** nichts — die Änderung kommt mit dem Update.

## v1.10.42 — 2026-10-23 — Anmeldeseite: geöffneter Umschlag richtig gezeichnet

- **Korrektur: Die aufgeklappte Lasche knickte an den Seiten ab.** Ihre Kanten
  laufen jetzt gerade von der Spitze zu den Ecken, als Spiegelbild der dunklen
  Innenseite samt der Rundung an der Knickkante.
- **Korrektur: Der Brief schimmerte beim Schließen noch einmal durch.** Er
  verschwindet jetzt in dem Moment, in dem die Lasche zu ist. Der Einschub
  wird erst danach ausgeblendet.

**Zu tun:** nichts — die Änderung kommt mit dem Update.

## v1.10.41 — 2026-10-23 — Anmeldeseite: Logo als Animation

- **Neu: Das Logo der Anmeldeseite spielt beim Laden einmal einen kurzen
  Ablauf.** Ein Brief fliegt in den offenen Umschlag, die Lasche schließt
  sich, dann erscheinen Unterschrift, Siegel und Schloss. Am Ende steht das
  bisherige Bild. Die Animation steckt als CSS in der SVG-Datei und braucht
  kein Skript. Ist im Betriebssystem *Bewegung reduzieren* eingestellt,
  erscheint sofort das fertige Bild.

**Zu tun:** nichts — die Änderung kommt mit dem Update.

## v1.10.40 — 2026-10-23 — Zertifikate: bei allen Anbietern erst die Zustimmung, dann die Bestellung

- **Geändert: Auch über den Hub wird nur noch mit Einwilligung bestellt.** Bei
  CASTLE galt das schon seit v1.10.35, weil dort nur das Gateway die Challenge
  beantworten kann. Bei Anbietern über den Hub bestellte das Gateway bisher
  auch ohne Einwilligung; der Postfachinhaber musste dann den Link in der Mail
  der Zertifizierungsstelle selbst klicken. Jetzt gilt für alle Anbieter
  derselbe Ablauf: Fehlt die Einwilligung, bekommt der Inhaber die Anfrage
  per Mail, und erst nach seiner Zustimmung wird bestellt. Ohne Zustimmung
  entsteht keine Bestellung und kein Schlüssel. Das gilt für die
  Einzelbestellung, den Sammellauf, das automatische Bestellen beim
  Aktivieren und die Verlängerung.
- **Geändert: Die Ankündigung an den Postfachinhaber fordert nicht mehr zum
  Klicken auf.** Die Nachricht *Zertifikat: Bestätigung angekündigt* sagt
  jetzt, dass die Mail der Zertifizierungsstelle echt ist und der Inhaber
  darin nichts tun muss. Den Bestätigungslink klickt das Gateway mit seiner
  Zustimmung.
- Bestellungen, die vor diesem Update ohne Einwilligung angelegt wurden,
  bleiben wie bisher: Der Inhaber bestätigt sie selbst.

**Zu tun:** Hast du die Nachricht *Zertifikat: Bestätigung angekündigt*
angepasst, prüfe ihren Wortlaut unter *Signaturen → Vorlagen → Nachrichten an
Postfachinhaber*. Deine Fassung hat Vorrang vor der neuen Vorgabe und fordert
womöglich noch zum Klicken auf.

## v1.10.39 — 2026-10-23 — „#nosig #nodigsig“ führte zu einer voll signierten Mail

- **Korrektur: Wer beide Trigger in den Betreff schrieb, bekam das Gegenteil.**
  Das Gateway unterdrückte HTML-Signatur und S/MIME und entfernte die Trigger
  aus dem Betreff. Die Markierung `X-Sig-Applied`, an der die Transportregel
  bereits bearbeitete Post erkennt, setzte es aber nur beim Signieren. Die
  Regel schickte die Mail deshalb ein zweites Mal zum Gateway. Dort fehlten
  die Trigger schon, und die Mail ging mit HTML-Signatur und S/MIME hinaus.
  Ebenso betroffen waren *#nosig* bei abgeschaltetem oder mangels Zertifikat
  ausbleibendem S/MIME, im Wartungsmodus zurückgehaltene Mails dieser Art und
  der Fallback nach einem Verarbeitungsfehler (*Bei Fehler Original
  zustellen*). Ein Fallback konnte dabei im Kreis laufen. Jede Mail, die das
  Gateway an Exchange zurückgibt, trägt die Markierung jetzt, ob signiert oder
  nicht.

**Zu tun:** nichts — die Korrektur kommt mit dem Update.

## v1.10.38 — 2026-10-23 — Transportregel: alte Empfängerbedingung erkennen und gezielt entfernen

- **Korrektur: Eine alte Empfängerbedingung an der Signatur-Regel blieb
  unbemerkt.** Bis v1.8.63 legte die Einrichtung die Transportregel mit
  *„The recipient is located 'NotInOrganization'“* (`SentToScope`) an. Damit
  erreicht rein interne Post das Gateway nie, und *Rein interne Mails auch
  signieren* wirkt nicht. Bei Mails an interne und externe Empfänger spaltet
  Exchange die Nachricht auf, und der interne Teil läuft unsigniert am Gateway
  vorbei. Seit v1.8.64 entsteht die Regel ohne diese Bedingung, und *Connector
  neu einrichten* entfernt sie an bestehenden Regeln. Angezeigt wurde sie aber
  nirgends. Der Heilweg setzt zudem die Connectoren neu, darunter die
  TLS-Domäne des ausgehenden Connectors. Hinter einem Proxy mit anderem
  Zertifikat kann das die Zustellung unterbrechen.
- **Neu: Prüfung an drei Stellen.** Unter *Einstellungen → Signatur →
  Erweiterte Einstellungen* steht beim Schalter *Rein interne Mails auch
  signieren* der zuletzt gelesene Stand, mit dem Knopf *Transportregel prüfen*.
  Die Abnahme (*Einrichtung → Verbindungstest & Abnahme*) hat den Punkt
  *Transportregel ohne Empfängerbedingung*. Ist der Bypass-Wächter
  eingerichtet, warnt zudem die tägliche Regelabfrage im Protokoll.
- **Neu: Knopf *Empfängerbedingung entfernen*.** Er entfernt an der
  Signatur-Regel nur `SentToScope` und liest danach nach. Connectoren und alle
  übrigen Bedingungen bleiben unberührt. Fehlt der Regel die Bedingung *„The
  sender is a member of …“*, ändert er nichts und meldet das. Ohne diese
  Bedingung gälte die Regel sonst für jeden Absender des Tenants.

**Zu tun:** Öffne *Einstellungen → Signatur → Erweiterte Einstellungen* und
tippe auf *Transportregel prüfen*. Meldet die Prüfung eine Empfängerbedingung,
tippe auf *Empfängerbedingung entfernen*. Nach 5–15 Minuten erreicht auch
interne Post der aktivierten Postfächer das Gateway. Ob sie signiert wird,
entscheidet *Rein interne Mails auch signieren*; ist der Schalter aus, geht
sie unverändert durch.

## v1.10.37 — 2026-10-23 — Ergebnismeldung neben Knöpfen wieder sichtbar

- **Korrektur: Ergebnisse neben einem Knopf blieben unsichtbar.** Bei Knöpfen
  mit Fortschrittsanzeige daneben, etwa *Erreichbarkeit prüfen* an beiden
  Outlook-Add-ins, erschien kurz *Prüfe…*, danach aber keine Meldung. Jetzt
  erscheint die Meldung an allen Knöpfen mit diesem Ablauf.

**Zu tun:** nichts — die Korrektur kommt mit dem Update.

## v1.10.36 — 2026-10-22 — Einrichtung: das Verfassen-Add-in bereitstellen

- **Korrektur: Die Einrichtung bot das Add-in, das die Signatur beim Verfassen
  selbst einfügt, gar nicht an.** Unter *Einstellungen → Einrichtung →
  Outlook Add-in* standen nur das Manifest des Knopfs und die Teams-App. Das
  Verfassen-Add-in (`/addin/verfassen/manifest.xml`, Start-Ereignis bei jeder
  neuen Mail) lieferte das Gateway zwar aus, die Seite verlinkte es aber
  nirgends. Der Hinweis *„Zeigt die Gateway-Signatur beim Verfassen direkt in
  Outlook“* bezog sich auf den Knopf, las sich aber wie das automatische
  Einfügen. Wer danach vorging, hatte nur den Knopf bereitgestellt. Beim
  Verfassen fügte dann nichts ein, und die Signatur kam erst beim Versand vom
  Gateway.
- **Neu: eigener Abschnitt *Signatur automatisch beim Verfassen*.** Er enthält
  die Manifest-Adresse zum Kopieren, Öffnen und Herunterladen, die Prüfung der
  Erreichbarkeit und die ausgelieferte Fassung mit Datum. Er nennt die
  Voraussetzung an der Anmeldung (NAA, nachzutragen über *Anmeldung prüfen*)
  und die Schritte in *Integrierte Apps*. Der Knopf hat eine eigene
  Überschrift; dort steht jetzt ausdrücklich, dass er nicht von selbst einfügt.

**Zu tun:** Soll die Signatur beim Verfassen neuer Mails von selbst
erscheinen, stelle das Verfassen-Add-in bereit. Öffne dazu *Einstellungen →
Einrichtung → Outlook Add-in → Signatur automatisch beim Verfassen*, kopiere
die Manifest-Adresse und lade sie im M365 Admin Center unter *Integrierte
Apps → Apps hochladen → Office-Add-In* hoch. Weise das Add-in den Postfächern
zu. Vorher *Anmeldung prüfen* ausführen und fehlende NAA-Einträge in Entra
ergänzen lassen. Das Knopf-Add-in bleibt daneben bestehen.

## v1.10.35 — 2026-10-22 — S/MIME: Einwilligung, bevor das Gateway im Namen eines Postfachs handelt

- **Korrektur: Der CASTLE-Weg handelte ohne Einwilligung.** Beim Bezug über
  CASTLE liest das Gateway die Challenge-Mail im Postfach des Inhabers und
  antwortet in dessen Namen. Der Haken *Automatische Bestätigung des Besitzes
  der E-Mail-Adresse* wurde dabei nie geprüft: Auch ohne ihn las und antwortete
  das Gateway. Er nannte außerdem nicht, was er erlaubt. Bei den Anbietern über
  den Hub las die Statusanzeige das Postfach ebenfalls ohne Haken.
- **Neu: Einwilligung mit genanntem Umfang.** Das Gateway liest das Postfach
  und antwortet bzw. bestätigt im Namen des Inhabers nur mit einer
  Einwilligung, die beides umfasst. Festgehalten werden Umfang, Zeitpunkt und
  wer eingewilligt hat. Durchgesetzt wird das an den Stellen, die lesen oder
  handeln: vor der CASTLE-Bestellung, vor jedem Lesen des Postfachs und vor
  jeder Antwort. Das gilt auch für bereits laufende Bestellungen und für die
  automatische Verlängerung.
- **Zwei Wege zur Einwilligung:**
  - **Du als Administrator:** in der Zeile des Postfachs unter *… →
    Einwilligung → Als Administrator einwilligen*, im Sammellauf über den Haken
    *Ich willige als Administrator ein …* (jetzt standardmäßig aus) oder für
    die Automatik unter *Einstellungen → S/MIME → Zertifikat bestellen*.
  - **Der Postfachinhaber:** Er bekommt eine Mail mit einem Link. Auf der
    Bestätigungsseite stimmt er zwei Punkten getrennt zu, dem Lesen seines
    Postfachs und dem Antworten in seinem Namen, und zwar per Knopf. Das bloße
    Öffnen des Links ändert nichts; Mail-Scanner öffnen Links vorab. Der Link
    gilt 7 Tage und nur einmal. Nach der Zustimmung startet die Bestellung von
    selbst. Den Text der Mail kannst du wie die übrigen Nutzer-Mails anpassen
    (*Zertifikat: Zustimmung erbeten*).
- Fehlt die Einwilligung, bestellt das Gateway über CASTLE nicht. Stattdessen
  gilt:
  - *Zertifikat bestellen* bietet dir an, selbst einzuwilligen oder den Inhaber
    zu fragen.
  - Sammellauf und Automatik fragen den Inhaber per Mail.
  - Die Verlängerung fragt ihn ebenfalls, höchstens einmal je offene Anfrage.
  Bei Anbietern über den Hub klickt der Inhaber ohne Einwilligung den Link der
  Zertifizierungsstelle selbst.

**Zu tun:**
1. Der bisherige Haken *Automatische Bestätigung* gilt **nicht** mehr als
   Einwilligung, weil er den Umfang nicht nannte. Willige für die betroffenen
   Postfächer neu ein (*S/MIME → … → Einwilligung*) oder frage die Inhaber an.
   Sonst warten künftige Verlängerungen über CASTLE auf die Zustimmung des
   Inhabers und schicken ihm dafür eine Mail.
2. Nutzt du *Automatisch bestellen, sobald ein Postfach für S/MIME aktiviert
   wird*: Setze unter *Einstellungen → S/MIME → Zertifikat bestellen* den
   neuen Haken *Ich willige als Administrator ein …*, wenn das Gateway ohne
   Rückfrage beim Inhaber bestellen soll.
3. Der Link in der Mail an den Inhaber führt auf die Außenadresse des
   Gateways. Er muss sie von seinem Rechner aus erreichen.

## v1.10.34 — 2026-10-22 — S/MIME-Seite: nach der Ausstellung neu laden

- **Korrektur: Nach erfolgreicher Ausstellung blieb die Postfachzeile beim
  alten Stand.** Nach einer Ausstellung räumt das Gateway die Bestellung ab.
  Die Zeile wartete aber auf eine noch vorhandene Bestellung, um neu zu laden,
  und lud deshalb nach einem Erfolg nie. Sie zeigte weiter „kein Zertifikat“,
  „CASTLE validiert…“ oder den Fehler einer älteren Bestellung, bis man die
  Seite selbst neu lud. Jetzt lädt die Seite neu, sobald sie eine laufende
  Bestellung enden sieht.
- Dasselbe beim Sammellauf: Wird eine Bestellung ausgestellt, während die Seite
  offen ist, lädt sie nach dem Lauf neu. So zeigen die Zeilen das neue
  Zertifikat.

**Zu tun:** nichts.

## v1.10.33 — 2026-10-22 — Direktversand: fehlende Date- und Message-ID-Zeilen ergänzt

- **Korrektur: Mails vom Gateway gingen im Direktversand ohne `Date:` und
  `Message-ID:` hinaus.** Einige Mails baut das Gateway selbst, etwa die
  Antwort auf die ACME-Challenge von CASTLE. Auf dem Weg über Exchange Online
  ergänzt Exchange beide Kopfzeilen, der eigene Postfix tut das nicht. Mit dem
  Direktversand (*Externe Empfänger → direkt*) ging deshalb die
  Challenge-Antwort ohne Datum und ohne Message-ID hinaus. `Date:` ist nach
  RFC 5322 Pflicht. CASTLE hat solche Antworten dennoch angenommen und
  Zertifikate ausgestellt. Das Gateway ergänzt fehlende `Date:`- und
  `Message-ID:`-Zeilen jetzt vor der DKIM-Signatur, für jede Mail im
  Direktversand. Vorhandene bleiben unverändert. Zusätzlich setzt die
  Challenge-Antwort beide selbst.

**Zu tun:** nichts.

## v1.10.32 — 2026-10-22 — Berechtigungen erteilen: bereits erteilte Rollen ohne Warnung

- Beim Erteilen fehlender Berechtigungen versucht das Gateway jede Rolle
  zuzuweisen. Für jede schon vorhandene Rolle stand bisher eine Warnung im
  Protokoll („Could not grant … already exists on the object“), obwohl das kein
  Fehler ist. Jetzt steht dort ein Hinweis „… bereits erteilt“. Echte
  Fehlschläge bleiben Warnungen.

**Zu tun:** nichts.

## v1.10.31 — 2026-10-22 — S/MIME: Standardbezugsweg und Knopf „Zertifikat bestellen“

- **Neu: Standardbezugsweg für neue Postfächer.** Die Karte *Zertifikat
  automatisch bestellen* unter *Einstellungen → S/MIME* heißt jetzt
  *Zertifikat bestellen*. Oben wählst du den *Standardbezugsweg für neue
  Postfächer*, mit demselben Dropdown wie bisher; darunter steht der Haken
  *Automatisch bestellen, sobald ein Postfach für S/MIME aktiviert wird*.
  Der Standardbezugsweg gilt für alle Postfächer, für die noch kein eigener
  Bezugsweg gewählt ist. Bisher stand ein neues Postfach auf *Assistiert
  manuell*, und *Auto-Enroll* blieb ausgegraut, bis man den Weg hinter *…* in
  der Postfachzeile änderte. Mit der neuen Wahl *Keiner — je Postfach wählen*
  bleibt es bei diesem Verhalten. Die automatische Bestellung verlangt einen
  Standardbezugsweg.
- **Neu: Knopf *Zertifikat bestellen*** in den Zeilen der S/MIME-Seite für
  Postfächer ohne Zertifikat, anstelle von *Auto-Enroll*. Kann der Bezugsweg
  nicht selbst bestellen, öffnet der Knopf die Einstellungen der Zeile, statt
  ausgegraut zu sein. Eine Bestellung über den Standardbezugsweg hält den Weg
  am Postfach fest. Spätere Verlängerungen nutzen ihn auch dann, wenn du den
  Standard änderst.
- Die automatische Verlängerung bestehender Zertifikate nutzt den
  Standardbezugsweg nicht. Sie bleibt beim Weg, der am Postfach eingetragen
  ist.

**Zu tun:** nichts. Willst du den Standardbezugsweg nutzen, wähle ihn unter
*Einstellungen → S/MIME → Zertifikat bestellen*. Hattest du die automatische
Bestellung schon eingeschaltet, ist ihr bisheriger Bezugsweg jetzt der
Standardbezugsweg.

## v1.10.30 — 2026-10-22 — S/MIME-Sammelbestellung: Fortschritt sichtbar

- **Korrektur: Die Anzeige eines Sammellaufs blieb stehen.** Das Gateway meldet
  den Zustand eines Laufs klein geschrieben (`laeuft`, `pausiert` …), die Seite
  verglich mit `LAEUFT`. Dadurch stand der Zustand roh da („laeuft“), die
  Knöpfe *Abbrechen* und *Fortsetzen* erschienen nie, die Farben je Zustand
  griffen nicht, und vor allem fragte die Seite nicht nach: Es blieb bei
  „0 von 1 erledigt“, bis man die Seite neu lud.
- **Neu: Stand je Bestellung.** Im Lauf heißt eine Bestellung erledigt, sobald
  sie bei der Zertifizierungsstelle aufgegeben ist. Ausgestellt wird danach,
  bei CASTLE nach Challenge-Mail und Validierung. Die Anzeige sagt jetzt
  „aufgegeben“ statt „erledigt“ und nennt das Postfach, das gerade bestellt
  wird. Für jede aufgegebene Bestellung zeigt sie den Stand („Warte auf
  Challenge-E-Mail…“, „CASTLE validiert…“, „Zertifikat ausgestellt“). Sie
  fragt weiter nach, bis alle Bestellungen ausgestellt oder gescheitert sind.

**Zu tun:** nichts.

## v1.10.29 — 2026-10-22 — Einfügefeld: Fehlermeldung bricht um

- Eine Fehlermeldung neben dem Einfügefeld der Admin-Anmeldung wurde auf
  schmalen Bildschirmen rechts abgeschnitten. Sie bricht jetzt um.

**Zu tun:** nichts.

## v1.10.28 — 2026-10-22 — Einfügefeld der Admin-Anmeldung: Anleitung ungekürzt

- Die Anleitung über dem Einfügefeld (v1.10.27) wurde auf schmalen
  Bildschirmen wie andere Erklärtexte auf zwei Zeilen mit *mehr* gekürzt. Sie
  ist der eigentliche Inhalt und steht jetzt immer vollständig da.

**Zu tun:** nichts.

## v1.10.27 — 2026-10-22 — Admin-Anmeldung: Rücksprung über HTTPS statt localhost

- **Korrektur: falsche Rücksprungadresse an der Bootstrap-App.** Nach der
  Einrichtung trägt das Gateway an der Bootstrap-App die Adresse ein, über die
  Admin-Anmeldungen zurückkehren. Ohne gesetzte Add-in-Basisadresse war das
  `https://<Hostname>:<interner Port>/auth/callback`, bei der Vorgabe also
  `…:8080/…`. Öffentlich liefert das Gateway aber auf 443 aus, und die
  Anmeldung erwartet die Adresse ohne Port. Weil beide nie übereinstimmten,
  endete jede Admin-Anmeldung, etwa *Fehlende Berechtigungen erteilen*, in
  einem Fenster „localhost … nicht erreichbar“. Eingetragen wird jetzt dieselbe
  Adresse, die die Anmeldung verwendet.
- **Korrektur: Einfügen der localhost-Adresse kannte nur die Ersteinrichtung.**
  Für diesen Fall ist vorgesehen, die Adresse aus dem Anmeldefenster einzufügen.
  Das Gateway führte dann aber für jeden eingefügten Code die komplette
  Ersteinrichtung aus, auch wenn er aus *Fehlende Berechtigungen erteilen*
  stammte. Jetzt entscheidet der Ablauf, der die Anmeldung gestartet hat, über
  die Wirkung: Berechtigungen erteilen, Zuweisungen für den Bypass-Wächter
  oder Einrichtung. Eine Anmeldung für die Gateway-Oberfläche (SSO) lässt sich
  so nicht abschließen.
- **Neu: Einfügefeld an der Berechtigungsbox und beim Bypass-Wächter.** Endet
  die Anmeldung auf localhost, erscheint unter dem Knopf ein Feld für die
  Adresse aus dem Anmeldefenster.
- **Selbstheilung:** *Fehlende Berechtigungen erteilen* trägt mit derselben
  Anmeldung auch die fehlende Rücksprungadresse an der Bootstrap-App nach. Die
  nächste Admin-Anmeldung kehrt dann über HTTPS zurück.
- Die Karte *SSO Redirect URI* im Abschnitt *Outlook Add-in* erschien bisher
  nur mit gesetzter Add-in-Basisadresse. Sie richtet sich jetzt nach derselben
  Adresse wie die Anmeldung und warnt damit auch, wenn nur der öffentliche
  Hostname gesetzt ist.
- Der Knopf *Redirect URI in Entra aktualisieren* kehrt über den internen
  Port zurück. Bei der Vorgabe (Port 443 nach außen) ist der nicht
  erreichbar. Nutze den Weg über die Berechtigungsbox.

**Zu tun:** nur, wenn Admin-Anmeldungen bei dir in einem Fenster „localhost …
nicht erreichbar“ enden. Klicke unter *Einrichtung* an einer Berechtigungsbox
auf *Fehlende Berechtigungen erteilen* und füge die Adresse aus dem
Anmeldefenster in das Feld darunter ein. Danach ist die HTTPS-Rücksprungadresse
eingetragen. Fehlt keine Berechtigung, ist der Knopf ausgeblendet; dann ist
bisher nichts zu tun.

## v1.10.26 — 2026-10-22 — Einrichtung: der Add-in-Schalter speichert sofort

- **Outlook Add-in bereitstellen** speichert jetzt beim Anklicken, wie der Haken
  *Teams-App bereitstellen*. Bisher brauchte es dafür den Knopf *Speichern*
  am Ende des Abschnitts, unter Gateway-URL, Anleitungen und Teams-App. Dort
  sah er aus, als gehöre er zur Teams-App. Er ist entfallen. Scheitert das
  Speichern, springt der Haken zurück, und die Meldung steht neben dem Haken.

**Zu tun:** nichts.

## v1.10.25 — 2026-10-22 — Einrichtung: Outlook-Add-in und Teams-App übersichtlicher

- **Anleitungen eingeklappt.** Im Abschnitt *Outlook Add-in* der Einrichtung
  standen alle Bereitstellungsschritte ausgeklappt untereinander. Sie liegen
  jetzt in einklappbaren Bereichen: *Deployment im M365 Admin Center* für das
  Add-in, und für die Teams-App *Deployment im M365 Admin Center* (Hochladen,
  Zuweisen) sowie *Deployment im Teams Admin Center* (nur nötig, wenn danach die
  alte Fassung bleibt).
- **Teams-App mit eigenem Schalter oben.** Der Haken heißt jetzt *Teams-App
  bereitstellen* und steht am Anfang des Abschnitts, wie *Outlook Add-in
  bereitstellen* beim Add-in. Erst darunter folgen Erklärung, App-Paket,
  Katalogstand und Anleitung. Ohne Haken bleibt der Abschnitt eingeklappt.
  Bisher stand der Haken (*Teams-App ist bereitgestellt*) mitten im Text.
  Die Einstellung selbst ist dieselbe: Mit Haken vergleicht das Gateway die
  Fassung im Teams-Katalog mit dem Paket.

**Zu tun:** nichts.

## v1.10.24 — 2026-10-22 — Direktversand: die DNS-Prüfung zeigt die DMARC-Richtlinie

- **Neu: DMARC in der DNS-Prüfung.** *DNS prüfen* in der Karte *Direktversand*
  zeigt jetzt auch die DMARC-Richtlinie der Absenderdomäne (`_dmarc.<domäne>`):
  die geltende Politik (`p=none`, `quarantine` oder `reject`) oder, dass es
  keine gibt. Hat eine Subdomäne keinen eigenen Eintrag, gilt wie beim
  Empfänger der Eintrag der übergeordneten Domäne, für Subdomänen mit `sp=`.
- **Vorschlag zum Einstieg**, wenn keine gültige Richtlinie gilt:
  `v=DMARC1; p=none; rua=mailto:dmarc@<domäne>` samt Name des TXT-Eintrags, beides
  zum Kopieren. Die Adresse hinter `mailto:` ist ein Platzhalter. Ersetze sie
  durch ein Postfach, das dir gehört, denn dorthin schicken Empfänger ihre
  Berichte. `p=none` beobachtet nur; nach Auswertung der Berichte hebst du auf
  `quarantine` oder `reject` an.
- Die Prüfung sagt dazu, ob eine Richtlinie überhaupt greifen würde: DMARC wirkt
  erst, wenn SPF oder DKIM für die Absenderdomäne besteht.
- Mehrere `v=DMARC1`-Einträge meldet die Prüfung als Fehler, denn Empfänger
  wenden dann keinen davon an. Einen Vorschlag gibt es in diesem Fall nicht,
  die Einträge sind zusammenzuführen. Ein Eintrag ohne gültiges `p=` gilt als
  nicht lesbar.

**Zu tun:** nichts. Ob du die DMARC-Richtlinie setzt, entscheidest du selbst. Der
Vorschlag erscheint unter *Relay → Direktversand → DNS prüfen*.

## v1.10.23 — 2026-10-22 — Direktversand: SPF wird ausgewertet wie beim Empfänger

- **SPF-Prüfung mit vollständiger Auswertung.** *DNS prüfen* in der Karte
  *Direktversand* las bisher nur die `ip4:`-Angaben, die direkt im Eintrag der
  Domäne stehen. Verwies der Eintrag per `include:` weiter — bei jedem Tenant
  mindestens auf `spf.protection.outlook.com` —, lautete das Urteil „nicht
  entscheidbar“. Jetzt wertet das Gateway den Eintrag so aus, wie es ein
  empfangender Server tut, mit allen `include:`, `a`, `mx` und `redirect=`
  (Bibliothek pyspf, RFC 7208). Die Anzeige nennt das Ergebnis, das ein
  Empfänger für die Ausgangsadresse sähe: `pass`, `softfail`, `fail`, `neutral`,
  `none`, `permerror` oder `temperror`, jeweils mit Erklärung.
- Der Vorschlag für den SPF-Eintrag erscheint, sobald das Ergebnis nicht `pass`
  ist. Ist die Adresse über einen Verweis schon erlaubt, erscheint keiner.
- Neue Abhängigkeit: `pyspf` 2.0.14. Sie fragt DNS über das bereits vorhandene
  dnspython ab.

**Zu tun:** nichts — das Update bringt die Bibliothek mit.

## v1.10.22 — 2026-10-22 — Direktversand: die DNS-Prüfung zeigt den nötigen SPF-Eintrag

- **Neu: Vorschlag für den SPF-Eintrag.** *DNS prüfen* in der Karte
  *Direktversand* nannte bisher nur den vorhandenen Eintrag und ob die
  Ausgangsadresse darin fehlt — nicht, was einzutragen ist. Jetzt steht darunter
  der vollständige Eintrag zum Kopieren. Er erweitert den bestehenden:
  `ip4:<Ausgangsadresse>` kommt unmittelbar vor das abschließende `all` (oder
  vor `redirect=`), alles andere bleibt, auch der Qualifier (`~all`/`-all`).
  Gibt es noch keinen SPF-Eintrag, enthält der Vorschlag Exchange Online
  (`include:spf.protection.outlook.com`), weil der Tenant weiterhin auch darüber
  verschickt. Ist die Adresse schon ausdrücklich erlaubt, erscheint nichts.
- **Neu: Warnung bei mehreren SPF-Einträgen.** Zwei `v=spf1`-Einträge auf
  derselben Domäne sind ein Fehler (RFC 7208, „permerror“): Empfänger werten dann
  keinen davon. Die Prüfung meldet das und schlägt nichts vor, bis es nur noch
  einen gibt.
- **Korrektur der SPF-Bewertung:** Ein `all` ohne Qualifier wurde als
  `a`-Mechanismus gelesen, die Bewertung lautete dann „nicht entscheidbar“ statt
  „fehlt“. Die Bewertung zerlegt den Eintrag jetzt in seine Mechanismen.

**Zu tun:** nichts. Für den Direktversand: *Relay → Direktversand → DNS prüfen*
und den angezeigten SPF-Eintrag anstelle des bisherigen setzen.

## v1.10.21 — 2026-10-22 — Direktversand: interne Post geht ohne Postfachliste nicht ins Internet

- **Korrektur: „Externe Empfänger → Ziel“ prüfte die falsche Ausfallsicherung.**
  Ob ein Empfänger extern ist, entscheidet das Gateway anhand der Domänen des
  Tenants. Ohne Postfachliste (etwa solange die Graph-Anmeldung fehlt) sollte
  niemand als extern gelten. Geprüft wurde aber, ob die Domänenmenge leer ist —
  und die enthält nach jeder Einrichtung die Startdomäne `…onmicrosoft.com`.
  Aliasdomänen wie `contoso.net` fehlen ihr ohne Postfachliste. Post an Kollegen
  unter der Aliasdomäne hätte so als extern gegolten und wäre per Direktversand
  ins Internet gegangen, statt über Exchange Online. Maßgeblich ist jetzt die
  Postfachliste: Ist sie leer, geht alles an Exchange Online.
- **Sendeidentitäten (Port 587):** dieselbe Prüfung. Ohne Postfachliste bekam
  ein Absender unter der Aliasdomäne `550` (endgültig abgelehnt) statt `451`
  (später erneut versuchen). Jetzt `451`, wie beim Port-25-Relay.

**Zu tun:** nichts — die Korrektur wirkt mit dem Update.

## v1.10.20 — 2026-10-22 — Direktversand: externe Post über den eigenen Postfix, mit DKIM

- **Neu: Direktversand** (Relay-Seite, Karte *Direktversand*; sichtbar, wenn das
  Domänen-Routing unter *Einstellungen → Erweitert* an ist). Das Gateway kann
  Post an externe Empfänger selbst zustellen, statt sie an Exchange Online
  zurückzugeben. Dafür gibt es einen eigenen Postfix-Container (`mta`). Er
  stellt per **MX** zu oder über einen **Smarthost** und übernimmt
  MX-Ausweichen, Warteschlange und Wiederholung über bis zu fünf Tage sowie
  Unzustellbarkeitsberichte.
  - Wofür: Tenants, die Exchange Online nicht ins Internet zustellen lässt
    (etwa Test-Tenants mit `550 5.7.708`), und Massenversand ohne Microsofts
    Sendegrenzen.
  - Welche Post diesen Weg nimmt, legen Routen auf das neue eingebaute Ziel
    `direkt` fest: die neue Route **„Externe Empfänger → Ziel“** (alle
    Empfänger außerhalb der eigenen Domänen), eine Domänen-Route oder eine
    Tenant-Route. Interne Empfänger bleiben bei Exchange Online. Externe Post
    auf diesem Weg kehrt nie zu Exchange Online zurück, eine Schleife über den
    Connector ist für sie ausgeschlossen.
  - Sind die eigenen Domänen noch unbekannt (keine Postfachliste), gilt kein
    Empfänger als extern.
  - Wie das übrige Domänen-Routing wirkt der Direktversand nur im Rückweg-Modus
    „SMTP Port 25“.
- **DKIM-Signatur im Gateway.** Unter *DKIM-Schlüssel* erzeugst du je
  Absenderdomäne einen Schlüssel (RSA 2048, abgelegt mit Rechten 600) und
  bekommst den DNS-Eintrag zum Kopieren. Signiert wird mit der Domäne des
  `From:`-Kopfs, auf die DMARC die Signatur ausrichtet. Postfix wandelt den
  Rumpf danach nicht mehr um, sonst bräche die Signatur. Ohne Schlüssel geht
  die Mail unsigniert hinaus, mit Warnung im Protokoll. Einen bestehenden
  Schlüssel ersetzt das Gateway nicht stillschweigend: Ein Wechsel würde sofort
  mit einem Schlüssel signieren, der noch nicht im DNS steht.
- **„Prüfen“ zeigt je Domäne**, was ein Empfänger sieht: ob der DKIM-Eintrag
  zum Schlüssel passt, ob der SPF-Eintrag die Ausgangsadresse ausdrücklich
  erlaubt, und ob der PTR der Ausgangsadresse auf einen Namen zeigt, der
  zurückzeigt und zum HELO-Namen passt. Löst der SPF-Eintrag die Adresse erst
  über `include`, `a` oder `mx` auf, steht dort „nicht entscheidbar“ statt einer
  halben Auswertung.
- **Exchange-interne Kopfzeilen** (`X-MS-Exchange-Organization-*`) entfernt das
  Gateway vor dem Direktversand. Auf dem eigenen Weg ins Internet tut Exchange
  Online das selbst.
- **Port 25:** Per MX lässt sich der Direktversand nur einschalten, wenn ein
  Test der ausgehenden Verbindung bestanden ist. Der Knopf *Port 25 prüfen*
  verbindet sich mit dem MX großer Anbieter und wartet auf deren Begrüßung,
  ohne eine Mail zu senden. In Azure ist der Port gesperrt, dort bleibt die
  Betriebsart Smarthost. Zum Smarthost verbindet Postfix immer verschlüsselt,
  per MX dort, wo die Gegenstelle es anbietet.
- Die Karte zeigt den Zustand des Containers: Zustellungen, zurückgestellte
  Versuche und Abweisungen seit Mitternacht (UTC), die Warteschlange und die
  letzten Zustellprobleme.
- Der Postfix-Container lauscht nur im internen Docker-Netz, ohne Port nach
  außen. Solange der Direktversand aus ist, lässt er nichts hinaus.

**Zu tun:** nichts, solange du den Direktversand nicht nutzt. Der Container
kommt mit dem Update und bleibt untätig. Willst du ihn nutzen:
1. *Einstellungen → Erweitert*: Domänen-Routing einschalten.
2. *Relay → Direktversand*: *Port 25 prüfen*, dann Betriebsart wählen und
   einschalten.
3. Je Absenderdomäne einen DKIM-Schlüssel erzeugen und den Eintrag ins DNS
   setzen. Die Ausgangsadresse kommt in den SPF-Eintrag der Domäne.
4. Bei *Domänen-Routing* die Route *Externe Empfänger* auf `direkt` stellen.

## v1.10.19 — 2026-10-22 — Schleifenbremse für die Tenant-Weiterleitung

- **Die Tenant-Weiterleitung aus v1.10.18 hat jetzt eine eigene Schleifenbremse.**
  Das Gateway reicht die Post eines fremden Tenants unverändert weiter und setzt
  dabei bewusst keinen eigenen Kopf. Schickt die Gegenseite eine Kopie wieder
  auf den Connector, etwa weil ihr Gateway den Loop-Kopf nicht setzt oder ihre
  Transportregel keine Ausnahme dafür hat, entsteht ein Kreis. Bisher beendete
  ihn erst der Hop-Zähler von Exchange Online nach rund zehn Runden. Jetzt geht
  dieselbe Nachricht (gleiche Message-ID, gleiche Empfänger) innerhalb von
  30 Minuten höchstens zweimal weiter. Die nächste Kopie weist das Gateway mit
  `554 5.4.14` ab, und der Absender erhält einen Unzustellbarkeitsbericht.
- Teilt Exchange eine Mail auf mehrere Transaktionen mit verschiedenen
  Empfängern auf (gleiche Message-ID), gilt das nicht als Schleife. Ein
  gescheiterter Weiterleitungsversuch (451) zählt nicht mit.
- Im Mailprotokoll steht eine gestoppte Kopie als „Schleife“, rot markiert.

**Zu tun:** nichts.

## v1.10.18 — 2026-10-21 — Post eines fremden Tenants an ein zweites Gateway weiterreichen

- **Neu: Fremder Tenant → Ziel** (Relay-Seite, Karte *Domänen-Routing*). Teilen
  sich zwei Gateways eine öffentliche Adresse, kommt Exchange Online für beide
  über denselben Port 25 an; einen anderen Port kann ein Outbound-Connector
  nicht wählen. Bisher wies das erste Gateway die Post des zweiten Tenants an
  der Tenant-Prüfung ab (554). Jetzt lässt sich ein Tenant samt Ziel
  eintragen, und seine Post geht **vor jeder Verarbeitung unverändert** an das
  Ziel: keine Signatur, kein Eingriff in DKIM, kein Umweg über den eigenen
  Rückweg.
- **Erkennung über die Tenant-Kennung, nicht über die Absenderdomäne.** Maßgeblich
  ist `X-MS-Exchange-CrossTenant-Id`, die Exchange Online selbst in den Kopf
  schreibt; eine Absenderdomäne kann jeder setzen. Post von Relay-Geräten und
  angemeldeten Einlieferungen (587) wird nie weitergereicht, weil dort der Kopf
  vom Gerät stammt. Der eigene Tenant lässt sich nicht eintragen.
- **Ohne Eintrag bleibt alles wie bisher:** Post fremder Tenants wird
  abgewiesen. Zeigt eine Route auf ein gelöschtes Ziel, wird ebenfalls
  abgewiesen und nicht über den eigenen Smarthost zugestellt. Wer ein Ziel
  löscht, entfernt auch die Tenant-Routen darauf.
- **Ist das Ziel nicht erreichbar,** antwortet das Gateway vorläufig (451), und
  Exchange Online stellt später erneut zu. Eine eigene Warteschlange gibt es
  dafür bewusst nicht. Jede Weiterleitung erscheint im Mailprotokoll als
  „Weitergeleitet“ und in der Routing-Statistik der Relay-Seite.
- Die Weiterleitung wirkt in jedem Rückweg-Modus. Die Routen nach
  Empfängerdomäne wirken weiterhin nur im Modus „SMTP Port 25“.

**Zu tun:** nichts. Ohne eingetragene Tenant-Route ändert sich nichts.

## v1.10.17 — 2026-10-21 — Hinweiszeilen in Tabellen einheitlich

- **Hinweiszeilen in Tabellen** sehen jetzt überall gleich aus, gedämpft oder
  bei Fehlern rot. Gemeint sind Zeilen wie „Noch keine Kampagne“, „Wird
  geladen …“ oder „Liste nicht abrufbar“. Bisher gab es vier Stile, und auf
  der Abwesenheitsseite erschien ein Ladefehler grau wie ein normaler Hinweis.
  Betroffen sind die Relay-Seite, Kampagnen, Abwesenheit, Gruppen und
  Gruppen-Regeln bei den Postfächern sowie das Mailprotokoll der Übersicht.

**Zu tun:** nichts.

## v1.10.16 — 2026-10-21 — Werte von außen maskiert; einheitliche Fehlerbehandlung beim Laden

- **Sicherheit: ungemaskierte Werte in der Oberfläche.** Mehrere Anzeigen
  setzten Werte als HTML ein, ohne sie zu maskieren. Ein präparierter Wert
  konnte so Skript im angemeldeten Browser ausführen. Betroffen waren:
  - **Warteschlange** (*Erweitert → Wartung*): Absender, Empfänger und Betreff
    zurückgehaltener Mails. Die Werte stammen aus der Mail selbst, also von
    außen. Die Vorschau der Mail selbst lief schon vorher abgeschottet.
  - **Zertifikatsdetails** (*S/MIME*): Inhaber und Aussteller. Bei
    Empfängerzertifikaten, die das Gateway aus eingehender Post übernimmt,
    kommen auch diese Werte von außen.
  - **Vorlagen-Editor**: Block-IDs aus der gespeicherten Vorlage. Die Vorlage
    schreibt auch die Rolle „Signatur-Editor“, die weniger Rechte hat als ein
    Admin, der die Vorlage öffnet.
  - **Knöpfe in Listen** (Gruppen, Admin-Konten, Empfänger der
    Benachrichtigungen, Relay-Identitäten, Wächter u. a.): Diese Werte waren
    für HTML maskiert, aber nicht für den Skriptaufruf des Knopfes. Ein
    Gruppenname mit Apostroph („O'Brien“) brach den Entfernen-Knopf.
  - Weitere Anzeigen mit Werten vom Hub, von Entra oder aus eigenen Eingaben,
    darunter DNS-Einträge, Domänen, Fehlermeldungen des Hubs und Update-Fehler.
- **Fehler beim Laden werden angezeigt statt verschluckt.** Antwortete der
  Server ohne JSON, blieb die Anzeige bisher leer oder zeigte einen falschen
  Zustand. Das passiert etwa bei der
  Fehlerseite des Proxys während eines Neustarts oder bei einer abgelaufenen
  Anmeldung. Beispiele:
  - „Kein separates Zertifikat“ in der SMTP-Zertifikatsanzeige;
  - „Keine Benutzer konfiguriert“ bei ACME;
  - eine leere Vorschau statt einer Fehlermeldung.

  Jetzt erscheint die Fehlermeldung des Servers am Ort. Ein ausgefallener Abruf wird von einer
  fachlichen Absage unterschieden. Dadurch zeigen der Kontostand, die
  Zertifikatsberechtigung, das Update-Polling und die Hub-Anbindung bei einem
  Netzausfall „nicht abrufbar“ oder warten auf den nächsten Takt. Bisher
  stand dort etwa „keine Anbindung“, oder ein Versuch wurde abgebrochen.
- Auf der **Relay-Seite** überschreibt ein Fehler beim Laden von Domänen,
  Statistik oder Protokoll nicht mehr die Geräteliste.

**Zu tun:** Aktualisiere das Gateway (siehe Sicherheit oben). Schlüssel oder
Zertifikate musst du nicht neu ausstellen.

## v1.10.15 — 2026-10-21 — Aktionen im Mailprotokoll aus einer Tabelle

- **Mailprotokoll auf der Übersicht und auf der Relay-Seite**: Name und Farbe
  einer Aktion („Signiert“, „S/MIME enc.“, „Abgewiesen“ …) kommen jetzt aus
  einer gemeinsamen Tabelle. Bisher hielt jede Seite ihre eigene Tabelle mit
  Farbwerten. Zwei dieser Farben (S/MIME verschlüsselt und entschlüsselt)
  hatten keine Entsprechung im Dunkelmodus. Die Farben stehen jetzt im
  Stylesheet, in sieben Gruppen für hell und dunkel. Verschlüsselt und
  entschlüsselt erscheinen in Blautönen statt in Türkis.

**Zu tun:** nichts.

## v1.10.14 — 2026-10-21 — Zustandsfarben im Dunkelmodus; ein Schreibweg für Einstellungen

- **Zustandsfarben im Dunkelmodus.** Mehrere Anzeigen behielten im
  Dunkelmodus ihre hellen Farben. Jetzt färbt das Stylesheet sie in beiden
  Modi. Sichtbar wird das an:
  - **Azure-Zugriff** (*Einrichtung → Key Vault*, *Erweitert → Wächter*): Der
    Kasten wechselt bei Verbindung auf Blau. Im Dunkelmodus blieb er bisher in
    beiden Zuständen gelb.
  - **Wartungsmodus und Wächter**: Die Anzeige „Aktiv/Deaktiviert“ war im
    Dunkelmodus immer grau, auch im aktiven Zustand.
  - **Fair-Use-Zähler**, **Online-Punkt** und die **Auswahl des Rückwegs**
    in der Einrichtung.
  - **Reiter** im Vorlagen-Editor (*Baukasten/Quelltext*) und im
    Graph-Pool-Fenster der Übersicht nutzen jetzt die gemeinsamen
    Umschaltknöpfe wie die übrigen Seiten. Sie sehen deshalb anders aus als
    bisher.
  - **Ergebnismeldungen**, unter anderem:
    - Quell-IP-Liste aktualisieren;
    - Zertifikatsanbieter ein- und ausblenden;
    - Add-in-Manifest prüfen;
    - Schlüssel gesammelt in den Key Vault migrieren.

    Sie erscheinen jetzt wie alle anderen Meldungen neben dem Knopf.
- **Lexware-Korrektur und Quell-IP-Prüfung** speichern beim Umschalten über
  denselben Weg wie alle anderen Schalter und melden „✓ gespeichert“.
- **Ein Schreibweg für Einstellungen.** `POST /api/settings/partial` ist
  entfallen. Die Oberfläche rief ihn nur noch von den zwei eben genannten
  Schaltern auf, und er prüfte genauso wie `POST /settings`. Rufst du ihn per
  Skript auf, nimm `POST /settings` mit denselben Schlüsseln.
- Jeder Zustand, den ein Skript setzt, hat eine Farbe für den hellen und den
  dunklen Modus.

**Zu tun:** nichts. Rufst du `POST /api/settings/partial` selbst auf (Skript,
Automatisierung), stelle auf `POST /settings` um.

## v1.10.13 — 2026-10-21 — Knöpfe zeigen, dass sie arbeiten

- **Drehender Pfeil an jedem Knopf mit Aktion.** Bisher hatte ihn nur
  *Jetzt aktualisieren*. Jetzt zeigt jeder Knopf der Verwaltungsoberfläche, der etwas
  anstößt, während der Arbeit ⟳ und ist so lange gesperrt. Wo neben dem Knopf eine
  Fortschrittsanzeige steht, dreht der Pfeil dort, und die Anzeige nennt den
  laufenden Teilschritt. Das gilt etwa für:
  - Backup erstellen, lesen und wiederherstellen;
  - Support-Bundle;
  - Selbsttest;
  - Postfächer laden;
  - Container-Neustart;
  - Watchdog-Bereitstellung.

  Diese Anzeigen sehen jetzt überall gleich aus, im hellen wie im dunklen
  Modus. Bei längeren Teilschritten ohne Abschlussbericht ist das die einzige
  Rückmeldung, was gerade läuft.
- **Knöpfe bleiben nach einem Fehler nicht mehr gesperrt.** Viele Aktionen
  sperrten ihren Knopf von Hand und gaben ihn bei einem Netzwerkfehler nicht
  wieder frei. Er blieb dann bis zum Neuladen der Seite tot. Jetzt wird er immer
  freigegeben. Ausgenommen sind Neustart, Update und Aktionen, nach denen die
  Seite ohnehin neu lädt: Dort bleibt der Knopf gesperrt und der Pfeil dreht,
  bis die Seite neu geladen ist.
- **Fehlermeldungen nennen die Begründung des Servers** statt „Unbekannt“.
- **Portal-Nachricht widerrufen** meldete „Widerrufen“, sobald der Server
  antwortete, auch wenn er den Widerruf ablehnte. Jetzt zählt seine Antwort.
- **Texte vom Server werden maskiert.** An einigen Stellen wurden sie
  ungeprüft als HTML eingesetzt, unter anderem:
  - Organisationsname beim Graph-Test;
  - Dateiname beim Download;
  - Warnungen bei der Wiederherstellung;
  - Namen und Details im Selbsttest;
  - Ticketnummer beim Support-Upload;
  - Zertifikatsangaben;
  - Pool-App-Name.

  Die Texte stammen vom eigenen Gateway bzw. aus Eingaben der Administration.

**Zu tun:** nichts.

---

## v1.10.11 — 2026-10-21 — Fehlertexte maskiert; Meldungen und Zustimmungs-Dialoge vereinheitlicht

- **Meldungskästen bleiben stehen.** Auf *Update & Backup*, *Einstellungen*
  und *S/MIME-Einstellungen* verschwanden Meldungen nach 6 Sekunden, auf den
  übrigen Seiten nicht. Eine Fehlermeldung, die verschwindet, während du
  wegsiehst, sagt nicht mehr, ob das Speichern gewirkt hat. Jetzt bleibt jede
  Meldung stehen, bis die nächste Aktion sie ersetzt.
- **Meldungen im Dunkelmodus:** Folgende Meldungen setzten ihre Farbe selbst
  und blieben im Dunkelmodus dunkelrot bzw. dunkelgrün auf dunklem Grund:
  - Zustimmung zur Auftragsverarbeitung (*Erweitert*);
  - DigiCert-Einstellungen;
  - Zustimmung beim Hub-Verbinden und bei der Rechnungsstellung.

  Jetzt nutzen sie die gemeinsamen Farben, die beide Modi abdecken.
- **Zustimmung zu Rechtstexten: ein Dialog statt drei.** Folgende Aktionen
  fragen vorher die Zustimmung zu den jeweiligen Bedingungen ab:
  - Hub verbinden: Nutzungs- und Lizenzbedingungen;
  - Rechnungskauf: Zahlungsbedingungen;
  - Diagnosepaket senden: Auftragsverarbeitung.

  Bisher hatte jede Aktion einen eigenen, gleich gebauten Dialog. Jetzt teilen
  sie sich einen. Zwei sichtbare Folgen:
  - Die Haken sind beim erneuten Öffnen immer leer. Bisher galt das nur für die
    Auftragsverarbeitung.
  - Ist der Zustimmungsstand nicht abrufbar, läuft die Aktion an den Server
    weiter, und der Server prüft selbst. Das war schon bisher so, jetzt gilt
    es überall gleich.
- **Fehlertexte vom Server werden maskiert angezeigt.** Meldungskästen der
  Weboberfläche setzten Fehlertexte vom Server bisher als HTML ein, an 35
  Stellen auf neun Seiten der Verwaltung. Dazu kamen die Ausgabe von
  Exchange-PowerShell beim Einrichten von Connector und Transportregel, ein
  Hinweis zum Zertifikatsbezug, die Upload-Adresse bei der S/MIME-Erneuerung
  und Fehleranzeigen auf Dashboard, Einstellungen, Einrichtung und im
  Verfassen-Add-in. Letztere zeigen Browser-Fehlermeldungen, und die können
  bei einer unlesbaren Antwort deren Anfang enthalten. Solche Texte können Namen aus Exchange oder Eingaben
  enthalten. Eine spitze Klammer darin wurde dann als HTML ausgewertet statt
  als Text angezeigt. Betroffen waren nur Seiten, die eine Anmeldung als Admin
  erfordern. Jetzt werden diese Texte überall maskiert.
- **Postfächer → Add-in-Vorlagen:** In der Richtlinie bricht die
  Beschriftung jetzt wie in den Postfachzeilen nicht mehr um.

**Zu tun:** aktualisieren. Wegen der Maskierung der Fehlertexte ist das
Update empfohlen. Weitere Schritte sind nicht nötig.

---

## v1.10.9 — 2026-10-21 — Zwei Anzeigefehler behoben

**Behoben**
- **Einrichtung → Abnahme und SSO-Prüfung:** Scheiterte der Abruf, zeigte die
  Abnahme „undefined offen, undefined ungeklärt“ statt einer Fehlermeldung.
  Die Prüfung auf einen gescheiterten Abruf griff nie. Jetzt steht dort
  „Prüfung nicht möglich“ mit dem Grund.
- **Relay → Sende-Identitäten:** Scheiterte das Speichern von *Extern* oder
  *Aktiv*, sprang der Haken zurück, aber die Fehlermeldung blieb unsichtbar.
  Sie wurde in das Kästchen selbst geschrieben. Jetzt steht sie unter der
  Tabelle.
- **Hub verbinden:** prüft vor dem Verbinden, ob die Firma angegeben ist.

**Zu tun:** nichts.

---

## v1.10.7 — 2026-10-21 — Neue Fenster verhalten sich überall gleich

Anmeldung in der Einrichtung, Azure-Zugriff, Rechte für den Bypass-Wächter,
Fehlende Berechtigungen erteilen, Bezahlen und die Druckansicht der
Rechtstexte öffnen ihr Fenster jetzt im Klick selbst, laden die Adresse
danach und holen das Fenster nach vorn. Blockiert der Browser das Fenster,
erscheint überall dieselbe Meldung. Bisher versuchten einige Stellen dann ein
zweites Mal, das Fenster zu öffnen, und auch dieser Versuch scheiterte stumm.

**Zu tun:** nichts.

---

## v1.10.6 — 2026-10-20 — „Fehlende Berechtigungen erteilen“ öffnet das Anmeldefenster wieder

Der Knopf öffnete das Anmeldefenster erst, nachdem das Gateway die
Anmeldeadresse geliefert hatte. Zu diesem Zeitpunkt gilt der Klick für den
Browser nicht mehr als Klick des Nutzers. Der Browser blockierte das Fenster
deshalb als unerwünschtes Popup, je nach Einstellung ohne sichtbaren Hinweis,
und der Knopf schien nichts zu tun. Alle anderen Anmeldefenster der Oberfläche
öffnen zuerst ein leeres Fenster und laden die Adresse danach. Jetzt tut das
auch dieser Knopf. Er holt das Fenster außerdem nach vorn: Ein noch offenes
Fenster aus einem früheren Versuch wurde bisher im Hintergrund wiederverwendet.
Blockiert der Browser das Fenster trotzdem, steht das jetzt am Knopf.

**Zu tun:** nichts.

---

## v1.10.5 — 2026-10-20 — Berechtigungen: „Erneut prüfen“ sieht neue Rollen, abgelaufene Anmeldung wird gemeldet

**„Erneut prüfen“ zeigte stets den alten Stand.** Die Prüfung liest die
erteilten Rollen aus dem Anwendungstoken des Gateways. Dieses Token kam aus
dem Cache der Microsoft-Anmeldebibliothek (MSAL) und bleibt dort bis zu etwa
90 Minuten gültig. MSAL erlaubt für diese Tokenart kein erzwungenes Erneuern.
Eine Rolle, die nach dem Ausstellen erteilt wurde, stand also bis zum Ablauf
nicht im Token. Die Prüfung holt jetzt bei jedem Aufruf ein frisches Token mit
eigenem, leerem Cache, für Graph wie für Exchange. Dasselbe gilt für den
Punkt *Exchange erreichbar* der Abnahme. Sieht die Prüfung andere Rollen als
das Token im Betrieb, wird dessen Cache verworfen. So nutzt auch der Betrieb
die neue Rolle sofort, etwa der Abgleich mit dem Teams-Katalog
(`AppCatalog.Read.All`), statt bis zum Ablauf weiter 403 zu bekommen.

Außerdem meldet sich der Knopf jetzt am Ort. Während der Prüfung ist er
gesperrt und zeigt „Wird geprüft…“, danach „Geprüft um …“. Bisher wurde
dieselbe Tabelle neu gezeichnet, und der Klick sah aus, als passierte nichts.
Nach einer Erteilung blieb die Meldung „✓ Erteilt“ bisher nicht stehen, weil
die folgende Prüfung sie sofort löschte. Jetzt bleibt sie stehen.

**Abgelaufene Admin-Anmeldung.** Zwischen dem Klick auf *Fehlende
Berechtigungen erteilen* und der Rückkehr von Microsoft durften höchstens 10
Minuten liegen. Wer die angefragten Rechte erst prüfte oder die MFA später
bestätigte, kam ohne gültige Sitzung zurück. Das Fenster zeigte dann die
Anmeldeseite des Gateways, es wurde nichts erteilt, und das Hauptfenster
erfuhr davon nichts. Jetzt gilt die Sitzung 30 Minuten. Ist sie doch
abgelaufen, sagt das Fenster das, und der Berechtigungsblock meldet:
„Anmeldung abgelaufen, nichts erteilt“. Dasselbe Fenster erscheint bei allen
Anmeldungen, die in einem eigenen Fenster laufen. Die normale Anmeldung als
ganze Seite führt wie bisher zur Anmeldeseite.

**Zu tun:** nichts. Hat eine frühere Erteilung keine Wirkung gezeigt, klicke
erneut auf *Fehlende Berechtigungen erteilen*.

---

## v1.10.4 — 2026-10-20 — „Fehlende Berechtigungen erteilen“ verlangt nur noch, was es braucht

Der Knopf **Fehlende Berechtigungen erteilen** (Einrichtung, Abwesenheit,
Teams-App) trägt fehlende Anwendungsberechtigungen der bestehenden
Gateway-App nach. Dafür meldest du dich als Administrator an. Bisher
verlangte diese Anmeldung dieselben delegierten Rechte wie der volle
Einrichtungsassistent:

- `Application.ReadWrite.All`
- `AppRoleAssignment.ReadWrite.All`
- `Directory.ReadWrite.All`
- `RoleManagement.ReadWrite.Directory`
- `offline_access`

Zum Nachtragen braucht es nur die ersten beiden. Das Gateway trägt die Rolle
in die App-Registrierung ein und weist sie zu. `Directory.ReadWrite.All` und
`RoleManagement.ReadWrite.Directory` braucht nur der volle
Einrichtungslauf, der die App anlegt und die Exchange-Rolle vergibt. Jetzt
fragt die Anmeldung nur noch die beiden benötigten Rechte an, ohne
`offline_access`. Der Token wird einmal benutzt und nicht gespeichert.

Außerdem verlangte der Tausch des Anmeldecodes gegen den Token bisher immer
die volle Liste, unabhängig davon, was beim Anmelden angefragt war. Jetzt
gilt beim Tausch dieselbe Liste wie beim Anmelden.

**Zu tun:** nichts.

---

## v1.10.2 — 2026-10-20 — Teams-App: Fassung im Teams-Katalog prüfen

Unter *Einrichtung → Outlook-Add-in*, im Abschnitt zur Teams-App, gibt es
den neuen Schalter **Teams-App ist bereitgestellt**. Ist er an, liest das
Gateway die veröffentlichte Fassung der App im Teams-Katalog deines Tenants
und vergleicht sie mit dem Paket, das es ausliefert:

- **aktuell:** Der Katalog hat mindestens die Fassung des Pakets.
- **älter:** Die Seite nennt beide Fassungen und den Weg zum Aktualisieren.
- **nicht im Katalog:** Das Paket wurde noch nicht hochgeladen.

Bisher ließ sich das nicht prüfen. Das Admin Center zeigt unter
*Integrierte Apps* keine Versionsnummer, nur *Last modified*.

Für das Lesen braucht die Gateway-App `AppCatalog.Read.All`. Die Berechtigung
liest nur und wird nur beantragt, solange der Schalter an ist. Fehlt sie,
sagt die Seite das und bietet das Erteilen direkt an.

Der Vergleich rechnet mit Zahlen: 1.10.0 ist neuer als 1.9.156. Eine
eingereichte, aber noch nicht veröffentlichte Fassung zählt nicht.

**Zu tun:** Hast du die Teams-App bereitgestellt, setze den Haken bei
*Teams-App ist bereitgestellt*. Darunter erscheint die Berechtigungsprüfung.
Klicke *Fehlende Berechtigungen erteilen* und melde dich als Administrator
an. Ohne Teams-App ist nichts zu tun.

---

## v1.10.1 — 2026-10-20 — Abwesenheit: Kalender gar nicht lesen (Hauptschalter)

Unter *Abwesenheit → Einstellungen* gibt es den neuen Schalter **Kalender der
Postfächer lesen**. Er ist an, wie bisher.

Bisher war *Abwesenheit automatisch aus dem Kalender aktivieren* nur eine
Vorgabe. Drei Wege lasen den Kalender auch, wenn er aus war:

- Postfächer mit eigenem *Kalender-Automatik: an*.
- Die Ankündigung kommender Abwesenheiten, sobald eine Abwesenheitsvorlage
  `{{ oof.ankuendigung }}` enthält.
- Das Speichern im Self-Service. Es liest den Kalender sofort neu, damit die
  Vorschau stimmt.

Außerdem beantragte die Einrichtung `Calendars.Read` immer. Das ist
Lesezugriff auf alle Kalender des Tenants, ob die Funktion genutzt wird oder
nicht.

Ist der Hauptschalter aus:

- Das Gateway liest an keiner Stelle einen Kalender, auch nicht für
  Postfächer mit eigenem „an“.
- Die Ankündigung erscheint nicht. Self-Service und Abwesenheits-Dashboard
  bieten ihre Einstellungen nicht an.
- Schon zwischengespeicherte Termine verwirft der nächste Abgleich (alle 10
  Minuten).
- `Calendars.Read` wird weder beantragt noch erteilt. Die Berechtigungsprüfung
  meldet ihr Fehlen nicht als Lücke. Ist sie noch erteilt, steht dort
  „erteilt, nicht benötigt“.

Abwesenheiten, die die Automatik schon geplant hatte, bleiben in Exchange
stehen. Das Gateway nimmt sie nicht zurück.

**Zu tun:** nichts, solange der Kalender gelesen werden soll. Schaltest du
ihn aus und willst die Berechtigung loswerden, widerrufe sie in Entra. Das
Gateway entzieht keine Berechtigungen selbst. Weg: *Entra Admin Center →
Unternehmensanwendungen* → deine Gateway-App → *Berechtigungen* →
`Calendars.Read` → *Berechtigung widerrufen*.

---

## v1.10.0 — 2026-10-20 — Release: Self-Service, Abwesenheit, Add-ins; neues Symbol erreicht die Teams-App

Mit v1.10.0 beginnt eine neue Release-Reihe. Sie fasst die Entwicklung seit
v1.9.0 zusammen: zentrale und selbst verwaltete Abwesenheit, Self-Service
in Outlook und Teams, das Verfassen-Add-in mit Antwort-Erkennung auf allen
Plattformen, Postfach-Status, Banner-Kampagnen, Domänen-Routing und
Sende-Identitäten. Die Einzelheiten stehen in den Einträgen v1.9.1 bis
v1.9.185.

### Teams-App: das Symbol zählt zur Version

Die Versionsnummer der Manifeste steigt nur, wenn sich ihr Inhalt ändert.
Das Symbol gehörte bisher nicht dazu. Es steht nicht im Manifest, sondern
liegt als Datei im Teams-App-Paket bzw. hinter einer gleichbleibenden
Adresse. Nach dem neuen Zeichen in v1.9.180 trug das Teams-App-Paket deshalb
das neue Bild unter der alten Nummer. Ein ersetztes Teams-Paket braucht aber
eine höhere Version.

Jetzt geht eine Prüfsumme der ausgelieferten Symbole in die Version aller
drei Manifeste ein. Ein Symbolwechsel ergibt künftig überall eine neue
Version.

- **Teams-App:** Ein Stand von vor dieser Version trägt das alte Symbol und
  bekommt eine neue Nummer.
- **Outlook-Add-ins:** Ihr Name änderte sich in v1.9.180 zusammen mit dem
  Symbol. Hast du sie danach schon aktualisiert, behalten sie ihre Nummer,
  und es ist kein weiteres Update nötig.

Die Einrichtungsseite nennt neben *App-Paket herunterladen* die Fassung des
Pakets und den Tag, seit dem es sie gibt. Das Admin Center zeigt keine
Versionsnummer, nur *Last modified*. Ist das dort älter, ist das Paket neu.

**Zu tun:**

1. **Teams-App:** *Einrichtung → Outlook-Add-in → App-Paket herunterladen*.
   Lade die Datei unter *Einstellungen → Integrierte Apps* hoch, über die
   bestehende App (Aktualisieren bzw. neue Version hochladen). Zeigt das
   Teams Admin Center danach noch die alte Version: *Teams-Apps → Apps
   verwalten* → App öffnen → *Neue Version hochladen*.
2. **Outlook-Add-ins:** Meldet der Postfach-Status eine ältere Fassung, öffne
   das Add-in unter *Integrierte Apps* → **Aktualisieren**. Das betrifft
   jedes Add-in, das du seit v1.9.180 noch nicht aktualisiert hast. Danach
   dauert die Verteilung bis zu 72 Stunden.

---

## v1.9.0–1.9.185 — 2026-09-10 bis 2026-10-20 — Fassungen 1.9 zusammengefasst

Die Reihe 1.9 brachte die zentrale Abwesenheit, den Self-Service samt zweitem Outlook-Add-in, Sende-Identitäten über Port 587 und das Domänen-Routing, dazu eine Reihe von Korrekturen am Mailfluss und an den Zertifikaten.

- **Zentrale Abwesenheit:** Vorlagen der neuen Art *Abwesenheit* vereinheitlichen den Text der nativen Abwesenheit, ohne Status oder Zeitraum anzufassen. Dazu kommen die Kalender-Automatik (aus „Abwesend“-Terminen), die Ankündigung weiterer Abwesenheiten (`{{ oof.ankuendigung }}`) und die Seite *Abwesenheit* mit Übersicht, Filter und zentralem Setzen je Postfach. Eingeschaltet wird das über *Zentrale Abwesenheiten verwalten* im Einrichtungsassistenten. Zeiträume stehen korrekt in lokaler Zeit. Abwesenheitsnotizen nach außen werden wieder zugestellt, weil die Routing-Regeln automatische Antworten jetzt ausnehmen. Für eingehende S/MIME-Post von außen antwortet das Gateway selbst.
- **Self-Service:** Unter */self*, im Lese-Knopf des Add-ins und als App in der linken Leiste von Outlook und Teams stellen Nutzer ihre Abwesenheit, Signatur und Antwort-Signatur selbst ein, jeweils mit Vorschau. Die Vorlagenwahl ist standardmäßig gesperrt und lässt sich je Gruppe oder Postfach freischalten. Im Tab meldet man sich still über das Konto von Teams bzw. Outlook an (NAA).
- **Verfassen-Add-in „Signatur automatisch einfügen“:** Ein zweites Add-in mit Start-Ereignis fügt die Signatur schon beim Schreiben ein, in neuen Mails wie in Antworten und Weiterleitungen und auch in Outlook für iOS und Android. Bei Antworten gilt die Antwort-Signatur nur, wenn deine Signatur in der beantworteten Mail zu lesen ist. Beim Versand hat das Gateway das letzte Wort (*Einstellungen → Signatur → Erweitert*). Beide Add-ins haben neue Namen und ein gemeinsames Symbol.
- **Vorlagen:** Jede Vorlage hat genau eine Art. Signatur, Antwort-Signatur und Abwesenheit sind eine Wahl je Postfach mit „Standard (…)“. Banner und Disclaimer bleiben Richtlinie und kommen jetzt auch, wenn das Add-in die Signatur eingefügt hat, sowie im Textteil der Mail. Was `#nosig` und Antworten in einer Kette weglassen, ist jetzt einstellbar. Neu sind Banner-Kampagnen mit eigener Rolle, Gruppen-Variablen und anpassbare Portal- und Erneuerungsmails. Der Bestand wird beim Start automatisch umgestellt.
- **Sende-Identitäten (Port 587):** Geräte ohne OAuth liefern mit eigenem Login über STARTTLS ein. Die Passwörter werden nur als Hash gespeichert, und Fehlanmeldungen bremst das Gateway je Quell-IP. Je Identität entsteht eine Shared Mailbox, die per Graph zustellt (damit greift SPF/DKIM). Absenderdomäne und externe Ziele sind begrenzt.
- **Domänen-Routing und Hybrid-Koexistenz:** Empfängerdomänen lassen sich an eigene Zielserver leiten, wahlweise nur für die Postfächer, die wirklich on-prem liegen. Das Skript für den on-prem-Empfangsconnector erzeugt das Gateway. Das wirkt nur im Modus „SMTP Port 25“ und wird unter *Einstellungen → Erweitert* eingeblendet.
- **Rückweg-Modi:** Die Modi heißen jetzt *Graph-only* und *Graph++*, Port 587 gibt es nur in Graph++. Interne Post nimmt in Graph++ wieder den Exchange-Zustellweg, damit Abwesenheit und Regeln greifen. Im SMTP-Modus kam signierte Post mit leerem Body an, weil Zeilenenden fehlten; das ist behoben. Message-IDs in `References` bleiben lesbar. Durchgereichte Fremdpost trägt die Loop-Markierung und kreist nicht mehr.
- **TLS und Zertifikate:** Let's Encrypt erneuert per HTTP-01 wieder selbst, auch ohne hinterlegte Domäne. Ein separates SMTP-Zertifikat lässt sich als PFX hochladen, die Kette wird ergänzt und der Ablauf überwacht. Der Listener wählt sein Zertifikat per SNI und nimmt TLS 1.0/1.1 von alten Relay-Geräten an. Ein Upload macht ein erneuertes S/MIME-Zertifikat aktiv, und der Konfig-Export erfasst S/MIME-Zertifikate wieder.
- **Anmeldung:** Microsoft-SSO zeigt auf nicht verwalteten Geräten die MFA-Abfrage, statt abzubrechen. Abgewiesene Anmeldungen (Web, 587, Port 25) erscheinen im Tagesbericht und unter *Erweitert*.
- **Sicherheitskorrekturen:** Self-Service-Sitzungen erreichten Bearbeiter-Funktionen. Das Weiterleitungsziel nach der Anmeldung wurde nicht ausreichend geprüft. `auth.pfx` entstand mit zu weiten Rechten. Werte fremder Herkunft standen unmaskiert in Verwaltungs- und Anleitungsmails, eine Graph-Abfrage war nicht maskiert, und die Manifest-Nummer ließ sich von außen hochzählen. Alles ist behoben, Schlüssel musst du nicht erneuern. Die Oberfläche sendet `X-Robots-Tag: noindex`.
- **Postfach-Status und Einrichtung:** Je Postfach zeigt der Status jetzt den Graph-Zugriff (auch den Fall *RBAC for Applications*), die Abwesenheit, die ausgelieferte Fassung beider Add-ins und eine echte Vorlagenprüfung. Der Assistent zeigt die tatsächlich erteilten Berechtigungen und trägt fehlende nach.

**Zu tun:**
- **Berechtigungen und Entra:** Melde dich im Einrichtungsassistenten einmal erneut als Administrator an („erneut anmelden“). Das ergänzt die Berechtigungen und die ID-Token-Anmeldung für SSO. Fehlen Berechtigungen, nutze *Fehlende Berechtigungen erteilen* (für Abwesenheit `MailboxSettings.ReadWrite` und `Calendars.Read`, optional `Contacts.Read`). Nutzt du Add-in oder Self-Service, öffne *Einrichtung → Outlook Add-in → SSO Redirect URI → „Anmeldung prüfen“* und klicke bei ✗ auf „In Entra ergänzen“.
- **Routing-Regeln:** Führe den Schritt *EXO-Connector* im Einrichtungsassistenten erneut aus. So bekommen die Regeln die Ausnahme für automatische Antworten.
- **Add-ins:** Aktualisiere im Microsoft 365 Admin Center unter *Einstellungen → Integrierte Apps* beide Add-ins. Fehlt das Verfassen-Add-in, stelle es von `/addin/verfassen/manifest.xml` dort bereit. Für die App in der linken Leiste lade das Paket unter *Einrichtung → Outlook-Add-in → App-Paket herunterladen* herunter und unter *Integrierte Apps* hoch.
- **Prüfen:** Unter *Vorlagen* darf in der Liste „Signaturen“ nichts falsch einsortiert sein. Sollen Antworten in Ketten Banner und Disclaimer behalten, wähle unter *Einstellungen → Signatur* „mit beiden“.

## v1.8.0–1.8.114 — 2026-08-24 bis 2026-09-10 — Fassungen 1.8 zusammengefasst

Die Fassungen 1.8 bringen das SMTP-Relay für eigene Geräte, eine Ausfallsicherung über einen externen Bypass-Wächter, mehrere Sicherheitskorrekturen und eine überarbeitete Einrichtung.

- **SMTP-Relay für Geräte:** Drucker, Scanner und Anwendungen können über das Gateway an Exchange Online einliefern (Vorgabe aus, eigener Menüpunkt *SMTP-Relay*). Freigegeben wird je Gerät in einer Geräteliste. Ein befristeter Lernmodus nimmt Geräte auf. Die Absenderdomäne muss zum eigenen Tenant gehören, Ziele außerhalb des Tenants sind nur nach Freigabe erlaubt. Abgewiesene Clients, Statistik und ein eigenes Protokoll sind sichtbar. STARTTLS ist nur für Geräte aus der Liste keine Pflicht, für Exchange bleibt TLS Pflicht. Das Relay setzt den Rückweg SMTP Port 25 voraus.
- **Bypass-Wächter:** Fällt das Gateway aus, schaltet ein externer Wächter die Signatur-Transportregel ab. Post geht dann unsigniert hinaus, statt sich in Exchange zu stauen. Der Wächter läuft als Azure Function oder per cron auf einem eigenen Zweithost. Einrichten, Berechtigungen erteilen, umbenennen und entfernen geht unter *Erweitert → Bypass-Wächter*, mehrere Wächter sind möglich. Er bekommt nur die Rechte, die er braucht (keine Rolle „Exchange Administrator“). Ein aktiver Bypass oder ein Wächter, der sich nicht meldet, erscheint als Banner. Optional lassen sich Signatur und S/MIME auf zwei Regeln trennen. Verschlüsselungsfähige Post bleibt dann im Ausfall bewusst zurück. Die Signatur-Regel heißt jetzt „… (Signatur)“ und wird automatisch umbenannt.
- **Transportregel ausfallsicher:** Die Regel entsteht deaktiviert und von Anfang an mit der Bedingung „Absender ist Mitglied der Verteilerliste“. Diese Bedingung wird nie geleert. Bis dahin konnte die Regel zeitweise jede interne Mail durch das Gateway leiten. Eine empfängerbezogene Bedingung entfällt, sonst lief die interne Teilkopie gemischt adressierter Mails am Gateway vorbei.
- **Keine Post verloren:** Endgültig unzustellbare Post landet in der Warteschlange (Grund „Zustellfehler“). Sie ist auch ohne Wartungsmodus sichtbar und wird automatisch erneut zugestellt, ähnlich wie Exchange es selbst tut: nach 2 Tagen bleibt sie zur Hand-Zustellung liegen.
- **Sicherheit:** Ein Bearbeiter konnte Verwaltungsrechte erlangen. Der Port-80-Handler für die Let's-Encrypt-Prüfung lieferte Dateien außerhalb seines Verzeichnisses aus. Ein fremder Microsoft-365-Tenant konnte Post über das Gateway weiterleiten (jetzt Abweisung über die Tenant-Kennung). Alle drei Lücken sind geschlossen. Neu sind außerdem Sicherheits-Header, eine Herkunftsprüfung gegen CSRF und eine Anmeldebremse. Frisch angelegte Datenbanken bekommen sofort die Rechte 600.
- **Least Privilege:** Der IMAP-Zugriff gilt nur noch für aktive Postfächer. Optional beschränkt eine Zugriffsrichtlinie die App auf die Gateway-Postfächer (Gruppe wird automatisch gepflegt). Postfächer mit Premium-Lizenzen bekommen zusätzlich eine Zuweisung über „RBAC for Applications“, sonst blieb ihre Post still in der Warteschlange.
- **Zustellbarkeit:** Im Modus SMTP werden veraltete DKIM-/ARC-Köpfe vor der Rückgabe an Exchange entfernt. Sie schlugen sonst fehl und drückten Post in den Spam-Ordner.
- **Einrichtung:** Die Abnahme prüft am Ende, ob die Installation betriebsbereit ist. Was sie nicht abdeckt, sagt sie ausdrücklich. Beim TLS-Zertifikat stehen auch PFX-Import und DNS-01 zur Wahl, schon bei der Ersteinrichtung. Erneuert wird automatisch, Vorgabe 14 Tage vor Ablauf. Die Erstanmeldung ist überall `admin/admin`, mit Pflicht zum Passwortwechsel. Gateway-Name und Bootstrap-App stehen an der richtigen Stelle, S/MIME ist Opt-in.
- **Oberfläche:** Speichern-Knöpfe verhalten sich überall gleich: gesperrt ohne Änderung, Rückmeldung am Ort. Einstellungszeilen folgen einer festen Form. S/MIME- und Signaturseite haben eine Karte je Rubrik. Tabellen lassen sich auf dem Telefon bedienen, Lücken im Dunkelmodus sind geschlossen.
- **Weiteres:** Die Ausgabe von Fehlermeldungen fremder Systeme wird maskiert. Die Postfach-Verteilerliste wird im Hintergrund aktualisiert und blockiert den Dienst nicht mehr. Der Schalter zum Entfernen von Client-Signaturen ist geteilt: Outlook Mobile ist an, die Desktop-Heuristik aus.

**Zu tun:**
- Hattest du unter *Erweitert → Quell-IP-Allowlist* zusätzliche Netze eingetragen, trage die Geräte unter *SMTP-Relay* ein. Die Zusatzliste ist entfallen, diese Quellen werden mit `554` abgewiesen.
- Prüfe im Exchange Admin Center, ob die Gateway-Transportregel die Bedingung „Absender ist Mitglied der Verteilerliste“ trägt. Fehlt sie, führe *Einrichtung → EXO-Connector* erneut aus.
- Läuft dein Container noch unter dem alten Namen `exo-signature-service`, entferne ihn einmalig, damit die Ports frei werden (`docker compose down`, danach `docker compose up -d --build`).

## v1.7.0–1.7.248 — 2026-07-24 bis 2026-08-24 — Fassungen 1.7 zusammengefasst

Die Fassungen 1.7 bringen Rechtstexte mit Zustimmungsverfahren, die Lizenz als Abonnement, den Signatur-Baukasten, Sammelbestellung und Prüfung von Zertifikaten sowie mehrere Sicherheitskorrekturen.

- **Rechtstexte und Zustimmung:** Nutzungsbedingungen, Lizenz-Ergänzung, Zahlungsbedingungen, Preisliste, Datenschutzerklärung und Auftragsverarbeitungsvertrag liegen im Gateway und sind öffentlich abrufbar. Eine Zustimmung gilt nur für genau den Wortlaut einer Fassung. Geänderte Bedingungen gelten erst nach deiner ausdrücklichen Zustimmung. Bis dahin sind nur kostenpflichtige Vorgänge gesperrt, der Mailfluss läuft weiter.
- **Lizenz als Abonnement:** Bezahlt wird direkt mit Karte oder Lastschrift, abgerechnet taggenau. Rückzahlungen gehen sofort auf dein Zahlungsmittel, die Mindestabnahme entfällt. Die Lizenzkarte zeigt zuerst eine Übersicht und darunter benannte Handlungen (kaufen, aufstocken, verringern, beenden). Alle Beträge rechnet die Betreiber-Seite.
- **Konto und Guthaben:** Das Guthaben hat eine eigene Karte und bezahlt nur noch Zertifikate. Dort findest du Aufladen, automatische Aufladung, Buchungsverlauf und *Guthaben auszahlen* ohne Kündigung. Konto- und Rechnungsadresse sind getrennt; ein Wechsel wirkt erst nach Bestätigung an der neuen Adresse.
- **Signatur-Baukasten:** Unter *Signaturen → Vorlagen* setzt du Vorlagen ohne HTML aus Bausteinen zusammen. Vorhandenes HTML wird als Vorschlag in Bausteine zurückgelesen, ein Verlustschutz verhindert fehlenden Text. Vorlagen lassen sich anlegen, umbenennen (Zuordnungen werden mitgenommen) und duplizieren. Neu sind auch eine Disclaimer-Vorlage je Postfach und eine frei zusammenstellbare Vorschau.
- **Vorlagen sind Betriebsdaten:** Das Update überschreibt `templates/` nicht mehr. Bisher setzte es den Ordner zurück und machte ihn unschreibbar. Backups enthalten die Baukasten-Daten, und *Backup wiederherstellen* holt auch einzelne Elemente zurück.
- **Antwortketten:** Ob in einer Kette schon signiert wurde, erkennt das Gateway jetzt an `References`/`In-Reply-To`. Die Textmerkmale von früher entfernt Outlook bei Post nach außen, dadurch stapelte sich die Signatur. Tagesbericht und Übersicht zählen, wie oft das verhindert wurde. Zwischen Signatur und Zitat setzt das Gateway eine Trennlinie.
- **Empfängerzertifikate:** Abgelaufene, noch nicht gültige und unlesbare Zertifikate werden nicht mehr zum Verschlüsseln benutzt. Widerrufene erkennt das Gateway an geprüften Sperrlisten. Eingesammelte Zertifikate kommen nur in den Bestand, wenn ihre Kette zu Microsofts Wurzelprogramm oder zu einem freigegebenen Aussteller führt. Alle anderen warten unter *S/MIME* auf deine Freigabe, bis dahin geht die Post über das Nachrichtenportal.
- **Zertifikate bestellen:** Die Sammelbestellung bestellt für viele Postfächer zugleich. Sie zeigt vorher die Kosten, prüft die Deckung vor dem Start und pausiert bei fehlendem Guthaben. Wahlweise bestellt das Gateway beim Einschalten von S/MIME automatisch, nach einer Rückfrage mit Anzahl und Betrag. Die Bestätigungsmail der Zertifizierungsstelle kann es je Postfach selbst bearbeiten. Den Stand einer laufenden Bestellung siehst du am Postfach.
- **Rolle „Signatur-Editor“:** Die Rolle erreichte bisher Verwaltungsfunktionen wie Neustart, Konfigurationsimport, Kennwörter und kostenpflichtige Bestellungen. Jetzt gilt eine Positivliste: nur Signaturen und Vorlagen.
- **Geheimnisse und Rechte:** Der Konfigurationsexport enthielt mehrere Geheimnisse im Klartext. S/MIME- und ACME-Schlüssel sowie `settings.json` waren für andere lokale Konten lesbar; das Gateway korrigiert die Rechte jetzt beim Start. Vorlagen werden in einer Sandbox gerendert, damit eingesetzte Werte nicht an Programm-Interna gelangen. Die Vorschau führt keine Skripte mehr aus. Die öffentliche Schnittstellenbeschreibung (`/docs`) ist abgeschaltet.
- **Speichern:** Ein Speichern-Knopf ist gesperrt, solange nichts geändert wurde. „Gespeichert“ erscheint nur, wenn der Server die Änderung angenommen hat. Vier Schalter gingen bisher beim Speichern verloren. Acht Einstellungen, die nur in der Konfigurationsdatei standen, sind jetzt bedienbar, etwa die Übermittlung über Port 587 unter *Einstellungen → Erweitert*.
- **Zustellung und Darstellung:** Eingehende Post, die das Gateway direkt ins Postfach schreibt, kommt jetzt im Originalformat an statt als Nachbau. Freigegebene Mails aus dem Wartungsmodus hinterlassen keine Duplikate mehr. Abgebrochene Verbindungen von Scannern erscheinen nicht mehr als Fehler. Der Dunkelmodus hat mehr Kontrast, und die Oberfläche ist auf dem Telefon bedienbar.

**Zu tun:**
- Vor dem Update: Erstelle unter *Einstellungen → Update & Backup → Backup erstellen* eine Sicherung. Das Update entfernt die bisher mitgelieferten Vorlagen aus `templates/`. Fehlende holst du danach unter *Backup wiederherstellen* einzeln zurück.
- Lösche ältere Konfigurationsexporte oder behandle sie wie ein Passwort. Lief das Datenverzeichnis auf einem Mehrbenutzersystem oder hast du Sicherungen weitergegeben: Lass die S/MIME-Zertifikate neu ausstellen.
- Stimm unter *Einstellungen → Anbindung & Lizenzen → Rechtliche Dokumente* den aktuellen Fassungen zu.
- Prüfe, ob Personen mit der Rolle „Signatur-Editor“ die Verwaltungsrolle brauchen.
- Stell diese Schalter erneut ein, wenn du sie früher vergeblich umgestellt hast: „Bilder in der Signatur“, „keine zweite Signatur im selben Verlauf“ und „Marken aus dem Betreff entfernen“.

## v1.6.0–1.6.40 — 2026-07-11 bis 2026-07-22 — Fassungen 1.6 zusammengefasst

Die Reihe 1.6 bündelte Portal, CA-Katalog und Lizenzen in einem Release und arbeitete danach vor allem an Dunkelmodus, Richtlinien und Zertifikatsbezug.

- **Release 1.6.0:** Secure Message Portal, Zertifikatsbezug über den Hub-Katalog, Fair-Use-Lizenzen, Netto-Preise mit MwSt.-Vermerk sowie gezielte Versionswahl mit Downgrade unter **Update & Backup** (Einstellungen bleiben erhalten).
- **Zertifikatsbezug:** Die Domänenprüfung zeigt zusätzlich nötige DNS-Einträge der CA an. Neu ist die **DigiCert-Direktanbindung** unter **Einstellungen → Anbindung**: Du kannst dein eigenes CertCentral-Konto nutzen, je Postfach wählbar; der Hub wird dafür nicht kontaktiert. Der Katalog wird auf der Admin-Seite immer frisch geladen.
- **S/MIME-Erneuerung:** eigener Schalter **Automatisch erneuern**, getrennt von der Benachrichtigung, mit Datum der nächsten Erneuerung und Preishinweis.
- **Richtlinien:** **Interne Gruppen** und **benutzerdefinierte Richtlinien** unter **Postfächer → Richtlinien**: eine Gruppe bestimmt die Vorlage je Slot, vor den Standard-Richtlinien.
- **Rechnungsstellung:** Der Antrag ist ein Formular mit Firma, Anschrift, USt-IdNr. und Ansprechpartner.
- **Einrichtung:** Wiederherstellen eines Backups direkt im ersten Schritt, für Migrationen; „Ohne Backup starten“ für Neuinstallationen.
- **Oberfläche:** Erweiterte Einstellungen je Seite einklappbar; die bisherige Debug-Seite heißt **Erweitert**, Support-Werkzeuge liegen auf einer eigenen Seite. Der Dunkelmodus deckt jetzt alle Seiten ab, und Farben laufen zunehmend über CSS-Klassen statt Inline-Stile.
- **Belegmails aus Lexware:** Zentrierte Inhalte bleiben linksbündig, die Schrift wird auch bei leerer Schriftangabe auf Calibri 11 pt gesetzt. Eine Korrektur dieser Schriftanpassung konnte Nachrichtentext überschreiben; der Ausdruck ist jetzt auf das Stilattribut begrenzt.
- **Key Vault:** Die Statusanzeige bei Schlüssel in Key Vault mit lokalem Backup meldete fälschlich „lokaler Schlüssel“; maßgeblich ist jetzt der signierende Slot.
- **Plattform:** Das Image baut nativ auf x64 und arm64.

**Zu tun:** nichts.

## v1.5.0–1.5.135 — 2026-07-05 bis 2026-07-11 — Fassungen 1.5 zusammengefasst

Die Reihe 1.5 begann mit dem ersten stabilen Release und brachte die Hub-Anbindung, das Secure Message Portal, Lizenzen und eine verlässliche Zustellung bei gemischten Empfängern.

- **Erstes stabiles Release (1.5.0):** inhaltlich gleich 1.4.413.
- **Hub-Anbindung:** Unter **Einstellungen → Anbindung** verbindest du das Gateway per Bestätigungsmail, ohne Schlüssel von Hand zu kopieren; Entfernen meldet das Gateway beim Hub ab. Zertifikatsbezug in Schritten: Nutzungsbedingungen, Abrechnungsdaten, DNS-TXT-Domänenprüfung, Guthaben aufladen. Rechnungsstellung lässt sich beantragen.
- **CA-Bezug über den Hub:** Anbieter und Preise kommen aus dem Hub-Katalog und sind lokal abwählbar; die CA wählst du je Postfach unter **S/MIME**. Die Direktanbindung an Sectigo und SwissSign entfiel. Bei verzögerter Ausstellung ging der lokal erzeugte private Schlüssel verloren; er wird jetzt gesichert (Rechte 600) und das Zertifikat automatisch eingespielt.
- **Postfächer nach ExchangeGuid:** Die Postfachliste kommt aus Exchange Online statt aus Graph-Heuristiken; Zuordnungen überstehen Umbenennungen und Aliase, geteilte Postfächer gelten nicht mehr fälschlich als unlizenziert. „Postfächer laden“ ist dank vorgewärmtem Cache sofort da.
- **Gemischte intern/externe Empfänger:** Exchange teilt solche Mails auf. Behoben sind Doppelzustellung, eine Schleife und ein stiller Verlust der externen Kopie im Graph-Modus. Transportregeln prüfen nur noch die Absendergruppe; ob rein interne Post signiert wird, steuert **Rein interne Mails signieren** (Vorgabe aus). Mit `SMTP.SendAsApp` geht die Post per Port 587 hinaus und „Allen antworten“ bleibt vollständig; im Graph-Modus übernimmt das die Vorgabe „Vollständige Empfängerliste“. Eingehende Post ist davon ausgenommen. Die Schleifenmarkierung zerstörte gefaltete Kopfzeilen und ließ Mails zeitweise kreisen; sie steht jetzt immer am Anfang. Reiner Graph-Modus gilt als Vorschau.
- **Secure Message Portal:** Empfänger ohne Zertifikat erhalten `#enc`-Post verschlüsselt im Portal (Schlüssel nur im Link, nie am Server), mit Zugangscode per Mail (Vorgabe an), Antworten samt Anhängen, verschlüsselter Antwort-Historie, Firmenlogo und Widerruf unter **S/MIME**. Antworten auf eine Portal-Antwort bleiben verschlüsselt. Antworttexte von Portal-Nutzern werden maskiert, Portal-Daten liegen mit Rechten 600/700.
- **S/MIME-Regeln:** verschlüsseln, signieren oder nicht signieren nach Absender und Empfänger.
- **Signaturen:** Banner je Postfach und per Richtlinie; **Antwort-Signatur** ab der zweiten eigenen Mail im Verlauf, mit mitgelieferter Vorlage „Minimal“.
- **Outlook-Add-in:** Anmeldung im Office-Dialog, damit sie auch in Outlook Desktop klappt; Signatur einfügen ersetzt eine vorhandene statt sie zu verdoppeln und steht über dem Zitat; Add-in-Seiten werden nicht zwischengespeichert.
- **Sicherheit:** Der SMTP-Listener nimmt nur noch Verbindungen aus Microsofts Exchange-Online-Adressbereichen an (Vorgabe an, bei leerer Liste offen), mit Panel unter **Erweitert**. Zertifikate werden nur für Postfächer mit aktiviertem S/MIME bezogen, auch bei automatischer Erneuerung.
- **Lizenz:** Ab 100 aktivierten Postfächern ein Hinweis; die Lizenz wird offline geprüft und ist an den Tenant gebunden, Kauf und Verlängerung über das Hub-Konto, Erinnerung vor Ablauf. Preise netto zzgl. MwSt.
- **Betrieb:** Unzustellbarkeitsberichte gehen per Graph, wo Port 25 gesperrt ist. Protokoll-Suche mit Zeitfilter und Kennung `[mail:…]` je Nachricht, Scanner-Lärm gedämpft. Mehrere Einstellungen speicherten still nicht und sind behoben. Links in Mails enthalten nicht mehr den internen Port 8080.
- **Oberfläche:** Dunkelmodus, Kopierknöpfe, Mobilkorrekturen, „Was ist neu?“ beim Update zeigt wieder alle Einträge.

**Zu tun:** nichts.

## v1.4.0–1.4.413 — 2026-06-20 bis 2026-07-05 — Fassungen 1.4 zusammengefasst

Die Reihe 1.4 brachte S/MIME über Azure Key Vault, das Outlook-Add-in, Update und Backup über die Oberfläche sowie viele Korrekturen an der Platzierung der Signatur.

- **S/MIME mit Azure Key Vault:** Signieren und Entschlüsseln laufen auf Wunsch vollständig im Key Vault, der private Schlüssel verlässt Azure nicht. Der Einrichtungsassistent legt den Vault per delegierter Azure-Anmeldung an oder bindet einen bestehenden ein, weist die Rolle zu und verlangt einen Verbindungstest. Fehlgeschlagene Rollenzuweisungen werden jetzt rot statt grün gemeldet, mit Hinweis auf die nötige Azure-Berechtigung. EC-Zertifikate (ES256) werden unterstützt.
- **Verschlüsselung:** Neuer CMS-Weg, der die vollständige MIME-Struktur verschlüsselt. Vorher fielen Signaturbilder in verschlüsselter Post weg. Antworten auf verschlüsselte Mails werden automatisch wieder verschlüsselt, und gesendete verschlüsselte Mails liegen lesbar unter „Gesendete Elemente“. Betreff-Kennzeichen stapeln sich nicht mehr.
- **Signatur an der richtigen Stelle:** Antworttrenner von Outlook Desktop, OWA, iOS Mail und Thunderbird werden robuster erkannt. Die Gateway-Signatur trägt Marker, sodass sie in Antwortketten nicht doppelt eingefügt wird. Client-Signaturen werden nur noch entfernt, wenn sie der eigenen Vorlage hinreichend ähneln. Vorher konnte Nachrichteninhalt nach einer Trennlinie verloren gehen. Unter *Erweitert* gibt es einen Selbsttest mit Vorschau von Eingabe und Ausgabe.
- **Steuerung je Mail und Postfach:** Betreff-Schlüsselwörter unterdrücken die HTML-Signatur (`#nosig`) oder die S/MIME-Signatur (`#nodigsig`). Mit den Vorlagenrichtlinien gelten Standardsignatur und Add-in-Vorlagen zentral. Eigene Signaturvariablen lassen sich aus Entra-Attributen lesen und je Benutzer übersteuern. Kalendereinladungen werden nicht verändert. Für Lexware-Mails gibt es optional eine Formatkorrektur.
- **Outlook-Add-in:** Es zeigt die Signatur beim Verfassen an und fügt sie ein, auch mit mehreren freigegebenen Vorlagen je Postfach. Das Manifest ist schemagültig und funktioniert hinter Azure Application Proxy. Die Einrichtung liegt im Einrichtungsassistenten.
- **Update, Backup, Wartung:** *Update & Backup* aktualisiert das Gateway über einen Host-Dienst. Dabei kannst du zwischen Entwicklungsstand und Releases wählen, vorab „Was ist neu?“ lesen und auf eine ältere Release-Fassung zurückgehen. Das Backup umfasst Daten und Vorlagen, die Wiederherstellung schreibt die Einstellungen zuletzt und bietet einen Neustart an. Im Wartungsmodus hält das Gateway bearbeitete Mails zurück, statt sie zuzustellen.
- **Einrichtung und Betrieb:** Die Oberfläche läuft jetzt auf Port 443, für die Ersteinrichtung mit Let's-Encrypt-Zertifikat über Port 80. Es gibt ein Azure-Installationsskript, die Vorgabe dort ist Debian 12 auf ARM64. Der Gateway-Name bestimmt alle angelegten Exchange- und Entra-Objekte, sodass zwei Gateways in einem Tenant nicht mehr kollidieren. Die Anmelde-App im Assistenten ist korrekt als „Mobile and desktop applications“ beschrieben.
- **Übersicht und Protokoll:** Ein Mailprotokoll je Transaktion steht mit anklickbaren Zahlen in der Übersicht. Dazu kommen eine Systemkachel, Zähler für Graph- und Key-Vault-Aufrufe sowie ein Graph-App-Pool, der gedrosselte Apps umgeht. Benachrichtigungen haben einen wählbaren Absender, und Verteilerlisten sind als Empfänger möglich.
- **Zuverlässigkeit im Mailfluss:** Mehrere Stellen erzeugten bare LF, das Exchange mit 550 5.6.11 ablehnt. Diese Stellen sind behoben. Graph-Throttling (429) wird wiederholt statt verworfen. Anzeigenamen in Empfängerköpfen führen nicht mehr zu `ErrorInvalidRecipients`. Die Erneuerung von CASTLE-Zertifikaten widerruft das bestehende Zertifikat vor der neuen Bestellung, weil die Bestellung sonst serverseitig scheiterte.
- **Sicherheit:** Signaturvorlagen maskieren eingesetzte Werte, denn manipulierte Anzeigenamen konnten HTML einschleusen. Der Signatur-Endpunkt des Add-ins war ohne Anmeldung erreichbar und verlangt sie jetzt. `settings.json` wird atomar geschrieben und bei Beschädigung aus einer Sicherung geladen. Temporäre Dateien mit Zertifikatsmaterial werden immer gelöscht. Die Wiederherstellung schreibt nur innerhalb der vorgesehenen Verzeichnisse. Diagnosepakete enthalten keine Geheimnisse. Die Warnung vor dem Standardpasswort erkennt auch den Platzhalter des Installationsskripts. Auf Wunsch meldet das Gateway Anmeldungen mit dem lokalen Admin.

**Zu tun:** nichts.

## v1.3.0–1.3.9 — 2026-06-20 bis 2026-06-20 — Fassungen 1.3 zusammengefasst

Die Reihe 1.3 vervollständigte den Konfigurationsexport und glättete den Einrichtungsassistenten.

- **Konfigurationsexport:** enthält jetzt auch die Signatur-Vorlagen und die ACME-Account-Schlüssel, damit nach einer Migration kein neues CA-Konto nötig ist. Wiederhergestellte Schlüssel erhalten Rechte 600.
- **Einrichtungsassistent:** lückenlose Schrittnummern, korrigierte Beschriftungen, und der Text zu IMAP stellt klar, dass es nur für eingehende, ehemals verschlüsselte Post dient.

**Zu tun:** nichts.

## v1.2.0 — 2026-06-19 — Fassung 1.2 zusammengefasst

Mit 1.2 kam die Anmeldung per Microsoft-Konto.

- **Entra-SSO:** Anmeldung über OIDC mit PKCE und minimalen delegierten Rechten; zugelassen sind die Konten unter **Einstellungen → Admin-Konten**. Der Einrichtungsassistent trägt den einrichtenden Admin ein und ergänzt die Weiterleitungsadresse in der Bootstrap-App.
- **Notfallzugang:** Die lokale Anmeldung mit Benutzername und Passwort bleibt immer verfügbar.
- **Sicherheit:** Sitzungs-Cookies sind signiert, HttpOnly, Secure und 8 Stunden gültig; das Sitzungsgeheimnis entsteht beim ersten Start. Der letzte Admin lässt sich nicht entfernen.

**Zu tun:** nichts.

## v1.1.0–1.1.3 — 2026-06-19 bis 2026-06-19 — Fassungen 1.1 zusammengefasst

Die Reihe 1.1 machte den ACME-Bezug betriebsfest und überarbeitete die S/MIME-Einstellungen.

- **ACME:** Bezug per Graph ohne Port 25 bestätigt; jeder Vorgang trägt eine Kennung `[acme:…]` im Protokoll.
- **S/MIME-Einstellungen:** Betreff-Indikatoren einzeln schaltbar mit Vorschau, Abnehmen eingehender Signaturen abschaltbar, Verschlüsselungs-Trigger jetzt `#enc`. Private Schlüssel lassen sich mit Passwort verschlüsseln (Vorgabe an).
- **Oberfläche:** Statistik nach Tag/Monat/Jahr, Online-Anzeige in der Titelleiste, Live-Protokoll mit Filter und Schnellsuche; Seiten heißen jetzt „Vorlage“, „Erweitert“, „Protokoll-Suche“.

**Zu tun:** nichts.

## v1.0.0–1.0.118 — 2026-06-18 bis 2026-06-19 — Fassungen 1.0 zusammengefasst

Die erste Fassungsreihe legte das Grundgerüst: SMTP-Gateway für Exchange Online mit Signaturen, S/MIME und Weboberfläche.

- **Grundfunktion:** SMTP-Listener auf Port 25 mit STARTTLS, HTML-Signaturen mit Benutzerdaten aus Graph, Rückweg per Graph `sendMail` oder SMTP, Einrichtungsassistent für App-Registrierung, Connector und Transportregel mit Verteilerliste, TLS-Zertifikat per Let's Encrypt.
- **S/MIME:** ausgehend signieren und mit `#enc#` im Betreff verschlüsseln, eingehend entschlüsseln und Signaturen abnehmen, Empfängerzertifikate automatisch sammeln. Die MIME-Erzeugung für Graph wurde korrigiert (base64-Rumpf, CRLF-Zeilenenden), sonst lehnte Exchange ab.
- **Signatur-Vorlagen:** mehrere benannte Vorlagen, je Postfach zuweisbar; die Vorschau zeigt alle Vorlagen als Reiter. Logos werden als eingebettete Bilder (CID) statt `data:`-URI angehängt, weil Mailprogramme `data:`-Bilder blockieren. Signatur vor dem Zitat in Antworten; Client-Signaturen von Outlook Mobile werden entfernt.
- **S/MIME-Zertifikate per ACME (CASTLE):** Bezug über die E-Mail-Challenge vollständig umgesetzt. Die Antwort geht per Graph, nicht über ausgehenden Port 25; dazu gehört eine Remote-Domäne mit 7-Bit-Kodierung, im Assistenten setzbar. Account-Schlüssel gibt es je Postfach, zurücksetzbar unter **Debug**.
- **Betrieb:** Tagesbericht an die Admin-Adresse, Protokoll mit einstellbarer Aufbewahrung, Konfigurationsexport/-import. Tagesbericht und Statistik überstehen Neustarts (vorher Mehrfachversand und Zählerverlust).
- **Einstellungen:** Benachrichtigungs- und Neustart-Schalter speicherten nicht, weil die Schlüssel in der Vorgabeliste fehlten. Ein Schreibzugriff außerhalb des laufenden Dienstes konnte Zugangsdaten mit Vorgaben überschreiben; das ist abgesichert.
- **Exchange-Skripte:** Mitglieder der Verteilerliste wurden bei mehreren Adressen nicht eingetragen, und Fehler wurden als Erfolg gemeldet; beides behoben.
- **Sicherheit:** Auth-Zertifikat, Einstellungsdatei, ACME-Schlüssel und `.env` liegen mit Rechten 600, weil sie Geheimnisse enthalten.

**Zu tun:** nichts.
