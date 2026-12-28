"""
Backend A: Assisted Manual Renewal

For CAs where no API access is available (Actalis Free S/MIME, similar).
- Detects expiry, notifies the user with step-by-step renewal instructions
- User obtains new PKCS#12 from the CA portal manually
- User uploads via the Gateway self-service link
- Gateway auto-imports and notifies admin of success/failure
"""
from .base import CABackend
from html import escape as _esc

_ACTALIS_DEFAULT_URL = "https://extrassl.actalis.it/portal/uapub/freeemailcert"


class AssistedManualBackend(CABackend):

    def get_name(self) -> str:
        return "assisted_manual"

    def get_label(self) -> str:
        return "Anderweitig besorgen und hier hochladen"

    def can_auto_renew(self) -> bool:
        return False

    def get_portal_url(self, email: str, user_config: dict) -> str:
        return (user_config.get("portal_url") or "").strip() or _ACTALIS_DEFAULT_URL

    def get_instructions_html(
        self,
        email: str,
        days_left: int,
        expiry_str: str,
        upload_url: str,
        user_config: dict,
    ) -> str:
        from datetime import datetime, timedelta
        from notification import _knopf
        from urllib.parse import urlsplit
        import selfservice
        roh = self.get_portal_url(email, user_config)
        stelle = "bei der Zertifizierungsstelle" + (" <strong>Actalis</strong>" if roh == _ACTALIS_DEFAULT_URL else "")
        portal_url = _esc(roh)
        bis = (datetime.now() + timedelta(days=selfservice.TOKEN_TTL_DAYS)).strftime("%d.%m.%Y")
        return f"""
<p style="margin:16px 0 4px"><strong>So erneuerst du es:</strong></p>
<ol style="line-height:1.6;margin:0 0 0 18px;padding:0">
  <li>Fordere {stelle} ein neues Zertifikat an:
      <a href="{portal_url}" style="color:#0066cc;word-break:break-all">{portal_url}</a></li>
  <li>Gib dort <strong>{_esc(email)}</strong> ein. Du bekommst einen Code per Mail, trag ihn auf der Seite ein.</li>
  <li>Lade die Zertifikatsdatei herunter (.p12 oder .pfx) und notiere das Kennwort, falls eines angezeigt wird.</li>
  <li>Lade die Datei hoch:</li>
</ol>
{_knopf(upload_url, "Zertifikat hochladen")}
<p>Schickt dir deine IT die Zertifikatsdatei, brauchst du nur Schritt 4.</p>
<p>Der Link zum Hochladen führt zu {_esc(urlsplit(upload_url).hostname or "")} und gilt bis {bis}.</p>
"""
