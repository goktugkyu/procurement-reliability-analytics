# Fact table validation
Rows: 251,734; columns: 66; log end used: 2019-01-18 13:34:00+00:00.

## 1. Cohort funnel (primary rules)

| step                                                            |   items |
|:----------------------------------------------------------------|--------:|
| All items                                                       |  251734 |
| Standard items (D3)                                             |  220186 |
| ... with >= 90 days follow-up (D5)                              |  182524 |
| ... receipt status = received (D6, D7)                          |  173634 |
| ... not a retroactive candidate (D8) = primary lead-time cohort |  171983 |
| ... of which comparable category (D13)                          |  170306 |


## 2. Receipt status, Standard items with >= 90 days follow-up (D6)

| receipt_status         |   items |
|:-----------------------|--------:|
| received               |  173634 |
| deleted_no_receipt     |    6296 |
| open_no_receipt        |    1619 |
| cancel_without_receipt |     823 |
| receipt_cancelled      |     152 |

Deleted then reactivated (Standard): 369; reactivated and not deleted at log end: 339; received although deleted at log end: 17.

## 3. Receipt cancellation heuristic (D7), Standard items

|                                       |   items |
|:--------------------------------------|--------:|
| items with a cancellation             |    1862 |
| first valid receipt moved later       |     509 |
| all receipts cancelled                |     175 |
| ambiguous match flagged               |     130 |
| orphan cancellation (no open receipt) |    1071 |

In the follow-up cohort, lead time differs from the unadjusted value for 440 items; median difference 1.2 days.

## 4. Retroactive-order heuristic (D8), follow-up cohort

| retro_class              |   items |
|:-------------------------|--------:|
| normal                   |  169434 |
| no_vendor_invoice        |   11359 |
| retro_candidate          |    1662 |
| implausible_invoice_date |      69 |

Retro candidates with a receipt: 1651; gap days median 21, P90 92.

## 5. Receipt span (D9), primary cohort

| span > 24 h   |   False |   True |
|:--------------|--------:|-------:|
| False         |  168236 |    340 |
| True          |       0 |   3407 |

Items with > 1 valid receipt: 5,895; span > 24 h: 3,407 (2.0%); calendar-day definition: 3,747.

## 6. Lead time distribution and short lead times (D14), primary cohort

|       |      days |
|:------|----------:|
| count | 171983    |
| mean  |     15.41 |
| std   |     18.31 |
| min   |      0    |
| 1%    |      0.93 |
| 5%    |      1.43 |
| 50%   |     10.07 |
| 90%   |     33.07 |
| 95%   |     47.95 |
| 99%   |     97.29 |
| max   |    295.11 |

Under 1 hour: 443 items; by spend area: {'Packaging': 126, 'Others': 81, 'CAPEX & SOCS': 44, 'Marketing': 43, 'Enterprise Services': 28}; hour of day (UTC) of PO creation, top: {9: 78, 11: 70, 14: 58}.

## 7. Follow-up sensitivity (D5), Standard items

| min follow-up   |   items |   share received |   lead-time items |   median |   P90 |   P99 |
|:----------------|--------:|-----------------:|------------------:|---------:|------:|------:|
| 60 d            |  200044 |           0.95   |            188289 |    10.01 | 32.81 |  93.9 |
| 90 d            |  182524 |           0.9513 |            171983 |    10.07 | 33.07 |  97.3 |
| 120 d           |  165546 |           0.9509 |            155923 |    10.11 | 33.78 | 100.7 |

Categories where the 90-day window is short relative to observed lead times (primary cohort):
| spend_area             |   items |     p90 |   share_over_60d |   share_over_90d |
|:-----------------------|--------:|--------:|-----------------:|-----------------:|
| Titanium Dioxides      |     632 | 110.683 |            0.603 |            0.222 |
| Workforce Services     |      26 |  76.373 |            0.154 |            0.077 |
| Trading & End Products |   11238 |  65.909 |            0.124 |            0.053 |
| Logistics              |      73 |  67.743 |            0.123 |            0.041 |
| Pigments & Colorants   |    1911 |  54.786 |            0.08  |            0.025 |
| Unclassified           |    1677 |  52.09  |            0.06  |            0.014 |
| Commodity Resins       |     323 |  49.039 |            0.056 |            0     |


## 8. Item value (D11), primary cohort

|                            |   items |
|:---------------------------|--------:|
| missing value              |       0 |
| negative value             |       0 |
| zero value                 |     533 |
| inconsistent across events |     730 |

Value distribution (EUR): median 586, P99 48,895, max 547,328. Top 1% of items hold 23.2% of total value.

## 9. Minimum sample per vendor x spend-area cell (D12), comparable primary cohort

Cells: 1,578. Cells with >= 30 items: 472.

|       |   distinct POs in cells with >= 30 items |
|:------|-----------------------------------------:|
| count |                                    472   |
| mean  |                                     87.9 |
| std   |                                    217.3 |
| min   |                                      1   |
| 5%    |                                     13   |
| 10%   |                                     18   |
| 25%   |                                     28   |
| 50%   |                                     42   |
| max   |                                   3842   |

|   min distinct POs |   qualifying cells |   vendors |   items covered |   share of items |
|-------------------:|-------------------:|----------:|----------------:|-----------------:|
|                  1 |                472 |       424 |          161437 |            0.948 |
|                  5 |                466 |       418 |          160537 |            0.943 |
|                 10 |                460 |       412 |          159885 |            0.939 |
|                 15 |                441 |       394 |          158828 |            0.933 |
|                 20 |                419 |       375 |          157443 |            0.924 |


## 10. Historical planning simulation (D16)

Decision date 2018-07-01; training POs created on/before 2018-04-02.

| asof_receipt_status    |   training candidates, status as of decision date |
|:-----------------------|--------------------------------------------------:|
| received               |                                             54835 |
| deleted_no_receipt     |                                              2239 |
| open_no_receipt        |                                               829 |
| cancel_without_receipt |                                               285 |
| receipt_cancelled      |                                                41 |

Training items without a receipt by the decision date but received later: 392 (median eventual lead time 173 days); these are invisible at decision time.
Training items whose first valid receipt changes after the decision date (later cancellation): 3.
Training cohort (received as of decision, not retro as of decision): 54,426; test candidates (PO after decision): 102,153.

## 11. Example rows

|          case_id | receipt_status   |   lead_time_days |   lead_time_raw_days |   n_valid_receipts |   receipt_span_hours | retro_class     | in_primary_leadtime_cohort   | in_train_cohort   |
|-----------------:|:-----------------|-----------------:|---------------------:|-------------------:|---------------------:|:----------------|:-----------------------------|:------------------|
| 4507000221_00010 | received         |             4.41 |                 4.41 |                  1 |                    0 | normal          | True                         | True              |
| 2000000157_00001 | received         |             6.85 |                 0.01 |                  1 |                    0 | retro_candidate | False                        | True              |
| 4507000556_00020 | received         |            12.21 |                12.21 |                  2 |                    0 | normal          | True                         | True              |
| 2000000084_00001 | received         |            21.04 |                21.04 |                  1 |                    0 | retro_candidate | False                        | False             |
