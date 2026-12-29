"""Generisches Hub-Backend — ein Katalog-Eintrag des Hubs = ein Backend.

Die komplette CA-Kommunikation (Sectigo, SwissSign, …) liegt beim Hub;
das Gateway erzeugt nur lokal Schlüssel+CSR, bestellt über den Hub und
holt das fertige Zertifikat per Polling ab (hub_orders). Anbieter, Label,
Beschreibung und Preis kommen dynamisch aus hub_catalog — neue Anbieter
oder Preisänderungen brauchen kein Gateway-Release.
"""
import asyncio
import re
import logging
from html import escape as _esc

from .base import CABackend, anleitung_it
from .csr import generate_key_and_csr_pem as _generate_key_and_csr_pem

log = logging.getLogger(__name__)



def zustimmung_gespeichert(email: str, provider_id: str) -> str:
    """Zeitpunkt, zu dem bei der letzten angenommenen Bestellung dieses Postfachs
    beim Anbieter den CA-Bedingungen zugestimmt wurde, sonst ''."""
    import settings_store
    alle = settings_store.get("_CA_ZUSTIMMUNG") or {}
    return str(((alle.get((email or "").lower()) or {}).get(provider_id)) or "")


def zustimmung_merken(email: str, provider_id: str, zeitpunkt: str) -> None:
    """Nach einer vom Hub ANGENOMMENEN Bestellung mit Beleg — nicht vorher, sonst
    stünde ein Beleg für eine abgelehnte Bestellung da."""
    import settings_store
    alle = dict(settings_store.get("_CA_ZUSTIMMUNG") or {})
    eintrag = dict(alle.get((email or "").lower()) or {})
    eintrag[provider_id] = zeitpunkt
    alle[(email or "").lower()] = eintrag
    settings_store.force_update({"_CA_ZUSTIMMUNG": alle})

_STELLEN = ("Certum", "SwissSign", "Sectigo", "DigiCert", "SSL.com")
_LAUFZEIT = re.compile(r",?\s*\b\d+\s*(?:Jahre?|Monate?)\b", re.I)


class HubProviderBackend(CABackend):

    def __init__(self, provider: dict):
        self._p = provider or {}

    def get_name(self) -> str:
        return f"hub:{self._p.get('id', '')}"

    def get_label(self) -> str:
        import hub_catalog
        label = self._p.get("label") or self._p.get("id", "?")
        price = hub_catalog.format_price(self._p.get("price_cents"))
        months = self._p.get("validity_months")
        parts = [label]
        if price:
            parts.append(f"{price}/Zertifikat zzgl. MwSt.")
        if months:
            parts.append(f"{months} Monate")
        # Umgebung gehört IN die Beschriftung: Sie steht in jeder Auswahlliste
        # (Einstellungen, Einzel- und Sammelbestellung), ohne dass dort etwas
        # nachgebaut werden muss. Ein Anbieter der Test-Umgebung heißt nie wie
        # ein kostenpflichtiger.
        ist_test = hub_catalog.umgebung(self._p) == "test"
        if ist_test and "[TEST]" not in parts[0]:
            parts[0] = "[TEST] " + parts[0]
        zusatz = hub_catalog.umgebung_text(self._p)
        vorschau = " · Vorschau" if self._p.get("preview") else ""
        return " — ".join(parts) + f" ({zusatz}{vorschau} · über Hub)"

    def get_kurzname(self) -> str:
        import hub_catalog
        if self._p.get("unbekannt"):
            return ""            # nur die interne Kennung bekannt — die sagt einem Postfachinhaber nichts
        name = self._p.get("label") or self._p.get("id", "")
        return f"{name} (Test)" if hub_catalog.umgebung(self._p) == "test" and "test" not in name.lower() else name

    def get_ca_name(self) -> str:
        # Der Katalog des Hubs nennt Produkte („Certum S/MIME (EU), 2 Jahre“). Eine unbekannte Stelle: ohne die Laufzeit.
        name = self.get_kurzname()
        stelle = next((s for s in _STELLEN if name.lower().startswith(s.lower())), "")
        if not stelle:
            return _LAUFZEIT.sub("", name).strip()
        return f"{stelle} (Test)" if name.lower().endswith("(test)") or "[test]" in name.lower() else stelle

    def pruefweg(self) -> str:
        return "link" if self._p.get("validation") == "mailbox" else ""

    def ca_mails_bekannt(self) -> bool:
        # ca_mails.POSITIVLISTE beschreibt nur die Mails von Certum, und nur dort bestätigt das Gateway selbst.
        return self.pruefweg() == "link" and "certum" in self._p.get("id", "").lower()

    def ist_test(self) -> bool:
        import hub_catalog
        return hub_catalog.umgebung(self._p) == "test"

    def can_auto_renew(self) -> bool:
        return True

    def liest_postfach(self) -> bool:
        return True      # Bestätigungsmail der CA lesen und bestätigen (hub_orders)

    def is_ready(self) -> bool:
        import hub_client
        return bool(self._p.get("available")) and hub_client.cert_is_registered()

    def not_ready_reason(self) -> str:
        import hub_client
        if not hub_client.cert_is_registered():
            return "Gateway nicht am Hub angebunden (Einstellungen → Lizenz & Konto → Anbindung)."
        # Vorschau: der Hub liefert `available=false` an normale Konten (für das
        # Betreiber-Konto `available=true`, dann ist der Anbieter ganz normal
        # bestellbar). „preview & !available" ist also genau der Teaser-Fall.
        if self._p.get("preview") and not self._p.get("available"):
            return "Vorschau — Preis zur Info, noch nicht bestellbar."
        if not self._p.get("available"):
            return "Anbieter im Hub derzeit nicht verfügbar."
        return ""

    def get_portal_url(self, email: str, user_config: dict) -> str:
        # Kein CA-Portal für den Nutzer — die Erfüllung läuft über den Hub.
        return ""

    def get_instructions_html(self, email: str, days_left: int, expiry_str: str,
                              upload_url: str, user_config: dict) -> str:
        # Diese Mail geht nur hinaus, wenn das Gateway nicht selbst bestellt hat (siehe castle_acme.py).
        return anleitung_it()
        # ⚠️ Kein Verweis auf den Selbstbedienungs-Upload: Die Bestellung läuft
        # über den Hub, der Postfachinhaber hat kein Zertifikat in der Hand; ein
        # Verweis führte auf ein leeres Formular. Begründung siehe castle_acme.py.

    async def initiate_renewal(self, email: str, user_config: dict,
                               extra: dict | None = None) -> bool:
        import hub_client
        import hub_orders
        if not hub_client.cert_is_registered():
            raise RuntimeError(
                "Gateway nicht am Hub angebunden (Einstellungen → Lizenz & Konto → Anbindung).")
        # Vorschau-Anbieter sind für normale Konten nicht bestellbar (der Hub gibt
        # dann `available=false`). Defensiv hier abfangen — der Hub weist eine
        # solche Bestellung ohnehin mit 403 ab, aber so entsteht gar nicht erst
        # ein Schlüssel/CSR und die Meldung ist klar.
        if self._p.get("preview") and not self._p.get("available"):
            raise RuntimeError("Anbieter ist noch in Vorschau — noch nicht bestellbar.")
        # Erst die Zustimmung, dann die Bestellung — wie bei CASTLE. VOR Schlüssel
        # und Hub-Aufruf, damit ohne sie nichts entsteht (und nichts kostet).
        import einwilligung
        einwilligung.verlangen(email)
        provider_id = self._p.get("id", "")
        import zertifikat_herkunft
        # Zustimmungsbeleg: der mitgegebene (Bestellung aus der Oberfläche,
        # Sammellauf, Auto-Enrollment), sonst der der letzten Bestellung dieses
        # Postfachs beim selben Anbieter. Auch die automatische Verlängerung
        # (scheduler) braucht einen — ohne lehnt die Gegenstelle bei Anbietern
        # mit Bedingungen ab, und die Verlängerung käme nie zustande.
        mitgegeben = ((extra or {}).get("ca_terms_accepted_at") or "").strip()
        ca_terms_accepted_at = mitgegeben or zustimmung_gespeichert(email, provider_id)
        key_pem, csr_pem = _generate_key_and_csr_pem(email)
        # Die Kennung nur mitgeben, wenn es einen Sammellauf gibt: Einzelbestellungen
        # rufen den Hub unverändert auf.
        zusatz = {"sammel_id": (extra or {})["sammel_id"]} if (extra or {}).get("sammel_id") else {}
        # Schlüssel sichern, BEVOR etwas hinausgeht; sperrt zugleich eine zweite Bestellung.
        vorab = hub_orders.vorab_sichern(email, provider_id, key_pem, csr_pem.decode())
        try:
            zertifikat_herkunft.bestellung_gestartet(email, self.get_kurzname() or provider_id)
        except Exception as exc:
            # Trotzdem bestellen: Bräche es hier ab, bliebe die eben gesetzte Sperre ohne Bestellung stehen.
            log.warning("Hub-Backend: Bestellstart für %s nicht protokolliert: %s", email, exc)
        try:
            result = await hub_client.cert_order(email, csr_pem.decode(), {}, provider=provider_id,
                                                 ca_terms_accepted_at=ca_terms_accepted_at, **zusatz)
        except Exception as exc:
            hub_orders.vorab_unklar(vorab, f"{type(exc).__name__}: {exc}")
            return True
        if not result.get("ok") and result.get("unklar"):
            # Nicht „fehlgeschlagen“: Die Bestellung kann angekommen sein. hub_orders fragt nach.
            hub_orders.vorab_unklar(vorab, result.get("error") or "")
            if mitgegeben:
                zustimmung_merken(email, provider_id, mitgegeben)
            return True
        if not result.get("ok"):
            hub_orders.vorab_verwerfen(vorab)
            if result.get("grund") in hub_client.ZAHLUNGSGRUENDE:
                raise hub_client.ZahlungGescheitert(
                    result.get("error") or "Die Zahlung ist nicht möglich.", result.get("betrag_cents", 0))
            if result.get("grund") == hub_client.GRUND_GROSSAUFTRAG:
                raise hub_client.GrossauftragAbgelehnt(
                    result.get("error") or "Der Betrag liegt über der Grenze für Kartenzahlungen.",
                    result.get("betrag_cents", 0), result.get("schwelle_cents", 0))
            if result.get("grund") == hub_client.GRUND_ZUSTIMMUNG:
                raise hub_client.ZustimmungFehlt(result.get("error") or "Die Zustimmung zu den Bedingungen fehlt.")
            raise RuntimeError(f"Hub-Bestellung fehlgeschlagen: {result.get('error')}")
        if mitgegeben:
            zustimmung_merken(email, provider_id, mitgegeben)

        # Synchron ausgestellt (API-Erfüllung ohne Wartezeit) → direkt importieren
        cert_pem = result.get("cert_pem")
        if cert_pem:
            import smime_store
            info = smime_store.store_pem_slot(email, cert_pem.encode(), key_pem)
            hub_orders.vorab_verwerfen(vorab)
            log.info("Hub-Backend %s: Zertifikat für %s direkt importiert (Slot %s)",
                     provider_id, email, info.get("slot_id"))
            return True

        # Asynchron (z.B. manuelle Erfüllung im Hub) → Schlüssel MUSS persistiert
        # werden, sonst kann das spätere Zertifikat nie gepaart werden
        order_id = result.get("order_id") or result.get("ref")
        if not order_id:
            hub_orders.vorab_unklar(vorab, "Hub lieferte weder Zertifikat noch Kennung")
            return True
        hub_orders.vorab_uebernehmen(vorab, str(order_id), int(result.get("price_cents") or 0))
        # Vorlauf zur Bestaetigungsmail der CA, nur wenn sie eine schickt. Muss VOR deren Eintreffen beim
        # Nutzer sein, sonst kommt die Einordnung zu spaet — die CA schickt
        # sofort. Ein Fehlschlag darf die Bestellung nicht kippen: der Schluessel
        # ist gespeichert, das Zertifikat kommt trotzdem.
        try:
            import notification
            if self.pruefweg():
                import ca_mails
                await asyncio.to_thread(notification.send_user_cert_verification_pending, email, self.get_ca_name(),
                                        ca_mails.fasst_zusammen(self))
        except Exception as exc:
            log.warning("Hub-Backend: Vorab-Hinweis an %s fehlgeschlagen: %s", email, exc)
        log.info("Hub-Backend %s: Order %s für %s eingereicht — Zertifikat wird "
                 "nach Ausstellung automatisch abgeholt", provider_id, order_id, email)
        return True
