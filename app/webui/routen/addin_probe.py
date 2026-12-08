"""Diagnose-Add-in „EXO Senden-Prüfung“ (Ereignis OnMessageSend).

Zeigt je Outlook-Client, ob ein OnMessageSend-Handler den Nachrichtentext
ändern darf (die Dokumentation von Microsoft sagt dazu nichts). Das Add-in ist von den
regulären getrennt: eigene Kennung, eigener Name, eigene Adressen, kein
Fassungsstand in den Einstellungen. Das Verfassen-Manifest bleibt unberührt —
ein statisches OnMessageSend darin hielte mit SoftBlock/Block jeden Versand an,
sobald Add-in oder Gateway nicht erreichbar sind, und jede Manifest-Änderung
löste bei allen Installationen eine neue Bereitstellung aus.

Ausgeliefert wird es nur, wenn die Umgebungsvariable EXO_PROBE_ONMESSAGESEND=1
im Container gesetzt ist; sonst antworten alle Adressen mit 404. SendMode ist
PromptUser, die Nachricht wird immer gesendet.

Ergebnisse stehen im Protokoll („Senden-Prüfung“).
"""
from __future__ import annotations

import os
import uuid as _uuid
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from webui.deps import log
from webui.hilfen import _addin_base_url
from webui.routen.addin import _NO_STORE

router = APIRouter()

_STATIC = Path(__file__).resolve().parent.parent / "static"
HANDLER_DATEI = _STATIC / "probe_senden.js"

UMGEBUNGSVARIABLE = "EXO_PROBE_ONMESSAGESEND"
NAME = "EXO Senden-Prüfung"
MANIFEST_PFAD = "/addin/probe-senden/manifest.xml"
LAUFZEIT_HTML = "/addin/probe-senden/laufzeit.html"
LAUFZEIT_JS = "/addin/probe-senden/laufzeit.js"
ERGEBNIS_API = "/api/addin/probe-senden/ergebnis"
# Feste Fassung: Das Diagnose-Add-in hat keinen gemerkten Stand (MANIFEST_STAENDE).
FASSUNG = "1.0.0.1"
ERGEBNIS_MAX = 4000
ERGEBNIS_JE_STUNDE = 60

_CORS = {"Access-Control-Allow-Origin": "*"}
_eingaenge: list[float] = []


def aktiv() -> bool:
    return os.environ.get(UMGEBUNGSVARIABLE, "").strip() == "1"


def _nicht_da() -> Response:
    return Response(status_code=404)


def probe_id(hostname: str) -> str:
    """Eigene Kennung — weder die des Verfassen- noch die des Knopf-Add-ins."""
    return str(_uuid.uuid5(_uuid.NAMESPACE_DNS, f"exo-probe-onmessagesend.{hostname}"))


def probe_manifest_xml(base: str) -> str:
    hostname = base.split("://")[-1].split(":")[0]
    kennung = probe_id(hostname)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<OfficeApp
  xmlns="http://schemas.microsoft.com/office/appforoffice/1.1"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xmlns:bt="http://schemas.microsoft.com/office/officeappbasictypes/1.0"
  xsi:type="MailApp">

  <Id>{kennung}</Id>
  <Version>{FASSUNG}</Version>
  <ProviderName>EXO Signature Gateway</ProviderName>
  <DefaultLocale>de-DE</DefaultLocale>
  <DisplayName DefaultValue="{NAME}"/>
  <Description DefaultValue="Diagnose: prüft beim Senden, welche Textänderungen der Client zulässt, und meldet das Ergebnis an das Gateway."/>
  <IconUrl DefaultValue="{base}/addin/icon/32.png"/>
  <HighResolutionIconUrl DefaultValue="{base}/addin/icon/64.png"/>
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
        <bt:Sets DefaultMinVersion="1.12">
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
            <ExtensionPoint xsi:type="LaunchEvent">
              <LaunchEvents>
                <LaunchEvent Type="OnMessageSend" FunctionName="beimSenden" SendMode="PromptUser"/>
              </LaunchEvents>
              <SourceLocation resid="laufzeitHtml"/>
            </ExtensionPoint>
          </DesktopFormFactor>
        </Host>
      </Hosts>

      <Resources>
        <bt:Images>
          <bt:Image id="icon16" DefaultValue="{base}/addin/icon/16.png"/>
          <bt:Image id="icon32" DefaultValue="{base}/addin/icon/32.png"/>
          <bt:Image id="icon80" DefaultValue="{base}/addin/icon/80.png"/>
        </bt:Images>
        <bt:Urls>
          <bt:Url id="laufzeitHtml" DefaultValue="{base}{LAUFZEIT_HTML}"/>
          <bt:Url id="laufzeitJs" DefaultValue="{base}{LAUFZEIT_JS}"/>
        </bt:Urls>
      </Resources>
    </VersionOverrides>
  </VersionOverrides>
</OfficeApp>"""


@router.get(MANIFEST_PFAD)
async def probe_manifest(request: Request):
    if not aktiv():
        return _nicht_da()
    from webui.routen import addin as _addin
    _addin.manifest_abruf_loggen(request, "Senden-Prüfung")
    return Response(content=probe_manifest_xml(_addin_base_url(request)),
                    media_type="application/xml")


@router.get(LAUFZEIT_HTML, response_class=HTMLResponse)
async def probe_laufzeit_html(request: Request):
    if not aktiv():
        return _nicht_da()
    html = (
        "<!DOCTYPE html><html><head><meta charset=\"UTF-8\">"
        '<script src="https://appsforoffice.microsoft.com/lib/1.1/hosted/office.js"></script>'
        f'<script src="{LAUFZEIT_JS}"></script>'
        "</head><body></body></html>"
    )
    return HTMLResponse(content=html, headers={"Cache-Control": _NO_STORE})


def laufzeit_quelltext(base: str) -> str:
    import json
    konf = json.dumps({"api": base + ERGEBNIS_API})
    return f"var EXO_PROBE = {konf};\n" + HANDLER_DATEI.read_text(encoding="utf-8")


@router.get(LAUFZEIT_JS)
async def probe_laufzeit_js(request: Request):
    if not aktiv():
        return _nicht_da()
    return Response(content=laufzeit_quelltext(_addin_base_url(request)),
                    media_type="application/javascript", headers={"Cache-Control": _NO_STORE})


def _erlaubt() -> bool:
    import time
    jetzt = time.monotonic()
    _eingaenge[:] = [t for t in _eingaenge if jetzt - t < 3600]
    if len(_eingaenge) >= ERGEBNIS_JE_STUNDE:
        return False
    _eingaenge.append(jetzt)
    return True


def _text(wert, laenge: int) -> str:
    return " ".join("".join(z if z.isprintable() else " " for z in str(wert)).split())[:laenge]


def _befund_text(name: str, b) -> str:
    """Befund des Textes (nur Zahlen/Wahrheitswerte) als „, vorher[…]“."""
    if not isinstance(b, dict):
        return ""
    teile = [f"{k}={_text(b.get(k), 6)}" for k in ("laenge", "exoId", "exoStart", "markePos", "zitatPos", "markeAmEnde")
             if k in b]
    return f", {name}[" + " ".join(teile) + "]" if teile else ""


def zeile(daten: dict) -> str:
    """Eine Protokollzeile aus dem Ergebnis des Handlers — Werte gekürzt und
    ohne Steuerzeichen (der Aufrufer ist anonym)."""
    c = daten.get("client") if isinstance(daten.get("client"), dict) else {}
    schritte = []
    for s in (daten.get("schritte") if isinstance(daten.get("schritte"), list) else [])[:8]:
        if not isinstance(s, dict):
            continue
        schritte.append(f"{_text(s.get('weg'), 10)}: Aufruf={'ok' if s.get('ok') else 'FEHLER'}, "
                        f"zurückgelesen={_text(s.get('zurueckgelesen'), 5)}"
                        + (f", {_text(s.get('fehler'), 100)}" if s.get("fehler") else "")
                        + _befund_text("vorher", s.get("vorher")) + _befund_text("danach", s.get("danach")))
    sets = c.get("mailbox") if isinstance(c.get("mailbox"), dict) else {}
    return (f"{_text(daten.get('phase'), 10) or '?'} {_text(daten.get('marke'), 30)} — "
            + (f"Format {_text(daten.get('typ'), 6)}, Betriebsart {_text(daten.get('modus'), 8)} — " if daten.get("typ") else "")
            + f"Client {_text(c.get('host'), 20)} {_text(c.get('version'), 30)} "
            f"({_text(c.get('plattform'), 20)}), Mailbox "
            + ",".join(f"{_text(k, 5)}={'ja' if v else 'nein' if v is False else '?'}"
                       for k, v in list(sets.items())[:8])
            + (f" — {_text(daten.get('dauer_ms'), 8)} ms" if daten.get("dauer_ms") is not None else "")
            + (f" — {_text(daten.get('fehler'), 100)}" if daten.get("fehler") else "")
            + (" — " + "; ".join(schritte) if schritte else ""))


@router.post(ERGEBNIS_API)
async def probe_ergebnis(request: Request):
    if not aktiv():
        return _nicht_da()
    import json
    try:
        roh = (await request.body())[:ERGEBNIS_MAX]
        daten = json.loads(roh.decode("utf-8", "replace"))
    except Exception:                                        # noqa: BLE001
        daten = {}
    if isinstance(daten, dict) and _erlaubt():
        log.warning("Senden-Prüfung: %s", zeile(daten))
    return Response(status_code=204, headers=_CORS)
