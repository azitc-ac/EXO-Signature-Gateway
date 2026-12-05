"""Per-Empfänger-Routing: nur echte onprem-Postfächer gehen aufs Nicht-EXO-Ziel.

Reines Domänen-Routing schickt eine Domäne pauschal nach onprem — auch ihre
Cloud-Postfächer. Onprem erkennt sie als Cloud-Postfach und leitet sie zurück in
die Cloud; dieser Hairpin kann scheitern (etwa an einem onprem-Server im
Wartungsmodus). Mit Per-Empfänger-Routing
geht nur, wer WIRKLICH onprem liegt (in EXO ein MailUser), aufs Ziel — der Rest
der Domäne direkt an EXO.

Der Test fällt bei Rückbau um: stellt man `gruppiere`/`route_fuer_empfaenger`
wieder auf die reine Domänen-Route, landet das Cloud-Postfach bei aktiver Option
wieder auf onprem.
"""
import domain_routing
import exo_mailusers
import settings_store


def _fake_settings(monkeypatch, werte):
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte.get(k))


_ROUTES = {
    "RELAY_TARGETS": {"onprem": {"host": "exchange.firma.at"}},
    "DOMAIN_ROUTES": {"firma.example": "onprem"},
    "ONPREM_MAILUSERS": ["max.mustermann@firma.example", "maxm@firma.example"],
}


def test_option_an_nur_onprem_mailuser_gehen_aufs_ziel(monkeypatch):
    _fake_settings(monkeypatch, {**_ROUTES, "PER_RECIPIENT_ROUTING": True})
    # echtes onprem-Postfach (primär und Alias) → Ziel
    assert domain_routing.route_fuer_empfaenger("maxm@firma.example") == "onprem"
    assert domain_routing.route_fuer_empfaenger("Max.Mustermann@firma.example") == "onprem"
    # Cloud-Postfach derselben Domäne → EXO (der Fix)
    assert domain_routing.route_fuer_empfaenger("erika@firma.example") == domain_routing.EXO
    # nicht geroutete Domäne → EXO
    assert domain_routing.route_fuer_empfaenger("wer@extern.example") == domain_routing.EXO


def test_option_aus_ist_klassische_domaenenroute(monkeypatch):
    _fake_settings(monkeypatch, {**_ROUTES, "PER_RECIPIENT_ROUTING": False})
    # Rückwärtskompatibel: ohne Option geht die GANZE Domäne aufs Ziel
    assert domain_routing.route_fuer_empfaenger("erika@firma.example") == "onprem"
    assert domain_routing.route_fuer_empfaenger("maxm@firma.example") == "onprem"


def test_gruppiere_trennt_onprem_und_cloud(monkeypatch):
    _fake_settings(monkeypatch, {**_ROUTES, "PER_RECIPIENT_ROUTING": True})
    g = domain_routing.gruppiere(["maxm@firma.example", "erika@firma.example"])
    assert g.get("onprem") == ["maxm@firma.example"]
    assert g.get(domain_routing.EXO) == ["erika@firma.example"]


# ── exo_mailusers._parse: Gäste/Teams raus, echte MailUser rein ──────────────
_JSON = """[
  {"primary":"Max.Mustermann@firma.example","RecipientTypeDetails":"MailUser",
   "addresses":["SMTP:Max.Mustermann@firma.example","smtp:maxm@firma.example","SIP:max@firma.example"]},
  {"primary":"gast.extern@partner.example","RecipientTypeDetails":"GuestMailUser",
   "addresses":["SMTP:gast.extern@partner.example"]},
  {"primary":"b9e4eced.contoso.onmicrosoft.com@emea.teams.ms","RecipientTypeDetails":"MailUser",
   "addresses":["SMTP:b9e4eced.contoso.onmicrosoft.com@emea.teams.ms"]}
]"""


def test_parse_filtert_gaeste_und_teams():
    adr = exo_mailusers._parse(_JSON)
    assert "max.mustermann@firma.example" in adr        # primär, kleingeschrieben
    assert "maxm@firma.example" in adr                  # Proxy-Adresse
    assert "gast.extern@partner.example" not in adr       # GuestMailUser raus
    assert not any("teams.ms" in a for a in adr)       # Teams raus
    assert not any(a.startswith("sip:") for a in adr)  # nur SMTP


def test_parse_leer_und_kaputt():
    assert exo_mailusers._parse("") == []
    assert exo_mailusers._parse("kein json") == []


# ── Domänenregel → DIREKT wirkt auch bei eingeschalteter Option ──────────────
# Domänenregel „extern.example → Selbst zustellen“ bei PER_RECIPIENT_ROUTING=True
# darf nicht über EXO gehen. DIREKT hat keine Postfächer; eine MailUser-Prüfung
# schickte sonst jeden an EXO.

def test_domaenenregel_direkt_wirkt_trotz_per_empfaenger(monkeypatch):
    import direktversand
    monkeypatch.setattr(direktversand, "aktiv", lambda: True)
    _fake_settings(monkeypatch, {**_ROUTES, "PER_RECIPIENT_ROUTING": True,
                                 "DOMAIN_ROUTES": {"firma.example": "onprem",
                                                   "partner.firma-de.example": domain_routing.DIREKT}})
    assert domain_routing.route_fuer_empfaenger("wer@partner.firma-de.example") == domain_routing.DIREKT
    # Die Option wirkt für Postfach-Ziele unverändert weiter.
    assert domain_routing.route_fuer_empfaenger("erika@firma.example") == domain_routing.EXO
    g = domain_routing.gruppiere(["wer@partner.firma-de.example", "maxm@firma.example"])
    assert g == {domain_routing.DIREKT: ["wer@partner.firma-de.example"], "onprem": ["maxm@firma.example"]}


def test_direkt_ausgeschaltet_bleibt_rueckfall_auf_exo(monkeypatch):
    import direktversand
    monkeypatch.setattr(direktversand, "aktiv", lambda: False)
    _fake_settings(monkeypatch, {**_ROUTES, "PER_RECIPIENT_ROUTING": True,
                                 "DOMAIN_ROUTES": {"partner.firma-de.example": domain_routing.DIREKT}})
    assert domain_routing.route_fuer_empfaenger("wer@partner.firma-de.example") == domain_routing.EXO
