"""S/MIME eingeschaltet, aber Signieren unmöglich (kein Zertifikat): Die Post
geht unsigniert hinaus — das muss sichtbar sein (gedrosselte WARNING, Marke in
der Postfachzeile), nicht nur eine DEBUG-Zeile."""
from __future__ import annotations

import logging
import re
from pathlib import Path

import handler

APP = Path(__file__).resolve().parents[1] / "app"


def test_warnung_gedrosselt_je_absender(monkeypatch, caplog):
    uhr = {"t": 1000.0}
    monkeypatch.setattr("time.monotonic", lambda: uhr["t"])
    monkeypatch.setattr(handler, "_smime_unsigniert_zuletzt", {})
    with caplog.at_level(logging.WARNING, logger=handler.log.name):
        assert handler.smime_unsigniert_melden("A@firma.at") is True
        assert handler.smime_unsigniert_melden("a@firma.at") is False      # gleiche Adresse, gedrosselt
        assert handler.smime_unsigniert_melden("b@firma.at") is True       # anderer Absender
        uhr["t"] += handler._SMIME_UNSIGNIERT_PAUSE_S + 1
        assert handler.smime_unsigniert_melden("a@firma.at") is True       # nach der Pause wieder
    treffer = [r for r in caplog.records if r.levelno == logging.WARNING and "unsigniert" in r.getMessage()]
    assert len(treffer) == 3


def test_handler_meldet_im_zweig_signieren_gescheitert():
    quelle = (APP / "handler.py").read_text(encoding="utf-8")
    block = quelle[quelle.index("signed = await smime_signer.sign_async(outbound, _sig_absender)"):]
    block = block[:block.index('log.debug("S/MIME signing: signed=%s')]
    assert re.search(r'elif _sender_cfg\.get\("smime"\):\s+(#[^\n]*\n\s+)*smime_unsigniert_melden\(_sig_absender\)', block), block


def test_postfachzeile_zeigt_marke():
    html = (APP / "webui" / "templates" / "mailboxes.html").read_text(encoding="utf-8")
    assert "data-marke=\"fehler\"" in html and "S/MIME ohne Zertifikat" in html
    assert re.search(r"mb\.smime && _zert && _zert\.status === 'error'", html)
    assert '.mb-marke[data-marke="fehler"]' in html
    assert '[data-theme="dark"] .mb-marke[data-marke="fehler"]' in html
