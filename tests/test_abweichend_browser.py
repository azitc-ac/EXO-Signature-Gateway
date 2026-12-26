"""„N Einstellungen weichen vom Standard ab“: Klick blendet sie ein, jedes Feld nennt seinen Standard."""
import pytest

import einstellungen_register as reg
import settings_store
from test_ui_browser import browser, seite, server  # noqa: F401

URL = {"allgemein": "/settings", "mailfluss": "/settings/routing", "exchange-lokal": "/settings/exchange-lokal",
       "lizenz": "/settings/connect", "betrieb": "/settings/betrieb"}
WERTE = {"EXO_ERKENNUNG": "adresse", "UPDATE_CHANNEL": "main", "LOG_LEVEL": "DEBUG", "LOG_TIMEZONE": "Europe/London",
         "GRAPH_MIXED_FORK_MODE": "scoped", "GRAPH_PLUS_EINGANG": "graph", "HUB_BASE_URL": "https://hub.firma.at",
         "SMTP_SUBMIT_HOST": "smtp.firma.at"}


def _anders(k):
    v = settings_store.DEFAULTS[k]
    if k in WERTE:
        return WERTE[k]
    if v is None or isinstance(v, bool):
        return v is False
    return ["192.0.2.7"] if isinstance(v, list) else v + 1 if isinstance(v, int) else "anders"


def _setzen(monkeypatch, schluessel, weg):
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: weg)
    monkeypatch.setitem(settings_store._data, "REINJECT_MODE", weg)
    monkeypatch.setitem(settings_store._data, "NOTIFICATIONS_ENABLED", True)
    for k in schluessel:
        monkeypatch.setitem(settings_store._data, k, _anders(k))


@pytest.mark.parametrize("name, weg", [("allgemein", "smtp"), ("mailfluss", "smtp"), ("mailfluss", "graph"), ("mailfluss", "graph_plus"),
                                       ("exchange-lokal", "smtp"), ("lizenz", "smtp"), ("betrieb", "smtp")])
def test_jedes_feld_ist_da_und_markiert(seite, monkeypatch, name, weg):  # noqa: F811
    felder = {**reg.ERWEITERT[name], **(reg.ERWEITERT_JE_RUECKWEG[weg] if name == "mailfluss" else {})}
    _setzen(monkeypatch, felder, weg)
    pg = seite(URL[name])
    fehlt = [i for i in set(felder.values()) if pg.locator(f"#{i}").count() != 1]
    assert not fehlt, f"id im Register stimmt nicht: {fehlt}"
    assert pg.locator(".abweichend-marke").count() == len(set(felder.values()))
    assert pg.locator(".abweichend-knopf").inner_text().startswith(f"{len(set(felder.values()))} Einstellung")
    pg.context.close()


def test_klick_zeigt_sie_und_standard_nimmt_die_marke_weg(seite, monkeypatch):  # noqa: F811
    _setzen(monkeypatch, ["LOG_LEVEL", "WEBUI_HINTER_TLS_PROXY"], "smtp")
    for k in ("UPDATE_CHANNEL", "LOG_TIMEZONE", "WEBUI_VERTRAUTE_PROXYS"):
        monkeypatch.setitem(settings_store._data, k, settings_store.DEFAULTS[k])
    pg = seite("/settings/betrieb")
    pg.evaluate("localStorage.removeItem('advsec_einstellungen'); _initAdv('einstellungen')")
    marke = pg.locator(".abweichend-marke", has_text="Standard: INFO")
    assert not marke.is_visible()
    knopf = pg.locator(".abweichend-knopf")
    assert knopf.inner_text() == "2 Einstellungen weichen vom Standard ab"
    knopf.click()
    marke.wait_for(state="visible")
    assert pg.is_checked("#adv-cb-einstellungen") and pg.locator(".abweichend-marke", has_text="Standard: aus").is_visible()
    pg.select_option("#log-level", "INFO")
    assert not marke.is_visible()
    pg.select_option("#log-level", "DEBUG")
    assert marke.is_visible()
    pg.context.close()


def test_eine_einstellung_steht_in_der_einzahl(seite, monkeypatch):  # noqa: F811
    for k in reg.ERWEITERT["betrieb"]:
        monkeypatch.setitem(settings_store._data, k, settings_store.DEFAULTS[k])
    pg = seite("/settings/betrieb")
    assert pg.locator(".abweichend-knopf").count() == 0
    monkeypatch.setitem(settings_store._data, "UPDATE_CHANNEL", "main")
    pg.reload()
    assert pg.locator(".abweichend-knopf").inner_text() == "1 Einstellung weicht vom Standard ab"
    assert "Standard: Stabil" in pg.locator(".abweichend-marke").inner_text(timeout=2000) or pg.locator(".abweichend-marke").text_content().endswith("Stabil")
    pg.context.close()
