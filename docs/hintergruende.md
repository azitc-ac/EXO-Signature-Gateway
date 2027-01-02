# Hintergründe zur Oberfläche

Die Hinweise in der Oberfläche sind kurz gehalten. Hier steht die Langfassung. Jede Überschrift gehört zu einem „Mehr dazu“-Link in der Oberfläche (geprüft in `tests/test_hinweise_kurz.py`).

## Name und Prefix der EXO-Objekte

Präfix für die Objekte, die das Gateway in Exchange anlegt (Connectors, Transportregeln, Verteilerlisten). Vorhandene Objekte benennt es nicht um: Nach einer Änderung legt „Connector neu einrichten“ neue unter dem neuen Namen an, die Regel zunächst ausgeschaltet und mit leerer Verteilerliste, und die alten bleiben stehen. Setz den Namen deshalb vor der Einrichtung und ändere ihn auf einer laufenden Anlage besser nicht. Findet das Gateway seine Regel unter dem eingestellten Namen nicht, erscheint eine dringende Aufgabe. Sie nennt den Namen, unter dem die Objekte in Exchange stehen. Der Name steht auch in den Outlook-Add-ins und der Teams-App: Nach einer Änderung erscheint die Aufgabe, beide Add-ins im Admin Center und die Teams-App im Katalog zu aktualisieren (danach bis zu 72 Stunden Verteilung).

## Hosts-Einträge

Löst Namen im Gateway auf eine feste Adresse auf, vor dem DNS — wie die hosts-Datei. Gedacht für ein Ziel, dessen Name nur öffentlich auflöst (etwa der Exchange-Server on-prem für den Notbetrieb): Mit einem Eintrag geht die Verbindung direkt zur internen Adresse, und die Zertifikatsprüfung bleibt beim Namen. Gilt für alle Verbindungen des Gateways (Weiterleitungsziele, Domänencontroller, Graph …), nicht für den Direktversand. Wirkt sofort; jede erste Nutzung steht im Protokoll.

## Gemischte Empfänger: vollständige Liste oder getrennte Zustellung

**Vollständige Empfängerliste**: Der interne Empfänger bekommt genau **eine** signierte Kopie, in deren Kopfzeile *alle* Empfänger (auch die externen) stehen — Antworten-an-Alle erreicht damit den ganzen Verteiler. Weil das Gateway dafür kurz abwartet, ob die zusammengehörige externe Teilnachricht eintrifft, kann diese Kopie **wenige Sekunden später** ankommen. Kein Duplikat, kein Verlust.

**Getrennte Zustellung**: Jede Teilnachricht geht sofort nur an ihre eigenen Empfänger. Am schnellsten, aber in der Kopfzeile der internen Kopie fehlen die externen Empfänger — Antworten-an-Alle ist dort **unvollständig**.

**Blindkopie:** Exchange übergibt jede Blindkopie als eigenen Teil der Mail. Das Gateway merkt sich, für wen Exchange die Mail schon angenommen hat, und stellt jeden Teil nur noch an die übrigen Empfänger zu. In den Kopfzeilen steht eine Blindkopie nie.

**Verteiler, bekannte Grenze:** Hat ein Verteiler interne und externe Mitglieder, kann ein Mitglied die Mail in den Modi Graph und Graph++ (dort nur, wenn Port 587 nicht zustellen kann) doppelt bekommen. Das Gateway sieht nicht, wen Exchange über den Verteiler schon beliefert hat, und stellt im Zweifel zu, statt eine Mail zu verlieren.

## Grenzen des Graph-Wegs für eingehende Post

Bekannte Grenzen des Graph-Wegs: Verschlüsselte oder signierte Einladungen externer Absender kommen über diesen Weg als `.ics`-Anlage an, und die Original-Kopfzeilen stehen nicht in der Nachricht. Mails, die noch verschlüsselt oder signiert sind (etwa ohne Schlüssel im Gateway), gehen weiter per IMAP — Graph kann sie nicht abbilden. In den Modi SMTP und Graph-only hat die Einstellung keine Wirkung.

## Zugriff der App einschränken

Anwendungsrechte wie `Mail.ReadWrite` gelten bei Microsoft für jedes Postfach im Tenant. *Einrichtung → Zugriff der App auf Postfächer → Zugriff einschränken* begrenzt sie auf die Postfächer, die das Gateway braucht: die aktivierten sowie jene für Benachrichtigungen, Sende-Identitäten, DMARC-Berichte, die Probe des Direktversands und den Notbetrieb. Das Gateway legt dafür in Exchange Online an:

- die Sicherheitsgruppe „<Name des Gateways> - App Scope“, aus den Adresslisten ausgeblendet,
- eine ApplicationAccessPolicy (`RestrictAccess`) für die Gateway-App,
- einen Verwaltungsbereich mit den Rollen `Application Mail.Send` und `Application Mail.ReadWrite`. Postfächer mit Copilot- oder Defender-Lizenz richten sich nach diesen Rollen statt nach der Policy.

Das Gateway zieht die Gruppe nach, wenn sich die Postfächer ändern, und prüft sie alle sechs Stunden. Weicht der Tenant ab, erscheint eine Aufgabe. „Einschränkung aufheben“ entfernt Policy, Rollen und Verwaltungsbereich; die Gruppe bleibt und hat ohne Policy keine Wirkung. Regeln für dieselbe App, die jemand anderes angelegt hat, rührt das Gateway nicht an.

Liest das Gateway DMARC-Berichte aus einer Microsoft-365-Gruppe, braucht es bei eingeschränktem Zugriff eine eigene Lese-App: einmal *Einrichtung → Fehlende Berechtigungen erteilen*.

## Unzustellbar mit 550 5.7.708

Kommt eine Mail nach außen mit `550 5.7.708` (*Access denied, traffic not accepted from this IP*) zurück, hat Microsoft den Versand gesperrt, nicht das Gateway und nicht der Empfänger. Als Grund nennt Microsoft, dass der größte Teil der Post des Tenants als verdächtig eingestuft wurde ([Unzustellbarkeitsmeldungen in Exchange Online](https://learn.microsoft.com/en-us/exchange/mail-flow-best-practices/non-delivery-reports-in-exchange-online/non-delivery-reports-in-exchange-online)). Das Gateway erfährt davon nichts: Exchange nimmt die Mail an und schickt die Meldung erst danach an den Absender.

- Prüfe zuerst, ob ein Konto übernommen wurde oder ein Gerät ungebremst über euren Tenant sendet, und stelle das ab.
- Danach hebt nur Microsoft die Sperre auf: Supportfall im Microsoft 365 Admin Center mit der vollständigen Unzustellbarkeitsmeldung.

## Rang der Gateway-Regeln

Die Routing-Regeln des Gateways stehen auf Rang 0, also vor allen anderen Transportregeln. Exchange wertet Regeln nach Rang aus.
Trifft eine aktive Regel mit „Weitere Regeln nicht verarbeiten“ zu, prüft Exchange keine Regel mit höherem Rang mehr. Stünde eine
solche Regel vor der des Gateways, ginge die Post, auf die sie zutrifft, ohne Signatur hinaus, aus S/MIME-Postfächern
unverschlüsselt. Bei den eingehenden S/MIME-Regeln bliebe Post verschlüsselt und das Absenderzertifikat unbekannt.

Eine später angelegte Regel kann trotzdem davor rücken, etwa über *Nach oben* im Exchange Admin Center. Das Gateway liest die
Regeln deshalb beim Start einer neuen Fassung, nach der Einrichtung des Connectors, mit „Regeln prüfen“ und einmal am Tag.
Steht eine fremde aktive Regel mit „Weitere Regeln nicht verarbeiten“ vor einer seiner Regeln, zeigt es die Aufgabe „Fremde
Transportregel steht vor den Gateway-Regeln“ mit den Namen. Regeln, die ausgeschaltet sind oder im Testmodus laufen, zählen nicht.
Lassen sich die Regeln nicht lesen, ist der Punkt in der Abnahme „unbekannt“, nie „in Ordnung“.

## Sende-Identitäten über Graph

Standardmäßig **an**. Ausschalten nur, wenn Graph für Sende-Identitäten dauerhaft nicht geht: Dann folgt auch Identitätspost dem allgemeinen Rückweg (im SMTP-Modus über den Smarthost) — und die Absenderdomäne braucht die Gateway-IP im SPF-Eintrag, sonst droht SPF-Fail. Scheitert Graph im Einzelfall (etwa bevor die Sende-Umfang-Änderung propagiert ist), fällt die Zustellung ohnehin automatisch auf den allgemeinen Rückweg zurück.

## Zweite Anwendung für die SMTP-Einlieferung

Normalerweise leer lassen — dann meldet sich das Gateway mit seiner Hauptanwendung an. Nur nötig, wenn diese die Berechtigung `SMTP.SendAsApp` nicht führt und dafür eine zweite Registrierung angelegt wurde. Ist beides vorhanden, wird zuerst die Hauptanwendung versucht und die hier eingetragene als Ausweichweg.

## Eingehende Post externer Absender über Port 587

Betrifft **eingehende** Nachrichten von Absendern ausserhalb des Tenants, die Graph nicht zustellen kann. Weil eine Anmeldung einen passenden Absenderkopf verlangt, wird die Nachricht dann **umgeschrieben**: Als Absender erscheint dieses Postfach, die echte Adresse bleibt nur in der Antwortadresse erhalten.

Bleibt das Feld leer, entfällt der Weg ersatzlos — die betroffene Nachricht wird nicht zugestellt. Im Modus **Graph++** ist das der Regelfall und unbedenklich, weil dort intern per IMAP zugestellt wird.

## Absenderprüfung: Adresse oder Zertifikat

Exchange Online legt beim Einliefern ein Zertifikat auf `mail.protection.outlook.com` vor — dasselbe, an dem ein Exchange vor Ort im Hybrid-Betrieb Exchange Online erkennt. *Adresse oder Zertifikat* nimmt Post an, wenn eines davon passt; damit läuft das Gateway auch hinter einer Firewall, die die Absenderadresse umschreibt. Das Zertifikat wird dabei nur angefordert, wenn die Adresse nicht reicht. *Adresse und Zertifikat* verlangt beides. Die Tenant-Kennung wird in jeder Stufe geprüft.

## Firewall mit Source-NAT (PROXY-Protokoll)

Läuft das Gateway hinter einer Firewall, die bei Port 25 die Absenderadresse auf ihre eigene umschreibt (Source-NAT), sieht es Exchange Online nur als diese Adresse und weist ab. Unterstützt die Firewall das PROXY-Protokoll (v1 oder v2), trage hier ihre interne Adresse ein und schalte es dort für die Weiterleitung an Port 25 ein. Das Gateway prüft dann die mitgelieferte Ursprungsadresse. Von hier eingetragenen Adressen muss der Vorspann kommen, sonst wird die Verbindung geschlossen. Andere Geräte sind nicht betroffen. Leer lassen, wenn die Firewall die Absenderadresse nicht ändert. Kann die Firewall kein PROXY-Protokoll: ihre Adresse unter SMTP-Relay mit der Rolle „vorgelagertes Gateway“ eintragen, nicht als gewöhnliches Gerät.

## Zustellweg der Bestätigungsmail an die CA

**Automatisch**: sendet über denselben Weg wie jede andere ausgehende Mail (Einstellung `REINJECT_MODE`) — im SMTP-Modus über den EXO-Smarthost (Port 25 oder der eingestellte), im Graph-Modus per Graph `sendMail`. In beiden Fällen läuft die Mail durch Exchange und ist damit SPF/DKIM-authentifiziert.

**Graph API erzwingen**: `sendMail` → Exchange → Transport-Connector → Gateway → MX der CA, unabhängig von `REINJECT_MODE`.

**Debug: Direktversand**: DNS-MX-Auflösung, direkt zum MX der CA auf Port 25, komplett an Exchange vorbei. Nur zu Diagnosezwecken. Die CA lehnt solche Post in der Regel als nicht authentifiziert ab, weil sie nicht über den SPF/DKIM-autorisierten Exchange-Absender läuft.

## Zustimmungsseite bei der Einrichtung

Microsoft zeigt nach der Anmeldung eine Zustimmungsseite mit diesen **delegierten** Rechten. Sie gelten nur zusammen mit deinem Konto und nur so weit, wie deine eigene Rolle reicht. Den Haken *„Im Namen Ihrer Organisation zustimmen“* brauchst du dafür nicht: Ohne ihn gilt die Zustimmung nur für dein Konto, und das genügt für die Einrichtung.

## Update und Versionswahl

Lädt das fertige, signierte Abbild der neuen Version und startet den Container damit neu; nur wenn es keines gibt, baut der Update-Dienst es aus dem Quelltext. Voraussetzung: der Update-Dienst (`exo-gateway-updater.service`) muss auf dem Host laufen (Einrichtung → Update-Dienst). Im Kanal „Stabil“ lässt sich gezielt eine neuere Version wählen. Läuft eine Beta, die neuer ist als die letzte stabile Version, geht es damit auch auf diese zurück. Die Einstellungen bleiben dabei unverändert.

**Updates holen von** (erweiterte Einstellungen): „Automatisch“ nimmt GitHub und nur dann unsere Webseite exogateway.zarenko.net, wenn GitHub nicht antwortet. Liefert GitHub etwas, das die Prüfung nicht besteht, wechselt das Gateway nicht, sondern meldet es. „GitHub“ und „Webseite“ nehmen nur diese eine Quelle. Auf der Webseite liegt je Kanal eine signierte Liste mit der neuesten Version; sie nennt Adresse, Größe und Prüfsumme des Pakets mit dem fertigen Abbild. Das Gateway prüft die Signatur mit dem Schlüssel, den es schon hat, und nimmt nie eine ältere Version als die laufende. Der Host braucht dafür kurz rund das Siebenfache der Paketgröße an freiem Speicherplatz (bei 280 MB etwa 2 GB) und ausgehend Port 443.

**Immer auf diesem Rechner bauen** (erweiterte Einstellungen): Der Update-Dienst lädt dann nie ein fertiges Abbild, sondern baut jede Version aus dem Quelltext. Das dauert länger und braucht mehr Speicher auf dem Host. Im Kanal „Stabil“ ändert sich sonst nichts. Im Kanal „Beta“ kommt damit der neueste Stand, auch wenn seine automatischen Prüfungen noch laufen oder gar nicht laufen; ohne den Haken wartet Beta auf den nächsten geprüften Stand.

Startet die neue Version nicht gesund, holt der Update-Dienst die vorige von selbst zurück und nennt den Grund. Einstellungen und Daten fasst er dabei nicht an. War das Gateway schon vorher nicht gesund, bleibt die neue Version stehen, damit ein Update auch reparieren kann.

## Komponenten: Ist und Soll

Unter *Betrieb → Updates → Komponenten* steht je Bestandteil, welche Fassung läuft (Ist) und welche die neueste derselben Linie ist (Soll). Für Python-Pakete unter 1.0 ist die Linie die Nebenversion. Eine neuere Linie, die das Gateway noch nicht übernommen hat, steht ruhig bei den Einzelheiten und ändert den Zustand nicht.

Das Soll fragt das Gateway einmal am Tag ab, aber nur, wenn **„Nach Updates sehen“** an ist. Ist es aus, fragt es nur auf den Knopf **Soll jetzt abfragen**. Ein Soll, das älter als drei Tage ist, gilt als „unbekannt“. Die Abfragen sind Lesezugriffe auf öffentliche Verzeichnisse, es gehen weder Fassung noch Kennung oder Größe der Installation hinaus. Ausgehend, Port 443:

| Ziel | wofür |
|---|---|
| `hub.docker.com`, `auth.docker.io`, `registry-1.docker.io` | Python-Fassungen der Linie und aktueller Stand der Basisabbilder |
| `api.github.com` | PowerShell-Fassungen |
| `www.powershellgallery.com` | Modul ExchangeOnlineManagement |
| `pypi.org` | Python-Pakete |
| `qa.debian.org` | OpenSSL-Paket von Debian |
| `dl-cdn.alpinelinux.org` | Alpine und Postfix des Versand-Containers |

Die Angaben zum Host (veraltete Pakete, automatische Updates, Neustart) liefert der Update-Dienst aus den Paketlisten des Hosts. Dafür geht das Gateway nicht nach außen, und der Dienst spielt dabei nichts ein.

## Neustart des Hosts

Debian installiert Sicherheitsupdates von selbst, wenn die automatischen Updates eingeschaltet sind. Manche davon, etwa ein neuer Kernel oder `dbus`, wirken erst nach einem Neustart des Hosts: Installiert sind sie dann schon, es läuft aber noch die vorige Fassung. Verlangt das Betriebssystem ihn, steht das unter *Einstellungen → Betrieb* bei „Gateway aktualisieren“, daneben der Knopf „Host neu starten“. Er startet den ganzen Rechner neu, auch andere Programme darauf. Ausgeführt wird er vom Update-Dienst auf dem Host. Dieser prüft vorher selbst, ob das Betriebssystem den Neustart noch verlangt, und lehnt ihn sonst ab. Während eines Updates oder Backups ist der Knopf gesperrt.

Exchange Online stellt Mails während des Neustarts verzögert zu. Geräte am SMTP-Relay erreichen das Gateway in dieser Zeit nicht.

## Backup: Geheimnisse im Archiv

**Vertraulich:** Das Archiv enthält alle Geheimnisse des Gateways — die Anmeldedaten der App, das Anmeldezertifikat, die ACME-Kontoschlüssel und die S/MIME-Privatschlüssel samt ihrem Passwort. Mit Key Vault im Modus „Mit Sicherung“ gilt das ebenso: Dort bleibt eine lokale Rückfallkopie jedes Schlüssels. Bewahre das Archiv so sicher auf wie die Schlüssel selbst, also nicht in einem geteilten Ordner oder Postfach.

## DMARC-Berichte

Empfänger wie Google, Microsoft oder Yahoo schicken täglich Sammelberichte darüber, ob Post im Namen deiner Domänen SPF, DKIM und DMARC bestanden hat. Sie gehen an die `rua=`-Adresse deines DMARC-Eintrags. Das Gateway liest sie von dort (nur lesend, alle sechs Stunden), wertet sie aus und meldet neue Befunde.

## DMARC: Postfach für die Berichte

Die Adresse aus `rua=mailto:…`. Ein Postfach (auch ein geteiltes) liest das Gateway mit seinen vorhandenen Rechten. Für eine Microsoft-365-Gruppe braucht es zusätzlich `Group-Conversation.Read.All` — bei aktiver Postfach-Eingrenzung an einer eigenen DMARC-Lese-App, die „Fehlende Berechtigungen erteilen“ anlegt. Leer = Auswertung aus.

## Kampagnen und Banner

Eine Kampagne zeigt ein **Banner** für einen **Zeitraum**, optional nur einer **Zielgruppe**. Ist zum Sendezeitpunkt eine passende Kampagne aktiv, gewinnt ihr Banner über das sonst zugewiesene. Ohne aktive Kampagne bleibt alles wie eingestellt — kein Eingriff in den Mailfluss, nur der Banner-Teil der Signatur. Unter **Übernahme erzwingen für** legst du fest, welche Postfächer den Banner der Kampagne bekommen — je nachdem, welchen Banner sie sonst hätten. Kampagnen gelten für Mails, unter die das Gateway einen Banner setzt — **nicht für Abwesenheitsnotizen**: Die Notiz behält den regulären Banner des Postfachs.

## Antwort-Signatur

**Antwort-Signatur:** Antwortet ein Absender in einem Thread, in dem er *schon geschrieben* hat (ab der 2. eigenen Mail), wird nicht erneut der volle Block angehängt — sondern die hier/pro Postfach gewählte Antwort-Signatur (oder nichts bei „— keine —"). Neue Mails und die *erste* Antwort bekommen weiter die Standardsignatur.

## Rechtliche Seiten im App-Paket

Erscheinen im App-Paket für Outlook/Teams. Trag die Seiten deiner Organisation ein (nur https). Ohne Eintrag zeigen sie auf die öffentliche Seite /self/rechtliches. Nach einer Änderung das App-Paket neu herunterladen (*Einstellungen → Einrichtung → Outlook Add-in → App-Paket herunterladen*) und unter Integrierte Apps hochladen.

## Self-Service: wer Vorlagen wählen darf

Mitglieder der angehakten Gruppen wählen im Self-Service ihre Vorlagen selbst, alle anderen nur an/aus/Zeitraum — welche Kategorien, legen die Schalter darunter fest. Einzelne Postfächer lassen sich über das Feld `self_templates` im Postfach-Eintrag freischalten. Banner, Disclaimer und Add-in-Auswahl sind dort nie wählbar, ebenso eine festgelegte Vorlage (siehe oben).

## Notbetrieb: Berechtigungen im Abbild

Abbild von Vollzugriff, „Senden als“ und „Senden im Auftrag“ aus Exchange, täglich erneuert. Im Störfall gilt der zuletzt gesehene Stand. Postfächer, auf die ein aktiviertes Postfach Vollzugriff hat, kommen mit in die Kopie. Gruppen werden eine Ebene tief aufgelöst. Mitgelesen werden Verteiler, Microsoft-365-Gruppen und externe Benutzer: Post an sie stellt das Gateway im Notfall den Mitgliedern bzw. an die externe Adresse zu.

## Notbetrieb: Annahme von Post aus dem Internet

Solange der Notfall ausgerufen ist, nimmt das Gateway Post aus dem Internet an — nur für Postfächer des eigenen Tenants, alles andere wird schon beim Empfänger abgewiesen (kein offenes Relay). Damit sie ankommt, zeigt der MX der Domäne auf das Gateway und die Firewall lässt Port 25 aus dem Internet durch; beides ist im Normalbetrieb nicht so und wird nach der Störung zurückgestellt. Geprüft werden SPF, DKIM und DMARC: abweisen, was die Absenderdomäne so verlangt oder sich als eigene Domäne ausgibt, Zweifelhaftes in Junk-E-Mail. Noch ohne Inhaltsfilter.

## Notbetrieb: Postfächer auf Exchange vor Ort

Liegen Postfächer noch auf einem eigenen Exchange-Server (gemeinsamer Namensraum: Exchange Online führt sie als externe Benutzer mit eigener Adresse), leitet Exchange Online deren Post im Normalbetrieb dorthin. Im Notfall übernimmt das Gateway — über einen Zielserver aus Einstellungen → Mailfluss. Weitergeleitet wird nur, was im Abbild als On-Prem-Postfach steht, nie eine ganze Domäne. Gibt es für die Domäne schon eine Route auf einen Zielserver, gilt diese. Ohne Ziel weist das Gateway solche Post im Notfall ab bzw. legt sie in die Warteschlange; nach der Störung stellt Exchange sie zu.

## Notbetrieb: zwei Firmen in einem Tenant

Synchronisieren zwei getrennte Active Directorys in denselben Microsoft-365-Tenant, legst du die zweite Firma unter *Notbetrieb → Anmeldung im Notbetrieb → „Weitere Firma mit eigenem Active Directory“* an. Jede bekommt eigene Domänencontroller, eine eigene Basis-DN und ein eigenes Ziel für Postfächer auf dem lokalen Exchange. Eine Vertrauensstellung zwischen den Verzeichnissen ist nicht nötig.

Vor jeder Anmeldung bestimmt das Gateway, zu welcher Firma das Konto gehört. Bei einer E-Mail-Adresse nimmt es die Angabe aus Entra, die es einmal am Tag liest. Bei `DOMÄNE\name` zählen die eingetragenen Domänennamen. Gefragt wird nur das Verzeichnis dieser Firma. Ist die Zuordnung nicht eindeutig, wird kein Kennwort gesendet. Bei einem Namen ohne Domäne bekommt die Person einen Hinweis, bei einer unbekannten oder mehrdeutigen Adresse dieselbe Meldung wie bei einem falschen Kennwort.

Nach der Anmeldung muss die Kennung (SID) des Kontos zu der passen, die Entra für das Postfach kennt. Eine Adresse, die jemand im Active Directory der anderen Firma einträgt, öffnet deshalb kein fremdes Postfach. Das gilt auch mit nur einer Firma: Kennt Entra das angemeldete Konto, öffnet das Gateway das Postfach, das Entra dazu nennt, nicht das aus dem Feld `mail` im Active Directory.

Die Bereitschaft nennt AD-Domänen, zu denen kein Verzeichnis eingetragen ist, und prüft jeden Domänencontroller.

## Notbetrieb: Weg prüfen

„Weg prüfen“ verbindet sich mit jedem lokalen Zielserver wie die Zustellung und fragt für ein Postfach je Ziel bis zum Empfänger (RCPT) — ohne etwas zu senden. Das Ergebnis zählt zur Bereitschaft. Löst der Name des Ziels nur öffentlich auf, ginge die Post im Notfall über den Internetanschluss zurück ins eigene Netz — ein Eintrag unter Einstellungen → Mailfluss → Hosts-Einträge führt sie direkt hin, die Zertifikatsprüfung bleibt beim Namen.

## Notbetrieb: Edge-App per Richtlinie installieren

Die Edge-Richtlinie *Configure list of force-installed Web Apps* (`WebAppInstallForceList`) installiert die App still bei allen Nutzern, mit Eintrag im Startmenü und Verknüpfung auf dem Desktop. In Edge können die Nutzer sie nicht deinstallieren. Lass die Richtlinie dauerhaft stehen: Fällt sie weg, entfernt Edge die App beim nächsten Laden der Richtlinien von selbst. Wert der Richtlinie:

## Notbetrieb: Edge-Richtlinie verteilen

Gruppenrichtlinie: *Computer- bzw. Benutzerkonfiguration → Administrative Vorlagen → Microsoft Edge → Configure list of force-installed Web Apps* (Vorlage `MSEdge.admx`), Wert wie oben. Ohne Vorlage: Registrierung `HKLM\SOFTWARE\Policies\Microsoft\Edge`, Wert `WebAppInstallForceList` (REG_SZ). Intune: *Geräte → Konfiguration → Erstellen → Einstellungskatalog*, Kategorie *Microsoft Edge*, Einstellung *Configure list of force-installed Web Apps*, Wert wie oben. Ohne Richtlinie: In Edge auf das App-Symbol in der Adressleiste → „Installieren“. Die Edge-App hängt an nichts von Microsoft 365 — sie ist der robuste Weg.

## Notbetrieb: Teams-App und Edge-App

Die Teams-App „Notfall-Mail“ zeigt dieselbe Seite als Reiter in Teams — bequem im Alltag und bei einem Ausfall nur von Exchange Online. Sie braucht aber Teams und damit die Microsoft-Anmeldung: Fällt Microsoft 365 oder Entra breiter aus, startet sie nicht. Verteile deshalb beide. Den zweiten Faktor richten die Nutzer aus dem Reiter heraus im Browser ein — die Microsoft-Anmeldung lässt sich in Teams nicht einbetten.

## Notbetrieb: Web-Link auf Mobilgeräten

Mit Intune: *Apps → All Apps → Create*, Typ „iOS/iPadOS web clip“ (mit „Full screen“: Yes), „Windows web link“ oder für Android Enterprise ein Web-Link über Managed Google Play; App URL wie oben. Weise ihn als *Available* zu: Als *Required* zugewiesene Web-Clips lassen sich auf iOS nur über die Zuweisung *Uninstall* wieder entfernen. „Require a managed browser“ öffnet den Link in Microsoft Edge — nur nötig, wenn eure App-Schutzrichtlinien das verlangen.

## SMTP-Relay und Einlieferung

Hier geht es um SMTP-Relay und SMTP-Einlieferung allgemein. Lässt Geräte und Anwendungen im eigenen Netz — Drucker, Scanner, Fachanwendungen — ihre E-Mails über das Gateway versenden, so wie über einen lokalen Exchange-Server. Nur eingetragene Geräte bzw. angemeldete Sende-Identitäten dürfen einliefern, alle anderen werden abgewiesen. Die **IP-Geräteliste** (unten) setzt den Rückweg „SMTP Port 25" voraus; die authentifizierte Einlieferung über **Port 587** (Sende-Identitäten) läuft auch in den Graph-Modi — dann stellt das Gateway per Graph zu.

## Sende-Identität: Login und Postfach

Der **Login** ist der EXO-Alias; mit der **Domäne** ergibt er die Adresse der Shared Mailbox (`login@domäne`). Diese wird beim Anlegen automatisch in Exchange erzeugt (unlizenziert) und ist zugleich Absender und Antwort-Postfach. Ohne den Haken **auch extern senden** darf die Identität nur an Empfänger im eigenen Tenant zustellen (Vorgabe).

## Sende-Identität: TLS bei der Anmeldung

Der Submission-Port 587 läuft mit TLS (STARTTLS); dafür braucht das Gateway ein Zertifikat. Je Identität gibt es den Haken **TLS erforderlich**, ab Werk an. Eine Identität, bei der er fehlt (älter als dieser Haken), verlangt TLS ebenfalls. Mit dem Haken weist das Gateway eine Anmeldung ohne TLS ab (535), auch wenn das Kennwort stimmt. Wählst du ihn ab, darf sich diese Identität ohne TLS anmelden, etwa ein alter Drucker, der kein STARTTLS kann. Dann geht das Kennwort im Klartext durchs Netz, und es kann dort mitgelesen werden: Wähle den Haken nur für das eine Gerät ab, das es nicht anders kann, und nutze für diese Identität ein eigenes Kennwort. Die Prüfung findet nach dem Senden des Kennworts statt; die Abweisung und jede ohne TLS eingelieferte Mail stehen im Protokoll („TLS: NEIN“).

## Verteilerliste: Mail von außerhalb annehmen

Exchange lässt an Verteilerlisten sonst nur angemeldete Absender zu und weist alles andere ab, ohne dass der Absender einen Fehler sieht — er bekommt eine Annahmebestätigung, die Liste erhält nichts. Nötig, wenn ein externer Dienst an die Liste schreibt, etwa für die Bestätigungsmails des Lizenz-Hubs. Bei neuen Listen ist der Haken von Anfang an gesetzt.

Ohne den Haken gehen Benachrichtigungen im Modus SMTP direkt an die eingetragenen Empfänger, weil Exchange auch das Gateway dort nicht als internen Absender ansieht. Wer nur in Exchange in die Liste eingetragen ist, bekommt sie dann nicht.

## Zertifikatserneuerung: Ankündigung

Das Gateway kündigt die Bestellung 14 Tage vorher an. Bestellt wird 14 Tage vor dem Ablauf, einstellbar unter Einstellungen → S/MIME. Die Ankündigung geht an die Verwaltung, wenn der Postfachinhaber eingewilligt hat, dass für ihn bestellt wird — sonst an ihn selbst (unter „Nachrichten an Postfachinhaber“). Ausgeschaltet wird trotzdem verlängert, nur ohne Ankündigung.

## Nachrichten an Postfachinhaber

Betrifft **nicht** die Verwaltung, sondern die Postfachinhaber selbst: „Zustimmung erforderlich: …“ vor einer Bestellung und „✓ Deine Mails sind jetzt digital signiert“, sobald das Zertifikat eingerichtet ist. Wortlaut beider Nachrichten unter Vorlagen anpassbar.

Unter *Einstellungen → IT-Kontakt für Mitarbeiter* trägst du ein, wie deine Mitarbeiter euch erreichen, etwa „Helpdesk, Durchwahl 100“. Der Kontakt steht dann in der Fußzeile dieser und aller anderen Mails, die das Gateway aus Vorlagen an Mitarbeiter schickt. Mails an externe Portal-Empfänger enthalten ihn nicht, ebenso „Antwort von …“: Diese Mail beantworten Mitarbeiter nach außen, der Kontakt stünde sonst im Zitat.

Der Schalter betrifft nur die Mails zum Stand des Zertifikats. Die Bitte um Zustimmung geht immer hinaus, ohne sie wird nicht bestellt.

## Hybrid-Nutzer

Nutzer, deren Postfach noch in der lokalen Exchange-Organisation liegt, erscheinen in der Postfachliste und lassen sich für Signatur, Banner und Disclaimer aktivieren. Aktivierte Hybrid-Nutzer kommen in die Verteilerliste des Gateways; ihre Post geht über den Smarthost an Exchange Online zurück. Das Outlook-Add-in ist für sie nicht verfügbar; Abwesenheit, Zertifikatsbezug über CASTLE (später auch über den Hub) und die Signatur in OWA (lokal) nur mit der Anbindung an Exchange lokal (erscheint unten, sobald der Haken gesetzt ist).

## Anbindung an Exchange lokal (EWS)

Optional. Damit verwaltet das Gateway Abwesenheit, Kalender-Automatik, Zertifikatsbezug und auf Wunsch die OWA-Signatur der Hybrid-Nutzer in der lokalen Exchange-Organisation (2016/2019/SE). Leer lassen = aus.

Lokal nötig: ein Dienstkonto mit `New-ManagementRoleAssignment -Role ApplicationImpersonation -User <Konto>`, empfohlen mit `-CustomRecipientWriteScope` auf die Hybrid-Nutzer; EWS mit NTLM erreichbar.

## Mehrere Exchange-Organisationen

Liegen die Hybrid-Nutzer eines Tenants in getrennten lokalen Exchange-Organisationen, lege unter *Einstellungen → Exchange lokal → Weitere Exchange-Organisation* für jede eine an. Wähle sie danach oben in der Karte aus und trage EWS-Adresse, Dienstkonto, Kennwort und bei Bedarf eigene CA und Zugriffsbereich ein. Rolle und Scope richtest du in jeder Organisation ein wie bei einer einzelnen.

Welches Postfach wohin gehört, stellst du nicht ein. Exchange Online nennt für jeden Hybrid-Nutzer eine Kennung (ExchangeGuid). Das Gateway fragt die Organisationen, welche ein Postfach mit genau dieser Kennung hat: im Verzeichnis, wenn ein Domänencontroller eingetragen ist, sonst per EWS. Die Adresse allein genügt nicht, denn dieselbe Adresse kann es in zwei Organisationen geben, zum Beispiel als altes Postfach nach einem Umzug.

- **Ohne Zuordnung kein Zugriff.** Weist keine Organisation das Postfach nach oder mehrere, liest und ändert das Gateway dort nichts. Die Karte nennt Postfach und Grund, und eine Aufgabe weist darauf hin.
- **Neues Postfach:** Ohne eingetragenen Domänencontroller gelingt die Zuordnung erst, wenn das Dienstkonto auf das Postfach zugreifen darf.
- **Umzug zwischen den Organisationen:** Das Gateway ordnet das Postfach beim nächsten Zugriff neu zu.
- **Entfernen:** Zugangsdaten und Zuordnungen werden gelöscht. Die Postfächer gehen danach an keine andere Organisation.
- Jede Organisation braucht einen eigenen Hostnamen in der EWS-Adresse.
- Die Post selbst ist nicht betroffen: Sie geht immer über Exchange Online zurück.

## Mehrere Firmen: Mails untereinander

Teilen sich mehrere Firmen einen Tenant, gelten Mails zwischen ihnen zunächst als intern. Unter *Einstellungen → Signatur → Mehrere Firmen in einem Tenant* trägst du je Firma ihre Mail-Domänen ein und wählst, ob ihre Post an die anderen als intern oder extern gilt.

„Extern“ heißt: Die Mail bekommt die normale Signatur samt Banner und Disclaimer statt der internen, und ein Wunsch nach Verschlüsselung wird wie bei Post nach außen behandelt, also mit dem Zertifikat des Empfängers, über das E-Mail-Portal oder mit einer Meldung an dich. Sobald ein Empfänger einer anderen Firma dabei ist, gilt das für die ganze Mail. Add-in und Gateway entscheiden gleich.

- Es zählt die Firma des Absenders. Beide Richtungen stellst du getrennt ein.
- Domänen ohne Firma gelten für alle als intern; die Karte nennt sie.
- Der Abwesenheitstext für Kollegen bleibt derselbe: Exchange Online behandelt alle Absender eines Tenants als intern.
- Am Zugang ändert sich nichts. Beide Firmen bleiben für das Gateway eigene Absender, Zustellung und Prüfungen sind unverändert.

## Anbindung an Exchange lokal: Einrichtung

Das Gateway legt im AD an, was es kann: Dienstkonto (auf Wunsch), Gruppe und das Recht, deren Mitglieder zu ändern. Scope und Rollenzuweisung brauchen die Exchange-Verwaltungsshell — die Befehle stehen unten zum Kopieren, danach „Prüfen“. Wer alles selbst ausführen will, nimmt die ganze Befehlsliste.

## OWA-Signatur für Hybrid-Nutzer

Das Gateway schreibt die Signatur jedes aktivierten Hybrid-Nutzers in seine OWA der lokalen Exchange; OWA fügt sie bei neuen Mails selbst ein. Antworten bleiben beim Gateway (volle oder Antwort-Signatur). Die Signatur trägt dieselbe Kennung wie die des Add-ins, das Gateway setzt deshalb keine zweite. Stündlich abgeglichen, geschrieben wird nur bei Änderung. Nach dem Ausschalten nimmt der nächste Abgleich die übertragene Signatur wieder heraus (eine inzwischen selbst gesetzte bleibt).

## EXO Signature HUB

EXO Signature HUB ist ein Dienst von Alexander Zarenko - IT Consulting und autorisierten Partnerunternehmen. Du kannst dein Gateway mit EXO Signature HUB verbinden und mit einem API-Key registrieren. Solltest du Support benötigen, kannst du darüber Diagnose Log-Bundles direkt (kostenlos) hochladen. Der Bezug von Zertifikaten kommerzieller Anbieter über EXO Signature HUB ist **in Vorbereitung**; er wird eine **kostenpflichtige** Zusatzfähigkeit.

## Zahlungsmittel und Rechnungen

Zertifikate kommerzieller Anbieter bezahlst du **bei der Bestellung**: Der Preis wird von der hinterlegten Karte eingezogen, bei einer Sammelbestellung in einer einzigen Abbuchung. Beim Hinterlegen der Karte wird nichts abgebucht. Kommt eine Bestellung nicht zustande, geht der Betrag auf dieselbe Karte zurück. Nimmt die Karte ihn nicht mehr an, nennst du unter *Einstellungen → Lizenz & Konto → Zahlungsmittel und Rechnungen* ein Bankkonto.

Die **Lizenz** ist ein Abo und wird direkt per Karte, SEPA-Lastschrift oder PayPal bezahlt, siehe Abschnitt „Lizenz" weiter unten.

## Zertifikatsbezug über den Hub

**In Vorbereitung, noch nicht allgemein verfügbar.** Bis dahin beziehst du Zertifikate über CASTLE oder dein eigenes DigiCert-Konto oder importierst vorhandene.

So ist es vorgesehen: S/MIME-Zertifikate über EXO Signature HUB beziehen — nutzt die **Anbindung oben** (keine zweite Registrierung). Der private Schlüssel wird immer lokal erzeugt und verlässt das Gateway nie. Die verfügbaren Zertifizierungsstellen samt Preis kommen dynamisch vom HUB und werden **pro Postfach im S/MIME-Tab** gewählt (dort erst, sobald hier eingerichtet).

## DigiCert mit eigenem CertCentral-Konto

Eingefroren: Es kommen keine neuen Funktionen dazu; Fehler- und Sicherheitskorrekturen bleiben. Alternative zum Zertifikatsbezug über den HUB (in Vorbereitung): Nutzt du dein **eigenes DigiCert-CertCentral-Konto**, hinterlege hier den API-Key — Bestellung, Abholung und Einspielen laufen trotzdem vollautomatisch über das Gateway, abgerechnet wird direkt zwischen dir und DigiCert. Der private Schlüssel bleibt immer lokal. Die CA-Auswahl triffst du danach pro Postfach im S/MIME-Tab („DigiCert — eigenes CertCentral-Konto").

## Hub-Mails an die Verteilerliste

Je nach Zustand steht davor, dass noch keine Benachrichtigungs-Verteilerliste eingerichtet ist oder dass die Verteilerliste noch keine Mail von außerhalb des Tenants annimmt.

Der Hub schickt Bestätigungsmails (später auch Zertifikatsmails) von außerhalb des Tenants; ohne den Haken „Verteilerliste nimmt auch Mail von außerhalb des Tenants an“ weist Exchange sie stillschweigend ab. Richte die Liste unter Einstellungen → Benachrichtigungen & Tagesbericht ein und setze den Haken — dann steht diese Option zur Verfügung. Bis dahin bitte „Mail-Adresse eingeben…“ wählen.

## Weiterleitung für fremde Tenants

Eingefroren: Es kommen keine neuen Funktionen dazu; Fehler- und Sicherheitskorrekturen bleiben. Post aus einem **anderen** Microsoft-365-Tenant weist das Gateway sonst ab. Steht der Tenant hier, geht seine Post vor jeder Bearbeitung **unverändert** an das Ziel. Erkannt wird der Tenant an seiner Kennung, die Exchange Online in den Kopf schreibt (`X-MS-Exchange-CrossTenant-Id`), nicht an der Absenderdomäne. Ist das Ziel nicht erreichbar, stellt Exchange Online später erneut zu.

## Domänenregel: nur Postfächer am Ziel

Ohne diese Option geht die **ganze Domäne** an das Ziel, auch Postfächer, die in Exchange Online liegen und dort einen unnötigen Umweg nehmen. Mit der Option geht nur an das Ziel, wer dort wirklich ein Postfach hat (in Exchange Online als *MailUser* geführt); alle übrigen Empfänger der Domäne stellt Exchange Online selbst zu.

## Externe Post ohne Domänenregel

Post an Adressen **außerhalb** deiner Domänen, für die keine Domänenregel greift, geht an das gewählte Ziel, zum Beispiel an `direkt` (siehe *Selbst zustellen*). Interne Empfänger bleiben bei Exchange Online. Eine einzelne externe Domäne nimmst du davon aus, indem du oben für sie die Regel *Exchange Online* anlegst.

## Reputationsprobe bei Gmail und Outlook.com

**Empfehlung, keine Pflicht:** Lege je ein Testpostfach bei Gmail und Outlook.com an und trage es hier ein (höchstens 5, durch Komma getrennt). Die interne Probe zeigt nur, ob Post bei dir ankommt. Große Anbieter beurteilen eine Versand-IP auch nach ihrer Vorgeschichte; Gmail etwa rät neuen Absendern, mit wenig Post zu beginnen, und weist bei zu viel vorübergehend ab. Eine Probe dorthin zeigt, ob deine Post angenommen, verzögert oder abgelehnt wird. „Zugestellt“ heißt nur, dass der Server des Anbieters sie angenommen hat — ob sie im Posteingang oder im Junk liegt, sieht das Gateway nicht.

## Kopfzeile der Verarbeitungsmarkierung

Kopfzeile, mit der das Gateway jede Mail markiert, die es zurück an Exchange gibt — auch unverändert durchgereichte (verhindert, dass die Transportregel sie erneut ans Gateway schickt). Sie besagt „verarbeitet“, nicht „signiert“.

## Rein interne Mails signieren

Mails, bei denen **alle** Empfänger intern sind (Postfach dieses Tenants oder Adresse unter einer eigenen Domäne, kein externer Empfänger), werden standardmäßig unverändert durchgereicht — keine HTML-Signatur, kein S/MIME. Aktivieren, um auch rein interne Mails zu signieren; ist eine interne Signatur zugeordnet, gilt dann diese.

## Antwort-Signatur: Add-in und Gateway

Das Add-in „Signatur einfügen“ wählt bei Antworten schon beim Schreiben zwischen voller und Antwort-Signatur. Auf iPhone und Android nennt Outlook dem Add-in die beantwortete Mail nicht; das Gateway sucht sie dort über die Unterhaltung, den Betreff und die Empfänger heraus. Das Gateway kennt sie beim Versand genau. Entscheiden beide verschieden, gilt hier die Wahl. Über den Knopf eingefügte Signaturen bleiben immer unberührt.

## Richtlinien: Standard und Gruppen

Unter Postfächer gibt es zwei Ebenen: die **Standardrichtlinie** für alle und darunter **benutzerdefinierte Richtlinien** je Gruppe, die Vorrang haben. Für jede Vorlage — Signatur, Antwort-, interne Signatur, Banner, Disclaimer, Abwesenheit und Add-in-Auswahl — entscheidet die Ebene, die für das Postfach greift: Ist sie fest, ist die Auswahl am Postfach und im Self-Service gesperrt; sonst ist ihr Wert der Ausgangspunkt, von dem das Postfach abweichen kann. Eine gesperrte Zuweisung am Postfach ruht und gilt wieder, sobald die Sperre entfällt.

## Widerrufsprüfung vor dem Verschlüsseln

Vor dem Verschlüsseln wird geprüft, ob das Zertifikat des Empfängers widerrufen wurde. Ist die Sperrliste des Trustcenters nicht erreichbar, gilt das Zertifikat als nicht verwendbar — die Nachricht geht dann über das E-Mail-Portal hinaus statt verschlüsselt. Sie fällt also nicht aus, nimmt aber einen anderen Weg.

Abschalten nur, wenn dieses Gateway keine ausgehenden Verbindungen zu Trustcentern aufbauen darf; dann bleibt der Widerruf ungeprüft.

## Sammeladresse für Zertifikate

Schickt jemand eine **signierte** Nachricht an diese Adresse, hinterlegt er damit sein Zertifikat — die Nachricht selbst wird dabei **verworfen** und nicht zugestellt. Gedacht, um einem Partner vorab eine Adresse nennen zu können, ohne dass er etwas Sinnvolles hineinschreiben muss.

Für den Alltag nicht nötig: Aus jeder eingehenden signierten Nachricht wird das Zertifikat ohnehin übernommen. Leer lassen schaltet den Sammelweg ab.

**Voraussetzung:** Die Adresse muss in Exchange existieren und über das Gateway geführt werden — sonst kommt hier nie etwas an.

## Rein interne Mails: signiert, nicht verschlüsselt

Eingeschaltet stellt das Gateway solche Mails S/MIME-signiert, aber unverschlüsselt zu — sie verlassen die eigene Organisation nicht. Ausgeschaltet gehen sie ins E-Mail-Portal (oder werden abgewiesen). Gilt nur, wenn ALLE Empfänger intern sind. Bei auch externen Empfängern wird verschlüsselt — ist ein eigenes Postfach dabei (dessen Schlüssel nur im Gateway liegt), geht die Mail an alle über das E-Mail-Portal. Standard: an.

## S/MIME-Regeln

Ausgehende Mails automatisch verschlüsseln oder (nicht) signieren — abhängig von Absender und/oder Empfänger, zusätzlich zu den Betreff-Triggern. Adressen: exakte E-Mail oder `@example.com` (Domain); leer = alle. Eine Empfänger-Regel greift, wenn mindestens ein Empfänger passt. Priorität: Betreff-Trigger > „Nicht signieren"-Regel > „Signieren"-Regel.

Eine Regel „Verschlüsseln“ gilt auch für Mails, die Outlook mit einem eigenen Zertifikat schon signiert hat. Das Gateway kann sie nicht zusätzlich verschlüsseln, ohne die Signatur zu zerstören. Es sendet sie deshalb nicht, und der Absender bekommt eine Nachricht mit dem Weg zur Lösung. Termine und Einladungen sind ausgenommen: Sie gehen unverschlüsselt hinaus, sonst käme beim Empfänger keine Einladung mehr an.

Automatisch erzeugte Mails verschlüsselt eine Regel nicht:

- **Abwesenheitsnotizen** aus Exchange laufen nicht über das Gateway. Die Transportregel nimmt sie aus, Exchange stellt sie direkt zu.
- **Mails mit der Kopfzeile `Auto-Submitted`**, etwa aus einer Fachanwendung, gibt das Gateway unverändert weiter. Brauchst du dort Verschlüsselung, stell das Programm so ein, dass es die Kopfzeile nicht setzt.
- **Automatische Weiterleitungen nach außen** (Posteingangsregel oder Weiterleitung am Postfach) verwirft Exchange Online in der Voreinstellung selbst, sie erreichen das Gateway nicht. Bei älteren Tenants, die sie schon genutzt haben, kann das anders sein. Hast du sie in der [Richtlinie für ausgehende Spamfilterung](https://learn.microsoft.com/en-us/defender-office-365/outbound-spam-policies-external-email-forwarding) erlaubt, prüfe mit einer Testmail, wie sie beim Empfänger ankommen.

## Zertifikat ohne offenen Port 80 (DNS-Prüfung)

Ohne offenen Port 80: Let's Encrypt prüft einen TXT-Record im DNS. Mit einem DNS-Provider legt das Gateway ihn selbst an, wartet, bis er auf allen autoritativen Nameservern steht, und entfernt ihn danach wieder — auch bei der automatischen Erneuerung. Fremde TXT-Records bleiben unberührt. Ohne Provider setzt du ihn von Hand.

## Azure DNS einrichten

**Empfohlen: „Azure DNS einrichten“.** Du meldest dich einmal bei Microsoft an und wählst die Zone. Das Gateway legt eine eigene App mit Zertifikat an (kein Geheimnis), gibt ihr die Rolle „DNS Zone Contributor“ nur auf dieser Zone, trägt die Felder oben ein und testet. Das Zertifikat der App erneuert das Gateway vor Ablauf selbst.

## SMTP-Relay im Modus Graph

Gedacht ist das Relay für ein Gateway im eigenen Netz mit **SMTP Port 25**: Geräte werden an ihrer Adresse erkannt und bleiben unverändert. In diesem Modus geht das nicht (die anderen Rückwege liefern immer „als" ein Postfach, ein Gerät hat keines) — es bleibt nur die Einlieferung mit **eigenem Login über Port 587**, für die jedes Gerät umgestellt wird.

## Anmelde-App fehlt im Tenant (AADSTS700016)

Meldet Microsoft beim Anmelden `AADSTS700016` („Application … was not found in the directory“), gibt es die Anmelde-App im Tenant nicht mehr. Lege eine neue an, trage ihre Client-ID hier ein und klicke danach unter „Entra App-Registrierung“ auf **„Erneut anmelden“**. Fehlt auch die Haupt-App, legt die Anmeldung sie neu an und hinterlegt ein frisches Zertifikat.

## App-Registrierung fehlt im Tenant

**Die App-Registrierung `…` gibt es im Tenant nicht mehr.** Entra lehnt die Anmeldung des Gateways ab (`AADSTS700016`); Graph und Exchange Online sind bis zur Neuanlage nicht erreichbar.

Weiter: unten **„Erneut anmelden“** — die Anmeldung legt die App-Registrierung neu an, hinterlegt ein frisches Zertifikat und erteilt die Berechtigungen. Scheitert schon die Anmeldung mit `AADSTS700016`, fehlt auch die Anmelde-App: dann zuerst unter „Entra-Login“ „Anmelde-App fehlt im Tenant oder soll ersetzt werden“.

## Auth-Zertifikat fehlt

**Auth-Zertifikat fehlt.** Die App-Registrierung wurde erstellt, aber die automatische Zertifikat-Generierung/-Hochladung ist dabei fehlgeschlagen (kann bei Graph-API-Timing passieren). Ohne dieses Zertifikat funktioniert die Exchange-Online- Anbindung unter „EXO Outbound Connector + Transport Rule“ nicht.

Fix: unten „Erneut anmelden" ausführen — die App-Registrierung wird dabei wiederverwendet (nicht neu angelegt), nur das Zertifikat wird neu generiert und hochgeladen.

## Add-in „Signatur einfügen“

Ein eigenes Add-in neben dem Knopf: Es fügt beim Verfassen die Gateway-Signatur selbst ein (Outlook für Windows klassisch und neu, Outlook im Web, iOS/Android) — bei Antworten nach derselben Regel wie beim Versand, und es wechselt die Signatur, wenn sich Empfänger (interne Signatur) oder Absender (geteiltes Postfach) ändern. **Ohne dieses Add-in fügt beim Verfassen nichts automatisch ein.**

**Fehlersuche, wenn es nicht erscheint oder nur bei Admins:**

- Fügt es bei Admins ein, bei anderen Nutzern nicht: Im Exchange Admin Center unter *Rollen → Benutzerrollen* muss die Richtlinie der Nutzer *My Custom Apps*, *My Marketplace Apps* und *My ReadWriteMailbox Apps* enthalten. Eine Admin-Rolle hebt die Sperre auf, deshalb fällt es beim Admin nicht auf.
- Das Start-Ereignis unterstützt Microsoft nur, wenn ein Administrator das Add-in bereitstellt, nicht bei einer Installation durch den Nutzer.
- Microsoft nennt 24 bis 72 Stunden. Nach unserer Beobachtung (keine Aussage von Microsoft) trifft das bestehende Nutzer; bei neuen erscheint das Add-in in der Regel sofort. `Get-App` meldet das Add-in mitunter noch als unbekannt, wenn es schon einfügt. Eine schon offene Outlook-Sitzung (vor allem im Web) bemerkt die Bereitstellung erst nach erneuter Anmeldung. Nachweis ist die Zeile `Verfassen-Add-in: Signatur … geliefert` im Protokoll; steht darin `Ereignis: Empfänger geändert` oder `Absender geändert`, ist die aktuelle Fassung geladen, eine ältere meldet nur `Start`.
- Das Hinweis-Zeilen-Verhalten (Handy immer, am PC mit Anlass, Einstellung *Hinweis auch am PC anzeigen*) wirkt ohne Änderung am Manifest: im Web und im neuen Outlook ab der nächsten neuen Mail, im klassischen Outlook nach einem Neustart.
- Steigt die Fassung: Add-in in *Integrierte Apps* wählen → *Aktualisieren*.

## Add-in „Senden und S/MIME“

Im Admin Center heißt es *S/MIME-Optionen*. Es bringt die Outlook-Knöpfe *Verschlüsseln*, *Signieren* und *Einstellungen* und die persönlichen S/MIME-Optionen eines Nutzers: Hinweise in der Infoleiste (abwählbar, mit Symbol je Art) und die Vorgabe, Mails standardmäßig zu verschlüsseln (nur mit aktiviertem E-Mail-Portal wählbar). Die Fassung des Manifests ist wie bei den anderen Add-ins die Gateway-Version der letzten inhaltlichen Änderung; nach einer neuen Fassung wählst du das Add-in in *Integrierte Apps* und tippst auf *Aktualisieren*.

**Verschlüsseln und Betreff:** Trägt der Betreff einer Antwort oder Weiterleitung den Vermerk einer entschlüsselten Mail (Vorgabe „[verschlüsselt]“), schaltet das Add-in „Verschlüsseln“ sichtbar vor, entfernt den Vermerk aus dem Betreff, und der Nutzer kann es mit dem Knopf abwählen. Das Gateway entfernt die Vermerke auch selbst bei jeder ausgehenden Mail. Es verschlüsselt nur bei `#enc`, Knopf, Regel oder der Vorgabe „standardmäßig verschlüsseln“; ohne Add-in (Handy, andere Clients) schreibt der Nutzer `#enc`.

**Signatur beim Senden noch einmal prüfen** (Einstellung *Signatur beim Senden noch einmal prüfen* unter Einstellungen → Signatur → Erweiterte Einstellungen, Vorgabe aus): Das Add-in „Signatur einfügen“ merkt sich im Entwurf eine Kurzkennung der eingefügten Vorlage. Beim Senden fragt dieses Add-in das Gateway, welche Vorlage für die tatsächlichen Empfänger gilt, und tauscht die Signatur nur bei Abweichung — etwa wenn nach dem Einfügen ein externer Empfänger dazukam. Die Mail wird in jedem Fall gesendet; bei Zeitüberschreitung oder Fehler bleibt der Entwurf unverändert. Antworten, Weiterleitungen, Nur-Text und Outlook mobil bleiben unberührt, eine von Hand getauschte Signatur bemerkt die Prüfung nicht.

Das Add-in meldet einmal je Tag seine Fassung; der Postfach-Status zeigt sie als *Add-in Senden*.

## Add-in: Anmeldung ohne Fenster (NAA)

**Voraussetzung:** Das Add-in meldet sich ohne Fenster an (NAA, Nested App Authentication). Dafür braucht die Bootstrap-App eine SPA-Adresse `brk-multihub://…` und den Bereich `access_as_user`. Neue Installationen bekommen beides bei der Einrichtung; prüfen und nachtragen über *Anmeldung prüfen* unten bzw. die Abnahme.

## Add-ins für Exchange vor Ort

Postfächer in der lokalen Exchange-Organisation erreicht *Integrierte Apps* nicht. Stelle beide Add-ins dort in der **Exchange-Verwaltungsshell** mit `New-App` bereit (Exchange 2016, 2019, SE). Das Signatur-Add-in nimmt dasselbe Manifest wie oben; das Knopf-Add-in eine eigene Fassung für Exchange lokal, ohne Anheften und ohne Lese-Knopf bei nicht ausgewählter Mail (beides verlangt Mailbox 1.13, Exchange lokal kennt höchstens 1.5). Die Kennung ist dieselbe wie in Exchange Online. Die lokale Verwaltungsshell erreicht das Gateway nicht, es installiert nichts selbst. Ob es wirkt, zeigt der Postfach-Status: *Add-in Signatur* bzw. *Add-in Knopf* nennen den letzten Abruf aus Outlook.

- Automatisch einfügen und die Signatur im Signaturbereich setzen kann gegen Exchange lokal nur das klassische Outlook für Windows (Microsoft 365 oder 2021 und neuer). Outlook im Web der lokalen Exchange kennt Add-in-Funktionen nur bis Mailbox 1.6; Outlook für iOS/Android mit lokalem Konto lädt keine Add-ins.
- Antworten: Die beantwortete Mail sucht das Gateway über die Anbindung an Exchange lokal (Posteingang und Gesendete Elemente). Ohne sie bleibt der Entwurf bei Antworten leer.
- Empfohlen: Manifest herunterladen, auf den Exchange-Server legen und den Befehl mit `-FileData` nehmen. Der Befehl mit `-Url` lädt das Manifest aus dem Exchange-Dienst heraus, nicht von deinem Rechner und nicht über die Proxy-Einstellung deiner Sitzung; er braucht eine direkte Verbindung ohne Umleitung und scheitert sonst mit „The app couldn't be downloaded.“
- Steigt die Fassung eines Manifests: erst `Remove-App`, dann `New-App` erneut.

## App-Paket für den Self-Service

Ein eigenes App-Paket legt den Self-Service als App links unter **Apps** ab — unabhängig von einer geöffneten Mail. Laut Microsoft in Outlook im Web, Outlook für Windows (klassisch und neu), Outlook für iOS/Android und Teams; **nicht** in Outlook für Mac (dort bleibt der Knopf beim Lesen einer Mail). Das Add-in oben bleibt daneben bestehen.

## Teams-App für alle anheften

**In Teams für alle anheften:** **Teams-Apps → Einrichtungsrichtlinien** → **Global (organisationsweiter Standard)** → **Angeheftete Apps → Apps hinzufügen** → die App wählen → **Speichern**. Wirkt laut Microsoft nach einigen Stunden. In Outlook gilt das nicht: Dort heftet jeder Nutzer die App selbst an (**Weitere Apps** → Rechtsklick → **Anheften**).

## Add-ins hochladen

Die Tabelle unter *Einstellungen → Einrichtung → Outlook Add-in* zeigt je Add-in die Fassung im Gateway und im Admin Center und ob du etwas hochladen musst. Der Knopf in der Zeile oder „Alle hochladen“ stellt die Add-ins bereit, ohne dass du das Admin Center öffnest; du meldest dich dafür nur einmal an. Fehlt ein Add-in, lädt das Gateway es hoch und weist es allen Benutzern zu; wer eine Signatur bekommt, entscheidest du weiter unter Postfächer. Ist es schon da, bringt das Gateway es auf die neue Fassung, die Zuweisung bleibt. Das gilt auch für Add-ins, die du früher von Hand hochgeladen hast.

Du meldest dich jedes Mal mit einem Code als globaler Administrator an. Das Gateway behält diese Anmeldung nur für die Dauer des Hochladens im Arbeitsspeicher und speichert sie nicht, denn mit ihr ließen sich beliebige Add-ins an alle verteilen.

Zwei Dinge dazu:

- Das Gateway benutzt dieselben Aufrufe wie Microsofts PowerShell-Modul `O365CentralizedAddInDeployment`. Bei der Anmeldung („Centralized Deployment PowerShell Tools“) und im Anmeldeprotokoll von Entra steht deshalb dieses Modul und nicht das Gateway. Als Ort nennt Microsoft den Standort des Gateways, denn von dort kommt die Anfrage; bei einem Gateway in Azure ist das oft ein anderes Land. Melde dich nur an, wenn du das Hochladen gerade selbst gestartet hast. Microsoft hat die Aufrufe nicht dokumentiert und kann sie ändern.
- Sperrt eine Richtlinie für bedingten Zugriff die Anmeldung mit Gerätecode, geht dieser Weg nicht. Dann lädst du die Add-ins im Admin Center von Hand hoch, die Adressen stehen darunter.

Die Teams-App gehört nicht dazu, sie lädst du als Paket hoch.

## Zertifikat importieren

Import per Zertifikatsdatei (.p12 / .pfx) oder über die gewählte Zertifizierungsstelle mit „Zertifikat bestellen“. Ausgehende Mails werden signiert, sobald ein Standardzertifikat vorliegt und der Hauptschalter „Ausgehende Mails signieren, wenn ein Zertifikat vorliegt“ (Einstellungen → S/MIME) an ist. Nicht signiert wird trotzdem bei „#nodigsig“ im Betreff, wenn die digitale Signatur im Add-in abgewählt ist, bei einer Regel „Nicht signieren“ oder wenn es die Standardwahl des Postfachs so vorsieht. Die Wahl im Add-in geht dieser Standardwahl vor. Ist der Hauptschalter aus, wird nur noch signiert, wo eine Regel „Signieren“ greift. Auf Wunsch legst du die Schlüssel in **Azure Key Vault** ab (Einstellungen → S/MIME, Erweiterte Einstellungen). Auslesen lassen sie sich dort nicht mehr. Im Modus „Mit Sicherung“ bleibt eine Kopie auf dem Gateway, im Modus „Strikt“ nicht. Benutzer werden unter Postfächer aktiviert.

## Zertifikate aus Post: nicht übernommen

Diese Zertifikate kamen aus eingehenden signierten Nachrichten, wurden aber nicht übernommen. Der Grund steht unter der Adresse. Sie werden **nicht** zum Verschlüsseln benutzt: Verschlüsselte Nachrichten an diese Empfänger gehen über das E-Mail-Portal, und ist es ausgeschaltet, bekommt der Absender eine Unzustellbarkeitsmeldung.

Der häufigste Grund ist eine firmeneigene Zertifizierungsstelle beim Partner. Lautet ein Zertifikat auf eine andere Adresse als den Absender oder ist es kein Personenzertifikat, lässt es sich nicht freigeben — nur verwerfen. **Trotzdem prüfen:** Die Absenderadresse einer Mail ist keine geprüfte Angabe — im Zweifel beim Partner nachfragen, ob das Zertifikat von ihm stammt.

## Empfängerzertifikate ohne bekannten Aussteller

Diese Empfängerzertifikate liegen seit der Zeit vor der Signaturprüfung im Bestand und führen auf keinen bekannten oder freigegebenen Aussteller. Ob du sie selbst hochgeladen hast oder ob sie aus eingehender Post eingesammelt wurden, lässt sich nicht mehr feststellen. Sie werden **weiterhin zum Verschlüsseln benutzt**, bis du entscheidest.

**Behalten**, wenn du das Zertifikat kennst — etwa von der eigenen Zertifizierungsstelle eines Partners. **Entfernen**, wenn nicht; schickt der Partner wieder signiert, wird sein Zertifikat neu geprüft. Im Zweifel beim Partner nachfragen.

## Zertifikat widerrufen

Das Gateway widerruft das Zertifikat bei CASTLE. Das lässt sich **nicht zurücknehmen**. Danach signiert das Gateway damit nicht mehr; der Schlüssel bleibt, damit verschlüsselte Mails lesbar bleiben. Bei „ersetzt“ und „kompromittiert“ bestellt das Gateway gleich ein neues (wenn „Automatisch erneuern“ an ist); bei den anderen Gründen schaltet es „Automatisch erneuern“ für das Postfach ab — ein neues bestellst du dann selbst.

## Sicheres E-Mail-Portal für Empfänger ohne Zertifikat

Für Empfänger ohne eigenes S/MIME-Zertifikat: Die Mail wird AES-256-verschlüsselt hinterlegt, der Empfänger erhält einen zeitlich befristeten Link. Der Entschlüsselungsschlüssel steckt im URL-Fragment und erreicht den Server nie — die Entschlüsselung erfolgt clientseitig im Browser. Lesebestätigung und Antworten landen als E-Mail beim Absender.

## Zentrale Abwesenheit: Stand auf dem Dashboard

Die Zeile nennt, bei wie vielen Postfächern ein zentraler Abwesenheitstext hinterlegt ist, und wann zuletzt abgeglichen wurde.

**Neu freigegeben:** Microsoft übernimmt die Freigabe der Zugriffsrichtlinie für die Gateway-App innerhalb von bis zu 72 Stunden (Wert je Installation); bis dahin bleibt die Notiz im Postfach unverändert.

**Gesperrt:** Sperrt die Zugriffsrichtlinie der Gateway-App den Zugriff seit über der genannten Zeit, führt „Prüfen“ zur Abwesenheitsseite.

**Kein Zugriff:** Die Berechtigung `MailboxSettings.ReadWrite` fehlt (Admin-Zustimmung). „Beheben“ führt zur Einstellung.

## Postfächer einschalten: Verarbeitung und Ausfallschutz

**Aktiviert** schaltet für das Postfach die Verarbeitung durch das Gateway ein: Es kommt in die Verteilerliste „<Gateway-Name> - Enabled Mailboxes“ und in die Zugriffsfreigabe des Gateways auf. Die Transportregel leitet nur Mitglieder dieser Gruppe über das Gateway; bis Signatur oder S/MIME an ist, fließt ihre Post unverändert durch. Postfächer ohne Haken berührt das Gateway nicht.

Exchange übernimmt neue Mitglieder verzögert (bis zu ~3 h). Das Gateway prüft das alle 20 Minuten mit einer Prüfmail; bis sie ankommt, steht am Postfach „wartet auf Exchange“, und **Signatur** und **S/MIME** lassen sich noch nicht anhaken. Danach wirken beide sofort.

**Ausfallschutz** (nur mit eingerichtetem Bypass-Wächter, Einstellungen → Betrieb → Bypass-Wächter; ohne ihn wartet bei einem Ausfall jede Post in Exchange): Fällt das Gateway aus, geht die Post reiner Signatur-Postfächer unsigniert direkt hinaus. Post von S/MIME-Postfächern wartet dagegen in Exchange, damit nichts unverschlüsselt hinausgeht. Dafür steht ein S/MIME-Postfach zusätzlich in „<Gateway-Name> - SMIME Mailboxes“, und auch diese Aufnahme übernimmt Exchange verzögert. Fällt das Gateway in den ersten Stunden nach dem Einschalten von S/MIME aus, ginge die Post dieses Postfachs noch unverschlüsselt hinaus. Die Liste zeigt dieses Fenster als „Ausfallschutz wirkt in bis zu 3 h“.

Signierte und verschlüsselte Post **von außen** leiten die Regeln „<Gateway-Name> - SMIME Signed Inbound“ und „<Gateway-Name> - SMIME Encrypted Inbound“ zum Gateway, damit es Zertifikate übernimmt und entschlüsselt. Der Bypass-Wächter schaltet diese Regeln nicht ab: Bei einem Ausfall wartet solche Post in Exchange, bis das Gateway wieder erreichbar ist. Dauert der Ausfall länger, als Exchange die Zustellung wiederholt, erhält der Absender eine Unzustellbarkeitsmeldung.

## Notbetrieb: Notfall-Mail auf die Geräte bringen

Im Notfall installiert niemand mehr etwas — bring die Notfall-Mail vorher auf die Geräte.

**Die Nutzer öffnen die App und werden geführt:** Im Normalbetrieb zeigt sie „Dein Notfall-Zugang“ — Microsoft-Anmeldung, dann Passkey oder Authenticator-App einrichten. Im ausgerufenen Notfall zeigt sie zuerst die Anmeldung. Niemand braucht eine Adresse.

Verteile immer die Adresse der Notfall-Mail, die in der Oberfläche steht: Passkeys gelten nur für den Namen, unter dem sie eingerichtet wurden.

## Notbetrieb: zweiter Faktor

Kennwort allein reicht nicht: Dazu kommt ein Passkey (Fingerabdruck, Gesicht, Windows Hello, Sicherheitsschlüssel) oder ein Code aus einer Authenticator-App (TOTP).

Eingerichtet wird er im Normalbetrieb nach einer Microsoft-Anmeldung, damit nur die Person selbst ihn einrichten kann — unter `<Adresse der Notfall-Mail>/einrichten`. Auch das prüft das Gateway ohne Cloud. Microsoft verlangt dabei eine frische Anmeldung; wer dort noch keine MFA-Methode hat, wird zuerst durch deren Einrichtung geführt.

## Anbindung an Exchange lokal: Scope-Gruppe

Welche Postfächer das Dienstkonto übernehmen darf, legt in Exchange ein Management Scope fest. Mit einer Gruppe pflegt das Gateway diesen Bereich selbst: Hybrid-Nutzer mit Signatur oder S/MIME kommen hinein, beim Abschalten beider wieder heraus.

Das Dienstkonto darf im AD dafür nur die Mitglieder genau dieser Gruppe ändern — damit kann es aber auch jedes Postfach in die Gruppe legen; jede Änderung steht deshalb im Protokoll und unter Betrieb → Audit. Exchange übernimmt neue Mitglieder verzögert; so lange gilt eine Ablehnung nicht als Fehler.

## Lizenz: Fair Use und Prüfung

Bis 100 aktivierte Postfächer ist der Betrieb frei (Fair Use), darüber braucht es eine Lizenz. Geprüft wird sie immer offline im Gateway selbst — keine Online-Verifizierung, kein Zwang zur Anbindung.

Zwei gleichwertige Wege zur Lizenz: **online** über die Hub-Anbindung oder **offline** per Schlüssel, den du dir zuschicken lässt. Der Schlüssel ist Ed25519-signiert und an deinen Microsoft-Tenant gebunden; das gilt auch nach einem Online-Kauf.

## Zustimmung zu den Bedingungen der Zertifizierungsstelle

**Erteilt:** Das Dokument selbst liegt beim Anbieter und steht deshalb nicht in der Liste der eigenen Dokumente (versioniert, mit Prüfsumme). Bei einem Wechsel der Zertifizierungsstelle wird erneut zugestimmt.

**Noch nicht erteilt:** Die Zustimmung entsteht dort, wo eine Bestellung ausgelöst wird: beim Einschalten der automatischen Bestellung (Einstellungen → S/MIME) oder beim Start einer Sammelbestellung. Ohne sie lehnt die Gegenstelle jede Bestellung ab, sofern der Anbieter Bedingungen führt — und zwar erst im Lauf, nicht beim Einschalten.

## Eigene Variablen

Jede eigene Variable gibt es zweimal: `{{ custom_u.varname }}` für die Angaben des Postfachs und `{{ custom_b.varname }}` für die Angaben des Bearbeiters (gleichwertig: `user.custom.varname` und `bearbeiter.custom.varname`). Im eigenen Postfach sind beide dieselbe Person. Verschieden sind sie nur, wenn jemand in einem fremden oder geteilten Postfach schreibt. Variablenname: nur Buchstaben, Ziffern, Underscore.

Ein Entra-Feld füllt die Variable automatisch aus dem Verzeichnis; steht es auf „Von Hand“, kommt der Wert aus „Abweichende Angaben für einzelne Personen“ oder einer Gruppen-Zuweisung (z. B. Vertreter je Team).

## Verbindung zu Exchange Online: was angelegt wird

Erstellt in Exchange Online (Loop-Back-Architektur):

- **Outbound Connector** → `<Hostname>:25` (EXO → Gateway)
- **Inbound Connector** ← `<Hostname>` (Gateway → EXO, TLS erforderlich; nur im SMTP-Modus, siehe [Eingangs-Connector nach dem Wechsel zu Graph](#eingangs-connector-nach-dem-wechsel-zu-graph))
- **Transport Rule**: Post der im Gateway aktivierten Postfächer (Mitglieder der Verteilerliste) via Gateway — außer Mails, die schon durchs Gateway gelaufen sind (Kopfzeile `X-Sig-Applied`; sie besagt nur „verarbeitet“, nicht „signiert“).

## Eingangs-Connector nach dem Wechsel zu Graph

Über den Inbound Connector „<Gateway-Name> - Inbound“ nimmt Exchange Online Post, die das Gateway über Port 25 zurückgibt, als interne an. Erkannt wird das Gateway an seinem TLS-Zertifikat. In den Modi Graph-only und Graph++ läuft diese Post über Graph, der Connector hat keine Aufgabe mehr. Er ist dann nur noch ein Risiko: Wer an den Schlüssel des TLS-Zertifikats kommt, könnte über ihn Mails unter eurer Domäne einliefern.

Steht er nach dem Wechsel noch in Exchange, erscheint eine Aufgabe. Entfernen lässt er sich unter *Einrichtung → EXO Outbound Connector + Transport Rule* mit **Connector entfernen**. Den Knopf gibt es nur, wenn

- kein Weg des Gateways ihn noch braucht (Rückfall auf SMTP, Postfächer im lokalen Exchange),
- er den Vermerk dieses Gateways trägt,
- in den letzten 7 Tagen keine Post darüber kam. Dafür liest das Gateway die Nachrichtenablaufverfolgung.

Exchange kann nicht nach Connector filtern. Geprüft wird deshalb die Post, die von der öffentlichen Adresse des Gateways kam, höchstens die 30 neuesten Mails. Teilt sich das Gateway die Adresse mit anderen Mailservern und kamen mehr Mails, bleibt offen, ob der Connector gebraucht wird. Dann sieh im Exchange Admin Center nach und entferne ihn dort. Dasselbe gilt, wenn ein anderes System das gleiche Zertifikat benutzt.

Stellst du wieder auf **SMTP Port 25** um, legt das Gateway einen Connector, den es selbst entfernt hat, neu an.

## Vorschau im Dunkelmodus

Der Umschalter *Dunkel* in der Vorlagen-Vorschau zeigt ungefähr, wie ein Mailprogramm im Dunkelmodus eine
Signatur darstellt: Helle Flächen werden dunkel, dunkle Schrift wird hell, Farbtöne bleiben erhalten, Bilder
bleiben unverändert. So siehst du etwa, ob ein Logo mit durchsichtigem Hintergrund auf dunklem Grund noch
lesbar ist. Ein Logo mit hellem, nicht durchsichtigem Hintergrund bleibt dagegen ein heller Kasten.

Jedes Mailprogramm rechnet die Farben anders um: Manche kehren alles um, manche nur Flächen ohne eigene Farbe,
manche gar nichts. Prüfe deshalb im Zweifel auch im Mailprogramm selbst. Der Umschalter ändert nur die Anzeige,
nicht die Vorlage. Die Wahl merkt sich dein Browser.

## Signatur zu groß für Outlook

Diese Signatur ist für Outlooks Signaturbereich zu groß: Outlook nimmt höchstens 30.000 Zeichen. Eingebettete Bilder zählen dabei nicht mit — das Verfassen-Add-in gibt sie als Anhang mit —, zu lang ist also der Text bzw. der HTML-Aufbau.

Das Add-in fügt die Signatur dann nicht ein. Ob das Gateway sie beim Versand anhängt, hängt davon ab, ob es für das Postfach signiert; ist das Add-in die Quelle der Bausteine, hängt das Gateway sie nicht an.

## Signatur-Variablen

**Vier Namensräume:** `user` (Angaben des Postfachs) und `bearbeiter` (Angaben des Bearbeiters) mit denselben Feldern, eigene Variablen als `custom_u` (Angaben des Postfachs) und `custom_b` (Angaben des Bearbeiters), gleichwertig `user.custom.…` und `bearbeiter.custom.…`; `custom` ist der alte Name für `custom_u`. Im eigenen Postfach sind beide dieselbe Person. Verschieden sind sie nur, wenn jemand in einem fremden oder geteilten Postfach schreibt.

**Verfügbare Variablen:** `user.displayName`, `user.givenName`, `user.surname`, `user.jobTitle`, `user.department`, `user.companyName`, `user.mail`, `user.phone`, `user.mobilePhone`, `user.officeLocation`, `user.website`, `user.bookingsUrl`, eigene Variablen als `custom_u.<Name>` / `custom_b.<Name>`, `bearbeiter.displayName` u. a.

**Abwesenheitsvorlagen** zusätzlich: `oof.name`, `oof.zeitraum`, `oof.period` (Englisch: from … to …), `oof.abwesend_ab`, `oof.abwesend_bis` (nur bei geplantem Zeitraum befüllt), `oof.ankuendigung`, `oof.announcement` (fertige Zeile mit den nächsten geplanten Abwesenheiten aus dem Kalender; steht standardmäßig nur im internen Text und ist nur gefüllt, wenn die Vorlage die Variable nutzt).
