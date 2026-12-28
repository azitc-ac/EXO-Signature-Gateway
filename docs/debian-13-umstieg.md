# Host von Debian 12 auf Debian 13 umstellen

Einen Knopf dafür gibt es im Gateway bewusst nicht: Das Betriebssystem wechselst du von Hand, mit einer Sicherung und einem Zugang, der ohne SSH
funktioniert. Das Gateway selbst läuft in Containern und merkt vom Wechsel nichts, solange Docker danach wieder startet. Debian 12
bekommt noch bis 30.06.2028 Sicherheitsupdates (Langzeitunterstützung), du kannst den Zeitpunkt also in Ruhe wählen.

Der Ablauf folgt den Release Notes von Debian, [Kapitel 4](https://www.debian.org/releases/trixie/release-notes/upgrading.en.html)
und [Kapitel 5](https://www.debian.org/releases/trixie/release-notes/issues.en.html) (Stand der Seiten 28.12.2026). Lies sie vorher
durch, sie gehen vor.

## Welcher Weg?

| Weg | Geeignet, wenn |
|---|---|
| **Vorhandenen Server umstellen** (Azure-VM, virtuelle Maschine, eigener Server) | auf dem Host im Wesentlichen nur das Gateway läuft und du ihn als Ganzes sichern kannst (Momentaufnahme oder Abbild der Platte). Name und IP-Adresse bleiben, am Connector ändert sich nichts. |
| **Neuer Server mit Debian 13** | du keine Momentaufnahme machen kannst oder der Host schon mehrfach umgebaut wurde. Weiter mit [Server verloren: so kommst du zurück](betrieb.md#server-verloren-so-kommst-du-zurück). Der alte Server bleibt als Rückweg stehen, schalte dort das Gateway aus. Neue IP-Adresse: DNS und Connector anpassen. |
| **Raspberry Pi: neue Speicherkarte** | dort Raspberry Pi OS läuft. Spiel Raspberry Pi OS mit Debian 13 auf eine zweite Karte, installiere das Gateway wie beim ersten Mal und spiel das Backup ein. Die alte Karte ist dein Rückweg. Die Schritte unten gelten dafür nicht. |

## Vorher

1. **Gateway sichern:** *Einstellungen → Betrieb → Backup erstellen* und die Datei herunterladen.
2. **Server sichern**, am besten direkt nach dem Anhalten des Gateways (Umstieg, Schritt 2):
   - Azure: Portal → VM → Datenträger → OS-Datenträger → „Momentaufnahme erstellen“, oder
     `az snapshot create --resource-group <Gruppe> --source <OS-Datenträger-ID> --name vor-debian13`
   - Virtuelle Maschine: Prüfpunkt oder Snapshot des Hypervisors
   - Eigener Server ohne Virtualisierung: Abbild der ganzen Platte, etwa mit Clonezilla

   Zurück auf Debian 12 führt nur
   diese Sicherung, die Release Notes beschreiben kein Zurückstufen.
3. **Zugang ohne SSH prüfen:** Melde dich einmal an der Konsole des Servers an (Hypervisor, Bildschirm und Tastatur, in Azure
   „Serielle Konsole“). Die serielle Konsole in Azure braucht die
   Startdiagnose und ein Konto **mit Kennwort**, ein SSH-Schlüssel genügt dort nicht.
4. **Debian 12 auf den letzten Stand bringen und neu starten:** `sudo apt update && sudo apt full-upgrade`, danach `sudo reboot`.
   Prüfe die Fassung von OpenSSH: `dpkg -l openssh-server` muss mindestens `1:9.2p1-2+deb12u7` zeigen. Mit einer älteren kann eine
   Unterbrechung während des Umstiegs den SSH-Zugang kosten.
5. **Voraussetzungen prüfen:**

   ```bash
   dpkg --audit                                     # keine Ausgabe
   apt-mark showhold                                # keine Ausgabe
   dpkg -l 'linux-image*' | grep ^ii | grep -i meta # mindestens eine Zeile, sonst zuerst linux-image-<Architektur> installieren
   df -h / /boot                                    # eigene /boot-Partition: mindestens 768 MB groß, 300 MB frei
   grep -rn bookworm /etc/apt                       # diese Einträge werden gleich umgestellt
   ```

## Umstieg

Das Gateway ist dabei nicht erreichbar. Exchange Online stellt Mails verzögert zu, Geräte am SMTP-Relay können nichts senden.

1. In `tmux` oder `screen` arbeiten, damit eine abgerissene Verbindung den Lauf nicht beendet: `sudo apt install tmux && tmux`
2. Update-Dienst und Gateway anhalten: `sudo systemctl stop exo-gateway-updater`, dann im Ordner des Gateways `docker compose stop`.
   Kennt der Host den Befehl nicht, läuft dort noch Compose 1: `docker-compose stop` mit Bindestrich. Debian 13 bringt Compose 2 mit,
   danach gilt die Schreibweise mit Leerzeichen. Container und Daten bleiben beim Wechsel erhalten.
3. Paketquellen umstellen. Einträge mit `bookworm-backports` und `bookworm-proposed-updates` vorher entfernen, fremde Quellen außer
   der von Docker abschalten. Docker bietet seine Pakete auch für Debian 13 an, amd64 und arm64:

   ```bash
   sudo cp -a /etc/apt /root/apt-debian12
   sudo find /etc/apt \( -name '*.list' -o -name '*.sources' \) -exec sed -i 's/bookworm/trixie/g' {} +
   grep -rn trixie /etc/apt --include='*.list' --include='*.sources'
   ```
4. Umsteigen, in zwei Stufen:

   ```bash
   sudo apt update
   sudo apt upgrade --without-new-pkgs
   sudo apt full-upgrade
   ```

   Fragt ein Paket nach einer geänderten Konfigurationsdatei, behalte im Zweifel deine. Sieh dir vor der Bestätigung an, was
   `full-upgrade` entfernen will: Docker (`docker-ce` oder `docker.io`) und `openssh-server` dürfen nicht darunter sein.
5. ⚠️ **Nur bei arm64-VMs in der Cloud, vor dem Neustart:** Ohne diesen Schritt startet die VM womöglich nicht mehr. Bekannt ist das von
   Azure ([Fehlerbericht 1132330](https://bugs.debian.org/1132330)).

   ```bash
   sudo touch /etc/grub.d/enable_cloud
   sudo apt install grub-cloud-arm64
   sudo md5sum /boot/efi/EFI/debian/grubaa64.efi /boot/efi/EFI/BOOT/grubaa64.efi
   sudo md5sum /boot/efi/EFI/debian/shimaa64.efi /boot/efi/EFI/BOOT/BOOTAA64.EFI
   ```

   Beide Paare müssen gleiche Prüfsummen haben. Wenn nicht:
   `sudo grub-install --target=arm64-efi --efi-directory=/boot/efi --no-nvram --force-extra-removable`, und erst danach neu starten.
6. `sudo reboot`

## Danach

1. Im Ordner des Gateways `docker compose start`. Von selbst startet es nicht, weil du es angehalten hast. `docker ps` zeigt nach etwa
   einer Minute zwei Container, den des Gateways als `healthy`.
2. Prüfen: `cat /etc/os-release` nennt Debian 13, `systemctl is-active exo-gateway-updater` antwortet `active`. Der Update-Dienst
   erkennt beim Start selbst, ob er `docker compose` oder `docker-compose` benutzt. Unter *Einstellungen → Betrieb*
   verschwindet der Hinweis zu Debian 12, sobald der Update-Dienst den Host neu gemeldet hat. Schick eine Testmail nach außen und lass dir eine schicken.
3. Bei einer VM in der Cloud einmal ganz beenden und wieder starten, solange die Momentaufnahme da ist: Ein Fehler am Bootloader zeigt sich
   erst beim Kaltstart. Die öffentliche IP-Adresse muss dafür statisch sein.
4. Aufräumen: `sudo apt autoremove`, danach `sudo apt modernize-sources`. Die Momentaufnahme erst löschen, wenn alles einige Tage läuft.

## Zurück auf Debian 12

Virtuelle Maschine: auf den Prüfpunkt zurücksetzen. Eigener Server: das Abbild zurückspielen. Azure: Aus der Momentaufnahme einen Datenträger gleicher Größe anlegen und als OS-Datenträger einsetzen,
[Anleitung von Microsoft](https://learn.microsoft.com/azure/virtual-machines/linux/os-disk-swap). Was das Gateway seither gespeichert
hat, etwa neue Zertifikate, steht dort nicht drin: vorher ein Backup erstellen und danach einspielen.
