"""Beispieldaten für Tests und Durchsicht-Gate: echte Speicher gefüllt, damit die echten
Endpunkte gefüllte Listen liefern. Eine Quelle für test_mobil_alle_seiten und
tools/durchsicht_gate.py."""
import json  # noqa: F401


# ── Beispieldaten ────────────────────────────────────────────────────────────

LANGER_NAME = "Azure – rg-beispiel-waechter/beispiel-waechter-funktion2"

WAECHTER = {"ok": True, "enabled": True, "code_stand": "neu", "rule_state": "an",
            "watchers": [{"id": "w1", "kind": "azure", "name": LANGER_NAME,
                          "last_seen": None,
                          "azure": {"app_name": "beispiel-waechter-funktion2",
                                    "code_stand": "alt", "resource_group": "rg-beispiel-waechter",
                                    "location": "westeurope", "grants_done": True}}]}


class Einsetzer:
    """Ersatz für pytest.MonkeyPatch ohne pytest (setattr ohne Rückbau) — für das Durchsicht-Gate,
    das auf dem CI-Runner ohne die Testwerkzeuge läuft."""

    def setattr(self, ziel, name, wert):
        setattr(ziel, name, wert)


def beispieldaten_anlegen(monkeypatch):
    """Echte Speicher füllen, damit die echten Endpunkte gefüllte Listen liefern."""
    import domain_routing
    import exo_mailboxes
    import held_mails
    import relay_hosts
    import settings_store

    settings_store.update({"SETUP_COMPLETE": True})
    domain_routing.setze_ziel("onprem-beispiel", "mail.beispiel-firma.example", 25, True)
    domain_routing.setze_route("tochter.beispiel-firma.example", "onprem-beispiel")
    domain_routing.setze_tenant_route("11111111-2222-3333-4444-555555555555", "onprem-beispiel")
    relay_hosts.speichern("10.99.0.21", dns="drucker-buchhaltung-obergeschoss.beispiel.example",
                          kommentar="Multifunktionsgerät im Obergeschoss, scannt nach E-Mail",
                          ansprechpartner="Max Mustermann")

    postfaecher = [{"primary": f"postfach{i}@beispiel-firma.example",
                    "display_name": f"Max Mustermann mit recht langem Anzeigenamen {i}",
                    "type": "UserMailbox"} for i in range(3)]
    monkeypatch.setattr(exo_mailboxes, "list_mailboxes", lambda refresh=False: postfaecher)

    roh = (b"From: max@beispiel-firma.example\r\nTo: erika@extern.example\r\n"
           b"Subject: Angebot fuer das Projekt mit einem ziemlich langen Betreff\r\n"
           b"Message-ID: <beispiel@beispiel-firma.example>\r\n\r\nText\r\n")
    held_mails.hold("max@beispiel-firma.example", ["erika@extern.example"], roh)


def setze(speicher, patch):
    """Test-Vorbelegung des Einstellungsspeichers: Schlüssel, die nur über `aendern()` schreibbar sind
    (settings_store.NUR_AENDERN), gehen den dafür vorgesehenen Weg, alles andere über `update()`."""
    nur = {k: v for k, v in patch.items() if k in speicher.NUR_AENDERN}
    rest = {k: v for k, v in patch.items() if k not in nur}
    for k, v in nur.items():
        speicher.aendern(k, lambda _alt, v=v: v, nur_bei_aenderung=False)
    if rest:
        speicher.update(rest)
