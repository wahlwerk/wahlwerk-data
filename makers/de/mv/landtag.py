"""Landtag elections in Mecklenburg-Vorpommern: the published CSV files as a bundle.

Run it with ``uv run python makers/de/mv/landtag.py <folder with the published files>``.

The Landeswahlleiter publishes ``l_wahlbezirke.csv``: cp1252, separated by semicolons,
some lines of preamble, then per Wahlbezirk four lines, Erststimme ``1`` and Zweitstimme
``2``, each in absolute numbers ``A`` and in per cent ``P``. Only the ``A`` lines are
read. ``l_wahlkreise.csv`` and ``l_gemeinden.csv`` are sums over it and are used to
check the result; ``l_mandate.csv`` is the published seats.

What the bundle says about a line:

- A Wahlbezirk numbered 900 or above is a Briefwahlbezirk; its votes have the channel
  ``brief``, all others ``urne``. A Briefwahlbezirk has no Wahlberechtigte of its own
  and gets no ``eligible`` row.
- An ``x`` means the party did not stand there and gives no row. A ``0`` gives a row.
- The Einzelbewerber of a Wahlkreis are published as one sum; they become one option
  without a party, ``de.mv.wk.<number>.einzelbewerber``.
- In Gemeinden that belong to an Amt the postal votes are counted per Amt. The source
  files them under a pseudo-Gemeinde of the Amt, which the bundle keeps as a Gemeinde.

This is the maker of the first engine (``csv_format.py``), ported to the new format
for the files as published since 2016. Each election is one :class:`Release`.
"""

from __future__ import annotations

import csv
import hashlib
import shutil
import sys
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from wahlwerk.errors import InputError
from wahlwerk.io import Bundle, get_folder, read_bundle, write_bundle
from wahlwerk.model import Hierarchy, Tally, TallyRow

Line = dict[str, str]
# what a count is of: kind, section, option
Key = tuple[str, str | None, str | None]

WAHLBEZIRKE, WAHLKREISE, GEMEINDEN, MANDATE = (
    "l_wahlbezirke.csv",
    "l_wahlkreise.csv",
    "l_gemeinden.csv",
    "l_mandate.csv",
)
SECTIONS = {"1": "erststimme", "2": "zweitstimme"}
ELIGIBLE, VOTERS = "Wahlberechtigte", "Wähler"
INVALID, VALID, SECTION = "Ungültige Stimmen", "Gültige Stimmen", "Erst-/Zweitstimme"
EINZELBEWERBER = "Einzelbewerber"
FIRST_BRIEF = 900
LAND = "99"  # the Wahlkreis number that l_wahlkreise.csv gives the whole Land


@dataclass(frozen=True)
class Release:
    """The published files of one election and what the maker needs to know of them."""

    day: date
    title: str
    base_url: str
    retrieved: date
    sha256: dict[str, str]  # file name -> checksum as retrieved
    parties: dict[str, str]  # column name -> party slug, in column order
    official_note: str  # where the published seats come from, for official/README.md


def read_lines(release: Release, path: Path) -> list[Line]:
    """The absolute lines of one published file, after checking its checksum."""
    data = path.read_bytes()
    found = hashlib.sha256(data).hexdigest()
    if found != release.sha256[path.name]:
        raise InputError(
            f"{path}: checksum {found} is not the one on record, {release.sha256[path.name]}"
        )
    text = data.decode("cp1252").splitlines()
    starts = [i for i, line in enumerate(text) if line.startswith("Berechnungsdatum;")]
    if not starts:
        raise InputError(f"{path}: no header line")
    reader = csv.reader(text[starts[0] :], delimiter=";")
    header = next(reader)
    expected = [ELIGIBLE, VOTERS, "Wahlbeteiligung", SECTION, INVALID, VALID]
    expected += [*release.parties, EINZELBEWERBER]
    if header[-len(expected) :] != expected:
        raise InputError(f"{path}: the count columns are {header}, expected {expected}")
    lines = []
    for number, cells in enumerate(reader, start=starts[0] + 2):
        if len(cells) != len(header):
            raise InputError(f"{path}, line {number}: {len(cells)} cells, not {len(header)}")
        line = dict(zip(header, cells, strict=True))
        if line["Ausgabe"] not in ("A", "P"):
            raise InputError(f"{path}, line {number}: Ausgabe is {line['Ausgabe']!r}")
        if line["Ausgabe"] == "A":
            lines.append(line)
    return lines


def count(line: Line, column: str) -> int:
    """The whole number in ``column`` of ``line``."""
    if not line[column].isdigit():
        raise InputError(f"column {column!r}: {line[column]!r} is not a count")
    return int(line[column])


def einzelbewerber(wahlkreis: int) -> str:
    """The option that stands for the Einzelbewerber of a Wahlkreis, summed."""
    return f"de.mv.wk.{wahlkreis:03d}.einzelbewerber"


def votes(release: Release, line: Line, wahlkreis: int | None) -> Iterator[tuple[Key, int]]:
    """The invalid votes and the votes per option of one line, which is one section.

    ``wahlkreis`` names the option of the Einzelbewerber column. On a line that sums
    several Wahlkreise it is ``None`` and the column is left out.
    """
    section = SECTIONS[line[SECTION]]
    yield ("invalid", section, None), count(line, INVALID)
    valid = 0
    for column in (*release.parties, EINZELBEWERBER):
        if line[column] == "x":
            continue
        number = count(line, column)
        valid += number
        if column != EINZELBEWERBER:
            yield ("votes", section, release.parties[column]), number
        elif section != "erststimme":
            if number != 0:
                raise InputError("Einzelbewerber cannot get Zweitstimmen")
        elif wahlkreis is not None:
            yield ("votes", section, einzelbewerber(wahlkreis)), number
    if valid != count(line, VALID):
        raise InputError(f"{VALID} {line[VALID]} is not the sum {valid} of the vote columns")


def paired(lines: list[Line], keys: tuple[str, ...], where: Path) -> Iterator[list[Line]]:
    """The lines two by two: the Erststimme and the Zweitstimme line of one area."""
    if len(lines) % 2:
        raise InputError(f"{where}: an odd number of lines")
    for first, second in zip(lines[::2], lines[1::2], strict=True):
        area = [first[key] for key in keys]
        if (first[SECTION], second[SECTION]) != ("1", "2") or area != [second[k] for k in keys]:
            raise InputError(f"{where}: {area} lacks its Erst- or Zweitstimme line")
        if (first[ELIGIBLE], first[VOTERS]) != (second[ELIGIBLE], second[VOTERS]):
            raise InputError(f"{where}: {area}: the two lines differ in {ELIGIBLE} or {VOTERS}")
        yield [first, second]


def is_brief(line: Line) -> bool:
    """Whether a line is a Briefwahlbezirk, told by its number."""
    return int(line["Wahlbezirk"]) >= FIRST_BRIEF


def unit_of(line: Line) -> str:
    """The unit id of a Wahlbezirk: Wahlkreis, Gemeinde and number keep it unique."""
    return (
        f"de.mv.wk.{int(line['Wahlkreis']):03d}.gem.{line['Gemeinde']}"
        f".wbz.{int(line['Wahlbezirk']):03d}"
    )


def tally_rows(release: Release, lines: list[Line], where: Path) -> list[TallyRow]:
    """The tally rows of ``l_wahlbezirke.csv``, in the order of the file."""
    rows: list[TallyRow] = []
    keys = ("Kreis", "Wahlkreis", "Amt", "Gemeinde", "Wahlbezirk")
    for pair in paired(lines, keys, where):
        unit, brief = unit_of(pair[0]), is_brief(pair[0])
        channel = "brief" if brief else "urne"
        if brief and count(pair[0], ELIGIBLE) != 0:
            raise InputError(f"{where}: {unit}: a Briefwahlbezirk with Wahlberechtigte")
        if not brief:
            rows.append(TallyRow(unit, "eligible", None, None, None, count(pair[0], ELIGIBLE)))
        rows.append(TallyRow(unit, "voters", None, channel, None, count(pair[0], VOTERS)))
        for line in pair:
            try:
                for (kind, section, option), number in votes(release, line, int(line["Wahlkreis"])):
                    rows.append(TallyRow(unit, kind, section, channel, option, number))
            except InputError as error:
                raise InputError(f"{where}: {unit}: {error}") from error
    return rows


def hierarchies(lines: list[Line], where: Path) -> dict[str, Hierarchy]:
    """The electoral and the administrative hierarchy, each down to the Wahlbezirke.

    The first is Land and Wahlkreis, the second Land, Kreis, Amt and Gemeinde.
    """
    electoral: dict[str, tuple[str, str | None]] = {"de.mv": ("land", None)}
    admin: dict[str, tuple[str, str | None]] = {"de.mv": ("land", None)}
    for line in lines:
        unit = unit_of(line)
        level = "briefwahlbezirk" if is_brief(line) else "wahlbezirk"
        wahlkreis = f"de.mv.wk.{int(line['Wahlkreis']):03d}"
        kreis = f"de.mv.krs.13{int(line['Kreis']):03d}"
        amt = f"de.mv.amt.13{int(line['Kreis']):03d}{int(line['Amt']):04d}"
        gemeinde = f"de.mv.gem.{line['Gemeinde']}"
        if not line["Gemeinde"].startswith(kreis[-5:]):
            raise InputError(f"{where}: {gemeinde} does not lie in {kreis}")
        electoral[wahlkreis] = ("wahlkreis", "de.mv")
        electoral[unit] = (level, wahlkreis)
        for child, entry in (
            (kreis, ("kreis", "de.mv")),
            (amt, ("amt", kreis)),
            (gemeinde, ("gemeinde", amt)),
            (unit, (level, gemeinde)),
        ):
            if admin.setdefault(child, entry) != entry:
                raise InputError(f"{where}: {child} is placed in two ways")
    return {
        "electoral": Hierarchy("electoral", electoral),
        "administrative": Hierarchy("administrative", admin),
    }


def check_sums(release: Release, bundle: Bundle, folder: Path) -> int:
    """Compare the bundle with every sum the other two files publish.

    The sums per Wahlkreis, for the Land and per Gemeinde must equal the published
    lines, and each area must have as many Wahlbezirke as the file says. Returns the
    number of areas compared.
    """
    electoral, admin = bundle.hierarchies["electoral"], bundle.hierarchies["administrative"]
    sums: dict[tuple[str, str], Counter[Key]] = {}
    units: dict[tuple[str, str], set[str]] = {}
    for row in bundle.tally.rows:
        wahlkreis = str(int(electoral.get_ancestor(row.unit, "wahlkreis").rsplit(".", 1)[1]))
        gemeinde = admin.get_ancestor(row.unit, "gemeinde").rsplit(".", 1)[1]
        single = row.option is not None and row.option.endswith(".einzelbewerber")
        for area in (("Wahlkreis", LAND), ("Wahlkreis", wahlkreis), ("Gemeinde", gemeinde)):
            units.setdefault(area, set()).add(row.unit)
            if single and area != ("Wahlkreis", wahlkreis):
                continue  # the Einzelbewerber option exists per Wahlkreis only
            sums.setdefault(area, Counter())[(row.kind, row.section, row.option)] += row.count
    compared = 0
    for name, field in ((WAHLKREISE, "Wahlkreis"), (GEMEINDEN, "Gemeinde")):
        path = folder / name
        for pair in paired(read_lines(release, path), (field,), path):
            area = (field, pair[0][field])
            found = len(units[area]) if area in units else 0
            if {pair[0]["Wahlbezirke insg."], pair[0]["Erf. Wahlbezirke"]} != {str(found)}:
                raise InputError(
                    f"{path}: {area}: {found} Wahlbezirke found, another number published"
                )
            alone = int(area[1]) if field == "Wahlkreis" and area[1] != LAND else None
            published: dict[Key, int] = {
                ("eligible", None, None): count(pair[0], ELIGIBLE),
                ("voters", None, None): count(pair[0], VOTERS),
            }
            for line in pair:
                published.update(votes(release, line, alone))
            ours = {key: number for key, number in sums[area].items() if number}
            if {key: number for key, number in published.items() if number} != ours:
                raise InputError(f"{path}: {area}: the published sums differ from the bundle")
            compared += 1
    return compared


def make(release: Release, folder: Path, archive: Path) -> None:
    """Read the published files in ``folder``, check them and write the bundle."""
    path = folder / WAHLBEZIRKE
    lines = read_lines(release, path)
    url = f"{release.base_url}/{WAHLBEZIRKE}"
    bundle = Bundle(
        body="de.mv.landtag",
        day=release.day,
        kinds=("eligible", "voters", "invalid", "votes"),
        sections=("erststimme", "zweitstimme"),
        channels=("urne", "brief"),
        tally=Tally(tally_rows(release, lines, path)),
        options={
            **{slug: slug for slug in release.parties.values()},
            **{
                einzelbewerber(int(line["Wahlkreis"])): None
                for line in lines
                if line[SECTION] == "1" and line[EINZELBEWERBER] != "x"
            },
        },
        hierarchies=hierarchies(lines, path),
        source={
            "publisher": "Der Landeswahlleiter Mecklenburg-Vorpommern",
            "title": release.title,
            "url": url,
            "licence": "keine Lizenz angegeben",
            "attribution": (
                f"(c) Der Landeswahlleiter Mecklenburg-Vorpommern; Datensatz: {url}; die Daten "
                "wurden geändert (in eine lange Tabelle je Wahlbezirk umgeformt)."
            ),
            "retrieved": release.retrieved,
            "sha256": release.sha256[WAHLBEZIRKE],
        },
        build={"maker": "makers/de/mv/landtag.py", "made_on": date.today()},
    )
    compared = check_sums(release, bundle, folder)
    # every input is checked before the old bundle goes
    mandate = folder / MANDATE
    if hashlib.sha256(mandate.read_bytes()).hexdigest() != release.sha256[MANDATE]:
        raise InputError(f"{mandate}: the checksum is not the one on record")
    target = archive / "elections" / get_folder(bundle.body) / release.day.isoformat()
    if target.exists():
        shutil.rmtree(target)  # a bundle is built whole, never patched
    write_bundle(bundle, target)
    (target / "as_found").mkdir()
    (target / "official").mkdir()
    for name in (WAHLBEZIRKE, WAHLKREISE, GEMEINDEN):
        shutil.copyfile(folder / name, target / "as_found" / name)
    shutil.copyfile(mandate, target / "official" / MANDATE)
    (target / "official" / "README.md").write_text(
        "# Published result\n\n" + release.official_note + "\n", encoding="utf-8", newline="\n"
    )
    back = read_bundle(target)
    if back.tally.rows != bundle.tally.rows or back.options != bundle.options:
        raise InputError(f"{target}: the bundle does not read back as written")
    print(  # noqa: T201
        f"{len(back.tally)} rows, {len(back.tally.get_units())} units, "
        f"{compared} published sums matched, written to {target}"
    )


BASE_2026 = "https://wahlen.mvnet.de/dateien/ergebnisse.2026/landtagswahl/csv"

Y2026 = Release(
    day=date(2026, 9, 20),
    title=(
        "Wahl zum Landtag von Mecklenburg-Vorpommern am 20. September 2026: "
        "endgültiges Ergebnis der Wahlbezirke (29.09.2026, 12:11:18 Uhr)"
    ),
    base_url=BASE_2026,
    retrieved=date(2026, 10, 27),
    sha256={
        WAHLBEZIRKE: "5c8cbd3d2874b927747d72d7701ff6e8549c1529417a8ef95b5263db83becda0",
        WAHLKREISE: "808b699932e798a7c7fae5c4566dddf36077e75f90aa7326fe04ba37bada58b3",
        GEMEINDEN: "2af186a7ee970d7445f58646e89f0633184d80e2ef02de7275d62b938521d536",
        MANDATE: "7b80fb3526ba8ddc673bcdbc7fa0231979702ba00f3dd588f133541cabd26f4e",
    },
    parties={
        "SPD": "spd",
        "AfD": "afd",
        "CDU": "cdu",
        "Die Linke": "linke",
        "GRÜNE": "gruene",
        "FDP": "fdp",
        "Tierschutzpartei": "tierschutzpartei",
        "FREIE WÄHLER": "fw",
        "Die PARTEI": "partei",
        "PIRATEN": "piraten",
        "ÖDP": "oedp",
        "Bündnis C": "buendnis-c",
        "BSW": "bsw",
        "Handwerker Partei Deutschland": "handwerker-partei-deutschland",
        # the Kommunistische Partei Deutschland founded in 1990, not the one banned in 1956
        "KPD": "kpd-1990",
        "PdF": "pdf",
        "Team Freiheit": "team-freiheit",
        "Volt": "volt",
        "WLD": "wld",
        "LfK": "lfk",
    },
    official_note=(
        "`l_mandate.csv`: Der Landeswahlleiter Mecklenburg-Vorpommern, *Mandate der Parteien*,\n"
        "endgültiges Ergebnis, computed on 29 September 2026,\n"
        f"<{BASE_2026}/l_mandate.csv>, retrieved 2026-10-27, SHA-256\n"
        "`7b80fb3526ba8ddc673bcdbc7fa0231979702ba00f3dd588f133541cabd26f4e`. The file is\n"
        "unchanged. No licence is stated, only the publisher's name."
    ),
)

if __name__ == "__main__":
    make(Y2026, Path(sys.argv[1]), Path(__file__).resolve().parents[3])
