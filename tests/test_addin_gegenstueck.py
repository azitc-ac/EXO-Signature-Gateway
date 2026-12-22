"""Jedes ausgelieferte Add-in hat sein Gegenstück im Postfach-Status.

Ein Add-in, das Exchange ausliefert, ohne dass die Postfachprüfung es kennt, ist für den
Betreiber unsichtbar: Ob es ankam und welchen Code Outlook ausführt, weiß niemand. Der Test
sammelt deshalb ALLE Manifest-Routen (/addin/…/manifest.xml) und verlangt je Add-in:

  (a) es steht in health_check._ADDINS (und damit in der Get-App-Abfrage),
  (b) seine Laufzeit meldet Fassung und Client an addin_laufzeit,
  (c) der Postfach-Status zeigt beides: das Ergebnis `addin_<art>` samt Beschriftung in der
      Oberfläche und, wo gemessen wird, den gemessenen Code.

Eine NEUE Manifest-Route ohne Eintrag unten macht den Test rot; Ausnahmen stehen mit Grund in
KEINE_PRUEFUNG bzw. KEINE_MESSUNG.
"""
import inspect
import json
import re
from pathlib import Path

import pytest

import addin_laufzeit as al
import health_check

WURZEL = Path(__file__).resolve().parent.parent

# Manifest-Route → Art des Add-ins (Schlüssel in health_check._ADDINS)
ARTEN = {
    "/addin/manifest.xml": "knopf",
    "/addin/verfassen/manifest.xml": "verfassen",
    "/addin/senden/manifest.xml": "senden",
}
# Manifest-Routen, die kein eigenes Add-in sind — NUR mit Grund.
KEINE_PRUEFUNG = {
    "/addin/lokal/manifest.xml": "dasselbe Manifest wie /addin/manifest.xml bzw. verfassen, nur für die "
                                 "Bereitstellung in Exchange lokal (Hybrid-Nutzer; Beleg ist der Abruf, "
                                 "health_check._checks_addin_lokal)",
    "/addin/senden-test/manifest.xml": "Testkopie des Senden-Manifests zum Ausprobieren in einem Postfach "
                                       "(nur Kennung und Name anders), kein ausgeliefertes Add-in",
    "/addin/probe-senden/manifest.xml": "Messwerkzeug, nur auf ausdrücklichen Wunsch eingeschaltet "
                                        "(addin_probe.aktiv), kein ausgeliefertes Add-in",
}
# Add-ins ohne gemessenen Code in Outlook — NUR mit Grund.
KEINE_MESSUNG = {
    "knopf": "Aufgabenbereich, keine Ereignis-Laufzeit: Outlook lädt die Seite beim Öffnen vom Gateway "
             "(Annahme, nicht gemessen); die Postfachprüfung zeigt hier nur die ausgelieferte Fassung",
}
# Modul, dessen Laufzeit-Abruf die Fassung meldet (gesehen) — je Add-in mit Messung
MELDER = {"verfassen": "app/webui/routen/addin_verfassen.py", "senden": "app/webui/routen/addin_senden.py"}
# Client-Name, unter dem das Add-in in addin_laufzeit erscheint
CLIENT = {"verfassen": "PC", "senden": "PC" + al.SENDEN}


def _manifest_routen() -> set[str]:
    snap = json.loads((Path(__file__).parent / "routes_snapshot.json").read_text())
    return {r["pfad"] for r in snap if "GET" in r["methoden"] and re.fullmatch(r"/addin/(.+/)?manifest\.xml", r["pfad"])}


def _unbekannt(routen: set[str]) -> set[str]:
    return routen - set(ARTEN) - set(KEINE_PRUEFUNG)


def test_jede_manifest_route_ist_eingeordnet():
    assert not _unbekannt(_manifest_routen()), (
        "Manifest-Route ohne Add-in-Art und ohne Begründung — sie braucht ein Gegenstück im "
        f"Postfach-Status: {sorted(_unbekannt(_manifest_routen()))}")
    assert set(ARTEN) | set(KEINE_PRUEFUNG) <= _manifest_routen(), "Eintrag ohne Route"


def test_pruefer_erkennt_eine_neue_manifest_route():
    assert _unbekannt(_manifest_routen() | {"/addin/neu/manifest.xml"}) == {"/addin/neu/manifest.xml"}


@pytest.mark.parametrize("art", sorted(ARTEN.values()))
def test_add_in_steht_in_der_postfachpruefung(art):
    assert art in {a for _s, a in health_check._ADDINS}, f"{art}: nicht in health_check._ADDINS"


@pytest.mark.parametrize("art", sorted(ARTEN.values()))
def test_postfach_status_legt_das_ergebnis_ab_und_beschriftet_es(art):
    quelle = inspect.getsource(health_check)
    assert f'checks["addin_{art}"]' in quelle, f"{art}: Ergebnis wird nicht in die Postfachprüfung gelegt"
    html = (WURZEL / "app/webui/templates/mailboxes.html").read_text(encoding="utf-8")
    assert re.search(rf"\baddin_{art}\s*:\s*'", html), f"{art}: keine Beschriftung in der Postfach-Übersicht"


@pytest.mark.parametrize("art", sorted(a for a in ARTEN.values() if a not in KEINE_MESSUNG))
def test_laufzeit_meldet_fassung_und_client(art):
    quelle = (WURZEL / MELDER[art]).read_text(encoding="utf-8")
    assert "asyncio.to_thread(addin_laufzeit.gesehen," in quelle, \
        f"{art}: die Laufzeit meldet nichts an addin_laufzeit (oder blockiert die Ereignisschleife)"
    assert 'query_params.get("js")' in quelle or 'q.get("js")' in quelle, f"{art}: Fassung (js) wird nicht gelesen"


@pytest.mark.parametrize("art", sorted(a for a in ARTEN.values() if a not in KEINE_MESSUNG))
def test_postfach_status_zeigt_den_gemessenen_code(art, monkeypatch):
    import config
    import settings_store
    mail = "max@firma.example"
    w = {"ADDIN_ENABLED": True, "_ADDIN_LAUFZEIT": {},
         "_ADDIN_VERFASSEN_STAND": {"hash": "h", "version": "1.15.100", "seit": "2026-12-01"},
         "_ADDIN_MANIFEST_STAND": {"hash": "h", "version": "1.9.163"}, "_ADDIN_VERTEILUNG": {},
         "_ADDIN_SENDEN_STAND": {"hash": "h", "version": "1.16.34", "seit": "2026-12-15"},
         "MAILBOX_CONFIG": {mail: {"email": mail, "sig": True}}}
    ids = {"verfassen": "v-id", "knopf": "k-id", "senden": "s-id"}
    monkeypatch.setattr(health_check, "_addin_id_aus_adresse", lambda a: ids[a])
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: w[k] if k in w else alt(k, *a, **kw))
    monkeypatch.setattr(settings_store, "force_update", lambda d: w.update(d))
    assert al.gesehen(mail, CLIENT[art], "1.15.100", gateway="1.15.100")
    soll = {a["art"]: a["version"] for a in health_check._addin_soll()}
    erg = health_check._check_addins({ids[a]: v for a, v in soll.items()}, email=mail)
    assert erg[art].get("laufzeit"), f"{art}: gemessener Code erscheint nicht im Ergebnis der Postfachprüfung"
    assert "Code in Outlook gemessen" in erg[art]["detail"]


def test_ausnahmen_haben_einen_grund():
    assert all(len(g) > 30 for g in {**KEINE_PRUEFUNG, **KEINE_MESSUNG}.values())
    assert set(KEINE_MESSUNG) <= set(ARTEN.values())
