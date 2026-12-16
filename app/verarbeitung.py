"""Verarbeitung eines Postfachs: vorbereitet, bereit, aktiv — die EINE Quelle.

WARUM ES DIE STUFE „VERARBEITUNG“ GIBT
--------------------------------------
Exchange erfasst ein neues Mitglied der Verteilerliste in der FromMemberOf-Regel
erst nach bis zu ~3 Stunden (`webui/routen/mailboxes.py` `REGEL_VERZOEGERUNG`),
und eine neue Zugriffsfreigabe (ApplicationAccessPolicy /
RBAC for Applications) wirkt ebenfalls verzögert. Wer Signatur oder S/MIME
einschaltet, soll erkennen können, ab wann es greift.

Die Exchange-Seite (langsam) ist deshalb von der Gateway-Seite (sofort)
getrennt:

* **verarbeitet** — Haken „Aktiviert“: Das Postfach steht in der
  Signatur-Verteilerliste (Routing zum Gateway) und in der App-Scope-Gruppe
  (Zugriffsrecht). Das Gateway gibt seine Post unverändert weiter, solange
  weder Signatur noch S/MIME an ist (handler.py: „not in active MAILBOX_CONFIG“).
* **bereit** — die Exchange-Seite ist belegt: Eine Regelprobe (regel_probe.py)
  kam am Gateway an. Das belegt beides zugleich — die Probe geht per Graph
  `sendMail` ALS das Postfach (Zugriffsrecht wirkt) und erreicht das Gateway
  nur über die Transportregel (Regel greift).
* **aktiv** — Signatur oder S/MIME an. Einschalten lässt sich das erst, wenn
  das Postfach bereit ist (durchgesetzt beim Speichern, `mailboxes.py`).

Bestand: Einträge mit Signatur oder S/MIME von vor dieser Stufe gelten als
verarbeitet UND bereit — sie laufen ja schon. Wer danach nur Signatur/S/MIME
abschaltet und die Verarbeitung behält, bleibt bereit (Feld `bereit`, beim
Speichern übernommen); erst wer die Verarbeitung abschaltet, verlässt die
Verteilerliste und muss beim nächsten Mal wieder warten.

Hybrid-Nutzer ohne mögliche Probe (regel_probe.ENTFAELLT): Dort gilt das
Postfach nach Ablauf von REGEL_VERZOEGERUNG als bereit — einen Beleg gibt es
nicht, und ewig gesperrt wäre schlechter.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

# Gleiche Grösse wie webui/routen/mailboxes.REGEL_VERZOEGERUNG (dort für die
# Anzeige „wirkt in bis zu 3 h“). Hier eigen, damit dieses Modul ohne die
# Weboberfläche importierbar bleibt; tests/test_verarbeitung.py hält beide gleich.
REGEL_VERZOEGERUNG = timedelta(hours=3)


def braucht_gateway() -> bool:
    """Muss Post durch das Gateway fließen? Das ist die EINE Frage hinter jeder
    Stelle, die Verteilerliste, Transportregeln, Connector oder einen Rückweg
    erwartet. Im Modus „Add-in“ (nur Signaturen aus dem Verfassen-Add-in, kein
    S/MIME) fließt nichts durch das Gateway: keine Gruppe füllen, keine Regel,
    keine Wartezeit. Dasselbe gilt in der Betriebsrolle „Nur Notbetrieb“: Das Gateway bearbeitet keine Post
    seines Tenants, es hält nur den Ausfallschutz bereit. In den übrigen Modi ja."""
    import settings_store
    return not (settings_store.addin_modus() or settings_store.nur_notbetrieb())


def aktiv(eintrag) -> bool:
    """Signatur oder S/MIME an — das Gateway bearbeitet die Post."""
    return isinstance(eintrag, dict) and bool(eintrag.get("sig") or eintrag.get("smime"))


def verarbeitet(eintrag) -> bool:
    """In Verteilerliste und App-Scope-Gruppe: Haken „Aktiviert“ ODER aktiv
    (Bestand und alte Seiten ohne das Feld)."""
    return isinstance(eintrag, dict) and bool(eintrag.get("verarbeiten") or aktiv(eintrag))


def _zeit(wert) -> datetime | None:
    if not isinstance(wert, str) or not wert:
        return None
    try:
        t = datetime.fromisoformat(wert.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def bereit(eintrag, gesundheit: dict | None, jetzt: datetime | None = None) -> bool:
    """Darf Signatur/S/MIME eingeschaltet werden? Siehe Moduldoku."""
    if not verarbeitet(eintrag):
        return False
    if not braucht_gateway():
        return True                     # keine Regel, keine Gruppe — nichts zu erwarten
    if aktiv(eintrag) or eintrag.get("bereit") is True:
        return True
    import regel_probe
    if regel_probe.greift(gesundheit, eintrag):
        return True
    probe = (gesundheit or {}).get("regel_probe") or {}
    if probe.get("ergebnis") == "nicht_moeglich" and regel_probe.aktuell(probe, eintrag):
        seit = _zeit(eintrag.get("aktiviert_seit"))
        jetzt = jetzt or datetime.now(timezone.utc)
        return seit is None or jetzt - seit >= REGEL_VERZOEGERUNG
    return False


# Obergrenze für „wartet auf die Zugriffsfreigabe“ (health_check._wartezeit_anwenden).
# KEIN Messwert: Microsoft nennt für die Wirkung einer ApplicationAccessPolicy bzw.
# RBAC for Applications keine Dauer (beobachtet: zwischen rund 2 und über 3½ h).
# „Wartet“ hängt deshalb am Zustand (genau der Richtlinien-403), diese
# Grenze fängt nur den Fall ab, dass die Freigabe nie wirkt.
FREIGABE_OBERGRENZE = timedelta(hours=24)


def seit_aktivierung(eintrag, jetzt: datetime | None = None) -> timedelta | None:
    seit = _zeit(eintrag.get("aktiviert_seit")) if isinstance(eintrag, dict) else None
    if seit is None:
        return None
    return (jetzt or datetime.now(timezone.utc)) - seit


def _frisch(eintrag, jetzt: datetime | None = None) -> bool:
    """Verarbeitung jünger als REGEL_VERZOEGERUNG (Anzeige „wirkt in bis zu 3 h“)."""
    seit = _zeit(eintrag.get("aktiviert_seit"))
    jetzt = jetzt or datetime.now(timezone.utc)
    return seit is not None and timedelta(0) <= jetzt - seit < REGEL_VERZOEGERUNG


def _vorlaeufig(eintrag, gesundheit: dict | None) -> bool:
    """Steht als letzte gültige Probe „wartet“? Das Ergebnis ist vorläufig (nur
    innerhalb von REGEL_VERZOEGERUNG vergeben, Status „Hinweis“, zählt nicht in
    die Ampel) und muss aufgelöst werden: Die nächste Probe nach Ablauf der Frist
    ergibt „greift“ (ok) oder „greift_nicht“ (Fehler) — beides endgültig, danach
    wird nicht weiter geprobt. Ohne diese Bedingung bliebe ein bereits aktives
    Postfach nach Ablauf der Frist stumm auf „wartet“ stehen, und die Ampel
    zeigte grün, obwohl keine Probe je angekommen ist."""
    import regel_probe
    probe = (gesundheit or {}).get("regel_probe")
    return regel_probe.aktuell(probe, eintrag) and probe.get("ergebnis") == "wartet"


def offen(mailbox_config: dict | None, gesundheit_alle: dict | None,
          jetzt: datetime | None = None) -> list[str]:
    """Adressen für die automatische Regelprobe (scheduler._vorbereitung_pruefen):
    verarbeitete, noch nicht bereite Postfächer — und frisch verarbeitete, für
    die noch keine Probe belegt hat, dass die Regel greift. Sonst stünde bei
    einem schon aktiven Postfach bis zum Ablauf der drei Stunden „wirkt in bis
    zu 3 h“, auch wenn die Regel längst greift."""
    import regel_probe
    aus: list[str] = []
    if not braucht_gateway():
        return aus
    for key, e in (mailbox_config or {}).items():
        if not verarbeitet(e):
            continue
        adresse = (e.get("primary") or (key if "@" in key else "")).strip().lower()
        if not adresse:
            continue
        h = (gesundheit_alle or {}).get(adresse)
        if (not bereit(e, h, jetzt) or (_frisch(e, jetzt) and not regel_probe.greift(h, e))
                or _vorlaeufig(e, h)):
            aus.append(adresse)
    return sorted(set(aus))
