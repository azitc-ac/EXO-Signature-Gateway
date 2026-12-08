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
    for b, name in bausteinquelle.BAUSTEINE:
        for kennung, text in bausteinquelle.luecken(b, name):
            assert f'data-luecke="{b}:{kennung}"' in html, (b, kennung)
            assert text.replace("&", "&amp;") in html or text in html, (b, kennung)
    # Der Pflicht-Disclaimer gehört zum Disclaimer, nicht zur Signatur
    kennungen = {b: {k for k, _ in bausteinquelle.luecken(b, b)} for b, _ in bausteinquelle.BAUSTEINE}
    assert "pflicht_disclaimer" in kennungen["disclaimer"]
    assert "pflicht_disclaimer" not in kennungen["sig"] | kennungen["banner"]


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
    assert "signaturSetzen(event, 'empfaenger')" in js and "signaturSetzen(event, 'absender')" in js
    gebunden = [t for _, t, _ in bausteinquelle.LUECKEN["sig"] if "Ereignisse" in t]
    assert gebunden and all("1.11" in t and "1.13" in t for t in gebunden)
    # Das Nachziehen gilt dort, wo die Ereignisse da sind: Es gibt keine allgemeine Lücke dazu.
    for b, eintraege in bausteinquelle.LUECKEN.items():
        for kennung, text, _ in eintraege:
            assert kennung != "nachtraegliche_aenderung", "Nachziehen ist Sache der Ereignisse"


def test_jeder_baustein_hat_beide_schalter_und_stand(client):
    html = _seite(client)
    for b, _ in bausteinquelle.BAUSTEINE:
        assert f'id="bq-{b}-addin"' in html and f'id="bq-{b}-gateway"' in html
    assert 'id="bq-stand"' in html and "Signatur: Add-in und Gateway" in html


def test_rueckfrage_ist_seitenelement(client):
    html = _seite(client)
    assert 'id="bq-rueckfrage"' in html and 'id="bq-bestaetigen"' in html and 'id="bq-abbrechen"' in html
    js = html[html.index("async function bausteinquelleSpeichern"):]
    js = js[:js.index("async function saveSignatur")]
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
    """Eine Box für alle Bausteine, Alltagssprache; Versionen und Schnittstellen nur unter „Details“."""
    import re as _re
    html = _seite(client)
    box = html[html.index('id="bq-luecken"'):]
    box_oben = box[:box.index("<details")]
    gemeinsam = bausteinquelle.kurz_gemeinsam()
    assert 2 <= len(gemeinsam) <= 3, gemeinsam
    for p in gemeinsam + [t for _, t in bausteinquelle.kurz_besonders()]:
        assert not _re.search(r"\d\.\d|Mailbox|App-Stand|Kopfzeile|API", p), p
        assert p in box_oben
    assert not _re.search(r"Mailbox|App-Stand|Kopfzeilen", box_oben)
    assert dict(bausteinquelle.kurz_besonders()) .keys() == {"sig", "disclaimer"}
    assert any("Pflichttext" in t for _, t in bausteinquelle.kurz_besonders())


def test_hybrid_punkt_nur_wenn_er_zutrifft(client, monkeypatch):
    """Reine EXO-Mandanten sehen den Punkt zum eigenen Exchange-Server nicht."""
    import settings_store
    import ews_onprem
    monkeypatch.setattr(ews_onprem, "konfiguriert", lambda: False)
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {"MAILBOX_CONFIG": {"g1": {"hybrid": True, "sig": True}}}.get(k, d))
    assert bausteinquelle.hybrid_luecke() and any("Hybrid" in t for t in bausteinquelle.kurz_gemeinsam())
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {"MAILBOX_CONFIG": {"g1": {"sig": True}}}.get(k, d))
    assert not bausteinquelle.hybrid_luecke() and not any("Hybrid" in t for t in bausteinquelle.kurz_gemeinsam())
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: {"MAILBOX_CONFIG": {"g1": {"hybrid": True, "sig": True}}}.get(k, d))
    monkeypatch.setattr(ews_onprem, "konfiguriert", lambda: True)
    assert not bausteinquelle.hybrid_luecke()
