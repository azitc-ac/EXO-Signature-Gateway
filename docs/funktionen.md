# Funktionen im Detail

[README](../README.md) · [Funktionen](funktionen.md) · [Installation](installation.md) · [Betrieb](betrieb.md)

## Signaturen
- **Live-Absenderdaten über Graph** — Anzeigename, Position, Abteilung, Telefon/Mobil, Büro, Firma, Website, Bookings-Link und eigene `extensionAttributes`, je Absender zum Sendezeitpunkt abgerufen.
- **Volles HTML** über Jinja2-Vorlagen — ohne die Grenzen der EXO-Transportregeln.
- **Signatur-Baukasten** — Signaturen aus Bausteinen zusammensetzen (Name, Kontaktzeilen, Logo, Trennlinie, Zwei-Spalten, Kasten mit runden Ecken, Social-Links, Anschrift, Badge, freies HTML) mit Vorschau der bearbeiteten Vorlage für ein gewähltes Postfach und einen gewählten Bearbeiter.
- **Richtlinienergebnis** — eigene Seite unter Signaturen: was das Gateway einem Postfach je Fall (neue Mail, Antwort in der Kette, rein intern, `#nosig`) wirklich anhängt — Signatur, Banner (auch aus Kampagnen), Disclaimer —, je Teil mit Herkunft (Standard, Gruppe, Postfach, Kampagne, festgeschrieben) und dem Grund, wenn etwas entfällt. Frei zusammenstellen lässt sich in der Was-wäre-wenn-Vorschau.
- **Schrift und Bedingungen im Baukasten** — die Schriftart als Auswahl gängiger Schriften, jeweils mit Ersatzschriften für Empfänger, bei denen sie fehlt (oder frei eingetragen). Jeder Baustein hat **„Anzeigen wenn“**: *immer*, *Verfasser im eigenen Postfach* oder *Verfasser im fremden Postfach* — etwa für geteilte Postfächer, in denen die schreibende Person (`{{ bearbeiter.displayName }}`) neben dem Postfachnamen steht.
- **Interne Signatur** — eigene, meist kürzere Signatur, wenn alle Empfänger intern sind; auch für geteilte Postfächer. Wer in einer rein internen Mail die externe Signatur stehen lässt, behält sie: Das Gateway tauscht sie nicht. Umgekehrt geht eine interne Signatur nie nach außen. Ob rein interne Mails Banner und Disclaimer bekommen, ist einstellbar: ohne beides (Vorgabe), nur Disclaimer, nur Banner oder beides.
- **Vorlagen importieren und exportieren** — unter *Signaturen → Vorlagen*: ausgewählte Vorlagen als ZIP herunterladen und in ein anderes Gateway übernehmen, oder ein Paket (z. B. Beispielvorlagen) hochladen. Vor dem Import zeigt eine Auswahl, was hineinkommt; eine Vorlage gleichen Namens wird nie still überschrieben, sondern umbenannt oder auf ausdrücklichen Wunsch mit Sicherung ersetzt.
- **HTML → Baukasten (Rück-Konvertierung)** — bestehendes Signatur-HTML wird in bearbeitbare Bausteine zerlegt: eine vorhandene Signatur übernehmen statt neu bauen.
- **Eingebettete Logos** — hochgeladene Bilder werden als Base64-Data-URI eingebettet (kein externes Hotlinking; rendert in Outlook und offline). Optional mit Link: Ein Klick aufs Logo öffnet z. B. die Firmenwebseite.
- **Banner & Disclaimer** — eigene Banner- und Disclaimer-Vorlagen, unabhängig von der Signatur zuweisbar. Sie kommen immer vom Gateway beim Versand, auch wenn die Signatur schon beim Verfassen eingefügt wurde.
- **`#nosig` im Betreff** — die Mail geht ohne Signatur hinaus; einstellbar, ob Banner und/oder Disclaimer trotzdem bleiben. Dasselbe lässt sich für Antworten in einer schon signierten Kette festlegen.

<img src="screenshots/vorlagen-editor.png" width="820" alt="Vorlagen-Editor: Baukasten links, Live-Vorschau mit Banner und Disclaimer rechts">

<img src="screenshots/baukasten-mit-logo.png" width="820" alt="Baukasten: Zwei-Spalten-Baustein aufgeklappt, links Name und Kontaktzeilen, rechts das Logo">

<img src="screenshots/baukasten-kompakt.png" width="820" alt="Baukasten: Bausteine Name und Telefon aufgeklappt mit ihren Einstellungen">

## Quelle der Bausteine: Add-in oder Gateway
Signatur, Banner und Disclaimer kommen entweder vom Add-in (beim Verfassen in Outlook), vom Gateway (beim Versand) oder von beiden. Neue Installationen: Die Einrichtung fragt danach (Schritt *Signatur und Banner: Add-in oder Gateway*). Vorgeschlagen sind die Signatur und die interne Signatur vom Add-in, Banner und Disclaimer vom Gateway. Solange das Add-in nicht verteilt ist, gehen Mails dann ohne Signatur hinaus. Wer das Gateway für einen Baustein abschaltet (*Einstellungen → Signatur → Quelle der Bausteine*), verzichtet auf den Rückfall beim Versand. Dann gilt:

- Mails, die nicht aus Outlook kommen (Drucker, Skripte, andere Programme), bekommen den Baustein nicht — das Add-in greift nur beim Verfassen in Outlook.
- Gelöschte oder falsch gewählte Signaturen sowie gelöschte Disclaimer werden nicht korrigiert. Ein Pflicht-Disclaimer lässt sich so nicht erzwingen: Wer das Add-in nicht lädt oder den Text im Entwurf löscht, sendet ohne ihn.
- Ältere Outlook-Clients unterstützen die Ereignisse zum Verfassen nicht. Mindestversionen nach Microsoft Learn („Outlook API requirement sets“, „Activate add-ins with events“, „Event-based activation in Outlook on mobile devices“):

| Client | Signatur beim Verfassen ab | Nachziehen bei Empfänger-/Absender-Wechsel ab |
|---|---|---|
| Outlook klassisch (Windows) | ≥ 2104 (Build 13929.20296) | ≥ 2110 / ≥ 2304 |
| Outlook für Mac (neue Oberfläche) | ≥ 16.38.506 | Empfängerwechsel funktioniert (getestet Dez. 2026), Absenderwechsel ungetestet |
| Outlook-App iOS/Android | ≥ 4.2352.0 | ≥ 4.2425.0 / ≥ 4.2502.0 |
| Outlook im Web, neues Outlook | immer aktuell | immer aktuell |

  Für Outlook für Mac nennt Microsoft keine Mindestversion je Ereignis, nur die Version der neuen Oberfläche; getestet wurde der Wechsel auf die interne Signatur bei rein internem Empfänger und zurück bei zusätzlichem externem Empfänger.
- Auf Outlook mobil werden Nur-Text-Mails nicht berücksichtigt: Das Add-in kann den Entwurf dort nicht für das Gateway kennzeichnen (Kopfzeilen sind für mobile Clients nicht dokumentiert).
- „Letztes Wort bei Antworten“ wirkt nur, solange das Gateway die Signatur baut; es ersetzt keine Signatur des Add-ins.
- Die Schlussprüfung beim Senden (Add-in „S/MIME-Optionen“, Einstellung SENDEN_PRUEFUNG_AKTIV) tauscht die Signatur nur bei neuen HTML-Mails, in denen das Verfassen-Add-in eine Vorlage gesetzt hat und die Route inzwischen eine andere nennt. Sie richtet sich nach der Kennung, die das Verfassen-Add-in im Entwurf hinterlegt (Kopfzeile `X-Exo-Sig-Vorlage`, nur eine Kurzkennung ohne Vorlagenname). Sie tauscht auch, wenn nur Banner oder Disclaimer nicht mehr passen, und behält dabei eine von Hand gewählte Signatur. Antworten, Weiterleitungen, Nur-Text und Outlook mobil bleiben unberührt. Das Gateway entfernt die Kopfzeile beim Versand; ohne Gateway bleibt sie in der Mail.
- Postfächer aus der lokalen Exchange-Organisation (Hybrid) brauchen die Verbindung zu Exchange lokal (*Einstellungen → Exchange lokal*): Ohne sie gehen Abwesenheit, Zertifikatsbezug und die Signatur in OWA (lokal) für diese Postfächer nicht. Die Aufgabe „Verbindung zu Exchange lokal für Hybrid-Postfächer eintragen“ weist darauf hin.

## Zuweisung & Richtlinien
- **Zwei Ebenen, für jede Vorlage gleich** — Signatur, Antwort-Signatur, interne Signatur, Banner, Disclaimer, Abwesenheit und Add-in-Auswahl: eine **Standardrichtlinie** für alle und **Gruppen-Regeln** mit Vorrang für die Mitglieder ihrer Gruppe („erste Regel gewinnt“). Ein Postfach kann davon abweichen; je Ebene lässt sich festschreiben, dass es das nicht darf. Die Postfachliste nennt sie in der Spalte „Abweichungen“ und zeigt festgelegte Vorlagen mit der Gruppe, die sie festlegt.
- **Dynamische interne Gruppen** — Mitglieder per Regel statt per Hand: Bedingungen auf Entra-Attribute (Abteilung, Stadt, Erweiterungsattribute 1–15 …) und Gateway-Felder (Postfachtyp, Domäne, Signatur/S/MIME aktiv), dazu „immer dabei“ und „nie dabei“. Das Gateway liest die Entra-Werte stündlich ein; eine Vorschau zeigt vor dem Speichern, wer dazukommt und wer wegfällt.
- **Antwort-/Minimalsignatur** — kürzere Signatur für Antworten innerhalb eines Threads.
- **Banner-Kampagnen** — ein Banner mit Start/Ende und optionaler Zielgruppe, das für seine Laufzeit Vorrang vor dem regulären Banner hat; pflegbar von einer eigenen Rolle *Kampagnen-Manager* ohne Admin-Rechte. Mit **„Übernahme erzwingen für“** wählst du, ob die Kampagne auch Postfächer mit eigenem Banner oder mit bewusst abgeschaltetem Banner erreicht. Kampagnen gelten nicht für Abwesenheitsnotizen: Die Notiz behält den regulären Banner des Postfachs.

## Abwesenheit (Out of Office)
Zuschaltbar unter *Einrichtung → Modus & Funktionen* (Vorgabe aus).

Die Abwesenheit ist zentral verwaltet und trotzdem die ganz normale Exchange-Abwesenheit: Die Übersicht liest den **Live-Zustand aus Exchange** — auch Abwesenheiten, die jemand selbst in Outlook gesetzt hat —, zeigt die gewählte Vorlage, den Zeitraum und die Kalenderkopplung und lässt neue Abwesenheiten direkt setzen. Text, Signatur, Banner und Disclaimer kommen aus denselben Vorlagen wie die Signaturen; was davon unter der Notiz steht, legt je ein Schalter fest. Wer seine Abwesenheiten ohnehin im Kalender einträgt, ist damit schon fertig: Ist die Kalenderkopplung eingeschaltet, schaltet das Gateway die Abwesenheitsnachricht zum Termin ein und danach wieder aus, mit dem passenden Text samt Zeitraum und Signatur, und nennt auf Wunsch gleich die nächsten geplanten Abwesenheiten.

- **Einheitlicher Abwesenheitstext** — eine Vorlage der Art *Abwesenheit* (Baukasten wie bei Signaturen, mit Zeitraum-Platzhaltern und der Signatur darunter) wird per Graph in die native Exchange-Abwesenheit geschrieben. Ein- und ausgeschaltet wird automatisch durch Kalendertermine (siehe unten), manuell im Self-Service mit Vorschau oder zentral durch den Admin; Exchange verschickt die Antwort selbst.
- **Zuweisung** global, je Gruppe oder je Postfach — wie bei Signaturen.
- **Aus dem Kalender** (opt-in, je Postfach übersteuerbar) — ein mehrstündiger, als „Abwesend“ markierter Termin schaltet die Abwesenheit für seinen Zeitraum ein und danach wieder aus. Die Mindestdauer ist einstellbar: 4, 6, 8, 12 Stunden oder ganztägig, Vorgabe 8 (`OOO_CALENDAR_MIN_HOURS`).
- **Ankündigung künftiger Abwesenheiten** — `{{ oof.ankuendigung }}` / `{{ oof.announcement }}` setzt die nächsten geplanten Abwesenheiten aus dem Kalender in den Text, wahlweise nur für interne Empfänger.
- **Übersicht für Admins** — Seite *Abwesenheit*: wer gerade abwesend ist, mit Vorlage, Zeitraum und Kalenderstatus; je Postfach zentral bearbeitbar.
- **Auch für abgelegte Post** — im Modus Graph++ antwortet das Gateway selbst auf Post von außen, die per IMAP abgelegt wird (siehe [Graph++](installation.md#betrieb-auf-azure-kein-ausgehender-port-25)).

<img src="screenshots/abwesenheit-uebersicht.png" width="820" alt="Abwesenheits-Übersicht: wer abwesend ist, mit Vorlage, Zeitraum, Kalender und Ankündigung">

## Exchange lokal (Hybrid)
Für Organisationen, in denen ein Teil der Postfächer noch in der lokalen Exchange-Organisation (2016, 2019, Subscription Edition) liegt. Zuschaltbar unter *Einstellungen → Mailfluss → Hybrid-Nutzer einbeziehen* (Vorgabe aus); setzt den Rückweg *SMTP Port 25* voraus.

- **Signatur, Banner, Disclaimer** beim Versand wie für Postfächer in Exchange Online.
- **Abwesenheit** über Exchange Web Services (EWS): zentraler Text, Übersicht, Self-Service und Kalender-Automatik.
- **Signatur in OWA** — auf Wunsch schreibt das Gateway die Signatur in die OWA-Einstellungen der lokalen Nutzer, OWA fügt sie beim Verfassen selbst ein.
- **S/MIME** — Signieren, Verschlüsseln und Entschlüsseln am Gateway; Zertifikate per Import, mit EWS-Anbindung auch über eine Zertifizierungsstelle.
- **Outlook-Add-in** — Knopf und Verfassen-Add-in auch für lokale Konten (Anmeldung über das Exchange-Identitätstoken); bereitgestellt in der lokalen Exchange.
- **Zugriffsbereich als AD-Gruppe** — das EWS-Dienstkonto erreicht genau die Mitglieder einer Gruppe. Das Gateway legt Gruppe und auf Wunsch das Dienstkonto per LDAPS an und pflegt auf Wunsch die Mitglieder (Hybrid-Nutzer mit Signatur oder S/MIME); die Befehle für Scope und Rollenzuweisung zeigt es zum Kopieren, danach prüft es den Zugriff.

## Self-Service für Mitarbeitende
- **Eigene Abwesenheit und Signatur** — drei Reiter: *Abwesenheit* (an/aus, Zeitraum, Vorlage), *Signatur* (unter jeder neuen Mail und ggf. unter der Abwesenheitsnotiz) und *Signatur ab der zweiten Mail* (die Antwort-Signatur, auch *keine*). Jeder dieser Reiter hat eine eigene Vorschau als Beispiel-Mail und einen eigenen Speichern-Knopf. Die Wahl der eigenen Vorlagen ist standardmäßig gesperrt und je Postfach oder Gruppe freischaltbar.
- **Verschlüsseln & Signieren** — vierter Reiter, wenn es die Optionen gibt oder eine Zustimmung zum Signaturzertifikat vorliegt: persönliche Vorgaben für alle Mails, dazu die Zustimmung ansehen und widerrufen.
- **Drei Zugänge, eine Seite** — im Browser unter `/self`, als Knopf beim Lesen einer Mail im Outlook-Add-in und als App in der linken Leiste von Outlook (Web, Windows klassisch und neu, iOS, Android) und Teams. Die App wird als Paket unter *Integrierte Apps* hochgeladen.
- **Anmeldung über Entra ID**; die Self-Service-Rolle erreicht nur das eigene Postfach. In der App in Outlook und Teams läuft die Anmeldung still über die Anmeldung der App (Nested App Authentication), ein Anmeldefenster erscheint nur noch als Rückfall. Schalter `SELF_SERVICE_ENABLED` (Vorgabe aus): ohne ihn ist die Seite reine Anzeige.
- **Hell oder dunkel** — nach eigener Wahl (Knopf oben rechts), sonst nach dem Design von Teams bzw. Outlook oder des Systems. Die Vorschau der Mail bleibt hell, so wie der Empfänger sie sieht.

<p>
<img src="screenshots/self-abwesenheit.png" width="270" alt="Self-Service am Handy: eigene Abwesenheit mit Zeitraum und Vorlage">
<img src="screenshots/self-abwesenheit-vorschau.png" width="270" alt="Self-Service: Vorschau der Abwesenheitsnotiz als Beispiel-Mail">
<img src="screenshots/self-signatur-dunkel.png" width="270" alt="Self-Service im Dunkelmodus: Signatur-Vorschau">
<img src="screenshots/self-antwort.png" width="270" alt="Self-Service: Antwort-Signatur wählen">
</p>

## Intelligente Mailverarbeitung
- **Antworterkennung** — die Signatur steht vor dem zitierten Text, nicht gestapelt am Ende; eine bereits im Thread vorhandene Signatur wird nicht doppelt eingefügt.
- **Client-Signaturen entfernen** — von Outlook Mobile u. a. hinzugefügte Signaturen werden erkannt und entfernt.
- **Gemischte interne/externe Empfänger** — von Exchange in Teilnachrichten aufgeteilte Sendungen (Bifurkation) werden korrekt an jeden Empfänger zugestellt, mit vollständiger Empfängerliste (Antwort-an-Alle funktioniert) — **auch in Azure ohne Port 25**, über SMTP-Einlieferung auf Port 587.
- **Alle gängigen Mailtypen** — HTML, Nur-Text und TNEF/winmail.dat (Outlook-RTF).

## S/MIME
- **Signieren und/oder Verschlüsseln je Absender**, in den Betriebsarten *SMTP Port 25* und *Graph++*. *Graph-only* und *Nur Add-in* können kein S/MIME.
- **Eigene Zertifikate** — bestehende PFX-Zertifikate importieren (mehrere je Adresse möglich).
- **Azure Key Vault** — private Schlüssel können im Key Vault liegen; signiert wird über die Key-Vault-Sign-API, auslesen lässt sich der Schlüssel dort nicht. Gilt für RSA-Schlüssel; EC-Schlüssel, zum Beispiel von CASTLE, bleiben auf dem Gateway.
- **Automatischer Zertifikats-Lebenszyklus** — vollautomatische Ausstellung und Erneuerung über CASTLE ACME (RFC 8823), ohne Nutzerinteraktion. Die CASTLE-PKI gilt bei Empfängern nicht von Haus aus als vertrauenswürdig: vorher mit ihnen abstimmen oder gleich kostenpflichtige Zertifikate nehmen. Mit eigenem DigiCert-CertCentral-Konto bestellt und erneuert das Gateway ebenfalls selbst (verfügbar, noch nicht im Betrieb erprobt). *Kostenpflichtige Zertifikate über den Signature Hub sind in Vorbereitung, Certum und SwissSign als Anbieter ebenso.*
- **Automatische Verlängerung mit Ankündigung** — je Postfach einschaltbar (nach einer Sammelbestellung gesetzt). Bestellt wird 14 Tage vor dem Ablauf (einstellbar unter Einstellungen → S/MIME), angekündigt 14 Tage vor der Bestellung. Wird die Automatik später eingeschaltet, bestellt das Gateway sofort. Die Ankündigung geht an die Verwaltung, wenn der Postfachinhaber eingewilligt hat, dass das Gateway für ihn bestellt, sonst an ihn selbst; sie enthält einen Link, der die Verlängerung abschaltet.
- **Empfänger-Zertifikate einsammeln** — öffentliche Zertifikate externer Korrespondenten werden aus eingehender signierter Post gewonnen, sodass sich später ohne manuellen Import an sie verschlüsseln lässt.
- **Sicheres E-Mail-Portal** — hat ein Empfänger kein Zertifikat, kann verschlüsselte Post über eine Webseite des Gateways (mit Einmalcode per E-Mail) zugestellt werden, statt zu scheitern oder im Klartext zu gehen. Das E-Mail-Portal ist kein Archiv: Die gesendete Mail bleibt in den Gesendeten Elementen des Absenders, Antworten aus dem E-Mail-Portal kommen per Mail in sein Postfach, und beim ersten Öffnen erhält er eine Lesebestätigung. Die Portal-Kopie wird nach der Aufbewahrungsfrist gelöscht (Vorgabe 30 Tage). Antwortet der Empfänger im E-Mail-Portal, bekommt der Absender die Antwort als Mail; schreibt er zurück, verschlüsselt das Gateway das immer, auch ohne Add-in.
- **`#enc` intern normal zustellen** *(optional)* — sind alle Empfänger intern, stellt das Gateway die Mail S/MIME-signiert, aber unverschlüsselt zu statt über das E-Mail-Portal; eigene Postfächer haben meist kein Empfängerzertifikat. Mails mit auch externen Empfängern laufen unverändert über Verschlüsselung bzw. E-Mail-Portal.
- **Termine und Einladungen** laufen nicht über das Gateway: Exchange stellt sie direkt zu, damit sie sich annehmen und nachverfolgen lassen. Sie werden deshalb nie verschlüsselt, auch nicht mit `#enc` im Titel.

<img src="screenshots/smime-zertifikate.png" width="820" alt="S/MIME: Signaturzertifikate je Postfach mit Aussteller und Ablauf">

<img src="screenshots/smime-empfaenger.png" width="820" alt="S/MIME: eingesammelte Empfänger-Zertifikate">

## Betrieb
- **Massenoperationen** — viele Postfächer auf einmal aktivieren und Zertifikate für viele zugleich bestellen/ausrollen (mit Vorschau und Kontingentprüfung).
- **SMTP-Relay** — Geräte im eigenen Netz (Drucker, Scanner, Fachanwendungen) senden über das Gateway wie über einen lokalen Exchange-Server. Nur im Rückweg-Modus *SMTP Port 25*, also nicht in Azure; dort liefern Geräte mit eigenem Login auf Port 587 ein (Sende-Identitäten).
- **Direktversand** — externe Post geht über einen eigenen Postfix-Container statt über Exchange Online hinaus: Massenversand von der eigenen IP, mit eigenem Ruf und ohne Microsofts Sendegrenzen. DKIM-Signatur im Gateway je Absenderdomäne; die DNS-Prüfung wertet SPF vollständig aus und zeigt DKIM, PTR/HELO und DMARC, jeweils mit dem fehlenden Eintrag zum Kopieren. Postfix übernimmt MX-Zustellung, Warteschlange, Wiederholung bis zu fünf Tage und Unzustellbarkeitsberichte. Braucht ausgehenden Port 25 und den Rückweg-Modus *SMTP Port 25*, also nicht in Azure. Erkennt ein Inbound-Connector des eigenen Tenants die Ausgangsadresse an der IP, läuft Post an Empfänger in Microsoft 365 über das eigene Exchange Online; der zertifikatsgebundene Connector des Gateways löst das nicht aus.
- **Outlook-Add-in** — Signatur direkt im Outlook-Verfassenfenster vorschauen und auswählen; beim Lesen öffnet es den Self-Service. Der Bereich lässt sich anheften; im klassischen Outlook steht der Knopf auch ohne ausgewählte Mail bereit. Beide Aufgabenbereiche melden sich still über das Outlook-Konto an (Nested App Authentication); ein Anmeldefenster erscheint nur noch als Rückfall.
- **Signatur automatisch beim Verfassen** — ein zweites Add-in fügt die Gateway-Signatur ein, sobald eine Mail beginnt: in Outlook im Web, unter Windows (klassisch und neu) sowie in Outlook für iOS und Android (ab Version 4.2433). Bei Antworten und Weiterleitungen gilt dieselbe Regel wie im Gateway: volle Signatur beim ersten eigenen Beitrag, danach die Antwort-Signatur. Die Anmeldung läuft still, ohne Fenster.
- **Probe des Direktversands** — einmal am Tag eine Mail über genau diesen Weg an ein internes Postfach; das Gateway prüft, ob sie ankommt, ob sie im Junk-Ordner landet und wie SPF, DKIM und DMARC ausfallen. Auf Wunsch zusätzlich an bis zu fünf externe Testpostfächer (etwa bei Gmail und Outlook.com); dort zeigt das Zustellprotokoll, ob der fremde Server die Mail annimmt.
- **Änderungsprotokoll** — unter *Protokolle → Änderungen* steht, wer wann was am Gateway geändert hat, bei Einstellungen und Postfächern mit altem und neuem Wert. Geheimes ist verdeckt. Filter nach Bereich, Konto und Zeitraum, Ausgabe als CSV, Aufbewahrung einstellbar (Vorgabe 365 Tage).
- **DMARC-Auswertung** *(Vorschau)* — liest die DMARC-Sammelberichte (RFC 7489), die Empfänger wie Google, Microsoft oder Yahoo täglich an die `rua=`-Adresse schicken: alle sechs Stunden, nur lesend, außerhalb des Mailpfads. Zeigt je Domäne die absendenden Quellen (mit Rückwärtsnamen und erkanntem Absender wie dieses Gateway, Exchange Online, Google oder bekannte Versanddienste) und Befunde in drei Stufen mit Empfehlung — etwa nicht bestandene, aber zugestellte Mails, DMARC nur über SPF oder `p=none`. Jeder Befund klappt die tragenden Berichtszeilen auf (Tag, Melder, SPF-/DKIM-Domäne, Disposition) und gleicht mit dem Mailprotokoll ab. Neue Befunde der Stufen hoch und mittel meldet das Gateway einmal per Mail; Tagesbericht und Abnahme führen eine eigene Zeile. *Protokolle → DMARC*; aktiv, sobald dort ein Ziel eingetragen ist (ab Werk leer). Als Ziel taugt ein Postfach, auch ein geteiltes, oder eine Microsoft-365-Gruppe; für eine Gruppe braucht die Gateway-App zusätzlich `Group-Conversation.Read.All` (gilt für alle Gruppen, nicht per RBAC for Applications eingrenzbar). Grenzen: Die Auswertung kennt nur, was die Melder schicken — freiwillige Angaben wie Empfängerdomäne oder Grund fehlen bei manchen Meldern; Befunde und Empfehlungen werden noch abgestimmt.
- **EXO-Ausfallschutz** *(PREVIEW, ab Werk aus)* — Plan B für einen Ausfall von Exchange Online. Das Gateway hält eine Kopie von Posteingang und Gesendeten Elementen der letzten Tage, dazu Kalender und auf Wunsch persönliche Kontakte, und führt sie alle 15 Minuten nach. Wird der Notfall ausgerufen (ein Knopf mit Rückfrage), geht Post, die das Gateway sonst an Exchange übergäbe, in diese Kopie und über den Direktversand hinaus; Post von außen nimmt das Gateway dann selbst an — mit Empfängerprüfung, Greylisting, Grenzen je Absendernetz und Mail (Empfänger, Größe, Anzahl je Stunde) und SPF/DKIM/DMARC. Die Postfächer lesen und schreiben in einem Webmail unter `/notfall`, auch als Teams-App; Anmeldung mit dem AD-Kennwort und einem zweiten Faktor (TOTP). Nach dem Ausfall spielt das Gateway Neues an Exchange zurück. Eine Probegruppe sieht das Webmail schon vorher (Probealarm). Einschalten: *Einrichtung → Modus & Funktionen → EXO-Ausfallschutz vorbereiten*, danach erscheint der Menüpunkt **EXO-Ausfallschutz**. Voraussetzungen: Direktversand für den Ausgang, ein erreichbarer AD-Verzeichnisdienst (LDAP) für die Anmeldung; mit eingeschaltetem Schalter zusätzlich `Contacts.Read` (optional). Ausgeschaltet antworten alle Notbetrieb-Routen mit 404 und der Abgleich ruht; eine noch liegende Kopie lässt sich zurückspielen oder löschen. Grenzen: Die Kopie umfasst nur das Zeitfenster der letzten Tage; Mailprogramme (IMAP, Senden über 587) sind vorerst nicht angebunden.
- **Regelprobe** — belegt mit einem echten Durchlauf, ob die Transportregel Post eines Postfachs schon zum Gateway leitet. Exchange übernimmt neue Mitglieder der Verteilerliste erst nach bis zu rund drei Stunden; die Probe zeigt, wann es so weit ist.
- **Teams-App per Knopf aktualisieren** — steht im Teams-Katalog eine ältere Fassung, lädt das Gateway die neue nach Anmeldung eines Teams-Admins selbst hoch.
- **Abnahme** — *Einrichtung → Verbindungstest & Abnahme* prüft die Anlage als Ganzes (Außenadresse, TLS, Anmeldung, Exchange-Rechte, Postfächer, Rückweg, Vorlagen, Benachrichtigung, Add-in-Anmeldung) und nennt bei jeder Lücke, was zu tun ist.
- **Berechtigungen prüfen und nachtragen** — der Assistent zeigt je Berechtigung der App-Registrierung, ob sie tatsächlich erteilt ist, und trägt fehlende per Admin-Anmeldung nach, ohne Secret und Zertifikat zu ändern.
- **Anpassbare Mails an Nutzer** — Portal-Benachrichtigung, Portal-Antwort und Erneuerungsaufforderung sind Vorlagen im selben Editor wie die Signaturen.
- **Anmeldung und Rollen** — Anmeldung über Entra ID mit den Rollen Admin, Signatur-Editor (Vorlagen), Kampagnen-Manager und Self-Service; ein lokaler Notfallzugang bleibt.
- **Dashboard & Überwachung** — Mailstatistik, S/MIME-Zähler, Zertifikatsablauf, RAM/Platte/Log-Überwachung.
- **Graph++: Eingang per Graph statt IMAP** *(Vorschau)* — bearbeitete Post von außen (vor allem entschlüsselte S/MIME-Post) wird als empfangene Mail über die Graph-API angelegt statt per IMAP abgelegt, mit Absender, Message-ID, Zeiten und Unterhaltung; IMAP bleibt Rückfall.
- **Selbst gehostet oder in Azure** — jeder x64/ARM64-Host (auch Raspberry Pi) oder vollständig in Azure ohne ausgehenden Port 25.
- **Hell-/Dunkelmodus**, nutzbar bis 320 px Breite.
- **Nicht in Suchmaschinen** — jede Antwort der Weboberfläche trägt `X-Robots-Tag: noindex, nofollow`.

<img src="screenshots/postfaecher.png" width="820" alt="Postfächer: Signatur, S/MIME und Vorlagen je Postfach">

<img src="screenshots/relay.png" width="820" alt="SMTP-Relay: Geräteliste mit Adresse, DNS-Name, Kommentar und TLS der letzten Einlieferung">

---

## S/MIME Signierung & Verschlüsselung

Mails können pro Absender digital signiert und/oder verschlüsselt werden.

1. PFX-Zertifikat über die Web-UI unter **S/MIME → Importieren** hochladen
2. Zertifikat beim Postfach importieren (S/MIME muss dort eingeschaltet sein); mehrere Zertifikate pro Adresse möglich
3. Betriebsart *SMTP Port 25* oder *Graph++* wählen; *Graph-only* und *Nur Add-in* können kein S/MIME

**Azure Key Vault Integration:**  
Private Schlüssel können optional in Azure Key Vault gespeichert werden. Das Gateway signiert dann via Key Vault Sign API – auslesen lässt sich der private Schlüssel dort nicht. Zu jedem Zertifikat sucht es den passenden Schlüssel; liegt er nicht im Key Vault, etwa nach einer Erneuerung, signiert es mit dem lokalen. Im Modus „Mit Sicherung“ (`KV_KEY_MODE=fallback`) bleibt eine Kopie auf dem Gateway für den Ausfall, im Modus „Strikt“ nicht. EC-Schlüssel, zum Beispiel von CASTLE, bleiben immer auf dem Gateway: Azure Key Vault kann damit nur signieren, keine Mails entschlüsseln.

Für die Verschlüsselung werden Empfänger-Zertifikate separat verwaltet (Bereich "Empfängerzertifikate").

---

## S/MIME-Zertifikate: Bezug und Erneuerung (CASTLE ACME)

Das Gateway überwacht Zertifikatsablaufdaten und kann Erneuerungen anstoßen. Je Postfach wählst du einen Bezugsweg.

### Verfügbare Bezugswege

| Bezugsweg | Typ | Beschreibung |
|---|---|---|
| **Anderweitig besorgen und hier hochladen** | manuell | Benutzer erhält E-Mail mit Link zum Portal der Zertifizierungsstelle und Link zum Hochladen |
| **CASTLE (RFC 8823)** | vollautomatisch | ACME-Auftrag wird automatisch platziert, Zertifikat wird ohne Benutzerinteraktion importiert |

### CASTLE ACME – Ablauf

```
Gateway          CASTLE ACME              Exchange Online (Postfach)
   │                  │                           │
   │── new-order ────►│                           │
   │◄── authz ────────│                           │
   │                  │── Challenge-E-Mail ───────►│
   │                  │   Subject: "ACME: <token>" │
   │◄── Graph API inbox poll (alle 30 s) ─────────│
   │── Graph sendMail (Re: ACME: …) ──────────────►│
   │                  │   (Exchange → Connector → Gateway → rebuild → CASTLE MX)
   │                  │◄── RFC 8823-konforme Antwort
   │── trigger_challenge ──►│                      │
   │── finalize (CSR) ─────►│                      │
   │◄── Zertifikat (PEM) ───│                      │
   │── importiert Zertifikat, Admin-Benachrichtigung
```

**Warum Graph API Polling statt SMTP-Intercept:**  
Der MX-Record der Betreiberdomain zeigt auf Exchange Online — die Challenge-E-Mail geht direkt ins Postfach, ohne den Gateway zu passieren. Das Gateway pollt daher aktiv das Postfach via Graph API.

**Kein Port 25 / kein ACS nötig:**  
Die Challenge-Antwort wird per `Graph sendMail` gesendet. Exchange routet die Antwortmail über den Outbound-Connector zurück durch das Gateway — der Handler erkennt `Subject: Re: ACME:` und baut ein RFC 8823-konformes MIME mit CRLF neu auf. Damit gelangt die Antwort zu CASTLE – ohne direkten Port-25-Zugang.

---

## Signatur-Templates

Signaturen lassen sich auf zwei Wegen pflegen:

- **Baukasten** — ein visueller Editor in der Oberfläche setzt die Signatur aus
  Bausteinen zusammen (Name, Kontaktzeilen, Logo, Trennlinie, Zwei-Spalten,
  Kasten mit runden Ecken, Social-Links, Anschrift, Badge, freies HTML) mit
  Live-Vorschau. Logos werden als Base64-Data-URI **eingebettet**. Bestehendes
  Signatur-HTML kann eingefügt werden und wird **zurück in Bausteine zerlegt**
  (Rück-Konvertierung), sodass sich eine vorhandene Signatur übernehmen lässt.
  Banner und Disclaimer sind eigene Vorlagen und getrennt zuweisbar.
- **HTML/Plaintext direkt** — die Vorlagen liegen unter `./templates/`, sind per
  Volume gemountet und wirken sofort ohne Rebuild.

Zugewiesen werden Signatur, Antwort-Signatur, Banner und Disclaimer global, je
Postfach oder per **Richtlinie/Gruppe** (interne Postfach-Gruppen,
„erste Regel gewinnt").

### Verfügbare Jinja2-Variablen (`{{ user.* }}`)

| Variable | Quelle |
|---|---|
| `user.displayName` | Graph `displayName` |
| `user.givenName`, `user.surname` | Graph `givenName`, `surname` |
| `user.jobTitle` | Graph `jobTitle` |
| `user.department` | Graph `department` |
| `user.companyName` | Graph `companyName` |
| `user.mail` | Graph `mail` |
| `user.phone` | Graph `businessPhones[0]` |
| `user.mobilePhone` | Graph `mobilePhone` |
| `user.officeLocation` | Graph `officeLocation` |
| `user.streetAddress`, `user.postalCode`, `user.city`, `user.state`, `user.country` | Graph, gleichnamig |
| `user.website` | `USER_WEBSITES`-Override → `businessHomePage` → `extensionAttribute1` |
| `user.bookingsUrl` | `USER_BOOKINGS`-Override → `extensionAttribute2` |

**Angaben des Bearbeiters:** `{{ user.* }}` steht für die Angaben des Postfachs.
Dieselben Felder gibt es als `{{ bearbeiter.* }}` für die Angaben des Bearbeiters.
Im eigenen Postfach sind beide dieselbe Person. Verschieden sind sie nur, wenn
jemand in einem fremden oder geteilten Postfach schreibt.

**Eigene Variablen:** Zusätzlich lassen sich in der Oberfläche eigene Felder
definieren, die aus einem beliebigen Entra-Attribut, einer Gruppen-Zuweisung
oder einem Benutzer-Override gefüllt werden. Jede gibt es zweimal:

| Variable | Inhalt |
|---|---|
| `custom_u.<name>` | Angaben des Postfachs (wie `user.*`) |
| `custom_b.<name>` | Angaben des Bearbeiters (wie `bearbeiter.*`) |
| `custom.<name>` | alter Name für `custom_u.<name>`, gilt weiter |

Einzelne Werte können pro Postfach überschrieben werden; ein Override gilt für
die Person selbst, also auch als `custom_b.*`, wenn sie für ein geteiltes
Postfach schreibt. Die vollständige Liste steht unter *Einstellungen →
Signatur → Variablen für Vorlagen* (mit „Erweiterte Einstellungen“). Im Vorlagen-Editor setzt ein gewählter Vorschlag
die Klammern `{{ … }}` selbst, außer der Cursor steht schon in einem Ausdruck.

---

## Mail-Typen

Das Gateway verarbeitet alle gängigen MIME-Formate korrekt:

- **HTML-Mails** – Signatur wird vor `</body>` eingefügt
- **Nur-Text-Mails** – werden zu `multipart/alternative` konvertiert (Text + HTML)
- **TNEF/Winmail.dat** (Outlook RTF) – wird entpackt, HTML-Body extrahiert oder aus Plaintext rekonstruiert
- **Multipart-Mails** – HTML- und Textteile werden jeweils separat ergänzt

---

## Gesendete Elemente (Sent Items)

Gibt das Gateway eine Mail per Graph an Exchange zurück, legt Exchange beim Absender eine zweite Kopie an. Das Gateway entfernt sie kurz nach dem Versand, es bleibt genau eine Fassung:

- `SENT_ITEMS_UPDATE` aus (Vorgabe): das Original ohne Signatur
- `SENT_ITEMS_UPDATE` an: die Fassung mit Signatur
- `SENT_ITEMS_UPDATE` an, Mail digital signiert: das Original, ergänzt um Signatur, Banner und Disclaimer. Das Siegel der digitalen Signatur hat nur die Mail beim Empfänger. So lässt sich die Mail aus „Gesendete Elemente“ auch im klassischen Outlook erneut senden; das Gateway signiert sie dabei neu.
- verschlüsselte Mails: immer eine lesbare Fassung

**Voraussetzung:** `Mail.ReadWrite` Application Permission mit Admin Consent.
