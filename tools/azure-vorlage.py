#!/usr/bin/env python3
"""Erzeugt deploy/azure/azuredeploy.json („Deploy to Azure“) aus cloud-init.yaml,
dazu den Portal-Assistenten deploy/azure/createUiDefinition.json.

Warum erzeugt und nicht geschrieben: Eine ARM-Vorlage kann beim Ausrollen keine
Datei nachladen, cloud-init muss also als Text in ihr stehen. Von Hand gepflegt
wäre das eine zweite Kopie neben `deploy/azure/cloud-init.yaml`, die auch
`azure-vm-setup.ps1` benutzt — und zwei Kopien laufen auseinander. Deshalb gibt
es genau eine Quelle, und diese Datei bettet sie ein.

Aufruf aus dem Gateway-Repo:
    python3 tools/azure-vorlage.py          # prüfen (Exit 1 bei Abweichung, CI)
    python3 tools/azure-vorlage.py --fix    # azuredeploy.json neu schreiben
    python3 tools/azure-vorlage.py --paket ZIEL.zip
        # Marketplace-Paket (Solution Template): mainTemplate.json +
        # createUiDefinition.json im Wurzelverzeichnis des ZIP. Wird nicht
        # eingecheckt — es entsteht aus denselben Daten wie der Deploy-Knopf.
"""
import json
import sys
from pathlib import Path

GATEWAY = Path(__file__).resolve().parent.parent
QUELLE = GATEWAY / "deploy" / "azure" / "cloud-init.yaml"
ZIEL = GATEWAY / "deploy" / "azure" / "azuredeploy.json"
ZIEL_UI = GATEWAY / "deploy" / "azure" / "createUiDefinition.json"

REPO_URL = "https://github.com/azitc-ac/EXO-Signature-Gateway.git"

# Anfangskennwort der Weboberfläche (WEBUI_PASSWORD). Ohne es wäre eine frisch
# bereitgestellte VM über ihre öffentliche IP mit admin/admin erreichbar, bis
# jemand den Assistenten öffnet — bei einem Marketplace-Angebot womöglich ein
# Fremder vor dem Kunden.
#
# Übergabe NICHT über Custom Data (cloud-init): Microsoft rät davon für
# Geheimnisse ausdrücklich ab („We advise not to store sensitive data in custom
# data“, learn.microsoft.com/azure/virtual-machines/custom-data); es liegt
# unverschlüsselt auf der VM und im VM-Modell. Stattdessen schreibt eine
# Custom-Script-Erweiterung es über `protectedSettings` (verschlüsselt) nach
# KENNWORT_DATEI; cloud-init wartet darauf, bevor es das Gateway startet.
#
# Zeichenvorrat ohne Leerzeichen, ' " ` \ $ #: Der Wert landet einfach
# gequotet in der .env, die docker compose liest; ein ' beendete das Quoting,
# $ würde dort ausserhalb von Quotes ersetzt. Der Transport selbst ist base64.
KENNWORT_DATEI = "/etc/exo-gateway/webui-kennwort"
KENNWORT_MUSTER = r"^[A-Za-z0-9!%&()*+,\-./:;<=>?@\[\]^_{|}~]{12,128}$"
KENNWORT_WARTEN = 1800   # Sekunden, die cloud-init höchstens auf das Kennwort wartet

# KANDIDATEN, keine Verfügbarkeitsliste. Welche Größe ein Kunde wirklich
# bekommt, entscheidet Azure je Abo, Region und Zone — das Abo, in dem die
# Vorlage entsteht, sagt darüber nichts. Der Assistent (createUiDefinition, Microsoft.Compute.SizeSelector)
# zeigt diese Liste im Abo des Kunden an und KENNZEICHNET, was dort nicht
# verfügbar ist („Größe nicht verfügbar … NotAvailableForSubscription“) — er
# blendet es NICHT aus (Azure-Portal geprüft am 31.10.2026, East US: 6 von 6
# gelistet, B2s/B2ms markiert, deckungsgleich mit `az vm list-skus --all`).
# Wählt jemand trotzdem eine gesperrte Größe, verwirft Azure sie bei der
# Validierung, bevor etwas angelegt wird.
#
# Aufnahmekriterien: 2 vCPU, 4–8 GB, SCSI-Datenträger zulässig und beschleunigte
# Netzwerkanbindung NICHT Pflicht — die Vorlage setzt beides nicht. Ausgeschlossen
# deshalb z. B. Dalsv6/Dasv6 (nur NVMe, Accelerated Networking Pflicht).
#
# ARM64 ist die Vorgabe (günstiger, im Betrieb erprobt). Das Image muss zur
# Architektur der Größe passen — Debian veröffentlicht je Architektur eine SKU.
GROESSEN_ARM64 = ["Standard_B2pls_v2", "Standard_B2ps_v2"]
# Azure kennzeichnet ARM64 im Namen: ein „p“ unter den Merkmalen hinter der vCPU-Zahl (B2pls_v2,
# D4ps_v5, D4pds_v5, D4plds_v6). Damit bekommt auch eine Größe das arm64-Image, die hier nicht steht.
# Der Unterstrich gehört dazu: Standard_NP10s (x64) trägt das P im Familiennamen.
ARM64_MERKMALE = ["ps_", "pls_", "pds_", "plds_"]
GROESSEN_X64 = ["Standard_B2als_v2", "Standard_B2as_v2", "Standard_B2s", "Standard_B2ms"]

# Eingehende Ports — dieselben wie in azure-vm-setup.ps1.
PORTS = [
    ("SSH", 22, 100, "SSH-Zugang (Verwaltung)"),
    ("HTTP", 80, 110, "Let's Encrypt HTTP-01 + Einrichtung"),
    ("HTTPS", 443, 120, "Weboberfläche + Outlook-Add-ins"),
    ("SMTP", 25, 130, "Exchange Online: ausgehender Connector zum Gateway"),
    ("Submission", 587, 140, "Sende-Identitäten: authentifizierte Einlieferung"),
]

# ARM-TTK verlangt API-Versionen jünger als zwei Jahre (apiVersions-Should-Be-Recent)
# und kennt nur Versionen aus seinem eigenen Zwischenspeicher (Release 20260213).
# Gewählt am 31.10.2026: in beiden enthalten, nicht preview. Jüngere (2026-03-01)
# nimmt Azure an, ARM-TTK meldet sie aber als unbekannt.
NET = "2025-05-01"
COMPUTE = "2025-04-01"


def p(name: str) -> str:
    return f"parameters('{name}')"


def vorlage(cloud_init: str) -> dict:
    regeln = []
    for name, port, prio, text in PORTS:
        regeln.append({
            "name": name,
            "properties": {
                "priority": prio, "protocol": "Tcp", "access": "Allow", "direction": "Inbound",
                "sourceAddressPrefix": f"[{p('sshQuelle')}]" if port == 22 else "*",
                "sourcePortRange": "*", "destinationAddressPrefix": "*",
                "destinationPortRange": str(port), "description": text,
            },
        })
    return {
        "$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentTemplate.json#",
        "contentVersion": "1.0.0.0",
        "metadata": {
            "description": "EXO Signature Gateway: Debian-13-VM mit statischer IP, Firewall-Regeln, "
                           "Docker und Gateway (cloud-init). Erzeugt von tools/azure-vorlage.py "
                           "aus deploy/azure/cloud-init.yaml — nicht von Hand ändern.",
        },
        "parameters": {
            "location": {"type": "string", "defaultValue": "[resourceGroup().location]",
                         "metadata": {"description": "Region (Vorgabe: die der Ressourcengruppe)."}},
            "vmName": {"type": "string", "defaultValue": "exo-gateway", "maxLength": 50,
                       "metadata": {"description": "Name der VM; davon abgeleitet die Namen von IP, NSG, Netz."}},
            # Kein allowedValues: Marketplace-Richtlinie 300.4.4 verbietet
            # einschließende Größenlisten in der Vorlage. Die Auswahl begrenzt
            # der Assistent (SizeSelector.allowedSizes). Eine Größe außerhalb
            # von GROESSEN_ARM64 wird am Namen erkannt (ARM64_MERKMALE).
            "vmSize": {"type": "string", "defaultValue": GROESSEN_ARM64[0],
                       "metadata": {"description": "VM-Größe. 2 vCPU / 4 GB reichen. ARM64-Größen: "
                                                   + ", ".join(GROESSEN_ARM64) + " und alle mit p-Merkmal im Namen "
                                                     "(z. B. Standard_D4ps_v5); alle anderen gelten als x64."}},
            # Keine Vorbelegung: 300.4.4 „Do not provide default values for usernames“.
            "adminUsername": {"type": "string",
                              "metadata": {"description": "SSH-Benutzer auf der VM, z. B. azureuser."}},
            # Leer, wenn der Assistent ein neues Schlüsselpaar erzeugt
            # (CredentialsCombo „Neues Schlüsselpaar generieren“) — dann gilt sshKeyName.
            "adminSshPublicKey": {"type": "string", "defaultValue": "",
                                  "metadata": {"description": "Öffentlicher SSH-Schlüssel (Inhalt von ~/.ssh/id_ed25519.pub o. ä.). "
                                                              "Leer lassen, wenn sshKeyName gesetzt ist."}},
            "sshKeyName": {"type": "string", "defaultValue": "",
                           "metadata": {"description": "Name eines SSH-Schlüssels in Azure (Microsoft.Compute/sshPublicKeys) "
                                                       "in dieser Ressourcengruppe; nur gelesen, wenn adminSshPublicKey leer ist."}},
            "sshQuelle": {"type": "string", "defaultValue": "*",
                          "metadata": {"description": "Von wo SSH erlaubt ist: '*' oder eine eigene IP/CIDR, z. B. 203.0.113.7/32."}},
            "repoUrl": {"type": "string", "defaultValue": REPO_URL,
                        "metadata": {"description": "Git-Repository des Gateways."}},
            "webuiPassword": {"type": "securestring", "minLength": 12, "maxLength": 128,
                              "metadata": {"description": "Anfangskennwort der Weboberfläche (örtliche Anmeldung). "
                                                          "Mindestens 12 Zeichen, ohne Leerzeichen und ohne ' \" ` \\ $ #."}},
        },
        "variables": {
            "armGroessen": GROESSEN_ARM64,
            "imageSku": f"[if(or(contains(variables('armGroessen'), {p('vmSize')}), "
                        + ", ".join(f"contains(toLower({p('vmSize')}), '{m}')" for m in ARM64_MERKMALE)
                        + "), '13-arm64', '13-gen2')]",
            "ipName": f"[concat({p('vmName')}, '-ip')]",
            "nsgName": f"[concat({p('vmName')}, '-nsg')]",
            "vnetName": f"[concat({p('vmName')}, '-vnet')]",
            "nicName": f"[concat({p('vmName')}, '-nic')]",
            "cloudInit": cloud_init,
            "customData": (f"[base64(replace(replace(replace(variables('cloudInit'), '__ADMIN_USER__', "
                           f"{p('adminUsername')}), '__REPO_URL__', {p('repoUrl')}), "
                           f"'__KENNWORT_WARTEN__', '{KENNWORT_WARTEN}'))]"),
        },
        "resources": [
            {
                "type": "Microsoft.Network/publicIPAddresses", "apiVersion": NET,
                "name": "[variables('ipName')]", "location": f"[{p('location')}]",
                "sku": {"name": "Standard"},
                "properties": {"publicIPAllocationMethod": "Static"},
            },
            {
                "type": "Microsoft.Network/networkSecurityGroups", "apiVersion": NET,
                "name": "[variables('nsgName')]", "location": f"[{p('location')}]",
                "properties": {"securityRules": regeln},
            },
            {
                "type": "Microsoft.Network/virtualNetworks", "apiVersion": NET,
                "name": "[variables('vnetName')]", "location": f"[{p('location')}]",
                "dependsOn": ["[resourceId('Microsoft.Network/networkSecurityGroups', variables('nsgName'))]"],
                "properties": {
                    "addressSpace": {"addressPrefixes": ["10.20.0.0/24"]},
                    "subnets": [{"name": "default", "properties": {
                        "addressPrefix": "10.20.0.0/26",
                        "networkSecurityGroup": {"id": "[resourceId('Microsoft.Network/networkSecurityGroups', variables('nsgName'))]"},
                    }}],
                },
            },
            {
                "type": "Microsoft.Network/networkInterfaces", "apiVersion": NET,
                "name": "[variables('nicName')]", "location": f"[{p('location')}]",
                "dependsOn": [
                    "[resourceId('Microsoft.Network/publicIPAddresses', variables('ipName'))]",
                    "[resourceId('Microsoft.Network/virtualNetworks', variables('vnetName'))]",
                ],
                "properties": {"ipConfigurations": [{"name": "ipconfig1", "properties": {
                    "privateIPAllocationMethod": "Dynamic",
                    "publicIPAddress": {"id": "[resourceId('Microsoft.Network/publicIPAddresses', variables('ipName'))]"},
                    "subnet": {"id": "[resourceId('Microsoft.Network/virtualNetworks/subnets', variables('vnetName'), 'default')]"},
                }}]},
            },
            {
                "type": "Microsoft.Compute/virtualMachines", "apiVersion": COMPUTE,
                "name": f"[{p('vmName')}]", "location": f"[{p('location')}]",
                "dependsOn": ["[resourceId('Microsoft.Network/networkInterfaces', variables('nicName'))]"],
                "properties": {
                    "hardwareProfile": {"vmSize": f"[{p('vmSize')}]"},
                    "storageProfile": {
                        "imageReference": {"publisher": "Debian", "offer": "debian-13",
                                           "sku": "[variables('imageSku')]", "version": "latest"},
                        "osDisk": {"createOption": "FromImage", "diskSizeGB": 32,
                                   "managedDisk": {"storageAccountType": "StandardSSD_LRS"}},
                    },
                    "osProfile": {
                        "computerName": f"[{p('vmName')}]",
                        "adminUsername": f"[{p('adminUsername')}]",
                        "customData": "[variables('customData')]",
                        "linuxConfiguration": {
                            "disablePasswordAuthentication": True,
                            "ssh": {"publicKeys": [{
                                "path": f"[concat('/home/', {p('adminUsername')}, '/.ssh/authorized_keys')]",
                                # if() wertet nur den zutreffenden Zweig aus: reference()
                                # greift also nur, wenn kein Schlüssel als Text kam.
                                "keyData": (f"[if(empty({p('adminSshPublicKey')}), "
                                            f"reference(resourceId('Microsoft.Compute/sshPublicKeys', {p('sshKeyName')}), "
                                            f"'{COMPUTE}').publicKey, {p('adminSshPublicKey')})]"),
                            }]},
                        },
                    },
                    "networkProfile": {"networkInterfaces": [
                        {"id": "[resourceId('Microsoft.Network/networkInterfaces', variables('nicName'))]"}]},
                },
            },
            {
                # Anfangskennwort verschlüsselt auf die VM (siehe KENNWORT_DATEI).
                # base64 im Befehl, damit kein Zeichen des Kennworts die Shell erreicht.
                "type": "Microsoft.Compute/virtualMachines/extensions", "apiVersion": COMPUTE,
                "name": f"[concat({p('vmName')}, '/anfangskennwort')]", "location": f"[{p('location')}]",
                "dependsOn": [f"[resourceId('Microsoft.Compute/virtualMachines', {p('vmName')})]"],
                "properties": {
                    "publisher": "Microsoft.Azure.Extensions", "type": "CustomScript",
                    "typeHandlerVersion": "2.1", "autoUpgradeMinorVersion": True,
                    "protectedSettings": {
                        "commandToExecute": (
                            f"[concat('umask 077 && mkdir -p {KENNWORT_DATEI.rsplit('/', 1)[0]} && echo ', "
                            f"base64({p('webuiPassword')}), ' | base64 -d > {KENNWORT_DATEI}.neu "
                            f"&& mv {KENNWORT_DATEI}.neu {KENNWORT_DATEI}')]"),
                    },
                },
            },
        ],
        "outputs": {
            "publicIp": {"type": "string",
                         "value": "[reference(resourceId('Microsoft.Network/publicIPAddresses', variables('ipName'))).ipAddress]"},
            "einrichtung": {"type": "string",
                            "value": "[concat('http://', reference(resourceId('Microsoft.Network/publicIPAddresses', variables('ipName'))).ipAddress)]"},
            "ssh": {"type": "string",
                    "value": f"[concat('ssh ', {p('adminUsername')}, '@', reference(resourceId('Microsoft.Network/publicIPAddresses', variables('ipName'))).ipAddress)]"},
        },
    }


def assistent() -> dict:
    """Portal-Assistent. Die Ausgaben heissen wie die Parameter der Vorlage.

    SSH-Schlüssel über Microsoft.Compute.CredentialsCombo (nur Schlüssel, kein
    Kennwort): Wer keinen Schlüssel hat, lässt das Portal eines erzeugen und lädt
    den privaten Teil beim Erstellen herunter. In dem Fall ist sshPublicKey LEER
    und nur sshKeyName gesetzt (learn.microsoft.com, CredentialsCombo, „Sample
    output“); die Vorlage liest den Schlüssel dann aus dem Azure-Objekt dieses
    Namens. Ein reines Textfeld liesse hängen, wer noch keinen Schlüssel hat.
    """
    return {
        "$schema": "https://schema.management.azure.com/schemas/0.1.2-preview/CreateUIDefinition.MultiVm.json#",
        "handler": "Microsoft.Azure.CreateUIDef",
        "version": "0.1.2-preview",
        "parameters": {
            "basics": [],
            "steps": [{
                "name": "vm", "label": "Gateway-VM",
                "subLabel": {"preValidation": "VM konfigurieren", "postValidation": "Fertig"},
                "bladeTitle": "Gateway-VM",
                "elements": [
                    {"name": "vmName", "type": "Microsoft.Common.TextBox", "label": "Name der VM",
                     "defaultValue": "exo-gateway",
                     "toolTip": "Name der VM in Azure; daraus abgeleitet die Namen von IP, Netz und Firewall.",
                     "constraints": {"required": True, "regex": "^[a-z0-9][a-z0-9-]{0,48}[a-z0-9]$",
                                     "validationMessage": "Kleinbuchstaben, Ziffern und Bindestrich, 2–50 Zeichen."}},
                    {"name": "vmSize", "type": "Microsoft.Compute.SizeSelector", "label": "Größe",
                     "toolTip": "Größen, die in deinem Abo und deiner Region nicht verfügbar sind, trägt die Liste "
                                "mit einem Hinweis (i). Wähle eine ohne Hinweis. "
                                "2 vCPU und 4 GB reichen.",
                     "recommendedSizes": GROESSEN_ARM64 + GROESSEN_X64,
                     "constraints": {"allowedSizes": GROESSEN_ARM64 + GROESSEN_X64},
                     "osPlatform": "Linux", "count": 1, "visible": True},
                    {"name": "adminUsername", "type": "Microsoft.Compute.UserNameTextBox",
                     "label": "SSH-Benutzer", "osPlatform": "Linux",
                     "toolTip": "Benutzer für die Anmeldung per SSH, z. B. azureuser.",
                     "constraints": {"required": True}},
                    {"name": "sshZugang", "type": "Microsoft.Compute.CredentialsCombo",
                     "label": {"authenticationType": "Authentifizierung",
                               "password": "Kennwort", "confirmPassword": "Kennwort bestätigen",
                               "sshPublicKey": "Öffentlicher SSH-Schlüssel"},
                     "toolTip": {"sshPublicKey": "Kein Schlüssel zur Hand? „Neues Schlüsselpaar generieren“ "
                                                 "wählen; den privaten Schlüssel lädst du beim Erstellen herunter."},
                     "constraints": {"required": True},
                     "options": {"hideConfirmation": False, "hidePassword": True},
                     "osPlatform": "Linux", "visible": True},
                    {"name": "sshQuelle", "type": "Microsoft.Common.TextBox", "label": "SSH erlaubt von",
                     "defaultValue": "*",
                     "toolTip": "„*“ für überall oder deine IP bzw. dein Netz, z. B. 203.0.113.7/32.",
                     "constraints": {"required": True,
                                     "regex": r"^(\*|(\d{1,3}\.){3}\d{1,3}(/\d{1,2})?)$",
                                     "validationMessage": "„*“ oder eine IPv4-Adresse, optional mit /Präfix."}},
                    {"name": "webuiPassword", "type": "Microsoft.Common.PasswordBox",
                     "label": {"password": "Anfangskennwort der Weboberfläche",
                               "confirmPassword": "Kennwort bestätigen"},
                     "toolTip": "Kennwort für die erste Anmeldung an der Weboberfläche (ohne Benutzernamen). "
                                "Es wird verschlüsselt an die VM übergeben.",
                     "constraints": {"required": True, "regex": KENNWORT_MUSTER,
                                     "validationMessage": "12–128 Zeichen, ohne Leerzeichen und ohne "
                                                          "' \" ` \\ $ #."},
                     "options": {"hideConfirmation": False}},
                ],
            }],
            "outputs": {
                "location": "[location()]",
                "vmName": "[steps('vm').vmName]",
                "vmSize": "[steps('vm').vmSize]",
                "adminUsername": "[steps('vm').adminUsername]",
                "adminSshPublicKey": "[steps('vm').sshZugang.sshPublicKey]",
                "sshKeyName": "[steps('vm').sshZugang.sshKeyName]",
                "sshQuelle": "[steps('vm').sshQuelle]",
                "webuiPassword": "[steps('vm').webuiPassword]",
            },
        },
    }


def erzeugen() -> str:
    text = QUELLE.read_text(encoding="utf-8")
    # Ein ARM-String, der mit "[" beginnt, wäre ein Ausdruck.
    assert not text.startswith("["), "cloud-init.yaml darf nicht mit '[' beginnen"
    return json.dumps(vorlage(text), ensure_ascii=False, indent=2) + "\n"


def erzeugen_ui() -> str:
    return json.dumps(assistent(), ensure_ascii=False, indent=2) + "\n"


def paket(ziel: Path) -> None:
    import zipfile
    with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("mainTemplate.json", erzeugen())
        z.writestr("createUiDefinition.json", erzeugen_ui())
    print(f"++ Marketplace-Paket: {ziel}")


def main(argv: list[str]) -> int:
    if "--paket" in argv:
        paket(Path(argv[argv.index("--paket") + 1]))
        return 0
    fehler = 0
    for ziel, soll in ((ZIEL, erzeugen()), (ZIEL_UI, erzeugen_ui())):
        ist = ziel.read_text(encoding="utf-8") if ziel.exists() else ""
        if ist == soll:
            print(f"ok  {ziel.relative_to(GATEWAY)}")
        elif "--fix" in argv:
            ziel.write_text(soll, encoding="utf-8")
            print(f"++ erzeugt: {ziel.relative_to(GATEWAY)}")
        else:
            print(f"!! {ziel.relative_to(GATEWAY)} veraltet  → python3 tools/azure-vorlage.py --fix")
            fehler += 1
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
