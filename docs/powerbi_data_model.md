# Power BI report: data model (as built)

Status: **built** (decisions D28 and the Power BI review, approved with refinements).
- `src/11_powerbi_export.py` writes the data and checks it.
- `src/12_build_powerbi_project.py` generates the Power BI project in `powerbi/`.
- Validation evidence is in `reports/powerbi_validation.md`.

## 1. Design principles

1. **Two kinds of numbers, kept apart.**
   - *Dynamic descriptive measures* (counts, rates, lead-time percentiles) are computed
     in DAX from `FactItem`. They respond to the slicers on page 1.
   - *Precomputed statistical results* are computed in Python and loaded as finished
     rows: bootstrap intervals, flags, global ranks, robustness statuses, holdout coverage.
     DAX only selects and displays them and never re-aggregates them. An average of
     intervals or a P90 of P90s has no meaning.
   - Every page header states which kind it shows.
2. **Star schema.** All relationships are many-to-one and single-direction: the
   dimension filters the fact. There are no bidirectional relationships and no
   many-to-many.
3. **One percentile convention.** DAX `PERCENTILE.INC` gives the same type 7 result as
   pandas and the SQL views. Equal-document-weighted values (inverse-CDF, D27) are
   precomputed only.
4. **Reproducible inputs.**
   - Power Query reads only the CSVs from `src/11_powerbi_export.py`, from one folder
     set by the text parameter `DataFolder`.
   - The only transformations are header promotion and typing, with `en-US` number
     parsing.
5. **Guards instead of misleading numbers.** The rules below return BLANK (or a
   message) instead of a value:

| Guard | Rule | Applies to |
|---|---|---|
| `Sample adequate` | ≥ 30 lead-time items and ≥ 20 POs in the current filter (D12) | all dynamic percentiles and the planning spread |
| `One cell in context` | `HASONEVALUE ( VendorCell[CellKey] )` | every cell-level statistic and the selected rank |
| `COUNTROWS ( HoldoutPolicy ) = 1` | exactly one population × retro rule × policy × percentile row | every holdout value |
| `COUNTROWS ( HoldoutCategoryP90 ) = 1` | exactly one spend-area row | every per-category holdout value |

## 2. Tables

Exports go to `data/powerbi/`, which is git-ignored and rebuilt by step 11. The project
holds only definitions (TMDL, PBIR).

| Table | Kind | Grain (one row per …) | Rows |
|---|---|---|---|
| `FactItem` | fact, dynamic | Standard PO item | 220,186 |
| `DimSpendArea` | dimension | spend area | 19 |
| `DimVendor` | dimension | vendor (Standard items) | 1,376 |
| `DimDate` | date table | calendar day of PO creation | 382 |
| `VendorCell` | precomputed | vendor × spend-area cell in the bootstrap | 460 |
| `HoldoutPolicy` | precomputed | population × test-retro rule × policy family × percentile | 32 |
| `HoldoutCategoryP90` | precomputed | spend area (category P90 policy, all evaluable, retro excluded) | 15 |
| `HoldoutHorizon` | precomputed | spend area × percentile (frozen training horizon) | 60 |
| `CohortFunnel` | precomputed, fixed | funnel step (full dataset) | 6 |
| `RankingMethod` | disconnected helper | ranking criterion | 4 |
| `RefCategoryKPI` | hidden, validation | spend area (Python `category_kpis.csv`) | 19 |
| `_Measures` | measures only | — | 0 |

The export checks grains and keys, nulls, foreign keys, population counts and the
re-derived category percentiles. Those checks are logged in
`reports/tables/powerbi_export_checks.csv`.

## 3. Relationships

All single-direction, dimension to fact (one side filters the many side):

```
DimSpendArea[SpendArea] 1 ──> * FactItem, VendorCell, HoldoutCategoryP90, HoldoutHorizon, RefCategoryKPI
DimVendor[VendorID]     1 ──> * FactItem, VendorCell
DimDate[Date]           1 ──> * FactItem[POCreatedDate]
HoldoutPolicy, CohortFunnel, RankingMethod: no relationships
```

- `RefCategoryKPI` is related to `DimSpendArea`, so the validation matrix filters the
  Python reference by the same spend-area row as the DAX measures.
- There is deliberately **no** date relationship for `VendorCell` or the holdout
  tables: those results describe the fixed analysis period.

## 4. Slicer behaviour

| Slicer | Page | FactItem (dynamic) | VendorCell | Holdout tables |
|---|---|---|---|---|
| Spend area | 1, 2 | filters | filters | `HoldoutCategoryP90` would filter, but there is no slicer on page 3 |
| Sub-spend area (`FactItem[SubSpendArea]`) | **1 only** | filters within the selected spend areas | no effect | no effect |
| Vendor | 1 | filters | — | — |
| PO month | 1 | filters | no effect, by design | no effect |
| Ranking method (single-select) | 2 | — | chooses which precomputed global rank is shown and sorted | — |
| Population, retro rule (single-select) | 3 | — | — | filter `HoldoutPolicy` only |

- **Sub-spend and spend area.** Sub-spend values belong to one spend area, so the two
  slicers act as an AND. Selecting a spend area narrows which sub-spend selections
  return data.
- **Single-select slicers default to the primary analysis** (common population, retro
  excluded) through their sort-order columns.
- **Fixed and precomputed content is labelled.**
  - The cohort funnel says "fixed, full dataset" and "not filtered by any slicer".
  - Pages 2 and 3 carry a "Precomputed …" line in the header.
  - The rank column is titled "Global rank": it is the rank among the 86 candidates,
    and filtering by spend area hides rows but never re-ranks them.
- **Two holdout populations, kept separate.**
  - The holdout policy comparison uses the selected population (common population by
    default).
  - The per-category table is the broader "category P90 policy, all evaluable test
    lines" result. Its subtitle says it is not affected by the slicers.

## 5. Measures (68, in `_Measures`, grouped in display folders)

| Folder | Examples | Notes |
|---|---|---|
| 1 Descriptive (dynamic) | `Lead-time items`, `Lead time P50/P75/P90/P95 (days)`, `Planning spread (days)`, `Received rate`, `Deleted (no receipt) rate`, `Retroactive candidate rate`, `Multi-day receipt posting rate`, `Recorded value (EUR)`, `Sample note` | denominators unchanged: status and retro rates ÷ follow-up cohort; percentiles and posting/change rates over the lead-time cohort |
| 2 Supplier statistics (precomputed) | `Benchmark-adequate cells` (417), `Cells flagged slower/faster/longer horizon/wider spread`, `Illustrative global-null count`, `Excess horizon (days)`, `Excess horizon 95% CI`, `Sub-spend excess horizon (days)`, `Equal-PO excess horizon (days)`, `Global rank (selected method)` | counts of cells are valid aggregates; cell values are guarded by `One cell in context` |
| 3 Holdout (precomputed) | `Coverage, received only`, `Coverage, evaluable`, `Mean horizon (days)`, `Mean early/late deviation (days)`, `Unresolved lateness lower bound (days)`, `Category P90 coverage, …` | single-row guards |
| 9 Validation | `Category P50/P90/received-rate mismatches`, `Vendor-cell P90 mismatches`, DAX vs reference values and differences | used on the hidden validation page; a value blank on one side only counts as a mismatch |

Typical patterns:

```DAX
Lead time P90 (days) =
IF ( [Sample adequate],
     CALCULATE ( PERCENTILE.INC ( FactItem[LeadTimeDays], 0.9 ), FactItem[InLeadTimeCohort] = TRUE () ) )

Excess horizon (days) =
IF ( [One cell in context], SELECTEDVALUE ( VendorCell[ExcessHorizon] ) )

Global rank (selected method) =
VAR m = SELECTEDVALUE ( RankingMethod[RankingKey], "horizon_x_items" )
RETURN IF ( [One cell in context],
    SWITCH ( m,
        "horizon_x_items", SELECTEDVALUE ( VendorCell[GlobalRankHorizonXItems] ),
        "value_days",      SELECTEDVALUE ( VendorCell[GlobalRankValueDays] ),
        "horizon",         SELECTEDVALUE ( VendorCell[GlobalRankExcessHorizon] ),
        "spread",          SELECTEDVALUE ( VendorCell[GlobalRankExcessSpread] ) ) )
```

Measure descriptions (shown as tooltips in the Data pane) carry the definitions and
caveats, for example that recorded value is a prioritisation weight, not spend or loss.

## 6. Report pages

1. **Procurement overview** (dynamic):
   - slicers for spend area, sub-spend area, vendor and PO month;
   - a sample note and KPI cards;
   - P50/P90 by spend area and by PO month;
   - a spend-area KPI table;
   - the fixed cohort funnel.
2. **Supplier investigation and robustness** (precomputed):
   - flag counts on the 417 benchmark-adequate cells, with the illustrative global-null
     count;
   - an excess-median vs excess-spread scatter, coloured by profile;
   - the candidate table with global rank, excess P90 with CI, profile, sub-spend
     estimate and status, equal-PO estimate and status, and recorded value.
   - No robustness status hides a candidate.
3. **Historical planning-policy evaluation** (precomputed):
   - single-select population and retro-rule slicers;
   - a horizon vs coverage trade-off chart;
   - coverage by percentile;
   - the policy table;
   - the per-category P90 coverage table.
4. **Validation** (hidden in reading view): mismatch counts and the DAX vs Python matrix.

Page 3 also shows a highlighted historical finding, category P90 vs vendor-specific P95,
with a two-row comparison table that follows the population and retro-rule slicers.

Presentation-only calculated columns, used for display:
- `VendorCell[ProfileShort]`: flags detected, as a short label for `Profile`.
- `CohortFunnel[StepShort]`: short funnel step names.

Neither changes any number.

Deferred, as agreed: drill-through pages and custom visuals.

## 7. Files and Git

```
powerbi/ProcurementReliability.pbip
powerbi/ProcurementReliability.SemanticModel/  definition.pbism, .platform, definition/*.tmdl
powerbi/ProcurementReliability.Report/         definition.pbir, .platform, definition/**.json, StaticResources/
```

- Formats match what Power BI Desktop 2.161 writes for a new project: TMDL
  compatibility level 1606, PBIR report 3.5.0, page 2.2.0, visual container 2.13.0.
- Git-ignored:
  - `data/powerbi/`;
  - `**/.pbi/cache.abf`;
  - `**/.pbi/localSettings.json`;
  - `**/.pbi/unappliedChanges.json`;
  - `*.pbix`.
- `DataFolder` is committed as the placeholder
  `C:\path\to\procurement-reliability-analytics\data\powerbi\`. Each user sets the real
  path locally, ending with a path separator; see the README.
- `powerbi/.generated.json` records the SHA-256 of every generated file. Step 12 uses it
  to refuse overwriting a project that was edited after generation.
