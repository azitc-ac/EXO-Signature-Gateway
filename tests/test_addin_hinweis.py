"""Hochzuladende Add-ins: eine Mail je Schritt, eine Erinnerung nach sieben Tagen, dann ein gelbes Banner. Dazu Logo und Fußzeile."""
import base64
import email
from datetime import timedelta
from email import policy

import pytest

import addin_hinweis as ah
import addin_umstieg as um
import notification
import portal_store
from test_addin_umstieg import A, B, T0, _hochgeladen, _melden, anlage, aufgabenliste  # noqa: F401

PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


@pytest.fixture
def post(anlage, aufgabenliste, monkeypatch):  # noqa: F811
    mails = []
    anlage.update({"NOTIFICATION_RECIPIENTS": ["admin@firma.at"], "PUBLIC_HOSTNAME": "sig.firma.at", "GATEWAY_NAME": "Muster Gateway"})
    monkeypatch.setattr(notification, "_graph_send", lambda to, betreff, html, **k: mails.append((betreff, html)) or True)
    _melden(A, 1), _melden(B, 1)
    return mails


def _gelb(liste):
    return [a["dringend"] for a in liste() if a["kennung"] == "addins-hochladen"]


def test_eine_mail_je_schritt_erinnerung_nach_einer_woche(post, anlage, aufgabenliste):  # noqa: F811
    for h in (0, 1, 24, 24 * 6):
        ah.pruefen(T0 + timedelta(hours=h))
    assert len(post) == 1 and post[0][0] == "Neue Outlook-Add-ins zum Hochladen bereit"
    assert "„Signatur einfügen“ und „S/MIME-Optionen“" in post[0][1] and "https://sig.firma.at/setup#addin-hochladen" in post[0][1]
    assert "Du kommst auch ohne diesen Link hin" in post[0][1]
    assert _gelb(aufgabenliste) == [False]
    for h in (24 * 7, 24 * 8, 24 * 30):
        ah.pruefen(T0 + timedelta(hours=h))
    assert [b for b, _ in post[1:]] == ["Erinnerung: Neue Outlook-Add-ins zum Hochladen bereit"]


def test_banner_wird_nach_sieben_tagen_gelb_und_kommt_nach_dem_ausblenden_wieder(post, aufgabenliste, monkeypatch):  # noqa: F811
    ah.pruefen(T0)
    monkeypatch.setattr(ah, "_jetzt", lambda: T0 + timedelta(days=7) - timedelta(seconds=1))
    (vorher,) = aufgabenliste()
    monkeypatch.setattr(ah, "_jetzt", lambda: T0 + timedelta(days=7))
    (nachher,) = aufgabenliste()
    assert (vorher["dringend"], nachher["dringend"]) == (False, True) and vorher["stempel"] != nachher["stempel"]


def test_zweites_add_in_ist_ein_neuer_schritt_mit_eigener_frist(post, anlage, aufgabenliste, monkeypatch):  # noqa: F811
    ah.pruefen(T0)
    _hochgeladen("verfassen", "senden")
    ah.pruefen(T0 + timedelta(hours=1))
    assert anlage[ah.STAND] == {} and len(post) == 1
    _melden(A, 2, T0 + timedelta(hours=2)), _melden(B, 2, T0 + timedelta(hours=3))
    um.lage(T0 + timedelta(hours=3))
    anlage["_ADDIN_MANIFEST_STAND"] = {"version": "1.19.0"}
    ah.pruefen(T0 + timedelta(hours=4))
    assert post[1][0] == "Neues Outlook-Add-in zum Hochladen bereit"
    assert "„Signatur einfügen“ ist verteilt. Jetzt ist" in post[1][1]
    assert not ah.ueberfaellig(T0 + timedelta(days=7, hours=3)) and ah.ueberfaellig(T0 + timedelta(days=7, hours=4))


def test_nur_eins_von_zweien_hochgeladen_ist_nichts_neues(post, aufgabenliste):  # noqa: F811
    ah.pruefen(T0)
    _hochgeladen("verfassen")
    ah.pruefen(T0 + timedelta(hours=1))
    assert len(post) == 1


def test_gescheiterter_versand_wird_wiederholt_und_haelt_die_frist_nicht_auf(post, anlage, aufgabenliste, monkeypatch):  # noqa: F811
    monkeypatch.setattr(notification, "_graph_send", lambda *a, **k: False)
    ah.pruefen(T0), ah.pruefen(T0 + timedelta(hours=5))
    assert ah.ueberfaellig(T0 + timedelta(days=7)), "das Banner wird auch ohne Mail gelb"
    monkeypatch.setattr(notification, "_graph_send", lambda to, b, h, **k: post.append((b, h)) or True)
    ah.pruefen(T0 + timedelta(hours=6))
    assert len(post) == 1


def test_abgeschaltet_kommt_keine_mail(post, anlage, aufgabenliste):  # noqa: F811
    anlage["NOTIFY_ADDINS"] = False
    ah.pruefen(T0), ah.pruefen(T0 + timedelta(days=8))
    assert post == [] and ah.ueberfaellig(T0 + timedelta(days=8))


# ── Logo und Fußzeile ────────────────────────────────────────────────────────

@pytest.fixture
def logo(monkeypatch, tmp_path):
    werte = {"PORTAL_BRAND_NAME": "Muster & Co", "PUBLIC_HOSTNAME": "sig.firma.at"}
    monkeypatch.setattr(notification.settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    monkeypatch.setattr(portal_store, "_LOGO_PATH", tmp_path / "l.img")
    monkeypatch.setattr(portal_store, "_LOGO_TYPE_PATH", tmp_path / "l.type")
    portal_store.save_logo(PNG, "image/png")
    return werte


def test_logo_steckt_in_der_mail(logo):
    html = notification._html_wrap("Titel", "#000", "<p>Text</p>")
    assert 'src="cid:firmenlogo"' in html and "Muster &amp; Co" in html and "sig.firma.at" in html
    m = email.message_from_bytes(notification._mime_bauen("a@firma.at", "B", html, "", "g@firma.at", notification._logo_anhang(html)), policy=policy.default)
    (bild,) = [t for t in m.walk() if t.get_content_type() == "image/png"]
    assert bild["Content-ID"] == "<firmenlogo>" and bild.get_content_disposition() == "inline" and bild.get_content() == PNG
    assert list(m.iter_attachments()) == [], "das Logo darf nicht als Anlage erscheinen"


def test_graph_bettet_das_logo_ein(logo, monkeypatch):
    gesendet = {}

    class Antwort:
        status_code = 202

    class Client:
        def __init__(self, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def post(self, url, json, headers): gesendet.update(json); return Antwort()
    monkeypatch.setattr(notification.httpx, "Client", Client)
    monkeypatch.setattr(notification.graph_client, "_acquire_token", lambda: "t")
    monkeypatch.setattr(notification.settings_store, "reinject_mode", lambda: "graph")
    monkeypatch.setattr(notification, "_extern_umgeleitet", lambda to: False)
    monkeypatch.setattr(notification, "_absender_hybrid", lambda s: False)
    assert notification._graph_send("a@firma.at", "B", notification._html_wrap("T", "#000", "x"), sender="g@firma.at")
    (a,) = gesendet["message"]["attachments"]
    assert a["isInline"] is True and a["contentId"] == "firmenlogo"


def test_nur_an_die_administration_und_abschaltbar(logo):
    assert "firmenlogo" not in notification._html_wrap("T", "#000", "x", footer="An Mitarbeiter")
    logo["MAIL_LOGO_ADMIN"] = False
    html = notification._html_wrap("T", "#000", "x")
    assert "firmenlogo" not in html and "Muster" not in html and notification._logo_anhang(html) == []
    logo.update(MAIL_LOGO_ADMIN=True, PORTAL_BRAND_NAME="")
    portal_store.delete_logo()
    assert "border-bottom:1px solid #e5e7eb" not in notification._html_wrap("T", "#000", "x")


def _png(b, h):
    return PNG[:16] + b.to_bytes(4, "big") + h.to_bytes(4, "big") + PNG[24:]


def _gif(b, h):
    return b"GIF89a" + b.to_bytes(2, "little") + h.to_bytes(2, "little") + b"\x00" * 8


def _jpeg(b, h):
    app0 = b"\xff\xe0" + (16).to_bytes(2, "big") + b"\x00" * 14
    dht = b"\xff\xc4" + (6).to_bytes(2, "big") + b"\x09" * 4        # C4 liegt im Bereich der Bildrahmen, ist aber keiner
    sof = b"\xff\xc2" + (17).to_bytes(2, "big") + b"\x08" + h.to_bytes(2, "big") + b.to_bytes(2, "big") + b"\x00" * 10
    return b"\xff\xd8" + app0 + dht + b"\xff" + sof


@pytest.mark.parametrize("bild", [_png, _gif, _jpeg])
@pytest.mark.parametrize("masse, soll", [((1000, 1000), (48, 48)), ((3000, 300), (220, 22)), ((40, 20), (40, 20)), ((9000, 2), (220, 1))])
def test_logo_traegt_breite_und_hoehe_als_attribut(logo, bild, masse, soll):
    """Das klassische Outlook kennt max-width und max-height nicht: Ohne Attribute füllt ein großes Logo das ganze Fenster."""
    portal_store.save_logo(bild(*masse), "image/png")
    assert f'width="{soll[0]}" height="{soll[1]}"' in notification._html_wrap("T", "#000", "x")


@pytest.mark.parametrize("daten", [b"kein Bild", b"\xff\xd8\xff", PNG[:20], b"\xff\xd8" + b"\xff" * 50, _png(0, 0)])
def test_unlesbares_logo_bleibt_trotzdem_klein(logo, daten):
    portal_store.save_logo(daten, "image/png")
    assert 'height="48"' in notification._html_wrap("T", "#000", "x")


def test_auch_die_mails_des_portals_begrenzen_das_logo(logo):
    portal_store.save_logo(_png(1000, 1000), "image/png")
    assert 'width="52" height="52"' in notification._portal_brand_header()


def test_kein_logo_in_mails_an_der_gemeinsamen_stelle_vorbei():
    import re
    from pathlib import Path
    quelle = Path(notification.__file__).read_text(encoding="utf-8")
    assert not re.search(r"<img ", quelle), "Bilder in Mails nur über portal_store.logo_img (Attribute für Outlook)"


@pytest.mark.parametrize("zelle, erwartet", [
    ("<td>", '<td style="font-family:Arial,sans-serif">'),
    ('<td style="color:#777">', '<td style="font-family:Arial,sans-serif;color:#777">'),
    ('<th colspan="2" style="padding:0" class="a>b">', '<th colspan="2" class="a>b" style="font-family:Arial,sans-serif;padding:0">'),
    ('<td bgcolor="#0078d4">', '<td bgcolor="#0078d4" style="font-family:Arial,sans-serif">'),
    ('<td style="font-family:Consolas">', '<td style="font-family:Consolas">'), ("<tdx>", "<tdx>"), ("<table>", "<table>")])
def test_jede_zelle_traegt_ihre_schrift(zelle, erwartet):
    """Das klassische Outlook setzt Tabellen sonst in Times New Roman."""
    assert notification._zellen_schrift(f"a{zelle}b") == f"a{erwartet}b"


def test_schrift_in_kopf_und_tabellen_der_mails(logo):
    import re
    html = notification._html_wrap("T", "#000", f"<table>{notification._row('Freier Platz', '3 GB')}</table>{notification._knopf('https://x', 'Ansehen')}")
    zellen = re.findall(r"<t[dh]\b[^>]*>", html)
    assert len(zellen) >= 5 and all("font-family" in z for z in zellen), zellen


def test_mails_meiden_was_outlook_classic_nicht_kann():
    """Das klassische Outlook setzt Mails mit Word. Was dort nicht wirkt, fiele nur im Bild auf. Breite von Bildern: siehe oben."""
    import re
    from pathlib import Path
    quelle = Path(notification.__file__).read_text(encoding="utf-8")
    verboten = r"display: ?(?:inline-)?(?:flex|grid)|position: ?(?:absolute|relative|fixed)|float: ?(?:left|right)|rgba\(|calc\(|var\(--|background-image|<svg|<style"
    assert re.findall(verboten, quelle) == []
    assert quelle.count("<html>") == quelle.count("_zellen_schrift(f") == 1, "jede Mail geht durch _html_wrap"
