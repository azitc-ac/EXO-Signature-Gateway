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

    def get_ca_name(self) -> str:
        """Die Zertifizierungsstelle selbst, ohne Produkt und Laufzeit: Der Postfachinhaber soll den Namen aus dem Absender
        ihrer Mails wiedererkennen. "" = unbekannt."""
        return self.get_kurzname()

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

    def ca_mails_bekannt(self) -> bool:
        """Kennt `ca_mails` die Mails dieses Bezugswegs, kann es sie also zu einer Abschlussmail zusammenfassen?"""
        return False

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


# (Mail in Du-Form, Seite in Ich-Form). Beide nennen keine bestimmte Stelle als Gegenstand der Zustimmung: Sie gilt
# auch nach einem Wechsel des Bezugswegs, deshalb steht der Name nur als Angabe dabei.
_PRUEFUNG_BEKANNT = (
    "Die Zertifizierungsstelle deiner Firma{ca} prüft dafür per Mail, ob das Postfach dir gehört. Mit deiner Zustimmung "
    "erledigt das der Mailserver in deinem Namen.",
    "Die Zertifizierungsstelle meiner Firma{ca} prüft dafür per Mail, ob das Postfach mir gehört.")
_PRUEFUNG_UNBEKANNT = (
    "Verlangt die Zertifizierungsstelle deiner Firma{ca} dafür eine Bestätigung per Mail, erledigt das mit deiner "
    "Zustimmung der Mailserver in deinem Namen.",
    "Die Zertifizierungsstelle meiner Firma{ca} kann dafür eine Bestätigung per Mail verlangen.")


def pruefung_text(backend: CABackend) -> dict:
    """Wie der Bezugsweg das Postfach prüft. EINE Quelle für die Mail (`pruefung`) und die Seite (`pruefung_ich`)."""
    name = backend.get_kurzname()
    du, ich = (t.format(ca=f" (derzeit {name})" if name else "")
               for t in (_PRUEFUNG_BEKANNT if backend.pruefweg() else _PRUEFUNG_UNBEKANNT))
    return {"pruefung": du, "pruefung_ich": ich, "test": backend.ist_test()}


def anleitung_it() -> str:
    """Unter der Ablauf-Mail, wenn das Gateway selbst bestellt, die Verlängerung aber nicht läuft: Der Postfachinhaber
    hat keine Datei und kann keine besorgen, handeln kann nur die Verwaltung. ⚠️ Deshalb kein Link zum Hochladen."""
    return "<p>Die Verlängerung macht deine IT, sie ist noch nicht gestartet. Leite diese Mail an deine IT weiter.</p>"
