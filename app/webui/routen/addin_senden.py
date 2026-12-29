"""Add-in „Senden & S/MIME“: Menüband-Knöpfe beim Verfassen und die Prüfung beim Senden.

EIN zusätzliches Add-in mit eigener Kennung für beides, damit der Betreiber nur
einmal bereitstellt und zustimmt. Das Verfassen-Add-in bleibt unberührt.

Stand (erster Wurf): Die Knöpfe „Verschlüsseln“ und „Signieren“ setzen die
Kopfzeile X-Exo-Smime (verschluesseln | signieren | keine); das Gateway
übersetzt sie in #enc bzw. #nodigsig (smime_kopf.py). OnMessageSend (SendMode PromptUser) fragt die Einstellung
SENDEN_PRUEFUNG_AKTIV beim Gateway ab (Vorgabe aus) und lässt die Nachricht in
JEDEM Fall senden — auch bei Fehler oder Zeitüberschreitung (höchstens 3 s).

Das Manifest ist für die absehbaren Ausbaustufen vollständig; Inhalt und
Verhalten kommen vom Gateway (Laufzeit-Skript), sodass eine spätere Änderung
keine neue Bereitstellung braucht, solange das Manifest gleich bleibt.
"""
from __future__ import annotations

import asyncio
import json as _json
import uuid as _uuid
from pathlib import Path
from xml.sax.saxutils import escape as _esc

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

import aenderungsprotokoll
import settings_store
import smime_kopf
import smime_optionen
from webui.deps import _require_admin, client_ip
from webui.hilfen import _addin_base_url
from webui.routen.addin import _NO_STORE

router = APIRouter()

_STATIC = Path(__file__).resolve().parent.parent / "static"
HANDLER_DATEI = _STATIC / "senden_ereignis.js"

MANIFEST_PFAD = "/addin/senden/manifest.xml"
TESTKOPIE_PFAD = "/addin/senden-test/manifest.xml"
LAUFZEIT_HTML = "/addin/senden/laufzeit.html"
LAUFZEIT_JS = "/addin/senden/laufzeit.js"
OPTIONEN_HTML = "/addin/senden/optionen"
OPTIONEN_API = "/api/addin/senden/optionen"
EINSTELLUNG_API = "/api/addin/senden/einstellung"
LAUFZEIT_API = "/api/addin/senden/laufzeit"
ZAEHLER_API = "/api/addin/senden/zaehler"
EREIGNISSE_ADMIN_API = "/api/addin/senden/ereignisse"
from smime_kopf import KOPF      # eine Quelle für Add-in und Gateway
from webui.routen.addin import befehl_icon
_CORS = {"Access-Control-Allow-Origin": "*"}


def addin_id(hostname: str) -> str:
    """Eigene, stabile Kennung — weder die des Verfassen- noch die des Knopf-Add-ins."""
    return str(_uuid.uuid5(_uuid.NAMESPACE_DNS, f"exo-signature-addin-senden.{hostname}"))


def _name() -> str:
    from webui.routen import addin as _addin
    return _addin._manifest_texte()["anbieter"]       # schon XML-maskiert


# Ereignisse des Add-ins (Name im Manifest → Funktion im Laufzeit-Skript). Alle sind seit Fassung
# 1.1.0.0 eingetragen, auch die, die ab Werk nichts tun: Eine spätere Ergänzung im Manifest
# kostet jeden Betreiber ein Aktualisieren und bis zu 72 Stunden Verteilung, das Verhalten
# dagegen kommt bei jedem Start frisch vom Gateway. Die Mobil-Liste ist die Teilmenge, die
# Outlook auf iOS/Android kennt (MS Learn: OnNewMessageCompose, OnMessageRecipientsChanged,
# OnMessageFromChanged; OnMessageSend und OnInfoBarDismissClicked gibt es dort nicht).
EREIGNISSE_DESKTOP = (("OnNewMessageCompose", "smimeNeueMail"),
                      ("OnMessageRecipientsChanged", "smimeEmpfaenger"),
                      ("OnMessageFromChanged", "smimeAbsender"),
                      ("OnInfoBarDismissClicked", "smimeInfoleiste"))
EREIGNISSE_MOBIL = EREIGNISSE_DESKTOP[:3]
SENDEN_MODUS = "SoftBlock"
KNOEPFE = (("verschluesseln", "schloss", "knopfVerschluesseln", "ExecuteFunction"),
           ("signieren", "siegel", "knopfSignieren", "ExecuteFunction"),
           ("optionen", "zahnrad", "", "ShowTaskpane"))


def _knopf_xml(art: str, symbol: str, funktion: str, aktion: str) -> str:
    ziel = (f"<FunctionName>{funktion}</FunctionName>" if aktion == "ExecuteFunction"
            else '<SourceLocation resid="optionenUrl"/>')
    return f"""                  <Control xsi:type="Button" id="exo.senden.{art}">
                    <Label resid="{art}Label"/>
                    <Supertip>
                      <Title resid="{art}Label"/>
                      <Description resid="{art}Info"/>
                    </Supertip>
                    <Icon>
{befehl_icon(symbol, " " * 22)}
                    </Icon>
                    <Action xsi:type="{aktion}">
                      {ziel}
                    </Action>
                  </Control>"""


def _ereignisse_xml(ereignisse, mit_senden: bool) -> str:
    zeilen = [f'                <LaunchEvent Type="{t}" FunctionName="{f}"/>' for t, f in ereignisse]
    if mit_senden:
        # SoftBlock (MS Learn): Ein Fehler des Handlers hält das Senden an, bis er behoben ist;
        # ist das Add-in nicht erreichbar, wird gesendet. „Block“ würde bei einem Ausfall des
        # Gateways JEDES Senden sperren, „PromptUser“ ließe die Nutzer die Meldung wegklicken.
        zeilen.append(f'                <LaunchEvent Type="OnMessageSend" FunctionName="beimSenden" SendMode="{SENDEN_MODUS}"/>')
    return "\n".join(zeilen)


def senden_manifest_xml(base: str) -> str:
    """Manifest des S/MIME-Add-ins. Die Fassung ist die Gateway-Version, mit der sich das Manifest zuletzt inhaltlich
    änderte (wie bei den anderen Add-ins, siehe addin.mit_fassung); das Ausliefern setzt sie auch ohne Abruf von außen
    (addin.manifest_staende_auffrischen)."""
    from webui.routen import addin as _addin
    hostname = base.split("://")[-1].split(":")[0]
    kennung = addin_id(_addin.kennungs_host(hostname))
    # Die Symbole zählen mit: Ein neu gerendertes Bild braucht eine neue Fassung, sonst behält Outlook das alte.
    xml, version = _addin.mit_fassung("_ADDIN_SENDEN_STAND", lambda t: _senden_bauen(base, hostname, kennung, t),
                                      abdruck=_addin._befehlssymbole_abdruck, stellen=3, ohne_abdruck_veraltet=True)
    return xml.replace("__VERSION__", version, 1)


def _senden_bauen(base: str, hostname: str, kennung: str, t: dict) -> tuple[str, str]:
    from webui.routen import addin as _addin
    anbieter = t["anbieter"]
    anzeige = t["name_senden"]
    knoepfe = "\n".join(_knopf_xml(*k) for k in KNOEPFE)
    bilder = "\n".join(_addin.befehl_images(base, n) for n in ("sammel", "schloss", "siegel", "zahnrad", "info"))
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<OfficeApp
  xmlns="http://schemas.microsoft.com/office/appforoffice/1.1"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xmlns:bt="http://schemas.microsoft.com/office/officeappbasictypes/1.0"
  xsi:type="MailApp">

  <Id>{kennung}</Id>
  <Version>__VERSION__</Version>
  <ProviderName>{anbieter}</ProviderName>
  <DefaultLocale>de-DE</DefaultLocale>
  <DisplayName DefaultValue="{anzeige}"/>
  <Description DefaultValue="{t['info_senden']}"/>
  <IconUrl DefaultValue="{base}{_addin.SYMBOL_PFAD}/sammel/32.png"/>
  <HighResolutionIconUrl DefaultValue="{base}{_addin.SYMBOL_PFAD}/sammel/64.png"/>
  <SupportUrl DefaultValue="{base}"/>
  <AppDomains>
    <AppDomain>{hostname}</AppDomain>
  </AppDomains>
  <Hosts>
    <Host Name="Mailbox"/>
  </Hosts>
  <Requirements>
    <Sets>
      <Set Name="Mailbox" MinVersion="1.1"/>
    </Sets>
  </Requirements>
  <FormSettings>
    <Form xsi:type="ItemEdit">
      <DesktopSettings>
        <SourceLocation DefaultValue="{base}{LAUFZEIT_HTML}"/>
      </DesktopSettings>
    </Form>
  </FormSettings>
  <Permissions>ReadWriteItem</Permissions>
  <Rule xsi:type="RuleCollection" Mode="Or">
    <Rule xsi:type="ItemIs" ItemType="Message" FormType="Edit"/>
  </Rule>

  <VersionOverrides
    xmlns="http://schemas.microsoft.com/office/mailappversionoverrides"
    xsi:type="VersionOverridesV1_0">
    <VersionOverrides
      xmlns="http://schemas.microsoft.com/office/mailappversionoverrides/1.1"
      xsi:type="VersionOverridesV1_1">

      <Requirements>
        <bt:Sets DefaultMinVersion="1.5">
          <bt:Set Name="Mailbox"/>
        </bt:Sets>
      </Requirements>

      <Hosts>
        <Host xsi:type="MailHost">
          <Runtimes>
            <Runtime resid="laufzeitHtml">
              <Override type="javascript" resid="laufzeitJs"/>
            </Runtime>
          </Runtimes>
          <DesktopFormFactor>
            <FunctionFile resid="laufzeitHtml"/>
            <ExtensionPoint xsi:type="MessageComposeCommandSurface">
              <OfficeTab id="TabDefault">
                <Group id="exo.senden.group">
                  <Label resid="gruppeLabel"/>
{knoepfe}
                </Group>
              </OfficeTab>
            </ExtensionPoint>
            <ExtensionPoint xsi:type="LaunchEvent">
              <LaunchEvents>
{_ereignisse_xml(EREIGNISSE_DESKTOP, True)}
              </LaunchEvents>
              <SourceLocation resid="laufzeitHtml"/>
            </ExtensionPoint>
          </DesktopFormFactor>
          <MobileFormFactor>
            <ExtensionPoint xsi:type="LaunchEvent">
              <LaunchEvents>
{_ereignisse_xml(EREIGNISSE_MOBIL, False)}
              </LaunchEvents>
              <SourceLocation resid="laufzeitHtml"/>
            </ExtensionPoint>
          </MobileFormFactor>
        </Host>
      </Hosts>

      <Resources>
        <bt:Images>
{bilder}
        </bt:Images>
        <bt:Urls>
          <bt:Url id="laufzeitHtml" DefaultValue="{base}{LAUFZEIT_HTML}"/>
          <bt:Url id="laufzeitJs" DefaultValue="{base}{LAUFZEIT_JS}"/>
          <bt:Url id="optionenUrl" DefaultValue="{base}{OPTIONEN_HTML}"/>
        </bt:Urls>
        <bt:ShortStrings>
          <bt:String id="gruppeLabel" DefaultValue="{t['senden_rubrik']}"/>
          <bt:String id="verschluesselnLabel" DefaultValue="Verschlüsseln"/>
          <bt:String id="signierenLabel" DefaultValue="Signieren"/>
          <bt:String id="optionenLabel" DefaultValue="Einstellungen"/>
        </bt:ShortStrings>
        <bt:LongStrings>
          <bt:String id="verschluesselnInfo" DefaultValue="Diese Nachricht verschlüsselt senden (ein- und ausschalten)."/>
          <bt:String id="signierenInfo" DefaultValue="Diese Nachricht signiert senden (ein- und ausschalten)."/>
          <bt:String id="optionenInfo" DefaultValue="S/MIME-Einstellungen öffnen: Standardwerte und Hinweise."/>
        </bt:LongStrings>
      </Resources>
    </VersionOverrides>
  </VersionOverrides>
</OfficeApp>"""
    return xml, _addin._ohne_adresse(xml, base, hostname, kennung)


def senden_testkopie_xml(base: str) -> str:
    """Dasselbe Manifest unter eigener Kennung und eigenem Anzeigenamen — zum Ausprobieren in EINEM Postfach
    (Benutzerdefiniertes Add-In hinzufügen), ohne die Verteilung an alle abzuwarten. Alles andere entsteht aus
    `senden_manifest_xml`, nicht aus einer zweiten Vorlage; die beiden Ersetzungen müssen je genau eine Stelle treffen."""
    from webui.routen import addin as _addin
    xml = senden_manifest_xml(base)
    hostname = base.split("://")[-1].split(":")[0]
    echt = addin_id(_addin.kennungs_host(hostname))
    test = str(_uuid.uuid5(_uuid.NAMESPACE_DNS, f"exo-signature-addin-senden-test.{_addin.kennungs_host(hostname)}"))
    anzeige = f'<DisplayName DefaultValue="{_addin._manifest_texte()["name_senden"]}"/>'
    js = f'<bt:Url id="laufzeitJs" DefaultValue="{base}{LAUFZEIT_JS}"/>'
    html_url = f'<bt:Url id="laufzeitHtml" DefaultValue="{base}{LAUFZEIT_HTML}"/>'
    html_alt = f'<SourceLocation DefaultValue="{base}{LAUFZEIT_HTML}"/>'
    for alt, neu in ((f"<Id>{echt}</Id>", f"<Id>{test}</Id>"),
                     (anzeige, anzeige.replace('"/>', ' (Test)"/>')),
                     # Die Laufzeit meldet sich dadurch als „<Client>-test“: Test und ausgelieferte Fassung
                     # stehen im Ereigniszähler getrennt.
                     (js, js.replace(LAUFZEIT_JS, LAUFZEIT_JS + "?test=1")),
                     # Auch die Funktionsdatei (Knöpfe, Aufgabenbereich) lädt die Laufzeit der Testkopie: Sie läuft in einer
                     # eigenen Umgebung und meldet sich sonst als ausgelieferte Fassung.
                     (html_url, html_url.replace(LAUFZEIT_HTML, LAUFZEIT_HTML + "?test=1")),
                     (html_alt, html_alt.replace(LAUFZEIT_HTML, LAUFZEIT_HTML + "?test=1"))):
        if xml.count(alt) != 1:
            raise RuntimeError(f"Testkopie: Stelle nicht eindeutig ({alt[:40]})")
        xml = xml.replace(alt, neu)
    return xml


@router.get(TESTKOPIE_PFAD)
async def senden_testkopie(request: Request):
    from webui.routen import addin as _addin
    _addin.manifest_abruf_loggen(request, "Senden & S/MIME (Test)")
    return Response(content=senden_testkopie_xml(_addin_base_url(request)),
                    media_type="application/xml", headers={"Cache-Control": _NO_STORE})


@router.get(MANIFEST_PFAD)
async def senden_manifest(request: Request):
    from webui.routen import addin as _addin
    _addin.manifest_abruf_loggen(request, "Senden & S/MIME")
    return Response(content=senden_manifest_xml(_addin_base_url(request)),
                    media_type="application/xml", headers={"Cache-Control": _NO_STORE})


def _seite(inhalt: str, skript: bool = True, thema: bool = False, testkopie: bool = False) -> str:
    return ("<!DOCTYPE html><html lang=\"de\"><head><meta charset=\"UTF-8\">"
            + ('<script src="/static/office_thema.js"></script><script src="/static/addin_thema.js"></script><link rel="stylesheet" href="/static/dark-mode.css">'
               if thema else "")
            + '<script src="https://appsforoffice.microsoft.com/lib/1.1/hosted/office.js"></script>'
            + (f'<script src="{LAUFZEIT_JS}{"?test=1" if testkopie else ""}"></script>' if skript else "")
            + f"</head><body>{inhalt}</body></html>")


@router.get(LAUFZEIT_HTML, response_class=HTMLResponse)
async def senden_laufzeit_html(request: Request):
    return HTMLResponse(content=_seite("", testkopie=request.query_params.get("test") == "1"),
                        headers={"Cache-Control": _NO_STORE})


_OPTIONEN_SEITE = """
<style>
 body{font-family:'Segoe UI',Arial,sans-serif;font-size:13px;color:#1e293b;background:#fff;padding:14px;margin:0}
 h1{font-size:14px;font-weight:600;color:#0078d4;margin:0 0 10px}
 .karte{margin:0 0 12px;padding:12px 12px 2px;border:1px solid #e2e8f0;border-radius:8px;background:#f8fafc}
 .karte h2{font-size:12px;font-weight:600;color:#64748b;margin:0 0 10px}
 .zeile{margin:0 0 12px}
 label{display:flex;gap:8px;align-items:flex-start;font-weight:600}
 summary{cursor:pointer;color:#64748b;font-size:12px;margin:0 0 10px} :root[data-theme=dark] summary{color:#94a3b8}
 .erklaerung{margin:3px 0 0 24px;color:#64748b;font-size:12px}
 .box{margin:0 0 12px;padding:8px 10px;border:1px solid #fde68a;background:#fffbeb;color:#92400e;border-radius:6px}
 .warnung{margin:5px 0 0 24px;padding:7px 9px;border:1px solid #fcd34d;background:#fef3c7;color:#92400e;border-radius:6px;font-size:12px;font-weight:600}
 .warnung:empty{display:none}
 .warnung::before{content:"⚠️  ";font-weight:700}
 .meldung{margin:3px 0 0 24px;font-size:12px;min-height:1em}
 [data-zustand=ok]{color:#166534} [data-zustand=fehler]{color:#991b1b} [data-zustand=laeuft]{color:#64748b}
 .meldung[data-zustand=fehler]{margin-top:6px;padding:4px 8px;border:1px solid #fca5a5;border-radius:4px;background:#fef2f2;font-weight:600}
 input:disabled+span{color:#6b7280}
 :root[data-theme=dark] .box,:root[data-theme=dark] .warnung{background:#422006;border-color:#854d0e;color:#fde68a}
 :root[data-theme=dark] .erklaerung{color:#94a3b8}
 :root[data-theme=dark] .karte{background:#1e293b;border-color:#334155}
 :root[data-theme=dark] .karte h2{color:#94a3b8}
 :root[data-theme=dark] [data-zustand=ok]{color:#bbf7d0} :root[data-theme=dark] [data-zustand=fehler]{color:#fecaca}
 :root[data-theme=dark] [data-zustand=laeuft]{color:#94a3b8}
 :root[data-theme=dark] .meldung[data-zustand=fehler]{background:#3b1d1d;border-color:#7f1d1d}
 :root[data-theme=dark] h1{color:#60a5fa} :root[data-theme=dark] input:disabled+span{color:#94a3b8}
</style>
<h1>Einstellungen zum Verschlüsseln und Signieren</h1>
<div class="erklaerung" style="margin:0 0 12px"><b>Nur diese eine Mail verschlüsseln?</b> Klick oben auf <b>„Verschlüsseln“</b>, nicht hier. Dann kann nur der Empfänger die
 Mail lesen. {OHNE_ZERTIFIKAT} {INTERN}<b>Der Betreff wird nicht verschlüsselt, Termine und Einladungen auch nicht.</b>
 <a href="/self/hilfe" target="_blank" rel="noopener">Mehr dazu</a></div>
<div id="status" class="meldung" style="margin-left:0"></div>
<button id="anmelden" type="button" style="display:none;margin:0 0 12px;padding:6px 14px;border:0;border-radius:4px;background:#0078d4;color:#fff;font-size:12px;cursor:pointer">Anmelden</button>
<details id="details" style="display:none;font-size:12px;color:#64748b;margin:0 0 12px"><summary>Details</summary><span id="details-text"></span></details>
<div id="aus-hinweis" class="box" style="display:none">Diese Optionen hat deine IT noch nicht freigeschaltet.
 Deine Mails werden wie bisher behandelt.</div>
<div id="rahmen" style="display:none">
<div class="karte"><h2>Für alle meine Mails</h2>
<div class="erklaerung" style="margin:0 0 8px">Jeder Schalter gilt sofort und für jede Mail, die du ab jetzt schreibst.</div>
<div class="zeile"><label><input type="checkbox" id="o-signieren"><span>Alle meine Mails digital signieren</span></label>
 <div class="erklaerung">Der Mailserver signiert jede Mail mit deinem S/MIME-Zertifikat. {SIGNIEREN_INTERN}Deine Signatur mit Name und Telefonnummer bleibt gleich.</div>
 <div id="z-signieren" class="erklaerung" style="display:none">Das hat deine IT festgelegt.</div>
 <div id="m-signieren" class="meldung"></div></div>
<div class="zeile" id="r-verschluesseln" style="display:none"><label><input type="checkbox" id="o-verschluesseln" disabled><span>Alle meine Mails nach außen verschlüsseln</span></label>
 <div class="erklaerung" id="t-verschluesseln"></div>
 <div id="m-verschluesseln" class="meldung"></div></div>
</div>
<div class="karte"><h2>Beim Schreiben</h2>
<div class="zeile"><label><input type="checkbox" id="o-hinweise"><span>Beim Schreiben anzeigen, wie die Mail gesendet wird</span></label>
 <div class="erklaerung" id="t-hinweise">Schaltet alle Hinweise unter „Mehr“ gemeinsam.</div>
 <div id="m-hinweise" class="meldung"></div></div>
<details id="mehr"><summary>Mehr</summary>
<div class="zeile"><label><input type="checkbox" id="o-zertifikatshinweis"><span>Anzeigen, bei wem Verschlüsseln klappt</span></label>
 <div class="erklaerung">Zeigt beim Schreiben, für wen ein S/MIME-Zertifikat vorliegt.</div>
 <div id="z-zertifikatshinweis" class="erklaerung" style="display:none">Das hat deine IT festgelegt.</div>
 <div id="m-zertifikatshinweis" class="meldung"></div></div>
<div class="zeile"><label><input type="checkbox" id="o-hinweis_art"><span>Hinweis „Wird digital signiert gesendet“ oder „Wird verschlüsselt gesendet“ über der Mail zeigen</span></label>
 <div id="m-hinweis_art" class="meldung"></div></div>
<div class="zeile"><label><input type="checkbox" id="o-hinweis_ohne"><span>Hinweis „Wird ohne S/MIME gesendet“ über der Mail zeigen</span></label>
 <div class="erklaerung">Die Mail wird weder digital signiert noch verschlüsselt.</div>
 <div id="m-hinweis_ohne" class="meldung"></div></div>
</details>
</div>
</div>
{PORTAL_LINK}<div id="info"></div>
"""


# Steht außerhalb von #rahmen: „Verschlüsseln“ und damit das Portal gibt es auch ohne freigeschaltete Optionen.
_PORTAL_LINK = """<div id="portal-link" class="zeile"><a href="/self?zeige=portal" target="_blank" rel="noopener">Meine verschlüsselten Portal-Nachrichten</a>
 <div class="erklaerung" style="margin-left:0">Zeigt, ob der Empfänger sie gelesen oder beantwortet hat.</div></div>
"""


@router.get(OPTIONEN_HTML, response_class=HTMLResponse)
async def senden_optionen():
    """Aufgabenbereich „S/MIME-Optionen“: persönliche Wahl der Standardwerte."""
    return HTMLResponse(
        content=_seite(_OPTIONEN_SEITE.replace("{INTERN}", (smime_optionen.intern_satz() + " ").lstrip())
                       .replace("{PORTAL_LINK}", _PORTAL_LINK if smime_optionen.portal_aktiv() else "")
                       .replace("{SIGNIEREN_INTERN}", (smime_optionen.signieren_intern_satz() + " ").lstrip())
                       .replace("{OHNE_ZERTIFIKAT}", smime_optionen.ohne_zertifikat_satz()) + f'<script src="/static/addin_dialog.js?v={config_version()}"></script>'
                       f'<script src="/static/hinweis_schalter.js?v={config_version()}"></script>'
                       f'<link rel="stylesheet" href="/static/addin_info.css?v={config_version()}">'
                       f'<script src="/static/addin_info.js?v={config_version()}"></script>'
                       f'<script src="/static/senden_optionen.js?v={config_version()}"></script>',
                       thema=True),
        headers={"Cache-Control": _NO_STORE})


def config_version() -> str:
    """Fassung des Gateways, die das ausgelieferte Skript als seine eigene meldet."""
    import config
    return str(config.VERSION)


def laufzeit_quelltext(base: str, testkopie: bool = False) -> str:
    """MSAL + Konfiguration + Anmelde-Baustein + Handler in EINER Datei (Classic lädt keine
    Importe). Dieselbe stille Anmeldung wie das Verfassen-Add-in: NAA über die Bootstrap-App,
    die Umleitung `brk-multihub://<Host>` hängt am Host, nicht an der Add-in-Kennung."""
    import sig_thread
    from webui.routen import addin_verfassen as _av
    konf = _json.dumps({**_av.naa_konfiguration(), "einstellung": base + EINSTELLUNG_API,
                        "kopf": KOPF, "identkopf": _av.exchange_identitaet.KOPF,
                        "api": base + _av.SIGNATUR_API, "vorlagekopf": sig_thread.VORLAGE_KOPF,
                        "zusatzkopf": sig_thread.ZUSATZ_KOPF, "handkopf": sig_thread.HAND_KOPF,
                        "laufzeit": base + LAUFZEIT_API, "zaehler": base + ZAEHLER_API, "optionen": base + OPTIONEN_API,
                        "zertifikate": base + _av.ZERTIFIKATE_API,
                        "fassung": config_version(),
                        "betreff": smime_kopf.betreff_ausloeser(),
                        "smimeOpt": smime_optionen.aktiv(),
                        "internNormal": settings_store.get("ENC_INTERN_NORMAL") is True,
                        "internUnsigniert": smime_optionen.intern_unsigniert(),
                        **({"test": True} if testkopie else {}),
                        "meldung": base + _av.MELDUNG_API})
    return (_av.MSAL_DATEI.read_text(encoding="utf-8")
            + f"\n;var EXO_SENDEN = {konf};\n"
            + _av.ANMELDUNG_DATEI.read_text(encoding="utf-8") + "\n;"
            + HANDLER_DATEI.read_text(encoding="utf-8"))


@router.get(LAUFZEIT_JS)
async def senden_laufzeit_js(request: Request):
    return Response(content=laufzeit_quelltext(_addin_base_url(request), request.query_params.get("test") == "1"),
                    media_type="application/javascript", headers={"Cache-Control": _NO_STORE})


@router.get(EINSTELLUNG_API)
async def senden_einstellung():
    """Nur der Schalter — für den Handler beim Senden, ohne Anmeldung (3-s-Grenze)."""
    aktiv = settings_store.get("SENDEN_PRUEFUNG_AKTIV") is True
    return JSONResponse({"aktiv": aktiv}, headers={**_CORS, "Cache-Control": _NO_STORE})


_CORS_ANMELDUNG = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "Authorization",
                   "Access-Control-Allow-Methods": "GET, OPTIONS", "Access-Control-Max-Age": "600"}


_CORS_OPTIONEN = {"Access-Control-Allow-Origin": "*",
                  "Access-Control-Allow-Headers": "Authorization, Content-Type, X-Exo-Exchange-Identitaet, X-Addin-Session",
                  "Access-Control-Allow-Methods": "GET, POST, OPTIONS", "Access-Control-Max-Age": "600"}


def optionen_antwort(email: str) -> dict:
    """Optionen des Nutzers für Add-in und Aufgabenbereich: Wert, ob änderbar, Hauptschalter."""
    import smime_optionen as so
    b = so.betreiber()
    w = so.wirksam(email)
    aus = {n: {"wert": w[n], "aenderbar": b["optionen"][n]["aenderbar"]} for n in so.ALLE}
    # Ohne Portal ausgegraut mit Hinweis; mit Portal wählbar, beim Einschalten zeigt die Oberfläche die Achtung-Zeile.
    aus["verschluesseln"]["hinweis"] = so.VERSCHLUESSELN_ACHTUNG if so.portal_aktiv() else ""
    return {"aktiv": b["aktiv"], "optionen": aus, "stand": so.stand()}


@router.options(OPTIONEN_API)
async def senden_optionen_vorab():
    return Response(status_code=204, headers=_CORS_OPTIONEN)


async def _optionen_nutzer(request: Request) -> str:
    """Adresse des Angemeldeten: Token/Exchange-Identität des Add-ins, sonst dieselbe Sitzung wie die
    Self-Service-Seite (Cookie oder X-Addin-Session) — der Reiter in /self ruft dieselben Endpunkte. Nur eine
    Adresse zählt (das Notfall-Login „admin“ scheidet aus)."""
    from webui.deps import _get_session_user
    from webui.routen.addin_verfassen import anmelde_adresse
    email = await anmelde_adresse(request)
    if "@" in email:
        aenderungsprotokoll.wer(email, "self")
        return email
    if request.headers.get("authorization"):
        return ""                      # ein mitgeschickter, ungültiger Token wird nicht durch eine Sitzung ersetzt
    benutzer = (_get_session_user(request) or "").strip().lower()
    return benutzer if "@" in benutzer and len(benutzer) <= 254 else ""


@router.get(OPTIONEN_API)
async def senden_optionen_lesen(request: Request):
    email = await _optionen_nutzer(request)
    if "@" not in email:
        return JSONResponse({"detail": "Nicht angemeldet"}, status_code=401, headers=_CORS_OPTIONEN)
    return JSONResponse(await asyncio.to_thread(optionen_antwort, email),
                        headers={**_CORS_OPTIONEN, "Cache-Control": _NO_STORE})


@router.post(OPTIONEN_API)
async def senden_optionen_speichern(request: Request):
    """Persönliche Abweichungen speichern: {"signieren": bool, "zertifikatshinweis": bool, …}.
    Die Adresse stammt aus der Anmeldung. 403 bei einer Option, die der Betreiber sperrt (auch
    „verschluesseln“ ohne Portal), 400 bei Unbekanntem oder Nicht-Boolschem, 507 an der Obergrenze."""
    import smime_optionen as so
    email = await _optionen_nutzer(request)
    if "@" not in email:
        return JSONResponse({"detail": "Nicht angemeldet"}, status_code=401, headers=_CORS_OPTIONEN)
    try:
        werte = await request.json()
    except Exception:
        werte = None
    if not isinstance(werte, dict) or len(werte) > 8:
        return JSONResponse({"detail": "Ungültige Angabe"}, status_code=400, headers=_CORS_OPTIONEN)
    try:
        await asyncio.to_thread(so.setzen, email, werte)
    except PermissionError:
        return JSONResponse({"detail": "Vom Betreiber nicht freigegeben"}, status_code=403, headers=_CORS_OPTIONEN)
    except ValueError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=400, headers=_CORS_OPTIONEN)
    except OverflowError:
        return JSONResponse({"detail": "Speicher voll"}, status_code=507, headers=_CORS_OPTIONEN)
    return JSONResponse(await asyncio.to_thread(optionen_antwort, email),
                        headers={**_CORS_OPTIONEN, "Cache-Control": _NO_STORE})


@router.options(LAUFZEIT_API)
async def senden_laufzeit_vorab():
    return Response(status_code=204, headers=_CORS_ANMELDUNG)


@router.get(LAUFZEIT_API)
async def senden_laufzeit_melden(request: Request):
    """Das Senden-Add-in meldet, welche Fassung seines Codes Outlook ausführt (`js`) und auf
    welchem Client (`client`). Die Adresse stammt aus dem Token. Festgehalten wird es im selben
    Speicher wie beim Verfassen-Add-in (addin_laufzeit), unter „<Client>-senden“. Nur Anmeldung
    per Token; Konten auf Exchange lokal ohne Token melden sich hier nicht."""
    import addin_laufzeit
    import sso as sso_mod
    from webui.routen.addin_verfassen import _plattform
    kopf = request.headers.get("authorization") or ""
    claims = sso_mod.verify_access_token(kopf[7:].strip()) if kopf[:7].lower() == "bearer " else None
    email = ((claims or {}).get("preferred_username") or (claims or {}).get("upn") or "").strip().lower()
    if not claims or "@" not in email:
        return JSONResponse({"detail": "Nicht angemeldet"}, status_code=401, headers=_CORS_ANMELDUNG)
    gemerkt = await asyncio.to_thread(addin_laufzeit.gesehen, email, _plattform(request) + addin_laufzeit.SENDEN,
                                      request.query_params.get("js"), ip=client_ip(request, ""))
    return JSONResponse({"gemerkt": bool(gemerkt)}, headers={**_CORS_ANMELDUNG, "Cache-Control": _NO_STORE})


# Mengengerüst: Jede Laufzeit meldet höchstens einmal je Sekunde. 1000 Nutzer × ~20 Verfassen am Tag × ~5 Ereignisse
# sind ~100.000 Meldungen am Tag, im Mittel ~1,2 je Sekunde, zu Arbeitsbeginn ein Vielfaches (Spitze gedacht bis ~15 je
# Sekunde). Der Endpunkt ist unangemeldet und darf kein Hebel sein: Obergrenze für das ganze Gateway UND je Quelladresse.
# Darüber 429 (der Handler ignoriert es).
_zaehler_minute = {"minute": 0, "n": 0, "quellen": {}}
ZAEHLER_JE_MINUTE = 3000         # ganzes Gateway (50 je Sekunde, über dem Mehrfachen der erwarteten Spitze)
ZAEHLER_JE_QUELLE_MINUTE = 600   # je Quelladresse (10 je Sekunde; Büro hinter einer Adresse, Handler sendet je Laufzeit ≤ 1/s)
ZAEHLER_MAX_QUELLEN = 5000       # so viele Quelladressen je Minute führt der Speicher; weitere zählen gemeinsam


@router.options(ZAEHLER_API)
async def senden_zaehler_vorab():
    return Response(status_code=204, headers=_CORS_ZAEHLER)


_CORS_ZAEHLER = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "Content-Type",
                 "Access-Control-Allow-Methods": "POST, OPTIONS"}


@router.post(ZAEHLER_API)
async def senden_zaehler(request: Request):
    """Ereigniszähler des Senden-Add-ins ({client, z: {neueMail: n, …}}). Ohne Anmeldung, ohne Adresse:
    nur Zähler je Ereignis und Client (addin_ereignisse). Begrenzt: Obergrenze je Minute für das ganze
    Gateway, nur bekannte Ereignisse, höchstens 20 Clients je Tag."""
    import time
    import addin_ereignisse
    minute = int(time.time() // 60)
    if _zaehler_minute["minute"] != minute:
        _zaehler_minute.update(minute=minute, n=0, quellen={})
    quelle = client_ip(request)
    quellen = _zaehler_minute.setdefault("quellen", {})
    if quelle not in quellen and len(quellen) >= ZAEHLER_MAX_QUELLEN:
        quelle = "andere"
    quellen[quelle] = quellen.get(quelle, 0) + 1
    _zaehler_minute["n"] += 1
    if _zaehler_minute["n"] > ZAEHLER_JE_MINUTE or quellen[quelle] > ZAEHLER_JE_QUELLE_MINUTE:
        return Response(status_code=429, headers=_CORS_ZAEHLER)
    try:
        daten = await request.json()
    except Exception:                                        # noqa: BLE001
        daten = {}
    if not isinstance(daten, dict):
        daten = {}
    await asyncio.to_thread(addin_ereignisse.zaehlen, daten.get("client"), daten.get("z"))
    return Response(status_code=204, headers=_CORS_ZAEHLER)


@router.get(EREIGNISSE_ADMIN_API)
async def senden_ereignisse_heute(_user: str = Depends(_require_admin)):
    """Für die Verwaltung: Ereigniszähler des Tages, damit sichtbar ist, ob die Handler laufen."""
    import addin_ereignisse
    return JSONResponse(await asyncio.to_thread(addin_ereignisse.heute), headers={"Cache-Control": _NO_STORE})
