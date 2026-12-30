"""Elections to the Deutscher Bundestag: the published tables per Wahlkreis as bundles.

Run it with ``uv run python makers/de/bund/bundestag.py <folder>``, where the folder holds
the two files of the Bundeswahlleiterin as downloaded:

- ``btw_kerg.zip``, the final result of every election since 1949 per Wahlkreis, one table
  per election. A table is the bundle of that election.
- ``btw_ab49_datenbank_ergebnisse.csv``, eligible persons, voters, votes and seats of every
  election per Land. It is used to check each bundle and is kept as the published result.

What the bundle says about a table:

- A Wahlkreis is a unit ``de.bund.wk.<number>``. It lies in its Land, ``de.<land>``, and the
  Länder in ``de.bund`` (hierarchy ``electoral``). The numbers start anew with every new
  set of Wahlkreise, so a unit id means a Wahlkreis only together with the election.
- The Länder are those of the table. For 1949 the publisher already gives the south-west as
  one Land, and until 1987 the table is the Bundesgebiet without Berlin. The three Länder
  the south-west was in 1949 are a second hierarchy of that bundle, ``laender_1949``.
- In 1949 a voter had one vote, the section ``stimme``. From 1953 there are ``erststimme``
  and ``zweitstimme``.
- A party is an option. Which party a column is follows from the second file: the column and
  a line of that file have the same votes in every Land, and the line names the party. A
  party keeps the name it stood under in that election.
- The votes for candidates of no party and of groups of voters are published as one sum per
  Wahlkreis. They are the option ``andere-kreiswahlvorschlaege``, which has no party.
- Votes are not published by the way they were cast, so no row has a channel.
- For 2013, 2017 and 2021 the seats were first divided among the Länder by their German
  population. It is a count of its own kind, ``population``, at each Land, taken from the
  seat calculation of the Bundeswahlleiter, which is kept in ``official``. The numbers are
  in ``population.csv`` beside this file, read from the text of those files.

The tables until 2002 write ``0`` both for no votes and for a party that did not stand, so a
row of votes is written only for a count above 0. From 2005 an empty cell says that the
party did not stand, and every count that is given is written.

The parties are added to ``parties/de/de.bund.json``, and the names of the Länder and the
Wahlkreise are written to ``places/de/de.bund.json``.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import shutil
import sys
import unicodedata
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from wahlwerk.errors import InputError
from wahlwerk.io import Bundle, get_folder, read_bundle, write_bundle
from wahlwerk.model import Hierarchy, ListsPerUnit, Tally, TallyRow

BODY = "de.bund.bundestag"
TOP = "de.bund"
ARCHIVE, OVERVIEW = "btw_kerg.zip", "btw_ab49_datenbank_ergebnisse.csv"
ADDRESS = "https://www.bundeswahlleiterin.de/dam/jcr"
URLS = {
    ARCHIVE: f"{ADDRESS}/ce2d2b6a-f211-4355-8eea-355c98cd4e47/{ARCHIVE}",
    OVERVIEW: f"{ADDRESS}/24d8e745-920d-431a-893a-12805bc7ef40/{OVERVIEW}",
}
SHA256 = {
    ARCHIVE: "02e7077f9358c9ef408741ee5d17123a43c28ea766b26a7ab338c08fcaeb7512",
    OVERVIEW: "9efffc24b559679ade291d8da63462e5523b43ac62064e759737c3ae01418484",
    "20131009_erl_sitzzuteilung.pdf": (
        "6dcd208f7fef7d5377fb236e942501261ff674f55a62ef0aa615678083f6106a"
    ),
    "btw17_sitzberechnung.pdf": "763faba31a5dfb12c423c3be11fcda909c60a045eafcaf6b37fb09d4547fe979",
    "btw21_sitzberechnung.pdf": "be2562538168c548b33bd6c946245184eee766d0e0e4357ab5a9cb28c5a6f280",
    "w-btw21_sitzberechnung.pdf": (
        "f94aa05af6a1ca52347eae5c5d8da7449466934f1243ede6d4eb9fe9e55a107b"
    ),
}
RETRIEVED = date(2026, 12, 30)
PUBLISHER = "Die Bundeswahlleiterin"
IMPRINT = "https://www.bundeswahlleiterin.de/info/impressum.html"
LICENCE_URL = "https://www.govdata.de/dl-de/by-2-0"
OTHERS = "andere-kreiswahlvorschlaege"
SECTION_1949 = "stimme"
SECTIONS = {"Erststimmen": "erststimme", "Zweitstimmen": "zweitstimme"}

# the Länder by the letters of the tables until 1994 and by the key of the tables from 2005
LAENDER = {
    "SH": (1, "Schleswig-Holstein"),
    "HH": (2, "Hamburg"),
    "NI": (3, "Niedersachsen"),
    "HB": (4, "Bremen"),
    "NW": (5, "Nordrhein-Westfalen"),
    "HE": (6, "Hessen"),
    "RP": (7, "Rheinland-Pfalz"),
    "BW": (8, "Baden-Württemberg"),
    "BY": (9, "Bayern"),
    "SL": (10, "Saarland"),
    "BE": (11, "Berlin"),
    "BB": (12, "Brandenburg"),
    "MV": (13, "Mecklenburg-Vorpommern"),
    "SN": (14, "Sachsen"),
    "ST": (15, "Sachsen-Anhalt"),
    "TH": (16, "Thüringen"),
}
LAND_BY_KEY = {key: f"de.{letters.lower()}" for letters, (key, _) in LAENDER.items()}
LAND_BY_NAME = {name: f"de.{letters.lower()}" for letters, (_, name) in LAENDER.items()}
LAND_NAMES = {unit: name for name, unit in LAND_BY_NAME.items()}

MONTHS = (
    "Januar Februar März April Mai Juni Juli August September Oktober November Dezember"
).split()

# the first four quantities of a table, under the names the tables give them
QUANTITIES = {
    "Wahlberechtigte": "eligible",
    "Wähler": "voters",
    "Wählende": "voters",
    "Ungültige": "invalid",
    "Ungültige Stimmen": "invalid",
    "Gültige": "valid",
    "Gültige Stimmen": "valid",
}
# the lines of the second file that are no party, and the one for candidates of no party
OVERVIEW_QUANTITIES = {
    "Wahlberechtigte": "eligible",
    "Wählende": "voters",
    "ungültige Stimmen": "invalid",
    "gültige Stimmen/Sitze insgesamt": "valid",
}
OVERVIEW_OTHERS = ("Andere KWV",)

# Names of the second file whose slug in the archive is not the name in lower case.
SLUGS = {
    "GRÜNE": "gruene",
    "Die Linke": "linke",
    "DIE LINKE": "linke",
    "Die Linke.": "linkspartei-pds",
    "F.D.P.": "fdp",
    "FREIE WÄHLER": "fw",
    "Die Tierschutzpartei": "tierschutzpartei",
    "ödp": "oedp",
    "ÖDP": "oedp",
    "BüSo": "bueso",
    "Die PARTEI": "partei",
    "DIE VIOLETTEN": "violetten",
    "Die Violetten": "violetten",
    "DIE FRAUEN": "frauen",
    "Familie": "familie",
    "Volksabstimmung": "ab-jetzt",
    "HUMANWIRTSCHAFTSPARTEI": "humanwirtschaft",
    "Die Humanisten": "pdh",
    "Team Todenhöfer": "team-todenhoefer",
    "B": "bergpartei",
    "B*": "bergpartei",
    "BÜNDNIS21": "buendnis21",
    "du.": "urbane",
    "Unabhängige": "unabhaengige",
    "UNABHÄNGIGE": "unabhaengige",
    "MIETERPARTEI": "mieterpartei",
    "KPD (Ost)": "kpd-1990",
    "BFB – Die Offensive": "bfb",
    "Wir Bürger": "lkr",
    "III. Weg": "iii-weg",
    "V-Partei³": "v-partei3",
    "KlimalisteBW": "klimaliste-bw",
    "sonstige": "die-sonstigen",
    # two parties each, by the table of names of the publisher (PARTY_TABLE)
    "DIE GRAUEN": "graue",
    "FRAUEN": "frauenpartei",
}
# Four parties stood as KPD. The second file tells them apart by its remark.
SLUGS_BY_REMARK = {
    ("KPD", "aufgelöst 1956"): "kpd",
    ("KPD", "gegründet 1970"): "kpd-1970",
    ("KPD", "Marxisisten-Leninisten"): "kpd-ml",
    ("KPD (Ost)", "gegründet 1990"): "kpd-1990",
}
PARTY_TABLE = (
    "Ergebnisse früherer Bundestagswahlen, Anhang: Erläuterungen der in den Tabellen "
    "aufgeführten Kurzbezeichnungen der Parteien, pp. 144-147, "
    f"{ADDRESS}/397735e3-0585-46f6-a0b5-2c60c5b83de6/btw_ab49_gesamt.pdf"
)


# In 1990 the 5 % were asked for in one of two parts of the country. The eastern part is the
# five Länder that joined in 1990 and the Wahlkreise of Berlin that the table names after
# Bezirke of the eastern half of the city (257 to 261); the others are named after Bezirke
# of the western half.
DAY_TWO_AREAS = date(1990, 12, 2)
AREAS = {"west": f"{TOP}.west", "ost": f"{TOP}.ost"}
LAENDER_OST = ("de.bb", "de.mv", "de.sn", "de.st", "de.th")
BERLIN_OST = range(257, 262)

SEATS = "seats.csv"  # the seats per Land of the second file, written by the maker

# In 1949 the south-west was three Länder, and the law divided the seats in each of them. The
# table gives them as one Land and numbers their Wahlkreise as in 1953. Which Wahlkreis lay
# in which Land: Statistisches Amt des Vereinigten Wirtschaftsgebietes, Statistische Berichte
# VIII/5/1 of 1 August 1949, Anlage 1 (20, 7 and 6 Wahlkreise), and for the numbers of 1953
# Statistisches Landesamt Baden-Württemberg, Statistik von Baden-Württemberg, Band 10, Die
# Wahl zum ersten Bundestag am 14. August 1949, Stuttgart 1953, pp. II-III. Both are scans.
DAY_LAENDER_1949 = date(1949, 8, 14)
TREE_1949 = "laender_1949"
LAENDER_1949 = {
    "de.wb": ("Württemberg-Baden", range(163, 183)),
    "de.bd": ("Baden", range(183, 190)),
    "de.wh": ("Württemberg-Hohenzollern", range(190, 196)),
}
VOLUME_1949 = (
    "Statistisches Landesamt Baden-Württemberg, Statistik von Baden-Württemberg, Band 10, "
    "Die Wahl zum ersten Bundestag am 14. August 1949, Stuttgart 1953, "
    "https://www.statistischebibliothek.de/mir/servlets/MCRFileNodeServlet/"
    "BWHeft_derivate_00023468/010_2611_49001.pdf, retrieved 2026-12-31, SHA-256 "
    "5797b07d8edaa2d096d47bac00ee0377b5ab602e5ce04bab0275441c011281b6"
)
# The one sum of a Wahlkreis for all candidates of no party hides who led where two of them
# stood. Where that decides the seat, the sum is written as the counts of the two. Göppingen
# 1949: the sum of 35 034 leads, the CDU with 27 503 won (VOLUME_1949, p. 2, footnote 3, read
# on the page image).
SPLIT = {
    (date(1949, 8, 14), 169): (
        ("freie-waehlergruppe-notgemeinschaft", 20508),
        ("freie-waehlergruppe-dr-harzendorf", 14526),
    )
}
SPLIT_NAMES = {
    "freie-waehlergruppe-notgemeinschaft": "Freie Wählergruppe Notgemeinschaft",
    "freie-waehlergruppe-dr-harzendorf": "Freie Wählergruppe Dr. Harzendorf",
}


@dataclass(frozen=True)
class Calculation:
    """The seat calculation of the Bundeswahlleiter for one election, as a file."""

    file: str
    address: str
    title: str
    counted_on: date  # the day the German population of the Länder is of
    population: int  # the printed sum for the whole country


# The German population of each Land is in POPULATION, read from the text of these files.
CALCULATIONS = {
    date(2013, 9, 22): Calculation(
        "20131009_erl_sitzzuteilung.pdf",
        f"{ADDRESS}/d9a0da9b-f5d1-4043-8452-bf72ed9e86b2/20131009_erl_sitzzuteilung.pdf",
        "Aktuelle Mitteilung des Bundeswahlleiters vom 09.10.2013, Erläuterung des neuen "
        "Verfahrens der Umrechnung von Wählerstimmen in Bundestagssitze",
        date(2012, 12, 31),
        74324165,
    ),
    date(2017, 9, 24): Calculation(
        "btw17_sitzberechnung.pdf",
        f"{ADDRESS}/dd81856b-7711-4d9f-98dd-91631ddbc37f/btw17_sitzberechnung.pdf",
        "Der Bundeswahlleiter, Endgültige Sitzberechnung und Verteilung der Mandate bei der "
        "Bundestagswahl 2017",
        date(2016, 6, 30),
        73377332,
    ),
    date(2021, 9, 26): Calculation(
        "btw21_sitzberechnung.pdf",
        f"{ADDRESS}/bf33c285-ee92-455a-a9c3-8d4e3a1ee4b4/btw21_sitzberechnung.pdf",
        "Der Bundeswahlleiter, Endgültige Sitzberechnung und Verteilung der Mandate "
        "(Bundestagswahl 2021)",
        date(2021, 5, 31),
        72463198,
    ),
    date(2024, 2, 11): Calculation(
        "w-btw21_sitzberechnung.pdf",
        f"{ADDRESS}/7e8265c5-5c5e-458f-9700-8a05858091aa/w-btw21_sitzberechnung.pdf",
        "Die Bundeswahlleiterin, Endgültige Sitzberechnung und Verteilung der Mandate "
        "(Bundestagswahl 2021 after the repeat of 11 February 2024)",
        date(2021, 5, 31),
        72463198,
    ),
}
POPULATION = "population.csv"

# Where it is on record that a party stands with a list in each Land and with none for the whole.
LISTS_SOURCE = (
    f"{OVERVIEW}, the seats 'Landesliste' of each Land: every seat that is not won in a "
    "Wahlkreis comes from the list of a Land. Named here is every party with a vote that "
    "is counted for the lists."
)


@dataclass(frozen=True)
class Release:
    """One table of the archive and the election it is the result of."""

    day: date
    member: str  # the file in the archive
    year: str = ""  # the year the second file lists the result under; empty if it does not
    seats_year: str = ""  # the year the second file lists the seats per Land under instead
    seats_file: str = ""  # the file beside the maker with the seats per Land instead
    parties_of: str = ""  # the table with the same columns that names the parties instead
    note: str = ""  # what the bundle should say about itself


@dataclass(frozen=True)
class Line:
    """One line of a table: a Wahlkreis, a Land or the whole."""

    level: str  # wahlkreis, land or bund
    number: int
    name: str
    land: str | None  # the unit of the Land the line is or lies in; None for the whole
    counts: dict[tuple[str, str | None], int | None]  # (quantity or party, section) -> count


@dataclass(frozen=True)
class Table:
    """One table of the archive, read but not yet checked."""

    title: str
    copyright: str  # the line of the publisher, empty if the table has none
    states_licence: bool  # whether the table itself names the Datenlizenz
    sections: tuple[str, ...]
    parties: tuple[str, ...]  # the names of the columns of options, in their order
    lines: tuple[Line, ...]
    says_who_stood: bool  # whether an empty cell tells "did not stand" from no votes


@dataclass(frozen=True)
class Entry:
    """One line of the second file: a party in one election."""

    name: str
    remark: str
    votes: dict[tuple[str, str], int]  # (unit, Erststimmen or Zweitstimmen) -> count
    seats: dict[tuple[str, str, str], int] = field(default_factory=dict)  # unit, kind, how won


def slug(text: str) -> str:
    """Lower case, umlauts written out, words joined by hyphens."""
    for umlaut, plain in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(umlaut, plain).replace(umlaut.upper(), plain)
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def get_count(cell: str, where: str) -> int | None:
    """The whole number in a cell, or None for an empty one."""
    cell = cell.strip()
    if not cell:
        return None
    if not (cell.isascii() and cell.isdigit()):
        raise InputError(f"{where}: {cell!r} is not a count")
    return int(cell)


def read_table(data: bytes, where: str) -> Table:
    """Read one table of the archive, in either of its two layouts.

    Until 2002 a table has the columns ``Nr., Name, Land``, then one column per quantity
    and section. From 2005 it has ``Nr, Gebiet, gehört zu``, then four columns per quantity:
    first and second votes, each for this election and the one before.

    Raises
    ------
    InputError
        If the heading is not one of the two layouts, or a cell that should hold a count
        does not.
    """
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:  # the tables until 2013
        text = data.decode("cp1252")
    rows = list(csv.reader(io.StringIO(text), delimiter=";"))
    heads = [i for i, row in enumerate(rows) if row and row[0] in ("Wahlkreis", "Nr")]
    if not heads:
        raise InputError(f"{where}: no heading that starts with 'Wahlkreis' or 'Nr'")
    head = heads[0]
    notes = [row[0].lstrip("# ").strip() for row in rows[:head] if row and row[0].strip("# ")]
    rights = [note for note in notes if note.startswith("(c)")]
    licences = [note for note in notes if "Datenlizenz" in note]
    title = ": ".join(note for note in notes if note not in rights + licences)
    if rows[head][0] == "Wahlkreis":
        sections, parties, lines = _read_until_2002(rows[head:], where)
    else:
        sections, parties, lines = _read_from_2005(rows[head:], where)
    return Table(
        title=title,
        copyright=rights[0].replace("(c)", "©") if rights else "",
        states_licence=bool(licences),
        sections=sections,
        parties=parties,
        lines=tuple(lines),
        says_who_stood=rows[head][0] == "Nr",
    )


def _read_until_2002(
    rows: list[list[str]], where: str
) -> tuple[tuple[str, ...], tuple[str, ...], list[Line]]:
    """The sections, the parties and the lines of a table in the layout until 2002."""
    names, parts = rows[0], rows[1]
    if names[3:5] != ["Wahlberechtigte", "Wähler"]:
        raise InputError(f"{where}: columns 4 and 5 are {names[3:5]}")
    has_sections = any(parts[5:])
    columns: list[tuple[int, str, str | None]] = [(3, "eligible", None), (4, "voters", None)]
    for index in range(5, len(names)):
        if not names[index]:
            continue
        if has_sections and parts[index] not in SECTIONS:
            raise InputError(f"{where}: column {names[index]!r} names no section")
        section = SECTIONS[parts[index]] if has_sections else SECTION_1949
        columns.append((index, QUANTITIES.get(names[index], names[index]), section))
    lines: list[Line] = []
    # the Land of a Wahlkreis is given by letters or, in 1998 and 2002, by the number of
    # the line of the Land
    land_by_number: dict[str, str] = {}
    found = [row for row in rows[2:] if row and row[0].strip()]
    for row in found:
        number = int(row[0])
        if 900 < number < 999:
            land = f"de.{row[2].lower()}" if row[2] in LAENDER else LAND_BY_NAME.get(row[1])
            if land is None:
                raise InputError(f"{where}: line {number}: the Land {row[1]!r} is not known")
            land_by_number[row[0]] = land
    for row in found:
        number = int(row[0])
        here = f"{where}: line {number}"
        if number == 999:
            level, land = "bund", None
        elif number > 900:
            level, land = "land", land_by_number[row[0]]
        else:
            level = "wahlkreis"
            land = f"de.{row[2].lower()}" if row[2] in LAENDER else land_by_number.get(row[2])
            if land is None:
                raise InputError(f"{here}: the Land {row[2]!r} is not known")
        counts = {(name, section): get_count(row[i], here) for i, name, section in columns}
        lines.append(Line(level, number, row[1].strip(), land, counts))
    sections = tuple(SECTIONS.values()) if has_sections else (SECTION_1949,)
    parties = tuple(dict.fromkeys(name for _, name, _ in columns[2:] if name not in QUANTITY_KEYS))
    return sections, parties, lines


def _read_from_2005(
    rows: list[list[str]], where: str
) -> tuple[tuple[str, ...], tuple[str, ...], list[Line]]:
    """The sections, the parties and the lines of a table in the layout from 2005."""
    names, parts, periods = rows[0], rows[1], rows[2]
    if "Endgültig" not in periods:
        raise InputError(f"{where}: the third heading names no final result")
    first = periods.index("Endgültig")
    columns: list[tuple[int, str, str]] = []
    for base in range(first, len(names) - 3, 4):
        # four columns per quantity; the first and the third are of this election
        if parts[base] != "Erststimmen" or parts[base + 2] != "Zweitstimmen":
            raise InputError(f"{where}: column {base + 1} does not start a quantity")
        if periods[base] != "Endgültig" or periods[base + 2] != "Endgültig" or not names[base]:
            raise InputError(f"{where}: column {base + 1} is not a final result with a name")
        name = QUANTITIES.get(names[base], names[base])
        columns += [(base, name, "erststimme"), (base + 2, name, "zweitstimme")]
    lines: list[Line] = []
    for row in rows[3:]:
        if not row or not row[0].strip() or len(row) < first + 4:
            continue
        number = int(row[0])
        here = f"{where}: line {row[1]!r}"
        if row[2] == "99":
            key = number - 900 if number > 900 else number
            level, land = "land", LAND_BY_KEY[key]
            if LAND_NAMES[land] != row[1]:
                raise InputError(f"{here}: the Land with key {key} is {LAND_NAMES[land]}")
        elif not row[2]:
            level, land = "bund", None
            if number not in (99, 999):
                raise InputError(f"{here}: a line without a Land that is not the whole")
        else:
            level, land = "wahlkreis", LAND_BY_KEY[int(row[2])]
        counts: dict[tuple[str, str | None], int | None] = {}
        for index, name, section in columns:
            found = get_count(row[index], here)
            if name in ("eligible", "voters"):
                # one number for both votes; some tables leave the second one empty
                if found is not None and counts.setdefault((name, None), found) != found:
                    raise InputError(f"{here}: {name} differs between the two votes")
            else:
                counts[(name, section)] = found
        lines.append(Line(level, number, row[1].strip(), land, counts))
    parties = tuple(dict.fromkeys(name for _, name, _ in columns if name not in QUANTITY_KEYS))
    return tuple(SECTIONS.values()), parties, lines


QUANTITY_KEYS = frozenset(QUANTITIES.values())

# Where the publisher's own numbers do not add up, by table, Wahlkreis and section: how
# many more voters there are than invalid and valid votes together. The second file names
# these gaps in its remarks on the year.
GAPS: dict[tuple[str, int, str], int] = {
    ("btw1980_kerg.csv", 247, "zweitstimme"): 80,  # Sankt Wendel
    ("btw1983_kerg.csv", 247, "zweitstimme"): 1,  # Sankt Wendel
}


def check_table(table: Table, member: str) -> None:
    """Refuse a table whose numbers do not add up.

    In every line the votes of the options add up to the valid votes, and valid and invalid
    votes to the voters. Every Land is the sum of its Wahlkreise, and the whole the sum of
    the Länder.
    """
    for line in table.lines:
        here = f"{member}: {line.level} {line.number} {line.name}"
        for section in table.sections:
            options = sum(line.counts.get((party, section)) or 0 for party in table.parties)
            valid = line.counts[("valid", section)]
            invalid = line.counts[("invalid", section)]
            voters = line.counts[("voters", None)]
            if valid is None or invalid is None or voters is None:
                raise InputError(f"{here}: voters, valid or invalid votes are missing")
            if options != valid:
                raise InputError(f"{here}, {section}: the options add up to {options}, not {valid}")
            gap = GAPS.get((member, line.number, section), 0) if line.level == "wahlkreis" else None
            if gap is not None and voters - invalid - valid != gap:
                raise InputError(
                    f"{here}, {section}: {voters} voters, {invalid} invalid and {valid} valid votes"
                )
    keys = sorted({key for line in table.lines for key in line.counts}, key=str)
    for level, parts in (("land", "wahlkreis"), ("bund", "land")):
        for whole in (line for line in table.lines if line.level == level):
            inside = [
                line
                for line in table.lines
                if line.level == parts and (level == "bund" or line.land == whole.land)
            ]
            for key in keys:
                added = sum(line.counts.get(key) or 0 for line in inside)
                if added != (whole.counts.get(key) or 0):
                    raise InputError(
                        f"{member}: {whole.name}: {key} is {whole.counts.get(key)}, "
                        f"its {len(inside)} parts add up to {added}"
                    )
    numbers = Counter(line.number for line in table.lines if line.level == "wahlkreis")
    twice = sorted(number for number, times in numbers.items() if times > 1)
    if twice or sum(1 for line in table.lines if line.level == "bund") != 1:
        raise InputError(f"{member}: Wahlkreise {twice} stand twice, or the whole not once")


def read_overview(data: bytes, where: str) -> dict[str, list[Entry]]:
    """The lines of the second file, per year of the election.

    Each line is a quantity or a party in one election, with its votes in the whole and in
    every Land and, for a party, its seats.
    """
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"))
    head = next(i for i, row in enumerate(rows) if row and row[0] == "Merkmal/Partei")
    regions, parts, kinds = rows[head], rows[head + 1], rows[head + 2]
    units = {"Deutschland": TOP, **LAND_BY_NAME}
    entries: dict[str, list[Entry]] = {}
    for number, row in enumerate(rows[head + 3 :], start=head + 4):
        if len(row) < 4 or not row[1].strip():
            continue
        votes: dict[tuple[str, str], int] = {}
        seats: dict[tuple[str, str, str], int] = {}
        for index in range(3, len(row)):
            unit = units.get(regions[index].replace("\n", ""))
            cell = row[index].strip().replace(".", "")
            if unit is None or cell in ("", "–") or kinds[index] == "%":
                continue
            if not cell.isdigit():
                raise InputError(f"{where}, row {number}: {row[index]!r} is not a count")
            if kinds[index] == "Anzahl":
                votes[(unit, parts[index])] = int(cell)
            else:
                seats[(unit, parts[index], kinds[index])] = int(cell)
        remark = "" if row[2].strip() == "–" else row[2].strip()
        entries.setdefault(row[1].strip(), []).append(Entry(row[0].strip(), remark, votes, seats))
    return entries


def get_votes(table: Table, name: str) -> dict[tuple[str, str], int]:
    """The votes of a column in the whole and in every Land, keyed as the second file is.

    The one vote of 1949 stands in both columns of the second file.
    """
    votes: dict[tuple[str, str], int] = {}
    for line in table.lines:
        if line.level == "wahlkreis":
            continue
        for part, section in SECTIONS.items():
            if table.sections == (SECTION_1949,):
                section = SECTION_1949
            found = line.counts.get((name, None if name in ("eligible", "voters") else section))
            if found:
                votes[(line.land or TOP, part)] = found
    return votes


def match_parties(table: Table, entries: list[Entry], where: str) -> dict[str, Entry | None]:
    """For every column of options, the line of the second file with the same votes.

    A column is a party if one line has its votes in the whole and in every Land. The
    columns that are left are the candidates of no party and of groups of voters; together
    they have the votes of the lines the second file keeps for those. They get ``None``.

    Raises
    ------
    InputError
        If a quantity differs between the two files, a column fits two lines, the columns
        that are left do not add up to the lines for candidates of no party, or a party of
        the second file is in no column.
    """
    by_quantity = {
        OVERVIEW_QUANTITIES[entry.name]: entry
        for entry in entries
        if entry.name in OVERVIEW_QUANTITIES
    }
    for quantity in ("voters", "invalid", "valid", "eligible"):
        if quantity not in by_quantity:
            raise InputError(f"{where}: the second file has no line for {quantity}")
        if get_votes(table, quantity) != by_quantity[quantity].votes:
            raise InputError(f"{where}: {quantity} differs between the two files")
    candidates = [e for e in entries if e.name not in OVERVIEW_QUANTITIES and e.votes]
    matched: dict[str, Entry | None] = {}
    used: list[Entry] = []
    left: Counter[tuple[str, str]] = Counter()
    for name in table.parties:
        votes = get_votes(table, name)
        fitting = [e for e in candidates if e.votes == votes and e.name not in OVERVIEW_OTHERS]
        if len(fitting) > 1:
            raise InputError(f"{where}: column {name!r} fits {[e.name for e in fitting]}")
        matched[name] = fitting[0] if fitting else None
        if fitting:
            used.append(fitting[0])
        else:
            left.update(votes)
    others: Counter[tuple[str, str]] = Counter()
    for entry in candidates:
        if entry.name in OVERVIEW_OTHERS:
            others.update(entry.votes)
        elif entry not in used:
            raise InputError(f"{where}: the party {entry.name!r} of the second file has no column")
    if +left != +others:
        unmatched = [name for name, entry in matched.items() if entry is None]
        raise InputError(
            f"{where}: the columns {unmatched} do not add up to the candidates of no party"
        )
    return matched


def match_like(table: Table, like: Table, entries: list[Entry]) -> dict[str, Entry | None]:
    """Name the columns of ``table`` by those of ``like``, which the second file knows.

    The result of 2021 as it stood before the repeat in Berlin is not in the second file.
    Its table has the columns of the table after the repeat, in the same order. A column
    whose party has changed its name since carries the old one in brackets.

    Raises
    ------
    InputError
        If the two tables do not have the same columns.
    """
    matched = match_parties(like, entries, "the table after the repeat")
    if len(table.parties) != len(like.parties):
        raise InputError("the two tables of 2021 do not have the same number of columns")
    named: dict[str, Entry | None] = {}
    for ours, theirs in zip(table.parties, like.parties, strict=True):
        if ours != theirs and f"(2021: {ours})" not in theirs:
            raise InputError(f"the column {ours!r} of 2021 is {theirs!r} after the repeat")
        named[ours] = matched[theirs]
    return named


def get_slug(entry: Entry, year: int) -> str:
    """The slug of a party under the name it stood under in the election of ``year``."""
    if entry.name.startswith("KPD"):
        return SLUGS_BY_REMARK[(entry.name, entry.remark.split(";")[-1].strip())]
    name = get_name(entry, year)
    return SLUGS.get(name) or slug(name)


def get_name(entry: Entry, year: int) -> str:
    """The name a party stood under in the election of ``year``.

    The second file lists a party under its latest name and gives earlier ones in the
    remark, as ``Parteiname 1990-2002: PDS`` or ``Parteiname bis 1998: F.D.P.``.
    """
    pattern = r"Parteiname (?:von )?(bis )?(\d{4})(?:-(\d{4}))?: ([^;]+)"
    for until, first, last, name in re.findall(pattern, entry.remark):
        start, end = (0, int(first)) if until else (int(first), int(last or first))
        if start <= year <= end:
            return str(name).strip()
    return entry.name


def need_count(line: Line, quantity: str, section: str | None) -> int:
    """A count that every line has to give. Raises ``InputError`` if its cell is empty."""
    found = line.counts.get((quantity, section))
    if found is None:
        raise InputError(f"{line.level} {line.number} {line.name}: {quantity} is not given")
    return found


def read_population(day: date) -> dict[str, int]:
    """The German population of each Land that the seats of one election were divided by.

    Raises
    ------
    InputError
        If the Länder do not add up to the sum the seat calculation prints.
    """
    with (Path(__file__).parent / POPULATION).open(encoding="utf-8", newline="") as file:
        found = {
            row["unit"]: int(row["population"])
            for row in csv.DictReader(file)
            if row["day"] == day.isoformat()
        }
    if sum(found.values()) != CALCULATIONS[day].population:
        raise InputError(
            f"{POPULATION}, {day}: the Länder add up to {sum(found.values())}, "
            f"the seat calculation prints {CALCULATIONS[day].population}"
        )
    return found


def make_bundle(
    release: Release, table: Table, parties: dict[str, str | None], checksums: dict[str, str]
) -> Bundle:
    """The lines of the Wahlkreise as a bundle.

    Parameters
    ----------
    release : Release
        The election and its table.
    table : Table
        The table, checked.
    parties : dict of str to str or None
        For every column of options the slug of its party, None for the candidates of no
        party.
    checksums : dict of str to str
        The checksum of the archive (``ARCHIVE``) and of the table in it (``member``).
    """
    rows: list[TallyRow] = []
    options: dict[str, str | None] = {}
    units: dict[str, tuple[str, str | None]] = {TOP: ("bund", None)}
    # the vote that fills the lists is the last on the paper: the one vote of 1949, later the second
    with_lists: set[str] = set()
    areas: dict[str, tuple[str, str | None]] = {
        TOP: ("bund", None),
        **{area: ("wahlgebiet", TOP) for area in AREAS.values()},
    }
    # the Länder of 1949: the three of the south-west, and every other as in the table
    land_1949 = {number: land for land, (_, numbers) in LAENDER_1949.items() for number in numbers}
    laender: dict[str, tuple[str, str | None]] = {TOP: ("bund", None)}
    for line in table.lines:
        if line.level != "wahlkreis":
            continue
        if line.land is None:
            raise InputError(f"{release.member}: Wahlkreis {line.number} lies in no Land")
        unit = f"{TOP}.wk.{line.number:03d}"
        units[line.land] = ("land", TOP)
        units[unit] = ("wahlkreis", line.land)
        if release.day != DAY_LAENDER_1949:
            then_in = line.land
        else:
            then_in = land_1949[line.number] if line.number in land_1949 else line.land
            if (then_in != line.land) != (line.land == "de.bw"):
                raise InputError(f"{release.member}: Wahlkreis {line.number} is not in {then_in}")
        laender[then_in] = ("land", TOP)
        laender[unit] = ("wahlkreis", then_in)
        is_east = line.land in LAENDER_OST or (line.land == "de.be" and line.number in BERLIN_OST)
        areas[unit] = ("wahlkreis", AREAS["ost" if is_east else "west"])
        for kind in ("eligible", "voters"):
            rows.append(TallyRow(unit, kind, None, None, None, need_count(line, kind, None)))
        for section in table.sections:
            invalid = need_count(line, "invalid", section)
            rows.append(TallyRow(unit, "invalid", section, None, None, invalid))
            votes: Counter[str] = Counter()
            stood: set[str] = set()
            for name in table.parties:
                found = line.counts.get((name, section))
                # until 2002 a 0 may also say that the party did not stand
                if found is None or (found == 0 and not table.says_who_stood):
                    continue
                option = parties[name] or OTHERS
                votes[option] += found
                stood.add(option)
                options[option] = parties[name]
                if section == table.sections[-1] and found and parties[name]:
                    with_lists.add(option)
            if (release.day, line.number) in SPLIT:
                parts = SPLIT[(release.day, line.number)]
                if OTHERS not in votes or votes[OTHERS] != sum(count for _, count in parts):
                    raise InputError(
                        f"{release.member}: Wahlkreis {line.number} does not have the sum of "
                        f"{sum(count for _, count in parts)} that is on record to split"
                    )
                del votes[OTHERS]
                stood.remove(OTHERS)
                for option, count in parts:
                    votes[option] = count
                    stood.add(option)
                    options[option] = None
            rows += [
                TallyRow(unit, "votes", section, None, option, votes[option])
                for option in sorted(stood)
            ]
    population = read_population(release.day) if release.day in CALCULATIONS else {}
    if population and set(population) != {
        unit for unit, (level, _) in units.items() if level == "land"
    }:
        raise InputError(f"{POPULATION}, {release.day}: the Länder are not those of the table")
    rows += [
        TallyRow(unit, "population", None, None, None, count)
        for unit, count in sorted(population.items())
    ]
    calculation = CALCULATIONS[release.day] if release.day in CALCULATIONS else None
    licence = (
        "dl-de/by-2-0"
        if table.states_licence
        else f"not stated in the file; the publisher allows reproduction and distribution "
        f"with the source named ({IMPRINT})"
    )
    terms = f" Datenlizenz Deutschland Namensnennung Version 2.0, {LICENCE_URL};"
    return Bundle(
        body=BODY,
        day=release.day,
        kinds=("eligible", "voters", "invalid", "votes", *(("population",) if population else ())),
        sections=table.sections,
        channels=(),
        tally=Tally(rows),
        options=dict(sorted(options.items())),
        hierarchies={
            "electoral": Hierarchy("electoral", units),
            **(
                {"wahlgebiet": Hierarchy("wahlgebiet", areas)}
                if release.day == DAY_TWO_AREAS
                else {}
            ),
            **(
                {TREE_1949: Hierarchy(TREE_1949, laender)}
                if release.day == DAY_LAENDER_1949
                else {}
            ),
        },
        lists=(ListsPerUnit(level="land", parties=frozenset(with_lists), source=LISTS_SOURCE),),
        source={
            "publisher": PUBLISHER,
            "title": table.title,
            "url": URLS[ARCHIVE],
            "licence": licence,
            "attribution": (
                f"{table.copyright or '© ' + PUBLISHER}; {table.title};"
                f"{terms if table.states_licence else ''} Datensatz: {URLS[ARCHIVE]}, "
                f"{release.member}; die Daten wurden geändert (in eine lange Tabelle je "
                "Wahlkreis umgeformt)."
            ),
            "retrieved": RETRIEVED,
            "sha256": checksums[ARCHIVE],
        },
        build={
            "maker": "makers/de/bund/bundestag.py",
            "made_from": f"{release.member} in {ARCHIVE}, kept in as_found",
            "sha256_made_from": checksums[release.member],
            "made_on": date.today(),
            "note": " ".join(
                part
                for part in (
                    release.note,
                    "The hierarchy wahlgebiet puts every Wahlkreis in the western or the "
                    "eastern part of the country, in which the 5 % were asked for: eastern "
                    "are the five Länder that joined in 1990 and the Wahlkreise 257 to 261 of "
                    "Berlin, which the table names after Bezirke of the eastern half of the "
                    "city; no file of the publisher says so."
                    if release.day == DAY_TWO_AREAS
                    else "",
                    f"The hierarchy {TREE_1949} has the Länder of 1949: the table gives the "
                    "south-west as one Land, Baden-Württemberg, and numbers its Wahlkreise as "
                    "in 1953. 163 to 182 are Württemberg-Baden (de.wb), 183 to 189 Baden "
                    "(de.bd), 190 to 195 Württemberg-Hohenzollern (de.wh), after Statistische "
                    "Berichte VIII/5/1 of 1 August 1949 of the Statistisches Amt des "
                    f"Vereinigten Wirtschaftsgebietes and {VOLUME_1949}. In Wahlkreis 169, "
                    "Göppingen, the table gives 35034 votes for the candidates of no party as "
                    "one sum; they are written as the 20508 of the Freie Wählergruppe "
                    "Notgemeinschaft and the 14526 of the Freie Wählergruppe Dr. Harzendorf "
                    "(the same volume, p. 2, footnote 3), so that the candidate of the CDU "
                    "with 27503 leads, who won the seat."
                    if release.day == DAY_LAENDER_1949
                    else "",
                    f"The rows of the kind population are the German population of each "
                    f"Land on {calculation.counted_on.isoformat()}, by which the seats were "
                    f"divided among the Länder: {calculation.title}, {calculation.address}, "
                    f"retrieved {RETRIEVED}, SHA-256 {SHA256[calculation.file]}, kept in "
                    f"official. They are in makers/de/bund/{POPULATION}, read from the text "
                    "of that file."
                    if calculation
                    else "",
                    "The file writes 0 both for no votes and for a party that did not stand; "
                    "a row of votes is written only for a count above 0."
                    if not table.says_who_stood
                    else "",
                )
                if part
            ),
        },
    )


def check_day(release: Release, table: Table) -> None:
    """Refuse a table whose title names another day than the one on record."""
    found = re.search(r"\((\d{1,2})\. (\w+) (\d{4})\)", table.title)
    if found is None:
        return  # the tables of 2021 and 2025 name the year only
    day = date(int(found[3]), MONTHS.index(found[2]) + 1, int(found[1]))
    if day != release.day:
        raise InputError(f"{release.member}: the table is of {day}, not of {release.day}")


def read_seats(release: Release, entries: dict[str, Entry]) -> list[str]:
    """The lines of the seats per Land from the file beside the maker.

    Raises
    ------
    InputError
        If the seats of a party do not add up to its seats in the whole country in the
        second file.
    """
    path = Path(__file__).parent / release.seats_file
    with path.open(encoding="utf-8", newline="") as file:
        found = list(csv.DictReader(file))
    lines = []
    for party, entry in sorted(entries.items()):
        mine = [row for row in found if row["option"] == party]
        total = sum(int(row["seats"]) for row in mine)
        key = (TOP, "Sitze einschl. Abgeordnete BE", "Gesamt")
        if total != (entry.seats[key] if key in entry.seats else 0):
            raise InputError(
                f"{release.seats_file}: {party} has {total} seats, the second file gives "
                f"{entry.seats[key] if key in entry.seats else 0}"
            )
        for row in mine:
            numbers = [int(row[name]) for name in ("seats", "seats_wahlkreis", "seats_list")]
            if numbers[0] != numbers[1] + numbers[2]:
                raise InputError(f"{release.seats_file}: {row} does not add up")
            lines.append(f"{row['unit']},{party}," + ",".join(str(number) for number in numbers))
    if {row["option"] for row in found} - set(entries):
        raise InputError(f"{release.seats_file}: an option is not in the second file")
    return lines


def write_official(
    release: Release, entries: dict[str, Entry], overview: Path, target: Path
) -> None:
    """Keep the second file as the published result and say what it gives for this election.

    Parameters
    ----------
    release : Release
        The election.
    entries : dict of str to Entry
        The lines of the options of this election, by option.
    overview : Path
        The second file as downloaded.
    target : Path
        The folder of the bundle.
    """
    (target / "official").mkdir()
    shutil.copyfile(overview, target / "official" / OVERVIEW)
    # The second file has one set of lines for 2021. Their votes are those after the repeat
    # of 2024, their seats per Land those of 2021.
    remark = ""
    if release.seats_year:
        remark = (
            f"\nThe file lists this election and its repeat in parts of Berlin on 11 February "
            f"2024 as one, the year {release.seats_year}. The votes of these lines are those "
            "after the\nrepeat. The seats per Land are those of this election, 736 in all; "
            "only the seats\nof the whole country 'einschl. Abgeordnete BE' are those after "
            "the repeat, 735.\n"
        )
    if release.seats_file:
        remark = (
            "\nFor this election the lines give the seats per Land as they were before the "
            f"repeat. `{SEATS}`\nis therefore not read from them but from the seat calculation "
            f"after the repeat,\n`{CALCULATIONS[release.day].file}` (6.1.5 and 6.1.6), through "
            f"`makers/de/bund/{release.seats_file}`.\nFor every party they add up to the seats "
            "of the whole country 'einschl. Abgeordnete BE'\nof the lines.\n"
        )
    if release.day in CALCULATIONS:
        calculation = CALCULATIONS[release.day]
        remark += (
            f"\n`{calculation.file}`: {calculation.title}, <{calculation.address}>,\n"
            f"retrieved {RETRIEVED}, SHA-256 `{SHA256[calculation.file]}`. The file is "
            "unchanged. It is the\ncalculation of the seats step by step, and the source of "
            "the German population of the Länder.\n"
        )
    # the columns of seats in the whole country that this election fills, without those
    # that count the women among the members
    kinds = sorted(
        {
            (kind, how)
            for entry in entries.values()
            for unit, kind, how in entry.seats
            if unit == TOP and "Frauen" not in how
        }
    )
    heads = [f"{kind}: {how}" for kind, how in kinds]
    table = [
        "| Option | Listed as | " + " | ".join(heads) + " |",
        "| --- | --- |" + " ---: |" * len(heads),
    ]
    for party, entry in sorted(entries.items()):
        cells = [str(entry.seats.get((TOP, kind, how), "")) for kind, how in kinds]
        if any(cells):
            table.append(f"| `{party}` | {entry.name} | " + " | ".join(cells) + " |")
    (target / "official" / "README.md").write_text(
        "# Published result\n\n"
        f"`{OVERVIEW}`: {PUBLISHER}, eligible persons, voters, votes and seats of every\n"
        f"election to the Bundestag since 1949 per Land, <{URLS[OVERVIEW]}>, retrieved\n"
        f"{RETRIEVED}, SHA-256 `{SHA256[OVERVIEW]}`. The file is unchanged. Datenlizenz\n"
        f"Deutschland Namensnennung Version 2.0, <{LICENCE_URL}>.\n\n"
        f"The lines of the year {release.year or release.seats_year} are the result of this "
        "election. The seats in\n"
        "the whole country, read from them by the maker, with the columns named as in the\n"
        "file (BE: the members for Berlin, who until 1990 were not elected by the voters):\n\n"
        + "\n".join(table)
        + f"\n\n`{SEATS}` holds the seats per Land as the maker read them from these lines, with\n"
        "the keys of the bundle: the Land, the option, its seats there, and how many of them\n"
        "were won in a Wahlkreis and how many came from the list of the Land.\n" + remark,
        encoding="utf-8",
        newline="\n",
    )
    # the same per Land, for whoever compares a run with the published seats
    lines = ["unit,option,seats,seats_wahlkreis,seats_list"]
    if release.seats_file:
        lines += read_seats(release, entries)
        entries = {}
    for party, entry in sorted(entries.items()):
        for unit in sorted({unit for unit, _, _ in entry.seats if unit != TOP}):
            total, won, listed = (
                entry.seats.get((unit, "Sitze", how), 0)
                for how in ("Gesamt", "Wahlkreis", "Landesliste")
            )
            if total != won + listed:
                raise InputError(
                    f"{release.year}, {entry.name} in {unit}: {total} seats are not "
                    f"{won} of Wahlkreise and {listed} of the list"
                )
            if total:
                lines.append(f"{unit},{party},{total},{won},{listed}")
    (target / "official" / SEATS).write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )


def make(
    release: Release,
    data: bytes,
    entries: list[Entry],
    like: Table | None,
    overview: Path,
    archive: Path,
) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    """Read one table, check it and write its bundle.

    Parameters
    ----------
    release : Release
        The election and its table.
    data : bytes
        The table as it lies in the archive of tables.
    entries : list of Entry
        The lines of the second file that name the parties of this table.
    like : Table or None
        For a table that the second file does not know, the table with the same columns
        that it does know.
    overview : Path
        The second file as downloaded.
    archive : Path
        The folder of ``wahlwerk-data``.

    Returns
    -------
    tuple
        The parties of the election by slug, each with the name it stood under, and the
        name of every unit.
    """
    table = read_table(data, release.member)
    check_day(release, table)
    check_table(table, release.member)
    if like is None:
        matched = match_parties(table, entries, release.member)
    else:
        matched = match_like(table, like, entries)
    year = release.day.year if not release.year else int(release.year)
    found = {column: entry for column, entry in matched.items() if entry is not None}
    names = {column: get_name(entry, year) for column, entry in found.items()}
    slugs: dict[str, str | None] = {
        column: get_slug(found[column], year) if column in found else None
        for column in table.parties
    }
    by_slug = Counter(party for party in slugs.values() if party is not None)
    twice = sorted(party for party, times in by_slug.items() if times > 1)
    if twice:
        raise InputError(f"{release.member}: two columns are the party {twice}")
    checksums = {ARCHIVE: SHA256[ARCHIVE], release.member: hashlib.sha256(data).hexdigest()}
    bundle = make_bundle(release, table, slugs, checksums)
    # every input is checked before the old bundle goes
    target = archive / "elections" / get_folder(BODY) / release.day.isoformat()
    if target.exists():
        shutil.rmtree(target)  # a bundle is built whole, never patched
    write_bundle(bundle, target)
    (target / "as_found").mkdir()
    (target / "as_found" / release.member).write_bytes(data)
    if release.year or release.seats_year:
        by_party = {str(slugs[column]): entry for column, entry in found.items()}
        for entry in entries:
            if entry.name in OVERVIEW_OTHERS:
                by_party[OTHERS] = entry
        write_official(release, by_party, overview, target)
    if release.day in CALCULATIONS:
        name = CALCULATIONS[release.day].file
        (target / "official" / name).write_bytes(read_checked(overview.parent / name))
    back = read_bundle(target)
    if back.tally.rows != bundle.tally.rows or back.options != bundle.options:
        raise InputError(f"{target}: the bundle does not read back as written")
    print(  # noqa: T201
        f"{release.day}: {len(back.tally)} rows, {len(back.tally.get_units())} units, "
        f"{len(names)} parties matched, written to {target}"
    )
    # From 2017 the heading of a column is the full name of the party. The table after the
    # repeat of 2024 gives the name of 2021 in brackets where it has changed since.
    parties: dict[str, dict[str, str]] = {}
    for column, name in names.items():
        earlier = re.search(r"\(2021: (.+)\)$", column)
        full = earlier[1] if earlier else column
        parties[str(slugs[column])] = {
            "name": full if release.day.year >= 2017 else name,
            "short_name": name,
        }
    places = {TOP: "Deutschland"}
    for line in table.lines:
        if line.level == "wahlkreis" and line.land is not None:
            places[line.land] = LAND_NAMES[line.land]
            places[f"{TOP}.wk.{line.number:03d}"] = line.name
    if release.day == DAY_LAENDER_1949:
        places.update({unit: name for unit, (name, _) in LAENDER_1949.items()})
    return parties, places


def write_places(periods: list[tuple[date, dict[str, str]]], archive: Path) -> None:
    """Write the names of the units, one list per set of Wahlkreise.

    An election whose units and names are those of the one before it starts no new list.
    """
    kept: list[dict[str, object]] = []
    for day, units in periods:
        if not kept or kept[-1]["units"] != units:
            kept.append({"first_election": day.isoformat(), "units": units})
    record = {
        "schema": 1,
        "name": "de.bund",
        "description": (
            "The Länder and the Wahlkreise of the elections to the Bundestag by unit id, "
            "written as the publisher writes them. Each set of Wahlkreise has its own list."
        ),
        "source": "The names in the table of each election in elections/de/bund/bundestag/, "
        "as_found.",
        "periods": kept,
    }
    target = archive / "places" / "de" / "de.bund.json"
    text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    target.write_text(text, encoding="utf-8", newline="\n")


def add_parties(parties: dict[str, dict[str, str]], archive: Path) -> list[str]:
    """Add the parties that the list of parties does not hold yet. Returns their slugs.

    A party that is listed keeps its entry as it is.
    """
    target = archive / "parties" / "de" / "de.bund.json"
    record = json.loads(target.read_text(encoding="utf-8"))
    new = sorted(set(parties) - set(record["parties"]))
    for party in new:
        record["parties"][party] = parties[party]
    text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    target.write_text(text, encoding="utf-8", newline="\n")
    return new


REPEAT = (
    "The result of the election of 26 September 2021 after it was repeated in parts of "
    "Berlin on 11 February 2024: the counts of the Wahlkreise outside Berlin are those of "
    "2021."
)

RELEASES = (
    Release(date(1949, 8, 14), "btw1949_kerg.csv", "1949"),
    Release(date(1953, 9, 6), "btw1953_kerg.csv", "1953"),
    Release(date(1957, 9, 15), "btw1957_kerg.csv", "1957"),
    Release(date(1961, 9, 17), "btw1961_kerg.csv", "1961"),
    Release(date(1965, 9, 19), "btw1965_kerg.csv", "1965"),
    Release(date(1969, 9, 28), "btw1969_kerg.csv", "1969"),
    Release(date(1972, 11, 19), "btw1972_kerg.csv", "1972"),
    Release(date(1976, 10, 3), "btw1976_kerg.csv", "1976"),
    Release(date(1980, 10, 5), "btw1980_kerg.csv", "1980"),
    Release(date(1983, 3, 6), "btw1983_kerg.csv", "1983"),
    Release(date(1987, 1, 25), "btw1987_kerg.csv", "1987"),
    Release(date(1990, 12, 2), "btw1990_kerg.csv", "1990"),
    Release(date(1994, 10, 16), "btw1994_kerg.csv", "1994"),
    Release(date(1998, 9, 27), "btw1998_kerg.csv", "1998"),
    Release(date(2002, 9, 22), "btw2002_kerg.csv", "2002"),
    Release(date(2005, 9, 18), "btw2005_kerg.csv", "2005"),
    Release(date(2009, 9, 27), "btw2009_kerg.csv", "2009"),
    Release(date(2013, 9, 22), "btw2013_kerg.csv", "2013"),
    Release(date(2017, 9, 24), "btw2017_kerg.csv", "2017"),
    Release(
        date(2021, 9, 26), "btw2021_kerg.csv", parties_of="btw2021-w_kerg.csv", seats_year="2021"
    ),
    Release(
        date(2024, 2, 11),
        "btw2021-w_kerg.csv",
        "2021",
        seats_file="seats_2024-02-11.csv",
        note=REPEAT,
    ),
    Release(date(2025, 2, 23), "btw2025_kerg.csv", "2025"),
)


def read_checked(path: Path) -> bytes:
    """The bytes of a downloaded file, after comparing its checksum with the one on record."""
    data = path.read_bytes()
    found = hashlib.sha256(data).hexdigest()
    if found != SHA256[path.name]:
        raise InputError(f"{path}: checksum {found} is not the one on record, {SHA256[path.name]}")
    return data


if __name__ == "__main__":
    downloads, archive = Path(sys.argv[1]), Path(__file__).resolve().parents[3]
    packed = read_checked(downloads / ARCHIVE)
    overview = read_overview(read_checked(downloads / OVERVIEW), OVERVIEW)
    parties: dict[str, dict[str, str]] = {}
    periods: list[tuple[date, dict[str, str]]] = []
    years = {release.member: release.year for release in RELEASES}
    with zipfile.ZipFile(io.BytesIO(packed)) as tables:
        for release in RELEASES:
            like = None
            if release.parties_of:
                like = read_table(tables.read(release.parties_of), release.parties_of)
            found, places = make(
                release,
                tables.read(release.member),
                overview[release.year or years[release.parties_of]],
                like,
                downloads / OVERVIEW,
                archive,
            )
            periods.append((release.day, dict(sorted(places.items()))))
            parties.update(found)  # the latest name a party stood under
    write_places(periods, archive)
    added = add_parties(parties, archive)
    print(f"{len(added)} parties added to parties/de/de.bund.json: {added}")  # noqa: T201
