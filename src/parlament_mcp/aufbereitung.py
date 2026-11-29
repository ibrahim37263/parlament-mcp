"""Aufbereitung der Rohdaten vom Parlament.

Grundregeln dieser Datei:
- Nur Originalangaben des Parlaments weitergeben. Nichts dazuerfinden,
  nichts bewerten, nichts zusammenfassen.
- Jeder Eintrag bekommt einen Link zur offiziellen Quelle ("quelle").
- Nur Felder übernehmen, die laut Parlament unter CC BY 4.0 freigegeben sind.
  Wir arbeiten deshalb mit einer "Erlaubt-Liste": Was hier nicht ausdrücklich
  übernommen wird, wird auch nicht weitergegeben (z. B. Kontaktdaten,
  Fotos, Stellungnahmen, Angaben nach dem Unvereinbarkeitsgesetz).

Alle Funktionen hier sind "rein": Sie bekommen Daten und geben Daten zurück,
ohne Internet. Deshalb kann man sie gut testen.
"""

from __future__ import annotations

import html
import json
import re
from typing import Any

from .client import BASIS_URL

# Der Hinweis, den das Parlament für die Lizenz verlangt (Namensnennung).
LIZENZ_HINWEIS = "Quelle: Parlament Österreich (parlament.gv.at), Lizenz CC BY 4.0"


# ----------------------------------------------------------------------
# Kleine Helfer
# ----------------------------------------------------------------------


def text_ohne_html(wert: Any) -> str:
    """Entfernt HTML-Tags, z. B. '<b>angenommen</b><br>Dafür: ÖVP' -> 'angenommen / Dafür: ÖVP'."""
    if wert is None:
        return ""
    text = str(wert)
    text = re.sub(r"<br\s*/?>", " / ", text, flags=re.IGNORECASE)
    text = re.sub(r"</li>", " / ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"(\s*/\s*)+$", "", text)  # kein " /" am Ende
    return text.strip()


def json_liste(wert: Any) -> list[str]:
    """Manche Felder sind Listen als Text, z. B. '["ÖVP","SPÖ"]'."""
    if wert is None or wert == "":
        return []
    if isinstance(wert, list):
        return [str(x) for x in wert]
    try:
        daten = json.loads(wert)
    except (TypeError, ValueError):
        return [str(wert)]
    return [str(x) for x in daten] if isinstance(daten, list) else [str(daten)]


def voller_link(pfad: str | None) -> str | None:
    """'/gegenstand/XXVIII/I/252' -> 'https://www.parlament.gv.at/gegenstand/XXVIII/I/252'."""
    if not pfad:
        return None
    if pfad.startswith("http"):
        return pfad
    return BASIS_URL + (pfad if pfad.startswith("/") else "/" + pfad)


def kurz_und_lang(span_html: Any) -> tuple[str, str]:
    """'<span title="NEOS Parlamentsklub">NEOS</span>' -> ('NEOS', 'NEOS Parlamentsklub')."""
    text = str(span_html or "")
    treffer = re.search(r'title="([^"]*)"', text)
    lang = html.unescape(treffer.group(1)) if treffer else ""
    kurz = text_ohne_html(text)
    return kurz, lang or kurz


def _blasen(feld: Any) -> list[str]:
    """Themen/Schlagworte stehen als 'bubbles' in der Detailseite."""
    try:
        return [b["label"] for b in feld["data"]["bubbles"]]
    except (TypeError, KeyError):
        return []


def _normalisiere(text: str) -> str:
    return text.casefold()


# ----------------------------------------------------------------------
# Verhandlungsgegenstände (Ergebnisliste der Filtersuche)
# ----------------------------------------------------------------------


def gegenstand_aus_liste(zeile: dict[str, Any]) -> dict[str, Any]:
    """Eine Zeile der Ergebnisliste in ein übersichtliches Wörterbuch umbauen."""
    eintrag: dict[str, Any] = {
        "titel": zeile.get("Betreff"),
        "nummer": zeile.get("Nummer"),
        "art": zeile.get("DOKTYP_LANG"),
        "datum": zeile.get("Datum"),
        "gesetzgebungsperiode": zeile.get("GP_CODE"),
        "themen": json_liste(zeile.get("THEMEN")),
        "schlagworte": json_liste(zeile.get("SW")),
        "eurovoc": json_liste(zeile.get("EUROVOC")),
        "quelle": voller_link(zeile.get("HIS_URL")),
    }
    dafuer = json_liste(zeile.get("Dafür"))
    dagegen = json_liste(zeile.get("Dagegen"))
    if dafuer or dagegen:
        eintrag["abstimmung_fraktionen"] = {"dafuer": dafuer, "dagegen": dagegen}
    return eintrag


def passt_zu_stichwort(eintrag: dict[str, Any], stichwort: str | None) -> bool:
    """True, wenn ALLE Wörter des Stichworts in Titel, Nummer, Themen,
    Schlagworten oder EuroVoc vorkommen (Groß-/Kleinschreibung egal)."""
    if not stichwort or not stichwort.strip():
        return True
    teile = [
        eintrag.get("titel") or "",
        eintrag.get("nummer") or "",
        *eintrag.get("themen", []),
        *eintrag.get("schlagworte", []),
        *eintrag.get("eurovoc", []),
    ]
    heuhaufen = _normalisiere(" ".join(teile))
    return all(_normalisiere(wort) in heuhaufen for wort in stichwort.split())


# ----------------------------------------------------------------------
# Detailseite eines Gegenstands
# ----------------------------------------------------------------------


def _ablauf(inhalt: dict[str, Any]) -> list[dict[str, str]]:
    schritte = []
    for phase in inhalt.get("phase") or []:
        for stufe in phase.get("stages") or []:
            schritte.append(
                {
                    "phase": phase.get("name", ""),
                    "datum": stufe.get("date", ""),
                    "text": text_ohne_html(stufe.get("text")),
                }
            )
    return schritte


def _abstimmung_aus_vote(vote: Any) -> dict[str, Any] | None:
    """Das Feld 'vote' enthält, welche Fraktionen dafür/dagegen waren."""
    if not isinstance(vote, dict) or not vote.get("result"):
        return None
    dafuer = [f.get("text") for f in vote["result"] if f.get("infavor") is True]
    dagegen = [f.get("text") for f in vote["result"] if f.get("infavor") is False]
    ergebnis: dict[str, Any] = {
        "dafuer": dafuer,
        "dagegen": dagegen,
        "originaltext": vote.get("text"),
    }
    if vote.get("comment"):
        ergebnis["kommentar"] = text_ohne_html(vote["comment"])
    return ergebnis


def gegenstand_details(inhalt: dict[str, Any], pfad: str) -> dict[str, Any]:
    """Detailseite aufbereiten. Der Bereich 'Stellungnahmen' wird bewusst
    NICHT übernommen, weil er laut Parlament nicht freigegeben ist."""
    status = inhalt.get("status") or {}
    details: dict[str, Any] = {
        "titel": inhalt.get("title"),
        "beschreibung": inhalt.get("description"),
        "nummer": inhalt.get("zitation"),
        "gesetzgebungsperiode": inhalt.get("gp_code"),
        "eingelangt": inhalt.get("einlangen"),
        "stand": text_ohne_html(status.get("description")),
        "bundesgesetzblatt": [
            {"titel": b.get("title"), "link": b.get("link")}
            for b in status.get("bgbllinks") or []
        ],
        "eingebracht_von": [
            {
                "name": n.get("name"),
                "funktion": n.get("funktext"),
                "fraktion": n.get("frak_code"),
                "quelle": voller_link(n.get("url")),
            }
            for n in inhalt.get("names") or []
        ],
        "abstimmung_fraktionen": _abstimmung_aus_vote(inhalt.get("vote")),
        "ablauf": _ablauf(inhalt),
        "dokumente": [
            {
                "titel": gruppe.get("title"),
                "links": [voller_link(d.get("link")) for d in gruppe.get("documents") or []],
            }
            for gruppe in inhalt.get("documents") or []
        ],
        "themen": _blasen(inhalt.get("topics")),
        "schlagworte": _blasen(inhalt.get("headwords")),
        "eurovoc": _blasen(inhalt.get("eurovoc")),
        "quelle": voller_link(pfad),
        "lizenz": LIZENZ_HINWEIS,
    }
    return details


# Wörter, an denen man Abstimmungsschritte im Ablauf erkennt.
_ABSTIMMUNGS_MUSTER = re.compile(
    r"\b(angenommen|abgelehnt|einstimmig|Dafür:|kein(en)? Einspruch|Einspruch erhoben)",
    re.IGNORECASE,
)


def abstimmungen(inhalt: dict[str, Any], pfad: str) -> dict[str, Any]:
    """Alle Abstimmungsschritte aus dem Ablauf, wörtlich wie beim Parlament."""
    schritte = [s for s in _ablauf(inhalt) if _ABSTIMMUNGS_MUSTER.search(s["text"])]
    return {
        "titel": inhalt.get("title"),
        "nummer": inhalt.get("zitation"),
        "abstimmungen_im_ablauf": schritte,
        "abstimmung_fraktionen": _abstimmung_aus_vote(inhalt.get("vote")),
        "hinweis": (
            "Das Parlament veröffentlicht hier nur, welche Fraktionen dafür oder "
            "dagegen gestimmt haben. Wie einzelne Abgeordnete gestimmt haben, ist "
            "in diesen Daten nicht enthalten (nur bei seltenen namentlichen "
            "Abstimmungen im Stenographischen Protokoll)."
        ),
        "quelle": voller_link(pfad),
        "lizenz": LIZENZ_HINWEIS,
    }


# ----------------------------------------------------------------------
# Abgeordnete und Personen
# ----------------------------------------------------------------------


def abgeordnete_aus_liste(zeile: dict[str, Any], gremium: str) -> dict[str, Any]:
    """Eine Zeile der Abgeordneten-Liste (NR oder BR) aufbereiten."""
    if gremium == "NR":
        klub_kurz, klub_lang = kurz_und_lang(zeile.get("Klub"))
        _, bundesland = kurz_und_lang(zeile.get("Bundesland"))  # voller Name
        return {
            "name": zeile.get("Name"),
            "klub": klub_kurz,
            "klub_voller_name": klub_lang,
            "wahlkreis": zeile.get("Wahlkreis"),
            "bundesland": bundesland,
            "quelle": voller_link(zeile.get("link")),
        }
    fraktion_kurz, fraktion_lang = kurz_und_lang(zeile.get("Fraktion"))
    return {
        "name": zeile.get("Name"),
        "fraktion": fraktion_kurz,
        "fraktion_voller_name": fraktion_lang,
        "wahlpartei": kurz_und_lang(zeile.get("Wahlpartei"))[0],
        "bundesland": text_ohne_html(zeile.get("Bundesland")),
        "quelle": voller_link(zeile.get("link")),
    }


def person_details(inhalt: dict[str, Any], person_id: int) -> dict[str, Any]:
    """Nur freigegebene Angaben: Name, Mandate mit Zeitraum, beruflicher
    Werdegang, Bildungsweg. Kontaktdaten, Fotos/Medien, Geburtsangaben und
    Angaben nach dem Unvereinbarkeits- und Transparenz-Gesetz werden NICHT
    übernommen."""
    bio = inhalt.get("biografie") or {}
    kurzbio = bio.get("kurzbiografie") or {}
    mandate = (bio.get("mandatefunktionen") or {}).get("mandate") or []
    return {
        "name": (inhalt.get("headingbox") or {}).get("title"),
        "aktiv": (inhalt.get("personInfo") or {}).get("aktiv"),
        "mandate_und_funktionen": [
            {
                "bezeichnung": m.get("bez"),
                "klub": m.get("klub"),
                "wahlpartei": m.get("wahlpartei_text") or m.get("wahlpartei"),
                "wahlkreis": m.get("wahlkreis"),
                "von": m.get("mandatVon") or m.get("funktion_von"),
                "bis": m.get("mandatBis") or m.get("funktion_bis") or None,
            }
            for m in mandate
        ],
        "berufliche_taetigkeit": kurzbio.get("beruflicheTaetigkeit"),
        "beruflicher_werdegang": [text_ohne_html(x) for x in kurzbio.get("beruflicherWerdegang") or []],
        "bildungsweg": [text_ohne_html(x) for x in kurzbio.get("bildungsweg") or []],
        # Das Parlament sagt selbst, wer für die Biografie verantwortlich ist.
        "hinweis_biografie": kurzbio.get("disclaimer"),
        "quelle": f"{BASIS_URL}/person/{person_id}",
        "lizenz": LIZENZ_HINWEIS,
    }
