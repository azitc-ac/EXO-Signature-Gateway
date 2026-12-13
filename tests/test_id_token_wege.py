"""Ein id_token ohne Signaturprüfung gibt es nur im Back-Channel.

`sso.decode_id_token` liest die Behauptungen eines Tokens, ohne die Signatur zu prüfen — vertretbar nur für die
Antwort des Token-Endpunkts, die das Gateway selbst per HTTPS abgeholt hat. Alles, was ein Browser überbringt
(Front-Channel, implizite Anmeldung), geht durch `verify_id_token` (Signatur, Aussteller, Zielgruppe, Tenant,
Nonce). Dieser Test hält die Aufteilung fest: neue Aufrufer der ungeprüften Lesefunktion müssen hier bewusst eingetragen
werden, und der Front-Channel-Weg darf sie nie rufen."""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"

# (Datei, Funktion): Back-Channel — das Token stammt aus der HTTPS-Antwort des Token-Endpunkts.
UNGEPRUEFT_ERLAUBT = {
    ("sso.py", "get_upn_from_token_response"),
    ("webui/routen/anmeldung.py", "auth_callback"),
    ("webui/routen/anmeldung.py", "api_sso_paste"),      # Code aus eingefügter Adresse, Token per exchange_code geholt
}
FRONT_CHANNEL = ("webui/routen/anmeldung.py", "auth_callback_implicit")
UNGEPRUEFTE_NAMEN = {"decode_id_token", "get_upn_from_token_response"}


def _aufrufe():
    """Alle Aufrufe der ungeprüften Funktionen: {(Datei, Funktion, Name)}; `verify_id_token`-Aufrufer dazu."""
    ungeprueft, geprueft = set(), set()
    for pfad in APP.rglob("*.py"):
        rel = pfad.relative_to(APP).as_posix()
        for f in ast.walk(ast.parse(pfad.read_text(encoding="utf-8"))):
            if not isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for n in ast.walk(f):
                if isinstance(n, ast.Call):
                    name = getattr(n.func, "attr", getattr(n.func, "id", ""))
                    if name in UNGEPRUEFTE_NAMEN:
                        ungeprueft.add((rel, f.name, name))
                    elif name == "verify_id_token":
                        geprueft.add((rel, f.name))
    return ungeprueft, geprueft


def test_ungeprueftes_lesen_nur_im_back_channel():
    ungeprueft, _ = _aufrufe()
    fremd = sorted((d, f, n) for d, f, n in ungeprueft if (d, f) not in UNGEPRUEFT_ERLAUBT)
    assert not fremd, f"Ungeprüfte Token-Lesefunktion außerhalb des Back-Channels: {fremd}"


def test_front_channel_prueft_die_signatur_und_liest_nie_ungeprueft():
    ungeprueft, geprueft = _aufrufe()
    assert FRONT_CHANNEL in geprueft, "die implizite Anmeldung muss verify_id_token rufen"
    assert not [x for x in ungeprueft if (x[0], x[1]) == FRONT_CHANNEL]
