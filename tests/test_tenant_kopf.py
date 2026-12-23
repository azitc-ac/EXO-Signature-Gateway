"""Tenant-Kennung: einmal gelesen, bei widersprüchlichen Köpfen nie der erste Wert."""
import email
from pathlib import Path

import pytest

import tenant_kopf

A, B = "aaaaaaaa-1111-2222-3333-444444444444", "bbbbbbbb-1111-2222-3333-444444444444"
APP = Path(__file__).resolve().parent.parent / "app"


@pytest.mark.parametrize("werte,soll", [([], ""), ([A], A), ([A.upper() + " "], A), ([A, A.upper()], A), ([A, B], tenant_kopf.MEHRDEUTIG),
                                        ([B, A], tenant_kopf.MEHRDEUTIG), ([A, ""], tenant_kopf.MEHRDEUTIG)])
def test_lesen(werte, soll):
    m = email.message_from_string("".join(f"{tenant_kopf.KOPF}: {w}\r\n" for w in werte) + "Subject: x\r\n\r\nText")
    assert tenant_kopf.lesen(m) == soll


def test_mehrdeutig_ist_weder_eigen_noch_ein_ziel():
    import domain_routing
    assert not domain_routing.route_fuer_tenant(tenant_kopf.MEHRDEUTIG)


def test_eine_lesestelle():
    """`msg.get` liefert nur den ersten von mehreren Köpfen."""
    for p in APP.rglob("*.py"):
        if p.name != "tenant_kopf.py":
            text = p.read_text(encoding="utf-8")
            assert '.get("X-MS-Exchange-CrossTenant-Id")' not in text, p.name
