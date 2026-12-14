"""Listen und Skripte gehen als Datei an PowerShell, nie als (langes) Argument.

Unter Linux darf ein einzelnes Argument höchstens 131.072 Bytes lang sein (MAX_ARG_STRLEN). Eine
kommagetrennte Mitgliederliste mit 5.000 Adressen à 26 Zeichen überschreitet das; `subprocess.run`
scheitert dann mit „Argument list too long“, bevor Exchange etwas sieht. Testdaten erfunden.
"""
from __future__ import annotations

import errno
import re
import subprocess
import sys
from pathlib import Path

import pytest

import ps_text
import setup_wizard
import settings_store

WURZEL = Path(__file__).resolve().parent.parent
ADRESSEN = [f"p{i:05d}" + "x" * 20 + "@firma.example" for i in range(6000)]   # 41 Zeichen je Adresse


def test_adressen_sind_lang_genug():
    assert len(",".join(ADRESSEN).encode()) > 131072


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Grenze von 128 KiB je Argument gilt unter Linux")
def test_linux_lehnt_ein_langes_argument_ab():
    """Belegt die Grenze, die zur Datei-Übergabe zwingt: die alte Form scheitert."""
    with pytest.raises(OSError) as e:
        subprocess.run(["/bin/true", ",".join(ADRESSEN)])
    assert e.value.errno == errno.E2BIG


def test_listendatei_traegt_6000_adressen_ohne_argument():
    with ps_text.listendatei(ADRESSEN) as pfad:
        assert (Path(pfad).stat().st_mode & 0o777) == 0o600
        r = subprocess.run([sys.executable, "-c",
                            "import sys; print(len(open(sys.argv[1], encoding='utf-8').read().split()))", pfad],
                           capture_output=True, text=True)
        assert r.stdout.strip() == "6000"
    assert not Path(pfad).exists()


def test_listendatei_wird_auch_nach_fehler_geloescht():
    with pytest.raises(RuntimeError):
        with ps_text.listendatei(["a@x.example"]) as pfad:
            raise RuntimeError("x")
    assert not Path(pfad).exists()


@pytest.fixture
def aufruf(monkeypatch, tmp_path):
    """Fängt `subprocess.run` ab: Befehl und der Inhalt aller übergebenen Dateien zum Aufrufzeitpunkt."""
    erfasst = []

    def run(cmd, **kw):
        dateien = {}
        for a in cmd:
            if isinstance(a, str) and Path(a).name.startswith(("ps-liste-", "ps-skript-")) and Path(a).exists():
                dateien[a] = Path(a).read_text(encoding="utf-8-sig")
        erfasst.append((list(cmd), dateien))

        class P:
            returncode, stdout, stderr = 1, "", "x"
        return P()
    monkeypatch.setattr(subprocess, "run", run)
    zert = tmp_path / ("a" + "uth.pfx")
    zert.write_bytes(b"x")
    monkeypatch.setattr(setup_wizard, "_AUTH_CERT_PATH", zert)
    monkeypatch.setattr(setup_wizard, "Path", lambda p: tmp_path / Path(p).name)
    for n in ("update_mailbox_dg.ps1", "setup_rule_split.ps1", "setup_app_access_policy.ps1"):
        (tmp_path / n).write_text("#")
    monkeypatch.setattr(settings_store, "get", lambda k, d=None: True if k == "APP_ACCESS_POLICY_ENABLED" else None)
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "smtp")
    import regel_split
    import waechter_regel
    monkeypatch.setattr(regel_split, "split_aktiv", lambda: False)
    monkeypatch.setattr(waechter_regel, "regelname", lambda: "R")
    monkeypatch.setattr(waechter_regel, "basis_regelname", lambda: "R")
    monkeypatch.setattr(regel_split, "signatur_regelname", lambda: "R")
    monkeypatch.setattr(regel_split, "smime_regelname", lambda: "S")
    monkeypatch.setattr(setup_wizard, "_loop_muster", lambda: "x")
    monkeypatch.setattr(setup_wizard, "_app_scope_adressen", lambda: list(ADRESSEN))
    return erfasst


def _kein_langes_argument(cmd):
    assert max(len(str(a).encode()) for a in cmd) < 4096, "ein Argument trägt die Liste"


def _datei_nach_flag(erfasst, flag):
    cmd, dateien = erfasst[-1]
    pfad = cmd[cmd.index(flag) + 1]
    return dateien[pfad].split("\n"), pfad


def test_verteilerliste_per_datei(aufruf):
    setup_wizard.run_mailbox_dg_update("app", "firma.onmicrosoft.com", ADRESSEN)
    _kein_langes_argument(aufruf[-1][0])
    zeilen, pfad = _datei_nach_flag(aufruf, "-MembersFile")
    assert zeilen == ADRESSEN and "-Members" not in aufruf[-1][0]
    assert not Path(pfad).exists()


def test_regelaufteilung_per_datei(aufruf):
    setup_wizard.run_rule_split_setup("app", "firma.onmicrosoft.com", ADRESSEN[:4000], ADRESSEN[4000:])
    _kein_langes_argument(aufruf[-1][0])
    assert _datei_nach_flag(aufruf, "-SigMembersFile")[0] == ADRESSEN[:4000]
    assert _datei_nach_flag(aufruf, "-SmimeMembersFile")[0] == ADRESSEN[4000:]
    assert "-SigMembers" not in aufruf[-1][0] and "-SmimeMembers" not in aufruf[-1][0]


def test_app_scope_per_datei(aufruf):
    setup_wizard.run_app_access_policy_sync("app", "firma.onmicrosoft.com")
    _kein_langes_argument(aufruf[-1][0])
    assert _datei_nach_flag(aufruf, "-MembersFile")[0] == ADRESSEN


def test_bookings_skript_per_datei(aufruf):
    setup_wizard.run_fetch_bookings_urls("app", "firma.onmicrosoft.com", ADRESSEN)
    cmd, dateien = aufruf[-1]
    _kein_langes_argument(cmd)
    assert "-Command" not in cmd and cmd[cmd.index("-File") + 1] in dateien
    skript = next(iter(dateien.values()))
    assert ADRESSEN[0] in skript and ADRESSEN[-1] in skript


def test_skripte_lesen_die_datei():
    for skript, params in (("update_mailbox_dg.ps1", ["MembersFile"]), ("setup_app_access_policy.ps1", ["MembersFile"]),
                           ("setup_rule_split.ps1", ["SigMembersFile", "SmimeMembersFile"]),
                           ("rueckbau.ps1", ["MailboxesFile"])):
        text = (WURZEL / "app" / "scripts" / skript).read_text(encoding="utf-8")
        for p in params:
            assert f"[string]${p}" in text, f"{skript}: Parameter {p} fehlt"
            assert f"Get-Content -LiteralPath ${p}" in text, f"{skript}: {p} wird nicht gelesen"


def test_keine_liste_als_argument_im_quelltext():
    """Code-Form: `"-Name", ",".join(…)` in einem Befehl — die Liste wäre ein Argument."""
    treffer = []
    for f in sorted((WURZEL / "app").rglob("*.py")):
        for nr, z in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r'"-[A-Za-z]+",\s*",".join\(', z):
                treffer.append(f"{f.relative_to(WURZEL)}:{nr}")
    assert not treffer, "Listen gehören in ps_text.listendatei: " + ", ".join(treffer)


def test_notifications_liste_per_datei_und_skript_per_datei(monkeypatch, tmp_path):
    """Die Verteilerliste der Benachrichtigungen: 6.000 Empfänger gehen als Datei, das Skript als -File."""
    import setup_wizard
    zert = tmp_path / "zert.bin"
    zert.write_bytes(b"x")
    monkeypatch.setattr(setup_wizard, "_AUTH_CERT_PATH", zert)
    monkeypatch.setattr(setup_wizard.config, "CLIENT_ID", "1")
    monkeypatch.setattr(settings_store, "get", lambda k, *a: {"TENANT_DOMAIN": "example.onmicrosoft.com"}.get(k, ""))
    gesehen = {}

    class _P:
        returncode = 0
        stdout = '{"ok":true,"email":"x@y.z"}'
        stderr = ""

    def _run(cmd, **kw):
        _kein_langes_argument(cmd)
        gesehen["cmd"] = list(cmd)
        gesehen["liste"] = Path(cmd[cmd.index("-membersFile") + 1]).read_text(encoding="utf-8")
        gesehen["skript"] = Path(cmd[cmd.index("-File") + 1]).read_text(encoding="utf-8-sig")
        return _P()
    monkeypatch.setattr(setup_wizard.subprocess, "run", _run)
    assert setup_wizard.run_notification_dg_update(ADRESSEN, False)["ok"]
    assert "-Command" not in gesehen["cmd"]
    assert gesehen["liste"].splitlines() == ADRESSEN
    assert ADRESSEN[0] not in gesehen["skript"], "keine Adresse im Skripttext"
    assert "param([string]$membersFile" in gesehen["skript"]


def test_kein_befehl_mit_skripttext_als_argument():
    """Code-Form: `"-Command", <Skript>` in einem Befehl — das Skript (oft mit Adressen) wäre ein Argument.
    Skripte gehen über `ps_text.skriptdatei` und `-File`."""
    treffer = []
    for f in sorted((WURZEL / "app").rglob("*.py")):
        for nr, z in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r'"-Command"', z) and not z.lstrip().startswith("#"):
                treffer.append(f"{f.relative_to(WURZEL)}:{nr}")
    assert not treffer, "Skripte gehören in ps_text.skriptdatei (-File): " + ", ".join(treffer)
