"""Empfänger-Bilanz über die Zweige von `handle_DATA` (bilanz.py).

Für JEDE angenommene Mail (Antwort „250“) gilt: Jeder Empfänger aus RCPT TO hat genau ein Ergebnis —
zugestellt, Portal, abgewiesen, zurückgehalten oder absichtlich verworfen (mit Grund). Kein Empfänger
ohne Ergebnis, keiner doppelt zugestellt. Die Tests treiben den echten Handler mit gemischten
Empfängerlisten; unterhalb von `reinject.send` wird nur der Zustellweg (`_senden`) nachgebildet, damit
die Eintragungen des echten `send()` mitlaufen. Testdaten erfunden.

Zweigtabelle: `ZWEIGE` — jeder Eintrag ein Szenario. Ein neuer Rückgabepunkt in `_handle_DATA`
ohne Eintrag dort fällt dem Strukturtest am Ende auf.
"""
import asyncio
import email
import re
from pathlib import Path

import pytest

import bilanz
import handler
import reinject
import smtp_senden
from test_verschluesselung_nie_klartext import ABS, ENC, _Sitzung, anlage  # noqa: F401  (Fixture)

WURZEL = Path(__file__).resolve().parent.parent
_ECHTES_SEND = reinject.send          # vor jeder Nachbildung gesichert

MIT_A, MIT_B = "mit.a@extern.example", "mit.b@extern.example"
OHNE_A, OHNE_B = "ohne.a@extern.example", "ohne.b@extern.example"
BCC = "geheim@extern.example"
OHNE = {OHNE_A, OHNE_B}


class _Umschlag:
    def __init__(self, rcpts, to, kopf="", betreff="Hallo"):
        self.mail_from = ABS
        self.rcpt_tos = rcpts
        self.content = (f"From: {ABS}\r\nTo: {to}\r\n{kopf}Subject: {betreff}\r\nThread-Topic: {betreff}\r\n"
                        "Message-ID: <b1@firma.example>\r\nMIME-Version: 1.0\r\n"
                        "Content-Type: text/plain; charset=utf-8\r\n\r\nInhalt\r\n").encode()


@pytest.fixture
def bilanz_scharf(anlage, monkeypatch):                                  # noqa: F811
    """Echtes reinject.send, nachgebildet nur der Zustellweg; Bilanz scharf und streng."""
    monkeypatch.setattr(bilanz, "PRUEFUNG", True)
    monkeypatch.setattr(bilanz, "STRENG", True)
    monkeypatch.setattr(reinject, "send", _ECHTES_SEND)
    zustellungen, ergebnisse = [], []
    import held_mails
    import smime_encrypt
    festgehalten = []
    sperren = []
    monkeypatch.setattr(held_mails, "_hold", lambda s, r, c, p=None, reason="", v=False:
                        (festgehalten.append((list(r), reason)), sperren.append(v)) and "id1")
    monkeypatch.setattr(held_mails, "merke_zugestellt", lambda *a, **k: None)
    monkeypatch.setattr(reinject, "_notfall_ausgerufen", lambda: False)
    zustand = {"abgelehnt": {}, "wirft": None}

    def _senden(von, rcpts, inhalt, *a, **k):
        if zustand["wirft"]:
            raise zustand["wirft"]
        smtp = type("S", (), {"sendmail": lambda self, f, r, c: dict(zustand["abgelehnt"])})()
        smtp_senden.senden(smtp, von, rcpts, inhalt, weg="exchange_smtp")
        zustellungen.append((list(rcpts), inhalt))
    monkeypatch.setattr(reinject, "_senden", _senden)

    def encrypt(raw, rcpts):
        fehlend = [r for r in rcpts if r in OHNE]
        return (None, fehlend) if fehlend else (ENC, [])
    monkeypatch.setattr(smime_encrypt, "encrypt", encrypt)

    monkeypatch.setattr(handler, "_send_ndr", lambda s, m=None, override_body=None, abgelehnt=None:
                        anlage["ndr"].append((s, m, override_body, abgelehnt)))

    original = handler.SignatureHandler._bilanz_pruefen

    def pruefen(self, envelope):
        ergebnisse.append(bilanz.ergebnisse())
        return original(self, envelope)
    monkeypatch.setattr(handler.SignatureHandler, "_bilanz_pruefen", pruefen)
    anlage.update(zustellungen=zustellungen, ergebnisse=ergebnisse, festgehalten=festgehalten, sperren=sperren, zustand=zustand)
    return anlage


def _lauf(rcpts, to=None, kopf="", betreff="Hallo"):
    umschlag = _Umschlag(rcpts, to or ", ".join(rcpts), kopf, betreff)
    return asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), umschlag))


def _arten(anlage):
    """{empfänger: [art, …]} der einzigen Mail dieses Laufs."""
    assert len(anlage["ergebnisse"]) == 1, "keine angenommene Mail geprüft"
    return {r: sorted(a for a, _g in v) for r, v in anlage["ergebnisse"][0].items()}


# ── Szenarien ────────────────────────────────────────────────────────────────

def test_normal_signiert_alle_zugestellt(bilanz_scharf):
    assert _lauf([MIT_A, OHNE_A, BCC], f"{MIT_A}, {OHNE_A}").startswith("250")
    assert _arten(bilanz_scharf) == {MIT_A: ["zugestellt"], OHNE_A: ["zugestellt"], BCC: ["zugestellt"]}


def test_enc_gemischt_portal_und_direkt(bilanz_scharf):
    bilanz_scharf["werte"]["SECURE_PORTAL_ENABLED"] = True
    assert _lauf([MIT_A, OHNE_A, BCC], f"{MIT_A}, {OHNE_A}", betreff="Vertrag #enc").startswith("250")
    assert _arten(bilanz_scharf) == {MIT_A: ["zugestellt"], OHNE_A: ["portal"], BCC: ["zugestellt"]}


def test_enc_alle_ohne_portal(bilanz_scharf):
    bilanz_scharf["werte"]["SECURE_PORTAL_ENABLED"] = True
    assert _lauf([OHNE_A, OHNE_B], betreff="Vertrag #enc").startswith("250")
    assert _arten(bilanz_scharf) == {OHNE_A: ["portal"], OHNE_B: ["portal"]}


def test_enc_gemischt_ohne_portal_alle_abgewiesen(bilanz_scharf):
    assert _lauf([MIT_A, OHNE_A], betreff="Vertrag #enc").startswith("250")
    assert _arten(bilanz_scharf) == {MIT_A: ["abgewiesen"], OHNE_A: ["abgewiesen"]}


def test_wartung_alle_zurueckgehalten(bilanz_scharf):
    bilanz_scharf["werte"]["MAINTENANCE_MODE"] = True
    import held_mails
    assert _lauf([MIT_A, OHNE_A]).startswith("250")
    assert _arten(bilanz_scharf) == {MIT_A: ["zurueckgehalten"], OHNE_A: ["zurueckgehalten"]}


def test_teilablehnung_endgueltig(bilanz_scharf):
    bilanz_scharf["zustand"]["abgelehnt"] = {OHNE_A: (550, b"unknown")}
    assert _lauf([MIT_A, OHNE_A]).startswith("250")
    assert _arten(bilanz_scharf) == {MIT_A: ["zugestellt"], OHNE_A: ["abgewiesen"]}
    assert len(bilanz_scharf["ndr"]) == 1 and bilanz_scharf["ndr"][0][3] == {OHNE_A: (550, "unknown")}


def test_teilablehnung_vorlaeufig_nur_dieser_zurueckgehalten(bilanz_scharf):
    bilanz_scharf["zustand"]["abgelehnt"] = {OHNE_A: (450, b"spaeter")}
    assert _lauf([MIT_A, OHNE_A]).startswith("250")
    assert _arten(bilanz_scharf) == {MIT_A: ["zugestellt"], OHNE_A: ["zurueckgehalten"]}


def test_zustellweg_wirft_alle_zurueckgehalten_nichts_doppelt(bilanz_scharf):
    bilanz_scharf["zustand"]["wirft"] = RuntimeError("Verbindung weg")
    assert _lauf([MIT_A, OHNE_A]).startswith("250")
    assert _arten(bilanz_scharf) == {MIT_A: ["zurueckgehalten"], OHNE_A: ["zurueckgehalten"]}
    assert bilanz_scharf["zustellungen"] == []


def test_auto_submitted_wird_unveraendert_durchgereicht(bilanz_scharf):
    assert _lauf([MIT_A, OHNE_A], kopf="Auto-Submitted: auto-generated\r\n").startswith("250")
    assert _arten(bilanz_scharf) == {MIT_A: ["zugestellt"], OHNE_A: ["zugestellt"]}


def test_ausnahme_nach_der_zustellung_stellt_nicht_erneut_zu(bilanz_scharf, monkeypatch):
    """Scheitert etwas NACH `reinject.send` (hier: Vermerk der Kette), darf der Fallback die Mail nicht
    ein zweites Mal — unsigniert — an dieselben Empfänger schicken."""
    import sig_thread
    bilanz_scharf["werte"]["FALLBACK_ON_ERROR"] = True
    monkeypatch.setattr(sig_thread, "merken", lambda s, m: (_ for _ in ()).throw(RuntimeError("Datenbank gesperrt")))
    assert _lauf([MIT_A, OHNE_A]).startswith("250")
    empfaenger = [r for z in bilanz_scharf["zustellungen"] for r in z[0]]
    assert sorted(empfaenger) == sorted([MIT_A, OHNE_A])               # jeder GENAU einmal
    assert _arten(bilanz_scharf) == {MIT_A: ["zugestellt"], OHNE_A: ["zugestellt"]}


def test_ausnahme_vor_der_zustellung_fallback_an_alle(bilanz_scharf, monkeypatch):
    import signature_engine
    bilanz_scharf["werte"]["FALLBACK_ON_ERROR"] = True
    monkeypatch.setattr(signature_engine, "render", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Vorlage kaputt")))
    assert _lauf([MIT_A, OHNE_A]).startswith("250")
    empfaenger = [r for z in bilanz_scharf["zustellungen"] for r in z[0]]
    assert sorted(empfaenger) == sorted([MIT_A, OHNE_A])
    assert _arten(bilanz_scharf) == {MIT_A: ["zugestellt"], OHNE_A: ["zugestellt"]}


# ── Lücke: Laufzeitprüfung hält die Mail zurück ──────────────────────────────

def test_luecke_wird_gemeldet_und_die_mail_zurueckgehalten(bilanz_scharf, monkeypatch):
    """Ein Zweig, der 250 sagt, ohne einen Empfänger zu bedienen: ERROR, Zähler, Audit, Warteschlange."""
    monkeypatch.setattr(bilanz, "STRENG", False)
    import stats
    zaehler = []
    monkeypatch.setattr(stats, "increment", lambda k: zaehler.append(k))
    monkeypatch.setattr(reinject, "send", lambda *a, **k: None)            # stellt nichts zu, trägt nichts ein
    assert _lauf([MIT_A, OHNE_A]).startswith("250")
    assert "bilanz_luecke" in zaehler
    assert bilanz_scharf["festgehalten"] == [([MIT_A, OHNE_A], "bilanz_luecke")]
    assert "bilanz_luecke" in bilanz_scharf["ereignisse"]


def test_nicht_angenommene_mail_wird_nicht_geprueft(bilanz_scharf):
    """554/451: Der Absender hat noch alle Empfänger — keine Bilanz nötig."""
    bilanz.beginnen([MIT_A])
    assert bilanz.offen() == [MIT_A]


# ── Weitere Zweige: absichtliches Verwerfen und stilles Verlieren ────────────

def _signierte_huelle(aussen_markiert=True, innen_markiert=False):
    """multipart/signed (pkcs7) — äußere und/oder innere Hülle mit unserer Kennung."""
    import loop_detector
    innen = b"Content-Type: text/plain\r\n\r\nInhalt\r\n"
    if innen_markiert:
        innen = loop_detector.mark_as_signed_bytes(innen)
    roh = (f"From: {ABS}\r\nTo: {MIT_A}\r\nSubject: Hallo\r\nMessage-ID: <s1@firma.example>\r\n"
           "MIME-Version: 1.0\r\nContent-Type: multipart/signed; protocol=\"application/pkcs7-signature\"; "
           "micalg=sha-256; boundary=\"B\"\r\n\r\n--B\r\n").encode() + innen + (
           b"--B\r\nContent-Type: application/pkcs7-signature; name=smime.p7s\r\n"
           b"Content-Transfer-Encoding: base64\r\n\r\nQUJD\r\n--B--\r\n")
    return loop_detector.mark_as_signed_bytes(roh) if aussen_markiert else roh


def _lauf_roh(rcpts, roh):
    umschlag = _Umschlag(rcpts, ", ".join(rcpts))
    umschlag.content = roh
    return asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), umschlag))


def test_zertifikatsernte_ist_verworfen_mit_grund(bilanz_scharf, monkeypatch):
    import smime_harvest
    bilanz_scharf["werte"]["SMIME_HARVEST_RCPT"] = "ernte@firma.example"
    monkeypatch.setattr(smime_harvest, "extract_and_store", lambda msg, raw=None: "ok")
    assert _lauf(["ernte@firma.example"]).startswith("250")
    assert _arten(bilanz_scharf) == {"ernte@firma.example": ["verworfen"]}


def test_acme_challenge_ist_verworfen_mit_grund(bilanz_scharf, monkeypatch):
    import acme_state

    async def antwort(pending, token):
        return None
    monkeypatch.setattr(acme_state, "get_pending_order_for_challenge", lambda r: {"from_address": "ca@x"})
    monkeypatch.setattr(acme_state, "handle_challenge_email", antwort)
    monkeypatch.setattr(acme_state, "_register_task", lambda r, t: None)
    assert _lauf([MIT_A], betreff="ACME: abc123").startswith("250")
    assert _arten(bilanz_scharf) == {MIT_A: ["verworfen"]}


def test_eigene_signierte_post_ohne_abnehmbare_huelle_wird_zugestellt_nicht_verworfen(bilanz_scharf, monkeypatch):
    """Vorher still verworfen („strip failed, discarding“) — jetzt unverändert zugestellt."""
    import smime_harvest
    monkeypatch.setattr(smime_harvest, "nur_entfernen", lambda msg: None)
    assert _lauf_roh([MIT_A, OHNE_A], _signierte_huelle(aussen_markiert=True)).startswith("250")
    assert _arten(bilanz_scharf) == {MIT_A: ["zugestellt"], OHNE_A: ["zugestellt"]}


def test_schleifenschutz_innere_huelle_haelt_zurueck_statt_zu_verwerfen(bilanz_scharf):
    assert _lauf_roh([MIT_A], _signierte_huelle(aussen_markiert=False, innen_markiert=True)).startswith("250")
    ergebnis = bilanz_scharf["ergebnisse"][0]
    assert [a for a, _g in ergebnis[MIT_A]] == ["zurueckgehalten"]
    assert ergebnis[MIT_A][0][1] == "schleife_vermutet"
    assert bilanz_scharf["zustellungen"] == []            # nichts geht hinaus


def test_tenant_weiterleitung_teilablehnung(bilanz_scharf, monkeypatch):
    """Zweites Gateway lehnt einen Empfänger ab: abgewiesen + Meldung, die übrigen weitergeleitet."""
    import domain_routing
    bilanz_scharf["werte"]["TENANT_ID"] = "aaaaaaaa-1111-2222-3333-444444444444"
    monkeypatch.setattr(domain_routing, "route_fuer_tenant", lambda t: "ziel1")
    monkeypatch.setattr(domain_routing, "ist_schleife", lambda *a: False)
    monkeypatch.setattr(domain_routing, "merke_weiterleitung", lambda *a: None)
    import relay_stats
    monkeypatch.setattr(relay_stats, "merke_routing", lambda *a, **k: None)

    def _weiter(ziel, von, rcpts, inhalt, antwort_s=None):
        smtp = type("S", (), {"sendmail": lambda self, f, r, c: {OHNE_A: (550, b"unbekannt")}})()
        smtp_senden.senden(smtp, von, rcpts, inhalt, weg="exchange_smtp")
    monkeypatch.setattr(reinject, "_relay_to_target", _weiter)
    roh = (f"From: {ABS}\r\nTo: {MIT_A}\r\nSubject: Hallo\r\nMessage-ID: <t1@firma.example>\r\n"
           "X-MS-Exchange-CrossTenant-Id: bbbbbbbb-1111-2222-3333-444444444444\r\n"
           "MIME-Version: 1.0\r\nContent-Type: text/plain\r\n\r\nInhalt\r\n").encode()
    assert _lauf_roh([MIT_A, OHNE_A], roh).startswith("250")
    assert _arten(bilanz_scharf) == {MIT_A: ["zugestellt"], OHNE_A: ["abgewiesen"]}
    assert len(bilanz_scharf["ndr"]) == 1


# ── Struktur: ein neuer „250“-Zweig ohne Ergebnis für die Empfänger ist rot ──

_MELDER = ("_client_wunsch_melden", "_durchreichen_melden")       # Funktionen, die selbst in die Bilanz eintragen
_ERGEBNIS_AUFRUFE = ("reinject.send(", "bilanz.eintragen(", "held_mails.hold(", "reinject.abgelehnte_nach_weiterleitung(",
                     *(f"{m}(" for m in _MELDER))


@pytest.mark.parametrize("name", _MELDER)
def test_melder_tragen_in_die_bilanz_ein(name):
    import inspect
    assert "bilanz.eintragen(recipients, bilanz.ABGEWIESEN" in inspect.getsource(getattr(handler, name))


def test_jeder_250_zweig_traegt_ein_ergebnis_ein_oder_stellt_zu():
    """Jeder `return "2…"` in `_handle_DATA` muss in den Zeilen davor (im selben Zweig) Empfänger bedienen:
    zustellen, zurückhalten oder in der Bilanz verbuchen. Sonst ginge ein neuer Zweig ohne Ergebnis
    durch — still, bis die Laufzeitprüfung ihn als Lücke meldet. Ausnahmen stehen hier, mit Grund."""
    import ast
    quelle = (WURZEL / "app" / "handler.py").read_text(encoding="utf-8")
    zeilen = quelle.splitlines()
    baum = ast.parse(quelle)
    funktion = next(n for n in ast.walk(baum) if isinstance(n, ast.AsyncFunctionDef) and n.name == "_handle_DATA")
    lose = []
    for n in ast.walk(funktion):
        if (isinstance(n, ast.Return) and isinstance(n.value, ast.Constant)
                and str(n.value.value).startswith("2")):
            fenster = "\n".join(zeilen[max(funktion.lineno, n.lineno - 20):n.lineno - 1])
            # Hauptpfad: die Zustellung steht weiter oben, dazwischen nur Vermerke und Aufräumen.
            weit = "\n".join(zeilen[max(funktion.lineno, n.lineno - 90):n.lineno - 1])
            if (not any(a in fenster for a in _ERGEBNIS_AUFRUFE)
                    and "reinject.send(sender, recipients, outbound)" not in weit
                    and n.lineno not in AUSNAHMEN):
                lose.append(n.lineno)
    assert not lose, (f"„250“-Zweig ohne Zustellung/Eintragung in app/handler.py Zeile {lose}: "
                      "bilanz.eintragen(...) setzen oder, wenn der Zweig anderweitig bedient, in AUSNAHMEN begründen")


# Zeilennummern aus handler.py, die ohne Aufruf im Fenster ein Ergebnis haben — mit Grund.
AUSNAHMEN: dict = {}


def test_luecke_bei_verlangter_verschluesselung_sperrt_die_freigabe(bilanz_scharf, monkeypatch):
    """Das zurückgehaltene Original einer #enc-Mail darf nie freigegeben werden (Klartext); ohne #enc
    bleibt die Freigabe offen."""
    monkeypatch.setattr(bilanz, "STRENG", False)
    monkeypatch.setattr(reinject, "send", lambda *a, **k: None)
    assert _lauf([MIT_A], betreff="Vertrag #enc").startswith("250")
    assert bilanz_scharf["sperren"] == [True]
    bilanz_scharf["sperren"].clear()
    assert _lauf([MIT_A]).startswith("250")
    assert bilanz_scharf["sperren"] == [False]


def test_bcc_steht_in_keiner_portalnachricht_und_keiner_benachrichtigung(bilanz_scharf, monkeypatch):
    """Verdeckte Empfänger (nur im Umschlag) tauchen weder im Portalinhalt noch in der Benachrichtigung
    noch in der Meldung an den Absender auf — weder bei gemischten noch bei Portal-Empfängern."""
    import notification
    import portal_store
    bilanz_scharf["werte"]["SECURE_PORTAL_ENABLED"] = True
    angelegt, benachrichtigt = [], []
    monkeypatch.setattr(portal_store, "create_message",
                        lambda *a, **kw: angelegt.append((a, kw)) or ("tok", "key"))
    monkeypatch.setattr(notification, "send_portal_notification",
                        lambda *a, **kw: benachrichtigt.append((a, kw)) or True)
    assert _lauf([MIT_A, OHNE_A, BCC], f"{MIT_A}, {OHNE_A}", betreff="Vertrag #enc").startswith("250")
    assert angelegt and benachrichtigt, "Portalweg nicht durchlaufen — Test ohne Aussage"
    for aufruf in angelegt + benachrichtigt:
        assert BCC not in repr(aufruf), f"verdeckter Empfänger offengelegt: {aufruf!r}"[:200]
    for ndr in bilanz_scharf["ndr"]:
        assert BCC not in repr(ndr)


def test_schleife_vermutet_traegt_das_kennzeichen_bei_verlangter_verschluesselung(bilanz_scharf):
    """Der Schleifenschutz hält das Original zurück; verlangt es Verschlüsselung (#enc), wird die Freigabe
    gesperrt (Kennzeichen), sonst nicht."""
    roh = _signierte_huelle(aussen_markiert=False, innen_markiert=True)
    assert _lauf_roh([MIT_A], roh.replace(b"Subject: Hallo", b"Subject: Vertrag #enc")).startswith("250")
    assert _lauf_roh([MIT_A], roh).startswith("250")
    assert bilanz_scharf["sperren"] == [True, False]


def test_neue_sitzung_zur_neuverarbeitung_wird_vom_handler_angenommen(bilanz_scharf):
    """held_mails.neu_verarbeiten() ruft den Handler ohne Verbindung auf; er darf sie nicht abweisen und
    muss die #enc-Mail verschlüsselt zustellen (kein Klartext)."""
    import held_mails
    umschlag = _Umschlag([MIT_A], MIT_A, "", "Vertrag #enc")
    antwort = asyncio.run(handler.SignatureHandler().handle_DATA(None, held_mails._NeuSitzung(), umschlag))
    assert antwort.startswith("250")
    assert _arten(bilanz_scharf) == {MIT_A: ["zugestellt"]}
    (rcpts, inhalt), = bilanz_scharf["zustellungen"]
    assert b"Geheimer Inhalt" not in inhalt and b"Vertrag #enc" not in inhalt.split(b"\r\n\r\n")[0]


# ── Schleifenschutz: jeder Rückweg in den Exchange-Transport trägt unsere Kennung ───────

def _szenario_normal(a):
    return _lauf([MIT_A])


def _szenario_enc_gemischt(a):
    a["werte"]["SECURE_PORTAL_ENABLED"] = True
    return _lauf([MIT_A, OHNE_A], betreff="Vertrag #enc")


def _szenario_auto_submitted(a):
    return _lauf([MIT_A], kopf="Auto-Submitted: auto-generated\r\n")


def _szenario_nosig_nodigsig(a):
    return _lauf([MIT_A], betreff="Hallo #nosig #nodigsig")


def _szenario_absender_nicht_aktiviert(a):
    a["werte"]["MAILBOX_CONFIG"] = {"andere@firma.example": {"sig": True}}
    return _lauf([MIT_A])


def _szenario_acme_antwort(a):
    return _lauf([MIT_A], betreff="Re: ACME: abc123")


def _szenario_bereits_markiert(a):
    import loop_detector
    umschlag = _Umschlag([MIT_A], MIT_A)
    umschlag.content = loop_detector.mark_as_signed_bytes(umschlag.content)
    return asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), umschlag))


def _szenario_eigene_signierte_post(a):
    import smime_harvest
    a["mp"].setattr(smime_harvest, "nur_entfernen", lambda msg: None)
    return _lauf_roh([MIT_A], _signierte_huelle(aussen_markiert=False))


def _szenario_nur_nodigsig_ohne_smime(a):
    a["werte"]["SMIME_SIGNING_ENABLED"] = False
    return _lauf([MIT_A])


SZENARIEN = [_szenario_normal, _szenario_enc_gemischt, _szenario_auto_submitted, _szenario_nosig_nodigsig,
             _szenario_absender_nicht_aktiviert, _szenario_acme_antwort, _szenario_bereits_markiert,
             _szenario_eigene_signierte_post, _szenario_nur_nodigsig_ohne_smime]


@pytest.mark.parametrize("szenario", SZENARIEN, ids=lambda f: f.__name__)
def test_jede_zustellung_in_den_transport_traegt_unsere_kennung(bilanz_scharf, szenario):
    """Ohne die Kennung routet die Transportregel die Mail erneut zum Gateway (Schleife). Jeder Weg, der
    Post zurück an Exchange gibt, muss sie setzen — gleich, ob signiert, verschlüsselt, durchgereicht oder
    übernommen."""
    import loop_detector
    a = bilanz_scharf
    antwort = szenario(a)
    assert antwort.startswith("250")
    assert a["zustellungen"], "Szenario hat nichts zugestellt — es prüft nichts"
    for rcpts, inhalt in a["zustellungen"]:
        kopf = inhalt.split(b"\r\n\r\n", 1)[0]
        msg = email.message_from_bytes(kopf + b"\r\n\r\n")
        assert loop_detector.is_signed(msg), f"{szenario.__name__}: Zustellung an {rcpts} ohne Kennung"
