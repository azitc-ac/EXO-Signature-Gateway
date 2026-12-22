"""Der ausgelieferte Stand der Rechtstexte ist in sich stimmig und lässt sich aus der Quelle übernehmen.

Maßgeblich ist der Hub, hier liegt der Rückfall (app/rechtstexte.py). Nennt CURRENT_DOCUMENTS eine Datei, die es nicht
gibt, oder eine andere Fassung als der Dateiname, sperren die Zustimmungen ohne Fehlermeldung.
"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _skript():
    pfad = ROOT / "tools" / "legal-sync-check.py"
    spec = importlib.util.spec_from_file_location("legal_sync_check", pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def test_ast_auslesen_trifft_die_echte_registry():
    """Gegenprobe: Syntaxbaum gegen echten Import."""
    import legal_consent
    assert _skript().registry() == legal_consent.CURRENT_DOCUMENTS


def test_jede_genannte_datei_existiert():
    import legal_consent
    fehlend = [
        rel
        for d in legal_consent.CURRENT_DOCUMENTS.values()
        for rel in (d["path_de"],)
        if not (ROOT / "legal" / rel).is_file()
    ]
    assert not fehlend, f"in CURRENT_DOCUMENTS genannt, aber nicht vorhanden: {fehlend}"


def test_dateiname_traegt_die_angegebene_version():
    """`hub-terms` v2.3 muss auf …-v2.3.md zeigen. Beim Anheben der Version wird
    gern die Zahl geändert und der Dateiname stehen gelassen — dann bestätigt
    der Nutzer „Fassung 2.4" und liest 2.3."""
    import legal_consent
    falsch = [
        (kennung, d["version"], rel)
        for kennung, d in legal_consent.CURRENT_DOCUMENTS.items()
        for rel in (d["path_de"],)
        if f"-v{d['version']}.md" not in rel
    ]
    assert not falsch, f"Version und Dateiname passen nicht zusammen: {falsch}"


@pytest.mark.parametrize("kennung", ["hub-terms", "product-privacy"])
def test_kernpflichtdokumente_bleiben_in_der_registry(kennung):
    """Die Adressen dieser beiden stehen in laufenden Verträgen bzw. sind nach
    Art. 13 DSGVO geschuldet. Wer sie entfernt, macht eine verlinkte Adresse tot."""
    import legal_consent
    assert kennung in legal_consent.CURRENT_DOCUMENTS


# ── tools/legal-sync-check.py: Übernahme aus der Quelle ──────────────────────

@pytest.fixture
def baeume(tmp_path):
    """Wegwerf-Quelle und -Gateway mit je zwei Dokumenten in Fassung 1.0."""
    import json
    quelle, gateway = tmp_path / "quelle", tmp_path / "gateway"
    docs = {}
    for k in ("a", "b"):
        for wurzel in (quelle, gateway):
            (wurzel / "legal" / "de").mkdir(parents=True, exist_ok=True)
            (wurzel / "legal" / "de" / f"{k}-v1.0.md").write_text(f"{k} eins")
        docs[k] = {"version": "1.0", "label_de": k, "path_de": f"de/{k}-v1.0.md"}
    modul = gateway / "legal_consent.py"
    modul.write_text("CURRENT_DOCUMENTS: dict[str, dict] = {\n" + "".join(
        f'    "{k}": {{\n        "version": "1.0",\n        "label_de": "{k}",\n        "path_de": "de/{k}-v1.0.md",\n    }},\n'
        for k in docs) + "}\n")

    def quelle_setzen(**fassungen):
        for k, v in fassungen.items():
            (quelle / "legal" / "de" / f"{k}-v{v}.md").write_text(f"{k} {v}" if v != "1.0" else f"{k} eins")
        (quelle / "legal" / "index.json").write_text(json.dumps({"documents": {
            k: {"version": v, "de": {"path": f"de/{k}-v{v}.md", "title": k}} for k, v in fassungen.items()}}))
    quelle_setzen(a="1.0", b="1.0")
    return quelle, gateway, modul, docs, quelle_setzen


def test_neue_fassung_wird_uebernommen_und_nur_sie(baeume, monkeypatch):
    skript = _skript()
    quelle, gateway, modul, docs, setzen = baeume
    assert skript.abweichungen(docs, gateway, quelle) == []
    setzen(a="1.1", b="1.0")
    assert skript.abweichungen(docs, gateway, quelle) == [("a", "Fassung 1.0, in der Quelle 1.1")]
    skript.uebernehmen(docs, gateway, quelle, modul)
    monkeypatch.setattr(skript, "MODUL", modul)
    neu = skript.registry()
    assert (neu["a"]["version"], neu["a"]["path_de"], neu["b"]["version"]) == ("1.1", "de/a-v1.1.md", "1.0")
    assert skript.abweichungen(neu, gateway, quelle) == []
    assert sorted(p.name for p in (gateway / "legal" / "de").iterdir()) == ["a-v1.1.md", "b-v1.0.md"]


def test_geaenderter_text_und_fehlende_dokumente_fallen_auf(baeume):
    skript = _skript()
    quelle, gateway, _, docs, setzen = baeume
    (gateway / "legal" / "de" / "a-v1.0.md").write_text("verändert")
    assert skript.abweichungen(docs, gateway, quelle) == [("a", "Text weicht ab: de/a-v1.0.md")]
    setzen(a="1.0", c="1.0")
    assert {k for k, _ in skript.abweichungen(docs, gateway, quelle)} == {"a", "b", "c"}
