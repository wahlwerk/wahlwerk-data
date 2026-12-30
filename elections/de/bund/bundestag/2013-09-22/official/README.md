# Published result

`btw_ab49_datenbank_ergebnisse.csv`: Die Bundeswahlleiterin, eligible persons, voters, votes and seats of every
election to the Bundestag since 1949 per Land, <https://www.bundeswahlleiterin.de/dam/jcr/24d8e745-920d-431a-893a-12805bc7ef40/btw_ab49_datenbank_ergebnisse.csv>, retrieved
2026-12-30, SHA-256 `9efffc24b559679ade291d8da63462e5523b43ac62064e759737c3ae01418484`. The file is unchanged. Datenlizenz
Deutschland Namensnennung Version 2.0, <https://www.govdata.de/dl-de/by-2-0>.

The lines of the year 2013 are the result of this election. The seats in
the whole country, read from them by the maker, with the columns named as in the
file (BE: the members for Berlin, who until 1990 were not elected by the voters):

| Option | Listed as | Sitze einschl. Abgeordnete BE: Gesamt | Sitze einschl. Abgeordnete BE: Landesliste | Sitze einschl. Abgeordnete BE: Wahlkreis | Sitze ohne Abgeordnete BE: Gesamt | Sitze ohne Abgeordnete BE: Landesliste | Sitze ohne Abgeordnete BE: Wahlkreis |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `cdu` | CDU | 255 | 64 | 191 | 255 | 64 | 191 |
| `csu` | CSU | 56 | 11 | 45 | 56 | 11 | 45 |
| `gruene` | GRÜNE | 63 | 62 | 1 | 63 | 62 | 1 |
| `linke` | Die Linke | 64 | 60 | 4 | 64 | 60 | 4 |
| `spd` | SPD | 193 | 135 | 58 | 193 | 135 | 58 |

`seats.csv` holds the seats per Land as the maker read them from these lines, with
the keys of the bundle: the Land, the option, its seats there, and how many of them
were won in a Wahlkreis and how many came from the list of the Land.

`20131009_erl_sitzzuteilung.pdf`: Aktuelle Mitteilung des Bundeswahlleiters vom 09.10.2013, Erläuterung des neuen Verfahrens der Umrechnung von Wählerstimmen in Bundestagssitze, <https://www.bundeswahlleiterin.de/dam/jcr/d9a0da9b-f5d1-4043-8452-bf72ed9e86b2/20131009_erl_sitzzuteilung.pdf>,
retrieved 2026-12-30, SHA-256 `6dcd208f7fef7d5377fb236e942501261ff674f55a62ef0aa615678083f6106a`. The file is unchanged. It is the
calculation of the seats step by step, and the source of the German population of the Länder.
