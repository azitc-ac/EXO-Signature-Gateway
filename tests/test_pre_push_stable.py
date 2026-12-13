"""Der Pre-push-Hook lässt neue Versions-Tags nur als x.y.0 durch (alle Stables heißen x.y.0)."""
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / "tools" / "hooks" / "pre-push"
NULL = "0" * 40
SHA = "a" * 40


def _push(zeilen):
    eingabe = "".join(f"{l} {ls} {r} {rs}\n" for l, ls, r, rs in zeilen)
    return subprocess.run(["sh", str(HOOK)], input=eingabe, capture_output=True, text=True)


@pytest.mark.parametrize("tag,erlaubt", [("v1.16.0", True), ("v2.0.0", True), ("v1.16.1", False), ("v1.15.170", False),
                                         ("nightly-archiv", True), ("v1.16", True)])
def test_neues_tag(tag, erlaubt):
    r = _push([(f"refs/tags/{tag}", SHA, f"refs/tags/{tag}", NULL)])
    assert (r.returncode == 0) is erlaubt, r.stderr
    if not erlaubt:
        assert "Alle Stables heißen x.y.0" in r.stderr


def test_vorhandene_tags_und_loeschen_bleiben_unberuehrt():
    assert _push([("refs/tags/v1.12.155", SHA, "refs/tags/v1.12.155", SHA)]).returncode == 0      # gibt es entfernt schon
    assert _push([("(delete)", NULL, "refs/tags/v1.16.1", SHA)]).returncode == 0                   # Löschen
    assert _push([("refs/heads/main", SHA, "refs/heads/main", SHA)]).returncode == 0               # Zweig


def test_ein_schlechtes_tag_unter_mehreren_haelt_den_ganzen_push_an():
    r = _push([("refs/heads/main", SHA, "refs/heads/main", SHA),
               ("refs/tags/v1.16.0", SHA, "refs/tags/v1.16.0", NULL),
               ("refs/tags/v1.16.3", SHA, "refs/tags/v1.16.3", NULL)])
    assert r.returncode == 1 and "v1.16.3" in r.stderr


def test_installer_legt_den_hook_an():
    inst = (HOOK.parent / "installieren.sh").read_text(encoding="utf-8")
    assert "pre-commit commit-msg pre-push" in inst
