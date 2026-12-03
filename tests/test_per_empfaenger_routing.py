"""Per-Empfänger-Routing: nur echte onprem-Postfächer gehen aufs Nicht-EXO-Ziel.

ANLASS (2026-09-24): Das Domänen-Routing schickte `example.com` pauschal nach
onprem — auch das Cloud-Postfach `alexander@example.com`. Onprem erkannte es als
Cloud-Postfach und wollte es zurück in die Cloud leiten; das scheiterte (der
Hairpin traf auf einen onprem-Server im Wartungsmodus). Mit Per-Empfänger-Routing
geht nur, wer WIRKLICH onprem liegt (in EXO ein MailUser), aufs Ziel — der Rest
der Domäne direkt an EXO.

Der Test fällt bei Rückbau um: stellt man `gruppiere`/`route_fuer_empfaenger`
wieder auf die reine Domänen-Route, landet `alexander@` bei aktiver Option wieder
auf onprem.
"""
import domain_routing
import exo_mailusers
import settings_store


def _fake_settings(monkeypatch, werte):
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte.get(k))


_ROUTES = {
    "RELAY_TARGETS": {"onprem": {"host": "ex.home.local"}},
    "DOMAIN_ROUTES": {"example.com": "onprem"},
    "ONPREM_MAILUSERS": ["max.mustermann@example.com", "maxm@example.com"],
}


def test_option_an_nur_onprem_mailuser_gehen_aufs_ziel(monkeypatch):
    _fake_settings(monkeypatch, {**_ROUTES, "PER_RECIPIENT_ROUTING": True})
    # echtes onprem-Postfach (primär und Alias) → Ziel
    assert domain_routing.route_fuer_empfaenger("maxm@example.com") == "onprem"
    assert domain_routing.route_fuer_empfaenger("Max.Mustermann@example.com") == "onprem"
    # Cloud-Postfach derselben Domäne → EXO (der Fix)
    assert domain_routing.route_fuer_empfaenger("alexander@example.com") == domain_routing.EXO
    # nicht geroutete Domäne → EXO
    assert domain_routing.route_fuer_empfaenger("wer@extern.de") == domain_routing.EXO


def test_option_aus_ist_klassische_domaenenroute(monkeypatch):
    _fake_settings(monkeypatch, {**_ROUTES, "PER_RECIPIENT_ROUTING": False})
    # Rückwärtskompatibel: ohne Option geht die GANZE Domäne aufs Ziel
    assert domain_routing.route_fuer_empfaenger("alexander@example.com") == "onprem"
    assert domain_routing.route_fuer_empfaenger("maxm@example.com") == "onprem"


def test_gruppiere_trennt_onprem_und_cloud(monkeypatch):
    _fake_settings(monkeypatch, {**_ROUTES, "PER_RECIPIENT_ROUTING": True})
    g = domain_routing.gruppiere(["maxm@example.com", "alexander@example.com"])
    assert g.get("onprem") == ["maxm@example.com"]
    assert g.get(domain_routing.EXO) == ["alexander@example.com"]


# ── exo_mailusers._parse: Gäste/Teams raus, echte MailUser rein ──────────────
_JSON = """[
  {"primary":"Max.Mustermann@example.com","RecipientTypeDetails":"MailUser",
   "addresses":["SMTP:Max.Mustermann@example.com","smtp:maxm@example.com","SIP:max@example.com"]},
  {"primary":"j.beispiel@example.org","RecipientTypeDetails":"GuestMailUser",
   "addresses":["SMTP:j.beispiel@example.org"]},
  {"primary":"0000000a.contoso.onmicrosoft.com@emea.teams.ms","RecipientTypeDetails":"MailUser",
   "addresses":["SMTP:0000000a.contoso.onmicrosoft.com@emea.teams.ms"]}
]"""


def test_parse_filtert_gaeste_und_teams():
    adr = exo_mailusers._parse(_JSON)
    assert "max.mustermann@example.com" in adr        # primär, kleingeschrieben
    assert "maxm@example.com" in adr                  # Proxy-Adresse
    assert "j.beispiel@example.org" not in adr       # GuestMailUser raus
    assert not any("teams.ms" in a for a in adr)       # Teams raus
    assert not any(a.startswith("sip:") for a in adr)  # nur SMTP


def test_parse_leer_und_kaputt():
    assert exo_mailusers._parse("") == []
    assert exo_mailusers._parse("kein json") == []


# ── Domänenregel → DIREKT wirkt auch bei eingeschalteter Option ──────────────
# Befund 02.12.2026 (Raspi, Direktversand-Probe): Domänenregel „extern.de →
# Selbst zustellen“ bei PER_RECIPIENT_ROUTING=True ging trotzdem über EXO.
# DIREKT hat keine Postfächer; die MailUser-Prüfung schickte jeden an EXO.

def test_domaenenregel_direkt_wirkt_trotz_per_empfaenger(monkeypatch):
    import direktversand
    monkeypatch.setattr(direktversand, "aktiv", lambda: True)
    _fake_settings(monkeypatch, {**_ROUTES, "PER_RECIPIENT_ROUTING": True,
                                 "DOMAIN_ROUTES": {"example.com": "onprem",
                                                   "partner.firma.de": domain_routing.DIREKT}})
    assert domain_routing.route_fuer_empfaenger("wer@partner.firma.de") == domain_routing.DIREKT
    # Die Option wirkt für Postfach-Ziele unverändert weiter.
    assert domain_routing.route_fuer_empfaenger("alexander@example.com") == domain_routing.EXO
    g = domain_routing.gruppiere(["wer@partner.firma.de", "maxm@example.com"])
    assert g == {domain_routing.DIREKT: ["wer@partner.firma.de"], "onprem": ["maxm@example.com"]}


def test_direkt_ausgeschaltet_bleibt_rueckfall_auf_exo(monkeypatch):
    import direktversand
    monkeypatch.setattr(direktversand, "aktiv", lambda: False)
    _fake_settings(monkeypatch, {**_ROUTES, "PER_RECIPIENT_ROUTING": True,
                                 "DOMAIN_ROUTES": {"partner.firma.de": domain_routing.DIREKT}})
    assert domain_routing.route_fuer_empfaenger("wer@partner.firma.de") == domain_routing.EXO
