"""DNS-Provider-Katalog in der Oberfläche: der Admin tippt nur, was er selbst eingeben kann.

Die Anmeldung „zertifikat“ für Azure DNS braucht Schlüssel und Zertifikat, die
„Azure DNS einrichten“ erzeugt (azure_dns_app.py). Das PEM ist deshalb nie ein
Eingabefeld, sondern eine Statuszeile (von_einrichtung), und „Speichern“ fasst
es nicht an. Das Geheimnis der App-Anmeldung gehört nur zu „app“.
"""
import tls_acme_dns


def _azure():
    return next(p for p in tls_acme_dns.katalog() if p["name"] == "azure")


def _feld(fid):
    return next(f for f in _azure()["felder"] if f["id"] == fid)


def test_pem_nur_als_statuszeile():
    pem = _feld("DNS01_AZURE_ZERTIFIKAT")
    assert pem["von_einrichtung"] is True and pem["nur_bei_anmeldung"] == "zertifikat"
    assert _feld("DNS01_AZURE_CLIENT_SECRET")["von_einrichtung"] is False


def test_pem_kein_eingabefeld_in_der_vorlage():
    from pathlib import Path
    html = (Path(__file__).resolve().parents[1] / "app/webui/templates/setup.html").read_text(encoding="utf-8")
    schleife = html.split("{% for f in p.felder %}", 1)[1].split("{% endfor %}", 1)[0]
    zweig = schleife.split("{% if f.von_einrichtung %}", 1)[1].split("{% else %}", 1)[0]
    assert "<input" not in zweig and "<textarea" not in zweig, "von der Einrichtung = nie eintippen"


def test_anmeldung_zertifikat_waehlbar_geheimnis_nur_bei_app():
    auth = _feld("DNS01_AZURE_AUTH")
    assert {"app", "zertifikat", "managed"} <= set(auth["auswahl"])
    assert _feld("DNS01_AZURE_CLIENT_SECRET")["nur_bei_anmeldung"] == "app"


def test_pem_bleibt_geheimnis():
    assert "DNS01_AZURE_ZERTIFIKAT" in tls_acme_dns.geheime_felder()
    import settings_store
    assert "DNS01_AZURE_ZERTIFIKAT" in settings_store.SECRET_KEYS
