"""Rückantwort auf eine Portal-Antwort: immer geschützt, auch ohne Add-in. Erkannt an der Message-ID, nie am Betreff."""
import asyncio

import pytest

import config
import handler
import notification
import portal_bezug as pb
import portal_store
from test_verschluesselung_nie_klartext import ABS, ENC, _Sitzung, anlage  # noqa: F401

GAST = "erika@extern.example"
KOLLEGE = "kollege@extern.example"


@pytest.fixture(autouse=True)
def ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(portal_store, "_DB_PATH", tmp_path / "portal.db")
    return tmp_path


def _lauf(anlage, *koepfe, an=(GAST,), umschlag=None, betreff="AW: [verschlüsselt] Re: Vertrag", gescheitert=()):  # noqa: F811
    import smime_encrypt
    verschluesselt = []

    def encrypt(raw, rcpts):
        fehlt = [r for r in rcpts if r in gescheitert]
        if fehlt:
            return None, fehlt
        verschluesselt.extend(rcpts)
        return ENC, []
    anlage["mp"].setattr(smime_encrypt, "encrypt", encrypt)

    class U:
        mail_from = ABS
        rcpt_tos = list(umschlag or an)
        content = ("".join(z + "\r\n" for z in (f"From: {ABS}", "To: " + ", ".join(an), f"Subject: {betreff}", "Message-ID: <a1@firma.example>",
                                                *koepfe, "MIME-Version: 1.0", "Content-Type: text/plain; charset=utf-8", "", "Geheimer Inhalt"))).encode()
    assert asyncio.run(handler.SignatureHandler().handle_DATA(None, _Sitzung(), U())).startswith("250")
    return verschluesselt


@pytest.mark.parametrize("kopf", ["In-Reply-To: {}", "References: <x@y> {}", "References: <x@y>\r\n {}\r\n <z@y>"])
@pytest.mark.parametrize("wahl", [(), ("X-Exo-Smime: signieren",), ("X-Exo-Smime: keine",)], ids=["ohne Add-in", "signieren", "keine"])
def test_rueckantwort_wird_verschluesselt(anlage, kopf, wahl):  # noqa: F811
    assert _lauf(anlage, kopf.format(pb.kennung(GAST, "firma.example")), *wahl) == [GAST]
    assert anlage["ereignisse"] == ["smime_encrypted"]


def test_fremde_mail_mit_aehnlichem_betreff_bleibt(anlage):  # noqa: F811
    assert _lauf(anlage, "In-Reply-To: <irgendwas@extern.example>") == []
    assert _lauf(anlage) == [] and len(anlage["zugestellt"]) == 2


@pytest.mark.parametrize("veraendern", [
    lambda k: k.replace("<pa-", "<pb-"), lambda k: k.replace("-", "-0", 2),
    lambda k: "<pa-0123456789abcdef-" + "0" * 32 + "@firma.example>", lambda k: k.strip("<>"), lambda k: ""],
    ids=["andere Vorsilbe", "verlängert", "erfundenes Siegel", "ohne Klammern", "leer"])
def test_gefaelschte_oder_fehlende_kennung_loest_nichts_aus(anlage, veraendern):  # noqa: F811
    assert _lauf(anlage, "In-Reply-To: " + veraendern(pb.kennung(GAST, "firma.example"))) == []


def test_kennung_eines_anderen_gateways_gilt_nicht(anlage, tmp_path):  # noqa: F811
    k = pb.kennung(GAST, "firma.example")
    (tmp_path / "portal_bezug.bin").unlink()
    assert _lauf(anlage, f"In-Reply-To: {k}") == []


def test_weiterleitung_an_jemand_anderen_bleibt(anlage):  # noqa: F811
    assert _lauf(anlage, f"In-Reply-To: {pb.kennung(GAST, 'firma.example')}", an=(KOLLEGE,)) == []


def test_allen_antworten_schuetzt_jeden_empfaenger(anlage):  # noqa: F811
    """Mit Zertifikat verschlüsselt direkt, ohne über das Portal. Niemand bekommt Klartext."""
    anlage["werte"]["SECURE_PORTAL_ENABLED"] = True
    da = _lauf(anlage, f"In-Reply-To: {pb.kennung(GAST, 'firma.example')}", an=(GAST, KOLLEGE), gescheitert=(GAST,))
    assert da == [KOLLEGE] and [p[2] for p in anlage["portal"]] == [GAST]
    assert [z[1] for z in anlage["zugestellt"]] == [[KOLLEGE]]


def test_von_exchange_aufgeteilte_mail_schuetzt_auch_den_anderen_teil(anlage):  # noqa: F811
    """Im Umschlag steht nur der Kollege, in An beide: derselbe Inhalt, also derselbe Schutz."""
    assert _lauf(anlage, f"In-Reply-To: {pb.kennung(GAST, 'firma.example')}", an=(GAST, KOLLEGE), umschlag=[KOLLEGE]) == [KOLLEGE]


def test_ohne_zertifikat_und_portal_geht_nichts_ungeschuetzt_hinaus(anlage):  # noqa: F811
    import smime_store
    anlage["mp"].setattr(smime_store, "verschluesselungs_cert_path", lambda r: None)
    _lauf(anlage, f"In-Reply-To: {pb.kennung(GAST, 'firma.example')}")
    assert anlage["zugestellt"] == [] and len(anlage["ndr"]) == 1


def test_nicht_pruefbar_heisst_geschuetzt(anlage):  # noqa: F811
    k = pb.kennung(GAST, "firma.example")
    anlage["mp"].setattr(pb, "_geheim", lambda: (_ for _ in ()).throw(OSError("Platte")))
    assert _lauf(anlage, f"In-Reply-To: {k}") == [GAST]


def test_andere_message_id_im_postfach_wird_gemerkt(anlage):  # noqa: F811
    eigene = pb.kennung(GAST, "firma.example")
    pb.merken(eigene, GAST)
    assert not portal_store._DB_PATH.exists(), "eigene Kennungen brauchen keinen Eintrag"
    pb.merken("<neu@exchange.example>", GAST)
    assert _lauf(anlage, "In-Reply-To: <neu@exchange.example>") == [GAST]
    assert _lauf(anlage, "In-Reply-To: <neu@exchange.example>", an=(KOLLEGE,)) == []


def _graph(monkeypatch, da, antworten):
    import graph_client

    class _Client:
        def __init__(self, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, json, headers):
            m = json["message"]
            assert "Message-ID" not in [h["name"] for h in m["internetMessageHeaders"]]
            da.append(m.get("internetMessageId"))
            return type("R", (), {"status_code": antworten.pop(0), "text": "abgelehnt"})()
    monkeypatch.setattr(graph_client, "_acquire_token", lambda: "T")
    monkeypatch.setattr(notification.httpx, "Client", _Client)


def test_lehnt_graph_die_kennung_ab_geht_die_antwort_ohne_sie_hinaus(monkeypatch):
    import settings_store
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "graph_plus")
    da = []
    _graph(monkeypatch, da, [400, 202])
    assert notification.send_portal_reply({"sender_email": ABS, "recipient_email": GAST, "subject": "Vertrag"}, "Danke", weg=[])
    assert len(da) == 2 and da[0].startswith("<pa-") and da[1] is None


@pytest.mark.parametrize("modus", ["graph", "smtp"])
def test_die_mail_mit_der_portal_antwort_traegt_die_kennung(monkeypatch, modus):
    import email
    import settings_store
    echt = settings_store.get
    monkeypatch.setattr(settings_store, "get", lambda k, *a: echt(k, *a))
    monkeypatch.setattr(settings_store, "reinject_mode", lambda: "smtp" if modus == "smtp" else "graph_plus")
    da = []
    if modus == "smtp":
        import reinject
        monkeypatch.setattr(reinject, "send", lambda von, an, roh, **k: da.append(email.message_from_bytes(roh)["Message-ID"]))
    else:
        _graph(monkeypatch, da, [202])
    assert notification.send_portal_reply({"sender_email": ABS, "recipient_email": GAST, "subject": "Vertrag"}, "Danke", weg=[])
    assert len(da) == 1 and pb._gilt(da[0], GAST) and not pb._gilt(da[0], KOLLEGE)
