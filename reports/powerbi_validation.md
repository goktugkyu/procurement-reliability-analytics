# Power BI report: validation

- Report: `powerbi/ProcurementReliability.pbip`.
- Data: `data/powerbi/`, written by `src/11_powerbi_export.py`.
- Environment: Power BI Desktop 2.161.732.0 (Microsoft Store), Windows 11. Tested 16 Dec 2026.

This record separates two kinds of evidence:
- **A. Automated checks:** they run without Power BI.
- **B. Checks executed in Power BI Desktop:** done by Claude Code through screen control
  and recorded with screenshots.

Section **C** lists what still needs your own confirmation.

## A. Automated checks (re-runnable)

| Check | How | Result |
|---|---|---|
| Export grains, unique keys, missing values, foreign keys, population counts, ranks, robustness statuses | `python src/11_powerbi_export.py`, 48 checks, log in `reports/tables/powerbi_export_checks.csv` | 48 / 48 passed |
| Category P50/P75/P90/P95 and received rate re-derived from exported rows vs validated KPI table | same script; a value missing on one side only fails the check | max difference 7.1e-15, 0 missing-value position mismatches |
| Vendor-cell P90 re-derived from exported rows vs bootstrap point estimate (460 cells) | same script, same rule | max difference 1.4e-14, 0 missing-value position mismatches |
| Export files match the manifest; population counts; booleans and dates parse; holdout primary row matches source; the numeric check fails on one-sided missing values | `tests/test_powerbi_export.py` (10 tests) | passed |
| Every visual field and every DAX column or measure reference exists in the model | `tests/test_powerbi_project.py` | passed |
| Relationships valid, single-direction, dimension-to-fact only | same | passed |
| Cell-level measures use the `HASONEVALUE ( VendorCell[CellKey] )` guard; percentiles use the sample guard; holdout values use single-row guards | same | passed |
| Sub-spend slicer only on page 1; ranking and holdout slicers single-select | same | passed |
| Cache, local settings and exported data are git-ignored | same | passed |
| Step 12 overwrite safeguard (refuses an existing project; refuses edited files even with `--overwrite`; ignores Desktop's `.pbi` files); DataFolder must end with a separator; DAX mismatch measures count one-sided blanks | same | passed |
| Full test suite | `python -m pytest -q` | 81 passed |

## B. Executed in Power BI Desktop

| # | Check | Observed | Result |
|---|---|---|---|
| 1 | Generated PBIP opens (TMDL model, PBIR report) | Opened without errors; four pages, eleven tables plus `_Measures` | pass |
| 2 | Data refresh from the `DataFolder` CSVs | *Refresh now* loaded all tables, with no type or load errors | pass |
| 3 | Dynamic DAX vs Python, by spend area (P50, P90, received rate) | Validation page: `Diff` columns 0.000000 for every spend area. **Category P50 / P90 / received-rate mismatches = 0 / 0 / 0** (tolerance 1e-6, all 19 spend areas; re-tested after blank-on-one-side values were made to count as mismatches) | pass |
| 4 | DAX vendor-cell P90 vs precomputed bootstrap point estimate | **Vendor-cell P90 mismatches = 0** of 460 cells | pass |
| 5 | Population counts in Power BI | Lead-time items 171,983; follow-up items 182,524; benchmark-adequate cells 417; candidates 86; vendor cells 460 | pass |
| 6 | Overall KPIs (page 1, no filters) | P50 10.1 d, P90 33.1 d, spread 23.0 d, received 95.1%, retroactive candidates 0.9%; lead-time cohort 48,168 POs | pass (equals pandas on the exported rows: P50 10.068, P90 33.072, 48,168 distinct POs) |
| 7 | Flag counts (page 2) | slower 184, faster 129, longer horizon 86, wider spread 16; illustrative global-null 10.4 | pass |
| 8 | Ranking selection | Default "Excess horizon × items" ranks 0555, 0167, 0162. Switching to "Value-days" re-sorts to Trading 0555, Trading 0673, TiO2 1085, Sales 0056, Trading 0269, the same as `GlobalRankValueDays` in the export | pass |
| 9 | Sample-adequacy guard | Spend area = Workforce Services (26 items, 17 POs): P50, P90 and spread show BLANK, the sample note says "Percentiles hidden". Rates still shown (93.1% received) | pass |
| 10 | Fixed funnel under filters | With the spend-area filter applied, the cohort funnel was unchanged (251,734 / 220,186 / 182,524 …) | pass |
| 11 | Holdout default selection | Common population, retro excluded. Category P90: 28.5 d, 90.0% received-only, 87.7% evaluable, 6.5% > 7 d late. Equals `holdout_policy_eval.csv` | pass |
| 12 | Holdout sensitivity selection | Retro retained: category P90 coverage 90.1% / 87.7%, equal to the retro-retained file. The per-category table (broader population) did not change, as intended | pass |
| 13 | Visual rendering | All 47 visuals on the four pages render. Screenshots: `reports/figures/powerbi/` | pass, with the cosmetic notes below |

Defects found and fixed during testing:
- **DAX variable name.** The mismatch measures used a variable named `dax`, which Power
  BI rejected as a syntax error. It was renamed to `daxValue`.
- **Card display units.** Cards abbreviated counts to "172K"; display units were set to
  none.
- **Totals rows.** These were removed from the precomputed tables, where a "Total" has
  no meaning.
- **Text cards.** The labels were shortened.

Each fix was regenerated and re-tested in Desktop.

Before committing, the DataFolder parameter was replaced by a placeholder. Tests B1–B13
used a local copy of the project with this checkout's path. The committed project is
identical apart from that one parameter value.

Cosmetic notes, not blocking:
- At the edit-view zoom, the candidate and policy tables need horizontal scrolling for
  their last columns.
- The cohort funnel's numbers column is narrow.
- Some card labels are clipped by a few pixels.

These are easiest to tune by hand in Desktop; see C5.

## B2. Re-check after the presentation polish (16 Dec 2026)

You confirmed in Desktop that the four mismatch counts were zero, that page 1 responds to
spend-area filtering, and that the ranking and holdout sensitivity selections work. Your saved
project was then polished by editing the PBIR/TMDL files directly; the generator was not re-run.

**Presentation-only model additions.** No measure, population, relationship or statistical
method changed. Two calculated text columns were added:
- `VendorCell[ProfileShort]` gives each profile a short label naming the flags detected
  ("Slower", "Slower + wider spread", "Longer P90 only", "None" …). Same meaning: a flag not
  listed was not detected, which does not show equality with peers.
- `CohortFunnel[StepShort]` gives short step names, sorted by `StepOrder`.

**Layout changes:**
- Explicit column widths on all tables; horizontal scrolling removed from the supplier and
  policy tables.
- Rebalanced heights. The funnel now sits next to the charts and the spend-area table is
  full width.
- Shorter subtitles and card captions.
- Percentile labels on the trade-off chart.
- A highlighted key-finding box plus a two-row comparison table (category P90 vs vendor P95:
  average horizon and both coverage denominators) on page 3. The box is labelled as a
  historical finding.
- The redundant "Showing" card was removed; the slicers show the selection.

Re-tested in Desktop after the polish:

| Check | Observed | Result |
|---|---|---|
| Open and refresh (including the new calculated columns) | no errors | pass |
| Validation page mismatch counts | P50 / P90 / received rate / vendor-cell P90 = 0 / 0 / 0 / 0; 460 cells, 171,983 and 182,524 items, 417 cells, 86 candidates | pass |
| Page 3 comparison table, primary selection | Category P90 28.5 d, 90.0% / 87.7%; vendor P95 27.4 d, 91.6% / 89.2%. Equals `holdout_policy_eval.csv` and the key-finding text | pass |
| Page 3 comparison table, retro retained | 28.6 d, 90.1% / 87.7% vs 27.7 d, 91.6% / 89.3%. Equals the retro-retained file | pass |
| Page 2 table and legend | short flag labels shown; no horizontal scroll | pass |
| Default slicer settings | Common population, retro excluded (primary), default ranking, all other slicers "All"; the report opens on page 1 | pass |
| Automated tests | `python -m pytest -q`: 81 passed | pass |

**Screenshots.** The final screenshots in `reports/figures/powerbi/` were taken in Desktop
with the side panes and ribbon collapsed, at 1429 × 791 px, the canvas size on this display.

**Remaining cosmetic limits:**
- Long tables (candidates, policies, spend areas) still scroll vertically.
- The spend-area bar chart shows about three categories at a time.
- Desktop shows "Sort / Filter" buttons on tables in edit view.

## C. Needs your manual confirmation

These checks were not done for you, or depend on your machine or judgement:

1. **Open and refresh on your side.**
   - Open `powerbi/ProcurementReliability.pbip`.
   - Set the **DataFolder** parameter to your `data\powerbi\` path, ending with a backslash
     (README, Power BI report, step 3).
   - If you see the yellow bar "Some of the tables have incomplete or no data", click
     **Refresh now**.
   - Confirm there are no errors.
2. **Validation page.**
   - Right-click the *Validation* tab and choose *Unhide*, or simply click the tab in
     edit view.
   - All four mismatch cards must show **0**.
3. **Cross-highlighting.**
   - On page 1, click a bar in "Typical wait …".
   - The other visuals should filter to that spend area. The cohort funnel must not change.
4. **Cell-level tooltips.**
   - On page 2, hover over a scatter point.
   - The tooltip should show items and excess horizon for that single cell.
5. **Layout polish.** Adjust column widths and card sizes to taste. Then use *File → Save*:
   - Desktop rewrites the PBIR/TMDL files.
   - Review the Git diff before committing.
   - Do not commit your local DataFolder path in `expressions.tmdl`.
   - `src/12_build_powerbi_project.py` refuses to overwrite the edited project, unless you
     add `--overwrite --discard-manual-edits`.
6. **Reading view.** Open the report in reading view and check that the Validation page
   is hidden there.
