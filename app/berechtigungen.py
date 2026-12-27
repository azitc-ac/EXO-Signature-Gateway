"""Anwendungsberechtigungen der Gateway-App: Soll gegen Ist — EINE Quelle.

Soll: `setup_wizard._GRAPH_PERMISSION_SPECS` / `_EXO_PERMISSION_SPECS` (daraus wird
auch der API-Antrag gebaut). Ist: die `roles`-Ansprüche im ANWENDUNGSTOKEN — also
das, was Entra dem Gateway tatsächlich erteilt hat, nicht was im Portal beantragt
ist. Das ist der Unterschied, auf den es ankommt: Eine beantragte, aber nicht per
Admin-Consent erteilte Rolle steht in der Portal-Liste und fehlt im Token.

Beheben: `setup_wizard.berechtigungen_nachziehen()` über eine Admin-Anmeldung
(flow „berechtigungen" in anmeldung.py) — NUR Rollen, kein neues Secret, kein
neues Zertifikat (anders als der volle Setup-Lauf).
"""
from __future__ import annotations

import base64
import json
import logging
import time

log = logging.getLogger(__name__)


def token_rollen(token: str) -> set[str] | None:
    """Die `roles`-Ansprüche (Anwendungsberechtigungen) aus einem JWT.

    Ohne Signaturprüfung — es geht nur darum, WELCHE Rollen erteilt sind, nicht
    um Vertrauen in das Token (das kommt direkt von MSAL). `None`, wenn das Token
    nicht als JWT lesbar ist."""
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload))
    except Exception:                                          # noqa: BLE001
        return None
    roles = data.get("roles")
    if not isinstance(roles, list):
        return set()
    return {str(r) for r in roles}


GRAPH, EXCHANGE = "https://graph.microsoft.com/.default", "https://outlook.office365.com/.default"


def _rollen_im_cache(scope: str = GRAPH) -> set[str] | None:
    """Rollen des Tokens, das der Betrieb gerade benutzt — ohne Netzaufruf
    (graph_client.cache_token — Cache des App-Pools)."""
    import graph_client
    try:
        tok = graph_client.cache_token([scope])
    except Exception:                                          # noqa: BLE001
        return None
    return token_rollen(tok) if tok else None


def _frische_rollen(scope: str) -> set[str] | None:
    """Rollen in einem FRISCHEN Anwendungstoken; `None` ohne Token/Zugangsdaten.

    Frisch, nicht aus dem Cache: Eine eben erteilte Rolle stünde sonst bis zum
    Ablauf des Tokens nicht darin. Weicht das Ergebnis vom Token im Betrieb ab,
    wird dessen Cache verworfen — sonst sähe die Prüfung die Rolle, der Betrieb
    bekäme aber weiter eine Ablehnung (Graph 403, Port 587 „535 5.7.3“)."""
    import graph_client
    token = graph_client.frisches_app_token(scope)
    if not token:
        return None
    frisch, alt = token_rollen(token), _rollen_im_cache(scope)
    if frisch is not None and alt is not None and alt != frisch:
        graph_client.reset_msal_app()
        log.info("Anwendungsrechte geändert: neues Token für den Betrieb (%s)", scope.split("/")[2])
    return frisch


NACHFRAGE_ABSTAND_S = 60
_zuletzt_nachgefragt: dict[str, float] = {}


def rolle_nachgeholt(rolle: str, scope: str = EXCHANGE) -> bool:
    """Nach einer abgelehnten Anmeldung: Fehlt dem Betrieb die Rolle nur, weil sein Token älter ist als ihre Erteilung?

    Entra trägt eine erteilte Rolle erst nach einigen Minuten in neue Tokens ein. Ein Token aus dieser Zwischenzeit bliebe
    sonst bis zu 90 Minuten im Einsatz. True = jetzt liegt ein Token mit der Rolle vor, ein zweiter Versuch lohnt sich.
    Je Rolle höchstens eine Nachfrage in `NACHFRAGE_ABSTAND_S`; trägt das Token die Rolle schon, liegt es nicht daran."""
    if rolle in (_rollen_im_cache(scope) or set()):
        return False
    jetzt = time.monotonic()
    if jetzt - _zuletzt_nachgefragt.get(rolle, -NACHFRAGE_ABSTAND_S) < NACHFRAGE_ABSTAND_S:
        return False
    _zuletzt_nachgefragt[rolle] = jetzt
    return rolle in (_frische_rollen(scope) or set())


def graph_rollen() -> set[str] | None:
    return _frische_rollen(GRAPH)


def exo_rollen() -> set[str] | None:
    """Exchange-Rollen (Exchange.ManageAsApp, IMAP.AccessAsApp, SMTP.SendAsApp) stehen NICHT im Graph-Token."""
    return _frische_rollen(EXCHANGE)


def status(nur: list[str] | None = None) -> list[dict]:
    """[{name, api, zweck, erteilt, benoetigt}] je Rolle. `erteilt` ist True/False,
    oder None, wenn sich das Token nicht beschaffen ließ (dann ist NICHTS bekannt —
    nicht „fehlt"). `benoetigt` False: Die Rolle entfällt durch einen Schalter
    (setup_wizard.benoetigt) — fehlt sie, ist das keine Lücke; ist sie erteilt,
    lässt sie sich in Entra entziehen. `nur` beschränkt auf die genannten Rollen
    (Reihenfolge der Soll-Liste)."""
    import setup_wizard
    graph, exo = graph_rollen(), exo_rollen()
    ergebnis = []
    for api, specs, ist in (("Graph", setup_wizard._GRAPH_PERMISSION_SPECS, graph),
                            ("Exchange", setup_wizard._EXO_PERMISSION_SPECS, exo)):
        for s in specs:
            if nur and s["name"] not in nur:
                continue
            ergebnis.append({
                "name": s["name"], "api": api, "zweck": s.get("zweck", ""),
                "erteilt": None if ist is None else (s["name"] in ist),
                "benoetigt": setup_wizard.benoetigt(s),
            })
    import dmarc_lese_app
    if not nur or dmarc_lese_app.NAME in nur:
        zeile = dmarc_lese_app.status_zeile()
        if zeile:
            ergebnis.append(zeile)
    if not nur:
        _merken(ergebnis)
    return ergebnis


# ── Gemerkter Stand für die Aufgabe ──────────────────────────────────────────
# Aufgaben laufen bei jedem Seitenaufbau und dürfen Microsoft nicht fragen. Gemerkt wird, was ERTEILT ist, nicht was
# fehlt: Was gebraucht wird, hängt am Modus und an den Funktionen und wird beim Lesen neu entschieden. So stimmt die
# Aufgabe sofort nach einem Moduswechsel.
STAND = "_RECHTE_STAND"


def _merken(liste: list[dict]) -> None:
    import datetime as dt

    import settings_store
    bekannt = {z["name"]: bool(z["erteilt"]) for z in liste if z["erteilt"] is not None}
    if not bekannt:
        return                                       # kein Token: der letzte Stand bleibt
    alt = settings_store.get(STAND) or {}
    neu = {**(alt.get("erteilt") or {}), **bekannt}
    heute = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if neu != alt.get("erteilt") or str(alt.get("geprueft") or "")[:10] != heute[:10]:
        settings_store.force_update({STAND: {"erteilt": neu, "geprueft": heute}})


def fehlende() -> tuple[list[dict], str]:
    """([{name, zweck}] der heute benötigten, zuletzt nicht erteilten Rollen, Zeitpunkt der letzten Prüfung)."""
    import settings_store
    import setup_wizard
    stand = settings_store.get(STAND) or {}
    erteilt = stand.get("erteilt") or {}
    return ([{"name": s["name"], "zweck": s.get("zweck", "")}
             for s in setup_wizard._GRAPH_PERMISSION_SPECS + setup_wizard._EXO_PERMISSION_SPECS
             if erteilt.get(s["name"]) is False and setup_wizard.benoetigt(s)], str(stand.get("geprueft") or ""))
