"""Mailprotokoll: Jede unverändert weitergegebene Mail nennt ihren Grund."""
import ast
from pathlib import Path

import pytest

import handler
import settings_store

OHNE_BEARBEITUNG = {"durchgereicht", "auto_submitted", "calendar", "internal_only_skip", "nogw_durchgereicht", "held",
                    "smime_encrypt_fehler"}


def test_jeder_unbearbeitete_ausgang_nennt_seinen_grund():
    ohne = []
    for k in ast.walk(ast.parse(Path(handler.__file__).read_text(encoding="utf-8"))):
        if isinstance(k, ast.Call) and getattr(k.func, "id", "") == "_audit" and k.args \
                and getattr(k.args[0], "value", None) in OHNE_BEARBEITUNG and not any(w.arg == "error" for w in k.keywords):
            ohne.append((k.lineno, k.args[0].value))
    assert not ohne, f"ohne Grund im Mailprotokoll: {ohne}"


@pytest.mark.parametrize("eingerichtet,eintrag,eigener,teil", [
    (True, {}, True, "nicht aktiviert"), (True, {"sig": False}, True, "waren für dieses Postfach aus"),
    (False, {}, True, "noch kein Postfach"), (True, {}, False, "gehört nicht zu diesem Tenant")])
def test_grund_ohne_bearbeitung(monkeypatch, eingerichtet, eintrag, eigener, teil):
    monkeypatch.setattr(settings_store, "nur_notbetrieb", lambda: False)
    assert teil in handler._ohne_bearbeitung_grund(eingerichtet, eintrag, eigener)


def test_erklaerung_nur_fuer_bekannte_ergebnisse():
    import re
    import mail_audit
    basis = (Path(handler.__file__).parent / "webui/templates/base.html").read_text(encoding="utf-8")
    tabelle = basis[basis.index("const AKTIONEN = {"):basis.index("const AKTIONEN_FEHLER")]
    bekannt = set(re.findall(r"^\s+(\w+):\s+\[", tabelle, re.M))
    assert OHNE_BEARBEITUNG <= set(mail_audit.ERKLAERUNG) <= bekannt
