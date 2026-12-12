"""„Hat Empfänger X ein Zertifikat“ hat EINE Quelle: Add-in-Zeile und Verschlüsselung im Gateway
müssen für jede Adresse zum selben Ergebnis kommen."""
import ast
from pathlib import Path

import pytest

APP = Path(__file__).parents[1] / "app"


@pytest.fixture()
def bestand(tmp_path, monkeypatch):
    import smime_store
    monkeypatch.setattr(smime_store, "SMIME_DIR", tmp_path / "smime")
    monkeypatch.setattr(smime_store, "RECIPIENT_DIR", tmp_path / "smime" / "recipients")
    return smime_store


def _ablegen(verz: Path):
    verz.mkdir(parents=True)
    (verz / "cert.pem").write_text("x")


def test_zustand_und_verschluesselungsweg_stimmen_ueberein(bestand, monkeypatch):
    import addin_zertifikate
    _ablegen(bestand.RECIPIENT_DIR / "extern@firma.example")
    _ablegen(bestand.RECIPIENT_DIR / "intern@firma.example")        # auch im Empfängerbestand …
    _ablegen(bestand.SMIME_DIR / "intern@firma.example")            # … aber Schlüssel liegt hier
    monkeypatch.setattr(bestand, "_ablauf_von", lambda p: None)
    erwartet = {"extern@firma.example": "da", "intern@firma.example": "intern", "keiner@firma.example": "fehlt"}
    for adresse, soll in erwartet.items():
        z = addin_zertifikate.zustand(adresse)
        assert z == soll == bestand.zertifikat_zustand(adresse)
        # Das Gateway verschlüsselt genau dann, wenn das Add-in „da“ oder „abgelaufen“ sagt.
        assert (bestand.verschluesselungs_cert_path(adresse) is not None) == (z in ("da", "abgelaufen"))


def test_verschluesselt_wird_nur_ueber_den_gemeinsamen_weg_gelesen():
    """Handler und Verschlüsselung lesen den Empfängerbestand nie direkt (get_recipient_cert_path/RECIPIENT_DIR)."""
    for datei in ("handler.py", "smime_encrypt.py", "addin_zertifikate.py"):
        baum = ast.parse((APP / datei).read_text("utf-8"))
        namen = {n.attr for n in ast.walk(baum) if isinstance(n, ast.Attribute)}
        assert not namen & {"get_recipient_cert_path", "RECIPIENT_DIR"}, datei


def test_knopf_und_betreff_ausloeser_laufen_durch_denselben_intern_zweig():
    """Der Knopf „Verschlüsseln“ setzt `wants_encryption` VOR dem Zweig „nur interne Empfänger“
    (ENC_INTERN_NORMAL) und vor der Portal-/Abweisungsprüfung; der Zweig fragt nur `wants_encryption`,
    nie den Betreff-Auslöser. Beide Auslöser verhalten sich damit gleich."""
    text = (APP / "handler.py").read_text("utf-8")
    knopf = text.index("_kopf_enc and not wants_encryption")
    zweig = text.index('if wants_encryption and settings_store.get("ENC_INTERN_NORMAL") is True:')
    portal = text.index("missing_early = [r for r in recipients")
    assert knopf < zweig < portal
    zeile = text[zweig:text.index("\n", zweig)]
    assert "enc_trigger" not in zeile and "_kopf" not in zeile


def test_betreff_vermerk_loest_im_gateway_keine_verschluesselung_aus():
    """Verschlüsselt wird bei #enc, Knopf (Kopf) oder Regel — nicht schon wegen des Vermerks „[verschlüsselt“ im
    Betreff. Zwischen dem Betreff-Auslöser und der Auswertung des Knopfs setzt der Handler `wants_encryption` nie."""
    text = (APP / "handler.py").read_text("utf-8")
    von = text.index("wants_encryption = enc_trigger in subject.lower()")
    bis = text.index("Wahl der Knöpfe im Add-in")
    abschnitt = text[von:bis]
    assert "wants_encryption = True" not in abschnitt
    assert "SMIME_TAG_ENCRYPTED" not in abschnitt
