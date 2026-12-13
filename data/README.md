# Data

Nothing in `data/raw/` or `data/processed/` is version-controlled (see `.gitignore`).

## Raw data (not redistributed here)

BPI Challenge 2019 event log, version 1.

- Citation: van Dongen, B.F. (2019). *BPI Challenge 2019*. 4TU.Centre for Research Data.
  https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1
- Licence: Creative Commons Attribution 4.0 International (CC BY 4.0),
  https://creativecommons.org/licenses/by/4.0/
- Download the zipped XES log from the DOI landing page and save it as
  `data/raw/BPI_Challenge_2019.xes.gz`.
- Expected SHA-256: `43edc7abe7b53c75f53f91b6720ba20878de8a3216b5202ae22a0442b92e9c9a`

## Processed data (regenerated locally)

`python src/01_parse_xes.py` and `python src/03_build_items.py` write
`data/processed/events.csv.gz`, `cases.csv.gz` and `item_facts.csv.gz`.
`python src/05_sql_kpis.py` writes `data/processed/kpi.sqlite`.
The integration tests skip until these files exist.
