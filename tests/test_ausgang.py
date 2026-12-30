"""Abrufe von Adressen aus fremden Zertifikaten: nur ins öffentliche Internet, jede Weiterleitung neu geprüft."""
import http.server
import re
import threading
from pathlib import Path

import httpx
import pytest

import ausgang

APP = Path(__file__).resolve().parent.parent / "app"


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "127.8.8.8", "0.0.0.0", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "168.63.129.16",
    "100.64.0.1", "224.0.0.1", "255.255.255.255", "240.0.0.1", "198.18.0.1", "::1", "::", "fe80::1", "fe80::1%eth0",
    "fd00:ec2::254", "ff02::1", "::ffff:127.0.0.1", "::ffff:10.0.0.1", "::ffff:169.254.169.254", "64:ff9b::a9fe:a9fe",
    "2002:7f00:1::", "2002:a00:1::"])
def test_interne_adressen_sind_nicht_oeffentlich(ip):
    assert not ausgang.oeffentlich(ip)


@pytest.mark.parametrize("ip", ["8.8.8.8", "93.184.216.34", "2606:4700::1111", "::ffff:8.8.8.8", "64:ff9b::808:808"])
def test_oeffentliche_adressen(ip):
    assert ausgang.oeffentlich(ip)


class _Bedienung(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.gesehen.append((self.path, self.headers["Host"]))
        weiter = self.server.weiter.get(self.path)
        if weiter:
            self.send_response(302)
            self.send_header("Location", weiter)
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"x" * 1000)

    def log_message(self, *a):
        pass


@pytest.fixture
def netz(monkeypatch):
    """Ein echter Server auf 127.0.0.1; 93.184.216.34 steht für „öffentlich“ und wird beim Verbinden dorthin gelenkt."""
    s = http.server.HTTPServer(("127.0.0.1", 0), _Bedienung)
    s.gesehen, s.weiter, s.namen, s.verbunden = [], {}, {"ca.example": ["93.184.216.34"]}, []
    threading.Thread(target=s.serve_forever, daemon=True).start()
    monkeypatch.setattr(ausgang, "_aufloesen", lambda host, port: s.namen.get(host, [host]))
    echt = httpx.HTTPTransport.handle_request

    def lenken(self, anfrage):
        s.verbunden.append(anfrage.url.host)
        if anfrage.url.host == "93.184.216.35":
            raise httpx.ConnectError("nicht erreichbar", request=anfrage)
        anfrage.url = anfrage.url.copy_with(host="127.0.0.1", port=s.server_port, scheme="http")
        return echt(self, anfrage)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", lenken)
    yield s
    s.shutdown()
    s.server_close()


def test_holt_ueber_die_gepruefte_adresse_mit_dem_namen_im_kopf(netz):
    assert ausgang.holen("http://ca.example/a.crl", hoechstens=5000) == b"x" * 1000
    assert netz.verbunden == ["93.184.216.34"] and netz.gesehen == [("/a.crl", "ca.example")]


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/x", "http://169.254.169.254/latest", "http://[::1]/x", "http://intern.example/x",
    "http://gemischt.example/x", "ftp://ca.example/x", "file:///tmp/x", "http://ca.example:8080/x", "https://ca.example:80/x",
    "http://u:p@ca.example/x"])
def test_gesperrte_ziele_werden_nicht_angefasst(netz, url):
    netz.namen.update({"intern.example": ["10.0.0.5"], "gemischt.example": ["93.184.216.34", "10.0.0.5"]})
    with pytest.raises(ausgang.Gesperrt):
        ausgang.holen(url, hoechstens=5000)
    assert netz.verbunden == []


@pytest.mark.parametrize("ziel", ["http://127.0.0.1/geheim", "http://intern.example/geheim", "//169.254.169.254/x",
                                  "ftp://ca.example/x", "http://ca.example:9000/x"])
def test_weiterleitung_wird_neu_geprueft(netz, ziel):
    netz.namen["intern.example"] = ["192.168.0.7"]
    netz.weiter["/a"] = ziel
    with pytest.raises(ausgang.Gesperrt):
        ausgang.holen("http://ca.example/a", hoechstens=5000)
    assert netz.verbunden == ["93.184.216.34"]


def test_weiterleitungen_oeffentlich_und_begrenzt(netz):
    netz.weiter["/a"] = "/b"                                  # relativ: bezieht sich auf den Namen, nicht auf die IP
    assert ausgang.holen("http://ca.example/a", hoechstens=5000)
    assert netz.gesehen[-1] == ("/b", "ca.example")
    netz.weiter["/b"] = "/a"
    with pytest.raises(ausgang.Gesperrt):
        ausgang.holen("http://ca.example/a", hoechstens=5000)


def test_name_wird_je_schritt_nur_einmal_aufgeloest(netz, monkeypatch):
    """Zwischen Prüfung und Verbindung darf der Name nicht noch einmal aufgelöst werden."""
    antworten = [["93.184.216.34"], ["127.0.0.1"]]
    monkeypatch.setattr(ausgang, "_aufloesen", lambda h, p: antworten.pop(0))
    ausgang.holen("http://ca.example/a", hoechstens=5000)
    assert netz.verbunden == ["93.184.216.34"] and len(antworten) == 1


def test_naechste_adresse_wenn_die_erste_nicht_antwortet(netz):
    netz.namen["ca.example"] = ["93.184.216.35", "93.184.216.34"]
    assert ausgang.holen("http://ca.example/a", hoechstens=5000)
    netz.namen["ca.example"] = ["93.184.216.35"]
    with pytest.raises(httpx.ConnectError):
        ausgang.holen("http://ca.example/a", hoechstens=5000)


def test_grenzen(netz):
    with pytest.raises(ausgang.ZuGross):
        ausgang.holen("http://ca.example/a", hoechstens=999)
    with pytest.raises(ausgang.ZuLangsam):
        ausgang.holen("http://ca.example/a", hoechstens=5000, gesamt=-1)


def test_tls_prueft_den_namen_nicht_die_ip(monkeypatch):
    gesehen = []

    def merken(self, anfrage):
        gesehen.append((anfrage.url.host, anfrage.extensions.get("sni_hostname"), anfrage.headers["Host"]))
        return httpx.Response(200, content=b"ok")
    monkeypatch.setattr(ausgang, "_aufloesen", lambda h, p: ["93.184.216.34"])
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", merken)
    assert ausgang.holen("https://ca.example/a", hoechstens=10) == b"ok"
    assert gesehen == [("93.184.216.34", "ca.example", "ca.example")]


def _zertifikat(url):
    import datetime as dt

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import AuthorityInformationAccessOID as AIA
    from cryptography.x509.oid import NameOID
    k = ec.generate_private_key(ec.SECP256R1())
    inhaber = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test")])
    aussteller = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Andere CA")])
    jetzt = dt.datetime.now(dt.timezone.utc)
    ort = x509.UniformResourceIdentifier(url)
    return (x509.CertificateBuilder().subject_name(inhaber).issuer_name(aussteller).public_key(k.public_key()).serial_number(5)
            .not_valid_before(jetzt).not_valid_after(jetzt + dt.timedelta(days=9))
            .add_extension(x509.AuthorityInformationAccess([x509.AccessDescription(AIA.CA_ISSUERS, ort)]), False)
            .add_extension(x509.CRLDistributionPoints([x509.DistributionPoint([ort], None, None, None)]), False)
            .sign(k, hashes.SHA256()))


def test_alle_wege_aus_zertifikaten_sind_gesperrt(netz):
    """Sperrliste, Aussteller, Signaturkette und TLS-Kette mit einer internen Adresse: keine einzige Verbindung."""
    from cryptography.hazmat.primitives.serialization import Encoding

    import crl_check
    import smime_store
    import smtp_cert
    for c in (_zertifikat(f"http://127.0.0.1:{netz.server_port}/x"), _zertifikat("http://10.0.0.8/x")):
        assert crl_check._abrufen(crl_check.crl_adressen(c)[0]) is None
        assert crl_check.ausstellerzertifikat(c) is None
        assert smime_store._aia_laden(c, 2) is None
        assert smtp_cert._mit_kette(c.public_bytes(Encoding.PEM)).count(b"BEGIN CERT") == 1
    assert netz.verbunden == [] and netz.gesehen == []


def test_kein_abruf_aus_zertifikaten_am_waechter_vorbei():
    """Wer Adressen aus Zertifikaten liest, ruft sie nur über `ausgang` ab; Weiterleitungen folgt nur eine feste Quelle."""
    for p in APP.rglob("*.py"):
        text = p.read_text(encoding="utf-8")
        if p.name != "ausgang.py" and re.search(r"CA_ISSUERS|CRLDistributionPoints|\.OCSP\b", text):
            assert not re.search(r"httpx\.(get|Client|stream|AsyncClient)|urlopen|requests\.get", text), p.name
            assert "ausgang.holen(" in text, p.name
        if "follow_redirects=True" in text:
            # sicherung_ziele: OneDrive leitet das Herunterladen der eigenen Datei auf Microsofts Speicher um; der Inhalt ist
            # verschlüsselt und wird geprüft.
            assert p.name in ("trust_store.py", "sicherung_ziele.py"), f"{p.name}: Weiterleitungen ungeprüft"
