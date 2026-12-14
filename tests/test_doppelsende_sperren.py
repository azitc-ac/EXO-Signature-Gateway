"""Doppelsende-Schutzfunktionen müssen unter mehreren Fäden halten.

Mit einem Arbeiter-Pool laufen mehrere Einlieferungen gleichzeitig. Funktionen, die „erster?“ entscheiden
oder eine Versandkennung prüfen und vormerken, sind nur mit einer Sperre atomar. Hier: Wettlauf-Tests und
ein Strukturtest über alle Funktionen dieser Art.
"""
import ast
import threading
import time
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"
FAEDEN = 24


def _parallel(ziel, n=FAEDEN):
    start = threading.Barrier(n)
    ergebnisse = [None] * n

    def lauf(i):
        start.wait()
        ergebnisse[i] = ziel(i)
    faeden = [threading.Thread(target=lauf, args=(i,)) for i in range(n)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    return ergebnisse


def test_is_first_for_mid_genau_ein_erster(monkeypatch):
    import handler
    class Traege(dict):                              # weitet das Fenster zwischen „prüfen“ und „eintragen“
        def __contains__(self, k):
            vorhanden = super().__contains__(k)
            time.sleep(0.002)
            return vorhanden
    monkeypatch.setattr(handler, "_processed_mids", Traege())
    for runde in range(20):
        mid = f"<wettlauf-{runde}@firma.example>"
        erg = _parallel(lambda i: handler._is_first_for_mid("max@firma.example", mid))
        assert erg.count(True) == 1, f"Runde {runde}: {erg.count(True)} Fäden waren „erster“"


def test_versandsperre_haelt_zweiten_faden_bis_zum_vormerken(monkeypatch):
    """Zwei Fäden, gleiche Message-ID und Empfänger: der zweite sieht nach dem ersten DUPLIKAT, nie NEU."""
    import email
    import graph_reinject as g
    monkeypatch.setattr(g, "_sendmail_dedup", {})
    msg = email.message_from_bytes(b"Message-ID: <a@firma.example>\r\n\r\nx")
    gesendet = []

    def faden(i):
        with g._versand_sperre("<a@firma.example>", ["x@firma.example"]):
            art, _ = g._sendmail_pruefen("<a@firma.example>", ["x@firma.example"], msg, "m@firma.example", b"x")
            if art == g.NEU:
                time.sleep(0.01)                     # der „Versand“ dauert
                gesendet.append(i)
                g._sendmail_vormerken("<a@firma.example>", ["x@firma.example"], msg, "m@firma.example", b"x")
            return art
    erg = _parallel(faden, 12)
    assert len(gesendet) == 1, f"{len(gesendet)} Fäden haben gesendet"
    assert erg.count(g.NEU) == 1 and erg.count(g.DUPLIKAT) == 11


def test_versandsperre_andere_schluessel_laufen_unabhaengig(monkeypatch):
    import graph_reinject as g
    monkeypatch.setattr(g, "_sendmail_dedup", {})
    with g._versand_sperre("<a@firma.example>", ["x@firma.example"]):
        fertig = []
        t = threading.Thread(target=lambda: (g._versand_sperre("<a@firma.example>", ["y@firma.example"]).__enter__(),
                                             fertig.append(1)))
        t.start()
        t.join(2)
        assert fertig, "disjunkter Fork wurde durch die Sperre eines anderen blockiert"


def test_versandsperre_raeumt_auf(monkeypatch):
    import graph_reinject as g
    with g._versand_sperre("<b@firma.example>", ["x@firma.example"]):
        assert g._versand_sperren
    assert not g._versand_sperren


def test_versandsperre_ohne_message_id_ist_leer():
    import graph_reinject as g
    with g._versand_sperre("", ["x@firma.example"]):
        assert not g._versand_sperren


def test_message_id_aus_rohbytes():
    import graph_reinject as g
    assert g._message_id_aus(b"From: a@b.example\r\nMessage-ID: <q@firma.example>\r\n\r\nText") == "<q@firma.example>"
    assert g._message_id_aus(b"\xff\xfe kaputt") == ""


# ── Strukturtest ───────────────────────────────────────────────────────────────────────────────
MUSTER = ("dedup", "_is_first", "vormerk")


def _kandidaten():
    treffer = []
    for datei in sorted(APP.glob("*.py")):
        baum = ast.parse(datei.read_text(encoding="utf-8"))
        for knoten in ast.walk(baum):
            if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
                n = knoten.name.lower()
                if any(m in n for m in MUSTER):
                    treffer.append((datei.name, knoten))
    return treffer


# Funktionen, die nur ein Mailweg-fremdes Anzeige-/Merkziel haben (Grund je Eintrag).
AUSNAHMEN = {
    ("dynamische_gruppen.py", "grund_vormerken"): "Anzeigegrund, kein Versandschutz",
    ("health_check.py", "_verteilung_vormerken"): "Gesundheitsprüfung, kein Versandschutz",
    ("graph_reinject.py", "_dedup_schluessel"): "reine Schlüsselbildung ohne Zustand",
    ("sammelbestellung.py", "_festhalten_merken"): "eigene Sperre _festhalten_sperre, Bestellweg",
}


def _nutzt_sperre(knoten) -> bool:
    for k in ast.walk(knoten):
        if isinstance(k, ast.With):
            for item in k.items:
                text = ast.unparse(item.context_expr)
                if "sperre" in text.lower() or "lock" in text.lower():
                    return True
    return False


def test_jede_doppelsende_funktion_nutzt_eine_sperre():
    fehlend = []
    for datei, knoten in _kandidaten():
        if (datei, knoten.name) in AUSNAHMEN:
            continue
        if not _nutzt_sperre(knoten):
            fehlend.append(f"{datei}:{knoten.lineno} {knoten.name}")
    assert not fehlend, "Funktionen mit Dedup-/Erster-/Vormerk-Namen ohne Sperre: " + ", ".join(fehlend)


def test_strukturtest_findet_die_bekannten_funktionen():
    namen = {(d, k.name) for d, k in _kandidaten()}
    assert ("handler.py", "_is_first_for_mid") in namen
    assert ("graph_reinject.py", "_sendmail_vormerken") in namen
