"""Elections to the Abgeordnetenhaus von Berlin: the published workbooks as bundles.

Run it with ``uv run python makers/de/be/abgeordnetenhaus.py <folder with the workbooks>``,
or with a year after the folder to build one election only. The folder holds the final
reports of the Landeswahlleiter too (``Report``).

The Amt für Statistik Berlin-Brandenburg publishes one workbook per election, with one
line per Wahlbezirk, the smallest unit that is counted. The workbooks come in three
layouts:

- 1990: one sheet ``Zweitstimme``. The Erststimmen are not published per Wahlbezirk, so
  that bundle has the section ``zweitstimme`` only.
- 1995 to 2016: the sheets ``Erststimme`` and ``Zweitstimme``.
- 2021 and 2023: the sheets ``AGH_W1`` and ``AGH_W2``, and ``AGH_Kandidaturen``, which
  says where each party and each Einzelbewerber stood.

The sheets of the Bezirksverordnetenversammlungen (``BVV``) are not read.

What the bundle says about a line:

- A Briefwahlbezirk has the channel ``brief`` and the level ``briefwahlbezirk``, every
  other Wahlbezirk ``urne`` and ``wahlbezirk``. A Briefwahlbezirk has no Wahlberechtigte
  of its own and gets no ``eligible`` row.
- The unit is ``de.be.bez.<Bezirk>.wk.<Wahlkreis>.wbz.<number>``, for a Briefwahlbezirk
  ``...bwbz.<number>``. Until 2001 a Briefwahlbezirk and a Wahlbezirk of one Bezirk can
  carry the same number, so the two are told apart in the id. The Wahlkreise are
  numbered within their Bezirk. Berlin had 23 Bezirke until 2000 and has 12 since, so
  ``de.be.bez.03`` is Wedding in 1999 and Pankow in 2001.
- The workbooks write ``0`` both where a party got no vote and where it did not stand.
  A row is written where the option drew at least one vote in its area: for the
  Erststimme the Wahlkreis, for the Zweitstimme the Bezirk, because a party stands
  with one Landesliste or with Bezirkslisten. This is a conclusion from the counts, not
  a statement of the publisher. Where ``AGH_Kandidaturen`` exists, the Wahlkreise found
  in this way are compared with it.
- The Einzelbewerber of a Wahlkreis are ``de.be.bez.<Bezirk>.wk.<Wahlkreis>
  .einzelbewerber.<n>``, counted from 1 in the order of their columns. They have no
  party.
- ``Wähler`` is one number per Wahlbezirk and becomes one ``voters`` row. It is not the
  sum of the valid and the invalid votes of a section: the workbooks differ from that
  sum by a few voters in many Wahlbezirke, in both directions, and the bundle keeps
  what is published.
- The split of the Wahlberechtigte (A1, A2, A3) and the voters with a Wahlschein (B1)
  have no kind and are not stored. The valid votes are a sum and are not stored.

What is checked before a bundle is written: the checksum of the workbook, the number of
lines the workbook states for itself, that the vote columns of a line add up to its
valid votes, that the two sheets describe the same Wahlbezirke with the same
Wahlberechtigte and Wähler, and the totals of the Land in ``Release.published``, which
are typed in from a second publication of the result.

A party stands with one Landesliste or with a Bezirksliste in each Bezirk, and the law
divides its seats accordingly. Who had Bezirkslisten is read from ``AGH_Kandidaturen`` where
it exists. For the elections from 1990 to 2016 it is typed in from the final reports
(``Release.district_lists``). For 1990 to 2001 only the parties that got seats are named
there, so the others are missing.

The seats each party won are typed in from the final reports and written to
``official/README.md``, with the report itself where its imprint allows a copy.

Parties that are not yet in ``parties/de/de.bund.json`` get a slug here (``PARTIES``).
"""

from __future__ import annotations

import hashlib
import re
import shutil
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import openpyxl
from wahlwerk.errors import InputError
from wahlwerk.io import Bundle, get_folder, read_bundle, write_bundle
from wahlwerk.model import Hierarchy, ListsPerUnit, Tally, TallyRow

Line = dict[str, Any]
# what a count is of: kind, section, option
Key = tuple[str, str | None, str | None]

BODY = "de.be.abgeordnetenhaus"
LICENCE_URL = "http://creativecommons.org/licenses/by/3.0/de/"

# the names a column has in one of the layouts, and the one name used here
COLUMN_NAMES = {
    "Berlin OstWest": "OstWest",
    "Wählende": "Wähler",
    "Wählende B1": "Wähler B1",
}
BEZIRK, WAHLBEZIRK, ART = "Bezirksnummer", "Wahlbezirk", "Wahlbezirksart"
WAHLKREIS, BUNDESTAGSWAHLKREIS, OSTWEST = (
    "Abgeordnetenhauswahlkreis",
    "Bundestagswahlkreis",
    "OstWest",
)
ELIGIBLE, VOTERS = "Wahlberechtigte insgesamt", "Wähler"
INVALID, VALID = "Ungültige Stimmen", "Gültige Stimmen"
# every column that is not a vote column; some layouts lack some of them
OTHER_COLUMNS = {
    "Stimmart",
    "Adresse",
    BEZIRK,
    "Bezirksname",
    WAHLBEZIRK,
    ART,
    "Briefwahlbezirk",
    WAHLKREIS,
    BUNDESTAGSWAHLKREIS,
    OSTWEST,
    ELIGIBLE,
    "Wahlberechtigte A1",
    "Wahlberechtigte A2",
    "Wahlberechtigte A3",
    VOTERS,
    "Wähler B1",
    INVALID,
    VALID,
    # 2021: the Wahlbezirk that took in the votes of this one (Sec. 68 BWO), mostly empty
    "aufn",
}
IS_BRIEF = {"Urnenwahlbezirk": False, "W": False, "Briefwahlbezirk": True, "B": True}
STADTHAELFTEN = {"Berlin-Ost": "ost", "O": "ost", "Berlin-West": "west", "W": "west"}
EINZELBEWERBER = re.compile(r"EB( \d+)?")

# column name -> party slug, for all elections. No name stands for two parties.
PARTIES = {
    "AfD": "afd",
    "AGFG": "agfg",
    "ALFA": "alfa",
    "APD": "apd",
    "APPD": "appd",
    "B": "bergpartei",
    "B*": "bergpartei",
    "B90/GR": "buendnis-90-gruene",  # the list of 1990 in the east of the city
    "BFB": "bfb",
    "BID": "bid",
    "BIG": "big",
    "Bildet Berlin!": "bildet-berlin",
    "Bildung": "bildungspartei",
    "BSP Berlin": "bsp-berlin",
    "BÜNDNIS21": "buendnis21",
    "BÜRGERBESTIMMT": "buergerbestimmt",
    "BÜRGERBUND": "buergerbund",
    "BüSo": "bueso",
    "CDU": "cdu",
    "Couragierte": "couragierte",
    "DAP": "dap",
    "DDD": "ddd",
    "ddp": "ddp",
    "Deutsche Konservative": "deutsche-konservative",
    "DIE EINHEIT": "die-einheit",
    "DIE FRAUEN": "frauen",
    "DIE FREIHEIT": "die-freiheit",
    "Die Grauen": "die-grauen",
    "Die Humanisten": "pdh",
    "DIE LINKE": "linke",
    "Die Linke.": "linkspartei-pds",  # 2006: Die Linkspartei.PDS
    "Die PARTEI": "partei",
    "DIE VIOLETTEN": "violetten",
    "dieBasis": "diebasis",
    "DKP": "dkp",
    "DL": "dl",
    "DPD": "dpd",
    "DSU": "dsu",
    "du.": "urbane",
    "Eltern": "elternpartei",
    "FAMILIE": "familie",
    "FDP": "fdp",
    "Flut": "flut",
    "FORUM": "neues-forum",
    "Freie Union": "freie-union",
    "FREIE WÄHLER": "fw",
    "FWD": "fwd",
    "Gesundheitsforschung": "gesundheitsforschung",
    "GRAUE": "graue",
    "Graue Panther": "graue-panther",  # founded after DIE GRAUEN were dissolved in 2008
    "GRÜNE": "gruene",
    "GRÜNE/AL": "gruene-al",  # 1990: DIE GRÜNEN/Alternative Liste, in the west of the city
    "HL Berlin": "hanf-liga-berlin",
    "HP": "hp",
    "HUMANWIRTSCHAFT": "humanwirtschaft",
    "jetztWIR": "jetztwir",
    "Klimaliste Berlin": "klimaliste-be",
    # 1995: taken to be the party founded in 1990, not the one banned in 1956; unverified
    "KPD": "kpd-1990",
    "KPD/RZ": "kpd-rz",
    "KrPD/RZ": "kpd-rz",  # the same party, abbreviated differently in 1995
    "LD": "ld",
    "LKR": "lkr",
    "MENSCHLICHE WELT": "menschliche-welt",
    "MIETERPARTEI": "mieterpartei",
    "MLPD": "mlpd",
    "NATIONALE": "nationale",
    "NATURGESETZ": "naturgesetz",
    "NEUE DEMOKRATIE": "neue-demokratie",
    "Neue Demokraten": "neue-demokraten",
    "NPD": "npd",
    "ÖDP": "oedp",
    "ödp": "oedp",
    "Offensive D": "offensive-d",
    "ÖkoLi": "oekoli",
    "PASS": "pass",
    "PDS": "pds",
    "PIRATEN": "piraten",
    "pro Deutschland": "pro-deutschland",
    "PSG": "psg",  # renamed Sozialistische Gleichheitspartei (sgp) in 2017
    "PsMD": "psmd",
    "REP": "rep",
    "SGP": "sgp",
    "SPD": "spd",
    "STATT Partei": "statt-partei",
    "Team Todenhöfer": "team-todenhoefer",
    "TIERSCHUTZ": "tierschutzpartei",
    "Tierschutz": "tierschutzpartei",
    "TIERSCHUTZ hier!": "tierschutz-hier",
    "Tierschutzallianz": "tierschutzallianz",
    "Tierschutzpartei": "tierschutzpartei",
    "UFB": "ufb",
    "UNABHÄNGIGE": "unabhaengige",
    "Volt": "volt",
    "WASG": "wasg",
    "WBK": "wbk",
    "WiB": "wib",
}


@dataclass(frozen=True)
class Report:
    """The final report of the Landeswahlleiter on one election, a PDF."""

    day: date  # the election it reports on
    file: str
    publisher: str
    title: str
    sha256: str
    terms: str  # what the imprint says about passing the report on, in its words
    is_kept: bool  # whether those terms allow a copy of the whole file in the archive

    @property
    def url(self) -> str:
        """Where the report is published."""
        return f"{REPORTS}/{self.file}"


@dataclass(frozen=True)
class Release:
    """The published workbook of one election and what the maker needs to know of it."""

    day: date
    file: str
    url: str
    retrieved: date
    sha256: str
    sheets: dict[str, str]  # section -> name of its sheet
    einzelbewerber: tuple[str, ...] = ()  # columns named after a person
    candidacies: str | None = None  # the sheet that says who stood where
    district_lists: tuple[str, ...] = ()  # the parties with Bezirkslisten, where typed in
    district_lists_source: str = ""  # where ``district_lists`` was read
    published: dict[Key, int] = field(default_factory=dict)  # totals of the Land
    published_source: str = ""  # where ``published`` was read
    report: Report | None = None  # the final report on this election
    seats: dict[str, int] = field(default_factory=dict)  # party as the report names it -> seats
    size_chamber: int = 0  # the seats in all, as published
    seats_table: Report | None = None  # the report whose table the seats were read in
    seats_page: int = 0  # the page of that table
    seats_note: str = ""  # what else the reports say about the seats


def open_workbook(release: Release, path: Path) -> Any:
    """The workbook at ``path``, after checking its checksum."""
    found = hashlib.sha256(path.read_bytes()).hexdigest()
    if found != release.sha256:
        raise InputError(f"{path}: checksum {found} is not the one on record, {release.sha256}")
    return openpyxl.load_workbook(path, read_only=True, data_only=True)


def cells_of(workbook: Any, sheet: str, where: Path) -> list[tuple[Any, ...]]:
    """All rows of a sheet as tuples of cell values."""
    if sheet not in workbook.sheetnames:
        raise InputError(f"{where}: no sheet {sheet!r}, there are {workbook.sheetnames}")
    return list(workbook[sheet].iter_rows(values_only=True))


def read_lines(workbook: Any, sheet: str, where: Path) -> tuple[list[str], list[Line]]:
    """The vote columns and the lines of one sheet of results.

    A header that is broken over two lines is joined, and the names that differ
    between the layouts are made one (``COLUMN_NAMES``). Empty rows and empty columns
    at the end are left out. Several columns called ``EB`` are numbered.

    Returns
    -------
    tuple of (list of str, list of Line)
        The names of the vote columns in the order of the sheet, and one mapping from
        column name to cell value per Wahlbezirk.

    Raises
    ------
    InputError
        If a column has no name, or two columns have the same one.
    """
    rows = cells_of(workbook, sheet, where)
    header: list[str | None] = [
        None if cell is None else re.sub(r"\s+", " ", str(cell).replace("-\n", "")).strip()
        for cell in rows[0]
    ]
    while header and header[-1] is None:
        header.pop()
    names: list[str] = []
    for name in header:
        if name is None:
            raise InputError(f"{where}, sheet {sheet}: a column without a name")
        name = COLUMN_NAMES.get(name, name)
        if name == "EB":
            name = f"EB {1 + sum(1 for other in names if EINZELBEWERBER.fullmatch(other))}"
        if name in names:
            raise InputError(f"{where}, sheet {sheet}: two columns {name!r}")
        names.append(name)
    lines = []
    for number, row in enumerate(rows[1:], start=2):
        if all(cell is None for cell in row):
            continue
        if any(cell is not None for cell in row[len(names) :]):
            raise InputError(f"{where}, sheet {sheet}, row {number}: cells beyond the header")
        lines.append(dict(zip(names, row[: len(names)], strict=True)))
    return [name for name in names if name not in OTHER_COLUMNS], lines


def count(line: Line, column: str) -> int:
    """The whole number in ``column`` of ``line``."""
    value = line[column]
    if type(value) is not int or value < 0:
        raise InputError(f"column {column!r}: {value!r} is not a count")
    return value


def bezirk_of(line: Line) -> str:
    """The unit id of the Bezirk of a line."""
    return f"de.be.bez.{int(line[BEZIRK]):02d}"


def wahlkreis_of(line: Line) -> str:
    """The unit id of the Wahlkreis of a line, numbered within its Bezirk."""
    return f"{bezirk_of(line)}.wk.{int(line[WAHLKREIS]):03d}"


def is_brief(line: Line) -> bool:
    """Whether a line is a Briefwahlbezirk."""
    if line[ART] not in IS_BRIEF:
        raise InputError(f"{ART} is {line[ART]!r}")
    return IS_BRIEF[line[ART]]


def unit_of(line: Line) -> str:
    """The unit id of a Wahlbezirk: Bezirk, Wahlkreis, kind and number keep it unique."""
    number = str(line[WAHLBEZIRK]).strip().lower()
    if number.isdigit():
        number = f"{int(number):03d}"
    if not re.fullmatch(r"[0-9a-z]+", number):
        raise InputError(f"{WAHLBEZIRK} is {line[WAHLBEZIRK]!r}")
    return f"{wahlkreis_of(line)}.{'bwbz' if is_brief(line) else 'wbz'}.{number}"


def area_of(section: str, line: Line) -> str:
    """Where an option stands: a candidate in a Wahlkreis, a list in a Bezirk."""
    return wahlkreis_of(line) if section == "erststimme" else bezirk_of(line)


def votes_by_area(section: str, columns: list[str], lines: list[Line]) -> dict[str, Counter[str]]:
    """Per area the votes of every column, summed over its Wahlbezirke."""
    drew: dict[str, Counter[str]] = {}
    for line in lines:
        votes = drew.setdefault(area_of(section, line), Counter())
        for column in columns:
            votes[column] += count(line, column)
    return drew


def options_by_area(
    release: Release,
    section: str,
    columns: list[str],
    lines: list[Line],
    where: Path,
    listed: Candidacies | None = None,
) -> dict[str, dict[str, str]]:
    """Per area the columns that stood there, each with its option.

    A column stood where it drew at least one vote. Where ``listed`` is given, a party
    stood for the Erststimme in the Wahlkreise the sheet of candidacies names, with or
    without votes. A party column gives the slug of the party. A column of an
    Einzelbewerber gives the id of a candidate, numbered within the Wahlkreis in the
    order of the columns.

    Raises
    ------
    InputError
        If a column is neither a known party nor an Einzelbewerber, an Einzelbewerber
        got Zweitstimmen, or a party got Erststimmen where ``listed`` has no candidate.
    """
    by_sheet = listed is not None and section == "erststimme"
    found: dict[str, dict[str, str]] = {}
    for area, votes in votes_by_area(section, columns, lines).items():
        single = 0
        found[area] = {}
        for column in columns:
            if by_sheet and column in PARTIES and listed is not None:
                if (column, area) in listed.parties:
                    found[area][column] = PARTIES[column]
                elif votes[column]:
                    raise InputError(f"{where}: {column} has Erststimmen in {area}, no candidate")
                continue
            if votes[column] == 0:
                continue
            if column in PARTIES:
                found[area][column] = PARTIES[column]
            elif EINZELBEWERBER.fullmatch(column) or column in release.einzelbewerber:
                if section != "erststimme":
                    raise InputError(f"{where}: Zweitstimmen for the Einzelbewerber {column!r}")
                single += 1
                found[area][column] = f"{area}.einzelbewerber.{single}"
            else:
                raise InputError(f"{where}: the column {column!r} is no known party")
    return found


def tally_rows(
    release: Release,
    sheets: dict[str, tuple[list[str], list[Line]]],
    where: Path,
    listed: Candidacies | None = None,
) -> tuple[list[TallyRow], dict[str, str | None]]:
    """The tally rows in the order of the workbook, and the options they name.

    Raises
    ------
    InputError
        If the sheets do not describe the same Wahlbezirke, a line does not add up, or a
        Briefwahlbezirk has Wahlberechtigte.
    """
    rows: list[TallyRow] = []
    options: dict[str, str | None] = {}
    first = next(iter(sheets.values()))[1]
    for line in first:
        unit, brief = unit_of(line), is_brief(line)
        if brief and count(line, ELIGIBLE) != 0:
            raise InputError(f"{where}: {unit}: a Briefwahlbezirk with Wahlberechtigte")
        if not brief:
            rows.append(TallyRow(unit, "eligible", None, None, None, count(line, ELIGIBLE)))
        rows.append(
            TallyRow(unit, "voters", None, "brief" if brief else "urne", None, count(line, VOTERS))
        )
    by_unit: dict[str, list[TallyRow]] = {}
    for section, (columns, lines) in sheets.items():
        if [unit_of(line) for line in lines] != [unit_of(line) for line in first]:
            raise InputError(f"{where}: the sheets do not list the same Wahlbezirke in one order")
        stood = options_by_area(release, section, columns, lines, where, listed)
        for line, other in zip(lines, first, strict=True):
            unit = unit_of(line)
            if (line[ELIGIBLE], line[VOTERS]) != (other[ELIGIBLE], other[VOTERS]):
                raise InputError(f"{where}: {unit}: the sheets differ in {ELIGIBLE} or {VOTERS}")
            channel = "brief" if is_brief(line) else "urne"
            mine = by_unit.setdefault(unit, [])
            mine.append(TallyRow(unit, "invalid", section, channel, None, count(line, INVALID)))
            if sum(count(line, column) for column in columns) != count(line, VALID):
                raise InputError(f"{where}: {unit}: the {section} columns are not {VALID}")
            for column, option in stood[area_of(section, line)].items():
                options[option] = PARTIES.get(column)
                mine.append(TallyRow(unit, "votes", section, channel, option, count(line, column)))
    ordered: list[TallyRow] = []
    for row in rows:
        ordered.append(row)
        if row.kind == "voters":
            ordered.extend(by_unit[row.unit])
    return ordered, options


def hierarchies(lines: list[Line], where: Path) -> dict[str, Hierarchy]:
    """The three hierarchies, each down to the Wahlbezirke.

    They are the electoral one (Land, Bezirk, Wahlkreis), the two halves of the city and
    the Wahlkreise of the Bundestag.
    """
    land: tuple[str, str | None] = ("land", None)
    electoral, halves, federal = {"de.be": land}, {"de.be": land}, {"de.be": land}
    for line in lines:
        unit = unit_of(line)
        level = "briefwahlbezirk" if is_brief(line) else "wahlbezirk"
        if unit in electoral:
            raise InputError(f"{where}: {unit} is listed twice")
        if line[OSTWEST] not in STADTHAELFTEN:
            raise InputError(f"{where}: {unit}: {OSTWEST} is {line[OSTWEST]!r}")
        half = f"de.be.{STADTHAELFTEN[line[OSTWEST]]}"
        bundestag = f"de.bund.wk.{int(line[BUNDESTAGSWAHLKREIS]):03d}"
        electoral[bezirk_of(line)] = ("bezirk", "de.be")
        electoral[wahlkreis_of(line)] = ("wahlkreis", bezirk_of(line))
        electoral[unit] = (level, wahlkreis_of(line))
        halves[half] = ("stadthaelfte", "de.be")
        halves[unit] = (level, half)
        federal[bundestag] = ("bundestagswahlkreis", "de.be")
        federal[unit] = (level, bundestag)
    return {
        "electoral": Hierarchy("electoral", electoral),
        "stadthaelfte": Hierarchy("stadthaelfte", halves),
        "bundestagswahlkreis": Hierarchy("bundestagswahlkreis", federal),
    }


def described(workbook: Any, where: Path) -> tuple[str, int, int]:
    """What the workbook says of itself: its title, its number of lines and its year.

    The number is that of the lines of a sheet, the year that of the publication. The
    licence it states must be CC BY 3.0 DE.
    """
    notes = {
        str(row[0]).strip(): row[1]
        for row in cells_of(workbook, "Erläuterungen", where)[:12]
        if len(row) > 1 and row[0] is not None
    }
    imprint = " ".join(
        str(cell) for row in cells_of(workbook, "Impressum", where) for cell in row if cell
    )
    year = re.search(r"Potsdam,\s*(\d{4})", imprint)
    if "Inhalt der Daten" not in notes or "Zahl der Datensätze" not in notes or year is None:
        raise InputError(f"{where}: the workbook does not describe itself as expected")
    if "Namensnennung 3.0 Deutschland" not in imprint and LICENCE_URL not in imprint:
        raise InputError(f"{where}: the workbook does not state the licence CC BY 3.0 DE")
    title = re.sub(r"\s+", " ", str(notes["Inhalt der Daten"])).strip()
    return title, int(notes["Zahl der Datensätze"]), int(year.group(1))


@dataclass(frozen=True)
class Candidacies:
    """Who stood in which Wahlkreis, as the sheet ``AGH_Kandidaturen`` says."""

    parties: frozenset[tuple[str, str]]  # column of the party and Wahlkreis
    number_single: dict[str, int]  # Wahlkreis -> how many Einzelbewerber stood there
    kinds: dict[str, str]  # column of the party -> L, B or W


def read_candidacies(workbook: Any, sheet: str, where: Path) -> Candidacies:
    """The sheet of candidacies, with the Einzelbewerber counted per Wahlkreis.

    The sheet names the Einzelbewerber by person or only as ``EB``, so they are not
    matched by name with the columns of the results.
    """
    parties: set[tuple[str, str]] = set()
    number_single: Counter[str] = Counter()
    kinds: dict[str, str] = {}
    for name, kind, area in candidacies(workbook, sheet, where):
        if kind not in ("L", "B", "W"):
            raise InputError(f"{where}, sheet {sheet}: {name} is of kind {kind!r}")
        if name in PARTIES:
            kinds[name] = kind
            if area is not None:
                parties.add((name, area))
        elif area is None:
            raise InputError(f"{where}, sheet {sheet}: {name} stood in no Wahlkreis")
        else:
            number_single[area] += 1
    return Candidacies(frozenset(parties), dict(number_single), kinds)


def candidacies(workbook: Any, sheet: str, where: Path) -> Iterator[tuple[str, str, str | None]]:
    """Who stood in which Wahlkreis, from ``AGH_Kandidaturen``: name, kind, Wahlkreis.

    The sheet has one row per party or Einzelbewerber. After the name comes the kind of
    its lists (``L`` a Landesliste, ``B`` Bezirkslisten, ``W`` Wahlkreise only), then one
    cell per Wahlkreis, holding the number of the Wahlkreis where a candidate stood. The
    name of a Bezirk stands above its first Wahlkreis. The last two columns repeat the
    name. A party with a list and no candidate in any Wahlkreis comes once, without a
    Wahlkreis.
    """
    rows = cells_of(workbook, sheet, where)
    top = next(i for i, row in enumerate(rows) if row[2] == "Art")
    areas: list[tuple[int, int]] = []  # Bezirk and Wahlkreis of each column
    for cell in rows[top][3:-2]:
        if cell not in (None, ""):
            areas.append((len({bezirk for bezirk, _ in areas}) + 1, 1))
        else:
            areas.append((areas[-1][0], areas[-1][1] + 1))
    for row in rows[top + 1 :]:
        if row[1] in (None, ""):
            continue
        if all(cell in (None, "") for cell in row[3:-2]):
            yield str(row[1]).strip(), str(row[2]).strip(), None
        for (bezirk, wahlkreis), cell in zip(areas, row[3:-2], strict=True):
            if cell in (None, ""):
                continue
            if int(cell) != wahlkreis:
                raise InputError(f"{where}, sheet {sheet}: {row[1]}: {cell!r} under {wahlkreis}")
            yield (
                str(row[1]).strip(),
                str(row[2]).strip(),
                f"de.be.bez.{bezirk:02d}.wk.{wahlkreis:03d}",
            )


def lists_per_bezirk(release: Release, listed: Candidacies | None) -> tuple[ListsPerUnit, ...]:
    """Who stood with Bezirkslisten, from the sheet or as typed in; empty if not on record."""
    if listed is not None:
        parties = {PARTIES[name] for name, kind in listed.kinds.items() if kind == "B"}
        source = f"{release.file}, sheet {release.candidacies}, column Art"
    elif release.district_lists:
        parties = set(release.district_lists)
        source = release.district_lists_source
    else:
        return ()
    return (ListsPerUnit(level="bezirk", parties=frozenset(parties), source=source),)


def check_candidacies(
    release: Release,
    listed: Candidacies,
    sheets: dict[str, tuple[list[str], list[Line]]],
    where: Path,
) -> list[str]:
    """Compare the votes with what the sheet of candidacies says.

    Every Wahlkreis must have as many Einzelbewerber with votes as the sheet lists, a
    party with a Landesliste must have Zweitstimmen in every Bezirk, and a party
    without a list none.

    Returns
    -------
    list of str
        The candidates of a party who are listed and got no vote in their whole
        Wahlkreis, as ``<column> in <Wahlkreis>``. They keep their rows of zero.
    """
    columns, lines = sheets["erststimme"]
    drew = votes_by_area("erststimme", columns, lines)
    for area, votes in drew.items():
        single = sum(1 for column in columns if column not in PARTIES and votes[column])
        if single != listed.number_single.get(area, 0):
            raise InputError(
                f"{where}: {area}: {single} Einzelbewerber with votes, "
                f"{listed.number_single.get(area, 0)} listed"
            )
    zweit_columns, zweit_lines = sheets["zweitstimme"]
    lists = options_by_area(release, "zweitstimme", zweit_columns, zweit_lines, where)
    for name, kind in listed.kinds.items():
        with_votes = sum(1 for options in lists.values() if name in options)
        if (kind == "L" and with_votes != len(lists)) or (kind == "W" and with_votes):
            raise InputError(
                f"{where}: {name} is of kind {kind}, Zweitstimmen in {with_votes} Bezirke"
            )
    return sorted(
        f"{column} in {area}" for column, area in listed.parties if not drew[area][column]
    )


def check_published(release: Release, rows: list[TallyRow], where: Path) -> int:
    """Compare the sums over the Land with the totals in ``release.published``."""
    sums: Counter[Key] = Counter()
    for row in rows:
        option = None if row.option is None or ".einzelbewerber." in row.option else row.option
        if row.kind == "votes" and option is None:
            continue  # an Einzelbewerber has no total of the Land
        sums[(row.kind, row.section, option)] += row.count
    wrong = {
        key: (number, sums[key]) for key, number in release.published.items() if sums[key] != number
    }
    if wrong:
        raise InputError(f"{where}: published and summed differ: {wrong}")
    return len(release.published)


def describe_report(report: Report, place: str = "here") -> str:
    """One entry of the list of sources: the report, its address and whether it is kept."""
    lines = [
        f"- `{report.file}`: {report.publisher}, *{report.title}*,",
        f"  <{report.url}>, retrieved {RETRIEVED.isoformat()}, SHA-256",
        f"  `{report.sha256}`.",
    ]
    terms = f"The imprint says: *{report.terms}*" if report.terms else TERMS_MISSING
    if report.is_kept:
        lines.append(f"  The file is kept {place}, unchanged. {terms}")
    else:
        lines.append(
            "  The file is not kept in the archive; the checksum is of the file as retrieved. "
            + terms
        )
    return "\n".join(lines)


def check_official(release: Release, folder: Path) -> tuple[Report, Report]:
    """Check the final report and the published seats before anything is written.

    Returns
    -------
    tuple of Report
        The final report of the election and the report its seats were read in.

    Raises
    ------
    InputError
        If a release has no report or no seats, if the report in ``folder`` is not the
        one on record, or if the seats do not add up to the published size.
    """
    report, table = release.report, release.seats_table
    if report is None or table is None or not release.seats:
        raise InputError(f"{release.day}: no report or no published seats on record")
    if sum(release.seats.values()) != release.size_chamber:
        raise InputError(
            f"{release.day}: the seats add up to {sum(release.seats.values())}, "
            f"the report says {release.size_chamber}"
        )
    path = folder / report.file
    found = hashlib.sha256(path.read_bytes()).hexdigest()
    if found != report.sha256:
        raise InputError(f"{path}: checksum {found} is not the one on record, {report.sha256}")
    return report, table


def write_official(
    release: Release, report: Report, table: Report, folder: Path, target: Path
) -> None:
    """Write ``official/``: the published seats and the final report they belong to.

    The report is copied byte for byte where its imprint allows that. Where it does
    not, the folder names the report, its address and its checksum only.
    """
    official = target / "official"
    official.mkdir()
    if report.is_kept:
        shutil.copyfile(folder / report.file, official / report.file)
    sources = [describe_report(report)]
    if table != report:
        # the seats were read in a later report, which is kept in its own bundle
        sources.append(describe_report(table, f"in `../../{table.day.isoformat()}/official/`"))
    parties = ", ".join(f"{party} {number}" for party, number in release.seats.items())
    text = [
        "# Published result",
        "",
        "## Sources",
        "",
        *sources,
        "",
        "## Seats",
        "",
        f"{parties}; {release.size_chamber} seats. Read in Tab. 4.8, *Mandate der Parteien im",
        f"Abgeordnetenhaus von Berlin*, page {release.seats_page} of `{table.file}`.",
    ]
    if release.seats_note:
        text += ["", release.seats_note]
    (official / "README.md").write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")


def make(release: Release, folder: Path, archive: Path) -> None:
    """Read the workbook in ``folder``, check it and write the bundle."""
    path = folder / release.file
    workbook = open_workbook(release, path)
    title, number_lines, year = described(workbook, path)
    sheets = {
        section: read_lines(workbook, sheet, path) for section, sheet in release.sheets.items()
    }
    for section, (_, lines) in sheets.items():
        if len(lines) != number_lines:
            raise InputError(
                f"{path}: {len(lines)} lines of {section}, the workbook says {number_lines}"
            )
    listed = read_candidacies(workbook, release.candidacies, path) if release.candidacies else None
    rows, options = tally_rows(release, sheets, path, listed)
    compared = check_published(release, rows, path)
    stood = 0
    if listed is None:
        note = (
            "A row is written where the option drew at least one vote in its area "
            "(Erststimme: Wahlkreis, Zweitstimme: Bezirk); the workbook does not tell a "
            "party without votes from one that did not stand."
        )
    else:
        stood = len(listed.parties) + sum(listed.number_single.values())
        note = (
            f"The Erststimme rows of a party follow the sheet {release.candidacies}. A list "
            "has Zweitstimme rows in the Bezirke where it drew at least one vote, an "
            "Einzelbewerber rows where the column drew one."
        )
        without = check_candidacies(release, listed, sheets, path)
        if without:
            note += f" Listed and without a vote in the whole Wahlkreis: {', '.join(without)}."
    if release.published:
        note += f" {compared} totals of the Land agree with {release.published_source}."
    else:
        note += " No second publication of the totals was compared."
    bundle = Bundle(
        body=BODY,
        day=release.day,
        kinds=("eligible", "voters", "invalid", "votes"),
        sections=tuple(sheets),
        channels=("urne", "brief"),
        tally=Tally(rows),
        options=options,
        hierarchies=hierarchies(next(iter(sheets.values()))[1], path),
        lists=lists_per_bezirk(release, listed),
        source={
            "publisher": "Amt für Statistik Berlin-Brandenburg",
            "title": title,
            "url": release.url,
            "licence": "CC-BY-3.0-DE",
            "attribution": (
                f"Amt für Statistik Berlin-Brandenburg, Potsdam, {year}; Lizenz: Creative "
                f"Commons Namensnennung 3.0 Deutschland (CC BY 3.0 DE), {LICENCE_URL}; "
                f"Datensatz: {release.url}; die Daten wurden geändert "
                "(Abgeordnetenhauswahl in eine lange Tabelle je Wahlbezirk umgeformt)."
            ),
            "retrieved": release.retrieved,
            "sha256": release.sha256,
        },
        build={
            "maker": "makers/de/be/abgeordnetenhaus.py",
            "made_on": date.today(),
            "note": note,
        },
    )
    # every input is checked before the old bundle goes
    report, table = check_official(release, folder)
    target = archive / "elections" / get_folder(BODY) / release.day.isoformat()
    if target.exists():
        shutil.rmtree(target)  # a bundle is built whole, never patched
    write_bundle(bundle, target)
    (target / "as_found").mkdir()
    shutil.copyfile(path, target / "as_found" / release.file)
    write_official(release, report, table, folder, target)
    back = read_bundle(target)
    if back.tally.rows != bundle.tally.rows or back.options != bundle.options:
        raise InputError(f"{target}: the bundle does not read back as written")
    print(
        f"{release.day}: {len(back.tally)} rows, {len(back.tally.get_units())} units, "
        f"{len(options)} options, {compared} published totals and {stood} candidacies "
        f"matched, written to {target}"
    )


DOWNLOADS = "https://download.statistik-berlin-brandenburg.de"
RETRIEVED = date(2026, 12, 30)
TWO_SHEETS = {"erststimme": "Erststimme", "zweitstimme": "Zweitstimme"}
TWO_SHEETS_2021 = {"erststimme": "AGH_W1", "zweitstimme": "AGH_W2"}

REPORTS = "https://www.berlin.de/wahlen/historie/berliner-wahlen/ergebnisberichte"


def describe_source(tables: str) -> str:
    """The final report the totals of the Land were typed in from, with its tables."""
    return f"the final report of the Landeswahlleiter ({tables}, at {REPORTS})"


def land_totals(
    eligible: int, voters: int, invalid: dict[str, int], votes: dict[str, dict[str, int]]
) -> dict[Key, int]:
    """The totals of the Land of one final report, keyed like the sums of a tally.

    Parameters
    ----------
    eligible, voters : int
        Wahlberechtigte and Wähler.
    invalid : dict of str to int
        The invalid votes per section.
    votes : dict of str to dict of str to int
        Per section the votes of the larger parties, by slug.
    """
    totals: dict[Key, int] = {("eligible", None, None): eligible, ("voters", None, None): voters}
    for section, number in invalid.items():
        totals[("invalid", section, None)] = number
    for section, parties in votes.items():
        for party, number in parties.items():
            totals[("votes", section, party)] = number
    return totals


# what the README says where an imprint is silent on passing the report on
TERMS_MISSING = "The imprint states no terms for passing the report on."
TERMS_2001 = (
    "Für nichtgewerbliche Zwecke sind Vervielfältigung und unentgeltliche Verbreitung, auch "
    "auszugsweise, mit Quellenangabe gestattet. Die Verbreitung, auch auszugsweise, über "
    "elektronische Systeme/Datenträger bedarf der vorherigen Zustimmung. Alle übrigen Rechte "
    "bleiben vorbehalten."
)
TERMS_CC = (
    "Dieses Werk ist unter einer Creative Commons Lizenz vom Typ Namensnennung 3.0 "
    "Deutschland zugänglich. Um eine Kopie dieser Lizenz einzusehen, konsultieren Sie "
    f"{LICENCE_URL}"
)
LANDESAMT = "Der Landeswahlleiter Berlin, Statistisches Landesamt Berlin"
AMT = "Amt für Statistik Berlin-Brandenburg"

# The final reports. Tab. 4.8 of the one on 2023 lists the seats of every election since
# 1990 but 2021, which the report on 2021 has. A whole file is kept only where the imprint
# allows passing it on: not where it is silent, asks for consent before electronic
# distribution (2001, 2006) or allows extracts only (2011).
REPORT_1990 = Report(
    day=date(1990, 12, 2),
    file="landeswahlleiter_bt_1990_bea.pdf",
    publisher=LANDESAMT,
    title="Wahlen '90 in Berlin. Amtliches Endergebnis (geänderte Fassung vom 25. Mai 2020)",
    sha256="25afd717b45790155025b63336340d905574a122286d71a7a431f9344c9ad54a",
    terms="",
    is_kept=False,
)
REPORT_1995 = Report(
    day=date(1995, 10, 22),
    file="landeswahlleiter_ah_bvv_4j-95_bea.pdf",
    publisher=LANDESAMT,
    title=(
        "Wahlen im Oktober 95. Abgeordnetenhaus, Bezirksverordnetenversammlungen. "
        "Endgültiges Ergebnis (geänderte Fassung vom 18.05.2020)"
    ),
    sha256="4174d300a215758551d0fa64bd97512bc6fa6c1c5d727dd0ef84969e8b550908",
    terms="",
    is_kept=False,
)
REPORT_1999 = Report(
    day=date(1999, 10, 10),
    file="landeswahlleiterbericht_ah1999.pdf",
    publisher=LANDESAMT,
    title=(
        "Wahlen in Berlin am 10. Oktober 1999. Abgeordnetenhaus, "
        "Bezirksverordnetenversammlungen. Endgültiges Ergebnis (geänderte Fassung vom 17.04.2020)"
    ),
    sha256="e3008153891a7d5f612f6b6e649b11bfb7e4a7e2b72cb82f08680de78485ab08",
    terms=(
        "Nachdruck, auch auszugsweise, mit Quellenangabe „Der Landeswahlleiter Berlin“ gestattet."
    ),
    is_kept=True,
)
REPORT_2001 = Report(
    day=date(2001, 10, 21),
    file="landeswahlleiterbericht_ah2001.pdf",
    publisher=LANDESAMT,
    title=(
        "Wahlen in Berlin am 21. Oktober 2001. Abgeordnetenhaus, "
        "Bezirksverordnetenversammlungen. Endgültiges Ergebnis"
    ),
    sha256="d3ece28947283b1779d335b0786be9dfcd1b1b0fe56755bf84fb909c743ff322",
    terms=TERMS_2001,
    is_kept=False,
)
REPORT_2006 = Report(
    day=date(2006, 9, 17),
    file="landeswahlleiterbericht_ah06.pdf",
    publisher=LANDESAMT,
    title=(
        "Wahlen in Berlin am 17. September 2006. Abgeordnetenhaus, "
        "Bezirksverordnetenversammlungen. Endgültiges Ergebnis (geänderte Fassung vom 14.04.2020)"
    ),
    sha256="9e8d6a7d59947b7f934f3ce6299a770f5bd35c349ffb0e1940a93b5bdee4f74f",
    terms=TERMS_2001,
    is_kept=False,
)
REPORT_2011 = Report(
    day=date(2011, 9, 18),
    file="sb_b7-2-3-j05-11_be.pdf",
    publisher=AMT,
    title=(
        "Wahlen in Berlin am 18. September 2011. Bericht der Landeswahlleiterin, zugleich "
        "Statistischer Bericht B VII 2-3, 5j/11. Endgültiges Ergebnis "
        "(geänderte Fassung vom 07.04.2020)"
    ),
    sha256="d919dd276e8b1bdc1b493169f101f38183b8574947e1c91410ec5a4ec8bb19d8",
    terms="Auszugsweise Vervielfältigung und Verbreitung mit Quellenangabe gestattet.",
    is_kept=False,
)
REPORT_2016 = Report(
    day=date(2016, 9, 18),
    file="sb_b07-02-03_2016j05_be-1.pdf",
    publisher=AMT,
    title=(
        "Wahlen in Berlin am 18. September 2016. Bericht der Landeswahlleiterin, zugleich "
        "Statistischer Bericht B VII 2-3, 5j/16. Endgültiges Ergebnis"
    ),
    sha256="9b778bb3c55810c668127d62dce514ad9474721c61c96e82fb317e988a0bd0cf",
    terms=TERMS_CC,
    is_kept=True,
)
REPORT_2021 = Report(
    day=date(2021, 9, 26),
    file="sb_b07-02-03_2021j05_be_ah_bvv-2.pdf",
    publisher=AMT,
    title=(
        "Wahlen in Berlin am 26. September 2021. Bericht der Landeswahlleiterin, zugleich "
        "Statistischer Bericht B VII 2-3, 5j/21. Endgültiges Ergebnis "
        "(geänderte Fassung vom 28.04.2022)"
    ),
    sha256="f95170ef113bf2e109450208700378d49b30bf456154be702aa9c1e442e0efa9",
    terms=TERMS_CC,
    is_kept=True,
)
REPORT_2023 = Report(
    day=date(2023, 2, 12),
    file="sb_b07-02-03_2023j05_be_79a.pdf",
    publisher=AMT,
    title=(
        "Wahlen in Berlin 2023. Wiederholungswahl am 12. Februar 2023. Bericht des "
        "Landeswahlleiters, zugleich Statistischer Bericht B VII 2-3, 5j/23. Endgültiges "
        "Ergebnis (geänderte Fassung vom 01.06.2023)"
    ),
    sha256="d30343d2e7dfb4c4b12d5fe356c5b66ebbbd4c41f70c51e3c6fc66231615b335",
    terms=TERMS_CC,
    is_kept=True,
)

RELEASES = (
    Release(
        day=date(1990, 12, 2),
        report=REPORT_1990,
        seats={"SPD": 76, "CDU": 101, "GRÜNE": 23, "PDS": 23, "FDP": 18},
        size_chamber=241,
        seats_table=REPORT_2023,
        seats_page=106,
        seats_note=(
            "Tab. 1.2 of the report on 1990 (page 12) splits them: 200 seats from the\n"
            "Zweitstimmen (SPD 63, CDU 84, PDS 19, GAL 10, B 90 9, FDP 15), Überhang SPD 13\n"
            "and CDU 4, with 120 Direktmandate in all (SPD 37, CDU 71, PDS 12),\n"
            "Ausgleichsmandate CDU 13, PDS 4, GAL 2, B 90 2, FDP 3. The 23 seats of GRÜNE are\n"
            "12 of GAL (Grüne/AL) and 11 of B 90 (Bündnis 90/Grüne/UFV), two lists in the tally."
        ),
        file="DL_BE_AH1990.xlsx",
        url=f"{DOWNLOADS}/76fda02de8ccb9ca/691826c8aa39/DL_BE_AH1990.xlsx",
        retrieved=RETRIEVED,
        sha256="b8b7c1b67d095f434a25ae98d24da0fddcb72594b04321c16244907a9ded6f92",
        published=land_totals(
            eligible=2524553,
            voters=2040709,
            invalid={"zweitstimme": 18364},
            votes={
                "zweitstimme": {
                    "cdu": 815382,
                    "spd": 614075,
                    "pds": 184820,
                    "gruene-al": 100839,
                    "buendnis-90-gruene": 87891,
                    "fdp": 143080,
                    "rep": 62041,
                    "oedp": 5160,
                    "dsu": 4539,
                    "ddd": 1371,
                }
            },
        ),
        published_source=describe_source(
            "landeswahlleiter_ah_bvv_4j-95_bea.pdf, Tab. 1.1.1, and "
            "landeswahlleiter_bt_1990_bea.pdf, Tab. 1.2 and 3.2.1"
        ),
        sheets={"zweitstimme": "Zweitstimme"},
        district_lists=("spd", "cdu", "fdp"),
        district_lists_source=f"{REPORTS}/landeswahlleiter_bt_1990_bea.pdf, page 52",
    ),
    Release(
        day=date(1995, 10, 22),
        report=REPORT_1995,
        seats={"SPD": 55, "CDU": 87, "GRÜNE": 30, "PDS": 34},
        size_chamber=206,
        seats_table=REPORT_2023,
        seats_page=106,
        file="DL_BE_AB1995.xlsx",
        url=f"{DOWNLOADS}/c863dafb3cdb1d3d/1b1c0437df75/DL_BE_AB1995.xlsx",
        retrieved=RETRIEVED,
        sha256="6de4726021576ac7df38af89f767d8eb8f405d77e8e97d7a413b80346a77772f",
        published=land_totals(
            eligible=2479735,
            voters=1700000,
            invalid={"erststimme": 33323, "zweitstimme": 24683},
            votes={
                "erststimme": {
                    "cdu": 633196,
                    "spd": 433729,
                    "pds": 250853,
                    "gruene": 215667,
                    "rep": 47848,
                    "fdp": 29880,
                },
                "zweitstimme": {
                    "cdu": 625005,
                    "spd": 393245,
                    "pds": 244196,
                    "gruene": 219990,
                    "rep": 45462,
                    "fdp": 42391,
                    "graue": 28356,
                },
            },
        ),
        published_source=describe_source(
            "landeswahlleiter_ah_bvv_4j-95_bea.pdf, Tab. 1.1.1 and 1.4, and "
            "landeswahlleiterbericht_ah1999.pdf, Tab. 1.3"
        ),
        sheets=TWO_SHEETS,
        district_lists=("cdu", "spd"),
        district_lists_source=f"{REPORTS}/landeswahlleiter_ah_bvv_4j-95_bea.pdf, pages 62 to 64",
    ),
    Release(
        day=date(1999, 10, 10),
        report=REPORT_1999,
        seats={"SPD": 42, "CDU": 76, "GRÜNE": 18, "PDS": 33},
        size_chamber=169,
        seats_table=REPORT_2023,
        seats_page=106,
        file="DL_BE_AB1999.xlsx",
        url=f"{DOWNLOADS}/df9a67896a79bebc/f62e32379f1e/DL_BE_AB1999.xlsx",
        retrieved=RETRIEVED,
        sha256="484b1bb4c431d30fc852562f9845ccf32ce4257e6cd1ce947ef1cfc6b1468ade",
        published=land_totals(
            eligible=2414493,
            voters=1582407,
            invalid={"erststimme": 27470, "zweitstimme": 17646},
            votes={
                "erststimme": {
                    "cdu": 662482,
                    "spd": 386586,
                    "pds": 287558,
                    "gruene": 139930,
                    "fdp": 28566,
                },
                "zweitstimme": {
                    "cdu": 637311,
                    "spd": 349731,
                    "pds": 276869,
                    "gruene": 155322,
                    "rep": 41814,
                    "fdp": 34280,
                },
            },
        ),
        published_source=describe_source("landeswahlleiterbericht_ah1999.pdf, Tab. 1.3"),
        sheets=TWO_SHEETS,
        district_lists=("cdu", "spd", "pds"),
        district_lists_source=f"{REPORTS}/landeswahlleiterbericht_ah1999.pdf, pages 113 and 114",
    ),
    Release(
        day=date(2001, 10, 21),
        report=REPORT_2001,
        seats={"SPD": 44, "CDU": 35, "GRÜNE": 14, "PDS": 33, "FDP": 15},
        size_chamber=141,
        seats_table=REPORT_2023,
        seats_page=106,
        file="DL_BE_AB2001.xlsx",
        url=f"{DOWNLOADS}/908b142cb62c39f7/c0729b1457ec/DL_BE_AB2001.xlsx",
        retrieved=RETRIEVED,
        sha256="b2fd39a2942740eb090a515e8c7cb5b0fc38220eab95f39ec0e33d007be4ea39",
        published=land_totals(
            eligible=2417574,
            voters=1645673,
            invalid={"erststimme": 32630, "zweitstimme": 21359},
            votes={
                "erststimme": {
                    "spd": 547345,
                    "cdu": 435135,
                    "pds": 327528,
                    "fdp": 143364,
                    "gruene": 137626,
                },
                "zweitstimme": {
                    "spd": 481772,
                    "cdu": 385692,
                    "pds": 366292,
                    "fdp": 160953,
                    "gruene": 148066,
                    "graue": 22093,
                },
            },
        ),
        published_source=describe_source("landeswahlleiterbericht_ah2001.pdf, Tab. 1.3"),
        sheets=TWO_SHEETS,
        district_lists=("cdu", "spd", "fdp"),
        district_lists_source=f"{REPORTS}/landeswahlleiterbericht_ah2001.pdf, page 97",
    ),
    Release(
        day=date(2006, 9, 17),
        report=REPORT_2006,
        seats={"SPD": 53, "CDU": 37, "GRÜNE": 23, "DIE LINKE": 23, "FDP": 13},
        size_chamber=149,
        seats_table=REPORT_2023,
        seats_page=106,
        file="DL_BE_AB2006.xlsx",
        url=f"{DOWNLOADS}/f0eff065eb995701/7b6b51288e80/DL_BE_AB2006.xlsx",
        retrieved=RETRIEVED,
        sha256="ed6e681fd3178c2db48932dd951d81c244a3b8d3e377839821de6c266827a80a",
        published=land_totals(
            eligible=2425480,
            voters=1407754,
            invalid={"erststimme": 41988, "zweitstimme": 28241},
            votes={
                "erststimme": {
                    "spd": 466001,
                    "cdu": 339143,
                    "linkspartei-pds": 195501,
                    "gruene": 176153,
                    "fdp": 97235,
                    "wasg": 52086,
                },
                "zweitstimme": {
                    "spd": 424054,
                    "cdu": 294026,
                    "linkspartei-pds": 185185,
                    "gruene": 180865,
                    "fdp": 104584,
                    "graue": 52884,
                    "wasg": 40504,
                    "npd": 35229,
                },
            },
        ),
        published_source=describe_source("landeswahlleiterbericht_ah06.pdf, Tab. 1.3"),
        sheets=TWO_SHEETS,
        district_lists=("spd", "cdu", "fdp"),
        district_lists_source=f"{REPORTS}/landeswahlleiterbericht_ah06.pdf, page 100",
    ),
    Release(
        day=date(2011, 9, 18),
        report=REPORT_2011,
        seats={"SPD": 47, "CDU": 39, "GRÜNE": 29, "DIE LINKE": 19, "PIRATEN": 15},
        size_chamber=149,
        seats_table=REPORT_2023,
        seats_page=106,
        file="DL_BE_AB2011.xlsx",
        url=f"{DOWNLOADS}/d9502c352fcd146a/fbe7434dddd2/DL_BE_AB2011.xlsx",
        retrieved=RETRIEVED,
        sha256="a2622196e1c79fa224e294cc686cd2e5d10bf5e967c1d71ab4b94dce5fab2818",
        published=land_totals(
            eligible=2469716,
            voters=1487487,
            invalid={"erststimme": 31515, "zweitstimme": 23992},
            votes={
                "erststimme": {
                    "spd": 453768,
                    "cdu": 371201,
                    "gruene": 266511,
                    "linke": 183452,
                    "piraten": 73333,
                },
                "zweitstimme": {
                    "spd": 413332,
                    "cdu": 341158,
                    "gruene": 257063,
                    "linke": 171050,
                    "piraten": 130105,
                    "npd": 31241,
                    "fdp": 26943,
                },
            },
        ),
        published_source=describe_source("sb_b7-2-3-j05-11_be.pdf, Tab. 1.2"),
        sheets=TWO_SHEETS,
        district_lists=("spd", "cdu", "fdp", "appd", "bergpartei", "familie", "unabhaengige"),
        district_lists_source=f"{REPORTS}/sb_b7-2-3-j05-11_be.pdf, pages 162 and 163",
    ),
    Release(
        day=date(2016, 9, 18),
        report=REPORT_2016,
        seats={"SPD": 38, "CDU": 31, "GRÜNE": 27, "DIE LINKE": 27, "FDP": 12, "AfD": 25},
        size_chamber=160,
        seats_table=REPORT_2023,
        seats_page=106,
        file="DL_BE_EE_WB_AH2016.xlsx",
        url=f"{DOWNLOADS}/9a30c44fd09550bd/08c09bad46f6/DL_BE_EE_WB_AH2016.xlsx",
        retrieved=RETRIEVED,
        sha256="6fd49a04ae06b736c3cefca4f3a13c2d1c3de6ae95e3324a1f1364920dfdad07",
        published=land_totals(
            eligible=2485379,
            voters=1662476,
            invalid={"erststimme": 27968, "zweitstimme": 25694},
            votes={
                "erststimme": {
                    "spd": 404350,
                    "cdu": 323354,
                    "linke": 251736,
                    "gruene": 257046,
                    "afd": 230331,
                    "fdp": 90719,
                },
                "zweitstimme": {
                    "spd": 352430,
                    "cdu": 287997,
                    "linke": 255701,
                    "gruene": 248324,
                    "afd": 231492,
                    "fdp": 109500,
                },
            },
        ),
        published_source=describe_source("sb_b07-02-03_2016j05_be-1.pdf, Tab. 1"),
        sheets=TWO_SHEETS,
        district_lists=("spd", "cdu", "fdp", "oedp", "bergpartei", "violetten", "menschliche-welt"),
        district_lists_source=f"{REPORTS}/sb_b07-02-03_2016j05_be-1.pdf, pages A_4 and A_5",
    ),
    Release(
        day=date(2021, 9, 26),
        report=REPORT_2021,
        seats={"SPD": 36, "CDU": 30, "GRÜNE": 32, "DIE LINKE": 24, "FDP": 12, "AfD": 13},
        size_chamber=147,
        seats_table=REPORT_2021,
        seats_page=107,
        file="DL_BE_AGHBVV2021.xlsx",
        url=f"{DOWNLOADS}/641b9780548f801f/c1f241717b0f/DL_BE_AGHBVV2021.xlsx",
        retrieved=RETRIEVED,
        sha256="16eee806248a30cd59b75f42cb347a4180ecde244a643d9c26680b51f5c00ec1",
        published=land_totals(
            eligible=2447600,
            voters=1844278,
            invalid={"erststimme": 25974, "zweitstimme": 17865},
            votes={
                "erststimme": {
                    "spd": 422754,
                    "gruene": 361636,
                    "cdu": 355696,
                    "linke": 252470,
                    "afd": 146091,
                    "fdp": 119226,
                },
                "zweitstimme": {
                    "spd": 390329,
                    "gruene": 343871,
                    "cdu": 328587,
                    "linke": 256063,
                    "afd": 145712,
                    "fdp": 130201,
                },
            },
        ),
        published_source=describe_source("sb_b07-02-03_2021j05_be_ah_bvv-2.pdf, Tab. 1"),
        sheets=TWO_SHEETS_2021,
        einzelbewerber=(
            "Buhl",
            "Bunte",
            "Elmenthaler",
            "Hinz",
            "Kirschtowski",
            "Pape",
            "Sah",
            "Snelinski",
            "Wadehn",
            "Weimer",
            "Witte",
            "Worbs",
        ),
        candidacies="AGH_Kandidaturen",
    ),
    Release(
        day=date(2023, 2, 12),
        report=REPORT_2023,
        seats={"SPD": 34, "CDU": 52, "GRÜNE": 34, "DIE LINKE": 22, "AfD": 17},
        size_chamber=159,
        seats_table=REPORT_2023,
        seats_page=106,
        file="DL_BE_AGHBVV2023.xlsx",
        url=f"{DOWNLOADS}/c6fffa8361dd1404/a8cc1bc593d9/DL_BE_AGHBVV2023.xlsx",
        retrieved=RETRIEVED,
        sha256="66cef4c0180b42a8de7ba683579545bd989b51b597c274a6d3a481002ddc2caa",
        published=land_totals(
            eligible=2431776,
            voters=1529558,
            invalid={"erststimme": 13409, "zweitstimme": 11039},
            votes={
                "erststimme": {
                    "cdu": 449990,
                    "spd": 301851,
                    "gruene": 290026,
                    "linke": 186473,
                    "afd": 136426,
                    "fdp": 58381,
                },
                "zweitstimme": {
                    "cdu": 428228,
                    "spd": 279017,
                    "gruene": 278964,
                    "linke": 185119,
                    "afd": 137871,
                    "fdp": 70416,
                },
            },
        ),
        published_source=describe_source("sb_b07-02-03_2023j05_be_79a.pdf, Tab. 1"),
        sheets=TWO_SHEETS_2021,
        candidacies="AGH_Kandidaturen",
    ),
)

if __name__ == "__main__":
    years = {int(year) for year in sys.argv[2:]}
    for chosen in RELEASES:
        if not years or chosen.day.year in years:
            make(chosen, Path(sys.argv[1]), Path(__file__).resolve().parents[3])
