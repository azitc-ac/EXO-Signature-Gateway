"""Das Sitzungs-Cookie ist „Secure“, sobald die Anmeldung über TLS läuft — auch hinter einem Proxy ohne eigenes Zertifikat."""
import pytest

import settings_store
from webui.routen import anmeldung


class _Url:
    def __init__(self, scheme): self.scheme = scheme


class _Anfrage:
    def __init__(self, scheme): self.url = _Url(scheme)


@pytest.fixture
def lage(monkeypatch, tmp_path):
    cert = tmp_path / "cert.pem"
    monkeypatch.setattr(anmeldung.config, "SMTP_TLS_CERT", str(cert))
    werte = {}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, d))
    return cert, werte


def test_ohne_alles_kein_secure(lage):
    assert anmeldung._cookie_secure() is False
    assert anmeldung._cookie_secure(_Anfrage("http")) is False


def test_lokales_zertifikat(lage):
    cert, _ = lage
    cert.write_text("x")
    assert anmeldung._cookie_secure() is True


def test_https_anfrage_hinter_vertrautem_proxy(lage):
    assert anmeldung._cookie_secure(_Anfrage("https")) is True


def test_einstellung_hinter_tls_proxy(lage):
    _, werte = lage
    werte["WEBUI_HINTER_TLS_PROXY"] = True
    assert anmeldung._cookie_secure(_Anfrage("http")) is True
    werte["WEBUI_HINTER_TLS_PROXY"] = "ja"          # nur ein echtes True zählt
    assert anmeldung._cookie_secure(_Anfrage("http")) is False


def test_alle_sitzungscookies_fragen_secure_mit_der_anfrage():
    """Ein Aufruf `_cookie_secure()` ohne Anfrage übersähe den Proxy-Fall — die Stellen übergeben `request`."""
    import re
    from pathlib import Path
    app = Path(__file__).resolve().parent.parent / "app" / "webui" / "routen"
    for datei in ("anmeldung.py", "setup.py"):
        quelle = (app / datei).read_text(encoding="utf-8")
        assert not re.search(r"secure=_cookie_secure\(\)", quelle), datei
