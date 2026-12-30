# Published result

`btw_ab49_datenbank_ergebnisse.csv`: Die Bundeswahlleiterin, eligible persons, voters, votes and seats of every
election to the Bundestag since 1949 per Land, <https://www.bundeswahlleiterin.de/dam/jcr/24d8e745-920d-431a-893a-12805bc7ef40/btw_ab49_datenbank_ergebnisse.csv>, retrieved
2026-12-30, SHA-256 `9efffc24b559679ade291d8da63462e5523b43ac62064e759737c3ae01418484`. The file is unchanged. Datenlizenz
Deutschland Namensnennung Version 2.0, <https://www.govdata.de/dl-de/by-2-0>.

The lines of the year 2017 are the result of this election. The seats in
the whole country, read from them by the maker, with the columns named as in the
file (BE: the members for Berlin, who until 1990 were not elected by the voters):

| Option | Listed as | Sitze einschl. Abgeordnete BE: Gesamt | Sitze einschl. Abgeordnete BE: Landesliste | Sitze einschl. Abgeordnete BE: Wahlkreis | Sitze ohne Abgeordnete BE: Gesamt | Sitze ohne Abgeordnete BE: Landesliste | Sitze ohne Abgeordnete BE: Wahlkreis |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `afd` | AfD | 94 | 91 | 3 | 94 | 91 | 3 |
| `cdu` | CDU | 200 | 15 | 185 | 200 | 15 | 185 |
| `csu` | CSU | 46 |  | 46 | 46 |  | 46 |
| `fdp` | FDP | 80 | 80 |  | 80 | 80 |  |
| `gruene` | GRÜNE | 67 | 66 | 1 | 67 | 66 | 1 |
| `linke` | Die Linke | 69 | 64 | 5 | 69 | 64 | 5 |
| `spd` | SPD | 153 | 94 | 59 | 153 | 94 | 59 |

`seats.csv` holds the seats per Land as the maker read them from these lines, with
the keys of the bundle: the Land, the option, its seats there, and how many of them
were won in a Wahlkreis and how many came from the list of the Land.

`btw17_sitzberechnung.pdf`: Der Bundeswahlleiter, Endgültige Sitzberechnung und Verteilung der Mandate bei der Bundestagswahl 2017, <https://www.bundeswahlleiterin.de/dam/jcr/dd81856b-7711-4d9f-98dd-91631ddbc37f/btw17_sitzberechnung.pdf>,
retrieved 2026-12-30, SHA-256 `763faba31a5dfb12c423c3be11fcda909c60a045eafcaf6b37fb09d4547fe979`. The file is unchanged. It is the
calculation of the seats step by step, and the source of the German population of the Länder.
