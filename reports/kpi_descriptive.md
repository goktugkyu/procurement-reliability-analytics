# Descriptive KPIs

## SQL and Python agreement

- **Category KPIs:** 19 of 19 Python rows matched SQL rows (19); largest absolute difference over 22 KPIs = 7.11e-15.
- **Vendor-cell KPIs:** 1578 of 1578 Python rows matched SQL rows (1578); largest absolute difference over 11 KPIs = 5.68e-14.
- Percentiles use linear interpolation (type 7) in both; NULL lead times are excluded by cohort definition (received items only), so no missing values enter a percentile.

## Vendor cells meeting the sample rules (D12)

- Comparable lead-time items: 170,306 in 1,578 vendor x spend-area cells.
- Primary (>= 30 items, >= 20 documents): 419 cells, 375 vendors, 92.4% of items.
- Sensitivity (>= 10 documents): 460 cells, 93.9% of items.