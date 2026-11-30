"""CITATION.cff parses and names the four authors, in order (issue #176).

The authors and their ORCIDs come from the maintainers; this file and
CITATION.cff are in the allowlist of test_no_portuguese_accents.py for their
names.
"""

import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

# (given names, family names, ORCID, affiliation), in the order of citation.
AUTHORS = [
    (
        "Clayton",
        "Escouper das Chagas",
        "0009-0007-0906-1992",
        "Instituto Militar de Engenharia and Universidade Federal Fluminense",
    ),
    ("João Pedro", "López", "0009-0002-9162-1656", "Universidade Federal Fluminense"),
    ("Vanessa", "Braganholo", "0000-0002-1184-8192", "Universidade Federal Fluminense"),
    ("Leonardo", "Murta", "0000-0002-5173-1247", "Universidade Federal Fluminense"),
]


def _citation():
    return yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))


def _project():
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]


def test_the_citation_lists_exactly_the_four_authors_in_order():
    authors = [
        (a["given-names"], a["family-names"], a["orcid"], a["affiliation"])
        for a in _citation()["authors"]
    ]

    assert authors == [
        (given, family, f"https://orcid.org/{orcid}", affiliation)
        for given, family, orcid, affiliation in AUTHORS
    ]


def test_the_citation_describes_the_software():
    citation = _citation()

    assert citation["cff-version"] == "1.2.0"
    assert citation["type"] == "software"
    assert citation["title"] == "SpeeduPy"
    assert citation["license"] == _project()["license"]
    assert citation["repository-code"] == "https://github.com/dew-uff/speedupy"
    assert "preferred-citation" not in citation


def test_the_citation_version_is_the_project_version():
    assert str(_citation()["version"]) == _project()["version"]
