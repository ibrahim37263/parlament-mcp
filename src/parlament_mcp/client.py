"""Zugriff auf die offene JSON-Schnittstelle des österreichischen Parlaments.

Diese Datei weiß nur, *wie* man Daten von parlament.gv.at holt.
Was mit den Daten passiert (aufräumen, kürzen), steht in aufbereitung.py.

Dokumentation der Schnittstelle:
https://www.parlament.gv.at/recherchieren/open-data/daten-und-lizenz/
"""

from __future__ import annotations

import re
import time
from typing import Any

import httpx

BASIS_URL = "https://www.parlament.gv.at"

# Wir sagen dem Server ehrlich, wer anfragt. Keine persönlichen Daten.
USER_AGENT = "parlament-mcp/0.1 (Open-Source MCP-Server fuer Parlaments-Open-Data)"

# Wie lange wir eine Liste im Speicher behalten, damit wir den Server
# nicht bei jeder Frage neu belasten (in Sekunden).
CACHE_SEKUNDEN = 600

# Erlaubte Formen für Gesetzgebungsperioden: römische Zahlen, z. B. "XXVIII".
GP_MUSTER = re.compile(r"^[IVXLC]{1,8}$")

# Pfad einer Detailseite, z. B. "/gegenstand/XXVIII/I/252".
# Teil 1: Periode (z. B. XXVIII, oder BR beim Bundesrat), Teil 2: Art, Teil 3: Nummer.
GEGENSTAND_MUSTER = re.compile(r"^/gegenstand/([A-Z]+)/([A-Z0-9()\-]+)/(\d+)$")


class ParlamentFehler(Exception):
    """Ein Fehler, den wir verständlich an Claude weitergeben wollen."""


class ParlamentClient:
    """Kleiner Client für die Parlaments-Schnittstelle."""

    def __init__(self, http: httpx.AsyncClient | None = None, timeout: float = 90.0):
        self._http = http or httpx.AsyncClient(
            base_url=BASIS_URL,
            timeout=timeout,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            follow_redirects=True,
        )
        self._cache: dict[str, tuple[float, Any]] = {}

    # ------------------------------------------------------------------
    # Grundbausteine: eine Anfrage schicken und Fehler übersetzen
    # ------------------------------------------------------------------

    async def _anfrage(self, methode: str, pfad: str, **kwargs: Any) -> Any:
        try:
            antwort = await self._http.request(methode, pfad, **kwargs)
        except httpx.TimeoutException as e:
            raise ParlamentFehler(
                "parlament.gv.at hat nicht rechtzeitig geantwortet. "
                "Bitte später noch einmal versuchen oder die Suche enger fassen."
            ) from e
        except httpx.HTTPError as e:
            raise ParlamentFehler(
                f"Keine Verbindung zu parlament.gv.at möglich ({type(e).__name__})."
            ) from e

        if antwort.status_code == 404:
            raise ParlamentFehler("Diesen Eintrag gibt es auf parlament.gv.at nicht (404).")
        if antwort.status_code >= 400:
            raise ParlamentFehler(
                f"parlament.gv.at hat mit Fehler {antwort.status_code} geantwortet."
            )
        try:
            return antwort.json()
        except ValueError as e:
            raise ParlamentFehler(
                "parlament.gv.at hat keine gültigen JSON-Daten geliefert. "
                "Vielleicht hat sich die Schnittstelle geändert."
            ) from e

    async def _mit_cache(self, schluessel: str, holen) -> Any:
        jetzt = time.monotonic()
        if schluessel in self._cache:
            zeitpunkt, wert = self._cache[schluessel]
            if jetzt - zeitpunkt < CACHE_SEKUNDEN:
                return wert
        wert = await holen()
        self._cache[schluessel] = (jetzt, wert)
        return wert

    @staticmethod
    def _tabelle_zu_dicts(daten: Any) -> list[dict[str, Any]]:
        """Die Filter-API liefert 'header' (Spaltennamen) und 'rows' (Zeilen).
        Wir machen daraus eine Liste von Wörterbüchern: {Spaltenname: Wert}."""
        if not isinstance(daten, dict) or "header" not in daten or "rows" not in daten:
            raise ParlamentFehler(
                "Unerwarteter Aufbau der Antwort von parlament.gv.at "
                "(header/rows fehlen). Vielleicht hat sich die Schnittstelle geändert."
            )
        namen = [spalte.get("label") for spalte in daten["header"]]
        return [dict(zip(namen, zeile)) for zeile in daten["rows"]]

    # ------------------------------------------------------------------
    # Die eigentlichen Abfragen
    # ------------------------------------------------------------------

    async def gegenstaende(
        self, gp: str, arten: list[str], thema: str | None = None
    ) -> list[dict[str, Any]]:
        """Verhandlungsgegenstände (z. B. Regierungsvorlagen) einer Gesetzgebungsperiode."""
        gp = pruefe_gp(gp)
        body: dict[str, list[str]] = {"NRBR": ["NR"], "GP_CODE": [gp], "VHG": arten}
        if thema:
            body["THEMEN"] = [thema]
        schluessel = f"gegenstaende:{gp}:{','.join(sorted(arten))}:{thema}"

        async def holen():
            daten = await self._anfrage(
                "POST",
                "/Filter/api/filter/data/101",
                params={"js": "eval", "showAll": "true"},
                json=body,
            )
            return self._tabelle_zu_dicts(daten)

        return await self._mit_cache(schluessel, holen)

    async def abgeordnete(self, gremium: str) -> list[dict[str, Any]]:
        """Aktuelle Mitglieder des Nationalrats ("NR") oder des Bundesrats ("BR")."""
        if gremium == "NR":
            params = {"jsMode": "EVAL", "FBEZ": "WFW_002", "listeId": "10002", "showAll": "true"}
        elif gremium == "BR":
            params = {"jsMode": "EVAL", "FBEZ": "WFW_005", "listeId": "10005", "showAll": "true"}
        else:
            raise ParlamentFehler('Gremium muss "NR" (Nationalrat) oder "BR" (Bundesrat) sein.')

        async def holen():
            # Laut Dokumentation muss ein Geschlecht gesetzt sein; beide = alle.
            daten = await self._anfrage(
                "POST", "/Filter/api/json/post", params=params, json={"M": ["M"], "W": ["W"]}
            )
            return self._tabelle_zu_dicts(daten)

        return await self._mit_cache(f"abgeordnete:{gremium}", holen)

    async def gegenstand(self, pfad: str) -> dict[str, Any]:
        """Detailseite ("Geschichtsseite") eines Gegenstands als JSON."""
        pfad = pruefe_gegenstand_pfad(pfad)
        daten = await self._anfrage("GET", pfad, params={"json": "TRUE"})
        return _inhalt(daten)

    async def person(self, person_id: int) -> dict[str, Any]:
        """Personenseite einer Parlamentarierin / eines Parlamentariers als JSON."""
        if not isinstance(person_id, int) or person_id <= 0:
            raise ParlamentFehler("Die Personen-ID muss eine positive Zahl sein, z. B. 38385.")
        daten = await self._anfrage("GET", f"/person/{person_id}", params={"json": "TRUE"})
        return _inhalt(daten)

    async def schliessen(self) -> None:
        await self._http.aclose()


# ----------------------------------------------------------------------
# Hilfsfunktionen zum Prüfen der Eingaben
# ----------------------------------------------------------------------


def _inhalt(daten: Any) -> dict[str, Any]:
    if not isinstance(daten, dict) or not isinstance(daten.get("content"), dict):
        raise ParlamentFehler(
            "Unerwarteter Aufbau der Detailseite (kein 'content'). "
            "Vielleicht hat sich die Schnittstelle geändert."
        )
    return daten["content"]


def pruefe_gp(gp: str) -> str:
    """Gesetzgebungsperiode prüfen, z. B. 'XXVIII' (aktuell, seit Oktober 2024)."""
    gp = (gp or "").strip().upper().removesuffix("GP").strip().removesuffix(".").strip()
    if gp.isdigit() and 1 <= int(gp) <= 50:
        gp = _roemisch(int(gp))  # "28" -> "XXVIII"
    if not GP_MUSTER.match(gp):
        raise ParlamentFehler(
            f"'{gp}' ist keine gültige Gesetzgebungsperiode. "
            "Bitte römische Zahlen verwenden, z. B. XXVIII (aktuell) oder XXVII."
        )
    return gp


def _roemisch(zahl: int) -> str:
    werte = [(50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    ergebnis = ""
    for wert, zeichen in werte:
        while zahl >= wert:
            ergebnis += zeichen
            zahl -= wert
    return ergebnis


def pruefe_gegenstand_pfad(eingabe: str) -> str:
    """Akzeptiert einen vollen Link oder nur den Pfad und gibt den Pfad zurück.

    Beispiele:
      https://www.parlament.gv.at/gegenstand/XXVIII/I/252  ->  /gegenstand/XXVIII/I/252
      /gegenstand/XXVII/A/704                             ->  /gegenstand/XXVII/A/704
    """
    pfad = (eingabe or "").strip()
    pfad = pfad.split("?")[0].split("#")[0].rstrip("/")
    for vorne in ("https://www.parlament.gv.at", "http://www.parlament.gv.at",
                  "https://parlament.gv.at", "www.parlament.gv.at"):
        if pfad.startswith(vorne):
            pfad = pfad[len(vorne):]
    if not pfad.startswith("/"):
        pfad = "/" + pfad
    if not GEGENSTAND_MUSTER.match(pfad):
        raise ParlamentFehler(
            f"'{eingabe}' ist kein gültiger Link zu einem Gegenstand. "
            "Erwartet wird z. B. /gegenstand/XXVIII/I/252 "
            "(Gesetzgebungsperiode / Art / Nummer)."
        )
    return pfad
