"""Erneuerungsanzeige und Zeitplaner entscheiden gleich (Klicktest 03.12.2026, M6).

Die TLS-Karte versprach „Erneuerung erfolgt automatisch“, obwohl DNS-01 von Hand
eingerichtet war. Jetzt gibt `tls_erneuerung.stand()` die Antwort, und der
Zeitplaner nutzt dieselbe Bedingung. Abgestimmt mit dem Relay.
"""
import asyncio
import datetime

import pytest

import settings_store
import tls_erneuerung


def _cert(lets_encrypt=True, namen=("gw.firma.at",)):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    key = ec.generate_private_key(ec.SECP256R1())
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    aussteller = x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME,
                                               "Let's Encrypt" if lets_encrypt else "Firma CA"),
                            x509.NameAttribute(NameOID.COMMON_NAME, "R11")])
    return (x509.CertificateBuilder()
            .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, namen[0])]))
            .issuer_name(aussteller).public_key(key.public_key()).serial_number(1)
            .not_valid_before(jetzt - datetime.timedelta(days=1))
            .not_valid_after(jetzt + datetime.timedelta(days=60))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(n) for n in namen]), False)
            .sign(key, hashes.SHA256()))


@pytest.fixture
def werte(monkeypatch, tmp_path):
    w = {"LE_DOMAIN": "gw.firma.at", "LE_RENEW_DAYS": 14}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: w.get(k, d))
    monkeypatch.setattr(tls_erneuerung, "LAUF_DATEI", tmp_path / "lauf.json")
    import le_certbot
    monkeypatch.setattr(le_certbot, "verwaltet", lambda: w.get("_certbot", False))
    return w


@pytest.mark.parametrize("einst, le, namen, auto, grund", [
    ({"LE_METHODE": "dns01"}, True, ("gw.firma.at",), False, "DNS-01 von Hand"),
    ({"LE_METHODE": "dns01", "DNS01_PROVIDER": "ionos"}, True, ("gw.firma.at",), True, ""),
    ({"LE_METHODE": "dns01", "DNS01_PROVIDER": "ionos"}, True, ("alt.firma.at",), False, "Namen"),
    ({"LE_METHODE": "dns01", "DNS01_PROVIDER": "ionos", "LE_AUTO_RENEW": False}, True,
     ("gw.firma.at",), False, "ist aus"),
    ({"LE_METHODE": "http01", "_certbot": True}, True, ("gw.firma.at",), True, ""),
    ({"LE_METHODE": "http01", "_certbot": False}, True, ("gw.firma.at",), False, "HTTP-01"),
    ({"LE_METHODE": "dns01", "DNS01_PROVIDER": "ionos"}, False, ("gw.firma.at",), False, "importiert"),
])
def test_stand_je_kombination(werte, einst, le, namen, auto, grund):
    werte.update(einst)
    st = tls_erneuerung.stand(_cert(le, namen))
    assert st["automatisch"] is auto, st
    assert grund in st["grund"], st
    if not auto:
        assert st["tun"] and st["spaetestens"], st


@pytest.mark.parametrize("provider, namen", [("", ("gw.firma.at",)), ("ionos", ("gw.firma.at",)),
                                             ("ionos", ("alt.firma.at",))])
def test_zeitplaner_und_anzeige_stimmen_ueberein(werte, monkeypatch, tmp_path, provider, namen):
    """DNS-01: Der Zeitplaner erneuert genau dann, wenn die Anzeige „automatisch“ sagt."""
    import config
    import scheduler
    import tls_acme_dns
    from cryptography.hazmat.primitives import serialization
    werte.update({"LE_METHODE": "dns01", "DNS01_PROVIDER": provider})
    cert = _cert(True, namen)
    pfad = tmp_path / "c.pem"
    pfad.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    monkeypatch.setattr(config, "SMTP_TLS_CERT", str(pfad))

    async def _auto(*a, **k):
        return {"not_after": "2099-01-01T00:00:00"}
    monkeypatch.setattr(tls_acme_dns, "automatisch", _auto)
    status, _ = scheduler._dns01_erneuern(10)
    assert (status == "renewed") is tls_erneuerung.stand(cert)["automatisch"], status


def test_fehlgeschlagener_lauf_macht_die_anzeige_gelb(werte):
    werte.update({"LE_METHODE": "dns01", "DNS01_PROVIDER": "ionos"})
    tls_erneuerung.lauf_merken("error", "401 Unauthorized vom DNS-Provider")
    st = tls_erneuerung.stand(_cert())
    assert st["automatisch"] and "401" in st["fehler"], st
    tls_erneuerung.lauf_merken("renewed", "01.03.2027")
    assert tls_erneuerung.stand(_cert())["fehler"] == ""
