"""HTML mit sehr vielen nicht geschlossenen Tags hält weder den Mailfluss noch das Webmail auf."""
import asyncio
import time

import pytest

import handler
import html_last
import loop_detector
import notbetrieb_lesen
import notbetrieb_senden
import reinject
from test_intern_und_auftrag import EXTERN, MAX, _mail, _Sitzung, _Umschlag, anlage  # noqa: F401

SCHLIMM = ["<", "<!--", "<div ", "<style>", "<script>", '<a href="', "<!--[if"]


@pytest.mark.parametrize("stueck", SCHLIMM)
def test_erkannt_und_entschaerft_wird_nur_das_schlimme(stueck):
    html = "<html><body><p>Hallo</p>" + stueck * 40_000 + "</body></html>"
    assert html_last.zu_aufwendig(html)
    assert "<" not in html_last.entschaerfen(html) and "Hallo" in html_last.entschaerfen(html)


@pytest.mark.parametrize("html", [
    "", "<p>a &lt; b</p>" * 50_000, "<div><table><tr><td>" * 40_000,
    "<img src='data:image/png;base64," + "A" * 5_000_000 + "'>" * 1 + "<p>x</p>" * 1000,
    "<style>p{}</style><!-- x -->" * 5_000 + "Text " * 100_000,
    "<a name='x'>Text</p>" * 20_000, "wenn 3 < 5 und 7 < 9 ist " * 60,
    "<p>3 < 5 < 7</p>" * 200 + "<p>Text</p>" * 200_000])
def test_echte_mails_bleiben_unberuehrt(html):
    assert not html_last.zu_aufwendig(html) and html_last.entschaerfen(html) is html


def _lauf(roh):
    return asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(MAX, [EXTERN], roh)))


def test_mail_geht_unveraendert_hinaus_statt_den_prozess_festzuhalten(anlage, monkeypatch):  # noqa: F811
    anlage["werte"]["FALLBACK_ON_ERROR"] = True
    raus = []
    monkeypatch.setattr(reinject, "send", lambda *a, **k: raus.append(a[2]))
    roh = _mail([EXTERN], koerper="<div " * 40_000)
    t = time.perf_counter()
    assert _lauf(roh).startswith("250")
    assert time.perf_counter() - t < 5
    (weg,) = raus
    assert roh.split(b"\r\n\r\n", 1)[1] == weg.split(b"\r\n\r\n", 1)[1]        # Inhalt byte-gleich, keine Signatur
    assert loop_detector.header_name().encode() in weg                        # keine Schleife
    assert anlage["ereignisse"][-1] == "fallback"


def test_unbekannter_zeichensatz_stoert_die_pruefung_nicht():
    import email
    html_last.pruefen(email.message_from_string("Content-Type: text/html; charset=gibtsnicht\r\n\r\n<p>x</p>"))


def test_webmail_zeigt_solche_post_ohne_zu_haengen():
    import email
    import email.policy
    html = "<p>Hallo Max</p>" + "<div " * 100_000
    msg = email.message_from_bytes(("Content-Type: text/html; charset=utf-8\r\n\r\n" + html).encode(),
                                   policy=email.policy.default)
    t = time.perf_counter()
    assert "Hallo Max" in notbetrieb_lesen._klartext(msg)
    assert notbetrieb_lesen.markieren_html(html, ["max"]) == html
    assert "Hallo Max" in notbetrieb_senden.html_zu_text(html)
    assert "Hallo Max" in notbetrieb_senden._rumpf_und_stile(html)[0]
    assert time.perf_counter() - t < 5
