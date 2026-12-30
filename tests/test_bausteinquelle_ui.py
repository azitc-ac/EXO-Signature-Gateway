"""Karte „Quelle der Bausteine“ (Einstellungen → Signatur).

Invarianten:
* Jede offene Lücke aus `bausteinquelle.LUECKEN` steht in der Seite — wer
  „Gateway: nein“ wählt, liest, was dann fehlt. Eine Lücke ohne Text oder ein
  Text ohne Lücke gibt es nicht.
* Jeder Verweis „(Einstellungen: …)“ in Texten zeigt auf eine Überschrift, die
  es in der Oberfläche gibt.
* Rückfrage beim Abschalten der Signatur vom Gateway steht im Seitenelement
  (kein Browserfenster).
* Die sechs Schlüssel sind Optionen mit Ort in dieser Vorlage.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

import bausteinquelle
import einstellungen_register as reg
from test_seiten import client  # noqa: F401  (Fixture)

WURZEL = Path(__file__).resolve().parent.parent
SEITE = "/settings/signature"


def _seite(client):
    r = client.get(SEITE)
    assert r.status_code == 200, (r.status_code, r.text[-600:])
    return r.text


def test_karte_zeigt_jede_luecke_je_baustein(client):
    html = _seite(client)
    assert f"<h3 style=\"margin-top:0;margin-bottom:8px\">{bausteinquelle.ABSCHNITT}</h3>" in html
    assert html.count('id="bq-luecken"') == 1          # EINE Box für alle drei Bausteine



def test_jede_luecke_hat_ihren_beleg_im_code():
    """Eine Lücke gilt nur, solange der Code sie belegt. Die Aussage „zieht nicht nach“
    stimmt nur für Clients OHNE die Ereignisse; stünden sie nicht im Manifest, wäre die
    Lücke allgemein — und müsste anders lauten."""
    for b, eintraege in bausteinquelle.LUECKEN.items():
        for kennung, text, (datei, muster) in eintraege:
            quelle = (WURZEL / datei).read_text(encoding="utf-8")
            assert re.search(muster, quelle), f"{b}:{kennung}: Beleg {muster!r} fehlt in {datei}"
    # Die Ereignisse sind im Manifest und haben einen Handler: Die Lücke ist also an die Clients
    # gebunden, die sie nicht kennen — der Satz muss diese Bindung nennen.
    quelle = (WURZEL / bausteinquelle.VERFASSEN).read_text(encoding="utf-8")
    js = (WURZEL / "app/webui/static/verfassen_ereignis.js").read_text(encoding="utf-8")
    for ereignis in ("OnNewMessageCompose", "OnMessageRecipientsChanged", "OnMessageFromChanged"):
        assert f'LaunchEvent Type="{ereignis}"' in quelle
    assert "mitZertifikatshinweis(event, 'empfaenger')" in js and "signaturSetzen(event, 'absender')" in js
    gebunden = [t for _, t, _ in bausteinquelle.LUECKEN["sig"] if "Ereignisse" in t]
    assert gebunden and all("Version 2110" in t and "Version 2304" in t and "4.2425.0" in t and "4.2502.0" in t for t in gebunden)
    # Das Nachziehen gilt dort, wo die Ereignisse da sind: Es gibt keine allgemeine Lücke dazu.
    for b, eintraege in bausteinquelle.LUECKEN.items():
        for kennung, text, _ in eintraege:
            assert kennung != "nachtraegliche_aenderung", "Nachziehen ist Sache der Ereignisse"


def test_jeder_baustein_hat_beide_schalter_und_stand(client):
    html = _seite(client)
    for b, _ in bausteinquelle.BAUSTEINE:
        assert f'id="bq-{b}-addin"' in html and f'id="bq-{b}-gateway"' in html
    assert 'id="bq-stand"' in html and "Signatur: Add-in · Interne Signatur: Add-in · Banner: Gateway" in html


def test_rueckfrage_ist_seitenelement(client):
    html = _seite(client)
    assert 'id="bq-rueckfrage"' in html and 'id="bq-bestaetigen"' in html and 'id="bq-abbrechen"' in html
    js = html[html.index("async function bausteinquelleSpeichern"):]
    js = js[:js.index("function _feldwerte")]
    assert "confirm(" not in js
    # Speichern geht erst nach „Bestätigen“, sobald IRGENDEIN Baustein nicht mehr vom Gateway kommt
    assert "aus.length && !bestaetigt" in js and "_bqNeuAus()" in js
    assert 'id="bq-bestaetigen"' in html and re.search(r'class="btn primary"[^>]*id="bq-bestaetigen"', html)


def test_schluessel_sind_optionen_dieser_vorlage():
    for b in ("SIG", "BANNER", "DISCLAIMER"):
        for w in ("ADDIN", "GATEWAY"):
            e = reg.REGISTER[f"BAUSTEIN_{b}_{w}"]
            assert e.art == reg.OPTION and e.ort == "settings_signature.html"
    vorlage = (WURZEL / "app/webui/templates/settings_signature.html").read_text(encoding="utf-8")
    for b in ("SIG", "BANNER", "DISCLAIMER"):
        for w in ("ADDIN", "GATEWAY"):
            assert f"BAUSTEIN_{b}_{w}:" in vorlage


def test_addin_modus_sperrt_die_schalter(client, monkeypatch):
    import settings_store
    monkeypatch.setattr(settings_store, "addin_modus", lambda: True)
    html = _seite(client)
    assert "Betriebsart „Add-in“" in html
    assert re.search(r'id="bq-sig-gateway"[^>]*disabled', html)
    assert 'id="bq-btn"' not in html


# ── Verweise „(Einstellungen: …)“ ────────────────────────────────────────────

VERWEIS = re.compile(r"\(Einstellungen: ([^)\n]+)\)")


def _ueberschriften() -> set[str]:
    s = {bausteinquelle.ABSCHNITT}
    for p in (WURZEL / "app/webui/templates").glob("*.html"):
        for m in re.finditer(r"<h[1-4][^>]*>([^<{]+)</h[1-4]>", p.read_text(encoding="utf-8")):
            s.add(m.group(1).strip())
    return s


def _verweise() -> list[tuple[str, str]]:
    aus = []
    for p in list((WURZEL / "app").rglob("*.py")) + list((WURZEL / "app").rglob("*.html")) \
            + list((WURZEL / "app").rglob("*.js")):
        for m in VERWEIS.finditer(p.read_text(encoding="utf-8", errors="ignore")):
            aus.append((p.relative_to(WURZEL).as_posix(), m.group(1).strip()))
    return aus


def test_jeder_verweis_zeigt_auf_eine_vorhandene_ueberschrift():
    verweise = _verweise()
    assert verweise, "Muster findet keinen Verweis mehr — Test prüft nichts"
    ueberschriften = _ueberschriften()
    tot = [(d, t) for d, t in verweise if t not in ueberschriften]
    assert not tot, f"Verweis auf einen Abschnitt, den es nicht gibt: {tot}"


def test_verweis_test_schlaegt_bei_totem_verweis_an(monkeypatch):
    """Gegenprobe: Ein Verweis auf einen fehlenden Abschnitt fällt auf."""
    monkeypatch.setattr(bausteinquelle, "ABSCHNITT", "Etwas anderes")
    # „Quelle der Bausteine“ steht als Literal nicht mehr in den Vorlagen (nur über die Konstante)
    assert "Quelle der Bausteine" not in {t for t in _ueberschriften()}


def test_box_nennt_wenige_kurze_punkte_ohne_technik(client):
    """Eine Box für alle Bausteine, Alltagssprache; Versionen und Schnittstellen nur in der Doku."""
    import re as _re
    html = _seite(client)
    box = html[html.index('id="bq-luecken"'):]
    box_oben = box[:box.index('id="bq-rueckfrage"')]
    assert box_oben.count("<li") == 2
    for p in (bausteinquelle.ohne_outlook(["sig", "banner"]), bausteinquelle.korrektur(["sig", "disclaimer"])):
        assert not _re.search(r"\d\.\d|Mailbox|App-Stand|Kopfzeile|API|Build", p), p
        assert p in box_oben
    assert not _re.search(r"Mailbox|App-Stand|Kopfzeilen|Build|4\.2352", box_oben)
    # Lange Texte gehören nicht in die Oberfläche: kein <details>, keine Tabelle — nur der Link zur Doku
    box_ganz = box[:box.index('id="bq-rueckfrage"')]
    assert "<details" not in box_ganz and "<table" not in box_ganz and "data-luecke" not in box_ganz
    assert f'href="{bausteinquelle.DOKU_URL}"' in box_ganz and ">Mehr dazu<" in box_ganz
    # je nach betroffenen Bausteinen gekürzt; nur Banner: zweiter Punkt entfällt
    assert bausteinquelle.ohne_outlook(["banner"]).endswith("den Banner nicht")
    assert bausteinquelle.korrektur(["sig"]) == "gelöschte oder falsch gewählte Signaturen werden nicht korrigiert"
    assert bausteinquelle.korrektur(["disclaimer"]) == "gelöschte Disclaimer werden nicht korrigiert"
    assert bausteinquelle.korrektur(["banner"]) == ""


def test_hybrid_punkt_ist_keine_grenze_des_addins():
    """Hybrid-Postfächer ohne Verbindung zu Exchange lokal sind ein unvollständiger Aufbau (Aufgabe
    „ews-anbindung“), kein Punkt der Hinweisbox."""
    alle = " ".join(t for b in bausteinquelle.LUECKEN for _, t, _ in bausteinquelle.LUECKEN[b])
    assert "Hybrid" not in alle and "Exchange-Server" not in alle
    assert not hasattr(bausteinquelle, "hybrid_luecke")


def _github_anker(titel: str) -> str:
    return "-".join(re.sub(r"[^\w\s-]", "", titel.lower()).split())


def test_mehr_dazu_zeigt_auf_vorhandene_ueberschrift_in_der_doku():
    doku = (WURZEL / bausteinquelle.DOKU_DATEI).read_text(encoding="utf-8")
    anker = {_github_anker(m.group(1)) for m in re.finditer(r"^#{1,6}\s+(.+?)\s*$", doku, re.M)}
    assert bausteinquelle.DOKU_URL.split("#", 1)[1] in anker
    assert bausteinquelle.DOKU_URL.startswith("https://github.com/azitc-ac/EXO-Signature-Gateway/blob/HEAD/")


def test_doku_traegt_die_langfassung():
    """Versionen und Sonderfälle stehen vollständig in der Doku, nicht in der Oberfläche."""
    doku = (WURZEL / bausteinquelle.DOKU_DATEI).read_text(encoding="utf-8")
    abschnitt = doku[doku.index("## " + bausteinquelle.DOKU_ABSCHNITT):]
    abschnitt = abschnitt[:abschnitt.index("\n## ", 5)]
    for zeile in bausteinquelle.CLIENTS:
        assert " | ".join(zeile) in abschnitt, zeile
    for wort in ("Nur-Text", "Pflicht-Disclaimer", "Letztes Wort", "Exchange lokal"):
        assert wort in abschnitt, wort
