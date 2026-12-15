"""Fehlertext aus dem Antwortkörper des Hubs: HTML-Seiten werden auf ihren sichtbaren Text gekürzt."""
import hub_client

SEITE = ("<!DOCTYPE HTML PUBLIC \"-//IETF//DTD HTML 2.0//EN\"> <html><head> <title>403 Forbidden</title> "
         "</head><body> <h1>Forbidden</h1> <p>You don't have permission to access this resource.</p> "
         "<hr><address>Apache/2.4.58 Server at hub.example Port 443</address> </body></html>")


def test_html_wird_zu_lesbarem_text():
    t = hub_client._antwort_text(SEITE)
    assert "You don't have permission to access this resource." in t
    assert "Apache/2.4.58 Server at hub.example Port 443" in t
    assert "<" not in t and "DOCTYPE" not in t


def test_klartext_bleibt_und_wird_begrenzt():
    assert hub_client._antwort_text('{"detail": "x"}') == '{"detail": "x"}'
    lang = hub_client._antwort_text("a" * 5000)
    assert len(lang) <= 605 and lang.endswith("…")


def test_skript_und_stil_fallen_weg():
    t = hub_client._antwort_text("<html><head><style>p{}</style></head><body><script>alert(1)</script>Hallo</body></html>")
    assert t == "Hallo"


def test_alle_fehlerzeilen_nutzen_den_helfer():
    import pathlib
    q = pathlib.Path(hub_client.__file__).read_text(encoding="utf-8")
    assert "r.text[:200]" not in q
