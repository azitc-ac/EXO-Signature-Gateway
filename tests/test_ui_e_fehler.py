"""Mail-Routing und Anbindung & Lizenzen: Speicherwache, Wirkung der Regeln, Rückweg, Texte zum Verbinden."""
import json
import re
from pathlib import Path

import pytest

pytest.importorskip("playwright")
pytest.importorskip("uvicorn")

from test_ui_browser import browser, seite, server  # noqa: F401,E402

VORLAGEN = Path(__file__).resolve().parent.parent / "app" / "webui" / "templates"
TENANT = "11111111-2222-3333-4444-555555555555"

# Knopf → (Feld, neuer Wert) — je Abschnitt eine Änderung
WACHEN = {
    "ziel-btn": ("neu-ziel-host", "mail.firma.at"),
    "tenant-route-btn": ("neu-tenant-id", TENANT),
    "route-btn": ("neu-route-domain", "firma.at"),
    "extern-btn": ("extern-ziel", "direkt"),
    "direkt-btn": ("direkt-helo", "mail.firma.at"),
}


def _stand(**anders):
    d = {"ok": True, "ziele": [], "routen": {}, "tenant_routen": {}, "extern_route": "",
         "direkt": {"aktiv": False, "modus": "smarthost", "helo": "alt.firma.at", "aussen_ip": "", "smarthost": "",
                    "smarthost_port": 587, "smarthost_user": "", "hat_passwort": False},
         "direkt_status": {}, "dkim": [], "per_recipient": False, "mailuser": {},
         "coex": {"gateway_name": "EXO-Gateway", "source_ip": "", "servers": [], "bereit": False}, "coex_stats": {}}
    d.update(anders)
    return d


def _antwort(daten, status=200):
    return lambda r: r.fulfill(status=status, content_type="application/json", body=json.dumps(daten))


def _routing(seite, stand, anker="weiterleitungsziele", **kw):
    """Seite mit aufgedecktem `anker` — die Formulare stehen sonst hinter „Ausnahme anlegen“ bzw. dem Schalter."""
    def vorher(pg):
        pg.route("**/api/relay/liste*", lambda r: r.fulfill(
            status=200, content_type="application/json", body=json.dumps(stand)))
        pg.route("**/api/direkt/probe", _antwort({"ok": True, "aktiv": False, "stand": {}}))
    pg = seite("/settings/routing#" + anker, vorher=vorher, **kw)
    pg.wait_for_load_state("load")
    pg.wait_for_function("document.getElementById('direkt-helo').value === 'alt.firma.at'")
    return pg


def _setze(pg, feld, wert):
    pg.evaluate("""([id, w]) => { const e = document.getElementById(id); e.value = w;
                   e.dispatchEvent(new Event('input', {bubbles: true}));
                   e.dispatchEvent(new Event('change', {bubbles: true})); }""", [feld, wert])


def _gesperrt(pg, knopf):
    return pg.evaluate("id => document.getElementById(id).disabled", knopf)


# ── Speicherwache ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("knopf", WACHEN)
def test_jeder_speichern_knopf_merkt_eine_aenderung(seite, knopf):  # noqa: F811
    pg = _routing(seite, _stand())
    assert _gesperrt(pg, knopf), "ohne Änderung gibt es nichts zu speichern"
    _setze(pg, *WACHEN[knopf])
    assert not _gesperrt(pg, knopf)
    assert "noch nicht gespeichert" in pg.inner_text(f"#{knopf}-hinweis")
    assert [k for k in WACHEN if not _gesperrt(pg, k)] == [knopf], "nur der eigene Abschnitt ist offen"


def test_speichern_eines_abschnitts_laesst_offene_eingaben_stehen(seite):  # noqa: F811
    """Nach jedem Speichern lädt die Seite den Stand neu; Ungespeichertes in anderen Abschnitten bleibt."""
    stand = _stand()
    pg = _routing(seite, stand)

    def gespeichert(r):
        stand["routen"] = {"firma.at": "exo"}
        r.fulfill(status=200, content_type="application/json", body='{"ok": true}')
    pg.route("**/api/relay/route", gespeichert)
    _setze(pg, "direkt-helo", "neu.firma.at")
    _setze(pg, "extern-ziel", "direkt")
    _setze(pg, "neu-route-domain", "firma.at")
    pg.evaluate("document.getElementById('route-btn').click()")
    pg.wait_for_selector("#routen-body code")
    assert _gesperrt(pg, "route-btn"), "gespeichert, das Formular ist wieder leer"
    assert pg.input_value("#direkt-helo") == "neu.firma.at" and not _gesperrt(pg, "direkt-btn")
    assert pg.input_value("#extern-ziel") == "direkt" and not _gesperrt(pg, "extern-btn")


@pytest.mark.parametrize("ok", [True, False])
def test_selbst_zustellen_meldet_ob_gespeichert_wurde(seite, ok):  # noqa: F811
    stand = _stand()
    pg = _routing(seite, stand, anker="direkt-helo")
    pg.locator("#direkt-aktiv").check()

    def antwort(r):
        if ok:
            stand["direkt"] = {**stand["direkt"], "helo": "neu.firma.at"}
        r.fulfill(status=200 if ok else 400, content_type="application/json",
                  body=json.dumps({"ok": ok, "error": "" if ok else "HELO-Name ist ungültig"}))
    pg.route("**/api/direkt/einstellungen", antwort)
    _setze(pg, "direkt-helo", "neu.firma.at")
    pg.click("#direkt-btn")
    pg.wait_for_selector("#direkt-result:visible")
    pg.wait_for_timeout(300)
    assert _gesperrt(pg, "direkt-btn") is ok
    assert pg.input_value("#direkt-helo") == "neu.firma.at"


@pytest.mark.parametrize("feld, knopf", [("probe-postfach", "probe-postfach-btn"), ("probe-extern", "probe-extern-btn")])
def test_probe_knopf_ist_nach_dem_speichern_wieder_gesperrt(seite, feld, knopf):  # noqa: F811
    pg = _routing(seite, _stand(), anker=feld)
    pg.route("**/settings", lambda r: r.fulfill(status=200, content_type="application/json", body='{"ok": true}')
             if r.request.method == "POST" else r.continue_())
    _setze(pg, feld, "probe@firma.at")
    pg.click(f"#{knopf}")
    pg.wait_for_function("id => document.getElementById(id).textContent.includes('✓')",
                         arg=feld + "-result")
    pg.wait_for_timeout(200)
    assert _gesperrt(pg, knopf)


# ── Regel auf „Selbst zustellen“ ─────────────────────────────────────────────

def _regeln(aktiv):
    s = _stand(routen={"firma.at": "direkt"}, tenant_routen={TENANT: "direkt"}, extern_route="direkt")
    s["direkt"]["aktiv"] = aktiv
    return s


def test_ruhende_regel_sagt_dass_sie_nicht_wirkt_und_wohin_die_post_geht(seite):  # noqa: F811
    pg = _routing(seite, _regeln(False))
    for ort, folge in (("#routen-body", "Exchange Online"), ("#extern-ruht", "Exchange Online"),
                       ("#tenant-routen-body", "abgewiesen")):
        text = pg.inner_text(ort)
        assert "wirkt noch nicht" in text and "Selbst zustellen" in text and folge in text, (ort, text)
        assert pg.locator(f'{ort} a[href="#selbst-zustellen"]').count() == 1
    assert pg.locator("#selbst-zustellen").count() == 1


def test_wirkende_regel_traegt_keine_warnung(seite):  # noqa: F811
    pg = _routing(seite, _regeln(True))
    assert pg.locator(".regel-ruht").count() == 0
    assert "Selbst zustellen" in pg.inner_text("#routen-body")


def test_tenant_regel_waehlt_kein_ziel_vor(seite):  # noqa: F811
    pg = _routing(seite, _stand(), anker="neu-tenant-id")
    assert pg.input_value("#neu-tenant-ziel") == ""
    assert "Zielserver wählen" in pg.evaluate("document.getElementById('neu-tenant-ziel').selectedOptions[0].text")
    gesendet = []
    pg.route("**/api/relay/tenant-route", lambda r: (gesendet.append(1), r.abort()))
    _setze(pg, "neu-tenant-id", TENANT)
    pg.click("#tenant-route-btn")
    pg.wait_for_selector("#neu-tenant-result:visible")
    assert not gesendet, "ohne gewähltes Ziel wird nichts gespeichert"


# ── Rückweg ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("modus, zustand, text", [
    ("smtp", "ok", "SMTP Port 25"), ("", "ok", "SMTP Port 25"),
    ("graph", "ok", "Graph-only"), ("graph_plus", "ok", "Graph++"),
    ("imap", "ok", "Graph++"),                 # Altname: zeigt, was wirklich gilt
    ("addin", "warnung", "keine Post"),
])
def test_rueckweg_zeigt_den_eigenen_stand(seite, monkeypatch, modus, zustand, text):  # noqa: F811
    import settings_store
    monkeypatch.setitem(settings_store._data, "REINJECT_MODE", modus)
    pg = _routing(seite, _stand())
    # Bei den Regeln steht der Modus nur, wenn dort keine wirkt; sonst steht der Stand oben in „Rückweg“.
    # Gespeicherte Ausnahmen ohne Wirkung: tests/test_ausnahmen_karte.py.
    assert pg.locator("#regeln-rueckweg").count() == (0 if zustand == "ok" else 1)
    zeile = pg.locator("#rueckweg-stand" if zustand == "ok" else "#regeln-rueckweg")
    assert zeile.get_attribute("data-zustand") == zustand
    assert text in zeile.inner_text()
    assert zeile.locator('a[href="/setup#step-mode"]').count() == 1


@pytest.mark.parametrize("modus, umgeleitet", [("smtp", True), ("graph", False), ("graph_plus", False)])
def test_domaenenregel_wirkt_nur_im_rueckweg_smtp(monkeypatch, modus, umgeleitet):
    """Die Zusage der Statuszeile am Zustellweg gemessen."""
    import domain_routing
    import reinject
    import settings_store

    class Weiter(Exception):
        pass

    def gruppiere(_):
        raise Weiter
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: modus)
    monkeypatch.setattr(domain_routing, "gruppiere", gruppiere)
    monkeypatch.setattr(domain_routing, "ziele", lambda: (_ for _ in ()).throw(KeyError("nicht umgeleitet")))
    with pytest.raises(Weiter if umgeleitet else KeyError):
        reinject._senden("max@firma.at", ["eva@contoso.example"], b"Subject: x\r\n\r\nx\r\n")


# ── Lizenz & Konto ─────────────────────────────────────────────────────

def test_verbinden_beschreibt_genau_einen_weg():
    t = (VORLAGEN / "settings_connect.html").read_text(encoding="utf-8")
    ab = t.index("{% else %}", t.index('onclick="hubDisconnect()"'))
    teil = re.sub(r"\s+", " ", t[ab:t.index('id="hub-gwid"', ab)])
    assert "trägst du den erhaltenen API-Key ein" not in teil
    assert "trägt das Gateway den Zugang selbst ein" in teil
    assert "Den API-Key trägst du nur ein, wenn" in teil


def _konto(seite, modus, karte, **mehr):
    def vorher(pg):
        pg.route("**/api/hub/billing/me", _antwort({"ok": True, "billing_mode": modus, "balance_cents": 0,
                                                    "stripe_enabled": True, "ledger": [], **mehr}))
        pg.route("**/api/hub/billing/auto", _antwort({
            "ok": True, "stripe_enabled": True, "enabled": karte, "brand": "visa", "last4": "4242", "exp": "12/34"}))
        # Zustand „angebunden“ ohne echte Anbindung
        pg.route("**/settings/connect", lambda r: (lambda a: r.fulfill(
            response=a, body=a.text().replace("var _HUB_REGISTERED = false", "var _HUB_REGISTERED = true").replace(
                'id="zahlungsmittel" style="margin-bottom:18px" hidden>', 'id="zahlungsmittel">')))(r.fetch()))
    pg = seite("/settings/connect", vorher=vorher)
    pg.wait_for_function("document.getElementById('acct-badge').textContent !== '…'")
    return pg


@pytest.mark.parametrize("modus,karte,da,fehlt", [
    ("prepaid", False, ["Karte hinterlegen", "wird nichts abgebucht"], ["Karte entfernen", "Rechnung"]),
    ("prepaid", True, ["VISA •••• 4242", "Karte ersetzen", "Karte entfernen"], ["Noch keine"]),
    ("invoice", False, ["auf Rechnung", "nicht nötig"], ["Karte hinterlegen", "Noch keine"]),
    ("invoice", True, ["auf Rechnung", "Karte entfernen"], ["Karte ersetzen"]),
], ids=["ohne karte", "mit karte", "rechnung", "rechnung mit alter karte"])
def test_karte_zeigt_was_gilt(seite, modus, karte, da, fehlt):  # noqa: F811
    pg = _konto(seite, modus, karte)
    assert pg.is_visible("#acct-einzug") == (modus != "invoice"), "wer auf Rechnung zahlt, liest nichts vom Einzug"
    if modus == "invoice":
        pg.set_viewport_size({"width": 390, "height": 800})
        pg.wait_for_timeout(400)
        assert not pg.locator("#acct-einzug .hint-mehr, #acct-einzug a, #acct-einzug button").locator("visible=true").count(), "verwaistes „mehr“"
    text = pg.inner_text("#acct-karte")
    assert all(w in text for w in da) and not any(w in text for w in fehlt), text


def test_zahlungskarte_kennt_kein_guthaben(seite):  # noqa: F811
    text = _konto(seite, "prepaid", True, ledger=[{"ts": "2026-12-28T09:00:00+00:00", "kind": "topup", "delta_cents": 1190},
                                                  {"ts": "2026-12-28T09:00:01+00:00", "kind": "cert", "delta_cents": -1190}]).evaluate(
        "document.getElementById('zahlungsmittel').textContent")
    assert not re.search(r"guthaben|auflad|prepaid|undefined|NaN", text, re.I), text
    assert "Zahlung" in text and "+11,90" in text and "−11,90" in text


def test_konto_fuer_die_rueckzahlung_wird_gesendet(seite):  # noqa: F811
    pg = _konto(seite, "prepaid", True, rueckzahlungen=[{"cents": 1190, "zustand": "konto", "grund": "x", "seit": "2026-12-28"},
                                                        {"cents": 500, "zustand": "offen", "grund": "x", "seit": "2026-12-28"}])
    text = pg.inner_text("#acct-rueckzahlung").replace("\xa0", " ")
    assert "11,90 € nimmt deine Karte nicht mehr an" in text and "5,00 € gehen auf deine Karte zurück" in text
    gesendet = []
    pg.route("**/api/hub/billing/refund", lambda r: (gesendet.append(r.request.post_data_json), _antwort(
        {"ok": True, "refund": {"manual_cents": 1190}})(r)))
    pg.click("text=Konto senden")
    pg.wait_for_timeout(200)
    assert gesendet == [], "leere Pflichtfelder dürfen nicht abgeschickt werden"
    pg.fill("#rz-iban", "DE02120300000000202051")
    pg.fill("#rz-inhaber", "Max Mustermann")
    pg.click("text=Konto senden")
    pg.wait_for_function("document.getElementById('acct-msg').textContent.includes('Link in der Mail')")
    assert gesendet == [{"bank_account": {"iban": "DE02120300000000202051", "holder": "Max Mustermann"}}]


def test_ohne_offene_rueckzahlung_kein_hinweis(seite):  # noqa: F811
    assert not _konto(seite, "prepaid", True, rueckzahlungen=[]).is_visible("#acct-rueckzahlung")


def test_alte_sprungmarke_fuehrt_zur_zahlungskarte():
    t = (VORLAGEN / "settings_connect.html").read_text(encoding="utf-8")
    ab = t.index('id="zahlungsmittel"')
    assert 'id="guthaben"' in t[ab:ab + 300]
