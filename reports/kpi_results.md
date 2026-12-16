# Phase 2 — KPI results

Dec 13, 2026 · @Göktuğ · revised Dec 16, 2026 after review (decisions D22–D28 in `docs/decision_log.md`; D28 status terms updated)

## Summary

Slower-than-peer flags are common; wider-spread flags are rare. Of 417 vendor × spend-area cells with enough data and an adequate peer benchmark, **184 have a median lead time reliably above their peers, but only 16 have a reliably wider planning spread**. For comparison, if no real differences existed and the intervals were exactly calibrated, about 10 cells per one-sided flag would be expected by chance (an illustrative global-null calculation, not an estimate of false discoveries). Category-level P90 horizons frozen on 1 July 2018 covered **90.0%** of later *received* orders, and **87.7%** when orders still unreceived beyond their horizon are counted as misses.

- **Categories differ more in predictability than in speed.** Trading & End Products has a 7-day median but a 66-day P90. Titanium Dioxides is slow (65-day median) with a moderate spread.
- **The candidate list depends on how it is ranked.** 86 cells are flagged for a longer planning horizon. Excess horizon × items (the default operational priority) and value-days (the economic alternative) agree only partly (rank correlation 0.62), and value weighting lifts a few high-value, small-excess vendors.
- **Robustness checks qualify, but do not remove, candidates.** Both checks run on all 86 candidates. Within the vendor's main sub-spend area the excess is supported for 54, inconclusive for 17 (12 with a positive, 5 with a non-positive estimate), and shows evidence of a *negative* excess for 5; for 10 the check adds no evidence (4 unchanged, 6 unavailable). Equal-PO weighting leaves the excess largely in place for 73, attenuates it for 7 and makes it non-positive for 6.
- **Vendor-specific horizons were shorter but covered less at the same percentile.** At P90 they covered 86.2% vs 90.0% of received orders (common population). Vendor P95 reached 91.6% with a shorter average horizon than category P90: a promising historical policy, not a validated optimum.

Everything below is descriptive. *Points for discussion* separates possible actions, which are for you to formulate, from findings; nothing here is causal.

## Populations and estimators

| Population | Items | Used for |
| --- | --- | --- |
| Primary lead-time cohort (Standard, ≥90 days follow-up, valid receipt, not retroactive) | 171,983 | Lead-time KPIs |
| … comparable spend areas | 170,306 | Vendor comparisons |
| Follow-up cohort (Standard, ≥90 days follow-up) | 182,524 | Receipt-status and retroactive rates (the denominator includes non-received items) |
| Vendor cells, primary rule (≥30 items, ≥20 POs) | 419 cells, 375 vendors, 92.4% of comparable items | Vendor comparisons |
| … with adequate leave-one-out benchmark (D22) | 417 cells | **All headline vendor counts** |
| Training cohort (as of 1 Jul 2018) | 54,426 | Planning horizons |
| Test, evaluated (POs after 1 Jul 2018) | 101,347 | Holdout coverage |

**Three distinct concepts** (`src/prstats.py`):

1. **Item-weighted point estimates (primary).** Every order line counts once, and percentiles use linear interpolation. SQL views, pandas and Power BI's PERCENTILE.INC all use this convention. SQL and Python agree to within 6×10⁻¹⁴ on all 19 categories and 1,578 vendor cells.
2. **Document-level bootstrap (uncertainty).** 1,000 resamples of whole purchase orders per spend area, with a fixed seed. Vendor and peer statistics come from the *same* resample, so the interval on the difference reflects uncertainty on both sides. The estimator inside each resample is still item-weighted.
3. **Equal-document weighting (sensitivity).** Each line is weighted 1/(lines on its PO), so each PO counts once, using the inverse-CDF quantile on both sides of any comparison (D27). This answers a different question: "for a typical purchase order" rather than "for a typical order line".

**Measures.** Speed = median (P50). Planning horizon = P90. Spread = P90 − P50. Each vendor is compared with its **leave-one-out peers**: all other vendors' lines in the same spend area, small vendors included, item-weighted. Excess median measures relative slowness, excess horizon how much more buffer the vendor's lines needed, and excess spread relative variability. A flag means the 95% interval excludes 0; the absence of a flag means no difference was detected, not that the vendor is equal to or as consistent as its peers.

## Finding 1: categories differ more in predictability than in speed

**What the data show.** Primary cohort, categories with ≥30 items and ≥20 POs, sorted by spread.

| Spend area | Items | POs | P50 | P75 | P90 | P95 | Spread (P90−P50) | P90, equal-PO weighting |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Logistics | 73 | 54 | 2.1 | 17.9 | 67.7 | 90.0 | 65.7 | 63.7 |
| Trading & End Products | 11,238 | 2,165 | 7.0 | 38.8 | 65.9 | 91.0 | 58.9 | 62.8 |
| Titanium Dioxides | 632 | 584 | 65.1 | 86.0 | 110.7 | 125.1 | 45.6 | 111.3 |
| Enterprise Services | 334 | 133 | 7.1 | 19.7 | 48.2 | 55.1 | 41.1 | 48.0 |
| Pigments & Colorants | 1,911 | 1,540 | 22.1 | 36.3 | 54.8 | 71.2 | 32.7 | 55.8 |
| Commodity Resins | 323 | 264 | 20.9 | 31.4 | 49.0 | 61.1 | 28.2 | 47.0 |
| Others | 1,622 | 824 | 4.0 | 7.0 | 28.2 | 42.0 | 24.2 | 35.9 |
| Marketing | 1,213 | 277 | 4.9 | 10.0 | 27.6 | 38.3 | 22.7 | 48.9 |
| Additives | 12,498 | 9,694 | 17.1 | 25.1 | 35.1 | 47.0 | 18.1 | 36.0 |
| Specialty Resins | 1,583 | 1,380 | 17.9 | 26.0 | 35.2 | 47.0 | 17.3 | 35.9 |
| Packaging | 80,332 | 18,923 | 14.0 | 20.0 | 31.3 | 42.0 | 17.3 | 38.0 |
| Solvents | 1,762 | 1,534 | 12.1 | 17.8 | 25.9 | 32.0 | 13.8 | 25.7 |
| Latex & Monomers | 3,063 | 2,838 | 15.8 | 21.9 | 28.8 | 34.2 | 13.0 | 28.2 |
| CAPEX & SOCS | 4,312 | 1,068 | 6.4 | 9.5 | 19.0 | 30.1 | 12.6 | 31.0 |
| Sales | 49,361 | 7,171 | 5.4 | 8.2 | 15.4 | 32.2 | 10.0 | 21.8 |
| *Unclassified* | 1,677 | 1,241 | 26.2 | 40.9 | 52.1 | 62.3 | 25.8 | 52.0 |

All lead times are in days. The equal-PO column uses the inverse-CDF estimator, so compare it with the item-weighted inverse-CDF value in `category_doc_weighting.csv`, not with the P90 column.

**How it was calculated.** `sql/kpi_views.sql` (view `kpi_category`), reproduced in `src/06_kpis.py`. Figure: `fig1_category_speed_vs_spread.png`.

**Potential business significance.**

- **Planning horizons by category.** One fixed lead-time assumption would be wrong for most categories: a typical Sales line arrives in 5 days, a Titanium Dioxides line in 65.
- **Trading & End Products** is fast for most lines but has a long tail. A median-based plan would leave about a quarter of lines (those beyond P75 = 38.8 days) badly late.
- **The answer depends on the unit of planning in four categories.** P90 rises by 6.4–21.1 days when each PO counts once (Marketing +21.1, CAPEX +12.0, Packaging +6.7, Sales +6.4). The long tail is therefore concentrated in POs with few lines, while large multi-line POs contribute many short lead times. This is a weighting sensitivity: it shows that a per-PO and a per-line view give different buffers, not that order size causes shorter lead times.

**Alternative explanations and limitations.**

- Lead time ends at the first *recorded* receipt. Differences in receipt-posting habits between plants or buyers look like lead-time differences.
- Spend areas mix very different products, especially Others and Trading & End Products.
- Titanium Dioxides has a P90 beyond the 90-day maturation window, so its tail is censored (see Sensitivity analyses).

**What a procurement manager should request.** Agreed or confirmed delivery dates, to separate supplier lateness from long agreed lead times. Plant and buyer identifiers, to control for receipt-posting practice. Product sub-groups for the heterogeneous categories.

## Finding 2: receipt status and order changes are concentrated in a few categories

**What the data show.** Receipt-status rates use the follow-up cohort (Standard, ≥90 days follow-up, 182,524 items) as denominator. Change rates use the primary lead-time cohort, except the last column, which covers items *without* a valid receipt.

| Spend area | Received | Deleted, no receipt | Open, no receipt | Cancel without receipt | Retroactive candidate | Multi-day receipt posting (>24 h) | Price change before receipt | Qty change before receipt | Price change, items without receipt |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Packaging | 94.8% | 3.9% | 1.0% | 0.1% | 0.2% | 1.9% | 2.7% | 7.1% | 1.6% |
| Sales | 96.7% | 1.5% | 1.1% | 0.7% | 0.5% | 2.1% | 3.4% | 2.4% | 1.1% |
| Additives | 95.8% | 3.8% | 0.2% | 0.1% | 0.2% | 0.8% | 3.4% | 6.6% | 2.2% |
| Trading & End Products | 91.3% | 6.6% | 0.3% | 1.8% | 7.7% | 4.1% | 6.2% | 15.3% | 4.2% |
| Titanium Dioxides | 86.4% | 8.3% | 4.5% | 0.1% | 0.1% | 1.1% | 9.7% | 8.9% | 8.0% |
| Pigments & Colorants | 93.3% | 6.1% | 0.4% | 0.0% | 0.1% | 1.9% | 2.9% | 12.5% | 0.7% |
| Others | 91.4% | 4.0% | 2.5% | 2.1% | 4.7% | 0.5% | 1.7% | 2.0% | 1.9% |
| *Unclassified* | 86.7% | 12.3% | 0.6% | 0.0% | 0.9% | 2.1% | 8.5% | 18.7% | 1.5% |

Other categories are in `category_kpis.csv`. Receipt-status rates plus the retroactive share do not sum to 100%: retroactive candidates are a subset of received items.

**How it was calculated.** `kpi_category` view and `06_kpis.py`. Statuses come from the fact table (D6, D17). Changes are split at the first valid receipt (D10).

**Potential business significance.**

- **Trading & End Products** combines the widest lead-time spread with the most order instability: 15.3% of lines have a quantity change before receipt, and 7.7% look retroactive.
- **Titanium Dioxides** has the highest open-without-receipt rate (4.5%) and frequent price changes. With its long lead times, this category deserves a separate review.
- **Multi-day receipt postings** (valid receipts for one line spread over more than 24 hours) are uncommon everywhere (0.5–4.1% of lines). These are recording events: they may reflect partial deliveries, split postings or corrections, and the log cannot tell which. The analysis therefore makes no claim about whether physical partial deliveries drive lead-time variability.

**Alternative explanations and limitations.**

- "Open" may mean a missed receipt booking rather than goods not delivered; "cancel without receipt" is an ambiguous recording anomaly (D17).
- The retroactive heuristic (invoice dated >7 days before PO) is not proof of after-the-fact ordering.
- Change counts show events, not their size: monetary amounts are not supported by the data.

**What a procurement manager should request.** Whether open lines in Titanium Dioxides and Others were in fact delivered. The policy for raising POs on framework or call-off agreements in Trading & End Products. Reason codes for quantity changes.

## Finding 3: most longer-horizon vendors are slower without a detected increase in spread

**What the data show.** 419 cells meet the primary rule; 417 have an adequate leave-one-out benchmark (peers ≥100 items and ≥40 POs, vendor < 50% of the area). The two without are Enterprise Services vendorID\_0003 (60% of its area) and Marketing vendorID\_0651 (57%). All counts below use the 417.

| Flag (95% interval excludes 0) | Cells | Illustrative global-null count* |
| --- | --- | --- |
| Slower: excess median > 0 | 184 | 10.4 |
| Faster: excess median < 0 | 129 | 10.4 |
| Longer planning horizon: excess P90 > 0 | 86 | 10.4 |
| Wider spread: excess spread > 0 | 16 | 10.4 |

\* 2.5% × 417: the number of one-sided flags expected if no vendor differed from its peers *and* every interval had exactly its nominal coverage. It illustrates the scale of chance flags; it is not an estimate of how many of the observed flags are false, and the true calibration of percentile-bootstrap intervals for tail quantiles is not guaranteed.

| Profile (417 cells) | Cells |
| --- | --- |
| No detected excess (includes the 129 faster cells) | 230 |
| Slower; no detected increase in spread | 170 |
| Slower; wider spread | 14 |
| Wider spread; not detected slower | 2 |
| Longer horizon only | 1 |

The 16 wider-spread cells sit in Packaging (6), Additives (4), Sales (3), and one each in CAPEX & SOCS, Pigments & Colorants and Specialty Resins. Four Additives vendors (0113, 0229, 0403, 0442) each show a P90 of 74–85 days against a 35-day peer P90.

**How it was calculated.** `src/07_vendor_bootstrap.py`: 1,000 document-level resamples per spend area, with vendor and leave-one-out peers recomputed from the same resample and 95% percentile intervals. Figure: `fig2_vendor_speed_vs_predictability.png`.

**Potential business significance.** The two kinds of flag suggest different first questions.

- **Slower, with no detected increase in spread** (170 cells): the lead time is longer than peers', and the data show no evidence that it is also more erratic. The first question is whether the planned lead time reflects it. This is not proof of consistency: a wider spread may exist and simply not be detectable with the available data.
- **Wider spread** (16 cells): a fixed buffer is less likely to work. These cells are few, and their count is not far above the illustrative chance level, so each one needs confirming before any conversation with the supplier.

**Alternative explanations and limitations.**

- **Multiple comparisons.** 417 individual intervals are not a family-wise test; the flags are exploratory investigation candidates, not proven underperformance.
- **Product mix.** Within a spend area, "slower" can reflect a product with a long agreed lead time rather than a slow vendor (see the sub-spend checks in Finding 4).
- **Peer benchmark weighting.** The benchmark is item-weighted, so large vendors shape it most. In Packaging the peers hold up to 18,923 POs.

**What a procurement manager should request.** Agreed lead times or contract delivery terms per vendor and material. Without them, "slower" cannot be separated from "slower as agreed".

## Finding 4: the candidate list depends on the ranking rule; robustness indicators qualify it

**What the data show.** 86 cells have an excess-P90 interval above 0 and an adequate benchmark. All four rankings are kept and selectable (D25). **Excess horizon × items is the default operational priority** (how much extra buffer, across how many lines); **value-days** (excess horizon × recorded value) is the economic alternative. They agree only partly:

| Spearman rank correlation | Horizon × items | Value-days | Excess horizon | Excess spread |
| --- | --- | --- | --- | --- |
| Horizon × items | 1 | 0.62 | 0.59 | 0.37 |
| Value-days | 0.62 | 1 | 0.50 | 0.20 |
| Excess horizon | 0.59 | 0.50 | 1 | 0.54 |
| Excess spread | 0.37 | 0.20 | 0.54 | 1 |

Top-15 overlap with the default list: 8 for value-days, 6 for excess horizon, 3 for excess spread.

**Where the rules disagree** (`fig4_rank_comparison.png`):

- Titanium Dioxides vendorID\_1085 is **#3 by value-days but #55 by horizon × items**: 76 lines of high recorded value.
- CAPEX & SOCS vendorID\_1466 and vendorID\_0497 rank in the top 25 by horizon × items but #84 and #64 by value-days: large excess on low-value lines.

**Robustness indicators** (D28) are computed for **all 86 candidates** and shown next to the ranking; they never remove a candidate.

| Sub-spend check → / Equal-PO weighting ↓ | supported | inconclusive, positive est. | inconclusive, non-positive est. | evidence of negative excess | unchanged | unavailable | Total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| persists | 48 | 11 | 5 | 1 | 3 | 5 | 73 |
| attenuated | 3 | 0 | 0 | 2 | 1 | 1 | 7 |
| non-positive | 3 | 1 | 0 | 2 | 0 | 0 | 6 |
| Total | 54 | 12 | 5 | 5 | 4 | 6 | 86 |

Status meanings. Sub-spend (vendor vs all other vendors in the vendor's main sub-spend area, same bootstrap): *supported* = lower 95% bound > 0; *inconclusive, positive estimate* = estimate > 0, interval includes 0; *inconclusive, non-positive estimate* = estimate ≤ 0, interval includes 0; *evidence of negative excess* = upper 95% bound < 0; *unchanged* = the comparison population is identical to the spend area, so the check repeats the original comparison and adds no evidence; *unavailable* = too few lines or POs (vendor ≥ 30 lines and ≥ 10 POs, peers ≥ 100 lines and ≥ 40 POs). Equal-PO weighting (point estimates): *persists*; *attenuated* = still positive but below one-third of the item-weighted excess (a descriptive convention, not a statistical threshold); *non-positive* = ≤ 0. The point estimates are always shown next to the status.

**Top 10 by the default ranking, plus two notable others** (excess horizon = vendor P90 − peer P90, days):

| Spend area | Vendor | Items | Excess horizon \[95% CI\] | Profile | Rank: ×items / value-days / horizon | Sub-spend excess \[lower CI\], status | Equal-PO excess, status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Trading & End Products | 0555 | 716 | +92.8 \[44.7, 101.3\] | slower; no detected spread increase | 1 / 1 / 2 | +92.8 \[44.7\], unchanged | +48.0, persists |
| Packaging | 0167 | 1,150 | +23.0 \[20.0, 24.7\] | slower; no detected spread increase | 2 / 8 / 28 | +11.9 \[8.5\], supported | +17.9, persists |
| Packaging | 0162 | 881 | +28.7 \[19.1, 38.9\] | slower; wider spread | 3 / 15 / 20 | +16.8 \[10.4\], supported | +6.4, attenuated |
| Trading & End Products | 0269 | 544 | +42.2 \[13.4, 54.3\] | slower; no detected spread increase | 4 / 5 / 10 | +42.2 \[13.4\], unchanged | +12.0, attenuated |
| Packaging | 0125 | 2,303 | +9.1 \[6.2, 11.9\] | slower; no detected spread increase | 5 / 36 / 70 | −4.8 \[−6.9, −1.3\], **evidence of negative excess** | +0.9, attenuated |
| Packaging | 0527 | 521 | +38.3 \[31.8, 40.5\] | slower; wider spread | 6 / 19 / 14 | +34.8 \[27.9\], supported | +18.2, persists |
| Sales | 0056 | 113 | +145.8 \[105.2, 146.9\] | slower; no detected spread increase | 7 / 4 / 1 | +147.0 \[107.8\], supported | +131.6, persists |
| Trading & End Products | 0673 | 336 | +40.5 \[24.4, 60.4\] | slower; no detected spread increase | 8 / 2 / 11 | +40.5 \[24.4\], unchanged | +33.9, persists |
| Packaging | 0175 | 899 | +15.1 \[12.2, 18.5\] | slower; wider spread | 9 / 14 / 56 | +4.1 \[1.2\], supported | +8.0, persists |
| Packaging | 0096 | 818 | +16.1 \[10.0, 28.3\] | slower; no detected spread increase | 10 / 47 / 53 | +25.1 \[20.1\], supported | +5.0, attenuated |
| Additives | 0113 | 191 | +46.0 \[28.4, 55.3\] | slower; wider spread | 14 / 9 / 8 | +29.0 \[22.9\], supported | +50.6, persists |
| Titanium Dioxides | 1085 | 76 | +18.1 \[5.9, 99.3\] | slower; no detected spread increase | 55 / 3 / 44 | −1.4 \[−32.1, 82.4\], inconclusive, non-positive estimate | +12.2, persists |

**How it was calculated.** `src/09_rankings.py`. Sub-spend intervals re-run the 1,000-resample document bootstrap on the sub-spend population. Equal-PO weighting uses `prstats.wq_inverse_cdf` on both vendor and peers.

**Potential business significance.**

- **Supported by both checks:** among the top 10, Packaging 0167, 0527, 0175 and Sales 0056 are supported within their sub-spend area and persist under equal-PO weighting (0175's sub-spend excess is small, +4.1 days).
- **Not re-tested:** the three Trading & End Products leaders (0555, 0269, 0673) are *unchanged*. Their spend area has no finer sub-spend split, so their product mix could not be checked; their evidence rests on the spend-area comparison alone.
- **Negative within the sub-spend area:** Packaging 0125 (#5 by default) is faster than its sub-spend peers (−4.8 days, interval −6.9 to −1.3), so its spend-area excess may reflect the products it supplies rather than the vendor. **Inconclusive:** Titanium Dioxides 1085 (#3 by value-days) has a near-zero sub-spend estimate with a very wide interval (−32.1 to 82.4). Both remain on the list with their indicators.
- **Sensitive to weighting:** Packaging 0162 (28.7 → 6.4 days), 0096 (16.1 → 5.0), 0125 (9.1 → 0.9) and Trading 0269 (42.2 → 12.0). A few POs carry much of their excess, which points to a PO-level question before a vendor-level one.

**Alternative explanations and limitations.**

- Some intervals are bounded by the vendor's own maximum lead time, giving tight or asymmetric intervals (e.g. Sales 0056, upper bound 146.9 against an estimate of 145.8). Percentile bootstraps are unreliable near the sample extremes.
- Sales 0056 rests on 20 POs, the minimum.
- The sub-spend check uses only the vendor's main sub-spend area; a vendor spread across several sub-areas is checked on part of its lines.
- An inconclusive status, whether the estimate is positive or not, means the sub-spend comparison is too imprecise to confirm or contradict the spend-area result.

**What a procurement manager should request.** For each shortlisted vendor: the materials ordered, agreed lead times, and whether the long lines are make-to-order, imports or call-offs.

## Finding 5: frozen category P90 horizons covered 90% of later received orders

**What the data show.** Horizons were set from 54,426 training lines (POs ≤ 2 Apr 2018, state as of 1 Jul 2018) and frozen. They were then evaluated on 101,347 later lines. 83 lines in categories without a horizon were excluded, and so were 723 retroactive candidates. That exclusion uses the full-log flag, i.e. **ex-post information** (invoice dates known only after the PO) that a planner would not have had; the sensitivity analysis keeps these lines.

*Common population* (91,725 lines, 90.5% of the evaluated lines, with enough follow-up for every horizon either policy assigns):

| Policy | Avg horizon (days) | Coverage, received only | Coverage, evaluable (incl. unreceived beyond horizon) | Avg early deviation (days) | Avg late deviation (days) | Lines >7 days late |
| --- | --- | --- | --- | --- | --- | --- |
| Category P50 | 11.4 | 51.1% | 49.8% | 2.7 | 5.4 | 20.0% |
| Category P75 | 18.1 | 76.6% | 74.6% | 7.3 | 3.4 | 12.4% |
| **Category P90** | **28.5** | **90.0%** | **87.7%** | **16.1** | **1.8** | **6.5%** |
| Category P95 | 41.2 | 94.9% | 92.4% | 28.1 | 1.0 | 3.3% |
| Vendor-else-category P50 | 11.0 | 47.6% | 46.3% | 1.7 | 4.9 | 18.1% |
| Vendor-else-category P75 | 15.5 | 72.1% | 70.2% | 4.4 | 3.2 | 11.7% |
| Vendor-else-category P90 | 21.2 | 86.2% | 84.0% | 8.8 | 1.9 | 7.0% |
| Vendor-else-category P95 | 27.4 | 91.6% | 89.2% | 14.2 | 1.2 | 4.4% |

The common population has 3,444 deleted or ambiguous lines (outside both coverage denominators) and 2,269 lines with no receipt despite follow-up beyond every horizon. For those 2,269, actual lateness is unknown; the average *lower bound* on lateness is 58 days at category P90. The vendor-specific policy uses a vendor horizon for 76,257 test lines; the rest fall back to the category horizon.

**Per-category coverage at category P90** (all evaluable lines; received-only / evaluable):

| Spend area | Test lines | Received only | Evaluable |
| --- | --- | --- | --- |
| Packaging | 45,845 | 89.5% | 86.5% |
| Sales | 30,040 | 91.6% | 87.1% |
| Additives | 7,432 | 83.8% | 80.4% |
| Trading & End Products | 6,265 | 96.1% | 95.4% |
| CAPEX & SOCS | 2,668 | 90.4% | 88.0% |
| Latex & Monomers | 1,795 | 80.5% | 78.4% |
| Pigments & Colorants | 1,018 | 92.1% | 89.4% |
| Solvents | 954 | 83.8% | 83.0% |
| Others | 920 | 93.1% | 87.1% |
| Specialty Resins | 913 | 88.4% | 86.5% |
| Marketing | 703 | 91.9% | 90.1% |
| Titanium Dioxides | 377 | 84.6% | 78.8% |
| Enterprise Services | 234 | 87.7% | 84.9% |
| Commodity Resins | 191 | 93.6% | 93.0% |
| *Unclassified* | 1,992 | 93.7% | 91.6% |

The gap between the two columns is largest where many lines remain unreceived beyond the horizon (Titanium Dioxides, Sales, Others).

**How it was calculated.** `src/08_holdout.py`. Each test line's outcome is within, beyond, no receipt despite follow-up ≥ horizon, insufficient follow-up, or deleted/ambiguous. Received-only coverage = within ÷ (within + beyond). Evaluable coverage adds the unreceived-beyond-horizon lines to the denominator. Deviations are computed only for lines with a known lead time. Figure: `fig3_holdout_tradeoff.png`.

**Potential business significance.**

- **A simple empirical rule held up in this split.** Category P90, recalculated from history, achieved its nominal coverage on received orders (90.0%) and 87.7% when unreceived lines count as misses.
- **The trade-off can be quantified without cost assumptions.** Going from P90 to P95 adds 12.7 days of average horizon and cuts lines more than 7 days late from 6.5% to 3.3%. A planner can choose the point on this curve.
- **Vendor-specific horizons: shorter, less coverage per percentile.** Vendor P95 reached 91.6% coverage with a *shorter* average horizon (27.4 days) than category P90 (28.5 days, 90.0%). That makes it a promising historical policy, not a validated optimum: it was chosen after seeing one test period. At the same nominal percentile, vendor horizons under-covered (86.2% vs 90.0% at P90). Small training samples understating the tail is one plausible reason. Others: a shift in vendor lead times between the training and test periods; the selection of which vendors get their own horizon (≥ 30 items and ≥ 20 POs in training); and the mix with category fallbacks. This single split cannot separate them.

**Alternative explanations and limitations.**

- **Training is incomplete.** The 392 training lines received only after 1 July (eventual median 173 days) could not inform the horizons. Their direction of effect suggests training percentiles are optimistic, but the size is not quantified.
- **One split only.** One decision date, one half-year: the under-coverage in some categories may be seasonal or a 2018 shift.
- **Early deviation is not inventory.** It is a deviation from a hypothetical target, not stock holding time or cost.

**What a procurement manager should request.** The cost of being late versus early per category, which would turn this curve into an optimal percentile (see future extensions). Whether Latex & Monomers, Additives and Solvents had known supply disruptions in H2 2018.

## Sensitivity analyses

No sensitivity analysis changes the overall conclusions. Two change category-level detail: Titanium Dioxides' tail, and document weighting in four categories.

| Check | Result |
| --- | --- |
| Retroactive candidates retained, vendor flags (D8) | Among the 419 cells eligible under both rules, the horizon flag agrees for **416 (99.3%)**. Separately, retaining retro lines makes 3 more cells eligible (422 vs 419). Horizon flags among benchmark-adequate cells: 88 vs 86 |
| Retroactive test lines retained, holdout (D26) | Common population 92,384 lines. Category P90: 90.1% received-only / 87.7% evaluable (vs 90.0% / 87.7%); vendor-else-category P95: 91.6% / 89.3% (vs 91.6% / 89.2%) |
| 10-PO cell minimum instead of 20 (D12) | 460 cells (vs 419); horizon flags 98 (vs 86) |
| Retroactive rule for training horizons (D19) | Training P90 under no exclusion / conservative / also-ambiguous / full-log: no category with ≥30 training lines moves by more than 1.6 days. Only Logistics (17 lines) and Marketing (also-ambiguous rule) move materially |
| Cancellation-adjusted vs raw first receipt (D7) | 440 lines in the follow-up cohort differ, median +1.2 days; negligible at category level |
| Follow-up 60 / 90 / 120 days, by category (D5) | Packaging P90 31.1 / 31.3 / 31.8; Trading & End Products 64.8 / 65.9 / 68.1; Pigments & Colorants 54.6 / 54.8 / 54.7; **Titanium Dioxides 108.2 / 110.7 / 112.1**, with 59% / 22% / 7% of received lines beyond the window |
| Equal-PO weighting (categories) | P90 changes ≥5 days in Marketing (+21.1), CAPEX (+12.0), Others (+7.7), Packaging (+6.7), Sales (+6.4); small elsewhere |
| Equal-PO weighting (all 86 candidates) | Persists 73, attenuated 7, non-positive 6 (see Finding 4) |

**Interpreting the follow-up windows.** Changing the window also changes which months enter the cohort: the 120-day cohort ends in September, the 60-day one in November. Differences between windows therefore mix censoring with calendar composition and cannot be attributed to censoring alone. For Titanium Dioxides, even a 120-day window leaves 7% of received lines beyond it, and items still unreceived are excluded. Its observed percentiles are therefore probably understated, but they are not guaranteed lower bounds on the true percentiles: deletions, ambiguous statuses and the calendar mix can move them in either direction.

Tables: `sensitivity_flags.csv`, `category_followup_sensitivity.csv`, `category_doc_weighting.csv`, `doc_weighting_candidates.csv`, `subspend_check.csv`, `holdout_retro_rule_comparison.csv`, `holdout_policy_eval_retro_retained.csv`, `vendor_bootstrap_retro_retained.csv`.

## Points for discussion, limitations and next decisions

### Possible implications (for you to evaluate, not conclusions)

These follow from the findings above but are not recommendations; formulating those is your step.

1. **Planning parameters.** Category P90 horizons set from history held their nominal coverage on received orders in one out-of-sample period. A periodic recalculation, with attention to the under-covering categories, is a candidate planning rule.
2. **Vendor-specific horizons.** At equal percentile they under-covered; at P95 they looked efficient in this one period. Further testing over several periods would be needed before adopting them.
3. **Two kinds of flag, two first questions.** "Slower; no detected increase in spread" (170 cells) points first to checking planned lead times. "Wider spread" (16 cells) points to supplier conversations, after confirmation.
4. **Investigation order (D25).** Screen on the horizon flag and benchmark adequacy; order by excess horizon × items by default, or by value-days for an economic view. Show the robustness indicators beside each candidate rather than filtering on them.
5. **Data quality as a finding.** Open-without-receipt lines (Titanium Dioxides 4.5%, Others 2.5%), cancel-without-receipt anomalies and retroactive candidates (Trading & End Products 7.7%) point to receipt-booking and PO-timing practices that also limit what any lead-time analysis can see.

### Limitations that apply throughout

- **No promised or agreed delivery dates:** nothing here measures on-time performance or supplier fault.
- **Recorded, not physical, receipt:** goods-receipt posting habits are confounded with delivery speed, and receipt postings are not the same as physical deliveries.
- **Recorded item value is not spend:** it is the value at the PO-creation event and its exact semantics are uncertain, so it is used only as a prioritisation weight, not as a financial loss or saving.
- **Anonymised vendors and no plant or buyer IDs:** operational causes cannot be traced.
- **One year of data and one holdout split:** stability over time is untested.
- **Remaining censoring and training selection effects:** reduced by the rules, not eliminated.

### Future extensions (documented, not implemented)

See `docs/decision_log.md`: rolling-origin evaluation, hierarchical / partially pooled supplier estimates, survival analysis (Kaplan–Meier or competing risks), predictive quantile modelling, and cost-sensitive horizon choice (optimal quantile q = C\_late / (C\_early + C\_late), which needs real cost coefficients).

### Decisions

D22, D23, D25 and D27 approved; D24, D26 and D28 approved with the changes applied in this revision. Power BI report: `powerbi/`, data model in `docs/powerbi_data_model.md`, validation in `reports/powerbi_validation.md`.

Reproduction: see `README.md`. All tables and figures referenced here are in `reports/`.
