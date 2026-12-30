"""Verfassen-Add-in: fügt die Gateway-Signatur beim Öffnen einer NEUEN Mail ein.

Ein zweites, vom bisherigen getrenntes Add-in mit eigener Kennung — zwei
Manifeste: Das bisherige (Einstellen,
Lese-Knopf) bleibt unangetastet; dieses hier läuft über ein Start-Ereignis.
Grund für die Trennung: Bei Event-Add-ins verlangt JEDE Manifest-Änderung eine
neue Admin-Zustimmung, und bis dahin sind die Nutzer vom Add-in gesperrt
(MS Learn, „Activate add-ins with events" → „Deploy manifest updates").

Aufbau nach Microsofts Beispielen „Outlook-Event-SSO-NAA" und
„outlook-set-signature":

- `OnNewMessageCompose` (Mailbox 1.10) — feuert auch bei Antworten und
  Weiterleitungen. Das Skript fügt NUR bei neuen Mails ein: In Antworten
  entscheidet das Gateway (Antwort-Signatur ab der 2. eigenen Mail im Verlauf),
  und das kann das Add-in nicht wissen.
- Anmeldung per NAA (MSAL `createNestablePublicClientApplication`,
  `acquireTokenSilent`). Ein Anmeldefenster ist im Ereignis nicht erlaubt
  (`displayDialogAsync` gesperrt) — klappt es still nicht, erscheint ein Hinweis
  in der Mail und es wird nichts eingefügt.
- Classic Outlook lädt NUR die JavaScript-Datei (ohne HTML, ohne Importe), die
  übrigen Clients die HTML-Seite. Deshalb liefert /addin/verfassen/laufzeit.js
  MSAL und Handler in EINER Datei. Für SSO in Classic muss genau diese Adresse
  in /.well-known/microsoft-officeaddins-allowed.json stehen.
- Event-Add-ins starten nur, wenn ein Admin sie bereitgestellt hat.
- Outlook auf iOS/Android (ab 4.2352.0): `MobileFormFactor` mit demselben
  Ereignis und derselben HTML-Laufzeit. Mobil kennt offiziell nur Mailbox 1.5,
  die hier benutzten APIs (`getComposeTypeAsync`, `disableClientSignatureAsync`,
  `setSignatureAsync`) sind dort für Ereignisse freigeschaltet — deshalb
  verlangt das Manifest 1.5 statt 1.10 (MS Learn, „Implement event-based
  activation in Outlook mobile add-ins"). Das Ereignis selbst gibt es auf dem
  Desktop erst ab 1.10; ältere Desktop-Clients bekommen es nicht. Der Handler
  prüft die APIs trotzdem selbst, statt sich auf die Versionsangabe zu
  verlassen. NAA ist auf iOS/Android ab 4.2433.0 allgemein verfügbar.

Seit v1.11.56 zwei weitere Ereignisse, gleiche Laufzeit, gleicher Ablauf
(`signaturSetzen` im Skript):
- `OnMessageRecipientsChanged` (Mailbox 1.11; mobil ab 4.2425.0) — interne
  Signatur, solange alle Empfänger intern sind (intern.py), sonst die normale.
- `OnMessageFromChanged` (Mailbox 1.13; mobil ab 4.2502.0) — wechselt jemand
  die Von-Adresse auf ein geteiltes Postfach, gilt dessen Signatur.
Beide stehen im selben Manifest-Update, damit Kunden nur EINMAL neu bestätigen
müssen. Clients ohne das Ereignis feuern es nicht; die Mindestversion bleibt
1.5, sonst lüde Outlook mobil das Add-in gar nicht.

Seit v1.12.77 ein Rückfall für Konten auf Exchange LOKAL (Hybrid-Nutzer ohne
Hybrid Modern Auth): Dort gibt es kein NAA, und MSAL scheitert im klassischen
Outlook mit `crypto_nonexistent`. Das Skript holt dann das
Exchange-Identitätstoken (`getUserIdentityTokenAsync`) und schickt es im Kopf
`X-Exchange-Identitaet`; geprüft wird es in `exchange_identitaet` (Signatur
gegen das Metadaten-Dokument der in EWS_ONPREM_URL eingetragenen Exchange,
aud, Zeiten, Version, Zuordnung NUR zu Hybrid-Nutzern). NAA bleibt der erste
Weg; ein Konto in Exchange Online nimmt den Rückfall nie.

Voraussetzung an der Bootstrap-App (Entra): SPA-Umleitung brk-multihub://<host>,
API-URI api://<client-id> mit Bereich access_as_user, die App selbst als
vorab berechtigter Client, requestedAccessTokenVersion = 2.
"""
from __future__ import annotations

import texte
import asyncio
import json as _json
import uuid as _uuid
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response

import addin_abbruch
import addin_block
import addin_laufzeit
import addin_umstieg
import exchange_identitaet
import graph_client
import mailbox_match
import settings_store
import smime_optionen
import signature_engine
import sso as sso_mod

from webui.deps import client_ip, log
from webui.hilfen import _addin_base_url
from webui.routen.addin import (
    _NO_STORE, KNOPF_FORM_PFAD, OUTLOOK_SIGNATUR_MAX, _addin_cfg, _lokal_gesehen,
    _ohne_adresse, markiert, signatur_fuer_outlook, signatur_zu_gross,
    verfassen_bild_url, verfassen_bilder,
)

router = APIRouter()

_STATIC = Path(__file__).resolve().parent.parent / "static"
MSAL_DATEI = _STATIC / "vendor" / "msal-browser-3.30.0.min.js"
HANDLER_DATEI = _STATIC / "verfassen_ereignis.js"
# Stille Anmeldung (NAA → Exchange-Identitätstoken), gemeinsam mit /self.
ANMELDUNG_DATEI = _STATIC / "addin_anmeldung.js"

LAUFZEIT_JS = "/addin/verfassen/laufzeit.js"
LAUFZEIT_HTML = "/addin/verfassen/laufzeit.html"
# Generation 2 des Manifests: Ereignisse UND ein Knopf mit Aufgabenbereich. Beide Generationen bekommen dasselbe
# Skript; der Pfad ist nur ein Etikett (EXO_MANIFEST_GEN), an dem das Gateway erkennt, welches Manifest ein
# Postfach hat. Die Fassung des Skripts taugt dafür nicht: Sie ist auch mit altem Manifest immer aktuell.
LAUFZEIT_JS_G2 = "/addin/verfassen/g2/laufzeit.js"
LAUFZEIT_HTML_G2 = "/addin/verfassen/g2/laufzeit.html"
# Welche Generation ausgeliefert wird: addin_umstieg.MANIFEST_GENERATION.
SIGNATUR_API = "/api/addin/verfassen/signatur"
ZERTIFIKATE_API = "/api/addin/verfassen/zertifikate"
MELDUNG_API = "/api/addin/meldung"


def addin_id(hostname: str) -> str:
    """Eigene, stabile Kennung — NICHT die des bisherigen Add-ins."""
    return str(_uuid.uuid5(_uuid.NAMESPACE_DNS, f"exo-signature-addin-verfassen.{hostname}"))


@router.get("/addin/verfassen/manifest.xml")
async def verfassen_manifest(request: Request):
    from webui.routen import addin as _addin
    _addin.manifest_abruf_loggen(request, "Verfassen")
    return Response(content=verfassen_manifest_xml(_addin_base_url(request)),
                    media_type="application/xml")


def verfassen_manifest_xml(base: str) -> str:
    """Manifest des Verfassen-Add-ins; setzt dabei die Fassung (siehe
    addin.manifest_staende_auffrischen)."""
    hostname = base.split("://")[-1].split(":")[0]
    from webui.routen import addin as _addin
    kennung = addin_id(_addin.kennungs_host(hostname))
    xml, version = _addin.mit_fassung("_ADDIN_VERFASSEN_STAND",
                                      lambda t: _verfassen_bauen(base, hostname, kennung, t))
    return xml.replace("__VERSION__", version, 1)


# Knopf in der Verfassen-Leiste (nur Generation 2). Bilder über verf16/32/80: Classic lädt die Bilder eines
# Manifests nur, wenn ein Knopf sie benutzt — ohne Knopf zeigt die Infoleiste das Standardzeichen.
_KNOPF_G2 = """
            <ExtensionPoint xsi:type="MessageComposeCommandSurface">
              <OfficeTab id="TabDefault">
                <Group id="exo.verf.group">
                  <Label resid="verfRubrik"/>
                  <Control xsi:type="Button" id="exo.verf.btn">
                    <Label resid="verfKnopf"/>
                    <Supertip>
                      <Title resid="verfKnopf"/>
                      <Description resid="verfInfo"/>
                    </Supertip>
                    <Icon>
                      <bt:Image size="16" resid="verf16"/>
                      <bt:Image size="32" resid="verf32"/>
                      <bt:Image size="80" resid="verf80"/>
                    </Icon>
                    <Action xsi:type="ShowTaskpane">
                      <SourceLocation resid="verfBereich"/>
                    </Action>
                  </Control>
                </Group>
              </OfficeTab>
            </ExtensionPoint>"""


def _verfassen_bauen(base: str, hostname: str, kennung: str, t: dict) -> tuple[str, str]:
    g2 = int(t["gen"]) >= 2
    laufzeit_html, laufzeit_js = (LAUFZEIT_HTML_G2, LAUFZEIT_JS_G2) if g2 else (LAUFZEIT_HTML, LAUFZEIT_JS)
    funktionsdatei = '\n            <FunctionFile resid="laufzeitHtml"/>' if g2 else ""
    knopf = _KNOPF_G2 if g2 else ""
    bereich = f'\n          <bt:Url id="verfBereich" DefaultValue="{base}{KNOPF_FORM_PFAD}"/>' if g2 else ""
    texte_g2 = f"""
        <bt:ShortStrings>
          <bt:String id="verfRubrik" DefaultValue="{t['verf_rubrik']}"/>
          <bt:String id="verfKnopf" DefaultValue="{t['verf_knopf']}"/>
        </bt:ShortStrings>
        <bt:LongStrings>
          <bt:String id="verfInfo" DefaultValue="{t['verf_info']}"/>
        </bt:LongStrings>""" if g2 else ""
    # FormSettings bleibt in beiden Generationen gleich: Aus dieser Adresse bildet Exchange das `aud` des
    # Identitätstokens (_aud_erwartet).
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<OfficeApp
  xmlns="http://schemas.microsoft.com/office/appforoffice/1.1"
  xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
  xmlns:bt="http://schemas.microsoft.com/office/officeappbasictypes/1.0"
  xsi:type="MailApp">

  <Id>{kennung}</Id>
  <Version>__VERSION__</Version>
  <ProviderName>{t['anbieter']}</ProviderName>
  <DefaultLocale>de-DE</DefaultLocale>
  <DisplayName DefaultValue="{t['name_verfassen']}"/>
  <Description DefaultValue="{t['info_name_verfassen']}"/>
  <IconUrl DefaultValue="{verfassen_bild_url(base, 32)}"/>
  <HighResolutionIconUrl DefaultValue="{verfassen_bild_url(base, 64)}"/>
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
          <DesktopFormFactor>{funktionsdatei}
            <ExtensionPoint xsi:type="LaunchEvent">
              <LaunchEvents>
                <LaunchEvent Type="OnNewMessageCompose" FunctionName="beimVerfassen"/>
                <LaunchEvent Type="OnMessageRecipientsChanged" FunctionName="beiEmpfaengern"/>
                <LaunchEvent Type="OnMessageFromChanged" FunctionName="beiAbsender"/>
              </LaunchEvents>
              <SourceLocation resid="laufzeitHtml"/>
            </ExtensionPoint>{knopf}
          </DesktopFormFactor>
          <MobileFormFactor>
            <ExtensionPoint xsi:type="LaunchEvent">
              <LaunchEvents>
                <LaunchEvent Type="OnNewMessageCompose" FunctionName="beimVerfassen"/>
                <LaunchEvent Type="OnMessageRecipientsChanged" FunctionName="beiEmpfaengern"/>
                <LaunchEvent Type="OnMessageFromChanged" FunctionName="beiAbsender"/>
              </LaunchEvents>
              <SourceLocation resid="laufzeitHtml"/>
            </ExtensionPoint>
          </MobileFormFactor>
        </Host>
      </Hosts>

      <Resources>
        <bt:Images>
{verfassen_bilder(base)}
        </bt:Images>
        <bt:Urls>
          <bt:Url id="laufzeitHtml" DefaultValue="{base}{laufzeit_html}"/>
          <bt:Url id="laufzeitJs" DefaultValue="{base}{laufzeit_js}"/>{bereich}
        </bt:Urls>{texte_g2}
      </Resources>
    </VersionOverrides>
  </VersionOverrides>
</OfficeApp>"""
    return xml, _ohne_adresse(xml, base, hostname, kennung)


@router.get(LAUFZEIT_HTML, response_class=HTMLResponse)
async def verfassen_laufzeit_html():
    """Seite für OWA, neues Outlook und Mac — Classic lädt nur das Skript."""
    return _laufzeit_seite(LAUFZEIT_JS)


@router.get(LAUFZEIT_HTML_G2, response_class=HTMLResponse)
async def verfassen_laufzeit_html_g2():
    return _laufzeit_seite(LAUFZEIT_JS_G2)


def _laufzeit_seite(skript: str) -> HTMLResponse:
    html = (
        "<!DOCTYPE html><html><head><meta charset=\"UTF-8\">"
        '<script src="https://appsforoffice.microsoft.com/lib/1.1/hosted/office.js"></script>'
        f'<script src="{skript}"></script>'
        "</head><body></body></html>"
    )
    return HTMLResponse(content=html, headers={"Cache-Control": _NO_STORE})


def naa_konfiguration() -> dict:
    """MSAL-Angaben für NAA — dieselben für das Verfassen-Add-in und den Tab."""
    import config as _config
    client_id = (settings_store.get("BOOTSTRAP_CLIENT_ID") or "").strip()
    tenant = (settings_store.get("TENANT_ID") or getattr(_config, "TENANT_ID", "") or "").strip()
    return {
        "clientId": client_id,
        "authority": f"https://login.microsoftonline.com/{tenant or 'organizations'}",
        "scope": sso_mod.addin_api_scope(),
    }


def naa_seitenangaben() -> dict:
    """Vorlagenkontext für die stille Anmeldung einer SEITE des Knopf-Add-ins —
    Aufgabenbereich/Tab `/self` und Verfassen-Aufgabenbereich `/addin/compose`:
    MSAL-Datei und NAA-Angaben samt Tausch-Endpunkt (`tab_sitzung`) und Kopf
    für das Exchange-Identitätstoken. EINE Quelle für beide Seiten, damit
    /addin/compose nicht nur das Anmeldefenster kennt."""
    return {"msal_url": "/static/vendor/" + MSAL_DATEI.name,
            "naa": {**naa_konfiguration(), "sitzung": TAB_SITZUNG_API,
                    "identkopf": exchange_identitaet.KOPF}}


def _konfiguration(base: str) -> dict:
    # Absolut: Relative Adressen gehen in der JS-only-Laufzeit nicht (MS Learn).
    import sig_thread
    import html as _html
    # Name der App, wie sie in Outlook unter „Apps“ steht (Teams-Paket name.short) —
    # für den Hinweis auf dem Handy, wo man die Signatur ändert.
    from webui.routen import addin as _addin
    app = _html.unescape(_addin._manifest_texte()["knopf"])
    import config as _config
    return {**naa_konfiguration(), "api": base + SIGNATUR_API, # Mit den S/MIME-Optionen übernimmt das Senden-Add-in die Zeile zu den Zertifikaten (keine doppelte Leiste).
            "zertifikate": "" if smime_optionen.aktiv() else base + ZERTIFIKATE_API, "meldung": base + MELDUNG_API,
            "kettenkopf": sig_thread.ADDIN_KOPF, "zusatzkopf": sig_thread.ZUSATZ_KOPF,
            "textkopf": sig_thread.TEXT_KOPF, "vorlagekopf": sig_thread.VORLAGE_KOPF,
            "handkopf": sig_thread.HAND_KOPF,
            "app": app,
            # Kopf für das Exchange-Identitätstoken (Konto auf Exchange lokal).
            "identkopf": exchange_identitaet.KOPF,
            # Laufzeit-Fassung (geht mit jedem Abruf zurück, siehe _herkunft) und
            # die Hinweiszeile am PC: beides wirkt ohne neues Manifest, weil die
            # Laufzeit bei jedem Start frisch vom Gateway kommt.
            "fassung": _config.VERSION,
            "hinweis_pc": bool(settings_store.get("VERFASSEN_HINWEIS_PC"))}


def handler_quelltext() -> str:
    """Anmelde-Baustein + Handler, in dieser Reihenfolge (der Handler nutzt
    `ExoAnmeldung`). EINE Quelle für laufzeit.js und die Node-Tests."""
    return (ANMELDUNG_DATEI.read_text(encoding="utf-8") + "\n;"
            + HANDLER_DATEI.read_text(encoding="utf-8"))


@router.get(LAUFZEIT_JS)
async def verfassen_laufzeit_js(request: Request):
    """MSAL + Konfiguration + Handler in EINER Datei (Classic: keine Importe)."""
    return _laufzeit_skript(request, 1)


@router.get(LAUFZEIT_JS_G2)
async def verfassen_laufzeit_js_g2(request: Request):
    return _laufzeit_skript(request, 2)


def _laufzeit_skript(request: Request, gen: int) -> Response:
    """Dieselben Bytes für jede Generation bis auf die Zeile, die sie nennt. Sie steht hinter MSAL (dessen
    "use strict" muss am Dateianfang bleiben). `var` statt `window`: In der reinen JavaScript-Laufzeit von
    Classic gibt es kein Fenster."""
    konf = _json.dumps(_konfiguration(_addin_base_url(request)))
    inhalt = (MSAL_DATEI.read_text(encoding="utf-8")
              + f"\n;var EXO_MANIFEST_GEN = {gen};\nvar EXO_VERFASSEN = {konf};\n"
              + handler_quelltext())
    return Response(content=inhalt, media_type="application/javascript",
                    headers={"Cache-Control": _NO_STORE})


@router.get("/.well-known/microsoft-officeaddins-allowed.json")
async def officeaddins_allowed(request: Request):
    """Skripte, die von diesem Ursprung aus SSO/CORS nutzen dürfen (Classic Outlook)."""
    from webui.routen import addin_senden as _senden_modul   # Import erst hier: der Zirkel entsteht sonst beim Laden
    return JSONResponse({"allowed": [_addin_base_url(request) + LAUFZEIT_JS,
                                     _addin_base_url(request) + LAUFZEIT_JS_G2,
                                     _addin_base_url(request) + _senden_modul.LAUFZEIT_JS]})


_CORS = {
    "Access-Control-Allow-Origin": "*",
    # X-Exchange-Identitaet: Anmeldung eines Kontos auf Exchange lokal (exchange_identitaet).
    "Access-Control-Allow-Headers": "Authorization, " + exchange_identitaet.KOPF,
    "Access-Control-Allow-Methods": "GET, OPTIONS",
    "Access-Control-Max-Age": "600",
}


async def anmelde_adresse(request: Request) -> str:
    """Adresse des angemeldeten Nutzers aus Token (NAA) oder Exchange-Identität; leer ohne
    gültige Anmeldung. Nie aus einem Parameter."""
    kopf = request.headers.get("authorization") or ""
    claims = sso_mod.verify_access_token(kopf[7:].strip()) if kopf[:7].lower() == "bearer " else None
    if claims:
        return (claims.get("preferred_username") or claims.get("upn") or "").strip().lower()
    if not kopf and request.headers.get(exchange_identitaet.KOPF.lower()):
        return await _exchange_anmeldung(request) or ""
    # Sitzungsmerkmal aus dem Anmeldefenster des Aufgabenbereichs (Rückfall ohne NAA). Nur eine
    # Adresse zählt: das Notfall-Login („admin“) und fremde Kennungen scheiden aus.
    sitzung = request.headers.get("x-addin-session")
    if sitzung and not kopf:
        payload = sso_mod.verify_session_cookie(sitzung)
        u = str((payload or {}).get("u") or "").strip().lower()
        if payload and payload.get("t") == "sso" and "@" in u and len(u) <= 254:
            return u
    return ""


@router.options(ZERTIFIKATE_API)
async def verfassen_zertifikate_vorab():
    return Response(status_code=204, headers=_CORS)


@router.get(ZERTIFIKATE_API)
async def verfassen_zertifikate(request: Request):
    """Zustand der Empfängerzertifikate (da | abgelaufen | fehlt | intern) für die vom ANGEMELDETEN
    Nutzer eingetragenen Empfänger — Adresse des Nutzers aus dem Token, nie aus einem Parameter.
    Ohne gültiges Token 401; zu viele Adressen 413, zu viele Anfragen je Minute 429."""
    import addin_zertifikate
    email = await anmelde_adresse(request)
    if "@" not in email:
        return JSONResponse({"detail": "Nicht angemeldet"}, status_code=401, headers=_CORS)
    roh = request.query_params.get("empfaenger") or ""
    adressen = [e.strip().lower() for e in roh.split(",") if "@" in e and len(e.strip()) <= 254]
    try:
        return JSONResponse(addin_zertifikate.pruefen(email, adressen, von=(request.query_params.get("von") or "")[:254]), headers=_CORS)
    except addin_zertifikate.ZuViele as exc:
        return JSONResponse({"detail": "Zu viele Adressen" if exc.je_aufruf else "Zu viele Anfragen"},
                            status_code=413 if exc.je_aufruf else 429, headers=_CORS)


@router.options(SIGNATUR_API)
async def verfassen_signatur_vorab():
    return Response(status_code=204, headers=_CORS)


def _adressen(roh, hoechstens: int = 100) -> list[str]:
    """Kommagetrennte Adressliste aus einer Abfrage — beschnitten, kleingeschrieben."""
    return [e.strip().lower() for e in (roh or "").split(",")
            if "@" in e and len(e.strip()) <= 254][:hoechstens]


def _plattform(request) -> str:
    """`Office.context.diagnostics.platform` aus `?client=` — nur fürs Protokoll,
    damit ein Abruf vom Handy von einem vom Desktop zu unterscheiden ist.
    Vom Aufrufer frei wählbar, daher auf wenige harmlose Zeichen beschnitten."""
    try:
        roh = request.query_params.get("client") or ""
    except AttributeError:
        roh = ""
    roh = "".join(z for z in roh if z.isascii() and (z.isalnum() or z in "._-"))[:20]
    return roh or "unbekannt"


# Welches Ereignis den Abruf auslöste. Das Start-Ereignis kennt jede Fassung
# des Manifests; „Empfänger geändert“ und „Absender geändert“ registriert erst
# das Manifest ab v1.11.56. Ein Abruf mit diesen Anlässen belegt also, dass der
# Client die neue Fassung geladen hat — ohne auf Exchange zu raten.
_ANLAESSE = {"start": "Start", "empfaenger": "Empfänger geändert",
             "absender": "Absender geändert", "senden": "Senden (Prüfung)"}


def _herkunft(request) -> str:
    """Plattform, Ereignis und — wenn sie vom Gateway abweicht — die Fassung
    der Laufzeit im Client, als Klammerzusatz fürs Protokoll. Web und neues
    Outlook laden die Laufzeit je Mail (no-store greift); das klassische Outlook
    legt sie als bundle.js im Wef-Ordner ab und erneuert sie nur beim Start von
    Outlook (MS Learn, „Troubleshoot event-based add-ins“) — bis zum Neustart
    kommen dann Abrufe ohne `anlass`. Eine abweichende Fassung zeigt das."""
    import config as _config
    teile = [_plattform(request)]
    try:
        q = request.query_params
        anlass, js = q.get("anlass") or "", q.get("js") or ""
    except AttributeError:
        anlass, js = "", ""
    teile.append(f"Ereignis: {_ANLAESSE.get(anlass, 'unbekannt (Laufzeit vor v1.11.60)')}")
    js = addin_laufzeit.fassung_bereinigt(js)
    if js and js != _config.VERSION:
        teile.append(f"Laufzeit {js} aus dem Zwischenspeicher, Gateway {_config.VERSION}")
    return ", ".join(teile)


def _konversation(roh) -> str:
    """Office-Kennungen sind Base64 (auch URL-sicher); alles andere wird
    verworfen (`""`), statt es in einen Graph-Filter zu tragen."""
    roh = (roh or "").strip()
    if not roh or len(roh) > 512 or any(not (z.isascii() and (z.isalnum() or z in "+/=_-"))
                                        for z in roh):
        return ""
    return roh


def _antwort(request) -> dict | None:
    """Angaben zu einer Antwort/Weiterleitung aus der Abfrage — `None` bei
    einer neuen Mail. `art` (reply/forward) kennzeichnet sie; `konversation`
    allein gilt aus Verträglichkeit mit v1.9.178 als Antwort. Betreff und
    Empfänger dienen dem Vergleich; in einen Graph-Filter gehen sie nur
    nach der strengen Prüfung `graph_client._FILTER_ADRESSE_RE`."""
    try:
        q = request.query_params
    except AttributeError:
        return None
    art = (q.get("art") or "").strip()
    if art not in ("reply", "forward"):
        if q.get("konversation") is None:
            return None
        art = "reply"
    betreff = "".join(z for z in (q.get("betreff") or "") if z.isprintable())[:255]
    an = _adressen(q.get("an"))
    # Cc nur, wenn der Client ihn geschickt hat (auch leer) — None = unbekannt.
    cc = _adressen(q.get("cc")) if q.get("cc") is not None else None
    import sig_thread
    bezug = (q.get("bezug") or "").strip()
    if len(bezug) > 998 or not sig_thread._MID_RE.fullmatch(bezug):
        bezug = ""
    return {"art": art, "konversation": _konversation(q.get("konversation")),
            "betreff": betreff, "an": an, "cc": cc, "bezug": bezug}


def _zusatz_vorgesehen(ident: str, in_kette: bool, alle_intern: bool) -> bool:
    """Sieht die Entscheidung für das Add-in Banner oder Disclaimer vor?"""
    import policies
    e = policies.entscheiden(ident, in_kette=in_kette, alle_intern=alle_intern, fuer="addin")
    return bool(e["banner"] or e["disclaimer"])


# Das Add-in wartet beim Verfassen auf die Antwort (der Abruf hat kein eigenes Zeitlimit,
# Office bricht erst nach ≈300 s ab). Ein EWS-Aufruf darf bis ews_onprem.ZEITLIMIT_S (20 s)
# dauern, die Suche braucht zwei davon — darüber hinaus bleibt der Entwurf besser leer
# (das Gateway signiert beim Versand wie ohne Bezug), als dass der Anwender wartet.
EWS_BEZUG_FRIST_S = 8


async def _ews_mit_frist(funktion, *args):
    """`funktion(*args)` (blockierend) im Thread, höchstens EWS_BEZUG_FRIST_S lang.
    Der Thread läuft nach Ablauf zu Ende (er endet spätestens am Zeitlimit des
    einzelnen EWS-Aufrufs); der Abruf wartet nicht mehr auf ihn."""
    return await asyncio.wait_for(asyncio.to_thread(funktion, *args), EWS_BEZUG_FRIST_S)


async def _bezug_per_kennung(ident: str, message_id: str, weg: str) -> dict | None:
    """Die beantwortete Mail genau (item.inReplyTo) — `weg` aus
    ews_onprem.postfach_weg: EXO-Postfach über Graph (unverändert), Hybrid-Nutzer
    mit Anbindung über EWS (Posteingang + Gesendete Elemente), ohne Anbindung
    gar nicht. Ausgewertet wird in beiden Fällen von graph_client
    (`bezug_aus_treffern`), dieselbe Form, dieselbe Kette."""
    import ews_onprem
    if weg == ews_onprem.WEG_GRAPH:
        return await graph_client.bezug_per_kennung(ident, message_id)
    if weg != ews_onprem.WEG_EWS:
        return None
    try:
        treffer = await _ews_mit_frist(ews_onprem.bezug_per_kennung, ident, message_id)
    except Exception as exc:                                 # noqa: BLE001 — EwsFehler u. a.
        log.warning("Verfassen-Add-in: beantwortete Mail von %s über Exchange lokal nicht "
                    "lesbar — %s", ident, str(exc) or f"keine Antwort binnen {EWS_BEZUG_FRIST_S} s")
        return None
    return graph_client.bezug_aus_treffern(treffer)


async def _bezug_per_betreff_ews(ident: str, antwort: dict) -> dict | None:
    """Hybrid-Nutzer (EWS): beantwortete Mail aus dem Betreff schätzen — dieselbe
    Auswahl wie bei Graph (`graph_client._beantwortete`), mit den Empfängern des
    Entwurfs. None bei Fehlern (Grund im Protokoll)."""
    import ews_onprem
    kern = graph_client.betreff_kern(antwort["betreff"])
    if not kern:
        return None
    try:
        treffer = await _ews_mit_frist(ews_onprem.bezug_per_betreff, ident, kern)
    except Exception as exc:                                 # noqa: BLE001 — EwsFehler u. a.
        log.warning("Verfassen-Add-in: Betreff-Suche für %s über Exchange lokal nicht möglich — %s",
                    ident, str(exc) or f"keine Antwort binnen {EWS_BEZUG_FRIST_S} s")
        return None
    return graph_client.bezug_aus_betreff_treffern(treffer, ident, antwort["betreff"], antwort["art"],
                                                   antwort["an"], antwort["cc"])


def _aud_aufgabenbereich() -> tuple[str, ...]:
    """FormSettings-Adressen, die für den Aufgabenbereich gelten. Ab Generation 2 öffnet ihn auch das
    Verfassen-Add-in; das Token trägt dann dessen Adresse."""
    return (KNOPF_FORM_PFAD, LAUFZEIT_HTML) if addin_umstieg.MANIFEST_GENERATION >= 2 else (KNOPF_FORM_PFAD,)


def _aud_erwartet(request, pfad: str = LAUFZEIT_HTML) -> str:
    """`aud` eines Exchange-Identitätstokens: die erste SourceLocation unter
    FormSettings (ItemRead/ItemEdit) im Manifest des Add-ins, das das Token
    holt (MS Learn, „Exchange identity token structure“) — beim
    Verfassen-Add-in LAUFZEIT_HTML, beim Knopf-Add-in KNOPF_FORM_PFAD. Ist eine
    Außenadresse eingestellt, gilt NUR sie; die weitergereichte Adresse der
    Anfrage (X-Forwarded-Host) ist dann nicht maßgeblich."""
    import aussenadresse
    base = (aussenadresse.konfiguriert() or _addin_base_url(request)).rstrip("/")
    return base + pfad


async def _exchange_anmeldung(request, pfade: tuple[str, ...] = (LAUFZEIT_HTML,),
                              wer: str = "Verfassen-Add-in") -> str:
    """Adresse des Hybrid-Nutzers aus dem Exchange-Identitätstoken — "" bei
    Ablehnung (der Grund steht im Protokoll, nicht in der Antwort; das Token
    selbst nie). `pfade`: FormSettings-Adressen der Add-ins, von denen die Anfrage kommen darf."""
    token = request.headers.get(exchange_identitaet.KOPF.lower()) or ""
    try:
        email = await asyncio.to_thread(exchange_identitaet.pruefen, token,
                                        tuple(_aud_erwartet(request, p) for p in pfade))
    except exchange_identitaet.Abgelehnt as exc:
        log.warning("%s: Exchange-Identitätstoken abgelehnt (%s) — %s",
                    wer, _plattform(request), exc)
        return ""
    except Exception as exc:                                  # noqa: BLE001 — nie 500 ins Add-in
        log.warning("%s: Exchange-Identitätstoken nicht prüfbar (%s) — %s: %s",
                    wer, _plattform(request), type(exc).__name__, str(exc)[:200])
        return ""
    log.info("%s: %s angemeldet über Exchange-Identitätstoken (Exchange lokal, %s)",
             wer, email, _plattform(request))
    return email


def _absender_bestimmen(email: str, von: str, plattform: str) -> tuple[str, str]:
    """(Postfach, dessen Signatur gilt; schreibende Person oder "") — für Ereignis und Aufgabenbereich."""
    ident, bearbeiter = email, ""
    if (von and "@" in von and len(von) <= 254 and von != email
            and mailbox_match.selbes_postfach(settings_store.get("MAILBOX_CONFIG") or {}, email, von)):
        # Dasselbe Postfach, nur unter anderer Adresse: Die Anmeldung nennt den
        # UPN, Outlook die Hauptadresse. Kein geteiltes Postfach, kein Bearbeiter
        # — ein reiner Textvergleich hielte die Person für den Bearbeiter
        # ihres eigenen Postfachs.
        ident = von
    elif von and "@" in von and len(von) <= 254 and von != email:
        von_cfg = mailbox_match.match_sender(settings_store.get("MAILBOX_CONFIG") or {}, von)
        if von_cfg.get("sig"):
            ident, bearbeiter = von, email
            log.info("Verfassen-Add-in: %s schreibt als/für %s — Signatur von %s (%s)",
                     email, von, von, plattform)
        else:
            log.info("Verfassen-Add-in: Entwurf mit Von-Adresse %s, angemeldet ist %s (%s) — "
                     "%s ist nicht vom Gateway betreut, Signatur der angemeldeten Person",
                     "".join(z for z in von if z.isprintable()), email, plattform, von)
    return ident, bearbeiter


async def _kette_ermitteln(email: str, ident: str, antwort: dict, vorlagen: dict,
                           plattform: str) -> tuple[bool | None, str, object]:
    """(in_kette, woran erkannt, Daten des Postfachs) zu einer Antwort oder Weiterleitung —
    in_kette None: Die beantwortete Mail ist nicht ermittelbar. Für Ereignis und Aufgabenbereich."""
    art_text = "Antwort" if antwort["art"] == "reply" else "Weiterleitung"
    import ews_onprem
    weg = ews_onprem.postfach_weg(ident)
    bezug = None
    if antwort["bezug"]:
        # Genau bekannt (item.inReplyTo) — keine Schätzung nötig.
        bezug = await _bezug_per_kennung(ident, antwort["bezug"], weg)
    if bezug is not None:
        log.info("Verfassen-Add-in: %s von %s — beantwortete Mail über inReplyTo%s (%s)",
                 art_text, email, " (Exchange lokal)" if weg == ews_onprem.WEG_EWS else "",
                 plattform)
    elif weg == ews_onprem.WEG_EWS and antwort["betreff"]:
        # Hybrid-Nutzer mit Anbindung: Graph erreicht das Postfach nicht, die
        # Konversation gibt es über EWS nicht. Geschätzt wird über den Betreff
        # (Posteingang + Gesendete Elemente) und die Empfänger des Entwurfs.
        bezug = await _bezug_per_betreff_ews(ident, antwort)
        log.info("Verfassen-Add-in: %s von %s — inReplyTo %s; Betreff-Suche über Exchange "
                 "lokal: %s (%s)", art_text, email,
                 "nicht gefunden" if antwort["bezug"] else "fehlt",
                 "beantwortete Mail gefunden" if bezug else "nichts Passendes", plattform)
    if bezug is not None:
        pass
    elif weg != ews_onprem.WEG_GRAPH:
        # Hybrid-Nutzer ohne Treffer oder ohne Anbindung: Entwurf leer — das
        # Gateway entscheidet beim Versand, wie bei jeder nicht ermittelbaren Antwort.
        log.info("Verfassen-Add-in: %s von %s — beantwortete Mail %s; Hybrid-Nutzer (%s): "
                 "keine Konversation, %s; Gateway entscheidet beim Versand (%s)", art_text, email,
                 "über inReplyTo nicht gefunden" if antwort["bezug"] else "ohne inReplyTo",
                 "Exchange lokal" if weg == ews_onprem.WEG_EWS
                 else "ohne Anbindung an Exchange lokal",
                 "Betreff ohne Treffer" if weg == ews_onprem.WEG_EWS else "keine Betreff-Suche",
                 plattform)
        return None, "", None
    else:
        konversation, weg = antwort["konversation"], "Kennung"
        if not konversation and antwort["betreff"]:
            konversation = await graph_client.konversation_per_betreff(
                ident, antwort["betreff"], antwort["an"])
            weg = "Betreff"
        # Zeigt, was der Client liefert — auf iOS kann die Kennung fehlen.
        log.info("Verfassen-Add-in: %s von %s — inReplyTo %s, Kennung %s, Betreff %s, "
                 "Konversation %s (%s)", art_text, email,
                 "ja (nicht gefunden)" if antwort["bezug"] else "nein",
                 "ja" if antwort["konversation"] else "nein",
                 "ja" if antwort["betreff"] else "nein",
                 f"über {weg}" if konversation else "nicht gefunden", plattform)
        if not konversation:
            return None, "", None
        bezug = await graph_client.antwort_bezug(ident, konversation, antwort["art"],
                                                 antwort["an"], antwort["cc"])
    if bezug is None:
        log.info("Verfassen-Add-in: Antwort von %s — beantwortete Mail nicht ermittelbar, "
                 "Gateway entscheidet beim Versand (%s)", email, plattform)
        return None, "", None
    import mail_processor
    import sig_thread
    try:
        user_data = await graph_client.get_user(ident)
    except Exception:                                    # noqa: BLE001
        user_data = graph_client.UserData(mail=ident)
    # Dieselbe Prüfung wie handler.py: Ist deine Signatur in der
    # beantworteten Mail zu lesen — oder ist sie selbst deine signierte Mail?
    if sig_thread.kennt(ident, bezug["kennungen"][:1]):
        kette_grund = "Kennung der beantworteten Mail"
    else:
        kette_grund = {"kennung": "Kennung im Zitat", "text": "Text der Signatur"}.get(
            mail_processor.signatur_grund(
                bezug["html"], signature_engine.erkennungs_zeilen(user_data, vorlagen),
                signature_engine.erkennungs_merkmale(user_data, ident)), "")
    in_kette = bool(kette_grund)
    log.info("Verfassen-Add-in: beantwortet wird die Mail von %s (%s) — %s",
             bezug["von"], bezug["zeit"][:16],
             "deine Signatur ist darin zu lesen" if in_kette else "deine Signatur steht nicht darin")
    return in_kette, kette_grund, user_data


def zusatz_fuer(ident: str, user_data, in_kette: bool, alle_intern: bool) -> list[dict]:
    """Banner und Disclaimer, die das Add-in in diesen Entwurf setzt — für Ereignis und Aufgabenbereich."""
    import policies
    return signature_engine.zusatz_teile(
        policies.entscheiden(ident, in_kette=in_kette, alle_intern=alle_intern, fuer="addin"), user_data)


def postfach_schluessel(ident: str) -> str:
    """Eintrag des Postfachs, unabhängig davon, unter welcher seiner Adressen es genannt ist."""
    return mailbox_match.match_sender_key(settings_store.get("MAILBOX_CONFIG") or {}, ident) or ident


async def zusatz_zum_einfuegen(email: str, request) -> tuple[str, object, list[dict]]:
    """(Postfach, dessen Daten, Zusätze) für eine von Hand gewählte Signatur: dieselben Regeln wie beim
    automatischen Einsetzen, aus Absender, Empfängern und beantworteter Mail des Entwurfs."""
    import intern as _intern
    import policies
    try:
        q = request.query_params
        von, empfaenger = (q.get("von") or "").strip().lower(), _adressen(q.get("empfaenger"))
    except AttributeError:
        von, empfaenger = "", []
    plattform = _herkunft(request)
    ident, _ = _absender_bestimmen(email, von, plattform)
    if not (policies.addin_baut("banner") or policies.addin_baut("disclaimer")):
        return ident, None, []
    alle_intern, in_kette, user_data = _intern.alle_intern(empfaenger, ident), False, None
    antwort = _antwort(request)
    if antwort is not None:
        in_kette, _, user_data = await _kette_ermitteln(email, ident, antwort, policies.aufloesen(ident), plattform)
    if user_data is None:
        try:
            user_data = await graph_client.get_user(ident)
        except Exception:                                    # noqa: BLE001
            user_data = graph_client.UserData(mail=ident)
    teile = zusatz_fuer(ident, user_data, bool(in_kette), alle_intern)
    if in_kette is None:
        # Kette unbekannt: Was das Gateway baut, entscheidet es beim Versand selbst. Den Rest hängt niemand
        # mehr an — dann lieber mit als ohne.
        teile = [t for t in teile if not policies.gateway_baut(t["slot"])]
    return ident, user_data, teile


def _handwahl(email: str, request) -> str:
    """Von Hand gewählte Vorlage (`?hand=<Kennung>`), nur aus der Freigabeliste der angemeldeten Person."""
    try:
        kennung = (request.query_params.get("hand") or "").strip()
    except AttributeError:
        return ""
    if not kennung:
        return ""
    from sig_thread import vorlage_kennung
    from webui.routen.addin import _addin_allowed_templates
    return next((n for n in _addin_allowed_templates(email, _addin_cfg(email)) if vorlage_kennung(n) == kennung), "")


@router.get(SIGNATUR_API)
async def verfassen_signatur(request: Request):
    """Signatur des ANGEMELDETEN Nutzers — die Adresse stammt aus dem Token,
    nicht aus einem Parameter. Ohne Cookie, daher `*` als Ursprung unbedenklich.

    Leeres `html` heisst: nichts einfügen (Postfach nicht vom Gateway betreut
    oder keine Vorlage).

    `?art=reply|forward` kennzeichnet eine Antwort/Weiterleitung. `bezug`
    (item.inReplyTo, Mailbox 1.14) nennt die beantwortete Mail genau; fehlt
    er, wird sie geschätzt: über `konversation` (conversationId) oder — wo der
    Client keine liefert (iOS) — über `betreff` und `an`.
    Dann gilt dieselbe Regel wie beim Versand (`policies.antwort_vorlage`):
    Trägt die Kette der BEANTWORTETEN Mail (nicht die ganze Konversation)
    schon eine vom Gateway signierte Mail des Absenders, kommt die
    Antwort-Signatur (oder nichts), sonst die volle. Ist die beantwortete Mail
    nicht ermittelbar, bleibt der Entwurf leer und das Gateway
    entscheidet beim Versand wie bisher."""
    kopf = request.headers.get("authorization") or ""
    claims = sso_mod.verify_access_token(kopf[7:].strip()) if kopf[:7].lower() == "bearer " else None
    if claims:
        email = (claims.get("preferred_username") or claims.get("upn") or "").strip().lower()
        if "@" not in email:
            log.warning("Verfassen-Add-in: Token ohne Adresse (oid=%s)", claims.get("oid"))
            return JSONResponse({"html": ""}, headers=_CORS)
    elif not kopf and request.headers.get(exchange_identitaet.KOPF.lower()):
        # Konto auf Exchange lokal (kein NAA): Exchange-Identitätstoken, nur
        # für Hybrid-Nutzer (exchange_identitaet). Ein Bearer-Kopf, der nicht
        # trägt, fällt NICHT hierher durch.
        email = await _exchange_anmeldung(request)
        if not email:
            return JSONResponse({"detail": "Nicht angemeldet"}, status_code=401, headers=_CORS)
    else:
        return JSONResponse({"detail": "Nicht angemeldet"}, status_code=401, headers=_CORS)
    plattform = _herkunft(request)
    # Gemessener Stand des Codes in Outlook (js) — die Postfachprüfung kennt nur das Manifest.
    try:
        q = request.query_params
        await asyncio.to_thread(addin_laufzeit.gesehen, email, _plattform(request), q.get("js"),
                                gen=q.get("gen"), start_ms=q.get("ms"), ip=client_ip(request, ""))
    except Exception as exc:                                 # noqa: BLE001 — nie die Signatur aufhalten
        log.warning("Add-in-Laufzeit von %s nicht gemerkt: %s", email, exc)
    # Das Add-in ist bis zum Gateway gekommen: ein gemerkter Abbruch ist erledigt.
    addin_abbruch.erledigt(email)
    import intern as _intern
    import policies
    # Von-Adresse des Entwurfs: weicht sie ab und ist sie ein aktiviertes
    # Postfach, schreibt die Person aus einem geteilten Postfach („Senden als“/
    # „im Auftrag von“). Dann gilt die Signatur DIESES Postfachs (Absender und
    # Signatur stimmen überein); die Person steht als {{ bearbeiter.* }} bereit.
    # Dieselbe Regel wie beim Versand (handler: _sig_absender/_bearbeiter).
    try:
        von = (request.query_params.get("von") or "").strip().lower()
        empfaenger = _adressen(request.query_params.get("empfaenger"))
    except AttributeError:
        von, empfaenger = "", []
    ident, bearbeiter = _absender_bestimmen(email, von, plattform)
    _eintrag = mailbox_match.match_sender(settings_store.get("MAILBOX_CONFIG") or {}, ident)
    if not _eintrag:
        log.info("Verfassen-Add-in: %s wird vom Gateway nicht betreut — nichts einzufügen", ident)
        return JSONResponse({"html": ""}, headers=_CORS)
    if policies.ohne_signatur(_eintrag):
        log.info("Verfassen-Add-in: %s ist nur für S/MIME freigeschaltet — keine Signatur", ident)
        return JSONResponse({"html": ""}, headers=_CORS)
    _lokal_gesehen(email, "verfassen", _plattform(request))
    alle_intern = _intern.alle_intern(empfaenger, ident)
    vorlagen = policies.aufloesen(ident)
    vorlage, art = policies.vorlage_waehlen(vorlagen, None, alle_intern)
    # Banner und Disclaimer: DIESELBE Entscheidung wie im Mailweg
    # (policies.entscheiden), nur mit dem Filter „kommt vom Add-in“. Die
    # Signatur selbst wählt weiter vorlage_waehlen — dieselbe Regel, die
    # entscheiden benutzt; der Mailweg darf Rein-Intern-Post unverändert
    # lassen, das Add-in setzt dort die interne Signatur trotzdem.
    if not policies.addin_baut(policies.signatur_baustein(art)):
        vorlage = ""
    kette, user_data = False, None
    antwort = _antwort(request)
    if antwort is not None:
        in_kette, kette_grund, user_data = await _kette_ermitteln(email, ident, antwort, vorlagen, plattform)
        if in_kette is None:
            return JSONResponse({"html": ""}, headers=_CORS)
        vorlage, art = policies.vorlage_waehlen(vorlagen, in_kette, alle_intern)
        if not policies.addin_baut(policies.signatur_baustein(art)):
            vorlage = ""
        if in_kette:
            # Merkmal wie im Handler, damit `grep SIG-KETTE` jeden Fall findet.
            log.info("SIG-KETTE: Add-in, deine Signatur steht schon in der beantworteten Mail — %s für %s (%s, erkannt: %s)",
                     f"Antwort-Signatur {vorlage!r}" if vorlage else "keine Signatur",
                     email, plattform, kette_grund)
        if not vorlage and not _zusatz_vorgesehen(ident, in_kette, alle_intern):
            return JSONResponse({"html": "", "kette": in_kette,
                                 "kennzeichen": addin_block.kennzeichen(postfach_schluessel(ident), "", [])},
                                headers=_CORS)
        kette = in_kette
    if user_data is None:
        try:
            user_data = await graph_client.get_user(ident)
        except Exception:                                    # noqa: BLE001
            user_data = graph_client.UserData(mail=ident)
    extra = None
    if bearbeiter:
        try:
            extra = {"bearbeiter": await graph_client.get_user(bearbeiter)}
        except Exception:                                    # noqa: BLE001
            extra = {"bearbeiter": graph_client.UserData(mail=bearbeiter)}
    sig_daten, hand = user_data, _handwahl(email, request)
    if hand:
        # Wiedereinsetzen der von Hand gewählten Signatur, weil sich nur Banner oder Disclaimer ändern:
        # Daten der angemeldeten Person, wie im Aufgabenbereich.
        vorlage, art, extra = hand, "hand", None
        if ident != email:
            try:
                sig_daten = await graph_client.get_user(email)
            except Exception:                                # noqa: BLE001
                sig_daten = graph_client.UserData(mail=email)
    sig_html, _txt = (signature_engine.render(sig_daten, vorlage, extra) if vorlage else ("", ""))
    marked = markiert(sig_html) if sig_html else ""
    zusatz = zusatz_fuer(ident, user_data, kette, alle_intern)
    marked += addin_block.zusatz_html(zusatz)
    # Kann der Client Inline-Anhänge (addFileAttachmentFromBase64Async, Mailbox
    # 1.8), gehen eingebettete Bilder als Anhang mit — für Outlooks Grenze von
    # 30.000 Zeichen zählt dann nur das schlanke HTML (signatur_bilder.py).
    try:
        inline = request.query_params.get("inline") == "1"
    except AttributeError:
        inline = False
    # Outlook übernimmt beim Antworten die Abstände der Ursprungsmail in Text, der
    # direkt in Zellen steht — eigene Absätze ohne Abstand verhindern das.
    marked = signature_engine.abstaende_festlegen(marked)
    marked, bilder, zu_gross = signatur_fuer_outlook(marked, inline)
    ohne_bilder = False
    if zu_gross:
        # Letzter Weg vor dem Verzicht: ohne die eingebetteten Bilder. Der Block
        # (Signatur, Banner, Disclaimer zusammen) kommt dann ohne sie.
        import signatur_bilder
        schlank = signatur_bilder.ohne_eingebettete(marked)
        rest = signatur_zu_gross(schlank)
        if schlank != marked and not rest:
            log.warning("Verfassen-Add-in: Signatur %r für %s hat %d Zeichen (erlaubt %d) — "
                        "ohne eingebettete Bilder eingefügt (%s)", vorlage, email, zu_gross,
                        OUTLOOK_SIGNATUR_MAX, plattform)
            marked, bilder, zu_gross, ohne_bilder = schlank, [], 0, True
    if zu_gross:
        import policies
        # setSignatureAsync schlüge fehl (Classic: „Parameter name: data“). Nichts
        # einfügen — das Gateway fügt die Signatur beim Versand an.
        log.warning("Verfassen-Add-in: Signatur %r für %s hat %d Zeichen — Outlooks "
                    "Signaturbereich nimmt höchstens %d (%s); "
                    "nicht eingefügt, %s (%s)",
                    vorlage, email, zu_gross, OUTLOOK_SIGNATUR_MAX,
                    "ohne die Bilder gezählt, zu lang ist der Text" if inline
                    else "Client ohne Inline-Anhänge, eingebettete Bilder zählen mit",
                    "das Gateway signiert beim Versand" if policies.gateway_baut(policies.signatur_baustein(art))
                    else "das Gateway ist für die Signatur nicht zuständig", plattform)
        return JSONResponse({"html": "", "kette": kette, "vorlage": vorlage,
                             "zu_gross": zu_gross, "max": OUTLOOK_SIGNATUR_MAX,
                             "gateway": policies.gateway_baut(policies.signatur_baustein(art))},
                            headers=_CORS)
    log.info("Verfassen-Add-in: Signatur %r für %s geliefert (%s%s%s)", vorlage, ident, plattform,
             ", alle Empfänger intern" if art == "intern" else "",
             f", {texte.zahl(len(bilder), 'Bild', 'Bilder')} als Inline-Anhang" if bilder else "")
    from sig_thread import vorlage_kennung as _kennung
    antwort = {"html": marked, "kette": kette, "art": art, "vorlage": vorlage if sig_html else "",
               "vorlage_kennung": _kennung(vorlage) if sig_html else "",
               # Fertiger Wert für X-Exo-Sig-Zusatz (addin_block): Stand und Abdruck des Blocks.
               "kennzeichen": addin_block.kennzeichen(postfach_schluessel(ident), marked, zusatz)}
    # Dieselbe Zusammensetzung als Text — für Entwürfe im Nur-Text-Format, wo
    # HTML nicht gesetzt werden kann (der Mailweg hängt Text und HTML gleich an).
    text = signature_engine.block_zusammensetzen("", _txt, zusatz)[1] if (sig_html or zusatz) else ""
    if text.strip():
        antwort["text"] = text
    if zusatz:
        antwort["zusatz"] = [z["slot"] for z in zusatz]
    if bilder:
        antwort["bilder"] = bilder
    if ohne_bilder:
        antwort["ohne_bilder"] = True
    return JSONResponse(antwort, headers=_CORS)


# ── Rückmeldung aus Outlook ins Gateway-Protokoll ──────────────────────────────
# Was in Outlook schiefgeht (Office-Fehler beim Einfügen, gescheiterter Abruf),
# sieht sonst nur der Anwender — als Hinweiszeile oder rote Meldung. Die
# Add-ins melden solche Fehler deshalb hierher; sie stehen dann im Protokoll, das ein Betreiber
# mitschicken kann.
#
# Annahme auch OHNE Anmeldung: Gerade ein gescheiterter Token-Abruf ist eine
# Ursache, die sichtbar werden soll. Dagegen stehen Kürzung, entfernte
# Steuerzeichen und eine Obergrenze je Absender und Stunde.

_MELDUNG_CORS = {**_CORS, "Access-Control-Allow-Methods": "POST, OPTIONS",
                 "Access-Control-Allow-Headers": "Authorization, Content-Type, X-Addin-Session"}
MELDUNG_MAX_ZEICHEN = 300
MELDUNG_JE_STUNDE = 30
_meldungen: dict[str, list[float]] = {}


def _meldung_text(wert, laenge: int) -> str:
    text = "".join(z if z.isprintable() else " " for z in str(wert or ""))
    return " ".join(text.split())[:laenge]


def _meldung_erlaubt(wer: str) -> bool:
    import time
    jetzt = time.monotonic()
    liste = [t for t in _meldungen.get(wer, []) if jetzt - t < 3600]
    if len(liste) >= MELDUNG_JE_STUNDE:
        _meldungen[wer] = liste
        return False
    liste.append(jetzt)
    _meldungen[wer] = liste
    return True


@router.options(MELDUNG_API)
async def addin_meldung_vorab():
    return Response(status_code=204, headers=_MELDUNG_CORS)


@router.post(MELDUNG_API)
async def addin_meldung(request: Request):
    """Fehler aus Outlook ins Protokoll: {quelle, text, client?, vorlage?}.
    Angemeldet über Bearer (Verfassen-Ereignis) oder X-Addin-Session (Taskpane)."""
    from webui.deps import _get_session_user
    wer = ""
    kopf = request.headers.get("authorization") or ""
    if kopf[:7].lower() == "bearer ":
        claims = sso_mod.verify_access_token(kopf[7:].strip()) or {}
        wer = (claims.get("preferred_username") or claims.get("upn") or "").strip().lower()
    if not wer:
        wer = (_get_session_user(request) or "").strip().lower()
    try:
        daten = await request.json()
    except Exception:                                        # noqa: BLE001
        daten = {}
    if not isinstance(daten, dict):
        daten = {}
    schluessel = wer or "ohne Anmeldung"
    if not wer:
        # Ohne Anmeldung je bekanntem Postfach zählen, damit ein Postfach die
        # Meldungen der übrigen nicht verdrängt.
        _pf = addin_abbruch._adresse(daten.get("postfach"))
        if _pf and addin_abbruch._bekannt(_pf) and len(_meldungen) < 2000:
            schluessel = "ohne Anmeldung: " + _pf
    # Messungen sind keine Fehler: Info statt Warnung, und mit eigener Grenze, damit sie keinen Fehler verdrängen.
    messung = daten.get("art") == "messung"
    if not _meldung_erlaubt(schluessel + (" Messung" if messung else "")):
        return Response(status_code=204, headers=_MELDUNG_CORS)
    # Abbruch vor dem Abruf: ohne Anmeldung nennt der Client sein Postfach selbst
    # (userProfile) — das gilt nur als Angabe und zählt nur für ein bekanntes
    # Postfach (addin_abbruch).
    art = _meldung_text(daten.get("art"), 20)
    schritt = _meldung_text(daten.get("schritt"), 60)
    if art in addin_abbruch.ARTEN:
        adresse = wer or _meldung_text(daten.get("postfach"), 254)
        gemerkt = addin_abbruch.merken(adresse, art, schritt, angemeldet=bool(wer),
                                       client=_meldung_text(daten.get("client"), 30) or _plattform(request) or "")
        zusatz = (f" [Abbruch vor dem Abruf: {art}, Schritt „{schritt or '?'}“, "
                  f"Postfach {'gemerkt' if gemerkt else 'nicht gezählt'}]")
    else:
        zusatz = ""
    (log.info if messung else log.warning)(
                "Outlook-Add-in meldet (%s, %s, %s%s): %s%s",
                _meldung_text(daten.get("quelle"), 30) or "?",
                wer or "ohne Anmeldung",
                _meldung_text(daten.get("client"), 30) or _plattform(request) or "?",
                (", Vorlage " + _meldung_text(daten.get("vorlage"), 60)) if daten.get("vorlage") else "",
                _meldung_text(daten.get("text"), MELDUNG_MAX_ZEICHEN) or "(ohne Text)", zusatz)
    return Response(status_code=204, headers=_MELDUNG_CORS)


# ── Tab und Aufgabenbereich: stille Anmeldung ──────────────────────────────────
# Ein Anmeldefenster (`authentication.authenticate`) allein genügt nicht:
# Es ist eine Webanmeldung ohne Broker. Auf
# dem Handy fragt sie nach dem Benutzernamen, statt das Konto des Authenticators
# zu nehmen. Mit NAA holt der Tab still ein Zugriffstoken über das Konto, mit
# dem Teams bzw. Outlook angemeldet ist, und tauscht es hier gegen dasselbe
# Sitzungsmerkmal, das das Anmeldefenster liefert. Das Fenster bleibt als
# Rückfall.
#
# Auch der Aufgabenbereich des Knopf-Add-ins (/self im
# Outlook-Rahmen) hier still an — per NAA, und für Konten auf Exchange lokal per
# Exchange-Identitätstoken (Kopf exchange_identitaet.KOPF, `aud` = erste
# FormSettings-Adresse des KNOPF-Manifests). Ablauf im Client:
# static/addin_anmeldung.js, derselbe Baustein wie im Verfassen-Add-in.

TAB_SITZUNG_API = "/addin/tab/sitzung"


@router.post(TAB_SITZUNG_API)
async def tab_sitzung(request: Request):
    """Stille Anmeldung → Self-Service-Sitzungsmerkmal (als `X-Addin-Session`).

    Zwei Wege, wie beim Verfassen-Add-in (verfassen_signatur):
      * `Authorization: Bearer` — NAA-Zugriffstoken (Tab, Aufgabenbereich).
      * Kopf `X-Exchange-Identitaet` OHNE Authorization — Exchange-
        Identitätstoken des Knopf-Add-ins (Konto auf Exchange lokal). Geprüft
        von exchange_identitaet.pruefen mit `aud` = KNOPF_FORM_PFAD; die Adresse
        stammt allein aus dem Token (nur Hybrid-Nutzer, die das Gateway
        betreut). Ein Bearer-Kopf, der nicht trägt, fällt NICHT hierher durch.

    Bewusst NUR die Rolle `ROLE_SELF`, auch für Verwalter: Tab und
    Aufgabenbereich brauchen nichts anderes, und ein Token soll keine
    Verwaltungssitzung eröffnen. Wer verwalten will, meldet sich über das
    Fenster an. Ohne freigeschalteten Self-Service (oder ohne betreutes
    Postfach) 403 — die Seite bietet dann das Anmeldefenster an.
    """
    from webui.deps import self_service_rolle
    nein = {"Cache-Control": _NO_STORE}
    kopf = request.headers.get("authorization") or ""
    claims = sso_mod.verify_access_token(kopf[7:].strip()) if kopf[:7].lower() == "bearer " else None
    if claims:
        weg = "NAA"
        email = (claims.get("preferred_username") or claims.get("upn") or "").strip().lower()
    elif not kopf and request.headers.get(exchange_identitaet.KOPF.lower()):
        weg = "Exchange-Identitätstoken"
        email = await _exchange_anmeldung(request, _aud_aufgabenbereich(), "Aufgabenbereich")
        if not email:
            return JSONResponse({"detail": "Nicht angemeldet"}, status_code=401, headers=nein)
    else:
        return JSONResponse({"detail": "Nicht angemeldet"}, status_code=401, headers=nein)
    rolle = self_service_rolle(email) if "@" in email else None
    if rolle != sso_mod.ROLE_SELF:
        log.info("Stille Anmeldung per %s: %s (%s) ohne Self-Service — Anmeldefenster nötig",
                 weg, email or "?", _plattform(request))
        return JSONResponse({"detail": "Kein Self-Service"}, status_code=403, headers=nein)
    log.info("Stille Anmeldung per %s: %s (%s)", weg, email, _plattform(request))
    return JSONResponse({"token": sso_mod.create_session_cookie(email, role=sso_mod.ROLE_SELF)},
                        headers=nein)
