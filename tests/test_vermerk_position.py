"""Vermerk im Betreff („[verschlüsselt]“): ab Werk und ohne gespeicherten Wert dahinter, sonst wie gespeichert."""
import email.message

import pytest

import handler
import settings_store


@pytest.mark.parametrize("wert, erwartet", [
    (None, "Angebot [verschlüsselt]"), ("", "Angebot [verschlüsselt]"), ("append", "Angebot [verschlüsselt]"),
    ("prepend", "[verschlüsselt] Angebot")])
def test_position_je_wert(monkeypatch, wert, erwartet):
    monkeypatch.setattr(settings_store, "get", lambda k, *a: wert if k == "SMIME_TAG_POSITION" else settings_store.DEFAULTS.get(k))
    assert handler._mit_vermerk("Angebot", "[verschlüsselt]") == erwartet
    msg = email.message.EmailMessage()
    msg["Subject"] = "Angebot"
    handler._apply_subject_tag(msg, "[verschlüsselt]", "Angebot")
    assert str(msg["Subject"]) and handler._decode_subject(msg["Subject"]) == erwartet


@pytest.mark.parametrize("vorher", ["[verschlüsselt] Angebot", "Angebot [verschlüsselt]"])
def test_ein_vorhandener_vermerk_haeuft_sich_beim_wechsel_nicht(monkeypatch, vorher):
    """Laufende Unterhaltung aus der Zeit mit der anderen Einstellung."""
    monkeypatch.setattr(settings_store, "get", lambda k, *a: settings_store.DEFAULTS.get(k))
    msg = email.message.EmailMessage()
    handler._apply_subject_tag(msg, "[verschlüsselt]", vorher)
    assert handler._decode_subject(msg["Subject"]) == "Angebot [verschlüsselt]"


def test_vorgabe_und_gespeicherter_wert(tmp_path, monkeypatch):
    assert settings_store.DEFAULTS["SMIME_TAG_POSITION"] == "append"
    daten, _ = settings_store._run_migrations({**settings_store.DEFAULTS, "SMIME_TAG_POSITION": "prepend"})
    assert daten["SMIME_TAG_POSITION"] == "prepend", "die Wahl einer bestehenden Installation bleibt"
