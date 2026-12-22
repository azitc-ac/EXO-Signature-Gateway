"""Blindkopie über Graph: Wer nur im Umschlag steht, bekommt die Mail und bleibt für alle anderen unsichtbar."""
import base64
import email

import pytest

import exo_mailboxes
import graph_client
import graph_reinject
import intern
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

    monkeypatch.setattr(graph_client, "_acquire_token", lambda: "t")
    monkeypatch.setattr(graph_reinject, "_post_with_429_retry", post)
    monkeypatch.setattr(graph_reinject.httpx.Client, "post", lambda self, url, **k: post(self, url, **k))
    monkeypatch.setattr(exo_mailboxes, "known_addresses", lambda: {A, B, GEHEIM})
    monkeypatch.setattr(intern, "ist_intern", lambda a, *r: a.endswith("@firma.example"))
    monkeypatch.setattr(reinject, "_mixed_fork_registry", {})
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


# ── An intern + extern: Exchange teilt die Mail, der erste Teil geht an alle aus dem Kopf ──

def _teile(netz, an, *umschlaege, mid):
    roh = _roh(an=an, mid=mid)
    for u in umschlaege:
        assert reinject._handle_mixed_fork(A, u, roh, True)
    return [f for _u, f in netz]


def test_blindkopie_im_ersten_teil_geht_mit(netz):
    f = _teile(netz, f"{B}, {EXT}", [B, GEHEIM], [EXT], mid="<bk5@firma.example>")
    assert f == [{"To": [B, EXT], "Cc": [], "Bcc": [GEHEIM]}]


def test_blindkopie_im_zweiten_teil_wird_nachgereicht(netz):
    f = _teile(netz, f"{B}, {EXT}", [EXT], [B, GEHEIM], mid="<bk6@firma.example>")
    assert f == [{"To": [B, EXT], "Cc": [], "Bcc": []}, {"To": [], "Cc": [], "Bcc": [GEHEIM]}]


def test_mitglieder_eines_verteilers_bekommen_nichts_doppelt(netz):
    f = _teile(netz, f"alle@firma.example, {EXT}", [EXT], [B, GEHEIM], mid="<bk7@firma.example>")
    assert f == [{"To": ["alle@firma.example", EXT], "Cc": [], "Bcc": []}]


def test_gescheiterte_nachreichung_geht_in_die_warteschlange(netz, monkeypatch):
    roh, fehl = _roh(an=f"{B}, {EXT}", mid="<bk8@firma.example>"), []
    assert reinject._handle_mixed_fork(A, [EXT], roh, True)
    monkeypatch.setattr(graph_reinject, "send_via_graph_mime", lambda *a: False)
    monkeypatch.setattr(reinject, "_fail_delivery", lambda von, an, *r: fehl.append(an))
    assert reinject._handle_mixed_fork(A, [B, GEHEIM], roh, True)
    assert fehl == [[GEHEIM]]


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
