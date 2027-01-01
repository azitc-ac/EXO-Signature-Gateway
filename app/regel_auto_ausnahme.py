"""Auto-Antwort-Ausnahme an den Gateway-Routing-Regeln: prüfen und ergänzen.

WOFÜR
-----
Die Routing-Regel (`FromMemberOf` → Gateway) zieht den gesamten Ausgang eines
Postfachs ins Gateway — auch die Abwesenheitsnotiz, die Exchange selbst
erzeugt. Die hat nach RFC 3834 einen leeren Umschlag-Absender (`MAIL FROM:<>`).
Auf dem Rückweg über den Smarthost ordnet Exchange eine solche Mail dem Tenant
nur über die Domäne des Gateway-Zertifikats zu; liegt die nicht unter einer
Domäne des Tenants, lehnt Exchange das Relay an externe Empfänger ab
(`550 5.7.64 TenantAttribution`, sonst `451 4.4.4`). Die Notiz bleibt in der
Warteschlange, und auch „Freigeben“ scheitert.

Seit v1.9.88 nehmen die Regeln Auto-Antworten aus
(`ExceptIfHeaderContainsMessageHeader 'Auto-Submitted'` + Wort `auto`, deckt
auto-replied/auto-generated/auto-notified ab, lässt `no` frei); Exchange
versendet sie dann selbst. Das Anlegen setzt die Ausnahme nur an NEUE Regeln —
Regeln älterer Installationen fehlt sie, deshalb prüft und ergänzt dieses Modul.

DIE EINE SOLL-FUNKTION
----------------------
`ist_soll()` für Abnahme, Aufgabe und Nachhol-Knopf. `pruefen()` liest live
(Exchange) und merkt den Befund in `_REGEL_AUTO_AUSNAHME`; die Aufgabe liest
nur diesen Befund (Aufgaben müssen lokal bleiben). Damit eine Installation den
Befund auch ohne Abnahme bekommt, prüft `nach_update()` einmal je Fassung.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from pathlib import Path

import settings_store
import waechter_regel

log = logging.getLogger(__name__)

_LESEN = Path("/app/scripts/get_rule_auto_ausnahme.ps1")
_ERGAENZEN = Path("/app/scripts/set_rule_auto_ausnahme.ps1")
KEY = "_REGEL_AUTO_AUSNAHME"
_laeuft = False            # Prüfung nach Update läuft (Aufgabe zeigt Fortschritt)

HEADER = "Auto-Submitted"
WORT = "auto"
KALENDER = "Calendaring"

OK = "ok"
FEHLT = "fehlt"
KEINE = "keine"            # keine der Gateway-Routing-Regeln gefunden
UNBEKANNT = "unbekannt"

# Regelname → Gateway-Name („Route via <Name>“, auch mit „(Signatur)“/„(S/MIME)“).
REGELNAME = re.compile(r"^Route via (.+?)(?: \((?:Signatur|S/MIME)\))?$")


def regelnamen() -> list[str]:
    """Die Regeln, die AUSGEHENDE Post der Postfächer zum Gateway leiten —
    Namen aus denselben Quellen wie die Einrichtung. Die eingehenden
    S/MIME-Regeln gehören nicht dazu: Sie greifen auf Post von außen, nicht auf
    die Abwesenheitsnotiz eines eigenen Postfachs."""
    import regel_split
    namen = [waechter_regel.regelname(), waechter_regel.basis_regelname(),
             regel_split.smime_regelname()]
    return list(dict.fromkeys(n for n in namen if n))


def _liste(wert) -> list[str]:
    if isinstance(wert, str):
        wert = [wert]
    return [str(w or "").strip().lower() for w in (wert or [])]


def ist_soll(regel: dict) -> bool:
    """Header `Auto-Submitted` mit dem Wort `auto` UND Kalenderelemente
    ausgenommen. Die Kalender-Ausnahme setzt das Anlegen seit v1.4.331; ältere
    Regeln können sie nicht haben."""
    return (str(regel.get("header") or "").strip().lower() == HEADER.lower()
            and WORT in _liste(regel.get("words"))
            and KALENDER.lower() in _liste(regel.get("message_types")))


def _jetzt() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _merken(befund: dict) -> None:
    import config
    try:
        settings_store.force_update({KEY: {
            "zustand": befund["zustand"],
            "fehlt": [r["name"] for r in befund["regeln"] if not r.get("ok")],
            "gesucht": waechter_regel.regelname(), "andere": befund.get("andere") or [],
            "fassung": config.VERSION, "geprueft": _jetzt()}})
        import aufgaben
        aufgaben.vergessen()
    except Exception as exc:                                # noqa: BLE001
        log.warning("Befund Auto-Antwort-Ausnahme nicht gemerkt: %s", exc)


def pruefen() -> dict:
    """Live in Exchange nachsehen (nur lesend) und den Befund merken.

    {"zustand": ok|fehlt|keine|unbekannt, "regeln": [{name, header, words, ok}]}
    """
    data = waechter_regel.ps_regelskript(_LESEN, regeln=",".join(regelnamen()),
                                         extra=("-Hostname", (settings_store.get("PUBLIC_HOSTNAME") or "").strip()))
    if not data or not data.get("ok"):
        log.info("Auto-Antwort-Ausnahme nicht lesbar: %s", (data or {}).get("error") or "unbekannt")
        return {"zustand": UNBEKANNT, "regeln": []}
    regeln = [r for r in (data.get("regeln") or []) if r.get("found")]
    for r in regeln:
        r["ok"] = ist_soll(r)
    if not regeln:
        andere = data.get("andere") or []
        befund = {"zustand": KEINE, "regeln": [], "andere": [andere] if isinstance(andere, str) else [str(a) for a in andere]}
    else:
        befund = {"zustand": OK if all(r["ok"] for r in regeln) else FEHLT, "regeln": regeln}
    _merken(befund)
    if befund["zustand"] == FEHLT:
        log.warning("Gateway-Regel(n) ohne Ausnahme für Auto-Antworten/Kalender: %s — "
                    "Abwesenheitsnotizen und Einladungen laufen übers Gateway. "
                    "Einrichtung → EXO Outbound Connector + Transport Rule → „Ausnahme ergänzen“.",
                    ", ".join(r["name"] for r in regeln if not r["ok"]))
    return befund


def name_in_exchange() -> str:
    """Der Gateway-Name, unter dem die Signatur-Regel laut letztem Befund in Exchange steht; '' wenn unbekannt.
    Gefunden: der gesuchte Name. Nicht gefunden, aber eine andere Regel leitet zum Gateway: deren Name."""
    g = gemerkt() or {}
    if g.get("zustand") in (OK, FEHLT):
        kandidaten = [g.get("gesucht")]
    elif g.get("zustand") == KEINE:
        kandidaten = list(g.get("andere") or [])
    else:
        return ""
    return next((m.group(1) for k in kandidaten if (m := REGELNAME.match(str(k or "")))), "")


def gemerkt() -> dict | None:
    """Letzter Live-Befund (lokal), oder None, wenn noch nie geprüft."""
    d = settings_store.get(KEY)
    return d if isinstance(d, dict) and d.get("zustand") else None


def ergaenzen(von: str) -> dict:
    """Die Ausnahme an allen vorhandenen Routing-Regeln ergänzen und nachlesen.
    {"ok", "regeln": [{name, vorher, nachher}], "error"}."""
    data = waechter_regel.ps_regelskript(_ERGAENZEN, regeln=",".join(regelnamen()))
    if data is None:
        return {"ok": False, "regeln": [], "error": "Exchange nicht erreichbar oder Zugangsdaten fehlen."}
    regeln = [r for r in (data.get("regeln") or []) if r.get("found")]
    if data.get("ok"):
        log.warning("Auto-Antwort-Ausnahme an %d Regel(n) ergänzt (von %s): %s",
                    len(regeln), von, ", ".join(r.get("name", "") for r in regeln))
    else:
        log.warning("Auto-Antwort-Ausnahme nicht ergänzt (von %s): %s", von,
                    data.get("error") or regeln)
    # Nachweis ist der neu gelesene Zustand, nicht der Rückgabewert des Skripts.
    befund = pruefen()
    return {"ok": bool(data.get("ok")) and befund["zustand"] in (OK, KEINE),
            "regeln": regeln, "error": str(data.get("error") or ""), "zustand": befund["zustand"]}


def nach_update() -> None:
    """Einmal je Gateway-Fassung live prüfen (Start, im Hintergrund), damit die
    Aufgabe auch ohne Abnahmelauf erscheint. Nur mit eingerichtetem Exchange-
    Zugang (ohne ihn liefert ps_regelskript sofort None); wirft nie."""
    import config
    global _laeuft
    try:
        g = gemerkt()
        if g and g.get("fassung") == config.VERSION and g.get("zustand") != UNBEKANNT:
            return
        _laeuft = True
        pruefen()
    except Exception as exc:                                # noqa: BLE001
        log.warning("Auto-Antwort-Ausnahme: Prüfung nach Update fehlgeschlagen: %s", exc)
    finally:
        _laeuft = False


def nach_namensaenderung() -> None:
    """Gateway-Name gespeichert: sofort nachsehen, ob es die Regel unter ihm gibt. Wirft nie."""
    global _laeuft
    try:
        _laeuft = True
        pruefen()
    except Exception as exc:                                # noqa: BLE001
        log.warning("Regel nach geändertem Gateway-Namen nicht geprüft: %s", exc)
    finally:
        _laeuft = False


def laeuft() -> bool:
    return _laeuft
