"""Tests mit ECHTEN Anfragen an parlament.gv.at.

Sie laufen nicht automatisch (brauchen Internet und belasten den Server).
Starten mit:   uv run pytest -m live

Die Beispiele sind bewusst abgeschlossene Vorgänge, die sich nicht mehr ändern.
"""

import pytest

from parlament_mcp.server import server

pytestmark = pytest.mark.live


async def rufe(name, args):
    ergebnis = await server.call_tool(name, args)
    assert not ergebnis.is_error, ergebnis.content
    return ergebnis.structured_content


async def test_suche_gewerbeordnung():
    r = await rufe("gegenstaende_suchen", {"stichwort": "Gewerbeordnung Kesselanlagen"})
    nummern = [e["nummer"] for e in r["ergebnisse"]]
    assert "252 d.B." in nummern
    assert all(e["quelle"].startswith("https://www.parlament.gv.at/gegenstand/") for e in r["ergebnisse"])


async def test_gesetz_mit_bundesgesetzblatt():
    r = await rufe("gegenstand_abrufen", {"link": "/gegenstand/XXVIII/I/252"})
    assert r["titel"].startswith("Gewerbeordnung")
    assert any("89/2025" in b["titel"] for b in r["bundesgesetzblatt"])
    assert len(r["ablauf"]) > 5


async def test_abstimmung_nach_fraktionen():
    r = await rufe("abstimmung_abrufen", {"link": "/gegenstand/XXVIII/I/252"})
    assert r["abstimmung_fraktionen"]["dagegen"] == ["FPÖ"]
    assert any("dritter Lesung" in s["text"] for s in r["abstimmungen_im_ablauf"])


async def test_antrag_aus_voriger_periode():
    # Entschließungsantrag aus der XXVII. GP (Beispiel aus der Parlaments-Doku)
    r = await rufe("gegenstand_abrufen", {"link": "/gegenstand/XXVII/A/704"})
    assert r["gesetzgebungsperiode"] == "XXVII"
    assert r["quelle"] == "https://www.parlament.gv.at/gegenstand/XXVII/A/704"


async def test_abgeordnete_und_person():
    r = await rufe("abgeordnete_suchen", {"name": "Bures"})
    assert r["anzahl_treffer"] >= 1
    person = await rufe("person_abrufen", {"person": r["ergebnisse"][0]["quelle"]})
    assert person["name"] == "Doris Bures"
    assert "kontakt" not in person


async def test_fraktionen_nationalrat():
    r = await rufe("fraktionen_uebersicht", {"gremium": "NR"})
    assert r["mitglieder_gesamt"] == sum(f["mitglieder"] for f in r["fraktionen"])
    assert 170 <= r["mitglieder_gesamt"] <= 183  # 183 Sitze, kurz unbesetzte möglich
