"""Direktversand in der Rolle „Nur Notbetrieb“: Vorabprüfung (nur lesend) und Einrichten."""
from __future__ import annotations

import pytest

import abnahme
import direktversand
import notbetrieb_direktversand as nd
import settings_store


def _dns(spf_erlaubt=True, ptr="mail.firma.example", vorwaerts=True, helo="mail.firma.example", mehrere=None):
    return {"domain": "firma.example",
            "spf": {"erlaubt": spf_erlaubt, "ergebnis": "pass" if spf_erlaubt else "none", "soll": "v=spf1 ip4:203.0.113.10 -all",
                    "mehrere": mehrere or []},
            "ptr": {"ip": "203.0.113.10", "name": ptr, "vorwaerts": vorwaerts, "helo": helo,
                    "helo_passt": ptr.lower() == helo.lower()}}


@pytest.fixture
def netz(monkeypatch):
    """Ersatz für DNS und Port 25. `dns` steuert, was die Abfragen liefern."""
    zustand = {"port25": {"ok": True, "host": "mx.example"}, "dns": _dns(), "ip_gesehen": []}
    monkeypatch.setattr(direktversand, "port25_test", lambda *a, **k: zustand["port25"])
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {"DIREKT_AUSSEN_IP": ""}.get(k, d))

    def _d():
        return zustand["dns"]
    monkeypatch.setattr(direktversand, "_helo", lambda: _d()["ptr"]["helo"])
    monkeypatch.setattr(direktversand, "_txt", lambda d: ["v=spf1 -all"] * (len(_d()["spf"]["mehrere"]) or 1))

    def spf(domain, ip, helo=""):
        zustand["ip_gesehen"].append(ip)
        return {"ergebnis": _d()["spf"]["ergebnis"], "erklaerung": "", "erlaubt": _d()["spf"]["erlaubt"]}
    monkeypatch.setattr(direktversand, "spf_auswerten", spf)
    monkeypatch.setattr(direktversand, "_spf_empfehlung", lambda e, ip: _d()["spf"]["soll"])

    import dns.resolver
    import dns.reversename

    class _R:
        def __init__(self, t):
            self.t = t

        def __str__(self):
            return self.t

    def resolve(name, typ, lifetime=5):
        d = _d()["ptr"]
        if typ == "PTR":
            if not d["name"]:
                raise OSError("NXDOMAIN")
            return [_R(d["name"] + ".")]
        return [_R(d["ip"] if d["vorwaerts"] else "198.51.100.9")]
    monkeypatch.setattr(dns.resolver, "resolve", resolve)
    monkeypatch.setattr(dns.reversename, "from_address", lambda ip: ip)
    return zustand


def _zustaende(erg):
    return {p["name"]: p["zustand"] for p in erg["punkte"]}


def test_alles_in_ordnung_ist_bereit(netz):
    erg = nd.vorabpruefung("firma.example", "203.0.113.10")
    assert erg["bereit"] is True, erg
    assert set(_zustaende(erg).values()) == {abnahme.OK}


def test_geprueft_wird_die_angefragte_adresse_nicht_die_gespeicherte(netz):
    nd.vorabpruefung("firma.example", "203.0.113.10")
    assert netz["ip_gesehen"] == ["203.0.113.10"]


def test_geprueft_wird_der_eingegebene_helo_nicht_der_gespeicherte(netz):
    """Gespeichert (direktversand._helo) passt nicht zum PTR, eingegeben ist der richtige Name: Die Vorabprüfung muss
    den eingegebenen nehmen, sonst meldet sie eine Abweichung, die nach dem Einrichten nicht mehr bestünde."""
    netz["dns"] = _dns(helo="alt.firma.example")
    assert _zustaende(nd.vorabpruefung("firma.example", "203.0.113.10"))["HELO-Name"] == abnahme.OFFEN
    erg = nd.vorabpruefung("firma.example", "203.0.113.10", " mail.firma.example ")
    assert _zustaende(erg)["HELO-Name"] == abnahme.OK, erg


def test_vorabpruefung_der_seite_reicht_den_helo_durch(monkeypatch):
    """Die Route gibt das Feld HELO an die Prüfung weiter."""
    import asyncio
    import json
    from webui.routen import notbetrieb as route
    gesehen = []
    monkeypatch.setattr(nd, "vorabpruefung", lambda *a: gesehen.append(a) or {"punkte": [], "bereit": True})

    class Anfrage:
        async def json(self):
            return {"domain": "firma.example", "aussen_ip": "203.0.113.10", "helo": "mail.firma.example"}
    antwort = asyncio.run(route.api_direktversand_pruefen(Anfrage(), "admin"))
    assert gesehen == [("firma.example", "203.0.113.10", "mail.firma.example")]
    assert json.loads(antwort.body)["ok"] is True


def test_gesperrter_port25_ist_offen_mit_naechstem_schritt(netz):
    netz["port25"] = {"ok": False, "error": "mx.example:25 — timed out"}
    erg = nd.vorabpruefung("firma.example", "203.0.113.10")
    assert erg["bereit"] is False
    p = next(q for q in erg["punkte"] if q["name"] == "Ausgehender Port 25")
    assert p["zustand"] == abnahme.OFFEN and "timed out" in p["befund"] and "Port 25" in p["zu_tun"]


def test_ohne_adresse_oder_domaene_nicht_bereit_und_kein_dns(netz):
    erg = nd.vorabpruefung("firma.example", "")
    assert erg["bereit"] is False and netz["ip_gesehen"] == []
    erg = nd.vorabpruefung("", "203.0.113.10")
    assert erg["bereit"] is False and netz["ip_gesehen"] == []


@pytest.mark.parametrize("aenderung,name", [
    ({"spf_erlaubt": False}, "SPF"),
    ({"vorwaerts": False}, "PTR (Rückwärtsauflösung)"),
    ({"ptr": "anders.firma.example"}, "HELO-Name"),
    ({"mehrere": ["a", "b"]}, "SPF"),
])
def test_jede_abweichung_macht_genau_diesen_punkt_offen(netz, aenderung, name):
    netz["dns"] = _dns(**aenderung)
    erg = nd.vorabpruefung("firma.example", "203.0.113.10")
    assert erg["bereit"] is False
    assert _zustaende(erg)[name] == abnahme.OFFEN
    assert next(q for q in erg["punkte"] if q["name"] == name)["zu_tun"]


def test_spf_empfehlung_steht_im_naechsten_schritt(netz):
    netz["dns"] = _dns(spf_erlaubt=False)
    p = next(q for q in nd.vorabpruefung("firma.example", "203.0.113.10")["punkte"] if q["name"] == "SPF")
    assert "ip4:203.0.113.10" in p["zu_tun"]


def test_dns_ausfall_ist_unklar_nicht_bereit(netz, monkeypatch):
    def kaputt(domain, ip=None):
        raise OSError("kein DNS")
    monkeypatch.setattr(direktversand, "spf_auswerten", lambda *a, **k: kaputt("x"))
    erg = nd.vorabpruefung("firma.example", "203.0.113.10")
    assert erg["bereit"] is False and "DNS-Prüfung" in _zustaende(erg)


# ── Einrichten ───────────────────────────────────────────────────────────────

def test_einrichten_schaltet_mx_ein_mit_adresse_und_helo(netz, monkeypatch):
    gespeichert = []
    monkeypatch.setattr(direktversand, "speichern", lambda d: gespeichert.append(d) or {})
    monkeypatch.setattr(direktversand, "einstellungen",
                        lambda: {"aktiv": False, "modus": "mx", "helo": "", "smarthost": "", "smarthost_port": 587,
                                 "smarthost_user": "", "hat_passwort": False, "aussen_ip": ""})
    erg = nd.einrichten("firma.example", "203.0.113.10", "mail.firma.example")
    d, = gespeichert
    assert d["aktiv"] is True and d["modus"] == "mx" and d["aussen_ip"] == "203.0.113.10" and d["helo"] == "mail.firma.example"
    assert erg["pruefung"]["bereit"] is True


def test_einrichten_lässt_einen_vorhandenen_smarthost_in_ruhe(netz, monkeypatch):
    monkeypatch.setattr(direktversand, "einstellungen",
                        lambda: {"aktiv": True, "modus": "smarthost", "helo": "", "smarthost": "relay.example",
                                 "smarthost_port": 587, "smarthost_user": "", "hat_passwort": True, "aussen_ip": ""})
    monkeypatch.setattr(direktversand, "speichern", lambda d: pytest.fail("darf nichts speichern"))
    with pytest.raises(ValueError):
        nd.einrichten("firma.example", "203.0.113.10")
