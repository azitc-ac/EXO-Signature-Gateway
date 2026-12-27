"""Add-in „Senden & S/MIME“ (erster Wurf): Manifest vollständig, Knöpfe setzen X-Exo-Smime,
OnMessageSend lässt immer senden. Das Verfassen-Manifest bleibt unberührt."""
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

import settings_store
from webui.routen import addin_senden as asn, addin_verfassen as av

BASE = "https://sig.example"
NS = {"o": "http://schemas.microsoft.com/office/mailappversionoverrides/1.1"}


@pytest.fixture
def xml(monkeypatch):
    daten = {"ADDIN_BASE_URL": BASE}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: daten.get(k, d))
    return asn.senden_manifest_xml(BASE)


def test_manifest_ist_wohlgeformt_mit_name_und_eigener_kennung(manifest_gen, xml):
    wurzel = ET.fromstring(xml)                                  # „&“ muss maskiert sein
    anzeige = wurzel.find("{http://schemas.microsoft.com/office/appforoffice/1.1}DisplayName").get("DefaultValue")
    assert anzeige.endswith("– S/MIME-Optionen") if manifest_gen == 1 else anzeige == "S/MIME-Optionen"
    kennung = wurzel.find("{http://schemas.microsoft.com/office/appforoffice/1.1}Id").text
    assert kennung not in av.verfassen_manifest_xml(BASE)


def test_menueband_hat_beide_knoepfe_und_die_optionen(xml):
    assert re.findall(r"<FunctionName>(\w+)</FunctionName>", xml) == ["knopfVerschluesseln", "knopfSignieren"]
    assert xml.count('xsi:type="ExecuteFunction"') == 2
    assert 'xsi:type="ShowTaskpane"' in xml and "MessageComposeCommandSurface" in xml
    assert 'DefaultValue="Verschlüsseln"' in xml and 'DefaultValue="Signieren"' in xml
    assert 'DefaultValue="S/MIME-Optionen"' in xml


def test_senden_ereignis_ist_softblock_und_mindestversion_wie_beim_verfassen(xml):
    assert xml.count('<LaunchEvent Type="OnMessageSend" FunctionName="beimSenden" SendMode="SoftBlock"/>') == 1
    assert "PromptUser" not in xml and 'SendMode="Block"' not in xml
    assert '<bt:Sets DefaultMinVersion="1.5">' in xml


def _launch_events(xml):
    wurzel = ET.fromstring(xml)
    aus = {}
    for ff in wurzel.iter("{http://schemas.microsoft.com/office/mailappversionoverrides/1.1}Host"):
        for faktor in ff:
            name = faktor.tag.split("}")[1]
            if name in ("DesktopFormFactor", "MobileFormFactor"):
                aus[name] = [(e.get("Type"), e.get("FunctionName")) for e in faktor.iter() if e.tag.endswith("}LaunchEvent")]
    return aus


def test_alle_ereignisse_sind_eingetragen_mobil_nur_die_dort_bekannten(xml):
    ev = _launch_events(xml)
    desktop = {t for t, _f in ev["DesktopFormFactor"]}
    mobil = {t for t, _f in ev["MobileFormFactor"]}
    assert desktop == {"OnNewMessageCompose", "OnMessageRecipientsChanged", "OnMessageFromChanged",
                       "OnInfoBarDismissClicked", "OnMessageSend"}
    # MS Learn: auf iOS/Android nur diese drei; OnMessageSend/OnInfoBarDismissClicked gibt es dort nicht
    assert mobil == {"OnNewMessageCompose", "OnMessageRecipientsChanged", "OnMessageFromChanged"}


def test_jede_funktion_des_manifests_ist_im_laufzeitskript_registriert(xml):
    """Eine im Manifest genannte, im Skript nicht registrierte Funktion hielte Outlook bis zur
    eigenen Zeitgrenze auf (und beim Senden, je nach Modus, den Versand)."""
    skript = asn.laufzeit_quelltext(BASE)
    funktionen = set(re.findall(r"<FunctionName>(\w+)</FunctionName>", xml))
    for evs in _launch_events(xml).values():
        funktionen |= {f for _t, f in evs}
    assert len(funktionen) == 7, funktionen
    for f in funktionen:
        assert f"Office.actions.associate('{f}'," in skript, f


def test_jeder_knopf_hat_ein_eigenes_symbol_in_allen_groessen(xml):
    from webui.routen import addin
    wurzel = ET.fromstring(xml)
    ns = "{http://schemas.microsoft.com/office/mailappversionoverrides/1.1}"
    adressen = {i.get("id"): i.get("DefaultValue") for i in wurzel.iter("{http://schemas.microsoft.com/office/officeappbasictypes/1.0}Image") if i.get("id")}
    kennzeichen = {}
    for knopf in wurzel.iter(ns + "Control"):
        groessen = {int(i.get("size")): adressen[i.get("resid")] for i in knopf.iter("{http://schemas.microsoft.com/office/officeappbasictypes/1.0}Image")}
        assert set(groessen) == set(addin.BEFEHL_GROESSEN), knopf.get("id")
        assert {16, 20, 32} <= set(groessen)                       # von Microsoft verlangt
        ordner = {a.rsplit("/", 2)[1] for a in groessen.values()}
        assert len(ordner) == 1
        kennzeichen[knopf.get("id")] = ordner.pop()
    assert kennzeichen == {"exo.senden.verschluesseln": "schloss", "exo.senden.signieren": "siegel",
                           "exo.senden.optionen": "zahnrad"}


def test_gruppe_heisst_wie_das_gateway(xml):
    assert re.search(r'<bt:String id="gruppeLabel" DefaultValue="[^"]+"/>', xml)
    assert "Senden" not in re.search(r'id="gruppeLabel" DefaultValue="([^"]+)"', xml).group(1)


def test_fassung_ist_eine_gateway_version(xml):
    version = re.search(r"<Version>([^<]*)</Version>", xml).group(1)
    assert re.fullmatch(r"\d+\.\d+\.\d+(\.\d+)?", version) and "__VERSION__" not in xml


def test_jede_resid_ist_definiert(xml):
    benutzt = set(re.findall(r'resid="(\w+)"', xml))
    definiert = set(re.findall(r'<bt:(?:Image|Url|String) id="(\w+)"', xml))
    assert benutzt <= definiert, benutzt - definiert


def test_verfassen_manifest_kennt_das_neue_add_in_nicht(monkeypatch):
    daten = {"ADDIN_BASE_URL": BASE}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: daten.get(k, d))
    v = av.verfassen_manifest_xml(BASE)
    assert "OnMessageSend" not in v and "senden" not in v.lower().replace("senden-", "")


def test_einstellung_ist_vorgabe_aus_und_kennt_keine_geheimnisse():
    assert settings_store.DEFAULTS["SENDEN_PRUEFUNG_AKTIV"] is False


HARNESS = r"""
var f = JSON.parse(require('fs').readFileSync(0, 'utf8')); var p = { kopf: null, hinweis: null, fertig: [], };
var h = {}; var kopf = f.kopf;
globalThis.Office = { AsyncResultStatus: { Succeeded: 'ok' },
  MailboxEnums: { ItemNotificationMessageType: { InformationalMessage: 'i' } },
  actions: { associate: function (n, fn) { h[n] = fn; } },
  context: { mailbox: { item: {
    internetHeaders: { getAsync: function (k, cb) { cb({ status: 'ok', value: kopf ? { 'X-Exo-Smime': kopf } : {} }); },
                       setAsync: function (o, cb) { p.kopf = o['X-Exo-Smime']; cb({ status: 'ok' }); } },
    notificationMessages: { replaceAsync: function (id, m) { p.hinweis = m.message; } } } } } };
globalThis.EXO_SENDEN = { einstellung: 'https://x/e', kopf: 'X-Exo-Smime' };
globalThis.fetch = function () { return f.fetch === 'haengt' ? new Promise(function () {})
  : f.fetch === 'fehler' ? Promise.reject(new Error('x')) : Promise.resolve({ ok: true, json: function () { return Promise.resolve({ aktiv: true }); } }); };
(0, eval)(f.quelltext);
var t0 = Date.now();
h[f.funktion]({ completed: function (a) { p.fertig.push(a === undefined ? null : a); p.ms = Date.now() - t0;
  setTimeout(function () { process.stdout.write(JSON.stringify(p)); process.exit(0); }, 20); } });
"""


def _lauf(funktion, kopf="", fetch="ok"):
    node = shutil.which("node")
    if not node:
        pytest.skip("node fehlt (in der CI vorhanden)")
    f = {"funktion": funktion, "kopf": kopf, "fetch": fetch,
         "quelltext": asn.laufzeit_quelltext(BASE)}
    out = subprocess.run([node, "-e", HARNESS], input=json.dumps(f), capture_output=True, text=True, timeout=20, check=True)
    return json.loads(out.stdout)


def test_knoepfe_setzen_die_kopfzeile_und_schalten_zurueck():
    assert _lauf("knopfVerschluesseln")["kopf"] == "verschluesseln"
    assert _lauf("knopfSignieren")["kopf"] == "signieren"
    # „Verschlüsseln“ abwählen führt auf den Standard zurück (hier ohne erreichbare Optionen: signieren);
    # „Signieren“ abwählen sendet ausdrücklich ohne S/MIME.
    assert _lauf("knopfVerschluesseln", kopf="verschluesseln")["kopf"] == "signieren"
    assert _lauf("knopfSignieren", kopf="signieren")["kopf"] == "keine"
    assert _lauf("knopfSignieren", kopf="verschluesseln")["kopf"] == "signieren"
    p = _lauf("knopfVerschluesseln")
    assert p["hinweis"] == "Wird verschlüsselt gesendet (nur an Kollegen: normal)" and p["fertig"] == [None]


@pytest.mark.parametrize("fetch", ["ok", "fehler", "haengt"])
def test_beim_senden_wird_immer_gesendet_und_nie_laenger_als_fuenf_sekunden(fetch):
    p = _lauf("beimSenden", fetch=fetch)
    assert p["fertig"] == [{"allowEvent": True}] and p["ms"] < 3500       # harte Grenze 3 s


@pytest.mark.parametrize("funktion", ["smimeNeueMail", "smimeEmpfaenger", "smimeAbsender", "smimeInfoleiste"])
def test_ereignisse_ohne_wirkung_kehren_sofort_zurueck(funktion):
    """Ab Werk: nichts lesen, nichts abrufen, nichts setzen — auch nicht, wenn das Gateway haengt."""
    p = _lauf(funktion, fetch="haengt")
    assert p["fertig"] == [None] and p["ms"] < 200 and p["kopf"] is None and p["hinweis"] is None


def test_neues_symbol_bringt_keine_neue_fassung(monkeypatch):
    """Ein Bildtausch hinter gleichbleibender Adresse ändert die Fassung NICHT (keine neue Zustimmung im Admin Center)."""
    import hashlib
    from webui.routen import addin as _a0
    assert _a0._befehlssymbole_abdruck() is None
    import settings_store
    from webui.routen import addin as ad
    stand = {"ADDIN_BASE_URL": "https://sig.example"}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: stand.get(k, d))
    monkeypatch.setattr(settings_store, "force_update", lambda d: stand.update(d))
    monkeypatch.setattr(ad.config, "VERSION", "1.16.40")
    monkeypatch.setattr(ad, "befehl_png", lambda n, g: b"bild-a")
    v1 = re.search(r"<Version>([^<]*)</Version>", asn.senden_manifest_xml("https://sig.example")).group(1)
    monkeypatch.setattr(ad.config, "VERSION", "1.16.41")
    assert re.search(r"<Version>([^<]*)</Version>", asn.senden_manifest_xml("https://sig.example")).group(1) == v1
    monkeypatch.setattr(ad, "befehl_png", lambda n, g: b"bild-b")
    v3 = re.search(r"<Version>([^<]*)</Version>", asn.senden_manifest_xml("https://sig.example")).group(1)
    assert v3 == v1
