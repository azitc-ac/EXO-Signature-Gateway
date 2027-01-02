# Betrieb

[README](../README.md) · [Funktionen](funktionen.md) · [Installation](installation.md) · [Betrieb](betrieb.md)

## Wie es funktioniert

Outlook und andere Mail-Clients kommunizieren immer direkt mit Exchange Online (über MAPI oder REST) – nie über dieses Gateway. Es hängt sich **serverseitig** in den Outbound-Pfad von Exchange Online ein:

```
Outlook / Mail-Client
       │ MAPI / EAS / REST
       ▼
Exchange Online (EXO)
       │ Outbound Transport Connector → SMTP Port 25 (eingehend zum Gateway)
       ▼
EXO Signature Gateway  ◄── MS Graph API (Absenderdaten)
       │
       ├─ smtp-Modus (Vorgabe, klassisch): SMTP Port 25 → EXO Smarthost
       │
       ├─ graph-Modus (Azure): Graph API sendMail HTTPS
       │
       ├─ Graph++ (graph_plus, Azure, mit S/MIME): Graph sendMail + IMAP/587-Lückenfüller
       │                                       IMAP APPEND Port 993 (S/MIME-Entschlüsselung)
       │
       └─ gemischte Empfänger (nur in Graph++): SMTP-Einlieferung Port 587
                                                (von Exchange aufgeteilte Sendungen —
                                                 volle Empfängerliste; Azure-tauglich)
       ▼
Exchange Online (EXO) → Zustellung an Empfänger
```

1. Outlook sendet die Mail wie gewohnt an Exchange Online (MAPI/REST).
2. Eine **EXO-Transportregel** leitet ausgehende Mails der konfigurierten Absender über einen **Outbound-Connector** an dieses Gateway weiter (SMTP Port 25, eingehend zum Gateway-Container).
3. Das Gateway schlägt den Absender per Microsoft Graph API nach und injiziert die Jinja2-Signatur (HTML + Plaintext) – auch bei Nur-Text- und TNEF-Mails (Outlook RTF).
4. Die signierte Mail wird je nach `REINJECT_MODE` zurück an Exchange übergeben (Details unten).
5. Jede Mail, die das Gateway zurückgibt, trägt die Kopfzeile `X-Sig-Applied` (Name zu sehen unter *Einstellungen → Signatur → Technik und Fehlersuche*) mit der Kennung dieser Installation. Sie bedeutet **„ist durchs Gateway gelaufen“**, nicht „wurde signiert“: Auch unverändert durchgereichte Post trägt sie, sonst schickte die Transportregel sie erneut ans Gateway. Ob und warum eine Mail keine Signatur bekam, steht im Protokoll (`Keine Signatur: …`) und im Mailprotokoll.
6. **Rein interne Post** (alle Empfänger im eigenen Tenant) bleibt ab Werk unsigniert. Einschalten unter *Einstellungen → Signatur → „Rein interne Mails auch signieren“*. Zum Prüfen der Signatur deshalb eine Testmail an einen externen Empfänger schicken.

### Postfächer einschalten: erst „Aktiviert“, dann Signatur und S/MIME

Exchange übernimmt ein neues Mitglied der Verteilerliste in der Transportregel
erst nach bis zu rund drei Stunden, und die Zugriffsfreigabe für die
Gateway-App wirkt ebenfalls verzögert. Deshalb gibt es auf der Seite
*Postfächer* zwei Schritte:

1. **Aktiviert** anhaken und speichern. Damit verarbeitet das Gateway die Post
   des Postfachs. Das Postfach kommt in die
   Verteilerliste *… - Enabled Mailboxes* und in die Zugriffsfreigabe. Seine
   Post läuft dann über das Gateway, aber unverändert.
2. Das Gateway sendet alle 20 Minuten eine Prüfmail des Postfachs an sich
   selbst. Kommt sie am Gateway an, hat Exchange beides übernommen. Erst dann
   lassen sich **Signatur** und **S/MIME** anhaken; sie wirken sofort. Bis
   dahin steht am Postfach „wartet auf Exchange“.

**Ausfallschutz** (nur mit eingerichtetem Bypass-Wächter, *Einstellungen →
Betrieb → Bypass-Wächter*; ohne ihn bleiben beide Regeln an, und bei einem Ausfall wartet
jede Post in Exchange): Fällt das Gateway aus, schaltet der Wächter die
Signatur-Regel ab, und die Post reiner Signatur-Postfächer geht unsigniert
direkt hinaus. Post von S/MIME-Postfächern hält eine zweite Regel in Exchange
zurück, bis das Gateway wieder läuft, damit nichts unverschlüsselt hinausgeht,
was verschlüsselt gehört. Dafür steht ein S/MIME-Postfach zusätzlich in
*… - SMIME Mailboxes*. Auch diese Aufnahme übernimmt Exchange verzögert: Fällt
das Gateway in den ersten Stunden nach dem Einschalten von S/MIME aus, ginge
die Post dieses Postfachs noch unverschlüsselt hinaus. Die Liste zeigt dieses
Fenster als „Ausfallschutz wirkt in bis zu 3 h“.

---

## Netzwerk-Anforderungen

### Inbound (Firewall / Port-Forwarding auf dem Host)

| Port | Protokoll | Von wem | Zweck | Wann nötig |
|------|-----------|---------|-------|------------|
| **25** | SMTP + STARTTLS | Exchange Online (Transport Connector) | Eingehende Mails zur Verarbeitung | **immer** |
| **80** | HTTP | Let's Encrypt-Server / Browser | HTTP-01 ACME Challenge; First-Run-Setup-Wizard | bei Let's Encrypt über HTTP; für die Einrichtungsseite einmal aus dem eigenen Netz |
| **443** | HTTPS | Admins / Browser | Web-UI & REST-API | **immer** |
| **587** | SMTP (STARTTLS + AUTH) | Geräte/Anwendungen mit Login (Sende-Identitäten) | Authentifizierte Einlieferung ohne feste Absender-IP; die Anmeldung verlangt TLS, außer die Identität hat den Haken „TLS erforderlich“ abgewählt | nur wenn *Authentifizierte Einlieferung (587)* aktiviert |

> Intern hört der Container auf Port 8080; Docker mappt `443:8080`. Am Router / in der VM-Firewall
> nur Port 443 (nicht 8080) öffnen.

> **Weboberfläche hinter einem Proxy.** Steht ein Reverse-Proxy, Lastverteiler oder eine SNI-Weiche davor, sieht das
> Gateway alle Nutzer unter dessen Adresse. Anmeldesperren träfen dann alle gemeinsam, und das Änderungsprotokoll zeigt
> überall dieselbe Adresse. Trage die Adresse des Proxys unter *Einstellungen → Betrieb → Zugang → Adresse des Proxys oder Lastverteilers* ein, und
> zwar die, unter der das Gateway ihn sieht (sie steht im Änderungsprotokoll unter „Wer“).
> Terminiert der Proxy TLS, muss er `X-Forwarded-For` selbst setzen. Reicht er die Verbindung nur durch (nginx `stream`,
> HAProxy im TCP-Modus), muss er das **PROXY-Protokoll** (v1/v2) senden, bei nginx `proxy_protocol on;`. **Reihenfolge:**
> erst hier eintragen, dann am Proxy einschalten. Umgekehrt ist die Oberfläche so lange nicht erreichbar, weil das Gateway
> den Vorspann nur von eingetragenen Adressen annimmt. Trage keine Weiche ein, die das PROXY-Protokoll nicht sendet: Dann
> gälte ein `X-Forwarded-For`, das der Anrufer selbst gesetzt hat.

> ⚠️ **Port 25 ohne Source-NAT weiterleiten.** Das Gateway lässt an Port 25 nur
> Microsofts Exchange-Online-Adressbereiche zu. Schreibt die Firewall bei der
> Weiterleitung die Absenderadresse auf ihre eigene um, sieht das Gateway nur die
> Firewall und weist jede Mail mit `554 5.7.1` ab. In der Liste *Abgewiesen* auf
> der Relay-Seite steht dann die interne Adresse der Firewall mit „nicht in der
> Geräteliste“. Abhilfe: reine Portweiterleitung (Destination-NAT), die
> Absenderadresse bleibt erhalten. Lässt sich das nicht abschalten und
> beherrscht die Firewall das **PROXY-Protokoll** (v1/v2), trage ihre interne
> Adresse unter *Einstellungen → Mailfluss → Schutz am Eingang →
> Vorgeschaltete Firewall* ein. Das Gateway prüft dann die mitgelieferte
> Ursprungsadresse. Ohne PROXY-Protokoll: die Firewall-Adresse auf der
> Relay-Seite in die Geräteliste aufnehmen, mit der Rolle **vorgelagertes
> Gateway**. Sie gilt dann wie der Exchange-Connector, und die
> Herkunftsprüfung (Tenant-Kennung) bleibt wirksam. Das Gateway verlässt sich
> damit auf die Firewall: Sie muss Port 25 nur aus Microsofts
> Exchange-Online-Bereichen weiterleiten. Schalte zusätzlich *Post ohne
> Tenant-Kennung abweisen* ein. **Nicht** als gewöhnliches Gerät eintragen:
> Dann gelten die Relay-Grenzen, und eingehende Post mit fremdem Absender wird
> abgewiesen.

### Outbound (Container → Internet)

| Port | Protokoll | Ziel | Zweck | Re-inject-Modus |
|------|-----------|------|-------|-----------------|
| **443** | HTTPS | `graph.microsoft.com` | Graph API: Userdaten, sendMail, Mailbox-Polling | alle |
| **443** | HTTPS | `login.microsoftonline.com` | Azure AD Token-Endpunkt | alle |
| **443** | HTTPS | `acme.castle.cloud` | CASTLE ACME (S/MIME-Zertifikate) | bei CASTLE-Enrollment |
| **443** | HTTPS | `acme-v02.api.letsencrypt.org` | Let's Encrypt TLS-Zertifikat | bei Let's Encrypt |
| **443** | HTTPS | `api.hosting.ionos.com` bzw. `management.azure.com` | DNS-API: TXT-Record für DNS-01 anlegen und entfernen | bei DNS-01 über einen DNS-Provider |
| **53** | DNS (UDP, TCP) | Wurzel- und autoritative Nameserver der Zone | Prüfen, ob der TXT-Record überall steht. Gesperrt: Das Gateway löst nach der eingestellten Wartezeit trotzdem aus | bei DNS-01 über einen DNS-Provider |
| **993** | IMAPS | `outlook.office365.com` | IMAP APPEND (Inbox-Inject ohne Draft-Flag) | `graph_plus` |
| **587** | SMTP (STARTTLS + XOAUTH2) | `smtp.office365.com` | Submission als Absender: bifurkierte gemischte Empfänger + eingehende externe Post | `graph_plus` |
| **25** | SMTP | `<tenant>.mail.protection.outlook.com` | Re-inject via SMTP | `smtp` (nicht Azure-kompatibel) |

Azure VMs blockieren ausgehenden Port 25. Mit `REINJECT_MODE=graph` oder `graph_plus` ist das Gateway vollständig ohne outbound Port 25 betreibbar.

### Anmeldung der App nur von der Adresse deines Gateways (Conditional Access)

Das Gateway meldet sich mit dem Zertifikat seiner App bei Microsoft an. Wer
dieses Zertifikat samt Schlüssel stiehlt, kann sich damit von überall
anmelden. Mit Conditional Access für Workload Identities lässt du die
Anmeldung der App nur von der öffentlichen Adresse deines Gateways zu.
Quelle für alle Angaben hier: Microsoft Learn, *Conditional Access for
workload identities* (Stand 18.05.2026).

**Voraussetzungen**

- Lizenz **Workload Identities Premium**. Ohne sie lassen sich solche
  Richtlinien weder anlegen noch ändern.
- Eine **feste öffentliche Adresse**, mit der das Gateway nach außen geht.
  Ändert sie sich (wechselnde Adresse beim Anschluss, Umzug, neue
  öffentliche IP in Azure), kann sich die App nicht mehr anmelden.
- Die Richtlinie gilt nur für **Apps, die in deinem Tenant registriert und
  auf ihn beschränkt sind** (Single-Tenant). Das sind alle Apps, die das
  Gateway anlegt: die Haupt-App, die Pool-Apps für viele Postfächer und,
  falls eingerichtet, die Apps für DMARC-Berichte und für Azure DNS.
  Managed Identities erfasst die Richtlinie nicht.
- Die Apps müssen **einzeln** in der Richtlinie stehen. Über eine Gruppe,
  in der die App Mitglied ist, wirkt sie nicht.

**Einrichten**

1. Im Entra Admin Center unter *Conditional Access → Named locations* einen
   Ort mit der Adresse deines Gateways anlegen. Welche Adresse Microsoft
   sieht, steht unter *Monitoring & health → Sign-in logs → Service
   principal sign-ins* bei einer Anmeldung der Gateway-App.
2. Neue Richtlinie: *Assignments → Workload identities*, die Apps des
   Gateways einzeln auswählen (Objekt-ID unter *Enterprise apps*, nicht
   unter *App registrations*). *Target resources*: alle. *Conditions →
   Locations*: *Any location* einschließen, den Ort aus Schritt 1
   ausschließen. *Grant*: *Block access*, das ist dort die einzige Wahl.
3. Die Richtlinie zuerst auf **Report-only** stellen. In den Service
   principal sign-ins zeigt der Reiter *Report-only* bei jeder Anmeldung,
   ob die Richtlinie gesperrt hätte. Erst wenn keine Anmeldung des Gateways
   betroffen wäre, auf **On** stellen.

**Was eine Sperre bedeutet:** Sperrt die Richtlinie die App, erhält das
Gateway keine Anmeldung bei Microsoft mehr. Dann scheitert alles, wofür es
Graph oder Exchange Online braucht. In den Modi Graph-only und Graph++ ist
das auch der Rückweg der Mails. Microsoft prüft die Richtlinie, wenn die App
eine Anmeldung anfordert. Deine eigene Anmeldung in der Einrichtung
betrifft sie nicht, weil sie nur für die Anmeldung der App gilt.

**Zurück:** Die Richtlinie im Entra Admin Center ausschalten oder löschen.
Ändert sich die Adresse deines Gateways, trage zuerst die neue Adresse im
Ort ein und stelle erst dann um.

Mit dem Gateway im laufenden Betrieb erprobt ist diese Einschränkung noch
nicht. Prüfe deshalb mit Report-only, bevor du sie einschaltest.

---

## Re-inject-Modi

> **Begriffe:** Der *Modus* (`REINJECT_MODE`) bestimmt, wie der Gateway fertig verarbeitete Mails zurück an Exchange übergibt. IMAP APPEND und Port 587 sind **keine** eigenen Modi, sondern Mechanismen innerhalb von **Graph++** für zwei Sonderfälle (eingehende S/MIME-Entschlüsselung bzw. gemischte Empfänger).

Der Modus wird in der Web-UI unter **Einstellungen → Einrichtung → Modus & Funktionen** gewählt (Einstellung `REINJECT_MODE`). Es gibt vier Werte: `addin` (Anzeige „Nur Add-in“: Signatur nur beim Schreiben in Outlook, ohne Connector, Transportregel und S/MIME), `smtp`, `graph` (Anzeige „Graph-only") und `graph_plus` (Anzeige „Graph++").

### `graph` — „Graph-only" (Azure, nur über Graph)

- **Alle** Re-injects über Graph API `sendMail` (HTTPS) — kein ausgehender Port 25, kein 587. Ein TLS-Zertifikat auf den Hostnamen braucht das Gateway trotzdem: Exchange Online liefert über den Outbound-Connector ein und prüft es.
- **Nur Signaturen, kein S/MIME.** Eingehende verschlüsselte Mail liesse sich nur über `/mailFolders/inbox/messages` einspielen (erzeugt einen Entwurf), daher ist S/MIME hier abgeschaltet.
- Gemischte Empfänger (intern+extern) werden über eine Graph-Heuristik (send-to-all) zugestellt: volle Antwort-an-Alle, verlustfrei — aber seltene Duplikate, falls der Dienst genau zwischen den Teilnachrichten neu startet oder ein Verteiler interne und externe Mitglieder hat ([Einzelheiten](hintergruende.md#gemischte-empfänger-vollständige-liste-oder-getrennte-zustellung)).
- Kein `IMAP.AccessAsApp` erforderlich. Vorschau; für den vollen Funktionsumfang → Graph++.

### `graph_plus` — „Graph++" (Azure, voll: Signaturen + S/MIME)

Graph als Hauptweg, ergänzt um zwei Lückenfüller:

- **Ausgehende Mails** (Signatur-Injektion): Graph API `sendMail` (HTTPS) — der Großteil.
- **Eingehende, S/MIME-entschlüsselte Mail**: IMAP APPEND (Port 993) direkt ins Postfach — kein Draft-Flag, keine „Senden"-Schaltfläche in Outlook.
- **Gemischte (intern+extern) Empfänger**: Port 587 (authentifizierte Übermittlung als der Absender) für deterministische, vollständige Antwort-an-Alle.
- **Kein ausgehender Port 25** nötig. Das TLS-Zertifikat auf den Hostnamen braucht es wie in jedem Modus mit Connector.
- Erfordert `IMAP.AccessAsApp` + EXO Service Principal (via Setup-Wizard); der 587-Anteil braucht `SMTP.SendAsApp`.
- Altnamen `imap`/`smtp587` (in Bestandsanlagen) bezeichnen denselben Modus und werden weiterhin angenommen.

### `smtp` — Vorgabe / klassisch

- **Die Vorgabe** (`REINJECT_MODE` ist ab Werk `smtp`)
- Re-inject via SMTP + STARTTLS an den EXO-Smarthost (`<tenant>.mail.protection.outlook.com:25`)
- Erfordert ausgehenden Port 25 – **nicht Azure-kompatibel**
- Kein zusätzliches App-Permission erforderlich

#### Domänen-Routing (Next-Hop je Empfängerdomäne)

Standardmäßig geht alle bearbeitete Post an den einen EXO-Smarthost. Im
`smtp`-Modus lässt sich je **Empfängerdomäne** ein abweichender Zielserver
wählen — etwa ein lokaler Exchange im Hybrid-Betrieb. Unter *Einstellungen →
Mailfluss*, Karte *Ausnahmen*: **Zielserver** (Host, Port, STARTTLS, optionaler
Login samt Passwort) anlegen und einzelnen Domänen zuordnen. Ohne Zuordnung
bleibt Exchange Online das Ziel.

- Post an eine geroutete Domäne wird **unverändert** durchgereicht — kein
  Eingriff in DKIM/ARC (anders als beim Rückweg über Exchange, das neu signiert).
- Empfänger mehrerer Domänen in einer Nachricht werden je Ziel getrennt
  zugestellt.
- Wirkt **nur im `smtp`-Modus**; in den Graph-Modi geht alle Post an Exchange
  Online.
- Kein offenes Relay: die Domänen-Zuordnung ist eine ausdrückliche Freigabeliste,
  Ziel-Passwörter werden maskiert.

> ⚠️ Für einen echten **Hybrid-Mailfluss** (eingehende Post landet on-prem als
> „intern", `AuthAs: Internal`) reicht das Routing allein nicht: Das Gateway
> terminiert die TLS-Verbindung und liefert mit eigener IP und eigenem Zertifikat
> ein. Der on-prem-Empfangsconnector des Hybrid-Assistenten vertraut aber der
> EXO-Identität, nicht dem Gateway.
>
> **Stabiler Weg (validiert): IP-basiertes Vertrauen.** On-prem einen eigenen
> Empfangsconnector `Inbound from <Gateway> (Coexistence)` mit
> `PermissionGroups=ExchangeServers`, `AuthMechanism=Tls,ExternalAuthoritative`
> und der **Quell-IP des Gateways** in `RemoteIPRanges` anlegen. Sieht der
> on-prem-Exchange das Gateway hinter einem Load-Balancer (z. B. Kemp mit SNAT),
> ist das die **LB-IP**, nicht die des Gateways.
>
> - ⚠️ `Tls` MUSS in `AuthMechanism` bleiben — sonst bietet der Connector kein
>   STARTTLS an, das Gateway bricht mit `QUIT` ab → **Mailstopp**.
> - ⚠️ `ExternalAuthoritative` vertraut **jedem** Host hinter dieser Quell-IP.
>   Das ist nur vertretbar, wenn der Load-Balancer eingehende Post
>   **ausschließlich** vom Gateway erhält (eine einzige Route). Diese Bedingung
>   ist Teil des Sicherheitsvertrags.
> - Ein zertifikatsgenauer Weg (`TlsDomainCapabilities`/Direct Trust) wird nicht
>   verwendet: Er verlangt in der lokalen Organisation Eingriffe, die Microsoft
>   nicht unterstützt. Der IP-Weg ist die stabile Basis.
>
> Das ist eine on-prem-Anpassung, keine Gateway-Einstellung — das dafür nötige
> PowerShell (Aufbau **und** Abriss) erzeugt *Einstellungen → Exchange lokal* unter
> *Empfangsconnector*: Gateway-Name, Quell-IP und optional die Server eintragen,
> das Skript kopieren und in der Exchange Management Shell ausführen. Der
> Connector heißt `Inbound from <Gateway> (Coexistence)`; die Parameter werden
> gemerkt, sodass sich derselbe Weg jederzeit abreißen und wieder aufbauen lässt.

#### Direktversand (externe Post über den eigenen Postfix)

Das eingebaute Weiterleitungsziel `direkt` übergibt Post an einen eigenen
Postfix-Container (`mta`, immer im Compose). Postfix stellt per **MX** oder
über einen **Smarthost** zu. Gedacht ist das vor allem für Massenversand aus
Fachanwendungen, die über das SMTP-Relay einliefern: Die Post verlässt das
Netz mit der eigenen IP, und Exchange Online ist nicht beteiligt.

Einrichten:

1. *Einstellungen → Mailfluss → Selbst zustellen*: *Port 25 prüfen*. Der Test verbindet sich mit dem
   MX großer Anbieter, ohne eine Mail zu senden. Per MX lässt sich der
   Direktversand nur nach bestandenem Test einschalten. In Azure bleibt nur
   die Betriebsart Smarthost.
2. Je Absenderdomäne unter *DKIM-Schlüssel* einen Schlüssel erzeugen und den
   angezeigten TXT-Eintrag ins DNS setzen.
3. *DNS prüfen*: Die Prüfung wertet SPF wie ein Empfänger aus (pyspf,
   RFC 7208) und zeigt den DKIM-Eintrag, PTR und HELO-Namen sowie die
   DMARC-Richtlinie. Fehlt etwas, nennt sie den passenden Eintrag. Ein eigener
   PTR für die Ausgangsadresse, der zum HELO-Namen passt, verbessert die
   Zustellbarkeit deutlich.
4. *Ausnahmen* (dieselbe Seite): die Route *Externe Empfänger* (oder einzelne Domänen)
   auf `direkt` stellen.

- Solange der Direktversand aus ist, weist Postfix alles ab. Der Container
  lauscht nur im internen Docker-Netz.
- Ohne DKIM-Schlüssel geht die Mail unsigniert hinaus, mit Warnung im
  Protokoll. Einen vorhandenen Schlüssel ersetzt das Gateway nicht
  stillschweigend.
- Ohne Postfachliste gilt kein Empfänger als extern, und alles geht an
  Exchange Online.
- ⚠️ **Empfänger in Microsoft 365 und IP-gebundene Connectoren:** Erkennt ein
  Inbound-Connector deines Tenants die Ausgangsadresse an der IP
  (`SenderIPAddresses`, etwa der Connector eines separaten Relays auf
  derselben Adresse), ordnet Microsoft die Post diesem Tenant zu. Sie läuft
  dann über dein Exchange Online und dessen Ausgang zum Empfänger, mit dessen
  Ruf und Grenzen. Der
  Inbound-Connector des Gateways prüft dagegen das Zertifikat
  (`TlsSenderCertificateName`), und Postfix legt beim Direktversand keines
  vor. Er löst diese Zuordnung deshalb nicht aus. Abhilfe bei einem
  IP-gebundenen Connector: ihn auf ein Zertifikat umstellen oder den
  Direktversand über eine andere Ausgangsadresse schicken.

### Port 587 — kein Modus, sondern ein Sonderweg

⚠️ Häufiges Missverständnis: Einen „587-Modus" gibt es nicht. Port 587 kommt
**innerhalb** von `graph_plus` (Graph++) zum Zug, und zwar für Post, die Exchange in
Teilnachrichten aufgeteilt hat: Nur SMTP trennt Zustellempfänger von den
angezeigten Empfängern, Graph kann das nicht. Voraussetzung ist die
Anwendungsberechtigung `SMTP.SendAsApp`. In den Modi `graph` (Graph-only) und
`smtp` spielt Port 587 keine Rolle.

---

## Sende-Identitäten (authentifizierte Einlieferung, Port 587)

Neben der IP-basierten Geräteerkennung des SMTP-Relays (Port 25) können sich
Geräte und Anwendungen auch mit einem **eigenen Login** (Benutzer + Passwort über
TLS) am Submission-Port **587** anmelden. Das öffnet die Einlieferung für Geräte
ohne OAuth (ältere Drucker, Scanner, Fachanwendungen wie SAP) und für Gateways
ohne feste Absender-IP.

Anders als das Relay nach IP, das nur im Rückweg-Modus `smtp` arbeitet (die
anderen Modi lehnen es mit `451 4.3.2` ab), läuft die Einlieferung über 587 in
**jedem** Modus: Die Post geht über Graph als Shared Mailbox der Identität. In
Azure, wo ausgehender Port 25 gesperrt ist, ist das der Weg für Geräte.

Eine *Sende-Identität* besteht aus **Anzeigename**, **Login** und **Domäne** sowie
einem Passwort. Der Login ist zugleich der EXO-Alias; mit der Domäne ergibt er die
Adresse der Shared Mailbox (`login@domäne`), die beim Anlegen automatisch als
**unlizenziertes Shared Mailbox** in Exchange erzeugt wird (idempotent) und
zugleich Absender und Antwort-Postfach ist. Die Domäne wird aus den akzeptierten
Tenant-Domänen gewählt, die ein Postfach tragen können (`Authoritative` und
`InternalRelay`); die nackte Default-Domäne `*.onmicrosoft.com` ist als Absender
unschön und wird nicht vorausgewählt.
Ein Login gehört zu einer Identität; mehrere Geräte dürfen es teilen. Passwörter
werden ausschließlich als Hash gespeichert (pbkdf2-sha256), nie im Klartext; die
Anmeldung erfolgt am **Gateway**, nicht an Exchange.

**Grenzen** (durchgesetzt im Gateway, nicht nur in der Oberfläche):

- **Absenderdomäne** — eine Identität darf nur *als* eine Adresse der eigenen
  Tenant-Domänen einliefern (Schutz vor offenem Relay).
- **Absender-Pin** (optional) — ist eine Absenderadresse hinterlegt, darf sich
  dieses Login nur unter genau dieser Adresse anmelden; sonst unter jeder Adresse
  der eigenen Domäne.
- **Ziel intern/extern** — Vorgabe ist *nur intern*: die Identität darf nur an
  Empfänger im eigenen Tenant zustellen. Mit dem Schalter *auch extern senden* sind
  externe Empfänger erlaubt.
- **Anmelde-Bremse** — wiederholte Fehlanmeldungen einer Quell-IP werden
  gedrosselt (exponentielles Backoff), bevor überhaupt ein Passwort geprüft wird.

**Einrichten:** Die Relay-Seite erscheint, sobald im Einrichtungsassistenten unter
*Modus & Funktionen* der Haken *SMTP-Relay für eigene Geräte* gesetzt ist — in
jedem Modus, auch in Azure. Dort die Rubrik *Sende-Identitäten* öffnen,
*Authentifizierte Einlieferung (587) aktivieren* einschalten und eine Identität
anlegen (Anzeigename, Login, Domäne, Passwort). Beim Speichern legt das Gateway
die zugehörige Shared Mailbox automatisch an; die abgeleitete Adresse wird vorab
angezeigt. Am Gerät `Server:587`, STARTTLS und das Login eintragen; der
Envelope-Absender muss die Shared-Mailbox-Adresse sein. Der Port verlangt TLS
zwingend (Anmeldung erst nach STARTTLS) und wird ohne TLS-Zertifikat gar nicht
erst geöffnet. Angenommene Post läuft danach über den normalen Verarbeitungs- und
Rückweg zurück an Exchange — sie wird signiert bzw. S/MIME-behandelt, wenn ihr
Absender ein aktiviertes Postfach ist, sonst unverändert weitergereicht.

> In den Cloud-Rückwegen (`graph`, `graph_plus`) muss die Shared Mailbox im
> Sende-Umfang der Anwendung liegen (ApplicationAccessPolicy-Gruppe bzw. SendAs),
> sonst lehnt Graph mit `403` ab. Im Modus `smtp` trägt der Smarthost die Adresse
> ohne weitere Freigabe.

**Signatur je Identität:** Die Shared Mailbox einer Identität ist ein echtes
Postfach und wird wie jedes andere signiert. Aktiviert man sie unter *Postfächer*
(`sig` + Vorlage), hängt der reguläre Signierpfad die Signatur an ihre Post an —
ein eigener Signaturweg für Identitäten ist nicht nötig. Die Identitäten-Tabelle
zeigt je Zeile den Stand (*Signatur ✓* bzw. *Signatur…*) und verlinkt dorthin.
Zu beachten: Die Signatur zieht ihre Felder (Name, Titel, Telefon) aus den
Verzeichnis-Attributen der Shared Mailbox — die sind oft dünn besetzt; eine Vorlage
mit überwiegend statischem Inhalt oder gepflegte Entra-Attribute liefern das beste
Ergebnis.

---

## Dimensionierung des Hosts

Der Container ist im Dauerbetrieb genügsam (**~70–150 MB RAM**, geringe CPU-Last).
Maßgeblich für die RAM-Untergrenze ist nicht die Postfachzahl, sondern der
**Build**: PowerShell + das ExchangeOnlineManagement-Modul brauchen dabei
kurzzeitig **~1,5 GB**. Deshalb sind **2 GB RAM überall die praktische
Untergrenze**.

| Umgebung | Postfächer / Aufkommen | RAM | vCPU | Disk | Beispiel |
|---|---|---|---|---|---|
| **Klein** | bis ~100, geringes Aufkommen | 2 GB | 2 | 32 GB | Azure `B2pls_v2` (x64: `B1ms`, 1 vCPU), Raspberry Pi 4/5 |
| **Mittel** | ~100–500 | 2–4 GB | 2 | 32–64 GB | Azure `B2pls_v2` (x64: `B2s`), kleiner Linux-Server |
| **Groß** | 500+, hohes Aufkommen | 4 GB | 2–4 | 64+ GB | + App-Pool (siehe Hinweis) |

- **Der begrenzende Faktor bei hohem Aufkommen ist nicht der Host, sondern die
  Graph-API-Drosselung.** Dagegen hilft der **App-Pool** (mehrere
  App-Registrierungen im Round-Robin), einzurichten im Setup-Assistenten — nicht
  mehr RAM.
- **Disk** wächst mit dem Audit-Log (SQLite) und den rotierenden Logdateien
  unter `data/`; bei hohem Aufkommen entsprechend großzügiger wählen.
- Läuft auf **x64 und ARM64** gleichermaßen (Azure-VM wie Raspberry Pi).

**Empfohlene Azure-Größe: `Standard_B2pls_v2`** (ARM64/Ampere, 2 vCPU, **4 GB**) —
deckt Build (~1,5 GB) und Laufzeit ab, ohne wie das oft voreingestellte
`B2ps_v2` (8 GB) zu überdimensionieren. Richtwert Gesamtkosten (Azure-Retail,
northeurope, ~730 h/Monat):

| Posten | Kosten |
|---|---|
| VM `B2pls_v2` (Linux, 24/7) | ~$27/Monat |
| OS-Disk 30 GB Standard SSD (E4) | ~$2,4/Monat |
| 1× statische Standard-Public-IP | ~$3,65/Monat |
| **Summe** | **≈ $33/Monat (~€31)** — mit 1-Jahres-Reservierung ~€22–24 |

- **ARM (Ampere) ist bei gleichem RAM ~15–20 % günstiger** als x64.
- Für sehr geringes Aufkommen genügt auch x64 `B1ms` (1 vCPU/2 GB, ~$16/Monat;
  Build ggf. mit Swap). Premium-SSD ist nicht nötig (kein hoher IOPS-Bedarf).
- Regionale Preise variieren ~10–15 % (swedencentral ist die günstigste
  EU-Region). Es genügt **eine** statische Public IP.

---

## Hub getrennt: wieder verbinden

Hast du unter *Einstellungen → Lizenz & Konto* die Anbindung entfernt, arbeitet dieses Gateway ohne den Hub weiter. Konto, Zahlungsmittel und Lizenz bleiben, vorhandene Zertifikate arbeiten weiter. So verbindest du es wieder:

1. Auf derselben Seite *Verbinden* klicken, mit der Mailadresse des bestehenden Kontos. Das Gateway zeigt einen Prüfcode.
2. In der Mail „Gateway verbinden: bitte bestätigen“ den Link öffnen und den Prüfcode eingeben.
3. Das Gateway holt sich den Zugang von selbst.

Dafür brauchst du keinen Support. Fassungen vor 1.17.78 zeigen noch keinen Prüfcode: Aktualisiere zuerst, sonst müssen wir die
Verbindung von Hand freigeben.

## Personalwechsel

**Jemand fängt an.** Lege das Postfach in Microsoft 365 an, warte, bis es unter *Postfächer* erscheint (*Aktualisieren*), und kreuze
*Aktiviert* an. Nimm es gleich in seine Gruppe auf, das geht schon vor der Signatur. Schalte die *Signatur* ein, sobald Exchange so
weit ist; das kann bis zu drei Stunden dauern, die Zeile zeigt es. Mit *Richtlinienergebnis* siehst du, was die Person bekommt.

**Jemand wechselt die Abteilung oder den Namen.** Name, Funktion und Telefon kommen aus Entra, ändere sie dort. Bei einer dynamischen
Gruppe folgt die Mitgliedschaft der Abteilung in Entra, bei einer statischen änderst du sie unter *Postfächer → Gruppen und Regeln*.
Ändert sich die Mailadresse, braucht das Postfach ein neues S/MIME-Zertifikat; das alte bleibt zum Öffnen älterer Mails.

**Jemand geht.** Nimm *Aktiviert* heraus, dann verarbeitet das Gateway die Post nicht mehr. In statischen Gruppen steht die Person
danach mit dem Vermerk „nicht mehr aktiviert“, bis du sie entfernst. Das S/MIME-Zertifikat behältst du, solange jemand verschlüsselte
Mails aus dem Postfach lesen muss; löschst du es samt Schlüssel, sind sie nicht mehr zu öffnen. Ein gekauftes Zertifikat kannst du bei
der Ausgabestelle sperren lassen. Mailprotokoll und Änderungsprotokoll laufen nach ihren Fristen von selbst aus.

## Server verloren: so kommst du zurück

1. **Neuen Server aufsetzen** wie bei der Installation (`docs/installation.md`), mit derselben Version wie im Backup. Sie steht
   im Backup in `README.txt` unter „Version“. Bei einem Stabil-Release holst du sie mit `bash stand-auschecken.sh release <Version>`,
   bei einer Beta mit `bash stand-auschecken.sh main <Version>`, danach `bash tools/abbild_holen.sh "$(cat VERSION)" beta`.
   Ist das Backup älter, nimm die jüngste Version, aber nie eine ältere als im Backup.
2. **TLS-Zertifikat zuerst.** Auf einem leeren Server öffnet sich erst der Assistent auf Port 80 (Installation, Schritt 3), die
   Weboberfläche folgt danach. Das Zertifikat steht in keinem Backup.
3. **Anmelden** mit dem Kennwort `admin`, auf einer VM aus der Azure-Vorlage mit dem Anfangskennwort aus dem Portal. Die
   Einrichtung verlangt zuerst ein neues Kennwort (Schritt 1). Setz ein beliebiges: Die Rücksicherung ersetzt es durch das Kennwort
   der alten Installation.
4. **Backup einspielen:** in der Einrichtung über „Du migrierst dieses Gateway auf einen neuen Server …“ → *Backup
   wiederherstellen*, oder unter *Einstellungen → Betrieb → Backup wiederherstellen*. Dort zeigt die Seite vorher Herkunft und
   Version des Backups und warnt, wenn etwas nicht passt. Eine Datei der automatischen Sicherung holst du vom Ziel und gibst ihr
   Kennwort ein. Danach neu starten und mit dem Kennwort der alten Installation anmelden.
5. **Automatische Sicherung neu einrichten** unter *Einstellungen → Betrieb → Automatische Sicherung*. Ihr Zugang und ihr
   Kennwort stehen in keinem Backup. War sie vorher an, nennt die Aufgabe „Automatische Sicherung prüfen“ das bisherige Ziel. Die
   Sicherungen der alten Installation bleiben dort liegen. Für das Ziel „Ordner“ hängst du Platte oder Freigabe wieder in den
   Container ein, wie auf dem alten Server.
6. Hat der Server eine neue öffentliche IP-Adresse, passe das DNS an und führe in der Einrichtung den Schritt für Connector und
   Regeln erneut aus. Prüfe die *Abnahme*.

Bis dahin stellt Exchange die Post zurück und versucht es weiter. Soll sie inzwischen ohne Signatur laufen, deaktiviere im Exchange
Admin Center die Transportregel des Gateways und schalte sie danach wieder ein.

Sicherst du den Host selbst statt über das Backup (`tar`, Sicherung der ganzen VM), nimm `<Programmordner>-daten/` dazu: Dort
liegen seit 1.20.0 `data/`, `certs/` und `templates/`, im Programmordner stehen nur Verweise.

## Zurück auf den Stand vor dem Update

Vor jedem Update sichert der Update-Dienst die Einstellungen und Daten des Gateways auf dem Host, im laufenden Betrieb, ohne
Auszeit. Die Sicherungen liegen neben dem Installationsordner in `<Ordner>-sicherung/` (nur root), etwa
`/opt/exo-gateway-sicherung/`. Es bleiben höchstens drei, keine älter als 30 Tage; die jüngste bleibt immer, auch wenn sie
älter ist. Sie enthalten auch zurückgehaltene Mails und Mails im Portal, behandle den Ordner entsprechend. *Update & Backup*
zeigt, wann zuletzt gesichert wurde. Kann der Dienst nicht sichern (zu wenig Platz, Ordner nicht beschreibbar, Datenbank länger
gesperrt), startet das Update nicht, und das Gateway läuft unverändert weiter.

Nicht in dieser Sicherung: das Mailprotokoll, die Zähler des Relays, Protokolldateien, Zwischenspeicher und der Notbetrieb. Das
Mailprotokoll steckt nur in der täglichen Sicherung (*Backup erstellen*).

Zurückspielen, auf dem Host als root:

```bash
cd /opt/exo-gateway
sudo python3 tools/vor_update_sicherung.py liste .
sudo python3 tools/vor_update_sicherung.py zurueckspielen . <datei aus der Liste>
```

Vorher steht da, von welcher Fassung auf welche es geht, von wann die Sicherung ist und was seither geändert wurde und verloren
geht. Erst nach `JA` geht es los. Dabei gilt:

- **Aus der Sicherung** kommen der Stand des Programms, die Einstellungen (ohne Geheimnisse), die Vorlagen, die Geräte des Relays
  und die Sende-Identitäten.
- **Von heute** kommt alles, was sich im Betrieb bewegt: zurückgehaltene Mails, Zertifikate und Schlüssel, Bestellungen, das
  Mailprotokoll, Zustimmungen. Auch die Geheimnisse in den Einstellungen bleiben auf dem heutigen Stand: ein seither erneuertes
  gilt weiter, ein seither gelöschtes kommt nicht wieder. `.env` und `docker-compose.override.yml` im Installationsordner
  bleiben, wie sie sind; in der Sicherung liegen sie nur zum Nachsehen.
- Hat das Update heutige Daten beschädigt, nimmst du einzelne Bereiche ausdrücklich aus der Sicherung, etwa
  `--aus-sicherung smime`. Was seither dort dazukam, geht dabei verloren, die Liste steht vor der Bestätigung. Für zurückgehaltene
  Mails und offene Bestellungen fragt das Werkzeug ein zweites Mal.
- Was sich vorab prüfen lässt (Platz, lesbare Einstellungen, derselbe Datenträger), prüft das Werkzeug, bevor es das Gateway
  anhält. Scheitert danach etwas, bevor umgeschaltet ist, startet es das Gateway unverändert wieder.
- Der heutige Bestand bleibt unter `*.vor-zurueck-<Zeit>` liegen. Bricht das Zurückspielen ab, geht es mit `--fortsetzen` weiter
  oder mit `--heute` ganz zurück auf heute, samt Programmstand und Abbild. Beide halten das Gateway zuerst an. Mit leeren
  Datenordnern startet das Gateway nie.
- Lief die ältere Fassung nach dem Zurückspielen schon an und hat Post angenommen, nimmt `--heute` deren Stand von
  zurückgehaltenen Mails, Portal, Bestellungen und Zertifikaten mit. Das Ergebnis nennt jeden übernommenen Bereich; der vorige
  heutige Stand davon liegt unter `*.ersetzt-<Zeit>`. Bricht `--heute` selbst ab, führt ein erneutes `--heute` es zu Ende.
- Mailprotokoll und Protokolle werden nur verschoben, nie gelöscht: Liegt etwas davon nach einem Abbruch noch im Stapel
  `.zurueck-<Zeit>` neben den Daten, bleibt der Stapel liegen, und das Ergebnis nennt, was darin ist.
- Während ein Update läuft, wartet das Zurückspielen, und umgekehrt. Danach startet das Werkzeug den Update-Dienst neu, damit er
  zur Fassung passt.

## Umstieg von CodeTwo oder Exclaimer

Übernimm das HTML unter *Signaturen → Vorlagen*. Unbekannte Platzhalter zählt die Seite einzeln auf. Die üblichen Entsprechungen:

| Angabe | CodeTwo | Hier |
|---|---|---|
| Vorname | `{First name}` | `{{ user.givenName }}` |
| Nachname | `{Last name}` | `{{ user.surname }}` |
| Anzeigename | `{Display name}` | `{{ user.displayName }}` |
| Funktion | `{Title}` | `{{ user.jobTitle }}` |
| Abteilung | `{Department}` | `{{ user.department }}` |
| Firma | `{Company}` | `{{ user.companyName }}` |
| Telefon | `{Phone}` | `{{ user.phone }}` |
| Mobil | `{Mobile}` | `{{ user.mobilePhone }}` |
| E-Mail | `{E-mail}` | `{{ user.mail }}` |
| Straße, PLZ, Ort | `{Street}`, `{Postal code}`, `{City}` | `{{ user.streetAddress }}`, `{{ user.postalCode }}`, `{{ user.city }}` |

Schalte die alte Lösung für die Pilotpostfächer ab, bevor du hier die Signatur einschaltest, sonst stehen zwei darunter.

## „Der Kunde kann unsere Mail nicht öffnen“

Sieh unter *Protokolle → Mails* nach, was mit der Mail geschah:

- **S/MIME verschlüsselt:** Der Kunde braucht sein eigenes Zertifikat samt Schlüssel auf genau dem Gerät, auf dem er liest. Oft hat er
  es erneuert oder liest am Handy. Lösche sein hinterlegtes Zertifikat unter *S/MIME → Verschlüsselungs-Zertifikate (Empfänger)*, dann geht die nächste Mail
  über das E-Mail-Portal, falls es eingeschaltet ist.
- **E-Mail-Portal:** Er hat eine Mail mit einem Link bekommen. Der Link gilt so lange, wie unter *Einstellungen → S/MIME* (Aufbewahrung, sichtbar bei eingeschaltetem E-Mail-Portal) eingestellt; der
  Zugangscode kommt an dieselbe Adresse. Ist er abgelaufen, sendet der Absender die Mail noch einmal.
- **S/MIME signiert:** Das ist keine Verschlüsselung. Zeigt sein Programm eine Warnung, vertraut es dem Aussteller nicht.

## Speicherplatz

Das Gateway beobachtet die Belegung des Datenvolumens (`data/`) und meldet sich, **bevor** die Platte
voll ist:

- **Prognose:** Aus dem Zuwachs der letzten sieben Tage rechnet es aus, wie viele Tage der freie Platz noch
  reicht. Reicht er weniger als **14 Tage**, erscheint oben in der Oberfläche ein Band, und die Verwaltung
  bekommt höchstens einmal am Tag eine Mail — auch wenn die Belegung noch niedrig ist. Die Entwarnung kommt
  erst bei mehr als 21 Tagen. Die Prognose braucht mindestens 48 Stunden Verlauf (Messpunkt alle 6 Stunden);
  danach steht sie auch in der Kachel „Speicherplatz“ der Übersicht.
- **Belegung:** Ab 75 % wird die Kachel orange, ab 90 % rot, mit Band und täglicher Mail. Unter 1 GiB freiem Platz
  nimmt das Gateway keine Post mehr an (der Absender stellt später erneut zu).
- **Was den Platz belegt:** Band und Mail nennen die größten Posten (täglich gemessen) und den passenden Regler.

| Was wächst | Wovon abhängig | Aufbewahrung / Regler |
|---|---|---|
| Mail-Protokoll (`mail_audit.db`) | Post je Tag; Richtwert etwa 1 KB je Mail, also rund 100 MB je Tag bei 100.000 Mails | Einstellungen → Betrieb → Protokollierung → „Log-Aufbewahrung (Tage)“; Krypto-/Fehlerereignisse getrennt über „Krypto/Fehler-Aufbewahrung (Tage)“ |
| Änderungsprotokoll (`aenderungen.db`) | Zahl der Änderungen; Richtwert unter 1 KB je Eintrag. Die Datei entsteht mit der ersten Änderung | Einstellungen → Betrieb → Änderungsprotokoll aufbewahren (Tage), Vorgabe 365 |
| Programmprotokoll (`logs/`) und Postfix-Protokoll (`mta/log`) | Protokollstufe und Post je Tag; die tägliche Aufschlüsselung zeigt den Wert deiner Installation | „Log-Aufbewahrung (Tage)“ |
| Notbetrieb-Kopie (`notbetrieb/`) | die **gesamte** Post der gespiegelten Postfächer (ein- und ausgehend, volle Größe) × Fenster in Tagen — meist der größte Posten, sobald der Notbetrieb eingeschaltet ist | Notbetrieb → Fenster „Mail (Tage zurück)“; die Seite rechnet den Bedarf vor dem Speichern aus |
| Zurückgehaltene Post (`held_mails/`) | nur bei Störungen; harte Grenze 2.000 Mails | zustellen oder löschen |
| Sicheres E-Mail-Portal (`portal/`) | Anzahl und Größe bereitgestellter Nachrichten | Einstellungen → S/MIME → Sicheres E-Mail-Portal → „Aufbewahrung (Tage)“ |
| Sicherungsdateien (`backup-tmp/`) | nur während einer Sicherung; liegengebliebene Dateien werden nach einer Stunde gelöscht | — |
| Docker-Images | jedes Update lädt ein neues Image; das Update-Skript entfernt danach nicht mehr benutzte (`docker image prune -f`) | — |

Die Beträge hängen vom Aufkommen deiner Installation ab; verlässlich sind nur die Messwerte der Aufschlüsselung
auf deinem Gateway, nicht die Richtwerte der Tabelle.

### Datenträger in Azure vergrößern

Der Ablauf folgt der Anleitung von Microsoft, *Expand virtual hard disks on a Linux VM*
(<https://learn.microsoft.com/azure/virtual-machines/linux/expand-disks>, Stand der Seite 06.11.2026). Prüfe vor dem Vorgehen
die Seite auf Änderungen.

1. **Sicherung:** Lege eine Momentaufnahme des OS-Datenträgers an (laut Microsoft: *„make a full backup copy of your
   VM or, at a minimum, take a snapshot of your OS disk“*) und erstelle zusätzlich unter **Einstellungen → Betrieb** eine
   Gateway-Sicherung.
2. **VM anhalten:** Für den OS-Datenträger ist das Vorgehen mit Freigabe der Rechenressourcen beschrieben:
   `az vm deallocate --resource-group <Gruppe> --name <VM>` (nicht `az vm stop`). Das Gateway ist währenddessen
   nicht erreichbar; Exchange stellt Post später erneut zu, wenn die Pause kurz bleibt.
3. **Datenträger vergrößern:** `az disk update --resource-group <Gruppe> --name <Datenträger> --size-gb <neue Größe>`
   (oder im Azure-Portal am Datenträger). Die Größe wird auf die nächste verfügbare Datenträgergröße aufgerundet;
   **verkleinern ist nicht möglich**. Der Datenträger darf höchstens 4.095 GiB groß sein.
4. **VM starten:** `az vm start --resource-group <Gruppe> --name <VM>`.
5. **Dateisystem erweitern:** Bei Ubuntu erweitert cloud-init laut Microsoft Partition und Dateisystem beim Neustart
   selbst; mit `df -Th` prüfst du das Ergebnis. Bei anderen Distributionen erweiterst du Partition und Dateisystem von
   Hand (zum Beispiel `growpart /dev/sda 4`, danach `xfs_growfs /` bzw. `resize2fs /dev/sda4`); die genauen Befehle je
   Distribution stehen auf der Seite von Microsoft.
6. **Prüfen:** Die Kachel „Speicherplatz“ der Übersicht zeigt den neuen Platz; Band und Prognose verschwinden, sobald die
   Prognose wieder über 21 Tage liegt.

Das Vergrößern im laufenden Betrieb (ohne Anhalten) beschreibt die Seite nur für Datenträger, nicht für den
OS-Datenträger.

## Debug-Aufzeichnung

*Einstellungen → Betrieb → Erweiterte Einstellungen → Diagnose* → Aufzeichnung (nur Admin-Rolle). Ab Werk aus. Ein Filter (mindestens Absender, Empfänger, Betreff oder Kopfzeile; alle gesetzten Felder müssen passen) und eine Dauer (Vorgabe 15 Minuten, höchstens 4 Stunden) starten sie; sie endet von selbst. Festgehalten wird die ganze Mail wie sie am Gateway ankam und das Ergebnis nach dem Gateway. Nur Arbeitsspeicher, nie auf der Platte oder im Backup; ein Neustart beendet die Aufzeichnung. Höchstens 20 Mails, je Fassung 256 KB, insgesamt 4 MB. Während sie läuft, zeigt das Gateway ein Banner; nach dem Ende ist der Puffer noch 15 Minuten ansehbar. Die Aufzeichnung enthält Mailinhalte: nur für eigene Testmails oder mit Wissen der Betroffenen einsetzen.

## Mail unberührt durchreichen (#nogw)

Steht `#nogw` im Betreff (Groß-/Kleinschreibung egal, nur als ganzes Wort), reicht das Gateway diese eine Mail unberührt weiter: keine Signatur, kein Banner, kein Disclaimer und keine S/MIME-Signierung. Das Kürzel wird vor dem Versand aus dem Betreff entfernt; auf Antworten wirkt es nicht. Verlangt eine Regel für die Mail eine Verschlüsselung (`#enc`, S/MIME-Regel „verschlüsseln“, Standardwahl „verschlüsseln“), gilt die Verschlüsselung: `#nogw` lässt dann nur Signatur, Banner und Disclaimer weg. Im Mailprotokoll erscheint die Aktion „durchgereicht wegen #nogw“ (ohne Betreff), im Tagesbericht die Zeile „Durchgereicht wegen #nogw“.

Alle Nutzer dürfen das Kürzel. Abschalten: Einstellung `NOGW_ERLAUBT` (Vorgabe `true`) in `settings.json` auf `false`; dann wird `#nogw` nicht erkannt und bleibt im Betreff stehen. Das Kürzel selbst ist fest.

## Web-UI

Erreichbar über HTTPS unter dem konfigurierten Hostnamen (**Port 443**) — in
Azure wie im Self-Hosting. Intern lauscht der Container auf Port 8080; Docker
bildet `443 → 8080` ab. Alle Einstellungen werden in der Oberfläche gepflegt
(die `data/settings.json` von Hand zu editieren ist nur für wenige, hier eigens genannte Schalter nötig).

| Seite | Funktion |
|---|---|
| **Übersicht** | Mail-Statistiken (Heute / Monat / Jahr), S/MIME-Zähler, Fehler, Zertifikatsablauf, System-Monitoring (RAM, Disk, Logs, In-Flight, Ø Verarbeitungszeit) |
| **Signaturen** | Signaturen im Baukasten oder als HTML/Plaintext bearbeiten, Banner & Disclaimer, Abwesenheitsvorlagen, Vorschau; Richtlinien/Gruppen-Zuweisung; Banner-Kampagnen |
| **Abwesenheit** | Wer gerade abwesend ist, Abwesenheit je Postfach setzen, Vorgaben für Ankündigungen (sichtbar, wenn die Funktion eingeschaltet ist) |
| **Postfächer** | Aktivierte Postfächer verwalten, nach Typ, Signatur und S/MIME filtern, EXO-Verteilerliste synchronisieren, Zertifikate für mehrere Postfächer auf einmal bestellen (Massenoperationen); Status je Postfach (Exchange, Verteilerliste, Graph-Zugriff, Abwesenheit, Signatur, S/MIME, ausgelieferte Fassung der Outlook-Add-ins) |
| **S/MIME** | Zertifikat-Import, Empfänger-Zertifikate, Azure-Key-Vault-Migration, CASTLE-ACME-Enrollment, Sicheres E-Mail-Portal |
| **SMTP-Relay** | Geräte im eigenen Netz (Drucker, Scanner) über das Gateway senden lassen — Geräteliste und Lernmodus |
| **Einstellungen** | Alle Konfigurationsoptionen, Test-Mail, Let's Encrypt, Modus & Funktionen, Entra-App, Lizenz & Konto, Update und Backup |
| **Protokolle** | Mailprotokoll, Warteschlange, technisches Protokoll, DMARC-Berichte, Änderungen |
| **Einstellungen → Einrichtung → Outlook Add-in** | Office-Add-in für Outlook (Signatur-Vorschau und -Auswahl im Verfassenfenster, Self-Service beim Lesen) und App-Paket für die linke Leiste von Outlook und Teams |
| **Einstellungen → Einrichtung** | Erstkonfigurationsassistent (App-Registrierung, Connector, IMAP-Zugriff, Anmeldung prüfen) |
| **Diagnose** | Mails aufzeichnen, Rohdaten der Postfachprüfung, ACME-Konto zurücksetzen; erreichbar unter *Einstellungen → Betrieb* mit „Erweiterte Einstellungen“ |

Die Oberfläche folgt der Systemeinstellung für **hellen und dunklen Modus** und ist auf Telefonbreite (ab 320 px) bedienbar.

### Outlook-Add-in und App bereitstellen

Beides lädst du einmal im Microsoft 365 Admin Center unter *Integrierte Apps* hoch. Die Schritte stehen unter *Einrichtung → Outlook-Add-in*.

- **Vorher die Admin-Rolle aktivieren** (mit PIM: Rolle aktivieren). Ohne aktive Rolle sind *Aktualisieren* und *Entfernen* ausgegraut.
- **Wartezeit einplanen:** Microsoft nennt 24 bis 72 Stunden, bis Add-in und App in Outlook erscheinen; Exchange verteilt Postfach für Postfach. Nach unserer Beobachtung (keine Aussage von Microsoft) erscheint das Add-in bei **neuen Nutzern** in der Regel sofort; die Wartezeit bis zu 72 Stunden trifft Nutzer, die es bei der Bereitstellung **schon gab**. In der Wartezeit nichts entfernen und neu hochladen.
- **Benutzerrollen für Add-ins müssen vorhanden sein.** Die Rollenzuweisungsrichtlinie der Nutzer (meist *Default Role Assignment Policy*) muss *My Custom Apps*, *My Marketplace Apps* und *My ReadWriteMailbox Apps* enthalten. Das ist Microsofts Vorgabe ([Doku](https://learn.microsoft.com/en-us/exchange/clients-and-mobile-in-exchange-online/add-ins-for-outlook/specify-who-can-install-and-manage-add-ins)). Fehlen sie, laufen die Add-ins nur bei Admins, denn eine Admin-Rolle hebt die Sperre auf. Normale Nutzer sehen in Outlook „Der Zugriff auf Add-Ins wurde von Ihrer Organisation eingeschränkt“, und das Verfassen-Add-in fügt nichts ein. Die App „Meine Abwesenheit & Signatur“ läuft trotzdem. Prüfen und anhaken: Exchange Admin Center → *Rollen → Benutzerrollen* → die Richtlinie → *Andere Rollen*.
- **Zum Testen eine frische Sitzung nehmen.** Eine schon offene Outlook-Sitzung (vor allem Outlook im Web) hält die Liste der Add-ins zwischengespeichert und bemerkt eine neue Bereitstellung nicht. Abmelden und neu anmelden, oder ein neues Browserprofil nehmen, bevor du an der Bereitstellung zweifelst. Nachweis, dass das Verfassen-Add-in läuft, ist die Zeile `Verfassen-Add-in: Signatur … geliefert` im Gateway-Protokoll. `Get-App` in Exchange Online zeigt Bereitstellungen über *Integrierte Apps* nicht an.
- **Gateway-Updates brauchen kein neues Hochladen.** Was im Bereich bzw. in der App angezeigt wird, liefert das Gateway live aus. Neu hochzuladen ist nur, wenn sich das Paket ändert (neuer Knopf, andere Links) — dann steigt die Versionsnummer, und *Aktualisieren* genügt.
- **Infoleiste beim Senden erscheint verzögert (Klassisches Outlook):** Bei der ersten neuen Mail nach dem Start von Outlook oder nach längerer Pause erscheint die Infoleiste einige Sekunden später; das ist der Start des Add-ins in Outlook, nicht das Gateway. Folgemails zeigen sie schneller.
- **Klassisches Outlook meldet „ADD-IN ERROR – This add-in could not be started“:** Outlook ganz beenden und neu starten. *Restart* im Fehlerfenster behebt das nicht: Outlook fragt das Gateway dabei gar nicht erst an, am Gateway ist deshalb nichts zu tun. Bis zum Neustart können die Knöpfe des Add-ins fehlen, auch *Verschlüsseln*. Wer eine Mail sofort geschützt senden muss, schreibt den Auslöser für Verschlüsselung (ab Werk `#enc`) in den Betreff.
- **Alte Fassung im Client (Add-in-Cache):** Seiten und Skripte der Add-ins liefert das Gateway mit `Cache-Control: no-store` aus. Nach einem Gateway-Update kommt die neue Fassung deshalb in Outlook im Web und im neuen Outlook ohne Eingriff an. Klassisches Outlook (Windows) behält die zuletzt geladene Fassung des Add-ins, solange es läuft: Änderungen wirken dort erst nach einem Neustart von Outlook. Den Cache leeren musst du nur, wenn ein Client nach einem neu hochgeladenen Paket noch die alte Fassung zeigt (alte Knöpfe, alte Version) oder ein Add-in nicht mehr lädt. Prüfe zuerst in Outlook im Web in einem privaten Fenster: Ist dort schon die neue Fassung, liegt es am lokalen Cache. Ist dort noch die alte, läuft die Verteilung noch (siehe Wartezeit oben).
  - **Klassisches Outlook (Windows):** Outlook ganz beenden, dann den Inhalt von `%LOCALAPPDATA%\Microsoft\Office\16.0\Wef\` löschen. Falls vorhanden, auch den Inhalt von `%LOCALAPPDATA%\Packages\Microsoft.Win32WebViewHost_cw5n1h2txyewy\AC\#!123\INetCache\` (ältere Builds mit Edge Legacy).

    ```powershell
    Get-Process OUTLOOK -ErrorAction SilentlyContinue | Stop-Process
    Remove-Item "$env:LOCALAPPDATA\Microsoft\Office\16.0\Wef\*" -Recurse -Force -ErrorAction SilentlyContinue
    ```
  - **Neues Outlook (Windows):** Outlook schließen, `olk.exe --devtools` starten, in den DevTools den Reiter *Network* öffnen, Rechtsklick in die Liste → *Clear browser cache*.
  - **Outlook im Web:** Strg+F5, oder ein privates Fenster.
  - **Outlook für Mac:** Outlook beenden, dann den Inhalt von `~/Library/Containers/com.Microsoft.OsfWebHost/Data/` und `~/Library/Containers/com.microsoft.Outlook/Data/Documents/wef` löschen. Fehlt der erste Ordner, stattdessen `~/Library/Containers/com.microsoft.Outlook/Data/Library/Application Support/Microsoft/Office/16.0/Wef/` und `…/Data/Library/Caches/`.
  - Unter Windows und auf dem Mac geht es auch mit `npx office-addin-cache clear` (braucht Node.js).
  - ⚠️ Den Ordner immer **ganz** leeren, nie einzelne Manifestdateien löschen. Sonst laden womöglich gar keine Add-ins mehr. Das Leeren betrifft alle Add-ins des Benutzers; sie laden beim nächsten Start neu. Quelle: [Microsoft, Clear the Office cache](https://learn.microsoft.com/office/dev/add-ins/testing/clear-cache).
- **Wo Nutzer die App finden:** in Outlook unter *Weitere Apps → Apps hinzufügen → Für Ihre Organisation erstellt → Öffnen*, in Teams ebenso im Store. Rechtsklick auf das Symbol in der Leiste → *Anheften*.
- **Bereich anheften:** Im Aufgabenbereich des Add-ins oben auf die Pinnadel klicken — er bleibt dann beim Wechsel der Mail offen bzw. öffnet sich bei der nächsten neuen Mail wieder (getrennt für Lesen und Verfassen). Ohne ausgewählte Mail steht der Knopf nur im klassischen Outlook bereit; in Outlook im Web und im neuen Outlook zeigt Microsoft Add-in-Knöpfe erst an einer ausgewählten Mail.
- **Teams:** Zeigt das Teams Admin Center danach noch die alte Version, dort *Neue Version hochladen*.
- **In Teams für alle anheften:** Teams Admin Center → *Teams-Apps → Einrichtungsrichtlinien* → *Global (organisationsweiter Standard)* → *Angeheftete Apps → Apps hinzufügen* → „Meine Abwesenheit & Signatur“ → *Hinzufügen*, Reihenfolge festlegen, *Speichern*. Für einzelne Gruppen geht dasselbe mit einer eigenen Richtlinie. Laut Microsoft dauert es einige Stunden, bis die Änderung wirkt ([Doku](https://learn.microsoft.com/microsoftteams/teams-app-setup-policies)).
- **In Outlook heftet jeder Nutzer selbst an:** Für die linke Leiste von Outlook gibt es keine zentrale Richtlinie, die Teams-Einrichtungsrichtlinie gilt dort nicht. Jeder Nutzer macht es einmal selbst:
  1. In der linken Leiste auf *Weitere Apps* klicken (das Kachelsymbol).
  2. Rechtsklick auf „Meine Abwesenheit & Signatur“.
  3. *Anheften* wählen.

  <img src="screenshots/outlook-app-anheften.png" width="400" alt="Outlook: Weitere Apps öffnen (1), Rechtsklick auf die App (2), Anheften (3)">

  **Klassisches Outlook ohne linke App-Leiste:** Auf manchen Clients zeigt das klassische Outlook gar keine linke App-Leiste, und unter *Datei → Optionen → Erweitert* fehlt die Option „Apps in Outlook anzeigen“. Dann gibt es nichts zum Anheften. Beobachtet auf Microsoft 365 Apps for Enterprise mit eingeschalteten verbundenen Erfahrungen, ohne Gruppenrichtlinie und ohne Registry-Eintrag zur App-Leiste. Abhilfe ist dieser Eintrag beim betroffenen Benutzer:

  ```powershell
  New-ItemProperty -Path 'HKCU:\Software\Microsoft\Office\16.0\Outlook\Preferences' `
      -Name 'EnableAppsInOutlook' -PropertyType DWord -Value 1 -Force
  ```

  Danach Outlook ganz beenden und neu starten. Die App-Leiste erscheint, und die Option „Apps in Outlook anzeigen“ ist da und aktiviert. Für viele Rechner lässt sich derselbe Wert per Intune oder Gruppenrichtlinie (Registry-Einstellung) verteilen.

- **Auf dem Handy (Outlook für iOS, gemessen; Android ist im Manifest vorgesehen, aber nicht getestet):** Die App „Meine Abwesenheit & Signatur“ steht unter *Apps*. Die Signatur fügt das Verfassen-Add-in bei einer neuen Mail selbst ein. Einen Add-in-Knopf beim Lesen gibt es auf dem Handy nicht, das Knopf-Add-in ist nur für Outlook unter Windows und im Web angelegt. Auf dem Handy übernimmt die App diese Aufgabe. Erscheint auf einem frisch eingerichteten Gerät nichts: Fragt Outlook nach dem Standardbrowser, zuerst diese Frage beantworten; die App erscheint mitunter erst danach. Sonst Outlook ganz beenden und neu öffnen.

  <p>
  <img src="screenshots/ios-apps.png" width="200" alt="Outlook iOS: die App unter Apps">
  <img src="screenshots/ios-self-abwesenheit.png" width="200" alt="Outlook iOS: eigene Abwesenheit mit Vorschau">
  <img src="screenshots/ios-self-signatur.png" width="200" alt="Outlook iOS: eigene Signatur mit Vorschau">
  <img src="screenshots/ios-verfassen.png" width="200" alt="Outlook iOS: neue Mail, Signatur automatisch eingefügt">
  </p>

---

## Volumes

| Pfad (Host) | Container | Inhalt |
|---|---|---|
| `./templates/` | `/app/templates/` | Signatur-Templates (wirken sofort) |
| `./certs/` | `/app/certs/` | TLS-Zertifikat (`cert.pem`, `key.pem`) |
| `./data/` | `/app/data/` | Einstellungen, S/MIME-Zertifikate, ACME-Daten |

Ab 1.20.0 sind `./templates`, `./certs` und `./data` im Programmordner Verweise
auf den Nachbarordner `<Programmordner>-daten/`, in den der Update-Dienst sie
einmalig verschiebt. Ein Update oder ein Wechsel auf eine ältere Fassung tauscht
damit nur das Programm. Die Sicherung unter *Update & Backup* ist davon nicht
betroffen. Sicherst du den Host selbst, nimm `<Programmordner>-daten/` dazu:
`tar` und die meisten Sicherungswerkzeuge folgen Verweisen nicht.

---

## Datenspeicherung & Aufbewahrung

Alle Daten bleiben im eigenen Tenant bzw. auf dem eigenen Host — nichts läuft
über eine fremde Cloud. Gespeichert wird (alles unter `./data/`, SQLite):

| Was | Inhalt | Aufbewahrung |
|---|---|---|
| **Audit-Log** | Absender, Empfänger, **Betreffzeile**, Message-ID, Aktion, Zeit — **keine** Mailinhalte | `NACHWEIS_RETENTION_DAYS` (Vorgabe **90 Tage**); Zeilen zu S/MIME, Fehlern und Warteschlange `KRYPTO_LOG_RETENTION_DAYS` (Vorgabe **730 Tage**), danach automatisch gelöscht |
| **Betriebsprotokoll** | technische Logzeilen, je Tag eine Datei | `LOG_RETENTION_DAYS` (Vorgabe **30 Tage**) |
| **Änderungsprotokoll** | wer wann was geändert hat: Konto, IP-Adresse, alter und neuer Wert, Anmeldungen | `AENDERUNGEN_RETENTION_DAYS` (Vorgabe **365 Tage**) |
| **Wartende Mails** *(bei Störung oder Wartung)* | vollständige Mail mit Inhalt in `data/held_mails/` | bis sie zugestellt oder gelöscht ist |
| **Sicheres E-Mail-Portal** *(nur wenn genutzt)* | Nachrichteninhalte und Antworten **AES-256-GCM-verschlüsselt**; der Schlüssel liegt im Link-Fragment, nicht in der Datenbank | `SECURE_PORTAL_RETENTION_DAYS` (Vorgabe **30 Tage**), täglicher Cleanup |
| **Stand des Add-in-Codes** *(nur wenn genutzt)* | je Postfach und Outlook-Art: Fassung, Zeitpunkt und IP-Adresse der letzten Meldung | 14 Tage |
| **SMTP-Relay** *(nur wenn genutzt)* | IP-Adressen der Geräteliste und abgewiesener Quellen samt Absender/Ziel — für die Betriebsübersicht | bis zur manuellen Entfernung |
| **Notbetrieb-Kopie** *(nur wenn genutzt)* | Mails, Kontakte, Termine der gespiegelten Postfächer in `data/notbetrieb/`, nur verschlüsselt (SQLCipher, AES-256-GCM je Mail); der Schlüssel liegt nie auf der Platte und ist nicht im Backup | Fenster in Tagen (Seite *Notbetrieb*) |

**Plattenverschlüsselung am Host:** Die Verschlüsselung der Notbetrieb-Kopie schützt Dateien, die das Gateway
schreibt. Alte Fassungen legten die Kopie im Klartext ab; das Gateway verschlüsselt solche Reste, sobald die Kopie
entsperrt ist, und meldet sie bis dahin als Aufgabe. Auf dem Datenträger können dabei Blöcke der früheren
Klartext-Dateien zurückbleiben, bis das Dateisystem sie überschreibt. Gegen ein gestohlenes Abbild oder einen
Datenträger schützt das nur zusammen mit der **Verschlüsselung des Host-Datenträgers** (z. B. BitLocker, LUKS oder
Azure Disk Encryption). Schalte sie am Host ein.

Die Aufbewahrungsfristen sind in **Einstellungen** änderbar. Ein Backup
(*Einstellungen → Betrieb*) enthält `templates/` und fast alles aus `data/`: Einstellungen,
private S/MIME-Schlüssel, Audit-Log, Änderungsprotokoll, wartende Mails und Portal-Daten. Bewahre es
entsprechend geschützt auf und vergib ein Passwort. Nicht enthalten sind Logdateien, das TLS-Zertifikat und die
Kopie des Ausfallschutzes; die genaue Liste zeigt die Seite.

---

## Architektur

Ein Container, mehrere Bausteine (Code unter `app/`, Web-Routen unter
`app/webui/routen/`):

- **SMTP-Listener** (Port 25) nimmt die von Exchange ausgeleitete Post an, prüft
  Schleifen-Header und Quelle (inkl. SMTP-Relay-Geräteliste) und übergibt sie
  der Verarbeitung.
- **Verarbeitung** schlägt Absenderdaten per Graph nach, rendert die Signatur
  (Jinja2 bzw. Baukasten), verarbeitet HTML/Plaintext/TNEF, wendet
  Richtlinien/Gruppen an und signiert/verschlüsselt optional per S/MIME.
- **Reinject** gibt die fertige Mail zurück an Exchange — je nach Modus über
  Graph `sendMail`, IMAP APPEND oder SMTP (Smarthost bzw. Port 587 für von
  Exchange aufgeteilte Sendungen).
- **Web-UI** (FastAPI) für Einrichtung, Signaturen/Baukasten, Postfächer,
  S/MIME, SMTP-Relay, Dashboard und Protokolle.
- **S/MIME-Lebenszyklus** über ACME (CASTLE, RFC 8823), Zertifikatsablage
  (lokal oder Azure Key Vault) und Empfänger-Zertifikat-Harvesting; sicheres
  E-Mail-Portal für Empfänger ohne Zertifikat.
- **Zeitplaner** für tägliche Prüfungen (Zertifikatsablauf, Benachrichtigungen,
  Postfach-Gesundheit).

Alle veränderlichen Zustände liegen unter `data/` (Einstellungen, Zertifikate,
ACME-Daten, Audit-Log) und `templates/` (Signaturvorlagen), ab 1.20.0 im
Nachbarordner `<Programmordner>-daten/` (siehe *Volumes*).
