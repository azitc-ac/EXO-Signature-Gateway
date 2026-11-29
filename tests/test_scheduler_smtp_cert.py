"""Das separate SMTP-Listener-Zert fällt unter die Ablaufkontrolle.

Audit-Fund ④: Der Listener serviert ein hinterlegtes separates Zert bevorzugt, es
hat aber keinen Auto-Renew, und Scheduler/Health prüften nur das gemeinsame Zert
→ ein separates lief STILL ab. `_check_smtp_cert` alarmiert jetzt bei nahendem
Ablauf. Der Test schlägt fehl, wenn die Prüfung wieder entfällt.
"""
import datetime

import pytest

import scheduler
import smtp_cert


def _cert_pem(days: int) -> bytes:
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "mail.example")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=days))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("mail.example")]), False)
            .sign(key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.PEM)


@pytest.fixture
def umgebung(monkeypatch):
    alerts = []
    import notification
    monkeypatch.setattr(notification, "send_le_expiry_alert",
                        lambda domain, days, expiry, *, zu_tun: alerts.append((domain, days, zu_tun)))
    monkeypatch.setattr(scheduler.settings_store, "get",
                        lambda k, *a, **kw: {"LE_RENEW_DAYS": 14}.get(k))
    return alerts


def test_alarm_wenn_separates_zert_bald_ablaeuft(umgebung, monkeypatch, tmp_path):
    cf = tmp_path / "cert.pem"
    cf.write_bytes(_cert_pem(days=5))
    monkeypatch.setattr(smtp_cert, "aktiv", lambda: True)
    monkeypatch.setattr(smtp_cert, "CERT", cf)
    monkeypatch.setattr(smtp_cert, "info",
                        lambda: {"san": ["mail.example"], "subject": "CN=mail.example"})
    scheduler._check_smtp_cert()
    assert umgebung, "Ablauf-Alarm fürs separate SMTP-Zert erwartet"
    assert umgebung[0][0] == "mail.example" and umgebung[0][1] <= 5
    import notification
    assert umgebung[0][2] == notification.ZU_TUN_SMTP_SEPARAT, \
        "separates Zert: hochladen unter Erweitert, nicht „Let's Encrypt erneuern“"


def test_alarmtext_gemeinsames_zert_nach_herkunft(monkeypatch, tmp_path):
    """Importiert (hier selbstsigniert) → neu importieren; Let's Encrypt → erneuern."""
    import config
    import notification
    cf = tmp_path / "cert.pem"
    cf.write_bytes(_cert_pem(days=5))
    monkeypatch.setattr(config, "SMTP_TLS_CERT", str(cf))
    assert scheduler._zu_tun_gemeinsam() == notification.ZU_TUN_IMPORTIERT
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    k = ec.generate_private_key(ec.SECP256R1())
    jetzt = datetime.datetime.now(datetime.timezone.utc)
    le = (x509.CertificateBuilder()
          .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "gw.example")]))
          .issuer_name(x509.Name([x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Let's Encrypt"),
                                  x509.NameAttribute(NameOID.COMMON_NAME, "E9")]))
          .public_key(k.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(jetzt - datetime.timedelta(days=1))
          .not_valid_after(jetzt + datetime.timedelta(days=5)).sign(k, hashes.SHA256()))
    cf.write_bytes(le.public_bytes(serialization.Encoding.PEM))
    assert scheduler._zu_tun_gemeinsam() == notification.ZU_TUN_LETS_ENCRYPT


def test_alarmmail_traegt_den_text_der_herkunft(monkeypatch):
    import notification
    gesendet = []
    monkeypatch.setattr(notification, "_should_notify", lambda k: True)
    monkeypatch.setattr(notification, "_get_notify_to", lambda: "it@example.com")
    monkeypatch.setattr(notification, "_graph_send", lambda to, betreff, html: gesendet.append(html) or True)
    notification.send_le_expiry_alert("*.example.net", 5, "10.12.2026",
                                      zu_tun=notification.ZU_TUN_SMTP_SEPARAT)
    assert "SMTP-Zertifikat (separat)" in gesendet[0]
    assert "Let&#x27;s Encrypt erneuern" not in gesendet[0] and "Let's Encrypt erneuern" not in gesendet[0]


def test_kein_alarm_ohne_separates_zert(umgebung, monkeypatch):
    monkeypatch.setattr(smtp_cert, "aktiv", lambda: False)
    scheduler._check_smtp_cert()
    assert not umgebung


def test_tls_days_left_leitet_domain_aus_cert_ab(monkeypatch, tmp_path):
    """Leere LE_DOMAIN darf Auto-Renew + Ablauf-Alarm NICHT still abschalten:
    _tls_days_left liefert dann die Domain aus dem Zertifikat (CN). Sonst kehrt
    _check_tls_cert bei „or not domain" vorzeitig um — genau so lief das
    certbot-verwaltete Gateway-Zert mit leerer LE_DOMAIN unbemerkt ab."""
    import config
    cf = tmp_path / "cert.pem"
    cf.write_bytes(_cert_pem(days=5))
    monkeypatch.setattr(config, "SMTP_TLS_CERT", str(cf))
    monkeypatch.setattr(scheduler.settings_store, "get",
                        lambda k, *a, **kw: {"LE_DOMAIN": ""}.get(k, None))
    res = scheduler._tls_days_left()
    assert res is not None
    days, expiry, domain = res
    assert domain == "mail.example", f"Domain nicht aus CN abgeleitet: {domain!r}"


def test_tls_days_left_bevorzugt_le_domain(monkeypatch, tmp_path):
    """Ist LE_DOMAIN gesetzt, gilt sie (nicht der CN)."""
    import config
    cf = tmp_path / "cert.pem"
    cf.write_bytes(_cert_pem(days=5))
    monkeypatch.setattr(config, "SMTP_TLS_CERT", str(cf))
    monkeypatch.setattr(scheduler.settings_store, "get",
                        lambda k, *a, **kw: {"LE_DOMAIN": "gesetzt.example"}.get(k, None))
    _, _, domain = scheduler._tls_days_left()
    assert domain == "gesetzt.example"


def test_kein_alarm_wenn_noch_lange_gueltig(umgebung, monkeypatch, tmp_path):
    cf = tmp_path / "cert.pem"
    cf.write_bytes(_cert_pem(days=200))
    monkeypatch.setattr(smtp_cert, "aktiv", lambda: True)
    monkeypatch.setattr(smtp_cert, "CERT", cf)
    monkeypatch.setattr(smtp_cert, "info", lambda: {"san": ["mail.example"]})
    scheduler._check_smtp_cert()
    assert not umgebung
