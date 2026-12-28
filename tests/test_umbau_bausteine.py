"""Signatur, Banner und Disclaimer der Outlook-Add-ins: vom Einsetzen bis zum Versand.

* „Vom Nutzer gelöscht“ gilt nur, wenn das Add-in wirklich eine Signatur eingesetzt hat.
* Gelten nach einem Wechsel von Empfänger oder Absender andere Zusätze, wird der Block neu gesetzt —
  aber nie über etwas hinweg, das jemand hineingeschrieben hat.
* Von Hand gewählte Signaturen bringen Banner und Disclaimer mit und bleiben bei solchen Wechseln stehen.
* Wechselt eine Kampagne zwischen Schreiben und Senden, trägt die Mail genau einen Banner.
* Im Modus „Add-in“ entscheidet über interne Mails allein INTERN_BEHAELT.
"""
import asyncio
import email
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))
sys.path.insert(0, str(WURZEL / "tests"))

import addin_block  # noqa: E402
import graph_client  # noqa: E402
import intern  # noqa: E402
import policies  # noqa: E402
import settings_store  # noqa: E402
import sig_thread  # noqa: E402
import signature_engine  # noqa: E402
from test_addin_verfassen import _Req, _token, rendern, umgebung  # noqa: E402,F401
from test_richtlinienergebnis import ABS, EXTERN, _Sitzung, _Umschlag, _namen, anlage  # noqa: E402,F401
from webui.routen import addin, addin_senden, addin_verfassen as av  # noqa: E402

pytestmark = pytest.mark.usefixtures("gateway_signiert")

NODE = shutil.which("node")
braucht_node = pytest.mark.skipif(not NODE, reason="node fehlt (in der CI vorhanden)")
KETTE, VORLAGE, HAND = sig_thread.ADDIN_KOPF, sig_thread.VORLAGE_KOPF, sig_thread.HAND_KOPF
ZUSATZ = sig_thread.ZUSATZ_KOPF


# ── Versand ──────────────────────────────────────────────────────────────────

def _versenden(anlage, inhalt, koepfe=None, typ="text/html"):  # noqa: F811
    import handler
    kopf = "".join(f"{k}: {v}\r\n" for k, v in (koepfe or {}).items())
    if typ == "text/html":
        inhalt = f"<html><body>{inhalt}</body></html>"
    roh = (f"From: {ABS}\r\nTo: {EXTERN}\r\nSubject: Hallo\r\nMessage-ID: <m1@firma.example>\r\n{kopf}"
           f"MIME-Version: 1.0\r\nContent-Type: {typ}; charset=utf-8\r\n\r\n{inhalt}\r\n").encode()
    anlage["_zugestellt"].clear()
    asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(ABS, [EXTERN], roh)))
    aus = next(a for a in anlage["_zugestellt"][-1] if isinstance(a, (bytes, bytearray)))
    msg = email.message_from_bytes(aus)
    teil = next(p for p in msg.walk() if p.get_content_type() == typ)
    return msg, teil.get_payload(decode=True).decode()


@pytest.fixture
def ohne_wieder(anlage):  # noqa: F811
    anlage["BAUSTEIN_SIG_WIEDER_EINFUEGEN"] = False
    return anlage


@pytest.mark.parametrize("addin_baut", [False, True])
def test_antwort_ohne_eingesetzte_signatur_bekommt_die_des_gateways(ohne_wieder, addin_baut):
    """Der Ketten-Kopf steht auch da, wenn das Add-in keine Signatur baut oder sie zu groß war."""
    ohne_wieder["BAUSTEIN_SIG_ADDIN"] = addin_baut
    _, html = _versenden(ohne_wieder, "<p>Antwort</p>", {KETTE: "0"})
    assert "StdSig" in _namen(html)


def test_wirklich_geloeschte_signatur_bleibt_weg(ohne_wieder):
    _, html = _versenden(ohne_wieder, "<p>Antwort</p>",
                         {KETTE: "0", VORLAGE: sig_thread.vorlage_kennung("StdSig")})
    assert "StdSig" not in _namen(html)


def test_koepfe_der_add_ins_gehen_nicht_hinaus(anlage):  # noqa: F811
    msg, _ = _versenden(anlage, "<p>x</p>", {VORLAGE: "abc", HAND: "abc", ZUSATZ: "keine; stand=1; block=0-0"})
    assert not [k for k in (VORLAGE, HAND, ZUSATZ) if k in msg]


# ── Kampagnenwechsel ─────────────────────────────────────────────────────────

@pytest.fixture
def kampagne(anlage, monkeypatch):  # noqa: F811
    """Add-in und Gateway bauen Banner und Disclaimer; „Alt“ ist der Banner einer abgelaufenen Kampagne."""
    anlage.update(BAUSTEIN_BANNER_ADDIN=True, BAUSTEIN_DISCLAIMER_ADDIN=True,
                  BANNER_CAMPAIGNS=[{"name": "Messe", "banner": "Alt", "enabled": False}])
    monkeypatch.setattr(signature_engine, "vorlage_da", lambda n: True)
    # Wie im Betrieb: Ohne Angabe liefert die Liste nur Signaturen, Banner stehen unter ihrer eigenen Art.
    monkeypatch.setattr(signature_engine, "list_templates", lambda art="signatur": {
        "signatur": ["StdSig"], "banner": ["Alt", "Weg", "StdBan"], "disclaimer": ["StdDis"]}.get(art, []))
    return anlage


def _teil(slot, name, html=None):
    return {"slot": slot, "vorlage": name, "html": f"<p>[{name}]</p>" if html is None else html, "txt": f"[{name}]"}


def _entwurf(*teile, sig="StdSig", kopf=True):
    """(HTML, Köpfe) wie nach dem Einsetzen durch das Verfassen-Add-in."""
    import mail_processor
    block = mail_processor.markiert(f"<p>[{sig}]</p>") + addin_block.zusatz_html(list(teile))
    k = {ZUSATZ: addin_block.kennzeichen(ABS, block, list(teile)), VORLAGE: sig_thread.vorlage_kennung(sig)}
    return f"<p>Text</p>{block}", k if kopf else {}


@pytest.mark.parametrize("kopf", [True, False], ids=["mit Kopf", "Handy ohne Kopf"])
def test_nach_kampagnenwechsel_genau_der_gueltige_banner(kampagne, kopf):
    html, k = _entwurf(_teil("banner", "Alt"), _teil("disclaimer", "StdDis"), kopf=kopf)
    _, aus = _versenden(kampagne, html, k)
    assert _namen(aus) == ["StdSig", "StdBan", "StdDis"]


def test_classic_ohne_anfuehrungszeichen_und_kommentare(kampagne):
    html, k = _entwurf(_teil("banner", "Alt"), _teil("disclaimer", "StdDis"))
    html = addin_block._KOMMENTAR.sub("", html).replace('id="', "id=").replace('" class="exo-gateway-zusatz"', "") \
        .replace('" class="exo-gateway-sig"', "").replace('exo-zusatz-banner"', "exo-zusatz-banner") \
        .replace('exo-zusatz-disclaimer"', "exo-zusatz-disclaimer")
    assert "id=exo-zusatz-banner>" in html
    _, aus = _versenden(kampagne, html, k)
    assert _namen(aus) == ["StdSig", "StdBan", "StdDis"]


def test_kampagnenbanner_nur_aus_bild(kampagne, monkeypatch):
    echt = signature_engine.render
    bild = {"Alt": '<img src="https://firma.example/alt.png">', "StdBan": '<img src="https://firma.example/neu.png">'}
    monkeypatch.setattr(signature_engine, "render",
                        lambda u, template_name=None, **kw: (bild[template_name], "") if template_name in bild
                        else echt(u, template_name, **kw))
    for kopf in (True, False):
        html, k = _entwurf(_teil("banner", "Alt", bild["Alt"]), kopf=kopf)
        _, aus = _versenden(kampagne, html, k)
        assert (aus.count("alt.png"), aus.count("neu.png")) == (0, 1)
        html, k = _entwurf(_teil("banner", "StdBan", bild["StdBan"]), kopf=kopf)
        assert _versenden(kampagne, html, k)[1].count("neu.png") == 1       # Normalfall


def test_gleicher_banner_bleibt_an_seiner_stelle(kampagne):
    html, k = _entwurf(_teil("banner", "StdBan"), _teil("disclaimer", "StdDis"))
    _, aus = _versenden(kampagne, html, k)
    assert _namen(aus) == ["StdSig", "StdBan", "StdDis"] and html in aus


def test_kampagne_zu_ende_und_kein_banner_mehr(kampagne):
    kampagne["TEMPLATE_POLICIES"] = {"sig": "StdSig", "disclaimer": "StdDis"}
    html, k = _entwurf(_teil("banner", "Alt"), _teil("disclaimer", "StdDis"))
    _, aus = _versenden(kampagne, html, k)
    assert _namen(aus) == ["StdSig", "StdDis"]


def test_disclaimer_nur_vom_addin_ueberlebt_den_bannertausch(kampagne):
    kampagne["BAUSTEIN_DISCLAIMER_GATEWAY"] = False
    html, k = _entwurf(_teil("banner", "Alt"), _teil("disclaimer", "StdDis"))
    _, aus = _versenden(kampagne, html, k)
    assert sorted(_namen(aus)) == ["StdBan", "StdDis", "StdSig"]


def test_baut_nur_das_addin_bleibt_der_eingesetzte(kampagne):
    kampagne["BAUSTEIN_BANNER_GATEWAY"] = False
    html, k = _entwurf(_teil("banner", "Alt"))
    _, aus = _versenden(kampagne, html, k)
    assert _namen(aus) == ["StdSig", "Alt", "StdDis"]


@pytest.fixture
def warnungen(monkeypatch):
    """Direkt am Modul: `caplog` hängt daran, was andere Tests an der Protokollierung umgestellt haben."""
    aus = []
    monkeypatch.setattr(addin_block.log, "warning", lambda text, *a: aus.append(text % a if a else text))
    return aus


@pytest.mark.parametrize("kopf", [True, False])
def test_veraenderter_banner_bleibt_und_bekommt_keinen_zweiten(kampagne, kopf, warnungen):
    html, k = _entwurf(_teil("banner", "Alt"), kopf=kopf)
    html = html.replace("<p>[Alt]</p>", "<p>[Alt]</p><p>Bitte beachte unsere Urlaubszeiten</p>")
    _, aus = _versenden(kampagne, html, k)
    assert "Urlaubszeiten" in aus and "StdBan" not in aus and "Alt" in aus
    assert any("BANNER:" in w for w in warnungen)


def test_unbekannter_banner_mit_passendem_abdruck_wird_ersetzt(kampagne):
    """Kampagne und Vorlage inzwischen gelöscht: Der Abdruck im Kopf belegt den eigenen Block."""
    html, k = _entwurf(_teil("banner", "Geloescht", "<p>Sommerfest im Park</p>"))
    _, aus = _versenden(kampagne, html, k)
    assert "Sommerfest" not in aus and "StdBan" in aus
    html, _ = _entwurf(_teil("banner", "Geloescht", "<p>Sommerfest im Park</p>"))
    _, aus = _versenden(kampagne, html)                       # ohne Beleg: bleibt, kein zweiter
    assert "Sommerfest" in aus and "StdBan" not in aus


def _ohne_ids(html, *ids):
    """Der Client behält die Bereiche, verwirft aber ihre Kennung."""
    import re
    html = addin_block._KOMMENTAR.sub("", html)
    for i in ids:
        assert f'id="{i}"' in html
        html = re.sub(rf'<div id="{i}"[^>]*>', "<div>", html)
    return html


KURZ = {"Alt": "<p>Messe</p><p>Halle 5</p>", "StdBan": "<p>[StdBan]</p>"}
BILD = {"Alt": '<img src="https://firma.example/alt.png">', "StdBan": "<p>[StdBan]</p>"}


@pytest.fixture(params=[KURZ, BILD], ids=["kurzer Text", "nur Bild"])
def schwieriger_banner(request, kampagne, monkeypatch):
    echt = signature_engine.render
    monkeypatch.setattr(signature_engine, "render",
                        lambda u, template_name=None, **kw: (request.param[template_name], "") if template_name in request.param
                        else echt(u, template_name, **kw))
    return request.param["Alt"]


def test_innere_kennung_verloren_wird_trotzdem_getauscht(kampagne, schwieriger_banner):
    html, k = _entwurf(_teil("banner", "Alt", schwieriger_banner), _teil("disclaimer", "StdDis"))
    _, aus = _versenden(kampagne, _ohne_ids(html, "exo-zusatz-banner", "exo-zusatz-disclaimer"), k)
    assert _namen(aus) == ["StdSig", "StdBan", "StdDis"] and "Halle 5" not in aus and "alt.png" not in aus


TABELLE = ('<table class=MsoNormalTable border=0><tr><td><p class=MsoNormal>&#128640; Neu im Blog</p>'
           '<table><tr><td><a href="https://firma.example/blog">Lesen</a></td></tr></table></td></tr></table>')


@pytest.mark.parametrize("banner", [TABELLE, '<table><tr><td><img src="https://firma.example/alt.png"></td></tr></table>'],
                         ids=["Text", "nur Bild"])
@pytest.mark.parametrize("kampagne_aktiv", [False, True], ids=["Kampagne zu Ende", "Kampagne begonnen"])
def test_classic_verliert_die_kennung_um_eine_tabelle(kampagne, monkeypatch, banner, kampagne_aktiv):
    """Classic verwirft beim Senden die Bereiche um einen Banner aus einer Tabelle: Er steht nackt hinter der Signatur,
    der Disclaimer behält seine Kennung. Getauscht wird trotzdem, genau einmal, und der Banner bleibt vor dem Disclaimer."""
    echt = signature_engine.render
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, **kw:
                        (banner, "") if template_name == "Alt" else echt(u, template_name, **kw))
    html, k = _entwurf(_teil("banner", "Alt", banner), _teil("disclaimer", "StdDis"))
    dis = addin_block.teil_markiert("disclaimer", _teil("disclaimer", "StdDis")["html"])
    nackt = html[:html.index("<!-- exo-zusatz") if "<!-- exo-zusatz" in html else html.index('<div id="exo-zusatz-s"')] + banner + dis
    assert "exo-zusatz-banner" not in nackt and "exo-zusatz-disclaimer" in nackt
    if kampagne_aktiv:
        kampagne["TEMPLATE_POLICIES"] = {**kampagne["TEMPLATE_POLICIES"], "banner": "NeuBan"}
    _, aus = _versenden(kampagne, nackt, k)
    assert _namen(aus) == ["StdSig", "NeuBan" if kampagne_aktiv else "StdBan", "StdDis"]
    assert "Neu im Blog" not in aus and "alt.png" not in aus
    # Hineingeschrieben: bleibt, und kein zweiter kommt dazu.
    if banner == TABELLE:
        _, aus = _versenden(kampagne, nackt.replace("Neu im Blog", "Neu im Blog, schau mal"), k)
        assert "schau mal" in aus


def test_echtes_html_aus_outlook_classic(kampagne, monkeypatch):
    """Echtes HTML aus Outlook classic mit dem Banner einer beendeten Kampagne."""
    from pathlib import Path
    html = (Path(__file__).parent / "daten" / "outlook_classic_kampagnenbanner.html").read_text("utf-8")
    vorlage = ('<table><tr><td>&#128640; <b>Neu im Contoso-Blog:</b> Tipps rund um sichere E-Mail &mdash; '
               '<a href="https://contoso.example/blog">jetzt lesen</a>.</td></tr></table>')
    echt = signature_engine.render
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, **kw:
                        (vorlage, "") if template_name == "Alt" else echt(u, template_name, **kw))
    _, k = _entwurf(_teil("banner", "Alt", vorlage))
    assert "exo-zusatz-banner" not in html and "exo-zusatz-disclaimer" in html
    _, aus = _versenden(kampagne, html, k)
    assert "Contoso-Blog" not in aus and aus.count("[StdBan]") == 1
    assert "Max Mustermann" in aus and "Diese Nachricht kann vertrauliche" in aus and aus.count("cid:image001") == 1


MESSE = "<table><tr><td>TERMIN</td><td>Besuchen Sie uns auf der Fachmesse in Halle 5</td></tr></table>"


@pytest.mark.parametrize("neu", ['<img src="https://firma.example/neu.png">', "<p>[StdBan]</p>"], ids=["Bild", "Text"])
@pytest.mark.parametrize("alt_text", ["TERMINBesuchen Sie uns auf der Fachmesse in Halle 5", "TERMINBesuchen Sie uns auf der Fachmesse"],
                         ids=["ganz", "gekuerzt"])
def test_classic_macht_aus_dem_textbanner_ein_bild(kampagne, monkeypatch, neu, alt_text):
    """Outlook classic verwandelt einen Banner mit Text beim Senden in ein Bild, der Text steht im alt-Text. Der alte muss
    heraus und der gültige hinein; ist er selbst der gültige, kommt kein zweiter dazu."""
    echt = signature_engine.render
    inhalt = {"Alt": MESSE, "StdBan": neu}
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, **kw:
                        (inhalt[template_name], "") if template_name in inhalt else echt(u, template_name, **kw))
    html, k = _entwurf(_teil("banner", "Alt", MESSE), _teil("disclaimer", "StdDis"))
    bild = f'<p class=MsoNormal><img width=600 src="cid:image002.png@01DD" alt="{alt_text}"></p>'
    dis = addin_block.teil_markiert("disclaimer", "<p>[StdDis]</p>")
    logo = '<img src="cid:image001.png@01DD" alt="Logo TERMIN">'
    nackt = html[:html.index("<!-- exo-zusatz")] + logo + bild + dis
    _, aus = _versenden(kampagne, nackt, k)
    assert "image002" not in aus and "image001" in aus
    assert aus.count("neu.png" if "img" in neu else "[StdBan]") == 1 and aus.count("[StdDis]") == 1
    kampagne["TEMPLATE_POLICIES"] = {**kampagne["TEMPLATE_POLICIES"], "banner": "Alt"}
    _, aus = _versenden(kampagne, nackt, k)
    assert aus.count("image002") == 1 and "Halle 5</td>" not in aus, "zweiter Banner neben dem Bild"


def test_kopf_eines_anderen_banners_belegt_keinen_aus_bild(kampagne, monkeypatch):
    """Der alte Banner ist nicht zu finden, der gültige besteht nur aus einem Bild: Der Kopf nennt den alten und darf nicht als
    Beleg für den neuen gelten, sonst ginge die Mail ohne Banner hinaus."""
    echt = signature_engine.render
    inhalt = {"Alt": MESSE, "StdBan": '<img src="https://firma.example/neu.png">'}
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, **kw:
                        (inhalt[template_name], "") if template_name in inhalt else echt(u, template_name, **kw))
    html, k = _entwurf(_teil("banner", "Alt", MESSE))
    assert _versenden(kampagne, html[:html.index("<!-- exo-zusatz")], k)[1].count("neu.png") == 1


@pytest.mark.parametrize("art", ["banner", "signatur", None], ids=["Banner", "alte Art", "ohne Angabe"])
def test_banner_wird_an_seiner_kennung_unter_echten_vorlagen_gefunden(monkeypatch, tmp_path, art):
    """Mit echten Dateien statt einer nachgebauten Liste: Banner stehen nicht unter den Signaturen."""
    import config
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(tmp_path))
    (tmp_path / "Messe.html").write_text(MESSE, encoding="utf-8")
    if art:
        (tmp_path / "Messe.meta.json").write_text(json.dumps({"kind": art}), encoding="utf-8")
    assert addin_block._name_zur_kennung(sig_thread.vorlage_kennung("Messe")) == "Messe"
    assert addin_block._name_zur_kennung("0123456789") == "" and addin_block._name_zur_kennung("") == ""


def test_bild_des_alten_banners_geht_mit_seinem_anhang():
    import mail_processor
    msg = email.message_from_string(
        "MIME-Version: 1.0\nContent-Type: multipart/related; boundary=B\n\n--B\nContent-Type: text/html; charset=utf-8\n\n"
        '<p>Text</p><img src="cid:logo@x" alt="Logo"><img src="cid:alt@x" alt="TERMINBesuchen Sie uns auf der Fachmesse in Halle 5">\n'
        "--B\nContent-Type: image/png\nContent-ID: <logo@x>\n\nA\n--B\nContent-Type: image/png\nContent-ID: <alt@x>\n\nB\n--B--\n")
    addin_block._bild_entfernen(msg, addin_block.als_bild(mail_processor.extract_html(msg), MESSE))
    assert [t.get("Content-ID") for t in msg.walk() if t.get_content_type() == "image/png"] == ["<logo@x>"]
    assert "cid:alt@x" not in mail_processor.extract_html(msg) and "cid:logo@x" in mail_processor.extract_html(msg)


@pytest.mark.parametrize("behaelt,bleibt", [("disclaimer", []), ("beide", ["StdBan"])])
def test_interne_mail_verliert_den_banner_fuer_externe(kampagne, monkeypatch, behaelt, bleibt):
    """Von Hand gewählte Signatur, danach nur noch Kollegen im An-Feld: Hat das Add-in den Block nicht gewechselt, nimmt das
    Gateway den Banner heraus. Hineingeschriebenes bleibt."""
    import intern
    kampagne.update(INTERN_BEHAELT=behaelt, SIGN_INTERNAL_ONLY_MAIL=True)
    monkeypatch.setattr(intern, "alle_intern", lambda *a, **kw: True)
    html, k = _entwurf(_teil("banner", "Alt"), _teil("disclaimer", "StdDis"))
    _, aus = _versenden(kampagne, html, k)
    assert _namen(aus) == ["StdSig", *bleibt, "StdDis"]
    _, aus = _versenden(kampagne, html.replace("[Alt]", "[Alt] siehe unten"), k)
    assert "siehe unten" in aus


def test_bild_der_signatur_ist_nicht_der_banner(kampagne, monkeypatch):
    banner = '<table><tr><td><img src="https://firma.example/alt.png"></td></tr></table>'
    logo = '<table><tr><td><img src="https://firma.example/logo.png"></td></tr></table>'
    echt = signature_engine.render
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, **kw:
                        (banner, "") if template_name == "Alt" else echt(u, template_name, **kw))
    html, k = _entwurf(_teil("banner", "Alt", banner))
    nackt = html[:html.index("<!-- exo-zusatz")].replace("<p>[StdSig]</p>", logo + "<p>[StdSig]</p>") + banner
    _, aus = _versenden(kampagne, nackt, k)
    assert (aus.count("logo.png"), aus.count("alt.png"), aus.count("StdBan")) == (1, 0, 1)


def test_alle_kennungen_verloren_nie_ein_zweiter_banner(kampagne, schwieriger_banner, warnungen):
    html, k = _entwurf(_teil("banner", "Alt", schwieriger_banner))
    # Auch die Bereiche selbst sind weg: Der Banner liegt lose zwischen dem übrigen Text, ohne sichere Grenzen.
    ohne = html[:html.index("<!-- exo-zusatz")] + schwieriger_banner
    _, aus = _versenden(kampagne, ohne, k)
    assert schwieriger_banner in aus and "StdBan" not in aus and any("BANNER:" in w for w in warnungen)
    _, aus = _versenden(kampagne, ohne.replace(schwieriger_banner, ""), k)          # wirklich gelöscht
    assert "StdBan" in aus


@pytest.mark.parametrize("hinter", ["Halle 5</p>", "[StdDis]</p>"], ids=["mitten", "am Ende"])
def test_innere_kennung_verloren_und_hineingeschrieben_bleibt(kampagne, hinter):
    html, k = _entwurf(_teil("banner", "Alt", KURZ["Alt"]), _teil("disclaimer", "StdDis"))
    html = _ohne_ids(html, "exo-zusatz-banner", "exo-zusatz-disclaimer").replace(hinter, hinter + "<p>Komm vorbei</p>")
    _, aus = _versenden(kampagne, html, k)
    # Mitten im Banner: Er bleibt. Hinter dem Disclaimer: Der Banner ist unberührt und wird getauscht.
    assert "Komm vorbei" in aus and ("StdBan" in aus) == (hinter != "Halle 5</p>")


def test_disclaimer_nur_vom_addin_geht_beim_tausch_nicht_verloren(kampagne):
    kampagne["BAUSTEIN_DISCLAIMER_GATEWAY"] = False
    html, k = _entwurf(_teil("banner", "Alt", KURZ["Alt"]), _teil("disclaimer", "StdDis"))
    _, aus = _versenden(kampagne, _ohne_ids(html, "exo-zusatz-banner", "exo-zusatz-disclaimer"), k)
    assert aus.count("StdDis") == 1 and aus.count("StdBan") == 1 and "Halle 5" not in aus


def test_umgebrochener_gueltiger_banner_gilt_nicht_als_geloescht(kampagne, monkeypatch):
    """Der Client zieht zwei Zeilen zusammen: Der Zeilenvergleich findet nichts, der Abdruck schon."""
    zwei = "<p>Besuche uns im Mai</p><p>auf der Messe in Graz</p>"
    echt = signature_engine.render
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, **kw:
                        (zwei, "") if template_name == "StdBan" else echt(u, template_name, **kw))
    html, k = _entwurf(_teil("banner", "StdBan", zwei))
    html = _ohne_ids(html, "exo-zusatz-banner", "exo-zusatz-s").replace("Mai</p><p>auf", "Mai auf")
    _, aus = _versenden(kampagne, html, k)
    assert aus.count("Messe in Graz") == 1


def test_banner_im_zitat_bleibt_unberuehrt(kampagne):
    alt, _ = _entwurf(_teil("banner", "Alt"))
    _, aus = _versenden(kampagne, f'<p>Antwort</p><div id="divRplyFwdMsg">Von: x</div><blockquote>{alt}</blockquote>')
    assert "[Alt]" in aus and "StdBan" in aus


def test_geloeschter_alter_banner_folgt_dem_haken(kampagne):
    html, k = _entwurf(_teil("banner", "Alt"))
    html = html.replace(addin_block.zusatz_html([_teil("banner", "Alt")]), "")
    assert "StdBan" in _versenden(kampagne, html, k)[1]
    kampagne["BAUSTEIN_BANNER_WIEDER_EINFUEGEN"] = False
    assert "StdBan" not in _versenden(kampagne, html, k)[1]


def test_nur_text_mail_ohne_doppelte_zusaetze(kampagne, monkeypatch):
    """Nur-Text: kein HTML zum Ersetzen. Steht der Zusatz schon da, kommt keiner dazu."""
    monkeypatch.setattr(signature_engine, "render", lambda u, template_name=None, **kw: (
        f"<p>Zeile der Vorlage {template_name}</p>", f"Zeile der Vorlage {template_name}"))
    for banner in ("StdBan", "Alt"):
        _, k = _entwurf(_teil("banner", banner), _teil("disclaimer", "StdDis"))
        text = "Hallo\r\n\r\n" + "\r\n".join(f"Zeile der Vorlage {n}" for n in ("StdSig", banner, "StdDis"))
        _, aus = _versenden(kampagne, text, {**k, sig_thread.TEXT_KOPF: "1"}, typ="text/plain")
        assert [aus.count(f"Vorlage {n}") for n in ("StdSig", banner, "StdDis")] == [1, 1, 1], aus
        assert banner == "StdBan" or "StdBan" not in aus


# ── Entscheidung für interne Empfänger ───────────────────────────────────────

@pytest.mark.parametrize("gateway_schalter", [False, True])
@pytest.mark.parametrize("behaelt,erwartet", [("", []), ("disclaimer", ["disclaimer"]), ("beide", ["banner", "disclaimer"])])
def test_modus_addin_intern_nur_nach_intern_behaelt(anlage, gateway_schalter, behaelt, erwartet):  # noqa: F811
    anlage.update(REINJECT_MODE="addin", SIGN_INTERNAL_ONLY_MAIL=gateway_schalter, INTERN_BEHAELT=behaelt)
    e = policies.entscheiden(ABS, in_kette=False, alle_intern=True, fuer="addin")
    assert [s for s in ("banner", "disclaimer") if e[s]] == erwartet


def test_andere_modi_intern_unveraendert(anlage):  # noqa: F811
    anlage.update(BAUSTEIN_BANNER_ADDIN=True, INTERN_BEHAELT="beide")
    e = policies.entscheiden(ABS, in_kette=False, alle_intern=True, fuer="addin")
    assert e["banner"] is None and e["grund"] == policies.GRUND_INTERN_UNVERAENDERT


# ── Abdruck: Gateway und Add-in rechnen dasselbe ─────────────────────────────

_BAUSTEIN_JS = (WURZEL / "app/webui/static/addin_anmeldung.js").read_text(encoding="utf-8")


def _js(ausdruck):
    out = subprocess.run([NODE, "-e", _BAUSTEIN_JS + f"\nprocess.stdout.write(JSON.stringify({ausdruck}));"],
                         capture_output=True, text=True, check=True, timeout=30)
    return json.loads(out.stdout)


BLOCK = ('<!-- a > b --><div id="exo-sig-s"><style>p{color:red}</style><p>Max Mustermann &amp; Söhne</p>'
         '<p>Tel.&nbsp;+43 1 234</p></div>') + "<p>Zeile mit viel Text 0123456789</p>" * 40


@braucht_node
def test_abdruck_ist_in_beiden_sprachen_gleich():
    html = f"<p>Hallo Kunde</p>{BLOCK}"
    ab = addin_block.abdruck(BLOCK)
    assert _js(f"ExoAnmeldung.block.kern({json.dumps(html)})") == addin_block.kern(html)
    assert _js(f"ExoAnmeldung.block.steht({json.dumps(html)}, '{ab}')") is True
    classic = html.replace('"', "").replace("Söhne", "S&ouml;hne").replace("&nbsp;", " ").replace("<p>", "<p class=MsoNormal>")
    assert _js(f"ExoAnmeldung.block.steht({json.dumps(classic)}, '{ab}')") is True
    assert _js(f"ExoAnmeldung.block.steht({json.dumps(html.replace('234', '235'))}, '{ab}')") is False
    # Text direkt dahinter kann in den Signaturbereich geschrieben sein; ein Zitat dahinter ist keiner.
    assert _js(f"ExoAnmeldung.block.steht({json.dumps(html + '<p>PS</p>')}, '{ab}')") is False
    zitat = html + "<div style='border:none;border-top:solid #E1E1E1 1.0pt'><p>Von: Max</p></div>"
    assert _js(f"ExoAnmeldung.block.steht({json.dumps(zitat)}, '{ab}')") is True
    assert _js(f"ExoAnmeldung.block.steht({json.dumps('<blockquote>' + html + '</blockquote>')}, '{ab}')") is False


LINIE = "<div style='border:none;border-top:solid #E5E7EB 1.0pt;padding:6.0pt 0cm 0cm 0cm'>"


@pytest.mark.parametrize("sig", ["<p>Max Mustermann</p>", ""], ids=["mit Signatur", "nur Disclaimer"])
def test_linie_im_block_ist_kein_zitat(sig):
    """Word schreibt eine Linie über dem Disclaimer so um, dass sie wie der Kopf eines Zitats aussieht."""
    block = sig + LINIE + "<p>Diese Nachricht ist vertraulich</p></div>"
    ab = addin_block.abdruck(block)
    antwort = LINIE + "<p>Von: Erika Mustermann</p></div>"

    def steht(html):
        return _js(f"ExoAnmeldung.block.steht({json.dumps(html)}, '{ab}')")
    assert steht("<p>Hallo</p>" + block) is True
    assert steht("<p>Hallo</p>" + block + antwort + "<p>Frage</p>") is True
    assert steht("<p>Hallo</p>" + block + "<p>PS</p>") is False
    assert steht("<p>Hallo</p>" + block + "<p>PS</p>" + antwort) is False
    assert steht("<p>Hallo</p>" + block.replace("vertraulich", "geheim")) is False
    # Der Block steht nur noch im Zitat: eigene Signatur gelöscht.
    assert steht("<p>Hallo</p>" + antwort + block) is False
    assert steht("<p>Hallo</p><blockquote>" + block + "</blockquote>") is False


def test_befund_nennt_zahlen_und_nie_text():
    html = "<p>Streng geheim</p><p>Max Mustermann</p><p>PS Nachsatz</p>"
    ab = addin_block.abdruck("<p>Max Mustermann</p>")
    b = _js(f"ExoAnmeldung.block.befund({json.dumps(html)}, '{ab}')")
    assert "Block 13 gefunden, dahinter 10; kein Lesestand" in b
    assert not any(w in b for w in ("Streng", "geheim", "Mustermann", "Nachsatz"))
    b = _js(f"ExoAnmeldung.block.befund({json.dumps(html.replace('Max', 'Moritz'))}, '{ab}')")
    assert "nicht gefunden" in b


# ── Verfassen-Add-in und Schlussprüfung an einem nachgebauten Entwurf ─────────

OUTLOOK = r"""
var fall = JSON.parse(require('fs').readFileSync(0, 'utf8'));
var p = { gesetzt: [], meldungen: [], messungen: [], abrufe: [], hinweise: [] }, koepfe = fall.koepfe || {}, sitzung = fall.sitzung || {}, empf = fall.empf;
var body = fall.body, von = '', h = {}, stelle = -1, angefasst = false;
function ok(v) { return { status: 'ok', value: v }; }
var item = {
  getComposeTypeAsync: function (cb) { cb(ok({ composeType: 'newMail' })); },
  disableClientSignatureAsync: function (cb) { cb(ok()); },
  notificationMessages: { replaceAsync: function (n, m) { p.hinweise.push(m.message); }, removeAsync: function () {} },
  from: { getAsync: function (cb) { cb(ok({ emailAddress: 'erika@firma-test.example' })); } },
  to: { getAsync: function (cb) { cb(ok([{ emailAddress: empf }])); } },
  body: {
    getTypeAsync: function (cb) { cb(ok('html')); },
    // `verzoegert`: Der Client gibt eine gesetzte Signatur erst nach einer Eingabe heraus (office-js #3104).
    // `umgeschrieben`: Er ändert ihren Text beim Zurückgeben.
    getAsync: function (t, cb) { cb(ok(fall.verzoegert && !angefasst ? fall.body
      : fall.umgeschrieben ? body.split('SIG ').join('SIG [Bild] ') : body)); },
    setAsync: function (t, o, cb) { body = t; angefasst = true; cb(ok()); },
    // Wie Outlook im Web: Der Signaturbereich ist div#Signature und wird im Ganzen ersetzt.
    setSignatureAsync: function (t, o, cb) {
      p.gesetzt.push(t);
      // Outlook classic: ein unsichtbar markierter Bereich ohne div#Signature, im Ganzen ersetzt.
      if (fall.huelle === false) {
        body = (stelle < 0 ? body : body.slice(0, stelle)) + t; stelle = body.length - t.length; cb(ok()); return;
      }
      var neu = '<div id="Signature">' + t + '</div>', a = body.indexOf('<div id="Signature">');
      if (a < 0) body += neu;
      else body = body.slice(0, a) + neu + body.slice(ExoAnmeldung.divEnde(body, a + 20));
      cb(ok());
    } },
  sessionData: { getAsync: function (k, cb) { cb(ok(sitzung[k])); }, setAsync: function (k, v, cb) { sitzung[k] = v; cb(ok()); } },
  internetHeaders: {
    // `kopf`: „klein“ = der Client gibt die Namen klein zurück, „unsichtbar“ = er zeigt dem Ereignis keine Köpfe.
    getAsync: function (n, cb) { var w = {}; n.forEach(function (k) {
      if (k in koepfe && fall.kopf !== 'unsichtbar') w[fall.kopf === 'klein' ? k.toLowerCase() : k] = koepfe[k]; }); cb(ok(w)); },
    setAsync: function (o, cb) { Object.assign(koepfe, o); cb(ok()); } }
};
if (fall.handy) { delete item.internetHeaders; delete item.body.getAsync; delete item.body.setAsync; }
globalThis.Office = { AsyncResultStatus: { Succeeded: 'ok' }, CoercionType: { Html: 'html', Text: 'text' },
  MailboxEnums: { ItemNotificationMessageType: { InformationalMessage: 'i' } },
  actions: { associate: function (n, f) { h[n] = f; } },
  context: { diagnostics: { platform: fall.handy ? 'iOS' : 'PC' }, mailbox: { item: item, userProfile: { emailAddress: 'e@f' } } } };
globalThis.msal = { createNestablePublicClientApplication: function () {
  return Promise.resolve({ acquireTokenSilent: function () { return Promise.resolve({ accessToken: 'T' }); } }); } };
globalThis.fetch = function (url, o) {
  if (url.indexOf('/meldung') >= 0) { var g = JSON.parse(o.body); (g.art === 'messung' ? p.messungen : p.meldungen).push(g.text); }
  if (url.indexOf('/signatur') < 0) return Promise.resolve({ ok: true, json: function () { return Promise.resolve({ aktiv: true }); } });
  var hand = /[?&]hand=([^&]*)/.exec(url);
  var a = von + (empf.indexOf('extern') >= 0 ? 'extern' : 'intern') + (hand ? '+' + hand[1] : '');
  p.abrufe.push(a);
  return Promise.resolve({ ok: true, json: function () { return Promise.resolve(fall.antworten[a]); } });
};
(0, eval)(fall.quelltext);
var schritte = fall.schritte.slice();
function weiter() {
  if (!schritte.length) { p.body = body; p.koepfe = koepfe; p.sitzung = sitzung; process.stdout.write(JSON.stringify(p)); process.exit(0); }
  var s = schritte.shift();
  if (s.empf) empf = s.empf;
  if (s.von) von = s.von;
  // Outlook classic räumt den Signaturbereich beim Wechsel des Absenders selbst aus.
  if (s.ausraeumen) { body = body.slice(0, stelle) + '<p class="MsoNormal">&nbsp;</p>'; angefasst = true; }
  if (s.ersetze) { body = body.split(s.ersetze[0]).join(s.ersetze[1]); angefasst = true; }
  if (s.koepfe) Object.assign(koepfe, s.koepfe);
  if (s.sitzung) Object.assign(sitzung, s.sitzung);
  if (s.body) { body = s.body; angefasst = !s.unberuehrt; stelle = body.indexOf('<div id="exo-sig-s"'); if (stelle < 0) stelle = body.indexOf('</p>') + 4; }
  if (s.sitzung_leer) sitzung = {};
  if (!s.ereignis) return weiter();
  h[s.ereignis]({ completed: function () { setTimeout(weiter, 5); } });
}
weiter();
"""
START = {"ereignis": "beimVerfassen"}
NACH_EXTERN = {"empf": "kunde@extern.example", "ereignis": "beiEmpfaengern"}
NACH_INTERN = {"empf": "max@firma-test.example", "ereignis": "beiEmpfaengern"}
ERIKA = "erika@firma-test.example"


@pytest.fixture
def lage(umgebung, rendern, monkeypatch):  # noqa: F811
    """Add-in baut alles, auch intern gilt die volle Signatur; intern nur mit Disclaimer."""
    umgebung.update(TEMPLATE_POLICIES={"sig": "default", "banner": "Ban", "disclaimer": "Dis"},
                    BAUSTEIN_BANNER_ADDIN=True, BAUSTEIN_DISCLAIMER_ADDIN=True, SIGN_INTERNAL_ONLY_MAIL=True,
                    INTERN_BEHAELT="disclaimer")
    umgebung["MAILBOX_CONFIG"][ERIKA]["addin_templates"] = ["Kurz"]
    monkeypatch.setattr(signature_engine, "vorlage_da", lambda n: True)
    monkeypatch.setattr(signature_engine, "list_templates", lambda art="signatur": {
        "signatur": ["default", "Kurz", "Logo"], "banner": ["Ban"], "disclaimer": ["Dis"]}.get(art, []))
    monkeypatch.setattr(intern, "alle_intern", lambda a, absender: bool(a) and all("extern" not in x for x in a))
    return umgebung


def _route(**q):
    req = _Req("Bearer " + _token())
    req.query_params = {"client": "PC", **q}
    return json.loads(asyncio.run(av.verfassen_signatur(req)).body)


def _antworten():
    kurz = sig_thread.vorlage_kennung("Kurz")
    aus = {}
    for name, empf in (("extern", "kunde@extern.example"), ("intern", "max@firma-test.example")):
        aus[name] = _route(empfaenger=empf)
        aus[f"{name}+{kurz}"] = _route(empfaenger=empf, hand=kurz)
    return aus


def _lauf(*schritte, empf="kunde@extern.example", quelltext=None, **fall):
    if not NODE:
        pytest.skip("node fehlt (in der CI vorhanden)")
    konf = json.dumps(av._konfiguration("https://sig.example") | {"zertifikate": ""})
    f = {"body": "<p>Mein Text</p>", "empf": empf, "schritte": schritte, "antworten": _antworten(),
         "quelltext": quelltext or f"var EXO_VERFASSEN = {konf};\n{av.handler_quelltext()}", **fall}
    out = subprocess.run([NODE, "-e", OUTLOOK], input=json.dumps(f), capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr[-1500:]
    return json.loads(out.stdout)


def _vorlagen(html):
    import re
    return re.findall(r"SIG \S+ (\w+)<", html)


@pytest.mark.parametrize("handy", [False, True])
def test_empfaengerwechsel_zieht_banner_und_disclaimer_nach(lage, handy):
    p = _lauf(START, NACH_INTERN, handy=handy)
    assert _vorlagen(p["body"]) == ["default", "Dis"] and len(p["gesetzt"]) == 2
    p = _lauf(START, NACH_INTERN, NACH_EXTERN, handy=handy)
    assert _vorlagen(p["body"]) == ["default", "Ban", "Dis"] and "Mein Text" in p["body"]


def test_kopf_der_zusaetze_wird_mitgefuehrt(lage):
    p = _lauf(START, NACH_INTERN)
    assert p["koepfe"][ZUSATZ] == _antworten()["intern"]["kennzeichen"]
    assert p["koepfe"][ZUSATZ].startswith("disclaimer;")


def test_gleiche_zusaetze_setzen_nicht_neu(lage):
    p = _lauf(START, {"empf": "zweiter@extern.example", "ereignis": "beiEmpfaengern"})
    assert len(p["gesetzt"]) == 1 and p["meldungen"] == []


def test_vorgabe_ohne_zusaetze_des_addins_setzt_nicht_neu(lage):
    lage.update(BAUSTEIN_BANNER_ADDIN=False, BAUSTEIN_DISCLAIMER_ADDIN=False)
    p = _lauf(START, NACH_INTERN)
    assert len(p["gesetzt"]) == 1 and _vorlagen(p["body"]) == ["default"] and p["meldungen"] == []


@pytest.mark.parametrize("ersetze", [
    ["default</p>", "default</p><p>Bin bis Freitag im Urlaub</p>"],      # in den Block geschrieben
    ['<div id="Signature">', '<div id="Signature"><p>Bin bis Freitag im Urlaub</p>'],      # daneben, im Signaturbereich
])
def test_text_im_signaturbereich_wird_nie_ueberschrieben(lage, ersetze):
    p = _lauf(START, {"ersetze": ersetze}, NACH_INTERN)
    assert "Urlaub" in p["body"] and len(p["gesetzt"]) == 1
    assert any("nichts ersetzt" in m for m in p["meldungen"])


def test_geloeschte_signatur_kehrt_beim_empfaengerwechsel_nicht_zurueck(lage):
    p = _lauf(START, {"body": "<p>Mein Text</p>"}, NACH_INTERN)
    assert p["body"] == "<p>Mein Text</p>"


# Andere Signaturvorlage für interne Mails: Auch dann gehört der Entwurf dem, der schreibt.

@pytest.fixture
def interne_vorlage(lage):
    lage["TEMPLATE_POLICIES"] = {"sig": "default", "intern": "Kurz", "banner": "Ban", "disclaimer": "Dis"}
    assert (_antworten()["extern"]["vorlage"], _antworten()["intern"]["vorlage"]) == ("default", "Kurz")
    return lage


ohne_huelle = pytest.mark.parametrize("huelle", [True, False], ids=["Signature", "classic"])
UNGETAUSCHT = "nicht gewechselt"


@ohne_huelle
def test_andere_vorlage_wechselt_solange_der_block_unberuehrt_ist(interne_vorlage, huelle):
    p = _lauf(START, NACH_INTERN, NACH_EXTERN, NACH_INTERN, huelle=huelle)
    assert _vorlagen(p["body"]) == ["Kurz", "Dis"] and "Mein Text" in p["body"]
    assert p["meldungen"] == [] and not any(UNGETAUSCHT in h for h in p["hinweise"])


@ohne_huelle
@pytest.mark.parametrize("nach, vor", [("default</p>", ""), ("Dis</p>", ""), ("", "SIG ")], ids=["mitten", "am Ende", "im Wort"])
def test_andere_vorlage_laesst_getippten_text_stehen(interne_vorlage, huelle, nach, vor):
    ersetze = [nach, nach + "<p>TESTZEILE4</p>"] if nach else [vor, "SIG TESTZEILE4 "]
    p = _lauf(START, {"ersetze": ersetze}, NACH_INTERN, huelle=huelle)
    assert "TESTZEILE4" in p["body"] and len(p["gesetzt"]) == 1
    assert any("nichts ersetzt" in m for m in p["meldungen"])
    assert any(UNGETAUSCHT in h for h in p["hinweise"])


CLASSIC_LEER = (Path(__file__).parent / "daten" / "outlook_classic_entwurf_leer.html").read_text("utf-8")
CLASSIC = {"body": CLASSIC_LEER, "huelle": False, "verzoegert": True}


def test_classic_wechselt_obwohl_die_signatur_noch_nicht_zu_lesen_ist(interne_vorlage):
    """Der unberührte Entwurf kommt ohne die gesetzte Signatur zurück."""
    p = _lauf(START, NACH_INTERN, NACH_EXTERN, NACH_INTERN, **CLASSIC)
    assert _vorlagen(p["body"]) == ["Kurz", "Dis"] and len(p["gesetzt"]) == 4
    assert p["meldungen"] == [] and not any(UNGETAUSCHT in h for h in p["hinweise"])
    assert len(p["messungen"]) == 3
    assert all("Text 0" in m and "nicht gefunden" in m and "Block lesbar nein, gleich ja" in m for m in p["messungen"])


def test_umgeschriebener_block_wechselt_und_schuetzt_eingaben(interne_vorlage):
    """Der Client liefert den Block mit anderem Text zurück, als gesetzt wurde."""
    p = _lauf(START, NACH_INTERN, NACH_EXTERN, NACH_INTERN, huelle=False, umgeschrieben=True)
    assert _vorlagen(p["body"]) == ["Kurz", "Dis"] and p["meldungen"] == []
    p = _lauf(START, {"ersetze": ["default</p>", "default</p><p>TESTZEILE4</p>"]}, NACH_INTERN,
              huelle=False, umgeschrieben=True)
    assert "TESTZEILE4" in p["body"] and len(p["gesetzt"]) == 1


@pytest.mark.parametrize("eingabe", [
    {"ersetze": ["default</p>", "default</p><p>TESTZEILE4</p>"]},             # in die Signatur geschrieben
    {"body": CLASSIC_LEER.replace("&nbsp;", "TESTZEILE4")},                    # Text geschrieben, Signatur gelöscht
], ids=["getippt", "geloescht"])
def test_classic_laesst_eingaben_stehen(interne_vorlage, eingabe):
    p = _lauf(START, eingabe, NACH_INTERN, **CLASSIC)
    assert "TESTZEILE4" in p["body"] and len(p["gesetzt"]) == 1
    assert any("nichts ersetzt" in m and "Block lesbar nein, gleich nein" in m for m in p["meldungen"])
    assert p["messungen"] == [] and all(len(m) < 290 and "TESTZEILE" not in m for m in p["meldungen"])


def test_classic_wechselt_nach_text_ausserhalb_der_signatur(interne_vorlage):
    p = _lauf(START, {"ersetze": ["&nbsp;", "Hallo Kunde"]}, NACH_INTERN, **CLASSIC)
    assert _vorlagen(p["body"]) == ["Kurz", "Dis"] and "Hallo Kunde" in p["body"]


def test_ohne_gemerkten_lesestand_bleibt_der_entwurf(interne_vorlage):
    p = _lauf(START, {"sitzung_leer": True}, NACH_INTERN, **CLASSIC)
    assert len(p["gesetzt"]) == 1 and any("kein Lesestand" in m for m in p["meldungen"])


def test_andere_vorlage_bringt_geloeschte_signatur_nicht_zurueck(interne_vorlage):
    p = _lauf(START, {"body": "<p>Mein Text</p>"}, NACH_INTERN, NACH_EXTERN, NACH_INTERN)
    assert p["body"] == "<p>Mein Text</p>" and len(p["gesetzt"]) == 1


def test_wieder_geoeffneter_entwurf_behaelt_getippten_text(interne_vorlage):
    """sessionData ist nach dem erneuten Öffnen leer, die Köpfe am Entwurf bleiben."""
    getippt = {"ersetze": ["default</p>", "default</p><p>TESTZEILE4</p>"], "sitzung_leer": True}
    p = _lauf(START, getippt, NACH_INTERN)
    assert "TESTZEILE4" in p["body"] and len(p["gesetzt"]) == 1
    p = _lauf(START, {"sitzung_leer": True}, NACH_INTERN)
    assert _vorlagen(p["body"]) == ["Kurz", "Dis"]


def test_ohne_eingesetzte_signatur_kommt_die_interne(interne_vorlage):
    """Beim Öffnen stand nichts zur Wahl: Es gibt nichts zu schützen, die Signatur wird eingesetzt."""
    leer = {k: v | {"html": "", "vorlage": "", "vorlage_kennung": "", "kennzeichen": ""} for k, v in _antworten().items()
            if k == "extern"}
    p = _lauf(START, NACH_INTERN, antworten=_antworten() | leer)
    assert _vorlagen(p["body"]) == ["Kurz", "Dis"]


@pytest.fixture
def handwahl(interne_vorlage):
    """Von Hand gewählt ist „Logo“, die Richtlinie nennt extern „default“ und intern „Kurz“."""
    interne_vorlage["MAILBOX_CONFIG"][ERIKA]["addin_templates"] = ["Kurz", "Logo"]
    return interne_vorlage


def _hand_entwurf(empf, vorlage="Logo", vorlagekopf="default"):
    d = _von_hand(vorlage, empfaenger=empf)
    return d, {"body": f'<p>Mein Text</p><div id="Signature">{d["marked_html"]}</div>',
               "koepfe": {ZUSATZ: d["kennzeichen"], HAND: d["vorlage_kennung"], VORLAGE: sig_thread.vorlage_kennung(vorlagekopf)}}


def _mit_hand():
    k = sig_thread.vorlage_kennung("Logo")
    return _antworten() | {f"{n}+{k}": _route(empfaenger=e, hand=k)
                           for n, e in (("extern", "kunde@extern.example"), ("intern", "max@firma-test.example"))}


def test_handwahl_bleibt_auch_wenn_die_richtlinie_intern_eine_andere_nennt(handwahl):
    d, hand = _hand_entwurf("kunde@extern.example")
    p = _lauf(START, hand, NACH_INTERN, antworten=_mit_hand())
    assert _vorlagen(p["body"]) == ["Logo", "Dis"] and p["koepfe"][HAND] == d["vorlage_kennung"]
    p = _lauf(START, hand, NACH_INTERN, NACH_EXTERN, antworten=_mit_hand())
    assert _vorlagen(p["body"]) == ["Logo", "Ban", "Dis"] and p["koepfe"][HAND] == d["vorlage_kennung"]


def test_handwahl_die_dem_neuen_absender_nicht_zusteht_weicht_der_richtlinie(handwahl):
    _, hand = _hand_entwurf("kunde@extern.example")
    k = sig_thread.vorlage_kennung("Logo")
    p = _lauf(START, hand, NACH_INTERN, antworten=_mit_hand() | {f"intern+{k}": _antworten()["intern"]})
    assert _vorlagen(p["body"]) == ["Kurz", "Dis"] and p["koepfe"][HAND] == "nein"


def test_schlusspruefung_behaelt_die_handwahl_auch_bei_anderer_vorlage(handwahl, monkeypatch):
    d, hand = _hand_entwurf("kunde@extern.example")
    monkeypatch.setitem(globals(), "_antworten", lambda a=_mit_hand(): a)
    p = _senden(handwahl, hand["body"], hand["koepfe"], "max@firma-test.example")
    assert _vorlagen(p["body"]) == ["Logo", "Dis"] and HAND in p["koepfe"]


def test_schlusspruefung_laesst_getippten_text_auch_bei_anderer_vorlage(interne_vorlage):
    alt = _antworten()["extern"]
    k = {ZUSATZ: alt["kennzeichen"], VORLAGE: alt["vorlage_kennung"]}
    body = f'<p>Mein Text</p><div id="Signature">{alt["html"]}</div>'
    assert _vorlagen(_senden(interne_vorlage, body, k, "max@firma-test.example")["body"]) == ["Kurz", "Dis"]
    for entwurf in (body.replace("default</p>", "default</p><p>TESTZEILE4</p>"), "<p>Mein Text</p>"):
        p = _senden(interne_vorlage, entwurf, k, "max@firma-test.example")
        assert p["gesetzt"] == [] and p["body"] == entwurf


def test_nur_zusaetze_vom_addin_werden_auch_herausgenommen(lage):
    lage.update(BAUSTEIN_SIG_ADDIN=False, INTERN_BEHAELT="")
    p = _lauf(START, NACH_INTERN)
    assert _vorlagen(p["body"]) == [] and "Mein Text" in p["body"]


def test_absenderwechsel_auf_postfach_mit_gleicher_vorlage(lage):
    """Die Vorlage heißt gleich, der Inhalt gehört einem anderen Postfach."""
    lage["MAILBOX_CONFIG"]["team@firma-test.example"] = {"sig": True, "template": "default"}
    assert addin_block.stand("a@firma.at", []) != addin_block.stand("b@firma.at", [])
    a, b = _route(empfaenger="k@extern.example"), _route(empfaenger="k@extern.example", von="team@firma-test.example")
    assert a["vorlage"] == b["vorlage"] and a["kennzeichen"] != b["kennzeichen"]


# ── Von Hand gewählte Signatur ───────────────────────────────────────────────

def _von_hand(vorlage="Kurz", **q):
    req = _Req()
    req.query_params = q
    import unittest.mock as um
    with um.patch.object(addin, "_addin_postfach", lambda r, e, u: e):
        return json.loads(asyncio.run(addin.api_addin_signature(req, ERIKA, vorlage, ERIKA)).body)


def test_von_hand_kommen_banner_und_disclaimer_mit(lage):
    d = _von_hand(empfaenger="kunde@extern.example")
    assert _vorlagen(d["marked_html"]) == ["Kurz", "Ban", "Dis"] == _vorlagen(d["preview_html"])
    d = _von_hand(empfaenger="max@firma-test.example")
    assert _vorlagen(d["marked_html"]) == ["Kurz", "Dis"]


def test_von_hand_ohne_zusaetze_des_addins_wie_bisher(lage):
    lage.update(BAUSTEIN_BANNER_ADDIN=False, BAUSTEIN_DISCLAIMER_ADDIN=False)
    d = _von_hand(empfaenger="kunde@extern.example")
    assert d["marked_html"] == addin.markiert(d["preview_html"]) and _vorlagen(d["marked_html"]) == ["Kurz"]


@pytest.mark.parametrize("gateway,erwartet", [(True, ["Kurz"]), (False, ["Kurz", "Ban", "Dis"])])
def test_von_hand_in_antwort_ohne_bekannten_bezug(lage, monkeypatch, gateway, erwartet):
    """Baut das Gateway die Zusätze, entscheidet es beim Versand. Sonst hängt sie niemand mehr an."""
    lage.update(BAUSTEIN_BANNER_GATEWAY=gateway, BAUSTEIN_DISCLAIMER_GATEWAY=gateway)

    async def _nichts(*a, **k):
        return None, "", None
    monkeypatch.setattr(av, "_kette_ermitteln", _nichts)
    assert _vorlagen(_von_hand(empfaenger="kunde@extern.example", art="reply")["marked_html"]) == erwartet


def test_von_hand_gewaehlte_signatur_bleibt_beim_empfaengerwechsel(lage):
    d = _von_hand(empfaenger="kunde@extern.example")
    hand = {"body": f'<p>Mein Text</p><div id="Signature">{d["marked_html"]}</div>',
            "koepfe": {ZUSATZ: d["kennzeichen"], HAND: d["vorlage_kennung"]}}
    p = _lauf(START, hand, NACH_INTERN)
    assert _vorlagen(p["body"]) == ["Kurz", "Dis"]
    assert p["koepfe"][HAND] == d["vorlage_kennung"]


def test_fremde_handwahl_wird_nicht_ausgeliefert(lage):
    assert _route(empfaenger="k@extern.example", hand=sig_thread.vorlage_kennung("Ban"))["vorlage"] == "default"


def test_gateway_verdoppelt_eine_von_hand_eingefuegte_nicht(kampagne):
    html, k = _entwurf(_teil("banner", "StdBan"), _teil("disclaimer", "StdDis"), sig="Kurz")
    _, aus = _versenden(kampagne, html, {**k, HAND: sig_thread.vorlage_kennung("Kurz")})
    assert _namen(aus) == ["Kurz", "StdBan", "StdDis"]


# ── Schlussprüfung beim Senden ───────────────────────────────────────────────

def _senden(lage, body, koepfe, empf, **fall):
    return _lauf({"ereignis": "beimSenden"}, empf=empf, body=body, koepfe=koepfe,
                 quelltext=addin_senden.laufzeit_quelltext("https://sig.example").split("\n;", 1)[1], **fall)


def test_schlusspruefung_classic_kennt_den_lesestand(lage):
    """Unberührter Entwurf: Auch beim Senden fehlt die Signatur im Gelesenen. Der neue Stand wird gemerkt."""
    nach = _lauf(START, empf="max@firma-test.example", **CLASSIC)
    p = _senden(lage, koepfe=nach["koepfe"], empf="kunde@extern.example", sitzung=nach["sitzung"], **CLASSIC)
    assert _vorlagen(p["gesetzt"][0]) == ["default", "Ban", "Dis"]
    assert p["sitzung"]["exoLesestand"] != nach["sitzung"]["exoLesestand"]
    getippt = CLASSIC | {"body": CLASSIC_LEER.replace("&nbsp;", "Hallo")}
    p = _senden(lage, koepfe=dict(nach["koepfe"]), empf="kunde@extern.example", sitzung=nach["sitzung"], **getippt)
    assert p["gesetzt"] == []


def test_schlusspruefung_tauscht_auch_nur_banner_und_disclaimer(lage):
    alt = _antworten()["intern"]
    k = {ZUSATZ: alt["kennzeichen"], VORLAGE: alt["vorlage_kennung"]}
    body = f'<p>Mein Text</p><div id="Signature">{alt["html"]}</div>'
    p = _senden(lage, body, k, "kunde@extern.example")
    assert _vorlagen(p["body"]) == ["default", "Ban", "Dis"]
    assert p["koepfe"][ZUSATZ] == _antworten()["extern"]["kennzeichen"]
    assert _senden(lage, body, k, "max@firma-test.example")["gesetzt"] == []            # Normalfall
    fremd = body.replace("default</p>", "default</p><p>Gruß aus Wien</p>")
    p = _senden(lage, fremd, k, "kunde@extern.example")
    assert p["gesetzt"] == [] and "Wien" in p["body"]


def test_schlusspruefung_behaelt_die_handwahl(lage):
    d = _von_hand(empfaenger="max@firma-test.example")
    k = {ZUSATZ: d["kennzeichen"], VORLAGE: sig_thread.vorlage_kennung("default"), HAND: d["vorlage_kennung"]}
    p = _senden(lage, f'<div id="Signature">{d["marked_html"]}</div>', k, "kunde@extern.example")
    assert _vorlagen(p["body"]) == ["Kurz", "Ban", "Dis"]


# ── Aufgabenbereich: einsetzen ───────────────────────────────────────────────

SEITE = r"""
var fall = JSON.parse(require('fs').readFileSync(0, 'utf8')), p = { kopf: null, abrufe: [] }, empf = fall.empf, body = fall.body;
function el() { return { style: {}, options: [], appendChild: function () {}, value: 'Kurz' }; }
var els = {};
globalThis.document = { getElementById: function (i) { return els[i] || (els[i] = el()); }, createElement: el };
globalThis.window = globalThis; globalThis.location = { origin: 'https://sig.example' };
globalThis.localStorage = { getItem: function () { return 'S'; }, setItem: function () {}, removeItem: function () {} };
globalThis.sigVorschau = function () {}; globalThis.vorlageAnzeige = String;
function ok(v) { return { status: 'ok', value: v }; }
var item = { sessionData: { setAsync: function (k, v, cb) { p.sitzung = v; cb(ok()); } },
  from: { getAsync: function (cb) { cb(ok({ emailAddress: 'erika@firma-test.example' })); } },
  to: { getAsync: function (cb) { cb(ok([{ emailAddress: empf }])); } },
  getComposeTypeAsync: function (cb) { cb(ok({ composeType: 'newMail' })); },
  disableClientSignatureAsync: function (cb) { cb(ok()); },
  internetHeaders: { setAsync: function (o, cb) { p.kopf = o; cb(ok()); } },
  body: { getAsync: function (t, cb) { cb(ok(body)); }, setAsync: function (t, o, cb) { body = t; cb(ok()); },
          setSignatureAsync: function (t, o, cb) { p.gesetzt = t; cb(ok()); } } };
globalThis.Office = { AsyncResultStatus: { Succeeded: 'ok' }, CoercionType: { Html: 'html', Text: 'text' }, HostType: { Outlook: 'O' },
  onReady: function () {}, context: { requirements: { isSetSupported: function () { return fall.bereich; } }, mailbox: { item: item, userProfile: {} } } };
globalThis.fetch = function (url) { p.abrufe.push(url); var a = fall.antworten[url.indexOf('extern') >= 0 ? 'extern' : 'intern'];
  return Promise.resolve({ ok: true, status: 200, json: function () { return Promise.resolve(a); } }); };
(0, eval)(fall.baustein); (0, eval)(fall.seite);
_email = 'erika@firma-test.example';
loadSig();
setTimeout(function () { if (fall.wechsel) empf = fall.wechsel; replaceSig();
  setTimeout(function () { p.body = body; process.stdout.write(JSON.stringify(p)); process.exit(0); }, 60); }, 60);
"""


@pytest.fixture
def aufgabenbereich(lage):
    import re
    from starlette.requests import Request
    if not NODE:
        pytest.skip("node fehlt (in der CI vorhanden)")
    req = Request({"type": "http", "method": "GET", "path": "/addin/compose", "headers": [], "query_string": b""})
    html = asyncio.run(addin.addin_compose(req)).body.decode()
    skript = next(s for s in re.findall(r"<script>(.*?)</script>", html, re.S) if "var NAA =" in s)

    def lauf(**f):
        antworten = {"extern": _von_hand(empfaenger="kunde@extern.example"),
                     "intern": _von_hand(empfaenger="max@firma-test.example")}
        f = {"empf": "kunde@extern.example", "body": "<p>Mein Text</p>", "bereich": True, "seite": skript,
             "baustein": _BAUSTEIN_JS, "antworten": antworten, **f}
        out = subprocess.run([NODE, "-e", SEITE], input=json.dumps(f), capture_output=True, text=True, timeout=30)
        assert out.returncode == 0, out.stderr[-1500:]
        return json.loads(out.stdout), antworten
    return lauf


def test_aufgabenbereich_setzt_block_und_koepfe(aufgabenbereich):
    p, a = aufgabenbereich()
    assert _vorlagen(p["gesetzt"]) == ["Kurz", "Ban", "Dis"] and len(p["abrufe"]) == 1
    assert p["kopf"] == {ZUSATZ: a["extern"]["kennzeichen"], HAND: sig_thread.vorlage_kennung("Kurz")}
    # Der gelesene Text enthält die Signatur nicht (Outlook classic): Der Lesestand ist gemerkt.
    m = json.loads(p["sitzung"])
    assert (m["wert"], m["hand"], m["lesbar"]) == (a["extern"]["kennzeichen"], sig_thread.vorlage_kennung("Kurz"), False)
    assert m["stand"].startswith(f"{len('<p>Mein Text</p>')}-")


def test_aufgabenbereich_holt_nach_empfaengerwechsel_neu(aufgabenbereich):
    p, a = aufgabenbereich(wechsel="max@firma-test.example")
    assert _vorlagen(p["gesetzt"]) == ["Kurz", "Dis"] and p["kopf"][ZUSATZ] == a["intern"]["kennzeichen"]


def test_aufgabenbereich_ohne_signaturbereich_verdoppelt_die_zusaetze_nicht(aufgabenbereich, lage):
    alt = _antworten()["extern"]["html"]
    p, _ = aufgabenbereich(bereich=False, body=f"<p>Mein Text</p>{alt}<p>PS: bis morgen</p>")
    assert _vorlagen(p["body"]) == ["Kurz", "Ban", "Dis"]
    assert "Mein Text" in p["body"] and "PS: bis morgen" in p["body"]




NACH_TEAM = {"von": "team:", "ereignis": "beiAbsender"}


@pytest.fixture
def team(lage):
    """Zweiter Absender mit eigener Signatur: Seine Antworten stehen unter „team:“."""
    a = _antworten()
    logo = _von_hand("Kurz", empfaenger="kunde@extern.example")
    return {**a, "team:extern": a["extern"] | {"html": logo["marked_html"], "vorlage": "Kurz", "kennzeichen": logo["kennzeichen"],
                                               "vorlage_kennung": logo["vorlage_kennung"]}}


@pytest.mark.parametrize("text", ["&nbsp;", "Mein Text"])
def test_absenderwechsel_setzt_die_signatur_des_neuen_absenders(team, text):
    """Outlook classic hat den Signaturbereich schon geleert: Das ist kein Löschen durch den Menschen."""
    fall = CLASSIC | {"body": CLASSIC_LEER.replace("&nbsp;", text), "antworten": team}
    p = _lauf(START, {**NACH_TEAM, "ausraeumen": True}, **fall)
    assert _vorlagen(p["body"]) == ["Kurz", "Ban", "Dis"] and text in p["body"]
    assert p["meldungen"] == [] and "von Outlook entfernt" in p["messungen"][0]


def test_absenderwechsel_laesst_text_in_der_signatur_stehen(team):
    p = _lauf(START, {"ersetze": ["default</p>", "default</p><p>TESTZEILE4</p>"]}, NACH_TEAM, huelle=False, antworten=team)
    assert "TESTZEILE4" in p["body"] and len(p["gesetzt"]) == 1


def test_empfaengerwechsel_bringt_geloeschte_signatur_auch_ohne_rest_nicht_zurueck(interne_vorlage):
    """Dieselbe Lage beim Wechsel des Empfängers: Da räumt Outlook nichts aus, also hat jemand gelöscht."""
    p = _lauf(START, {"ausraeumen": True}, NACH_INTERN, **CLASSIC)
    assert len(p["gesetzt"]) == 1 and any("nichts ersetzt" in m for m in p["meldungen"])


@pytest.mark.parametrize("kopf", [None, "klein", "unsichtbar"])
@pytest.mark.parametrize("gelesen", ["ja", "umgeschrieben", "ohne Signatur"])
def test_handwahl_im_aufgabenbereich_dann_empfaengerwechsel(aufgabenbereich, lage, kopf, gelesen):
    """Von Hand gewählt ist „Kurz“, die Richtlinie nennt immer „default“.

    Der Aufgabenbereich setzt die Signatur, das Ereignis läuft getrennt: Es erfährt die Handwahl aus den Köpfen oder
    aus der Ablage im Entwurf. In Outlook classic kam sie nicht an, und der Banner blieb nach dem Wechsel stehen."""
    if kopf == "unsichtbar" and gelesen == "ohne Signatur":
        gelesen = "umgeschrieben"
    _, a = aufgabenbereich()
    block = a["extern"]["marked_html"]
    steht = f"<p>Mein Text</p>{block}"
    liest = {"ja": steht, "umgeschrieben": steht.replace("SIG ", "SIG [Bild] "), "ohne Signatur": "<p>Mein Text</p>"}[gelesen]
    seite, _ = aufgabenbereich(body=liest)                     # die Seite merkt sich, was sie nach dem Einsetzen liest
    hand = {"body": steht, "koepfe": seite["kopf"], "sitzung": {"exoLesestand": seite["sitzung"]}}
    fall = {"umgeschrieben": gelesen == "umgeschrieben", "verzoegert": gelesen == "ohne Signatur"}
    p = _lauf(START, {**hand, "unberuehrt": True}, NACH_INTERN, huelle=False, kopf=kopf, **fall)
    assert _vorlagen(p["body"]) == ["Kurz", "Dis"], p["meldungen"]
    assert p["meldungen"] == [] and "Mein Text" in p["body"]


def test_getrennte_ablage_je_add_in_nimmt_den_block_der_dasteht(aufgabenbereich, lage):
    """Gehört der Aufgabenbereich zu einem anderen Add-in, sieht das Ereignis nur dessen Köpfe, nicht dessen Ablage."""
    seite, a = aufgabenbereich()
    hand = {"body": f"<p>Mein Text</p>{a['extern']['marked_html']}", "koepfe": seite["kopf"]}
    p = _lauf(START, hand, NACH_INTERN, huelle=False)
    assert _vorlagen(p["body"]) == ["Kurz", "Dis"] and p["meldungen"] == []


def test_handwahl_bleibt_ueber_mehrere_wechsel_gemerkt(aufgabenbereich, lage):
    seite, a = aufgabenbereich()
    hand = {"body": f"<p>Mein Text</p>{a['extern']['marked_html']}", "koepfe": seite["kopf"],
            "sitzung": {"exoLesestand": seite["sitzung"]}}
    p = _lauf(START, hand, NACH_INTERN, NACH_EXTERN, NACH_INTERN, huelle=False, kopf="unsichtbar")
    assert _vorlagen(p["body"]) == ["Kurz", "Dis"] and p["meldungen"] == []


# ── Schutz nach außen und Anzeige ────────────────────────────────────────────

def test_von_hand_gewaehlte_interne_signatur_geht_nicht_nach_aussen(kampagne):
    kampagne["TEMPLATE_POLICIES"] = {**kampagne["TEMPLATE_POLICIES"], "intern": "NurIntern"}
    html, k = _entwurf(_teil("disclaimer", "StdDis"), sig="NurIntern")
    _, aus = _versenden(kampagne, html, {**k, HAND: sig_thread.vorlage_kennung("NurIntern")})
    assert "NurIntern" not in aus and "StdSig" in aus and _namen(aus).count("StdDis") == 1


def test_text_in_der_internen_signatur_geht_beim_ersetzen_nicht_verloren(kampagne):
    """Das Add-in lässt eine bearbeitete interne Signatur stehen. Nach außen ersetzt das Gateway sie, den
    hineingeschriebenen Text behält es — maskiert und genau einmal."""
    kampagne["TEMPLATE_POLICIES"] = {**kampagne["TEMPLATE_POLICIES"], "intern": "NurIntern"}
    html, k = _entwurf(_teil("disclaimer", "StdDis"), sig="NurIntern")
    i = html.index("NurIntern") + len("NurIntern")
    i = html.index(">", i) + 1
    _, aus = _versenden(kampagne, html[:i] + "<p>Bin ab Montag &lt;wieder&gt; da</p>" + html[i:], k)
    assert "NurIntern" not in aus and "StdSig" in aus
    assert aus.count("Bin ab Montag &lt;wieder&gt; da") == 1


def test_ersetzte_signatur_ohne_passende_vorlage_laesst_keinen_rest():
    """Vorlage inzwischen geändert: Alte Zeilen sind kein eigener Text."""
    import mail_processor as mp
    alt = '<div id="exo-sig-s"><p>Erika Muster GmbH</p><p>Telefon 01 234 567</p></div>'
    assert mp._addin_block_entfernen("<p>T</p>" + alt, "<p>Ganz andere Firma AG</p><p>Fax 99 88 77 66</p>") == "<p>T</p>"
    neu = alt.replace("</div>", "<p>PS: Ja</p></div>")
    assert mp._addin_block_entfernen("<p>T</p>" + neu, alt) == "<p>T</p><p>PS: Ja</p>"
    zelle = alt.replace("</p><p>", " | ")                       # Client zieht Zeilen zusammen
    assert mp._addin_block_entfernen("<p>T</p>" + zelle, alt) == "<p>T</p>"


def test_aufgeteilte_mail_zaehlt_als_extern(kampagne):
    """Umschlag nur intern, in An steht ein Externer: Es gilt, was nach außen gilt."""
    import handler
    kampagne.update(REINJECT_MODE="graph", INTERN_BEHAELT="")
    html, k = _entwurf(_teil("banner", "Alt"))
    kopf = "".join(f"{a}: {b}\r\n" for a, b in k.items())
    roh = (f"From: {ABS}\r\nTo: erika@firma.example, {EXTERN}\r\nSubject: Hallo\r\nMessage-ID: <m2@firma.example>\r\n{kopf}"
           f"MIME-Version: 1.0\r\nContent-Type: text/html; charset=utf-8\r\n\r\n<html><body>{html}</body></html>\r\n").encode()
    kampagne["SIGN_INTERNAL_ONLY_MAIL"] = True
    kampagne["_zugestellt"].clear()
    asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), _Umschlag(ABS, ["erika@firma.example"], roh)))
    aus = next(a for a in kampagne["_zugestellt"][-1] if isinstance(a, (bytes, bytearray)))
    teil = next(p for p in email.message_from_bytes(aus).walk() if p.get_content_type() == "text/html")
    assert _namen(teil.get_payload(decode=True).decode()) == ["StdSig", "StdBan", "StdDis"]


def test_auswahl_fuer_interne_mails_im_modus_addin_sichtbar(monkeypatch):
    """Dort gilt sie ohne den Gateway-Schalter, also darf sie nicht hinter ihm verschwinden."""
    from jinja2 import Environment
    quelle = (WURZEL / "app/webui/templates/settings_signature.html").read_text(encoding="utf-8")
    i = quelle.index('<div class="settings-row" id="intern-behaelt-zeile"')
    zeile = quelle[i:quelle.index(">", quelle.index("{% endif %}", i))]
    for modus in (True, False):
        html = Environment().from_string(zeile).render(addin_modus=modus, s={}, bausteine=type("B", (), {"zustand": staticmethod(lambda b: (True, False))}))
        assert (" hidden" not in html) is modus
