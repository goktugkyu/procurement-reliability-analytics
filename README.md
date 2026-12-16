# Procurement Reliability & Supply Chain Intelligence

How reliable are supplier lead times, and how long a buffer should planners use? An
analysis of a real purchase-to-pay event log (BPI Challenge 2019: a Dutch coatings and
paints multinational, about 250,000 purchase-order lines from 2018), delivered as tested
Python/SQL analysis and a validated Power BI report.

![Procurement overview page of the Power BI report](reports/figures/powerbi/page1_overview.jpg)

## Business problem

Planners need to know how long an order takes from purchase order to recorded goods receipt,
and how much that varies, to set lead-time buffers. Procurement teams need to know which
suppliers need attention. Averages hide the risk, so this project looks at the **median**
(typical wait), the **90th percentile** (a planning horizon that covers 9 in 10 orders) and
the **spread** between them, per spend category and per vendor.

## Approach

- **One row per order line, explicit rules.** The raw event log is parsed and reduced to
  order lines with a documented lead-time definition (PO creation to the first valid recorded
  goods receipt), cohort rules and data-quality flags. 28 analytical decisions are recorded
  with their evidence in [`docs/decision_log.md`](docs/decision_log.md).
- **Two independent implementations.** The KPIs are computed in SQL (SQLite views) and in
  Python (pandas). They agree to within 6×10⁻¹⁴ across all categories and vendor cells.
- **Fair supplier comparison with uncertainty.** Each vendor is compared with the other vendors
  in the same spend area (leave-one-out peers). A document-level bootstrap (1,000 resamples)
  gives 95% intervals. Flags are treated as investigation candidates, not verdicts, and are
  checked for robustness (sub-category mix, weighting by purchase order).
- **Honest planning test.** Planning horizons are frozen on 1 July 2018 using only the data
  available then, and evaluated on later orders. Coverage is reported with two denominators:
  received orders only, and also counting unreceived orders past their horizon as misses.
- **Validated dashboard.** The Power BI report recomputes the descriptive KPIs in DAX. A
  hidden validation page checks them against the Python results; all mismatch counts are 0.

## Principal findings

All results are descriptive and historical; none are causal. Details:
[`reports/kpi_results.md`](reports/kpi_results.md).

- **Typical vs planning lead time.** Across 171,983 order lines, the median lead time is
  10.1 days and the P90 is 33.1 days, so a buffer based on the typical wait would miss many
  orders.
- **Categories differ more in predictability than in speed.** Trading & End Products has a
  7-day median but a 66-day P90; Titanium Dioxides is slow (65-day median) with a moderate spread.
- **Slower suppliers are common; less predictable ones are rare.** Of 417 vendor × spend-area
  cells with enough data, 184 have a median reliably above their peers, but only 16 have a
  reliably wider spread. About 10 per flag would be expected by chance alone.
- **86 supplier cells need a longer planning horizon than their peers.** How they are ranked
  matters (volume-based vs value-based priority agree only partly), so the report offers four
  ranking methods. Robustness checks qualify each candidate without removing any.
- **Vendor-specific P95 horizons look promising, historically.** On the common test population,
  vendor-specific P95 horizons covered 91.6% of received orders (89.2% counting unreceived
  orders as misses) with a 27.4-day average horizon, vs 90.0% (87.7%) and 28.5 days for the
  category P90. This is one decision date evaluated in hindsight, not a validated improvement.

## Dashboard

Power BI report (PBIP project in [`powerbi/`](powerbi/)), three pages plus a hidden validation page:

| Page | What it answers | Screenshot |
|---|---|---|
| Procurement overview (dynamic) | Lead time, planning horizon and receipt rates by spend area, vendor and month; small samples are hidden | [page 1](reports/figures/powerbi/page1_overview.jpg) |
| Supplier investigation | Which vendor cells are slower or less predictable than peers, ranked, with robustness status | [page 2](reports/figures/powerbi/page2_suppliers.jpg) |
| Planning-policy evaluation | How well category and vendor-specific horizons would have covered later orders | [page 3](reports/figures/powerbi/page3_holdout.jpg) |

Validation of the report against the Python/SQL results: [`reports/powerbi_validation.md`](reports/powerbi_validation.md).
Data model: [`docs/powerbi_data_model.md`](docs/powerbi_data_model.md).

**Tools:** Python (pandas, NumPy), SQL (SQLite), pytest, Power BI (DAX, Power Query, PBIP/TMDL/PBIR), Git.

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
python src/11_powerbi_export.py   # Power BI data -> data/powerbi/*.csv, with 48 validation checks
# Power BI: open the committed project in powerbi/ (see below). Step 12 is NOT part of a normal run:
# python src/12_build_powerbi_project.py   # generated the initial, unpolished project; refuses to overwrite powerbi/
python -m pytest -q tests         # unit + integration tests
```

All analytical rules (dates, thresholds, cancellation matching, status precedence)
are defined once in `src/prlib.py`.

## Open the Power BI report

Requires Power BI Desktop (free, Microsoft Store; tested with version 2.161).

1. Run the steps above up to `src/11_powerbi_export.py`. This writes the report data to `data/powerbi/`.
2. Open `powerbi/ProcurementReliability.pbip` in Power BI Desktop.
3. Point the report at your data. The committed project contains the placeholder
   `C:\path\to\procurement-reliability-analytics\data\powerbi\`, so the first refresh fails
   until you set it: *Home → Transform data (arrow) → Edit parameters*, set **DataFolder** to the full
   path of your `data\powerbi\` folder, **ending with a backslash** (for example
   `C:\Users\you\procurement-reliability-analytics\data\powerbi\`), click *OK*, then *Apply changes*.
   The backslash is required because file names such as `FactItem.csv` are appended to it.
4. Click **Refresh** (or *Refresh now* on the yellow bar). The same bar also appears as
   "calculated columns need to be manually refreshed"; *Refresh now* handles both.
5. Pages: *Procurement overview* (dynamic), *Supplier investigation*, *Planning-policy evaluation*
   (both precomputed) and a hidden *Validation* page, where all mismatch counts must be 0.

The project is stored as text (PBIP: TMDL model, PBIR report). Exported data and Desktop's local
`.pbi/` folders (including `cache.abf` and `localSettings.json`) are git-ignored. Saving in Desktop writes your local DataFolder path into
`expressions.tmdl`: do not commit that line (restore it with `git checkout -- <file>` or reset the
parameter to the placeholder before committing).

**Initial vs final version.** `src/12_build_powerbi_project.py` (step 12) generated the *initial*
report: model, measures, pages and a first layout. That layout was then polished, checked in Power BI
Desktop and committed. The committed project in `powerbi/` is the **final presentation version** and
the source of truth; the generator does not reproduce it and is kept only as a record of how the
project was created. It refuses to write over an existing
project unless `--overwrite` is given, and even then refuses if any file was changed after generation
(for example by saving in Desktop), unless `--discard-manual-edits` is added. Its `--data-folder`
option sets the DataFolder value for local use.

## Layout

```
data/raw/          original download, read-only (git-ignored)
data/processed/    flat tables derived from raw (git-ignored)
src/               numbered, re-runnable scripts; prlib.py (rules), prstats.py (estimators)
sql/               SQLite KPI views
tests/             unit and integration tests (integration tests skip without processed data)
reports/           generated reports, KPI tables (tables/) and exploratory figures (figures/)
docs/              analytical decision log (D1-D28), Power BI data model
powerbi/           Power BI project (PBIP: TMDL semantic model + PBIR report, no data)
```

## AI-assisted development

This project was developed with AI assistance. Claude (Anthropic) helped draft code,
SQL, tests and documentation, first in Claude Chat and later in Claude Code; ChatGPT
(OpenAI) was used for independent review of the methodology, code and results.

The author's role was to define the objectives, review the methodology, approve the
analytical decisions and interpret the results. The author did not independently write
or exhaustively verify every line of the implementation; correctness rests on the
recorded decisions, the automated tests and the validation reports. Decisions, with their evidence and
approval status, are recorded in [`docs/decision_log.md`](docs/decision_log.md). Results
are reproducible from the raw data with the steps above, the automated tests check the
key rules and estimators, and the Power BI calculations are compared with the Python and
SQL results in [`reports/powerbi_validation.md`](reports/powerbi_validation.md). The commit history was migrated from the original
workspace and does not reflect the original development timeline.
