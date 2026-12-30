"""Turn the bundles of schema 3 into the bundle format of wahlwerk (schema 5).

Run it with ``uv run python makers/convert_schema3.py <old archive> <old golden tests>``,
or with old folders such as ``be/2026`` after them to convert only these.
For every election it reads the old bundle, writes the new one, reads the new one back
with the engine and compares the two count by count. Any difference stops the run.

What changes: the level of a unit and the party of an option leave the tally. The
level is now in ``units/electoral.csv``, built from the unit ids and the depths the
old bundle declared; the party is in ``options.csv``. No count is touched.
"""

from __future__ import annotations

import csv
import shutil
import sys
from datetime import date
from pathlib import Path

from wahlwerk.errors import InputError
from wahlwerk.io import Bundle, get_folder, read_bundle, write_bundle
from wahlwerk.model import Hierarchy, ListsPerUnit, Tally, TallyRow

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

OLD_COLUMNS = ["unit", "level", "kind", "section", "channel", "option", "party", "count"]

# old folder -> (body, day of the election, folder of the old golden test or None)
ELECTIONS: dict[str, tuple[str, date, str | None]] = {
    "be/2026": ("de.be.abgeordnetenhaus", date(2026, 9, 20), None),
    "mv/1990": ("de.mv.landtag", date(1990, 10, 14), None),
    "mv/1994": ("de.mv.landtag", date(1994, 10, 16), None),
    "mv/1998": ("de.mv.landtag", date(1998, 9, 27), None),
    "mv/2002": ("de.mv.landtag", date(2002, 9, 22), None),
    "mv/2006": ("de.mv.landtag", date(2006, 9, 17), None),
    "mv/2011": ("de.mv.landtag", date(2011, 9, 4), "de.landtag.mv.2011"),
    "mv/2016": ("de.mv.landtag", date(2016, 9, 4), "de.landtag.mv.2016"),
    "mv/2021": ("de.mv.landtag", date(2021, 9, 26), "de.landtag.mv.2021"),
    "mv/2026": ("de.mv.landtag", date(2026, 9, 20), None),
    "st/2021": ("de.st.landtag", date(2021, 6, 6), "de.landtag.st.2021"),
    "st/2026": ("de.st.landtag", date(2026, 9, 6), "de.landtag.st.2026"),
}

# Old folder -> who stood with a list per unit. The old format had no place for it, so it is
# read from the published workbook, which lies in as_found/ of the bundle.
LISTS: dict[str, tuple[ListsPerUnit, ...]] = {
    "be/2026": (
        ListsPerUnit(
            level="bezirk",
            parties=frozenset({"cdu", "spd", "linke", "heimat", "bergpartei"}),
            source="DL_BE_AGHBVV2026.xlsx, sheet AGH_Kandidaturen, column Art",
        ),
    ),
}

# files of an old golden test that are not the published result
FIXTURE_FILES = {"README.md", "election.toml", "electoral.csv", "options.csv", "tally.csv"}


def read_old_rows(path: Path) -> list[dict[str, str]]:
    """The rows of an old tally, each as a mapping from column to cell."""
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != OLD_COLUMNS:
            raise InputError(f"{path}: expected the columns {OLD_COLUMNS}, got {reader.fieldnames}")
        return list(reader)


def first_seen(values: list[str]) -> tuple[str, ...]:
    """The different non-empty values, in the order they first appear."""
    return tuple(dict.fromkeys(value for value in values if value))


def electoral_tree(rows: list[dict[str, str]], depths: dict[str, int]) -> Hierarchy:
    """The hierarchy the old unit ids spell out.

    ``depths`` gives, per level, how many dotted parts the id of such a unit has. The
    units above a counted unit are the beginnings of its id at the smaller depths.
    """
    level_at = {depth: level for level, depth in depths.items() if depth}
    units: dict[str, tuple[str, str | None]] = {}
    for row in rows:
        unit, level = row["unit"], row["level"]
        parts = unit.split(".")
        if level not in depths or depths[level] != len(parts):
            raise InputError(f"unit {unit!r} does not have the depth of its level {level!r}")
        parent: str | None = None
        for depth in sorted(d for d in level_at if d < len(parts)):
            above = ".".join(parts[:depth])
            known = units.setdefault(above, (level_at[depth], parent))
            if known != (level_at[depth], parent):
                raise InputError(f"unit {above!r} is placed in two ways: {known}")
            parent = above
        known = units.setdefault(unit, (level, parent))
        if known != (level, parent):
            raise InputError(f"unit {unit!r} is placed in two ways: {known}")
    return Hierarchy("electoral", units)


def read_tree(path: Path, name: str) -> Hierarchy:
    """A hierarchy the old bundle already kept as a file of its own."""
    with path.open(encoding="utf-8", newline="") as file:
        return Hierarchy(
            name,
            {row["unit"]: (row["level"], row["parent"] or None) for row in csv.DictReader(file)},
        )


def convert(
    old: Path, new: Path, body: str, day: date, made_from: str, lists: tuple[ListsPerUnit, ...]
) -> Bundle:
    """Write the old bundle in ``old`` as a new bundle in ``new`` and return it."""
    declared = tomllib.loads((old / "election.toml").read_text(encoding="utf-8"))
    rows = read_old_rows(old / "tally.csv")
    options: dict[str, str | None] = {}
    for row in rows:
        if not row["option"]:
            continue
        party = row["party"] or None
        if options.setdefault(row["option"], party) != party:
            raise InputError(f"{old}: option {row['option']!r} stands for two parties")
    hierarchies = {"electoral": electoral_tree(rows, declared["levels"])}
    for name in declared.get("hierarchies", {}):
        hierarchies[name] = read_tree(old / f"{name}.csv", name)
    bundle = Bundle(
        body=body,
        day=day,
        kinds=first_seen([row["kind"] for row in rows]),
        sections=first_seen([row["section"] for row in rows]),
        channels=first_seen([row["channel"] for row in rows]),
        tally=Tally(
            TallyRow(
                row["unit"],
                row["kind"],
                row["section"] or None,
                row["channel"] or None,
                row["option"] or None,
                int(row["count"]),
            )
            for row in rows
        ),
        options=options,
        hierarchies=hierarchies,
        lists=lists,
        source=declared["source"],
        build={
            "maker": "makers/convert_schema3.py",
            "made_from": made_from,
            "made_on": date.today(),
            "note": "Converted from the bundle of schema 3, not rebuilt from the published file.",
        },
    )
    write_bundle(bundle, new)
    if (old / "as_found").is_dir():
        shutil.copytree(old / "as_found", new / "as_found", dirs_exist_ok=True)
    return bundle


def compare(old: Path, new: Path) -> str:
    """Read the new bundle back and compare it with the old one, count by count."""
    rows = read_old_rows(old / "tally.csv")
    bundle = read_bundle(new)
    before = sorted(
        (r["unit"], r["kind"], r["section"], r["channel"], r["option"], int(r["count"]))
        for r in rows
    )
    after = sorted(
        (r.unit, r.kind, r.section or "", r.channel or "", r.option or "", r.count)
        for r in bundle.tally.rows
    )
    if before != after:
        raise InputError(f"{new}: the counts differ from {old}")
    electoral = bundle.hierarchies["electoral"]
    for row in rows:
        if electoral.get_level(row["unit"]) != row["level"]:
            raise InputError(f"{new}: unit {row['unit']!r} changed its level")
        if row["option"] and bundle.options[row["option"]] != (row["party"] or None):
            raise InputError(f"{new}: option {row['option']!r} changed its party")
    return (
        f"{len(after):>7} rows, {len(bundle.tally.get_units()):>5} units, "
        f"{bundle.tally.compute_total('votes'):>9} votes, hierarchies {sorted(bundle.hierarchies)}"
    )


def copy_official(golden: Path, new: Path) -> list[str]:
    """Copy the published result an old golden test compared with, byte for byte."""
    (new / "official").mkdir(exist_ok=True)
    copied = []
    for file in sorted(golden.iterdir()):
        if file.name not in FIXTURE_FILES and file.is_file():
            shutil.copyfile(file, new / "official" / file.name)
            copied.append(file.name)
    # the old README says where the published result comes from; keep that part
    text = (golden / "README.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    start = text.index("## Sources")
    end = text.index("\n## ", start + 1)
    (new / "official" / "README.md").write_text(
        "# Published result\n\n"
        "This note was written for the test of the first engine, which held the votes\n"
        "summed per constituency. The bundle beside it holds them per polling district.\n\n"
        + text[start:end].strip()
        + "\n",
        encoding="utf-8",
    )
    return copied


def main(old_archive: Path, old_golden: Path, only: set[str]) -> None:
    """Convert every election in :data:`ELECTIONS`, or those in ``only``, and report each."""
    unknown = sorted(only - set(ELECTIONS))
    if unknown:
        raise InputError(f"no old bundle {unknown}, known are {sorted(ELECTIONS)}")
    here = Path(__file__).resolve().parents[1]
    for folder, (body, day, golden) in ELECTIONS.items():
        if only and folder not in only:
            continue
        old = old_archive / "elections" / "de" / "landtag" / folder
        new = here / "elections" / get_folder(body) / day.isoformat()
        lists = LISTS[folder] if folder in LISTS else ()
        convert(old, new, body, day, f"elections/de/landtag/{folder}", lists)
        report = compare(old, new)
        official = copy_official(old_golden / golden, new) if golden else []
        print(f"{body} {day}: {report}, official {official}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), set(sys.argv[3:]))
