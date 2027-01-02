"""Routen des Einrichtungsassistenten — Seite, Azure-Anbindung, Key Vault, App-Pool.

Aufbau wie in `addin.py`.

ZUM PFADFILTER
--------------
Aufgenommen ist `/setup` und alles unter `/api/setup/…` — 33 Adressen. Die
Anmelderouten (`/auth/…`) gehoeren NICHT dazu, obwohl der Assistent sie nutzt:
Sie tragen die Sitzung der gesamten Oberflaeche, nicht nur der Einrichtung.
Umgekehrt liegt `/api/setup/smime-rules` HIER und nicht im S/MIME-Modul — es
legt Transportregeln in Exchange an, gehoert also zur Einrichtung; dessen
Filter (`/smime`, `/api/smime…`) laesst es korrekt aus.

⚠️ `setup_wizard` IST HIER ZWEIERLEI
------------------------------------
`setup_wizard` heisst sowohl die Routenfunktion fuer `GET /setup` als auch das
Modul `app/setup_wizard.py`, das die PowerShell-Schritte ausfuehrt. Das geht
gut, weil das Modul ausschliesslich ALS LOKALER IMPORT in den einzelnen
Endpunkten geholt wird (`import setup_wizard` im Rumpf) und dort nur den
oertlichen Namen belegt. Ein Import auf Modulebene wuerde die Routenfunktion
ueberschreiben — je nach Reihenfolge lautlos. Also: lokal lassen.

ZUR ANMELDUNG
-------------
Alle Endpunkte verlangen `_require_admin`. Die Seite `GET /setup` selbst prueft
Sitzung bzw. Basic-Auth IM RUMPF (nicht per Depends) und leitet
Nichtangemeldete zur Anmeldung. Ein frisch aufgesetztes Gateway ist ueber
`admin/admin` erreichbar und sperrt sich damit nicht aus — ein anonym
gerenderter, aber beim Speichern scheiternder Wizard entfaellt.
`tests/test_wachen.py` fuehrt `/setup` deshalb weiter in
`ERLAUBT_OHNE_ANMELDUNG` (Wache im Rumpf, nicht per Depends).
"""
from __future__ import annotations

import asyncio
import subprocess
import urllib.parse
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.security import HTTPBasicCredentials

import addin_verteilung
import config
import graph_client
import pkce as pkce_mod
import regel_auto_ausnahme
import settings_store
import setup_schritte
import updater

from webui.deps import (
    client_ip,
    templates, log, security, _gateway_name, _require_admin,
    _hash_password, _verify_password, _get_session_user,
)
from webui.hilfen import (
    _addin_base_url, _build_redirect_uri, _password_change_required,
)

router = APIRouter()

# Einrichtungsschritte mit PowerShell laufen seit v1.12.128 im Thread — zwei
# Klicks (zwei Tabs, zwei Admins) liefen damit gleichzeitig an denselben
# Connectoren und Regeln (die blockierte Ereignisschleife serialisierte sie
# nur ungewollt). Je Schritt eine Sperre.
_SCHRITT_SPERREN: dict[str, asyncio.Lock] = {}


def _schritt_sperre(name: str) -> asyncio.Lock:
    return _SCHRITT_SPERREN.setdefault(name, asyncio.Lock())


def _modus_gewaehlt(s: dict, effective: dict) -> bool:
    """Wurde die Betriebsart bewusst gespeichert? Die Vorgabe allein zählt nicht (eine andere als die Vorgabe
    erkennt die Vorlage). Ohne Merker gilt jede Anlage als entschieden, deren Einrichtung schon weiter ist."""
    return bool(s.get("_MODUS_GEWAEHLT")
                or effective["client_id"] or effective["azure_app_created"]
                or effective["exo_connector_created"] or effective["setup_complete"])


# Ab dieser Postfachzahl kann eine einzelne App-Registrierung an die Graph-Grenze stoßen: bei hohem
# Mailaufkommen (70 Mails je Tag und Postfach) empfiehlt die Rechnung im App-Pool dann zwei.
POOL_AB_POSTFAECHERN = 6000


def _postfachzahl() -> int:
    """Zahl der Postfächer aus der zuletzt gelesenen Exchange-Liste, 0 = noch nicht gelesen. Fragt nicht nach."""
    import exo_mailboxes
    return len(exo_mailboxes._nur_postfaecher(exo_mailboxes._cache))


def _smime_gewaehlt() -> bool:
    return bool(settings_store.get("SMIME_ENABLED") or settings_store.get("SMIME_RULES_CREATED"))


def _verweis(schritt: str) -> str:
    """„Schritt N (Titel)“ mit der Nummer, die gerade auf der Seite steht."""
    return setup_schritte.verweis(schritt, settings_store.reinject_mode(), _smime_gewaehlt(),
                                  settings_store.nur_notbetrieb())


def _schrittplan(e: dict, addin: dict) -> dict:
    """Nummern, Stand und Aufklappzustand der Schritte für die Vorlage."""
    modus, smime, nur = settings_store.reinject_mode(), _smime_gewaehlt(), settings_store.nur_notbetrieb()
    erledigt = {s for s, ja in {
        "step-1": not e["password_change_needed"],
        "step-2": e["public_hostname"],
        "step-mode": e["modus_gewaehlt"] or modus != "smtp",
        "step-bausteine": settings_store.get("_BAUSTEINE_GEWAEHLT") or e["setup_complete"],
        "step-le": e["cert_exists"],
        "step-gateway-name": (e["azure_app_created"]
                              or (settings_store.get("GATEWAY_NAME") or "") not in
                              ("", settings_store.DEFAULTS["GATEWAY_NAME"])),
        "step-3": e["azure_app_created"],
        "step-4": e["azure_app_created"] and not e["app_fehlt"],
        "step-addin": addin["erledigt"],
        "step-7": e["exo_connector_created"],
        "step-smime": e["smime_rules_created"],
        "step-imap": e["imap_access_configured"],
        "step-10": e["setup_complete"],
        "step-entra-users": e["bootstrap_client_id"] and settings_store.get("ADMIN_USERS"),
        "step-watcher": e["watcher_ok"],
        "step-keyvault": settings_store.get("KEYVAULT_URL"),
        "step-app-pool": settings_store.get("APP_POOL"),
    }.items() if ja}
    # Nach dem Abschluss ist ein ausgeschaltetes Add-in eine Entscheidung, kein offener Schritt.
    abgewaehlt = {"step-addin"} if e["setup_complete"] and modus != "addin" \
        and not settings_store.get("ADDIN_ENABLED") else set()

    def sichtbar(sid: str) -> bool:
        # Ein eingetragener Key Vault bleibt erreichbar, auch wenn S/MIME gerade aus ist.
        if sid == "step-keyvault" and settings_store.get("KEYVAULT_URL") and modus != "addin" and not nur:
            return True
        return setup_schritte.sichtbar(sid, modus, smime, nur)

    return {"nummer": setup_schritte.nummern(modus, smime, nur), "titel": setup_schritte.TITEL, "erledigt": erledigt,
            "offen": setup_schritte.aufgeklappt(modus, smime, erledigt | abgewaehlt, bool(e["setup_complete"]), nur),
            "sichtbar": sichtbar}


def _adressen(addin_base_url: str) -> dict:
    """Woher Zertifikat und Add-ins ihren Namen haben: aus dem Hostnamen, oder abweichend eingetragen."""
    host = (settings_store.get("PUBLIC_HOSTNAME") or "").strip()
    domain = (settings_store.get("LE_DOMAIN") or "").strip()
    eigene = (settings_store.get("ADDIN_BASE_URL") or "").strip().rstrip("/")
    return {"host": host, "zertifikat": domain or host, "zertifikat_abweichend": bool(domain) and domain != host,
            "addin": addin_base_url, "addin_abweichend": bool(eigene) and eigene != f"https://{host}"}


def _addin_url_warning(base_url: str) -> str:
    """Return a warning string if the URL is unlikely to be publicly reachable, else ''."""
    from urllib.parse import urlparse
    import ipaddress
    p = urlparse(base_url)
    if p.scheme != "https":
        return "Kein HTTPS — M365 erfordert eine sichere Verbindung"
    if p.port:
        return f"Nicht-Standard-Port :{p.port} — extern möglicherweise nicht erreichbar"
    host = p.hostname or ""
    try:
        addr = ipaddress.ip_address(host)
        if addr.is_private or addr.is_loopback:
            return "Private/lokale IP-Adresse — extern nicht erreichbar"
    except ValueError:
        if host in ("localhost",):
            return "Localhost — extern nicht erreichbar"
    return ""


@router.get("/setup", response_class=HTMLResponse)
async def setup_wizard(
    request: Request,
    credentials: HTTPBasicCredentials = Depends(security),
):
    """Setup wizard. Anonymous only while Step 1 (initial password) is not yet set."""
    # Determine auth state: session cookie takes precedence, Basic-Auth as fallback
    authed = bool(_get_session_user(request))
    if not authed and credentials and credentials.password:
        from webui.deps import admin_anmeldung
        ip = client_ip(request)
        authed, _warte = admin_anmeldung(credentials.password, ip, "HTTP-Basic /setup")

    # Nichtangemeldete zur Anmeldung — kein anonym gerenderter, aber beim
    # Speichern scheiternder Wizard mehr. admin/admin greift auf einem frischen
    # Gateway (config._optional), also kein Lockout.
    if not authed:
        return RedirectResponse(
            f"/auth/login?next={urllib.parse.quote('/setup', safe='')}",
            status_code=302,
        )
    # Self-Service-Nutzer verwalten nur ihr eigenes Postfach. Diese Seite prüft die Anmeldung selbst (sie muss vor
    # der Ersteinrichtung erreichbar sein) und deshalb auch die Rolle.
    import sso
    from webui.deps import _get_session_role
    if _get_session_user(request) and _get_session_role(request) == sso.ROLE_SELF:
        return RedirectResponse("/self", status_code=302)
    # Wie `_check_auth`: base.html zeigt die Admin-Sicht (Menü, Sammelpunkt,
    # Bänder) nur mit diesem Vermerk. Ohne ihn erschiene diese Seite mit dem
    # Menü eines Nicht-Admins.
    request.state.angemeldet = True

    # Maskierte Sicht: `s` landet unten im Vorlagen-Kontext. Die hier gelesenen
    # Schlüssel (TENANT_ID, CLIENT_ID, Setup-Marker) sind keine Geheimnisse.
    s = settings_store.public_view()
    # Effective values (env overrides settings)
    effective = {
        "tenant_id": config.TENANT_ID or s.get("TENANT_ID", ""),
        "client_id": config.CLIENT_ID or s.get("CLIENT_ID", ""),
        "exo_smarthost": config.EXO_SMARTHOST or s.get("EXO_SMARTHOST", ""),
        "tenant_domain": s.get("TENANT_DOMAIN", ""),
        "public_hostname": s.get("PUBLIC_HOSTNAME", ""),
        "setup_complete": s.get("SETUP_COMPLETE", False),
        "azure_app_created": s.get("AZURE_APP_CREATED", False),
        # Entra hat die App beim letzten Tokenversuch als gelöscht abgelehnt.
        "app_fehlt": graph_client.app_fehlt(),
        "exo_connector_created": s.get("EXO_CONNECTOR_CREATED", False),
        "smime_rules_created": s.get("SMIME_RULES_CREATED", False),
        "imap_access_configured": s.get("IMAP_ACCESS_CONFIGURED", False),
        "password_change_needed": _password_change_required(),
        "cert_exists": Path(config.SMTP_TLS_CERT).exists(),
        "auth_cert_exists": Path("/app/data/auth.pfx").exists(),
        "watcher_ok": updater.watcher_ok() and not updater.dienst_veraltet(),
        "watcher_veraltet": updater.watcher_ok() and updater.dienst_veraltet(),
        "watcher_fehlt": updater.dienst_fehlt(),
        "authed": authed,
        # Kernkonfiguration steht = das Gateway ist arbeitsfähig. Wird nur benutzt,
        # um im Wizard auf den fehlenden Abschluss-Klick hinzuweisen (siehe Banner
        # in setup.html) — ohne diesen Klick leitet "/" dauerhaft hierher zurück.
        "core_config_done": bool(
            (config.TENANT_ID or s.get("TENANT_ID"))
            and (config.CLIENT_ID or s.get("CLIENT_ID"))
            and s.get("TENANT_DOMAIN")
            # Anmeldenachweis: das Zertifikat (seit v1.10.80); ein Secret
            # aus älteren Installationen zählt weiter.
            and (Path("/app/data/auth.pfx").exists()
                 or config.CLIENT_SECRET or s.get("CLIENT_SECRET"))
        ),
        "bootstrap_client_id": s.get("BOOTSTRAP_CLIENT_ID", ""),
        "smime_postfaecher": sum(1 for c in (s.get("MAILBOX_CONFIG") or {}).values() if isinstance(c, dict) and c.get("smime")),
        "bootstrap_redirect_uris": s.get("BOOTSTRAP_REDIRECT_URIS", []),
        "sso_redirect_uri": _build_redirect_uri(sso=True),
        "redirect_uri": _build_redirect_uri(),
        "webui_port": config.WEBUI_PORT,
        # Region/Ressourcengruppe der VM als Vorschlag für den Key-Vault-Schritt
        # — leer außerhalb Azure, dann greifen die statischen Vorgaben.
        "vm_location": __import__("azure_imds").location(),
        "vm_resource_group": __import__("azure_imds").resource_group(),
    }
    effective["modus_gewaehlt"] = _modus_gewaehlt(s, effective)
    # Angelegte EXO-Objekte zum Anzeigen im Connector-Schritt — Regelnamen aus der EINEN
    # Quelle (waechter_regel/regel_split), Connector-Namen aus dem Gateway-Namen.
    import regel_split
    import waechter_regel
    _gw = _gateway_name()
    effective["exo_connector_out"] = f"{_gw} - Outbound"
    effective["exo_connector_in"] = f"{_gw} - Inbound"
    effective["exo_rule_sig"] = waechter_regel.regelname()
    effective["exo_split_aktiv"] = regel_split.split_aktiv()
    effective["exo_rule_smime"] = regel_split.smime_regelname()
    effective["exo_dg_sig"] = regel_split.signatur_dg_name()
    effective["exo_dg_smime"] = regel_split.smime_dg_name()
    import tls_erneuerung
    effective["tls_erneuerung"] = tls_erneuerung.stand()
    # Der gespeicherte Hostname vor der Adresse im Browser: Wer intern zugreift, bekäme sonst Manifest-Adressen,
    # die Microsoft nicht erreicht.
    import aussenadresse
    addin_base_url = (aussenadresse.konfiguriert() or _addin_base_url(request)).rstrip("/")
    addin_bereit = _addin_bereitstellung()
    # Fassungen der Outlook-Add-ins frisch bestimmen — sonst zeigte die Seite
    # den Stand des letzten Manifest-Abrufs (nach einem Update oft veraltet).
    try:
        from webui.routen.addin import manifest_staende_auffrischen
        manifest_staende_auffrischen()
    except Exception as exc:                                # noqa: BLE001
        log.warning("Einrichtung: Add-in-Fassungen nicht aufgefrischt: %s", exc)
    # Fassung des Teams-Pakets neben dem Download — das Admin Center zeigt keine
    # Versionsnummer, nur „Last modified“; `seit` ist der Vergleichswert.
    try:
        import teams_katalog
        # Bereitgestellt (TEAMS_APP_AKTIV): Fassung im Teams-Katalog dagegenhalten
        # (und merken — daraus entsteht die Aufgabe). Braucht AppCatalog.Read.All;
        # fehlt sie, sagt die Seite das, statt zu raten.
        if teams_katalog.aktiv("signatur"):
            teams_app = await teams_katalog.stand("signatur", addin_base_url)
        else:
            from webui.routen.addin import _teams_manifest
            teams_app = {"version": _teams_manifest(addin_base_url)["version"],
                         "seit": (settings_store.get("_TEAMS_APP_STAND") or {}).get("seit", "")}
    except Exception as exc:
        log.warning("Einrichtung: Fassung des Teams-Pakets nicht ermittelt: %s", exc)
        teams_app = None
    return templates.TemplateResponse(
        request=request, name="setup.html",
        context={
            "s": s, "e": effective, "active": "setup", "gateway_name": _gateway_name(),
            "addin_bereit": addin_bereit, "bausteine": __import__("bausteinquelle"),
            "self_datenschutz_url": settings_store.get("SELF_DATENSCHUTZ_URL") or "",
            "self_nutzung_url": settings_store.get("SELF_NUTZUNGSBEDINGUNGEN_URL") or "",
            "plan": _schrittplan(effective, addin_bereit), "verweis": _verweis, "adressen": _adressen(addin_base_url),
            "postfachzahl": _postfachzahl(), "pool_ab": POOL_AB_POSTFAECHERN,
            "pool_anbieten": bool(settings_store.get("APP_POOL")) or _postfachzahl() >= POOL_AB_POSTFAECHERN,
            "verteil_stunden": addin_verteilung.STUNDEN,
            "gateway_signiert": __import__("policies").gateway_baut("sig"),
            "addin_modus": settings_store.addin_modus(),
            "addin_manifest_url": addin_base_url + "/addin/manifest.xml",
            "addin_url_warning": _addin_url_warning(addin_base_url),
            "teams_app": teams_app,
            # Das Add-in, das beim Verfassen selbst einfügt, und der Knopf.
            # Fassung des Knopf-Manifests (wie beim Verfassen-Add-in) — sonst stünde
            # die Soll-Fassung nur in der Aufgabe, nicht am Abschnitt.
            "addin_umstieg": __import__("addin_umstieg").lage(),
            "app_bereich": __import__("app_bereich").karte(),
            "addin_namen": __import__("webui.routen.addin", fromlist=["x"]).addin_namen(),
            "teams_name": _teams_name(),
            "addin_mail": __import__("notification").versand_moeglich() and __import__("notification")._should_notify("NOTIFY_ADDINS"),
            "addin_folgt": __import__("html").unescape(__import__("webui.routen.addin", fromlist=["x"])._manifest_texte(gen=2)["name_knopf"]),
            "addin_knopf": {k: (settings_store.get("_ADDIN_MANIFEST_STAND") or {}).get(k, "")
                            for k in ("version", "seit", "grund")},
            "addin_verfassen": {"url": addin_base_url + "/addin/verfassen/manifest.xml",
                                **{k: (settings_store.get("_ADDIN_VERFASSEN_STAND") or {}).get(k, "")
                                   for k in ("version", "seit", "grund")}},
            # Das Add-in „S/MIME-Optionen“: Fassung wie bei den anderen Add-ins (Gateway-Version der letzten Manifest-Änderung).
            "addin_senden": {"url": addin_base_url + "/addin/senden/manifest.xml",
                             **{k: (settings_store.get("_ADDIN_SENDEN_STAND") or {}).get(k, "")
                                for k in ("version", "seit", "grund")},
                             "fassung": (settings_store.get("_ADDIN_SENDEN_STAND") or {}).get("version", "")},
            # Hybrid-Nutzer: Add-ins in Exchange lokal bereitstellen (New-App) —
            # nur, solange es Hybrid-Nutzer geben kann (Option an oder Einträge da).
            "addin_lokal": _addin_lokal(addin_base_url),
            # Befehle zum Aktualisieren der zentral bereitgestellten Add-ins (nur zum Kopieren).
            "addin_zentral": _addin_zentral(addin_base_url),
            "addin_tabelle": await asyncio.to_thread(_addin_tabelle, addin_base_url),
            "addin_zentral_anmeldung": __import__("webui.routen.addin", fromlist=["x"]).ZENTRAL_ANMELDUNG,
            "webui_port": config.WEBUI_PORT,
            "auto_ausnahme": regel_auto_ausnahme.gemerkt(),
            "eingang_connector": _eingang_connector(),
        },
    )


def _eingang_connector() -> dict | None:
    """Stand für den Connector-Schritt, None = nichts zu zeigen (Modus SMTP oder nichts eingerichtet)."""
    import eingang_connector as ec
    if settings_store.reinject_mode() not in ec.GRAPH_MODI:
        return None
    return {**ec.gemerkt(), "name": ec.name(), "tage": ec.TAGE, "gebraucht": ec.gebraucht_von()}


def _teams_name() -> str:
    """Name der Teams-App, wie sie im Paket steht."""
    import html
    from webui.routen.addin import _manifest_texte
    return html.unescape(_manifest_texte()["knopf"])


def _addin_zentral(base: str) -> list[dict]:
    """Befehle für „Integrierte Apps“ (addin.zentral_bereitstellung) — leer ohne Außenadresse."""
    if not base or "://" not in base:
        return []
    try:
        from webui.routen.addin import zentral_bereitstellung
        return zentral_bereitstellung(base)
    except Exception as exc:                                # noqa: BLE001
        log.warning("Einrichtung: Befehle für Integrierte Apps nicht erzeugt: %s", exc)
        return []


def _addin_tabelle(base: str) -> dict | None:
    """Die Tabelle der Add-ins (addin_hochladen.uebersicht) — None ohne Außenadresse."""
    if not _addin_zentral(base):
        return None
    try:
        from webui.routen.addin_hochladen import uebersicht
        return uebersicht(base)
    except Exception as exc:                                # noqa: BLE001
        log.warning("Einrichtung: Übersicht der Add-ins nicht erzeugt: %s", exc)
        return None


def _addin_lokal(base: str) -> list[dict]:
    """Befehle für Exchange lokal (addin.lokal_bereitstellung) — leer, solange
    es keine Hybrid-Nutzer geben kann."""
    import exo_mailboxes
    eintraege = (settings_store.get("MAILBOX_CONFIG") or {}).values()
    if not (exo_mailboxes.hybrid_eingeschaltet()
            or any(isinstance(c, dict) and c.get("hybrid") for c in eintraege)):
        return []
    try:
        from webui.routen.addin import lokal_bereitstellung
        return lokal_bereitstellung(base)
    except Exception as exc:                                # noqa: BLE001
        log.warning("Einrichtung: Befehle für Exchange lokal nicht erzeugt: %s", exc)
        return []


@router.post("/api/setup/tls/import-pfx")
async def api_tls_import_pfx(
    user: str = Depends(_require_admin),
    pfx_file: UploadFile = File(...),
    password: str = Form(""),
    allow_mismatch: bool = Form(False),
):
    """Vorhandenes TLS-Zertifikat als PFX/PKCS#12 importieren (Alternative zu
    Let's Encrypt für Betreiber, die Port 80 nicht öffnen wollen).

    `allow_mismatch` übergeht bewusst die Hostname-Prüfung (Import trotzdem)."""
    import tls_cert
    host = (settings_store.get("PUBLIC_HOSTNAME")
            or settings_store.get("LE_DOMAIN") or "").strip()
    daten = await pfx_file.read()
    try:
        info = tls_cert.install_pfx(daten, password, host, allow_mismatch)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:                                 # noqa: BLE001
        log.error("TLS-PFX-Import fehlgeschlagen: %s", exc)
        raise HTTPException(400, f"Import fehlgeschlagen: {exc}")
    if host:
        settings_store.update({"LE_DOMAIN": host})
    log.info("TLS-Zertifikat aus PFX importiert von %s (Namen: %s%s)",
             user, ", ".join(info["hostnames"]),
             "; übergangen: " + info["warnung"] if info.get("warnung") else "")
    return JSONResponse({"ok": True,
                         "detail": "Zertifikat importiert. Neustart erforderlich.",
                         **info})


@router.get("/api/setup/tls/stand")
async def api_tls_stand(_=Depends(_require_admin)):
    """Zertifikat auf der Platte gegen das beim Start geladene — nur lesend. Die
    Seite fragt es nach einem abgerissenen Abruf ab (tls_stand-Docstring)."""
    import tls_stand
    return JSONResponse({"ok": True, **tls_stand.stand()})


@router.post("/api/setup/app-bereich")
async def api_app_bereich(request: Request, user: str = Depends(_require_admin)):
    """Zugriff der Gateway-App einschränken ({"an": true}), aufheben ({"an": false}) oder abgleichen ({})."""
    import asyncio

    import app_bereich
    import aufgaben
    import setup_wizard
    try:
        d = await request.json()
    except Exception:                                           # noqa: BLE001
        d = {}
    wunsch = d.get("an") if isinstance(d, dict) else None
    if isinstance(wunsch, bool):
        r = await asyncio.to_thread(app_bereich.schalten, wunsch)
        log.info("Zugriffsbeschränkung der App %s durch %s: %s", "an" if wunsch else "aus", user, r["text"])
    elif not app_bereich.an():
        return JSONResponse({"ok": False, "error": "Die Einschränkung ist aus."}, status_code=409)
    else:
        await asyncio.to_thread(setup_wizard.app_scope_nachziehen)
        zustand, befund, _zu_tun = app_bereich.bewerten()
        r = {"ok": zustand == "ok", "text": befund}
    aufgaben.vergessen()
    return JSONResponse({"ok": True, "text": r["text"]} if r["ok"] else {"ok": False, "error": r["text"]},
                        status_code=200 if r["ok"] else 502)


@router.post("/api/setup/tls/dns01/start")
async def api_tls_dns01_start(request: Request, user: str = Depends(_require_admin)):
    """Let's Encrypt DNS-01 (manuell), Schritt 1: Order anlegen, TXT-Record zeigen —
    als Hintergrundauftrag wie Schritt 2 (Bestellung + Autorisierung bei der CA)."""
    import tls_acme_dns
    data = await request.json()
    domain = (data.get("domain") or settings_store.get("PUBLIC_HOSTNAME")
              or settings_store.get("LE_DOMAIN") or "").strip()
    email = (data.get("email") or settings_store.get("LE_EMAIL") or "").strip()
    staging = bool(data.get("staging"))
    if not domain:
        return JSONResponse({"ok": False, "error": "Kein Hostname angegeben."}, status_code=400)
    import tls_cert
    if tls_cert.intern_grund(domain):
        return JSONResponse({"ok": False, "error": tls_cert.intern_grund(domain)}, status_code=400)
    settings_store.update({"LE_DOMAIN": domain})
    if email:
        settings_store.update({"LE_EMAIL": email})

    async def _arbeit() -> dict:
        try:
            rec = await tls_acme_dns.start(domain, email, staging)
        except ValueError:
            raise
        except Exception as exc:                             # noqa: BLE001
            raise RuntimeError(f"Let's-Encrypt-Fehler: {exc}") from exc
        return {**rec, "staging": staging}

    def _erfolg(_rec: dict) -> None:
        log.info("TLS DNS-01 gestartet für %s von %s (staging=%s)", domain, user, staging)
    return _auftrag_starten("dns01_start", _arbeit, user, staging, _erfolg)


@router.post("/api/setup/tls/dns01/finish")
async def api_tls_dns01_finish(user: str = Depends(_require_admin)):
    """Let's Encrypt DNS-01 (manuell), Schritt 2: validieren + Zertifikat holen —
    als Hintergrundauftrag (tls_auftrag), die Antwort kommt sofort."""
    import tls_acme_dns
    p = tls_acme_dns.pending()
    if not p:
        return JSONResponse({"ok": False, "error": "Keine offene DNS-01-Bestellung — "
                             "bitte zuerst Schritt 1 ausführen."}, status_code=400)

    def _erfolg(info: dict) -> None:
        log.info("TLS DNS-01 abgeschlossen von %s (Namen: %s)%s", user,
                 ", ".join(info["hostnames"]),
                 " (Testumgebung, nicht installiert)" if info.get("staging") else "")
    return _auftrag_starten("dns01_hand", tls_acme_dns.finish, user,
                            bool(p.get("staging")), _erfolg)


@router.get("/api/setup/tls/auftrag")
async def api_tls_auftrag(_=Depends(_require_admin)):
    """Stand des letzten Ausstellungsauftrags (tls_auftrag) — nur lesend. Die
    Seite fragt ihn im Takt, nach einem abgerissenen Abruf und beim Laden ab."""
    import tls_auftrag
    st = tls_auftrag.stand()
    if st and st.get("zustand") == tls_auftrag.FERTIG and st.get("art") != "dns01_start":
        st["detail"] = _ausgestellt_text(st.get("ergebnis") or {})
    return JSONResponse({"ok": True, "auftrag": st})


def _auftrag_starten(art: str, arbeit, user: str, staging: bool, erfolg_log):
    import tls_auftrag
    return tls_auftrag.starten_antwort(art, arbeit, user, staging, erfolg_log)


# ── DNS-01 über eine DNS-API (seit v1.12.172) ───────────────────────────────
# Ausstellen hier und Erneuern im Zeitplaner gehen durch tls_acme_dns.automatisch
# — mit den GESPEICHERTEN Einstellungen (die Seite speichert vorher über POST /settings).

@router.post("/api/setup/tls/dns01/test")
async def api_tls_dns01_test(request: Request, user: str = Depends(_require_admin)):
    """Nur lesend: Zonen des Kontos auflisten. Nimmt die Formularwerte
    (ungespeichert); ein leeres oder maskiertes Geheimnis steht für das
    gespeicherte. Antwort und Protokoll ohne Geheimnis."""
    import dns_provider
    import tls_acme_dns
    data = await request.json()
    name = (data.get("provider") or "").strip().lower()
    try:
        p = tls_acme_dns.provider_aus_einstellungen(name, data.get("werte") or {})
        zonen = await asyncio.to_thread(p.zonen)
    except dns_provider.DnsProviderFehler as exc:
        log.warning("DNS-Provider-Test (%s) durch %s: %s", name or "-", user, exc)
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=502)
    log.info("DNS-Provider-Test (%s) durch %s: %d Zone(n)", name, user, len(zonen))
    return JSONResponse({"ok": True, "provider": name, "zonen": zonen})


@router.post("/api/setup/tls/dns01/auto")
async def api_tls_dns01_auto(request: Request, user: str = Depends(_require_admin)):
    """TXT-Record über den gespeicherten DNS-Provider anlegen, ausstellen, aufräumen —
    als Hintergrundauftrag (tls_auftrag): Die Antwort kommt sofort mit der
    Kennung, das Ergebnis über GET /api/setup/tls/auftrag."""
    import tls_acme_dns
    data = await request.json()
    domain = (data.get("domain") or settings_store.get("LE_DOMAIN")
              or settings_store.get("PUBLIC_HOSTNAME") or "").strip()
    email = (data.get("email") or settings_store.get("LE_EMAIL") or "").strip()
    try:
        namen = tls_acme_dns.namen_aus(domain)
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    if not namen:
        return JSONResponse({"ok": False, "error": "Domain fehlt."}, status_code=400)
    import tls_cert
    intern = next((tls_cert.intern_grund(n) for n in namen if tls_cert.intern_grund(n)), "")
    if intern:
        return JSONResponse({"ok": False, "error": intern}, status_code=400)
    provider = settings_store.get("DNS01_PROVIDER") or ""
    if not provider:
        return JSONResponse({"ok": False, "error": "Kein DNS-Provider gewählt und gespeichert."},
                            status_code=400)
    settings_store.update({"LE_DOMAIN": ", ".join(namen), "LE_EMAIL": email})
    staging = bool(data.get("staging"))

    def _erfolg(info: dict) -> None:
        if staging:
            log.info("Let's-Encrypt-Probe (DNS-01, %s, Testumgebung) für %s durch %s bestanden — "
                     "nicht installiert", provider, ", ".join(namen), user)
        else:
            log.info("Let's-Encrypt-Zertifikat (DNS-01, %s) für %s durch %s übernommen",
                     provider, ", ".join(namen), user)
    return _auftrag_starten("dns01_auto",
                            lambda: tls_acme_dns.automatisch(namen, email, staging),
                            user, staging, _erfolg)


def _ausgestellt_text(info: dict) -> str:
    if info.get("staging"):
        return ("Probe bestanden (Let's-Encrypt-Testumgebung). Das Zertifikat am "
                "Gateway bleibt unverändert, kein Neustart nötig.")
    return "Zertifikat ausgestellt. Neustart erforderlich."


@router.post("/api/setup/auth-paste")
async def api_auth_paste(request: Request, user: str = Depends(_require_admin)):
    """
    Accept the URL the browser was redirected to after Azure login
    (user copies it from the address bar after the expected connection-refused page).
    Extracts code+state, runs token exchange and post-auth setup.
    """
    data = await request.json()
    pasted = (data.get("url") or "").strip()

    try:
        parsed = urllib.parse.urlparse(pasted)
        params = urllib.parse.parse_qs(parsed.query)
        code  = params.get("code",  [""])[0]
        state = params.get("state", [""])[0]
        error = params.get("error", [""])[0]
    except Exception:
        raise HTTPException(400, "Ungültige URL")

    if error:
        err_desc = urllib.parse.parse_qs(urllib.parse.urlparse(pasted).query).get("error_description", [""])[0]
        raise HTTPException(400, f"Azure-Fehler: {error} — {err_desc}")
    if not code or not state:
        raise HTTPException(
            400,
            "URL enthält keinen Code oder State. "
            "Bitte die vollständige URL aus der Adressleiste kopieren "
            "(beginnt mit http://localhost:8080/auth/callback?code=…).",
        )

    session = pkce_mod.pop_session(state)
    if not session:
        raise HTTPException(400, "PKCE-Session abgelaufen — bitte erneut auf 'Anmelden' klicken.")

    # Der Ablauf entscheidet die Wirkung — dieselbe Funktion wie beim Rücksprung.
    # Nicht für JEDEN eingefügten Code die Ersteinrichtung — auch nicht für
    # einen aus „Fehlende Berechtigungen erteilen“. SSO/ARM erzeugen eine
    # Browser-Sitzung bzw. ein Nutzer-Token — die gehören nicht in diesen Weg.
    from webui.routen import anmeldung
    flow = session.get("flow", "setup")
    if flow not in anmeldung.NACHLAUF_ABLAEUFE:
        raise HTTPException(400, f"Diese Anmeldung ({flow}) lässt sich nicht über das "
                                 "Einfügen abschließen — bitte erneut starten.")

    try:
        token_resp = await pkce_mod.exchange_code(code, session["verifier"], session["redirect_uri"],
                                                  scopes=session.get("scopes"))
        access_token = token_resp["access_token"]
    except Exception as exc:
        raise HTTPException(500, f"Token-Austausch fehlgeschlagen: {exc}")

    try:
        res = await anmeldung.nachlauf(flow, session, access_token)
    except Exception as exc:
        log.error("Anmeldeablauf %s (eingefügt) fehlgeschlagen: %s", flow, exc)
        raise HTTPException(500, f"Fehler nach dem Login: {exc}")
    log.info("Anmeldeablauf %s (eingefügt) abgeschlossen: ok=%s %s", flow, res["ok"], res["msg"])
    return JSONResponse({"ok": res["ok"], "flow": flow, "error": res["msg"],
                         "app_id": res["app_id"]})


@router.get("/api/setup/zertifikat-abbau")
async def api_zertifikat_abbau(_: str = Depends(_require_admin)):
    """Läuft nach „Erneut anmelden“ noch der Abbau der Client Secrets? Die
    Einrichtungsseite wartet darauf, bevor sie neu lädt."""
    import setup_wizard
    return {"laeuft": setup_wizard.abbau_laeuft()}


# ── Routes: setup API endpoints ────────────────────────────────────────────────

@router.post("/api/setup/bootstrap-client")
async def api_setup_bootstrap_client(request: Request, user: str = Depends(_require_admin)):
    data = await request.json()
    client_id = (data.get("client_id") or "").strip()
    if not client_id:
        raise HTTPException(400, "client_id darf nicht leer sein")
    import uuid
    try:
        client_id = str(uuid.UUID(client_id))
    except ValueError:
        raise HTTPException(400, "Das ist keine Client-ID. Sie steht in Entra auf der Übersicht der App als „Anwendungs-ID (Client)“ und "
                                 "sieht so aus: 00000000-0000-0000-0000-000000000000.")
    settings_store.update({"BOOTSTRAP_CLIENT_ID": client_id})
    # Feinschliff: HTTPS-Redirect optimistisch vormerken, damit bereits der ERSTE Login
    # das selbstschließende Popup nutzt statt Localhost-Paste. Greift nur, wenn diese URI
    # an der App registriert ist (z.B. Migration auf gleichem Hostnamen); andernfalls
    # nutzt der Nutzer den Localhost-Notausgang. patch_bootstrap_redirect_uri korrigiert
    # BOOTSTRAP_REDIRECT_URIS nach dem ersten erfolgreichen Login auf den echten Stand.
    https_uri = _build_redirect_uri(sso=True)
    if https_uri.startswith("https://"):
        def _anhaengen(uris):
            return uris if https_uri in uris else [*uris, https_uri]
        settings_store.aendern("BOOTSTRAP_REDIRECT_URIS", lambda uris: _anhaengen(list(uris or [])))
    log.info("Bootstrap client ID set by %s", user)
    return JSONResponse({"ok": True, "redirect_uri": _build_redirect_uri()})


@router.post("/api/setup/hostname")
async def api_setup_hostname(request: Request, user: str = Depends(_require_admin)):
    data = await request.json()
    import aussenadresse
    try:
        hostname = aussenadresse.hostname_lesen(str(data.get("hostname") or ""))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    settings_store.update({"PUBLIC_HOSTNAME": hostname})
    log.info("Public hostname set to %s by %s", hostname, user)
    return JSONResponse({"ok": True, "hostname": hostname})


@router.post("/api/setup/change-password")
async def api_change_password(request: Request, user: str = Depends(_require_admin)):
    data = await request.json()
    old_pw = (data.get("old_password") or "").strip()
    new_pw = (data.get("password") or "").strip()
    if len(new_pw) < 8:
        raise HTTPException(400, "Passwort muss mindestens 8 Zeichen haben")
    stored_hash = settings_store.get("ADMIN_PASSWORD_HASH") or ""
    if stored_hash and not _verify_password(old_pw, stored_hash):
        raise HTTPException(400, "Aktuelles Passwort falsch")
    hashed = _hash_password(new_pw)
    settings_store.update({"ADMIN_PASSWORD_HASH": hashed})
    log.info("Admin password changed by %s", user)
    resp = JSONResponse({"ok": True})
    # Der Wechsel beendet alle lokalen Sitzungen (sso._kennwort_kennung) —
    # auch die eigene. Wer gerade lokal angemeldet ist, bekommt deshalb sofort
    # ein neues Merkmal; alle anderen müssen sich neu anmelden.
    import sso as sso_mod
    from webui.deps import LOKALER_ADMIN
    from webui.routen.anmeldung import _cookie_secure
    if request.cookies.get(sso_mod.SESSION_COOKIE) and user == LOKALER_ADMIN:
        resp.set_cookie(sso_mod.SESSION_COOKIE,
                        sso_mod.create_session_cookie(LOKALER_ADMIN, local=True),
                        max_age=sso_mod.SESSION_TTL, httponly=True, samesite="lax",
                        secure=_cookie_secure(request))
    return resp


def _addin_bereitstellung() -> dict:
    """Stand der Bereitstellung des Verfassen-Add-ins aus dem gemerkten Katalogstand
    (keine Abfrage): ohne eingeschaltetes Add-in oder bekannte Soll-Fassung unbekannt.
    `dran`: Die Anmeldung (Entra-Login) ist erledigt, erst dann lässt sich Exchange fragen."""
    import addin_verteilung as av
    if not ((config.CLIENT_ID or settings_store.get("CLIENT_ID")) and settings_store.get("TENANT_DOMAIN")):
        return {"zustand": av.BEREIT_UNBEKANNT, "seit": "", "farbe": "aus", "erledigt": False, "dran": False,
                "text": f"Kommt nach {_verweis('step-3')}. Danach steht hier, ob die Add-ins verteilt sind."}
    soll = ""
    if settings_store.get("ADDIN_ENABLED"):
        soll = str((settings_store.get("_ADDIN_VERFASSEN_STAND") or {}).get("version") or "")
    stand = av.bereitstellung("verfassen", soll) if soll else {"zustand": av.BEREIT_UNBEKANNT, "seit": ""}
    farbe, text = av.bereitstellung_text(stand)
    return {**stand, "farbe": farbe, "text": text, "erledigt": av.bereitstellung_erledigt(stand["zustand"]),
            "dran": True}


@router.post("/api/setup/addin/knopf-freigeben")
async def api_addin_knopf_freigeben(user: str = Depends(_require_admin)):
    """Das zurückgehaltene Knopf-Add-in von Hand freigeben (addin_umstieg.freigeben), mit Eintrag im Audit."""
    import addin_umstieg
    import health_check
    vorher = await asyncio.to_thread(addin_umstieg.lage)
    ok, meldung = await asyncio.to_thread(addin_umstieg.freigeben, user)
    if not ok:
        return JSONResponse({"ok": False, "detail": meldung}, status_code=409)
    health_check._append_audit("addin_knopf_freigegeben", "*",
                               f"von Hand durch {user}; Zustand {vorher['zustand']}, {vorher['aktiv']} aktive "
                               f"Postfächer, {vorher['umgestellt']} umgestellt")
    from webui.routen.addin import manifest_staende_auffrischen
    await asyncio.to_thread(manifest_staende_auffrischen)
    return {"ok": True, "message": meldung}


@router.post("/api/setup/addin/stand")
async def api_addin_stand(_=Depends(_require_admin)):
    """„Stand prüfen“: liest die Katalogfassung aus Exchange („Integrierte Apps“) und
    liefert den Stand der Bereitstellung. Scheitert die Abfrage, bleibt der Stand
    „unbekannt“ — nichts wird behauptet."""
    import health_check
    if not _addin_bereitstellung()["dran"]:
        return {"ok": True, **_addin_bereitstellung()}
    erg = await asyncio.to_thread(health_check.katalog_lesen_sync)
    stand = _addin_bereitstellung()
    if not erg["ok"]:
        import addin_verteilung as av
        stand = {"zustand": av.BEREIT_UNBEKANNT, "seit": "", "farbe": "fehler", "erledigt": False,
                 "text": "Stand unbekannt — Exchange ließ sich nicht abfragen (" + erg["fehler"][:160]
                         + "). Der Handweg unten bleibt gültig."}
    return {"ok": True, **stand}


@router.post("/api/setup/exo-connector")
async def api_setup_exo_connector(request: Request, user: str = Depends(_require_admin)):
    """Trigger PowerShell EXO connector setup."""
    import setup_wizard
    import verarbeitung
    if not verarbeitung.braucht_gateway():
        raise HTTPException(409, "Modus Add-in: Es läuft keine Post durch das Gateway — "
                                 "Connector und Transportregeln werden nicht eingerichtet.")

    app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    tenant_domain = settings_store.get("TENANT_DOMAIN") or ""
    hostname = settings_store.get("PUBLIC_HOSTNAME") or ""

    missing = []
    if not app_id:
        missing.append("CLIENT_ID")
    if not tenant_domain:
        missing.append("TENANT_DOMAIN")
    if not hostname:
        missing.append("PUBLIC_HOSTNAME")
    if missing:
        raise HTTPException(400, f"Fehlende Konfiguration: {', '.join(missing)}")

    reinject_mode = settings_store.reinject_mode()
    skip_inbound = reinject_mode in ("graph", "graph_plus")
    sperre = _schritt_sperre('run_exo_connector_setup')
    if sperre.locked():
        raise HTTPException(409, "Dieser Schritt läuft bereits — bitte warten.")
    async with sperre:
        result = await asyncio.to_thread(  # PowerShell-Sitzung: nicht in der Ereignisschleife
            setup_wizard.run_exo_connector_setup,
            app_id=app_id,
            tenant_domain=tenant_domain,
            smtp_proxy_hostname=hostname,
            skip_inbound_connector=skip_inbound,
        )
    if result["ok"]:
        return JSONResponse({"ok": True, "output": result["output"]})
    raise HTTPException(500, result["output"])


@router.post("/api/setup/gen-auth-cert")
async def api_gen_auth_cert(request: Request, user: str = Depends(_require_admin)):
    """Generate a self-signed auth cert, save PFX locally, return public cert PEM."""
    from setup_wizard import _generate_auth_cert, _AUTH_CERT_PATH, _write_auth_pfx

    # Ein BESTEHENDES Auth-Zert nie still ersetzen: Dieser manuelle Weg lädt das
    # neue Zertifikat NICHT in Entra hoch — Connect-ExchangeOnline bräche mit
    # AADSTS700027, bis es von Hand eingefügt ist. Zum Erneuern gehört der
    # Auto-Weg ("Erneut anmelden" unter Entra App-Registrierung: generiert UND lädt in Entra hoch
    # UND tauscht danach). Der manuelle Knopf ist nur der Reparaturweg, wenn noch
    # gar kein Zert vorliegt (die Oberfläche zeigt ihn auch nur dann).
    if _AUTH_CERT_PATH.exists():
        raise HTTPException(409,
            "Es ist bereits ein Auth-Zertifikat hinterlegt. Zum Erneuern bitte unter "
            "„Entra App-Registrierung“ die Funktion 'Erneut anmelden' verwenden: sie generiert das "
            "neue Zertifikat, laedt es automatisch in Entra hoch und tauscht es dann. "
            "Der manuelle Weg wuerde das laufende Zertifikat ersetzen, ohne es in "
            "Entra zu registrieren.")

    try:
        cert_der, pfx_bytes = await asyncio.to_thread(_generate_auth_cert)
    except Exception as exc:
        raise HTTPException(500, f"Zertifikat-Generierung fehlgeschlagen: {exc}")

    _write_auth_pfx(pfx_bytes)
    log.info("Auth certificate generated and saved to %s by %s", _AUTH_CERT_PATH, user)

    # Convert DER → PEM for display/download
    pem_proc = await asyncio.to_thread(lambda: subprocess.run(
        ["openssl", "x509", "-inform", "DER", "-outform", "PEM"],
        input=cert_der, capture_output=True, check=True,
    ))
    cert_pem = pem_proc.stdout.decode()
    return JSONResponse({"ok": True, "cert_pem": cert_pem})


@router.post("/api/setup/smime-rules")
async def api_setup_smime_rules(request: Request, user: str = Depends(_require_admin)):
    """Create S/MIME inbound transport rules in Exchange Online."""
    import setup_wizard

    app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    tenant_domain = settings_store.get("TENANT_DOMAIN") or ""

    missing = []
    if not app_id:
        missing.append("CLIENT_ID")
    if not tenant_domain:
        missing.append("TENANT_DOMAIN")
    if missing:
        raise HTTPException(400, f"Fehlende Konfiguration: {', '.join(missing)}")

    sperre = _schritt_sperre('run_smime_rules_setup')
    if sperre.locked():
        raise HTTPException(409, "Dieser Schritt läuft bereits — bitte warten.")
    async with sperre:
        result = await asyncio.to_thread(  # PowerShell-Sitzung: nicht in der Ereignisschleife
            setup_wizard.run_smime_rules_setup,
            app_id=app_id,
            tenant_domain=tenant_domain,
        )
    if result["ok"]:
        return JSONResponse({"ok": True, "output": result["output"]})
    raise HTTPException(500, result["output"])


@router.post("/api/setup/imap-access")
async def api_setup_imap_access(request: Request, user: str = Depends(_require_admin)):
    """Register EXO Service Principal and grant IMAP FullAccess to all mailboxes."""
    import setup_wizard

    app_id = config.CLIENT_ID or settings_store.get("CLIENT_ID") or ""
    tenant_domain = settings_store.get("TENANT_DOMAIN") or ""

    missing = []
    if not app_id:
        missing.append("CLIENT_ID")
    if not tenant_domain:
        missing.append("TENANT_DOMAIN")
    if missing:
        raise HTTPException(400, f"Fehlende Konfiguration: {', '.join(missing)}")

    sperre = _schritt_sperre('run_imap_access_setup')
    if sperre.locked():
        raise HTTPException(409, "Dieser Schritt läuft bereits — bitte warten.")
    async with sperre:
        result = await asyncio.to_thread(  # PowerShell-Sitzung: nicht in der Ereignisschleife
            setup_wizard.run_imap_access_setup,
            app_id=app_id,
            tenant_domain=tenant_domain,
        )
    if result["ok"]:
        return JSONResponse({"ok": True, "output": result["output"]})
    raise HTTPException(500, result["output"])


@router.get("/api/setup/verify/connector")
async def api_verify_connector(_=Depends(_require_admin)):
    import setup_wizard
    reinject_mode = settings_store.reinject_mode()
    smtp_mode = reinject_mode == "smtp"
    return await asyncio.to_thread(lambda: setup_wizard.verify_connector(smtp_mode=smtp_mode))


@router.get("/api/setup/verify/imap")
async def api_verify_imap(_=Depends(_require_admin)):
    import setup_wizard
    return await asyncio.to_thread(setup_wizard.verify_imap)


@router.get("/api/setup/verify/smime")
async def api_verify_smime(_=Depends(_require_admin)):
    import setup_wizard
    return await asyncio.to_thread(setup_wizard.verify_smime_rules)


@router.get("/api/setup/verify/azure")
async def api_verify_azure(_=Depends(_require_admin)):
    token = await graph_client._acquire_token_async()
    if not token:
        return JSONResponse({"ok": False, "error": graph_client.ohne_token_grund()})
    try:
        async with __import__("httpx").AsyncClient(timeout=10) as client:
            resp = await client.get(
                "https://graph.microsoft.com/v1.0/organization?$select=displayName",
                headers={"Authorization": f"Bearer {token}"},
            )
        resp.raise_for_status()
        orgs = resp.json().get("value", [])
        org = orgs[0].get("displayName", "?") if orgs else "?"
        return JSONResponse({"ok": True, "org": org})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)})


@router.get("/api/setup/verify/sso")
async def api_verify_sso(_=Depends(_require_admin)):
    """Kann sich jemand über Entra anmelden? Live bei Microsoft nachgefragt.

    Ein Vergleich gegen `BOOTSTRAP_REDIRECT_URIS` genügt nicht — das ist die
    EIGENE Kopie, die beim letzten Schreibvorgang entstand. Ändert jemand die
    Registrierung in Azure, merkte das Gateway nichts und behauptete weiter, es
    funktioniere.

    ⚠️ Registriert ist nicht dasselbe wie funktioniert. Diese Prüfung nennt
    deshalb einzeln, was sie tatsächlich weiss:

      * die Rückadresse steht in der Registrierung — LIVE gelesen, nicht aus
        der eigenen Ablage,
      * es ist mindestens ein Entra-Konto zugelassen (ohne das kommt niemand
        durch, auch bei tadelloser Registrierung),
      * die Bootstrap-Anwendung existiert überhaupt noch.

    Was auch sie NICHT weiss: ob die Anmeldung durchläuft. Das zeigt erst ein
    Versuch — Zustimmungsrichtlinien, bedingten Zugriff und gesperrte Konten
    sieht man von hier aus nicht.
    """
    ergebnis: dict = {"ok": False, "schritte": []}

    def schritt(name: str, erfuellt: bool, hinweis: str = ""):
        ergebnis["schritte"].append({"name": name, "ok": erfuellt, "hinweis": hinweis})

    admins = settings_store.get("ADMIN_USERS") or []
    schritt("Mindestens ein Entra-Konto zugelassen", bool(admins),
            f"{len(admins)} eingetragen" if admins
            else "Ohne zugelassenes Konto scheitert die Anmeldung, auch wenn "
                 "alles andere stimmt.")

    client_id = (settings_store.get("BOOTSTRAP_CLIENT_ID") or "").strip()
    schritt("Anwendungskennung hinterlegt", bool(client_id),
            client_id or "Es ist keine Bootstrap-Anwendung eingetragen.")

    import aussenadresse
    basis = aussenadresse.konfiguriert()
    erwartet = f"{basis}/auth/callback" if basis else ""
    schritt("Aussenadresse gesetzt", bool(basis),
            erwartet or "Weder ADDIN_BASE_URL noch PUBLIC_HOSTNAME gesetzt — "
                        "die Rückadresse lässt sich nicht bilden.")

    if not (client_id and erwartet):
        return JSONResponse(ergebnis)

    token = await graph_client._acquire_token_async()
    if not token:
        schritt("Registrierung bei Microsoft gelesen", False,
                "Keine Graph-Zugangsdaten — die Registrierung lässt sich nicht "
                "abfragen.")
        return JSONResponse(ergebnis)

    try:
        import httpx
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                "https://graph.microsoft.com/v1.0/applications"
                f"?$filter=appId eq '{client_id}'"
                "&$select=id,displayName,publicClient,web,spa,api,identifierUris",
                headers={"Authorization": f"Bearer {token}"})
        resp.raise_for_status()
        apps = resp.json().get("value", [])
    except Exception as exc:
        schritt("Registrierung bei Microsoft gelesen", False, str(exc)[:200])
        return JSONResponse(ergebnis)

    if not apps:
        schritt("Bootstrap-Anwendung vorhanden", False,
                f"Zu {client_id} gibt es in diesem Tenant keine Registrierung.")
        return JSONResponse(ergebnis)

    app_obj = apps[0]
    schritt("Bootstrap-Anwendung vorhanden", True, app_obj.get("displayName") or "")

    # Beide Stellen lesen: Eine Anwendung kann die Rückadresse als öffentlicher
    # Client ODER unter „web" führen — je nachdem, wie sie angelegt wurde. Nur
    # eine davon zu prüfen ergäbe einen Fehlalarm.
    import setup_wizard
    registriert = setup_wizard.rueckadressen(app_obj)
    passt = erwartet in registriert
    schritt("Rückadresse in der Registrierung", passt,
            erwartet if passt else
            f"Gebraucht wird {erwartet}. Dort steht: "
            + (", ".join(registriert) or "nichts"))

    # NAA (Verfassen-Add-in, stille Tab-Anmeldung): dieselbe Soll-Funktion wie
    # der Setzer im Einrichtungs-Login — was er noch ergänzen würde, fehlt.
    fehlt = setup_wizard.naa_luecken(app_obj, client_id)
    schritt("Anmeldung für Add-in und Tab (NAA)", not fehlt,
            "vollständig" if not fehlt else
            "Es fehlt: " + "; ".join(fehlt) + ". „In Entra ergänzen“ trägt es nach.")
    # Anmeldung per Microsoft-Knopf (SSO, Add-in-Login, Self-Service): Web-
    # Rückadresse + ID-Token-Ausgabe — dieselbe Soll-Funktion wie der Setzer.
    implicit = setup_wizard.implicit_luecke(app_obj)
    schritt("Anmeldung per Microsoft-Knopf (Implicit)", not implicit,
            "vollständig" if not implicit else
            "Es fehlt: " + implicit + ". „In Entra ergänzen“ trägt es nach.")
    if fehlt or implicit:
        ergebnis["nachholen"] = "/api/addin/update-redirect-uri"

    # Den gemerkten Stand (Anzeige „Aktuell registriert“) still auffrischen —
    # eine Buchhaltung der Oberfläche, kein Befund, deshalb ohne Meldung.
    if sorted(registriert) != sorted(settings_store.get("BOOTSTRAP_REDIRECT_URIS") or []):
        settings_store.update({"BOOTSTRAP_REDIRECT_URIS": registriert})

    ergebnis["ok"] = all(s["ok"] for s in ergebnis["schritte"])
    return JSONResponse(ergebnis)


@router.post("/api/setup/modus-gewaehlt")
async def api_setup_modus_gewaehlt(_: str = Depends(_require_admin)):
    """Merkt, dass die Betriebsart bewusst gespeichert wurde (auch wenn es die Vorgabe ist)."""
    settings_store.force_update({"_MODUS_GEWAEHLT": True})
    return JSONResponse({"ok": True})


QUELLEN = {"addin": (True, False), "gateway": (False, True), "beide": (True, True)}


@router.post("/api/setup/bausteine")
async def api_setup_bausteine(body: dict, user: str = Depends(_require_admin)):
    """Wer setzt Signatur, interne Signatur, Banner und Disclaimer? Jeder Baustein braucht eine Antwort."""
    from bausteinquelle import BAUSTEINE
    wahl = {b: QUELLEN.get(str(body.get(b))) for b, _ in BAUSTEINE}
    if ohne := [name for b, name in BAUSTEINE if wahl[b] is None]:
        return JSONResponse({"ok": False, "error": "Keine Wahl für: " + ", ".join(ohne)}, status_code=400)
    neu = {f"BAUSTEIN_{b.upper()}_{teil}": w for b, paar in wahl.items() for teil, w in zip(("ADDIN", "GATEWAY"), paar)}
    if any(addin for addin, _ in wahl.values()):
        neu["ADDIN_ENABLED"] = True             # sonst wäre das Add-in gewählt, aber nicht bereitzustellen
    settings_store.update(neu)
    settings_store.force_update({"_BAUSTEINE_GEWAEHLT": True})
    log.info("Einrichtung: Quelle der Bausteine gewählt von %s: %s", user, {b: body[b] for b in wahl})
    return JSONResponse({"ok": True})


@router.post("/api/setup/mark-complete")
async def api_setup_complete(request: Request, user: str = Depends(_require_admin)):
    """Einrichtung abschließen: erst die Abnahme, offene Pflichtpunkte brauchen ein „trotzdem“.

    Das Auslieferungs-Kennwort sperrt immer, auch mit „trotzdem“. Eine schon abgeschlossene
    Einrichtung bleibt abgeschlossen, hier wird nichts zurückgenommen."""
    if settings_store.get("SETUP_COMPLETE"):
        return JSONResponse({"ok": True})
    if _password_change_required():
        return JSONResponse({"ok": False, "gesperrt": True, "schritt": "step-1",
                             "error": "Zuerst ein eigenes Admin-Passwort setzen. Mit dem Standard-Passwort "
                                      "lässt sich die Einrichtung nicht abschließen."}, status_code=409)
    try:
        daten = await request.json()
    except ValueError:                     # leerer Rumpf
        daten = {}
    trotzdem = isinstance(daten, dict) and daten.get("trotzdem") is True
    if not trotzdem:
        import abnahme
        bericht = await asyncio.to_thread(abnahme.bericht)
        offen = _pflicht_offen(bericht["punkte"])
        if offen:
            return JSONResponse({"ok": False, "offene_pflicht": offen, "bericht": bericht,
                                 "error": "Noch offen: " + ", ".join(p["name"] for p in offen)}, status_code=409)
    settings_store.update({"SETUP_COMPLETE": True})
    log.info("Setup marked complete by %s%s", user, " (offene Pflichtpunkte bewusst übergangen)" if trotzdem else "")
    return JSONResponse({"ok": True})


# Ohne diese Punkte arbeitet das Gateway nicht. Alles Übrige aus der Abnahme ist Feinarbeit und hält den Abschluss
# nicht auf. Name wie in abnahme.PRUEFUNGEN → kurze Bezeichnung für die Rückfrage.
PFLICHTPUNKTE = {
    "_admin_passwort": "Passwort", "_aussenadresse": "Öffentliche Adresse", "_tls": "Zertifikat",
    "_exchange": "Anmeldung bei Microsoft", "_rueckweg": "Rückweg zu Exchange",
}


def _pflicht_offen(punkte: list[dict]) -> list[dict]:
    """Pflichtpunkte, die nicht bestanden sind; ein nicht prüfbarer zählt als offen."""
    import abnahme
    import verarbeitung
    offen = []
    for pruefung, punkt in zip(abnahme.PRUEFUNGEN, punkte):
        kurz = PFLICHTPUNKTE.get(pruefung.__name__)
        if kurz and punkt["zustand"] in (abnahme.OFFEN, abnahme.UNBEKANNT):
            offen.append({"name": kurz + (" (nicht prüfbar)" if punkt["zustand"] == abnahme.UNBEKANNT else ""),
                          "zu_tun": punkt["zu_tun"]})
    # Die Abnahme sieht nur, ob der Weg zurück eingetragen ist, nicht ob Exchange überhaupt etwas herschickt.
    if verarbeitung.braucht_gateway() and not settings_store.get("EXO_CONNECTOR_CREATED"):
        offen.append({"name": "Exchange-Connector", "zu_tun": f"{_verweis('step-7')} abschließen."})
    return offen


@router.post("/api/setup/test-graph")
async def api_test_graph(request: Request, user: str = Depends(_require_admin)):
    """Quick connectivity test — fetch own organization info."""
    token = await graph_client._acquire_token_async()
    if not token:
        raise HTTPException(503, "Keine Graph-Zugangsdaten konfiguriert")
    try:
        async with __import__("httpx").AsyncClient(timeout=10) as client:
            resp = await client.get(
                "https://graph.microsoft.com/v1.0/organization?$select=displayName",
                headers={"Authorization": f"Bearer {token}"},
            )
        resp.raise_for_status()
        orgs = resp.json().get("value", [])
        name = orgs[0].get("displayName", "?") if orgs else "?"
        return JSONResponse({"ok": True, "org": name})
    except Exception as exc:
        raise HTTPException(500, str(exc))


@router.post("/api/setup/notification-dg")
async def api_setup_notification_dg(request: Request, user: str = Depends(_require_admin)):
    """Create/update notification Distribution Group in EXO and save recipients."""
    import setup_wizard
    data = await request.json()
    recipients = [r.strip().lower() for r in (data.get("recipients") or []) if r.strip()]
    extern = bool(data.get("accept_external"))
    result = await asyncio.get_event_loop().run_in_executor(
        None, setup_wizard.run_notification_dg_update, recipients, extern,
        str(data.get("name") or ""), str(data.get("adresse") or "")
    )
    if result.get("ok"):
        patch: dict = {"NOTIFICATION_RECIPIENTS": recipients,
                       "NOTIFICATION_DG_ACCEPT_EXTERNAL": extern, "NOTIFICATION_DG_EXTERN_ENTSCHIEDEN": True}
        if result.get("email"):
            patch["NOTIFICATION_DG_EMAIL"] = result["email"]
        settings_store.update(patch)
        log.info("Notification DG updated by %s: %d members, DG=%s, extern=%s",
                 user, len(recipients), result.get("email"), extern)
    return JSONResponse({
        "ok": result.get("ok", False),
        "email": result.get("email", ""),
        "fehler": result.get("fehler", 0),
        "output": result.get("output", ""),
        "error": "" if result.get("ok") else (result.get("output") or "Exchange hat die Liste nicht angenommen."),
    })


@router.post("/api/setup/benachrichtigung-anzeigenamen")
async def api_setup_benachrichtigung_anzeigenamen(request: Request, _: str = Depends(_require_admin)):
    """Nach einer Änderung des Gateway-Namens: Anzeigenamen der Admin-Gruppe und des Absenderpostfachs nachziehen."""
    import setup_wizard
    alt = str((await request.json()).get("alt") or "").strip()
    r = await asyncio.to_thread(setup_wizard.run_benachrichtigung_anzeigenamen, alt)
    return JSONResponse({"ok": bool(r.get("ok")), "geaendert": r.get("geaendert", 0),
                         "error": "" if r.get("ok") else (r.get("output") or "Exchange hat nicht geantwortet.")})


# ── Azure Key Vault API endpoints ─────────────────────────────────────────────

@router.get("/api/setup/keyvault/test")
async def api_keyvault_test(url: str = "", _: str = Depends(_require_admin)):
    """Test Key Vault connectivity. ?url=https://... to test a specific URL."""
    import keyvault
    ok, msg = await keyvault.test_connection(url or None)
    return JSONResponse({"ok": ok, "message": msg})


@router.get("/api/setup/keyvault/arm-auth-url")
async def api_keyvault_arm_auth_url(request: Request, _: str = Depends(_require_admin)):
    """Return an auth URL for the user to grant delegated ARM access."""
    redirect_uri = _build_redirect_uri(sso=True)
    _state, auth_url = pkce_mod.create_session(
        redirect_uri, scopes=pkce_mod.ARM_SCOPES, flow="arm"
    )
    return JSONResponse({"auth_url": auth_url})


@router.post("/api/setup/keyvault/arm-paste")
async def api_keyvault_arm_paste(request: Request, user: str = Depends(_require_admin)):
    """Exchange pasted ARM callback URL for a delegated ARM token and store it in-memory."""
    import keyvault
    body = await request.json()
    url = (body.get("url") or "").strip()
    parsed = urllib.parse.urlparse(url)
    params = urllib.parse.parse_qs(parsed.query)
    code  = (params.get("code")  or [""])[0]
    state = (params.get("state") or [""])[0]
    error = (params.get("error") or [""])[0]
    if error:
        raise HTTPException(400, error)
    if not code or not state:
        raise HTTPException(400, "URL enthält keinen Code oder State")
    session_obj = pkce_mod.pop_session(state)
    if not session_obj:
        raise HTTPException(400, "Sitzung abgelaufen — bitte erneut auf 'Azure-Zugriff holen' klicken")
    if session_obj.get("flow") != "arm":
        raise HTTPException(400, "Falscher Flow-Typ")
    try:
        token_resp = await pkce_mod.exchange_code(
            code, session_obj["verifier"], session_obj["redirect_uri"],
            scopes=pkce_mod.ARM_SCOPES,
        )
    except Exception as exc:
        raise HTTPException(400, f"Token-Austausch fehlgeschlagen: {exc}")
    arm_token = token_resp.get("access_token")
    if not arm_token:
        raise HTTPException(400, "Kein ARM-Token erhalten")
    expires_in = int(token_resp.get("expires_in", 3600))
    upn = _get_session_user(request) or user
    keyvault.store_user_arm_token(upn, arm_token, expires_in)
    log.info("ARM delegated token stored for %s (expires_in=%s)", upn, expires_in)
    return JSONResponse({"ok": True})


@router.get("/api/setup/keyvault/subscriptions")
async def api_keyvault_subscriptions(request: Request, _: str = Depends(_require_admin)):
    """List Azure subscriptions — uses delegated user token if available, else app SP."""
    import keyvault
    upn = _get_session_user(request) or ""
    user_tok = keyvault.get_user_arm_token(upn) if upn else None
    ok, msg, subs = await keyvault.list_subscriptions(arm_token=user_tok)
    return JSONResponse({"ok": ok, "message": msg, "subscriptions": subs,
                         "delegated": bool(user_tok)})


@router.get("/api/setup/keyvault/resource-groups")
async def api_keyvault_resource_groups(request: Request, subscription_id: str,
                                        _: str = Depends(_require_admin)):
    """List resource groups — uses delegated user token if available, else app SP."""
    import keyvault
    upn = _get_session_user(request) or ""
    user_tok = keyvault.get_user_arm_token(upn) if upn else None
    ok, msg, rgs = await keyvault.list_resource_groups(subscription_id, arm_token=user_tok)
    return JSONResponse({"ok": ok, "message": msg, "resource_groups": rgs})


@router.get("/api/setup/keyvault/vaults")
async def api_keyvault_vaults(request: Request, subscription_id: str,
                               _: str = Depends(_require_admin)):
    """List Key Vaults in subscription — uses delegated user token if available."""
    import keyvault
    upn = _get_session_user(request) or ""
    user_tok = keyvault.get_user_arm_token(upn) if upn else None
    ok, msg, vaults = await keyvault.list_vaults(subscription_id, arm_token=user_tok)
    return JSONResponse({"ok": ok, "message": msg, "vaults": vaults})


@router.post("/api/setup/keyvault/create")
async def api_keyvault_create(request: Request, user: str = Depends(_require_admin)):
    """Create a new Azure Key Vault — uses delegated user token if available."""
    import keyvault
    import graph_client as _gc
    data = await request.json()
    subscription_id = (data.get("subscription_id") or "").strip()
    resource_group = (data.get("resource_group") or "").strip()
    vault_name = (data.get("vault_name") or "").strip()
    location = (data.get("location") or "").strip()
    create_rg = bool(data.get("create_rg", False))
    if not all([subscription_id, resource_group, vault_name, location]):
        raise HTTPException(400, "subscription_id, resource_group, vault_name, location sind Pflichtfelder")
    tenant_id, client_id, _ = _gc._get_effective_credentials()
    if not tenant_id or not client_id:
        raise HTTPException(400, "Entra-App-Registrierung noch nicht konfiguriert")
    upn = _get_session_user(request) or user
    user_tok = keyvault.get_user_arm_token(upn) if upn else None
    ok, message, vault_url, *_rest = await keyvault.create_vault(
        subscription_id, resource_group, vault_name, location,
        tenant_id, client_id, create_rg, arm_token=user_tok,
    )
    resource_id = _rest[0] if _rest else ""
    return JSONResponse({"ok": ok, "message": message, "vault_url": vault_url, "resource_id": resource_id})


@router.post("/api/setup/keyvault/assign-role")
async def api_keyvault_assign_role(request: Request, user: str = Depends(_require_admin)):
    """Idempotently assign Key Vault Crypto Officer role to the app SP on a given vault."""
    import keyvault
    import graph_client as _gc
    data = await request.json()
    resource_id = (data.get("resource_id") or "").strip()
    vault_url = (data.get("vault_url") or "").strip()
    upn = _get_session_user(request) or user
    user_tok = keyvault.get_user_arm_token(upn) if upn else None
    if not resource_id:
        # Frontend doesn't always know the resource_id (e.g. after a page reload where
        # only KEYVAULT_URL was persisted) — resolve it by vault name via Resource Graph.
        if not vault_url:
            raise HTTPException(400, "resource_id oder vault_url ist Pflichtfeld")
        resource_id = await keyvault.find_vault_resource_id(vault_url, arm_token=user_tok) or ""
        if not resource_id:
            return JSONResponse({
                "ok": False,
                "message": (
                    f"Vault '{vault_url}' wurde in keiner sichtbaren Subscription gefunden — "
                    "prüfe, ob das angemeldete Azure-Konto Zugriff auf die Subscription/Resource "
                    "Group des Vaults hat."
                ),
            })
    _, client_id, _ = _gc._get_effective_credentials()
    if not client_id:
        raise HTTPException(400, "Entra-App-Registrierung noch nicht konfiguriert")
    ok, message = await keyvault.ensure_crypto_officer_role(resource_id, client_id, arm_token=user_tok)
    if ok:
        settings_store.update({"KEYVAULT_RESOURCE_ID": resource_id})
    return JSONResponse({"ok": ok, "message": message, "resource_id": resource_id})


@router.post("/api/setup/keyvault/save")
async def api_keyvault_save(request: Request, _: str = Depends(_require_admin)):
    """Save Key Vault URL to settings."""
    data = await request.json()
    kv_url = (data.get("url") or "").strip().rstrip("/")
    resource_id = (data.get("resource_id") or "").strip()
    bisher = (settings_store.get("KEYVAULT_URL") or "").strip().rstrip("/")
    to_save = {"KEYVAULT_URL": kv_url}
    if resource_id:
        to_save["KEYVAULT_RESOURCE_ID"] = resource_id
    elif kv_url != bisher:
        # Ausgetragen oder anderer Vault ohne neue Ressourcen-ID: Die alte
        # gehört nicht mehr dazu. Bliebe sie stehen, benutzte „Rolle
        # sicherstellen“ sie für die Rollenzuweisung — am alten Vault.
        # Der Assistent löst sie bei Bedarf über den Vault-Namen neu auf.
        to_save["KEYVAULT_RESOURCE_ID"] = ""
    settings_store.update(to_save)
    log.info("Key Vault URL saved: %s", kv_url or "(cleared)")
    return JSONResponse({"ok": True})


# ── Remote Domain: castle.cloud ───────────────────────────────────────────────

@router.get("/api/setup/remote-domain-castle")
async def api_remote_domain_get(user: str = Depends(_require_admin)):
    import setup_wizard as _sw
    result = await asyncio.get_event_loop().run_in_executor(
        None, _sw.get_remote_domain_castle
    )
    return JSONResponse(result)


@router.post("/api/setup/remote-domain-castle")
async def api_remote_domain_configure(user: str = Depends(_require_admin)):
    import setup_wizard as _sw
    result = await asyncio.get_event_loop().run_in_executor(
        None, _sw.configure_remote_domain_castle
    )
    log.info("Remote Domain castle.cloud configured by %s: %s", user, result.get("ok"))
    return JSONResponse(result)


@router.delete("/api/setup/remote-domain-castle")
async def api_remote_domain_remove(user: str = Depends(_require_admin)):
    import setup_wizard as _sw
    result = await asyncio.get_event_loop().run_in_executor(
        None, _sw.remove_remote_domain_castle
    )
    log.info("Remote Domain castle.cloud removed by %s: %s", user, result)
    return JSONResponse(result)


# ── Empfängerbedingung an der Signatur-Regel (regel_bedingung.py) ────────────

@router.get("/api/setup/regel/empfaengerbedingung")
async def api_regel_empfaengerbedingung(user: str = Depends(_require_admin)):
    import regel_bedingung
    return JSONResponse({"ok": True, **await asyncio.to_thread(regel_bedingung.pruefen)})


@router.post("/api/setup/regel/empfaengerbedingung-entfernen")
async def api_regel_empfaengerbedingung_entfernen(user: str = Depends(_require_admin)):
    import regel_bedingung
    return JSONResponse(await asyncio.to_thread(regel_bedingung.entfernen, user))


# ── Loop-Kennung an den Gateway-Regeln (regel_kennung.py) ────────────────────

@router.get("/api/setup/regel/schleifenkennung")
async def api_regel_schleifenkennung(user: str = Depends(_require_admin)):
    import regel_kennung
    return JSONResponse({"ok": True, **await asyncio.to_thread(regel_kennung.pruefen)})


@router.post("/api/setup/regel/schleifenkennung-angleichen")
async def api_regel_schleifenkennung_angleichen(user: str = Depends(_require_admin)):
    import regel_kennung
    return JSONResponse(await asyncio.to_thread(regel_kennung.angleichen, user))


# ── Auto-Antwort-Ausnahme an den Routing-Regeln (regel_auto_ausnahme.py) ─────

@router.get("/api/setup/regel/auto-ausnahme")
async def api_regel_auto_ausnahme(user: str = Depends(_require_admin)):
    import regel_auto_ausnahme
    import regel_vorrang
    befund = await asyncio.to_thread(regel_auto_ausnahme.pruefen)
    await asyncio.to_thread(regel_vorrang.pruefen)          # derselbe Knopf „Regeln prüfen“ frischt auch diesen Befund auf
    return JSONResponse({"ok": True, **befund})


@router.post("/api/setup/regel/auto-ausnahme-ergaenzen")
async def api_regel_auto_ausnahme_ergaenzen(user: str = Depends(_require_admin)):
    import regel_auto_ausnahme
    return JSONResponse(await asyncio.to_thread(regel_auto_ausnahme.ergaenzen, user))


# ── Eingangs-Connector ohne Aufgabe in den Graph-Modi (eingang_connector.py) ──

@router.get("/api/setup/eingang-connector")
async def api_eingang_connector(user: str = Depends(_require_admin)):
    import eingang_connector
    return JSONResponse({"ok": True, **await asyncio.to_thread(eingang_connector.pruefen)})


@router.post("/api/setup/eingang-connector/entfernen")
async def api_eingang_connector_entfernen(user: str = Depends(_require_admin)):
    import eingang_connector
    return JSONResponse(await asyncio.to_thread(eingang_connector.entfernen, user))


# ── App-Pool API ──────────────────────────────────────────────────────────────

@router.get("/api/setup/app-pool/status")
async def api_app_pool_status(user: str = Depends(_require_admin)):
    import graph_client as _gc
    pool = _gc.get_pool_status()
    raw = settings_store.get("APP_POOL") or []
    return {"pool": pool, "count": len(pool), "configured": len(raw)}


@router.post("/api/setup/app-pool/add")
async def api_app_pool_add(request: Request, user: str = Depends(_require_admin)):
    """Create a new pool app via Bootstrap PKCE token and append to APP_POOL."""
    data = await request.json()
    token = (data.get("token") or "").strip()
    if not token:
        raise HTTPException(400, "PKCE-Token fehlt")
    import setup_wizard as _sw
    import graph_client as _gc
    current_pool: list[dict] = list(settings_store.get("APP_POOL") or [])
    # Primary app counts as index 1, pool starts at 2
    index = len(current_pool) + 2
    try:
        entry = await _sw.create_pool_app(token, index)
    except Exception as exc:
        raise HTTPException(500, f"App-Erstellung fehlgeschlagen: {exc}")
    settings_store.aendern("APP_POOL", lambda pool: [*(pool or []), entry])
    current_pool = list(settings_store.get("APP_POOL") or [])
    _gc.reset_msal_app()
    log.info("App pool extended to %d entries by %s", len(current_pool) + 1, user)
    return {"ok": True, "label": entry["label"], "client_id": entry["client_id"], "pool_size": len(current_pool) + 1}


@router.post("/api/setup/app-pool/add-from-url")
async def api_app_pool_add_from_url(request: Request, user: str = Depends(_require_admin)):
    """Accept callback URL from PKCE flow, exchange code, create pool app."""
    data = await request.json()
    pasted = (data.get("url") or "").strip()
    if not pasted:
        raise HTTPException(400, "URL fehlt")
    try:
        parsed = urllib.parse.urlparse(pasted)
        params = urllib.parse.parse_qs(parsed.query)
        code  = params.get("code",  [""])[0]
        state = params.get("state", [""])[0]
        error = params.get("error", [""])[0]
    except Exception:
        raise HTTPException(400, "Ungültige URL")
    if error:
        err_desc = urllib.parse.parse_qs(urllib.parse.urlparse(pasted).query).get("error_description", [""])[0]
        raise HTTPException(400, f"Azure-Fehler: {error} — {err_desc}")
    if not code or not state:
        raise HTTPException(400, "URL enthält keinen Code oder State.")
    session = pkce_mod.pop_session(state)
    if not session:
        raise HTTPException(400, "PKCE-Session abgelaufen — bitte erneut auf 'Anmelden' klicken.")
    try:
        token_resp = await pkce_mod.exchange_code(code, session["verifier"], session["redirect_uri"])
        access_token = token_resp["access_token"]
    except Exception as exc:
        raise HTTPException(500, f"Token-Austausch fehlgeschlagen: {exc}")
    import setup_wizard as _sw
    import graph_client as _gc
    current_pool: list[dict] = list(settings_store.get("APP_POOL") or [])
    index = len(current_pool) + 2
    try:
        entry = await _sw.create_pool_app(access_token, index)
    except Exception as exc:
        raise HTTPException(500, f"App-Erstellung fehlgeschlagen: {exc}")
    settings_store.aendern("APP_POOL", lambda pool: [*(pool or []), entry])
    current_pool = list(settings_store.get("APP_POOL") or [])
    _gc.reset_msal_app()
    log.info("App pool extended to %d entries (via URL paste) by %s", len(current_pool) + 1, user)
    return {"ok": True, "label": entry["label"], "client_id": entry["client_id"], "pool_size": len(current_pool) + 1}


@router.get("/api/setup/app-pool/history")
async def api_pool_history(days: int = 7, user: str = Depends(_require_admin)):
    """Tägliche Graph-API-Aufrufhistorie pro App aus mail_audit.db."""
    import mail_audit as _audit_mod
    pool = graph_client.get_pool_status()
    return {
        "pool": [
            {
                "client_id": p["client_id"],
                "label": p["label"],
                "days": _audit_mod.get_graph_calls_range(p["client_id"], days),
            }
            for p in pool
        ]
    }


@router.get("/api/setup/app-pool/day")
async def api_pool_day(app_id: str, date: str, user: str = Depends(_require_admin)):
    """24h-Stundendaten für eine App an einem bestimmten Tag."""
    import mail_audit as _audit_mod
    hours = _audit_mod.get_graph_calls_hours(app_id, date)
    return {"app_id": app_id, "date": date, "hours": hours}

