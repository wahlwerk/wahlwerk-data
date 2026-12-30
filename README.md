# wahlwerk-data

The archive of [wahlwerk](https://github.com/wahlwerk/wahlwerk): published election
results as bundles, each with its source, its licence and the checksum of the published
file.

## Bundles

| Folder | Election | Result | Counted per | Rows |
| --- | --- | --- | --- | --- |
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

The folders follow the key of the body: `de.st.landtag` lies in `de/st/landtag/`, country
first, then the Land (`bund` for the whole country), then the body and the day of the
election. `wahlwerk.io.get_folder` turns a key into that path. The terms, the votes in the
chamber and the [law texts](laws/README.md) are sorted in the same way.

## Terms and votes in the chamber

| Folder | What it holds |
| --- | --- |
| `terms/de/st/landtag/2021-06-06/` | The members of the 8th Landtag: who won each of the 97 seats, the eight who left, who could follow, and who was in which Fraktion from when. |
| `divisions/de/st/landtag/2021-09-16-ministerpraesident/` | Election of the Ministerpräsident, two ballots. |
| `divisions/de/st/landtag/2026-04-23-parlamentsreform/` | A change of the Verfassung, by roll call. |
| `divisions/de/st/landtag/2026-05-20-aenderungsantrag-gruene/` | A motion, with the vote of every member by name. |
| `divisions/de/st/landtag/2026-12-08-ministerpraesident/` | Election of the Ministerpräsident, two ballots. |

The members and the vote by name are built by `makers/de_st_landtag_2021_term.py`. It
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
  official/         the published seats, byte for byte, where on record
  as_found/         the published files, byte for byte, where kept
```

The format is described in the engine,
[docs/bundle.md](https://github.com/wahlwerk/wahlwerk/blob/main/docs/bundle.md), and
read with `wahlwerk.io.read_bundle(path)`, which checks everything once and names file
and row when it refuses something.

## How the bundles were made

Eleven were converted on 2026-12-30 from the earlier format by
`makers/convert_schema3.py`, which compared old and new count by count. They were not
rebuilt from the published files. Mecklenburg-Vorpommern 2026 was built from the
published final result by `makers/de_mv_landtag.py`, which checks the checksums of the
files and compares the bundle with every sum the publisher gives per Wahlkreis, per
Gemeinde and for the Land. Each `election.toml` names its maker in `[build]`.

```bash
uv sync
uv run python makers/convert_schema3.py <old archive> <old golden tests>
uv run python makers/de_mv_landtag.py <folder with the published files>
uv run python makers/de_st_landtag_2021_term.py <list of candidates.pdf> <113stzg.pdf>
```

## Parties

`parties/de/de.bund.json` lists parties that have stood in German elections, by slug.

## Licence

The code is under the licence in `LICENSE`. Each bundle keeps the licence of its
source, recorded in its `election.toml`. The sources for Mecklenburg-Vorpommern state
no licence.
