"""Das Abfrageskript der Postfachprüfung (Katalogzuweisung je Add-in, Listenabgleich je Postfach) entsteht
aus einem f-String mit doppelten Klammern. Gerendert und mit dem PowerShell-Parser geprüft."""
import shutil
import subprocess
import types

import pytest

import config
import health_check
import settings_store

MAIL = "bert@firma.example"


def test_abfrageskript_der_katalogzuweisung_ist_gueltiges_powershell(monkeypatch, tmp_path):
    pwsh = shutil.which("pwsh")
    if not pwsh:
        pytest.skip("pwsh nicht installiert")
    gesehen = {}
    echt = subprocess.run          # die Attrappe unten ersetzt run im selben Modul

    def fake_run(cmd, **kw):
        gesehen["ps"] = open(cmd[-1], encoding="utf-8").read()
        return types.SimpleNamespace(stdout='{"_katalog":{},"_zuweisung":{}}', stderr="", returncode=0)

    class _Ort:
        def exists(self):
            return True

        def __str__(self):
            return "/nirgends/zertifikat"

    monkeypatch.setattr(health_check.subprocess, "run", fake_run)
    monkeypatch.setattr(health_check, "_AUTH_CERT_PATH", _Ort())
    w = {"CLIENT_ID": "c", "TENANT_DOMAIN": "t.example", "GATEWAY_NAME": "GW"}
    alt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a, **kw: w[k] if k in w else alt(k, *a, **kw))
    monkeypatch.setattr(config, "CLIENT_ID", "c")
    health_check._check_exo_batch_sync([MAIL], ohne_app=set())
    ps = gesehen["ps"]
    assert "ProvidedTo" in ps and "$inListe" in ps and "_zuweisung" in ps
    datei = tmp_path / "s.ps1"
    datei.write_text(ps, encoding="utf-8")
    r = echt([pwsh, "-NoProfile", "-NonInteractive", "-Command",
                        "$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile("
                        f"'{datei}',[ref]$t,[ref]$e); @($e).Count"],
                       capture_output=True, text=True, timeout=60)
    assert r.stdout.strip() == "0", r.stdout + r.stderr
