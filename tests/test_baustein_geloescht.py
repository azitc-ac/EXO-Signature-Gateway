"""Gelöschte Bausteine: Hat das Verfassen-Add-in einen Baustein gesetzt (Kopf) und steht er
im Verfassenbereich nicht mehr, hat ihn jemand gelöscht. Je Baustein entscheidet
BAUSTEIN_<X>_WIEDER_EINFUEGEN: das Gateway fügt ihn wieder an (Vorgabe) oder lässt ihn weg.
Ohne Kopf (Add-in hat nie etwas gesetzt) fügt das Gateway ihn an wie bisher."""
import email
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))
sys.path.insert(0, str(WURZEL / "tests"))

import mail_processor  # noqa: E402
import policies  # noqa: E402
import settings_store  # noqa: E402
from test_richtlinienergebnis import anlage  # noqa: E402,F401
from test_zusatz_doppelt import _senden, _mail  # noqa: E402

KOPF_ZUSATZ = "X-Exo-Sig-Zusatz: banner,disclaimer\r\n"
# Kette = Wahl des Add-ins bei Antworten, Vorlage = es hat wirklich eine Signatur eingesetzt.
KOPF_SIG = "X-Exo-Sig-Kette: 0\r\nX-Exo-Sig-Vorlage: abc1234567\r\n"
BAN = {"slot": "banner", "vorlage": "B", "html": "<p>Zeile eins des Banners</p>", "txt": ""}
BILD = {"slot": "banner", "vorlage": "B", "html": '<img src="x.png">', "txt": ""}


@pytest.fixture
def beide(anlage):
    anlage["BAUSTEIN_BANNER_ADDIN"] = True
    anlage["BAUSTEIN_DISCLAIMER_ADDIN"] = True
    anlage["BAUSTEIN_SIG_GATEWAY"] = False
    return anlage


@pytest.fixture
def sig(anlage):
    anlage["BAUSTEIN_SIG_ADDIN"] = True
    anlage["BAUSTEIN_SIG_GATEWAY"] = True
    return anlage


def _msg(html, kopf=""):
    return email.message_from_bytes(_mail(html, kopf))


# ── Banner / Disclaimer ─────────────────────────────────────────────────────

def test_gelöschter_zusatz_wird_standardmaessig_wieder_angehaengt(beide):
    namen, _ = _senden(beide, "<p>Text</p>", kopf=KOPF_ZUSATZ)
    assert namen == ["StdBan", "StdDis"]


def test_gelöschter_zusatz_bleibt_weg_wenn_so_gewaehlt(beide):
    beide["BAUSTEIN_BANNER_WIEDER_EINFUEGEN"] = False
    beide["BAUSTEIN_DISCLAIMER_WIEDER_EINFUEGEN"] = False
    namen, _ = _senden(beide, "<p>Text</p>", kopf=KOPF_ZUSATZ)
    assert namen == []


def test_nur_der_gewaehlte_baustein_bleibt_weg(beide):
    beide["BAUSTEIN_BANNER_WIEDER_EINFUEGEN"] = False
    namen, _ = _senden(beide, "<p>Text</p>", kopf=KOPF_ZUSATZ)
    assert namen == ["StdDis"]


def test_ohne_kopf_wird_angehaengt_auch_wenn_gelassen(beide):
    """Nie gesetzt ist nicht gelöscht."""
    beide["BAUSTEIN_BANNER_WIEDER_EINFUEGEN"] = False
    beide["BAUSTEIN_DISCLAIMER_WIEDER_EINFUEGEN"] = False
    namen, _ = _senden(beide, "<p>Text</p>")
    assert namen == ["StdBan", "StdDis"]


def test_vorhandener_zusatz_mit_kopf_wird_nicht_verdoppelt(beide):
    namen, _ = _senden(beide, "<p>Text</p><div><p>[StdBan]</p><p>[StdDis]</p></div>", kopf=KOPF_ZUSATZ)
    assert namen == ["StdBan", "StdDis"]


def test_erkennung_meldet_geloeschte_slots():
    liste = []
    r = mail_processor.zusatz_im_entwurf(_msg("<p>x</p>", "X-Exo-Sig-Zusatz: banner\r\n"), [BAN], geloescht=liste)
    assert r == {} and liste == ["banner"]
    liste = []
    r = mail_processor.zusatz_im_entwurf(_msg("<p>x</p>", "X-Exo-Sig-Zusatz: banner\r\n"), [BAN],
                                         geloescht_lassen={"banner"}, geloescht=liste)
    assert r == {"banner": "kopf"} and liste == ["banner"]


def test_teil_ohne_text_bleibt_am_kopf_erkannt():
    """Ein reines Bild lässt sich am Inhalt nicht prüfen — dort gilt der Kopf, sonst käme es doppelt."""
    assert mail_processor.zusatz_im_entwurf(_msg("<p>x</p>", "X-Exo-Sig-Zusatz: banner\r\n"), [BILD]) == {"banner": "kopf"}


# ── Signatur ────────────────────────────────────────────────────────────────

def test_geloeschte_signatur_wird_standardmaessig_wieder_angehaengt(sig):
    namen, _ = _senden(sig, "<p>Text</p>", kopf=KOPF_SIG)
    assert any("Sig" in n for n in namen), namen


def test_geloeschte_signatur_bleibt_weg_wenn_so_gewaehlt(sig, caplog):
    sig["BAUSTEIN_SIG_WIEDER_EINFUEGEN"] = False
    with caplog.at_level("INFO"):
        namen, _ = _senden(sig, "<p>Text</p>", kopf=KOPF_SIG)
    assert not any("Sig" in n for n in namen), namen
    assert "vom Nutzer im Entwurf gelöscht → gelassen" in caplog.text


def test_signatur_ohne_kopf_wird_angehaengt_auch_wenn_gelassen(sig):
    sig["BAUSTEIN_SIG_WIEDER_EINFUEGEN"] = False
    namen, _ = _senden(sig, "<p>Text</p>")
    assert any("Sig" in n for n in namen), namen


# ── Wo das Gateway nichts baut, gibt es nichts einzufügen ──────────────────

def test_wieder_einfuegen_gilt_nur_wo_das_gateway_den_baustein_baut(anlage):
    anlage["BAUSTEIN_BANNER_GATEWAY"] = True
    assert policies.wieder_einfuegen("banner") is True
    anlage["BAUSTEIN_BANNER_WIEDER_EINFUEGEN"] = False
    assert policies.wieder_einfuegen("banner") is False
    anlage["BAUSTEIN_BANNER_WIEDER_EINFUEGEN"] = True
    anlage["BAUSTEIN_BANNER_GATEWAY"] = False
    assert policies.wieder_einfuegen("banner") is False


def test_schluessel_sind_deklariert_und_vorgabe_ist_einfuegen():
    for b in ("SIG", "BANNER", "DISCLAIMER"):
        assert settings_store.DEFAULTS[f"BAUSTEIN_{b}_WIEDER_EINFUEGEN"] is True


def test_luecken_nur_wenn_das_addin_baut_und_das_gateway_nicht():
    """Die Box „Ohne das Gateway als Rückfall“ beschreibt Lücken des Add-ins; baut niemand den Baustein, gibt es keine."""
    t = (WURZEL / "app/webui/templates/settings_signature.html").read_text(encoding="utf-8")
    assert ("_BQ.filter(b => b !== 'intern' && document.getElementById('bq-' + b + '-addin').checked\n"
            "                                    && !document.getElementById('bq-' + b + '-gateway').checked)") in t
    assert "box.hidden = !betroffen.length" in t
    for b in ("sig", "intern", "banner", "disclaimer"):
        assert f'id="bq-niemand-{b}"' in t
