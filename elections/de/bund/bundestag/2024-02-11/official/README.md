# Published result

`btw_ab49_datenbank_ergebnisse.csv`: Die Bundeswahlleiterin, eligible persons, voters, votes and seats of every
election to the Bundestag since 1949 per Land, <https://www.bundeswahlleiterin.de/dam/jcr/24d8e745-920d-431a-893a-12805bc7ef40/btw_ab49_datenbank_ergebnisse.csv>, retrieved
2026-12-30, SHA-256 `9efffc24b559679ade291d8da63462e5523b43ac62064e759737c3ae01418484`. The file is unchanged. Datenlizenz
Deutschland Namensnennung Version 2.0, <https://www.govdata.de/dl-de/by-2-0>.

The lines of the year 2021 are the result of this election. The seats in
the whole country, read from them by the maker, with the columns named as in the
file (BE: the members for Berlin, who until 1990 were not elected by the voters):

| Option | Listed as | Sitze einschl. Abgeordnete BE: Gesamt | Sitze einschl. Abgeordnete BE: Landesliste | Sitze einschl. Abgeordnete BE: Wahlkreis | Sitze ohne Abgeordnete BE: Gesamt | Sitze ohne Abgeordnete BE: Landesliste | Sitze ohne Abgeordnete BE: Wahlkreis |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `afd` | AfD | 83 | 67 | 16 | 83 | 67 | 16 |
| `cdu` | CDU | 152 | 54 | 98 | 152 | 54 | 98 |
| `csu` | CSU | 45 |  | 45 | 45 |  | 45 |
| `fdp` | FDP | 91 | 91 |  | 92 | 92 |  |
| `gruene` | GRÜNE | 118 | 102 | 16 | 118 | 102 | 16 |
| `linke` | Die Linke | 39 | 36 | 3 | 39 | 36 | 3 |
| `spd` | SPD | 206 | 85 | 121 | 206 | 85 | 121 |
| `ssw` | SSW | 1 | 1 |  | 1 | 1 |  |

`seats.csv` holds the seats per Land as the maker read them from these lines, with
the keys of the bundle: the Land, the option, its seats there, and how many of them
were won in a Wahlkreis and how many came from the list of the Land.

For this election the lines give the seats per Land as they were before the repeat. `seats.csv`
is therefore not read from them but from the seat calculation after the repeat,
`w-btw21_sitzberechnung.pdf` (6.1.5 and 6.1.6), through `makers/de/bund/seats_2024-02-11.csv`.
For every party they add up to the seats of the whole country 'einschl. Abgeordnete BE'
of the lines.

`w-btw21_sitzberechnung.pdf`: Die Bundeswahlleiterin, Endgültige Sitzberechnung und Verteilung der Mandate (Bundestagswahl 2021 after the repeat of 11 February 2024), <https://www.bundeswahlleiterin.de/dam/jcr/7e8265c5-5c5e-458f-9700-8a05858091aa/w-btw21_sitzberechnung.pdf>,
retrieved 2026-12-30, SHA-256 `f94aa05af6a1ca52347eae5c5d8da7449466934f1243ede6d4eb9fe9e55a107b`. The file is unchanged. It is the
calculation of the seats step by step, and the source of the German population of the Länder.
