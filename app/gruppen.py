"""Interne Gruppen — EINE Quelle für alle Leser.

`INTERNAL_GROUPS = {name: [config_key, …]}` hält die vom Betreiber gepflegten
Gruppen. Dazu kommt die vordefinierte Gruppe „Alle Postfächer", deren Mitglieder
NICHT gespeichert, sondern bei jedem Zugriff aus `MAILBOX_CONFIG` berechnet werden
— ein neu aktiviertes Postfach ist damit sofort Mitglied, ohne dass jemand die
Gruppe pflegt.

⚠️ Wer Gruppen liest, ruft `interne_gruppen()` — nie `settings_store.get(
"INTERNAL_GROUPS")` direkt (sonst fehlt „Alle Postfächer"; geprüft von
tests/test_gruppen.py).

Dynamische Gruppen (seit v1.12.98): Steht der Name zusätzlich in
`DYNAMIC_GROUPS`, berechnet `dynamische_gruppen.mitglieder()` die Mitglieder aus
Regel, Entra-Schnappschuss und „immer“/„nie“; der gespeicherte Eintrag in
`INTERNAL_GROUPS` hält dann nur die Reihenfolge. Leser merken davon nichts —
sie bekommen hier wie bisher {name: [config_key, …]}.
"""
from __future__ import annotations

import settings_store

ALLE = "Alle Postfächer"


def ist_berechnet(name: str) -> bool:
    """Wird die Gruppe berechnet (nicht gespeichert, nicht bearbeitbar)?"""
    return name == ALLE


def interne_gruppen() -> dict[str, list[str]]:
    """{gruppenname: [config_key, …]} inklusive „Alle Postfächer".

    „Alle Postfächer" steht ZULETZT: Bei first-match-wins über die Gruppen-
    Reihenfolge (Gruppen-Variablen) gewinnt so jede gezielte Gruppe vor der
    allgemeinen. Eine gespeicherte Gruppe gleichen Namens wird ignoriert — die
    berechnete Mitgliedschaft hat Vorrang.
    """
    gespeichert = settings_store.get("INTERNAL_GROUPS") or {}
    mc = settings_store.get("MAILBOX_CONFIG") or {}
    dyn = settings_store.get("DYNAMIC_GROUPS") or {}
    berechnet: dict = {}
    if dyn and isinstance(dyn, dict) and isinstance(mc, dict):
        import dynamische_gruppen
        berechnet = dynamische_gruppen.mitglieder(
            {n: m for n, m in gespeichert.items() if not ist_berechnet(n)}, dyn, mc)
    return _zusammensetzen(gespeichert, berechnet, mc)


def interne_gruppen_aus(daten: dict) -> dict[str, list[str]]:
    """`interne_gruppen()` aus einem Einstellungs-Wörterbuch — für Leser, die
    den Speicher nicht befragen dürfen (Migration in `settings_store`, vor
    `init()`).

    Dynamische Gruppen über `dynamische_gruppen.mitglieder_lesend`: dieselbe
    Berechnung wie `mitglieder()` (Schnappschuss, sonst letzter Stand), aber
    ohne deren Seiteneffekte — kein `settings_store.revision()` (vor `init()`
    nicht aufrufbar), kein Stand-Schreiben, kein Audit."""
    gespeichert = daten.get("INTERNAL_GROUPS")
    gespeichert = gespeichert if isinstance(gespeichert, dict) else {}
    mc = daten.get("MAILBOX_CONFIG")
    dyn = daten.get("DYNAMIC_GROUPS")
    berechnet: dict = {}
    if dyn and isinstance(dyn, dict) and isinstance(mc, dict):
        import dynamische_gruppen
        berechnet = dynamische_gruppen.mitglieder_lesend(
            {n: m for n, m in gespeichert.items() if not ist_berechnet(n)}, dyn, mc)
    return _zusammensetzen(gespeichert, berechnet, mc)


def _zusammensetzen(gespeichert, berechnet: dict, mc) -> dict[str, list[str]]:
    gespeichert = gespeichert if isinstance(gespeichert, dict) else {}
    ergebnis = {name: list(berechnet[name] if name in berechnet else (mitglieder or []))
                for name, mitglieder in gespeichert.items()
                if not ist_berechnet(name)}
    ergebnis[ALLE] = list(mc.keys()) if isinstance(mc, dict) else []
    return ergebnis


def dynamische_namen() -> list[str]:
    """Namen der dynamischen Gruppen, in Gruppenreihenfolge. Eine Definition
    ohne Gruppe (verwaist) zählt nicht."""
    dyn = settings_store.get("DYNAMIC_GROUPS") or {}
    if not isinstance(dyn, dict) or not dyn:
        return []
    gespeichert = settings_store.get("INTERNAL_GROUPS") or {}
    return [n for n in gespeichert if n in dyn and not ist_berechnet(n)]


def umbenannt_nachziehen(karte: dict) -> dict:
    """Alles, was eine Gruppe beim Namen nennt, auf die neuen Namen umstellen. `karte`: {alter Name: neuer Name}, alle
    zugleich (auch getauschte Namen). Zurück: nur die Einstellungen, die sich dadurch ändern."""
    import copy
    aus: dict = {}

    def pruefen(schluessel: str, fn) -> None:
        alt = settings_store.get(schluessel)
        if not alt:
            return
        neu = fn(copy.deepcopy(alt))
        if neu != alt:
            aus[schluessel] = neu

    def feld(liste, name: str, vorsatz: str = ""):
        for e in liste if isinstance(liste, list) else ():
            wert = e.get(name) if isinstance(e, dict) else None
            if isinstance(wert, str) and wert.startswith(vorsatz) and wert[len(vorsatz):] in karte:
                e[name] = vorsatz + karte[wert[len(vorsatz):]]
        return liste
    pruefen("CUSTOM_POLICIES", lambda w: feld(w, "group_name"))
    pruefen("BANNER_CAMPAIGNS", lambda w: feld(w, "group"))
    pruefen("NOTBETRIEB_REGELN", lambda w: feld(w, "ziel", "gruppe:"))
    pruefen("SELF_TEMPLATE_GROUPS", lambda w: [karte.get(n, n) if isinstance(n, str) else n for n in w] if isinstance(w, list) else w)
    return aus


def verwaiste_bezuege() -> list[str]:
    """Was eine Gruppe nennt, die es nicht gibt, in Worten für den Administrator. Beendete Kampagnen zählen nicht."""
    da = set(settings_store.get("INTERNAL_GROUPS") or {}) | {ALLE}
    aus = [f"Gruppen-Regel für „{p.get('group_name')}“" for p in settings_store.get("CUSTOM_POLICIES") or []
           if isinstance(p, dict) and p.get("group_name") and p["group_name"] not in da]
    import banner_campaigns
    from datetime import datetime, timezone
    jetzt = datetime.now(timezone.utc)
    for c in settings_store.get("BANNER_CAMPAIGNS") or []:
        g = (c.get("group") or "").strip() if isinstance(c, dict) else ""
        if g and g not in da and banner_campaigns.status(c, jetzt) in ("aktiv", "geplant"):
            aus.append(f"Kampagne „{c.get('name') or 'ohne Namen'}“ für „{g}“")
    for r in settings_store.get("NOTBETRIEB_REGELN") or []:
        z = str(r.get("ziel") or "") if isinstance(r, dict) else ""
        if z.startswith("gruppe:") and z[7:] not in da:
            aus.append(f"Zeitfenster des Ausfallschutzes für „{z[7:]}“")
    aus += [f"Freigabe der Vorlagenwahl im Self-Service für „{n}“" for n in settings_store.get("SELF_TEMPLATE_GROUPS") or [] if n not in da]
    return aus


def freigabe_bereinigt(neue_namen, karte: dict) -> list:
    """Freigabe der Vorlagenwahl nach dem Speichern der Gruppen. Sie ist ein Recht und gilt nur der Gruppe, für die sie gegeben
    wurde: Gelöschte Gruppen fallen heraus, und eine neu angelegte erbt nichts von einer früheren gleichen Namens."""
    vorher, danach = set(settings_store.get("INTERNAL_GROUPS") or {}) | {ALLE}, set(neue_namen) | {ALLE}
    return [karte.get(n, n) for n in settings_store.get("SELF_TEMPLATE_GROUPS") or [] if n in vorher and karte.get(n, n) in danach]


def eingetragen_in(schluessel: str) -> tuple[list[str], list[str]]:
    """(Gruppen, in denen der Schlüssel von Hand steht; dynamische Gruppen mit „immer dabei“). Wer nur über eine Regel oder über
    „Alle Postfächer“ dazugehört, steht nicht darin: Das fällt mit dem Postfach von selbst weg."""
    dyn = settings_store.get("DYNAMIC_GROUPS") or {}
    return ([n for n, m in (settings_store.get("INTERNAL_GROUPS") or {}).items() if schluessel in (m or []) and not ist_berechnet(n)],
            [n for n, d in dyn.items() if schluessel in ((d or {}).get("immer") or [])])


def austragen(schluessel: str) -> None:
    """Den Schlüssel aus allem nehmen, was `eingetragen_in` nennt."""
    settings_store.aendern("INTERNAL_GROUPS", lambda d: {n: [m for m in (ms or []) if m != schluessel] for n, ms in d.items()})
    settings_store.aendern("DYNAMIC_GROUPS", lambda d: {n: {**x, "immer": [m for m in x["immer"] if m != schluessel]}
                                                        if schluessel in ((x or {}).get("immer") or []) else x for n, x in d.items()})


def nur_gespeicherte(gruppen: dict) -> dict:
    """Für den Schreibweg: berechnete Gruppen nie persistieren."""
    return {name: mitglieder for name, mitglieder in (gruppen or {}).items()
            if not ist_berechnet(name)}
