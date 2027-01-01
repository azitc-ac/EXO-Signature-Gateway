"""Portal am Telefon: große Schrift und Knöpfe, Fotos passen durch die Größengrenze, Hinweise vor dem Fehler."""
import base64
import json
import os

import pytest

from test_ui_browser import browser, seite, server  # noqa: F401

SCHLUESSEL = b"0123456789abcdef0123456789abcdef"


def _blob(inhalt: dict) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    return base64.b64encode(nonce + AESGCM(SCHLUESSEL).encrypt(nonce, json.dumps(inhalt).encode(), None)).decode()


@pytest.fixture
def nachricht(seite):  # noqa: F811
    offen = []

    def oeffnen(breite=393, **inhalt):
        pg = seite("/self/hilfe", breite=breite)
        gesendet = []
        d = {"from": "max@firma.example", "to": "gast@partner.example", "date": "Thu, 24 Dec 2026 10:00:00 +0100", "subject": "Vertrag",
             "text": "Guten Tag", "attachments": [{"name": "Vertrag.pdf", "type": "application/pdf", "data": "YWJj"}], **inhalt}
        meta = {"blob": _blob(d), "sender_email": "max@firma.example", "subject": "Vertrag", "expires_at": "2099-01-24T10:00:00+00:00", "replies": []}
        pg.context.route("**/api/portal/message/**", lambda r: r.fulfill(json=meta))
        pg.context.route("**/api/portal/read/**", lambda r: r.fulfill(json={"ok": True}))
        pg.context.route("**/api/portal/reply/**", lambda r: (gesendet.append(r.request.post_data_json), r.fulfill(json={"ok": True}))[1])
        pg.goto(pg.url.split("/self")[0] + "/portal/abc#" + base64.urlsafe_b64encode(SCHLUESSEL).decode().rstrip("="))
        pg.wait_for_selector("#msg", state="visible")
        offen.append(pg)
        return pg, gesendet
    yield oeffnen
    for pg in offen:
        pg.context.close()


@pytest.mark.parametrize("breite", [320, 393])
def test_schrift_und_knoepfe_sind_am_telefon_gross_genug(nachricht, breite):
    pg, _g = nachricht(breite)
    pg.evaluate("() => showReply()")
    m = pg.evaluate("""() => {
      const da = e => e.getClientRects().length > 0, px = e => parseFloat(getComputedStyle(e).fontSize);
      const text = [...document.querySelectorAll('body *')].filter(e => da(e) && [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()));
      return {klein: text.filter(e => px(e) < 15).map(e => e.className + ' ' + e.textContent.slice(0, 30)),
              felder: [...document.querySelectorAll('input:not([type=file]),textarea')].filter(da).map(px),
              knoepfe: [...document.querySelectorAll('button,.att-item .att-link')].filter(da).map(e => e.getBoundingClientRect().height),
              breite: document.documentElement.scrollWidth}; }""")
    assert m["klein"] == [] and min(m["felder"]) >= 16, "unter 16 px vergrößert das iPhone die Seite beim Antippen"
    assert min(m["knoepfe"]) >= 47.5 and m["breite"] <= breite
    assert "höchstens 3 MB" in pg.inner_text("#reply-box"), "die Grenze steht vor dem Hochladen da"
    assert "24.1.2099" in pg.inner_text("#expiry-bar") and "gelöscht" in pg.inner_text("#expiry-bar")


def _foto(pg, breite, hoehe):
    """Rauschen lässt sich kaum packen: ein großes JPG wie aus der Kamera."""
    b64 = pg.evaluate("""([b, h]) => { const c = document.createElement('canvas'); c.width = b; c.height = h; const k = c.getContext('2d');
      const d = k.createImageData(b, h); for (let i = 0; i < d.data.length; i += 4) { const v = Math.random() * 90;
        d.data[i] = i / d.data.length * 160 + v; d.data[i+1] = 80 + v; d.data[i+2] = 120 + v; d.data[i+3] = 255; }
      k.putImageData(d, 0, 0); return c.toDataURL('image/jpeg', 0.92).split(',')[1]; }""", [breite, hoehe])
    return base64.b64decode(b64)


def test_handyfoto_passt_durch_die_grenze(nachricht):
    pg, gesendet = nachricht()
    pg.evaluate("() => showReply()")
    foto = _foto(pg, 4000, 3000)
    assert len(foto) > 3 * 1024 * 1024
    pg.set_input_files("#reply-files", [{"name": "Unterschrift.jpeg", "mimeType": "image/jpeg", "buffer": foto},
                                        {"name": "Notiz.txt", "mimeType": "text/plain", "buffer": b"x"}])
    pg.wait_for_function("() => document.getElementById('reply-file-list').textContent.includes('Notiz.txt')", timeout=20000)
    assert pg.get_attribute("#reply-file-list", "data-zu-gross") is None
    pg.wait_for_function("() => document.getElementById('reply-foto-hinweis').textContent.includes('verkleinert')")
    hinweis = pg.inner_text("#reply-foto-hinweis")
    assert "Unterschrift.jpeg" in hinweis and "MB auf" in hinweis and not gesendet, "vor dem Senden gesagt"
    pg.fill("#reply-text", "Anbei")
    pg.click("#reply-box .btn-reply")
    pg.wait_for_selector("#reply-fertig", state="visible", timeout=15000)
    a, b = gesendet[0]["attachments"]
    klein = base64.b64decode(a["data"])
    assert a["name"] == "Unterschrift.jpg" and klein[:3] == b"\xff\xd8\xff" and len(klein) < 3 * 1024 * 1024
    assert base64.b64decode(b["data"]) == b"x", "andere Dateien bleiben unverändert"


def test_zu_grosse_dateien_sagen_es_vor_dem_senden(nachricht):
    pg, gesendet = nachricht()
    pg.evaluate("() => showReply()")
    pg.set_input_files("#reply-files", {"name": "Plan.pdf", "mimeType": "application/pdf", "buffer": b"x" * (3 * 1024 * 1024 + 1)})
    pg.wait_for_selector("#reply-file-list[data-zu-gross]")
    text = pg.inner_text("#reply-file-list")
    assert "Plan.pdf“ ist mit" in text and "auf anderem Weg" in text and "mehreren Antworten" not in text, "allein zu groß: aufteilen hilft nicht"
    pg.fill("#reply-text", "Anbei")
    pg.click("#reply-box .btn-reply")
    assert "auf anderem Weg" in pg.inner_text("#reply-status") and not gesendet
    pg.evaluate("() => dateienEntfernen()")
    pg.set_input_files("#reply-files", [{"name": n, "mimeType": "application/pdf", "buffer": b"x" * (2 * 1024 * 1024)} for n in ("a.pdf", "b.pdf")])
    pg.wait_for_function("() => document.getElementById('reply-file-list').textContent.includes('mehreren Antworten')")


def test_foto_unter_der_grenze_bleibt_unveraendert(nachricht):
    pg, gesendet = nachricht()
    pg.evaluate("() => showReply()")
    foto = _foto(pg, 1600, 1200)
    assert 300 * 1024 < len(foto) < 3 * 1024 * 1024
    pg.set_input_files("#reply-files", {"name": "Bild.jpeg", "mimeType": "image/jpeg", "buffer": foto})
    pg.wait_for_function("() => document.getElementById('reply-file-list').textContent.includes('Bild.jpeg')")
    pg.fill("#reply-text", "Anbei")
    pg.click("#reply-box .btn-reply")
    pg.wait_for_selector("#reply-fertig", state="visible", timeout=15000)
    a, = gesendet[0]["attachments"]
    assert a["name"] == "Bild.jpeg" and base64.b64decode(a["data"]) == foto and pg.locator("#reply-foto-hinweis").text_content() == ""


def test_eine_falsche_datei_laesst_sich_einzeln_entfernen(nachricht):
    pg, gesendet = nachricht()
    pg.evaluate("() => showReply()")
    pg.set_input_files("#reply-files", [{"name": n, "mimeType": "text/plain", "buffer": n.encode()} for n in ("a.txt", "b.txt", "c.txt")])
    pg.get_by_role("button", name="b.txt entfernen").click()
    pg.wait_for_function("() => !document.getElementById('reply-file-list').textContent.includes('b.txt')")
    pg.fill("#reply-text", "Anbei")
    pg.click("#reply-box .btn-reply")
    pg.wait_for_selector("#reply-fertig", state="visible")
    assert [a["name"] for a in gesendet[0]["attachments"]] == ["a.txt", "c.txt"]


def test_knopf_in_der_mail_reagiert_auf_der_ganzen_flaeche():
    """Der Innenabstand gehört zum Link, sonst tippt man am Handy auf blauen Rand ohne Wirkung."""
    import re

    import usermail
    html = usermail.rendern("portal_notification", **usermail.VORLAGEN["portal_notification"]["beispiel"])
    html = html if isinstance(html, str) else html[1]
    a = re.search(r'<a href="https://portal\.example\.org/portal/m/beispiel" style="([^"]+)"', html)
    assert a and "inline-block" in a[1] and "padding:14px" in a[1], html[:400]


def _rahmen(pg):
    pg.wait_for_selector("#body-content iframe")
    return pg.evaluate("""() => { const f = document.querySelector('#body-content iframe'), d = f.contentDocument;
      const p = d.querySelector('p');
      return {hoehe: parseFloat(f.style.height), schrift: getComputedStyle(p || d.body).fontFamily}; }""")


LANG = "".join(f"<p>Absatz {i}</p>" for i in range(25))
# Mailformen: (HTML, braucht der Inhalt viel Platz?). Kurze dürfen nicht wachsen, lange müssen ganz hineinpassen.
FORMEN = {
    "koerper_100": ('<html style="height:100%"><body style="height:100%;margin:0"><p>Hallo</p></body></html>', False),
    "koerper_100vh": ('<html><body style="min-height:100vh"><p>Hallo</p></body></html>', False),
    "newsletter_tabelle": ('<!DOCTYPE html><html style="height:100%"><body style="height:100%;margin:0">'
                           '<table style="height:100%;width:100%"><tr><td>Hallo</td></tr></table></body></html>', False),
    "quirks_tabelle": ('<html><body><table height="100%" width="100%"><tr><td>Hallo</td></tr></table></body></html>', False),
    "kind_100vh": ('<!DOCTYPE html><html><body><div style="min-height:100vh">Hallo</div></body></html>', False),
    "floats": ('<!DOCTYPE html><html><body><div>' + "".join(f'<div style="float:left;width:100%;height:36px">{i}</div>'
               for i in range(25)) + '</div></body></html>', True),
    "ueberlauf": ('<!DOCTYPE html><html><body><div style="height:40px"><div style="height:900px">Lang</div></div></body></html>', True),
    "absolut": ('<!DOCTYPE html><html><body><div style="position:absolute;top:0;left:0;height:900px">Lang</div></body></html>', True),
    "absolut_im_relativen": ("<!DOCTYPE html><html><body><div style='position:relative'>"
                             "<div style='position:absolute;top:0;height:900px'>lang</div></div></body></html>", True),
    "lang": ("<!DOCTYPE html><html><body>" + LANG + "</body></html>", True),
    "lang_quirks": ('<html style="height:100%"><body style="height:100%;margin:0">' + LANG + "</body></html>", True),
}

_MESSEN = """() => { const f = document.querySelector('#body-content iframe'), d = f.contentDocument;
  const unten = Math.max(...[...d.querySelectorAll('body *')].map(e => e.getBoundingClientRect().bottom), 0);
  return {hoehe: parseFloat(f.style.height), unten: unten}; }"""


@pytest.mark.parametrize("form", list(FORMEN))
def test_rahmen_passt_und_bleibt_stehen(nachricht, form):
    """Kein Wachsen bei jeder Messung (Inhalt, der den Rahmen füllt) und nichts abgeschnitten (Floats, Überlauf,
    absolut platziert)."""
    html, lang = FORMEN[form]
    pg, _g = nachricht(html=html)
    pg.wait_for_timeout(600)
    erst = pg.evaluate(_MESSEN)
    for _ in range(5):                      # Anlass zum erneuten Messen, wie ein nachgeladenes Bild
        pg.evaluate("() => { const d = document.querySelector('#body-content iframe').contentDocument;"
                    " d.body.style.paddingBottom = d.body.style.paddingBottom ? '' : '0px'; }")
        pg.wait_for_timeout(150)
    dann = pg.evaluate(_MESSEN)
    assert dann["hoehe"] == erst["hoehe"], (form, erst, dann)
    if lang:
        assert dann["unten"] >= 800 and dann["unten"] <= dann["hoehe"] < dann["unten"] + 60, (form, dann)
    else:
        assert dann["hoehe"] < 200, (form, dann)


def test_messen_laesst_die_seite_stehen(nachricht):
    """Der Rahmen geht zum Messen kurz auf 0 px; weiter unten gelesen, darf die Seite dabei nicht springen."""
    pg, _g = nachricht(html=FORMEN["lang"][0])
    pg.wait_for_timeout(600)
    pg.evaluate("() => window.scrollTo(0, document.documentElement.scrollHeight)")
    vorher = pg.evaluate("() => window.scrollY")
    assert vorher > 100
    pg.evaluate("() => { const d = document.querySelector('#body-content iframe').contentDocument; d.body.style.paddingBottom = '1px'; }")
    pg.wait_for_timeout(300)
    assert abs(pg.evaluate("() => window.scrollY") - vorher) <= 2


def test_ersatzschrift_nur_ohne_schriftangabe(nachricht):
    pg, _g = nachricht(html="<html><body><p>Ohne Angabe</p></body></html>")
    assert "Arial" in _rahmen(pg)["schrift"] or "Segoe" in _rahmen(pg)["schrift"]
    pg2, _g = nachricht(html="<html><head><style>body{font-family:Georgia,serif}</style></head><body><p>x</p></body></html>")
    assert _rahmen(pg2)["schrift"].startswith("Georgia")
    pg3, _g = nachricht(html='<html><body><p style="font-family:Courier New">x</p></body></html>')
    assert "Courier New" in _rahmen(pg3)["schrift"]
