"""Mails an den Postfachinhaber rund um den Zertifikatsbezug.

Hintergrund: Die Bestätigungsmail der Zertifizierungsstelle trifft beim
Mitarbeiter unerwartet ein, meist englisch, von einem unbekannten Absender,
mit Klickaufforderung und 24-Stunden-Frist — Merkmal für Merkmal das Muster
einer Phishing-Mail. Sie warnt sogar selbst davor, zu bestätigen, wenn man
nichts bestellt hat. Bestellt hat aber der Arbeitgeber.

Ohne Einordnung aus der eigenen Domäne klickt ein geschulter Nutzer zu Recht
nicht — und der Bezug scheitert. Diese Tests halten fest, dass die Einordnung
existiert, das Richtige sagt und abschaltbar ist.
"""
import re

import pytest

import notification


def _abfangen(monkeypatch):
    """`_graph_send` ersetzen und die Aufrufe einsammeln."""
    gesendet = []
    monkeypatch.setattr(notification, "_graph_send",
                        lambda to, subject, html, *a, **k: gesendet.append(
                            {"to": to, "subject": subject, "html": html}) or True)
    monkeypatch.setattr(notification, "_should_notify", lambda *_: True)
    # _html_wrap() liest GATEWAY_NAME; settings_store wuerde dafuer /app/data
    # anlegen wollen. NIEMALS gegen das echte Datenverzeichnis testen —
    # siehe conftest.
    monkeypatch.setattr(notification.settings_store, "get", lambda *a, **k: "")
    return gesendet


def test_vorab_hinweis_geht_an_den_postfachinhaber(monkeypatch):
    g = _abfangen(monkeypatch)
    notification.send_user_cert_verification_pending("erika@example.org", "Certum")
    assert len(g) == 1
    assert g[0]["to"] == "erika@example.org"        # NICHT an die Administration


def test_vorab_hinweis_verspricht_nur_was_kommt(monkeypatch):
    """Fasst das Gateway die Mails zusammen, sieht der Inhaber sie nicht einzeln — sonst muss er gewarnt sein."""
    g = _abfangen(monkeypatch)
    notification.send_user_cert_verification_pending("erika@example.org", "Certum")
    notification.send_user_cert_verification_pending("erika@example.org", "Certum", abschlussmail=True)
    einzeln, gesammelt = g[0]["html"], g[1]["html"]
    assert "Certum" in einzeln and "Klick in diesen Mails nichts an und installiere nichts" in einzeln
    assert "gesammelt in einer Abschlussmail" in gesammelt and "Klick" not in gesammelt


def test_fertigmeldung_entwertet_die_installationsaufforderung(monkeypatch):
    """Die Ausstellungsmail der CA laedt zum Installieren ein — hier haelt der
    Server den Schluessel. Ohne Gegenrede landet der Nutzer in einer Sackgasse."""
    g = _abfangen(monkeypatch)
    notification.send_user_cert_ready("erika@example.org", "Certum")
    h = g[0]["html"]
    assert g[0]["to"] == "erika@example.org"
    assert "In Outlook ist nichts einzustellen, auch wenn dich eine Mail von <strong>Certum</strong> dazu auffordert" in " ".join(h.split())


def test_ca_name_wird_maskiert(monkeypatch):
    """Der Anbietername stammt aus dem Hub-Katalog, also von aussen."""
    g = _abfangen(monkeypatch)
    notification.send_user_cert_verification_pending("e@x.example", '<script>alert(1)</script>')
    assert "<script>" not in g[0]["html"]
    assert "&lt;script&gt;" in g[0]["html"]


def test_abschaltbar(monkeypatch):
    """Wer seine Mitarbeiter nicht anschreiben lassen will, muss das koennen."""
    gesendet = []
    monkeypatch.setattr(notification, "_graph_send",
                        lambda *a, **k: gesendet.append(a) or True)
    monkeypatch.setattr(notification, "_should_notify",
                        lambda schluessel: schluessel != "NOTIFY_USER_CERT")
    assert notification.send_user_cert_verification_pending("e@x.example", "Certum") is False
    assert notification.send_user_cert_ready("e@x.example", "Certum") is False
    assert gesendet == []


def test_unbekannter_anbieter_steht_nie_als_kennung_in_der_mail(monkeypatch):
    """Fehlt der Anbieter im Katalog, liest der Mitarbeiter eine allgemeine Bezeichnung, keine interne Kennung."""
    import aussenadresse
    import einwilligung
    import hub_catalog
    import hub_orders
    monkeypatch.setattr(hub_catalog, "get", lambda pid: None)
    monkeypatch.setattr(einwilligung, "anfrage_erstellen", lambda *a, **k: "t")
    monkeypatch.setattr(aussenadresse, "basis", lambda: "https://gw.example")
    g = _abfangen(monkeypatch)
    assert hub_orders._anbieter_label("firma_test") == ""
    einwilligung.anfrage_senden("e@x.example", "hub:firma_test", erneut=True)
    notification.send_user_cert_ready("e@x.example", hub_orders._ca_name("firma_test"))
    assert len(g) == 2
    for m in g:
        assert "firma_test" not in m["html"] + m["subject"]
    assert "Zertifizierungsstelle deiner Firma dafür" in g[0]["html"] and "unserer Zertifizierungsstelle" in g[1]["html"]


def test_bekannter_anbieter_steht_mit_namen_in_der_mail(monkeypatch):
    import hub_catalog
    import hub_orders
    monkeypatch.setattr(hub_catalog, "get", lambda pid: {"id": pid, "label": "Muster-Zertifikate", "umgebung": "prod"})
    assert hub_orders._anbieter_label("firma") == "Muster-Zertifikate"


def test_erfolgsmail_traegt_die_originale_als_anhang(monkeypatch):
    """Die Erfolgsmail ersetzt die Mails der Zertifizierungsstelle; ohne den
    Anhang gingen die Originale beim Entfernen aus dem Posteingang verloren."""
    gesendet = []
    monkeypatch.setattr(notification, "_graph_send",
                        lambda to, subject, html, *a, **k: gesendet.append(
                            {"to": to, "html": html, "anhang": k.get("attachments")}) or True)
    monkeypatch.setattr(notification, "_should_notify", lambda *_: True)
    monkeypatch.setattr(notification.settings_store, "get", lambda *a, **k: "")
    anhang = [{"name": "1-Mail.eml", "type": "message/rfc822", "data": "QQ=="}]
    assert notification.send_user_cert_ready("e@x.example", "<b>Certum</b>", anhang) is True
    assert gesendet[0]["anhang"] == anhang
    assert "Klick darin nichts an" in gesendet[0]["html"] and "Die Mail der Zertifizierungsstelle" in gesendet[0]["html"]
    assert "<b>Certum</b>" not in gesendet[0]["html"]          # maskiert


def test_erfolgsmail_abgeschaltet_sendet_nichts(monkeypatch):
    """Aus heißt: nichts gesendet — und damit nichts gelöscht (ca_mails löscht erst nach True)."""
    gesendet = []
    monkeypatch.setattr(notification, "_graph_send", lambda *a, **k: gesendet.append(a) or True)
    monkeypatch.setattr(notification, "_should_notify", lambda s: s != "NOTIFY_USER_CERT")
    assert notification.send_user_cert_ready("e@x.example", "Certum", [{"name": "a"}]) is False
    assert gesendet == []


def test_erfolgsmail_sagt_dass_das_zertifikat_da_ist(monkeypatch):
    g = _abfangen(monkeypatch)
    notification.send_user_cert_ready("e@x.example", "Stelle", [{"name": "1.eml", "type": "x", "data": ""}] * 2)
    assert "werden ab sofort auf dem Mailserver digital signiert" in g[0]["html"] and "hängen zur Information an" in g[0]["html"]
    notification.send_user_cert_ready("e@x.example", "", [{"name": "1.eml", "type": "x", "data": ""}])
    assert "Die Mail der Zertifizierungsstelle dazu hängt" in re.sub("<[^>]+>", "", g[1]["html"]), "ohne Namen kein Doppel „Zertifizierungsstelle unserer …“"
    notification.send_user_cert_ready("e@x.example", "Stelle")
    assert "anhäng" not in g[2]["html"] and "hängt" not in g[2]["html"] and "auffordert" in g[2]["html"]
