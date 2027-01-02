# Installation

[README](../README.md) · [Funktionen](funktionen.md) · [Installation](installation.md) · [Betrieb](betrieb.md)

## Voraussetzungen

- Ein Host mit Docker und Docker Compose
- Microsoft 365 / Exchange Online Tenant
- Für die Einrichtung einmal ein Konto mit der Rolle **Globaler Administrator** (bei PIM vorher aktivieren)
- Ein öffentlicher DNS-Name für das Gateway, der auf seine öffentliche Adresse zeigt
- Eingehend erreichbar: Port 25 von Exchange Online (ohne Source-NAT), Port 443 für Oberfläche und Add-ins, Port 80 nur für
  Let's Encrypt über HTTP
- Ausgehend Port 443, dazu Port 25 nur im Modus „SMTP Port 25“ (in Azure gesperrt, dort Graph++)

Die App-Registrierung des Gateways legst du **nicht** von Hand an: Das erledigt
der Einrichtungsassistent samt Admin-Zustimmung (siehe [Schnellstart](#schnellstart)).
Von Hand registrierst du nur die kleine Anmelde-App ([Abschnitt 5](#5-anmelde-app-einmalig-von-hand-anlegen)). Die folgende
Tabelle dient zur Information, welche **Application Permissions** der Assistent
für die Gateway-App beantragt:

| Permission | Pflicht | Zweck |
|---|---|---|
| `User.Read.All` | ✓ | Benutzerdaten (Signaturfelder) per Graph lesen |
| `Mail.Send` | ✓ | Mails über Graph API senden (Re-inject + ACME) |
| `Mail.ReadWrite` | ✓* | Gesendete Elemente patchen; schließt `Mail.Read` ein |
| `MailboxSettings.ReadWrite` | Abwesenheit | Zentrale Abwesenheitsnotiz setzen |
| `Calendars.Read` | Abwesenheit, Notbetrieb, abschaltbar | Abwesenheit aus dem Kalender, Ankündigung, Kalender im Notbetrieb; entfällt mit *Kalender der Postfächer lesen: aus* |
| `Contacts.Read` | Notbetrieb (optional) | Persönliche Kontakte im Notfall-Webmail; nur mit eingeschaltetem Notbetrieb |
| `AppCatalog.Read.All` | Teams-App (optional) | Fassung der Teams-App im Katalog prüfen; nur mit *Teams-App ist bereitgestellt* |
| `Group-Conversation.Read.All` | DMARC-Berichte (optional) | Sammelberichte aus einer Microsoft-365-Gruppe lesen; nur, wenn unter *Protokolle → DMARC* eine Gruppe eingetragen ist (ein Postfach braucht es nicht). Ist die Postfach-Eingrenzung (ApplicationAccessPolicy) aktiv, erhält diese Rolle nicht die Gateway-App, sondern eine eigene App „… - DMARC-Leser“, die nur diese eine Rolle hat; „Fehlende Berechtigungen erteilen“ legt sie an und löscht sie wieder, wenn sie nicht mehr gebraucht wird |
| `Exchange.ManageAsApp` | ✓ | EXO PowerShell (Connector/DG-Setup via Wizard) |
| `IMAP.AccessAsApp` | IMAP-Modus | IMAP APPEND in Empfänger-Postfächer (kein Draft) |
| `SMTP.SendAsApp` | Port 587 (optional) | SMTP-Einlieferung als Absender für bifurkierte Mails (gemischte interne/externe Empfänger, nur in Graph++) |

*\* Schließt `Mail.Read` ein (für CASTLE ACME Mailbox-Polling benötigt).*

Dazu kommt eine **Verzeichnisrolle** für den Dienstprinzipal der App:
**Exchange-Administrator**. Der Einrichtungsassistent weist sie beim Anlegen
der App zu. `Exchange.ManageAsApp` allein genügt nicht: Für App-only-Zugriff auf
Exchange-Online-PowerShell braucht die App zusätzlich eine Entra-Rolle, und
deren Rechte gelten in der Sitzung
([Microsoft Learn: App-only authentication, Step 5](https://learn.microsoft.com/en-us/powershell/exchange/app-only-auth-powershell-v2#step-5-assign-role-permissions-to-the-application)).

| Wofür | Wann |
|---|---|
| Connector, Transportregeln, Remote-Domäne, Verteilerliste anlegen | Einrichtung |
| Mitglieder der Verteilerliste pflegen, Transportregel je nach Mitgliederzahl ein- und ausschalten | bei jedem Speichern unter *Postfächer* |
| Postfächer und E-Mail-Benutzer lesen, Regeln und Connector prüfen | laufend (Zwischenspeicher, Abnahme, Wächter) |

**Entziehen nach der Einrichtung geht nicht:** Ohne die Rolle scheitern das
Speichern unter *Postfächer* und die laufenden Prüfungen. Microsoft nennt als
engere Wege eine schmalere Rolle (etwa *Exchange Recipient Administrator*) oder
eine eigene Rollengruppe für den Dienstprinzipal. Beide decken die
Transportregeln nicht ohne Weiteres ab und sind mit dem Gateway **nicht
erprobt**.

---

## Schnellstart

### Unterstützte Architekturen — x86-64 (amd64) und ARM64

Das Image baut **nativ auf `linux/amd64` (x86-64) und `linux/arm64`** — ein
Selbsthosting läuft also gleichermaßen auf einem gewöhnlichen x64-Server/-VM
wie auf einem Raspberry Pi. Es ist nichts zu konfigurieren:
`docker compose up -d --build` erkennt die Host-Architektur und baut das
passende Image (Base-Image, PowerShell und alle Python-Abhängigkeiten sind
Multi-Arch).

> **Nativ auf der Ziel-Architektur bauen.** Das Image **nicht** per QEMU-
> Emulation cross-bauen (z.B. `docker buildx --platform linux/amd64` auf einem
> ARM-Host): Der Build installiert das PowerShell-Modul
> `ExchangeOnlineManagement`, das .NET ausführt — und .NET bricht unter
> QEMU-User-Emulation ab (SIGABRT / Exit 134). Das ist eine Emulations-Grenze,
> **kein** Architektur-Problem. Für x64 auf einer echten x64-Maschine bauen,
> für ARM auf ARM.

### 1. Repository klonen

```bash
git clone https://github.com/azitc-ac/EXO-Signature-Gateway.git
cd EXO-Signature-Gateway
bash stand-auschecken.sh release
```

`stand-auschecken.sh release` wechselt auf das jüngste Stabil-Release (Kanal
*Stabil*, die Vorgabe neuer Installationen). Ohne diese Zeile bleibt der Klon auf
dem Entwicklungsstand, den kein Release freigegeben hat. Die Azure-Vorlage
ruft dasselbe Skript auf.

### 2. Starten

Die Bind-Mounts `data/` und `certs/` müssen dem Container-Benutzer (UID 1000)
gehören — sonst bricht der erste Start mit `PermissionError` ab, weil Docker
fehlende Ordner als root anlegt:

```bash
mkdir -p data certs
sudo chown -R 1000:1000 data certs templates
docker compose up -d --build
sudo bash install-update-watcher.sh
```

`install-update-watcher.sh` richtet den Update-Dienst (systemd) ein. Ohne ihn
bleibt der Knopf „Jetzt aktualisieren“ unter *Einstellungen → Betrieb* wirkungslos. Die
Azure-Vorlage installiert ihn von selbst.

`--build` baut das Image lokal und vermeidet die „pull access denied"-Warnung beim ersten Start.

**Fertiges Abbild statt Selbstbau.** Zu jedem Stabil-Release und zum aktuellen Beta-Stand gibt es das Abbild fertig auf ghcr.io
(`linux/amd64` und `linux/arm64`, Gateway und Direktversand-Postfix). Es wird nur nach Digest gezogen, und der
Digest steht in `IMAGE-DIGESTS`, signiert mit demselben Schlüssel wie das Download-Archiv. Statt des Baus:

```bash
bash tools/abbild_holen.sh "$(cat VERSION)" && docker compose up -d --no-build || docker compose up -d --build
```

Für den Beta-Stand hängst du `beta` an: `bash tools/abbild_holen.sh "$(cat VERSION)" beta`.

Fehlt das Abbild (kein Netz, Signatur ungültig, andere Version), baut der zweite Teil lokal. Der
Update-Dienst geht genauso vor.

### 3. First-Run — TLS-Zertifikat einrichten

Beim allerersten Start existiert noch kein TLS-Zertifikat. Das Gateway startet dafür
einen minimalen Setup-Wizard auf **Port 80 (HTTP)** — erreichbar direkt per IP, ein
DNS-Name muss dafür noch nicht gesetzt sein:

```
http://<öffentliche-IP>
```

Der Wizard bietet drei Wege zum Zertifikat:

- **Let's Encrypt HTTP-01** (Standard): Let's Encrypt ruft zur Prüfung Port 80 **von
  außen** auf. Voraussetzung: Der DNS-Name zeigt bereits auf diese IP **und** Port 80
  ist aus dem Internet erreichbar.
- **Let's Encrypt DNS-01**: Prüfung über einen TXT-Record, **ohne** eingehenden Port —
  für NAT/rein interne Hosts. Hier setzt du den Record von Hand; ⚠️ die Erneuerung
  ~alle 90 Tage dann ebenso. Mit einem DNS-Provider (IONOS, Azure DNS)
  erledigt das Gateway Ausstellen und Erneuern selbst — einzurichten danach in der
  Weboberfläche unter *Einrichtung → TLS-Zertifikat → Let's Encrypt über DNS-01*.
- **PFX-Import**: eigenes Zertifikat hochladen (auch Wildcard). Ein Zertifikat der internen CA reicht nur für die Oberfläche im
  eigenen Netz: Exchange Online prüft das Zertifikat am Outbound-Connector.

Jeder Weg verlangt das Kennwort der Weboberfläche: `admin`, auf einer VM aus der
Azure-Vorlage das Anfangskennwort aus dem Portal. Einen Benutzernamen gibt es
nicht. Ohne sie ändert die Seite nichts. Die Seite läuft noch ohne TLS, das
Kennwort geht hier also unverschlüsselt über das Netz; ändere es im ersten Schritt
des Setup-Wizards.

Hostname (`sig.example.com`) und — bei Let's Encrypt — die ACME-E-Mail eintragen, Weg
wählen, Zertifikat beziehen. Hinweise für NAT/rein interne Hosts im Abschnitt
**Betrieb on-prem**.

Nach Erfolg startet das Gateway von selbst neu und ist kurz darauf per HTTPS
erreichbar.

### 4. HTTPS-Setup-Wizard

Ab jetzt ist die Web-UI über HTTPS erreichbar:

```
https://sig.example.com
```

> **Standard-Login:** Kennwort `admin` (ohne Benutzernamen), auch auf VMs aus
> `azure-vm-setup.ps1`. Solange es gilt, lässt die Weboberfläche damit nur eines
> zu: im ersten Schritt des Setup-Wizards ein eigenes Kennwort setzen (seit
> v1.10.113). Jede andere Seite führt dorthin zurück. Auf einer VM aus der Azure-Vorlage (Knopf oben, Marketplace)
> gilt stattdessen das Anfangskennwort, das du im Portal vergeben hast.

Der Setup-Wizard führt durch die Erstkonfiguration:

- Eine kleine Anmelde-App legst du einmal von Hand an (Abschnitt 5). Mit ihr
  meldest du dich mit einem Konto an, das **Globaler Administrator** ist.
- Den Gateway-Namen setzt du vorher: Er steht in den Namen der Exchange-Objekte und wird später nicht umbenannt.
- Die App-Registrierung des Gateways samt Admin-Zustimmung legt der Assistent selbst an.
- Connector, Transportregel und Verteilerliste legst du mit **Exchange einrichten** an, mit S/MIME danach auch
  **S/MIME Transport-Regeln einrichten**.
- Im Modus Graph++: **IMAP-Zugriff einrichten**. Ohne ihn kommen entschlüsselte Mails als Entwurf an.
- Zuletzt unter *Postfächer* die ersten Postfächer **Aktiviert** ankreuzen und speichern, bis zu 3 Stunden warten, dann **Signatur**
  ankreuzen und speichern ([Einzelheiten](betrieb.md#postfächer-einschalten-erst-aktiviert-dann-signatur-und-smime)).

### 5. Anmelde-App einmalig von Hand anlegen

Für die Anmeldung im Assistenten braucht das Gateway eine eigene, kleine
App-Registrierung (im Assistenten „Bootstrap-App“). Sie bekommt keine
Anwendungsrechte und handelt nur mit deinen, solange du angemeldet bist. Sie dient dazu, dass du dich als Administrator anmeldest und dem
Gateway erlaubst, seine eigentliche App-Registrierung anzulegen. Microsofts
eigene öffentliche Apps lassen die Rückadresse des Gateways nicht zu, deshalb
geht das nicht ohne diesen Schritt.

Der Assistent zeigt dieselben Schritte unter *Einrichtung →
„Entra-Login“, Teil 1 · Bootstrap-App* und dort auch die Rückadressen zum
Kopieren:

<img src="screenshots/entra-login-schritt4.png" width="700" alt="Assistent, Entra-Login: Anleitung zur Anmelde-App mit Rückadresse zum Kopieren und Feld für die Client-ID">

1. Entra Admin Center öffnen → *Anwendungen → App-Registrierungen*.
2. **Neue Registrierung**.
3. Name, z. B. „EXO Signature Gateway Login“.
4. Kontotyp: **Nur ein Mandant** (ältere Ansicht: *Nur Konten in diesem
   Organisationsverzeichnis*, englisch *Single tenant*).
5. Umleitungs-URI: Plattform **Öffentlicher Client/nativ (mobil und Desktop)**,
   Adresse exakt `https://<dein-hostname>/auth/callback` (kein Port, kein `/`
   am Ende, sonst `AADSTS50011`). Danach unter *Authentifizierung* zusätzlich
   `http://localhost:8080/auth/callback` eintragen. Das ist der Notausgang
   *Per Localhost anmelden (Copy-Paste)* im Assistenten: Die Anmeldung endet dann
   auf einer Seite, die nicht lädt, und du kopierst die Adresse aus der
   Adressleiste zurück in den Assistenten.
6. **Registrieren**.
7. *Authentifizierung* (neuere Ansicht: *Authentication (Preview)* →
   Registerkarte *Einstellungen*) → **Öffentliche Clientflows zulassen**
   einschalten (*Ja* bzw. *Aktiviert*), speichern. Das wird beim Anlegen nicht zuverlässig von selbst gesetzt.
8. *Übersicht* → **Anwendungs-ID (Client-ID)** kopieren, im Assistenten
   einfügen, **Client-ID speichern**.

Warum „Öffentlicher Client“ und nicht „Web“ oder „SPA“: „Web“ verlangt für den
Austausch des Codes immer ein Client-Secret (`AADSTS7000218`), „SPA“ einen
Austausch aus dem Browser (`AADSTS9002327`). Nur diese Plattform erlaubt PKCE
ohne Secret mit Austausch auf dem Server.

Danach schaltet der Assistent *Als Entra-Administrator anmelden* frei. Du brauchst
dafür die Rolle **Globaler Administrator**, bei PIM vorher aktiviert. Anwendungs-
oder Exchange-Administrator genügt nicht: Der Assistent prüft die Rolle nach der
Anmeldung und ändert ohne sie nichts. Gebraucht wird sie nur bei der Einrichtung
und bei „Erneut anmelden“, nicht im täglichen Betrieb.

Nach der Anmeldung legt der Assistent die App-Registrierung selbst an. Connector, Transportregel und Verteilerliste folgen mit dem Knopf **Exchange einrichten**.

Bei dieser Anmeldung fragt Microsoft deine Zustimmung zu folgenden
**delegierten** Rechten ab. Sie gelten nur zusammen mit deinem Konto und nur so
weit, wie deine eigene Rolle reicht. Der Assistent zeigt dieselbe Liste (ab
v1.15.2) im Abschnitt *Als Entra-Administrator anmelden* unter
*Welche Rechte fragt die Anmeldung an?*

| Recht | wofür |
|---|---|
| `Application.ReadWrite.All` | die App-Registrierung des Gateways anlegen und pflegen (Rechte, Zertifikat, Rückadressen) |
| `AppRoleAssignment.ReadWrite.All` | der Gateway-App ihre Anwendungsrechte erteilen (Administratorzustimmung) |
| `Directory.ReadWrite.All` | Verzeichnis lesen und schreiben (Organisation, Dienstprinzipale) |
| `RoleManagement.ReadWrite.Directory` | der Gateway-App Verzeichnisrollen zuweisen (Exchange-Administrator für die Exchange-Verwaltung, auf Azure Globaler Leser für die verwaltete Identität) |
| `offline_access` | die Anmeldung während der Einrichtung aufrechterhalten |

---

## Betrieb auf Azure (kein ausgehender Port 25)

> ⚠️ **Auf einer Azure-VM im Einrichtungsassistenten (Schritt „Modus &
> Funktionen“) Graph++ wählen, nicht die Vorgabe „SMTP Port 25“.** Azure sperrt
> ausgehende Verbindungen auf Port 25 für VMs in allen Abonnementarten außer
> Enterprise Agreement und Microsoft Customer Agreement for Enterprise
> ([Microsoft Learn: Troubleshoot outbound SMTP connectivity](https://learn.microsoft.com/en-us/troubleshoot/azure/virtual-network/troubleshoot-outbound-smtp-connectivity)).
> Mit „SMTP Port 25“ kann das Gateway bearbeitete Post dann nicht an Exchange
> zurückgeben: Sie bleibt in der Warteschlange. Der Assistent erkennt Azure
> derzeit nicht von selbst und wählt „SMTP Port 25“ vor.

Für den Azure-Betrieb `REINJECT_MODE=graph` (Graph-only) oder `graph_plus` (Graph++) wählen (die Vorgabe `smtp` braucht ausgehenden Port 25, den Azure-VMs sperren). Beide Azure-Modi benötigen nur ausgehend Port 443 (HTTPS); Graph++ ergänzt dies um IMAPS Port 993 für einen speziellen Anwendungsfall (siehe unten).

### Azure VM anlegen (Vorlage im Portal)

Das Gateway steht als kostenloses Angebot im Azure Marketplace:
[Im Azure-Portal bereitstellen](https://portal.azure.com/#create/azitc.exo-signature-gatewaygateway-vm) · [Angebot im Azure Marketplace](https://marketplace.microsoft.com/en-us/product/azure-application/azitc.exo-signature-gateway?tab=Overview).
Azure berechnet nur VM, IP-Adresse und Speicher; die Lizenz des Gateways ist davon
getrennt ([LICENSE.md](../LICENSE.md)).

Dieselbe Vorlage startest du auch direkt aus diesem Repository:

[![Deploy to Azure](https://aka.ms/deploytoazurebutton)](https://portal.azure.com/#create/Microsoft.Template/uri/https%3A%2F%2Fraw.githubusercontent.com%2Fazitc-ac%2FEXO-Signature-Gateway%2Fmain%2Fdeploy%2Fazure%2Fazuredeploy.json/createUIDefinitionUri/https%3A%2F%2Fraw.githubusercontent.com%2Fazitc-ac%2FEXO-Signature-Gateway%2Fmain%2Fdeploy%2Fazure%2FcreateUiDefinition.json)

Beide Wege öffnen denselben Assistenten mit der Vorlage `deploy/azure/azuredeploy.json`. Du
wählst Abo, Ressourcengruppe und Region, gibst einen SSH-Schlüssel an und
trägst ein Anfangskennwort für die Weboberfläche ein. Als SSH-Schlüssel nimmst du
einen vorhandenen öffentlichen Schlüssel, einen in Azure gespeicherten, oder du
lässt das Portal ein neues Paar generieren; den privaten Schlüssel lädst du dann
beim Erstellen herunter. Er wird nur für die Wartung per SSH gebraucht. Das Kennwort
geht verschlüsselt an die VM (Custom-Script-Erweiterung) und gilt für die
lokale Anmeldung der Weboberfläche; das Gateway startet erst, wenn es
angekommen ist. Eine VM aus der Vorlage ist also nie mit dem Kennwort `admin`
erreichbar. Die Vorlage legt an:

- eine Debian-13-VM, Vorgabe `Standard_B2pls_v2` (ARM64, 2 vCPU, 4 GB), wahlweise eine x64-Größe.
  In der Größenauswahl sind Größen, die in deinem Abo und deiner Region nicht verfügbar sind, mit einem Hinweis (i) gekennzeichnet.
  Bricht die Bereitstellung mit `SkuNotAvailable` ab, ist die gewählte Größe in
  dieser Region für dein Abo gerade nicht zu haben: Wähle eine andere Größe aus
  der Liste oder eine andere Region, zum Beispiel *North Europe*. Welche Größen
  wo verfügbar sind, legt Azure je Abo und Region fest und ändert es auch.
  Meldet Azure „region currently not accepting new customers“, nimmt die Region für dein Abo keine neuen
  Ressourcen an; wähle auch dann eine andere Region. Steht das Kontingent der Größenfamilie in der Region auf 0
  (Fehler `QuotaExceeded`, bei den ARM-Größen `Standard_B2pls_v2` und `Standard_B2ps_v2` die Familie *Bpsv2*), beantrage im
  Portal eine Kontingenterhöhung oder wähle eine x64-Größe aus der Liste.
- eine statische öffentliche IP,
- eine Netzwerk-Sicherheitsgruppe mit 22, 80, 443, 25 und 587 eingehend (SSH auf Wunsch nur von deiner IP, Feld *SSH erlaubt von*),
- ein eigenes virtuelles Netz.

Beim ersten Start installiert cloud-init Docker, holt das Gateway aus GitHub, baut
es und richtet den Update-Dienst ein. Das dauert nach dem Anlegen noch einige
Minuten. Unter *Ausgaben* der Bereitstellung stehen IP-Adresse und
Einrichtungsadresse. Lege jetzt im DNS den A-Eintrag für den Hostnamen auf diese IP an, dann geht es mit Schritt 3 des Schnellstarts weiter
(`http://<IP>`).

### Azure VM anlegen (PowerShell-Skript)

Das mitgelieferte Skript `azure-vm-setup.ps1` legt dieselbe VM von der Kommandozeile
an (Debian 13, arm64, `Standard_B2pls_v2`, statische IP, Firewall) und installiert
Docker + das Gateway. Es benutzt dieselbe cloud-init-Konfiguration wie die Vorlage
(`deploy/azure/cloud-init.yaml`):

```powershell
.\azure-vm-setup.ps1 `
    -Location "northeurope" `
    -ResourceGroup "exo-gateway-rg" `
    -SshPublicKeyFile "~/.ssh/id_rsa.pub" `
    -RepoUrl "https://github.com/azitc-ac/EXO-Signature-Gateway.git"
```

Nach Abschluss zeigt das Skript die öffentliche IP und die nächsten Schritte (DNS setzen,
Setup-Wizard aufrufen).

**Wann wird IMAP APPEND benötigt?**  
Nur in einem spezifischen Fall: Ein externer Absender schickt eine S/MIME-verschlüsselte Mail an einen internen Empfänger. Der Gateway entschlüsselt sie und muss das Ergebnis direkt ins Postfach des Empfängers legen. Die Graph API (`POST /mailFolders/inbox/messages`) setzt dabei das `MSGFLAG_UNSENT`-Flag — Outlook zeigt die Mail als Entwurf mit Senden-Knopf. IMAP APPEND setzt dieses Flag nicht; die Nachricht landet als echte empfangene Mail. **Ausgehende Mails** (Signatur-Injektion) und alle Mails von Absendern im eigenen Tenant laufen in Graph++ über Graph API sendMail und damit über den normalen Exchange-Zustellweg (Abwesenheitsnotiz, Posteingangsregeln).

**Abwesenheitsnotiz und Posteingangsregeln:** IMAP APPEND legt die Nachricht nur ab, es ist kein Zustellweg — Exchange schickt dafür keine Abwesenheitsnotiz. Das Gateway übernimmt das selbst (seit v1.9.144): Es liest die Abwesenheitseinstellung des Empfängers und antwortet nach Exchanges Regeln (interner/externer Text, „nur Kontakte“, einmal je Absender, keine Antwort auf automatisch erzeugte Post). Die Antwort liegt danach in den *Gesendeten Elementen* des Empfängers. **Bekannte Grenze:** Posteingangsregeln laufen für diese Mails nicht. Graph kann nicht im Namen einer externen Adresse senden, deshalb gibt es ohne ausgehenden Port 25 keinen echten Zustellweg.

### Voraussetzungen für Graph++ (`graph_plus`)

Zusätzlich zu den Standard-Berechtigungen:

1. `IMAP.AccessAsApp` erteilt der Schritt „Entra-Login“ selbst, wenn Graph++ vorher gewählt ist. Stellst du später um: in der Einrichtung beim Schritt „Entra App-Registrierung“ **Fehlende Berechtigungen erteilen**.
2. **Setup-Wizard** → Schritt "IMAP-Zugriff einrichten" (registriert Service Principal in EXO + setzt `FullAccess` **nur auf die aktiven Postfächer** — die in `MAILBOX_CONFIG` aktivierten, nicht tenantweit auf alle; Least Privilege). Weitere Postfächer erhalten den Zugriff beim Speichern auf der Seite *Postfächer*.

---

## Betrieb on-prem (Linux, außerhalb von Azure)

Selbst-Hosting auf eigener Hardware oder VM (Hyper-V, Proxmox, Bare-Metal,
Raspberry Pi) — ohne `azure-vm-setup.ps1`. Getestet auf Debian 12/13 (x86-64),
läuft nativ ebenso auf ARM64. Ports, Dimensionierung, Erstinbetriebnahme und
Re-inject-Modi wie in [Netzwerk-Anforderungen](betrieb.md#netzwerk-anforderungen),
[Dimensionierung des Hosts](betrieb.md#dimensionierung-des-hosts), [Schnellstart](#schnellstart)
und [Re-inject-Modi](betrieb.md#re-inject-modi). On-prem
kommen nur wenige Punkte hinzu:

### Docker + Compose installieren

```bash
sudo apt update
sudo apt install -y git docker.io docker-compose
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"     # danach einmal ab- und wieder anmelden
```

Mit diesen Paketen heißt der Befehl **`docker-compose`** (mit Bindestrich): auf
Debian 13 ist das Compose v2, auf Debian 12 Compose v1 (1.29). Beide
funktionieren mit der mitgelieferten `docker-compose.yml`. Die Befehle in diesem
Abschnitt verwenden deshalb `docker-compose`. **`docker compose`** (ohne
Bindestrich) kennt auch Debian 13, Debian 12 nur mit dem offiziellen
Docker-CE-Repo; wo die übrige Doku `docker compose` schreibt, nimmst du dort
`docker-compose`. Der Update-Dienst erkennt beide selbst.

Der Host läuft schon mit Debian 12? So stellst du um:
[Host von Debian 12 auf Debian 13 umstellen](debian-13-umstieg.md).

### Verzeichnis-Rechte setzen (sonst Crash beim Start)

Der Container läuft als **`appuser` (UID 1000)**. Fehlende Bind-Mount-Ordner legt
Docker als **root** an — dann bricht der Start mit
`PermissionError: [Errno 13] … '/app/data/settings.tmp'` ab. Deshalb die Ordner
vor dem ersten Start anlegen und übereignen:

```bash
git clone https://github.com/azitc-ac/EXO-Signature-Gateway.git
cd EXO-Signature-Gateway
bash stand-auschecken.sh release     # jüngstes Stabil-Release statt main
mkdir -p data certs
sudo chown -R 1000:1000 data certs templates
docker-compose up -d --build        # baut lokal (fertiges Abbild: siehe Abschnitt „Starten“)
sudo bash install-update-watcher.sh # Update-Dienst für den Knopf „Jetzt aktualisieren“
docker-compose ps                   # exo-signature-gateway "healthy"?
```

### Zertifikat ohne offenen Port 80

Ist Port 80 nicht von außen erreichbar (NAT, rein intern), im First-Run-Wizard
statt Let's Encrypt HTTP-01 einen der beiden anderen Wege wählen:
**Let's Encrypt DNS-01** (validiert per DNS-TXT, kein eingehender Port) oder
**PFX-Import** (eigenes Zertifikat hochladen). ⚠️ DNS-01 von Hand muss ~alle 90 Tage
manuell erneuert werden. Liegt deine Zone bei einem unterstützten DNS-Provider, wähle
ihn danach unter *Einrichtung → TLS-Zertifikat → Let's Encrypt über DNS-01*, speichere
die Zugangsdaten und prüfe sie mit **Verbindung testen**: Das Gateway legt den
TXT-Record dann selbst an, wartet, bis er auf allen autoritativen Nameservern steht,
entfernt ihn nach der Prüfung wieder und erneuert so auch automatisch. Fremde
TXT-Records (SPF, Domänennachweise) bleiben unberührt. Nur dort gehen auch mehrere
Namen und Wildcards (`*.example.com`).

### DNS

- Feste/reservierte IP für den Host.
- **Split-Horizon-DNS** empfohlen: intern zeigt der Hostname auf die **private**
  IP (öffentlich weiter auf die öffentliche), damit interne Clients und die
  Selbst-Checks des Gateways direkt zugehen statt über Hairpin-NAT. Kein Konflikt
  mit Let's-Encrypt DNS-01.

### Re-inject-Modus

On-prem mit freiem ausgehendem Port 25 ist die Vorgabe **`smtp`** nutzbar (in
Azure gesperrt, dort `graph` oder `graph_plus`).

### Schlüssel ohne Azure Key Vault

Ohne Azure entfallen die Cloud-Spezifika: kein IMDS (der Regions-/
Ressourcengruppen-Vorschlag im Key-Vault-Schritt bleibt leer — unkritisch) und
kein Azure Key Vault. Die privaten S/MIME-Schlüssel liegen dann **lokal** unter
`data/`. Dafür die **Verschlüsselung ruhender Schlüssel** setzen: *Einstellungen →
S/MIME → „Verschlüsselung ruhender Schlüssel"* — der Schalter ist ab Werk an,
wird aber erst mit einem gesetzten Passwort wirksam. (Azure Key Vault bleibt als
optionale Alternative bestehen.)

### Updates

```bash
bash stand-auschecken.sh release && docker compose up -d --build
```

Die Bind-Mounts `data/`, `certs/`, `templates/` bleiben erhalten → Konfiguration
und Zertifikat überstehen das Update. (Alternativ per Web-UI: *Einstellungen → Betrieb*.)

**Daten neben dem Programmordner (ab 1.20.0):** Der Update-Dienst verschiebt
`data/`, `certs/` und `templates/` einmalig in den Nachbarordner
`<Programmordner>-daten/` (bei `/opt/exo-gateway` also `/opt/exo-gateway-daten/`).
Im Programmordner bleiben Verweise mit den alten Namen; `docker-compose.yml` und
die Befehle oben bleiben gleich. Liegt einer der Ordner auf einem eigenen Laufwerk
oder der Nachbarordner auf einem anderen Dateisystem, verschiebt der Dienst nichts,
und die Aufgabe „Programm und Daten auf dem Host trennen“ nennt den Grund.
Sicherst du den Host selbst (`tar`, Sicherung von Ordnern einer VM), nimm
`<Programmordner>-daten/` dazu: Solche Werkzeuge folgen Verweisen meist nicht.

In der Weboberfläche wählst du unter *Einstellungen → Betrieb* den Kanal:

| Kanal | Stand | Für |
|---|---|---|
| **Stabil** | freigegebene Versionen (Releases); gezielte Version wählbar | Betrieb (Vorgabe für neue Installationen) |
| **Beta** | der jüngste Stand vor der Freigabe, der alle automatischen Prüfungen bestanden hat, oft mehrmals täglich | wer Neuerungen früher will |

**Von 1.19.0 auf eine Beta:** Der erste Update-Lauf im Kanal *Beta* installiert eine Übergangsfassung mit der Nummer 1.17.999, auch wenn die Suche schon eine Beta anzeigt. Die Nummer wirkt älter, der Inhalt ist aber neuer als 1.19.0. Suche danach noch einmal nach Updates, dann kommt die angezeigte Beta.

Von einer Beta kommst du zurück: Kanal auf *Stabil* stellen und unter *Ziel-Version* die letzte stabile Version wählen.

Eine bestimmte Beta statt der jüngsten: im Kanal *Beta* unter *Bestimmte Beta* die Fassung eintragen, etwa `1.20.0-beta.52`. Das Gateway nimmt genau den Stand aus der signierten Liste dieser Beta. Einzeln wählbar sind Betas ab 1.20.0-beta.52. Auf eine ältere Beta als die laufende geht es nur über den Knopf *Zurück auf v…*; deine Einstellungen bleiben dabei, wie sie sind. Eine bestimmte Beta gibt es nur bei GitHub: Ist GitHub nicht erreichbar, wird nichts geändert, statt die jüngste von der Webseite zu nehmen. Nach dem Zurück auf eine Beta vor 1.20.0-beta.57 fehlt das Feld *Bestimmte Beta*; von dort geht es nur auf die jüngste.

Die Befehlszeile oben holt die letzte stabile Version. Den geprüften Beta-Stand holt `bash stand-auschecken.sh main`. Nimm nicht `git pull`: Das holt die Spitze von `main`, auch wenn deren Prüfungen noch laufen.

### Ohne Internet: Offline-Paket

Zu jedem Stabil-Release gibt es ein Paket mit allem, was der Host braucht: `exo-gateway-offline-<version>-amd64.tar` und
`…-arm64.tar` (rund 320 MB). Damit installierst und aktualisierst du auf einem Host, der nicht ins Internet darf. Auf dem
Host müssen Docker mit Compose, git, openssl (ab 3.0) und Python 3 schon vorhanden sein.

1. Lade das passende Paket auf einem Rechner mit Internet aus dem Release und kopiere es auf den Host.
2. Entpacken und einspielen, bei einem Update mit dem Ordner deiner Installation:

```bash
tar xf exo-gateway-offline-<version>-amd64.tar
sudo bash exo-gateway-offline-<version>-amd64/offline-einspielen.sh /opt/exo-gateway
```

Das Skript prüft zuerst Signatur und Prüfsummen und ändert bei einem Fehler nichts. Startet die neue Version nach einem
Update nicht gesund, holt es die vorige zurück. Bei einer neuen Installation zeigt es den Fingerabdruck des Schlüssels an:
Er muss dem im nächsten Abschnitt gleichen, sonst brich ab.

Der Host muss trotzdem Exchange Online und Microsoft Graph erreichen, ohne sie arbeitet das Gateway nicht. Offline ist nur
der Weg der Software.

### Release-Archiv selbst prüfen (optional)

Jedes Release trägt neben `exo-gateway-<version>.tar.gz` die Dateien
`SHA256SUMS` und `SHA256SUMS.sig` (Ed25519-Signatur über `SHA256SUMS`). Das
Update in der Weboberfläche prüft beides selbst. Lädst du ein Archiv von Hand,
lege alle drei Dateien in einen Ordner.

Linux (openssl ab 3.0), mit dem öffentlichen Schlüssel aus
[`tools/release-schluessel.pem`](../tools/release-schluessel.pem)
(SHA-256 der Datei: `ffda5468ded29f1e37dfd42bbd5177fdb023e3fd033875c79fa575f40cdb2e1e`). Er gilt ab v1.18.0.
Archive bis v1.17.1 prüfst du mit dem [bisherigen Schlüssel](https://github.com/azitc-ac/EXO-Signature-Gateway/blob/v1.17.1/tools/release-schluessel.pem)
(SHA-256: `179cace2ea28e13453b3a5025c16667273f31a89acb7393c4b65c598048f6dac`):

```bash
base64 -d SHA256SUMS.sig > SHA256SUMS.bin
openssl pkeyutl -verify -pubin -inkey release-schluessel.pem -rawin \
    -in SHA256SUMS -sigfile SHA256SUMS.bin      # → Signature Verified Successfully
sha256sum -c SHA256SUMS                          # → exo-gateway-<version>.tar.gz: OK
```

Windows (PowerShell), nur die Prüfsumme:

```powershell
$soll = ((Get-Content .\SHA256SUMS) -split '\s+')[0]
(Get-FileHash .\exo-gateway-<version>.tar.gz).Hash -eq $soll   # → True
```

---

## Let's Encrypt

Port 80 ist im mitgelieferten `docker-compose.yml` bereits offen (HTTP-01 Challenge).

1. Sicherstellen, dass Port 80 von außen erreichbar ist (Firewall, NAT-Regel).
2. In der Web-UI unter **Einstellungen → Einrichtung → TLS-Zertifikat** die E-Mail-Adresse eintragen. Die Domain kommt aus „Öffentlicher Hostname“.
3. Weg **Let's Encrypt über HTTP** öffnen und **Let's Encrypt starten** klicken.
4. Erscheint der Hinweis auf ein neues Zertifikat, **Jetzt neu starten** klicken.

Danach erneuert sich das Zertifikat automatisch: Der Hintergrunddienst stößt die
Erneuerung an, sobald die Restlaufzeit die eingestellte Schwelle unterschreitet
(Vorgabe 14 Tage, am HTTP-Weg ein-/ausschaltbar). Damit das erneuerte Zertifikat
ausgeliefert wird, ist anschließend ein Neustart nötig — eine Benachrichtigung
weist darauf hin.
