"""Zähler „Postfächer mit Signatur oder S/MIME“ nennt die nur aktivierten daneben.

Klicktest 03.12.2026 (M17): Haken „Aktiviert“ gesetzt und gespeichert, der Zähler
blieb bei „0 / 100“ — die Lizenz zählt bewusst nur Postfächer mit Signatur oder
S/MIME (CLAUDE.md), aber dass der Haken gewirkt hat, war nirgends zu sehen.
"""
import license as lic
import settings_store


def test_nur_aktiviert_zaehlt_nicht_zur_lizenz_steht_aber_daneben(monkeypatch):
    mc = {"a": {"verarbeiten": True}, "b": {"verarbeiten": True, "sig": True},
          "c": {"smime": True}, "d": {}}
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None, *a, **kw: {"MAILBOX_CONFIG": mc}.get(k, d))
    monkeypatch.setattr(lic, "status", lambda: {"licensed": False, "reason": ""})
    import exo_mailboxes
    monkeypatch.setattr(exo_mailboxes, "hybrid_aktiv", lambda: False)
    st = lic.fair_use_state()
    assert st["count"] == 2 and st["nur_aktiviert"] == 1, st
