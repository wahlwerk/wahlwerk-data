"""The 8th Landtag of Sachsen-Anhalt, 2021 to 2026: its members, and a named vote.

Run it with ``uv run python makers/de/st/landtag_2021_term.py <list.pdf> <113stzg.pdf>``.
It needs ``pdftotext`` (Poppler).

Two published files are read, and both are checked against their checksum:

- the list of candidates of the Landeswahlleiterin. Its index gives for every candidate
  the party, the Wahlkreis and the place on the list. Together with the seats the engine
  finds, it says who won which seat: a Wahlkreis goes to the candidate of the party that
  won it, a list seat to the next person of the list who won no Wahlkreis.
- the Stenografischer Bericht of 20 May 2026 with the vote of every member by name.

The departures are typed in below, each from the notice of the Landeswahlleiterin. So
are the changes of caucus, from the report on the term (Drs. 8/7461, section 5). They are
checked against the strengths the same report gives for its beginning and its end.
The record of the named vote lists all members of that day, so it checks the whole term:
the maker raises if one name is not a member under the engine, or a member is missing.
"""

from __future__ import annotations

import csv
import hashlib
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from wahlwerk.errors import InputError
from wahlwerk.io import Term, get_folder, read_bundle, write_division, write_term
from wahlwerk.model import CaucusChange, Chamber, Departure, Division, Reserve, ReserveList
from wahlwerk.rules import ELECTION, get_election_inputs
from wahlwerk.systems.de import LAWS

BODY = "de.st.landtag"
DAY_ELECTION, DAY_FIRST_MET = date(2021, 6, 6), date(2021, 7, 6)
DAY_NEXT_MET = date(2026, 10, 6)  # the 9th Landtag first met
DAY_VOTE = date(2026, 5, 20)
RETRIEVED = date(2026, 12, 30)
ARCHIVE = Path(__file__).resolve().parents[3]

SHA256 = {
    "list": "5cab6c920452badaf43fb5f30b07f519a3a651065b021c851b0e37418a997983",
    "record": "77d766d2cf0d979dcfd0492d53cd636c3a2a76fbf01efa849f1459634f5433b3",
}
PARTIES = {
    "CDU": "cdu", "AfD": "afd", "DIE LINKE": "linke", "SPD": "spd", "GRÜNE": "gruene", "FDP": "fdp",
}  # fmt: skip

# What the notices say: who left, the first day without the seat, why, who accepted when.
# A seat given up "mit Ablauf des" 30 September is empty from 1 October; the seat of a
# member who died is empty from the day after.
CHANGES = (
    ("Armin Willingmann", date(2021, 10, 1), "resignation", "Holger Hövelmann", date(2021, 10, 8)),
    ("Petra Grimm-Benne", date(2021, 10, 1), "resignation", "Elrid Pasbrig", date(2021, 10, 6)),
    ("Christina Buchheim", date(2023, 7, 11), "resignation", "Kristin Heiß", date(2023, 7, 31)),
    ("Johannes Hauser", date(2023, 7, 18), "death", "Maximilian Gludau", date(2023, 8, 1)),
    ("Hannes Loth", date(2023, 9, 5), "resignation", "Christian Mertens", date(2023, 9, 5)),
    ("Thomas Korell", date(2025, 4, 2), "resignation", "Mathias Knispel", date(2025, 4, 2)),
    ("Rüdiger Erben", date(2026, 1, 22), "death", "Oliver Stegert", date(2026, 1, 26)),
    ("Nicole Anger", date(2026, 2, 18), "resignation", "Marco Heide", date(2026, 2, 18)),
)
# Who left a Fraktion or came back (Drs. 8/7461, section 5 c). All six Fraktionen had
# formed in June 2021, before the Landtag first met, each of all members of its party.
CAUCUS_CHANGES = (
    ("Henriette Quade", date(2024, 10, 21), None),
    ("Daniel Roi", date(2024, 12, 19), None),
    ("Daniel Roi", date(2025, 5, 28), "afd"),
    ("Nicole Anger", date(2025, 12, 2), None),
    ("Matthias Lieschke", date(2026, 1, 5), None),
)
# Seats per Fraktion at the beginning and at the end (sections 5 a and 6).
SIZES_FIRST = {"cdu": 40, "afd": 23, "linke": 12, "spd": 9, "fdp": 7, "gruene": 6}
SIZES_LAST = {**SIZES_FIRST, "afd": 22, "linke": 11, None: 2}
# Both declined in 2023 and are off the list for the rest of the term (Drs. 8/2978).
DECLINED = ("Carola Kunde", "Frank Hoffmann")
# The list of candidates and the Landtag write these names differently, or the name has
# changed since. That it is the same person follows from the party and the Wahlkreis.
NAMES = {
    "Frank Hartmut Uwe Bommersbach": "Frank Bommersbach",
    "Guido Helmut Henke": "Guido Henke",
    "Xenia Sabrina Schüßler": "Xenia Sabrina Kühn",
    "Lydia Maria Hüskens": "Lydia Hüskens",
    "Sandra Hietel": "Sandra Hietel-Heuer",
    "Matthias Knispel": "Mathias Knispel",
}


@dataclass(frozen=True)
class Candidate:
    """One line of the index of candidates."""

    name: str
    party: str
    unit: int | None
    place: int | None


def read_text(path: Path, key: str, *options: str) -> list[str]:
    """The text of a published PDF, line by line, after checking its checksum."""
    found = hashlib.sha256(path.read_bytes()).hexdigest()
    if found != SHA256[key]:
        raise InputError(f"{path}: checksum {found} is not the one on record")
    command = ["pdftotext", *options, "-enc", "UTF-8", str(path), "-"]
    return subprocess.run(command, check=True, capture_output=True).stdout.decode().splitlines()


def read_candidates(path: Path) -> list[Candidate]:
    """The candidates of the six parties, from the index at the end of the list."""
    labels = "|".join(re.escape(label) for label in PARTIES)
    line_of = re.compile(rf"^(\S.*?)\s{{2,}}(\S.*?)\s{{2,}}(\S.*?)\s+({labels})((?:\s+\d+)+)\s*$")
    candidates: list[Candidate] = []
    ends: tuple[int, int] | None = None
    for line in read_text(path, "list", "-layout"):
        if "Alphabetisches Verzeichnis der" in line:
            ends = None
        header = re.search(r"kreis\s+platz\s*$", line)
        if header:  # the columns stand elsewhere on every page
            ends = (line.index("kreis") + 5, line.rstrip().index("platz") + 5)
        match = line_of.match(line)
        if not match or ends is None:
            continue
        surname, first, _, party, _ = match.groups()
        first = re.sub(r"^((Prof|Dr)\. )+", "", first)
        numbers: dict[str, int] = {}
        for number in re.finditer(r"\d+", line[match.start(5) :]):
            end = match.start(5) + number.end()
            column = "unit" if abs(end - ends[0]) < abs(end - ends[1]) else "place"
            if column in numbers:
                raise InputError(f"{path}: two numbers in one column: {line!r}")
            numbers[column] = int(number.group())
        name = f"{first} {surname}"
        candidates.append(
            Candidate(
                NAMES[name] if name in NAMES else name,
                PARTIES[party],
                numbers["unit"] if "unit" in numbers else None,
                numbers["place"] if "place" in numbers else None,
            )
        )
    # two members have the same name; the Landtag tells them apart by their Wahlkreis town
    towns = {4: "Stendal", 19: "Staßfurt"}
    return [
        Candidate(f"{c.name} ({towns[c.unit]})", c.party, c.unit, c.place)
        if c.name == "Matthias Büttner" and c.unit is not None
        else c
        for c in candidates
    ]


def get_lists(candidates: list[Candidate]) -> dict[str, list[Candidate]]:
    """Per party its list in order, after checking that no place is missing or taken twice."""
    lists: dict[str, list[Candidate]] = {}
    for party in PARTIES.values():
        placed = sorted(
            (c for c in candidates if c.party == party and c.place is not None),
            key=lambda c: c.place or 0,
        )
        places = [c.place for c in placed]
        if places != list(range(1, len(places) + 1)):
            raise InputError(f"the list of {party!r} has the places {places}")
        lists[party] = placed
    return lists


def compute_holders(chamber: Chamber, candidates: list[Candidate]) -> dict[str, str]:
    """Who won which seat of the chamber the election formed."""
    holders: dict[str, str] = {}
    for mandate in chamber.mandates:
        if mandate.won_in is None:
            continue
        unit = int(mandate.won_in.rsplit(".", 1)[1])
        (winner,) = [c for c in candidates if c.unit == unit and c.party == mandate.party]
        holders[mandate.id] = winner.name
    winners = set(holders.values())
    for party, persons in get_lists(candidates).items():
        seats = [m.id for m in chamber.mandates if m.party == party and m.won_in is None]
        free = [person.name for person in persons if person.name not in winners]
        holders.update(zip(seats, free[: len(seats)], strict=True))
    return holders


def compute_caucus_changes(chamber: Chamber, seat_of: dict[str, str]) -> tuple[CaucusChange, ...]:
    """The changes of caucus: the first Fraktionen, who left or came back, who followed."""
    changes = [
        CaucusChange(
            DAY_FIRST_MET, party, frozenset(m.id for m in chamber.mandates if m.party == party)
        )
        for party in PARTIES.values()
    ]
    changes += [
        CaucusChange(day, caucus, frozenset({seat_of[name]}))
        for name, day, caucus in CAUCUS_CHANGES
    ]
    # every successor joined the Fraktion of the party at once (section 5 b)
    changes += [
        CaucusChange(followed, chamber.get_mandate(seat_of[left]).party, frozenset({seat_of[left]}))
        for left, _, _, _, followed in CHANGES
    ]
    return tuple(sorted(changes, key=lambda change: change.day))


def read_named_vote(path: Path) -> dict[str, str]:
    """Per member the vote as the record prints it: Ja, Nein, or - for not there."""
    votes: dict[str, str] = {}
    is_inside = False
    for line in read_text(path, "record", "-raw", "-f", "178", "-l", "180"):
        if line.startswith("Abstimmungsverhalten der Abgeordneten"):
            is_inside = True
        elif is_inside and line.startswith("Vizepräsidentin"):
            break
        elif is_inside and (match := re.match(r"^(.+) (Ja|Nein|Enthaltung|-)$", line)):
            name = re.sub(r"^((Prof|Dr)\. )+", "", match.group(1))
            if name in votes:
                raise InputError(f"{path}: {name!r} votes twice")
            votes[name] = match.group(2)
    return votes


def main() -> None:
    """Build the term and the named vote."""
    path_list, path_record = map(Path, sys.argv[1:3])
    law = LAWS.get_in_force(BODY, DAY_ELECTION, matter=ELECTION)
    bundle = read_bundle(ARCHIVE / "elections" / get_folder(BODY) / DAY_ELECTION.isoformat())
    election = law.run(get_election_inputs(bundle))
    chamber = election.get_fact("chamber")
    assert isinstance(chamber, Chamber)

    candidates = read_candidates(path_list)
    holders = compute_holders(chamber, candidates)
    seat_of = {holder: mandate for mandate, holder in holders.items()}
    successor_seats = {left: seat_of[left] for left, *_ in CHANGES}
    term = Term(
        body=BODY,
        day_election=DAY_ELECTION,
        day_first_met=DAY_FIRST_MET,
        day_next_met=DAY_NEXT_MET,
        holders=holders,
        departures=tuple(
            Departure(day, seat_of[left], reason, followed)
            for left, day, reason, _, followed in sorted(CHANGES, key=lambda change: change[1])
        ),
        reserves={
            party: ReserveList(
                None,
                DAY_ELECTION,
                tuple(
                    Reserve(c.name, out_because="declined" if c.name in DECLINED else None)
                    for c in persons
                    if c.name not in seat_of
                ),
            )
            for party, persons in get_lists(candidates).items()
        },
        source={
            "publisher": "Landeswahlleiterin des Landes Sachsen-Anhalt",
            "title": "Landtagswahl 2021: Bewerberinnen und Bewerber",
            "url": "http://web.archive.org/web/20211025001835/https://wahlergebnisse."
            "sachsen-anhalt.de/wahlen/lt21/and/LT2021_Wahlvorschlaege.pdf",
            "licence": "not stated; names and places are facts taken from it, the file is not kept",
            "retrieved": RETRIEVED,
            "sha256": SHA256["list"],
            "departures": "Landtag von Sachsen-Anhalt, Drs. 8/245 neu, 8/246, 8/2978, 8/3083, "
            "8/5382, 8/6546, 8/6593, https://padoka.landtag.sachsen-anhalt.de/files/drs/wp8/drs/",
            "caucuses": "Landtag von Sachsen-Anhalt, Drs. 8/7461, section 5, "
            "https://padoka.landtag.sachsen-anhalt.de/files/drs/wp8/drs/d7461vun.pdf",
            "maker": "makers/de/st/landtag_2021_term.py",
        },
        caucus_changes=compute_caucus_changes(chamber, seat_of),
    )
    folder = ARCHIVE / "terms" / get_folder(BODY) / DAY_ELECTION.isoformat()
    write_term(term, folder)

    # who followed, as the notices say it: the result the engine is compared with
    (folder / "official").mkdir(exist_ok=True)
    with (folder / "official" / "successions.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(("mandate", "left", "followed", "day_followed"))
        for left, _, _, successor, followed in CHANGES:
            writer.writerow((successor_seats[left], left, successor, followed))

    # the vote by name: every member of that day is in the record, and nobody else
    votes = read_named_vote(path_record)
    timeline = LAWS.run_term(term, election)
    for day, sizes in (
        (DAY_FIRST_MET, SIZES_FIRST),
        (DAY_NEXT_MET - timedelta(days=1), SIZES_LAST),
    ):
        found = timeline.get_state(day).chamber.get_seats_by_caucus()
        if found != sizes:
            raise InputError(f"the Fraktionen of {day} have {found} seats, the report says {sizes}")
    seated = timeline.get_state(DAY_VOTE).chamber
    members = {m.holder: m.id for m in seated.mandates if m.holder is not None}
    if set(votes) != set(members):
        raise InputError(
            f"only in the record: {sorted(set(votes) - set(members))}; "
            f"only in the chamber: {sorted(set(members) - set(votes))}"
        )
    options = {"Ja": "yes", "Nein": "no", "Enthaltung": "abstain"}
    choices = {
        mandate: options[votes[name]] for name, mandate in members.items() if votes[name] != "-"
    }
    counts = Counter(choices.values())
    if (counts["yes"], counts["no"], len(votes)) != (16, 60, 97):  # announced on p. 180
        raise InputError(f"the names add up to {dict(counts)} of {len(votes)}")
    write_division(
        Division(
            body=BODY,
            day=DAY_VOTE,
            matter="motion",
            subject="Änderungsantrag BÜNDNIS 90/DIE GRÜNEN (Drs. 8/7001)",
            options=("yes", "no", "abstain"),
            candidates=("yes",),
            ballots=(dict(counts),),
            is_secret=False,
            choices=(choices,),
        ),
        ARCHIVE / "divisions" / get_folder(BODY) / f"{DAY_VOTE}-aenderungsantrag-gruene",
        source={
            "publisher": "Landtag von Sachsen-Anhalt",
            "title": "Stenografischer Bericht 8/113, 20. Mai 2026",
            "url": "https://padoka.landtag.sachsen-anhalt.de/files/plenum/wp8/113stzg.pdf",
            "licence": "not stated; the votes are facts taken from the text, the file is not kept",
            "retrieved": RETRIEVED,
            "sha256": SHA256["record"],
            "note": "Pp. 178 to 180, by name. The 21 members who were not there are left out.",
            "maker": "makers/de/st/landtag_2021_term.py",
        },
    )


if __name__ == "__main__":
    main()
