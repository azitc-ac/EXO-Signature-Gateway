"""Signaturvorlagen: bearbeiten, ansehen, in Bausteine zerlegen.


Die Gruppe ist thematisch geschlossen und die einzige, die auch der
**Signatur-Editor** benutzt (siehe `EDITOR_DARF` in
`tests/test_wachen.py`). Was hier steht, entscheidet mit darüber, was diese
Rolle kann — das gehört an einen Ort.

⚠️ Die Nachrichten an Postfachinhaber (`/api/usermails`) liegen bewusst hier:
Sie sind technisch dieselben Vorlagen und werden im selben Editor bearbeitet.
"""
from __future__ import annotations

import asyncio
import json as _json_mod
import re as _re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.routing import APIRoute
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

import config
import settings_store
import signature_engine
import texte
from signature_engine import name_reserviert as _name_reserviert  # lokale „import signature_engine“ in Routen überdecken den Modulnamen

from webui.deps import (
    templates, log, _gateway_name, _check_auth, _require_admin,
)


_UMSCHRIFT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss", "ẞ": "SS"})


# Dateisysteme erlauben 255 Zeichen je Name; Platz für Endungen und Zwischendateien. Länger wird keine Auswahlliste lesbar.
NAME_MAX = 80


def _name_fehler(name: str) -> str:
    if not name:
        return "Bitte einen Namen angeben (Buchstaben, Ziffern, - und _)."
    if len(name) > NAME_MAX:
        return f"Der Name ist zu lang ({len(name)} Zeichen, höchstens {NAME_MAX})."
    if _name_reserviert(name):
        return f"Der Name „{name}“ ist der Standardvorlage vorbehalten."
    return ""


def _schreibfehler(exc: OSError) -> str:
    return (f"Die Vorlage ließ sich nicht schreiben: {exc.strerror or exc}. Nicht gespeichert. "
            "Meist sind es die Zugriffsrechte auf dem Vorlagenverzeichnis.")


class _VorlagenRoute(APIRoute):
    """Scheitert das Dateisystem, nennt jede Vorlagen-Route den Grund statt „Internal Server Error“."""

    def get_route_handler(self):
        weiter = super().get_route_handler()

        async def _mit_grund(request: Request):
            try:
                return await weiter(request)
            except OSError as exc:
                log.error("Vorlagen: %s %s gescheitert: %s", request.method, request.url.path, exc, exc_info=True)
                raise HTTPException(500, _schreibfehler(exc)) from exc
        return _mit_grund


router = APIRouter(route_class=_VorlagenRoute)


def _neuer_name(roh: str) -> str:
    """Dateiname zu einem frei eingetippten Namen — beim Anlegen, Umbenennen und Kopieren. Umlaute werden
    umgeschrieben, Leerzeichen zu Unterstrichen, übrige Zeichen entfallen. Ein schon gültiger Name bleibt, wie er ist.

    ⚠️ Nur für NEUE Namen: Auf eine vorhandene Vorlage angewandt, zeigte der Aufruf auf eine andere Datei.
    JS-Gegenstück: static/vorlagen_name.js (vorlagenDateiname)."""
    s = unicodedata.normalize("NFD", unicodedata.normalize("NFC", roh or "").translate(_UMSCHRIFT))
    s = _re.sub(r"[^a-zA-Z0-9_\-\s]", "", s).strip()
    return _re.sub(r"\s+", "_", s).strip("-_")


def _vorlagenverweise_umbenennen(alt: str, neu: str) -> dict:
    """Jeden gespeicherten Verweis auf eine Vorlage umschreiben.

    EINE Stelle, die alle Orte kennt — sonst vergisst die nächste Änderung
    einen davon, und ein Postfach zeigt still auf eine Vorlage, die es nicht
    mehr gibt. Der Signaturdienst fällt dann wortlos auf „default" zurück; der
    Betreiber merkt es erst an einer falschen Signatur.

    Orte:
      MAILBOX_CONFIG[*]  -> "template", "min_template", "banner_template",
                            "disclaimer_template" (Strings), "addin_templates" (Liste)
      TEMPLATE_POLICIES  -> "sig", "min", "banner", "disclaimer", "oof" (Strings),
                            "addin" ("*" oder Liste)
      CUSTOM_POLICIES[*] -> "vorlagen"[slot] (Strings, "addin" Liste) — über
                            policies.regeln, also auch im Altformat
      BANNER_CAMPAIGNS[*] -> "banner"

    ⚠️ Fehlt ein Ort, fällt er still durch. Renaming ist damit gefährlicher als
    Löschen (das fällt sofort auf). Deshalb: die per-Postfach-
    Stringfelder und die Policy-Slots aus signature_engine.SLOT_ART führen; wer
    einen Slot ergänzt, ergänzt ihn dort und ist hier automatisch dabei.
    """
    import signature_engine
    geaendert: dict[str, int] = {}
    aenderungen: dict[str, object] = {}

    # Per-Postfach-Stringfelder je Slot (sig→template; die übrigen: <slot>_template).
    mc_felder = ["template" if slot == "sig" else f"{slot}_template"
                 for slot in signature_engine.SLOT_ART if slot != "addin"]
    n_mc = [0]

    def _umbenennen(mc):
        for cfg in mc.values():
            if not isinstance(cfg, dict):
                continue
            for feld in mc_felder:
                if cfg.get(feld) == alt:
                    cfg[feld] = neu
                    n_mc[0] += 1
            liste = cfg.get("addin_templates")
            if isinstance(liste, list) and alt in liste:
                cfg["addin_templates"] = list(dict.fromkeys(neu if x == alt else x for x in liste))
                n_mc[0] += 1
    settings_store.aendern("MAILBOX_CONFIG", _umbenennen)
    if n_mc[0]:
        geaendert["Postfächer"] = n_mc[0]

    tp = settings_store.get("TEMPLATE_POLICIES") or {}
    n_tp = 0
    if isinstance(tp, dict):
        for feld in signature_engine.SLOT_ART:      # sig/min/banner/disclaimer/oof/addin
            wert = tp.get(feld)
            if wert == alt:                          # Stringslot
                tp[feld] = neu
                n_tp += 1
            elif isinstance(wert, list) and alt in wert:   # addin-Liste
                tp[feld] = list(dict.fromkeys(neu if x == alt else x for x in wert))
                n_tp += 1
    if n_tp:
        aenderungen["TEMPLATE_POLICIES"] = tp
        geaendert["Richtlinien"] = n_tp

    # Über policies.regeln: liest Alt- und Neuformat, geschrieben wird das neue.
    import policies
    cp = policies.regeln(settings_store.get("CUSTOM_POLICIES") or [])
    n_cp = 0
    for regel in cp:
        vorlagen = regel["vorlagen"]
        for slot, wert in list(vorlagen.items()):
            if wert == alt:
                vorlagen[slot] = neu
                n_cp += 1
            elif isinstance(wert, list) and alt in wert:   # Add-in-Auswahl einer Gruppe
                vorlagen[slot] = list(dict.fromkeys(neu if x == alt else x for x in wert))
                n_cp += 1
    if n_cp:
        aenderungen["CUSTOM_POLICIES"] = cp
        geaendert["Eigene Richtlinien"] = n_cp

    import banner_campaigns
    kampagnen = [dict(c) for c in banner_campaigns.liste()]
    n_k = sum(1 for c in kampagnen if c.get("banner") == alt)
    if n_k:
        for c in kampagnen:
            if c.get("banner") == alt:
                c["banner"] = neu
        aenderungen[banner_campaigns.KEY] = kampagnen
        geaendert["Kampagnen"] = n_k

    if aenderungen:
        settings_store.update(aenderungen)
    return geaendert


def _anzahl_postfaecher(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " " + texte.wort(n, "Postfach", "Postfächer")


def _verwendung(name: str) -> list[str]:
    """Wo eine Vorlage in Gebrauch ist, in Worten — für die Zeile „Benutzt von“ und die Rückfrage vor dem Löschen.

    Kampagnen und Richtlinien nach ihrem Eintrag (dieselben Orte wie `_vorlagenverweise_umbenennen`). Die Postfächer
    nach der Entscheidung in `policies`: Gezählt wird, für wen die Vorlage GILT, auch wenn sie aus einer Richtlinie
    kommt. Ein eigener Eintrag, der gerade nicht gilt (festgeschrieben oder ohne Signatur), steht gesondert dabei."""
    import banner_campaigns
    import policies
    import verarbeitung
    trifft = lambda w: w == name or (isinstance(w, list) and name in w)                       # noqa: E731
    aus = [f"Kampagne „{c.get('name') or c.get('id')}“" for c in banner_campaigns.liste() if c.get("banner") == name]
    tp = settings_store.get("TEMPLATE_POLICIES")
    if isinstance(tp, dict) and any(trifft(w) for w in policies._std_aus({}, tp).values()):
        aus.append("Standardrichtlinie")
    gruppen = [r["group_name"] for r in policies.regeln(settings_store.get("CUSTOM_POLICIES") or [])
               if any(trifft(w) for w in r["vorlagen"].values())]
    aus += [f"Richtlinie „{g}“" for g in gruppen] if len(gruppen) <= 3 else [f"{len(gruppen)} Gruppen-Richtlinien"]

    mc = {k: c for k, c in (settings_store.get("MAILBOX_CONFIG") or {}).items() if isinstance(c, dict)}
    # Schlüssel ist die Adresse, bei Alteinträgen eine Kennung mit der Adresse in `primary`.
    adresse = {k: k if "@" in k else (c.get("primary") or "") for k, c in mc.items()}
    standard, fest = policies.standards_und_fest_alle(set(adresse.values()), mc)
    gilt = waehlbar = ruht = 0
    for k, c in mc.items():
        std, fst = standard[adresse[k]], fest[adresse[k]]
        im_einsatz = [s for s in policies.ALLE_SLOTS
                      if (verarbeitung.aktiv(c) if s == "oof" else c.get("sig"))
                      and trifft(policies._wirksam(s, std, fst, c))]
        if any(s != "addin" for s in im_einsatz):
            gilt += 1
        elif im_einsatz:
            waehlbar += 1
        elif any(trifft(c.get(f)) for f in policies.SLOT_FELD.values()):
            ruht += 1
    if gilt:
        aus.append(_anzahl_postfaecher(gilt))
    if waehlbar:
        aus.append(f"{_anzahl_postfaecher(waehlbar)} (im Add-in wählbar)")
    if ruht:
        aus.append(f"{_anzahl_postfaecher(ruht)} (gewählt, gilt dort gerade nicht)")
    return aus


# Mitgelieferte Beispiele, mit denen eine neue Vorlage beginnen kann: Art → [(Datei in app/seed_templates, Anzeige)].
# Das erste ist vorgewählt. Vollständigkeit: tests/test_umbau_editor.py.
MUSTER = {
    "signatur": [("Mit_Logo", "Mit Logo"), ("Kompakt", "Kompakt"), ("Minimal", "Minimal")],
    "banner": [("Banner", "Hinweis"), ("Demo-Banner", "Neuigkeit mit Link")],
    "disclaimer": [("Disclaimer", "Vertraulichkeitshinweis")],
}


def _muster_meta(muster: str, kind: str) -> dict:
    """Bausteine eines mitgelieferten Beispiels — aus dem Auslieferungsstand, nicht aus der (vielleicht geänderten)
    Vorlage gleichen Namens. KeyError, wenn es für diese Art kein solches Beispiel gibt."""
    if muster not in dict(MUSTER.get(kind, [])):
        raise KeyError(muster)
    import template_seed
    meta = _json_mod.loads((Path(template_seed.SEED_DIR) / f"{muster}.meta.json").read_text(encoding="utf-8"))
    return {**meta, "kind": kind}


def _usermail_liste() -> list[dict]:
    """Die bekannten Nachrichten an Postfachinhaber für die Auswahl im Editor."""
    import usermail
    return [{"key": k,
             "name": usermail.dateiname(k),
             "anzeige": v["anzeige"],
             "zweck": v["zweck"],
             "gruppe": v.get("gruppe", "intern"),
             "platzhalter": v.get("platzhalter") or {},
             "ist_standard": usermail.ist_standard(k),
             "vorgabe_neuer": usermail.vorgabe_neuer(k)}
            for k, v in usermail.VORLAGEN.items()]

def _usermail_key(fname: str) -> str:
    """Schlüssel, falls die gerade geöffnete Vorlage eine Nutzer-Mail ist."""
    import usermail
    for k in usermail.VORLAGEN:
        if usermail.dateiname(k) == fname:
            return k
    return ""


@router.get("/api/templates")
async def api_get_templates(_=Depends(_check_auth)):
    """Vorlagennamen: `templates` = Signaturen (Rückwärtskompatibilität),
    `by_kind` = nach Art gruppiert für die typgefilterten Dropdowns."""
    import signature_engine
    return {
        "templates": signature_engine.list_templates(),
        "by_kind": signature_engine.templates_nach_art(),
    }

@router.get("/api/templates/{name}/verwendung")
async def api_template_verwendung(name: str, _=Depends(_check_auth)):
    return JSONResponse({"ok": True, "orte": _verwendung(name), "ersatz": _ersatz_auswahl(name)})


def _ersatz_auswahl(name: str) -> list[str]:
    """Vorlagen gleicher Art, die an die Stelle von `name` treten können."""
    import signature_engine
    art = signature_engine.vorlagen_art(name)
    return [n for n in signature_engine.list_templates(art) if n != name]


@router.delete("/api/templates/{name}")
async def api_delete_template(name: str, ersatz: str = "", _=Depends(_check_auth)):
    """Vorlage löschen. Ist sie in Gebrauch, nur mit `ersatz`: Sonst zeigten Postfächer, Richtlinien und Kampagnen
    ins Leere, und in den Mails stünde statt der Firmensignatur die mitgelieferte Beispielvorlage."""
    if not name or name == "default":
        raise HTTPException(400, "Die Standardvorlage kann nicht gelöscht werden.")
    if not (Path(config.TEMPLATE_DIR) / f"{name}.html").exists() and not (Path(config.TEMPLATE_DIR) / f"{name}.meta.json").exists():
        raise HTTPException(404, f"Vorlage '{name}' nicht gefunden")
    orte = _verwendung(name)
    if orte and not ersatz:
        raise HTTPException(409, f"Die Vorlage wird benutzt von: {', '.join(orte)}. Wähle zuerst einen Ersatz.")
    if ersatz:
        if ersatz not in _ersatz_auswahl(name):
            raise HTTPException(400, "Diese Ersatzvorlage gibt es nicht (mehr) oder sie hat eine andere Art.")
        verweise = _vorlagenverweise_umbenennen(name, ersatz)
        log.info("Template '%s' durch '%s' ersetzt (%s)", name, ersatz, verweise or "keine Verweise")
    html_path = Path(config.TEMPLATE_DIR) / f"{name}.html"
    txt_path = Path(config.TEMPLATE_DIR) / f"{name}.txt"
    meta_path = Path(config.TEMPLATE_DIR) / f"{name}.meta.json"
    deleted = []
    for p in (html_path, txt_path, meta_path):
        if p.exists():
            p.unlink()
            deleted.append(p.name)
    if not deleted:
        raise HTTPException(404, f"Template '{name}' nicht gefunden")
    import signature_engine
    signature_engine._reload_env()
    log.info("Template '%s' deleted", name)
    return {"ok": True, "deleted": deleted}

@router.post("/api/templates/{name}/rename")
async def api_rename_template(name: str, request: Request, _=Depends(_check_auth)):
    """Vorlage umbenennen — samt aller Verweise darauf.

    Ohne das Nachziehen der Verweise wäre Umbenennen gefährlicher als Löschen:
    Beim Löschen fällt der Fehler sofort auf, beim Umbenennen zeigt ein
    Postfach stillschweigend ins Leere.
    """
    import shutil
    daten = await request.json()
    ziel = _neuer_name(daten.get("ziel") or "")
    if fehler := _name_fehler(ziel):
        raise HTTPException(400, fehler)

    quelle_safe = _re.sub(r"[^a-zA-Z0-9_\-]", "", name).strip("-_") or "default"
    if quelle_safe == "default":
        raise HTTPException(400, "Die Standardvorlage lässt sich nicht umbenennen.")
    if quelle_safe == ziel:
        raise HTTPException(400, "Alter und neuer Name sind gleich.")

    verz = Path(config.TEMPLATE_DIR)
    if not (verz / f"{quelle_safe}.html").exists():
        raise HTTPException(404, f"Vorlage '{name}' nicht gefunden.")
    if (verz / f"{ziel}.html").exists():
        raise HTTPException(409, f"Es gibt bereits eine Vorlage '{ziel}'.")

    verschoben = []
    for endung in ("html", "txt", "meta.json"):
        q = verz / f"{quelle_safe}.{endung}"
        if q.exists():
            shutil.move(str(q), str(verz / f"{ziel}.{endung}"))
            verschoben.append(endung)

    verweise = _vorlagenverweise_umbenennen(quelle_safe, ziel)
    import signature_engine
    signature_engine._reload_env()
    log.info("Template '%s' -> '%s' umbenannt (Verweise: %s)", quelle_safe, ziel, verweise or "keine")

    teile = [f"{n} {was}" for was, n in verweise.items()]
    return JSONResponse({
        "ok": True, "name": ziel, "moved": verschoben, "verweise": verweise,
        "message": (f"Umbenannt in '{ziel}'."
                    + (f" Nachgezogen: {', '.join(teile)}." if teile else "")),
    })

@router.post("/api/templates/{name}/create")
async def api_create_template(name: str, request: Request, _=Depends(_check_auth)):
    """Vorlage einer gewählten Art anlegen, damit sie sofort in der passenden
    Auswahl steht — leer oder, mit `muster`, als Kopie eines mitgelieferten Beispiels (`MUSTER`).

    Entstuende auf der Platte erst beim ersten Speichern etwas, tauchte die
    Vorlage erst dann in der Liste auf — wer zwischendurch wegnavigiert,
    faende seine Arbeit nicht wieder und legte sie ein zweites Mal an.

    Die Art ist beim Anlegen PFLICHT: ohne sie fiele die Vorlage auf 'signatur'
    und liesse sich als Signatur zuweisen, auch wenn sie als Banner gemeint war.
    """
    import signature_engine
    try:
        daten = await request.json()
    except Exception:
        daten = {}
    kind = (daten.get("kind") or "").strip() if isinstance(daten, dict) else ""
    erlaubt = set(signature_engine.SLOT_ART.values())  # signatur/banner/disclaimer (+ oof)
    if kind not in erlaubt:
        raise HTTPException(400, "Bitte eine Art wählen (Signatur, Banner oder Disclaimer).")

    safe = _neuer_name(name)
    if fehler := _name_fehler(safe):
        raise HTTPException(400, fehler)
    verz = Path(config.TEMPLATE_DIR)
    if (verz / f"{safe}.html").exists():
        raise HTTPException(409, f"Es gibt bereits eine Vorlage '{safe}'.")

    muster = str(daten.get("muster") or "")
    meta, html = {"version": 1, "kind": kind, "blocks": []}, ""
    if muster:
        import template_builder
        try:
            meta = _muster_meta(muster, kind)
        except KeyError:
            raise HTTPException(400, "Dieses Beispiel gibt es für die gewählte Art nicht.")
        html = template_builder.render_html(meta)

    (verz / f"{safe}.html").write_text(html, encoding="utf-8")
    # Meta mit der Art anlegen (ohne Beispiel: leerer Baukasten). So steht die Vorlage sofort in
    # der richtigen Liste, noch bevor der Baukasten das erste Mal gespeichert hat.
    import json as _json
    (verz / f"{safe}.meta.json").write_text(
        _json.dumps(meta, ensure_ascii=False, indent=2),
        encoding="utf-8")
    signature_engine._reload_env()
    log.info("Template '%s' (Art %s) angelegt (Beispiel: %s) von %s", safe, kind, muster or "leer", _)
    return JSONResponse({"ok": True, "name": safe, "kind": kind})

@router.post("/api/templates/{name}/duplicate")
async def api_duplicate_template(name: str, request: Request, _=Depends(_check_auth)):
    """Vorlage kopieren — samt Blockliste, damit die Kopie im Baukasten bleibt.

    WARUM ES DAS BRAUCHT
    Den HTML-Quelltext einer Baukasten-Vorlage in eine neue zu kopieren ergibt
    eine Vorlage OHNE `.meta.json`. Sie funktioniert, lässt sich aber nur noch
    als Quelltext bearbeiten: das HTML ist das Erzeugnis, die Blockliste ist die
    Quelle. Eine Rückübersetzung gibt es nicht und wäre auch nicht verlässlich —
    aus fertigem HTML ließe sich nicht ablesen, welche Blöcke es einmal waren.

    Deshalb kopiert dieser Weg alle drei Dateien. Fehlt der Quelle die
    `.meta.json` (von Hand geschriebene Vorlage), wird das ausdrücklich
    gemeldet, statt stillschweigend eine nicht mehr baukastenfähige Kopie zu
    hinterlassen.
    """
    import shutil
    daten = await request.json()
    ziel = _neuer_name(daten.get("ziel") or "")
    if fehler := _name_fehler(ziel):
        raise HTTPException(400, fehler)

    quelle_safe = _re.sub(r"[^a-zA-Z0-9_\-]", "", name).strip("-_") or "default"
    quelle = "signature" if quelle_safe == "default" else quelle_safe
    verz = Path(config.TEMPLATE_DIR)
    if not (verz / f"{quelle}.html").exists():
        raise HTTPException(404, f"Vorlage '{name}' nicht gefunden.")
    if (verz / f"{ziel}.html").exists():
        raise HTTPException(409, f"Es gibt bereits eine Vorlage '{ziel}'.")

    kopiert = []
    for endung in ("html", "txt", "meta.json"):
        q = verz / f"{quelle}.{endung}"
        if q.exists():
            shutil.copyfile(q, verz / f"{ziel}.{endung}")
            kopiert.append(endung)

    import signature_engine
    signature_engine._reload_env()
    baukasten = signature_engine.hat_bausteine(ziel)
    log.info("Template '%s' dupliziert nach '%s' (Baukasten: %s)",
             quelle, ziel, baukasten)
    return JSONResponse({
        "ok": True, "name": ziel, "builder": baukasten, "copied": kopiert,
        "message": (f"Kopie '{ziel}' angelegt — im Baukasten bearbeitbar."
                    if baukasten else
                    f"Kopie '{ziel}' angelegt. Die Vorlage hat keine Baukasten-Daten "
                    f"und lässt sich nur als Quelltext bearbeiten."),
    })

@router.post("/api/templates/{name}/parse")
async def api_parse_template(name: str, request: Request, _=Depends(_check_auth)):
    """HTML in eine Blockliste zurücklesen — als VORSCHLAG, nichts wird gespeichert.

    Der Editor ruft das beim Wechsel auf den Baukasten, wenn eine Vorlage nur
    als Quelltext vorliegt. Erst ein anschliessendes Speichern macht die
    Umwandlung verbindlich; bis dahin bleibt die Vorlage unangetastet. So kann
    der Nutzer das Ergebnis in der Vorschau vergleichen und ablehnen.
    """
    import template_parser as _tp
    try:
        daten = await request.json()
    except Exception:
        daten = {}
    html_roh = daten.get("html")
    if html_roh is None:
        safe = _re.sub(r"[^a-zA-Z0-9_\-]", "", name).strip("-_") or "default"
        fname = "signature" if safe == "default" else safe
        pfad = Path(config.TEMPLATE_DIR) / f"{fname}.html"
        if not pfad.exists():
            raise HTTPException(404, f"Vorlage '{name}' nicht gefunden.")
        html_roh = pfad.read_text(encoding="utf-8")

    meta = _tp.parse_html(html_roh)
    hinweise = meta.pop("_hinweise", [])
    import template_builder as _tb
    # Die Vorschau kommt aus dem Vorschlag selbst, nicht aus der Quelle: nur so
    # sieht der Nutzer, was NACH dem Speichern herauskaeme.
    return JSONResponse({"ok": True, "meta": meta, "hinweise": hinweise,
                         "html": _tb.render_html(meta),
                         "blocks": len(meta.get("blocks") or [])})

@router.get("/api/templates/{name}/meta")
async def api_get_template_meta(name: str, _=Depends(_check_auth)):
    """Return the builder meta JSON for a template, or 404 if none exists."""
    safe = _re.sub(r"[^a-zA-Z0-9_\-]", "", name).strip("-_") or "default"
    fname = "signature" if safe == "default" else safe
    meta_path = Path(config.TEMPLATE_DIR) / f"{fname}.meta.json"
    if not meta_path.exists():
        # ⚠️ Für Nachrichten an Postfachinhaber ist „keine Datei" kein Fehler,
        # sondern der Normalfall: Solange niemand sie bearbeitet hat, gilt die
        # mitgelieferte Fassung. Ohne diesen Zweig zeigte der Editor eine LEERE
        # Vorlage — und Speichern hätte den Text gelöscht, den der Empfänger
        # braucht, um die CA-Mail von Phishing zu unterscheiden.
        schluessel = _usermail_key(fname)
        if schluessel:
            import usermail
            return JSONResponse(usermail.standard_meta(schluessel))
        raise HTTPException(404, "Kein Builder-Meta für diese Vorlage")
    import json as _json
    return JSONResponse(_json.loads(meta_path.read_text()))

@router.post("/api/templates/{name}/meta")
async def api_save_template_meta(name: str, request: Request, _=Depends(_check_auth)):
    """Save builder meta JSON, regenerate .html from it.

    Die Textfassung schreibt der Baukasten nicht als Datei (seit v1.10.89):
    Ist sie automatisch, entsteht sie beim Versand aus den Bausteinen; ist sie
    selbst angepasst, bleibt die .txt unangetastet. Der Zustand wird VOR dem
    Schreiben bestimmt und ausdrücklich in die Meta gelegt — danach verglichen,
    erschiene die alte .txt neben den neuen Bausteinen als „eigen“."""
    import json as _json
    import template_builder as _tb
    import signature_engine
    safe = _re.sub(r"[^a-zA-Z0-9_\-]", "", name).strip("-_") or "default"
    fname = "signature" if safe == "default" else safe
    try:
        meta = await request.json()
    except Exception:
        raise HTTPException(400, "Ungültiges JSON")
    if not isinstance(meta, dict) or "blocks" not in meta:
        raise HTTPException(400, "Meta-JSON muss 'blocks' enthalten")
    stand = meta.pop("stand", "")
    if stand and stand != _stand(fname):
        return JSONResponse({"ok": False, "geaendert": _stand(fname), "error": GEAENDERT}, status_code=409)
    meta.setdefault("version", 1)
    # Art absichern. Ein ungültiger Wert wird abgewiesen; fehlt die Art (alte
    # Clients), die bestehende bewahren — NICHT still auf 'signatur' fallen, sonst
    # verschwände ein zugewiesener Banner aus seinem Dropdown.
    if "kind" in meta:
        if not signature_engine.ist_bekannte_art(meta["kind"]):
            raise HTTPException(400, f"Unbekannte Vorlagen-Art: {meta.get('kind')!r}")
    else:
        meta["kind"] = signature_engine.vorlagen_art(fname)
    meta["text_eigen"] = signature_engine.textfassung_eigen(fname)
    if not (meta.get("blocks") or []):
        # Eine leere Bausteinliste ergibt eine leere Vorlage — und jede damit
        # versandte Mail traegt gar keine Signatur mehr — etwa wenn die
        # Ruecklesung nichts lieferte.
        raise HTTPException(400, "Die Vorlage enthält keine Bausteine. "
                                 "Speichern würde die Signatur löschen.")

    # Ein Fehler beim Erzeugen darf NIE als nackter Serverfehler herauskommen:
    # Der Editor bekommt dann HTML statt JSON und meldet „Speichern
    # fehlgeschlagen: … is not valid JSON" — eine Meldung, aus der niemand auf
    # sein Eingabefeld schliessen kann (etwa „12pt" in einem px-Feld).
    try:
        html_content = _tb.render_html(meta)
        txt_content = _tb.render_txt(meta)
    except Exception as exc:
        log.error("Template '%s' liess sich nicht erzeugen: %s", safe, exc, exc_info=True)
        raise HTTPException(400, f"Die Vorlage liess sich nicht erzeugen: {exc}. "
                                 f"Bitte die Eingaben prüfen — nicht gespeichert.")

    # Erzeugt der Baukasten ein UNGUELTIGES Template, waere die Signatur beim
    # Versand leer — sichtbar wird das erst beim Empfaenger. Deshalb hier
    # pruefen und die Datei gar nicht erst schreiben.
    try:
        import jinja2
        # Nur Syntaxprüfung (parse), kein Rendern — Autoescape spielt keine Rolle.
        jinja2.Environment().parse(html_content)  # nosec B701
        jinja2.Environment().parse(txt_content)   # nosec B701
    except Exception as exc:
        log.error("Template '%s' waere unbrauchbar geworden: %s", safe, exc)
        raise HTTPException(400, f"Die erzeugte Vorlage ist kein gültiges "
                                 f"Template ({exc}). Nicht gespeichert — die "
                                 f"bisherige Fassung bleibt erhalten.")

    # Nachricht ohne eigene Änderung: keine Datei anlegen, eine vorhandene weicht — sonst fröre sie den Text ein.
    schluessel = _usermail_key(fname)
    if schluessel:
        import usermail
        fehler = usermail.entwurf_fehler(schluessel, meta)
        if fehler:
            raise HTTPException(400, f"{fehler} Nicht gespeichert.")
        if not meta["text_eigen"] and usermail.gleicht_vorgabe(schluessel, meta):
            try:
                usermail.datei_entfernen(schluessel)
            except OSError as exc:
                raise HTTPException(500, f"Die eigene Fassung ließ sich nicht entfernen: {exc}. Sie gilt weiter.")
            log.info("Nutzer-Mail %s entspricht der mitgelieferten Fassung — keine eigene Datei (%s)", schluessel, _)
            return {"ok": True, "html": html_content, "txt": txt_content, "text_eigen": False, "vorgabe": True, "stand": _stand(fname)}
        meta["vorgabe"] = usermail.vorgabe_abdruck(schluessel)

    # Sicherung der bisherigen Fassung, bevor sie ueberschrieben wird.
    alt = Path(config.TEMPLATE_DIR) / f"{fname}.html"
    if alt.exists():
        try:
            (Path(config.TEMPLATE_DIR) / f"{fname}.html.bak").write_text(
                alt.read_text(encoding="utf-8"), encoding="utf-8")
        except Exception as exc:
            log.warning("Sicherung von %s fehlgeschlagen: %s", fname, exc)
    # Entweder alle drei Dateien oder keine — und ueber tmp+replace().
    #
    # Drei nackte write_text() hintereinander haetten zwei Fehler:
    #
    # 1. Ein Fehlschlag beim zweiten Aufruf hinterliesse die neue meta.json neben
    #    dem alten HTML. Baukasten und ausgelieferte Signatur waeren dann
    #    verschieden, ohne dass es irgendwo auffiele.
    # 2. `write_text()` oeffnet die ZIELDATEI. Gehoert die einem anderen Nutzer
    #    (etwa weil ein als root laufender Deploy die Vorlagen schrieb), scheitert
    #    das mit EACCES — obwohl das Verzeichnis dem Dienst gehoert. `replace()`
    #    braucht nur Schreibrecht am VERZEICHNIS und kommt damit durch.
    #
    # Ein solcher Fehler kaeme als nackter 500 heraus; der Editor bekaeme HTML
    # statt JSON und meldete „Unexpected token 'I', "Internal S"... is not valid JSON". Aus so
    # einer Meldung ist die Ursache nicht zu erraten.
    ziele = [
        (Path(config.TEMPLATE_DIR) / f"{fname}.meta.json",
         _json.dumps(meta, ensure_ascii=False, indent=2)),
        (Path(config.TEMPLATE_DIR) / f"{fname}.html", html_content),
    ]
    fertig: list[tuple[Path, Path]] = []
    try:
        for ziel, inhalt in ziele:
            # Feste Temp-Datei bewusst: Meta und HTML werden erst zusammen umbenannt (alles oder nichts);
            # secure_io schriebe jede Datei einzeln und könnte das nicht bündeln.
            tmp = ziel.parent / f"{ziel.name}.tmp"
            tmp.write_text(inhalt, encoding="utf-8")
            # Rechte auf der TEMP-Datei setzen, nicht auf dem Ziel: replace()
            # uebernimmt die der Quelldatei (dieselbe Falle wie in
            # settings_store._save(), dort mit 600 statt 644).
            tmp.chmod(0o644)
            fertig.append((tmp, ziel))
        for tmp, ziel in fertig:
            tmp.replace(ziel)
    except OSError as exc:
        for tmp, _ziel in fertig:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
        log.error("Vorlage '%s' liess sich nicht schreiben: %s", safe, exc, exc_info=True)
        raise HTTPException(500, f"Die Vorlage liess sich nicht schreiben: {exc}. "
                                 f"Nicht gespeichert — die bisherige Fassung bleibt "
                                 f"erhalten. Meist sind es die Zugriffsrechte auf "
                                 f"dem Vorlagenverzeichnis.")
    if not meta["text_eigen"]:
        # Eine vom Baukasten früher geschriebene .txt gälte nicht mehr.
        (Path(config.TEMPLATE_DIR) / f"{fname}.txt").unlink(missing_ok=True)
    signature_engine._reload_env()
    log.info("Template '%s' saved via builder by %s", safe, _)
    return {"ok": True, "html": html_content, "stand": _stand(fname),
            "txt": signature_engine.textfassung_quelle(fname)[0],
            "fremdes": "" if schluessel else __import__("vorlagen_fremd").meldung(html_content),
            "text_eigen": meta["text_eigen"]}

async def _paket_lesen(dateien: list[UploadFile]) -> list[tuple[str, bytes]]:
    """Hochgeladene Dateien begrenzt lesen (nie unbegrenzt in den Speicher)."""
    import vorlagen_paket as vp
    if len(dateien) > vp.MAX_DATEIEN:
        raise HTTPException(400, f"Zu viele Dateien (höchstens {vp.MAX_DATEIEN}).")
    roh: list[tuple[str, bytes]] = []
    gelesen = 0
    for f in dateien:
        # Über ALLE Dateien zusammen begrenzt — nicht je Datei.
        inhalt = await f.read(vp.MAX_GESAMT - gelesen + 1)
        gelesen += len(inhalt)
        if gelesen > vp.MAX_GESAMT:
            raise HTTPException(400, f"Upload zusammen grösser als {vp.MAX_GESAMT // (1024 * 1024)} MB.")
        roh.append((f.filename or "", inhalt))
    try:
        # Entpacken im Thread: blockiert sonst die Ereignisschleife.
        return await asyncio.to_thread(vp.eingaben_aus_upload, roh)
    except vp.PaketFehler as exc:
        raise HTTPException(400, str(exc))


@router.post("/api/templates/import/pruefen")
async def api_templates_import_pruefen(dateien: list[UploadFile] = File(...), _=Depends(_check_auth)):
    """Paket prüfen, NICHTS schreiben: welche Vorlagen darin sind, welche es
    schon gibt, welche fehlerhaft sind. Grundlage für die Auswahl."""
    import vorlagen_paket as vp
    ergebnis = await asyncio.to_thread(vp.lesen, await _paket_lesen(dateien))
    belegt: set[str] = set()
    for v in ergebnis["vorlagen"]:
        if v["vorhanden"] and not v["fehler"]:
            v["vorschlag"] = vp.freier_name(v["name"], belegt)
            belegt.add(v["vorschlag"].lower())
    return {"ok": True, **ergebnis}


@router.post("/api/templates/import")
async def api_templates_import(dateien: list[UploadFile] = File(...), entscheidungen: str = Form(...),
                               _=Depends(_check_auth)):
    """Ausgewählte Vorlagen importieren. Dasselbe Paket wie beim Prüfen, dazu je
    Vorlage die Entscheidung (neu / umbenennen / überschreiben / auslassen)."""
    import vorlagen_paket as vp
    try:
        ent = _json_mod.loads(entscheidungen)
    except ValueError:
        raise HTTPException(400, "Entscheidungen sind kein gültiges JSON")
    if not isinstance(ent, dict):
        raise HTTPException(400, "Entscheidungen: Objekt je Vorlagenname erwartet")
    ergebnis = await asyncio.to_thread(vp.importieren, await _paket_lesen(dateien), ent, _)
    return {"ok": all(e["ok"] for e in ergebnis["ergebnis"]), **ergebnis}


@router.get("/api/templates/export")
async def api_templates_export(namen: str = "", _=Depends(_check_auth)):
    """Ausgewählte Vorlagen (kommagetrennt) als ZIP im Importformat."""
    import vorlagen_paket as vp
    liste = [n.strip() for n in namen.split(",") if n.strip()]
    if not liste:
        raise HTTPException(400, "Keine Vorlage gewählt")
    daten = await asyncio.to_thread(vp.exportieren, liste)
    stempel = datetime.now().strftime("%Y%m%d-%H%M")
    log.info("Vorlagen exportiert (%d) von %s", len(liste), _)
    return Response(daten, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="vorlagen-{stempel}.zip"'})


@router.post("/api/templates/textfassung")
async def api_textfassung(request: Request, _=Depends(_check_auth)):
    """Automatische Textfassung zu einem HTML-Quelltext — für das gesperrte
    Feld im Editor, während im HTML getippt wird. Dieselben Funktionen wie
    beim Versand (signature_engine.textfassung_vorschau)."""
    import signature_engine
    try:
        body = await request.json()
    except Exception:
        raise HTTPException(400, "Ungültiges JSON")
    name = _re.sub(r"[^a-zA-Z0-9_\-]", "", str(body.get("name") or "")) or "default"
    return {"ok": True, "txt": signature_engine.textfassung_vorschau(
        name, str(body.get("html") or ""))}

@router.post("/api/templates/{name}/kind")
async def api_template_kind(name: str, request: Request, _=Depends(_check_auth)):
    """Art einer Vorlage sofort setzen — für Baukasten- UND Quelltext-Vorlagen.

    Nicht nur das Baukasten-Speichern schreibt die Art — sonst liesse sich eine
    handgeschriebene Vorlage (ohne Bausteine) nie aus der Signaturliste holen,
    obwohl die Auswahl über dem Quelltext steht.
    """
    import signature_engine
    safe = _re.sub(r"[^a-zA-Z0-9_\-]", "", name).strip("-_")
    if not safe or safe in ("default", "signature"):
        raise HTTPException(400, "Die Standardsignatur ist immer eine Signatur.")
    if _usermail_key(safe):
        raise HTTPException(400, "Gateway-Nachrichten haben eine feste Art.")
    try:
        daten = await request.json()
    except Exception:
        raise HTTPException(400, "Ungültiges JSON")
    kind = (daten.get("kind") or "").strip() if isinstance(daten, dict) else ""
    if kind not in signature_engine.SLOT_ART.values():
        raise HTTPException(400, f"Unbekannte Vorlagen-Art: {kind!r}")
    if not (Path(config.TEMPLATE_DIR) / f"{safe}.html").exists():
        raise HTTPException(404, f"Vorlage '{safe}' nicht gefunden.")
    if signature_engine.setze_art(safe, kind):
        log.info("Template '%s': Art auf %s gesetzt von %s", safe, kind, _)
    return JSONResponse({"ok": True, "kind": signature_engine.vorlagen_art(safe)})


@router.post("/api/usermails/{schluessel}/standard")
async def api_usermail_standard(schluessel: str, _=Depends(_check_auth)):
    """Die mitgelieferte Fassung wiederherstellen: die eigene Datei weicht (mit Sicherung).

    Es wird KEINE Kopie der Vorgabe geschrieben. Sie fröre den heutigen Text ein, spätere Verbesserungen kämen
    nicht an. Der Editor zeigt ohne Datei die Vorgabe, bearbeitbar wie jede Vorlage.
    """
    import usermail
    if not usermail.ist_bekannt(schluessel):
        raise HTTPException(404, "Unbekannte Nachricht")
    try:
        ziel = usermail.datei_entfernen(schluessel)
    except OSError as exc:
        raise HTTPException(500, f"Die eigene Fassung ließ sich nicht entfernen: {exc}. Sie gilt weiter.")
    log.info("Nutzer-Mail %s: mitgelieferte Fassung gilt wieder%s", schluessel, f", Sicherung in {ziel}" if ziel else "")
    return JSONResponse({"ok": True})

@router.get("/api/usermails")
async def api_usermails(_=Depends(_check_auth)):
    return JSONResponse({"usermails": _usermail_liste()})

# Beispielnutzer für die Größenprüfung: typische Längen, damit die Schätzung
# nicht an leeren Platzhaltern zu niedrig ausfällt.
_GROESSE_BEISPIEL = dict(
    displayName="Maximilian Mustermann", givenName="Maximilian", surname="Mustermann",
    jobTitle="Leitung Vertrieb und Marketing", department="Vertrieb",
    companyName="Musterfirma GmbH", mail="maximilian.mustermann@example.org",
    mobilePhone="+49 170 1234567", phone="+49 30 1234567-89", officeLocation="Berlin",
    streetAddress="Musterstraße 123", postalCode="10115", city="Berlin", country="Deutschland")


def _groessenpruefung(name: str) -> tuple[int, list[int]]:
    """(Zeichenzahl über Outlooks Grenze oder 0, Bytes der eingebetteten Bilder
    absteigend). Gezählt wie beim Verfassen-Add-in: Bilder gehen als
    Inline-Anhang und zählen nicht (addin.signatur_fuer_outlook). Gerendert mit
    einem Beispielnutzer; im Betrieb weicht es um die echten Angaben ab."""
    import graph_client as _gc
    from webui.routen.addin import markiert, signatur_fuer_outlook
    try:
        html, _txt = signature_engine.render(_gc.UserData(**_GROESSE_BEISPIEL), name)
    except Exception as exc:                                 # noqa: BLE001
        log.info("Größenprüfung der Vorlage %r übersprungen: %s", name, exc)
        return 0, []
    if not html:
        return 0, []
    _schlank, bilder, zu_gross = signatur_fuer_outlook(markiert(html))
    return zu_gross, sorted((len(b["base64"]) * 3 // 4 for b in bilder), reverse=True)


def _outlook_zu_gross(name: str) -> int:
    """Zeichenzahl, wenn die Signatur über Outlooks Grenze für den Signaturbereich
    liegt (addin.signatur_fuer_outlook — dieselbe Prüfung wie beim Abruf), sonst 0."""
    return _groessenpruefung(name)[0]


@router.get("/template", response_class=HTMLResponse)
async def template_editor(request: Request, user: str = Depends(_check_auth)):
    return _editor_seite(request, request.query_params.get("name") or "default")


GEAENDERT = ("Die Vorlage wurde inzwischen an anderer Stelle gespeichert. Lade die Seite neu, um diese Fassung zu sehen. "
             "Nicht gespeichert.")


def _stand(fname: str) -> str:
    """Kennung der gespeicherten Fassung: Ändert ein zweites Fenster die Vorlage, fällt es beim Speichern auf."""
    import hashlib
    try:
        return hashlib.sha256(Path(config.TEMPLATE_DIR, f"{fname}.html").read_bytes()).hexdigest()[:16]
    except OSError:
        return "neu"


def _editor_seite(request: Request, name: str, fehler: str = "", eingabe: dict | None = None):
    """Die Editor-Seite. Mit `fehler`: Ein Speichern wurde abgelehnt — die `eingabe` bleibt im Quelltext stehen."""
    import signature_engine as _sig_engine
    fname = "signature" if name == "default" else name
    html_path = Path(config.TEMPLATE_DIR) / f"{fname}.html"
    meta_path = Path(config.TEMPLATE_DIR) / f"{fname}.meta.json"
    # Auswahl nach Art gruppiert (Signaturen/Banner/Disclaimer) plus die Art der
    # gerade geöffneten Vorlage — der Editor zeigt und bewahrt sie.
    template_gruppen = _sig_engine.templates_nach_art()
    # Nachrichten haben ohne eigene Datei keine gespeicherte Art und gälten sonst als Signatur.
    template_kind = "usermail" if _usermail_key(fname) else _sig_engine.vorlagen_art(fname)
    custom_vars = [cv["name"] for cv in (settings_store.get("CUSTOM_TEMPLATE_VARS") or []) if cv.get("name")]
    outlook_zu_gross, outlook_bilder = (_groessenpruefung(name) if template_kind == "signatur"
                                        and html_path.exists() else (0, []))
    return templates.TemplateResponse(
        request=request, name="template_editor.html", status_code=400 if fehler else 200,
        context={
            "html_content": html_path.read_text() if html_path.exists() else "",
            "stand": _stand(fname),
            # Textfassung: automatisch (Feld gesperrt, zeigt das Ergebnis) oder
            # selbst angepasst — derselbe Weg wie beim Versand.
            "txt_content": _sig_engine.textfassung_quelle(fname)[0],
            "text_eigen": _sig_engine.textfassung_eigen(fname),
            # Für Nachrichten an Postfachinhaber IMMER wahr: Ohne eigene
            # Datei liefert der Meta-Endpunkt die mitgelieferte Fassung, und
            # der Editor soll sie laden statt leer zu bleiben.
            #
            # ⚠️ Massgeblich sind die BAUSTEINE, nicht die Datei: Eine Meta darf
            # nur die Art tragen (handgeschriebene Vorlage, siehe
            # signature_engine.hat_bausteine). Eine frisch angelegte, noch
            # leere Vorlage öffnet dagegen im Baukasten — dort gibt es kein HTML
            # zu verlieren.
            "has_meta": (_sig_engine.hat_bausteine(fname)
                         or (meta_path.exists() and not (html_path.exists()
                                                         and html_path.read_text().strip()))
                         or bool(_usermail_key(fname))),
            # Wurde der Quelltext NACH dem letzten Baukasten-Speichern
            # geaendert? Dann sind die Bausteine veraltet, und der Editor bietet
            # an, sie aus dem Quelltext neu zu lesen.
            #
            # Zweck der Ruecklesung: Handaenderungen am HTML sollen in den
            # Baukasten UEBERNOMMEN werden. Ohne diese Pruefung griffe sie nur
            # bei Vorlagen ohne Bausteine — wer eine Baukasten-Vorlage von Hand
            # nachbessert, saehe beim naechsten Oeffnen die alten Bausteine und
            # verloere seine Arbeit beim Speichern.
            "quelltext_neuer": _sig_engine.quelltext_neuer(fname),
            "active": "template",
            "saved": request.query_params.get("saved"),
            "current_template": name,
            "benutzt_von": [] if _usermail_key(fname) else _verwendung(name),
            "muster": MUSTER,
            "template_gruppen": template_gruppen,
            "template_kind": template_kind,
            "custom_vars": custom_vars,
            "outlook_zu_gross": outlook_zu_gross,
            "gateway_signiert": __import__("policies").gateway_baut("sig"),
            "outlook_bilder": outlook_bilder,
            "gateway_name": _gateway_name(),
            # Nachrichten an Postfachinhaber. Sie liegen im selben Verzeichnis
            # und werden im selben Baukasten bearbeitet, stehen aber in einer
            # EIGENEN Auswahl — in der Signaturliste hätten sie nichts zu
            # suchen, dort wäre eine Zuweisung ein Klick.
            "usermails": _usermail_liste(),
            "usermail_key": _usermail_key(fname),
            "speicher_fehler": fehler,
            # Nachrichten haben eigene Platzhalter; die prüft usermail beim Speichern.
            "fremdes": "" if _usermail_key(fname) else __import__("vorlagen_fremd").meldung(
                html_path.read_text() if html_path.exists() else "",
                _sig_engine.textfassung_quelle(fname)[0] if _sig_engine.textfassung_eigen(fname) else ""),
            **(eingabe or {}),
        },
    )

def _quelltext_fehler(name: str, html: str, txt: str) -> str:
    """Warum dieser Quelltext nicht gespeichert wird — oder "". Dieselben Gründe wie beim Baukasten: leer, oder der
    Versand könnte ihn nicht lesen und verschickte die Mail ohne diese Vorlage."""
    if _usermail_key(name):
        return ("Diese Nachricht wird aus den Bausteinen verschickt, nicht aus dem Quelltext. Ändere sie im Baukasten; "
                "eigenes HTML geht dort mit dem Baustein „HTML-Code“.")
    if not html.strip():
        return "Die Vorlage ist leer. Speichern würde ihren Inhalt löschen. Die bisherige Fassung gilt weiter."
    try:
        signature_engine._get_env().from_string(html)
        signature_engine._text_env().from_string(txt)
    except Exception as exc:                                            # noqa: BLE001
        return f"Der Quelltext enthält einen Fehler: {exc}. Nicht gespeichert, die bisherige Fassung gilt weiter."
    return ""


@router.post("/template", response_class=HTMLResponse)
async def template_save(
    request: Request,
    html_content: str = Form(""),
    txt_content: str = Form(""),
    text_eigen: str = Form(""),
    template_name: str = Form("default"),
    stand: str = Form(""),
    user: str = Depends(_check_auth),
):
    # Sanitise template_name: only allow alphanumeric, dash, underscore
    import re as _re2
    safe_name = _re2.sub(r"[^a-zA-Z0-9_\-]", "", template_name).strip("-_") or "default"
    html_path = Path(config.TEMPLATE_DIR,
                     "signature.html" if safe_name == "default" else f"{safe_name}.html")
    fehler = _quelltext_fehler(safe_name, html_content, txt_content if text_eigen == "1" else "")
    if not fehler and stand and stand != _stand(html_path.stem):
        # Die Seite kommt mit dem neuen Stand zurück: Ein zweites Speichern überschreibt dann bewusst.
        fehler = ("Die Vorlage wurde inzwischen an anderer Stelle gespeichert. Hier steht noch dein Quelltext. "
                  "Speicherst du erneut, überschreibst du die andere Fassung.")
    if fehler:
        return _editor_seite(request, safe_name, fehler=fehler, eingabe={
            "html_content": html_content, "txt_content": txt_content, "text_eigen": text_eigen == "1"})
    # Nur bei Änderung schreiben: Ein jüngeres HTML gilt bei Baukasten-Vorlagen
    # als „von Hand geändert“ (signature_engine.quelltext_neuer) — die
    # Textfassung käme dann aus dem HTML statt aus den Bausteinen.
    try:
        if not html_path.exists() or html_path.read_text() != html_content:
            html_path.write_text(html_content)
    except OSError as exc:
        log.error("Vorlage '%s' ließ sich nicht schreiben: %s", safe_name, exc)
        return _editor_seite(request, safe_name, fehler=_schreibfehler(exc), eingabe={
            "html_content": html_content, "txt_content": txt_content, "text_eigen": text_eigen == "1"})
    # Ohne Haken „Selbst anpassen“ ist die Textfassung automatisch; eine alte
    # eigene wird dann verworfen (erneutes Anhaken beginnt mit dem frischen
    # Ergebnis).
    signature_engine.textfassung_festlegen(safe_name, eigen=text_eigen == "1",
                                           text=txt_content)
    signature_engine._reload_env()
    log.info("Template '%s' saved by user %s", safe_name, user)
    return RedirectResponse(url=f"/template?name={safe_name}&saved=1", status_code=303)

@router.get("/preview", response_class=HTMLResponse)
async def preview(request: Request, email: str = "", user: str = Depends(_check_auth)):
    return templates.TemplateResponse(
        request=request, name="preview.html",
        context={"email": email, "active": "preview", "gateway_name": _gateway_name()},
    )

@router.get("/richtlinienergebnis", response_class=HTMLResponse)
async def richtlinienergebnis(request: Request, email: str = "", vorlage: str = "",
                              user: str = Depends(_check_auth)):
    """Was das Gateway einem Postfach je Fall anhängt — mit Herkunft je Teil."""
    return templates.TemplateResponse(
        request=request, name="richtlinienergebnis.html",
        context={"email": email, "vorlage": vorlage, "active": "preview",
                 "gateway_name": _gateway_name()},
    )


@router.get("/api/richtlinienergebnis")
async def api_richtlinienergebnis(email: str = "", bearbeiter: str = "", vorlage: str = "", am: str = "", um: str = "",
                                  user: str = Depends(_check_auth)):
    """Richtlinienergebnis für `email` in ALLEN Fällen (neu / antwort / intern).

    Keine eigene Auflösung: je Fall `vorschau.zusammenstellen` →
    `policies.entscheiden`, dieselbe Entscheidung wie der Mailweg (handler).
    `vorlage` (optional, Sprung aus dem Editor): Ist diese Vorlage im Fall
    wirksam, und wenn nicht, warum nicht (`override`)."""
    import policies as _pol
    import vorschau
    if not email:
        return JSONResponse({"error": "Kein Postfach gewählt", "faelle": []}, status_code=400)
    jetzt = None
    if am:
        # In der Zeitzone des Gateways. Ohne Uhrzeit mittags: Eine Kampagne, die an dem Tag beginnt oder endet, zählt mit.
        from datetime import datetime, timezone
        try:
            jetzt = datetime.strptime(f"{am} {um or '12:00'}", "%Y-%m-%d %H:%M").replace(tzinfo=settings_store.anzeige_zone()).astimezone(timezone.utc)
        except ValueError:
            return JSONResponse({"error": "Das Datum ist ungültig.", "faelle": []}, status_code=400)
    art = signature_engine.vorlagen_art(vorlage) if vorlage else ""
    slot = {"signatur": "signatur", "banner": "banner", "disclaimer": "disclaimer"}.get(art)
    trigger = (settings_store.get("NOSIG_TRIGGER") or "#nosig").strip() or "#nosig"
    faelle = []
    # Die drei Fälle der Vorschau und dazu „Neue Mail mit #nosig“ — was der
    # Trigger übrig lässt (NOSIG_BEHAELT).
    for schluessel, fall, per_nosig, titel in (
            ("neu", "neu", False, "Neue Mail"),
            ("antwort", "antwort", False, "Antwort in einer Kette, in der das Postfach schon signiert hat"),
            ("intern", "intern", False, "Rein interne Mail"),
            ("nosig", "neu", True, f"Neue Mail mit {trigger} im Betreff")):
        assert fall in _pol.FAELLE
        erg = await vorschau.zusammenstellen(
            email, fall, vorlage_override=vorlage if slot else None,
            slot_override=slot, bearbeiter=bearbeiter or None, per_nosig=per_nosig, jetzt=jetzt)
        # Die Vorlage selbst nicht mitschicken — die Seite zeigt nur den Hinweis.
        if erg.get("override"):
            erg["override"] = {k: v for k, v in erg["override"].items() if k not in ("html", "txt")}
        faelle.append({**erg, "schluessel": schluessel, "titel": titel})
    fehler = next((f["error"] for f in faelle if f["error"]), None)
    return JSONResponse({"email": email, "faelle": faelle, "error": fehler,
                         "vorlage": vorlage if slot else ""})


# Beispielzeitraum der Abwesenheit für die Vorschau — im Betrieb füllt ihn der
# Kalender bzw. Zeitplan.
_OOF_BEISPIEL = ("vom 24.12.2026 bis 02.01.2027", "24.12.2026", "02.01.2027")


async def _vorschau_personen(email: str, bearbeiter: str):
    """(Postfachinhaber, `extra` für die Signatur, Fehlertext oder None) — für beide Vorschauwege."""
    import graph_client as _gc
    user_data = _gc.UserData()
    error = None
    if email:
        try:
            user_data = await _gc.get_user(email)
        except Exception as exc:
            error = str(exc)
    # Wer schreibt (`bearbeiter`): wie im Betrieb (handler, Verfassen-Add-in)
    # eine andere Person als der Inhaber bei „im Auftrag von“. Ohne Angabe ist
    # es der Inhaber selbst — signature_engine._kontext setzt das so.
    # Nur für die Signatur: Banner und Disclaimer rendert der handler ohne
    # `extra`, dort steht im Betrieb immer der Inhaber — die Vorschau ebenso.
    vorlage_extra = None
    if bearbeiter and bearbeiter.strip().lower() != (email or "").strip().lower():
        try:
            vorlage_extra = {"bearbeiter": await _gc.get_user(bearbeiter)}
        except Exception as exc:                                # noqa: BLE001
            vorlage_extra = {"bearbeiter": _gc.UserData(mail=bearbeiter)}
            error = error or str(exc)
    return user_data, vorlage_extra, error


@router.get("/api/preview-data")
async def api_preview_data(
    email: str = "",
    template: str = "default",
    banner: str = "",
    disclaimer: str = "",
    oof: str = "",
    explizit: bool = False,
    bearbeiter: str = "",
    user: str = Depends(_check_auth),
):
    """Zwei Vorschauen über einen Endpunkt — beide rendern, was übergeben wird.

    **Editor-Vorschau** — ohne `explizit`, aus dem Vorlagen-Editor: allein die
    bearbeitete Vorlage `template` für das Postfach `email` (Signatur mit dem
    Bearbeiter `bearbeiter`; Banner, Disclaimer, Abwesenheit und Nachrichten an
    Inhaber nach ihrer Art für sich). KEIN Banner/Disclaimer des Postfachs und
    keine Richtlinienentscheidung — die zeigt /richtlinienergebnis.

    **Was-wäre-wenn-Vorschau** — `explizit=1`, Seite /preview: Signatur,
    Banner, Disclaimer und Abwesenheit frei zusammengestellt, unabhängig von
    der Zuordnung. `explizit=1` bedeutet: Die Vorlagennamen gelten wie
    übergeben, ohne Erkennung der Art; eine leere Signatur heisst „keine“.
    """
    # ⚠️ Nachrichten an Postfachinhaber gehen einen ANDEREN Weg als Signaturen:
    # Sie kennen weder `user` noch `custom`, sondern `empfaenger` und `ca`.
    # Ohne diesen Zweig rendert die Vorschau sie mit dem Signatur-Kontext —
    # die Platzhalter sind dort unbekannt und werden LEER eingesetzt. Im Editor
    # stand dann „Für Ihre Adresse  wird ein Zertifikat…", und es sah aus, als
    # sei die Vorlage kaputt.
    schluessel = _usermail_key(template or "")
    if schluessel:
        import usermail
        # Beispielwert, kein Einstellungswert: In der echten Nachricht reicht der
        # Aufrufer den Namen der Zertifizierungsstelle aus der konkreten Bestellung
        # durch (notification._sende_nutzer_mail). Eine Einstellung dafür gibt
        # es nicht — die Vorschau soll keine Einstellbarkeit vortäuschen.
        # Beispielwerte bringt jede Vorlage selbst mit (`beispiel`) — die
        # Portal-Nachrichten kennen ganz andere Platzhalter als die
        # Zertifikatsnachrichten. Eine eingegebene Adresse ersetzt nur
        # `empfaenger`, und nur dort, wo es ihn gibt.
        werte = usermail.beispielwerte(schluessel)
        if email and "empfaenger" in werte:
            werte["empfaenger"] = email
        ergebnis = usermail.rendern(schluessel, **werte)
        betreff, rumpf = ergebnis if ergebnis else ("", "")
        return JSONResponse({"html": rumpf, "txt": "", "betreff": betreff,
                             "banner_html": "", "disclaimer_html": "", "error": None})

    # ⚠️ Kein Richtlinienergebnis hier. Die Editor-Vorschau zeigt NUR die
    # bearbeitete Vorlage für das gewählte Postfach; was das Postfach im
    # Betrieb bekommt, zeigt die eigene Seite /richtlinienergebnis.
    user_data, vorlage_extra, error = await _vorschau_personen(email, bearbeiter)

    # ⚠️ Die Live-Vorschau im Baukasten schickt JEDE Vorlage als `template` —
    # auch Abwesenheit, Banner und Disclaimer. Wie eine Signatur gerendert (mit
    # Banner/Disclaimer des Postfachs) bräche eine Abwesenheitsvorlage mit
    # `{{ oof.zeitraum }}` ab (`oof` gibt es nur im Abwesenheitsweg), der Text
    # bliebe leer, und in der Vorschau stünde nur der Banner des Postfachs.
    # Ein Banner erschiene doppelt.
    # Deshalb hier nach der Art: Abwesenheit wie im Betrieb über render_oof,
    # Banner und Disclaimer für sich allein.
    art = "" if explizit else signature_engine.vorlagen_art(template or "")
    if art == "oof":
        import abwesenheit
        html, txt = abwesenheit.render_oof(user_data, template, *_OOF_BEISPIEL)
        return JSONResponse({"html": html, "txt": txt, "error": error,
                             "banner_html": "", "disclaimer_html": ""})
    if art in ("banner", "disclaimer"):
        html, txt = signature_engine.render(user_data, template_name=template)
        return JSONResponse({"html": html, "txt": txt, "error": error,
                             "banner_html": "", "disclaimer_html": ""})

    # Die Namen gelten wie übergeben. Banner und Disclaimer kommen NUR als
    # Parameter (Was-wäre-wenn-Vorschau) — die Editor-Vorschau schickt keine und
    # zeigt damit allein die bearbeitete Signatur, ohne Banner/Disclaimer des
    # Postfachs.
    if explizit and not template:
        sig_html, sig_txt = "", ""
    else:
        sig_html, sig_txt = signature_engine.render(user_data, template_name=template, extra=vorlage_extra)
    banner_html = banner_txt = ""
    if banner:
        banner_html, banner_txt = signature_engine.render_zusatz(user_data, banner)
    disclaimer_html = disclaimer_txt = ""
    if disclaimer:
        disclaimer_html, disclaimer_txt = signature_engine.render_zusatz(user_data, disclaimer)
    # Textfassung wie im Mailweg (handler): Banner und Disclaimer stehen auch
    # im Textteil.
    txt_gesamt = sig_txt
    for zusatz_txt in (banner_txt, disclaimer_txt):
        if zusatz_txt.strip():
            txt_gesamt = signature_engine.text_anhaengen(txt_gesamt, zusatz_txt)
    # Abwesenheitsnotiz: wie im Betrieb über abwesenheit.render_oof (Absatz-Umbau,
    # {name}/{zeitraum}-Platzhalter). Der Zeitraum ist ein Beispielwert — im Betrieb
    # füllt ihn der Kalender/Zeitplan. Gruppen-Variablen (Vertreter) stecken schon
    # in user_data.custom (graph_client.get_user merged sie). KEIN Anhang hier: die
    # Signatur hat in der Vorschau ihr eigenes Feld.
    oof_html, oof_txt = "", ""
    if oof:
        import abwesenheit
        oof_html, oof_txt = abwesenheit.render_oof(user_data, oof, *_OOF_BEISPIEL)
    return JSONResponse({"html": sig_html, "txt": sig_txt, "txt_gesamt": txt_gesamt,
                         "error": error,
                         "banner_html": banner_html, "banner_template": banner,
                         "disclaimer_html": disclaimer_html, "disclaimer_template": disclaimer,
                         "oof_html": oof_html, "oof_txt": oof_txt, "oof_template": oof})


@router.post("/api/preview-data")
async def api_preview_entwurf(request: Request, email: str = "", template: str = "default", bearbeiter: str = "",
                              user: str = Depends(_check_auth)):
    """Editor-Vorschau eines Entwurfs: wie GET, aber mit den Bausteinen aus dem Rumpf statt aus der gespeicherten
    Vorlage. Schreibt nichts. Ein Fehler im Entwurf wird gemeldet statt still leer oder als Vorgabe dargestellt."""
    import template_builder
    try:
        meta = await request.json()
    except Exception:
        raise HTTPException(400, "Ungültiges JSON")
    if not isinstance(meta, dict) or not isinstance(meta.get("blocks"), list):
        raise HTTPException(400, "Meta-JSON muss 'blocks' enthalten")
    betreff = ""
    error = None
    schluessel = _usermail_key(template)
    if schluessel:
        import usermail
        fehler = usermail.entwurf_fehler(schluessel, meta)
        if fehler:
            raise HTTPException(400, fehler)
        werte = usermail.beispielwerte(schluessel)
        if email and "empfaenger" in werte:
            werte["empfaenger"] = email
        betreff, html = usermail.rendern_entwurf(schluessel, meta, **werte)
    else:
        user_data, extra, error = await _vorschau_personen(email, bearbeiter)
        art = signature_engine.vorlagen_art(template)
        if art != "signatur":
            extra = None                        # wie im Betrieb: nur die Signatur kennt den Bearbeiter
        try:
            quelle = template_builder.render_html(meta)
            if art == "oof":
                html = _oof_entwurf(user_data, quelle)
            else:
                html = _quelle_rendern(quelle, user_data, extra)
        except Exception as exc:                                        # noqa: BLE001
            raise HTTPException(400, f"So lässt sich die Vorlage nicht darstellen: {exc}")
    return JSONResponse({"html": html, "betreff": betreff, "error": error})


def _quelle_rendern(quelle: str, user_data, extra: dict | None) -> str:
    """Wie signature_engine.render, für Quelltext, der noch keine Datei ist."""
    return signature_engine.abstaende_festlegen(
        signature_engine._get_env().from_string(quelle).render(**signature_engine._kontext(user_data, extra)))


def _oof_entwurf(user_data, quelle: str) -> str:
    """Wie abwesenheit.render_oof mit dem Beispielzeitraum, für einen Entwurf (Gleichheit: tests/test_ui_b_fehler.py)."""
    import html as _html
    import abwesenheit
    zeitraum, ab, bis = _OOF_BEISPIEL
    kurz = {"name": user_data.displayName or "", "zeitraum": zeitraum, "abwesend_ab": ab, "abwesend_bis": bis}
    oof = {**dict.fromkeys(signature_engine.OOF_PLATZHALTER, ""), **kurz, "period": abwesenheit._period_en(ab, bis)}
    html = _quelle_rendern(quelle, user_data, {"oof": oof, **kurz})
    for marke, wert in [(f"{{oof.{k}}}", w) for k, w in oof.items()] + [(f"{{{k}}}", w) for k, w in kurz.items()]:
        html = html.replace(marke, _html.escape(wert))
    return abwesenheit._nachricht_als_absatz(html)
