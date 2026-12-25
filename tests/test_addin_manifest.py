"""Add-in-Manifest: ein Add-in, zwei Einstiegspunkte (Verfassen/Lesen) mit
GLEICHER Rubrik (Gateway-Name) und GLEICHEM Knopfnamen.

Der Gateway-Name muss im XML maskiert stehen — ein Name mit „&" machte das
Manifest sonst ungültig, Outlook lehnte es beim Hochladen ab.
"""
from __future__ import annotations

import asyncio
import xml.etree.ElementTree as ET

import pytest

import settings_store
from webui.routen import addin

NS = {"o": "http://schemas.microsoft.com/office/appforoffice/1.1",
      "bt": "http://schemas.microsoft.com/office/officeappbasictypes/1.0",
      "v": "http://schemas.microsoft.com/office/mailappversionoverrides"}


class _Req:
    headers: dict = {}
    url = type("U", (), {"scheme": "https", "netloc": "sig.example", "hostname": "sig.example"})()


def _manifest(monkeypatch, name, abw, data=None):
    data = data if data is not None else {}
    data.update({"GATEWAY_NAME": name, "ABWESENHEIT_AKTIV": abw, "ADDIN_BASE_URL": "https://sig.example"})
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: data.get(k, d))
    monkeypatch.setattr(settings_store, "force_update", lambda patch: data.update(patch))
    r = asyncio.run(addin.addin_manifest(_Req()))
    return ET.fromstring(r.body)          # wirft bei ungültigem XML


def _strings(root):
    return {e.get("id"): e.get("DefaultValue") for e in root.iter() if e.tag.endswith("}String")}


@pytest.mark.parametrize("name", ['Müller & Söhne <GW> "Prod"', "EXO Signature Gateway"])
def test_manifest_ist_gueltiges_xml_auch_mit_sonderzeichen(monkeypatch, name, manifest_gen):
    root = _manifest(monkeypatch, name, True)
    assert root.find("o:ProviderName", NS).text == name
    # Die Gruppe trägt nie den Gateway-Namen.
    assert _strings(root)["groupLabel"] == {1: "Signatur & Abwesenheit", 2: "Abwesenheit & Signatur"}[manifest_gen]


def test_beide_einstiegspunkte_teilen_rubrik_und_knopf(monkeypatch, manifest_gen):
    root = _manifest(monkeypatch, "Mein GW", True)
    gruppen = [g for g in root.iter() if g.tag.endswith("}Group")]
    assert len(gruppen) == 4              # je zwei in VersionOverrides 1.0 und 1.1
    for g in gruppen:
        label = next(c for c in g if c.tag.endswith("}Label"))
        assert label.get("resid") == "groupLabel"
        knopf = next(c for c in g if c.tag.endswith("}Control"))
        assert next(c for c in knopf if c.tag.endswith("}Label")).get("resid") == "btnLabel"
    assert _strings(root)["btnLabel"] == {1: "Signatur & Abwesenheit", 2: "Meine Abwesenheit & Signatur"}[manifest_gen]


def test_knopf_ohne_abwesenheit_heisst_nur_signatur(monkeypatch, manifest_gen):
    root = _manifest(monkeypatch, "Mein GW", False)
    assert _strings(root)["btnLabel"] == {1: "Signatur", 2: "Meine Signatur"}[manifest_gen]
    assert "Abwesenheit" not in ET.tostring(root, encoding="unicode")


@pytest.mark.parametrize("ver,erwartet", [("1.9.143", "1.9.143"), ("2.0.07", "2.0.7"),
                                          ("dev", "1.0.0"), ("1.9.143-rc1", "1.0.0"), ("1.19.0-beta.3", "1.19.0"), ("", "1.0.0")])
def test_erstes_manifest_traegt_die_gateway_version(monkeypatch, ver, erwartet):
    import config
    monkeypatch.setattr(config, "VERSION", ver)
    root = _manifest(monkeypatch, "Mein GW", True)
    assert root.find("o:Version", NS).text == erwartet


def _version(root):
    return root.find("o:Version", NS).text


def test_version_bleibt_beim_gateway_update_ohne_manifestaenderung(monkeypatch):
    """Integrierte Apps meldet sonst bei JEDEM Gateway-Update ein Add-in-Update."""
    import config
    data = {}
    monkeypatch.setattr(config, "VERSION", "1.9.146")
    assert _version(_manifest(monkeypatch, "Mein GW", True, data)) == "1.9.146"
    monkeypatch.setattr(config, "VERSION", "1.9.150")
    assert _version(_manifest(monkeypatch, "Mein GW", True, data)) == "1.9.146"


def test_version_steigt_bei_inhaltlicher_aenderung(monkeypatch):
    """Neuer Text (hier: Abwesenheit abgeschaltet) → höhere Version, sonst greift „Aktualisieren" nicht."""
    import config
    data = {}
    monkeypatch.setattr(config, "VERSION", "1.9.146")
    _manifest(monkeypatch, "Mein GW", True, data)
    monkeypatch.setattr(config, "VERSION", "1.9.150")
    assert _version(_manifest(monkeypatch, "Mein GW", False, data)) == "1.9.150"


def test_aenderung_ohne_gateway_update_zaehlt_die_vierte_stelle(monkeypatch):
    """Gleiche Gateway-Version, anderer Inhalt: nie gleich oder niedriger, und keine
    künftige Gateway-Version vorwegnehmen."""
    import config
    data = {}
    monkeypatch.setattr(config, "VERSION", "1.9.146")
    _manifest(monkeypatch, "Mein GW", True, data)
    assert _version(_manifest(monkeypatch, "Mein GW", False, data)) == "1.9.146.1"
    assert _version(_manifest(monkeypatch, "Mein GW", True, data)) == "1.9.146.2"


# ── Grund einer neuen Fassung (seit v1.12.161) ───────────────────────────────
# Ohne Grund liest sich die Aufgabe „im Admin Center aktualisieren“ nach einer
# Umbenennung wie die Folge eines späteren Updates.

def test_umbenennen_kommt_an_und_nennt_den_grund(monkeypatch):
    """Ein neuer Name (Umfirmierung) muss in den Knöpfen ankommen — neue Fassung,
    Grund „Anzeigename“, nicht „Code geändert“."""
    import config
    data = {}
    monkeypatch.setattr(config, "VERSION", "1.12.121")
    _manifest(monkeypatch, "Alt GW", True, data)
    monkeypatch.setattr(config, "VERSION", "1.12.161")
    root = _manifest(monkeypatch, "Neu GW", True, data)
    stand = data["_ADDIN_MANIFEST_STAND"]
    assert _version(root) == "1.12.161" and root.find("o:ProviderName", NS).text == "Neu GW"
    assert stand["grund"] == ["Anzeigename geändert (bisher „Alt GW“, jetzt „Neu GW“)"], stand["grund"]
    assert stand["rechte_neu"] is False


def test_code_und_name_geaendert_nennt_beides(monkeypatch):
    import config
    data = {}
    monkeypatch.setattr(config, "VERSION", "1.12.121")
    _manifest(monkeypatch, "Alt GW", True, data)
    data["_ADDIN_MANIFEST_STAND"]["hash"] = "anderer-code"
    monkeypatch.setattr(config, "VERSION", "1.12.161")
    _manifest(monkeypatch, "Neu GW", True, data)
    grund = data["_ADDIN_MANIFEST_STAND"]["grund"]
    assert any("Manifest mit Gateway v1.12.161" in g for g in grund), grund
    assert any("Anzeigename" in g for g in grund), grund


def test_nur_code_geaendert(monkeypatch):
    import config
    data = {}
    monkeypatch.setattr(config, "VERSION", "1.12.121")
    _manifest(monkeypatch, "Mein GW", True, data)
    data["_ADDIN_MANIFEST_STAND"]["hash"] = "anderer-code"
    monkeypatch.setattr(config, "VERSION", "1.12.161")
    _manifest(monkeypatch, "Mein GW", True, data)
    assert data["_ADDIN_MANIFEST_STAND"]["grund"] == ["Manifest mit Gateway v1.12.161 geändert"]


def test_abwesenheit_umschalten_nennt_die_knopfbeschriftung(monkeypatch):
    import config
    data = {}
    monkeypatch.setattr(config, "VERSION", "1.12.121")
    _manifest(monkeypatch, "Mein GW", True, data)
    _manifest(monkeypatch, "Mein GW", False, data)
    assert data["_ADDIN_MANIFEST_STAND"]["grund"] == ["Knopfbeschriftung (zentrale Abwesenheit ausgeschaltet)"]


def test_bestandsanlage_ohne_texte_behaelt_ihre_fassung(monkeypatch, manifest_gen):
    """Das Update selbst darf keine neue Fassung erzeugen: Stand ohne `texte`
    (vor v1.12.161) mit gleichem Inhalt → Version bleibt, Texte werden nachgetragen."""
    import config
    data = {}
    monkeypatch.setattr(config, "VERSION", "1.12.121")
    _manifest(monkeypatch, "Mein GW", True, data)
    for k in ("texte", "rechte", "grund", "rechte_neu"):
        data["_ADDIN_MANIFEST_STAND"].pop(k, None)
    monkeypatch.setattr(config, "VERSION", "1.12.161")
    assert _version(_manifest(monkeypatch, "Mein GW", True, data)) == "1.12.121"
    assert data["_ADDIN_MANIFEST_STAND"]["texte"] == {
        "name": "Mein GW", "abwesenheit": True, **({"gen": 2} if manifest_gen == 2 else {})}


def test_geaenderte_berechtigung_steht_im_grund(monkeypatch):
    import config
    data = {}
    monkeypatch.setattr(config, "VERSION", "1.12.121")
    _manifest(monkeypatch, "Mein GW", True, data)
    data["_ADDIN_MANIFEST_STAND"].update(rechte="ReadItem", hash="alt")
    monkeypatch.setattr(config, "VERSION", "1.12.161")
    _manifest(monkeypatch, "Mein GW", True, data)
    stand = data["_ADDIN_MANIFEST_STAND"]
    assert stand["rechte_neu"] is True
    assert any(g.startswith("Berechtigung geändert (bisher ReadItem,") for g in stand["grund"]), stand["grund"]


def test_version_faellt_nie(monkeypatch):
    """Gespeicherter Stand höher als die laufende Gateway-Version (Rückspielen eines
    älteren Images): eine niedrigere Version würde Integrierte Apps nicht annehmen."""
    import config
    data = {"_ADDIN_MANIFEST_STAND": {"hash": "anderer", "version": "1.9.200"}}
    monkeypatch.setattr(config, "VERSION", "1.9.146")
    assert _version(_manifest(monkeypatch, "Mein GW", True, data)) == "1.9.200.1"


def test_version_steigt_von_beta_zu_beta_und_zur_stable(monkeypatch):
    """Drei Inhalte in beta.1, beta.2 und der Stable: jede Fassung höher als die vorige, sonst nimmt das
    Admin Center das neue Manifest nicht an."""
    import config
    from webui.routen import addin
    gesehen, stand = [], {"hash": "x", "version": "1.18.0"}
    for gateway in ("1.19.0-beta.1", "1.19.0-beta.2", "1.19.0", "1.20.0-beta.1"):
        monkeypatch.setattr(config, "VERSION", gateway)
        gesehen.append(_version(_manifest(monkeypatch, "Mein GW", True, {"_ADDIN_MANIFEST_STAND": stand})))
        stand = {"hash": "anderer", "version": gesehen[-1]}
    assert gesehen == ["1.19.0", "1.19.0.1", "1.19.0.2", "1.20.0"]
    assert sorted(gesehen, key=addin._versionstupel) == gesehen


def test_versionsnummer_ist_schemagerecht(monkeypatch):
    """Office-Manifest: höchstens vier Teile aus Ziffern."""
    import config, re
    data = {"_ADDIN_MANIFEST_STAND": {"hash": "x", "version": "1.9.146.7"}}
    monkeypatch.setattr(config, "VERSION", "1.9.146")
    v = _version(_manifest(monkeypatch, "Mein GW", True, data))
    assert v == "1.9.146.8" and re.fullmatch(r"\d{1,5}(\.\d{1,5}){0,3}", v)


def test_fremde_adresse_aendert_weder_version_noch_speicher(monkeypatch):
    """Ohne ADDIN_BASE_URL kommt die Adresse aus X-Forwarded-Host, und das
    Manifest ist anonym abrufbar. Ein Abruf mit fremdem Host darf die Version
    nicht hochzählen und nichts in settings.json schreiben."""
    import config
    data = {}
    schreibvorgaenge = []
    monkeypatch.setattr(config, "VERSION", "1.9.148")
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: data.get(k, d))
    monkeypatch.setattr(settings_store, "force_update",
                        lambda patch: (schreibvorgaenge.append(patch), data.update(patch)))
    data.update({"GATEWAY_NAME": "Mein GW", "ABWESENHEIT_AKTIV": True})   # KEIN ADDIN_BASE_URL

    def abruf(host):
        req = type("R", (), {"headers": {"x-forwarded-host": host, "x-forwarded-proto": "https"},
                             "url": _Req.url})()
        return ET.fromstring(asyncio.run(addin.addin_manifest(req)).body).find("o:Version", NS).text

    erste = abruf("sig.example")
    assert [abruf(h) for h in ("evil.example", "x.test", "sig.example")] == [erste] * 3
    assert len(schreibvorgaenge) == 1, schreibvorgaenge


V11 = "http://schemas.microsoft.com/office/mailappversionoverrides/1.1"


def _aktionen(vo):
    """{Knopf-ID: Action-Element} innerhalb EINES VersionOverrides (ohne verschachtelte)."""
    hosts = next(c for c in vo if c.tag.endswith("}Hosts"))
    return {k.get("id"): next(a for a in k if a.tag.endswith("}Action"))
            for k in hosts.iter() if k.tag.endswith("}Control")}


def _kinder(action):
    return {c.tag.split("}")[1]: c.text for c in action}


def test_anheften_und_lese_knopf_ohne_mail_nur_in_version_1_1(monkeypatch):
    """Bereich anheftbar (Lesen UND Verfassen), Lese-Knopf auch ohne ausgewählte
    Mail (Classic Outlook). Beides kennt das Schema erst ab VersionOverrides 1.1 —
    in 1.0 wäre es ungültig, Integrierte Apps lehnte das Manifest ab."""
    root = _manifest(monkeypatch, "Mein GW", True)
    v10 = root.find("v:VersionOverrides", NS)
    v11 = v10.find(f"{{{V11}}}VersionOverrides")
    assert v11 is not None, "VersionOverrides 1.1 fehlt"
    assert v11.get("{http://www.w3.org/2001/XMLSchema-instance}type") == "VersionOverridesV1_1"
    min11 = next(e for e in v11.iter() if e.tag.endswith("}Sets")).get("DefaultMinVersion")
    assert min11 == "1.13"

    for aktion in _aktionen(v10).values():
        assert set(_kinder(aktion)) == {"SourceLocation"}

    a11 = _aktionen(v11)
    assert set(a11) == {"exo.sig.btn", "exo.self.btn"}
    assert _kinder(a11["exo.sig.btn"]) == {"SourceLocation": None, "SupportsPinning": "true"}
    assert _kinder(a11["exo.self.btn"]) == {"SourceLocation": None, "SupportsPinning": "true",
                                            "SupportsNoItemContext": "true"}
    # Beide Fassungen bringen ihre eigenen Ressourcen mit.
    for vo in (v10, v11):
        assert any(c.tag.endswith("}Resources") for c in vo)


# ── Symbol im Versionsstand (v1.10.0) ────────────────────────────────────────

def test_addin_stand_ohne_abdruck_springt_nicht(monkeypatch):
    """Die Add-ins änderten in v1.9.180 Name UND Symbol zugleich: Ein Stand mit
    passendem Hash trägt das neue Symbol schon. Er übernimmt den Abdruck, ohne
    dass der Admin ein weiteres Mal aktualisieren muss."""
    import config
    data = {}
    monkeypatch.setattr(config, "VERSION", "1.9.185")
    _manifest(monkeypatch, "Mein GW", True, data)
    data["_ADDIN_MANIFEST_STAND"].pop("symbol")
    monkeypatch.setattr(config, "VERSION", "1.10.0")
    assert _version(_manifest(monkeypatch, "Mein GW", True, data)) == "1.9.185"
    assert data["_ADDIN_MANIFEST_STAND"]["symbol"] == addin._befehlssymbole_abdruck()


def test_addin_neues_symbol_gibt_neue_version(monkeypatch):
    import config
    data = {}
    monkeypatch.setattr(addin, "_befehlssymbole_abdruck", lambda: "alt")
    monkeypatch.setattr(config, "VERSION", "1.10.0")
    _manifest(monkeypatch, "Mein GW", True, data)
    monkeypatch.setattr(addin, "_befehlssymbole_abdruck", lambda: "neu")
    monkeypatch.setattr(config, "VERSION", "1.10.3")
    assert _version(_manifest(monkeypatch, "Mein GW", True, data)) == "1.10.3"


def test_kennung_kommt_aus_der_aussenadresse_nicht_aus_der_anfrage(monkeypatch):
    """Abruf über eine andere Adresse (intern, localhost) darf keine andere
    Kennung erzeugen — sonst „different product ID“ beim Hochladen.
    Die Adressen im Manifest bleiben die der Anfrage."""
    from webui.routen import addin_verfassen
    data = {"PUBLIC_HOSTNAME": "sig.firma.at"}
    _manifest(monkeypatch, "Mein GW", True, data)          # setzt get/force_update auf `data`
    data.pop("ADDIN_BASE_URL")
    xml = addin.knopf_manifest_xml("https://localhost:8080")
    assert f"<Id>{addin.knopf_addin_id('sig.firma.at')}</Id>" in xml
    assert "https://localhost:8080/addin/" in xml
    v = addin_verfassen.verfassen_manifest_xml("https://10.99.0.5")
    assert f"<Id>{addin_verfassen.addin_id('sig.firma.at')}</Id>" in v
    t = addin._teams_manifest("https://localhost:8080")
    assert t["id"] == addin._teams_manifest("https://sig.firma.at")["id"]
    assert t["validDomains"] == ["localhost"]
    assert addin._notfall_teams_manifest("https://localhost")["id"] == addin.notfall_teams_id("sig.firma.at")
    assert {e["kennung"] for e in addin.lokal_bereitstellung("https://10.99.0.5")} == {
        addin_verfassen.addin_id("sig.firma.at"), addin.knopf_addin_id("sig.firma.at")}


def test_symbolwechsel_der_befehle_laesst_die_fassung_des_verfassen_add_ins_stehen(monkeypatch):
    """Jede neue Fassung sperrt die Nutzer bis zur Zustimmung im Admin Center: Das Verfassen-Add-in
    nutzt die alten Symbole und darf durch neue Befehlssymbole keine bekommen."""
    import config
    from webui.routen import addin_verfassen as av
    data = {"ADDIN_BASE_URL": "https://sig.example"}
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: data.get(k, d))
    monkeypatch.setattr(settings_store, "force_update", lambda d: data.update(d))
    monkeypatch.setattr(config, "VERSION", "1.10.0")
    monkeypatch.setattr(addin, "_befehlssymbole_abdruck", lambda: "alt")
    v1 = av.verfassen_manifest_xml("https://sig.example")
    monkeypatch.setattr(addin, "_befehlssymbole_abdruck", lambda: "neu")
    monkeypatch.setattr(config, "VERSION", "1.10.5")
    assert av.verfassen_manifest_xml("https://sig.example") == v1


def test_befehlssymbole_haben_alle_groessen_und_zaehlen_nicht_zur_fassung(monkeypatch, tmp_path):
    for name in addin.BEFEHL_NAMEN:
        for n in addin.BEFEHL_PNG_GROESSEN:
            (tmp_path / f"{name}-{n}.png").write_bytes(addin.befehl_png(name, n))
    assert {16, 20, 32} <= set(addin.BEFEHL_GROESSEN)               # von Microsoft verlangt
    monkeypatch.setattr(addin, "BEFEHL_DIR", tmp_path)
    assert addin._befehlssymbole_abdruck() is None      # Bildtausch löst keine neue Fassung aus


def test_neue_generation_ersetzt_die_alte_im_postfach(monkeypatch):
    """Outlook ersetzt ein Add-in nur bei gleicher Kennung. Mit einer anderen liefen beim Umstieg beide Generationen
    nebeneinander: zwei Hinweise am Entwurf, zwei Abrufe, zwei Schreiber im selben Rumpf."""
    import re
    import addin_umstieg
    from webui.routen import addin, addin_senden, addin_verfassen
    base = "https://gw.firma.example"
    bauer = {"verfassen": lambda: addin_verfassen.verfassen_manifest_xml(base),
             "senden": lambda: addin_senden.senden_manifest_xml(base),
             "knopf": lambda: addin.knopf_manifest_xml(base)}
    ids = {}
    for gen in (1, 2):
        monkeypatch.setattr(addin_umstieg, "MANIFEST_GENERATION", gen)
        monkeypatch.setattr(addin_umstieg, "knopf_generation", lambda g=gen: g)
        ids[gen] = {n: re.search(r"<Id>([^<]+)</Id>", b()).group(1) for n, b in bauer.items()}
    assert ids[1] == ids[2]
    assert len(set(ids[1].values())) == 3
