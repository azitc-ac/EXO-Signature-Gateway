"""„N Einstellungen weichen vom Standard ab“: jede Einstellungsseite markiert über den gemeinsamen Schalter, was nicht auf dem
Standard steht, auch die immer sichtbaren Felder. Ein Klick blendet Verborgenes ein, jedes Feld nennt seinen Standard."""
import re
from pathlib import Path

import pytest

import einstellungen_register as reg
import settings_store
from test_ui_browser import browser, seite, server  # noqa: F401

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"
URL = {"settings.html": "/settings", "settings_routing.html": "/settings/routing", "exchange_lokal.html": "/settings/exchange-lokal",
       "settings_connect.html": "/settings/connect", "betrieb.html": "/settings/betrieb", "settings_signature.html": "/settings/signature",
       "settings_smime.html": "/settings/smime", "abwesenheit.html": "/abwesenheit", "mailboxes.html": "/mailboxes",
       "relay.html": "/relay", "notbetrieb.html": "/notbetrieb", "setup.html": "/setup"}
SCHALTER = '{% include "_erweitert_schalter.html" %}'


def _mit_teilen(name: str, gesehen: tuple = ()) -> str:
    """Eine Vorlage samt ihren eingebundenen Teilen (ein Teil nennt sich im Kommentar oft selbst)."""
    text = (VORLAGEN / name).read_text(encoding="utf-8")
    for teil in re.findall(r'\{%-?\s*(?:include|from)\s+"([^"]+)"', text):
        if teil not in ("_erweitert_schalter.html", name, *gesehen) and (VORLAGEN / teil).exists():
            text += _mit_teilen(teil, (*gesehen, name))
    return text


def _felder():
    return [f for wert in reg.FELD.values() for f in (wert.values() if isinstance(wert, dict) else [wert])]


def _steht_in(feld: str, text: str) -> bool:
    return f'{"name" if feld.startswith("name=") else "id"}="{feld.removeprefix("name=")}"' in text


def test_jede_seite_mit_einstellungen_nutzt_den_gemeinsamen_schalter():
    ohne = {}
    for datei in sorted(VORLAGEN.glob("[!_]*.html")):
        text = _mit_teilen(datei.name)
        treffer = [f for f in _felder() if _steht_in(f, text)]
        if treffer and SCHALTER not in datei.read_text(encoding="utf-8"):
            ohne[datei.name] = treffer
    assert not ohne, f"Seite mit Einstellungen, aber ohne den Schalter, der Abweichungen markiert: {ohne}"
    mit = {d.name for d in VORLAGEN.glob("[!_]*.html") if SCHALTER in d.read_text(encoding="utf-8")}
    assert mit == set(URL), "Seite mit Schalter, die der Browser-Test nicht aufruft"


_LAGE = """() => { const aus = {};
  document.querySelectorAll('.abweichend-marke').forEach(m => { aus[m.dataset.feld] = !m.hidden; });
  return aus; }"""


def _seiten_mit_marken(seite, zeigen=("smtp", "graph_plus")):  # noqa: F811
    for weg in zeigen:
        for name, url in URL.items():
            if weg != "smtp" and name != "settings_routing.html":
                continue
            yield weg, name, url


@pytest.fixture
def alles_an(monkeypatch):
    """Funktionen, ohne die ihre Seite nicht zu sehen ist."""
    for k in ("SMTP_RELAY_ENABLED", "ABWESENHEIT_AKTIV", "NOTBETRIEB_AKTIV", "SMIME_ENABLED"):
        monkeypatch.setitem(settings_store._data, k, True)


def _setzen(monkeypatch, weg, werte):
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: weg)
    monkeypatch.setitem(settings_store._data, "REINJECT_MODE", weg)
    for k, v in werte.items():
        monkeypatch.setitem(settings_store._data, k, v)


def test_ab_werk_ist_nichts_markiert_und_jedes_feld_steht_auf_seinem_standard(seite, monkeypatch, alles_an):  # noqa: F811
    """Belegt zugleich die Zuordnung: Ein Feld, das den Standard nicht zeigt, gehört zu einer anderen Einstellung."""
    gesehen, falsch = set(), {}
    for weg, name, url in _seiten_mit_marken(seite):
        _setzen(monkeypatch, weg, {k: settings_store.DEFAULTS[k] for k in reg.FELD})
        pg = seite(url)
        lage = pg.evaluate(_LAGE)
        gesehen |= set(lage)
        if any(lage.values()):
            falsch[name] = [f for f, an in lage.items() if an]
        assert not pg.locator(".abweichend-knopf").is_visible(), name
        # Ein Ereignis ohne Änderung darf keine Marke einblenden.
        nach = pg.evaluate("""() => { document.querySelectorAll('.abweichend-marke').forEach(m => {
              const id = m.dataset.feld;
              const el = id.startsWith('name=') ? document.querySelector('input[name="' + id.slice(5) + '"]:checked') : document.getElementById(id);
              if (el) { const e = new Event('change'); el.onchange = null; el.dispatchEvent(e); } });
            return Array.from(document.querySelectorAll('.abweichend-marke')).filter(m => !m.hidden)
              .map(m => m.dataset.feld + ' → ' + m.textContent); }""")
        if nach:
            falsch[name + " (Anzeige)"] = nach
        pg.context.close()
    assert not falsch, falsch
    # firma-andere: nur mit einer zweiten Exchange-Organisation; einrichtung-teilen: nur mit Anmeldung am Hub
    # (die Seite ohne Anmeldung zeigt stattdessen die Wahl des Hubs, hub-base-select)
    fehlt = set(_felder()) - gesehen - {"firma-andere", "einrichtung-teilen"}
    assert not fehlt, f"id im Register, die auf keiner Seite steht: {sorted(fehlt)}"


def _anders(k):
    v = settings_store.DEFAULTS[k]
    besonders = {"HUB_BASE_URL": "https://hub.firma.at", "SELF_TEMPLATE_KATEGORIEN": ["min"],
                 "NOTBETRIEB_FENSTER": {"mail": 9, "kal_zurueck": 9, "kal_vor": 9}}
    if k in besonders:
        return besonders[k]
    if v is None or isinstance(v, bool):
        return v is False
    return ["192.0.2.7"] if isinstance(v, list) else v + 1 if isinstance(v, int) else "anders"


_BLENDET_AUS = ("NOTIFICATIONS_ENABLED",)


@pytest.mark.parametrize("name", ["settings_signature.html", "settings_smime.html", "settings.html", "betrieb.html", "abwesenheit.html"])
def test_jede_abweichung_ist_markiert_und_gezaehlt(seite, monkeypatch, alles_an, name):  # noqa: F811
    # Schalter, die ganze Bereiche ausblenden, bleiben auf dem Standard: Ausgeblendetes zählt nicht (eigener Test unten).
    _setzen(monkeypatch, "smtp", {k: _anders(k) for k in reg.FELD if k not in _BLENDET_AUS})
    pg = seite(URL[name])
    lage = pg.evaluate(_LAGE)
    nicht = {f for f, an in lage.items() if not an} - {reg.FELD[k] for k in _BLENDET_AUS}
    assert lage and not nicht, nicht
    zahl = sum(lage.values())
    assert pg.locator(".abweichend-knopf").inner_text() == f"{zahl} Einstellungen weichen vom Standard ab"
    pg.context.close()


def test_klick_zeigt_sie_und_standard_nimmt_die_marke_weg(seite, monkeypatch):  # noqa: F811
    _setzen(monkeypatch, "smtp", {**{k: settings_store.DEFAULTS[k] for k in reg.FELD}, "LOG_LEVEL": "DEBUG", "WEBUI_HINTER_TLS_PROXY": True})
    pg = seite("/settings/betrieb")
    pg.evaluate("localStorage.removeItem('advsec_einstellungen'); _initAdv('einstellungen')")
    marke = pg.locator(".abweichend-marke", has_text="Standard: INFO")
    assert not marke.is_visible()
    knopf = pg.locator(".abweichend-knopf")
    assert knopf.inner_text() == "2 Einstellungen weichen vom Standard ab"
    knopf.click()
    marke.wait_for(state="visible")
    assert pg.is_checked("#adv-cb-einstellungen") and pg.locator(".abweichend-marke:visible", has_text="Standard: aus").count() == 1
    pg.select_option("#log-level", "INFO")
    assert not marke.is_visible() and knopf.inner_text() == "1 Einstellung weicht vom Standard ab"
    pg.select_option("#log-level", "DEBUG")
    assert marke.is_visible() and knopf.inner_text().startswith("2 ")
    pg.context.close()


def test_immer_sichtbares_feld_der_signaturseite_ist_ohne_aufklappen_markiert(seite, monkeypatch):  # noqa: F811
    _setzen(monkeypatch, "smtp", {**{k: settings_store.DEFAULTS[k] for k in reg.FELD}, "SENT_ITEMS_UPDATE": True})
    pg = seite("/settings/signature")
    pg.evaluate("localStorage.removeItem('advsec_einstellungen'); _initAdv('einstellungen')")
    assert pg.locator(".abweichend-marke:visible").all_inner_texts() == ["geändert, Standard: aus"]
    pg.uncheck("#sent-items")
    assert pg.locator(".abweichend-marke:visible").count() == 0 and not pg.locator(".abweichend-knopf").is_visible()
    pg.context.close()


@pytest.mark.parametrize("url", sorted(URL.values()))
def test_der_knopf_zaehlt_genau_was_er_zeigen_kann(seite, url):  # noqa: F811
    """Alle Felder als geändert markieren: Nach dem Klick ist jede gezählte Marke zu sehen, auch in zugeklappten Schritten.
    Was eine andere Einstellung ausblendet, wird nicht gezählt, sonst führte der Klick ins Leere."""
    pg = seite(url, breite=1280)
    lage = pg.evaluate("""() => { const m = [...document.querySelectorAll('.abweichend-marke')];
        m.forEach(x => { x.hidden = false; });
        abweichendeZeigen();
        const zahl = parseInt(document.getElementById('abweichend-knopf').textContent, 10) || 0;
        return {alle: m.length, zahl: zahl, sichtbar: m.filter(x => x.getClientRects().length).length}; }""")
    assert lage["alle"] and lage["zahl"] == lage["sichtbar"], lage
