"""Sammelpunkt „Offene Aufgaben“ oben rechts, dringende als Banner (v1.10.82).

Was nach einem Update zu tun war, stand bis dahin nur im Changelog. Geprüft:
1. jede Aufgabe ist eine Prüfung der Abnahme (eine Soll-Funktion, kein Nachbau),
2. die Prüfungen gehen nicht ins Netz — sie laufen bei jedem Seitenaufbau,
3. jedes „Zu tun“ im Changelog ab v1.10.80 hat eine Aufgabe (oder eine
   begründete Ausnahme) — und jede Aufgabe mit `seit` ein „Zu tun“,
4. vor der Einrichtung bleibt der Sammelpunkt leer,
5. Kopfleiste und Banner zeigen die Aufgaben, maskiert, mit Link.
"""
import re
import socket
from pathlib import Path
from types import SimpleNamespace

import pytest

import abnahme
import aufgaben
from webui import deps

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"
AB_VERSION = (1, 10, 80)

# „Zu tun“ jenseits von „nichts“, das keine Aufgabe tragen KANN — mit Grund.
OHNE_AUFGABE: dict[str, str] = {
    "1.20.0-beta.65": "eine Beta im Kanal Stabil ist auch der gewollte Weg zurück auf Stabil; ob der Kanal gewollt ist, "
                      "weiß das Gateway nicht",
    "1.20.0-beta.22": "die Aufgabe „sicherung“ gibt es schon, sie meldet die gescheiterte Sicherung samt Grund",
    "1.20.0-beta.1": "ob du kürzer aufbewahren willst, weiß das Gateway nicht; bestehende Werte gelten weiter",
    "1.19.0": "Zusammenfassung des Stabil-Release: jeder Punkt hat seine Aufgabe bzw. seinen "
              "Grund schon in der Einzelfassung",
    "1.19.0-beta.21": "die Aufgabe „vertragsbedingungen“ gibt es schon, sie meldet jede neue Fassung",
    "1.18.11": "ob jemand seine Mails nach dem Betreff sortiert, weiß das Gateway nicht",
    "1.18.7": "der bisherige Stand wird übernommen; ob du die interne Signatur anders setzen willst, weiß das Gateway nicht",
    "1.18.6": "ob du den Link zur Hilfe an Leute ohne Firmenkonto gegeben hast, weiß das Gateway nicht",
    "1.18.0": "Zusammenfassung des Stabil-Release: jeder Punkt hat seine Aufgabe bzw. seinen "
              "Grund schon in der Einzelfassung",
    "1.17.224": "eine Wahl des Betreibers; ob er den Betreff in der Portal-Mail haben will, kann keine Prüfung wissen",
    "1.17.223": "nur ein Hinweis, wie ältere Einträge im Änderungsprotokoll zu lesen sind; mit dem Aktualisieren ist es erledigt",
    "1.17.221": "ob ein Mitarbeiter in Outlook selbst signiert, weiß das Gateway erst bei der Mail; dann bekommt der Absender den Weg genannt",
    "1.17.206": "die Aufgabe „ausnahmen-wirkungslos“ gibt es; sie entsteht aus dem Zustand und trägt kein `seit`",
    "1.17.202": "ob jemand in Outlook am PC eine eigene Signatur angelegt hat, weiß das Gateway nicht; der frühere Schalter ist beim Start schon entfernt",
    "1.17.184": "wie 1.17.158: eigene Texte deckt die bestehende Aufgabe zur überarbeiteten Vorgabe ab",
    "1.17.181": "wie 1.17.158: eigene Texte deckt die bestehende Aufgabe zur überarbeiteten Vorgabe ab",
    "1.17.178": "deckt die bestehende Aufgabe „update-dienst“ ab: Sie ist offen, solange der ältere Dienst läuft",
    "1.17.177": "wie 1.17.158: eigene Texte deckt die bestehende Aufgabe zur überarbeiteten Vorgabe ab",
    "1.17.176": "Regeln auf den Betreff legt der Betreiber in Exchange oder Outlook an, das Gateway kennt sie nicht",
    "1.17.169": "ob jemand die Anbindung absichtlich entfernt hat, weiß das Gateway nicht; der Stand steht auf der Seite",
    "1.17.168": "deckt die bestehende Aufgabe „ablauf-ohne-erneuerung“ ab: Sie nennt jedes bald ablaufende Zertifikat ohne laufende Verlängerung",
    "1.17.166": "wie 1.17.158",
    "1.17.164": "wie 1.17.158: eigene Texte deckt die bestehende Aufgabe zur überarbeiteten Vorgabe ab",
    "1.17.158": "eigene Texte deckt die bestehende Aufgabe zur überarbeiteten Vorgabe ab; ob der Link verteilt ist, weiß das Gateway nicht",
    "1.17.154": "deckt die bestehende Aufgabe „notbetrieb-bereit“ ab: Konten ohne eingetragenes Verzeichnis und lokale Postfächer ohne Ziel sind dort offen",
    "1.17.150": "deckt die bestehende Aufgabe „update-dienst“ ab: Sie bleibt offen, solange ein älterer Dienst läuft",
    "1.17.138": "nur die Bitte, zeitnah zu aktualisieren; mit dem Update ist es erledigt",
    "1.17.137": "wie 1.17.125",
    "1.17.132": "wie 1.17.125",
    "1.17.126": "wie 1.17.125",
    "1.17.125": "Neustart des klassischen Outlook beim Anwender; Clients mit altem Add-in-Code meldet Einstellungen → Signatur schon von selbst",
    "1.17.200": "zurückgekommene Mails zeigt das Warteschlangen-Band auf jeder Seite, solange welche liegen; eine Aufgabe doppelte es",
    "1.17.122": "deckt die bestehende Aufgabe „notbetrieb-bereit“ ab: Die Bereitschaft nennt jedes lokale Ziel, dessen Weg noch nie geprüft wurde",
    "1.17.113": "Neustart des klassischen Outlook beim Anwender; Clients mit altem Add-in-Code meldet Einstellungen → Signatur schon von selbst",
    "1.17.103": "„wirkt noch nicht“ steht an der Regel selbst; eine Schlüsselkopie mit altem Passwort meldet die Postfachprüfung",
    "1.17.16": "kein Handgriff nötig: Aktualisieren genügt",
    "1.17.14": "kein Handgriff nötig: Aktualisieren genügt",
    "1.17.13": "kein Handgriff nötig: Aktualisieren genügt; der Neustart übernimmt auch die neue Frist aus docker-compose.yml, die der Update-Dienst ohnehin ausführt",
    "1.17.15": "kein Handgriff nötig: Aktualisieren genügt",
    "1.17.12": "der Key-Vault-Weg im Notbetrieb ist mit 1.17.22 entfallen; die Passphrase ersetzt ihn (Aufgabe „notbetrieb-passphrase“)",
    "1.17.26": "Zu tun nur für Betreiber, die private Mails genutzt haben: #nogw statt #privat — es gibt keine Prüfung, weil die Einstellungen beim Start gesichert und entfernt werden",
    "1.17.22": "der Key-Vault-Weg im Notbetrieb entfällt; bestehende Installationen werden über die Aufgabe „notbetrieb-passphrase“ (seit 1.17.21) auf die Passphrase umgestellt",
    "1.17.19": "nichts zu tun: zusätzliche Befehle zum Kopieren, keine Voraussetzung an einem Fremdsystem",
    "1.17.18": "deckt die bestehenden Aufgaben „addin-fassung“, „addin-knopf-fassung“ und „addin-senden-fassung“ ab: Sie melden die veraltete Katalogfassung und verschwinden mit dem Aktualisieren",
    "1.17.17": "deckt die bestehende Aufgabe „addin-fassung“ ab: Sie vergleicht die installierte mit der aktuellen Fassung des Manifests und verschwindet mit dem Aktualisieren",
    "1.17.9": "deckt die bestehende Aufgabe „notbetrieb-bereit“ ab: Ihr Punkt „Verschlüsselung der Kopie“ bleibt offen, bis die Verschlüsselung eingerichtet und entsperrt ist, und verschwindet danach von selbst",
    "1.17.0": "deckt die bestehende Aufgabe „addin-senden-fassung“ ab: Sie vergleicht die installierte mit der aktuellen Fassung des Manifests und verschwindet mit dem Aktualisieren",
    "1.16.37": "deckt die bestehende Aufgabe „addin-senden-fassung“ ab: Sie vergleicht die installierte mit der aktuellen Fassung des Manifests und verschwindet mit dem Aktualisieren",
    "1.16.34": "deckt die bestehende Aufgabe „addin-senden-fassung“ ab: Sie vergleicht die "
               "installierte mit der aktuellen Fassung des Manifests und verschwindet mit dem Aktualisieren",
    "1.15.163": "Hinweis an die Nutzer (#enc ohne Add-in), keine Einrichtung im Gateway oder Tenant; keine prüfbare Voraussetzung",
    "1.15.160": "deckt dieselben bestehenden Aufgaben ab wie 1.15.148/1.15.149 (Fassung der Symbole im Katalog)",
    "1.15.149": "deckt dieselben bestehenden Aufgaben ab wie 1.15.148 (Fassung der Symbole im Katalog)",
    "1.15.148": "deckt die bestehenden Aufgaben „addin-knopf-fassung“ und die Teams-Katalog-Prüfungen ab: "
                "Sie vergleichen die Fassung aus dem Manifest-Stand (Symbol-Abdruck) mit dem Katalog und "
                "erscheinen von selbst",
    "1.12.104": "Wahl des Betreibers: ob ein Postfach, das nur S/MIME hatte, eine Signatur "
                "bekommen soll, kann das Gateway nicht wissen",
    "1.11.47": "ob ein Diagnosepaket vor dieser Fassung weitergegeben wurde, ist dem Gateway "
               "nicht bekannt; die Hub-Adresse mit http:// meldet das Protokoll beim Senden",
    "1.16.0": "Zusammenfassung des Stabil-Release: jeder Punkt hat seine Aufgabe bzw. seinen "
              "Grund schon in der Einzelfassung (1.15.77, 1.15.147, 1.15.148–1.15.160, 1.15.163, 1.15.171)",
    "1.15.0": "Zusammenfassung des Stabil-Release: jeder Punkt hat seine Aufgabe bzw. seinen "
              "Grund schon in der Einzelfassung (1.14.5, 1.14.6, 1.14.8, 1.14.10)",
    "1.17.215": "Hinweis an die Mitarbeiter, am Gateway ist nichts einzustellen und nichts zu prüfen",
    "1.17.213": "Aktualisieren behebt es; was früher hinausging, kann keine lokale Prüfung zurückholen, das Mailprotokoll zeigt es",
    "1.17.212": "freie Wahl des Betreibers, kein fehlender Schritt: Das Verhalten ist unverändert, nur die Anzeige nennt es jetzt",
    "1.17.209": "deckt die bestehende Aufgabe „vertragsbedingungen“ ab: Sie meldet jede neue Fassung, "
                "der früher zugestimmt wurde.",
    "1.17.73": "deckt die bestehende Aufgabe „vertragsbedingungen“ ab: Sie meldet jede neue Fassung, "
               "der früher zugestimmt wurde.",
    "1.14.10": "deckt die bestehende Aufgabe „vertragsbedingungen“ ab: Sie prüft jede "
              "geltende Fassung (legal_consent.offene_fassungen) und erscheint von selbst, "
              "sobald einer neuen Fassung noch nicht zugestimmt ist",
    "1.14.6": "betrifft VMs, deren Erstinstallation in cloud-init abbrach — dort läuft "
              "kein Gateway, das eine Aufgabe anzeigen könnte",
    "1.12.130": "aufgegebene Zustellfehler — das Zustellfehler-Banner zeigt sie auf JEDER "
                "Seite, solange welche liegen (held_mails.zustellfehler_stand); eine Aufgabe "
                "doppelte nur denselben Befund",
    "1.10.107": "Wahl des Update-Kanals — welcher richtig ist, entscheidet der Betreiber; "
               "keine Prüfung kann eine falsche Wahl erkennen, eine Aufgabe bliebe offen",
    "1.10.84": "einmalige Durchsicht der Admin-Liste — ob ein Eintrag dorthin "
               "gehört, kann keine Prüfung feststellen; eine Aufgabe bliebe für immer offen",
    "1.10.98": "betrifft nur Installationen hinter einer Tenant-Weiterleitung; ob eine "
               "Adresse ein weiterreichendes Gateway ist, kann keine lokale Prüfung "
               "feststellen — ein abgewiesener Absender kann ebenso ein falsch "
               "eingestelltes Gerät sein. Die Abweisungsliste zeigt den Fall bereits",
    "1.12.35": "deckt die bestehende Aufgabe „smime-regeln“ (seit 1.12.34) ab: Sie bleibt "
               "offen, bis der Knopf den Stand gemerkt hat — eine zweite Aufgabe wäre doppelt",
    "1.12.42": "deckt die bestehende Aufgabe „addin-fassung“ (seit 1.11.56) ab: Sie vergleicht "
               "jetzt gegen die frisch bestimmte Soll-Fassung und erscheint damit von selbst",
    "1.12.74": "Knopf-Add-in in Exchange lokal ist freiwillig — ob der Betreiber es dort will, "
               "kann keine Prüfung feststellen; die alte Fassung ließ sich lokal nicht einspielen, "
               "es gibt also keinen Altbestand, den eine Aufgabe finden könnte",
    "1.12.43": "schärft bestehende Prüfungen; Wächter und Regel-Ausnahmen erscheinen über die "
               "Aufgaben „waechter-code“ und „regel-auto-ausnahme“, Rollen und Anmeldung brauchen "
               "eine Graph-Abfrage (Aufgaben sind nur lokal) und stehen in der Abnahme",
}

_KOPF = re.compile(r"^## v(\d+\.\d+\.\d+(?:-beta\.\d+)?)(?![\w.-]).*$", re.M)
_ZU_TUN = re.compile(r"^\*\*Zu tun:\*\*\s*(.*)$", re.M)


def _zu_tun_je_fassung() -> dict[str, str]:
    text = CHANGELOG.read_text("utf-8")
    koepfe = list(_KOPF.finditer(text))
    aus = {}
    for i, m in enumerate(koepfe):
        ver = m.group(1)
        if tuple(int(x) for x in ver.split("-")[0].split(".")) < AB_VERSION:
            continue
        ende = koepfe[i + 1].start() if i + 1 < len(koepfe) else len(text)
        z = _ZU_TUN.search(text, m.end(), ende)
        aus[ver] = z.group(1).strip() if z else ""
    return aus


def _ist_nichts(satz: str) -> bool:
    return satz.lower().startswith("nichts")


def test_jede_aufgabe_ist_eine_abnahmepruefung():
    fremd = [a.kennung for a in aufgaben.AUFGABEN if a.pruefung not in abnahme.PRUEFUNGEN]
    assert not fremd, f"Aufgabe ohne Abnahme-Prüfung (zweite Soll-Funktion?): {fremd}"
    assert len({a.kennung for a in aufgaben.AUFGABEN}) == len(aufgaben.AUFGABEN)


def test_pruefungen_gehen_nicht_ins_netz(monkeypatch):
    versuche = []

    def kein_netz(*a, **kw):
        versuche.append(a)
        raise OSError("kein Netz im Seitenaufbau")
    monkeypatch.setattr(socket.socket, "connect", kein_netz)
    monkeypatch.setattr(socket, "create_connection", kein_netz)
    monkeypatch.setattr(socket, "getaddrinfo", kein_netz)
    for a in aufgaben.AUFGABEN:
        try:
            a.pruefung()
        except Exception:                         # noqa: BLE001 — zählt nur der Netzversuch
            pass
    assert not versuche, "Aufgaben-Prüfung mit Netzabfrage — gehört nur in die Abnahme"


_NETZ = re.compile(r"urllib|socket\.|httpx|requests\.|subprocess|asyncio|_acquire_token|"
                   r"app_token|regel_lesen|_exo_rollen|_oeffentliche_ip|_dns_adressen|"
                   r"_self_fetch")


def _quelltext_mit_helfern(fn, gesehen=None) -> str:
    """Quelltext der Prüfung samt der abnahme-Helfer, die sie ruft."""
    import inspect
    gesehen = gesehen if gesehen is not None else set()
    if fn.__name__ in gesehen:
        return ""
    gesehen.add(fn.__name__)
    quelle = inspect.getsource(fn)
    for name in set(re.findall(r"\b(_\w+)\(", quelle)):
        helfer = getattr(abnahme, name, None)
        if callable(helfer) and getattr(helfer, "__module__", "") == "abnahme" \
                and name != "_punkt":
            quelle += _quelltext_mit_helfern(helfer, gesehen)
    return quelle


def test_pruefungen_rufen_kein_netz_auf():
    """Statisch, weil Laufzeit allein nicht reicht: Eine Netzprüfung bricht im
    Testlauf oft vorher ab (keine Außenadresse eingestellt) und sähe harmlos aus."""
    treffer = {a.kennung: _NETZ.findall(_quelltext_mit_helfern(a.pruefung))
               for a in aufgaben.AUFGABEN}
    assert not any(treffer.values()), f"Netzabfrage in Aufgaben-Prüfung: {treffer}"


def test_jedes_zu_tun_hat_eine_aufgabe():
    zu_tun = _zu_tun_je_fassung()
    assert zu_tun, "keine geprüfte Fassung — der Test wäre still grün"
    mit_aufgabe = {a.seit for a in aufgaben.AUFGABEN if a.seit}
    fehlt = [v for v, satz in zu_tun.items()
             if not _ist_nichts(satz) and v not in mit_aufgabe and v not in OHNE_AUFGABE]
    assert not fehlt, (
        f"„Zu tun“ ohne Aufgabe in aufgaben.AUFGABEN: {fehlt}. Sonst steht es "
        "wieder nur im Changelog. Kann es keine Prüfung geben, mit Grund in "
        "OHNE_AUFGABE eintragen.")


def test_jede_aufgabe_mit_seit_hat_ein_zu_tun():
    zu_tun = _zu_tun_je_fassung()
    falsch = [(a.kennung, a.seit) for a in aufgaben.AUFGABEN
              if a.seit and (a.seit not in zu_tun or _ist_nichts(zu_tun[a.seit]))]
    assert not falsch, f"`seit` zeigt auf keine Fassung mit „Zu tun“: {falsch}"


def _eingerichtet(monkeypatch, wert):
    monkeypatch.setattr(aufgaben, "_eingerichtet", lambda: wert)
    aufgaben.vergessen()


def test_vor_der_einrichtung_leer(monkeypatch):
    _eingerichtet(monkeypatch, False)
    assert aufgaben.offene() == []


def test_offen_und_gescheitert_erscheinen_erledigt_nicht(monkeypatch):
    _eingerichtet(monkeypatch, True)

    def kaputt():
        raise RuntimeError("Datei weg")
    monkeypatch.setattr(aufgaben, "AUFGABEN", (
        aufgaben.Aufgabe("ok", "Ok erledigen", lambda: abnahme._punkt("A", abnahme.OK), "/a"),
        aufgaben.Aufgabe("offen", "Offen erledigen", lambda: abnahme._punkt("B", abnahme.OFFEN, "fehlt"), "/b"),
        aufgaben.Aufgabe("dringend", "Dringend erledigen", lambda: abnahme._punkt("C", abnahme.OFFEN, "x"), "/c",
                         dringend=True),
        aufgaben.Aufgabe("kaputt", "Kaputt erledigen", kaputt, "/d"),
    ))
    liste = aufgaben.offene()
    assert [a["kennung"] for a in liste] == ["dringend", "offen", "kaputt"]
    assert "Datei weg" in liste[2]["befund"]
    # Titel ist die Tätigkeit, nicht der Name der Prüfung („B“).
    assert liste[1]["titel"] == "Offen erledigen"
    aufgaben.vergessen()


def _pruefungsnamen() -> set[str]:
    """Alle festen Namen, die abnahme._punkt bekommt — direkt oder über `name = "…"`."""
    import ast
    baum = ast.parse(Path(abnahme.__file__).read_text(encoding="utf-8"))
    namen = set()
    for knoten in ast.walk(baum):
        if (isinstance(knoten, ast.Assign) and isinstance(knoten.value, ast.Constant)
                and any(getattr(z, "id", None) == "name" for z in knoten.targets)):
            namen.add(knoten.value.value)
        if (isinstance(knoten, ast.Call) and getattr(knoten.func, "id", None) == "_punkt"
                and knoten.args and isinstance(knoten.args[0], ast.Constant)):
            namen.add(knoten.args[0].value)
    return {n for n in namen if isinstance(n, str)}


def test_titel_ist_eine_taetigkeit_nicht_der_pruefungsname():
    """Der Prüfungsname beschreibt den Sollzustand („Bypass-Wächter aktuell“).
    Über einer OFFENEN Aufgabe liest er sich wie eine Erfolgsmeldung."""
    namen = _pruefungsnamen()
    assert "Bypass-Wächter aktuell" in namen          # der Suchlauf greift
    for a in aufgaben.AUFGABEN:
        assert a.titel.strip(), a.kennung
        if a.kennung != "vertragsbedingungen":        # Name ist dort schon die Tätigkeit
            assert a.titel not in namen, (a.kennung, a.titel)


def test_stempel_folgt_dem_befund():
    a = aufgaben._stempel({"befund": "2 Schlüssel im Klartext"})
    assert a == aufgaben._stempel({"befund": "2 Schlüssel im Klartext"})
    assert a != aufgaben._stempel({"befund": "3 Schlüssel im Klartext"})


def _seite(monkeypatch, liste, rolle="admin"):
    monkeypatch.setattr(aufgaben, "offene", lambda: liste)
    req = SimpleNamespace(state=SimpleNamespace(user_role=rolle, angemeldet=True), url=SimpleNamespace(path="/"))
    return deps.templates.env.get_template("base.html").render(request=req, active="")


_EINE = {"kennung": "smime-schluessel", "titel": "S/MIME-Schlüssel", "befund": "2 <b>roh</b>",
         "zu_tun": "Passwort setzen", "link": "/settings/smime#schluesselablage",
         "dringend": True, "seit": "1.10.82", "stempel": "abc"}


def test_kopfleiste_und_banner(monkeypatch):
    html = _seite(monkeypatch, [_EINE, {**_EINE, "kennung": "b", "dringend": False}])
    assert 'aria-label="Offene Aufgaben: 2"' in html
    assert html.count('class="aufgabe-banner"') == 1          # nur die dringende
    assert 'data-aufgabe="smime-schluessel:abc" hidden' in html
    assert '/settings/smime#schluesselablage' in html
    assert "<b>roh</b>" not in html and "&lt;b&gt;roh" in html
    assert "seit v1.10.82" in html


def test_ohne_aufgaben_kein_banner_aber_erreichbar(monkeypatch):
    html = _seite(monkeypatch, [])
    assert 'id="aufgaben-btn"' in html and 'class="aufgabe-banner"' not in html
    assert "Nichts offen" in html


def test_bearbeiter_sieht_keinen_sammelpunkt(monkeypatch):
    html = _seite(monkeypatch, [_EINE], rolle="editor")
    assert 'id="aufgaben-btn"' not in html and 'class="aufgabe-banner"' not in html


@pytest.mark.parametrize("link", sorted({a.link for a in aufgaben.AUFGABEN}))
def test_links_zeigen_auf_vorhandene_anker(link):
    pfad, _, anker = link.partition("#")
    if not anker:
        return
    vorlagen = Path(__file__).resolve().parent.parent / "app/webui/templates"
    if not pfad:
        # Reiner Anker: öffnet einen Dialog aus base.html auf jeder Seite.
        assert f'a[href="#{anker}"]' in (vorlagen / "base.html").read_text("utf-8")
        return
    datei = {"/setup": "setup.html", "/settings": "settings.html", "/smime": "smime.html", "/relay": "relay.html",
             "/settings/betrieb": "betrieb.html", "/log/warteschlange": "warteschlange.html",
             "/settings/exchange-lokal": "exchange_lokal.html", "/notbetrieb": "notbetrieb.html",
             "/mailboxes": "mailboxes.html",
             "/settings/smime": "settings_smime.html",
             "/settings/connect": "settings_connect.html",
             "/debug": "debug.html",
             "/settings/routing": "settings_routing.html"}[pfad]
    text = (vorlagen / datei).read_text("utf-8")        # samt der Teilvorlagen der Seite
    text += "".join((vorlagen / n).read_text("utf-8") for n in re.findall(r'include "(_(?:betrieb|mailfluss|karte)_\w+\.html)"', text))
    text += (vorlagen / "_sicherung.html").read_text("utf-8") if '"_sicherung.html"' in text else ""
    assert f'id="{anker}"' in text


# ── Aufgabe, die gerade im Hintergrund erledigt wird (v1.10.85) ──────────────

def test_laufende_aufgabe_wird_als_laufend_gemeldet(monkeypatch):
    _eingerichtet(monkeypatch, True)
    offen = lambda: abnahme._punkt("A", abnahme.OFFEN, "Secret da")       # noqa: E731
    kaputt = lambda: 1 / 0                                                 # noqa: E731
    monkeypatch.setattr(aufgaben, "AUFGABEN", (
        aufgaben.Aufgabe("laeuft", "Laeuft erledigen", offen, "/a", dringend=True, laeuft=lambda: True),
        aufgaben.Aufgabe("still", "Still erledigen", offen, "/b", dringend=True),
        aufgaben.Aufgabe("unklar", "Unklar erledigen", offen, "/c", laeuft=kaputt),
    ))
    zustand = {a["kennung"]: a["laeuft"] for a in aufgaben.offene()}
    assert zustand == {"laeuft": True, "still": False, "unklar": False}
    aufgaben.vergessen()


def test_laufende_aufgabe_zeigt_fortschritt_statt_banner(monkeypatch):
    html = _seite(monkeypatch, [{**_EINE, "laeuft": True}])
    assert 'class="aufgabe-banner"' not in html
    assert 'class="aufgabe-laeuft"' in html                   # laeuftZeigen() füllt es
    assert "querySelectorAll('.aufgabe-laeuft')" in html and "Wird gerade erledigt" in html
    assert "Passwort setzen" not in html                     # kein „Zu tun“ mehr
    assert 'aria-label="Offene Aufgaben: 1"' in html         # bleibt erreichbar


def test_zertifikat_aufgabe_kennt_den_abbau():
    a = {x.kennung: x for x in aufgaben.AUFGABEN}["zertifikat-anmeldung"]
    assert a.laeuft is aufgaben._zertifikat_abbau_laeuft


# ── Kennwort und Lizenz (v1.10.86, vorher Hinweise nur auf der Übersicht) ────

def test_admin_passwort(monkeypatch):
    from webui import hilfen
    monkeypatch.setattr(hilfen, "_password_change_required", lambda: True)
    assert abnahme._admin_passwort()["zustand"] == abnahme.OFFEN
    monkeypatch.setattr(hilfen, "_password_change_required", lambda: False)
    assert abnahme._admin_passwort()["zustand"] == abnahme.OK


@pytest.mark.parametrize("lizenziert,anzahl,grenze,offen", [
    (False, 100, 100, False), (False, 101, 100, True),
    (True, 30, 25, True), (True, 500, 0, False)])
def test_fair_use(monkeypatch, lizenziert, anzahl, grenze, offen):
    import license as lic
    monkeypatch.setattr(lic, "fair_use_state", lambda: {
        "licensed": lizenziert, "count": anzahl, "limit": grenze,
        "exceeded": grenze > 0 and anzahl > grenze})
    p = abnahme._fair_use()
    assert (p["zustand"] == abnahme.OFFEN) is offen
    if offen:
        assert str(anzahl) in p["befund"] and str(grenze) in p["befund"]


# ── TLS-Zertifikat (v1.10.92, vorher Hinweis nur auf der Übersicht) ──────────

def _zertifikat(pfad, tage):
    from datetime import datetime, timedelta, timezone
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID
    schluessel = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "gw.example")])
    jetzt = datetime.now(timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
         .public_key(schluessel.public_key()).serial_number(1)
         .not_valid_before(jetzt - timedelta(days=60))
         .not_valid_after(jetzt + timedelta(days=tage, hours=12))
         .sign(schluessel, hashes.SHA256()))
    pfad.write_bytes(c.public_bytes(serialization.Encoding.PEM))


@pytest.mark.parametrize("tage,schwelle,zustand", [
    (40, 30, "ok"), (25, 30, "offen"),        # Schwelle aus LE_RENEW_DAYS, nicht fest 14
    (10, None, "offen"), (20, None, "ok"),    # ohne Einstellung: 14
    (-3, 30, "offen")])
def test_tls_schwelle_wie_die_erneuerung(tmp_path, monkeypatch, tage, schwelle, zustand):
    import config
    import settings_store
    _zertifikat(tmp_path / "tls.pem", tage)
    monkeypatch.setattr(config, "SMTP_TLS_CERT", str(tmp_path / "tls.pem"))
    monkeypatch.setattr(settings_store, "get",
                        lambda k, d=None: schwelle if k == "LE_RENEW_DAYS" else d)
    p = abnahme._tls()
    assert p["zustand"] == {"ok": abnahme.OK, "offen": abnahme.OFFEN}[zustand], p
    if tage < 0:
        assert "abgelaufen" in p["befund"]


def test_tls_ist_eine_dringende_aufgabe():
    a = {x.kennung: x for x in aufgaben.AUFGABEN}["tls-zertifikat"]
    assert a.pruefung is abnahme._tls and a.dringend
