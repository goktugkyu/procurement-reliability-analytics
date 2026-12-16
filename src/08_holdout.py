"""Step 8 - Historical planning-policy evaluation (chronological holdout, D16).

Simulates a planner on 2018-07-01 00:00 UTC who sets planning horizons from
what was known then, freezes them, and is evaluated on later orders.

Training : in_train_cohort - Standard POs created <= 2018-04-02 (>= 90 days
           before the decision), received AS OF the decision date (receipts,
           cancellations and deletions after it are ignored), not retroactive
           under the conservative point-in-time rule (D19).
           Lead time used: asof_lead_time_days.
Horizons : P50/P75/P90/P95 per spend area (>= 30 items and >= 20 documents);
           second policy: vendor x spend-area horizon where that cell meets the
           same rule in training, otherwise the category horizon.
Test     : Standard POs created after the decision date, evaluated with the
           final (log-end) state. Retroactive candidates (full-log flag, an
           ex-post classification a planner could not have made) are excluded
           and counted; a sensitivity run keeps them
           (holdout_policy_eval_retro_retained.csv).
Outcomes per item and horizon H (days):
   within            valid receipt, lead time <= H
   beyond            valid receipt, lead time > H
   no_receipt_late   open (no receipt, not deleted) and follow-up >= H
   insufficient      open and follow-up < H (cannot be evaluated yet)
   deleted_ambiguous deleted, all receipts cancelled, or cancel-without-receipt
                     (reported separately, outside both coverage denominators)
Coverage : received-only = within / (within + beyond)
           evaluable     = within / (within + beyond + no_receipt_late)
Common population: test items whose follow-up >= the largest horizon any
           policy assigns to them, so every policy is judged on the same items.
Deviations (received items with known lead time L, common population):
   early = max(0, H - L), late = max(0, L - H); unresolved open items get a
   late-deviation LOWER BOUND = follow-up - H, reported separately.

Output: reports/tables/holdout_horizons.csv, holdout_vendor_horizons.csv,
        holdout_policy_eval.csv, holdout_policy_eval_retro_retained.csv,
        holdout_category_p90.csv, holdout_retro_rule_comparison.csv, holdout_meta.csv

Usage: python src/08_holdout.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

import prlib as R

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "reports" / "tables"
QS = {"P50": .50, "P75": .75, "P90": .90, "P95": .95}
DELETED_LIKE = {"deleted_no_receipt", "receipt_cancelled", "cancel_without_receipt"}


def horizons(train, keys):
    g = train.groupby(keys)
    h = g.asof_lead_time_days.quantile(list(QS.values())).unstack()
    h.columns = list(QS.keys())
    n = g.agg(train_items=("case_id", "size"), train_documents=("po_document", "nunique"))
    h = h.join(n)
    return h[(h.train_items >= R.MIN_CELL_ITEMS) & (h.train_documents >= R.MIN_CELL_DOCS)]


def outcome(status, lt, fu, h):
    """Vectorised outcome classification for horizon array h."""
    rec = status == "received"
    dele = np.isin(status, list(DELETED_LIKE))
    openi = ~rec & ~dele
    return np.select(
        [rec & (lt <= h), rec & (lt > h), openi & (fu >= h), openi & (fu < h), dele],
        ["within", "beyond", "no_receipt_late", "insufficient", "deleted_ambiguous"], default="?")


def evaluate(test, hcol, label, common):
    o = outcome(test.receipt_status.values, test.lead_time_days.values, test.followup_days.values,
                test[hcol].values)
    s = pd.Series(o).value_counts()
    within, beyond, nrl = s.get("within", 0), s.get("beyond", 0), s.get("no_receipt_late", 0)
    rec = test.receipt_status.values == "received"
    H, L = test[hcol].values[rec], test.lead_time_days.values[rec]
    unres = o == "no_receipt_late"
    return {
        "population": "common" if common else "all evaluable", "policy": label,
        "items": len(test), **{k: int(s.get(k, 0)) for k in
                               ["within", "beyond", "no_receipt_late", "insufficient", "deleted_ambiguous"]},
        "coverage_received_only": within / (within + beyond),
        "coverage_evaluable": within / (within + beyond + nrl),
        "mean_horizon_days": float(np.mean(test[hcol].values)),
        "mean_early_dev_days": float(np.mean(np.maximum(0, H - L))) if common else np.nan,
        "mean_late_dev_days": float(np.mean(np.maximum(0, L - H))) if common else np.nan,
        "share_late_over_7d": float(np.mean(L - H > 7)) if common else np.nan,
        "unresolved_late_lower_bound_mean": float(np.mean(test.followup_days.values[unres] - test[hcol].values[unres]))
        if unres.any() else np.nan,
    }


def assign_horizons(test, cat_h, ven_h):
    """Attach frozen category and vendor-else-category horizons; keep items with a category horizon."""
    test = test[test.spend_area.isin(cat_h.index)]
    for qn in QS:
        test = test.assign(**{f"cat_{qn}": test.spend_area.map(cat_h[qn])})
        vmap = ven_h[qn]
        key = list(zip(test.spend_area, test.vendor_id))
        vh = pd.Series([vmap.get(k, np.nan) for k in key], index=test.index)
        test = test.assign(**{f"ven_{qn}": vh.fillna(test[f"cat_{qn}"])})
    test = test.assign(vendor_horizon_used=[k in ven_h.index for k in zip(test.spend_area, test.vendor_id)])
    hmax = test[[c for c in test.columns if c.startswith(("cat_P", "ven_P"))]].max(axis=1)
    return test, test[test.followup_days >= hmax]


def policy_table(test, common):
    rows = []
    for pop, df in [(False, test), (True, common)]:
        for qn in QS:
            rows.append(evaluate(df, f"cat_{qn}", f"category {qn}", pop))
            rows.append(evaluate(df, f"ven_{qn}", f"vendor-else-category {qn}", pop))
    return pd.DataFrame(rows)


def main():
    f = pd.read_csv(ROOT / "data" / "processed" / "item_facts.csv.gz", low_memory=False)
    train = f[f.in_train_cohort]
    cat_h = horizons(train, ["spend_area"])
    ven_h = horizons(train[train.comparable_category], ["spend_area", "vendor_id"])
    cat_h.reset_index().to_csv(TABLES / "holdout_horizons.csv", index=False)
    ven_h.reset_index().to_csv(TABLES / "holdout_vendor_horizons.csv", index=False)

    # Primary: retroactive test candidates excluded. NOTE: this flag uses the full log
    # (vendor invoice dates known only after the PO), i.e. ex-post information that a
    # planner would not have had. The sensitivity below keeps those items (D26).
    test_all = f[f.is_test_candidate]
    n_retro = int(test_all.retro_candidate.sum())
    test, common = assign_horizons(test_all[~test_all.retro_candidate], cat_h, ven_h)
    n_nohorizon = int((~test_all.retro_candidate).sum() - len(test))
    ev = policy_table(test, common)
    ev.to_csv(TABLES / "holdout_policy_eval.csv", index=False)

    test_r, common_r = assign_horizons(test_all, cat_h, ven_h)
    ev_r = policy_table(test_r, common_r)
    ev_r.to_csv(TABLES / "holdout_policy_eval_retro_retained.csv", index=False)

    # per category, P90, all evaluable
    cat_rows = []
    for sa, g in test.groupby("spend_area"):
        r = evaluate(g, "cat_P90", "category P90", False)
        r.update({"spend_area": sa, "train_P90": cat_h.loc[sa, "P90"], "train_items": cat_h.loc[sa, "train_items"]})
        cat_rows.append(r)
    pd.DataFrame(cat_rows).to_csv(TABLES / "holdout_category_p90.csv", index=False)

    # D19: training P90 under four retroactive-exclusion rules
    base = f[f.is_train_candidate & (f.asof_receipt_status == "received")]
    rules = {"no retro exclusion": base,
             "conservative point-in-time (primary)": base[~base.asof_retro_candidate],
             "also exclude ambiguous": base[~base.asof_retro_candidate & ~base.asof_retro_ambiguous],
             "full-log flag (uses future info)": base[~base.retro_candidate]}
    comp = pd.DataFrame({k: v.groupby("spend_area").asof_lead_time_days.quantile(.9) for k, v in rules.items()})
    comp["items_conservative"] = rules["conservative point-in-time (primary)"].groupby("spend_area").size()
    comp.reset_index().to_csv(TABLES / "holdout_retro_rule_comparison.csv", index=False)

    meta = pd.Series({
        "decision_date": str(R.DECISION_DATE), "train_items": len(train),
        "train_categories_with_horizon": len(cat_h), "train_vendor_cells_with_horizon": len(ven_h),
        "test_candidates": len(test_all), "test_retro_excluded": n_retro,
        "test_no_category_horizon": n_nohorizon, "test_evaluated": len(test),
        "test_items_with_vendor_horizon": int(test.vendor_horizon_used.sum()),
        "common_population": len(common), "common_share_of_test": len(common) / len(test),
        "retro_retained_test_evaluated": len(test_r), "retro_retained_common_population": len(common_r),
        "train_received_after_decision": int((f.is_train_candidate & (f.asof_receipt_status != "received")
                                              & (f.receipt_status == "received")).sum()),
    })
    meta.to_csv(TABLES / "holdout_meta.csv", header=["value"])
    print(meta.to_string())
    print(ev.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
