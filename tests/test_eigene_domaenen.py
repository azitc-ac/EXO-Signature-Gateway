"""Eine Domäne, deren Postfächer alle im lokalen Exchange liegen, gehört trotzdem zum Tenant.

Aus den Exchange-Online-Postfächern allein ist sie nicht zu erkennen: Geräte bekämen 550, Post an sie ginge auf die
Route für externe Empfänger, und der Notfall-Eingang wiese sie ab."""
import json

import pytest

import domain_routing
import exo_mailboxes
import notbetrieb_rechte
import relay_hosts
import relay_stats
import sende_identitaeten
import settings_store
import setup_wizard
import smtp_relay

CLOUD, LOKAL = "firma-a.example", "firma-b.example"
IP = "10.99.0.30"


@pytest.fixture
def anlage(monkeypatch, tmp_path):
    """Cloud-Postfach in A, Hybrid-Nutzer und Per-Empfänger-Liste in B; echte Dateien, echter Zwischenspeicher."""
    werte = {"SMTP_RELAY_ENABLED": True, "TENANT_DOMAIN": "firma.onmicrosoft.com", "REINJECT_MODE": "smtp",
             "ONPREM_MAILUSERS": [f"lager@{LOKAL}", "gast@fremd.example"], "RELAY_TARGETS": {"aussen": {"host": "mx.example"}},
             "EXTERN_ROUTE": "aussen"}
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte.get(k))
    monkeypatch.setattr(exo_mailboxes, "_cache", [
        {"primary": f"chef@{CLOUD}", "addresses": [f"chef@{CLOUD}"], "type": "UserMailbox"},
        {"primary": f"max@{LOKAL}", "addresses": [f"max@{LOKAL}"], "type": exo_mailboxes.HYBRID_TYP}])
    datei = tmp_path / "accepted_domains.json"
    datei.write_text(json.dumps({"ok": True, "domaenen": [CLOUD, "Firma-B.example"]}), "utf-8")
    monkeypatch.setattr(setup_wizard, "_DOMAENEN_DATEI", datei)
    monkeypatch.setattr(setup_wizard, "_domaenen_cache", None)
    monkeypatch.setattr(relay_hosts, "DB_PATH", tmp_path / "relay_hosts.db")
    relay_hosts.speichern(IP, kommentar="Kopierer")
    werte["_datei"] = datei
    return werte


def test_geraet_mit_absender_aus_rein_lokaler_domaene(anlage):
    assert smtp_relay.pruefe(f"kopierer@{LOKAL}", [f"chef@{CLOUD}"], IP)[0]
    assert smtp_relay.pruefe("kopierer@fremd.example", [f"chef@{CLOUD}"], IP)[2].startswith("550")


@pytest.mark.parametrize("ziel, erlaubt", [(f"max@{LOKAL}", True), (f"lager@{LOKAL}", True),
                                           (f"gibtesnicht@{LOKAL}", False), ("gast@fremd.example", False)])
def test_geraet_nur_intern_erreicht_lokale_postfaecher_aber_nichts_fremdes(anlage, ziel, erlaubt):
    """`gast@` ist die fremde Zweitadresse eines externen Benutzers: bekannt, aber kein internes Ziel."""
    assert smtp_relay.pruefe(f"kopierer@{CLOUD}", [ziel], IP)[0] is erlaubt
    assert relay_stats.geht_nach_aussen([ziel]) is not erlaubt


def test_sende_identitaet_nur_intern_erreicht_lokale_postfaecher(anlage):
    ident = {"name": "scanner", "aktiv": True, "extern": False, "absender": ""}
    pruefe = lambda ziel: sende_identitaeten.pruefe(ident, f"scanner@{LOKAL}", [ziel])          # noqa: E731
    assert pruefe(f"max@{LOKAL}")[0], pruefe(f"max@{LOKAL}")
    assert not pruefe("gast@fremd.example")[0]


def test_post_an_die_lokale_domaene_nimmt_nicht_die_externe_route(anlage):
    assert domain_routing.route_fuer_empfaenger(f"max@{LOKAL}") == domain_routing.EXO
    assert domain_routing.route_fuer_empfaenger("wer@fremd.example") == "aussen"


def test_ohne_domaenenliste_gilt_was_die_postfaecher_hergeben(anlage):
    anlage["_datei"].unlink()
    assert smtp_relay._eigene_domaenen() == {CLOUD, "firma.onmicrosoft.com"}


def test_ohne_postfachliste_bleibt_es_bei_spaeter_erneut(anlage, monkeypatch):
    """Nur lokale Adressen bekannt: Jedes Cloud-Postfach gälte als fremd (550 statt 451)."""
    monkeypatch.setattr(exo_mailboxes, "_cache", [m for m in exo_mailboxes._cache if m["type"] == exo_mailboxes.HYBRID_TYP])
    assert smtp_relay.pruefe(f"kopierer@{CLOUD}", [f"chef@{CLOUD}"], IP)[2].startswith("451")
    assert relay_stats.geht_nach_aussen([f"chef@{CLOUD}"]) is None


# ── Notfall-Eingang ──────────────────────────────────────────────────────────

def _abbild(**mehr):
    return notbetrieb_rechte.parse(json.dumps({
        "konten": [{"primary": f"chef@{CLOUD}", "upn": f"chef@{CLOUD}", "typ": "UserMailbox"}],
        "extern": [{"adresse": f"max@{LOKAL}", "aliase": [f"max@{LOKAL}"], "name": "Max", "art": "extern",
                    "ziel": f"max@{LOKAL}"}], **mehr}))["empfaenger"][0]


def test_notfall_eingang_kennt_postfaecher_rein_lokaler_domaenen():
    assert _abbild()["aliase"] == [] and _abbild()["onprem"] is False                  # Abbild von vorher
    e = _abbild(domaenen=[CLOUD, "Firma-B.example"])
    assert e["onprem"] is True and e["aliase"] == [f"max@{LOKAL}"]
    assert _abbild(domaenen=LOKAL)["onprem"] is True                                   # ein Element kommt als Text
    s = notbetrieb_rechte._ps_script("app", "firma.onmicrosoft.com")
    assert "Get-AcceptedDomain" in s and "domaenen = $domaenen" in s and "ExternalRelay" not in s


# ── Auffrischen ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("antwort", [{"ok": True, "domaenen": []}, {"ok": True, "domaenen": None}, {"ok": False, "error": "x"}])
def test_leerer_abruf_ueberschreibt_den_guten_stand_nicht(anlage, monkeypatch, antwort):
    monkeypatch.setattr(setup_wizard, "_run_verify_ps", lambda body: antwort)
    assert CLOUD in setup_wizard.list_accepted_domains(refresh=True)["domaenen"]
    assert CLOUD in anlage["_datei"].read_text("utf-8")


def test_taeglich_aufgefrischt_ausser_bei_nur_notbetrieb(anlage, monkeypatch):
    import scheduler
    rufe = []
    monkeypatch.setattr(setup_wizard, "list_accepted_domains", lambda refresh=False: rufe.append(refresh) or {"ok": True})
    monkeypatch.setattr(settings_store, "nur_notbetrieb", lambda: True)
    scheduler._job("_refresh_domaenen", scheduler._refresh_domaenen)
    assert rufe == []
    monkeypatch.setattr(settings_store, "nur_notbetrieb", lambda: False)
    scheduler._job("_refresh_domaenen", scheduler._refresh_domaenen)
    assert rufe == [True] and scheduler._last_domaenen_run > 0
