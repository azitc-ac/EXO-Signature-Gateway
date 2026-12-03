"""Reinject-Bytes tragen CRLF, keinen bare LF — sonst leerer Body.

ANLASS (2026-09-24): Im Modus REINJECT_MODE=smtp kam signierte Post mit
**leerem Body** an. Ursache: `handler` serialisierte die reinjizierte MIME mit
`msg.as_bytes()` OHNE `policy=SMTP` → bare LF (\\n). `smtplib.sendmail` reicht
Bytes roh weiter (nur Dot-Stuffing, keine Zeilenenden-Normalisierung), Exchange
zerlegt ein Multipart mit bare-LF-Boundaries nicht → text/plain mit leerem Body
zugestellt. (Im Graph-Modus fiel es nie auf, weil der Graph-Pfad vor dem Base64
auf CRLF normalisiert.)

Fix: alle Reinject-Serialisierungen laufen über `handler._smtp_bytes()`, das
IMMER `policy=SMTP` (CRLF) nutzt. CRLF ist zugleich die S/MIME-Kanonform.

Der Test schlägt fehl, wenn man `_smtp_bytes` auf plain `as_bytes()` zurückbaut:
dann tauchen bare LF auf und die Zählung CRLF==LF bricht.
"""
import email

import pytest

import handler

RAW = (
    b"From: a@x\r\nTo: b@x\r\nSubject: t\r\nMIME-Version: 1.0\r\n"
    b'Content-Type: multipart/alternative; boundary="B"\r\n\r\n'
    b"--B\r\nContent-Type: text/plain; charset=utf-8\r\n\r\nHallo Welt\r\n"
    b"--B\r\nContent-Type: text/html; charset=utf-8\r\n\r\n"
    b"<html><body><p>Hallo BODYMARK</p></body></html>\r\n--B--\r\n"
)


def test_smtp_bytes_nur_crlf_kein_bare_lf():
    msg = email.message_from_bytes(RAW)
    out = handler._smtp_bytes(msg)
    # Kein bare LF: jede \n ist Teil einer \r\n
    assert b"\r\n" in out
    assert out.count(b"\n") == out.count(b"\r\n"), (
        "policy=SMTP muss CRLF erzeugen; bare LF bricht Multipart-Boundaries "
        "in Exchange → leerer Body.")


def test_body_bleibt_erhalten():
    msg = email.message_from_bytes(RAW)
    out = handler._smtp_bytes(msg)
    m2 = email.message_from_bytes(out)
    htmls = [p.get_payload(decode=True) for p in m2.walk()
             if p.get_content_type() == "text/html"]
    assert htmls and b"BODYMARK" in htmls[0]


def test_kontrast_plain_as_bytes_haette_bare_lf():
    """Belegt die Ursache: plain as_bytes() (der zurückgebaute Zustand) erzeugt
    bare LF — genau das, was der Fix vermeidet."""
    msg = email.message_from_bytes(RAW)
    plain = msg.as_bytes()
    assert plain.count(b"\n") > plain.count(b"\r\n"), (
        "Erwartet bare LF aus plain as_bytes() — sonst greift der Test nicht.")


# ── Ausgang reinject.send: auch Durchgereichtes trägt CRLF ───────────────────
# Anlass (Klicktest 03.12.2026): Die Testmail des Assistenten ging mit bloßen LF
# ans Gateway; an einen internen Empfänger reichte es sie unverändert durch, und
# Exchange stellte sie mit leerem Rumpf zu (Kopf da, 0 Byte Inhalt).

BARE = (b"Content-Type: text/html; charset=\"utf-8\"\nMIME-Version: 1.0\n"
        b"Content-Transfer-Encoding: base64\nSubject: t\nFrom: a@firma.at\n"
        b"To: b@firma.at\n\nPGh0bWw+PGJvZHk+SGFsbG88L2JvZHk+PC9odG1sPg==\n")


def test_send_normalisiert_bloße_lf(monkeypatch):
    import reinject
    gesehen = []
    monkeypatch.setattr(reinject, "_umleitung", type("U", (), {"get": staticmethod(lambda: None)})())
    monkeypatch.setattr(reinject, "_notfall_ausgerufen", lambda: False)
    monkeypatch.setattr(reinject, "_senden", lambda f, r, c, *a, **k: gesehen.append(c) or "smtp")
    reinject.send("a@firma.at", ["b@firma.at"], BARE)
    out = gesehen[0]
    assert out.count(b"\n") == out.count(b"\r\n")
    kopf, _, rumpf = out.partition(b"\r\n\r\n")
    assert rumpf.strip() == b"PGh0bWw+PGJvZHk+SGFsbG88L2JvZHk+PC9odG1sPg=="


@pytest.mark.parametrize("roh, soll", [
    (b"a\r\nb\r\n", b"a\r\nb\r\n"),          # schon CRLF: unverändert
    (b"a\nb\n", b"a\r\nb\r\n"),
    (b"a\r\nb\nc\r\n", b"a\r\nb\r\nc\r\n"),  # gemischt
    (b"a\rb\n", b"a\rb\r\n"),                # einzelnes CR bleibt
])
def test_zeilenenden_crlf(roh, soll):
    import reinject
    assert reinject.zeilenenden_crlf(roh) == soll


def test_testmail_geht_mit_crlf_an_den_listener(monkeypatch):
    """api_test_mail selbst schickt CRLF (wie jedes Mailprogramm)."""
    import asyncio
    import smtplib
    from webui import app as wa
    gesendet = []

    class _SMTP:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def ehlo(self): pass
        def starttls(self, **k): pass
        def sendmail(self, f, t, daten): gesendet.append(daten)

    monkeypatch.setattr(smtplib, "SMTP", _SMTP)
    monkeypatch.setattr(wa, "testmail_absender_hinderung", lambda a: "")

    class _Req:
        async def json(self):
            return {"from_email": "a@firma.at", "to_email": "b@firma.at", "mail_type": "html"}

    asyncio.run(wa.api_test_mail(_Req(), user="admin"))
    daten = gesendet[0]
    assert daten.count(b"\n") == daten.count(b"\r\n")
    assert daten.partition(b"\r\n\r\n")[2].strip()               # Rumpf vorhanden
