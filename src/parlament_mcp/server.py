"""Der MCP-Server: Hier werden die Werkzeuge ("Tools") definiert, die Claude benutzen kann.

Jedes Werkzeug ist eine normale Python-Funktion mit dem Dekorator @server.tool().
Das MCP-SDK liest daraus automatisch:
- den Namen (Funktionsname),
- die Beschreibung (Docstring) -> daran erkennt Claude, wann das Werkzeug passt,
- die Parameter (Typangaben) -> daraus wird ein JSON-Schema.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from typing import Annotated, Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import Field

from . import aufbereitung as auf
from .client import ParlamentClient, ParlamentFehler, pruefe_gegenstand_pfad

ANLEITUNG = """\
Dieser Server liefert offene Daten des österreichischen Parlaments (parlament.gv.at).
Regeln für die Antworten:
- Gib nur Fakten und Originalangaben aus den Daten wieder.
- Keine Bewertung, keine Meinung, keine Partei- oder Wahlempfehlung.
- Nenne bei jedem Ergebnis den Link aus dem Feld "quelle".
- Wenn etwas in den Daten nicht enthalten ist, sag das offen, statt zu raten.
- Datenquelle: Parlament Österreich, Lizenz CC BY 4.0.
"""

server = MCPServer(name="parlament-at", instructions=ANLEITUNG, version="0.1.0")

# Alle Werkzeuge lesen nur. Das sagen wir dem Client auch.
NUR_LESEN = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=True)

# Verständliche Namen -> Kürzel, die die Schnittstelle erwartet (Feld "VHG").
ARTEN = {
    "Regierungsvorlagen": ["RV"],
    "Anträge": ["ANTR"],
    "Petitionen": ["PET"],
    "Bürgerinitiativen": ["BI"],
    "Gesetzesanträge des Bundesrats": ["GABR", "GABR13"],
    "Beschlüsse": ["BNR"],
}

Thema = Literal[
    "Arbeit", "Außenpolitik", "Bildung", "Budget und Finanzen", "Europäische Union",
    "Familie und Generationen", "Frauen und Gleichbehandlung", "Gesundheit und Ernährung",
    "Information und Medien", "Inneres und Recht", "Innovation, Technologie und Forschung",
    "Klima, Umwelt und Energie", "Kultur", "Land- und Forstwirtschaft", "Landesverteidigung",
    "Parlament und Demokratie", "Soziales", "Sport", "Verkehr und Infrastruktur", "Wirtschaft",
]

_client: ParlamentClient | None = None
_client_loop: asyncio.AbstractEventLoop | None = None


def client() -> ParlamentClient:
    """Ein gemeinsamer Client für alle Werkzeuge (erst beim ersten Aufruf erstellt).

    Eine Netzwerkverbindung gehört immer zu einer "Event-Loop" (dem Taktgeber
    für asynchronen Code). Läuft eine neue Loop (z. B. in Tests), bauen wir
    einen neuen Client, statt eine fremde Verbindung zu benutzen."""
    global _client, _client_loop
    loop = asyncio.get_running_loop()
    if _client is None or _client_loop is not loop:
        _client = ParlamentClient()
        _client_loop = loop
    return _client


def _person_id(eingabe: str) -> int:
    """'38385', '/person/38385' oder ein ganzer Link -> 38385."""
    letzter_teil = str(eingabe).strip().split("?")[0].rstrip("/").split("/")[-1]
    if not letzter_teil.isdigit():
        raise ToolError(
            f"'{eingabe}' ist keine Personen-ID. Erwartet wird z. B. 38385 "
            "oder https://www.parlament.gv.at/person/38385 (siehe 'quelle' bei abgeordnete_suchen)."
        )
    return int(letzter_teil)


# ----------------------------------------------------------------------
# Werkzeuge
# ----------------------------------------------------------------------


@server.tool(annotations=NUR_LESEN)
async def gegenstaende_suchen(
    stichwort: Annotated[str, Field(description="Suchwörter, z. B. 'Klima' oder 'Schule Digitalisierung'. Leer = neueste Einträge.")] = "",
    art: Annotated[Literal["Regierungsvorlagen", "Anträge", "Petitionen", "Bürgerinitiativen",
                           "Gesetzesanträge des Bundesrats", "Beschlüsse"],
                   Field(description="Welche Art von Verhandlungsgegenstand.")] = "Regierungsvorlagen",
    gesetzgebungsperiode: Annotated[str, Field(description="Römische Zahl, z. B. XXVIII (aktuell, seit 24.10.2024) oder XXVII (2019-2024).")] = "XXVIII",
    thema: Annotated[Thema | None, Field(description="Optional: Themenbereich laut Parlament.")] = None,
    max_ergebnisse: Annotated[int, Field(ge=1, le=50)] = 20,
) -> dict[str, Any]:
    """Sucht Gesetzesvorlagen, Anträge, Petitionen usw. im Nationalrat nach Stichwort.

    Gesucht wird im Titel, in der Nummer, in den Themen, Schlagworten und
    EuroVoc-Begriffen (alle Wörter müssen vorkommen). Neueste zuerst.
    Jedes Ergebnis hat einen Link zur offiziellen Quelle.
    """
    try:
        zeilen = await client().gegenstaende(gesetzgebungsperiode, ARTEN[art], thema)
    except ParlamentFehler as e:
        raise ToolError(str(e)) from e

    alle = [auf.gegenstand_aus_liste(z) for z in zeilen]
    treffer = [e for e in alle if auf.passt_zu_stichwort(e, stichwort)]
    return {
        "suche": {"stichwort": stichwort, "art": art,
                  "gesetzgebungsperiode": gesetzgebungsperiode.upper(), "thema": thema},
        "anzahl_treffer": len(treffer),
        "gezeigt": min(len(treffer), max_ergebnisse),
        "ergebnisse": treffer[:max_ergebnisse],
        "hinweis": "Die Stichwortsuche prüft Titel, Nummer, Themen, Schlagworte und "
                   "EuroVoc, nicht den Volltext der Dokumente.",
        "lizenz": auf.LIZENZ_HINWEIS,
    }


@server.tool(annotations=NUR_LESEN)
async def gegenstand_abrufen(
    link: Annotated[str, Field(description="Link oder Pfad, z. B. https://www.parlament.gv.at/gegenstand/XXVIII/I/252 oder /gegenstand/XXVIII/I/252")],
) -> dict[str, Any]:
    """Zeigt Stand und Ablauf eines Gesetzesvorhabens oder Antrags:
    Titel, Stand, alle Schritte mit Datum, Abstimmungen nach Fraktionen,
    Dokumente, Bundesgesetzblatt-Links und die Quelle."""
    try:
        pfad = pruefe_gegenstand_pfad(link)
        inhalt = await client().gegenstand(pfad)
    except ParlamentFehler as e:
        raise ToolError(str(e)) from e
    return auf.gegenstand_details(inhalt, pfad)


@server.tool(annotations=NUR_LESEN)
async def abstimmung_abrufen(
    link: Annotated[str, Field(description="Link oder Pfad zum Gegenstand, z. B. /gegenstand/XXVIII/I/252")],
) -> dict[str, Any]:
    """Zeigt die Abstimmungsergebnisse zu einem Gegenstand: welche Fraktionen
    dafür bzw. dagegen gestimmt haben, wörtlich laut Parlament. Wie einzelne
    Abgeordnete abgestimmt haben, ist in den offenen Daten nicht enthalten."""
    try:
        pfad = pruefe_gegenstand_pfad(link)
        inhalt = await client().gegenstand(pfad)
    except ParlamentFehler as e:
        raise ToolError(str(e)) from e
    return auf.abstimmungen(inhalt, pfad)


@server.tool(annotations=NUR_LESEN)
async def abgeordnete_suchen(
    name: Annotated[str, Field(description="Teil des Namens, z. B. 'Bures'. Leer = alle.")] = "",
    klub: Annotated[str, Field(description="Klub/Fraktion als Kürzel, z. B. ÖVP, SPÖ, FPÖ, NEOS, GRÜNE. Leer = alle.")] = "",
    bundesland: Annotated[str, Field(description="z. B. Wien, Tirol. Leer = alle.")] = "",
    gremium: Annotated[Literal["NR", "BR"], Field(description="NR = Nationalrat, BR = Bundesrat")] = "NR",
) -> dict[str, Any]:
    """Sucht aktuelle Abgeordnete zum Nationalrat oder Mitglieder des Bundesrats.
    Liefert Name, Klub/Fraktion, Wahlkreis/Bundesland und den Link zur Personenseite."""
    try:
        zeilen = await client().abgeordnete(gremium)
    except ParlamentFehler as e:
        raise ToolError(str(e)) from e

    leute = [auf.abgeordnete_aus_liste(z, gremium) for z in zeilen]

    def passt(p: dict[str, Any]) -> bool:
        fraktion = (p.get("klub") or p.get("fraktion") or "").casefold()
        return (
            name.casefold() in (p.get("name") or "").casefold()
            and (not klub or klub.casefold() == fraktion)
            and bundesland.casefold() in (p.get("bundesland") or "").casefold()
        )

    treffer = [p for p in leute if passt(p)]
    return {
        "gremium": "Nationalrat" if gremium == "NR" else "Bundesrat",
        "anzahl_treffer": len(treffer),
        "ergebnisse": treffer,
        "lizenz": auf.LIZENZ_HINWEIS,
    }


@server.tool(annotations=NUR_LESEN)
async def person_abrufen(
    person: Annotated[str, Field(description="Personen-ID (z. B. 38385) oder Link https://www.parlament.gv.at/person/38385")],
) -> dict[str, Any]:
    """Zeigt Mandate (mit Zeitraum), beruflichen Werdegang und Bildungsweg
    einer Parlamentarierin / eines Parlamentariers. Kontaktdaten und Fotos
    werden nicht ausgegeben, weil sie nicht unter der offenen Lizenz stehen."""
    pid = _person_id(person)
    try:
        inhalt = await client().person(pid)
    except ParlamentFehler as e:
        raise ToolError(str(e)) from e
    return auf.person_details(inhalt, pid)


@server.tool(annotations=NUR_LESEN)
async def fraktionen_uebersicht(
    gremium: Annotated[Literal["NR", "BR"], Field(description="NR = Nationalrat, BR = Bundesrat")] = "NR",
) -> dict[str, Any]:
    """Zählt, wie viele aktuelle Mitglieder jeder Klub bzw. jede Fraktion hat."""
    try:
        zeilen = await client().abgeordnete(gremium)
    except ParlamentFehler as e:
        raise ToolError(str(e)) from e

    leute = [auf.abgeordnete_aus_liste(z, gremium) for z in zeilen]
    kurz = "klub" if gremium == "NR" else "fraktion"
    namen = {p[kurz]: p[f"{kurz}_voller_name"] for p in leute}
    zaehler = Counter(p[kurz] for p in leute)
    quelle = ("https://www.parlament.gv.at/recherchieren/personen/nationalrat/"
              if gremium == "NR" else
              "https://www.parlament.gv.at/recherchieren/personen/bundesrat/")
    return {
        "gremium": "Nationalrat" if gremium == "NR" else "Bundesrat",
        "mitglieder_gesamt": len(leute),
        "fraktionen": [
            {"kuerzel": k, "voller_name": namen[k], "mitglieder": n}
            for k, n in zaehler.most_common()
        ],
        "quelle": quelle,
        "lizenz": auf.LIZENZ_HINWEIS,
    }


def main() -> None:
    """Startpunkt: Claude Desktop startet den Server und spricht über stdin/stdout mit ihm."""
    server.run("stdio")


if __name__ == "__main__":
    main()
