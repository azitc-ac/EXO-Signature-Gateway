"""Ein Zustellfehler schickt nie das unbearbeitete Original hinaus.

Gemessen 02.12.2026 (VM, Graph++, gemischte Mail mit S/MIME): Der Token-Abruf
für den 587-Weg lief über eine veraltete Keep-Alive-Verbindung, hing 48 s und
endete mit „Connection aborted / RemoteDisconnected“. `_acquire_smtp_token()`
stand vor dem try in `deliver_outbound_as_sender`, die Ausnahme ging durch
`reinject.send` bis zum Handler; der wertete sie als Verarbeitungsfehler und
schickte im Rückfall das ORIGINAL — die externe Kopie kam ohne Signatur und
ohne S/MIME an.

Drei Schichten, je ein Test, jeder mit Gegenprobe:
1. `graph_client.token_holen` wiederholt einmal bei Verbindungsabbruch, und
   kein Modul ruft MSAL daran vorbei (AST).
2. Die Token-Funktionen in `smtp_submit` werfen nie; der 587-Weg meldet False
   und der Aufrufer fällt geordnet auf Graph mit der BEARBEITETEN Mail zurück.
3. `reinject.send` legt jede aus einem Zustellweg entkommene Ausnahme mit der
   bearbeiteten Mail in die Warteschlange; nur der manuelle Retry wirft.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest
import requests

import graph_client
import held_mails
import reinject
import settings_store
import smtp_submit
import stats

APP = Path(__file__).resolve().parent.parent / "app"


# ── 1. token_holen ───────────────────────────────────────────────────────────

class _App:
    def __init__(self, fehler: list):
        self.fehler = list(fehler)
        self.aufrufe = 0

    def acquire_token_for_client(self, scopes):
        self.aufrufe += 1
        if self.fehler:
            raise self.fehler.pop(0)
        return {"access_token": "t"}


def _abbruch():
    return requests.exceptions.ConnectionError(
        "('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))")


def test_token_holen_wiederholt_einmal_bei_verbindungsabbruch():
    app = _App([_abbruch()])
    assert graph_client.token_holen(app, ["s"]) == {"access_token": "t"}
    assert app.aufrufe == 2


def test_token_holen_wiederholt_nur_einmal():
    app = _App([_abbruch(), _abbruch()])
    with pytest.raises(requests.exceptions.ConnectionError):
        graph_client.token_holen(app, ["s"])
    assert app.aufrufe == 2


def test_token_holen_wiederholt_andere_fehler_nicht():
    app = _App([ValueError("kaputt")])
    with pytest.raises(ValueError):
        graph_client.token_holen(app, ["s"])
    assert app.aufrufe == 1


def _msal_aufrufe_ausserhalb() -> list[str]:
    treffer = []
    for p in sorted(APP.rglob("*.py")):
        baum = ast.parse(p.read_text(encoding="utf-8"))
        erlaubt = set()
        for f in ast.walk(baum):
            if isinstance(f, ast.FunctionDef) and f.name == "token_holen" and p.name == "graph_client.py":
                erlaubt |= {id(n) for n in ast.walk(f)}
        for n in ast.walk(baum):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                    and n.func.attr in ("acquire_token_for_client", "acquire_token_silent")
                    and id(n) not in erlaubt):
                treffer.append(f"{p.relative_to(APP)}:{n.lineno}")
    return treffer


def test_niemand_ruft_msal_an_token_holen_vorbei():
    assert _msal_aufrufe_ausserhalb() == []


def test_gegenprobe_ast_regel_findet_direkten_aufruf(tmp_path, monkeypatch):
    (tmp_path / "x.py").write_text("r = app.acquire_token_for_client(scopes=['s'])\n")
    monkeypatch.setattr(__import__(__name__), "APP", tmp_path)
    assert _msal_aufrufe_ausserhalb() == ["x.py:1"]


# ── 2. smtp_submit wirft beim Token nie ──────────────────────────────────────

def test_smtp_token_ausnahme_wird_none(monkeypatch):
    monkeypatch.setattr(smtp_submit, "_smtp_token_roh",
                        lambda: (_ for _ in ()).throw(_abbruch()))
    assert smtp_submit._acquire_smtp_token() is None


def test_imap_token_ausnahme_wird_leer(monkeypatch):
    monkeypatch.setattr(smtp_submit, "_imap_tokens_roh",
                        lambda: (_ for _ in ()).throw(_abbruch()))
    assert smtp_submit._acquire_imap_tokens() == []


def test_587_weg_meldet_false_statt_zu_werfen(monkeypatch):
    monkeypatch.setattr(smtp_submit, "_smtp_token_roh",
                        lambda: (_ for _ in ()).throw(_abbruch()))
    assert smtp_submit.deliver_outbound_as_sender(
        "a@firma.at", ["b@extern.at"], b"From: a@firma.at\r\n\r\nx") is False


# ── 3. reinject.send: Ausnahme aus dem Zustellweg → Warteschlange ────────────

_BEARBEITET = b"From: a@firma.at\r\nTo: b@extern.at\r\nX-Sig-Applied: 1-x\r\n\r\nmit Signatur"


def _werfender_weg(monkeypatch):
    monkeypatch.setattr(reinject, "_senden",
                        lambda *a, **k: (_ for _ in ()).throw(_abbruch()))
    monkeypatch.setattr(stats, "increment", lambda *a, **k: None)
    gehalten = []
    monkeypatch.setattr(held_mails, "hold",
                        lambda s, r, b, processed_msg=None, reason="maintenance":
                        gehalten.append((s, list(r), b, reason)) or "id1")
    monkeypatch.setattr(held_mails, "merke_zugestellt", lambda *a, **k: None)
    return gehalten


def test_ausnahme_im_zustellweg_legt_bearbeitete_mail_in_warteschlange(monkeypatch):
    gehalten = _werfender_weg(monkeypatch)
    # wirft NICHT — sonst schickte der Handler-Rückfall das Original
    reinject.send("a@firma.at", ["b@extern.at"], _BEARBEITET)
    assert gehalten == [("a@firma.at", ["b@extern.at"], _BEARBEITET, "delivery_failed")]
    assert reinject.zuletzt_eingereiht() is True


def test_manueller_retry_wirft_weiter(monkeypatch):
    gehalten = _werfender_weg(monkeypatch)
    with pytest.raises(requests.exceptions.ConnectionError):
        reinject.send("a@firma.at", ["b@extern.at"], _BEARBEITET, queue_on_failure=False)
    assert gehalten == []


def test_587_abbruch_ende_zu_ende_kein_original(monkeypatch):
    """Der gemessene Fall als Kette: Graph++, gemischte Fork, Token-Abruf bricht
    ab. Erwartet: 587 meldet False, Graph send-to-all bekommt die BEARBEITETE
    Mail; nichts wirft bis zum Handler."""
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "graph_plus")
    werte = {"IDENT_DELIVER_VIA_GRAPH": False, "GRAPH_MIXED_FORK_MODE": "send_to_all"}
    monkeypatch.setattr(settings_store, "get", lambda k, *a: werte.get(k))
    import exo_mailboxes
    monkeypatch.setattr(exo_mailboxes, "known_addresses", lambda: {"a@firma.at", "c@firma.at"})
    monkeypatch.setattr(exo_mailboxes, "ist_hybrid", lambda a: False)
    monkeypatch.setattr(smtp_submit, "_smtp_token_roh",
                        lambda: (_ for _ in ()).throw(_abbruch()))
    gesendet = []
    monkeypatch.setattr(reinject, "_handle_mixed_fork",
                        lambda von, an, inhalt, fm: gesendet.append(inhalt) or True)
    monkeypatch.setattr(held_mails, "merke_zugestellt", lambda *a, **k: None)
    gemischt = (b"From: a@firma.at\r\nTo: c@firma.at, b@extern.at\r\n"
                b"X-Sig-Applied: 1-x\r\n\r\nmit Signatur")
    reinject.send("a@firma.at", ["b@extern.at"], gemischt)
    assert gesendet == [gemischt]
