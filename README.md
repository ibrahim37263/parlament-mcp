# parlament-mcp

Ein **MCP-Server**, mit dem Claude (oder ein anderer MCP-fähiger KI-Assistent) die
**offenen Daten des österreichischen Parlaments** von [parlament.gv.at](https://www.parlament.gv.at)
abfragen kann: Gesetzesvorlagen, Anträge, Petitionen, den Ablauf von Gesetzesvorhaben,
Abstimmungsergebnisse nach Fraktionen und die aktuellen Abgeordneten.

Jedes Ergebnis enthält einen **Link zur offiziellen Quelle**.

> Hinweis: Das ist ein privates Open-Source-Projekt und **kein offizielles Angebot des
> Parlaments**.

---

## Was es kann

| Werkzeug | Was es macht |
|---|---|
| `gegenstaende_suchen` | Sucht Regierungsvorlagen, Anträge, Petitionen, Bürgerinitiativen, Gesetzesanträge des Bundesrats und Beschlüsse nach Stichwort, optional nach Thema und Gesetzgebungsperiode |
| `gegenstand_abrufen` | Zeigt Stand und Ablauf eines Gesetzesvorhabens: alle Schritte mit Datum, Dokumente, Bundesgesetzblatt-Links |
| `abstimmung_abrufen` | Zeigt, welche Fraktionen dafür bzw. dagegen gestimmt haben, im Wortlaut des Parlaments |
| `abgeordnete_suchen` | Sucht aktuelle Mitglieder des Nationalrats oder Bundesrats nach Name, Klub oder Bundesland |
| `person_abrufen` | Zeigt Mandate mit Zeitraum, den beruflichen Werdegang und den Bildungsweg einer Person |
| `fraktionen_uebersicht` | Zählt die aktuellen Mitglieder pro Klub bzw. Fraktion |

**Neutralität:** Der Server gibt nur Originalangaben des Parlaments weiter. Er bewertet
nichts, fasst nichts mit Wertung zusammen und gibt keine Parteiempfehlungen. Das steht auch
in den Anweisungen, die der Server an Claude mitschickt.

## Installation

Du brauchst [uv](https://docs.astral.sh/uv/) (ein Werkzeug für Python-Projekte).
Python 3.12 oder neuer installiert uv bei Bedarf selbst.

```bash
git clone https://github.com/ibrahim37263/parlament-mcp.git
```

```bash
cd parlament-mcp
```

```bash
uv sync
```

Kurz testen, ob alles geht (ohne Internet):

```bash
uv run pytest
```

## Einbindung in Claude Desktop

1. Claude Desktop öffnen, dann **Einstellungen → Entwickler → Konfiguration bearbeiten**.
   Damit öffnet sich die Datei `claude_desktop_config.json`.
2. Diesen Eintrag einfügen und den Pfad anpassen:

```json
{
  "mcpServers": {
    "parlament-at": {
      "command": "uv",
      "args": [
        "--directory",
        "/ABSOLUTER/PFAD/ZU/parlament-mcp",
        "run",
        "parlament-mcp"
      ]
    }
  }
}
```

3. Claude Desktop ganz beenden und neu starten. Danach tauchen die Werkzeuge im Chat auf.

Wenn Claude Desktop `uv` nicht findet, trage bei `"command"` den vollen Pfad ein.
Den findest du mit `which uv`, auf dem Mac oft `/opt/homebrew/bin/uv`.

Mit Claude Code geht es mit einem Befehl:

```bash
claude mcp add parlament-at -- uv --directory /ABSOLUTER/PFAD/ZU/parlament-mcp run parlament-mcp
```

## Beispielfragen

- „Welche Regierungsvorlagen zum Thema Bildung gibt es in der aktuellen Gesetzgebungsperiode?“
- „Suche Anträge zum Stichwort Pflege.“
- „Wie ist der Stand der Regierungsvorlage 252 d.B. (Gewerbeordnung)?“
- „Welche Fraktionen haben für die Änderung der Gewerbeordnung gestimmt?“
- „Wer sitzt für Tirol im Nationalrat?“
- „Wie viele Abgeordnete hat jeder Klub im Nationalrat?“
- „Welche Mandate hatte Doris Bures?“

## Grenzen (ehrlich)

- **Keine namentlichen Abstimmungen.** Die offenen Daten zeigen nur, welche *Fraktionen*
  dafür oder dagegen waren. Wie einzelne Abgeordnete gestimmt haben, steht nur bei den
  seltenen namentlichen Abstimmungen im Stenographischen Protokoll. Das liest dieser Server
  nicht aus.
- **Keine Volltextsuche.** Die Stichwortsuche prüft Titel, Nummer, Themen, Schlagworte und
  EuroVoc-Begriffe, aber nicht den Text der Dokumente. Die Schnittstelle bietet keine
  Volltextsuche an.
- **Zeitraum:** Die meisten Verhandlungsgegenstände gibt es ab der XX. Gesetzgebungsperiode
  (1996), Beschlüsse ab der XXII. (2002).
- **Nur Nationalrat** bei der Suche nach Gegenständen. Abgeordnete gibt es für Nationalrat
  und Bundesrat.
- **Bewusst weggelassen**, weil es laut Parlament *nicht* unter der offenen Lizenz steht:
  Stellungnahmen aus Begutachtungsverfahren, Kontaktdaten, Fotos und Medien, Angaben nach dem
  Unvereinbarkeits- und Transparenz-Gesetz. Geburtsdaten gibt der Server ebenfalls nicht aus.
- **Die Schnittstelle kann sich ändern.** Sie ist für die Website des Parlaments gebaut und
  nur teilweise dokumentiert. Dann meldet der Server einen verständlichen Fehler.
  Das Parlament behält sich vor, das Angebot jederzeit zu ändern oder einzustellen.
- Große Listen (z. B. alle Anträge einer Periode, rund 1.700 Einträge) brauchen beim ersten
  Abruf einige Sekunden. Danach bleiben sie 10 Minuten im Speicher.

## Tests

```bash
uv run pytest
```

Das startet die Offline-Tests. Sie benutzen echte, gekürzte Antworten des Parlaments aus
`tests/beispieldaten/` und prüfen auch die Fehlerbehandlung (Zeitüberschreitung, 404,
kaputtes JSON) und dass nicht freigegebene Daten nicht ausgegeben werden.

```bash
uv run pytest -m live
```

Das startet die Tests mit echten Anfragen an parlament.gv.at. Dafür brauchst du Internet.

## Quellen und Lizenz

- **Daten:** © Parlament Österreich, [parlament.gv.at](https://www.parlament.gv.at),
  Lizenz [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.de).
  Beschreibung der Datensätze und der Schnittstelle:
  [Open Data – Daten und Lizenz](https://www.parlament.gv.at/recherchieren/open-data/daten-und-lizenz/).
  Die Dateien in `tests/beispieldaten/` sind gekürzte Auszüge daraus und stehen ebenfalls unter
  CC BY 4.0.
- **Code:** MIT-Lizenz, siehe [LICENSE](LICENSE).

## Wie es entstanden ist

Mit Claude Code entwickelt, vom Autor getestet.

[Claude Code](https://claude.com/claude-code) ist ein KI-Programmierassistent von Anthropic.
Wie das Projekt funktioniert, steht in einfachen Worten in [ERKLAERUNG.md](ERKLAERUNG.md).
