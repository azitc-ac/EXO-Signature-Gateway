"""Relay-Statistik: Teilvorlage für die Übersicht, Zahlen je Gerät auf der Relay-Seite."""
from pathlib import Path

import pytest

import settings_store
from test_ui_f_fehler import client  # noqa: F401  (Fixture)

VORLAGEN = Path(__file__).resolve().parent.parent / "app/webui/templates"


@pytest.mark.parametrize("an", [True, False])
def test_statistik_nur_mit_relay(client, an):  # noqa: F811
    settings_store.update({"SMTP_RELAY_ENABLED": an})
    html = client.get("/").text
    for teil in ('id="relay-statistik"', "/static/relay_kacheln.js", "relayStatistikLaden"):
        assert (teil in html) is an, teil


def test_relay_seite_ohne_statistik_mit_eigenem_zeitraum():
    text = (VORLAGEN / "relay.html").read_text("utf-8")
    assert "relayKacheln" not in text and "Top-Geräte" not in text and "stats-zeitraum" not in text
    geraete = text[text.index("<!-- ── Geräte"):text.index("<!-- ── Abgewiesen")]
    assert geraete.index('id="geraete-zeitraum"') < geraete.index('id="geraete-scroll"')
    assert 'href="/#relay-statistik"' in geraete and "in der Statistik" not in text and "oben in der" not in text


def test_beide_auswahlen_bieten_dieselben_zeitraeume():
    import re
    je = []
    for datei, kennung in (("relay.html", "geraete-zeitraum"), ("_relay_statistik.html", "stats-zeitraum")):
        t = (VORLAGEN / datei).read_text("utf-8")
        i = t.index(f'id="{kennung}"')
        je.append(re.findall(r'<option value="(\d+)"[^>]*>([^<]+)<', t[i:t.index("</select>", i)]))
    assert je[0] == je[1] and [w for w, _ in je[0]] == ["1", "7", "30", "90", "360"]
