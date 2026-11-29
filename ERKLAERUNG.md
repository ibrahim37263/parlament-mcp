# Wie funktioniert parlament-mcp? Einfach erklärt

## 1. Die Idee in einem Satz

Claude weiß nicht von selbst, was gerade im Parlament passiert. Dieses Programm gibt Claude
**Werkzeuge**, mit denen es die offiziellen Daten des Parlaments selbst nachschlagen kann.

## 2. Was ist MCP?

**MCP** heißt *Model Context Protocol*. Das ist eine Art gemeinsame Sprache, über die ein
KI-Assistent mit kleinen Zusatzprogrammen redet, den **MCP-Servern**.

Man kann es sich wie einen USB-Anschluss vorstellen: Egal welches Gerät, der Stecker passt
immer gleich. Genauso kann jeder MCP-fähige Assistent jeden MCP-Server benutzen.

So läuft eine Frage ab:

```
Du                Claude Desktop              parlament-mcp               parlament.gv.at
 |  "Wer hat für    |                            |                            |
 |   Gesetz X       |                            |                            |
 |   gestimmt?"     |                            |                            |
 |----------------->|                            |                            |
 |                  | Claude wählt das Werkzeug  |                            |
 |                  | abstimmung_abrufen         |                            |
 |                  |--------------------------->|                            |
 |                  |                            |  Anfrage an die            |
 |                  |                            |  JSON-Schnittstelle        |
 |                  |                            |--------------------------->|
 |                  |                            |<---------------------------|
 |                  |                            |  Rohdaten (viel JSON)      |
 |                  |                            |                            |
 |                  |                            |  aufräumen, nur erlaubte   |
 |                  |                            |  Felder, Quelle dazu       |
 |                  |<---------------------------|                            |
 |                  | Claude formuliert die      |                            |
 |                  | Antwort mit Quellenlink    |                            |
 |<-----------------|                            |                            |
```

Wichtig dabei:
- **Claude entscheidet**, welches Werkzeug passt. Das erkennt es an der Beschreibung des
  Werkzeugs (dem Text unter dem Funktionsnamen im Code).
- Der Server läuft **auf deinem Computer**. Claude Desktop startet ihn als eigenes Programm
  und schickt ihm Nachrichten über die Ein- und Ausgabe (stdin/stdout). Das nennt man
  **stdio-Transport**.
- Unser Server **liest nur**. Er kann nichts verändern, nichts senden und nichts löschen.

## 3. Woher kommen die Daten?

Das Parlament bietet **Open Data** an: 25 Datensätze unter der Lizenz **CC BY 4.0**. Das
heißt, jeder darf die Daten benutzen, muss aber die Quelle nennen.

Es gibt zwei Wege, an die Daten zu kommen. Beide nutzen wir:

1. **Filter-Schnittstelle (Listen):** Man schickt eine Anfrage, zum Beispiel „alle
   Regierungsvorlagen der XXVIII. Gesetzgebungsperiode“, und bekommt eine Tabelle zurück.
2. **Detailseiten:** Man hängt `?json=TRUE` an die Adresse einer Seite, zum Beispiel
   `parlament.gv.at/gegenstand/XXVIII/I/252?json=TRUE`. Dann kommt statt der Webseite alles
   als Daten zurück.

Man braucht **keinen Schlüssel und kein Konto**. Deshalb gibt es im Code auch keine
Geheimnisse.

## 4. Der Aufbau: drei Dateien, drei Aufgaben

```
src/parlament_mcp/
├── client.py        →  holt Daten aus dem Internet
├── aufbereitung.py  →  räumt die Daten auf
└── server.py        →  bietet die Werkzeuge für Claude an
```

**`client.py`, der Bote.** Er weiß, *wie* man mit parlament.gv.at redet: welche Adresse,
welche Anfrage. Er prüft die Eingaben (ist „XXVIII“ eine gültige Periode?) und übersetzt
Fehler in verständliche Sätze. Außerdem merkt er sich Listen für 10 Minuten (**Cache**),
damit der Server des Parlaments nicht bei jeder Frage neu arbeiten muss.

**`aufbereitung.py`, der Aufräumer.** Die Rohdaten sind voll mit HTML, Kürzeln und Feldern,
die wir nicht brauchen oder nicht weitergeben dürfen. Diese Datei macht daraus übersichtliche
Einträge und hängt an jeden den **Link zur Quelle**. Sie braucht kein Internet. Deshalb kann
man sie gut testen.

**`server.py`, die Rezeption.** Hier stehen die sechs Werkzeuge. Jedes ist eine normale
Python-Funktion mit `@server.tool()` davor. Das MCP-SDK macht daraus automatisch etwas, das
Claude versteht: Name, Beschreibung und welche Eingaben erlaubt sind.

## 5. Wichtige Entscheidungen und warum

| Entscheidung | Warum |
|---|---|
| **Erlaubt-Liste statt Verboten-Liste** | Wir übernehmen nur Felder, die wir ausdrücklich aufschreiben. Kommt beim Parlament ein neues Feld dazu, zum Beispiel mit Kontaktdaten, geben wir es nicht aus Versehen weiter. |
| **Stellungnahmen, Kontakte, Fotos weglassen** | Laut Parlament stehen sie *nicht* unter der offenen Lizenz, aus Datenschutz- und Urheberrechtsgründen. |
| **Immer ein Link zur Quelle** | So kann man jede Angabe selbst nachprüfen. Und die Lizenz verlangt die Namensnennung. |
| **Strikte Neutralität** | Der Server liefert nur Originalangaben. Die Anweisung an Claude lautet: keine Bewertung, keine Parteiempfehlung. Bei politischen Themen ist das besonders wichtig. |
| **Eigene Stichwortsuche** | Die Schnittstelle hat keine freie Textsuche. Wir holen deshalb die Liste und suchen selbst in Titel, Schlagworten und Themen. |
| **Ehrliche Grenzen** | Namentliche Abstimmungen gibt es nicht in den Daten. Statt zu raten, sagt der Server das in einem Hinweis. |
| **Verständliche Fehler** | Wenn etwas schiefgeht (Server langsam, Seite gibt es nicht), bekommt Claude einen klaren Satz statt eines Absturzes und kann ihn dir weitergeben. |

## 6. Wie wird getestet?

- **Offline-Tests** (`uv run pytest`): Sie verwenden echte, gekürzte Antworten des Parlaments,
  die im Ordner `tests/beispieldaten/` gespeichert sind. Fehler wie „Server antwortet nicht“
  oder „404“ werden mit dem Werkzeug *respx* nachgespielt. Ein Test schaut extra nach, dass
  Kontaktdaten und Fotos wirklich **nicht** ausgegeben werden.
- **Live-Tests** (`uv run pytest -m live`): Sie fragen wirklich bei parlament.gv.at nach,
  zum Beispiel ob bei der Gewerbeordnungs-Novelle (252 d.B.) die FPÖ dagegen gestimmt hat.
  Dafür habe ich abgeschlossene Fälle genommen, die sich nicht mehr ändern.

## 7. Begriffe zum Mitnehmen

- **Gesetzgebungsperiode (GP):** die Zeit zwischen zwei Nationalratswahlen. Die aktuelle ist
  die XXVIII. GP (seit 24.10.2024).
- **Regierungsvorlage:** ein Gesetzesvorschlag der Bundesregierung, zum Beispiel „252 d.B.“
  („der Beilagen“).
- **Lesung:** Abstimmungsrunde im Nationalrat. Ein Gesetz wird in zweiter und dritter Lesung
  beschlossen.
- **Klub / Fraktion:** die Gruppe der Abgeordneten einer Partei im Parlament.
- **JSON:** ein Textformat für Daten, das Programme leicht lesen können.
- **API / Schnittstelle:** eine Adresse, an die ein Programm Anfragen schicken kann und Daten
  zurückbekommt.
- **Cache:** ein Zwischenspeicher, damit man dieselben Daten nicht ständig neu holen muss.

## 8. Wenn du es in 30 Sekunden erklären musst

> „Mein Programm ist ein MCP-Server, also ein Zusatzwerkzeug für Claude. Wenn jemand Claude
> etwas über das österreichische Parlament fragt, kann Claude damit die offiziellen offenen
> Daten von parlament.gv.at abrufen, zum Beispiel Gesetzesvorlagen, deren Ablauf, welche
> Fraktionen dafür oder dagegen gestimmt haben, oder wer im Nationalrat sitzt. Das Programm
> gibt nur Originalangaben mit Quellenlink weiter, bewertet nichts und lässt Daten weg, die
> nicht frei verwendet werden dürfen. Was die Daten nicht hergeben, zum Beispiel wie einzelne
> Abgeordnete abgestimmt haben, sagt es ehrlich dazu.“
