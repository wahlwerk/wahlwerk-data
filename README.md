# wahlwerk-data

The archive of [wahlwerk](https://github.com/wahlwerk/wahlwerk): published election
results as bundles, each with its source, its licence and the checksum of the published
file.

## Bundles

| Folder | Election | Result | Counted per | Rows |
| --- | --- | --- | --- | --- |
| `elections/de/be/abgeordnetenhaus/1990-12-02/` | Abgeordnetenhaus von Berlin | final, Zweitstimmen only | Wahlbezirk | 38373 |
| `elections/de/be/abgeordnetenhaus/1995-10-22/` | Abgeordnetenhaus von Berlin | final | Wahlbezirk | 85887 |
| `elections/de/be/abgeordnetenhaus/1999-10-10/` | Abgeordnetenhaus von Berlin | final | Wahlbezirk | 77243 |
| `elections/de/be/abgeordnetenhaus/2001-10-21/` | Abgeordnetenhaus von Berlin | final | Wahlbezirk | 64824 |
| `elections/de/be/abgeordnetenhaus/2006-09-17/` | Abgeordnetenhaus von Berlin | final | Wahlbezirk | 100772 |
| `elections/de/be/abgeordnetenhaus/2011-09-18/` | Abgeordnetenhaus von Berlin | final | Wahlbezirk | 68048 |
| `elections/de/be/abgeordnetenhaus/2016-09-18/` | Abgeordnetenhaus von Berlin | final | Wahlbezirk | 71989 |
| `elections/de/be/abgeordnetenhaus/2021-09-26/` | Abgeordnetenhaus von Berlin | final, repeated in 2023 | Wahlbezirk | 167042 |
| `elections/de/be/abgeordnetenhaus/2023-02-12/` | Abgeordnetenhaus von Berlin, repeat of the election of 2021 | final | Wahlbezirk | 162784 |
| `elections/de/be/abgeordnetenhaus/2026-09-20/` | Abgeordnetenhaus von Berlin | final | Wahlbezirk | 113077 |
| `elections/de/mv/landtag/1990-10-14/` | Landtag Mecklenburg-Vorpommern | final, without Briefwahl | Gemeinde | 19440 |
| `elections/de/mv/landtag/1994-10-16/` | Landtag Mecklenburg-Vorpommern | final | Wahlbezirk | 49908 |
| `elections/de/mv/landtag/1998-09-27/` | Landtag Mecklenburg-Vorpommern | final | Wahlkreis | 818 |
| `elections/de/mv/landtag/2002-09-22/` | Landtag Mecklenburg-Vorpommern | final | Wahlbezirk | 55086 |
| `elections/de/mv/landtag/2006-09-17/` | Landtag Mecklenburg-Vorpommern | final | Wahlbezirk | 59170 |
| `elections/de/mv/landtag/2011-09-04/` | Landtag Mecklenburg-Vorpommern | final | Wahlbezirk | 55695 |
| `elections/de/mv/landtag/2016-09-04/` | Landtag Mecklenburg-Vorpommern | final | Wahlbezirk | 53491 |
| `elections/de/mv/landtag/2021-09-26/` | Landtag Mecklenburg-Vorpommern | final | Wahlbezirk | 73091 |
| `elections/de/mv/landtag/2026-09-20/` | Landtag Mecklenburg-Vorpommern | final | Wahlbezirk | 59448 |
| `elections/de/st/landtag/2021-06-06/` | Landtag von Sachsen-Anhalt | final | Wahlbezirk | 88921 |
| `elections/de/st/landtag/2026-09-06/` | Landtag von Sachsen-Anhalt | final | Wahlbezirk | 69946 |
| `elections/uk/union/commons/2010-05-06/` | House of Commons, general election | final | constituency | 5450 |
| `elections/uk/union/commons/2015-05-07/` | House of Commons, general election | final | constituency | 5271 |
| `elections/uk/union/commons/2017-06-08/` | House of Commons, general election | final | constituency | 4604 |
| `elections/uk/union/commons/2019-12-12/` | House of Commons, general election | final | constituency | 4620 |
| `elections/uk/union/commons/2024-07-04/` | House of Commons, general election | final | constituency | 5815 |

The folders follow the key of the body: `de.st.landtag` lies in `de/st/landtag/`, country
first, then the Land (`bund` for the whole country; `union` for the United Kingdom as a
whole), then the body and the day of the election. `wahlwerk.io.get_folder` turns a key into that path. The terms, the votes in the
chamber and the [law texts](laws/README.md) are sorted in the same way.

## Terms and votes in the chamber

| Folder | What it holds |
| --- | --- |
| `terms/de/st/landtag/2021-06-06/` | The members of the 8th Landtag: who won each of the 97 seats, the eight who left, who could follow, and who was in which Fraktion from when. |
| `divisions/de/st/landtag/2021-09-16-ministerpraesident/` | Election of the Ministerpräsident, two ballots. |
| `divisions/de/st/landtag/2026-04-23-parlamentsreform/` | A change of the Verfassung, by roll call. |
| `divisions/de/st/landtag/2026-05-20-aenderungsantrag-gruene/` | A motion, with the vote of every member by name. |
| `divisions/de/st/landtag/2026-12-08-ministerpraesident/` | Election of the Ministerpräsident, two ballots. |

The members and the vote by name are built by `makers/de/st/landtag_2021_term.py`. It
compares the two: the record of the vote names exactly the 97 members the engine finds
for that day. The Fraktionen have the sizes the Landtag reports for the beginning and the
end of the term.

## What a bundle holds

```
elections/de/st/landtag/2021-06-06/
  election.toml     body, day, the kinds, sections and channels used, source, how it was built
  tally.csv         unit,kind,section,channel,option,count
  options.csv       option,party
  units/            one file per hierarchy: unit,level,parent
  winners.csv       only for 1990 in Berlin: how many Wahlkreise each party won per Bezirk
  official/         the published seats, byte for byte, where on record
  as_found/         the published files, byte for byte, where kept
```

The format is described in the engine,
[docs/bundle.md](https://github.com/wahlwerk/wahlwerk/blob/main/docs/bundle.md), and
read with `wahlwerk.io.read_bundle(path)`, which checks everything once and names file
and row when it refuses something.

## How the bundles were made

The makers are sorted like the archive, by country and Land: `makers/de/mv/landtag.py`
builds the elections in `elections/de/mv/landtag/`.

Eleven were converted on 2026-12-30 from the earlier format by
`makers/convert_schema3.py`, which compared old and new count by count. They were not
rebuilt from the published files. Mecklenburg-Vorpommern 2026 was built from the
published final result by `makers/de/mv/landtag.py`, which checks the checksums of the
files and compares the bundle with every sum the publisher gives per Wahlkreis, per
Gemeinde and for the Land. Each `election.toml` names its maker in `[build]`.

The nine elections to the Abgeordnetenhaus von Berlin from 1990 to 2023 were built by
`makers/de/be/abgeordnetenhaus.py` from the workbooks of the Amt für Statistik
Berlin-Brandenburg, which are kept in `as_found/`. The maker checks the checksum and the
number of lines of each workbook and that every line adds up, and it compares the sums
over the Land with the final report of the Landeswahlleiter. The workbooks write `0` both
for no votes and for a party that did not stand; the note in `[build]` says how each
bundle tells the two apart. For 1990 the Erststimmen are not published per Wahlbezirk. The Wahlkreise won stand in
`winners.csv`, typed in from the report on 1990; those of the PDS are the ones that were left.
Run on the workbook of 2026, the maker gives the counts of the converted bundle of 2026,
row for row. That bundle calls a Briefwahlbezirk `wbz`, the nine new ones `bwbz`, because
until 2001 a Briefwahlbezirk can carry the number of a Wahlbezirk.

The bundle says which parties stood with Bezirkslisten (`[[lists]]` in `election.toml`). For
2021, 2023 and 2026 this is read from the sheet `AGH_Kandidaturen` of the workbook, for the
elections from 1990 to 2016 it is typed in from the reports. For 1990 to 2001 only the parties
that got seats are named there, so a party without seats is not on record.

The seats of these nine elections are typed in from the final reports of the
Landeswahlleiter and stand in `official/README.md`, with the report and the page they
were read on. The report itself is kept in `official/` for 1999, 2016, 2021 and 2023,
whose imprints allow passing it on (reprint with the source named, or CC BY 3.0 DE). For
1990 and 1995 the imprint states no terms, for 2001 and 2006 it asks for consent before
electronic distribution, and for 2011 it allows extracts only; those folders name the
report, its address and its checksum.

```bash
uv sync
uv run python makers/convert_schema3.py <old archive> <old golden tests>
uv run python makers/de/mv/landtag.py <folder with the published files>
uv run python makers/de/be/abgeordnetenhaus.py <folder with the workbooks and reports>
uv run python makers/de/st/landtag_2021_term.py <list of candidates.pdf> <113stzg.pdf>
```

## Parties

`parties/de/de.bund.json` lists parties that have stood in German elections, by slug.

## Places

`places/de/de.be.json` names the Bezirke of Berlin, before and since the reform of 2001.
`places/uk/uk.union.json` names the countries, the regions and the constituencies of the
United Kingdom, those of 2010 to 2019 and those of 2024. The bundles of the House of Commons
have two hierarchies: `electoral` groups the constituencies by country, `regional` by the
twelve regions, which are the nine regions of England, Scotland, Wales and Northern Ireland.

## Licence

The code is under the licence in `LICENSE`. Each bundle keeps the licence of its
source, recorded in its `election.toml`. The sources for Mecklenburg-Vorpommern state
no licence.
