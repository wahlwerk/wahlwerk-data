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

The file lists this election and its repeat in parts of Berlin on 11 February 2024 as one, the year 2021. The votes of these lines are those after the
repeat. The seats per Land are those of this election, 736 in all; only the seats
of the whole country 'einschl. Abgeordnete BE' are those after the repeat, 735.

`btw21_sitzberechnung.pdf`: Der Bundeswahlleiter, Endgültige Sitzberechnung und Verteilung der Mandate (Bundestagswahl 2021), <https://www.bundeswahlleiterin.de/dam/jcr/bf33c285-ee92-455a-a9c3-8d4e3a1ee4b4/btw21_sitzberechnung.pdf>,
retrieved 2026-12-30, SHA-256 `be2562538168c548b33bd6c946245184eee766d0e0e4357ab5a9cb28c5a6f280`. The file is unchanged. It is the
calculation of the seats step by step, and the source of the German population of the Länder.
