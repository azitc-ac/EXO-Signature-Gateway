"""Verwaister Signaturblock im Entwurf (Outlook im Web).

Löscht man die Signatur nur teilweise, entfernt Outlook im Web die Hülle
`div#Signature`; der Rest mit dem Marker `exo-sig-s` (mit `x_`-Präfix) bleibt.
`setSignatureAsync` ersetzt ihn beim nächsten Wechsel nicht, sondern legt eine
neue Hülle an — die Mail trägt zwei Signaturen. Gemessen mit dem HTML einer
gesendeten Kopie (zwei Blöcke, der erste ohne Hülle).

Invarianten:

1. Das Add-in entfernt vor dem Setzen jeden eigenen Block mit Marker, der nicht in
   `div#Signature` steckt — und nur am Marker, nie anhand von Text.
2. Ein Block in `div#Signature` bleibt (setSignatureAsync ersetzt ihn selbst).
3. Kaputtes HTML oder fehlende Rumpf-API: nichts anfassen, Signatur trotzdem setzen.
4. Das Gateway protokolliert, wenn im Verfassenbereich mehr als ein Block steht.
"""
import json
import logging

import pytest

import mail_processor
from test_addin_verfassen import _OK, _handler_lauf

# Entwurf nach dem Teil-Löschen (nur die Grußzeile entfernt): der Rest-Block
# steht OHNE div#Signature. Aufbau wie in der gemessenen Kopie.
WAISE = (
    '<body dir="ltr"><div class="elementToProof"><br></div><div><br></div>'
    '<div><div id="x_exo-sig-s"><table cellspacing="0" cellpadding="0" border="0"><tbody>'
    '<tr><td><p><span><br></span></p></td></tr><tr><td><div>&nbsp;</div></td></tr>'
    '<tr><td><p><span><b>Adele Mustermann</b></span></p></td></tr>'
    '<tr><td><p><span>Retail Manager</span></p></td></tr>'
    '</tbody></table></div></div></body>')

# Normalfall: der Block steckt in der Hülle von Outlook.
MIT_HUELLE = (
    '<body dir="ltr"><div><br></div><div id="Signature"><div id="x_exo-sig-s">'
    '<table><tbody><tr><td><p><span>Viele Grüße</span></p></td></tr></tbody></table>'
    '</div></div></body>')

# Gleicher Text, kein Marker: darf nie angefasst werden.
NUR_TEXT = ('<body><div><div><p>Mit freundlichen Grüßen</p><p>Adele Mustermann</p></div></div></body>')


def _item(html, mit_rumpf_api=True):
    rumpf_api = (", getAsync: function (t, cb) { cb({status: 'succeeded', value: %s}); }"
                 ", setAsync: function (h, o, cb) { protokoll.reihenfolge.push('setAsync'); "
                 "protokoll.rumpf = h; cb({status: 'succeeded'}); }") % json.dumps(html) \
        if mit_rumpf_api else ""
    return ("{getComposeTypeAsync: " + _OK % "{composeType: 'newMail'}" +
            ", disableClientSignatureAsync: " + _OK % "null" +
            ", body: {getTypeAsync: " + _OK % "'html'" + rumpf_api +
            ", setSignatureAsync: function (h, o, cb) { protokoll.reihenfolge.push('setSignatureAsync'); "
            "protokoll.gesetzt = h; cb({status: 'succeeded'}); }}}")


def _lauf(html, **kw):
    js_item = _item(html, **kw)
    # `reihenfolge` gehört zum Protokoll des Harness
    p = _handler_lauf(js_item.replace("protokoll.reihenfolge.push", "(protokoll.reihenfolge = protokoll.reihenfolge || []).push"),
                      plattform="PC", ereignis="beiEmpfaengern")
    return p


def test_verwaister_block_wird_vor_dem_setzen_entfernt():
    p = _lauf(WAISE)
    assert p["reihenfolge"] == ["setAsync", "setSignatureAsync"]
    assert "exo-sig-s" not in p["rumpf"]
    assert "Retail Manager" not in p["rumpf"], "der ganze Block ist weg, auch seine Zeilen"
    assert "elementToProof" in p["rumpf"], "der Text des Nutzers bleibt"
    assert p["gesetzt"] == "<p>SIG</p>"


def test_block_in_der_huelle_bleibt_und_der_rumpf_wird_nicht_neu_gesetzt():
    p = _lauf(MIT_HUELLE)
    assert p["reihenfolge"] == ["setSignatureAsync"]
    assert p["gesetzt"] == "<p>SIG</p>"


def test_ohne_marker_wird_nichts_entfernt_auch_nicht_anhand_des_textes():
    p = _lauf(NUR_TEXT)
    assert p["reihenfolge"] == ["setSignatureAsync"]


def test_kaputtes_html_wird_nicht_angefasst():
    kaputt = '<body><div id="x_exo-sig-s"><table><tr><td>Rest ohne schliessendes div</td></tr></table></body>'
    p = _lauf(kaputt)
    assert p["reihenfolge"] == ["setSignatureAsync"]
    assert p["gesetzt"] == "<p>SIG</p>"


def test_ohne_rumpf_api_wird_trotzdem_gesetzt():
    p = _lauf(WAISE, mit_rumpf_api=False)
    assert p["reihenfolge"] == ["setSignatureAsync"] and p["gesetzt"] == "<p>SIG</p>"


def test_mehrere_waisen_alle_ausserhalb_der_huelle_weg_der_in_der_huelle_bleibt():
    zwei = WAISE.replace("</body>", "") + MIT_HUELLE.replace("<body dir=\"ltr\">", "")
    p = _lauf(zwei)
    assert p["reihenfolge"] == ["setAsync", "setSignatureAsync"]
    assert p["rumpf"].count("exo-sig-s") == 1 and "Viele Grüße" in p["rumpf"]
    assert "Retail Manager" not in p["rumpf"]


# ── Gateway: Zählung und Logzeile ───────────────────────────────────────────

def _mime(html):
    import email
    return email.message_from_string(
        'From: a@firma.example\nTo: b@firma.example\nSubject: x\n'
        'Content-Type: text/html; charset=utf-8\n\n' + html)


def test_gateway_zaehlt_die_bloecke_im_verfassenbereich():
    doppelt = ('<body><div><div id="x_exo-sig-s"><p>A</p></div></div><div><br></div>'
               '<div id="Signature"><div id="x_exo-sig-s"><p>B</p></div></div></body>')
    assert mail_processor.addin_bloecke_anzahl(_mime(doppelt)) == 2
    assert mail_processor.addin_bloecke_anzahl(_mime(MIT_HUELLE)) == 1
    assert mail_processor.addin_bloecke_anzahl(_mime(NUR_TEXT)) == 0


def test_mehr_als_ein_block_wird_protokolliert(caplog):
    doppelt = ('<body><div><div id="x_exo-sig-s"><p>A</p></div></div><div><br></div>'
               '<div id="Signature"><div id="x_exo-sig-s"><p>B</p></div></div></body>')
    with caplog.at_level(logging.WARNING):
        n = mail_processor.doppelte_addin_bloecke_melden(_mime(doppelt), "adele@firma.example")
    assert n == 2
    assert any("SIGNATUR doppelt im Entwurf von adele@firma.example: 2" in r.message
               for r in caplog.records)


@pytest.mark.parametrize("html", [MIT_HUELLE, NUR_TEXT])
def test_ein_oder_kein_block_bleibt_still(caplog, html):
    with caplog.at_level(logging.WARNING):
        mail_processor.doppelte_addin_bloecke_melden(_mime(html), "adele@firma.example")
    assert not [r for r in caplog.records if "SIGNATUR doppelt" in r.message]


def test_der_handler_ruft_die_meldung_am_entscheidungspunkt():
    """Strukturprüfung: angeschlossen an die Stelle, die `_im_entwurf` bestimmt."""
    import inspect
    import handler
    quelltext = inspect.getsource(handler)
    i = quelltext.index("_im_entwurf = (not suppress_html_sig")
    assert "doppelte_addin_bloecke_melden(msg, sender)" in quelltext[i:i + 2500]
