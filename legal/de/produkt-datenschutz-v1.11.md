# Datenschutzerklärung für EXO Signature Gateway und EXO Signature Hub

**Version 1.11 — Stand 2. Januar 2027**

Diese Erklärung informiert nach Art. 13 und 14 DSGVO über die Verarbeitung
personenbezogener Daten im Zusammenhang mit der Software **EXO Signature
Gateway** (nachfolgend „Gateway") und dem Dienst **EXO Signature Hub**
(nachfolgend „Hub").

Für den Besuch unserer Website gilt gesondert die Datenschutzerklärung unter
https://blog.zarenko.net/datenschutzerklaerung-2/.

---

## 1. Verantwortlicher

Alexander Zarenko – IT Consulting
Triebelsstraße 4, 52066 Aachen
Telefon: +49 241 93688172
E-Mail: support@zarenko.net

---

## 2. Rollenverteilung und Abgrenzung

2.1 Das Gateway wird **in der Umgebung des Kunden betrieben**, durch ihn
selbst oder einen von ihm beauftragten Dienstleister. Für die dabei
verarbeiteten E-Mail-Inhalte und Verkehrsdaten ist ausschließlich der Kunde
Verantwortlicher im Sinne des Art. 4 Nr. 7 DSGVO. Wir haben auf diese Daten
keinen Zugriff.

2.1a Betreiben wir oder ein von uns autorisierter Partner das Gateway als
Managed Service, gilt dafür eine gesonderte Vereinbarung einschließlich eines
Vertrags zur Auftragsverarbeitung. Ziffer 2.1 Satz 3 und Ziffer 2.3 gelten in
diesem Fall nicht; maßgeblich ist die gesonderte Vereinbarung.

2.2 Verantwortlicher sind wir nur für diejenigen Daten, die uns über den Hub
erreichen. Diese sind in den Ziffern 3 und 4 beschrieben.

2.3 **Private kryptographische Schlüssel** werden ausschließlich lokal im
Gateway des Kunden erzeugt und gespeichert und sind uns nicht zugänglich. Seine
Infrastruktur verlassen sie nur auf Wegen, die der Kunde selbst auslöst:

a) mit der automatischen Sicherung nach Ziffer 2.4, dann immer verschlüsselt;

b) mit einem Backup, einem Konfigurationsexport oder einem einzelnen Schlüssel,
den der Kunde in der Oberfläche herunterlädt. Verschlüsselt ist er nur, wenn der
Kunde dafür ein Passwort vergeben hat;

c) mit der Übernahme in seinen eigenen Azure Key Vault, dort als nicht
exportierbarer Schlüssel.

2.4 **Automatische Sicherung.** Der Kunde kann einschalten, dass sein Gateway
täglich ein Backup an einen von ihm gewählten Ort überträgt: in sein Konto bei
Microsoft OneDrive oder Dropbox oder in einen Ordner, den er selbst
bereitstellt. Ab Werk ist das ausgeschaltet. Das Gateway verschlüsselt das
Backup vor der Übertragung mit einem Kennwort, das der Kunde festlegt und das
nur auf seinem Gateway gespeichert ist, und überträgt es unmittelbar an den
gewählten Ort. Wir sind daran nicht beteiligt, erhalten weder das Backup noch
das Kennwort noch den Zugang und können die Sicherung weder lesen noch
wiederherstellen. Für die Übertragung ist der Kunde nach Ziffer 2.1
Verantwortlicher; die Auswahl des Dienstes und die dafür nötigen Vereinbarungen
liegen bei ihm.

Für die Anmeldung verwendet das Gateway je Dienst eine von uns registrierte
Anwendung, bei Microsoft für OneDrive und bei Dropbox für Dropbox. Jede darf nur
auf ihren eigenen App-Ordner zugreifen, nicht auf andere Dateien des Kunden.
Nach der Anmeldung bei Microsoft zeigt eine Seite unserer Website einen einmalig
gültigen Code zum Kopieren an, bei Dropbox zeigt ihn Dropbox selbst. Der Code
wird dabei nicht an unseren Server übertragen; beim Aufruf unserer Seite fallen
nur die üblichen Verbindungsdaten an.

2.5 Die automatische Sicherung bewahrt am Zielort je Tag die neueste Sicherung
für 30 Tage und je Monat die neueste für 12 Monate auf; die neueste bleibt immer
erhalten. Was im Gateway nach Ablauf seiner Frist gelöscht wird, zum Beispiel
Einträge des Mailprotokolls, bleibt in älteren Sicherungen bis zu deren Löschung
enthalten, also bis zu 12 Monate länger. Sicherungen, die der Kunde selbst
kopiert oder herunterlädt, löscht das Gateway nicht.

---

## 3. Selbsttätige Abfragen des Gateways

3.1 Ein mit dem Hub **verbundenes** Gateway fragt den Hub regelmäßig von selbst
ab: den Katalog der Zertifizierungsstellen, seine Berechtigung, den Stand
offener Bestellungen und die geltenden Rechtstexte. Dabei verarbeiten wir

- die Kennung, den Hostnamen und die Versionsnummer des Gateways,
- die IP-Adresse, von der die Abfrage kommt,
- den Zeitpunkt der Abfrage.

Gespeichert wird je Gateway der jeweils letzte Stand. Beim Abruf der Rechtstexte
werden Kennung, Hostname und Versionsnummer nicht übermittelt.

**Zweck:** Erbringung des Dienstes, Schutz des Zugangs vor Missbrauch und
Support.
**Rechtsgrundlage:** Art. 6 Abs. 1 lit. b DSGVO und Art. 6 Abs. 1 lit. f DSGVO
(berechtigtes Interesse an einem sicheren Betrieb und an der Fehlersuche).

3.2 Die Abfragen enden, wenn der Kunde die Anbindung trennt. Ein nicht
verbundenes Gateway fragt den Hub nicht von selbst ab.

3.3 Hat der Kunde den automatischen Bezug oder die automatische Erneuerung von
Zertifikaten eingeschaltet, bestellt das Gateway zu gegebener Zeit von selbst.
Übermittelt werden dann die Daten nach Ziffer 4.2.

3.4 **Nicht übermittelt** werden Nutzungsstatistiken, Mailflussdaten, Angaben
über verarbeitete Nachrichten und die gemessene Zahl aktivierter Postfächer.
Angaben zur Einrichtung übermittelt das Gateway nur nach Ziffer 3.5, ein
Diagnosepaket nach Ziffer 4.5 nur der Kunde selbst.

3.5 **Einrichtungsdaten (freiwillig).** Schaltet der Kunde im Gateway
„Einrichtungsdaten zum Hub übermitteln“ ein, übermittelt ein verbundenes Gateway
mit seinen Abfragen nach Ziffer 3.1 zusätzlich genau sieben Angaben: den
Update-Kanal, die Betriebsart, ob nur Signaturen oder auch S/MIME genutzt
werden, und ob die zentrale Abwesenheit, Exchange lokal, der Ausfallschutz und
das SMTP-Relay eingeschaltet sind. Jede Angabe ist eine Auswahl oder ein
Ja/Nein, keine Zahl; „auch S/MIME“ heißt mindestens ein Postfach, ohne Anzahl.
Keine Inhalte, keine Namen, keine Adressen, keine Zahlen zu Postfächern. Ab Werk
ist die Funktion ausgeschaltet; Leistungen und Preise hängen nicht davon ab.

**Zweck:** Weiterentwicklung des Gateways.
**Rechtsgrundlage:** Einwilligung (Art. 6 Abs. 1 lit. a DSGVO). Der Kunde
widerruft sie jederzeit, indem er die Funktion ausschaltet; die Rechtmäßigkeit
der bis dahin erfolgten Verarbeitung bleibt unberührt.
**Speicherdauer:** Gespeichert wird je Gateway der jeweils letzte Stand.
Schaltet der Kunde die Funktion aus oder trennt er die Anbindung, löschen wir
die Angaben sofort.

---

## 4. Verarbeitungen im Einzelnen

### 4.1 Anbindung eines Gateways an den Hub

Verbindet ein Kunde sein Gateway mit dem Hub, werden übermittelt und bei uns
gespeichert:

- E-Mail-Adresse des Kunden,
- Firmenbezeichnung (Pflichtangabe) sowie Name des Ansprechpartners, soweit angegeben,
- Kennung, Hostname und Versionsnummer des Gateways,
- die IP-Adresse und der Zeitpunkt der Anfrage sowie der Zeitpunkt, zu dem die
  E-Mail-Adresse bestätigt wurde,
- ein einmalig gültiges technisches Token zur Abholung des Zugangsschlüssels,
- für jedes akzeptierte Vertragsdokument: Dokumentkennung, Versionsnummer,
  kryptographische Prüfsumme (SHA-256) des Dokumententexts und Zeitpunkt der
  Zustimmung.

**Zweck:** Durchführung des Vertragsverhältnisses sowie nachweisbarer Beleg
darüber, welchen Vertragsfassungen der Kunde zugestimmt hat.
**Rechtsgrundlage:** Art. 6 Abs. 1 lit. b DSGVO (Vertragserfüllung) und
Art. 6 Abs. 1 lit. f DSGVO (berechtigtes Interesse an der Dokumentation des
Vertragsschlusses zu Nachweiszwecken).

### 4.2 Zertifikatsbestellung

Bestellt ein Kunde über den Hub ein S/MIME-Zertifikat, werden übermittelt: die
**E-Mail-Adresse des Postfachs**, für das das Zertifikat ausgestellt werden
soll, der zugehörige Zertifikatsantrag (Certificate Signing Request), die
gewählte Zertifizierungsstelle, die Kennung des Microsoft-365-Mandanten sowie der
Zeitpunkt der Zustimmung zu deren Bedingungen. Dazu speichern wir die Domänen, die
der Kunde für Bestellungen angegeben hat, samt dem Nachweis im DNS.

Diese Daten werden an die vom Kunden gewählte **Zertifizierungsstelle
weitergegeben**, da die Ausstellung ohne sie nicht möglich ist. Wir sind selbst
keine Zertifizierungsstelle, sondern vermitteln lediglich. Angebunden ist
derzeit Certum (Asseco Data Systems S.A., Polen). Die konkret gewählte Stelle
wird im Bestellvorgang angezeigt; deren Bedingungen sind dort zu bestätigen.

Soweit eine Zertifizierungsstelle ihren Sitz außerhalb der EU bzw. des EWR hat
und für das betreffende Land kein Angemessenheitsbeschluss der Europäischen
Kommission vorliegt, stützt sich die Übermittlung auf Art. 49 Abs. 1 lit. b
DSGVO, da sie zur Erfüllung des vom Kunden veranlassten Vertrags erforderlich
ist.

**Rechtsgrundlage:** Art. 6 Abs. 1 lit. b DSGVO.

### 4.3 Lizenzerwerb

Erwirbt ein Kunde kostenpflichtige Lizenzen, werden Kennung und Domain seines
Mandanten sowie die **Zahl der zu lizenzierenden Postfächer** übermittelt. Diese
Zahl gibt den **bestellten Umfang** an; sie ist keine vom Gateway gemessene
Nutzung (siehe Ziffer 3).

**Rechtsgrundlage:** Art. 6 Abs. 1 lit. b DSGVO.

### 4.4 Rechnungskauf und Bonitätsprüfung

Beantragt ein Kunde die Abrechnung per Rechnung, verarbeiten wir Firma,
Rechnungsanschrift, Umsatzsteuer-Identifikationsnummer, Ansprechpartner und
Website, soweit angegeben.

**Rechtsgrundlage:** Art. 6 Abs. 1 lit. b DSGVO sowie, hinsichtlich der
handels- und steuerrechtlichen Aufbewahrung, Art. 6 Abs. 1 lit. c DSGVO.

Wir sind berechtigt, vor und während der Gewährung des Rechnungskaufs
**Auskünfte bei Wirtschaftsauskunfteien** einzuholen. Rechtsgrundlage ist
Art. 6 Abs. 1 lit. f DSGVO; unser berechtigtes Interesse liegt in der
Absicherung des Ausfallrisikos. Betroffene können dieser Verarbeitung nach
Art. 21 DSGVO widersprechen.

### 4.5 Diagnosepakete im Rahmen von Supportanfragen

Kunden können uns zur Fehleranalyse freiwillig ein **Diagnosepaket** aus ihrem
Gateway übermitteln. Ob und wann dies geschieht, entscheidet allein der Kunde;
eine automatische Übertragung findet nicht statt.

Ein solches Paket kann enthalten:

- Konfigurationsdaten des Gateways (Zugangsdaten und Geheimnisse sind maskiert),
- technische Protokolldateien,
- Statusinformationen zu den konfigurierten Postfächern,
- ein **Protokoll der Mailverarbeitung der letzten sieben Tage**. Dieses enthält
  je Vorgang Zeitpunkt, **Absenderadresse, Empfängeradressen, Betreffzeile**,
  Nachrichtenkennung, Größe sowie das Verarbeitungsergebnis.
  **Nachrichteninhalte sind nicht enthalten.**

**Hinweis für unsere Kunden:** Ein Diagnosepaket kann damit personenbezogene
Daten Ihrer Beschäftigten und Ihrer Kommunikationspartner enthalten. Wir
verarbeiten diese Daten ausschließlich weisungsgebunden zur Bearbeitung Ihrer
Anfrage. Für diese Verarbeitung schließen wir mit Ihnen eine **Vereinbarung zur
Auftragsverarbeitung nach Art. 28 DSGVO**. Bitte prüfen Sie vor dem Hochladen,
ob die Übermittlung im konkreten Fall erforderlich ist.

Diagnosepakete werden nach Abschluss der Bearbeitung gelöscht, spätestens jedoch
nach 90 Tagen.

---

## 5. Eingesetzte Dienstleister

**E-Mail-Versand.** Bestätigungs- und Benachrichtigungsmails des Hub versenden
wir über *Azure Communication Services* der Microsoft Ireland Operations
Limited, One Microsoft Place, South County Business Park, Leopardstown,
Dublin 18, Irland. Übermittelt werden Empfängeradresse, Betreff und Inhalt der
jeweiligen Nachricht.

**Zahlungsabwicklung.** Zahlungen per Karte, Lastschrift oder Überweisung und
die zugehörigen Rechnungen (Zertifikate, Abonnements, Erstattungen) wickeln wir
über *Stripe* ab. Vertragspartner ist die Stripe Payments Europe, Limited, One
Wilton Park, Wilton Place, Dublin 2, D02 FX04, Irland. Übermittelt werden Name
oder Firma, E-Mail-Adresse für Rechnungen, Rechnungsanschrift und
Umsatzsteuer-Identifikationsnummer, Betrag und Zweck der Zahlung. Karten- und
Kontodaten geben Sie direkt bei Stripe ein; wir erhalten davon nur die
Zahlungsart und die letzten vier Ziffern. Stripe erstellt in unserem Auftrag die
Rechnungen und Gutschriften, verschickt sie und Zahlungserinnerungen per E-Mail
und lässt eine angegebene Umsatzsteuer-Identifikationsnummer bei der zuständigen
Behörde prüfen (EU-Portal VIES). Für die Zahlungsabwicklung handelt Stripe in
unserem Auftrag. Für eigene Zwecke — insbesondere Betrugsvermeidung,
Authentifizierung und die Erfüllung gesetzlicher Pflichten — ist Stripe selbst
verantwortlich und kann dabei auch Gerätedaten und Cookies auf den
Zahlungsseiten verarbeiten. Näheres unter https://stripe.com/de/privacy.

**Rechtsgrundlage** für die Zahlungsabwicklung ist Art. 6 Abs. 1 lit. b DSGVO,
für die Betrugsvermeidung Art. 6 Abs. 1 lit. f DSGVO (berechtigtes Interesse an
sicheren Zahlungen).

**Betrieb des Hub.** Der Hub läuft auf einer virtuellen Maschine in
*Microsoft Azure* der Microsoft Ireland Operations Limited, Region Nordeuropa
(Irland). Microsoft verarbeitet dabei die auf dem Hub gespeicherten Daten und
die Verbindungsdaten (unter anderem IP-Adresse und Zeitpunkt des Zugriffs) in
unserem Auftrag. Die Verarbeitung erfolgt in Rechenzentren in Irland.

Mit diesen Diensten bestehen Verträge zur Auftragsverarbeitung nach Art. 28
DSGVO. **Rechtsgrundlage** für den Einsatz ist Art. 6 Abs. 1 lit. b DSGVO sowie
Art. 6 Abs. 1 lit. f DSGVO (berechtigtes Interesse an einem zuverlässigen und
sicheren Betrieb).

---

## 6. Empfängerübersicht

| Empfänger | Anlass | Übermittelte Daten |
|---|---|---|
| Zertifizierungsstelle (derzeit Certum) | Zertifikatsbestellung durch den Kunden | Postfachadresse, Zertifikatsantrag |
| Microsoft Ireland Operations Limited | E-Mail-Versand, Betrieb des Hub (Azure) | Empfängeradresse und Nachrichteninhalt; auf dem Hub gespeicherte Daten, Verbindungsdaten |
| Stripe Payments Europe, Limited | Zahlung, Rechnung und Gutschrift | Name oder Firma, E-Mail-Adresse für Rechnungen, Rechnungsanschrift, USt-IdNr., Zahlungsbetrag und -zweck |
| Wirtschaftsauskunftei | Antrag auf Rechnungskauf | Firmen- und Anschriftsdaten |
| Steuerberatung, Finanzbehörden | gesetzliche Aufbewahrungs- und Erklärungspflichten | Rechnungs- und Vertragsdaten |

---

## 7. Speicherdauer

7.1 **Grundsatz.** Personenbezogene Daten speichern wir nur so lange, wie es für
den jeweiligen Zweck erforderlich ist oder eine gesetzliche Aufbewahrungspflicht
besteht. Stammdaten des Kundenkontos speichern wir, solange das Konto besteht.

7.2 **Buchungen, Bestellungen und Rechnungen** bewahren wir für die Dauer der
gesetzlichen Aufbewahrungsfristen auf, derzeit zehn Jahre für Bücher und
Aufzeichnungen, dazu gehören die Buchungen zum Kundenkonto, und acht Jahre für
Rechnungen, Bestelldaten und andere Buchungsbelege (§ 147 AO, § 257 HGB, § 14b
UStG), jeweils ab dem Ende des Kalenderjahres, in dem sie entstanden sind.
Länger bewahren wir sie nur auf, soweit und solange sie für ein noch nicht
abgeschlossenes Steuerverfahren von Bedeutung sind. Rechtsgrundlage ist Art. 6
Abs. 1 lit. c DSGVO. Rechnungen erstellt und speichert unser
Zahlungsdienstleister (Ziffer 5) in unserem Auftrag; eine Kopie jeder Rechnung
und Gutschrift bewahren wir selbst auf dem Hub auf.

7.2a **Nach dem Löschen eines Kundenkontos** bleiben nur die Daten nach den
Ziffern 7.2 und 7.2b erhalten, samt den Angaben, die sie einem Kunden zuordnen
(Name, Firma, Anschrift, E-Mail-Adresse). Sie sind gesperrt: Wir verwenden sie
ausschließlich für die Aufbewahrung, für die sie bestimmt sind (Art. 18 DSGVO).

7.2b **Nachweise über die Zustimmung** zu Vertragsbedingungen (Dokument,
Fassung, Zeitpunkt, Konto) bewahren wir für die Dauer des Vertrags auf und
danach drei Jahre, gerechnet ab dem Ende des Kalenderjahres, in dem die
Zustimmung durch eine neuere abgelöst oder das Kundenkonto gelöscht wurde. Das
entspricht der regelmäßigen Verjährungsfrist (§§ 195, 199 BGB). Werden Ansprüche
geltend gemacht, bewahren wir sie bis zu deren Erledigung auf, längstens zehn
Jahre. Rechtsgrundlage ist Art. 6 Abs. 1 lit. f DSGVO; unser berechtigtes
Interesse liegt im Nachweis des Vertragsinhalts.

7.3 Diagnosepakete werden nach Ziffer 4.5 gelöscht.

7.4 Die Angaben zu einem Gateway nach Ziffer 3.1 speichern wir, solange es mit
dem Hub verbunden ist. Trennt der Kunde die Anbindung, löschen wir sie zwölf
Monate danach; bei einem gesperrten Gateway, sobald die Sperre nicht mehr
erforderlich ist. Die Einrichtungsdaten nach Ziffer 3.5 löschen wir abweichend
davon sofort, wenn der Kunde die Funktion ausschaltet oder die Anbindung trennt.

7.5 **Protokoll der Handlungen im Hub.** Handlungen im Hub (zum Beispiel
Bestellungen, Freigaben, Änderungen am Konto und der Versand von E-Mails an den
Kunden) halten wir in einem Protokoll fest, teilweise mit IP-Adresse. Einträge
löschen wir nach 365 Tagen. Einträge zu Zahlungen, Zertifikaten und Lizenzen
gehören zu den Unterlagen nach Ziffer 7.2 und werden so lange aufbewahrt wie
diese. IP-Adressen löschen wir in allen Einträgen nach 90 Tagen; bis dahin
dienen sie dazu, unbefugte Zugriffe zu erkennen (Art. 6 Abs. 1 lit. f DSGVO).

7.6 **Technische Protokolldateien.** Zum Betrieb und zur Fehlersuche führt der
Hub technische Protokolldateien. Sie enthalten Zeitpunkt und Ergebnis
technischer Vorgänge, dabei auch E-Mail-Adressen und Bestellnummern sowie bei
abgewiesenen Anmeldungen die IP-Adresse. Inhalte von E-Mails enthalten sie
nicht. Wir löschen sie nach 30 Tagen (Art. 6 Abs. 1 lit. f DSGVO).

---

## 8. Rechte der betroffenen Personen

8.1 Sie haben das Recht auf **Auskunft** über die zu Ihrer Person gespeicherten
Daten (Art. 15 DSGVO), auf **Berichtigung** unrichtiger Daten (Art. 16 DSGVO),
auf **Löschung** (Art. 17 DSGVO), auf **Einschränkung der Verarbeitung**
(Art. 18 DSGVO) sowie auf **Datenübertragbarkeit** (Art. 20 DSGVO).

8.2 Soweit wir Daten auf Grundlage von Art. 6 Abs. 1 lit. f DSGVO verarbeiten,
haben Sie das Recht, aus Gründen, die sich aus Ihrer besonderen Situation
ergeben, **Widerspruch** einzulegen (Art. 21 DSGVO).

8.3 Eine erteilte **Einwilligung** können Sie jederzeit mit Wirkung für die
Zukunft widerrufen. Die Rechtmäßigkeit der bis dahin erfolgten Verarbeitung
bleibt unberührt.

8.4 Sie haben das Recht auf **Beschwerde bei einer Aufsichtsbehörde**,
insbesondere in dem Mitgliedstaat Ihres gewöhnlichen Aufenthalts, Ihres
Arbeitsplatzes oder des Orts des mutmaßlichen Verstoßes. Für uns zuständig ist
die Landesbeauftragte für Datenschutz und Informationsfreiheit
Nordrhein-Westfalen.

8.5 Betroffene Personen, deren Daten über ein Diagnosepaket nach Ziffer 4.5 zu
uns gelangt sind, wenden sich bitte vorrangig an den jeweiligen Kunden als
Verantwortlichen; wir unterstützen diesen bei der Beantwortung.

---

## 9. Änderungen dieser Erklärung

Wir passen diese Erklärung an, wenn sich die beschriebenen Verarbeitungen
ändern. Die jeweils geltende Fassung ist über den Hub sowie in der
Gateway-Oberfläche unter „Rechtliche Dokumente" abrufbar. Ein verbundenes
Gateway holt eine neue Fassung von selbst vom Hub. Maßgeblich ist die oben
genannte Version.

---

*Version 1.11 — 2. Januar 2027*
