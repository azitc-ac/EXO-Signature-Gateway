"""Die Relay-Kacheln und das Mail-Protokoll zählen dieselben Einlieferungen gleich.

Das EXO SMTP Relay rechnet seine Kacheln aus dem Mail-Protokoll, das Gateway aus eigenen Zählern (relay_stats). Damit
„letzte 30 Tage“ an beiden Orten dasselbe heißt, läuft hier EINE Folge von Einlieferungen durch den echten Handler; die
Zähler werden mit einer Auswertung der Protokollzeilen verglichen, die nach den Regeln des Relays zählt:

  Angenommen   eine Mail je positiv quittierter Einlieferung, gleich wie viele Empfänger
  mit TLS      davon über eine verschlüsselte Verbindung
  nach außen   davon mit mindestens einem Empfänger außerhalb der bekannten Adressen
  Abgelehnt    jede andere Antwort auf eine Einlieferung eines zugelassenen Geräts oder Logins, je Versuch
  Zeitraum     gleitend N × 24 Stunden, auf die Sekunde, ohne Tagesgrenze und Zeitzone
  Geräte / Abgewiesene Geräte   jetziger Stand beider Listen, je Adresse einmal
"""
import asyncio
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import exo_mailboxes
import handler
import mail_audit
import reinject
import relay_hosts
import relay_stats
import smtp_acl
import smtp_relay
from test_zusatz_ohne_signatur import _Umschlag, anlage  # noqa: F401

VON, INNEN, INNEN2, AUSSEN = "scanner@firma.at", "max.mustermann@firma.at", "empfang@firma.at", "kunde@extern.example"
A, B, FREMD = "10.99.0.7", "10.99.0.8", "10.99.0.99"
_ECHT_LOG_EVENT = mail_audit.log_event                            # `anlage` ersetzt es
BEKANNT = {VON, INNEN, INNEN2}
LOGIN = {"login": "ERP", "name": "ERP", "absender": VON, "extern": True}
JETZT = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
ROH = (f"From: {VON}\r\nTo: {INNEN}\r\nSubject: Scan\r\nMessage-ID: <s@firma.at>\r\n\r\nHallo\r\n").encode()


class _Uhr(datetime):
    jetzt = JETZT

    @classmethod
    def now(cls, tz=None):
        return cls.jetzt if tz else cls.jetzt.replace(tzinfo=None)


@pytest.fixture
def lauf(anlage, tmp_path, monkeypatch):                                             # noqa: F811
    monkeypatch.setattr(mail_audit, "log_event", _ECHT_LOG_EVENT)
    for modul, name in ((relay_stats, "rs.db"), (relay_hosts, "rh.db"), (mail_audit, "ma.db")):
        monkeypatch.setattr(modul, "DB_PATH", tmp_path / name)
    monkeypatch.setattr(mail_audit, "_initialised", False)
    mail_audit.init_db()
    monkeypatch.setattr(_Uhr, "jetzt", JETZT)
    monkeypatch.setattr(mail_audit, "datetime", _Uhr)
    monkeypatch.setattr(relay_stats, "_jetzt", lambda: _Uhr.jetzt)
    monkeypatch.setattr(relay_hosts, "_jetzt", lambda: _Uhr.jetzt)
    monkeypatch.setattr(exo_mailboxes, "known_addresses", lambda: set(BEKANNT))
    monkeypatch.setattr(smtp_relay, "_eigene_domaenen", lambda: {"firma.at"})
    monkeypatch.setattr(smtp_acl, "is_allowed", lambda ip: False)
    anlage.update(SMTP_RELAY_ENABLED=True, REINJECT_MODE="smtp", MAILBOX_CONFIG={}, FALLBACK_ON_ERROR=True)
    relay_hosts.speichern(A, extern=True)
    relay_hosts.speichern(B, extern=False)

    def einliefern(vor: timedelta, ip, an, tls=False, login=None, von=VON, stoerung=False):
        _Uhr.jetzt = JETZT - vor
        sitzung = SimpleNamespace(peer=(ip, 1), ssl=object() if tls else None, host_name="x", authenticated=bool(login),
                                  auth_data={**login, "tls": tls} if login else None)
        u = _Umschlag(ROH)
        u.mail_from, u.rcpt_tos = von, list(an)
        with monkeypatch.context() as m:
            if stoerung:
                m.setattr(reinject, "send", _gestoert)
            antwort = str(asyncio.run(handler.SignatureHandler().handle_DATA(None, sitzung, u)))
        _Uhr.jetzt = JETZT
        return antwort[:3]
    return einliefern


def _gestoert(*_a, **_k):
    raise ConnectionError("Exchange nicht erreichbar")


# Ausgang je Protokollzeile. Eine Mail kann mehrere Zeilen haben (Fehler, dann Zustellung des Originals): Es zählt die
# letzte je Einlieferung. Alles, was hier nicht steht, ist eine Annahme.
_NICHT_ANGENOMMEN = {"relay_abgelehnt", "error"}


def aus_protokoll(tage: int) -> dict:
    """Kacheln aus den Protokollzeilen, nach den Regeln des EXO SMTP Relay (siehe oben). Kennt relay_stats nicht."""
    grenze = (JETZT - timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with sqlite3.connect(mail_audit.DB_PATH) as c:
        c.row_factory = sqlite3.Row
        zeilen = c.execute("SELECT * FROM mail_log WHERE relay_ip IS NOT NULL AND ts >= ? ORDER BY id", (grenze,)).fetchall()
    mails = {(z["ts"], z["relay_ip"], z["recipients"]): z for z in zeilen}.values()
    gut = [z for z in mails if z["action"] not in _NICHT_ANGENOMMEN]
    return {"zugestellt": len(gut), "tls": sum(z["tls"] == 1 for z in gut), "klartext": sum(z["tls"] == 0 for z in gut),
            "extern": sum(any(e.lower() not in BEKANNT for e in json.loads(z["recipients"])) for z in gut),
            "abgelehnt": len(mails) - len(gut)}


STUNDE, TAG, SEKUNDE = timedelta(hours=1), timedelta(days=1), timedelta(seconds=1)

FOLGE = [
    # (vor, Gerät, Empfänger, Zusatz, erwartete Antwort)
    (STUNDE, A, [INNEN], {"tls": True}, "250"),
    (2 * STUNDE, A, [INNEN, INNEN2, AUSSEN], {}, "250"),              # mehrere Empfänger: eine Mail
    (3 * STUNDE, A, [INNEN, INNEN2], {"tls": True}, "250"),
    (4 * STUNDE, B, [AUSSEN], {}, "550"),                             # Zielgrenze
    (4 * STUNDE + SEKUNDE, B, [AUSSEN], {"tls": True}, "550"),        # Wiederholung zählt je Versuch
    (5 * STUNDE, A, [INNEN], {"von": "wer@fremd.example"}, "550"),    # Absendergrenze
    (6 * STUNDE, A, [INNEN], {"stoerung": True}, "451"),              # Verarbeitung gescheitert ...
    (6 * STUNDE - 5 * SEKUNDE, A, [INNEN], {}, "250"),                # ... und erfolgreich wiederholt
    (7 * STUNDE, "10.99.0.60", [AUSSEN], {"login": LOGIN, "tls": True}, "250"),
    (8 * STUNDE, "10.99.0.60", [AUSSEN], {"login": LOGIN, "von": "wer@fremd.example"}, "553"),
    (9 * STUNDE, FREMD, [INNEN], {}, "554"),                          # nicht eingetragen: nur „Abgewiesen“
    (13 * STUNDE, A, [INNEN], {}, "250"),                             # gestern nach UTC, trotzdem in 24 Stunden
    # Ränder der Zeiträume, je eine Sekunde davor und danach
    *[(tage * TAG + d * SEKUNDE, A, [AUSSEN], {"tls": d < 0}, "250") for tage in (1, 7, 30, 90) for d in (-1, 1)],
]


@pytest.fixture
def folge(lauf):
    for vor, ip, an, zusatz, soll in FOLGE:
        assert lauf(vor, ip, an, **zusatz) == soll, (vor, ip, an, zusatz)
    return lauf


def _kacheln(tage):
    k = relay_stats.kacheln(tage)
    return {f: k[f] for f in ("zugestellt", "tls", "klartext", "extern", "abgelehnt")}


@pytest.mark.parametrize("tage,zugestellt", [(1, 7), (7, 9), (30, 11), (90, 13)])
def test_kacheln_gleich_protokoll(folge, tage, zugestellt):
    assert _kacheln(tage) == aus_protokoll(tage)
    assert _kacheln(tage)["zugestellt"] == zugestellt and _kacheln(tage)["abgelehnt"] == 5


def test_geraete_und_abgewiesene_sind_der_jetzige_stand(folge):
    for tage in (1, 90):
        k = relay_stats.kacheln(tage)
        # A und B eingetragen; an einer Grenze gescheitert: A, B; nicht eingetragen: FREMD. Das Login steht nirgends.
        assert (k["geraete"], k["abgewiesen"]) == (2, 3)
    assert {z["ip"] for z in relay_hosts.abgewiesene()} == {A, B, FREMD}


def test_zahlen_je_geraet_und_login_ergeben_die_summe(folge):
    e = relay_stats.empfang(90)
    for feld in relay_stats.EMPFANG_FELDER:
        assert sum(g[feld] for g in e["geraete"].values()) == e["gesamt"][feld], feld
    assert e["logins"] == {"erp": {"tls": 1, "klartext": 0, "intern": 0, "extern": 1, "abgelehnt": 1}}
    assert e["gesamt"]["intern"] + e["gesamt"]["extern"] == relay_stats.kacheln(90)["zugestellt"]


def test_verdichten_aendert_keine_kachel(folge):
    vorher = [relay_stats.kacheln(t) for t in (1, 7, 30, 90)]
    lauf, summe = folge, relay_stats.kacheln(360)["zugestellt"]
    lauf(100 * TAG, A, [INNEN])
    lauf(100 * TAG + SEKUNDE, A, [INNEN])
    relay_stats.aufraeumen()
    lauf(100 * TAG + 2 * SEKUNDE, A, [INNEN])                # Tageszeile besteht schon (Tag der Umstellung)
    for _ in range(2):                                       # ein weiterer Lauf zählt nichts doppelt
        relay_stats.aufraeumen()
    assert [relay_stats.kacheln(t) for t in (1, 7, 30, 90)] == vorher
    assert relay_stats.kacheln(360)["zugestellt"] == summe + 3
    with relay_stats._conn() as c:
        alt = [z["tag"] for z in c.execute("SELECT tag FROM empfang WHERE tag < ?", ((JETZT - 95 * TAG).strftime("%Y-%m-%d"),))]
    assert len(alt) == 1 and len(alt[0]) == 10


def test_tage_vor_der_erfassung_zaehlen_als_angenommen(lauf):
    """Bestand: Tageszähler ohne Angabe zu TLS und Ziel gehen nicht verloren."""
    lauf(2 * TAG, A, [INNEN], tls=True)
    with relay_stats._conn() as c:
        c.execute("INSERT INTO tage (ip, tag, anzahl, bytes) VALUES (?,?,5,10)", (A, (JETZT - 5 * TAG).strftime("%Y-%m-%d")))
    k = relay_stats.kacheln(30)
    assert (k["zugestellt"], k["tls"], k["klartext"]) == (6, 1, 0)
    assert relay_stats.kacheln(3)["zugestellt"] == 1
    seit = relay_stats.empfang(30)["erfasst_seit"]
    assert f"seit dem {JETZT - 2 * TAG:%d.%m.%Y}" in relay_stats.erfasst_hinweis(30, seit)
    assert relay_stats.erfasst_hinweis(1, seit) == "" and "ab jetzt" in relay_stats.erfasst_hinweis(1, "")


def test_letzte_mail_nur_nach_annahme(lauf):
    lauf(STUNDE, A, [INNEN], stoerung=True)
    assert relay_hosts.host(A)["letzte_mail"] == ""
    lauf(STUNDE, A, [INNEN], tls=True)
    assert relay_hosts.host(A)["letzte_mail"] and relay_hosts.host(A)["letzte_tls"] == 1
