"""Interne Signatur und „im Auftrag von“ — am ECHTEN handle_DATA (v1.11.56).

Interne Signatur (Vorlagen-Slot „intern“):
- alle Empfänger intern (Postfach oder eigene Domäne, intern.py) → interne
  Vorlage, wenn das Gateway rein interne Mail signiert (BAUSTEIN_INTERN_GATEWAY oder
  SIGN_INTERNAL_ONLY_MAIL); sonst unverändert durch wie bisher;
- in einer Antwortkette hat die Antwort-Signatur Vorrang (INTERN_VOR_ANTWORT
  kehrt das um);
- eine interne Signatur des Add-ins geht NIE nach außen: Gateway ersetzt sie.

Im Auftrag von: Umschlag = Person, From =
geteiltes Postfach, Sender = Person → Signatur und S/MIME des geteilten
Postfachs, die Person als {{ bearbeiter }}; S/MIME nur mit DESSEN Zertifikat.
"""
import asyncio
import email
import sys
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "app"))

import handler  # noqa: E402

pytestmark = pytest.mark.usefixtures("gateway_signiert")

MAX = "max@firma.example"
TEAM = "team@firma.example"
INTERN = "erika@firma.example"
EXTERN = "kunde@extern.example"


class _Sitzung:
    peer = ("40.92.10.10", 5000)
    ssl = None


class _Umschlag:
    def __init__(self, von, an, content):
        self.mail_from = von
        self.rcpt_tos = an
        self.content = content


def _mail(an, von_kopf=MAX, sender_kopf="", koerper="<p>Hallo</p>", betreff="Test",
          kopf_extra=""):
    kopf = f"From: {von_kopf}\r\n" + (f"Sender: {sender_kopf}\r\n" if sender_kopf else "")
    return (kopf + f"To: {', '.join(an)}\r\nSubject: {betreff}\r\n" + kopf_extra +
            "Message-ID: <x1@firma.example>\r\nMIME-Version: 1.0\r\n"
            "Content-Type: text/html; charset=utf-8\r\n\r\n"
            f"<html><body>{koerper}</body></html>\r\n").encode()


def _sig(name, wer, bearbeiter):
    # Zwei Zeilen: Die Ketten-Erkennung verlangt mindestens zwei Zeilen der
    # Signatur im Zitat (mail_processor.signatur_zu_lesen).
    return f"<p>Signatur {name} fuer {wer} von {bearbeiter}</p><p>Zeile zwei der Vorlage {name}</p>"


@pytest.fixture
def anlage(monkeypatch):
    werte = {
        "REINJECT_MODE": "smtp", "SMTP_RELAY_ENABLED": False, "RELAY_TENANT_CHECK": False,
        "MAILBOX_CONFIG": {
            MAX: {"sig": True, "smime": False, "template": "Sig", "min_template": "Min",
                  "intern_template": "Intern", "use_policy": False},
            TEAM: {"sig": True, "smime": True, "template": "Team", "use_policy": False},
        },
        "SMIME_SIGNING_ENABLED": True, "SKIP_SIG_IN_THREAD": True,
        "NOSIG_TRIGGER": "#nosig", "NODIGSIG_TRIGGER": "#nodigsig", "ENC_TRIGGER": "#enc",
        "SIGN_INTERNAL_ONLY_MAIL": False, "BAUSTEIN_INTERN_GATEWAY": False, "INTERN_VOR_ANTWORT": False,
        "SECURE_PORTAL_ENABLED": False, "TENANT_ID": "aaaaaaaa-1111-2222-3333-444444444444",
    }
    import settings_store
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    import smtp_acl
    monkeypatch.setattr(smtp_acl, "is_allowed", lambda ip: True)
    monkeypatch.setattr(smtp_acl, "record_reject", lambda ip: None)
    import intern
    monkeypatch.setattr(intern, "_postfaecher", lambda: {MAX, TEAM, INTERN})
    monkeypatch.setattr(intern, "_domaenen", lambda: {"firma.example"})
    zugestellt, ereignisse, signiert = [], [], []
    import reinject
    monkeypatch.setattr(reinject, "send", lambda *a, **kw: zugestellt.append(a) or True)
    import mail_audit
    monkeypatch.setattr(mail_audit, "log_event", lambda **kw: ereignisse.append(kw["action"]))
    import graph_client

    async def _user(e):
        return graph_client.UserData(mail=e)
    monkeypatch.setattr(graph_client, "get_user", _user)
    import signature_engine

    def _render(u, template_name=None, extra=None, **kw):
        b = (extra or {}).get("bearbeiter", u)
        return _sig(template_name, u.mail, b.mail), f"Signatur {template_name}"
    monkeypatch.setattr(signature_engine, "render", _render)
    import sig_thread
    kette = {"an": False}
    monkeypatch.setattr(sig_thread, "kennt", lambda s, b: kette["an"])
    monkeypatch.setattr(sig_thread, "merken", lambda s, m: None)
    import smime_signer

    async def _sign(raw, absender):
        signiert.append(absender)
        return None                     # kein Zertifikat
    monkeypatch.setattr(smime_signer, "sign_async", _sign)
    return {"werte": werte, "zugestellt": zugestellt, "ereignisse": ereignisse,
            "signiert": signiert, "kette": kette}


def _lauf(umschlag_von, an, **mail):
    h = handler.SignatureHandler()
    return asyncio.run(h.handle_DATA(None, _Sitzung(),
                                     _Umschlag(umschlag_von, an, _mail(an, **mail))))


def _text(anlage):
    roh = anlage["zugestellt"][-1][2]
    m = email.message_from_bytes(roh)
    teile = [t.get_payload(decode=True).decode("utf-8", "replace")
             for t in m.walk() if t.get_content_type() == "text/html"]
    return "\n".join(teile)


# ── Interne Signatur ────────────────────────────────────────────────────────────

def test_extern_bekommt_die_standardsignatur(anlage):
    assert _lauf(MAX, [EXTERN]).startswith("250")
    assert _sig("Sig", MAX, MAX) in _text(anlage)


def test_intern_ohne_schalter_wie_bisher_unveraendert(anlage):
    _lauf(MAX, [INTERN])
    assert anlage["ereignisse"] == ["internal_only_skip"]
    assert "Signatur" not in _text(anlage)


def test_intern_ohne_signatur_nennt_den_grund_im_protokoll(anlage, caplog):
    """Das Protokoll nennt auf INFO, warum keine Signatur kam — „re-inject OK“
    allein sagt das nicht."""
    import logging
    with caplog.at_level(logging.INFO, logger="handler"):
        _lauf(MAX, [INTERN])
    zeilen = [r.getMessage() for r in caplog.records if r.levelno >= logging.INFO]
    assert any("Keine Signatur: rein interne Post" in z and "Rein interne Mails auch signieren" in z
               for z in zeilen), zeilen


def test_nicht_aktivierter_absender_nennt_den_grund_im_protokoll(anlage, caplog):
    import logging
    anlage["werte"]["MAILBOX_CONFIG"][MAX]["sig"] = False
    with caplog.at_level(logging.INFO, logger="handler"):
        _lauf(MAX, [EXTERN])
    zeilen = [r.getMessage() for r in caplog.records if r.levelno >= logging.INFO]
    assert any("Keine Signatur: Absender" in z and "nicht aktiviert" in z for z in zeilen), zeilen


def test_intern_mit_schalter_bekommt_die_interne(anlage):
    anlage["werte"]["BAUSTEIN_INTERN_GATEWAY"] = True
    _lauf(MAX, [INTERN])
    assert _sig("Intern", MAX, MAX) in _text(anlage)


@pytest.mark.parametrize("gateway", [True, False])
def test_haken_gateway_gilt_auch_wenn_interne_mails_signiert_werden(anlage, gateway):
    """„Rein interne Mails auch signieren“ sagt, OB das Gateway sie bearbeitet; der Haken, ob es die interne Signatur setzt."""
    anlage["werte"].update(SIGN_INTERNAL_ONLY_MAIL=True, BAUSTEIN_INTERN_GATEWAY=gateway)
    _lauf(MAX, [INTERN])
    assert ("Signatur Intern" in _text(anlage)) is gateway
    assert "Signatur Sig" not in _text(anlage), "nie ersatzweise die Signatur für Externe"
    assert "internal_only_skip" not in anlage["ereignisse"]
    # Ohne zugeordnete interne Signatur gilt die normale, deren Haken bleibt an.
    anlage["werte"]["MAILBOX_CONFIG"][MAX]["intern_template"] = ""
    _lauf(MAX, [INTERN])
    assert _sig("Sig", MAX, MAX) in _text(anlage)


def test_interne_signatur_vom_gateway_auch_wenn_die_normale_nur_vom_addin_kommt(anlage):
    anlage["werte"].update(BAUSTEIN_INTERN_GATEWAY=True, BAUSTEIN_SIG_GATEWAY=False)
    _lauf(MAX, [INTERN])
    assert _sig("Intern", MAX, MAX) in _text(anlage)
    _lauf(MAX, [EXTERN])
    assert "Signatur" not in _text(anlage)


def test_domaene_zaehlt_als_intern(anlage):
    """Verteiler/Kontakt ohne Postfach, aber unter der eigenen Domäne."""
    anlage["werte"]["BAUSTEIN_INTERN_GATEWAY"] = True
    _lauf(MAX, ["alle@firma.example"])
    assert _sig("Intern", MAX, MAX) in _text(anlage)


def test_schalter_ohne_interne_vorlage_wie_bisher(anlage):
    anlage["werte"]["BAUSTEIN_INTERN_GATEWAY"] = True
    anlage["werte"]["MAILBOX_CONFIG"][MAX]["intern_template"] = ""
    _lauf(MAX, [INTERN])
    assert anlage["ereignisse"] == ["internal_only_skip"]


def test_gemischt_bekommt_die_standardsignatur(anlage):
    anlage["werte"]["BAUSTEIN_INTERN_GATEWAY"] = True
    _lauf(MAX, [INTERN, EXTERN])
    t = _text(anlage)
    assert _sig("Sig", MAX, MAX) in t and "Intern" not in t


def test_in_der_kette_hat_die_antwort_vorrang(anlage):
    anlage["werte"]["BAUSTEIN_INTERN_GATEWAY"] = True
    anlage["kette"]["an"] = True
    _lauf(MAX, [INTERN], kopf_extra="In-Reply-To: <alt@firma.example>\r\nReferences: <alt@firma.example>\r\n")
    assert _sig("Min", MAX, MAX) in _text(anlage)


def test_schalter_gibt_intern_vorrang_vor_antwort(anlage):
    anlage["werte"]["BAUSTEIN_INTERN_GATEWAY"] = True
    anlage["werte"]["INTERN_VOR_ANTWORT"] = True
    anlage["kette"]["an"] = True
    _lauf(MAX, [INTERN], kopf_extra="In-Reply-To: <alt@firma.example>\r\nReferences: <alt@firma.example>\r\n")
    assert _sig("Intern", MAX, MAX) in _text(anlage)


def _addin(vorlage):
    import webui.routen.addin as addin
    return "<p>Text</p>" + addin.markiert(_sig(vorlage, MAX, MAX))


def test_interne_signatur_des_addins_geht_nie_nach_aussen(anlage):
    _lauf(MAX, [INTERN, EXTERN], koerper=_addin("Intern"))
    t = _text(anlage)
    assert "Signatur Intern" not in t
    assert _sig("Sig", MAX, MAX) in t


def test_standardsignatur_des_addins_bleibt_bei_externen(anlage):
    _lauf(MAX, [EXTERN], koerper=_addin("Sig"))
    t = _text(anlage)
    assert t.count("Signatur Sig") == 1


def test_interne_signatur_des_addins_bleibt_bei_internen(anlage):
    anlage["werte"]["BAUSTEIN_INTERN_GATEWAY"] = True
    _lauf(MAX, [INTERN], koerper=_addin("Intern"))
    t = _text(anlage)
    assert t.count("Signatur Intern") == 1 and "Signatur Sig" not in t


# ── Im Auftrag von ──────────────────────────────────────────────────────────────

def test_im_auftrag_von_signatur_und_smime_des_geteilten_postfachs(anlage):
    _lauf(MAX, [EXTERN], von_kopf=f"Team <{TEAM}>", sender_kopf=f"Max <{MAX}>")
    assert _sig("Team", TEAM, MAX) in _text(anlage)
    assert anlage["signiert"] == [TEAM]               # nie das Zertifikat der Person
    assert anlage["zugestellt"][-1][0] == MAX          # Umschlag bleibt


def test_im_auftrag_von_nicht_betreutem_postfach_wie_bisher(anlage):
    _lauf(MAX, [EXTERN], von_kopf="Fremd <fremd@firma.example>", sender_kopf=f"Max <{MAX}>")
    assert _sig("Sig", MAX, MAX) in _text(anlage)


def test_ohne_sender_kopf_kein_auftrag(anlage):
    """Ein abweichendes From allein (etwa eine Weiterleitungsregel) reicht nicht."""
    _lauf(MAX, [EXTERN], von_kopf=f"Team <{TEAM}>")
    assert _sig("Sig", MAX, MAX) in _text(anlage)


# ── TNEF (winmail.dat): Prüfungen sehen das entpackte HTML ─────────────────────

def test_tnef_antwort_wird_als_kette_erkannt(anlage, monkeypatch):
    """Antwort per Graph /reply kommt als winmail.dat. Entpackte erst inject(),
    sähe die Kettenprüfung kein HTML → volle Signatur doppelt."""
    import mail_processor
    zitat = ('<div id="divRplyFwdMsg"><b>Von:</b> Erika</div>'
             + _sig("Sig", MAX, MAX) + _sig("Min", MAX, MAX))

    def _entpacken(m):
        if m.get_content_maintype() != "multipart":
            return m
        neu = email.message_from_bytes(_mail([EXTERN], koerper="<p>Danke</p>" + zitat))
        for k in ("To", "Subject", "Message-ID", "In-Reply-To", "References"):
            if m.get(k):
                del neu[k]
                neu[k] = m[k]
        return neu
    monkeypatch.setattr(mail_processor, "_expand_tnef", _entpacken)
    roh = (f"From: {MAX}\r\nTo: {EXTERN}\r\nSubject: AW: Test\r\n"
           "In-Reply-To: <alt@extern.example>\r\nMessage-ID: <x2@firma.example>\r\nMIME-Version: 1.0\r\n"
           'Content-Type: multipart/mixed; boundary="b"\r\n\r\n--b\r\n'
           "Content-Type: text/plain\r\n\r\nDanke\r\n--b\r\n"
           "Content-Type: application/ms-tnef\r\nContent-Transfer-Encoding: base64\r\n\r\n"
           "eJ8+IgAA\r\n--b--\r\n").encode()
    h = handler.SignatureHandler()
    asyncio.run(h.handle_DATA(None, _Sitzung(), _Umschlag(MAX, [EXTERN], roh)))
    t = _text(anlage)
    assert t.count("Signatur Sig") == 1          # nur die zitierte, keine neue volle
    assert t.count("Signatur Min") == 2          # zitierte + neue Antwort-Signatur


# ── Geteiltes Postfach: Signatur der Person im Entwurf (v1.12.1) ───────────────
# Das Add-in setzt beim Öffnen die Signatur der Person; den Wechsel der
# Von-Adresse bekommt es nicht mit (Manifest ohne OnMessageFromChanged). Das
# Gateway erkennt „im Auftrag von“ und darf dann nicht überspringen, nur weil
# schon eine Signatur im Entwurf steht — sonst käme die der Person an.

@pytest.fixture
def zaehler(monkeypatch):
    import stats
    gezaehlt = []
    monkeypatch.setattr(stats, "increment", lambda k, *a, **kw: gezaehlt.append(k))
    return gezaehlt


def _addin_von(vorlage, wer, bearbeiter):
    import webui.routen.addin as addin
    return "<p>Text</p>" + addin.markiert(_sig(vorlage, wer, bearbeiter))


def test_auftrag_signatur_der_person_wird_ersetzt(anlage, zaehler):
    _lauf(MAX, [EXTERN], von_kopf=f"Team <{TEAM}>", sender_kopf=f"Max <{MAX}>",
          koerper=_addin_von("Sig", MAX, MAX))
    t = _text(anlage)
    assert "Signatur Sig" not in t
    assert t.count(_sig("Team", TEAM, MAX)) == 1
    assert zaehler.count("geteilt_entwurf") == 1 and zaehler.count("geteilt_korrigiert") == 1


def test_auftrag_signatur_des_postfachs_bleibt(anlage, zaehler):
    """Mit neuem Manifest setzt das Add-in selbst die richtige — nicht anfassen."""
    _lauf(MAX, [EXTERN], von_kopf=f"Team <{TEAM}>", sender_kopf=f"Max <{MAX}>",
          koerper=_addin_von("Team", TEAM, MAX))
    assert _text(anlage).count("Signatur Team") == 1
    assert zaehler.count("geteilt_entwurf") == 1 and "geteilt_korrigiert" not in zaehler


def test_senden_als_signatur_der_person_wird_ersetzt(anlage, zaehler, monkeypatch):
    """„Senden als“: Umschlag und From sind das geteilte Postfach, kein
    Sender-Kopf — die Person ist dem Gateway unbekannt."""
    import exo_mailboxes
    monkeypatch.setattr(exo_mailboxes, "ist_geteilt", lambda e: e == TEAM)
    _lauf(TEAM, [EXTERN], von_kopf=f"Team <{TEAM}>", koerper=_addin_von("Sig", MAX, MAX))
    t = _text(anlage)
    assert "Signatur Sig" not in t and t.count("Signatur Team") == 1
    assert zaehler.count("geteilt_korrigiert") == 1


def test_eigenes_postfach_bleibt_unberuehrt(anlage, zaehler, monkeypatch):
    """Kein geteiltes Postfach, kein Auftrag: Eine per Knopf gewählte andere
    Vorlage bleibt stehen, und es wird nichts gezählt."""
    import exo_mailboxes
    monkeypatch.setattr(exo_mailboxes, "ist_geteilt", lambda e: False)
    _lauf(MAX, [EXTERN], koerper=_addin_von("Andere", MAX, MAX))
    assert _text(anlage).count("Signatur Andere") == 1
    assert "geteilt_entwurf" not in zaehler


def test_gemeinsame_zeilen_allein_machen_keine_eigene_signatur():
    """Firma und Anschrift stehen in beiden Signaturen — entscheidend sind die
    Zeilen des Postfachs selbst."""
    import mail_processor as mp
    # Eine eigene Zeile, vier gemeinsame: Die Person trägt 80 % der Vorlage —
    # ohne die Trennung in eigene/gemeinsame Zeilen ginge sie durch.
    gemeinsam = "<p>Firma GmbH</p><p>Hauptstr. 1</p><p>12345 Ort</p><p>Tel. 0123 456</p>"
    team = "<p>Team Vertrieb</p>" + gemeinsam
    neutral = "<p></p>" + gemeinsam
    person = "<p>Max Mustermann</p>" + gemeinsam
    assert not mp.traegt_vorlage(person, team, neutral)
    assert mp.traegt_vorlage(team, team, neutral)
    assert mp.traegt_vorlage(team + "<p>Gruß</p>", team, neutral)
    assert not mp.traegt_vorlage("", team, neutral)
