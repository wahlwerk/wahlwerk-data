"""Every election of a Bundeskanzler by the Bundestag from 1949 to 2025, as divisions.

Run it with ``uv run python makers/de/bund/bundeskanzler.py``. It needs no file: the counts
are typed in below from the Datenhandbuch of the Bundestag, each with the page it was read
on, and the maker checks that they add up before it writes anything.

- 21 records are the first election of a Bundeskanzler after an election to the Bundestag,
  and three (1963, 1966, 1974) the election of a successor in the middle of a term. All of
  them follow Art. 63 GG and have the matter ``election-of-head-of-government``.
- The record of 1 October 1982 is the constructive vote of no confidence of Art. 67 GG: the
  Bundestag elects a successor on the proposal of its Fraktionen and so removes the
  Bundeskanzler in office. So is the record of 27 April 1972, in which the proposed
  successor fell two votes short. Both have a matter of their own,
  ``constructive-vote-of-no-confidence``, and a folder that ends in ``-misstrauensvotum``.
- The vote is secret, so a ballot is on record as counts: ``yes``, ``no`` and ``abstain``.
  A count the source does not list is left out; a ``0`` it lists is written.
- Invalid papers are no option. They stand in the note of the source, with the votes cast
  and the number of votes the source gives as needed.
- Until 1990 the members for Berlin had no vote in this election. The source counts their
  papers beside the others, and so does the note; they are in no count of a ballot.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from wahlwerk.errors import InputError
from wahlwerk.io import get_folder, read_division, write_division
from wahlwerk.model import Division

BODY = "de.bund.bundestag"
MATTER = "election-of-head-of-government"  # Art. 63 GG
MATTER_SUCCESSOR = "constructive-vote-of-no-confidence"  # Art. 67 GG
RETRIEVED = date(2026, 12, 30)
LICENCE = "not stated; the counts are facts taken from the text, the file is not kept"


# how the folder of a record ends, by its matter
ENDINGS = {MATTER: "bundeskanzler", MATTER_SUCCESSOR: "misstrauensvotum"}
# what the record is about, by its matter
SUBJECTS = {
    MATTER: "Wahl des Bundeskanzlers: {proposed}",
    MATTER_SUCCESSOR: "Konstruktives Misstrauensvotum, Wahl eines Nachfolgers: {proposed}",
}


@dataclass(frozen=True)
class Source:
    """A chapter of one of the two editions of the Datenhandbuch the counts were read in."""

    title: str
    url: str
    sha256: str  # of the file at the address
    read_in: str  # the file the pages were read in, if it is packed in another


BOOK = Source(
    title=(
        "Datenhandbuch zur Geschichte des Deutschen Bundestages 1949 bis 1999, "
        "Kapitel 6.1 Wahl und Amtszeit der Bundeskanzler"
    ),
    url="https://www.bundestag.de/resource/blob/283210/datenhandbuch_1949_1999.zip",
    sha256="ba40c6ad0bbdbcd28eaef1c5d45ae1d1369867adf7dd498acaac7fa047656eca",
    read_in="49-99/Gesamt.pdf in the archive",
)
BOOK_VOTES = Source(
    title=(
        "Datenhandbuch zur Geschichte des Deutschen Bundestages 1949 bis 1999, "
        "Kapitel 6.14 Konstruktives Mißtrauensvotum"
    ),
    url=BOOK.url,
    sha256=BOOK.sha256,
    read_in=BOOK.read_in,
)
CHAPTER = Source(
    title=(
        "Datenhandbuch des Deutschen Bundestages, Kapitel 6.1 Wahl und Amtszeit der "
        "Bundeskanzler, Stand 6.5.2025, Fassung vom 14.01.2026"
    ),
    url=(
        "https://www.bundestag.de/resource/blob/196244/337bc817281c795f2a8bc2e7dce414a0/"
        "Kapitel_06_01_Wahl_und_Amtszeit_der_Bundeskanzler-data.pdf"
    ),
    sha256="ee22f40b483a28742789ac2200f342a30b713aeb4d4332f7784310c4d6db7e9d",
    read_in="",
)


@dataclass(frozen=True)
class Ballot:
    """One ballot as the source gives it. ``None`` is a count the source does not list."""

    cast: int
    yes: int
    no: int
    abstain: int | None = None
    invalid: int | None = None
    # the papers of the members for Berlin, counted beside the others: cast, yes, no, abstain
    berlin: tuple[int, int, int, int] | None = None


@dataclass(frozen=True)
class Election:
    """One election of a Bundeskanzler."""

    day: date
    sitting: int  # the sitting of the Bundestag in that term
    proposed: str  # the person proposed, as the source writes it
    needed: int  # the votes of the majority of the members, as the source gives it
    source: Source
    page: str
    ballots: tuple[Ballot, ...]
    matter: str = MATTER
    # who proposed the person, where it was not the Bundespräsident
    proposed_by: str = ""
    is_elected: bool = True  # whether the last ballot reached the votes needed


ELECTIONS = (
    Election(
        date(1949, 9, 15), 3, "Dr. Konrad Adenauer", 202, BOOK, "p. 1019",
        (Ballot(389, 202, 142, 44, 1),),
    ),
    Election(
        date(1953, 10, 9), 2, "Dr. Konrad Adenauer", 244, BOOK, "p. 1019",
        (Ballot(467, 305, 148, 14, None, (22, 11, 11, 0)),),
    ),
    Election(
        date(1957, 10, 22), 2, "Dr. Konrad Adenauer", 249, BOOK, "p. 1020",
        (Ballot(476, 274, 193, 9, None, (21, 8, 13, 0)),),
    ),
    Election(
        date(1961, 11, 7), 2, "Dr. Konrad Adenauer", 250, BOOK, "p. 1020",
        (Ballot(490, 258, 206, 26, None, (19, 8, 10, 1)),),
    ),
    Election(
        date(1963, 10, 16), 87, "Prof. Dr. Ludwig Erhard", 250, BOOK, "p. 1020",
        (Ballot(484, 279, 180, 24, 1, (20, 6, 12, 2)),),
    ),
    Election(
        date(1965, 10, 20), 2, "Prof. Dr. Ludwig Erhard", 249, BOOK, "p. 1021",
        (Ballot(487, 272, 200, 15, None, (22, 6, 15, 1)),),
    ),
    Election(
        date(1966, 12, 1), 77, "Dr. h. c. Kurt Georg Kiesinger", 249, BOOK, "p. 1021",
        (Ballot(473, 340, 109, 23, 1, (22, 16, 3, 3)),),
    ),
    Election(
        date(1969, 10, 21), 2, "Willy Brandt", 249, BOOK, "p. 1021",
        (Ballot(495, 251, 235, 5, 4, (22, 14, 8, 0)),),
    ),
    Election(
        date(1972, 4, 27), 183, "Dr. Rainer Barzel", 249, BOOK_VOTES, "p. 1231",
        (Ballot(260, 247, 10, 3, None, (11, 10, 1, 0)),),
        MATTER_SUCCESSOR, "the Fraktion of CDU/CSU (Drs. VI/3380)", is_elected=False,
    ),
    Election(
        date(1972, 12, 14), 2, "Willy Brandt", 249, BOOK, "p. 1022",
        (Ballot(493, 269, 223, 0, 1, (22, 13, 9, 0)),),
    ),
    Election(
        date(1974, 5, 16), 97, "Helmut Schmidt", 249, BOOK, "p. 1022",
        (Ballot(492, 267, 225, 0, None, (22, 13, 9, 0)),),
    ),
    Election(
        date(1976, 12, 15), 2, "Helmut Schmidt", 249, BOOK, "p. 1022",
        (Ballot(495, 250, 243, 1, 1, (22, 11, 11, 0)),),
    ),
    Election(
        date(1980, 11, 5), 2, "Helmut Schmidt", 249, BOOK, "p. 1023",
        (Ballot(491, 266, 222, 2, 1, (22, 11, 11, 0)),),
    ),
    Election(
        date(1982, 10, 1), 118, "Dr. Helmut Kohl", 249, BOOK, "p. 1023",
        (Ballot(495, 256, 235, 4, None, (21, 11, 10, 0)),),
        MATTER_SUCCESSOR, "the Fraktionen of CDU/CSU and FDP (Drs. 9/2004)",
    ),
    Election(
        date(1983, 3, 29), 2, "Helmut Kohl", 250, BOOK, "p. 1023",
        (Ballot(486, 271, 214, 1, None, (21, 11, 10, 0)),),
    ),
    Election(
        date(1987, 3, 11), 2, "Helmut Kohl", 249, BOOK, "p. 1024",
        (Ballot(487, 253, 225, 6, 3, (21, 13, 8, 0)),),
    ),
    Election(
        date(1991, 1, 17), 3, "Helmut Kohl", 332, CHAPTER, "p. 1 of 6",
        (Ballot(644, 378, 257, 9),),
    ),
    Election(
        date(1994, 11, 15), 2, "Helmut Kohl", 337, CHAPTER, "p. 2 of 6",
        (Ballot(671, 338, 333),),
    ),
    Election(
        date(1998, 10, 27), 2, "Gerhard Schröder", 335, CHAPTER, "p. 2 of 6",
        (Ballot(666, 351, 287, 27, 1),),
    ),
    Election(
        date(2002, 10, 22), 2, "Gerhard Schröder", 302, CHAPTER, "p. 3 of 6",
        (Ballot(599, 305, 292, 2, 0),),
    ),
    Election(
        date(2005, 11, 22), 2, "Angela Merkel", 308, CHAPTER, "p. 3 of 6",
        (Ballot(612, 397, 202, 12, 1),),
    ),
    Election(
        date(2009, 10, 28), 2, "Angela Merkel", 312, CHAPTER, "p. 4 of 6",
        (Ballot(612, 323, 285, 4, 0),),
    ),
    Election(
        date(2013, 12, 17), 4, "Angela Merkel", 316, CHAPTER, "p. 4 of 6",
        (Ballot(621, 462, 150, 9, 0),),
    ),
    Election(
        date(2018, 3, 14), 19, "Angela Merkel", 355, CHAPTER, "p. 5 of 6",
        (Ballot(692, 364, 315, 9, 4),),
    ),
    Election(
        date(2021, 12, 8), 5, "Olaf Scholz", 369, CHAPTER, "p. 5 of 6",
        (Ballot(707, 395, 303, 6, 3),),
    ),
    Election(
        date(2025, 5, 6), 2, "Friedrich Merz", 316, CHAPTER, "p. 6 of 6",
        (Ballot(621, 310, 307, 3, 1), Ballot(618, 325, 289, 1, 3)),
    ),
)  # fmt: skip


def check(election: Election) -> None:
    """Refuse an election whose typed counts do not add up.

    In every ballot the counts add up to the votes cast, also those of the members for
    Berlin. The last ballot reaches the votes needed, unless the election failed, and no
    earlier one does.

    Raises
    ------
    InputError
        If a sum is wrong. The message names the day and the ballot.
    """
    for number, ballot in enumerate(election.ballots, start=1):
        where = f"{election.day}, ballot {number}"
        counted = ballot.yes + ballot.no + (ballot.abstain or 0) + (ballot.invalid or 0)
        if counted != ballot.cast:
            raise InputError(f"{where}: the counts add up to {counted}, not {ballot.cast}")
        if ballot.berlin is not None and sum(ballot.berlin[1:]) != ballot.berlin[0]:
            raise InputError(f"{where}: the counts of the members for Berlin do not add up")
        is_deciding = number == len(election.ballots) and election.is_elected
        if (ballot.yes >= election.needed) != is_deciding:
            raise InputError(f"{where}: {ballot.yes} votes, {election.needed} needed")


def get_note(election: Election) -> str:
    """What the source says beside the counts: papers cast, invalid ones, votes needed."""
    parts = [f"{election.sitting}. Sitzung, {election.page}."]
    if election.proposed_by:
        parts.append(f"Proposed by {election.proposed_by}.")
    for number, ballot in enumerate(election.ballots, start=1):
        invalid = (
            "invalid ones not listed" if ballot.invalid is None else f"{ballot.invalid} invalid"
        )
        parts.append(f"Ballot {number}: {ballot.cast} votes cast, {invalid}.")
        if ballot.berlin is not None:
            cast, yes, no, abstain = ballot.berlin
            parts.append(
                f"Beside them the members for Berlin, who had no vote: {cast} cast, "
                f"{yes} yes, {no} no" + (f", {abstain} abstained." if abstain else ".")
            )
    parts.append(f"Votes needed, the majority of the members: {election.needed}.")
    return " ".join(parts)


def make(election: Election, archive: Path) -> Path:
    """Check one election and write its division. Returns the folder."""
    check(election)
    ballots = tuple(
        {
            option: count
            for option, count in (("yes", b.yes), ("no", b.no), ("abstain", b.abstain))
            if count is not None
        }
        for b in election.ballots
    )
    division = Division(
        body=BODY,
        day=election.day,
        matter=election.matter,
        subject=SUBJECTS[election.matter].format(proposed=election.proposed),
        options=("yes", "no", "abstain"),
        candidates=("yes",),
        ballots=ballots,
        is_secret=True,
    )
    source = election.source
    name = f"{election.day.isoformat()}-{ENDINGS[election.matter]}"
    target = archive / "divisions" / get_folder(BODY) / name
    if target.exists():
        shutil.rmtree(target)  # a record is written whole, never patched
    write_division(
        division,
        target,
        source={
            "publisher": "Deutscher Bundestag",
            "title": source.title,
            "url": source.url,
            "licence": LICENCE,
            "retrieved": RETRIEVED,
            "sha256": source.sha256,
            **({"read_in": source.read_in} if source.read_in else {}),
            "note": get_note(election),
        },
    )
    if read_division(target) != division:
        raise InputError(f"{target}: the division does not read back as written")
    return target


if __name__ == "__main__":
    archive = Path(__file__).resolve().parents[3]
    for election in ELECTIONS:
        target = make(election, archive)
        last = election.ballots[-1]
        print(  # noqa: T201
            f"{election.day}: {election.proposed}, {last.yes} of {last.cast} votes in ballot "
            f"{len(election.ballots)}, written to {target.relative_to(archive)}"
        )
