# Changelog — EXO Signature Gateway

Format: `v[VERSION] — [Datum] — [Kurzbeschreibung]`  
Wichtige Bugfixes werden mit Ursache dokumentiert.

---

## v1.10.93 — 2026-11-09 — Abnahme ohne Dauerfloskeln; keine falsche Rückadressen-Meldung

- **Anmeldung prüfen (SSO):** Nach jeder Einrichtung meldete die Prüfung, die
  hinterlegten Rückadressen „wichen vom Stand in Azure ab und wurden
  nachgezogen“. In Azure war dabei nichts falsch: Die Einrichtung merkte sich
  nur einen Teil der Rückadressen, die Prüfung verglich alle. Beide benutzen
  jetzt dieselbe Definition, und das Auffrischen der Anzeige geschieht still.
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
  Berechtigungen. Die Rollenvergabe an den Bypass-Wächter benutzt dieselbe
  Prüfung statt einer eigenen Kopie.

**Zu tun:** nichts.

## v1.10.84 — 2026-11-08 — Einrichtungs-Anmeldung nur für Gateway-Admins; abgelehntes Zertifikat wird gemeldet

- **Sicherheit:** Der Beginn der Einrichtungs-Anmeldung (`/auth/start`,
  `/auth/start-redirect`) war ohne Anmeldung am Gateway erreichbar. Nach der
  Rückkehr von Microsoft schreibt dieser Ablauf im Gateway Tenant und
  App-Registrierung und trägt das angemeldete Konto als Admin ein. Damit
  konnte ein Konto, das sich bei Microsoft anmelden kann, ohne Rechte am
  Gateway Admin werden oder die Anbindung an Entra umstellen. Beide Adressen
  verlangen jetzt eine Admin-Sitzung, wie die Einrichtungsseite selbst.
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
- Die Abschlussfenster der Anmeldeabläufe (Einrichtung, Azure-Verbindung,
  Berechtigungen, Wächter) sind ein gemeinsamer Baustein. Zwei davon setzten
  den Fehlertext, oft eine Antwort von Microsoft Graph, unmaskiert in die
  Seite.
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
  der so nicht beschriftet war. Ein Test prüft jetzt, dass jeder in Meldungen
  genannte Weg der Form → „Beschriftung“ als Knopf oder Link existiert.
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

## v1.10.81 — 2026-11-07 — Prüfstand nachgezogen

- Interner Prüfstand der Code-Kopien angepasst; keine Änderung am Verhalten.

**Zu tun:** nichts.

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

## v1.10.79 — 2026-11-07 — Routenverzeichnis nachgezogen

- Die Momentaufnahme der Routen kennt den Endpunkt von „Erneut prüfen“ (v1.10.78).

**Zu tun:** nichts.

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
- Assistent, S/MIME-Eingangsregeln: Text geglättet.
- Installationsanleitung: Nach dem Zertifikat auf der Einrichtungsseite
  startet das Gateway selbst neu (kein `docker compose restart` nötig); der
  Azure-Abschnitt verweist auf den richtigen Schritt.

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
  (`sshKeyName`). Alle drei Wege sind in Azure ausgerollt und geprüft.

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
- Die Prüfung der örtlichen Admin-Anmeldung stand bisher dreimal im Code, mit
  unterschiedlicher Bremse gegen Fehlversuche: Das Formular bremste nach
  Adresse und Benutzer, HTTP-Basic nur nach Adresse, die Anmeldung an
  `/setup` gar nicht. Alle vier Stellen nutzen jetzt dieselbe Prüfung mit
  derselben Bremse und demselben Eintrag im Anmeldeprotokoll.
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

## v1.10.69 — 2026-11-02 — Doku: Direktversand an Empfänger in Microsoft 365 richtig eingegrenzt

- v1.10.68 beschrieb, Post an Empfänger in Microsoft 365 laufe beim
  Direktversand immer über Exchange Online des eigenen Tenants, weil der
  Inbound-Connector des Rückwegs die Ausgangsadresse erkenne. Das stimmt nur
  für einen Inbound-Connector, der Absender an der IP erkennt
  (`SenderIPAddresses`), etwa den eines separaten Relays auf derselben
  Adresse. Der Inbound-Connector, den das Gateway anlegt, prüft das
  Zertifikat (`TlsSenderCertificateName`). Postfix legt beim Direktversand
  keines vor, und die Zuordnung zum eigenen Tenant entfällt.
- README, Funktionsübersicht und Betrieb nennen jetzt diese Bedingung und die
  Abhilfe: den IP-gebundenen Connector auf ein Zertifikat umstellen oder den
  Direktversand über eine andere Ausgangsadresse schicken.

**Zu tun:** Nutzt du den Direktversand, prüfe im Exchange Admin Center unter
*Nachrichtenfluss → Connectors*, ob ein Inbound-Connector die Ausgangsadresse
des Gateways als IP führt.

## v1.10.68 — 2026-11-02 — Doku: Direktversand in README, Funktionsübersicht und Betrieb

- Der Direktversand (seit v1.10.20) stand bisher nur im Changelog. README und
  Funktionsübersicht stellen ihn jetzt als Weg für Massenversand vor: von der
  eigenen IP, mit eigenem Ruf und ohne die Sendegrenzen von Exchange Online.
  Beschrieben sind DKIM im Gateway, die DNS-Prüfung (SPF, DKIM, PTR/HELO,
  DMARC) und die Voraussetzungen: ausgehender Port 25 und der Rückweg-Modus
  *SMTP Port 25*.
- *Betrieb → Domänen-Routing* hat einen eigenen Abschnitt mit den
  Einrichtungsschritten.
- Neu dokumentiert ist eine Grenze bei Empfängern in Microsoft 365 und
  IP-gebundenen Inbound-Connectoren (in v1.10.69 genauer gefasst).

**Zu tun:** Nichts.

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

## v1.10.66 — 2026-11-02 — Doku: SMTP-Relay nach Rückweg-Modus und in Azure eingeordnet

- README, Funktionsübersicht und Betrieb sagen jetzt ausdrücklich: Das Relay
  nach Geräteadresse arbeitet nur im Rückweg-Modus *SMTP Port 25*. Die Modi
  Graph-only und Graph++ lehnen es mit `451 4.3.2` ab, weil Graph immer als
  ein Postfach sendet und ein Gerät keines hat. In Azure ist ausgehender
  Port 25 gesperrt, dort gibt es deshalb kein Relay nach Adresse.
- Die Einlieferung mit eigenem Login auf Port 587 (Sende-Identitäten) läuft
  dagegen in jedem Modus, auch in Azure.

**Zu tun:** Nichts.

## v1.10.65 — 2026-11-02 — Betrieb: Größentabelle an die empfohlene Azure-VM angeglichen

- Die Größentabelle in *Betrieb → Dimensionierung* nannte für „Klein“ und
  „Mittel“ noch `B2ps_v2`. Die empfohlene Größe ist aber `B2pls_v2` (4 GB),
  und `B2ps_v2` hat 8 GB, passte also nicht zu „2 GB“. Jetzt steht dort
  `B2pls_v2`, als x64-Alternative `B1ms` bzw. `B2s`.

**Zu tun:** Nichts.

## v1.10.64 — 2026-11-02 — README: Hinweis zur Vertrauenswürdigkeit der CASTLE-Zertifikate

- README und Funktionsübersicht sagen jetzt dazu, dass die CASTLE-PKI bei
  Empfängern nicht von Haus aus als vertrauenswürdig gilt. Stimme dich vorher
  mit den Empfängern ab, oder nimm gleich kostenpflichtige Zertifikate.

**Zu tun:** Nichts.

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

## v1.10.62 — 2026-11-02 — README: DigiCert-Direktanbindung als noch nicht im Betrieb erprobt kennzeichnen

- Die Bestellung über das eigene DigiCert-CertCentral-Konto ist vorhanden,
  wurde aber noch nicht gegen ein echtes Konto im Betrieb erprobt. README und
  Funktionsübersicht sagen das jetzt dazu.

**Zu tun:** Nichts.

## v1.10.61 — 2026-11-02 — README: Bezugswege für S/MIME-Zertifikate

- README und Funktionsübersicht nennen die Wege, auf denen das Gateway
  S/MIME-Zertifikate bekommt: kostenlos und automatisch über CASTLE ACME,
  Import vorhandener PFX/P12-Zertifikate, Bestellung über das eigene
  DigiCert-CertCentral-Konto. Kostenpflichtige Zertifikate über den Signature
  Hub sind in Vorbereitung, mit Certum und SwissSign als Anbietern.

**Zu tun:** Nichts.

## v1.10.60 — 2026-11-02 — Abwesenheit: Disclaimer wahlweise unter der Notiz; Hinweis zur App-Leiste im klassischen Outlook

- **Disclaimer unter der Abwesenheit:** Neuer Schalter *Abwesenheit →
  „Zugewiesenen Disclaimer unter die Abwesenheit hängen“*
  (`OOO_APPEND_DISCLAIMER`, Vorgabe aus). Bisher ließen sich unter die
  Abwesenheitsnotiz nur Signatur und Banner hängen, der Disclaimer mit den
  Pflichtangaben nie. Die Reihenfolge ist wie im Mailweg: Signatur, Banner,
  Disclaimer. Die Vorschau im Self-Service zeigt den Disclaimer, sobald der
  Schalter an ist.
- **Dokumentation:** Zeigt das klassische Outlook keine linke App-Leiste (und
  fehlt „Apps in Outlook anzeigen“ unter *Datei → Optionen → Erweitert*), lässt
  sich die App nicht anheften. Abhilfe ist der Registry-Wert
  `EnableAppsInOutlook = 1` unter
  `HKCU\Software\Microsoft\Office\16.0\Outlook\Preferences`, beschrieben in
  *Betrieb → Outlook-Add-in und App bereitstellen*.

**Zu tun:** Nichts. Willst du den Disclaimer unter der Abwesenheit, schalte ihn
unter *Abwesenheit* ein.

## v1.10.59 — 2026-11-02 — README: Wege zum Ein- und Ausschalten der Abwesenheit

- Als Wege zum Ein- und Ausschalten der Abwesenheit nennen README und
  Funktionsübersicht jetzt Kalendertermine, den Self-Service mit Vorschau und
  den Admin. Eine selbst in Outlook gesetzte Abwesenheit funktioniert
  weiterhin und erscheint in der Live-Übersicht.

**Zu tun:** Nichts.

---

## v1.10.58 — 2026-11-02 — README: Abwesenheit aus dem Kalender genauer beschrieben

- README und Funktionsübersicht beschreiben die Kalender-Automatik jetzt
  vollständig: Ein mehrstündiger, als „Abwesend“ markierter Termin schaltet
  die Abwesenheit für seinen Zeitraum ein und danach wieder aus. Die
  Mindestdauer ist einstellbar (4, 6, 8, 12 Stunden oder ganztägig, Vorgabe 8).
  Die Automatik ist opt-in und je Postfach übersteuerbar. Am Verhalten ändert
  sich nichts.

**Zu tun:** Nichts.

---

## v1.10.57 — 2026-11-01 — README: Einsatzfall des SMTP-Relays

- Die Beschreibung des SMTP-Relays nannte die Geräteliste und den Login auf
  Port 587 als gleichwertige Wege. Das Relay erkennt Geräte auf Port 25 an
  ihrer Quell-IP; das geht nur, wenn Gateway und Geräte im selben Netz
  stehen. Ein Gateway in Azure sieht nur die öffentliche Adresse des
  Kundennetzes, dort bleibt der Login auf 587, für den jedes Gerät umgestellt
  werden muss. Die README nennt jetzt den Betrieb im eigenen Netz als
  Einsatzfall und ordnet 587 entsprechend ein. Am Verhalten ändert sich nichts.

**Zu tun:** Nichts.

---

## v1.10.56 — 2026-10-31 — Azure-Vorlage nach Marketplace-Richtlinie 300.4.4

- Die Vorlage belegt den SSH-Benutzer nicht mehr mit `azureuser` vor. Die
  Zertifizierungsrichtlinie verbietet Vorbelegungen für Benutzernamen; der
  Assistent fragt den Namen ab.
- Die Liste zulässiger VM-Größen steht nicht mehr in der Vorlage, sondern nur
  noch im Assistenten. Die Richtlinie verbietet einschließende Größenlisten in
  der Vorlage. Wer die Vorlage ohne Assistent aufruft, kann jede Größe angeben;
  `Standard_B2pls_v2` und `Standard_B2ps_v2` bekommen das ARM64-Image, alle
  anderen das x64-Image.
- Ein Test prüft diese Punkte und den Parameter `location`.

**Zu tun:** Nichts. Betrifft nur das Anlegen neuer VMs.

---

## v1.10.55 — 2026-10-31 — CI: ARM-TTK-Schritt findet das Modul

- Der mit v1.10.54 eingeführte CI-Schritt für Microsofts Vorlagenprüfung
  (ARM-TTK) brach ab, bevor er prüfte: Das Release-Archiv legt das Modul eine
  Verzeichnisebene tiefer ab als angenommen. Der Schritt sucht es jetzt im
  entpackten Archiv. Lokal nachgestellt: 49 von 49 Prüfungen bestanden; mit
  absichtlich eingebautem Fehler wird der Schritt rot.

**Zu tun:** Nichts. Betrifft nur die Prüfungen im Repository.

---

## v1.10.54 — 2026-10-31 — Azure-Vorlage: Marketplace-Paket, Microsofts Vorlagenprüfung in der CI

- **Neu: Paket für den Azure Marketplace.** `python3 tools/azure-vorlage.py
  --paket ZIEL.zip` erzeugt das Paket für ein Solution Template
  (`mainTemplate.json` und `createUiDefinition.json`) aus denselben Daten wie
  der „Deploy to Azure“-Knopf.
- **Microsofts Prüfwerkzeug für Vorlagen (ARM-TTK) läuft in der CI** und
  besteht ohne Fehler und Warnungen. Die Marketplace-Zertifizierung prüft
  nach denselben Regeln. Dafür geändert:
  - API-Versionen auf `2025-04-01` (VM) und `2025-05-01` (Netzwerk); die
    bisherigen waren älter als zwei Jahre. Eine Testbereitstellung damit legt
    die VM unverändert an: Sicherheitstyp „Standard“, Datenträger über SCSI.
  - Im Assistenten haben alle Felder einen Hinweistext, der SSH-Benutzer hat
    keine Vorbelegung mehr, und der SSH-Schlüssel hat eine Längengrenze.
- Die Testbereitstellung hat auch den Weg geprüft, auf dem cloud-init den
  Update-Watcher über `install-update-watcher.sh` einrichtet (seit v1.10.49):
  Dienst aktiv und beim Start eingeschaltet, Gateway nach etwa drei Minuten
  bereit.

**Zu tun:** Nichts. Betrifft nur das Anlegen neuer VMs.

---

## v1.10.53 — 2026-10-31 — Azure-Assistent: Größenauswahl kennzeichnet statt filtert

- **Korrektur zu v1.10.52.** Die Größenauswahl des Assistenten blendet nicht
  verfügbare Größen nicht aus, wie dort beschrieben. Sie listet alle
  Kandidaten und kennzeichnet die im Abo und in der Region gesperrten mit
  einem Hinweis (i): „Größe nicht verfügbar … NotAvailableForSubscription“.
  Im Portal geprüft; die Kennzeichnung stimmte mit der Verfügbarkeitsabfrage
  des Abos überein. Tooltip und `docs/installation.md` sagen jetzt, dass du
  eine Größe ohne Hinweis wählst. Wählst du trotzdem eine gesperrte, lehnt
  Azure sie bei der Prüfung ab, bevor etwas angelegt wird.
- `docs/installation.md` nennt das Feld für die SSH-Quelle mit seiner
  Beschriftung im Assistenten (*SSH erlaubt von*).

**Zu tun:** Nichts. Betrifft nur das Anlegen neuer VMs.

---

## v1.10.52 — 2026-10-31 — Azure-Vorlage: Größenauswahl im eigenen Abo, Assistent im Portal

- **Neu: Assistent beim „Deploy to Azure“-Knopf** (`deploy/azure/createUiDefinition.json`).
  Er fragt VM-Name, Größe, SSH-Benutzer, öffentlichen SSH-Schlüssel und die
  erlaubte SSH-Quelle ab und prüft die Eingaben schon im Portal. Die
  Größenauswahl zeigt nur Größen, die in deinem Abo und in der gewählten
  Region verfügbar sind; vorgeschlagen wird `Standard_B2pls_v2`.
- **Korrektur zu v1.10.50.** Welche VM-Größen verfügbar sind, legt Azure je
  Abo, Region und Zone fest. Die Liste aus v1.10.50 beruhte auf der
  Verfügbarkeit in einem einzigen Abo und sagte über andere Abos nichts aus.
  Auch die Begründung dort stimmte nicht: Eine nicht verfügbare Größe lässt
  die Prüfung der Vorlage scheitern, bevor etwas angelegt wird, nicht erst das
  Anlegen der VM. Die Vorlage führt jetzt eine Kandidatenliste, aus der der
  Assistent filtert: ARM64 `Standard_B2pls_v2`, `Standard_B2ps_v2`, x64
  `Standard_B2als_v2`, `Standard_B2as_v2`, `Standard_B2s`, `Standard_B2ms`.
- `Standard_D2als_v6` ist nicht mehr dabei. Die Reihe läuft nur mit
  NVMe-Datenträgern und verlangt beschleunigte Netzwerkanbindung; beides setzt
  die Vorlage nicht, die Bereitstellung wäre gescheitert. Das Beispiel in
  `azure-vm-setup.ps1` nennt jetzt `Standard_B2als_v2`.
- Ein Test prüft, dass der Assistent jeden Pflichtparameter der Vorlage
  liefert und dieselben Größen anbietet, die die Vorlage annimmt.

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
- `tools/legal-sync-check.py --fix` entfernt in der Betreiber-Kopie jetzt auch
  abgelöste Fassungen, statt sie liegen zu lassen.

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
  eine eigene Fassung mitzuführen, und die Vorlage bettet sie ein
  (`tools/azure-vorlage.py`). Ein Test hält Vorlage, Skript und Quelle
  gleich, einschließlich der geöffneten Ports. Den Update-Watcher richtet
  cloud-init über `install-update-watcher.sh` ein, wie auf jedem anderen
  Host. Die systemd-Unit stand vorher zweimal im Repository.
- `azure-vm-setup.ps1`: Vorgabegröße `Standard_B2pls_v2` statt
  `Standard_B2ps_v2` (gleiche Leistung, halber Preis, im Betrieb erprobt).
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
  ihn Outlook dort selbst setzt. In Outlook Classic geprüft: dieselbe Antwort
  ohne Absatz ohne Linie, mit Absatz mit Linie. Der Absatz liegt innerhalb der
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

## v1.10.46 — 2026-10-26 — Add-ins: Zuweisung an alle, frische Sitzung zum Testen; Soll-Abgleich prüft die Loop-Kennung

- **Neu: Hinweis auf zwischengespeicherte Add-ins.** Eine schon offene
  Outlook-Sitzung, vor allem Outlook im Web, merkt eine neue Bereitstellung
  über *Integrierte Apps* nicht. Das Verfassen-Add-in fügt dort dann nichts
  ein, obwohl es richtig bereitgestellt ist. *Einrichtung → Outlook-Add-in*
  und `docs/betrieb.md` sagen jetzt: zum Testen ab- und neu anmelden. Als
  Nachweis gilt die Zeile `Verfassen-Add-in: Signatur … geliefert` im
  Protokoll. `Get-App` zeigt Bereitstellungen über *Integrierte Apps* nicht.
- **Neu: Anheften in Outlook Schritt für Schritt mit Bild, dazu Bilder aus Outlook für iOS** in
  `docs/betrieb.md`, um die Anleitung an die Nutzer weiterzugeben.
- **Geändert: Add-ins und App für alle Benutzer zuweisen.** *Einrichtung →
  Outlook-Add-in* empfiehlt jetzt an allen drei Stellen (Knopf, Verfassen,
  App) die Zuweisung *Alle Benutzer* statt der Verteilerliste. Bei Postfächern,
  die das Gateway nicht betreut, hat das Add-in nichts zu tun. Eine engere
  Zuweisung bringt also keinen Vorteil.
- **Neu: Die README verweist auf die Anleitung** zum Bereitstellen und
  Anheften.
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
- **Neu: `tools/tenant_soll_check.py` prüft das Muster der Loop-Ausnahme.**
  Bisher prüfte es nur den Namen der Kopfzeile, nicht das Muster aus v1.10.44.
  Ein altes `1` oder die Kennung eines anderen Tenants fiel so nicht auf. Jetzt
  prüft es die Route-Regel und die eingehenden S/MIME-Regeln gegen dieselbe
  Ableitung, die das Gateway setzt (`loop_detector.muster_fuer`). Ohne
  `TENANT_ID` meldet es einen Hinweis statt still grün.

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
  Outlook-Add-ins, erschien kurz *Prüfe…*, danach aber keine Meldung. Am Ende
  der Aktion blendet die Fortschrittsanzeige sich über das Attribut `hidden`
  aus. Die Meldung danach schaltete nur die Anzeige ein, und dagegen setzt sich
  die Regel `[hidden] { display: none !important }` durch. `showMsg()` hebt
  `hidden` jetzt mit auf. Das betrifft alle 19 Stellen mit diesem Ablauf.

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
- Noch offen: Der Knopf *Redirect URI in Entra aktualisieren* kehrt über den
  internen Port zurück. Bei der Vorgabe (Port 443 nach außen) ist der nicht
  erreichbar. Nutze bis dahin den Weg über die Berechtigungsbox.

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
  Aliasdomänen wie `firma.de` fehlen ihr ohne Postfachliste. Post an Kollegen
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

## v1.10.17 — 2026-10-21 — Hinweiszeilen in Tabellen einheitlich; doppelter Code zusammengeführt

- **Hinweiszeilen in Tabellen** sehen jetzt überall gleich aus, gedämpft oder
  bei Fehlern rot. Gemeint sind Zeilen wie „Noch keine Kampagne“, „Wird
  geladen …“ oder „Liste nicht abrufbar“. Bisher gab es vier Stile, und auf
  der Abwesenheitsseite erschien ein Ladefehler grau wie ein normaler Hinweis.
  Betroffen sind die Relay-Seite, Kampagnen, Abwesenheit, Gruppen und
  Gruppen-Regeln bei den Postfächern sowie das Mailprotokoll der Übersicht.
- **Zusammengeführt:**
  - In der Einrichtung: der Aufbau der Auswahllisten für Key Vault und
    Ressourcengruppe sowie die Empfehlung für den App-Pool. Diese hatte zwei
    Farben außerhalb der Palette, jetzt nutzt sie Palettentöne.
  - Auf der Relay-Seite: die Schalter einer Identität und die Anzahl über den
    Tabellen.
  - Auf der Diagnoseseite: die Zerlegung einer Mail in Kopf und Rumpf.
  - Im Portal: die Base64-Dekodierung.
  - In der Hub-Anbindung: die Prüfung einer eingegebenen Domäne.
  - Im Vorlagen-Editor: die Suche nach der Karte eines Blocks.
  - Auf der Self-Service-Seite: die Übernahme des Anmeldetokens.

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

  **Zu tun:** Aktualisiere das Gateway. Schlüssel oder Zertifikate musst du
  nicht neu ausstellen.
- **Fehler beim Laden werden angezeigt statt verschluckt.** 147 Abrufe
  der Oberfläche liefen bisher über eigenen Code statt über die gemeinsamen
  Helfer. Antwortete der Server ohne JSON, warf dieser Code, und die Anzeige
  blieb leer oder zeigte einen falschen Zustand. Das passiert etwa bei der
  Fehlerseite des Proxys während eines Neustarts oder bei einer abgelaufenen
  Anmeldung. Beispiele:
  - „Kein separates Zertifikat“ in der SMTP-Zertifikatsanzeige;
  - „Keine Benutzer konfiguriert“ bei ACME;
  - eine leere Vorschau statt einer Fehlermeldung.

  Jetzt laufen alle Abrufe über dieselben Helfer. Die Fehlermeldung des
  Servers erscheint am Ort. Ein ausgefallener Abruf wird von einer
  fachlichen Absage unterschieden. Dadurch zeigen der Kontostand, die
  Zertifikatsberechtigung, das Update-Polling und die Hub-Anbindung bei einem
  Netzausfall „nicht abrufbar“ oder warten auf den nächsten Takt. Bisher
  stand dort etwa „keine Anbindung“, oder ein Versuch wurde abgebrochen.
- Auf der **Relay-Seite** überschreibt ein Fehler beim Laden von Domänen,
  Statistik oder Protokoll nicht mehr die Geräteliste.
- Tests sperren neue Abrufe von Hand, Werte in Knopf-Aufrufen ohne
  Skript-Maskierung und von Hand gelesene Feldwerte.

**Zu tun:** Aktualisiere das Gateway (siehe Sicherheit oben). Sonst nichts.

## v1.10.15 — 2026-10-21 — Aktionen im Mailprotokoll aus einer Tabelle

- **Mailprotokoll auf der Übersicht und auf der Relay-Seite**: Name und Farbe
  einer Aktion („Signiert“, „S/MIME enc.“, „Abgewiesen“ …) kommen jetzt aus
  einer gemeinsamen Tabelle. Bisher hielt jede Seite ihre eigene Tabelle mit
  Farbwerten. Zwei dieser Farben (S/MIME verschlüsselt und entschlüsselt)
  hatten keine Entsprechung im Dunkelmodus. Die Farben stehen jetzt im
  Stylesheet, in sieben Gruppen für hell und dunkel. Verschlüsselt und
  entschlüsselt erscheinen in Blautönen statt in Türkis.
- Ein Test gleicht die Tabelle mit den Aktionen ab, die der Mail-Handler ins
  Protokoll schreibt. Eine neue Aktion ohne Namen fällt damit auf.

**Zu tun:** nichts.

## v1.10.14 — 2026-10-21 — Zustandsfarben aus dem Stylesheet; ein Schreibweg für Einstellungen

- **Kein Skript setzt mehr Farben.** Bisher färbten 39 Stellen ihre Anzeige
  per JavaScript. Diese Farben greift der Dunkelmodus nicht. Jetzt setzen die
  Skripte nur noch einen Zustand, und das Stylesheet färbt ihn in beiden Modi.
  Sichtbar wird das an:
  - **Azure-Zugriff** (*Einrichtung → Key Vault*, *Erweitert → Wächter*): Der
    Kasten wechselt bei Verbindung auf Blau. Im Dunkelmodus blieb er bisher in
    beiden Zuständen gelb. Beide Kästen sind jetzt derselbe Baustein.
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
- Tests sperren Farben aus JavaScript ganz (vorher nur gegen Zuwachs) und
  prüfen, dass jeder Zustand, den ein Skript setzt, eine Regel für den hellen
  und den dunklen Modus hat.

**Zu tun:** nichts. Rufst du `POST /api/settings/partial` selbst auf (Skript,
Automatisierung), stelle auf `POST /settings` um.

## v1.10.13 — 2026-10-21 — Knöpfe zeigen, dass sie arbeiten; Uploads und Downloads aus einem Baustein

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
- **Gemeinsame Bausteine.** Knopfaktionen, Datei-Uploads (zehn Stellen in
  sechs Seiten) und Downloads laufen über je eine Funktion statt über
  handgeschriebene Varianten auf jeder Seite. Tests verhindern neue
  Handarbeit. Der Anteil kopierten UI-JavaScripts sinkt um knapp ein Drittel.

**Zu tun:** nichts.

## v1.10.12 — 2026-10-21 — Postfächer: Banner und Disclaimer aus einem Baustein

Die Auswahl von Banner und Disclaimer in jeder Postfachzeile war zweimal
ausgeschrieben, und das Umschalten der Vorlagenrichtlinie schrieb ihren Zustand
ein drittes und viertes Mal aus. Jetzt bauen eine Funktion die Zelle und eine
zweite deren Zustand: Sperre ohne Signatur oder unter Richtlinie, unter
Richtlinie deren Wert, sonst der eigene. Das Verhalten bleibt gleich. Tests
prüfen beide Fälle und das Umschalten.

**Zu tun:** nichts.

---

## v1.10.11 — 2026-10-21 — Fehlertexte maskiert; Meldungen und Zustimmungs-Dialoge vereinheitlicht

- **Meldungskästen bleiben stehen.** Auf *Update & Backup*, *Einstellungen*
  und *S/MIME-Einstellungen* verschwanden Meldungen nach 6 Sekunden, auf den
  übrigen Seiten nicht. Eine Fehlermeldung, die verschwindet, während du
  wegsiehst, sagt nicht mehr, ob das Speichern gewirkt hat. Jetzt bleibt jede
  Meldung stehen, bis die nächste Aktion sie ersetzt. Technisch gibt es dafür
  eine gemeinsame Funktion statt sechs lokaler Kopien.
- **Meldungen im Dunkelmodus:** Folgende Meldungen setzten ihre Farbe selbst
  und blieben im Dunkelmodus dunkelrot bzw. dunkelgrün auf dunklem Grund:
  - Zustimmung zur Auftragsverarbeitung (*Erweitert*);
  - DigiCert-Einstellungen;
  - Zustimmung beim Hub-Verbinden und bei der Rechnungsstellung.

  Jetzt nutzen sie die gemeinsamen Farben, die beide Modi abdecken.
- Ein Test lässt keine neuen Stellen zu, die Farben per JavaScript setzen. Der
  verbleibende Bestand (59 Stellen in 12 Vorlagen) ist festgehalten und darf
  nur sinken.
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

  Ein Test stellt sicher, dass jeder Dialog genau die Dokumente abfragt, die
  der Server für diese Aktion verlangt. Ein weiterer Test prüft den Ablauf
  selbst: Fassung, Prüfsumme und Zusammenhang der Zustimmung, und dass die
  Aktion erst nach gespeicherter Zustimmung läuft.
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
  erfordern. Jetzt werden diese Texte überall maskiert, und ein Test lässt
  keine neue ungeschützte Stelle zu.
- **Postfächer → Add-in-Vorlagen:** Die Auswahl in der Richtlinie und die in
  jeder Postfachzeile waren zwei getrennt geschriebene, gleiche Bausteine. Jetzt
  ist es einer. Das Verhalten bleibt gleich; in der Richtlinie bricht die
  Beschriftung jetzt wie in den Zeilen nicht mehr um.

**Zu tun:** aktualisieren. Wegen der Maskierung der Fehlertexte ist das
Update empfohlen. Weitere Schritte sind nicht nötig.

---

## v1.10.10 — 2026-10-21 — Doku: Einleitung, Bilder in den Funktionen

- **README:** Die Einleitung nennt jetzt alle drei Säulen in einem Satz:
  automatische Signaturen, Abwesenheit und S/MIME, die Add-ins für Outlook auf
  PC und Handy, das SMTP-Relay mit Lernmodus als Ersatz für den lokalen
  Exchange-Server und die kostenlose Nutzung bis 100 Postfächer.
- **docs/funktionen.md:** Unter drei Bildern erschien der folgende Listenpunkt
  als roher Text, mit sichtbaren `**` und `-`. Auf GitHub reicht ein HTML-Block
  bis zur nächsten Leerzeile, und dort fehlte sie. Die Bilder stehen jetzt
  hinter den Listen. Ein Test prüft README und alle Doku-Seiten auf dieses
  Muster.

**Zu tun:** nichts.

---

## v1.10.9 — 2026-10-21 — Toter Code entfernt, zwei Anzeigefehler behoben, Kopien-Sperre in der CI

**Behoben**
- **Einrichtung → Abnahme und SSO-Prüfung:** Scheiterte der Abruf, zeigte die
  Abnahme „undefined offen, undefined ungeklärt“ statt einer Fehlermeldung.
  Die Prüfung auf einen gescheiterten Abruf griff nie. Jetzt steht dort
  „Prüfung nicht möglich“ mit dem Grund.
- **Relay → Sende-Identitäten:** Scheiterte das Speichern von *Extern* oder
  *Aktiv*, sprang der Haken zurück, aber die Fehlermeldung blieb unsichtbar.
  Sie wurde in das Kästchen selbst geschrieben. Jetzt steht sie unter der
  Tabelle.
- **Hub verbinden:** Es gab zwei Fassungen der Funktion. Die erste, beim Laden
  ersetzte, prüfte als einzige, ob die Firma angegeben ist. Jetzt gibt es eine
  Fassung, und sie prüft die Firma vor dem Verbinden. Der Server verlangt die
  Firma ohnehin, eine Lücke im Betrieb bestand also nicht.

**Entfernt (toter Code)**
- *Einrichtung*: rund 140 Zeilen Diagnose-Funktionen. Das ist eine Kopie aus
  *Diagnose*, die beim Umzug dorthin liegen blieb; nichts rief sie auf.
- Ebenso die ersetzten Fassungen von *Hub verbinden* und *Rechnungsstellung
  beantragen*.
- Fünf weitere Funktionen, die keine Seite aufruft.
- Die Darstellung der Auftragsverarbeitung (*Erweitert*) nutzt jetzt die
  gemeinsame Markdown-Darstellung statt einer Kopie. Die Ausgabe ist für alle
  Rechtstexte gleich.

**Prüfungen**
- Die Prüfung auf unbenutzte Funktionen erfasst jetzt auch die Vorlagen. Sie
  wertet dabei je Seite aus: Eine gleichnamige Funktion auf einer anderen Seite
  zählt nicht als Verwendung.
- Die CI lässt keine neuen Kopien im Oberflächen-Code mehr durch. Der Bestand
  ist als Ausgangsstand festgehalten und darf nur schrumpfen.
- Neue Tests:
  - Funktionen werden nicht mehr nach ihrer Deklaration durch Zuweisung
    ersetzt.
  - Nach `getJSON`/`postJSON` steht keine Prüfung auf `null` mehr, die nie
    greifen kann.

**Zu tun:** nichts.

---

## v1.10.8 — 2026-10-21 — Prüfwerkzeug: Kopien im Oberflächen-Code finden

Neues Werkzeug `tools/kopiencheck.js`. Es findet gleich gebaute Stücke im
JavaScript der Oberfläche, auch wenn die Variablen anders heißen. Die
bisherigen Prüfungen erkannten nur Doppelungen aus bekannten Kategorien
(HTML-Maskieren, Speichern, Meldungen). Eine Kopie, die noch niemand als
Kategorie benannt hatte, blieb unbemerkt. So lief zuletzt das Öffnen von
Anmeldefenstern auseinander. Das Werkzeug meldet vorerst nur und sperrt
nichts. Ein Selbsttest prüft, dass es Kopien mit umbenannten Variablen findet
und unterschiedliche Eigenschaften nicht als Kopie wertet.

**Zu tun:** nichts.

---

## v1.10.7 — 2026-10-21 — Fenster öffnen über einen gemeinsamen Weg

Die Oberfläche öffnete an sieben Stellen ein neues Fenster: Anmeldung in der
Einrichtung (zweimal), Azure-Zugriff (zweimal), Rechte für den Bypass-Wächter
(zweimal), Fehlende Berechtigungen erteilen, dazu Bezahlen und die
Druckansicht der Rechtstexte. Dafür gab es vier Bauweisen, die sich
unterschieden:
- in der Reihenfolge, also ob das Fenster vor oder nach der Serverantwort
  aufging;
- im Ersatzweg, wenn der Browser das Fenster blockierte;
- in der Meldung, die dann erschien oder ausblieb.

Jetzt laufen alle Stellen über zwei gemeinsame Funktionen. Sie öffnen das
Fenster im Klick selbst, laden die Adresse danach und holen das Fenster nach
vorn. Blockiert der Browser das Fenster, erscheint überall dieselbe Meldung.
Bisher versuchten einige Stellen dann ein zweites Mal, das Fenster zu öffnen,
und auch dieser Versuch scheiterte stumm.

Ein Test stellt sicher, dass es außerhalb dieser Funktionen kein eigenes
Öffnen von Fenstern mehr gibt.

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

Ein Test prüft alle Vorlagen auf Fenster, die erst nach einer Serverantwort
geöffnet werden.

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

## v1.10.3 — 2026-10-20 — Dokumentation neu gegliedert

Das README stellt das Gateway jetzt in Kürze vor: was es kann, mit Bildern,
wie es arbeitet und wie du es startest. Zentrale Abwesenheit und die
Steuerung aus Outlook auf PC und Handy (Self-Service und Signatur
automatisch beim Verfassen) stehen ganz oben. Die Einzelheiten liegen unter
`docs/`:

- **[Funktionen](docs/funktionen.md):** Signaturen, Zuweisung, Abwesenheit,
  Self-Service, S/MIME, Vorlagen und Variablen, Mail-Typen.
- **[Installation](docs/installation.md):** Voraussetzungen und
  Berechtigungen, Schnellstart, Azure, Betrieb vor Ort, Let's Encrypt.
- **[Betrieb](docs/betrieb.md):** Ablauf, Ports, Rückweg-Modi,
  Domänen-Routing, Sende-Identitäten, Größe des Hosts, Oberfläche, Add-ins
  bereitstellen, Datenspeicherung, Architektur.

Der Inhalt ist vollständig übernommen. Dabei korrigiert:

- Das Add-in „Signatur automatisch einfügen“ war auch für Outlook auf dem
  Mac genannt. Das ist nicht erprobt, die Angabe ist entfernt.
- Bei *Gesendete Elemente* stand `Mail.ReadWrite.All`. Die Berechtigung
  heißt `Mail.ReadWrite`.
- Der Einrichtungsassistent nannte als Modus für den IMAP-Zugriff noch den
  Altnamen `imap`. Es ist `graph_plus` („Graph++“).

Die Bilder sind mit dem aktuellen Zeichen neu erzeugt. Ein Test prüft, dass
alle Verweise zwischen README und `docs/` auf vorhandene Dateien und
Überschriften zeigen.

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

Die Tabelle der Anwendungsberechtigungen im README ist vervollständigt:
`MailboxSettings.ReadWrite`, `Calendars.Read` und `AppCatalog.Read.All`
fehlten. Statt `Mail.ReadWrite.All`, das es in Graph nicht gibt, steht dort
jetzt `Mail.ReadWrite`, wie es die Einrichtung beantragt.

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
das neue Bild unter der alten Nummer (auf einem Gateway, das die App vor
v1.9.180 bereitgestellt hatte, etwa 1.9.156). Ein ersetztes Teams-Paket
braucht aber eine höhere Version. Der Hinweis in v1.9.180, das Paket neu
herunterzuladen und hochzuladen, konnte so nicht greifen.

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

## v1.9.185 — 2026-10-20 — Anmeldeseite mit eigenem Logo

Die Anmeldeseite zeigt wieder ein eigenes, grösseres Bild: den Umschlag mit
dem Siegel auf der Spitze der Lasche und dem Schloss unten rechts, mit
weichem Schatten. Favicon, Add-in- und Teams-Symbole bleiben unverändert beim
kleinen Zeichen aus v1.9.180.

**Zu tun:** nichts.

---

## v1.9.184 — 2026-10-20 — Antwort-Signatur nur, wenn deine Signatur in der beantworteten Mail steht

Die Antwort-Signatur (statt der vollen) gilt jetzt genau dann, wenn deine
Signatur in der Mail, auf die du antwortest, **zu lesen ist**. Das Gateway
beim Versand und das Add-in „Signatur automatisch einfügen“ prüfen das
gleich.

Bisher genügte ein Verweis: Stand irgendwo in `References` eine Mail, die
das Gateway für dich signiert hatte, galt die Antwort als Teil einer
signierten Kette. Ein Dienst, der auf deine Mail antwortet, ohne sie zu
zitieren, nahm dir so die volle Signatur, obwohl in seiner Mail keine
Signatur von dir stand. Umgekehrt erkannte das Gateway eine zitierte
Signatur im Text nur an seiner eigenen unsichtbaren Kennung. Die verwirft ein
fremdes Outlook beim Zitieren aber regelmässig. War dazu der Verweis nicht
bekannt (etwa bei Mails von vor dem Signaturverlauf), kam die volle Signatur
ein zweites Mal.

Jetzt gilt:

1. **Deine Signatur steht im Zitat der beantworteten Mail.** Erkannt an der
   Kennung des Gateways oder am Text: Mindestens die Hälfte der Zeilen deiner
   vollen oder deiner Antwort-Signatur, mindestens zwei, müssen vorkommen.
   Geprüft wird nur das Zitat, nie dein eigener Text darüber. Dort steht
   womöglich die Signatur deines Outlook, und sie darf keine Kette vortäuschen.
2. **Oder die beantwortete Mail ist selbst deine signierte Mail**
   (`In-Reply-To`), auch wenn sie nicht zitiert wird.
3. Ein Verweis auf eine frühere signierte Mail allein zählt nicht mehr.

Das gilt auch für automatische Benachrichtigungen, die deine Signatur
enthalten (etwa von Microsoft Bookings). Eine Antwort darauf bekommt jetzt
die Antwort-Signatur.

Eine Antwort-Signatur mit nur einer Textzeile wird am Text nicht erkannt,
nur an der Kennung. Eine einzelne Zeile (etwa der Name) kommt in fremden
Mails zu leicht vor, schon in der zitierten Kopfzeile „Von:“.

**Zu tun:** nichts. Die Änderung wirkt mit dem Update.

---

## v1.9.183 — 2026-10-20 — Antworten auf ältere Mails werden auf iPhone und Android erkannt

Fehlt dem Add-in „Signatur automatisch einfügen“ die Kennung der Unterhaltung
(Outlook auf iPhone und Android), sucht das Gateway sie über den Betreff. Diese
Suche lief bisher nur über die letzten 100 Mails des Postfachs. In einem
belebten Postfach reichen die nur wenige Tage zurück. Eine Antwort auf eine
ältere Mail fand dann keine Unterhaltung, und die Signatur blieb im Entwurf
leer, bis das Gateway sie beim Versand setzte.

Findet sich unter den letzten 100 Mails keine mit demselben Betreff, fragt das
Gateway jetzt gezielt nach Mails **von** den Empfängern des Entwurfs (je
Adresse die letzten 50). Bei einer Antwort ist das der ursprüngliche
Absender, und seine Mail wird unabhängig von ihrem Alter gefunden. Die zweite
Suche greift bewusst nur, wenn die erste nichts gefunden hat. Sonst könnte bei
einer Antwort auf die eigene, neue Mail ein alter Faden des Empfängers mit
gleichem Betreff gewinnen. Es gehen höchstens fünf Adressen in die Abfrage,
und nur solche, die einer strengen Adressprüfung genügen.

Ausserdem werden Message-IDs in der Suche nach gesendeten Elementen jetzt
maskiert. Ein Hochkomma in der Message-ID veränderte dort bisher die
Graph-Abfrage. Weil das gefundene Element danach geändert oder gelöscht wird,
hätte das ein anderes gesendetes Element desselben Absenders treffen können.

**Zu tun:** nichts. Die Änderung wirkt mit dem Update, das Admin Center ist
nicht beteiligt.

---

## v1.9.182 — 2026-10-20 — Antworten: beantwortete Mail genau erkennen; das Gateway hat das letzte Wort

Outlook nennt dem Add-in „Signatur automatisch einfügen“ beim Schreiben einer
Antwort nicht überall, auf welche Mail geantwortet wird. Bisher wurde sie
geschätzt, und eine falsche Schätzung ging unverändert hinaus. Drei
Änderungen:

**Genau statt geschätzt, wo Outlook es kann.** Outlook im Web, das neue und
das klassische Outlook nennen die beantwortete Mail (`inReplyTo`, Mailbox
1.14). Das Add-in schickt sie mit, und das Gateway prüft genau diese Mail.

**Bessere Schätzung auf iPhone und Android.** Dort fehlt die Angabe. Das
Gateway vergleicht jetzt An **und** Cc des Entwurfs mit dem, was eine Antwort
auf jede Mail der Unterhaltung ergäbe, auch auf die eigenen. Eine Antwort an
alle auf die eigene Mail (An: der Empfänger, Cc: die übrigen) wird so nicht
mehr mit einer Antwort auf die ältere Mail des Empfängers verwechselt. Bisher
bekam sie die volle Signatur ein zweites Mal.

**Das Gateway hat das letzte Wort.** Beim Versand kennt das Gateway die
beantwortete Mail genau. Weicht die Wahl des Add-ins (volle Signatur oder
Antwort-Signatur) von seiner Entscheidung ab, ersetzt es die Signatur des
Add-ins durch die richtige. Wie oft das passiert, zeigt die Übersicht als
„Add-in-Signatur ersetzt“. Eine über den Knopf im Menüband eingefügte
Signatur bleibt immer unberührt.

Neue Einstellung *Einstellungen → Signatur → Erweitert → Letztes Wort bei
Antworten*: **Gateway** (Vorgabe) ersetzt bei Abweichung, **Add-in** lässt
stehen, was im Entwurf stand.

**Zu tun:** nichts. Keine Manifest-Änderung. Die neue Laufzeit lädt Outlook
beim nächsten Verfassen.

## v1.9.181 — 2026-10-20 — Verfassen-Add-in: Antwort-Regel an der beantworteten Mail, nicht an der ganzen Unterhaltung

Seit v1.9.178 prüfte das Add-in bei Antworten, ob in der **ganzen
Unterhaltung** schon eine signierte Mail des Absenders steht. Das Gateway
prüft beim Versand dagegen die **Kette der beantworteten Mail**, also deren
Verweise auf frühere Nachrichten und den zitierten Text. Beides ist nicht
dasselbe. Wer auf eine Mail antwortet, die **vor** der eigenen signierten
Antwort kam, etwa mit „Allen antworten“ auf eine ältere Nachricht, bekam
keine Signatur, obwohl die Empfänger in dieser Kette die volle nie gesehen
hatten.

Schwerer wog: Das Kennzeichen am Entwurf (`X-Exo-Sig-Kette`) galt beim Versand
als Kette, und das Gateway übernahm die falsche Entscheidung. Die Mail ging
ganz ohne Signatur hinaus.

Jetzt:
- Das Add-in bestimmt die beantwortete Mail: die jüngste Mail des Absenders,
  dem geantwortet wird (bei „Allen antworten“ der erste Empfänger). Bei einer
  Weiterleitung ist es die jüngste fremde Mail.
- Es prüft genau wie das Gateway: deren Kennung und Verweise sowie eine
  Gateway-Signatur in ihrem Text.
- Das Kennzeichen am Entwurf zählt nur noch für „Stapel verhindert“. Ob eine
  Mail in einer Kette steht, entscheidet beim Versand wieder allein das
  Gateway.

**Zu tun:** nichts für diese Änderung. Wer von v1.9.179 oder älter kommt,
übernimmt mit diesem Update auch v1.9.180. Aktualisiere dann beide Add-ins im
Admin Center, siehe dort.

## v1.9.180 — 2026-10-19 — Ein Zeichen überall; neue Namen der Outlook-Add-ins

### Ein Zeichen für Anmeldung, Browser, Outlook und Teams

Das Gateway hatte drei verschiedene Symbole: ein ausgeschmücktes Logo auf der
Anmeldeseite, ein vereinfachtes Favicon und einen weißen Umschlag auf blauer
Kachel im Outlook-Menüband. Jetzt gibt es ein Zeichen: einen Umschlag mit
Signaturschwung, einem dunkelroten Siegel auf der Spitze der Lasche (signiert)
und einem grünen Schloss (verschlüsselt). Es ist flach gehalten und bleibt
deshalb auch mit 16 Pixeln lesbar.

Es erscheint als Favicon, als Symbol auf dem Home-Bildschirm (iOS), als Symbol
beider Outlook-Add-ins und als Farbsymbol der Teams-App. Auf der Anmeldeseite
steht dieselbe Form mit weichem Schatten.

### Neue Namen der Outlook-Add-ins

| bisher | jetzt |
|---|---|
| *EXO Signature Gateway* | *EXO Signature Gateway – Signatur & Abwesenheit* |
| *EXO Signature Gateway – Signatur automatisch* | *EXO Signature Gateway – Signatur automatisch einfügen* |

Der erste Teil ist der eingestellte Gateway-Name. Ist *Zentrale Abwesenheiten
verwalten* aus, heißt das erste Add-in *… – Signatur*, wie sein Knopf.

So stehen die Add-ins im Admin Center unter *Integrierte Apps*, und so nennt
sie jetzt auch der Postfach-Status. Eine Warnung zur Add-in-Fassung führt
damit direkt zum richtigen Eintrag. Die Knöpfe in Outlook behalten ihre
Beschriftung.

**Zu tun:** Name und Symbol stehen im Manifest. Outlook übernimmt sie erst,
wenn du beide Add-ins im Admin Center aktualisierst: *Einstellungen →
Integrierte Apps* → jeweils das Add-in öffnen → **Aktualisieren**. Mach das
direkt nach dem Update. Laut Microsoft ist ein automatisch startendes Add-in
bis zu dieser Bestätigung gesperrt, danach dauert die Verteilung bis zu 72
Stunden. Für das neue Symbol der Teams-App lade das App-Paket neu herunter
(*Einrichtung → Outlook-Add-in → App-Paket herunterladen*) und lade es unter
*Integrierte Apps* hoch. Das ist optional, die App funktioniert auch mit dem
alten Symbol.

## v1.9.179 — 2026-10-19 — Verfassen-Add-in: Antworten auf iPhone und Android

Mit v1.9.178 fügte das Add-in auf dem iPhone bei Antworten und Weiterleitungen
nichts ein. Outlook auf iOS startet das Add-in zwar, liefert im Antwortentwurf
aber keine Kennung der Unterhaltung. Ohne sie brach das Add-in still ab.

Jetzt schickt das Add-in in diesem Fall Betreff und Empfänger des Entwurfs mit.
Das Gateway sucht unter den letzten 100 Mails des Postfachs die jüngste mit
demselben Betreff. Vorsätze wie *AW:*, *Re:*, *WG:* oder *Fwd:* zählen dabei
nicht mit. Gibt es mehrere, gewinnt die Mail, deren Absender unter den
Empfängern steht. Danach gilt dieselbe Regel wie zuvor: volle Signatur oder
Antwort-Signatur. Findet sich keine passende Mail, bleibt der Entwurf leer,
und das Gateway entscheidet beim Versand.

Betreff und Empfänger dienen nur dem Vergleich im Gateway. Sie werden weder
gespeichert noch in eine Graph-Abfrage eingesetzt.

**Zu tun:** nichts. Keine Manifest-Änderung, keine Aktualisierung im Admin
Center.

## v1.9.178 — 2026-10-19 — Verfassen-Add-in: Signatur auch bei Antwort und Weiterleitung

Das Add-in „Signatur automatisch“ fügt die Signatur jetzt auch beim Antworten
und Weiterleiten ein, auf allen Geräten einschließlich iPhone und Android.
Bisher blieb der Entwurf bei Antworten leer, und das Gateway setzte die
Signatur erst beim Versand. Wer schrieb, sah also nicht, was hinausgeht.

Es gilt dieselbe Regel wie beim Versand. Hat das Gateway in dieser Unterhaltung
schon eine Mail des Absenders signiert, kommt die **Antwort-Signatur** (oder
keine, wenn keine gewählt ist), sonst die volle Signatur. Outlook nennt dem
Add-in beim Schreiben nur die Kennung der Unterhaltung. Das Gateway liest deren
Nachrichten per Graph und gleicht sie mit den Mails ab, die es signiert hat.
Ist die Unterhaltung nicht ermittelbar, bleibt der Entwurf leer, und das
Gateway entscheidet beim Versand wie bisher.

Hat das Add-in die Antwort-Signatur gewählt, kennzeichnet es den Entwurf mit
dem Kopf `X-Exo-Sig-Kette`. Das Gateway übernimmt diese Entscheidung beim
Versand, auch wenn die Mail selbst nur auf einen Teil der Unterhaltung
verweist, und zählt sie in „Stapel verhindert“. Ohne diese Zählung fiele die
Kennzahl auf null, sobald das Add-in die Antworten übernimmt.

**Zu tun:** nichts. Das Manifest ändert sich nicht, im Admin Center ist keine
Aktualisierung nötig. Outlook lädt die geänderte Laufzeit beim nächsten
Verfassen.

## v1.9.177 — 2026-10-19 — Postfach-Status: eine Zeile je Outlook-Add-in

Der Status je Postfach zeigt die beiden Outlook-Add-ins jetzt in getrennten
Zeilen: **Add-in Signatur** (Verfassen-Add-in, „Signatur automatisch“) und
**Add-in Knopf** (Add-in mit Knopf im Menüband). Bisher standen beide in einer
Zeile „Outlook-Add-ins“. War eines davon veraltet, wurde die ganze Zeile gelb,
und dass das andere schon die aktuelle Fassung hatte, war kaum zu erkennen.

Beide Add-ins werden im Admin Center einzeln aktualisiert und von Microsoft
unabhängig voneinander verteilt. Deshalb hat jedes jetzt seinen eigenen
Zustand: grün mit „aktuell“, gelb mit Fassung, Datum und Weg, oder neutral,
wenn das Add-in dem Postfach nicht zugewiesen ist.

**Zu tun:** nichts. Der nächste Statuslauf (alle 30 Minuten oder *Status
aktualisieren*) schreibt die neuen Zeilen.

## v1.9.176 — 2026-10-19 — Postfach-Status: Graph-Zugriff und Abwesenheit je Postfach, Key-Vault-Probe täglich

### Neu: Graph-Zugriff je Postfach

Der Status je Postfach hat einen Punkt **Graph-Zugriff**. Er liest die Kennung
des Posteingangs und zeigt so, ob die App per Graph auf das Postfach zugreifen
darf. Darüber laufen Zustellung und Ablage in den Modi Graph-only und Graph++.

Bei Postfächern mit Premium-Lizenz (etwa Microsoft 365 Copilot) verlangt
Exchange *RBAC for Applications*. Fehlt die Zuweisung, antwortet Graph für
genau dieses Postfach mit 403 „[RAOP]“, während andere Postfächer derselben App
funktionieren. Post dieses Absenders blieb dann ohne Meldung liegen, und
`Test-ApplicationAccessPolicy` zeigt diesen Fall nicht an. Jetzt erscheint er als
Fehler mit dem Weg: *Postfächer → Speichern* legt die Zuweisung an, wenn die
App-Zugriffsbeschränkung eingeschaltet ist.

### Add-in-Fassung: kürzer, mit Datum zum Abgleich

Die Warnung zur Add-in-Fassung ist kürzer und nennt, seit wann die neue
Fassung ausgeliefert wird, etwa *„Signatur automatisch: 1.9.164 statt 1.9.167
(seit 17.10.2026)“*. Das Admin Center zeigt weder eine Versionsnummer noch, ob
ein Update bestätigt ist. Der einzige Anhaltspunkt ist die Spalte *Last
modified* unter *Integrierte Apps*. Liegt sie vor diesem Datum, ist das Add-in
dort noch nicht aktualisiert. Ist sie gleich oder später, läuft die
Verteilung, laut Microsoft bis zu 72 Stunden. Das Datum stammt aus dem
gespeicherten Stand des Manifests, bei älteren Ständen aus dem Changelog.

### Neu: Abwesenheit je Postfach

Mit eingeschalteter zentraler Abwesenheit zeigt der Punkt **Abwesenheit**, ob
das Gateway die Abwesenheitseinstellung des Postfachs lesen und damit setzen
darf. Ein 403 führt zur Berechtigungsprüfung unter *Abwesenheit →
Einstellungen*.

### Key-Vault-Probe höchstens einmal am Tag

Die Prüfung *Key Vault* ruft je Postfach einmal die Sign-API auf. Bei der
Prüfung alle 30 Minuten waren das 48 Aufrufe je Postfach und Tag. Ein Erfolg
gilt jetzt 24 Stunden. Nach einem Fehler wird bei jedem Lauf neu geprüft,
damit eine Behebung sofort sichtbar wird.

### Fehler: Status abgeschalteter Postfächer blieb stehen

Wurde ein Postfach abgeschaltet, blieb sein letzter Status mit Datum und
Zustand erhalten und wurde nie wieder geprüft. Ein solcher Eintrag mit
„Fehler“ blieb monatelang sichtbar. Der regelmäßige Lauf über alle Postfächer
entfernt jetzt den Status von Postfächern, die nicht mehr konfiguriert sind.

### SMTP-Relay: zwei veraltete Hinweise

„Das Sendeaufkommen … steht **jetzt** in der Statistik“ und „Einzelheiten
werden **erst ab jetzt** festgehalten“ stammten aus der Einführung dieser
Funktionen und ergaben danach keinen Sinn mehr. Der erste Satz steht jetzt
ohne „jetzt“. Der zweite entfällt, solange noch kein Einzelvorgang erfasst ist.

**Zu tun:** nichts. Die neuen Punkte erscheinen mit der nächsten
Postfachprüfung (automatisch oder *Postfächer → Status aktualisieren*).

---

## v1.9.175 — 2026-10-18 — Postfach-Status: Fassung der Outlook-Add-ins; Filter nach Signatur und S/MIME

### Neu: Welche Add-in-Fassung hat Exchange dem Postfach ausgeliefert?

Der Status je Postfach (*Postfächer → ⓘ*) hat einen Punkt **Outlook-Add-ins**.
Er fragt per `Get-App` ab, welche Fassung des Verfassen-Add-ins und des
Add-ins mit Knopf in diesem Postfach installiert ist, und vergleicht sie mit
der Fassung, die das Gateway ausliefert:

- **OK:** aktuelle Fassung installiert.
- **Warnung:** ältere Fassung installiert, etwa *„1.9.164 installiert, aktuell
  1.9.167“*. Ein über *Integrierte Apps* bereitgestelltes Add-in übernimmt ein
  neues Manifest erst, wenn es dort aktualisiert wurde; danach verteilt
  Microsoft Postfach für Postfach, laut Microsoft in 24 bis 72 Stunden. Bleibt
  die Warnung länger stehen, ist das Update im Admin Center vermutlich nicht
  bestätigt.
- **Entfällt:** Add-in nicht installiert. Das ist kein Fehler, weil ein Add-in
  bewusst nur einem Teil der Nutzer zugewiesen sein kann.

Bisher zeigte nichts im Gateway, ob ein Manifest-Update tatsächlich ankam. Das
Admin Center nennt keine Versionsnummer, und eine organisationsweite Abfrage
liefert für zentral bereitgestellte Add-ins nichts. Messbar ist nur die
Fassung je Postfach. Die Abfrage läuft im ohnehin vorhandenen
PowerShell-Durchlauf der Postfachprüfung und kostet rund eine Sekunde je
Postfach und Add-in. Die Zeitgrenze des Durchlaufs wächst entsprechend mit.

Die Kennung der Add-ins wird aus der eingestellten Außenadresse berechnet,
nach derselben Formel wie im Manifest.

### Fehler: Warnungen erschienen in der Postfachliste grau mit „?“

Die Postfachliste kannte nur den Zustand `warning`, die Prüfung liefert aber
`warn`, dazu `fixed` (automatisch behoben) und `skip` (entfällt). Eine Warnung
erschien deshalb als graues „?“, und im Detailfenster standen die rohen
Zustandsnamen. Jetzt gibt es gelbes ⚠ für Warnung und „behoben“ sowie „–
entfällt“. Ein Test hält fest, dass die Anzeige jeden Zustand kennt, den die
Prüfung liefern kann.

### Klarerer Text bei der Signaturprüfung

Statt „Vorlage gerendert“ steht dort jetzt *„Signatur „Mit_Logo“ mit den Daten
des Postfachs fehlerfrei erstellt“*. Die Prüfung erzeugt die Signatur, die
dieses Postfach im Betrieb tatsächlich bekommt, mit seinen Daten aus Entra.
Eine fehlerhafte Vorlage oder ein leerer Anzeigename fallen damit vor der
ersten Mail auf.

### Neu: Postfächer nach Signatur und S/MIME filtern

Neben *Alle Typen* filtern zwei Auswahlfelder nach *Signatur aktiviert / nicht
aktiviert* und *S/MIME aktiviert / nicht aktiviert*. Maßgeblich ist der Haken
in der Zeile, also auch eine noch nicht gespeicherte Änderung. Der Zähler
zeigt „x von y Postfächern“. *Alle / Kein* wirken wie bisher nur auf die
sichtbaren Zeilen.

**Zu tun:** nichts. Der Punkt *Outlook-Add-ins* erscheint mit der nächsten
Postfachprüfung (automatisch oder *Postfächer → Status aktualisieren*). Er
braucht die Außenadresse unter *Einrichtung → Öffentlicher Hostname*; ist sie
nicht gesetzt, entfällt er.

---

## v1.9.174 — 2026-10-18 — README mit Bildern; Self-Service-Vorschau ohne doppelte Grußformel

### README

Die Funktionsübersicht zeigt die wichtigsten Seiten jetzt als Bilder:
Baukasten mit Live-Vorschau, Abwesenheits-Übersicht, Self-Service am Handy
(auch im Dunkelmodus), Postfächer, S/MIME und SMTP-Relay. Die Bilder entstehen
mit Beispieldaten aus `tools/readme_screenshots.py` und lassen sich damit nach
Änderungen an der Oberfläche neu erzeugen.

Neu beschrieben sind das Verfassen-Add-in (Signatur automatisch beim
Verfassen, auch in Outlook für iOS und Android), die stille Anmeldung in der
App, der Dunkelmodus im Self-Service, `#nosig` samt der Wahl, was Banner und
Disclaimer dabei tun, die Abnahme, die Berechtigungsprüfung, die anpassbaren
Mails an Nutzer und `X-Robots-Tag`.

### Self-Service

- Die Signatur-Vorschau zeigte die Grußformel doppelt: einmal im Mustertext der
  Beispiel-Mail und einmal aus der Signatur selbst. Der Mustertext endet jetzt
  ohne Grußformel; sie kommt allein aus der Vorlage, wie in der echten Mail.
- Das Zahlenfeld für die Anzahl angekündigter Abwesenheiten hat denselben
  Rahmen und Innenabstand wie die übrigen Felder.

**Zu tun:** nichts.

## v1.9.173 — 2026-10-18 — Einrichtung bereitet die Anmeldung ohne Fenster (NAA) selbst vor

Das Verfassen-Add-in (seit v1.9.164) und die stille Anmeldung im
Self-Service-Tab (seit v1.9.170) melden sich per Nested App Authentication
(NAA) an. Dafür braucht die Anmelde-App des Gateways (Bootstrap-App) in Entra
vier Einträge:

- die SPA-Umleitung `brk-multihub://<dein Host>`
- die API-Adresse `api://<Client-ID>` mit dem Bereich `access_as_user`
- die App selbst als vorab berechtigten Client
- Zugriffstoken der Version 2

Bisher richtete die Einrichtung diese Einträge nicht ein, und die
Anmeldeprüfung meldete trotzdem alles grün. Ohne sie fügte das Verfassen-Add-in
nichts ein, und der Tab fiel auf das Anmeldefenster zurück.

Jetzt gilt:

- **Einrichtung:** Der Anmeldeschritt der Einrichtung ergänzt die vier
  Einträge. Vorhandene Umleitungen, Adressen, Bereiche und Berechtigungen
  bleiben unverändert.
- **Anmeldeprüfung:** *Einrichtung → Outlook Add-in → SSO Redirect URI →
  „Anmeldung prüfen“* zeigt die NAA-Einträge als eigenen Punkt. Fehlt etwas,
  bietet sie den Knopf „In Entra ergänzen“ an.
- **Abnahme:** Sie führt NAA als eigenen Punkt, sobald Add-in oder Self-Service
  eingeschaltet ist.

**Zu tun:**

- **Du nutzt das Outlook-Add-in oder den Self-Service-Tab:** Öffne nach dem
  Update *Einrichtung → Outlook Add-in → SSO Redirect URI → „Anmeldung
  prüfen“*. Steht dort bei „Anmeldung für Add-in und Tab (NAA)“ ein ✗, klicke
  „In Entra ergänzen“. Melde dich mit einem Konto an, das App-Registrierungen
  ändern darf, etwa als Anwendungsadministrator. Danach zeigt die Prüfung ✓.
  Das gilt auch für die Hinweise zu v1.9.164 und v1.9.170, wenn du die dort
  genannten Einträge nicht selbst angelegt hast.
- **Neue Installationen:** nichts. Die Einrichtung legt alles an.
- **Ohne Add-in und ohne Self-Service:** nichts.

---

## v1.9.172 — 2026-10-18 — Kein Suchindex für die Weboberfläche

Eine Suchmaschine hatte die Anmeldeseite eines öffentlich erreichbaren
Gateways erfasst (`/auth/login?next=/`). Jetzt trägt jede Antwort der
Weboberfläche den Header `X-Robots-Tag: noindex, nofollow`.

Bewusst als Header und nicht als `robots.txt` mit `Disallow: /`: Eine
gesperrte Adresse ruft der Crawler nicht mehr ab und sieht deshalb auch kein
`noindex`. Bereits erfasste Adressen blieben so im Index stehen. Mit dem
Header verschwinden sie beim nächsten Abruf.

Zu tun hast du nichts. Ist deine Anmeldeseite schon in einem Suchindex, kannst
du die Entfernung in der Search Console der Suchmaschine beschleunigen.

---

## v1.9.171 — 2026-10-18 — Self-Service mit Dunkelmodus

Der Self-Service (im Browser, als Tab in Teams/Outlook und im Aufgabenbereich
des Add-ins) war bisher immer hell. Jetzt richtet er sich nach dieser
Rangfolge:

1. **Deine eigene Wahl** über den neuen Knopf ☾/☀ oben rechts. Es ist dieselbe
   Wahl wie in der Verwaltungsoberfläche, und sie wird im jeweiligen Browser
   gemerkt.
2. **Das Design von Teams bzw. Outlook**, wenn die Seite dort läuft. Teams
   meldet auch einen Wechsel bei offenem Tab, und „Hoher Kontrast“ gilt als
   dunkel. Outlook meldet keinen Namen, nur eine Hintergrundfarbe. Daraus
   leitet die Seite hell oder dunkel ab.
3. **Die Einstellung von System bzw. Browser.**

Die Vorschau von Signatur und Abwesenheitsnotiz bleibt hell: Sie zeigt die
Mail so, wie Empfänger sie in aller Regel sehen.

---

## v1.9.170 — 2026-10-18 — Tab: Anmeldung über das Konto von Teams/Outlook (NAA)

Der Self-Service-Tab in Teams und Outlook meldete sich bisher nur über ein
Anmeldefenster an. Dieses Fenster ist eine Webanmeldung ohne Broker: Auf dem
Handy fragte es nach dem Benutzernamen, statt das Konto aus dem Authenticator
zu nehmen. Auch am Rechner kam bei jeder neuen Sitzung erst der Knopf
„Anmelden“.

Jetzt versucht der Tab zuerst eine stille Anmeldung per Nested App
Authentication (NAA): Teams bzw. Outlook reichen ein Zugriffstoken des Kontos
durch, mit dem sie selbst angemeldet sind. Das Gateway prüft es wie beim
Verfassen-Add-in (Signatur, Aussteller, Tenant, eigene App, Bereich
`access_as_user`) und gibt dafür eine Self-Service-Sitzung aus. Es erscheint
kein Fenster und keine Eingabe.

- Die so entstandene Sitzung trägt **immer nur die Self-Service-Rolle**, auch
  wenn du Verwalter bist. Ein durchgereichtes Token eröffnet keine
  Verwaltungssitzung.
- Ist Self-Service ausgeschaltet oder dein Postfach nicht vom Gateway
  betreut, oder gibt der Host kein Token heraus, bleibt es beim bisherigen
  Knopf mit dem Anmeldefenster. Der stille Versuch läuft je Aufruf nur einmal.
- Am Teams-App-Paket ändert sich nichts. Du musst es nicht neu hochladen.

Zu tun hast du nichts: NAA nutzt dieselbe App-Registrierung wie das
Verfassen-Add-in (SPA-Umleitung `brk-multihub://<dein Host>`, Bereich
`access_as_user`). Ist das Verfassen-Add-in eingerichtet, ist auch der Tab
vorbereitet.

---

## v1.9.169 — 2026-10-18 — Banner und Disclaimer unabhängig von der Signatur

### Fehler: Mit dem Verfassen-Add-in fehlten Banner und Disclaimer

Banner und Disclaimer hingen bisher an der Gateway-Signatur und entfielen mit
ihr. Das Verfassen-Add-in (seit v1.9.164) fügt die Signatur schon beim
Schreiben ein; das Gateway erkennt sie und setzt keine zweite. Damit entfielen
auch Banner und Disclaimer: Jede neue Mail, deren Signatur das Add-in
eingefügt hatte, ging ohne sie hinaus. Dasselbe galt für eine Signatur, die du
im Aufgabenbereich des Add-ins mit „Einfügen“ gesetzt hast.

Jetzt hängt das Gateway Banner und Disclaimer auch dann an, wenn die Signatur
schon in der Mail steht. Die vorhandene Signatur bleibt dabei unangetastet, und
der Block steht zwischen deinem Text und dem Zitat. Er trägt eine eigene
Kennung, damit eine spätere Antwort ihn nicht für eine Gateway-Signatur hält.

Kein Add-in liefert Banner oder Disclaimer selbst mit. Das bleibt so: Sie kommen
immer vom Gateway, beim Versand.

### Neu: Was `#nosig` und Antworten weglassen, ist einstellbar

Unter *Einstellungen → Signatur*, direkt beim Nicht-signieren-Trigger:

- **Der Trigger entfernt:** Signatur, Banner und Disclaimer (Vorgabe, wie
  bisher) · Signatur und Banner, der Disclaimer bleibt · Signatur und
  Disclaimer, das Banner bleibt · nur die Signatur.
- **Antworten in derselben Kette:** ohne Banner und Disclaimer (Vorgabe) · nur
  mit Disclaimer · nur mit Banner · mit beiden. Das gilt ab der zweiten eigenen
  Mail in einer Kette, also dort, wo statt der vollen Signatur die
  Antwort-Signatur oder gar keine steht.

⚠️ **Verhaltensänderung bei Antworten:** Hast du eine Antwort-Signatur
hinterlegt, bekamen Antworten in einer Kette bisher Banner und Disclaimer
zusätzlich zur Antwort-Signatur, ohne Antwort-Signatur dagegen keines von
beiden. Jetzt gilt in beiden Fällen dieselbe Einstellung, Vorgabe „ohne Banner
und Disclaimer“. Willst du das bisherige Verhalten mit Antwort-Signatur
behalten, wähle „mit beiden“.

Rein interne Mails bleiben wie bisher unverändert, wenn „Rein interne Mails
auch signieren“ aus ist.

---

## v1.9.168 — 2026-10-17 — Abwesenheit: Ankündigung ohne Doppelung, ganztägige Termine ohne 02:00

Zwei Fehler in der Ankündigung weiterer Abwesenheiten (`{{ oof.ankuendigung }}`).
Ein Beispiel für den fehlerhaften Text:

> Ich bin vom 19.10.2026 bis 21.10.2026 abwesend … Weitere geplante
> Abwesenheiten: vom 19.10.2026, 02:00 Uhr bis 22.10.2026, 02:00 Uhr.

### Die oben genannte Abwesenheit steht nicht mehr zusätzlich in der Ankündigung

Ausgenommen war bisher nur eine Abwesenheit, die gerade läuft. Eine geplante,
noch nicht begonnene stand deshalb doppelt im Text: oben als Zeitraum und unten
als „weitere". Jetzt wird jeder Kalendertermin ausgenommen, der sich mit den
Tagen des oben genannten Zeitraums überschneidet.

### Ganztägige Termine beginnen um Mitternacht

Ganztägige Kalendertermine haben keine Zeitzone. Graph liefert sie als
Mitternacht in der angefragten Zone, hier UTC. Das Gateway las sie bisher als
UTC-Zeitpunkt und rechnete sie in die Anzeigezeit um. In Mitteleuropa begann ein
ganztägiger Termin deshalb um 02:00 (Sommerzeit) bzw. 01:00 und endete am Tag
nach dem letzten Tag. Jetzt gilt die Mitternacht der eingestellten Zeitzone
(*Einstellungen → Erweitert → Logging → Log-Zeitzone*). Das betrifft auch die Kalender-Automatik: Eine aus
einem ganztägigen Termin gesetzte Abwesenheit beginnt jetzt um 00:00 statt eine
bis zwei Stunden später.

Termine mit Uhrzeit sind nicht betroffen.

Für dich ist nichts zu tun. Die zwischengespeicherten Kalenderdaten werden nach
dem Update einmal neu gelesen, und der nächste Abgleich (alle 10 Minuten) setzt
den korrigierten Abwesenheitstext.

---

## v1.9.167 — 2026-10-17 — Verfassen-Add-in auch in Outlook auf iOS und Android

### Signatur beim Verfassen auf dem Handy

Das Verfassen-Add-in (seit v1.9.164) fügt die Gateway-Signatur jetzt auch in
Outlook auf iOS und Android ein, sobald du eine neue Mail beginnst. Bisher war
es nur für Outlook auf Windows, Mac und im Web beschrieben; auf dem Handy setzte
die Signatur erst das Gateway beim Versand.

- Das Manifest hat dafür einen eigenen Abschnitt für Mobilgeräte mit demselben
  Start-Ereignis (`OnNewMessageCompose`) und derselben Laufzeit.
- Outlook mobil meldet offiziell nur die Schnittstellenversion Mailbox 1.5. Die
  benötigten Funktionen (`getComposeTypeAsync`, `disableClientSignatureAsync`,
  `setSignatureAsync`) sind dort für Start-Ereignisse aber freigeschaltet. Das
  Manifest verlangt deshalb 1.5 statt 1.10. Fehlen die Funktionen auf einem
  Client, beendet das Add-in still, ohne Fehlerhinweis.
- Voraussetzung: Outlook für iOS bzw. Android ab Version 4.2433.0 (Start-Ereignis
  ab 4.2352.0, Anmeldung über die App ab 4.2433.0).
- Wie auf dem Desktop gilt: nur bei neuen Mails. In Antworten und
  Weiterleitungen entscheidet weiter das Gateway. Auf dem Handy gibt es kein
  Start-Ereignis, wenn du eine Mail über „Teilen“ unter iOS beginnst.

Im Protokoll steht bei jedem Abruf jetzt die Plattform des Clients (etwa
`iOS`, `Android`, `PC`, `OfficeOnline`), damit erkennbar ist, von welchem Gerät
die Signatur geholt wurde.

### Was du tun musst

Das Manifest hat sich geändert. Bei Add-ins mit Start-Ereignis muss jede
Manifest-Änderung im Microsoft 365 Admin Center bestätigt werden: *Einstellungen
→ Integrierte Apps → das Verfassen-Add-in → Aktualisieren*. Bis dahin ist das
Add-in für die Nutzer gesperrt. Danach dauert die Verteilung erfahrungsgemäß bis
zu einem Tag.

---

## v1.9.166 — 2026-10-17 — Interner Zustand des Verfassen-Add-ins deklariert

Das Verfassen-Add-in (seit v1.9.164) merkt sich, mit welcher Versionsnummer
sein Manifest zuletzt ausgeliefert wurde (`_ADDIN_VERFASSEN_STAND`), damit die
Nummer nur bei einer inhaltlichen Änderung steigt. Der Schlüssel fehlte in der
Liste des Laufzeitzustands; beim Start erschien deshalb die Warnung „Nicht
deklarierte Einstellungen in settings.json“. Am Verhalten änderte sich nichts.

Die Prüfung, ob jeder benutzte Einstellungsschlüssel deklariert ist, erfasst
jetzt auch Schlüssel mit führendem Unterstrich und solche, die über die
Versionsverwaltung der Manifeste geschrieben werden. Beides lag bisher außerhalb
der Prüfung.

Für dich ist nichts zu tun.

---

## v1.9.165 — 2026-10-16 — Add-in: „Einfügen“ lässt den getippten Text stehen

### Der Aufgabenbereich fügt nicht mehr selbst ein

Das Add-in für das automatische Einfügen beim Verfassen (seit v1.9.164) hat
sich bewährt: Classic Outlook, neues Outlook und Outlook im Web fügen in neuen
Mails genau eine Signatur ein, bei Antworten und Weiterleitungen keine, und
beim Empfänger kommt genau eine an. Der bisherige Aufgabenbereich fügt deshalb
nicht mehr selbst ein, sondern nur noch auf Klick auf **Einfügen**.

Stelle das Add-in von `/addin/verfassen/manifest.xml` unter *Integrierte Apps*
für alle Nutzer bereit, die die Signatur beim Verfassen sehen sollen. Bis es bei
ihnen angekommen ist (gemessen rund einen Tag), fügen sie die Signatur über den
Aufgabenbereich ein. Beim Versand setzt das Gateway sie ohnehin.

### Getippter Text ging in Classic Outlook verloren

Im Aufgabenbereich verschwand in Classic Outlook die bereits getippte Zeile,
sobald er die Signatur einfügte — beim automatischen Einfügen nach der
Anmeldung ebenso wie beim Klick auf **Einfügen**. Drei Ursachen:

- Die Erkennung einer vorhandenen Signatur verlangte `id="exo-sig-s"` **mit**
  Anführungszeichen. Classic Outlook speichert `<div id=exo-sig-s>` ohne und
  entfernt zugleich den Kommentar `<!-- exo-sig-start -->`. Die Signatur galt
  als nicht vorhanden.
- Das automatische Einfügen setzte daraufhin den **ganzen** Text der Mail auf
  die Signatur. Der Cursor stand danach in der Signatur, und alles weitere
  Getippte übernahm deren Schrift.
- **Einfügen** griff, wenn es keine Signatur fand, auf den zuletzt selbst
  gesetzten Text zurück. Der kannte nichts, was danach getippt wurde.

Jetzt setzt **Einfügen** nur den Signaturbereich (`setSignatureAsync`, Mailbox
1.10), wie das Add-in beim Verfassen: Der Text der Mail bleibt unberührt, eine
vorhandene Signatur wird ersetzt. Den ganzen Text schreibt der Aufgabenbereich
nur noch in Clients ohne diese Schnittstelle neu, und dort auf Grundlage des
aktuellen Textes. Die Erkennung nimmt die Kennung mit und ohne Anführungszeichen
an, aber nicht mehr als Teil eines anderen Attributs wie `data-id=`.

Im Admin Center ist dafür nichts zu tun: Das Manifest des bisherigen Add-ins
bleibt gleich, und die Seite des Aufgabenbereichs wird bei jedem Öffnen frisch
vom Gateway geladen.

---

## v1.9.164 — 2026-10-14 — Erprobung: Signatur automatisch beim Verfassen

### Zweites Add-in mit Start-Ereignis (in Erprobung)

Unter `/addin/verfassen/manifest.xml` liegt ein zweites Outlook-Add-in mit
eigener Kennung. Es fügt beim Öffnen einer **neuen** Mail die Gateway-Signatur
ein, ohne dass jemand einen Knopf drückt (`OnNewMessageCompose`, Mailbox 1.10).
Bei Antworten und Weiterleitungen fügt es nichts ein: Dort entscheidet das
Gateway, ob die Antwort-Signatur greift, und das kann das Add-in nicht wissen.
Eine eigene Outlook-Signatur wird für diese eine Mail ausgeblendet.

Das bisherige Add-in (Knopf beim Verfassen und Lesen, Self-Service) bleibt
unverändert. Getrennt ist es deshalb, weil Microsoft bei Add-ins mit
Start-Ereignis jede Manifest-Änderung erst nach erneuter Admin-Zustimmung
ausrollt und die Nutzer bis dahin vom Add-in sperrt.

Die Anmeldung läuft still über Nested App Authentication (MSAL): Im
Start-Ereignis darf kein Anmeldefenster aufgehen. Klappt sie nicht, erscheint
ein Hinweis in der Mail, und es wird nichts eingefügt. Das Gateway prüft das
Zugriffstoken vollständig (Signatur, Aussteller und Tenant, Audience, anfordernde
App, Bereich `access_as_user`, Token-Version 2) und nimmt die Adresse aus dem
Token, nicht aus der Anfrage. Postfächer, die das Gateway nicht betreut,
bekommen keine Signatur.

**Voraussetzung an der Anmelde-App (Bootstrap-App) in Entra:**

1. *Authentifizierung → Plattform hinzufügen → Single-Page-Anwendung*, Umleitung
   `brk-multihub://<dein Gateway-Host>`.
2. *API verfügbar machen*: Anwendungs-ID-URI `api://<Client-ID>`, Bereich
   `access_as_user`, die App selbst als Clientanwendung mit diesem Bereich.
3. *Manifest*: `"requestedAccessTokenVersion": 2`.

Add-ins mit Start-Ereignis starten nur, wenn ein Admin sie bereitstellt
(*Integrierte Apps → Benutzerdefinierte Apps hochladen*). Für Classic Outlook
liefert das Gateway dazu `/.well-known/microsoft-officeaddins-allowed.json`.

### Prüfung eigenständiger Skripte

`tools/jsscopecheck.js` las Skriptdateien bisher nur als Quelle gemeinsamer
Namen; ein ungebundener Bezeichner in `common.js` oder `sig_preview.js` selbst
blieb unbemerkt. Mit `--eigen=<datei>` wird eine Datei jetzt selbst geprüft;
die CI tut das für `common.js`, `sig_preview.js` und das neue Ereignis-Skript.

---

## v1.9.163 — 2026-10-13 — Self-Service: MUSTER-Stempel kleiner

Der Stempel über dem Blindtext der Vorschau stieß in der kurzen
Antwort-Vorschau oben an den Rand und wurde abgeschnitten. Er ist jetzt kleiner
und flacher geneigt. Nichts zu tun.

---

## v1.9.162 — 2026-10-13 — Self-Service in drei Reitern, Add-in-Bereich anheftbar

### Self-Service: Abwesenheit · Signatur · Antwort-Signatur

Die Seite `/self` (Browser, Add-in, App) ist in drei Reiter geteilt. Jeder
Reiter erklärt in einem Satz, wofür seine Einstellung gilt, zeigt eine eigene
Vorschau und hat einen eigenen Speichern-Knopf, der nur seinen Bereich sichert:

- **Abwesenheit:** Status, Zeitraum, Vorlage und Ankündigung wie bisher.
- **Signatur:** die Signatur unter jeder neuen Mail. Hängt das Gateway sie
  auch unter die Abwesenheitsnotiz (`OOO_APPEND_SIGNATURE`), sagt der Reiter
  das dazu, und ein Wechsel setzt den Text der Notiz in Exchange sofort neu.
  Status und Zeitraum der Abwesenheit bleiben dabei unberührt.
- **Antwort-Signatur:** die Signatur ab der 2. eigenen Mail im Verlauf. Bisher
  wurde sie ohne Vorschau gewählt. Mit *— keine —* hängt das Gateway an solche
  Antworten nichts an.

Die Vorschauen von Signatur und Antwort-Signatur zeigen eine Beispiel-Mail mit
Blindtext, über dem ein schräger MUSTER-Stempel liegt; die Signatur selbst
bleibt frei lesbar. Die Antwort-Vorschau deutet den zitierten Verlauf darunter an.

Ein Reiter erscheint nur, wenn es darin etwas einzustellen gibt: Abwesenheit
bei eingeschalteter Funktion *Zentrale Abwesenheiten*, Signatur und
Antwort-Signatur bei freigegebener Vorlagenwahl. Bleibt nur einer übrig, entfällt
die Reiterleiste. Darf ein Nutzer gar nichts wählen und ist die Abwesenheit
aus, zeigt der Reiter Signatur die zugewiesene Signatur zur Ansicht. Der
zuletzt geöffnete Reiter bleibt im Browser gemerkt.

`POST /api/self/save` nimmt dafür das Feld `bereich` (`abwesenheit`,
`signatur`, `antwort`). Ohne das Feld wird wie bisher alles gespeichert, damit
eine noch geöffnete ältere Seite weiter funktioniert.

**Korrektur der Abwesenheits-Vorschau:** Sie hing bisher immer Signatur, Banner
und Disclaimer an. Die Notiz in Exchange trägt die Signatur aber nur bei
`OOO_APPEND_SIGNATURE`, das Banner nur bei `OOO_APPEND_BANNER` und nie einen
Disclaimer. Die Vorschau zeigt jetzt genau das.

### Outlook-Add-in: Bereich anheftbar, Lese-Knopf auch ohne ausgewählte Mail

Das Manifest enthält zusätzlich eine Fassung nach VersionOverrides 1.1
(Mailbox 1.13):

- **Anheften** (`SupportsPinning`) beim Verfassen und beim Lesen. Ein
  angehefteter Bereich bleibt beim Wechsel der Mail offen bzw. öffnet sich bei
  der nächsten neuen Mail wieder. Microsoft unterstützt das in Outlook im Web,
  im neuen und im klassischen Outlook für Windows sowie in Outlook für Mac,
  jeweils getrennt für Lesen und Verfassen.
- **Lese-Knopf ohne ausgewählte Mail** (`SupportsNoItemContext`), etwa bei
  ausgeblendetem Lesebereich. Laut Microsoft wirkt das nur im klassischen
  Outlook; in Outlook im Web und im neuen Outlook stehen Add-in-Knöpfe nicht im
  Menüband, dort ist weiterhin eine Mail auszuwählen.

Clients unter Mailbox 1.13 verwenden die bisherige Fassung. Das Manifest besteht
die Prüfung mit `office-addin-manifest validate`.

**Zu tun:** Weil sich das Manifest ändert, steigt seine Versionsnummer. Lade es
unter *Integrierte Apps → Add-in → Aktualisieren* neu hoch. Neue Berechtigungen
kommen nicht hinzu.

---

## v1.9.161 — 2026-10-13 — Add-in und App: Bereitstellung mit Rolle, Wartezeit und Update-Weg

*Einrichtung → Outlook-Add-in* nennt jetzt, was beim Bereitstellen sonst zu
Fehlversuchen führt:

- **Admin-Rolle vorher aktivieren** (mit PIM). Ohne aktive Rolle sind
  *Aktualisieren* und *Entfernen* unter *Integrierte Apps* ausgegraut.
- **In der Wartezeit nichts entfernen und neu hochladen.** Exchange verteilt das
  Add-in Postfach für Postfach; Microsoft nennt 24 bis 72 Stunden.
- **Aktualisieren genügt** bei einem geänderten Manifest. Fehlerbehebungen am
  Inhalt des Bereichs kommen mit dem Gateway-Update, ohne neues Hochladen.
- **Teams-App:** Steht im Teams Admin Center danach noch die alte Version, dort
  *Neue Version hochladen*. Der Store in Outlook folgt dem Teams-Katalog mit
  Verzögerung (gemessen rund eine halbe Stunde).

Neu ist auch, wo Nutzer die App finden: Vor dem ersten Öffnen steht sie nicht
unter *Weitere Apps*, sondern im Store unter *Für Ihre Organisation erstellt*.
Nach dem Öffnen lässt sie sich per Rechtsklick in der Leiste anheften.

Das README hat dazu einen eigenen Abschnitt, einschließlich des zentralen
Anheftens in Teams über eine Setup-Richtlinie. Nichts zu tun.

---

## v1.9.160 — 2026-10-13 — Add-in-Anmeldung: nach „Ignorieren“ erneut versuchen ohne Neuladen

Vor dem Anmeldefenster zeigt Outlook im Web einen eigenen Hinweis mit
*Zulassen* und *Ignorieren*. Wer im Aufgabenbereich des Lese-Knopfs
*Ignorieren* wählte, sah bisher nur „Seite neu laden“; einen Knopf für den
nächsten Versuch gab es nicht. Jetzt erscheint der Knopf *Anmelden*, dessen
Klick den Hinweis erneut auslöst.

Die Meldung nennt den Knopf zusätzlich englisch („Zulassen“ (Allow)), weil
Outlook ihn in der Sprache seiner eigenen Oberfläche beschriftet. Dasselbe gilt
für die Meldung beim Verfassen. Nichts zu tun.

---

## v1.9.159 — 2026-10-13 — README: Abwesenheit und Self-Service beschrieben

Die Funktionsübersicht im README nennt jetzt die Abwesenheits-Funktionen
(einheitlicher Text, Kalender-Automatik, Ankündigung künftiger Abwesenheiten,
Admin-Seite *Abwesenheit*), den Self-Service mit seinen drei Zugängen (Browser,
Lese-Knopf des Add-ins, App in der linken Leiste von Outlook und Teams),
Banner-Kampagnen sowie Anmeldung und Rollen. Die Tabelle der Web-UI-Seiten ist
entsprechend ergänzt. Keine Änderung am Programm, nichts zu tun.

---

## v1.9.158 — 2026-10-13 — Lese-Knopf des Add-ins: Aufgabenbereich blieb gesperrt

Der Knopf „Signatur & Abwesenheit“ in einer gelesenen Mail öffnet die
Self-Service-Seite im Aufgabenbereich. In Outlook im Web zeigte der Bereich nur
das Sperrsymbol des Browsers.

- **Ursache:** Die Seite startete spätestens nach 1,5 s, auch wenn Outlook die
  Add-in-Schnittstelle bis dahin nicht bereitgestellt hatte. Ohne Anmeldung
  antwortete der Server mit 401, und weil die Seite sich noch nicht als Add-in
  erkannte, leitete sie zur Anmeldeseite weiter — innerhalb des
  Aufgabenbereichs. Die Anmeldeseite darf nicht eingebettet werden
  (X-Frame-Options: DENY), also blieb der Bereich gesperrt.
- **Jetzt:** Eingebettet startet die Seite erst, wenn Outlook die Schnittstelle
  meldet, und öffnet die Anmeldung im Office-Dialog. Sie leitet dort nie zur
  Anmeldeseite weiter. Antwortet Outlook nicht binnen 10 s oder fehlt das
  Anmeldefenster, erscheint eine Meldung mit „Im Browser öffnen“. Im eigenen
  Browserfenster bleibt der gewohnte Weg über die Anmeldeseite.
- Nichts zu tun: Das Add-in-Manifest ist unverändert, die Seite wird bei jedem
  Öffnen vom Gateway geladen.

---

## v1.9.157 — 2026-10-12 — Hinweis zu den Rechtstext-Links nennt den Weg zum App-Paket

Unter *Postfächer → Self-Service* hieß es nach einer Änderung der Links nur, das
App-Paket sei neu hochzuladen — der Knopf zum Herunterladen liegt aber unter
*Einrichtung → Outlook-Add-in*. Der Hinweis nennt jetzt diesen Weg.

---

## v1.9.156 — 2026-10-12 — Self-Service-App: Datenschutz und Nutzungsbedingungen erreichbar

Das App-Paket für Outlook/Teams (Tab „Signatur & Abwesenheit“) verlangt Links
zu Datenschutz und Nutzungsbedingungen; der Store zeigt sie jedem Nutzer vor
dem Hinzufügen. Beide zeigten auf die Startseite des Gateways — hinter der
Anmeldung, für Nutzer also eine Sackgasse, für Administratoren die Übersicht.

- Neue öffentliche Seite **/self/rechtliches**: was die App verarbeitet
  (Anmeldung über Entra ID, eigene Abwesenheit und Signaturwahl, Vorschau aus
  den Verzeichnisangaben), wo es bleibt, und dass der Betreiber des Gateways
  verantwortlich ist.
- *Postfächer → Self-Service*: zwei Felder für die eigenen Seiten deiner
  Organisation (nur https). Sind sie gesetzt, kommen sie ins Paket; sonst die
  Seite oben.
- **Zu tun:** Die Paketversion steigt dadurch. Lade das App-Paket
  („App-Paket herunterladen“ beim Outlook-Add-in, Abschnitt „Abwesenheit &
  Signatur in der linken Leiste“) unter *Integrierte Apps* neu hoch.

---

## v1.9.155 — 2026-10-12 — Add-in-Diagnose ohne feste Domäne

Die Diagnoseausgabe des Verfassen-Add-ins suchte im Text nach einer fest
eingetragenen Domäne. Sie sucht jetzt nach der Domäne des eigenen Postfachs.
Die Signaturerkennung selbst war davon nicht betroffen — sie arbeitet mit
einem Textmerkmal aus der gerenderten Signatur.

---

## v1.9.154 — 2026-10-12 — Self-Service-Tab: kein leerer Bildschirm mehr

Im Tab „Signatur & Abwesenheit“ (linke Leiste in Outlook) konnte die Seite
vollständig leer bleiben. Beide Fremdskripte — office.js und die
Teams-Bibliothek — standen im Kopf der Seite; solange ein CDN nicht antwortet,
zeichnet der Browser dann gar nichts, auch nicht „Lädt…“. Und bestätigte der
Host die Verbindung nie, gab es kein Zeitlimit.

- Im Tab wird office.js nicht mehr geladen (dort gibt es keinen Office-Host).
- Die Teams-Bibliothek lädt erst hinter dem Seiteninhalt.
- Antwortet Outlook/Teams nach 10 Sekunden nicht, erscheint eine Meldung und
  der Link „Im Browser öffnen“.

Seite im Browser und im Outlook-Add-in: unverändert.

---

## v1.9.153 — 2026-10-12 — Einheitliche Knöpfe auf allen Seiten

Die Linie aus v1.9.151 (*Einstellungen → Erweitert*) gilt jetzt für die ganze
Verwaltungsoberfläche; 89 Knöpfe auf 14 Seiten wurden angeglichen.

- **Blau** nur noch für den einen nächsten Schritt eines Ablaufs: Anmelden,
  Zustimmen zu Rechtstexten, die Schritte des Einrichtungsassistenten,
  Bestätigungen in Dialogen, „Verbinden“ mit dem Hub, „Abo abschließen“ und das
  Auslösen einer Sammelbestellung. Speichern, Suchen, Prüfen, Importieren,
  Herunterladen und die Debug-Werkzeuge sind grau.
- **Rot** für alles, was löscht oder verwirft: Vorlage löschen, Wiederherstellen
  aus einem Backup, Administrator entfernen, wartende Zertifikate verwerfen,
  Debug-Aufzeichnungen leeren. „Wiederherstellen“ war als blauer Knopf
  ausgezeichnet und per Stil rot übermalt; im Dunkelmodus stimmte das nicht.
- **Grösse** nur noch über die Klasse: kleine Knöpfe in Tabellen-, Listen- und
  Kopfzeilen, sonst normale. Die Postfachseite hatte allein 18 Knöpfe mit
  handgeschriebener Grösse in vier verschiedenen Varianten.
- **Reiter in den Zustimmungsdialogen** (neue Rechtstexte, Hub-Anbindung) nutzen
  die gemeinsamen Umschaltknöpfe. Der aktive Reiter wurde bisher per Skript
  eingefärbt, was der Dunkelmodus nicht erfasste.
- Ein Test hält die Linie auf allen Seiten fest; ein neuer blauer Knopf braucht
  dort eine Begründung.

Nicht betroffen sind die eigenständigen Seiten mit eigenem Stylesheet: der
Aufgabenbereich des Outlook-Add-ins, der Self-Service, das Nachrichtenportal
und die S/MIME-Selbstbedienung.

## v1.9.152 — 2026-10-12 — Routing-Zahlen aufklappbar; Erweiterungskarten auf der Relay-Seite ans Ende

**Neu: Was hinter den Zahlen der gerouteten Post steckt.** Unter *SMTP-Relay →
Hybrid-Koexistenz → Durch das Gateway geroutet* stand je Ziel nur eine Summe,
etwa „21 Fehler“, ohne Hinweis, welche Mail, an wen und warum. Die Zahlen unter
*Mails* und *Fehler* sind jetzt anklickbar und zeigen die einzelnen Vorgänge:
Zeitpunkt, Absender und Empfänger aus dem SMTP-Umschlag, Grösse und das
Ergebnis, bei einem Fehler mit der Meldung des Zielservers.

- Eine Mail, die erst nach mehreren Versuchen durchgeht (die Warteschlange
  wiederholt nach Exchange-Kadenz), zählt in der Summe bei jedem Versuch mit.
  In der Liste ist das jetzt erkennbar: Gleiche Kennung bedeutet dieselbe Mail,
  dazu „Versuch 2“, „Versuch 3“ usw. Die Kennung ist ein Prüfsummen-Präfix der
  Mail; Betreff und Inhalt liest das Gateway weiterhin nicht.
- Die Einzelvorgänge werden 30 Tage aufbewahrt, so lange, wie die Ansicht
  reicht. Die Tagessummen bleiben wie bisher länger erhalten.
- Aufgezeichnet wird ab diesem Update. Für ältere Vorgänge gibt es nur die
  Summen; die Ansicht sagt das, statt eine kürzere Liste kommentarlos neben eine
  grössere Zahl zu stellen.

**Relay-Seite: Erweiterungen wieder ans Ende.** Sende-Identitäten,
Domänen-Routing und Hybrid-Koexistenz stehen jetzt hinter Statistik, Lernmodus,
Geräten, Abweisungen und Protokoll — die Geräte-Einlieferung ist die
Kernfunktion des Relays.

## v1.9.151 — 2026-10-11 — Einheitliche Knöpfe unter „Erweitert“; Portal-Basis-URL unter „Erweiterte Einstellungen“

**Knöpfe unter *Einstellungen → Erweitert* folgen jetzt einer Linie.** Die
Seite hatte 40 Knöpfe in elf Varianten: Einige Aktionen waren kräftig blau
(„Zertifikat setzen“, „Test-Mail senden“, „Bundle herunterladen“), andere
gleichrangige grau, der Download des EXO-PowerShell-Zertifikats ein Link in
einem dritten Blau, und Grössen standen teils von Hand im Code.

- **Grau** für alle Aktionen der Seite, auch Senden und Herunterladen. Kräftiges
  Blau markiert in der Oberfläche den einen nächsten Schritt eines Ablaufs
  (Anmelden, Zustimmen, Einrichtungsassistent); die Karten unter *Erweitert*
  stehen jede für sich. Einzige Ausnahme ist die Bestätigung im Dialog zum
  Auftragsverarbeitungsvertrag.
- **Rot** nur für Löschen.
- **Grösse:** normal für Aktionen einer Karte, klein in Tabellen-, Listen- und
  Kopfzeilen (Warteschlange, Wächterliste, Allowlist-Zeile). „Speichern“ beim
  Gateway-Namen ist jetzt so gross wie alle anderen Speichern-Knöpfe.
- Ein Test hält die Linie fest.

**Portal-Basis-URL unter „Erweiterte Einstellungen“.** Unter *Einstellungen →
S/MIME → Nachrichtenportal* stand das Feld bisher in der Grundansicht. Leer
gelassen, leitet das Gateway die Adresse selbst ab; eine Angabe braucht es nur
im Sonderfall. Es erscheint jetzt mit dem Schalter *Erweiterte Einstellungen*,
wie Zugangscode, Aufbewahrung und Branding. Der gespeicherte Wert bleibt
unverändert wirksam.

## v1.9.150 — 2026-10-11 — Favicon

**Neu: eigenes Symbol im Browser-Tab.** Das Gateway hatte kein Favicon; der
Browser zeigte sein Standardsymbol, `/favicon.ico` antwortete mit 404. Jetzt
erscheint ein vereinfachter Briefumschlag aus dem Anmelde-Logo — blau, mit
goldenem Signaturschwung und grünem Schloss —, gestaltet so, dass er auch in
16 Pixeln lesbar bleibt, im hellen wie im dunklen Browser.

- Gilt für jede Seite: Verwaltung, Self-Service, Add-in, Nachrichtenportal,
  S/MIME-Selbstbedienung und die Einrichtungsseite vor der Zertifikatsausstellung.
- Ausgeliefert als SVG, als `favicon.ico` (16/32/48 Pixel) und als
  `apple-touch-icon.png` für den Startbildschirm von iPhone und iPad.

## v1.9.149 — 2026-10-11 — Listener: TLS 1.0/1.1 und statisches RSA für Relay-Geräte

**Behoben: Ältere Relay-Geräte scheiterten am STARTTLS-Handshake.** Der
SMTP-Listener nutzte Pythons TLS-Vorgaben. Unter OpenSSL 3 verbietet deren
Sicherheitsstufe 2 TLS 1.0/1.1 samt SHA-1-Signaturen, und unter OpenSSL 3.5 —
so im ausgelieferten Abbild — bleibt keine Suite mit statischem
RSA-Schlüsseltausch übrig. Ein Drucker oder Scanner, der STARTTLS versucht (der
Listener bietet es an), weicht nach einem gescheiterten Handshake in der Regel
nicht auf Klartext aus. Dass STARTTLS für Relay-Geräte keine Pflicht ist (seit
v1.8.7), half ihm deshalb nicht. Gemessen im Abbild: Ein Client mit nur
`TLS_RSA_WITH_AES_128_CBC_SHA256` (typisch für ältere HP-Multifunktionsgeräte)
fand keinen gemeinsamen Cipher, TLS 1.0 und 1.1 wurden als Protokoll abgelehnt.

- **Jetzt** nutzt der Listener OpenSSLs `DEFAULT`-Liste auf Stufe 0 mit TLS 1.0
  als Untergrenze, für jedes Zertifikat, auch die per SNI gewählten. Die
  Reihenfolge bestimmt der Server: Exchange und moderne Clients handeln
  weiterhin TLS 1.3 bzw. ECDHE mit AES-GCM aus; die alten Verfahren greifen nur,
  wenn ein Gerät nichts anderes kann. Unverschlüsselte, anonyme, RC4- und
  DES-Suites sind nicht enthalten.
- **Statisches RSA braucht ein RSA-Zertifikat.** Let's Encrypt stellt über
  certbot standardmässig ein EC-Zertifikat aus. Damit gehen TLS 1.0/1.1 (über
  ECDHE), ein Gerät, das *nur* statisches RSA beherrscht, aber weiterhin nicht.
  Für ein solches Gerät hinterlegst du unter *Einstellungen → Erweitert → SMTP-Zertifikat
  (separat)* ein Zertifikat mit RSA-Schlüssel, oder du trägst das Gerät in
  die Geräteliste ein und lässt es ohne STARTTLS einliefern.
- Scheitert die Lockerung (etwa ein OpenSSL ohne TLS 1.0), bleibt es bei den
  Vorgaben; der Listener startet in jedem Fall mit Zertifikat.
- Ausgehende Verbindungen (Smarthost, Port 587, Graph) bleiben bei den strengen
  Vorgaben. Ein Test hält fest, dass die Stufe nur am Listener gesenkt wird.

**Zu tun:** Aktualisiere, wenn Geräte mit TLS 1.0/1.1 einliefern sollen. Sonst
ändert sich nichts.

## v1.9.148 — 2026-10-11 — Self-Service als App in der linken Leiste; Lesen-Ansicht lädt in Outlook im Web

**Neu: App-Paket für die linke Leiste.** Abwesenheit und Signaturwahl waren
bisher nur über einen Knopf beim Lesen oder Verfassen einer Mail erreichbar.
Ein eigenes App-Paket (*Einrichtung → Outlook-Add-in → App-Paket
herunterladen*) legt den Self-Service links unter *Apps* ab, unabhängig von
einer geöffneten Mail. Laut Microsoft erscheint die App in Outlook im Web, in
Outlook für Windows (klassisch und neu), in Outlook für iOS und Android sowie in
Teams, nicht aber in Outlook für Mac. Dort bleibt der Knopf beim Lesen.

- Das Add-in bleibt daneben unverändert bestehen. Die Signaturwahl pro Mail
  gehört weiter zum Knopf beim Verfassen.
- Im Tab startet die Anmeldung mit einem Klick auf *Anmelden*. Ein selbsttätig
  geöffnetes Anmeldefenster würde der Popup-Blocker des Browsers aufhalten.
- Das Paket wird als Datei in *Integrierte Apps* hochgeladen. Eine neue Fassung
  trägt eine höhere Versionsnummer im Dateinamen und muss erneut hochgeladen
  werden. Die Nummer steigt wie beim Add-in nur bei inhaltlicher Änderung.
- Die Teams-Bibliothek wird vom Microsoft-CDN mit Integritätsprüfung geladen.

**Behoben: Die Lesen-Ansicht des Add-ins lud in Outlook im Web nicht.** Die
Seite des Knopfs beim Lesen wurde mit `X-Frame-Options: DENY` ausgeliefert.
Outlook im Web zeigt die Taskpane in einem eingebetteten Rahmen, und den
verbot diese Kopfzeile. Sie gilt jetzt nicht mehr für diese Seite, die auch
der Tab braucht. Die zulässigen Rahmen-Eltern nennen zusätzlich die Hosts von
Microsoft 365 (`*.cloud.microsoft`, Teams, `*.microsoft365.com`).

**Behoben: Versionsnummer ließ sich von außen hochzählen.** Ohne die
Einstellung „Add-in-Basis-URL“ stammt die Adresse im Manifest aus den
Kopfzeilen der Anfrage. Seit v1.9.147 ging sie in die Prüfsumme ein, die über
die Versionsnummer entscheidet. Jeder anonyme Abruf mit fremder Adresse hätte
die Nummer erhöht und die Einstellungsdatei geschrieben. Adresse und Kennung
zählen jetzt nicht mehr mit; eine andere Adresse ergibt ohnehin eine neue
App-Kennung.

**Zu tun:**
- Weil sich die Berechnung geändert hat, trägt das Add-in-Manifest einmalig
  v1.9.148. Klicke in *Integrierte Apps* beim Add-in einmal *Aktualisieren*.
- Für die App in der linken Leiste lädst du das Paket herunter und lädst es in
  *Integrierte Apps* hoch.

## v1.9.147 — 2026-10-11 — Add-in: Manifest-Version nur bei echter Änderung, Abmelden

**Manifest-Version.** Seit v1.9.143 trug das Add-in-Manifest die
Gateway-Version, also bei jedem Update eine neue Nummer, auch wenn sich am
Manifest nichts geändert hatte. In *Integrierte Apps* stand dadurch ständig ein
Update an, das keines war. Jetzt steigt die Nummer nur, wenn sich der Inhalt
des Manifests ändert: Knöpfe, Texte, Adressen oder eine Einstellung, die
Knopftexte bestimmt („Zentrale Abwesenheiten verwalten“). Die neue Nummer ist
dann die laufende Gateway-Version. Ändert sich der Inhalt ohne Gateway-Update,
zählt eine vierte Stelle hoch (z. B. 1.9.147.1). Die Nummer fällt nie, auch
nicht nach dem Rückspielen eines älteren Standes.

Bisher galt das Umschalten von „Zentrale Abwesenheiten verwalten“ als
bekannte Grenze: Es änderte die Knopftexte, aber nicht die Versionsnummer, und
kam erst mit dem nächsten Gateway-Update an. Das ist jetzt behoben.

**Zu tun:** Nach diesem Update trägt das Manifest einmalig v1.9.147. Wähle das
Add-in in *Integrierte Apps* einmal aus und klicke *Aktualisieren*. Danach
nur noch, wenn sich die Nummer unter `/addin/manifest.xml` erhöht hat. Die
Einrichtungsseite nennt jetzt die Wartezeit, die Microsoft angibt: Ein neu
bereitgestelltes Add-in erscheint nach 24 bis 72 Stunden (bisher stand dort
„bis zu 24 Stunden“).

**Abmelden.** Die Taskpane beim Verfassen und die Self-Service-Seite im Add-in
haben jetzt *Abmelden*. Die Anmeldung des Add-ins lag bis dahin dauerhaft im
Speicher des Add-ins und ließ sich ohne Eingriff in den Browser nicht
zurücksetzen. Das Sitzungsmerkmal ist signiert und wird vom Gateway nicht
gespeichert, es lässt sich daher nicht widerrufen. *Abmelden* entfernt es aus
dem Add-in und löscht den Sitzungskeks; danach ist eine neue Anmeldung nötig.

## v1.9.146 — 2026-10-11 — Add-in: Anmeldung in Outlook im Web nicht mehr vom Popup-Blocker verhindert

**Was falsch war.** Das Add-in öffnete das Anmeldefenster mit
`promptBeforeOpen: false`. Damit verzichtet Office im Web auf seinen eigenen
„Zulassen/Ignorieren“-Hinweis und öffnet das Fenster direkt. Der Klick auf
*Jetzt anmelden* im Add-in zählt für das Outlook-Fenster aber nicht als
Benutzeraktion, und der Popup-Blocker des Browsers (Standard in Edge und
Chrome) blockt das Fenster. In Outlook im Web erschien nur „Browser
restrictions prevented us from creating the dialog box“; anmelden ließ sich
niemand. Betroffen waren die Taskpane beim Verfassen und die Self-Service-Seite
im Add-in. Auf der Self-Service-Seite blieb der Fehler zudem stumm.

**Was jetzt gilt.** Beide Aufrufe verwenden den Standard. Office im Web zeigt
vor dem Anmeldefenster einen Hinweis; nach *Zulassen* öffnet sich das Fenster.
Wählst du *Ignorieren*, sagt das Add-in, wie es weitergeht. Microsoft rät
ausdrücklich davon ab, den Hinweis abzuschalten („Best practices and rules for
the Office Dialog API“). Ein Test prüft jeden Aufruf des Office-Dialogs.

**Zu tun:** nichts außer dem Update.

## v1.9.145 — 2026-10-11 — Gateway-Abwesenheitsantwort: nicht doppelt signiert

**Was falsch war.** Die Abwesenheitsantwort aus v1.9.144 lief über die
Transportregel noch einmal durch das Gateway und wurde dort wie normale Post
behandelt: Signatur und Banner kamen ein zweites Mal hinzu (der
Abwesenheitstext enthält sie schon), und das Gateway versuchte eine
S/MIME-Signatur. Die Regel nimmt automatische Antworten über den Kopf
`Auto-Submitted` aus, doch Microsoft Graph entfernt beim Versand
`Auto-Submitted` und `Precedence`, während eigene `X-`-Kopfzeilen erhalten
bleiben.

**Was jetzt gilt.** Die Antwort ist als bereits bearbeitet markiert und geht
an der Transportregel vorbei unverändert hinaus. Zusätzlich trägt sie
`X-Auto-Response-Suppress: All`, worauf Exchange und Outlook nicht
automatisch antworten. Abwesenheitsdienste, die nur `Auto-Submitted` beachten,
antworten womöglich, wegen der Sperre je Absender aber höchstens einmal.

## v1.9.144 — 2026-10-11 — Abwesenheitsantwort auch für eingehende S/MIME-Post von außen

**Was fehlte.** Eingehende S/MIME-Post von externen Absendern legt das Gateway
nach dem Entschlüsseln direkt in den Posteingang ab: im Modus Graph++ per IMAP
APPEND, im Modus Graph-only per Graph („Create message"). Graph kann nicht im
Namen einer fremden Adresse senden, ein echter Zustellweg steht dafür nicht
bereit. Eine Ablage ist aber keine Zustellung, und Exchange schickt dabei keine
Abwesenheitsantwort. Wer abwesend war, ließ verschlüsselt schreibende Partner
deshalb ohne Antwort. Derselbe Fall trat auf dem seltenen Weg auf, auf dem die
Mail per sendMail des Empfängers zugestellt wird: Absender ist dort der
Empfänger selbst, und Exchanges Antwort hätte ihn statt des Absenders erreicht.

**Was jetzt gilt.** Nach jeder solchen Ablage prüft das Gateway die
Abwesenheitseinstellung des Empfängers und antwortet selbst, nach denselben
Regeln wie Exchange:

- Abwesenheit eingeschaltet oder im geplanten Zeitraum.
- Absender im eigenen Tenant → interner Text; von außen → externer Text, je
  nach Einstellung an alle, nur an Kontakte des Empfängers oder an niemanden.
  Lassen sich die Kontakte nicht lesen, geht keine Antwort hinaus.
- Je Absender einmal, bis sich Status, Zeitraum oder Text der Abwesenheit
  ändern.
- Keine Antwort auf automatisch erzeugte Post (RFC 3834): `Auto-Submitted`,
  `Precedence: bulk/list/junk`, Listenpost, `X-Auto-Response-Suppress`, leerer
  Umschlag-Absender, Systemadressen wie mailer-daemon oder postmaster.

Die Antwort trägt `Auto-Submitted: auto-replied` und den Betreff
„Automatische Antwort: …" (bei englischsprachigem Postfach „Automatic reply:
…"). Anders als bei Exchange liegt sie danach in den *Gesendeten Elementen*
des Empfängers. Posteingangsregeln laufen für abgelegte Post weiterhin nicht.

Die Übersicht und der Tagesbericht zählen diese Antworten unter
„Abwesenheitsantworten (Gateway)".

Es ist nichts zu tun. Die Antwort nutzt die Berechtigungen, die das Gateway
für die zentrale Abwesenheit und den Graph-Versand ohnehin hat
(`MailboxSettings.ReadWrite`, `Mail.Send`). Für „nur Kontakte" braucht es
zusätzlich `Contacts.Read`; fehlt sie, unterbleibt in diesem Fall die Antwort
an externe Absender.

## v1.9.143 — 2026-10-11 — Add-in-Manifest trägt die Gateway-Version

**Was falsch war.** Das Add-in-Manifest meldete seit jeher die feste Version
`1.0.0`. Ein über *Integrierte Apps* im Microsoft 365 Admin Center
bereitgestelltes Add-in übernimmt Änderungen am Manifest aber nicht von selbst:
Du musst es dort aktualisieren, und das setzt eine höhere Versionsnummer
voraus. Neue Einstiegspunkte — etwa der Knopf in der Leseansicht für
Abwesenheit und Signatur (v1.9.97) — kamen bei zentral bereitgestellten
Add-ins deshalb nie an.

**Was jetzt gilt.** Die Manifest-Version ist die Gateway-Version.

**Was zu tun ist.** Nach diesem Update einmal im Admin Center unter
*Einstellungen → Integrierte Apps* das Add-in auswählen und **Aktualisieren**
wählen; dasselbe nach künftigen Updates, die das Add-in betreffen. Die
Einrichtungsseite nennt den Schritt jetzt ebenfalls.

## v1.9.142 — 2026-10-11 — Banner und Disclaimer auch im Textteil der Mail

**Was falsch war.** Das Gateway hängte Banner und Disclaimer nur an den
HTML-Teil einer Mail, an den Textteil nur die Signatur. Bei S/MIME-signierten
Mails, deren Inhalt danach niemand mehr ändern kann, fehlten Banner und
Disclaimer deshalb in der Textfassung. Bei unsignierten Mails fiel es nicht
auf, weil Exchange den Textteil dort aus dem HTML neu erzeugt. Wer Mails nur
als Text liest oder anzeigen lässt, sah bei signierter Post den Disclaimer nie.

**Was jetzt gilt.** Banner und Disclaimer stehen in beiden Teilen, im
Textteil durch eine Leerzeile von der Signatur getrennt, so wie die Blöcke im
HTML untereinander stehen.

Außerdem prüft die Vorlagenprüfung (seit v1.9.135 Teil der Postfach-Prüfung)
Abwesenheitsvorlagen jetzt mit ihren eigenen Platzhaltern. Bisher hätte sie
jede Abwesenheitsvorlage als fehlerhaft gemeldet (`'oof' is undefined`). Die
Postfach-Prüfung selbst prüft nur Signaturvorlagen und war nicht betroffen.

## v1.9.141 — 2026-10-11 — Abwesenheit: Zeitraum mit Uhrzeit, richtiges Ende, Prüfung von „bis“ vor „von“

**Uhrzeit im Zeitraum.** War eine Abwesenheit nicht ganztägig, nannte der Text
nur das Datum. Bei einer Abwesenheit von 01:30 bis 12:00 Uhr hieß es „Ich bin
am 11.10.2026 abwesend“, und wer um 13:00 schrieb, las etwas Falsches. Jetzt
steht die Uhrzeit dabei, wo der Tag nicht ganz gemeint ist: „am 11.10.2026 von
01:30 bis 12:00 Uhr“, „vom 10.10.2026, 14:00 Uhr bis 13.10.2026“. Die
englische Fassung (`{{ oof.period }}`) folgt genauso: „on 11.10.2026 from
01:30 to 12:00“.

**Ende um 00:00 ist das Ende des Vortags.** So enden ganztägige
Kalendertermine und viele in Outlook gesetzte Abwesenheiten. Der Text nannte
bisher den Folgetag: Ein ganztägiger Termin am 10.10. hieß „vom 10.10. bis
11.10.“, eine Woche bis einschließlich Freitag „bis Samstag“. Das betraf die
Abwesenheitsnotiz, die Kalender-Automatik und die Ankündigung kommender
Abwesenheiten. Die Platzhalter `{{ oof.abwesend_bis }}` nennen jetzt ebenfalls
den letzten Abwesenheitstag.

Den Text erzeugt jetzt eine einzige Stelle für alle Wege: Abgleich,
Kalender-Automatik, Ankündigung, Self-Service und Admin-Dashboard.

**„Bis“ vor „von“ wird abgelehnt.** Self-Service und Admin-Dashboard nahmen
einen Zeitraum an, dessen Ende vor dem Beginn lag, und die Vorschau zeigte
„vom 11.10.2026 bis 09.10.2026“. Beide lehnen das jetzt mit einer Begründung
ab, bevor etwas gespeichert wird. Auf /self erscheint der Hinweis schon bei der
Eingabe, und der Speichern-Knopf ist so lange gesperrt.

**/self: Meldungen.** Die Erfolgsmeldung nennt den gespeicherten Zustand
(„Deine Abwesenheit ist aus.“ statt immer „… gesetzt“). Ist die Abwesenheit
aus, sagt die Vorschau, dass sie zeigt, wie die Antwort beim Einschalten
aussähe. Bleibt das Speichern ohne Antwort, meldet die Seite das nach 30
Sekunden, statt endlos „Speichert…“ zu zeigen.

## v1.9.140 — 2026-10-11 — Abwesenheit: Signatur und Banner auch beim Speichern über /self und das Dashboard

**Was falsch war.** Ist „Signatur unter die Abwesenheit hängen“ bzw. „Banner
unter die Abwesenheit hängen“ eingeschaltet, hängt das Gateway beides unter
den Abwesenheitstext. Das tat aber nur der regelmäßige Abgleich. Wer die
Abwesenheit selbst über /self (oder das Outlook-Add-in) oder ein Admin über das
Abwesenheits-Dashboard setzte, schrieb den Text ohne Signatur und Banner. Der
nächste Abgleich fand den Text abweichend und schrieb ihn neu. Jedes
Neuschreiben setzt bei Exchange zurück, wem schon geantwortet wurde. Absender
konnten die Abwesenheitsantwort dadurch ein zweites Mal bekommen.

**Was jetzt gilt.** Signatur und Banner berechnet die Stelle, die den Text
erzeugt, für alle drei Wege gemeinsam. Selbst gesetzter und abgeglichener
Text sind damit gleich, und der Abgleich schreibt nichts mehr neu. Nur die
Vorschau auf /self lässt sie weg, weil sie Signatur und Banner selbst darunter
zeigt.

## v1.9.139 — 2026-10-11 — Graph++: interne Post wieder über den Exchange-Zustellweg

**Was falsch war.** Im Modus Graph++ legte das Gateway jede Mail an einen
Empfänger im eigenen Tenant per IMAP APPEND direkt in dessen Postfach, auch
rein interne Mails zwischen Postfächern, die das Gateway bearbeitet. IMAP
APPEND ist kein Zustellweg, es legt nur ab. Für diese Mails liefen deshalb
weder die Abwesenheitsnotiz noch Posteingangsregeln: Wer intern an eine
abwesende Kollegin schrieb, bekam keine Abwesenheitsantwort. Vorgesehen war
IMAP APPEND nur für eingehende entschlüsselte S/MIME-Post, so stand es auch in
der Dokumentation.

**Was jetzt gilt.** Entscheidend ist der Absender. Mails von Absendern im
eigenen Tenant gehen über Graph sendMail und nehmen den normalen
Exchange-Zustellweg. Mails von externen Absendern (eingehendes S/MIME) gehen
weiter per IMAP APPEND, denn Graph kann nicht im Namen einer fremden Adresse
senden. Scheitert Graph, fällt die interne Post auf IMAP APPEND zurück.

`sendMail` legt dabei eine Kopie in „Gesendete Elemente" des Absenders ab. Bei
internen Mails ohne Signatur entfernt das Gateway Outlooks inhaltsgleiches
Original, damit dort keine Duplikate stehen.

**Bekannte Grenze.** Für eingehende S/MIME-Mails von externen Absendern laufen
Abwesenheitsnotiz und Posteingangsregeln weiterhin nicht. Eine eigene
Abwesenheitsantwort des Gateways für diesen Fall ist vorgesehen.

Nur Graph++ ist betroffen. In den Modi `smtp` und Graph-only ändert sich nichts.

## v1.9.138 — 2026-10-11 — Anmeldung: Ziel wird geprüft und geht nicht mehr verloren

**Sicherheit: Weiterleitungsziel nach der Anmeldung.** Die Anmeldeseite nimmt
im Parameter `next` entgegen, wohin es nach dem Login weitergehen soll. Dieser
Wert wurde nicht ausreichend geprüft: Die Seite übernahm ihn im Browser direkt
aus der Adresszeile, ein Rückruf leitete ihn ungeprüft weiter, der andere
prüfte nur auf einen führenden Schrägstrich. Ein präparierter Anmeldelink
konnte dadurch nach erfolgreichem Login auf eine fremde Seite führen oder im
Browser Code im Fenster des Gateways auslösen. Voraussetzung war, dass jemand
über einen solchen Link selbst den Login durchführt.

Jetzt gilt eine einzige Prüfung für alle Wege: Erlaubt ist nur ein Pfad auf
diesem Gateway, alles andere führt zur Startseite. Die Anmeldeseite bekommt das
geprüfte Ziel vom Server und liest es nicht mehr selbst aus der Adresse.
**Zu tun:** aktualisieren. Schlüssel oder Zugangsdaten müssen nicht erneuert
werden.

**Microsoft-Login kehrt zur aufgerufenen Seite zurück.** Wer eine geschützte
Seite aufrief, etwa /self aus dem Outlook-Add-in, und sich auf der
Anmeldeseite mit „Mit Microsoft anmelden" anmeldete, landete danach auf der
Übersicht. Der Knopf gab das Ziel nicht an den Login weiter. Er tut es jetzt.

## v1.9.137 — 2026-10-11 — secure_io: Windows-Zweig aus dem Relay übernommen

`secure_io.py` ist in Gateway, Hub und SMTP-Relay inhaltsgleich. Das Relay
läuft auch als Windows-Dienst; dort meldet NTFS keine Unix-Rechte, und das
Härten der Geheimnisdateien beim Start warnte bei jedem Start umsonst. Unter
Windows überspringt `harden_tree()` den Schritt jetzt, den Schutz liefern dort
die Zugriffsrechte auf den Datenordner. Unter Linux, also im Gateway-Container,
ändert sich nichts.

## v1.9.136 — 2026-10-11 — Antworten nach außen behalten lesbare References

**Was falsch war.** Das Gateway schreibt jede bearbeitete Mail für den Rückweg
neu. Dabei faltete es Kopfzeilen nach der Vorgabe von Pythons email-Paket bei
78 Zeichen. Eine Kopfzeile, die sich so nicht umbrechen lässt, schrieb es
stattdessen als RFC-2047-Wort. Genau das trifft die Message-ID von Exchange
Online: 85 Zeichen ohne Leerzeichen. Bei jeder Antwort stand deshalb in
`References` statt `<AAAPR00MB0000…@….outlook.com>` ein
`=?utf-8?q?=3CAAAPR00MB0000…=40…?=`.

**Folgen.** Darin erkennt kein Mailprogramm eine Kennung. Beim Empfänger
fehlte der Bezug zur eigenen früheren Mail, die Konversation konnte
zerfallen. Kam eine Antwort darauf wieder durchs Gateway, fand die
Ketten-Erkennung die Ursprungsmail nicht mehr und hängte die volle Signatur
an, obwohl die Antwort-Signatur gegolten hätte. Lange Betreffzeilen mit
Umlauten wurden zudem regelwidrig zerlegt (ein kodiertes Wort direkt an
Klartext).

**Was jetzt gilt.** Beide Stellen, die empfangene Mails neu schreiben (der
reguläre Rückweg und der Weg über Port 587), nutzen eine gemeinsame Policy:
CRLF wie bisher, aber Zeilen bis 998 Zeichen, wie RFC 5322 sie erlaubt.
Fremde Kopfzeilen bleiben damit, wie sie gekommen sind. Was das Gateway selbst
setzt, wird weiterhin kodiert und gefaltet.

Zu tun ist nichts. Bereits verschickte Mails behalten ihre kodierten Kopfzeilen.

## v1.9.135 — 2026-10-09 — Farben der Nutzer-Mails, Postfach-Prüfung erkennt kaputte Vorlagen

**Farben wie vor dem Umbau.** Beim Umbau zu Vorlagen (v1.9.130/132) verloren zwei
Nachrichten ihre Farben:

- **Lesebestätigung:** Die grüne Überschrift „✓ Sichere Nachricht gelesen“ und der
  grüne Zeitpunkt hinter „Gelesen am“ sind wieder da.
- **Erneuerungsaufforderung:** Überschrift und Restlaufzeit stehen wieder ab
  sieben Tagen vor dem Ablauf (und danach) in Rot, sonst in Orange; ein
  abgelaufenes Zertifikat heißt wieder „ABGELAUFEN“. Dafür gibt es den
  Platzhalter `{{ dringend }}`.

Hast du eine dieser beiden Vorlagen schon angepasst, behält sie deine Fassung.
Die Farben bekommst du dann über „Standard wiederherstellen“.

**Farbe für einzelne Wörter im Freitext.** Der Freitext-Baustein kennt jetzt
`{farbe=#16a34a}Text{/farbe}`. Erlaubt sind nur Hex-Werte; alles andere bleibt
als Zeichen stehen. In der Textfassung der Mail fällt die Auszeichnung weg.

**Postfach-Prüfung.** Die Prüfung der Signaturvorlage meldete jede Vorlage als
„ok“, auch eine, die sich nicht rendern ließ oder gar nicht mehr existierte. Das
Rendern fängt Fehler bewusst selbst ab, damit eine kaputte Vorlage den Mailfluss
nicht anhält. Die Prüfung wartete aber auf genau diesen Fehler. Jetzt meldet sie
eine fehlerhafte oder fehlende Vorlage als Fehler, mit Grund. Eine fehlende
Textfassung (`.txt`) gilt weiterhin nicht als Fehler.

## v1.9.134 — 2026-10-08 — Selbstverwaltung ohne Freischaltung durchspielbar

Ist die Selbstverwaltung für das Gateway nicht freigeschaltet, zeigt `/self` den
Hinweis „Nur Anzeige — … Du kannst alles durchspielen, aber nicht speichern".
Tatsächlich waren in diesem Zustand alle Felder gesperrt: Abwesenheit,
Zeitraum, Vorlagenwahl und Ankündigung. Durchspielen ging also nicht. Jetzt
entfällt nur der Speichern-Knopf; die Vorschau folgt jeder Änderung. Das
Speichern verweigert der Server ohne Freischaltung weiterhin selbst.

## v1.9.133 — 2026-10-08 — Live-Vorschau für Abwesenheit, Banner und Disclaimer

Die Live-Vorschau im Baukasten renderte jede Vorlage wie eine Signatur und hängte
Banner und Disclaimer des gewählten Postfachs an. Bei einer Abwesenheitsvorlage
mit `{{ oof.zeitraum }}` brach das Rendern ab, weil diese Werte nur bei der
Abwesenheit bereitstehen. Die Vorschau zeigte dann nur den Banner des Postfachs.
Beim Bearbeiten eines Banners erschien zusätzlich der Banner des Postfachs.

Jetzt richtet sich die Vorschau nach der Art der Vorlage:

- **Abwesenheitsvorlagen** werden wie im Betrieb gerendert, mit einem
  Beispielzeitraum.
- **Banner und Disclaimer** erscheinen allein.
- **Signaturen** zeigen wie bisher, was das Postfach tatsächlich bekäme.

Die Anleitungen für den Zertifikatsbezug über den Hub und über DigiCert nannten
die Restlaufzeit ein zweites Mal. Bei einem schon abgelaufenen Zertifikat stand
dort „läuft in -3 Tagen ab". Der Satz entfällt. Die Erneuerungsaufforderung nennt
Restlaufzeit und Ablauf bereits darüber.

## v1.9.132 — 2026-10-08 — Erneuerungsaufforderung als Vorlage

Die Mail an den Postfachinhaber, dass sein Zertifikat bald abläuft oder schon
abgelaufen ist, ist jetzt eine Vorlage: *Vorlagen → Auswahl → „Nachrichten an
Postfachinhaber" → „Zertifikat: Erneuerung fällig"*. Platzhalter sind
`{{ empfaenger }}`, `{{ tage }}`, `{{ ablauf }}` und `{{ abgelaufen }}`. Der
Unterschied zwischen „läuft bald ab" und „abgelaufen" steht als Bedingung im Text
und im Betreff, du kannst also beide Fassungen umformulieren. Vorbelegt ist der
bisherige Wortlaut.

Die Anleitung der Zertifizierungsstelle wird weiterhin unter dem Text angefügt.
Sie gehört nicht zur Vorlage, denn sie hängt an der Bezugsart des Postfachs und
trägt beim manuellen Bezug den Upload-Link. Als Platzhalter ließe sie sich
versehentlich löschen. Die Postfachinhaber bekämen dann keinen Weg zur
Erneuerung mehr genannt.

Die Überschrift ist jetzt immer orange. Bisher wurde sie in der letzten Woche vor
dem Ablauf rot; eine Farbe, die von der Restlaufzeit abhängt, kann ein
Baukasten-Baustein nicht tragen.

**Maskierung der Anleitungen.** Die Anleitungen der Zertifizierungsstellen setzten
ihre Werte unmaskiert ins HTML ein: den Anbieternamen aus dem Hub-Katalog, die
Postfachadresse, das Ablaufdatum, die Portal-Adresse aus der
Postfachkonfiguration und den Upload-Link. Alle Werte werden jetzt maskiert.
Zu tun ist nichts.

## v1.9.131 — 2026-10-08 — Portal-Antwort als Vorlage

Antwortet ein externer Empfänger im Portal, geht seine Antwort als Mail an den
Absender der verschlüsselten Nachricht. Auch diese Mail ist jetzt eine Vorlage:
*Vorlagen → Auswahl → „Nachrichten an Postfachinhaber" → „Portal: Antwort des
Empfängers"*. Anpassen lassen sich die Überschrift, der einleitende Satz, die
Angaben zum Antwortenden und der Betreff. Platzhalter sind `{{ von }}`,
`{{ adresse }}`, `{{ betreff }}` und `{{ anhaenge }}`. Vorbelegt ist der bisherige
Wortlaut.

Zwei Teile gehören bewusst nicht zur Vorlage:

- **Der Antworttext** wird unter dem Text der Vorlage angefügt. Als Platzhalter
  ließe er sich beim Umformulieren versehentlich löschen. Die Antwort käme dann
  nie an, ohne dass es jemand bemerkt.
- **Das Kennwort `[verschlüsselt]`** wird weiterhin vor den Betreff gesetzt,
  solange die Verschlüsselung per Betreff-Kennwort eingeschaltet ist. Es sorgt
  dafür, dass eine Rückantwort aus Outlook wieder verschlüsselt ins Portal geht
  statt im Klartext hinaus.

Name, Antworttext und Anhangnamen stammen vom Portal-Nutzer. Sie werden
maskiert und weder als Platzhalter noch als Auszeichnung ausgewertet.

## v1.9.130 — 2026-10-08 — Portal-Nachrichten anpassbar, Vorlagen richtig einsortiert

**Portal-Nachrichten als Vorlagen.** Die Benachrichtigung über eine verschlüsselte
Nachricht, der Zugangscode und die Lesebestätigung standen bisher fest im Quelltext,
deutsch und unveränderlich. Sie sind jetzt Vorlagen im Baukasten, genau wie die
Nachrichten zum Zertifikatsbezug: *Vorlagen → Auswahl → „Nachrichten an externe
Empfänger"* bzw. *„Nachrichten an Postfachinhaber"*. Vorbelegt ist der bisherige
Wortlaut, „Standard wiederherstellen" holt ihn zurück. Über dem Editor steht, welche
Platzhalter die jeweilige Nachricht kennt (`{{ absender }}`, `{{ link }}`,
`{{ code }}` …). Der Satz zum Zugangscode folgt weiterhin der Einstellung
„Zugangscode"; er steht als Bedingung im Text und lässt sich mit umformulieren.
Die Gültigkeit des Codes im Text stammt jetzt aus derselben Konstante, die ihn
prüft, statt als feste „15" danebenzustehen.

Im Freitext-Baustein darf ein Link jetzt auch auf einen Platzhalter zeigen:
`[Nachricht öffnen]({{ link }})`. Bisher fiel ein solches Ziel wegen der
Leerzeichen durch. Andere Ziele als `http(s)`, `mailto`, `tel` und relative Pfade
bleiben ausgeschlossen.

**Vorlagen in der falschen Liste.** Die mitgelieferten Vorlagen „Banner" und
„Disclaimer" trugen keine Art und erschienen deshalb auf jeder Installation unter
den Signaturen statt unter Banner bzw. Disclaimer. Sie tragen die Art jetzt. Beim
Start werden bestehende Exemplare nachgezogen, sofern sie noch gar keine Art haben
und nirgends als etwas anderes zugewiesen sind. Eine ausdrücklich gewählte Art
bleibt unangetastet.

Von Hand angelegte Vorlagen ohne Baukasten ließen sich bisher nicht umsortieren:
Die Auswahl „Art" stand zwar über dem Quelltext, gespeichert wurde sie aber nur
beim Speichern im Baukasten. Sie wirkt jetzt sofort und meldet am Feld, ob es
geklappt hat; das gilt auch im Baukasten, wo der Speichern-Knopf nach einer reinen
Art-Änderung gesperrt blieb. Eine solche Vorlage öffnet danach weiterhin im
Quelltext. Ebenso ordnet die Typisierung beim Start jetzt auch handgeschriebene
Vorlagen ein, die ausschließlich als Banner oder Disclaimer zugewiesen sind. Sie
wurden bisher übergangen.

Prüfe nach dem Update unter *Vorlagen*, ob in der Liste „Signaturen" noch
etwas steht, das dort nicht hingehört. Die Art lässt sich direkt über dem Editor
umstellen.

**Maskierung in Verwaltungsmails.** In Benachrichtigungen an die Verwaltung gingen
mehrere Werte aus fremder Quelle ungefiltert ins HTML: Fehlertexte von
Zertifizierungsstellen, das Subject eines Zertifikats, der Anbietername aus dem
Katalog und die Browserkennung bei einer lokalen Anmeldung. Die Maskierung sitzt
jetzt in der gemeinsamen Zeilenfunktion dieser Mails statt bei einzelnen
Aufrufern. Nichts zu tun.

## v1.9.129 — 2026-10-07 — Gemeinsamer Relay-Baustein nachgezogen

Interne Änderung ohne Auswirkung auf das Gateway: Die mit dem EXO SMTP Relay
geteilte Prüfung kennt jetzt Domäneneinträge der Form `@firma.de` in der Handliste
des Relays. Das Gateway führt keine solchen Einträge; seine Prüfung bleibt
adressgenau.

## v1.9.128 — 2026-10-06 — Zwei Tests berichtigt

Interne Änderung ohne Auswirkung auf den Betrieb. Die Prüfung, dass Vorlagen sich in
Bausteine zerlegen lassen, nimmt jetzt die mitgelieferten Vorlagen statt des
Vorlagenverzeichnisses der Installation (dort prüfte sie je nach Bestand alles oder
nichts). Ein Oberflächentest erwartete noch zwei Hinweise „noch nicht erprobt" in der
Postfachverwaltung, die seit v1.9.91 entfallen sind.

## v1.9.127 — 2026-10-06 — Scanner-Abbrüche wirklich leiser

Abgebrochene TLS-Handshakes fremder Rechner auf Port 25 (meist Port-Scanner) sollten
seit v1.8.x als einzeilige INFO-Meldung erscheinen statt als ERROR mit Traceback.
Das griff nie: Der SMTP-Baustein meldet solche Abbrüche nicht als TLS-Fehler, sondern
in einer eigenen Hülle, und der Filter prüfte nur die Hülle. Im Protokoll stand das
Rauschen deshalb weiter als Fehler. Jetzt wird die eigentliche Ursache in der Hülle
geprüft. Echte Fehler bleiben ERROR mit Traceback.

## v1.9.126 — 2026-10-06 — Protokoll: Markierung kopieren auf dem iPhone

Auf dem iPhone legt Safari in den Protokollkästen beim langen Drücken eine
Markierung an, zeigt sie aber nicht an: keine Hervorhebung, keine Griffe, kein Menü
„Kopieren". Gemessen mit der Diagnose aus v1.9.124 — die Auswahl besteht, sie wird
nur nicht gezeichnet. Außerhalb der Kästen funktioniert es normal.

Die Seite merkt sich die Markierung deshalb selbst. Der Knopf am Kasten heißt dann
„Markierung kopieren (N Zeichen)" und kopiert genau das Markierte; ohne Markierung
weiterhin den ganzen Inhalt. Das Suchergebnis hat jetzt ebenfalls einen solchen
Knopf. Am Desktop ändert sich nichts außer der Beschriftung.

## v1.9.125 — 2026-10-06 — Protokoll-Diagnose oben

Die Messanzeige von `/log?diag=1` steht jetzt am oberen Rand (unten verdeckte
sie die Browserleiste mancher Telefone) und schreibt zusätzlich Rollbewegungen des
Protokollkastens und Skriptfehler mit.

## v1.9.124 — 2026-10-06 — Protokoll: Umbruch zurückgenommen, Diagnose für Touch-Geräte

Der Umbruch aus v1.9.123 hat das Markieren auf dem iPhone nicht ermöglicht und ist
wieder entfernt; das Protokoll zeigt wieder eine Zeile je Eintrag. Mit `?diag=1`
an der Adresse der Protokollseite (`/log?diag=1`) erscheint unten eine Messanzeige:
Sie listet, was beim Berühren und Markieren geschieht (Ziel-Element,
Auswahländerungen, Stilwerte des Kastens). Damit lässt sich die Ursache am Gerät
selbst feststellen.

Die Markierung im dunklen Protokollkasten hat außerdem eine eigene, deutlich
sichtbare Farbe; die Standardfarbe hob sich vom dunklen Grund kaum ab.

## v1.9.123 — 2026-10-06 — Protokoll am Telefon wieder markierbar

Im Protokoll (Live-Ansicht und Suchergebnis) ließ sich auf dem iPhone nichts
markieren: Beim langen Drücken erschien nur die Lupe, eine Auswahl entstand nicht.
Text außerhalb des Protokollkastens war markierbar. Der Kasten war das einzige
Element, das in beide Richtungen rollte; das lange Drücken geriet an die seitliche
Rollgeste. Bei schmalen Bildschirmen brechen die Zeilen jetzt um, und der Kasten
rollt nur noch senkrecht. Am Desktop bleibt es bei einer Zeile je Eintrag.

## v1.9.122 — 2026-10-05 — Prüfwerkzeuge: auch die Betreiber-Seite prüfbar

Interne Änderung ohne Auswirkung auf den Betrieb: Die Prüfungen für breite Tabellen
und für den Aufbau der Einstellungszeilen lassen sich mit `--hub` zusätzlich auf die
Betreiber-Seite anwenden, wie die übrigen Prüfungen schon.

## v1.9.121 — 2026-10-05 — Prüfwerkzeug: Anmelde-Bremse als gemeinsame Datei

Interne Änderung ohne Auswirkung auf den Betrieb: Die Brute-Force-Bremse für
Anmeldungen (`login_drossel.py`) wird jetzt zusätzlich auf Gleichstand mit der
Betreiber-Seite geprüft, die dieselbe Datei nutzt.

## v1.9.120 — 2026-10-05 — Filterfelder mit Löschkreuz, verborgene Elemente bleiben verborgen

Die Filterfelder auf **Postfächer** und **S/MIME** haben jetzt wie die
Abwesenheits-Übersicht ein ×, das den Filter leert. Alle drei nutzen denselben
Baustein.

Elemente mit dem Attribut `hidden` bleiben jetzt überall verborgen. Bisher konnte
eine Stilregel sie wieder sichtbar machen. So erschien zuletzt „Fehlende
Berechtigungen erteilen", obwohl nichts fehlte.

## v1.9.119 — 2026-10-05 — Abwesenheit: Übersicht filtern

Über der Übersichtstabelle der Seite **Abwesenheit** gibt es jetzt ein Filterfeld
(Name oder Adresse; × leert es) und den Knopf **„Status = an"**. Er zeigt nur
Postfächer, deren Abwesenheit eingeschaltet ist: immer an, geplant oder gerade
abwesend. Ist ein Filter aktiv, steht daneben, wie viele Postfächer er zeigt.
Den Zustand des Knopfs merkt sich dein Browser.

## v1.9.118 — 2026-10-05 — Abwesenheit: normale Seitenbreite, Knopf- und Bildhinweis korrigiert

Die Seite **Abwesenheit** lief über die volle Fensterbreite. Ihre
Einstellungs-Karten zogen sich dadurch weit auseinander, Auswahlfelder wurden
über 1200 px breit. Sie hat jetzt die normale Breite; die Übersichtstabelle
passt hinein und bleibt auf schmalen Anzeigen waagerecht rollbar.

Behoben: „Fehlende Berechtigungen erteilen" wurde angezeigt, obwohl alle
Berechtigungen erteilt waren.

Korrigiert: Der Hinweis zu *Signatur/Banner unter die Abwesenheit hängen*
behauptete, Bilder erschienen in Abwesenheitsantworten meist nicht. Tatsächlich
stecken sie als eingebettete Daten im Text: Outlook und die meisten
Mailprogramme zeigen sie an, Gmail blendet sie aus.

## v1.9.117 — 2026-10-05 — Berechtigungen prüfen und fehlende direkt erteilen

Der Einrichtungsassistent zeigte im Schritt *Entra App-Registrierung* die
beantragten Berechtigungen und dazu den festen Text „Admin-Consent: erteilt",
auch wenn eine Rolle gar nicht erteilt war. Beantragt ist aber nicht erteilt.
Eine Rolle, die nach der Einrichtung neu hinzukam (etwa `MailboxSettings.ReadWrite`
für die zentrale Abwesenheitsnotiz), steht in der Portal-Liste und fehlt trotzdem.

Jetzt zeigt eine Tabelle je Berechtigung den **tatsächlichen Stand**. Er wird aus
dem Anwendungstoken gelesen, das Entra dem Gateway ausstellt (✓ erteilt, ✗ fehlt,
? nicht prüfbar). Fehlt etwas, erteilst du es über **„Fehlende Berechtigungen
erteilen"**: Admin-Anmeldung im neuen Fenster, danach werden nur die
Berechtigungen nachgetragen. Client-Secret und Anmeldezertifikat bleiben
unverändert, anders als beim erneuten Durchlaufen der Anmeldung im Assistenten.

Dieselbe Prüfung steht beim Schalter *Zentrale Abwesenheiten verwalten* im
Assistenten und auf der Seite **Abwesenheit** unter *Einstellungen*, dort auf
die beiden nötigen Berechtigungen beschränkt (`MailboxSettings.ReadWrite`,
`Calendars.Read`). Meldet die Übersicht fehlenden Zugriff auf Postfächer, führt
ein Link dorthin.

Neu erteilte Rollen stehen erst in einem neuen Token. Entra braucht dafür
mitunter einige Minuten; „Erneut prüfen" zeigt den aktuellen Stand.

## v1.9.116 — 2026-10-05 — Abwesenheit: Hinweis verweist auf den richtigen Schalter

Ist die zentrale Abwesenheitsnotiz aus, verwies der Hinweis oben auf der Seite
**Abwesenheit** noch auf die Seite Postfächer. Der Schalter liegt seit v1.9.112
aber auf derselben Seite unter *Einstellungen*, und der Link springt jetzt
dorthin. Außerdem verschwindet der Hinweis jetzt, sobald du den Schalter
einschaltest, und erscheint wieder, wenn du ihn ausschaltest. Bisher änderte er
sich erst beim nächsten Laden der Übersicht.

## v1.9.115 — 2026-10-05 — Outlook-Add-in: eine Rubrik, ein Knopfname

Das Add-in hat zwei Einstiegspunkte: einen beim Verfassen (Signatur einfügen) und
einen beim Lesen (Selbstverwaltung). Sie erschienen bisher unter zwei Rubriken
(„Signatur" und „Self-Service") mit zwei Knopfnamen. Jetzt tragen beide **den
Gateway-Namen als Rubrik** und denselben Knopf **„Signatur & Abwesenheit"**. Ist
*Zentrale Abwesenheiten verwalten* aus, heißt der Knopf nur **„Signatur"**. Auch
der Anzeigename des Add-ins ist jetzt der Gateway-Name.

Beim Verfassen führt in der Seitenleiste ein Link „Meine Abwesenheit & Signatur
verwalten" zur Selbstverwaltung und von dort zurück zum Einfügen.

Behoben: Der Gateway-Name stand unmaskiert im Manifest. Ein Name mit „&" oder
„<" machte es ungültig, und Outlook lehnte es beim Hochladen ab.

**Zu tun:** Rubrik und Knopfname stehen im Manifest. Damit sie in Outlook
erscheinen, verteile das Manifest neu (*Einstellungen → Outlook Add-in*, im
Microsoft 365 Admin Center aktualisieren bzw. neu laden). Dasselbe gilt, wenn du
später *Zentrale Abwesenheiten verwalten* umschaltest.

## v1.9.114 — 2026-10-05 — Abwesenheiten als zuschaltbare Funktion, vordefinierte Gruppe „Alle Postfächer"

**Zentrale Abwesenheiten verwalten** ist jetzt ein Schalter im Einrichtungsassistenten
unter *Modus & Funktionen*. Ist er an, erscheinen der Menüpunkt **Abwesenheit**, die
Spalte *Abwesenheit* auf der Seite Postfächer, die Abwesenheit als Standard und als
Gruppenregel sowie die Abwesenheits-Karten im Self-Service. Ist er aus, ist all das
ausgeblendet. Dann läuft auch kein Abgleich der Abwesenheitstexte und keine
Kalender-Automatik im Hintergrund weiter, und der Self-Service fasst die
Abwesenheit bei Exchange nicht an. Bereits gesetzte Vorlagen-Zuordnungen bleiben
erhalten und wirken wieder, sobald du den Schalter einschaltest.

Bei neuen Installationen ist der Schalter aus. **Bestandsanlagen, die Abwesenheiten
schon nutzen, bekommen ihn beim Update automatisch eingeschaltet.** Kriterien: zentrale
Notiz oder Kalender-Automatik an, oder eine Abwesenheitsvorlage als Standard, in
einer Gruppenregel oder an einem Postfach. Du musst nichts tun.

**Vordefinierte Gruppe „Alle Postfächer":** Unter *Interne Gruppen* steht jetzt
eine Gruppe, die immer alle aktivierten Postfächer enthält, auch neu
hinzugekommene. Sie lässt sich in Gruppenregeln, für Banner-Kampagnen, für die
Self-Service-Freigabe und mit Gruppen-Variablen nutzen. Umbenennen, löschen oder ihre
Mitglieder von Hand pflegen kannst du sie nicht. Bei Gruppen-Variablen hat jede
gezielte Gruppe Vorrang vor „Alle Postfächer".

## v1.9.113 — 2026-10-05 — Vorlagen: Signatur und Abwesenheit sind Nutzerwahl, Banner und Disclaimer Richtlinie

Die Option **Vorlagen-Richtlinien** je Postfach koppelte bisher alle Vorlagen:
Wer einem Postfach eine eigene Signatur gab — in der Postfach-Tabelle oder im
Self-Service —, musste die Option abschalten und verlor damit **auch Banner und
Disclaimer der Richtlinie**. Im Self-Service geschah das still: Eine Signaturwahl
setzte die Option automatisch aus.

Das Modell ist jetzt getrennt:

* **Signatur, Antwort-Signatur, Abwesenheitsnotiz** sind eine Wahl je Postfach.
  Ohne eigene Wahl gilt der **Standard**: die Gruppen-Regel, sonst die
  gateway-weite Vorgabe im Abschnitt *Standards und Richtlinien*. In der
  Postfach-Tabelle steht dafür die Auswahl „Standard (…)"; ein Postfach mit
  dieser Auswahl wandert mit, wenn du den Standard änderst. „— keine —" ist eine
  ausdrückliche Wahl.
* **Banner und Disclaimer** (und die Add-in-Auswahl) bleiben verbindliche
  Richtlinie. Die Option *Vorlagen-Richtlinien* betrifft nur noch sie — wer sie
  für ein Postfach abschaltet, gibt ihm eigene Banner/Disclaimer.

**Self-Service:** Unter *Self-Service* legst du mit den neuen Schaltern
*Wählbare Kategorien* fest, was freigeschaltete Nutzer wählen dürfen: Signatur,
Antwort-Signatur, Abwesenheitsnotiz (Vorgabe: Signatur und Abwesenheitsnotiz —
wie bisher). Die Antwort-Signatur ist neu wählbar. Eine Wahl lässt Banner und
Disclaimer unberührt; zulässig sind nur Vorlagen der passenden Art.

**Umstellung des Bestands:** Beim ersten Start wird die Konfiguration einmalig
so umgeschrieben, dass jedes Postfach **genau die Vorlagen behält, die es bisher
bekam**. Postfächer ohne Richtlinien-Option bekommen ihre bisherige Signatur
ausdrücklich eingetragen (ein fehlender Eintrag hiess bisher „default" bzw.
„keine", künftig hiesse er „Standard"); bei Postfächern mit Richtlinien-Option
werden wirkungslose Kopien alter Werte entfernt. Du musst nichts tun.

Dabei auf dieselbe Auflösung umgestellt und damit behoben:

* Der **Add-in-Abruf** einer Signatur wendete die Richtlinie nicht an: Bei aktiver
  Richtlinie bot das Add-in alle Vorlagen an, wies die gewählte beim Abruf aber
  ab und fiel auf das (oft leere) Postfach-Feld zurück.
* Die **Live-Vorschau** im Baukasten zeigte bei aktiver Richtlinie nicht den
  Banner/Disclaimer der Richtlinie, sondern ein wirkungsloses Postfach-Feld.
* Der **Postfach-Check** prüfte die Signaturvorlage aus dem Postfach-Feld statt
  der wirksamen Vorlage.

## v1.9.112 — 2026-10-04 — Abwesenheits-Einstellungen gebündelt + Speicher-Verlust behoben

Die OOF-/Kalender-Betreibereinstellungen (zentrale Abwesenheitsnotiz ein/aus,
Kalender-Automatik samt Mindestdauer und Leseintervall, Signatur/Banner anhängen)
sind von der Postfächer-Seite auf die Seite **Abwesenheit** umgezogen — der ganze
Abwesenheits-Dunstkreis sitzt jetzt beisammen. Die Kalender-Automatik je Postfach
wird nur noch dort über „Bearbeiten" gesetzt (der doppelte Schalter in der
Postfach-Tabelle entfällt).

Dabei behoben: Das Speichern der Postfächer-Seite baute jeden Eintrag neu auf und
**verwarf dabei Einstellungen, die anderswo gesetzt wurden** — die Kalender-Automatik
je Postfach, die Ankündigungs-Einstellungen und die Self-Service-Vorlagenfreigabe
gingen bei jedem Speichern verloren. Diese Felder werden jetzt aus dem vorherigen
Stand übernommen und bleiben erhalten.

## v1.9.111 — 2026-10-04 — Dashboard „Abwesenheit": Abwesenheit zentral je Nutzer setzen

Im Abwesenheits-Dashboard lässt sich die Abwesenheit jetzt pro Postfach direkt
durch die Verwaltung setzen: Je Zeile öffnet „Bearbeiten" einen Editor für
Status (aus / immer an / Zeitraum mit Datum und optionaler Uhrzeit), die
Kalender-Automatik (Vorgabe / an / aus) und die Ankündigungs-Einstellungen. Das
Ergebnis wird sofort bei Exchange gesetzt — der Mitarbeiter muss nichts selbst
tun.

Die zugewiesene Abwesenheitsvorlage bleibt dabei unberührt (sie wird weiterhin
über die Postfächer-Seite bzw. die Richtlinien vergeben) und wird im Editor nur
angezeigt. Ist einem Postfach keine Vorlage zugewiesen, schaltet der Editor nur
Status und Zeitraum und lässt den vorhandenen Text unverändert.

## v1.9.110 — 2026-10-03 — Dashboard „Abwesenheit": Übersichtstabelle mobil rollbar

Die Übersichtstabelle des neuen Abwesenheits-Dashboards bekam auf schmalen
Anzeigen keinen waagerechten Rollbereich mit Mindestbreite — auf dem Telefon
hätten sich die sechs Spalten zusammengequetscht. Behoben (rollbarer Bereich +
Mindestbreite), wie bei den übrigen breiten Tabellen.

## v1.9.109 — 2026-10-03 — Neues Dashboard „Abwesenheit" (Übersicht + Vorgaben)

Neuer Menüpunkt **Abwesenheit** (Verwaltung): eine Übersicht aller aktivierten
Postfächer mit ihrem Abwesenheits-Status — wer gerade abwesend ist, der Zeitraum,
die zugewiesene Abwesenheitsvorlage sowie der Zustand von Kalender-Automatik und
Ankündigung. Die Statusdaten kommen aus einem gecachten, nebenläufigen Abruf über
alle Postfächer (5-Minuten-Cache, Knopf „Aktualisieren"), damit die Seite auch bei
vielen hundert Postfächern zügig lädt.

Zusätzlich lassen sich hier die **betreiberweiten Vorgaben für die Ankündigung**
setzen (Umfang: die nächsten X Abwesenheiten oder die der nächsten X Tage; ob
private Termine mitzählen; ob die Zeile auch externen Absendern gezeigt wird).
Einzelne Nutzer können diese Vorgaben im Self-Service weiterhin übersteuern.

Dies ist die erste Stufe; das zentrale Setzen der Abwesenheit je Nutzer durch die
Verwaltung folgt.

## v1.9.108 — 2026-10-03 — Self-Service: Ankündigung kommender Abwesenheiten einstellen

Nutzt die zugewiesene Abwesenheitsvorlage die Ankündigungs-Variable, können die
Postfach-Nutzer sie jetzt auf der Self-Service-Seite (/self, auch als
Outlook-Add-in) selbst steuern: an/aus, Umfang (die nächsten X Abwesenheiten oder
die Abwesenheiten der nächsten X Tage), ob private Termine mitzählen und ob die
Zeile auch externen Absendern gezeigt wird (standardmäßig nur intern). Die
Vorschau zeigt die Wahl sofort. Nutzt die Vorlage die Variable nicht, bleibt der
Abschnitt ausgeblendet — die Einstellung hätte dort keine Wirkung.

Die Werte werden serverseitig geprüft und auf sinnvolle Grenzen gebracht
(1–50); jede Aktion bezieht sich ausschließlich auf das eigene, im Gateway
verwaltete Postfach.

## v1.9.107 — 2026-10-03 — Abwesenheit: Ankündigung künftiger Abwesenheiten in der Vorlage

Abwesenheitsvorlagen kennen zwei neue Platzhalter: **`{{ oof.ankuendigung }}`**
(deutsch) und **`{{ oof.announcement }}`** (englisch). Sie werden zu einer fertigen
Zeile mit den nächsten geplanten Abwesenheiten, gelesen aus dem Kalender (Termine
mit Status „Abwesend" ab der eingestellten Mindestdauer) — zum Beispiel „Weitere
geplante Abwesenheiten: vom 02.11.2026 bis 06.11.2026; am 20.11.2026." Die aktuell
laufende Abwesenheit wird ausgenommen, sie steht ohnehin im übrigen Text.

Steht keiner der Platzhalter in der zugewiesenen Vorlage, wird der Kalender dafür
gar nicht erst gelesen (kein zusätzlicher Graph-Zugriff). Die Zeile erscheint
standardmäßig **nur im internen** Abwesenheitstext, nicht im externen. Umfang
(Anzahl der genannten Abwesenheiten bzw. Vorausschau in Tagen), das Mitzählen
privater Termine und die externe Sichtbarkeit sind je Postfach einstellbar.

Die Variablen stehen in der Variablen-Hilfe des Vorlagen-Editors (Vorlagenart
„Abwesenheit"). Der Kalender wird über denselben Cache gelesen wie die
Kalender-Automatik (ein Zugriff speist beide).

## v1.9.106 — 2026-10-03 — Skalierung: Kalender wird gecacht + Automatik pro Postfach schaltbar

Die Kalender-Automatik (Abwesenheit aus „Abwesend"-Terminen aktivieren) las den
Kalender bei **jedem** Poll — alle zehn Minuten ein `calendarView`-Aufruf je
Postfach. Der Kalender ändert sich aber selten; bei vielen hundert bis tausenden
Postfächern war das die größte verbleibende Graph-Last des Polls.

Das gelesene „Abwesend"-Fenster wird jetzt je Postfach zwischengespeichert und erst
nach einem einstellbaren Intervall (neu: **Kalender neu lesen alle …**, Vorgabe
6 Stunden) neu abgefragt. Auch das Nicht-Vorhandensein eines Termins wird gemerkt,
damit es nicht erneut abgefragt wird; ein echter Lesefehler (Netz, Serverfehler)
schreibt den Cache hingegen nicht fort, sondern wird beim nächsten Poll erneut
versucht. Speichert ein Nutzer seine Abwesenheit im Self-Service, wird sein
Kalender sofort neu gelesen — ohne auf das Intervall zu warten.

Zusätzlich lässt sich die Kalender-Automatik jetzt **je Postfach** auf *an* oder
*aus* stellen (Tabelle *Postfächer*, Spalte *Abwesenheit*). Der globale Schalter
bleibt der Vorgabewert für alle Postfächer, die nichts Eigenes gesetzt haben —
bestehende Installationen verhalten sich unverändert.

## v1.9.105 — 2026-10-03 — Skalierung: Abwesenheits-Poll läuft nebenläufig + schreibt einmal

Der Abwesenheits-Poll arbeitete die Postfächer streng nacheinander ab und schrieb
seinen Zustand nach **jedem** Postfach erneut. Beides skaliert nicht auf viele
hundert bis tausende Postfächer (ein Durchlauf hätte das Zehn-Minuten-Fenster
gesprengt, und die Einstellungsdatei wäre pro Durchlauf hunderte Male neu
geschrieben worden).

Jetzt werden die Postfächer **begrenzt nebenläufig** verarbeitet (mehrere
gleichzeitig; die vorhandene Drossel-/App-Pool-Logik fängt gleichzeitige
Graph-Aufrufe ab), und der Zustand wird **einmal am Ende** gesichert. Zusammen mit
dem Profil-Cache (v1.9.104) trägt der Poll damit auch bei tausenden Postfächern.

## v1.9.104 — 2026-10-03 — Skalierung: Graph-Nutzerprofil wird zwischengespeichert

`get_user` liest das Nutzerprofil aus Microsoft Graph. Der Abwesenheits-Poll ruft
es je Postfach bei jedem Durchlauf auf — ungecacht war das je Postfach ein
Graph-Aufruf alle zehn Minuten und skaliert nicht auf viele hundert bis tausende
Postfächer. Das Profil (Name, Position, Telefon aus Entra) ändert sich selten und
wird jetzt prozessweit mit kurzer Lebensdauer zwischengespeichert — das halbiert die
Graph-Last des Polls.

Wichtig: Zwischengespeichert wird **nur** das Graph-Profil. Einstellungsabhängige
Werte (Postfach-Overrides, Gruppen- und eigene Variablen, Website) werden bei jedem
Aufruf frisch aufgelöst — Änderungen durch den Betreiber greifen also sofort, nichts
friert ein.

## v1.9.103 — 2026-10-03 — Self-Service: „ganztägig" + optionale Uhrzeiten

Der Abwesenheits-Zeitraum unter /self hat jetzt eine Checkbox **„ganztägig"**
(standardmäßig an). Ist sie an, gilt wie bisher der ganze Tag (00:00–23:59). Nimmt
man sie heraus, erscheinen **Uhrzeit-Auswahlen** für Beginn und Ende (30-Minuten-
Schritte) — so lässt sich stundengenau planen. Beim nächsten Öffnen wird der zuvor
gesetzte Zeitraum (inkl. Uhrzeiten) wieder angezeigt.

## v1.9.102 — 2026-10-03 — Self-Service: Abwesenheits-Zeitraum deckt ganze Tage ab

Ein im Self-Service gesetzter Zeitraum umfasst jetzt die **ganzen Tage**: lokal vom
Startdatum 00:00 bis zum Enddatum 23:59 (in der konfigurierten Anzeige-Zeitzone).
Bisher lagen Beginn und Ende auf 00:00 Uhr UTC — dadurch war der **letzte Tag nicht
abgedeckt** und das Fenster gegenüber der lokalen Zeit verschoben. Die Datumsauswahl
(nur Datum, keine Uhrzeit) wird für den Umrechnung eindeutig in UTC übersetzt.

## v1.9.101 — 2026-10-03 — Self-Service: Vorlagenwahl standardmäßig gesperrt, freischaltbar

Im Self-Service können Nutzer ihre OOF- und Signaturvorlage **standardmäßig nicht
mehr selbst wählen** — sie verwalten nur noch An/Aus und Zeitraum ihrer Abwesenheit;
es gilt die zugewiesene Vorlage. Die Vorschau zeigt sie dennoch vollständig.

Die Vorlagenwahl ist **freischaltbar**:
- **pro Gruppe** — über eine Auswahl interner Gruppen (Postfächer → Zentrale
  Abwesenheit → „Vorlagenwahl erlauben (Gruppen)"), oder
- **pro Postfach** — über das Feld `self_templates` im Postfach-Eintrag.

Die Sperre ist server-seitig durchgesetzt: Ohne Freischaltung werden Vorlagen-Felder
beim Speichern ignoriert, egal was gesendet wird — die zugewiesene Vorlage bleibt.

## v1.9.100 — 2026-10-03 — Self-Service: Rolle streng begrenzt + vollständige Vorschau

**Sicherheit:** Eine Self-Service-Sitzung (ein Postfach-Nutzer, der sich an /self
anmeldet) konnte über die reine Anmeldeprüfung auch die **Vorlagen** erreichen und
ändern — alles, was einem Bearbeiter offensteht. Behoben: Eine Self-Service-Sitzung
gilt jetzt ausschließlich für die Self-Service-Endpunkte (/self, /api/self/*); jede
Verwaltungs- oder Editor-Route antwortet mit 403. (Normale Verwalter/Bearbeiter sind
unverändert.)

**Vorschau:** Die Vorschau unter /self zeigt jetzt auch **Banner und Disclaimer**,
die das Postfach tatsächlich bekommt — nicht mehr nur Abwesenheit und Signatur.

## v1.9.99 — 2026-10-03 — SSO: Implicit-id_token-Flow beim Setup-Login automatisch einrichten

Der Microsoft-SSO-Login, der Add-in-Login und der Self-Service nutzen den
Implicit-id_token-Flow. Der braucht an der Login-App-Registrierung eine
**Web-Plattform mit der id-callback-Adresse** und **aktivierte ID-Token-Erteilung**
— sonst lehnt Entra mit `AADSTS700054 (response_type 'id_token' is not enabled)`
ab. Das war bisher ein **manueller** Azure-Schritt ohne Code-Gegenstück: Umgebungen,
auf denen er von Hand gemacht wurde, liefen; andere nicht.

Der Setup-Login (Schritt 4 „erneut anmelden") stellt das jetzt **automatisch** sicher
— er ergänzt an der Login-App die fehlende Web-Redirect-Adresse und schaltet die
ID-Token-Erteilung ein (nur Identität, kein Access-Token). Bestehende Installationen
ziehen das durch ein erneutes Setup-Anmelden nach; neue bekommen es von Anfang an.
Die id-callback-Adresse wird aus derselben Quelle gebildet wie die Anmelde-Rückadresse,
damit sie zeichengleich übereinstimmt.

## v1.9.98 — 2026-10-02 — Self-Service als Outlook-Add-in-Taskpane

Die Self-Service-Seite (/self) ist jetzt direkt aus Outlook erreichbar: ein neuer
Knopf **„Abwesenheit"** (Gruppe Self-Service) erscheint beim Lesen einer Mail im
Menüband und öffnet die Verwaltung als Taskpane. Die Anmeldung läuft wie beim
Signatur-Add-in über den Office-Dialog (die Taskpane selbst darf nicht zu Azure
navigieren); im normalen Browser bleibt es bei der gewohnten Anmeldung.

Damit ersetzt das Panel den verzerrten nativen Abwesenheitsdialog durch eine
korrekte Vorschau — direkt dort, wo die Nutzer arbeiten.

## v1.9.97 — 2026-10-02 — Self-Service: Abwesenheit + eigene Signatur selbst verwalten

Neue Seite **/self**: Postfach-Nutzer verwalten ihre Abwesenheitsnotiz (Vorlage,
An/Aus, Zeitraum) und ihre eigene Standard-Signaturvorlage selbst — mit einer
**korrekten Vorschau** (anders als der native Outlook-Abwesenheitsdialog, der die
Darstellung verzerrt). Die Abwesenheit wird sofort bei Exchange gesetzt.

Freigabe liegt beim Betreiber: Schalter **„Self-Service erlauben"** (unter
Postfächer → Zentrale Abwesenheit; Vorgabe aus). Ist er aus, ist /self nur
Anzeige/Vorschau. Ist er an, dürfen Nutzer wählen; ihre eigene Wahl setzt die
Richtlinien-Übernahme ihres Postfachs auf aus.

Sicherheit: /self meldet sich über die Anmeldung an; jede Aktion bezieht sich
ausschließlich auf das eigene Postfach (die Identität stammt aus der Sitzung, nie
aus einem Parameter). Ein gewöhnlicher Postfach-Nutzer erhält nur dann eine
Sitzung, wenn Self-Service freigeschaltet ist und sein Postfach verwaltet wird.
(Die Einbettung als Outlook-Add-in-Taskpane folgt separat.)

## v1.9.96 — 2026-10-02 — Abwesenheit: Variablen mit `oof.`-Präfix + englischer Zeitraum

Die Abwesenheits-Variablen gibt es jetzt unter einem eigenen Namensraum:
`{{ oof.name }}`, `{{ oof.zeitraum }}`, `{{ oof.abwesend_ab }}`,
`{{ oof.abwesend_bis }}` — plus neu `{{ oof.period }}`, die englische Fassung von
`oof.zeitraum` (*from … to …* statt *vom … bis …*). Der Editor zeigt sie bei
Abwesenheits-Vorlagen unter „Verfügbare Variablen" an und schlägt sie beim Tippen
von `oof.` vor.

Die bisherigen, unpräfixierten Platzhalter (`{{ zeitraum }}` usw.) funktionieren
unverändert weiter — bestehende Vorlagen brauchen nichts zu ändern.

## v1.9.95 — 2026-10-02 — Vorschau: Abwesenheit durchspielbar, Banner/Disclaimer nach Art gefiltert

Die Signatur-Vorschau bekommt ein Feld **Abwesenheit** (zwischen Postfach und
Signatur). Damit lässt sich die Abwesenheitsnotiz wie Signatur, Banner und
Disclaimer frei zusammenstellen und als „Was wäre wenn" durchspielen; die Notiz
erscheint über der Signatur, der Zeitraum darin ist ein Beispielwert.

Zudem behoben: Die Dropdowns **Banner** und **Disclaimer** listeten bisher die
Signaturvorlagen statt der Vorlagen ihrer eigenen Art. Jetzt zeigt jedes Feld nur
Vorlagen seiner Art (Banner → Banner, Disclaimer → Disclaimer, Abwesenheit →
Abwesenheit).

## v1.9.94 — 2026-10-02 — Richtlinien-folgende Postfächer speichern keine eigenen Vorlagenwerte mehr

Folgt ein Postfach den Vorlagen-Richtlinien (`use_policy` an), sind die
Vorlagen-Auswahlen in der Tabelle ausgegraut und zeigen den Richtlinien-Wert.
Bisher wurde dieser Wert beim Speichern trotzdem als postfach-eigenes Feld
abgelegt — eine eingefrorene Kopie der damaligen Richtlinie. Solange die
Übernahme aktiv ist, blieb das wirkungslos (die Richtlinie entscheidet); schaltet
man sie aber später ab, wurden die veralteten Kopien unbemerkt aktiv.

Jetzt werden postfach-eigene Vorlagenfelder (Signatur, Minimal, Banner,
Disclaimer, Abwesenheit, Add-in) nur noch gespeichert, wenn das Postfach den
Richtlinien NICHT folgt. Beim Start räumt ein einmaliger, idempotenter Lauf die
bereits eingefrorenen Werte aus richtlinien-folgenden Einträgen weg; Einträge mit
eigener Vorlagenwahl und Alt-Einträge ohne Richtlinien-Schalter bleiben unberührt.

## v1.9.93 — 2026-10-02 — Postfächer speichern: „nicht gespeichert"-Hinweis schließt beim lokalen Abschluss

Beim Speichern der Postfach-Tabelle wird die Verteilerliste bei Exchange
aktualisiert — das dauert 5–15 Minuten und läuft serverseitig im Hintergrund.
Bisher blieb währenddessen der Hinweis „← noch nicht gespeichert" offen und der
Knopf auf „wird gespeichert…", was so aussah, als hinge das Speichern.

Jetzt wird der Hinweis geschlossen, sobald der **lokale** Teil durch ist; die
Verteilerlisten-Aktualisierung läuft davon unabhängig im Hintergrund weiter
(unberührt davon, ob man weiterarbeitet oder die Seite verlässt). Eine
Statuszeile meldet den Abschluss nach. Änderungen, die man während der
Hintergrund-Aktualisierung macht, bleiben korrekt als „noch nicht gespeichert"
markiert.

## v1.9.92 — 2026-10-01 — Abwesenheit: Vorlage auch je Postfach wählbar

Die Abwesenheits-Vorlage (OOF) lässt sich jetzt — wie Signatur, Banner und
Disclaimer — auch **pro Postfach** zuweisen. Bisher griff sie nur über die
Vorlagen-Richtlinie bzw. Gruppen; ein Postfach mit abgeschalteter
Richtlinien-Übernahme (`use_policy=false`) blieb außen vor.

Neu: eine Spalte „Abwesenheit" in der Postfach-Tabelle (aktiv, wenn das Postfach
Signatur **oder** S/MIME nutzt und die Richtlinien-Übernahme aus ist). Folgt das
Postfach den Richtlinien, kommt die Vorlage weiterhin von dort; sonst aus dem
Postfach-eigenen Feld `oof_template`. Die Auto-Typzuordnung beim Start erkennt
das Feld ebenfalls.

## v1.9.91 — 2026-10-01 — Gruppen-Verwaltung: „noch nicht erprobt"-Hinweis entfernt

Auch über der Gruppen-Verwaltung entfällt der Hinweis „Noch nicht im Betrieb
erprobt" — die interne Gruppierung von Postfächern ist erprobt. Damit tragen die
Gruppen-Bereiche keinen Vorbehalt mehr; der Hinweis bei den S/MIME-Regeln bleibt.

## v1.9.90 — 2026-10-01 — Gruppen-Regeln: „noch nicht erprobt"-Hinweis entfernt

Der Hinweis „Noch nicht im Betrieb erprobt" über den gruppenbasierten
Vorlagen-Regeln entfällt — die Zuweisung einer Vorlage an die erste passende
Gruppe ist erprobt. Die übrigen Hinweise (Gruppen-Verwaltung, S/MIME-Regeln)
bleiben unverändert.

## v1.9.89 — 2026-10-01 — Abwesenheitsnotiz: Nachrichtentext als Absatz (Outlook-robust)

Der Nachrichtentext einer zentralen Abwesenheitsnotiz wird jetzt als echter
Absatz (`<p>`) ausgegeben statt in einer Baukasten-Tabelle.

Hintergrund: Outlooks Word-Rendering vergibt Tabellenzellen **ohne** Breitenangabe
intern `width:24pt` und bricht den Text dann auf ein Wort pro Zeile um — die
Notiz erschien beim Empfänger als schmale Spalte. Ein Absatz ist davon nicht
betroffen. Die Umwandlung greift konservativ: nur bei einer einzelnen, nicht
verschachtelten Tabelle; alles Komplexere bleibt unverändert, und
Inline-Auszeichnung (Links, Fettung) im Text bleibt erhalten. Eine optional
angehängte Signatur ist davon unberührt.

## v1.9.88 — 2026-10-01 — Abwesenheitsnotizen an externe Empfänger wurden nicht zugestellt

Automatische Abwesenheitsnotizen (OOF) von Postfächern, die über das Gateway
geroutet werden, erreichten externe Empfänger nicht.

Ursache: Die Routing-Transportregel erfasst den gesamten Ausgang eines
Gateway-Postfachs über `FromMemberOf` — also auch die von Exchange erzeugte
Abwesenheitsnotiz. Eine automatische Antwort trägt per Konvention einen **leeren
Absender** (`MAIL FROM:<>`, RFC 3834, damit Unzustellbarkeitsmeldungen nicht
zurückprallen). Das Gateway reichte sie korrekt unverändert durch, aber der
Smarthost verweigert einem leeren Absender das Weiterleiten an eine externe
Domain (`451 4.4.4 … unauthenticated …`) — die Antwort blieb in der
Warteschlange hängen und wurde nie zugestellt. Normale Post war nicht betroffen,
weil sie einen echten Absender trägt.

Behebung: Die Routing-Regeln nehmen Auto-Antworten jetzt aus
(`ExceptIfHeaderContainsMessageHeader 'Auto-Submitted'`). Exchange versendet sie
damit **nativ** direkt an den Empfänger — so, wie es ohne Gateway liefe.
Abwesenheitsnotizen werden ohnehin nie signiert, verlieren durch die Umgehung
also nichts; die Signatur ist (sofern aktiviert) bereits im OOF-Text enthalten.
Die Ausnahme ist nicht empfängerbezogen und erzeugt daher keine Bifurkation.

Die Regel-Anlage (`setup_exo_connector.ps1`, `setup_rule_split.ps1`) setzt die
Ausnahme bei Neuinstallationen mit; der Aktualisieren-Zweig stellt sie bei
Bestandsregeln wieder her. `tools/tenant_soll_check.py` meldet ihr Fehlen als
Warnung. Bestandsinstallationen: einmal das Setup/den Soll-Check laufen lassen
oder die vier Routing-Regeln um die Ausnahme ergänzen.

## v1.9.87 — 2026-10-01 — Zertifikats-Hinweise: TLS-Störer sichtbar, Partner-Zert-Rauschen weg

Zwei Änderungen an der Sichtbarkeit und Dosierung von Zertifikats-Hinweisen.

**TLS-Zertifikat als Dashboard-Störer.** Läuft das TLS-Transportzertifikat unter
die Erneuerungsschwelle (Vorgabe 14 Tage), erscheint jetzt ein gelber Hinweis auf
der Übersichtsseite — und ein roter, sobald es abgelaufen ist. Bis dahin hing die
rechtzeitige Erneuerung allein an einer Hinweis-Mail; fällt die aus (siehe v1.9.86),
lief das Zertifikat unbemerkt ab. Ein Störer auf dem Dashboard ist nicht still: Die
Restlaufzeit stand zwar schon als Dauerzeile im Zertifikate-Abschnitt, eine Zahl
ohne Dringlichkeit wird aber überlesen. Unterschreitet die Restlaufzeit die
Schwelle, hätte die Auto-Erneuerung längst greifen müssen — der Hinweis macht
sichtbar, dass sie es nicht getan hat.

**Keine Admin-Warnung mehr für Empfänger-Zertifikate.** Der tägliche Ablauf-Alarm
an den Betreiber umfasste bisher auch die Zertifikate von Kommunikationspartnern.
Die sind für den Betreiber nicht handhabbar — es ist das Zertifikat eines Fremden,
das sich beim nächsten signierten Eingang von selbst erneuert — und eine dringlich
wirkende Mail über den Ablauf eines Partner-Zertifikats, mit dem evtl. nie
verschlüsselt wurde, ist reines Rauschen. Gemeldet werden jetzt nur noch die eigenen
Signatur-Zertifikate, die der Betreiber tatsächlich erneuern kann. Die
Erneuerungs-Benachrichtigung an die Postfach-Nutzer selbst war davon nie betroffen.

## v1.9.86 — 2026-10-01 — TLS-Zertifikat lief bei leerer LE-Domain still ab

Ein Let's-Encrypt-Zertifikat, das certbot zwar verwaltet, für das aber keine
LE-Domain in den Einstellungen hinterlegt war, wurde **nicht automatisch erneuert
und löste auch keinen Ablauf-Alarm aus** — es lief unbemerkt ab. Folge: Ist der
Exchange-Connector auf TLS-Domänenprüfung gestellt, bricht danach die Zustellung
ans Gateway (`450 4.4.317 Cannot establish connection`) und ausgehende Post bleibt
hängen.

Ursache: Die tägliche Prüfung kehrte bei fehlender LE-Domain vorzeitig um („or not
domain"). Jetzt wird die Domain, wenn nicht gesetzt, aus dem Zertifikat (CN)
abgeleitet — Auto-Erneuerung und Ablauf-Alarm greifen damit auch ohne explizit
hinterlegte LE-Domain. (Eine Schutzfunktion, deren Ausfall unsichtbar war.)

## v1.9.85 — 2026-10-01 — Mail-Schleife behoben: durchgeleitete Fremd-Post wird markiert

Post von Absendern, die **nicht** in der Postfach-Konfiguration stehen, wird
unverändert weitergeleitet („forwarding as-is"). Dabei fehlte auf diesem einen
Rückweg die **Loop-Markierung** (`X-Sig-Applied`): Wird eine solche Nachricht von
einer Transportregel wieder zum Gateway geleitet, greift die Loop-Ausnahme der
Regel nur bei gesetztem Header — fehlt er, läuft die Nachricht endlos im Kreis, bis
Exchange sie mit „Hop count exceeded – possible mail loop" abweist und sie
dauerhaft im Wiederhol-Fallnetz hängt.

Dieser Rückweg setzt den Loop-Header jetzt wie alle anderen. Betroffen waren z. B.
eingehende Newsletter an ein nicht als Gateway-Postfach konfiguriertes Postfach.

## v1.9.84 — 2026-10-01 — Abwesenheit: Datumsangaben in lokaler Zeitzone

Die Datumsangaben im Abwesenheitstext (`{zeitraum}`, `{abwesend_ab}`,
`{abwesend_bis}`) werden jetzt in der konfigurierten Anzeige-Zeitzone
(`LOG_TIMEZONE`, Vorgabe Europe/Berlin) berechnet. Vorher liefen sie in UTC — ein
Kalendertermin, der lokal ganz am 01.10. liegt (00:00–21:30), erschien dadurch
nahe Mitternacht fälschlich als „vom 30.09. bis 01.10." (weil der Start 22:00 UTC
des Vortags ist). Jetzt steht korrekt „am 01.10.2026".

Betrifft sowohl aus dem Kalender übernommene als auch nativ geplante
Abwesenheiten; Windows-Zeitzonennamen werden toleriert.

## v1.9.83 — 2026-10-01 — Abwesenheit: Vorlagen-/Signaturänderungen greifen sofort

Fehler behoben: Eine Änderung an der Abwesenheits-Vorlage, an einer Variable
(z. B. Vertreter) oder an den neuen Signatur-/Banner-Schaltern wirkte sich **nicht**
auf bereits hinterlegte Abwesenheiten aus. Grund: Der Abgleich prüfte nur, ob der
Text in Exchange noch dem zuletzt gesetzten entspricht — nicht, ob der **neu
erzeugte** Text abweicht. Solange niemand die Abwesenheit von Hand änderte, blieb
der alte Text stehen.

Jetzt wird zusätzlich der zuletzt erzeugte Text gemerkt und verglichen: Ändert sich
die Vorlage/Signatur/Variable, wird die Abwesenheit beim nächsten Abgleich einmalig
neu gesetzt. Die „einmal je Empfänger"-Schutzlogik bleibt erhalten (kein wiederholtes
Setzen bei unverändertem Text).

## v1.9.82 — 2026-09-30 — Editor-Autocomplete, Signatur unter der Abwesenheit, einheitliche Platzhalter

Drei Verbesserungen rund um Variablen und Abwesenheit:

- **Autocomplete im Signatur-Editor:** Tippt man in einem Textfeld `custom.` oder
  `user.`, erscheint eine Vorschlagsliste der bekannten Variablen (Pfeiltasten +
  Enter/Tab, Klick). Das verhindert Tippfehler und Namens-Verwechslungen. Wirkt in
  allen Textbereichen des Editors, auch im Roh-HTML/-Text.
- **Signatur/Banner unter der Abwesenheit:** Neue Schalter (Vorgabe aus) hängen die
  dem Postfach zugewiesene Signatur — und optional das Banner — unter den
  Abwesenheitstext, wie bei normaler Mail. Statischer Schnappschuss; Bilder per CID
  erscheinen in nativen Abwesenheitsantworten in der Regel nicht (reine Text-/
  HTML-Signaturen sind unkritisch).
- **Einheitliche Platzhalter:** `{{ name }}`, `{{ zeitraum }}`, `{{ abwesend_ab }}`
  und `{{ abwesend_bis }}` sind jetzt auch als normale Template-Variablen verwendbar
  (nicht nur als Kurzform `{…}`). Die Kurzform bleibt als Alias erhalten.

## v1.9.81 — 2026-09-30 — Abwesenheit: Ein-Tages-Zeitraum als „am …"

Dauert eine Abwesenheit nur einen Tag, steht im Platzhalter `{zeitraum}` jetzt
„am 30.09.2026" statt des holprigen „vom 30.09.2026 bis 30.09.2026". Mehrtägige
Zeiträume bleiben „vom … bis …". Gilt sowohl für nativ geplante Abwesenheiten als
auch für die aus dem Kalender übernommenen.

## v1.9.80 — 2026-09-30 — Gruppen-Variablen: Namen auswählen statt tippen

Beim Zuweisen eines Variablenwerts zu einer Gruppe wird der Variablenname jetzt aus
den **definierten eigenen Variablen ausgewählt** (Dropdown), statt frei getippt zu
werden. Das verhindert Tippfehler und Namenskollisionen und stellt sicher, dass
jeder Gruppenwert eine echte, dem Vorlagen-Editor bekannte Variable trifft — dieselbe
Logik wie bei den Benutzer-Overrides.

Eigene Variablen werden weiterhin an einer Stelle definiert (*Signaturen → Eigene
Variablen*). Sind noch keine definiert, verweist der Gruppen-Dialog dorthin. Ein
bereits gesetzter Wert zu einer inzwischen entfernten Variable bleibt sichtbar
(als „nicht definiert" markiert), damit nichts unbemerkt verlorengeht.

## v1.9.79 — 2026-09-30 — Gruppen: Mitglieder und Variablen speichern sofort

Das Zuweisen von Mitgliedern und Variablen zu einer Gruppe wird jetzt **direkt beim
Bestätigen des Dialogs gespeichert** — kein separater „Speichern"-Schritt mehr für
diese Aktionen. Bisher merkte der Dialog die Änderung nur vor; wer den
anschließenden Speichern-Klick ausließ, verlor sie beim Neuladen. Mit dem
Sofort-Speichern entfällt diese Fehlerquelle ganz.

Schlägt das Speichern fehl (z. B. Netz), bleibt der Dialog offen, damit man es
erneut versuchen kann. Der „Speichern"-Knopf der Gruppen-Sektion bleibt für das
Anlegen, Umbenennen und Löschen von Gruppen zuständig.

## v1.9.78 — 2026-09-30 — Gruppen-Variablen: Speichern wird jetzt korrekt aktiv

Zwei Fehler bei den Gruppen-Variablen behoben:

- **Speichern blieb grau.** Änderungen an den Variablen (oder Mitgliedern) einer
  bereits bestehenden Gruppe aktivierten den Speichern-Knopf nicht — der Wert ließ
  sich im Modal übernehmen, aber nicht sichern, und war nach dem Neuladen wieder
  weg. Ursache: Die Speicher-Überwachung misst nur Formularfelder, die
  Gruppen-Zuordnung liegt aber in internen Strukturen. Jede Gruppenzeile trägt
  jetzt ein verstecktes Zustandsfeld, das Mitglieder und Variablen abbildet — eine
  Änderung wird damit als „noch nicht gespeichert" erkannt.
- **Automatische Großschreibung.** Die Eingabefelder für Variablennamen/-werte und
  den Gruppennamen erzwangen auf Mobilgeräten die Groß-/Kleinschreibung. Das ist
  abgeschaltet (`autocapitalize`/`autocorrect` aus) — Namen wie `vertreter_mail`
  bleiben, wie getippt.

## v1.9.77 — 2026-09-30 — Eigene Variablen ohne Entra-Feld anlegbar (manuelle Werte)

Eine eigene Variable lässt sich jetzt auch **ohne Zuordnung zu einem Entra-Feld**
anlegen. Ihr Wert kommt dann aus einem Benutzer-Override oder einer
Gruppen-Zuweisung — etwa eine Vertreter-Adresse je Team (`{{ '{{' }} custom.vertreter_mail {{ '}}' }}`).

Bisher verlangte die Anlage zwingend ein Entra-Feld; eine Zeile ohne Feld wurde
beim Speichern still verworfen. Dadurch ließen sich rein manuelle Variablen gar
nicht anlegen — sie erschienen weder im Benutzer-Override noch in der Editor-
Auswahl. Jetzt genügt der Name; das Feld darf auf „manuell" stehen. Die
Verzeichnis-Abfrage bleibt davon unberührt (leere Felder werden ignoriert).

## v1.9.76 — 2026-09-25 — Abwesenheit automatisch aus dem Kalender (opt-in)

Neue, standardmäßig ausgeschaltete Option: Trägt ein Postfachinhaber einen
Kalendertermin mit dem Status **„Abwesend"** ein, der mindestens so lange dauert
wie eingestellt (Vorgabe **8 Stunden**, wählbar 4/6/8/12/24 h), aktiviert das
Gateway die native Abwesenheit automatisch für **genau dieses Zeitfenster** — mit
dem einheitlichen Firmentext. „Urlaub im Kalender eintragen, den Rest macht der
Dienst."

- Schalter und Schwelle unter *Postfächer → Zentrale Abwesenheitsnotiz*.
- Wird eine so aktivierte Abwesenheit von Hand wieder ausgeschaltet, bleibt sie
  aus — die Automatik aktiviert dasselbe Fenster kein zweites Mal.
- Läuft der Termin ab, endet die Abwesenheit von selbst (Exchange stellt sie am
  hinterlegten Ende ab).
- Voraussetzung: die Berechtigung **`Calendars.Read`** (wird mit angelegt; braucht
  Admin-Consent). Ohne Consent bleibt die Option wirkungslos.

## v1.9.75 — 2026-09-25 — Gruppenbasierte Variablenwerte (z. B. Vertreter je Team)

Eigene Variablen lassen sich jetzt **je interner Gruppe** mit einem Wert belegen —
nicht mehr nur pro Postfach. Damit setzt man z. B. eine Vertretung einmal für ein
ganzes Team: unter *Postfächer → Interne Gruppen → Variablen* je Gruppe
`name → wert` hinterlegen (etwa `vertreter_mail`, `vertreter_tel`), in Vorlagen
per `{{ '{{' }} custom.vertreter_mail {{ '}}' }}` nutzbar — auch in
Abwesenheitsnotizen.

Rangfolge bei der Auflösung: **Verzeichnis-Feld < Gruppenwert < Postfach-Override**
(das Speziellere gewinnt). Ist ein Postfach in mehreren Gruppen, gewinnt je
Variable die erste passende Gruppe. Verwaiste Gruppenwerte (zu gelöschten Gruppen)
werden beim Speichern entfernt.

## v1.9.74 — 2026-09-25 — Abwesenheit: Platzhalter für Start- und Enddatum

Abwesenheits-Vorlagen (Art *Abwesenheit*) kennen jetzt neben `{name}` und
`{zeitraum}` (dem zusammengesetzten „vom … bis …") auch die Einzeldaten
`{abwesend_ab}` und `{abwesend_bis}` (jeweils TT.MM.JJJJ). Damit lässt sich der
Text frei formulieren, z. B. „Ich bin ab {abwesend_ab} abwesend und ab
{abwesend_bis} wieder erreichbar." Die Datumsangaben stehen bei einer geplanten
Abwesenheit zur Verfügung; ohne Zeitplan bleiben sie leer.

## v1.9.73 — 2026-09-25 — Abwesenheit: Firmentext für alle Postfächer vorbelegen

Die zentrale Abwesenheitsnotiz hinterlegt den einheitlichen Firmentext jetzt für
**alle aktivierten Postfächer — unabhängig davon, ob die Abwesenheit gerade an
oder aus ist**. Vorteil: Schaltet ein Postfachinhaber seine Abwesenheit in
Outlook/OWA ein, steht der fertige Text bereits da, und man sieht sofort, wie die
Antwort aussieht.

Status, Zeitraum und Empfängerkreis bleiben unangetastet — bei ausgeschalteter
Abwesenheit wird nichts versendet, nur der hinterlegte Text ist gesetzt. Bisher
wurde der Text nur bei aktiver Abwesenheit gesetzt. Weiterhin idempotent: geändert
wird nur, wenn der hinterlegte Text tatsächlich abweicht.

⚠️ Ein zuvor selbst verfasster, aber nicht aktivierter Abwesenheitstext eines
Postfachs wird dabei durch den Firmentext ersetzt — das ist der Zweck der
zentralen Vereinheitlichung.

## v1.9.72 — 2026-09-25 — Lizenz: nach Ablauf keine Erinnerungen mehr

Vor dem Ablauf einer Fair-Use-Lizenz wird weiterhin rechtzeitig erinnert
(30/14/7/1 Tage), damit verlängert oder neu gekauft werden kann. **Ist die Lizenz
abgelaufen, gibt es keine Erinnerung mehr.** Ein abgelaufener Zustand ist dauerhaft;
täglich per Mail darauf hinzuweisen, dass eine frühere Lizenz abgelaufen ist,
bringt niemandem etwas — ein Fair-Use-Produkt behelligt den Betreiber damit nicht,
unabhängig davon, ob die kostenlose Postfachgrenze überschritten wird.

Ursache der bisherigen Wiederholung: Der Merker „schon gemeldet" lag nur im
Arbeitsspeicher und wurde bei jedem Neustart des Dienstes geleert — ein häufig neu
startendes Gateway mahnte dadurch die längst abgelaufene Lizenz immer wieder an.
Die Ablauf-Meldung entfällt nun ganz; die Vorab-Erinnerungen bleiben.

## v1.9.71 — 2026-09-25 — Setup: angeforderte Berechtigungen vollständig und aus einer Quelle anzeigen

Schritt 5 des Assistenten (Entra App-Registrierung) zeigt die angeforderten
App-Rollen jetzt vollständig und **aus derselben Quelle, aus der auch der
Graph-Antrag gebaut wird**. Die bisher dort gepflegte feste Liste war von den
tatsächlich beantragten Rollen abgedriftet: Sie nannte drei Rollen, während das
Gateway sechs anfordert — es fehlten `Mail.Send`, `IMAP.AccessAsApp` und (neu)
`MailboxSettings.ReadWrite`. Wer eine Rolle ergänzt, trägt sie künftig an einer
Stelle ein; Antrag und Anzeige bleiben zwangsläufig deckungsgleich.

## v1.9.70 — 2026-09-25 — Setup: Berechtigungen bestehender Installationen auf den Soll-Stand bringen

Ein erneuter Setup-Login (Anmeldung als Administrator) bringt die
App-Registrierung einer **bestehenden** Installation jetzt vollständig auf den
aktuellen Berechtigungs-Soll: Die angeforderten API-Berechtigungen werden auf die
vollständige Liste gepatcht, und alle App-Rollen werden — wie bei der
Erstanlage — idempotent zugewiesen. Bisher wurde die Berechtigungsliste einer
schon vorhandenen App nicht aktualisiert; eine nach der Erstinstallation
hinzugekommene Rolle (etwa `MailboxSettings.ReadWrite` für die zentrale
Abwesenheitsnotiz) fehlte dann in der Portal-Ansicht.

So wird eine neue Berechtigung nachgezogen: als Administrator erneut über den
Setup-Login anmelden — der Rest läuft automatisch. Alternativ im Azure-Portal
unter *App-Registrierungen → [Gateway-App] → API-Berechtigungen* ergänzen und die
Administrator-Zustimmung erteilen.

## v1.9.69 — 2026-09-25 — Abwesenheitsnotiz: laufende Zahl in Tagesbericht und Übersicht

Ist die zentrale Abwesenheitsnotiz an, zeigen Tagesbericht und Übersicht jetzt
eine **laufende Zahl mit Bezugsgröße**: „X von N Postfächern aktiv normalisiert".
Fehlt der Admin-Consent für `MailboxSettings.ReadWrite`, erscheint dort zusätzlich
eine **Warnung** — sonst bliebe der Ausfall unsichtbar: Die Notiz würde nicht
vereinheitlicht, und ohne diese Zeile fiele es niemandem auf. Die Null ist hier
die Meldung und wird deshalb immer angezeigt, solange die Funktion an ist.

## v1.9.68 — 2026-09-25 — Zentrale Abwesenheitsnotiz (einheitlicher Out-of-Office-Text)

Neue Funktion (Vorgabe **aus**): Solange ein Postfachinhaber seine Abwesenheit
wie gewohnt in Outlook/OWA einschaltet, überschreibt das Gateway den Text ihrer
Auto-Antwort mit einem **einheitlichen Firmentext** — Status, Zeitraum und
Empfängerkreis der nativen Abwesenheit bleiben unangetastet. So sieht die
Out-of-Office-Antwort aller Postfächer gleich aus, ohne dass jemand ein eigenes
Bedienfeld braucht: geschaltet wird nativ, vereinheitlicht wird zentral.

**So wird sie eingerichtet:** eine Vorlage der neuen Art **Abwesenheit** anlegen
(Baukasten wie bei Signaturen; Platzhalter `{name}` und `{zeitraum}` werden
eingesetzt) und unter *Postfächer → Vorlagen-Richtlinien* der Zeile *Abwesenheit*
zuweisen — global, je Gruppe oder beides. Dann *Zentrale Abwesenheitsnotiz
aktivieren* anhaken.

**Wie es arbeitet:** Ein periodischer Abgleich liest je aktiviertem Postfach die
Abwesenheits-Einstellung. Ist sie an, wird der intern/extern-Text auf die
zugewiesene Vorlage normalisiert — aber **nur, wenn er wirklich abweicht**.
Exchange versendet eine Abwesenheit „einmal je Absender"; würde bei jedem Abgleich
neu geschrieben, käme beim Empfänger wiederholt eine Auto-Antwort an. Verglichen
wird deshalb gegen die zuletzt gesetzte, von Exchange zurückgegebene Fassung.

**Voraussetzung:** die Anwendungsberechtigung **`MailboxSettings.ReadWrite`**.
Neue Installationen legen sie mit an; bestehende brauchen einen erneuten
**Admin-Consent** (Setup → Berechtigungen). Ohne Consent bleibt die Funktion
wirkungslos und meldet das im Protokoll — nichts anderes ändert sich.

**Nebenbei behoben:** Das Umbenennen einer Vorlage zog bisher nur Signatur- und
Add-in-Verweise nach; Zuweisungen als **Banner** oder **Disclaimer** (per Postfach
oder Richtlinie) fielen still durch und zeigten danach ins Leere. Umbenennen folgt
jetzt allen Zuweisungs-Slots (Signatur, Antwort-Signatur, Banner, Disclaimer,
Abwesenheit, Add-in).

## v1.9.67 — 2026-09-25 — Nachzug zu v1.9.66: Vorlagen-Verwaltungstests auf Pflicht-Art

Die Bestandstests für das Anlegen von Vorlagen riefen `/create` noch ohne Art
auf und liefen mit der neuen Pflicht-Art (v1.9.66) auf 400. Sie geben die Art
jetzt mit; ergänzt um Fälle „ohne Art wird abgewiesen". Keine Verhaltensänderung
am Produkt.

## v1.9.66 — 2026-09-25 — Vorlagen-Typen (Signatur/Banner/Disclaimer) konsequent im UI

Jede Vorlage hat jetzt **genau eine Art**: Signatur, Banner oder Disclaimer
(Nachrichten an Postfachinhaber bleiben eine eigene Art). Beim Anlegen im Editor
wählst du die Art — sie ist Pflicht — und kannst sie später über das Feld „Art"
ändern. Die Auswahl zeigt die Vorlagen nach Art gruppiert.

**Warum:** Bisher war jede Vorlage technisch eine „Signatur", und dieselbe Liste
füllte jedes Zuweisungs-Dropdown. Eine als Banner gemeinte Vorlage ließ sich so
ebenso als Standardsignatur zuweisen wie umgekehrt — ein Klick genügte. Die
Banner-Auswahl der Kampagnen und die Zuweisungslisten der Postfächer zogen
allesamt aus der Signaturliste.

**Jetzt** zeigt jedes Zuweisungs-Dropdown nur die passende Art: die
Signatur-/Minimalsignatur-/Add-in-Felder Signaturen, die Banner-Felder Banner,
die Disclaimer-Felder Disclaimer; bei den Gruppen-Richtlinien richtet sich die
Vorlagenliste nach „Betrifft".

**Bestand:** Beim Start werden vorhandene Vorlagen, die **eindeutig** nur als
Banner bzw. Disclaimer zugewiesen sind, automatisch der jeweiligen Art
zugeordnet (konservativ: mehrdeutige — auch als Signatur genutzte — bleiben
Signatur, und nur vorhandene Baukasten-Daten werden ergänzt). Zusätzlich zeigt
jedes Dropdown die **aktuell zugewiesene** Vorlage weiterhin an, selbst wenn ihre
Art abweicht — so verschwindet keine bestehende Zuweisung und Speichern
überschreibt sie nicht versehentlich. Wer eine noch als Signatur geführte Vorlage
als Banner nutzen will, stellt ihre Art einmalig im Editor um.

## v1.9.65 — 2026-09-24 — Domänen-Routing: Per-Empfänger-Entscheidung (Cloud-Postfächer bleiben in der Cloud)

Neue Option **Per-Empfänger-Routing** (SMTP-Relay → Domänen-Routing, Vorgabe
aus). Ist eine Empfängerdomäne auf ein Nicht-EXO-Ziel geroutet (z. B. ein lokaler
Exchange im Hybrid-Betrieb), ging dorthin bisher die **ganze Domäne** — auch
Cloud-Postfächer, die dort nur einen unnötigen Umweg nehmen und im ungünstigen
Fall (Ziel vorübergehend nicht erreichbar) hängen bleiben. Mit der Option gehen
nur die Postfächer aufs Ziel, die **wirklich dort liegen** — im Cloud-Tenant als
`MailUser` sichtbar; alle übrigen Empfänger derselben Domäne stellt Exchange
Online direkt zu.

Die maßgebliche Onprem-Liste wird per `Get-MailUser` aus Exchange Online
ermittelt (externe B2B-Gäste und Teams-Objekte ausgefiltert), **persistent**
gehalten und ersetzt nur durch einen **erfolgreichen** Abgleich — ein
fehlgeschlagener Abruf lässt die bestehende Liste unangetastet, damit nicht
plötzlich alles umgeleitet wird. Abgleich: beim Einschalten der Option, per Knopf
„Onprem-Postfächer abgleichen" und täglich automatisch. Anzahl und Zeitpunkt des
letzten Abgleichs werden angezeigt.

Rückwärtskompatibel: Ist die Option aus, gilt wie bisher die domänenweite Route.
Wirkt — wie das Domänen-Routing insgesamt — nur im Rückweg-Modus „SMTP Port 25".

## v1.9.64 — 2026-09-24 — Reinject: CRLF erzwingen — leerer Body im SMTP-Modus behoben

Im Modus `REINJECT_MODE=smtp` (und auf dem 587-Einlieferungsweg) wurde signierte
Post mit **leerem Body** zugestellt. Ursache: Die reinjizierte MIME wurde ohne
`policy=SMTP` serialisiert und trug dadurch **bare LF** (`\n`) statt CRLF.
`smtplib.sendmail` reicht Bytes unverändert weiter (nur Punkt-Stuffing, keine
Zeilenenden-Normalisierung); Exchange erkennt Multipart-Grenzen mit bare LF
nicht und stellt eine leere `text/plain` zu.

Jetzt laufen alle Reinject-/SMTP-Serialisierungen über einen Helfer, der
**immer** `policy=SMTP` (CRLF) verwendet — an acht Stellen im Signatur- und
S/MIME-Weg sowie beim 587-Absenderumschreiben. CRLF ist zugleich die
S/MIME-Kanonform, die die Signatur erwartet; bare LF hätte sie gebrochen.

Der Graph-Weg war nicht betroffen (er normalisiert vor dem Base64 ohnehin auf
CRLF), weshalb Installationen im Graph-Modus nichts bemerkten. Betroffen waren
Aufbauten mit SMTP-Reinject. Nichts zu tun außer aktualisieren.

## v1.9.63 — 2026-09-24 — SMTP-Listener: Zertifikatswahl per SNI (mehrere Namen auf einem Port)

Der SMTP-Listener (Port 25 und der Submission-Port 587) wählt sein
TLS-Zertifikat jetzt nach dem im Handshake angefragten Hostnamen (SNI). Damit
kann **ein** Gateway auf demselben Port mehrere TLS-Namen bedienen — etwa einen
ausgehenden Connector, der den einen Hostnamen per `DomainValidation` prüft, und
einen zweiten (z. B. eingehende Koexistenz-Post), der einen anderen erwartet.

Vorher präsentierte der Listener nur **ein** Zertifikat. Erwartete ein Connector
per `DomainValidation` einen anderen Namen, scheiterte die TLS-Aushandlung
(`450 4.4.317 … SubjectMismatch`) und die Post blieb in der Warteschlange hängen.

Rein additiv: Liegt kein SNI vor oder passt der Name zu keinem hinterlegten
Zertifikat, wird wie bisher das Default-Zertifikat präsentiert (das separate
Listener-Zertifikat, falls hinterlegt, sonst das gemeinsame). Neu ist nur, dass
ein zweiter, ebenfalls vorliegender Name gezielt bedient wird. Kein Eingriff
nötig, außer man betreibt eine solche Mehr-Namen-Konstellation.

## v1.9.62 — 2026-09-23 — „Kampagnen" ist ein Unterreiter von „Signaturen"

„Kampagnen" war ein eigener Hauptmenüpunkt und steht jetzt als Reiter neben
„Vorlagen" und „Vorschau" unter „Signaturen". Eine Kampagne ist ein
zeitgesteuertes Banner auf derselben Signatur-Ebene; dort eingeordnet hält sie
das Hauptmenü kürzer und die verwandten Funktionen beieinander. Der Reiter
erscheint nur für Rollen, die Kampagnen verwalten dürfen (Verwaltung,
Kampagnen-Manager) — für reine Signatur-Bearbeiter bleibt er ausgeblendet, weil
die Kampagnen-Seite ihnen ohnehin verwehrt ist. Die Reiterleiste der Signaturen
liegt jetzt in einer gemeinsamen Vorlage, statt auf jeder der drei Seiten
wiederholt zu werden.

## v1.9.61 — 2026-09-22 — LE-Erneuerungs-Mail: Deep-Link zum Neustart-Bereich

Die Mail „Let's Encrypt Zertifikat erneuert" enthält jetzt einen Knopf, der direkt
zum Neustart-Bereich unter *Einstellungen → Erweitert* führt (`/advanced#neustart`).
Bewusst nur eine **Navigation** zum Neustart-Knopf, kein direkter Auslöser: Ein
Link, der beim Aufruf (GET) eine Aktion ausführte, würde von Mail-Sicherheits-
scannern („Safe Links") vorab besucht und damit einen Neustart ungewollt
auslösen. Den Neustart bestätigt man weiterhin selbst mit einem Klick.

## v1.9.60 — 2026-09-21 — Let's-Encrypt-Erneuerung: certbot-Zufallsverzögerung unterdrückt (lief sonst ins Timeout)

Nachtrag zu v1.9.56: Die automatische Erneuerung fand die Renewal-Konfiguration
seither korrekt, brach aber in der Praxis mit Timeout ab, ohne zu erneuern.
Ursache: `certbot renew` legt im nicht-interaktiven Modus eine **Zufalls-
verzögerung von bis zu ~8 Minuten vor** die Erneuerung (Lastverteilung für breit
gestreute Cron-Jobs). Diese Verzögerung überstieg das Subprozess-Timeout, bevor
certbot die Challenge überhaupt begann (im Betrieb gemessen: „random delay of
172s" bei 180 s Timeout → Abbruch, Zertifikat nie erneuert).

Da das Gateway die Erneuerung ohnehin selbst plant (einmal täglich), ist die
Streuung überflüssig: `--no-random-sleep-on-renew` schaltet sie ab, das Timeout
wurde zusätzlich auf 300 s angehoben. Damit läuft die Erneuerung prompt durch.
Die HTTP-01-Validierung selbst war die ganze Zeit in Ordnung (per
`certbot renew --dry-run` bestätigt).

## v1.9.59 — 2026-09-21 — Auth-Zertifikat: manuelles Erzeugen ersetzt kein laufendes mehr

Das manuelle „Auth-Zertifikat generieren" ersetzt jetzt **kein bereits
hinterlegtes** Zertifikat mehr. Dieser Weg lädt das neue Zertifikat nicht in
Entra hoch; hätte er das laufende ersetzt, wäre `Connect-ExchangeOnline` mit
`AADSTS700027` (Zertifikat-Drift) ausgefallen, bis der Schlüssel von Hand in Entra
eingetragen ist. Er dient nur noch der Reparatur, wenn gar kein Zertifikat
vorliegt (so zeigt ihn die Oberfläche ohnehin schon).

Zum **Erneuern** eines vorhandenen Zertifikats führt der vorhandene Weg *Erneut
anmelden* (Einrichtung, Schritt 5): Er generiert das neue Zertifikat, lädt es
automatisch in Entra hoch und tauscht es erst danach — ohne Ausfallfenster.
Bewusst wurde dafür der bestehende Anmelde-Weg genutzt, kein zweiter aufgebaut.

## v1.9.58 — 2026-09-21 — Ablaufkontrolle fürs separate SMTP-Zert; auth.pfx wird 600 geschrieben

Zwei weitere Audit-Funde behoben:

- **Ein separates SMTP-Listener-Zertifikat lief unbemerkt ab.** Der Listener
  bevorzugt ein hinterlegtes eigenes Zertifikat (Einstellungen → Erweitert), das
  aber keine automatische Erneuerung hat; die tägliche Ablaufkontrolle prüfte nur
  das gemeinsame Zertifikat. Läuft das separate Zertifikat nun auf den
  Schwellwert zu, wird — wie beim gemeinsamen — eine Ablaufwarnung verschickt.

- **auth.pfx wurde mit 644 statt 600 geschrieben.** Das Authentifizierungs-
  zertifikat für Exchange Online enthält den privaten Schlüssel im Klartext
  (passwortlos) und steht namentlich in der 600-Tabelle. Beide Schreibwege (Erst-
  einrichtung und „Zertifikat neu erzeugen") teilen sich jetzt eine Stelle, die
  über `secure_io` mit 600 schreibt. Bestehende Dateien wurden schon beim Start
  gehärtet (`harden_tree`); jetzt stimmt das Recht bereits ab dem Schreiben, ohne
  Fenster bis zum nächsten Neustart. Es ist nichts zu tun.

## v1.9.57 — 2026-09-21 — S/MIME: Erneuerung per Upload wird aktiv; Konfig-Export erfasst Zertifikate

Zwei Fehler im S/MIME-Zertifikats-Lebenszyklus behoben (dieselbe Klasse wie die
LE-Auto-Erneuerung: ein Artefakt wird geschrieben, aber die alte Fassung weiter
benutzt):

- **Erneuerung per Zertifikats-Upload aktivierte das neue Zertifikat nicht.** Ein
  über die Selbstbedienung oder den Admin-Upload eingespieltes (erneuertes)
  Zertifikat landete in einem neuen Slot, aber der „aktive"-Zeiger blieb auf dem
  alten stehen — das Gateway signierte weiter mit dem ablaufenden Zertifikat, und
  die Ablaufwarnung ließ sich nicht schließen. Ein hochgeladenes Zertifikat wird
  jetzt immer das aktive, wie bei den automatischen (ACME-)Erneuerungen.

- **Der Konfigurations-Export übersah alle S/MIME-Signaturzertifikate.** Er las
  noch das alte flache Dateilayout (`cert.pem` je Nutzer); die Ablage ist seit dem
  Mehrfach-Zertifikat-Umbau slot-basiert. Auf jeder betroffenen Installation
  exportierte er dadurch **null** Signaturzertifikate — ohne Fehler. Export und
  Import arbeiten jetzt slot-basiert (Import setzt das Zertifikat auch aktiv);
  Export→Import verliert keine privaten Schlüssel mehr.

## v1.9.56 — 2026-09-20 — Let's-Encrypt-Auto-Erneuerung repariert (eine Quelle für Ausstellen und Erneuern)

Das automatische Erneuern des TLS-Zertifikats (certbot/HTTP-01) griff nicht: Es
meldete „läuft bald ab, bitte manuell erneuern", obwohl Auto-Renew eingeschaltet
war. Ursache waren zwei auseinandergelaufene Code-Wege:

- Die **Ausstellung** gab certbot ausdrücklich `--config-dir/--work-dir/--logs-dir`
  unter `DATA_DIR` (vom Container-Benutzer schreibbar). Die **Erneuerung** ließ
  diese Flags weg und traf damit die Default-Verzeichnisse (`/etc/letsencrypt`,
  `/var/log/letsencrypt`, root-eigen) — dort lag die Renewal-Konfiguration nicht,
  also fand `certbot renew` nichts und brach ab.
- Selbst bei erfolgreicher Erneuerung fehlte die **Übernahme**: certbot legt das
  neue Zertifikat in seinem Live-Verzeichnis ab, der Listener liest aber die Kopie
  unter `SMTP_TLS_CERT`. Der Erneuerungs-Pfad kopierte sie nie zurück.

Beide Wege teilen sich jetzt eine Quelle (`le_certbot`): dieselben Verzeichnisse
und dieselbe Übernahme ans Listener-Zertifikat. Nach einer tatsächlichen
Erneuerung startet der Dienst neu, damit das neue Zertifikat geladen wird (es wird
beim Start gelesen). Kein root nötig — alles unter `DATA_DIR`.

Nach dem Update erneuern sich per HTTP-01 ausgestellte Zertifikate wieder von
selbst. Der manuelle DNS-01-Weg (für Betreiber ohne offenen Port 80) hat weiterhin
keine automatische Erneuerung — dort bleibt der Hinweis in der Oberfläche richtig.

## v1.9.55 — 2026-09-18 — Kampagnen: eigene Rolle „Kampagnen-Manager"

Neue Benutzerrolle **Kampagnen-Manager**: Sie darf Banner-Kampagnen verwalten und
— um die Banner selbst zu bauen — Vorlagen bearbeiten. Alles Übrige bleibt der
Verwaltung vorbehalten (Postfächer, Zuweisungen, Zertifikate, Benutzer,
Protokolle sind verwehrt). So kann eine Marketing-Abteilung Kampagnen eigenständig
fahren, ohne Vollzugriff. Ein Signatur-Editor kann Kampagnen ausdrücklich **nicht**
verwalten.

Die Rolle wird in der Benutzerverwaltung (Einstellungen) zugewiesen; ein
Kampagnen-Manager landet nach der Anmeldung direkt auf der Kampagnen-Seite. Die
Grenze ist doppelt geprüft — als Aufzählung der erlaubten Routen und über echte
Aufrufe mit einer Kampagnen-Sitzung.

## v1.9.54 — 2026-09-18 — Banner-Kampagnen: Banner mit Zeitfenster und Zielgruppe

Neue Seite *Kampagnen*: Eine Kampagne zeigt ein Banner für einen Zeitraum
(Start/Ende, jeweils optional — leer bedeutet „läuft schon" bzw. „läuft weiter"),
wahlweise nur einer Zielgruppe (den internen Gruppen aus den Richtlinien). Ist
zum Sendezeitpunkt eine passende Kampagne aktiv, gewinnt ihr Banner über das
sonst zugewiesene; ohne aktive Kampagne bleibt alles unverändert.

Das greift ausschließlich im Banner-Teil der Signatur — **kein** Eingriff in den
Mailfluss, kein Loop-/Header-Thema, nur eine Datumsprüfung im vorhandenen
Signaturweg. Die Zeiten werden in der Oberfläche in Ortszeit eingegeben und in
UTC gespeichert.

In dieser Stufe verwaltet die Verwaltung die Kampagnen. Die Delegation an eine
eigene Rolle folgt separat.

## v1.9.53 — 2026-09-18 — SMTP-Relay: kein Preview mehr

Das SMTP-Relay für eigene Geräte ist keine Vorschau mehr — das PREVIEW-Abzeichen
im Einrichtungsassistenten entfällt. Der Hinweis dort ist auf das Wesentliche
gekürzt: Nach dem Speichern erscheint der Reiter *SMTP-Relay*, dort werden Geräte
eingetragen oder über den Lernmodus aufgenommen.

## v1.9.52 — 2026-09-18 — Domänen-Routing & Hybrid-Koexistenz: Anzeige über Schalter in „Erweitert"

Die Karten *Domänen-Routing* und *Hybrid-Koexistenz* auf der SMTP-Relay-Seite sind
jetzt standardmäßig ausgeblendet und werden über zwei Schalter in
*Einstellungen → Erweitert* eingeblendet: „Domänen-Routing aktivieren" zeigt die
Routing-Karte, der davon abhängige Schalter „Hybrid-Koexistenz aktivieren" die
Koexistenz-Karte. So bleibt die Relay-Seite für alle übersichtlich, die diese
Funktionen nicht nutzen.

Reine Anzeige-Schalter: Das Routing wirkt ohnehin nur mit konfigurierten Zielen,
und die Koexistenz hängt am Routing — wird Routing abgeschaltet, geht die
Koexistenz-Anzeige mit.

## v1.9.51 — 2026-09-18 — Hybrid-Koexistenz: durchfließende Post sichtbar, Skripte einklappbar

Die Karte *Hybrid-Koexistenz* zeigt jetzt die an on-prem-Ziele geroutete Post der
letzten 30 Tage: je Ziel Anzahl, Volumen, Fehlversuche und Zeitpunkt der letzten
Zustellung, dazu eine Gesamtsumme. So ist im Betrieb ohne Log-Suche sichtbar, ob
und wie viel Hybrid-Post durch das Gateway läuft.

Das Gateway reicht diese Post **byte-genau** durch — Betreff und Inhalt werden
nicht gelesen. Erfasst werden deshalb nur Anzahl, Volumen, Ziel und Zeitpunkt
(als Tagesaggregat, 400 Tage Aufbewahrung wie die übrige Relay-Statistik), keine
Absender oder Empfänger.

Die erzeugten PowerShell-Blöcke (Aufbau, Abriss) sind jetzt **einklappbar** und
standardmäßig zugeklappt, damit die Karte übersichtlich bleibt.

## v1.9.50 — 2026-09-18 — Domänen-Routing: Hinweis zum Ermitteln der Hybrid-Domänen

Unter *Domäne → Ziel* steht jetzt, wie sich die für den Hybrid-Betrieb relevanten
Domänen on-prem auflisten lassen: `(Get-HybridConfiguration).Domains` in der
Exchange Management Shell. So muss man nicht raten, welche Empfängerdomänen an den
on-prem-Exchange geroutet werden sollen.

## v1.9.49 — 2026-09-18 — Hybrid-Koexistenz: on-prem-Empfangsconnector als Skript (Auf- und Abbau)

Neue Karte auf der Relay-Seite *Hybrid-Koexistenz*: Sie erzeugt das PowerShell
zum Einrichten **und** Entfernen des on-prem-Empfangsconnectors, der die vom
Gateway zugestellte Post als intern (`AuthAs: Internal`) annimmt. Eingabe:
Gateway-Name (bestimmt den Connector-Namen `Inbound from <Gateway>
(Coexistence)`), die **Quell-IP**, unter der der on-prem-Exchange das Gateway
sieht, und optional die Zielserver. Die Parameter werden gemerkt, sodass sich
derselbe Weg jederzeit abreißen und wieder aufbauen lässt.

Das Gateway führt on-prem **nichts** aus — der on-prem-Exchange ist ein fremdes
System hinter eigener Verwaltung. Es liefert nur das Skript zum Kopieren; der
Vorgang bleibt so nachvollziehbar und umkehrbar.

Der erzeugte Connector nutzt `AuthMechanism=Tls,ExternalAuthoritative`,
`PermissionGroups=ExchangeServers` und die Quell-IP in `RemoteIPRanges`. Zwei
Bedingungen stehen im Skript und in der Oberfläche als Warnung:

- `ExternalAuthoritative` vertraut **jedem** Host hinter der angegebenen
  Quell-IP. Das ist nur vertretbar, wenn der davor liegende Load-Balancer
  eingehende Post **ausschließlich** vom Gateway erhält (eine einzige Route).
- `Tls` muss in `AuthMechanism` bleiben, sonst bietet der Connector kein STARTTLS
  an und die Zustellung bricht ab.

## v1.9.48 — 2026-09-18 — Domänen-Routing: on-prem-Hop nutzt wieder das gemeinsame Zert (stabile Basis)

Der on-prem-Hop präsentiert als Client-Zertifikat wieder das gemeinsame Zert
statt des separaten SMTP-Zerts (Rücknahme von v1.9.47). Für den validierten
Hybrid-Weg ist das Client-Zertifikat ohne Belang: Das on-prem-Vertrauen läuft
**IP-basiert** über einen Empfangsconnector mit
`AuthMechanism=Tls,ExternalAuthoritative` und der Gateway- bzw. Load-Balancer-
Quell-IP in `RemoteIPRanges` — nicht über den Zertifikatsnamen. STARTTLS selbst
braucht nur irgendein gültiges Zert.

Damit ist die stabile Codebasis auf das Minimum für diesen Weg zurückgeführt.
Der cert-genaue Weg (`TlsDomainCapabilities`/Direct Trust) bleibt möglich, ist
aber zurückgestellt: er scheitert am proprietären XOORG-Protokoll bzw. verlangt
unsupported AD-Eingriffe. Das separate SMTP-Zertifikat (Einstellungen →
Erweitert) bleibt unverändert erhalten — es wird für den **Listener** gebraucht,
damit Exchange Online die Verbindung zum Gateway per Zertifikatsname annimmt.

## v1.9.47 — 2026-09-18 — Domänen-Routing: on-prem-Hop nutzt das separate SMTP-Zert als Client-Zert

Beim Weiterleiten an ein eigenes Ziel (Domänen-Routing) präsentiert der Gateway
jetzt das **separate SMTP-Zertifikat** (falls gesetzt, Einstellungen → Erweitert)
auch als **Client-Zertifikat** gegenüber dem Zielserver — statt des gemeinsamen
Web-UI-Zerts. So tritt der Gateway zum Ziel mit derselben Identität auf wie am
Listener; ein empfangender Server kann ihn darüber gezielt als vertrauenswürdig
einstufen (z. B. per `TlsDomainCapabilities` auf den Zertifikatsnamen). Ist kein
separates Zert hinterlegt, bleibt es beim gemeinsamen.

Der Smarthost-Rückweg zu Exchange Online (`_send_smtp`) ist bewusst **nicht**
betroffen — dort erwartet der EXO-Inbound-Connector weiterhin den Gateway-Namen
(`TlsSenderCertificateName`).

## v1.9.46 — 2026-09-17 — SMTP-Zertifikat: Kette wird beim Upload automatisch vervollständigt

Beim Hochladen eines separaten SMTP-Zertifikats (Einstellungen → Erweitert) wird
die Zertifikatskette jetzt automatisch vervollständigt: fehlende
Zwischenzertifikate werden über die **AIA-URL** (Authority Information Access,
„CA Issuers") des Zertifikats nachgeladen, dem Aussteller aufwärts folgend bis
zum Root. Der Root selbst wird nicht mitgesendet — den hat die Gegenstelle im
Trust-Store.

Hintergrund: Strenge Gegenstellen — etwa **Exchange Online** beim ausgehenden
SMTP — bauen die Kette **nicht** selbst über AIA, sondern erwarten, dass der
Server die vollständige Kette (Leaf + Zwischenzertifikate) im TLS-Handshake
präsentiert. Eine PFX, die nur das Leaf enthält, führte sonst zu abgelehnten
Verbindungen („full certificate chain to a trusted root not found in TLS
handshake"). Das entfällt jetzt — auch nach einer Zertifikatserneuerung, bei der
oft nur das Leaf neu kommt.

AIA-/Netzfehler beim Nachladen sind nicht fatal: dann bleibt die Kette so, wie
sie hochgeladen wurde (mit Protokollwarnung).

## v1.9.45 — 2026-09-17 — Separates SMTP-Zertifikat per PFX-Upload (Einstellungen → Erweitert)

Standardmäßig teilen sich SMTP-Listener und Web-UI ein Zertifikat (Let's Encrypt
auf den Gateway-Namen). Hinter einem SNI-Reverse-Proxy muss der Listener aber
mitunter einen **anderen** Namen präsentieren als die Web-UI — etwa wenn ein
Exchange-Connector per TLS einen Hostnamen validiert, der nicht der Gateway-Name
ist. Unter **Einstellungen → Erweitert** lässt sich dafür jetzt eine
**PFX-/PKCS#12-Datei** (Zertifikat und Schlüssel in einem, Passwort optional) nur
für den SMTP-Listener hochladen; die Web-UI bleibt unverändert auf dem
gemeinsamen Zert.

Die PFX wird beim Hochladen entpackt und geprüft (lesbar, Passwort stimmt,
enthält Schlüssel + passendes Zertifikat), bevor sie gespeichert wird — ein
kaputtes Paket liesse den Listener sonst beim Neustart ganz ohne TLS hochkommen.
Scheitert das separate Zert zur Laufzeit, fällt der Listener auf das gemeinsame
zurück, statt TLS abzuschalten. Wirkt nach einem Neustart.

## v1.9.44 — 2026-09-17 — docker-compose: HTTPS-Host-Port konfigurierbar (Reverse-Proxy)

Der HTTPS-Host-Port ist jetzt über `GW_WEBUI_PORT` einstellbar (Vorgabe **443**,
unverändert). Das erlaubt, das Gateway hinter einen **eigenen Reverse-Proxy** zu
legen, der Port 443 der öffentlichen Adresse belegt — etwa eine SNI-Weiche, die
sich eine einzige öffentliche IP mit anderen Diensten teilt. Dann in der `.env`
z. B. `GW_WEBUI_PORT=8443` setzen; der Proxy reicht den TLS-Verkehr für den
Gateway-Hostnamen an diesen Port durch. Bestehende Installationen bleiben ohne
`.env`-Eintrag auf 443.

Drei Verbesserungen aus einem Erst-Installations-Durchlauf:

- **Der Schritt „S/MIME – Inbound Transport-Regeln" stand vor seinen
  Voraussetzungen.** Er saß zwischen „Gateway-Name" und dem Entra-Login, obwohl
  die Regeln erst nach dem EXO-Connector erstellbar sind (der Connector braucht
  die App-Registrierung, die den Entra-Login braucht). Der Schritt steht jetzt
  **hinter dem EXO-Connector**, wo sein Knopf tatsächlich ausführbar ist — kein
  Schritt mehr vor seinen Voraussetzungen. Die S/MIME-Aktivierung bleibt weiter
  oben am Modus-Schritt.
- **Der Link „Entra Admin Center → App-Registrierungen" führte auf das schwere
  `portal.azure.com`.** Er zeigt jetzt auf `entra.microsoft.com` (dieselbe
  Ansicht, aber die dedizierte Admin-Oberfläche lädt spürbar schneller,
  besonders auf schwacher Hardware).
- **README nennt jetzt eine konkrete Azure-Größe mit Kosten.** Empfehlung
  `Standard_B2pls_v2` (ARM64, 2 vCPU / 4 GB, ~€31/Monat) statt des oft
  voreingestellten, überdimensionierten `B2ps_v2` (8 GB) — mit Kostenaufstellung
  und ARM-/Regions-Hinweisen.

## v1.9.42 — 2026-09-17 — Domänen-Routing: Empfängerdomänen an eigene Zielserver

Bearbeitete Post ging bisher ausnahmslos an einen einzigen Smarthost (Exchange
Online). Neu lässt sich je **Empfängerdomäne** ein abweichender Zielserver
wählen — etwa ein lokaler Exchange im Hybrid-Betrieb. Auf der Relay-Seite gibt es
dazu zwei neue Abschnitte: **Weiterleitungsziele** (Host, Port, STARTTLS,
optionaler Login samt Passwort) und **Domäne → Ziel**. Ohne Zuordnung bleibt
Exchange Online das Standardziel.

Post an eine geroutete Domäne wird **unverändert** durchgereicht: kein Eingriff in
DKIM/ARC. Beim Rückweg über Exchange werden veraltete Signaturen entfernt, weil
Exchange am Ausgang neu signiert — zu einem Fremdserver wäre das falsch und
zerstörte gültige Signaturen. Eine Nachricht mit Empfängern in mehreren Domänen
wird je Ziel in einer eigenen Zustellung aufgeteilt.

Das Routing wirkt nur im Rückweg-Modus **„SMTP Port 25"**: es setzt den
Smarthost-Weg voraus, und in den Graph-Modi würde das Abspalten die Heuristik für
gemischte (interne/externe) Empfänger stören. Steht der Modus anders und ist
dennoch eine Route gesetzt, wird das protokolliert und die Post geht an Exchange
Online.

Kein offenes Relay: das Routing ändert nur den nächsten Server für Post, die die
Einlieferungsprüfung ohnehin passiert hat; die Domänen-Zuordnung ist eine
ausdrückliche Freigabeliste. Ziel-Passwörter werden wie alle Geheimnisse maskiert
und nie angezeigt.

Ein vollständiger Hybrid-Mailfluss (interne Vertrauensstellung, „als ob das
Gateway nicht dazwischen wäre") ist damit allein noch nicht erreichbar — dazu
gehört Connector- und Zertifikatskonfiguration auf Exchange-Online- wie auf
lokaler Seite. Das Routing stellt die Transport-Seite bereit; die Vertrauens-Seite
folgt.

## v1.9.41 — 2026-09-16 — Postfächer: „Postfächer laden" fragt EXO frisch ab

Der Knopf *Postfächer laden* lieferte den zwischengespeicherten Stand (Cache-Dauer
eine Stunde); eine gerade angelegte Shared Mailbox erschien deshalb erst nach
Ablauf des Caches, und wiederholtes Klicken half nicht. Der explizite Klick umgeht
den Cache jetzt und fragt Exchange frisch ab (`/api/mailboxes?refresh=1`); die
stillen Ladevorgänge — Seitenaufruf und nach dem Speichern — nutzen weiter den
Cache. Zusätzlich verwirft das Anlegen einer Sende-Identität den Postfach-Cache, so
dass die neue Shared Mailbox auch ohne erzwungenen Abruf erscheint. Hinweis: Das
Auftauchen in Exchange selbst kann nach dem Anlegen noch einige Minuten dauern
(EXO-Propagation) — das lässt sich clientseitig nicht beschleunigen.

## v1.9.40 — 2026-09-16 — Relay: Hinweis zur Geräte-Einrichtung klarer formuliert

Der Einrichtungshinweis „Geräte richten sich auf host:587 … ein" war schief. Neu:
„Am Gerät als Postausgangsserver host:587 mit STARTTLS eintragen, dazu das jeweilige
Login."

## v1.9.39 — 2026-09-16 — Relay-Protokoll: Absender-/An-Spalten sauber gekürzt

Die Spalten *Absender* und *An* brachen lange E-Mail-Adressen buchstabenweise um
(`word-break: break-all` → „papaz ar73 @gm ail.co m"). Sie werden jetzt wie die
Betreffspalte behandelt: einzeilig, bei Überlänge mit „…" gekürzt, der vollständige
Wert erscheint im Tooltip. Deutlich ruhigeres Tabellenbild.

## v1.9.38 — 2026-09-16 — Sende-Identitäten: Graph-Zustellung immer als Raw-MIME

Identitätspost, die über Graph zugestellt wird, ging für einfache Nachrichten bisher
über die JSON-Rekonstruktion (`send_via_graph`). Das verpackte solche Mails als TNEF
(`winmail.dat`) bzw. stellte sie in Outlook Classic weiß dar. Da die Nachricht fertig
vom Gerät kommt, wird sie jetzt **immer als Raw-MIME** 1:1 an Graph gegeben — Aufbau
und Anhänge bleiben erhalten, keine Rekonstruktion. Scheitert Graph, greift wie bisher
der Rückfall auf den allgemeinen Rückweg.

## v1.9.37 — 2026-09-16 — Relay-Protokoll scrollt in sich; Betriebs-Objekte aus den Adresslisten

- **Relay-Protokoll**: Die Tabelle bekommt auf großen Schirmen denselben Höhen-Deckel
  wie die Geräte-Liste (max. 60 % Fensterhöhe) und scrollt darüber in sich, mit
  klebender Kopfzeile, statt die Seite zu verlängern. Sie zeigt weiterhin bis zu 100
  Zeilen je Seite (mit Blättern); die zugrundeliegenden Einträge bewahrt das
  Mail-Protokoll standardmäßig 90 Tage auf.
- **Aus den Adresslisten ausblenden**: Alle vom Gateway angelegten Betriebs-Objekte
  werden mit `HiddenFromAddressListsEnabled` erstellt — die Shared Mailboxes der
  Sende-Identitäten und des Benachrichtigungs-Postfachs sowie die Verteiler-/
  Security-Gruppen (Postfach-Gate der Transportregel, Regel-Split, App-Sende-Umfang).
  Sie sind fürs Adressbuch irrelevant; Antworten laufen ohnehin über die
  Absenderadresse, nicht über die GAL. Wirkt für neu angelegte Objekte; bestehende
  werden beim nächsten Lauf des jeweiligen Einrichtungsschritts nachgezogen.

## v1.9.36 — 2026-09-16 — Sende-Identitäten: kein Browser-Autofill im Anlegen-Formular

Der Browser erkannte das Anlege-Formular (Text- plus Passwortfeld) als Login und
füllte gespeicherte Zugangsdaten ein. Login und Anzeigename tragen jetzt
`autocomplete="off"`, das Passwortfeld `autocomplete="new-password"` (signalisiert
„neues Passwort setzen") — kein Autofill mehr. Außerdem Einleitungstext der
Relay-Seite gestrafft.

## v1.9.35 — 2026-09-16 — Sende-Identitäten: Signatur je Identität (über die Postfach-Signatur)

Die Shared Mailbox einer Sende-Identität ist ein echtes Postfach und lässt sich
darum wie jedes andere signieren: Unter *Postfächer* die Adresse mit `sig` und einer
Vorlage aktivieren, und der reguläre Signierpfad hängt die Signatur an die Post
dieser Identität an — kein eigener Signaturweg nötig. Die Identitäten-Tabelle zeigt
je Zeile den Stand (**Signatur ✓** bzw. **Signatur…**) und verlinkt zur Konfiguration.
Hinweis: Die Signatur zieht Name/Titel/Telefon aus den Verzeichnis-Attributen der
Shared Mailbox; die sind oft dünn — eine überwiegend statische Vorlage oder gepflegte
Entra-Attribute liefern das beste Ergebnis.

## v1.9.34 — 2026-09-16 — Sende-Identitäten: Sendezähler + weiches Tageskontingent

Die Identitäten-Tabelle zeigt jetzt je Identität, wie viel sie einliefert: die
Anzahl **heute** und (als Tooltip) über **30 Tage**. Dazu lässt sich ein
**Tageskontingent** eintragen. Es ist bewusst **weich**: Wird es überschritten,
läuft die Einlieferung weiter — es erscheint nur ein Warnhinweis in der Tabelle und
eine Zeile im Protokoll. Kein Kontingent (leer/0) bedeutet unbegrenzt. So sieht man
auf einen Blick, ob ein Gerät ungewöhnlich viel sendet, ohne legitime Post zu
blockieren. Benachrichtigungsmails an den Absender und eine Kampagnenerkennung
folgen in einem eigenen Schritt.

## v1.9.33 — 2026-09-16 — README: ausgehenden Port 587 in der Portliste ergänzt

Die Outbound-Portliste („Container → Internet") führte den ausgehenden
Submission-Port **587** nicht auf, obwohl das Gateway ihn im Modus `graph_plus`
nutzt: `smtp_submit` liefert darüber authentifiziert als Absender ein
(`smtp.office365.com`, XOAUTH2) — für bifurkierte gemischte Empfänger und
eingehende externe Post. Die Zeile ist nachgetragen. (Rein dokumentarisch; am
Verhalten ändert sich nichts.)

## v1.9.32 — 2026-09-16 — Azure-VM-Setup öffnet Port 587 (Sende-Identitäten)

Das Skript `azure-vm-setup.ps1` öffnete eingehend nur 22, 80, 443 und 25 — der
Submission-Port **587** für die authentifizierte Einlieferung der Sende-Identitäten
fehlte, sodass Geräte den Listener auf einer Azure-VM nicht erreichen konnten. Die
Netzwerk-Sicherheitsgruppe öffnet 587 jetzt mit. Der Port ist unkritisch: Der
Listener startet nur mit TLS-Zertifikat, verlangt STARTTLS und AUTH, weist ohne
aktivierte Submission jede Anmeldung ab und bremst Fehlversuche je Quell-IP. Wer die
einliefernden Quellen kennt, kann die Regel nachträglich auf deren IPs einengen.
(Container und Docker-Compose veröffentlichten 587 bereits; es fehlte allein die
NSG-Regel.) Port 587 ist zudem als eigene Vertrauensgrenze ins Threat Model
aufgenommen.

## v1.9.31 — 2026-09-16 — Sende-Identitäten: Domänen-Dropdown lädt sofort

Die Auswahl der Domäne beim Anlegen einer Sende-Identität hing am Abruf der
Tenant-Domänen aus Exchange (~30–60 s) und begann erst beim Anklicken des Feldes;
nach jedem Neustart war die Wartezeit wieder da. Jetzt:

- Die abgerufene Liste wird zusätzlich auf der Platte zwischengespeichert und
  überlebt Neustarts — nur der allererste Abruf je Installation ist noch langsam.
- Beim Start wärmt das Gateway die Liste im Hintergrund vor, sodass das Dropdown
  beim Öffnen der Seite in der Regel schon gefüllt ist.
- Das Dropdown lädt jetzt beim Öffnen der Seite (nicht erst beim Anklicken), und
  ein Link **aktualisieren** erzwingt bei Bedarf einen frischen Abruf; die aktuelle
  Auswahl bleibt dabei erhalten. Schlägt ein Neu-Abruf fehl, bleibt der letzte gute
  Stand stehen.

## v1.9.30 — 2026-09-16 — Sende-Identitäten: Zustellung über Graph; mehr wählbare Domänen

- **Zustellung über Graph (neu, Vorgabe an).** Post einer Sende-Identität geht jetzt
  über die Graph-API als deren Shared Mailbox — unabhängig vom allgemeinen Rückweg.
  Exchange erzeugt die Nachricht dann aus dem eigenen Haus, sodass SPF, DKIM und DMARC
  greifen, ohne dass die öffentliche IP des Gateways im SPF-Eintrag der Absenderdomäne
  stehen muss (im SMTP-Modus wäre genau das nötig, sonst SPF-Fail). Ein Schalter in
  *Erweitert → „Sende-Identitäten über Graph zustellen"* schaltet es ab (Notnagel);
  scheitert Graph im Einzelfall (etwa bevor die Sende-Umfang-Änderung propagiert ist),
  fällt die Zustellung automatisch auf den allgemeinen Rückweg zurück — nichts geht
  verloren.
- **Domänenauswahl erweitert.** Beim Anlegen einer Identität sind nun auch
  `InternalRelay`-Domänen wählbar, nicht nur `Authoritative`. In einem geteilten
  Namensraum ist Exchange Online bei InternalRelay nur einer der Zustellwege; ein
  normales Postfach mit Primäradresse in einer solchen Domäne ist gängig und
  unproblematisch. Die frühere Beschränkung war zu eng.

## v1.9.29 — 2026-09-16 — Sende-Identitäten: Shared Mailbox kommt in den App-Sende-Umfang

Damit das Gateway später per Graph „als" die Shared Mailbox einer Sende-Identität
senden kann, muss diese im Sende-Umfang der Anwendung liegen (ApplicationAccessPolicy)
— sonst lehnt Graph mit einem Zugriffsfehler ab. Die Adressen der Sende-Identitäten
fließen jetzt in die App-Scope-Gruppe ein, und beim Anlegen einer Identität wird der
Abgleich automatisch angestoßen. Die Änderung an der Exchange-Richtlinie propagiert
wie eine Verteilerlisten-Änderung erst nach einigen Minuten; die Oberfläche weist
darauf hin. Ist die Richtlinienpflege nicht aktiviert, bleibt alles unverändert.

## v1.9.28 — 2026-09-16 — Registerkorrektur zur Domänen-Vorauswahl

`RELAY_IDENT_DEFAULT_DOMAIN` wird serverseitig beim Anlegen einer Sende-Identität
gemerkt, nicht über ein Formular gespeichert. Der Eintrag im Einstellungsregister
verweist deshalb jetzt auf den Endpunkt `/api/relay/identitaet` statt auf die
Vorlage (die Registerprüfung verlangt, dass der Schlüssel an seinem angegebenen Ort
tatsächlich gespeichert wird).

## v1.9.27 — 2026-09-16 — Sende-Identitäten: Shared Mailbox wird beim Anlegen automatisch erzeugt

Eine Sende-Identität war bisher nur ein Gateway-seitiges Login — die Adresse, unter
der ein Gerät einliefern sollte, existierte in Exchange nicht, und man musste sie
von Hand anlegen. Das verwaltete Modell schließt diese Lücke:

- Eine Identität besteht jetzt aus **Anzeigename**, **Login** (= EXO-Alias) und
  **Domäne**. Daraus ergibt sich die Adresse `login@domäne`, die beim Speichern
  automatisch als **unlizenzierte Shared Mailbox** in Exchange angelegt wird
  (idempotent). Sie ist zugleich Absender-Pin und Antwort-Postfach.
- Die Domäne wird aus den **autoritativen** Tenant-Domänen gewählt (Dropdown mit
  gemerkter Vorauswahl). Die EXO-Default-Domäne ist meist `*.onmicrosoft.com` und
  taugt nicht als Absender; sie wird daher nicht automatisch verwendet.
- Vor dem Anlegen zeigt die Oberfläche die Adresse, die erzeugt wird.
- Das frühere freie Feld *Absender (optional)* entfällt: Der Absender ist im
  verwalteten Modell immer die Shared-Mailbox-Adresse, ein separater Pin wäre
  überflüssig und missverständlich.

In den Cloud-Rückwegen (`graph`/`graph_plus`) muss die Shared Mailbox zusätzlich im
Sende-Umfang der Anwendung liegen (ApplicationAccessPolicy/SendAs); im Modus `smtp`
trägt der Smarthost sie ohne weitere Freigabe.

## v1.9.26 — 2026-09-16 — Sende-Identitäten: gleich breite Felder, Kopierknöpfe, Passwort direkt kopiert

- Die Eingabefelder beim Anlegen einer Sende-Identität (Name, Login, Passwort,
  Absender) sind jetzt gleich breit. Bisher war das Passwortfeld schmaler, weil es
  sich die Zeile mit dem Generieren-Knopf teilte — der steht nun unter dem Feld.
- Jedes Feld hat rechts einen kleinen Kopierknopf im gewohnten Stil (kopiert den
  aktuellen Feldinhalt).
- „Generieren" legt das erzeugte Passwort zusätzlich direkt in die Zwischenablage
  und bestätigt das mit einem kurzen Hinweis am Feld.

## v1.9.25 — 2026-09-16 — Relay-Statistik: gleichmäßiges 2×2-Raster

Die vier Statistik-Top-Listen lagen in einem umbrechenden Flex-Streifen, der je
nach Fensterbreite auch als drei-plus-eine brechen konnte — eine Liste stand dann
allein in einer Zeile. Sie liegen jetzt in einem festen Raster: schmal
untereinander, ab 640 px genau zwei Spalten. Bei der geraden Zahl an Listen ergibt
das stets zwei und zwei statt einer einzelnen am Ende.

## v1.9.24 — 2026-09-16 — Dashboard: vollständige Beschriftung der Mail-Aktionen

Die Aktionsspalte des Dashboard-Mail-Protokolls kannte nur einen Teil der
möglichen Aktionen; die übrigen (Nur intern, Warteschlange, Portal, Fremder
Tenant, Abgewiesen) erschienen als technischer Rohtext. Die Beschriftungstabelle
ist jetzt vollständig und deckt dieselben Aktionen ab wie die Relay-Protokollansicht.

## v1.9.23 — 2026-09-16 — Relay-Protokoll zeigt durchgereichte Einlieferungen

Über das Relay eingelieferte Post erschien in der Statistik (Anzahl, Volumen),
aber nicht im Relay-Protokoll — im Extremfall „8 in der Statistik, 0 im
Protokoll". Ursache: Ein Relay-Gerät (Drucker, Anwendung) hat als Absender so gut
wie nie ein konfiguriertes Signatur-Postfach; seine Nachricht läuft deshalb durch
den Pass-Through-Zweig für nicht konfigurierte Absender. Dieser Zweig leitete die
Nachricht unverändert weiter, schrieb aber **keine** Zeile ins Mail-Protokoll — er
war der einzige Zustellweg ohne Audit-Eintrag.

Der Pass-Through protokolliert die Einlieferung jetzt mit der Aktion
**Durchgereicht**. Ist es Relay-Post, trägt die Zeile die Quell-IP bzw. die
Sende-Identität und erscheint damit in der relay-fokussierten Protokollansicht;
Post auf dem normalen Exchange-Weg erscheint ohne Relay-Merkmal im Dashboard.
Damit stimmen Statistik und Protokoll wieder überein.

## v1.9.22 — 2026-09-16 — SMTP-EHLO nennt den öffentlichen Hostnamen; Setup-Label „Hostname"

- Ausgehende SMTP-Verbindungen des Gateways (Reinject-Smarthost, 587-Submission,
  NDR-Rückweg, ACME-Antwort an den fremden MX) meldeten sich im EHLO/HELO bisher
  mit dem Container-Standardnamen — im Docker die interne Bridge-IP, die im
  Empfänger-Trace als `[172.x.x.x]` auftauchte. Sie nennen jetzt den öffentlichen
  Hostnamen aus dem Setup-Assistenten (`PUBLIC_HOSTNAME`, auf den reinen Host
  reduziert). Rein kosmetisch — die eigentliche Verbindung kommt weiterhin über
  die öffentliche IP, SPF/DMARC waren nie betroffen —, aber der Trace ist damit
  sauber lesbar. Ist kein öffentlicher Hostname gesetzt, bleibt es beim
  bisherigen Verhalten.
- Der Assistent beschriftet das Feld für den öffentlichen Namen jetzt schlicht
  „Hostname" statt „HTTP-Hostname": Derselbe Name dient auch dem TLS-Zertifikat
  und dem EXO-Outbound-Connector, „HTTP" war zu eng gefasst.
- Relay-Protokoll, Leermeldung: Der Hinweis „Noch nichts über das Relay
  eingeliefert" ließ sich als „gar keine Mail versandt" missverstehen, obwohl das
  Protokoll bewusst **nur** die beiden SMTP-Einlieferungswege zeigt (Geräte-Relay
  und 587-Submission) und Post über den normalen Exchange-Weg ausblendet. Die
  Leermeldung sagt das jetzt ausdrücklich und verweist für den Exchange-Weg aufs
  Dashboard.
- Die vier Statistik-Top-Listen sind kompakter: flachere Zeilen und engere
  Spalten (Kompakt-Modifier `stats-eng`), damit sie nebeneinander weniger Breite
  belegen.

## v1.9.21 — 2026-09-16 — Relay: Einleitungssatz zur Einordnung

Der Hinweistext der Relay-Seite beginnt jetzt mit „Hier geht es um SMTP-Relay im
Besonderen und SMTP-Einlieferung im Allgemeinen." — macht gleich zu Beginn
deutlich, dass die Seite beide Einlieferungswege umfasst (IP-Geräte-Relay und die
authentifizierte 587-Submission der Sende-Identitäten).

## v1.9.20 — 2026-09-16 — Relay: Hinweistexte korrigiert (587 läuft auch in den Graph-Modi)

- Der Einleitungstext und das Warnband der Relay-Seite behaupteten „verfügbar nur
  im Modus SMTP Port 25" bzw. „weist derzeit jede Einlieferung ab". Das gilt nur für
  die **IP-Geräteliste** (Smarthost-Rückweg). Die **authentifizierte Einlieferung
  über Port 587** (Sende-Identitäten) funktioniert **auch in den Graph-Modi** — das
  Gateway stellt dann per Graph zu. Beide Texte klären das jetzt.
- Das Ausklappen der Statistik-Listen kommt ohne erfundene CSS-Klasse aus
  (`data-*`-Anker statt Klasse; behebt den Klassen-Prüflauf).

## v1.9.19 — 2026-09-16 — Relay-Statistik: Top-Geräte; alle Top-Listen als Top 10 mit Ausklappen

- **Neu: „Top-Geräte"** in der Relay-Statistik — je Quell-IP **Mails und Volumen**.
  Die Daten lagen bereits vor (`relay_stats` verdichtet pro Gerät/Tag), sie werden
  jetzt angezeigt.
- **Die Pro-Gerät-Spalte „30/90/180/360" ist aus der Geräte-Tabelle entfernt** und in
  die Statistik überführt — die Tabelle wird dadurch schmaler und übersichtlicher.
  (Die Statistik füllt sich aus laufendem Relay-Verkehr; historische Gerätezähler
  aus der Zeit vor dem Statistik-Feature wandern nicht mit.)
- **Alle Top-Listen** (Geräte/Identitäten/Absender/Empfänger) zeigen jetzt die
  **ersten 10**, der Rest lässt sich mit „N weitere anzeigen" **ausklappen** —
  damit lange Listen die Seite nicht sprengen.

## v1.9.18 — 2026-09-16 — SMTP-Relay: Geräte-Tabelle rollt wie die Postfächer, Anlegen-Formular aufgeräumt

- **Geräte-Tabelle waagerecht scrollbar erreichbar:** Auf großen Schirmen wird die
  Liste jetzt (wie die Postfach-Tabelle) auf eine feste Höhe gedeckelt, mit
  klebender Kopfzeile — so bleibt der **waagerechte Rollbalken erreichbar**, statt
  bei langer Liste ganz unten außer Sicht zu sitzen. Auf kleinen Schirmen rollt sie
  wie bisher (kein Höhen-Deckel, damit die Wischgeste frei bleibt).
- **Spalte „Kommentar" breiter** (in der Tabelle und im Hinzufügen-Feld).
- **Sende-Identitäten – Anlegen-Formular aufgeräumt:** einheitliches, mitlaufendes
  Raster (Name/Login/Passwort/Absender), engerer Abstand zwischen Beschriftung und
  Feld; Schalter „auch extern senden" und „Hinzufügen" in einer eigenen Zeile
  darunter. Auf schmalen Schirmen stapeln die Felder sauber untereinander.

## v1.9.17 — 2026-09-15 — SSO Implicit-Login: eigener Callback-Pfad (kein Konflikt mit dem Code-Flow)

Nachschärfung zu v1.9.16: Der Implicit-id_token-Login braucht eine **Web**-Plattform
in der App-Registrierung; der bestehende Setup-/Assistenten-Login (Auth-Code) läuft
als **öffentlicher Client ohne Secret** über eine `publicClient`-Redirect-URI. Würde
man dieselbe URI nach „Web" verschieben, verlangte Entra plötzlich ein Client-Secret
(`AADSTS7000218`) und der Setup-Login bräche.

Deshalb nutzt der Implicit-Login jetzt einen **eigenen** Rückkehrpfad
**`/auth/id-callback`** (Web-Plattform, ID-Token-Erteilung). Der Code-Flow bleibt auf
`/auth/callback` (publicClient) völlig unberührt — beide Wege existieren
nebeneinander, ohne sich zu beeinflussen.

⚠️ **Voraussetzung in Entra** (einmalig, additiv — nichts wird verschoben): In der App
*„EXO Signature Gateway Login"* eine **Web**-Plattform hinzufügen mit Redirect-URI
`https://<host>/auth/id-callback` und dort **„ID-Token"** aktivieren. Die vorhandene
`publicClient`-URI `/auth/callback` bleibt bestehen.

## v1.9.16 — 2026-09-14 — SSO-Login über Implicit-id_token-Flow (MFA auf nicht verwalteten Geräten)

Der eigentliche, tragfähige Fix für den MFA-Step-up. Bisher holte der Login die
Identität über den Auth-Code-Flow und bezog dabei ein **Microsoft-Graph-Token**.
Verlangt eine Conditional-Access-Regel MFA, wird das erst beim Graph-Token-Bezug
im Back-Channel geprüft — wo kein Dialog möglich ist, sodass die Anmeldung mit
`AADSTS50076` scheiterte (und Entra dabei, wie live bestätigt, keinen
Claims-Challenge mitschickt, an dem ein Nachziehen ansetzen könnte).

Der Login holt die Identität jetzt **direkt vom Autorisierungs-Endpunkt**
(`response_type=id_token`, `response_mode=form_post`) — **ganz ohne Graph-Token**.
Dadurch wird die Conditional-Access-Bedingung am **interaktiven** Sign-in
ausgewertet: Auf einem nicht verwalteten Gerät erscheint der **MFA-Dialog**; ein
verwaltetes Gerät erfüllt die Bedingung weiterhin ohne Interaktion. Das
Front-Channel-id_token wird vollständig geprüft (Signatur gegen Entras JWKS,
Audience, Tenant, Ablauf und `nonce`).

⚠️ **Einmalige Voraussetzung in Entra:** In der App-Registrierung *„EXO Signature
Gateway Login"* unter *Authentifizierung → Implizite Erteilung* **„ID-Token"**
aktivieren. Ohne diesen Haken lehnt Entra den Flow mit `unsupported_response_type`
ab. Der Setup-/Assistenten-Login (Auth-Code) ist davon unberührt.

## v1.9.15 — 2026-09-14 — SSO auf nicht verwalteten Geräten: MFA-Abfrage erscheint (Client-Capability cp1)

Die eigentliche Ursache, warum die MFA-Abfrage bei nicht verwalteten Geräten
ausblieb: Die Anmeldung deklarierte gegenüber Entra nicht die Fähigkeit, einen
**Claims-Challenge** zu verarbeiten (`cp1`). Ohne diese Deklaration liefert Entra
bei einem Conditional-Access-Step-up **keinen** Challenge, sondern lässt den
Token-Bezug wortlos scheitern (`AADSTS50076`) — es gab also nichts, woran die
interaktive MFA-Abfrage hätte anknüpfen können.

Die Anmeldung deklariert jetzt `cp1` (Parameter
`claims={"access_token":{"xms_cc":{"values":["cp1"]}}}`) an Autorisierungs- und
Token-Endpunkt. Damit liefert Entra den Step-up-Challenge, den die Anmeldung
automatisch mit einer erneuten, interaktiven Autorisierung nachzieht — der
MFA-Dialog erscheint, danach läuft die Anmeldung durch. Verwaltete Geräte erfüllen
die Bedingung weiterhin ohne Interaktion und sind unberührt.

## v1.9.14 — 2026-09-14 — Sent Item: Betreff-Trigger werden auch im Einzelfall entfernt

Eine Mail mit einem Betreff-Trigger (`#nosig`, `#nodigsig`, `#enc`) wurde korrekt
zugestellt — der Empfänger sah den bereinigten Betreff —, aber das eigene
**„Gesendete Elemente"** behielt die Schlüsselwörter. Grund: Beim Angleichen des
gesendeten Elements gab nur der Verschlüsselungsweg den bereinigten Betreff mit;
der Normalfall (signiert bzw. Signatur unterdrückt, ein einzelnes gesendetes
Element) patchte nur den Text, nicht den Betreff. Jetzt wird der bereinigte Betreff
in allen Fällen übernommen.

## v1.9.13 — 2026-09-14 — SSO-MFA-Step-up: Erkennung am Fehlercode + erzwungene frische Anmeldung

Korrektur zu v1.9.12: In der Praxis liefert Entra bei der Auth-Code-Einlösung den
`AADSTS50076`-Fehler **ohne** `claims`-Feld — die rein claims-basierte Erkennung
griff daher nicht. Jetzt wird der Step-up **am Fehlercode** erkannt
(`50076` / `error=interaction_required`), nicht nur am Claims-Feld, und die erneute
Autorisierung erzwingt eine **frische Anmeldung** (`prompt=login`). Damit wertet
Entra die Conditional-Access-Bedingung am **interaktiven** Sign-in aus und zeigt den
MFA-Dialog; ein etwaiger Claims-Challenge wird weiterhin mitgegeben. Der
Schleifenschutz (nur ein Nachziehversuch) bleibt. Nutzer mit verwaltetem Gerät sind
unberührt (kein Step-up, kein zweiter Versuch).

Zusätzlich wird die Struktur eines Token-Fehlers protokolliert (Fehlercode,
Suberror, ob ein Claims-Challenge dabei ist) — ohne Tokens —, damit ein solcher
Fall künftig ohne Rätselraten einzuordnen ist.

## v1.9.12 — 2026-09-14 — SSO-Anmeldung: MFA-Step-up bei Conditional Access wird jetzt interaktiv nachgezogen

Ergänzt v1.9.11: Das Weglassen des ungenutzten `User.Read`-Scopes allein genügte
nicht — auch `openid profile email` beziehen ein Token für **Microsoft Graph**, und
verlangt eine Conditional-Access-Regel dort MFA, meldet der Token-Tausch im
Back-Channel `AADSTS50076` („you must use multi-factor authentication"). Dort kann
kein Dialog erscheinen; die Anmeldung scheiterte weiter mit einer Fehlermeldung.

Anders als ein harter Block (`53003`) trägt dieser Fehler einen **Claims-Challenge**.
Die Anmeldung startet die Autorisierung jetzt bei `AADSTS50076` **einmal automatisch
neu** — mit diesem Challenge —, sodass Entra den **MFA-Dialog** am interaktiven
Sign-in zeigt. Danach läuft die Anmeldung normal durch. Nutzer mit verwaltetem
Gerät sind unberührt (ihre Bedingung wird ohne Interaktion erfüllt); Nutzer auf
nicht verwalteten Geräten werden zur MFA aufgefordert statt abgewiesen. Ein
Schleifenschutz verhindert wiederholte Versuche, falls die MFA nicht gelingt.

## v1.9.11 — 2026-09-14 — SSO-Anmeldung: MFA-Abfrage bei Conditional Access erscheint jetzt

Die Anmeldung forderte bislang neben der Identität ein **Graph-Token** (`User.Read`)
an, das sie **nicht benutzt** (Name/Objekt-ID kommen aus dem `id_token`). Verlangt
eine **Conditional-Access-Regel** MFA (z. B. für nicht verwaltete Geräte ausserhalb
vertrauenswürdiger Standorte), wurde dieser Step-up an der Graph-Token-Anforderung
im **Back-Channel** ausgelöst — dort kann kein MFA-Dialog erscheinen, die Anmeldung
scheiterte nur mit einer Fehlermeldung. Nutzer mit verwaltetem Gerät kamen durch
(die Geräte-Bedingung wird ohne Interaktion erfüllt), Nutzer ohne nicht.

Die Anmeldung fordert jetzt **nur noch Identitäts-Scopes** (`openid profile email`).
Damit wird die CA-Bedingung am **interaktiven Sign-in** ausgewertet, wo Entra den
MFA-Dialog zeigen kann — die betroffenen Nutzer werden zur MFA aufgefordert statt
abgewiesen. Nebeneffekt: weniger angeforderte Rechte (Least Privilege), da das
Access-Token ohnehin nicht verwendet wurde.

## v1.9.10 — 2026-09-14 — Benutzerverwaltung: aktueller UPN (aus Objekt-ID), Objekt-ID beim Hovern

Wird ein Konto in Entra umbenannt (neuer UPN), zeigte die Benutzerliste weiterhin
den **alten** Anmeldenamen. Weil die Anmeldung ohnehin über die stabile
**Objekt-ID** erfolgt, wird der angezeigte UPN jetzt daraus aktuell gehalten:

- Beim **Laden der Liste** und bei **jeder Anmeldung** wird der gespeicherte UPN
  aus der Objekt-ID aufgefrischt (Umbenennungen werden nachgezogen; die Objekt-ID
  bleibt der Anker). Anzeige, Rollenänderung und Entfernen bleiben dadurch
  konsistent. Best-effort: ist Graph gerade nicht erreichbar, bleibt der zuletzt
  bekannte UPN stehen.
- Die **Objekt-ID** erscheint jetzt als Tooltip, wenn man über den Namen fährt.

## v1.9.9 — 2026-09-14 — Erweitert: „Relaispostfach" → „Ersatz-Absenderpostfach"

Das Feld unter *Erweitert* (Einstellung `SMTP_SUBMIT_USER`) hieß „Relaispostfach"
und ließ sich leicht mit der **SMTP-Relay**-Funktion (Geräte liefern über das
Gateway ein) verwechseln — es ist etwas anderes: das Ersatz-Absenderpostfach für
die **eingehende** Port-587-Einlieferung, wenn Graph nicht „als" einen externen
Absender senden kann (die Nachricht wird auf dieses Postfach umgeschrieben, die
echte Adresse bleibt in der Antwortadresse). Nur die Beschriftung ändert sich;
Verhalten und Einstellung bleiben unverändert.

## v1.9.8 — 2026-09-13 — Tagesbericht: Schlüssel-Prüfungen von echten Signaturen getrennt

Die Zeile **„Key Vault Signaturen"** zählte bisher auch die **Schlüssel-Prüfung
des Gesundheits-Checks** mit — das Gateway signiert alle 30 Minuten einen
Test-Digest im Key Vault, um zu prüfen, dass der S/MIME-Schlüssel noch
funktioniert. An Tagen ohne Mail standen dort deshalb Dutzende „Signaturen" ohne
eine einzige verarbeitete Nachricht, was sich wie Signier-Verkehr las, den es
nicht gab.

- **„Key Vault Signaturen"** zählt jetzt **nur noch echte Nachrichten-Signaturen**.
- Die Prüf-Signaturen erscheinen separat als **„Schlüssel-Prüfungen (Key Vault)"**
  — die Schlüssel-Prüfung bleibt also sichtbar, nur nicht mehr als Signatur.
- Technisch: `keyvault.sign(..., zaehlen=False)` für den Prüfpfad; neuer Zähler
  `kv_key_pruefung`.

## v1.9.7 — 2026-09-12 — Abgewiesene Anmeldungen sichtbar; „Zuletzt aktiv" + Passwort-Generator

**Angriffe werden nicht mehr still verschluckt.** Abgewiesene und gedrosselte
Anmeldeversuche werden jetzt einheitlich erfasst und angezeigt — nicht nur im
Logbuch. Eine Schutzfunktion (Brute-Force-Bremse, Quell-IP-Erlaubnisliste), deren
Wirken nirgends sichtbar ist, fällt sonst unbemerkt aus.

- Erfasst über **drei Wege**: Web-UI-Login (Formular und HTTP-Basic-Notzugang),
  Submission-Port **587** (Sende-Identitäten) und Quell-IP-Ablehnungen an **Port
  25** (Exchange-Connector-Erlaubnisliste).
- **Tagesbericht:** je Weg eine Zeile, **nur wenn es Vorfälle gab** (die Zahl,
  nicht eine Dauerzeile mit 0), mit derselben „seit dem letzten Bericht"-Herkunft
  wie die übrigen Tageswerte.
- **Erweitert-Tab:** neues Panel „Abgewiesene Anmeldungen (Web-UI · 587 · Port
  25)" mit den jüngsten Ereignissen (Zeit, Quelle, IP, Grund) und der Gesamtzahl
  seit Start. Die bestehende Liste „Zuletzt abgewiesene Quellen" (Port-25-ACL)
  bleibt daneben erhalten.
- Zählung rein im Speicher (pro Prozess); ein Neustart setzt zurück — für einen
  Angriffs-Indikator vertretbar und bewusst **ohne** Schreibzugriff je Versuch,
  damit ein Fehllogin-Sturm keine Plattenlast erzeugt.

**Sende-Identitäten** (weiterhin PREVIEW):

- Neue Spalte **„Zuletzt aktiv"** — der letzte Tag, an dem ein Login etwas
  eingeliefert hat (aus den vorhandenen Tagesaggregaten, kein zusätzlicher
  Schreibweg). So ist eine tote von einer benutzten Identität unterscheidbar und
  ein vergessenes Login erkennbar.
- **„Passwort generieren"** im Anlegen-Formular: erzeugt ein starkes
  Zufallspasswort (20 Zeichen, ohne verwechselbare Zeichen) und zeigt es zum
  Übertragen ans Gerät an.

## v1.9.6 — 2026-09-12 — Update-Dialog gestrafft; Sende-Identitäten: Absender nachträglich änderbar

- **Update-Erfolgsdialog:** Nach einem erfolgreichen Update steht jetzt das
  **Ergebnis** im Vordergrund — die letzten Protokollzeilen, also was gebaut und
  gestartet wurde. Der vollständige Verlauf (git pull, Build-Ausgabe) liegt
  darunter **eingeklappt** und lässt sich bei Bedarf aufklappen; der
  Kopieren-Knopf übernimmt weiterhin das ganze Protokoll. Bei kurzen Protokollen
  entfällt das Aufklappen.
- **Sende-Identitäten:** Die Absenderadresse (der optionale *Pin*) einer
  bestehenden Identität lässt sich jetzt über die Oberfläche ändern oder
  entfernen — bisher ging das nur beim Anlegen. Leeres Feld hebt die Bindung auf
  (das Login darf dann unter jeder Adresse der eigenen Domäne senden).
- **README:** Abschnitt zu den Sende-Identitäten ergänzt (authentifizierte
  Einlieferung über Port 587, Grenzen, Einrichtung); Port 587 in der
  Inbound-Porttabelle nachgetragen.

## v1.9.5 — 2026-09-12 — Relay-Statistik: Top-Identitäten (587)

Die Statistik auf der Relay-Seite zeigt jetzt eine Liste **Top-Identitäten** —
Anzahl und Volumen je Sende-Identität (Login), über den gewählten Zeitraum.

- Bislang verdichtete die Statistik nur je Gerät (IP), Absender und Empfänger.
  Für die authentifizierte Einlieferung über Port 587 ist aber die **Identität**
  die aussagekräftige Grösse, nicht die IP: Ein Login darf sich mehrere Geräte
  teilen, die dann unter verschiedenen IPs, aber derselben Identität einliefern.
  Die neue Liste bündelt sie je Login.
- Erfasst wird nur bei Login-Einlieferung; reine IP-Relay-Geräte erscheinen wie
  bisher unter Top-Absender/-Empfänger und in der Gerätezahl. Die Aufbewahrung
  (400 Tage) und das automatische Aufräumen gelten für die neue Aggregation
  gleichermassen.

Die Sende-Identitäten (Login-Einlieferung über Port 587) bekommen dieselben
Grenzen, die ein Port-25-Relay-Gerät schon hat — durchgesetzt im Gateway, nicht
nur in der Oberfläche.

- **Ziel intern (Vorgabe) oder auch extern — je Identität.** Neuer Schalter
  *auch extern senden* in der Liste und im Anlegen-Formular. Ohne den Haken darf
  eine Identität nur an Empfänger im eigenen Tenant zustellen (bekannte
  Postfächer); ein externes Ziel wird mit `550` abgewiesen. Mit dem Haken sind
  externe Empfänger erlaubt. Das spiegelt das bestehende Geräte-Flag des
  SMTP-Relays.
- **Absenderdomäne muss dem Tenant gehören.** Eine Identität darf nur *als* eine
  Adresse der eigenen Domänen einliefern (Prüfung gegen die bekannten
  Postfachadressen und `TENANT_DOMAIN`); andernfalls `550`. Ohne diese Grenze
  könnte ein Login unter beliebiger Fremddomäne senden — ein offenes Relay. Der
  bereits vorhandene, optionale Absender-*Pin* bleibt die feinere Grenze für eine
  einzelne Adresse. Lässt sich die Domänen-/Postfachliste (noch) nicht bestimmen,
  wird vorsichtshalber temporär mit `451` abgewiesen statt geraten.
- **Zustellweg festgelegt (bislang nur implizit):** Eine angenommene Einlieferung
  durchläuft den normalen Verarbeitungsweg und geht über den eingestellten
  Rückweg zurück an Exchange — genau wie Post vom Connector. Sie wird also
  signiert bzw. S/MIME-behandelt, wenn ihr Absender ein aktiviertes Postfach ist,
  und sonst unverändert weitergereicht. Im Modus *SMTP Port 25* trägt der
  Smarthost jede tenant-eigene Absenderadresse; in den Graph-Modi kann Graph nur
  „als" ein echtes Postfach senden — daher die Absenderdomänen-Grenze oben.
- **Anmelde-Bremse am Port 587.** Wiederholte Fehlanmeldungen einer Quell-IP
  werden gedrosselt (dieselbe Drossel mit exponentiellem Backoff wie der
  Web-Login). Eine gedrosselte IP wird abgewiesen, ohne dass überhaupt ein
  Passwort geprüft wird; ein erfolgreicher Login löscht die Zählung. Ein
  passwortbasierter Port ohne Bremse lädt sonst zum Durchprobieren ein.

## v1.9.3 — 2026-09-11 — Rückweg-Modi: „Graph-only" / „Graph++"; 587 nur noch in Graph++

Die beiden Azure-Modi tragen klarere Namen und eine schärfere Abgrenzung.

- **Graph++** (interner Wert `graph_plus`) ist der volle Azure-Modus: Graph als
  Hauptweg, ergänzt um zwei Lückenfüller — IMAP APPEND für eingehende
  verschlüsselte Mail (S/MIME) und Port 587 für gemischte (intern+extern)
  Empfänger. **Graph-only** (`graph`) ist der reine Graph-Weg: nur Signaturen,
  kein S/MIME. Der bisherige Name „IMAP + Graph" gab IMAP zu viel Gewicht — es ist
  nur einer von zwei Randfällen neben Graph.
- Die Altnamen `imap` und `smtp587` bezeichnen weiterhin Graph++ und werden
  angenommen; **Bestandsanlagen laufen unverändert** (keine Migration nötig). Ein
  zentraler Normalisierer bildet sie auf `graph_plus` ab und protokolliert eine
  Umstellungs-Empfehlung.
- **Verhaltensschärfung:** Port 587 (authentifizierte Übermittlung als der
  Absender) kommt nur noch in **Graph++** zum Zug. Im **Graph-only**-Modus werden
  gemischte Empfänger allein über die Graph-Heuristik (send-to-all) zugestellt:
  volle Antwort-an-Alle, verlustfrei — mit dem bekannten Randfall seltener
  Duplikate, falls der Dienst genau zwischen den beiden Teilnachrichten neu
  startet. Damit ist „Graph-only" auch wörtlich nur Graph. Für den
  deterministischen Weg (und S/MIME) den Modus Graph++ wählen.
- Oberfläche, README und Erklärtexte durchgängig auf die neue Benennung gebracht;
  das Begriffsregister (`tools/begriffecheck.py`) setzt sie durch.

## v1.9.2 — 2026-09-11 — SMTP-Relay: Sende-Identitäten mit eigenem Login (587)

Geräte und Anwendungen können sich jetzt mit einem **eigenen Login** (Benutzer und
Passwort über TLS) am neuen Submission-Port **587** anmelden, statt nur über ihre
IP-Adresse erkannt zu werden. Das öffnet die Einlieferung für Geräte, die kein
OAuth beherrschen (ältere Drucker, Scanner, Fachanwendungen wie SAP), und für
Gateways ohne feste Absender-IP.

Auf der Relay-Seite gibt es dazu die neue Rubrik **Sende-Identitäten**: eine
Identität besteht aus Name, Login, Passwort und optional einer Absenderadresse.
Ein Login gehört zu einer Identität; mehrere Geräte dürfen es teilen. Ist eine
Absenderadresse hinterlegt, darf sich dieses Login nur unter genau dieser Adresse
anmelden — sonst unter jeder. Passwörter werden ausschließlich als Hash gespeichert
(pbkdf2-sha256, Datei mit Rechten 600), nie im Klartext.

Der 587-Listener verlangt **TLS zwingend** (Anmeldung erst nach STARTTLS) und wird
ohne Zertifikat gar nicht erst gebunden. Die Freischaltung steuert der Schalter
*Authentifizierte Einlieferung (587) aktivieren*; solange er aus ist, weist der Port
jede Anmeldung ab. Zu Port 25 (Exchange-Connector) bleibt das getrennt.

Das Relay-Protokoll zeigt für authentifizierte Einlieferungen die **Identität** als
Quelle (mit der Geräte-IP als Zusatz); jede Protokollzeile führt Quelle und, wo
vorhanden, die Identität getrennt.

Wer 587 nutzen will, gibt den Port am Gerät an (`Server:587`, STARTTLS, Login) und
sorgt dafür, dass er erreichbar ist — bei Betrieb im eigenen Netz genügt die
Compose-Portfreigabe (ist enthalten), hinter einer Firewall die entsprechende
Regel.

## v1.9.1 — 2026-09-11 — README: IMAP-Berechtigungen auf Least-Privilege-Stand

Die README-Beschreibung der IMAP-Einrichtung war veraltet: Sie nannte `FullAccess`
„auf alle Postfächer". Tatsächlich setzt der Schritt „IMAP-Zugriff einrichten" den
Grant nur auf die **aktiven** (in `MAILBOX_CONFIG` aktivierten) Postfächer — Least
Privilege, nicht tenantweit. Ergänzt um den Hinweis, den Schritt nach dem Aktivieren
weiterer Postfächer erneut auszuführen.

Zusätzlich `SMTP.SendAsApp` in die Berechtigungsübersicht aufgenommen (bislang nur im
Abschnitt zum Port-587-Sonderweg erwähnt): Einlieferung als Absender für bifurkierte
Mails mit gemischten internen/externen Empfängern in den Modi `graph`/`imap`.

## v1.9.0 — 2026-09-10 — Release

Sammelfassung der Arbeit seit v1.8.0 (24.08.2026) — 106 Einträge. Die einzelnen
Änderungen stehen unverändert weiter unten; dieser Eintrag markiert nur den
Stand, der als Release veröffentlicht wurde.

**SMTP-Relay: Geräte und Anwendungen liefern über das Gateway ein.** Drucker,
Scanner und Fachanwendungen im eigenen Netz können ihre E-Mails über das Gateway
versenden, so wie über einen lokalen Exchange-Server — das nimmt einem
Exchange-Umzug den häufigsten Blocker. Dazu gehören eine Geräteliste mit Zählern,
ein zeitlich befristeter Lernmodus, der neu einliefernde Geräte selbst einträgt,
eine Abweisungsliste, die zeigt woran eine Einlieferung real scheitert, eine
Statistik (Volumen, Top-Absender und -Empfänger je Zeitraum) und ein eigenes
Protokoll ausschließlich der Relay-Post. Für ältere Geräte ist STARTTLS keine
Pflicht; zur Verbindung mit Exchange bleibt TLS zwingend. Nur Geräte aus der
Liste dürfen einliefern, und nur im Modus „SMTP Port 25".

**Ausfall-Wächter: eine unabhängige Instanz überwacht den Mailfluss.** Ein oder
mehrere Wächter — als Azure Function oder als cron-Job auf einem Zweithost —
laufen getrennt vom Gateway, senden einen Heartbeat und schlagen in der Übersicht
Alarm, wenn das Gateway nicht mehr erreichbar oder handlungsunfähig ist. Der
Heartbeat kommt auch dann, wenn Exchange einen Fehler meldet, damit ein solcher
Zustand sichtbar wird statt still zu bleiben. Wächter lassen sich in der
Oberfläche hinzufügen, umbenennen und zurückbauen; der Azure-Installer legt die
Function samt Berechtigungen an und meldet fehlende Voraussetzungen verständlich
(Ressourcenanbieter, Kontingent). Die Berechtigungen werden least-privilege
vergeben.

**Zustellung geht nicht mehr verloren.** Unzustellbare Post landet in einer
Warteschlange statt verworfen zu werden, wird nach Exchange-Kadenz automatisch
erneut zugestellt und ist auch außerhalb des Wartungsmodus einsehbar. Beim
SMTP-Reinject werden veraltete DKIM-/ARC-Signaturen entfernt, die sonst die
Zustellbarkeit beschädigen.

**Ausfallsicheres Transportregel-Gate.** Die Transportregel, die Post ins Gateway
lenkt, wird jetzt deaktiviert angelegt und ihr Absender-Gate (`FromMemberOf`)
nie geleert — eine leere Bedingung hätte die Regel für *alle* internen Absender
geöffnet und den gesamten Mailverkehr durchs Gateway gezwungen. Die Regel wird
nach Mitgliederzahl aktiviert oder deaktiviert. Zusätzlich gibt es ein Werkzeug
zum Soll-Abgleich der Tenant-Konfiguration.

**Least Privilege und Web-Härtung.** Der App-Zugriff auf Postfächer läuft über
eine automatisch gepflegte Zugriffsgruppe und wahlweise über RBAC for
Applications; IMAP-Zugriff besteht nur noch für aktive Postfächer. Die Web-UI
bekam Sicherheits-Header, Herkunftsprüfung und eine Anmeldebremse; die
Weiterleitung von Post fremder Tenants wurde unterbunden, das Rollen-Kopffeld und
der ACME-Pfad gehärtet. Neu dokumentiert: `SECURITY.md` (Meldeweg),
`THREAT_MODEL.md` (Vertrauensgrenzen) und eine Prüfsumme für das
PowerShell-Paket.

**Rechtstexte, Dokumentation, Repository.** Die Rechtstexte sind nur noch
deutsch, mit korrigierter Preisliste und Datenschutzerklärung, richtiger
Überschrift, aus dem Dokument abgeleitetem Titel und PDF-Download. Das Repository
heißt jetzt **EXO-Signature-Gateway**; README und Funktionsüberblick wurden
überarbeitet und um den On-Prem-Betrieb ergänzt.

**Oberfläche vereinheitlicht.** Das Speichern folgt einer Linie (ein Feld gehört
zu genau einem überwachten Knopf, Rückmeldung am Ort der Handlung), die
Einstellungszeilen einer Regel statt vieler Einzelfälle; Tabellen und Seiten sind
auf dem Telefon bedienbar, S/MIME und Signatur je Rubrik in einer Karte
zusammengefasst. Ein Prüfer schlägt jetzt bei erfundenen CSS-Klassen und bei
Farben ohne Dunkelmodus-Abdeckung an.

## v1.8.114 — 2026-09-10 — SMTP-Relay: eigenes Protokoll

Die Relay-Seite hat ein **Protokoll**, das ausschließlich die über das SMTP-Relay
eingelieferte Post zeigt — zum Nachschlagen, ob eine Nachricht hinausging, an wen
und wann, und wie das Gateway sie behandelt hat (signiert, S/MIME, Durchlauf,
Fehler, abgewiesen). Bei einer abgewiesenen Einlieferung steht der Grund an der
Stelle des Betreffs. Jede Zeile nennt die **Quelle** (die einliefernde Adresse);
das übrige Mail-Protokoll samt Exchange-Weg bleibt im Dashboard.

Technisch trägt dazu jede Protokollzeile die Relay-Quelle (`relay_ip`), leer bei
Post auf dem regulären Exchange-Weg. Bestehende Protokoll-Datenbanken bekommen die
Spalte beim Start automatisch. Der Protokoll-Endpunkt filtert darauf
(`nur_relay`), gestützt auf einen eigenen Index.

## v1.8.113 — 2026-09-09 — SMTP-Relay: Statistik (Volumen + Top-Absender/-Empfänger)

Die Relay-Seite hat ein **Statistik-Panel**: über einen wählbaren Zeitraum
(7/30/90/360 Tage) die Gesamtzahl der Mails, das **Volumen**, die Zahl aktiver
Geräte sowie die **Top-Absender** und **Top-Empfänger** (je Anzahl und Volumen).
Die Pro-Gerät-Zähler je Zeitfenster gab es bereits in der Geräteliste.

Erfasst wird verdichtet pro Tag in einem **gateway-eigenen** Modul
(`relay_stats`, eigene Datenbank) — bewusst getrennt von `relay_hosts`, das mit
dem eigenständigen SMTP-Relay-Produkt byte-gleich gespiegelt ist. Nebenbei
behoben: die vorhandene, aber nie aufgerufene Aufräumfunktion der Relay-Zähler
läuft jetzt täglich (die Tageszähler wuchsen bisher unbegrenzt).

## v1.8.112 — 2026-09-09 — Anbindung: Konto-/Rechnungsadresse lesbarer

Kleinigkeiten an der Adressanzeige der Anbindung: „Kontoadresse" und „Rechnungen
an" bekommen einen Doppelpunkt; lange Adressen stehen jetzt in kleinerer Schrift
und brechen um, statt die Karte zu breit zu machen; der „Ändern…"-Knopf wird nicht
mehr gequetscht. Geht die Rechnung an dieselbe Adresse wie das Konto, steht nur
noch **„wie Konto"** statt der langen Adresse plus „(wie Konto)".

## v1.8.111 — 2026-09-09 — Zertifikats-Katalog: Vorschau-Anbieter werden angezeigt

Ein als Vorschau markierter Anbieter (`preview`) tauchte in der Katalog-Liste des
Gateways („Verfügbare Zertifizierungsstellen") nicht auf: Der Filter verwarf alle
Einträge mit `available=false` — und genau das sind Vorschau-Anbieter für
Nicht-Betreiber. Sie sind aber bewusst **sichtbar** (Teaser mit Preis und
„Vorschau"-Badge, das der Render bereits vorsah), nur nicht bestellbar (das gated
der Hub). Der Filter berücksichtigt jetzt `preview`, sodass solche Anbieter
erscheinen.

## v1.8.110 — 2026-09-09 — Zertifikat-Katalog: Vorschau-Anbieter

Der Anbieterkatalog kann Zertifizierungsstellen im Status **Vorschau** enthalten.
Ein solcher Anbieter erscheint mit Preis und Beschreibung, ist aber **noch nicht
bestellbar** und mit „Vorschau" gekennzeichnet — so wird ein kommender Bezugsweg
samt Preis vorab sichtbar, bevor er freigegeben ist.

Der Status kommt aus dem Katalog (Gegenstück zur Betreiber-Seite). Das Gateway
zeigt den Preis, markiert den Anbieter in der Katalogübersicht und in der
Backend-Bezeichnung als „Vorschau" und bietet ihn nicht zur Auswahl pro Postfach
an (er erscheint als „noch nicht bestellbar"). Eine dennoch ausgelöste Bestellung
wird abgelehnt, bevor ein Schlüssel erzeugt wird.

## v1.8.109 — 2026-09-09 — Rechtliche Dokumente: „ausstehend" verständlich gemacht

Zustimmungspflichtige, aber an eine Aktion gebundene Rechtstexte
(Zahlungsbedingungen Rechnungskauf, Auftragsverarbeitung/AVV, Lizenzbedingungen-
Ergänzung) zeigten in der Dokumentenliste ein „ausstehend" — ohne Möglichkeit,
sie dort zu akzeptieren, und ohne Hinweis. Das wirkte wie eine offene Pflicht,
ist aber Absicht: Die Zustimmung entsteht **beim Auslösen der jeweiligen Aktion**
(Antrag auf Rechnungskauf, Hochladen eines Diagnosepakets, Lizenzkauf) — genau
dann, wenn das Dokument gilt. Die Liste zeigt jetzt **„nur bei Bedarf"** und eine
Zeile „wird … akzeptiert" statt des irreführenden „ausstehend".

## v1.8.108 — 2026-09-09 — Preisliste & Datenschutz: Korrekturen

**Datenschutzerklärung → v1.1:** Die Angabe „Name bzw. Firmenbezeichnung, soweit
angegeben (optionales Feld)" war überholt — bei der Anbindung ist die
Firmenbezeichnung Pflicht, der Name des Ansprechpartners optional. Text
entsprechend richtiggestellt (rein informativ, keine Zustimmung nötig).

**Preisliste → v1.3:**
- Rechenbeispiel für das 101. Postfach korrigiert: **eine** Lizenz (1,00 €/Monat
  bzw. 10,80 € jährlich), nicht zehn — es gibt keine Mindestabnahme; die alte „10"
  widersprach der tatsächlichen Berechnung (`Lizenzen = Postfächer − 100`).
- Individuelle Konditionen bereits **ab 250 Lizenzen** auf Anfrage möglich (die
  Staffel gilt als Listenpreis); zuvor erst ab 1.000 Postfächern.
- Zertifikats-Richtpreise: Verweis auf den **Katalog** im Gateway (Anbindung →
  Zertifikatsbezug, unter Vorbehalt) statt des nichtssagenden „siehe Hub";
  verbindlich, sobald die Zertifizierungsstellen angebunden sind.

## v1.8.107 — 2026-09-09 — Bypass-Wächter: Wächter umbenennen

Jeder Wächter lässt sich in der Liste über „Umbenennen" mit einem eigenen
Anzeigenamen versehen. Der Vorgabename bleibt sinnvoll (Azure: Name der
Function-App; cron: der beim Erzeugen angegebene Name), ist aber jederzeit
überschreibbar — auch für einen aus einer früheren Fassung übernommenen Wächter.

## v1.8.106 — 2026-09-09 — Rechtstexte: richtige Überschrift, Titel aus dem Dokument, PDF-Download

Der Rechtstext-Betrachter trug für **jedes** Dokument dieselbe feste Überschrift
„Nutzungsbedingungen — Zertifikatsbezug" — auch bei der Datenschutzerklärung, der
Preisliste oder den Lizenzbedingungen, die damit nichts zu tun haben. Nur der
darunter gerenderte Dokumenttitel stimmte.

- Die Überschrift des Betrachters ist jetzt der **echte Titel des Dokuments**
  (aus dessen erster Überschrift abgeleitet). Beim Zustimmungs-Fluss zur
  Zertifizierungsstelle bleibt „Zertifikatsbezug" — dort ist es korrekt.
- Auch die **Liste** der rechtlichen Dokumente nennt jeden Eintrag mit seinem
  tatsächlichen Titel; Liste, Betrachter und Dokument stimmen überein (eine
  Quelle: die Dokumentüberschrift).
- Neuer **„Als PDF speichern"-Knopf** je Rechtstext (in der Liste und im
  Betrachter): öffnet eine druckoptimierte Ansicht, aus der der Browser ein PDF
  erzeugt — ohne zusätzliche Software.

## v1.8.105 — 2026-09-08 — Bypass-Wächter: sichtbarer Zustand je Wächter, Popup-Fix, klarere Bedienung

Die Wächter-Liste zeigte bei einem gesunden Wächter nur „vor 3 min" — man sah
faktisch nichts. Jetzt steht je Wächter ein farbiger Zustand (**läuft · Gateway
gesund** / **Gateway-Ausfall erkannt** / **Exchange nicht erreichbar** / **meldet
sich nicht**) plus die Fakten: letzter Heartbeat, Ressourcengruppe, Region,
Berechtigungsstand (**✓ berechtigt** / **Berechtigung offen**) und ein aktiver
Bypass.

- **Popup-Fix:** Der Knopf „Berechtigungen erteilen" öffnete das Azure-Login-
  Fenster erst nach einem Netzwerkaufruf — dann greift der Popup-Blocker (vor
  allem auf iOS-Safari), und scheinbar passierte nichts. Das Fenster wird jetzt
  direkt beim Klick geöffnet; wird es doch blockiert, kommt ein klarer Hinweis.
- **Klarere Bedienung:** Knopf heißt „Berechtigungen erteilen"; unter der Liste
  erklärt ein kurzer Text, was „Berechtigungen erteilen" und „Entfernen" tun.
- **Einheitlichere Namen:** neu angelegte Azure-Wächter heißen nach ihrer
  Function (kurz); wo sie laufen (Ressourcengruppe/Region), zeigt die Liste.

## v1.8.104 — 2026-09-08 — Bypass-Wächter: Berechtigungen direkt am Wächter (statt freier ID-Felder)

Die Berechtigungs-Schritte hingen bisher im „Wächter hinzufügen"-Bereich und
waren nur sichtbar, solange dort die Azure-Variante gewählt war — ein bereits
angelegter Wächter, dem noch Rechte fehlten, ließ sich so gar nicht mehr
autorisieren.

Jetzt hat jeder Azure-Wächter in der Liste einen Knopf **„Berechtigungen"**: ein
Azure-Login erteilt App-Rolle `Exchange.ManageAsApp` + Entra „Global Reader" und
weist anschließend **automatisch** die EXO-Rolle „Transport Rules" zu — die
nötigen IDs kommen aus dem Register, nichts mehr von Hand eintippen. Ist ein
Wächter fertig eingerichtet, zeigt die Zeile **„✓ berechtigt"**.

Der frühere Weg mit freien Feldern (AppId/Objekt-ID) bleibt als eingeklappter
Abschnitt **„Berechtigungen manuell zuweisen (cron / Sonderfall)"** erhalten —
gedacht für die cron-Variante mit eigener Zertifikats-App.

## v1.8.103 — 2026-09-08 — Bypass-Wächter: Rollen-Skript brach an einer Ausgabemeldung ab

Das Zuweisen der EXO-Rolle „Transport Rules" scheiterte mit
`The property 'ServiceId' cannot be found on this object`. Das von
`New-ServicePrincipal` zurückgegebene Objekt führt keine `ServiceId`-Eigenschaft;
unter `Set-StrictMode` bricht ein solcher Zugriff hart ab — und zwar an einer
reinen **Ausgabemeldung**, noch bevor die Rolle zugewiesen war. Der Zugriff
entfällt; die Anlage des Service-Principals und die Rollenzuweisung laufen
unverändert (idempotent). Der Service-Principal wird bei einem erneuten Lauf
wiedererkannt, ein zuvor abgebrochener Versuch also sauber fortgesetzt.

## v1.8.102 — 2026-09-08 — Bypass-Wächter (Azure): verständliche Meldung bei fehlendem Y1-Kontingent

Scheitert das Anlegen der Function am fehlenden Consumption-Kontingent (Azure:
„Current Limit (Y1 VMs): 0", HTTP 401), zeigt der Installer nun eine
handlungsorientierte Meldung statt der rohen ARM-Antwort: andere Region wählen,
Y1-Kontingent anfordern (Portal → Nutzung + Kontingente; bei Sponsorship-Abos per
Support-Ticket) — oder die cron-Variante nutzen, die kein Azure-Kontingent
braucht. Das Kontingent selbst lässt sich nicht per Code beschaffen; die Meldung
weist den Weg.

## v1.8.101 — 2026-09-08 — Bypass-Wächter (Azure): Ressourcenanbieter auf frischem Abo automatisch registrieren

Der Function-Installer scheiterte auf einer frischen Azure-Subscription mit
`HTTP 409: The subscription is not registered to use namespace 'Microsoft.Storage'`.
In Azure muss jeder Ressourcen-Typ pro Subscription einmalig registriert sein;
auf neuen Abos sind `Microsoft.Storage` und `Microsoft.Web` das noch nicht.

Der Installer holt das jetzt selbst nach: vor dem Anlegen von Storage/Function
werden die benötigten Ressourcenanbieter geprüft und — falls nötig — registriert
(die Registrierung ist asynchron; es wird bis „Registered" gewartet). Kein
manueller Schritt im Portal mehr nötig.

## v1.8.100 — 2026-09-08 — Bypass-Wächter: mehrere Wächter nebeneinander (Azure + cron), hinzufügen/entfernen aus der Oberfläche

Bisher kannte das Gateway genau einen Wächter. Jetzt können **mehrere** parallel
laufen — für Ausfallsicherheit (fällt ein Wächter aus, übernimmt der andere) und
um Azure- und cron-Varianten zu mischen.

- **Wächter-Liste** in der Oberfläche (Erweitert → Bypass-Wächter): „Aktuelle
  Wächter: N" mit Art, letztem Heartbeat und Zustand je Wächter, dazu je Zeile
  ein **Entfernen** und ein **Wächter hinzufügen**.
- **Eigenes Heartbeat-Token je Wächter.** Ein zweiter Wächter sperrt den ersten
  nicht mehr aus; jeder meldet sich getrennt (Zuordnung über eine Wächter-Id,
  bestehende Wächter zusätzlich über das Token).
- **Rückbau aus der Oberfläche.** Azure: das Gateway löscht per Azure-Login genau
  die Ressourcen, die es angelegt hat (eine selbst angelegte Ressourcengruppe
  ganz, sonst nur Function/Storage/Plan — eine bestehende Gruppe bleibt
  unangetastet). cron: der Wächter wird aus der Liste genommen und die Befehle
  zum Stilllegen des Zweithosts werden angezeigt.
- **cron-Bundle-Generator.** Für die cron-Variante erzeugt das Gateway eine
  vorbefüllte `watchdog.env` (mit eigenem Token und Id) zum Copy-Paste; AppId und
  Zertifikat der Wächter-App trägt der Betreiber selbst nach.

Ein bereits eingerichteter Wächter wird beim Update automatisch in die Liste
übernommen und läuft unverändert weiter. Ein stiller Ausfall eines von mehreren
Wächtern wird im Selbsttest sichtbar gemacht (nicht unter „läuft ja noch einer"
verborgen). Ein zuvor separater Knopf zum Erzeugen eines einzelnen Tokens
entfällt — Tokens gehören jetzt zum jeweiligen Wächter.

## v1.8.99 — 2026-09-08 — Übersicht: alte Zahlen nur klickbar mit Detaildaten; längere Aufbewahrung für Krypto/Fehler

In der Übersicht überlebt die aggregierte Zahl (z. B. „1 verschlüsselte Mail im
Juli") die Protokoll-Rotation, die Detailzeilen dahinter aber nicht — ein Klick
landete dann auf einer leeren Liste. Zwei Änderungen:

- Eine Zahl ist jetzt **nur noch anklickbar, wenn dahinter noch Detailzeilen
  liegen**. Ist der Zeitraum aus dem Protokoll gerollt, steht die Zahl als reiner
  Text — kein Sprung ins Leere mehr. (Ein Abfrage-Fenster je Seitenaufruf, die
  Prüfung je Zelle ist ein reiner Zeichenkettenvergleich.)
- Neue Einstellung **Krypto/Fehler-Aufbewahrung (Tage)** (Erweitert → Protokoll,
  Vorgabe 730). Sie hält die Detailzeilen für die Fälle länger vor, in denen man
  später noch nachsehen will: S/MIME (signiert/verschlüsselt/entschlüsselt),
  Fehler und Abweisungen sowie die Warteschlange. Der übrige, hochvolumige
  Postverkehr (reine HTML-Signatur, Durchläufe) rotiert weiter nach der normalen
  Log-Aufbewahrung. Diese Zeilen sind niedrigvolumig; sie lange zu halten kostet
  fast nichts.

## v1.8.98 — 2026-09-08 — Postfach speichern: Verteilerlisten-Update im Hintergrund

Beim Speichern der Postfachliste (Postfächer → Speichern) wird die lokale
Konfiguration wie bisher sofort gesichert; die Aktualisierung der Exchange-
Verteilerliste (EXO PowerShell, bis zu zwei Minuten) läuft nun im Hintergrund.
Der Speichern-Knopf bleibt bis zum Abschluss als „wird gespeichert…", die Seite
wartet nicht mehr auf eine lange Anfrage.

Zuvor lief dieser Aufruf synchron **und ungethreadet** im Request und blockierte
damit den gesamten Dienst — jede andere Anfrage stand still, solange das Update
lief. Zusätzlich blieb bei einem Proxy-Timeout ohne Rückmeldung offen, ob die
Verteilerliste aktualisiert wurde. Neuer Statusendpunkt `/api/mailboxes/dg-status`,
den die Oberfläche pollt; schlägt das Update fehl, meldet die Seite das getrennt
vom (bereits erfolgten) lokalen Speichern.

## v1.8.97 — 2026-09-08 — Anbindung: Konto-E-Mail als Auswahl (Verteilerliste oder manuell)

Das freie E-Mail-Feld der Registrierung (Einstellungen → Anbindung & Lizenzen)
wird durch eine Auswahl ersetzt: **„Benachrichtigungs-Verteilerliste verwenden
(empfohlen)"** oder **„Mail-Adresse eingeben…"**. Das Hub-Konto empfängt
Zertifikats- und Bestätigungsmails, auch antwortpflichtige — eine gemeinsam
betreute Verteilerliste ist dafür geeigneter als ein persönliches Postfach.

Die Verteilerliste ist nur wählbar, wenn sie eingerichtet ist **und** Mail von
außerhalb des Tenants annimmt: Der Hub schreibt von außerhalb, und ohne den Haken
„Verteilerliste nimmt auch Mail von außerhalb des Tenants an" weist Exchange die
Mails stillschweigend ab (Annahmebestätigung an den Absender, die Liste erhält
nichts). Ist das nicht erfüllt, erklärt ein Hinweis den fehlenden Schritt und
verweist auf Einstellungen → Benachrichtigungen & Tagesbericht; bis dahin bleibt
die manuelle Adresse aktiv.

## v1.8.96 — 2026-09-08 — Anbindung: Firma/Rechtsform verpflichtend

Bei der Registrierung dieses Gateways am Hub (Einstellungen → Anbindung & Lizenzen)
wird jetzt die **Firma / Rechtsform** verpflichtend abgefragt; der **Ansprechpartner**
(Name) bleibt optional. Beide Angaben werden mit der Registrierung an den Hub
übermittelt und dort beim Konto angezeigt. „Verbinden" verweigert die Registrierung
ohne Firma (auch serverseitig in `hub_client.register()` geprüft). Die übrigen
Abrechnungsdaten (Anschrift, USt-IdNr.) werden unverändert erst beim Zertifikatsbezug
erhoben.

Neuer Einstellungsschlüssel `HUB_CUSTOMER_COMPANY` (in `settings_store.DEFAULTS` und
im Einstellungs-Register unter `/api/hub/config`).

## v1.8.95 — 2026-09-08 — Bypass-Wächter (Azure): Function-Installer in der Oberfläche

Der in v1.8.94 gelegte Installer-Kern (`watchdog_deploy.py`) hat jetzt seine
Bedienung: In der Wächter-Karte (Erweitert → Bypass-Wächter, Variante „Azure
Function") erscheint **„Function automatisch anlegen"**. Ablauf wie bei der
Key-Vault-Einrichtung — Azure-Zugriff holen (delegierter Admin-Login), Abo und
Ressourcengruppe wählen (oder neu anlegen), Region und Function-Namen angeben,
**„Function anlegen"**. Das Gateway legt Storage + Function-App (Managed Identity,
PowerShell) an, lädt den Wächter-Code hoch und trägt die Einstellungen ein
(`GATEWAY_HEALTH_URL`, `EXO_ORGANIZATION`, `SIG_RULE_NAME`, Heartbeat-Token); der
Fortschritt läuft mit.

Danach verkettet sich der Weg: Nach dem Anlegen ist die Objekt-ID der Managed
Identity vorbelegt, und **„Berechtigungen erteilen (Azure-Login)"** übernimmt nach
dem Login zusätzlich die aufgelöste AppId — so muss keine ID mehr von Hand aus der
Azure-Konsole abgeschrieben werden. Es bleibt bei drei least-privilege-Zuweisungen
(App-Rolle `Exchange.ManageAsApp`, Entra „Global Reader", EXO-Rolle „Transport
Rules"), **kein** „Exchange Administrator".

Ein neues stehendes Recht bekommt das Gateway dabei nicht: Sämtliche Azure-Schritte
laufen mit dem delegierten Token des angemeldeten Admins, genau wie bei Key Vault.

## v1.8.94 — 2026-09-07 — Bypass-Wächter (Azure): Installer-Kern — Function per ARM-REST anlegen (KV-Stil)

Grundstein für den in-Gateway-Installer der Wächter-Function, nach Vorbild der
Key-Vault-Einrichtung: das neue Modul `watchdog_deploy.py` legt die Azure-Function
**ohne `az`/`func`** an — reine ARM-REST-Aufrufe (`httpx`) mit dem delegierten
Admin-Token, genau wie `keyvault.py`. Es erstellt Storage + Consumption-Function-App
(System-Managed-Identity, PowerShell 7.6), lädt den Function-Code per Kudu-ZipDeploy
hoch (der eine Schritt, den Key Vault nicht kennt) und setzt die App-Einstellungen.
Der Function-Quellcode liegt dafür jetzt im Image (`/app/watchdog_function`).

End-to-End gegen echtes Azure verifiziert (RG → Storage → Function+MI → ZipDeploy →
Settings; die „Watchdog"-Function war danach registriert; Test-Ressourcen wieder
gelöscht). Die Oberfläche (Subscription/RG wählen → anlegen) und das Verketten mit
den bestehenden Berechtigungs-Schritten folgen als nächste Bausteine.

## v1.8.93 — 2026-09-07 — Bypass-Wächter (Azure): Deploy-Doku nutzt die aktuelle PowerShell-Runtime

Die Deploy-Skizze pinnte PowerShell 7.4 (läuft nur bis 10.11.2026). Sie nimmt jetzt
eine `PS_VER`-Variable mit ausdrücklichem Hinweis, immer die **aktuell unterstützte**
Version zu verwenden (Liste per `az functionapp list-runtimes --os windows`), plus
einem Nachzieh-Befehl (`az functionapp config set --powershell-version`) und einer
Prüfung. So bekommt auch eine Neuinstallation die aktuelle Runtime, statt eine, die
bald ausläuft. Ergänzt: Zip-Deploy ohne Functions Core Tools, korrekter
`SIG_RULE_NAME` („(Signatur)").

## v1.8.92 — 2026-09-07 — Bypass-Wächter (cron): Einrichtungs-Doku auf das verifizierte Berechtigungsmodell

Die cron-Variante (`contrib/watchdog/`, für Betreiber ohne Azure) nannte bisher nur
die EXO-Rolle „Transport Rules" und verwies auf einen Skriptpfad, den es im Container
gar nicht gab. Die Zertifikats-App braucht aber — wie die Managed Identity — **drei**
Zuweisungen: `Exchange.ManageAsApp` (Anmelden), Entra „Global Reader" (Lesen) und die
EXO-RBAC-Rolle „Transport Rules" (Schreiben); ohne „Global Reader" scheitert die
Anmeldung mit `UnAuthorized`.

Die README nennt jetzt alle drei, den korrekten Skriptpfad
(`app/scripts/grant_watchdog_role.ps1`) und den einfachsten Weg: der Wizard unter
Erweitert → Bypass-Wächter funktioniert für **beide** Varianten — für die cron-App
trägt man dort einfach deren AppId + SP-Objekt-ID ein. Regelname-Beispiel auf
„(Signatur)" aktualisiert. Nur Dokumentation.

## v1.8.91 — 2026-09-07 — Bypass-Wächter: App-Rolle + Global Reader per Azure-Login aus der Oberfläche

Die beiden Graph-Zuweisungen der Wächter-Identität (App-Rolle `Exchange.ManageAsApp`
und Entra „Global Reader") lassen sich jetzt **direkt aus der Oberfläche** erteilen —
kein manuelles `az` mehr nötig. In der Wächter-Karte: MI-AppId + Objekt-ID eintragen,
**„Berechtigungen erteilen (Azure-Login)"** öffnet ein Azure-Anmeldefenster; die
Zuweisung läuft mit dem **delegierten Admin-Token** — genau der Weg, über den der
Setup-Assistent schon die App-Registrierung anlegt und Berechtigungen vergibt. Das
Gateway erhält dadurch **kein** neues stehendes Recht.

Damit erledigt die Oberfläche nun alle drei Schritte: 1+2 per Azure-Login, 3 (EXO-RBAC
„Transport Rules") per Gateway-Zertifikat. Die manuellen `az`-Befehle bleiben als
Alternative dokumentiert. Umgesetzt über den bestehenden delegierten Flow-Mechanismus
(`flow=watchdog_grants` in der PKCE-Sitzung, Popup wie beim Setup).

## v1.8.90 — 2026-09-07 — Bypass-Wächter: geführte Einrichtung in der Oberfläche (Phase 2)

Die Wächter-Karte (Erweitert → Bypass-Wächter) führt jetzt durch die Einrichtung der
Berechtigungen statt nur auf die README zu verweisen. Aufklappbar unter
„Berechtigungen der Wächter-Identität einrichten":

- **Schritt 1+2 (in Azure):** die exakten, kopierbaren Befehle für die App-Rolle
  `Exchange.ManageAsApp` und die Entra-Rolle `Global Reader` — mit Platzhalter für die
  MI-Objekt-ID.
- **Schritt 3 (das Gateway erledigt es):** MI-AppId + Objekt-ID eintragen, Knopf
  „Rolle zuweisen" → das Gateway weist die EXO-RBAC-Rolle „Transport Rules" per
  Auth-Zertifikat zu (`POST /api/watchdog/grant-role` → `grant_watchdog_role.ps1`).
- **Status prüfen:** Knopf zeigt Heartbeat, Bypass- und Regelzustand live.

So bleibt der Wächter least-privilege (kein „Exchange Administrator"), und der eine
automatisierbare Teil läuft ohne Kommandozeile. Das Rollen-Skript liegt jetzt im
Container (`app/scripts/grant_watchdog_role.ps1`); die README nennt den korrekten Weg.

## v1.8.89 — 2026-09-07 — Bypass-Wächter (Azure): least-privilege-Berechtigung dokumentiert

Der Azure-Wächter läuft ohne breite „Exchange Administrator"-Rolle. Bestätigt wurde
das least-privilege-Rezept für die Managed Identity, das jetzt vollständig in
`azure/watchdog/README.md` steht — **drei** Zuweisungen statt einer breiten Rolle:

1. App-Rolle `Exchange.ManageAsApp` — der reine Anmelde-Schlüssel (allein wirkungslos),
2. Entra-Rolle `Global Reader` (nur-lesen) — die kleinste unterstützte Directory-Rolle,
   mit der sich eine Managed Identity überhaupt an Exchange Online PowerShell anmelden kann,
3. EXO-RBAC-Rolle „Transport Rules" (per `New-ManagementRoleAssignment -App`) — die
   eigentliche Schreibberechtigung, begrenzt auf Transportregeln.

Hintergrund: „RBAC for Applications" in Exchange deckt nur Graph/EWS-Datenrollen ab,
nicht Verwaltungs-Cmdlets wie Transportregeln; und Anwendungen können nicht Mitglied
einer Rollengruppe werden. Deshalb ist die Kombination oben nötig — sie hält den
Wächter auf genau eine Schreib-Fähigkeit begrenzt (lesen darf er per Global Reader,
schreiben nur Regeln). Betrifft nur die Einrichtung des externen Wächters.

## v1.8.88 — 2026-09-07 — Setup-Assistent: angelegte EXO-Objekte anzeigen; IMAP-Hinweis aktualisiert

Schritt 6 (EXO Outbound Connector + Transportregel) zeigt nach der Einrichtung die
**tatsächlich angelegten Objekte** aufklappbar an: Outbound- (und im SMTP-Modus
Inbound-)Connector sowie die Transportregel(n) — Signatur, und bei aktiver
Regeltrennung zusätzlich die S/MIME-Regel. Die Namen kommen aus der einen Quelle
(Gateway-Name bzw. `waechter_regel`/`regel_split`), nicht aus einer Ableitung in der
Vorlage.

Der Hinweis im IMAP-Schritt („Bei neuen Postfächern diesen Schritt erneut ausführen")
war überholt: Neue Postfächer erhalten den IMAP-Zugriff seit Längerem automatisch
beim Speichern auf der Postfächer-Seite (S/MIME aktivieren). Der Text sagt das jetzt.

## v1.8.87 — 2026-09-07 — Übersicht: „Verarbeitet" ist anklickbar (alle Mails im Protokoll)

Die Zeile **„Verarbeitet"** in der Statistik-Übersicht öffnet jetzt wie die anderen
Kennzahlen (S/MIME signiert/verschlüsselt …) das Mail-Protokoll — nur ohne
Aktions-Filter, also **alle** verarbeiteten Mails des jeweiligen Zeitraums (Heute,
3 Tage, Monat, Jahr). Bisher war nur diese Zeile stumm, obwohl jede verarbeitete
Transaktion im Protokoll steht; die Detailansicht war also da, nur nicht verdrahtet.

## v1.8.86 — 2026-09-07 — Bypass-Wächter (Azure): Einrichtungs-Doku zur Managed-Identity-Berechtigung

Präzisierung der Einrichtung des Azure-Wächters: Eine Managed Identity braucht für
Exchange **zwei** Zuweisungen, nicht nur eine. Die App-Rolle `Exchange.ManageAsApp`
ist allein nur der *Anmelde*-Schlüssel (ohne Rolle liefert jedes Cmdlet 403); die
eigentliche Berechtigung kommt aus der minimalen EXO-RBAC-Rolle „Transport Rules".
Fehlt die App-Rolle, scheitert `Connect-ExchangeOnline -ManagedIdentity` mit
`UnAuthorized` — der Wächter läuft dann, kann die Regel aber nicht schalten (was die
Übersicht seit v1.8.85 als „ohne EXO-Zugriff" anzeigt).

`azure/watchdog/README.md` beschreibt jetzt beide Schritte (App-Rolle per Graph,
RBAC-Rolle per Skript) und warnt ausdrücklich davor, eine breite Entra-Rolle
(„Exchange Administrator") zu vergeben — die Kombination App-Rolle + „Transport
Rules" hält den Wächter auf genau eine Fähigkeit begrenzt.

## v1.8.85 — 2026-09-07 — Bypass-Wächter: Heartbeat auch bei EXO-Fehler, „handlungsunfähig" sichtbar

Der externe Wächter sendet seinen Heartbeat jetzt **in jedem Fall** — auch wenn die
Anmeldung an Exchange scheitert. Bisher stand die EXO-Anmeldung vor dem Heartbeat
ohne Fehlerbehandlung: schlug sie fehl (etwa während die EXO-Rolle nach der
Einrichtung 15–30 Minuten propagiert), brach der Lauf ab, **bevor** der Heartbeat
gesendet wurde — und die Übersicht meldete „Wächter meldet sich nicht", obwohl er lief.

Jetzt gilt: Leben ≠ Handlungsfähigkeit, und beides wird getrennt sichtbar. Meldet der
Wächter einen EXO-Fehler, zeigt die Übersicht **„Bypass-Wächter ohne EXO-Zugriff"** —
er läuft, kann die Transportregel im Ausfall aber nicht schalten (Hinweis auf die
fehlende Rolle „Transport Rules"). Ohne diese Unterscheidung sähe ein handlungsunfähiger
Wächter fälschlich „alles in Ordnung" aus.

Gilt für beide Varianten (Azure-Function und cron).

## v1.8.84 — 2026-09-07 — Signatur-Transportregel heißt „(Signatur)" (symmetrisch zu „(S/MIME)")

Die Signatur-Route heißt jetzt **„Route via <Gateway-Name> (Signatur)"** — symmetrisch
zur S/MIME-Route „… (S/MIME)". Der Setup-Assistent legt sie von Anfang an so an;
bestehende Installationen werden beim nächsten Setup-/Postfach-Schritt **einmalig
automatisch umbenannt** (in-place, Regel behält ID, Priorität und Zustand — nichts
wird gelöscht oder neu angelegt).

Wichtiger als der Name: der Regelname wird **nicht mehr an mehreren Stellen
hartkodiert**. Er hat genau eine Quelle (aus dem Gateway-Namen abgeleitet, oder
ausdrücklich über `EXO_RULE_SIG`/`EXO_RULE_SMIME`); die PowerShell-Skripte
(Connector-Setup, Postfach-Aktualisierung, Regeltrennung) bekommen ihn als Parameter
und leiten keinen Namen mehr selbst ab. So kann er je System unterschiedlich lauten,
ohne dass eine Stelle abweicht.

Zu tun ist nichts — die Umbenennung geschieht automatisch. Wer den Namen ausdrücklich
gesetzt hat (`EXO_RULE_SIG`), behält ihn unverändert.

## v1.8.83 — 2026-09-07 — Least Privilege: App-Zugriff auch per RBAC for Applications

Die Least-Privilege-Routine, die den Graph-/IMAP-Zugriff der Gateway-App auf die
aktiven Postfächer beschränkt (`APP_ACCESS_POLICY_ENABLED`), legt jetzt **beide**
Zugriffsmodelle an, die Exchange Online parallel führt: die klassische
ApplicationAccessPolicy (RestrictAccess) **und** eine RBAC-for-Applications-
Zuweisung (Rollen `Application Mail.Send`/`Mail.ReadWrite`), gescoped über einen
Management-Scope auf dieselbe Postfach-Gruppe.

Hintergrund: Für Postfächer mit bestimmten Premium-Lizenzen (Microsoft 365
Copilot, Defender-Zusätze) greift die klassische ApplicationAccessPolicy nicht
mehr — Exchange verlangt dort eine RBAC-Zuweisung. Fehlt sie, beantwortet Graph
den App-only-Zugriff auf ein solches Postfach mit `403 ErrorAccessDenied — Access
to OData is disabled: [RAOP] : Blocked by tenant configured AppOnly AccessPolicy
settings`. Fürs Gateway heißt das: der Graph-Reinject scheitert, IMAP-APPEND
entfällt bei externen Empfängern, und die Post dieses Absenders landet **unbemerkt
in der Warteschlange** statt zuzustellen — während Standardpostfächer im selben
Tenant weiterlaufen. `Test-ApplicationAccessPolicy` meldet dabei irreführend
„Granted", weil es nur das klassische Modell prüft; der Zugriff wird erst zur
Laufzeit im Ressourcen-Modell abgewiesen.

Die Zuweisung wird bei jeder Postfach-Änderung mitgepflegt (idempotent) und bleibt
über den Management-Scope auf die Gateway-Postfächer begrenzt. Tenants ohne
RBAC-for-Applications sind nicht betroffen: schlägt der Schritt fehl, bleibt die
klassische Policy aus Schritt 3 wirksam. Es ist nichts zu tun — beim nächsten
Speichern der Postfächer wird die Zuweisung automatisch angelegt.

## v1.8.82 — 2026-09-07 — Bypass-Wächter: Alarm in der Übersicht + Heartbeat

Der Bypass-Wächter wird jetzt in der **Übersicht** sichtbar, wenn etwas nicht
stimmt — sonst bliebe der Ausfall der Schutzfunktion selbst unbemerkt:

- **Bypass aktiv** (Signatur-Regel abgeschaltet, ausgehende Post läuft unsigniert):
  rotes Banner.
- **Wächter meldet sich nicht** (kein Heartbeat seit über 15 Minuten, obwohl
  eingerichtet): gelbes Banner — genau der Fall, in dem ein Gateway-Ausfall sonst
  niemandem auffiele.
- Ist alles in Ordnung, erscheint kein Banner; der laufende Zustand steht in der
  Wächter-Karte (Erweitert → Bypass-Wächter).

Damit „zuletzt gesehen" überhaupt einen Wert hat, **melden sich beide Wächter jetzt
per Heartbeat** beim Gateway (Azure-Function und cron-Variante): nach jedem Lauf
schicken sie Gesundheit und Bypass-Zustand an den bestehenden Heartbeat-Endpunkt
(mit ihrem Token). Ein Heartbeat-Fehler lässt den Wächter-Lauf nie scheitern.

## v1.8.81 — 2026-09-07 — Bypass-Wächter: Variante in der Oberfläche wählbar

Der Bypass-Wächter lässt sich nun vollständig in der Oberfläche einrichten
(**Erweitert → Bypass-Wächter**), statt die Variante nur über die
Konfigurationsdatei zu setzen:

- **Variante wählen** — Azure Function (serverlos, Managed Identity, empfohlen für
  Produktion) oder cron auf einem eigenen Zweithost (ohne Azure, Anmeldung per
  Zertifikat). Die Karte zeigt je nach Wahl die passende Anleitung.
- **Heartbeat-Token erzeugen** — einmalig sichtbar, gespeichert wird nur der Hash.
- **Kopierwerte** für den Wächter (Health-URL, Organisation, Name der
  Signatur-Regel) werden direkt angezeigt.
- **Aktivieren** ist gegen Fehlbedienung gesichert: es geht nur mit gewählter
  Variante *und* gesetztem Token — sonst liefe ein Wächter ins Leere.
- Ein Statusband zeigt, wann sich der Wächter zuletzt gemeldet hat, ob gerade ein
  Bypass aktiv ist und in welchem Zustand die Regel steht.

## v1.8.80 — 2026-09-06 — Zustellfehler-Warteschlange: automatischer Retry (Exchange-Kadenz)

Nach Verarbeitung/Entschlüsselung nicht zustellbare Post landet im Fallnetz (Grund
„Zustellfehler"). Bisher musste jede solche Mail von Hand erneut zugestellt werden;
jetzt versucht das Gateway die Zustellung **automatisch** erneut. Die Kadenz ist an
Exchanges eigenen Queue-Retry angelehnt (Transport service, Standardwerte):

- **4×** im Abstand von **1 Minute** (kurze Aussetzer),
- danach **6×** alle **5 Minuten**,
- danach alle **15 Minuten**,
- **Aufgabe nach 2 Tagen** — anders als Exchange wird dann **nicht** zugestellt und
  **nicht** gelöscht (das ist der Sinn des Fallnetzes): die automatischen Versuche
  enden, die Mail bleibt zur manuellen Zustellung sichtbar liegen.

Der Retry läuft im Hintergrund-Scheduler; jede Mail trägt ihren nächsten Versuch,
Versuchszähler und die Ablauffrist bei sich. Der „Zustellen"-Knopf löst weiterhin
jederzeit sofort aus. Erfolgreich zugestellte Mails verschwinden aus der Warteschlange.

Nebenbei in der Übersicht: die Kachel heißt jetzt **„Warteschlange"** statt „In Flight"
und schlüsselt auf (in Verarbeitung / im Wartungsmodus / wegen Zustellfehler); das
Zustellfehler-Banner nennt keine Annahme mehr über den Mailinhalt.

## v1.8.79 — 2026-09-06 — Warteschlange auch außerhalb des Wartungsmodus sichtbar

Nach Verarbeitung/Entschlüsselung unzustellbare Post landet in derselben
Warteschlange wie zurückgehaltene Wartungsmodus-Mails. Diese Warteschlange war in
der Oberfläche jedoch **nur bei aktivem Wartungsmodus** eingeblendet — Mails, die
wegen eines Zustellfehlers dort lagen, wuchsen bei ausgeschaltetem Wartungsmodus
**unsichtbar** an. Genau das darf ein Fallnetz nicht: sein Wirken muss sichtbar sein.

Behoben an drei Stellen:

- **Erweitert → Wartungsmodus:** Die Warteschlange erscheint jetzt, sobald Mails
  vorliegen (gleich welchen Grundes) oder der Wartungsmodus an ist — ihre
  Sichtbarkeit ist vom Schalter entkoppelt.
- **Übersicht:** Ein eigenes, wartungsmodus-unabhängiges **Zustellfehler-Banner**
  weist auf wartende Mails hin. Die „In Flight"-Kachel unterscheidet nun
  „im Wartungsmodus zurückgehalten" von „wegen Zustellfehler in der Warteschlange"
  — vorher wurde beides pauschal dem Wartungsmodus zugeschrieben.
- Der Tagesbericht führt die Zahl bereits (unverändert).

## v1.8.78 — 2026-09-06 — Bypass-Wächter: cron-Variante für einen eigenen Zweithost

Neben der Azure-Function gibt es den Wächter jetzt auch als **cron-Variante**
(`contrib/watchdog/`): ein PowerShell-Skript mit systemd-Timer für einen eigenen
zweiten Rechner — für Betreiber ohne Azure-Function-Dienst. Gleiche Aufgabe,
gleiche Grenzen: schaltet ausschließlich die **Signatur**-Regel (Enable/Disable),
löscht oder erstellt nie eine Regel, lässt die S/MIME-Regel unberührt, entprellt
über mehrere Fehlversuche.

Der Unterschied zur Azure-Variante liegt allein in der Anmeldung: Ohne Managed
Identity meldet sich der cron-Wächter per **Zertifikat** der Wächter-App an (mit
derselben minimalen Rolle „Transport Rules"). Das Zertifikat (`600`) ist der Preis
fürs Auskommen ohne Azure. Beide Varianten sind gleichwertig; die Auswahl steht in
`WATCHDOG_KIND` (`azure` | `cron`).

Wie die Azure-Variante bleibt alles **inert**, solange der Wächter nicht
eingerichtet und aktiviert ist.

## v1.8.77 — 2026-09-06 — Bypass-Wächter: externer Wächter-Dienst (Azure Function)

Der Bypass-Wächter bekommt seinen eigentlichen Dienst: eine **Azure Function**
(zeitgesteuert), die von außen die Gateway-`/health` überwacht und bei Ausfall die
**Signatur**-Transportregel abschaltet — ausgehende Signatur-Post läuft dann
unsigniert weiter, statt sich in Exchange zu stauen; bei Erholung schaltet er sie
wieder ein. Die **S/MIME-Regel bleibt immer an** (verschlüsselungsfähige Post
wartet bewusst). Er läuft bewusst **extern**, überlebt also den Ausfall des
Gateway-Hosts.

Sicher gehalten: Anmeldung an Exchange per **Managed Identity** (kein Geheimnis im
Wächter), mit der **minimalen** Rolle „Transport Rules" (kein Postfach-/Mail-/
Admin-Zugriff); er schaltet nur, löscht nie, fasst nur die Signatur-Regel an, und
ist entprellt (mehrere Fehlversuche, bevor der Bypass greift).

Dies liefert die **Artefakte** (Function-Code, Deploy-Skizze, Rollen-Setup) —
noch nichts wird deployt oder scharf geschaltet. Die cron-Variante für einen
eigenen Zweithost und die Auswahl in der Oberfläche folgen.

## v1.8.76 — 2026-09-06 — Least Privilege: App-Zugriffs-Gruppe automatisch pflegen; Speichern vereinheitlicht

**App-Zugriffs-Gruppe wird mitgepflegt.** Eine ApplicationAccessPolicy kann den
Postfachzugriff der App (Graph/IMAP) auf genau die Gateway-Postfächer beschränken;
sie stützt sich auf eine eigene Sicherheitsgruppe (`… - App Scope`). Damit die
nicht veraltet, wird ihre Mitgliedschaft jetzt bei jedem Speichern der Postfächer
automatisch abgeglichen — auf die aktiven Postfächer plus das Benachrichtigungs­
postfach. Ausfallsicher: die Gruppe wird nie geleert, solange die Beschränkung
greift (leere Gruppe = kein Zugriff), und die Policy wird nur bei befüllter Gruppe
angelegt. Standardmäßig aus (`APP_ACCESS_POLICY_ENABLED`); ohne die Umstellung
ändert sich nichts. Greift eine Beschränkung doch einmal daneben, geht keine Post
verloren — sie wartet im Zustell-Fallnetz.

**Postfach-Speichern vereinheitlicht.** Der zweite Knopf („Nur lokal speichern")
entfällt. Ein „Speichern" sichert jetzt immer lokal **und** aktualisiert die
Verteilerliste **und** die App-Zugriffs-Gruppe — kein Nebeneinander mehr, das man
verwechseln konnte. (Die lokale Sicherung erfolgt ohnehin zuerst; ist Exchange
kurz nicht erreichbar, ist der lokale Stand trotzdem gespeichert.)

## v1.8.75 — 2026-09-06 — Fallnetz: unzustellbare Post wird nicht mehr verloren

Kann eine Mail nach der Verarbeitung/Entschlüsselung endgültig nicht zugestellt
werden (z.B. IMAP-APPEND und Graph scheitern beide, oder der Smarthost ist nicht
erreichbar), wurde bisher ein Fehler geworfen — die bereits entschlüsselte Fassung
ging damit verloren. Jetzt landet sie stattdessen in der **Warteschlange** (Grund
„Zustellfehler"), dieselbe, die auch der Wartungsmodus nutzt. So geht keine Post
verloren; sie lässt sich in der Oberfläche prüfen und erneut zustellen.

Sichtbar gemacht (eine stille Warteschlange wäre wertlos): Anzahl in der
Betriebsübersicht, eine eigene Zeile im Tagesbericht, sobald etwas wartet, und in
der Warteschlangen-Tabelle eine Spalte „Grund". Ein **manueller** Zustellversuch,
der erneut scheitert, meldet ehrlich einen Fehler und lässt die Mail in der
Warteschlange (statt „OK" vorzutäuschen).

Nebennutzen: härtere Least-Privilege-Umstellungen (Postfach-Zugriff einschränken)
werden dadurch abgesichert — trifft eine Einschränkung versehentlich ein
benötigtes Postfach, wartet die Post, statt verloren zu gehen.

## v1.8.74 — 2026-09-05 — Werkzeug: Spiegelprüfung gegen das EXO SMTP Relay

Das SMTP-Relay lebt seit v0.2.0 als eigener Dienst im Repository
`azitc-ac/exo-smtp-relay` (öffentlich). Zehn Dateien sind dort geprüfte Kopien
aus dem Gateway (`smtp_relay.py`, `relay_hosts.py`, `secure_io.py`, `common.js`
u.a.). `tools/driftcheck.py` vergleicht sie jetzt auch in dieser Richtung
(`--relay PFAD`, Vorgabe `../exo-smtp-relay`); die Liste, WAS gespiegelt ist,
liest es aus dem Relay-Baum, damit es nur eine Quelle gibt. Die CI checkt das
Relay-Repo aus und prüft mit — so fällt eine Änderung am Relay-Kern beim
nächsten Gateway-Lauf auf, nicht erst, wenn jemand beide Klone nebeneinanderlegt.
Die Gegenrichtung (Gateway ändert eine Regel) prüft das Relay nächtlich und
öffnet dort einen PR. Kein Produktcode geändert.

## v1.8.73 — 2026-09-05 — SMTP-Reinject: veraltete DKIM-/ARC-Signaturen entfernen (Zustellbarkeit)

Im SMTP-Reinject-Modus läuft bearbeitete Post zur Rückeinspeisung erneut durch
Exchange, das beim endgültigen Ausgang neu DKIM-/ARC-signiert. Die **vor** dem
Gateway gesetzte DKIM-Signatur passt nach dem Einfügen der Signatur/dem Umbau des
Textkörpers aber nicht mehr — sie blieb als **fehlschlagende** Signatur an der
Mail kleben („body hash did not verify"), und die ARC-Kette brach (`cv=fail`).
Bei strengen Empfängern (z.B. Gmail) drückt das die Zustellbarkeit bis in den
Spam-Ordner.

Vor dem SMTP-Reinject werden die veralteten `DKIM-Signature`- und `ARC-*`-Kopf­
zeilen jetzt entfernt; Exchange setzt beim finalen Ausgang genau eine gültige
Signatur. Das Entfernen erfolgt **byte-genau nur im Kopf** — der Textkörper bleibt
unangetastet, damit eine S/MIME-Signatur (die den Inhalt deckt) intakt bleibt.

Betrifft nur `REINJECT_MODE=smtp`. Der `imap`-Weg (Rückeinspeisung per Graph)
war nie betroffen — er erzeugt ohnehin genau eine gültige Signatur.

## v1.8.72 — 2026-09-05 — Regel-Split: Ein-Element-Mitgliederliste brach die Einrichtung ab

Beim Aktivieren der getrennten Route (v1.8.70) brach die Einrichtung mit „The
property 'Count' cannot be found" ab, sobald ein Weg **genau ein** Postfach hatte:
Eine PowerShell-Hilfsfunktion, die eine Liste zurückgibt, wird beim Zuweisen an
eine Variable im Ein-Element-Fall zu einem Einzelwert entpackt — der spätere
Zugriff auf `.Count` schlägt dann fehl. Behoben, indem die Zuweisung die Liste
erzwingt (dieselbe Falle, die im DG-Update-Skript bereits vermerkt war).

Betrifft nur die (opt-in, standardmäßig ausgeschaltete) Regeltrennung.

## v1.8.71 — 2026-09-05 — IMAP-Zugriff nur noch auf aktive Postfächer (Least Privilege)

Für den IMAP-Modus (Rückeinspeisung per IMAP APPEND) registriert das Setup einen
Dienstprinzipal und erteilt ihm Postfachzugriff (FullAccess). Bisher wurde dieser
Zugriff **tenantweit auf alle** Benutzerpostfächer erteilt — deutlich mehr als
nötig. Jetzt bekommt der Dienstprinzipal FullAccess nur noch auf die **aktiven**
Postfächer (die, die das Gateway tatsächlich verarbeitet); neue Postfächer werden
beim Aktivieren einzeln ergänzt (unverändert).

Betrifft nur den IMAP-Modus. Bereits erteilte, zu weit gehende Berechtigungen
werden dabei nicht automatisch entzogen — sie können bei Bedarf manuell entfernt
werden.

## v1.8.70 — 2026-09-05 — Getrennte Signatur-/S-MIME-Route (opt-in, Ausfall-Bypass)

Aufbauend auf der Grundlage aus v1.8.69: Ist die Trennung aktiviert, pflegt das
Gateway zwei Routing-Wege statt einem — einen **Signatur-Weg** (Regel + Liste der
reinen Signatur-Postfächer) und einen **S/MIME-Weg** (Regel + Liste der
verschlüsselungsfähigen Postfächer). Ein externer Wächter darf im Ausfall nur den
Signatur-Weg abschalten: dessen Post läuft dann unsigniert weiter, während
verschlüsselungsfähige Post bewusst in der Warteschlange bleibt (sie könnte
verschlüsselt gehören und darf nie unverschlüsselt hinaus). Sie geht nicht
verloren — Exchange stellt sie zu, sobald das Gateway zurück ist.

Beide Wege folgen denselben Ausfallsicherungen wie die Einzelregel: Das
Verteilerlisten-Gate ist immer gesetzt (nie geleert), eine Regel ist genau dann
aktiv, wenn ihre Liste Mitglieder hat, keine empfängerbezogene Bedingung.

**Vorgabe: aus.** Bestehende Installationen bleiben unverändert (eine Regel). Die
Trennung wird ausdrücklich aktiviert; der bestehende Weg bleibt dabei der
Signatur-Weg, neu kommt nur der S/MIME-Weg dazu.

## v1.8.69 — 2026-09-05 — Grundlage für getrennte Signatur-/S-MIME-Route (inaktiv)

Vorbereitung für einen Ausfall-Bypass: Fällt das Gateway aus, soll reine
Signatur-Post unsigniert weiterlaufen können, während verschlüsselungsfähige Post
bewusst in der Warteschlange bleibt (sie darf nie unverschlüsselt hinaus). Dazu
wird die eine Routing-Regel künftig in zwei Wege getrennt — einen Signatur-Weg
(im Ausfall abschaltbar) und einen S/MIME-Weg (bleibt bestehen).

Dieser Schritt liefert nur die Grundlage: die Zuordnung der Postfächer (nach
S/MIME-Fähigkeit) und die Namensgebung, mit Tests. Es wird noch **nichts**
aufgeteilt und keine Transportregel geändert — das folgt als eigener, ausdrücklich
zu aktivierender Schritt.

## v1.8.68 — 2026-09-04 — Update: Compose-Variante des Hosts erkennen (v2/v1)

Der Update-Watcher läuft als root und rief fest `docker compose` (v2) auf. Ist das
Compose-v2-Plugin nur **nutzer-lokal** installiert (`~/.docker/cli-plugins`), fehlt es
für root — der Rebuild-Schritt eines Updates brach dann mit „unknown shorthand flag:
'd' in -d" ab, obwohl `docker compose` im Login des Betreibers funktioniert (weshalb die
Erstinstallation lief). Der Git-Teil des Updates lief bereits durch; nur das Neubauen scheiterte.

Der Watcher ermittelt jetzt die vorhandene Compose-Variante — `docker compose` (v2)
bevorzugt, sonst `docker-compose` (v1), sonst eine sichtbare Warnung — und nutzt sie
sowohl für den Neustart als auch für den Rebuild. Wer bereits eine betroffene
Installation hat: den Watcher-Dienst nach dem Update einmal neu starten, damit die neue
Fassung greift.

## v1.8.67 — 2026-09-04 — Werkzeug: Soll-Abgleich der Tenant-Konfiguration

Ein neues, read-only arbeitendes Werkzeug vergleicht die Exchange-/Azure-Konfiguration,
auf die ein Gateway angewiesen ist (Transportregeln, Connectoren, Verteilerlisten,
RemoteDomain), gegen einen ausformulierten Soll-Zustand und meldet jede Abweichung —
etwa eine aktive Routing-Regel ohne ihre Absender-Verteilerlisten-Bedingung, eine
verbotene empfängerbezogene Bedingung, oder übrig gebliebene Test-Mode-Connectoren.

Der Soll ist dreistufig gefasst: feste Invarianten, aus wenigen Eingaben abgeleitete
Werte (z.B. Smarthost aus dem Hostnamen) und der kleine Rest echter Betreiber-Eingaben.
Die Vergleichslogik ist durch Tests abgedeckt und läuft ohne Tenant — sie fängt
Konfigurations-Fehlzustände, die in einem laufenden, befüllten Tenant nicht auffallen,
weil sie nur bei einer frischen Einrichtung entstehen.

Die Absender-Bedingung „nur Mitglieder der Verteilerliste" (`FromMemberOf`) ist
jetzt von Anfang an fester Bestandteil der Transportregel — nicht mehr etwas, das
ein späterer Schritt nachreicht. Das Connector-Setup legt die (zunächst leere)
Verteilerliste vor der Regel an und erzeugt die Regel direkt mit dieser Bedingung;
eine leere Liste matcht niemanden. Damit gibt es keinen Moment, in dem die Regel
ohne die Bedingung existiert.

Ergänzend stellt ein erneuter Setup-Lauf die Bedingung auch dann wieder her, wenn
sie einer bestehenden Regel abhandengekommen ist (das konnte durch das in v1.8.65
behobene Leeren der Bedingung bei „keine aktiven Postfächer" geschehen). Wer eine
Regel ohne die Verteilerlisten-Bedingung vorfindet, löst den Connector-Setup-Schritt
erneut aus.

## v1.8.65 — 2026-09-04 — Setup: Transportregel-Gate ausfallsicher, Passwortänderung im Assistenten

**Die Gateway-Transportregel wird nie mehr ungefiltert aktiv.** Die Regel „Route
via …" entstand beim Connector-Schritt sofort aktiv, ihr Absender-Gate (die
Verteilerliste der aktiven Postfächer, `FromMemberOf`) wurde aber erst in einem
späteren Schritt gesetzt — beim Einrichten der Postfächer. In der Zwischenzeit
hatte die Regel als einzige Bedingung „interner Absender" und leitete damit
**jede** interne Mail durch das noch nicht fertig konfigurierte Gateway; konnte
es nicht zustellen, blieb die Post liegen. Verschärfend leerte der Fall „keine
aktiven Postfächer" das Gate (`FromMemberOf` entfernt) — was die Regel für
**alle** öffnete statt sie zu schließen.

Jetzt: Die Regel wird **deaktiviert** angelegt und erst aktiviert, wenn es aktive
Postfächer gibt. Das Gate zeigt **immer** auf die Verteilerliste und wird nie
geleert; ohne aktive Postfächer zeigt es auf die leere Liste (matcht niemanden)
und die Regel bleibt deaktiviert. Eine bereits aktive Regel behält ihren Zustand
bei einem erneuten Setup-Lauf. Wer eine Installation aus einer betroffenen
Fassung hat: Setup-Schritt für die Postfächer erneut auslösen — er setzt das Gate
korrekt und aktiviert die Regel nur bei vorhandenen Postfächern.

**Passwortänderung im Ersteinrichtungs-Assistenten.** Das Formular „erneut
ändern" fragte das aktuelle Passwort nicht ab, obwohl der Server es verlangt,
sobald bereits ein Passwort gesetzt ist — die Änderung schlug dann fehl. Das
Formular hat jetzt ein Feld für das aktuelle Passwort.

## v1.8.64 — 2026-09-04 — Setup: Transportregel ohne empfängerbezogene Bedingung

Das Connector-Setup legte die Gateway-Transportregel mit einer empfängerbezogenen
Bedingung an (nur Post an externe Empfänger). Das ist bei Mehr-Empfänger-Mails
falsch: Exchange spaltet solche Mails im Categorizer auf (Bifurkation), und eine
Empfänger-Bedingung lässt die interne Teilkopie am Gateway vorbei — sie wird
unsigniert direkt zugestellt, während die externe Teilkopie signiert wird. Das
Absender-Gate ist stattdessen „interner Absender" plus die Mitgliederliste der
aktiven Postfächer; über welche Empfänger die Mail geht, entscheidet das Gateway
selbst.

Neu angelegte Regeln tragen die Bedingung nicht mehr. Ein erneuter Setup-Lauf
entfernt sie auch aus einer bereits bestehenden Regel. Betroffen waren nur
Installationen, deren Regel über diesen Setup-Schritt entstand; produktiv
laufende Regeln ohne die Bedingung bleiben unverändert.

## v1.8.63 — 2026-09-03 — Lieferkette: PowerShell-Tarball mit Prüfsumme

Der PowerShell-Tarball wurde beim Image-Build bisher ohne Integritätsprüfung
geladen. Er wird jetzt gegen die offizielle SHA256 (je Architektur, amd64/arm64)
geprüft — ein manipulierter oder beschädigter Download bricht den Build ab. Das
Base-Image war bereits per Digest gepinnt. Beim Anheben der PowerShell-Version
sind beide Hashes mitzuziehen (Hinweis im Dockerfile).

## v1.8.62 — 2026-09-03 — THREAT_MODEL.md: Vertrauensgrenzen dokumentiert

Ein Threat Model beschreibt die Vertrauensgrenzen (Port 25/80/443, Container↔Host,
Gateway↔Azure), die durchgesetzten Schutzmaßnahmen und — ehrlich getrennt — die
verbleibenden Annahmen und Restrisiken (u.a. Schlüsselpasswort neben den
Schlüsseln, unsignierte Lieferkette, CSP nur berichtend, Single Point of Failure,
tenantweite Graph-Rechte). Von SECURITY.md verlinkt.

## v1.8.61 — 2026-09-03 — README: Datenspeicherung & Aufbewahrung

Ein neuer Abschnitt beschreibt, welche Daten das Gateway speichert und wie lange:
Audit-Log (inkl. Betreffzeile, keine Mailinhalte, Vorgabe 30 Tage), Betriebslog,
das verschlüsselte Secure Message Portal (Vorgabe 14 Tage) und die IP-Angaben des
SMTP-Relays. Rein beschreibend, gegen den Code geprüft — hilft Betreibern bei der
eigenen Datenschutz-Einordnung.

## v1.8.60 — 2026-09-03 — SECURITY.md: Meldeweg für Sicherheitslücken

Eine `SECURITY.md` benennt den vertraulichen Meldeweg für Sicherheitsprobleme
(E-Mail statt öffentlichem Issue), die unterstützten Versionen und den Umgang mit
Meldungen (erst Fix, dann Text; keine Betreiber-Interna). Nebenbei ein veralteter
Kommentar in `requirements.lock` entschärft (feste Testzahl entfernt).

## v1.8.59 — 2026-09-03 — Ausfallsicherung: unabhängige Regelzustand-Prüfung

Ergänzt die Ausfallsicherung um eine **eigene, nur lesende** Kontrolle: Ist der
Bypass-Wächter eingerichtet, prüft das Gateway einmal täglich in Exchange Online,
ob die Signatur-Transportregel aktiv ist (`Get-TransportRule`). Ist sie
abgeschaltet, erscheint das Banner „Ausfallsicherung aktiv — Post geht ohne
Signatur" auch dann, wenn der Wächter selbst nicht mehr läuft.

Die Prüfung ändert in Exchange nichts (read-only) und läuft nur, wenn der
Wächter eingerichtet ist — Gateways ohne diese Funktion machen keinen
zusätzlichen Exchange-Aufruf.

Die in v1.8.57 ergänzte `smtp_listener`-Prüfung öffnete bei jedem `/health`-Aufruf
eine Verbindung auf `127.0.0.1:25`. Das bremste den Web-Server, solange der
Listener aus war, und erzeugte im SMTP-Log bei jedem Aufruf eine Leerverbindung.
Der Zustand wird jetzt direkt am laufenden Listener abgelesen (kein
Verbindungsaufbau). Am `/health`-Inhalt ändert sich nichts; ein Überwachungs-
dienst braucht weiterhin nur HTTPS (`GET /health`), nie Port 25.

Grundlage für einen späteren Failover: Fällt das Gateway aus, soll ausgehende
Post nicht in der Warteschlange hängen, sondern (unsigniert) zugestellt werden —
ein externer Wächter schaltet dazu die Signatur-Transportregel ab und wieder an.
Dieser Schritt liefert nur die **Gateway-Seite** dafür; der Wächter selbst und
der Einrichtungsschritt folgen.

- **`/health` sagt jetzt mehr:** zusätzlich `smtp_listener` (aktive Probe auf
  Port 25), `graph_token` (aus dem Cache, ohne Netzaufruf), `reinject_mode` und
  `version`. Bindet der SMTP-Listener nicht, antwortet `/health` mit `503`/
  `degraded` — so muss ein Wächter nicht in den Rumpf schauen. Ein fehlendes
  Graph-Token macht `/health` bewusst **nicht** ungesund (das ist ein
  Konfigurationsfehler, kein Mailstau).
- **Heartbeat-Kanal:** `POST /api/watchdog/heartbeat` (eigenes Token im
  Kopffeld) nimmt den Zustand des Wächters entgegen; `GET /api/watchdog/status`
  und `POST /api/watchdog/token/rotate` (beide nur für die Verwaltung) für
  Anzeige und Token-Wechsel. Der wechselnde Zustand liegt in
  `data/watchdog_state.json`, nicht in der Konfiguration.
- **Sichtbarkeit:** Meldet der Wächter einen aktiven Bypass, erscheint auf jeder
  Seite ein rotes Banner „Ausfallsicherung aktiv — Post geht ohne Signatur".
  Ein Selbsttest warnt, wenn ein eingerichteter Wächter sich länger nicht
  gemeldet hat.

Noch nicht enthalten: die Aufteilung der Transportregel (Signaturen vs. S/MIME),
der Einrichtungsschritt und der Wächter-Code selbst.

Ein Schalter „Selbsterstellte Client-Signaturen entfernen" steuerte bisher zwei
verschieden riskante Dinge zugleich: das sichere Entfernen der
Outlook-Mobile-Signatur (an bekannten Kennungen) und eine experimentelle
Heuristik für Outlook-Desktop, die im Einzelfall danebengreifen kann. Sein
Vorgabewert war „an", während der UI-Text seit v1.4.91 „im Zweifel deaktiviert
lassen" empfahl — Vorgabe und Empfehlung widersprachen sich.

Jetzt zwei getrennte Schalter:
- **Outlook-Mobile-Signatur entfernen** — Vorgabe **an**, ohne Warnhinweis (sicher).
- **Selbsterstellte Desktop-Signaturen entfernen (experimentell)** — Vorgabe
  **aus**; Warnhinweis und Erkennungs-Schwellenwert erscheinen nur, wenn er an ist.

Beim Update wird der bisherige Wert übernommen: Wer die Entfernung bewusst
gespeichert hatte, behält die Desktop-Heuristik; alle anderen bekommen die neue,
vorsichtige Vorgabe (Mobile an, Desktop aus). Das Entfernen einer *eigenen*,
früher vom Gateway gesetzten Signatur hängt weiterhin an keinem der Schalter.

## v1.8.55 — 2026-09-03 — Sicherheit: Web-UI-Härtung (Header, Herkunft, Anmeldebremse)

Drei Härtungen der Weboberfläche. **Zu tun: aktualisieren** — alle greifen
automatisch, keine Konfigurationsänderung nötig.

- **Sicherheits-Header** auf allen Antworten: `X-Content-Type-Options: nosniff`,
  `Referrer-Policy`, `X-Frame-Options: DENY` (Schutz gegen Clickjacking) und —
  über HTTPS — `Strict-Transport-Security`. Dazu eine `Content-Security-Policy`
  vorerst nur **berichtend** (`…-Report-Only`), damit nichts bricht. Die
  Add-in-Seiten (`/addin/…`) bleiben bewusst ohne Frame-Verbot, da Outlook sie
  in einem Rahmen lädt.

- **Herkunftsprüfung gegen CSRF.** Verändernde Anfragen (POST/PUT/PATCH/DELETE)
  werden abgewiesen, wenn ihre Herkunft (`Origin`/`Referer`) nicht zur eigenen
  Adresse passt. Das Outlook-Add-in (Kennung im Kopffeld statt Cookie) und die
  Anmeldewege bleiben ausgenommen.

- **Anmeldebremse.** Nach mehreren Fehlversuchen greift eine zunehmende
  Verzögerung — je Quell-IP und je Benutzername, für die örtliche Anmeldung wie
  für den HTTP-Basic-Notzugang. Fehlversuche werden protokolliert. Der
  Notzugang bleibt erreichbar; er lässt sich nur nicht mehr im Sekundentakt
  durchprobieren.

## v1.8.54 — 2026-09-03 — Sicherheit: Weiterleitung fremder Tenants unterbunden

Der SMTP-Listener nimmt Verbindungen aus Microsofts Exchange-Online-Adressbereichen
an — die sich **alle** Microsoft-365-Tenants teilen. Post, deren Absender nicht als
verarbeitetes Postfach konfiguriert ist, wurde bisher unverändert weitergeleitet
(im Vorgabemodus an den Smarthost hinaus). Ein fremder Tenant hätte darüber — mit
einem Connector auf den Hostnamen des Gateways — Post unter der Reputation des
eigenen Tenants versenden können.

Neu prüft das Gateway bei Post aus diesem Adressraum die von Exchange gesetzte
Tenant-Kennung (`X-MS-Exchange-CrossTenant-Id`) gegen die eigene `TENANT_ID` und
weist Fremde mit `554` ab. Freigegebene Relay-Geräte im eigenen Netz sind
ausgenommen. Fehlt die eigene `TENANT_ID` oder die Kennung im Kopf, wird die Post
angenommen und sichtbar protokolliert (statt still zu blockieren). Die Prüfung ist
Vorgabe an und nur in der Konfigurationsdatei abschaltbar (`RELAY_TENANT_CHECK`),
etwa für ein bewusst mehrmandantiges Relay.

Zu tun: aktualisieren; auf einem korrekt eingerichteten Gateway ist keine
Konfigurationsänderung nötig.

## v1.8.53 — 2026-09-03 — Sicherheit: Rollen-Kopffeld und ACME-Pfad gehärtet

Zwei Sicherheitskorrekturen. **Zu tun: aktualisieren** — beide greifen
automatisch, keine Konfigurationsänderung nötig.

- **Rechteausweitung über das Sitzungs-Kopffeld geschlossen.** Die Anmeldung
  akzeptiert das signierte Sitzungsmerkmal auch aus dem Kopffeld
  `X-Addin-Session` (für das Outlook-Add-in). Die Rollenprüfung las es jedoch nur
  aus dem Cookie und wertete ein fehlendes Cookie als Verwaltung — ein Bearbeiter,
  der sein Token als Kopffeld ohne Cookie schickte, erhielt so Verwaltungsrechte.
  Rolle und Kennung stammen jetzt aus derselben Quelle; ein Bearbeiter bleibt
  Bearbeiter, unabhängig vom Anmeldeweg.

- **Pfad-Ausbruch im ACME-Challenge-Handler (Port 80) geschlossen.** Der
  HTTP-Server für die Let's-Encrypt-Prüfung löste `..` im angefragten Pfad nicht
  auf; über `/.well-known/acme-challenge/…` liessen sich dadurch Dateien
  ausserhalb des Challenge-Verzeichnisses lesen. Der Handler liefert jetzt
  ausschliesslich Dateien innerhalb dieses Verzeichnisses aus.

## v1.8.52 — 2026-09-02 — Einrichtungs-Assistent: klarere Reihenfolge und Marker

Mehrere UX-Verbesserungen am Setup-Assistenten:

- **TLS-Schritt bei vorhandenem Zertifikat entschärft.** Läuft HTTPS bereits,
  stand der „Zertifikat erneuern"-Weg aufgeklappt und als Hauptaktion da — das
  verleitete zu einer unnötigen Neuausstellung (zählt auf das Let's-Encrypt-Limit
  von 5 pro Domain und Woche). Jetzt erscheint prominent „✓ Zertifikat aktiv —
  Erneuerung läuft automatisch, nichts zu tun"; die Bezugswege sind eingeklappt
  und der Erneuern-Knopf ist eine Nebenaktion.

- **S/MIME-Schritt direkt hinter seine Aktivierung gerückt.** Der Haken „S/MIME
  aktivieren" setzte nur ein Flag; der eigentliche Regel-Schritt lag weit unten
  und wurde übersehen. Er steht jetzt unmittelbar nach „Modus & Funktionen" und
  „Gateway-Name" (sein Knopf bleibt bis zum EXO-Connector deaktiviert), und der
  Haken verlinkt direkt dorthin.

- **Nummerierung vereinheitlicht.** Zwischenschritte trugen verwirrende
  Dezimalnummern (2.1, 3.1); sie sind jetzt wie die übrigen Einschübe als Tag
  ausgezeichnet („TLS", „Name").

- **Auth-Zertifikat-Marker entschärft.** Der grüne „Vorhanden — Setup kann
  fortgesetzt werden"-Kasten suggerierte einen abgeschlossenen Schritt; jetzt ein
  dezenter Inline-Haken.

- **Update-Watcher-Anleitung ohne feste Pfad-Annahmen.** Der manuelle
  systemd-Block nannte feste Pfade/Benutzer, die auf einem selbst gehosteten Host
  ins Leere liefen. Er entfällt zugunsten des Hinweises, dass der Installer Pfad
  und Benutzer selbst erkennt.

## v1.8.51 — 2026-09-02 — Standard-Login einheitlich `admin/admin`

Der Erst-Login war uneinheitlich: `admin/admin` bei manueller Installation, aber
`admin/changeme` auf VMs, die `azure-vm-setup.ps1` anlegte (das Skript schrieb den
Platzhalter `changeme` in die `.env`). Das Skript setzt kein Passwort mehr —
damit greift überall der einheitliche Standard `admin/admin`, und die
Oberfläche nennt nur noch `admin`.

Der erzwungene Passwortwechsel beim ersten Anmelden bleibt. Bestehende VMs, die
noch `changeme` tragen, werden weiterhin zum Wechsel aufgefordert.

Vier Erst-Install-Probleme bei manueller Linux-Installation (`docker compose`,
ohne Azure-Skript) — zwei blockierten die Erstinbetriebnahme.

- **Anmeldung nach frischem Start (kritisch).** `docker-compose.yml` reicht
  `WEBUI_PASSWORD` als gesetzt-aber-leer weiter (`${WEBUI_PASSWORD:-}`); die
  Auswertung nahm das als leeres Passwort statt als „nicht gesetzt" und
  akzeptierte deshalb nur ein leeres Passwort — das dokumentierte `admin/admin`
  scheiterte. Ein leerer Wert gilt jetzt als „nicht gesetzt": `admin/admin`
  greift auf einem frischen Gateway, ein leeres Passwort wird nie akzeptiert.
  Nach dem ersten Anmelden erzwingt der Assistent ohnehin ein eigenes Passwort.

- **Container-Start (kritisch).** Die Verzeichnisse `/app/data` und `/app/certs`
  entstanden im Image als root und waren für den Dienst-Benutzer (UID 1000) nicht
  beschreibbar → `PermissionError`, Start-Schleife. Sie werden jetzt vor dem
  Rechtewechsel angelegt und gehören dem Dienst-Benutzer. Bei Bind-Mounts müssen
  die Host-Ordner weiterhin ihm gehören — der Schnellstart nennt den `chown`.

- **Setup-Zugang.** Die Setup-Seite wurde auf einem noch nicht abgesicherten
  Gateway anonym ausgeliefert, während jedes Speichern eine Anmeldung verlangte —
  ein editierbarer, aber beim Sichern scheiternder Assistent. Nicht Angemeldete
  werden jetzt zur Anmeldung geleitet; nach einem Passwortwechsel wird die
  Sitzung beendet (Neu-Anmeldung mit dem neuen Passwort). Der irreführende
  „Einrichtung"-Verweis auf der Anmeldeseite entfällt.

- **Erststart-Meldung.** `docker compose up` ohne `--build` versuchte zunächst,
  ein nicht vorhandenes Registry-Image zu ziehen („pull access denied"), bevor es
  lokal baute. Der Schnellstart nutzt jetzt `--build`.

## v1.8.49 — 2026-09-01 — TLS: Erneuerung sichtbar am HTTP-Weg, Advanced-Dublette raus

Der doppelte Abschnitt „TLS / Let's Encrypt" unter Einstellungen → Erweitert ist
entfernt; die Zertifikatsverwaltung liegt vollständig im Einrichtungs-Assistenten
(Schritt „TLS-Zertifikat").

Die automatische Erneuerung des Let's-Encrypt-Zertifikats gab es bereits, sie war
aber unsichtbar und immer an. Sie ist jetzt am HTTP-Weg des Assistenten sichtbar
und steuerbar: Schalter „Automatisch erneuern" (Vorgabe an) samt Tagesschwelle
(Vorgabe **14** Tage vor Ablauf, bisher 7). Ist der Schalter aus, erneuert der
Dienst nicht selbst, meldet aber den nahenden Ablauf. Erneuert wird nur der
HTTP-Weg — DNS-01 und PFX-Import bleiben manuell. Nach einer Erneuerung ist ein
Neustart nötig, damit das neue Zertifikat ausgeliefert wird; darauf weist eine
Benachrichtigung hin.

Die Tagesschwelle wanderte dabei aus Einstellungen → Benachrichtigungen an den
HTTP-Weg — eine Stelle statt zwei.

## v1.8.48 — 2026-09-01 — Menüpunkt SMTP-Relay nur bei aktivem Feature

Der Menüpunkt „SMTP-Relay" erschien immer, auch wenn der Relay-Weg gar nicht
eingeschaltet war. Er wird jetzt nur angezeigt, wenn `SMTP_RELAY_ENABLED` gesetzt
ist. Eingeschaltet wird der Relay-Weg weiterhin im Einrichtungs-Assistenten, der
unabhängig davon erreichbar bleibt — es entsteht also keine Sackgasse.

## v1.8.47 — 2026-09-01 — Setup: Migrations-Hinweis nur auf frischem Gateway

Der Hinweis „Du migrierst dieses Gateway auf einen neuen Server und hast ein
Backup?" erschien auf der Setup-Seite unabhängig vom Zustand — auch auf einem
längst eingerichteten, laufenden Gateway. „Ohne Backup starten" änderte zudem nur
die Anzeige, ohne die Wahl zu merken, sodass der Hinweis bei jedem Neuladen
zurückkam. Auf einem konfigurierten Gateway ist es überdies fehl am Platz, das
Einspielen eines Backups anzubieten, das die laufende Konfiguration überschreibt.

Der Hinweis erscheint jetzt nur noch, solange die Kernkonfiguration (Tenant, App,
Domain, Secret) fehlt — also auf einem frischen Gateway. Die Wahl „Ohne Backup
starten" wird gemerkt und kehrt nach dem Wegklicken nicht wieder.

## v1.8.46 — 2026-08-31 — README: First-Run-Schritt präzisiert

Der Schnellstart-Schritt zum ersten Zertifikat beschrieb nur Let's Encrypt und
sagte dabei „validiert via DNS" — das ist die HTTP-01-Prüfung über Port 80, nicht
DNS. Der Schritt nennt jetzt korrekt alle drei Wege des Wizards: HTTP-01 (Port 80
von außen), DNS-01 (TXT-Record, kein eingehender Port) und PFX-Import, jeweils mit
ihren tatsächlichen Voraussetzungen.

## v1.8.45 — 2026-08-31 — README: Abschnitt „Betrieb on-prem"

Für Betreiber, die das Gateway auf eigener Hardware/VM statt in Azure betreiben,
ein eigener README-Abschnitt mit den on-prem-spezifischen Punkten: Docker-/
Compose-Installation samt Debian-12-vs-13-Unterschied (`docker-compose` mit vs.
`docker compose` ohne Bindestrich), das Setzen der Bind-Mount-Rechte auf
UID 1000 (sonst Start-Crash, weil Docker fehlende Ordner als root anlegt),
Zertifikat ohne offenen Port 80 (DNS-01 oder PFX-Import), Split-Horizon-DNS,
`smtp`-Modus lokal nutzbar sowie — mangels Azure Key Vault — die Verschlüsselung
ruhender S/MIME-Schlüssel per Passwort. Der Schnellstart verweist beim First-Run
zusätzlich auf DNS-01/PFX für Hosts ohne von außen offenen Port 80.

**Menüführung.** Ersteinrichtung und Setup-Assistent zeigen die drei TLS-Wege
jetzt einheitlich als aufklappbare Kästen unter der Frage „Wo soll das
TLS-Zertifikat herkommen?". Weg 1 ist standardmäßig offen und heißt „Let's
Encrypt über HTTP"; nach einer Aktion klappt der zuletzt benutzte Weg auf.

**PFX-Hostnameprüfung übergehbar.** Der Abgleich folgt RFC 6125: ein Wildcard
`*.example.com` deckt genau eine Ebene ab (`a.example.com`, nicht
`a.b.example.com`) — dieselbe Regel, nach der ein Browser das Zertifikat später
akzeptiert. Passt das importierte Zertifikat nicht zum Hostnamen, wird der
Import weiterhin abgelehnt und der Grund genannt. Neu: die Option „Prüfung
übergehen" importiert bewusst trotzdem — für Betreiber, die den Namen anders
auflösen (Zugriff hinter einem Proxy oder per IP). Die Nichtübereinstimmung
wird dann als Warnung angezeigt statt als Fehler.

Die neuen TLS-Wege aus v1.8.41 (PFX-Import, Let's Encrypt DNS-01) standen bisher
nur im Setup-Assistenten — den man erst nach dem ersten Zertifikat über HTTPS
erreicht. Die **Ersteinrichtungs-Seite** (Port 80, bevor ein Zertifikat
existiert) kannte weiterhin nur Let's Encrypt HTTP-01. Damit lief ein Betreiber,
der Port 80 nicht öffnen will und noch kein Zertifikat hat, genau dort in eine
Sackgasse, wo die Alternativen am wichtigsten sind.

Die Ersteinrichtung zeigt jetzt dieselben drei Wege:

- **Let's Encrypt (HTTP)** — wie bisher, Port 80 öffentlich erreichbar.
- **Vorhandenes Zertifikat importieren (PFX/PKCS#12)** — wird gegen den
  angegebenen Hostnamen geprüft; der private Schlüssel landet mit Rechten 600.
- **Let's Encrypt DNS-01 (manuell)** — zeigt den zu setzenden TXT-Record und
  stellt nach dessen Eintrag ohne eingehenden Port aus. ⚠️ Die Erneuerung
  (~alle 90 Tage) ist auf diesem Weg manuell zu wiederholen.

Nach erfolgreichem Import/Ausstellen startet der Dienst wie gewohnt automatisch
neu und läuft danach über HTTPS.

`docker-compose.yml` nannte Service, Image und Container noch
`signature-service` bzw. `exo-signature-service` — im `docker compose ps` stand
so „service", obwohl das Produkt „Gateway" heißt. Vereinheitlicht auf
`signature-gateway` / `exo-signature-gateway`; das Health-Feld und die
Hilfetexte ziehen nach.

Für bestehende Installationen ändert das den Containernamen. Beim Aktualisieren
den alten Container einmalig entfernen, damit die Ports frei werden:

```
docker compose down
docker compose up -d --build
```

Der reguläre Update-Weg (Web-UI bzw. Host-Watcher) läuft über
`docker compose` aus dem Repo-Verzeichnis und ist vom Namen unabhängig.

## v1.8.41 — 2026-08-31 — TLS-Zertifikat: PFX-Import und DNS-01 als Alternativen

Bisher kam das TLS-Zertifikat nur über Let's Encrypt HTTP-01 (Port 80). Für
Betreiber, die Port 80 nicht öffnen wollen, gibt es im Setup-Assistenten
(Schritt 2.1) jetzt zwei Alternativen:

- **Vorhandenes Zertifikat importieren (PFX/PKCS#12)** — auch Wildcard oder
  interne CA. Das Zertifikat wird gegen den konfigurierten Hostnamen geprüft;
  `key.pem` wird mit Rechten 600 abgelegt.
- **Let's Encrypt DNS-01 (manuell)** — der Assistent zeigt den zu setzenden
  TXT-Record, nach dem Eintrag wird ohne eingehenden Port ausgestellt.
  ⚠️ Die Erneuerung (~alle 90 Tage) muss auf diesem Weg manuell wiederholt
  werden (Staging-Option zum Testen vorhanden).

## v1.8.40 — 2026-08-31 — README: Produktname & Einleitung

- Produktname durchgängig **„EXO Signature Gateway"** (Fließtext und
  Flow-Diagramm). Fachbegriffe bleiben: „Service Principal", „Self-Service" und
  der Lizenztext.
- Einleitung um **S/MIME-Signatur/-Verschlüsselung** und **SMTP-Relay** (Ersatz
  für einen lokalen Exchange-Server) ergänzt; der überflüssige Schlusssatz
  entfällt.

## v1.8.39 — 2026-08-31 — Repo-Wurzel aufgeräumt

Weniger Dateien im Repo-Stammverzeichnis (übersichtlichere GitHub-Startseite):

- `package.json` / `package-lock.json` (nur `acorn` für den JS-Prüfer
  `jsscopecheck`) nach `tools/` verschoben; die CI führt `npm ci` dort aus.
- `.env.example` entfernt — Einstellungen werden in der Oberfläche gepflegt, und
  `docker-compose.yml` nutzt `${VAR:-Vorgabe}` und kommt ohne `.env` aus.

## v1.8.38 — 2026-08-31 — Repository umbenannt: EXO-Signature-Gateway

Das GitHub-Repository heißt jetzt **`EXO-Signature-Gateway`** (vorher
`EXO-signature-service`) und trägt eine Kurzbeschreibung. Referenzen nachgezogen:
Klon-URL (README), Deploy-Skript (`azure-vm-setup.ps1`) und die integrierte
Update-Prüfung (`updater.GITHUB_REPO`). Alte Adressen leiten per
GitHub-Redirect weiter.

## v1.8.37 — 2026-08-31 — legal/README.md nachgezogen (deutsch-only)

`legal/README.md` beschrieb noch englische Fassungen — nach deren Entfernung
(v1.8.36) richtiggestellt: ausschließlich deutsche Dokumente, keine Sprach-
Spalte, der offene Punkt „Englische Übersetzungen" entfällt.

## v1.8.36 — 2026-08-31 — Rechtstexte nur noch deutsch

Die englischen Fassungen der Rechtsdokumente wurden entfernt; maßgeblich und
angezeigt ist ausschließlich die deutsche Fassung (die Zustimmung war ohnehin an
die deutsche Fassung gebunden). Bestehende `?lang=en`-Verweise fallen auf die
deutsche Fassung zurück — keine toten Adressen.

- `legal/en/` entfernt; Registry (`CURRENT_DOCUMENTS`) und `legal/index.json`
  sind auf Deutsch reduziert; `tools/legal-sync-check.py` pflegt nur noch die
  deutsche Spalte.

## v1.8.35 — 2026-08-31 — Dokumentation: Funktionsüberblick, aktualisiert und nur noch deutsch

Die README ist überarbeitet und auf Deutsch konzentriert (die englische Fassung
wurde entfernt).

- **Neuer Funktionsüberblick** — Signatur-Baukasten inkl. HTML→Baukasten-Rück-
  konvertierung und eingebetteter Logos, Banner/Disclaimer, Richtlinien- und
  Gruppen-Zuweisung, gemischte Empfänger (Bifurkation, auch auf Azure via Port
  587), S/MIME (PFX-Import, Key Vault, CASTLE ACME, Empfänger-Zertifikat-
  Harvesting, Secure Message Portal; kommerzielle Zertifikate in Vorbereitung),
  Massenoperationen, SMTP-Relay, Outlook-Add-in.
- **Flow-Diagramm** um den Port-587-Weg (aufgeteilte Sendungen) ergänzt; der
  Vorgabemodus ist korrekt als `smtp` ausgewiesen.
- **Dimensionierung des Hosts** für kleine/mittlere/große Umgebungen ergänzt.
- **Korrekturen:** Azure-VM (Debian 12/arm64, `Standard_B2ps_v2`), Web-UI über
  Port 443 (nicht 8080), eigene Template-Variablen (`custom.*`) genannt.
- **Entfernt:** die veraltete Konfigurations-Tabelle (settings.json wird in der
  Oberfläche gepflegt) und der optionale `.env`-Secrets-Schritt.
- **Update-Anleitung** stellt jetzt den Weg über die Oberfläche voran
  (Kommandozeile nur noch als Rückfall).

## v1.8.34 — 2026-08-31 — SMTP-Relay im Hauptmenü, Texte überarbeitet

- **SMTP-Relay ist ein eigener Hauptmenüpunkt** (zwischen S/MIME und
  Einstellungen), statt eines Unterreiters der Einstellungen. Die Seite trägt
  jetzt den Titel „SMTP-Relay" und eine kurze Einleitung, was die Funktion tut.
- **Erklärtexte der Relay-Seite überarbeitet** — sachlicher und knapper, im Ton
  am Rest der Oberfläche.
- **Key-Vault-Hinweis präzisiert:** Der Schritt ist optional und setzt eine
  Azure-Subscription voraus (empfehlenswert vor allem, wenn das Gateway selbst
  in Azure läuft); ohne Subscription kann er übersprungen werden.
- **Plattform-Hinweise generischer:** „Raspberry Pi" als alleiniges Beispiel ist
  ersetzt durch „selbst gehostet — z. B. Linux-Host, Raspberry Pi".

## v1.8.33 — 2026-08-31 — Update-Hinweis nicht mehr Azure-spezifisch

Der Hinweis beim „Gateway aktualisieren" nannte als Voraussetzung den
Host-Watcher „auf der Azure-VM". Der Watcher läuft auf jedem unterstützten Host
(Raspberry Pi, on-prem, reines `docker compose`); der Text spricht jetzt neutral
vom „Host".

## v1.8.32 — 2026-08-31 — Update-Erfolg als Modal statt Countdown

Nach einem Update über die Oberfläche erschien der Erfolg als Kasten mit einem
30-Sekunden-Countdown bis zum automatischen Neuladen. Wer in dieser Zeit
wegnavigierte, brach den Countdown ab — die Seite lud nie neu, und man blieb auf
der alten Oberfläche. Der Protokolltext ließ sich zudem nicht herauskopieren.

Der Erfolg erscheint jetzt als **Modal im Vordergrund**:

- **Kein Timer.** Der Neustart erfolgt erst beim Klick auf „Neu laden";
  „Später" schließt ohne Neuladen. Nichts hängt mehr an einem Countdown, der
  beim Wegklicken verfällt.
- **Kopieren-Knopf** oben rechts legt das vollständige Update-Protokoll (Version
  und Log) in die Zwischenablage.

## v1.8.31 — 2026-08-31 — Deep-Links führen zur richtigen Karte

Querverweise in der Oberfläche sprangen bisher an den Seitenanfang der Zielseite;
auf Seiten mit vielen Karten musste der passende Abschnitt gesucht werden. Alle
internen Verweise zeigen jetzt per Anker auf die gemeinte Karte, und die
Zielkarten wurden dafür ankerbar gemacht.

- **Korrekte Ziele:** Fair-Use- und Lizenz-Hinweise → Karte „Lizenz"; Verweis auf
  die automatische Zertifikatsbestellung → Karte „Zertifikat automatisch
  bestellen"; Support-/Hub-Hinweise → Karte „Anbindung"; Hinweis auf den
  Benachrichtigungs-Schalter → Karte „Benachrichtigungen"; der Backup-Hinweis
  nach Wiederherstellung → Abschnitt „EXO PowerShell Zertifikat".
- **Falsches Ziel behoben:** Der Verweis auf den Verschlüsselungs-Trigger führte
  zur Karte „Betreff eingehender S/MIME-Mails" statt zu „Signieren &
  Verschlüsseln", wo der Trigger steht.
- Alle Verweisziele liegen in sichtbaren Karten (keiner hinter „Erweitert" oder
  einem eingeklappten Bereich).

## v1.8.30 — 2026-08-31 — S/MIME wieder aktivierbar, Key-Vault-Migration und Abnahme-Nachschärfung

Nacharbeit aus einem weiteren Durchlauf der Erstinstallation. Ein Fehler aus
v1.8.29 ist behoben (S/MIME-Aktivierung), dazu Reparaturen an der
Key-Vault-Migration und mehrere Verbesserungen an Abnahme und Oberfläche.

### S/MIME ließ sich nicht mehr aktivieren (Regression aus v1.8.29)

Der Opt-in-Default aus v1.8.29 (S/MIME nicht vorangehakt) war richtig, aber der
Modus-Schritt schrieb den Haken beim Speichern nicht mit — der Wert ging beim
Neuladen verloren, S/MIME war nicht aktivierbar. Der Haken ist jetzt eine
persistente Einstellung (`SMIME_ENABLED`), die der Modus-Schritt mitschreibt und
der Assistent daraus wiederherstellt.

### Azure Key Vault

- **Migration im Standardmodus repariert.** Der Import speicherte Schlüssel als
  „exportable"; Azure verlangt dafür zwingend eine Release-Policy (Secure Key
  Release, Premium-Vault) und lehnte den Import auf einem Standard-Vault ab
  (`AKV.SKR.1004`) — der Standard-Migrationsweg funktionierte damit nie.
  Schlüssel werden jetzt **nicht-exportierbar** importiert; das funktioniert auf
  jedem Standard-Vault. Die Wiederherstellbarkeit kommt weiterhin aus dem
  lokalen, verschlüsselten Backup (`key.pem.bak`), nicht aus einem Rück-Export.
- **Ehrliche Beschriftung.** Der Sammel-Knopf verspricht „lokal löschen" nur
  noch im strikten Modus; im Fallback-Modus (Vorgabe) bleibt ein lokales Backup,
  was der Text jetzt sagt.
- **Konsistente Knöpfe.** Sammel- und Einzel-Migration hängen beide am
  Vorhandensein eines lokalen Schlüssels statt am Vault-Modus — in jedem Modus
  gibt es damit einen funktionierenden Migrationsweg.

### Abnahme (Betriebsbereitschaftsprüfung)

- **„Von außen erreichbar" beweist die Bindung.** Statt bei nicht ermittelbarer
  öffentlicher IP aufzugeben (bei Standard-SKU-IPs liefern die
  Instanz-Metadaten das Feld leer), ruft die Prüfung jetzt den öffentlichen
  Namen auf und vergleicht ein pro-Start erzeugtes Token — führt der Name zu
  dieser Instanz, ist die Bindung bewiesen. Als Rückfall dient eine externe
  IP-Ermittlung und der Abgleich mit dem DNS-Eintrag.
- **„Exchange erreichbar" prüft Exchange.ManageAsApp.** Bisher wurden nur die
  Graph-Berechtigungen geprüft; die für Connector, Verteilerliste, IMAP und
  Nachrichtenverfolgung nötige Exchange-Verwaltungsrolle steht in einem eigenen
  Token und wird nun mitgeprüft.

### Postfächer

- **Status läuft von allein.** Die Postfach-Gesundheit wird periodisch im
  Hintergrund geprüft und beim ersten Blick angezeigt — bisher blieb die
  Status-Spalte leer, bis jemand „Status aktualisieren" drückte. Die Spalte ist
  jetzt immer vorhanden und zeigt den letzten bekannten Stand.
- **Health-Detail ehrlich.** Der Schlüssel-Status meldet „Key Vault" nur noch,
  wenn für dieses Postfach tatsächlich ein Schlüssel im Vault liegt — vorher
  genügte ein global gesetzter Vault, was einen fehlenden Schlüssel verdeckte.
- **IMAP-Zugriff für neue Postfächer.** Im IMAP-Modus verlangt App-only-IMAP
  Zugriff pro Postfach; ein tenant-weiter Grant existiert nicht. Beim Aktivieren
  eines Postfachs wird der Zugriff jetzt automatisch mitgesetzt — sonst fiel ein
  neu aktiviertes Postfach beim Rückweg still durch.

### Oberfläche

- **Schlüsselverschlüsselung sichtbar.** Die Verschlüsselung ruhender privater
  Schlüssel (AES-256) steht nicht länger hinter „Erweitert"; ein aktivierter
  Schalter ohne gesetztes Passwort weist weiterhin darauf hin, dass die
  Schlüssel dann unverschlüsselt liegen.
- **Entra-Login:** Plattform-Bezeichnung an den Anmelde-Dialog angeglichen
  („Public client/native (mobile & desktop)"), Kopier-Knöpfe für App-Name und
  Redirect-URIs.
- **Signatur-Baukasten:** Trennlinien-Farbe über einen Farbwähler statt als
  Freitext; die Beispielvorlage „Mit Logo" bringt jetzt ein Beispiel-Logo mit.
- **Deep-Links:** „Portal konfigurieren" und der Key-Vault-Hinweis springen zur
  richtigen Karte statt an den Seitenanfang; ein ins Leere zeigender Link zur
  Schlüsselablage ist korrigiert.

## v1.8.29 — 2026-08-30 — Einrichtungsassistent, Demo-Vorlagen und einheitlicher Loop-Header

Sammlung von Verbesserungen an der Erstinstallation. Betriebsbereite Gateways
sind nicht betroffen; **einmal zu tun** nur bei einer Änderung des Loop-Headers
(siehe unten).

### Frische Installation startet nicht mehr ohne Signaturvorlage

Zur Laufzeit überdeckt ein Bind-Mount das Vorlagenverzeichnis des Images
(`./templates:/app/templates`, auf Azure `/opt/exo-gateway/templates`). Die im
Image mitgelieferten Beispielvorlagen waren dadurch unsichtbar; eine frische
Installation hatte gar keine Vorlage und hängte eine **leere** Signatur an,
obwohl die Verarbeitung als erfolgreich galt.

- **Seeding beim Start.** Fehlende Vorlagen werden aus einer nicht überdeckten
  Quelle (`app/seed_templates/`) nach `TEMPLATE_DIR` kopiert. Vorhandene Vorlagen
  werden nie überschrieben; einzige Ausnahme ist eine leere (0-Byte)
  Standardvorlage, die dadurch entstehen konnte — sie gilt als fehlend.
- **Demo-Signatur** als Standardvorlage: zweispaltig, mit eingebettetem Logo,
  abgerundetem Kasten, Emojis und den Feldern Firma, Name, Telefon, Mobil,
  E-Mail. Sie zeigt zugleich, was der Signatur-Baukasten kann, und gibt einen
  Startpunkt statt einer leeren Seite. Dazu ein Demo-Banner und die bisherigen
  Beispielvorlagen.

### Einrichtungsassistent

- **Bootstrap-App vor der Anmeldung.** Der Anmeldeschritt setzt eine
  Bootstrap-App voraus, stand aber über deren Einrichtung. Bei leerer
  Bootstrap-Client-ID fiel die Anmeldung auf eine öffentliche Microsoft-App
  zurück und endete in `AADSTS50011` (Redirect-URI-Mismatch). Die Bootstrap-App
  steht jetzt als erster Teilschritt oben; der Anmelde-Knopf erscheint erst,
  wenn ihre Client-ID gespeichert ist.
- **Gateway-Name als eigener Schritt.** Der Name ist das Präfix aller in
  Exchange angelegten Objekte (Connector, Transportregeln, Verteilerlisten) und
  der App-Registrierung. Er lässt sich jetzt im Assistenten setzen — vor dem
  Anlegen dieser Objekte —, statt nur unter „Erweitert".
- **S/MIME ist Opt-in.** Die Aktivierung war in den S/MIME-fähigen Modi
  vorangehakt. S/MIME zieht Inbound-Transportregeln und Zertifikatsverwaltung
  nach sich — das soll eine bewusste Entscheidung sein, kein Vorgabewert.
- **Key-Vault-Schritt.** Region und Ressourcengruppe werden mit denen der VM
  vorbelegt (über die Instanz-Metadaten), statt einer festen Region. Der
  Namensvorschlag für den Vault trägt den Gateway-/Firmennamen, da Vault-Namen
  über ganz Azure eindeutig sein müssen. Kostenangabe entfernt (gehört in die
  Doku), ebenso eine überholte Roadmap- und eine DKIM-Notiz.
- **Verbindungstest & Abnahme.** Der Schritt heißt jetzt so und trennt beide
  Teile sichtbar. Die Test-Mail-Meldung unterscheidet „an das Gateway übergeben"
  von „zugestellt": Ein `202 Accepted` von Exchange bedeutet Annahme, nicht
  Zustellung — der Downstream-Fehlschlag erschien zuvor als Erfolg.
- **Beispiel-Domänen neutralisiert** (`…@contoso.com` statt einer realen
  Betreiber-Domain) und einzelne überlange Anleitungstexte auf die Handlung
  gekürzt (Begründungen in aufklappbare „Warum?"-Abschnitte verlagert).

### Loop-Header auf allen Rückwegen einheitlich

Der Header zur Schleifenerkennung ist über `LOOP_HEADER` einstellbar, wurde aber
nur auf dem SMTP-Rückweg dynamisch gesetzt; der Graph-Rückweg (im IMAP+Graph-
Modus der Hauptweg) und die EXO-Transportregel verwendeten einen fest
verdrahteten Namen. Wer den Header änderte, bekam einen inkonsistenten Zustand:
Gateway und Regel prüften unterschiedliche Namen, die Schleifen-Ausnahme griff
nicht mehr zuverlässig.

- Graph-Rückweg und das Connector-Setup-Skript beziehen den Namen jetzt aus
  `LOOP_HEADER`.
- **Zu tun bei Änderung:** Eine Änderung von `LOOP_HEADER` markiert den
  EXO-Connector-Schritt wieder als offen — der Assistent (EXO-Connector) ist
  dann erneut auszuführen, damit die Transportregel den neuen Namen prüft.

### Abnahme (Betriebsbereitschaftsprüfung)

- **Neuer Punkt „Signaturvorlage vorhanden"** — schlägt an, wenn keine Vorlage
  mit Inhalt existiert (sonst wäre „bereit" für das Kernfeature trügerisch).
- **„Von außen erreichbar"** löst den öffentlichen Namen jetzt tatsächlich auf
  und vergleicht ihn mit der öffentlichen IP der VM, statt die Frage offen zu
  lassen.
- **„Exchange erreichbar"** prüft die im Token erteilten Anwendungsberechtigungen
  und nennt fehlende (z. B. `Mail.Send`), statt nur die Tokenausstellung zu
  bestätigen.
- **Rückweg-Befund** benennt im IMAP-Modus Graph (`sendMail`) als eigentlichen
  Rückweg; Rechtschreibung „außen" korrigiert.

### Weiteres

- **Update-Watcher überall.** Ein Installer (`install-update-watcher.sh`) richtet
  den systemd-Dienst auf jedem Host mit systemd ein (Raspberry Pi, on-prem,
  reines `docker compose`), nicht nur auf Azure. Der Assistententext ist nicht
  länger Azure-spezifisch.
- **Bootstrap-TLS.** Das Sitzungs-Cookie erhält das `Secure`-Flag erst, sobald
  das Gateway TLS ausliefert. Vor dem ersten Zertifikat bediente die Oberfläche
  HTTP; ein `Secure`-Cookie wurde dann über die öffentliche HTTP-Adresse nicht
  gespeichert, sodass die Anmeldung nicht haftete.
- **Passwort ändern.** Das Formular nimmt nicht mehr an der Erkennung
  ungespeicherter Änderungen teil (ein Browser-Autofill des Feldes „Aktuelles
  Passwort" meldete sonst eine Änderung, die man bei maskierten Feldern nicht
  fand) und unterbindet das Autofill. Die Sammel-Leiste benennt zudem den
  betroffenen Abschnitt und führt per Klick dorthin.

## v1.8.28 — 2026-08-27 — VM-Einrichtungsskript: vier Fehler, die eine Neuinstallation verhinderten

**Zu tun:** Wer mit einer früheren Fassung von `azure-vm-setup.ps1` eine neue
Gateway-VM einrichten wollte und dabei keine laufende Installation erhielt,
nutzt die neue Fassung. Bestehende, laufende Installationen sind nicht betroffen.

Das Skript brachte einen frischen Ausrollvorgang nicht zu Ende. Vier voneinander
unabhängige Ursachen sind behoben:

- **Image-Kennung.** Die Vorgabe verwies auf einen Debian-Offer, den es nicht
  gibt (`debian-12-arm64`). `arm64` ist die SKU unterhalb des Offers `debian-12`,
  kein eigener Offer. Korrekt ist `Debian:debian-12:12-arm64:latest`; sonst
  scheiterte schon das Anlegen der VM.

- **Name der Netzwerk-Sicherheitsgruppe.** Die Firewall-Regeln wurden auf einer
  NSG namens `<VM>-NSG` gesetzt, während `az vm create` die NSG ohne Bindestrich
  als `<VM>NSG` anlegt. Die Regel-Erstellung fand die Gruppe nicht
  (`ResourceNotFound`) und brach hart ab. Die NSG wird jetzt vorab unter einem
  fest gewählten Namen angelegt; derselbe Name geht an die VM-Erstellung und an
  die Regeln, statt ihn zu raten.

- **Docker und Gateway wurden nicht installiert.** Der cloud-config-Block wurde
  als Shell-Skript ausgeführt. Dort liest die Shell jede YAML-Listenzeile
  `- <befehl>` als Aufruf eines Programms namens `-` — nichts wurde installiert
  (kein Docker, kein Klonen, kein Container), der Vorgang meldete dennoch Erfolg.
  Der Block ist gültiges cloud-init und wird jetzt über `--custom-data` beim
  ersten Start der VM ausgeführt.

- **Region und Größe.** Die Vorgabe-Region ist auf `northeurope` umgestellt, weil
  die vorgegebene arm64-Größe in der bisherigen Vorgabe-Region zeitweise
  kapazitätsgesperrt war. Ist die gewählte Größe in einer Region nicht verfügbar
  (`SkuNotAvailable`), nennt das Skript jetzt den Ausweg — andere Region oder
  Größe — statt kommentarlos abzubrechen.

## v1.8.27 — 2026-08-26 — Aufräumen: verwaiste Docker-Images nach Update entfernen

Rein betrieblich, keine Auswirkung auf die Bedienung. Der Update-Watcher baute
bei jedem Update ein neues Image, ohne das alte zu entfernen. Über die Zeit
sammelten sich rund 140 verwaiste Images an und füllten die SD-Karte des Servers
(zuletzt 82 Prozent belegt). Nach einem erfolgreichen Update werden solche
Dangling-Images jetzt automatisch entfernt — gelöscht werden ausschliesslich
Images ohne Tag und ohne laufenden Container, ein Fehlschlag bricht das Update
nicht ab.

## v1.8.26 — 2026-08-26 — Signaturen-Seite reagierte nach dem Laden nicht mehr

**Zu tun:** aktualisieren. Wer v1.8.23 bis v1.8.25 einsetzt, sollte das
zeitnah tun — die Seite *Signaturen* war dort nach dem Laden nicht mehr
bedienbar.

Die Seite erschien vollständig, nahm danach aber keinen Klick mehr an — auch
das Hauptmenü nicht, weil es an derselben Verarbeitung hängt. Andere Seiten
waren nicht betroffen.

Ursache war die Änderungsüberwachung der Speichern-Knöpfe. Sie beobachtet
ihren Bereich auf Änderungen und zeichnet sich daraufhin neu — dabei ändert
sie den Knopf und den Hinweistext daneben, also wieder ihren eigenen Bereich.
Auf der Signatur-Seite liegt der Speichern-Knopf innerhalb des überwachten
Bereichs, womit sich das endlos im Kreis drehte. Die Überwachung setzt sich
für die Dauer ihres Neuzeichnens jetzt selbst aus.

Auf den übrigen Seiten ging es nur zufällig gut: Dort steht der Knopf
ausserhalb des überwachten Bereichs.

Ausserdem: Der Speichern-Knopf des Baukastens meldete beim Öffnen „noch nicht
gespeichert" an einer Vorlage, die niemand angefasst hatte — die Bausteine
werden nachgeladen, und der Ausgangsstand wurde davor gemessen.

## v1.8.25 — 2026-08-26 — Netz gegen unbedienbare Seiten

Ergänzung zum vorigen Eintrag. Dort war die Ursache behoben — hier kommt die
Absicherung dagegen, dass ein solcher Fall noch einmal so schwer wiegt.

Ein zu breites Element machte die Seite auf dem Telefon nicht nur unschön: Wer
nach rechts gerollt hatte, konnte **gar nichts** mehr bedienen, weil alles
Anklickbare links ausserhalb des Bildes lag — auch das Hauptmenü. Der
Seitenbereich schneidet jetzt waagerecht ab, statt mitzuwachsen.

Absichtlich breite Inhalte sind davon nicht betroffen: Reiterleiste und
Tabellen rollen in ihrem eigenen Bereich weiter. Die feste Kopfzeile der
Postfachtabelle bleibt ebenfalls erhalten.

## v1.8.24 — 2026-08-26 — Seite rollte auf dem Telefon ins Leere

Auf der Seite *Einstellungen → Zugangsdaten* liess sich weit über den rechten
Rand hinausrollen; dort stand nichts. Ursache war die Reiterleiste: Sie rollt
in sich, gab ihre Mindestbreite aber zugleich nach aussen weiter. Acht Reiter
brauchen rund 920 Pixel — genau so breit wurde die Seite, während die Karten
schmal blieben.

Behoben für die Reiterleiste und für die rollbaren Tabellenbereiche. Beide
rollen weiterhin in sich; sie verbreitern die Seite nicht mehr.

Der Schalter *Erweiterte Einstellungen* steht auf allen drei
Einstellungsseiten über der Karte, die er steuert, statt in ihr. Auf
*Zugangsdaten* ist das die zweite Karte — dort gehört er hin, weil er nur diese
betrifft.

## v1.8.23 — 2026-08-26 — „Erweiterte Einstellungen" steht jetzt über den Karten

Auf den Seiten *Signatur* und *S/MIME* sass der Schalter **in** der ersten
Karte, obwohl er die ganze Seite steuert — auf mehreren Karten zugleich. Dort
sah er aus wie eine Einstellung dieser einen Karte und schob zugleich deren
Überschrift nach unten, was auf schmalen Schirmen einen leeren Streifen ergab.

Er steht jetzt darüber, rechtsbündig. Die anklickbare Fläche ist von der Größe
des Kästchens auf die des ganzen Textes gewachsen — gemessen 161 × 24 Pixel
statt eines 11-Pixel-Kästchens, was auf einem Telefon den Unterschied macht.

In den *Zugangsdaten* bleibt ein zweiter, gleichnamiger Schalter im Kopf der
Karte „Benachrichtigungen & Tagesbericht". Der gilt nur für diese Karte und
gehört genau dorthin.

Unter der Oberfläche: Die Logik dahinter lag als wortgleiche Kopie in vier
Vorlagen und liegt jetzt einmal in der gemeinsamen Skriptdatei.

## v1.8.22 — 2026-08-26 — Leere Kästen zwischen den S/MIME-Zeilen

Auf einem Telefon klafften unter *Indikator: verschlüsselt* und *Indikator:
signiert* jeweils rund 200 Pixel Leere. Ursache: Die Beschriftungsspalte war an
diesen Zeilen von Hand nachgebaut — als Stilangabe direkt am Element statt über
die gemeinsame Regel.

Das ist mehr als ein Schönheitsfehler. Eine Breitenangabe wirkt in einer
Zeile als Breite, in einer Spalte als **Höhe** — und unter 600 Pixel stellen
die Einstellungszeilen auf Spalten um. Die gemeinsame Regel nimmt die Angabe
dort deshalb zurück; eine Angabe am Element selbst schlägt jede Regel und
entzieht sich dieser Rücknahme.

Fünf solcher Nachbauten waren im Bestand (S/MIME-Indikatoren, Key-Vault-Modus,
Schlüssel-Verschlüsselung, Erkennungs-Schwellenwert). Alle entfernt; gemessen
bei 393 Pixel schrumpfen die betroffenen Zeilen von 274 auf 90 Pixel.

`tools/zeilencheck.py` erkennt jetzt beide Schreibweisen solcher Nachbauten —
bisher suchte es nur nach einer davon und an der falschen Stelle.

## v1.8.21 — 2026-08-25 — Tabellen auf dem Telefon bedienbar

Im Wartungsmodus waren die Knöpfe *Preview*, *Zustellen* und *Löschen* auf einem
Telefon nicht erreichbar: Die Warteschlange stand in keinem rollbaren Bereich,
die Aktionsspalte lief rechts aus dem Bild, und schieben liess sich nichts.
Gemessen bei 393 px Fensterbreite lag der Löschen-Knopf bei x=896.

Behoben — und zwar nicht nur dort. Neun weitere Tabellen hatten dasselbe
Problem: Übersicht, Prüfwerkzeuge, Zugangsdaten, Guthaben-Aufstellung,
Signatur-Zuordnung und die Gruppentabelle der Postfächer.

Eine breite Tabelle braucht seither zweierlei, und beides zusammen:

* einen waagerecht rollbaren Bereich — sonst läuft sie aus dem Bild,
* eine Mindestbreite — sonst quetscht sie alle Spalten in die Fensterbreite,
  statt zu rollen, und aus Adressen und Betreffzeilen werden Ellipsen.

`tools/tabellencheck.py` prüft das bei jedem Commit und in der CI. Zweispaltige
Aufstellungen bleiben unbeanstandet; sie passen auf ein Telefon, und ein
Rollbalken, der nie gebraucht wird, ist kein Fortschritt.

Nachgemessen: Nach der Änderung rollt keine Seite mehr als Ganzes breit — das
wäre schlimmer gewesen als vorher, weil dabei auch die Kopfzeile aus dem Bild
wandert.

## v1.8.20 — 2026-08-25 — Speichern-Knöpfe: elf weitere überwacht

Ein ausgegrauter Speichern-Knopf ist eine Aussage: Es gibt nichts zu sichern.
Auf elf Knöpfen galt das bisher nicht — sie waren immer bedienbar und sagten
nach einer Änderung nicht, dass etwas offen ist.

Betroffen sind: ACME-Antwortweg und ACME-Proxy, Kennwortänderung, Rechnungs-Adresse,
Key-Vault-URL, Schlüssel-Kennwort, interne Gruppen, benutzerdefinierte
Richtlinien, Lizenzmenge, der Signatur-Baukasten und der Rohtext-Editor.

Alle verhalten sich jetzt gleich: gesperrt, solange nichts geändert wurde;
„noch nicht gespeichert" daneben, sobald etwas anliegt; nach dem Sichern eine
Rückmeldung an Ort und Stelle. Beim Verlassen der Seite fragt der Browser nach,
solange ein Knopf bedienbar ist.

**Farben bei den Gruppen-Meldungen.** Die Rückmeldungen von *Gruppen* und
*Benutzerdefinierte Richtlinien* wurden per Skript eingefärbt. Solche Farben
schreibt der Browser um, wodurch die Dunkelmodus-Regeln sie nicht mehr finden —
grün und rot blieben dort auch im Dunkelmodus in ihrer hellen Fassung. Sie
laufen jetzt über dieselbe Anzeige wie überall.

## v1.8.19 — 2026-08-25 — Vorschau, Baukasten und ein blinder Dunkelmodus-Prüfer

**Signatur-Vorschau.** Der Knopf *Vorschau laden* ist entfallen — jede der vier
Auswahlen lädt die Vorschau selbst, und beim Öffnen der Seite geschieht das
ebenfalls. Ein Knopf, der nur wiederholt, was ohnehin schon passiert ist, lässt
offen, ob das Bild aktuell ist.

Die drei Umschalter *HTML-Vorschau / Plaintext / HTML-Quelltext* sahen anders aus
als vergleichbare Umschalter im Rest der Oberfläche: eigenes Indigo statt des
üblichen Blaus, jede Farbe als Inline-Stil im Skript. Sie nutzen jetzt dieselbe
Form wie überall.

**Signatur-Baukasten.** Der Speichern-Knopf ist blau wie in den übrigen
Hauptbereichen und bleibt gesperrt, solange nichts geändert wurde; nach einer
Änderung steht „noch nicht gespeichert" daneben. Ein ausgegrauter Knopf ist damit
auch hier eine Aussage.

Dafür musste die Speicher-Überwachung erweitert werden: Bisher galt entweder eine
feste Feldliste **oder** ein Bereich mit wechselndem Inhalt. Der Baukasten braucht
beides — die Bausteine entstehen zur Laufzeit in der linken Spalte, der Betreff
einer Nachricht an Postfachinhaber steht darüber im Kopf. Den Bereich weiter zu
fassen wäre der falsche Ausweg gewesen: Dann läge die Postfachauswahl der Vorschau
mit darin, und jeder Wechsel dort meldete eine ungespeicherte Änderung.

**Dunkelmodus: ein Prüfer, der grün meldete und nichts hielt.**

`tools/darkcheck.py` prüft unter anderem, ob Farben per JavaScript gesetzt werden
— solche Farben schreibt der Browser zu `rgb(…)` um, wodurch die Dunkelmodus-Regeln
sie nicht mehr finden und helle Flächen im Dunkeln stehenbleiben. Die Prüfung
meldete null Lücken und übersah dabei drei Formen:

* `element.style.background = '#dcfce7'` — der Eigenschaftsname steht links vom
  Gleichheitszeichen, im Wert also nur der nackte Farbwert. Das gesuchte Muster
  verlangte `eigenschaft:#farbe` und fand nichts. **Jede** Zuweisung dieser Form
  war unsichtbar.
* `border-top:1px solid #e2e8f0` — zwischen Doppelpunkt und Farbwert steht noch
  die Strichstärke.
* Ausnahmen galten je Datei. Der Eintrag für die Postfachseite war für ein
  einzelnes Kennzeichen gedacht und nahm zwei Funktionen weiter einen hellen
  Trennstrich gleich mit heraus.

Sichtbar wurde das an einem Kasten im Einrichtungsassistenten, der nach
erfolgreicher Anmeldung hellgrün aufleuchtete. Behoben sind sowohl die Prüfung als
auch die sechs Stellen, die sie danach fand: Vorschlagsliste der
Empfänger-Suche, zwei Trennstriche, ein Aufklappteil im Vorlagen-Editor und die
Erfolgsanzeige im Assistenten. Ausnahmen gelten jetzt je Farbe statt je Datei.

Für Betreiber ändert sich nichts an der Bedienung — im Dunkelmodus leuchten diese
Stellen nicht mehr auf.

## v1.8.18 — 2026-08-25 — Zertifikatsliste kompakt

Die Liste zeigt in Ruhe nur noch eine Zeile je Postfach: Adresse, Anzahl der
Zertifikate, *Importieren*, *Auto-Enroll*. Bei zwanzig Postfächern war die Seite
vorher mehrere Bildschirme lang, obwohl die Frage meist lautet, wer wie viele
hat — und das steht in der Kopfzeile.

* **Klick auf die Zeile** zeigt ihre Zertifikate.
* **Klick auf „…"** zeigt zusätzlich Lifecycle- und Auto-Enroll-Einstellungen.
* Zwei Knöpfe über der Liste klappen alles auf oder zu — getrennt für
  Zertifikate und Einstellungen, weil es zwei verschiedene Fragen sind: „was hat
  dieses Postfach" und „wie wird nachbestellt".

Die Knöpfe *in* einer Zeile schalten sie nicht mit auf; ein Klick auf
*Importieren* tut, was er sagt.

**Die Schlüsselverwaltung ist zugeklappt.** Sichern, Umzug in den Schlüsseltresor
und Statusprüfung standen als Erstes auf einer Seite, auf der es um Zertifikate
geht, und werden selten gebraucht. In die Sammelaktionen gehören sie nicht: Der
Auswahlkasten dort bestimmt, was mit *ausgewählten Postfächern* geschieht — diese
drei betreffen die Ablage als Ganzes und kennen keine Auswahl.

## v1.8.17 — 2026-08-25 — Speichern-Knöpfe überall gleich

**Ein Speichern-Knopf zeigt jetzt auf jeder Seite an, ob etwas offen ist.** Die
Änderungsüberwachung gab es bisher praktisch nur unter *Einstellungen*: 22
Knöpfe auf sechs Seiten hatten keine — darunter der grosse auf der
Postfächer-Seite. Wer dort unten etwas änderte, sah einen bedienbaren Knopf,
aber keinen Hinweis, dass noch nichts gespeichert war.

Nachgerüstet: Postfächer, Anbindung &amp; Lizenzen (vier Knöpfe) und der
Einrichtungsassistent (drei). Sie sind beim Öffnen gesperrt, werden bei einer
Änderung bedienbar und melden nach dem Speichern am Ort.

**Ein Feld gehörte zwei Knöpfen.** Der Haken *Verteilerliste nimmt auch Mail von
außerhalb an* stand sowohl beim eigenen Knopf „In EXO speichern" als auch beim
Sammelknopf der Karte. Er gehört zum ersten — seine Wirkung entsteht in
Exchange, und nur dieser Knopf löst das aus.

**Alle Speichern-Knöpfe sind grau.** Sie waren teils blau, teils grau, ohne
erkennbares Muster: 16 zu 28. Seit jede Karte ihren eigenen Knopf hat, wäre die
Betonung ohnehin keine mehr — blau bleibt Aktionen vorbehalten, die etwas
auslösen (bestellen, herunterladen, Assistent starten).

**Key Vault: Status prüfen sagt jetzt, was es gefunden hat.** Vorher nannte die
Meldung nur die Zahl der geprüften Postfächer und verschwand nach 1,2 Sekunden
im Neuladen. Jetzt: „12 geprüft · 9 mit Schlüssel im Tresor · 3 ohne", vier
Sekunden Zeit zum Lesen. Am Knopf steht ausserdem, wie alt der angezeigte Stand
ist — geprüft wird nur auf Knopfdruck, und das war der Anzeige bisher nicht
anzusehen.

**Suchfelder werden nicht mehr vom Browser ausgefüllt.** Im Feld „Benutzer
suchen" stand wiederkehrend `admin`, ohne dass etwas gefiltert war: Die
Passwortverwaltung des Browsers hielt es für ein Anmeldefeld. Ein so gesetzter
Wert löst kein Ereignis aus — das Feld sah gefüllt aus und tat nichts. Betrifft
sechs Suchfelder.

**Die Karte „Benutzer-Overrides" verschwindet ganz,** wenn die erweiterten
Einstellungen abgewählt sind. Bisher blieb ein leerer Kasten stehen.

## v1.8.16 — 2026-08-25 — Erweitert und Update & Backup angeglichen

**Alle Abschnitte unter *Erweitert* sehen gleich aus.** Drei von fünfzehn hatten
eine schlichte Überschrift statt des abgesetzten Kopfes mit Kennzeichen, den die
übrigen zwölf tragen: Wartungsmodus, Lexware-Korrektur, Gateway-Name.

**Update & Backup ist so farbig wie die anderen Seiten.** Gemessen wurde der
Anteil farbiger Fläche: 8 % gegen 1 % unter *Erweitert* und 0 % unter
*Allgemein* — jetzt 2 %.

Verursacht hatten das drei Kästen, die keine Meldung sind, sondern eine
Aufzählung: was im Backup enthalten ist, was nicht, und der Hinweis zu S/MIME
und ACME. Letzterer war als Erfolgsmeldung ausgezeichnet, ohne dass etwas
gelungen wäre. Sie sind jetzt neutral.

Farbig bleibt, was eine Aussage trägt: die Warnung vor dem Überschreiben beim
Wiederherstellen und der Knopf zum Herunterladen.

## v1.8.15 — 2026-08-25 — Zusätzliche Quellnetze entfallen, S/MIME sortiert

⚠️ **Zu tun, wenn du unter *Erweitert → Quell-IP-Allowlist* zusätzliche Netze
eingetragen hattest:** Trage die betreffenden Geräte unter *Einstellungen →
SMTP-Relay* ein. Die Zusatzliste ist entfallen; ihre Einträge werden beim
nächsten Start aus der Konfiguration entfernt, und der Listener weist diese
Quellen danach mit `554` ab. Ohne solche Einträge ist nichts zu tun.

Der Grund: Das SMTP-Relay leistet dasselbe und mehr — es prüft zusätzlich
Absenderdomäne und Ziel, führt eine Geräteliste mit Zählern und macht sichtbar,
wer einliefert. Zwei Wege, ein Netz freizugeben, von denen nur einer prüft und
nur einer protokolliert, sind einer zu viel.

Der Erklärtext der Allowlist nennt das Relay jetzt ausdrücklich, sobald es
eingeschaltet ist.

**S/MIME-Seite sortiert**

* *Empfängerzertifikate gegen Sperrlisten prüfen*, *Nicht-digital-signieren-
  Trigger* und *Verschlüsselungs-Trigger* stehen jetzt unter **Signieren &
  Verschlüsseln** — dort werden sie gebraucht.
* **Vertrauenswürdige Aussteller** erscheint nur noch in der erweiterten
  Ansicht. In der Standardansicht ist dort nichts zu entscheiden.

## v1.8.14 — 2026-08-25 — S/MIME und Signatur: eine Karte je Rubrik

Beide Seiten waren **eine** Karte mit allem darin, getrennt durch Linien — und
mittendrin mehrere Speichern-Knöpfe. Auf der S/MIME-Seite speicherte einer davon
**20 Felder über 400 Zeilen hinweg**, und drei Rubriken standen dahinter, jede
mit eigenem Knopf. Wer unten etwas änderte, sah oben einen Knopf, der etwas
anderes meinte.

**Jede Rubrik ist jetzt eine eigene Karte mit ihrem eigenen Speichern-Knopf.**
Die Trennlinien entfallen — die Karten trennen.

S/MIME: Betreff eingehender Mails · Signieren &amp; Verschlüsseln · Zertifikat
automatisch bestellen · Vertrauenswürdige Aussteller · Secure Message Portal ·
Automatische S/MIME-Regeln · Schlüsselablage.

Signatur: Signatur einsetzen · Benutzer-Overrides · Signaturvariablen.

Bei der Schlüsselablage bleiben drei Knöpfe: Adresse des Schlüsseltresors,
Betriebsart und Passwort sind eigene Vorgänge — das Passwort verschlüsselt beim
Setzen alle abgelegten Schlüssel neu.

**Weitere Änderungen an diesen Seiten**

* Der Schalter *Private Schlüssel verschlüsseln* hing am Sammelknopf und hätte
  nach dessen Auflösung keinen Speicherweg mehr gehabt. Er speichert jetzt
  sofort — das Passwort daneben hat ohnehin seinen eigenen Vorgang.
* *Portal aktivieren* passt in eine Zeile; die Überschrift darüber sagte
  dasselbe noch einmal.
* Portal-Basisadresse, Aufbewahrung, Zugangscode und Absendername erscheinen
  nur noch, wenn das Portal eingeschaltet ist. Wer es aus hat, muss nicht
  entscheiden, wie lange Nachrichten dort liegen.

## v1.8.13 — 2026-08-25 — Rückmeldungen am Ort der Handlung

Nach dem Setzen des Schlüsselpassworts erschien die Bestätigung **ganz oben auf
der Seite**, die Ansicht sprang dorthin, und nach 1,8 Sekunden lud die Seite neu
— zum Lesen blieb keine Zeit. Dabei nennt gerade diese Meldung das Wichtigste:
welche abgelegten Schlüssel neu verschlüsselt wurden und welche nicht.

Die Meldung steht jetzt neben dem Knopf, die Ansicht springt nicht mehr, und
das Neuladen erfolgt erst nach sechs Sekunden. Bei einem Fehler wird gar nicht
neu geladen — sonst verschwände die Begründung mitsamt der Eingabe.

⚠️ Vier Stellen waren betroffen; bei dreien stand ein Meldungsfeld direkt
daneben und blieb leer: Schlüsselpasswort, Konfigurationsimport, Neustart.

**Kleinere Korrekturen**

* „Welche Aussteller sind zugelassen?" heisst jetzt **Vertrauenswürdige
  Aussteller** — eine Rubrik ist keine Frage. Die Überschrift war ausserdem
  eine Ebene kleiner als alle anderen der Seite.
* Die Kartenüberschriften „Signatur" und „S/MIME" wiederholten den Reiternamen
  darüber und sind entfallen.
* Der Vorschau-Umschalter im Baukasten heisst **Mobil** statt „Handy".

## v1.8.12 — 2026-08-25 — Einstellungszeilen: eine Regel statt Einzelfällen

Die Einstellungsseiten hatten keinen einheitlichen Aufbau. Beschriftungen
standen mal links in einer Spalte, mal am Kontrollkästchen, mal beides — und
weil es keine Regel gab, entstand mit jeder Layoutkorrektur eine neue
Abweichung an anderer Stelle.

**Es gibt jetzt genau zwei Formen:**

| Form | Aufbau |
|---|---|
| **Schalter** | `[x] Beschriftung [Zusatzfeld]` — nimmt die ganze Zeile |
| **Feld** | `Beschriftung │ Eingabe` — feste Spalte links, Eingaben fluchten |

`tools/zeilencheck.py` setzt das durch und läuft bei jedem Push mit.

**Was sich sichtbar ändert:** 18 Kontrollkästchen hatten Beschriftungen, die zu
lang für die 200-px-Spalte waren, und brachen auf drei bis vier Zeilen um —
„Fallback bei Fehler", „Selbsterstellte Client-Signaturen entfernen" und andere.
Sie stehen jetzt einzeilig.

**Zehn Zeilen sagten dasselbe zweimal.** Links stand „Portal aktivieren", rechts
ein Kästchen mit „Mails für Empfänger ohne Zertifikat im Portal bereitstellen".
Solche Beschriftungen waren Überschriften, die sich als Zeile ausgaben; sie sind
jetzt welche. Betroffen: Automatisch signieren, Portal aktivieren, Zugangscode,
Zertifikat automatisch bestellen, Tagesbericht, Rein interne Mails, die beiden
Betreff-Indikatoren sowie die beiden Benachrichtigungsgruppen.

Zwei Stellen bauten die Beschriftungsspalte von Hand nach und wären bei der
nächsten Änderung an der echten Spalte zurückgeblieben.

## v1.8.11 — 2026-08-25 — Eine Rückmeldung je Speichern-Knopf

Nach dem Speichern erschienen **zwei** „gespeichert"-Hinweise nebeneinander,
leicht zueinander versetzt. Die Änderungsüberwachung legt sich einen eigenen
Hinweis an, wenn ihr keiner benannt wird — stand daneben schon ein
Meldungsfeld, das die Speicherfunktion selbst beschreibt, meldeten beide.

⚠️ Betroffen waren **elf Knöpfe auf vier Seiten**, nicht nur der gemeldete:
Gateway-Name, gemischte Mails, Graph-Rückfall, Exchange-Port, SMTP-Übermittlung,
Quell-IP-Liste, Protokollierung, Let's Encrypt, Benachrichtigungen, Signatur und
S/MIME-Einstellungen.

**Der Hinweis sitzt jetzt auf der Zeile des Knopftextes.** Im Flex-Kasten wurde
er zuvor auf die volle Knopfhöhe gestreckt (32 px statt 14 px), sein Text klebte
dadurch oben. Das galt für jeden dieser Hinweise, nicht nur die doppelten.

## v1.8.10 — 2026-08-25 — Speichern-Knopf für Geräte, Textkorrekturen

**Behoben: Beschriftungen sprengten die Kontrollspalte.** Die Regel aus v1.8.9
traf nicht nur die Beschriftungsspalte, sondern jedes Label, das erstes Kind
seines Elternteils ist — auch die Kontrollkästchen. Deren Spalte ist senkrecht
aufgebaut, dort wurde aus 200 px Breite eine 200 px **Höhe**: zwischen den
Kästchen klafften Lücken. Der Fehler war eine Stunde lang im Umlauf.

**Behoben: Der Speichern-Knopf der Entra-Konten war beim Öffnen gesperrt.**
Ebenfalls aus v1.8.9. Die Änderungsüberwachung misst ihren Ausgangsstand beim
Laden der Seite; die Kontenliste kommt aber erst danach per Abruf. Sie verglich
also gegen eine leere Liste — beim Öffnen stand „noch nicht gespeichert", und
blieb die Liste leer, blieb der Knopf gesperrt. Der Ausgangsstand wird jetzt
gesetzt, sobald die Liste da ist.

**Geräteliste des SMTP-Relays: Speichern-Knopf.** Kommentar und Ansprechpartner
wirkten bisher sofort — bequem, aber der einzige Ort im Produkt, der das bei
Textfeldern tut. Überall sonst gilt: Sobald ein Textfeld dazugehört, gibt es
einen Knopf, damit halb Getipptes nicht wegfliegt. Sperren, Löschen und
Übernehmen wirken weiterhin sofort; das sind Aktionen mit eigenem Knopf.

**Texte geradeaus formuliert.** „Ohne Bereich lernt das Gateway nichts" sagt,
was schiefgeht, statt was gebraucht wird — jetzt: „Bereich erforderlich, bitte
angeben." Der Hinweis zur TLS-Spalte erklärte über Umwege, was zu tun ist;
jetzt steht dort, was der Fall ist: Steht *Klartext*, sendet dieses Gerät
unverschlüsselt.

Dieselbe Umformulierung an vier weiteren Stellen, die über einen gedachten
Dritten sprachen statt den Betreiber anzusprechen.

## v1.8.9 — 2026-08-25 — Einstellungen und Signatur-Vorschau

**Entra-Konten: der Speichern-Knopf zeigt jetzt offene Änderungen.** Er hatte
als einziger Knopf der Zugangsdaten keine Änderungsüberwachung — hinzugefügte
oder entfernte Konten sahen nach nichts aus, bis man sie speicherte. Die
Rückmeldung läuft jetzt über denselben Weg wie überall; sie setzte vorher ihre
Farben selbst und war deshalb im Dunkelmodus nicht abgedeckt.

**Beschriftungen brechen um, statt die Spalte zu verschieben.** „Welche
Ereignisse sollen gemeldet werden?" war 350 px breit, andere Beschriftungen
138–185 px — die Eingabefelder daneben standen dadurch je nach Zeile an
unterschiedlicher Stelle, und bei der längsten sprang der Inhalt sogar unter
die Beschriftung. Die Spalte hat jetzt eine feste Breite; alle Zeilen fluchten,
lange Beschriftungen brechen um. Betrifft auch die Warnschwellen.

**Der Speichern-Knopf beim lokalen Admin steht neben dem Feld,** solange Platz
ist, statt es grundsätzlich zweizeilig zu machen.

**„noch nicht gespeichert" sitzt auf der richtigen Höhe** und sieht aus wie die
übrigen Rückmeldungen. Die Meldung der Test-Benachrichtigung wich davon ab: Sie
setzte eigene Farben, die in keiner Palette standen.

**Live-Vorschau: mindestens 600 px, umschaltbar auf Telefonbreite.** Eine
Signatur ist typisch 500–600 px breit; darunter bricht sie um, und die Vorschau
zeigt etwas anderes als der Empfänger sieht. Bei schmalen Fenstern rutscht sie
jetzt unter die Bausteine, statt zu schrumpfen.

Neu daneben ein Umschalter **Desktop / Handy**: 375 px sind die Breite, die ein
Telefon im Hochformat für den Nachrichtentext lässt. Begrenzt wird der Rahmen,
nicht skaliert — eine verkleinerte Darstellung zeigte eine Ansicht, die es auf
keinem Gerät gibt. Die Wahl bleibt über das Neuladen hinweg erhalten.

## v1.8.8 — 2026-08-25 — Erfundene CSS-Klassen fallen jetzt auf

Eine Klasse, die es nicht gibt, tut **nichts**: kein Fehler, keine Meldung, nur
fehlende Darstellung. Genau das war der Grund, warum die Tabellen der
Relay-Seite ohne Rahmen erschienen (`data-table` statt `config-table`) — und es
war nicht der erste Fall dieser Art. Weder die Syntaxprüfung noch die
Dunkelmodus-Prüfung sehen so etwas: Das HTML ist gültig, das JavaScript
fehlerfrei, und Farben kommen gar nicht erst vor.

`tools/cssklassencheck.py` vergleicht deshalb alle verwendeten Klassennamen mit
den definierten und läuft bei jedem Push mit.

**Vier Funde im Bestand:**

* `sys-card` im Dashboard — die Klasse heisst `sys-tile`. Betroffen war die
  Meldung „Systemdaten nicht abrufbar": Ohne die richtige Elternklasse griffen
  auch die Regeln für Wert und Untertitel nicht, der Hinweis erschien roh.
  Ausgerechnet im Fehlerfall, den man selten zu sehen bekommt.
* `kv` in der Anbindungsübersicht — die Tabellenklasse heisst `kv-table`.
* `muted` an **25** Stellen: „Wird geladen…", Zusätze wie „— kostenpflichtig",
  Schrittangaben. Sie alle erschienen in normaler Textfarbe statt gedämpft. Die
  Klasse ist jetzt angelegt, hell und dunkel.
* Zwei Klassen ohne Wirkung und ohne Zugriff wurden entfernt.

Klassen, die nur als Zugriffsanker für JavaScript dienen, erkennt die Prüfung
als solche und meldet sie nicht — von 39 Erstmeldungen waren 31 genau das.

## v1.8.7 — 2026-08-25 — SMTP-Relay: keine TLS-Pflicht für eigene Geräte

Ein Etikettendrucker von 2011 kann kein `STARTTLS`, ein Scanner nur TLS 1.0.
Genau diese Geräte sind der Grund für das Relay — mit bestehender Pflicht lief
das Feature für seinen Hauptanwendungsfall nicht.

Für Adressen aus der Geräteliste ist `STARTTLS` deshalb keine Pflicht mehr.
Angeboten wird es weiterhin: Ein Gerät, das es kann, soll es nutzen.

⚠️ **Die Lockerung ist eng begrenzt.** Sie gilt nur für Adressen, die die
Geräteliste kennt — und, während eines Lernlaufs, für Adressen im Lernbereich
(sonst käme ein Gerät ohne `STARTTLS` nie in die Liste). **Für Exchange bleibt
TLS Pflicht**, und das ist keine Formsache: Über diesen Weg läuft die gesamte
Unternehmenspost. Ein gesperrtes Gerät verliert die Ausnahme ebenso wie eine
Adresse, die aus der Liste genommen wird; die Entscheidung fällt bei jeder
Verbindung neu, ein Neustart ist dafür nicht nötig.

Schlägt die Prüfung fehl — defekte Datenbank, unerwarteter Fehler — bleibt es
bei der Pflicht.

**Neue Spalte „TLS" in der Geräteliste.** Sie zeigt, ob die letzte Einlieferung
verschlüsselt war: *Klartext* benennt das Gerät, das als Nächstes zu ersetzen
ist, ein Häkchen bestätigt die Verschlüsselung. Ohne diese Anzeige wäre nach
dem Wegfall der Pflicht nicht mehr erkennbar, wer unverschlüsselt liefert — und
niemandem fiele auf, dass ein Gerät das seit Monaten tut. Ein nachgerüstetes
Gerät verliert den Vermerk beim nächsten Versand wieder.

## v1.8.6 — 2026-08-25 — Reiterleiste und Tabellen der Relay-Seite

**Die Reiterleiste war zu breit für den Inhaltsbereich.** Mit acht Reitern
braucht sie 1095 px, sichtbar sind 912 px — „Einrichtung" stand rechts
angeschnitten. Das galt bereits mit sieben Reitern (50 px fehlten); der Reiter
„SMTP-Relay" hat den Befund vergrössert, nicht verursacht. Auf der Relay-Seite
fiel er nicht auf, weil sie als einzige Einstellungsseite die breite
Darstellung nutzte.

Die Leiste rollt weiterhin — jetzt sieht man es aber: An der Seite, an der es
weitergeht, blendet ein Verlauf die Reiter aus, und auf dem Desktop rollt das
Mausrad die Leiste. Wer eine Seite über die Adresszeile aufruft, deren Reiter
rechts liegt, bekommt ihn beim Laden ins Bild geholt.

Der Verlauf blendet aus, statt zu übermalen: Ein überlagerter Farbkasten wäre
im Dunkelmodus als heller Streifen stehen geblieben und eine zweite Stelle, die
bei jeder Themenänderung mitzupflegen ist.

**Wischen auf der Leiste bewegt die Seite nicht mehr.** Ein leicht schräger
Wisch wurde als senkrechte Geste gewertet, und am Ende der Leiste reichte der
Browser das Rollen an die Seite weiter — beides zusammen liess die Ansicht
hoch- und runterspringen, obwohl es dort nichts zu rollen gibt.

**Die Relay-Seite ist so breit wie ihre Geschwister.** Sie hatte die breite
Darstellung gesetzt und fiel damit beim Reiterwechsel aus der Reihe. Die
Tabellen darin rollen in ihrem eigenen Bereich und brauchen die Sonderbreite
nicht.

**Geräte- und Abweisungsliste haben Rahmen und Zeilentrennung.** Sie trugen
eine Tabellenklasse, die es nicht gibt — damit fehlten Rahmen, Trennlinien und
die Dunkelmodus-Abdeckung. Jetzt nutzen sie die gemeinsame Tabellendarstellung
wie die übrigen Übersichten.

## v1.8.5 — 2026-08-25 — „Connector" bleibt Connector

In Erklärtexten und Kommentaren stand an elf Stellen „Verbinder". Das ist keine
Übersetzung, sondern eine Sackgasse: Wer den Begriff liest und danach im
Exchange Admin Center sucht, findet nichts — der Punkt heisst dort auch auf
Deutsch **Connectors**.

Betroffen waren die Einrichtung, der Bereich Erweitert und die Beschreibung des
SMTP-Relays. Am Verhalten ändert sich nichts.

Aufgenommen in die Begriffsprüfung, die bei jedem Push läuft; damit kann sich
die Fügung nicht erneut einbürgern. Zusätzlich prüft die Testreihe jetzt für
**jede** Regel dieser Prüfung, dass sie ihre Beispiele fängt — und richtig
formulierte Sätze in Ruhe lässt. Ein Muster, das nichts findet, sah bisher wie
eine Absicherung aus; genau das war eine frühere Regel eine Zeit lang.

Nicht geändert wurde „Verteilerliste": Das Exchange Admin Center nennt eine
Distribution List tatsächlich so.

## v1.8.4 — 2026-08-25 — SMTP-Relay: Geräteliste, Lernmodus, Abweisungen

Das Relay aus v1.8.3 kannte nur Quellnetze. Für den Betrieb ist das zu grob: Wer
ein `/24` freigibt, weiss nicht, welche Geräte darin senden, kann keinem
einzelnen etwas erlauben oder verbieten, und merkt nicht, wenn ein Kopierer seit
Monaten schweigt, weil ihn jemand ausgetauscht hat.

Neuer Reiter **Einstellungen → SMTP-Relay**, sichtbar sobald das Relay
eingeschaltet ist.

### Die Geräteliste ist jetzt die Freigabe

Je Gerät: Adresse, Name aus der Rückwärtsauflösung, Kommentar,
Ansprechpartner, ob es nach aussen senden darf, Zeitpunkt der letzten Mail und
die Menge der letzten 30/90/180/360 Tage. Lauter Nullen bei einem alten Eintrag
heissen, dass er weg kann.

Ein Netz für sich lässt **nichts** mehr durch — es sagt nur noch, woraus der
Lernmodus lernen darf. Wer die Liste ansieht, sieht damit vollständig, wer
einliefern darf.

⚠️ **Umbenannte Einstellungen.** `SMTP_RELAY_NETWORKS` heisst jetzt
`SMTP_RELAY_LERN_NETZE` und bedeutet etwas anderes (Lernbereich statt
Dauerfreigabe); `SMTP_RELAY_EXTERNAL` ist zu `SMTP_RELAY_EXTERN_VORGABE`
geworden und gilt nur noch als Vorgabe für neu gelernte Geräte — erlaubt oder
verboten wird je Gerät. Beide alten Schlüssel sind als überholt vermerkt und
werden beim Start aus der Konfiguration entfernt. Da das Relay in v1.8.3 mit
Vorgabe „aus" ausgeliefert wurde, ist im Regelfall nichts zu tun; wer es bereits
eingeschaltet hatte, trägt seine Geräte einmal ein oder lässt sie lernen.

### Lernmodus

Ein Bereich wird **befristet** freigegeben; jedes Gerät, das darin etwas
Zulässiges einliefert, wird aufgenommen und darf danach dauerhaft weiter. Der
Bereich darf als Netz (`192.168.1.0/24`) oder als Spanne
(`172.16.16.10-172.16.17.20`) angegeben werden — eine Spanne über Netzgrenzen
hinweg lässt sich nicht als `/nn` schreiben, kommt in gewachsenen Netzen aber
vor.

Vorgabe 15 Minuten, höchstens 120. Die Höchstdauer gilt auch für einen Wert,
der von Hand oder aus einer Sicherung in die Konfiguration gelangt: Sonst
entstünde ein dauerhaft lernendes Gateway, also genau das offene Relay, dessen
Vermeidung der Zweck der Konstruktion ist. Beenden geht jederzeit; solange der
Modus läuft, erscheint auf **jeder** Seite ein Hinweis mit der Restzeit.

⚠️ Aufgenommen wird beim **Zustellen**, nicht beim Verbinden. Ein Absender, der
an der Absender- oder Zielgrenze scheitert, kommt nicht in die Liste — sonst
füllte ein Gerät, das ohnehin nichts darf, die Übersicht.

### Abgewiesene Clients

Wer einliefern wollte und nicht durfte, steht mit Absender, Ziel, Grund,
Zeitpunkt und Versuchszahl in einer eigenen Liste; ein Klick übernimmt ihn in
die Geräteliste. Ohne diese Liste sähe ein Betreiber nur, dass „nichts
ankommt", und die Adresse, um die es geht, stünde nirgends. Gesammelt wird nur
bei eingeschaltetem Relay — sonst liefe die Liste mit Fremdverkehr voll und
wäre genau dann unbrauchbar, wenn man sie braucht.

### Sperren

Ein Gerät lässt sich sperren, ohne es zu löschen: Kommentar, Ansprechpartner
und Zähler bleiben erhalten. Eine Sperre schlägt den Lernmodus — ein gesperrtes
Gerät im Lernbereich wird nicht wieder freigegeben, sonst wäre die Sperre eine
Empfehlung.

### Rechte frisch angelegter Datenbanken

Beim Bau der Geräteliste aufgefallen und mitbehoben: SQLite legt seine Datei mit
der umask des Prozesses an, im Container also mit **644**. Die Härtung beim
Start korrigiert das — eine Datenbank, die zur *Laufzeit* entsteht, blieb damit
bis zum nächsten Neustart für jeden Benutzer des Systems lesbar.

Betroffen war ausschliesslich dieses Zeitfenster, und nur bei einer Datenbank,
die es vorher noch nicht gab: nach einer Neuinstallation die erste
zurückgehaltene Nachricht (`portal.db`), das erste Protokollereignis
(`mail_audit.db`). Im Bestand fiel es nicht auf, weil jede vorhandene Datei
längst einen Neustart erlebt hat und im Betrieb überall 600 zeigt.

Alle fünf Datenbanken setzen die Rechte jetzt beim Anlegen, nicht erst beim
nächsten Start. Zu tun ist nichts — die Korrektur wirkt ohne Zutun, und
bestehende Dateien waren bereits richtig gesetzt.

### Nebenbei

Die Reiterleiste der Einstellungen stand wortgleich in acht Vorlagen und kommt
jetzt aus einer Datei. Ein neuer Reiter erschien sonst je nach Seite oder nicht.

## v1.8.3 — 2026-08-25 — SMTP-Relay für eigene Geräte (Preview)

Drucker, Scanner und Anwendungen liefern in vielen Häusern seit Jahren anonym
per SMTP bei einem Exchange vor Ort ab. Wird der abgelöst, müssten alle Geräte
umgestellt werden. Das Gateway steht ohnehin im Netz und ist mit Exchange Online
verbunden — es kann diese Aufgabe übernehmen.

**Das Gateway hat bis hierher bereits relayt, nur unbeabsichtigt.** Eine
Nachricht, deren Absender nicht in der Postfachliste steht, wird unverändert
weitergereicht; der einzige Schutz war die Quell-IP-Prüfung. Wer dort ein
eigenes Netz eintrug — etwa für eine Überwachung — hatte ab diesem Moment ein
offenes Relay: ohne Absenderprüfung, ohne Zielbeschränkung, ohne dass es
irgendwo stand. Der Zugewinn liegt deshalb nicht in der Fähigkeit, sondern in
den Grenzen.

Einzuschalten unter *Einrichtung → Modus & Funktionen*. Drei Grenzen gelten:

* **Netz** — Post wird nur aus ausdrücklich eingetragenen Quellnetzen
  angenommen. Das ist eine eigene Liste, nicht die Quell-IP-Liste unter
  *Erweitert*: Dort geht es darum, wer sich verbinden darf, hier darum, wer
  einliefern darf.
* **Absender** — die Absenderdomäne muss dem eigenen Tenant gehören. Ein
  übernommenes Gerät kann nicht als fremde Firma versenden.
* **Ziel** — Vorgabe sind Empfänger im eigenen Tenant. Nach aussen erst nach
  ausdrücklicher Freigabe; dafür muss zusätzlich der Exchange-Connector das
  Weiterleiten erlauben, sonst antwortet Exchange mit `550 5.7.54`.

Geprüft wird gegen die bekannten **Adressen**, nicht gegen die Domänen: Eine
Adresse der eigenen Domäne, die es nicht gibt, ist kein internes Ziel — Exchange
erzeugte daraus einen Unzustellbarkeitsbericht nach aussen, also doch eine
Zustellung nach draussen.

Das Relay setzt den Rückweg **SMTP Port 25** voraus. Die anderen Rückwege
liefern immer „als" ein Postfach, und ein Gerät hat keines; Graph antwortet in
diesem Fall `ErrorInvalidUser`. Die Bindung ist im Gateway verankert, nicht nur
in der Oberfläche — wer den Modus später umstellt, bekäme sonst ein Relay, das
Post annimmt und anschliessend verwirft. Stattdessen wird sie mit `451`
abgewiesen, sodass das Gerät es nach einer Korrektur erneut versucht.

Kennt das Gateway seine eigenen Postfächer noch nicht, wird ebenfalls mit `451`
abgewiesen. Für die reguläre Postverarbeitung gilt die umgekehrte Richtung
(im Zweifel durchlassen, um den Mailfluss nicht zu unterbrechen) — für ein
Relay wäre sie falsch.

Jede Ablehnung erscheint im Mail-Protokoll unter `relay_abgelehnt`, mit Grund.
Ohne diesen Eintrag wäre ein Gerät, das seit Wochen abgewiesen wird, nur so
lange auffindbar, wie die Protokollzeile im Puffer steht.

Vorgabe ist **aus**. Bestehende Installationen ändern ihr Verhalten nicht.

## v1.8.2 — 2026-08-25 — Werkzeug: Ersteinrichtung im Browser durchgehen

Ergänzung zur Abnahme aus v1.8.1. `tools/ersteinrichtung.py` öffnet den
Einrichtungsassistenten in einem echten Browser und meldet für jeden Schritt,
was ein Mensch dort vorfände: erledigt, noch zu tun, optional — oder auf eine
Person angewiesen, weil eine Anmeldung bei Microsoft ansteht. Zum Schluss ruft
es die Abnahme ab.

Standardmäßig wird **nichts geklickt**. Der Trockenlauf beantwortet zuerst die
Frage, ob der Ablauf überhaupt beschreibbar ist — vor jedem Eingriff in eine
laufende Anlage.

Der Weg über den Browser statt über die Schnittstellen ist Absicht: Die
Oberfläche ist das, was bedient wird. Mehrere Fehler dieser Woche — Eingabefelder
unter ihrer Beschriftung, umbrechende Reiter, ein durch fremden Text zerlegtes
Seitenlayout — wären über die Schnittstellen unsichtbar geblieben.

Für Betreiber ändert sich nichts; das Werkzeug richtet sich an die Entwicklung
und an die Abnahme neuer Installationen.

## v1.8.1 — 2026-08-25 — Abnahme: ist diese Installation betriebsbereit?

Der Einrichtungsassistent prüfte bislang Einzelschritte — ist der Connector
angelegt, sind die Regeln da. Wer alle Häkchen hat, weiß damit aber noch nicht,
ob Post durchläuft. Und die Zustandsprüfung betrachtet jedes Postfach für sich,
nicht die Anlage als Ganzes.

Neu ist deshalb eine **Abnahme** am Ende der Einrichtung. Sie geht die Punkte
durch, die ein laufendes Gateway erfüllen muss: von außen erreichbar,
TLS-Zertifikat gültig, Anmeldung möglich, Exchange erreichbar, mindestens ein
Postfach aktiviert, Rückweg eingerichtet, Verwaltung erreichbar.

**Jeder Punkt nennt, was er nicht abdeckt.** Ob die Anmeldung wirklich
durchläuft, ob der öffentliche Name tatsächlich hierher zeigt, ob ausgehender
Port 25 offen ist — das zeigt erst der Betrieb, und genau das steht dann auch
dabei. Scheitert eine Prüfung selbst, gilt der Punkt als *ungeklärt* und die
Anlage ausdrücklich **nicht** als betriebsbereit. Eine Abnahme, die im Zweifel
grün meldet, wäre schlimmer als keine.

Das Ergebnis lässt sich auch von außen abfragen — Vorarbeit für einen
halbautomatischen Aufbau neuer Gateways, bei dem am Ende nicht jemand
Bildschirme vergleicht, sondern eine Prüfung antwortet.

## v1.8.0 — 2026-08-24 — Release

Sammelfassung der Arbeit seit v1.6.0 (11.07.2026) — 265 Einträge. Die einzelnen
Änderungen stehen unverändert weiter unten; dieser Eintrag markiert nur den
Stand, der als Release veröffentlicht wurde.

**Sprachlich berichtigt:** Ein Postfach ist für S/MIME *aktiviert*, nicht
„eingeschaltet" — eingeschaltet ist ein Schalter. Betraf acht Stellen, darunter
die Meldung nach einer Sammelbestellung. Das Begriffsregister achtet künftig
darauf und unterscheidet dabei die beiden Fälle: „Standard: eingeschaltet" für
einen Schalter bleibt richtig.

**Im Live-Protokoll lässt sich wieder markieren und kopieren.** Auf einem
Telefon war das bislang praktisch unmöglich: Kaum war per langem Tippen etwas
markiert, traf die nächste Zeile ein, die Ansicht sprang ans Ende, und die
Auswahl war weg. Solange eine Auswahl besteht, wird jetzt weder nachgescrollt
noch werden alte Zeilen entfernt — sie bleibt erhalten, bis du daneben tippst.

Zusätzlich gibt es einen Knopf **Kopieren**, der den sichtbaren Inhalt
vollständig in die Zwischenablage legt. Steht die Zwischenablage nicht zur
Verfügung, markiert er stattdessen alles, sodass ein Tippen genügt.

**Fehlermeldungen fremder Systeme konnten die Seite zerlegen.** Auf der
S/MIME-Seite wurde die Antwort einer Zertifizierungsstelle unverändert in die
Seite eingesetzt. Lag dort statt einer kurzen Meldung eine vollständige
Fehlerseite — wie sie eine Zertifizierungsstelle bei einem internen Fehler
zurückgibt —, übernahm der Browser deren Formatvorgaben für die **gesamte
Seite**: Die Überschrift verschwand hinter der Navigation, und ganz nach oben
ließ sich nicht mehr scrollen.

Sichtbar wurde das nur dort, wo ein solcher Fehler gespeichert war. Der Text
wird jetzt maskiert; dasselbe gilt für elf weitere Stellen, an denen Meldungen
fremder Systeme oder des Netzwerks angezeigt werden. Eine Prüfung schlägt
künftig an, bevor so etwas ausgeliefert wird — auch dann, wenn der Text über
Zwischenschritte weitergereicht wird.

Zu tun ist nichts. Wer die Seite bisher verschoben sah, sieht sie nach dem
Update wieder richtig.

**Der Reiter heißt überall gleich.** Sieben Seiten führten ihn als
*Anbindung*, die Seite selbst und alle Verweise darauf als *Anbindung &
Lizenzen*. Wer den Lizenzbereich suchte, fand einen Reiter, der ihn nicht nannte.
Jetzt trägt er überall den vollen Namen; eine Prüfung hält das fest.

**Die Unterreiter der Einstellungen bleiben einzeilig.** Auf schmalen Anzeigen
brachen sie um — bei Telefonbreite auf drei Zeilen, bei 320 Pixeln auf vier, und
nahmen damit mehr Platz ein als der Inhalt darunter. Sie stehen jetzt in einer
Zeile und lassen sich seitwärts wischen.

**Drei Bereiche als nicht erprobt gekennzeichnet.** Interne Gruppen,
benutzerdefinierte Richtlinien und automatische S/MIME-Regeln tragen jetzt einen
Hinweis: Sie sind gebaut, aber nie im Betrieb erprobt. Der Hinweis sperrt
nichts — er sagt, woran du bist, und was zu beachten ist. Bei den S/MIME-Regeln
ausdrücklich, dass eine falsch greifende Regel echte Post unverschlüsselt
hinausgehen lässt; bei den Richtlinien, dass die Zuordnung nur wirkt, wenn beim
Postfach *Vorlagen-Richtlinien* angehakt ist.

**Massenoperationen.** Der Bereich für mehrere Postfächer auf der S/MIME-Seite
heißt jetzt *Massenoperation starten* und beginnt mit der Frage, was geschehen
soll. Zur Wahl steht derzeit eine Aktion — *Zertifikate beantragen* —, und erst
nach ihrer Wahl erscheint der zugehörige Bereich mit Anbieterwahl, Postfachliste,
Vorschau und Lauf.

Am Ablauf ändert sich dadurch nichts. Sichtbar wird nur, dass es sich um ein
Muster handelt: eine Auswahl von Postfächern und eine Aktion darauf. Weitere
Aktionen fügen sich an derselben Stelle ein.

⚠️ **Vor dem Update:** Seit v1.7.160 gelten Signaturvorlagen als Betriebsdaten
und liegen nicht mehr im Repository. Beim Update entfernt Git deshalb die
bislang mitgelieferten Dateien aus `templates/`. Lege vorher unter
*Update & Backup → Backup erstellen* eine Sicherung an; fehlt danach eine
Vorlage, holst du sie unter *Backup wiederherstellen* einzeln zurück. Eigene
Vorlagen sind nicht betroffen.

**Nach dem Update:** den neuen Fassungen der Rechtsdokumente zustimmen, die
Rolle „Signatur-Editor" prüfen, die vier bis v1.7.236 verworfenen Schalter
erneut einstellen und die Postfach-Zuordnung auf die unveränderliche Kennung
umstellen. Einzelheiten in den jeweiligen Einträgen.

## v1.7.248 — 2026-08-24 — README: falsche Vorgabe, entfallenes Merkmal, fehlende Themen

Beide Fassungen der Übersicht führten **`graph` als Vorgabe** für den Rückweg an
Exchange — tatsächlich ist es seit jeher `smtp`. Wer sich danach richtete, ging
von einem anderen Ausgangszustand aus, als das Gateway ihn tatsächlich hat.

Ebenfalls entfernt: die Anleitung zu einem separaten SMTP-Hostnamen. Dieses
Merkmal ist mit v1.4.91 entfallen; der Absatz beschrieb einen Weg, den es nicht
mehr gibt, samt Verweis auf einen Assistentenschritt, den es ebenfalls nicht
mehr gibt.

Neu aufgenommen ist der Abschnitt zu **Port 587** — er fehlte vollständig, und
genau daraus entstand wiederholt das Missverständnis, es gebe einen „587-Modus".
Es gibt keinen: Port 587 kommt innerhalb von `graph` und `imap` zum Zug, für
Post, die Exchange in Teilnachrichten aufgeteilt hat. Der Wert `smtp587` ist ein
Altname für `imap` und macht IMAP, kein SMTP.

Außerdem nachgetragen: Sammelbestellung von Zertifikaten, heller und dunkler
Modus, Bedienbarkeit auf Telefonbreite.

Die Prüfung genannter Vorgabewerte umfasst jetzt auch die Übersicht — sie
veraltet schneller als die Oberfläche, weil sie seltener angefasst wird.

## v1.7.247 — 2026-08-24 — Lizenzfeld nennt die kostenpflichtigen Postfächer

Beim Abschluss eines Abos war die **Gesamtzahl** der Postfächer einzutragen,
einschließlich der hundert freien — wer zwanzig zusätzliche wollte, musste 120
eintragen und selbst rechnen. Vorbelegt war das Feld zudem mit einem Wert
oberhalb der Freigrenze, also mit einer Kaufabsicht, die niemand geäußert hatte.

Das Feld nennt jetzt die **kostenpflichtigen** Postfächer und beginnt bei 0.
Wer die Freigrenze noch nicht überschreitet, sieht dort eine Null und kauft
nichts. Wer sie überschreitet, sieht genau den überziehenden Teil. Für die
Mengenänderung eines laufenden Abos gilt dasselbe.

An der Abrechnung ändert sich nichts — die Umrechnung geschieht im Hintergrund
und an einer einzigen Stelle.

**Zustimmung zu den Bedingungen der Zertifizierungsstelle sichtbar.** Unter
*Anbindung → Rechtliche Dokumente* war nicht zu erkennen, ob und wofür ihnen je
zugestimmt wurde. Sie standen dort nicht, weil die Liste die eigenen Dokumente
führt — versioniert und mit Prüfsumme —, während die Bedingungen der
Zertifizierungsstelle beim jeweiligen Anbieter liegen.

Jetzt steht dort ein eigener Eintrag: ob zugestimmt wurde, wann und für welchen
Bezugsweg. Fehlt die Zustimmung, wird erklärt, wo sie entsteht — und dass ohne
sie jede Bestellung abgelehnt wird, sofern der Anbieter Bedingungen führt.

## v1.7.246 — 2026-08-24 — Eingabefelder stehen wieder neben ihrer Beschriftung; SSO-Prüfung fragt nach

**Dreizehn Eingabefelder standen unter ihrer Beschriftung**, obwohl daneben
reichlich Platz war — unter anderem Portal-Basis-URL, Sammeladresse, Firmenname,
beide Schlüsselwort-Felder, Zugangscode und Key-Vault-Modus. Ursache war nicht
die Fensterbreite, sondern der Erklärtext daneben: Er bestimmte die Spaltenbreite
und sprengte damit die Zeile. Auf schmalen Anzeigen bleibt der Umbruch wie
gehabt erwünscht und unverändert.

Die drei zuletzt hinzugekommenen Abschnitte unter *Einstellungen → Erweitert*
hatten außerdem einen anderen Rand als die übrigen Karten und sind jetzt
angeglichen.

**„SSO-Login funktioniert" war zu viel behauptet.** Die Einrichtungsseite
schloss das aus einem Abgleich mit ihrer eigenen Aufzeichnung der
Anwendungsregistrierung — wer in Azure etwas ändert, bekam davon nichts mit.

An dieser Stelle steht jetzt, was tatsächlich bekannt ist, sowie eine Prüfung,
die bei Microsoft **live nachfragt** und jeden Schritt einzeln ausweist: Ist die
Rückadresse dort hinterlegt? Existiert die Anwendung noch? Ist überhaupt ein
Konto zugelassen — ohne das scheitert die Anmeldung, egal wie sauber alles
andere ist. Weicht die hinterlegte Aufzeichnung vom Stand in Azure ab, wird sie
dabei nachgezogen.

Ausdrücklich dabei steht auch, was die Prüfung *nicht* zeigen kann:
Zustimmungsrichtlinien, bedingten Zugriff und gesperrte Konten sieht sie nicht —
ob die Anmeldung durchläuft, zeigt erst ein Versuch.

## v1.7.245 — 2026-08-24 — Genannte Vorgabewerte werden gegen die Vorgaben geprüft

An zwölf Stellen nennt die Oberfläche einen Vorgabewert — „Vorgabe 25", „Standard:
aus", „Vollständige Empfängerliste (Standard)". Solche Angaben veralten still:
Wird die Vorgabe geändert, bleibt der Text stehen, und der Betreiber stellt etwas
ein, weil er den Ausgangszustand zu kennen glaubt. Das ist irreführender als gar
keine Angabe.

Diese zwölf Zusagen werden jetzt bei jedem Testlauf gegen die tatsächlichen
Vorgaben geprüft — und zwar in beide Richtungen: Weicht die Vorgabe ab, schlägt
die Prüfung an; verschwindet oder ändert sich der Erklärtext, ebenfalls. Sonst
bewachte sie eine Zusage, die niemand mehr macht.

Alle zwölf stimmen; es war nichts zu berichtigen. Die Prüfung sichert den
Zustand für künftige Änderungen.

Nicht abgedeckt bleibt, was sich nicht auf einen Vorgabewert reduzieren lässt —
etwa die Frage, ob ein beschriebener Ablauf tatsächlich so abläuft. Dafür braucht
es weiterhin einen Test je Zusage.

## v1.7.244 — 2026-08-24 — Ein Begriff, eine Schreibweise

Im Einrichtungsassistenten stand beim S/MIME-Haken „Bei Graph-only-Modus
automatisch deaktiviert". Einen solchen Modus gibt es nicht — er heißt
**Graph API**, und Port 587 kommt darin sehr wohl zum Zug. Der Satz nennt jetzt
den richtigen Namen und beschreibt zudem vollständig, was geschieht: Der Haken
wird entfernt **und** lässt sich nicht setzen.

Damit sich Benennungen nicht erneut auseinanderentwickeln, führt das Repository
ein Register verbindlicher Begriffe. Es beschreibt zu jedem Begriff die gültige
Schreibweise, die überholten Varianten und die Stellen, an denen eine Ausnahme
gilt — jeweils mit Begründung. Eine Prüfung schlägt an, sobald irgendwo eine
überholte Bezeichnung auftaucht.

Ausdrücklich unbeanstandet bleiben zwei Fälle, in denen ein alter Name zu Recht
steht: Vergleiche im Programmtext, die eine bestehende Konfiguration weiterhin
lesen müssen, und Stellen, die den alten Namen gerade erklären. Ohne diese
Unterscheidung hätte die Prüfung elf einwandfreie Stellen bemängelt, um eine
fehlerhafte zu finden — und wäre damit zu Recht ignoriert worden.

## v1.7.243 — 2026-08-24 — Umstellung auf dauerhafte Postfach-Zuordnung wird angeboten

Postfächer lassen sich auf zwei Arten zuordnen: über ihre E-Mail-Adresse oder
über ihre unveränderliche Kennung. Die zweite Art ist die bessere — wird eine
Adresse geändert oder ein Postfach umbenannt, bleibt die Zuordnung bestehen. Bei
der ersten geht sie verloren, und Signatur wie S/MIME greifen anschließend
stillschweigend nicht mehr.

Der Weg zur Umstellung war seit Längerem vorhanden, aber an keiner Stelle
bedienbar. Wer ihn gebraucht hätte, konnte ihn nicht finden.

Die Postfachverwaltung zeigt ihn jetzt an — allerdings nur, solange etwas
aussteht. Vor der Umstellung lässt sich ansehen, was sich ändern würde:
wie viele Einträge umgestellt und wie viele zusammengeführt werden, und
insbesondere, für welche Einträge es in Exchange keine Entsprechung mehr gibt.
Solche Einträge bleiben unangetastet und sind einzeln zu prüfen. Die
Einstellungen je Postfach bleiben in jedem Fall erhalten.

**Entfernt:** Vier Schnittstellen ohne jede Bedienung. Eine davon wertete den
Changelog vor einem Update ein zweites Mal aus — mit einem eigenen
Versionsvergleich, der von dem tatsächlich benutzten abweichen konnte. Die
übrigen drei lieferten Angaben, die nirgends angezeigt wurden.

Neu ist eine Prüfung, die genau das künftig beim Entstehen meldet: Sie
vergleicht alle Schnittstellen gegen die Oberfläche und schlägt an, sobald eine
davon nirgends aufgerufen wird. Ausnahmen — etwa was das Outlook-Add-in selbst
lädt — sind namentlich und mit Begründung hinterlegt.

## v1.7.242 — 2026-08-24 — Protokoll: Fehlerstufe wieder brauchbar

Fremde Rechner suchen das Internet fortwährend nach offenen Mailservern ab. Ihre
Verbindungen scheitern hier an der Verschlüsselungsaushandlung, noch bevor
irgendetwas übergeben wird — geschadet hat das nie, denn eingeliefert werden
kann darüber nichts.

Protokolliert wurde jeder dieser Abbrüche jedoch als **Fehler samt vollständiger
Fehlerspur**. Auf einem seit vier Wochen laufenden Gateway waren dadurch 143 von
144 Einträgen der Stufe „Fehler" Suchverkehr aus dem Netz. Wer einen echten
Betriebsfehler suchte, musste ihn zwischen den Scannern finden — die Stufe war
als Suchmerkmal wertlos.

Solche Abbrüche erscheinen jetzt als **eine Zeile auf Stufe „Information"**, mit
Gegenstelle und Grund. Sichtbar bleiben sie also; wer Suchverkehr beobachten
will, findet ihn weiterhin. Alles andere bleibt unverändert Fehler mitsamt
Fehlerspur — ein Filter, der zu viel verschluckt, wäre schlimmer als das
Rauschen, das er beseitigt.

## v1.7.241 — 2026-08-24 — Gestörter Katalogabruf sah aus wie „keine Anbieter"

Die Liste der Zertifizierungsstellen kommt von der Betreiber-Gegenstelle. Ist
der Abruf gestört, gilt weiter der zuletzt bekannte Stand — richtig so. Nach
einem Neustart gibt es diesen Stand jedoch nicht, und die Anbindungsseite zeigte
ihren Abschnitt dann gar nicht erst an. Zu sehen war keine Störung, sondern
schlicht keine einzige Zertifizierungsstelle.

An dieser Stelle steht jetzt ein Hinweis: ob überhaupt schon einmal ein Abruf
gelungen ist, woran der letzte gescheitert ist und wann. Dass das Gateway es
selbsttätig erneut versucht, steht dabei — und ebenso, was zu prüfen ist, wenn
es dabei bleibt.

Am Verhalten ändert sich nichts. Sichtbar wird nur der Unterschied zwischen
„es gibt nichts" und „es ließ sich nicht abrufen".

## v1.7.240 — 2026-08-24 — Fehlende Nur-Text-Fassung einer Vorlage ist jetzt sichtbar

Zu jeder Signaturvorlage gehören zwei Fassungen: eine formatierte und eine reine
Textfassung für Empfänger, deren Programm keine Formatierung anzeigt. Fehlt die
Textfassung, setzt das Gateway die der **Standardsignatur** ein — im Textteil
trägt die Nachricht dann nicht die zugewiesene Vorlage, sondern eine andere.

Bemerkt hat das niemand: Im Vorlagen-Editor erschien lediglich ein leeres
Textfeld, und ein leeres Feld sieht aus wie eine Entscheidung. Der Hinweis
darauf stand ausschließlich im Protokoll.

Der Editor sagt es jetzt an Ort und Stelle, mitsamt der Folge. Am Verhalten
ändert sich nichts — der Rückfall ist richtig, eine Nachricht ganz ohne Textteil
wäre schlechter. Wer die Textfassung bewusst weglässt, behält sie weiterhin weg;
er weiß nun, was das bedeutet.

**Aufgeräumt:** Eine mit v1.4.91 entfernte Einstellung (`SMTP_HOSTNAME`) war nie
als entfallen vermerkt worden. Sie blieb dadurch in `settings.json` stehen und
wurde bei jedem Start als unbekannt gemeldet, ohne dass sie je jemand entfernte.
Der nächste Start räumt sie auf.

## v1.7.239 — 2026-08-24 — Protokollmeldung nannte einen Weg, der nicht gegangen wurde

Betrifft die Zustellung eingehender Post von externen Absendern (siehe
v1.7.238). Die Protokollzeile „Sender … is external — SMTP submit" wurde
geschrieben, bevor der erste von vier Zustellwegen überhaupt versucht wurde, und
benannte nur diesen einen. Entfiel er — was ohne
hinterlegtes Relaispostfach immer der Fall ist —, blieb das unsichtbar, weil die
entsprechende Meldung nur auf der Stufe „Debug" erschien. Im Protokoll sah es
dadurch so aus, als sei über Port 587 zugestellt worden. Beide Meldungen nennen
jetzt, was tatsächlich geschieht.

## v1.7.238 — 2026-08-24 — Eingehende Post von außen wurde falsch verpackt zugestellt

Erreicht eine Nachricht von einem externen Absender das Gateway und lässt sie
sich nicht auf dem üblichen Weg zustellen, schreibt das Gateway sie unmittelbar
in das Postfach des Empfängers. Dafür gibt es zwei Wege: die Nachricht
unverändert im Originalformat, oder — als Notbehelf — ein Nachbau aus ihren
Einzelteilen. Der erste Weg wurde falsch kodiert und von Exchange jedes Mal
abgelehnt, sodass immer der Notbehelf griff.

Sichtbar wurde das für Empfänger in **Outlook Classic**: Nachgebaute Nachrichten
erscheinen dort ohne Formatierung, im Extremfall als leere weiße Fläche.
Anlagen und die ursprüngliche Struktur der Nachricht gehen dabei ebenfalls
verloren. Betroffen war ausschließlich dieser eine Zustellweg — regulär über
Exchange zugestellte Post nie.

Ursache war eine Verwechslung bei der Kodierung: Der Schnittstelle wurde die
Nachricht unkodiert übergeben, obwohl sie sie kodiert erwartet. Die
Fehlermeldung von Exchange benennt das eindeutig, führte aber nur zum stillen
Rückfall auf den Notbehelf statt zu einem Abbruch. Der Weg ist damit erstmals
funktionsfähig; zu tun ist nichts.

## v1.7.237 — 2026-08-23 — Acht bisher verborgene Einstellungen sind jetzt bedienbar

Fortsetzung der Bestandsaufnahme aus v1.7.236. Zehn Einstellungen wirkten im
Betrieb, ohne dass sie irgendwo einzustellen waren — sie ließen sich nur direkt
in `data/settings.json` ändern. Acht davon haben jetzt einen Platz in der
Oberfläche, eine ist entfallen, eine bleibt bewusst der Konfigurationsdatei
vorbehalten.

**Einstellungen → Allgemein → Benachrichtigungen**

* *Empfängerzertifikat wartet auf Freigabe* — die Meldung an die Verwaltung,
  wenn erstmals ein Zertifikat mit unbekanntem Aussteller eintrifft. Alle
  übrigen Meldungen dieser Gruppe waren abschaltbar, diese nicht.
* *Nachrichten an Postfachinhaber* — eigener Abschnitt, weil diese Nachrichten
  nicht an die Verwaltung gehen, sondern an die Betroffenen selbst. Wird der
  Haken entfernt, erfährt ein Postfachinhaber nichts von einer Bestellung, die
  auf seine Bestätigung wartet.

**Einstellungen → S/MIME**

* *Sammeladresse* (unter „Erweiterte Einstellungen") — wer eine signierte
  Nachricht dorthin schickt, hinterlegt sein Zertifikat; die Nachricht selbst
  wird verworfen. Für den Alltag nicht nötig, weil Zertifikate ohnehin aus jeder
  eingehenden signierten Nachricht übernommen werden.

**Einstellungen → Erweitert**

* *SMTP-Smarthost* — der Port des Rückwegs im Modus „SMTP Port 25". Er wurde
  bisher nur in einem Erklärtext angezeigt.
* *SMTP-Übermittlung (Port 587)* — Server, Port, Relaispostfach und die
  Möglichkeit, eine eigene Anwendungskennung zu hinterlegen. Diese vier Werte
  tragen den Weg, über den aufgeteilte Nachrichten zugestellt werden; er war
  vollständig unsichtbar, was eine Fehlersuche in die falsche Richtung geschickt
  hat.
* *Ausweichweg bei gescheiterter Graph-Zustellung* — bisher nur in der Datei
  änderbar. Der Abschnitt erklärt auch, was ohne Ausweichweg geschieht: Das
  Gateway meldet einen vorübergehenden Fehler, Exchange behält die Nachricht und
  versucht es erneut. Verloren geht nichts.

**Entfallen: eine zweite Adressangabe.** Die Frage, unter welcher Adresse das
Gateway von außen erreichbar ist, wurde an drei Stellen mit vier verschiedenen
Quellen und drei verschiedenen Rangfolgen beantwortet. Auf einem Gateway, bei
dem nur der öffentliche Name hinterlegt war, baute der Zeitplaner deshalb
`https://localhost:8080/…` — und genau diese Adresse ging als
Erneuerungs-Link an die Postfachinhaber. Die Anmeldung fand denselben Rechner
korrekt, weil sie eine andere Rangfolge benutzte. Es gilt jetzt überall
dieselbe: eingetragene Außenadresse, sonst öffentlicher Name, sonst die Domain
des Zertifikats. Ein vorhandener Wert der entfallenen Einstellung wird beim
Start automatisch übernommen; zu tun ist nichts.

Für Anmelde-Rückadressen bleibt die Domain des Zertifikats ausdrücklich außen
vor — sie steht nicht in der Anwendungsregistrierung, und eine Abweichung dort
führt zu einer Fehlermeldung beim Anmelden statt zu einem funktionierenden Weg.

**Nur in der Konfigurationsdatei:** `RELAY_USER` und `RELAY_PASSWORD` für einen
vorgeschalteten Relay, der eine Anmeldung verlangt. Der Regelfall braucht das
nicht — Exchange erkennt das Gateway am TLS-Zertifikat des Connectors. Ein
weiteres Kennwortfeld in der Oberfläche schafft für diesen seltenen Fall mehr
Angriffsfläche als Nutzen. Der Abschnitt „SMTP-Smarthost" nennt den Weg
trotzdem, damit er nicht unbemerkt bleibt.

**Weiterer Befund.** Der IMAP-Zustellweg benutzte die Servereinstellung der
SMTP-Übermittlung als IMAP-Adresse mit. Wirkungslos blieb das nur, weil beide
Namen bei Microsoft auf dieselben Server zeigen — sobald jemand einen eigenen
Übermittlungsserver einträgt, hätte der IMAP-Weg dorthin verbunden. Da die
Einstellung mit dieser Fassung bedienbar wird, ist die Kopplung aufgelöst.

Ebenfalls berichtigt: Drei Testdateien legten einen Prüfzeitpunkt fest, statt
ihn zu berechnen. Die damit erzeugten Sperrlisten und Zertifikate liefen ab,
sodass Prüfungen an einem Stichtag fehlschlugen, ohne dass sich etwas geändert
hatte — bei einer Datei war dieser Tag bereits erreicht, bei zwei weiteren wäre
er 2027 gekommen.

## v1.7.236 — 2026-08-23 — Vier Schalter der Oberfläche wurden beim Speichern verworfen

Vier Einstellungen wurden in der Weboberfläche angeboten und im Betrieb
ausgewertet, waren aber nirgends mit einer Vorgabe hinterlegt. Das Speichern
nimmt nur Schlüssel an, die dort deklariert sind — die vier fielen jedes Mal
heraus. Die Rückmeldung lautete trotzdem „gespeichert", und beim nächsten
Aufruf stand wieder der alte Wert.

Betroffen:

* **Signatur → Bilder in der Signatur.** Die Auswahl zwischen Anhang (CID),
  eingebettet und automatisch blieb wirkungslos; es galt immer „automatisch".
  Wer wegen iOS Mail bei verschlüsselten Nachrichten auf „eingebettet"
  umgestellt hatte, bekam die Umstellung nicht.
* **Signatur → keine zweite Signatur im selben Verlauf.** Ließ sich nicht
  abschalten; die Unterdrückung war immer aktiv.
* **S/MIME → Marken aus dem Betreff entfernen.** Ebenfalls nicht abschaltbar.
* **Erstinstallations-Hinweis wegklicken.** Der Hinweis kehrte nach jedem
  Neuladen zurück.

Die Vorgaben sind so gesetzt, dass sich am Verhalten nichts ändert: Es gilt
weiter genau der Wert, den die auswertende Stelle bisher ersatzweise einsetzte.
Neu ist allein, dass ein Umstellen jetzt erhalten bleibt. Wer einen der Schalter
bisher vergeblich umgelegt hat, stellt ihn nach dem Update erneut ein.

**Wie das unbemerkt bleiben konnte.** Alle bisherigen Prüfungen fragen, ob eine
Funktion tut, was sie soll. Keine fragte, ob das Bedienelement daneben denselben
Schlüssel meint wie der auswertende Code. Das Gateway führt deshalb jetzt ein
Verzeichnis aller Einstellungen: Jede ist eingeordnet — bedienbare Option,
Sammlung, Geheimnis, entstehender Zustand oder ausdrücklich nur in der
Konfigurationsdatei erreichbar. Eine Prüfung verlangt, dass jede bedienbare
Einstellung einen Ort in der Oberfläche hat, den es wirklich gibt, dass jede
Ausnahme begründet ist und dass kein Schlüssel benutzt wird, der keine Vorgabe
hat. Der zuletzt genannte Punkt hätte alle vier Fälle beim Entstehen gemeldet.

Bei derselben Bestandsaufnahme fiel weiter auf: Die Vorschau im Vorlagen-Editor
las den Namen der Zertifizierungsstelle aus einer Einstellung, die es nicht gab,
und setzte deshalb immer einen Ersatztext ein — in der versandten Nachricht kam
der Name schon immer aus der jeweiligen Bestellung. Der Zugriff ist entfernt.
Zehn Einstellungen sind heute nur in der Konfigurationsdatei erreichbar; sie
sind im Verzeichnis einzeln benannt und begründet, und ihre Anzahl kann nur noch
sinken.

## v1.7.235 — 2026-08-23 — Berichtigte Beschreibungen im Quelltext

Nur Kommentare — am Verhalten ändert sich nichts. Wer den Quelltext liest, fand
bisher an mehreren Stellen eine irreführende oder schlicht falsche Darstellung
der Zustellwege.

Der Kopf des Moduls für die SMTP-Übermittlung behauptete, der Absender einer
eingehenden Nachricht bleibe unverändert. Tatsächlich wird er auf das
Relaispostfach umgeschrieben; die echte Adresse überlebt nur in der
Antwortadresse. Genau umgekehrt verhält es sich beim ausgehenden Weg, der
nichts umschreibt — beide Wege liegen in derselben Datei, und die Überschrift
nannte nur den seltener benutzten.

Ebenso stand über den zugehörigen Einstellungen nur der eingehende
Verwendungszweck, und an zwei Stellen im Einrichtungsassistenten wurde der
veraltete Modusname verwendet.

## v1.7.234 — 2026-08-22 — Port 587 wird benannt, wo er wirkt

Die Oberfläche sprach an einer Stelle von einem „587-Modus". Den gibt es
nicht: Zur Wahl stehen SMTP Port 25, Graph API und IMAP + Graph. Port 587 ist
kein eigener Modus, sondern ein Sonderweg innerhalb der beiden letztgenannten —
und er stand nirgends erklärt.

Der Text zu gemischten Mails sagt jetzt, was tatsächlich geschieht: Bei einer
Mail an interne und externe Empfänger zugleich versucht das Gateway die
Zustellung zuerst über authentifizierte SMTP-Übermittlung auf Port 587, als der
ursprüngliche Absender. Nur SMTP trennt Zustellempfänger und angezeigte
Empfänger voneinander; Graph kann das nicht. Gelingt es, bleibt
Antworten-an-Alle vollständig und die Einstellung für gemischte Mails ohne
Wirkung. Voraussetzung ist die Anwendungsberechtigung `SMTP.SendAsApp` — fehlt
sie, greift die Einstellung.

Auch die Modusauswahl im Einrichtungsassistenten benennt das jetzt, bei beiden
betroffenen Modi. Im Modus SMTP Port 25 stellt sich die Frage nicht: Dort läuft
die Zustellung ohnehin über SMTP.

Am Verhalten ändert sich nichts — nur an dem, was darüber zu lesen ist.

## v1.7.233 — 2026-08-21 — Anmeldung als eigenes Modul

Die Anmeldung — über den Microsoft-Dienst, das örtliche Kennwort als Notzugang,
die Abmeldung — sowie die Verwaltung der Zugangsberechtigten stehen jetzt für
sich statt in der Hauptdatei.

Damit liegt an einem Ort, was über den Zugang zum Gateway entscheidet. Zwei
Adressen sind dabei bewusst ohne Anmeldeprüfung erreichbar, weil vor der
Anmeldung noch keine Sitzung besteht; sie sind in der Prüfung namentlich
aufgeführt, damit das eine Entscheidung bleibt und keine Lücke wird.

Am Verhalten ändert sich nichts; die Routentabelle ist Adresse für Adresse
unverändert.

## v1.7.232 — 2026-08-21 — Betrieb und Selbst-Aktualisierung als eigene Module

Zwei weitere Gruppen aus der Hauptdatei gelöst: der laufende Betrieb (Zustand,
Wartungsmodus, zurückgehaltene Post, Protokolle) und die Selbst-Aktualisierung
(Systemangaben, verfügbare Ausgaben, Aktualisierungslauf, Unterstützungspaket).

Der Protokollstrom, den beide Seiten brauchen — die Anwendung sammelt die
Zeilen ein, die Betriebsansicht liest sie aus —, liegt jetzt im gemeinsamen
Fundament. Ein Zugriff aus der einen Datei in die andere hätte einen
Ringschluss ergeben.

Am Verhalten ändert sich nichts; die Routentabelle ist Adresse für Adresse
unverändert.

## v1.7.231 — 2026-08-21 — Signaturvorlagen als eigenes Modul

Die Verwaltung der Signaturvorlagen — anlegen, umbenennen, kopieren, löschen,
in Bausteine zerlegen, Vorschau — lag bislang mitten in einer Datei mit über
dreitausend Zeilen. Sie ist jetzt für sich, zusammen mit den Nachrichten an
Postfachinhaber, die technisch dieselben Vorlagen sind und im selben Editor
bearbeitet werden.

Am Verhalten ändert sich nichts: Es wurde ausschliesslich umsortiert. Die
Routentabelle vor und nach dem Umbau ist Adresse für Adresse identisch — dafür
gibt es eine eigene Prüfung.

## v1.7.230 — 2026-08-21 — Speicheranzeige auch für Listen und Regeln

Vier Speichern-Knöpfe zeigten bisher nicht an, ob etwas zu sichern ist:
Benutzer-Overrides, eigene Variablen, S/MIME-Regeln und die Wahl des
Key-Vault-Modus. Ihre Felder stehen nicht fest — die Zeilen entstehen beim
Bearbeiten, und die Modus-Wahl ist eine Auswahlgruppe.

Die Anzeige überwacht jetzt wahlweise einen ganzen Bereich statt einzelner
Felder. Damit gilt auch dort: Der Knopf bleibt grau, solange nichts geändert
wurde, meldet sich nach einer Änderung und bestätigt das Sichern. Eine neu
hinzugefügte Zeile zählt als Änderung, auch wenn sie noch leer ist — sonst
wäre „drei leere Felder" derselbe Stand wie „keine Felder".

Die Wahl des Key-Vault-Modus schreibt ihre Einstellung nun über denselben Weg
wie alle übrigen Felder; ihre Rückmeldung wurde bisher eigenständig eingefärbt
und war im Dunkelmodus schlecht lesbar.

## v1.7.229 — 2026-08-21 — Bestätigung der E-Mail-Adresse läuft ohne offenen Browser

Eine Zertifizierungsstelle stellt erst aus, wenn jemand den Link in ihrer
Bestätigungsmail angeklickt hat. Das Gateway kann das übernehmen — bisher
allerdings nur, solange eine S/MIME-Seite im Browser offen war: Deren
Fortschrittsanzeige hat die Bestätigung angestossen.

Für eine einzelne Bestellung, bei der jemand zusieht, genügt das. Bei einer
Sammelbestellung über viele Postfächer nicht, und beim automatischen Bestellen
schon gar nicht — dort sieht niemand zu, die Bestätigung unterblieb also
immer. Die Zusage „läuft ohne Zutun" hing damit an einer Bedingung, die
nirgends stand: dass der Browser offen bleibt.

Der Hintergrunddienst übernimmt das jetzt. Er bestätigt offene Bestellungen,
für die das eingeschaltet ist, und fragt erst danach ihren Zustand ab —
andersherum fände er nichts Neues. Jede Bestellung wird höchstens einmal
bestätigt; ein Fehlschlag bei einem Postfach hält die übrigen nicht auf.

**Neu im Sammelvorgang: „E-Mail-Adressen automatisch bestätigen"**, vorbelegt
mit ja. Die Rückfrage vor dem Start benennt beide Fälle ausdrücklich — entweder
liest das Gateway die Bestätigungsmail im jeweiligen Postfach, oder jeder
Postfachinhaber muss den Link in seiner Mail selbst anklicken. Beim
automatischen Bestellen ist die Bestätigung Teil derselben Entscheidung: Wer
sie einschaltet, will sie zu Ende laufen sehen.

Damit läuft eine Sammelbestellung vom Auswählen bis zum eingespielten
Zertifikat ohne weiteren Handgriff.

## v1.7.228 — 2026-08-20 — Sammelbestellung: drei Fehler aus dem ersten echten Lauf

Der erste Sammellauf über mehrere Postfächer hat drei Fehler zutage gefördert,
die keine der bisherigen Prüfungen zeigen konnte.

**Bestellungen scheiterten an der fehlenden Zustimmung zu den Bedingungen der
Zertifizierungsstelle.** Bei der Einzelbestellung wird sie über einen Dialog
eingeholt; Sammellauf und automatische Bestellung kannten ihn nicht und gaben
gar keinen Beleg mit. Die Zertifizierungsstelle lehnte daraufhin jede
Bestellung einzeln ab. Beide Wege holen die Zustimmung jetzt ein — der
Sammellauf einmal für den ganzen Lauf, die automatische Bestellung beim
Einschalten, denn dort wird die Zertifizierungsstelle gewählt. Fehlt der Beleg,
startet gar kein Lauf: Was für alle Bestellungen gleichermassen gilt, gehört
vor den Lauf und nicht in jede einzelne Fehlermeldung.

**Ein Lauf bestellte auch für Postfächer, die bereits versorgt waren.** Die
Vorschau wies sie korrekt als übersprungen aus, der Lauf arbeitete jedoch die
übergebene Auswahl ab. Bei einem kostenpflichtigen Bezugsweg entstünde so eine
bezahlte Bestellung für ein Postfach, das schon ein Zertifikat hat — sichtbar
erst auf der Rechnung. Zusätzlich wird jetzt unmittelbar vor jeder einzelnen
Bestellung noch einmal nachgesehen: Ein Lauf über hundert Postfächer dauert
Minuten, in denen ein Zertifikat aus anderer Quelle eintreffen kann.

**Die Rückfrage vor dem Aktivieren erschien nie.** Beim Einschalten von S/MIME
für mehrere Postfächer sollte vorab genannt werden, wie viele Zertifikate
bestellt und welcher Betrag abgebucht wird. Die Auskunft prüfte jedoch gegen
die gespeicherte Konfiguration — in der die Postfächer noch nicht stehen, weil
sie gerade erst eingeschaltet werden. Sie meldete deshalb null Bestellungen und
die Rückfrage unterblieb, während der Lauf danach trotzdem startete.

## v1.7.227 — 2026-08-20 — Oberflächen-Tests

Die Prüfungen dieses Projekts lesen bislang Quelltext. Für die Oberfläche
genügt das nicht: Ob ein Ankreuzfeld neben seiner Beschriftung steht, ob ein
Knopf sichtbar ist, ob eine Zeilenbegrenzung greift, entscheidet sich erst aus
HTML, CSS und JavaScript zusammen.

Neu sind daher Tests, die einen Browser fernsteuern. Sie prüfen unter anderem
die Darstellung auf schmalen Anzeigen mit vergrößerter Schrift, das Kürzen
langer Erklärtexte samt Wirkung des Schalters, die Speicheranzeige und die
Menüpunkte je Rolle. Jeder dieser Punkte steht für einen Fehler, der zuvor
aufgetreten ist.

Am Produkt ändert sich nichts.

## v1.7.226 — 2026-08-19 — Der Speichern-Knopf kommt zum Benutzer

Zwischen einem geänderten Feld und dem zugehörigen Knopf lagen auf einem
Telefon bis zu **zwei Bildschirmhöhen** — bei den Benachrichtigungen 1740
Pixel, bei S/MIME 1313. Wer oben etwas änderte, scrollte an fremden
Speichern-Knöpfen vorbei, um den eigenen zu finden.

Sobald etwas ungesichert ist, erscheint deshalb am unteren Rand eine Leiste:
„Eine Änderung ist noch nicht gespeichert" mit Knopf. Sie zählt mit, wenn
mehrere Abschnitte offen sind, und speichert erst auf Klick — ein „Speichern",
das ungefragt fremde Abschnitte mitnimmt, wäre dieselbe Überraschung, die an
anderer Stelle vermieden wurde. Der Knopf am Abschnitt bleibt, damit die
Zuordnung sichtbar ist; die Leiste erspart nur den Weg.

**Lange Erklärtexte werden jetzt auch dort gekürzt, wo sie als `span`
ausgezeichnet sind.** Die Kürzung auf zwei Zeilen mit „mehr" galt bisher nur
für Absätze und Blöcke; auf den Einstellungsseiten stehen Hinweise aber
regelmässig als `span` unterhalb des Feldes. Zwei davon liefen auf schmalen
Anzeigen über vier Zeilen, ohne je einen Schalter zu bekommen. Ob ein Hinweis
gekürzt wird, entscheidet nun seine tatsächliche Darstellung — kurze Hinweise
neben einem Feld bleiben wie bisher unangetastet.

## v1.7.225 — 2026-08-19 — Speichern: erkennbar, ob und wo

Auf den Einstellungsseiten war nicht zu erkennen, ob eine Änderung noch
gesichert werden muss. Manche Felder wirkten sofort, andere verlangten einen
Knopfdruck — beide sahen gleich aus. Wer den Knopf übersah, verlor seine
Eingabe beim nächsten Seitenwechsel.

**Speichern-Knöpfe sind jetzt gesperrt, solange nichts geändert wurde.** Sobald
etwas geändert ist, werden sie bedienbar, und daneben steht „noch nicht
gespeichert". Nach dem Sichern erscheint kurz „gespeichert". Ein ausgegrauter
Knopf ist damit eine Aussage: Es gibt nichts zu sichern. Wer die Seite mit
offenen Änderungen verlässt, wird vom Browser gefragt.

Betrifft die Einstellungen zu Benachrichtigungen, Zugangsdaten, Signatur,
Website-Feld, S/MIME, automatischer Zertifikatsbestellung, Gateway-Name,
gemischten Empfängern, SMTP-Freigabeliste, Protokollierung und Let's Encrypt.

**Die Meldung „gespeichert" erschien bisher auch dann, wenn der Server die
Änderung abgelehnt hatte.** Die dafür zuständige Funktion gab es in vier
Fassungen; drei davon werteten die Antwort nicht aus. Jetzt gibt es eine
gemeinsame Fassung, die den Erfolg zurückmeldet.

**Der Konfigurationsimport fragt nach.** Bisher genügte die Auswahl der Datei:
Der Import lief sofort und ersetzte alle Einstellungen. Die Wiederherstellung
einer Sicherung direkt daneben fragte seit jeher nach — ausgerechnet der
folgenreichere Vorgang tat es nicht.

**Beide Wege zum Speichern prüfen jetzt gleich streng.** Einer der beiden
allgemeinen Endpunkte übernahm bisher jeden übergebenen Schlüssel, auch
unbekannte; sie blieben dauerhaft in der Konfigurationsdatei stehen. Unbekannte
Schlüssel werden nun verworfen und protokolliert.

Zu tun ist nichts.

## v1.7.224 — 2026-08-19 — Unvollständige Anbieterliste, Bedienung nachgebessert

**In Auswahlfeldern fehlten Zertifizierungsstellen.** Der Anbieterkatalog liegt
in einem Zwischenspeicher, den ein Hintergrunddienst regelmässig füllt. Ein
frisch gestarteter Dienst hat ihn noch nicht, und war die Betreiber-Gegenstelle
beim Start kurz nicht erreichbar, bleibt er leer. Die Auswahl zeigte dann nur
die örtlichen Bezugswege — was aussieht wie „gibt es nicht" statt „noch nicht
geladen". Betroffen waren die S/MIME-Seite (und damit auch die Auswahl der
Sammelbestellung) sowie die S/MIME-Einstellungen; ein dritter Aufruf holte den
Katalog bereits selbst. Alle drei nutzen jetzt denselben Weg, der ihn vorher
auffrischt. Ist die Gegenstelle nicht erreichbar, steht weiterhin der zuletzt
bekannte Stand da statt einer Fehlerseite.

Zwei Nachbesserungen an „Zertifikat automatisch bestellen":

* Das Ankreuzfeld rutschte bei schmaler Anzeige oder grosser Schrift in eine
  eigene Zeile, die Beschriftung stand darunter wie eine Überschrift — die
  Zugehörigkeit war nicht mehr erkennbar.
* Der Block hat jetzt einen eigenen **Speichern**-Knopf. Der Knopf am Ende der
  Karte gilt zwar auch für ihn, steht aber hinter dem ausgeblendeten Bereich
  „Erweiterte Einstellungen" und ist auf dem Telefon ausser Sicht; ob überhaupt
  gespeichert werden muss, war so nicht zu erkennen.

## v1.7.223 — 2026-08-19 — Zertifikat automatisch bestellen beim Aktivieren

Neu unter Einstellungen → S/MIME: **Zertifikat automatisch bestellen**, sobald
ein Postfach für S/MIME eingeschaltet wird, mit Auswahl der Zertifizierungs-
stelle. Zur Wahl stehen dieselben Bezugswege wie beim Sammelvorgang — alle, die
ohne Zutun des Postfachinhabers bestellen können. Vorgabe ist „aus".

Ein Postfach, das bereits ein gültiges Zertifikat hat, löst nichts aus; Deckung
und Monatskontingent werden vorher geprüft wie bei jedem Sammelvorgang.

**Die Postfachseite fragt vor dem Speichern nach**, wenn dadurch eine
Bestellung entsteht — mit Anzahl, Betrag und Angabe, ob vom Guthaben abgebucht
oder automatisch nachgeladen wird. Ohne diese Rückfrage wäre das Einschalten von
S/MIME für fünfzig Postfächer eine unangekündigte Abbuchung über fünfzig
Zertifikate. Erteilte Bestellungen lassen sich nicht zurücknehmen; darauf weist
die Rückfrage hin.

Ausgelöst wird ausschliesslich der **Übergang** „war aus → ist an". Erneutes
Speichern derselben Einstellung bestellt nichts. Ebenso lösen das Umschlüsseln
der Postfachzuordnung und das Zurückspielen einer Sicherung nichts aus — beim
Rückspielen wäre sonst für den gesamten Bestand erneut bestellt worden.

Schlägt die Bestellung fehl oder unterbleibt sie (etwa mangels Guthabens), wird
das gemeldet; die Postfacheinstellungen sind davon unberührt und bleiben
gespeichert.

## v1.7.222 — 2026-08-19 — Der Signatur-Editor darf nur noch Signaturen

Die Rolle „Signatur-Editor" war für die Pflege von Vorlagen gedacht, reichte
aber weiter: Sie konnte die vollständige Postfachübersicht abrufen (samt
S/MIME- und Zustellzustand), die Zuordnung Vorlage→Postfach lesen, den Zustand
laufender Zertifikatsbestellungen einsehen und Testmails mit frei wählbarem
Absender und Empfänger verschicken. Nichts davon war entschieden — es war
gewachsen, weil die schwächere Absicherung beim Schreiben eines Endpunkts der
kürzere Weg ist.

Ab dieser Fassung gilt: **Signaturen lesen und schreiben, Vorlagen erstellen
und bearbeiten — sonst nichts.** Dazu gehören weiterhin die Nachrichten an
Postfachinhaber, denn das sind technisch dieselben Vorlagen.

Entzogen wurden im Einzelnen:

| Bereich | bisher | jetzt |
|---|---|---|
| Postfachübersicht mit Betriebsdaten | Editor | Verwaltung |
| Zuordnung Vorlage → Postfach (lesen) | Editor | Verwaltung |
| Zustand von Zertifikatsbestellungen | Editor | Verwaltung |
| Testmail verschicken | Editor | Verwaltung |

Damit die Vorschau weiter funktioniert, gibt es eine eigene, schlanke Auskunft,
die ausschliesslich Adresse und Anzeigename der Postfächer liefert — das
Auswahlfeld braucht nicht mehr, und die Betriebssicht bleibt der Verwaltung
vorbehalten.

**Was zu tun ist:** Wer die Rolle vergeben hat, sollte wissen, dass diese
Personen die genannten Ansichten nicht mehr erreichen. Für Aufgaben, die
darüber hinausgehen, ist die Verwaltungsrolle nötig. An den Vorlagen selbst
ändert sich nichts.

**Die selbsterzeugte Schnittstellenbeschreibung ist abgeschaltet.** Unter
`/docs`, `/redoc` und `/openapi.json` lieferte die Anwendung ohne Anmeldung
eine vollständige Liste aller 229 Endpunkte samt Parametern aus — die
Voreinstellung des verwendeten Rahmenwerks, nie eine Entscheidung. Die
Oberfläche benutzt sie nirgends. Für ein Gateway, das aus dem Internet
erreichbar ist, ist eine öffentliche Landkarte der eigenen Angriffsfläche keine
sinnvolle Beigabe. Zu tun ist nichts.

## v1.7.221 — 2026-08-19 — Sammelbestellung: CASTLE und DigiCert direkt

Die Sammelbestellung stand nur für Zertifizierungsstellen aus dem Anbieterkatalog
offen. Das Kriterium war falsch gewählt: Entscheidend ist nicht, woher ein
Bezugsweg kommt, sondern ob er **ohne Zutun des Postfachinhabers** bestellen
kann. Das trifft auf die CASTLE Platform (kostenlos, vollautomatisch) und die
DigiCert-Direktanbindung ebenso zu. Beide stehen jetzt zur Wahl.

Draußen bleibt allein „assistiert manuell" — dort gehört zu jedem Postfach ein
Schritt von Hand, ein Sammellauf darüber erzeugte nur viele offene Vorgänge.

**Die Kostenanzeige unterscheidet jetzt drei Fälle**, weil „0,00 €" je nach
Bezugsweg Verschiedenes bedeutet:

* *Katalog* — Preis, Guthaben und gegebenenfalls Fehlbetrag wie bisher; die
  Deckung entscheidet über den Start.
* *CASTLE* — kostenlos, es wird nichts abgerechnet. Ein leeres Guthaben hält
  einen solchen Lauf folgerichtig nicht mehr auf.
* *DigiCert direkt* — die Abrechnung läuft über den eigenen Vertrag mit der
  Zertifizierungsstelle; der Betrag ist dem Gateway nicht bekannt und wird
  deshalb auch nicht behauptet. Eine ausgewiesene Null wäre hier keine fehlende
  Angabe, sondern eine falsche.

Die Rückfrage vor dem Start nennt entsprechend den Betrag, die Kostenfreiheit
oder den Hinweis auf den eigenen Vertrag.

**Vor dem Start wird geprüft, ob der Bezugsweg überhaupt eingerichtet ist.**
Ohne hinterlegten DigiCert-Schlüssel wäre ein Lauf bisher losgelaufen und an
jedem einzelnen Postfach gescheitert.

## v1.7.220 — 2026-08-18 — Sammelbestellung: Start, Fortschritt, Rückfrage

Der Sammelvorgang lässt sich jetzt aus der Oberfläche heraus starten und
verfolgen. Vor dem Start erscheint eine Rückfrage, die beziffert, was bestellt
wird und woher das Geld kommt — aus dem Guthaben oder per automatischer
Aufladung vom hinterlegten Zahlungsmittel. Bei einer Massenbestellung ist das
kein Schmuck: Erteilte Bestellungen lassen sich nicht zurücknehmen, und darauf
weist die Rückfrage ausdrücklich hin.

Während des Laufs zeigt eine Fortschrittsleiste, wie viele Postfächer erledigt
sind, welche gescheitert sind und warum. Ein angehaltener Lauf lässt sich
fortsetzen, ohne Erledigtes zu wiederholen. Der Fortschritt bleibt nach einem
Seitenwechsel sichtbar — sonst wirkte ein weiterlaufender Vorgang verschwunden
und würde ein zweites Mal gestartet.

**Zur Auswahl stehen nur noch Zertifizierungsstellen aus dem Anbieterkatalog.**
Für die übrigen Bezugswege — assistiert manuell, ACME — lässt sich weder ein
Preis noch die Deckung bestimmen; sie standen bisher mit in der Liste und
quittierten die Kostenvorschau mit einer Meldung über den Katalog. Ist kein
Katalog-Anbieter freigegeben, sagt der Bereich das jetzt und verweist auf die
Anbindung.

**Ein Sammellauf hätte über den falschen Bezugsweg bestellen können.** Die
Auswahl übergibt den Bezugsweg (`hub:certum`), der Katalog führt die Anbieter
dagegen ohne dieses Präfix. Kam die Kennung ohne Präfix an, fiel die
Bezugsweg-Auflösung still auf „assistiert manuell" zurück — statt eines Fehlers
wäre der Lauf über einen anderen Weg gelaufen. Beide Stellen verlangen die
Kennung jetzt ausdrücklich und prüfen gegen, was sie bekommen haben.

Kleinere Korrekturen: Eine Vorschau ohne bestellbare Postfächer nennt jetzt den
Grund, statt nur „nicht startbereit" zu melden. Das Protokoll vermerkt einen
Sammellauf nur noch, wenn er tatsächlich gestartet ist.

## v1.7.219 — 2026-08-18 — Sammelbestellung: Kosten vor dem Start, nicht mittendrin

Ein Sammelvorgang prüft die Deckung jetzt **vor** der ersten Bestellung. Reicht
das Guthaben nicht und ist die automatische Aufladung ausgeschaltet, startet er
gar nicht erst und nennt den Fehlbetrag. Bisher lief er los und hielt bei der
ersten unbezahlbaren Bestellung an — bei hundert Postfächern konnten so fünf
Bestellungen entstehen, die niemand geplant hatte, und ein halber Stand, der
sortiert werden will.

Ist die automatische Aufladung eingeschaltet, steht in der Vorschau, welcher
Betrag dafür eingezogen wird — nicht nur, dass etwas eingezogen wird. Der Betrag
wird nach denselben Regeln berechnet wie die Aufladung selbst (Schrittweite,
Mindestbetrag, Höchstgrenze), damit Ankündigung und Abbuchung übereinstimmen.

**Guthabenmangel wurde als Anbindungsfehler gemeldet.** Lehnt die
Betreiber-Gegenstelle eine Bestellung mangels Guthaben ab, antwortet sie mit
HTTP 403. Diese Antwort wurde zusammen mit der Ablehnung wegen ungültigen
Zugangs verarbeitet und erschien als „Nicht freigegeben/ungültiger Key" — die
Suche begann damit an der falschen Stelle, während lediglich Geld fehlte. Der
mitgelieferte Fehlbetrag ging dabei ebenfalls verloren, weshalb die Erkennung im
Sammelvorgang ins Leere lief. Beides ist behoben; die Einzelbestellung meldet
diesen Fall jetzt als Zahlungsanforderung statt als Serverfehler.

Zu tun ist nichts.

## v1.7.218 — 2026-08-18 — Sammelbestellung: der Lauf

Der ausgewählte Sammelvorgang lässt sich jetzt starten. Er arbeitet im
Hintergrund weiter, auch wenn die Seite geschlossen wird, und sein Fortschritt
ist jederzeit abrufbar.

Drei Eigenschaften, die den Unterschied machen:

**Ein Fehler beendet nicht den ganzen Lauf.** Scheitert eine Bestellung, wird
das an dieser Stelle vermerkt und mit der nächsten weitergemacht. Am Ende steht,
welche Postfächer versorgt sind und welche nicht — statt einer Fehlermeldung
über allem.

**Fehlendes Guthaben hält an, statt reihenweise zu scheitern.** Es betrifft alle
folgenden Bestellungen gleichermassen; der Lauf pausiert deshalb, nennt den
Fehlbetrag und wartet. Nach dem Aufladen wird fortgesetzt, ohne bereits
erledigte Postfächer zu wiederholen — das betroffene Postfach ist das erste,
das nachgeholt wird.

**Abbrechen wirkt nach der laufenden Bestellung**, nicht sofort. Was bereits bei
der Zertifizierungsstelle liegt, lässt sich nicht zurücknehmen und muss zu Ende
geführt und verbucht werden — andernfalls entstünde eine Bestellung, der keine
Abbuchung gegenübersteht.

Es läuft immer nur ein Sammelvorgang gleichzeitig: Zwei würden dasselbe Guthaben
verplanen und dieselben Postfächer doppelt bestellen.

## v1.7.217 — 2026-08-18 — Sammelbestellung: Auswahl in der Oberfläche

Auf der S/MIME-Seite lassen sich jetzt mehrere Postfächer auf einmal auswählen —
mit Filter, „Alle sichtbaren" und „Keine". Vorbelegt sind ausschliesslich
Postfächer, die tatsächlich ein Zertifikat brauchen; bereits versorgte und
solche ohne S/MIME erscheinen abgeblendet und bleiben unmarkiert, damit ein
unbedachter Klick auf „Alle" keine überflüssigen Bestellungen auslöst.

Die Schaltfläche „Vorschau anzeigen" beantwortet, was der Lauf kosten und
bewirken würde. Bestellt wird in diesem Stand noch nicht.

Wer „dran" ist, entscheidet dabei der Server, nicht die Oberfläche — sonst gäbe
die Anzeige beim nächsten Umbau eine andere Antwort als der eigentliche Lauf.

## v1.7.216 — 2026-08-18 — Sammelbestellung: Vorschau

Erster Teil der Zertifikatsbestellung für viele Postfächer auf einmal. Dieser
Schritt bestellt noch nichts — er beantwortet, was ein Sammellauf bewirken
würde, bevor Geld fliesst:

* welche Postfächer überhaupt dran sind (wer bereits ein gültiges Zertifikat
  hat oder für wen S/MIME nicht eingeschaltet ist, fällt heraus)
* was der Lauf insgesamt kostet, brutto, gehalten gegen das vorhandene Guthaben
* ob ein Monatskontingent die Menge begrenzt
* welche Voraussetzungen fehlen — einmal genannt, nicht je Postfach

Der Grund für die Reihenfolge: Die Deckung wird sonst je Bestellung geprüft, und
jede Lücke löst eine eigene Aufladung mit eigener Grundgebühr aus. Ein
Monatskontingent, das mitten im Lauf greift, hinterlässt ausserdem einen halb
erledigten Stand.

Abgelaufene oder unlesbare Zertifikate gelten dabei ausdrücklich **nicht** als
Versorgung — sonst überginge ein Sammellauf genau die Postfächer, die ihn am
dringendsten brauchen.

## v1.7.215 — 2026-08-18 — Bestätigung der Zertifizierungsstelle wahlweise automatisch

Nach einer Bestellung schickt die Zertifizierungsstelle eine Bestätigungsmail an
das Postfach; erst der Klick darin löst die Ausstellung aus. Bei einzelnen
Postfächern ist das zumutbar — bei zwanzig oder hundert wartet man auf zwanzig
oder hundert Menschen, und jede Bestellung bleibt so lange offen.

Je Postfach lässt sich die Bestätigung nun dem Gateway überlassen. Es liest die
Mail im Postfach und löst die Bestätigung selbst aus. Nachgewiesen wird dabei
dieselbe Kontrolle über das Postfach, die auch der Klick eines Menschen belegt.

⚠️ Ausdrücklich einzuschalten, je Postfach, niemals Vorgabe. Was entfällt, ist
die Absicht der Zertifizierungsstelle, dass ein Mensch zustimmt — diese
Entscheidung soll bewusst getroffen werden. Ohne den Schalter ändert sich
nichts.

Der Aufruf ist dem Kundenportal der Stelle nachgebildet, nicht dokumentiert: Für
die E-Mail-Verifizierung bietet deren Programmierschnittstelle nichts an. Die
Adresse wird deshalb zur Laufzeit aus derselben Konfiguration gelesen, die auch
das Portal verwendet — ein Serverwechsel bricht die Automatik dadurch nicht.
Ändert sich der Aufruf selbst, schlägt sie sichtbar fehl, und der Knopf zum
Öffnen der Bestätigungsseite bleibt als Rückfallebene bestehen.

## v1.7.214 — 2026-08-18 — Ausgestelltes Zertifikat wird sofort eingespielt

Meldete die Zertifizierungsstelle ein Zertifikat als ausgestellt, zeigte die
Oberfläche „wird eingespielt" — und tat dann nichts. Eingespielt wurde es erst
vom Hintergrundlauf, in Abständen von 15 Minuten. Wer gerade bestätigt hatte,
wartete bis zu einer Viertelstunde auf etwas, das bereitlag.

Die Anzeige holt es jetzt selbst ab, sobald sie den Zustand „ausgestellt" sieht.
Der Hintergrundlauf bleibt als Auffangnetz, falls niemand die Seite offen hat.

⚠️ Damit ist die zweite von zwei Wartestufen beseitigt. Die Betreiber-Seite holt
das Zertifikat ihrerseits bei der Zertifizierungsstelle ab, ebenfalls in
Abständen von 15 Minuten — bis zur Ausstellung kann es also weiterhin dauern.

## v1.7.212–213 — 2026-08-18 — Bestätigungsseite direkt aus der Oberfläche

Wartet eine Bestellung auf die Bestätigung durch den Postfachinhaber, erscheint
jetzt ein Knopf, der die Bestätigungsseite der Zertifizierungsstelle öffnet.
Bisher musste man die Mail im Postfach suchen — und wer die Anlage betreut,
sitzt nicht zwangsläufig an diesem Postfach.

Die richtige Mail wird über die Referenz der Zertifizierungsstelle gefunden, die
im Betreff steht; „die neueste Mail" wäre bei zwei Bestellungen kurz
hintereinander die falsche. Berücksichtigt werden nur Nachrichten der
Zertifizierungsstelle selbst, und nur Adressen, die tatsächlich zur Bestätigung
führen — Bilder und Fusszeilen der Mail zeigen ebenfalls auf deren Domäne.

Geklickt wird weiterhin von Hand. Fehlt der Link, bleibt der Hinweistext ohne
Schaltfläche stehen: lieber keine als eine, die ins Leere führt.

Die Suche beginnt bewusst einige Minuten vor dem Zeitpunkt der Bestellung. Die
Zertifizierungsstelle verschickt die Bestätigungsmail, sobald sie die Bestellung
annimmt — der eigene Zeitstempel entsteht erst danach. Die Mail ist damit
regelmässig ein paar Sekunden älter als der Vorgang, zu dem sie gehört.

Ausserdem: Die Zeitangabe der laufenden Bestellung zeigte die Uhrzeit in UTC
statt in der Zeitzone des Betrachters.

## v1.7.211 — 2026-08-18 — Laufende Zertifikatsbestellung ist sichtbar

Nach einer Bestellung war der Zustand in der Oberfläche unsichtbar. Wer bestellt
hatte, sah kein Zertifikat — und konnte nicht unterscheiden zwischen „wartet auf
die Bestätigung des Postfachinhabers", „wartet auf die Zertifizierungsstelle"
und „fehlgeschlagen". Sichtbar wurde ein Ergebnis erst, wenn der
Hintergrundlauf es abholte, und der arbeitet in Abständen von 15 Minuten.

Beim Postfach steht jetzt, woran die Bestellung gerade hängt — im häufigsten
Fall: Die Zertifizierungsstelle hat eine Bestätigungsmail geschickt, und erst
der Klick darin löst die Ausstellung aus. Nachgefasst wird engmaschig und dann
immer seltener (5, 10, 20, 30, 60 Sekunden), damit eine gerade erfolgte
Bestätigung sofort sichtbar wird. Der Hintergrundlauf bleibt als Auffangnetz.

## v1.7.210 — 2026-08-18 — Prüfung auf Namen, die es zur Laufzeit nicht gibt

Python bemerkt einen Tippfehler in einem Variablennamen erst, wenn die
betreffende Zeile ausgeführt wird. In einem selten begangenen Zweig kann er
beliebig lange unentdeckt bleiben — und schlägt dann beim ersten echten Vorgang
zu. Genau das ist am 18.08.2026 auf der Betreiber-Seite passiert.

`tools/pycheck.py` meldet solche Namen, bevor sie jemanden treffen. Es ist das
Gegenstück zur bestehenden Prüfung des Vorlagen-JavaScripts und läuft über beide
Anwendungen.

Im Bestand fand es eine Stelle in der Zugriffssteuerung des SMTP-Empfangs: Der
Ringpuffer der abgewiesenen Verbindungen wurde über einen Umweg erzeugt, dessen
Typangabe auf einen nie eingebundenen Namen verwies. Zur Laufzeit folgenlos,
jetzt geradegezogen.

## v1.7.209 — 2026-08-18 — Bestelldialog zeigt die Unterlagen der Zertifizierungsstelle

Vor einer Bestellung erschien genau ein Link auf die Bedingungen der
Zertifizierungsstelle. Diese Bedingungen verweisen für die technische Substanz
jedoch auf weitere Dokumente, ohne deren Fundort zu nennen.

Der Dialog zeigt jetzt zusätzlich die Unterlagen, die der Betreiber zum
jeweiligen Anbieter hinterlegt hat — abgesetzt und ausdrücklich als
Nachschlagemöglichkeit gekennzeichnet. Gegenstand der Zustimmung bleibt allein
das Bedingungsdokument.

## v1.7.208 — 2026-08-18 — CASTLE-Testumgebung ist ein eigener Bezugsweg

Der Testserver war ein Ankreuzfeld neben der Auswahl des Bezugswegs. Er steht
jetzt als eigener Eintrag in derselben Auswahl, deutlich als Testweg
gekennzeichnet.

Der Grund ist mehr als Ordnungsliebe: Als Ankreuzfeld blieb die Einstellung
gesetzt, wenn ein Postfach auf einen anderen Bezugsweg wechselte. Dort war sie
unsichtbar, aber vorhanden — wer später zu CASTLE zurückkehrte, erhielt ohne
weiteres Zutun wieder Testzertifikate. Die sind technisch gültig aufgebaut,
werden aber von keinem Empfänger als vertrauenswürdig anerkannt, und auffallen
würde es erst beim Gegenüber.

Bestehende Postfächer mit gesetztem Testschalter werden beim Start auf den neuen
Bezugsweg überführt; zu tun ist nichts. Der bisherige Schalter bleibt dabei
erhalten und wird weiterhin ausgewertet — eine Einrichtung, die die Überführung
aus irgendeinem Grund nicht durchläuft, bestellt dadurch nicht plötzlich echte
Zertifikate.

## v1.7.206–207 — 2026-08-18 — Zwei irreführende Stellen bei der Zertifikatserneuerung

**CA-Portal-Adresse:** Das Feld erschien bei jedem Bezugsweg, gelesen wird es
aber nur bei „assistiert manuell". Die übrigen Wege liefern ihre Adresse selbst
oder haben gar keine — dort war es ein Eingabefeld ohne Wirkung. Es erscheint
jetzt nur noch dort, wo es etwas bewirkt.

**Selbstbedienungs-Upload:** Alle Bezugswege nannten ihn in der Erinnerungsmail
als „Fallback, falls die automatische Erneuerung fehlschlägt". Das beschreibt
keinen gangbaren Weg: Wo das Gateway das Zertifikat selbst beschafft, hat der
Postfachinhaber nichts, was er hochladen könnte — der Verweis führte ihn auf ein
leeres Formular, und zwar genau dann, wenn etwas schiefgegangen ist. Die
automatischen Wege nennen jetzt den tatsächlichen Weg: Der Administrator greift
ein. Beim manuellen Bezug bleibt der Upload — dort ist er der einzige Weg, ein
selbst beschafftes Zertifikat einzuspielen.

Aus demselben Grund erscheint der Abschnitt zum Selbstbedienungs-Link in den
Einstellungen nur noch beim manuellen Bezug.

## v1.7.205 — 2026-08-17 — Rechtstexte sind öffentlich abrufbar

Nutzungsbedingungen, Lizenzbedingungen-Ergänzung, Zahlungsbedingungen,
Preisliste, Datenschutzerklärung und Auftragsverarbeitungsvertrag ließen sich
bisher nur aus einem eingerichteten Gateway heraus lesen — nach Anmeldung. Wer
vor einer Anschaffung wissen wollte, worauf er sich einlässt, fand nichts;
zugleich fehlte eine Adresse, die sich als Verweis auf die Bedingungen
hinterlegen lässt. Alle sechs Dokumente sind jetzt beim Hub unter `/legal` in
beiden Sprachen frei abrufbar, mit Übersichtsseite und Angabe der geltenden
Fassung. Die bisherige Kurzadresse der Datenschutzerklärung bleibt bestehen —
laufende Verträge verweisen darauf.

Im Gateway ändert sich nur, woher die Zuordnung von Kennung zu Datei stammt:
`legal/index.json` wird aus `CURRENT_DOCUMENTS` **erzeugt** und mit ausgeliefert,
statt an einer zweiten Stelle gepflegt zu werden. Ebenso entfällt die
Versionstabelle in `legal/README.md` — sie war an drei Werten veraltet und
behauptete damit Fassungen, die gar nicht verlangt wurden. `tools/legal-sync-check.py`
leitet die Dateiliste nun ebenfalls aus der Registry ab und erfasst dadurch
jedes künftig aufgenommene Dokument von selbst.

Für den Betrieb eines Gateways ändert sich nichts.

## v1.7.204 — 2026-08-16 — Wurzelliste wird im Voraus geholt

Beim Durchgehen der übrigen Grenzwerte fiel auf, dass für die Liste
vertrauenswürdiger Wurzelzertifikate der Vorlauf fehlte, den die Sperrlisten
längst haben. Sie wurde erst geholt, wenn sie **gebraucht** wurde — also
während eine eingehende Nachricht darauf wartete, dass über ihr Zertifikat
entschieden wird.

Sie wird jetzt im Tageslauf aufgefrischt. Schlägt das fehl, gilt die
gespeicherte Fassung weiter; im Bedarfsfall wird nach wie vor selbst geholt.

Für diesen Abruf gilt ausserdem dieselbe Zeitgrenze wie bei den Sperrlisten:
eine Frist für den gesamten Vorgang statt nur für die Pausen zwischen zwei
Datenpaketen.

Die übrigen Grenzwerte wurden am echten Bestand nachgemessen und blieben
unverändert: Die Kettenlänge ist auf sechs Glieder begrenzt, gemessen wurden
höchstens drei; die zwischengespeicherten Ausstellerzertifikate belegen bei
32 Einträgen zusammen etwa 46 Kilobyte.

## v1.7.203 — 2026-08-16 — Der Abruf einer Sperrliste hält den Versand nicht mehr auf

Nachtrag zur vorigen Version. Dort wurde die Grössengrenze angehoben, damit
grosse Sperrlisten überhaupt ankommen — und dabei fiel auf, dass die zugesagte
Zeitgrenze so gar nicht wirkte.

Der bisherige Wert begrenzte die Zeit **zwischen zwei Datenpaketen**, nicht die
Gesamtdauer. Eine Gegenstelle, die stetig, aber langsam liefert, lief damit nie
in eine Grenze: Bei zwei Dutzend Megabyte und schmaler Leitung hätte eine
Nachricht minutenlang im Versand gewartet, statt über das Portal hinauszugehen.
Auf schnellen Verbindungen fiel das nicht auf — dort dauert derselbe Abruf zwei
bis drei Sekunden.

Jetzt gilt eine Frist für den gesamten Abruf: **15 Sekunden im Versandweg**,
danach gilt die Liste als nicht erreichbar. Der Vorlauf im Tageslauf hat mit
drei Minuten deutlich mehr Geduld — dort wartet keine Nachricht, und was dort
geholt wird, muss der Versandweg nicht mehr holen.

## v1.7.202 — 2026-08-16 — Grosse Sperrlisten werden nicht mehr abgewiesen

**Betrifft den laufenden Betrieb.** Die Widerrufsprüfung verwarf Sperrlisten über
20 MB. Diese Grenze war zu eng angesetzt: SwissSign liefert für seine
S/MIME-Zwischenstelle 24,3 MB mit rund einer halben Million Einträgen. Betroffene
Zertifikate galten dadurch als nicht prüfbar — und Nachrichten an diese Empfänger
gingen über das Nachrichtenportal statt verschlüsselt.

Die Prüfung hat dabei genau das getan, was sie soll; der Anlass war hausgemacht.
Auf einem produktiven Gateway waren zwei von elf Empfängerzertifikaten
betroffen. Die Grenze liegt jetzt bei 64 MB — Sperrlisten werden nur länger, nie
kürzer.

Wer die Version einspielt, muss nichts tun: Beim nächsten Versand wird die Liste
neu geholt und ausgewertet.

Zugleich wird der Arbeitsspeicher anders begrenzt. Bisher galt eine Anzahl
(sechs Listen), in der Annahme, sie seien klein — bei sechs grossen wären das
knapp 150 MB gewesen. Jetzt gilt ein Platzbudget; die zuletzt gebrauchte Liste
bleibt in jedem Fall erhalten, damit sie nicht bei jeder Nachricht neu gelesen
werden muss.

## v1.7.201 — 2026-08-16 — Nachrichten an Postfachinhaber: Vorschau und Bausteine berichtigt

Zwei Fehler aus v1.7.194/195.

**Die Vorschau blieb leer, wo Platzhalter stehen.** Sie rendert Vorlagen mit dem
Zusammenhang einer Signatur — dort sind Empfängeradresse und Name der
Zertifizierungsstelle unbekannt und wurden durch nichts ersetzt. Im Editor stand
dann „Für Ihre Adresse&nbsp;&nbsp;wird ein Zertifikat…", was aussah, als sei die
Vorlage beschädigt. Die Vorschau geht jetzt denselben Weg wie der Versand und
zeigt zusätzlich den Betreff — beides mit eingesetzten Werten.

**Die Absätze lagen im falschen Bausteintyp.** Sie waren als „HTML-Code"
angelegt; wer den Text anpassen wollte, sah rohes Markup und hätte `<strong>`
tippen müssen. Sie sind jetzt „Freitext" — mit der einfachen Auszeichnung des
Baukastens (`**fett**`), wie sie auch sonst in Vorlagen benutzt wird. Am Wortlaut
ändert sich nichts.

Wer die mitgelieferte Fassung nie bearbeitet hat, merkt von der Umstellung
nichts. Eine bereits angepasste Fassung bleibt unverändert — sie kann über
„Standard wiederherstellen" auf die neue Form gebracht werden.

## v1.7.200 — 2026-08-16 — Fremde Zertifikate kommen nicht mehr ungefragt in den Bestand

Damit wirkt, was in den letzten Versionen vorbereitet wurde. Sammelt das Gateway
aus einer eingehenden signierten Nachricht ein Zertifikat ein, wird jetzt
geprüft, wer es ausgestellt hat. Nur was sich auf eine bekannte Wurzel oder
einen freigegebenen Aussteller zurückführen lässt, kommt in den Bestand.

**Warum das nötig war:** Bisher genügte eine signierte Nachricht, um zu
bestimmen, mit welchem Schlüssel künftig an eine Adresse verschlüsselt wird —
und die Absenderadresse einer Mail ist keine geprüfte Angabe.

Alles Übrige **wartet auf eine Entscheidung**, statt verworfen oder benutzt zu
werden. Solche Zertifikate erscheinen unter S/MIME in einem eigenen Abschnitt,
mit Empfänger, Aussteller und Laufzeit. Von dort lassen sie sich freigeben —
wahlweise samt Zertifizierungsstelle, dann warten künftige Zertifikate derselben
Stelle nicht mehr — oder verwerfen.

Bis zu einer Entscheidung geht an diese Empfänger dasselbe wie bei einem
fehlenden Zertifikat: die Nachricht über das Nachrichtenportal. Sie fällt nicht
aus, sie nimmt einen anderen Weg.

**Der vorhandene Bestand bleibt unberührt.** Die Prüfung greift für Neuzugänge.

Bemerkbar macht sich ein wartendes Zertifikat dreifach: als Zeile im
Tagesbericht, als Hinweis in der Oberfläche und beim ersten Auftreten per
E-Mail an die Verwaltung. Die Mail lässt sich abschalten, die übrigen Hinweise
bleiben.

Der häufigste Anlass ist harmlos — ein Partner mit firmeneigener
Zertifizierungsstelle. Genau deshalb wird nicht verworfen, sondern gefragt.

## v1.7.199 — 2026-08-16 — Wurzelspeicher aus einer Quelle, mit Einstellungen

Microsoft veröffentlicht sein Wurzelprogramm in zwei Fassungen: eine mit blossen
Fingerabdrücken und eine **mit den Zertifikaten selbst**, einschränkbar auf einen
Verwendungszweck. Benutzt wird jetzt die zweite (`Secure Email`, 204 Wurzeln).

Damit entfällt der Umweg aus v1.7.198: Dort kamen die Fingerabdrücke von
Microsoft und die zugehörigen Zertifikate aus dem Zertifikatsspeicher des
Systems, weil zum Schliessen einer Kette der öffentliche Schlüssel der Wurzel
gebraucht wird. Zwei Bestände mit zwei Vertrauensregeln, wo einer genügt — von
den Wurzeln des Systems waren ohnehin nur 104 in Microsofts Liste.

**Neu einstellbar** unter Einstellungen → S/MIME:

* **Wurzelzertifikate von Microsoft beziehen** (an) — mit Verweis auf die Liste
  zum Nachlesen. Abgeschaltet zählen nur die örtlich freigegebenen Aussteller.
* **Zertifikate bekannter Aussteller ohne Rückfrage übernehmen** (an) —
  abgeschaltet wandert auch das in die Freigabe, für Häuser, die jeden Partner
  einzeln bestätigen wollen.
* **Alle übrigen Zertifikate**: zur Freigabe vorlegen (Vorgabe) oder ohne
  Prüfung übernehmen. Letzteres stellt das frühere Verhalten wieder her — auch
  ein selbst betriebener Aussteller kommt dann in den Bestand.

## v1.7.198 — 2026-08-16 — Ketten werden vollständig aufgebaut

Fortsetzung von v1.7.197, weiterhin ohne Wirkung auf den Betrieb. Um ein
Empfängerzertifikat einer Wurzel zuordnen zu können, muss die Kette dorthin
aufgebaut werden. Der erste Anlauf holte jede Stufe über die im Zertifikat
genannte Ausstelleradresse — und blieb regelmässig stecken.

An den Ausstellern eines echten Bestands gemessen: **drei von neun** Ketten
liessen sich schliessen. Der Grund ist grundsätzlicher Natur: Wurzelzertifikate
werden praktisch nie verlinkt, denn sie sollen im Vertrauensspeicher liegen und
nicht nachgeladen werden. Bei zwei grossen Anbietern endete die Kette deshalb
eine Stufe vor dem Ziel, bei einem weiteren lag das Ausstellerzertifikat in
einem Bündelformat vor, das nicht gelesen wurde.

Beides ist behoben: Die fehlenden Wurzeln kommen aus dem Zertifikatsspeicher des
Systems, und Bündel werden gelesen. Über das Vertrauen entscheidet unverändert
Microsofts Liste — der Systemspeicher liefert nur die Zertifikate, die dort
fehlen. Damit bestehen **neun von neun**.

Auch beim Schliessen über den Systemspeicher wird nicht dem Namen geglaubt: Eine
Wurzel wird nur angehängt, wenn sie das Zwischenzertifikat tatsächlich
ausgestellt hat.

## v1.7.197 — 2026-08-16 — Grundlage: Wurzelspeicher für Empfängerzertifikate

Vorbereitung, noch ohne Wirkung auf den Betrieb. Empfängerzertifikate kommen
zum Teil selbsttätig herein — das Gateway sammelt sie aus eingehenden signierten
Nachrichten ein. Bisher fragte dabei niemand, **wer** sie ausgestellt hat: Ein
selbst betriebener Aussteller kam genauso in den Bestand wie ein Trustcenter,
und verschlüsselt wurde anschliessend an beides.

Als Grundlage dient jetzt **Microsofts Wurzelprogramm** — dieselbe Liste, gegen
die Windows und Outlook prüfen. Sie wird täglich abgeholt und auf den
Verwendungszweck „Secure Email" gefiltert; eine Wurzel, die nur für Webserver
zugelassen ist, beglaubigt keine E-Mail-Zertifikate. Beim ersten Abruf waren es
217 Wurzeln.

Was dort fehlt, kann der Betreiber örtlich freigeben — etwa eine firmeneigene
Zertifizierungsstelle. Vorbelegt ist der Aussteller, über den dieses Gateway
seine eigenen Zertifikate bezieht; er steht nicht in Microsofts Liste, und ohne
Vorbelegung wäre der eigene Bezugsweg blockiert.

Ist die Liste weder abrufbar noch zwischengespeichert, gilt kein Aussteller als
geprüft. Der umgekehrte Weg — im Zweifel annehmen — machte die Prüfung wertlos;
und anders als beim Verschlüsseln kostet Vorsicht hier nichts, weil der
vorhandene Bestand unberührt bleibt.

Die Anbindung an das Einsammeln und der Genehmigungsweg in der Oberfläche folgen
als nächster Schritt.

## v1.7.196 — 2026-08-16 — Sperrlisten werden auf ihre Echtheit geprüft

Die Widerrufsprüfung verliess sich bisher darauf, dass eine abgerufene
Sperrliste den Namen der richtigen Zertifizierungsstelle trägt. Einen Namen kann
aber jeder abschreiben. Geprüft wird jetzt zusätzlich die **Signatur** der
Liste — und zwar mit dem Zertifikat der ausstellenden Stelle, das über die im
Zertifikat genannte Adresse geladen wird.

Auch dieses Zertifikat kommt über das Netz und wäre für sich genommen wertlos.
Es wird deshalb nur benutzt, wenn es das Empfängerzertifikat **tatsächlich
ausgestellt hat**. Das lässt sich nicht fälschen, ohne den privaten Schlüssel der
echten Stelle zu besitzen.

Die Prüfung beantwortet damit genau eine Frage: Stammt die Auskunft von
derselben Stelle, die das Zertifikat ausgestellt hat? Sie sagt nichts darüber,
ob dieser Stelle zu trauen ist — dafür ist ein Vertrauensspeicher nötig, und der
folgt als eigener Schritt.

Nennt ein Zertifikat keine Adresse seiner ausstellenden Stelle, bleibt es bei
der bisherigen Prüfung. Nennt es eine, die nicht erreichbar ist, wird die Liste
verworfen und die Nachricht geht über das Portal — sonst genügte es, diesen
einen Abruf zu blockieren, um eine untergeschobene Liste durchzubringen.

**Zum Betrieb:** Eine Signatur deckt die gesamte Liste ab; sie zu prüfen heisst,
mehrere Megabyte zu lesen. Ergebnis und Ausstellerzertifikat werden deshalb
vorgehalten, solange dieselbe Liste gilt. Gemessen an der grössten dabei
angetroffenen Liste (9,3 MB): erste Nachricht rund drei Sekunden, jede weitere
gut eine Zehntelsekunde.

## v1.7.195 — 2026-08-16 — Nachrichten an Postfachinhaber im Editor bearbeiten

Die in v1.7.194 anpassbar gemachten Nachrichten lassen sich jetzt auch über die
Oberfläche bearbeiten. Sie stehen in der Vorlagenauswahl in einer **eigenen
Gruppe** unter „Nachrichten an Postfachinhaber", getrennt von den Signaturen —
in derselben Liste wäre eine versehentliche Zuweisung an ein Postfach ein Klick,
und jede ausgehende Mail trüge fortan den Text einer Zertifikatsankündigung.

Beim Bearbeiten kommen zwei Dinge dazu, die eine Signatur nicht kennt: ein
Betrefffeld und der Knopf **Standard wiederherstellen**. Wer den Text geändert
hat, sieht das an einem Hinweis; wer zurück möchte, holt die mitgelieferte
Fassung zurück und kann sie anschliessend normal weiterbearbeiten.

Kopieren, Umbenennen und Löschen gibt es für diese Nachrichten nicht. Das ist
keine Vorsicht: Der Name ist der Anker, unter dem der Versand die Fassung sucht
— nach einem Umbenennen griffe stillschweigend wieder die mitgelieferte, ohne
dass es auffiele. Eine Kopie wiederum erschiene in keiner Liste. Statt „Löschen"
gibt es den Knopf, der beschreibt, was tatsächlich passiert.

Eine noch nie bearbeitete Nachricht zeigt im Editor die mitgelieferte Fassung
statt einer leeren Vorlage — sonst hätte ein Speichern den Text gelöscht, an dem
der Empfänger erkennt, dass die Mail der Zertifizierungsstelle echt ist.

## v1.7.194 — 2026-08-16 — Nachrichten an Postfachinhaber sind anpassbar

Die beiden Nachrichten, die an den Postfachinhaber selbst gehen — die
Ankündigung der Bestätigungsmail der Zertifizierungsstelle und die
Fertigmeldung — standen bisher fest im Programm. In einem Produkt, das andere
Unternehmen betreiben und deren Belegschaft diese Nachrichten liest, ist das zu
eng: Tonfall, Ansprache und der Hinweis, an wen man sich bei Fragen wendet,
gehören dem Haus, das sie verschickt.

Sie sind jetzt Vorlagen wie jede andere und lassen sich im selben Baukasten
bearbeiten. Betreff und Text sind frei; für den Text stehen zwei Platzhalter
bereit — die Adresse, um die es geht, und der Name der Zertifizierungsstelle.

**Wer nichts ändert, behält den bisherigen Wortlaut.** Das ist Absicht: Diese
Nachrichten tragen drei Aussagen, wegen derer es sie gibt — dass die gleich
folgende Mail der Zertifizierungsstelle echt ist, dass dabei kein Kennwort
einzugeben ist und nichts installiert wird. Ohne sie ist die Bestätigungsmail
von einer Phishing-Nachricht nicht zu unterscheiden, und wer geschult ist,
klickt zu Recht nicht. Die Fertigmeldung wiederum widerspricht ausdrücklich der
Installationsaufforderung der Zertifizierungsstelle, die für dieses Verfahren
gegenstandslos ist.

Wer den Text angepasst hat und zurück möchte, stellt die mitgelieferte Fassung
wieder her.

Verlässt eine bearbeitete Vorlage sich auf etwas, das nicht aufgeht, wird die
mitgelieferte Fassung verschickt statt gar nichts — diese Nachrichten stehen in
einem Ablauf, an dessen Ende ein einsatzbereites Zertifikat steht.

## v1.7.193 — 2026-08-16 — Sperrlisten werden dem Zertifikat zugeordnet

Ergänzung zur Widerrufsprüfung aus v1.7.192: Eine abgerufene Sperrliste wird
jetzt daraufhin geprüft, ob sie überhaupt zu dem Zertifikat gehört, um das es
geht — sie muss von dessen Aussteller stammen.

Ohne diesen Abgleich genügte irgendeine gültige Liste einer beliebigen anderen
Stelle: Eine leere fremde Sperrliste erklärte jedes Zertifikat für unwiderrufen
und hebelte damit die ganze Prüfung aus. Nennt der Verteilungspunkt im
Zertifikat ausdrücklich eine andere Stelle (indirekte Sperrliste), gilt diese —
sonst der Aussteller des Zertifikats.

Das ersetzt die Prüfung der Listen-Signatur nicht, die weiterhin aussteht; es
schliesst den einfachsten Weg und kostet nichts.

## v1.7.192 — 2026-08-16 — Empfängerzertifikate werden gegen Sperrlisten geprüft (CRL)

Vor dem Verschlüsseln wird jetzt geprüft, ob das Zertifikat des Empfängers
**widerrufen** wurde. Bisher wurde nur die zeitliche Gültigkeit geprüft (seit
v1.7.187) — ein zurückgezogenes Zertifikat blieb bis zu seinem Ablaufdatum in
Gebrauch, also unter Umständen jahrelang.

Das wiegt hier schwerer als anderswo, weil Empfängerzertifikate zum Teil
selbsttätig aus eingehenden signierten Nachrichten eingesammelt werden. Ein
Widerruf ist die Art, wie ein Partner mitteilt, dass dem Schlüssel nicht mehr zu
trauen ist — genau die Auskunft, die vorher niemand einholte.

**Was passiert, wenn das Trustcenter nicht antwortet:** Das Zertifikat gilt als
nicht verwendbar, und die Nachricht geht über das Nachrichtenportal hinaus statt
verschlüsselt. Sie fällt also nicht aus, sie nimmt einen anderen Weg. Hart
abzuweisen würde den Versand bei einer fremden Störung anhalten; durchzuwinken
machte die Prüfung wertlos.

Ein Zertifikat, das gar keine Sperrlisten-Adresse nennt, ist davon zu
unterscheiden — das ist eine Eigenschaft des Zertifikats und keine Störung.
Solche Zertifikate werden weiter benutzt und im Tagesbericht ausgewiesen, damit
erkennbar bleibt, für welchen Teil des Bestands die Prüfung nicht greift.

**Warum Sperrlisten und nicht OCSP.** Eine OCSP-Anfrage verrät dem Trustcenter,
dass ein bestimmter Absender gerade mit einem bestimmten Partner korrespondiert,
mitsamt Zeitpunkt. Eine Sperrliste enthält alle Widerrufe einer CA — niemand
erfährt, welcher Eintrag interessiert hat. Der Betrieb spricht für dieselbe
Wahl: Eine Sperrliste wird einmal je Trustcenter geholt statt einmal je
Nachricht.

Damit die Prüfung den Mailfluss nicht aufhält, werden die Listen zweifach
vorgehalten und im Tageslauf im Voraus geholt. Gemessen an der grössten dabei
angetroffenen Liste (9,3 MB): 2.099 ms über das Netz, 172 ms aus der Datei,
0 ms danach.

Im Tagesbericht erscheinen drei getrennte Zahlen — widerrufene Zertifikate,
nicht erreichbare Sperrlisten und Zertifikate ohne Sperrlisten-Adresse. Sie
verlangen verschiedene Handlungen: ein neues Zertifikat vom Partner, ein Blick
auf die eigene Firewall, oder nichts.

**Was zu tun ist:** nichts. Die Prüfung ist eingeschaltet. Wer dem Gateway keine
ausgehenden Verbindungen zu Trustcentern erlauben kann, schaltet sie unter
Einstellungen → S/MIME ab; dann bleibt der Widerruf ungeprüft.

Die Signatur der Sperrliste wird noch nicht geprüft — dafür wird die
Ausstellerkette benötigt, die dem Gateway in der Regel nicht vorliegt. Das folgt
als eigener Schritt, ebenso OCSP für Zertifikate ohne Sperrlisten-Adresse.

## v1.7.191 — 2026-08-15 — Signaturen entfernen: Schalter wirkt so, wie er beschriftet ist

Der Schalter **„Selbsterstellte Client-Signaturen entfernen"** (als
experimentell gekennzeichnet) hat mehr abgeschaltet als seinen Namen. Er lag vor
drei Schritten, von denen nur zwei fremde Signaturen betreffen; der dritte
räumt eine **vom Gateway selbst zuvor gesetzte** Signatur weg und erkennt sie an
einem Merkmal, das das Gateway selbst gesetzt hat. Dabei ist nichts zu raten und
nichts falsch zuzuschneiden — dieser Schritt läuft jetzt unabhängig vom
Schalter.

Folgenlos war die alte Kopplung, weil eine Nachricht mit vorhandenem
Gateway-Merkmal ohnehin nicht erneut verarbeitet wird. Wer allerdings beides
abschaltet, bekäme zwei Gateway-Signaturen: den Riegel davor und das Aufräumen
dahinter.

**Ausserdem greift die experimentelle Erkennung seltener daneben.** Sie sucht
die Signatur von Outlook Desktop als „letzten namenlosen Block" und übersprang
dabei den Antworttrenner nur, wenn er unmittelbar am Block hing. Outlook legt
ihn aber regelmässig in ein leeres Hüll-Element — dann galt der gesamte
Zitatblock als Signaturkandidat, und zitierter Text konnte mit entfernt werden.
Geprüft wird jetzt auch das erste Kind-Element. An 38 Nachrichten mit dieser
Struktur gemessen: 16 fälschliche Treffer vorher, 5 danach.

Der Schalter bleibt experimentell und im Zweifel ausgeschaltet: Die verbleibende
Lücke betrifft Blöcke, in denen Signatur und Trenner zusammen liegen. Wer
Doppelsignaturen sicher vermeiden will, schaltet die Signatur im Mailprogramm
ab und überlässt sie dem Gateway.

## v1.7.190 — 2026-08-14 — Trennlinie zwischen Signatur und zitiertem Text

Bei Antworten stiess die Signatur je nach Mailprogramm unmittelbar an den
zitierten Text — ohne sichtbare Trennung. Das betraf Apple Mail und, entgegen
der bisherigen Annahme, auch Outlook für iOS.

**Warum es überhaupt einen Unterschied gibt.** Die Signatur wird vor den
zitierten Text gesetzt. Ob dabei eine Trennung entsteht, hängt davon ab, wie
das schreibende Programm seinen eigenen Strich anlegt:

* **Outlook Desktop** hängt ihn als Rahmenlinie an den Zitatblock selbst. Wer
  davor einfügt, schiebt den Strich mit nach unten — er trennt weiterhin
  richtig.
* **Outlook für iOS und OWA** setzen ein eigenständiges Linien-Element davor.
  Einfügen vor dem Zitat landet dahinter: Der Strich trennte dann den eigenen
  Text von der Signatur, und darunter klaffte nichts.
* **Apple Mail, Gmail und Thunderbird** setzen gar keinen Strich.

Die Unterscheidung ist also nicht „mobil oder nicht", sondern: gehört der
Strich zum Zitatblock oder ist er ein eigenes Element davor. Die frühere
Annahme, mobile Programme setzten generell keine Linie, stammte aus einer
Messung an Apple Mail und traf auf Outlook für iOS nicht zu — dort gab es eine,
sie wurde nur überschrieben.

**Jetzt** wird unterschieden: Ist bereits ein Strich vorhanden, wird er benutzt
— die Signatur rückt davor, es entsteht kein zweites Element. Fehlt einer, wird
selbst einer gesetzt, und zwar in derselben Form, die Outlook für iOS und OWA
verwenden, damit die Darstellung überall gleich aussieht. Bei Erstnachrichten
ohne Zitat bleibt es wie bisher ohne Linie.

Die Signatur rückt dabei ausschliesslich nach vorn und nur über Leerraum und
leere Elemente hinweg — steht zwischen Strich und Zitat geschriebener Text,
gehört der Strich dem Absender, und es bleibt bei einer eigenen Linie.

Nebenbei erkennt das Gateway den Zitatblock von Outlook für iOS jetzt auch an
dessen äusserem Container. Zuvor wurde die Signatur in Antworten dieses
Programms innerhalb des zitierten Blocks eingefügt statt davor.

## v1.7.189 — 2026-08-13 — Weboberfläche: Hub-Anbindung als eigenes Modul, Prüfungen lesen wieder mit

Achter und letzter Schritt der Aufteilung. Die 26 Adressen der Hub-Anbindung —
Konto, Zertifikatsbezug, Guthaben und Zahlwege — bilden nun ein eigenes Modul;
die zentrale Datei der Oberfläche fällt damit von 3.198 auf 2.922 Zeilen. Sie
lag vor dieser Umbaureihe bei 5.655 Zeilen mit sämtlichen 232 Adressen.

**Eine Prüfung wäre dabei beinahe blind geworden.** Die Zusage, dass
geldbewegende Adressen ohne gültige Zustimmung nicht ausgeführt werden, wird
nicht nur zur Laufzeit geprüft, sondern zusätzlich am Quelltext: dass jeder
Zahlweg in der Zuordnung steht, dass keine toten Einträge darin stehen, und
dass Aufladen und Abbuchungsauftrag ihre Prüfung wirklich aufrufen. Diese
Prüfung las genau eine Datei — die Adressen wären ihr mit diesem Umzug
entwischt.

Solche Prüfungen lesen jetzt die Oberfläche vollständig statt einer einzelnen
Datei, und eine weitere Prüfung schlägt fehl, sobald wieder jemand nur diese
eine Datei liest. Der Anlass ist nicht theoretisch: Im August war bereits eine
Prüfung auf ausgeplauderte Geheimnisse auf diesem Weg wirkungslos geworden und
blieb dabei grün.

Alle Adressen bleiben unverändert erreichbar — nachgewiesen über die
Momentaufnahme der Adresstabelle, die Prüfung auf tatsächliche Einbindung, die
Prüfung aller Anmeldewachen und den Abruf jeder einzelnen Adresse am laufenden
System, mit Gegenprobe gegen erfundene Adressen.

Für Betreiber ändert sich nichts.

## v1.7.188 — 2026-08-13 — Weboberfläche: Einrichtungsassistent als eigenes Modul

Innerer Umbau ohne sichtbare Änderung, siebter Schritt der Aufteilung. Die
33 Adressen des Einrichtungsassistenten — Assistentenseite, Azure-Anbindung,
Exchange-Connector, Schlüsseltresor und App-Pool — bilden nun ein eigenes
Modul; die zentrale Datei der Oberfläche fällt damit von 3.843 auf 3.198
Zeilen.

Zwei Hilfsfunktionen liegen dabei neu bei den geteilten Helfern statt in der
zentralen Datei: die Bildung der Rückadresse für die Anmeldung und die
Erkennung eines noch gesetzten Platzhalterkennworts. Beide werden vom
Assistenten und von den Anmelde- bzw. Übersichtsseiten gebraucht. Wären sie
mitgewandert, hätte die zentrale Datei sie aus einem Routenmodul zurückholen
müssen — das läuft zwar, kehrt aber die Abhängigkeitsrichtung um, die den
Umbau überhaupt beherrschbar macht.

Alle Adressen bleiben unverändert erreichbar — nachgewiesen über die
Momentaufnahme der Adresstabelle, die Prüfung auf tatsächliche Einbindung, die
Prüfung aller Anmeldewachen und den Abruf jeder einzelnen Adresse am laufenden
System. Für die Adressen, die dabei eine PowerShell-Sitzung zu Exchange
aufbauen und deshalb nicht in Sekunden antworten, wurde die Existenz
stattdessen ohne Ausführung des Endpunkts nachgewiesen, mit Gegenprobe gegen
erfundene Adressen.

Für Betreiber ändert sich nichts.

## v1.7.187 — 2026-08-13 — Abgelaufene Empfängerzertifikate werden nicht mehr zum Verschlüsseln benutzt

**Sicherheitsrelevant.**

Beim verschlüsselten Versand prüfte das Gateway bisher nur, **ob** für einen
Empfänger ein Zertifikat vorliegt — nicht, ob es noch gültig ist. Ein
abgelaufenes Zertifikat wurde stillschweigend weiterverwendet.

Das wiegt schwerer, als es zunächst klingt: Empfängerzertifikate sammelt das
Gateway zum Teil selbsttätig aus eingehenden signierten Nachrichten ein. Was
einmal im Bestand war, blieb dort und wurde ungeprüft benutzt. Die Ablaufdaten
wurden zwar berechnet und auf der S/MIME-Seite sowie im Tagesbericht angezeigt
— der Versandweg griff nur nie darauf zu.

**Jetzt** wird vor jedem verschlüsselten Versand geprüft: abgelaufen, noch
nicht gültig, oder nicht lesbar. In allen drei Fällen wird das Zertifikat
abgelehnt und der Empfänger wie einer ohne Zertifikat behandelt — die Nachricht
geht also über das Nachrichtenportal hinaus, ersatzweise per
Unzustellbarkeitsmeldung. Sie fällt nicht aus, sie nimmt nur einen anderen Weg.

Ein Zertifikat, das sich nicht lesen lässt, gilt bewusst als ungültig:
Verschlüsseln heisst, dem Inhaber des zugehörigen Schlüssels zu vertrauen — wer
die Datei nicht lesen kann, weiss nicht, wem.

Abgelehnte Zertifikate erscheinen im Tagesbericht, sobald welche auftreten. Das
ist kein Selbstzweck: Läuft ein Partnerzertifikat ab, bleibt der Versand
dauerhaft auf dem Ersatzweg, bis jemand ein neues hinterlegt.

**Was zu tun ist:** nichts. Wer im Tagesbericht abgelehnte Zertifikate sieht,
sollte beim betreffenden Partner ein aktuelles anfordern.

Die Prüfung auf **Widerruf** (Sperrlisten/OCSP) ist damit noch nicht abgedeckt
und folgt als eigener Schritt.

## v1.7.186 — 2026-08-13 — Widersprüchlicher Hinweis beim Firmenlogo

Unter dem Firmenlogo stand „Sofort wirksam — Speichern-Button nicht nötig",
direkt darüber lag der Speichern-Knopf der Karte. Der Hinweis war richtig,
las sich aber wie eine Aussage über den gesamten Abschnitt: Firmenname und
Aufbewahrungsdauer brauchen den Knopf sehr wohl, allein das Logo speichert
beim Hochladen selbst.

Der Hinweis ist jetzt am Logo festgemacht: „Hochladen und Entfernen wirken
sofort — der Speichern-Knopf unten gilt für die übrigen Felder."

Der Erklärtext beim Firmennamen wurde zudem gekürzt; das Feld ist mit
„Firmenname" ausreichend beschrieben.

## v1.7.185 — 2026-08-13 — Die Spalte "Heute" auf der Übersicht zeigt wirklich heute

Die Übersicht führt ihre Zahlen für Heute, drei Tage, Monate und Jahre. Die
Spalte "Heute" wurde jedoch nicht aus dem Tagesbestand berechnet, sondern als
Differenz zum letzten Tagesbericht — und dieser Bezugspunkt entsteht nur, wenn
der Tagesbericht eingeschaltet und eine Empfängeradresse hinterlegt ist.

Wo das nicht der Fall ist, wurde der Bezugspunkt nie gesetzt: Unter "Heute"
stand dann alles seit der Installation. Beobachtet mit 369 Fehlern unter
"Heute", die sämtlich aus dem Vormonat stammten, während "3 Tage" und der
laufende Monat korrekt 0 zeigten.

Die Spalte kommt jetzt aus der Tagesstatistik, die bei jedem Ereignis
mitgeschrieben wird — unabhängig von Berichten und Einstellungen. Der
Tagesbericht selbst rechnet unverändert weiter.

**Was zu tun ist:** nichts. Die gespeicherten Zahlen waren immer richtig, nur
ihre Darstellung in einer Spalte war es nicht. Wer den Tagesbericht nutzt, sah
ohnehin korrekte Werte.

## v1.7.184 — 2026-08-11 — Prüfung auf ausgeplauderte Geheimnisse war blind geworden

Eine Prüfung stellt sicher, dass die Einstellungen nur **maskiert** an die
Oberfläche gegeben werden — sonst stünden Zugangsdaten im HTML-Quelltext der
Einstellungsseite. Sie sah dafür in genau eine Datei.

Mit der laufenden Aufteilung dieser Datei in kleinere Module wanderten die
betroffenen Stellen heraus, und die Prüfung verlor lautlos ihre Wirkung: Sie
blieb grün, sah aber nichts mehr. Nachgestellt am 11.08.2026 — die Maskierung
liess sich entfernen, ohne dass die Prüfung oder eine der 546 automatischen
Prüfungen etwas meldete.

**Betroffen war nur die Prüfung, nicht das Produkt.** Die Maskierung selbst war
und ist an allen Stellen aktiv; es wurden zu keiner Zeit Zugangsdaten
ausgegeben. Handlungsbedarf besteht nicht.

Die Prüfung sieht jetzt in **alle** Quellen der Oberfläche statt in eine feste
Datei. Jede weitere Gruppe, die im Zuge der Aufteilung herauswandert, ist damit
automatisch mit erfasst.

## v1.7.183 — 2026-08-11 — Weboberfläche: Einstellungen als eigenes Modul

Innerer Umbau ohne sichtbare Änderung, sechster Schritt der Aufteilung. Die
vierzehn Adressen der Einstellungen bilden nun ein eigenes Modul; die zentrale
Datei der Oberfläche fällt damit von 5.655 auf 3.843 Zeilen.

Alle Adressen bleiben unverändert erreichbar — nachgewiesen über die
Momentaufnahme der Adresstabelle, die Prüfung auf tatsächliche Einbindung, die
Prüfung aller Anmeldewachen und den Abruf am laufenden System, jede Seite
zusätzlich anhand eines ihr eigenen Merkmals im Seiteninhalt.

Für Betreiber ändert sich nichts.

## v1.7.182 — 2026-08-10 — Ketten-Erkennung ist unabhängig von der Konfiguration nachprüfbar

Greift die Erkennung „in dieser Kette wurde bereits signiert", gibt es zwei
Ausgänge: Ist eine Antwort-Signatur hinterlegt, wird sie anstelle des vollen
Blocks gesetzt; ist keine hinterlegt, entfällt die Signatur ganz. Beide Fälle
schrieben bisher unterschiedliche Protokollzeilen.

Das machte die Nachprüfung von der eigenen Einrichtung abhängig: Wer eine
Antwort-Signatur hinterlegt hat, bekommt die eine Zeile nie zu sehen, wer keine
hat, die andere nicht — und wer nach der falschen sucht, hält eine
funktionierende Erkennung für ausgefallen.

Beide Zeilen tragen jetzt dasselbe Merkmal `SIG-KETTE:`. Eine Suche danach
erfasst jeden Fall, gleich wie eingerichtet ist.

Die Kennzahl „davon Signatur-Stapel verhindert" zählt weiterhin **beide**
Ausgänge: In beiden bleibt der vollständige Block ein zweites Mal aus, und
genau das ist die Zusage.

## v1.7.180 / v1.7.181 — 2026-08-10 — Antworten in Ketten erscheinen im Tagesbericht und auf der Übersicht

Ob die Erkennung „in dieser Kette wurde bereits signiert" tatsächlich greift,
war bisher nur im Protokoll zu sehen — und dorthin sieht im laufenden Betrieb
niemand. Die Folge ist bekannt: Dieselbe Erkennung lief zwölf Tage wirkungslos
mit, ohne dass es auffiel.

Tagesbericht und Übersicht führen deshalb zwei neue Zahlen: **Antworten in
Ketten** und **davon Signatur-Stapel verhindert**.

Gezählt wird dabei die Wirkung, nicht der Befund: Die zweite Zahl steigt nur,
wenn der vollständige Signaturblock ein zweites Mal tatsächlich ausgeblieben
ist — nicht schon, wenn die Kette bloss erkannt wurde. Der Unterschied ist
nicht theoretisch: Unterdrückt bereits ein Schlüsselwort im Betreff oder eine
vom Add-in gesetzte Signatur den Block, käme die Wirkung von dort, und die
Kennzahl dürfte sie sich nicht zuschreiben.

Zwei Zahlen und nicht eine, weil die zweite allein nicht zu deuten wäre. Eine
Null kann bedeuten, dass nichts erkannt wurde, obwohl es zu erkennen gab — oder
schlicht, dass niemand auf eine eigene Kette geantwortet hat. Erst im
Verhältnis wird daraus eine Aussage, die sich ohne Kenntnis der Innereien
beurteilen lässt.

Anders als die übrigen Kennzahlen erscheint die Zeile **auch mit einer Null**.
Bei den anderen ist eine Dauerzeile mit 0 nur etwas, das man überliest; hier
ist die Null die eigentliche Meldung. Laufen viele Antworten und wird keine
einzige erkannt, wird die Zeile zusätzlich hervorgehoben.

Dieselbe Überlegung steckt bereits hinter der Zählung ungewöhnlich aufgebauter
Belege: Eine Schutzfunktion, deren Wirken nirgends sichtbar ist, kann beliebig
lange ausfallen.

## v1.7.179 — 2026-08-10 — Signatur stapelt sich nicht mehr in Antwortketten

**Behebt einen Fehler, der seit v1.7.101 (29.07.2026) bestand.**

Antwortet jemand auf eine Kette, in der bereits eine Gateway-Signatur steckt,
soll der volle Signaturblock nicht erneut angehängt werden. Diese Erkennung
griff bei Korrespondenz nach außen nicht mehr — Empfänger sahen die Signatur
zwei- oder dreimal untereinander.

**Warum.** Die Erkennung hing an drei Merkmalen, die alle im Nachrichtentext
saßen: einem HTML-Kommentar, einer Element-Kennung und einer CSS-Klasse.
Outlook schreibt zitierten Text beim Antworten jedoch um und verwirft dabei
Kommentare, Kennungen und Klassen gleichermaßen. Innerhalb einer Organisation
bleiben die Merkmale erhalten, über die Grenze hinweg nicht — nachgemessen an
400 echten Nachrichten: bei internen Absendern durchgängig vorhanden, bei
keinem einzigen externen.

Bis Juli trug ein zusätzlicher Abgleich der Absenderzeile im zitierten Bereich
diese Fälle. Er wurde entfernt, weil er Fehlalarme erzeugte: Terminwerkzeuge
verschicken Benachrichtigungen unter der Adresse des Veranstalters, sodass
dessen Name im Zitat auftaucht, ohne dass er je geschrieben hätte. Mit dem
Wegfall blieben nur noch die Merkmale übrig, die außerhalb nie ankommen.

**Jetzt** entscheidet der Abgleich der Kopfzeilen `References` und
`In-Reply-To` gegen die Kennungen der Nachrichten, die dieses Gateway selbst
signiert hat. Diese Kopfzeilen halten eine Kette programmübergreifend zusammen
und werden beim Zitieren nicht umgeschrieben. Der frühere Fehlalarm kann dabei
nicht wieder auftreten: Verglichen wird auf Gleichheit von Kennungen, nicht auf
Ähnlichkeit von Text — eine Terminbenachrichtigung verweist auf keine
Nachricht, die dieses Gateway signiert hat.

**Zur Speicherung.** Abgelegt wird ausschließlich eine 16 Byte lange Prüfsumme
aus Postfach und Nachrichtenkennung. Gefragt wird nur, *ob* eine Kennung
vorkommt — sie selbst wird nie gebraucht. Damit liegen weder Kennungen noch
Betreffbezüge von Korrespondenz auf der Platte. Die Ablage ist nach Monaten
geteilt; nach drei Monaten wird die älteste vollständig verworfen. Gemessen bei
10.000 Nachrichten am Tag: rund 25 MB, Nachschlagen 0,08 ms je Nachricht.

**Was zu tun ist:** nichts. Die Ablage entsteht beim ersten Versand von selbst.
Bereits laufende Ketten werden ab der nächsten eigenen Nachricht darin erfasst —
für sie kann die Signatur also noch einmal doppelt erscheinen.

## v1.7.178 — 2026-08-10 — Die Rolle „Signatur-Editor" kann nur noch das, wofür sie gedacht ist

**Sicherheitsrelevant. Handlungsbedarf nur, wenn die Rolle vergeben ist.**

Das Gateway kennt zwei Rollen: Administrator und Signatur-Editor. Der
Signatur-Editor ist dafür gedacht, Signaturvorlagen und deren Inhalte zu
pflegen — die Navigation zeigt ihm entsprechend nur diesen Bereich.

Die Adressen dahinter waren jedoch überwiegend nur gegen „irgendwie angemeldet"
geschützt, nicht gegen die Rolle. Von 232 Adressen kamen 101 ohne
Verwaltungsrolle aus, davon **52 schreibende**. Ein Signatur-Editor konnte
damit unter anderem:

* den Dienst neu starten,
* eine Konfiguration einspielen oder ausleiten,
* Kennwörter ändern — auch das Kennwort der S/MIME-Schlüssel, was eine
  Neuverschlüsselung aller hinterlegten Schlüssel auslöst,
* Postfächer speichern und damit die Exchange-Verteilerliste umschreiben,
* eine **kostenpflichtige** Zertifikatsbestellung auslösen,
* den Postverkehr und den Protokollauszug einsehen.

Die Ursache ist unspektakulär: Beim Schreiben eines Endpunkts ist die einfache
Anmeldeprüfung der kürzere Weg, und ohne eine Prüfung fällt nicht auf, dass
damit eine Rolle mitgemeint ist. So ist das über viele Fassungen gewachsen.

**Jetzt gilt eine Positivliste.** Der Signatur-Editor erreicht 18 Adressen —
Vorlagen anlegen, ändern, umbenennen, löschen, Vorschau, Testmail, dazu lesend
die Postfachliste für die Auswahl des Vorschau-Postfachs und die
Vorlagen-Richtlinien. **Alles Übrige verlangt die Verwaltungsrolle.**

Die Übersichtsseite gehört nicht mehr dazu: Sie zeigt Postverkehr,
Protokollauszug, Lizenz und Kontingent. Ruft ein Signatur-Editor sie auf, wird
er auf die Signaturen weitergeleitet — bewusst eine Weiterleitung statt einer
Fehlermeldung, denn es ist die Startseite.

**Was zu tun ist:** Wer die Rolle bisher vergeben hat, sollte prüfen, ob die
betreffenden Personen für ihre Aufgabe künftig die Verwaltungsrolle brauchen.
Für reine Administratoren ändert sich nichts. Wer die Rolle nie vergeben hat —
sie muss in den Einstellungen ausdrücklich zugewiesen werden — war zu keiner
Zeit betroffen.

Damit die Abgrenzung nicht wieder verwischt, prüfen zwei neue Prüfungen jede
einzelne Adresse gegen die Positivliste, in beide Richtungen. Die
folgenreichsten Adressen sind zusätzlich namentlich festgehalten.

## v1.7.177 — 2026-08-10 — Weboberfläche: Postfachverwaltung als eigenes Modul

Innerer Umbau ohne sichtbare Änderung, fünfter Schritt der Aufteilung. Die
sechs Adressen der Postfachverwaltung bilden nun ein eigenes Modul; die
zentrale Datei der Oberfläche fällt damit von 5.655 auf 3.995 Zeilen.

Alle Adressen bleiben unverändert erreichbar — nachgewiesen über die
Momentaufnahme der Adresstabelle, die Prüfung auf tatsächliche Einbindung und
den Abruf am laufenden System. Die seit dieser Fassungsreihe bestehende Prüfung
aller Anmeldewachen greift dabei ebenfalls.

Für Betreiber ändert sich nichts.

## v1.7.176 — 2026-08-10 — Jede Adresse wird auf ihre Anmeldeprüfung geprüft

Beim Herauslösen der Sicherungs-Adressen in ein eigenes Modul — der vierte
Schritt der Aufteilung, für Betreiber ohne sichtbare Änderung — wurde getestet,
ob die vorhandenen Prüfungen den Verlust einer Anmeldeprüfung bemerken.

Sie taten es nicht. Die Anmeldeprüfung liess sich von der Adresse entfernen,
über die das vollständige Sicherungsarchiv heruntergeladen wird, ohne dass eine
der 500 Prüfungen anschlug. Die bestehende Prüfung sah nur zwei Stichproben an
— und eine Stichprobe trifft gerade die Adresse nicht, die man eben angefasst
hat.

**Das Archiv enthält den gesamten Datenbestand**: Einstellungen samt
Zugangsgeheimnissen, private Schlüssel, Postfachkonfiguration. Eine Adresse,
die beim Umsortieren ihre Prüfung verliert, gäbe all das heraus.

**Nichts davon ist je ausgeliefert worden** — der Fall trat nur in einem
absichtlich herbeigeführten Test auf, um die Prüfungen selbst zu prüfen. Es
besteht kein Handlungsbedarf; ein Update ist nicht dringend.

Neu ist eine Prüfung über **alle 232 Adressen**: Jede muss eine
Anmeldeprüfung tragen oder mit Begründung in einer Ausnahmeliste stehen.
Absichtlich offen sind derzeit 28 — die Anmeldung selbst, das
Nachrichtenportal und die S/MIME-Selbstbedienung (beide über ein Merkmal in
der Adresse geschützt), die Add-in-Dateien und die Gesundheitsprüfung. Drei
weitere prüfen die Anmeldung im eigenen Code statt über den gemeinsamen Weg
und sind ebenfalls vermerkt.

Zusätzlich abgesichert: Die Sicherungs-Adressen verlangen die
Verwaltungsrolle, nicht bloss eine Anmeldung. Der Unterschied ist im Quelltext
ein einziges Wort und beim Verschieben leicht zu verwechseln.

Die Ausnahmeliste wird in beide Richtungen geprüft — ein Eintrag für eine
Adresse, die es nicht mehr gibt oder die inzwischen geschützt ist, lässt die
Prüfung ebenfalls fehlschlagen. Sonst wächst so eine Liste nur, und mit ihr
die Zahl der Adressen, über die die Prüfung schweigt.

## v1.7.175 — 2026-08-10 — Weboberfläche: S/MIME-Adressen als eigenes Modul

Innerer Umbau ohne sichtbare Änderung. Nach dem Outlook-Add-in und dem
Nachrichtenportal bilden nun auch die 28 Adressen rund um S/MIME ein eigenes
Modul — Zertifikatsverwaltung, Erneuerung, Selbstbedienung und Key-Vault-Anbindung.
Die zentrale Datei der Oberfläche schrumpft damit von 5.017 auf 4.306 Zeilen.

Anders als bei den beiden vorigen Modulen lagen diese Adressen nicht als Block
beieinander, sondern über gut 2.800 Zeilen verstreut, mit fremden Adressen
dazwischen. Sie wurden deshalb nicht über Zeilenbereiche herausgetrennt, sondern
über den Syntaxbaum eingesammelt.

Zwei Hilfsfunktionen werden von mehreren Modulen gebraucht — die Anzeige der
Restlaufzeit des Transportzertifikats und die Ermittlung der öffentlichen
Adresse für das Add-in-Manifest. Sie lagen bisher in einem der Module und
wurden von der Hauptdatei zurückgeholt. Das lief, drehte aber die Abhängigkeit
um: Die Hauptdatei bindet Module ein, sie sollte nichts aus ihnen entnehmen.
Beide liegen jetzt an einem gemeinsamen Ort, und eine Prüfung hält die Richtung
künftig fest — sonst wiederholt sich der Fall bei jedem weiteren Modul.

Alle Adressen bleiben unverändert erreichbar; nachgewiesen über die
Momentaufnahme der vollständigen Adresstabelle, eine Prüfung auf tatsächliche
Einbindung und den Abruf aller 28 Adressen am laufenden System.

Für Betreiber ändert sich nichts.

## v1.7.174 — 2026-08-10 — Eine frische Installation liefert reproduzierbar denselben Stand

Seit v1.7.172 stehen die Python-Pakete vollständig fest. Drei Bestandteile des
Containers wanderten jedoch weiter, und wer in einigen Monaten neu installiert,
hätte etwas anderes bekommen als das, was hier geprüft wurde:

* **Basisabbild** — `python:3.11-slim` ist ein beweglicher Verweis; derselbe
  Name lieferte über die Monate verschiedene Python- und Debian-Stände. Er
  hängt jetzt an einer festen Prüfsumme (Python 3.11.15, Debian 13.6). Bewusst
  die architekturübergreifende Prüfsumme, damit der Bau auf ARM und x86
  gleichermaßen funktioniert.
* **ExchangeOnlineManagement** — wurde ohne Fassungsangabe installiert, holte
  also stets die neueste aus dem Katalog. Von allen beweglichen Teilen war das
  der folgenreichste: Dieses Modul steuert Verteilerlisten, Transportregeln und
  Postfachabfragen. Festgelegt auf 3.10.1.
* **PowerShell** war bereits festgelegt (7.6.2).

**Bewusst weiterhin beweglich bleiben die Debian-Systempakete.** Zwei Gründe:
Debian entfernt alte Paketfassungen aus dem Spiegel, sobald eine neue
erscheint — eine feste Angabe liesse den Bau wenige Wochen später mit
„Version nicht gefunden" scheitern, also genau dann, wenn jemand neu
installiert. Und dieser Weg ist es, über den Sicherheitsaktualisierungen von
OpenSSL und certbot überhaupt ins Abbild gelangen.

Nachgemessen an einem vollständigen Neubau ohne Zwischenspeicher: Python
3.11.15, Debian 13.6, PowerShell 7.6.2, Exchange-Modul 3.10.1 und alle 34
Python-Pakete stimmen mit dem produktiv laufenden System überein.

**Was zu tun ist:** nichts. Wer selbst baut, bekommt ab sofort den geprüften
Stand. Aktualisiert wird künftig bewusst — eine Prüfung schlägt fehl, sobald
eine dieser Festlegungen wieder aufgehoben wird.

## v1.7.173 — 2026-08-09 — Weboberfläche: Portal-Adressen als eigenes Modul

Innerer Umbau ohne sichtbare Änderung. Nach dem Outlook-Add-in bilden nun auch
die Adressen des sicheren Nachrichtenportals ein eigenes Modul. Alle Adressen
bleiben unverändert erreichbar; geprüft über die Momentaufnahme der
vollständigen Adresstabelle und eine zusätzliche Prüfung, dass jede
ausgelagerte Adresse auch tatsächlich eingebunden ist.

Für Betreiber ändert sich nichts.

## v1.7.172 — 2026-08-09 — Abhängigkeiten vollständig festgeschrieben

Bisher waren die elf direkt benutzten Fremdpakete auf feste Fassungen gesetzt.
Alles, was nur als deren Abhängigkeit mitkam, blieb frei — und wanderte. Bei
identischer Paketliste liefen vier verschiedene Fassungen desselben
Web-Bausteins nebeneinander: auf dem Entwicklungsrechner, im Testcontainer, im
Produktivsystem und in der fortlaufenden Prüfung.

Folgenlos ist das nicht. Eine dieser Fassungen änderte, wie Adressen intern
registriert werden; die Anwendung arbeitete korrekt, aber die Prüfung, die den
Verlust von Adressen verhindern soll, wurde blind dafür. Der Fehler zeigte
sich nur, weil die fortlaufende Prüfung zufällig eine andere Fassung benutzte
als der Entwicklungsrechner.

Neben der Paketliste steht jetzt eine vollständig aufgelöste Fassung aller 34
Pakete, und daraus wird gebaut. Sie stammt aus dem produktiv laufenden
Container — also aus dem Stand, der nachweislich Mails verarbeitet, nicht aus
einer frischen Auflösung. Ein neu gebauter Container ist damit paketgleich mit
dem Produktivsystem; nachgemessen, kein Unterschied.

**Was zu tun ist:** nichts. Wer selbst baut, bekommt ab sofort den
festgeschriebenen Stand. Wer ein Paket aktualisieren will, ändert weiterhin die
Paketliste und erzeugt danach die aufgelöste Fassung neu — eine Prüfung schlägt
fehl, wenn beide auseinanderlaufen.

## v1.7.171 — 2026-08-09 — Interne Prüfung der Adresstabelle erfasst ausgelagerte Gruppen

Keine Änderung am Produkt. Die Prüfung, die beim inneren Umbau sicherstellt,
dass keine Adresse verlorengeht, sah seit der neueren FastAPI-Fassung nur noch
die direkt eingetragenen Adressen — nicht die aus ausgelagerten Gruppen. Die
Adressen selbst waren stets erreichbar; unvollständig war die Prüfung.

Für Betreiber ändert sich nichts.

## v1.7.170 — 2026-08-09 — Weboberfläche: gemeinsames Fundament und erstes eigenes Routenmodul

Innerer Umbau ohne sichtbare Änderung. Die Weboberfläche lag als eine Datei mit
5.655 Zeilen und 232 Adressen vor. Anmeldung, Vorlagenverzeichnis und
Protokollkanal stehen jetzt in einem gemeinsamen Fundament, und die Adressen des
Outlook-Add-ins bilden das erste eigene Modul.

Für den Betrieb ändert sich nichts — alle Adressen bleiben unverändert
erreichbar, geprüft über eine Momentaufnahme der vollständigen Adresstabelle.

## v1.7.169 — 2026-08-09 — Datenverzeichnis an einer Stelle, per Umgebungsvariable verlegbar

Der Pfad des Datenverzeichnisses stand als Text an dreissig Stellen in achtzehn
Programmteilen. Dort liegen Zugangsdaten, private Schlüssel und die
Protokolldatenbanken — ein Ort, der sich nicht an einer Stelle ablesen lässt,
lässt sich auch nicht an einer Stelle absichern oder verlegen.

Er kommt jetzt aus der Einstellung `DATA_DIR` und lässt sich damit über die
Umgebung setzen, genau wie `TEMPLATE_DIR`. Ohne Angabe bleibt es bei
`/app/data`; für bestehende Installationen ändert sich nichts.

Nebenwirkung für die Zuverlässigkeit: Die Testsuite biegt das Verzeichnis jetzt
einmal zentral auf einen Wegwerf-Pfad um, statt achtzehn Programmteile einzeln.
Zuvor genügte ein vergessener Teil, damit ein Testlauf in das echte
Datenverzeichnis schrieb. Eine eigene Prüfung schlägt fehl, sobald wieder ein
fester Pfad eingebaut wird.

## v1.7.168 — 2026-08-08 — Wiederherstellung einzelner Elemente statt alles oder nichts

Die Wiederherstellung ersetzte bisher immer den gesamten Inhalt eines Backups.
Wer eine einzelne versehentlich überschriebene Vorlage zurückholen wollte, nahm
damit die vollständige Konfiguration des Sicherungszeitpunkts mit —
Postfach-Zuordnungen, Betriebsmodus, Schlüssel.

Nach der Auswahl einer Backup-Datei wird ihr Inhalt jetzt zunächst nur
**angezeigt**: Konfiguration und Daten nach Bereichen gegliedert
(Einstellungen, S/MIME-Schlüssel, ACME-Kontodaten, Exchange-Anmeldezertifikat,
Datenbanken) und darunter die Signaturvorlagen einzeln. Angehakt wird, was
zurückkommen soll; gleichnamige Elemente im Ziel werden dabei überschrieben,
alles Übrige bleibt unangetastet.

Eine Vorlage erscheint dabei als **ein** Eintrag, nicht als drei Dateien.
`.html`, `.txt` und die Baukasten-Daten gehören zusammen — einzeln wählbar wäre
jede Antwort ausser „alle drei" eine beschädigte Vorlage: Baukasten-Daten ohne
das zugehörige HTML ergeben eine Vorlage, die im Editor richtig aussieht und
beim Versand etwas anderes liefert. Ist eine Vorlage im Backup unvollständig,
steht das vor dem Zurückholen dabei.

Logs und Let's Encrypt-Daten stehen gar nicht erst zur Auswahl — sie werden
ohnehin nie wiederhergestellt.

Wird nichts ausgewählt, bleibt der Knopf gesperrt. Die Rückfrage vor dem
Ausführen nennt die betroffenen Elemente namentlich statt nur ihre Anzahl.


## v1.7.167 — 2026-08-07 — Freigegebene Mails hinterlassen keine Duplikate in „Gesendete Elemente"

Wird eine im Wartungsmodus zurückgehaltene Mail freigegeben, stand sie danach
mehrfach in den gesendeten Elementen des Absenders: einmal als Original des
sendenden Programms und je einmal für jeden Zustellvorgang des Gateways.

Der Grund: Exchange teilt eine Mail an mehrere Empfänger in getrennte Vorgänge
auf. Jeder wird einzeln zurückgehalten, einzeln freigegeben und legt sein
eigenes gesendetes Element an. Bei einer Mail an zwei Empfänger standen daher
drei Fassungen im Ordner.

Der reguläre Weg räumt das seit jeher auf und lässt genau eine Fassung stehen;
die Freigabe liess diesen Schritt aus. Sie stösst die Aufräumung jetzt ebenfalls
an — einmal je Nachricht, auch wenn mehrere Vorgänge derselben Mail freigegeben
werden.

Verschlüsselte Mails bleiben dabei ausdrücklich unberührt. Aufgeräumt wird,
indem die jüngste Fassung behalten wird — das wäre dort der Geheimtext, und der
Absender könnte seine eigene gesendete Nachricht nicht mehr lesen. Ein Duplikat
zu viel ist das kleinere Übel.

Voraussetzung ist wie bisher die Einstellung *Gesendete Elemente aktualisieren*.
Ist sie aus, wird am Postfach nichts verändert.


## v1.7.166 — 2026-08-07 — Der Rollbalken der Postfachtabelle ist jetzt wirklich erreichbar

Die Tabelle bekam in v1.7.163 einen eigenen Ausschnitt in Fensterhöhe, damit
ihr waagerechter Rollbalken nicht mehr unter der letzten Zeile liegt. Die dafür
angesetzte Höhe (`100vh - 240px`) war jedoch geschätzt: Tatsächlich beginnt die
Tabelle je nach Fenster und eingeblendeten Hinweisen 330 bis 380 px unterhalb
des Seitenanfangs. Der Ausschnitt ragte damit unten aus dem Bild — und genau
dort sitzt der Rollbalken. Man musste weiterhin die Seite rollen, um ihn zu
erreichen, und nahm dabei die feste Kopfzeile mit nach oben heraus.

Der Abstand lässt sich in einem Stylesheet nicht ausdrücken, weil er davon
abhängt, was über der Tabelle steht. Er wird jetzt gemessen — beim Aufbau der
Tabelle und bei jeder Änderung der Fenstergröße.

Eine feste Mindesthöhe entfällt dabei bewusst: Sie hätte in niedrigen Fenstern
die Unterkante wieder aus dem Bild geschoben, also genau den Fehler
wiederholt. Bleibt weniger als etwa 160 px Platz, gilt wieder das frühere
Verhalten — die Tabelle wächst, die Seite rollt; ein Guckloch mit drei Zeilen
wäre nicht besser.

Nachgemessen bei fünf Fenstergrößen von 1600×900 bis 900×540: Die Unterkante
liegt in allen Fällen im sichtbaren Bereich, die Kopfzeile bleibt beim Rollen
stehen. Auf Touchgeräten unverändert.


## v1.7.165 — 2026-08-07 — Verlustprüfung der Vorlagen-Rückübersetzung liegt wieder bei

Die Prüfung, dass beim Zurücklesen einer Vorlage aus HTML kein sichtbarer Text
verlorengeht, lief allein gegen das Vorlagenverzeichnis der jeweiligen
Installation. Seit die Vorlagen als Betriebsdaten aus der Versionsverwaltung
genommen wurden (v1.7.160), ist dieses Verzeichnis in einer frischen
Installation leer — die Prüfung fand nichts zu prüfen und schlug fehl.

Sie bringt ihre Prüfvorlagen jetzt selbst mit: im Baukasten erzeugte Fassungen,
eine handgeschriebene fremde Signatur ohne einen einzigen Platzhalter und eine
mit Entities und Sonderzeichen. Das eigene Vorlagenverzeichnis wird zusätzlich
geprüft, wo es vorhanden ist.


## v1.7.164 — 2026-08-07 — Feste Kopfzeile und mitlaufende Vorschau auch im verkleinerten Fenster

Beides hing an der Bildschirmbreite (ab 1100 px). Ein verkleinertes
Browserfenster am Rechner fiel damit in dieselbe Behandlung wie ein Telefon —
es ist zwar schmal, wird aber mit der Maus bedient, und dort ist der
waagerechte Rollbalken genauso schwer zu erreichen. Die Kopfzeile der
Postfachtabelle rollte weiterhin aus dem Bild.

Die Trennlinie verläuft nicht zwischen schmal und breit, sondern zwischen Maus
und Finger: Auf einem Touchgerät fängt ein Rollbereich innerhalb der Seite die
Wischgeste ab, mit einer Maus ist er ein Gewinn. Maßgeblich ist deshalb jetzt
das Zeigegerät.

Die mitlaufende Vorschau im Baukasten hatte dieselbe zu enge Grenze. Die beiden
Spalten stehen bereits ab 760 px Fensterbreite nebeneinander; die Vorschau
rollte davon, obwohl daneben Platz war. Sie bleibt jetzt ab dieser Schwelle
stehen. Untereinander umgebrochen — auf dem Telefon — bleibt es beim
Seitenrollen: eine festgesetzte Vorschau würde die Bausteinliste verdecken,
statt sie zu ergänzen.


## v1.7.163 — 2026-08-07 — Gesamtvorschau aus Signatur, Banner und Disclaimer; breite Bildschirme werden genutzt

### Vorschau: frei zusammenstellen

Die Vorschau-Seite hatte ein Auswahlfeld *Vorlage*. Banner und Disclaimer kamen
stillschweigend aus der Konfiguration des gewählten Postfachs — was ein Postfach
bekommt, liess sich damit ansehen, eine andere Zusammenstellung nicht.

Aus *Vorlage* wird **Signatur**, daneben stehen **Banner** und **Disclaimer**.
Alle drei kennen *— keine —*; damit lässt sich auch die Signatur weglassen, um
einen Banner für sich zu betrachten. Die Auswahl wird gemerkt, die Signatur ist
beim ersten Aufruf auf `default` vorbelegt.

Die Live-Vorschau im Baukasten bleibt unverändert: dort steht weiterhin, was das
Postfach **tatsächlich** bekäme — mit den ihm zugeordneten Banner- und
Disclaimer-Vorlagen.

### Breite Bildschirme

Alle Seiten waren auf 960 px begrenzt. Die Postfachtabelle braucht mit ihren
zehn Spalten rund 1020 px — sie lief damit auf **jedem** Desktop waagerecht
über, unabhängig von der Bildschirmbreite. Seiten, die Daten nebeneinander
zeigen (Postfächer, Baukasten), dürfen ab 1100 px Fensterbreite jetzt bis
1600 px breit werden. Fliesstext bleibt bei 960 px: über die volle Breite eines
grossen Bildschirms gesetzt, findet das Auge den Zeilenanfang nicht wieder.

### Postfachtabelle: der Rollbalken ist erreichbar

Der waagerechte Rollbalken sass unter der letzten Zeile. Bei einer langen
Postfachliste musste man erst ganz nach unten, um ihn überhaupt zu bedienen —
ohne Wischgeste gab es keinen anderen Weg. Auf breiten Bildschirmen bekommt die
Tabelle einen eigenen Ausschnitt in Fensterhöhe: der Balken sitzt damit immer
am unteren Rand des Sichtbaren, und die Kopfzeile bleibt stehen. Bei zehn
Spalten ist eine Ankreuzung ohne Überschrift nicht zu deuten.

Auf schmalen Geräten bleibt alles wie bisher.

### Baukasten: die Vorschau bleibt im Blick

Die Live-Vorschau stand oben rechts und rollte beim Arbeiten aus dem Bild —
gerade sie macht aber den Sinn der Sache aus. Auf breiten Bildschirmen bleibt
sie jetzt stehen und bekommt bei Bedarf einen eigenen Rollbereich.

Ausserdem: Kasten und Zwei Spalten führen ihre eigenen Einstellungen und ihren
Inhalt im selben Kartenkörper. Beim Kasten sind das neun Eingabezeilen und ein
Erklärabsatz zu Outlook, bevor der Inhalt überhaupt beginnt. Wer am Inhalt
arbeitet, rollte an Angaben vorbei, die er einmal gesetzt und nie wieder
angefasst hat. Diese Einstellungen stehen jetzt in einem zugeklappten
Aufklapper — *Rahmen, Farben & Abstände* beim Kasten, *Aufteilung &
Ausrichtung* beim Zweispalter —, der Inhalt beginnt direkt darunter. Ein Knopf
*Alles zuklappen* erscheint, sobald etwas geöffnet ist.


## v1.7.162 — 2026-08-07 — Freitext: leere Zeilen am Rand erzeugen keinen Umbruch mehr

Ein Freitext-Baustein, dessen Inhalt mit einer leeren Zeile beginnt oder endet,
setzte dafür einen Zeilenumbruch ins Ergebnis. Vor der ersten Textzeile stand
dann ein `<br>`; in einem Kasten klaffte oben eine Lücke, die niemand
eingegeben hatte — eine leere erste Zeile ist im Eingabefeld praktisch
unsichtbar.

Dass es ein Fehler und keine Auslegungssache war, zeigte der Vergleich der
beiden Ausgaben desselben Bausteins: Die Textfassung verwarf leere Zeilen
längst, die HTML-Fassung machte `<br>` daraus. Für Abstand gibt es den
Baustein *Abstand*, dessen Höhe einstellbar ist.

Leere Zeilen **innerhalb** des Textes bleiben erhalten — dort sind sie
gewollt.

Bestehende Vorlagen ändern sich beim nächsten Speichern; der eingegebene Text
bleibt unverändert, nur seine Darstellung.


## v1.7.161 — 2026-08-07 — Backup enthält die Baukasten-Daten, settings.json kommt mit 600 zurück

Zwei Lücken im Sicherungs- und Wiederherstellungsweg.

**Die Baukasten-Daten fehlten im Backup.** Gesichert wurden aus dem
Vorlagenverzeichnis nur `*.html` und `*.txt`, nicht aber die `*.meta.json` mit
den Bausteinen. Nach einer Wiederherstellung war die Signatur zwar da, im
Baukasten aber nicht mehr bearbeitbar: Er sah eine Vorlage ohne Bausteindaten
und bot an, sie aus dem HTML zurückzuübersetzen. Das ist ausdrücklich
verlustbehaftet — der Zurückleser erkennt nur, was er kennt, und eine fest
eingetragene Adresse bleibt bewusst Freitext statt Kontaktbaustein. Wer
sichert, um im Ernstfall weiterarbeiten zu können, braucht die Bausteine und
nicht bloß ihr Ergebnis. `*.meta.json` liegt jetzt im Backup; `.bak`- und
`.kaputt-*`-Zwischenstände bleiben draußen.

**`settings.json` wurde beim Wiederherstellen ohne Rechte-Vorgabe
geschrieben.** Sie entsteht als letzte Datei — sie ist der Konsistenz-Anker
und soll erst geschrieben werden, wenn alles andere gelungen ist. Dieser eine
Schreibvorgang lief an der gehärteten Routine vorbei. Auf einem eingerichteten
Gateway blieb es folgenlos: Die Datei existierte bereits mit `600`, und ein
Überschreiben behält die Rechte einer vorhandenen Datei. Fehlte sie dagegen —
der Wiederherstellungsfall auf einem frischen System, also der einzige, auf den
es ankommt —, entstand sie mit `644` und damit für jeden Benutzer des Hosts
lesbar. Sie enthält das Anwendungsgeheimnis (`CLIENT_SECRET`).

**Was zu tun ist:** nichts. Beim Start härtet das Gateway die Rechte im
Datenverzeichnis ohnehin nach. Wer nach einer Wiederherstellung nicht neu
gestartet hat, kann es prüfen:

```
ls -l data/settings.json     # erwartet: -rw-------
```

Signaturvorlagen werden weiterhin bewusst nicht als Geheimnisse behandelt —
sie sollen vom Host aus bearbeitbar bleiben.


## v1.7.160 — 2026-08-07 — Vorlagen sind Betriebsdaten und werden vom Update nicht mehr angefasst

Die Signaturvorlagen unter `templates/` lagen im Repository. Das Update läuft
als root über `git reset --hard` und schrieb sie damit bei jedem Durchgang neu.
Zwei Folgen:

* Die Dateien gehörten danach **root**. Der Dienst läuft als `appuser`
  (UID 1000) und konnte sie nicht mehr überschreiben — Speichern im Baukasten
  scheiterte, im Editor sichtbar als *„Unexpected token 'I', "Internal S"… is
  not valid JSON"*.
* Der Inhalt wurde auf den Repo-Stand **zurückgesetzt**. Im Baukasten
  vorgenommene Änderungen waren nach einem Update still verschwunden.

`templates/` ist jetzt aus der Versionsverwaltung genommen; nur ein leeres
`.gitkeep` bleibt, damit das Verzeichnis im Clone existiert. Fehlte es, legte
der Docker-Daemon den Bind-Mount-Quellpfad beim ersten Start als root an — der
Rechtefehler wäre dauerhaft.

**Was zu tun ist:** Beim Update auf diese Fassung entfernt Git die bislang
mitgelieferten Vorlagen aus `templates/` — es sind die Dateien, die auch im
Repository standen. Wer sie im Betrieb nutzt, sichert das Verzeichnis
**vorher**:

```
tar czf ~/templates-backup.tar.gz -C /opt/exo-gateway templates
```

und spielt die fehlenden Dateien danach zurück. Eigene, nie im Repository
vorhandene Vorlagen sind nicht betroffen. Sind die Rechte bereits verstellt,
richtet sie

```
sudo chown -R 1000:1000 /opt/exo-gateway/templates
```

Zweitens werden die drei Dateien einer Vorlage (`.meta.json`, `.html`, `.txt`)
jetzt über Temp-Datei und `replace()` geschrieben, und zwar alle drei oder
keine. Das hat zwei Wirkungen: Ein Fehlschlag hinterlässt keine neue
`meta.json` neben altem HTML mehr — Baukasten und ausgelieferte Signatur
liefen sonst unbemerkt auseinander. Und `replace()` benötigt Schreibrecht am
**Verzeichnis**, nicht an der Zieldatei; eine Vorlage mit fremdem Eigentümer
blockiert das Speichern damit nicht mehr. Geht wirklich nichts, erscheint eine
Meldung im Klartext statt eines Serverfehlers.


## v1.7.159 — 2026-08-07 — Baukasten: Vorschau-Knöpfe entfallen, Umwandlungs-Hinweis verschwindet

Im Signatur-Baukasten standen zwei Knöpfe „Vorschau aktualisieren" und
„Vorschau". Beide konnten nicht leisten, was ihr Name verspricht: Die
Live-Vorschau wird auf dem Server aus der **gespeicherten** Vorlage gerendert,
nicht aus den Bausteinen im Browser. Ein Druck darauf holte also genau das
zurück, was schon dastand — und legte nahe, man könne ungespeicherte
Änderungen begutachten. Beide Knöpfe sind entfernt; die Vorschau erneuert sich
beim Speichern und bei der Wahl des Postfachs. Der Platzhalter benennt das
unverändert: „Postfach wählen und Speichern für Live-Vorschau".

Aus demselben Grund fielen vier interne Auffrischungen weg, die nach dem
Einrahmen, Auflösen, Löschen und Verschieben in Spalten liefen: Sie holten die
gespeicherte Fassung und ließen dabei kurz „Lädt…" aufblitzen — der Anschein
einer Aktualisierung ohne Aktualisierung.

Der Hinweis **„Aus HTML übernommen"** verschwindet jetzt beim Speichern.
Bisher blieb er bis zum Neuladen der Seite stehen, obwohl sein Text danach
falsch war („erst mit Speichern wird daraus die neue Vorlage"). Der Knopf
„Verwerfen, beim HTML bleiben" darin leerte die Bausteinliste — nach dem
Speichern war die Vorlage aber bereits eine Baukasten-Vorlage, ein weiteres
Speichern hätte sie damit ausradiert.


## v1.7.158 — 2026-08-07 — Zeilenbausteine mit einheitlichem Abstand

Die Bausteine *Buchungslink* und *Social Media* im Signatur-Baukasten setzten
über sich einen zusätzlichen Abstand — 4 px bzw. 2 px. Kein anderer
Zeilenbaustein tut das; in einer Reihe gleichartiger Zeilen — Telefon,
E-Mail, Web, Termin buchen, LinkedIn — sprangen diese beiden sichtbar aus dem
Raster, und zwar unterschiedlich weit. Der Abstand entfällt; wer Luft zwischen
Zeilen möchte, setzt den Baustein *Abstand*.

Bestehende Vorlagen ändern sich beim nächsten Rendern von selbst; es ist nichts
zu tun.


## v1.7.157 — 2026-08-06 — Bestätigte Adressänderung erscheint ohne Neuladen

Steht die Bestätigung einer Konto- oder Rechnungsadresse aus, sieht die Seite
*Anbindung & Lizenzen* jetzt selbsttätig nach, ob sie eingetroffen ist. Bisher
blieb dort „wartet auf die Bestätigung" stehen, obwohl der Wechsel längst
vollzogen war — erst ein Neuladen zeigte den neuen Stand.

Bestätigt wird in einem anderen Fenster, oft auf dem Telefon; die Seite kann
davon nichts wissen. Wer im Nachbartab bestätigt und zurückwechselt, sieht den
neuen Stand deshalb sofort, ohne auf den nächsten Takt zu warten. Im
Hintergrund wird nicht abgefragt — der Bestätigungslink gilt 24 Stunden, so
lange ununterbrochen nachzusehen wäre Last ohne Nutzen.

Andere Vorgänge derselben Seite — Anbindung an den Hub, Zahlungen — warteten
bereits selbsttätig ab.


## v1.7.156 — 2026-08-06 — Verteilerlisten-Haken wirkt auch beim normalen Speichern

Der Haken „Verteilerliste nimmt auch Mail von außerhalb des Tenants an" wurde
nur von der Schaltfläche *In EXO speichern (DG aktualisieren)* übertragen. Wer
ihn setzte und auf *Speichern* drückte, bekam eine Erfolgsmeldung — in Exchange
änderte sich nichts, und die erwartete Mail blieb weiter aus.

Der Grund ist eine Eigenheit dieser Einstellung: Sie steht nicht nur in der
Konfiguration, sondern muss als `Set-DistributionGroup` nach Exchange getragen
werden. Das Speichern der Benachrichtigungen tut das jetzt selbst, sobald sich
der Haken geändert hat. Die Rückmeldung nennt danach ausdrücklich, was für die
Liste gilt.


## v1.7.155 — 2026-08-06 — „mehr" erscheint nur noch, wo wirklich mehr steht

Der Schalter zum Aufklappen gekürzter Erklärtexte richtete sich nach der
Zeichenzahl: ab 150 Zeichen erschien er. Wie viel Text in zwei Zeilen passt,
hängt aber an der Breite des Kastens — in einer breiten Karte stehen 250
Zeichen bequem in zwei Zeilen. Der Schalter versprach dann „mehr" und zeigte
beim Klick genau dasselbe.

Jetzt wird nachgemessen, ob der Text tatsächlich überläuft, und zwar um
mindestens eine weitere Zeile. Ein Überlauf von wenigen Pixeln entsteht durch
Rundung und Unterlängen und verbirgt nichts.

Texte in noch verborgenen Abschnitten — etwa in einer Karte, die erst nach dem
Laden erscheint — werden erst beurteilt, wenn sie sichtbar sind, statt vorab
geschätzt zu werden.

Ändert sich die Fensterbreite, wird neu beurteilt: Derselbe Text passt schmal
nicht und breit schon. Aufgeklappte Texte bleiben dabei offen.

Gemessen über neun Seiten: vorher 23 Schalter, davon 8 ohne verborgenen Inhalt
und 3 weitere ohne Wirkung beim Klick. Jetzt 12 Schalter, alle mit Inhalt, und
kein abgeschnittener Text ohne Schalter.


## v1.7.154 — 2026-08-06 — Eingabefehler stehen auch außerhalb der Anbindungsseite am Feld

Beanstandete Eingaben werden seit v1.7.96 unmittelbar am betroffenen Feld
gerügt statt in einer Sammelmeldung am Abschnittsende. Umgesetzt war das
allerdings nur auf der Seite *Anbindung & Lizenzen*. Die übrigen Formulare
zogen jetzt nach: Hostname und Client-ID der Einrichtung, Auswahl und URL des
Schlüsseltresors, der Zertifikatsimport und beide Stellen zur Wiederherstellung
eines Backups.

Zwei dieser Meldungen waren bisher ein Browser-Hinweisfenster (`alert`), das
den Bildschirm blockiert und weggeklickt werden muss, ohne zu zeigen, welches
Feld gemeint ist.

Eine Rüge verschwindet, sobald derselbe Vorgang erneut ausgelöst wird — sonst
bliebe sie am Feld stehen und behauptete einen Fehler, den es nicht mehr gibt.

Die Empfänger-Seite des sicheren Nachrichtenportals bleibt bei ihrer eigenen
Darstellung: Sie bindet das gemeinsame JavaScript bewusst nicht ein.


## v1.7.153 — 2026-08-06 — Prüfung auf unbenutzte Funktionen

`tools/deadcheck.py` meldet Funktionen im gemeinsamen JavaScript, die nirgends
aufgerufen werden. Die Prüfung läuft in der CI mit.

Die bisherigen Prüfungen suchten ausschließlich die Gegenrichtung: `jscheck`
findet Syntaxfehler, `jsscopecheck` Bezeichner ohne Deklaration. Eine
Deklaration ohne Verwendung ist für beide unauffällig — es ist ja gültiges,
lauffähiges JavaScript. Gefunden wurde solcher Code deshalb bisher nur von
Hand.

Erster Fund und zugleich entfernt: `setState()` stand in beiden Anwendungen,
war gespiegelt und wurde von keiner Stelle gerufen, auch nicht innerhalb der
eigenen Datei. Die Zustandsfarben setzt `showMsg()` selbst.

Verwendungen werden über beide Anwendungen hinweg gezählt: `common.js` ist
inhaltsgleich zu halten, eine nur vom Gateway benötigte Funktion steht deshalb
zwangsläufig auch im Hub — dort ist sie kein toter Code, sondern der Preis der
Spiegelung.


## v1.7.152 — 2026-08-06 — Lange Erklärtexte werden auf allen Seiten gekürzt

Die Kürzung langer Hinweistexte auf zwei Zeilen mit einem Schalter „mehr" gibt
es seit v1.7.96. Aufgerufen wurde sie allerdings nur auf der Seite *Anbindung &
Lizenzen*; auf allen übrigen Seiten standen die Texte weiterhin in voller Länge.
Der Aufruf sitzt jetzt in der gemeinsamen Grundvorlage und wirkt damit überall,
auch auf künftigen Seiten.

Betroffen sind **44 von 99** Erklärtexten — der längste umfasst 702 Zeichen. Die
kürzeren bleiben unverändert, die Schwelle liegt bei 150 Zeichen.

Zusätzlich erfasst die Kürzung nun auch Erklärungen, die als `div` statt als
Absatz ausgezeichnet sind. Kurze Hinweise hinter einem Eingabefeld (`span`)
bleiben bewusst außen vor: Die Zeilenbegrenzung macht aus ihnen einen Block und
verschöbe das Layout, ohne Platz zu sparen.

Die Erklärung zum Verteilerlisten-Haken aus v1.7.151 nutzt jetzt dieselbe
Mechanik statt eines eigenen Aufklappers.


## v1.7.151 — 2026-08-06 — Erklärung zum Verteilerlisten-Haken eingeklappt

Der Text neben dem neuen Haken stand in voller Länge in der Zeile. Er sitzt
jetzt hinter einem aufklappbaren „Wozu?", wie die übrigen Erklärungen.


## v1.7.150 — 2026-08-06 — Verteilerliste für Benachrichtigungen kann Mail von außen annehmen

Unter *Einstellungen → Benachrichtigungen* gibt es einen neuen Haken:
**Verteilerliste nimmt auch Mail von außerhalb des Tenants an.**

Exchange setzt an einer neuen Verteilerliste `RequireSenderAuthentication­Enabled`
auf `$true`. Mail von außerhalb des Tenants wird damit abgewiesen —
`550 5.7.133 SenderNotAuthenticatedForGroup` —, und zwar ohne Rückmeldung an
den Absender: Der Dienst bekommt eine Annahmebestätigung, die Liste erhält
nichts. Wer eine Verteilerliste als Ziel für Bestätigungs- oder
Rechnungsmails des Lizenz-Hubs einträgt, wartet vergeblich und sieht nirgends
einen Fehler.

Der Haken wird bei jedem Speichern in EXO geschrieben, nicht nur beim Anlegen —
er lässt sich also auch wieder zurücknehmen. Ohne Haken gilt Exchanges
Voreinstellung.

Die Verteilerliste der aktivierten Postfächer bleibt davon unberührt. Sie
empfängt keine Mail, sondern dient nur als Bedingung in den Transportregeln.

**Zusätzlich:** Steht eine Bestätigung für eine geänderte Konto- oder
Rechnungsadresse aus, weist der Kasten unter *Anbindung & Lizenzen* jetzt auf
genau diese Ursache hin.


## v1.7.149 — 2026-08-06 — Postfach-Filter nach Typ; Text zur Mindestabnahme berichtigt

**Postfächer** lassen sich jetzt zusätzlich zum Suchfeld nach Typ einschränken:
Benutzer, Shared, Raum & Gerät. Rechts daneben steht, wie viele der Postfächer
gerade sichtbar sind.

Die Knöpfe „Alle" und „Kein" wirken weiterhin nur auf sichtbare Zeilen — mit dem
Typfilter wird daraus „alle Shared-Postfächer aktivieren". Raum- und
Geräte-Postfächer bleiben dabei ausgenommen, weil ihre Felder gesperrt sind.

**Berichtigt:** Der Hinweistext zur Freigrenze nannte eine Mindestabnahme von
zehn Lizenzen. Die gibt es nicht mehr; Lizenzen sind einzeln buchbar. Der Text
war nach der Umstellung stehengeblieben, die Preisberechnung war davon nicht
betroffen.


## v1.7.148 — 2026-08-06 — Freitext-Baustein mit Auszeichnung

Der Baustein „Freitext" versteht jetzt eine schlanke Auszeichnung im Text:

```
**fett** · *kursiv* · [Beschriftung](https://ziel)
```

Auch `mailto:` und `tel:` sind als Ziel möglich; Links bekommen die eingestellte
Linkfarbe. Alles Übrige erscheint weiterhin als Zeichen — `<b>` bleibt `<b>`.

**Warum keine Formatierungsleiste.** Ein Editor mit Auszeichnungsknöpfen
erzeugt browserabhängiges HTML: derselbe Klick auf „fett" ergibt je nach
Browser ein anderes Element. Damit wäre nicht mehr bestimmbar, was beim
Empfänger ankommt — und genau diese Bestimmbarkeit trägt die
Outlook-Tauglichkeit. Hier entsteht das HTML aus einer festen Übersetzung:
dieselbe Eingabe ergibt überall dasselbe Ergebnis.

Die Übersetzung läuft auf bereits maskiertem Text, eingeschleuste Elemente sind
damit ausgeschlossen. Als Linkziel gilt eine Erlaubnisliste; alles andere bleibt
Text, ohne dass der Wortlaut verlorengeht.

**Beim Zurücklesen** werden Fettung, Kursivstellung und Links wieder zu
Auszeichnung — solche Absätze landen also im bearbeitbaren Baustein statt im
HTML-Baustein. Steckt mehr darin, bleibt es HTML: Eine unvollständige
Umwandlung wäre schlechter als gar keine, weil sie Gestaltung stillschweigend
wegwürfe.


## v1.7.147 — 2026-08-06 — Rückübersetzung erkennt mehr, zerschneidet weniger

**Fließtext bleibt zusammen.** Ein Satz mit Auszeichnung — Symbol, fetter Teil,
Text, Link — wurde bisher an den Element-Grenzen zerschnitten. Aus einem
umbrechenden Absatz wurden mehrere starre Zeilen, die an den früheren
Elementgrenzen brachen statt am Rand. Getrennt wird jetzt nur noch an echten
Absatzgrenzen.

**Reiner Text wird zum Freitext-Baustein.** Text ohne Auszeichnung ergibt jetzt
den Baustein mit Feldern für Schriftfarbe, -größe und Fettung — statt eines
HTML-Bausteins. Farbe, Größe und Auszeichnung werden aus dem Quelltext
übernommen. Sobald gemischte Auszeichnung im Spiel ist, bleibt es HTML: Ein
Textbaustein trägt eine Auszeichnung für den ganzen Text und kann „teils fett,
teils Link" nicht abbilden.

Die mitgelieferten Vorlagen zerfallen dadurch merklich feiner — die
Standardvorlage etwa in Grußformel, Felder, Abstände, Zweispalter mit Logo,
Anschrift und allen Kontaktbausteinen.


## v1.7.146 — 2026-08-06 — Kopierknöpfe in der Signaturvorschau

Die Ansichten „Plaintext" und „HTML-Quelltext" der Vorschau haben nun denselben
dezenten Kopierknopf oben rechts wie die Felder im Quelltext-Editor. Über einem
Codeblock nimmt er dessen dunkle Farbe an, statt als heller Fleck darin zu
stehen.


## v1.7.145 — 2026-08-06 — Speichern scheiterte an mitgetippten Einheiten

Wer in ein Zahlenfeld des Baukastens die Einheit mitschrieb — „12pt" statt
„12" — bekam beim Speichern die Meldung „Speichern fehlgeschlagen: Unexpected
token 'I' … is not valid JSON". Aus ihr war weder das Feld noch die Ursache zu
erkennen.

Betroffen waren zehn Felder: Innenabstände, Strichbreite, Ecken und Breite des
Kastens, Abstandshöhe, Trennlinien-Abstand, Logobreite, Etikett-Ecken und der
Spaltenabstand. Sie lesen die Zahl jetzt auch dann, wenn eine Einheit
dahintersteht; ist gar keine Zahl zu finden, gilt der Vorgabewert. Das Ergebnis
steht sofort in der Vorschau und lässt sich nachbessern.

Zusätzlich meldet der Speichervorgang Fehler beim Erzeugen jetzt als lesbaren
Text statt als Serverfehler — und schreibt in diesem Fall nichts, die bisherige
Fassung bleibt.


## v1.7.144 — 2026-08-06 — Add-in: übereinanderliegende Signaturen beim schnellen Wechseln

Wer im Add-in mehrfach hintereinander die Vorlage wechselte, bekam gelegentlich
zwei Signaturen übereinander — der Hintergrund stand doppelt und ließ sich
nicht mehr entfernen.

Zwei Wettläufe waren beteiligt:

* **Mehrere Abrufe gleichzeitig.** Ihre Antworten treffen in beliebiger
  Reihenfolge ein. Eine veraltete Antwort setzte dann noch das
  Erkennungsmerkmal der Signatur; das anschließende Ersetzen suchte nach einer
  Fassung, die nie im Text stand — und fügte hinzu, statt zu ersetzen. Jeder
  Abruf trägt jetzt eine laufende Nummer; überholte Antworten werden verworfen.
* **Lesen und Schreiben des Nachrichtentexts sind zwei Schritte.** Startete
  dazwischen ein zweiter Durchgang, las er den Stand vor dem Schreiben des
  ersten und schrieb ihn samt eigener Signatur zurück. Ein Ersetzen sperrt
  jetzt bis zu seinem Abschluss — auch bei einem Lesefehler, sonst bliebe die
  Sperre stehen.

**Menüband:** Der Knopf heißt jetzt „EXO Signatur"; die Gruppe darunter bleibt
„Signatur". Bisher stand beides gleich untereinander.


## v1.7.143 — 2026-08-06 — Quelltext-Änderungen finden in den Baukasten zurück

Wer eine Baukasten-Vorlage von Hand im Quelltext nachbesserte, sah beim
nächsten Öffnen die alten Bausteine — und verlor die Änderung, sobald er dort
speicherte. Die Rückübersetzung wurde nur angeboten, wenn eine Vorlage gar
keine Baukasten-Daten hatte.

Ist der Quelltext neuer als die Bausteine, werden diese jetzt aus dem
**aktuellen** Quelltext gelesen, und der Hinweis sagt es ausdrücklich: einmal
speichern, dann ist die Änderung übernommen. Maßgeblich ist der Zeitpunkt der
letzten Änderung beider Dateien.

Der Hinweis im Quelltext-Reiter stand bisher andersherum. Er sagt jetzt, was zu
tun ist: nach dem Ändern einmal auf „Baukasten" wechseln und dort speichern.


## v1.7.142 — 2026-08-06 — Text in Spalten und Kästen war größer als daneben

In einem Zweispalter oder Kasten erschien der Text größer als außerhalb — bei
gleicher Einstellung. Sichtbar wurde das als zu großer Zeilenabstand: In einer
Signatur mit Kontaktspalte standen die Zeilen dort 19 Pixel hoch, die Anschrift
daneben 17.

**Ursache.** Verschachtelte Tabellen erben die Schriftgröße nur, wenn das
Dokument im strengen Modus dargestellt wird. Mailprogramme rendern HTML
üblicherweise im Kompatibilitätsmodus, und dort fällt der Inhalt einer
verschachtelten Tabelle auf die Vorgabegröße des Programms zurück — meist 16
Pixel statt der eingestellten 11 pt (14,7 Pixel). Nachgemessen: derselbe Aufbau
ergibt mit Dokumenttyp-Angabe 17 Pixel, ohne 19.

Alle verschachtelten Tabellen tragen die Schriftangaben jetzt selbst. Betrifft
Zweispalter und Kästen; wer eine solche Vorlage im Baukasten speichert, bekommt
die Korrektur.

**Außerdem:** Der Hinweis im Quelltext-Reiter war irreführend. Er las sich, als
gewönne die Änderung am Quelltext. Tatsächlich gilt sie nur, bis im Baukasten
gespeichert wird — dann wird der Quelltext aus den Bausteinen neu erzeugt. Der
Hinweis sagt das jetzt.


## v1.7.141 — 2026-08-04 — Baukasten: Freitext und HTML-Code getrennt

Der bisherige Baustein „Freitext / HTML" erwartete rohes HTML — wer einfach
einen Satz schreiben und ihn fett oder farbig haben wollte, musste die Auszeich­
nung selbst tippen. Aus einem Baustein sind jetzt zwei geworden:

* **Freitext** — ein Eingabefeld für den Text, daneben Schriftfarbe, -größe und
  -art sowie fett, kursiv, unterstrichen und die Ausrichtung. Wie bei den
  übrigen Bausteinen. Der Text erscheint genau so, wie er eingegeben wurde:
  Zeichen wie `<` bleiben Zeichen, Zeilenumbrüche bleiben Umbrüche.
* **HTML-Code** — der bisherige Baustein, unverändert. Für Rechtstexte,
  Hinweisbänder und alles, was als fertiges HTML vorliegt.

Bestehende Vorlagen ändern sich nicht; ihr Baustein heißt jetzt „HTML-Code".
Beide stehen auch innerhalb von Kästen und Spalten zur Verfügung.


## v1.7.140 — 2026-08-04 — Zeilenabstand in Lexware-Belegen auf Briefmaß

Die Belege kommen aus einer Newsletter-Vorlage — erkennbar an deren
Klassennamen. Für einen Rundbrief ist die dort vorgegebene Zeilenhöhe von 150 %
richtig; in einer Rechnung ergibt sie zusammen mit den doppelten Zeilenumbrüchen
zwischen den Absätzen drei volle Zeilenhöhen Abstand. In Lexware selbst lässt
sich das nicht ändern.

Zeilenhöhen über 140 % werden im Lexware-Block jetzt auf 130 % gesetzt.
Unberührt bleiben:

* Werte darunter — die sind bereits briefartig,
* absolute Angaben wie `12px` — die gehören zu Trennlinien und Abstandszellen,
  dort wäre eine Änderung ein Layoutfehler,
* alle Nachrichten ohne den Lexware-Marker.

Bleibt nach der Korrektur eine zu große Zeilenhöhe übrig, erscheint das wie bei
der Ausrichtung im Tagesbericht — ein künftiger Vorlagenwechsel fällt damit
auf, statt still zu wirken.

An 13 tatsächlich versendeten Belegen geprüft: alle linksbündig, Zeilenhöhe
höchstens 130 %, sichtbarer Text unverändert.


## v1.7.139 — 2026-08-04 — Unbekannter Belegaufbau erscheint im Tagesbericht

Die in v1.7.138 eingeführte Kontrolle meldete einen unbekannten Belegaufbau
bisher nur ins Protokoll. Das ist fast so unsichtbar wie gar keine Meldung —
Protokolle liest im Alltag niemand, und genau daran ist der Fehler ein halbes
Jahr lang unbemerkt geblieben.

Solche Fälle werden jetzt gezählt und erscheinen im Tagesbericht, allerdings
nur, wenn es welche gab: Eine Dauerzeile mit dem Wert 0 würde überlesen.

Für Betreiber heißt das: Ändert der Rechnungsdienst seine Vorlage, steht das am
nächsten Tag in der Zusammenfassung — statt monatelang wirkungslos
mitzulaufen.


## v1.7.138 — 2026-08-04 — Lexware-Belege gingen weiterhin zentriert hinaus

⚠️ **Der Fix aus v1.6.4 lief seit einem Vorlagenwechsel bei Lexware wirkungslos
mit.** Rechnungen und Auftragsbestätigungen wurden weiter als schmale zentrierte
Spalte zugestellt.

**Ursache.** Die Korrektur suchte die Zentrierung an `<div>`-Elementen und an
`<center>`-Tags. Die Vorlagenfassung von August 2026 zentriert stattdessen über
`<table align="center">` und verwendet keine der beiden bisherigen Formen. Die
Funktion lief also weiter — sie fand nur nichts mehr. Geprüft an tatsächlich
versendeten Belegen: Alle trugen genau ein `align="center"`, und zwar an einer
Tabelle.

**Behoben.** Die Korrektur greift jetzt an jedem Element, das die Ausrichtung
tragen kann. Sie bleibt auf den Lexware-Block beschränkt — fremde Nachrichten
mit zentrierten Layouttabellen werden nicht angefasst — und ersetzt
ausschließlich das Wort `center`, ohne Inhalt zu berühren.

**Damit das nicht wieder unbemerkt bleibt:** Nach der Korrektur wird
nachgerechnet, ob noch eine Zentrierung übrig ist. Findet sich eine, steht das
als Warnung im Protokoll — ein künftiger Vorlagenwechsel fällt dann sofort auf,
statt monatelang still zu wirken. Dazu Prüfungen für alle bekannten Formen; es
gab bisher keine einzige.


## v1.7.137 — 2026-08-03 — Vorschau wählt ein Postfach vor, Auswahl durchgehend alphabetisch

**Die Vorschau steht nicht mehr leer da.** Vorausgewählt wird das zuletzt
benutzte Postfach, sonst das erste der Liste. Die Wahl gilt für die
Live-Vorschau im Editor und für die Vorschau-Seite gleichermaßen — wer zwischen
beiden wechselt, sieht dasselbe Postfach. Ist das gemerkte Postfach nicht mehr
vorhanden, wird still auf das erste zurückgefallen.

Eine Adresse in der Aufrufadresse hat weiterhin Vorrang; sie ist die Absicht
des Augenblicks.

**Die Vorlagenauswahl ist durchgehend alphabetisch.** Bisher stand „default"
vorangestellt, wodurch es von „default-without-greeting" durch mehrere fremde
Namen getrennt war — zwei offensichtlich zusammengehörige Einträge an
unzusammenhängenden Stellen. Die Standardvorlage wird jetzt mitsortiert.


## v1.7.136 — 2026-08-03 — Bausteine im Kasten ließen sich nicht entfernen

Wer im Baukasten einen Baustein **innerhalb eines Kastens** löschte, sah keine
Wirkung: Der Baustein verschwand aus den Daten, blieb aber auf dem Bildschirm
stehen. Beim nächsten Öffnen war er dann weg — dazwischen wirkte der Knopf
schlicht kaputt.

Ursache: Nach dem Entfernen wurden die Listen „links" und „rechts" neu
gezeichnet, wie sie ein Zweispalter führt. Ein Kasten führt seine Bausteine
aber unter „Inhalt", und diese Liste wurde nie aktualisiert. Betroffen war
ausschließlich der Kasten.

Zusätzlich aktualisiert sich die Vorschau jetzt sofort, wenn ein Baustein
innerhalb eines Kastens oder einer Spalte entfernt oder verschoben wird.


## v1.7.135 — 2026-08-03 — Pfeile im Baukasten zeigen, wenn sie nichts bewirken

Die Pfeile zum Verschieben eines Bausteins sahen immer klickbar aus — auch beim
obersten, beim untersten und bei einer Vorlage, die nur aus einem einzigen
Baustein besteht. Ein Klick tat dort nichts, was von einem Fehler nicht zu
unterscheiden ist.

Sie sind jetzt in diesen Fällen ausgegraut und gesperrt, mit einem Hinweis beim
Darüberfahren. Gilt für die Bausteinliste ebenso wie für die Listen innerhalb
von Kästen und Zweispaltern.


## v1.7.134 — 2026-08-03 — Vorlagen anlegen, umbenennen, sortiert auswählen

**Neue Vorlagen entstehen sofort.** Bisher führte „+ Neue Vorlage" nur auf die
Bearbeitungsseite; auf der Platte entstand nichts. Die Vorlage tauchte deshalb
erst nach dem ersten Speichern in der Auswahl auf — wer zwischendurch
wegnavigierte, fand seine Arbeit nicht wieder und legte sie ein zweites Mal an.
Jetzt wird sie leer angelegt und ist unmittelbar ausgewählt.

**Umbenennen** gibt es neu, neben Duplizieren. Die Verweise ziehen mit: die
Zuordnung je Postfach (Signatur-, Minimal- und Add-in-Vorlage), die Richtlinien
und eigene Richtlinien. Was nachgezogen wurde, meldet die Bestätigung.

Ohne dieses Nachziehen wäre Umbenennen gefährlicher als Löschen: Beim Löschen
fällt der Fehler sofort auf, beim Umbenennen zeigt ein Postfach stillschweigend
auf eine Vorlage, die es nicht mehr gibt — und der Dienst fällt wortlos auf die
Standardvorlage zurück.

**Die Auswahlliste ist alphabetisch** ohne Rücksicht auf Groß- und
Kleinschreibung. Bisher standen alle groß geschriebenen Namen vor allen kleinen,
sodass man seine Vorlage an zwei Stellen der Liste suchen musste. Die
Standardvorlage bleibt vorn.


## v1.7.133 — 2026-08-02 — Kopieren und Leeren im Quelltext-Editor

Die Felder für HTML- und Nur-Text-Signatur haben nun zwei kleine Knöpfe am
oberen rechten Rand: Inhalt kopieren und Inhalt leeren. Sie liegen im
Feldrahmen, kosten also keine Zeile Höhe, und treten erst hervor, wenn die Maus
in die Nähe kommt.

Das Leeren lässt sich rückgängig machen — der Knopf wechselt dafür sein
Symbol. Ohne diesen Rückweg wäre ein Fehlgriff endgültig: Ein per Skript
geleertes Feld stellt der Browser mit Rückgängig nicht wieder her, und darunter
liegt eine Vorlage, die beim nächsten Speichern verschwände.


## v1.7.132 — 2026-08-02 — Zweispalter verbog das Layout ringsum

Ein Zweispalter-Baustein setzte seine beiden Spalten direkt in die Haupttabelle
der Signatur. In HTML teilen sich aber alle Zeilen einer Tabelle dieselben
Spaltenbreiten — mit zwei sichtbaren Folgen:

* **Einspaltige Zeilen wurden gequetscht.** Eine Grußformel über einem
  Zweispalter mit breitem Logo belegte nur die erste Spalte und brach mitten im
  Satz um.
* **Ein zweiter Zweispalter erbte die Breiten des ersten.** Ein kleines
  Kalendersymbol mit Text daneben bekam den Einzug des grossen Firmenlogos, der
  Text begann weit rechts statt direkt neben dem Symbol.

Der Zweispalter liegt jetzt in einer eigenen Tabelle innerhalb einer Zelle. Er
ist damit ein Zeilenblock wie jeder andere, und seine Spaltenbreiten gelten nur
für ihn. Abstände, Trennlinie und Ausrichtung bleiben unverändert.

Betrifft alle Vorlagen mit Zweispalter — auch von Hand gebaute. Wer eine solche
Vorlage im Baukasten öffnet und speichert, bekommt das berichtigte Layout.


## v1.7.131 — 2026-08-02 — Signatur blieb nach dem Speichern leer

⚠️ **Wer eine HTML-Vorlage über den Baukasten umgewandelt und gespeichert hat,
sollte sie prüfen.** Die Vorlage konnte dabei unbrauchbar werden — Mails gingen
dann ohne Signatur hinaus.

**Ursache.** Beim Zurücklesen wurden Bedingungen entfernt, die innerhalb einer
Tabellenzelle stehen. Aus einer vollständigen Wenn-Dann-Anweisung blieb dabei
nur der Dann-Teil übrig — eine Vorlage, die kein gültiges Template mehr ist.
Die Vorlagensprache bricht darauf ab und liefert nichts. Sichtbar wurde das
erst beim Empfänger: Die Datei war gefüllt, im Editor sah alles richtig aus.

Die eingebaute Verlustprüfung konnte das nicht sehen — sie vergleicht
sichtbaren Text, und Steueranweisungen zählen dort zu Recht nicht mit. Eine
Vorlage kann also inhaltlich vollständig und trotzdem unbrauchbar sein.

**Behoben und abgesichert.** Bedingungen innerhalb einer Zelle bleiben jetzt
unangetastet. Zusätzlich drei Sperren beim Speichern:

* Eine leere Bausteinliste wird abgelehnt — sie ergäbe eine Vorlage ohne Inhalt.
* Die erzeugte Vorlage wird vor dem Schreiben auf Gültigkeit geprüft. Schlägt
  das fehl, bleibt die bisherige Fassung stehen.
* Vor jedem Überschreiben wird die bisherige Fassung als `.bak` gesichert.


## v1.7.130 — 2026-08-02 — Rückübersetzung erkennt eingebettete Bilder

Ein Bild, das allein in einer Spalte steht, kam beim Umwandeln als roher
Quelltext an statt als Bild-Baustein. Betroffen war unter anderem das
Firmenlogo der mitgelieferten Vorlagen — samt der eingebetteten Bilddaten, was
in der Bausteinliste eine unlesbare Zeile ergab.

Ursache: Für einen Bereich ohne Zeilenstruktur liefen die Erkennungsregeln gar
nicht erst an. Sie greifen jetzt auch dort. Nebenbei wird damit auch der
Terminlink als eigener Baustein erkannt.


## v1.7.129 — 2026-08-02 — Rückübersetzung erkennt den Kontaktblock der Standardvorlage

Der Kontaktblock der mitgelieferten Vorlagen — Logo links, Kontaktdaten rechts,
dazwischen eine senkrechte Linie — wurde beim Umwandeln als ein einziger
Textbaustein übernommen. In der Bausteinliste stand damit ein unverständlicher
Block HTML statt Logo, Telefon, Mobil, E-Mail, Webseite und Anschrift.

Drei Ursachen, alle behoben:

* **Die Trennlinie ist eine eigene Zelle.** Der übliche Aufbau hat drei Zellen
  für zwei Spalten. Die schmale mittlere zählte als Inhaltsspalte, damit waren
  es drei — und drei Spalten sind kein Zweispalter. Eine Zelle ohne eigenen
  Inhalt, aber mit seitlichem Rahmen, gilt jetzt als Trenner. Eine leere Zelle
  **ohne** Rahmen bleibt eine echte Spalte.
* **Zwei Spalten in einer Zelle.** Bei gewachsenen Signaturen steckt der
  Kontaktblock als eigene Tabelle innerhalb einer Zeile der äußeren. Dieser
  Aufbau wurde nicht erkannt.
* **Doppelt maskierte Beschriftungen.** Beschriftungen wie `Phone:` mit
  geschützten Leerzeichen wurden unverändert übernommen und beim Ausgeben
  erneut maskiert — beim Empfänger wäre statt eines Abstands der Quelltext
  sichtbar geworden.

Die Standardvorlage zerfällt jetzt in Grußformel, Name, Textzeile, den
Kontaktblock als Zweispalter (Logo · Firma, Telefon, Mobil, E-Mail, Webseite,
Anschrift) und den Terminlink.


## v1.7.128 — 2026-08-02 — Rückübersetzung: Leerzeilen und Grußformeln

Zwei Verfeinerungen aus dem Übernehmen einer echten Signatur:

**Leerzeilen werden zu Abstandshaltern.** Wer in Outlook eine Leerzeile setzt,
erzeugt ein geschütztes Leerzeichen, oft in ein leeres Element verpackt. Bisher
wurde daraus ein Textbaustein mit dem Inhalt `&nbsp;` — man sieht ihm in der
Bausteinliste nicht an, wozu er da ist. Jetzt entsteht ein Abstand, benannt und
in der Höhe einstellbar.

**Nicht jede erste Zeile ist eine Grußformel.** Bisher galt die erste Textzeile
als solche. In einer Signatur steht dort aber häufig der Name — aus „Max
Mustermann" wurde eine „Grußformel". Auf die Darstellung wirkte sich das nicht
aus, auf die Verständlichkeit der Bausteinliste sehr wohl. Erkannt werden jetzt
nur noch Zeilen, die auch nach einer Grußformel klingen.


## v1.7.127 — 2026-08-02 — Rückübersetzung: Inhalt neben Tabellen ging verloren

Geprüft an Nachrichten echter Geschäftskontakte. Dabei kam ein Fehler zutage,
der auch eigene Vorlagen trifft:

**Stand in einem Bereich sowohl Fließtext als auch eine Tabelle, wurde nur die
Tabelle gelesen** — alles daneben fiel weg. An einer echten Nachricht gemessen:
164 von 174 Wörtern. Für Vorlagen heißt das: Sobald jemand eine Zeile über oder
unter seine Tabelle schreibt, wäre sie beim Umwandeln verschwunden. Der
Verlustschutz hat das abgefangen und die Vorlage als Ganzes übernommen, aber
zerlegt wurde eben auch nichts.

**Nachrichten mit Kopfbereich wurden nicht aufgeschlüsselt.** Ein
HTML-Dokument hat zwei Teile, Kopf und Rumpf. Der Abstieg in den Inhalt hielt
deshalb sofort an, und die gesamte Signatur landete in einem einzigen Baustein.
Der Kopfbereich wird jetzt übersprungen, und die Formatvorlagen darin zählen
nicht mehr als sichtbarer Text — sonst hätte allein deren Wegfall wie ein
Inhaltsverlust ausgesehen.

Ergebnis an denselben 21 Nachrichten: keine greift mehr auf den Verlustschutz
zurück (vorher 19), weiterhin kein Verlust und keine Verfälschung.


## v1.7.126 — 2026-08-01 — Rückübersetzung an echten Fremdsignaturen geschärft

Der Algorithmus wurde gegen 276 tatsächlich empfangene HTML-Nachrichten
verschiedener Absender geprüft. Ergebnis: keine Abstürze, kein Verlust — aber
drei Schwächen, die sich an selbst erdachten Beispielen nicht zeigen konnten.

**Feste Angaben wurden zu Platzhaltern.** Eine verlinkte Adresse wie
`mailto:info@fremdefirma.de` wurde als Kontaktbaustein erkannt. Der setzt beim
Anzeigen die Adresse des jeweiligen Postfachs ein — die Signatur hätte
unverändert ausgesehen, aber etwas anderes gezeigt. Kontaktbausteine entstehen
jetzt nur noch, wenn im Ziel tatsächlich ein Platzhalter steht; feste Angaben
bleiben wortgetreu. Dasselbe galt für den Alternativtext von Bildern: Dort
stand bisher immer der Firmenname des Postfachs. Eigene Texte werden jetzt
übernommen, fehlende bleiben leer statt erfunden zu werden.

**Signaturen ohne Tabellenlayout.** 156 der 276 Nachrichten verwendeten
`<div>`- und `<p>`-Auszeichnung statt Tabellen; sie fielen deshalb komplett als
ein Textbaustein an. Solche Signaturen werden jetzt ebenfalls in einzelne
Bausteine zerlegt.

**Verschachtelte Hüllen.** Echte Nachrichten bringen mehrere ineinander
liegende Rahmen-Elemente mit, die je nur ein Kind enthalten. Diese werden nun
durchstiegen, statt alles darunter als einen Baustein zu behandeln.


## v1.7.125 — 2026-08-01 — Rückübersetzung: mitgelieferte Vorlagen werden jetzt zerlegt

Zwei der mitgelieferten Vorlagen fielen bei der Umwandlung in HTML auf den
Verlustschutz zurück und wurden vollständig als ein Freitext übernommen. Ursache
war der Ausdruck, der Jinja-Bedingungen um einzelne Zeilen erkennt: Er konnte
über das Ende einer Bedingung hinausgreifen und spannte dann vom ersten `{% if %}`
mitten in einer Tabellenzelle bis zum letzten `{% endif %}` am Dateiende. Alles
dazwischen fiel weg — bei einer Vorlage der komplette Kontaktblock mit Telefon,
Mobilnummer und Anschrift.

Sichtbar wurde das nur, weil nach der Umwandlung gegengerechnet wird, ob
derselbe sichtbare Text herauskommt. Der Ausdruck ist jetzt beidseitig begrenzt.


## v1.7.124 — 2026-08-01 — HTML-Vorlagen in den Baukasten übernehmen

Vorlagen, die von Hand geschrieben wurden, ließen sich bisher nur als Quelltext
bearbeiten. Beim Wechsel auf den Baukasten wird das HTML jetzt in Bausteine
zurückgelesen — als **Vorschlag**: Die Vorschau zeigt, was dabei herauskommt,
und erst „Speichern" macht die Umwandlung verbindlich. Wer sie verwirft oder die
Seite verlässt, behält seine Vorlage unverändert.

Erkannt werden Grußformel, Felder, Anschrift, Trenner, Abstand, Logo, die
Link-Bausteine, Zweispalter, Kasten, Etikett — und aus dem Aufbau des jeweiligen
HTML auch deren Einstellungen: Rahmenseite, Innenabstände, Farben, Breiten. Bei
Vorlagen, die aus dem Baukasten stammen, bleibt dabei nichts auf der Strecke;
das ist über einen Rundlauf abgesichert (erzeugen → zurücklesen → erneut
erzeugen ergibt dasselbe).

**Was nicht sicher erkennbar ist, wird Freitext** statt geraten. Ein
Freitext-Baustein gibt sein HTML unverändert wieder aus — das Ergebnis sieht
also aus wie zuvor. Falsch geratene Struktur wäre schlimmer als gar keine: Sie
sähe richtig aus, bis jemand etwas ändert.

**Verlustschutz:** Nach der Umwandlung wird gegengerechnet, ob derselbe
sichtbare Text herauskommt. Stimmt das nicht, wird der Vorschlag verworfen und
die Vorlage vollständig als ein Freitext-Baustein übernommen, mit Hinweis. Zwei
der mitgelieferten Vorlagen greifen auf diesen Weg zurück — sie sind damit
unverändert, aber weiterhin nur als HTML zu bearbeiten. Ein stiller Verlust ist
das schlimmere Ergebnis: Eine Blockliste sieht plausibel aus, und in der
Vorschau fällt gerade das nicht auf, wonach niemand sucht.


## v1.7.123 — 2026-08-01 — Signatur nachträglich einrahmen

Ein Kasten lässt sich jetzt um eine **fertige** Signatur legen: „Signatur
einrahmen" verschiebt die vorhandenen Blöcke als Ganzes hinein. Bisher entstand
ein neuer Kasten leer, und der Inhalt hätte darin Block für Block neu aufgebaut
werden müssen — bei einer gewachsenen Signatur viel Arbeit und jede Gelegenheit,
etwas zu vergessen.

Das Gegenstück heißt „Kasten auflösen (Inhalt behalten)" und steht in den
Einstellungen des Kastens. Ohne diesen Weg wäre die einzige Rücknahme das
Löschen des Kastens — das nimmt den Inhalt mit, also die ganze Signatur.

Zweimal einrahmen ergibt einen Kasten im Kasten; die Darstellung hält das aus,
der Editor fragt vorher nach.

**Behoben:** Der in v1.7.122 eingeführte Baustein „Etikett + Text" ließ sich
nicht in einen Kasten legen — ausgerechnet die Kombination, aus der ein
eingerahmtes Hinweisband besteht.


## v1.7.122 — 2026-08-01 — Baukasten: Hinweisbänder, Etiketten, Duplizieren

**Kasten:** Der Rahmen lässt sich jetzt auf eine Seite beschränken (links, oben,
rechts, unten statt umlaufend), und der Innenabstand ist waagerecht getrennt
einstellbar. Damit sind Hinweisbänder mit farbigem Balken an der linken Kante
im Baukasten nachbaubar — bisher gingen sie nur von Hand: ein umlaufender
Rahmen ist etwas anderes, und ein Band braucht mehr Abstand zur Seite als nach
oben, sonst klebt der Text am Rand oder das Band wird zu hoch.

Runde Ecken werden in Outlook über eine VML-Form nachgebildet, die immer
umlaufend zeichnet. Bei einem einseitigen Rahmen entfällt sie deshalb — sonst
entstünde dort ein Rahmen ringsum, also das Gegenteil der Absicht.

**Neuer Baustein „Etikett + Text":** ein farbiges Kästchen mit kurzem Wort
(„RSS", „NEU"), dahinter Fließtext, der HTML enthalten darf. Als Freitext
mussten dafür bisher sechs zusammengehörige Angaben von Hand getroffen werden,
und eine spätere Farbänderung war in jeder Vorlage einzeln nachzuziehen.

**Duplizieren:** Vorlagen lassen sich kopieren — samt Baukasten-Daten. Wer
bisher den HTML-Quelltext einer Baukasten-Vorlage in eine neue kopierte, erhielt
eine Kopie, die sich nur noch als Quelltext bearbeiten ließ: das HTML ist das
Erzeugnis, die Blockliste die Quelle, und eine Rückübersetzung gibt es nicht.
Hat die Ausgangsvorlage keine Baukasten-Daten, sagt die Meldung das ausdrücklich.

**Behoben:** In der Nur-Text-Fassung blieben HTML-Entities unaufgelöst — aus
„Tipps &amp; Tools" wurde wörtlich `Tipps &amp;amp; Tools`, aus einem festen
Abstand `&amp;nbsp;`. Betroffen war jeder Freitext mit Entities. Die Umwandlung
liegt jetzt an einer Stelle: erst Tags entfernen, dann Entities auflösen — in
der anderen Reihenfolge würde aus einem maskierten `&amp;lt;b&amp;gt;` erst ein
Tag und dann gelöschter Inhalt.


## v1.7.121 — 2026-08-01 — Rechnungsadresse getrennt einstellbar

Unter „Anbindung" steht neben der Kontoadresse jetzt „Rechnungen an". Ohne
eigenen Eintrag zeigt das Feld die Kontoadresse mit dem Zusatz „(wie Konto)" —
ein leeres Feld ließe offen, ob Rechnungen überhaupt irgendwo ankommen.

Warum getrennt: An der Kontoadresse hingen bisher beides — Zahlungsbelege und
Mitteilungen, die Handeln verlangen (Zertifikate, Nutzungsbedingungen, Sperren).
Wer sie auf ein Rechnungspostfach legte, verlor die zweite Art; wer sie beim
Betrieb ließ, schickte Belege dorthin, wo sie niemand braucht. Die
Rechnungsadresse nimmt jetzt genau drei Nachrichten auf: Rechnung, Gutschrift,
Erstattung.

Wirksam wird sie erst nach dem Klick in der Bestätigungsmail an die neue
Adresse; bis dahin gehen Rechnungen weiter an die Kontoadresse. Ein Tippfehler
kostet damit nur die Wirkung, nicht die Zustellung — was hier zählt, weil ein
Fehlversand keine Fehlermeldung erzeugt und erst auffiele, wenn jemand eine
Rechnung vermisst. Das Feld zu leeren und zu speichern setzt sofort auf die
Kontoadresse zurück, ohne Bestätigung: der Rückfall ist die ohnehin bestätigte
Adresse.

Setzt Hub v0.24.81 voraus.


## v1.7.120 — 2026-08-01 — Kontoadresse selbst ändern

Unter „Anbindung" steht jetzt die Adresse, unter der das Konto beim Hub geführt
wird, mit einem Knopf zum Ändern. An dieser Adresse hängen Guthaben, Rechnungen,
Gutschriften und die Mitteilungen zu Lizenz und Zertifikaten — darunter auch
solche, die eine Antwort verlangen. Ein gemeinsam betreutes Postfach ist dafür
besser geeignet als ein persönliches; ein reines Rechnungspostfach dagegen nicht,
weil dort Mitteilungen auflaufen, die niemand liest.

Der Wechsel wird hier nur angefordert. Vollzogen wird er über einen Klick in der
**neuen** Adresse. Der Grund: der Zugangsschlüssel liegt in diesem Gateway.
Genügte er, wäre er zugleich der Schlüssel zu Guthaben und Zahlungsbeziehung —
ein Wechsel auf eine fremde Adresse zöge alles mit. Die bisherige Adresse wird
über die Anforderung wie über den Vollzug unterrichtet. Solange die Bestätigung
aussteht, zeigt die Karte den offenen Wechsel und lässt ihn zurücknehmen.

Guthaben, Lizenzen und der API-Schlüssel bleiben beim Wechsel erhalten; an der
Anbindung ist nichts einzustellen. Die lokal angezeigte Adresse zieht das
Gateway nach dem Vollzug selbst nach — maßgeblich ist die beim Hub, nicht die
gespeicherte Kopie.

Setzt Hub v0.24.80 voraus.


## v1.7.119 — 2026-07-31 — Umschalter für Dunkelmodus und Kontomenü auf dem Telefon erreichbar

In der Kopfleiste konnte der Name des Gateways nicht schrumpfen. War er lang,
schob er alles Nachfolgende über den rechten Rand: Auf einem Telefon lagen der
Umschalter für die helle und dunkle Darstellung sowie das Kontomenü — und damit
auch das Abmelden — außerhalb des sichtbaren Bereichs. Die Leiste lässt sich
nicht seitlich schieben, und das Klappmenü nimmt nur die Seitenlinks auf; beide
waren dort schlicht nicht erreichbar.

Der Name wird auf schmalen Bildschirmen jetzt gekürzt, die Bedienelemente haben
Vorrang. Die Fassungsnummer entfällt dort; sie steht weiterhin unter
Einstellungen → Update & Backup.

---

## v1.7.118 — 2026-07-31 — Erklärende Nachrichten rund um die Zertifikatsbestätigung

Beim Bezug eines Zertifikats über einen Anbieter, der die Adresse per
Bestätigungslink prüft, erhält der Postfachinhaber eine Nachricht der
Zertifizierungsstelle: meist englisch, von einem ihm unbekannten Absender,
mit der Aufforderung, binnen 24 Stunden einen Link anzuklicken. Diese
Nachricht warnt sogar ausdrücklich davor, zu bestätigen, wenn man nichts
bestellt habe — bestellt hat aber der Arbeitgeber. Merkmal für Merkmal
entspricht sie dem Muster einer Täuschungsmail; wer geschult ist, klickt zu
Recht nicht, und der Bezug scheitert.

Das Gateway schickt deshalb jetzt zwei eigene Nachrichten aus der bekannten
Absenderdomäne:

* **Vor der Bestätigungsmail:** Einordnung des Vorgangs — die kommende
  Nachricht ist echt, es geht ausschließlich um den Nachweis, dass das
  Postfach der Person gehört, es wird kein Passwort abgefragt und nichts
  installiert. Mit dem Hinweis, im Zweifel die eigene IT zu fragen.
* **Nach der Ausstellung:** Entwarnung — es ist nichts weiter zu tun. Die
  Zertifizierungsstelle lädt in ihrer Ausstellungsmail zum Installieren des
  Zertifikats ein; das ist hier gegenstandslos, weil der Server den Schlüssel
  hält und die Signatur setzt.

Beide Nachrichten lassen sich über `NOTIFY_USER_CERT` abschalten, wenn die
Belegschaft nicht vom Gateway angeschrieben werden soll.

Nicht betroffen ist der Bezug über ACME: dort beantwortet das Gateway die
Prüfnachricht selbst, der Postfachinhaber muss nichts tun.

---

## v1.7.117 — 2026-07-31 — Nach dem Bezahlen wird der Stand zuverlässig nachgezogen

Die Bezahlseite meldet den Abschluss zurück, damit sich die Lizenz- und
Kontokarte von selbst aktualisiert. Diese Meldung kam jedoch nach einer festen
Wartezeit — nicht dann, wenn die Zahlung tatsächlich verbucht war. Dauerte die
Verarbeitung länger, zeigte die Seite nach dem Neuladen weiterhin den alten
Stand, und es sah aus, als sei nichts geschehen. Wurde das Bezahlfenster vom
Browser blockiert und der angebotene Ersatz-Link benutzt, blieb die Rückmeldung
ganz aus.

Die Seite fragt jetzt zusätzlich selbst nach: nach dem Öffnen der Bezahlseite
prüft sie alle drei Sekunden, ob sich Abo- beziehungsweise Kontostand geändert
haben, und zieht die Anzeige nach, sobald das der Fall ist — bis zu drei
Minuten lang, auch wenn das Bezahlfenster längst geschlossen ist. Trifft in
dieser Zeit nichts ein, sagt die Seite das ausdrücklich, statt den alten Stand
unkommentiert stehen zu lassen.

---

## v1.7.116 — 2026-07-31 — Einheitliche Benennung: Präfix und Anzeigetext

Für dieselbe Sache standen je nach Baustein drei verschiedene Wörter, und eines
davon bezeichnete sogar **zwei verschiedene Verhalten**:

| bisher | Baustein | Wirkung |
|---|---|---|
| Präfix | Feld | steht davor |
| Beschriftung | Telefon | steht davor |
| Anzeigetext | E-Mail, Website, Social | ersetzt den Wert |
| Beschriftung | Buchungslink | ersetzt den Wert |

Es gibt jetzt genau zwei Begriffe, jeder mit einer Bedeutung:

* **Präfix** — steht vor dem Wert, der Wert bleibt sichtbar („Tel: +49 30 …")
* **Anzeigetext** — ersetzt den Wert („Schreib mir" statt der Adresse)

**Beide sind bei allen Link-Bausteinen verfügbar.** Der Website-Link konnte
bisher keinen Vorsatz tragen; „Web: beispiel.de" war damit nicht baubar. Das
Wort „Beschriftung" entfällt.

Im Textteil bleibt die Adresse immer erhalten: dort gibt es keinen Verweis, in
dem sie stecken könnte. Ein Anzeigetext erscheint deshalb als Vorsatz —
„Schreib mir: name@beispiel.de".

### Textteil folgte den Einstellungen nicht

Beim E-Mail- und Website-Link wertete der Textteil die in v1.7.111 ergänzte
Feldwahl nicht aus und setzte weiterhin fest die Standardfelder ein; der
Website-Link überging dort zusätzlich jede Beschriftung. Beides ist behoben.
Ebenso beim Social-Baustein, der Farbe, Schriftschnitt und Vorsatz überging.

**Zu tun:** nichts. Bestehende Vorlagen behalten ihre Beschriftungen — beim
Telefon wird der bisherige Wert als Präfix weitergeführt und beim nächsten
Öffnen im Baukasten auf die neue Form umgeschrieben.

---

## v1.7.115 — 2026-07-31 — Update-Prüfung meldete Veröffentlichungen verzögert

Die Prüfung auf Updates las die Versionsangabe im Entwicklungskanal über den
Rohdatei-Dienst von GitHub. Der liefert über ein Auslieferungsnetz aus und hält
Antworten fünf Minuten vor. Unmittelbar nach einer Veröffentlichung meldete die
Prüfung deshalb weiterhin die **vorige** Fassung — „Bereits aktuell" war dann
schlicht falsch, ohne Hinweis, woran es liegt.

Die Angaben werden jetzt über die Programmierschnittstelle von GitHub geholt.
Sie antwortet nachweislich mit dem aktuellen Stand, hält nur eine Minute vor
und wird für den Kanal „Releases" ohnehin schon genutzt. Dasselbe gilt für den
Changelog, der für die Anzeige der Neuerungen geladen wird.

Der Kanal „Releases (stabil)" war nicht betroffen.

### Berichtigung zu v1.7.114

Der dort beschriebene Weg — ein wechselnder Parameter an der Abfrage — **wirkt
nicht**: das Auslieferungsnetz nimmt ihn nicht in seinen Schlüssel auf. Am
selben Fall geprüft und ebenfalls wirkungslos sind die Kopfzeilen
`Cache-Control: no-cache` und `Pragma: no-cache`. Wer 1.7.114 einsetzt, hat die
Verzögerung weiterhin; mit dieser Fassung ist sie behoben.

---

## v1.7.113 — 2026-07-31 — Vorschau zeigt die Signatur wieder unverfälscht

Im Dunkelmodus gab die Vorschau die Farben einer Vorlage falsch wieder. Die
Umschaltregeln der Oberfläche griffen in den Vorschau-Inhalt hinein und
schrieben dessen Textfarben um: aus der dunklen Grundfarbe `#1f2937` wurde
`#cbd5e1`, aus dem gedämpften `#6b7280` wurde `#94a3b8`. Der Grundtext erschien
dadurch **heller als der gedämpfte** — also genau umgekehrt zur Einstellung.
Der Fehler schien in der Vorlage zu liegen, obwohl diese in Ordnung war.

Die Vorschau zeigt E-Mail-HTML, das beim Empfänger auf weißem Grund und ohne
das Stylesheet der Oberfläche erscheint. Sie läuft deshalb jetzt in einem
eigenen Dokument und erbt nichts mehr von der Seite: gezeigt wird, was
ankommt — in heller wie dunkler Darstellung gleich, auf weißem Grund. Das
betrifft die Live-Vorschau im Baukasten ebenso wie die Vorschau-Seite, deren
Hintergründe sich zuvor unterschieden.

Nebeneffekt für die Sicherheit: Ein Freitext-Block enthält rohes HTML. Beim
bisherigen Einsetzen in die Seite konnte darin enthaltener Code — etwa über
ein fehlerhaftes Bild — in der Oberfläche ausgeführt werden. Im eigenen
Dokument ist die Skriptausführung abgeschaltet.

**Zu tun:** nichts. Vorlagen bleiben unverändert; nur ihre Darstellung in der
Vorschau war betroffen, nicht die versendete Signatur.

---

## v1.7.112 — 2026-07-31 — Größenangaben ohne Einheit blieben wirkungslos

Wurde bei einem Baustein als Größe eine nackte Zahl eingetragen — etwa `20` —,
stand sie zwar im erzeugten Quelltext, änderte aber nichts. `font-size:20` ist
als CSS ungültig und wird stillschweigend verworfen; der Text blieb auf der
Grundgröße. Das Eingabefeld nahm den Wert an, die Vorschau blieb unbeeindruckt,
und im Quelltext sah alles richtig aus — die Ursache war von außen praktisch
nicht zu erkennen.

Größenangaben laufen jetzt durch eine Prüfung: eine nackte Zahl erhält die
Einheit `pt` (bei Breiten `px`), Angaben mit Einheit bleiben unverändert
(`pt`, `px`, `em`, `rem`, `%`), und was gar keine Länge ist, entfällt ganz,
statt als unwirksames CSS stehenzubleiben.

Dieselbe Falle steckte in der **Spaltenbreite** des Zweispalters und in der
**globalen Schriftgröße**; beide sind mit erfasst. Die Schriftart wird
zusätzlich so eingesetzt, dass sie das `style`-Attribut nicht verlassen kann —
ein Anführungszeichen hätte es vorzeitig beendet.

**Zu tun:** nichts. Bestehende Vorlagen mit korrekt angegebener Einheit bleiben
unverändert. Wer bisher eine Zahl ohne Einheit eingetragen hatte, sieht die
Größe ab jetzt wirken — das kann eine Vorlage sichtbar verändern, in der die
Angabe bislang folgenlos war.

---

## v1.7.111 — 2026-07-31 — Anschrift als Baustein, Adressfelder, Link-Bausteine formatierbar

### Anschrift

Straße, PLZ, Ort, Bundesland und Land sind jetzt **gewöhnliche Felder** und in
jeder Feldauswahl verfügbar. Bisher waren sie nur über den Umweg einer eigenen
Variablen erreichbar, obwohl das Verzeichnis sie längst mitliefert.

Dazu kommt der Baustein **Anschrift**, der sie zusammensetzt — wahlweise
zweizeilig (Straße, darunter „PLZ Ort") oder einzeilig mit Komma, auf Wunsch
mit Land. Er setzt zur Laufzeit zusammen, nicht beim Erzeugen der Vorlage:
fehlt eine Angabe, bleibt kein Komma und keine Lücke stehen, und ist gar
nichts hinterlegt, entfällt der Block ganz. Text- und HTML-Fassung stammen aus
derselben Quelle und können nicht auseinanderlaufen.

### Link-Bausteine

Drei Ungleichheiten gegenüber dem Feld-Baustein sind beseitigt:

* **Formatierung.** Fett, kursiv, Farbe und Größe gab es nur beim Feld. Telefon,
  E-Mail-, Website- und Buchungslink konnten deshalb nicht an das übrige
  Schriftbild angepasst werden. Eine gesetzte Farbe schlägt dabei die globale
  Link-Farbe.
* **Anzeigetext beim Website-Link.** Er zeigte als einziger zwingend die nackte
  Adresse. Jetzt wie beim E-Mail- und Buchungslink: leer bedeutet weiterhin
  Adresse anzeigen.
* **Feldwahl bei E-Mail- und Website-Link.** Beide waren fest verdrahtet; das
  Feld ist nun wählbar, wie beim Telefon längst üblich.

Bei Telefon und Mobil bedeutet eine **geleerte** Beschriftung jetzt auch keine
Beschriftung — vorher erschien wieder „Tel:", das Weglassen war also nicht
möglich. Vorlagen ohne diese Angabe behalten unverändert die Vorgabe.

Zur Einordnung, weil die Bausteine sich zu überschneiden scheinen: der
Feld-Baustein gibt einen Wert als **Text** aus, die Link-Bausteine machen ihn
**anklickbar** (`tel:`, `mailto:`, Adresse). Auf dem Telefon wählt ein Tippen
auf die Nummer.

---

## v1.7.110 — 2026-07-30 — Neuer Baustein „Kasten": eingerahmte Signaturen

Der Baukasten kennt einen neuen Block **Kasten**. Er nimmt beliebig viele
Blöcke auf — auch einen Zweispalter — und rahmt sie ein. Damit lässt sich die
gesamte Signatur oder ein Teil davon in einen Rahmen setzen.

Einstellbar sind Strichbreite und Rahmenfarbe, ein Innenabstand, wahlweise eine
Füllfarbe, sowie eckige oder runde Ecken.

**Runde Ecken in Outlook am Rechner.** Outlook zeichnet dort mit der
Word-Maschine und kennt `border-radius` nicht. Für runde Ecken wird deshalb
zusätzlich eine VML-Form ausgegeben, die dieselbe Form zeichnet. Zwei Dinge
ergeben sich daraus:

* Die VML-Form kann nicht mitwachsen und **braucht eine feste Breite**. Ohne
  Breitenangabe entfällt sie, und Outlook stellt den Kasten eckig dar — das ist
  der ehrlichere Ausgang gegenüber einer geratenen Breite.
* Die Rundung ist dort angenähert. VML rechnet den Radius gegen die kürzere
  Seite, also die Höhe, die erst beim Anzeigen entsteht.

Der Inhalt steht dabei nur einmal im Quelltext. Beide Darstellungsvarianten
vollständig auszugeben ist der verbreitete Weg, würde aber eingebettete Logos
(Base64) verdoppeln.

**Farbangaben werden jetzt durchgängig geprüft.** Rahmen-, Füll-, Text- und
Trennlinienfarben landen unverändert im erzeugten Vorlagen-Quelltext. Was keine
Farbe ist, fällt auf den Vorgabewert zurück, statt dort zu stehen.

---

## v1.7.109 — 2026-07-30 — Prüfung auf ungebundene Bezeichner; drei damit gefundene Fehler

Fehler wie der in v1.7.108 behobene sind syntaktisch einwandfrei und fallen
erst im Browser auf — meist als Meldung, die auf das Falsche zeigt, weil der
`ReferenceError` in einem `catch`-Zweig landet. Die neue Prüfung
`tools/jsscopecheck.js` löst Bezeichner mit echter Geltungsbereichs-Analyse
auf und meldet, was zur Laufzeit ins Leere greift. Sie läuft in der CI und
ersetzt die bisherige Prüfung auf undefinierte Funktionsaufrufe, die nur
Aufrufe kannte und Definitionen dateiweit statt je Geltungsbereich sammelte —
beides Gründe, warum sie den Fall aus v1.7.108 nicht sehen konnte.

Der erste Lauf fand drei Fehler:

* **Der Lizenz-Hinweis zu DNS-validierten Anbietern brach ab.** Die Liste der
  betroffenen Anbieter wurde über einen Escaper aufbereitet, den es seit der
  Zusammenführung der Escaper nicht mehr gibt. Er stand als Funktionsreferenz
  da, nicht als Aufruf, und blieb deshalb unentdeckt.
* **Der Kauf-Vorgang der Lizenzkarte war seit dem Umbau auf das Abonnement
  nicht mehr aufrufbar** und griff auf zwei Zustandsgrößen zu, deren
  Deklarationen dabei entfallen waren. Der Knopf löst längst den
  Abonnement-Weg aus; die verwaiste Funktion ist entfernt.

Für die Prüfung kommt `acorn` als einzige, exakt gepinnte Abhängigkeit hinzu
(nur in der CI und bei der lokalen Prüfung, nicht im Container).

---

## v1.7.108 — 2026-07-30 — Update blieb bei „Container wird neu gestartet…" stehen

Nach einem erfolgreichen Update blieb die Anzeige dauerhaft bei „Update läuft…
Container wird neu gestartet…" stehen. **Das Update selbst war jeweils
vollständig durchgelaufen** — Repository geholt, Container gebaut und
gestartet; nur die Statusanzeige kam nicht mehr davon los. Ein Neuladen der
Seite zeigte die neue Fassung.

Ursache: Die Erfolgsanzeige griff auf die Fassung der laufenden Seite zu, um
„vorher → nachher" zu bilden. Dieser Wert war jedoch nur innerhalb einer
anderen Funktion deklariert, also an dieser Stelle nicht vorhanden — die
Anzeige brach mit einem `ReferenceError` ab. Er stammte aus der Korrektur der
Versionsmeldung in v1.7.56, die zuvor „1.7.54 → 1.7.54" anzeigte. Der Wert
steht jetzt einmal auf Blockebene und wird an beiden Stellen verwendet.

Dass daraus ein dauerhaftes Hängen wurde statt einer Fehlermeldung, lag an der
Abfrageschleife: Abruf und Anzeige teilten sich eine Fehlerbehandlung, und die
deutet jeden Fehler als „Container nicht erreichbar". Der Takt war zu diesem
Zeitpunkt bereits gestoppt, sodass auch die Zeitüberschreitung nach zehn
Minuten nicht mehr griff. Beides ist getrennt: ein fehlgeschlagener Abruf
bedeutet weiterhin „Container wird neu gestartet…" und wird erneut versucht,
ein Fehler beim Anzeigen nennt sich jetzt als solcher und lässt den Abschluss
des Updates erkennbar.

---

## v1.7.107 — 2026-07-30 — Zweispalter bedienbar, eigene Variablen im Baukasten, Vorlagen in der Sandbox

### Sicherheit: Signaturvorlagen laufen jetzt in einer Sandbox

Eine Signaturvorlage ist Jinja2-Quelltext. Der Baukasten setzt darin Werte aus
den Vorlagen-Metadaten als Text ein, und beim Versand wird das Ergebnis
gerendert — ein eingesetzter Wert wird also **ausgewertet**. Beim Telefon-Block
lief der Feldname dabei ohne Prüfung durch; andere Angaben (Freitext, Schrift-
größe, Farbe, Bild-URL) gelangen bauartbedingt roh in den Quelltext. Damit
konnte ein Vorlagen-Ausdruck bis an Python-Interna reichen. Vorlagen darf auch
die Editor-Rolle speichern, nicht nur die Administration.

Zwei Ebenen schließen das:

* Feldnamen werden zentral geprüft (`_resolve_var`) — nur bekannte Entra-Felder
  und `custom.NAME`. Alle vier Einsetzungsstellen (HTML und Text, Feld- und
  Telefon-Block) gehen hindurch, statt jede für sich zu prüfen.
* Gerendert wird in einer Jinja2-Sandbox. Sie unterbindet den Zugriff auf
  Objekt-Interna, lässt Variablen, Filter und Bedingungen unverändert. Alle
  mitgelieferten Vorlagen erzeugen zeichengleich dieselbe Ausgabe wie zuvor.

**Zu tun:** aktualisieren. Vorhandene Vorlagen bleiben gültig und müssen nicht
angepasst werden, Schlüssel sind nicht neu auszustellen.

### Baukasten: Zweispalter war praktisch nicht bedienbar

Die beiden Spalten standen im Bearbeitungsbereich nebeneinander. Der ist neben
der Live-Vorschau rund 400 px breit, und eine Grid-Spalte wird nie schmaler als
ihr Inhalt: ein einziger Unterblock mit langem Text — etwa eine Logo-URL —
drückte die andere Spalte auf einen Streifen von wenigen Pixeln zusammen. Die
Blöcke darin waren vorhanden, aber nicht zu erkennen. Die Spalten stehen jetzt
untereinander, jede über die volle Breite; das trägt zugleich schmale
Bildschirme.

**„+ Block hinzufügen" der zweiten Spalte blieb wirkungslos.** Die Auswahlliste
war absolut positioniert und öffnete am unteren Kartenrand — die Karte
beschneidet ihren Inhalt (`overflow:hidden`), die Liste wurde also unsichtbar
aufgeklappt. Sie liegt jetzt im Textfluss, wodurch die Karte stattdessen wächst.

**Feld- und Farbauswahl wurden verworfen.** Beide Auswahlfelder trugen keine
Blockkennung; die Änderungsroutine sucht den Block über genau diese Kennung und
brach ohne sie ab. Ein umgestelltes Entra-Feld — etwa auf `companyName` — sah
im Formular richtig aus, wurde aber nie gespeichert. Textfelder waren nicht
betroffen, was den Eindruck erzeugte, es fehlten Variablen.

### Eigene Variablen im Baukasten

Unter „Einstellungen → Signatur" angelegte Variablen waren bisher nur über den
Freitext-Block oder den Quelltext-Tab verwendbar, obwohl der Baukasten sie als
verfügbar auflistete. Feld-Blöcke bieten sie jetzt in einer eigenen Gruppe
„Eigene Variablen" an (Schreibweise `custom.NAME`, wie bei den
Postfach-Überschreibungen). Wird eine Variable später entfernt, bleibt sie in
der Vorlage sichtbar stehen, statt still auf ein anderes Feld zu springen.

### Willkommenshinweis

Der Hinweis auf dem Dashboard nannte weiterhin eine Mindestabnahme von zehn
Lizenzen. Die ist entfallen; ab dem 101. Postfach wird einzeln erworben.

---

## v1.7.106 — 2026-07-29 — Baukasten: Block-Hinzufügen in Zweispalter repariert

Wurde in einem Zweispalter-Block auf „+ Block hinzufügen" geklickt, renderte
`addColBlock` die gesamte Block-Liste neu (`renderBlockList()`). Das klappte die
offene Karte wieder ein, wodurch der neu hinzugefügte Unter-Block nicht sichtbar
war und der Picker verschwand — die Aktion schien wirkungslos.

Ursache: `moveColBlock` verwendete schon das richtige Muster (`renderColBlocks`),
`addColBlock` und `deleteColBlock` dagegen noch nicht. Alle drei aktualisieren
jetzt nur die beiden Spalten-Container der betroffenen Karte, ohne die äußere
Liste anzufassen.

---

## v1.7.105 — 2026-07-29 — Baukasten: Layout auf kleinen Bildschirmen

Der Baukasten-Editor lief auf schmalen Bildschirmen (unter ~720 px) horizontal über, weil der linke Panel mit `flex:0 0 420px` auf einer festen Breite bestand und sich nicht zusammenschieben konnte.

Drei Korrekturen: (1) Der äußere Flex-Container erhält `flex-wrap:wrap`, damit die beiden Panels bei Platzmangel untereinander erscheinen. (2) Der linke Panel wechselt von `flex:0 0 420px` zu `flex:1 1 360px;max-width:420px` — er bleibt bis 420 px breit, schrumpft aber bei Bedarf bis auf 360 px, bevor er umgebrochen wird. (3) Das Farb-/Schrift-Grid in den Globalen Einstellungen wechselt von `1fr 1fr` zu `repeat(auto-fit,minmax(160px,1fr))`, damit es auf schmaler Basis ebenfalls einspaltig wird. Auf dem Telefon erscheint die Live-Vorschau jetzt unterhalb der Block-Liste, ohne dass etwas abgeschnitten wird.

## v1.7.104 — 2026-07-29 — Baukasten: drei Bugfixes aus Code-Review

**Plaintext-Signatur bei E-Mail-Link mit Anzeigetext:** War die Eigenschaft „Anzeigetext" im E-Mail-Link-Block gesetzt, enthielt die Plaintext-Signatur nur den Anzeigetext ohne die eigentliche E-Mail-Adresse. Ursache war falsche Operator-Präzedenz in `render_txt()` — Klammerfehler, der Python die Verkettung anders auswerten ließ als beabsichtigt. Betraf nur Plaintext; HTML war korrekt.

**Zusammenfassung in Spalten-Sub-Blöcken blieb nach Änderung veraltet:** Wenn ein Block innerhalb einer Zwei-Spalten-Spalte konfiguriert wurde (z.B. Beschriftung geändert), aktualisierte sich die Summary-Zeile im Block-Header nicht. Die Änderung selbst wurde korrekt gespeichert — nur die Anzeige hinterher. Behoben durch erweiterten Selektor in `blockPropChange()`.

**Logo-Upload klappte alle Karten zu:** Nach dem Einlesen einer Bilddatei wurde die gesamte Block-Liste neu gerendert, womit alle geöffneten Karten kollabiert. Jetzt wird nur die betroffene Karte neu gerendert (`_refreshCardBody()`), alle anderen bleiben im aktuellen Zustand.

## v1.7.103 — 2026-07-29 — Baukasten: Spalten-Picker, Sub-Block-Editor, Logo-Upload

Drei Verbesserungen am Baukasten-Editor aus v1.7.102:

**Spalten-Picker im Zwei-Spalten-Layout:** Blöcke in linker und rechter Spalte können jetzt über ein Dropdown-Menü hinzugefügt werden — identische Auswahl wie der Haupt-Picker, aber eingebettet in die Spalte. Der frühere `prompt()`-Dialog ist entfernt.

**Sub-Blöcke konfigurierbar:** Jeder Block in einer Spalte hat jetzt eine aufklappbare Detailansicht mit dem vollständigen Eigenschaftsformular — identisch zur Ansicht bei Top-Level-Blöcken. Zusätzlich stehen ↑/↓-Schaltflächen zum Umsortieren der Reihenfolge innerhalb der Spalte bereit.

**Logo-Einbettung (Base64 Data-URI):** Im Logo-Block gibt es jetzt eine „Datei einbetten"-Schaltfläche. Die gewählte Bilddatei (max. 512 KB) wird im Browser per FileReader als Base64-Data-URI gelesen und direkt in der Vorlage gespeichert — kein externer Server, keine öffentliche URL nötig, überlebt Weiterleitungen. Das Verfahren ist identisch zur bestehenden Standard-Signatur (`signature.html`); es ist kein CID. Wer stattdessen eine öffentliche URL bevorzugt, kann das URL-Feld wie bisher nutzen. Ein Vorschau-Thumbnail erscheint nach dem Einlesen; „Einbettung entfernen" macht den URL-Modus wieder zugänglich.

## v1.7.102 — 2026-07-29 — Baukasten-Editor für Signaturvorlagen

Vorlagen lassen sich jetzt visuell zusammensetzen, ohne HTML schreiben zu müssen. Der Bereich „Vorlagen" (Signaturen → Vorlagen) zeigt zwei Tabs:

**Baukasten** — Blöcke nach Bedarf hinzufügen, anordnen und konfigurieren. Verfügbare Block-Typen: Grußformel, Name, beliebiges Entra-Feld, Telefon- und Mobil-Link, E-Mail-Link, Website-Link, Logo (Bild-URL), Buchungslink, Social-Media-Link, Trennlinie, Abstand, Zwei-Spalten-Layout und Freitext (rohes HTML für Hinweise und rechtliche Texte). Die globalen Einstellungen oben steuern Schriftart, -größe und die drei Grundfarben (Text, gedämpft, Links). Eine Live-Vorschau mit echten Benutzerdaten steht direkt daneben.

Die erstellten Vorlagen werden als Jinja2-kompatibles HTML gespeichert und werden in E-Mails genauso gerendert wie handgeschriebene Vorlagen. Eine Sidecar-Datei (`*.meta.json`) hält den Block-Stand vor, damit die Vorlage auch nach dem Speichern im Baukasten weiter bearbeitbar ist.

**Quelltext (Erweitert)** — der bisherige freie HTML-Editor bleibt vollständig erhalten. Wer eine Vorlage dort direkt bearbeitet und speichert, sieht beim nächsten Öffnen einen Hinweis, dass die Baukastenversion überschrieben wurde.

Vier fertige Beispiel-Vorlagen sind enthalten: **Kompakt** (Name, Titel, Kontakt ohne Logo), **Mit\_Logo** (zweispaltig, Logo rechts), **Banner** (farbiger Info-Kasten für die Banner-Slot-Funktion) und **Disclaimer** (kleiner Grautext, für den Disclaimer-Slot).

Neue API-Endpunkte: `GET /api/templates/{name}/meta` und `POST /api/templates/{name}/meta`; DELETE löscht jetzt auch die Sidecar-Datei mit.

## v1.7.101 — 2026-07-29 — Disclaimer-Vorlage pro Postfach und gateway-weit

Postfächer können jetzt eine eigene Disclaimer-Vorlage erhalten — analog zu Standardsignatur, Antwort-Signatur und Banner. Der Disclaimer wird unmittelbar nach dem Banner angehängt, bevor der Mailinhalt injiziert wird.

**Wo konfigurieren:** Postfachverwaltung → Spalte „Disclaimer" (dropdown), gateway-weit über Vorlagenrichtlinien. Vorlagen-Richtlinien-Postfächer übernehmen den globalen Wert; pro Postfach ist eine individuelle Auswahl möglich, wenn die Richtlinie deaktiviert wird. Interne Gruppen und Custom-Policies unterstützen jetzt ebenfalls den Slot `disclaimer`.

**Was benötigt wird:** Eine Template-Datei in `app/webui/templates/signatures/` mit dem gewünschten Inhalt (z.B. kleiner Fließtext, durch eine Linie abgetrennt). Die Vorlage wird wie alle anderen gerendert — Felddaten des Absenders stehen zur Verfügung.

## v1.7.100 — 2026-07-29 — HTML-Signatur bei Antworten auf System-Benachrichtigungen fehlte

Wenn ein Absender auf eine automatisch generierte Benachrichtigung antwortete, die das Buchungs- oder ein anderes System **von seiner eigenen Adresse aus** verschickt hatte, erkannte die Gateway-Logik seine Adresse in der zitierten „Von:"-Zeile — und unterdrückte die HTML-Signatur als vermeintliche Wiederholung im Thread.

Der Fehler lag darin, die Absenderadresse per Textsuche in den „Von:"-Zeilen des Zitatbereichs nachzuschlagen. Dieser Ansatz kann nicht unterscheiden, ob der Absender die zitierte Mail selbst geschrieben hat oder ob sie ein Fremdsystem unter seiner Adresse versandt hat.

Die Erkennung verlässt sich nun ausschließlich auf die Gateway-eigenen Marker (`<!-- exo-sig-start -->`, `class="exo-gateway-sig"`, Sentinel-ID `exo-sig-s`). Diese stecken nur in Mails, die das Gateway selbst signiert hat. iOS Mail bewahrt die class-Attribute beim Zitieren; der Text-Fallback ist daher nicht nötig.

## v1.7.99 — 2026-07-29 — Rückmeldung zur Postfachzahl steht an der Eingabe

Nach dem Ändern der Postfachzahl erschien die Bestätigung („Auf 3 Lizenzen geändert…") in der Sammelmeldung oberhalb der Knopfleiste — also weit über dem Eingabefeld, aus dem die Änderung stammte, und beim Drücken von „Übernehmen" außerhalb des Blickfelds.

Sie steht jetzt unmittelbar unter dem Feld. Die übrigen Meldungen des Abschnitts (Kündigung, Zahlungsweise, Kundenportal) bleiben unverändert bei ihren Knöpfen — dort sitzen sie richtig.

## v1.7.98 — 2026-07-29 — Vorlagenprüfung erfasst auch die Jinja-Syntax

`tools/jscheck.py` prüfte bisher ausschließlich das JavaScript in den Vorlagen. Ein Fehler in der Vorlage selbst — etwa ein geschweiftes Klammerpaar in einem Kommentar, ein unbalanciertes Bedingungspaar oder ein unbekannter Filter — blieb dabei unsichtbar und brach die Seite erst beim Aufruf mit einem Serverfehler ab.

Jede Vorlage wird jetzt zusätzlich als Jinja-Quelltext eingelesen. Beide Anwendungen werden geprüft.

## v1.7.97 — 2026-07-29 — Maskierung vereinheitlicht, Prüfung greift jetzt zuverlässig

Vier Vorlagen brachten eine eigene Textmaskierung für HTML mit, statt die gemeinsame zu verwenden. Alle vier waren **schwächer**: keine von ihnen maskierte einfache Anführungszeichen. Sie sind entfernt; die Stellen nutzen jetzt die gemeinsame Funktion.

Die zugehörige Prüfung (`tools/driftcheck.py`) suchte solche Eigenbauten am **Namen** — sie musste mit „esc" beginnen. Eine Maskierung, die anders heißt, blieb unentdeckt; genau so sind die vier entstanden. Gesucht wird jetzt am Inhalt: was `&` durch `&amp;` und `<` durch `&lt;` ersetzt, ist eine HTML-Maskierung, gleich wie sie heißt.

Betrifft die Oberfläche nur insoweit, als Sonderzeichen in Namen und Adressen zuverlässiger dargestellt werden.

## v1.7.96 — 2026-07-29 — Fehler stehen am Feld, Erklärtexte sind gekürzt, Formulare eingeklappt

### Eingabefehler stehen jetzt am betroffenen Feld

Eine Rüge wie „Mindestbetrag 25 €" erschien in der Sammelmeldung am Ende des Abschnitts — das Eingabefeld stand weiter oben, oft ausserhalb des sichtbaren Bereichs. Man las eine Beanstandung und musste suchen, worauf sie sich bezog.

Solche Meldungen stehen jetzt unmittelbar unter dem Feld, dessen Eingabe beanstandet wurde; das Feld selbst wird zusätzlich hervorgehoben. Wo mehrere Pflichtfelder zugleich leer sind, wird **jedes einzeln** gekennzeichnet, statt sie in einem Satz aufzuzählen — bei ausgefüllter Firma und fehlendem Ansprechpartner suchte man zuvor in der falschen Zeile.

Betrifft alle Eingabeprüfungen der Anbindungsseite: Aufladebetrag, Betrag der Zahlungsautomatik, Domänen, API-Schlüssel, Lizenzschlüssel und die Abrechnungsdaten.

### Erklärtexte auf zwei Zeilen

Die Seite trug Hinweistexte von bis zu 480 Zeichen, die das Bedienbare nach unten drängten. Sie erscheinen jetzt auf zwei Zeilen gekürzt, mit einem Schalter „mehr" für den vollständigen Text. Kurze Texte bleiben unverändert.

### Formulare eingeklappt

Die Felder für „Rechnungsstellung (statt Prepaid)" und für die Abrechnungsdaten sind zugeklappt. Beides ist die Ausnahme und nicht der Regelfall; zehn dauerhaft sichtbare Eingabefelder schoben alles Übrige nach unten. Ein Klick auf die Zeile öffnet sie. Beanstandet eine Prüfung ein Feld in einem zugeklappten Bereich, öffnet er sich von selbst — sonst bräche der Vorgang scheinbar grundlos ab.

## v1.7.95 — 2026-07-29 — Änderungshistorie auch in der Lizenzbedingungen-Ergänzung

Die Ergänzung führt jetzt ebenfalls am Anfang auf, was sich gegenüber den früheren Fassungen geändert hat. Sie stand ohnehin zur erneuten Bestätigung an; die Angabe kostet damit keine zusätzliche Zustimmung.

Der Inhalt der Fassung 2.1 ist unverändert — es kommt nur die Übersicht hinzu. Wesentlich waren dort: die Beendigung wirkt sofort statt zum Laufzeitende, der nicht genutzte Anteil wird taggenau zurückgezahlt, und diese Rückzahlung gilt nun für beide Zahlungsweisen. Zuvor entfiel bei monatlicher Zahlung die Erstattung für den laufenden Monat. Die Mindestabnahme ist entfallen.

Ohne Historie bleiben vorerst die Dokumente, die seit ihrer Erstfassung unverändert sind — dort gäbe es nichts aufzuzählen, und eine Textänderung ohne Anlass würde nur eine überflüssige Zustimmung auslösen.

## v1.7.94 — 2026-07-29 — Nutzungsbedingungen 2.3: Abrechnung nach Leistungsart; Änderungshistorie in den Dokumenten

### Ziffer 10.3 traf nicht mehr zu

Dort stand, die Abrechnung erfolge „grundsätzlich im Prepaid-Verfahren". Das galt, solange auch Lizenzen aus dem Guthaben bezahlt wurden. Seit der Umstellung der Lizenz auf ein Abonnement (Fassung 2.2) trifft es nur noch auf Zertifikate zu — Lizenzen werden über das hinterlegte Zahlungsmittel eingezogen, ein Guthaben ist dafür nicht erforderlich.

Die Ziffer unterscheidet jetzt nach Leistungsart. Der Grundsatz, dass die Zahlung stets vor der Leistung erfolgt, gilt unverändert für beides — darauf beruht unter anderem, dass die automatische Aufladung keine gesonderte Freigabe braucht.

Preisliste und Oberfläche beschrieben die Trennung bereits zutreffend; die Nutzungsbedingungen waren die letzte Stelle, an der die alte Darstellung stand.

**Zu tun:** Die Änderung betrifft eine zustimmungspflichtige Fassung. Sie ist im Abschnitt „Rechtliche Dokumente" zu bestätigen; bis dahin sind Aufladen, Lizenzerwerb und Zertifikatsbestellung gesperrt (Ziffer 13.4). Der laufende Betrieb — Signatur, S/MIME, Verschlüsselung — ist davon nicht berührt.

### Änderungshistorie in den Dokumenten selbst

Jedes geänderte Rechtsdokument führt am Anfang auf, was sich gegenüber den früheren Fassungen geändert hat, neueste zuerst. Wer eine neue Fassung bestätigen soll, muss dafür nicht mehr das vollständige Dokument erneut lesen.

Vorhanden in den Nutzungsbedingungen und der Preisliste; die übrigen Dokumente erhalten ihre Historie, sobald sie das nächste Mal geändert werden.

## v1.7.93 — 2026-07-28 — Kurzmeldungen sind als Hinweis erkennbar

Abgelehnte Vorgänge meldeten sich als unformatierter Fließtext. Eine Ablehnung wie „Den aktuellen Fassungen der Rechtsdokumente wurde noch nicht zugestimmt" stand damit ohne jede Hervorhebung zwischen den übrigen Angaben — im Dunkelmodus besonders unauffällig, weil auch die sonst übliche Rotfärbung fehlte.

Ursache war keine Einzelheit: die Kennzeichnung für Kurzmeldungen war **überhaupt nicht hinterlegt**. Lediglich das Feld der automatischen Aufladung hatte eine eigene, nur für dieses eine Element geltende Regel; jedes weitere Meldungsfeld in Gateway und Hub war ungedeckt.

Kurzmeldungen erscheinen jetzt in beiden Anwendungen als abgesetzter Kasten — grün bei Erfolg, rot bei Ablehnung, mit Rahmen und Hintergrund, im hellen wie im dunklen Modus. Die Kennzeichnung hängt am Zustand der Meldung und nicht mehr am einzelnen Feld; neue Meldungsfelder sind damit von sich aus richtig dargestellt.

## v1.7.92 — 2026-07-28 — Auszahlung nennt das Zielkonto; Preisliste 1.2; Zertifikatsbestellung prüft den Rahmenvertrag

### Auszahlung: Bankverbindung für den nicht zuordenbaren Anteil

Ein Teil des Guthabens lässt sich mitunter keiner Zahlung mehr zuordnen — etwa eine Gutschrift des Anbieters oder eine Aufladung, deren Beleg beim Zahlungsdienst nicht mehr erstattungsfähig ist. Dieser Teil kann nicht zurückgebucht, sondern muss überwiesen werden. Ziffer 10.7 sieht dafür ein „vom Kunden benanntes Konto" vor; einen Weg, es anzugeben, gab es nicht. Der Betrag blieb dann ohne Empfänger liegen.

Die Auszahlung zeigt jetzt **vorab die Aufteilung** und fragt eine Bankverbindung **nur dann** ab, wenn tatsächlich ein solcher Anteil bleibt. Fällt keiner an, wird auch nicht danach gefragt — eine Bankverbindung zu erheben, die nie gebraucht wird, wäre unnötig.

Die IBAN wird auf Prüfziffer und Länge geprüft. Ein Zahlendreher fällt damit sofort auf und nicht erst, wenn die Überweisung nicht ankommt. Die Bestätigungsmail weist das angegebene Konto aus, solange sich noch etwas korrigieren lässt.

### Zertifikatsbestellung prüft den Rahmenvertrag

Ziffer 13.4 nennt drei Vorgänge, die bei ausstehender Zustimmung gesperrt sind: Zertifikate bestellen, Guthaben aufladen, Lizenzen erwerben oder verlängern. Die letzten beiden prüften das seit v1.7.90, die Zertifikatsbestellung nicht — sie sah nur auf die Bedingungen für den Zertifikatsbezug, nicht auf die Hub-Nutzungsbedingungen. Eine geänderte Fassung des Rahmenvertrags ließ Bestellungen also unverändert durch. Jetzt werden beide geprüft.

### Preisliste 1.2

Zur Zahlungsweise stand dort, sie lasse sich „zum Ende des jeweiligen Abrechnungszeitraums" ändern. Tatsächlich wirkt der Wechsel **sofort**, und der nicht genutzte Anteil wird taggenau angerechnet — so, wie es auch bei Kündigung und Mengenänderung geschieht. Der Text folgt jetzt dem tatsächlichen Verhalten.

Die Preisliste ist ein reines Informationsdokument; eine Zustimmung ist dafür nicht erforderlich und wird auch nicht verlangt.

## v1.7.91 — 2026-07-28 — Guthaben auszahlen ohne Kündigung; Zertifikatsbezug verlangt die geltende Fassung

### „Guthaben auszahlen" gibt es jetzt wirklich

Ziffer 10.7 der Nutzungsbedingungen sagt zu: nicht verbrauchtes Guthaben wird **auf Verlangen jederzeit vollständig erstattet**, ohne Kündigung, ohne Begründung, ohne Frist. Einen Weg dorthin gab es nicht. Erstattet wurde nur, wer das Konto trennte oder den Zertifikatsbezug abbestellte — beides setzt voraus, etwas aufzugeben, und widerspricht damit dem „ohne Kündigung".

Im Abschnitt „Konto & Guthaben" steht bei vorhandenem Guthaben nun **Guthaben auszahlen**. Der Zertifikatsbezug bleibt dabei bestehen; für weitere Bestellungen wird einfach neu aufgeladen.

Die Auszahlung geht auf das Zahlungsmittel zurück, mit dem aufgeladen wurde. Ein Anteil, der sich keiner Zahlung zuordnen lässt — etwa eine Gutschrift des Anbieters —, wird zur Überweisung vorgemerkt und gesondert veranlasst; beide Teilbeträge werden getrennt ausgewiesen.

Die Auszahlung ist bewusst **an keine Zustimmung gebunden**. An das eigene Geld zu kommen darf nicht davon abhängen, dass man geänderten Bedingungen zustimmt — sonst wäre die Zustimmung erzwungen und damit keine. Dieselbe Überlegung gilt seit v1.7.90 für das Abschalten der Zahlungsautomatik und seit v1.7.88 für die Kündigung.

### Zertifikatsbezug prüft die Fassung, nicht nur das Datum

Die Zustimmung zu den Nutzungsbedingungen für den Zertifikatsbezug wurde bisher nur auf ihr Vorhandensein geprüft. Wer einmal zugestimmt hatte, bestellte nach einer Textänderung unverändert weiter und bekam die neue Fassung nie zu sehen — also die Zustimmungsfiktion, die Ziffer 13.3 ausschließt.

Geprüft wird jetzt die **geltende** Fassung. Liegt eine neuere vor, wird die Bestellung mit dem Hinweis abgelehnt, erneut zuzustimmen; danach ist der Bezug sofort wieder frei.

**Zu tun ist nichts.** Wer der aktuellen Fassung zugestimmt hat, merkt keinen Unterschied.

---

## v1.7.90 — 2026-07-28 — Zustimmungspflicht auf allen Zahlwegen; Bezahlseite aktualisiert selbsttätig

### Guthaben ließ sich ohne gültige Zustimmung aufladen

Drei Vorgänge kamen ohne Prüfung der Rechtsdokumente aus: **Guthaben aufladen**, **Zahlungsautomatik einrichten** und **Aufladebetrag der Automatik ändern**. Geprüft wurde dort ausschließlich, ob das Konto freigegeben ist.

Das Zustimmungs-Gate aus v1.7.88 lag nur auf den Lizenzwegen — Kauf, Mengenänderung, Wechsel der Zahlungsweise. Die Zahlwege daneben waren nie erfasst. Praktisch wirkte sich das aus, sobald eine Fassung wechselte: ein Beleg über die Vorgängerfassung ließ eine Zahlung weiterhin zu, obwohl Ziffer 13.3 dafür eine erneute Zustimmung verlangt.

**Jetzt gilt:** Wer Guthaben auflädt oder die Zahlungsautomatik einrichtet, muss den **Hub-Nutzungsbedingungen in der geltenden Fassung** zugestimmt haben. Der Rahmenvertrag genügt — Guthaben ist zweckneutral und trägt Lizenzen wie Zertifikate. Die Lizenzbedingungen-Ergänzung greift unverändert erst beim Lizenzkauf, die Zahlungsbedingungen erst beim Rechnungskauf; wer nur eine der beiden Leistungen bezieht, nimmt die Bedingungen der anderen nicht an.

**Das Abschalten der Automatik bleibt bewusst ohne Prüfung.** Wer geänderten Bedingungen nicht zustimmt, muss die Abbuchung dennoch stoppen können — eine Bremse an die Zustimmung zu binden, die man gerade ablehnt, wäre eine Falle. Dieselbe Überlegung gilt seit v1.7.88 für Kündigung und Kundenportal. Auch das Lesen des Kontostands bleibt frei: Wer seinen Saldo nicht mehr sieht, kann nicht beurteilen, ob er zustimmen will.

Die Prüfung greift auf **beiden Seiten**. Das Gateway lehnt früh und mit einer Meldung ab, die auf den Abschnitt „Rechtliche Dokumente" verweist; die Betreiber-Seite prüft unabhängig davon erneut und lässt sich dabei die im Gateway geltenden Fassungen mitteilen — ohne diese Angabe könnte sie einen Beleg über eine überholte Fassung nicht als solchen erkennen.

**Zu tun ist nichts.** Steht eine Zustimmung aus, erscheint sie beim nächsten Aufladeversuch als Hinweis. Bereits erteilte Zustimmungen zur geltenden Fassung bleiben wirksam, bereits aufgeladenes Guthaben unberührt.

### Bezahlseite aktualisiert die Anbindungsseite selbst

Nach einer Zahlung stand dort der Hinweis, die Seite sei neu zu laden. Das übernimmt jetzt die Bezahlseite: Sie meldet den Abschluss an das Fenster, aus dem sie geöffnet wurde, und schließt sich. Bleibt das Fenster stehen — etwa weil der Browser es blockiert hat — bleibt der bisherige Weg über den angebotenen Link bestehen.

---

## v1.7.88 — 2026-07-28 — Lizenz als Abonnement: taggenaue Abrechnung, Rückzahlung aufs Zahlungsmittel

Die Lizenzabrechnung lag bisher zweifach vor: einmal beim Zahlungsdienst und einmal als eigene Rechnung im Hub, mit Tranchen, genutzten Monaten, Erstattungsanteilen und einem nächtlichen Verlängerungslauf. Zwei Bücher über dieselbe Sache liefen auseinander — auf der Anbindungsseite standen zeitweise **zwei verschiedene Guthabenstände nebeneinander**, weil die Seite den Betrag an zwei Stellen getrennt abrief und nach einer Buchung nur eine davon aktualisierte.

Die Lizenz ist jetzt ein Abonnement beim Zahlungsdienst. Der Hub führt keine eigene Abrechnung mehr, sondern spiegelt nur noch, was dort steht.

### Was sich für den Betrieb ändert

**Bezahlt wird direkt, nicht mehr aus dem Guthaben.** Kreditkarte, SEPA-Lastschrift und die weiteren beim Zahlungsdienst angebotenen Zahlungsarten. Das **Guthaben trägt nur noch den Zertifikatsbezug** — wer ausschließlich Lizenzen bezieht, braucht keines mehr und muss dafür auch keine Zertifikatsbedingungen annehmen.

**Abgerechnet wird taggenau statt in Kalendermonaten.** Das betrifft alle drei Richtungen:

| Vorgang | vorher | jetzt |
|---|---|---|
| Beendigung, jährliche Zahlung | volle Kalendermonate, angebrochener Monat gilt als genutzt | taggenau |
| Beendigung, monatliche Zahlung | keine Erstattung für den laufenden Monat | taggenau |
| Verringerung der Postfachzahl | keine Erstattung, wirkte erst zum nächsten Zeitraum | taggenau, sofort |

**Rückzahlungen gehen auf das Zahlungsmittel**, nicht mehr auf ein internes Guthaben — bei Beendigung wie bei Verringerung, jeweils sofort.

**Die Beendigung wirkt sofort.** Bisher lief die Lizenz bis zum Ablaufdatum weiter und nur die Verlängerung entfiel. Beides zugleich geht nicht: Wer den Zeitraum erstattet bekommt, kann ihn nicht auch nutzen. Wer den bezahlten Zeitraum ausschöpfen will, beendet entsprechend später.

**Die Mindestabnahme von zehn Lizenzen entfällt.** Sie stammte aus dem Aufwand, für einzelne Lizenzen Rechnungen zu schreiben; den übernimmt jetzt der Zahlungsdienst. Ab dem 101. Postfach wird einzeln erworben.

**Rechnungen kommen fortlaufend nummeriert per E-Mail** und sind im Kundenportal des Zahlungsdienstes abrufbar. Dort lassen sich auch Zahlungsmittel, Anschrift und USt-IdNr. pflegen; eine Kündigung ist dort bewusst **nicht** vorgesehen, weil sie zum Zeitraumende und ohne Rückzahlung wirken würde — also anders als die Beendigung im Gateway.

**Umsatzsteuer** wird nach dem Sitz des Kunden berechnet, für Geschäftskunden im EU-Ausland mit gültiger USt-IdNr. im Reverse-Charge-Verfahren.

### Oberfläche

Die Lizenzkarte zeigt zuerst den Zustand als Tabelle — Postfächer, bezahlt bis, Betrag je Zeitraum, Zahlungsmittel — und darunter genau die Handlungen, die dazu passen. Bisher lagen Kaufen, Aufstocken, Umstellen und Kündigen in drei aufklappbaren Kästen mit je eigenem Erklärtext; man musste einen Abschnitt zum Aufstocken öffnen, um zu kündigen.

Nach Kauf oder Mengenänderung **holt das Gateway den neu signierten Lizenzschlüssel selbst**. Bisher war dafür ein Knopf zu drücken, der ausgerechnet im Kaufbereich lag und nach dem Kauf nicht mehr sichtbar war.

Schlägt eine Abbuchung fehl, weist die Karte den offenen Betrag aus. Die Lizenz bleibt bis zum Ablaufdatum gültig; der Zahlungsdienst wiederholt den Einzug und benachrichtigt selbst.

### Rechtstexte — erneute Zustimmung nötig

Nutzungsbedingungen **2.2**, Lizenzbedingungen-Ergänzung **2.1**, Preisliste **1.1**. Die Änderungen sind durchweg zugunsten des Kunden: taggenaue statt monatsweiser Abrechnung, Rückzahlung auch bei monatlicher Zahlung und bei Verringerung, keine Mindestabnahme.

**Zu tun:** Beim nächsten Aufruf der Anbindungsseite ist den neuen Fassungen zuzustimmen. Bis dahin bleibt der Lizenzbezug gesperrt; der laufende Betrieb und bereits erteilte Lizenzen sind nicht betroffen.

### Offline-Bezug unverändert

Für Umgebungen ohne Hub-Anbindung bleibt es beim Lizenzschlüssel per E-Mail, Abrechnung im Voraus für die volle Laufzeit, keine Erstattung.

## v1.7.87 — 2026-07-27 — Die Erstattungszeile erklärt ihren Betrag

„Erstattung heute — 95,20 € Gutschrift, für die noch nicht begonnenen vollen Monate" ließ zweierlei offen: dass es sich um eine **Wenn-dann-Angabe** handelt, und warum der Betrag dem vollen Einsatz entsprechen kann.

Die Bezeichnung heißt wieder **„Bei Beendigung heute"** — das Wort „Erstattung" allein liest sich, als werde gerade etwas erstattet. Sie war beim Kürzen für schmale Bildschirme verlorengegangen.

Und der Grund steht jetzt konkret daneben, mit dem **bezahlten Zeitraum**:

```
Bei Beendigung heute   95,20 € Gutschrift
                       Der bezahlte Zeitraum (27.08.2026 bis 27.09.2026) hat
                       noch nicht begonnen — er würde vollständig erstattet.
```

Ist der Zeitraum angebrochen, steht dort, wie viele seiner Monate bereits laufen. Der Fall „voller Betrag" entsteht, wenn der laufende Monat noch aus einem früheren Zeitraum bezahlt ist — ohne die Datumsangabe sieht das wie ein Rechenfehler aus.

## v1.7.86 — 2026-07-27 — Übersicht: Zeitraum steht bei den Kosten

„Zahlungsweise: monatlich" mit dem Zusatz „Abrechnungszeitraum: Monat" sagte zweimal dasselbe — andere Kombinationen gibt es nicht, monatlich bedeutet einen Monat und jährlich zwölf.

Bei jährlicher Zahlung steht dort jetzt, was sie von der monatlichen unterscheidet: *zwölf Monate im Voraus, mit 10 % Nachlass*. Bei monatlicher steht nichts.

Der Zeitraum ist dorthin gewandert, wo er etwas beiträgt: **„Kosten je Monat"** statt „Kosten" — 11,90 € allein sagt nicht, wofür.

## v1.7.85 — 2026-07-27 — Rückfragen benennen, worum es geht

„Solange die Laufzeit läuft, lässt sich das zurücknehmen" — welches *das*? Und daneben steht seit v1.7.83 ein zweites „zurücknehmen", das die Umstellung der Zahlungsweise meint. Zwei gleich klingende Rücknahmen, keine mit Bezug.

Die drei Rückfragen im Lizenzbereich nennen jetzt Objekt, **Datum und Betrag** statt „Ablaufdatum" und „der nicht genutzte Anteil":

```
Automatische Verlängerung beenden?

Die Lizenz bleibt bis zum 27.9.2026 gültig und läuft dann aus.
95,20 € werden dem Konto-Guthaben gutgeschrieben.

Bis zum 27.9.2026 kannst du die automatische Verlängerung
jederzeit wieder einschalten.
```

**„Lizenz entfernen" verschwieg das Wichtigste.** Entfernt wird nur der Schlüssel *in diesem Gateway* — der Kauf beim Hub bleibt bestehen, es wird nichts gekündigt und nichts erstattet. Wer das verwechselt, hält sich für gekündigt. Steht jetzt in der Rückfrage, samt Hinweis, dass sich der Schlüssel über „Vom Hub abrufen" zurückholen lässt.

## v1.7.84 — 2026-07-27 — Zugriffsprotokoll eingeschaltet

Bisher protokollierte das Gateway keine eingehenden Anfragen. Meldete jemand einen Fehler beim Klick, ließ sich nicht einmal feststellen, **ob die Anfrage überhaupt ankam** — sichtbar waren nur die ausgehenden Aufrufe zum Hub.

Das Protokoll ist jetzt an. Erreichbarkeitsabfragen, statische Dateien und der Benutzerabruf werden ausgefiltert; sie wiederholen sich im Sekundentakt und würden die echten Aufrufe zudecken. Genau deshalb war es ursprünglich abgeschaltet.

## v1.7.83 — 2026-07-27 — Verlängerung: jede Handlung nennt ihr Objekt und ihre Folge

Drei Knöpfe standen nebeneinander, deren Beschriftung offenließ, worauf sie sich bezieht — „Verlängerung beenden": welche? „Umstellung zurücknehmen": welche Umstellung?

Schlimmer: **einer bot an, was bereits vorgemerkt war.** Wer auf jährliche Zahlung umgestellt hatte, bekam „Auf jährliche Zahlung umstellen" erneut angeboten, weil sich die Auswahl nach der *laufenden* Zahlungsweise richtete statt nach der gewünschten. Daneben stand gleichzeitig „Umstellung zurücknehmen" — zwei Knöpfe, die sich widersprachen.

Jetzt steht unter jedem Knopf, was er bewirkt:

```
[ Umstellung auf jährliche Zahlung zurücknehmen ]
  Es bliebe bei monatlich — die Umstellung zum 20.9.2026 entfällt.

[ Automatische Verlängerung beenden ]
  Die Lizenz bleibt bis zum 27.9.2026 gültig und läuft dann aus.
  95,20 € werden dem Guthaben gutgeschrieben.
```

Ist eine Umstellung vorgemerkt, wird sie **nicht erneut angeboten** — dann ist Zurücknehmen die einzige sinnvolle Handlung.

### Darstellung auf schmalen Bildschirmen

Der Umschalter „Erweiterte Einstellungen" lief in vier Kartenüberschriften über den rechten Rand. Er hing mit `float:right` in der Überschrift; die Überschriften brechen jetzt um und schieben ihn in eine zweite Zeile.

Ein Knopf „Speichern" stand halb außerhalb, weil die Zeile einen festen Einzug von 200 px hatte. Der Einzug schrumpft jetzt, wenn kein Platz ist.

**Eine Regel machte jedes Eingabefeld bildschirmbreit** — auch ein dreistelliges Betragsfeld. Aus „[25] € [Aufladen]" wurde dadurch ein dreizeiliger Block. Absichtlich kurze Felder behalten ihre Breite jetzt.

Zweispaltige Gegenüberstellungen stapeln unter 240 px je Spalte, statt sich auf 150 px zu quetschen.

## v1.7.82 — 2026-07-27 — Vor dem Kauf steht, was er mit dem Guthaben macht

Vor einer Buchung war nur der Preis zu sehen — nicht, ob das Guthaben reicht, ob automatisch nachgeladen wird und was danach übrig bleibt. Beides erfuhr man erst hinterher aus dem Buchungsverlauf.

**Die Preiszeile zeigt jetzt die ganze Rechnung:**

```
40 zusätzliche Lizenzen × 1 Monat = 40,00 € netto
zzgl. 19 % MwSt. = 47,60 € brutto
Guthaben: 42,90 €
Es fehlen 4,70 € — es werden automatisch 50,00 € von der
hinterlegten Karte eingezogen.
Guthaben danach: 45,30 €
Das Ablaufdatum bleibt der 27.09.2026.
```

Dieselben Angaben stehen in der Rückfrage vor dem Klick. Ist keine automatische Aufladung eingerichtet und das Guthaben reicht nicht, wird der Knopf gesperrt statt den Kauf scheitern zu lassen.

**Die Übersicht zeigt das Guthaben** und ordnet es ein: ob es die nächste Verlängerung deckt, wie viel dafür nachgeladen wird oder wie viel fehlt. Eine Jahresverlängerung kann ein Vielfaches der monatlichen Gebühr kosten — das sollte man sehen, bevor sie fällig wird, und nicht erst danach.

**Alle Beträge rechnet der Hub.** Die Oberfläche fragt sie ab und zeigt sie an. Vorschau und Kauf benutzen dieselbe Funktion; getrennte Rechnungen laufen auseinander, und genau daran lag es, dass heute 108,00 € angezeigt und 11,90 € abgebucht wurden.

## v1.7.81 — 2026-07-27 — Prüfung: Guthabenabfragen am gemeinsamen Weg vorbei

`tools/driftcheck.py` meldet ab sofort Stellen, die den Kontostand direkt mit einem Preis vergleichen, statt die gemeinsame Deckungsprüfung zu benutzen. Wer das tut, umgeht die automatische Aufladung — und merkt es nicht, weil ohne eingerichtete Automatik dasselbe herauskommt.

Anlass war ein Lizenzkauf, der mit „Guthaben reicht nicht" abgelehnt wurde, obwohl ein Zahlungsmittel hinterlegt war (Betreiber-Seite, v0.24.54). Ein Test der Prüffunktion fängt so etwas nicht: der Fehler saß nicht in ihr, sondern an der Stelle, die sie nicht aufrief.

Stellen, die die Automatik bereits berücksichtigen, gelten als in Ordnung — ohne diese Unterscheidung meldet die Regel zwei korrekte Stellen, und eine Prüfung mit Fehlalarmen wird ignoriert.

## v1.7.80 — 2026-07-27 — Verlängerung ist ein eigener Abschnitt

„Verlängerung beenden" und die Umstellung der Zahlungsweise lagen **innerhalb** des Bereichs „Online — Postfächer aufstocken". Wer kündigen wollte, musste also einen Abschnitt zum Aufstocken aufklappen. Das stammt daher, dass der Bereich früher „verlängern oder aufstocken" hieß — beim Umbenennen sind die Handlungen dort liegen geblieben.

Die Verlängerung steht jetzt als eigener Abschnitt direkt unter der Übersicht, wo sie hingehört: sie betrifft die laufende Lizenz, nicht den Kauf einer weiteren.

**Die Knöpfe benennen die Handlung.** „Ab nächster Verlängerung jährlich im Voraus (10 % Nachlass)" las sich wie eine Feststellung — was gerade gilt, steht ohnehin in der Übersicht. Jetzt: **„Auf jährliche Zahlung umstellen (10 % Nachlass)"**, darunter der Hinweis, dass die Umstellung zum Verlängerungsdatum wirkt und nicht sofort.

Der Satz „Die Gebühr wird dem Hub-Guthaben entnommen…" ist entfallen; er wiederholte die Übersichtszeile. Was dort fehlte — was bei zu geringem Guthaben passiert — steht jetzt in derselben Zeile.

## v1.7.79 — 2026-07-27 — Lizenzübersicht: zweispaltig statt umgebrochen

Die Übersicht war als Flexbox gebaut und **brach auf schmalen Bildschirmen um**: Bezeichnung und Wert landeten untereinander, mit gleichem Gewicht und ohne Trennung. Aus der Übersicht wurde eine Liste, die man Zeile für Zeile entziffern musste — auf dem Telefon unbrauchbar.

Jetzt eine echte Tabelle mit zwei Spalten. Spalten brechen nicht um, und jede Zeile ist durch eine Linie abgesetzt. Der erläuternde Zusatz steht **unter** dem Wert statt daneben — nebeneinander lief er mit ihm zusammen („monatlich Zeitraum: Monat").

Bezeichnungen gekürzt, damit die Wertspalte auf schmalen Bildschirmen Platz behält: „Automatische Verlängerung" → „Verlängerung", „Bei Beendigung heute" → „Erstattung heute".

Der Einleitungstext füllte auf dem Telefon sieben Zeilen, bevor die erste Zahl kam. Er nennt jetzt in drei Zeilen das Wesentliche — Freigrenze und dass die Prüfung immer offline läuft; die beiden Bezugswege stehen hinter „mehr…".

## v1.7.78 — 2026-07-27 — Lizenz: Übersicht statt Fließtext

Die Lizenzkarte begann mit einem Satz, dann kam sofort ein Eingabefeld. Was man eigentlich **hat**, musste man sich aus drei Fließtexten und einer Preiszeile zusammensuchen — und die Zahl im Feld (110 Postfächer) passte nicht zu der in den Kosten (10 Lizenzen), ohne dass irgendwo stand, wie beides zusammenhängt.

**Neu zuerst eine Auflistung, dann erst die Änderung — und die zugeklappt:**

```
Lizenziert für             110 Postfächer   = 100 frei + 10 Lizenzen
Aktuell aktiviert          2 Postfächer     im Gateway eingeschaltet
Gültig bis                 27.09.2026
Zahlungsweise              monatlich        Zeitraum: 1 Monat
Kosten je Zeitraum         11,90 € brutto   10,00 € netto + 19 % MwSt.
Automatische Verlängerung  ja — am 20.09.2026   (7 Tage vor Ablauf)
Bei Beendigung heute       11,90 € Gutschrift   (volle Restmonate)
```

Steht eine Änderung zum nächsten Zeitraum an, erscheint zusätzlich **„Dann gültig"** mit Umfang, Zahlungsweise und Preis — sonst nicht, damit sich keine Zeile mit dem laufenden Zeitraum doppelt.

**Das Verlängerungsdatum wird genannt, nicht umschrieben.** Bisher stand dort „kurz vor dem 27.09." — der Vorlauf beträgt sieben Tage und war nirgends ausgewiesen.

Alle Beträge kommen fertig vom Hub. Das Gateway rechnet keinen davon nach — sonst weichen Anzeige und Abrechnung wieder voneinander ab.

Der Kaufbereich und die Verlängerungshinweise verlieren dafür ihre Fließtexte: was dort stand, steht jetzt in der Auflistung, und zwar einmal.

## v1.7.77 — 2026-07-27 — Lizenzumfang: alle Fälle, benannt statt erraten

Der Umfang ließ sich nur **erhöhen**. Wollte jemand von 110 auf 100 Postfächer zurück — also gar keine Lizenz mehr —, hieß der Knopf weiterhin „Aufstocken", und die Anzeige sagte lediglich „bis 100 Postfächer ist der Betrieb frei", ohne zu erwähnen, was mit der laufenden Lizenz geschieht. Eine Verringerung auf einen kleineren, aber noch lizenzpflichtigen Umfang gab es überhaupt nicht.

**Ein Zahlenfeld, vier benannte Fälle.** Der Knopf trägt jeweils den Namen des Vorgangs, die Zeile darunter nennt Wirkung und Zeitpunkt:

| Eingabe | Knopf | Wirkung |
|---|---|---|
| höher als bisher | **Jetzt aufstocken** | anteilig für die Restlaufzeit, Ablaufdatum bleibt |
| unverändert | gesperrt | — |
| niedriger, über der Freigrenze | **Zum nächsten Zeitraum verringern** | kostenlos, wirkt zum Ablaufdatum |
| Freigrenze oder darunter | **Lizenz auslaufen lassen** | Verlängerung endet, nicht genutzte volle Monate werden erstattet |

Der letzte Fall ist die Einsicht dahinter: **auf die Freigrenze zurückgehen ist dasselbe wie kündigen.** Beides führt jetzt zum selben Vorgang, statt in einer Sackgasse zu enden.

Die Verringerung zum nächsten Zeitraum ist neu — sie senkt auch den Preis der Verlängerung. Bisher hätte man weiter für Lizenzen bezahlt, die man abbestellt hat.

Das Eingabefeld ist mit dem aktuellen Stand vorbelegt und der Knopf dabei gesperrt; ein versehentlicher Vorgang ist damit ausgeschlossen. Die frühere Untergrenze des Feldes ist entfallen — sie hätte genau die Verringerung verhindert.

## v1.7.76 — 2026-07-27 — Lizenzkauf: Absicht wird gewählt, nicht erraten

Was ein Klick auf „Kaufen" bewirkte, hing an der Zahl im Eingabefeld — und stand nirgends: eine **höhere** Zahl stockte anteilig auf und ließ das Ablaufdatum stehen, die **gleiche** Zahl bezahlte stillschweigend einen weiteren Zeitraum im Voraus. Das Feld war mit der aktuellen Zahl **vorbelegt**. Wer einfach klickte, kaufte einen weiteren Zeitraum, ohne es zu wollen.

**Der mehrdeutige Fall entfällt ersatzlos.** Manuelles Vorauszahlen wurde von nichts gebraucht: die Verlängerung läuft automatisch, ein Jahr im Voraus stellt man über die Zahlungsweise ein, und nach einer Kündigung gibt es „Verlängerung wieder aufnehmen". Übrig bleiben zwei benannte Handlungen — **Kaufen** ohne Lizenz, **Aufstocken** mit Lizenz. Beschriftung, Knopftext und Rückfrage sagen jeweils, was geschieht.

Steht dort die aktuelle Zahl oder weniger, ist der Knopf gesperrt: *„Du hast bereits 110 Postfächer lizenziert."*

**Das Eingabefeld zählt jetzt Postfächer statt Lizenzen.** Bisher stand dort „10", während Statuszeile und Preisliste von „110 Postfächern" sprachen — zwei Einheiten in einer Karte. Die Preiszeile rechnet die Lizenzen über der Freigrenze weiterhin vor.

## v1.7.75 — 2026-07-27 — Zahlungsweise kam beim Kauf nicht an

**Die gewählte Zahlungsweise wurde ignoriert.** Die Oberfläche schickte sie mit, der Endpunkt des Gateways verwarf sie, und der Hub nahm seine Vorgabe. Wer „jährlich im Voraus" wählte, sah den Jahrespreis in der Bestätigungsabfrage und bekam **einen Monat** berechnet. Kein Geld ging verloren, aber Anzeige und Abbuchung wichen voneinander ab.

**Ein weiterer Kauf legte einen zweiten Datensatz an.** Bei laufender Lizenz entstand dadurch eine zweite mit eigener automatischer Verlängerung — später wäre doppelt abgebucht worden. Ein weiterer Kauf verlängert jetzt den bestehenden Datensatz; das Ablaufdatum wächst, es bleibt bei einer Lizenz.

**Die Zahlungsweise lässt sich jetzt umstellen** — im Verlängerungsblock, mit Wirkung ab der nächsten Verlängerung. So sieht es Ziffer 10.4 vor: Wahl beim Erwerb, Änderung zum Ende des Abrechnungszeitraums. Während eines bezahlten Zeitraums bleibt die Auswahl beim Kauf deshalb gesperrt, mit Hinweis auf den Umschalter.

### Warum das dreimal an einem Tag passieren konnte

Ein Wert durchläuft vier Schichten: Oberfläche → Endpunkt des Gateways → Hub-Anbindung → Endpunkt des Hubs. Jede Schicht zählte die Felder einzeln auf, also musste man bei jedem neuen Feld an vier Stellen denken. Genau daran ist es dreimal hintereinander gescheitert — erst beim Kauf, dann in der Verlängerungsansicht, dann beim Umschaltwunsch.

Die Weiterleitungen **reichen jetzt durch**, statt aufzuzählen. Neue Felder kommen dadurch von selbst an. Vier Tests sichern das ab: sie schlagen fehl, sobald eine Schicht wieder mit einer Aufzählung anfängt.

## v1.7.74 — 2026-07-27 — Dunkelmodus: helle Kästen, die JavaScript anfasst

Der Kasten zur automatischen Verlängerung blieb im Dunkelmodus hell — heller Hintergrund mit hellem Text.

**Ursache und ihre Reichweite.** Die Dunkelmodus-Regeln greifen über den *Text* des `style`-Attributs. Sobald JavaScript irgendeine Eigenschaft desselben Elements setzt — schon das Ein- und Ausblenden genügt —, schreibt der Browser das gesamte Attribut neu und notiert Farben in einer anderen Schreibweise. Die Regel findet die ursprüngliche Angabe dann nicht mehr.

Für die bisherige Prüfung war so ein Element unauffällig: die Farbe stand in der freigegebenen Palette **und** im Attribut. Betroffen waren dadurch **21 Elemente** in beiden Anwendungen — unter anderem die Schlüsseltresor-Kästen im Einrichtungsassistenten, die DNS-Eintragsanzeige, die Ausklappmenüs in den Einstellungen und das Hinweisband zu geänderten Bedingungen.

Alle bekommen jetzt eine Regel, die am Element selbst ansetzt und unabhängig von der Schreibweise trägt.

**`tools/darkcheck.py` prüft das ab sofort mit** und verlangt für jedes helle Element, dessen Anzeige von JavaScript gesteuert wird, eine solche Regel.

## v1.7.73 — 2026-07-27 — Bezahlseite öffnet zuverlässig, Buchungsbeträge stimmen

**Die Bezahlseite öffnete nicht in einem neuen Tab.** Das Fenster wurde erst *nach* dem Abruf der Bezahl-Adresse geöffnet — nach einer solchen Pause gilt der Klick des Nutzers als verbraucht, und der Browser wertet das Öffnen als ungebetenes Popup: es landet im selben Tab oder wird ganz unterdrückt. Das Fenster wird jetzt unmittelbar beim Klick geöffnet und danach befüllt.

Ein neuer Tab ist hier richtig, weil der Zahlungsdienst nach Abschluss auf den Hub weiterleitet und nicht zurück aufs Gateway — im selben Tab wäre die Gateway-Seite verloren. Blockiert der Browser das Fenster trotzdem, erscheint jetzt ein Link zum Öffnen statt eines stillen Fehlschlags.

**Beträge im Buchungsverlauf waren immer 0,00 €.** Die Anzeige las ein Feld, das es im Datensatz nicht gibt. Gegen einen leeren Verlauf war das unsichtbar und fiel erst beim ersten echten Zahlungseingang auf. Der Verlauf zeigt jetzt zusätzlich den Kontostand nach jeder Buchung.

## v1.7.72 — 2026-07-27 — Lizenz: Online- und Offline-Bezug getrennt

Die Lizenzkarte vermischte beide Bezugswege. „Über Hub-Anbindung abrufen" stand direkt neben „Lizenz einspielen" und sah aus wie dessen Variante — es holt aber eine bereits ausgestellte Lizenz, ist also weder ein Kauf noch ein Einspielen. Der Kauf selbst lag darunter in einem eigenen Kasten, ohne erkennbaren Zusammenhang.

**Ohne Anbindung war es am schlechtesten:** Der Abruf-Knopf war sichtbar und konnte nicht funktionieren, während der Kauf-Kasten stillschweigend ausgeblendet wurde — ohne Hinweis, warum.

**Neu zwei benannte Wege:**

- **Online beziehen — über die Hub-Anbindung.** Kaufen bzw. aufstocken, automatische Verlängerung, und darin nachgeordnet „Vom Hub abrufen" mit einer Zeile, wann man das braucht (Neuinstallation, Wiederherstellung, vom Anbieter ausgestellt).
- **Offline beziehen — Lizenzschlüssel von Hand einspielen.** Bei bestehender Anbindung zugeklappt, aber erreichbar; ohne Anbindung aufgeklappt und der einzige Weg. Ist der hinterlegte Schlüssel ungültig, klappt er von selbst auf.

Ohne Anbindung erscheint kein Knopf mehr, der nicht funktionieren kann — an seiner Stelle steht ein Satz, der auf den Abschnitt „Anbindung" verweist.

**„Offline" heißt hier zweierlei**, das trennt der Einleitungstext jetzt ausdrücklich: der *Bezugsweg* kann ohne Anbindung sein — und davon unabhängig läuft die *Prüfung* der Lizenz immer offline im Gateway, auch nach einem Online-Kauf. Kein Zwang zur Anbindung.

## v1.7.71 — 2026-07-27 — Guthaben ist eine eigene Sache, nicht Teil des Zertifikatsbezugs

Das Guthaben bezahlt **Lizenzen und Zertifikate** (Ziffer 10.1). Angezeigt wurde es aber als Schritt 2 eines Assistenten **innerhalb** des Zertifikatsbezugs — und Schritt 2 war gesperrt, solange Schritt 1 nicht erledigt war. Schritt 1 ist die Zustimmung zu den Nutzungsbedingungen für den Zertifikatsbezug.

**Wer nur Lizenzen kaufen wollte, musste dafür die Bedingungen eines Dienstes annehmen, den er nicht nutzt.** Weder die Schnittstelle des Hubs noch die Verträge verlangten das je — die Sperre entstand allein durch die Einsortierung in der Oberfläche.

**Neu: eigene Karte „Konto & Guthaben"** über Lizenz und Zertifikatsbezug. Darin Guthabenstand, Aufladen, automatisches Aufladen, Abrechnungsdaten und die Rechnungsstellung. Ohne Gate — die Grundlage ist Ziffer 10, der bei der Anbindung zugestimmt wurde.

Der Zertifikatsbezug behält nur, was Zertifikate betrifft: Zustimmung zu seinen Bedingungen, Katalog, Domainnachweis, Bestellung. Aus dem zweistufigen Assistenten wird ein einzelner Punkt.

**Die letzten Buchungen sind jetzt einsehbar**, mit Verwendungszweck je Zeile (Aufladung, Lizenz, Zertifikat, Erstattung). Damit ist am gemeinsamen Guthaben nachvollziehbar, wofür das Geld ging.

**Eine Automatik für beides, bewusst.** Es gibt ein Guthaben; zwei Automatiken auf einen Topf wären nicht widerspruchsfrei, und getrennte Guthaben brächten getrennte Erstattungswege und Geld im falschen Topf. Das Gate bleibt an der Leistung: Zertifikate bestellen kann weiterhin nur, wer deren Bedingungen akzeptiert hat.

**Die Zahlungsweise ist auf monatlich vorbelegt** — so steht es in Ziffer 10.4. Die jährliche Vorauszahlung mit 10 % Nachlass bleibt wählbar.

Die Route `/api/hub/cert/topup` heißt jetzt `/api/hub/billing/topup`; die übrigen Guthaben-Routen hießen bereits so.

## v1.7.70 — 2026-07-27 — Fehlermeldungen nennen die Ursache

Von 118 `catch`-Zweigen in der Oberfläche verwarfen **73** die Fehlerursache; 20 davon waren völlig leer. Sichtbar blieb dann nur ein fester Satz wie „Netzwerkfehler" — auch dann, wenn die Ursache eine ganz andere war. Genau daran scheiterte die Suche nach dem Fehler in v1.7.69: die Anzeige zeigte auf den Hub, während das Problem in der Seite selbst lag.

Neu nennen die Meldungen die Ursache, etwa „Nutzungsbedingungen konnten nicht geladen werden (Failed to fetch)". Der vollständige Fehler samt Aufrufkette steht zusätzlich in der Browser-Konsole, mit Angabe der Fundstelle.

Übrig bleiben **7** Stellen, die bewusst schweigen — dort ist der Fehlerfall der Normalfall und im Code begründet, etwa der Verbindungsabbruch beim Neustart des Containers. Kein einziger leerer `catch`-Zweig mehr.

**Im Empfänger-Portal** wird die Ursache **nicht** angezeigt, sondern nur protokolliert: die Seite sehen externe Empfänger, denen interne Fehlertexte nichts angehen.

`tools/jsrefcheck.js` unterscheidet jetzt Seiten mit und ohne gemeinsames JavaScript. Das Empfänger-Portal, die S/MIME-Selbstbedienung und das Outlook-Add-in laden `common.js` bewusst nicht; ein dort verwendeter gemeinsamer Helfer wäre ein Laufzeitfehler und blieb vorher unbemerkt.

## v1.7.69 — 2026-07-27 — Nutzungsbedingungen ließen sich nicht laden; Lizenz und Zertifikate getrennt

**Behoben: „Nutzungsbedingungen konnten nicht geladen werden".** Die Anzeige der Bedingungen für den Zertifikatsbezug scheiterte immer. Ursache war ein Aufruf von `_mdEscape()` — einer Funktion, die es nicht gibt: bei der Zusammenführung der handgeschriebenen HTML-Maskierer auf `esc()` war diese Stelle stehen geblieben. Der Fehler entstand innerhalb eines `try`-Blocks, dessen `catch`-Zweig ihn in die irreführende Meldung übersetzte — der Abruf beim Hub war die ganze Zeit in Ordnung.

**Der Lizenzkauf verlangt nicht mehr die Zustimmung zum Zertifikatsbezug.** Beides war aneinander gekoppelt: wer nur Lizenzen kaufen wollte, musste die Bedingungen für den Zertifikatsbezug annehmen. Maßgeblich ist jetzt allein die Lizenzbedingungen-Ergänzung. Das Gateway prüft sie zusätzlich selbst — der dafür vorgesehene Prüfpunkt war zwar deklariert, wurde aber nie ausgewertet.

**Zustimmungsbelege werden nachgereicht.** Bisher gingen sie nur bei der erstmaligen Anbindung an den Hub. Wer einer geänderten Fassung zustimmte, blieb dort dauerhaft mit der alten vermerkt.

**Neue Prüfung `tools/jsrefcheck.js`** findet Aufrufe von Funktionen, die es nicht gibt. `jscheck.py` prüft die Syntax und war hier zufrieden — der Fehler zeigt sich erst zur Laufzeit. Läuft ab sofort in der CI mit.

## v1.7.68 — 2026-07-27 — Aufstocken zeigt den anteiligen Betrag

Läuft bereits eine Lizenz, ist eine Erhöhung der Postfachzahl eine **anteilige Erweiterung** des laufenden Zeitraums und kein neuer Zeitraum: berechnet werden nur die zusätzlichen Lizenzen für die verbleibenden Monate, das Ablaufdatum bleibt. Die Kauf-Box weist das jetzt so aus — vorher nannte sie den Preis eines vollen Zeitraums und damit einen anderen Betrag als den, der abgebucht wird.

Eine **Verringerung** wird nicht mehr als Kauf behandelt. Sie wirkt erst im folgenden Abrechnungszeitraum; für den laufenden gibt es keine Erstattung. Bisher hätte sie einen vollen Zeitraum gekostet und die Berechtigung sofort gesenkt.

Ein **Wechsel der Zahlungsweise** während eines laufenden Zeitraums wird abgelehnt — er ist erst zu dessen Ende möglich.

Das Rechenbeispiel der Preisliste war in sich widersprüchlich: es sprach von „100 Lizenzen" und im selben Absatz von „120 Postfächern", obwohl 100 Lizenzen 200 aktivierte Postfächer bedeuten (100 davon in der Freigrenze). Korrigiert, mit dem Zusatz, dass mindestens ein Monat berechnet wird, wenn kein voller mehr übrig ist.

## v1.7.67 — 2026-07-27 — Zahlungsweise wählbar, Preise kommen vom Hub

**Beim Lizenzkauf ist die Zahlungsweise wählbar** — monatlich oder jährlich im Voraus. Die Verlängerung richtet sich danach: monatlich um einen Monat, jährlich um zwölf. Bisher gab es nur eine feste Jahreslaufzeit, obwohl die Preisliste beide Wege ausweist.

**Der Preis wird nicht mehr im Gateway gerechnet.** Die Kauf-Box zeigte „12 €/Jahr" aus einer fest verdrahteten Zahl — die beim nächsten Preisschritt still falsch geworden wäre und die 10 % Nachlass für die Jahreslaufzeit gar nicht kannte. Sie holt das Preismodell jetzt vom Hub und weist Monatspreis, Laufzeit, Nachlass und den Gesamtbetrag daraus aus. Ist der Hub nicht erreichbar, nennt sie **keinen** Betrag statt eines geratenen.

**Ziffer 6.11 der Nutzungsbedingungen präzisiert** (Fassung 2.1): Die Erstattung wird berechnet, indem die bereits begonnenen Vertragsmonate zum regulären Monatspreis — ohne den Jahresnachlass — vom gezahlten Betrag abgezogen werden. Der laufende Vertragsmonat gilt als genutzt. Die vorherige Formulierung stellte auf die verbleibenden Kalendermonate ab; das ist nicht dasselbe und wich vom Rechenbeispiel der Preisliste ab.

**Zu tun:** Die Hub-Nutzungsbedingungen stehen auf Fassung 2.1 und sind erneut zu bestätigen. Das Hinweisband führt durch den Vorgang; bis dahin läuft der Mailfluss unverändert weiter.

## v1.7.66 — 2026-07-27 — Lizenz: Verlängerung anzeigen und beenden

Die automatische Verlängerung nach Ziffer 6.10 war bisher nicht erreichbar — sie lief, aber die Oberfläche zeigte sie nicht an und bot keinen Weg, sie zu beenden. Wer kündigen wollte, musste schreiben.

**Neu unter Anbindung → Lizenz:** Ein Abschnitt nennt das Datum der nächsten Verlängerung und woher die Gebühr kommt (Guthaben, ersatzweise der eingerichtete automatische Einzug). Daneben **Verlängerung beenden** — jederzeit, ohne Frist. Die Lizenz bleibt bis zum Ablaufdatum gültig, der nicht genutzte Anteil wird dem Hub-Guthaben gutgeschrieben. Solange die Laufzeit läuft, lässt sich die Verlängerung wieder aufnehmen.

Scheiterte der letzte Verlängerungsversuch, steht der Grund dort — die Lizenz bleibt in diesem Fall bis zum Ablaufdatum gültig und der Versuch wird wiederholt.

Der hinterlegte Lizenzschlüssel wird beim Beenden **nicht** angefasst. Täte man es, verlöre das Gateway sein Nutzungsrecht sofort statt zum Ablaufdatum — gekündigt wird die Verlängerung, nicht die laufende Lizenz.

Der Abschnitt erscheint nur bei bestehender Hub-Anbindung. Ist der Hub nicht erreichbar, bleibt er verborgen: der Fair-Use-Zustand darüber wird offline aus dem hinterlegten Schlüssel geprüft und darf nicht davon abhängen, ob gerade eine Verbindung besteht.

## v1.7.65 — 2026-07-27 — Bedingungsänderungen gelten erst nach Zustimmung

**Die Zustimmungsfiktion entfällt.** Bisher galten geänderte Bedingungen als angenommen, wenn nicht binnen sechs Wochen widersprochen wurde. Das setzte voraus, dass die Ankündigung den Kunden auch erreicht — eine übersehene E-Mail hätte sonst einen Vertrag geändert, von dem er nie erfahren hat. Ziffer 13.3 verlangt jetzt eine ausdrückliche Zustimmung im Gateway; Schweigen genügt nicht, eine Widerspruchsfrist gibt es nicht mehr. Dieselbe Umstellung in Ziffer 9 und bei Preisänderungen (Ziffer 4.3 der Lizenzbedingungen-Ergänzung).

**Was bis zur Zustimmung gesperrt ist — und was nicht.** Ohne Zustimmung sind keine neuen kostenpflichtigen Vorgänge möglich: keine Zertifikatsbestellung, keine Aufladung, kein Lizenzerwerb. **Der Mailfluss läuft unverändert weiter**, einschließlich Signatur und S/MIME. Das steht ausdrücklich in Ziffer 13.4, damit eine Bedingungsänderung nie zum Betriebsrisiko wird.

**Hinweisband in der Oberfläche.** Ändert sich ein zustimmungspflichtiges Dokument, erscheint auf jeder Seite ein Band mit den betroffenen Dokumenten und einem Dialog zum Lesen und Zustimmen. Es erscheint nur, wenn einer *früheren* Fassung bereits zugestimmt wurde — auf einem frisch aufgesetzten Gateway führen weiterhin die bestehenden Abfragen durch die Erstzustimmung.

**Automatische Lizenzverlängerung.** Ziffer 6.10 bis 6.12 beschreiben jetzt das tatsächliche Verhalten: Lizenzen verlängern sich automatisch um den zuletzt gewählten Zeitraum, gerechnet ab dem bisherigen Ablaufdatum, sodass keine bezahlten Tage verfallen. Die Gebühr wird dem Guthaben entnommen; reicht es nicht, greift der eingerichtete automatische Einzug. Die Verlängerung lässt sich jederzeit ohne Frist beenden, der nicht genutzte Anteil wird erstattet.

**Zu tun:** Nach diesem Update erscheint das Band, sobald Hub-Nutzungsbedingungen oder Lizenzbedingungen-Ergänzung zuvor akzeptiert waren. Beide Dokumente stehen auf Fassung 2.0.

Am Rande korrigiert: `legal/README.md` beschrieb einen „Minor-Bump ohne erneute Zustimmung". Diesen Pfad gibt es im Code nicht — die Zustimmung ist an die Prüfsumme des Dokumententexts gebunden, schon eine redaktionelle Korrektur macht sie ungültig. Das ist beabsichtigt; die Beschreibung war falsch.

## v1.7.64 — 2026-07-27 — Kündigungsform und Änderungsverfahren klargestellt

**Kündigung über die Oberfläche.** Ziffer 12.4 verlangte Textform, Ziffer 6.12 stellte die Kündigung über die Lizenzverwaltung im Gateway in Aussicht. Ein Klick ist keine Textform nach § 126b BGB — wer in der Oberfläche kündigte, hätte formal nicht wirksam gekündigt. Beide Wege sind jetzt ausdrücklich gleichgestellt.

**Änderung der Bedingungen.** Ziffer 13.3 erklärte Schweigen nach sechs Wochen zur Annahme, Ziffer 13.5 verlangte für Änderungen an Pflichten oder Haftung eine ausdrückliche Zustimmung. Welche Regel wann gilt, stand nirgends. Klargestellt: Die Zustimmungsfiktion gilt **nicht** für Änderungen nach 13.5; bis zur ausdrücklichen Zustimmung bleibt die bisherige Fassung in Kraft.

Beide Sprachfassungen.

## v1.7.63 — 2026-07-27 — Kündigung des Hub-Vertrags ohne Frist für den Kunden

Ziffer 12.2 verlangte von **beiden** Seiten 30 Tage Frist zum Monatsende. Für den Kunden schützte das nichts: Guthaben wird ohnehin jederzeit erstattet (Ziffer 10.7), Lizenzen enden fristlos (Ziffer 6.10), eine Mindestlaufzeit gibt es nicht. Die Frist hielt ihn nur formal gebunden — und stand im Widerspruch zu den Lizenzbedingungen, bei denen die Fristen bereits entfallen waren.

Umgekehrt ist die Frist sinnvoll: Kündigt der Anbieter, verliert der Kunde den Zugang zur Zertifikatsbestellung und braucht Zeit für eine andere Lösung.

Neu daher asymmetrisch: **Der Kunde kann jederzeit ohne Frist zum Monatsende kündigen**, der Anbieter mit 30 Tagen. Der Grund für die verbleibende Frist steht in der Klausel.

Die übrigen Fristen in den Dokumenten — sechs Wochen vor Änderungen der Bedingungen oder Preise, sieben Tage in den Zahlungsbedingungen — sind Pflichten des Anbieters zugunsten des Kunden und bleiben unverändert.

## v1.7.62 — 2026-07-27 — Haftung: zwingende Ansprüche ausdrücklich ausgenommen

Ziffer 11.6 verwies für die Software auf den Haftungsausschluss der Lizenz („wie besehen"), ohne die zwingend unbeschränkte Haftung auszunehmen. Nach § 309 Nr. 7 BGB sind Ausschlüsse bei Vorsatz, grober Fahrlässigkeit sowie bei Verletzung von Leben, Körper oder Gesundheit unwirksam — eine Klausel, die sie zu verdrängen scheint, kann insgesamt unwirksam sein.

Ergänzt: „Ziffer 11.1 bleibt unberührt; die dort genannte unbeschränkte Haftung wird durch den Lizenzausschluss nicht eingeschränkt."

Die Lizenzbedingungen-Ergänzung regelte dasselbe Verhältnis bereits richtig (Ziffer 8.1/8.2: Lizenzausschluss gilt fort, „ergänzend" die unbeschränkte Haftung) und brauchte keine Anpassung.

Beide Sprachfassungen.

## v1.7.61 — 2026-07-27 — Erstattung: Zahlungsmittel als Regelfall

Ziffer 10.7 stellte die Erstattung des Prepaid-Guthabens gleichrangig auf das ursprüngliche Zahlungsmittel „oder auf ein vom Kunden benanntes Konto". Der Zahlungsdienstleister erstattet ausschließlich auf das ursprünglich verwendete Zahlungsmittel; andere Ziele sind nicht möglich. Eine Überweisung wäre also stets ein manueller Vorgang außerhalb des Systems.

Neu ist die Reihenfolge klar: Erstattung auf das Zahlungsmittel, mit dem aufgeladen wurde. Nur wenn das aus Gründen scheitert, die der Anbieter nicht zu vertreten hat — etwa eine abgelaufene oder gekündigte Karte ohne Nachfolgekarte —, erfolgt sie per Überweisung auf ein benanntes Konto.

Die Zusage selbst bleibt unverändert: vollständige Erstattung jederzeit, ohne Kündigung, ohne Begründung, ohne Frist.

## v1.7.60 — 2026-07-27 — Unterjährige Lizenzaufstockung verständlich formuliert

Ziffer 10.5 lautete: „die Differenz wird für die verbleibenden vollen Kalendermonate des laufenden Abrechnungszeitraums nachberechnet". Zwei Mehrdeutigkeiten: „Differenz" konnte die Zahl der Lizenzen oder einen Betrag meinen, und „nachberechnet" klingt nach einer Forderung für Vergangenes, obwohl es um die Zukunft geht.

Neu heißt es, dass die zusätzlichen Lizenzen **anteilig für die verbleibenden vollen Kalendermonate berechnet** werden, „sodass alle Lizenzen zum selben Zeitpunkt enden" — das ist der eigentliche Zweck der Regel und stand vorher nirgends.

Die Preisliste enthält jetzt ein Rechenbeispiel: 100 Lizenzen ab Januar, im April Aufstockung auf 120 → die 20 zusätzlichen werden für Mai bis Dezember berechnet, 20 × 8 × 0,90 € = 144,00 €. Ein Beispiel für die Kündigung gab es bereits.

Nutzungsbedingungen und Preisliste, beide Sprachfassungen.

## v1.7.59 — 2026-07-27 — Keine rückwirkende Nachforderung bei Lizenzüberschreitung

Ziffer 6.9 sah vor, dass bei nachträglich festgestellter Überschreitung die Lizenzgebühr **rückwirkend ab dem Monat der erstmaligen Überschreitung** geschuldet ist. Zwei Gründe sprechen dagegen:

Der Zeitpunkt der ersten Überschreitung ist nicht feststellbar — die Zahl aktivierter Postfächer wird nicht erhoben (Ziffer 4.3). Eine Regel, die eine unbekannte Größe voraussetzt, lässt sich nicht anwenden.

Und sie wirkte gegen ihren Zweck: Wer eine Überschreitung bemerkt, hätte sich zwischen einer Meldung mit unbestimmter Nachzahlung und Schweigen entscheiden müssen.

Neu: Die erforderlichen Lizenzen werden ab dem Monat erworben, in dem die Überschreitung angezeigt oder bekannt wird. Für zurückliegende Zeiträume wird nichts nachgefordert. Gleiches in der Lizenz-Ergänzung (Ziffer 6.4), beide Sprachfassungen.

Die Aufstockung innerhalb einer laufenden Abrechnungsperiode (Ziffer 10.5) bleibt unverändert — dort geht es um die anteilige Differenz für die verbleibenden Monate, nicht um Vergangenes.

## v1.7.58 — 2026-07-27 — Sperrbefugnis auf den tatsächlichen Wirkungsbereich begrenzt

Ziffer 5.5 räumte dem Anbieter die Befugnis ein, Zertifikate sperren zu lassen — ohne Einschränkung. Bei der DigiCert-Direktanbindung hat der Kunde jedoch einen eigenen Vertrag mit der Zertifizierungsstelle; dort ist er selbst der Zertifikatsinhaber, und der Anbieter kann nichts veranlassen. Die Klausel versprach in diesem Fall etwas, das nicht einlösbar war.

Neu gilt sie ausdrücklich nur für Zertifikate, die über den Anbieter bezogen wurden. Für Direktanbindungen ist der Kunde allein berechtigt und verpflichtet — seine Sperrpflicht nach Ziffer 5.4 bleibt davon unberührt, sodass keine Lücke entsteht.

## v1.7.57 — 2026-07-27 — Lizenzzählung: dauerhafte statt punktueller Nutzung

Maßgeblich war bisher „der höchste innerhalb eines Kalendermonats erreichte Wert". Damit zählte ein einzelner Tag voll — eine Migration, ein Test oder eine vorübergehende Doppelbelegung konnte einen ganzen Monat lizenzpflichtig machen, obwohl die Postfächer nur kurz aktiv waren.

Neu: Gezählt werden die Postfächer, die an **mehr als der Hälfte der Tage** eines Kalendermonats aktiviert waren. Kurzzeitige Überschreitungen bleiben außer Betracht.

Die Regel bleibt ohne Messung anwendbar — sie fragt nach dauerhafter Nutzung, nicht nach einem Tageswert. Nutzungsbedingungen (Ziffer 6.4) und Preisliste, beide Sprachfassungen.

## v1.7.56 — 2026-07-27 — Weniger Daten, klarere Zusagen

**Mandanten-Domain wird nicht mehr übermittelt.** Bei der Anbindung hing sie an jedem Zustimmungsbeleg, beim Lizenzkauf ging sie mit. Erforderlich war sie nie: Die Lizenz ist an die Tenant-ID gebunden, und der Zustimmungsbeleg ist über die Prüfsumme des Dokumententexts eindeutig. Sie diente allein der lesbaren Anzeige — kein Erforderlichkeitsgrund (Art. 5 Abs. 1 lit. c DSGVO). Ziffer 4.1 und 4.2 der Nutzungsbedingungen entsprechend gekürzt.

**Zahl aktivierter Postfächer: „wird nicht erhoben" statt „nicht automatisiert erhoben".** Der Zusatz hielt verdeckt einen Fall offen, statt ihn zu benennen. Jetzt steht die Regel klar da, und die Ausnahme daneben: Lädt ein Kunde ein Diagnosepaket hoch, kann die Zahl darin enthalten sein — angefordert wird sie nicht.

**Jährliche Selbstauskunft gestrichen** (Ziffer 6.8, Lizenz-Ergänzung 6.3). Ein Auskunftsrecht, das nicht ausgeübt wird, bringt keine Durchsetzung, liest sich aber wie ein Audit-Vorbehalt und widersprach der Zusage, nichts zu messen. Die Nachforderung bei festgestellter Überschreitung bleibt bestehen.

Beide Sprachfassungen. Wer den Dokumenten bereits zugestimmt hat, wird einmalig erneut gefragt — die Zustimmung ist an den Dokumententext gebunden.

## v1.7.55 — 2026-07-26 — Warnungen im Update-Protokoll entfernt

Das Update-Protokoll enthielt vier Zeilen der Art `warning msg="The \"CLIENT_ID\" variable is not set. Defaulting to a blank string."` — sichtbar genau in dem Moment, in dem ein Betreiber auf den Erfolg des Updates schaut.

Die Meldungen stammen von `docker compose`, nicht vom Gateway, und waren folgenlos: `CLIENT_ID`, `CLIENT_SECRET`, `TENANT_ID` und `EXO_SMARTHOST` sind Startwerte, die nur beim allerersten Start greifen, solange `settings.json` noch nicht existiert. Danach ist `settings.json` maßgeblich und die Variablen bleiben leer — der Normalfall.

Die Substitutionen in `docker-compose.yml` verwenden jetzt die Form `${VAR:-}`, die einen leeren Wert ausdrücklich als gewollt kennzeichnet. `EXO_PORT` machte das bereits so.

## v1.7.54 — 2026-07-26 — Produktname in den Rechtstexten korrigiert

Hub-Nutzungsbedingungen und Lizenzbedingungen-Ergänzung nannten die Software „EXO Signature Service"; sie heißt **EXO Signature Gateway**. Deutsch und englisch.

Die Zustimmung ist an den Inhalt der Dokumente gebunden. Wer bereits zugestimmt hat, wird deshalb einmalig erneut gefragt.

## v1.7.53 — 2026-07-26 — Changelog im Update-Dialog wird formatiert

Nachtrag zu v1.7.51: Der „Neuerungen"-Dialog nach einem Update stellte den Text unformatiert dar, mit sichtbaren Sternchen und Backticks. Betrifft nur die Anzeige.

## v1.7.51 — 2026-07-26 — Changelog-Anzeige wird formatiert

Unter Backup → „Changelog anzeigen" stand der Text unformatiert da — Sternchen, Backticks und Tabellenstriche waren sichtbar. Betrifft nur die Anzeige.

## v1.7.48 — 2026-07-26 — Entwicklungswerkzeug (ohne Auswirkung auf den Betrieb)

Der Commit-Hook liegt jetzt versioniert im Repository und verlangt einen Changelog-Eintrag nur noch bei produktrelevanten Änderungen.

## v1.7.47 — 2026-07-26 — Automatische Prüfung der Weboberfläche

Alle Seiten und parameterlosen Schnittstellen werden bei jeder Änderung aufgerufen und geprüft: Antwortet die Seite, ist es die richtige Vorlage, hängt `common.js` daran, taucht kein Geheimnis im HTML auf, und ist ohne Anmeldung nichts erreichbar.

Vorbereitung für die anstehende Aufteilung von `app.py` (4945 Zeilen): Beim Verschieben von Endpunkten bleibt eine Route bestehen, auch wenn ein Import bricht — der Fehler zeigt sich erst beim Aufruf.

Dabei behoben: Drei Endpunkte verdrahteten den S/MIME-Pfad `/app/data/smime` als Literal, statt die vorhandene Konstante zu nutzen.

## v1.7.45 — 2026-07-26 — Schnittstellen-Bestand wird abgeglichen

Die vollständige Liste der 222 Routen — Pfad, Methoden, Name — wird bei jeder Änderung gegen einen festgehaltenen Stand geprüft. Meldet verlorene, neu hinzugekommene, doppelt registrierte und namenlose Routen.

Zweck: Beim Aufteilen von `app.py` soll auffallen, wenn ein Endpunkt verschwindet oder versehentlich zweimal registriert wird — die zweite Registrierung ist dann wirkungslos.

## v1.7.43 — 2026-07-26 — Abhängigkeiten exakt festgelegt

Die Fremdpakete waren nur mit Mindestfassungen angegeben. Ein Neubau zog damit jeweils die aktuellste Fassung — der Abstand war erheblich: gefordert `fastapi>=0.104.0`, installiert lief `0.139.0`; gefordert `cryptography>=41.0.0`, installiert `49.0.0`. Zwei Installationen desselben Stands konnten unterschiedliche Pakete enthalten, je nach Bautag.

Jetzt sind alle Fassungen exakt festgelegt, und zwar auf die, die produktiv laufen: **ein Neubau liefert reproduzierbar dasselbe Ergebnis.** Aktualisierungen erfolgen künftig als bewusster, geprüfter Schritt.

## v1.7.41 — 2026-07-26 — Automatische Prüfungen der Kernfunktionen

Dateirechte, Einstellungen und Update-Mechanismus werden bei jeder Änderung geprüft, dazu die JavaScript-Syntax aller Vorlagen. Die Prüfungen laufen zusätzlich bei jedem Push auf einem leeren System — das fängt Abhängigkeiten, die lokal nur deshalb funktionieren, weil sie schon im Image liegen.

Abgesichert sind unter anderem: dass die Rechte-Härtung nur einschränkt und nie lockert, dass Boolean-Einstellungen nicht als Zeichenkette abgelegt werden (`"false"` wäre wahr), und dass die Update-Prüfung „Version nicht ermittelbar" von „aktuell" unterscheidet — sonst verschwindet die Update-Schaltfläche.

## v1.7.40 — 2026-07-26 — Fehlermeldungen in der Oberfläche

16 Bedienvorgänge meldeten einen Fehlschlag nicht: „Lizenz entfernen" und das Speichern des ACME-Proxys blieben ohne Rückmeldung, mehrere Anzeigen blieben bei einem Fehler kommentarlos leer statt einen Hinweis zu zeigen. Die Systemkachel im Dashboard zeigte im Fehlerfall „NaN".

## v1.7.39 — 2026-07-26 — Konfigurations-Export enthielt Geheimnisse im Klartext

**Handlungsbedarf, falls Sie die Konfiguration jemals exportiert haben:** Die Ausschlussliste des Exports deckte nur vier Geheimnisse ab. Nicht ausgeschlossen waren unter anderem das Passwort der S/MIME-Schlüssel, das Sitzungsgeheimnis, SMTP-Zugangsdaten und der Lizenzschlüssel. Bereits erzeugte Export-Dateien enthalten diese Werte im Klartext — bitte löschen oder wie ein Passwort behandeln.

Weiter behoben:
- Zugangsdaten der 2025 ausgebauten CA-Direktanbindung (Sectigo, SwissSign) blieben in `settings.json` stehen, ohne dass Code sie las oder eine Oberfläche sie löschen konnte. Sie werden beim Start entfernt.
- Geheimnisse werden nicht mehr an die Seitenvorlagen durchgereicht.

## v1.7.38 — 2026-07-26 — Wiederherstellung: Pfadprüfung verschärft

Beim Einspielen einer Sicherung prüfte das Gateway die Zielpfade mit einem Zeichenkettenvergleich. Ein Eintrag wie `data/../data-fremd/x` löst zu einem Pfad auf, der denselben Anfang hat, aber außerhalb des Datenverzeichnisses liegt — er wäre durchgekommen. In der ausgelieferten Verzeichnisaufteilung nicht ausnutzbar, da unterhalb von `/app/` kein sicherheitsrelevanter Pfad mit „data" beginnt; die Prüfung vergleicht jetzt trotzdem Pfadbestandteile statt Zeichen.

Die Update-Prüfung wurde zusammengeführt und funktioniert jetzt auch bei nicht öffentlich erreichbaren Repositorys: Die Fernversion kommt dann aus einer lokalen Datei statt aus der GitHub-API.

## v1.7.36 — 2026-07-26 — S/MIME-Privatschlüssel waren zu weit lesbar

**Betrifft alle Installationen vor dieser Fassung.** Die privaten Schlüssel der S/MIME-Zertifikate (`data/smime/…/key.pem`) sowie die ACME-Kontoschlüssel lagen mit Leseberechtigung für alle Konten des Systems statt nur für den Dienstbenutzer. Gleiches galt für das Prüfprotokoll und die Zustimmungsdatenbank.

**Es ist nichts zu tun:** Beim Start korrigiert das Gateway die Rechte bestehender Dateien automatisch. Neue Dateien werden von vornherein eng gesetzt.

Einordnung: Lesbar waren die Schlüssel für andere lokale Konten auf demselben System, nicht über das Netz. Wer das Datenverzeichnis auf einem Mehrbenutzersystem betreibt oder Sicherungen an Dritte weitergegeben hat, sollte eine Neuausstellung erwägen.

Beim Einspielen einer Sicherung wurden die Rechte zuvor wieder gelockert — auch das ist behoben. Zusätzlich weist die Oberfläche jetzt aus, wenn „Private Keys verschlüsseln" angehakt, aber kein Passwort gesetzt ist: In dem Fall werden die Schlüssel unverschlüsselt abgelegt.

## v1.7.35 — 2026-07-26 — Gemeinsame Frontend-Bausteine

Elf handgeschriebene HTML-Maskierungsfunktionen mit elf verschiedenen Namen sind durch eine gemeinsame ersetzt (`app/webui/static/common.js`, auf jeder Seite geladen). Die alten Fassungen unterschieden sich: Die meisten maskierten Apostrophe nicht, eine vergaß spitze Klammern — die gemeinsame ist strikt sicherer.

Neu ist außerdem eine automatische Prüfung auf auseinandergelaufene Umsetzungen derselben Sache: handgeschriebene Maskierungen, atomares Schreiben ohne Rechtevergabe, Abweichungen zwischen Dateien, die inhaltsgleich sein müssen. Sie fand beim ersten Lauf einen weiteren Fall zu weit gesetzter Dateirechte.

## v1.7.33 — 2026-07-26 — Stripe-Testmodus wird angezeigt

- Ein Warnbanner an der Karte „Automatische Aufladung", solange der Hub mit Stripe-Testschlüsseln arbeitet: kein echtes Geld, echte Karten werden abgewiesen, samt den zu verwendenden Testkartennummern. Vorher fiel der Modus erst im Stripe-Checkout auf — und beim Umschalten auf Live hätte man geraten, welcher Modus gerade gilt.
- Quelle ist `stripe_test_mode` aus `/api/billing/auto` (Hub v0.24.29); das Feld war dort bis dahin toter Code.
- Farben aus der freigegebenen Palette (`#fffbeb`/`#fde68a`/`#92400e`), alle drei bereits in `dark-mode.css` abgedeckt — kein neuer Ton nötig, `darkcheck.py` ohne Lücke.

## v1.7.32 — 2026-07-26 — Automatische Guthaben-Aufladung: Bedienoberfläche

Gegenstück zu Hub v0.24.28. Betrag wählen, Karte bei Stripe hinterlegen, fertig — reicht das Guthaben später nicht, wird vor der Bestellung automatisch nachgeladen.

- Der Einrichtungsvorgang **bucht sofort ab** (siehe Hub-Changelog zur Begründung). Die Oberfläche sagt das jetzt auch: Schaltfläche „Aufladen & Automatik einrichten" statt „Zahlungsmittel hinterlegen", Hinweistext darunter und eine Rückfrage mit dem konkreten Betrag vor der Weiterleitung zu Stripe. Die alte Beschriftung hätte eine Belastung verschwiegen.
- Der gewählte Betrag wird an den Hub übergeben (`amount_cents` durch `autoTopupSetup()` → `/api/hub/billing/auto/setup` → `hub_client` → Hub).
- Die Zusage „nicht verbrauchtes Guthaben erstatten wir jederzeit auf Verlangen" steht direkt am Zahlungsmittel, nicht nur im Vertragstext.

**Dark Mode, Regel 2 eingehalten** (CLAUDE.md): `_autoMsg()` setzte die Textfarbe per `style.color`. Das ist genau der Fehler, den die Regel verhindern soll — der Browser normalisiert zu `rgb()`, die Attribut-Selektoren greifen nicht mehr, und `#dc2626` auf dunklem Grund ist schlecht lesbar. Jetzt `data-state="ok|err"` am Element, Farben für beide Modi in `dark-mode.css`. `tools/darkcheck.py` läuft für Gateway und Hub ohne Lücke durch.

## v1.7.30 — 2026-07-26 — Wettbewerber-Nennungen aus Code und Doku entfernt

- Zwei Stellen nannten Mitbewerber als Beleg dafür, dass die SMTP-Envelope/Header-Trennung der übliche Weg ist (`app/smtp_submit.py`, ein CHANGELOG-Eintrag von v1.5.57). Inhaltlich waren es Belegzitate für ein Standardverfahren, keine Übernahmen — die Trennung von `RCPT TO` und Kopfzeilen ist RFC 5321 §3.3 und der Mechanismus, auf dem BCC beruht.
- Trotzdem entfernt: Die technische Begründung steht jetzt auf der Norm statt auf fremden Produktnamen. Sie ist damit sogar tragfähiger, weil sie nicht von der Doku Dritter abhängt.
- Arbeitsverzeichnis von Gateway und Hub sowie die lokale CLAUDE.md sind frei von solchen Nennungen.
- **Nicht angetastet**: zwei Commit-Nachrichten von 2026-06-15 und 2026-07-07. Siehe Begründung im Chat — eine Historie-Umschreibung wäre unverhältnismäßig.

## v1.7.29 — 2026-07-26 — Erstattung von Restguthaben: ausdrückliche Zusage

- Die Erstattung stand bisher nur in Ziffer **12.6** — also im Abschnitt „Laufzeit und Beendigung". Sie las sich damit als Erstattung *bei Vertragsende*, obwohl sie jederzeit gelten soll.
- **Neue Ziffer 10.7** im Abschnitt Vergütung, wo das Prepaid-Verfahren geregelt ist: nicht verbrauchtes Guthaben wird auf Verlangen **jederzeit vollständig** erstattet — ohne Kündigung, ohne Begründung, ohne Frist. Erstattung auf das genutzte Zahlungsmittel oder ein benanntes Konto.
- Ziffer 12.6 verweist jetzt darauf, statt eine eigene, engere Regel aufzustellen.
- Dieselbe Zusage in der **Preisliste** (Abschnitt Zahlungsweise) und in den **CA-Bedingungen** (`terms.py` Ziffer 4) ergänzt — dort, wo über Geld entschieden wird, nicht nur im Vertragstext.
- Hintergrund: nimmt der geplanten Mindestaufladung die Hürde. Wer 25 € vorlegt, um ein Zertifikat zu testen, weiß, dass der Rest nicht gebunden ist.
- DE und EN angeglichen, Querverweise geprüft (0 ungültig), Dokumenten-Synchronität bestätigt.

## v1.7.28 — 2026-07-26 — Fix: „Verifizierte Domains" erschien ohne Anbindung

- Beim Anbindungs-Gate (v1.7.24/1.7.26) erfasste diesen Abschnitt nicht: Bedingungen und Rechnungsantrag waren gekoppelt, die Domänen-Box nicht.
- Zweite Ursache: `certLoadCatalog()` steigt bei fehlender Anbindung früh aus (`if (!d.registered …) return;`). Dadurch behielt `_DOMAIN_VALIDATION_NEEDED` den konservativen Startwert `true` — die Box wäre selbst dann erschienen, wenn ausschließlich mailbox-validierte Anbieter freigeschaltet sind.
- `_applyDomainBoxVisibility()` prüft jetzt beide Bedingungen.
- Bewusst **nicht** gesperrt: die DigiCert-Direktanbindung. Sie richtet sich an Kunden mit eigenem CertCentral-Konto und läuft absichtlich am Hub vorbei.

## v1.7.27 — 2026-07-26 — Domänenverifizierung nur noch, wo der Anbieter sie braucht

- Die Box „Verifizierte Domains" erschien unabhängig davon, welche Zertifizierungsstelle genutzt wird. Bei mailbox-validierten CAs (Certum) ist der DNS-Eintrag jedoch reine Reibung — dort verifiziert die CA das Postfach selbst per Bestätigungsmail.
- Die Box blendet sich jetzt aus, wenn **kein freigeschalteter** Anbieter eine Domänenprüfung verlangt (Katalogfeld `validation`, Hub v0.24.25). Lokal abgewählte Anbieter zählen nicht mit.
- Der Hinweistext behauptete pauschal „eine bestätigte E-Mail allein reicht dafür nicht aus" — das stimmt für Certum nicht mehr. Er benennt jetzt konkret die Anbieter, die den Nachweis verlangen.
- Verbindlich ist ohnehin das Hub-Gate pro Bestellung; die Oberfläche spiegelt das nur.
- Gegen sechs Szenarien geprüft: nur Certum → keine Prüfung; gemischt → Prüfung; SwissSign lokal abgewählt → keine Prüfung; Anbieter ohne Feld → Prüfung (konservativ).

## v1.7.26 — 2026-07-26 — Rechnungsantrag erst nach bestehender Anbindung

- Gleiches Problem wie bei den Zertifikats-Nutzungsbedingungen (v1.7.24): Das Antragsformular für den Rechnungskauf war auch ohne Hub-Anbindung ausfüllbar. `hub_client.cert_request_invoice()` bricht mit „Nicht registriert" ab — der Nutzer hätte Firma, Anschrift, USt-IdNr. und Ansprechpartner eingegeben und wäre erst beim Absenden gescheitert.
- **Verschärfend**: Gate B hätte dabei die **Zustimmung zu den Zahlungsbedingungen aufgezeichnet**, bevor der Antrag fehlschlägt — Zustimmung gespeichert, Antrag weg.
- **Systematisch nachgezogen**: alle 14 `hub_client`-Funktionen mit Anbindungs-Voraussetzung den Schaltflächen zugeordnet und die Absicherung geprüft. Ergebnis: Domänenverifizierung und Guthaben-Aufladung hängen bereits hinter dem Terms-Gate, Abrechnungsdaten und Abbestellung sind nur in Zuständen sichtbar, die eine Anbindung voraussetzen. Der **Lizenzkauf war bereits gesperrt** — das war der etablierte Umgang, der bei den beiden anderen Stellen fehlte.

## v1.7.25 — 2026-07-26 — CA-Nutzungsbedingungen: Umbruch korrigiert

- Die Bedingungen für den Zertifikatsbezug hatten dasselbe Problem wie zuvor die Rechtsdokumente: Der Quelltext in `terms.py` ist hart auf ~76 Zeichen umbrochen, `white-space:pre-wrap` übernahm diese Umbrüche wörtlich, und auf schmalen Schirmen kam der Viewport-Umbruch obendrauf.
- Die Begründung aus v1.7.15 („Klartext, dort ist pre-wrap richtig") trug nicht — die Textart ist unerheblich, entscheidend ist die harte Umbruchbreite in der Quelle.
- **`_reflowPlain()`**: fügt Absätze zusammen und erkennt dabei die Besonderheit dieses Textes — nummerierte Überschriften („1. Leistungsbeschreibung") stehen **ohne** Leerzeile über ihrem Absatz und dürfen nicht hineingezogen werden. Der Kopfblock wird in Titel und gedämpfte Versionszeile getrennt.
- Gegen den echten Text geprüft: 8 Überschriften, 9 Absätze, Fließtext durchgehend.

## v1.7.24 — 2026-07-26 — Zertifikatsbezug: Schritt 1 erst nach bestehender Anbindung

- **Problem**: Die Schaltfläche „Nutzungsbedingungen akzeptieren" war auch ohne Hub-Anbindung bedienbar. Der Nutzer konnte den Dialog vollständig durchlaufen, das Häkchen setzen und den Text bestätigen — erst der Klick lief dann in „Nicht registriert (Anbindung fehlt)" aus `hub_client.cert_accept_terms()`.
- **Fix**: Schritt 1 wird bei fehlender Anbindung gesperrt und zeigt stattdessen den Hinweis „Erst nach dem Herstellen der Anbindung verfügbar" — dasselbe Muster, mit dem Schritt 2 bereits auf Schritt 1 wartet.
- Neue Template-Variable `_HUB_REGISTERED` (aus dem bereits vorhandenen `hub_registered`), bewusst am Anfang des Skriptblocks deklariert statt in der Mitte, damit die Reihenfolge bei künftigen Umstellungen nicht kippt.
- Die Absicherung im Backend bleibt unverändert bestehen; die Oberfläche bremst jetzt nur früher.

## v1.7.23 — 2026-07-26 — Dark Mode: Kontrast messbar angehoben

- **Befund**: Die Flächen lagen fast übereinander. Gemessen (WCAG-Kontrastverhältnis benachbarter Flächen): Karte gegen Eingabefeld **1,00:1** — identische Farbe, das Feld war nur am Rahmen erkennbar. Karte gegen sekundären Button **1,06:1**, Karte gegen Rahmen **1,24:1**. Einzig der blaue Primärbutton lag mit 3,25:1 im grünen Bereich.
- **Ursache**: Im sehr dunklen Bereich ist der Kontrastabstand stark gestaucht — zwei Flächen bei 5 % Helligkeit unterscheiden sich rechnerisch kaum, egal wie verschieden die Hex-Werte aussehen.
- **Vorgehen**: Kandidatenfarben durchgerechnet statt geschätzt; Rahmen als Haupthebel erkannt, da Flächen-gegen-Fläche im Dunklen kaum über 2:1 zu bringen ist, ohne auszuwaschen.
- **Neue Staffelung**: Eingabefeld `#0e1119` (bewusst dunkler als die Karte, eingesenkt) · Karte `#1c2030` · Kopfleiste `#262b3a` · Button sekundär `#394159` · Rahmen `#495166` · Rahmen stark `#5a6480`
- **Ergebnis**: Karte gegen Rahmen **1,24 → 2,04:1**, Eingabefeld gegen Rahmen **3,21:1**, Karte gegen sekundären Button **1,06 → 1,60:1**. Textkontraste bleiben zwischen 6:1 und 15:1.
- Kopfleisten (`.step-header`, `.user-hdr`) bewusst eine Stufe unter den Buttons, damit die Rangfolge Karte → Kopfleiste → Bedienelement erhalten bleibt.

## v1.7.22 — 2026-07-25 — Fix: *kursiv* wurde als Sternchen angezeigt

- Die Markdown-Renderer beherrschten nur `**fett**`. Einfache Sternchen blieben als Text stehen — sichtbar u.a. bei „*Azure Communication Services*", „*Monatliche Zahlung:*" und **jeder** Versionsfußzeile. Insgesamt 22 Stellen über alle Dokumente.
- Kursiv-Ersetzung in **allen drei** Renderern ergänzt (`legal_docs.py` im Hub, `_mdInline` in `settings_connect.html`, `_dpaInline` in `advanced.html`) — jeweils **nach** der Fett-Ersetzung, sodass keine `**` mehr übrig sind und einzelne `*` eindeutig zuzuordnen sind.
- Gegen alle Dokumente geprüft: 0 verbleibende Sternchen, Fettungen unverändert. Eckfälle getestet, u.a. gemischt fett/kursiv und Auszeichnung über einen harten Zeilenumbruch hinweg (die Renderer fügen Absatzzeilen vor der Auszeichnung zusammen, daher unkritisch).

## v1.7.21 — 2026-07-25 — Hosting-Angaben verifiziert statt vermutet

- Die Datenschutzerklärung und der AVV beschrieben die Erreichbarkeit des Hub bisher als „Veröffentlichungsdienst der Microsoft Ireland" — eine **Ableitung**, die nicht zutraf.
- Per Antwort-Header belegt: `x-ms-proxy-service-name: proxy-appproxy-DWC-FRA03P-3` → **Microsoft Entra Application Proxy**, Rechenzentrum Frankfurt.
- Beide Dokumente nennen den Dienst jetzt beim Namen und halten die EU-Lokation fest. Das stützt zugleich Ziffer 8.1 des AVV („keine Drittlandverarbeitung"), die vorher auf einer Annahme beruhte.
- ACS bleibt als E-Mail-Dienst gesetzt (bestätigt) — der Absatz ist damit final.

## v1.7.20 — 2026-07-25 — AVV-Zustimmungsdialog (Gate C) in der Oberfläche

- Der Diagnosepaket-Upload lief bisher in den 403 aus v1.7.19, ohne Weg zum Abschluss des Vertrags. Jetzt öffnet sich analog zu Gate A/B ein Dialog: AVV-Text, Pflicht-Häkchen, „Abschließen & Senden" — danach läuft der Upload automatisch weiter.
- `supportUpload()` in `advanced.html` heißt jetzt `_doSupportUpload()` und wird durch `_gatedSupportUpload()` ersetzt (dasselbe Überschreibungsmuster wie bei `hubConnect`/`certRequestInvoice`).
- Der Dialog nennt im Kopf ausdrücklich, was im Paket steckt (Mail-Protokoll der letzten sieben Tage mit Absender, Empfänger, Betreff) — der Kunde soll wissen, wofür er unterschreibt.
- **Dokumentenliste** unter „Rechtliche Dokumente" um AVV (zustimmungspflichtig) und Datenschutzerklärung (informativ) ergänzt.
- Der Markdown-Renderer ist in `advanced.html` dupliziert, weil beide Templates keine gemeinsame JS-Datei haben; im Code vermerkt, dass er bei einer dritten Verwendung nach `static/legal.js` gehört. Gegen den echten AVV geprüft: 47 Absätze, 14 Überschriften, 1 Tabelle, keine Markdown-Reste.

## v1.7.19 — 2026-07-25 — Auftragsverarbeitungsvertrag + Gate auf Diagnosepaket-Upload

- **Neu**: `legal/de/auftragsverarbeitung-v1.0.md` + englische Fassung — AVV nach Art. 28 DSGVO, bewusst **eng auf Diagnosepakete begrenzt**. Der laufende Gateway-Betrieb ist ausdrücklich ausgenommen (dort besteht keine Auftragsverarbeitung), ebenso die Daten, die der Anbieter als eigener Verantwortlicher verarbeitet.
- Enthält alle Pflichtangaben aus Art. 28 Abs. 3: Gegenstand, Art, Zweck und Dauer (90 Tage), Datenarten und Betroffenenkategorien, Weisungsbindung, Vertraulichkeit, TOMs nach Art. 32, Unterauftragsverarbeiter mit 30-Tage-Widerspruchsrecht, Drittlandtransfer, Löschung, Unterstützungspflichten inkl. 24-Stunden-Meldefrist, Nachweise und Audits.
- **Gate C** (`POST /api/support/upload`): Upload wird mit HTTP 403 abgewiesen, solange der AVV nicht geschlossen ist. Begründung im Code: Art. 28 Abs. 3 verlangt, dass die Verarbeitung durch einen Vertrag **geregelt ist** — er muss also vor der ersten Übermittlung stehen, nicht danach.
- Registriert mit echter Zustimmungspflicht (anders als Preisliste und Datenschutzerklärung, die reine Informationen sind).

## v1.7.18 — 2026-07-25 — Kündigungsfristen entfallen: Kündigung bis zum Ablauf genügt

- Bisher: monatliche Lizenzen mit **7 Tagen** Frist zum Monatsende, Jahreslizenzen mit **30 Tagen** zum Laufzeitende. Beides kundenunfreundlich — wer den Termin um einen Tag verpasst, zahlt eine weitere Periode.
- Neu (Ziffer 6.10): **keine Frist**. Maßgeblich ist allein, dass die Kündigung vor Ablauf zugeht — monatlich bis zum letzten Tag des Monats, jährlich bis zum letzten Tag der Laufzeit.
- Preisliste-Spalte „Kündigung" entsprechend angepasst (DE + EN), Formulierung in beiden Sprachfassungen der Nutzungsbedingungen angeglichen.
- Ziffer 6.11 (vorzeitige Kündigung bei Jahresvorauszahlung mit anteiliger Erstattung) und Ziffer 12.2 (Kündigung des Hub-Vertrags selbst, 30 Tage) bleiben unverändert — betreffen andere Sachverhalte.
- Querverweise und Dokumenten-Synchronität nachgeprüft: 0 Abweichungen.

## v1.7.17 — 2026-07-25 — Eigene Produkt-Datenschutzerklärung statt Blog-Anhang

- **Neu**: `legal/de/produkt-datenschutz-v1.0.md` + englische Fassung — eigenständige Erklärung nach Art. 13/14 DSGVO für Gateway und Hub, mit Verantwortlichem, Rollenabgrenzung, allen fünf Verarbeitungen (Anbindung, Zertifikatsbestellung, Lizenzerwerb, Rechnungskauf, Diagnosepakete), Empfängerübersicht, Speicherfristen und Betroffenenrechten.
- **Warum getrennt vom Blog**: verschiedene Adressaten (Websitebesucher vs. gewerbliche Kunden) und vor allem verschiedene Änderungszyklen — der Produktteil änderte sich allein heute viermal, der Blogteil ist stabil. Änderungen erfordern jetzt kein manuelles Nachziehen in WordPress mehr.
- **Kein Consent-Dokument**: registriert mit `no_consent_required` — eine Datenschutzerklärung ist eine Information, keine Willenserklärung. Sie erscheint in der Dokumentenliste, taucht aber in keinem Gate auf.
- **Verweise umgebogen**: Hub-NB 4.6 und Zahlungsbedingungen 2.5 zeigen statt auf die Blog-URL jetzt auf `https://sighub.zarenko.net/datenschutz` (DE + EN).
- **`tools/legal-sync-check.py`**: vergleicht die Prüfsummen der Gateway- und Hub-Kopien, `--fix` gleicht an. Verhindert, dass die doppelt vorgehaltenen Dateien auseinanderlaufen.

## v1.7.16 — 2026-07-25 — Fix: Kontrast im Dark Mode + Rohtext beim zweiten Öffnen

Zwei Folgefehler aus v1.7.15:

- **Kontrast**: `_setMarkdown()` setzte `el.style.whiteSpace` — dadurch normalisiert der Browser das gesamte `style`-Attribut zu `rgb(…)`, und der Dark-Mode-Selektor für `color:#334155` griff nicht mehr. Der Fließtext blieb dunkelgrau auf dunklem Grund. Das ist exakt der Fall, den CLAUDE.md als **Regel 2** beschreibt — selbst hineingelaufen.
  → `white-space` und Textfarbe stehen jetzt in der Klasse `.legal-view` (Umschaltung über `.md`), kein JS-Style mehr. Dark-Mode-Regeln für Fließtext, Überschriften und Fettung ergänzt.
- **Rohtext beim zweiten Öffnen**: Die Cache-Pfade in `_hcTab()` und `_invOpen()` setzten `txt.textContent = …text` und umgingen damit den Renderer. Betroffen war nicht nur „Abbrechen und erneut verbinden", sondern **jeder** Zugriff auf ein bereits geladenes Dokument — auch das Zurückwechseln auf den ersten Tab. Beide Pfade nutzen jetzt `_setMarkdown()`.

## v1.7.15 — 2026-07-25 — Rechtsdokumente werden als Markdown gerendert statt roh angezeigt

- **Bug**: Die Consent-Dialoge zeigten den Markdown-Quelltext mit `white-space:pre-wrap`. Die Dateien sind auf ~76 Zeichen hart umbrochen — auf schmalen Bildschirmen kam der Viewport-Umbruch dazu, wodurch Zeilen scheinbar willkürlich mitten im Satz brachen. Zusätzlich waren `**`-Auszeichnungen als Text sichtbar.
- **Neu**: `_mdToHtml()` in `settings_connect.html` — fügt hart umbrochene Absätze wieder zusammen und rendert Überschriften, Fettung, Listen, Trennlinien, Tabellen (Preisliste) und Links. HTML wird vor der Auszeichnung escaped.
- Getrennte Behandlung: `_setMarkdown()` für die vier Rechtsdokumente, `_setPlain()` für die CA-Bedingungen vom Hub — die kommen als Fließtext, dort bleibt `pre-wrap` richtig.
- Links bekommen `color:#0369a1` aus der freigegebenen Palette; ohne Angabe griffe das Browser-Standardblau, das im Dark Mode schlecht lesbar ist (eine globale `a`-Regel existiert nicht).
- Gegen die echten Dokumente geprüft: 89 Absätze, 15 Überschriften, 5 Listen (Hub-NB) und 5 korrekt erkannte Tabellen (Preisliste), keine übrig gebliebenen Markdown-Zeichen, `darkcheck` weiterhin auf 0.

## v1.7.14 — 2026-07-25 — Zahlungsbedingungen: Verzug mit Ablauf der 14-Tage-Frist

- Ziffer 5.3 nannte bisher 30 Tage (§ 286 Abs. 3 BGB), obwohl Ziffer 5.1 eine Zahlungsfrist von 14 Tagen setzt — Verzug trat dadurch 16 Tage später ein als nötig.
- Neu: Verzug **mit Ablauf der Zahlungsfrist nach Ziffer 5.1, ohne Mahnung** (§ 286 Abs. 2 Nr. 2 BGB — Frist ab Rechnungszugang kalendermäßig berechenbar). § 286 Abs. 3 BGB bleibt als gesetzlicher Auffangtatbestand unberührt.
- Folgefristen geprüft und weiterhin stimmig: Sperrung ankündbar ab Tag 29 (Ziffer 6.2), Zertifikatswiderruf ab Tag 75 (Ziffer 6.4) — Reihenfolge Sperrung vor Widerruf bleibt gewahrt. DE + EN angeglichen.

## v1.7.13 — 2026-07-25 — Rechtliche Dokumente: vollständiger Konsistenz-Audit

Systematische Prüfung aller vier Dokumente (DE + EN) gegen den Code, gegeneinander und in sich. Drei echte Defekte gefunden und behoben:

- **Ziffer 4.1 war unvollständig**, gibt sich aber als abschließende Aufzählung: `register()` sendet zusätzlich den **Kundennamen** (`HUB_CUSTOMER_NAME`) und ein einmaliges Claim-Token. Beide ergänzt.
- **Ziffer 4.2 verschwieg zwei Übermittlungen**: `license/purchase` sendet Mandanten-Kennung, -Domain und die **Zahl zu lizenzierender Postfächer**; `cert/billing` sendet Firma, Rechnungsanschrift, USt-IdNr., Ansprechpartner und Website. Beides ergänzt; Zertifikatsbestellung und Support-Upload konkret benannt statt „erforderliche Daten".
- **Ziffer 4.3 stand im Widerspruch zum Lizenzkauf**: „keine Postfachzählungen" las sich absolut, obwohl beim Lizenzerwerb eine Zahl übermittelt wird. Neu formuliert: keine *selbsttätige* Übermittlung, keine *Messung* der Nutzung; jede Übermittlung nach 4.2 setzt eine Kundenhandlung voraus. Die Zahl beim Lizenzkauf ist ausdrücklich der bestellte Umfang, keine gemessene Nutzung.
- **Lizenzergänzung 6.2/6.3** wiederholte den Fehler aus Hub-Ziffer 6.8 (v1.7.12): „Nachweis erfolgt über die Hub-Anbindung, Selbstauskunft nicht erforderlich" — die Anbindung überträgt aber keine Nutzungszahl. Getrennt in lizenzierten Umfang (Hub/Lizenzschlüssel) und tatsächliche Nutzung (jährliche Selbstauskunft), abgestimmt auf Hub-Ziffer 6.8.

Geprüft und in Ordnung: Preisliste-Arithmetik (alle sechs Beispielzeilen und das Erstattungsbeispiel nachgerechnet), Freigrenze 100 = `FAIR_USE_LIMIT`, Kündigungsfristen und Mindestabnahme dokumentübergreifend, Haftungsgrenzen, alle Querverweise (0 ungültig), DE/EN-Strukturparität aller vier Paare.

## v1.7.12 — 2026-07-25 — Fix (rechtlich): Ziffer 6.8 widersprach dem Telemetrie-Ausschluss

- **Widerspruch**: Ziffer 4.3 sagt zu, dass **keine Postfachzählungen** übermittelt werden — Ziffer 6.8 berief sich aber auf „den **übermittelten Zählwert**" bei bestehender Hub-Anbindung.
- **Ursache**: 6.8 war ein Querverweis auf die alte Ziffer 4.1, die beim Telemetrie-Umbau (v1.7.3) ersetzt wurde. Beim Umschreiben von Abschnitt 4 wurden die Verweise darauf nicht mitgeprüft.
- **Code-Realität geprüft**: Weder `hub_client.py` noch ein anderes Modul sendet eine Postfachzahl an den Hub. Die einzige Stelle, an der dem Betreiber eine Zahl zugänglich wird, ist `analysis.py` im Hub — und die liest aus einem Diagnosepaket, das der Kunde **selbst** hochlädt (bereits von Ziffer 4.2 gedeckt). Ziffer 4.3 war also korrekt, 6.8 war falsch.
- **Neu**: keine automatisierte Erhebung; jährliche Selbstauskunft gilt für alle Kunden gleich (unabhängig von der Anbindung); freiwillig eingereichte Unterlagen dürfen ausgewertet werden. DE und EN angeglichen.
- ⚠️ Der Dokumenten-Hash ändert sich dadurch — bereits erteilte Zustimmungen zu diesem Dokument werden ungültig (so gewollt, `has_valid_consent` prüft Version **und** Prüfsumme). Aktuell ohne Folgen: keine erteilte Zustimmung, keine Kunden am Hub.

## v1.7.11 — 2026-07-25 — Fix: Schritt-Badges schnitten längere Beschriftungen ab

- **Bug**: `.step-badge` war ein fester 28×28-Kreis (`width`/`height` + `border-radius:50%`), wurde aber quer durch Setup, Erweitert, Debug und Backup mit Wörtern befüllt — „KEY VAULT", „Security", „Logging", „S/MIME", „WATCHER", „Support". Der Text quoll aus dem Kreis; als Notbehelf stand an vielen Stellen inline `font-size:10px`, was ihn nur kleiner, nicht passend machte.
- **Fix** (eine Regel, wirkt auf alle ~30 Vorkommen): `min-width:28px` statt `width`, dazu `padding:0 9px`, `box-sizing:border-box`, `border-radius:14px` (= halbe Höhe) und `white-space:nowrap`. Kurzer Inhalt („1", „↩") ergibt weiterhin einen exakten Kreis, längerer eine mitwachsende Pille — dasselbe Muster, das der Hub mit `.badge` bereits nutzt.
- Systematisch geprüft: keine weiteren Elemente mit fester Breite und mehrzeichigem Inhalt in Templates oder Stylesheets beider Anwendungen (`.hub-nav-toggle span` ist der Hamburger-Balken, kein Badge)

## v1.7.10 — 2026-07-25 — Dark Mode: verbindliche Regeln + Prüfwerkzeug

- **`CLAUDE.md`**: neuer Abschnitt „UI-Farben & Dark Mode — VERBINDLICH" mit der aus `dark-mode.css` extrahierten Farbpalette (Hintergrund/Text/Rahmen je Zweck) und drei bindenden Regeln. Damit entfällt das wiederholte Herleiten bei jeder UI-Änderung.
- **`tools/darkcheck.py`**: prüft Templates gegen die Dark-Mode-Abdeckung, Exit 1 bei echter Lücke. Berücksichtigt zwei Fallstricke: CSS `*=` matcht Teilstrings (`#fff` deckt `#ffffff`), und Farben in `<style>`-Blöcken sind keine Inline-Styles. Erkennt zusätzlich per JS gesetzte Farben, die von Attribut-Selektoren grundsätzlich nicht erreicht werden.
- **`settings.html`**: Admin-Autovervollständigung von JS-Styling auf CSS-Klasse `.admin-suggest-item` umgestellt — `:hover` in CSS ersetzt die beiden JS-Listener und ist dark-mode-fähig
- Beide Anwendungen laufen jetzt ohne unerwartete Befunde durch die Prüfung

## v1.7.9 — 2026-07-25 — Dark Mode: neue Karten/Banner nachgezogen

- Die in v1.7.0–v1.7.7 ergänzten Elemente hatten fest verdrahtete helle Farben und leuchteten im Dark Mode auf:
  - Willkommens-Banner (Dashboard): `#eff6ff` — war in **7 Templates** verwendet und generell ungedeckt
  - Setup-Abschluss-Banner: `#ecfdf5` / Rahmen `#a7f3d0` / Text `#065f46`
  - Fußleisten der Consent-Modals: `#fafaf9`
- **Fair-Use-Badge**: wird per `style.cssText` gesetzt → der Browser normalisiert zu `rgb()`, `[style*]`-Selektoren greifen dort **nicht**. Gelöst über neues `data-fu-state` (exceeded/licensed/community) + ID-Regeln; Fortschrittsbalken-Spur bekam `id="fu-track"`
- **Hub**: Certum-Infobox auf im Hub-Dark-Mode abgedeckte Farben umgestellt (`#eff6ff` / `#e2e8f0` / `#334155`) statt eigener ungedeckter Töne
- **Prüfskript** entwickelt, das alle Templates gegen die Dark-Mode-Abdeckung abgleicht (berücksichtigt CSS-Teilstring-Matching von `*=`). Ergebnis Gateway: nur noch der per ID gelöste Badge und `smime_selfservice.html` (eigenständige Seite ohne Dark Mode) offen

## v1.7.8 — 2026-07-25 — Fix: settings.json verlor dauerhaft die 600-Rechte

- **Bug**: `settings.json` (enthält `CLIENT_SECRET`) und `settings.bak` lagen mit `644` für alle Systembenutzer lesbar vor — entgegen der dokumentierten Vorgabe `600`.
- **Ursache**: `settings_store._save()` schreibt atomar über `tmp → rename`. `rename()` übernimmt die Rechte der **Quelldatei**, die frisch mit umask-Default (meist 644) entsteht. Jeder manuelle `chmod 600` wurde damit bei der nächsten Einstellungsänderung stillschweigend zurückgesetzt.
- **Fix**: `tmp.chmod(0o600)` **vor** dem `replace()`, zusätzlich `chmod 600` auf `settings.bak`
- Verifiziert: `_save()` gegen eine Kopie mit real geladenem `_data` ausgeführt → `settings.json` und `settings.bak` behalten `600`

## v1.7.7 — 2026-07-25 — Fix: Fair-Use-Zähler meldete Postfächer ohne jede Aktivierung

- **Bug**: Bei leerer `MAILBOX_CONFIG` fiel `license.enabled_mailbox_count()` auf die EXO-Gesamtzahl zurück („leer = alle") und zeigte z.B. 20/100 an, obwohl **kein einziges** Postfach aktiviert war. In großen Tenants hätte das eine Fair-Use-**Überschreitung** gemeldet und Kunden grundlos zum Lizenzkauf gedrängt.
- **Ursache**: Widerspruch zum tatsächlichen Laufzeitverhalten. `handler.py:636` bricht bei leerer `MAILBOX_CONFIG` ab und reicht **alle** Mails unverändert durch („Empty MAILBOX_CONFIG → nothing is processed"). Leer heißt also *nichts* wird verarbeitet, nicht *alles*.
- **Fix**: `enabled_mailbox_count()` zählt ausschließlich Einträge mit `sig` oder `smime` — leere Config ergibt 0. Der EXO-Fallback entfällt.
- `settings_store.py`: irreführenden Kommentar „empty = all mailboxes processed" korrigiert
- Geprüft gegen Eckfälle: leer, nur sig, nur smime, explizit deaktiviert, gemischt, kaputter Eintrag

## v1.7.6 — 2026-07-25 — Setup-Wizard: Hinweis auf fehlenden Abschluss-Klick

- **Problem**: Ein vollständig konfiguriertes Gateway, bei dem „Setup als abgeschlossen markieren" nie geklickt wurde, landet über `/` dauerhaft wieder im Wizard (`app.py` Dashboard-Route) — ohne erkennbaren Grund. Der Abschluss-Knopf steht ganz unten beim Test-Mail-Schritt und wird leicht übersehen.
- **`app.py`**: neues Kontextfeld `core_config_done` für den Wizard (TENANT_ID + CLIENT_ID + TENANT_DOMAIN + CLIENT_SECRET gesetzt, Env-Overrides berücksichtigt)
- **`setup.html`**: grüner Hinweis-Banner ganz oben, wenn Kernkonfiguration steht aber `SETUP_COMPLETE` fehlt — erklärt die Rückleitung und bietet „Setup abschließen" direkt an
- Banner verschwindet nach dem Abschluss; erscheint nicht bei unvollständiger Konfiguration

## v1.7.5 — 2026-07-25 — Fix: Button-Leisten brechen auf schmalen Bildschirmen um

- **`style.css`**: `.actions` bekommt `flex-wrap: wrap` — vierte Schaltfläche („Status prüfen" in Anbindung & Lizenzen) lief auf dem Smartphone aus der Karte heraus statt umzubrechen
- Wirkt global für alle 48 `.actions`-Leisten in 13 Templates; Umbruch greift nur, wenn der Platz nicht reicht

## v1.7.4 — 2026-07-25 — CA-Bedingungen-Consent vor Zertifikatsbestellung

- **`smime.html`**: `startAutoEnroll()` prüft, ob das gewählte Hub-Backend eine `terms_url` hat; wenn ja, erscheint ein Modal mit Link zu den CA-Bedingungen und Pflicht-Checkbox vor der Bestellung
- **`_showCaTermsModal()`**: neue JS-Funktion — Overlay mit CA-Name, `terms_url`-Link, Checkbox, Abbrechen/Bestellen; löst Promise mit `true`/`false`
- **`hub_client.cert_order()`**: neuer Parameter `ca_terms_accepted_at` (ISO-UTC-Timestamp), wird im Request-Body mitgeschickt
- **`ca_backends/base.py` + Unterklassen**: `initiate_renewal()` nimmt jetzt `extra: dict | None = None` entgegen
- **`ca_backends/hub_provider.py`**: liest `ca_terms_accepted_at` aus `extra`, reicht es an `cert_order()` weiter
- **`app.py /api/smime/renewal/initiate`**: liest optionalen JSON-Body, übergibt ihn als `extra` an `backend.initiate_renewal()`
- **`ca_backends/registry.py`**: `terms_url` aus Hub-Katalog in `list_backends()` mitgeliefert → landet in `_BACKEND_CAPS` im Browser

## v1.7.3 — 2026-07-25 — Consent-Receipt-Übermittlung an den Hub bei Registrierung

- **`legal_consent.get_consent_receipts_for_hub()`**: liefert strukturierte Zustimmungsnachweise für hub_connect-Dokumente (doc_id, version, SHA-256-Hash, accepted_at)
- **`hub_client.register()`**: sendet `consent_receipts`-Array zusammen mit `tenant_domain` und `gateway_version` im Registrierungs-Payload an den Hub
- **Nutzungsbedingungen Abschnitt 4** (DE + EN): präzisiert — einmalige Übermittlung bei Anbindung mit exakter Feldliste; Telemetrie-Ausschluss explizit dokumentiert (Ziffer 4.3/4.3)

## v1.7.2 — 2026-07-25 — Fair-Use-Zähler + Raum-/Geräte-Postfächer in Postfach-Übersicht

- **Postfach-Typen**: `Get-EXOMailbox` liefert jetzt auch `RoomMailbox` + `EquipmentMailbox`; Typ-Badges (Shared/Raum/Gerät) in der E-Mail-Spalte
- **Raum-/Geräte-Postfächer**: controls (Sig, S/MIME, Policy, Vorlagen, Banner, Add-in) deaktiviert; Zeile auf 70 % Deckkraft gedimmt; „zählt nicht zur Lizenz"-Hinweis
- **Fair-Use-Zähler-Widget**: Fortschrittsbalken + N/Limit-Anzeige + Badge (Community Edition / Lizenziert / Limit überschritten) oberhalb der Tabelle; zeigt immer den aktuellen EXO-Stand
- `setAllVisible()`: überspringt deaktivierte (Raum/Gerät-)Checkboxen
- Backend (line 1661): überspringt Einträge mit sig=False & smime=False — d.h. Raum-/Geräte-Postfächer werden nie in MAILBOX_CONFIG gespeichert

## v1.7.0 — 2026-07-24 — Legal/Consent: Nutzungsbedingungen, Erstinstallations-Banner, Anbindung & Lizenzen

- **Rechtliche Dokumente** (`legal/de/` + `legal/en/`): Hub-Nutzungsbedingungen, Lizenzbedingungen-Ergänzung, Zahlungsbedingungen Rechnungskauf, Preisliste (v1.0, 24.07.2026)
- **`legal_consent.py`**: SQLite-Consent-Modul (append-only), SHA-256-Prüfsummen-Bindung, semantische Versionsprüfung
- **Gate A** (`POST /api/hub/register`): blockiert Hub-Verbindung bis Hub-NB + Lizenzbedingungen akzeptiert
- **Gate B** (`POST /api/hub/cert/request-invoice`): blockiert Rechnungsantrag bis Zahlungsbedingungen akzeptiert
- **Consent-Modals**: zweistufiger Consent-Dialog für Gate A (Tab-Ansicht), einstufig für Gate B; Akzeptieren-Schaltfläche erst nach Ankreuzen aktiv
- **API-Routen**: `GET /api/legal/doc/{id}`, `GET /api/legal/status`, `POST /api/legal/consent`, `POST /api/welcome/dismiss`
- **Erstinstallations-Banner**: dismissbarer Info-Banner auf dem Dashboard (blau, mit Lizenzmodell-Hinweis und Link zu Anbindung & Lizenzen); setzt `WELCOME_DISMISSED`-Flag
- **Nav**: „Anbindung" → „Anbindung & Lizenzen" (Sub-Tab in Einstellungen)
- **Legal-Sektion** in Anbindung & Lizenzen: zeigt alle Dokumente mit Zustimmungsstatus, Datum und Lese-Button
- **Dockerfile**: `COPY legal/ /app/legal/` — Dokumente ins Image gebacken

## v1.6.40 — 2026-07-22 — S/MIME Auto-Renew: eigene Checkbox, Nächste-Erneuerung-Datum, Preisangabe

- Neues `auto_renew`-Feld in `CA_USER_CONFIG` (separat von `notify_user`)
- Scheduler: `auto_renew=True` löst automatische Erneuerung aus; `notify_user=True` sendet E-Mail-Benachrichtigung — beide unabhängig steuerbar. Bestehende Configs mit `notify_user=True` erhalten Backwards-Compatibility (auto_renew fällt auf notify_user-Wert zurück)
- UI (S/MIME-Seite → Lifecycle-Einstellungen): neue "Automatisch erneuern"-Checkbox, sichtbar nur bei auto-fähigen Backends
- Für Hub-Provider-Backends: Preishinweis ca. X,XX EUR/Zert. direkt an der Checkbox
- Nächste-Erneuerung-Datum (Zertifikatsablauf − 30 Tage) wird unter der Checkbox angezeigt, wenn aktiviert

## v1.6.39 — 2026-07-22 — Neue Signatur-Templates: Blog-Banner (blau, orange, Text)

- `Blog-Banner.html`: blauer Infokasten mit Link zu blog.zarenko.net
- `Blog-Banner-Orange.html`: orange Variante desselben Banners
- `Blog-Banner-Text.html`: Text-Variante mit RSS-Badge

## v1.6.37 — 2026-07-21 — Dark-Mode: Vollständiger Audit, alle Lücken geschlossen

Systematischer Audit aller 15 Templates und style.css gegen dark-mode.css:

- **S/MIME-User-Cards zu hell (Hauptursache):** `.user-hdr` hatte `background:#f8fafc` in
  style.css — kein Attribut-Selektor greift auf Klassen-Regeln. Neues Dark-Mode-Pendant.
- **Pool-Modal Tab-Buttons (Dashboard):** `el.style.cssText` normalisiert Hex zu `rgb()` —
  Attribut-Selektoren greifen nicht. Fix: `data-pool-active`-Attribut + CSS-Regel;
  aktiver Tab jetzt blauer Akzent (`#2563eb`), inaktiver Tab `#1e2230`.
- **Notif/Admin-Dropdown (Einstellungen):** `createElement + style.cssText` ebenfalls
  CSSOM-normalisiert → innere Divs blieben hell. Fix: ID-basierte CSS-Selektoren
  für Dropdown-Kinder inkl. Hover-Zustand.

Technische Erkenntnis dokumentiert: CSSOM-normalisierte Inline-Styles (js: `el.style.cssText`)
versus statische HTML-Attribute — Attribut-Selektoren funktionieren NUR bei letzteren.

## v1.6.35 — 2026-07-20 — Dark-Mode: S/MIME-Seite Vorschau-Box + Logo-Preview

- Vorschau-Box (Betreff-Vorschau) von Inline-`background:#f8fafc` auf `.info-box`-Klasse umgestellt — zuverlässig dunkel im Dark-Mode.
- Portal-Logo-Vorschau: `background:#fff` aus Inline-Style in `.portal-logo-preview`-Klasse ausgelagert; im Dark-Mode transparent (Logo bleibt sichtbar, kein weißer Kasten).

## v1.6.34 — 2026-07-20 — Hub-Katalog: Admin-Seite erzwingt immer frischen Fetch

- `/api/cert/catalog` (Admin, Anbindung-Tab) ruft `hub_catalog.refresh(force=True)` auf — Hub-Änderungen (z.B. Anbieter abwählen) sind sofort sichtbar ohne auf den 10-Minuten-Cache warten zu müssen.

## v1.6.33 — 2026-07-20 — Anbindung: Inline-Stile → CSS-Klassen (Dark-Mode-Fix)

Fragile Attribut-Selektoren (`[style*="background:#f8fafc"]`) durch echte Klassen ersetzt:
- Neue Klassen `.info-box`, `.conn-badge`/`.conn-ok`/`.conn-wait`, `.dlg-card` in style.css
- Dunkle Entsprechungen in dark-mode.css (`[data-theme="dark"] .info-box` etc.)
- settings_connect.html: alle 7 Subbox-Divs auf `.info-box` umgestellt,
  `<style>`-Block entfernt (Klassen jetzt global in style.css)
- Kein Attribut-Selektor mehr für Hintergründe auf der Anbindung-Seite

---

## v1.6.32 — 2026-07-20 — CSS-Konsolidierung: Bugfixes + Duplikat-Bereinigung

Ergebnis der UI-Konsistenz-Analyse:
- **Bug**: `.btn.danger` in style.css ergänzt (war nicht definiert → graue Buttons)
- **Bug**: `.btn.danger` Dark-Mode-Regel ergänzt
- `.pw-wrap` / `.pw-eye` aus 3 Templates (login, settings, settings_smime) entfernt,
  einmalig in style.css definiert — waren dreifach identisch kopiert
- `input[type="url"]` in globale Formular-Regel aufgenommen (hatte Browser-Defaultstyling)
- Tote Regel `.adv-section` aus dark-mode.css entfernt

---

## v1.6.31 — 2026-07-20 — Dark Mode: finaler Vollständigkeits-Audit (alle Templates)

Exhaustiver Abgleich aller 16 Template-Dateien (standalone außen vor) gegen dark-mode.css.
Fehlende Regeln nachgetragen — dieser Commit schließt alle bekannten Lücken:
- `color:#e74c3c`, `color:#ef4444` → Rot (abgelaufene Zertifikate, dashboard+smime)
- `color:#0f172a` → fast-Schwarz (modal-title in debug.html)
- `border:1px solid #cbd5e1`, `border:1px solid #ccc` → helle Rahmen (Inputs/Buttons)
- `border-left:3px solid #e2e8f0` → Changelog-Einträge (backup.html)
- `border-right:1px solid #e2e8f0` → Panel-Trenner (debug.html)
- `border-bottom:1px solid #f0f4f8`, `#f1f5f9` → Tabellen-Trennlinien (smime+debug)
- `#maintenance-status-text` → ID-Regel für JS-gesetzten Farbwert (CSSOM normalisiert
  `#57534e` zu `rgb()` → Attribut-Selektor greift nicht, ID+!important schlägt inline)

---

## v1.6.30 — 2026-07-20 — Dark Mode: color:#dc2626 (Rot) ergänzt

`color:#dc2626` in dark-mode.css fehlte — betroffen: Fehlertext im Lizenz-Status
(„Hinterlegter Schlüssel ungültig") auf der Anbindung-Seite.

---

## v1.6.29 — 2026-07-20 — Dark Mode: vollständiger Audit + konsolidierte CSS

Vollständiger Einmal-Durchlauf aller Templates (advanced, backup, dashboard,
setup, settings_connect/general/signature/smime, mailboxes, base).
dark-mode.css neu geschrieben — keine Duplikate, alle Lücken geschlossen:
- Neu: `color:#222`, `#1f2937`, `#0078d4` (Link-Blau)
- Neu: `border-bottom:#f5f4f3`, `#f5f5f5`, `#edf0f4`, `#d4d0cc`; `border:#bfdbfe`, `#fcd34d`
- Neu: `.nav-planned-badge`-Klasse
- Konsolidiert: alle bisherigen Regeln ohne Duplikate zusammengefasst

## v1.6.28 — 2026-07-20 — Dark Mode: weiße Cards in Anbindung

- `.settings-card` und `.wizard-step` (beide class-basiert mit `background:#fff`) jetzt explizit dunkel (`#1a1e2a`, Rahmen `#2a2d3e`).
- `background:#f8fafc` (Slate-50, Sub-Sections in Anbindung) ebenfalls abgedeckt.

## v1.6.26 — 2026-07-20 — Dark Mode: fehlende Farben auf Erweitert + Settings-Seiten

- Neu abgedeckt: `color:#57534e` + `#475569` (Stone/Slate-Grautöne, häufig in advanced.html als Erklärungstexte)
- `color:#bbb` (helles Grau als sekundärer Text)
- `color:#9a3412` + `#c2410c` (Dunkelorange/Rostbraun → `#fb923c`)
- `border:1px solid #e7e5e4` (Stone-Rahmen, auch JS-injiziert in Warteschlangen-Tabelle)
- `background:#fff` (weiße Modals, Selects, Info-Boxen → `#1a1e2a`)

## v1.6.25 — 2026-07-20 — App-Pool wiederhergestellt; App-Proxy-Texte entfernt; Dark-Mode Erklärungstexte

- **Korrektur v1.6.24**: App-Pool-Feature (mehrere App-Registrierungen für Skalierung) versehentlich entfernt — vollständig wiederhergestellt in `setup.html` (Step + JS-Funktionen) und `dashboard.html` (Graph-App-Pool-Karte + Pool-Detailfunktionen + `loadSys`-Block).
- **App-Proxy-Texte**: Referenzen auf „Azure Application Proxy" aus Add-in-Step (Einrichtung) entfernt/neutralisiert — Proxy-Hinweis im Plattform-Text, „App Proxy"-Formulierung in SSO-Statusmeldungen.
- **Dark Mode**: Klassen-basierte Erklärungstexte jetzt korrekt umgefärbt — `.hint`, `.step-body p`, `.step-body ul`, `label`, `h3`, `.stat-label`, `details summary`, `.settings-card p/li`. Vorher waren diese #666-Grautöne auf dunklem Hintergrund kaum lesbar.

## v1.6.24 — 2026-07-20 — App-Pool entfernt (Einrichtung + Übersicht)

- **Einrichtung**: Step „App-Pool konfigurieren (optional)" inkl. aller zugehörigen JS-Funktionen entfernt (`updatePoolRecommendation`, `loadPoolStatus`, `startPoolAppLogin`, `submitPoolAppUrl`).
- **Übersicht**: „Graph App-Pool"-Karte und Pool-Status-Ladeblock aus `loadSys` entfernt. Pool-Detailfunktionen (`openPoolModal`, `_poolRender24hBars`, `showPoolTab`, `showPoolDayDrill`) entfernt. Modal bleibt als generisches Info-Modal für die In-Flight-Tile (`openInFlightInfo`).

## v1.6.23 — 2026-07-20 — Einrichtung: Migrations-Card Done-State + Entra-Hintergrund

- **Migrations-Card**: `↩`-Badge links, Buttons rechts; Klick auf „Ohne Backup starten" → Card wechselt in Done-State (grüner linker Rand, „Erledigt"-Badge, Titel zeigt gewählte Option). Backup-Erfolg setzt ebenfalls Done-State und hält Panel offen um Erfolgsmeldung anzuzeigen.
- **Dark Theme Entra-Karten-Hintergrund**: `#f5f3ff` und `#fafafe` ergänzt → nicht mehr weiß im Dark Mode.

## v1.6.22 — 2026-07-20 — Einrichtung: Migrations-Panel als wizard-step + „Ohne Backup starten"

- Migrations-Hinweis-Box (`migration-hint`) auf `.wizard-step`-Stil umgestellt — gleiche Optik wie alle anderen Cards auf der Einrichtungsseite (Step-Header, weiße Card, grauer Header-Bereich).
- Neuer Button **„Ohne Backup starten"** blendet die Box aus (für Neuinstallationen ohne Migration).
- Button **„Backup wiederherstellen"** bleibt rechts daneben und öffnet weiterhin den Restore-Bereich.

## v1.6.21 — 2026-07-20 — Dark Theme: Übersicht + Einrichtung Kontrast

- **Setup-Wizard step-status Badges** (class-basiert, ohne Inline-Style): `.done` (dunkelgrün), `.pending` (dunkel-amber), `.waiting` (dunkelgrau) — waren im Dark Mode grell hell.
- **Dashboard sys-tiles**: `.sys-tile` Hintergrund + `.sys-val/.sys-label/.sys-sub` Textfarben (class-basiert) jetzt korrekt dunkel.
- **Inline-Textfarben** ergänzt: `#1c1917`, `#44403c` (near-black → hellgrau), `#a8a29e`, `#aaa` (→ gedimmteres Grau), `#333`, `#27ae60`/`#16a34a` (dunkelgrün → hellgrün), `#d97706` (amber).

## v1.6.20 — 2026-07-20 — Dark Theme: Tabellen-Trennlinien (Postfächer)

- `table tr/th/td` border-color mit `!important` auf `#2a2d3e` gesetzt — JS-generierte Zeilen (`tr.style.borderBottom = …`) normalisieren Hex zu `rgb(…)`, Attribut-Selektoren griffen nicht; allgemeiner Selektor löst das.

## v1.6.19 — 2026-07-20 — Dark Theme: Navigationsleiste + Trennlinien

- **Nav-Bar**: `#0078d4` → `#0e1c2e` (dunkles Navy) im Dark Mode; Mobile-Dropdown folgt.
- **Trennlinien** (`.settings-row`, `.step-header`): `#e2e8f0`/`#f0f0f0` → `#2a2d3e` — kein Weiß mehr zwischen den Einstellungszeilen.
- **Setup-Step-Badge-Kreis**: `#0078d4` → `#1e4060` (gedimmt).
- **Log-Status-Badges**: `.log-status.live`/`.connecting` dark overrides ergänzt.
- **Blau-Akzentfarbe** (`#4e9de8` → `#5b9bd5`): Card-Überschriften, Stat-Werte, Sub-Nav-Aktiv-Farbe, Input-Focus-Ring — weniger grell.

## v1.6.18 — 2026-07-20 — Dark Theme: vollständige Abdeckung semantischer Farben

- **92 neue CSS-Regeln** in `dark-mode.css` — alle hellen Inline-Hintergründe, die bisher im Dark Mode weiß/hell blieben, werden nun korrekt überschrieben.
- **Klassen-Overrides**: `.conn-ok` (grüner Badge → dunkles Grün) und `.conn-wait` (gelber Badge → dunkles Gelb) erstmals im Dark Mode korrekt.
- **17 fehlende Inline-Background-Farben** ergänzt (grün: `#f0fdf4`, `#dcfce7`; blau: `#f0f9ff`, `#e0f2fe`, `#dbeafe`, `#f0f4ff`; lila: `#ede9fe`, `#f3e8ff`; rot: `#fef2f2`; gelb/creme: `#fffbeb`, `#fefce8`, `#fef9c3`, `#fef3e2`, `#fff7ed`, `#fef9f0`; grau: `#f0f0f0`, `#fcfcfc`).
- **Semantische Rahmenfarben**: Grün (`#bbf7d0`, `#d1fae5`), Blau (`#bae6fd`, `#c7d7ff`), Rot (`#fca5a5`, `#fecaca`), Orange (`#fed7aa`, `#fde68a`, `#fde047`), Lila (`#c4b5fd`, `#ddd6fe`).
- **Inline-Textfarben**: Dunkelgrün (`#166534`, `#15803d` → `#4ade80`), Dunkelrot (`#991b1b` → `#fca5a5`), Dunkelblau (`#1e40af`, `#0369a1`, `#0284c7`), Orange (`#e67e22`), Lila (`#7c3aed`, `#6366f1`).
- Betroffen: `settings_connect.html` (Zertifikatsbezug-Karte, Rechnungsstellung, Lizenz kaufen), `backup.html` (Im Backup enthalten / Nicht enthalten, dynamische Boxen), `setup.html`, `advanced.html`, `debug.html`, `smime.html`, `dashboard.html`.

## v1.6.17 — 2026-07-19 — UI: Restore-Button im ersten Setup-Schritt (P7)

- **Einrichtung-Seite**: Aufklappbare Box „Du migrierst dieses Gateway? → Backup wiederherstellen" direkt vor Step 1 eingefügt (collapsed by default, per Button-Klick aufklappbar).
- File-Upload + Restore-Button (gleiche API `/api/backup/restore` wie Update&Backup-Seite), eigene JS-Funktionen (`toggleSetupRestorePanel`, `setupRestoreConfirm`, `setupRestore`, `setupRestartNow`) mit namespaced Element-IDs (`setup-restore-*`).
- Nach erfolgreichem Restore: Inline-Erfolgsmeldung + „Jetzt neu starten"-Button (ruft `/api/restart`), kein Page-Reload nötig.
- Schliesst die Lücke in der Migrations-Anleitung in `backup.html` (dort stand: „Wiederherstellung wird bereits im ersten Setup-Schritt angeboten").

## v1.6.16 — 2026-07-19 — UI: Erweiterte Einstellungen per Rubrik einklappbar (P5)

- **4 Settings-Seiten** bekommen je eine „Erweiterte Einstellungen anzeigen"-Checkbox in der Kartenüberschrift (Default: eingeklappt, Zustand in localStorage persistiert).
- **Signatur**: Loop-Detection-Header, Signaturbilder einbetten, Client-Signaturen entfernen (+ Slider), Rein interne Mails signieren, NoSig-Trigger, Benutzer-Overrides-Tabelle → eingeblendet per Toggle.
- **S/MIME**: Betreff-Tag-Stacking, Inbound-Strip, NoDigSig- und Verschlüsselungs-Trigger, Portal-OTP/Aufbewahrung/Branding/Logo, Key-Vault-Modus, Private-Keys-Sektion → eingeblendet per Toggle.
- **Allgemein** (Benachrichtigungen): Warnschwellen-Sektion (cert-warn-days, le-renew-days) → eingeblendet per Toggle.
- **Anbindung**: DigiCert-Direktanbindung-Karte → Karte bleibt sichtbar, Inhalt per Toggle aufklappbar.
- Kein Backend-Eingriff. Alle `data-adv`-Blöcke sind reines HTML; `_initAdv`/`_toggleAdv` ≤ 12 Zeilen JS pro Seite.

## v1.6.15 — 2026-07-19 — feat: Interne Gruppen + Benutzerdefinierte Richtlinien (P6)

- **Interne Gruppen** (`INTERNAL_GROUPS` in settings.json): benannte Mengen von Postfach-Config-Keys (ExchangeGuid); verwaltbar über neue UI-Sektion in Postfächer → Richtlinien-Tab mit Mitglieder-Modal.
- **Benutzerdefinierte Richtlinien** (`CUSTOM_POLICIES`): geordnete Regelliste, Bedingung = Interne Gruppe → Vorlage für Slot (Standardsignatur/Minimalsignatur/Banner); first-match-wins pro Slot, höhere Priorität als Standard-Richtlinien; MVP-Scope: nur Gruppen-Bedingung.
- **Backend**: `mailbox_match.match_sender_key()` neu (gibt MAILBOX_CONFIG-Schlüssel zurück); handler.py wendet Custom Policies vor Standard-Richtlinien an; 4 neue API-Endpunkte (`GET/POST /api/settings/internal-groups`, `GET/POST /api/settings/custom-policies`); mailboxes-API liefert jetzt `config_key`-Feld pro Postfach.
- Stubs in `mailboxes.html` scharfgeschaltet: Gruppen-Tabelle + Mitglieder-Modal + Richtlinien-Tabelle vollständig interaktiv. Alte „Demnächst"-Sperre entfernt.

## v1.6.14 — 2026-07-19 — Debug/Erweitert-Split: link-lose Debug-Seite

- Die bisherige „Erweitert"-Seite liegt jetzt unter `/advanced` (Route + alle Nav-Links + Dashboard-Deeplinks umgestellt).
- Neue **link-lose Debug-Seite** unter `/debug` (bewusst NICHT im Menü, nur per URL erreichbar; mit Warnbanner „nur für Support"). Verschoben: Selbsttest Mail-Processor, Postfach-Health Rohdaten, Exchange Header Observatory, ACME Account Key zurücksetzen, ACME HTTP-Proxy.
- Geteilte Alert-Helfer (`showAlert`/`hideAlert`) nach `base.html` gehoben, damit die auf „Erweitert" verbliebene Neustart-Sektion sie behält; die Reply-Methoden-JS (`acmeMethodLoad`/`acmeSetMethod`) bewusst bei ihrer Sektion auf „Erweitert" belassen. Split adversarial verifiziert (Sektionsverteilung, Div-/Script-Balance, Jinja-Compile, Cross-Dependency-Analyse).

## v1.6.13 — 2026-07-19 — Bugfix: Key-Vault-Modus-Anzeige bei kv+backup

- Postfach-Health „kv_sign": Status wird jetzt nach dem Schlüssel-Ort des DEFAULT-Signatur-Slots bestimmt (neue Funktion `smime_store.default_key_location`). Ursache: `_has_local_key` fiel über `get_signing_paths` auf beliebige *andere* Slots zurück — ein Postfach im Modus kv+backup (Schlüssel in Key Vault, lokales `key.pem.bak`) wurde fälschlich als „Lokaler Schlüssel — nicht in Key Vault" gemeldet, sobald in irgendeinem anderen Slot noch eine lokale `key.pem` lag. Jetzt korrekt „Sign API erreichbar (Key Vault + lokales Backup)". Nur der Default-Slot (der tatsächlich signiert) zählt.

## v1.6.12 — 2026-07-19 — UI-Überarbeitung Phase 1 (Quick Wins)

- Dashboard: „Certs harvested" → „Zertifikate gesammelt" (auch in der Statistik-Mail).
- Key-Vault-Kostentext vom Dashboard in die AKV-Sektion unter Einstellungen → S/MIME verschoben.
- Verbindung: „Darf Zertifikate beziehen" → „Zertifikatsbezug aktiviert" (Text + Badge).
- Postfächer: Buttons „Postfächer laden"/„Status aktualisieren" kompakter (btn-sm).
- Signatur: „Selbsterstellte Client-Signaturen entfernen" als (experimentell) markiert + Warnhinweis „auf eigene Gefahr, Feature in Entwicklung".
- Backup/Migration: „(azure-vm-setup.ps1 ausführen)" entfernt; Hinweis ergänzt, dass die Ersteinrichtung begonnen werden muss (Restore im ersten Setup-Schritt).
- Lizenzkauf: Eingabe ist jetzt die Netto-Zahl der zu kaufenden Lizenzen (über die 100 Fair-Use hinaus) statt der Gesamt-Postfachzahl — Backend-Vertrag unverändert (UI rechnet +100).


## v1.6.9 — 2026-07-15 — feat: DigiCert-Direktanbindung — Kunden können ihr eigenes CertCentral-Konto nutzen

Bewusste Ausnahme zur Hub-only-Regel (v1.5.125), Entscheidung 2026-07-15:
Kunden sollen die Wahl haben — wer sich selbst kümmern will, nutzt sein
EIGENES CertCentral-Konto (Abrechnung direkt mit DigiCert); wer es einfach
will, geht über den Hub (hub:digicert). Transparent nebeneinander.

- digicert_client.py: Gateway-seitiger CertCentral-Client (Spiegel der
  Hub-Implementierung): order (secure_email_mailbox, profile/balance),
  collect (Status + pem_noroot-Download), test (/user/me), domain_setup/
  domain_check (Prevalidierung im EIGENEN Konto, TXT am Apex).
- ca_backends/digicert_direct.py: neues statisches Backend
  "digicert_direct" (auto-renew; not-ready bis API-Key hinterlegt);
  pro Postfach im S/MIME-Tab wählbar.
- hub_orders: Records tragen jetzt source (hub | digicert_direct);
  poll_all() fragt Direkt-Orders bei DigiCert statt beim Hub ab —
  gleiche Schlüssel-Persistenz, gleicher 15-min-Scheduler.
- Anbindung-Tab: neue Karte "DigiCert-Direktanbindung" (API-Key maskiert,
  Org-ID, Laufzeit, Zahlungsart, Verbindungstest) inkl. Domain-
  Prevalidierungs-Helfer (Domain anlegen → Apex-TXT anzeigen → prüfen).
- settings_store: DIGICERT_*-Defaults (DEFAULTS-Whitelist).

Verifiziert im Container: Registry/not-ready, Order-Body per httpx-Mock
(payment/validity/org/Header), Poller-Dispatch mit Beweis, dass der Hub
für Direkt-Orders NIE kontaktiert wird, Key-Import + Datei-Cleanup.
Live-Test gegen echtes CertCentral-Konto steht aus.

---

## v1.6.8 — 2026-07-14 — feat: Domain-Verifikation zeigt CA-Prevalidierungs-Records mit an

Gegenstück zu Hub v0.19.0 (kombinierter Domain-Flow): Liefert der Hub bei
/api/cert/domain/request zusätzliche DNS-Records (additional_records[], z.B.
DigiCert-DCV-TXT am Domain-Apex), zeigt die Anbindungs-Seite jetzt beide
TXT-Einträge nummeriert in einem Schritt an ("Hub-Verifikation" +
"CA-Prevalidierung", mit Copy-Buttons und Hinweis). Beim Prüfen wird der
digicert-Status der Hub-Antwort mit ausgegeben (hub_client.cert_domain_verify
reichte das Feld bisher nicht durch). Ohne DigiCert-Konfig am Hub bleibt
alles unverändert einspaltig.

---

## v1.6.7 — 2026-07-13 — fix: _FONT_FAMILY_RE konnte Nachrichtentext verschlucken (kritisch)

Nachtest von v1.6.6 deckte auf: Bei leerem `font-family:` im style-Attribut
lief `_FONT_FAMILY_RE` (`[^;]+;`) über das Attribut-Ende hinaus bis zum
Semikolon der nächsten HTML-Entity (z.B. `&uuml;` in „Verfügung") — und
ersetzte dabei den halben Nachrichtentext durch `font-family:Calibri…`.
Die echte Kunden-Mail blieb nur intakt, weil Lexware UTF-8 direkt kodiert
(kein `;` im Textbereich). Fix: Wertezeichen auf `[^;<>"]` eingeschränkt
(Match kann Attributgrenzen nicht mehr überlaufen), Leer-Fall läuft jetzt
VOR dem Wert-Regex, `_EMPTY_FONT_FAMILY_RE` mit `(?<![\w-])` verankert
(matcht nicht mehr das Ende von `mso-…-font-family`). Verifiziert mit
4 Unit-Fällen + echtem Kunden-Mail-Body durch die komplette Pipeline.

---

## v1.6.6 — 2026-07-13 — fix: Lexware-Schrift auf Calibri 11pt auch bei leerer font-family (v1.6.6)

`_fix_lexware_font` griff bisher nicht bei der neueren Lexware-Belegversand-Vorlage:
Dort ist `font-family:` im `<td class="mcnTextContent">` leer (kein Wert, kein Semikolon),
die tatsächliche Schrift kam aus dem CSS-`<style>`-Block (`Helvetica 16px`).
`_FONT_FAMILY_RE` (erfordert `[^;]+`) und `_FONT_SIZE_RE` (nur `pt`) matchten beide nicht.
Fix: neues `_EMPTY_FONT_FAMILY_RE` setzt bei leerem `font-family:` direkt
`font-family:Calibri,sans-serif; font-size:11.0pt` als Inline-Style (überschreibt CSS-Klasse).
`_FONT_SIZE_RE` erkennt jetzt auch `px`, `em` und `rem`-Einheiten.

---

## v1.6.4 — 2026-07-13 — fix: Lexware `<center>`-Tags werden jetzt korrekt auf linksbündig korrigiert

`_fix_lexware_centering` (mail_processor.py) behandelte bisher nur
`<div align=center>` — neuere Lexware-Vorlagen (z.B. RE202607-0060 an einen Kunden)
wickeln den gesamten Body in `<center>…</center>` statt in `<div>`.
Neues Regex `_CENTER_TAG_RE` ersetzt `<center>` → `<div>` / `</center>` → `</div>`,
sodass der Inhalt linksbündig bleibt. Auch `_EMPTY_P_BEFORE_CENTER_DIV_RE`
erkennt jetzt beide Varianten (lookahead auf `<center>` ergänzt).

---

## v1.6.3 — 2026-07-12 — docs: x64/ARM64-Multi-Arch im README (nativer Selbstbau)

README.md + README.de.md: Abschnitt "Unterstützte Architekturen" im
Schnellstart — Image baut nativ auf amd64 (x64) und arm64, `compose up --build`
erkennt die Host-Arch automatisch; Warnhinweis, nicht per QEMU cross-zu-bauen
(pwsh/.NET-SIGABRT). Für On-Prem-x64-Selbsthoster.

---

## v1.6.2 — 2026-07-12 — docs: x64-Support bestätigt + Cross-Build-Fallstrick dokumentiert

Geprüft, ob das Gateway auf x86_64 (amd64) läuft — JA, nativ. Der Dockerfile
ist bereits arch-aware (python:3.11-slim multi-arch, PowerShell per
dpkg-Arch-Erkennung, alle Python-Deps mit x86_64-Wheels). Emulierter
amd64-Testbau (QEMU auf ARM-Raspi): ALLE Layer bauen sauber inkl.
PowerShell-x64-Binary — nur das AUSFÜHREN von pwsh beim Modul-Install kippt
mit SIGABRT (Exit 134), bekannte QEMU/.NET-Emulationsschwäche, KEIN x64-Bug.
Konsequenz: Multi-Arch-Images nur NATIV bauen (Hardware/Runner je Arch), nicht
cross via Emulation. Fallstrick als ARCH-HINWEIS im Dockerfile dokumentiert.
On-Prem-x64-Selbsthoster: `docker compose up -d --build` auf x64 baut nativ,
keine Änderung nötig.

---

## v1.6.1 — 2026-07-12 — feat: Rechnungsantrag mit Abrechnungsdaten + Webseite

Der "Rechnungsstellung beantragen"-Bereich (Einstellungen → Anbindung) ist
jetzt ein Formular: Firma/Rechtsform*, Rechnungsadresse*, USt-IdNr,
Ansprechpartner*, Webseite (* Pflicht). Die Daten werden mit dem Antrag an
den Hub übermittelt und dort automatisch eingetragen — der Admin sieht den
Antrag im Hub-Dashboard und genehmigt per Klick (danach wechselt der
Abrechnungsmodus automatisch auf Rechnung). Webseite-Feld auch im
Abrechnungsdaten-Block (nach Genehmigung editierbar).
Gegenstück: Hub v0.16.0.

---

## v1.6.0 — 2026-07-11 — Release: Portal, Hub-CA-Katalog, Lizenzen, Downgrade

Meilenstein-Release seit v1.5.0. Sammelt die Arbeit dieser Iteration:
- **Secure Message Portal**: verschlüsselte Zustellung für Empfänger ohne
  S/MIME-Cert (AES-256-GCM, Schlüssel im URL-Fragment), E-Mail-OTP wie
  Microsoft OME, Antworten mit Anhängen + zero-knowledge-Historie, Corporate
  Branding (Logo/Firmenname), Admin-Verwaltung mit Widerruf.
- **CA-Bezug über den Hub**: Direktanbindung (Sectigo/SwissSign) entfernt;
  Anbieter + Preise kommen dynamisch aus dem Hub-Katalog, pro GW lokal
  abwählbar; Order-Polling mit lokaler Schlüssel-Persistenz.
- **Fair-Use-Lizenzen**: ab 100 aktivierten Postfächern Hinweis; Offline-
  Prüfung (Ed25519, Tenant-gebunden); Kauf/Verlängerung übers Hub-Konto,
  Ablauf-Erinnerungen; 1-Jahr-Laufzeit.
- **Abrechnung**: Netto-Preise mit MwSt.-Vermerk, Brutto-Guthaben/-Abbuchung,
  USt.-Satz pro Kunde (Reverse Charge/Ausland), Ledger-CSV-Export.
- **Betrieb**: Log-Zeitfilter + [mail:…]-Trace-IDs, Scanner-Lärm gedämpft,
  NDR via Graph, Dark-Theme-Kontrast, What's-new drift-immun.
- **Update/Downgrade**: Release-Kanal mit gezielter Versionswahl inkl.
  Rollback auf ältere Releases (Button "Downgrade auf vX"; Einstellungen
  bleiben erhalten).

---

## v1.5.135 — 2026-07-11 — feat: Katalog-Abwahl + Dark-Theme-Boxen + What's-new drift-immun

(Versionssprung 133->135 gleicht den Changelog wieder an die VERSION-Datei an —
der Hand-Nummerierungs-Drift war Ursache des leeren "What's new".)
- **Katalog-Anbieter lokal abwaehlbar** (Einstellungen -> Anbindung): Aktiv-Spalte
  mit Checkbox pro Zertifizierungsstelle; abgewaehlte erscheinen NICHT mehr in
  der Backend-Auswahl pro Postfach (Setting CATALOG_PROVIDERS_DISABLED;
  hub_catalog.enabled() filtert, cached() zeigt fuer die Tabelle weiter alle).
  Bereits zugeordnete Postfaecher bleiben unberuehrt.
- **Dark Theme**: verschachtelte Info-Boxen (background:#f8fafc/#fff …) jetzt
  EINGESENKT (#14171f, dunkler als die Card) statt aufhellend — behebt die zu
  helle Anbindung-Seite; Signatur-Vorschau bleibt bewusst weiss.
- **What's new drift-immun**: zeigt die obersten K Changelog-Eintraege
  (K = Versions-Distanz) statt Nummern zu matchen — unabhaengig vom
  Nummerierungs-Drift zwischen Changelog und VERSION-Datei.

---

## v1.5.133 — 2026-07-11 — fix: Dark Theme — Kontrast-Überarbeitung

- color-scheme: dark → der Browser rendert native Widgets dunkel; behebt die
  helle Options-Liste unter dunklen Dropdowns (Haupt-Kontrastproblem) sowie
  Datepicker und Scrollbalken
- Input-Abdeckung erweitert (date, datetime-local, time, search, file),
  select option explizit, disabled-Zustände gedimmt statt unlesbar
- Inline-Style-Überschreibungen per Attribut-Selektor: die ~250 inline
  gesetzten Hell-Farben (color:#555/#888 …, background:#f8fafc …,
  border #e2e8f0 …) werden zentral auf Dunkel-Äquivalente gemappt — ohne
  ein Template anzufassen. Signatur-Vorschau (background:#fff) bewusst
  ausgenommen: sie muss auf Weiß rendern wie beim Empfänger
- Warn-Flächen (#fef3c7) und Badge-Pillen (#e2e8f0) dunkel; kv-Tabellen
- Hub: gleiche Fixes (color-scheme, option, Inline-Overrides) in base.html

---

## v1.5.132 — 2026-07-11 — feat: Anbieter-Katalog auf der Anbindung-Seite sichtbar

Vervollständigt die dynamische Katalog-Anzeige (Teil 1 der ursprünglichen
Anforderung): Der Zertifikatsbezug-Abschnitt unter Einstellungen → Anbindung
zeigt jetzt die verfügbaren Zertifizierungsstellen als Tabelle (Anbieter,
Beschreibung, Laufzeit, Preis netto zzgl. MwSt.) — live vom Hub
(GET /api/cert/catalog, refresht hub_catalog). Box erscheint nur bei
registrierter Anbindung mit nicht-leerem Katalog. Die Auswahl selbst bleibt
pro Postfach im S/MIME-Tab.

---

## v1.5.131 — 2026-07-11 — feat: Log-Zeitfilter + Mail-Trace-IDs + Scanner-Lärm gedämpft

- Protokoll-Suche: Von/Bis-Zeitfilter (datetime-local); mit Zeitraum darf der
  Suchbegriff leer sein. Zeilen ohne Zeitstempel (Tracebacks) erben die
  Entscheidung der letzten gestempelten Zeile.
- Mail-Trace-IDs: Jede SMTP-Transaktion bekommt "[mail:xxxxxxxx]" als Prefix
  auf ALLEN Log-Zeilen (mail_trace.py: contextvar + logging.Filter auf den
  Root-Handlern — kein einziger Log-Aufruf musste angefasst werden; analog zu
  den ACME-Flow-IDs, asyncio-Task-isoliert für parallele Transaktionen).
  Anker-Zeile mit from/to/subject/mid verknüpft Adress-Suche → Trace-ID;
  Suche nach der ID liefert das komplette Bild einer Nachricht.
- aiosmtpd "mail.log" auf WARNING: Internet-Scanner (AUTH-Brute-Force auf :25,
  z.B. ylmf-pc-Botnet) fluteten das Log mit 8 Zeilen pro Verbindungsversuch.
  Kein Sicherheitsproblem (kein Authenticator konfiguriert — AUTH kann nie
  erfolgreich sein; Quell-IP-ACL blockt Verarbeitung), aber Lärm.

---

## v1.5.130 — 2026-07-11 — feat: Netto-Preise mit MwSt.-Vermerk (Lizenz + Zertifikate)

Alle angezeigten Preise sind netto: Backend-Labels der CA-Anbieter tragen
"zzgl. MwSt." ("Sectigo — 49,00 €/Zertifikat zzgl. MwSt. — 12 Monate"),
der Lizenzkauf zeigt "… €/Jahr netto zzgl. MwSt." samt Hinweis auf
Brutto-Abbuchung; Bestätigungsdialog nennt netto, die Erfolgsmeldung den
tatsächlich belasteten Bruttobetrag inkl. MwSt.-Satz aus der Hub-Antwort.
hub_catalog cached vat_percent vom Hub. Gegenstück: Hub v0.15.1
(Brutto-Debit/-Erstattung, SP_VAT_PERCENT Default 19).

---

## v1.5.129 — 2026-07-11 — feat: Lizenzkauf direkt im Gateway (über Hub-Konto)

Die Lizenz-Karte (Einstellungen → Anbindung) hat jetzt einen Kauf-Bereich:
Postfachzahl eingeben (Vorschlag: aktueller Bedarf auf 10er gerundet, bei
bestehender Lizenz mind. das bisherige Limit), Live-Preis, Kauf mit
Bestätigungsdialog. Abrechnung über das bestehende Hub-Konto wie beim
Zertifikatsbezug (Prepaid-Guthaben oder Rechnungsmodus); bei zu wenig
Guthaben klare Meldung mit Fehlbetrag. Die gekaufte Lizenz wird sofort
offline verifiziert (Signatur + Tenant) und eingespielt. Verlängerung
rechnet Hub-seitig ab dem aktuellen Ablaufdatum weiter — keine
Restlaufzeit geht verloren. Manueller Weg (support@zarenko.net) bleibt.
Gegenstück: Hub v0.15.0 (POST /api/license/purchase).

---

## v1.5.128 — 2026-07-11 — feat: Erinnerung vor Lizenzablauf (30/14/7/1 Tage)

Täglicher Scheduler-Check: Admin-Mail bei 30/14/7/1 Tagen Restlaufzeit der
Fair-Use-Lizenz (kleinste passende Schwelle, Dedup pro Schwelle wie bei den
Zertifikats-Warnungen) und einmalig nach Ablauf. license.verify() hat dafür
ein check_expiry-Flag (Payload der abgelaufenen Lizenz für die Mail).
Passend dazu Hub v0.14.2: Laufzeit-Default 1 Jahr (expires = issued+365d in
der signierten Payload) + Live-Preisvorschlag im Lizenz-Formular
((Postfächer − 100) × 12 €/Jahr).

---

## v1.5.127 — 2026-07-11 — feat: Fair-Use-Hinweis + Offline-Lizenz (Ed25519, Tenant-gebunden)

Ab 100 aktivierten Postfächern (Signatur und/oder S/MIME; leere
MAILBOX_CONFIG = alle → EXO-Zahl) erscheint ein nicht-blockierender
Fair-Use-Hinweis auf Dashboard + Postfächer-Seite (Lizenz über Hub-Anbindung
oder support@zarenko.net).
- license.py: Verifizierung KOMPLETT OFFLINE — Ed25519-Signatur (öffentlicher
  Schlüssel eingebettet, privater nur im Hub) + Bindung an die eigene
  Microsoft-TENANT_ID (kopierter Key ist für fremde Tenants wertlos; mehrere
  Gateways im selben Tenant legitim). Optionales Ablaufdatum. Postfachlimit
  steckt in der signierten Payload (0 = unbegrenzt) → gestaffelte Lizenzen
  später ohne Gateway-Änderung.
- Key-Format: EXOSIG1.<b64url(payload)>.<b64url(sig)>
- UI: Karte "Lizenz" unter Einstellungen → Anbindung (Status, Einspielen per
  Copy-Paste, Abruf über Hub-Anbindung, Entfernen)
- API: GET /api/license/status, POST /api/license, POST /api/license/fetch-hub,
  DELETE /api/license; hub_client.get_license()
- Gegenstück im Hub: Lizenz-Erstellung/-Versand (Admin-UI), GET /api/license

---

## v1.5.126 — 2026-07-11 — chore: deployment-spezifische Banner-Templates aus Repo entfernt

app/templates/Blog-Banner* waren versehentlich mit committet (Überbleibsel;
aktive Kopien liegen im Host-Volume ./templates/), enthalten persönliche URL.

---

## v1.5.125 — 2026-07-11 — feat: CA-Direktanbindung entfernt — Hub ist der einzige Bezugsweg

Bewusste Entscheidung: Die nie produktiv getestete Direktanbindung an
Sectigo (SCM) und SwissSign (RA) fliegt raus — SwissSign autorisiert für den
Auto-Bezug ohnehin nur Reseller, und für andere CAs fehlt der Überblick.
Sollte Direktbezug später für Endkunden sinnvoll abbildbar sein, kommt er
getestet zurück. Entfernt:
- ca_backends/sectigo.py + swisssign.py (CSR-Helfer nach ca_backends/csr.py)
- 14 Settings-Keys (SECTIGO_*, SWISSSIGN_*, CERT_PROVIDER)
- 6 API-Routen (/api/sectigo/config*, /api/swisssign/config*)
- UI Anbindung-Tab: Bezugsweg-Umschalter, CA-Auswahl (global) und beide
  Direktkonto-Formulare — die CA wird jetzt ausschließlich pro Postfach im
  S/MIME-Tab aus dem dynamischen Hub-Katalog gewählt
Gegenstück im Hub bereits live (v0.13.0): Katalog-Verwaltung,
Preise pro Anbieter, Order-Erfüllung im Admin-UI.

---

## v1.5.124 — 2026-07-11 — feat: CA-Anbieter dynamisch vom Hub (Katalog + Preise)

Die komplette CA-Musik (Sectigo, SwissSign, künftige Anbieter) liegt jetzt
beim Hub — das Gateway ist diesbezüglich feature-complete und offen für
Anbieter-Wegfall/Preisänderungen ohne Gateway-Release:
- hub_catalog.py: gecachter Anbieter-Katalog vom Hub (GET /api/cert/providers)
  mit Label, Beschreibung, Laufzeit, Standardpreis pro Anbieter; Preis wird
  im Backend-Label angezeigt ("Sectigo S/MIME — 49,00 €/Zertifikat — 12 Monate")
- Registry dynamisch: lokale Backends (castle_acme, assisted_manual) + ein
  generisches hub:<id>-Backend je Katalog-Eintrag; Legacy-Namen
  sectigo/swisssign aliasen auf hub:sectigo/hub:swisssign (CA_USER_CONFIG
  bleibt gültig); Direktanbindungs-Backends aus der Registry entfernt
- hub_orders.py: FIX der Schlüssel-Lücke — bei asynchroner Ausstellung wurde
  der lokal erzeugte private Schlüssel bisher weggeworfen (Cert wäre nie
  paarbar gewesen). Jetzt: data/hub_orders/{id}.key (0600) + Scheduler-Polling
  alle 15 min; bei "issued" automatischer Import in den smime_store-Slot,
  bei "rejected" Admin-Benachrichtigung. Schlüssel werden NIE automatisch
  gelöscht (nur bei Import/Ablehnung)
- hub_client: cert_get_catalog(), cert_get_order(); cert_order reicht
  order_id/price_cents durch
- Gegenstück im Hub: Anbieter-Katalog mit Preisen,
  Order-Lifecycle mit manueller Erfüllung im Admin-UI

---

## v1.5.123 — 2026-07-11 — feat: Automatische S/MIME-Regeln + UI-Aufräumen

Der "Demnächst"-Platzhalter unter Einstellungen → S/MIME ist jetzt funktional:
Regeln (Aktion Verschlüsseln / Signieren / Nicht signieren) nach Absender
und/oder Empfänger — exakte Adresse oder @domain.de, leer = alle.
- Empfänger-Regel greift, wenn MINDESTENS EIN Envelope-Empfänger passt
  (bifurkierte Forks werden einzeln bewertet)
- Bedingung UND/ODER; bei ODER zählen leere Felder nicht als Treffer
- Priorität: Betreff-Trigger (#nodigsig) > Regel nosign > Regel sign >
  globaler/Postfach-Default; encrypt-Regel nutzt denselben Pfad wie #enc
  (inkl. Portal für Empfänger ohne Cert)
- Warnung im UI vor Catch-all-Verschlüsseln-Regeln
- Setting SMIME_AUTO_RULES; Auswertung in handler._eval_smime_rules()
Außerdem: veralteter "Minimalsignatur (Demnächst)"-Block aus Einstellungen →
Signatur entfernt — das Feature existiert seit v1.5.78 als Antwort-Signatur.

---

## v1.5.122 — 2026-07-11 — fix: Lesebestätigung zeigte "gerade eben" statt Zeitstempel

Die Route kopierte die Nachricht VOR mark_read() — read_at war in der Kopie
noch None, die Mail fiel auf den "gerade eben"-Fallback zurück. Jetzt wird
nach dem Markieren frisch aus der DB gelesen. Außerdem: Zeitstempel in
deutscher Zeit (Europe/Berlin, "11.07.2026 12:10 Uhr") statt UTC.

---

## v1.5.121 — 2026-07-11 — fix: Anhang-Download im Portal tat nichts (data:-URI)

Anhang-Links nutzten data:-URIs im href — iOS Safari (und teils andere
Browser) ignorieren große data-URLs mit download-Attribut stillschweigend.
Jetzt: Blob + Object-URL beim Klick (delegierter Handler), betrifft sowohl
die Anhänge der Originalnachricht als auch die der Antwort-Historie.

---

## v1.5.120 — 2026-07-11 — feat: Anhänge in der Antwort-Historie erneut herunterladbar

Die Anhang-Daten wandern jetzt komplett (clientseitig verschlüsselt) mit in
den Historie-Eintrag — der Empfänger kann seine gesendeten Anhänge in der
Portal-Ansicht jederzeit erneut herunterladen (Download-Link statt nur Name).
Server-Cipher-Limit 300 KB → 8 MB (3 MB Anhänge ≈ 5,5 MB doppelt base64).
Alt-Einträge (nur Namen) werden weiterhin korrekt angezeigt.

---

## v1.5.119 — 2026-07-11 — fix: Platzhalter für Antworten vor Einführung der Historie

Antworten, die vor v1.5.117 gesendet wurden, haben keinen gespeicherten
Inhalt (zero-knowledge — nachträglich nicht rekonstruierbar). Das Portal
zeigt dafür jetzt wenigstens "✓ Antwort gesendet am {replied_at}" mit dem
Hinweis, dass der Inhalt nicht gespeichert wurde, statt gar nichts.

---

## v1.5.118 — 2026-07-11 — fix: Antwort auf Portal-Antwort bleibt verschlüsselt

Die Antwort-Benachrichtigung an den Absender trägt jetzt das
[verschlüsselt]-Tag im Betreff. Antwortet der Absender in Outlook darauf,
greift der bestehende Auto-Encrypt-Mechanismus → der Empfänger ohne Cert
bekommt automatisch eine neue Portal-Nachricht (neuer Link/Key/OTP).
Vorher wäre ein argloses "Antworten" UNVERSCHLÜSSELT rausgegangen
(weder #enc noch Tag im Betreff).

---

## v1.5.117 — 2026-07-11 — feat: Portal-Antworten mit Anhängen + Antwort-Historie

Feedback des ersten Portal-Nutzers umgesetzt:
- Anhänge in der Antwort (max. 5 Dateien, 3 MB gesamt — Graph-sendMail-Limit);
  Zustellung als echte fileAttachments an den ursprünglichen Absender
- Antwort-Historie im Portal: "Ihre bisherigen Antworten" mit Zeitstempel,
  Text und Anhangsnamen. Zero-knowledge: die Historie wird CLIENTSEITIG mit
  dem URL-Fragment-Schlüssel verschlüsselt (AES-GCM) und der Server speichert
  nur den Ciphertext (Tabelle portal_replies) — konsistent zum Nachrichten-Blob
- Widerruf/Cleanup löschen die Historie mit

---

## v1.5.116 — 2026-07-11 — fix: Portal-Antworten-Knopf tat nichts

Die Reply-Box ist per CSS-Klasse versteckt (display:none); showReply() setzte
nur style.display='' — der leere Inline-Style fällt auf die Klassenregel
zurück, die Box blieb unsichtbar. Fix: display='block' + Fokus ins Textfeld.

---

## v1.5.115 — 2026-07-11 — fix: "What's new" beim Update war oft leer (Off-by-one)

Der Pre-Commit-Hook bumpt VERSION erst beim Commit — die CHANGELOG-Überschrift
"vX" gehört daher zum Commit mit VERSION X+1. Der What's-new-Filter
(from < v <= to) schloss damit genau den relevanten Eintrag aus: Bei einem
einzelnen neuen Commit war die Anzeige immer leer, bei mehreren fehlte der
älteste. Fix: untere Grenze inklusive (from <= v <= to), in updater.py und
/api/system/update/whats-new. Außerdem: Branding-Platzhalter neutraler
formuliert (auch Freiberufler, keine GmbH-Annahme).

---

## v1.5.114 — 2026-07-11 — feat: Corporate Branding für Portal-Mails + Portal-Seite

Mails an Portal-Empfänger (Benachrichtigung, Zugangscode) und die Portal-Seite
zeigen jetzt Firmenlogo + Firmenname — der externe Empfänger erkennt, von
welchem Unternehmen die Nachricht stammt (Vertrauens-Signal; die Mail kommt
ohnehin vom echten Absender-Postfach mit SPF/DKIM des Tenants).
- PORTAL_BRAND_NAME (Einstellungen → S/MIME); Logo-Upload PNG/JPEG/GIF max.
  512 KB, sofort wirksam, öffentlich unter /portal/logo (Cache 1h)
- Footer der Empfänger-Mails: "Sicher zugestellt für {Firma}" statt
  "automatischer Bericht" (_html_wrap hat jetzt footer-Parameter)
- _portal_base_url() nach portal_store.base_url() zentralisiert
  (handler + notification nutzen dieselbe Quelle)

---

## v1.5.113 — 2026-07-11 — feat: Portal-OTP — Zugangscode beim Öffnen (Default an)

Abwägung revidiert: Token-only schützt nicht gegen weitergeleitete Links,
Browser-Historie oder einmaligen Link-Besitz. E-Mail-OTP bindet das Lesen an
AKTUELLEN Postfachzugriff (gleiches Modell wie Microsoft Purview OME) — der
Server gated die Blob-Herausgabe, der Fragment-Schlüssel allein nützt nichts.
- 6-stelliger Code an das Empfänger-Postfach, 15 min gültig, max. 5 Versuche,
  single-use, 60s Cooldown zwischen Anforderungen
- Nach Erfolg 24h-Freischaltung pro Browser (Access-Token, sessionStorage)
- Alle Portal-Endpoints (Blob, Read, Reply) OTP-gated; SECURE_PORTAL_OTP
  (Default an) unter Einstellungen → S/MIME abschaltbar
- Benachrichtigungsmail weist auf den Code-Schritt hin
- fix: INSERT mit explizitem Spaltenverzeichnis (brach nach OTP-Migration
  mit 16 Spalten — vom E2E-Test gefangen)

---

## v1.5.112 — 2026-07-11 — feat: Portal-Verwaltung auf der S/MIME-Seite

Die "geplant"-Platzhalterkarte (noch mit OTP-Link/7 Tagen aus der Planungsphase)
durch eine Live-Verwaltungskarte ersetzt: Status-Badge (aktiv/inaktiv),
Statistiken (aktiv/ungelesen/beantwortet/Aufbewahrung), Tabelle der aktiven
Portal-Nachrichten mit Gelesen-/Beantwortet-Status und Widerrufen-Button
(Link sofort ungültig, Blob gelöscht). Neu: portal_store.list_messages() /
delete_message(); Admin-Endpoints GET /api/portal/admin/list und
DELETE /api/portal/admin/{token} (auth-pflichtig). Dark-Theme-Styles inklusive.

---

## v1.5.111 — 2026-07-11 — fix: NDR via Graph sendMail (Port 25 outbound in Azure blockiert)

_send_ndr versuchte direktes SMTP zum Smarthost — auf der Azure-VM schlug das
mit "Network is unreachable" fehl (Port 25 outbound gesperrt), NDRs gingen dort
still verloren. Jetzt primär Graph sendMail (send_via_graph_mime) vom
Absender-Postfach an sich selbst; SMTP-Smarthost nur noch als Fallback.
Auto-Submitted: auto-replied + X-Sig-Applied verhindern Re-Processing beim
Rücklauf durchs Gateway (Absender ist DL-Mitglied). MIME mit policy.SMTP
serialisiert (CRLF-Invariante).

---

## v1.5.110 — 2026-07-11 — fix: Portal-Links ohne :8080 (extern lauscht 443)

docker-compose mappt 443→8080 — der Fallback in _portal_base_url() hängte
aber ":8080" an, was extern nicht erreichbar ist. Jetzt: SECURE_PORTAL_BASE_URL
→ ADDIN_BASE_URL → https://{PUBLIC_HOSTNAME} (ohne Port). UI-Hinweis angepasst.
Auf dem Raspi ergibt der Fallback damit korrekt https://sig.example.net.

---

## v1.5.109 — 2026-07-11 — fix: Portal-Review — 4 Bugs vor Erst-Test behoben

Gründliche Prüfung des Secure Message Portals vor dem ersten Test:
- **settings_store**: SECURE_PORTAL_*-Keys fehlten in DEFAULTS — der
  /settings-Endpoint hätte sie stillschweigend verworfen (Speichern hätte
  "✓" gezeigt, aber nichts gespeichert). Feature wäre nicht aktivierbar gewesen.
- **handler**: `user_data.display_name` → `displayName` (AttributeError genau
  beim Portal-Pfad); #enc-Trigger wird jetzt vor Portal-Ablage aus dem Betreff
  entfernt (Empfänger sah sonst "#enc" in Benachrichtigung und Portal);
  From/To/Cc werden RFC2047-dekodiert (Umlaute in Namen).
- **notification**: Portal-Mails werden direkt vom Postfach des ursprünglichen
  Absenders gesendet (vorher: NOTIFICATION_MAILBOX-Fallback → bei fehlender
  Konfiguration wäre die Mail still verloren gegangen, da sendMail als externer
  Empfänger fehlschlägt). reply_name/reply_text vom anonymen Portal-Nutzer
  werden jetzt HTML-escaped (Injection in die Mail an den Absender).
- **UI**: Portal-Einstellungen (aktivieren, Basis-URL, Aufbewahrung) unter
  Einstellungen → S/MIME ergänzt — vorher gab es kein UI-Feld dafür.
- Härtung: noindex/no-referrer-Metatags im Portal, esc() escapt Anführungszeichen,
  chmod 600/700 auf portal.db und Blob-Verzeichnis.

---

## v1.5.108 — 2026-07-11 — feat: Secure Message Portal

Wenn #enc-Mails Empfänger ohne S/MIME-Zertifikat haben: statt NDR wird die Mail
AES-256-GCM-verschlüsselt im Portal abgelegt (data/portal/). Empfänger bekommt
Benachrichtigungsmail mit Link (Entschlüsselungsschlüssel im URL-Fragment, nie am
Server). Clientseitige Entschlüsselung via Web Crypto API. Lesebestätigung an
Absender bei erstem Öffnen. "Antworten"-Funktion im Portal. 14 Tage Retention mit
täglichem Cleanup. Einstellungen: SECURE_PORTAL_ENABLED,
SECURE_PORTAL_RETENTION_DAYS, SECURE_PORTAL_BASE_URL.

---

## v1.5.107 — 2026-07-11 — feat: Dark Theme (Gateway + Hub)

Toggle-Button (☾/☀) in beiden Navigationsleisten. Theme-Wahl wird in
localStorage ('exo-theme') persistiert; Respektiert prefers-color-scheme
als Default. Gateway: neues dark-mode.css (additiv, kein Umbau des
bestehenden style.css). Hub: inline <style> in base.html. Flash-Schutz:
Anti-flash-Script in <head> setzt data-theme vor dem ersten Paint.

## v1.5.106 — 2026-07-11 — feat: Banner-Richtlinie editierbar

Banner-Zeile in den Standard-Richtlinien aktiviert (war "Demnächst"):
policy-banner-tpl-Select mit „— keine —" + allen Vorlagen. savePolicies()
speichert banner-Feld in TEMPLATE_POLICIES. loadPolicies() befüllt das
Select. handler.py liest bei use_policy=True den Banner aus TEMPLATE_POLICIES
statt aus sender_cfg. Per-Postfach-Banner-Select wird bei aktiver Richtlinie
ausgegraut und zeigt den Richtlinien-Wert (wie Standardsignatur).

## v1.5.105 — 2026-07-10 — feat: Vorschau-Dropdowns + Umbenennung Banner

Vorschau-Seite: E-Mail-Text-Input und Vorlagen-Tabs durch je ein Dropdown
ersetzt (Postfach-Liste aus /api/mailboxes, Vorlagen aus /api/templates);
Vorschau lädt automatisch bei Auswahl. "Werbebanner"-Tab in Vorlagen-Editor
entfernt. "Werbebanner" in Spaltenüberschrift und Richtlinien-Tabelle zu
"Banner" umbenannt.

## v1.5.104 — 2026-07-10 — feat: Werbebanner pro Postfach + Vorschau

Werbebanner-Spalte in Postfach-Tabelle aktiviert: Select-Dropdown mit allen
Vorlagen (statt deaktivierter Checkbox). banner_template wird in MAILBOX_CONFIG
gespeichert. handler.py hängt den Banner nach der Hauptsignatur an. Vorschau
zeigt Sig + Banner kombiniert; der HTML-Vorschau-Tab nennt den Banner-Namen.
/api/preview-data gibt jetzt banner_html + banner_template zurück.

## v1.5.103 — 2026-07-10 — fix: loadPolicies vor renderMailboxTable

renderMailboxTable las policy-min-tpl/policy-sig-tpl bevor loadPolicies() die
Selects befüllt hatte → Dropdowns zeigten immer "— keine —". Reihenfolge getauscht.

## v1.5.101 — 2026-07-10 — fix: ausgegrauete Dropdowns spiegeln Richtlinien-Wert

Bei aktiver Vorlagenrichtlinie zeigten Standardsignatur- und Antwort-Signatur-
Dropdown den leeren per-Postfach-Wert statt den konfigurierten Richtlinien-Wert.
_buildTemplateSelect und minSigSel lesen jetzt bei policyActive=true den Wert aus
#policy-sig-tpl bzw. #policy-min-tpl. _applyPolicy aktualisiert die Selects auch
live beim Umschalten der Richtlinien-Checkbox.

## v1.5.99 — 2026-07-10 — fix: min_template im Fallback-Pfad der Postfächer-API

GET /api/mailboxes: der Fallback-Eintrag für Postfächer, die Graph nicht mehr
zurückgibt (GUID-konfiguriert, gelöschte User), enthielt kein min_template-Feld.
Kein Einfluss auf aktive Postfächer; Vollständigkeit wiederhergestellt.

## v1.5.97 — 2026-07-10 — fix: wachsende Leerzeile nach Sig bei Template-Wechsel

Outlooks Word-Renderer fügt nach jedem Block-Element (div/table) beim
setAsync→getAsync-Zyklus ein leeres Paragraph-Element ein (<p class="MsoNormal">
<o:p>&nbsp;</o:p></p> oder ähnlich). Dieses lag nach region.end und wurde
deshalb in body.slice(region.end) mitgenommen; beim nächsten Zyklus kam ein
weiteres hinzu → wachsende Leerzeilen.

Fix in _regionAroundProbeIdx: nach Berechnung von endIdx wird über eine while-
Schleife alles konsumiert, was direkt dahintersteht und dem Muster eines leeren
Elements entspricht (<br> oder <p> mit ausschließlich Whitespace/&nbsp;/Sub-Tags).
Echte Inhalte (Quote-Separator-Div, normaler Paragraph-Text) bleiben unangetastet.

## v1.5.95 — 2026-07-10 — fix: Artefakt-Akkumulation beim Template-Wechsel

Ursache: _computeSigProbe() wählte den ersten ASCII-Textknoten mit ≥ 8 Zeichen,
auch wenn dieser Text mehrfach im Sig-HTML vorkommt (z. B. der Anzeigename im
Namens-Zeile-Row UND nochmals im inneren Kontaktblock). lastIndexOf() fand dann
das LETZTE Vorkommen → _regionAroundProbeIdx landete im inneren Kontakttabellen-
Element statt im äußeren Sig-Wrapper → nur der innere Block wurde ersetzt, der
Rest (#gernperDu-Zeile, Bookings-Hinweis o. ä.) blieb als Artefakt.

Fix 1 — _computeSigProbe() Eindeutigkeits-Check:
  Alle ASCII-Kandidaten sammeln; bevorzuge den, der genau einmal im Sig-HTML
  vorkommt. Für eine Sig mit Name im äußeren Row + Name im inneren Kontaktblock
  wird stattdessen der erste einmal vorkommende Text (z. B. ein Hashtag-Zusatz)
  als Probe gewählt, der vor dem inneren Block liegt.

Fix 2 — _findSigByProbe() Probe-Reihenfolge bei Template-Wechsel:
  Wenn _prevSigTextProbe ≠ _sigTextProbe (Template hat gewechselt), wird der
  ALTE Probe zuerst gesucht — er passt zur aktuell im Body befindlichen alten
  Signatur und findet deren äußeren Wrapper korrekt. Der neue Probe ist Fallback.

## v1.5.93 — 2026-07-10 — fix: _regionAroundProbeIdx innermost statt outermost

Bug in v1.5.92: Rückwärts-Walk durch <div>/<table> hatte kein break nach
dem ersten gefundenen ungeclosed Element — er lief weiter bis zum
WordSection1-Div von Word, der den gesamten Body umschließt. Dadurch wurde
region.start=0 und region.end=body.length gesetzt → setAsync(_markedSig)
ersetzte den gesamten Nachrichtentext durch nur die Signatur.

Fix: break nach dem ersten (innersten) ungeclosed Element; danach separate
Prüfung ob direkt davor ein <div>-Wrapper liegt (unser sig-wrapper, von
Outlook um den id/class bereinigt) → eingeschlossen, damit keine Divs
akkumulieren.

## v1.5.92 — 2026-07-10 — fix: Text-Probe-Detektion für Sig-Ersatz (User-Text erhalten)

Outlook Classic strippt alle HTML-Marker im setAsync→getAsync-Roundtrip.
v1.5.91 nutzte _lastSetBody als Basis für den 2. Insert (Marker intakt,
aber User-Text der zwischen zwei Klicks getippt wurde ging verloren).

Neuer Ansatz (Text-Probe + strukturelles HTML-Walking):
- _computeSigProbe(): extrahiert ersten ASCII-Textknoten (≥ 8 Zeichen) aus
  dem Sig-HTML als stabilen Fingerprint (z.B. "#gernperDu" für Full-Sig,
  "Alexander Zarenko" für Minimal-Sig).
- _regionAroundProbeIdx(): geht von der Probe-Position im Body rückwärts
  durch <div>/<table>-Tags mit Tiefenzählung → findet äußerstes ungeclostes
  öffnendes Tag → geht vorwärts bis passendes Schließ-Tag → exakte Region.
- _findSigByProbe(): sucht mit aktuellem UND vorherigem Probe-Text (Wechsel
  Full→Minimal: neuer Probe "Alexander Zarenko" trifft alten Full-Sig;
  Minimal→Full: _prevSigTextProbe="#gernperDu" findet den alten Full-Sig).
- replaceSig() liest jetzt immer den aktuellen Body (getAsync), versucht
  Marker → Text-Probe → _lastSetBody-Fallback in dieser Reihenfolge.
  User-Text bleibt bei Marker- UND Text-Probe-Erkennung erhalten.
  _lastSetBody-Fallback (Textverlust-Risiko) nur noch für den extrem seltenen
  Fall, dass keiner der Probes im Body auftaucht.
- _doInsert setzt _lastSetBody = _markedSig nach Auto-Insert (ermöglicht
  Fallback bei Template-Wechsel in New-Compose).

## v1.5.91 — 2026-07-10 — fix: Add-in Doppel-Einfügen durch _lastSetBody-Strategie

Root cause: Outlook Classic's getAsync während Compose strippt ALLE Custom-Marker
(id, class, <a name>, HTML-Kommentare) — kein HTML-Marker überlebt den
setAsync→getAsync-Roundtrip durch den Word-Renderer.  Daher war _findSigRegion
immer null → jeder Klick auf "Einfügen" inserierte eine weitere Signatur.

Fix: replaceSig() speichert das HTML das wir an setAsync übergeben haben in
_lastSetBody (Marker noch intakt).  Beim 2. Klick nutzen wir _lastSetBody statt
getAsync aufzurufen: _findSigRegion findet die Signatur, ersetzt sie, schreibt
aktualisiertes _lastSetBody.  Erste Einfügung läuft weiterhin über getAsync.

Limitation (akzeptiert): Tippt der User zwischen zwei Einfügen-Klicks neuen Text,
geht dieser beim zweiten Klick verloren (wir schreiben _lastSetBody zurück).
Dieser Edge Case ist selten (typisch: 2x klicken oder Template wechseln ohne
Zwischentippt); besser als dauerhafte Duplikate.

Debug-Panel: zeigt jetzt auch _lastSetBody-Status (null / gesetzt mit Länge).

## v1.5.90 — 2026-07-10 — debug+fix: div id="exo-sig-s" als Marker-Strategie

<a name> wurde ebenfalls von Outlook Classic gestripped. Neuer Ansatz:
div id="exo-sig-s" (id-Attr überlebt im Compose-Modus laut MS-Doku).
Template hat keine inneren divs → _matchCloseDiv zuverlässig.
Debug-Panel zeigt jetzt div-id, a-name, Kommentar, Klasse, Text-Probe
und Body[0..300]-Schnipsel für schnelle visuelle Diagnose.

## v1.5.88 — 2026-07-10 — debug: Body-Analyse-Button in Add-in Taskpane

Temporäres Debug-Panel (Details > Debug > Body analysieren): zeigt nach
getAsync welche Marker (Anker, Kommentare, Klasse) Outlook im Body noch
sieht, wo qpos liegt und ob _findSigRegion etwas findet.

## v1.5.86 — 2026-07-10 — fix: Add-in doppelte Signatur in Outlook Classic

Root-Cause v2: Outlook Classic's getAsync streicht nicht nur HTML-Kommentare,
sondern auch custom class-Attribute (class="exo-gateway-sig" → nacktes <div>).
Deshalb blieb die Erkennung beim 2. Einfügen leer → Duplikat.

Fix: <a name="exo-sig-s/e"></a> als primäre Marker — Outlook Classic preserviert
<a name>-Attribute nachweislich (eigene _MailEndCompose/_MailOriginal-Anker
überleben ebenfalls). Beide Marker werden jetzt in marked_html eingefügt; die
JS-Erkennung prüft sie zuerst (inkl. x_-Prefix für Exchange-gequotete Inhalte).
Kommentare + class bleiben als Fallback für OWA.

## v1.5.84 — 2026-07-10 — fix: Add-in doppelte Signatur bei mehrfachem Einfügen

`divtagdefaultwrapper` aus `_QUOTE_RES` entfernt. OWA wickelt nach `setAsync` den
gesamten Body in `<div id="divtagdefaultwrapper">` ein; das setzte `limit = 0` und
`_findSigRegion` konnte die bereits eingefügte Signatur nicht mehr finden → jeder
weitere Klick auf „Einfügen" fügte eine neue Signatur hinter der vorherigen ein.
In echten Antworten schlägt `divrplyfwdmsg` als zuverlässige Grenze an; der Wrapper
ist dort redundant. Zusätzlich: Defense-in-depth-Fallback in `_computeInsert` — sucht
bei Nicht-Fund den gesamten Body durch, damit Edge-Cases keine Duplikate erzeugen.

## v1.5.82 — 2026-07-08 — feat: Minimalsignatur-Template + Richtlinien-Default

Minimal.html / Minimal.txt als eigenständige Git-Dateien aufgenommen (waren untracked).
TEMPLATE_POLICIES-Default um `"min": "Minimal"` ergänzt — neue Instanzen erhalten
die Antwort-Signatur-Richtlinie direkt out-of-the-box.

## v1.5.80 — 2026-07-08 — feat: Antwort-Signatur (Minimalsignatur-Modell finalisiert)

Spalte „Minimalsignatur" → **„Antwort-Signatur"**: pro Postfach wählbar (Vorlage
oder „— keine —"), ausgegraut bei aktiver Richtlinien-Übernahme; die Richtlinien-
Zeile „Antwort-Signatur" setzt den Default für alle Übernehmer. **Globaler Schalter
entfernt** — gesteuert allein durch die Zuweisung.

Verhalten: neue Mail + **erste** eigene Mail im Thread (auch spät per To/Cc dazu) →
Standardsignatur; **ab der 2. eigenen Mail** → Antwort-Signatur (gewählte Vorlage)
bzw. nichts bei „— keine —". Spalten-Hinweis stellt klar, dass die erste Antwort
NICHT gemeint ist. Out-of-the-box-Vorlage **„Minimal"** (Freundliche Grüße + voller
Name) mitgeliefert (app/templates/).

## v1.5.79 — 2026-07-08 — fix: klarerer „Gilt für"-Text in Vorlagenrichtlinien

„Alle Postfächer mit Richtlinie" → „Alle Postfächer mit aktivierter
Richtlinien-Übernahme" (4 Stellen) — eindeutiger, worauf sich die Richtlinie bezieht.

## v1.5.78 — 2026-07-08 — feat: Minimalsignatur bei Antworten (Opt-in)

Antwortet ein Absender in einem Thread, in dem er **schon beigetragen** hat, wird
nicht erneut der volle Signaturblock angehängt — stattdessen eine konfigurierte
**Minimalsignatur** (oder nichts, wenn keine gewählt). Die **erste** eigene Mail
im Thread bekommt weiter die volle Signatur — auch wenn man erst spät per To/Cc
zu einer laufenden Kette hinzukommt.

Erkennung „schon beigetragen" (zustandslos, robust gegen Marker-Stripping):
`mail_processor.sender_already_in_thread` prüft im ZITAT (unter der ersten
Quote-Grenze), ob eine Nachricht die eigene Adresse als **`Von:`/`From:`** trägt
(zeilenweise — reine `An:`/`Cc:`-Nennung zählt NICHT, das ist der „später
hinzugefügt"-Fall) ODER ein Gateway-Marker im Zitat steckt. 7 Fälle Node-/Python-
unit-getestet.

Handler entscheidet voll/minimal/nichts; `inject()` bekommt `force` (umgeht
SKIP_SIG_IN_THREAD für die bewusste Minimalinjektion); `_has_own_sig_in_compose_area`
erkennt jetzt auch `class`/`x_`-Marker (kein Doppel mit Add-in-Signatur).

Steuerung: globaler Schalter `MINIMAL_SIG_ON_REPLY` (**Default AUS**, Opt-in — damit
Postfächer, deren Nutzer sich auf die Gateway-Signatur verlassen, nicht unerwartet
signaturlos werden). Minimalvorlage aktuell auf **Richtlinien-Ebene** wählbar
(Postfächer-Seite → Vorlagenrichtlinien → Minimalsignatur). Per-Postfach-Spalte
folgt separat.

## v1.5.77 — 2026-07-08 — feat: Versionsnummer im Add-in-Taskpane

Dezente Versionsanzeige (`v{{ version }}`) unten im Taskpane — damit sofort
erkennbar ist, ob Outlook den aktuellen Code geladen hat (Cache-Diagnose).

## v1.5.76 — 2026-07-08 — fix: Add-in-Seiten no-store (Taskpane-Cache verhinderte Fix-Wirkung)

Die Add-in-Seiten (/addin/compose, /addin/auth-complete, /addin/function) wurden
 OHNE Cache-Header ausgeliefert → Outlooks WebView cachte das Taskpane hartnäckig,
sodass Code-Updates (z.B. die Signatur-Idempotenz v1.5.75) den Nutzer nie
erreichten — jeder „Einfügen"-Druck hängte weiter an, weil altes JS lief. Jetzt
`Cache-Control: no-store` auf allen Add-in-Seiten; /addin/auth-complete ohnehin
sicherheitsrelevant (trägt den Session-Token). Bestehender Cache muss einmalig
geleert werden (Office-Wef-Ordner bzw. Add-in entfernen/neu hinzufügen).

## v1.5.75 — 2026-07-08 — fix: Add-in-Signatur idempotent (3x Einfügen = 1 Signatur)

Das Add-in wrappte seine eingefügte Signatur mit Kommentar-Markern + LEEREN
`id="exo-sig-s/e"`-Sentinel-Divs. Beides überlebt den Outlook-Compose-Editor
NICHT (leere Divs und Kommentare werden gestrippt) → beim nächsten „Einfügen"
fand `replaceSig` die vorherige Signatur nicht und hängte eine weitere an
(3x drücken = 3 Signaturen). Fix: Das Add-in wrappt jetzt EXAKT wie das Gateway
(`_append_html_sig`) — Kommentar + `<div class="exo-gateway-sig">` (nicht-leerer
Div, Klasse überlebt). Damit erkennen Add-in UND Gateway die Signatur wieder →
erneutes Einfügen ersetzt in-place (idempotent). Node-getestet inkl.
Kommentar-Strip-Simulation.

## v1.5.74 — 2026-07-08 — fix: Add-in-Signatur ersetzt jetzt korrekt + platziert über dem Zitat

Zwei Bugs im „Einfügen" des Taskpanes:
1. **Erkennung**: Das Add-in fand eine bestehende Gateway-Signatur nie und hängte
   stets eine neue an. Grund: die Gateway-Signatur ist in
   `<div class="exo-gateway-sig">` + Kommentar-Markern gewrappt, das Add-in suchte
   aber nur den Kommentar (den Outlook beim Zitieren strippt) und `id="exo-sig-s"`
   **ohne** den `x_`-Präfix, den Exchange IDs in Zitaten voranstellt. Jetzt spiegelt
   das Add-in die Erkennung des Gateways: Kommentar **oder** `class="exo-gateway-sig"`
   **oder** `id="(x_)exo-sig-s/e"`.
2. **Platzierung**: Die Signatur landete immer ganz am Ende (in Antworten unter dem
   gesamten Zitat). Jetzt wird sie **über dem Zitat** eingefügt (Erkennung der
   Zitat-/Weiterleitungsgrenzen von Outlook Desktop/OWA/Gmail/Yahoo/Thunderbird/
   Apple Mail, analog zu `_QUOTE_PATTERNS` des Gateways) — eine bereits im neuen Text
   vorhandene Gateway-/Add-in-Signatur wird ersetzt (kein Duplikat), eine im
   zitierten Original wird NICHT angetastet.

Logik gegen 6 Body-Szenarien unit-getestet (Node).

## v1.5.73 — 2026-07-08 — fix: Add-in-Ribbon-Icon (kräftiges Kuvert statt filigraner Stift)

Das prozedural gezeichnete Icon war ein dünner weißer Stift (Bresenham, ~2px) auf
blauem Grund — bei 16/32px im Outlook-Ribbon nicht erkennbar („blauer Kasten").
Ersetzt durch ein **kräftiges weißes Kuvert-Outline** (dicke Striche, Klappe),
das auch bei 16px klar liest. Weiter ohne Bildabhängigkeit (PNG on-the-fly).

## v1.5.72 — 2026-07-08 — fix: Add-in-Vorlagen-Dropdown blieb nach Login leer

Zwei Bugs: (1) `_loadTemplateList` lief nur beim `Office.onReady` — also **vor**
dem Login (401 → leer); der Dialog-Login rief danach nur `loadSig()`, nicht die
Vorlagenliste neu → Dropdown blieb leer. Jetzt nach erfolgreichem Login
`_loadTemplateList` + `loadSig`. (2) `tpl-row` hatte im Inline-Style **zweimal
`display`** (`display:none;…;display:flex`) → die spätere Regel gewann, die Zeile
war immer sichtbar (auch leer). `display:flex` entfernt; das JS steuert die
Sichtbarkeit (nur ab >1 Vorlage). Betrifft nur die frische Erstanmeldung — bei
Folge-Öffnungen liegt der Token schon in localStorage.

## v1.5.71 — 2026-07-08 — fix: Outlook-Add-in-Login (Office-Dialog statt Taskpane-Navigation)

Der „Jetzt anmelden"-Button navigierte das **Taskpane-Webview** direkt zu Azure AD.
Azure ADs Login-Seite setzt `X-Frame-Options: DENY` → kann im Add-in-Iframe nicht
laden → der Flow brach in den **externen Browser** aus, das Session-Cookie wurde
dort gesetzt und erreichte das Taskpane **nie** (Outlook Desktop = isoliertes
Webview). Der Login-Button hat damit auf dem Desktop **nie funktioniert**; frühere
Erfolge liefen über host-spezifische Nebenpfade (OWA teilt das Browser-Cookie mit
dem Taskpane, oder gecachte Basic-Auth).

Fix (Microsoft-Best-Practice): Der Login läuft jetzt in einem **Office-Dialog**
(`displayDialogAsync`) — ein echtes Popup, das Azure AD laden darf. Nach dem OIDC-
Flow gibt die neue Seite `/addin/auth-complete` den signierten Session-Token per
`messageParent` zurück; das Taskpane speichert ihn (localStorage) und sendet ihn
als **`X-Addin-Session`-Header**. `_get_session_user` akzeptiert diesen Header
(gleicher signierter Token, anderer Transport) — kein Cookie-Sharing zwischen
Dialog und Taskpane mehr nötig, funktioniert auf **Desktop und Web**. Direkte
Navigation bleibt als Fallback nur für sehr alte Hosts ohne Dialog-API.

## v1.5.70 — 2026-07-08 — fix: kaputte Toggle-Optik (Wartungsmodus + Lexware) + Filter auf /smime

1. Der Wartungsmodus- und der Lexware-Toggle im Erweitert-Tab nutzten CSS-Klassen
   (`toggle-switch`/`toggle-slider`), die **nie definiert** wurden → gerenderte
   nackte Checkbox mit gebrochenem Layout. Auf das app-übliche `checkbox-label`-
   Muster umgestellt (IDs unverändert, JS bleibt kompatibel).
2. `/smime`: Filterfeld (wie auf `/mailboxes`) unter der Schlüsselverwaltung —
   blendet Benutzer-Blöcke live nach **E-Mail, Zertifikat-Subject und -Aussteller**
   ein/aus (`data-search` + `filterSmimeUsers`, „Keine Treffer"-Hinweis).

## v1.5.69 — 2026-07-08 — feat: SMTP-Quell-IP-Allowlist im Erweitert-Tab (UI-Panel)

Panel für die in v1.5.65 gebaute `smtp_acl`: Toggle `SMTP_SOURCE_ACL_ENABLED`,
Anzeige der geladenen Exchange-Bereiche + Zeitpunkt der letzten Aktualisierung,
Button „Jetzt aktualisieren", editierbare Zusatz-CIDRs (`SMTP_ACL_EXTRA_CIDRS`,
zeilen-/komma-getrennt) und eine einklappbare Liste der zuletzt abgewiesenen
Quell-IPs. Fail-safe (0 Bereiche = alle erlaubt) im Panel erklärt.

Neu in `smtp_acl`: `record_reject()`/`recent_rejects()` (Ringpuffer, 50) +
`last_refresh_ts()`; `handler` zeichnet abgewiesene IPs auf. Endpunkte
`GET /api/smtp-acl/status` + `POST /api/smtp-acl/refresh`. Panel + Endpunkte
gegen aktiv/inaktiv unit-/render-getestet.

## v1.5.68 — 2026-07-08 — fix: Bifurkations-/send_to_all-Pfad nur noch OUTBOUND (Inbound-Doppelzustellung)

Root cause: Der Bifurkations-/587-/send_to_all-Block in `reinject.send()` lief
für JEDE Mail mit Header ⊋ Envelope — auch für **eingehende externe** Mail. Eine
eingehende, S/MIME-signierte SwissSign-Mail mit externer Cc wurde dadurch als
„mixed fork" behandelt: `send_to_all` injizierte dem internen Empfänger eine
Kopie (Graph JSON inject OK), scheiterte am externen Cc (`ErrorInvalidUser`,
kein Tenant-User), stufte send-to-all deshalb als „failed" ein und lieferte per
scoped-Fallback **erneut** (IMAP inject) → **Doppelzustellung**. Trat erst durch
die send_to_all-Default-Umstellung (v1.5.67) auf der VM (imap-Modus) zutage;
live per Message Trace + Gateway-Log verifiziert (2x inject an denselben
internen Empfänger).

Fix: Guard `_sender_internal` (via `exo_mailboxes.known_addresses()`) — der
Bifurkations-Block läuft nur noch, wenn der **Absender ein Tenant-Postfach**
ist (outbound). Eingehende externe Mail geht direkt in den normalen
Zustellpfad = genau eine Zustellung. Leerer Adress-Cache = „unbekannt" =
konservativ nicht-intern (schlimmstenfalls scoped, nie Duplikat). Gleicher
Guard in `handler.py`'s `_is_mixed_fork`. `send_to_all` bleibt gefahrlos
Default: für einen internen Absender macht `send_via_graph` einen einzigen
sendMail an alle Empfänger (kein Per-Empfänger-Inject, kein Teil-Fehler).
Guard gegen extern/intern/Cold-Cache unit-getestet.

## v1.5.67 — 2026-07-08 — change: send_to_all ist Default; Graph-only als „Preview" gekennzeichnet

Zwei bewusste Produktentscheidungen:

1. **`GRAPH_MIXED_FORK_MODE` Default `scoped` → `send_to_all`.** Der bisherige
   Default lieferte bei gemischten intern/externen Mails ein unvollständiges
   Antworten-an-Alle (interne Kopie ohne externe Empfänger im Header) — ein
   Zustand, den praktisch niemand will. `send_to_all` ist getestet und fail-safe
   (bestätigter Send-to-all vor Geschwister-Drop, sonst scoped-Zustellung, nie
   Verlust); geändert in settings_store.py, reinject.py, handler.py, debug.html.
2. **Reiner Graph-Modus (`REINJECT_MODE=graph`) als „Preview".** Badge im
   Setup-Wizard-Modusselektor + Statusanzeige „Graph API (Preview)". SMTP- und
   IMAP+Graph-Modus sind ausgereifter (native Envelope/Header-Trennung); der
   Graph-only-Weg hängt an der Mixed-Fork-Logik.

## v1.5.66 — 2026-07-08 — feat: GRAPH_MIXED_FORK_MODE im Erweitert-Tab wählbar

Die in v1.5.64 eingeführte Einstellung `GRAPH_MIXED_FORK_MODE` ist jetzt in der
Weboberfläche (Einstellungen → Erweitert) statt nur über die Konfigurationsdatei
einstellbar. Neue Sektion „Gemischte Mails — Antworten-an-Alle" mit Auswahl:

- **Vollständige Empfängerliste** (`send_to_all`, empfohlen): interner Empfänger
  bekommt eine signierte Kopie mit vollständiger Empfängerliste im Header →
  Antworten-an-Alle vollständig; Kopie kann wenige Sekunden später eintreffen.
- **Getrennte Zustellung** (`scoped`, Code-Default): sofort, aber Antworten-an-Alle
  beim internen Empfänger unvollständig.

Der Hinweistext benennt die leichte Verzögerung explizit. Nur im Graph-Modus
wirksam (SMTP/587 trennen Envelope/Header ohnehin nativ). Speichern über den
generischen `/api/settings/partial`-Endpunkt.

## v1.5.65 — 2026-07-08 — security: Quell-IP-Allowlist für den SMTP-Listener (:25)

Defense-in-depth für den Inbound-SMTP-Listener: legitimer Verkehr kommt nur vom
Exchange-Online-Connector, daher werden Verbindungen auf Microsofts offizielle
Exchange-Online-IP-Ranges beschränkt.

Neu `smtp_acl.py`: Allowlist aus dem Endpunkt-Service (endpoints.office.com,
Exchange-Service-Area), auf Disk gecacht und 2×/Tag über den Scheduler
aktualisiert — nie hartkodiert/veraltet. `handle_DATA` weist Verbindungen
außerhalb der Ranges mit `554 5.7.1 Access denied` ab.

FAIL-SAFE: leere Rangeliste → alles erlaubt (kein Blockieren). Loopback +
`SMTP_ACL_EXTRA_CIDRS` immer erlaubt. Einstellung `SMTP_SOURCE_ACL_ENABLED`
(Default an). Unit-getestet inkl. Fail-safe- und Disabled-Pfade.

---

## v1.5.64 — 2026-07-08 — feat: GRAPH_MIXED_FORK_MODE=send_to_all (Reply-All im Graph-Modus ohne 587)

Ersetzt das fehlerhafte, verlustbehaftete GRAPH_SEND_TO_ALL_FALLBACK durch
ein sauberes, fail-safe Design. Neue Einstellung `GRAPH_MIXED_FORK_MODE`:

- **"scoped"** (Default): bisheriges Verhalten — jede bifurkierte Fork wird
  auf ihre Envelope-Empfänger beschnitten. Kein Duplikat, kein Verlust,
  Reply-All unvollständig.
- **"send_to_all"**: Bei gemischten intern/extern-Mails wird die ERSTE
  eintreffende Fork signiert und an ALLE Header-Empfänger zugestellt
  (Send-to-all). Kernmessung 2026-07-08 bestätigt: der signierte Send-to-all
  wird über die X-Sig-Applied-Regel-Ausnahme DIREKT zugestellt — genau 1
  Kopie pro internem Empfänger, KEIN Rücklauf, KEIN Loop (die früher
  vermutete Doppelzustellung war ein Self-Addressing-Artefakt des Tests).
  Die Geschwister-Fork wird erst verworfen, wenn der Send-to-all bestätigt
  ist (Registry nach Message-ID); scheitert der Send-to-all, wird die Fork
  scoped zugestellt — **nie Verlust**. Volle Reply-All für alle Empfänger.

Reihenfolge-unabhängig: egal welche Fork zuerst kommt, sie wird zur
Send-to-all-Trägerin, die andere fällt weg. handler.py signiert dafür jetzt
auch die interne Fork einer gemischten Mail (statt sie unsigniert zu
überspringen), damit Externe eine signierte Kopie bekommen.

Fail-safe-Garantie: dropt nie ohne bestätigte Ersatzzustellung. Worst Case
ein Duplikat (harmlos) oder leichte Verzögerung — nie Mailverlust.

---

## v1.5.63 — 2026-07-08 — fix: stiller Mailverlust an externe Empfänger im Graph-Modus (Dedup-Bug)

Root Cause per Live-Log gefunden: `graph_reinject._is_first_sendmail()`
deduplizierte nur nach **Message-ID**. Bifurkierte Forks einer gemischten
Mail haben aber dieselbe Message-ID bei disjunkten Empfängern. Der interne
Fork (z.B. mig3) wurde zuerst verarbeitet, registrierte die Message-ID, und
der externe Fork (gmail) wurde dann als „Duplikat" **übersprungen und nie
zugestellt** — obwohl er ganz andere Empfänger hatte. Erklärt, warum die
früheren Graph-Modus-Tests nie bei Gmail ankamen.

Die Dedup-Annahme („erster Send deckt alle Empfänger ab") stammte aus der
Zeit, als `send_via_graph` die vollen MIME-Header als Empfänger nutzte. Seit
dem Header-Scoping pro Fork ist sie falsch.

Fix: Dedup-Schlüssel ist jetzt **(Message-ID + Empfängermenge)**. Echte
Duplikate (gleiche MID UND gleiche Empfänger) werden weiter geblockt,
disjunkte Forks gehen beide durch. Unit-getestet.

Betrifft nur den Graph-Reinject-Pfad — der 587-Pfad (VM-Produktion) war nie
betroffen (geht nicht durch diese Dedup), daher lief die VM korrekt.

---

## v1.5.62 — 2026-07-07 — fix: ROOT CAUSE der Mail-Loops — mark_as_signed_bytes zerstörte gefaltete Header

Die eigentliche Ursache aller X-Sig-Applied-Loop-Probleme gefunden und
behoben (per Roh-Header-Analyse einer durchgelaufenen Mail nachgewiesen,
nicht vermutet):

`loop_detector.mark_as_signed_bytes()` fügte den Header NACH der ersten
CRLF-Zeile ein. Eingehende Exchange-Mails beginnen aber praktisch immer mit
einem GEFALTETEN (mehrzeiligen) `Received:`-Header. Das Einfügen mittendrin
zerriss die Faltung: die Fortsetzungszeile („ by <host> … id …;") wurde in
den `X-Sig-Applied`-Wert hineingefaltet → aus „1" wurde
„1 by AAAPR00MB0000… id 15.21…;". Dieser korrumpierte Wert:
  - matchte die Transportregel-Ausnahme (`ExceptIfHeaderMatchesPatterns=1`)
    nicht mehr zuverlässig → Regel griff erneut → Mail zurück zum Gateway,
  - brach zusätzlich die interne `is_signed()`-Prüfung (`== "1"`).
Beides führte je nach Faltung des ersten Headers zu Loops — erklärt, warum
das Problem intermittierend war und gestern erst über den 587-Pfad sichtbar
wurde.

Fix: Header wird jetzt VORANGESTELLT (erster Header im Block) — die einzige
Position, die niemals eine Faltung zerreißen kann. Zusätzlich: nutzt das
Zeilenende der Nachricht (kein bare-LF), idempotent (kein Doppel-Header).
Betraf FÜNF Roh-Weiterleitungspfade (ACME-Reply, Auto-Submitted, Kalender,
internal_only_skip, KeyVault-S/MIME). Die Message-Objekt-Variante
`mark_as_signed()` war nie betroffen (daher lief der 587-Signatur-Pfad
korrekt).

Bedeutung für den Graph-only-Reply-All-Fall (v1.5.60/61): mit korrektem
X-Sig-Applied könnte der Send-to-all-Ansatz jetzt tatsächlich funktionieren
(die zurückgeroutete interne Fork wäre nicht mehr passiert). GRAPH_SEND_TO_
ALL_FALLBACK bleibt vorerst trotzdem Default-aus, bis erneut sauber getestet.

---

## v1.5.61 — 2026-07-07 — hotfix: Graph-Send-to-all-Fallback verursachte Mailverlust — hinter Default-aus-Schalter

Live-Test des v1.5.60-Fallbacks auf dem Raspi (Graph-Modus, App ohne
SMTP.SendAsApp) deckte MAILVERLUST auf: der interne Empfänger einer
gemischten Mail erhielt NULL Kopien (per Postfach-Check + Message Trace
verifiziert). Ursache: die interne Fork UNSERER EIGENEN Send-to-all-Kopie
wird von Exchange erneut zum Gateway geroutet (X-Sig-Applied wird bei
Graph-raw-MIME-Submissions an der Transportregel offenbar nicht wirksam —
anders als bei 587-Submissions, wo es nachweislich greift) — und die
Drop-Logik verwarf auch diese Fork. Beide Zustellwege des internen
Empfängers endeten damit am Gateway.

Hotfix: der Send-to-all+Drop-Fallback liegt jetzt hinter
`GRAPH_SEND_TO_ALL_FALLBACK` (Default: AUS, als experimentell markiert).
Standard-Verhalten ohne 587 ist wieder das sichere Header-Scoping
(Zustellung immer korrekt, keine Duplikate, nur Reply-All in reinen
Graph-Deployments unvollständig). Der 587-Weg (SMTP.SendAsApp) bleibt die
produktionsreife Reply-All-Lösung — auf der VM aktiv und getestet.

Offen: Get-MessageTraceDetail-Analyse, warum die Rückroutung der
Send-to-all-Kopie nur die interne Fork betrifft (externe Zustellung der
Kopie kam an) — erst danach ggf. neuer Anlauf für den Graph-only-Fall.

---

## v1.5.60 — 2026-07-07 — feat: Graph-only Reply-All-Fix (Send-to-all + Fork-Drop)

Vervollständigt den Reply-All-Fix für Deployments OHNE SMTP.SendAsApp
(reiner Graph-Modus). Bei bifurkierten Forks, wenn der 587-Pfad nicht
verfügbar ist:

- **Fork mit externen Envelope-Empfängern**: sendet per Graph an die
  VOLLSTÄNDIGE Header-Empfängerliste (Send-to-all) — bei Graph sind
  Zustellung und Anzeige gekoppelt, hier ist das genau richtig: alle
  bekommen die Mail mit kompletter An-Liste, Reply-All funktioniert.
  Message-ID-Dedup (`_is_first_sendmail`) verhindert Doppel-Sends, wenn
  mehrere externe Forks ankommen. Läuft bewusst als EIN direkter
  Graph-Send am imap-Modus-Flow vorbei (der würde die Zustellung wieder
  in APPEND intern + gescopten Graph-Send extern zerlegen).
- **Rein-interne Fork** (alle Envelope-Empfänger im Tenant): wird
  VERWORFEN — ihre Empfänger sind von der Send-to-all-Zustellung der
  Geschwister-Fork abgedeckt. Einfacher als der ursprünglich geplante
  "Duplikat aus Postfach löschen"-Ansatz, weil beide Forks das Gateway
  erreichen (Erkenntnis aus dem 587-Test) — kein Postfach-Eingriff nötig.
- **Leerer Postfach-Cache** (z.B. direkt nach Neustart): konservativer
  Rückfall auf das bisherige Header-Scoping (nie Send-to-all mit
  potenziell unsignierter Fork — Signaturverlust wäre schlimmer als
  unvollständiges Reply-All).

5 Logikpfade unit-getestet (extern→Send-to-all, intern→Drop, normal
unverändert, leerer Cache konservativ, imap-Modus-Bypass).

---

## v1.5.59 — 2026-07-07 — hotfix: Mail-Loop im 587-Pfad + Testergebnis Reply-All-Fix

**Loop (behoben, Commit 3bca56f als Notfall-Hotfix ohne Hook)**: Der
`internal_only_skip`-Pfad (v1.5.56) leitete die rohe Mail OHNE
`X-Sig-Applied`-Markierung weiter. Im Graph-Pfad war das zufällig loop-sicher
(send_via_graph setzt den Header explizit), aber der neue 587-Pfad (v1.5.58)
sendet die Bytes unverändert → Transportregel routete die Fork zurück zum
Gateway → Endlos-Zirkulation (~80 Iterationen à 1,5s zwischen Gateway und
Exchange, live am 2026-07-07 20:14–20:20 UTC). WICHTIG: kein einziges
Duplikat erreichte ein Postfach — die Mail zirkulierte nur im Transport;
nach dem Fix wurde genau EINE Kopie zugestellt. Fix: `mark_as_signed_bytes()`
im Skip-Pfad (wie bei den anderen Passthroughs schon immer).

**Testergebnis 587-Reply-All-Fix (funktioniert)**: SMTP.SendAsApp erteilt,
XOAUTH2-Auth als beliebiger interner Absender bestätigt — OHNE zusätzlichen
Exchange-seitigen Schritt (vorhandene Service-Principal-Registrierung +
FullAccess-Grants vom IMAP-Setup reichen). Gemischte Testmail (Erika →
intern + 2 extern): externe Fork signiert per 587 mit VOLLSTÄNDIGEN
Original-To-Headern zugestellt, interne Fork korrekt einmalig unsigniert.

**Wichtige Erkenntnis-Korrektur zu v1.5.56**: Nach Entfernen der
SentToScope-Bedingung erreicht die interne Fork das Gateway DOCH über den
Connector (bifurkiert, aber beide Forks kommen an) — die frühere Aussage
"Connector transportiert nie interne Empfänger" war durch die damalige
Regel-Bedingung verfälscht. CLAUDE.md entsprechend korrigiert.

---

## v1.5.58 — 2026-07-07 — feat: SMTP-587-Reinject für bifurkierte Mails (Reply-All-Fix, Teil 1)

Löst die in v1.5.56 als "strukturell unlösbar" dokumentierte Allen-antworten-
Einschränkung bei gemischten intern/extern-Empfängern — die Einschätzung war
falsch (User hat zu Recht widersprochen). Recherche-Ergebnis (Graph-Message-
Schema, EWS-SendItem-Schema): Graph sendMail und EWS können Envelope-Empfänger
tatsächlich nicht von den angezeigten To/Cc-Headern entkoppeln — rohes SMTP
kann es aber schon immer (derselbe Mechanismus wie BCC, RFC 5321 §3.3). Für
jedes Produkt mit dieser Anforderung führt daher kein Weg an SMTP vorbei.

Neu:
- `smtp_submit.deliver_outbound_as_sender()`: authentifizierte SMTP-Submission
  (Port 587, XOAUTH2 **als der Absender selbst** — kein Relay-Konto-Umweg,
  Envelope-From = Header-From = echter Absender, SPF/DKIM/DMARC sehen eine
  völlig normale Einreichung). Braucht die Anwendungsberechtigung
  `SMTP.SendAsApp` (Office 365 Exchange Online).
- `reinject._is_bifurcated()`: erkennt Transaktionen, deren To/Cc-Header mehr
  Empfänger listen als der SMTP-Envelope (= Exchange-Bifurkation bei
  gemischten Sends).
- `reinject.send()`: bifurkierte Transaktionen laufen bevorzugt über den
  587-Pfad — Zustellung nur an die Envelope-Empfänger, aber vollständige
  Original-To/Cc-Header bleiben sichtbar → Allen-antworten funktioniert.
  Ohne `SMTP.SendAsApp` (Auth schlägt fehl) sauberer Fallback auf den
  bisherigen Graph-Pfad mit Header-Scoping.

**Noch offen (Teil 2)**: `SMTP.SendAsApp` muss noch in Entra erteilt werden
(explizite Freigabe des Admins erforderlich), danach Live-Test der gesamten
Kette inkl. Loop-Schutz (X-Sig-Applied-Ausnahme der Transportregel muss die
587-resubmittete Mail vor erneutem Gateway-Routing bewahren).

---

## v1.5.57 — 2026-07-07 — fix: Checkbox-Layout, Notification-Mailbox-Name + Dropdown-Auswahl

- **Wartungsmodus/Lexware-Checkboxen**: erschienen höher als der zugehörige
  Text — globales `.settings-row label:first-child { padding-top:6px }`
  kollidierte mit dem lokalen `align-items:center` dieser beiden Zeilen.
  `padding-top:0` auf beiden Labels ergänzt.
- **Notification-Shared-Mailbox-Name**: war hartkodiert
  ("EXOSignatureGateway-Notification"), wird jetzt von `GATEWAY_NAME`
  abgeleitet (alphanumerisch bereinigt + "-Notification"-Suffix). Ändert
  sich der Gateway-Name später, legt der bestehende `Get-Mailbox`-Idempotenz-
  Check im PowerShell-Skript automatisch eine neue Mailbox unter dem neuen
  Namen an, statt die alte stillschweigend weiterzuverwenden.
- **Dropdown nach Erstellung leer**: die frisch angelegte Mailbox war in der
  EXO-Enumeration (`Get-EXOMailbox`) noch nicht sichtbar (Verzeichnis-
  Propagationsverzögerung), daher fehlte sie im nachgeladenen Dropdown bis
  zu einem manuellen Seiten-Reload. Wird jetzt unabhängig von der
  Enumeration immer explizit als Option ergänzt und direkt ausgewählt.

---

## v1.5.56 — 2026-07-07 — feat: Transportregel-Fix für den Duplikat-Bug (Fortsetzung v1.5.54)

Der Code-Fix aus v1.5.54 (Empfänger auf `rcpt_tos` statt MIME-Header
beschränken) hat die Doppelzustellung zwar verhindert, aber ein neues,
echtes Problem aufgedeckt: Externe sahen dann nur noch sich selbst im
An-Feld — Allen-antworten hätte den internen Mitempfänger stillschweigend
ausgeschlossen.

Root Cause tiefer verstanden: JEDE empfängerbezogene Transportregel-
Bedingung (SentToScope, RecipientDomainIs, …) bifurkiert Exchange bei
gemischten Empfängern — unabhängig von der Regel-Priorität oder ob sie
"stoppt" oder "routet". Ein Zwischenversuch (neue Stop-Regel für rein-
interne Mails + SentToScope aus den Gateway-Regeln entfernt) hat sich live
als wirkungslos erwiesen: die neue Regel bifurkiert selbst genauso.

**Endgültiger Fix**: Transportregeln laufen jetzt komplett ohne
empfängerbezogene Bedingung (nur noch `FromMemberOf`) — keine Bifurkation
mehr möglich, jede Mail läuft als eine ungeteilte Transaktion durchs
Gateway. Die "rein intern → nicht signieren"-Entscheidung liegt jetzt im
Gateway-Code selbst (`handler.py`), wo die vollständige, unbifurkierte
Empfängerliste bekannt ist:

- Neue Einstellung `SIGN_INTERNAL_ONLY_MAIL` (Standard: aus) unter
  Einstellungen → Signatur. Wenn aus: Mails, bei denen ALLE Empfänger
  bekannte Postfächer in diesem Tenant sind, werden unverändert
  durchgereicht (kein HTML, kein S/MIME) — entspricht dem alten Verhalten
  vor dieser Änderung.
- Interne Prüfung nutzt `exo_mailboxes.known_addresses()` (nicht-
  blockierender Cache-Snapshot, sicher für den Mail-Hot-Path). Bei leerem
  Cache (noch nicht aufgewärmt) wird sicherheitshalber normal verarbeitet,
  nicht übersprungen.

Vollständige Architektur-Dokumentation der Bifurkations-Problematik in
CLAUDE.md unter "EXO Transport-Routing".

---

## v1.5.55 — 2026-07-07 — fix: Lexware-Formatkorrektur-Haken (und Logging/Let's-Encrypt-Felder) speicherten nie

`POST /api/settings/partial` — der Endpunkt, den der Lexware-Korrektur-Haken
im Erweitert-Tab beim Speichern aufruft — existierte im Backend gar nicht
(404, nie implementiert). Betraf still drei Stellen im selben Tab: Lexware-
Formatkorrektur, Logging-Einstellungen (Level/Aufbewahrung/Zeitzone) und
Let's-Encrypt-Domain/E-Mail — alle drei riefen denselben nicht existierenden
Endpunkt auf. Jetzt als generischer Mehrfeld-Settings-Update ergänzt (analog
zu `/api/maintenance/mode`).

---

## v1.5.54 — 2026-07-07 — fix: Mail kam bei gemischten intern/extern-Empfängern doppelt an

Root Cause (bestätigt per Get-TransportRule + mail_audit.db-Analyse): Die
Transportregel "Route via EXO Signature Gateway" hat die Bedingung
`SentToScope=NotInOrganization` — bei gemischten internen/externen
Empfängern bifurkiert Exchange die Mail: eine Kopie (nur externe Empfänger)
läuft über die Regel zum Gateway, die andere (nur interne Empfänger) wird
direkt zugestellt, komplett am Gateway vorbei — unsigniert, für uns
unsichtbar. Die MIME-Header der Gateway-Kopie enthalten aber weiterhin den
**vollständigen ursprünglichen** Empfängerkreis (Bifurkation trennt nur den
SMTP-Envelope, nicht den Nachrichteninhalt). `graph_reinject.py` hat beim
Senden bisher den Header (`To`/`Cc`) statt des tatsächlichen Envelopes
(`rcpt_tos`) für die Zustellung benutzt — dadurch bekam der interne
Empfänger die signierte Kopie zusätzlich zur bereits direkt zugestellten
unsignierten.

Fix: `toRecipients`/`ccRecipients` (JSON-Pfad `send_via_graph`) und die
To/Cc-Header vor dem Senden (roher MIME-Pfad `send_via_graph_mime`, u.a.
für S/MIME-signierte Mails) werden jetzt auf `rcpt_tos` — den tatsächlichen
Envelope dieser Transaktion — beschränkt. `rcpt_tos` ist unabhängig von
Annahmen über Exchange-Verhalten immer die maßgebliche Quelle: es liefert
nie mehr und nie weniger, als diese eine Transaktion tatsächlich zustellen
soll. Header-Umschreibung erfolgt über denselben bereits produktiv
laufenden byte-genauen Mechanismus wie das bestehende Display-Name-
Stripping (`_strip_display_names`) — reserialisiert nicht über
`email.generator`, daher keine Auswirkung auf CRLF-Formatierung oder eine
bereits vorhandene S/MIME-Signatur (die deckt laut `smime_signer.py` ohnehin
nur den inneren Payload ab, nicht den äußeren Header-Wrapper).

Verifiziert mit gezielten Tests gegen die Original-Bug-Konstellation (intern
+ 2 extern, gemischt in To) sowie einen BCC-artigen Edge-Case — noch nicht
gegen eine echte Live-Zustellung getestet, das folgt als Nächstes.

---

## v1.5.53 — 2026-07-07 — fix: unnötige IMAP-APPEND-Versuche für bekannt externe Empfänger

IMAP APPEND funktioniert grundsätzlich nur für Postfächer im eigenen Tenant —
für externe Empfänger war ein Versuch (inkl. Token-Beschaffung + IMAP-
Verbindung) und die WARNING-Logzeile "all tokens exhausted" also von
vornherein aussichtslos, reines Rauschen im Log. Neue `exo_mailboxes.
known_addresses()` liest den bereits vorhandenen (durch den Scheduler warm
gehaltenen) Postfach-Cache aus, ohne je eine PowerShell-Session auszulösen
(sicher für den Mail-Hot-Path). `deliver_inbound_imap()` überspringt den
Versuch jetzt komplett für Empfänger, die nachweislich kein Postfach in
diesem Tenant sind — Log-Zeile dafür nur noch INFO statt WARNING. Bei leerem
Cache (noch nicht aufgewärmt) bleibt das alte Verhalten (Versuch trotzdem)
erhalten, um keine Regression zu riskieren.

---

## v1.5.52 — 2026-07-07 — feat: Problembeschreibung beim Support-Bundle-Upload

Neues optionales Mehrzeilen-Textfeld im Erweitert-Tab beim "Bundle an Hub
senden" — kurze Problembeschreibung wird mitgeschickt, erscheint beim Hub in
der Admin-Benachrichtigung und einklappbar auf der Kunden-Detailseite.
Button zeigt nach dem Senden einen 60s-Countdown (Hub limitiert serverseitig
ohnehin auf 1 Upload/Minute — Anzeige verhindert nur unnötige 429-Fehler).

---

## v1.5.51 — 2026-07-08 — feat: SwissSign Managed PKI als neues CA-Backend (Gerüst)

Neues Backend `ca_backends/swisssign.py`, gebaut gegen SwissSigns öffentliche
RA-REST-API-Spec (OpenAPI, github.com/SwissSign-AG/RaApi) — analog zu
Sectigo: Reseller-Modus (über EXO Signature HUB) und Direktkauf-Modus
(eigenes RA-Konto: Benutzername/API-Key/Produkt-Referenz/Client-Referenz).
Private Schlüssel wird immer lokal erzeugt, nur der CSR geht raus.

ACME schied als Weg aus — SwissSigns ACME-Endpunkt deckt nur klassische
Server-/TLS-Zertifikate ab (HTTP-01/DNS-01/TLS-ALPN-01), kein RFC-8823-
E-Mail-Challenge für S/MIME. Die REST-API ist damit der einzige Weg, analog
zu Sectigo.

**Achtung**: Gerüst auf Basis der öffentlichen Spec, noch nicht gegen einen
echten RA-Account getestet. Manche SwissSign-Zertifikatsprodukte verlangen
zusätzlich zur Domain-Validierung eine Postfach-Bestätigung per Link
(`isEmailBoxValidationRequired`) — ob das RA-Produkt das braucht, ist noch
offen; falls ja, ist synchrone Ausstellung nicht möglich und es müsste auf
Polling umgestellt werden.

Neu im Anbindung-Tab: "Zertifizierungsstelle"-Dropdown zeigt jetzt SwissSign
als Option (vorher deaktiviert/"bald"), eigener Direktkauf-Konfigurationsblock
mit Verbindungstest, analog zu Sectigo.

---

## v1.5.50 — 2026-07-08 — legal: Lizenz-Kontaktadresse korrigiert

Kontaktadresse in LICENSE.md/README.md/README.de.md von privat3@example.net auf
alexander@example.com geändert.

---

## v1.5.49 — 2026-07-07 — legal: Community Edition — kostenlos bis 100 Postfächer

LICENSE.md, README.md und README.de.md ergänzt: PolyForm Internal Use License
bleibt Basis, zusätzlich ein "Community Edition"-Feld-of-Use-Abschnitt —
kostenlos bis 100 Postfächer, darüber kommerzielle Lizenz erforderlich
(Kontakt: privat3@example.net). Kein Code-/Verhaltensänderung, reine
Lizenz-/Doku-Klarstellung, bevor das Repo öffentlich anders interpretiert
werden könnte.

---

## v1.5.48 — 2026-07-07 — fix: "Lokaler Schlüssel" fälschlich bei KV-migrierten Schlüsseln mit Backup

`_has_local_key()` nutzte `get_signing_paths(..., allow_backup=True)` — das
zählt auch `key.pem.bak` (Backup-Kopie eines nach Key Vault migrierten
Schlüssels) als "lokal". Bei Alexander: nur `cert.pem` + `key.pem.bak`
vorhanden (kein `key.pem`) — der Schlüssel liegt also tatsächlich in Key
Vault, der Health-Check zeigte aber "Key Vault: skip — Lokaler Schlüssel,
nicht in Key Vault" (Rückwärts-Aussage). Jetzt `allow_backup=False`: nur ein
echtes `key.pem` zählt als lokal, ein `key.pem.bak` löst den kv_sign-Test
korrekt aus.

---

## v1.5.47 — 2026-07-07 — fix: Aussteller-Anzeige zu spärlich (nur CN)

v1.5.46 zeigte beim Aussteller nur die CN (z.B. "IRE1") — zu wenig, welche CA
das ist, war so gar nicht erkennbar (z.B. "CASTLE"). `_friendly_issuer()`
zeigt jetzt CN + Organisation + Land (z.B. "IRE1, CASTLE Platform, ES"):
in der Liste bis 100 Zeichen, sonst Fallback auf nur CN (Platzgründe);
im Detail-Modal immer die volle Kombination (genug Platz vorhanden).

---

## v1.5.46 — 2026-07-07 — fix: Aussteller-CN statt Slot-Hash + Guthaben-Warnung bei 0€

**Aussteller zeigte eine "Nummer"**: In der Zertifikatsliste stand neben dem
Subject der interne Slot-Hash (z.B. "2e64d57d88c67ba2") — die Spalten-
überschrift heißt aber "Subject / Aussteller". `_cert_info()` berechnete gar
keinen Aussteller. Jetzt: `_friendly_issuer()` liefert die CN der
ausstellenden CA (z.B. "IRE1" bei CASTLE Staging statt Slot-Hash). Im
Detail-Modal wurde der Aussteller zusätzlich vereinfacht — vorher CN+Org+Land
verkettet, jetzt nur die CN (wie gewünscht).

**Grüner Haken trotz 0€ Guthaben**: Der Status-Punkt bei "Guthaben aufladen"
im Anbindung-Tab zeigte ✓ sobald `cert_issuing_enabled` aktiv war — unabhängig
vom tatsächlichen Guthaben. Nach einer Erstattung (Guthaben = 0€) blieb der
Haken grün, obwohl der nächste Zertifikatsbezug mangels Guthaben fehlschlagen
würde. Zeigt jetzt ⚠ (gelb) + Hinweistext, wenn das Guthaben den
Zertifikatspreis unterschreitet (bei `CERT_PRICE_CENTS=0`, also ohne
Guthaben-Sperre, bleibt es beim grünen Haken).

---

## v1.5.45 — 2026-07-07 — content: Anbindung-Intro erwähnt Partnerunternehmen

Einleitungstext ergänzt: "EXO Signature HUB ist ein Dienst von Alexander
Zarenko - IT Consulting und autorisierten Partnerunternehmen." — bereitet
den Text auf mögliches künftiges Partner-Wachstum vor. Beliebige Hub-URLs
waren bereits vorher über die Dropdown-Option "…andere" eintragbar.

---

## v1.5.44 — 2026-07-07 — content: Anbindung-Tab nennt "EXO Signature HUB" statt "Anbieter"

Einleitungstext neu formuliert; alle weiteren Stellen im Tab, die sich auf
den Dienst selbst beziehen (verbunden/registriert/gekündigt/benachrichtigt
etc.), nennen jetzt "EXO Signature HUB" statt der generischen Bezeichnung
"Anbieter". Die Erwähnung "kommerzieller Anbieter" (Zertifizierungsstellen
wie Sectigo) bleibt unverändert — bezieht sich auf etwas anderes.

---

## v1.5.43 — 2026-07-07 — fix: Auto-Enroll-/ACME-Fehlermeldungen im Header umbrechen statt abschneiden

Die Fehlertexte im `acme-status-…`-Span (Auto-Enroll-Fehler seit v1.5.42,
sowie laufende ACME-Order-Fehler) wurden bei ~55–60 Zeichen abgeschnitten
(„…" + Tooltip für den vollen Text). Jetzt Zeilenumbruch statt Kürzung —
voller Text direkt sichtbar, kein Hover mehr nötig.

---

## v1.5.42 — 2026-07-07 — fix: Auto-Enroll-Fehler zurück in den Header (statt Lifecycle-Bereich)

v1.5.41 hatte die Fehlermeldung sichtbar gemacht, indem der einklappbare
Lifecycle-Bereich beim Anzeigen automatisch aufklappt — funktional korrekt,
aber die ursprüngliche Position direkt neben dem
Auto-Enroll-Button im Karten-Header (dort, wo auch der laufende ACME-Order-
Status erscheint), trotz weniger Platz dort. `startAutoEnroll()` zeigt
Fehler jetzt kompakt (mit Tooltip für den vollen Text) im vorhandenen
`acme-status-…`-Span an statt im Lifecycle-Ergebnis-Feld.

---

## v1.5.41 — 2026-07-07 — fix: Auto-Enroll-Fehlermeldung im eingeklappten Lifecycle-Bereich versteckt

Der Auto-Enroll-Button sitzt im immer sichtbaren Karten-Header, die
Ergebnis-Meldung (`lc-result-…`) liegt aber im einklappbaren
"Lifecycle / Auto-Enroll-Einstellungen"-Bereich — bei Fehlern (z. B. "Sectigo-
Reseller-Zugang am Hub nicht konfiguriert") sah es aus, als würde nichts
passieren, wenn der Bereich zugeklappt war. `_lcResultEl()` klappt den
`<details>`-Bereich jetzt automatisch auf, sobald er die Meldung anzeigt.

---

## v1.5.40 — 2026-07-07 — fix: Auto-Enroll-Button nach Backend-Wechsel wieder grau (JS-seitig)

Der Server-seitige Fix in v1.5.39 (Auto-Enroll nicht mehr hart auf CASTLE
beschränkt) hatte ein clientseitiges Gegenstück übersehen: `_onBackendChange()`
im Backend-Dropdown schaltete den Button live per JS um — und zwar mit
derselben hartcodierten `=== 'castle_acme'`-Prüfung. Wechselte man im Dropdown
zu Castle und zurück zu Sectigo, überschrieb dieser JS-Handler den korrekten
Server-Zustand wieder mit "ausgegraut", bis man die Seite neu lud. Jetzt nutzt
auch der JS-Handler die echte Backend-Capability (`_BACKEND_CAPS`, aus
derselben Registry wie beim Seitenaufbau) statt eines hartcodierten Namens.

---

## v1.5.39 — 2026-07-07 — fix: Auto-Enroll-Button fälschlich auf CASTLE beschränkt

`/smime` prüfte für den "Auto-Enroll"-Button hart auf `backend == 'castle_acme'`
statt die tatsächliche Backend-Fähigkeit (`can_auto_renew()` + `is_ready()`,
beide bereits in `backends` im Template-Context vorhanden). Sectigo unterstützt
Auto-Enroll (Sectigo SCM REST API) und war trotz vollständig erfüllter
Voraussetzungen (Hub registriert, `is_ready()==True`) permanent ausgegraut.
Button prüft jetzt generisch über die Backend-Registry; Tooltip zeigt bei
fehlenden Voraussetzungen den echten `not_ready_reason` statt einer pauschalen
"Nur mit CASTLE"-Meldung.

---

## v1.5.38 — 2026-07-07 — feat: Notification-Shared-Mailbox + Dashboard-Plausibilität + Mobile-Subnav

**Neu**: Absender-Dropdown bei Benachrichtigungen hat jetzt die Option "Neue
Shared Mailbox anlegen" — legt `EXOSignatureGateway-Notification` per
`New-Mailbox -Shared` in EXO an (idempotent) und übernimmt sie direkt als
Absender-Kandidat, ohne dass man vorher manuell ein Postfach anlegen muss.

**Fix Dashboard-Plausibilität**: Die Zeilen "Graph sendMail", "Key Vault Sign"
und "Certs harvested" (vormals "Certs geharvestet") verlinkten mit leerem
Action-Filter auf das Mail-Protokoll-Modal — diese drei Zähler zählen
technische API-Aufrufe (mehrere pro Mail möglich, auch 0 trotz erfolgreicher
Verarbeitung), nicht einzelne Mail-Aktionen. Das Modal zeigte deshalb
irreführend beliebige Mails des Tages statt tatsächlich zusammengehöriger
Treffer (z. B. 3 "Key Vault Sign"-Hits → 4 angezeigte Mails, 3 davon ohne
KV-Bezug). Diese drei Zellen sind jetzt bewusst nicht mehr anklickbar.

**Diagnose-Härtung**: `fallback`-Zähler und Mail-Protokoll konnten historisch
auseinanderlaufen (ein Fallback-Event am 2026-07-01 zählte mit, erzeugte aber
keine mail_log-Zeile — Ursache im Nachhinein nicht mehr rekonstruierbar, da
der Schreibfehler bisher komplett stumm verschluckt wurde). `_audit()` in
handler.py und `mail_audit.log_event()` loggen Fehlschläge jetzt als WARNING,
damit ein künftiges Divergieren nachvollziehbar bleibt.

**Fix Mobile**: Die Einstellungen-Unternavigation (Allgemein/Signatur/S-MIME/…)
war horizontal scrollbar — beim vertikalen Wischen auf dem Handy rutschte die
Leiste seitlich mit. Verhält sich jetzt wie das Hauptmenü: bricht auf
Mobilgrößen in feste Zeilen um, kein Scroll-Einfangen mehr.

---

## v1.5.37 — 2026-07-06 — fix: Gateway-Audit-Log inline statt leerer neuer Tab

Der Link "Gateway-Audit-Log JSON öffnen" wirkte kaputt, weil das Log meist
leer ist (nur befüllt bei automatischen Health-Check-Fixes) — ein leeres
JSON-`[]` in neuem Tab sieht wie ein Fehler aus. Jetzt ein "Gateway-Audit-Log
anzeigen"-Button (analog zum bestehenden Health-Rohdaten-Button auf derselben
Karte) mit klarer Leer-Meldung statt bloßem `[]`. Das Dashboard-Audit-Modal
("Mail-Protokoll") wurde bewusst nicht wiederverwendet — andere Datenquelle
(mail_audit.db statt GATEWAY_AUDIT_LOG) und andere Struktur (Paging/Filter);
das bestehende Inline-Muster direkt daneben passte konsistenter.

## v1.5.36 — 2026-07-06 — fix: veralteten "CASTLE ACME ohne ACS"-Erklärblock im Erweitert-Tab entfernt

## v1.5.35 — 2026-07-06 — fix: S/MIME-Erklärtext gekürzt + Anbieter-neutral

Von 5 auf 4 kürzere Sätze; "CASTLE ACME" durch "die konfigurierte
Zertifizierungsstelle" ersetzt (Sectigo und weitere Backends existieren
inzwischen); Detail zu Dateisystemberechtigungen (600) entfernt — steht
bereits ausführlicher unter Einstellungen -> S/MIME.

## v1.5.34 — 2026-07-06 — fix: Überschrift "S/MIME Zertifikate" -> "S/MIME"

## v1.5.33 — 2026-07-06 — fix: Key-Vault-Signiertest lief fälschlich für Postfächer mit rein lokalem Schlüssel

Der kv_sign-Check prüfte nur "ist Key Vault GLOBAL konfiguriert" + "ist S/MIME
aktiv" — nicht, ob DIESES Postfach seinen Signierschlüssel tatsächlich im
Vault hat. Für ein Postfach mit rein lokalem Schlüssel (nie migriert) versuchte
der Check trotzdem einen KV-Signiertest und scheiterte mit einem alarmierenden
"HTTP 404 KeyNotFound" — obwohl das lokale Signieren einwandfrei funktioniert.
Neuer Helper _has_local_key() (gleiche Logik wie smime_key-Check) — kv_sign
wird jetzt korrekt übersprungen ("Lokaler Schlüssel — nicht in Key Vault"),
wenn kein lokaler Schlüssel fehlt UND kein KV-Schlüssel existiert.

## v1.5.32 — 2026-07-06 — perf: Postfächer laden von ~7-31s auf <0,1s — proaktives Cache-Warmhalten

Gemessen: Get-EXOMailbox selbst ist schnell, die Verzögerung kam fast komplett
vom Aufbau der EXO-PowerShell-Session (Modul laden + Zertifikat-Auth, ~30s
kalt) — nicht von der Postfach-Anzahl (19 Postfächer luden beim Cache-Hit in
0,03-0,06s). Skaliert also nicht linear schlecht mit mehr Postfächern, aber
jeder kalte Klick war trotzdem unangenehm langsam.

Fix: der Gateway-eigene Scheduler (läuft ohnehin alle 60s im Hintergrund)
wärmt den exo_mailboxes-Cache jetzt proaktiv vor — einmal beim Start (im
ersten Tick) und danach alle 45 Minuten (vor Ablauf der 1h-Cache-TTL). Ein
Admin-Klick auf "Postfächer laden" trifft dadurch praktisch immer den warmen
Cache. Zusätzlich: die Ladeanzeige erklärt nach 3s Wartezeit, was passiert
("Verbinde mit Exchange Online…"), falls doch mal ein kalter Fall auftritt
(z.B. kurz nach einem Neustart).

## v1.5.31 — 2026-07-06 — feat: Bulk-Aktionen kompakter — "Signatur/S-MIME aktivieren: Alle | Kein"

Vier Buttons ("Alle für Signatur aktivieren/deaktivieren", "Alle für S/MIME
aktivieren/deaktivieren") zu zwei kompakten Label+Alle/Kein-Gruppen
zusammengefasst. Reine Anzeige-Optimierung, Funktion (setAllVisible)
unverändert.

## v1.5.30 — 2026-07-06 — fix: Guid-"Leichen" auf der S/MIME-Seite (Nachwirkung des MAILBOX_CONFIG-Refactors)

Sechs Stellen behandelten den MAILBOX_CONFIG-Schlüssel weiterhin direkt als
E-Mail-Adresse, obwohl er seit v1.5.5 eine ExchangeGuid sein kann (guid-keyed
Einträge nach dem Postfach-Refactor). Auf der S/MIME-Seite erschienen dadurch
zwei zusätzliche "Postfächer" mit dem rohen Guid als Name und ohne Zertifikat
(smime_store fand naturgemäß kein `data/smime/<guid>/`-Verzeichnis) — nicht
entfernbar, da es keine echten Einträge waren. Betraf außerdem den Key-Vault-
Status-Refresh, die Bookings-URL-Abfrage, den Add-in-Taskpane und die Add-in-
Vorlagenliste (dort silent statt sichtbar: Konfiguration wurde für guid-
gekeyte Postfächer schlicht nicht gefunden). Alle sechs Stellen nutzen jetzt
mailbox_match.match_sender()/configured_addresses() zur korrekten Auflösung.

## v1.5.29 — 2026-07-06 — fix: Zwei veraltete Button-Beschriftungen korrigiert

„Postfächer aus Graph laden" → „Postfächer laden" (läuft seit v1.5.19 über EXO,
nicht mehr Graph). „In EXO speichern (DG + Transportregel aktualisieren)" →
„In EXO speichern (DG aktualisieren)" — der Button ändert NIE die Transportregel,
nur die DG-Mitgliedschaft (bestätigt, keine Funktionsänderung, nur die
irreführende Beschriftung entfernt).

## v1.5.28 — 2026-07-06 — feat: Postfächer-Tabelle alphabetisch nach Name sortiert

/api/mailboxes lieferte die EXO-interne (praktisch beliebige) Reihenfolge ohne
jede Sortierung. Jetzt case-insensitiv alphabetisch nach Anzeigename (Fallback
E-Mail, falls kein Name) sortiert — inkl. der konfigurierten, von EXO nicht
zurückgelieferten Einträge.

## v1.5.27 — 2026-07-06 — feat: Mini-Copy-Buttons (Entra-Stil) für Domains/IDs/Keys/Ticket-IDs

Kleiner Copy-to-Clipboard-Button neben allen Feldern, die ein Gateway-Admin
typischerweise kopieren möchte: Gateway-ID, DNS-TXT-Verifizierung (Name+Wert,
auch bei ausstehenden Domains), Azure/Entra-IDs im Einrichtungs-Assistenten
(Tenant-ID, App-IDs, Redirect-URIs, Tenant-Domain, EXO-Smarthost, Key-Vault-URL),
der komplette SSH-Migrations-Befehlsblock (kopiert den ganzen Block, nicht nur
eine Zeile), App-ID + Zertifikat-Thumbprint im Erweitert-Tab, S/MIME-
Zertifikat-Seriennummer, Support-Upload-Ticket-ID. Zentrale Infrastruktur in
base.html (Event-Delegation, funktioniert auch für JS-nachträglich eingefügte
Elemente) + copy-btn-CSS in style.css.

## v1.5.26 — 2026-07-06 — fix: Renewal-Link hatte fälschlich :8080 + lange URLs sprengten die Alert-Box

_get_gateway_url() hängte bei fehlendem GATEWAY_EXTERNAL_URL fälschlich ":8080"
an die LE_DOMAIN an — das ist nur der interne Container-Port (docker-compose
mappt Host-443 → Container-8080), von außen ist immer Standard-HTTPS (443)
korrekt. Produktiv-Symptom: Renewal-Benachrichtigung enthielt
"https://sig.example.com:8080/smime/renew/…" statt der korrekten URL ohne Port.
Zusätzlich: .alert-Boxen hatten kein Wortumbruch-Handling — eine lange URL
(z.B. dieser Renewal-Link) sprengte die Box seitlich statt umzubrechen. Fix:
overflow-wrap:anywhere + max-width:100%.

## v1.5.25 — 2026-07-06 — fix: Domain-Verifizierung übersteht Seiten-Refresh ("Jetzt prüfen" bleibt sichtbar)

Ausstehende Domain-Verifizierungen zeigen jetzt direkt in der Domains-Liste
einen "Jetzt prüfen"-Button (mit Record-Namen) — verschwindet nicht mehr nach
einem Seiten-Refresh (vorher nur client-seitiger State). Kombiniert mit der
Hub-seitigen Idempotenz (v0.9.5): erneutes Anfordern überschreibt den bereits
im DNS veröffentlichten Token nicht mehr.

## v1.5.24 — 2026-07-06 — fix: Mobile Autokorrektur/Autokapitalisierung bei Domains, Benutzernamen, IDs deaktiviert

27 Text-Eingabefelder (Anbindung, Login, Erweitert-Tab, Einrichtung) hatten keine
autocapitalize/autocorrect-Attribute — mobile Tastaturen (v.a. iOS Safari)
großschrieben automatisch den ersten Buchstaben von Domains, Benutzernamen,
Tenant-/Client-IDs, Ressourcennamen etc. Betroffen u.a.: Anbieter-Adresse,
Hub-E-Mail, API-Keys, Domain-Verifizierung, Sectigo-Zugangsdaten, lokaler
Benutzername, LE-Domain, Hostname, Bootstrap-Client-ID, Key-Vault-Namen.
Namens-/Adressfelder (Ansprechpartner, Rechnungsadresse, Firma) bewusst
unverändert gelassen — dort ist normale Großschreibung erwünscht.

## v1.5.23 — 2026-07-06 — fix: Header-Badge zeigte irreführend "eingerichtet" statt echter Berechtigung + Rechnungsstellung als Antrag

- Der Zertifikatsbezug-Header-Badge prüfte bisher nur "ist irgendeine Hub-
  Verbindung konfiguriert" (immer grün nach Verbinden) statt der echten
  Bezugsberechtigung — und wurde von "Aktualisieren" nie neu berechnet (rein
  serverseitig beim Seitenladen gerendert). Jetzt JS-getrieben aus der echten
  Eligibility-Antwort, aktualisiert sich korrekt mit "Aktualisieren".
- Abrechnungsdaten-Karte erscheint erst, wenn billing_mode=invoice freigegeben
  ist. Prepaid-Kunden sehen stattdessen "Rechnungsstellung beantragen" — der
  Antrag landet im Hub, der Anbieter wird per Mail benachrichtigt, Freigabe
  bleibt manueller Schritt.

## v1.5.22 — 2026-07-06 — feat: Abrechnungsdaten per Selbstbedienung erfassbar

Neue Karte „Abrechnungsdaten" im Zertifikatsbezug: Firma/Rechnungsadresse (Pflicht)
+ USt-IdNr/Ansprechpartner (optional), direkt vom Kunden erfassbar statt nur über
den Hub-Admin. Schließt die letzte Lücke in der Selbstbedienungskette
(Terms → Abrechnungsdaten → Domain → Guthaben → vollständige Bezugsberechtigung
ohne Admin-Eingriff).

## v1.5.21 — 2026-07-06 — feat: DNS-TXT-Domain-Verifizierung + vollständige Kündigung + AGB erneut ansehen + Aktualisieren-Feedback

- Neue Karte „Verifizierte Domains" im Zertifikatsbezug: Domain eingeben →
  TXT-Eintrag anfordern → Hub prüft per DNS-Lookup. Ersetzt die zu schwache
  automatische Domain-Freigabe per E-Mail-Bestätigung (siehe Hub v0.9.0).
- „Anbindung entfernen" fragt jetzt zusätzlich, ob das Konto beim Anbieter
  vollständig gekündigt werden soll (inkl. Zertifikatsbezug + Guthaben-
  Rückerstattung) oder nur dieses Gateway getrennt wird (Konto bleibt bestehen).
- Nutzungsbedingungen können nach der Akzeptanz jederzeit erneut angesehen
  werden („Text ansehen"-Link neben dem Akzeptiert-Status).
- „Aktualisieren"-Button zeigt jetzt sichtbares Feedback ("✓ Aktualisiert HH:MM:SS").
- Aufräumen: doppelt vorhandene certTopup()-Funktion entfernt.

## v1.5.20 — 2026-07-06 — fix: Scheduler-Auto-Renewal umgeht den S/MIME-Enrollment-Guard nicht mehr

Der periodische Renewal-Scheduler rief `backend.initiate_renewal` bisher direkt
auf, ohne den in v1.5.2 eingeführten Guard (MAILBOX_CONFIG[email].smime muss
True sein). Betraf beide CA-Backends (CASTLE + Sectigo) gleichermaßen — relevant
insbesondere für Sectigo, dessen Reseller-API im Gegensatz zu CASTLEs ACME
email-reply-00 KEINE eigene Mailbox-Challenge pro Order hat und sich stattdessen
auf eine einmalige Organisation/Person-Validierung im SCM-Konto verlässt. Wird
S/MIME für ein Postfach nachträglich deaktiviert, versucht der Scheduler jetzt
keine automatische Erneuerung mehr, sondern fällt auf die manuelle
Benachrichtigung zurück.

## v1.5.19 — 2026-07-06 — feat: GUID-Refactor Schritt 4 — Postfächer/Health-Check auf EXO statt Graph umgestellt

Wie vor ~20h angekündigt: die Graph-Heuristiken für Postfach-Enumeration sind auf
`exo_mailboxes` (Get-EXOMailbox, autoritativ) umgestellt.

- Health-Check „Graph-Benutzer/Lizenz aktiv" ersetzt durch „EXO-Postfach" —
  prüft Existenz via exo_mailboxes.resolve_guid() statt Graph assignedPlans.
  Behebt Falschwarnung „Keine aktive Exchange-Lizenz" bei Shared Mailboxes
  (die naturgemäß keine Lizenz haben, aber valide EXO-Postfächer sind).
- `/api/mailboxes` (Postfächer laden) nutzt jetzt exo_mailboxes statt der
  Graph-/users-Heuristik (Lizenz-Rateverfahren + Inbox-Probing entfällt).
- „Postfachliste neu laden" (Benachrichtigungs-Absender in Einstellungen/
  Signatur) ebenfalls auf exo_mailboxes umgestellt (as_sender_list()).
- graph_client.list_mailboxes/list_sender_mailboxes/_verify_mailboxes_batch/
  invalidate_sender_mailboxes_cache entfernt (nach Umstellung unbenutzt).

## v1.5.18 — 2026-07-06 — feat: AGB-Dialog + Anbieter-Adresse-Dropdown + reduzierte UI nach Verbindung

„Nutzungsbedingungen akzeptieren" öffnet jetzt einen Dialog mit dem vollständigen
Text (vom Hub geladen, GET /api/hub/cert/terms → /api/cert/terms), erst nach
„Akzeptieren" im Dialog wird der Antrag gestellt. Anbieter-Adresse ist ein
Dropdown (sighub.zarenko.net voreingestellt, „…andere" für freie Eingabe). Sobald
das Gateway registriert ist, blendet die Anbindung-Karte Adress-/E-Mail-/Name-
Felder, Speichern/Verbinden/Bestätigung-prüfen sowie API-Key-Eingabe+Button aus —
übrig bleiben Status/Entfernen + Gateway-ID.

## v1.5.17 — 2026-07-06 — feat: Zertifikatsbezug als 2-Schritte-Flow (Terms → Guthaben, automatisch)

Der Anbindung-Tab zeigt den Cert-Bezug jetzt als zwei aufeinander aufbauende
Schritte: (1) Nutzungsbedingungen akzeptieren — das IST der Antrag, kein
separates „Beantragen" mehr — schaltet (2) Guthaben aufladen frei. Sobald
Guthaben geladen ist, wird der Zertifikatsbezug automatisch freigeschaltet
(Hub-seitig, keine manuelle Freigabe nötig). „Abbestellen" erscheint erst,
sobald der Bezug aktiv ist, mit Hinweis auf Guthaben-Rückerstattung. Der alte
„Kostenpflichtigen Cert-Bezug beantragen"-Button + hub_client.cert_register()
und der zugehörige Endpoint sind entfernt (unbenutzt/überflüssig).

## v1.5.16 — 2026-07-06 — feat: „Anbindung entfernen" deaktiviert das Gateway beim Hub

hub_client.disconnect meldet dem Hub POST /api/gateway/deactivate (per Gateway-ID),
bevor der lokale Key gelöscht wird → das Gateway wird beim Hub inaktiv gesetzt,
das Kundenkonto bleibt. Ohne aktives Gateway sind Upload + Cert dort inaktiv.

## v1.5.15 — 2026-07-06 — feat: Eligibility zeigt „∞" bei unlimitiertem Monatskontingent

Bei monthly_limit=0 (unlimitiert) zeigt der Anbindung-Tab „X/∞" statt „X/0".

## v1.5.14 — 2026-07-06 — feat: eigene Gateway-ID im Anbindung-Tab anzeigen

/api/hub/config liefert gateway_id; die Anbindung-Karte zeigt „Diese Gateway-ID".

## v1.5.13 — 2026-07-06 — fix: Anbindung-Poll — Endlosschleife bei bereits verbundenem Gateway behoben

„Jetzt prüfen"/Auto-Poll loopte endlos, wenn kein Claim-Token mehr existierte
(bereits verbunden / Token verbraucht). Der Poll beendet jetzt terminale Zustände
sauber: bei registriertem Gateway → „bereits verbunden" + Reload, sonst Hinweis
„erneut Verbinden". Nur `pending_confirmation` zählt weiter runter.

## v1.5.12 — 2026-07-06 — fix: HTML-Seiten mit Cache-Control: no-store (kein veraltetes UI/JS nach Update)

Middleware setzt auf text/html-Antworten `Cache-Control: no-store`. Verhindert,
dass der Browser eine alte UI-Version (z.B. ohne Countdown) aus dem Cache zeigt.

## v1.5.11 — 2026-07-06 — fix: HUB_CLAIM_TOKEN + GATEWAY_ID in settings DEFAULTS (Selbstbedienung war kaputt)

settings_store.update() akzeptiert nur Keys aus DEFAULTS — die neu eingeführten
HUB_CLAIM_TOKEN (Claim-Token-Relay) und GATEWAY_ID (Gateway-Tracking) fehlten dort
und wurden bei jedem update() STILL verworfen. Folge: der Claim-Token wurde nie
persistiert → poll_claim fand ihn leer → das Gateway holte den Key nie ab („nichts
passiert"), und GATEWAY_ID wurde bei jedem Hub-Call neu erzeugt. Beide Keys jetzt in
DEFAULTS → Selbstbedienung + stabile Gateway-Identität funktionieren.

## v1.5.10 — 2026-07-06 — feat: Anbindung — sichtbarer Countdown bis zur nächsten Bestätigungs-Prüfung

Der „Verbinden"-Warte-Zustand zeigt jetzt „Nächste automatische Prüfung in Xs" mit
sekündlichem Countdown. Auto-Poll alle 5s, solange die Seite offen ist (kein 5-Min-
Limit mehr). „Jetzt prüfen" bleibt als Sofort-Check.

## v1.5.9 — 2026-07-06 — fix: Anbindung-Poll refresh-fest (setzt bei claim_pending fort)

/api/hub/config liefert `claim_pending`; die Anbindung-Seite startet den Claim-
Poll beim Laden automatisch neu, wenn eine Bestätigung aussteht. Damit „bricht"
ein Refresh/Tab-Wechsel den Selbstbedienungs-Flow nicht mehr — der Key wird
geholt, sobald die E-Mail bestätigt ist.

## v1.5.8 — 2026-07-06 — fix: Gateway-SSO-Login im selben Tab (statt neuer Tab)

startSsoLogin navigiert jetzt das aktuelle Fenster (window.location) zum Microsoft-
Login statt window.open(_blank). Der Button erscheint ohnehin nur, wenn der aktuelle
Host = SSO-Host ist, daher kommt der Callback sicher zurück — same-tab wie beim Hub.

## v1.5.7 — 2026-07-06 — feat: Selbstbedienungs-Anbindung — „Verbinden" + Claim-Token-Key-Relay + Entfernen

Der Anbindung-Tab hat jetzt „Verbinden": Registrierung mit Claim-Token → der Hub
schickt eine Bestätigungsmail; nach dem Klick auf den Link zieht das Gateway den
API-Key automatisch (poll_claim, /api/hub/claim) — kein Copy-Paste mehr. Manueller
Key-Eintrag bleibt als Fallback. Neu: „Anbindung entfernen" (hub_client.disconnect,
/api/hub/disconnect) und „Zertifikatsbezug abbestellen" (cert_opt_out,
/api/hub/cert/opt-out).

## v1.5.6 — 2026-07-05 — feat: Gateway identifiziert sich beim Hub (X-Gateway-Id/Host/Version)

hub_client sendet auf allen authentifizierten Hub-Calls die Gateway-Identität:
`X-Gateway-Id` (stabile UUID in Setting GATEWAY_ID), `X-Gateway-Host`,
`X-Gateway-Version`. Der Hub trackt damit pro Kunde, welche(s) Gateway(s)
dahinterstehen (mehrere pro Kunde möglich).

## v1.5.5 — 2026-07-05 — feat: MAILBOX_CONFIG ExchangeGuid-Anker verdrahtet (Hot-Path + Guard + UI + Apply)

`mailbox_match.py`: address→cfg Reverse-Index, versteht e-mail- UND guid-keyed
(rückwärtskompatibel, matcht auch Aliase → überlebt Rename/Adressänderung).
handler.py (Signier-Match), Enrollment-Guard, health_check und der Postfächer-GET
lösen jetzt darüber auf. `/api/mailboxes/save` schreibt guid-keyed (ExchangeGuid +
known_addresses, graceful E-Mail-Fallback wenn EXO nicht auflöst). Neuer Apply-
Endpoint `/api/mailboxes/migrate/apply`. Docstring-Korrektur: der Postfächer-
Speichern-Button ändert nur die DL-Mitgliedschaft, NICHT die Transportregel.

## v1.5.4 — 2026-07-05 — feat: MAILBOX_CONFIG-Migration (guid) + Dry-Run-Preview (read-only)

`mailbox_migrate.plan_migration`: e-mail-keyed MAILBOX_CONFIG → ExchangeGuid-keyed
mit `known_addresses`-Cache; verschmilzt Einträge, die auf dieselbe Mailbox zeigen
(Alias→Primär, z.B. erika.mustermann@ + erika@ → eine Guid, Policy-Flags OR-gemergt),
und flaggt nicht auflösbare Einträge als `_orphan` (nichts geht verloren). Neuer
read-only Endpoint `GET /api/mailboxes/migrate/preview` zeigt den Plan gegen Live-EXO
— schreibt NICHTS. Kein Apply, solange handler.py noch e-mail-keyed matcht.

## v1.5.3 — 2026-07-05 — feat: exo_mailboxes.py — autoritative Postfach-Enumeration (EXO, ExchangeGuid)

Fundament für den MAILBOX_CONFIG-GUID-Refactor: neues Modul `exo_mailboxes.py`
listet echte Postfächer autoritativ über EXO `Get-EXOMailbox` (User- + Shared),
liefert **ExchangeGuid** + alle SMTP-Adressen, und löst `email→ExchangeGuid` für
jeden Alias auf (`resolve_guid`). Ersetzt perspektivisch die Graph-Heuristik
(`/users`-Filter + Inbox-Probing). Gecacht (TTL 1h), EXO-Aufruf nur außerhalb des
Hot-Paths. Noch NICHT verdrahtet — reines Fundament, getestet (Parsing inkl.
String/Array-Normalisierung, Alias-/Case-Auflösung).

## v1.5.2 — 2026-07-05 — fix: Enrollment-Guard — Zertifikatsbezug nur für S/MIME-aktivierte Postfächer

Ein ACME-Enrollment ist jetzt nur noch erlaubt, wenn das Postfach in
`MAILBOX_CONFIG` mit `smime=true` aktiviert ist. Vorher konnte für jede Identität
mit CA-Backend ein Zert gezogen werden — unabhängig davon, ob das Postfach
überhaupt signiert (Verschwendung/Missbrauch, besonders da Enrollment über den Hub
kostenpflichtig ist). Erzwungen im Kern (`acme_state.initiate_acme_order`, vor jeder
Account-/Order-Erzeugung → keine Seiteneffekte bei Blockade) via neuer Exception
`EnrollmentNotAllowed`; zusätzlich saubere 400-Frühabweisung im Initiate-Endpoint.
Hinweis: Der Check ist aktuell e-mail-keyed; im geplanten GUID-Anker-Refactor
wandert er auf den stabilen Identifier.

## v1.5.1 — 2026-07-05 — feat: Anbindung-Tab — Prepaid-Guthaben anzeigen + „Aufladen" (Stripe)

Der Zertifikatsbezug zeigt jetzt das Prepaid-Guthaben des Hub-Kontos + Preis pro
Zertifikat und bietet einen „Guthaben aufladen"-Button (freier Betrag), der eine
Stripe-Checkout-Seite öffnet. Bei billing_mode=invoice wird stattdessen „Rechnung
(nach Vertrag)" angezeigt. hub_client.cert_topup() + /api/hub/cert/topup; die
eligibility-Antwort des Hubs liefert billing_mode/balance_cents/cert_price_cents/
stripe_enabled mit.

## v1.5.0 — 2026-07-05 — release: Erstes stabiles Release

Erste offizielle stabile Version. Inhaltlich identisch zu 1.4.413 (nur Versions-Bump):
bewusster Minor-Bump als Meilenstein-Nummer für das erste öffentliche GitHub-Release —
statt der vom Auto-Bump-Hook aufgelaufenen Patch-Zahl `1.4.413`. Kein Breaking Change;
die 2.0 bleibt für einen echten Meilenstein (z. B. Billing/kostenpflichtige Zert-Fähigkeit)
reserviert. Ab hier läuft der Build-Zähler als `1.5.x` weiter.

## v1.4.413 — 2026-07-05 — fix: NameError in /api/system/update/whats-new behoben

`import updater` fehlte in `api_update_whats_new` (app.py) — Aufruf des Endpunkts
hätte `NameError: name 'updater' is not defined` geworfen.
(Endpunkt wird im aktuellen UI noch nicht direkt aufgerufen, aber im Backend vorhanden.)

## v1.4.412 — 2026-07-05 — feat: Gateway-Anbindung zusammengeführt — EINE Registrierung/ein Key

Die zwei getrennten Registrierungen (Support HUB_* + Cert HUB_CERT_*) sind zu EINER
Anbindung zusammengeführt: ein Konto, ein API-Key für Support-Upload UND Zertifikatsbezug.
`HUB_CERT_*`-Settings entfernt; hub_client-Cert-Funktionen nutzen HUB_BASE_URL/HUB_API_KEY.
Cert ist eine kostenpflichtige Zusatzfähigkeit auf demselben Konto (want=cert), die der
Anbieter freischaltet.

Anbindung-Tab: „Support-Anbindung" → „Anbindung" (ein Block). Zertifikatsbezug ohne zweite
Registrierung; stattdessen „Kostenpflichtigen Cert-Bezug beantragen" (Fähigkeit anfragen),
„Nutzungsbedingungen akzeptieren" und eine Live-Berechtigungsanzeige (darf bestellen / Grund,
Monatskontingent, verifizierte Domains). Neue Gateway-Endpunkte /api/hub/cert/accept-terms
und /api/hub/cert/eligibility (Proxy zum Hub); /api/hub/cert/config und /api/hub/cert/api-key
entfernt. End-to-end gegen den Hub verifiziert (ein Konto: register → cert-register →
Freigabe → AGB → eligibility → order; Domain-Bindung greift).

## v1.4.410 — 2026-07-04 — chore: Anbindung-Tab — Cert-Platzhalter certenroll + Intro-Text gekürzt

Anbieter-Adresse (Zertifikatsbezug): Platzhalter → <code>https://certenroll.example.com</code>.
Intro-Text: „für Support (Log-Upload)" → „für Log-Upload".

## v1.4.406 — 2026-07-04 — feat: Anbindung-Tab überarbeitet — „Support-Anbindung" + zusammengeführter „Zertifikatsbezug"

- „Support-Hub" → „Support-Anbindung" (neuer Hinweistext).
- Die zwei Cert-Abschnitte (Cert-Hub-Registrierung + Sectigo) zu EINEM Abschnitt
  „Zertifikatsbezug" zusammengeführt. Bezugsweg-Umschalter jetzt „Verwaltet über den
  Anbieter" (Standard) vs „Eigenes CA-Konto (direkt)". Im verwalteten Modus: Anbieter-
  Registrierung + neue Auswahl „Zertifizierungsstelle" (Dropdown: Sectigo; SwissSign als
  „bald" vorgesehen). Direktkauf-Felder nur im Direkt-Modus, als fortgeschrittene Option.
- Status-Badges pro Abschnitt („✓ registriert/eingerichtet" bzw. „⚠ ausstehend").
- Neues Setting `CERT_PROVIDER` (Default „sectigo") — der verwaltete Reseller-Order sendet
  die gewählte Zertifizierungsstelle an den Hub (`hub_client.cert_order(..., provider=…)`),
  vorbereitet für weitere CAs über die Sig-Provider-Lösung.

## v1.4.404 — 2026-07-04 — feat: neuer Einstellungen-Tab „Anbindung" — Provider-/Bezugs-Optionen gebündelt

Die verstreuten Provider-Blöcke sind in einen eigenen Untertab „Anbindung" umgezogen
(Route `/settings/connect`, nav zwischen S/MIME und Update & Backup):
- Support-Hub (Registrierung + API-Key)
- Cert-Hub (separate Reseller-Registrierung + API-Key)
- Zertifikatsbezug Sectigo (Modus-Umschalter reseller/direct + Direktkauf-Felder)

Aus dem Erweitert-Tab (debug.html) entfernt und dorthin verschoben: die Sectigo-Karte
und die Cert-Provider-Hub-Karte komplett; im Diagnose-Bundle bleibt nur der Upload-Button
(„Bundle an Hub senden") plus ein Hinweis/Link zur Registrierung unter Anbindung. Der
Erweitert-Tab enthält damit wieder nur Diagnose (ACME-Reply-Methode, Proxy, Resets,
Diagnose-Bundle). Nav-Eintrag in allen Settings-Vorlagen + Top-Nav-Highlight ergänzt.

## v1.4.402 — 2026-07-04 — feat: CA-Backend „Sectigo" ausgegraut bis Einrichtung abgeschlossen

Backends melden jetzt einen `is_ready()`-Status (Basis-Default True). Sectigo ist erst
auswählbar, wenn der gewählte Bezugsweg vollständig konfiguriert ist:
- Reseller (Standard): Cert-Provider-Hub registriert (Base-URL + API-Key vorhanden).
- Direkt: SCM-Login/Passwort/Customer-URI/Org-ID/Cert-Type vollständig.
In der Postfach-Backend-Auswahl (S/MIME-Tab) ist ein nicht eingerichtetes Backend
`disabled` und mit „— nicht eingerichtet" + Tooltip (Grund) markiert; ein bereits
zugewiesenes Backend bleibt sichtbar/auswählbar. `list_backends()` liefert `ready`
und `not_ready_reason` mit.

## v1.4.400 — 2026-07-04 — feat: „Nicht-signieren-Trigger" (HTML-Signatur) + Umbenennung des S/MIME-Triggers

Zwei getrennte Betreff-Trigger zum Übersteuern der Auto-Signatur pro Mail:
- NEU **Nicht-signieren-Trigger** (`NOSIG_TRIGGER`, Default `#nosig`) unter
  Einstellungen → Signatur: unterdrückt die automatische HTML-Signatur für diese Mail.
- Umbenannt **Nicht-digital-signieren-Trigger** (`NODIGSIG_TRIGGER`, Default `#nodigsig`)
  unter Einstellungen → S/MIME: unterdrückt die S/MIME- (digitale) Signatur.
  (Das war zuvor `NOSIG_TRIGGER`/`#nosig` — dieses Schlüsselwort steuert jetzt die
  HTML-Signatur, daher die klare Abgrenzung.)

Beide Schlüsselwörter werden aus dem zugestellten Betreff entfernt (analog zu `#enc`),
Erkennung case-insensitive, beide gleichzeitig kombinierbar. Handler-Logik verarbeitet
die Trigger vor Signatur-Injektion bzw. S/MIME-Signierung.

Migrationshinweis: Wer bisher `#nosig` zum Unterdrücken der S/MIME-Signatur nutzte, muss
künftig `#nodigsig` verwenden; `#nosig` unterdrückt jetzt die HTML-Signatur.

## v1.4.398 — 2026-07-04 — feat: Cert-Reseller-Schiene über Provider-Hub + Sectigo-Modus-Umschalter

Zweite, vom Support getrennte Hub-Schiene für den Zertifikatsbezug — eigene Registrierung,
eigener API-Key, eigene Hub-Adresse (certdeploy). Debug-Tab: neuer Abschnitt
„Cert-Provider-Hub" (Adresse/E-Mail → Registrieren mit want=cert → nach Freigabe API-Key).
Neue Settings `HUB_CERT_BASE_URL/EMAIL/NAME/API_KEY` (Key export-excluded), Endpunkte
`GET/POST /api/hub/cert/config`, `POST /api/hub/cert/register`, `POST /api/hub/cert/api-key`.
hub_client: `cert_register()`, `cert_order()`, `cert_is_registered()`.

Sectigo-Backend bekommt einen Bezugsweg-Umschalter (`SECTIGO_MODE`):
- „reseller" (Standard): S/MIME-Order läuft über den Provider-Hub des Betreibers — die
  CA-Zugangsdaten liegen dort, das Gateway sendet nur den lokal erzeugten CSR.
- „direct": eigenes Sectigo-SCM-Konto (die bisherigen `SECTIGO_*`-Felder).
Defensiv: nur explizit „direct" nutzt das eigene Konto, alles andere → Reseller.
UI: Umschalter blendet die Direktkauf-Felder nur bei „direct" ein.

Hinweis: Die Reseller-Order reicht den CSR beim Hub ein (`/api/cert/order`); das Nachladen
des fertigen Zertifikats vom Hub (async Ausstellung) ist noch offen — wie die Sectigo-
Integration insgesamt Gerüst, bis ein Live-SCM-Konto vorliegt.

## v1.4.396 — 2026-07-04 — feat: Provider-Hub-Client — Support-Upload läuft über den Hub statt Azure Blob

Neuer `hub_client.py`: Registrierung, Status-Abfrage und Diagnose-Bundle-Upload gegen den
Hub des Betreibers. Der bisherige direkte Azure-Blob-Upload
(`support_upload.upload_bundle` / `SUPPORT_BLOB_URL_TEMPLATE`) ist entfernt — `build_bundle`
bleibt (für den lokalen Download und den Hub-Upload).

Ablauf im Debug-Tab (Abschnitt „Diagnose-Bundle → Provider-Hub"): Hub-Adresse + E-Mail
eintragen → „Registrieren" (`POST {hub}/api/register`) → nach Freigabe durch den Betreiber
den erhaltenen API-Key eintragen → „Bundle an Hub senden" (`POST {hub}/api/support/upload`,
`X-API-Key`). „Status prüfen" zeigt Freigabe + Tageskontingent. Die Vorqualifikation des
Uploads (Priorität/Fehler-Treffer) wird zurückgemeldet.

Neue Settings `HUB_BASE_URL`, `HUB_CUSTOMER_EMAIL`, `HUB_CUSTOMER_NAME`, `HUB_API_KEY`
(letzterer vom Config-Export ausgeschlossen). Endpunkte `GET/POST /api/hub/config`,
`POST /api/hub/register`, `POST /api/hub/api-key`, `GET /api/hub/status`.

## v1.4.394 — 2026-07-03 — feat: Sectigo Certificate Manager als CA-Backend (S/MIME REST API) — Gerüst

Neues CA-Backend `sectigo` neben `castle_acme` und `assisted_manual`. Erscheint automatisch
in der Backend-Auswahl (pro Postfach im S/MIME-Tab). Nutzt Sectigos SCM REST API
(`POST /api/smime/v1/enroll` → `GET /api/smime/v1/collect/{orderNumber}`): CSR + privater
Schlüssel werden LOKAL erzeugt, nur der CSR geht an Sectigo — der private Schlüssel verlässt
das Gateway nie.

Konfiguration im Erweitert-Tab (neuer Abschnitt „Sectigo Certificate Manager"): Login,
Passwort, Customer-URI, Org-ID, Cert-Type, Term, optionale API-Base. Neue Settings-Keys
`SECTIGO_*`; `SECTIGO_PASSWORD` ist vom Config-Export ausgeschlossen. Endpunkte
`GET/POST /api/sectigo/config` und `POST /api/sectigo/config/test` (Auth-Check gegen die
SCM-Organisations-API).

WICHTIG: Gerüst auf Basis der ÖFFENTLICHEN Sectigo-API-Doku — noch NICHT gegen einen
Live-SCM-Account getestet. `Org-ID`, `Cert-Type`, `Term` und exakte Enroll-Feldnamen sind
konto-/versionsspezifisch und müssen mit dem eigenen Account abgeglichen werden. Sectigo-
S/MIME-Ausstellung setzt i.d.R. voraus, dass Organisation/Person/E-Mail im SCM vorab
freigegeben sind; vollautomatische Erneuerung funktioniert nur bei entsprechend
provisioniertem Konto. Bei unvollständiger Konfiguration wirft das Backend eine klare
Fehlermeldung → Fallback auf manuelle Benachrichtigung.

Quellen: https://scm.devx.sectigo.com/ · https://docs.sectigo.com/ ·
Sectigo SCM REST API (smime/v1 enroll & collect).

## v1.4.392 — 2026-07-03 — fix: CASTLE-Erneuerung repariert — bestehendes Zert vor Neuausstellung widerrufen

**Root-Cause endlich gefunden und behoben.** CASTLEs `finalize` warf reproduzierbar
500 FileNotFoundError — aber NICHT wegen der Absender-IP (Azure/Rechenzentrum), wie
über Tage vermutet. Kontrollierte Tests am 2026-07-03 haben das eindeutig widerlegt:

- Erstausstellung für eine E-Mail-Identität → funktioniert immer (auch von Azure).
- Jede Folge-/Erneuerungs-Ausstellung für dieselbe Identität → 500 FileNotFoundError,
  UNABHÄNGIG von IP (Raspi/Azure/Rechenzentrums-Proxy/Residential-Proxy — alle scheitern),
  Account (auch nach komplettem Reset) und Gateway.
- Beweis: `test.user1@example.com` — gestern erstausgestellt (Erfolg), heute exakt
  gleicher Weg als Wiederausstellung (Fehler). Einziger Unterschied: es existierte
  bereits ein gültiges Zert für die Identität.

Ursache: CASTLE verknüpft ein bestehendes gültiges Zertifikat der Identität bereits bei
der **Order-Erstellung** (`new-order`); die Order gerät dadurch in einen Zustand, dessen
`finalize` serverseitig abstürzt.

Fix (`initiate_acme_order`): Vor `new-order` wird ein vorhandenes Signatur-Zertifikat der
Identität per ACME **widerrufen** (`revoke`, reason=superseded). Reihenfolge ist kritisch —
der Widerruf muss VOR der Order liegen, nicht vor finalize (nachträglicher Widerruf
repariert die bereits erzeugte Order nicht; verifiziert). Widerruf primär mit dem
Account-Key (den CASTLE akzeptiert), Fallback auf das Cert-eigene Keypair für den Fall
eines zwischenzeitlich zurückgesetzten Accounts (stuck-identity-Recovery, z. B. erika).

Der lokale private Schlüssel bleibt erhalten (Widerruf betrifft nur die CA-Gültigkeit) —
Entschlüsselung früher verschlüsselter Mails funktioniert weiter. No-op bei Erstausstellung
und im Staging.

End-to-End verifiziert: Erneuerung einer Identität mit gültigem Bestands-Zert läuft jetzt
über den normalen Flow (denselben, den der Scheduler nutzt) sauber durch — frisches Zert
mit neuer Seriennummer ausgestellt.

Neue ACME-Client-Methoden: `revoke_certificate` (Account-Key) und `revoke_with_cert_key`
(Cert-Keypair, JWK-signiert — account-unabhängig).

Hinweis: Die in v1.4.390/391 gebaute `ACME_HTTP_PROXY`-Option löst dieses Problem NICHT
(die IP war nie die Ursache). Sie bleibt als optionales Werkzeug erhalten, ist für den
CASTLE-Renewal-Bug aber wirkungslos.

## v1.4.390 — 2026-07-03 — feat: ACME HTTP-Proxy (Residential-Proxy für CASTLE) — Debug-Tab

Neue Einstellung `ACME_HTTP_PROXY` (Debug-Tab) — routet ausschließlich die ACME/CASTLE-
HTTP-Aufrufe (new-account, new-order, finalize, etc.) über einen konfigurierbaren Proxy,
alles andere (Graph API, EXO-SMTP) bleibt unverändert.

Hintergrund: CASTLEs `finalize`-Endpunkt lehnt reproduzierbar mit einem serverseitigen
500 (`FileNotFoundError`) ab, wenn die Anfrage von einer Rechenzentrums-IP kommt —
bestätigt sowohl für die Azure-VM als auch für einen unabhängigen Drittanbieter-
Rechenzentrums-Proxy (andere ASN, anderer Kontinent, identischer Fehler). Nur eine
echte Residential-IP hat sich als zuverlässig funktionierend erwiesen. Details siehe
CHANGELOG-Historie zu den vorherigen ACME-Fixes dieser Session.

Neue Endpunkte: `GET/POST /api/acme/http-proxy` (Wert lesen/setzen),
`POST /api/acme/http-proxy/test` (Verbindungstest gegen die CASTLE-Directory-URL).
`acme_client.py` liest die Einstellung live bei jedem Request (kein Neustart nötig).

## v1.4.388 — 2026-07-02 — fix: ACME-Fehler-Response-Body wurde bei poll_order_status/get_authorization/download_certificate nicht geloggt

`poll_order_status()`, `get_authorization()` und `download_certificate()` in acme_client.py
riefen `raise_for_status()` auf, ohne vorher den Response-Body zu loggen (anders als
`trigger_challenge()`/`finalize()`, die den Body schon immer mitschreiben). Bei einem
400-Fehler von CASTLE während des Order-Pollings (mig3@example.net, Order PSELFKgff8u,
nach 22 Min. ungewöhnlich langer "pending"-Phase) stand daher nur die generische
httpx-Meldung "400 Bad Request" im Log, ohne CASTLEs eigentlichen Fehlergrund. Jetzt
wird der Response-Body (bis 500 Zeichen) vor raise_for_status() geloggt.

## v1.4.386 — 2026-07-02 — fix: Debug-UI für ACME-Versandmethode kannte "auto" nicht — hätte Fix stillschweigend zurückgesetzt

Übersehene Debug-Seite (debug.html, Abschnitt "ACME Challenge Reply — Versandmethode")
erlaubte nur "graph"/"direct_smtp", kein "auto". Hätte jemand die Seite geöffnet und
gespeichert, wäre der in v1.4.384 eingeführte "auto"-Default stillschweigend auf "graph"
zurückgesetzt worden. Backend-Endpoint (`/api/acme/reply-method`) akzeptiert jetzt auch
"auto"; Dropdown umbenannt und "Direktversand" explizit als Debug-only markiert
(sendet unauthentifiziert direkt an die CA-MX, an Exchange vorbei — wird von den
meisten CAs mit SPF/DKIM-Prüfung abgelehnt, siehe v1.4.384).

## v1.4.384 — 2026-07-02 — fix: ACME "auto"-Methode sendete unauthentifiziert direkt an CA-MX — 550 Cloudflare-Ablehnung

Der Vorgänger-Fix (v1.4.382) ließ "auto" bei REINJECT_MODE=smtp/imap auf "direct_smtp"
auflösen — das sendet direkt und unauthentifiziert von der Gateway-IP an die MX der
CA-Domain, komplett an Exchange vorbei. CASTLEs Mailserver (Cloudflare Email Routing)
lehnt das erwartungsgemäß ab:
  550 5.7.26 Cannot forward emails that are not authenticated
Kein Graph- oder Netzwerkproblem — strukturell unzuverlässig für jede Domain mit
echtem SPF/DKIM, weil die Mail nicht über den autorisierten Exchange-Online-Absender
läuft.

Fix: "auto" nutzt jetzt den normalen `reinject.send()`-Pfad (denselben, den jede
andere ausgehende Mail nimmt) statt des CA-MX-Bypasses — dieser Pfad läuft immer
durch Exchange und ist damit genauso authentifiziert wie Graph, unabhängig vom
konfigurierten REINJECT_MODE. "direct_smtp" bleibt als expliziter manueller
Override verfügbar, wird aber von "auto" nicht mehr gewählt.

## v1.4.382 — 2026-07-02 — fix: ACME_REPLY_METHOD folgt jetzt REINJECT_MODE + EXO_PORT 587 auf diesem Gateway unerreichbar

Zwei zusammenhängende Netzwerk/Konfig-Probleme, gefunden beim Debuggen eines ACME-Laufs
auf dem SMTP-Modus-Gateway (Raspi):

1. `ACME_REPLY_METHOD` hatte hart "graph" als Default — unabhängig vom allgemeinen
   `REINJECT_MODE`. Auf einem Gateway, das explizit im SMTP-Modus läuft, sendete die
   initiale Challenge-Antwort trotzdem per Graph, während der CASTLE-Double-Hop-Rückweg
   (Exchange routet die Antwort zurück durchs Gateway) den allgemeinen Reinject-Pfad
   nutzt und damit dem SMTP-Modus folgt — inkonsistent, und funktioniert nur zufällig,
   weil die erste (Graph-)Antwort schon reicht.
   Fix: neuer Default `"auto"` — leitet die Methode aus `REINJECT_MODE` ab
   (graph→graph, smtp/imap→direct_smtp). Bestehende Installationen mit explizit
   gespeichertem "graph" (z. B. Azure-VM-Produktivgateway) sind nicht betroffen.

2. `EXO_PORT` war auf 587 konfiguriert, aber von diesem Raspi aus ist Port 587 zum
   EXO-Smarthost nicht erreichbar (`[Errno 101] Network is unreachable`, reproduziert
   per `smtplib.SMTP()`) — Port 25 funktioniert dagegen einwandfrei (vollständiger
   STARTTLS-Handshake getestet). `EXO_PORT` für dieses Gateway auf 25 umgestellt.
   Kein UI-Feld für `EXO_PORT`/`ACME_REPLY_METHOD` vorhanden — Werte direkt in
   settings.json angepasst.

## v1.4.380 — 2026-07-02 — feat: Postfächer-Bulk-Buttons — Aktivieren/Deaktivieren getrennt, nur auf gefilterte Zeilen angewendet

"Alle Standardsignatur aktivieren" / "Alle S/MIME aktivieren" waren Toggle-Buttons
(ein Klick kehrte den Zustand aller Zeilen um) und wirkten immer auf ALLE Postfächer,
auch wenn die Tabelle gerade gefiltert war. Jetzt vier separate Buttons ("Alle für
Signatur aktivieren/deaktivieren", "Alle für S/MIME aktivieren/deaktivieren") mit
explizitem Ziel-Zustand statt Toggle, und wirken nur auf Zeilen, die durch den aktuellen
Filter sichtbar sind (`tr.style.display !== 'none'`).

## v1.4.378 — 2026-07-02 — fix: update_mailbox_dg.ps1 crashte bei leerer Mitgliederliste

`$MemberList = if ($Members) { @(...) } else { @() }` — klassische PowerShell-Falle:
wenn der ausgeführte Zweig leer ist, kollabiert die Zuweisung zu `$null`, NICHT zu einer
leeren Array (das innere `@()` wird beim Pipeline-Flattening durch die if/else-
Zuweisung "aufgelöst"). Unter `Set-StrictMode -Version Latest` wirft `$null.Count`
dann `PropertyNotFoundException: The property 'Count' cannot be found on this object.`

Betraf sowohl 0 als auch genau 1 aktiviertes Postfach — bei 0 kollabiert die Zuweisung
zu `$null` (leerer else-Zweig), bei genau 1 Element "entpackt" PowerShell die Pipeline-
Ausgabe zum nackten String statt zur 1-elementigen Array (dieselbe Ursache, anderer
Auslöser). Erst ab 2 Elementen funktionierte der ursprüngliche Code zufällig richtig.
Reproduziert und verifiziert per `pwsh` direkt im Container für alle drei Fälle (0/1/2+).

Fix: äußeres `@(...)` muss die GESAMTE if/else-Anweisung umschließen, nicht nur die
einzelnen Zweige — dann bleibt das Ergebnis auch bei 0 Elementen eine echte Array.

## v1.4.376 — 2026-07-02 — fix: veraltete "Schritt 3"-Verweise + stille Auth-Zertifikat-Fehler jetzt sichtbar

Die Wizard-Schritte wurden im Lauf der letzten Sessions umnummeriert (Entra-Login ist
jetzt Schritt 4, App-Registrierung Schritt 5), aber mehrere Fehlermeldungen verwiesen
noch auf das alte "Schritt 3". Betraf sowohl setup.html (Auth-Zertifikat-Hinweis in
Schritt 6) als auch 4 Fehlermeldungen in setup_wizard.py (SMIME-Regeln, EXO-Connector,
Mailbox-DG-Update).

Wichtiger: `create_app_registration()` generiert und lädt das Auth-Zertifikat in einem
separaten try/except-Block NACH der App-Registrierung hoch — schlägt das fehl (z.B.
Graph-API-Timing), wird der Fehler nur geloggt (`auth_cert_error`), aber nirgends in
der UI angezeigt. Schritt 5 zeigte dann trotzdem einen vollständig grünen Erfolgskasten,
obwohl das Zertifikat fehlte — der Fehler fiel erst in Schritt 6 auf, ohne ersichtlichen
Zusammenhang.

Fix: Schritt 5 zeigt jetzt eine rote Warnung, wenn `e.auth_cert_exists` False ist,
obwohl die App-Registrierung erfolgreich war — mit direktem Hinweis auf "App-
Registrierung neu einrichten" als Lösung (App wird dabei wiederverwendet, nur das
Zertifikat wird neu generiert/hochgeladen).

## v1.4.374 — 2026-07-02 — fix: Key-Vault-Verbindungstest nach Rollenzuweisung zu früh aufgegeben

Nach "Rolle zuweisen" (grüner Erfolg — ARM-Rollenzuweisung ist sofort sichtbar) wurde
nur EIN einziger Verbindungstest nach 15 Sekunden nachgeschoben. Azure dokumentiert
aber, dass eine RBAC-Rollenzuweisung bis zu ~10 Minuten braucht, um auf der Key-Vault-
Datenebene tatsächlich zu greifen — 15s reichten praktisch nie, der Nutzer sah danach
weiterhin 403, obwohl die Zuweisung korrekt war.

Fix: `_kvPollAfterAssign()` pollt jetzt alle 30s bis zu 10x (~5 Min.), zeigt den
Testversuch-Zähler live an und bricht ab, sobald der Verbindungstest erfolgreich ist.
Kein Bug in der Rollenzuweisung selbst — reine Geduld-vs-UI-Frist-Fehleinschätzung.

## v1.4.372 — 2026-07-02 — fix: Key-Vault-Retry-Button erschien nie + Bootstrap-App-Dialog zeigte falschen Namen

Zwei Nachbesserungen zum vorherigen Key-Vault-Fix (v1.4.370):

1. `testKeyvault()` blendete den "Rolle zuweisen"-Retry-Button nur bei **Erfolg** ein,
   nie bei Fehlschlag — genau der Fall, in dem man ihn braucht. Betraf jeden Vault-Test
   nach einem Seiten-Reload (nicht nur den Frisch-erstellt-Pfad aus v1.4.370).
2. `_kvLastResourceId` (JS) wurde beim Seitenaufbau nie aus den gespeicherten Settings
   vorbelegt — nach einem Reload war sie leer, selbst wenn der Vault vorher erfolgreich
   angelegt wurde. Fix: neues Setting `KEYVAULT_RESOURCE_ID`, wird beim Erstellen/Testen/
   Zuweisen persistiert und beim Seitenaufbau in `_kvLastResourceId` vorbelegt.
3. Fallback-Auflösung: `/api/setup/keyvault/assign-role` kann die ARM Resource-ID jetzt
   auch nachträglich per Vault-Name auflösen (Azure Resource Graph, `find_vault_resource_id()`
   in keyvault.py) — falls `_kvLastResourceId` aus irgendeinem Grund doch leer ist, reicht
   die Vault-URL.
4. Bootstrap-App-Dialog (Schritt 4 "Entra-Login") zeigte hartcodiert "EXO Signature
   Gateway Login wurde erstellt" statt `{{ s.GATEWAY_NAME }} Login` — betraf sowohl den
   Beispieltext ("Name: z.B. …") als auch die Erfolgsmeldung nach dem Login.

## v1.4.370 — 2026-07-02 — fix: Key-Vault-Rollenzuweisung — Fehler wurde als Erfolg (grün) angezeigt

Bug: `create_vault()` gab bei fehlgeschlagener Rollenzuweisung ("Key Vault Crypto
Officer") trotzdem `ok=True` zurück — im Wizard erschien das fälschlich grün, obwohl
die App-Registrierung keine Berechtigung auf den Vault erhalten hatte. Zusätzlich
fehlte in diesem Fehlerfall die `resource_id` im Rückgabewert, wodurch der manuelle
"Rolle zuweisen"-Retry-Button gar nicht erst sichtbar wurde — der 403-Fehler beim
Speichern/Testen ließ sich also nicht über die UI beheben, ganz gleich wie lange
gewartet wurde.

Fix:
- `create_vault()` gibt jetzt `ok=False` zurück, wenn die Rollenzuweisung fehlschlägt
  (Vault selbst wurde trotzdem erstellt — `resource_id` wird jetzt immer mitgeliefert)
- Wizard-JS zeigt den Fehler jetzt korrekt rot an und blendet den "Rolle zuweisen"-Button
  ein, sobald eine `resource_id` vorhanden ist — auch nach fehlgeschlagener Erstzuweisung
- 403-Fehlermeldungen (Erstzuweisung UND manueller Retry) enthalten jetzt den Hinweis,
  dass die Rolle "Contributor" für Rollenzuweisungen selbst NICHT ausreicht — nötig ist
  "Owner" oder "User Access Administrator" auf Subscription/Resource Group
- Nach erfolgreichem manuellem "Rolle zuweisen" startet automatisch ein Verbindungstest

Ursache des ursprünglichen Nutzerberichts (403 "auch mehrere Minuten später"): kein
RBAC-Propagierungsproblem, sondern das verwendete Azure-Konto hatte vermutlich nur
Contributor statt Owner/User Access Administrator — Rollenzuweisung schlägt dann
dauerhaft fehl, nicht nur vorübergehend.

## v1.4.369 — 2026-07-02 — chore: VERSION-Bump ohne separaten Changelog-Eintrag nachgetragen

## v1.4.368 — 2026-07-02 — feat: Key-Vault-Assistent — klarerer Hinweis bei fehlendem Azure-Zugriff

Drei UX-Korrekturen am ARM-Zugriff-Bereich im Key-Vault-Schritt:
- "Kein ARM-Zugriff" → "Kein Azure-Zugriff" (ARM = Azure Resource Manager ist
  internes Detail, verwirrt ohne Mehrwert)
- Statusbox jetzt gelb/auffällig (#fffbeb) solange kein Zugriff besteht, wechselt
  erst nach erfolgreichem "Azure-Zugriff holen" zu ruhigem Blau (#eff6ff) —
  vorher permanent blau, unabhängig vom tatsächlichen Zustand
- Subscription-/Key-Vault-Auswahl (kv-selection-rows) ist jetzt standardmäßig
  ausgeblendet und erscheint erst, sobald tatsächlich Azure-Zugriff besteht —
  vorher immer sichtbar, aber ohne Zugriff wirkungslos (nur "Lade…"-Platzhalter)

## v1.4.366 — 2026-07-02 — fix: Wizard-Anleitungstexte zeigten weiter hardcodiert "EXO Signature Gateway"

Nachtrag zu v1.4.364: die App wurde bereits korrekt mit GATEWAY_NAME angelegt,
aber fünf Textstellen im Wizard (Erfolgsmeldung nach App-Erstellung + vier
Navigationspfad-Hinweise für Key-Vault-IAM, Zertifikat-Upload, IMAP-Consent,
Add-in-Gruppenzuweisung) zeigten weiterhin den hardcodierten Default-Namen.
Alle jetzt auf {{ s.GATEWAY_NAME or 'EXO Signature Gateway' }} umgestellt.

## v1.4.364 — 2026-07-02 — fix: GATEWAY_NAME steuert jetzt alle EXO-Objekte, nicht nur den Anzeigenamen

Beim Einrichten eines zweiten, separat benannten Gateways (GATEWAY_NAME =
"EXO Signature Gateway RASPI") fand Schritt 5 des Wizards die BESTEHENDE
App-Registrierung "EXO Signature Gateway" (vom ersten Gateway im selben
Tenant) und nutzte sie weiter, statt eine neue mit dem konfigurierten Namen
anzulegen — GATEWAY_NAME wurde nirgends in den Objekt-Namen verwendet,
nur im UI-Anzeigenamen oben links.

Betroffen und jetzt korrigiert (überall dynamisch aus GATEWAY_NAME statt
hardcodiert "EXO Signature Gateway"):
- setup_wizard.py: create_app_registration() — Such-Filter + Anlage-Body +
  Client-Secret-Name; create_pool_app() — Pool-App-Namen
- setup_wizard.py: run_notification_dg_update() — DG-Name UND DG-Alias
  (Alias war hardcodiert "EXOSigGatewayNotifications" — hätte bei zwei
  Gateways im selben Tenant kollidiert)
- setup_wizard.py: verify_connector(), verify_smime_rules() — Status-Prüfungen
  suchten sonst nach dem falschen (Default-)Namen, Wizard hätte fertige
  Schritte fälschlich als "nicht erledigt" angezeigt
- setup_exo_connector.ps1, setup_smime_rules.ps1, update_mailbox_dg.ps1:
  neuer -GatewayName Parameter (Default "EXO Signature Gateway" für
  Rückwärtskompatibilität bestehender Installationen), alle Connector-/
  Regel-/DG-Namen werden jetzt daraus abgeleitet statt hardcodiert
- setup_wizard.py: run_smime_rules_setup(), run_exo_connector_setup(),
  run_mailbox_dg_update() übergeben -GatewayName jetzt an die PS-Skripte

Für spätere Session: GATEWAY_NAME-Einstellung von Erweitert in den Setup-
Wizard verschieben (User-Vorschlag: als Schritt 2, alle anderen Schritte um
1 nach hinten) — Reihenfolge aktuell ungünstig, GATEWAY_NAME muss VOR
Schritt 5 (App-Registrierung) gesetzt sein, steht aber in einem anderen Tab.

## v1.4.362 — 2026-07-02 — fix: Bootstrap-App-Anleitung — Toggle-Empfehlung fehlte

Anleitung (v1.4.360) erwähnte "Öffentliche Clientflows zulassen" nur beiläufig
im Kontext des Web-Plattform-Fehlschlags, gab aber keine klare Anweisung für
den finalen, korrekten Weg (Mobile and desktop applications). Jetzt als eigener
Schritt: Toggle auf Ja stellen, explizit als eigenständige Aktion nach dem
Registrieren — nicht automatisch impliziert durch die Plattformwahl in der
Portal-UI.

## v1.4.360 — 2026-07-02 — fix: Bootstrap-App-Anleitung — "Mobile and desktop applications" ist die richtige Plattform

Fortsetzung von v1.4.358: SPA-Plattform schlug live ebenfalls fehl —
AADSTS9002327 (Tokens issued for the 'Single-Page Application' client-type
may only be redeemed via cross-origin requests). SPA verlangt, dass der
Token-Austausch selbst per Browser-CORS-Request erfolgt; unser Token-Austausch
läuft aber serverseitig in pkce.py, ganz ohne Origin-Header.

Damit sind alle drei Plattformtypen durchprobiert und ihr jeweiliger Fehlschlag
verstanden — Anleitung korrigiert auf die tatsächlich passende:
"Mobile and desktop applications" (public client) erlaubt PKCE ohne Secret UND
einen serverseitigen Token-Austausch ohne CORS-/Origin-Zwang — exakt unser Fall.
Anleitung erklärt jetzt explizit alle drei Fehlerbilder (Web→7000218, SPA→9002327),
damit dieselbe Sackgasse künftig nicht nochmal durchlaufen wird.

Setup-Wizard Schritt "Entra-Login" wies an, die Bootstrap-App-Redirect-URI unter
Plattform "Web" zu registrieren. Unsere App nutzt reines PKCE ohne Client-Secret
(bestätigt: pkce.py sendet nirgends client_secret) — bei Plattform "Web" verlangt
Entra für den Authorization-Code-Austausch aber weiterhin ein Secret, und zwar
UNABHÄNGIG vom "Öffentliche Clientflows zulassen"-Schalter (der wirkt nur auf
andere Flow-Typen wie Device Code/ROPC, nicht zuverlässig auf Code+PKCE bei einer
Web-Redirect-URI). Ergebnis: AADSTS7000218 client_assertion/client_secret required,
reproduziert live bei Ersteinrichtung eines zweiten Gateways — auch mit aktiviertem
Toggle weiterhin fehlgeschlagen. Anleitung korrigiert: Plattform "Single-page
application (SPA)" statt "Web" — dafür ist PKCE-ohne-Secret über eine HTTPS-
Redirect-URI explizit vorgesehen (Azure verweigert bei SPA sogar aktiv das Anlegen
eines Secrets für diese URI).

## v1.4.356 — 2026-07-02 — fix: ACME Finalize 500 FileNotFoundError — Race Condition behoben

complete_order_after_challenge() rief finalize() direkt im selben Sekundentakt
auf, in dem poll_order_status() den Status "ready" erkannte — ohne jeden Puffer.
Reproduziert mit komplett frisch zurückgesetztem ACME-Account (neuer Account-Key,
neue Account-URL, neue Order, Flow-ID 73eeacd5) — identischer 500 FileNotFoundError
beim Finalize, obwohl Account-Reset laut bisheriger Annahme hätte helfen sollen.
Das widerlegt die "Account im Bad State"-Theorie: CASTLEs Order-Status-Endpoint
meldet "ready" offenbar knapp bevor das eigene Backend intern alles fertig
persistiert hat, was der Finalize-Handler braucht — eine Race Condition auf
CASTLE-Seite, kein Validierungsfehler, sondern ein harter Server-Absturz.
Fix: 5s Wartezeit zwischen "ready" erkannt und finalize()-Aufruf. Behebt CASTLEs
Bug nicht, umgeht ihn aber defensiv. CLAUDE.md aktualisiert (Account-Reset-Hinweis
korrigiert — hilft hier NICHT).

## v1.4.354 — 2026-07-02 — feat: settings.json Schema-Versionierung + Backup-UI-Feinschliff

settings_store.py: SETTINGS_SCHEMA_VERSION + geordnete Migrations-Liste. Bei
strukturellen Änderungen an einem Setting (Umbenennung, Typwechsel, Restrukturierung
verschachtelter Werte) wird künftig eine Migrationsfunktion angehängt statt SQLite
einzuführen — SQLite hätte das eigentliche Problem (Migrationslogik) nicht gelöst,
da die meisten Settings ohnehin verschachtelte JSON-Strukturen sind (MAILBOX_CONFIG,
USER_OVERRIDES, CA_USER_CONFIG) und SQLite dafür auch nur JSON-Spalten bräuchte.
Migrationen laufen einmalig beim Laden, Fortschritt wird in "_SCHEMA_VERSION"
persistiert (interner Key, von Config-Export ausgeschlossen). Baseline-Migration
v0→v1 ist ein No-Op — reine Weichenstellung für künftige echte Migrationen.

Backup&Update-Seite: Migrationsanleitung korrigiert — "docker compose up -d" durch
"azure-vm-setup.ps1 ausführen" ersetzt (tatsächlicher Installationsweg), "TLS-
Zertifikat neu ausstellen" durch "Einrichtungsassistent durchlaufen" ersetzt
(Assistent deckt TLS mit ab), Einleitungssatz entfernt. Tab-Reihenfolge: Update
& Backup jetzt vor Erweitert (häufiger gebraucht).

## v1.4.352 — 2026-07-02 — refactor: Einstellungen auf 6 Tabs konsolidiert + Postfächer-Umbenennungen

Nach Rückmeldung weiter konsolidiert: Update-Tab mit Backup zusammengelegt (Tab
"Update & Backup" unter /backup), Outlook Add-in als eigener wizard-step in
Einrichtung integriert (/setup#step-addin) statt eigener Tab. /settings/update
und /outlook-addin liefern jetzt 308-Redirects auf die neuen Ziele. Ergebnis:
6 Tabs (Allgemein, Signatur, S/MIME, Erweitert, Einrichtung, Update & Backup).

Weitere Anpassungen:
- Zugangsdaten: Schloss-/Warn-Symbole (🔒/⚠) neben Entra-Konten sowie die
  Erklärzeile "🔒 = Entra Object-ID verknüpft..." entfernt (unnötige Detailtiefe).
- Postfächer-Tabelle: "Standard-Vorlage" → "Standardsignatur", "Minimal-Signatur"
  → "Minimalsignatur", "Add-in Vorlagen" → "Outlook Add-In" (auch in
  Vorlagen-Richtlinien-Sektion). Neue Platzhalter-Spalte "Werbebanner" (Demnächst)
  vor Outlook Add-In eingefügt, ebenso als neue Zeile in Vorlagen-Richtlinien.
- Zwei verwaiste Testdateien aus dem Arbeitsverzeichnis entfernt
  (CHANGELOG.md.new, templates/Test.html/.txt — nie committet).

## v1.4.350 — 2026-07-02 — refactor: Einstellungen in 8 Tabs aufgeteilt + mehrere Fixes

Einstellungen war auf 7 Abschnitte in einer Seite angewachsen. Neue Struktur:
Allgemein (Zugangsdaten+Benachrichtigungen), Signatur, S/MIME, Update, Erweitert
(+ Test-Mail senden, Neustart-Buttons), Einrichtung, Outlook Add-in, Backup
(+ Konfiguration-Export/Import). Neue Routen /settings/signature, /settings/smime,
/settings/update. POST /settings bleibt unverändert (generischer Save-Endpoint).

Zusätzliche Fixes im selben Rutsch:
- Dashboard "Fallback"-Zahl war klickbar, zeigte aber leeres Audit-Protokoll —
  stats.increment("fallback") hatte kein passendes _audit("fallback", ...) im
  Code (handler.py); Audit-Log-Query fand nie etwas. Ergänzt.
- Dashboard "In Flight"-Kachel zeigt jetzt aktive Verarbeitung + im Wartungsmodus
  zurückgehaltene Mails zusammen (vorher nur aktive Verarbeitung, praktisch immer 0
  da Verarbeitung nur Millisekunden dauert).
- Template-Editor "Verfügbare Variablen" listet jetzt zusätzlich konfigurierte
  custom.*-Variablen dynamisch (vorher nur statische user.*-Liste).
- Signatur → Signaturvariablen: "user.email" korrigiert zu "user.mail" (korrekter
  Jinja-Variablenname, siehe graph_client.UserData).
- Postfächer-Tabelle: Spalten umbenannt (Vorlage→Standard-Vorlage, Minimalsignatur→
  Minimal-Signatur, Standardsignatur→Signatur, Vorlagenrichtlinien→Vorlagen-
  Richtlinien) und neu sortiert: Status, Postfach, Signatur, S/MIME,
  Vorlagen-Richtlinien, Standard-Vorlage, Minimal-Signatur, Add-in Vorlagen.

## v1.4.348 — 2026-07-01 — fix: Lexware-Formatkorrektur — zwei weitere Leerraum-Quellen

Screenshot-Vergleich zeigte weiterhin deutlichen Abstand zwischen dem Metadaten-
Block (Von:/Gesendet:/.../Signiert von:) und "Sehr geehrte...". Zwei zusätzliche
Quellen identifiziert und behoben:
- _fix_lexware_empty_p: entfernt einen leeren <p><o:p>&nbsp;</o:p></p>-Absatz,
  den Lexware zwischen Metadaten-Block und dem zentrierten Inhaltsblock einfügt.
  Läuft vor _fix_lexware_centering, solange align=center noch als Erkennungsmerkmal
  vorhanden ist.
- _fix_lexware_top_gap: nullt das verbleibende padding-top (z.B. 6.75pt) der
  ERSTEN Zelle direkt innerhalb von templateBody — vorher blieb dort ein
  kleiner Rest-Abstand über dem Anschreiben, da _fix_lexware_padding bewusst
  nur horizontales Padding nullt. Betrifft nur diese eine Zelle, nicht die
  gesamte templateBody-Struktur (keine anderen Absatzabstände verändert).

## v1.4.346 — 2026-07-01 — feat: Lexware-Formatkorrektur entfernt überflüssige Leerzeile

_fix_lexware_empty_row: entfernt eine komplett leere Tabellenzeile
(<tr><td></td></tr>), die Lexware unmittelbar vor dem eigentlichen
Nachrichtentext (id="templateBody") einfügt — erzeugte eine sichtbare
Leerzeile direkt über "Sehr geehrte Damen und Herren...". Nur die
unmittelbar vorangehende leere Zeile wird entfernt (Lookahead auf
templateBody), keine anderen Tabellenzeilen betroffen.

## v1.4.344 — 2026-07-01 — feat: Lexware-Formatkorrektur erweitert um Padding-Einzug

_fix_lexware_padding: nullt horizontales Padding (links/rechts) in verschachtelten
Lexware-Zellen, behält vertikales Padding für Absatzabstand. Ursache: selbst nach
align=left blieb ein sichtbarer Einzug durch echtes CSS-Padding (z.B.
padding:0cm 13.5pt 6.75pt 13.5pt auf der Text-Zelle, padding:7.5pt auf der
äußeren Wrapper-Zelle). Regex-Fix: padding-Deklaration muss nicht mehr zwingend
mit ";" enden — griff vorher nicht, wenn padding die letzte Style-Deklaration
vor dem schließenden Anführungszeichen war.
_fix_lexware_format bricht jetzt zusätzlich ab, falls bereits ein exo-sig-start-
Marker im Text steckt (Verteidigung gegen SKIP_SIG_IN_THREAD=False-Edge-Case) —
in der Standard-Pipeline strukturell ohnehin ausgeschlossen.
Mit realistischem Pipeline-Test verifiziert (Fix vor Signatur-Injektion,
Signatur danach unverändert angehängt).

## v1.4.342 — 2026-07-01 — feat: Lexware-Formatkorrektur erweitert um Schrift (Calibri 11pt)

_fix_lexware_font: normalisiert font-family/mso-fareast-font-family/mso-bidi-font-family
und font-size innerhalb der templateBody-Zelle auf Calibri 11pt. Ursache: Lexware
setzt dort "Merriweather Sans" (Web-Font, auf den meisten Windows-Systemen nicht
installiert) — Outlook fällt dann auf mso-fareast-font-family zurück (hier:
"Times New Roman"), was optisch vom Rest der Mail abweicht.
_fix_lexware_centering + _fix_lexware_font zusammengefasst unter _fix_lexware_format
als einzigem Aufrufpunkt in mail_processor.inject(). Mit echter Lexware-Beispielmail
getestet: Signatur-Block bleibt byte-identisch unangetastet.

## v1.4.340 — 2026-07-01 — feat: Format von Lexware-Nachrichten korrigieren

Lexware-Rechnungsmails wickeln den Nachrichtentext in verschachtelte
<div align=center>-Blöcke, erkennbar am internen id="templateBody"-Marker —
dadurch erscheint die ganze Mail als schmale zentrierte Spalte statt
linksbündig. Neue Option unter Erweitert (LEXWARE_FIX_FORMAT, Standard: aus):
stellt bei Erkennung des Markers alle betroffenen div-Ausrichtungen auf
left um. Wirkt nur auf den Original-Nachrichtentext VOR der Signatur-
Injektion — die Gateway-Signatur selbst ist strukturell nicht betroffen.
Ohne templateBody-Marker bleibt jede Mail unangetastet (auch bei zufälligem
align=center in anderen Mails), getestet mit echter Lexware-Beispielmail.

## v1.4.338 — 2026-07-01 — fix: _strip_display_names — Header-Folding für viele Empfänger

_strip_display_names schrieb die bereinigte To/Cc/Bcc-Zeile bisher unfolded auf eine
einzige Zeile. Bei vielen Empfängern (z.B. Verteiler) hätte das die 998-Oktett
SMTP-Zeilenlängengrenze (RFC 5321/5322) überschreiten können. Neue Hilfsfunktion
_fold_header_line faltet bei >200 Zeichen an RFC-5322-Continuation-Grenzen (CRLF +
ein Leerzeichen). Mit 20 synthetischen Empfängern getestet: korrekt gefaltet
(max. Zeilenlänge 189), Body weiterhin byte-identisch, kein bare LF.

## v1.4.336 — 2026-07-01 — fix: _strip_display_names produzierte bare LF (Exchange 550 5.6.11)

Regression aus v1.4.328/330: _strip_display_names rief msg.as_bytes(policy=compat32)
auf, um To/Cc/Bcc ohne Display-Namen neu zu schreiben. compat32 erzwingt KEIN CRLF —
die komplette Nachricht (inkl. S/MIME-signiertem Body) wurde mit bare LF (\n) neu
serialisiert. Exchange (vivawest.de) lehnte die Mail mit 550 5.6.11
SMTPSEND.BareLinefeedsAreIllegal ab (NDR). Gleicher Fallstrick wie in CLAUDE.md für
ACME-Replies dokumentiert — diesmal im normalen S/MIME-Outbound-Pfad.
Fix: _strip_display_names manipuliert jetzt nur die betroffenen Header-Zeilen auf
Byte-Ebene (Header-Block vor der ersten Leerzeile), Body bleibt exakt byte-identisch —
kein Re-Serialisieren über email.generator, keine Gefährdung der S/MIME-Signatur.

## v1.4.334 — 2026-07-01 — feat: Rollback auf gewählte Release-Version

Bisher kannte der Updater nur "neuester main-Commit" oder "neuestes Release-Tag" —
kein Weg, gezielt eine bestimmte (ältere) Version zu wählen. Neu im Kanal "Releases":
Dropdown mit allen veröffentlichten Versionen (GET /api/system/update/releases,
liest GitHub Releases). Auswahl einer älteren Version als der laufenden zeigt eine
Rollback-Warnung. POST /api/system/update akzeptiert jetzt target_version; der
Host-Watcher (update-watcher.sh) checkt bei gesetztem TARGET_VERSION exakt diesen
Tag aus (git reset --hard vX.Y.Z) statt immer das neueste Tag.
Ohne target_version bleibt das bisherige Verhalten (neuestes Tag) unverändert.
Hinweis: nur der Code-Stand wird gewechselt — data/settings.json bleibt unverändert
und ist nicht automatisch mit einer älteren Version rückwärtskompatibel geprüft.

## v1.4.332 — 2026-07-01 — fix: Preview-Button in Wartungsmodus-Queue erneut funktionslos (Namenskollision)

Zwei globale Funktionen namens openPreview: Wartungsmodus-Queue (window.openPreview,
in IIFE) vs. Selbsttest-Vorschau (function openPreview, global deklariert, weiter unten
im Dokument). Die spätere globale function-Deklaration überschreibt window.openPreview
beim Parsen — Klick auf "Preview" in der Held-Mails-Tabelle rief die Selbsttest-Funktion
mit der Mail-UUID als Array-Index auf → TypeError auf undefined, Modal öffnete sich nie,
kein sichtbarer Fehler. Selbsttest-Funktion umbenannt zu openSelftestPreview.
Regression seit v1.4.310 (dort war der Preview-Button schon einmal kaputt und gefixt,
aber die neu hinzugekommene Selbsttest-Funktion hat den Namen erneut überschrieben).

## v1.4.330 — 2026-07-01 — fix: Calendaring-Ausnahme in setup_exo_connector.ps1 verankert

Die Transport-Regel-Ausnahme ExceptIfMessageTypeMatches=Calendaring (v1.4.328) wurde
zunächst nur ad-hoc live auf dem Tenant gesetzt, nicht im Setup-Code. Jetzt in
setup_exo_connector.ps1 nachgezogen (New-TransportRule + Set-TransportRule bei
bestehender Regel), damit sie bei jedem Setup/Re-Setup automatisch mitkommt statt
bei einem Reset verloren zu gehen.

## v1.4.328 — 2026-07-01 — fix: Display-Namen immer entfernen (kein Retry) + Kalender-Ausnahme in Transport-Regel

graph_reinject: send_via_graph_mime() entfernt Display-Namen aus To/Cc/Bcc
jetzt IMMER vor dem ersten sendMail-Call (_strip_display_names), statt nur
als Retry nach einem fehlgeschlagenen ersten Versuch. Der SMTP-Envelope
(RCPT TO) war schon immer korrekt — das Problem lag ausschließlich im
MIME-To-Header, den Exchange gegen den GAL validiert und bei unbekannten
Display-Namen (z.B. "Werf" <extern1@example.net>) mit 400 ErrorInvalidRecipients
ablehnt. Betrifft jeden Absender, der so adressiert — nicht nur Einzelfälle.

Exchange Transport-Regel "Route via EXO Signature Gateway": ExceptIfMessageTypeMatches
= Calendaring gesetzt. Kalendereinladungen/-absagen/-updates erreichen das Gateway
jetzt gar nicht mehr (vorher: Gateway leitete sie unverändert durch, aber sie
liefen unnötig durch IMAP+Graph-Pfad und konnten im Wartungsmodus hängen bleiben).

## v1.4.326 — 2026-07-01 — fix: EC-Schlüssel in Key Vault (ES256 statt RS256) + Graph ErrorInvalidRecipients-Retry

cms_sign: Algorithmus wird jetzt aus dem Zertifikat ermittelt (EC → ES256, RSA → RS256).
EC-Rohsignatur von Key Vault (r||s) wird in DER-kodiertes SEQUENCE{r,s} konvertiert.
signatureAlgorithm-OID im PKCS#7 SignerInfo: ecdsa-with-SHA256 für EC-Certs.
health_check: _check_kv_sign ermittelt Algorithmus ebenfalls aus dem Zertifikat.
Ursache: CASTLE ACME stellt EC-Zertifikate (P-256) aus; KV-Health-Check und
CMS-Signierung haben RS256 hardcoded — führt zu HTTP 400 BadParameter in Key Vault.

graph_reinject: Bei sendMail HTTP 400 ErrorInvalidRecipients (Exchange kann
Display-Name nicht im GAL auflösen) wurde zunächst ein Retry ohne Display-Namen
eingebaut — in v1.4.328 durch einen strukturellen Fix ersetzt (siehe dort).

## v1.4.325 — 2026-07-01 — feat: Selbsttest mit echten Signaturen + Vollbild-Vorschau

Selbsttest: Dropdowns "Signaturvorlage" und "Benutzer" (aus MAILBOX_CONFIG + templates/).
Bei Auswahl wird die echte gerrenderte Signatur via signature_engine.render() + Graph
get_user() verwendet. Neuer Endpoint GET /api/test/mail-processor/options.
Vorschau-Modal jetzt Vollbild (padding:16px inset statt max-width/max-height),
iframes füllen den verfügbaren Platz vollständig (flex:1, min-height:0).

## v1.4.324 — 2026-06-30 — fix: update-watcher.sh portabel (REPO auto-detect, exec statt systemctl restart)

REPO wird jetzt aus dem Skript-Verzeichnis ermittelt (dirname $0) statt hardcoded
/opt/exo-gateway — funktioniert auf Azure-VM und Raspi-Dev. systemctl restart
exo-gateway-updater ersetzt durch exec "$0" (re-exec in-place, systemd startet
Service bei Prozessende automatisch neu). Executable-Bit in git persistiert (100755).

## v1.4.323 — 2026-06-30 — fix: SSO-Button nur wenn Request-Host zur konfigurierten Domain passt

Login-Seite prüft ob der Browser-Host (Host-Header) mit dem SSO-Redirect-Host
(ADDIN_BASE_URL / PUBLIC_HOSTNAME) übereinstimmt. Bei Mismatch (z.B. Raspi via
lokaler IP): kein SSO-Button, stattdessen Hinweis "nur über sig.example.com
verfügbar" + lokaler Login direkt aufgeklappt (open). Verhindert dass der User
nach lokalem Login auf der Azure-VM landet (SSO-Callback geht immer zu sig.example.com).

## v1.4.322 — 2026-06-30 — feat: Selbsttest-Vorschau (Eingabe vs. Ausgabe Modal)

Selbsttest zeigt pro Test einen "Vorschau"-Knopf. Klick öffnet Modal mit zwei
sandboxed iframes nebeneinander: links "Eingabe · Mail-Client" (synthetisches MIME),
rechts "Ausgabe · Gateway-injiziert" (Ergebnis nach inject()). Schließen per ×,
Klick neben Modal oder Escape.

## v1.4.321 — 2026-06-30 — feat: In-Process Selbsttest (12 Tests, Knopf in Erweitert)

Neues Modul app/self_test.py mit 12 synthetischen MIME-Tests für mail_processor.inject():
Outlook Desktop Reply/CSS-Reihenfolge, OWA, iOS Mail, verschachtelter Thread,
SKIP-auf-Marker, SKIP-auf-Class-Sentinel, kein falscher SKIP, Client-Sig-Strip,
Separator-Schutz, Class-Sentinel-Wrapper. Neuer API-Endpoint POST /api/test/mail-processor,
Knopf "Selbsttest ausführen" in Erweitert-Tab mit tabellarischer Ergebnisanzeige.

fix: Fingerprint komplett aus _has_sig_in_thread entfernt — die Class-Sentinel
(class="exo-gateway-sig") deckt den iOS-Mail-Fall ab; Fingerprint verursachte
false-positive SKIP wenn Sender's Client-Sig im zitierten Bereich lag.

## v1.4.319 — 2026-06-30 — feat: class="exo-gateway-sig" Sentinel für iOS Mail Detection

Ergänzt den gateway-injizierten Sig-Wrapper mit class="exo-gateway-sig".
Class-Attribute überleben iOS Mail quoting (anders als HTML-Kommentare und IDs).
_has_sig_in_thread prüft jetzt zusätzlich auf diesen Class-Sentinel.
Damit ist die iOS Mail SKIP_SIG_IN_THREAD-Erkennung ohne Fingerprint korrekt.

## v1.4.317 — 2026-06-30 — fix: _has_sig_in_thread Fingerprint nur bei erkannter Quote-Grenze

Verfeinerung von v1.4.315/316: Fingerprint-Check wird wieder verwendet, aber nur wenn
_find_first_quote_wrapper_pos einen Quote-Boundary findet (first_quote is not None).
Ohne erkannte Grenze wäre search_area die gesamte E-Mail inkl. Compose-Bereich, was
die eigene Client-Sig des Senders als False Positive trifft.
Mit erkannter Grenze (z.B. blockquote bei iOS Mail) ist die Suche auf den zitierten
Bereich eingeschränkt — so bleibt der iOS-Mail-Fallback erhalten.

## v1.4.315 — 2026-06-30 — fix: _has_sig_in_thread Fingerprint-Check entfernt (false positive bei Thread-History)

Ursache: Der Fingerprint-Check in _has_sig_in_thread verwendete dieselben Tokens wie der
Sender's eigene Outlook-Client-Signatur in alten Thread-Nachrichten. Bei Replies auf Threads
mit historischen echten E-Mails trat SKIP_SIG_IN_THREAD fälschlicherweise ein → keine Sig.
Fix: Fingerprint aus _has_sig_in_thread entfernt. Nur noch Marker (<!-- exo-sig-start -->)
und Sentinel (id="exo-sig-s" inkl. x_-Präfix von Exchange) werden geprüft.
Marker-Erkennung bei Return True jetzt sichtbar als INFO (nicht mehr stumm).

## v1.4.313 — 2026-06-30 — fix: Outlook-Desktop-Separator wird als Sig-Kandidat gestrippt + Diagnose-Logs

Ursache: _strip_wordsection_sig markierte alle unnamed top-level divs als potenzielle
Sig-Kandidaten. Die Outlook-Desktop-Separator-Div (border:none + 1pt solid) hat keine
bekannte ID und wurde daher als letzter Kandidat gewählt und via Fingerprint-Check (61%)
entfernt. Damit war kein Quote-Block mehr vorhanden und _append_html_sig konnte die
Signatur nirgends vor dem Zitat platzieren.

Fix: Separator-Divs werden jetzt in _strip_wordsection_sig wie divrplyfwdmsg behandelt
und übersprungen. Zusätzlich INFO-Logs in _inject_into_multipart, _append_html_sig und
beim SKIP_SIG_IN_THREAD-Guard für bessere Diagnosierbarkeit.

## v1.4.312 — 2026-06-30 — fix: Outlook-Desktop-Separator Regex reihenfolgeabhängig

Ursache: CSS-Properties im style-Attribut können in beliebiger Reihenfolge stehen.
Das vorherige Regex setzte border:none vor border-top vor padding voraus.
Outlook Desktop gibt die Properties manchmal in anderer Reihenfolge aus, daher kein Match.

Fix: Lookahead-basierte Regex die jede Property unabhängig von Position prüft.
Padding-Pflicht entfernt (border:none + 1pt solid reicht als Erkennungsmerkmal).
Gleiche Änderung in _find_first_quote_wrapper_pos. 11 Testfälle grün.

## v1.4.311 — 2026-06-30 — fix: border-top Pattern zu breit — trifft dekorative Trenner in Firmen-Templates

Ursache: Das Regex für Outlook-Desktop-Antwort-Trenner matchte jedes
<div style="border:none;border-top:solid..."> — viele E-Mail-Templates nutzen
dasselbe Muster für dekorative Linien. Dadurch wurde die Signatur an eine
falsche (unsichtbare) Stelle im gequoteten Inhalt eingefügt.

Fix: Enge Regex die nur das exakte Outlook-Desktop-Muster trifft:
  border:none; + border-top:solid #XXXXXX 1pt + padding:3pt
(Alle drei Merkmale zusammen sind einzigartig für Outlooks Attribution-Div.)
Dekorative Trenner (andere Breite, ohne padding:3pt) werden nicht mehr getroffen.
Gleiche Änderung in _find_first_quote_wrapper_pos.

## v1.4.310 — 2026-06-30 — fix: Wartungsmodus Preview-Button funktionslos (JS Infinite Loop)

Ursache 1: applyMaintenanceState → loadHeldMails → applyMaintenanceState → endlose Rekursion.
Getrennt in _applyModeUI (nur Toggle/Label) und loadHeldMails (nur Daten), kein gegenseitiger Aufruf.
Ursache 2: openPreview war async → silent Promise-Rejection bei fehlendem DOM-Element.
Jetzt sync mit try/catch + alert. Preview-Button immer gerendert (has_preview-Flag entfernt).

## v1.4.309 — 2026-06-30 — feat: Wartungsmodus (Mails halten statt zustellen)

Neuer Modus unter Einstellungen → Erweitert → Wartungsmodus:
- Mails werden vollständig verarbeitet (Signatur, S/MIME), aber NICHT zugestellt
- Zurückgehaltene Mails (max. 100) in /app/data/held_mails/ gespeichert (Container-Restart-sicher)
- Web UI: Tabelle mit Von/An/Betreff/Zeit, Preview-Modal (iframe), Löschen, Zustellen
- Dashboard-Banner wenn Modus aktiv (Anzahl zurückgehaltener Mails, Link zu Erweitert)
- Neuer stats-Key "held"; API: /api/maintenance/mails, /preview, DELETE, /release, /mode
- Nur Outbound-Kanal betroffen (ACME-Replies, Auto-Submitted, Calendar-Pass-Through unberührt)

## v1.4.307 — 2026-06-30 — feat: Thunderbird-Pattern + Positions-Warnung bei verdächtig tiefem Separator

- Thunderbird `moz-cite-prefix` als neues Quote-Pattern in `_append_html_sig`
- WARNING-Log wenn Einfügepunkt > 8 000 Zeichen ins Dokument (hinweist auf möglichen Fehlmatch)

## v1.4.305 — 2026-06-30 — fix: Signatur in Outlook-Desktop-Antworten am falschen Ort

Ursache: Bei Outlook-Desktop-Antworten mit verschachteltem Forward in der Mail-Kette
gab es keinen äußeren divRplyFwdMsg (OWA-Format). Das einzige divRplyFwdMsg war der
innere Anton→BERTA-Forward. Die Signatur landete daher mitten in der Mailkette
statt direkt nach dem neuen Antworttext.

Zwei Fixes:
1. Outlook-Desktop-Reply-Trenner erkannt: <div style="border:none;border-top:solid ...">
   (Standard-Trenner den Outlook Desktop zwischen Antworttext und Zitat einfügt)
2. Früheste Position statt "erstes treffsicheres Muster": _append_html_sig prüft
   jetzt alle Patterns und nimmt die kleinste Position — verhindert, dass ein
   tief verschachtelter innerer Separator gewinnt.
Zusätzlich: x_divRplyFwdMsg (Exchange x_-Prefix), divfwdmsg ergänzt.

## v1.4.303 — 2026-06-30 — feat: Vorlagenrichtlinien Add-in Vorlagen produktiv

Standard-Richtlinie "Add-in Vorlagen" ist jetzt funktional:
- TEMPLATE_POLICIES.addin: "*" | [liste] — steuert welche Templates im Outlook
  Add-in für Postfächer mit use_policy=true angezeigt werden
- api_addin_templates: respektiert use_policy → liefert Templates aus Policy
  (addin + sig für default_template) statt per-Postfach-Wert
- UI: Add-in Vorlagen-Zeile in Standard-Richtlinien mit vollständigem
  Details-Control (Alle / Einzelauswahl), savePolicies schreibt TEMPLATE_POLICIES.addin

## v1.4.301 — 2026-06-30 — feat: Vorlagenrichtlinien in Betrieb (Standard-Richtlinie aktiv)

Standard-Richtlinie "Standardsignatur" ist jetzt funktional:
- Neuer Setting-Key TEMPLATE_POLICIES {sig: template_name} — gespeichert via
  Speichern-Button im Vorlagenrichtlinien-Block auf der Postfächer-Seite
- Neue Spalte "Vorlagenrichtlinien" (Checkbox, default an) wird mit Postfach-
  Config gespeichert (use_policy: true/false im MAILBOX_CONFIG-Eintrag)
- handler.py: wenn use_policy=true → template aus TEMPLATE_POLICIES.sig statt
  per-Postfach-Template; Vorlage-Dropdown wird ausgegraut
- GET /api/settings/template-policies gibt aktuelle Richtlinien zurück
- Benutzerdefinierte Richtlinien + Interne Gruppen bleiben Demnächst

## v1.4.299 — 2026-06-30 — feat: Vorlagenrichtlinien Sektion + Spaltenumbau Postfächer

Postfächer-Seite: Spalten umbenannt und neu geordnet (Standardsignatur, Vorlage,
Minimalsignatur, Add-in Vorlagen, Vorlagenrichtlinien übernehmen, S/MIME, Status).
Neue Spalte "Vorlagenrichtlinien übernehmen" (Demnächst, default an) — wenn aktiv,
werden Vorlage/Minimalsignatur/Add-in-Vorlagen-Dropdowns pro Zeile ausgegraut.
Vorlagenrichtlinien-Block von Einstellungen → Postfächer verschoben, umbenannt
in "Vorlagenrichtlinien"; erweitert um Standard-Richtlinien (3 nicht löschbare)
und Benutzerdefinierte Richtlinien mit Vorschau (Entra-Attribut / Interne Gruppe / Zeitraum).

## v1.4.297 — 2026-06-30 — feat: Alle-aktivieren Buttons + Platzhalter Vorlagen-Regeln

Postfächer-Seite: zwei Buttons unterhalb der Filterbox — "Alle Signatur aktivieren"
und "Alle S/MIME aktivieren" (Toggle: alle an / alle aus wenn schon alle an).
Einstellungen: neuer Demnächst-Platzhalter "Regeln zum Zuweisen von Vorlagen"
(Vorschau der geplanten Regel-Tabelle mit Bedingung/Wert/Vorlage).

## v1.4.295 — 2026-06-30 — fix: Backup-Restore merged USER_BOOKINGS; fetch-bookings-urls CLIENT_ID Bug

Backup-Restore: USER_BOOKINGS (Bookings-URLs) aus dem laufenden System werden in
die wiederhergestellten Settings gemergt — URL-Daten gehen beim Restore nicht
mehr verloren. Nebenfix: api_fetch_bookings_urls verwendete falschen Key
"APP_ID" statt "CLIENT_ID" → Endpoint funktioniert jetzt korrekt.

## v1.4.294 — 2026-06-30 — fix: Backup-Restore warnt wenn auth.pfx überschrieben wird

Nach Restore: gelbes Warn-Banner wenn auth.pfx aus dem Backup wiederhergestellt
wurde — mit Hinweis zur Prüfung der Entra App-Registrierung.

## v1.4.293 — 2026-06-30 — fix: DG-Check falsch-negativ bei EXO-Verbindungsfehler + scrollbare S/MIME-Regeln-Tabelle

PS-Skript: Connect-ExchangeOnline jetzt mit ErrorAction Stop — schlägt die
Verbindung fehl, erscheint ein klarer Fehler statt fälschlicherweise
„Nicht in Distribution Group". DG-Abruf-Fehler ($dgFetchError) wird
ebenfalls explizit gemeldet statt als Mitgliedschaft-Negativ gewertet.
S/MIME-Regeln-Platzhalter: Tabelle jetzt horizontal scrollbar.

## v1.4.292 — 2026-06-30 — feat: Minimalsignatur-Platzhalter in Einstellungen und Postfächer

Einstellungen: Minimalsignatur-Zeile zu vollständigem Platzhalter-Block
ausgebaut (gleicher Stil wie automatische S/MIME-Regeln, ausgegraut).
Postfächer: neue Spalte „Minimalsignatur" mit Vorlage-Dropdown direkt
rechts neben „Signatur", Spalten-Header mit „Demnächst"-Badge.

## v1.4.291 — 2026-06-30 — feat: Platzhalter für automatische S/MIME-Regeln

Ausgegraut-Vorschau der geplanten Funktion „Automatische S/MIME-Regeln"
im S/MIME-Abschnitt: Verschlüsseln / Signieren / Nicht signieren nach
Absender, Empfänger oder Kombination. Noch nicht implementiert.

## v1.4.290 — 2026-06-30 — feat: Signierung global ein/ausschalten + Nicht-signieren-Trigger

Neuer Schalter „Automatisch signieren" (Standard: ein) steuert ob S/MIME-
Signaturen für alle Nutzer mit vorhandenem Zertifikat angewendet werden.
Neuer „Nicht-signieren-Trigger" (Standard: #nosig): Schlüsselwort im Betreff
unterdrückt die Signierung für eine einzelne Mail.

## v1.4.289 — 2026-06-30 — feat: Benutzer-Overrides dynamisiert

Neue einheitliche Override-Tabelle: E-Mail per Dropdown (aktive Postfächer)
oder manueller Eingabe, Variablen-Auswahl aus allen vordefinierten (user.*)
und eigenen Variablen (custom.*), freie Texteingabe für den Wert.
Speichert in USER_OVERRIDES; rückwärtskompatibel mit USER_WEBSITES.
Backend (graph_client.py) wendet USER_OVERRIDES mit höchster Priorität an.

## v1.4.288 — 2026-06-30 — fix: Was-ist-neu Daten im check-Endpoint mitliefern

Changelog-Differenz wird jetzt direkt im /api/system/update/check Response
mitgeliefert (kein separater GitHub-Fetch mehr). Behebt den Fehler, dass
der "Was ist neu?"-Link auf der Azure VM nie erschien (zweiter Fetch schlug
still fehl).

## v1.4.287 — 2026-06-30 — feat: Was-ist-neu Modal bei verfügbarem Update

"Was ist neu?"-Link erscheint neben "Update verfügbar: X.X.X".
Zeigt Changelog-Differenz zwischen installierter und neuer Version
in einem Modal an. Eintragsanzahl wird nach dem Laden angezeigt.

## v1.4.286 — 2026-06-30 — fix: Untermenü horizontal scrollbar auf Mobile

overflow-x:auto + white-space:nowrap auf .nav-sub-tabs — nur das Menü
scrollt, nicht die ganze Seite. Scrollbar unsichtbar (scrollbar-width:none).

## v1.4.285 — 2026-06-30 — fix: Update-Spinner und Countdown funktionieren jetzt wirklich

Race Condition: Browser pollte Status sofort nach Trigger, fand state=idle
(Watcher in sleep 5), stoppte das Polling und setzte Button zurueck.
Erster Poll jetzt erst nach 6s Wartezeit — Watcher hat dann den Trigger
sicher aufgenommen und state=running geschrieben.

## v1.4.284 — 2026-06-30 — feat: Bookings URL im Postfach-Status-Dialog

Knopf aus Einstellungen entfernt. Bookings URL wird jetzt im Detaildialog
(i-Button) pro Postfach angezeigt. Bei "Status aktualisieren" werden URLs
automatisch mitermittelt. Einzelne URL per Knopf im Dialog abrufbar.

## v1.4.283 — 2026-06-30 — fix: Booking-URL-Feedback verbessert

Meldung nach Ermittlung: "N Adressen eingerichtet" statt "N URLs gespeichert".
Spinner animiert waehrend des Ladens.

## v1.4.282 — 2026-06-30 — fix: Changelog-Rendering und _esc-Duplikat behoben

Doppelte _esc-Definition: zweite Version (Zeile 1313) escapte kein < und >, dadurch
wurde z.B. <select> in CHANGELOG-Texten als echtes HTML-Element gerendert.
Zusammengefasst in eine korrekte Definition. Neue CHANGELOG-Eintraege werden jetzt
oben eingefuegt statt am Ende angehaengt.

## v1.4.281 — 2026-06-30 — fix: user.website und user.bookingsUrl zweizeilig in Variablentabelle

colspan="2" + Label oben, Eingabefeld/Button darunter — bessere Lesbarkeit auf kleinen Screens.

## v1.4.279 — 2026-06-30 — fix: Countdown immer anzeigen, _updInitiatedHere entfernt

_updInitiatedHere-Flag war zu fragil: manuelle Seitenaktualisierung während
des Updates setzte es zurück, danach kein Countdown und kein Auto-Reload mehr.
Gelöst durch Entfernen des Flags — Countdown erscheint jetzt immer bei success.
## v1.4.276 — 2026-06-30 — refactor: Eigene Variablen — Select-Dropdown statt Datalist

Text-Input mit Freitext-Suche durch sauberes `<select>`-Dropdown ersetzt,
einheitlich mit dem Website-Feld.

## v1.4.274 — 2026-06-30 — fix: user.website als globaler fester URL-Wert für alle Nutzer

WEBSITE_URL-Einstellung statt Entra-Feld-Selektor. Ein URL-Wert gilt für
alle Nutzer; per-User-Overrides (USER_WEBSITES) bleiben als Vorrang erhalten.

## v1.4.272 — 2026-06-30 — fix: Spinner-Animation im Update-Button wiederhergestellt

⟳ im Update-Button drehte sich nicht (statisches Zeichen nach Refactoring).
_spin()-Hilfsfunktion stellt CSS-Animation für alle Zustände wieder her.

## v1.4.270 — 2026-06-30 — fix: Watcher-Service via /bin/bash statt direktem Exec

ExecStart=/bin/bash /opt/exo-gateway/update-watcher.sh verhindert
203/EXEC dauerhaft — Datei-Modus (644 vs. 755) spielt keine Rolle mehr.
Bestehende VM: Service-File manuell patchen + systemctl daemon-reload.

## v1.4.268 — 2026-06-30 — feat: Bookings-URL automatisch bei neuem Postfach ermitteln

Beim Speichern der Postfach-Konfiguration werden Bookings-URLs für neue
Einträge (nicht in USER_BOOKINGS) im Hintergrund via PS ermittelt.

## v1.4.266 — 2026-06-30 — feat: user.website + Bookings-URL konfigurierbar

- "Feste Variablen" → "Vordefinierte Variablen"
- user.website: globaler URL-Wert, einmal eingetragen gilt für alle
- user.bookingsUrl: URL-Schema angezeigt; Button "Booking-URLs ermitteln"
  ruft PS Get-Mailbox .ExchangeGuid.ToString("N") auf → URL berechnet
- Neuer Endpoint: POST /api/mailboxes/fetch-bookings-urls

## v1.4.264 — 2026-06-30 — refactor: Update-JS komplett neu geschrieben, kein localStorage

Update-Mechanismus von Grund auf überarbeitet. Kein localStorage mehr — Status-Datei
ist einzige Wahrheitsquelle. `_updInitiatedHere`-Flag steuert 30s-Auto-Reload
(nur wenn dieses Tab das Update gestartet hat). Ein Code-Pfad statt Init + Poll-Pfad.
`_updClear()` vor location.reload() verhindert Reload-Loop dauerhaft.

## v1.4.262 — 2026-06-30 — fix: Execute-Bit update-watcher.sh nach Edit wiederherstellen

Edit-Tool setzt Datei-Permissions auf 644 zurück. Nach Edit von update-watcher.sh
zwingend `git update-index --chmod=+x` nötig, sonst 203/EXEC auf der VM.

## v1.4.260 — 2026-06-30 — fix: Stale-running-Status und Endlos-Spinner

Drei Schutzmaßnahmen: Watcher löscht veraltetes state=running beim Start,
Polling-Timeout gilt auch bei state=running (nicht nur idle), "Abbrechen"-Button
im Spinner-Zustand sichtbar.

## v1.4.258 — 2026-06-30 — fix: Update-Reload-Schleife nach erfolgreichem Update

Init-Block fand state=success → _updShowSuccess mit autoReload=true → Reload →
Loop. Fix: Init nutzt autoReload=false; 5s-Countdown ohne _updClear().

## v1.4.256 — 2026-06-30 — feat: Neuerungen vor dem Update anzeigen

Nach "Auf Updates prüfen" werden CHANGELOG-Einträge zwischen installierter und
verfügbarer Version von GitHub geholt und als aufklappbare Liste angezeigt.
Neuer Endpoint: GET /api/system/update/whats-new?from_version=&to_version=

## v1.4.254 — 2026-06-30 — fix: update-watcher.sh als ausführbar in git markiert

git reset --hard stellte Datei immer als 644 wieder her (100644 im Index).
`git update-index --chmod=+x` behebt das dauerhaft (100755).

## v1.4.252 — 2026-06-30 — fix: Update-Button zeigt Fortschritt direkt im Button-Text

Spinner war unsichtbar (kleiner grauer Text außerhalb des sichtbaren Bereichs).
Button-Text selbst ändert sich: "⟳ Wird gestartet…" → "⟳ Aktualisiert…".

## v1.4.249 — 2026-06-30 — fix: Update-Status überlebt Seiten-Refresh (localStorage) + Heartbeat-Timeout 5min

## v1.4.247 — 2026-06-30 — fix: update-watcher.sh setzt HOME explizit (Azure Run Command)

## v1.4.245 — 2026-06-30 — fix: Update-UI zeigt Feedback bei Container-Neustart + Watcher-Heartbeat sofort

Update-Polling zeigt jetzt "Container wird neu gestartet" statt still einzufrieren
wenn die Verbindung während docker compose up kurz abbricht.
Nach erfolgreichem Update automatischer Seiten-Reload nach 5s.
update-watcher.sh: Heartbeat wird jetzt sofort beim Start geschrieben (nicht erst nach 60s).

## v1.4.243 — 2026-06-30 — feat: Eigene Template-Variablen aus Entra-Attributen (custom.*)

Neue Sektion "Eigene Variablen" in Signatur-Card: beliebige Entra-Attribute
als {{ custom.varname }} in Signaturvorlagen verwenden.
Dropdown mit Filterfunktion (datalist) für alle verfügbaren Entra-Felder.
Feste Variablen als aufklappbare Referenz erhalten.
graph_client: _SELECT_FIELDS erweitert (givenName, surname, streetAddress, city,
state, postalCode, country, faxNumber, employeeId), custom dict in UserData.
signature_engine: custom als eigener Template-Context-Key.

## v1.4.241 — 2026-06-30 — refactor: Fallback-Checkbox nach Signatur-Card verschoben

## v1.4.239 — 2026-06-30 — refactor: Allgemein-Tab neu strukturiert

Benachrichtigungen direkt nach Allgemein verschoben.
Signatur-Verhalten + Benutzer-Overrides + Signaturvariablen in eine Card zusammengeführt.
TLS / Let's Encrypt und Log-Einstellungen (Log-Level, -Aufbewahrung, -Zeitzone) nach Erweitert verschoben.
Konfiguration sichern + Neustart in eine Card zusammengeführt.

## v1.4.238 — 2026-06-30 — feat: Tagesbericht erweitert (Monatsstats, Graph/KV-Calls, Gateway-Info)

## v1.4.237 — 2026-06-30 — feat: "Container neu starten" Button (docker compose restart via Watcher)

## v1.4.236 — 2026-06-29 — fix: git pull → git fetch+reset --hard (verhindert "would be overwritten"-Fehler)

## v1.4.235 — 2026-06-29 — refactor: Gateway-Update von Erweitert nach Allgemein verschoben

## v1.4.234 — 2026-06-29 — feat: Update-Channel (main/release) + GitHub-Check vor Update

Update-UI zeigt jetzt verfügbare Versionen an bevor das Update gestartet wird.
Kanal-Wahl: "Entwicklungsstand (main)" oder "Releases (stabil)".
Watcher-Script unterstützt release-Kanal via git fetch --tags + git checkout.
Auto-Check beim Laden der Seite wenn Watcher aktiv ist.
/api/system/update/check — neuer Endpunkt für GitHub-Versionsabfrage.

## v1.4.232 — 2026-06-29 — feat: update-watcher.sh ins Repo aufgenommen + Selbst-Neustart

update-watcher.sh liegt jetzt im Repo-Root und wird via git pull automatisch
aktualisiert. Nach erfolgreichem docker compose up startet der Watcher sich
via systemctl restart selbst neu — so läuft immer die aktuelle Version.
azure-vm-setup.ps1 vereinfacht (kein inline-Script mehr, chmod reicht).
Setup-Tab-Snippet entsprechend gekürzt.

## v1.4.230 — 2026-06-29 — fix: update-watcher.sh: git safe.directory für root-Ausführung

Watcher läuft als root, Repo gehört azureuser → Git verweigert pull mit
"dubious ownership". Fix: git config --global --add safe.directory am Script-Start.
Betrifft azure-vm-setup.ps1 und das Script-Snippet im Einrichtungs-Tab.

## v1.4.228 — 2026-06-29 — feat: Update-UI vollständig + Watcher-Check in Einrichtung

- settings.html: "Software-Update"-Platzhalter entfernt; "Signaturvariablen" live
  (alle verfügbaren Template-Variablen, Links zu Benutzer-Overrides)
- debug.html: "Changelog anzeigen"-Button (letzte 8 Einträge aus CHANGELOG.md),
  Watcher-Status-Badge; Update-Button deaktiviert wenn Watcher nicht antwortet
- setup.html: neuer Schritt "Update-Watcher-Service" — grün wenn Heartbeat aktiv,
  sonst SSH-Script + Anleitung zum Einrichten
- updater.py: watcher_ok() prüft data/.update-heartbeat (max. 2 min alt)
- update-watcher.sh: schreibt alle 60 s einen Heartbeat nach data/.update-heartbeat
- Dockerfile: CHANGELOG.md wird ins Image kopiert (für /api/system/changelog)

## v1.4.226 — 2026-06-29 — feat: Gateway-Update per Web UI (Trigger-Datei + Host-Watcher)

Neues Feature: "Gateway aktualisieren" im Erweitert-Tab.
- Container schreibt data/.update-trigger → Host-Watcher führt git pull +
  docker compose up -d --build aus → Ergebnis in data/.update-status
- Polling alle 3 s, Timeout-Warnung nach 60 s wenn Watcher nicht antwortet
- Anzeige von version_before/version_after, vollständigem Build-Log
- azure-vm-setup.ps1: legt update-watcher.sh + exo-gateway-updater.service an
  und aktiviert den Service automatisch beim ersten Deploy

## v1.4.224 — 2026-06-29 — fix: S/MIME-Entschlüsselung wird jetzt ins Audit-Log geschrieben

`_audit("smime_decrypted")` fehlte im Decrypt-Pfad (handler.py). Stats-Zähler
lief korrekt hoch, aber kein Eintrag in der Audit-DB → Dashboard-Zahl klickbar,
Liste leer. Fix: `_audit()`-Aufruf nach `stats.increment("smime_decrypted")`.

## v1.4.223 — 2026-06-29 — fix: Passwort-Warnung nennt korrekt admin/changeme (nicht nur admin)

Der Sicherheitshinweis (Dashboard + Setup) war auf "Standard-Passwort admin"
hartkodiert. Auf Azure-VMs ist der Platzhalter aber changeme (.env aus
azure-vm-setup.ps1) — der Text war damit irreführend. Jetzt: "Standard-/Platzhalter-
Passwort (admin bzw. changeme)". Auslöser bleibt _password_change_required().
(Hintergrund: Nach Backup-Restore vom Raspi fehlt ADMIN_PASSWORD_HASH in der
restaurierten settings.json — der Raspi nutzte das .env-Passwort, und .env ist
nicht Teil des Backups → auf der VM greift der changeme-Platzhalter → Warnung. Fix:
im Wizard ein Passwort setzen, dann liegt der Hash in settings.json.)

## v1.4.222 — 2026-06-29 — fix: Restore schreibt settings.json zuletzt (Konsistenz) + „geplant"-Backup-Eintrag raus

1. backup_manager.restore_backup: settings.json wird jetzt ZULETZT geschrieben (nach
   data/ und templates/). Damit hinterlässt ein Teilfehler — z.B. PermissionError beim
   Schreiben von templates/ — keinen Halbzustand mehr, bei dem die Postfach-Flags
   (MAILBOX_CONFIG) schon aus dem Backup stammen, der Modus (REINJECT_MODE) aber noch
   der alte ist. settings.json ist der Konsistenz-Anker → alles-oder-nichts.
   (Hintergrund: Backup enthält REINJECT_MODE=imap; ein vollständiger Restore bringt
   den Modus passend zu den S/MIME-Postfächern mit — der zuvor beobachtete Mismatch
   stammte vom abgebrochenen ersten Restore mit Templates-PermissionError.)
2. Einstellungen → Allgemein: „Backup & Wiederherstellung (geplant)"-Platzhalter
   entfernt — Backup/Restore ist über die eigene Seite längst implementiert.

## v1.4.221 — 2026-06-29 — feat: „Jetzt neu starten"-Button nach Backup-Restore

Statt nur den Hinweis „docker compose restart" anzuzeigen, bietet die Backup-Seite
nach erfolgreichem Restore jetzt einen Button „Jetzt neu starten" — ruft das
bestehende /api/restart (os.execv, In-Place-Re-Exec) auf, zeigt einen Countdown
und lädt die Seite neu. docker compose restart bleibt als Alternative genannt.

## v1.4.220 — 2026-06-29 — fix: azure-vm-setup.ps1 chownt auch templates/ (Backup-Restore PermissionError)

Backup-Restore brach mit "[Errno 13] Permission denied: '/app/templates/...'" ab.
Ursache wie beim data/certs-Fix (v1.4.211): der Docker-Daemon legt das Bind-Mount-Ziel
templates/ beim ersten Mount als root an, der Container laeuft als appuser (UID 1000)
→ kein Schreibzugriff. v1.4.211 chownte nur data/ + certs/. Jetzt auch templates/.
Bestehende VMs: sudo chown -R 1000:1000 /opt/exo-gateway/templates (data/certs analog).

## v1.4.219 — 2026-06-29 — fix: PS-Connector $inName im Graph/IMAP-Modus + Login landet im Wizard bis Setup fertig

1. setup_exo_connector.ps1: Die "Mail flow"-Zusammenfassung referenzierte $inName
   (Inbound-Connector-Name) unbedingt — im Graph/IMAP-Modus wird der Inbound-Connector
   aber übersprungen, $inName ist nie gesetzt → StrictMode-Abbruch
   ("variable '$inName' cannot be retrieved") nach erfolgreichem Setup. Ausgabe jetzt
   modusabhängig: Graph/IMAP zeigt den Re-inject-Weg ohne Inbound/Smarthost.
2. Dashboard-Guard: Solange SETUP_COMPLETE=False, leitet GET / auf /setup um. Damit
   landet man nach Login/Session-Ablauf immer im Setup-Wizard statt im Dashboard,
   solange das Setup nicht abgeschlossen ist (deckt lokalen Login + SSO ab).

## v1.4.218 — 2026-06-29 — fix: Bootstrap-App-Abschnitt im Setup-Wizard standardmäßig ausgeklappt

Der Bootstrap-App-/Login-Abschnitt im Entra-Login-Schritt war nur bei bereits
gesetzter Client-ID aufgeklappt — also nicht in der Situation, in der man die
Anleitung zum Anlegen am dringendsten braucht. Jetzt immer `<details open>`.

## v1.4.217 — 2026-06-29 — fix: HTTPS-Redirect-URI ohne internen Port 8080 (AADSTS50011) + Wizard-Klarheit

Hartnäckiges AADSTS50011 trotz korrekt erscheinender App-Registrierung. Ursache:
_build_redirect_uri(sso=True) hängte den INTERNEN Bind-Port (WEBUI_PORT=8080) an die
öffentliche Redirect-URI → der Wizard sendete https://sig.example.com:8080/auth/callback,
während der Nutzer https://sig.example.com/auth/callback (Port 443 extern, Docker
mappt 443:8080) registriert → Mismatch. Fix: öffentliche HTTPS-Redirect-URI ohne Port
(443 implizit); für nicht-Standard-Außenports ADDIN_BASE_URL setzen.
Zusätzlich Setup-Wizard entwirrt: zeigt jetzt die EXAKT zu registrierende Redirect-URI
({{ e.sso_redirect_uri }}) an; Anleitung registriert HTTPS-Redirect (Plattform „Web")
als Primär statt nur Localhost-Loopback; Login-Schritte beschreiben Auto-Close statt
Copy-Paste; veralteter „kein App-Setup nötig"-Kommentar entfernt.

## v1.4.216 — 2026-06-29 — feat: Auto-Close schon beim ersten Login + Localhost-Notausgang

Feinschliff zu v1.4.215: Beim Speichern der Bootstrap-Client-ID
(/api/setup/bootstrap-client) wird die HTTPS-Redirect-URI optimistisch in
BOOTSTRAP_REDIRECT_URIS vorgemerkt → schon der ERSTE Login nutzt das
selbstschließende Popup (statt Localhost-Paste), sofern die URI an der App
registriert ist (typisch bei Migration auf gleichem Hostnamen). Echtes Vorbefüllen
aus Azure AD ist vor dem Login mangels Token nicht möglich; patch_bootstrap_redirect_uri
korrigiert BOOTSTRAP_REDIRECT_URIS nach dem ersten Login ohnehin auf den Ist-Stand
(selbstheilend).
Notausgang: /auth/start?localhost=1 erzwingt den Localhost/Copy-Paste-Redirect;
im Wizard als Link „Per Localhost anmelden" unter dem Login-Button — fängt den Fall
ab, dass die HTTPS-URI doch nicht registriert ist (AADSTS50011).

## v1.4.215 — 2026-06-29 — feat: Setup-Login selbstschließendes HTTPS-Popup + ehrliches Wording

Korrektur zu v1.4.214: Der Fallback-Public-Client (Graph CLI App) kann unsere
Redirect-URI /auth/callback NICHT nutzen — Microsoft-First-Party-Apps erlauben nur
ihre eigenen registrierten Redirects → AADSTS50011. Eine eigene Bootstrap-App ist
also doch erforderlich. Wording im Wizard entsprechend ehrlich gesetzt
(„Login-App nötig" statt „optional").
Zusätzlich Auto-Close-Login analog ARM-/Key-Vault-Flow: /auth/start nutzt die
öffentliche HTTPS-Redirect-URI, sobald diese an der Bootstrap-App registriert ist
(BOOTSTRAP_REDIRECT_URIS) → Popup landet auf /auth/callback, run_post_auth_setup
läuft, _setup_callback_page schickt postMessage('setup-auth-done') an den Opener
und schließt sich (window.close). Wizard-Tab lädt automatisch neu.
Erst-Login (HTTPS-Redirect noch nicht registriert): weiterhin Localhost-Paste —
kein AADSTS50011-Regressionsrisiko für frische Bootstrap-Apps. Paste bleibt als
Fallback erhalten. Verifiziert: py_compile, Jinja 74/74, Self-Close-Render.

## v1.4.214 — 2026-06-29 — fix: Setup-Wizard Entra-Login ohne manuelle Bootstrap-App (Altlast)

Der Entra-Login-Schritt verlangte fälschlich, dass zuerst manuell eine Bootstrap-
App-Registrierung angelegt und deren Client-ID eingetragen wird ("Schritt 3a"),
bevor der "Jetzt anmelden"-Button überhaupt erschien — sonst stand dort nur
"Zuerst Schritt 3a abschließen" (Sackgasse). Das widersprach dem eigentlichen
Design: pkce.py hat einen Fallback-Public-Client (Microsoft Graph CLI App,
14d82eec-204b-4c2f-b7e8-296a70dab67e), mit dem der PKCE-Login OHNE eigene App
funktioniert; run_post_auth_setup() legt Main- und Bootstrap-App danach automatisch
an. Die manuelle Registrierung ist nur Fallback für Tenants mit Redirect-URI-
Restriktionen für den Public Client.
Fix (setup.html): Login-Flow (3b) immer sichtbar als Primärweg, manuelle App-
Registrierung zu optionalem, eingeklapptem Fallback-<details> degradiert, toter
"Zuerst Schritt 3a abschließen"-Hinweis entfernt. Jinja-Balance geprüft (74/74 if).

## v1.4.213 — 2026-06-29 — feat: First-Run Auto-Restart nach Cert + fix: Wizard erkennt changeme

Drei zusammenhängende First-Run-Verbesserungen nach Azure-Deploy-Erfahrung:

1. main.py: Nach erfolgreichem Zertifikatsantrag zeigt die Setup-Seite jetzt
   "Der Dienst startet automatisch neu" mit Countdown und leitet nach 12 s per
   JS auf https://<hostname>/ um. Der Prozess beendet sich nach 2 s selbst
   (os._exit) — Dockers restart: unless-stopped zieht den Container neu hoch,
   beim Neustart ist tls_active=True → Web-UI auf HTTPS. Kein manuelles
   `docker compose restart` mehr nötig.
2. webui/app.py: _password_change_required() erkannte nur "admin" als Default-
   Passwort. azure-vm-setup.ps1 schreibt aber "changeme" in die .env → der Setup-
   Wizard meldete Schritt 1 (Passwort ändern) fälschlich als erledigt. Neuer
   _DEFAULT_PASSWORDS-Set {"admin","changeme",""} schließt Code-Default und
   Deploy-Platzhalter ein. (Schema-Versatz Deploy ↔ Code — vgl. Update-Sicherheit.)
3. README.md/README.de.md: Standard-Login admin/admin (bzw. admin/changeme auf
   Azure-VMs) dokumentiert, mit Hinweis dass der Wizard einen Wechsel erzwingt.

## v1.4.212 — 2026-06-29 — fix: First-Run ACME-HTTP-Server ThreadingHTTPServer (Deadlock)

First-Run TLS-Antrag lief in Timeout/„Some challenges have failed". Ursache:
main.py betreibt den Port-80-Server als single-threaded HTTPServer. Der Button
„Zertifikat beantragen" startet certbot certonly --webroot SYNCHRON in do_POST
(subprocess.run, timeout=120) und blockiert damit den einzigen Server-Thread.
certbot wartet auf die Let's-Encrypt-Validierung, die per GET die Challenge-Datei
unter /.well-known/acme-challenge/ abholen muss — exakt vom blockierten Server.
→ Selbst-Deadlock, HTTP-01 Timeout („Timeout after connect"), obwohl DNS, NSG
Port 80 und der Server an sich einwandfrei erreichbar sind (extern in 50 ms getestet).
Fix: ThreadingHTTPServer statt HTTPServer — der Challenge-GET wird in einem
eigenen Thread bedient, während do_POST in certbot blockiert.
Workaround ohne Rebuild: certbot per `docker exec` laufen lassen (dann ist der
Server idle und liefert die Challenge aus), Cert nach /app/certs kopieren, restart.

## v1.4.211 — 2026-06-29 — fix: azure-vm-setup.ps1 legt data/ + certs/ vor docker compose an

Frischer Azure-Deploy lief in einen Restart-Loop: Der Docker-Daemon legt die
Bind-Mount-Ziele ./data und ./certs beim ersten `up` als root an. Der Container
läuft aber als appuser (UID 1000, Dockerfile: useradd -m appuser) und kann darin
kein /app/data/logs anlegen → PermissionError in log_manager.setup → Exit 1 →
Restart-Loop. Das bestehende `chown -R $AdminUser` (cloud-init) griff nicht, weil
data/certs zum chown-Zeitpunkt noch nicht existieren.
Fix: vor `docker compose up -d` die Verzeichnisse explizit anlegen und auf
UID 1000 chownen (= appuser im Container; auf Azure ist AdminUser ohnehin 1000).
Manueller Workaround auf bereits deployten VMs: `sudo chown -R 1000:1000 data certs`
in /opt/exo-gateway, dann `docker compose up -d`.

## v1.4.210 — 2026-06-28 — docs: englisches README als Haupt-README + Sprachumschalter

README.md ins Englische übersetzt (neue Haupt-README), bisheriger deutscher Inhalt
nach README.de.md verschoben. Sprachumschalter (🇬🇧 English | 🇩🇪 Deutsch) oben in
beiden Dateien, jeweils aktive Sprache fett. Lizenzname/-link unverändert.

## v1.4.208 — 2026-06-28 — feat: azure-vm-setup.ps1 ARM64 Default (Standard_B2ps_v2)

Gateway läuft bereits auf Raspi (ARM64) — ARM64 Azure-VMs sind günstiger und
proven. Default VmSize: Standard_B2ps_v2 (Ampere Altra, 2 vCPU, 4 GB).
Neuer -VmImage Parameter, Default: Debian:debian-12-arm64:12-arm64:latest.
x64-Fallback: -VmSize Standard_B2s -VmImage Debian:debian-12:12:latest

## v1.4.206 — 2026-06-28 — fix: azure-vm-setup.ps1 VmSize-Parameter + Standard_B2s Default

Standard_B1ms ist in GermanyWestCentral derzeit nicht verfügbar (Kapazität).
Neuer Default: Standard_B2s (breiter verfügbar). Neuer -VmSize Parameter
zum Überschreiben. az config set core.display_region_identified=false
deaktiviert den Region-Kosten-Hinweis dauerhaft nach erstem Lauf.

## v1.4.204 — 2026-06-28 — fix: Invoke-Az zeigt az-Fehlermeldung bei ExitCode != 0

2>&1 statt 2>$null: ErrorRecord-Objekte werden bei Fehler in Rot ausgegeben,
damit der eigentliche az-Fehlertext sichtbar ist statt nur ExitCode 1.

## v1.4.202 — 2026-06-28 — fix: azure-vm-setup.ps1 UTF-8 BOM hinzugefügt

BOM (EF BB BF) an Dateianfang gesetzt. PowerShell 5.x liest .ps1-Dateien
ohne BOM als ANSI/Windows-1252 — dabei werden UTF-8-Mehrbyte-Sequenzen
(→, —, ━, Umlaute) falsch dekodiert. Bytes wie \x92 (''), \x93/94 ("")
gelten als String-Delimiter und verursachen kaskadierte Parse-Fehler.
Mit BOM erkennt PS 5.x die korrekte UTF-8-Codierung.

## v1.4.200 — 2026-06-28 — fix: azure-vm-setup.ps1 here-string durch Array-join ersetzt

@'...'@-here-string → @(...) -join "`n" — PS 5.x unter Windows erkennt
single-quoted here-strings mit LF-Zeilenenden nicht korrekt (Parse-Fehler
auf Zeile 170). Array-join funktioniert auf allen PS-Versionen zuverlässig.
$AdminUser/$RepoUrl direkt per doppelt-gequoteten Array-Elementen eingebaut,
kein -replace-Platzhalter mehr nötig.

## v1.4.198 — 2026-06-28 — feat: azure-vm-setup.ps1 Kosten-Hinweis bei teureren Regionen

Wenn Location nicht northeurope/westeurope: Write-Info-Hinweis auf günstigere
Alternativen — statt auf az-Stderr-Meldung zu verlassen (wird jetzt unterdrückt).

## v1.4.196 — 2026-06-28 — fix: azure-vm-setup.ps1 Invoke-Az Wrapper gegen NativeCommandError

Neue Hilfsfunktion Invoke-Az { scriptblock } kapselt alle az-Aufrufe:
- $ErrorActionPreference="Continue" + 2>$null intern — stderr von az (Warnings,
  Infomeldungen wie "region cost") wird vollständig unterdrückt
- $LASTEXITCODE-Prüfung danach — echte Fehler werfen trotzdem eine Exception
Alle az-Aufrufe im Script auf Invoke-Az { az ... } umgestellt.

## v1.4.194 — 2026-06-28 — fix: azure-vm-setup.ps1 AZURE_CORE_ONLY_SHOW_ERRORS

$env:AZURE_CORE_ONLY_SHOW_ERRORS=true am Skriptanfang gesetzt.
Az CLI schreibt dann nur echte Fehler auf stderr, keine Warnings.
Verhindert NativeCommandError in PS 5.x bei jedem az-Aufruf.

## v1.4.192 — 2026-06-28 — feat: azure-vm-setup.ps1 az login automatisch starten

Wenn az account show kein Login erkennt, wird az login automatisch
aufgerufen (öffnet Browser). Danach nochmaliger Check — nur wenn
auch das fehlschlägt, wird abgebrochen.

## v1.4.190 — 2026-06-28 — fix: azure-vm-setup.ps1 az-Login-Check NativeCommandError

try/catch um az account show — PS 5.x wirft NativeCommandError wenn az auf
stderr schreibt (auch mit 2>$null), weil $ErrorActionPreference=Stop greift.

## v1.4.188 — 2026-06-28 — fix: azure-vm-setup.ps1 PATH-Refresh vor az-Check

$env:Path aus der Registry neu laden bevor Get-Command az aufgerufen wird.
Verhindert "Azure CLI nicht gefunden"-Fehler direkt nach der Installation,
wenn die laufende PS-Session den aktualisierten PATH noch nicht kennt.

## v1.4.186 — 2026-06-28 — fix: azure-vm-setup.ps1 Here-String PS5-kompatibel

azure-vm-setup.ps1: @"..."@ → @'...'@ (single-quoted here-string).
Verhindert Parse-Fehler auf Windows PowerShell 5.x, wo && innerhalb eines
doppelt-gequoteten Here-Strings als ungültiges Token gilt.
$AdminUser/$RepoUrl werden per -replace '%%PLACEHOLDER%%' eingesetzt.
Nebenfix: << 'ENVEOF' → << ENVEOF, damit $(openssl rand -hex 32) wirklich
ausgeführt wird und WEBUI_SECRET_KEY einen echten Wert erhält.

## v1.4.184 — 2026-06-28 — fix: azure-vm-setup.ps1 auf Debian 12 Bookworm umgestellt

azure-vm-setup.ps1:
- Image: Ubuntu2404 → Debian:debian-12:12:latest
- Docker-GPG + apt-Repo: linux/ubuntu → linux/debian
- Beschreibung: Ubuntu-VM → Debian 12 Bookworm-VM

## v1.4.182 — 2026-06-28 — feat: Backup & Wiederherstellung

Neues Modul app/backup_manager.py:
- create_backup(): ZIP mit data/ (settings, auth.pfx, smime/, acme/, mail_audit.db,
  stats*.json, selfservice_tokens.json) + templates/ (*.html, *.txt)
  Nicht enthalten: logs/, le-config/, le-logs/, le-work/, acme-webroot/
- validate_backup(): prüft data/settings.json als Mindestanforderung
- restore_backup(): entpackt selektiv, Pfad-Traversal-Schutz, settings_store.init() danach

webui/app.py:
- GET  /backup           — neue Seite (Admin)
- GET  /api/backup/download — ZIP-Download
- POST /api/backup/restore  — ZIP-Upload, Wiederherstellung

backup.html: Backup/Restore-UI mit Was-ist-enthalten-Übersicht,
Bestätigungs-Dialog vor Restore, Migrationsanleitung (RPi → Azure).
Sub-Tab "Backup" in settings, setup, debug, addin eingefügt.

## v1.4.180 — 2026-06-28 — fix: Harvest — Cert nur speichern wenn Fingerprint neu

smime_store.store_recipient_cert: vergleicht SHA-256-Fingerprint des neuen Certs
mit dem bereits gespeicherten. Nur bei Unterschied (neues oder erneuertes Cert)
wird überschrieben und certs_harvested inkrementiert.
Gleiches Cert → log.debug + early return, kein Zählerzuwachs.
Korrupte gespeicherte Cert → wird still überschrieben.

## v1.4.178 — 2026-06-28 — feat: Dashboard "3 Tage"-Spalte klickbar → Audit-Modal mit Datumsbereich

mail_audit.py: query_events + count_events akzeptieren date_from/date_to (YYYY-MM-DD).
API /api/audit/events: date_from/date_to als Query-Parameter weitergereicht.
Dashboard: stat_cell_3d-Macro rendert klickbaren Link; JS audit-link-3d-Listener öffnet
Audit-Modal mit "Letzte 3 Tage"-Filter (date_from/date_to statt einzelnem Datum).
date_3d_from im Dashboard-Context (today − 2 Tage).

## v1.4.176 — 2026-06-28 — fix: Dashboard-Tabelle — Zeilenumbruch, Padding, Jahr auf Mobile ausblenden

white-space:nowrap auf alle <th>-Elemente → kein Zeilenumbruch bei "3 Tage".
col-y-Klasse für Jahr-Spalte: ausgeblendet bei ≤480px (alle iPhones im Hochformat).
Padding aller Spalten reduziert (10px statt 14-16px, Sekundärspalten 8px) → weniger Lücken.
min-width von 380px auf 300px reduziert.

## v1.4.174 — 2026-06-28 — feat: Dashboard — Spalte "Letzte 3 Tage"

stats.py: get_last_n_days(n) summiert stats_daily.json über n Kalendertage inkl. heute.
dashboard.html: neue Spalte "3 Tage" in beiden Tabellen (Mails + Azure API-Aufrufe),
direkt nach "Heute". Spalte hat keine col-xxx-Klasse → immer sichtbar, höhere Priorität
als Monate/Vorjahr die bei kleinen Bildschirmen ausgeblendet werden.
Fallback- und Fehler-Zeilen ebenfalls aktualisiert (Farbe beibehalten).

## v1.4.172 — 2026-06-28 — feat: Bundle-Download + Relay-Vorschau im Debug-Tab

GET /api/support/download: gibt Bundle als ZIP-Download zurück (kein Blob-Upload nötig).
Debug-Tab: "Bundle herunterladen" (funktional, fetch+Blob-URL) neben ausgegrautem
"An Support senden"-Button (Relay-Vorschau mit BALD-Badge, kommt mit Relay-Service).
Direkter Blob-Upload (SUPPORT_BLOB_URL_TEMPLATE) bleibt als ausgeklappte Sektion erhalten.

## v1.4.170 — 2026-06-28 — feat: Support-Bundle-Upload zu Azure Blob Storage

Neues Modul `app/support_upload.py`: Ein-Klick-Upload eines Diagnose-ZIP-Pakets
(Logs, Settings, Audit-Events, ACME-Status) in ein Azure Blob Storage via SAS-URL.
- Sensible Settings-Keys (CLIENT_SECRET, WEBUI_PASSWORD, …) werden vor dem Upload mit "***" maskiert
- Bundle enthält: system_info.json, settings_sanitized.json, mailbox_health.json,
  acme/*.json (ohne Private Keys), audit_events.jsonl (letzte 7 Tage),
  logs/runtime.txt (In-Memory-Buffer), logs/app.log* (letzte 3 Rotationen, max. 4 MB/Datei)
- Blob-Name: `support-{host}-{datum}-{rand}.zip` (Ticket-ID für den Support)
- config.py: SUPPORT_BLOB_URL_TEMPLATE (Env-Var) — Platzhalter `{blob_name}` für Dateinamen
- webui/app.py: POST /api/support/upload (erfordert Admin-Login)
- debug.html: Sektion "Diagnose-Bundle an Support senden" mit Spinner + Ticket-ID-Anzeige;
  zeigt Hinweis wenn SUPPORT_BLOB_URL_TEMPLATE nicht konfiguriert

## v1.4.168 — 2026-06-28 — feat: MIME Observatory Schritt D — automatische Analyse-Ergebnisse

debug.html: Neuer Abschnitt "Schritt D — Analyse-Ergebnisse" im Exchange Header Observatory.
Knopf "Analyse anzeigen" läuft über alle vorhandenen Captures und prüft:
- Content-Transfer-Encoding (7bit vs. quoted-printable)
- ACME Response Block (vorhanden/fehlt)
- Zeilenenden im Body (CRLF vs. bare LF)
- Thread-Topic / Thread-Index (Exchange-Overhead)
- ARC-Seal / ARC-Signature / DKIM-Signature (Anzahl + Größe)
- X-MS-* Header (Anzahl)
- Gesamtgröße vs. geschätzte Rebuild-Größe (_rebuild_acme_reply)
Bei ≥2 Captures: automatischer Vergleich "vorher → nachher" (z. B. vor/nach RemoteDomain).
Jeder Capture bekommt Ampel-Urteil: CASTLE-kompatibel / Hinweise / Probleme.

## v1.4.166 — 2026-06-28 — fix: MIME Observatory — CRLF, Date/Message-ID, Label-Weitergabe

Testmail-Konstruktion in api_send_graph_acme (webui/app.py):
- email.policy.SMTP für CRLF-Zeilenenden (bare LF → Exchange-Relay-Abbruch während DATA)
- Date: und Message-ID: Header ergänzt (fehlten, Exchange muss sie intern hinzufügen)
- X-ACME-Observatory: {label} Header — überträgt UI-Label ins MIME für handler.py

handler.py: Observatory-Capture liest X-ACME-Observatory-Header als Label statt
Fest-String "from=... to=..." — Observatory-Label aus der UI erscheint jetzt im Capture.

## v1.4.164 — 2026-06-28 — feat: erweitertes Debug-Logging (Decrypt/Sign-Pfad, Image-Mode, Signing-Entscheidung)

smime_decrypt.py: Pfad-Tracing welche Decrypt-Methode versucht wird (KV vs. local key)
smime_signer.py: Pfad-Tracing welche Sign-Methode verwendet wird (Key Vault vs. local openssl)
handler.py: log.debug() für Image-Mode-Entscheidung (SIG_IMAGE_MODE → use_cid_images)
handler.py: log.debug() für S/MIME-Signing-Entscheidung (smime_ok, wants_encryption, signed)

## v1.4.162 — 2026-06-28 — feat: permanentes Debug-Logging für Subject-Verarbeitung

handler.py: log.debug() für alle Subject-Transformationen (bei LOG_LEVEL=DEBUG sichtbar):
- Eingehend (_apply_subject_tag): original → neuer Betreff mit Tag
- Ausgehend verschlüsselt: original → Delivery-Betreff (trigger entfernt)
- Ausgehend verschlüsselt: Sent-Item-Betreff (mit [verschlüsselt]-Tag)

## v1.4.160 — 2026-06-28 — feat: drei neue Settings + [verschlüsselt]-Tag im Sent Item

Neue Settings (alle standardmäßig aktiv):
- SKIP_SIG_IN_THREAD: Signatur-Stacking in Antwort-Ketten verhindern (steuert
  _has_sig_in_thread() in inject())
- STRIP_SUBJECT_TAGS: Betreff-Tag-Stacking verhindern (steuert _strip_subject_tags())
- SIG_IMAGE_MODE: auto/cid/inline — Wahl zwischen CID-Anhang und data:URI-Einbettung
  für Signaturbilder (auto = CID bei normalen, inline bei verschlüsselten Mails)

[verschlüsselt]-Tag im Betreff des gepatchten Sent Items (handler.py):
Gesendete verschlüsselte Mails erhalten denselben [verschlüsselt]-Tag im Betreff
wie empfangene entschlüsselte Mails in der Inbox — symmetrische Kennzeichnung.

## v1.4.156 — 2026-06-28 — fix: ENC_TRIGGER-Rest-# bleibt beim Empfänger im Betreff

ENC_TRIGGER = "#enc" (ohne abschließendes #), User tippt "#enc#".
Regex \s*\#enc\s* streift nur "#enc" — das nachfolgende "#" blieb im Betreff stehen.
Fix: r"\s*" + re.escape(enc_trigger) + r"#?\s*" — optionales # am Ende konsumieren.

## v1.4.154 — 2026-06-28 — fix: Sent Items verschlüsselt — PATCH ältestes Item statt Create-New

POST zu sentitems erstellt immer einen Draft; isDraft=false PATCH wird ignoriert.
Richtiger Ansatz: das älteste Sent Item (Outlook-original, kein Draft, MAPI-nativ)
per PATCH mit neuem body + subject aktualisieren, dann alle neueren Kopien (verschlüsselte
sendMail-Kopien) löschen. PATCH auf MAPI-nativem Item funktioniert wo PATCH auf
raw-MIME-sendMail-Item (pkcs7-Ciphertext) scheiterte.

## v1.4.152 — 2026-06-28 — fix: Sent Items bei verschlüsselten Mails — Delete-All + Create-New

Vorheriger Ansatz (PATCH des sendMail-Items) funktioniert nicht: Exchange speichert
sendMail-Nachrichten als raw MIME (pkcs7-mime), und Outlook Classic rendert
Graph-PATCH auf Body dabei nicht — sieht weiter verschlüsselt aus (PATCH 200 OK, aber
keine sichtbare Änderung).

Neuer Ansatz für replace_all=True (wants_encryption):
- Alle Sent Items mit dieser Message-ID löschen (Original UND sendMail-Kopie)
- Danach frisches Sent Item per Graph JSON POST erstellen (MAPI-nativ)
- isDraft=false PATCH damit Outlook es korrekt als gesendet zeigt
- Für ein einzelnes Item (sendMail-Kopie noch nicht da): False zurückgeben, Caller
  retryt bis beide Items da sind

## v1.4.150 — 2026-06-28 — fix: Sent Items bei verschlüsselten Mails — Patch nach Delete

graph_client.cleanup_sent_items(): in der Mehrfach-Item-Logik (Original + sendMail-Kopie)
wurde bisher nur das Original gelöscht und die sendMail-Kopie unberührt gelassen.
Für verschlüsselte Mails war die sendMail-Kopie aber ebenfalls verschlüsselt → Sent Items
waren unlesbar. Jetzt: Original(e) löschen UND danach die verbliebene neueste Kopie
mit dem unverschlüsselten HTML patchen (identisch zur Einzel-Item-Logik).
handler.py: `if result == "deleted": return` → `if result: return` (True statt "deleted").

## v1.4.149 — 2026-06-28 — fix: Signatur-Stacking (Fingerabdruck-Fallback) + Sent Items bei Encrypt

Signatur-Stacking:
- mail_processor.py _has_sig_in_thread(): 3-stufige Erkennung
  1. HTML-Kommentar <!-- exo-sig-start --> (kann von iOS Mail beim Zitieren entfernt werden)
  2. Div-Sentinel id="exo-sig-s" (kann von einigen Clients entfernt werden)
  3. Fingerabdruck-Match auf den zitierten Teil des HTML — survives all sanitisation,
     basiert auf sichtbarem Text (Name, Telefon, Adresse …); kein Marker nötig
- sig_html wird jetzt von inject() an _has_sig_in_thread() übergeben

Sent Items bei verschlüsselten Mails:
- handler.py: für wants_encryption=True wird Sent Item IMMER mit unverschlüsseltem
  HTML (aus modified, vor der Verschlüsselung) gepatcht — unabhängig von SENT_ITEMS_UPDATE
- Vorher: gesendete verschlüsselte Mails lagen unlesbar als Kryptogramm in Sent Items

## v1.4.147 — 2026-06-28 — fix: Signatur- und Betreff-Stacking bei Ping-Pong-Threads

Signatur-Stacking:
- mail_processor.py: neue Funktion _has_sig_in_thread() — prüft ob Gateway-Marker
  IRGENDWO in der Mail vorkommt (auch im zitierten Inhalt von Vorgänger-Mails)
- inject(): immer aktiv, kein SKIP_DUPLICATE_SIG-Setting nötig — bei Antworten auf
  eine Mail die bereits eine Gateway-Signatur enthält wird KEINE neue injiziert
- Vorher: Marker im Quote-Block wurde ignoriert (nur Compose-Area wurde geprüft)

Betreff-Stacking:
- handler.py: neue Funktion _strip_subject_tags() — entfernt [verschlüsselt…] und
  [signiert von …] Blöcke aus einem Betreff-String
- _apply_subject_tag(): ruft _strip_subject_tags() vor dem Anhängen auf, so dass
  jede Hop nur einen einzigen aktuellen Tag trägt
- Outbound-Encrypt: _strip_subject_tags() entfernt eingehende Tags aus dem Betreff
  bevor die Mail verschlüsselt wird (verhindert Weitergabe fremder Tags)

## v1.4.145 — 2026-06-28 — fix: Signatur-Logo in verschlüsselten Mails — CMS + data: URI

- handler.py: use_cid_images=False wenn wants_encryption aktiv (reaktiviert)
- iOS Mail löst CID-Referenzen innerhalb von S/MIME-verschlüsseltem Inhalt nicht auf
  (bestätigt durch Test mit CMS-Encryption v1.4.143 — Text sichtbar, Bild defekt)
- Kombination: CMS-Encrypt (vollständige MIME-Struktur) + data: URI (iOS Mail-kompatibel)
- Signed mails: CID-Bilder (Standard, Outlook Classic kompatibel) — unverändert

## v1.4.143 — 2026-06-27 — feat: S/MIME-Verschlüsselung via Python CMS (cryptography + asn1crypto)

- smime_encrypt.py: vollständige Neuentwicklung; primärer Pfad ist _encrypt_cms()
  mit cryptography + asn1crypto — baut CMS EnvelopedData direkt auf
- Der gesamte MIME-Byte-Stream (inkl. multipart/related mit CID-Bildern) wird als
  Oktett-Blob AES-256-CBC-verschlüsselt; nichts wird weggeworfen
- openssl smime -encrypt bleibt als Fallback (z.B. für nicht-RSA-Zertifikate);
  loggt Warnung wenn genutzt
- handler.py: use_cid_images wieder auf True (Standard) — CID-Bilder überleben
  das korrekte CMS-Encrypt, data: URI-Kompromiss nicht mehr nötig
- mail_processor.py: use_cid_images-Parameter bleibt erhalten (für Tests / Fallback)
- Ursache des Originalproblems: openssl smime -encrypt nimmt nur den ersten MIME-Part
  in den CMS-Envelope, alle weiteren (Bild-Parts) werden stillschweigend verworfen

## v1.4.141 — 2026-06-27 — fix: Signatur-Logo bei verschlüsselten Mails defekt (CID → data: URI)

- mail_processor.inject(): neuer Parameter use_cid_images (default True)
  Bei False werden data:-URI-Bilder NICHT in CID-Referenzen umgewandelt —
  das Bild bleibt direkt im HTML-Body eingebettet
- handler.py: use_cid_images=False wenn wants_encryption aktiv
- Ursache: openssl smime -encrypt nimmt nur den ERSTEN MIME-Part in den CMS-Envelope
  auf; bei multipart/related werden alle Teile nach dem ersten (also das Bild) schlicht
  weggeworfen. Beim Entschlüsseln ist das <img src="cid:..."> dann ein defekter Platzhalter.
  Mit data: URI ist der HTML-Body selbsttragend — kein externer CID-Lookup nötig.

## v1.4.139 — 2026-06-27 — feat: Auto-Verschlüsselung bei Antworten auf verschlüsselte Mails

- handler.py: wenn der ausgehende Betreff das konfigurierte Verschlüsselungs-Tag
  enthält (z.B. "[verschlüsselt]"), wird wants_encryption automatisch gesetzt —
  ohne dass der Nutzer #enc manuell hinzufügen muss
- Erkennt Re:/AW: auf verschlüsselte Mails und Weiterleitungen gleichermaßen
- Respektiert SMIME_TAG_ENCRYPTED (konfigurierbarer Tag-Text) und
  SMIME_TAG_ENCRYPTED_ENABLED (deaktivierbar)

## v1.4.137 — 2026-06-27 — fix: KV-Decrypt Response-Feld "value" statt "result"

- smime_decrypt.py: KV /decrypt gibt {"value": "..."} zurück, nicht {"result": "..."}
- Führte zu KeyError → Fallback auf lokales Backup trotz erfolgreichem KV-Aufruf (HTTP 200)

## v1.4.135 — 2026-06-27 — fix: KV-Decrypt 403 (fehlende key_ops) + lokales Backup-Passwort

- keyvault.py import_rsa_key(): key_ops jetzt ["sign","verify","decrypt","unwrapKey"]
  (vorher nur sign/verify → KV lehnte /decrypt mit 403 KeyOperationForbidden ab)
- keyvault.py: neue Funktion patch_key_ops() — patcht bestehende KV-Schlüssel ohne decrypt-Op
- smime_decrypt.py _decrypt_keyvault(): bei 403 KeyOperationForbidden automatisch
  patch_key_ops() aufrufen und einmal wiederholen (self-healing für bereits importierte Schlüssel)
- smime_decrypt.py _decrypt_local(): SMIME_KEY_PASSWORD auch aus settings_store lesen
  (nicht nur config.*); -passin immer explizit setzen um interaktive Passwort-Abfrage zu vermeiden

## v1.4.133 — 2026-06-27 — fix: S/MIME-Decrypt-Priorität — KV primär, lokales Backup nur als Fallback

- smime_decrypt.decrypt(): wenn KV konfiguriert, immer KV zuerst versuchen
- Lokale key.pem.bak nur wenn KV nicht erreichbar (Netzwerk-/Token-Fehler)
- Ohne KV: weiterhin lokaler Schlüssel direkt

## v1.4.131 — 2026-06-27 — feat: S/MIME-Entschlüsselung via Azure Key Vault (RSA1_5 + AES/3DES)

- smime_decrypt.py komplett überarbeitet: decrypt() ist jetzt async
  1. Lokaler Schlüssel (key.pem / key.pem.bak) → openssl smime -decrypt (unverändert)
  2. Kein lokaler Schlüssel + KV konfiguriert → _decrypt_keyvault():
     - CMS EnvelopedData mit asn1crypto parsen
     - KeyTransRecipientInfo per Seriennummer matchen
     - KV POST /keys/{name}/decrypt (RSA1_5) → Session-Key
     - Symmetrisch entschlüsseln (AES-CBC oder 3DES-CBC via cryptography)
- handler.py: await smime_decrypt.decrypt(); Capability-Check schließt KV ein
- Damit funktioniert KV_KEY_MODE=strict vollständig: Signing UND Decryption via KV,
  kein privater Schlüssel verlässt den Vault

## v1.4.129 — 2026-06-27 — fix: S/MIME-Entschlüsselung schlägt fehl wenn Schlüssel in Key Vault (KV_KEY_MODE=fallback)

- smime_decrypt.py + handler.py: get_signing_paths() mit allow_backup=True aufrufen,
  damit key.pem.bak (Backup nach KV-Migration im fallback-Modus) für Entschlüsselung genutzt wird
- Vorher: "Encrypted inbound — no private key for ['alexander@example.com'], forwarding as-is"
  obwohl key.pem.bak vorhanden und Schlüssel in Key Vault gespeichert

## v1.4.127 — 2026-06-27 — fix: doppeltes "Sent item patched" nach Graph sendMail

- cleanup_sent_items: DELETE-Pfad gibt jetzt "deleted" statt True zurück
- _cleanup_sent_item in handler.py: Loop bricht bei "deleted" ab (sendMail-Copy hat bereits
  die korrekte signierte MIME-Body — kein PATCH nötig)
- Vorher: alle 3 Retry-Pässe liefen immer durch; nach erfolgreichem DELETE in Pass 1
  patchten Pässe 2+3 das verbleibende Sent Item redundant zweimal

## v1.4.125 — 2026-06-27 — fix: _get_msal_app / _get_effective_credentials fehlend → Mail-Verarbeitung kaputt

- graph_client.py: Pool-Architektur hatte _get_msal_app() und _get_effective_credentials() entfernt,
  aber keyvault.py (Zeilen 68, 278) und smtp_submit.py (Zeilen 67, 124) riefen sie noch auf →
  "module 'graph_client' has no attribute '_get_msal_app'" bei jedem eingehenden Mail
- Beide Funktionen als Compatibility-Shims re-added: _get_msal_app() gibt den ersten
  verfügbaren Pool-Eintrag zurück; _get_effective_credentials() gibt (tenant, client_id, client_secret)
- Connector-Validierung und Mail-Verarbeitung sollten damit wieder funktionieren

## v1.4.113 — 2026-06-27 — feat: Mails-Tabelle — alle Perioden-Zahlen klickbar (Monat, Vorjahr, Jahr)

- mail_audit.py: _add_date_condition() unterstützt jetzt YYYY-MM-DD, YYYY-MM und YYYY
- app.py: today_month, today_year, prev_month_1/2, prev_year_str als Template-Kontext
- dashboard.html: stat_row-Macro nutzt stat_cell für alle Spalten → Monat/Jahres-Zahlen klickbar
- openAuditModal: Perioden-Label "Jun 2026" statt rohem "2026-06" im Titel; _fmtPeriod() Hilfsfunktion

## v1.4.112 — 2026-06-27 — feat: Dashboard Reporting — DB-Persistenz, Filter-Tabs, klickbare Kacheln

- mail_audit.py: neue Tabelle graph_api_calls (app_id, date, hour, count); flush_graph_calls(),
  get_graph_calls_hours(), get_graph_calls_range(), get_mail_hourly()
- graph_client.py: Hintergrund-Thread flusht Stundenzähler alle 60s in SQLite; _restore_from_db()
  stellt heutige Zähler nach Container-Neustart wieder her
- Neue API-Endpoints: /api/setup/app-pool/history (Tagesreihe), /api/setup/app-pool/day (24h-Drill),
  /api/system/mail-hourly (stündl. Mail-Stats), /api/system/log-tail (Log-Buffer)
- dashboard.html: Pool-Modal bekommt Tabs Heute / 7 Tage / 30 Tage; Tagesbalken klickbar →
  24h-Drill-Down mit ← Zurück; Hinweis-Text entfernt ("Heute-Zähler werden täglich zurückgesetzt…")
- System-Kacheln klickbar: Ø Verarbeitungszeit → Stunden-Modal mit Balkendiagramm + Tabelle;
  Peak heute → Audit-Filter auf Peak-Stunde; Audit-DB → alle Einträge; Mail-Logs → Log-Tail-Modal

## v1.4.110 — 2026-06-27 — feat: App-Pool Dashboard — stündliche Aufruf-Statistik + Detail-Modal

- graph_client.py: _record_call() zählt Graph-API-Aufrufe pro App und Stunde (Reset um Mitternacht)
- get_pool_status() liefert calls_this_hour, calls_today, peak_hour, peak_count, hours_today[24]
- _record_call() wird in _acquire_token() unter _pool_lock aufgerufen (thread-safe)
- dashboard.html: Pool-Zeile zeigt jetzt "X / h · Peak: Y @ Zh · heute N ges."
- Klick auf App-Zeile öffnet Modal mit 24h-Balkendiagramm (aktuelle Stunde blau hervorgehoben)
- Modal: Kacheln calls_this_hour + calls_today + Peak-Text + Status + Hinweis "seit Container-Start"

## v1.4.108 — 2026-06-27 — feat: Throttle-aware App-Pool + Dashboard Pool-Status Tile

- graph_client.py: _throttled_until dict + _last_used_client_id
- _acquire_token(): bevorzugt nicht-gedrosselte Pool-Einträge; alle gedrosselt → früheste Freigabe
- mark_throttled(client_id, retry_after_s): von graph_reinject.py bei 429 aufgerufen
- get_pool_status(): gibt jetzt throttled + throttled_until_s zurück
- graph_reinject.py: _post_with_429_retry ruft mark_throttled(_last_used_client_id) auf
- dashboard.html: Graph App-Pool Abschnitt mit grün/rot Ampel pro App, Restzeit bei Throttle

## v1.4.106 — 2026-06-27 — feat: Absender-Mailboxen via mailFolders/inbox-Batch verifiziert + Cache + Refresh

- graph_client.py: _verify_mailboxes_batch() — POST /$batch mit /mailFolders/inbox?$select=id
  (Mail.ReadWrite.All vorhanden; mailboxSettings erfordert MailboxSettings.Read — nicht vergeben)
  Status 200 = echtes EXO-Postfach, sonst verworfen
- graph_client.py: 1-Stunden-Cache (_sender_mb_cache) + invalidate_sender_mailboxes_cache()
- webui/app.py: POST /api/settings/sender-mailboxes/refresh — invalidiert Cache, gibt neue Liste zurück
- settings.html: Refresh-Button ↻ neben Dropdown, aktualisiert Select ohne Seitenreload

## v1.4.101 — 2026-06-27 — fix: Absender-Dropdown — Label, Filter nur User-Mailboxen, Duplikat entfernt

- settings.html: Label "Absende-Postfach" → "Absender", Hint entfernt
- webui/app.py: Filter type=="user" statt user+shared
- Doppelten `<select>` aus vorheriger Iteration entfernt

## v1.4.100 — 2026-06-27 — feat: Absende-Postfach Dropdown aus Graph API (server-seitig)

- webui/app.py: settings_page lädt list_mailboxes() (user+shared), übergibt als sender_mailboxes
- settings.html: <select id="notif-mailbox"> server-seitig mit Jinja2 befüllt; kein JS nötig
- Vorherige komplexe JS-Variante (_renderNotifPicker rebuild) rückgängig gemacht

## v1.4.99 — 2026-06-27 — feat: Absende-Postfach Dropdown in Benachrichtigungs-Einstellungen

- settings.html: NOTIFICATION_MAILBOX hidden input → sichtbares `<select>` "Absende-Postfach"
- Dropdown wird dynamisch aus NOTIFICATION_RECIPIENTS befüllt (_renderNotifPicker)
- Option "— Automatisch (erster Empfänger) —" als Leer-Default (value="")
- Auswahl bleibt erhalten beim Hinzufügen/Entfernen von Empfängern

## v1.4.98 — 2026-06-27 — fix: Notification-Absender von TO getrennt — DG als Empfänger funktioniert jetzt

- notification.py: _get_sender() bestimmt Absender unabhängig vom Empfänger
  (Priorität: NOTIFICATION_MAILBOX → SMTP_SUBMIT_USER → erster NOTIFICATION_RECIPIENTS-Eintrag)
- _graph_send() sendet FROM sender TO to — DGs und M365-Gruppen als Empfänger funktionieren
  (vorher: FROM=TO, schlägt bei Gruppenpostfächern mit 404/ErrorInvalidUser fehl)
- Fallback-Retry-Logik entfernt (nicht mehr nötig)

## v1.4.97 — 2026-06-27 — feat: Dup-Sig-Erkennung, GATEWAY_NAME, Add-in-Vorlagen-Auswahl, 429-Retry

- mail_processor.py: SKIP_DUPLICATE_SIG — Gateway-Signatur im Compose-Bereich erkennen
  (Sentinel-Marker + Positions-Check vor Quote-Block), Injection überspringen falls vorhanden
- mail_processor.py: STRIP_CLIENT_SIGS — Outlook-Signaturen vor Injection entfernen;
  Fingerprinting via Token-Set aus Signatur-HTML; Schwellenwert SIG_STRIP_MIN_MATCH_PCT
  (_strip_client_sig_divs, _sig_fingerprint, _matches_sig_fp, _strip_wordsection_sig überarbeitet)
- settings_store.py: SKIP_DUPLICATE_SIG (default: True), STRIP_CLIENT_SIGS (default: True),
  SIG_STRIP_MIN_MATCH_PCT (default: 50), GATEWAY_NAME (default: "EXO Signature Gateway")
- settings.html: Neue Sektion "Signatur-Injection" — Checkboxen + Schwellenwert-Slider
- debug.html: Gateway-Name-Feld mit Speichern-Button
- health_check.py / notification.py: GATEWAY_NAME überall statt Hardcode
- base.html: Browsertitel + Nav-Brand aus GATEWAY_NAME
- mailboxes.html: Neue Spalte "Add-in Vorlagen" (Details/Summary, Multi-Select per Postfach)
- webui/templates/addin.html + addin_compose.html: Outlook Add-in Seiten (neu)
- templates/default-without-greeting.html/txt: Neue Signaturvorlage ohne Anrede
- graph_reinject.py: _post_with_429_retry — bei HTTP 429 einmal nach Retry-After warten
- signature_engine.py: Jinja2 autoescape für .html-Templates aktiviert (XSS-Schutz)
- smime_harvest.py: tempfile-Cleanup in finally-Block (Leak bei Ausnahme behoben)
- acme_state.py: Race-Condition-Fix beim Challenge-Claiming (Claim-basierte Sperre)
- pkce.py: next_url-Parameter für Post-Auth-Redirect

## v1.4.96 — 2026-06-27 — feat: Graph API App-Pool (Round-Robin über mehrere App-Registrierungen)

- graph_client.py: Pool-Round-Robin — APP_POOL-Setting, mehrere MSAL-Apps, get_pool_status()
- settings_store.py: APP_POOL-Default (leer = primäre CLIENT_ID/SECRET)
- setup_wizard.py: create_pool_app(token, index) — Pool-App ohne Exchange.ManageAsApp
- webui/app.py: GET /api/setup/app-pool/status, POST /api/setup/app-pool/add,
  POST /api/setup/app-pool/add-from-url (PKCE-Code-Exchange + Pool-App anlegen)
- setup.html: Schritt App-Pool nach App-Registrierung — Empfehlung nach Postfachanzahl +
  Mailaufkommen, Login-Flow mit URL-Paste, automatische Pool-Status-Anzeige

---

## v1.4.92 — 2026-06-27 — docs: README First-Run-Flow + Azure VM Skript

- README: Schnellstart-Abschnitt überarbeitet — First-Run über Port 80, dann HTTPS-Wizard
- README: Netzwerk-Tabelle: 8080 → 443 (Docker-Mapping), Port-80-Rolle präzisiert
- README: Azure-Abschnitt: PowerShell-Skript-Dokumentation + B2s-Empfehlung
- `azure-vm-setup.ps1` neu: VM anlegen (B2s, Ubuntu 24.04, statische IP), NSG-Regeln
  (22/80/443/25), Docker-Installation, Gateway-Clone + Start via cloud-init; abschließende
  Schritt-für-Schritt-Ausgabe mit IP und DNS-Hinweis

---

## v1.4.91 — 2026-06-27 — feat: Port 443 statt 8080 + Port-80-Setup-Wizard + SMTP_HOSTNAME entfernt

- docker-compose.yml: 8080:8080 → 443:8080 (App intern auf 8080, extern 443)
- main.py Port-80-Handler: Minimal-Setup-Seite wenn kein cert.pem (Hostname + LE-Email →
  certbot direkt), Redirect-Ziel auf 443 korrigiert (war :8080)
- _build_tls_context(): smtp-cert.pem-Sonderlogik entfernt
- config.py: SMTP_TLS_CERT_SMTP / SMTP_TLS_KEY_SMTP entfernt
- settings_store.py: SMTP_HOSTNAME aus DEFAULTS entfernt
- webui/app.py: /api/letsencrypt/smtp entfernt; smtp_hostname aus /api/setup/hostname entfernt;
  smtp_cert_exists aus Setup-Kontext entfernt
- setup.html: SMTP-Hostname-Sektion + JS-Funktionen (toggleSmtpHost, renewSmtpCert) entfernt

---

## v1.4.89 — 2026-06-27 — docs: Netzwerk-Anforderungen in README (Inbound/Outbound je Modus)

- README: neue Sektion "Netzwerk-Anforderungen" mit vollständigen Inbound- und
  Outbound-Port-Tabellen inkl. Zweck, Ziel und Modus-Abhängigkeit.
  Ersetzt die unvollständige Azure-Tabelle.
- Azure-Sektion gestrafft: Betrieb auf Azure erklärt sich jetzt aus der Port-Tabelle.

---

## v1.4.88 — 2026-06-27 — feat: Mail-Logs-Kachel + README/UPDATE.md aktualisiert

- System-Kachel Dashboard: neue Kachel "Mail-Logs" (Gesamtgröße data/logs/ in KB/MB).
- `/api/system/info`: `logs_size_kb`-Feld ergänzt.
- `README.md`: Web-UI-Tabelle um Postfächer + Add-in ergänzt; Dashboard-Beschreibung
  aktualisiert; Architektur-Listing um 7 fehlende Module ergänzt; Let's Encrypt-Abschnitt
  korrigiert (Port 80 bereits offen; separater SMTP-Hostname erwähnt).
- `UPDATE.md`: veralteten `git checkout v1.4.84`-Tag-Verweis durch generischen
  Hash-basierten Rollback ersetzt; Rückweg zu main dokumentiert.

---

## v1.4.87 — 2026-06-26 — feat: System-Kachel im Dashboard (Disk, RAM, Uptime, In-Flight, Ø ms)

- Neuer API-Endpunkt `GET /api/system/info`: Disk-Nutzung `/app/data`, SQLite-DB-Größe,
  Prozess-RAM (RSS), Prozess-Uptime, aktuell in Verarbeitung befindliche Mails (In-Flight),
  Ø Verarbeitungszeit letzte 24h, geschäftigste Stunde heute.
- `handler.py`: Modul-globaler `_in_flight`-Counter (atomares Inkrement/Dekrement in asyncio-Loop,
  kein Lock nötig); try/finally um gesamten `handle_DATA`-Body.
- `mail_audit.py`: `avg_processing_ms(since_iso)` und `peak_hour(date)` Hilfsfunktionen.
- Dashboard: neue "System"-Sektion mit 8 Kacheln, auto-refresh alle 10 Sekunden.
  Disk-Nutzung > 75% → orange, > 90% → rot. In-Flight > 0 → orange.

---

## v1.4.86 — 2026-06-26 — chore: UPDATE.md + Dockerfile/Compose bereinigt

- `UPDATE.md` neu: Standard-Updateanleitung mit Backup-Schritt und Rollback-Anweisung.
- `Dockerfile`: `COPY VERSION /app/VERSION` ergänzt — Version ist nun im Image eingebettet,
  kein Bind-Mount mehr nötig.
- `docker-compose.yml`: 3 redundante Bind-Mounts entfernt (`app/webui/static`, `app/webui/templates`,
  `VERSION`). Image ist jetzt self-contained; kein Repo-Checkout mehr zur Laufzeit nötig.

---

## v1.4.83 — 2026-06-26 — feat: Separater SMTP-Hostname mit eigenem Let's Encrypt Zertifikat

- Setup-Wizard Schritt 2: Checkbox "Gleicher Hostname für SMTP"; wenn deaktiviert erscheint
  Feld "SMTP-Hostname" + Let's Encrypt-Abschnitt im TLS-Block (Schritt 2.1).
- Neues Setting `SMTP_HOSTNAME` in settings_store.
- Neuer API-Endpunkt `POST /api/letsencrypt/smtp` — certbot für SMTP-Domain,
  Cert landet in `/app/certs/smtp-cert.pem` (statt `cert.pem`).
- `main.py` `_build_tls_context()`: bevorzugt `smtp-cert.pem` wenn vorhanden,
  Fallback auf `cert.pem` (abwärtskompatibel).
- Hintergrund: AAP (Azure App Proxy) kann kein SMTP — separater Hostname mit direktem
  Port-Forwarding (Port 25 + 80) nötig.

---

## v1.4.82 — 2026-06-26 — fix: Signatur-Ersetzen nach Tippen im Compose-Bereich

- Outlook's Word-Editor strippt HTML-Kommentare aus dem Body wenn der Nutzer tippt →
  `<!-- exo-sig-start/end -->` verschwinden → `replaceSig()` kann Marker nicht finden →
  hängt neue Signatur an statt zu ersetzen.
- Fix: `marked_html` enthält zusätzlich `<div id="exo-sig-s/e">` Sentinels (echte Elemente,
  Outlook strippt deren id-Attribute nicht). `replaceSig()` fällt auf diese zurück.
- Gateway (`_has_own_sig_in_compose_area`, `_strip_sig`) fällt ebenfalls auf Div-Marker zurück.
- Struktur: `<!-- exo-sig-start --><div id="exo-sig-s"></div>[sig]<div id="exo-sig-e"></div><!-- exo-sig-end -->`

---

## v1.4.81 — 2026-06-26 — fix: Add-in Auto-Insert erkennt jetzt Replies/Forwards korrekt

- `_autoInsertIfNew()`: Prüfung auf leeren Body entfernt — Outlook fügt immer HTML-Struktur /
  native Signatur in neue Mails ein, daher war `textContent` nie wirklich leer → Auto-Insert
  sprang nie an.
- Neue Logik: Auto-Insert nur wenn (a) kein `<!-- exo-sig-start -->`-Marker vorhanden,
  (b) kein Reply (`item.inReplyTo` gesetzt), (c) kein Forward (`divRplyFwdMsg` im Body).

---

## v1.4.80 — 2026-06-26 — fix: Add-in Auto-Insert + Template-Wechsel Doppelsignatur

- Auto-Insert auf neue Mail: `_doInsert()` nutzte `setSelectedDataAsync` → scheitert wenn
  Cursor im "An:"-Feld steht (nicht im Body). Umgestellt auf `setAsync` (Full-Body-Set).
- Template-Wechsel fügte neue Signatur ZUSÄTZLICH ein statt zu ersetzen: `insertSig()` nutzte
  `setSelectedDataAsync`, Outlook strippt dabei HTML-Kommentare → Marker gingen verloren →
  `replaceSig()` fand keinen Marker und hängte an. Fix: `insertSig()` entfernt, "Einfügen"-Button
  ruft direkt `replaceSig()` auf (nutzt `setAsync`, Marker bleiben erhalten).
- "Ersetzen"-Button entfernt (war funktionsgleich mit "Einfügen" nach dem Fix).
- `showLoginRequired()` und Lade-Zustand bereinigt (keine `btn-replace`-Referenz mehr).

---

## v1.4.79 — 2026-06-26 — feat: Doppel-Sig-Schutz, Gateway-Name nach Erweitert, Dashboard Historik-Spalten

- `SKIP_DUPLICATE_SIG` (default: `True`): wenn die Gateway-Signatur bereits im Nachrichtenbereich
  erkannt wird (Marker `<!-- exo-sig-start -->` vor Quote-Block), wird `inject()` übersprungen
- Grayed-out Platzhalter "Minimalsignatur bei Antworten" vorbereitet (noch nicht implementiert)
- `GATEWAY_NAME` jetzt in `settings_store.DEFAULTS` und korrekt persistierbar
- Gateway-Name-Karte aus Einstellungen → Allgemein entfernt, nach Erweitert verschoben
- Dashboard: extra Spalten für M-2, M-1 (zwei Vormonat) und Vorjahr; CSS-responsive
  (col-m2/col-m1 ausgeblendet <860px, col-py ausgeblendet <660px)
- Deutsche Monatsnamen für Stats-Spaltenköpfe

---

## v1.4.74 — 2026-06-26 — feat: Mehrere Signaturen im Add-in + pro-Postfach Vorlagen-Freigabe

- Neue Spalte "Add-in Vorlagen" in der Postfächer-Tabelle:
  - Master-Checkbox "Alle (inkl. zukünftige)" → `addin_templates: "*"`
  - Einzelne Checkboxen pro Template → explizite Liste
  - Keine Auswahl → nur Standard-Vorlage des Postfachs
- Neuer Endpoint `GET /api/addin/templates?email=` gibt erlaubte Vorlagen zurück
- `GET /api/addin/signature` akzeptiert nun `?template=` Parameter
- Hilfsfunktion `_addin_allowed_templates()` wertet `addin_templates` aus
- Add-in Compose: Template-Dropdown erscheint automatisch wenn >1 Vorlage verfügbar
- Vorlagenwechsel lädt Vorschau sofort neu

---

## v1.4.73 — 2026-06-25 — fix: Add-in Login + SSO next-URL-Verlust + /addin/compose 500

- `/addin/compose` warf 500 (TypeError: unhashable type dict) — alte Starlette-Syntax in TemplateResponse korrigiert
- SSO-Login ignorierte `next`-Parameter nach PKCE-Roundtrip (redirect landete immer auf `/`)
  → `next_url` wird jetzt in der PKCE-Session gespeichert und im Callback korrekt verwendet
- Outlook Add-in: nach Login landet man jetzt wieder in `/addin/compose` statt auf dem Dashboard

---

## v1.4.72 — 2026-06-24 — refactor: Outlook Add-in als eigener Settings-Tab (/outlook-addin)

- Neuer Sub-Tab "Outlook Add-in" parallel zu Allgemein / Einrichtung / Erweitert
- Eigene Route `GET /outlook-addin` + Template `addin.html`
- Add-in-Card aus settings.html entfernt (war thematisch fehl am Platz)
- Nav-Tab in allen vier Einstellungs-Templates ergänzt
- base.html: 'outlook-addin' in active-Prüfung für Haupt-Nav aufgenommen
- `addin_uri_patched`-Redirect zeigt jetzt auf `/outlook-addin` statt `/settings`

---

## v1.4.71 — 2026-06-24 — fix: SSO Redirect URI für Azure App Proxy (ADDIN_BASE_URL-Priorität)

### SSO-Login über App Proxy funktioniert jetzt ohne Port-Konflikt
- `_build_redirect_uri(sso=True)`: ADDIN_BASE_URL hat Priorität (kein `:8080`-Suffix),
  Fallback auf PUBLIC_HOSTNAME + Port, dann localhost
- `patch_bootstrap_redirect_uri`: ebenfalls ADDIN_BASE_URL-first — registriert `https://sig.example.com/auth/callback`
- Neues PKCE-Flow `patch_redirect_uri`: Registrierung der neuen URI ohne Setup-Wizard-Neustart
- Neuer Route `GET /api/addin/update-redirect-uri`: startet PKCE mit alter `:8080`-URI (bereits registriert)
- Settings.html: SSO-Redirect-URI-Status bei gesetzter ADDIN_BASE_URL (✓ registriert / ⚠️ nicht registriert)
- Bugfix: `smtp_port` (Port 25) in Hinweistext durch `webui_port` (Port 8080) ersetzt
- DEFAULTS ergänzt: `ADDIN_ENABLED`, `ADDIN_BASE_URL`, `STRIP_CLIENT_SIGS`, `SIG_STRIP_MIN_MATCH_PCT`
  (fehlten bisher → stille Persistenz-Fehler bei Container-Restart)

---

## v1.4.70 — 2026-06-24 — feat: ADDIN_ENABLED Checkbox + URL-Warndreieck

### Redesign: Add-in Sektion mit expliziter Aktivierung
- Neue `ADDIN_ENABLED`-Checkbox (default: false) — klappt den gesamten Setup-Bereich ein/aus
- URL-Bewertung per `_addin_url_warning()`: ⚠️ bei non-HTTPS, non-Standard-Port oder privater IP
- Bei Warnung: URL-Override-Feld direkt sichtbar (prominent), Kopieren/Download ausgeblendet
- Ohne Warnung (✓): Buttons Kopieren/Öffnen/Herunterladen/Erreichbarkeit, Override unter `<details>`
- Azure-Deployment ohne Konfiguration: Proxy-Header → kein Port → ✓ sofort bereit
- Entfernt: separates `_addin_ready()` — vereinfacht durch direktes Warning-Konzept

---

## v1.4.69 — 2026-06-24 — feat: Add-in UI erkennt automatisch ob Gateway öffentlich erreichbar ist

### Intelligente Zustandserkennung statt manuellem Flag
- Neuer `_addin_ready(base_url)` Check: HTTPS + kein expliziter Port (≠ 443) = bereit
- In Azure oder hinter App Proxy (X-Forwarded-Host): sofort vollständige Anleitung, kein Config nötig
- Raspi intern (:8080): URL-Eingabefeld prominent, Anleitung ausgeblendet bis externe URL gesetzt
- URL-Override (`ADDIN_BASE_URL`) erscheint nach Bedarf: prominent wenn nicht bereit, als `<details>` wenn bereit
- Gate ist jetzt `addin_ready` (URL-Qualität), nicht `ADDIN_BASE_URL` (ob manuell gesetzt)

---

## v1.4.68 — 2026-06-24 — feat: Add-in UI zeigt Einrichtungsschritte nur nach URL-Konfiguration

### UX: Zustandsabhängige Darstellung der Add-in-Sektion
- Ohne `ADDIN_BASE_URL`: nur URL-Eingabefeld + grauer Hinweis "…erscheinen nach dem Speichern"
- Mit `ADDIN_BASE_URL`: Manifest-URL mit Kopieren/Öffnen/Herunterladen, Erreichbarkeitstest,
  nummerierte Deployment-Anleitung (Schritt 1–5), kompakte Voraussetzungen
- Label zeigt ✓ (grün) wenn URL gesetzt, "1." (gelb) wenn noch offen
- `ADDIN_BASE_URL` ist damit implizites Aktivierungssignal — kein separater Checkbox nötig

---

## v1.4.67 — 2026-06-24 — fix: STRIP_CLIENT_SIGS + SIG_STRIP_MIN_MATCH_PCT fehlten in DEFAULTS

### Bugfix: Signatur-Stripping-Einstellungen wurden nach Restart nicht persistiert
- `STRIP_CLIENT_SIGS` und `SIG_STRIP_MIN_MATCH_PCT` fehlten in `settings_store.DEFAULTS`
- `settings_save()` filtert unbekannte Keys heraus → Werte wurden nie in `data.json` geschrieben
- Effekt: Einstellungen schienen zu funktionieren (Fallback `None is not False` / `or 50`),
  aber nach Container-Restart waren sie immer zurückgesetzt
- Fix: beide Keys in DEFAULTS aufgenommen (zusammen mit neuem `ADDIN_BASE_URL`)

---

## v1.4.66 — 2026-06-24 — feat: ADDIN_BASE_URL Setting für externe Gateway-URL

### Feature: Konfigurierbare externe URL für Add-in Manifest
- Neues Setting `ADDIN_BASE_URL` (z.B. `https://sig.example.com`) — überschreibt automatische Erkennung
- Manifest-Endpunkt und Settings-UI nutzen gemeinsame `_addin_base_url()` Hilfsfunktion
- Priorität: ADDIN_BASE_URL > X-Forwarded-Host Header > request.url (mit Port)
- Settings-UI: Manifest-URL wird serverseitig gerendert (korrekte externe URL auch beim internen Zugriff auf :8080)
- Neues Eingabefeld "Externe Gateway-URL" direkt in der Add-in-Sektion — Speichern triggert Seitenreload

---

## v1.4.65 — 2026-06-24 — feat: Add-in Einrichtungs-UI in Settings

### Neue Sektion "Outlook Add-in" in `/settings`
- **Manifest-URL** dynamisch aus `window.location.origin` generiert — immer passend zur aktuellen Gateway-URL
- Buttons: Kopieren, Öffnen (neuer Tab), Herunterladen als `.xml`
- Schritt-für-Schritt-Anleitung für M365 Admin Center (admin.microsoft.com → Integrierte Apps)
- Voraussetzungen-Checkliste (HTTPS Port 443, App Proxy Passthrough, Nutzer-Login)
- Schnellvalidierung per Klick: prüft ob Manifest-URL erreichbar + XML parsbar

---

## v1.4.64 — 2026-06-24 — fix: Office Add-in Manifest vollständig schema-valide

### Alle Schema-Fehler behoben (via `office-addin-manifest validate`)

**Fehler 1 — `<bt:Images>` Reihenfolge in `<Resources>`:**
- Office XML-Schema: `<bt:Images>` muss erstes Kind von `<Resources>` sein (vor `bt:Urls` etc.)
- Bei falscher Reihenfolge: "invalid child element 'Images'" — irreführende Fehlermeldung

**Fehler 2 — `<RequestedHeight>` in Compose-Formular:**
- `<RequestedHeight>` ist nur im Reading Pane (`ItemRead`) erlaubt, nicht in `ItemEdit` (compose)
- Entfernt aus `<Form xsi:type="ItemEdit"><DesktopSettings>`

**Fehler 3 — `<SupportsPinning>` nur in V1_1:**
- `<SupportsPinning>` erfordert `VersionOverridesV1_1` — in V1_0-Manifest invalide
- Entfernt; Taskpane funktioniert ohne Pinning-Option

**Fehler 4 — Icon-URLs ohne Extension:**
- M365 lehnt Icon-URLs ohne `.png`/`.jpg`-Extension ab
- Icon-Route akzeptiert jetzt `/addin/icon/32.png` (`{size_str}.split(".")[0]`)
- Alle Icon-URLs im Manifest auf `.png` umgestellt

**Fehler 5 — `<bt:Image DefaultValue>` statt `resid` in `<Icon>`:**
- `<bt:Image>` innerhalb `<Icon>` im `<Control>` erfordert zwingend `resid`-Attribut
- `DefaultValue` ist nur in `<bt:Images><bt:Image>` in Resources erlaubt
- Zurück zu `resid`-Referenzen, die auf `<bt:Images>` in Resources zeigen

**Ergebnis:** `office-addin-manifest validate` → "The manifest is valid." ✓

---

## v1.4.61 — 2026-06-24 — fix: Manifest-URLs korrekt hinter Azure Application Proxy

### Fix: `https://sig.example.com:8080` in Manifest-URLs
- `addin_manifest` liest jetzt `X-Forwarded-Host` / `X-Forwarded-Proto` aus
- App Proxy sendet diese Header → Manifest enthält `https://sig.example.com` (kein :8080)
- Fallback auf `request.url` wenn kein Proxy-Header vorhanden (lokaler Zugriff)

---

## v1.4.60 — 2026-06-23 — fix: Outlook Add-in Manifest + /addin/function Route

### Fix: Manifest XML-Validierungsfehler (M365 Admin Center)
- `xmlns:bt` fehlte im `<VersionOverrides>`-Element → alle `bt:`-Prefixe invalide
- `<FunctionFile resid="functionFile"/>` im `<DesktopFormFactor>` ergänzt (Pflichtfeld)
- `<bt:Url id="functionFile">` in Resources ergänzt
- `MobileMessageComposeCommandSurface` entfernt (erfordert V1_1, war falsch platziert)
- Neue Route `GET /addin/function` — minimale Office.js-Seite die von `FunctionFile` referenziert wird
- `GET /api/addin/signature` jetzt mit `Depends(_check_auth)` (war versehentlich public)

---

## v1.4.58 — 2026-06-23 — feat: Outlook Add-in + UI-Verbesserungen

### Feature: Outlook Add-in (`addin_compose.html`, `app.py`)
Neues Office-Add-in, das die Gateway-Signatur direkt in Outlook sichtbar macht.

**Funktionsumfang:**
- Taskpane zeigt die Signatur-Vorschau für den angemeldeten Benutzer
- **Einfügen**: fügt an Cursorposition ein (für Reply-Mails die richtige Position)
- **Ersetzen**: sucht im Body nach `<!-- exo-sig-start/end -->` Markern, ersetzt nur den
  Gateway-Signaturteil — restlicher Inhalt bleibt erhalten
- **Auto-Insert**: bei leerer neuer Mail wird die Signatur automatisch eingefügt
- Marker werden direkt durch das Add-in gesetzt → Gateway findet sie beim Versand
  deterministisch und strippt nie user content (erstes-Durchlauf-Problem gelöst)

**Neue Routen (öffentlich, kein Login):**
- `GET /addin/compose` — Taskpane HTML
- `GET /addin/manifest.xml` — Manifest dynamisch generiert aus der aktuellen Base-URL
  (UUID stabil aus Hostname abgeleitet, für Deployment in M365 Admin Center herunterladen)
- `GET /addin/icon/{size}` — Solid-Color PNG-Icon (16/32/64/80 px), ohne PIL
- `GET /api/addin/signature?email=...` — rendert die Signatur für einen Nutzer, gibt
  `{marked_html, preview_html}` zurück; Signatur-HTML ist nicht sensitiv

**Plattform-Support:**
- Outlook Desktop Win/Mac: vollständig (Taskpane pinbar für Auto-Insert bei jeder neuen Mail)
- OWA: vollständig
- Outlook Mobile: Button vorhanden, Taskpane eingeschränkt; kein automatischer Insert-Event

**Deployment:** M365 Admin Center → Apps → Integrierte Apps → Benutzerdefinierte App →
Manifest-URL eingeben: `https://<deine-domain>:8080/addin/manifest.xml`

### Fix: Checkbox-Label doppelte Verneinung (`settings.html`, `mail_processor.py`)
- `DISABLE_SIG_STRIP` → `STRIP_CLIENT_SIGS` (positives Flag, default True)
- Label: "Selbsterstellte Client-Signaturen entfernen" (Checkbox aktiv = stripping an)
- Schieberegler wird ausgeblendet wenn Checkbox deaktiviert (kein Stripping = kein Schwellenwert nötig)

---

## v1.4.57 — 2026-06-23 — feat: Signatur-Strip-Steuerung per UI (Checkbox + Schwellenwert)

### Einstellungen → Signatur-Verhalten (`settings.html`, `mail_processor.py`)
- **Checkbox „Client-Signatur-Entfernung deaktivieren"** (`DISABLE_SIG_STRIP`):
  Wenn aktiviert, überspringt `_strip_client_sig_divs` alle Entfernungsoperationen.
  Die eingehende Mail wird unverändert zur Signatur-Injektion weitergegeben.
  Sicherheitsnetz wenn der Fingerprint-Algorithmus fälschlicherweise Inhalt entfernt.
- **Schieberegler „Erkennungs-Schwellenwert"** (`SIG_STRIP_MIN_MATCH_PCT`, 20–80 %, Schritt 5):
  Steuert, wie viel % der Signatur-Template-Tokens im Kandidat-Div gefunden werden müssen,
  bevor dieser entfernt wird. Default 50 %. Wird von `_matches_sig_fp()` zur Laufzeit
  gelesen (kein Restart nötig). Schieberegler wird ausgeblendet wenn Checkbox aktiv.

---

## v1.4.56 — 2026-06-23 — feat: Template-Fingerprint-Schutz gegen Inhaltsverlust

### Kritische Verbesserung: `_strip_wordsection_sig` entfernt nur noch echte Signaturen (`mail_processor.py`)
Bisherige Heuristik: „letzter unbenannter top-level `<div>` in `WordSection1`" — kein
Inhaltscheck. Konsequenz: wenn kein Outlook-Desktop-Sig-Div existiert oder user content
in einem namenlosen Div steht (wie die Max-Mustermann-Mail), wurde user-Inhalt gelöscht.

**Neuer Ansatz: Template-Fingerprint-Vergleich**
- `_sig_fingerprint(sig_html)` extrahiert markante Tokens (≥4 Zeichen) aus dem gerenderten
  Signatur-Template des Absenders (Firmenname, Domain, Adresse, Name, Telefon etc.) und
  filtert generische Wörter heraus (Grußformeln, Füllwörter).
- `_matches_sig_fp(candidate_html, fp)` prüft: Enthält der Kandidat-Div ≥50% der
  Template-Tokens? Nur dann → STRIP. Sonst → KEEP.
- `_strip_client_sig_divs(html, sig_html)` nimmt jetzt `sig_html` entgegen und gibt den
  Fingerprint an `_strip_wordsection_sig` weiter.
- `_strip_wordsection_sig(html, sig_fingerprint)` prüft den Fingerprint direkt vor dem
  Entfernen; loggt Token-Treffer-Quote für Debugging.

**Warum die Dirk-Mail jetzt überleben würde:**
Der letzte Div hatte „Zusatzvereinbarung", „A12", Vertragstext — 0% Übereinstimmung
mit den Zarenko-Signatur-Tokens → KEEP → kein Inhaltsverlust.

**Fallback:** Wenn `sig_html` leer (kein Template), greift die Strukturheuristik wie
bisher (rückwärtskompatibel). Wenn Fingerprint < 2 Token, ebenfalls Heuristik.

---

## v1.4.55 — 2026-06-23 — feat: markerbasierte Signaturidentifikation

### Feature: `<!-- exo-sig-start -->` / `<!-- exo-sig-end -->` Marker (`mail_processor.py`)
Bisher musste `_strip_wordsection_sig` per Heuristik raten, welcher `<div>` die
Outlook-Desktop-Signatur ist. Bei Text-Only-Signaturen und Mails ohne Standardstruktur
(z.B. Inhalt nach `---`-Linien) konnte das schiefgehen.

**Neue Strategie:**
- `_append_html_sig` umschließt die injizierte Signatur mit Marker-Kommentaren:
  `<!-- exo-sig-start -->[sig-html]<!-- exo-sig-end -->`
- `_strip_client_sig_divs` sucht beim nächsten Durchlauf zuerst nach diesen Markern.
  Wird ein Marker **vor** dem ersten Quote-Wrapper-Div gefunden, wird genau dieser
  Bereich entfernt — deterministisch, ohne Heuristik.
- Neue Hilfsfunktion `_find_first_quote_wrapper_pos()` liefert den Beginn des ersten
  `divRplyFwdMsg` / `divTagDefaultWrapper` / `divFwdMsg` im HTML.
- Fallback: Ist kein Marker vorhanden (erste Mail, Outlook-Desktop-Signatur von Client),
  greift weiterhin die `_strip_wordsection_sig`-Heuristik (letzter unbenannter top-level
  `<div>` in `WordSection1`).

**Effekt:** Mails, die bereits einmal durch das Gateway gelaufen sind, werden beim
nächsten Durchlauf (Reply/Forward) sicher gestrippt — kein Inhaltsverlust mehr durch
falsche Div-Identifikation.

---

## v1.4.54 — 2026-06-23 — fix: Inhaltsverlust bei --- Trennlinien + Audit-Log

### Kritischer Bug-Fix: `_strip_wordsection_sig` entfernte User-Inhalt (`mail_processor.py`)
Outlook schreibt die Signatur immer als **letzten** top-level `<div>` in `WordSection1`.
Bisher wurde der **erste** unbenannte `<div>` entfernt — wenn Outlook Inhalt nach einer
`---`-Linie in einen namenlosen `<div>` wickelte, wurde dieser Inhalt fälschlich als
Signatur gestripped und gelöscht. Betroffen: Mail an Max Mustermann 11:00 (Zusatzvereinbarung A12).
Fix: Scanner sammelt jetzt ALLE top-level divs, entfernt nur den **letzten** unbenannten.

### Feature: Per-Mail Audit-Log (`mail_audit.py`)
- SQLite-Datenbank `/app/data/mail_audit.db` — effizient, kein Extra-Service
- Jede verarbeitete SMTP-Transaktion schreibt eine Zeile:
  Zeitpunkt, Absender, Empfänger, Betreff, Message-ID, Aktion, Größe, Dauer (ms), Fehler
- Actions: `signed`, `smime_signed`, `smime_encrypted`, `smime_decrypted`,
  `auto_submitted`, `calendar`, `fallback`, `error`
- Retention: `LOG_RETENTION_DAYS` (default 90 Tage), Bereinigung beim Start
- API: `GET /api/audit/events?date=YYYY-MM-DD&action=...&limit=...&offset=...`
- Dashboard: Heute-Zahlen sind klickbar → Modal mit Detailliste (Datum, Absender,
  Empfänger, Betreff, Aktion, Dauer) mit Paginierung

---

## v1.4.53 — 2026-06-22 — fix: Code-Review-Findings R2 + R3 + R4 + M4 + L1 + settings-Backup

### R2 — ACME Race Condition: Doppelter Challenge-Trigger (`acme_state.py`)
`handle_challenge_email` wechselt jetzt am Anfang atomisch (unter Lock) von
`waiting_challenge` → `processing_challenge`. Zweiter Aufruf (SMTP-Intercept und Graph-Poll
können gleichzeitig feuern) sieht den geänderten Status und bricht sofort ab.
Verhindert zwei parallele Challenge-Trigger bei CASTLE → Order bleibt gültig.

### R3 — ACME Stale Order nach Restart (`acme_state.py`)
`_poll_mailbox_for_challenge` gibt früh zurück wenn `order0` beim Taskstart bereits
None ist (Order wurde inzwischen gelöscht). Cutoff-Berechnungsfehler loggt jetzt
eine explizite Warnung statt stumm `time_filter=""` zu setzen.
Inbox-Poll-Limit: `$top=20` → `$top=50`.

### R4 — Kein 429-Retry bei Graph sendMail (`graph_reinject.py`)
`_post_with_429_retry()`: wartet `Retry-After` (max. 30s) und wiederholt einmal.
Greift in `send_via_graph` und `send_via_graph_mime`. Verhindert stille Mail-Verluste
bei Graph-API-Throttling.

### M4 — MSAL blockiert asyncio Event-Loop (`graph_client.py`)
`_acquire_token_async()`: Wrapper mit `loop.run_in_executor(None, _acquire_token)`.
Alle async-Funktionen (`update_sent_item`, `cleanup_sent_items`, `list_mailboxes`,
`get_user`) und `_poll_mailbox_for_challenge` nutzen jetzt den nicht-blockierenden
Pfad. ACME-Polling läuft ohne Event-Loop-Blockade beim Token-Refresh.

### L1 — NDR-Absenderadresse war ungültig (`handler.py`)
`no-reply@zarenko` (aus Smarthost-Hostname) → `NOTIFICATION_MAILBOX` wenn konfiguriert,
sonst `no-reply@<domain-des-original-senders>` (z.B. `no-reply@example.com`).

### Bonus — settings.json Backup (`settings_store.py`)
Nach jedem erfolgreichen Save: alte Datei → `.bak`. Beim Laden: wenn `settings.json`
korrupt → Fallback auf `.bak` statt sofort mit Defaults weiterzumachen.

---

## v1.4.52 — 2026-06-22 — fix: Code-Review-Findings H1 + L4 + L5 + L6 + M2

### H1 — bare LF in Auto-Submitted- und Calendar-Passthrough (`handler.py`)
`msg.as_bytes()` (produziert bare LF auf Linux) wurde in beiden Passthrough-Pfaden durch
`loop_detector.mark_as_signed_bytes(raw)` ersetzt — das originale MIME-Bytestream mit CRLF
wird direkt weitergegeben. Verhindert 550 5.6.11 SMTPSEND.BareLinefeedsAreIllegal bei Exchange.

### M2 — ACME-Task nicht in `_running_tasks` registriert (`handler.py`)
`asyncio.create_task(handle_challenge_email(...))` wurde nicht in `_running_tasks` registriert.
Bei doppelter SMTP-Delivery desselben ACME-Mails durch Exchange konnten zwei parallele Tasks
gleichzeitig den Challenge-Trigger bei CASTLE senden → Order invalidiert. Fix: Task wird direkt
nach Erstellung via `_acme_state._register_task(rcpt, task)` registriert.

### L4 — Jinja2 ohne HTML-Autoescape (`signature_engine.py`)
`autoescape=False` → `autoescape=select_autoescape(["html"])`. Graph-API-Felder wie
`displayName` werden jetzt HTML-escaped — verhindert HTML-Injection durch manipulierte
Exchange-Displaynamen (z.B. `</td><img src="tracker.example.com">`).

### L5 — Temp-Dateien in `smime_harvest._extract_via_openssl` (`smime_harvest.py`)
Bei Exception in `subprocess.run` blieben `.p7s`-Dateien (PKCS7-Material) in `/tmp` liegen.
Fix: `try/finally` stellt sicher dass `tmp_path` und `cert_path` immer gelöscht werden.

### L6 — Nicht-atomisches settings.json-Write (`settings_store.py`)
`SETTINGS_FILE.write_text(...)` direkt → Container-Kill mid-Write → korrupte/leere
`settings.json` → alle Einstellungen inkl. CLIENT_SECRET verloren. Fix: atomisches Write
via `.tmp`-Datei + `os.replace()` (`Path.replace()`).

---

## v1.4.51 — 2026-06-22 — fix: Signatur landet am Ende bei Antworten (Quote-Pattern robust)

### Problem
`_append_html_sig` suchte Quote-Wrapper mit exakter String-Suche inkl. Doppelquotes:
`<div id="divrplyfwdmsg"`. Exchange/Outlook emittiert manchmal single-quotes (`id='...'`)
oder andere Attribute vor `id=` (z.B. `dir="ltr"`), sodass der Match scheiterte → Fallback
auf `</body>` → Signatur am Ende der Mail statt zwischen Antwort-Text und zitierter Mail.

### Fix
- `_append_html_sig`: Alle Quote-Pattern auf `re.compile(..., re.IGNORECASE)` umgestellt
  - `<div\b[^>]*\bid=["']divrplyfwdmsg["']` — Attributreihenfolge + Quote-Stil egal
  - Analog für `divtagdefaultwrapper`, `gmail_quote`, `yahoo_quoted`, `blockquote`
- Log-Level der Einfüge-Meldung von DEBUG → INFO (sichtbar in app.log)

---

## v1.4.50 — 2026-06-22 — feat: Calendar-Passthrough (Termine/Besprechungsanfragen ausschließen)

### Änderung
- `handler.py`: Mails mit `text/calendar`-Part (Besprechungsanfragen, Terminabsagen,
  Kalender-Updates) werden vor der Signatur-/S/MIME-Verarbeitung erkannt und unverändert
  weitergeleitet — weder Signatur noch S/MIME wird angewendet.
- Erkennung via `_has_calendar_part()`: prüft Top-Level-Content-Type UND alle MIME-Parts
  (multipart/mixed mit iCalendar-Anhang).
- Einordnung im Flow: nach Auto-Submitted-Passthrough, vor inbound S/MIME-Verarbeitung.

---

## v1.4.46 — 2026-06-22 — fix: Doppelte Sent Items + sendMail-Dedup bei Multi-Empfänger-Mails

### Problem
Exchange splittet ausgehende Mails mit mehreren Empfängern in separate SMTP-Transaktionen
(eine pro Ziel-MX). Das Gateway verarbeitete jede Transaktion unabhängig → mehrere `sendMail`-
Aufrufe → mehrere Sent Items (Original unverändert + N signierte Kopien).

### Fix: sendMail-Deduplication (`graph_reinject.py`)
- `_is_first_sendmail(mid)`: Trackt Message-IDs mit 2-Minuten-TTL
- `send_via_graph_mime` + `send_via_graph`: Überspringen sendMail für doppelte MIDs →
  erster Aufruf liefert an alle To/CC-Empfänger, nachfolgende Transaktionen werden übersprungen
- Kein Einfluss auf IMAP-Inject (läuft vor sendMail-Check)

### Fix: Sent Item Cleanup (`graph_client.py` + `handler.py`)
- `cleanup_sent_items()`: Sucht alle Sent Items mit gleicher `internetMessageId`
  - Mehrere gefunden: löscht ältere (Original vom Mail-Client), behält neuestes (von sendMail)
  - Nur eines gefunden: patcht es mit signiertem HTML (SMTP-Reinject-Modus)
- `_cleanup_sent_item()` ersetzt `_patch_sent_item()` in handler.py — 3 Passes für Timing-Robustheit
- SENT_ITEMS_UPDATE Cleanup wird nur 1× pro logischer Mail geplant (`_is_first_for_mid`)

### Debug-Logging
- `_append_html_sig()`: Loggt jetzt wo die Signatur eingefügt wurde (Quote-Pattern oder Fallback)

---

## v1.4.32 — 2026-06-21 — fix: Health-Spalte Postfächer, Nav-Umbau, DG-PS-Bug

### Navigation
- `base.html`: "Vorlagen" + "Vorschau" als Dropdown unter "Signaturen"
- "Postfächer" als eigenständiger Top-Nav-Eintrag (→ `/settings#postfaecher`)
- CSS: `.nav-dropdown` Hover-Menü mit Dark-Blue-Styling

### Health-Spalte Postfach-Tabelle
- `/api/mailboxes`: Gibt jetzt `health_overall`, `health_checked`, `health_checks` pro Postfach zurück
- `renderMailboxTable()`: Neue Statusspalte mit ●ok / ✔fixed / ⚠N / ✗N Indikatoren (Tooltip zeigt Details)
- Statusspalte erscheint automatisch sobald Health-Daten vorhanden
- `refreshMailboxStatus()`: Ruft jetzt `POST /api/health/mailboxes` auf (führt Checks aus), nicht mehr Graph-Reload

### Health-Check API
- `GET /api/health/mailboxes`: Gibt gecachte MAILBOX_HEALTH zurück (war in v1.4.31 verloren gegangen)
- `POST /api/health/mailboxes`: Führt alle Checks aus + gibt Ergebnis zurück (neu)
- `GET /api/health/audit-log`: Gibt GATEWAY_AUDIT_LOG zurück (wiederhergestellt)

### Notification-DG PS-Script Bug
- `setup_wizard.py`: `Get-DistributionGroup` wurde nach `Disconnect-ExchangeOnline` aufgerufen → EXO schon getrennt
- Fix: Email-Adresse aus `$dg.PrimarySmtpAddress` lesen VOR dem Disconnect
- Fix: `-Alias` Parameter bei `New-DistributionGroup` verhindert "ExternalDirectoryObjectId"-Fehler

---

## v1.4.31 — 2026-06-21 — feat: UI-Redesign, KV-Status-Cache, Benachrichtigungs-DG, OID-Tracking, Lokaler-Admin-Login-Alert

### Feature 1 — S/MIME: Key Vault Status gecacht
- `settings_store.py`: Neues Default `KV_KEY_STATUS: {}` — Format `{email: {exists, checked}}`
- `smime_page_v2()`: Liest gecachten Status statt serielle `await _kv.key_exists()` Aufrufe
- Neuer Endpoint `POST /api/smime/kv-status/refresh`: Parallel-Abfrage via `asyncio.gather()`
- `smime.html`: Button "Key Vault Status prüfen" im Schlüsselverwaltungs-Block

### Feature 2 — S/MIME: "KEY VAULT" Label entfernt
- `smime.html`: Badge "KEY VAULT" neben Auto-Enroll-Button entfernt (war redundant)
- "GEMISCHT"-Badge bleibt erhalten (tatsächlich informativer Zustand)

### Feature 3 — S/MIME: Download-Button für Signaturzertifikat (.cer)
- Neuer Endpoint `GET /api/smime/cert/download/{email}/{slot_id}`: PEM → DER-Konvertierung
- Response: `application/pkix-cert` mit passendem Dateinamen
- `smime.html`: "↓ .cer"-Button pro Signing-Cert-Slot

### Feature 4 — Postfächer: "Status aktualisieren" Button
- `settings.html`: Button "Status aktualisieren" neben Postfächer-Laden-Button
- Ruft `/api/mailboxes` erneut ab und aktualisiert die Tabelle ohne Seitenreload

### Feature 5 — Settings: Tab-Struktur
- `settings.html`: Komplett umgebaut auf Bootstrap-ähnliche Tabs
- Tab "Postfächer": enthält Mailbox-Konfigurationsblock
- Tab "Einstellungen": Admin-Konten, lokale Zugangsdaten, Allgemein, Signaturen, S/MIME, Benachrichtigungen, Erweitert (Test-Mail, Let's Encrypt, Export/Import)
- URL-Hash `#postfaecher` / `#einstellungen` erhält aktiven Tab über Seitenladevorgänge

### Feature 6 — "Zugangsdaten" → "Zugangsdaten lokaler Admin"
- `settings.html`: Überschrift und Hinweistext klargestellt — Notfallzugang für lokalen Admin

### Feature 7 — Entra Admin-User: Object ID intern gespeichert
- `sso.py`: `normalize_users()` speichert optionales `id`-Feld (Entra Object-ID)
- `sso.py`: `get_role()` sucht primär per OID, dann UPN als Fallback
- `sso.py`: Neue Funktionen `get_role_by_oid()` und `resolve_upn_to_oid()` (httpx, synchron)
- `app.py`: SSO-Callback extrahiert `oid` aus id_token-Claims, OID-basiertes Lookup
- `app.py`: Auto-Patching beim Login: User-Eintrag ohne `id` → wird automatisch ergänzt
- `app.py`: `POST /api/admin-users`: `resolve_upn_to_oid()` beim Hinzufügen
- `settings.html`: OID-Icon pro Admin-User-Zeile (Tooltip mit GUID)

### Feature 8 — Lokale Admin-Anmeldung: Benachrichtigung
- `notification.py`: `send_local_admin_login(ip, user_agent, username)` — neue Funktion
- `settings_store.py`: Neues Default `NOTIFY_LOCAL_ADMIN_LOGIN: None`
- `app.py`: `auth_local()` feuert Benachrichtigung via `run_in_executor`
- `settings.html`: Checkbox "Anmeldung mit lokalem Admin" in Benachrichtigungs-Sektion

### Feature 9 — Benachrichtigungen: Aktivieren-Checkbox + Multi-Select + DG
- `settings_store.py`: Neue Defaults `NOTIFICATIONS_ENABLED`, `NOTIFICATION_RECIPIENTS`, `NOTIFICATION_DG_EMAIL`
- `notification.py`: `_get_notify_to()` — zentrale Empfänger-Ermittlung (Enabled-Check + Recipients-List + Legacy-Fallback)
- `notification.py`: `_should_notify(key)` — kombinierter Enabled+Key-Check für alle send_*()-Funktionen
- Alle `send_*()` Funktionen nutzen jetzt `_get_notify_to()` und `_should_notify()`
- `setup_wizard.py`: `run_notification_dg_update(members)` — Inline-PS-Script erstellt/aktualisiert DG
- `app.py`: `POST /api/setup/notification-dg` — ruft `run_notification_dg_update` auf, speichert Settings
- `settings.html`: Globale Aktivierungs-Checkbox, Multi-Select für Empfänger, DG-Info-Anzeige

---

## v1.4.25 — 2026-06-21 — fix: deliver_to_mailbox_mime() — CRLF-Normalisierung für Graph MIME-Inject

### Graph MIME-Inject: UnableToDeserializePostBody behoben
- `deliver_to_mailbox_mime()`: CRLF-Normalisierung vor dem POST zu `/mailFolders/inbox/messages`
- Handler serialisiert `inner_msg.as_bytes()` mit bare LF → Graph API lehnte ab (HTTP 400)
- Fix: `content_bytes.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")` vor dem Request

---

## v1.4.24 — 2026-06-21 — fix: smtp_submit — IMAP-Fehler auf WARNING statt DEBUG

### IMAP-Diagnose
- `IMAP4.error` bei Token-Versuch von DEBUG auf WARNING hochgesetzt
- Ermöglicht Diagnose ohne DEBUG-Log-Level: AUTHENTICATE failed → IMAP.AccessAsApp fehlt / propagiert noch

---

## v1.4.23 — 2026-06-21 — fix: send_via_graph() — MIME-Inject vor JSON-Fallback für externe Absender

### Inbound externe Mails: kein Draft mehr (hoffentlich)
- `send_via_graph()` fiel bisher direkt auf JSON-`deliver_to_mailbox()` zurück, wenn externe Absender
  SMTP/sendMail-Pfade scheiterten (ErrorInvalidUser + IMAP exhausted + SendAsDenied)
- Neu: MIME-`deliver_to_mailbox_mime()` wird ZUERST versucht — Exchange verarbeitet
  Raw-MIME anders als JSON-Rekonstruktion und erstellt ggf. keinen Draft-Status
- Entspricht jetzt dem Verhalten von `send_via_graph_mime()` (bereits korrekt)

---

## v1.4.22 — 2026-06-21 — fix: isDraft PATCH — Fehler loggen statt verschlucken (graph_reinject)

### isDraft-Patch: Fehlerdiagnose
- `deliver_to_mailbox_mime()` und `deliver_to_mailbox()`: `except Exception: pass` → `log.warning(...)`
- PATCH-Response wird jetzt explizit auf HTTP-Status geprüft; bei ≠ 200/201/204 → WARNING mit Body
- Ermöglicht Diagnose warum inbound Mails (Hotmail → example.com) als Draft ankommen

---

## v1.4.21 — 2026-06-21 — fix: cms_sign — CRLF nach Boundary-Zeile fehlte (leerer Body in Gmail)

### S/MIME KV-Signierung: leerer Mail-Body behoben
- `"\r\n".join(outer_lines)` endete mit `--{boundary}` ohne abschließendes `\r\n`
- MIME-Clients parseten Part 1 daher falsch → leerer Body
- Fix: explizites `result += b"\r\n"` nach dem Join, vor `content_to_sign`

---

## v1.4.20 — 2026-06-21 — fix: cms_sign — kein Python-email-Re-Parse für multipart/signed

### S/MIME KV-Signierung: MIME-Integrität
- Python email library re-serialisiert `multipart/signed` und kann Part 1 (signed content) mangle
- Stattdessen: Raw-Bytes-Manipulation via `replace()` + `loop_detector.mark_as_signed_bytes()`

---

## v1.4.12 — 2026-06-20 — feat: Key Vault Wizard — idempotente Crypto-Officer-Rollenzuweisung

### Setup-Wizard: "Rolle sicherstellen (Crypto Officer)"
- Neuer Button erscheint nach erfolgreichem Verbindungstest, sobald eine `resource_id` bekannt ist
  (bestehende Vault aus Dropdown oder neu erstellte Vault)
- Ruft `POST /api/setup/keyvault/assign-role` → `keyvault.ensure_crypto_officer_role()` auf
- Rollenzuweisung ist **idempotent**: deterministische UUID5 (`scope:role:principal`) → PUT-Semantik,
  kein Fehler bei wiederholtem Aufruf (200 = vorhanden, 201 = neu erstellt, 409 = bereits vorhanden)
- Rolle: **Key Vault Crypto Officer** (`14b46e9e`) — umfasst `keys/import`, `keys/sign`, `keys/create`, etc.
- Nötig für S/MIME-Schlüssel-Migration (Import) und S/MIME-Signierung
- `list_vaults()` gibt jetzt `resource_id` je Vault zurück; `create_vault()` gibt 4-Tupel inkl. `resource_id`

## v1.4.11 — 2026-06-20 — feat: Key Vault Wizard — Vault-Dropdown, obligatorischer Verbindungstest

### Setup-Wizard: Key Vault Assistent überarbeitet
- **Toggle-Label** geändert: "Neu erstellen (Azure Key Vault automatisch anlegen)" → "…erstellen oder bestehenden einbinden"
- **Key-Vault-Dropdown**: zeigt nach Subscription-Auswahl alle vorhandenen Vaults der Subscription an
  (ARM `GET /subscriptions/{id}/providers/Microsoft.KeyVault/vaults`) plus "Neu erstellen" und "…andere URL"
- **Dynamisches Button-Label**: "Key Vault anlegen" bei "Neu erstellen", sonst "Key Vault wählen"
- **Auto-URL-Befüllung**: bestehender Vault → URI aus API; neuer Vault → URL aus Create-Response;
  "…andere URL" → manuelles Textfeld im Assistenten; alle Wege befüllen `kv-url-input` automatisch
- **Obligatorischer Verbindungstest**: nach Vault-Auswahl oder -Erstellung wird automatisch getestet.
  "Speichern"-Button ist disabled bis der Test erfolgreich war (bei bereits konfigurierter URL initial aktiv).
  Manuelle URL-Änderung setzt den Test-Status zurück.
- Backend: `keyvault.list_vaults(subscription_id, arm_token)` + `GET /api/setup/keyvault/vaults?subscription_id=`

## v1.4.9 — 2026-06-20 — feat: Key Vault Wizard UX — delegierter Azure-Login, Vault-Erstellung, API-Zähler

### Setup-Wizard: Key Vault "Neu erstellen"
- **Delegierter Azure-Login** ("Azure-Zugriff holen"): PKCE-Popup mit `management.azure.com/user_impersonation`-Scope —
  der Tab schließt sich nach Auth automatisch, Hauptfenster lädt Subscriptions via `postMessage`.
  Fallback: URL-Paste (wie SSO-Login) erscheint automatisch nach 4 Sekunden.
  Kein Azure RBAC auf dem App-SP nötig — Vault wird unter der Identität des eingeloggten Users erstellt.
- **Subscription-Dropdown**: alle Subscriptions des Users, letzter Eintrag "…andere" → manuelles Textfeld
- **Resource-Group-Dropdown**: alle RGs der gewählten Subscription; "Neu: rg-exo-signature" → editierbares
  Namensfeld; "…andere" → manuelles Textfeld; Region-Dropdown wird auf RG-Region gesetzt beim Auswählen
- Vault anlegen: ARM PUT RG (optional) + ARM PUT Vault + ARM PUT Rollenzuweisung (Key Vault Crypto User → App-SP)
- Key Vault-Schritt jetzt direkt nach Schritt 5 (Entra App-Registrierung) statt nach S/MIME

### Backend: ARM-delegierter Token-Flow
- `pkce.py`: `ARM_SCOPES = ["https://management.azure.com/user_impersonation", "offline_access"]`
- `auth/callback`: neuer Zweig `flow == "arm"` — speichert ARM-Token im In-Memory-Store, zeigt
  Erfolgsseite mit `window.close()` + `postMessage`. Bisherige Flows (setup/sso) unverändert.
- `keyvault.py`: `store_user_arm_token()` / `get_user_arm_token()` (pro UPN, 1h TTL);
  `list_subscriptions()`, `list_resource_groups()`, `create_vault()` nehmen optionalen `arm_token`-
  Parameter — User-Token hat Vorrang vor App-SP-Client-Credentials
- Neue Endpoints: `GET /api/setup/keyvault/arm-auth-url`, `POST /api/setup/keyvault/arm-paste`,
  `GET /api/setup/keyvault/subscriptions`, `GET /api/setup/keyvault/resource-groups`

### Dashboard: Azure API-Aufrufe-Zähler
- Neuer Abschnitt **"Azure API-Aufrufe"** (Heute / Monat / Jahr):
  **Graph sendMail** (Mails via Graph API) und **Key Vault Sign** (S/MIME-Signaturen via KV)
- `stats.py`: zwei neue persistierte Keys `graph_api_calls`, `kv_sign_calls`
- Inkrementiert in `reinject.py` (nach erfolgreicher Graph-Zustellung) und `keyvault.py` (nach Sign-API-Call)
- Kosten-Hinweis: ~0,03 € / 10.000 Key Vault Operationen (Standard-Tier)

---

## v1.4.1 — 2026-06-20 — feat: Nav-Initialen-Badge + Login-SVG + SSO-Fix

### Navigation (base.html)
- **Initialen-Kreis** oben rechts: Buchstaben aus dem UPN (z.B. "EM" für erika.mustermann@…)
- Klick öffnet Dropdown mit UPN, Rolle (Administrator / Signatur-Editor) und Abmelden-Link
- `/api/whoami`: gibt `{upn, role}` zurück ohne 401-Challenge — löst den Browser-Basic-Auth-Dialog
  auf der Login-Seite (der erschien weil `_check_auth`-Dependency einen WWW-Authenticate-Header setzte)

### Login-Seite (login.html)
- **SVG-Illustration**: Briefumschlag mit Grußformeln (Viele Grüße / Kind regards / Cordialement),
  Unterschriftswelle, Vorhängeschloss (Verschlüsselung) und Wachs-Siegel mit Häkchen —
  alles innerhalb des Umschlags per `clipPath` beschnitten; kein externes Bild

---

## v1.4.0 — 2026-06-20 — feat: Azure Key Vault S/MIME-Signing (private Keys verlassen Azure nie)

### Neue Dateien
- **`app/keyvault.py`** — Key Vault REST-Client: MSAL-Token (Scope `https://vault.azure.net/.default`),
  `import_rsa_key()` (RSA + EC als JWK, `exportable: False`), `sign()` (Sign-API RS256/ES256),
  `key_exists()`, `test_connection()`, `list_subscriptions()`, `list_resource_groups()`, `create_vault()`
- **`app/cms_sign.py`** — Pure-Python CMS/PKCS#7-SignedData-Assembler (kein OpenSSL-Prozess).
  RFC-5751-kompatibles `multipart/signed` mit extern bereitgestellter Signatur.
  Kritisch: SignedAttributes als SET (0x31) für Hashing, in SignerInfo als IMPLICIT [0] (0xA0).

### Backend
- `smime_signer.sign_async()`: Key Vault bevorzugt, transparenter Fallback auf lokalen openssl-Prozess
- `handler.py`: Signing-Call auf `await smime_signer.sign_async()` umgestellt
- `smime_store.migrate_key_to_keyvault()`: importiert lokalen Schlüssel, löscht lokale Datei
- `settings_store`: `KEYVAULT_URL: ""` in DEFAULTS
- `requirements.txt`: `asn1crypto>=1.5.0`

### Web-UI
- Setup-Wizard: "KEY VAULT"-Schritt (Amber-Badge) direkt nach Entra App-Registrierung —
  "Neu erstellen"-Toggle, URL-Eingabe, Verbindungstest, Kosten-Hinweis (~0,13 €/Monat)
- S/MIME-Tab: pro Postfach "KEY VAULT"-Badge oder "Key Vault migrieren"-Button
- Neue Endpoints: `/api/setup/keyvault/test|save|create`, `/api/smime/keyvault/migrate/{email}|status`

### Kompatibilität
- `KEYVAULT_URL` leer = kein Key Vault, lokaler openssl-Pfad bleibt immer als Fallback aktiv

---

## v1.3.9 — 2026-06-20 — feat: Konfigurationsexport vollständig (Vorlagen, ACME-Keys) + Wizard-Schritte neu nummeriert

### Konfigurationsexport / -import
- **Signatur-Vorlagen** (`signature.html`, `signature.txt`, alle Custom-Templates) werden jetzt
  als base64-kodierte `<template>`-Elemente exportiert und beim Import wiederhergestellt
- **ACME Account Keys** (`account_key_*.pem`) und **Account-URLs** (`account_url_*.txt`)
  werden als `<acme-file>`-Elemente exportiert — verhindert neuen CASTLE-Account nach Migration
- Import-Antwort enthält jetzt `templates_restored` und `acme_restored` zusätzlich zu `certs_restored`
- Importierte ACME-Key-Dateien erhalten Berechtigung `600`

### Setup-Wizard Schrittbeschriftung
- Schritt 7 (EXO Connector) → **Schritt 6** (lückenlose Nummerierung nach Entfernung des alten Schritt 6)
- Schritt 8 (Verbindungstest) → **Schritt 7**
- Interne Querverweise "Schritt 6", "Schritt 7" und "Schritt 8" entsprechend aktualisiert

---

## v1.3.8 — 2026-06-20 — fix: Setup-Wizard UX-Korrekturen (Plural, Badge, Farbe, Titel, IMAP-Text)

### Setup-Wizard
- **Plural-Fix**: "3 Kontoen" → "3 Konten" (fehlerhaftes Template-Muster korrigiert)
- **Schritt Entra-Konten**: Badge `9` → Pfeil `→` (signalisiert "weiter in Einstellungen")
- **Box-Farbe**: Entra-Konten-Schritt jetzt Indigo statt Grün — optisch "außer Konkurrenz"
- **Titel-Fix**: "Verbindungstest & Abschluss" → "Verbindungstest"
- **IMAP-Beschreibung** präzisiert: IMAP nur für eingehende ehemals verschlüsselte Mails;
  ausgehende Signierung/Reinjektion läuft ausschließlich über Graph API (`sendMail`)

---

## v1.2.0 — 2026-06-19 — feat: Entra SSO Login (OIDC/PKCE) + Admin-Benutzerverwaltung

### Authentifizierung
- **Entra SSO**: Login via Microsoft-Konto (OIDC Authorization Code Flow mit PKCE)
  - Scopes: `openid profile email User.Read` — minimale, delegierte Berechtigung
  - UPN wird aus dem ID-Token extrahiert und gegen `ADMIN_USERS`-Liste geprüft
  - Session-Cookie (signiert mit `itsdangerous`, 8h TTL, HttpOnly, Secure, SameSite=Lax)
- **Notfall-Zugang**: lokaler Admin (Benutzername+Passwort) bleibt immer verfügbar via Login-Seite
- **Auth-Middleware**: Session-Cookie zuerst, HTTP Basic als Fallback (kein Breaking Change)
- Unauthentifizierte Browser-Requests → Redirect zu `/auth/login`; API-Requests → 401

### Neue Dateien
- `app/sso.py` — Session-Management, ID-Token-Decode, UPN-Extraktion, Admin-Check
- `app/webui/templates/login.html` — Login-Seite mit Microsoft-Button + ausklappbarem Notfall-Zugang

### Setup-Wizard-Integration
- `setup_wizard.run_post_auth_setup()` trägt den UPN des Setup-Admins automatisch in `ADMIN_USERS` ein
- `patch_bootstrap_redirect_uri()` fügt `https://{PUBLIC_HOSTNAME}/auth/callback` zur Bootstrap-App
  hinzu — kein manueller Azure-Portal-Schritt nötig
- `pkce.py`: `SSO_SCOPES`-Konstante; `create_session()` und `exchange_code()` parametrisierbar
  nach `flow` (`setup` vs `sso`) und `scopes`

### Einstellungen
- Neue Karte "Admin-Konten (Entra SSO)" mit UPN-Liste, Hinzufügen/Entfernen
- Letzter Admin kann nicht entfernt werden (API-Schutz)
- `ADMIN_USERS: []` und `SSO_SESSION_SECRET: ""` in settings_store

### Sicherheit
- `SSO_SESSION_SECRET` wird beim ersten Start automatisch generiert und in settings.json gespeichert
- SMIME_KEY_PASSWORD bleibt in settings.json (Verbesserung Richtung Key Vault geplant)

---

## v1.1.3 — 2026-06-19 — feat: S/MIME Private-Key-Verschlüsselung per UI konfigurierbar

### Einstellungen → S/MIME
- Neue Option **"Private Keys verschlüsseln"** (Standard: aktiviert) mit Passwortfeld und
  AES-256-Verschlüsselung (`BestAvailableEncryption`)
- Passwortfeld mit Anzeigen/Verbergen-Toggle; erscheint nur wenn Checkbox aktiv
- Gespeichert als `SMIME_KEY_ENCRYPT` + `SMIME_KEY_PASSWORD` in `settings.json`
- `smime_store._key_encryption()` liest nun aus `settings_store` (Fallback: `SMIME_KEY_PASSWORD`-Env-Variable)
- Hinweis in S/MIME-Tab (`smime.html`) durch Link zu Einstellungen ersetzt
- Alle Seiten-Umbenennungen abgeschlossen: "Template" → "Vorlage" (template_editor, settings,
  preview), "Debug" → "Erweitert", "Log-Suche" → "Protokoll-Suche", "Live-Log" → "Live-Protokoll"

---

## v1.1.2 — 2026-06-19 — feat: S/MIME-Einstellungen überarbeitet (Indikatoren, Strip-Toggle, Vorschau, #enc-Trigger)

### Einstellungen → S/MIME
- **Umbenennung**: "Tag" → "Indikator" (präziser); Hinweistexte überarbeitet
- **Gruppe "Betreff eingehender S/MIME-Mails anpassen"**: Beide Indikatoren einzeln
  per Checkbox aktivierbar/deaktivierbar (Standard: aktiv); Textfeld wird bei Deaktivierung
  ausgegraut
- **Live-Vorschau** des Betreffs gemäß aktuellen Einstellungen (Beispiel: "Quartalsbericht Q2")
- **Neues Toggle**: "S/MIME-Signaturen eingehender Mails entfernen" (Standard: aktiv)
  → bei Deaktivierung werden signierte Mails unverändert durchgeleitet
- **Verschlüsselungs-Trigger**: Standard von `#enc#` auf `#enc` geändert
- Verweis auf `#enc#` in S/MIME-Tab entfernt; stattdessen Link zu Einstellungen → S/MIME

### Backend
- `_build_subject_tag()`: respektiert `SMIME_TAG_ENCRYPTED_ENABLED` / `SMIME_TAG_SIGNED_ENABLED`
- Inbound-Strip-Pfad: respektiert `SMIME_STRIP_INBOUND`; bei Deaktivierung Pass-through
- Neue Settings-Defaults: `SMIME_TAG_ENCRYPTED_ENABLED`, `SMIME_TAG_SIGNED_ENABLED`,
  `SMIME_STRIP_INBOUND`, `ENC_TRIGGER` = `#enc`

---

## v1.1.1 — 2026-06-19 — feat: Online-Indikator in Navbar, Log-Verbesserungen (Live-Filter, Pill-Buttons, Schnellsuche)

### Navigation
- **Online-Indikator**: Grüner Punkt + "online" Text rechts in der Titelleiste; wechselt auf rot
  "offline" wenn `/health` nicht erreichbar ist (Polling alle 30 Sekunden)
- Auf mobilen Geräten: nur Punkt sichtbar, Text wird ausgeblendet

### Log-Seite
- **Pill-Toggle-Buttons** ersetzen die Checkbox: `autoscroll ✓/✗`, `verbose ✓/✗`, `logging ✓/✗`
- **Live-Filter**: Texteingabe filtert den laufenden Log-Stream in Echtzeit (Puffer 2000 Zeilen)
- **Verbose-Toggle**: Blendet DEBUG-Zeilen ein oder aus (Standard: aus)
- **Logging-Toggle**: Startet/stoppt die SSE-Verbindung ohne die Seite neu zu laden
- **Schnellsuche-Buttons**: `[acme:]`, `ERROR`, `WARNING`, `signed`, `CRITICAL` als Voreinstellungen
  für die Log-Datei-Suche

---

## v1.1.0 — 2026-06-19 — feat: ACME bestätigt stabil (Graph API, kein Port 25), Flow-IDs, Statistiken Monat/Jahr, ACS entfernt

### ACME-Enrollment (CASTLE, RFC 8823)
- **Bestätigt in Production**: Graph API + `_rebuild_acme_reply()` funktioniert zuverlässig
  ohne Port 25 — mig3@example.com erfolgreich in 59 Sekunden enrolled (2026-06-19)
- **Flow-IDs**: Jeder Enrollment-Vorgang bekommt eine 8-stellige Hex-ID (`[acme:xxxxxxxx]`),
  die allen Log-Meldungen in `initiate_acme_order`, `_poll_mailbox_for_challenge`,
  `handle_challenge_email` und `complete_order_after_challenge` vorangestellt wird
  — `grep "[acme:xxxxxxxx]"` zeigt den kompletten Ablauf eines Enrollments
- **ACS-Platzhalter entfernt**: Der "Azure Communication Services"-Schritt wurde aus dem
  Setup-Wizard entfernt (war als `display:none` versteckt, nie implementiert)
- **Debug-Tab**: Neuer Info-Block erklärt warum ACS nicht nötig ist
  (`_rebuild_acme_reply()` + Graph API löst das Exchange-Modifikations-Problem)

### Statistiken
- **Dashboard**: Spalten "Heute / Monat / Jahr" (vorher nur Karten ohne Zeitraum-Aufteilung)
- `stats.py`: `get_period(year, month)` aggregiert aus `stats_daily.json`
- `stats_daily.json`: pro-Tag-Zeitreihe, fortlaufend, nie zurückgesetzt
- `stats.json`: `total`-Feld — laufender Gesamtstand, überlebt Container-Neustarts

### Weitere Korrekturen
- Tagesbericht: Race Condition behoben — `_DAILY_LAST_RUN` wird vor dem Versand gespeichert
- Per-User ACME Account Keys: `account_key_{email_tag}.pem` statt geteilt
- ACME Account Key Reset: Debug-Tab, löscht User-Key + Legacy-Dateien
- CSS: `main { margin: 32px auto }` — Layout war zu weit links (fehlte `auto`)
- README: ACME-Abschnitt aktualisiert mit bestätigtem Flow, RemoteDomain-Konfiguration, Flow-IDs

## v1.0.118 — 2026-06-19 — fix: Stats überleben Container-Restart vollständig

- `stats.json` erhält neues Feld `total` — laufender Gesamtstand, wird bei jedem
  `increment()` auf Disk geschrieben (kein Datenverlust bei Container-Neustart)
- `_load()`: `_stats` wird aus `total` initialisiert (statt aus `snapshot`)
  — `snapshot` bleibt ausschließlich für das tägliche Delta (`get_daily()`)
- `_save_snapshot()` ersetzt `_save()` und pflegt beide Felder konsistent
- Stats manuell aus Logs korrigiert: processed=4, smime_signed=3 für heute (19.06.)
  (erika 13:32, alexander 12:58+16:16, erika 16:14)

## v1.0.115 — 2026-06-19 — fix: Tagesbericht mehrfach pro Tag + Statistiken reset bei Neustart

- `scheduler._loop()`: `_DAILY_LAST_RUN` wird jetzt VOR `_run_daily()` gespeichert —
  Container-Neustart mitten im Report-Versand löst keinen zweiten Bericht mehr aus
  (Ursache: gestern 20+ Tagesberichte, da Container wegen ACME-Debugging häufig neugestartet)
- `stats._load_snapshot()`: `_stats` wird beim Start aus dem letzten Snapshot initialisiert
  statt auf 0 zu beginnen — Zählerstände überleben Container-Neustarts;
  tägliches Delta bleibt korrekt (neue Events akkumulieren auf Snapshot-Basis)

## v1.0.113 — 2026-06-19 — feat: ACME Account Key per User + Reset-UI im Debug-Tab

- `acme_state`: Account Key und Account-URLs jetzt per User (`account_key_{tag}.pem`,
  `account_url_{tag}.txt`, `account_url_staging_{tag}.txt` mit tag = email@→_)
- Einmalige Migration: Legacy-Dateien (`account_key.pem` etc.) werden beim ersten Zugriff
  automatisch in per-User-Dateien kopiert; Reset löscht auch die Legacy-Dateien
- Debug-Tab: neuer Abschnitt "ACME Account Key zurücksetzen" mit Dropdown aller
  CASTLE-ACME-Benutzer + Status ob Key vorhanden + Reset-Knopf mit Bestätigung
- API: GET /api/acme/account-users (per-User-Status), POST /api/acme/account-reset {email}

## v1.0.111 — 2026-06-19 — fix: ACME_REPLY_METHOD-Setting nicht persistiert (fehlte in DEFAULTS)

- `settings_store.DEFAULTS`: `ACME_REPLY_METHOD: "graph"` ergänzt
- Ursache: `settings_store.update()` filtert Keys die nicht in DEFAULTS sind — Setting wurde
  zwar von der API als OK gemeldet, aber sofort verworfen; Methode blieb immer "graph"

## v1.0.109 — 2026-06-19 — Debug: ACME Challenge Reply Methode Toggle (Graph API / Direktversand MX Port 25)

- Debug-Tab: neuer Abschnitt mit zwei Schaltflächen — aktive Methode farblich hervorgehoben
- API: GET/POST /api/acme/reply-method (Setting: ACME_REPLY_METHOD = "graph" | "direct_smtp")
- acme_state: _build_challenge_reply_mime() extrahiert (beide Pfade teilen sich den MIME-Builder)
- acme_state: _resolve_mx() → DNS-over-HTTPS (cloudflare), _send_reply_direct_smtp() → Port 25
- _send_challenge_reply() dispatcht anhand Setting; "graph" bleibt Default

## v1.0.107 — 2026-06-19 — fix: ACME passthrough — sauberes MIME neu aufbauen statt Exchange-Version weiterleiten

- `handler._rebuild_acme_reply()`: extrahiert ACME-Response-Block aus Exchange-modifizierter Mail
  und baut sauberes MIME neu auf (nur wesentliche Header + CRLF-Body, kein Disclaimer/Thread-History)
- `loop_detector.mark_as_signed_bytes()`: fügt X-Sig-Applied in Raw-Bytes ein (ohne email.message-Objekt)
- Ursache: Exchange fügt beim Weiterleiten 25KB Disclaimer/Thread-History mit bare LF ein →
  castle.cloud MX (route2.mx.cloudflare.net) lehnt ab: 550 5.6.11 BareLinefeedsAreIllegal

## v1.0.106 — 2026-06-19 — fix: ACME reply — CRLF-Zeilenenden (bare LF → 550 5.6.11)

- `acme_state._send_challenge_reply()`: `mime.as_bytes()` → `mime.as_bytes(policy=email.policy.SMTP)`
- Ursache: Python email-Bibliothek produziert bare LF (\n); Exchange lehnt SMTP-DATA
  mit 550 5.6.11 SMTPSEND.BareLinefeedsAreIllegal ab wenn BDAT nicht verfügbar
- Exchange Message Trace: TRANSFER→Fail an sig.example.com war eindeutiger Beweis

## v1.0.104 — 2026-06-19 — Debug: EXO PowerShell Zertifikat-Export (.cer)

- Neuer Abschnitt im Debug-Tab: zeigt Subject/Thumbprint (SHA-1) und Download-Link für `EXO-PS-Auth.cer`
- API: `GET /api/cert/exo-ps-info` (JSON), `GET /api/cert/exo-ps-export.cer` (DER-Download)
- Zweck: Öffentliches Zertifikat aus `auth.pfx` ohne Private Key exportieren, um es in der
  Azure App-Registrierung (000000b3, EXO PowerShell) unter „Zertifikate & Geheimnisse" hochzuladen

## v1.0.102 — 2026-06-19 — ACME challenge reply: Graph API als einziger Pfad (kein SMTP Port 25)

### Änderungen
- **`acme_state._send_challenge_reply()`**: Direktes SMTP Port 25 vollständig entfernt.
  Graph API sendMail ist jetzt der einzige Sendepfad — das Deployment nutzt IMAP+Graph-Modus
  und Port 25 outbound soll nicht verwendet werden.
  Voraussetzung bleibt: RemoteDomain für CA-Domain (z.B. castle.cloud) mit
  `ByteEncoderTypeFor7BitCharsets=Use7Bit` damit Exchange den Body nicht als
  quoted-printable re-encodiert.
- **CLAUDE.md-Invariante aktualisiert**: Alte "NIEMALS via Graph API" Aussage ersetzt —
  mit Use7Bit ist Graph API der korrekte und einzige Weg in diesem Deployment.

---

## v1.0.101 — 2026-06-19 — ACME challenge reply: Graph API Fallback wenn Port 25 geblockt

### Änderungen
- **`acme_state._send_challenge_reply()`**: Primärpfad bleibt direktes SMTP (Port 25, sauberste
  Methode, kein Exchange-Eingriff). Wenn Port 25 fehlschlägt (Azure-Umgebung), automatischer
  Fallback auf **Graph API sendMail** via Exchange.
  Voraussetzung für Graph-Pfad: RemoteDomain für die CA-Domain (z.B. castle.cloud) mit
  `ByteEncoderTypeFor7BitCharsets=Use7Bit` gesetzt — sonst encodiert Exchange den Body als
  quoted-printable und der ACME-Token wird korrumpiert.
- **CLAUDE.md-Invariante bleibt gültig**: Graph API sendMail ist weiterhin suboptimal
  (Exchange fügt ARC/DKIM/Thread-Headers hinzu), aber mit Use7Bit sollte der Body-Inhalt
  unverändert bleiben. Ob CASTLE das akzeptiert muss ein echter Renewal-Test zeigen.

---

## v1.0.100 — 2026-06-19 — ACME-Passthrough Loop-Fix; README korrigiert

### Änderungen
- **Bug fix `handler.py`**: ACME-Passthrough (`Re: ACME:`-Subject) prüft jetzt zuerst ob
  `X-Sig-Applied` bereits gesetzt ist. Vorher feuerte der Passthrough auch beim zweiten
  Exchange-Connector-Delivery (nach der eigenen Re-Injection), was einen Rapid-Loop erzeugte:
  Re-Inject → Exchange routet zurück → ACME-Passthrough → Re-Inject → … → 554 Hop count exceeded.
  Exchange bekam kein 250 OK und legte die Mail stündlich in den Retry-Queue.
  Fix: `and not loop_detector.is_signed(msg)` — beim zweiten Pass übernimmt die normale
  Loop-Detection (Zeile 335) und Exchange liefert via Transport-Rule-Exception direkt.
- **Bug fix `README.md`**: Architektur-Diagramm und Beschreibung "Wie es funktioniert" war
  falsch — beschrieb einen direkten SMTP-Proxy (Outlook → Gateway), nicht das tatsächliche
  EXO-Transport-Connector-Modell (Exchange → Connector → Gateway → Graph API re-inject).

---

## v1.0.99 — 2026-06-19 — Tagesbericht: kein Mehrfach-Versand nach Restart; Vorschau: default-Tab immer links

### Änderungen
- **Bug fix**: `scheduler._loop()` speicherte `last_daily` nur in-memory — jeder Container-Neustart
  setzte sie auf `""` zurück, woraufhin der Tagesbericht sofort erneut versendet wurde. Fix:
  `_DAILY_LAST_RUN` wird jetzt in `settings_store` (→ `data/settings.json`) persistiert.
- **`signature_engine.list_templates()`**: `default`-Template wird nun immer als erstes Element
  zurückgegeben, alle weiteren alphabetisch sortiert dahinter. Vorher kam `Privat-ohneFirma`
  durch ASCII-Sort vor `default` (Großbuchstaben < Kleinbuchstaben).
- **`templates/Privat-ohneFirma.html`**: Leerzeile nach `displayName` als korrekte leere
  Tabellenzeile (`line-height:0.8em`); ungültiges `<br>` zwischen `<tr>` und `<td>` entfernt.

---

## v1.0.98 — 2026-06-19 — Vorschau: Multi-Template-Tabs

### Änderungen
- **`/preview`**: Vollständig auf dynamisches Tab-Interface umgestellt. E-Mail einmal eingeben,
  alle verfügbaren Templates werden parallel per `/api/preview-data` geladen und als Tabs
  angezeigt. Pro Template drei Sub-Tabs: HTML-Vorschau, Plaintext, HTML-Quelltext.
- **`GET /api/preview-data?email=…&template=…`**: Neuer JSON-Endpoint liefert `{html, txt, error}`
  für ein spezifisches Template + User. Ersetzt das serverseitige Rendering im Page-Handler.
- **Bug fix**: Vorher wurde `signature_engine.render()` ohne `template_name` aufgerufen —
  immer das Default-Template, egal welches gesetzt war.

---

## v1.0.97 — 2026-06-19 — Exchange Header Observatory + RemoteDomain castle.cloud

### Neue Features
- **MIME Observatory** (`app/mime_observatory.py`): In-Memory-Capture von Raw-MIME-Payloads.
  Wenn der Gateway eine Mail mit `Subject: Re: ACME: TEST-…` oder `X-ACME-Observatory`-Header
  empfängt, wird der exakte Raw-MIME gespeichert — so kann man sehen was Exchange an Headern
  hinzufügt, bevor irgendeine Verarbeitung stattfindet.
- **handler.py**: Observatory-Hook vor dem ACME-Passthrough eingefügt.
- **setup_wizard.py**: `configure_remote_domain_castle()`, `get_remote_domain_castle()`,
  `remove_remote_domain_castle()` — steuern den `Set-RemoteDomain`-Eintrag für castle.cloud
  mit `ByteEncoderTypeFor7BitCharsets=Use7Bit`, `ContentType=MimeText`, `TNEFEnabled=$false`.
- **API-Endpoints**:
  - `GET/DELETE /api/test/acme-capture` — Captures lesen / löschen
  - `POST /api/test/send-graph-acme` — sendet fake ACME-Reply via Graph API (`send_via_graph_mime`)
  - `GET/POST/DELETE /api/setup/remote-domain-castle` — RemoteDomain lesen / setzen / entfernen
- **Setup-Wizard UI** (`setup.html`): Neuer "Lab"-Schritt "Exchange Header Observatory":
  - Block A: RemoteDomain lesen, setzen, entfernen (per Knopf)
  - Block B: Test-Mail via Graph API senden (Absender, Empfänger, Label konfigurierbar)
  - Block C: Capture-Anzeige mit Syntax-Highlighting (verdächtige Header rot, 7bit grün)
  - Auto-Refresh nach 15s nach dem Senden

### Recherche-Ergebnis (Graph API)
- Alle Microsoft-Sendepfade (Graph API, EWS, SMTP AUTH:587) durchlaufen dieselbe Exchange
  Transport Pipeline — MIME wird grundsätzlich re-serialisiert. Keine API-Parameter können
  Thread-Topic, Thread-Index, ARC-Seal, DKIM, Content-ID oder CTE-Normalisierung verhindern.
  Quellen: MS Q&A, GitHub Issues msgraph-sdk-dotnet#2209 / msgraph-metadata#389.

---

## v1.0.96 — 2026-06-18 — ACS-Skeleton im Setup-Wizard

### Neu
- **Setup-Wizard: ACS-Schritt (Skeleton)**: Neuer ausgegrauteter Schritt "Azure Communication
  Services – ACME-Mails" im Einrichtungsassistenten. Erläutert warum ACS für CASTLE-ACME-
  Antwortmails auf Azure (kein Port 25 outbound) nötig ist. Felder für Subscription, Resource
  Group, ACS-Ressource und Domains (mit TXT-Record-Anzeige, Verify- und Test-Button pro Domain)
  sind als Vorschau sichtbar, aber noch deaktiviert. Implementierung folgt in nächster Version.
- **Recherche-Ergebnis dokumentiert**: Graph API, EWS und SMTP AUTH:587 durchlaufen alle
  dieselbe Exchange Transport Pipeline — keine dieser Routen ist RFC 8823-kompatibel.
  Quellen: MS Q&A, GitHub Issues msgraph-sdk-dotnet#2209, msgraph-metadata#389, offizielle Doku.

---

## v1.0.95 — 2026-06-18 — Multiple Signature Templates

### Neue Features
- **Multiple Signature Templates**: Mehrere benannte Signatur-Templates werden unterstützt.
  Templates liegen als `{TEMPLATE_DIR}/{name}.html` und `{TEMPLATE_DIR}/{name}.txt`,
  das bestehende `signature.html`/`signature.txt` ist weiterhin das "default"-Template.
- **Pro-Mailbox Template-Zuweisung**: `MAILBOX_CONFIG` hat ein neues optionales Feld
  `"template"` pro User. Fehlt es, wird "default" verwendet.
- **signature_engine.render()**: Neuer optionaler Parameter `template_name`. Fällt auf
  `signature.html`/`signature.txt` zurück, wenn das benannte Template nicht existiert.
- **handler.py**: `template_name` wird aus `_sender_cfg` gelesen und an `render()` übergeben.
- **API `GET /api/templates`**: Listet alle verfügbaren Templates (scannt TEMPLATE_DIR).
- **API `DELETE /api/templates/{name}`**: Löscht Template-Dateien (nicht "default").
- **API `GET /api/mailboxes`**: Gibt jetzt auch `template` pro User zurück.
- **API `POST /api/mailboxes/save`**: Akzeptiert `template` im Payload; speichert nur,
  wenn nicht "default" (spart Speicherplatz in settings.json).
- **Settings-UI**: Neue "Template"-Spalte in der Postfach-Tabelle mit ``<select>``-Dropdown.
  Das Select ist deaktiviert (ausgegraut), wenn Signatur-Checkbox unchecked ist.
- **Template-Editor**: Dropdown für Template-Auswahl, Button "Neues Template erstellen",
  Button zum Löschen (nicht für "default"). POST-Formular schickt `template_name` mit.

---

## v1.0.93 — 2026-06-18 — ACME Sleep auf 30s reduziert (direktes SMTP)

### Bugfixes
- **trigger_challenge Sleep**: 240s war für Graph-API-Weg nötig. Mit direktem SMTP zu
  castle.cloud MX (Cloudflare, <5s Zustellung) reichen 30s als konservativer Puffer.
- **Debug-Logging** aus handler.py entfernt (ACME Reply Raw MIME Header Logging).

---

## v1.0.92 — 2026-06-18 — ACME Reply direkt per SMTP (Exchange-Bypass) ✅ FUNKTIONIERT

### Wichtigste Änderung — ACME S/MIME-Zertifikat für Erika jetzt vollständig
- **ACME Challenge Reply: direktes SMTP statt Graph API sendMail (kritisch)**:
  Graph API sendMail routet die Mail durch Exchange Online. Exchange modifiziert dabei:
  - Content-Transfer-Encoding von `7bit` → `quoted-printable`
  - Fügt ARC-Seal, DKIM-Signature, 20+ Exchange-interne Header hinzu
  - Fügt Thread-Topic, Accept-Language, X-MS-Exchange-* Header hinzu
  CASTLE's Validator ist gegen diese Modifikationen inkompatibel — validiert immer
  `invalid` ohne Error-Details.  
  Fix: Direkte SMTP-Verbindung zu castle.cloud's MX (`route2.mx.cloudflare.net:25`)
  via DNS-over-HTTPS MX-Lookup. Keine Exchange-Zwischenschaltung, keine Modifikationen.
  SPF für example.com enthält Gateway-IP (198.51.100.233). DMARC p=none.
  **Ergebnis: status=valid, Zertifikat ausgestellt (Slot 359940cf075acb57, exp 15.12.2026)**

---

## v1.0.91 — 2026-06-18 — ACME trigger_challenge Sleep auf 240s erhöht

### Bugfixes
- **ACME trigger_challenge zu früh (Timing-Fix 2)**: Die Reply-Mail geht den Weg:
  `sendMail (Graph) → Exchange → Gateway (14s) → zarenko.mail.protection.outlook.com
  → Exchange intern → castle.cloud (30-120s)`. Insgesamt bis zu 3 Minuten End-to-End.
  Der bisherige Sleep von 90s war zu kurz — CASTLE validierte bevor die Mail ankam.
  Fix: Sleep von 90s auf 240s erhöht.

---

## v1.0.90 — 2026-06-18 — ACME Token-Formel-Fix (CASTLE binäre Byte-Konkatenation)

### Bugfixes
- **ACME Challenge-Response immer `invalid` (kritisch)**: `compute_key_authorization()`
  verwendete String-Dot-Konkatenation: `f"{token_part2}.{token_part1}"`. CASTLE erwartet
  aber **binäre Byte-Konkatenation**: `b64url(decode(token_part1) + decode(token_part2))`
  (Subject-Token-Bytes zuerst, dann API-Token-Bytes). Das war die Ursache aller bisherigen
  ACME-Fehlschläge — CASTLE validierte unsere Antwort nie erfolgreich.  
  Quelle: polhenarejos/acme_email `certbot_castle/plugins/castle/utils.py`.  
  _Neue Formel: `full_token = b64url(b64url_decode(token_part1) + b64url_decode(token_part2))`_

---

## v1.0.88 — 2026-06-18 — ACME Loop-Fix, Passthrough-Fix, Timing-Fix

### Bugfixes
- **ACME Challenge-Reply Loop (kritisch)**: Passthrough-Mails (Re: ACME:, Auto-Submitted)
  wurden ohne `X-Sig-Applied`-Header re-injiziert. Exchange's Transportregel hat eine
  Ausnahme nur für diesen Header — ohne ihn wurde die Mail immer wieder zurückgeroutet
  bis Exchange mit "Hop count exceeded 5.4.14" abbricht. CASTLE hat die Antwort nie
  erhalten.  
  Fix: `loop_detector.mark_as_signed()` wird jetzt auch auf allen Passthrough-Pfaden
  gesetzt, bevor re-injiziert wird.
- **ACME Challenge-Reply wurde signiert (kritisch)**: Exchange Online strippt den
  `Auto-Submitted`-Header beim Routing durch den Outbound-Connector. Der Auto-Submitted-
  Check in handler.py griff dadurch nicht — die Challenge-Antwort bekam unsere E-Mail-
  Signatur injiziert. CASTLE validiert RFC 8823 strict: Body darf NUR den ACME-Response-
  Block enthalten → `invalid`.  
  Fix: Explizite Prüfung auf Subject-Prefix `Re: ACME: ` vor dem Auto-Submitted-Check.
- **ACME trigger_challenge zu früh (kritisch)**: CASTLE wurde nach nur 15 Sekunden
  aufgefordert zu validieren. Exchange Online braucht 30–90s für externe Zustellung.
  CASTLE prüfte sofort, fand die Mail nicht und markierte die Challenge permanent als
  `invalid`.  
  Fix: Sleep vor trigger_challenge von 15s auf 90s erhöht.

### Logging
- `trigger_challenge` loggt jetzt vollständigen CASTLE-Response inkl. `error`-Feld
- `poll_order_status` loggt nur noch bei Status-Änderungen (nicht jeden Poll)
- `Auto-Submitted`-Passthrough von DEBUG auf INFO hochgestuft

---

## v1.0.86 — 2026-06-18 — Logo-Fix: data: URI → CID Inline-Attachments

### Bugfixes
- **Logo in E-Mail-Signatur nicht sichtbar (kritisch)**: Alle gängigen Mail-Clients
  (iOS Mail, Outlook, Gmail) blockieren `data:` URI Bilder aus Sicherheitsgründen.
  Das Logo war im HTML-Template als base64-`data:image/png;base64,...` eingebettet
  und wurde daher nicht angezeigt.  
  Fix: `mail_processor.inject()` extrahiert jetzt automatisch alle `data:` URI Bilder
  aus der Signatur, hängt sie als `multipart/related` Inline-Parts mit `Content-ID`-
  Header an, und ersetzt die `src="data:..."` Referenzen durch `src="cid:..."`.  
  _Ursache: data: URIs in E-Mails sind ein XSS-Vektoren und werden von allen modernen
  Clients blockiert; CID-Referenzen sind der RFC-konforme Weg für eingebettete Bilder._
- **Signatur-Template nicht persistent**: Das customized Template mit Logo existierte
  nur innerhalb des Containers (`/app/templates/`). Gerettet und in `templates/`
  committet (wird via volume mount `./templates:/app/templates` verwendet).

---

## v1.0.84 — 2026-06-18 — PowerShell-Array-Fix, ACME-Robustheit, Sicherheitshärtung

### Bugfixes
- **PowerShell `$Members`-Array-Bug (kritisch)**: `run_mailbox_dg_update.ps1` empfing
  Members als komma-getrennten String (`"a@x.de,b@x.de"`), behandelte es aber als
  `[string[]]` — immer 1 Element. Exchange lehnte die komma-getrennte Adresse lautlos
  ab. Fix: Parameter auf `[string]` geändert, Split intern im Script.  
  _Ursache: Python `",".join(members)` → PowerShell `[string[]]` Mismatch_
- **`Add-DistributionGroupMember` meldete falsch "Added"**: `-ErrorAction SilentlyContinue`
  unterdrückte Fehler, aber `Write-OK` lief trotzdem. Fix: `try/catch` mit
  `-ErrorAction Stop`.
- **ACME stale Task nach `clear_order()`**: Laufende asyncio-Tasks wurden beim Löschen
  einer Order nicht abgebrochen — bis zu 10 Min. Polling auf eine ungültige Order.
  Fix: `_register_task()` + `clear_order()` bricht Task explizit ab.
- **ACME Poll-Timeout zu kurz**: 600 s reichen für CASTLE Staging nicht. Erhöht auf
  1800 s (30 Min).
- **ACME token_part2 ungeprüft**: Mailbox-Poll las nie den E-Mail-Body — `token_part2`
  kam nur aus der ACME-API. Jetzt wird der Body geholt und verglichen; bei Abweichung
  wird der Body-Wert verwendet (RFC 8823-konform).

### Sicherheit
- Dateiberechtigungen auf `600` gesetzt: `data/auth.pfx`, `data/settings.json`,
  `data/acme/account_key.pem`, `.env`

### Neu
- `CLAUDE.md` — technische Referenz für KI-gestützte Entwicklung
- `CHANGELOG.md` — dieses Dokument

---

## v1.0.83 — 2026-06-18 — ACME Body-Verifikation, Timeout erhöht

_(In v1.0.84 zusammengefasst — Zwischenstand während Debugging-Session)_

---

## v1.0.82 — 2026-06-18 — ACME Task-Cancellation bei clear_order

_(In v1.0.84 zusammengefasst — Zwischenstand während Debugging-Session)_

---

## v1.0.81 — 2026-06-18 — ACME Time-Filter-Fix (0-Sekunden-Puffer)

### Bugfixes
- **ACME: alte Challenge-Mails wurden wieder aufgegriffen**: Puffer im Time-Filter war
  60 s — zu groß. Auf 0 s reduziert (exakter Order-Erstellungszeitpunkt als Cutoff).

---

## v1.0.80 — 2026-06-18 — S/MIME ACME, NOTIFY-Toggles, Staging-Isolation

### Features
- CASTLE ACME email-reply-00 vollständig implementiert (S/MIME-Zertifikat für Erika)
- Staging- und Production-ACME-Accounts getrennt (`account_url_staging.txt`)
- `resume_pending_polls()` nimmt `validating`-Orders nach Restart wieder auf
- ACME-Polling per API auslösbar ohne Container-Restart
- S/MIME-Tab: Speichern-Button korrekt positioniert (war zwischen zwei Checkboxen)

### Bugfixes
- **RFC 8823 falsche Token-Reihenfolge (kritisch)**: `full_token` war `part1 + part2`
  statt `part2 + "." + part1`. Alle vorherigen ACME-Bestellungen sind deshalb
  fehlgeschlagen.
- **`settings_store.update()` ohne `init()` (kritisch)**: Ein `docker exec`-Subprozess
  rief `update()` mit leerem `_data` auf → `_save()` schrieb alle DEFAULTS (leere
  Credentials) über die echten Werte. Fix: Guard `if not _data: init()` in `update()`.
- **NOTIFY_*-Checkboxen wurden nicht gespeichert**: Fehlten in `DEFAULTS`-Dict —
  `update()` ignorierte sie. Fix: alle vier `NOTIFY_*`-Keys zu DEFAULTS hinzugefügt.
- **Container-Restart-Toggle speicherte nicht**: Selbe Ursache wie NOTIFY_*-Bug.

---

## v1.0.23 — S/MIME Encrypt/Decrypt, Logging, Config-Export/Import

### Features
- S/MIME eingehend: Entschlüsselung (enveloped-data) und Signatur-Stripping
- S/MIME ausgehend: Verschlüsselung mit `#enc#`-Trigger im Betreff
- Persistentes Logging mit konfigurierbarer Retention (`LOG_RETENTION_DAYS`)
- Täglicher Bericht an Admin-Mailbox
- Config-Export/Import über Web-UI
- SMIME-Harvest: eingehende Zertifikate automatisch extrahieren

### Bugfixes
- Sent Items Patch für Plain-Text-Mails via HTML-Fallback
- UTF-8-Erzwingung beim Re-Encoding modifizierter Mail-Teile
- Outlook Mobile Client-Signaturen strippen (verhindert doppelte Signaturen)
- Signatur vor zitierten Inhalten in Antwortmails einfügen

---

## v1.0.5 — S/MIME Signing, Setup-Wizard, Stats, Web-UI

### Features
- S/MIME-Signierung (ausgehend) über Graph API Raw-MIME
- Setup-Wizard: Azure-App, EXO-Connector, Transport-Regel automatisch anlegen
- Statistik-Dashboard
- PKCE-Auth-Flow für Setup-Wizard
- Web-UI-Überarbeitung

### Bugfixes (S/MIME Graph-Modus)
- Raw MIME: Envelope-Header als Bytes voranstellen
- base64-Encoding des MIME-Body für Graph sendMail
- CRLF-Normalisierung (openssl erzeugt bare LF auf Linux)
- Loop-Detection-Header im S/MIME-Outer-Wrapper
- `saveToSentItems`-Parameter entfernt (in MIME-sendMail nicht unterstützt)
- MAIL FROM Parameter `AUTH=`, `REQUIRETLS` etc. akzeptieren (EXO-Forwarding)

---

## v1.0.0 — Initiale Implementierung

- SMTP-Listener (Port 25) mit STARTTLS
- HTML-Signaturinjection (Graph API für User-Daten)
- Graph API Reinject (sendMail) + SMTP-Fallback
- Exchange Online Connector-Setup
- Transport-Regel mit Distribution-Group-Filter
- Let's Encrypt TLS-Zertifikat (Certbot)
- Web-UI: Mailbox-Konfiguration, Signatur-Vorschau
