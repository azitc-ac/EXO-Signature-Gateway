"""Befehle zum Einspielen einer neuen Add-in-Fassung in „Integrierte Apps“ (nur zum Kopieren).

Der Befehl nennt Kennung, Manifest-Adresse und Fassung aus denselben Funktionen wie Manifest und Postfachprüfung;
`Set-OrganizationAddIn` verlangt eine Datei, deshalb lädt der Befehl das Manifest zuerst herunter; er enthält
kein Geheimnis."""
import re

import pytest

import settings_store
from webui.routen import addin as ad
from webui.routen import addin_senden, addin_verfassen

BASE = "https://sig.example"


@pytest.fixture
def stand(monkeypatch):
    werte = {"_ADDIN_VERFASSEN_STAND": {"version": "1.17.17"}, "_ADDIN_MANIFEST_STAND": {"version": "1.16.2"},
             "_ADDIN_SENDEN_STAND": {"version": "1.16.37"}}
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: werte[k] if k in werte else alt(k, *a, **kw))
    return werte


def _kennung_aus(befehl: str) -> str:
    return re.search(r"-ProductId '([^']+)'", befehl).group(1)


def test_befehl_hat_kennung_adresse_und_fassung_aus_den_quellen(stand):
    erwartet = {"verfassen": addin_verfassen.addin_id("sig.example"), "knopf": ad.knopf_addin_id("sig.example"),
                "senden": addin_senden.addin_id("sig.example")}
    urls = {"verfassen": BASE + "/addin/verfassen/manifest.xml", "knopf": BASE + "/addin/manifest.xml",
            "senden": BASE + "/addin/senden/manifest.xml"}
    fassungen = {"verfassen": "1.17.17", "knopf": "1.16.2", "senden": "1.16.37"}
    liste = ad.zentral_bereitstellung(BASE)
    assert [a["art"] for a in liste] == ["verfassen", "knopf", "senden"]
    for a in liste:
        z1, z2 = a["befehl"].split("\n")
        assert z1.startswith(f"Invoke-WebRequest '{urls[a['art']]}' -OutFile ")      # Datei zuerst laden
        assert z2.startswith("Set-OrganizationAddIn -ProductId ") and "-ManifestPath" in z2
        assert _kennung_aus(a["befehl"]) == erwartet[a["art"]] == a["kennung"]
        assert a["fassung"] == fassungen[a["art"]]
    assert len({_kennung_aus(a["befehl"]) for a in liste}) == 3                      # drei verschiedene Add-ins


def test_befehl_enthaelt_kein_geheimnis_und_keine_anmeldedaten(stand):
    text = "\n".join(a["befehl"] for a in ad.zentral_bereitstellung(BASE)) + ad.ZENTRAL_ANMELDUNG
    assert not re.search(r"secret|token|passw|credential|apikey|kennwort", text, re.I)
    assert ad.ZENTRAL_ANMELDUNG.splitlines() == ["Import-Module O365CentralizedAddInDeployment",
                                                  "Connect-OrganizationAddInService"]       # Anmeldung am Rechner des Admins


def test_adresse_wird_als_literal_eingesetzt(stand):
    boese = "https://sig.example/'$(calc)"
    for a in ad.zentral_bereitstellung(boese):
        z1 = a["befehl"].split("\n")[0]
        assert "''$(calc)" in z1 and z1.count("'") % 2 == 0          # Apostroph verdoppelt, Wert in einfachen Anführungszeichen


def test_gegenprobe_geaenderte_kennung_im_befehl_faellt_auf(stand):
    a = ad.zentral_bereitstellung(BASE)[0]
    kaputt = a["befehl"].replace(a["kennung"], "00000000-0000-0000-0000-000000000000")
    assert _kennung_aus(kaputt) != addin_verfassen.addin_id("sig.example")
    assert "-OutFile" in a["befehl"] and "-OutFile" not in a["befehl"].replace("-OutFile", "")


def test_aenderung_der_fassung_aendert_die_anzeige(stand):
    stand["_ADDIN_VERFASSEN_STAND"] = {"version": "1.99.0"}
    assert ad.zentral_bereitstellung(BASE)[0]["fassung"] == "1.99.0"
