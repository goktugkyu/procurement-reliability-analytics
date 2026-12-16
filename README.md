# Procurement Reliability & Supply Chain Intelligence

Order-to-receipt lead-time reliability analysis of a real purchase-to-pay event log
(BPI Challenge 2019, a Dutch coatings and paints multinational, purchase orders from 2018).

**Status:** Phase 2 KPI analysis reviewed and approved with refinements (D22–D28). Results: [`reports/kpi_results.md`](reports/kpi_results.md). Next: Power BI report (proposed model in [`docs/powerbi_data_model.md`](docs/powerbi_data_model.md)). Decisions: [`docs/decision_log.md`](docs/decision_log.md).

## Data, licence and attribution

This project uses the **BPI Challenge 2019** event log:
van Dongen, B.F. (2019). *BPI Challenge 2019*. 4TU.Centre for Research Data.
https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1,
licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

- The raw log is **not** redistributed in this repository; download instructions and the
  expected checksum are in [`data/README.md`](data/README.md).
- **Changes made:** the log was parsed to tables, filtered to analytical cohorts,
  enriched with derived flags, and aggregated into the KPI tables and figures under `reports/`.
  These derived outputs are adaptations of the original dataset and remain under CC BY 4.0
  with the attribution above. Vendor identifiers are the dataset's own anonymised IDs.
- No endorsement by the data publisher or the originating company is implied.

## Reproduce

Requires Python >= 3.12 (results produced with 3.13). Place the raw log as described in
[`data/README.md`](data/README.md); `01_parse_xes.py` stops if its SHA-256 does not match.

```
python -m venv .venv              # then activate: .venv\Scripts\activate (Windows) or source .venv/bin/activate
pip install -r requirements.txt
python src/01_parse_xes.py        # raw XES -> data/processed/{events,cases}.csv.gz (no filtering, ~1 min)
python src/02_inspect.py          # -> reports/phase1_inspection.md
python src/03_build_items.py      # -> data/processed/item_facts.csv.gz (all items, decisions as flags)
python src/04_validate_items.py   # -> reports/fact_table_validation.md
python src/05_sql_kpis.py         # SQLite views -> reports/tables/sql_kpi_*.csv (~2 min)
python src/06_kpis.py             # Python KPIs, SQL cross-check, sensitivity tables
python src/07_vendor_bootstrap.py primary          # ~4 min
python src/07_vendor_bootstrap.py retro_retained   # ~4 min (D8 sensitivity)
python src/08_holdout.py          # historical planning-policy evaluation (+ retro-retained sensitivity)
python src/09_rankings.py         # candidates, selectable rankings, robustness status for every candidate
python src/10_figures.py          # exploratory figures -> reports/figures/
python -m pytest -q tests         # unit + integration tests
```

All analytical rules (dates, thresholds, cancellation matching, status precedence)
are defined once in `src/prlib.py`.

## Layout

```
data/raw/          original download, read-only (git-ignored)
data/processed/    flat tables derived from raw (git-ignored)
src/               numbered, re-runnable scripts; prlib.py (rules), prstats.py (estimators)
sql/               SQLite KPI views
tests/             unit and integration tests (integration tests skip without processed data)
reports/           generated reports, KPI tables (tables/) and exploratory figures (figures/)
docs/              analytical decision log (D1-D28), Power BI data-model proposal
```

## AI-assisted development

This project was developed with AI assistance. Claude (Anthropic) helped draft code,
SQL, tests and documentation, first in Claude Chat and later in Claude Code; ChatGPT
(OpenAI) was used for independent review of the methodology, code and results.

The author defined the objectives, made and approved every analytical decision, and
reviewed all outputs before they were committed. Decisions, with their evidence and
approval status, are recorded in [`docs/decision_log.md`](docs/decision_log.md). Results
are reproducible from the raw data with the steps above, and the automated tests check
the key rules and estimators. The commit history was migrated from the original
workspace and does not reflect the original development timeline.
