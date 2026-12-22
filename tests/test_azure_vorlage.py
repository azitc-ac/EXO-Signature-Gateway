"""Azure-Ausrollweg: eine Quelle für cloud-init, zwei Verbraucher.

`deploy/azure/cloud-init.yaml` wird von `azure-vm-setup.ps1` gelesen und in
`deploy/azure/azuredeploy.json` („Deploy to Azure“) eingebettet. Eine zweite,
handgepflegte Kopie liefe mit der Zeit auseinander. Diese Tests halten beide Verbraucher an der Quelle.
"""
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
QUELLE = ROOT / "deploy" / "azure" / "cloud-init.yaml"
VORLAGE = ROOT / "deploy" / "azure" / "azuredeploy.json"
PS = ROOT / "azure-vm-setup.ps1"


def _werkzeug():
    spec = importlib.util.spec_from_file_location("azure_vorlage", ROOT / "tools" / "azure-vorlage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_vorlage_ist_aus_der_quelle_erzeugt():
    """Wer cloud-init.yaml ändert und --fix vergisst, fällt hier auf."""
    assert VORLAGE.read_text(encoding="utf-8") == _werkzeug().erzeugen(), \
        "azuredeploy.json veraltet → python3 tools/azure-vorlage.py --fix"


def test_ps_skript_hat_keine_eigene_kopie():
    text = PS.read_text(encoding="utf-8-sig")
    assert "#cloud-config" not in text, "cloud-init gehört nach deploy/azure/cloud-init.yaml"
    assert "deploy/azure/cloud-init.yaml" in text


def test_platzhalter_werden_in_beiden_wegen_ersetzt():
    quelle = QUELLE.read_text(encoding="utf-8")
    vorlage = json.loads(VORLAGE.read_text(encoding="utf-8"))
    ps = PS.read_text(encoding="utf-8-sig")
    for platzhalter in ("__ADMIN_USER__", "__REPO_URL__", "__KENNWORT_WARTEN__"):
        assert platzhalter in quelle
        assert f"'{platzhalter}'" in vorlage["variables"]["customData"]
        assert f"Replace('{platzhalter}'" in ps
    # Kein weiterer, von niemandem ersetzter Platzhalter
    assert set(re.findall(r"__[A-Z_]+__", quelle)) == {"__ADMIN_USER__", "__REPO_URL__", "__KENNWORT_WARTEN__"}
    # Das Skript übergibt kein Kennwort, darf also nicht darauf warten.
    assert "Replace('__KENNWORT_WARTEN__', '0')" in ps


def test_beide_wege_oeffnen_dieselben_ports():
    vorlage = json.loads(VORLAGE.read_text(encoding="utf-8"))
    nsg = next(r for r in vorlage["resources"] if r["type"].endswith("networkSecurityGroups"))
    in_vorlage = {int(r["properties"]["destinationPortRange"]) for r in nsg["properties"]["securityRules"]}
    in_ps = {int(p) for p in re.findall(r"port=(\d+);", PS.read_text(encoding="utf-8-sig"))}
    assert in_vorlage == in_ps == {22, 25, 80, 443, 587}


def _image(vorlage: dict, groesse: str) -> str:
    """Rechnet den ARM-Ausdruck `imageSku` für eine Größe aus (nur die Funktionen, die er benutzt)."""
    ausdruck = vorlage["variables"]["imageSku"]
    assert ausdruck.startswith("[") and ausdruck.endswith("]")
    py = re.sub(r"\b(if|or)\(", r"\1_(", ausdruck[1:-1])
    return eval(py, {"__builtins__": {}}, {                                    # noqa: S307 - eigene Vorlage
        "if_": lambda w, a, b: a if w else b, "or_": lambda *a: any(a), "contains": lambda wo, was: was in wo,
        "toLower": str.lower, "variables": vorlage["variables"].__getitem__,
        "parameters": {"vmSize": groesse}.__getitem__})


@pytest.mark.parametrize("groesse, sku", [
    ("Standard_D4ps_v5", "13-arm64"), ("Standard_D2pds_v6", "13-arm64"), ("Standard_D4plds_v5", "13-arm64"),
    ("Standard_B4pls_v2", "13-arm64"), ("Standard_E4ps_v6", "13-arm64"), ("standard_d4PS_v5", "13-arm64"),
    ("Standard_D4s_v5", "13-gen2"), ("Standard_D4ads_v5", "13-gen2"), ("Standard_F2s_v2", "13-gen2"),
    ("Standard_NP10s", "13-gen2"), ("Standard_DC2as_v5", "13-gen2"),
])
def test_nicht_gelistete_groesse_bekommt_das_image_ihrer_architektur(groesse, sku):
    """Eine neue ARM-Größe startet mit dem x64-Image nicht; Azure lehnt die Bereitstellung ab."""
    assert _image(_vorlage(), groesse) == sku


def test_image_passt_zur_architektur():
    """Die *p*-Größen sind ARM64 und brauchen das arm64-Image, die übrigen x64."""
    w = _werkzeug()
    assert all(re.match(r"Standard_[BD]\d+p", g) for g in w.GROESSEN_ARM64)
    assert not any(re.match(r"Standard_[BD]\d+p", g) for g in w.GROESSEN_X64)
    vorlage = json.loads(VORLAGE.read_text(encoding="utf-8"))
    assert vorlage["variables"]["armGroessen"] == w.GROESSEN_ARM64
    assert "'13-arm64', '13-gen2'" in vorlage["variables"]["imageSku"]
    for g in w.GROESSEN_ARM64:
        assert _image(vorlage, g) == '13-arm64', g
    for g in w.GROESSEN_X64:
        assert _image(vorlage, g) == '13-gen2', g


UI = ROOT / "deploy" / "azure" / "createUiDefinition.json"


def test_assistent_ist_erzeugt_und_passt_zur_vorlage():
    """Der Portal-Assistent muss jeden Pflichtparameter liefern, keinen
    unbekannten, und dieselben Größen anbieten, die die Vorlage annimmt."""
    assert UI.read_text(encoding="utf-8") == _werkzeug().erzeugen_ui(), \
        "createUiDefinition.json veraltet → python3 tools/azure-vorlage.py --fix"
    ui = json.loads(UI.read_text(encoding="utf-8"))["parameters"]
    vorlage = json.loads(VORLAGE.read_text(encoding="utf-8"))
    params = vorlage["parameters"]
    ausgaben = set(ui["outputs"])
    assert ausgaben <= set(params), ausgaben - set(params)
    pflicht = {n for n, p in params.items() if "defaultValue" not in p}
    assert pflicht <= ausgaben, pflicht - ausgaben
    groesse = next(e for e in ui["steps"][0]["elements"] if e["type"] == "Microsoft.Compute.SizeSelector")
    w = _werkzeug()
    assert groesse["constraints"]["allowedSizes"] == w.GROESSEN_ARM64 + w.GROESSEN_X64
    assert groesse["recommendedSizes"][0] == params["vmSize"]["defaultValue"]


def test_marketplace_richtlinie_300_4_4():
    """Keine Vorbelegung für Benutzernamen, keine einschließende Größenliste,
    location mit resourceGroup().location und ohne allowedValues."""
    params = json.loads(VORLAGE.read_text(encoding="utf-8"))["parameters"]
    assert "defaultValue" not in params["adminUsername"]
    assert "allowedValues" not in params["vmSize"]
    assert params["location"]["defaultValue"] == "[resourceGroup().location]"
    assert "allowedValues" not in params["location"]


def test_knopf_nimmt_den_assistenten_mit():
    for datei in (ROOT / "README.md", ROOT / "docs" / "installation.md"):
        text = datei.read_text(encoding="utf-8")
        assert "createUIDefinitionUri%2F" not in text  # Trenner bleibt unkodiert
        assert "/createUIDefinitionUri/https%3A%2F%2Fraw.githubusercontent.com" in text, datei.name
        assert "createUiDefinition.json" in text, datei.name


def test_marketplace_paket_enthaelt_genau_die_erzeugten_dateien(tmp_path):
    import zipfile
    w = _werkzeug()
    ziel = tmp_path / "paket.zip"
    w.paket(ziel)
    with zipfile.ZipFile(ziel) as z:
        assert sorted(z.namelist()) == ["createUiDefinition.json", "mainTemplate.json"]
        assert z.read("mainTemplate.json").decode() == VORLAGE.read_text(encoding="utf-8")
        assert z.read("createUiDefinition.json").decode() == UI.read_text(encoding="utf-8")


# ── Anfangskennwort ──────────────────────────────────────────────────────────
# Mit einem festen Anfangskennwort wäre eine frisch bereitgestellte VM über ihre
# öffentliche IP erreichbar, bis jemand den Assistenten öffnet. Das Kennwort kommt
# deshalb aus dem Portal — verschlüsselt (protectedSettings), nie über Custom Data, von dem
# Microsoft für Geheimnisse abrät.

def _vorlage():
    return json.loads(VORLAGE.read_text(encoding="utf-8"))


def test_kennwort_ist_securestring_ohne_vorgabe():
    p = _vorlage()["parameters"]["webuiPassword"]
    assert p["type"] == "securestring"
    assert "defaultValue" not in p


def test_kennwort_nur_in_protected_settings():
    """Jede Fundstelle des Parameters liegt in protectedSettings — nicht in
    Custom Data, Variablen, settings oder Ausgaben."""
    v = _vorlage()
    funde = []

    def suchen(o, pfad):
        if isinstance(o, dict):
            for k, w in o.items():
                suchen(w, pfad + [k])
        elif isinstance(o, list):
            for i, w in enumerate(o):
                suchen(w, pfad + [str(i)])
        elif isinstance(o, str) and "parameters('webuiPassword')" in o:
            funde.append(pfad)

    suchen({k: w for k, w in v.items() if k != "parameters"}, [])
    assert funde, "Kennwort wird nirgends übergeben"
    for pfad in funde:
        assert "protectedSettings" in pfad, "/".join(pfad)
    ext = next(r for r in v["resources"] if r["type"] == "Microsoft.Compute/virtualMachines/extensions")
    assert "settings" not in ext["properties"]
    # Das Kennwort erreicht die Shell nur base64-kodiert.
    assert "base64(parameters('webuiPassword'))" in ext["properties"]["protectedSettings"]["commandToExecute"]


def test_vorlage_wartet_auf_das_kennwort():
    w = _werkzeug()
    assert f"'__KENNWORT_WARTEN__', '{w.KENNWORT_WARTEN}'" in _vorlage()["variables"]["customData"]
    assert w.KENNWORT_WARTEN > 0
    assert w.KENNWORT_DATEI in _vorlage()["resources"][-1]["properties"]["protectedSettings"]["commandToExecute"]
    assert w.KENNWORT_DATEI in QUELLE.read_text(encoding="utf-8")


def test_assistent_fragt_kennwort_mit_bestaetigung():
    ui = json.loads(UI.read_text(encoding="utf-8"))["parameters"]
    feld = next(e for e in ui["steps"][0]["elements"] if e["name"] == "webuiPassword")
    assert feld["type"] == "Microsoft.Common.PasswordBox"
    assert feld["options"]["hideConfirmation"] is False
    assert feld["constraints"]["required"] is True
    muster = re.compile(feld["constraints"]["regex"])
    assert muster.match("A!%&()*+,-./:;<=>?@[]^_{|}~9")
    for schlecht in ("kurz1!", "zwölf Zeichen", "Abc'defghijkl", 'Abc"defghijkl', "Abc`defghijkl",
                     "Abc\\defghijkl", "Abc$defghijkl", "Abc#defghijkl", "Abcdefghijk\n"):
        assert not muster.match(schlecht), schlecht


def _kennwort_schritt() -> str:
    """Der runcmd-Block aus cloud-init.yaml, der auf das Kennwort wartet."""
    text = QUELLE.read_text(encoding="utf-8")
    m = re.search(r"  - \|\n((?:    .*\n)*?    fi\n)", text[text.index("webui-kennwort"):])
    assert m, "Kennwort-Schritt nicht gefunden"
    return "\n".join(z[4:] for z in m.group(1).splitlines()) + "\n"


@pytest.mark.skipif(not shutil.which("bash"), reason="bash fehlt")
@pytest.mark.parametrize("kennwort", ["Abcdefgh1234", "A!%&()*+,-./:;<=>?@[]^_{|}~9"])
def test_cloud_init_uebernimmt_kennwort_in_die_env(tmp_path, kennwort):
    datei = tmp_path / "webui-kennwort"
    datei.write_text(kennwort)
    env = tmp_path / ".env"
    env.write_text("WEBUI_SECRET_KEY=x\n")
    skript = (_kennwort_schritt().replace("/etc/exo-gateway/webui-kennwort", str(datei))
              .replace("/opt/exo-gateway/.env", str(env)).replace("__KENNWORT_WARTEN__", "10"))
    r = subprocess.run(["bash", "-ec", skript], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert env.read_text() == f"WEBUI_SECRET_KEY=x\nWEBUI_PASSWORD='{kennwort}'\n"
    assert not datei.exists(), "Kennwortdatei bleibt liegen"


@pytest.mark.skipif(not shutil.which("bash"), reason="bash fehlt")
def test_cloud_init_startet_ohne_kennwort_nicht(tmp_path):
    env = tmp_path / ".env"
    env.write_text("")
    skript = (_kennwort_schritt().replace("/etc/exo-gateway/webui-kennwort", str(tmp_path / "fehlt"))
              .replace("/opt/exo-gateway/.env", str(env)).replace("__KENNWORT_WARTEN__", "5")
              + "echo GESTARTET\n")
    r = subprocess.run(["bash", "-c", skript], capture_output=True, text=True, timeout=30)
    assert r.returncode != 0 and "GESTARTET" not in r.stdout
    assert "WEBUI_PASSWORD" not in env.read_text()


@pytest.mark.skipif(not shutil.which("bash"), reason="bash fehlt")
def test_cloud_init_ohne_wartezeit_laeuft_weiter(tmp_path):
    """azure-vm-setup.ps1 setzt 0: kein Warten, kein Abbruch, admin/admin wie bisher."""
    env = tmp_path / ".env"
    env.write_text("")
    skript = (_kennwort_schritt().replace("/etc/exo-gateway/webui-kennwort", str(tmp_path / "fehlt"))
              .replace("/opt/exo-gateway/.env", str(env)).replace("__KENNWORT_WARTEN__", "0")
              + "echo GESTARTET\n")
    r = subprocess.run(["bash", "-c", skript], capture_output=True, text=True, timeout=10)
    assert r.returncode == 0 and "GESTARTET" in r.stdout


# ── SSH-Schlüssel ─────────────────────────────────────────────────────────────
# Kein reines Textfeld (wer keinen öffentlichen Schlüssel zur Hand hat, käme
# im Assistenten nicht weiter), sondern Microsoft.Compute.CredentialsCombo mit
# „Neues Schlüsselpaar generieren“. Dann ist sshPublicKey LEER und nur
# sshKeyName gesetzt (Learn, CredentialsCombo „Sample output“) — die Vorlage
# muss beide Wege annehmen.

def _ssh_element():
    ui = json.loads(UI.read_text(encoding="utf-8"))["parameters"]
    return ui, next(e for e in ui["steps"][0]["elements"] if e["name"] == "sshZugang")


def test_assistent_bietet_schluesselpaar_an_und_kein_kennwort():
    ui, el = _ssh_element()
    assert el["type"] == "Microsoft.Compute.CredentialsCombo" and el["osPlatform"] == "Linux"
    assert el["options"]["hidePassword"] is True, "Kennwort-Anmeldung per SSH ist abgeschaltet"
    assert ui["outputs"]["adminSshPublicKey"] == "[steps('vm').sshZugang.sshPublicKey]"
    assert ui["outputs"]["sshKeyName"] == "[steps('vm').sshZugang.sshKeyName]"
    # Kein zweites, freies Schlüsselfeld daneben.
    assert not [e for e in ui["steps"][0]["elements"]
                if "ssh" in e["name"].lower() and e["type"] == "Microsoft.Common.TextBox"
                and e["name"] != "sshQuelle"]


def test_vorlage_nimmt_schluessel_als_text_oder_aus_azure():
    v = _vorlage()
    vm = next(r for r in v["resources"] if r["type"] == "Microsoft.Compute/virtualMachines")
    linux = vm["properties"]["osProfile"]["linuxConfiguration"]
    assert linux["disablePasswordAuthentication"] is True
    key = linux["ssh"]["publicKeys"][0]["keyData"]
    assert key.startswith("[if(empty(parameters('adminSshPublicKey')), "), key
    assert "reference(resourceId('Microsoft.Compute/sshPublicKeys', parameters('sshKeyName'))" in key
    assert key.endswith(", parameters('adminSshPublicKey'))]"), key
    # Beide dürfen fehlen — der Assistent liefert je nach Wahl nur einen.
    assert v["parameters"]["adminSshPublicKey"]["defaultValue"] == ""
    assert v["parameters"]["sshKeyName"]["defaultValue"] == ""


def test_neue_installationen_nur_auf_debian_13():
    """Debian 12 ist seit 11.07.2026 nur noch Langzeitunterstützung: Vorlage, Skript, Anleitung und
    cloud-init nennen für Neuinstallationen kein Debian-12-Image."""
    stellen = [ROOT / "deploy" / "azure" / "azuredeploy.json", ROOT / "deploy" / "azure" / "cloud-init.yaml",
               ROOT / "deploy" / "azure" / "createUiDefinition.json", ROOT / "azure-vm-setup.ps1",
               ROOT / "tools" / "azure-vorlage.py"]
    for f in stellen:
        t = f.read_text(encoding="utf-8")
        assert not re.search(r"debian-12|12-arm64|12-gen2|Debian[ -]12\b|bookworm", t, re.I), f"{f.name}: Debian 12 für Neuinstallation"
    vorlage = json.loads((ROOT / "deploy" / "azure" / "azuredeploy.json").read_text(encoding="utf-8"))
    vm = [r for r in vorlage["resources"] if r["type"] == "Microsoft.Compute/virtualMachines"][0]
    assert vm["properties"]["storageProfile"]["imageReference"]["offer"] == "debian-13"
    assert "12" not in re.findall(r"'(\d+)-(?:arm64|gen2)'", vorlage["variables"]["imageSku"])
    t = (ROOT / "azure-vm-setup.ps1").read_text(encoding="utf-8")
    assert set(re.findall(r'return "Debian:(debian-\d+:\d+)-', t)) == {"debian-13:13"}


def _ps_image(groesse: str, image: str = "") -> str:
    """Welches Image nimmt azure-vm-setup.ps1? Führt genau den Auswahlteil des Skripts aus."""
    quelle = (ROOT / "azure-vm-setup.ps1").read_text(encoding="utf-8-sig")
    vorgabe = re.search(r'\[string\]\$VmImage\s*=\s*"([^"]*)"', quelle).group(1)
    teil = quelle[quelle.index("function Get-ImageZurGroesse"):]
    teil = teil[:teil.index("\n", teil.index("if (-not $VmImage)"))]
    code = f"$VmSize = '{groesse}'; $VmImage = '{image or vorgabe}'\n{teil}\nWrite-Output $VmImage"
    p = subprocess.run(["pwsh", "-NoProfile", "-NonInteractive", "-Command", code], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    return p.stdout.strip()


@pytest.mark.skipif(not shutil.which("pwsh"), reason="pwsh nicht installiert")
def test_ps_skript_waehlt_das_image_zur_groesse():
    """Skript und Vorlage entscheiden für jede Größe gleich; -VmImage übersteuert."""
    vorlage = _vorlage()
    for g in ["Standard_B2pls_v2", "Standard_D4ps_v5", "Standard_D2pds_v6", "Standard_D4plds_v5", "standard_d4PS_v5",
              "Standard_B2als_v2", "Standard_D4s_v5", "Standard_NP10s"]:
        assert _ps_image(g) == f"Debian:debian-13:{_image(vorlage, g)}:latest", g
    assert _ps_image("Standard_B2pls_v2", "A:b:c:latest") == "A:b:c:latest"


def test_ps_skript_kennt_dieselben_arm_merkmale():
    quelle = (ROOT / "azure-vm-setup.ps1").read_text(encoding="utf-8-sig")
    assert re.search(r"-match '\(([^)]*)\)'", quelle).group(1).split("|") == _werkzeug().ARM64_MERKMALE
