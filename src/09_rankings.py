"""Step 9 - Investigation candidates, ranking robustness and sensitivity checks.

Input : reports/tables/vendor_bootstrap.csv (+ _retro_retained), item_facts
Output: reports/tables/candidates_ranked.csv, ranking_correlation.csv,
        ranking_top15_overlap.csv, doc_weighting_candidates.csv,
        subspend_check.csv, sensitivity_flags.csv

Candidates = primary-rule cells with an adequate leave-one-out benchmark and
an excess planning horizon whose 95% interval lies above 0 (exploratory flag).

Ranking (D25): all four rankings are kept so the report can switch between
them. The default operational order is excess horizon x items; value-days
(excess horizon x recorded value) is the economic alternative.

Robustness (D28): the sub-spend-area check and the equal-document weighting
check run on EVERY candidate, so no candidate is judged on checks applied
only to a selected subset. Each check returns a status; a candidate is never
removed because of it. Status rules are pure functions (tested).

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
DOC_ATTENUATION = 1 / 3          # D28: descriptive convention; below 1/3 of item-weighted = attenuated
SUBSPEND_SEED_OFFSET = 1000      # seed = [SEED, 1000 + candidate index in (spend_area, vendor_id) order]


def rank_table(c):
    c = c.copy()
    pos = c.excess_horizon.clip(lower=0)
    c["score_horizon_x_items"] = pos * c["items"]                 # default operational priority (D25)
    c["score_value_days"] = pos * c.recorded_value_eur            # economic alternative (EUR-days)
    c["score_horizon"] = c.excess_horizon
    c["score_variability"] = c.excess_variability
    for s in ["score_horizon_x_items", "score_value_days", "score_horizon", "score_variability"]:
        c["rank_" + s[6:]] = c[s].rank(ascending=False, method="min").astype(int)
    return c.sort_values("rank_horizon_x_items")


def subspend_status(sample_ok, same_population, excess, lo, hi):
    """D28. Status of the within-main-sub-spend-area comparison (approved with changes).

    unavailable                         : sample rule not met in the sub-spend population
    unchanged                           : sub-spend population equals the spend-area population,
                                          so the check repeats the original comparison
    supported                           : lower 95% bound > 0
    evidence of negative excess         : upper 95% bound < 0
    inconclusive, positive estimate     : point estimate > 0, interval includes 0
    inconclusive, non-positive estimate : point estimate <= 0, interval includes 0
    A status never removes a candidate; point estimates are always reported with it.
    """
    if not sample_ok:
        return "unavailable"
    if same_population:
        return "unchanged"
    if lo > 0:
        return "supported"
    if hi < 0:
        return "evidence of negative excess"
    if excess > 0:
        return "inconclusive, positive estimate"
    return "inconclusive, non-positive estimate"


def docweight_status(excess_item, excess_doc):
    """D28. Weighting sensitivity of the excess P90 (point estimates, inverse-CDF on both).

    not comparable : item-weighted inverse-CDF excess <= 0 (flag rests on type-7 interpolation)
    non-positive   : equal-document excess <= 0
    attenuated     : positive, but below DOC_ATTENUATION x item-weighted excess
    persists       : otherwise
    The 1/3 threshold is a descriptive convention, not a statistically derived cut-off.
    This describes sensitivity to weighting, not a causal effect of order size.
    """
    if excess_item <= 0:
        return "not comparable"
    if excess_doc <= 0:
        return "non-positive"
    if excess_doc < DOC_ATTENUATION * excess_item:
        return "attenuated"
    return "persists"


def doc_weighting(cand, lt):
    rows = []
    for r in cand.itertuples():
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
        out["doc_weight_status"] = docweight_status(out["excess_horizon_item"], out["excess_horizon_doc"])
        rows.append(out)
    dw = pd.DataFrame(rows)
    dw["rank_item"] = dw.excess_horizon_item.rank(ascending=False, method="min").astype(int)
    dw["rank_doc"] = dw.excess_horizon_doc.rank(ascending=False, method="min").astype(int)
    return dw


def subspend(cand, lt):
    """Vendor vs LOO peers within the vendor's main sub spend area, document bootstrap."""
    rows = []
    order = cand.sort_values(["spend_area", "vendor_id"])
    for i, r in enumerate(order.itertuples()):
        a = lt[lt.spend_area == r.spend_area]
        v = a[a.vendor_id == r.vendor_id]
        sub = v.sub_spend_area.value_counts()
        ss = sub.index[0]
        pop = a[a.sub_spend_area == ss]
        vm = pop.vendor_id == r.vendor_id
        row = {"spend_area": r.spend_area, "vendor_id": r.vendor_id, "sub_spend_area": ss,
               "vendor_share_in_sub": sub.iloc[0] / len(v), "v_items": int(vm.sum()),
               "v_docs": pop.po_document[vm].nunique(), "peer_items": int((~vm).sum()),
               "peer_docs": pop.po_document[~vm].nunique(), "peer_vendors": pop.vendor_id[~vm].nunique(),
               "same_population_as_area": len(pop) == len(a)}
        ok = (row["v_items"] >= R.MIN_CELL_ITEMS and row["v_docs"] >= R.SENS_CELL_DOCS
              and row["peer_items"] >= R.MIN_PEER_ITEMS and row["peer_docs"] >= R.MIN_PEER_DOCS)
        row["sample_ok"] = ok
        row["excess_horizon_area"] = r.excess_horizon
        row["excess_horizon_sub"] = pop.lead_time_days[vm].quantile(.9) - pop.lead_time_days[~vm].quantile(.9)
        row["excess_horizon_sub_lo"] = row["excess_horizon_sub_hi"] = np.nan
        if ok and not row["same_population_as_area"]:
            res = boot.boot_area(pop, [r.vendor_id], seed=[R.SEED, SUBSPEND_SEED_OFFSET + i])[r.vendor_id]
            row["excess_horizon_sub_lo"], row["excess_horizon_sub_hi"] = boot.ci(res["v90"] - res["p90"])
        elif ok:   # identical population: the area-level interval applies unchanged
            row["excess_horizon_sub_lo"], row["excess_horizon_sub_hi"] = r.excess_horizon_lo, r.excess_horizon_hi
        row["subspend_status"] = subspend_status(ok, row["same_population_as_area"], row["excess_horizon_sub"],
                                                 row["excess_horizon_sub_lo"], row["excess_horizon_sub_hi"])
        rows.append(row)
    return pd.DataFrame(rows)


def flag_sensitivity(prim, t, t2):
    """Headline flag counts on the benchmark-adequate population (D24), plus sensitivities."""
    ok = prim[prim.benchmark_ok]
    k = ["spend_area", "vendor_id"]
    p2 = t2[t2.qualifies_primary]
    matched = prim[k + ["flag_horizon"]].merge(p2[k + ["flag_horizon"]], on=k, suffixes=("", "_retro"))
    only_primary = len(prim) - len(matched)
    only_retro = len(p2) - len(matched)
    return {
        "cells primary rule": len(prim),
        "cells benchmark ok (headline population)": len(ok),
        "flag_horizon": int(ok.flag_horizon.sum()),
        "flag_variability": int(ok.flag_variability.sum()),
        "flag_slow": int(ok.flag_slow.sum()),
        "flag_faster": int(ok.flag_faster.sum()),
        "illustrative global-null count per one-sided flag (2.5% x cells, nominal calibration)":
            round(len(ok) * .025, 1),
        "candidates (benchmark ok + horizon flag)": int(ok.flag_horizon.sum()),
        "retro retained: cells primary rule": len(p2),
        "retro retained: matched cells": len(matched),
        "retro retained: horizon flag agrees among matched cells": int(
            (matched.flag_horizon == matched.flag_horizon_retro).sum()),
        "retro retained: horizon flag agreement share among matched cells": float(
            (matched.flag_horizon == matched.flag_horizon_retro).mean()),
        "retro retained: cells eligible only in primary": only_primary,
        "retro retained: cells eligible only with retro retained": only_retro,
        "retro retained: horizon flags (benchmark ok)": int(p2[p2.benchmark_ok].flag_horizon.sum()),
        "cells >= 10 docs (sensitivity)": len(t),
        "horizon flags >= 10 docs (benchmark ok)": int(t[t.benchmark_ok].flag_horizon.sum()),
    }


def main():
    t = pd.read_csv(TABLES / "vendor_bootstrap.csv")
    t2 = pd.read_csv(TABLES / "vendor_bootstrap_retro_retained.csv")
    f = pd.read_csv(ROOT / "data" / "processed" / "item_facts.csv.gz", low_memory=False)
    lt = f[f.in_primary_leadtime_cohort & f.comparable_category]

    prim = t[t.qualifies_primary]
    cand = rank_table(prim[prim.benchmark_ok & prim.flag_horizon])
    ranks = ["rank_horizon_x_items", "rank_value_days", "rank_horizon", "rank_variability"]
    cand[ranks].corr(method="spearman").to_csv(TABLES / "ranking_correlation.csv")
    tops = {r: set(cand.nsmallest(TOP, r)[["spend_area", "vendor_id"]].itertuples(index=False)) for r in ranks}
    pd.DataFrame({a: {b: len(tops[a] & tops[b]) for b in ranks} for a in ranks}).to_csv(
        TABLES / "ranking_top15_overlap.csv")

    # robustness on every candidate (D28)
    dw = doc_weighting(cand, lt)
    dw.to_csv(TABLES / "doc_weighting_candidates.csv", index=False)
    ss = subspend(cand, lt)
    ss.to_csv(TABLES / "subspend_check.csv", index=False)
    k = ["spend_area", "vendor_id"]
    cand = (cand.merge(ss[k + ["sub_spend_area", "excess_horizon_sub", "excess_horizon_sub_lo",
                               "excess_horizon_sub_hi", "subspend_status"]], on=k, how="left")
                .merge(dw[k + ["excess_horizon_item", "excess_horizon_doc", "doc_weight_status"]], on=k, how="left"))
    cand.to_csv(TABLES / "candidates_ranked.csv", index=False)

    sens = flag_sensitivity(prim, t, t2)
    pd.Series(sens).to_csv(TABLES / "sensitivity_flags.csv", header=["value"])

    print(pd.Series(sens).to_string())
    print(cand.subspend_status.value_counts().to_string())
    print(cand.doc_weight_status.value_counts().to_string())
    print(cand[["spend_area", "vendor_id", "items", "excess_horizon", "excess_horizon_lo", "profile",
                "subspend_status", "doc_weight_status"] + ranks].head(15).round(1).to_string(index=False))


if __name__ == "__main__":
    main()
