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
        return re.sub(r'(<DisplayName DefaultValue=")([^"]*?)( \(Test\))?("/>)', r"\1\2\4", x)
    assert neutral(echt) == neutral(kopie)
    assert re.search(r"<Id>([^<]+)</Id>", echt).group(1) != re.search(r"<Id>([^<]+)</Id>", kopie).group(1)
    assert '(Test)"/>' in kopie and "(Test)" not in echt
