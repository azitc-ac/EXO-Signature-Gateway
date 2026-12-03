"""Zähler „Postfächer mit Signatur oder S/MIME“ nennt die nur aktivierten daneben.

Die Lizenz zählt bewusst nur Postfächer mit Signatur oder S/MIME. Ein nur
aktiviertes Postfach ließe den Zähler bei „0 / 100“ — dass der Haken
„Aktiviert“ gewirkt hat, muss trotzdem daneben sichtbar sein.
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
