"""Step 4 - Validate the item fact table and report the counts behind each decision.

Input : data/processed/item_facts.csv.gz
Output: reports/fact_table_validation.md
No KPI analysis here: only cohort sizes, flag counts, sanity checks and
the evidence for the D12 document threshold.

Usage: python src/04_validate_items.py
"""
from pathlib import Path

import pandas as pd

import prlib as R

ROOT = Path(__file__).resolve().parents[1]
F = ROOT / "data" / "processed" / "item_facts.csv.gz"
OUT = ROOT / "reports" / "fact_table_validation.md"
lines = []


def h(t): lines.append(f"\n## {t}\n")
def p(t=""): lines.append(t)
def tbl(df, index=True): lines.append(df.to_markdown(index=index)); lines.append("")


def main():
    f = pd.read_csv(F, low_memory=False)
    for c in [c for c in f.columns if c.endswith("_ts")]:
        f[c] = pd.to_datetime(f[c], utc=True)
    std = f[f.is_standard]
    fu = f[f.in_primary_followup_cohort]

    p("# Fact table validation")
    p(f"Rows: {len(f):,}; columns: {f.shape[1]}; log end used: {R.LOG_END}.")

    h("1. Cohort funnel (primary rules)")
    funnel = [
        ("All items", len(f)),
        ("Standard items (D3)", len(std)),
        ("... with >= 90 days follow-up (D5)", len(fu)),
        ("... receipt status = received (D6, D7)", int((fu.receipt_status == "received").sum())),
        ("... not a retroactive candidate (D8) = primary lead-time cohort", int(f.in_primary_leadtime_cohort.sum())),
        ("... of which comparable category (D13)", int((f.in_primary_leadtime_cohort & f.comparable_category).sum())),
    ]
    tbl(pd.DataFrame(funnel, columns=["step", "items"]), index=False)

    h("2. Receipt status, Standard items with >= 90 days follow-up (D6)")
    tbl(fu.receipt_status.value_counts().rename("items").to_frame())
    p(f"Deleted then reactivated (Standard): {int(((std.n_reactivations > 0)).sum())}; "
      f"reactivated and not deleted at log end: {int(((std.n_reactivations > 0) & ~std.deleted_final).sum())}; "
      f"received although deleted at log end: {int((std.deleted_final & (std.receipt_status == 'received')).sum())}.")

    h("3. Receipt cancellation heuristic (D7), Standard items")
    s = std[std.n_receipt_cancels > 0]
    tbl(pd.Series({
        "items with a cancellation": len(s),
        "first valid receipt moved later": int(s.cancel_shifted_first_receipt.sum()),
        "all receipts cancelled": int(s.all_receipts_cancelled.sum()),
        "ambiguous match flagged": int(s.ambiguous_cancel_match.sum()),
        "orphan cancellation (no open receipt)": int(s.orphan_cancel.sum()),
    }).rename("items").to_frame())
    d = (fu.lead_time_days - fu.lead_time_raw_days).dropna()
    p(f"In the follow-up cohort, lead time differs from the unadjusted value for {(d != 0).sum()} items; "
      f"median difference {d[d != 0].median():.1f} days.")

    h("4. Retroactive-order heuristic (D8), follow-up cohort")
    tbl(fu.retro_class.value_counts().rename("items").to_frame())
    rc = fu[fu.retro_candidate]
    p(f"Retro candidates with a receipt: {int((rc.receipt_status == 'received').sum())}; "
      f"gap days median {rc.invoice_gap_days.median():.0f}, P90 {rc.invoice_gap_days.quantile(.9):.0f}.")

    h("5. Receipt span (D9), primary cohort")
    c = f[f.in_primary_leadtime_cohort]
    both = pd.crosstab(c.multiday_receipt_24h, c.multiday_receipt_calendar)
    both.index.name, both.columns.name = "span > 24 h", "receipts on >= 2 calendar days"
    tbl(both)
    p(f"Items with > 1 valid receipt: {(c.n_valid_receipts > 1).sum():,}; span > 24 h: {c.multiday_receipt_24h.sum():,} "
      f"({c.multiday_receipt_24h.mean():.1%}); calendar-day definition: {c.multiday_receipt_calendar.sum():,}.")

    h("6. Lead time distribution and short lead times (D14), primary cohort")
    tbl(c.lead_time_days.describe(percentiles=[.01, .05, .5, .9, .95, .99]).round(2).to_frame("days"))
    short = c[c.lead_time_days < 1 / 24]
    p(f"Under 1 hour: {len(short)} items; by spend area: {short.spend_area.value_counts().head(5).to_dict()}; "
      f"hour of day (UTC) of PO creation, top: {short.po_created_ts.dt.hour.value_counts().head(3).to_dict()}.")

    h("7. Follow-up sensitivity (D5), Standard items")
    rows = []
    for dd in R.FOLLOW_UP_DAYS:
        m = std[std[f"followup_ge_{dd}d"]]
        lt = m[(m.receipt_status == "received") & ~m.retro_candidate].lead_time_days
        rows.append({"min follow-up": f"{dd} d", "items": len(m),
                     "share received": round((m.receipt_status == "received").mean(), 4),
                     "lead-time items": len(lt), "median": round(lt.median(), 2),
                     "P90": round(lt.quantile(.9), 2), "P99": round(lt.quantile(.99), 1)})
    tbl(pd.DataFrame(rows), index=False)
    p("Categories where the 90-day window is short relative to observed lead times (primary cohort):")
    cat = c.groupby("spend_area").lead_time_days.agg(
        items="size", p90=lambda x: x.quantile(.9), share_over_60d=lambda x: (x > 60).mean(),
        share_over_90d=lambda x: (x > 90).mean())
    tbl(cat[cat.share_over_60d > 0.05].sort_values("share_over_60d", ascending=False).round(3))

    h("8. Item value (D11), primary cohort")
    tbl(pd.Series({
        "missing value": int(c.item_value_eur.isna().sum()),
        "negative value": int((c.item_value_eur < 0).sum()),
        "zero value": int(c.value_zero.sum()),
        "inconsistent across events": int(c.value_inconsistent.sum()),
    }).rename("items").to_frame())
    p(f"Value distribution (EUR): median {c.item_value_eur.median():.0f}, P99 {c.item_value_eur.quantile(.99):,.0f}, "
      f"max {c.item_value_eur.max():,.0f}. Top 1% of items hold {c.item_value_eur.nlargest(int(len(c) * .01)).sum() / c.item_value_eur.sum():.1%} of total value.")

    h("9. Minimum sample per vendor x spend-area cell (D12), comparable primary cohort")
    cc = c[c.comparable_category]
    cells = cc.groupby(["spend_area", "vendor_id"]).agg(items=("case_id", "size"), docs=("po_document", "nunique"))
    p(f"Cells: {len(cells):,}. Cells with >= 30 items: {(cells["items"] >= 30).sum()}.")
    p("")
    big = cells[cells["items"] >= 30]
    tbl(big.docs.describe(percentiles=[.05, .1, .25, .5]).round(1).to_frame("distinct POs in cells with >= 30 items"))
    rows = []
    for md in [1, 5, 10, 15, 20]:
        q = cells[(cells["items"] >= 30) & (cells.docs >= md)]
        rows.append({"min distinct POs": md, "qualifying cells": len(q), "vendors": q.index.get_level_values(1).nunique(),
                     "items covered": int(q["items"].sum()), "share of items": round(q["items"].sum() / len(cc), 3)})
    tbl(pd.DataFrame(rows), index=False)

    h("10. Historical planning simulation (D16)")
    tr = f[f.is_train_candidate]
    p(f"Decision date {R.DECISION_DATE.date()}; training POs created on/before "
      f"{(R.DECISION_DATE - pd.Timedelta(days=R.TRAIN_FOLLOW_UP_DAYS)).date()}.")
    p("")
    tbl(tr.asof_receipt_status.value_counts().rename("training candidates, status as of decision date").to_frame())
    late = tr[(tr.asof_receipt_status != "received") & (tr.receipt_status == "received")]
    p(f"Training items without a receipt by the decision date but received later: {len(late)} "
      f"(median eventual lead time {late.lead_time_days.median():.0f} days); these are invisible at decision time.")
    chg = tr[(tr.asof_receipt_status == "received") & (tr.asof_first_valid_receipt_ts != tr.first_valid_receipt_ts)]
    p(f"Training items whose first valid receipt changes after the decision date (later cancellation): {len(chg)}.")
    p(f"Training cohort (received as of decision, not retro as of decision): {int(f.in_train_cohort.sum()):,}; "
      f"test candidates (PO after decision): {int(f.is_test_candidate.sum()):,}.")

    h("11. Example rows")
    ex = ["4507000221_00010", "2000000157_00001", "4507000556_00020", "2000000084_00001"]
    cols = ["case_id", "receipt_status", "lead_time_days", "lead_time_raw_days", "n_valid_receipts",
            "receipt_span_hours", "retro_class", "in_primary_leadtime_cohort", "in_train_cohort"]
    tbl(f.set_index("case_id").loc[ex].reset_index()[cols].round(2), index=False)

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
