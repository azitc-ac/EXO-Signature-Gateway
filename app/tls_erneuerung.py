"""Wird das TLS-Zertifikat automatisch erneuert? EINE Antwort für Anzeige und Zeitplaner.

Anlass (Klicktest 03.12.2026): Die TLS-Karte versprach „Die Erneuerung erfolgt
automatisch“, während auf derselben Karte „DNS-01 von Hand: jedes Mal
wiederholen“ stand. Die Anzeige wusste nicht, was der Zeitplaner tut. Jetzt
entscheidet `stand()`; der Zeitplaner (`scheduler._dns01_erneuern`) fragt
`dns01_hindernis()` aus diesem Modul, und jeder Erneuerungsversuch wird mit
`lauf_merken()` festgehalten — ein fehlgeschlagener Lauf färbt die Anzeige gelb,
auch wenn der Weg grundsätzlich automatisch ist (sonst wäre der grüne Kasten bei
einem ungültigen Provider-Schlüssel eine Falschaussage).

Gründe und Texte sind mit dem SMTP-Relay abgestimmt (gleiche Funktion dort).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

import config
import settings_store

log = logging.getLogger(__name__)

LAUF_DATEI = Path(config.DATA_DIR) / "tls_erneuerung.json"


def _tage() -> int:
    return int(settings_store.get("LE_RENEW_DAYS") or 14)


def _lets_encrypt(cert) -> bool:
    return "Let's Encrypt" in cert.issuer.rfc4514_string()


def dns01_hindernis(cert) -> str:
    """Warum DNS-01 dieses Zertifikat NICHT selbst erneuert — "" wenn es geht.
    Dieselbe Bedingung wie bisher in scheduler._dns01_erneuern."""
    from cryptography import x509
    import tls_acme_dns
    if not (settings_store.get("DNS01_PROVIDER") or "").strip():
        return "von_hand"
    try:
        namen = tls_acme_dns.namen_aus(settings_store.get("LE_DOMAIN")
                                       or settings_store.get("PUBLIC_HOSTNAME") or "")
    except ValueError:
        namen = []
    if not _lets_encrypt(cert):
        return "importiert"
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        vorhanden = {n.lower() for n in san.get_values_for_type(x509.DNSName)}
    except Exception:                                         # noqa: BLE001
        vorhanden = set()
    if not namen or not set(namen) <= vorhanden:
        return "namen"
    return ""


def letzter_lauf() -> dict:
    try:
        return json.loads(LAUF_DATEI.read_text(encoding="utf-8"))
    except Exception:                                         # noqa: BLE001
        return {}


def lauf_merken(status: str, info: str) -> None:
    """Ergebnis eines Erneuerungsversuchs des Zeitplaners festhalten."""
    import secure_io
    eintrag = {"zeit": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "ok": status in ("renewed", "unchanged"), "status": status,
               "fehler": "" if status in ("renewed", "unchanged") else (info or status)[:300]}
    try:
        secure_io.write_secret_json(LAUF_DATEI, eintrag)
    except Exception as exc:                                  # noqa: BLE001
        log.warning("tls_erneuerung: Lauf nicht gespeichert: %s", exc)


def stand(cert=None) -> dict | None:
    """{"automatisch": bool, "grund": str, "tun": str, "ablauf": "TT.MM.JJJJ",
    "spaetestens": "TT.MM.JJJJ", "tage": N, "fehler": str} — None ohne Zertifikat.

    `automatisch` heißt: Der Zeitplaner erneuert dieses Zertifikat N Tage vor
    Ablauf ohne Zutun. `fehler`: der letzte Versuch scheiterte (dann ist
    `automatisch` trotzdem True, die Anzeige aber gelb)."""
    from cryptography import x509
    if cert is None:
        pfad = Path(config.SMTP_TLS_CERT)
        if not pfad.exists():
            return None
        try:
            cert = x509.load_pem_x509_certificate(pfad.read_bytes())
        except Exception:                                     # noqa: BLE001
            return None
    from smime_store import _get_expiry
    ablauf = _get_expiry(cert)
    n = _tage()
    erg = {"automatisch": False, "grund": "", "tun": "", "tage": n, "fehler": "",
           "ablauf": ablauf.strftime("%d.%m.%Y"),
           "spaetestens": (ablauf - timedelta(days=n)).strftime("%d.%m.%Y")}
    bis = erg["spaetestens"]
    if not _lets_encrypt(cert):
        erg.update(grund="importiertes Zertifikat",
                   tun=f"Vor dem {erg['ablauf']} ein neues Zertifikat importieren.")
        return erg
    if settings_store.get("LE_AUTO_RENEW") is False:
        erg.update(grund="„Automatisch erneuern“ ist aus",
                   tun=f"Einschalten oder bis {bis} von Hand erneuern.")
        return erg
    if (settings_store.get("LE_METHODE") or "http01") == "dns01":
        hindernis = dns01_hindernis(cert)
        if hindernis == "von_hand":
            erg.update(grund="DNS-01 von Hand",
                       tun=f"DNS-Provider eintragen oder bis {bis} von Hand erneuern.")
            return erg
        if hindernis == "namen":
            erg.update(grund="das Zertifikat trägt nicht alle eingetragenen Namen",
                       tun=f"Neu ausstellen, sonst bis {bis} von Hand erneuern.")
            return erg
    else:
        import le_certbot
        if not le_certbot.verwaltet():
            erg.update(grund="das Zertifikat wurde nicht über HTTP-01 ausgestellt",
                       tun=f"Über HTTP-01 neu ausstellen, einen DNS-Provider eintragen oder bis {bis} von Hand erneuern.")
            return erg
    erg["automatisch"] = True
    lauf = letzter_lauf()
    if lauf and not lauf.get("ok"):
        erg["fehler"] = lauf.get("fehler") or lauf.get("status") or "unbekannt"
    return erg
