"""Register Gateway → Relay (tools/relay_register.py).

Jede Gegenprobe baut einen Fehler absichtlich ein — ein nicht eingeordnetes
Modul, einen veralteten Eintrag, ein abgelaufenes `bis` — und verlangt Rot.
"""
import datetime as dt
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "tools"))

import driftcheck  # noqa: E402
import relay_register as rr  # noqa: E402

HEUTE = dt.date.today()
FRIST = HEUTE + dt.timedelta(days=30)


def _baeume(tmp_path, module: dict[str, str], register: str | None,
            relay_dateien=(), compose: str = ""):
    gw = tmp_path / "gw"
    (gw / "app").mkdir(parents=True)
    for name, inhalt in module.items():
        (gw / "app" / name).parent.mkdir(parents=True, exist_ok=True)
        (gw / "app" / name).write_text(inhalt, encoding="utf-8")
    if compose:
        (gw / "docker-compose.yml").write_text(compose, encoding="utf-8")
    relay = tmp_path / "relay"
    (relay / "tools").mkdir(parents=True)
    for d in relay_dateien:
        (relay / d).parent.mkdir(parents=True, exist_ok=True)
        (relay / d).write_text("#\n", encoding="utf-8")
    if register is not None:
        (relay / "tools" / "gateway_register.py").write_text(register, encoding="utf-8")
    return gw, relay


def _lauf(gw, relay, mirrored=(), pflicht=True, heute=HEUTE):
    rep = driftcheck.Report()
    rr.pruefen(rep, relay, list(mirrored), gateway=gw, pflicht=pflicht, heute=heute)
    return rep


GUT = 'REGISTER = {"app/zustellung.py": {"status": "bewusst_nicht", "grund": "gehört nicht ins Relay"}}\n'


def test_eingeordnet_ist_gruen(tmp_path):
    gw, relay = _baeume(tmp_path, {"zustellung.py": "import smtplib\n"}, GUT)
    rep = _lauf(gw, relay)
    assert rep.problems == []
    assert any("1 bewusst_nicht" in n and "0 offen" in n for n in rep.notes)


def test_gegenprobe_nicht_eingeordnetes_modul_ist_rot(tmp_path):
    """Das absichtlich nicht eingeordnete Testmodul aus dem Auftrag."""
    gw, relay = _baeume(tmp_path, {"zustellung.py": "import smtplib\n",
                                   "neu_ohne_eintrag.py": "def f():\n    import ssl\n"}, GUT)
    rep = _lauf(gw, relay)
    assert len(rep.problems) == 1
    assert "app/neu_ohne_eintrag.py nicht eingeordnet" in rep.problems[0]
    assert "K1" in rep.problems[0]


def test_jedes_merkmal_greift_allein(tmp_path):
    gw, relay = _baeume(tmp_path, {
        "a.py": "from aiosmtpd.controller import Controller\n",     # K1
        "tls_neu.py": "x = 1\n",                                      # K2
        "c.py": "get('DIREKT_HELO')\n",                               # K3
        "d.py": "ROUTES = get('TENANT_ROUTES')\n",                    # K3 *_ROUTES
        "ohne.py": "import json\nx = 'SMTP'\n",                       # kein Treffer
    }, "REGISTER = {}\n", compose="services:\n  web:\n    image: x\n  mta:\n    build: .\nvolumes:\n  spool:\n")
    rep = _lauf(gw, relay)
    gemeldet = " ".join(rep.problems)
    for pfad in ("app/a.py", "app/tls_neu.py", "app/c.py", "app/d.py",
                 "compose:web", "compose:mta"):
        assert pfad + " nicht eingeordnet" in gemeldet, pfad
    assert "app/ohne.py" not in gemeldet
    assert "compose:spool" not in gemeldet                    # Volume, kein Dienst


def test_gespiegelt_zaehlt_als_eingeordnet_aber_nicht_doppelt(tmp_path):
    gw, relay = _baeume(tmp_path, {"smtp_relay.py": "x = 1\n"}, "REGISTER = {}\n")
    assert _lauf(gw, relay, mirrored=["app/smtp_relay.py"]).problems == []
    gw2, relay2 = _baeume(tmp_path / "2", {"smtp_relay.py": "x = 1\n"},
                          'REGISTER = {"app/smtp_relay.py": {"status": "bewusst_nicht", "grund": "doppelt eingetragen"}}\n')
    rep = _lauf(gw2, relay2, mirrored=["app/smtp_relay.py"])
    assert any("auch in MIRRORED" in p for p in rep.problems)


def test_veralteter_eintrag_ist_rot(tmp_path):
    gw, relay = _baeume(tmp_path, {}, 'REGISTER = {"app/umbenannt.py": {"status": "bewusst_nicht", "grund": "längst entfernt"}}\n')
    assert any("veralteter Eintrag app/umbenannt.py" in p for p in _lauf(gw, relay).problems)


def test_portiert_braucht_vorhandenes_ziel(tmp_path):
    reg = 'REGISTER = {"app/smtp_x.py": {"status": "portiert", "ziel": "app/x.py", "grund": "eigene Relay-Fassung"}}\n'
    gw, relay = _baeume(tmp_path, {"smtp_x.py": "x = 1\n"}, reg)
    assert any("Ziel app/x.py fehlt" in p for p in _lauf(gw, relay).problems)
    gw, relay = _baeume(tmp_path / "2", {"smtp_x.py": "x = 1\n"}, reg, relay_dateien=["app/x.py"])
    assert _lauf(gw, relay).problems == []


def test_grund_und_status_pflicht(tmp_path):
    gw, relay = _baeume(tmp_path, {"smtp_a.py": "", "smtp_b.py": ""},
                        'REGISTER = {"app/smtp_a.py": {"status": "bewusst_nicht", "grund": "kurz"},'
                        ' "app/smtp_b.py": {"status": "gespiegelt", "grund": "gehört in MIRRORED"}}\n')
    probleme = " ".join(_lauf(gw, relay).problems)
    assert "smtp_a.py — Grund fehlt" in probleme
    assert "smtp_b.py — Status 'gespiegelt' unbekannt" in probleme


OFFEN = ('REGISTER = {"app/smtp_a.py": {"status": "offen", "grund": "Phase 1 Schritt 2",'
         ' "bis": "%s", "wer": "Relay-Session"}}\n')


def test_offen_mit_frist_ist_gruen_und_gezaehlt(tmp_path):
    gw, relay = _baeume(tmp_path, {"smtp_a.py": ""}, OFFEN % FRIST.isoformat())
    rep = _lauf(gw, relay)
    assert rep.problems == []
    assert any("1 offen" in n for n in rep.notes)


def test_gegenprobe_offen_abgelaufen_ist_rot(tmp_path):
    gw, relay = _baeume(tmp_path, {"smtp_a.py": ""}, OFFEN % FRIST.isoformat())
    rep = _lauf(gw, relay, heute=FRIST + dt.timedelta(days=1))
    assert len(rep.problems) == 1 and "überfällig" in rep.problems[0]
    # Stichtag selbst ist noch nicht überfällig
    assert _lauf(gw, relay, heute=FRIST).problems == []


def test_offen_ohne_bis_oder_wer_ist_rot(tmp_path):
    gw, relay = _baeume(tmp_path, {"smtp_a.py": ""},
                        'REGISTER = {"app/smtp_a.py": {"status": "offen", "grund": "Phase 1 Schritt 2"}}\n')
    probleme = " ".join(_lauf(gw, relay).problems)
    assert "offen ohne wer" in probleme and "ohne gültiges bis" in probleme


def test_register_wird_nicht_ausgefuehrt(tmp_path):
    gw, relay = _baeume(tmp_path, {}, 'import os\nREGISTER = dict(os.environ)\n')
    assert any("nicht als reine Daten lesbar" in p for p in _lauf(gw, relay).problems)


def test_scharfschaltung(tmp_path):
    gw, relay = _baeume(tmp_path, {"smtp_a.py": ""}, None)
    # Register fehlt, Pflicht aus → nur Hinweis (Gateway-CI bleibt grün)
    rep = _lauf(gw, relay, pflicht=False)
    assert rep.problems == [] and any("NOCH NICHT scharf" in n for n in rep.notes)
    # Register fehlt, Pflicht an → rot (Löschen macht den Check nicht still)
    assert any("Relay-Register fehlt" in p for p in _lauf(gw, relay, pflicht=True).problems)
    # Register liegt vor, Pflicht noch aus → rot, erzwingt das Umschalten
    (relay / "tools" / "gateway_register.py").write_text(
        'REGISTER = {"app/smtp_a.py": {"status": "bewusst_nicht", "grund": "gehört nicht ins Relay"}}\n')
    assert any("RELAY_REGISTER_PFLICHT = True setzen" in p
               for p in _lauf(gw, relay, pflicht=False).problems)
    assert _lauf(gw, relay, pflicht=True).problems == []


def test_echter_gateway_baum_hat_bezug():
    """Das Merkmal trifft die bekannten Module des echten Baums — sonst wäre
    es zu eng (Direktversand war der Anlass)."""
    bezug = rr.mit_bezug()
    for pfad in ("app/direktversand.py", "app/smtp_relay.py", "app/reinject.py",
                 "app/tls_cert.py", "app/dkim_signatur.py", "compose:mta"):
        assert pfad in bezug, pfad


def test_driftcheck_ruft_den_register_check():
    """Ohne Aufruf in main() wäre der Check ein Werkzeug ohne Urteil."""
    quelle = (WURZEL / "tools" / "driftcheck.py").read_text(encoding="utf-8")
    assert "check_relay_register(rep, relay)" in quelle.split("def main", 1)[1]
