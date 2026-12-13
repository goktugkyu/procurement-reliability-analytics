"""Step 3 - Build the item-level fact table (one row per purchase-order item).

Input : data/processed/events.csv.gz, cases.csv.gz   (from 01_parse_xes.py)
Output: data/processed/item_facts.csv.gz

Every case is kept (all item types). Decisions D2-D16 are stored as explicit
columns and boolean flags, never applied as deletions, so any cohort and any
sensitivity variant can be selected later with a filter. Rules are defined
once in prlib.py.

Usage: python src/03_build_items.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

import prlib as R

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
DAY = 86400.0


def load():
    ev = pd.read_csv(PROC / "events.csv.gz")
    ev["ts"] = pd.to_datetime(ev.timestamp, utc=True)
    cs = pd.read_csv(PROC / "cases.csv.gz", dtype=str)
    return ev.sort_values(["case_id", "event_idx"], kind="stable"), cs


def per_case_states(ev):
    """Receipt and deletion state per case, at log end and as of the decision date."""
    rel = ev[ev.activity.isin([R.GR, R.CANCEL_GR, R.DELETE, R.REACTIVATE])]
    rows = []
    for cid, g in rel.groupby("case_id", sort=False):
        acts, tss = g.activity.tolist(), g.ts.tolist()
        st = R.receipt_state(acts, tss)
        st_asof = R.receipt_state(acts, tss, as_of=R.DECISION_DATE)
        dele, n_del, n_react = R.deletion_state(acts, tss)
        dele_asof, _, _ = R.deletion_state(acts, tss, as_of=R.DECISION_DATE)
        rows.append({
            "case_id": cid,
            "first_receipt_raw_ts": st.first_raw, "first_valid_receipt_ts": st.first_valid,
            "last_valid_receipt_ts": st.last_valid, "n_receipts": st.n_receipts,
            "n_receipt_cancels": st.n_cancels, "n_valid_receipts": st.n_valid,
            "n_valid_receipt_days": st.n_valid_days, "all_receipts_cancelled": st.all_cancelled,
            "orphan_cancel": st.orphan_cancel, "ambiguous_cancel_match": st.ambiguous_cancel,
            "deleted_final": dele, "n_deletes": n_del, "n_reactivations": n_react,
            "asof_first_valid_receipt_ts": st_asof.first_valid,
            "asof_all_receipts_cancelled": st_asof.all_cancelled, "asof_deleted": dele_asof,
            "asof_cancel_without_receipt": st_asof.n_receipts == 0 and st_asof.n_cancels > 0,
        })
    return pd.DataFrame(rows).set_index("case_id")


def main():
    ev, cs = load()
    f = cs.rename(columns={
        "Purchasing Document": "po_document", "Item": "po_item", "Item Type": "item_type",
        "Item Category": "item_category", "Document Type": "document_type", "Vendor": "vendor_id",
        "Spend area text": "spend_area", "Sub spend area text": "sub_spend_area",
        "Spend classification text": "spend_classification", "Company": "company",
    })[["case_id", "po_document", "po_item", "item_type", "item_category", "document_type",
        "vendor_id", "spend_area", "sub_spend_area", "spend_classification", "company"]].set_index("case_id")

    # D13: missing classification kept as an explicit category
    f["spend_area_missing"] = f.spend_area.isna()
    for col in ["spend_area", "sub_spend_area", "spend_classification"]:
        f[col] = f[col].fillna("Unclassified")

    # D2: start = the single PO-creation event; D11: value recorded at that event
    po = ev[ev.activity == R.PO_CREATE].drop_duplicates("case_id").set_index("case_id")
    f["po_created_ts"] = po.ts
    f["item_value_eur"] = po.cum_net_worth_eur
    vals = ev.groupby("case_id").cum_net_worth_eur.agg(["nunique", "min", "max"])
    f["value_n_distinct"] = vals["nunique"]
    f["value_inconsistent"] = vals["nunique"] > 1
    f["value_zero"] = f.item_value_eur == 0

    # D4, D6, D7: receipt and deletion states (log end and as-of decision date)
    f = f.join(per_case_states(ev))
    int_cols = ["n_receipts", "n_receipt_cancels", "n_valid_receipts", "n_valid_receipt_days",
                "n_deletes", "n_reactivations"]
    f[int_cols] = f[int_cols].fillna(0).astype(int)
    bool_cols = ["all_receipts_cancelled", "orphan_cancel", "ambiguous_cancel_match", "deleted_final",
                 "asof_all_receipts_cancelled", "asof_deleted", "asof_cancel_without_receipt"]
    f[bool_cols] = f[bool_cols].fillna(False).astype(bool)

    f["cancel_without_receipt"] = (f.n_receipts == 0) & (f.n_receipt_cancels > 0)
    f["receipt_status"] = [R.receipt_status(pd.notna(v), c, d, o) for v, c, d, o in
                           zip(f.first_valid_receipt_ts, f.all_receipts_cancelled, f.deleted_final,
                               f.cancel_without_receipt)]
    f["lead_time_days"] = (f.first_valid_receipt_ts - f.po_created_ts).dt.total_seconds() / DAY
    f["lead_time_raw_days"] = (f.first_receipt_raw_ts - f.po_created_ts).dt.total_seconds() / DAY
    f["cancel_shifted_first_receipt"] = (f.first_valid_receipt_ts > f.first_receipt_raw_ts)

    # D9: receipt span from first to last valid receipt
    f["receipt_span_hours"] = (f.last_valid_receipt_ts - f.first_valid_receipt_ts).dt.total_seconds() / 3600
    f["multiday_receipt_24h"] = f.receipt_span_hours > R.MULTIDAY_HOURS
    f["multiday_receipt_calendar"] = f.n_valid_receipt_days >= 2

    # D8: retroactive-order heuristic, from the first vendor-entered invoice date
    vinv = ev[ev.activity == R.VENDOR_INVOICE].groupby("case_id").ts.min()
    rinv = ev[ev.activity == R.RECORD_INVOICE].groupby("case_id").ts.min()
    f["vendor_invoice_first_ts"] = vinv
    f["invoice_recorded_first_ts"] = rinv
    f["invoice_gap_days"] = (f.po_created_ts - f.vendor_invoice_first_ts).dt.total_seconds() / DAY
    f["retro_class"] = f.invoice_gap_days.map(R.retro_class)
    f["retro_candidate"] = f.retro_class == "retro_candidate"

    # D10: price/quantity changes before / after the first valid receipt
    for act, name in [(R.CHANGE_PRICE, "price"), (R.CHANGE_QTY, "qty")]:
        ch = ev.loc[ev.activity == act, ["case_id", "ts"]].join(f.first_valid_receipt_ts, on="case_id")
        after = ch.ts > ch.first_valid_receipt_ts          # NaT receipt -> False -> 'before'
        f[f"n_{name}_changes_before_receipt"] = ch[~after].groupby("case_id").size()
        f[f"n_{name}_changes_after_receipt"] = ch[after].groupby("case_id").size()
    chg_cols = [c for c in f.columns if c.startswith("n_") and "changes" in c]
    f[chg_cols] = f[chg_cols].fillna(0).astype(int)

    # D5: potential follow-up and maturation flags
    f["followup_days"] = (R.LOG_END - f.po_created_ts).dt.total_seconds() / DAY
    for d in R.FOLLOW_UP_DAYS:
        f[f"followup_ge_{d}d"] = f.followup_days >= d

    # Cohort flags (primary analysis); sensitivity variants are filters on the flags above
    f["is_standard"] = f.item_type == "Standard"
    f["in_primary_followup_cohort"] = f.is_standard & f[f"followup_ge_{R.PRIMARY_FOLLOW_UP}d"]
    f["in_primary_leadtime_cohort"] = (f.in_primary_followup_cohort & (f.receipt_status == "received")
                                       & ~f.retro_candidate)
    f["comparable_category"] = ~f.spend_area_missing

    # D16: historical as-of reconstruction for the 1 July 2018 planning decision
    train_cut = R.DECISION_DATE - pd.Timedelta(days=R.TRAIN_FOLLOW_UP_DAYS)
    f["is_train_candidate"] = f.is_standard & (f.po_created_ts <= train_cut)
    f["is_test_candidate"] = f.is_standard & (f.po_created_ts > R.DECISION_DATE)
    f["asof_receipt_status"] = [
        R.receipt_status(pd.notna(v), c, d, o) for v, c, d, o in
        zip(f.asof_first_valid_receipt_ts, f.asof_all_receipts_cancelled, f.asof_deleted,
            f.asof_cancel_without_receipt)]
    f["asof_lead_time_days"] = (f.asof_first_valid_receipt_ts - f.po_created_ts).dt.total_seconds() / DAY
    # D19 (revised): point-in-time retro flag, exact only when all invoices were recorded by then
    vdates = ev[ev.activity == R.VENDOR_INVOICE].groupby("case_id").ts.apply(list)
    rtimes = ev[ev.activity == R.RECORD_INVOICE].groupby("case_id").ts.apply(list)
    res = [R.asof_retro(vdates.get(cid, []), rtimes.get(cid, []), po_t, R.DECISION_DATE)
           if is_tr else (False, False)
           for cid, po_t, is_tr in zip(f.index, f.po_created_ts, f.is_train_candidate)]
    f["asof_retro_candidate"] = [r[0] for r in res]          # conservative: ambiguous -> False
    f["asof_retro_ambiguous"] = [r[1] for r in res]
    f["in_train_cohort"] = (f.is_train_candidate & (f.asof_receipt_status == "received")
                            & ~f.asof_retro_candidate)

    f = f.reset_index()
    f.to_csv(PROC / "item_facts.csv.gz", index=False)
    print(f"item_facts: {len(f):,} rows x {f.shape[1]} columns -> {PROC / 'item_facts.csv.gz'}")


if __name__ == "__main__":
    main()
