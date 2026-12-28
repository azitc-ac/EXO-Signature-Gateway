"""Mitgelieferte Nachrichtentexte erreichen jede Anlage; eigene Texte bleiben unangetastet.

Eine Datei im Vorlagenverzeichnis hat Vorrang. War sie nur eine Kopie der Vorgabe, blieb der alte Text für immer stehen.
"""
import copy
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import abnahme
import aufgaben
import usermail
from test_seiten import client  # noqa: F401

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL / "tools"))
import usermail_vorgabe_ablegen as ablage  # noqa: E402

K = "cert_pending"


@pytest.fixture
def verz(tmp_path, monkeypatch):
    import config
    import signature_engine
    v = tmp_path / "templates"
    v.mkdir()
    monkeypatch.setattr(config, "TEMPLATE_DIR", str(v))
    monkeypatch.setattr(config, "DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(signature_engine, "_reload_env", lambda: None)
    return v


def _legen(verz, meta, k=K, txt=None, tage_alt=0):
    import template_builder
    p = verz / f"usermail_{k}.meta.json"
    p.write_text(json.dumps(meta), encoding="utf-8")
    (verz / f"usermail_{k}.html").write_text(template_builder.render_html(meta), encoding="utf-8")
    (verz / f"usermail_{k}.txt").write_text(template_builder.render_txt(meta) if txt is None else txt, encoding="utf-8")
    t = time.time() - tage_alt * 86400
    for f in verz.glob(f"usermail_{k}.*"):
        os.utime(f, (t, t))


def _alt(k, i=0):
    f = usermail.fruehere_vorgaben(k)[i]
    return {"version": 1, "kind": "usermail", "usermail_key": k,
            **{x: f[x] for x in ("betreff", "blocks", "global") if x in f}}


def _eigene(k=K):
    m = copy.deepcopy(usermail.standard_meta(k))
    m["betreff"] = "Eigener Betreff"
    return m


# ── Migration beim Start ─────────────────────────────────────────────────────

@pytest.mark.parametrize("k, i", [(k, i) for k in usermail.VORLAGEN for i in range(len(usermail.fruehere_vorgaben(k)))])
def test_jede_fruehere_vorgabe_weicht_mit_sicherung(verz, tmp_path, k, i):
    _legen(verz, _alt(k, i), k)
    vorher = {p.name: p.read_bytes() for p in verz.iterdir()}
    assert usermail.alte_vorgaben_entfernen() == [k]
    assert list(verz.iterdir()) == [] and usermail.meta(k) == usermail.standard_meta(k)
    (ordner,) = (tmp_path / "data" / "vorlagen-alt").iterdir()
    assert {p.name: p.read_bytes() for p in ordner.iterdir()} == vorher and len(vorher) == 3
    assert usermail.alte_vorgaben_entfernen() == []


def test_heutige_vorgabe_als_datei_weicht_auch(verz):
    _legen(verz, usermail.standard_meta(K))
    assert usermail.alte_vorgaben_entfernen() == [K]


def test_eigene_fassungen_bleiben_unangetastet(verz):
    bloecke = _alt("cert_ready")
    bloecke["blocks"] = copy.deepcopy(bloecke["blocks"])
    bloecke["blocks"][0]["text" if "text" in bloecke["blocks"][0] else "html"] = "Unser Text für {{ empfaenger }}"
    _legen(verz, _eigene())                                                        # nur der Betreff anders
    _legen(verz, bloecke, "cert_ready")                                            # nur ein Absatz anders
    eigen_txt = {**_alt("portal_read_receipt"), "text_eigen": True}
    _legen(verz, eigen_txt, "portal_read_receipt", txt="Von Hand geschrieben")     # nur die Textfassung eigen
    vorher = {p.name: p.read_bytes() for p in verz.iterdir()}
    assert usermail.alte_vorgaben_entfernen() == []
    assert {p.name: p.read_bytes() for p in verz.iterdir()} == vorher


def test_kaputte_datei_haelt_den_start_nicht_auf(verz):
    (verz / f"usermail_{K}.meta.json").write_text("{kaputt", encoding="utf-8")
    _legen(verz, _alt("cert_ready"), "cert_ready")
    assert usermail.alte_vorgaben_entfernen() == ["cert_ready"]
    assert (verz / f"usermail_{K}.meta.json").exists()


def test_scheitert_die_sicherung_bleibt_die_datei(verz, monkeypatch):
    _legen(verz, _alt(K))
    monkeypatch.setattr(usermail.shutil, "copy2", lambda *a: (_ for _ in ()).throw(OSError("Platte voll")))
    assert usermail.alte_vorgaben_entfernen() == [] and len(list(verz.iterdir())) == 3


# ── Editor: Knopf und Speichern ──────────────────────────────────────────────

def test_mitgelieferten_text_laden_aendert_nichts(client, verz):                              # noqa: F811
    _legen(verz, _eigene())
    vorher = {p.name: p.read_bytes() for p in verz.iterdir()}
    r = client.get(f"/api/usermails/{K}/standard")
    assert r.status_code == 200 and r.json() == usermail.standard_meta(K)
    assert {p.name: p.read_bytes() for p in verz.iterdir()} == vorher
    assert client.post(f"/api/usermails/{K}/standard").status_code == 405, "zurückgesetzt wird nur über Speichern"
    assert client.get("/api/usermails/gibt-es-nicht/standard").status_code == 404


def test_geladenen_text_speichern_nimmt_auch_die_eigene_textfassung_mit(client, verz, tmp_path):  # noqa: F811
    name = f"usermail_{K}"
    _legen(verz, {**_eigene(), "text_eigen": True})
    (verz / f"{name}.txt").write_text("Nur mein Text", encoding="utf-8")
    standard = client.get(f"/api/usermails/{K}/standard").json()
    r = client.post(f"/api/templates/{name}/meta", json=standard)                             # von Hand gleich getippt
    assert r.status_code == 200 and (verz / f"{name}.txt").exists() and not usermail.ist_standard(K)
    r = client.post(f"/api/templates/{name}/meta", json={**standard, "text_auto": True})
    assert r.json()["vorgabe"] is True and not list(verz.glob(f"{name}.[!h]*")) and not (verz / f"{name}.html").exists() and usermail.ist_standard(K)
    gesichert = [p for p in (tmp_path / "data" / "vorlagen-alt").rglob(f"{name}.txt")]
    assert [p.read_text(encoding="utf-8") for p in gesichert] == ["Nur mein Text"]


def test_speichern_ohne_aenderung_legt_keine_datei_an(client, verz):                         # noqa: F811
    unveraendert = client.get(f"/api/templates/usermail_{K}/meta").json()
    for b in unveraendert["blocks"]:
        b.setdefault("bold", False)                                                          # Zutat des Editors
    r = client.post(f"/api/templates/usermail_{K}/meta", json=unveraendert)
    assert r.status_code == 200 and r.json()["ok"] and list(verz.iterdir()) == []
    r = client.post(f"/api/templates/usermail_{K}/meta", json=_eigene())
    gespeichert = json.loads((verz / f"usermail_{K}.meta.json").read_text(encoding="utf-8"))
    assert r.status_code == 200 and gespeichert["vorgabe"] == usermail.vorgabe_abdruck(K)
    r = client.post(f"/api/templates/usermail_{K}/meta", json=unveraendert)                  # Änderung zurückgenommen
    assert r.status_code == 200 and not (verz / f"usermail_{K}.meta.json").exists()


# ── Hinweis, wenn die Vorgabe sich geändert hat ──────────────────────────────

def test_hinweis_und_aufgabe_nur_bei_ueberarbeiteter_vorgabe(verz):
    assert abnahme._nachrichten_vorgabe()["zustand"] == abnahme.OK
    _legen(verz, {**_eigene(), "vorgabe": usermail.vorgabe_abdruck(K)}, tage_alt=4000)
    assert not usermail.vorgabe_neuer(K), "gegen die heutige Vorgabe gespeichert"
    _legen(verz, {**_eigene(), "vorgabe": "alt"})
    assert usermail.vorgabe_neuer(K)
    p = abnahme._nachrichten_vorgabe()
    assert p["zustand"] == abnahme.OFFEN and usermail.VORLAGEN[K]["anzeige"] in p["befund"]
    assert any(a.pruefung is abnahme._nachrichten_vorgabe for a in aufgaben.AUFGABEN)


@pytest.mark.parametrize("k, tage_alt, neuer", [(K, 4000, True), (K, 0, False)])
def test_fassung_ohne_vermerk_wird_am_datum_gemessen(verz, k, tage_alt, neuer):
    _legen(verz, _eigene(k), k, tage_alt=tage_alt)
    assert usermail.vorgabe_neuer(k) is neuer


# ── Abdruckpflicht ───────────────────────────────────────────────────────────


def _von(v):
    import hashlib
    return hashlib.sha256(json.dumps([v["betreff"], v["blocks"], v.get("global")], ensure_ascii=False,
                                     sort_keys=True).encode()).hexdigest()[:12]


def fehlende(stand: dict, heute: dict, fruehere: dict) -> list[str]:
    aus = []
    for k, abdruck in heute.items():
        if abdruck not in stand.get(k, []):
            aus.append(f"{k}: Text geändert, aber nicht abgelegt")
        aus += [f"{k}: frühere Vorgabe {a} fehlt in usermail_fruehere.json" for a in stand.get(k, [])
                if a != abdruck and a not in fruehere.get(k, [])]
    return aus


def test_jede_je_ausgelieferte_vorgabe_ist_abgelegt():
    stand = json.loads(ablage.STAND.read_text(encoding="utf-8"))
    heute = {k: usermail.vorgabe_abdruck(k) for k in usermail.VORLAGEN}
    fruehere = {k: [_von(f) for f in usermail.fruehere_vorgaben(k)] for k in usermail.VORLAGEN}
    assert not fehlende(stand, heute, fruehere), "tools/usermail_vorgabe_ablegen.py ausführen"
    # Gegenproben
    assert fehlende(stand, {**heute, K: "neu"}, fruehere) == [
        f"{K}: Text geändert, aber nicht abgelegt", f"{K}: frühere Vorgabe {heute[K]} fehlt in usermail_fruehere.json"]


def test_werkzeug_legt_die_abgeloeste_vorgabe_ab():
    vorgabe = {K: usermail.standard_meta(K)}
    neu_meta = copy.deepcopy(vorgabe[K])
    neu_meta["betreff"] = "Neu"
    alt = SimpleNamespace(VORLAGEN=vorgabe, standard_meta=lambda k: vorgabe[k])
    neu = SimpleNamespace(VORLAGEN={K: 1}, standard_meta=lambda k: neu_meta, vorgabe_abdruck=lambda k: _von(neu_meta))
    fruehere, stand = {}, {K: [_von(vorgabe[K])]}
    assert ablage.ablegen(alt, neu, fruehere, stand, "9.9.9", "2027-01-01") == [K]
    assert not fehlende(stand, {K: _von(neu_meta)}, {K: [_von(f) for f in fruehere[K]]})
    assert fruehere[K][0]["abgeloest_am"] == "2027-01-01" and ablage.ablegen(neu, neu, fruehere, stand, "x", "y") == []


def test_ohne_abgeloeste_vorgabe_gibt_es_nichts_neueres(verz, monkeypatch):
    monkeypatch.setattr(usermail, "fruehere_vorgaben", lambda k: [])
    _legen(verz, _eigene(), tage_alt=4000)
    assert usermail.vorgabe_neuer(K) is False


@pytest.mark.parametrize("eigen", [False, True])
def test_entfallene_vorlage_weicht_mit_sicherung(verz, tmp_path, eigen):
    """Auch eine eigene Fassung: Sie würde nie mehr verschickt, stünde aber weiter unter den Vorlagen."""
    assert not set(usermail.ENTFALLEN) & set(usermail.VORLAGEN) and set(usermail.ENTFALLEN.values()) <= set(usermail.VORLAGEN)
    k = "cert_mails_ersetzt"
    _legen(verz, {**_eigene(), "usermail_key": k, "betreff": "Unser Text" if eigen else "Deine Adresse ist bestätigt"}, k)
    _legen(verz, _eigene("cert_ready"), "cert_ready")
    assert usermail.entfallene_entfernen() == [k]
    assert sorted(p.name.split(".")[0] for p in verz.iterdir()) == ["usermail_cert_ready"] * 3, "die eigene Fertigmeldung bleibt"
    (ordner,) = (tmp_path / "data" / "vorlagen-alt").iterdir()
    assert len(list(ordner.iterdir())) == 3 and usermail.entfallene_entfernen() == []


def test_der_start_raeumt_beides_auf():
    quelle = (Path(usermail.__file__).parent / "webui" / "app.py").read_text(encoding="utf-8")
    assert "usermail.entfallene_entfernen()" in quelle and "usermail.alte_vorgaben_entfernen()" in quelle
