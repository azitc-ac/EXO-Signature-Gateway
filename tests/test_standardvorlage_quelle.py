"""Die Standardvorlage im Image (`app/templates/`) ist dieselbe wie die Seed-Vorlage.

`app/templates/` landet im Image unter `/app/templates`. Ohne Bind-Mount füllt
Docker das Volume daraus — dann ist DIESE Fassung die Standardvorlage. Mit
Bind-Mount legt `template_seed` die Fassung aus `app/seed_templates/` an. Beide
Wege müssen dieselbe Vorlage liefern.
"""
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"


@pytest.mark.parametrize("datei", ["signature.html", "signature.txt", "signature.meta.json"])
def test_standardvorlage_gleich_seed(datei):
    assert (APP / "templates" / datei).read_bytes() == (APP / "seed_templates" / datei).read_bytes()
