"""Der Loop-Header muss auf ALLEN Rückwegen derselbe sein.

Ein hartkodierter Name auf einem Weg (Graph) oder in der EXO-Regel lässt
Gateway und Transportregel auseinanderlaufen: das Gateway setzt den neuen
Header, die Regel prüft den alten — die Loop-Ausnahme greift nicht mehr, und
Mails werden endlos zurückgeroutet oder nicht ausgenommen.
"""
import inspect
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent


def test_loop_detector_header_folgt_dem_setting(monkeypatch):
    import loop_detector
    import settings_store
    monkeypatch.setattr(settings_store, "get",
                        lambda k, *a: "X-Custom-Sig" if k == "LOOP_HEADER" else None)
    assert loop_detector.header_name() == "X-Custom-Sig"


def test_loop_detector_default_ohne_setting(monkeypatch):
    import loop_detector
    import settings_store
    monkeypatch.setattr(settings_store, "get", lambda k, *a: None)
    assert loop_detector.header_name() == "X-Sig-Applied"


def test_graph_reinject_hartkodiert_den_header_nicht():
    """Der Graph-Weg (Haupt-Rückweg im Azure-Modus) darf den Namen nicht fest
    verdrahten — sonst ignoriert er LOOP_HEADER."""
    import graph_reinject
    quelle = inspect.getsource(graph_reinject)
    assert "loop_detector.header_name()" in quelle
    assert '{"name": "X-Sig-Applied", "value": "1"}' not in quelle


def test_exo_regelskripte_nehmen_loopheader_param():
    """ALLE EXO-Transportregeln (Connector + S/MIME) beziehen den Header aus
    einem Parameter, nicht fest verdrahtet — sonst laufen einzelne Regeln dem
    Setting hinterher."""
    for name in ("setup_exo_connector.ps1", "setup_smime_rules.ps1"):
        script = (WURZEL / "app" / "scripts" / name).read_text()
        assert "[string]$LoopHeader" in script, name
        assert "-ExceptIfHeaderMatchesMessageHeader $LoopHeader" in script, name
        # Kein hartkodierter Name mehr in einer Regel-Bedingung.
        assert '-ExceptIfHeaderMatchesMessageHeader "X-Sig-Applied"' not in script, name


def test_durchleit_zweig_markiert_loop_header():
    """Der Durchleit-Zweig (Absender nicht in MAILBOX_CONFIG → „forwarding as-is")
    MUSS den Loop-Header setzen. Ohne Markierung routet eine Transportregel die
    durchgeleitete Fremd-Post endlos zurück zum Gateway (live: eingehende Newsletter
    an ein nicht-konfiguriertes Postfach → 26 Hops → „hop count exceeded").
    Jeder Transport-Rückweg braucht X-Sig-Applied (CLAUDE.md, Loop-Gefahr)."""
    import handler
    src = inspect.getsource(handler)
    i = src.index("not in active MAILBOX_CONFIG")
    j = src.index('_audit("durchgereicht")', i)
    block = src[i:j]
    # Die nackte (unmarkierte) Variante darf im Durchleit-Zweig NICHT vorkommen —
    # sonst ist X-Sig-Applied nicht gesetzt und die Mail loopt. (Nur den Kommentar
    # nach dem Funktionsnamen zu durchsuchen genügt nicht — er nennt ihn ohnehin.)
    assert "reinject.send(sender, recipients, raw)" not in block, (
        "Durchleit-Reinject ohne Loop-Markierung → Endlosschleife")
    assert "mark_as_signed_bytes(raw)" in block


def test_connector_regel_hat_keine_empfaengerbedingung():
    """Die Gateway-Transportregel darf KEINE empfängerbezogene Bedingung tragen
    (SentToScope o.ä.). Sonst bifurkiert Exchange die interne Fork am Gateway
    vorbei (Duplikat-Fehler). Absender-Gate = FromScope InOrganization + FromMemberOf
    (Letzteres setzt update_mailbox_dg.ps1). Siehe CLAUDE.md, Bifurkations-Falle.
    """
    script = (WURZEL / "app" / "scripts" / "setup_exo_connector.ps1").read_text()
    # New-TransportRule (Anlegen) darf die Empfänger-Bedingung nicht setzen.
    assert "-SentToScope NotInOrganization" not in script
    # Das Absender-Gate bleibt.
    assert "-FromScope InOrganization" in script
    # Der Aktualisieren-Zweig heilt eine alt-installierte Regel aktiv.
    assert "-SentToScope $null" in script


def test_setting_aenderung_setzt_connector_offen(monkeypatch):
    from webui.routen import settings as settings_route
    import settings_store
    store = {"LOOP_HEADER": "X-Sig-Applied", "EXO_CONNECTOR_CREATED": True}
    monkeypatch.setattr(settings_store, "get", lambda k, *a: store.get(k))
    monkeypatch.setattr(settings_store, "update", lambda d: store.update(d))

    # Gleicher Wert -> kein Zurücksetzen.
    settings_route._loop_header_konsequenzen({"LOOP_HEADER": "X-Sig-Applied"})
    assert store["EXO_CONNECTOR_CREATED"] is True

    # Geänderter Wert -> Connector-Schritt offen.
    settings_route._loop_header_konsequenzen({"LOOP_HEADER": "X-Anders"})
    assert store["EXO_CONNECTOR_CREATED"] is False


def test_setting_aenderung_setzt_auch_smime_regeln_offen(monkeypatch):
    from webui.routen import settings as settings_route
    import settings_store
    store = {"LOOP_HEADER": "X-Sig-Applied", "SMIME_RULES_CREATED": True}
    monkeypatch.setattr(settings_store, "get", lambda k, *a: store.get(k))
    monkeypatch.setattr(settings_store, "update", lambda d: store.update(d))
    settings_route._loop_header_konsequenzen({"LOOP_HEADER": "X-Anders"})
    assert store["SMIME_RULES_CREATED"] is False
