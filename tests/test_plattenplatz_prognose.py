"""Prognose „der Platz reicht noch etwa N Tage“: Warnung auch bei geringer Belegung (plattenplatz.py)."""
import json
from pathlib import Path

import pytest

import plattenplatz

TAG = 86400.0
JETZT = 1_800_000_000.0


def _verlauf(zuwachs_mb_tag: float, tage: int = 7, start_mb: float = 100_000.0, je_tag: int = 4):
    """Künstlicher Verlauf: gleichmäßiger Zuwachs, je_tag Messpunkte pro Tag, jüngster Punkt = JETZT."""
    n = tage * je_tag
    schritt = TAG / je_tag
    return [[JETZT - (n - i) * schritt, start_mb + zuwachs_mb_tag * ((i - n) * schritt) / TAG + zuwachs_mb_tag * tage]
            for i in range(n + 1)]


def _m(frei_mb, gesamt_mb=30_000.0):
    used = gesamt_mb - frei_mb
    return {"total_mb": gesamt_mb, "used_mb": used, "free_mb": frei_mb,
            "pct": round(used / gesamt_mb * 100, 1), "pfad": "/app/data"}


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    import config
    import notification
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    gesendet = []

    def warnung(m, pr=None, posten=None):
        gesendet.append(("belegung", pr))
        return True

    def prog(m, pr, posten=None):
        gesendet.append(("prognose", pr["tage"], posten))
        return True

    def prog_ent(m, pr):
        gesendet.append(("prognose-entwarnung", pr and pr["tage"]))
        return True
    monkeypatch.setattr(notification, "send_plattenplatz_warnung", warnung)
    monkeypatch.setattr(notification, "send_plattenplatz_prognose", prog)
    monkeypatch.setattr(notification, "send_plattenplatz_prognose_entwarnung", prog_ent)
    monkeypatch.setattr(notification, "send_plattenplatz_entwarnung", lambda m: True)
    return gesendet


def test_prognose_rechnet_frei_durch_zuwachs():
    pr = plattenplatz.prognose(_m(10_000.0), _verlauf(1_000.0), JETZT)      # 1.000 MB/Tag, 10.000 MB frei
    assert pr is not None and pr["zuwachs_mb_tag"] == pytest.approx(1_000.0, rel=0.01)
    assert pr["tage"] == pytest.approx(10.0, rel=0.02)


@pytest.mark.parametrize("zuwachs,frei,warnt", [
    (1_000.0, 13_000.0, True),     # 13 Tage
    (1_000.0, 15_000.0, False),    # 15 Tage
    (2_000.0, 24_000.0, True),     # 12 Tage bei nur 20 % Belegung
    (50.0, 24_000.0, False),       # 480 Tage
])
def test_warnung_unter_14_tagen_auch_bei_niedriger_belegung(umgebung, zuwachs, frei, warnt):
    m = _m(frei)
    assert m["pct"] < plattenplatz.KRIT_PCT              # die Belegung selbst ist nie der Auslöser
    erg = plattenplatz.pruefen(m, heute="2026-01-02", punkte=_verlauf(zuwachs), jetzt=JETZT)
    assert (erg == "prognose-warnung") is warnt, (erg, plattenplatz.prognose(m, _verlauf(zuwachs), JETZT))


def test_wenig_daten_oder_zu_kurze_spanne_sagen_nichts(umgebung):
    m = _m(5_000.0)
    assert plattenplatz.prognose(m, _verlauf(1_000.0, tage=1), JETZT) is None          # 24 h
    assert plattenplatz.prognose(m, _verlauf(1_000.0)[-3:], JETZT) is None             # 3 Punkte
    assert plattenplatz.pruefen(m, heute="2026-01-02", punkte=[], jetzt=JETZT) == ""


def test_schrumpfender_oder_gleichbleibender_verlauf_warnt_nie(umgebung):
    m = _m(20_000.0)
    assert plattenplatz.prognose(m, _verlauf(0.0), JETZT) is None
    assert plattenplatz.prognose(m, _verlauf(-500.0), JETZT) is None
    assert plattenplatz.pruefen(m, heute="2026-01-02", punkte=_verlauf(-500.0), jetzt=JETZT) == ""


def test_ein_einzelner_ausreisser_kippt_die_prognose_nicht(umgebung):
    """Ein Backup, das genau zur Messung 20 GB belegt, darf den Zuwachs nicht auf das Vierfache heben:
    Anfang-Ende-Rechnung gäbe etwa 2.900 MB je Tag, die Ausgleichsgerade etwa 650."""
    punkte = _verlauf(50.0)
    punkte[-1][1] += 20_000.0
    pr = plattenplatz.prognose(_m(100_000.0, 500_000.0), punkte, JETZT)
    assert pr is not None and pr["zuwachs_mb_tag"] < 1_000, pr


def test_einmal_pro_tag_und_entwarnung_mit_hysterese(umgebung):
    gesendet = umgebung
    kritisch = _verlauf(1_000.0)
    m = _m(10_000.0)
    assert plattenplatz.pruefen(m, "2026-01-02", kritisch, JETZT) == "prognose-warnung"
    assert plattenplatz.pruefen(m, "2026-01-02", kritisch, JETZT) == ""               # selber Tag
    assert plattenplatz.pruefen(m, "2026-01-03", kritisch, JETZT) == "prognose-warnung"
    # 17 Tage: zwischen 14 und 21 — keine Entwarnung, keine Warnung
    assert plattenplatz.pruefen(_m(17_000.0), "2026-01-04", kritisch, JETZT) == ""
    # 25 Tage: Entwarnung, nur einmal
    assert plattenplatz.pruefen(_m(25_000.0), "2026-01-05", kritisch, JETZT) == "prognose-entwarnung"
    assert plattenplatz.pruefen(_m(25_000.0), "2026-01-06", kritisch, JETZT) == ""
    assert [g[0] for g in gesendet] == ["prognose", "prognose", "prognose-entwarnung"]


def test_hoher_fuellstand_nutzt_die_belegungsmeldung_und_nennt_die_prognose(umgebung):
    gesendet = umgebung
    m = {**_m(3_000.0), "pct": 91.0}
    assert plattenplatz.pruefen(m, "2026-01-02", _verlauf(3_000.0), JETZT) == "warnung"
    assert gesendet[0][0] == "belegung" and gesendet[0][1] is not None


def test_zustaende_stoeren_sich_nicht(umgebung):
    """Belegungs- und Prognose-Zustand liegen in derselben Datei und überschreiben sich nicht."""
    plattenplatz.pruefen({**_m(10_000.0), "pct": 95.0}, "2026-01-02", _verlauf(1_000.0), JETZT)
    plattenplatz.pruefen({**_m(10_000.0), "pct": 88.0}, "2026-01-03", _verlauf(1_000.0), JETZT)   # 85–90 %: Hysterese
    z = plattenplatz._zustand()
    assert z.get("aktiv") is True and z.get("prog_aktiv") is True


def test_messpunkte_hoechstens_alle_6_stunden_und_14_tage_lang(umgebung):
    m = _m(10_000.0)
    assert plattenplatz.verlauf_aufnehmen(m, JETZT) is True
    assert plattenplatz.verlauf_aufnehmen(m, JETZT + 3600) is False
    assert plattenplatz.verlauf_aufnehmen(m, JETZT + 7 * 3600) is True
    assert plattenplatz.verlauf_aufnehmen(m, JETZT + 16 * TAG) is True
    punkte = plattenplatz.verlauf_lesen()["punkte"]
    assert all(p[0] >= JETZT + 16 * TAG - 14 * TAG for p in punkte) and len(punkte) == 1


def test_aufschluesselung_misst_verzeichnisse_und_nennt_den_regler(umgebung, tmp_path):
    (tmp_path / "notbetrieb" / "mime").mkdir(parents=True)
    (tmp_path / "notbetrieb" / "mime" / "a.eml").write_bytes(b"x" * 3 * 1024 * 1024)
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "gw.log").write_bytes(b"x" * 1024 * 1024)
    (tmp_path / "kleinkram.txt").write_bytes(b"x" * 100)
    erg = plattenplatz.ordner_merken(JETZT)
    assert erg["vollstaendig"] is True and erg["eintraege"]["notbetrieb"] == 3.0
    posten = plattenplatz.groesste_posten()
    assert [p["name"] for p in posten] == ["notbetrieb", "logs"]          # unter 1 MB wird weggelassen
    assert "Notbetrieb" in posten[0]["hebel"] and "Log-Aufbewahrung" in posten[1]["hebel"]


def test_aufschluesselung_bricht_nach_der_zeitgrenze_ab_und_sagt_es(tmp_path):
    for i in range(5):
        (tmp_path / f"d{i}").mkdir()
        (tmp_path / f"d{i}" / "f").write_bytes(b"x")
    erg = plattenplatz.ordner_messen(tmp_path, zeitgrenze_s=-1)
    assert erg["vollstaendig"] is False


def test_symbolische_verknuepfungen_werden_nicht_gefolgt(tmp_path):
    aussen = tmp_path / "aussen"
    aussen.mkdir()
    (aussen / "gross").write_bytes(b"x" * 2 * 1024 * 1024)
    daten = tmp_path / "daten"
    daten.mkdir()
    (daten / "link").symlink_to(aussen)
    assert plattenplatz.ordner_messen(daten)["eintraege"] == {}


def test_stand_fuer_band_liefert_grund_prognose_posten(umgebung, tmp_path):
    (tmp_path / "notbetrieb").mkdir()
    (tmp_path / "notbetrieb" / "a").write_bytes(b"x" * 2 * 1024 * 1024)
    plattenplatz.ordner_merken(JETZT)
    assert plattenplatz.stand(_m(10_000.0)) is None
    (tmp_path / "plattenplatz_verlauf.json").write_text(json.dumps(
        {**plattenplatz.verlauf_lesen(), "punkte": _verlauf(1_000.0)}))
    st = plattenplatz.stand(_m(10_000.0), JETZT)
    assert st["grund"] == "prognose" and st["posten"][0]["name"] == "notbetrieb"
    assert plattenplatz.stand({**_m(10_000.0), "pct": 95.0}, JETZT)["grund"] == "belegung"


def test_scheduler_nimmt_messpunkt_und_aufschluesselung(monkeypatch, tmp_path):
    import config
    import scheduler
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(plattenplatz, "messen", lambda pfad=None: _m(300_000.0))
    scheduler._plattenplatz()
    d = plattenplatz.verlauf_lesen()
    assert len(d["punkte"]) == 1 and "ordner" in d


def test_python_311_vertraegliche_schreibweise():
    """Das Docker-Image läuft mit Python 3.11: keine gleichartigen Anführungszeichen in f-String-Ausdrücken."""
    import re
    wurzel = Path(__file__).resolve().parents[1] / "app"
    for datei in ("plattenplatz.py", "notification.py"):
        for n, zeile in enumerate((wurzel / datei).read_text("utf-8").splitlines(), 1):
            assert not re.search(r"""f"[^"]*\{[^}"]*"[^"]*"[^}]*\}""", zeile), f"{datei}:{n}: {zeile.strip()[:80]}"
            assert not re.search(r"""f'[^']*\{[^}']*'[^']*'[^}]*\}""", zeile), f"{datei}:{n}: {zeile.strip()[:80]}"


def test_mails_nennen_prognose_posten_und_beide_hebel(monkeypatch):
    import notification
    gesendet = []
    monkeypatch.setattr(notification, "_get_notify_to", lambda: ["verwaltung@firma.example"])
    monkeypatch.setattr(notification, "_graph_send", lambda an, betreff, html: gesendet.append((betreff, html)) or True)
    pr = {"tage": 9.6, "zuwachs_mb_tag": 950.0, "punkte": 20, "spanne_h": 150}
    posten = [{"name": "notbetrieb", "mb": 5000.0, "hebel": plattenplatz.HEBEL["notbetrieb"]},
              {"name": "logs", "mb": 800.0, "hebel": plattenplatz.HEBEL["logs"]}]
    assert notification.send_plattenplatz_prognose(_m(9_000.0), pr, posten) is True
    assert notification.send_plattenplatz_warnung({**_m(1_000.0), "pct": 96.7}, pr, posten) is True
    for betreff, html in gesendet:
        assert "notbetrieb" in html and "Mail (Tage zurück)" in html           # Regler am Posten
        assert "Log-Aufbewahrung (Tage)" in html                               # zweiter Posten
        assert "Platte vergrößern" in html and "Speicherplatz" in html         # Hebel Plattenvergrößerung
        assert "reicht noch etwa 10 Tage" in html and "950" in html
    assert "10 Tage" in gesendet[0][0]


def test_jeder_hebel_nennt_nur_regler_die_es_in_der_oberflaeche_gibt():
    """Die Beschriftungen in HEBEL müssen in den Vorlagen stehen — sonst schickte die Mail zu einem Regler,
    den es nicht gibt."""
    wurzel = Path(__file__).resolve().parents[1] / "app" / "webui" / "templates"
    quellen = {n: (wurzel / n).read_text("utf-8") for n in ("advanced.html", "settings_smime.html", "notbetrieb.html")}
    erwartet = {"Log-Aufbewahrung (Tage)": "advanced.html", "Krypto/Fehler-Aufbewahrung (Tage)": "advanced.html",
                "Aufbewahrung (Tage)": "settings_smime.html", "Mail (Tage zurück)": "notbetrieb.html"}
    for text, datei in erwartet.items():
        assert text in quellen[datei], (text, datei)
        assert any(text in h for h in plattenplatz.HEBEL.values()), text
