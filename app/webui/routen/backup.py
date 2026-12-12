"""Routen der Sicherung — Herunterladen, Ansehen, Wiederherstellen.

Aufbau wie in `addin.py`. Vier Endpunkte, keine geteilten Hilfsfunktionen.
Die eigentliche Arbeit liegt ohnehin nicht
hier, sondern in `backup_manager` — diese Routen nehmen die Datei entgegen,
prüfen die Auswahl und reichen weiter.

⚠️ ALLE HÄNGEN AN `_require_admin`, und das ist hier keine Formalie:
`/api/backup/download` gibt den gesamten Datenbestand heraus — Einstellungen
mit dem Anmeldegeheimnis, private Schlüssel, Postfachkonfiguration.
`/api/backup/restore` schreibt ihn zurück. Eine Route ohne Wache öffnete
also beides.

Geprüft wird das von `tests/test_wachen.py`, und zwar für JEDE Route der
Anwendung — Stichproben einzelner Routen reichen nicht: Ein fehlendes
`Depends(_require_admin)` an einer nicht beprobten Route bliebe unbemerkt.

Die Arbeitsteilung zwischen `inspect` und `restore` ist Absicht und soll so
bleiben: Ein Aufruf, der nichts verändert, heisst nicht wie einer, der es tut.
"""
from __future__ import annotations

import asyncio

from fastapi import (
    APIRouter, Depends, File, Form, HTTPException, Request, UploadFile,
)
from pathlib import Path

from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

import config
import settings_store

from webui.deps import templates, _gateway_name, _require_admin

router = APIRouter()


@router.get("/backup", response_class=HTMLResponse)
async def backup_page(request: Request, user: str = Depends(_require_admin)):
    return templates.TemplateResponse(
        request=request, name="backup.html",
        # `s` braucht diese Seite selbst nicht — wohl aber die gemeinsame
        # Reiterleiste (`_nav_einstellungen.html`), die daran abliest, ob der
        # Relay-Reiter zu zeigen ist. Fehlte der Wert, verschwände der Reiter
        # ausgerechnet hier, und die Seite sähe wie eine Sackgasse aus.
        context={"active": "backup", "gateway_name": _gateway_name(),
                 "s": settings_store.public_view(),
                 "version": config.VERSION},
    )


# Verschlüsselte Backups: Das Passwort gehört nicht in eine URL (Protokolle,
# Verlauf). Deshalb erst POST mit Passwort → fertige Datei liegt kurz unter
# einer Einmal-Kennung, dann GET mit dieser Kennung (der gemeinsame
# Download-Baustein `dateiHerunterladen` kann nur GET).
_ABRUFE: dict[str, tuple[float, Path, str]] = {}
_ABRUF_TTL_S = 300


@router.post("/api/backup/erstellen")
async def api_backup_erstellen(request: Request, user: str = Depends(_require_admin)):
    """Verschlüsseltes Backup erstellen; liefert eine Einmal-Kennung zum Abholen."""
    import secrets
    import time
    import backup_manager as _bm
    try:
        daten = await request.json()
    except Exception:
        daten = {}
    passwort = str(daten.get("passwort") or "")
    if len(passwort) < _bm.MIN_PASSWORT:
        raise HTTPException(400, f"Passwort zu kurz (mindestens {_bm.MIN_PASSWORT} Zeichen).")
    try:
        inhalt, filename = await asyncio.get_event_loop().run_in_executor(
            None, _bm.create_backup_datei, passwort)
    except _bm.BackupFehler as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=507)
    jetzt = time.monotonic()
    for k in [k for k, (t, _, _) in _ABRUFE.items() if jetzt - t > _ABRUF_TTL_S]:
        _, abgelaufen, _n = _ABRUFE.pop(k)
        _bm.backup_aufraeumen(abgelaufen)
    abruf = secrets.token_urlsafe(24)
    _ABRUFE[abruf] = (jetzt, inhalt, filename)
    return JSONResponse({"ok": True, "abruf": abruf, "name": filename})


@router.get("/api/backup/download")
async def api_backup_download(abruf: str = "", user: str = Depends(_require_admin)):
    """Backup herunterladen — ohne `abruf` ein neues, unverschlüsseltes ZIP;
    mit `abruf` die zuvor verschlüsselt erstellte Datei (genau einmal)."""
    import time
    import backup_manager as _bm
    if abruf:
        eintrag = _ABRUFE.pop(abruf, None)
        if eintrag is None or time.monotonic() - eintrag[0] > _ABRUF_TTL_S:
            raise HTTPException(404, "Abruf abgelaufen — Backup bitte neu erstellen.")
        _, inhalt, filename = eintrag
        art = "application/octet-stream"
    else:
        try:
            inhalt, filename = await asyncio.get_event_loop().run_in_executor(
                None, _bm.create_backup_datei)
        except _bm.BackupFehler as exc:
            raise HTTPException(507, str(exc))
        art = "application/zip"
    from starlette.background import BackgroundTask
    return FileResponse(
        inhalt,
        media_type=art,
        filename=filename,
        background=BackgroundTask(_bm.backup_aufraeumen, inhalt),
    )


def _oeffnen(datei, passwort: str) -> Path | dict:
    """Hochgeladene Datei gestreamt ablegen, entschlüsseln und prüfen — oder die Fehlerantwort liefern.
    Der Aufrufer löscht die zurückgegebene Datei (`backup_aufraeumen`)."""
    import backup_manager as _bm
    try:
        return _bm.upload_uebernehmen(datei, passwort)
    except _bm.PasswortFehler as exc:
        return {"ok": False, "error": str(exc), "passwort_noetig": True,
                "gruppen": [], "restored_files": 0, "warnings": []}
    except _bm.BackupFehler as exc:
        return {"ok": False, "error": str(exc), "gruppen": [], "restored_files": 0, "warnings": []}


@router.post("/api/backup/inspect")
async def api_backup_inspect(
    file: UploadFile = File(...),
    passwort: str = Form(""),
    _user: str = Depends(_require_admin),
):
    """Inhalt eines Backups anzeigen, OHNE etwas zu schreiben.

    Grundlage für die Auswahl beim Wiederherstellen. Bewusst ein eigener
    Endpunkt statt eines Vorschau-Schalters am Wiederherstellen: Ein Aufruf,
    der nichts verändert, soll auch nicht so heissen wie einer, der es tut.
    """
    import backup_manager as _bm
    data = await asyncio.get_event_loop().run_in_executor(
        None, _oeffnen, file.file, passwort)
    if isinstance(data, dict):
        return JSONResponse(data)
    try:
        ergebnis = await asyncio.get_event_loop().run_in_executor(
            None, _bm.inspect_backup, data
        )
    finally:
        _bm.backup_aufraeumen(data)
    return JSONResponse(ergebnis)


@router.post("/api/backup/restore")
async def api_backup_restore(
    file: UploadFile = File(...),
    auswahl: str = Form(""),
    passwort: str = Form(""),
    _user: str = Depends(_require_admin),
):
    """Backup-ZIP hochladen und wiederherstellen.

    `auswahl` ist eine JSON-Liste von Dateinamen aus dem ZIP. Fehlt sie, wird
    ALLES wiederhergestellt — so verhält sich der Endpunkt wie vor der
    Auswahlmöglichkeit, und ein alter Aufrufer (oder die Ersteinrichtung)
    stellt nicht versehentlich nichts wieder her.
    """
    import backup_manager as _bm
    import json as _json
    gewaehlt = None
    if auswahl.strip():
        try:
            gewaehlt = _json.loads(auswahl)
        except Exception:
            raise HTTPException(400, "Auswahl ist kein gültiges JSON")
        if not isinstance(gewaehlt, list):
            raise HTTPException(400, "Auswahl muss eine Liste von Dateinamen sein")

    data = await asyncio.get_event_loop().run_in_executor(
        None, _oeffnen, file.file, passwort)
    if isinstance(data, dict):
        return JSONResponse(data)
    try:
        result = await asyncio.get_event_loop().run_in_executor(
            None, _bm.restore_backup, data, gewaehlt
        )
    finally:
        _bm.backup_aufraeumen(data)
    return JSONResponse(result)
