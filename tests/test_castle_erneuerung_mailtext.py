"""Die Erneuerungs-Mail an den Postfachinhaber (CASTLE) geht nur hinaus, wenn das
Gateway NICHT selbst bestellt hat — und behauptet dann nicht das Gegenteil
(„hat automatisch beantragt … kein weiterer Schritt erforderlich“)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))


def test_castle_mail_behauptet_keine_bestellung():
    from ca_backends.castle_acme import CastleAcmeBackend
    html = CastleAcmeBackend().get_instructions_html("a@x.example", 14, "01.12.2026", "", {})
    assert "noch <strong>nicht</strong> gestartet" in html
    assert "Kein weiterer Schritt" not in html
