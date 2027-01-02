"""Ist/Soll der Komponenten (komponenten.py, os_inventar.rechner_komponenten).

Kernregel: Was nicht abgefragt oder nicht lesbar ist, heißt „unbekannt“, nie „aktuell“.
Die Host-Aufnahme tests/daten/os_inventar_trixie_docker.json stammt von os_inventar_host.py in debian:trixie mit der
Docker-Quelle aus deploy/azure, docker-ce/-cli absichtlich eine Fassung zurück, unattended-upgrades installiert.
"""
import copy
import json
import re
import time
from pathlib import Path

import pytest

import abbild_pins
import settings_store
from test_seiten import client  # noqa: F401  (Fixture)
import komponenten
import os_inventar

WURZEL = Path(__file__).resolve().parent.parent
AUFNAHME = json.loads((Path(__file__).parent / "daten" / "os_inventar_trixie_docker.json").read_text(encoding="utf-8"))


def _frisch(inv):
    """Die Aufnahme mit heutigem Stand der Paketlisten (sonst gälte sie als zu alt)."""
    inv = copy.deepcopy(inv)
    inv["apt"]["listen_stand"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return inv


def _nach_id(liste):
    return {e["id"]: e for e in liste}


# ── Basisabbilder: Werte hier = FROM-Zeilen ──────────────────────────────────
def test_pins_stimmen_mit_den_dockerfiles():
    gw = re.search(r"^FROM (\S+)@(sha256:[0-9a-f]{64})", (WURZEL / "Dockerfile").read_text(encoding="utf-8"), re.M)
    mta = re.search(r"^FROM (\S+)@(sha256:[0-9a-f]{64})", (WURZEL / "mta/Dockerfile").read_text(encoding="utf-8"), re.M)
    assert (gw.group(1), gw.group(2)) == (abbild_pins.BASIS_TAG, abbild_pins.BASIS_DIGEST)
    assert (mta.group(1), mta.group(2)) == (abbild_pins.MTA_TAG, abbild_pins.MTA_DIGEST)
    assert abbild_pins.BASIS_TAG == f"python:{abbild_pins.PYTHON_LINIE}-slim"
    assert abbild_pins.MTA_TAG == f"alpine:{abbild_pins.ALPINE_LINIE}"


def test_mta_meldet_alpine_und_postfix_paket():
    text = (WURZEL / "mta/entrypoint.sh").read_text(encoding="utf-8")
    assert "alpine:$alpine" in text and "postfix_paket:$postfix_paket" in text
    assert "/etc/alpine-release" in text


# ── Host: echte Aufnahme aus Debian 13 ───────────────────────────────────────
def test_aufnahme_docker_nicht_von_unattended_upgrades_erfasst():
    k = _nach_id(os_inventar.rechner_komponenten(_frisch(AUFNAHME)))
    d = k["docker"]
    assert d["herkunft"] == "https://download.docker.com/linux/debian"
    assert d["automatisch"] is False, d
    assert d["zustand"] == "veraltet" and d["soll"].startswith("5:29.10.2"), d
    p = k["os_pakete"]
    assert p["zustand"] == "veraltet"
    namen = {v["name"]: v for v in p["veraltet"]}
    assert {"docker-ce", "docker-ce-cli"} <= set(namen)
    assert namen["docker-ce-cli"]["herkunft"] == "Docker CE" and namen["docker-ce-cli"]["sicherheit"] is False
    a = k["auto_updates"]
    assert a["ist"] == "an" and a["letzter_lauf"] and a["ergebnis"] == "nichts einzuspielen", a
    assert k["neustart"]["ist"] == "nicht_noetig"


def test_debian_security_quelle_wird_erfasst():
    inv = _frisch(AUFNAHME)
    regeln = os_inventar.muster(inv["apt"]["origins"], "trixie")
    qu = os_inventar.quellen(inv["apt"]["policy"])
    sec = next(v for k, v in qu.items() if "debian-security" in k)
    docker = next(v for k, v in qu.items() if "download.docker.com" in k)
    assert os_inventar.erfasst(sec, regeln) is True
    assert os_inventar.erfasst(docker, regeln) is False


def test_sicherheitsupdate_aus_der_simulation():
    sim = ("Inst libssl3t64 [3.5.1-1] (3.5.4-1~deb13u1 Debian-Security:13/stable-security [amd64])\n"
           "Inst tzdata [2025a-4] (2025b-0+deb13u1 Debian:13.8/stable, Debian:13-updates/stable-updates [all])\n"
           "Inst neues-paket (1.0-1 Debian:13.8/stable [amd64])\n")
    v = {p["name"]: p for p in os_inventar.pakete_veraltet(sim)}
    assert set(v) == {"libssl3t64", "tzdata"}, "neu hinzukommende Pakete sind nicht veraltet"
    assert v["libssl3t64"]["sicherheit"] is True and v["libssl3t64"]["herkunft"] == "Debian-Security"
    assert v["tzdata"]["sicherheit"] is False and v["tzdata"]["soll"] == "2025b-0+deb13u1"


def test_nur_sicherheit_erkannt():
    inv = _frisch(AUFNAHME)
    inv["apt"]["origins"] = ('Unattended-Upgrade::Origins-Pattern "";\n'
                             'Unattended-Upgrade::Origins-Pattern:: "origin=Debian,codename=${distro_codename}-security,label=Debian-Security";\n')
    assert _nach_id(os_inventar.rechner_komponenten(inv))["auto_updates"]["ist"] == "nur_sicherheit"


def test_alte_paketlisten_sind_unbekannt_nicht_aktuell():
    inv = copy.deepcopy(AUFNAHME)
    inv["apt"]["listen_stand"] = "2026-12-01T00:00:00Z"
    inv["apt"]["simulation"] = OHNE_ANHEBUNG          # sähe sonst „nichts veraltet“ aus
    p = _nach_id(os_inventar.rechner_komponenten(inv))["os_pakete"]
    assert p["zustand"] == "unbekannt" and "älter als 3 Tage" in p["fehler"], p


OHNE_ANHEBUNG = ("Reading package lists...\nBuilding dependency tree...\nReading state information...\n"
                 "Calculating upgrade...\n0 upgraded, 0 newly installed, 0 to remove and 0 not upgraded.")


def test_lauf_ohne_anhebung_mit_frischen_listen_ist_aktuell():
    inv = _frisch(AUFNAHME)
    inv["apt"]["simulation"] = OHNE_ANHEBUNG
    assert _nach_id(os_inventar.rechner_komponenten(inv))["os_pakete"]["zustand"] == "aktuell"


@pytest.mark.parametrize("inv", [None, {"os": {}, "pakete": {"a": "1"}}])
def test_ohne_aufnahme_alles_unbekannt(inv):
    for e in os_inventar.rechner_komponenten(inv):
        assert e["zustand"] == "unbekannt" and e["fehler"], e


def test_aus_und_neustart_sind_handlungsbedarf():
    inv = _frisch(AUFNAHME)
    inv["zusatz"]["auto_updates"]["timer"] = False
    inv["zusatz"]["neustart"] = {"noetig": True, "pakete": ["linux-image-amd64"], "seit": "2027-01-01"}
    k = _nach_id(os_inventar.rechner_komponenten(inv))
    assert (k["auto_updates"]["ist"], k["auto_updates"]["zustand"]) == ("aus", "veraltet")
    assert (k["neustart"]["ist"], k["neustart"]["zustand"], k["neustart"]["grund"]) == ("noetig", "veraltet", ["linux-image-amd64"])
    assert k["docker"]["automatisch"] is False


# ── Gateway: Soll-Abfrage ────────────────────────────────────────────────────
class _Antwort:
    def __init__(self, json_=None, text="", content=b"", headers=None):
        self._json, self.text, self.content, self.headers = json_, text, content, headers or {}

    def raise_for_status(self):
        pass

    def json(self):
        return self._json


class _Client:
    """Antworten wie die Quellen; `kaputt` = Teil der Adresse, der mit einer Ausnahme scheitert."""
    def __init__(self, kaputt=""):
        self.kaputt = kaputt

    def _pruef(self, url):
        if self.kaputt and self.kaputt in url:
            raise ConnectionError("nicht erreichbar")

    def head(self, url, **kw):
        self._pruef(url)
        return _Antwort(headers={"docker-content-digest": "sha256:" + "ab" * 32})

    def get(self, url, params=None, **kw):
        self._pruef(url)
        if "hub.docker.com" in url:
            return _Antwort({"results": [{"name": "3.11.18-slim-trixie"}, {"name": "3.11.18-slim-bookworm"},
                                         {"name": "3.12.9-slim-trixie"}, {"name": "3.11.17-slim-trixie"}]})
        if "auth.docker.io" in url:
            return _Antwort({"token": "t"})
        if "PowerShell/PowerShell" in url:
            return _Antwort([{"tag_name": "v7.6.11", "prerelease": False}, {"tag_name": "v7.7.0-preview.1", "prerelease": True},
                             {"tag_name": "v7.5.9", "prerelease": False}])
        if "powershellgallery" in url:
            return _Antwort(text="<d:Version>3.11.1</d:Version>")
        if "madison" in url:
            return _Antwort(text=" openssl | 3.5.9-1~deb13u1  | trixie | source\n"
                                 " openssl | 3.5.10-1~deb13u1 | trixie-security | source\n")
        if "latest-releases.yaml" in url:
            return _Antwort(text="-\n  version: 3.22.8\n")
        if "APKINDEX" in url:
            import io
            import tarfile
            buf = io.BytesIO()
            daten = b"P:postfix\nV:3.10.15-r0\n\n"
            with tarfile.open(fileobj=buf, mode="w:gz") as t:
                ti = tarfile.TarInfo("APKINDEX")
                ti.size = len(daten)
                t.addfile(ti, io.BytesIO(daten))
            return _Antwort(content=buf.getvalue())
        if "pypi.org" in url:
            return _Antwort({"releases": {"1.0.0": [{}], "1.9.0": [{}], "2.0.0": [{}], "1.10.0rc1": [{}]}})
        raise AssertionError("unerwartete Adresse " + url)


@pytest.fixture
def daten(tmp_path, monkeypatch):
    import config
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(komponenten, "lock_pakete", lambda pfad=None: {"paket-a": "1.0.0"})
    monkeypatch.setattr(komponenten, "_installiert", lambda name: "1.0.0")
    monkeypatch.setattr(komponenten, "_powershell_ist", lambda: "7.6.2")
    monkeypatch.setattr(komponenten, "_exo_ist", lambda: "3.10.1")
    monkeypatch.setattr(komponenten, "_dpkg_fassung", lambda paket: "3.5.9-1~deb13u1")
    monkeypatch.setattr(komponenten.platform, "python_version", lambda: "3.11.15")
    (tmp_path / "mta").mkdir()
    (tmp_path / "mta" / "status.json").write_text(json.dumps({"alpine": "3.22.2", "postfix_paket": "3.10.15-r0"}))
    return tmp_path


def test_ohne_abfrage_nie_aktuell(daten):
    for e in komponenten.stand()["komponenten"]:
        assert e["zustand"] == "unbekannt", e


def test_abfrage_ergibt_neueste_derselben_linie(daten):
    komponenten.abfragen(_Client())
    d = komponenten.stand()
    k = _nach_id(d["komponenten"])
    assert d["format"] == 1 and d["abgefragt"]
    assert (k["python"]["soll"], k["python"]["zustand"]) == ("3.11.18", "veraltet")       # 3.12 ist eine andere Linie
    assert (k["powershell"]["soll"], k["powershell"]["zustand"]) == ("7.6.11", "veraltet")
    assert (k["exo_modul"]["soll"], k["exo_modul"]["zustand"]) == ("3.11.1", "veraltet")
    assert (k["openssl"]["soll"], k["openssl"]["zustand"]) == ("3.5.10-1~deb13u1", "veraltet")
    assert (k["alpine"]["soll"], k["alpine"]["zustand"]) == ("3.22.8", "veraltet")
    assert (k["postfix"]["ist"], k["postfix"]["zustand"]) == ("3.10.15-r0", "aktuell")
    assert k["basisabbild_digest"]["zustand"] == "veraltet"
    pp = k["python_pakete"]
    assert pp["zustand"] == "veraltet" and pp["veraltet"] == [{"name": "paket-a", "ist": "1.0.0", "soll": "1.9.0"}], pp


def test_eine_gescheiterte_quelle_trifft_nur_ihre_komponente(daten):
    komponenten.abfragen(_Client(kaputt="powershellgallery"))
    k = _nach_id(komponenten.stand()["komponenten"])
    assert k["exo_modul"]["zustand"] == "unbekannt" and "nicht erreichbar" in k["exo_modul"]["fehler"]
    assert k["python"]["zustand"] == "veraltet" and k["postfix"]["zustand"] == "aktuell"


def test_nicht_lesbares_ist_ist_unbekannt(daten, monkeypatch):
    komponenten.abfragen(_Client())
    monkeypatch.setattr(komponenten, "_powershell_ist", lambda: None)
    (daten / "mta" / "status.json").write_text("{}")
    k = _nach_id(komponenten.stand()["komponenten"])
    assert k["powershell"]["zustand"] == "unbekannt" and k["powershell"]["soll"] == "7.6.11"
    assert k["alpine"]["zustand"] == "unbekannt" and "MTA" in k["alpine"]["fehler"]


def test_ist_ausserhalb_der_linie_ist_unbekannt(daten, monkeypatch):
    komponenten.abfragen(_Client())
    monkeypatch.setattr(komponenten.platform, "python_version", lambda: "3.12.16")
    e = _nach_id(komponenten.stand()["komponenten"])["python"]
    assert e["zustand"] == "unbekannt" and "Linie 3.11" in e["fehler"], e


def test_paket_ohne_soll_macht_die_sammlung_unbekannt(daten):
    komponenten.abfragen(_Client(kaputt="pypi.org"))
    pp = _nach_id(komponenten.stand()["komponenten"])["python_pakete"]
    assert pp["zustand"] == "unbekannt" and "1 von 1" in pp["fehler"], pp


def test_neue_hauptversion_exo_ist_kein_soll(daten, monkeypatch):
    c = _Client()
    alt = c.get

    def get(url, params=None, **kw):
        return _Antwort(text="<d:Version>4.0.0</d:Version>") if "powershellgallery" in url else alt(url, params, **kw)
    c.get = get
    komponenten.abfragen(c)
    e = _nach_id(komponenten.stand()["komponenten"])["exo_modul"]
    assert e["zustand"] == "unbekannt" and "4.0.0" in e["fehler"]


def test_faellig_einmal_am_tag(daten):
    assert komponenten.faellig()
    komponenten.abfragen(_Client())
    assert not komponenten.faellig()
    p = daten / komponenten.SOLL_DATEI
    d = json.loads(p.read_text())
    d["abgefragt"] = "2026-12-30T00:00:00Z"
    p.write_text(json.dumps(d))
    assert komponenten.faellig()


def test_lock_wird_gelesen():
    pakete = komponenten.lock_pakete()
    assert len(pakete) >= 20 and "httpx" in pakete and all(re.fullmatch(r"[a-z0-9.\-]+", n) for n in pakete)


def test_aufruf_liefert_das_format(client, daten):
    import config as _cfg
    settings_store.update({"ADMIN_PASSWORD_HASH": ""})
    client.auth = ("admin", _cfg.WEBUI_PASSWORD or "admin")
    r = client.get("/api/system/komponenten")
    assert r.status_code == 200
    d = r.json()
    ids = {e["id"] for e in d["komponenten"]}
    assert {"python", "powershell", "exo_modul", "python_pakete", "openssl", "basisabbild_digest", "alpine", "postfix",
            "os_pakete", "docker", "auto_updates", "neustart"} == ids
    assert all(e["zustand"] in ("aktuell", "veraltet", "unbekannt") for e in d["komponenten"])


def test_takt_im_scheduler_eingehaengt():
    import scheduler
    assert "_komponenten" in scheduler.NUR_NOTBETRIEB_ERLAUBT
    text = (WURZEL / "app" / "scheduler.py").read_text(encoding="utf-8")
    assert "_job('_komponenten', _komponenten)" in text


def test_hinweis_docker_nicht_erfasst_in_der_os_karte():
    zeilen = os_inventar.zusatz_hinweise(_frisch(AUFNAHME))
    assert any(z["ebene"] == "warn" and "Docker-Engine (docker-ce aus https://download.docker.com/linux/debian)" in z["text"]
               for z in zeilen), zeilen
    inv = _frisch(AUFNAHME)
    inv["apt"]["origins"] += '\nUnattended-Upgrade::Origins-Pattern:: "origin=Docker,label=Docker CE";\n'
    assert not any("Docker-Engine" in z["text"] for z in os_inventar.zusatz_hinweise(inv))


def test_os_karte_nennt_den_umfang_der_automatischen_updates():
    text = " ".join(z["text"] for z in os_inventar.zusatz_hinweise(_frisch(AUFNAHME)))
    assert "an, nach den Regeln von unattended-upgrades (ab Werk: Sicherheitsupdates und Punktversionen" in text
    inv = _frisch(AUFNAHME)
    inv["apt"]["origins"] = ('Unattended-Upgrade::Origins-Pattern:: '
                             '"origin=Debian,codename=${distro_codename}-security,label=Debian-Security";\n')
    assert "Automatische Updates des Betriebssystems: an, nur Sicherheitsupdates." in \
        " ".join(z["text"] for z in os_inventar.zusatz_hinweise(inv))


# ── MTA: die neue Meldung hält Postfix nie auf ───────────────────────────────
def _entrypoint():
    return (WURZEL / "mta/entrypoint.sh").read_text(encoding="utf-8")


def test_mta_meldung_erst_nach_dem_start_von_postfix():
    text = _entrypoint()
    start = text.index("postfix start-fg &")
    definition = text.index("status_schreiben() {")
    aufrufe = [m.start() for m in re.finditer(r"\bstatus_schreiben\b(?!\(\))", text) if m.start() != definition]
    assert aufrufe and all(a > start for a in aufrufe), "status_schreiben darf erst nach dem Start von Postfix laufen"
    assert not re.search(r"^set -[a-z]*e", text, re.M), "set -e ließe einen gescheiterten Befehl das Skript beenden"


@pytest.mark.skipif(not __import__("shutil").which("jq"), reason="jq fehlt")
@pytest.mark.parametrize("stubs", ["scheitern", "fehlen"])
def test_mta_meldung_ohne_apk_und_postconf(tmp_path, stubs):
    """apk, postconf und postqueue scheitern oder fehlen: Die Statusdatei entsteht trotzdem, die neuen Felder leer."""
    import subprocess
    text = _entrypoint()
    i = text.index("status_schreiben() {")
    j = text.index("\n}\n", i) + 3
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for name in ("jq", "grep", "date", "wc", "sed", "head", "tail", "mv", "chmod", "cat", "sh"):
        pfad = __import__("shutil").which(name)
        (bin_ / name).symlink_to(pfad)
    if stubs == "scheitern":
        for name in ("apk", "postconf", "postqueue"):
            (bin_ / name).write_text("#!/bin/sh\nexit 1\n")
            (bin_ / name).chmod(0o755)
    skript = tmp_path / "lauf.sh"
    skript.write_text(f'GW="{tmp_path}"\nLOG="{tmp_path}/fehlt.log"\nUID_GW=0\nchown() {{ :; }}\n' + text[i:j]
                      + "status_schreiben\necho fertig\n")
    p = subprocess.run([str(bin_ / "sh"), str(skript)], capture_output=True, text=True, timeout=30,
                       env={"PATH": str(bin_)})
    assert "fertig" in p.stdout, p.stderr
    d = json.loads((tmp_path / "status.json").read_text())
    assert d["alpine"] == "" and d["postfix_paket"] == "" and d["postfix"] == "", d


def _inv():
    return _frisch(AUFNAHME)


def _rk(inv):
    return _nach_id(os_inventar.rechner_komponenten(inv))


def _host():
    import importlib.util
    spec = importlib.util.spec_from_file_location("os_inventar_host_t", WURZEL / "app/os_inventar_host.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ── Simulation: wörtliche Zeilen von Debian 12 (arm64) mit angehängter Klammer ──────────────────────────────────────
ZEILE_SICHERHEIT = "Inst libbrotli1 [1.0.9-2+b6] (1.0.9-2+deb12u1 Debian-Security:12/oldstable-security [arm64]) []"
ZEILE_ERSETZT = ("Inst libfreetype-dev [2.12.1+dfsg-5+deb12u3] (2.12.1+dfsg-5+deb12u4 Debian:12.15/oldstable, "
                 "Debian-Security:12/oldstable-security [arm64]) [libfreetype6-dev:arm64 ]")


ZEILE_ZWEI = ("Inst libpam-modules-bin [1.5.2-6+rpt2+deb12u1] (1.5.2-6+rpt2+deb12u2 Raspberry Pi Foundation:oldstable [arm64]) "
              "[libpam-modules:arm64 on libpam-modules-bin:arm64] [libpam-modules:arm64 ]")


def test_zwei_angehaengte_klammern():
    p = os_inventar.pakete_veraltet(ZEILE_ZWEI)
    assert [(x["name"], x["ist"], x["soll"], x["herkunft"], x["sicherheit"]) for x in p] == [
        ("libpam-modules-bin", "1.5.2-6+rpt2+deb12u1", "1.5.2-6+rpt2+deb12u2", "Raspberry Pi Foundation", False)]
    assert not os_inventar.unerkannte_anhebungen(ZEILE_ZWEI)


def test_anhebung_mit_angehaengter_klammer_wird_erkannt():
    p = os_inventar.pakete_veraltet("Reading package lists...\n" + ZEILE_SICHERHEIT + "\n" + ZEILE_ERSETZT + "\n")
    assert [(x["name"], x["ist"], x["soll"], x["sicherheit"]) for x in p] == [
        ("libbrotli1", "1.0.9-2+b6", "1.0.9-2+deb12u1", True),
        ("libfreetype-dev", "2.12.1+dfsg-5+deb12u3", "2.12.1+dfsg-5+deb12u4", True)]
    assert p[1]["herkunft"] == "Debian"


def test_nur_angehaengte_zeilen_sind_nicht_aktuell():
    inv = _inv()
    inv["apt"]["simulation"] = "Reading package lists...\n" + ZEILE_SICHERHEIT + "\n"
    e = _rk(inv)["os_pakete"]
    assert e["zustand"] == "veraltet" and e["soll"] == 1


def test_unlesbare_anhebung_heisst_unbekannt():
    inv = _inv()
    inv["apt"]["simulation"] = "Reading package lists...\nInst kaputt [1.0] {ganz anderes Format}\n" + ZEILE_SICHERHEIT + "\n"
    e = _rk(inv)["os_pakete"]
    assert e["zustand"] == "unbekannt" and "1 von 2 Anhebungen nicht lesbar" in e["fehler"], e


def test_gescheiterte_simulation_ist_unbekannt_auch_mit_policy():
    inv = _inv()
    assert inv["apt"]["policy"]
    inv["apt"]["simulation"] = ""
    e = _rk(inv)["os_pakete"]
    assert e["zustand"] == "unbekannt" and "apt-get -s" in e["fehler"]


def test_alter_ist_das_juengere_aus_abruf_und_listen():
    jetzt = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    inv = _inv()
    inv["apt"]["listen_stand"] = "2026-07-11T00:00:00Z"          # Release-Datei einer ruhigen Quelle
    inv["apt"]["listen_abruf"] = jetzt                            # täglicher Lauf gelang
    assert _rk(inv)["os_pakete"]["zustand"] in ("aktuell", "veraltet")
    inv["apt"]["listen_abruf"], inv["apt"]["listen_stand"] = "2026-07-11T00:00:00Z", jetzt   # Abruf von Hand
    assert _rk(inv)["os_pakete"]["zustand"] in ("aktuell", "veraltet")
    inv["apt"]["listen_abruf"], inv["apt"]["listen_stand"] = "2026-12-01T00:00:00Z", "2026-11-20T00:00:00Z"
    e = _rk(inv)["os_pakete"]
    assert e["zustand"] == "unbekannt" and "vom 2026-12-01" in e["fehler"]


def test_abruf_nimmt_den_juengeren_stempel(tmp_path, monkeypatch):
    import os
    m = _host()
    a, b = tmp_path / "update-stamp", tmp_path / "update-success-stamp"
    a.write_text(""); os.utime(a, (1767225600, 1767225600))        # 2026-01-01
    monkeypatch.setattr(m, "ABRUF_STEMPEL", (str(a), str(b)))
    monkeypatch.setattr(m, "_lauf", lambda k: "")
    assert m.apt_stand()["listen_abruf"] == "2026-01-01T00:00:00Z"   # nur update-stamp (Debian ab Werk)
    b.write_text(""); os.utime(b, (1769904000, 1769904000))        # 2026-02-01
    assert m.apt_stand()["listen_abruf"] == "2026-02-01T00:00:00Z"


def test_host_befehle_laufen_englisch(monkeypatch):
    import subprocess
    m = _host()
    gesehen = {}

    def lauf(befehl, **kw):
        gesehen.update(kw.get("env") or {})
        return subprocess.CompletedProcess(befehl, 0, "x", "")
    monkeypatch.setattr(m.subprocess, "run", lauf)
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    m._lauf("apt_policy")
    assert gesehen.get("LC_ALL") == "C"


# ── Linie der Pakete: unter 1.0 die Nebenversion; Neueres außerhalb sichtbar, nicht als Fehler ─────────────────────
class _PyPI(_Client):
    FASSUNGEN = {"fast": ["0.139.0", "0.139.2", "0.170.9", "0.171.0rc1"],
                 "krypto": ["50.0.0", "50.0.2", "51.0.1"],
                 "ruhig": ["2.1.0", "2.1.3"]}

    def get(self, url, **kw):
        if "pypi.org" in url:
            name = url.split("/pypi/")[1].split("/")[0]
            return _Antwort({"releases": {f: [{}] for f in self.FASSUNGEN[name]}})
        return super().get(url, **kw)


def test_paketlinie_unter_eins_ist_die_nebenversion(daten, monkeypatch):
    ist = {"fast": "0.139.0", "krypto": "50.0.2", "ruhig": "2.1.3"}
    monkeypatch.setattr(komponenten, "lock_pakete", lambda pfad=None: dict(ist))
    monkeypatch.setattr(komponenten, "_installiert", lambda name: ist[name])
    komponenten.abfragen(_PyPI())
    pp = _nach_id(komponenten.stand()["komponenten"])["python_pakete"]
    assert pp["veraltet"] == [{"name": "fast", "ist": "0.139.0", "soll": "0.139.2"}], pp
    assert pp["neuere_linie"] == [{"name": "fast", "ist": "0.139.0", "neuer": "0.170.9"},
                                  {"name": "krypto", "ist": "50.0.2", "neuer": "51.0.1"}], pp
    assert pp["zustand"] == "veraltet" and not pp["fehler"]


def test_nur_neuere_linie_bleibt_aktuell_mit_angabe(daten, monkeypatch):
    monkeypatch.setattr(komponenten, "lock_pakete", lambda pfad=None: {"krypto": "50.0.2"})
    monkeypatch.setattr(komponenten, "_installiert", lambda name: "50.0.2")
    komponenten.abfragen(_PyPI())
    pp = _nach_id(komponenten.stand()["komponenten"])["python_pakete"]
    assert pp["zustand"] == "aktuell" and pp["neuere_linie"] == [{"name": "krypto", "ist": "50.0.2", "neuer": "51.0.1"}]


def test_bewusst_zurueckgehalten_zaehlt_nicht_als_veraltet(daten, monkeypatch):
    """Ein Paket aus ZURUECKGEHALTEN steht mit Grund in der Anzeige, die Zeile bleibt „aktuell“. Ein anderes veraltetes nicht."""
    ist = {"fast": "0.139.2", "ruhig": "2.1.0"}
    monkeypatch.setattr(komponenten, "ZURUECKGEHALTEN", {"ruhig": "Grund der Zurückhaltung"})
    monkeypatch.setattr(komponenten, "lock_pakete", lambda pfad=None: dict(ist))
    monkeypatch.setattr(komponenten, "_installiert", lambda name: ist[name])
    komponenten.abfragen(_PyPI())
    pp = _nach_id(komponenten.stand()["komponenten"])["python_pakete"]
    assert pp["zustand"] == "aktuell" and pp["veraltet"] == [] and pp["soll"] == pp["ist"] == 2, pp
    assert pp["zurueckgehalten"] == [{"name": "ruhig", "ist": "2.1.0", "soll": "2.1.3", "grund": "Grund der Zurückhaltung"}]
    monkeypatch.setattr(komponenten, "ZURUECKGEHALTEN", {})
    komponenten.abfragen(_PyPI())
    assert _nach_id(komponenten.stand()["komponenten"])["python_pakete"]["zustand"] == "veraltet"


def test_zurueckgehaltene_stehen_im_lock():
    """Ein Eintrag für ein Paket, das es nicht mehr gibt, hielte nichts zurück und bliebe unbemerkt stehen."""
    assert set(komponenten.ZURUECKGEHALTEN) <= set(komponenten.lock_pakete())


def test_anzeige_nennt_neuere_linie():
    text = (WURZEL / "app/webui/templates/_betrieb_aktualisierung.html").read_text(encoding="utf-8")
    assert "e.neuere_linie" in text and "noch nicht übernommen" in text
    assert "e.zurueckgehalten" in text and "bewusst zurückgehalten" in text and "p.grund" in text


# ── Nur mit „Nach Updates sehen“ von selbst nach außen; altes Soll gilt nicht ───────────────────────────────────────
@pytest.mark.parametrize("pruefung, erwartet", [(True, 1), (False, 0), (None, 0)])
def test_takt_nur_mit_update_pruefung(daten, monkeypatch, pruefung, erwartet):
    aufrufe = []
    monkeypatch.setattr(komponenten, "abfragen", lambda client=None: aufrufe.append(1))
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: pruefung if k == "UPDATE_PRUEFUNG" else d)
    komponenten.takt()
    assert len(aufrufe) == erwartet
    assert komponenten.stand()["selbsttaetig"] is (pruefung is True)


def test_knopf_fragt_auch_ohne_update_pruefung(daten, monkeypatch):
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: False if k == "UPDATE_PRUEFUNG" else d)
    komponenten.abfragen(_Client())
    assert komponenten.gespeichert()["abgefragt"]


def test_soll_aelter_als_drei_tage_ist_unbekannt(daten):
    komponenten.abfragen(_Client())
    p = daten / komponenten.SOLL_DATEI
    d = json.loads(p.read_text())
    d["abgefragt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 2 * 24 * 3600))
    p.write_text(json.dumps(d))
    assert _nach_id(komponenten.stand()["komponenten"])["python"]["zustand"] == "veraltet"
    d["abgefragt"] = "2026-12-01T00:00:00Z"
    p.write_text(json.dumps(d))
    for e in komponenten.stand()["komponenten"]:
        if e["klasse"] in ("gateway", "mta"):
            assert e["zustand"] == "unbekannt" and (e["fehler"] == "Soll vom 2026-12-01, älter als 3 Tage"
                                                    or "nicht lesbar" in e["fehler"] or "Im Abbild" in e["fehler"]), e


def test_anzeige_sammelzeilen_und_zustaende():
    text = (WURZEL / "app/webui/templates/_betrieb_aktualisierung.html").read_text(encoding="utf-8")
    assert "' von ' + esc(String(e.ist)) + ' veraltet'" in text and "'0 veraltet'" in text
    assert "neustart: {veraltet: 'nötig', aktuell: 'in Ordnung'}" in text
    assert "auto_updates: {veraltet: 'ausgeschaltet', aktuell: 'in Ordnung'}" in text
    assert "', davon ' + sicher + ' Sicherheitsupdates'" in text
    assert "weil „Nach Updates sehen“ aus ist" in text
    assert "(_KOMP_ZUSTAND_JE[e.id] || {})[e.zustand]" in text and "_KOMP_SAMMEL[e.id] ? _kompSammelIst(e)" in text
    assert "(b.sicherheit ? 1 : 0) - (a.sicherheit ? 1 : 0)" in text      # Sicherheitsupdates zuerst


def test_ziele_in_der_doku():
    doku = (WURZEL / "docs/hintergruende.md").read_text(encoding="utf-8")
    quelle = (WURZEL / "app/komponenten.py").read_text(encoding="utf-8")
    hosts = set(re.findall(r'https://([a-z0-9.-]+)/', quelle))
    assert hosts and all(f"`{h}`" in doku for h in hosts), sorted(h for h in hosts if f"`{h}`" not in doku)


# ── Anzeige ausgeführt (node): die Funktionen der Vorlage mit echten Daten ─────────────────────────────────────────
def _anzeige(daten_js: str) -> dict:
    import shutil
    import subprocess
    if shutil.which("node") is None:
        pytest.skip("node fehlt")
    text = (WURZEL / "app/webui/templates/_betrieb_aktualisierung.html").read_text(encoding="utf-8")
    js = text[text.index("const _KOMP_ZUSTAND = "):text.index("async function _updKomponentenZeigen")]
    vorspann = """
const esc = s => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;');
const escAttr = esc;
const ortsformat = d => d.toISOString();
const el = {};
const document = {getElementById: id => (el[id] = el[id] || {dataset: {}})};
"""
    nachspann = f"""
_kompZeigen({daten_js});
console.log(JSON.stringify({{body: el['upd-komp-body'].innerHTML, stand: el['upd-komp-stand'].textContent}}));
"""
    out = subprocess.run(["node", "-e", vorspann + js + nachspann], capture_output=True, text=True, timeout=30, check=True).stdout
    return json.loads(out)


def test_anzeige_ausgefuehrt(daten):
    d = komponenten.stand()
    d["selbsttaetig"] = False
    d["abgefragt"] = "2027-01-02T01:00:00Z"
    d["komponenten"] = [
        {"id": "os_pakete", "klasse": "rechner", "name": "Pakete", "ist": 1297, "soll": 3, "zustand": "veraltet", "fehler": "",
         "veraltet": [{"name": "zlib", "ist": "1", "soll": "2", "herkunft": "Debian", "sicherheit": False},
                      {"name": "libbrotli1", "ist": "1", "soll": "2", "herkunft": "Debian-Security", "sicherheit": True},
                      {"name": "bash", "ist": "1", "soll": "2", "herkunft": "Debian", "sicherheit": False}]},
        {"id": "neustart", "klasse": "rechner", "name": "Neustart", "ist": "noetig", "soll": None, "zustand": "veraltet"},
        {"id": "auto_updates", "klasse": "rechner", "name": "Auto", "ist": "an", "soll": None, "zustand": "aktuell"}]
    a = _anzeige(json.dumps(d))
    b = a["body"]
    assert "3 von 1297 veraltet" in b and "0 veraltet" in b and ">1297<" not in b
    assert "3 veraltet, davon 1 Sicherheitsupdates" in b
    assert b.index("libbrotli1") < b.index("bash") < b.index("zlib")              # Sicherheitsupdates zuerst
    assert ">nötig<" in b and ">in Ordnung<" in b and ">veraltet<" in b           # veraltet nur bei den Paketen
    assert "nicht von selbst abgefragt" in a["stand"]
    d["selbsttaetig"] = True
    assert "einmal am Tag" in _anzeige(json.dumps(d))["stand"]
