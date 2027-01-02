"""Fertiges Abbild von ghcr.io: signierte Digest-Liste, Holen nur nach Digest, Rückfall auf den Selbstbau."""
from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
ARCHIV = REPO / "tools" / "release_archiv.sh"
HOLEN = REPO / "tools" / "abbild_holen.sh"
WF = REPO / ".github" / "workflows" / "abbild.yml"

pytestmark = pytest.mark.skipif(not (shutil.which("openssl") and shutil.which("curl") and shutil.which("bash")),
                                reason="openssl/curl/bash fehlen")

GW = "sha256:" + "a" * 64
MTA = "sha256:" + "b" * 64
COMMIT = "c" * 40


def _schluessel(d: Path):
    priv, pub = d / "k.pem", d / "k.pub.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", priv], check=True)
    subprocess.run(["openssl", "pkey", "-in", priv, "-pubout", "-out", pub], check=True)
    return priv.read_text(), pub


def _archiv(*args, env=None):
    e = {k: v for k, v in os.environ.items() if k != "RELEASE_SIGNING_KEY"}
    e.update(env or {})
    return subprocess.run(["sh", str(ARCHIV), *args], env=e, capture_output=True, text=True)


@pytest.fixture
def release(tmp_path):
    """Ein 'Release' als Ordner (file://) mit signierter IMAGE-DIGESTS, dazu ein falscher docker, der Aufrufe notiert."""
    priv, pub = _schluessel(tmp_path)
    ordner = tmp_path / "rel" / "v1.2.3"
    ordner.mkdir(parents=True)
    assert _archiv("bilder", str(ordner), "1.2.3", GW, MTA).returncode == 0
    p = _archiv("signieren-bilder", str(ordner), env={"RELEASE_SIGNING_KEY": priv})
    assert p.returncode == 0, p.stderr
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    log = tmp_path / "docker.log"
    d = bin_ / "docker"
    d.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\n[ -n "$DOCKER_FAIL" ] && [ "$1" = "$DOCKER_FAIL" ] && exit 1\nexit 0\n')
    d.chmod(d.stat().st_mode | stat.S_IEXEC)

    def holen(version="1.2.3", *kanal, **env):
        e = {**os.environ, "ABBILD_BASIS": f"file://{tmp_path / 'rel'}", "ABBILD_SCHLUESSEL": str(pub),
             "DOCKER": str(d), "DOCKER_FAIL": ""}
        e.update(env)
        return subprocess.run(["bash", str(HOLEN), version, *kanal], env=e, capture_output=True, text=True)
    holen.priv = priv
    holen.ordner, holen.log, holen.pub, holen.tmp = ordner, log, pub, tmp_path
    return holen


def _docker_aufrufe(release):
    return release.log.read_text().splitlines() if release.log.exists() else []


def test_gueltiges_abbild_wird_nach_digest_geholt_und_lokal_benannt(release):
    p = release()
    assert p.returncode == 0, p.stderr
    a = _docker_aufrufe(release)
    assert f"pull ghcr.io/azitc-ac/exo-signature-gateway@{GW}" in a
    assert f"pull ghcr.io/azitc-ac/exo-signature-gateway-mta@{MTA}" in a
    assert f"tag ghcr.io/azitc-ac/exo-signature-gateway@{GW} exo-signature-gateway:latest" in a
    assert f"tag ghcr.io/azitc-ac/exo-signature-gateway-mta@{MTA} exo-signature-gateway-mta:latest" in a
    assert not any(":stable" in x or ":1.2.3" in x for x in a), "gezogen wird nie nach einem Tag, nur nach Digest"


def test_veraenderte_digestliste_wird_abgelehnt_ohne_docker(release):
    f = release.ordner / "IMAGE-DIGESTS"
    f.write_text(f.read_text().replace("a" * 64, "c" * 64))
    p = release()
    assert p.returncode == 1 and "Signatur" in p.stderr
    assert _docker_aufrufe(release) == []


def test_fremder_schluessel_wird_abgelehnt(release):
    fremd_dir = release.tmp / "fremd"
    fremd_dir.mkdir()
    _, fremd = _schluessel(fremd_dir)
    p = release(ABBILD_SCHLUESSEL=str(fremd))
    assert p.returncode == 1 and _docker_aufrufe(release) == []


def test_digestliste_einer_anderen_fassung_wird_abgelehnt(release):
    """Ein signiertes, aber altes IMAGE-DIGESTS unter dem Namen einer neuen Fassung darf nicht durchgehen."""
    (release.tmp / "rel" / "v1.2.4").mkdir()
    for n in ("IMAGE-DIGESTS", "IMAGE-DIGESTS.sig"):
        shutil.copy(release.ordner / n, release.tmp / "rel" / "v1.2.4" / n)
    p = release("1.2.4")
    assert p.returncode == 1 and "gehört zu Fassung" in p.stderr
    assert _docker_aufrufe(release) == []


def test_fehlt_das_abbild_ist_der_rueckfall_der_exitcode(release):
    p = release("9.9.9")
    assert p.returncode == 1 and "nicht abrufbar" in p.stderr
    assert _docker_aufrufe(release) == []


def _pfad_ohne(release, *fehlt):
    """Ordner für PATH mit genau den Programmen, die das Skript braucht, ohne die genannten."""
    d = release.tmp / ("pfad-ohne-" + "-".join(fehlt))
    d.mkdir()
    for n in ("bash", "sh", "mktemp", "rm", "dirname", "base64", "openssl", "awk", "timeout", "curl", "python3"):
        if n not in fehlt:
            assert shutil.which(n), n
            (d / n).symlink_to(shutil.which(n))
    return str(d)


def test_ohne_curl_laedt_python3(release):
    pfad = _pfad_ohne(release, "curl")
    p = release(PATH=pfad)
    assert p.returncode == 0, p.stderr
    assert f"pull ghcr.io/azitc-ac/exo-signature-gateway@{GW}" in _docker_aufrufe(release)
    p = release("9.9.9", PATH=pfad)
    assert p.returncode == 1 and "nicht abrufbar" in p.stderr


def test_ohne_curl_gilt_die_signatur_genauso(release):
    f = release.ordner / "IMAGE-DIGESTS"
    f.write_text(f.read_text().replace("a" * 64, "c" * 64))
    p = release(PATH=_pfad_ohne(release, "curl"))
    assert p.returncode == 1 and "Signatur" in p.stderr and _docker_aufrufe(release) == []


def test_ohne_curl_und_python3_steht_der_grund_da(release):
    p = release(PATH=_pfad_ohne(release, "curl", "python3"))
    assert p.returncode == 1 and "Weder curl noch python3" in p.stderr and _docker_aufrufe(release) == []


def test_scheitert_der_pull_wird_nicht_getaggt(release):
    p = release(DOCKER_FAIL="pull")
    assert p.returncode == 1
    assert not any(x.startswith("tag ") for x in _docker_aufrufe(release))


def test_ungueltiger_digest_wird_beim_schreiben_abgelehnt(tmp_path):
    p = _archiv("bilder", str(tmp_path / "o"), "1.2.3", "sha256:zz", MTA)
    assert p.returncode == 1


def test_ohne_schluessel_kein_eintrag(tmp_path):
    _archiv("bilder", str(tmp_path), "1.2.3", GW, MTA)
    p = _archiv("signieren-bilder", str(tmp_path))
    assert p.returncode == 1 and not (tmp_path / "IMAGE-DIGESTS.sig").exists()


def test_falsche_versionsangabe_im_aufruf(release):
    assert release("1.2; rm -rf x").returncode == 1


# ── Update-Dienst und Workflow ───────────────────────────────────────────────

def test_beta_kommt_aus_dem_vorab_release_und_nur_fuer_den_eigenen_kanal(release):
    """Beta 1.17.1 und Korrektur 1.17.1 der Stable sind verschiedene Stände mit gleicher Nummer."""
    beta = release.ordner.parent / "beta-abbild"
    assert release("1.2.3", "beta").returncode == 1, "ohne Vorab-Release: Selbstbau"
    shutil.copytree(release.ordner, beta)
    p = release("1.2.3", "beta")
    assert p.returncode == 1 and "Kanal" in p.stderr and not _docker_aufrufe(release), "Liste der Stable gilt nicht für die Beta"
    for ordner, ziel in ((beta, "beta"), (release.ordner, "stable")):
        assert _archiv("bilder", str(ordner), "1.2.3", GW, MTA, "beta", COMMIT).returncode == 0
        assert _archiv("signieren-bilder", str(ordner), env={"RELEASE_SIGNING_KEY": release.priv}).returncode == 0
        assert release("1.2.3", ziel).returncode == (0 if ziel == "beta" else 1), ziel
    assert release("1.2.4", "beta").returncode == 1, "main ist schon weiter als das Abbild"
    assert release("1.2.3", "quatsch").returncode == 1


def test_beta_nummern_nach_einer_stable_sind_erlaubt(release):
    """Nach 1.18.0 heißen die Stände von main 1.19.0-beta.N; abgelehnt, bauten alle Gateways im Kanal Beta wieder selbst."""
    beta = release.ordner.parent / "beta-abbild"
    beta.mkdir()
    for fassung in ("1.19.0-beta.1", "1.19.0-beta.12"):
        assert _archiv("bilder", str(beta), fassung, GW, MTA, "beta", COMMIT).returncode == 0
        assert _archiv("signieren-bilder", str(beta), env={"RELEASE_SIGNING_KEY": release.priv}).returncode == 0
        assert _archiv("pruefen-bilder", str(beta), str(release.pub), fassung).returncode == 0
        assert release(fassung, "beta").returncode == 0, fassung
    for falsch in ("1.19.0-beta", "1.19.0-beta.x", "1.19.0-rc.1", "1.19.0-beta.1; id", ""):
        assert _archiv("bilder", str(beta), falsch, GW, MTA, "beta").returncode == 1 and release(falsch, "beta").returncode == 1, falsch


def test_digestliste_ohne_kanal_gilt_als_stabil(release):
    d = release.ordner / "IMAGE-DIGESTS"
    d.write_text("".join(z for z in d.read_text().splitlines(True) if not z.startswith("kanal")))
    assert _archiv("signieren-bilder", str(release.ordner), env={"RELEASE_SIGNING_KEY": release.priv}).returncode == 0
    assert release().returncode == 0


def test_beta_abbild_nur_nach_gruenem_push_im_eigenen_repository():
    """Ein Lauf aus einem Fork darf weder den Signaturschlüssel noch die Registry erreichen."""
    import yaml
    w = yaml.safe_load(WF.read_text(encoding="utf-8"))
    an = w[True]["workflow_run"]                             # „on“ liest YAML als True
    assert an["workflows"] == ["CI"] and an["branches"] == ["beta"]
    wenn = w["jobs"]["pruefen"]["if"]
    for teil in ("conclusion == 'success'", "event == 'push'", "head_repository.full_name == github.repository"):
        assert teil in wenn, teil
    assert w["jobs"]["image"]["needs"] == "pruefen" and "bauen == 'ja'" in w["jobs"]["image"]["if"]
    assert "image" in w["jobs"]["manifest"]["needs"]
    text = WF.read_text(encoding="utf-8")
    assert "--prerelease --latest=false" in text, "die Beta wird nie das neueste Release"
    assert "git tag" not in text and "refs/tags/beta" not in text, "das Tag bleibt stehen"


def test_update_dienst_holt_das_abbild_je_kanal_und_baut_sonst_selbst():
    q = (REPO / "update-watcher.sh").read_text(encoding="utf-8")
    assert "container_aktualisieren()" in q
    fn = q[q.index("container_aktualisieren() {"):q.index("\n}\n", q.index("container_aktualisieren() {"))]
    assert '[ "$CHANNEL" = "release" ] || kanal=beta' in fn and 'bash "$holer" "$ver" "$kanal"' in fn
    assert 'holer="$REPO/tools/abbild_holen.sh"' in fn and "holer=$ABBILD_KOPIE" in fn, "Beta: Holskript des laufenden Dienstes"
    assert "up -d --no-build" in fn and "up -d --build" in fn, "beide Wege: Abbild und Selbstbau als Rückfall"
    assert "aus=$(container_aktualisieren" in q, "der Aufruf im Update-Ablauf fehlt"
    assert q.count("up -d --build") == fn.count("up -d --build"), "Bauen nur an dieser einen Stelle"


def test_workflow_baut_nativ_und_signiert():
    w = WF.read_text(encoding="utf-8")
    assert "ubuntu-24.04-arm" in w and "linux/${{ matrix.arch }}" in w, "nativ je Architektur (QEMU stürzt ab)"
    assert "push-by-digest=true" in w
    assert "signieren-bilder" in w and "pruefen-bilder" in w and "RELEASE_SIGNING_KEY" in w
    assert "v[0-9]*" in w, "nur Stabil-Tags"
    assert "IMAGE-DIGESTS.sig" in w and "gh release upload" in w
    assert "exo-signature-gateway-mta" in w, "der Direktversand-MTA gehört zum Abbild"


def test_skripte_sind_ausfuehrbar_bzw_syntaktisch_gueltig():
    assert subprocess.run(["bash", "-n", str(HOLEN)]).returncode == 0
    assert subprocess.run(["sh", "-n", str(ARCHIV)]).returncode == 0
    assert subprocess.run(["bash", "-n", str(REPO / "update-watcher.sh")]).returncode == 0


def test_liste_prueft_nur_die_freigabe_des_stabil_releases_ohne_docker(release):
    """Kanal Beta nimmt ein Stabil-Tag erst, wenn sein Release veröffentlicht und die Liste gültig signiert ist."""
    p = release("liste", "1.2.3")
    assert p.returncode == 0 and p.stdout.strip() == "1.2.3" and _docker_aufrufe(release) == [], p.stderr
    assert release("liste", "1.2.4").returncode == 1, "Tag ohne veröffentlichtes Release"
    fremd_dir = release.tmp / "fremd"
    fremd_dir.mkdir()
    _, fremd = _schluessel(fremd_dir)
    assert release("liste", "1.2.3", ABBILD_SCHLUESSEL=str(fremd)).returncode == 1
    assert _archiv("bilder", str(release.ordner), "1.2.3", GW, MTA, "beta", COMMIT).returncode == 0
    assert _archiv("signieren-bilder", str(release.ordner), env={"RELEASE_SIGNING_KEY": release.priv}).returncode == 0
    assert release("liste", "1.2.3").returncode == 1, "eine Beta-Liste ist keine Freigabe der Stable"
    assert release("liste", "").returncode == 1 and _docker_aufrufe(release) == []
