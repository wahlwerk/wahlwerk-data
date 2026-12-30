"""General elections to the House of Commons: the published CSV files as bundles.

Run it with ``uv run python makers/uk/union/commons.py <folder>``, where the folder holds one
folder per election, named by its day, with the two published files in it.

The House of Commons Library publishes per general election ``candidacies.csv``, one line per
candidate with the votes, the electorate and the invalid votes of the constituency, and
``political-parties.csv``, the votes and the constituencies won per party. The first is the
bundle, the second is used to check it and is kept as the published result.

What the bundle says about a line:

- A constituency is a unit ``uk.pcon.<code>``, with the code of the Office for National
  Statistics as published. It lies in one of the four countries, and they in ``uk``
  (hierarchy ``electoral``).
- The hierarchy ``regional`` groups the constituencies into the twelve regions that
  statistics of the United Kingdom use: the nine regions of England, ``uk.rgn.<code>``, and
  Scotland, Wales and Northern Ireland, each as one region under the unit it has as a country.
- A candidate of a party is the option of that party: no party has two candidates in one
  constituency, which the maker checks. A candidate of two parties (Labour and Co-operative)
  counts for the main one, as in the published sums.
- A candidate without a party is an option of their own, ``<unit>.<family name>-<given name>``,
  and the Speaker seeking re-election is ``<unit>.speaker``. Neither has a party.
- Votes are not published by the way they were cast, so no row has a channel. How many
  voted is not published either: only the valid and the invalid votes.

The parties of all elections are written to ``parties/uk/uk.union.json``, and the names of
the countries, the regions and the constituencies to ``places/uk/uk.union.json``.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import sys
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from wahlwerk.errors import InputError
from wahlwerk.io import Bundle, get_folder, read_bundle, write_bundle
from wahlwerk.model import Hierarchy, Tally, TallyRow

Line = dict[str, str]

BODY = "uk.union.commons"
SECTION = "vote"
CANDIDACIES, PARTIES = "candidacies.csv", "political-parties.csv"
PUBLISHER = "House of Commons Library"
LICENCE = "Open Parliament Licence v3.0"
LICENCE_URL = (
    "https://www.parliament.uk/site-information/copyright-parliament/open-parliament-licence/"
)
COUNTRIES = {
    "England": "uk.eng",
    "Scotland": "uk.sct",
    "Wales": "uk.wls",
    "Northern Ireland": "uk.nir",
}
# the columns that are read; the file has more
COLUMNS = (
    "General election polling date",
    "General election is notional",
    "Total electorate in general election",
    "Total valid votes in general election",
    "Total invalid votes in general election",
    "Country name",
    "English region name",
    "English region geographic code",
    "Constituency name",
    "Constituency geographic code",
    "Electorate",
    "Election is by-election",
    "Election valid vote count",
    "Election invalid vote count",
    "Candidate family name",
    "Candidate given name",
    "Main party name",
    "Main party abbreviation",
    "Candidate is standing as Commons Speaker",
    "Candidate is standing as independent",
    "Candidate vote count",
    "Candidate result position",
)


@dataclass(frozen=True)
class Release:
    """The published files of one election."""

    day: date
    number: int  # the number of the election in the addresses of the publisher
    retrieved: date
    sha256: dict[str, str]  # file name -> checksum as retrieved

    @property
    def url(self) -> str:
        """The address the files lie under."""
        return f"https://electionresults.parliament.uk/general-elections/{self.number}"


def read_lines(release: Release, path: Path, columns: tuple[str, ...]) -> list[Line]:
    """The lines of one published file, after checking its checksum and its columns."""
    data = path.read_bytes()
    found = hashlib.sha256(data).hexdigest()
    if found != release.sha256[path.name]:
        raise InputError(
            f"{path}: checksum {found} is not the one on record, {release.sha256[path.name]}"
        )
    reader = csv.DictReader(data.decode("utf-8-sig").splitlines())
    missing = [column for column in columns if column not in (reader.fieldnames or ())]
    if missing:
        raise InputError(f"{path}: the columns {missing} are missing")
    return list(reader)


def count(line: Line, column: str, path: Path) -> int:
    """The whole number in ``column`` of ``line``."""
    if not line[column].isdigit():
        raise InputError(f"{path}: column {column!r}: {line[column]!r} is not a count")
    return int(line[column])


def slug(text: str) -> str:
    """Lower case, without accents, words joined by hyphens."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def get_unit(line: Line) -> str:
    """The unit of the constituency of a line."""
    return f"uk.pcon.{line['Constituency geographic code']}"


def get_region(line: Line, path: Path) -> str:
    """The unit of the region of a line: a region of England, or the country itself."""
    code = line["English region geographic code"]
    if (line["Country name"] == "England") != bool(code):
        raise InputError(
            f"{path}: {line['Constituency name']}: a constituency of England has a region, "
            "and no other one"
        )
    return f"uk.rgn.{code}" if code else COUNTRIES[line["Country name"]]


def get_option(line: Line, path: Path) -> tuple[str, str | None]:
    """The option a candidate is, and the party behind it."""
    is_speaker = line["Candidate is standing as Commons Speaker"] == "true"
    is_independent = line["Candidate is standing as independent"] == "true"
    name = line["Main party name"]
    if is_speaker + is_independent + bool(name) != 1:
        raise InputError(
            f"{path}: {line['Constituency name']}, {line['Candidate family name']}: "
            "a candidate stands for one party, as an independent or as the Speaker"
        )
    if name:
        return slug(name), slug(name)
    if is_speaker:
        return f"{get_unit(line)}.speaker", None
    person = slug(f"{line['Candidate family name']} {line['Candidate given name']}")
    return f"{get_unit(line)}.{person}", None


def check_frame(release: Release, lines: list[Line], path: Path) -> None:
    """Refuse a file that is not the real result of this general election, and it alone."""
    for line in lines:
        where = f"{path}: {line['Constituency name']}"
        if line["General election polling date"] != release.day.isoformat():
            raise InputError(f"{where}: the election is not that of {release.day}")
        if line["General election is notional"] != "false":
            raise InputError(f"{where}: the result is a notional one")
        if line["Election is by-election"] != "false":
            raise InputError(f"{where}: the line belongs to a by-election")
        if line["Country name"] not in COUNTRIES:
            raise InputError(f"{where}: the country {line['Country name']!r} is not known")
        if not line["Constituency geographic code"]:
            raise InputError(f"{where}: the constituency has no code")


def make_bundle(release: Release, lines: list[Line], path: Path) -> Bundle:
    """The lines of ``candidacies.csv`` as a bundle, with every sum in the file checked."""
    check_frame(release, lines, path)
    rows: list[TallyRow] = []
    options: dict[str, str | None] = {}
    units: dict[str, tuple[str, str | None]] = {"uk": ("union", None)}
    units.update({unit: ("country", "uk") for unit in COUNTRIES.values()})
    regions: dict[str, tuple[str, str | None]] = {"uk": ("union", None)}
    valid: Counter[str] = Counter()
    first: dict[str, Line] = {}
    for line in lines:
        unit = get_unit(line)
        option, party = get_option(line, path)
        if unit not in first:
            first[unit] = line
            units[unit] = ("constituency", COUNTRIES[line["Country name"]])
            regions[get_region(line, path)] = ("region", "uk")
            regions[unit] = ("constituency", get_region(line, path))
            rows.append(
                TallyRow(unit, "eligible", None, None, None, count(line, "Electorate", path))
            )
            invalid = count(line, "Election invalid vote count", path)
            rows.append(TallyRow(unit, "invalid", SECTION, None, None, invalid))
        if options.setdefault(option, party) != party:
            raise InputError(f"{path}: the option {option!r} has two parties")
        votes = count(line, "Candidate vote count", path)
        rows.append(TallyRow(unit, "votes", SECTION, None, option, votes))
        valid[unit] += votes
    tally = Tally(rows)  # refuses the same count twice, so a party with two candidates
    for unit, line in first.items():
        if valid[unit] != count(line, "Election valid vote count", path):
            raise InputError(
                f"{path}: {line['Constituency name']}: the votes of the candidates do not "
                "add up to the valid votes"
            )
    totals = Counter({row.kind: 0 for row in rows})
    for row in rows:
        totals[row.kind] += row.count
    whole = {
        "Total electorate in general election": totals["eligible"],
        "Total valid votes in general election": totals["votes"],
        "Total invalid votes in general election": totals["invalid"],
    }
    for column, ours in whole.items():
        if ours != count(lines[0], column, path):
            raise InputError(f"{path}: {column}: the constituencies add up to {ours}")
    return Bundle(
        body=BODY,
        day=release.day,
        kinds=("eligible", "invalid", "votes"),
        sections=(SECTION,),
        channels=(),
        tally=tally,
        options=options,
        hierarchies={
            "electoral": Hierarchy("electoral", units),
            "regional": Hierarchy("regional", regions),
        },
        source={
            "publisher": PUBLISHER,
            "title": f"UK general election on {release.day:%d %B %Y}: candidate-level result data",
            "url": f"{release.url}/{CANDIDACIES}",
            "licence": LICENCE,
            "attribution": (
                f"Contains Parliamentary information licensed under the {LICENCE} "
                f"({LICENCE_URL}); data set: {release.url}/{CANDIDACIES}; the data were "
                "changed (reshaped into one long table per constituency)."
            ),
            "retrieved": release.retrieved,
            "sha256": release.sha256[CANDIDACIES],
        },
        build={"maker": "makers/uk/union/commons.py", "made_on": date.today()},
    )


def check_parties(release: Release, bundle: Bundle, lines: list[Line], folder: Path) -> int:
    """Compare the bundle with the votes and the seats the publisher gives per party.

    The seats are those of the candidates the file places first. Returns the number of
    parties compared.
    """
    path = folder / PARTIES
    votes: Counter[str] = Counter()
    for row in bundle.tally.rows:
        if row.option is not None and bundle.options[row.option] is not None:
            votes[row.option] += row.count
    won = Counter(
        get_option(line, path)[1] for line in lines if line["Candidate result position"] == "1"
    )
    if sum(won.values()) != len(bundle.tally.get_units()):
        raise InputError(f"{path}: not every constituency has one candidate placed first")
    published = read_lines(release, path, ("Party name", "Votes", "Constituencies won"))
    for line in published:
        party = slug(line["Party name"])
        ours = (votes[party], won[party])
        if ours != (count(line, "Votes", path), count(line, "Constituencies won", path)):
            raise InputError(f"{path}: {line['Party name']}: the bundle gives {ours}")
    strangers = sorted(set(votes) - {slug(line["Party name"]) for line in published})
    if strangers:
        raise InputError(f"{path}: the parties {strangers} are not in the published list")
    return len(published)


def make(
    release: Release, folder: Path, archive: Path
) -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    """Read the published files in ``folder``, check them and write the bundle.

    Returns the parties of the election, by slug, with their name and its short form, and
    the name of every unit.
    """
    path = folder / CANDIDACIES
    lines = read_lines(release, path, COLUMNS)
    bundle = make_bundle(release, lines, path)
    compared = check_parties(release, bundle, lines, folder)
    # every input is checked before the old bundle goes
    target = archive / "elections" / get_folder(bundle.body) / release.day.isoformat()
    if target.exists():
        shutil.rmtree(target)  # a bundle is built whole, never patched
    write_bundle(bundle, target)
    (target / "as_found").mkdir()
    (target / "official").mkdir()
    shutil.copyfile(path, target / "as_found" / CANDIDACIES)
    shutil.copyfile(folder / PARTIES, target / "official" / PARTIES)
    (target / "official" / "README.md").write_text(
        "# Published result\n\n"
        f"`{PARTIES}`: {PUBLISHER}, votes and constituencies won per party,\n"
        f"<{release.url}/{PARTIES}>, retrieved {release.retrieved}, SHA-256\n"
        f"`{release.sha256[PARTIES]}`. The file is unchanged. {LICENCE}.\n\n"
        "It lists parties only. The members elected as independents and the Speaker are the\n"
        "seats that remain.\n",
        encoding="utf-8",
        newline="\n",
    )
    back = read_bundle(target)
    if back.tally.rows != bundle.tally.rows or back.options != bundle.options:
        raise InputError(f"{target}: the bundle does not read back as written")
    print(  # noqa: T201
        f"{release.day}: {len(back.tally)} rows, {len(back.tally.get_units())} constituencies, "
        f"{compared} parties matched, written to {target}"
    )
    names: dict[str, dict[str, str]] = {}
    for line in lines:
        if line["Main party name"]:
            entry = {"name": line["Main party name"], "short_name": line["Main party abbreviation"]}
            if names.setdefault(slug(line["Main party name"]), entry) != entry:
                raise InputError(f"{path}: {line['Main party name']}: two short names")
    places = {"uk": "United Kingdom", **{unit: name for name, unit in COUNTRIES.items()}}
    for line in lines:
        places[get_unit(line)] = line["Constituency name"]
        if line["English region name"]:
            places[get_region(line, path)] = line["English region name"]
    return names, places


def write_places(periods: list[tuple[date, dict[str, str]]], archive: Path) -> None:
    """Write the names of the units, one list per set of constituencies.

    An election whose units and names are those of the one before it starts no new list.
    """
    kept: list[dict[str, object]] = []
    for day, units in periods:
        if not kept or kept[-1]["units"] != units:
            kept.append({"first_election": day.isoformat(), "units": units})
    record = {
        "schema": 1,
        "name": "uk.union",
        "description": (
            "The countries, regions and constituencies of the United Kingdom by unit id. "
            "Each set of constituencies has its own list."
        ),
        "source": (
            f"The names in {CANDIDACIES} of each election in elections/uk/union/commons/, as_found."
        ),
        "periods": kept,
    }
    target = archive / "places" / "uk" / "uk.union.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    target.write_text(text, encoding="utf-8", newline="\n")


def write_parties(parties: dict[str, dict[str, str]], archive: Path) -> None:
    """Write the parties of all elections, sorted by slug."""
    record = {
        "schema": 1,
        "name": "uk.union",
        "description": (
            "Parties that have contested general elections to the House of Commons since "
            "2010, keyed by party slug. Names and short names are those of the House of "
            "Commons Library."
        ),
        "parties": dict(sorted(parties.items())),
    }
    target = archive / "parties" / "uk" / "uk.union.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    target.write_text(text, encoding="utf-8", newline="\n")


RETRIEVED = date(2026, 12, 30)

RELEASES = (
    Release(
        day=date(2010, 5, 6),
        number=1,
        retrieved=RETRIEVED,
        sha256={
            CANDIDACIES: "2e46c88e41c562c93414619d78c94aab7268bc7671e9c0d5e4cbfb6047fd5e91",
            PARTIES: "2fa1a9e02aa2a2d52fc15502133dbc7f0d97e3fb410e71c730d4ab91dbdedffc",
        },
    ),
    Release(
        day=date(2015, 5, 7),
        number=2,
        retrieved=RETRIEVED,
        sha256={
            CANDIDACIES: "ba30b9a9bceea0a8679908820e217f9f8898cdfe767d181955b6358c95064d0a",
            PARTIES: "3ca4a4ec92278bc2bde1ed71e13917c1e58e829081dc6579e2beb74c3d35c78a",
        },
    ),
    Release(
        day=date(2017, 6, 8),
        number=3,
        retrieved=RETRIEVED,
        sha256={
            CANDIDACIES: "a483ab4fa008b781d0a122b8aa5bff4b7ec20a942a2fb0a4b7ea62cae53d08ec",
            PARTIES: "a80ac13f0284fb7236314452437aa4322ef76c5429854b92bc5b0656c4f77224",
        },
    ),
    Release(
        day=date(2019, 12, 12),
        number=4,
        retrieved=RETRIEVED,
        sha256={
            CANDIDACIES: "530b76d848bd3d6a7182a353635c00f17244e476d124c23b268b96d3abac02fa",
            PARTIES: "aecda2378de64ed73ca09e659f3a7943dc410e78ff4d87740fda5c42cc1db85d",
        },
    ),
    Release(
        day=date(2024, 7, 4),
        number=6,
        retrieved=RETRIEVED,
        sha256={
            CANDIDACIES: "ad3b5a0a9970f54742bcaf771f2c2770cdcb55b67801a9e85ac44f7dae5188ad",
            PARTIES: "47c2414ba9cc0ba18833bb88957869975f0dc270a5f4be2d25311dac11a32711",
        },
    ),
)

if __name__ == "__main__":
    downloads, archive = Path(sys.argv[1]), Path(__file__).resolve().parents[3]
    parties: dict[str, dict[str, str]] = {}
    periods: list[tuple[date, dict[str, str]]] = []
    for release in RELEASES:
        found, places = make(release, downloads / release.day.isoformat(), archive)
        periods.append((release.day, dict(sorted(places.items()))))
        for party, entry in found.items():
            if parties.setdefault(party, entry) != entry:
                raise InputError(f"the party {party!r} has two names: {parties[party]}, {entry}")
    write_parties(parties, archive)
    write_places(periods, archive)
