"""Blindkopie über Graph: Wer nur im Umschlag steht, bekommt die Mail und bleibt für alle anderen unsichtbar."""
import base64
import email

import pytest

import exo_mailboxes
import graph_client
import graph_reinject
import intern
import markierung_bekannt
import reinject

A, B, GEHEIM, EXT = "a@firma.example", "b@firma.example", "geheim@firma.example", "x@extern.example"


def _roh(an=f"B <{B}>", cc="", mid="<bk1@firma.example>"):
    return (f"From: {A}\r\nTo: {an}\r\n" + (f"Cc: {cc}\r\n" if cc else "") + f"Subject: x\r\nMessage-ID: {mid}\r\n"
            "Content-Type: text/plain\r\n\r\nHallo\r\n").encode()


def _felder(roh):
    msg = email.message_from_bytes(roh)
    return {k: [x for _n, x in email.utils.getaddresses(msg.get_all(k) or [])] for k in ("To", "Cc", "Bcc")}


def test_mime_schreibt_nur_umschlag_empfaenger_ins_bcc():
    erg = graph_reinject._strip_display_names(_roh(cc=EXT), rcpt_tos=[B, EXT, GEHEIM])
    assert _felder(erg) == {"To": [B], "Cc": [EXT], "Bcc": [GEHEIM]}
    assert erg.endswith(b"\r\n\r\nHallo\r\n") and b"\n" not in erg.replace(b"\r\n", b"")


def test_mime_nur_blindkopie_nennt_sie_nicht_im_an():
    assert _felder(graph_reinject._strip_display_names(_roh(), rcpt_tos=[GEHEIM])) == {"To": [], "Cc": [], "Bcc": [GEHEIM]}


@pytest.fixture
def netz(monkeypatch):
    """Fängt jeden POST an Graph ab: [(url, json oder MIME-Felder)]."""
    raus = []

    class Antwort:
        status_code, text = 202, ""

        def json(self):
            return {}

    def post(client, url, json=None, content=None, headers=None):
        raus.append((url, json if json is not None else _felder(base64.b64decode(content))))
        return Antwort()

    import oof_ablage
    monkeypatch.setattr(oof_ablage, "nach_ablage", lambda *a, **k: None)       # Abwesenheitsantwort in eigenem Faden, hier nicht Thema
    monkeypatch.setattr(graph_client, "_acquire_token", lambda: "t")
    monkeypatch.setattr(graph_reinject, "_post_with_429_retry", post)
    monkeypatch.setattr(graph_reinject.httpx.Client, "post", lambda self, url, **k: post(self, url, **k))
    monkeypatch.setattr(exo_mailboxes, "known_addresses", lambda: {A, B, GEHEIM})
    monkeypatch.setattr(intern, "ist_intern", lambda a, *r: a.endswith("@firma.example"))
    monkeypatch.setattr(markierung_bekannt, "sicherstellen", lambda *a, **k: True)   # Postfach ist vorbereitet, kein Entwurf
    return raus


def _adr(liste):
    return [e["emailAddress"]["address"] for e in liste or []]


def test_json_versand_nennt_die_blindkopie_nur_im_bcc(netz):
    assert graph_reinject.send_via_graph(A, [B, GEHEIM], _roh(mid="<bk2@firma.example>"))
    m = netz[0][1]["message"]
    assert (_adr(m["toRecipients"]), _adr(m.get("ccRecipients")), _adr(m["bccRecipients"])) == ([B], [], [GEHEIM])


def test_versand_ueber_empfaengerpostfach_nennt_sie_nur_im_bcc(netz):
    assert graph_reinject._deliver_via_recipient_sendmail(EXT, [B, GEHEIM], _roh(mid="<bk3@firma.example>"), EXT)
    m = netz[0][1]["message"]
    assert (_adr(m["toRecipients"]), _adr(m["bccRecipients"])) == ([B], [GEHEIM])


def test_ablage_nennt_die_blindkopie_nirgends(netz):
    graph_reinject.deliver_to_mailbox(EXT, [B, GEHEIM], _roh(cc=EXT, mid="<bk4@firma.example>"))
    assert len(netz) == 2
    for _url, m in netz:
        assert (_adr(m["toRecipients"]), _adr(m["ccRecipients"])) == ([B], [EXT])
        assert "bccRecipients" not in m


# ── Rückweg als Ganzes ──

@pytest.fixture
def rueckweg(netz, monkeypatch):
    import settings_store
    import smtp_submit
    werte, per587 = {"IDENT_DELIVER_VIA_GRAPH": False, "GRAPH_MIXED_FORK_MODE": "send_to_all"}, []
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: werte["REINJECT_MODE"])
    monkeypatch.setattr(exo_mailboxes, "ist_hybrid", lambda a: False)
    geht = {"587": True}
    monkeypatch.setattr(smtp_submit, "deliver_outbound_as_sender",
                        lambda von, an, roh: per587.append((list(an), _felder(roh))) or geht["587"])
    return werte, per587, geht, netz


def test_graph_plus_schickt_blindkopie_ueber_587_mit_unveraendertem_kopf(rueckweg):
    werte, per587, _geht, netz = rueckweg
    werte["REINJECT_MODE"] = "graph_plus"
    reinject.send(A, [B, GEHEIM], _roh(mid="<bk10@firma.example>"))
    assert per587 == [([B, GEHEIM], {"To": [B], "Cc": [], "Bcc": []})] and netz == []


def test_graph_plus_ohne_587_nimmt_graph_mit_bcc(rueckweg):
    werte, _per587, geht, netz = rueckweg
    werte["REINJECT_MODE"], geht["587"] = "graph_plus", False
    reinject.send(A, [B, GEHEIM], _roh(mid="<bk11@firma.example>"))
    assert [f for _u, f in netz] == [{"To": [B], "Cc": [], "Bcc": [GEHEIM]}]


def test_graph_plus_ohne_blindkopie_bleibt_bei_graph(rueckweg):
    werte, per587, _geht, netz = rueckweg
    werte["REINJECT_MODE"] = "graph_plus"
    reinject.send(A, [B], _roh(mid="<bk12@firma.example>"))
    assert per587 == [] and len(netz) == 1


def test_graph_nutzt_nie_587(rueckweg):
    werte, per587, _geht, netz = rueckweg
    werte["REINJECT_MODE"] = "graph"
    reinject.send(A, [B, GEHEIM], _roh(mid="<bk13@firma.example>"))
    m = netz[0][1]["message"]
    assert per587 == [] and _adr(m["toRecipients"]) == [B] and _adr(m["bccRecipients"]) == [GEHEIM]


# ── Exchange teilt die Mail: jede Blindkopie ist ein eigener Teil, alle mit demselben Kopf ──
# Gemessen: An B, Blindkopie an GEHEIM ergibt zwei Übergaben, {B} und {GEHEIM}, in beiden steht nur B im Kopf.

def _zaehle(netz, per587):
    """Wie oft bekommt wer die Mail?"""
    aus = {}
    for _u, f in netz:
        empf = (f["To"] + f["Cc"] + f["Bcc"]) if "To" in f else [
            a for k in ("toRecipients", "ccRecipients", "bccRecipients") for a in _adr(f["message"].get(k))]
        for a in empf:
            aus[a] = aus.get(a, 0) + 1
    for an, _f in per587:
        for a in an:
            aus[a] = aus.get(a, 0) + 1
    return aus


TEILE = {
    "intern + Blindkopie": (B, [[B], [GEHEIM]]),
    "intern, extern + Blindkopie": (f"{B}, {EXT}", [[B], [EXT], [GEHEIM]]),
    "Blindkopie beim internen Teil": (f"{B}, {EXT}", [[B, GEHEIM], [EXT]]),
    "zwei Blindkopien": (f"{B}, {EXT}", [["g1@firma.example"], [B], ["g2@extern.example"], [EXT]]),
}


@pytest.mark.parametrize("gleichzeitig", [False, True], ids=["nacheinander", "gleichzeitig"])
@pytest.mark.parametrize("modus, port587", [("graph", False), ("graph_plus", True), ("graph_plus", False), ("graph_plus", "wackelt")])
@pytest.mark.parametrize("fall", TEILE)
def test_jeder_bekommt_die_mail_genau_einmal(rueckweg, monkeypatch, fall, modus, port587, gleichzeitig):
    import itertools
    import threading
    import time
    import uuid

    import smtp_submit
    werte, per587, _geht, netz = rueckweg
    werte["REINJECT_MODE"] = modus
    zaehler = itertools.count()

    def ueber_587(von, an, roh):
        time.sleep(0.002)
        ok = port587 is True or (port587 == "wackelt" and next(zaehler) % 2 == 0)
        if ok:
            per587.append((list(an), _felder(roh)))
        return ok
    monkeypatch.setattr(smtp_submit, "deliver_outbound_as_sender", ueber_587)
    kopf, teile = TEILE[fall]
    soll = {a: 1 for t in teile for a in t}
    for folge in itertools.permutations(teile):
        netz.clear()
        per587.clear()
        roh = _roh(an=kopf, mid=f"<{uuid.uuid4().hex}@firma.example>")
        if gleichzeitig:
            faeden = [threading.Thread(target=reinject.send, args=(A, list(t), roh)) for t in folge]
            [f.start() for f in faeden]
            [f.join(20) for f in faeden]
        else:
            for t in folge:
                reinject.send(A, list(t), roh)
        assert _zaehle(netz, per587) == soll, folge
        for _u, f in netz:                                     # niemand außer dem Absender sieht eine Blindkopie
            sichtbar = f["To"] + f["Cc"] if "To" in f else _adr(f["message"]["toRecipients"]) + _adr(f["message"].get("ccRecipients"))
            assert not [a for a in sichtbar if a not in kopf], f


def test_gescheiterter_teil_wartet_und_der_andere_verwirft_ihn_nicht(rueckweg, monkeypatch):
    werte, _per587, _geht, _netz = rueckweg
    werte["REINJECT_MODE"] = "graph"
    versuche, wartet = [], []
    monkeypatch.setattr(graph_reinject, "send_via_graph", lambda von, an, roh: versuche.append(sorted(an)) or len(versuche) > 2)
    monkeypatch.setattr(reinject, "_fail_delivery", lambda von, an, *a, **k: wartet.append(an))
    roh = _roh(an=B, mid="<f1@firma.example>")
    reinject.send(A, [GEHEIM], roh)                            # an alle scheitert, einzeln scheitert
    assert wartet == [[GEHEIM]]
    reinject.send(A, [B], roh)
    assert versuche[2] == [B], "nichts ist bestätigt, also entfällt nichts"


def test_erneute_einlieferung_gilt_nicht_als_belegt(rueckweg):
    """Kommt der eigene Versand zurück (andere Network-Message-Id), darf ihn das Verzeichnis nicht still verwerfen."""
    werte, _per587, _geht, _netz = rueckweg
    werte["REINJECT_MODE"] = "graph"
    kopf = b"X-MS-Exchange-CrossTenant-Network-Message-Id: %s\r\n"
    roh = _roh(an=f"{B}, {EXT}", mid="<e1@firma.example>")
    reinject.send(A, [B], kopf % b"eins" + roh)
    assert reinject._noch_offen([EXT], kopf % b"eins" + roh) == []
    assert reinject._noch_offen([EXT], kopf % b"zwei" + roh) == [EXT]
