"""Eingangs-Connector „<Gateway-Name> - Inbound“: Altlast in den Graph-Modi finden, entfernen, wieder anlegen.

WOFÜR
-----
Im Modus SMTP gibt das Gateway Post über Port 25 an Exchange zurück. Exchange erkennt es am TLS-Zertifikat und nimmt
die Post dank dieses Connectors als interne an. In den Graph-Modi braucht ihn niemand. Wer von SMTP umgestellt hat,
hat ihn aber noch: Jeder, der an den Schlüssel des TLS-Zertifikats kommt, könnte damit Post unter eurer Domäne
einliefern.

WANN DER KNOPF ERSCHEINT
------------------------
Nur, wenn alles zusammenkommt: Graph-Modus, kein Weg des Gateways braucht den Connector noch (`gebraucht_von`), er
trägt den Vermerk dieses Gateways, und in den letzten `TAGE` Tagen kam nachweislich keine Post darüber. Lässt sich das
nicht belegen, gibt es eine Warnung mit dem Grund und keinen Knopf.

⚠️ Exchange kann nicht nach Connector filtern. Geprüft wird die Post von der Ausgangsadresse DIESES Gateways. Ein
anderes System mit demselben TLS-Zertifikat und anderer Adresse sieht die Prüfung nicht; das sagt die Oberfläche.

`pruefen()` liest live und merkt den Befund; Aufgabe und Abnahme lesen nur ihn (Aufgaben bleiben lokal).
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from pathlib import Path

import settings_store
import waechter_regel
from setup_wizard import tenant_schreiben

log = logging.getLogger(__name__)

_SKRIPT = Path("/app/scripts/eingang_connector.ps1")
KEY = "_EINGANG_CONNECTOR"
TAGE = 7
HOECHSTENS = 30
GRAPH_MODI = ("graph", "graph_plus")

FREI = "frei"              # da, von uns, keine Post darüber: entfernbar
BENUTZT = "benutzt"
UNKLAR = "unklar"          # da, aber nicht belegbar, dass er unbenutzt ist
FREMD = "fremd"            # Name passt, Vermerk fehlt: nie anfassen
KEINER = "keiner"
UNBEKANNT = "unbekannt"    # Exchange nicht lesbar

_sperre = threading.Lock()
_laeuft = False


def name() -> str:
    return f"{_gateway()} - Inbound"


def _gateway() -> str:
    return settings_store.get("GATEWAY_NAME") or "EXO Signature Gateway"


def gebraucht_von() -> str:
    """Welcher Weg des Gateways liefert noch über den Connector ein? Leer = keiner."""
    import exo_mailboxes
    if settings_store.reinject_mode() not in GRAPH_MODI:
        return "die Betriebsart SMTP Port 25"
    if settings_store.get("GRAPH_SMTP_FALLBACK"):
        return "der eingeschaltete Rückfall auf SMTP, wenn Graph scheitert"
    if exo_mailboxes.hybrid_addresses() or any(isinstance(e, dict) and e.get("hybrid") is True
                                               for e in (settings_store.get("MAILBOX_CONFIG") or {}).values()):
        return "Postfächer im lokalen Exchange"
    return ""


def _ausgangsadresse() -> str:
    import abnahme
    return abnahme._oeffentliche_ip() or abnahme._oeffentliche_ip_extern() or ""


def gemerkt() -> dict:
    d = settings_store.get(KEY)
    return d if isinstance(d, dict) else {}


def _jetzt() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _bewerten(d: dict, ip: str) -> tuple[str, str]:
    if not d.get("found"):
        return KEINER, ""
    if not d.get("vermerk"):
        return FREMD, "Er trägt nicht den Vermerk dieses Gateways."
    if d.get("treffer"):
        return BENUTZT, ""
    if (weg := gebraucht_von()):
        return UNKLAR, f"Er wird noch gebraucht: {weg}."
    if not ip:
        return UNKLAR, "Die öffentliche Adresse des Gateways ließ sich nicht ermitteln."
    if d.get("gesamt", 0) > d.get("gelesen", 0):
        return UNKLAR, (f"Von der Adresse {ip} kamen {d['gesamt']} Mails, gelesen wurden die neuesten {d['gelesen']}. "
                        "Darunter war keine über den Connector.")
    if d.get("ohne_details"):
        return UNKLAR, f"Zu {d['ohne_details']} Mails von der Adresse {ip} liefert Exchange noch keine Einzelheiten."
    return FREI, ""


def pruefen() -> dict:
    """Live nachsehen (nur lesend) und merken: {zustand, grund, name, ip, treffer, letzter, geprueft, …}."""
    import config
    # Die Nachverfolgung nur befragen, wenn die Antwort etwas entscheidet.
    ip = _ausgangsadresse() if not gebraucht_von() else ""
    d = waechter_regel.ps_regelskript(_SKRIPT, regeln=name(), extra=(
        "-GatewayName", _gateway(), "-Ip", ip, "-Tage", str(TAGE), "-Hoechstens", str(HOECHSTENS)))
    if not d or not d.get("ok"):
        fehler = str((d or {}).get("error") or "Exchange nicht erreichbar oder Zugangsdaten fehlen.")
        log.info("Eingangs-Connector nicht lesbar: %s", fehler)
        return {"zustand": UNBEKANNT, "grund": fehler, "name": name()}
    zustand, grund = _bewerten(d, ip)
    befund = {"zustand": zustand, "grund": grund, "name": name(), "ip": ip, "treffer": int(d.get("treffer") or 0),
              "letzter": str(d.get("letzter") or ""), "geprueft": _jetzt(), "fassung": config.VERSION,
              "zertifikat": str(d.get("zertifikat") or ""), "aus": bool(d.get("aus"))}
    if zustand == KEINER and gemerkt().get("entfernt"):
        befund["entfernt"] = gemerkt()["entfernt"]
    settings_store.force_update({KEY: befund})
    _aufgaben_neu()
    return befund


def zertifikat_fehlt() -> tuple[str, list[str]] | None:
    """(Name, den der Connector erwartet; Namen im Zertifikat des Gateways), wenn keiner davon passt. Der Name kommt aus dem
    gemerkten Befund, das Zertifikat wird jedes Mal gelesen: So fällt auch ein gerade getauschtes auf."""
    import config
    import smtp_cert
    from notbetrieb_bereitschaft import _name_passt
    soll = gemerkt().get("zertifikat") or ""
    namen = sorted(smtp_cert.zert_namen(config.SMTP_TLS_CERT))
    if not soll or not namen or _name_passt(namen, soll):
        return None
    return soll, namen


def _aufgaben_neu() -> None:
    import aufgaben
    aufgaben.vergessen()


@tenant_schreiben
def entfernen(von: str) -> dict:
    """Frisch prüfen, entfernen, nachlesen. {"ok", "error", "befund"}."""
    with _sperre:
        if (weg := gebraucht_von()):
            return {"ok": False, "error": f"Der Connector wird noch gebraucht: {weg}."}
        befund = pruefen()
        if befund["zustand"] == KEINER:
            return {"ok": True, "befund": befund}
        if befund["zustand"] != FREI:
            return {"ok": False, "befund": befund, "error": "Nicht entfernt. " + (
                "In den letzten Tagen kam noch Post über den Connector." if befund["zustand"] == BENUTZT
                else befund["grund"])}
        d = waechter_regel.ps_regelskript(_SKRIPT, regeln=name(), extra=("-GatewayName", _gateway(), "-Aktion", "entfernen"))
        if not d or not d.get("ok"):
            fehler = str((d or {}).get("error") or "Exchange nicht erreichbar.")
            log.warning("Eingangs-Connector „%s“ nicht entfernt (von %s): %s", name(), von, fehler)
            return {"ok": False, "error": fehler}
        # Vor dem Nachlesen merken: Bricht es ab, legt der Wechsel zu SMTP ihn trotzdem wieder an.
        settings_store.force_update({KEY: {**gemerkt(), "zustand": KEINER, "entfernt": _jetzt()}})
        log.warning("Eingangs-Connector „%s“ entfernt (von %s)", name(), von)
        befund = pruefen()
        if befund["zustand"] not in (KEINER, UNBEKANNT):
            return {"ok": False, "befund": befund, "error": "Exchange nennt den Connector noch. Prüfe in ein paar Minuten erneut."}
        return {"ok": True, "befund": befund}


def nach_moduswechsel(vorher: str) -> None:
    """Nach dem Speichern einer anderen Betriebsart (im Hintergrund). Zurück zu SMTP: Hat das Gateway den Connector
    selbst entfernt, legt es ihn über den gewohnten Einrichtungsschritt wieder an. Fehlt er aus anderem Grund, meldet
    ihn die Aufgabe — anlegen darf dann nur der Betreiber (etwa nach geändertem Gateway-Namen)."""
    import config
    global _laeuft
    modus = settings_store.reinject_mode()
    if modus == vorher or modus not in ("smtp", *GRAPH_MODI) or not settings_store.get("EXO_CONNECTOR_CREATED"):
        return
    try:
        _laeuft = True
        with _sperre:
            befund = pruefen()
            if modus == "smtp" and befund["zustand"] == KEINER and befund.get("entfernt"):
                import setup_wizard
                e = setup_wizard.run_exo_connector_setup(
                    app_id=config.CLIENT_ID or settings_store.get("CLIENT_ID") or "",
                    tenant_domain=settings_store.get("TENANT_DOMAIN") or "",
                    smtp_proxy_hostname=settings_store.get("PUBLIC_HOSTNAME") or "")
                log.log(logging.INFO if e.get("ok") else logging.ERROR, "Eingangs-Connector nach dem Wechsel zu SMTP %s",
                        "wieder angelegt" if e.get("ok") else f"nicht angelegt: {e.get('output')}")
                pruefen()
    except Exception as exc:                                # noqa: BLE001
        log.warning("Eingangs-Connector nach dem Wechsel der Betriebsart nicht geprüft: %s", exc)
    finally:
        _laeuft = False
        _aufgaben_neu()


def nachsehen(taeglich: bool = False) -> None:
    """Start (einmal je Fassung) und Tageslauf (solange ein Connector da ist, dessen Lage sich noch ändern kann).
    Im Modus SMTP täglich: Ein neues Zertifikat oder eine Änderung im Admin Center fällt sonst erst auf, wenn Exchange die
    Post des Gateways nicht mehr zuordnet. Wirft nie."""
    import config
    global _laeuft
    g = gemerkt()
    modus = settings_store.reinject_mode()
    if modus not in ("smtp", *GRAPH_MODI) or not settings_store.get("EXO_CONNECTOR_CREATED"):
        return
    faellig = (modus == "smtp" or g.get("zustand") in (BENUTZT, UNKLAR)) if taeglich else g.get("fassung") != config.VERSION
    if not (faellig or not g):
        return
    try:
        _laeuft = True
        pruefen()
    except Exception as exc:                                # noqa: BLE001
        log.warning("Eingangs-Connector nicht geprüft: %s", exc)
    finally:
        _laeuft = False


def laeuft() -> bool:
    return _laeuft
