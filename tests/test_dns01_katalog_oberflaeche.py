"""DNS-Provider-Katalog in der Oberfläche: nur, was der Admin selbst eingeben kann.

Die Anmeldung „zertifikat“ für Azure DNS braucht Schlüssel und Zertifikat, die
eine Einrichtung erzeugt. Die Oberfläche des Gateways bietet diese Einrichtung
nicht an; ohne sie wäre die Auswahl eine Sackgasse und das PEM-Feld ein
Passwortfeld, das niemand sinnvoll füllt. Die Einstellung bleibt deklariert und
als Geheimnis maskiert.
"""
import tls_acme_dns


def _azure():
    return next(p for p in tls_acme_dns.katalog() if p["name"] == "azure")


def test_pem_feld_erscheint_nicht():
    ids = {f["id"] for f in _azure()["felder"]}
    assert "DNS01_AZURE_ZERTIFIKAT" not in ids
    assert "DNS01_AZURE_CLIENT_SECRET" in ids


def test_anmeldung_zertifikat_nicht_waehlbar():
    auth = next(f for f in _azure()["felder"] if f["id"] == "DNS01_AZURE_AUTH")
    assert "zertifikat" not in auth["auswahl"] and "zertifikat" not in auth["hinweis"]
    assert {"app", "managed"} <= set(auth["auswahl"])


def test_pem_bleibt_geheimnis():
    assert "DNS01_AZURE_ZERTIFIKAT" in tls_acme_dns.geheime_felder()
    import settings_store
    assert "DNS01_AZURE_ZERTIFIKAT" in settings_store.SECRET_KEYS
