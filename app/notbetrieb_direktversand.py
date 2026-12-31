"""Direktversand als Teil der Betriebsrolle „Nur Notbetrieb“.

Im Notfall liefert das Gateway ausgehende Post selbst an die MX der Empfänger (Postfix, `direktversand`). Ein
Gateway, das nur den Ausfallschutz hält, hat keinen anderen Weg nach außen — deshalb gehört der Direktversand zum
Baustein und wird mit ihm eingerichtet. Vorher wird GEPRÜFT (nichts geändert), ob Empfänger die Post annehmen
würden: ausgehender Port 25, Ausgangsadresse, SPF der Absenderdomäne, PTR samt Vorwärtsauflösung, HELO-Name.

Die Prüfungen selbst liegen in `direktversand` (`port25_test`, `dns_pruefen`) — hier werden sie nur zu Punkten mit
nächstem Schritt zusammengeführt, in derselben Form wie die Bereitschaft des Notbetriebs.
"""
from __future__ import annotations

import abnahme
import direktversand
import settings_store


def _p(name: str, zustand: str, befund: str, zu_tun: str = "") -> dict:
    return {"name": name, "zustand": zustand, "befund": befund, "zu_tun": zu_tun}


def vorabpruefung(domain: str, aussen_ip: str = "", helo: str = "") -> dict:
    """{punkte, bereit}. Liest nur (Verbindung zu fremden MX ohne Mail, öffentliches DNS). Geprüft wird, was
    eingegeben ist (Adresse, HELO-Name), noch nicht gespeichert; leer = der gespeicherte bzw. vorgegebene Wert."""
    domain = (domain or "").strip().lower()
    ip = (aussen_ip or settings_store.get("DIREKT_AUSSEN_IP") or "").strip()
    punkte: list[dict] = []

    p25 = direktversand.port25_test()
    punkte.append(_p("Ausgehender Port 25", abnahme.OK if p25.get("ok") else abnahme.OFFEN,
                     f"{p25.get('host')} antwortet." if p25.get("ok") else (p25.get("error") or "gesperrt"),
                     "" if p25.get("ok") else "Firewall/Provider: ausgehend Port 25 freigeben — sonst nur Smarthost."))
    if not ip:
        punkte.append(_p("Öffentliche Ausgangsadresse", abnahme.OFFEN, "Nicht eingetragen.",
                         "Die öffentliche IPv4-Adresse dieses Gateways eintragen; SPF und PTR hängen daran."))
    if not domain:
        punkte.append(_p("Absenderdomäne", abnahme.OFFEN, "Keine Domäne angegeben.",
                         "Die Domäne angeben, die im Notfall als Absender erscheint."))
    if ip and domain:
        punkte += _dns_punkte(domain, ip, (helo or "").strip())
    return {"punkte": punkte,
            "bereit": all(q["zustand"] in (abnahme.OK, abnahme.ENTFAELLT) for q in punkte)}


def _dns_punkte(domain: str, ip: str, helo: str = "") -> list[dict]:
    """SPF, PTR und HELO für die ANGEFRAGTE Adresse (noch nicht gespeichert) — mit denselben Bausteinen wie
    `direktversand.dns_pruefen`, das nur die gespeicherte Adresse kennt."""
    import dns.resolver
    import dns.reversename
    try:
        helo = helo or direktversand._helo() or ""
        spf_alle = [t for t in direktversand._txt(domain) if t.lower().split()[:1] == ["v=spf1"]]
        urteil = direktversand.spf_auswerten(domain, ip, helo)
    except Exception as exc:                                        # noqa: BLE001
        return [_p("DNS-Prüfung", abnahme.UNBEKANNT, f"nicht möglich: {str(exc)[:150]}")]
    punkte = []
    if len(spf_alle) > 1:
        punkte.append(_p("SPF", abnahme.OFFEN, "Mehrere SPF-Einträge — das ist ein Fehler (RFC 7208).",
                         "Zu einem Eintrag zusammenführen."))
    elif urteil["erlaubt"] is True:
        punkte.append(_p("SPF", abnahme.OK, f"{ip} ist für {domain} erlaubt."))
    else:
        soll = direktversand._spf_empfehlung(spf_alle[0] if spf_alle else "", ip)
        punkte.append(_p("SPF", abnahme.OFFEN,
                         f"{ip} ist für {domain} nicht erlaubt ({urteil.get('ergebnis') or 'kein Eintrag'}).",
                         (f"DNS-TXT für {domain}: {soll}") if soll else f"{ip} im SPF-Eintrag von {domain} ergänzen (ip4:{ip})."))
    name, vorwaerts, fehler = "", False, ""
    try:
        name = str(dns.resolver.resolve(dns.reversename.from_address(ip), "PTR", lifetime=5)[0]).rstrip(".")
        vorwaerts = ip in {str(r) for r in dns.resolver.resolve(name, "A", lifetime=5)}
    except Exception as exc:                                        # noqa: BLE001
        fehler = str(exc)[:150]
    if name and vorwaerts:
        punkte.append(_p("PTR (Rückwärtsauflösung)", abnahme.OK, f"{ip} → {name}, löst vorwärts zurück auf."))
    else:
        punkte.append(_p("PTR (Rückwärtsauflösung)", abnahme.OFFEN,
                         fehler or (f"{ip} → {name}, aber der Name löst nicht auf {ip} auf." if name else "Kein PTR-Eintrag."),
                         "Beim Provider den PTR der Ausgangsadresse auf den HELO-Namen setzen lassen."))
    if name and name.lower() == helo.lower():
        punkte.append(_p("HELO-Name", abnahme.OK, f"„{helo}“ entspricht dem PTR."))
    else:
        punkte.append(_p("HELO-Name", abnahme.OFFEN, f"„{helo or '—'}“ weicht vom PTR „{name or '—'}“ ab.",
                         "HELO-Name auf den PTR-Namen setzen (Direktversand → HELO)."))
    return punkte


def einrichten(domain: str, aussen_ip: str, helo: str = "") -> dict:
    """Schaltet den Direktversand (Betriebsart MX) ein und trägt Adresse und HELO ein. Vorher MUSS ausgehender
    Port 25 offen sein (`direktversand.speichern` verweigert sonst). Die DNS-Punkte sind kein Hindernis, sondern
    die Liste dessen, was vor dem Ernstfall noch zu tun ist — sie stehen in der Bereitschaft."""
    e = direktversand.einstellungen()
    if e["aktiv"] and e["modus"] == "smarthost":
        raise ValueError("Der Direktversand läuft bereits über einen Smarthost — dafür gibt es hier nichts einzurichten.")
    direktversand.speichern({"aktiv": True, "modus": "mx", "helo": (helo or e["helo"]).strip(),
                             "aussen_ip": aussen_ip.strip(), "smarthost": e["smarthost"],
                             "smarthost_port": e["smarthost_port"], "smarthost_user": e["smarthost_user"]})
    return {"einstellungen": direktversand.einstellungen(), "pruefung": vorabpruefung(domain, aussen_ip, helo)}
