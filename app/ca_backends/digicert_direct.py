"""DigiCert-Direktanbindung — der Kunde nutzt sein EIGENES CertCentral-Konto.

Transparente Alternative zum Hub-Weg (hub:digicert): wer sich selbst kümmern
will, hinterlegt seinen API-Key unter Einstellungen → S/MIME; Bestellung, Abholung und
Import laufen trotzdem vollautomatisch über das Gateway. Schlüssel entsteht
lokal und verlässt das Gateway nie; offene Orders werden über den bestehenden
hub_orders-Poller (source=digicert_direct) abgeholt.
"""
import logging

from .base import CABackend, anleitung_it
from .csr import generate_key_and_csr_pem as _generate_key_and_csr_pem

log = logging.getLogger(__name__)


class DigiCertDirectBackend(CABackend):

    def get_name(self) -> str:
        return "digicert_direct"

    def get_label(self) -> str:
        return "DigiCert — eigenes CertCentral-Konto"

    def get_kurzname(self) -> str:
        return "DigiCert"

    def can_auto_renew(self) -> bool:
        return True

    def is_ready(self) -> bool:
        import digicert_client
        return digicert_client.is_configured()

    def not_ready_reason(self) -> str:
        return "DigiCert-API-Key nicht hinterlegt (Einstellungen → S/MIME → DigiCert-Direktanbindung)."

    def get_portal_url(self, email: str, user_config: dict) -> str:
        return "https://www.digicert.com/account/"

    def get_instructions_html(self, email: str, days_left: int, expiry_str: str,
                              upload_url: str, user_config: dict) -> str:
        # Diese Mail geht nur hinaus, wenn das Gateway nicht selbst bestellt hat (siehe castle_acme.py).
        return anleitung_it()
        # ⚠️ Kein Verweis auf den Selbstbedienungs-Upload: Die Bestellung läuft
        # über das Gateway gegen das CertCentral-Konto, der Postfachinhaber hat
        # kein Zertifikat in der Hand; ein Verweis führte auf ein leeres
        # Formular. Begründung siehe castle_acme.py.

    async def initiate_renewal(self, email: str, user_config: dict, extra: dict | None = None) -> bool:
        import digicert_client
        import hub_orders
        if not digicert_client.is_configured():
            raise RuntimeError(self.not_ready_reason())
        import zertifikat_herkunft
        zertifikat_herkunft.bestellung_gestartet(email, self.get_kurzname())
        key_pem, csr_pem = _generate_key_and_csr_pem(email)
        result = await digicert_client.order(email, csr_pem.decode())
        if not result.get("ok"):
            raise RuntimeError(f"DigiCert-Bestellung fehlgeschlagen: {result.get('message')}")
        order_id = result.get("ref")
        if not order_id:
            raise RuntimeError(
                "DigiCert lieferte keine Order-ID — Bestellung abgebrochen, "
                "damit kein verwaister Schlüssel entsteht.")
        # Schlüssel persistieren; Abholung übernimmt der Order-Poller
        hub_orders.save_pending(str(order_id), email, "digicert",
                                key_pem, source="digicert_direct")
        log.info("DigiCert-Direkt: Order %s für %s eingereicht — Zertifikat wird "
                 "nach Ausstellung automatisch abgeholt", order_id, email)
        return True
