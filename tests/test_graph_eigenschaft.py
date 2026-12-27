"""Graph nennt eine Exchange-Eigenschaft anders, als sie angefragt wurde: „String 0x001A“ → „String 0x1a“.

Ein Textvergleich findet sie nie, und das fällt nicht auf: Es sieht aus, als trüge die Nachricht sie nicht.
"""
import pathlib
import re

import pytest

import graph_client

APP = pathlib.Path(__file__).resolve().parent.parent / "app"


@pytest.mark.parametrize("angefragt, geliefert, ja", [
    ("String 0x001A", "String 0x1a", True), ("String 0x001A", "String 0x001A", True),
    ("Integer 0x0E08", "Integer 0xe08", True), ("Integer 0x0E08", "integer 0xE08", True),
    ("Integer 0x0E08", "Integer 0xe07", False), ("Integer 0x0E08", "String 0xe08", False),
    ("String 0x001A", "String {00020386-0000-0000-c000-000000000046} Name x-1a", False),
    ("String 0x001A", "String kaputt", False), ("String 0x001A", None, False)])
def test_eigenschaft_zaehlt_typ_und_zahlenwert(angefragt, geliefert, ja):
    item = {"singleValueExtendedProperties": [{"id": "String 0x37", "value": "anderes"}, {"id": geliefert, "value": "w"}]}
    assert graph_client.eigenschaft(item, angefragt) == ("w" if ja else None)


def test_ohne_angabe_und_bei_falscher_anfrage():
    assert graph_client.eigenschaft({}, "String 0x001A") is None
    with pytest.raises(ValueError):
        graph_client.eigenschaft({}, "String {x} Name y")


def test_antworten_wertet_nur_eine_stelle_aus():
    """gesendete_markierung liest benannte Eigenschaften, die keinen Zahlenwert haben."""
    muster = re.compile(r"""(\.get\(\s*|\[)["']singleValueExtendedProperties["']""")
    stellen = {p.name: n for p in APP.rglob("*.py") if (n := sum(
        not z.rstrip().endswith("].extend(_props)") for z in p.read_text(encoding="utf-8").splitlines() if muster.search(z)))}
    assert stellen == {"graph_client.py": 1, "gesendete_markierung.py": 1}
