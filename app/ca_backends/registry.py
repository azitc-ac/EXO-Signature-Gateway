"""Backend-Registry — statische lokale Backends + dynamische Hub-Anbieter.

Lokal: Backends, die zwingend Postfach-/Gateway-Zugriff brauchen
(castle_acme pollt die Mailbox, assisted_manual = Anleitung+Upload) — sowie
die DigiCert-DIREKTANBINDUNG als bewusste Ausnahme zur
Hub-only-Regel: Kunden mit eigenem CertCentral-Konto sollen die Wahl haben
(transparent neben dem Hub-Angebot; wer es einfach will, nimmt hub:digicert).

Kommerzielle CA-Anbieter über den Betreiber (Sectigo, SwissSign, DigiCert-
managed) kommen dynamisch aus dem Hub-Katalog als "hub:<id>"-Backends.
"""
from .assisted_manual import AssistedManualBackend
from .castle_acme import CastleAcmeBackend, CastleAcmeStagingBackend
from .digicert_direct import DigiCertDirectBackend
from .hub_provider import HubProviderBackend
from .base import CABackend

import logging

log = logging.getLogger(__name__)

_STATIC: dict[str, CABackend] = {
    "assisted_manual": AssistedManualBackend(),
    "castle_acme": CastleAcmeBackend(),
    "castle_acme_staging": CastleAcmeStagingBackend(),
    "digicert_direct": DigiCertDirectBackend(),
}

# Historische Backend-Namen (Direktanbindung im Gateway, nie produktiv) →
# gleicher Anbieter über den Hub. Bestehende CA_USER_CONFIG-Einträge
# funktionieren dadurch weiter.
_LEGACY_ALIAS = {
    "sectigo": "hub:sectigo",
    "swisssign": "hub:swisssign",
}


def _hub_backend(provider_id: str) -> HubProviderBackend:
    import hub_catalog
    prov = hub_catalog.get(provider_id)
    if prov is None:
        # Katalog (noch) nicht geladen oder Anbieter entfallen — Stub, der im
        # UI als "nicht bereit" erscheint und bei initiate_renewal sauber wirft
        prov = {"id": provider_id, "label": provider_id, "available": False, "unbekannt": True}
    return HubProviderBackend(prov)


def get_backend(name: str) -> CABackend:
    name = _LEGACY_ALIAS.get(name, name or "")
    if name.startswith("hub:"):
        return _hub_backend(name[4:])
    return _STATIC.get(name) or _STATIC["assisted_manual"]


def bezugsweg(user_cfg: dict | None) -> str:
    """Bezugsweg eines Postfachs für eine NEUE Bestellung.

    Eigener Eintrag (CA_USER_CONFIG[...]["backend"]) vor der Vorgabe
    „So kommen neue Postfächer zu ihrem Zertifikat“ (SMIME_AUTO_ENROLL_CA), sonst
    „Anderweitig besorgen und hier hochladen“. Die Vorgabe zählt nur, wenn es den Weg gibt und er
    selbst bestellen kann — ein Weg, der nicht automatisch bestellt, wäre als
    Vorgabe für „Zertifikat bestellen“ eine Sackgasse.

    ⚠️ Bewusst NICHT für die automatische Verlängerung (scheduler): Ein alter
    Eintrag ohne Bezugsweg, aber mit „Nutzer benachrichtigen“, gilt dort als
    auto_renew — mit Vorgabe bestellte er plötzlich, womöglich kostenpflichtig,
    statt eine Mail zu schicken.
    """
    eigener = ((user_cfg or {}).get("backend") or "").strip()
    if eigener:
        return eigener
    import settings_store
    vorgabe = (settings_store.get("SMIME_AUTO_ENROLL_CA") or "").strip()
    if vorgabe:
        b = get_backend(vorgabe)
        if b.get_name() == vorgabe and b.can_auto_renew():
            return vorgabe
    return "assisted_manual"


async def list_backends_aktuell() -> list[dict]:
    """Bezugswege MIT frisch geholtem Anbieterkatalog.

    ⚠️ Für alles, was einem Menschen eine Auswahl zeigt, ist das der richtige
    Einstieg — nicht `list_backends()`.

    Der Katalog liegt in einem Zwischenspeicher, den der Zeitplaner regelmässig
    füllt. Ein frisch gestarteter Prozess hat ihn noch nicht, und war der Hub
    beim Start kurz nicht erreichbar, bleibt er leer. `list_backends()` meldet
    dann wahrheitsgemäss, aber irreführend: nur die lokalen Bezugswege. In
    einer Auswahlliste sieht das nicht nach „noch nicht geladen" aus, sondern
    nach „gibt es nicht" — dann fehlt etwa die Hälfte der
    Zertifizierungsstellen, ohne dass etwas kaputt ist.

    Ein Fehlschlag beim Auffrischen ist kein Grund abzubrechen: Dann steht eben
    der letzte bekannte Stand da, und das ist immer noch besser als nichts.
    """
    import hub_catalog
    try:
        await hub_catalog.refresh()
    except Exception as exc:
        log.warning("Anbieterkatalog nicht auffrischbar: %s", exc)
    return list_backends()


def list_backends() -> list[dict]:
    import hub_catalog
    out = [
        {"name": b.get_name(), "label": b.get_label(), "auto": b.can_auto_renew(),
         "ready": b.is_ready(), "not_ready_reason": b.not_ready_reason(),
         "liest_postfach": b.liest_postfach(), "hub": False}
        for b in _STATIC.values()
    ]
    for p in hub_catalog.enabled():   # lokal abgewählte Anbieter erscheinen nicht pro Postfach
        b = HubProviderBackend(p)
        out.append({
            "name": b.get_name(), "label": b.get_label(), "auto": True,
            "ready": b.is_ready(), "not_ready_reason": b.not_ready_reason(),
            "liest_postfach": b.liest_postfach(), "hub": True,
            "preview": bool(p.get("preview")),
            "umgebung": hub_catalog.umgebung(p),
            "umgebung_text": hub_catalog.umgebung_text(p),
            "preis_text": hub_catalog.format_price(p.get("price_cents")),
            "description": p.get("description", ""),
            "price_cents": p.get("price_cents"),
            "currency": hub_catalog.currency(),
            "validity_months": p.get("validity_months"),
            "terms_url": p.get("terms_url", ""),
            # Weiterführende Unterlagen der Zertifizierungsstelle. Getrennt von
            # `terms_url`, weil der Bezieher genau EINEM Dokument zustimmt —
            # alles andere ist Beleg und Hintergrund.
            "docs": p.get("docs") or [],
        })
    return out


# Bezugswege, sortiert für die Auswahl: (Art, Überschrift).
_GRUPPEN = (("kaufen", "Kaufen (empfohlen für Post nach außen)"), ("castle", "Kostenlos"),
            ("selbst", "Ohne Bestellung"), ("selten", "Selten gebraucht"))


def _art(b: dict) -> str:
    if b.get("name") in ("castle_acme_staging", "digicert_direct") or b.get("umgebung") == "test":
        return "selten"
    if b.get("hub"):
        return "kaufen"
    return "selbst" if b.get("name") == "assisted_manual" else "castle"


def weg_satz(b: dict) -> str:
    """Ein Satz je Bezugsweg: was er kostet und was er für die Empfänger bedeutet."""
    if b.get("umgebung") == "test" or b.get("name") == "castle_acme_staging":
        return "Nur zum Ausprobieren: Die Zertifikate sind nicht vertrauenswürdig."
    if b.get("name") == "digicert_direct":
        return "Bestellt über dein eigenes DigiCert-Konto; abgerechnet wird direkt mit DigiCert."
    if b.get("hub"):
        preis = b.get("preis_text")
        return (f"Kostenpflichtig: {preis} je Zertifikat zzgl. MwSt." if preis
                else "Kostenpflichtig; ein Preis ist derzeit nicht hinterlegt.")
    if b.get("name") == "assisted_manual":
        return "Du oder der Postfachinhaber besorgt das Zertifikat und lädt es hoch. Das Gateway bestellt nichts."
    if b.get("name") == "castle_acme":
        return "Kostenlos und automatisch. Empfänger müssen dem Aussteller erst vertrauen."
    return ""


def weg_gruppen(backends: list[dict]) -> list[dict]:
    """Bezugswege nach Art gruppiert, jeder Weg genau einmal — für alle Auswahllisten dieselbe Ordnung."""
    return [{"art": art, "titel": titel, "wege": [b for b in backends if _art(b) == art]}
            for art, titel in _GRUPPEN]


def migriere_staging_flag() -> int:
    """`staging: true` → Bezugsweg `castle_acme_staging`. Gibt die Anzahl zurück.

    Ältere Konfigurationen führen die Testumgebung als Ankreuzfeld NEBEN der
    Auswahl des Bezugswegs. Das hatte zwei Nachteile, die beide erst auffallen, wenn es zu
    spät ist:

    * Die Wahl „echte oder unechte Zertifikate" stand nicht in derselben Liste
      wie alle anderen Wege, obwohl sie genau das ist — die Wahl des Wegs.
    * Das Feld blieb gesetzt, wenn jemand auf einen anderen Bezugsweg wechselte.
      Dort war es unsichtbar, aber vorhanden. Wer später zu CASTLE zurückkehrte,
      bekam ohne weiteres Zutun wieder Testzertifikate.

    Idempotent: läuft bei jedem Start, ändert nur Einträge, die noch auf
    `castle_acme` mit gesetztem Flag stehen. Das Flag selbst bleibt stehen —
    `CastleAcmeBackend.ist_testumgebung()` liest es weiterhin, damit eine
    Konfiguration, die diese Umstellung aus irgendeinem Grund nicht durchläuft,
    nicht plötzlich echte Zertifikate bestellt.
    """
    import settings_store
    zaehler = [0]

    def _umstellen(cfg):
        for email, eintrag in list(cfg.items()):
            if not isinstance(eintrag, dict):
                continue
            if eintrag.get("backend") == "castle_acme" and eintrag.get("staging"):
                cfg[email] = {**eintrag, "backend": "castle_acme_staging"}
                zaehler[0] += 1
    settings_store.aendern("CA_USER_CONFIG", _umstellen)
    return zaehler[0]


def weg_name(weg: str) -> str:
    """Bezugsweg fürs Änderungsprotokoll: Name ohne Preis, dazu „über den Hub“, wenn derselbe Anbieter auch direkt ginge."""
    if not weg:
        return "keiner"
    b = get_backend(weg)
    name = b.get_kurzname() if b.get_name() == weg else ""          # unbekannter Weg fiele still auf „anderweitig besorgen“
    return (name or weg) + (" über den Hub" if name and weg.startswith("hub:") else "")
