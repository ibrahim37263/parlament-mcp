"""Tests für die Aufbereitung: laufen ohne Internet, mit echten Beispieldaten."""

import copy

from parlament_mcp import aufbereitung as auf
from parlament_mcp.client import ParlamentClient


def test_text_ohne_html():
    roh = "55. Sitzung: <b>angenommen</b><br>Dafür: ÖVP, dagegen: FPÖ &amp; andere"
    assert auf.text_ohne_html(roh) == "55. Sitzung: angenommen / Dafür: ÖVP, dagegen: FPÖ & andere"
    assert auf.text_ohne_html(None) == ""


def test_json_liste():
    assert auf.json_liste('["ÖVP","SPÖ"]') == ["ÖVP", "SPÖ"]
    assert auf.json_liste(None) == []
    assert auf.json_liste("kein json") == ["kein json"]


def test_kurz_und_lang():
    span = '<span title="NEOS Parlamentsklub" class="zeigeTooltip">NEOS</span>'
    assert auf.kurz_und_lang(span) == ("NEOS", "NEOS Parlamentsklub")


def test_liste_regierungsvorlagen(liste_rv):
    zeilen = ParlamentClient._tabelle_zu_dicts(liste_rv)
    eintraege = [auf.gegenstand_aus_liste(z) for z in zeilen]
    rv252 = next(e for e in eintraege if e["nummer"] == "252 d.B.")
    assert rv252["titel"] == "Gewerbeordnung, Emissionsschutzgesetz für Kesselanlagen, Änderung"
    assert rv252["quelle"] == "https://www.parlament.gv.at/gegenstand/XXVIII/I/252"
    assert rv252["abstimmung_fraktionen"] == {
        "dafuer": ["ÖVP", "SPÖ", "NEOS", "GRÜNE"],
        "dagegen": ["FPÖ"],
    }
    # Jeder Eintrag hat eine Quelle
    assert all(e["quelle"].startswith("https://www.parlament.gv.at/") for e in eintraege)


def test_stichwortsuche(liste_rv):
    zeilen = ParlamentClient._tabelle_zu_dicts(liste_rv)
    eintraege = [auf.gegenstand_aus_liste(z) for z in zeilen]
    rv252 = next(e for e in eintraege if e["nummer"] == "252 d.B.")
    assert auf.passt_zu_stichwort(rv252, "gewerbeordnung")          # Titel, klein geschrieben
    assert auf.passt_zu_stichwort(rv252, "Umweltschutz Energie")    # Schlagwort + EuroVoc
    assert auf.passt_zu_stichwort(rv252, "")                        # leer = alles
    assert not auf.passt_zu_stichwort(rv252, "Gewerbeordnung Mond")  # alle Wörter nötig


def test_gegenstand_details(gegenstand_252):
    pfad = "/gegenstand/XXVIII/I/252"
    d = auf.gegenstand_details(gegenstand_252["content"], pfad)
    assert d["nummer"] == "252 d.B."
    assert d["quelle"] == "https://www.parlament.gv.at/gegenstand/XXVIII/I/252"
    assert "Bundesgesetzblatt I Nr. 89/2025" in [b["titel"] for b in d["bundesgesetzblatt"]]
    assert d["abstimmung_fraktionen"]["dagegen"] == ["FPÖ"]
    assert d["ablauf"][0] == {"phase": "Einlangen NR", "datum": "15.10.2025",
                              "text": "Einlangen im Nationalrat"}
    assert "Klima, Umwelt und Energie" in d["themen"]
    assert "lizenz" in d and "CC BY 4.0" in d["lizenz"]
    # Kein HTML in den Texten
    assert all("<" not in s["text"] for s in d["ablauf"])


def test_stellungnahmen_werden_nicht_weitergegeben(gegenstand_252):
    inhalt = copy.deepcopy(gegenstand_252["content"])
    inhalt["statements"] = {"documents": ["geheim"]}
    inhalt["names"][0]["portrait"] = {"src": "/foto.jpg"}
    d = auf.gegenstand_details(inhalt, "/gegenstand/XXVIII/I/252")
    text = str(d)
    assert "geheim" not in text
    assert "foto.jpg" not in text


def test_abstimmungen(gegenstand_252):
    a = auf.abstimmungen(gegenstand_252["content"], "/gegenstand/XXVIII/I/252")
    texte = [s["text"] for s in a["abstimmungen_im_ablauf"]]
    assert any("dritter Lesung angenommen" in t for t in texte)
    assert any("keinen Einspruch" in t for t in texte)  # Bundesrat
    assert "namentlich" in a["hinweis"]
    assert a["quelle"].endswith("/gegenstand/XXVIII/I/252")


def test_abgeordnete_nr_und_br(liste_nr, liste_br):
    nr = [auf.abgeordnete_aus_liste(z, "NR") for z in ParlamentClient._tabelle_zu_dicts(liste_nr)]
    assert nr[0]["name"] == "Aldali Lisa"
    assert nr[0]["klub"] == "NEOS"
    assert nr[0]["klub_voller_name"] == "NEOS Parlamentsklub"
    assert nr[0]["quelle"] == "https://www.parlament.gv.at/person/38385"

    br = [auf.abgeordnete_aus_liste(z, "BR") for z in ParlamentClient._tabelle_zu_dicts(liste_br)]
    assert br[0]["fraktion"] == "FPÖ"
    assert br[0]["bundesland"] == "Wien"


def test_person_nur_freigegebene_daten(person_145):
    inhalt = copy.deepcopy(person_145["content"])
    # Diese Bereiche stehen NICHT unter der offenen Lizenz und dürfen nicht raus:
    inhalt["kontakt"] = {"mail": ["test@example.org"]}
    inhalt["unvtrans"] = {"einleitung": "Unvereinbarkeit"}
    inhalt["medien"] = {"bild": "portrait.jpg"}
    inhalt["biografie"]["kurzbiografie"]["gebtext"] = "Geb.: 01.01.1900"

    p = auf.person_details(inhalt, 145)
    text = str(p)
    for verboten in ("test@example.org", "Unvereinbarkeit", "portrait.jpg", "1900"):
        assert verboten not in text
    assert p["name"] == "Doris Bures"
    assert p["mandate_und_funktionen"][0]["von"] == "02.09.2014"
    assert p["mandate_und_funktionen"][0]["bis"] is None   # noch aktiv
    assert p["quelle"] == "https://www.parlament.gv.at/person/145"
