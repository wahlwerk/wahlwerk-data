# Published result

`btw_ab49_datenbank_ergebnisse.csv`: Die Bundeswahlleiterin, eligible persons, voters, votes and seats of every
election to the Bundestag since 1949 per Land, <https://www.bundeswahlleiterin.de/dam/jcr/24d8e745-920d-431a-893a-12805bc7ef40/btw_ab49_datenbank_ergebnisse.csv>, retrieved
2026-12-30, SHA-256 `9efffc24b559679ade291d8da63462e5523b43ac62064e759737c3ae01418484`. The file is unchanged. Datenlizenz
Deutschland Namensnennung Version 2.0, <https://www.govdata.de/dl-de/by-2-0>.

The lines of the year 1953 are the result of this election. The seats in
the whole country, read from them by the maker, with the columns named as in the
file (BE: the members for Berlin, who until 1990 were not elected by the voters):

| Option | Listed as | Sitze einschl. Abgeordnete BE: Gesamt | Sitze einschl. Abgeordnete BE: Landesliste | Sitze einschl. Abgeordnete BE: Wahlkreis | Sitze ohne Abgeordnete BE: Gesamt | Sitze ohne Abgeordnete BE: Landesliste | Sitze ohne Abgeordnete BE: Wahlkreis |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `cdu` | CDU | 197 | 67 | 130 | 191 | 61 | 130 |
| `csu` | CSU | 52 | 10 | 42 | 52 | 10 | 42 |
| `dp` | DP | 15 | 5 | 10 | 15 | 5 | 10 |
| `fdp` | FDP | 53 | 39 | 14 | 48 | 34 | 14 |
| `gb-bhe` | GB/BHE | 27 | 27 |  | 27 | 27 |  |
| `spd` | SPD | 162 | 117 | 45 | 151 | 106 | 45 |
| `zentrum` | Zentrum | 3 | 2 | 1 | 3 | 2 | 1 |

`seats.csv` holds the seats per Land as the maker read them from these lines, with
the keys of the bundle: the Land, the option, its seats there, and how many of them
were won in a Wahlkreis and how many came from the list of the Land.
