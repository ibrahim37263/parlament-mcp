"""Gemeinsame Hilfen für die Tests.

Die Dateien in tests/beispieldaten/ sind echte, gekürzte Antworten von
parlament.gv.at (Stand November 2026, Lizenz CC BY 4.0). Gekürzt heißt:
nur die Bereiche, die unter der offenen Lizenz stehen.
"""

import json
from pathlib import Path

import pytest

ORDNER = Path(__file__).parent / "beispieldaten"


def lade(name: str):
    return json.loads((ORDNER / name).read_text(encoding="utf-8"))


@pytest.fixture
def liste_rv():
    return lade("liste_regierungsvorlagen.json")


@pytest.fixture
def gegenstand_252():
    return lade("gegenstand_XXVIII_I_252.json")


@pytest.fixture
def person_145():
    return lade("person_145.json")


@pytest.fixture
def liste_nr():
    return lade("liste_nationalrat.json")


@pytest.fixture
def liste_br():
    return lade("liste_bundesrat.json")
