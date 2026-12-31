"""Zugriff der Gateway-App auf die Postfächer des Gateways einschränken (ApplicationAccessPolicy, RBAC for Applications).

Ab Werk aus: Die Graph-Rechte der App gelten dann für JEDES Postfach im Tenant. Eingeschaltet darf sie nur noch auf die
Postfächer aus `setup_wizard._app_scope_adressen` zugreifen. EIN Weg für an, aus und nachziehen; das Skript meldet
danach den Zustand im Tenant ([STAND]-Zeile), und nur der zählt — nicht, dass das Skript durchlief.

Fehlt ein Postfach in der Gruppe, sperrt Exchange es (403). Deshalb zieht der Takt (`faellig`) nach, sobald sich die
Liste ändert, etwa durch den Notbetrieb.
"""
from __future__ import annotations

import json
import logging
import time

import settings_store
import texte

log = logging.getLogger("app_bereich")

SCHALTER = "APP_ACCESS_POLICY_ENABLED"
STAND = "_APP_BEREICH_STAND"          # {ok, zeit, policy, fremd, rbac, mitglieder, soll, text}
ROLLEN = ("Application Mail.ReadWrite", "Application Mail.Send")
TAKT_S, WIEDERHOLEN_S = 6 * 3600, 3600


def an() -> bool:
    return settings_store.get(SCHALTER) is True


def gruppe() -> str:
    """Name der Gruppe in Exchange. EINE Stelle: das Skript bekommt ihn, Texte nennen ihn."""
    return f"{settings_store.get('GATEWAY_NAME') or 'EXO Signature Gateway'} - App Scope"


def _gruppe_bleibt() -> str:
    """Nach dem Aufheben: Das Skript lässt die Gruppe für ein erneutes Einschalten stehen (setup_app_access_policy.ps1)."""
    return f"Die Gruppe „{gruppe()}“ bleibt in Exchange bestehen und hat ohne die Regel keine Wirkung."


def stand() -> dict:
    d = settings_store.get(STAND)
    return d if isinstance(d, dict) else {}


def _soll() -> list[str]:
    """Wirft setup_wizard.UmfangUnvollstaendig, wenn ein Teil der Liste fehlt — dann wird nichts abgeglichen."""
    import setup_wizard
    return setup_wizard._app_scope_adressen()


def _soll_oder_grund() -> tuple[list[str] | None, str]:
    import setup_wizard
    try:
        return _soll(), ""
    except setup_wizard.UmfangUnvollstaendig as exc:
        return None, str(exc)


def _anzahl(postfaecher) -> str:
    return texte.zahl(len(postfaecher), "Postfach", "Postfächer")


def lesen(ausgabe: str) -> dict | None:
    """Die letzte [STAND]-Zeile des Skripts; None = nicht lesbar."""
    for zeile in reversed((ausgabe or "").splitlines()):
        if zeile.strip().startswith("[STAND]"):
            try:
                d = json.loads(zeile.strip()[7:])
            except ValueError:
                return None
            def liste(k):
                w = d.get(k) or []
                return sorted({str(x).strip() for x in ([w] if isinstance(w, str) else w)})
            return {"policy": d.get("policy") is True, "fremd": int(d.get("fremd") or 0), "rbac": liste("rbac"),
                    "rbac_grund": str(d.get("rbac_grund") or "")[:300],
                    "mitglieder": sorted({a.lower() for a in liste("mitglieder")})}
    return None


def merken(ok: bool, ausgabe: str, soll: list[str]) -> dict:
    """Ergebnis eines Laufs festhalten. Ohne lesbaren Zustand bleibt der alte, markiert als gescheitert."""
    gelesen = lesen(ausgabe)
    text = "" if ok else ((ausgabe or "").strip().splitlines() or ["ohne Ausgabe"])[-1][:300]
    neu = {**stand(), **(gelesen or {}), "ok": bool(ok and gelesen), "zeit": int(time.time()), "soll": list(soll), "text": text}
    settings_store.force_update({STAND: neu})
    return neu


def faellig(jetzt: float | None = None) -> bool:
    if not an():
        return False
    s, jetzt = stand(), jetzt if jetzt is not None else time.time()
    alter = jetzt - float(s.get("zeit") or 0)
    if not s.get("ok"):
        return alter > WIEDERHOLEN_S
    soll, _grund = _soll_oder_grund()
    # Unvollständig: fällig, damit der Lauf den Grund festhält (ohne Exchange anzufassen, run_app_access_policy_sync).
    return alter > TAKT_S or soll is None or s.get("soll") != soll


def fehlend() -> list[str]:
    soll, _grund = _soll_oder_grund()
    return sorted(set(soll if soll is not None else (stand().get("soll") or [])) - set(stand().get("mitglieder") or []))


def schalten(ein: bool) -> dict:
    """{ok, text}. Der Schalter folgt dem Zustand im Tenant, nicht dem Wunsch."""
    import setup_wizard
    if ein:
        soll, grund = _soll_oder_grund()
        if soll is None:
            return {"ok": False, "text": "Nicht eingeschränkt: " + grund}
        if not soll:
            return {"ok": False, "text": "Noch kein Postfach aktiviert. Eine leere Liste sperrte jeden Zugriff."}
        settings_store.update({SCHALTER: True})
        r = setup_wizard.app_scope_nachziehen()
        s = stand()
        if r.get("ok") and s.get("ok") and s.get("policy"):
            return {"ok": True, "text": f"Eingeschränkt auf {_anzahl(s['mitglieder'])}. Exchange wendet das "
                                        "nach 30 Minuten bis gut 3 Stunden an."}
        if not (s.get("ok") and s.get("policy")):
            settings_store.update({SCHALTER: False})
        return {"ok": False, "text": "Nicht eingeschränkt: " + (s.get("text") or str(r.get("output") or "")[-300:]
                                                                or "Exchange hat die Regel nicht angelegt.")}
    r = setup_wizard.run_app_access_policy_entfernen()
    s = stand()
    if r.get("ok") and s.get("ok") and not s.get("policy"):
        settings_store.update({SCHALTER: False})
        rest = (f" Vom Gateway nicht angetastet: {texte.zahl(s['fremd'], 'fremde Regel', 'fremde Regeln')} für diese App."
                if s.get("fremd") else "")
        return {"ok": True, "text": "Aufgehoben. Die App darf wieder auf alle Postfächer zugreifen. " + _gruppe_bleibt() + rest}
    return {"ok": False, "text": "Nicht aufgehoben: " + (s.get("text") or str(r.get("output") or "")[-300:])}


def bewerten() -> tuple[str, str, str]:
    """(zustand, befund, zu_tun) für Abnahme, Aufgabe und Karte. Liest nur den gemerkten Stand."""
    if not an():
        return "aus", "Aus: Die App darf auf jedes Postfach im Tenant zugreifen.", ""
    s = stand()
    if not s:
        return "unbekannt", "Eingeschaltet, noch nicht geprüft.", ""
    weg = "Einrichtung → Zugriff der App → „Jetzt abgleichen“."
    _soll_liste, grund = _soll_oder_grund()
    if grund:
        return "offen", grund, weg
    if not s.get("ok"):
        return "offen", "Der letzte Abgleich ist gescheitert: " + (s.get("text") or "ohne Angabe"), weg
    if not s.get("policy"):
        return "offen", "Die Regel fehlt im Tenant, die App ist nicht eingeschränkt.", weg
    fehlt = fehlend()
    if fehlt:
        return ("offen", f"Nicht in der Liste, dort scheitert der Zugriff ({_anzahl(fehlt)}): "
                + ", ".join(fehlt[:5]) + (" …" if len(fehlt) > 5 else ""), weg)
    ohne = [r for r in ROLLEN if r not in (s.get("rbac") or [])]
    if ohne:
        grund = f" Exchange meldet: {s['rbac_grund']}" if s.get("rbac_grund") else ""
        return ("offen", "Hat eines deiner Postfächer eine Copilot- oder Defender-Lizenz, erreicht die App es nicht. Es fehlt: "
                + ", ".join(ohne) + "." + grund, weg)
    return "ok", f"Eingeschränkt auf {_anzahl(s.get('mitglieder') or [])}.", ""


def karte() -> dict:
    """Für die Einrichtungsseite; ohne Abfrage bei Microsoft."""
    zustand, befund, zu_tun = bewerten()
    soll, _grund = _soll_oder_grund()
    # War sie schon einmal eingeschaltet (es gibt einen Stand), steht die Gruppe noch in Exchange.
    return {"an": an(), "zustand": zustand, "befund": befund, "zu_tun": zu_tun,
            "anzahl": len(soll if soll is not None else (stand().get("soll") or [])),
            "gruppe_bleibt": _gruppe_bleibt() if not an() and stand().get("zeit") else ""}
