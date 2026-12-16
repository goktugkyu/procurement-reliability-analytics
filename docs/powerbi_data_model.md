# Power BI report: proposed data model (for review, not built)

Status: **proposal**. Nothing in Power BI is built yet. After review, the export
script (`src/11_powerbi_export.py`) and the report are built in that order.

## 1. Design principles

1. **Two kinds of numbers, kept apart.**
   - *Descriptive measures* (counts, rates, percentiles of lead time) are computed
     **dynamically in DAX** from the item table, so they respond to every slicer.
   - *Statistical results* (bootstrap intervals, flags, rankings, robustness status,
     holdout coverage) are **precomputed in Python** and loaded as finished rows.
     DAX only filters and displays them; it never re-aggregates them (an average of
     excess horizons across cells, or a P90 of P90s, has no meaning).
   Every visual title or tooltip says which kind it shows.
2. **Star schema.** Facts at one stated grain; shared dimensions (spend area, vendor,
   date). All relationships are many-to-one, **single direction**, from fact to
   dimension. No bidirectional filters, no many-to-many.
3. **One percentile convention.** DAX `PERCENTILE.INC` = linear interpolation (type 7)
   = pandas default = the SQL views. Equal-document-weighted percentiles (inverse-CDF,
   D27) cannot be reproduced reliably in DAX and are shown only as precomputed values.
4. **Reproducible inputs.** Power BI reads only CSVs written by
   `src/11_powerbi_export.py`, from one folder set by a Power Query parameter
   `DataFolder`. No manual edits in Power Query beyond type setting.
5. **Small-sample guard.** Dynamic percentiles return BLANK when the current filter
   leaves fewer than 30 items or 20 purchase documents (the D12 rule), so slicing to
   a vendor-month never shows an unstable P90 as a fact.

## 2. Tables

Large exports go to `data/powerbi/` (git-ignored). Small precomputed tables are also
in `reports/tables/`, so the committed results stay the single source.

| Table | Kind | Grain (one row per …) | Rows (approx.) | Source |
|---|---|---|---|---|
| `FactItem` | fact, dynamic | Standard purchase-order item | 220,186 | `item_facts.csv.gz` (Standard items, selected columns) |
| `DimSpendArea` | dimension | spend area | 20 | derived |
| `DimVendor` | dimension | vendor | ~1,900 | derived |
| `DimDate` | dimension (date table) | calendar day | ~500 | generated in the export |
| `VendorCell` | fact, precomputed | vendor × spend-area cell in the bootstrap (≥30 items, ≥10 POs) | 460 | `vendor_bootstrap.csv` + `candidates_ranked.csv` |
| `HoldoutPolicy` | fact, precomputed | population × test-retro rule × policy × percentile | 32 | `holdout_policy_eval*.csv` |
| `HoldoutCategory` | fact, precomputed | spend area (category P90 policy, all evaluable) | 15 | `holdout_category_p90.csv` |
| `HoldoutHorizon` | fact, precomputed | spend area × percentile (frozen training horizon) | 60 | `holdout_horizons.csv` (unpivoted) |
| `CohortFunnel` | precomputed | funnel step | 6 | fact-table validation |
| `RankingMethod` | disconnected helper | ranking criterion | 4 | static |
| `Ref_CategoryKPI` | hidden, validation only | spend area | 19 | `category_kpis.csv` |

### `FactItem` columns

| Column | Type | Meaning |
|---|---|---|
| `ItemKey` | text | `case_id`, unique |
| `PODocument` | text | purchase document (for distinct counts) |
| `VendorID`, `SpendArea`, `SubSpendArea` | text | keys / attributes |
| `POCreatedDate` | date | PO creation date (UTC date), key to `DimDate` |
| `LeadTimeDays` | decimal | PO creation → first valid recorded receipt; BLANK unless received |
| `ReceiptStatus` | text | received / deleted_no_receipt / open_no_receipt / cancel_without_receipt / receipt_cancelled |
| `InFollowUpCohort` | boolean | Standard and ≥ 90 days potential follow-up (D5) |
| `InLeadTimeCohort` | boolean | follow-up cohort, received, not retroactive candidate (primary) |
| `IsComparable` | boolean | spend area classified (D13) |
| `RetroCandidate` | boolean | D8 heuristic |
| `MultiDayReceiptPosting` | boolean | valid receipt postings spanning > 24 h (D9); a recording pattern, not proof of partial delivery |
| `PriceChangeBeforeReceipt`, `QtyChangeBeforeReceipt` | boolean | at least one change event before the first valid receipt (D10) |
| `RecordedValueEUR` | decimal | value at PO creation (D11), a prioritisation weight, not spend |

### `VendorCell` columns (precomputed)

Keys `CellKey` (= spend area | vendor), `SpendArea`, `VendorID`; sample sizes (items,
documents, peer items/documents/vendors, vendor share); point estimates (vendor and peer
P50/P90/spread, excess median/horizon/spread) with 95% interval bounds; flags (`FlagSlow`,
`FlagFaster`, `FlagHorizon`, `FlagSpread`); `Profile`; `QualifiesPrimary`, `BenchmarkOK`,
`IsCandidate`; for candidates only: the four scores and ranks, sub-spend result and
`SubSpendStatus`, item/doc-weighted excess and `DocWeightStatus`.

## 3. Relationships

```
DimDate[Date]          1 ──< * FactItem[POCreatedDate]
DimSpendArea[SpendArea] 1 ──< * FactItem[SpendArea]
DimVendor[VendorID]     1 ──< * FactItem[VendorID]
DimSpendArea[SpendArea] 1 ──< * VendorCell[SpendArea]
DimVendor[VendorID]     1 ──< * VendorCell[VendorID]
DimSpendArea[SpendArea] 1 ──< * HoldoutCategory[SpendArea]
DimSpendArea[SpendArea] 1 ──< * HoldoutHorizon[SpendArea]
HoldoutPolicy, CohortFunnel, RankingMethod, Ref_CategoryKPI: no relationships
```

All single direction (dimension filters fact). `DimDate` is marked as the date table.
There is deliberately **no** relationship between `VendorCell` and `DimDate`: the
statistical results describe the fixed analysis period and must not appear to change
with a date slicer.

## 4. Slicer behaviour

| Slicer (from) | FactItem (dynamic) | VendorCell | HoldoutCategory / Horizon | HoldoutPolicy |
|---|---|---|---|---|
| Spend area (`DimSpendArea`) | filters | filters | filters | no effect (portfolio-level result) |
| Vendor (`DimVendor`) | filters | filters | no effect | no effect |
| PO month (`DimDate`) | filters | **no effect, by design** | no effect | no effect |
| Ranking method (`RankingMethod`) | no effect | changes rank measure | no effect | no effect |
| Population / test-retro rule (`HoldoutPolicy` columns) | — | — | — | filters (single-select, default: common, retro excluded) |

Each page shows only slicers that act on its visuals; page 2 and 3 have no date
slicer. Single-select slicers are used where a multi-selection would mix
incompatible rows (holdout population, ranking method).

## 5. Measures

### 5a. Dynamic descriptive measures (DAX, on `FactItem`)

| Measure | Definition | Denominator |
|---|---|---|
| `Follow-up items` | count, `InFollowUpCohort` | — |
| `Lead-time items` | count, `InLeadTimeCohort` | — |
| `Lead-time POs` | distinct `PODocument`, `InLeadTimeCohort` | — |
| `Lead time P50 / P75 / P90 / P95` | `PERCENTILE.INC(LeadTimeDays, p)` over `InLeadTimeCohort`, guarded | lead-time cohort |
| `Planning spread` | P90 − P50 | lead-time cohort |
| `Received rate`, `Deleted rate`, `Open rate`, `Cancel-without-receipt rate`, `Receipt-cancelled rate` | status count ÷ follow-up items | **follow-up cohort** (includes non-received) |
| `Retroactive candidate rate` | retro count ÷ follow-up items | follow-up cohort |
| `Multi-day receipt posting rate` | ÷ lead-time items | lead-time cohort |
| `Price / qty change before receipt rate` | ÷ lead-time items | lead-time cohort |
| `Recorded value (EUR)` | sum over lead-time cohort | — (labelled "recorded value, not spend") |

Example pattern (all percentile measures follow it):

```DAX
Lead-time items :=
CALCULATE ( COUNTROWS ( FactItem ), FactItem[InLeadTimeCohort] = TRUE () )

Lead-time POs :=
CALCULATE ( DISTINCTCOUNT ( FactItem[PODocument] ), FactItem[InLeadTimeCohort] = TRUE () )

Sample OK :=                       -- D12 guard: >= 30 items and >= 20 POs
[Lead-time items] >= 30 && [Lead-time POs] >= 20

Lead time P90 :=
IF (
    [Sample OK],
    CALCULATE (
        PERCENTILE.INC ( FactItem[LeadTimeDays], 0.90 ),
        FactItem[InLeadTimeCohort] = TRUE ()
    )
)

Received rate :=
DIVIDE (
    CALCULATE ( COUNTROWS ( FactItem ), FactItem[InFollowUpCohort] = TRUE (),
                FactItem[ReceiptStatus] = "received" ),
    [Follow-up items]
)
```

A boolean filter inside `CALCULATE` *adds* to the slicer filters on other columns,
so the measures respond to spend area, vendor and date as expected.

### 5b. Precomputed statistical measures (on `VendorCell`, `Holdout*`)

- **Counts of cells** are valid aggregates: `Horizon-flagged cells` =
  count of `VendorCell` with `QualifiesPrimary`, `BenchmarkOK` and `FlagHorizon`.
  All headline counts use the same filter (`QualifiesPrimary && BenchmarkOK`, 417 cells).
- **Cell-level values** use `SELECTEDVALUE`, which returns BLANK when more than one cell
  is in context, so no visual can silently average intervals:
  `Excess horizon (days) := SELECTEDVALUE ( VendorCell[ExcessHorizon] )`.
- **Selectable ranking (D25):**

```DAX
Priority rank :=
VAR m = SELECTEDVALUE ( RankingMethod[Key], "horizon_x_items" )   -- default
RETURN
    SWITCH (
        m,
        "horizon_x_items", SELECTEDVALUE ( VendorCell[RankHorizonXItems] ),
        "value_days",      SELECTEDVALUE ( VendorCell[RankValueDays] ),
        "horizon",         SELECTEDVALUE ( VendorCell[RankHorizon] ),
        "spread",          SELECTEDVALUE ( VendorCell[RankSpread] )
    )
```

- **Holdout:** coverage values are read from `HoldoutPolicy` as stored (both
  received-only and evaluable coverage); they are never recomputed or averaged in DAX.

## 6. Report pages

1. **Procurement overview** (dynamic). Cohort funnel; category table with P50/P90/spread
   and receipt-status rates; the speed vs spread chart; monthly PO volume. Slicers:
   spend area, vendor, PO month. Footnote: lead time = PO creation to first valid
   *recorded* receipt.
2. **Supplier investigation and robustness** (precomputed). Flag counts on 417
   benchmark-adequate cells with the illustrative global-null count; speed vs spread
   scatter by profile; ranked candidate table with ranking-method slicer (default
   horizon × items), excess horizon with interval, profile, sub-spend status and
   doc-weight status side by side (no candidate is hidden by a robustness status); a
   drill-through to one vendor cell showing its dynamic item-level distribution next to
   the precomputed comparison.
3. **Historical planning-policy evaluation** (precomputed). Horizon vs coverage curve
   for category and vendor-else-category policies; table with both coverage metrics,
   early/late deviation and unresolved lower bound; per-category P90 coverage (both
   metrics); retro-retained sensitivity toggle; note that one decision date was tested.

## 7. Validation procedure (before any page is considered done)

1. **Row counts** after load: `FactItem` 220,186; lead-time cohort 171,983; follow-up
   cohort 182,524; `VendorCell` 460 (419 primary, 417 benchmark OK).
2. **Dynamic vs Python:** a hidden matrix of spend area × {P50, P90, received rate}
   from DAX next to `Ref_CategoryKPI`, with a difference column; all differences must
   be < 1e-6.
3. **Dynamic vs precomputed:** for three vendor cells, the DAX P90 filtered to that
   vendor and spend area must equal `VendorCell[VendorP90]`.
4. **Slicer behaviour:** with a date slicer applied on page 1, page 2 counts must not
   change; selecting two cells must blank cell-level measures.
5. **Holdout:** page 3 figures must equal `holdout_policy_eval.csv` exactly.
6. Record the checks (screenshot or exported table) in `reports/powerbi_validation.md`.

## 8. Setup outline (Power BI Desktop, Windows)

1. Install Power BI Desktop (free, Microsoft Store).
2. Run `python src/11_powerbi_export.py` (after approval of this proposal).
3. In Power BI: *Get data → Text/CSV* for each file, via a `DataFolder` parameter so the
   folder can be changed in one place; set column types in Power Query.
4. *Model view*: create the relationships in section 3, mark `DimDate` as date table,
   hide key columns and `Ref_CategoryKPI` from report view.
5. Create measures in a dedicated empty table `_Measures`, grouped in display folders
   (Descriptive, Statistical, Holdout).
6. Save as a **Power BI project (`.pbip`)**: the model and report are stored as text files
   that Git can diff; the local data cache is git-ignored.

## 9. Open questions for review

- `FactItem` limited to Standard items (all analyses use them); the funnel from all
  251,734 items is a small precomputed table. Agree?
- Include sub-spend area as a slicer on page 1 (dynamic only), or leave it out to keep
  the page simple?
- Commit the `.pbip` project (text, no data) to this repository?
