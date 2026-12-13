"""Step 5 - Load the fact table into SQLite and compute descriptive KPIs in SQL.

Input : data/processed/item_facts.csv.gz, sql/kpi_views.sql
Output: data/processed/kpi.sqlite (git-ignored),
        reports/tables/sql_kpi_category.csv, sql_kpi_vendor_cell.csv

Usage: python src/05_sql_kpis.py
"""
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "kpi.sqlite"
TABLES = ROOT / "reports" / "tables"

COLS = ["case_id", "po_document", "vendor_id", "spend_area", "sub_spend_area", "item_value_eur",
        "lead_time_days", "receipt_status", "retro_candidate", "multiday_receipt_24h",
        "n_price_changes_before_receipt", "n_price_changes_after_receipt",
        "n_qty_changes_before_receipt", "n_qty_changes_after_receipt",
        "in_primary_leadtime_cohort", "in_primary_followup_cohort", "comparable_category"]


def main():
    f = pd.read_csv(ROOT / "data" / "processed" / "item_facts.csv.gz", usecols=COLS, low_memory=False)
    for c in ["retro_candidate", "multiday_receipt_24h", "in_primary_leadtime_cohort",
              "in_primary_followup_cohort", "comparable_category"]:
        f[c] = f[c].astype(int)
    DB.unlink(missing_ok=True)
    con = sqlite3.connect(DB)
    f.to_sql("items", con, index=False)
    con.execute("CREATE INDEX ix_cohort ON items(in_primary_leadtime_cohort, spend_area, vendor_id)")
    con.executescript((ROOT / "sql" / "kpi_views.sql").read_text())
    TABLES.mkdir(parents=True, exist_ok=True)
    for view in ["kpi_category", "kpi_vendor_cell"]:
        df = pd.read_sql(f"SELECT * FROM {view}", con)
        df.to_csv(TABLES / f"sql_{view}.csv", index=False)
        print(f"{view}: {len(df)} rows")
    con.close()


if __name__ == "__main__":
    main()
