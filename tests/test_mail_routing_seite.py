"""Einstellungen → Mailfluss: die Einrichtung ist immer erreichbar.

Domänen-Routing, Direktversand und Hybrid-Koexistenz dürfen nicht nur auf der
SMTP-Relay-Seite oder hinter einem Anzeige-Schalter (DOMAIN_ROUTING_ENABLED,
COEX_ENABLED) einrichtbar sein — der Direktversand wird auch ohne Relay
gebraucht. Funktion (Hauptmenü) und Einrichtung (Einstellungen) sind getrennt.
"""
import re
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
VORLAGEN = WURZEL / "app" / "webui" / "templates"
sys.path.insert(0, str(WURZEL / "app"))


def _karten_koepfe(text):
    """Das öffnende <div> jeder Karte (die Zeile nach `<!-- ── Name ─`)."""
    return re.findall(r"^<!-- ── ([^─]+?) ─.*?\n(<div[^>]*>)", text, re.M)


def test_routing_karten_sind_nie_ausgeblendet():
    """Keine Karte hängt an einem Schalter — sonst wäre die Einrichtung wieder
    nur über einen Umweg erreichbar."""
    text = (VORLAGEN / "settings_routing.html").read_text("utf-8")
    koepfe = _karten_koepfe(text)
    assert [k.split(" (")[0].strip() for k, _ in koepfe] == [
        "Rückweg", "Ausnahmen", "Selbst zustellen", "Verlauf"]
    for name, div in koepfe[:3]:           # „Verlauf“ zeigt sich, sobald es eine Regel gibt
        assert "display:none" not in div and "{%" not in div, (name, div)
    assert "DOMAIN_ROUTING_ENABLED" not in text and "COEX_ENABLED" not in text


def test_reiter_haengt_nicht_am_relay():
    """Der Reiter steht in der Einstellungsleiste ohne Bedingung."""
    nav = (VORLAGEN / "_nav_einstellungen.html").read_text("utf-8")
    zeile = next(z for z in nav.splitlines() if 'href="/settings/routing"' in z)
    assert "Mailfluss" in zeile
    # Bis zum Link selbst — ein {% if %} kann auch in derselben Zeile davor stehen.
    vorher = nav[:nav.index('<li><a href="/settings/routing"')]
    offen = len(re.findall(r"{%\s*if\b", vorher)) - len(re.findall(r"{%\s*endif\b", vorher))
    assert offen == 0, "Der Reiter Mailfluss steht in einem {% if %}-Block"


def test_hauptmenue_markiert_einstellungen():
    base = (VORLAGEN / "base.html").read_text("utf-8")
    zeile = next(z for z in base.splitlines() if 'href="/settings" class=' in z)
    assert "'settings-routing'" in zeile


def test_anzeige_schalter_sind_entfallen():
    import settings_store
    for schluessel in ("DOMAIN_ROUTING_ENABLED", "COEX_ENABLED"):
        assert schluessel in settings_store.OBSOLETE_KEYS, schluessel
        assert schluessel not in settings_store.DEFAULTS, schluessel
    erweitert = (VORLAGEN / "betrieb.html").read_text("utf-8")
    assert "domain-routing-toggle" not in erweitert and "coex-toggle" not in erweitert


def test_direktversand_schnittstelle_im_eigenen_modul():
    """Pfade unverändert, Modul getrennt vom Relay."""
    from webui.routen import mail_routing, relay
    pfade = {r.path for r in mail_routing.router.routes}
    assert {"/settings/routing", "/api/direkt/einstellungen", "/api/direkt/port25-test",
            "/api/direkt/dkim", "/api/direkt/dkim/loeschen", "/api/direkt/dkim/wechseln",
            "/api/direkt/dkim/umstellen", "/api/direkt/dkim/verwerfen",
            "/api/direkt/dns-pruefung"} <= pfade
    assert not any(r.path.startswith("/api/direkt/") for r in relay.router.routes)


def test_dkim_wechseln_ruft_den_gemeinsamen_weg(monkeypatch):
    """Der Knopf „Neuer Schlüssel“ geht über dkim_signatur.schluessel_wechseln —
    nicht über Entfernen und neu Erzeugen (dazwischen ginge Post unsigniert)."""
    import asyncio
    import json
    import dkim_signatur
    from webui.routen import mail_routing
    aufrufe = []
    monkeypatch.setattr(dkim_signatur, "schluessel_wechseln",
                        lambda d: aufrufe.append(d) or {"domain": d, "selektor": "gw202612"})
    monkeypatch.setattr(dkim_signatur, "entfernen", lambda d: aufrufe.append(("weg", d)))

    class Anfrage:
        async def json(self):
            return {"domain": "firma.at"}

    r = asyncio.run(mail_routing.api_direkt_dkim_wechseln(Anfrage(), user="admin"))
    assert json.loads(r.body) == {"ok": True, "eintrag": {"domain": "firma.at", "selektor": "gw202612"}}
    assert aufrufe == ["firma.at"]

    def ablehnen(d):
        raise ValueError("Für firma.at gibt es noch keinen Schlüssel")
    monkeypatch.setattr(dkim_signatur, "schluessel_wechseln", ablehnen)
    r = asyncio.run(mail_routing.api_direkt_dkim_wechseln(Anfrage(), user="admin"))
    assert r.status_code == 400 and json.loads(r.body)["ok"] is False

    seite = (VORLAGEN / "settings_routing.html").read_text("utf-8")
    assert "'/api/direkt/dkim/wechseln'" in seite and "dkimWechseln(" in seite


def test_dkim_umstellen_ruft_die_pruefende_stelle(monkeypatch):
    """„Jetzt umstellen“ geht über dkim_signatur.wechsel_abschliessen (prüft das DNS
    selbst); deren Ablehnung kommt als 409 mit Text an, nicht als Erfolg."""
    import asyncio
    import json
    import dkim_signatur
    from webui.routen import mail_routing
    aufrufe = []
    monkeypatch.setattr(dkim_signatur, "wechsel_abschliessen",
                        lambda d: aufrufe.append(d) or {"domain": d, "selektor": "gw202612"})

    class Anfrage:
        async def json(self):
            return {"domain": "firma.at"}

    r = asyncio.run(mail_routing.api_direkt_dkim_umstellen(Anfrage(), user="admin"))
    assert json.loads(r.body)["ok"] is True and aufrufe == ["firma.at"]

    def ablehnen(d):
        raise ValueError("Der Eintrag gw202612._domainkey.firma.at ist noch nicht zu finden")
    monkeypatch.setattr(dkim_signatur, "wechsel_abschliessen", ablehnen)
    r = asyncio.run(mail_routing.api_direkt_dkim_umstellen(Anfrage(), user="admin"))
    assert r.status_code == 409 and "noch nicht" in json.loads(r.body)["error"]

    seite = (VORLAGEN / "settings_routing.html").read_text("utf-8")
    assert "'/api/direkt/dkim/umstellen'" in seite and "'/api/direkt/dkim/verwerfen'" in seite
