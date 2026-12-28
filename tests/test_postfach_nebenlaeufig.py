"""Gleichzeitig laufende Mails verschiedener Postfächer vermischen ihre Daten nie.

Das Gateway bearbeitet Mails nebenläufig. Signatur, Absendername und Zertifikat eines Postfachs dürfen
nie in der Mail eines anderen landen — auch nicht, wenn die Abfragen der Benutzerdaten sich überholen.
Testdaten erfunden."""
import asyncio
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import handler  # noqa: E402

pytestmark = pytest.mark.usefixtures("gateway_signiert")

P1, P2 = "p00001@firma.example", "p00002@firma.example"
EMPF = "kunde@extern.example"


class _Sitzung:
    peer = ("40.92.10.10", 5000)
    ssl = None


class _Umschlag:
    def __init__(self, von, nr):
        self.mail_from = von
        self.rcpt_tos = [EMPF]
        self.content = (f"From: {von}\r\nTo: {EMPF}\r\nSubject: Hallo {nr}\r\n"
                        f"Message-ID: <n{nr}@firma.example>\r\nMIME-Version: 1.0\r\n"
                        "Content-Type: text/html; charset=utf-8\r\n\r\n"
                        "<html><body><p>Text</p></body></html>\r\n").encode()


@pytest.fixture
def anlage(monkeypatch):
    import settings_store
    werte = {"REINJECT_MODE": "smtp", "SMTP_RELAY_ENABLED": False, "RELAY_TENANT_CHECK": False,
             "MAILBOX_CONFIG": {P1: {"sig": True, "smime": False, "template": "Sig", "use_policy": False},
                                P2: {"sig": True, "smime": False, "template": "Sig", "use_policy": False}},
             "NOSIG_TRIGGER": "#nosig", "NODIGSIG_TRIGGER": "#nodigsig", "ENC_TRIGGER": "#enc",
             "SKIP_SIG_IN_THREAD": False, "SIGN_INTERNAL_ONLY_MAIL": True,
             "TENANT_ID": "aaaaaaaa-1111-2222-3333-444444444444"}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None, *a, **kw: werte.get(k, d))
    import smtp_acl
    monkeypatch.setattr(smtp_acl, "is_allowed", lambda ip: True)
    monkeypatch.setattr(smtp_acl, "record_reject", lambda ip: None)
    import mail_audit
    monkeypatch.setattr(mail_audit, "log_event", lambda **kw: None)
    zugestellt = []
    import reinject
    monkeypatch.setattr(reinject, "send", lambda von, rcpts, inhalt, *a, **k: zugestellt.append((von, inhalt)) or True)
    import graph_client

    async def _user(email):
        # Das erste Postfach antwortet LANGSAM — die zweite Mail überholt die erste.
        await asyncio.sleep(0.05 if email == P1 else 0.0)
        return graph_client.UserData(mail=email, displayName=f"Name-{email.split('@')[0]}")
    monkeypatch.setattr(graph_client, "get_user", _user)
    import signature_engine
    monkeypatch.setattr(signature_engine, "render",
                        lambda u, template_name=None, **kw: (f"<p>[Sig:{u.displayName}]</p>", f"[Sig:{u.displayName}]"))
    import sig_thread
    monkeypatch.setattr(sig_thread, "kennt", lambda s, b: False)
    monkeypatch.setattr(sig_thread, "merken", lambda s, m: None)
    return zugestellt


def test_signatur_und_name_bleiben_beim_eigenen_postfach(anlage):
    async def beide():
        h = handler.SignatureHandler()
        return await asyncio.gather(h.handle_DATA(None, _Sitzung(), _Umschlag(P1, 1)),
                                    h.handle_DATA(None, _Sitzung(), _Umschlag(P2, 2)))
    assert all(a.startswith("250") for a in asyncio.run(beide()))
    assert len(anlage) == 2
    import email
    for von, roh in anlage:
        inhalt = email.message_from_bytes(roh).get_payload(decode=True) or b""
        eigen, fremd = (b"Name-p00001", b"Name-p00002") if von == P1 else (b"Name-p00002", b"Name-p00001")
        assert eigen in inhalt, f"Signatur des eigenen Postfachs fehlt in der Mail von {von}"
        assert fremd not in inhalt, f"Daten eines anderen Postfachs in der Mail von {von}"
