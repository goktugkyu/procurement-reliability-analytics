"""Step 9 - Investigation candidates, ranking robustness and sensitivity checks.

Input : reports/tables/vendor_bootstrap.csv (+ _retro_retained), item_facts
Output: reports/tables/candidates_ranked.csv, ranking_correlation.csv,
        ranking_top15_overlap.csv, doc_weighting_candidates.csv,
        subspend_check.csv, sensitivity_flags.csv

Candidates = primary-rule cells with an adequate leave-one-out benchmark and
an excess planning horizon whose 95% interval lies above 0 (exploratory flag).

Usage: python src/09_rankings.py
"""
import importlib
from pathlib import Path

import numpy as np
import pandas as pd

import prlib as R
import prstats as S

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "reports" / "tables"
boot = importlib.import_module("07_vendor_bootstrap")
TOP = 15


def rank_table(c):
    c = c.copy()
    pos = c.excess_horizon.clip(lower=0)
    c["score_value_days"] = pos * c.recorded_value_eur          # primary heuristic (EUR-days)
    c["score_horizon"] = c.excess_horizon
    c["score_variability"] = c.excess_variability
    c["score_horizon_x_items"] = pos * c["items"]
    for s in ["score_value_days", "score_horizon", "score_variability", "score_horizon_x_items"]:
        c["rank_" + s[6:]] = c[s].rank(ascending=False, method="min").astype(int)
    return c.sort_values("rank_value_days")


def main():
    t = pd.read_csv(TABLES / "vendor_bootstrap.csv")
    f = pd.read_csv(ROOT / "data" / "processed" / "item_facts.csv.gz", low_memory=False)
    lt = f[f.in_primary_leadtime_cohort & f.comparable_category]

    prim = t[t.qualifies_primary]
    cand = rank_table(prim[prim.benchmark_ok & prim.flag_horizon])
    cand.to_csv(TABLES / "candidates_ranked.csv", index=False)
    ranks = [c for c in cand.columns if c.startswith("rank_")]
    cand[ranks].corr(method="spearman").to_csv(TABLES / "ranking_correlation.csv")
    tops = {r: set(cand.nsmallest(TOP, r)[["spend_area", "vendor_id"]].itertuples(index=False)) for r in ranks}
    ov = pd.DataFrame({a: {b: len(tops[a] & tops[b]) for b in ranks} for a in ranks})
    ov.to_csv(TABLES / "ranking_top15_overlap.csv")

    # --- sensitivity of flags: retro retained, >= 10 documents
    t2 = pd.read_csv(TABLES / "vendor_bootstrap_retro_retained.csv")
    k = ["spend_area", "vendor_id"]
    m = prim[k + ["flag_horizon", "flag_variability", "flag_slow"]].merge(
        t2[t2.qualifies_primary][k + ["flag_horizon", "flag_variability", "flag_slow"]], on=k,
        suffixes=("", "_retro"), how="outer")
    sens = {
        "cells primary rule": len(prim),
        "cells benchmark ok": int(prim.benchmark_ok.sum()),
        "flag_horizon": int(prim.flag_horizon.sum()),
        "flag_variability": int(prim.flag_variability.sum()),
        "flag_slow": int(prim.flag_slow.sum()),
        "flag_faster": int(prim.flag_faster.sum()),
        "expected false flags per type if no real differences (2.5% one-sided)": round(len(prim) * .025, 1),
        "candidates (benchmark ok + horizon flag)": len(cand),
        "retro retained: horizon flags": int(t2[t2.qualifies_primary].flag_horizon.sum()),
        "horizon flag agrees primary vs retro retained": float((m.flag_horizon == m.flag_horizon_retro).mean()),
        "cells >= 10 docs (sensitivity)": len(t),
        "horizon flags >= 10 docs": int(t.flag_horizon.sum()),
    }
    pd.Series(sens).to_csv(TABLES / "sensitivity_flags.csv", header=["value"])

    # --- focus set for the deeper checks: top 10 of the value-days, horizon and horizon x items rankings
    focus = cand[(cand.rank_value_days <= 10) | (cand.rank_horizon <= 10) | (cand.rank_horizon_x_items <= 10)]

    # equal-document weighting (inverse-CDF estimator on both sides, point estimates)
    rows = []
    for r in focus.itertuples():
        a = lt[lt.spend_area == r.spend_area]
        mv = a.vendor_id == r.vendor_id
        out = {"spend_area": r.spend_area, "vendor_id": r.vendor_id}
        for wname in ["item", "doc"]:
            vals = {}
            for side, sub in [("v", a[mv]), ("peer", a[~mv])]:
                w = np.ones(len(sub)) if wname == "item" else S.doc_weights(sub.po_document.values)
                vals[side] = S.wq_inverse_cdf(sub.lead_time_days.values, w, .9)
            out[f"v_p90_{wname}"], out[f"peer_p90_{wname}"] = vals["v"], vals["peer"]
            out[f"excess_horizon_{wname}"] = vals["v"] - vals["peer"]
        rows.append(out)
    dw = pd.DataFrame(rows)
    dw["rank_item"] = dw.excess_horizon_item.rank(ascending=False, method="min").astype(int)
    dw["rank_doc"] = dw.excess_horizon_doc.rank(ascending=False, method="min").astype(int)
    dw.to_csv(TABLES / "doc_weighting_candidates.csv", index=False)

    # sub-spend-area check: vendor vs LOO peers within the vendor's main sub spend area
    rows = []
    for i, r in enumerate(focus.itertuples()):
        a = lt[lt.spend_area == r.spend_area]
        v = a[a.vendor_id == r.vendor_id]
        sub = v.sub_spend_area.value_counts()
        ss = sub.index[0]
        pop = a[a.sub_spend_area == ss]
        vm = pop.vendor_id == r.vendor_id
        row = {"spend_area": r.spend_area, "vendor_id": r.vendor_id, "sub_spend_area": ss,
               "vendor_share_in_sub": sub.iloc[0] / len(v), "v_items": int(vm.sum()),
               "v_docs": pop.po_document[vm].nunique(), "peer_items": int((~vm).sum()),
               "peer_docs": pop.po_document[~vm].nunique(), "peer_vendors": pop.vendor_id[~vm].nunique()}
        ok = (row["v_items"] >= R.MIN_CELL_ITEMS and row["v_docs"] >= R.SENS_CELL_DOCS
              and row["peer_items"] >= R.MIN_PEER_ITEMS and row["peer_docs"] >= R.MIN_PEER_DOCS)
        row["sample_ok"] = ok
        row["excess_horizon_area"] = r.excess_horizon
        row["excess_horizon_sub"] = pop.lead_time_days[vm].quantile(.9) - pop.lead_time_days[~vm].quantile(.9)
        if ok:
            res = boot.boot_area(pop, [r.vendor_id], seed=[R.SEED, 1000 + i])[r.vendor_id]
            ex = res["v90"] - res["p90"]
            row["excess_horizon_sub_lo"], row["excess_horizon_sub_hi"] = boot.ci(ex)
        rows.append(row)
    pd.DataFrame(rows).to_csv(TABLES / "subspend_check.csv", index=False)

    print(pd.Series(sens).to_string())
    print(cand[["spend_area", "vendor_id", "items", "documents", "recorded_value_eur", "excess_median",
                "excess_horizon", "excess_horizon_lo", "excess_variability", "profile"] + ranks].head(20)
          .round(1).to_string(index=False))


if __name__ == "__main__":
    main()
