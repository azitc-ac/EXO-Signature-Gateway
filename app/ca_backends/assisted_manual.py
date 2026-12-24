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
        return "Selbst besorgen und hochladen"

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
        portal_url = _esc(self.get_portal_url(email, user_config))
        upload_url = _esc(upload_url)
        return f"""
<ol style="line-height:2.2;margin:0 0 0 18px;padding:0">
  <li>Öffne die Seite, auf der es die neue Datei gibt:<br>
      <a href="{portal_url}" style="color:#0066cc">{portal_url}</a></li>
  <li>Gib dort <strong>{_esc(email)}</strong> ein. Du bekommst einen Code per Mail, den trägst du ein.</li>
  <li>Lade die Datei herunter. Ihr Name endet auf <code>.p12</code> oder <code>.pfx</code>.</li>
  <li>Lade sie hier hoch, fertig:<br>
      <a href="{upload_url}" style="color:#0066cc;font-weight:700;word-break:break-all">{upload_url}</a></li>
</ol>
<p style="color:#888;font-size:12px;margin-top:12px">
  Der Link zum Hochladen gilt 30 Tage. Geht er nicht mehr, frag deine IT nach einem neuen.
</p>
"""
