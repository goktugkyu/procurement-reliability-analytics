-- KPI views over the item fact table (SQLite >= 3.25, window functions).
-- Table `items` is loaded from data/processed/item_facts.csv.gz by src/05_sql_kpis.py.
-- Percentiles: linear interpolation between order statistics (type 7),
--   pos = (n - 1) * p,  value = x[floor(pos)] + (pos - floor(pos)) * (x[floor(pos)+1] - x[floor(pos)])
-- which matches pandas/numpy default and Power BI PERCENTILE.INC.
-- Booleans are stored as 0/1. NULL lead times never enter percentile views.

DROP VIEW IF EXISTS lt_items;
CREATE VIEW lt_items AS               -- primary lead-time cohort (D2-D8, D18)
SELECT * FROM items WHERE in_primary_leadtime_cohort = 1;

DROP VIEW IF EXISTS fu_items;
CREATE VIEW fu_items AS               -- Standard items with >= 90 days follow-up (denominator for status rates)
SELECT * FROM items WHERE in_primary_followup_cohort = 1;

-- ---------------------------------------------------------------- category
DROP VIEW IF EXISTS cat_ranked;
CREATE VIEW cat_ranked AS
SELECT spend_area, lead_time_days AS x,
       ROW_NUMBER() OVER (PARTITION BY spend_area ORDER BY lead_time_days) - 1 AS r,   -- 0-based rank
       COUNT(*)     OVER (PARTITION BY spend_area) AS n
FROM lt_items;

DROP VIEW IF EXISTS cat_quantiles;
CREATE VIEW cat_quantiles AS
WITH p(q) AS (VALUES (0.50), (0.75), (0.90), (0.95)),
pos AS (
  SELECT DISTINCT c.spend_area, c.n, p.q, (c.n - 1) * p.q AS h,
         CAST((c.n - 1) * p.q AS INTEGER) AS lo
  FROM cat_ranked c CROSS JOIN p
)
SELECT pos.spend_area, pos.q,
       a.x + (pos.h - pos.lo) * (COALESCE(b.x, a.x) - a.x) AS value
FROM pos
JOIN cat_ranked a ON a.spend_area = pos.spend_area AND a.r = pos.lo
LEFT JOIN cat_ranked b ON b.spend_area = pos.spend_area AND b.r = pos.lo + 1;

DROP VIEW IF EXISTS kpi_category;
CREATE VIEW kpi_category AS
WITH lt AS (
  SELECT spend_area,
         COUNT(*)                                   AS lt_items,
         COUNT(DISTINCT po_document)                AS lt_documents,
         SUM(item_value_eur)                        AS recorded_value_eur,
         AVG(multiday_receipt_24h)                  AS multiday_rate,
         AVG(n_price_changes_before_receipt > 0)    AS price_change_before_rate,
         AVG(n_price_changes_after_receipt > 0)     AS price_change_after_rate,
         AVG(n_qty_changes_before_receipt > 0)      AS qty_change_before_rate,
         AVG(n_qty_changes_after_receipt > 0)       AS qty_change_after_rate
  FROM lt_items GROUP BY spend_area
),
fu AS (
  SELECT spend_area,
         COUNT(*)                                            AS fu_items,
         AVG(receipt_status = 'received')                    AS received_rate,
         AVG(receipt_status = 'deleted_no_receipt')          AS deleted_rate,
         AVG(receipt_status = 'open_no_receipt')             AS open_rate,
         AVG(receipt_status = 'cancel_without_receipt')      AS cancel_without_receipt_rate,
         AVG(receipt_status = 'receipt_cancelled')           AS receipt_cancelled_rate,
         AVG(retro_candidate)                                AS retro_rate,
         -- changes on items WITHOUT a valid receipt, kept apart from changes before observed receipts
         AVG(CASE WHEN receipt_status <> 'received'
                  THEN (n_price_changes_before_receipt > 0) END) AS price_change_noreceipt_rate,
         AVG(CASE WHEN receipt_status <> 'received'
                  THEN (n_qty_changes_before_receipt > 0) END)   AS qty_change_noreceipt_rate
  FROM fu_items GROUP BY spend_area
)
SELECT lt.*, fu.fu_items, fu.received_rate, fu.deleted_rate, fu.open_rate, fu.cancel_without_receipt_rate,
       fu.receipt_cancelled_rate, fu.retro_rate, fu.price_change_noreceipt_rate, fu.qty_change_noreceipt_rate,
       MAX(CASE WHEN q.q = 0.50 THEN q.value END) AS p50,
       MAX(CASE WHEN q.q = 0.75 THEN q.value END) AS p75,
       MAX(CASE WHEN q.q = 0.90 THEN q.value END) AS p90,
       MAX(CASE WHEN q.q = 0.95 THEN q.value END) AS p95,
       MAX(CASE WHEN q.q = 0.90 THEN q.value END) - MAX(CASE WHEN q.q = 0.50 THEN q.value END) AS planning_spread
FROM lt JOIN fu USING (spend_area) JOIN cat_quantiles q USING (spend_area)
GROUP BY lt.spend_area;

-- ------------------------------------------------------- vendor x category
DROP VIEW IF EXISTS cell_ranked;
CREATE VIEW cell_ranked AS
SELECT spend_area, vendor_id, lead_time_days AS x,
       ROW_NUMBER() OVER (PARTITION BY spend_area, vendor_id ORDER BY lead_time_days) - 1 AS r,
       COUNT(*)     OVER (PARTITION BY spend_area, vendor_id) AS n
FROM lt_items WHERE comparable_category = 1;

DROP VIEW IF EXISTS cell_quantiles;
CREATE VIEW cell_quantiles AS
WITH p(q) AS (VALUES (0.50), (0.75), (0.90), (0.95)),
pos AS (
  SELECT DISTINCT c.spend_area, c.vendor_id, c.n, p.q, (c.n - 1) * p.q AS h,
         CAST((c.n - 1) * p.q AS INTEGER) AS lo
  FROM cell_ranked c CROSS JOIN p
)
SELECT pos.spend_area, pos.vendor_id, pos.q,
       a.x + (pos.h - pos.lo) * (COALESCE(b.x, a.x) - a.x) AS value
FROM pos
JOIN cell_ranked a ON a.spend_area = pos.spend_area AND a.vendor_id = pos.vendor_id AND a.r = pos.lo
LEFT JOIN cell_ranked b ON b.spend_area = pos.spend_area AND b.vendor_id = pos.vendor_id AND b.r = pos.lo + 1;

DROP VIEW IF EXISTS kpi_vendor_cell;
CREATE VIEW kpi_vendor_cell AS
WITH lt AS (
  SELECT spend_area, vendor_id,
         COUNT(*) AS lt_items, COUNT(DISTINCT po_document) AS lt_documents,
         SUM(item_value_eur) AS recorded_value_eur,
         AVG(multiday_receipt_24h) AS multiday_rate,
         AVG(n_price_changes_before_receipt > 0) AS price_change_before_rate,
         AVG(n_qty_changes_before_receipt > 0) AS qty_change_before_rate
  FROM lt_items WHERE comparable_category = 1 GROUP BY spend_area, vendor_id
)
SELECT lt.*,
       MAX(CASE WHEN q.q = 0.50 THEN q.value END) AS p50,
       MAX(CASE WHEN q.q = 0.75 THEN q.value END) AS p75,
       MAX(CASE WHEN q.q = 0.90 THEN q.value END) AS p90,
       MAX(CASE WHEN q.q = 0.95 THEN q.value END) AS p95,
       MAX(CASE WHEN q.q = 0.90 THEN q.value END) - MAX(CASE WHEN q.q = 0.50 THEN q.value END) AS planning_spread
FROM lt JOIN cell_quantiles q USING (spend_area, vendor_id)
GROUP BY lt.spend_area, lt.vendor_id;
