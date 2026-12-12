"""Testkopie des Senden-Manifests: dieselbe Fassung unter eigener Kennung, zum Ausprobieren in einem Postfach."""


def test_senden_testkopie_gleicht_dem_manifest_bis_auf_kennung_und_name():
    """Die Testkopie zum Ausprobieren in einem Postfach prüft dasselbe wie das ausgelieferte Manifest."""
    import re
    from webui.routen import addin_senden as s
    base = "https://sig.firma.example"
    echt, kopie = s.senden_manifest_xml(base), s.senden_testkopie_xml(base)
    assert echt != kopie

    def neutral(x):
        x = re.sub(r"<Id>[^<]+</Id>", "<Id/>", x)
        x = x.replace("?test=1", "")
        return re.sub(r'(<DisplayName DefaultValue=")([^"]*?)( \(Test\))?("/>)', r"\1\2\4", x)
    assert neutral(echt) == neutral(kopie)
    assert re.search(r"<Id>([^<]+)</Id>", echt).group(1) != re.search(r"<Id>([^<]+)</Id>", kopie).group(1)
    assert '(Test)"/>' in kopie and "(Test)" not in echt


def test_testkopie_meldet_sich_als_eigener_client():
    """Nur die Laufzeit der Testkopie (?test=1) hängt „-test“ an den Clientnamen."""
    from pathlib import Path
    from webui.routen import addin_senden as s
    assert '/addin/senden/laufzeit.js?test=1"/>' in s.senden_testkopie_xml("https://sig.firma.example")
    assert "?test=1" not in s.senden_manifest_xml("https://sig.firma.example")
    assert '"test": true' in s.laufzeit_quelltext("https://sig.firma.example", True)
    assert '"test"' not in s.laufzeit_quelltext("https://sig.firma.example")
    handler = (Path(s.__file__).parents[1] / "static" / "senden_ereignis.js").read_text("utf-8")
    assert "(EXO_SENDEN.test ? '-test' : '')" in handler
