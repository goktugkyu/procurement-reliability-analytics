"""Step 6 - Descriptive KPIs in Python, cross-checked against the SQL views.

Input : data/processed/item_facts.csv.gz, reports/tables/sql_kpi_*.csv
Output: reports/tables/category_kpis.csv, vendor_cell_kpis.csv,
        category_followup_sensitivity.csv, category_doc_weighting.csv,
        reports/kpi_descriptive.md

Usage: python src/06_kpis.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

import prlib as R
import prstats as S

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "reports" / "tables"
OUT = ROOT / "reports" / "kpi_descriptive.md"
QN = {0.50: "p50", 0.75: "p75", 0.90: "p90", 0.95: "p95"}


def load_facts():
    f = pd.read_csv(ROOT / "data" / "processed" / "item_facts.csv.gz", low_memory=False)
    for c in [c for c in f.columns if c.endswith("_ts")]:
        f[c] = pd.to_datetime(f[c], utc=True)
    return f


def lt_summary(g):
    x = g.lead_time_days
    out = {"lt_items": len(g), "lt_documents": g.po_document.nunique(),
           "recorded_value_eur": g.item_value_eur.sum()}
    for q, name in QN.items():
        out[name] = x.quantile(q)          # pandas default = type 7 (linear)
    out["planning_spread"] = out["p90"] - out["p50"]
    out["multiday_rate"] = g.multiday_receipt_24h.mean()
    out["price_change_before_rate"] = (g.n_price_changes_before_receipt > 0).mean()
    out["price_change_after_rate"] = (g.n_price_changes_after_receipt > 0).mean()
    out["qty_change_before_rate"] = (g.n_qty_changes_before_receipt > 0).mean()
    out["qty_change_after_rate"] = (g.n_qty_changes_after_receipt > 0).mean()
    return pd.Series(out)


def status_summary(g):
    s = g.receipt_status
    nr = g[s != "received"]
    return pd.Series({
        "fu_items": len(g), "received_rate": (s == "received").mean(),
        "deleted_rate": (s == "deleted_no_receipt").mean(), "open_rate": (s == "open_no_receipt").mean(),
        "cancel_without_receipt_rate": (s == "cancel_without_receipt").mean(),
        "receipt_cancelled_rate": (s == "receipt_cancelled").mean(), "retro_rate": g.retro_candidate.mean(),
        "price_change_noreceipt_rate": (nr.n_price_changes_before_receipt > 0).mean() if len(nr) else np.nan,
        "qty_change_noreceipt_rate": (nr.n_qty_changes_before_receipt > 0).mean() if len(nr) else np.nan,
    })


def compare(py, sql, keys, label, lines):
    m = py.merge(sql, on=keys, suffixes=("_py", "_sql"))
    num = [c for c in sql.columns if c not in keys]
    diffs = {c: float(np.nanmax(np.abs(m[f"{c}_py"].astype(float) - m[f"{c}_sql"].astype(float))))
             for c in num}
    worst = max(diffs.values())
    lines.append(f"- **{label}:** {len(m)} of {len(py)} Python rows matched SQL rows ({len(sql)}); "
                 f"largest absolute difference over {len(num)} KPIs = {worst:.2e}.")
    assert len(m) == len(py) == len(sql), f"{label}: row mismatch"
    assert worst < 1e-6, f"{label}: KPI mismatch {diffs}"


def main():
    f = load_facts()
    lt = f[f.in_primary_leadtime_cohort]
    fu = f[f.in_primary_followup_cohort]
    lines = ["# Descriptive KPIs", ""]

    # --- category KPIs
    cat = lt.groupby("spend_area").apply(lt_summary).join(fu.groupby("spend_area").apply(status_summary))
    cat = cat.reset_index()
    cat["meets_min_sample"] = (cat.lt_items >= R.MIN_CELL_ITEMS) & (cat.lt_documents >= R.MIN_CELL_DOCS)
    cat.to_csv(TABLES / "category_kpis.csv", index=False)

    # --- vendor x category KPIs (comparable categories)
    lc = lt[lt.comparable_category]
    cell = lc.groupby(["spend_area", "vendor_id"]).apply(lt_summary).reset_index()
    cell["qualifies_primary"] = (cell.lt_items >= R.MIN_CELL_ITEMS) & (cell.lt_documents >= R.MIN_CELL_DOCS)
    cell["qualifies_sensitivity"] = (cell.lt_items >= R.MIN_CELL_ITEMS) & (cell.lt_documents >= R.SENS_CELL_DOCS)
    cell.to_csv(TABLES / "vendor_cell_kpis.csv", index=False)

    # --- SQL agreement
    lines += ["## SQL and Python agreement", ""]
    sql_cat = pd.read_csv(TABLES / "sql_kpi_category.csv")
    compare(cat[sql_cat.columns], sql_cat, ["spend_area"], "Category KPIs", lines)
    sql_cell = pd.read_csv(TABLES / "sql_kpi_vendor_cell.csv")
    compare(cell[sql_cell.columns], sql_cell, ["spend_area", "vendor_id"], "Vendor-cell KPIs", lines)
    lines.append("- Percentiles use linear interpolation (type 7) in both; NULL lead times are excluded "
                 "by cohort definition (received items only), so no missing values enter a percentile.")

    # --- coverage of the sample-size rules
    q1, q2 = cell[cell.qualifies_primary], cell[cell.qualifies_sensitivity]
    lines += ["", "## Vendor cells meeting the sample rules (D12)", "",
              f"- Comparable lead-time items: {len(lc):,} in {len(cell):,} vendor x spend-area cells.",
              f"- Primary (>= {R.MIN_CELL_ITEMS} items, >= {R.MIN_CELL_DOCS} documents): {len(q1)} cells, "
              f"{q1.vendor_id.nunique()} vendors, {q1.lt_items.sum() / len(lc):.1%} of items.",
              f"- Sensitivity (>= {R.SENS_CELL_DOCS} documents): {len(q2)} cells, {q2.lt_items.sum() / len(lc):.1%} of items."]

    # --- category-specific follow-up sensitivity (D5)
    std_rec = f[f.is_standard & (f.receipt_status == "received") & ~f.retro_candidate]
    rows = []
    for d in R.FOLLOW_UP_DAYS:
        sub = std_rec[std_rec[f"followup_ge_{d}d"]]
        for sa, g in sub.groupby("spend_area"):
            rows.append({"spend_area": sa, "min_followup_days": d, "items": len(g),
                         "p50": g.lead_time_days.quantile(.5), "p90": g.lead_time_days.quantile(.9),
                         "share_over_window": (g.lead_time_days > d).mean(),
                         "po_created_last": g.po_created_ts.max().date()})
    sens = pd.DataFrame(rows)
    sens.to_csv(TABLES / "category_followup_sensitivity.csv", index=False)

    # --- equal-document weighting sensitivity, by category
    rows = []
    for sa, g in lt.groupby("spend_area"):
        w = S.doc_weights(g.po_document.values)
        x = g.lead_time_days.values
        rows.append({"spend_area": sa, "items": len(g), "documents": g.po_document.nunique(),
                     "max_items_in_one_document": int(g.groupby("po_document").size().max()),
                     "p50_item_invcdf": S.wq_inverse_cdf(x, np.ones_like(x), .5),
                     "p50_doc_weighted": S.wq_inverse_cdf(x, w, .5),
                     "p90_item_invcdf": S.wq_inverse_cdf(x, np.ones_like(x), .9),
                     "p90_doc_weighted": S.wq_inverse_cdf(x, w, .9)})
    dw = pd.DataFrame(rows)
    dw["p90_diff_days"] = dw.p90_doc_weighted - dw.p90_item_invcdf
    dw.to_csv(TABLES / "category_doc_weighting.csv", index=False)

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
