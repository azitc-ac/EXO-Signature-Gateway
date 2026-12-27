"""Exchange verwirft beim MIME-Versand X-Köpfe, die das Postfach noch nicht kennt (markierung_bekannt.py).

Der nachgebaute Tenant verhält sich wie gemessen: MIME legt einen Namen nie an, ein Entwurf mit internetMessageHeaders
legt ihn an. Fehlt die Markierung, liefert er die Mail als neue Einlieferung ans Gateway zurück.
"""
import base64
import email
import json

import pytest

import config
import graph_reinject
import held_mails
import intern
import loop_detector
import markierung_bekannt as mb
import settings_store
import stats

VON, AN = "erika@firma.example", ["kunde@extern.example"]


def _mail(nmid="aaaa-1", mid="<m1@firma.example>", von=VON):
    return loop_detector.mark_as_signed_bytes(
        (f"From: Erika <{von}>\r\nTo: {AN[0]}\r\nSubject: Test\r\nMessage-ID: {mid}\r\n"
         f"X-MS-Exchange-CrossTenant-Network-Message-Id: {nmid}\r\nContent-Type: text/plain\r\n\r\nInhalt\r\n").encode())


class _Antwort:
    def __init__(self, status, daten=None):
        self.status_code, self._d, self.text = status, daten or {}, ""

    def json(self):
        return self._d


class Tenant:
    def __init__(self):
        self.kennt, self.zugestellt, self.entwuerfe, self.rufe = set(), [], {}, []
        self.entwurf_status, self.taub = 201, False              # taub: legt an, der Kopf fällt trotzdem weg
        self.loeschen = 204
        self.zurueck = 0

    def post(self, url, json=None, content=None, headers=None, **_):
        self.rufe.append(url)
        adresse = url.split("/users/")[1].split("/")[0].replace("%40", "@")
        if url.endswith("/permanentDelete"):
            if 200 <= self.loeschen < 300:
                self.entwuerfe.pop(url.split("/")[-2], None)
            return _Antwort(self.loeschen)
        if url.endswith("/messages"):
            if self.entwurf_status == 201:
                self.kennt |= {(adresse, h["name"].lower()) for h in json["internetMessageHeaders"]}
                self.entwuerfe["e1"] = json
            return _Antwort(self.entwurf_status, {"id": "e1"})
        roh = base64.b64decode(content)
        name = loop_detector.header_name()
        if (adresse, name.lower()) in self.kennt and not self.taub:
            assert loop_detector.is_signed(email.message_from_bytes(roh))
            self.zugestellt.append(roh)
        else:
            self.zurueck += 1
        return _Antwort(202)

    def delete(self, url, headers=None, **_):
        self.rufe.append("DELETE " + url)
        self.entwuerfe.clear()
        return _Antwort(204)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


@pytest.fixture
def lage(monkeypatch, tmp_path):
    t, geparkt, gezaehlt = Tenant(), [], []
    monkeypatch.setattr(config, "TENANT_ID", "t-1", raising=False)
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: None)
    monkeypatch.setattr(mb, "_DATEI", tmp_path / "markierung_bekannt.json")
    monkeypatch.setattr(mb, "_bekannt", None)
    monkeypatch.setattr(intern, "ist_intern", lambda a, *x: a.endswith("@firma.example"))
    monkeypatch.setattr(graph_reinject.graph_client, "_acquire_token", lambda: "tok")
    monkeypatch.setattr(graph_reinject.httpx, "Client", lambda *a, **kw: t)
    monkeypatch.setattr(held_mails, "hold", lambda von, an, roh, **kw: geparkt.append((von, an, roh, kw["reason"])) or "id")
    monkeypatch.setattr(stats, "increment", lambda k, *a: gezaehlt.append(k))
    monkeypatch.setattr(graph_reinject, "_sendmail_dedup", {})
    monkeypatch.setattr(graph_reinject, "_nachgesendet", {})
    t.geparkt, t.gezaehlt = geparkt, gezaehlt
    return t


def test_erste_mail_eines_postfachs_wird_zugestellt(lage):
    assert graph_reinject.send_via_graph_mime(VON, AN, _mail())
    assert len(lage.zugestellt) == 1 and lage.zurueck == 0 and lage.entwuerfe == {}


def test_angelegt_wird_je_postfach_einmal_auch_nach_neustart(lage, monkeypatch):
    for n in range(3):
        graph_reinject.send_via_graph_mime(VON, AN, _mail(mid=f"<m{n}@x>"))
    monkeypatch.setattr(mb, "_bekannt", None)                                   # Neustart
    graph_reinject.send_via_graph_mime(VON, AN, _mail(mid="<m9@x>"))
    assert sum(u.endswith("/messages") for u in lage.rufe) == 1 and len(lage.zugestellt) == 4
    graph_reinject.send_via_graph_mime("max@firma.example", AN, _mail(mid="<m10@x>", von="max@firma.example"))
    assert sum(u.endswith("/messages") for u in lage.rufe) == 2 and len(lage.zugestellt) == 5


def test_geaenderter_kopfname_wird_neu_angelegt(lage, monkeypatch):
    graph_reinject.send_via_graph_mime(VON, AN, _mail())
    monkeypatch.setattr(loop_detector, "header_name", lambda: "X-Neu")
    graph_reinject.send_via_graph_mime(VON, AN, _mail(mid="<m2@x>"))
    assert len(lage.zugestellt) == 2


def test_fremder_absender_bekommt_keinen_entwurf(lage):
    graph_reinject.send_via_graph_mime("x@extern.example", AN, _mail(von="x@extern.example"))
    assert not any(u.endswith("/messages") for u in lage.rufe)


@pytest.mark.parametrize("status", [403, 500])
def test_scheitert_die_vorbereitung_geht_die_mail_trotzdem_hinaus(lage, status):
    lage.entwurf_status = status
    assert graph_reinject.send_via_graph_mime(VON, AN, _mail()) and lage.zurueck == 1
    assert not mb._DATEI.exists(), "nicht als bekannt merken"


def test_ruecklauf_wird_einmal_geheilt_und_zugestellt(lage):
    """Gemerkt, aber das Postfach kennt den Namen nicht mehr (etwa neu angelegt unter derselben Adresse)."""
    mb._DATEI.write_text(json.dumps({"x-sig-applied": [VON]}))
    erste = _mail()
    assert graph_reinject.send_via_graph_mime(VON, AN, erste) and lage.zurueck == 1
    assert graph_reinject.send_via_graph_mime(VON, AN, _mail(nmid="bbbb-2"))
    assert len(lage.zugestellt) == 1 and lage.geparkt == [] and "graph_ruecklauf_geheilt" in lage.gezaehlt


def test_kommt_sie_wieder_zurueck_wartet_sie_statt_zu_kreisen(lage):
    lage.taub = True
    erste = _mail()
    graph_reinject.send_via_graph_mime(VON, AN, erste)
    graph_reinject.send_via_graph_mime(VON, AN, _mail(nmid="bbbb-2"))
    for n in range(3, 6):
        assert graph_reinject.send_via_graph_mime(VON, AN, _mail(nmid=f"cccc-{n}"))
    assert lage.zurueck == 2, "höchstens einmal erneut gesendet"
    assert lage.geparkt and all(g[2] == erste and g[3] == "ruecklauf" for g in lage.geparkt)


def test_entwurf_bleibt_auch_bei_abgelehntem_endgueltigem_loeschen_nicht_liegen(lage):
    lage.loeschen = 404
    graph_reinject.send_via_graph_mime(VON, AN, _mail())
    assert lage.entwuerfe == {} and any(u.startswith("DELETE ") for u in lage.rufe)


def test_der_entwurf_traegt_nicht_den_echten_wert(lage, monkeypatch):
    gesehen = []
    echt = lage.post
    monkeypatch.setattr(lage, "post", lambda url, **kw: gesehen.append(kw.get("json")) or echt(url, **kw))
    graph_reinject.send_via_graph_mime(VON, AN, _mail())
    assert gesehen[0]["internetMessageHeaders"][0]["value"] != loop_detector.marker_wert()


def test_beschaedigte_merkliste_haelt_nichts_auf(lage):
    mb._DATEI.write_text("{kaputt")
    assert graph_reinject.send_via_graph_mime(VON, AN, _mail()) and len(lage.zugestellt) == 1


def test_zustellen_aus_der_warteschlange_ist_kein_duplikat(lage, monkeypatch):
    """Direkt nach dem Anhalten geklickt: Die Sperre kennt die Message-ID noch. Hielte sie das für ein Duplikat, verschwände
    die Mail als „zugestellt“ aus der Warteschlange."""
    import gesendete_kopie
    import reinject
    lage.taub = True
    graph_reinject.send_via_graph_mime(VON, AN, _mail())
    graph_reinject.send_via_graph_mime(VON, AN, _mail(nmid="bbbb-2"))
    graph_reinject.send_via_graph_mime(VON, AN, _mail(nmid="cccc-3"))
    ((von, an, roh, _grund),) = lage.geparkt
    lage.taub = False
    monkeypatch.setattr(held_mails, "get_raw", lambda i: (von, an, roh))
    monkeypatch.setattr(held_mails, "_eintrag", lambda i: {"reason": "ruecklauf"})
    monkeypatch.setattr(gesendete_kopie, "senden", lambda f: f())
    monkeypatch.setattr(reinject, "send", lambda v, a, r, **kw: graph_reinject.send_via_graph_mime(v, a, r))
    assert held_mails.zustellen("id") and len(lage.zugestellt) == 1
