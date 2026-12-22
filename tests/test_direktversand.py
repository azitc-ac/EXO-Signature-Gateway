"""Direktversand über den eigenen Postfix — Konfiguration, Routing, DKIM.

Was hier gesichert wird (jeder Test schlägt fehl, wenn man den Fehler zurückbaut):
- Ausgeschaltet lässt Postfix NICHTS hinaus, auch nicht bei kaputter Einstellung.
- Zum Smarthost immer verschlüsselt; per MX opportunistisch.
- Keine Einstellung lässt sich über einen Zeilenumbruch einschleusen.
- Ohne bestandenen Port-25-Test lässt sich der MX-Modus nicht einschalten.
- Nur Empfänger AUSSERHALB der Tenant-Domänen gehen an `direkt`, und bei
  unbekannten Tenant-Domänen niemand.
- Die DKIM-Signatur verifiziert gegen den eigenen öffentlichen Schlüssel und
  bricht bei verändertem Rumpf; ohne Schlüssel bleibt die Mail unverändert.
- Postfix wandelt den Rumpf nicht um (sonst bräche DKIM).
- Exchange-interne Kopfzeilen verlassen das Haus nicht.
"""
import base64
import os
import stat
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))

import config  # noqa: E402
import direktversand  # noqa: E402
import dkim_signatur  # noqa: E402
import domain_routing  # noqa: E402


@pytest.fixture
def werte(monkeypatch, tmp_path):
    w = {"DIREKT_ENABLED": False, "DIREKT_MODUS": "mx", "DKIM_DOMAINS": {},
         "RELAY_TARGETS": {}, "DOMAIN_ROUTES": {}, "TENANT_ROUTES": {},
         "EXTERN_ROUTE": "", "TENANT_DOMAIN": "contoso.onmicrosoft.com"}
    import settings_store
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: w.get(k))
    monkeypatch.setattr(settings_store, "update", lambda d: w.update(d))
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    import exo_mailboxes
    monkeypatch.setattr(exo_mailboxes, "known_addresses",
                        lambda: w.get("_adressen", {"anna@contoso.de"}))
    return w


def _e(**kw):
    e = {"aktiv": True, "modus": "mx", "smarthost": "", "smarthost_port": 587,
         "smarthost_user": ""}
    e.update(kw)
    return e


def _wert(zeilen, schluessel):
    treffer = [z.split(" = ", 1)[1] if " = " in z else ""
               for z in zeilen if z.split(" =", 1)[0] == schluessel]
    assert len(treffer) == 1, (schluessel, treffer)
    return treffer[0]


# ── Postfix-Konfiguration ───────────────────────────────────────────────────

def test_ausgeschaltet_laesst_nichts_hinaus():
    z = direktversand.postconf_zeilen(_e(aktiv=False), "mail.contoso.de")
    assert _wert(z, "default_transport").startswith("error:")


def test_mx_opportunistisch_ohne_relayhost():
    z = direktversand.postconf_zeilen(_e(), "mail.contoso.de")
    assert _wert(z, "default_transport") == "smtp"
    assert _wert(z, "relayhost") == ""
    assert _wert(z, "smtp_tls_security_level") == "may"


def test_smarthost_immer_verschluesselt():
    z = direktversand.postconf_zeilen(
        _e(modus="smarthost", smarthost="smtp.example.net", smarthost_port=2525,
           smarthost_user="u"), "mail.contoso.de")
    assert _wert(z, "relayhost") == "[smtp.example.net]:2525"
    assert _wert(z, "smtp_tls_security_level") == "encrypt"
    assert _wert(z, "smtp_sasl_auth_enable") == "yes"


def test_smarthost_ohne_host_laesst_nichts_hinaus():
    z = direktversand.postconf_zeilen(_e(modus="smarthost", smarthost=""), "x.example")
    assert _wert(z, "default_transport").startswith("error:")


@pytest.mark.parametrize("e", [_e(), _e(aktiv=False),
                               _e(modus="smarthost", smarthost="smtp.example.net")])
def test_keine_mime_umwandlung(e):
    # Sonst wandelt Postfix 8bit nach der Signatur um, und DKIM bricht.
    z = direktversand.postconf_zeilen(e, "mail.contoso.de")
    assert _wert(z, "disable_mime_output_conversion") == "yes"


def test_helo_einschleusen_unmoeglich():
    z = direktversand.postconf_zeilen(_e(), "mail.x.example\nrelayhost = [evil]:25")
    assert all("\n" not in zeile for zeile in z)
    assert _wert(z, "myhostname") == "localhost.localdomain"
    assert _wert(z, "relayhost") == ""


def test_sasl_ohne_zeilenumbruch():
    e = _e(modus="smarthost", smarthost="smtp.example.net", smarthost_user="u")
    assert direktversand.sasl_zeile(e, "geheim") == "[smtp.example.net]:587 u:geheim\n"
    with pytest.raises(ValueError):
        direktversand.sasl_zeile(e, "a\n[x]:25 y:z")


def test_schreiben_mit_rechten_600(werte):
    werte.update(DIREKT_ENABLED=True, DIREKT_MODUS="smarthost",
                 DIREKT_SMARTHOST="smtp.example.net", DIREKT_SMARTHOST_USER="u",
                 DIREKT_SMARTHOST_PW="geheim", DIREKT_HELO="mail.contoso.de")
    direktversand.schreiben()
    d = Path(config.DATA_DIR) / "mta"
    for name in ("postconf.cf", "sasl_passwd"):
        modus = stat.S_IMODE(os.stat(d / name).st_mode)
        assert modus == 0o600, (name, oct(modus))
    assert "relayhost = [smtp.example.net]:587" in (d / "postconf.cf").read_text()
    assert "u:geheim" in (d / "sasl_passwd").read_text()


def test_mx_einschalten_braucht_port25(werte, monkeypatch):
    monkeypatch.setattr(direktversand, "port25_test",
                        lambda **kw: {"ok": False, "error": "gesperrt"})
    with pytest.raises(ValueError, match="Port 25"):
        direktversand.speichern({"aktiv": True, "modus": "mx"})
    assert werte["DIREKT_ENABLED"] is False, "darf ohne Test nicht einschalten"


def test_smarthost_einschalten_ohne_port25(werte, monkeypatch):
    monkeypatch.setattr(direktversand, "port25_test",
                        lambda **kw: pytest.fail("Smarthost braucht keinen Port-25-Test"))
    direktversand.speichern({"aktiv": True, "modus": "smarthost",
                             "smarthost": "smtp.example.net", "smarthost_port": 587})
    assert werte["DIREKT_ENABLED"] is True


def test_passwort_leer_bleibt_unveraendert(werte, monkeypatch):
    werte["DIREKT_SMARTHOST_PW"] = "alt"
    direktversand.speichern({"aktiv": False, "modus": "smarthost",
                             "smarthost": "smtp.example.net", "smarthost_passwort": ""})
    assert werte["DIREKT_SMARTHOST_PW"] == "alt"


# ── Routing ─────────────────────────────────────────────────────────────────

def test_externe_empfaenger_gehen_direkt(werte):
    werte.update(DIREKT_ENABLED=True, EXTERN_ROUTE="direkt")
    g = domain_routing.gruppiere(["kunde@example.com", "anna@contoso.de",
                                  "x@contoso.onmicrosoft.com"])
    assert g == {"direkt": ["kunde@example.com"],
                 "exo": ["anna@contoso.de", "x@contoso.onmicrosoft.com"]}


def test_ohne_bekannte_domaenen_gilt_niemand_als_extern(werte):
    werte.update(DIREKT_ENABLED=True, EXTERN_ROUTE="direkt", TENANT_DOMAIN="",
                 _adressen=set())
    assert domain_routing.gruppiere(["kunde@example.com"]) == {"exo": ["kunde@example.com"]}


def test_ohne_postfachliste_gilt_niemand_als_extern_trotz_tenant_domain(werte):
    # Realfall: TENANT_DOMAIN ist nach jeder Einrichtung gesetzt, die
    # Postfachliste aber leer (Graph-Token fehlt). Die Aliasdomäne contoso.de
    # ist dann unbekannt — ohne Sicherung ginge interne Post ins Internet.
    werte.update(DIREKT_ENABLED=True, EXTERN_ROUTE="direkt",
                 TENANT_DOMAIN="contoso.onmicrosoft.com", _adressen=set())
    assert domain_routing.gruppiere(["anna@contoso.de", "kunde@example.com"]) == \
        {"exo": ["anna@contoso.de", "kunde@example.com"]}


def test_ausgeschalteter_direktversand_faellt_auf_exo(werte):
    werte.update(DIREKT_ENABLED=False, EXTERN_ROUTE="direkt",
                 DOMAIN_ROUTES={"partner.example": "direkt"})
    assert domain_routing.gruppiere(["a@example.com", "b@partner.example"]) == \
        {"exo": ["a@example.com", "b@partner.example"]}


def test_domaenenroute_vor_externroute(werte):
    werte.update(DIREKT_ENABLED=True, EXTERN_ROUTE="direkt",
                 RELAY_TARGETS={"onprem": {"host": "h"}},
                 DOMAIN_ROUTES={"partner.example": "onprem"})
    assert domain_routing.gruppiere(["b@partner.example"]) == {"onprem": ["b@partner.example"]}


def test_tenant_route_auf_ausgeschaltetes_direkt_weist_ab(werte):
    t = "22222222-2222-2222-2222-222222222222"
    werte.update(TENANT_ROUTES={t: "direkt"})
    assert domain_routing.route_fuer_tenant(t) == ""
    werte["DIREKT_ENABLED"] = True
    assert domain_routing.route_fuer_tenant(t) == "direkt"


def test_direkt_ist_eingebaut(werte):
    with pytest.raises(ValueError):
        domain_routing.setze_ziel("direkt", "h", 25, True)
    domain_routing.setze_extern_route("direkt")          # vorbereitbar, auch wenn aus
    assert werte["EXTERN_ROUTE"] == "direkt"
    with pytest.raises(ValueError):
        domain_routing.setze_extern_route("gibtsnicht")
    assert domain_routing.aufloesen("direkt")["host"] == direktversand.MTA_HOST


def test_ziel_loeschen_nimmt_externroute_mit(werte):
    werte.update(RELAY_TARGETS={"sh": {"host": "h"}}, EXTERN_ROUTE="sh", RELAY_TARGET_PW={})
    domain_routing.loesche_ziel("sh")
    assert werte["EXTERN_ROUTE"] == ""


# ── DKIM ────────────────────────────────────────────────────────────────────

_MAIL = (b"From: Anna <anna@contoso.de>\r\nTo: kunde@example.com\r\n"
         b"Subject: Hallo\r\nMessage-ID: <1@contoso.de>\r\n"
         b"Content-Type: text/plain; charset=utf-8\r\n"
         b"Content-Transfer-Encoding: 8bit\r\n\r\nGr\xc3\xbc\xc3\x9fe  aus  K\xc3\xb6ln\r\n")


def _dns_aus(eintrag):
    def dnsfunc(name, timeout=5):
        assert name.decode().rstrip(".") == eintrag["name"]
        return eintrag["wert"].encode()
    return dnsfunc


def test_signatur_verifiziert_und_bricht_bei_aenderung(werte):
    import dkim
    eintrag = dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    signiert, ergebnis = dkim_signatur.signieren(_MAIL)
    assert ergebnis == "signiert:contoso.de"
    assert signiert.startswith(b"DKIM-Signature:")
    assert dkim.verify(signiert, dnsfunc=_dns_aus(eintrag))
    verfaelscht = signiert.replace(b"K\xc3\xb6ln", b"Bonn")
    assert not dkim.verify(verfaelscht, dnsfunc=_dns_aus(eintrag))


def test_schluessel_mit_rechten_600(werte):
    dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    p = Path(config.DATA_DIR) / "dkim" / "contoso.de.test1.pem"
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600


def test_dns_eintrag_ist_der_oeffentliche_schluessel(werte):
    from cryptography.hazmat.primitives import serialization
    eintrag = dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    pem = (Path(config.DATA_DIR) / "dkim" / "contoso.de.test1.pem").read_bytes()
    erwartet = base64.b64encode(serialization.load_pem_private_key(pem, None)
                                .public_key().public_bytes(
                                    serialization.Encoding.DER,
                                    serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
    assert eintrag["name"] == "test1._domainkey.contoso.de"
    assert eintrag["wert"] == f"v=DKIM1; k=rsa; p={erwartet}"


def test_ohne_schluessel_unveraendert(werte):
    inhalt, ergebnis = dkim_signatur.signieren(_MAIL)
    assert (inhalt, ergebnis) == (_MAIL, "ohne_schluessel")


def test_kein_stiller_schluesselwechsel(werte):
    dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    with pytest.raises(ValueError):
        dkim_signatur.schluessel_erzeugen("contoso.de", "test2")
    assert werte["DKIM_DOMAINS"] == {"contoso.de": "test1"}


def test_entfernen_loescht_schluessel(werte):
    dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    assert dkim_signatur.entfernen("contoso.de")
    assert not list((Path(config.DATA_DIR) / "dkim").glob("contoso.de.*"))
    assert werte["DKIM_DOMAINS"] == {}


def _oeffentlich(pfad):
    from cryptography.hazmat.primitives import serialization
    return base64.b64encode(serialization.load_pem_private_key(pfad.read_bytes(), None)
                            .public_key().public_bytes(
                                serialization.Encoding.DER,
                                serialization.PublicFormat.SubjectPublicKeyInfo)).decode()


def _selektor_der_signatur(werte):
    inhalt, ergebnis = dkim_signatur.signieren(_MAIL)
    assert ergebnis == "signiert:contoso.de"
    kopf = inhalt.split(b"\r\n\r\n", 1)[0].split(b"\n\n", 1)[0].decode()
    import re as _re
    return _re.search(r"\bs=([a-z0-9-]+)", kopf).group(1)


def _dns(monkeypatch, eintraege):
    monkeypatch.setattr(direktversand, "_txt", lambda n: eintraege.get(n, []))


def test_wechsel_legt_neuen_schluessel_nur_bereit(werte, monkeypatch):
    """Schritt 1: neuer Schlüssel unter neuem Selektor — signiert wird WEITER mit dem alten."""
    ordner = Path(config.DATA_DIR) / "dkim"
    alt = dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    neu = dkim_signatur.schluessel_wechseln("Contoso.de")
    assert neu["wartet"] is True and neu["selektor"] != "test1" and neu["wert"] != alt["wert"]
    assert werte["DKIM_DOMAINS"] == {"contoso.de": "test1"}
    assert werte["DKIM_WECHSEL"]["contoso.de"]["selektor"] == neu["selektor"]
    neue_datei = ordner / f"contoso.de.{neu['selektor']}.pem"
    assert neu["wert"] == "v=DKIM1; k=rsa; p=" + _oeffentlich(neue_datei)
    assert stat.S_IMODE(os.stat(neue_datei).st_mode) == 0o600
    assert (ordner / "contoso.de.test1.pem").exists(), "der signierende Schlüssel bleibt"
    assert _selektor_der_signatur(werte) == "test1"
    eintrag = dkim_signatur.liste()[0]
    assert eintrag["selektor"] == "test1" and eintrag["wechsel"]["name"] == neu["name"]


@pytest.mark.parametrize("veroeffentlicht", [None, "fremd", "nur_alt"])
def test_kein_umstellen_ohne_neuen_dns_eintrag(werte, monkeypatch, veroeffentlicht):
    """Kern der Zusage: ohne passenden neuen Eintrag im DNS wird NIE umgestellt —
    weder per Knopf noch im Takt."""
    alt = dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    neu = dkim_signatur.schluessel_wechseln("contoso.de")
    dns = {"fremd": {neu["name"]: ["v=DKIM1; k=rsa; p=" + base64.b64encode(b"x" * 270).decode()]},
           "nur_alt": {alt["name"]: [alt["wert"]]}}.get(veroeffentlicht, {})
    _dns(monkeypatch, dns)
    with pytest.raises(ValueError, match="umgestellt wird erst"):
        dkim_signatur.wechsel_abschliessen("contoso.de")
    assert dkim_signatur.wechsel_takt() == []
    assert werte["DKIM_DOMAINS"] == {"contoso.de": "test1"}
    assert "contoso.de" in werte["DKIM_WECHSEL"]
    assert _selektor_der_signatur(werte) == "test1"


def test_umstellen_sobald_der_neue_eintrag_im_dns_steht(werte, monkeypatch):
    from datetime import datetime, timedelta, timezone
    ordner = Path(config.DATA_DIR) / "dkim"
    dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    neu = dkim_signatur.schluessel_wechseln("contoso.de")
    p = neu["wert"].split("p=", 1)[1]
    # lange TXT-Werte stehen oft in Stücken
    _dns(monkeypatch, {neu["name"]: ["v=DKIM1; k=rsa; p=" + p[:100] + " " + p[100:]]})
    assert dkim_signatur.wechsel_takt() == ["contoso.de"]
    assert werte["DKIM_DOMAINS"] == {"contoso.de": neu["selektor"]}
    assert werte["DKIM_WECHSEL"] == {}
    assert werte["DKIM_ALT"]["contoso.de"]["selektor"] == "test1"
    assert sorted(x.name for x in ordner.glob("contoso.de.*")) == [f"contoso.de.{neu['selektor']}.pem"]
    assert _selektor_der_signatur(werte) == neu["selektor"]
    eintrag = dkim_signatur.liste()[0]
    assert "wechsel" not in eintrag
    assert eintrag["alt"]["name"] == "test1._domainkey.contoso.de"
    import settings_store
    assert eintrag["alt"]["loeschen_ab"] == settings_store.ortsdatum(
        datetime.now(timezone.utc) + timedelta(days=dkim_signatur.ALT_EINTRAG_TAGE))
    # Kurz vor Mitternacht UTC ist es in der Anzeige-Zeitzone schon der nächste Tag.
    werte["LOG_TIMEZONE"] = "Europe/Berlin"
    spaet = datetime.now(timezone.utc).replace(hour=23, minute=30, second=0, microsecond=0)
    werte["DKIM_ALT"]["contoso.de"]["umgestellt"] = spaet.isoformat()
    tag = (spaet + timedelta(days=dkim_signatur.ALT_EINTRAG_TAGE + 1)).strftime("%d.%m.%Y")
    assert dkim_signatur.liste()[0]["alt"]["loeschen_ab"] == tag


def test_zweiter_wechsel_bleibt_beim_bereitliegenden(werte):
    """Sein Eintrag steht womöglich schon im DNS — nicht still einen anderen anlegen."""
    dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    erst = dkim_signatur.schluessel_wechseln("contoso.de")
    zweit = dkim_signatur.schluessel_wechseln("contoso.de")
    assert zweit["wert"] == erst["wert"] and zweit["wartet"] is True


def test_verwerfen_loescht_nur_den_bereitliegenden(werte):
    ordner = Path(config.DATA_DIR) / "dkim"
    dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    neu = dkim_signatur.schluessel_wechseln("contoso.de")
    assert dkim_signatur.wechsel_verwerfen("contoso.de") is True
    assert werte["DKIM_WECHSEL"] == {} and werte["DKIM_DOMAINS"] == {"contoso.de": "test1"}
    assert sorted(x.name for x in ordner.glob("contoso.de.*")) == ["contoso.de.test1.pem"]
    assert not (ordner / f"contoso.de.{neu['selektor']}.pem").exists()
    assert dkim_signatur.wechsel_verwerfen("contoso.de") is False
    with pytest.raises(ValueError):
        dkim_signatur.wechsel_abschliessen("contoso.de")


def test_entfernen_raeumt_wechsel_und_hinweis(werte, monkeypatch):
    dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    neu = dkim_signatur.schluessel_wechseln("contoso.de")
    _dns(monkeypatch, {neu["name"]: [neu["wert"]]})
    dkim_signatur.wechsel_abschliessen("contoso.de")
    dkim_signatur.schluessel_wechseln("contoso.de")
    assert dkim_signatur.entfernen("contoso.de")
    assert werte["DKIM_WECHSEL"] == {} and werte["DKIM_ALT"] == {}
    assert not list((Path(config.DATA_DIR) / "dkim").glob("contoso.de.*"))


def test_takt_traegt_alte_hinweise_aus(werte):
    from datetime import datetime, timedelta, timezone
    dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    alt = (datetime.now(timezone.utc) - timedelta(days=dkim_signatur.ALT_HINWEIS_TAGE + 1))
    frisch = datetime.now(timezone.utc) - timedelta(days=1)
    werte["DKIM_ALT"] = {"contoso.de": {"selektor": "s0", "umgestellt": frisch.isoformat()},
                         "example.com": {"selektor": "s0", "umgestellt": frisch.isoformat()}}
    dkim_signatur.wechsel_takt()
    assert set(werte["DKIM_ALT"]) == {"contoso.de"}, "Domäne ohne Schlüssel fällt heraus"
    werte["DKIM_ALT"]["contoso.de"]["umgestellt"] = alt.isoformat()
    dkim_signatur.wechsel_takt()
    assert werte["DKIM_ALT"] == {}


def test_wechsel_ohne_datei_behaelt_selektor(werte):
    """Fehlt die Schlüsseldatei, steht der Eintrag unter dem bisherigen Selektor
    schon im DNS — dann dort einen neuen Schlüssel ablegen, nicht umbenennen."""
    dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    (Path(config.DATA_DIR) / "dkim" / "contoso.de.test1.pem").unlink()
    neu = dkim_signatur.schluessel_wechseln("contoso.de")
    assert neu["selektor"] == "test1" and werte["DKIM_DOMAINS"] == {"contoso.de": "test1"}
    assert "wartet" not in neu, "ohne Datei wird ohnehin nicht signiert — sofort gültig"
    assert _selektor_der_signatur(werte) == "test1"


def test_wechsel_ohne_schluessel_abgelehnt(werte):
    with pytest.raises(ValueError):
        dkim_signatur.schluessel_wechseln("contoso.de")
    assert werte["DKIM_DOMAINS"] == {}


def test_neuer_selektor_unterscheidet_sich_immer():
    from datetime import datetime, timezone
    t = datetime.now(timezone.utc)
    for alt in ("", "s1", "gw" + t.strftime("%Y%m"), "gw" + t.strftime("%Y%m%d")):
        assert dkim_signatur.neuer_selektor(alt, t) != alt


@pytest.mark.parametrize("veroeffentlicht,zustand", [
    ("richtig", "passt"),
    ("richtig_mit_leerzeichen", "passt"),   # lange TXT-Werte stehen oft in Stücken
    (None, "fehlt"),
    ("fremd", "abweichend"),
])
def test_dkim_pruefen(werte, monkeypatch, veroeffentlicht, zustand):
    eintrag = dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    p = eintrag["wert"].split("p=", 1)[1]
    werte_dns = {"richtig": eintrag["wert"],
                 "richtig_mit_leerzeichen": "v=DKIM1; k=rsa; p=" + p[:100] + " " + p[100:],
                 "fremd": "v=DKIM1; k=rsa; p=" + base64.b64encode(b"x" * 270).decode()}
    dns = {eintrag["name"]: [werte_dns[veroeffentlicht]]} if veroeffentlicht else {}
    monkeypatch.setattr(direktversand, "_txt", lambda n: dns.get(n, []))
    r = dkim_signatur.dkim_pruefen("contoso.de")
    assert r["zustand"] == zustand and r["name"] == "test1._domainkey.contoso.de"
    # dieselbe Aussage in der Gesamtprüfung — EINE Vergleichsstelle
    assert direktversand.dns_pruefen("contoso.de")["dkim"]["passt"] is (zustand == "passt")


def test_dkim_pruefen_ohne_schluessel(werte):
    assert dkim_signatur.dkim_pruefen("contoso.de")["zustand"] == "kein_schluessel"


@pytest.mark.parametrize("d", ["", "localhost", "a..de", "x@y.example\n", "-a.example"])
def test_nur_gueltige_domaenen(werte, d):
    with pytest.raises(ValueError):
        dkim_signatur.schluessel_erzeugen(d)


# ── Kopfzeilen und Übergabe ─────────────────────────────────────────────────

def test_organisationskoepfe_verlassen_das_haus_nicht():
    roh = (b"From: a@contoso.de\r\n"
           b"X-MS-Exchange-Organization-SCL: -1\r\n"
           b"X-MS-Exchange-Organization-AuthAs: Internal\r\n"
           b"\tFortsetzung\r\n"
           b"X-MS-Exchange-CrossTenant-Id: abc\r\n"
           b"Subject: x\r\n\r\nRumpf\r\nX-MS-Exchange-Organization-SCL: bleibt im Rumpf\r\n")
    raus = direktversand.kopf_bereinigen(roh)
    kopf, rumpf = raus.split(b"\r\n\r\n", 1)
    assert b"organization" not in kopf.lower()
    assert b"Fortsetzung" not in kopf
    assert b"X-MS-Exchange-CrossTenant-Id: abc" in kopf
    assert rumpf == roh.split(b"\r\n\r\n", 1)[1], "Rumpf muss byte-genau bleiben"


def test_fehlende_date_und_message_id_werden_vor_dem_signieren_ergaenzt():
    """Postfix ergänzt sie im Direktversand nicht (always_add_missing_headers=no,
    Einlieferung übers Docker-Netz) — und dürfte es nicht, die DKIM-Signatur
    nennt date/message-id in h=. Ohne Ergänzung ginge etwa die ACME-Challenge-
    Antwort mit message-id=<> und ohne Date hinaus."""
    import email
    roh = b"From: Max <maxm@firma-test.example>\r\nTo: acme@ca.example\r\nSubject: Re: ACME: x\r\n\r\nRumpf\r\n"
    raus = direktversand.kopf_bereinigen(roh)
    m = email.message_from_bytes(raus)
    assert m["Date"] and email.utils.parsedate_to_datetime(m["Date"])
    assert m["Message-ID"].endswith("@firma-test.example>")
    assert raus.endswith(b"\r\n\r\nRumpf\r\n") and b"\n" not in raus.replace(b"\r\n", b"")


def test_vorhandene_date_und_message_id_bleiben_unveraendert():
    roh = (b"Date: Thu, 22 Oct 2026 10:00:00 +0000\nMessage-ID: <eigen@x.example>\n"
           b"From: a@x.example\n\nRumpf\n")
    raus = direktversand.kopf_bereinigen(roh)
    assert raus == roh, "nichts doppelt, nichts umgeschrieben, Zeilenenden wie vorgefunden"


def test_acme_antwort_traegt_date_und_message_id():
    import email
    import acme_state
    raw = acme_state._build_challenge_reply_mime(
        "maxm@firma-test.example", "acme@ca.example", "Re: ACME: tok", "digest", "<c@ca.example>")
    m = email.message_from_bytes(raw)
    assert m["Date"] and m["Message-ID"].endswith("@firma-test.example>")
    assert m["In-Reply-To"] == "<c@ca.example>" and m["References"] == "<c@ca.example>"


def test_uebergabe_an_postfix_signiert_ohne_tls(werte, monkeypatch):
    werte["DIREKT_ENABLED"] = True
    eintrag = dkim_signatur.schluessel_erzeugen("contoso.de", "test1")
    gesendet = {}

    class _SMTP:
        def __init__(self, host, port, **kw):
            gesendet["ziel"] = (host, port)
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def ehlo(self): pass
        def starttls(self, **kw): gesendet["tls"] = True
        def login(self, *a): gesendet["login"] = True
        def sendmail(self, von, an, inhalt): gesendet.update(von=von, an=an, inhalt=inhalt)

    import reinject
    monkeypatch.setattr(reinject.smtplib, "SMTP", _SMTP)
    reinject._relay_to_target("direkt", "anna@contoso.de", ["kunde@example.com"], _MAIL)
    import dkim
    assert gesendet["ziel"] == (direktversand.MTA_HOST, direktversand.MTA_PORT)
    assert "tls" not in gesendet and "login" not in gesendet
    assert gesendet["an"] == ["kunde@example.com"]
    assert dkim.verify(gesendet["inhalt"], dnsfunc=_dns_aus(eintrag))


# ── SPF-Auswertung (pyspf, gegen ein erfundenes DNS) ────────────────────────

IP = "203.0.113.10"
MS = "spf.protection.outlook.com"


@pytest.fixture
def spf_dns(monkeypatch):
    """Erfundenes DNS: {name: [TXT, …]}. Fremde Namen → leer (NXDOMAIN)."""
    zonen = {MS: [f"v=spf1 ip4:40.92.0.0/15 -all"]}

    def abfrage(name, qtype, strict=True, timeout=20):
        if qtype != "TXT":
            return []
        return [((name, qtype), (t.encode(),)) for t in zonen.get(name.rstrip("."), [])]
    monkeypatch.setattr(direktversand, "_spf_dns", abfrage)
    return zonen


@pytest.mark.parametrize("eintrag,ergebnis,erlaubt", [
    # typischer Fall: nur per include auf Microsoft — die Gateway-Adresse fehlt
    (f"v=spf1 include:{MS} ~all", "softfail", False),
    (f"v=spf1 include:{MS} -all", "fail", False),
    (f"v=spf1 include:{MS} ip4:{IP} ~all", "pass", True),
    ("v=spf1 ip4:203.0.113.0/24 -all", "pass", True),
    # ausdrücklich verboten bleibt verboten, auch wenn die Adresse dasteht
    (f"v=spf1 -ip4:{IP} +all", "fail", False),
    # bares `all` (ohne Qualifier) = pass für jeden
    ("v=spf1 all", "pass", True),
    ("v=spf1 ?all", "neutral", False),
    # redirect auf einen Eintrag, der die Adresse erlaubt
    ("v=spf1 redirect=_spf.example.com", "pass", True),
])
def test_spf_auswertung(spf_dns, eintrag, ergebnis, erlaubt):
    spf_dns["example.com"] = [eintrag]
    spf_dns["_spf.example.com"] = [f"v=spf1 ip4:{IP} -all"]
    r = direktversand.spf_auswerten("example.com", IP, "mail.example.com")
    assert (r["ergebnis"], r["erlaubt"]) == (ergebnis, erlaubt), r


def test_spf_ohne_eintrag_ist_none_und_nicht_erlaubt(spf_dns):
    r = direktversand.spf_auswerten("example.com", IP)
    assert (r["ergebnis"], r["erlaubt"]) == ("none", False)


def test_spf_mehrere_eintraege_permerror(spf_dns):
    spf_dns["example.com"] = [f"v=spf1 ip4:{IP} -all", f"v=spf1 include:{MS} ~all"]
    r = direktversand.spf_auswerten("example.com", IP)
    assert (r["ergebnis"], r["erlaubt"]) == ("permerror", False)


def test_spf_dns_stoerung_ist_unentschieden(monkeypatch):
    import spf

    def gestoert(*a, **kw):
        raise spf.TempError("DNS timeout")
    monkeypatch.setattr(direktversand, "_spf_dns", gestoert)
    r = direktversand.spf_auswerten("example.com", IP)
    assert r["ergebnis"] == "temperror" and r["erlaubt"] is None


def test_spf_absturz_der_bibliothek_ist_unentschieden(monkeypatch):
    # pyspf fängt DNS-Störungen selbst ab (Test oben); dieser Zweig deckt alles
    # andere — er darf nicht „nicht erlaubt“ behaupten, was niemand geprüft hat.
    import spf

    def kaputt(*a, **kw):
        raise RuntimeError("unerwartet")
    monkeypatch.setattr(spf, "query", kaputt)
    r = direktversand.spf_auswerten("example.com", IP)
    assert (r["ergebnis"], r["erlaubt"]) == ("temperror", None)


def test_spf_ohne_ip_keine_auswertung(monkeypatch):
    monkeypatch.setattr(direktversand, "_spf_dns",
                        lambda *a, **kw: pytest.fail("ohne Adresse keine DNS-Abfrage"))
    assert direktversand.spf_auswerten("example.com", "")["erlaubt"] is None


def test_spf_dns_ohne_veraltete_abfrage(monkeypatch):
    # pyspfs eigene Abfrage ruft dns.resolver.query() (veraltet). Unsere muss
    # resolve() benutzen und beim Auswerten tatsächlich eingesetzt sein.
    import dns.resolver
    import spf
    gerufen = []
    monkeypatch.setattr(dns.resolver, "query",
                        lambda *a, **kw: pytest.fail("veraltetes query() benutzt"))
    monkeypatch.setattr(dns.resolver, "resolve",
                        lambda name, qtype, **kw: gerufen.append((name, qtype)) or
                        (_ for _ in ()).throw(dns.resolver.NXDOMAIN()))
    direktversand.spf_auswerten("example.com", IP)
    assert ("example.com", "TXT") in gerufen
    assert spf.DNSLookup is direktversand._spf_dns




@pytest.mark.parametrize("eintrag,erwartet", [
    # typischer Fall: ip4 VOR das abschließende all, Qualifier bleibt
    ("v=spf1 include:spf.protection.outlook.com ~all",
     f"v=spf1 include:spf.protection.outlook.com ip4:{IP} ~all"),
    ("v=spf1 include:spf.protection.outlook.com -all",
     f"v=spf1 include:spf.protection.outlook.com ip4:{IP} -all"),
    ("v=spf1 mx ?all", f"v=spf1 mx ip4:{IP} ?all"),
    # ohne all: vor redirect= (Mechanismen werden vor dem Umleiten geprüft)
    ("v=spf1 redirect=_spf.example.com", f"v=spf1 ip4:{IP} redirect=_spf.example.com"),
    # weder all noch redirect: hinten anfügen
    ("v=spf1 include:x.example", f"v=spf1 include:x.example ip4:{IP}"),
    # ausdrücklich verboten zählt nicht als erlaubt → Vorschlag
    (f"v=spf1 -ip4:{IP} ~all", f"v=spf1 -ip4:{IP} ip4:{IP} ~all"),
    # kein Eintrag: Exchange Online gehört dazu, sonst fiele dessen Post durch
    ("", f"v=spf1 ip4:{IP} include:spf.protection.outlook.com ~all"),
])
def test_spf_empfehlung(eintrag, erwartet):
    assert direktversand._spf_empfehlung(eintrag, IP) == erwartet


def test_spf_empfehlung_ohne_ip_leer():
    assert direktversand._spf_empfehlung("v=spf1 ~all", "") == ""


def test_spf_empfehlung_ergibt_pass(spf_dns):
    # Wer den Vorschlag einträgt, muss danach `pass` sehen — ausgewertet von
    # derselben Funktion wie die Anzeige, sonst schickt die Oberfläche im Kreis.
    spf_dns["_spf.example.com"] = ["v=spf1 -all"]
    for eintrag in (f"v=spf1 include:{MS} ~all", "", "v=spf1 redirect=_spf.example.com",
                    "v=spf1 mx -all", f"v=spf1 -all ip4:{IP}"):
        soll = direktversand._spf_empfehlung(eintrag, IP)
        spf_dns["example.com"] = [soll]
        r = direktversand.spf_auswerten("example.com", IP)
        assert r["ergebnis"] == "pass", (eintrag, soll, r)


def test_dns_pruefen_mehrere_spf_eintraege(werte, monkeypatch, spf_dns):
    werte["DIREKT_AUSSEN_IP"] = ""
    monkeypatch.setattr(direktversand, "_txt", lambda n: [
        "v=spf1 include:spf.protection.outlook.com ~all", "google-site-verification=x",
        f"v=spf1 ip4:{IP} ~all"])
    werte["DIREKT_AUSSEN_IP"] = IP
    import dns.resolver

    def _kein_netz(*a, **kw):
        raise dns.resolver.NoNameservers()
    monkeypatch.setattr(dns.resolver, "resolve", _kein_netz)   # PTR-Teil ohne Netz
    spf = direktversand.dns_pruefen("example.com")["spf"]
    assert len(spf["mehrere"]) == 2
    assert spf["erlaubt"] is False and spf["soll"] == "", \
        "zwei SPF-Einträge = permerror: kein Urteil „erlaubt“, kein Vorschlag"


def _ohne_ptr(monkeypatch):
    import dns.resolver

    def _kein_netz(*a, **kw):
        raise dns.resolver.NoNameservers()
    monkeypatch.setattr(dns.resolver, "resolve", _kein_netz)


def test_dns_pruefen_ohne_ip_kein_vorschlag(werte, monkeypatch, spf_dns):
    werte["DIREKT_AUSSEN_IP"] = ""
    monkeypatch.setattr(direktversand, "_txt", lambda n: [f"v=spf1 include:{MS} ~all"])
    spf = direktversand.dns_pruefen("example.com")["spf"]
    assert spf["soll"] == "" and spf["mehrere"] == [] and spf["erlaubt"] is None


def test_dns_pruefen_softfail_liefert_vorschlag(werte, monkeypatch, spf_dns):
    werte["DIREKT_AUSSEN_IP"] = IP
    spf_dns["example.com"] = [f"v=spf1 include:{MS} ~all"]
    monkeypatch.setattr(direktversand, "_txt", lambda n: spf_dns.get(n, []))
    _ohne_ptr(monkeypatch)
    spf = direktversand.dns_pruefen("example.com")["spf"]
    assert (spf["ergebnis"], spf["erlaubt"]) == ("softfail", False)
    assert spf["soll"] == f"v=spf1 include:{MS} ip4:{IP} ~all"


def test_dns_pruefen_pass_ohne_vorschlag(werte, monkeypatch, spf_dns):
    # erlaubt per include (nicht ausdrücklich per ip4): trotzdem nichts zu tun
    werte["DIREKT_AUSSEN_IP"] = IP
    spf_dns["example.com"] = ["v=spf1 include:_spf.example.com ~all"]
    spf_dns["_spf.example.com"] = [f"v=spf1 ip4:{IP} -all"]
    monkeypatch.setattr(direktversand, "_txt", lambda n: spf_dns.get(n, []))
    _ohne_ptr(monkeypatch)
    spf = direktversand.dns_pruefen("example.com")["spf"]
    assert (spf["ergebnis"], spf["erlaubt"], spf["soll"]) == ("pass", True, "")


# ── DMARC ───────────────────────────────────────────────────────────────────

@pytest.fixture
def txt(monkeypatch):
    zonen = {}
    monkeypatch.setattr(direktversand, "_txt", lambda n: zonen.get(n, []))
    return zonen


def test_dmarc_kein_eintrag_liefert_einstieg(txt):
    r = direktversand.dmarc_pruefen("firma-test.example")
    assert r["ergebnis"] == "none"
    assert r["soll"] == "v=DMARC1; p=none; rua=mailto:dmarc@firma-test.example"
    assert r["soll_name"] == "_dmarc.firma-test.example"


def test_dmarc_vorschlag_ist_selbst_gueltig(txt):
    # Urteil und Vorschlag aus demselben Parser: wer den Vorschlag einträgt,
    # muss danach „ok“ sehen.
    soll = direktversand.dmarc_pruefen("example.com")["soll"]
    txt["_dmarc.example.com"] = [soll]
    r = direktversand.dmarc_pruefen("example.com")
    assert (r["ergebnis"], r["politik"], r["soll"]) == ("ok", "none", "")


@pytest.mark.parametrize("eintrag,politik", [
    ("v=DMARC1; p=reject; rua=mailto:a@example.com", "reject"),
    ("v=DMARC1;p=quarantine", "quarantine"),
    ("V = DMARC1 ; P = None", "none"),          # Groß-/Kleinschreibung, Leerraum
])
def test_dmarc_gueltig(txt, eintrag, politik):
    txt["_dmarc.example.com"] = [eintrag, "irgendwas=anderes"]
    r = direktversand.dmarc_pruefen("example.com")
    assert (r["ergebnis"], r["politik"], r["soll"]) == ("ok", politik, "")


@pytest.mark.parametrize("eintrag", [
    "v=DMARC1; rua=mailto:a@example.com",        # p fehlt
    "v=DMARC1; p=blockieren",                     # p unbekannt
])
def test_dmarc_ungueltig_liefert_vorschlag(txt, eintrag):
    txt["_dmarc.example.com"] = [eintrag]
    r = direktversand.dmarc_pruefen("example.com")
    assert r["ergebnis"] == "ungueltig" and r["soll"]


def test_dmarc_v_nicht_vorn_ist_kein_eintrag(txt):
    txt["_dmarc.example.com"] = ["p=reject; v=DMARC1"]
    assert direktversand.dmarc_pruefen("example.com")["ergebnis"] == "none"


def test_dmarc_mehrere_eintraege_ohne_vorschlag(txt):
    txt["_dmarc.example.com"] = ["v=DMARC1; p=none", "v=DMARC1; p=reject"]
    r = direktversand.dmarc_pruefen("example.com")
    assert (r["ergebnis"], r["soll"]) == ("mehrere", "")


def test_dmarc_subdomaene_erbt_sp(txt):
    txt["_dmarc.example.com"] = ["v=DMARC1; p=reject; sp=quarantine"]
    r = direktversand.dmarc_pruefen("mail.example.com")
    assert (r["ergebnis"], r["politik"], r["geerbt"], r["name"]) == \
        ("ok", "quarantine", True, "_dmarc.example.com")


def test_dmarc_eigener_eintrag_vor_geerbtem(txt):
    txt["_dmarc.example.com"] = ["v=DMARC1; p=reject"]
    txt["_dmarc.mail.example.com"] = ["v=DMARC1; p=none"]
    r = direktversand.dmarc_pruefen("mail.example.com")
    assert (r["politik"], r["geerbt"]) == ("none", False)


def test_dns_pruefen_dmarc_ausrichtung(werte, txt, spf_dns, monkeypatch):
    # SPF pass für die Domäne → DMARC würde greifen
    werte["DIREKT_AUSSEN_IP"] = IP
    spf_dns["example.com"] = [f"v=spf1 ip4:{IP} -all"]
    txt["example.com"] = spf_dns["example.com"]
    _ohne_ptr(monkeypatch)
    dm = direktversand.dns_pruefen("example.com")["dmarc"]
    assert dm["ergebnis"] == "none" and dm["ausgerichtet"] is True
    # SPF softfail, kein DKIM-Schlüssel → nicht ausgerichtet
    spf_dns["example.com"] = [f"v=spf1 include:{MS} ~all"]
    txt["example.com"] = spf_dns["example.com"]
    assert direktversand.dns_pruefen("example.com")["dmarc"]["ausgerichtet"] is False


def test_dns_pruefen_dmarc_ausrichtung_ueber_dkim(werte, txt, spf_dns, monkeypatch):
    # SPF besteht NICHT, aber der DKIM-Eintrag stimmt → DMARC würde greifen
    import dkim_signatur
    werte["DIREKT_AUSSEN_IP"] = IP
    spf_dns["example.com"] = [f"v=spf1 include:{MS} ~all"]
    txt["example.com"] = spf_dns["example.com"]
    eintrag = {"name": "gw1._domainkey.example.com", "wert": "v=DKIM1; k=rsa; p=ABC"}
    monkeypatch.setattr(dkim_signatur, "dns_eintrag", lambda d: eintrag)
    txt[eintrag["name"]] = ["v=DKIM1; k=rsa; p=ABC"]
    _ohne_ptr(monkeypatch)
    r = direktversand.dns_pruefen("example.com")
    assert r["dkim"]["passt"] is True and r["spf"]["erlaubt"] is False
    assert r["dmarc"]["ausgerichtet"] is True


# ── HELO-Name: Quelle und Rückfall (spiegelbar fürs Relay) ───────────────────

def test_helo_gateway_rueckfall_unveraendert(werte, monkeypatch):
    """Gateway: ohne öffentlichen Hostnamen weiter localhost.localdomain — und
    Postfix sendet damit (Verhalten für Kunden unverändert)."""
    import aussenadresse
    monkeypatch.setattr(aussenadresse, "ehlo_hostname", lambda: None)
    assert direktversand._helo() == "localhost.localdomain"
    z = direktversand.postconf_zeilen(_e(), direktversand._helo())
    assert _wert(z, "myhostname") == "localhost.localdomain"
    assert _wert(z, "default_transport") == "smtp"
    monkeypatch.setattr(aussenadresse, "ehlo_hostname", lambda: "gw.firma.example")
    assert direktversand._helo() == "gw.firma.example"


def test_helo_reihenfolge(werte):
    assert direktversand.helo_name(lambda: "gw.firma.example", None) == "gw.firma.example"
    assert direktversand.helo_name(lambda: "", "rueck.firma.example") == "rueck.firma.example"
    # kein gültiger Hostname zählt als keiner
    assert direktversand.helo_name(lambda: "x\nrelayhost = [evil]:25", None) is None
    werte["DIREKT_HELO"] = "gesetzt.firma.example"
    assert direktversand.helo_name(lambda: "gw.firma.example", None) == "gesetzt.firma.example"


def test_helo_ohne_rueckfall_sperrt_versand(werte):
    """Relay-Fall: keine Quelle, kein Rückfall → None, und Postfix lässt nichts
    hinaus (4.x: Post bleibt in der Warteschlange), mit Klartext."""
    helo = direktversand.helo_name(lambda: None, None)
    assert helo is None
    for e in (_e(), _e(modus="smarthost", smarthost="relay.firma.example")):
        z = direktversand.postconf_zeilen(e, helo)
        transport = _wert(z, "default_transport")
        assert transport.startswith("error:4.") and "HELO" in transport
        assert _wert(z, "relayhost") == ""


def test_gegenprobe_helo_mit_rueckfall_sendet(werte):
    z = direktversand.postconf_zeilen(_e(), direktversand.helo_name(lambda: None, "a.b"))
    assert _wert(z, "default_transport") == "smtp"


def test_bcc_und_resent_bcc_verlassen_das_haus_nicht():
    """Postfix streicht Bcc nicht (Exchange tut es). Ein vom Gerät mitgeliefertes Bcc/Resent-Bcc samt
    Fortsetzungszeile darf nicht in der Post an die übrigen Empfänger stehen; Rumpf und alle anderen
    Zeilen bleiben byte-genau, ein Rumpf, der „Bcc:“ enthält, ebenso."""
    roh = (b"From: a@contoso.de\r\n"
           b"To: b@contoso.de\r\n"
           b"Bcc: geheim@firma.example,\r\n"
           b"\t zweite@firma.example\r\n"
           b"Resent-Bcc: auch@firma.example\r\n"
           b"BCC : gross@firma.example\r\n"
           b"Bccx: bleibt@firma.example\r\n"
           b"Subject: x\r\n\r\nRumpf\r\nBcc: im-rumpf@firma.example\r\n")
    raus = direktversand.kopf_bereinigen(roh)
    kopf, rumpf = raus.split(b"\r\n\r\n", 1)
    for verboten in (b"geheim@", b"zweite@", b"auch@", b"gross@"):
        assert verboten not in kopf
    assert b"Bccx: bleibt@firma.example" in kopf and b"To: b@contoso.de" in kopf
    assert rumpf == roh.split(b"\r\n\r\n", 1)[1], "Rumpf muss byte-genau bleiben"
