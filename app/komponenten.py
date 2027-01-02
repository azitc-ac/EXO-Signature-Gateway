"""Ist/Soll der Komponenten: was im laufenden Abbild steckt gegen die neueste Fassung derselben Linie.

Format (Änderungen nur abwärtsverträglich, Leser außerhalb des Gateways verlassen sich darauf):
    {"format": 1, "abgefragt": "<UTC Z>"|null, "komponenten": [{id, klasse, name, linie, ist, soll, zustand, quelle,
     fehler, …}]}
zustand: aktuell | veraltet | unbekannt. Was nicht abgefragt oder nicht lesbar ist, heißt „unbekannt“, nie „aktuell“.

Ist: Python, PowerShell, Exchange-Modul, Python-Pakete und OpenSSL liest das Gateway im eigenen Abbild; Alpine und
Postfix meldet der MTA-Container in data/mta/status.json; die Basis-Digests stehen in den Dockerfiles (abbild_pins.py,
gegen die Dockerfiles geprüft in tests/test_komponenten.py). Die Klasse „rechner“ kommt aus dem Inventar des
Update-Dienstes (os_inventar.rechner_komponenten).

Soll: höchstens einmal am Tag abgefragt (Takt im Scheduler), gespeichert in data/.komponenten-soll.json. Die Adressen
stehen hier fest; nichts davon kommt von außen.
"""
from __future__ import annotations

import glob
import json
import logging
import os
import platform
import re
import subprocess
import tarfile
import io
import time
from functools import lru_cache
from pathlib import Path

import abbild_pins
import config
import os_inventar
from secure_io import write_secret_json

log = logging.getLogger(__name__)

FORMAT = 1
SOLL_DATEI = ".komponenten-soll.json"
ABFRAGE_ALTER_MAX_S = 24 * 3600
# Älter als das, und das gespeicherte Soll sagt nichts mehr: „unbekannt“ mit Datum (wie bei den Paketlisten des Hosts).
SOLL_GILT_S = 3 * 24 * 3600
ZEITLIMIT_S = 20
LOCK_DATEI = Path(__file__).resolve().parent / "requirements.lock"
EXO_MODULE = "/usr/local/share/powershell/Modules/ExchangeOnlineManagement"
DPKG_STATUS = "/var/lib/dpkg/status"

# Linie = die Fassungen, die ohne größeren Sprung in Frage kommen.
PYTHON_LINIE = abbild_pins.PYTHON_LINIE               # "3.11"
POWERSHELL_LINIE = "7.6"
EXO_LINIE = "3"
ALPINE_LINIE = abbild_pins.ALPINE_LINIE               # "3.22"
DEBIAN_CODENAME = abbild_pins.DEBIAN_CODENAME         # "trixie"

QUELLEN = {
    "python": f"Docker Hub python:{PYTHON_LINIE}.x-slim-{DEBIAN_CODENAME}",
    "basisabbild_digest": f"Docker Hub {abbild_pins.BASIS_TAG}",
    "powershell": "GitHub PowerShell/PowerShell (Releases)",
    "exo_modul": "PowerShell Gallery ExchangeOnlineManagement",
    "python_pakete": "PyPI",
    "openssl": f"Debian {DEBIAN_CODENAME} und {DEBIAN_CODENAME}-security",
    "alpine": f"Alpine Linux v{ALPINE_LINIE}",
    "postfix": f"Alpine Linux v{ALPINE_LINIE}/main",
}


# ── Versionen ───────────────────────────────────────────────────────────────
def _zahlen(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def _in_linie(v: str, linie: str) -> bool:
    return bool(v) and (v == linie or v.startswith(linie + "."))


def _neueste(fassungen, linie: str) -> str | None:
    passend = [f for f in fassungen if re.fullmatch(r"\d+(\.\d+)*", f) and _in_linie(f, linie)]
    return max(passend, key=_zahlen) if passend else None


def _vergleich(ist: str, soll: str, art: str = "punkt") -> int:
    if art == "debian":
        return os_inventar.version_vergleich(ist, soll)
    if art == "alpine":                                     # 3.10.15-r0: erst Fassung, dann Bau
        a, _, ra = ist.partition("-r")
        b, _, rb = soll.partition("-r")
        c = (_zahlen(a) > _zahlen(b)) - (_zahlen(a) < _zahlen(b))
        return c or ((int(ra or 0) > int(rb or 0)) - (int(ra or 0) < int(rb or 0)))
    return (_zahlen(ist) > _zahlen(soll)) - (_zahlen(ist) < _zahlen(soll))


# ── Ist ─────────────────────────────────────────────────────────────────────
@lru_cache(maxsize=1)
def _powershell_ist() -> str | None:
    try:
        r = subprocess.run(["pwsh", "--version"], capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.fullmatch(r"PowerShell (\d+\.\d+\.\d+)", r.stdout.strip())     # „PowerShell 7.6.2“
    return m.group(1) if r.returncode == 0 and m else None


def _exo_ist(ordner: str = EXO_MODULE) -> str | None:
    fassungen = [os.path.basename(p) for p in glob.glob(os.path.join(ordner, "*")) if os.path.isdir(p)]
    fassungen = [f for f in fassungen if re.fullmatch(r"\d+(\.\d+)+", f)]
    return max(fassungen, key=_zahlen) if fassungen else None


def _dpkg_fassung(paket: str, status: str = DPKG_STATUS) -> str | None:
    try:
        text = Path(status).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for block in text.split("\n\n"):
        if re.search(rf"^Package: {re.escape(paket)}$", block, re.M) and re.search(r"^Status: .* installed$", block, re.M):
            m = re.search(r"^Version: (\S+)$", block, re.M)
            return m.group(1) if m else None
    return None


# Python-Pakete, die bewusst auf ihrer Fassung bleiben, mit dem Grund. Die Anzeige zählt sie nicht als veraltet, nennt sie aber
# samt Grund. Wer hier etwas einträgt, nimmt es wieder heraus, sobald der Grund entfällt.
ZURUECKGEHALTEN = {
    "webauthn": "3.1.0 stellt ES384 an die erste Stelle der Verfahren und prüft Bestätigungen strenger. Das wird erst nach "
                "einem Test der Anmeldung mit Passkey übernommen.",
}


def lock_pakete(pfad: Path = LOCK_DATEI) -> dict[str, str]:
    """requirements.lock → {name: fassung} (Kleinschreibung, - statt _)."""
    aus = {}
    try:
        text = pfad.read_text(encoding="utf-8")
    except OSError:
        return aus
    for zeile in text.splitlines():
        m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;\\]+)", zeile.strip())
        if m:
            aus[m.group(1).lower().replace("_", "-")] = m.group(2)
    return aus


def _installiert(name: str) -> str | None:
    from importlib import metadata
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def _mta_status() -> dict:
    try:
        d = json.loads((Path(config.DATA_DIR) / "mta" / "status.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


# ── Soll (Abfrage) ──────────────────────────────────────────────────────────
def _client():
    import httpx
    # Keine Weiterleitungen: Die Quellen antworten direkt; eine Weiterleitung wäre eine unerwartete Gegenstelle.
    return httpx.Client(timeout=ZEITLIMIT_S, headers={"User-Agent": "exo-signature-gateway"})


def _soll_python(c) -> str | None:
    r = c.get("https://hub.docker.com/v2/repositories/library/python/tags",
              params={"name": f"{PYTHON_LINIE}.", "page_size": 100, "ordering": "last_updated"})
    r.raise_for_status()
    muster = re.compile(rf"^({re.escape(PYTHON_LINIE)}\.\d+)-slim-{DEBIAN_CODENAME}$")
    return _neueste([m.group(1) for t in r.json().get("results", []) if (m := muster.match(t.get("name", "")))],
                    PYTHON_LINIE)


def _soll_digest(c, repo: str, tag: str) -> str | None:
    t = c.get("https://auth.docker.io/token", params={"service": "registry.docker.io", "scope": f"repository:{repo}:pull"})
    t.raise_for_status()
    r = c.head(f"https://registry-1.docker.io/v2/{repo}/manifests/{tag}",
               headers={"Authorization": "Bearer " + t.json()["token"],
                        "Accept": "application/vnd.oci.image.index.v1+json, "
                                  "application/vnd.docker.distribution.manifest.list.v2+json"})
    r.raise_for_status()
    return r.headers.get("docker-content-digest")


def _soll_powershell(c) -> str | None:
    r = c.get("https://api.github.com/repos/PowerShell/PowerShell/releases", params={"per_page": 100})
    r.raise_for_status()
    return _neueste([x["tag_name"][1:] for x in r.json() if not x.get("prerelease") and not x.get("draft")
                     and str(x.get("tag_name", "")).startswith("v")], POWERSHELL_LINIE)


def _soll_exo(c) -> str | None:
    r = c.get("https://www.powershellgallery.com/api/v2/FindPackagesById()",
              params={"id": "'ExchangeOnlineManagement'", "$filter": "IsLatestVersion eq true"})
    r.raise_for_status()
    fassungen = re.findall(r"<d:Version>([^<]+)</d:Version>", r.text)
    neu = _neueste(fassungen, EXO_LINIE)
    if neu is None and fassungen:
        raise ValueError(f"Neueste Fassung {fassungen[0]} gehört nicht zur Linie {EXO_LINIE}.x")
    return neu


def paket_linie(fassung: str) -> tuple:
    """Linie eines Pakets: ab 1.0 die Hauptversion, darunter die Nebenversion (0.x ändert dort, was anderswo 1 → 2 ist)."""
    from packaging.version import Version
    v = Version(fassung)
    return (v.major,) if v.major >= 1 else (0, v.minor)


def _soll_paket(c, name: str, ist: str) -> tuple[str | None, str | None]:
    """(neueste Fassung derselben Linie, neueste überhaupt, falls sie darüber liegt)."""
    from packaging.version import InvalidVersion, Version
    r = c.get(f"https://pypi.org/pypi/{name}/json")
    r.raise_for_status()
    linie = paket_linie(ist)
    kandidaten, alle = [], []
    for f, dateien in r.json().get("releases", {}).items():
        try:
            v = Version(f)
        except InvalidVersion:
            continue
        if v.is_prerelease or v.is_devrelease or not dateien or all(d.get("yanked") for d in dateien):
            continue
        alle.append(v)
        if paket_linie(str(v)) == linie:
            kandidaten.append(v)
    soll = max(kandidaten) if kandidaten else None
    neuer = max(alle) if alle else None
    return (str(soll) if soll else None), (str(neuer) if neuer and (soll is None or neuer > soll) else None)


def _soll_openssl(c) -> str | None:
    r = c.get("https://qa.debian.org/madison.php",
              params={"package": "openssl", "s": f"{DEBIAN_CODENAME},{DEBIAN_CODENAME}-security", "text": "on"})
    r.raise_for_status()
    fassungen = [z.split("|")[1].strip() for z in r.text.splitlines() if z.count("|") >= 3]
    if not fassungen:
        return None
    neu = fassungen[0]
    for f in fassungen[1:]:
        if os_inventar.version_vergleich(f, neu) > 0:
            neu = f
    return neu


def _soll_alpine(c) -> str | None:
    r = c.get(f"https://dl-cdn.alpinelinux.org/alpine/v{ALPINE_LINIE}/releases/x86_64/latest-releases.yaml")
    r.raise_for_status()
    return _neueste(re.findall(r"^\s*version:\s*(\S+)\s*$", r.text, re.M), ALPINE_LINIE)


def _soll_postfix(c) -> str | None:
    r = c.get(f"https://dl-cdn.alpinelinux.org/alpine/v{ALPINE_LINIE}/main/x86_64/APKINDEX.tar.gz")
    r.raise_for_status()
    with tarfile.open(fileobj=io.BytesIO(r.content), mode="r:gz") as t:
        index = t.extractfile("APKINDEX").read().decode("utf-8", errors="replace")
    m = re.search(r"^P:postfix\nV:(\S+)$", index, re.M)
    return m.group(1) if m else None


def _jetzt() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def abfragen(client=None) -> dict:
    """Alle Soll-Werte neu holen und speichern. Jede Quelle für sich: Eine gescheiterte Abfrage ergibt für ihre
    Komponente einen Fehlertext, die übrigen bleiben gültig."""
    werte, pakete = {}, {}
    c = client or _client()
    try:
        def versuch(id_, fn, *a):
            try:
                werte[id_] = {"soll": fn(c, *a), "fehler": ""}
            except Exception as exc:                                     # noqa: BLE001 – jede Quelle für sich
                werte[id_] = {"soll": None, "fehler": f"Abfrage gescheitert: {type(exc).__name__}: {exc}"[:300]}
        versuch("python", _soll_python)
        versuch("basisabbild_digest", _soll_digest, "library/python", abbild_pins.BASIS_TAG.split(":", 1)[1])
        versuch("powershell", _soll_powershell)
        versuch("exo_modul", _soll_exo)
        versuch("openssl", _soll_openssl)
        versuch("alpine", _soll_alpine)
        versuch("postfix", _soll_postfix)
        fehlgeschlagen = 0
        for name, fassung in sorted(lock_pakete().items()):
            try:
                soll_p, neuer = _soll_paket(c, name, _installiert(name) or fassung)
                pakete[name] = {"soll": soll_p, "neuer": neuer, "fehler": ""}
            except Exception as exc:                                     # noqa: BLE001
                fehlgeschlagen += 1
                pakete[name] = {"soll": None, "fehler": f"{type(exc).__name__}: {exc}"[:200]}
        werte["python_pakete"] = {"soll": None, "fehler": f"{fehlgeschlagen} Pakete nicht abfragbar" if fehlgeschlagen else ""}
    finally:
        if client is None:
            c.close()
    stand = {"format": FORMAT, "abgefragt": _jetzt(), "werte": werte, "pakete": pakete}
    write_secret_json(Path(config.DATA_DIR) / SOLL_DATEI, stand)
    log.info("Soll-Stand der Komponenten abgefragt: %s",
             ", ".join(f"{k}={v['soll'] or 'unbekannt'}" for k, v in werte.items() if k != "python_pakete"))
    return stand


def gespeichert() -> dict | None:
    try:
        d = json.loads((Path(config.DATA_DIR) / SOLL_DATEI).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and d.get("format") == FORMAT and isinstance(d.get("werte"), dict) else None


def _alter_s(d: dict | None) -> float | None:
    """Sekunden seit der gespeicherten Abfrage; None ohne lesbares Datum."""
    import calendar
    try:
        return time.time() - calendar.timegm(time.strptime(d["abgefragt"], "%Y-%m-%dT%H:%M:%SZ"))
    except (KeyError, TypeError, ValueError):
        return None


def faellig() -> bool:
    alter = _alter_s(gespeichert())
    return alter is None or alter > ABFRAGE_ALTER_MAX_S


def selbsttaetig() -> bool:
    """Von selbst nach außen nur, wenn „Nach Updates sehen“ (UPDATE_PRUEFUNG) an ist — dieselbe Zusage wie update_stand."""
    import settings_store
    return settings_store.get("UPDATE_PRUEFUNG") is True


def takt() -> None:
    """Scheduler: höchstens einmal am Tag, und nur mit UPDATE_PRUEFUNG. Der Knopf fragt unabhängig davon."""
    if selbsttaetig() and faellig():
        abfragen()


# ── Zusammenbau ─────────────────────────────────────────────────────────────
def _eintrag(id_, klasse, name, linie, ist, soll_wert, art="punkt", fehler_ist="", **mehr) -> dict:
    soll, fehler = (soll_wert or {}).get("soll"), (soll_wert or {}).get("fehler", "")
    if soll_wert is None:
        fehler = "Noch nicht abgefragt"
    if ist is None:
        zustand, fehler = "unbekannt", fehler_ist or "Im Abbild nicht lesbar"
    elif art == "punkt" and linie and not _in_linie(str(ist), linie):
        # Das Abbild hat die Linie gewechselt, die Abfrage nicht: Der Vergleich sagte nichts.
        zustand, fehler = "unbekannt", f"Ist {ist} gehört nicht zur Linie {linie}"
    elif soll is None:
        zustand = "unbekannt"
        fehler = fehler or "Keine Fassung dieser Linie gefunden"
    elif art == "digest":
        zustand = "aktuell" if ist == soll else "veraltet"
    else:
        zustand = "veraltet" if _vergleich(ist, soll, art) < 0 else "aktuell"
    e = {"id": id_, "klasse": klasse, "name": name, "linie": linie, "ist": ist, "soll": soll, "zustand": zustand,
         "quelle": QUELLEN.get(id_, ""), "fehler": fehler if zustand == "unbekannt" else ""}
    e.update(mehr)
    return e


def gateway_komponenten(soll: dict | None) -> list[dict]:
    w = (soll or {}).get("werte", {})
    pw = (soll or {}).get("pakete", {})
    mta = _mta_status()
    aus = [
        _eintrag("python", "gateway", "Python", PYTHON_LINIE, platform.python_version(), w.get("python")),
        _eintrag("powershell", "gateway", "PowerShell", POWERSHELL_LINIE, _powershell_ist(), w.get("powershell")),
        _eintrag("exo_modul", "gateway", "ExchangeOnlineManagement", EXO_LINIE, _exo_ist(), w.get("exo_modul")),
        _eintrag("openssl", "gateway", "OpenSSL (Debian-Paket)", DEBIAN_CODENAME, _dpkg_fassung("openssl"),
                 w.get("openssl"), art="debian"),
        _eintrag("basisabbild_digest", "gateway", "Basisabbild " + abbild_pins.BASIS_TAG, abbild_pins.BASIS_TAG,
                 abbild_pins.BASIS_DIGEST, w.get("basisabbild_digest"), art="digest"),
    ]
    # Python-Pakete: Sammelzeile
    veraltet, unbekannt, aktuell, neuere_linie, zurueck = [], 0, 0, [], []
    for name, fassung in sorted(lock_pakete().items()):
        ist = _installiert(name) or None
        s = pw.get(name, {}).get("soll") if soll else None
        if ist and soll and pw.get(name, {}).get("neuer"):
            # Nicht übernommen, weil außerhalb der Linie: kein Fehler, aber sichtbar.
            neuere_linie.append({"name": name, "ist": ist, "neuer": pw[name]["neuer"]})
        if ist is None or s is None:
            unbekannt += 1
        elif _vergleich(ist, s) < 0 and name in ZURUECKGEHALTEN:
            zurueck.append({"name": name, "ist": ist, "soll": s, "grund": ZURUECKGEHALTEN[name]})
            aktuell += 1
        elif _vergleich(ist, s) < 0:
            veraltet.append({"name": name, "ist": ist, "soll": s})
        else:
            aktuell += 1
    gesamt = aktuell + len(veraltet) + unbekannt
    if soll is None:
        zustand, fehler = "unbekannt", "Noch nicht abgefragt"
    elif unbekannt:
        zustand, fehler = "unbekannt", f"{unbekannt} von {gesamt} Paketen ohne Soll (Abfrage gescheitert oder nicht installiert)"
    else:
        zustand, fehler = ("veraltet" if veraltet else "aktuell"), ""
    if veraltet and zustand == "unbekannt":
        zustand = "veraltet"            # ein veraltetes Paket ist sicher; die unbekannten stehen im Fehlertext
    aus.append({"id": "python_pakete", "klasse": "gateway", "name": "Python-Pakete",
                "linie": "gleiche Hauptversion, unter 1.0 gleiche Nebenversion",
                "ist": gesamt, "soll": aktuell, "zustand": zustand, "quelle": QUELLEN["python_pakete"],
                "fehler": fehler, "veraltet": veraltet, "neuere_linie": neuere_linie,
                "zurueckgehalten": zurueck})
    fehlt = "Der MTA-Container meldet keine Fassung (Container alt oder nicht gestartet)"
    aus.append(_eintrag("alpine", "mta", "Alpine Linux (MTA)", ALPINE_LINIE, mta.get("alpine") or None, w.get("alpine"),
                        fehler_ist=fehlt))
    aus.append(_eintrag("postfix", "mta", "Postfix (MTA)", ALPINE_LINIE, mta.get("postfix_paket") or None,
                        w.get("postfix"), art="alpine", fehler_ist=fehlt))
    alter = _alter_s(soll) if soll else None
    if soll and (alter is None or alter > SOLL_GILT_S):
        grund = (f"Soll vom {str(soll.get('abgefragt', ''))[:10]}, älter als 3 Tage" if alter is not None
                 else "Soll ohne Datum")
        for e in aus:
            if e["zustand"] != "unbekannt" or not e.get("fehler"):
                e["zustand"], e["fehler"] = "unbekannt", grund
    return aus


def stand() -> dict:
    """Die Antwort von GET /api/system/komponenten."""
    soll = gespeichert()
    inv = os_inventar.inventar_lesen(Path(config.DATA_DIR))
    return {"format": FORMAT, "abgefragt": (soll or {}).get("abgefragt"), "selbsttaetig": selbsttaetig(),
            "komponenten": gateway_komponenten(soll) + os_inventar.rechner_komponenten(inv)}
