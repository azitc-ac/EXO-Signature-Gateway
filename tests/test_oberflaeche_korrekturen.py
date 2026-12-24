"""Fehler, die still blieben: ausbleibender Tagesbericht, Signatur statt Banner, verschluckte Anhänge, falscher Bezugsweg."""
import asyncio
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

import config
import graph_client
import notification
import scheduler
import settings_store
import signature_engine

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"
PERSON = graph_client.UserData(displayName="Max Mustermann", mail="max@firma.at")


@pytest.fixture
def werte(tmp_path, monkeypatch):
    monkeypatch.setattr(settings_store, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(settings_store, "_data", {})
    settings_store.init()
    return settings_store.update


# ── Tagesbericht ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("absender, empfaenger, erwartet", [
    ("", ["it@firma.at"], True), ("gw@firma.at", ["it@firma.at"], True), ("", [], False)])
def test_tagesbericht_und_startmeldung_auch_mit_automatischem_absender(werte, monkeypatch, absender, empfaenger, erwartet):
    werte({"NOTIFICATION_MAILBOX": absender, "NOTIFICATION_RECIPIENTS": empfaenger, "DAILY_REPORT_ENABLED": True})
    assert notification.versand_moeglich() is erwartet
    gesendet = []
    monkeypatch.setattr(notification, "send_startup_notification", lambda v: gesendet.append(v))
    scheduler.send_startup_notification("1.0.0")
    assert bool(gesendet) is erwartet
    import abnahme
    assert (abnahme._benachrichtigung()["zustand"] == abnahme.OK) is erwartet


def test_abschalter_der_startmeldung_gilt_weiter(werte, monkeypatch):
    werte({"NOTIFICATION_RECIPIENTS": ["it@firma.at"], "NOTIFY_STARTUP": False})
    monkeypatch.setattr(notification, "send_startup_notification", lambda v: pytest.fail("abgeschaltet"))
    scheduler.send_startup_notification("1.0.0")


@pytest.mark.parametrize("utc, faellig", [((2, 29), False), ((2, 30), True)])
def test_tageslauf_zur_angezeigten_uhrzeit(werte, monkeypatch, utc, faellig):
    """08:00 in Indien (ohne Sommerzeit) ist 02:30 UTC; der Container läuft auf UTC."""
    werte({"DAILY_REPORT_TIME": "08:00", "LOG_TIMEZONE": "Asia/Kolkata"})
    fest = datetime.now(timezone.utc).replace(hour=utc[0], minute=utc[1], second=0, microsecond=0)

    class Uhr(datetime):
        @classmethod
        def now(cls, tz=None):
            return fest.astimezone(tz) if tz else fest.replace(tzinfo=None)
    monkeypatch.setattr(scheduler, "datetime", Uhr)
    assert scheduler._should_run_daily("gestern") is faellig
    assert scheduler._should_run_daily(fest.strftime("%Y-%m-%d")) is False


# ── Banner und Kampagnen ──────────────────────────────────────────────────────

@pytest.fixture
def vorlagen(tmp_path, monkeypatch, werte):
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "signature.html").write_text("<p>STANDARDSIGNATUR</p>", encoding="utf-8")
    (tmp_path / "Sommer.html").write_text("<p>Sommeraktion</p>", encoding="utf-8")
    signature_engine._reload_env()
    yield tmp_path
    signature_engine._reload_env()


def test_fehlender_banner_wird_nicht_zur_zweiten_signatur(vorlagen):
    da = signature_engine.zusatz_teile({"banner": {"vorlage": "Sommer"}}, PERSON)
    assert "Sommeraktion" in da[0]["html"]
    assert signature_engine.zusatz_teile({"banner": {"vorlage": "weg"}, "disclaimer": {"vorlage": "auch-weg"}}, PERSON) == []
    assert "STANDARDSIGNATUR" in signature_engine.render(PERSON, "weg")[0], "für die Signatur bleibt der Rückfall"


def test_umbenennen_zieht_kampagnen_nach_und_loeschen_nennt_die_verwendung(vorlagen, werte):
    from webui.routen import vorlagen as v
    werte({"BANNER_CAMPAIGNS": [{"id": "kmp_1", "name": "Aktion", "banner": "Sommer"}, {"id": "kmp_2", "name": "B", "banner": "Anderer"}],
           "TEMPLATE_POLICIES": {"banner": "Sommer"}})
    settings_store.aendern("MAILBOX_CONFIG", lambda _: {"a@firma.at": {"sig": True, "banner_template": "Sommer"}})
    assert v._verwendung("Sommer") == ["Kampagne „Aktion“", "Standardrichtlinie", "1 Postfach"] and v._verwendung("frei") == []
    assert v._vorlagenverweise_umbenennen("Sommer", "Herbst")["Kampagnen"] == 1
    assert [c["banner"] for c in settings_store.get("BANNER_CAMPAIGNS")] == ["Herbst", "Anderer"]
    assert v._verwendung("Sommer") == [] and len(v._verwendung("Herbst")) == 3


# ── Portal, Bestellung ────────────────────────────────────────────────────────

def test_portal_weist_mehr_als_fuenf_anhaenge_ab(monkeypatch):
    from fastapi import HTTPException
    from webui.routen import portal
    monkeypatch.setattr(portal.portal_store, "get_message", lambda t: {"token": t})
    monkeypatch.setattr(portal.portal_store, "is_expired", lambda m: False)
    monkeypatch.setattr(portal, "_portal_check_access", lambda t, r: None)

    with pytest.raises(HTTPException) as e:
        asyncio.run(portal.portal_reply("x", {"text": "Hallo", "attachments": [{"name": f"{i}.txt", "data": "YQ=="} for i in range(6)]}, None))
    assert e.value.status_code == 400 and "5" in e.value.detail


@pytest.mark.parametrize("start, ende, fehler", [("", "", True), ("2099-10-13", "", True), ("", "2099-10-31", True), ("2099-10-13", "2099-10-31", False)])
def test_zeitraum_braucht_beide_daten(werte, start, ende, fehler):
    import abwesenheit
    from webui.routen.selfservice import _synth_setting
    assert bool(abwesenheit.zeitraum_fehler(_synth_setting("scheduled", start, ende, "", ""))) is fehler
    assert abwesenheit.zeitraum_fehler(_synth_setting("alwaysEnabled", start, ende, "", "")) == ""


def test_bestellung_nur_ueber_den_gespeicherten_bezugsweg(werte):
    from fastapi import HTTPException
    from webui.routen import smime

    class Anfrage:
        async def json(self):
            return {"bezugsweg": "castle_acme"}
    settings_store.aendern("CA_USER_CONFIG", lambda _: {"a@firma.at": {"backend": "assisted_manual"}})
    with pytest.raises(HTTPException) as e:
        asyncio.run(smime.api_acme_initiate(Anfrage(), "a@firma.at", user="admin"))
    assert e.value.status_code == 409 and "nicht gespeichert" in e.value.detail


# ── Vorlagen ──────────────────────────────────────────────────────────────────

def _text(name):
    return (VORLAGEN / name).read_text(encoding="utf-8")


def test_jedes_gespeicherte_feld_der_aussteller_karte_gibt_den_knopf_frei():
    t = _text("settings_smime.html")
    wache = re.search(r'id="smime-aussteller-btn" data-wache="([^"]+)"', t).group(1).split(",")
    assert {"trust-unknown-manuell", "trust-unknown-auto"} <= set(wache) and all(f'id="{w}"' in t for w in wache)


def test_domainfeld_gehoert_nicht_zu_den_abrechnungsdaten():
    assert "cert-domain-input" not in re.search(r'data-wache="(cert-bill[^"]+)"', _text("settings_connect.html")).group(1)


def test_neuer_baustein_nach_uebernahme_mit_eigener_kennung():
    t = _text("template_editor.html")
    assert re.search(r"blocks = neuIds\(d\.meta\.blocks\);\s*(?:_entwurfDa = true;\s*)?nextId = zaehler;", t)


def test_kein_verweis_auf_eine_seite_die_es_nicht_gibt():
    """Jeder feste Verweis einer Vorlage führt auf eine vorhandene Route. An einen Verweis mit „/“ am Ende hängt das Skript ein oder zwei Werte."""
    from test_routes import _alle_route_objekte
    pfade = {r.path for r in _alle_route_objekte() if hasattr(r, "path")}
    muster = [re.compile("^" + re.sub(r"\{[^}]+\}", "[^/]+", p) + "$") for p in pfade]
    tot = sorted({(d.name, z) for d in VORLAGEN.glob("*.html") for z in re.findall(r'href="(/[a-zA-Z0-9/_.-]*)', d.read_text(encoding="utf-8"))
                  if not z.startswith("/static/") and not any(m.match(z) or m.match(z + "x") or m.match(z + "x/x") for m in muster)})
    assert not tot, tot


def test_begruendung_nennt_das_eingestellte_schluesselwort(werte):
    import policies
    import vorschau
    assert vorschau.grund_text(policies.GRUND_NOSIG).startswith("#nosig ")
    werte({"NOSIG_TRIGGER": "#ohne"})
    assert vorschau.grund_text(policies.GRUND_NOSIG).startswith("#ohne ") and vorschau.grund_text("gibt es nicht") == ""
    assert not [t for t in map(vorschau.grund_text, vorschau.GRUND_TEXT) if "{" in t]


def test_postfachpruefung_nennt_den_grund_im_protokoll(caplog):
    import health_check
    with caplog.at_level("INFO"):
        health_check._ergebnis_speichern("max@firma.at", {"smime_cert": {"status": "error", "detail": "Abgelaufen seit 3 Tagen"},
                                                          "signatur": {"status": "ok", "detail": "in Ordnung"}}, puffer={})
    assert "smime_cert: Abgelaufen seit 3 Tagen" in caplog.text and "in Ordnung" not in caplog.text
