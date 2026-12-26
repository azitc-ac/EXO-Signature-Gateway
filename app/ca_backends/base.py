"""Abstract base class for CA renewal backends."""
from abc import ABC, abstractmethod


class CABackend(ABC):

    @abstractmethod
    def get_name(self) -> str:
        """Machine-readable backend identifier."""

    @abstractmethod
    def get_label(self) -> str:
        """Human-readable label for UI."""

    def get_kurzname(self) -> str:
        """Name ohne Zusätze (Preis, Umgebung, Verfahren) für Mails und Seiten, die Postfachinhaber lesen.
        "" = unbekannt; die Mails sagen dann „unserer Zertifizierungsstelle“, nie die Kennung."""
        return self.get_label()

    @abstractmethod
    def can_auto_renew(self) -> bool:
        """True if this backend supports fully automated renewal without user action."""

    def is_ready(self) -> bool:
        """True if this backend is fully configured and selectable.

        Backends needing setup (credentials / hub registration) override this and
        return False until configuration is complete; the UI greys them out.
        """
        return True

    def not_ready_reason(self) -> str:
        """Short hint shown in the UI when is_ready() is False."""
        return ""

    def pruefweg(self) -> str:
        """Wie die Zertifizierungsstelle prüft, ob das Postfach dem Inhaber gehört, und was das Gateway dafür tut:
        "antwort" = sie schickt eine Mail, das Gateway antwortet; "link" = sie schickt eine Mail, das Gateway öffnet den
        Link darin; "" = keine Mail bekannt. Bestimmt den Wortlaut in Mails und Seiten (`pruefung_text`)."""
        return ""

    def ist_test(self) -> bool:
        """Liefert dieser Weg nur Testzertifikate, die Empfänger nicht anerkennen?"""
        return False

    def liest_postfach(self) -> bool:
        """Liest das Gateway für diesen Bezugsweg das Postfach (Mail der CA) und
        handelt im Namen des Inhabers? Dann gilt `einwilligung.verlangen` —
        und für Hybrid-Nutzer ohne Anbindung an Exchange lokal die Sperre
        `ews_onprem.bezug_sperre` (Oberfläche: Knopf gesperrt, mit Grund)."""
        return False

    @abstractmethod
    def get_portal_url(self, email: str, user_config: dict) -> str:
        """Return the CA portal URL for manual renewal steps."""

    @abstractmethod
    def get_instructions_html(
        self,
        email: str,
        days_left: int,
        expiry_str: str,
        upload_url: str,
        user_config: dict,
    ) -> str:
        """Return HTML renewal instructions for the notification email sent to the user."""

    async def initiate_renewal(self, email: str, user_config: dict,
                               extra: dict | None = None) -> bool:
        """Initiate automated renewal (Backend B only).
        extra: optional per-call metadata (e.g. ca_terms_accepted_at).
        Raises NotImplementedError when not supported by this backend.
        """
        raise NotImplementedError(f"Backend '{self.get_name()}' unterstützt kein Auto-Renewal")


_MAIL = "Vorher schickt die Zertifizierungsstelle eine Mail an dein Postfach und prüft damit, ob es dir gehört. "
_PRUEFUNG = {
    "antwort": (_MAIL + "Mit deiner Zustimmung liest der Mailserver deiner Firma diese Mail und beantwortet sie in deinem Namen.",
                "In meinem Namen antworten", "Der Mailserver beantwortet diese Mail und reicht den Antrag ein."),
    "link": (_MAIL + "Mit deiner Zustimmung liest der Mailserver deiner Firma diese Mail und öffnet in deinem Namen den "
             "Bestätigungslink darin.",
             "In meinem Namen bestätigen", "Der Mailserver öffnet den Bestätigungslink in dieser Mail und reicht den Antrag ein."),
    "": ("Verlangt die Zertifizierungsstelle vorher eine Bestätigung per Mail, liest der Mailserver deiner Firma mit deiner "
         "Zustimmung diese Mail und bestätigt sie in deinem Namen.",
         "In meinem Namen bestätigen", "Der Mailserver bestätigt der Zertifizierungsstelle, dass das Postfach mir gehört, "
         "und reicht den Antrag ein."),
}


def pruefung_text(backend: CABackend) -> dict:
    """Was der Postfachinhaber bei diesem Bezugsweg erlaubt. EINE Quelle für die Mail und die Seite zum Zustimmen."""
    ablauf, titel, umfang = _PRUEFUNG[backend.pruefweg()]
    return {"pruefung": ablauf, "im_namen_titel": titel, "im_namen": umfang, "test": backend.ist_test()}
