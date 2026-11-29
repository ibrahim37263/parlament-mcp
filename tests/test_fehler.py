"""Tests für die Fehlerbehandlung. Das Internet wird hier mit 'respx'
nachgespielt, damit wir Fehler (Zeitüberschreitung, 404, kaputtes JSON)
gezielt auslösen können."""

import httpx
import pytest
import respx

from parlament_mcp.client import (
    ParlamentClient,
    ParlamentFehler,
    pruefe_gegenstand_pfad,
    pruefe_gp,
)
from parlament_mcp.server import server

BASIS = "https://www.parlament.gv.at"


# ---------- Eingaben prüfen ----------

@pytest.mark.parametrize("eingabe, erwartet", [
    ("XXVIII", "XXVIII"),
    ("xxvii", "XXVII"),
    ("XXVIII. GP", "XXVIII"),
    ("28", "XXVIII"),
    ("27", "XXVII"),
])
def test_gp_gueltig(eingabe, erwartet):
    assert pruefe_gp(eingabe) == erwartet


@pytest.mark.parametrize("eingabe", ["", "abc", "XXVIII; DROP", "0"])
def test_gp_ungueltig(eingabe):
    with pytest.raises(ParlamentFehler):
        pruefe_gp(eingabe)


@pytest.mark.parametrize("eingabe", [
    "https://www.parlament.gv.at/gegenstand/XXVIII/I/252",
    "https://www.parlament.gv.at/gegenstand/XXVIII/I/252?selectedStage=101",
    "/gegenstand/XXVIII/I/252/",
    "gegenstand/XXVIII/I/252",
])
def test_pfad_gueltig(eingabe):
    assert pruefe_gegenstand_pfad(eingabe) == "/gegenstand/XXVIII/I/252"


@pytest.mark.parametrize("eingabe", [
    "https://example.com/gegenstand/XXVIII/I/252",
    "/person/145",
    "/gegenstand/../../etwas",
    "",
])
def test_pfad_ungueltig(eingabe):
    with pytest.raises(ParlamentFehler):
        pruefe_gegenstand_pfad(eingabe)


# ---------- Antworten des Servers ----------

@respx.mock
async def test_404_wird_verstaendlich():
    respx.get(f"{BASIS}/gegenstand/XXVIII/I/999").mock(return_value=httpx.Response(404))
    with pytest.raises(ParlamentFehler, match="gibt es .* nicht"):
        await ParlamentClient().gegenstand("/gegenstand/XXVIII/I/999")


@respx.mock
async def test_serverfehler():
    respx.get(f"{BASIS}/person/1").mock(return_value=httpx.Response(503))
    with pytest.raises(ParlamentFehler, match="503"):
        await ParlamentClient().person(1)


@respx.mock
async def test_zeitueberschreitung():
    respx.get(f"{BASIS}/person/1").mock(side_effect=httpx.ReadTimeout("zu langsam"))
    with pytest.raises(ParlamentFehler, match="nicht rechtzeitig"):
        await ParlamentClient().person(1)


@respx.mock
async def test_kein_json():
    respx.get(f"{BASIS}/person/1").mock(return_value=httpx.Response(200, text="<html>Wartung</html>"))
    with pytest.raises(ParlamentFehler, match="keine gültigen JSON"):
        await ParlamentClient().person(1)


@respx.mock
async def test_unerwarteter_aufbau():
    respx.post(f"{BASIS}/Filter/api/filter/data/101").mock(
        return_value=httpx.Response(200, json={"etwas": "anderes"}))
    with pytest.raises(ParlamentFehler, match="Unerwarteter Aufbau"):
        await ParlamentClient().gegenstaende("XXVIII", ["RV"])


# ---------- Fehler kommen bei Claude als lesbare Meldung an ----------

async def test_tool_meldet_falsche_person_id():
    with pytest.raises(Exception, match="keine Personen-ID"):
        await server.call_tool("person_abrufen", {"person": "Doris Bures"})


async def test_tool_meldet_falschen_link():
    with pytest.raises(Exception, match="kein gültiger Link"):
        await server.call_tool("gegenstand_abrufen", {"link": "https://example.com/x"})
