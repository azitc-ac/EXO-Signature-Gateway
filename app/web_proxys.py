"""Vertrauenswürdige Proxys vor der Weboberfläche: woher die echte Client-Adresse kommt.

Hinter einem Reverse-Proxy, einer SNI-Weiche oder einem Lastverteiler sieht das Gateway als Absender jeder Anfrage die
Adresse des Proxys. Alles, was an der Absenderadresse hängt (Begrenzung von Anmeldeversuchen und Meldungen,
Sperren, Protokollzeilen), träfe dann alle Nutzer gemeinsam. Die Adresse des Anrufers steht im Kopf `X-Forwarded-For` —
den aber jeder Client selbst setzen kann. Deshalb gilt er NUR, wenn die Verbindung von einem eingetragenen Proxy kommt
(Einstellung `WEBUI_VERTRAUTE_PROXYS`, leer = aus; die eigene Maschine, 127.0.0.1, gilt immer). uvicorn übernimmt die
Auswertung (von rechts her die erste Adresse, die nicht zu einem vertrauten Proxy gehört); `request.client` ist danach die
echte Adresse. Die Einstellung wird beim Start gelesen: Änderungen wirken nach einem Neustart.

Die Adresse einer Anfrage liest man nur über `webui.deps.client_ip(request)`, nie über `request.client.host`.
"""
from __future__ import annotations

SCHLUESSEL = "WEBUI_VERTRAUTE_PROXYS"
IMMER = ("127.0.0.1", "::1")


def normalisieren(werte) -> list[str]:
    """Eingabe (Liste oder Text mit Komma/Leerzeichen) → geprüfte Adressen/Netze; ValueError bei einem ungültigen Eintrag.
    Dieselbe Prüfung wie bei den PROXY-Quellen für Port 25."""
    import smtp_proxy
    return smtp_proxy.normalisieren(werte)


def forwarded_allow_ips() -> str:
    """Wert für uvicorns `forwarded_allow_ips`: die eigene Maschine plus die eingetragenen Proxys. Ein Eintrag, der nicht
    wie eine Adresse oder ein Netz aussieht, wird übergangen — nie zu „alle“ erweitert."""
    import settings_store
    try:
        eingetragen = normalisieren(settings_store.get(SCHLUESSEL) or [])
    except ValueError:
        eingetragen = []
    return ",".join(list(IMMER) + eingetragen)
