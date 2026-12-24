"""Die Kopie in „Gesendete Elemente“ darf die Schleifenmarkierung nicht behalten.

Gibt das Gateway eine Mail per Graph zurück, trägt die Kopie beim Absender `X-Sig-Applied`. Outlook nimmt den Kopf bei
„Erneut senden“ mit, die Transportregel hält die Mail dann für schon bearbeitet, und sie geht am Gateway vorbei
hinaus: ohne Austausch einer internen Signatur, ohne Verschlüsselung.

Deshalb bekommt die Kopie, die liegen bleibt, statt der Markierung den Wert `x`. Löschen lässt sich die Eigenschaft über
Graph nicht. Kein „0“ und keine „1“: Regeln aus alten Fassungen prüfen auf eine „1“ an beliebiger Stelle.
"""
from __future__ import annotations

import logging
import urllib.parse

import loop_detector

log = logging.getLogger(__name__)

_NS = "String {00020386-0000-0000-C000-000000000046} Name "          # PS_INTERNET_HEADERS


def _namen() -> list[str]:
    kopf = loop_detector.header_name()
    return [_NS + n for n in dict.fromkeys((kopf, kopf.lower()))]


def expand() -> str:
    """Abfrageteil, der die Markierung mitliefert."""
    return "$expand=singleValueExtendedProperties($filter=" + urllib.parse.quote(
        " or ".join(f"id eq '{n}'" for n in _namen())) + ")"


def _werte(item: dict) -> dict[str, str]:
    bekannt = {n.lower() for n in _namen()}
    return {e["id"]: (e.get("value") or "").strip() for e in item.get("singleValueExtendedProperties") or []
            if str(e.get("id") or "").lower() in bekannt}


ENTWERTET = "x"


def zu_aendern(item: dict) -> list[dict]:
    """Die Eigenschaften, die noch die echte Markierung tragen, mit neuem Wert. Leer = nichts zu tun."""
    return [{"id": i, "value": ENTWERTET} for i, w in _werte(item).items() if w == loop_detector.marker_wert()]


async def nachziehen(postfach: str, message_id: str) -> None:
    """Allen verbliebenen Kopien dieser Mail die Markierung nehmen. Wirft nie: Die Mail ist längst zugestellt."""
    import httpx

    import graph_client
    try:
        token = await graph_client._acquire_token_async()
        if not token:
            raise RuntimeError("kein Graph-Token")
        auth = {"Authorization": f"Bearer {token}"}
        basis = f"https://graph.microsoft.com/v1.0/users/{postfach}"
        mid = message_id.strip() if message_id.strip().startswith("<") else f"<{message_id.strip()}>"
        filt = urllib.parse.quote("internetMessageId eq '" + mid.replace("'", "''") + "'")
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(f"{basis}/mailFolders/sentitems/messages?$filter={filt}&$select=id&{expand()}&$top=10", headers=auth)
            r.raise_for_status()
            for item in r.json().get("value", []):
                neu = zu_aendern(item)
                if not neu:
                    continue
                p = await client.patch(f"{basis}/messages/{item['id']}", headers={**auth, "Content-Type": "application/json"},
                                       json={"singleValueExtendedProperties": neu})
                p.raise_for_status()
                log.info("Gesendete Elemente %s: Markierung entfernt, erneutes Senden läuft wieder über das Gateway", postfach)
    except Exception as exc:                                        # noqa: BLE001
        log.warning("Gesendete Elemente %s: Markierung nicht entfernt (%s). Wird diese Mail erneut gesendet, geht sie am "
                    "Gateway vorbei (%s)", postfach, exc, message_id)
