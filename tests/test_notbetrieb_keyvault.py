"""Key-Vault-Recht für den Schlüssel der Notbetrieb-Kopie: Probe (wrap/unwrap), Nachrüsten, Abnahme, Aufgabe."""
from __future__ import annotations

import asyncio
import base64
import time

import pytest

import abnahme
import aufgaben
import config
import keyvault
import notbetrieb
import notbetrieb_schluessel as nbs
import settings_store


class Vault:
    """Ersatz-Key-Vault: kennt den Schlüssel erst nach `create`; `recht=False` antwortet überall 403."""
    def __init__(self):
        self.recht = True
        self.schluessel_da = False
        self.creates = 0
        self.verfaelscht = False

    def __call__(self, pfad, koerper=None, methode="POST"):
        if not self.recht:
            raise RuntimeError("Key Vault HTTP 403: Forbidden")
        if methode == "GET":
            if not self.schluessel_da:
                raise RuntimeError("Key Vault HTTP 404: nicht da")
            return {}
        if pfad.endswith("/create"):
            self.creates += 1
            self.schluessel_da = True
            return {}
        if not self.schluessel_da:
            raise RuntimeError("Key Vault HTTP 404")
        roh = base64.urlsafe_b64decode(koerper["value"] + "=" * (-len(koerper["value"]) % 4))[::-1]
        wert = base64.urlsafe_b64encode(roh).decode().rstrip("=")
        if pfad.endswith("/wrapkey"):
            return {"kid": "https://v.example/keys/notbetrieb-kek/v1", "value": wert}
        if pfad.endswith("/unwrapkey"):
            return {"value": "AAAA" if self.verfaelscht else wert}
        raise AssertionError(pfad)


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    werte = {"NOTBETRIEB_AKTIV": True, "KEYVAULT_URL": "https://v.example"}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: werte.get(k, d))
    vault = Vault()
    monkeypatch.setattr(nbs, "_kv_aufruf", vault)
    nbs.vergessen()
    yield vault, werte
    nbs.vergessen()


def test_probe_legt_den_schluessel_einmal_an_und_belegt_das_recht(umgebung):
    vault, _ = umgebung
    assert nbs.kv_probe() == (True, "Schlüssel wrap/unwrap erfolgreich.")
    assert nbs.kv_probe()[0] is True
    assert vault.creates == 1, "jede Probe eine neue Schlüsselversion wäre Müll im Vault"
    assert nbs.kv_stand()["ok"] is True


def test_ohne_recht_scheitert_die_probe_mit_dem_grund(umgebung):
    vault, _ = umgebung
    vault.recht = False
    ok, text = nbs.kv_probe()
    assert ok is False and "403" in text
    assert nbs.kv_stand()["ok"] is False


def test_probe_erkennt_falsche_rueckgabe(umgebung):
    vault, _ = umgebung
    vault.verfaelscht = True
    ok, text = nbs.kv_probe()
    assert ok is False and "weicht ab" in text


def test_nachruesten_haengt_den_vault_umschlag_an_und_der_start_entsperrt_selbst(umgebung, monkeypatch):
    vault, _ = umgebung
    vault.recht = False                       # Einrichtung ohne Recht → nur Passphrase
    nbs.einrichten()
    assert not nbs.hat_keyvault_umschlag()
    vault.recht = True                        # Recht ist da (Setzer gelaufen)
    assert nbs.kv_nachruesten()["ok"] is True
    assert nbs.hat_keyvault_umschlag()
    nbs.vergessen()
    assert nbs.automatisch_entsperren() == "entsperrt"


def test_nachruesten_ohne_entsperrte_kopie_wird_abgelehnt(umgebung):
    with pytest.raises(RuntimeError):
        nbs.kv_nachruesten()


# ── Abnahme und Aufgabe ──────────────────────────────────────────────────────

def _punkt():
    return abnahme._notbetrieb_keyvault()


def test_abnahme_zustaende(umgebung, monkeypatch):
    vault, werte = umgebung
    monkeypatch.setattr(keyvault, "is_configured", lambda: bool(werte.get("KEYVAULT_URL")))
    # kein Key Vault → entfällt (Passphrase genügt)
    werte["KEYVAULT_URL"] = ""
    assert _punkt()["zustand"] == abnahme.ENTFAELLT
    werte["KEYVAULT_URL"] = "https://v.example"
    # Vault da, Kopie noch nicht eingerichtet → unklar
    assert _punkt()["zustand"] == abnahme.UNBEKANNT
    # eingerichtet, aber ohne Vault-Umschlag (kein Recht) → offen, mit dem Knopf als nächstem Schritt
    vault.recht = False
    nbs.einrichten()
    p = _punkt()
    assert p["zustand"] == abnahme.OFFEN and "Key-Vault-Recht setzen" in p["zu_tun"]
    # Recht gesetzt, nachgerüstet, Probe ok → grün
    vault.recht = True
    nbs.kv_nachruesten()
    assert _punkt()["zustand"] == abnahme.OK
    # Recht wieder weg: die nächste Probe macht es rot
    vault.recht = False
    nbs.kv_probe()
    p = _punkt()
    assert p["zustand"] == abnahme.OFFEN and "Probe fehlgeschlagen" in p["befund"]
    # alte Probe → unklar, nicht grün
    vault.recht = True
    nbs.kv_probe()
    st = nbs.kv_stand()
    st["ts"] = time.time() - 4 * 86400
    nbs._probe_pfad().write_text(__import__("json").dumps(st), encoding="utf-8")
    assert _punkt()["zustand"] == abnahme.UNBEKANNT


def test_abnahme_aus_wenn_notbetrieb_aus(umgebung):
    _, werte = umgebung
    werte["NOTBETRIEB_AKTIV"] = False
    assert _punkt()["zustand"] == abnahme.ENTFAELLT


def test_aufgabe_ist_eingetragen_und_nutzt_dieselbe_pruefung():
    a = next(x for x in aufgaben.AUFGABEN if x.kennung == "notbetrieb-keyvault")
    assert a.seit == "1.17.12"
    assert a.pruefung is abnahme._notbetrieb_keyvault


def test_tagesprobe_laeuft_nur_wenn_faellig(umgebung):
    assert nbs.kv_probe_faellig() is True
    nbs.kv_probe()
    assert nbs.kv_probe_faellig() is False


def test_route_hinterlegt_den_schluessel_nach_gelungener_probe(umgebung):
    vault, _ = umgebung
    vault.recht = False
    nbs.einrichten()
    vault.recht = True
    from webui.routen import notbetrieb as r
    erg = asyncio.run(r._keyvault_probe_und_umschlag("Rolle gesetzt."))
    assert erg["ok"] is True and "hinterlegt" in erg["text"] and nbs.hat_keyvault_umschlag()
    vault.recht = False
    erg = asyncio.run(r._keyvault_probe_und_umschlag(""))
    assert erg["ok"] is False and "einigen Minuten" in erg["text"]
