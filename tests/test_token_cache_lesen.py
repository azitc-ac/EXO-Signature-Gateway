"""Token aus dem Cache des App-Pools lesen (graph_client.cache_token).

`acquire_token_silent(…, account=None)` ist in MSAL ein bewusstes No-op und
liefert immer None. Darüber gelesen stand `/health` → `graph_token` dauerhaft
auf false, und berechtigungen._rollen_im_cache sah nie ein Betriebstoken (der
Abgleich frisch ↔ Betrieb in graph_rollen() griff nie)."""
from __future__ import annotations

import ast
import time
from pathlib import Path

import msal
import pytest

import graph_client

APP = Path(__file__).resolve().parents[1] / "app"


class _App:
    """Ersatz für ConfidentialClientApplication ohne Netz (dessen Konstruktor holt
    die OIDC-Konfiguration) — gelesen wird ohnehin nur der echte msal.TokenCache."""
    def __init__(self):
        self.token_cache = msal.TokenCache()


def _eintrag(cid="cid-1", tenant="tid"):
    return {"client_id": cid, "label": "App 1", "msal": _App(), "tenant": tenant}


def _token_ablegen(e, token="tok-graph", expires_in=3600, scopes=None):
    """Wie MSAL es nach acquire_token_for_client selbst ablegt (TokenCache.add)."""
    e["msal"].token_cache.add({
        "client_id": e["client_id"],
        "scope": scopes or graph_client._SCOPES,
        "token_endpoint": f"https://login.microsoftonline.com/{e['tenant']}/oauth2/v2.0/token",
        "response": {"access_token": token, "expires_in": expires_in, "token_type": "Bearer"},
        "params": {}, "data": {},
    })


@pytest.fixture
def pool(monkeypatch):
    e = _eintrag()
    monkeypatch.setattr(graph_client, "_rebuild_pool_if_needed", lambda: None)
    monkeypatch.setattr(graph_client, "_pool_entries", [e])
    return e


def test_leerer_cache_meldet_false(pool):
    assert graph_client.cache_token() is None
    assert graph_client.cached_token_valid() is False


def test_nach_tokenabruf_meldet_true(pool):
    _token_ablegen(pool)
    assert graph_client.cache_token() == "tok-graph"
    assert graph_client.cached_token_valid() is True


def test_abgelaufenes_token_zaehlt_nicht(pool):
    _token_ablegen(pool, expires_in=5)          # unter der Sicherheitsspanne von 30 s
    assert graph_client.cached_token_valid() is False


def test_token_einer_anderen_ressource_zaehlt_nicht(pool):
    _token_ablegen(pool, token="tok-exo", scopes=["https://outlook.office365.com/.default"])
    assert graph_client.cache_token() is None
    assert graph_client.cache_token(["https://outlook.office365.com/.default"]) == "tok-exo"


def test_silent_mit_account_none_ist_wirklich_ein_noop(pool):
    """Beleg für die Ursache — fällt, falls MSAL das Verhalten je ändert."""
    _token_ablegen(pool)
    assert msal.ClientApplication.acquire_token_silent(pool["msal"], graph_client._SCOPES, account=None) is None


def test_rollenabgleich_sieht_das_betriebstoken(pool, monkeypatch):
    import base64
    import json
    import berechtigungen
    kopf = base64.urlsafe_b64encode(b'{"alg":"none"}').rstrip(b"=").decode()
    rumpf = base64.urlsafe_b64encode(json.dumps({"roles": ["Mail.Send"]}).encode()).rstrip(b"=").decode()
    _token_ablegen(pool, token=f"{kopf}.{rumpf}.x")
    assert berechtigungen._rollen_im_cache() == {"Mail.Send"}


def test_kein_acquire_token_silent_mit_account_none_im_code():
    """Strukturprüfung: das No-op darf nicht wieder als Cache-Leser auftauchen."""
    treffer = []
    for datei in APP.rglob("*.py"):
        baum = ast.parse(datei.read_text(encoding="utf-8"))
        for n in ast.walk(baum):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                    and n.func.attr == "acquire_token_silent"):
                konto = [k for k in n.keywords if k.arg == "account"]
                arg = konto[0].value if konto else (n.args[1] if len(n.args) > 1 else None)
                if arg is None or (isinstance(arg, ast.Constant) and arg.value is None):
                    treffer.append(f"{datei.relative_to(APP)}:{n.lineno}")
    assert not treffer, treffer
