"""Post, die das Gateway selbst schreibt, steht mit genau einer Zeile im Mail-Protokoll (Aktion eigene_meldung), auf
jedem Weg und mit dem Endergebnis. Das Schreiben stört den Versand nie, Bilanz und Zählung der bearbeiteten Post
bleiben unberührt, und nach einem Neustart wird nichts als zugestellt_vor_neustart nachgetragen."""
from __future__ import annotations

import json

import pytest

import bilanz
import eigene_post
import eingang_schutz
import graph_client
import mail_audit
import notification
import reinject
import settings_store

ABS, AN = "meldung@firma.example", "it@firma.example"


@pytest.fixture
def audit(monkeypatch, tmp_path):
    monkeypatch.setattr(mail_audit, "DB_PATH", tmp_path / "audit.db")
    monkeypatch.setattr(mail_audit, "_initialised", False)
    mail_audit.init_db()
    return mail_audit


def _zeilen():
    with mail_audit._lock, mail_audit._conn() as c:
        return [dict(r) for r in c.execute("SELECT action, message_id, sender, recipients, subject, error FROM mail_log ORDER BY id")]


@pytest.fixture
def versand(monkeypatch, audit):
    """SMTP-Modus; reinject._senden und Graph sind ersetzt und zählen."""
    z = {"smtp": [], "graph": 0, "smtp_fehler": False, "graph_ok": True}
    werte = {"REINJECT_MODE": "smtp"}
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte[k] if k in werte else echt(k))
    monkeypatch.setattr(notification, "_get_sender", lambda: ABS)
    monkeypatch.setattr(notification, "_extern_umgeleitet", lambda to: False)
    monkeypatch.setattr(notification, "_absender_hybrid", lambda s: False)
    monkeypatch.setattr(reinject, "_notfall_ausgerufen", lambda: False)

    def senden(mail_from, rcpt_tos, content_bytes, force_mime=False, queue_on_failure=True):
        if z["smtp_fehler"]:
            raise RuntimeError("Smarthost nicht erreichbar")
        bilanz.eintragen(rcpt_tos, bilanz.ZUGESTELLT, "test")
        z["smtp"].append(content_bytes)
        return "smtp"
    monkeypatch.setattr(reinject, "_senden", senden)
    monkeypatch.setattr(reinject, "_fail_delivery", lambda *a, **k: None)
    monkeypatch.setattr(graph_client, "_acquire_token", lambda: "t")

    def graph(*a, **k):
        z["graph"] += 1
        return z["graph_ok"]
    monkeypatch.setattr(notification, "_per_graph", graph)
    return z


def test_eine_zeile_mit_der_kennung_aus_der_mail(versand):
    assert notification._graph_send(AN, "Tagesbericht – 2027-01-02", "<p>x</p>")
    (z,) = _zeilen()
    mid = eigene_post.aus_mime(versand["smtp"][0])[1]
    assert (z["action"], z["message_id"], z["sender"], json.loads(z["recipients"])) == ("eigene_meldung", mid, ABS, [AN])
    assert mid and z["subject"] == "Tagesbericht – 2027-01-02" and z["error"] == "gesendet über SMTP"


def test_rueckfall_auf_graph_ist_eine_zeile_mit_dem_endergebnis(versand):
    versand["smtp_fehler"] = True
    assert notification._graph_send(AN, "t", "<p>x</p>")
    (z,) = _zeilen()
    assert versand["graph"] == 1 and z["error"] == "gesendet über Graph" and z["message_id"] == ""


def test_gescheitert_steht_auch_drin(versand):
    versand["smtp_fehler"], versand["graph_ok"] = True, False
    assert not notification._graph_send(AN, "t", "<p>x</p>")
    (z,) = _zeilen()
    assert z["error"].startswith("nicht gesendet")


def test_protokollfehler_stoert_den_versand_nicht(versand, monkeypatch):
    def kaputt(**k):
        raise RuntimeError("database is locked")
    monkeypatch.setattr(mail_audit, "log_event", kaputt)
    assert notification._graph_send(AN, "t", "<p>x</p>") is True
    assert len(versand["smtp"]) == 1 and versand["graph"] == 0, "genau ein Versand, kein zweiter Weg"


def test_bilanz_der_bearbeiteten_mail_bleibt_unberuehrt(versand):
    bilanz.beginnen(["kunde@extern.example"])
    notification._graph_send(AN, "t", "<p>x</p>")
    assert bilanz.ergebnisse() == {} and bilanz.offen() == ["kunde@extern.example"]


def test_kein_nachtrag_nach_dem_neustart(versand):
    notification._graph_send(AN, "t", "<p>x</p>")
    eingang_schutz.neu_starten_fuer_tests()
    assert eingang_schutz.nachtragen() == 0
    assert [z["action"] for z in _zeilen()] == ["eigene_meldung"]


def test_stundenzahl_ohne_eigene_post(audit):
    audit.log_event(sender=ABS, recipients=[AN], subject="t", message_id="<a@x>", action="signed")
    eigene_post.protokollieren(ABS, [AN], "t", "<b@x>", True, weg="SMTP")
    heute = mail_audit.datetime.now(mail_audit.timezone.utc)
    import zoneinfo
    tag = heute.strftime("%Y-%m-%d")
    assert sum(h["count"] for h in mail_audit.get_mail_hourly(tag, zoneinfo.ZoneInfo("UTC"))) == 1
    assert mail_audit.count_events(action="signed") == 1


@pytest.mark.parametrize("roh, sauber", [
    ("Ihr Zugangscode: 482913", "Ihr Zugangscode: …"),
    ("Link https://gw.firma.example/portal/abc?t=1 öffnen", "Link … öffnen"),
    ("Kennwort: Geheim1!", "…"),
    ("Token 0123456789abcdef0123456789abcdef", "Token …"),
    ("Kennung A1b2C3d4E5f6G7h8I9j0K", "Kennung …"),
    ("EXO Gateway Tagesbericht – 2027-01-02", "EXO Gateway Tagesbericht – 2027-01-02"),
    ("Verschlüsselte Nachricht von Max Mustermann: Vertragsentwurf", "Verschlüsselte Nachricht von Max Mustermann: Vertragsentwurf"),
])
def test_betreff_ohne_code_link_kennwort(roh, sauber):
    assert eigene_post.betreff_sauber(roh) == sauber


def test_feste_betreffs_bleiben_unveraendert():
    """Jeder Text, der in einem Betreff der eigenen Post steht, bleibt lesbar (lange deutsche Wörter sind kein Token)."""
    import ast
    import pathlib
    namen, teile = {"subj", "subject", "betreff", "titel", "subject_line"}, []
    for pfad in sorted((pathlib.Path(__file__).parent.parent / "app").rglob("*.py")):
        for k in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
            wert = None
            if isinstance(k, ast.Assign) and {t.id for t in k.targets if isinstance(t, ast.Name)} & namen:
                wert = k.value
            elif isinstance(k, ast.Call) and getattr(k.func, "attr", getattr(k.func, "id", "")) == "_graph_send":
                wert = k.args[1] if len(k.args) > 1 else next((w.value for w in k.keywords if w.arg == "subject"), None)
            teile += [x.value for x in ast.walk(wert) if isinstance(x, ast.Constant) and isinstance(x.value, str)] if wert else []
    assert len(teile) > 50
    veraendert = [t for t in teile if eigene_post.betreff_sauber(t) != t]
    assert not veraendert, veraendert
    for wort in ("Zertifikatsbestellung fehlgeschlagen", "Unzustellbarkeitsmeldung", "Datenschutzerklärungsänderung"):
        assert eigene_post.betreff_sauber(wort) == wort


def test_eingereiht_heisst_nicht_gesendet(versand, monkeypatch):
    """Nimmt die Warteschlange die Mail, kehrt reinject.send normal zurück: Die Zeile sagt, dass sie wartet."""
    versand["smtp_fehler"] = True
    monkeypatch.setattr(graph_client, "_acquire_token", lambda: "")          # kein Rückfall auf Graph
    monkeypatch.setattr(reinject, "_fail_delivery", lambda *a, **k: reinject._eingereiht.get().update([AN]))
    assert notification._graph_send(AN, "t", "<p>x</p>")
    (z,) = _zeilen()
    assert z["error"] == "wartet auf erneute Zustellung" and versand["graph"] == 0


def test_ruecklauf_nur_mit_eigener_kennung(audit):
    eigene_post.protokollieren(ABS, [AN], "t", "<eigen@x>", True)
    audit.log_event(sender=ABS, recipients=[AN], subject="t", message_id="<kunde@x>", action="signed")
    assert eigene_post.ist_ruecklauf("<eigen@x>") and not eigene_post.ist_ruecklauf("<kunde@x>") and not eigene_post.ist_ruecklauf("")


def test_handler_vermerkt_den_ruecklauf_in_jeder_zeile():
    import inspect
    import handler
    quelle = inspect.getsource(handler)
    i = quelle.index("def _audit(action: str")
    assert "eigene_post.ist_ruecklauf(_mid)" in quelle[i:i + 600]


# ── Unzustellbarkeitsmeldung und Abwesenheitsantwort ─────────────────────────

@pytest.fixture
def ndr(monkeypatch, audit):
    import handler
    import exo_mailboxes
    import ndr_bremse
    import graph_reinject
    z = {"graph": [], "smtp": 0, "graph_ok": True}
    monkeypatch.setattr(handler, "_ist_eigener_absender", lambda a: True)
    monkeypatch.setattr(ndr_bremse, "erlaubt", lambda a: True)
    monkeypatch.setattr(reinject, "umgeleitet", lambda: False)
    monkeypatch.setattr(exo_mailboxes, "ist_hybrid", lambda a: False)
    werte = {"REINJECT_MODE": "graph"}
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte[k] if k in werte else echt(k))
    monkeypatch.setattr(graph_reinject, "send_via_graph_mime", lambda s, r, roh: z["graph"].append(roh) or z["graph_ok"])

    class Smtp:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def ehlo(self):
            pass

        def starttls(self, **k):
            pass
    monkeypatch.setattr(handler.smtplib, "SMTP", Smtp)
    import smtp_senden
    monkeypatch.setattr(smtp_senden, "senden", lambda *a, **k: z.__setitem__("smtp", z["smtp"] + 1))
    return handler, z


def test_unzustellbarkeitsmeldung_eine_zeile(ndr):
    handler, z = ndr
    handler._send_ndr(ABS, ["kunde@extern.example"])
    (zeile,) = _zeilen()
    assert zeile["action"] == "eigene_meldung" and zeile["error"] == "gesendet über Graph"
    assert zeile["message_id"] == eigene_post.aus_mime(z["graph"][0])[1]


def test_unzustellbarkeitsmeldung_graph_scheitert_smtp_greift(ndr):
    handler, z = ndr
    z["graph_ok"] = False
    handler._send_ndr(ABS, ["kunde@extern.example"])
    (zeile,) = _zeilen()
    assert z["smtp"] == 1 and zeile["error"] == "gesendet über SMTP"


def test_abwesenheitsantwort_eine_zeile(audit, monkeypatch):
    import graph_reinject
    import oof_ablage
    roh = b"From: a@firma.example\r\nTo: b@extern.example\r\nSubject: Abwesend: Angebot\r\nMessage-ID: <oof@x>\r\n\r\nText\r\n"
    monkeypatch.setattr(graph_reinject, "send_via_graph_mime", lambda *a: False)
    import inspect
    quelle = inspect.getsource(oof_ablage._antworten)
    assert "eigene_post.protokollieren" in quelle and quelle.index("eigene_post.protokollieren") > quelle.index("antwort_bauen(")
    # Der Versandteil allein, wie in _antworten: eine Zeile auch beim Fehlschlag
    ok = False
    try:
        ok = graph_reinject.send_via_graph_mime("a@firma.example", ["b@extern.example"], roh)
    finally:
        eigene_post.protokollieren("a@firma.example", ["b@extern.example"], *eigene_post.aus_mime(roh), ok, weg="Graph",
                                   fehler="sendMail nicht angenommen")
    (zeile,) = _zeilen()
    assert zeile["message_id"] == "<oof@x>" and zeile["error"] == "nicht gesendet: sendMail nicht angenommen"


# ── ACME-Antwort: alle Wege, eine Zeile, Token nicht im Protokoll ────────────

@pytest.fixture
def acme(monkeypatch, audit):
    import acme_antwort
    import acme_state
    import exo_mailboxes
    import graph_reinject
    z = {"methode": "auto", "eingereiht": False, "fehler": False, "graph_ok": True, "direkt_ok": True, "modus": "smtp"}
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: z["methode"] if k == "ACME_REPLY_METHOD" else echt(k))
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: z["modus"])
    monkeypatch.setattr(exo_mailboxes, "ist_hybrid", lambda a: False)
    monkeypatch.setattr(acme_antwort, "eintragen", lambda *a, **k: None)

    def senden(von, an, roh, force_mime=False, queue_on_failure=True):
        if z["fehler"]:
            raise RuntimeError("Smarthost nicht erreichbar")
        reinject._zuletzt.set(z["eingereiht"])
    monkeypatch.setattr(reinject, "send", senden)
    monkeypatch.setattr(graph_reinject, "send_via_graph_mime", lambda *a: z["graph_ok"])
    monkeypatch.setattr(acme_state, "_send_reply_direct_smtp", lambda *a: z["direkt_ok"])

    def lauf():
        import asyncio
        return asyncio.run(acme_state._send_challenge_reply("erika@firma.example", "acme@ca.example",
                                                            "Re: ACME: Ab1Cd2Ef3Gh4Ij5Kl6Mn7Op8Qr9", "digest", ""))
    return z, lauf


@pytest.mark.parametrize("methode, lage, text", [
    ("auto", {}, "gesendet über SMTP"),
    ("auto", {"modus": "graph"}, "gesendet über Graph"),
    ("auto", {"eingereiht": True}, "wartet auf erneute Zustellung"),
    ("auto", {"fehler": True}, "nicht gesendet: kein Zustellweg nahm sie an"),
    ("graph", {}, "gesendet über Graph"),
    ("graph", {"graph_ok": False}, "nicht gesendet: kein Zustellweg nahm sie an"),
    ("direct_smtp", {}, "gesendet über direkt an den Mailserver"),
    ("direct_smtp", {"direkt_ok": False}, "nicht gesendet: kein Zustellweg nahm sie an"),
])
def test_acme_antwort_eine_zeile(acme, methode, lage, text):
    z, lauf = acme
    z.update(methode=methode, **lage)
    lauf()
    (zeile,) = _zeilen()
    assert zeile["action"] == "eigene_meldung" and zeile["error"] == text
    assert zeile["subject"] == "Antwort an die Zertifizierungsstelle (ACME)" and "Ab1Cd2" not in json.dumps(zeile)


def test_acme_antwort_protokollfehler_stoert_nicht(acme, monkeypatch):
    z, lauf = acme
    monkeypatch.setattr(mail_audit, "log_event", lambda **k: (_ for _ in ()).throw(RuntimeError("database is locked")))
    assert lauf() is True
