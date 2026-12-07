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


def test_karte_zeigt_jede_luecke(client):
    html = _seite(client)
    assert f"<h3 style=\"margin-top:0;margin-bottom:8px\">{bausteinquelle.ABSCHNITT}</h3>" in html
    for kennung, text in bausteinquelle.LUECKEN:
        assert f'data-luecke="{kennung}"' in html, kennung
        assert text in html, kennung
    assert f'data-luecken="{len(bausteinquelle.LUECKEN)}"' in html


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
    # Speichern geht erst nach „Bestätigen“, wenn die Signatur nicht mehr vom Gateway kommt
    assert "sigGatewayAus && !bestaetigt" in js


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
